#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""FAST gate — the openEMS lumped load's pure half: the rules, the pasted
deck code, the runner's patterns and the per-load read-out.

WHY IT EXISTS. An openEMS lumped load (emstudio/solvers/openems/lumped.py)
is guarded by code that runs INSIDE the deck, on the final grid: a copy of
openEMS's own time-step formula, each grid edge's capacitance, openEMS's
Z_FACT cut, the stability law, the time-step factor and the NrTS scaled
with it. A slip in any of them is silent in the worst way — a run that goes
NaN and exits 0, or one that is stable and wrong. This gate runs that code
on its own (pure python + numpy, no FreeCAD, no openEMS, a second or two)
against numbers that come from OUTSIDE it:

1. the time step: openEMS's own printed value on three frozen grids (the
   product's strip dipole, a ragged random grid, the product's bar dipole;
   tests/validation/data/openems_lumped_guard/grids.json, with provenance)
   and an anisotropic linspace grid built here — to openEMS's six printed
   digits; and the slab-chunked computation equal to the whole-grid one;
2. snapping and every grid edge's capacitance, against brute force and the
   closed forms (eps0 * dual area / length; openEMS's quarter-cell average
   of eps_r on a dielectric interface);
3. the guard: the law's coefficient, the cut ratio, the factor (rounded
   DOWN to three figures), NrTS = ceil(NrTS / t), the refusal below 0.25,
   the parallel-C floor, the C passed for a lone inductor, the box fitted
   onto the grid lines inside it — on fake CSX / FDTD objects that record
   every call, so "openEMS never gets a 0" is checked on the calls made;
4. the version rule (v0.37.0-rc1 and later; 0.0.36 builds refused);
5. the runner's patterns, on real openEMS lines (NaN energy, a load fault,
   an unused load primitive, the time step);
6. the written form (one element alone -> parallel; never a 0), the Fixed
   R + jX refusal's equivalents, the circuit impedance;
7. load_readout.build — the shared result.load_power contract — on
   synthetic probe data made from the model itself: exact where it should
   be, and NaN (never a number) at exactly the frequencies that fail its
   own check.

The live half — real decks, real openEMS runs, the anchors — is
lumped_load_openems (SOLVER).

Run:  python3 tests/validation/openems_lumped_guard.py
Pass: exit 0 and 'OPENEMS LUMPED GUARD GATE PASSED'.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
_OEMS = os.path.join(_ROOT, "emstudio", "solvers", "openems")

FAILURES = []

EPS0 = 8.85418781762e-12
C0 = 299792458.0


RAN = []


def check(msg, ok, detail=""):
    detail = " | ".join(str(detail).split("\n")) if detail else ""
    print(("  ok   " if ok else "  FAIL ") + msg
          + (("   [" + detail[:160] + "]") if detail else ""))
    RAN.append(msg)
    if not ok:
        FAILURES.append(msg)


def _load(name):
    """A module of emstudio/solvers/openems BY PATH: the package import runs
    openems/__init__ -> runner -> writer -> ``import FreeCAD``."""
    spec = importlib.util.spec_from_file_location(
        "_lg_" + name, os.path.join(_OEMS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- fakes that record what the deck code asks of CSXCAD / openEMS ---------
class _Prop(object):
    def __init__(self, log, kind, name, kw):
        self.log, self.kind, self.name, self.kw = log, kind, name, kw

    def AddBox(self, start, stop, priority=None):
        self.log.append((self.kind, self.name, self.kw, list(start),
                         list(stop)))
        return self


class _Mat(object):
    def __init__(self, eps):
        self.eps = eps

    def GetMaterialProperty(self, name):
        return self.eps


class _Bg(object):
    def GetEpsilon(self):
        return 1.0


class _CSX(object):
    def __init__(self, eps_at=None):
        self.eps_at = eps_at or (lambda pt: 1.0)
        self.log = []

    def GetPropertyByCoordPriority(self, pt, prop_type=None):
        e = self.eps_at(pt)
        return None if e == 1.0 else _Mat(e)

    def GetBackgroundMaterial(self):
        return _Bg()

    def AddLumpedElement(self, name, **kw):
        return _Prop(self.log, "element", name, kw)

    def AddProbe(self, name, **kw):
        return _Prop(self.log, "probe", name, kw)


class _FDTD(object):
    def __init__(self):
        self.calls = []

    def SetTimeStepFactor(self, t):
        self.calls.append(("factor", t))

    def SetNumberOfTimeSteps(self, n):
        self.calls.append(("nrts", n))


class _Mesh(object):
    def __init__(self, lines):
        self.lines = lines

    def GetLines(self, a):
        return list(self.lines["xyz".index(a)])

    def GetDeltaUnit(self):
        return 1e-3


@contextlib.contextmanager
def _env(**kv):
    old = {k: os.environ.get(k) for k in kv}
    for k, v in kv.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    try:
        yield
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _uniform(n=21, d=1.0):
    return [[(i - n // 2) * d for i in range(n)] for _ in range(3)]


def _spec(_mod, **kw):
    sp = {"name": "load_1", "k": 1, "obj": "EMLoad", "label": "Coil",
          "edge": "Gap:Edge1", "load_type": "Series R-L-C",
          "typed": {"R": 0.0, "L": 0.0, "C": 0.0}, "kind": "line",
          "axis": 2, "start": [0.0, 0.0, 0.0], "stop": [0.0, 0.0, 1.0],
          "form": "parallel", "R": None, "L": None, "C": None,
          "pass_cnat": False, "gap_lo": None, "gap_hi": None}
    sp.update(kw)
    return sp


def _build(mod, specs, nrts=30000, fmax=1.5e9, csx=None, lines=None, **env):
    csx = csx or _CSX()
    fdtd = _FDTD()
    out = io.StringIO()
    # A TemporaryDirectory, removed on the way out: this gate runs in every
    # FAST tier and CI push, and a bare mkdtemp left 9 lg_* folders in the
    # system /tmp per run (review, 2026-10-21: 478 -> 568 such folders).
    with tempfile.TemporaryDirectory(prefix="lg_") as tmp:
        with _env(**env), contextlib.redirect_stdout(out):
            try:
                info = mod._ld_build(csx, fdtd, _Mesh(lines or _uniform()),
                                     specs, fmax, nrts, tmp)
                err = None
            except SystemExit as exc:
                info, err = None, exc
    return info, err, csx, fdtd, out.getvalue()


def _g_edge_cvac(lines, n, pos):
    """This gate's OWN vacuum capacitance of the grid edge along axis ``n``
    starting at ``pos`` (eps0 * dual area / length, mm grid -> F), written
    from openEMS's GetDiscDelta rules restated here — not the deck's."""
    def prim(l, i):
        return (l[i + 1] - l[i]) if i < len(l) - 1 else (l[-1] - l[-2])

    def dual(l, i):
        if i == 0:
            return l[1] - l[0]
        mid_hi = (0.5 * (l[i] + l[i + 1]) if i < len(l) - 1
                  else l[-1] + 0.5 * (l[-1] - l[-2]))
        return mid_hi - 0.5 * (l[i - 1] + l[i])
    a1, a2 = (n + 1) % 3, (n + 2) % 3
    return (EPS0 * dual(lines[a1], pos[a1]) * dual(lines[a2], pos[a2])
            / prim(lines[n], pos[n]) * 1e-3)


def _note_numbers(info):
    """The time-step note's numbers, parsed: (t, dt_reduced_ps, dt0_ps,
    nrts_from, nrts_to, cost), or None when the note is missing."""
    import re
    for n in info.get("notes") or ():
        m = re.search(r"time step is ([0-9.eE+-]+) x openEMS's own \(([0-9.eE+-]+)"
                      r" ps instead of ([0-9.eE+-]+) ps\).*NrTS was raised "
                      r"from (\d+) to (\d+).*takes about ([0-9.eE+-]+) x as "
                      r"long", n)
        if m:
            return (float(m.group(1)), float(m.group(2)), float(m.group(3)),
                    int(m.group(4)), int(m.group(5)), float(m.group(6)))
    return None


def main():
    import numpy as np
    L = _load("lumped")
    R = _load("load_readout")

    # 1. ---------------------------------------------------------------
    print("-- 1. the deck block and openEMS's time step")
    blk = "\n".join(L.deck_block())
    ns = {"os": os}
    try:
        exec(compile(blk, "deck_block", "exec"), ns)
        ok = True
    except Exception as exc:                                   # noqa: BLE001
        ok = False
    check("the pasted block runs on its own with nothing but the deck's os",
          ok and callable(ns.get("_ld_build")))
    check("...and names the same environment hooks and record file the "
          "runner and gate use",
          all(s in blk for s in (L.LOAD_DT_ENV, L.GUARD_HOOK_ENV,
                                 L.INFO_FILE, '"load_ut_{0}"',
                                 '"load_it_{0}"')))
    frozen = json.load(open(os.path.join(
        _HERE, "data", "openems_lumped_guard", "grids.json")))
    for name, rec in sorted(frozen.items()):
        dt = ns["_ld_dt0"](rec["lines_mm"], 1e-3)
        ref = rec["dt_openems_s"]
        check("time step on the frozen '{0}' grid = openEMS's own print, to "
              "its 6 digits ({1:.6g} s)".format(name, ref),
              abs(dt - ref) <= 6e-6 * ref, "%.9g vs %.6g" % (dt, ref))
    an = [list(np.linspace(-20, 20, 41)), list(np.linspace(-30, 30, 13)),
          list(np.linspace(-10, 10, 101))]
    dt_an = ns["_ld_dt0"](an, 1e-3)
    check("...and on a 1 x 5 x 0.2 mm linspace grid (openEMS: 6.5367e-13)",
          abs(dt_an - 6.5367e-13) <= 6e-6 * 6.5367e-13, "%.9g" % dt_an)
    dip = frozen["dipole"]["lines_mm"]
    check("the time step computed in small slabs (halo rows) equals the "
          "whole-grid one", abs(ns["_ld_dt0"](dip, 1e-3, max_cells=500)
                                - ns["_ld_dt0"](dip, 1e-3)) == 0.0)

    # 2. ---------------------------------------------------------------
    print("-- 2. snapping and grid-edge capacitance")
    rng = np.random.RandomState(3)
    lines = sorted(rng.uniform(-10, 10, 25).tolist())
    bad = 0
    for v in rng.uniform(lines[0], lines[-1], 200):
        k, inside = L._ld_snap(lines, v)
        near = min(range(len(lines)), key=lambda i: abs(lines[i] - v))
        if not inside or k != near:
            bad += 1
    check("a value snaps to the NEAREST line, as openEMS places an element "
          "(200 random values)", bad == 0, "%d wrong" % bad)
    check("...and outside the grid says so",
          L._ld_snap(lines, -11.0) == (0, False)
          and L._ld_snap(lines, 11.0) == (len(lines) - 1, False))
    g = [[-3.0, -1.0, 0.0, 0.5, 2.0, 4.0]] * 3
    P = [L._ld_deltas(l)[0] for l in g]
    D = [L._ld_deltas(l)[1] for l in g]
    cv, cn = L._ld_edge_c(_CSX(), g, P, D, 2, [2, 2, 2], 1e-3, 2)
    exp = EPS0 * (0.5 * (1.0 + 0.5)) * (0.5 * (1.0 + 0.5)) / 0.5 * 1e-3
    check("C of a z edge = eps0 * dual area / length, in air (C_natural = "
          "C_vacuum)", abs(cv - exp) <= 1e-12 * exp and cn == cv,
          "%.6g vs %.6g" % (cv, exp))
    sub = _CSX(lambda pt: 4.4 if pt[2] < 0.0 else 1.0)
    cv, cn = L._ld_edge_c(sub, g, P, D, 0, [2, 2, 2], 1e-3, 2)
    w_up, w_dn = P[2][2], P[2][1]
    eeff = (w_up * 1.0 + w_dn * 4.4) / (w_up + w_dn)
    check("an x edge ON a substrate's surface: openEMS's quarter-cell "
          "average, eps_eff = %.4f" % eeff,
          abs(cn / cv - eeff) <= 1e-12, "%.6g" % (cn / cv))

    # 3. ---------------------------------------------------------------
    print("-- 3. the guard")
    lines = _uniform()
    sp = _spec(L, form="series", R=1000.0, L=20e-9,
               typed={"R": 1000.0, "L": 20e-9, "C": 0.0})
    info, err, csx, fdtd, out = _build(L, [sp])
    rec = info["loads"][0]
    cvac = EPS0 * 1e-3
    w = 2 * math.pi * 1.5e9
    cut = 1 / (w * math.hypot(1000.0, w * 20e-9) * 20.0)
    kk = 1.5 * 0.64 * C0 ** 2 * 2 / 1e-6
    dt0 = info["dt0_s"]
    t_exp = math.sqrt((cut / cvac) / kk) / dt0
    mag = 10 ** (math.floor(math.log10(t_exp)) - 2)
    t_exp = math.floor(t_exp / mag) * mag
    check("series R 1 k + L 20 nH in a 1 mm cube: openEMS's Z_FACT cut "
          "(ratio %.4f) and the law's coefficient" % (cut / cvac),
          abs(rec["ratio_min"] - cut / cvac) <= 1e-9
          and abs(rec["k_req"] - kk) <= 1e-9 * kk,
          "%.6g %.6g" % (rec["ratio_min"], rec["k_req"]))
    check("...the factor t = sqrt(ratio / K) / dt, three figures rounded "
          "DOWN (%.3g)" % t_exp, abs(info["t"] - t_exp) <= 1e-12 * t_exp,
          "%r" % info["t"])
    check("...openEMS gets that factor and NrTS = ceil(30000 / t) (%d)"
          % math.ceil(30000 / t_exp),
          ("factor", info["t"]) in fdtd.calls
          and ("nrts", math.ceil(30000 / info["t"])) in fdtd.calls
          and info["nrts"] == math.ceil(30000 / info["t"]))
    el = [c for c in csx.log if c[0] == "element"]
    check("...and exactly R and L, LEtype 1 (series), never a 0",
          len(el) == 1 and el[0][2] == {"ny": "z", "caps": True, "LEtype": 1,
                                        "R": 1000.0, "L": 20e-9},
          repr(el[0][2]) if el else "none")
    pr = sorted(c[1] for c in csx.log if c[0] == "probe")
    check("...with its two probes, built like a lumped port's",
          pr == ["load_it_1", "load_ut_1"], repr(pr))
    g = L.parse_guard_line([ln for ln in out.splitlines()
                            if ln.startswith(L.GUARD_PREFIX)][0])
    check("the GUARD line carries dt0, t and each load's (ratio, K)",
          g and abs(g["t"] - info["t"]) < 1e-12 and g["need"]
          and abs(g["need"][0][1] - rec["ratio_min"]) <= 1e-8
          and g["guard"] == "on")
    dt_ok = info["t"] * dt0
    check("the runner's check: the step the guard chose passes, 1 % more "
          "does not", not L.guard_violations(g, dt_ok)
          and L.guard_violations(g, dt_ok * 1.01))
    check("...and a guard switched OFF is never second-guessed",
          not L.guard_violations(dict(g, guard="off"), dt_ok * 10))
    # The note's NUMBERS, not just its words (review, 2026-10-21: a note
    # printing the un-raised NrTS and t in place of 1/t passed this check
    # when it looked for "time step is" and "takes about" only).
    nn = _note_numbers(info)
    check("the notes state the factor, the NrTS raised and the run-time cost "
          "— and the numbers are the run's: t, t x dt0, dt0, NrTS asked -> "
          "set, cost 1/t (to the printed digits)",
          nn is not None
          and abs(nn[0] - float("%.3g" % info["t"])) <= 1e-12
          and abs(nn[1] - float("%.4g" % (info["t"] * dt0 * 1e12))) <= 1e-9
          and abs(nn[2] - float("%.4g" % (dt0 * 1e12))) <= 1e-9
          and nn[3] == info["nrts_asked"] == 30000
          and nn[4] == info["nrts"] == math.ceil(30000 / info["t"])
          and abs(nn[5] - float("%.2g" % (1.0 / info["t"]))) <= 1e-9,
          repr(nn))
    info2, _e, _c, fdtd2, _o = _build(L, [sp], **{L.LOAD_DT_ENV: repr(
        2 * dt0)})
    check("a measured step handed back by the runner is used (src measured, "
          "a smaller factor)", info2["dt_source"] == "measured"
          and info2["t"] < info["t"])
    info3, _e, _c, fdtd3, _o = _build(L, [sp], **{L.GUARD_HOOK_ENV: "off"})
    check("the gate hook switches the guard off: t = 1, NrTS untouched",
          info3["t"] == 1.0 and not fdtd3.calls)
    big = _spec(L, form="series", R=1e5, L=2e-7,
                typed={"R": 1e5, "L": 2e-7, "C": 0.0})
    _i, err, _c, _f, _o = _build(L, [big])
    check("below t = 0.25 the deck REFUSES, with geometry advice",
          err is not None and str(err).startswith("EMStudio: REFUSED")
          and "longer" in str(err) and "LINE" in str(err))
    pc = _spec(L, form="parallel", R=50.0, C=1e-15,
               typed={"R": 50.0, "L": 0.0, "C": 1e-15})
    _i, err, _c, _f, _o = _build(L, [pc])
    check("a parallel C below the gap's own capacitance is REFUSED (openEMS "
          "would skip it)", err is not None and "LESS" in str(err))
    # ON A SUBSTRATE (review, 2026-10-21: every check of the floor and of
    # the C passed for a lone inductor ran in air, where natural = vacuum,
    # so a guard that used the VACUUM value passed them all). An x edge on
    # the surface of an eps_r 4.4 half-space: openEMS's quarter-cell average
    # gives eps_eff (1 + 4.4) / 2 = 2.7 on this uniform grid.
    sub = _CSX(lambda pt: 4.4 if pt[2] < 0.0 else 1.0)
    c_vac_x = _g_edge_cvac(_uniform(), 0, [10, 10, 10])
    c_nat_x = 2.7 * c_vac_x
    mid_c = 0.5 * (c_vac_x + c_nat_x)
    pcs = _spec(L, form="parallel", R=50.0, C=mid_c, axis=0,
                start=[0.0, 0.0, 0.0], stop=[1.0, 0.0, 0.0],
                typed={"R": 50.0, "L": 0.0, "C": mid_c})
    _i, err, _c, _f, _o = _build(L, [pcs], csx=sub)
    check("ON A SUBSTRATE: a parallel C between the edge's vacuum (%.3g fF) "
          "and natural (%.3g fF) capacitance is REFUSED — the floor counts "
          "the dielectric" % (c_vac_x * 1e15, c_nat_x * 1e15),
          err is not None and "LESS" in str(err),
          str(err)[:100] if err else "accepted")
    los = _spec(L, form="parallel", L=1e-7, pass_cnat=True, axis=0,
                start=[0.0, 0.0, 0.0], stop=[1.0, 0.0, 0.0],
                typed={"R": 0.0, "L": 1e-7, "C": 0.0})
    # A FRESH fake substrate: the fake CSX logs every call, and sharing the
    # one above made this check fail whenever the floor check's element was
    # (wrongly) accepted — two checks failing for one defect, the second for
    # the wrong reason (seen in the review round's mutant N15).
    sub2 = _CSX(lambda pt: 4.4 if pt[2] < 0.0 else 1.0)
    _i, _e, csxs, _f, _o = _build(L, [los], csx=sub2)
    els = [c for c in csxs.log if c[0] == "element"]
    check("ON A SUBSTRATE: an inductor alone gets C = the edge's NATURAL "
          "capacitance (%.4g fF, dielectric included), not its vacuum one"
          % (c_nat_x * 1e15),
          len(els) == 1 and abs(els[0][2].get("C", 0) - c_nat_x)
          <= 1e-9 * c_nat_x, repr(els[0][2]) if els else "none")
    lo = _spec(L, form="parallel", L=1e-7, pass_cnat=True,
               typed={"R": 0.0, "L": 1e-7, "C": 0.0})
    info4, _e, csx4, _f, _o = _build(L, [lo])
    el = [c for c in csx4.log if c[0] == "element"][0]
    check("an inductor alone is written PARALLEL with C = the gap's own "
          "capacitance (%.4g fF)" % (cvac * 1e15),
          el[2].get("LEtype") == 0 and abs(el[2].get("C", 0) - cvac)
          <= 1e-12 * cvac and info4["t"] == 1.0, repr(el[2]))
    # A label the Windows pipe cannot encode: the deck prints its notes to a
    # stream in the locale's code page, and an 'Ω' there used to be a
    # UnicodeEncodeError on the very line meant to inform the user. Here the
    # stream is strict ASCII; the notes in loads_info.json keep the label.
    uni = _spec(L, form="series", R=1000.0, L=20e-9, label="Choke 2kΩ — A",
                typed={"R": 1000.0, "L": 20e-9, "C": 0.0})
    raw = io.BytesIO()
    strict = io.TextIOWrapper(raw, encoding="ascii", errors="strict")
    with tempfile.TemporaryDirectory(prefix="lg_") as tmpu:
        try:
            with contextlib.redirect_stdout(strict):
                infou = L._ld_build(_CSX(), _FDTD(), _Mesh(_uniform()), [uni],
                                    1.5e9, 30000, tmpu)
            strict.flush()
            err_u = None
        except Exception as exc:                               # noqa: BLE001
            infou, err_u = None, exc
    printed = raw.getvalue().decode("ascii", "replace")
    check("a load label the console cannot encode (an ohm sign, a dash) "
          "never crashes the deck: printed as ASCII, kept whole in the "
          "notes it records", err_u is None and "load 'Choke 2k? - A'"
          in printed and infou is not None
          and any("Choke 2kΩ — A" in n for n in infou["notes"]),
          repr(err_u) if err_u else printed[:100])
    big_u = _spec(L, form="series", R=1e5, L=2e-7, label="Choke Ω",
                  typed={"R": 1e5, "L": 2e-7, "C": 0.0})
    _i, err, _c, _f, _o = _build(L, [big_u])
    check("...and a refusal naming such a load is ASCII too",
          err is not None and "load 'Choke ?'" in str(err)
          and all(ord(ch) < 128 for ch in str(err)), str(err)[:80])
    # THE GUARD'S CHOICES ACROSS EDGES AND CELLS, against brute force here
    # (review, 2026-10-21: on a uniform cube min, max, the cell before and
    # the cell after are all one value, so a guard that took the LARGER
    # neighbouring cell, or the BEST edge of a box, passed). A ragged grid
    # around a 3-edge series box along z: the cells on either side of each
    # edge differ, and so do the edges.
    rg = [[-6.0, -4.0, -2.5, -1.7, -0.4, 0.0, 0.9, 2.6, 4.0, 6.0],
          [-6.0, -4.5, -3.0, -1.2, 0.0, 0.35, 1.9, 3.5, 6.0],
          [-6.0, -4.0, -2.0, -1.0, 0.0, 0.8, 2.0, 4.0, 6.0]]
    rb = _spec(L, kind="box", form="series", R=600.0, L=2e-8,
               start=[-1.7, 0.0, 0.0], stop=[0.9, 0.0, 0.8],
               typed={"R": 600.0, "L": 2e-8, "C": 0.0})
    infor, err_r, _c, _f, _o = _build(L, [rb], lines=rg)
    recr = infor["loads"][0] if infor else {}
    # brute force: every z edge of the box, its OWN vacuum C, openEMS's
    # Z_FACT cut, and the law's K from the SMALLER cell on each side.
    wfx = 2 * math.pi * 1.5e9
    # the box's edges: every x line inside it (-1.7, -0.4, 0 and 0.9 — the
    # deck fits a box's sides onto the lines inside it), y = 0, z 0..0.8
    ix = [i for i, v in enumerate(rg[0]) if -1.7 - 1e-9 <= v <= 0.9 + 1e-9]
    iy, iz = rg[1].index(0.0), rg[2].index(0.0)
    npar, n0 = len(ix), 1
    zmin = math.hypot(600.0 * npar / n0, wfx * 2e-8 * npar / n0)
    best = None
    for i in ix:
        cv = _g_edge_cvac(rg, 2, [i, iy, iz])
        cut = cv if 1 / (wfx * cv) >= 20 * zmin else 1 / (wfx * zmin * 20)
        da = min(rg[0][i] - rg[0][i - 1], rg[0][i + 1] - rg[0][i]) * 1e-3
        db = min(rg[1][iy] - rg[1][iy - 1], rg[1][iy + 1] - rg[1][iy]) * 1e-3
        kk_ = 1.5 * 0.64 * C0 ** 2 * (1 / da ** 2 + 1 / db ** 2)
        if best is None or (cut / cv) / kk_ < best[0] / best[1]:
            best = (cut / cv, kk_)
    check("a 4-edge series box on a RAGGED grid: the guard's requirement is "
          "the WORST edge's, each edge's K from the SMALLER cell on either "
          "side of it (brute force: ratio %.4g, K %.4g)" % best,
          err_r is None and abs(recr.get("ratio_min", 0) - best[0])
          <= 1e-9 * best[0] and abs(recr.get("k_req", 0) - best[1])
          <= 1e-9 * best[1],
          "%r %r" % (recr.get("ratio_min"), recr.get("k_req")))

    # THE WHOLE GAP's capacitance (review, 2026-10-21: it was checked by
    # shape only — "more than the own edge" — and never against a value,
    # and no FAST spec set gap_lo / gap_hi). A line at x = 0 across a z gap
    # whose conductor faces span x -2..2: the other four x lines' edges
    # stay air capacitors beside the element; openEMS's sum (edges in one
    # plane add, planes in series) brute-forced here.
    gl = _spec(L, form="parallel", R=50.0, typed={"R": 50.0, "L": 0.0, "C": 0.0},
               gap_lo=[-2.0, 0.0, 0.0], gap_hi=[2.0, 0.0, 1.0])
    infog, err_g, _c, _f, _o = _build(L, [gl], lines=rg)
    recg = infog["loads"][0] if infog else {}
    planes = []
    for iz_ in range(rg[2].index(0.0), rg[2].index(0.8) + 1):
        if rg[2][iz_] >= 0.8 - 1e-9:
            break
        planes.append(sum(_g_edge_cvac(rg, 2, [i, iy, iz_])
                          for i in range(len(rg[0]))
                          if -2.0 - 1e-9 <= rg[0][i] <= 2.0 + 1e-9))
    g_exp = 1.0 / sum(1.0 / c for c in planes)
    check("a LINE's whole-gap capacitance = every grid edge across the "
          "conductor faces it joins, openEMS's way (brute force %.4g fF, "
          "%d lines across)" % (g_exp * 1e15, sum(
              1 for v in rg[0] if -2 - 1e-9 <= v <= 2 + 1e-9)),
          err_g is None and abs(recg.get("shunt_total_f", 0) - g_exp)
          <= 1e-9 * g_exp and recg.get("gap_lines") == 4,
          "%r, %r lines" % (recg.get("shunt_total_f"), recg.get("gap_lines")))
    check("...and its notes say how much is the line's own edge and how much "
          "the rest, and advise a box (the gap is more than two lines wide)",
          infog is not None and any(
              "in all:" in n and "rest of the gap" in n for n in infog["notes"])
          and any("draw a BOX" in n for n in infog["notes"]))
    bx = _spec(L, kind="box", form="parallel", R=50.0,
               typed={"R": 50.0, "L": 0.0, "C": 0.0},
               start=[-2.6, 0.0, 0.0], stop=[2.4, 0.0, 1.0])
    _i, _e, csx5, _f, _o = _build(L, [bx])
    el = [c for c in csx5.log if c[0] == "element"][0]
    check("a box's sides are fitted onto the grid lines INSIDE it (x -2.6.."
          "2.4 -> -2..2), the lines a conductor's metal covers",
          el[3][0] == -2.0 and el[4][0] == 2.0, repr((el[3], el[4])))

    # 4. ---------------------------------------------------------------
    print("-- 4. the openEMS version rule")
    table = [("0.37.0rc1", True), ("0.37.0rc1.post1.dev1+g511570109", True),
             ("v0.37.0-rc1", True), ("0.37.0", True), ("0.37.1", True),
             ("1.0.0", True), ("0.0.36", False),
             ("0.0.36.post12+gabcdef", False), ("0.37.0.dev3", False),
             ("0.0.37.dev5", False), ("", False), (None, False),
             ("unknown", False)]
    wrong = [(v, ok) for v, ok in table if L.version_ok(v) != ok]
    check("v0.37.0-rc1 and later pass; 0.0.36 builds, dev builds before the "
          "tag and an unreadable version are refused", not wrong, repr(wrong))
    # "or ''": a refusal that returns None must FAIL this check by name,
    # not crash the gate (a mutant did, 2026-10-20).
    msg = L._ld_version_refusal("0.0.36") or ""
    check("...with a REFUSED line quoting the version found (and none for "
          "v0.37.0rc1 itself)",
          msg.startswith("EMStudio: REFUSED") and "'0.0.36'" in msg
          and "v0.37.0-rc1" in msg
          and L._ld_version_refusal("0.37.0rc1") is None, msg[:80])

    msg0 = L._ld_version_refusal("0.0.0") or ""
    check("...and a package that reports NO version ('0.0.0', missing "
          "metadata) is refused naming the metadata, not an old openEMS",
          msg0.startswith("EMStudio: REFUSED") and "no usable version" in msg0
          and "'0.0.0'" in msg0, msg0[:90])

    # 5. ---------------------------------------------------------------
    print("-- 5. the runner's patterns, on openEMS's own lines")
    nan_line = ("[@        4s] Timestep:         2030 || Speed:   83.5 MC/s "
                "(1.992e-03 s/TS) || Energy: ~  -nan (- 0.00dB)")
    ok_line = ("[@        8s] Timestep:         4059 || Speed:   74.5 MC/s "
               "(1.983e-03 s/TS) || Energy: ~4.05e-20 (-51.63dB)")
    check("a NaN energy line is recognised, a normal one is not",
          L.NAN_ENERGY_RE.search(nan_line)
          and L.NAN_ENERGY_RE.search(nan_line.replace("-nan", "inf"))
          and not L.NAN_ENERGY_RE.search(ok_line))
    fault = ("Operator::Calc_LumpedElements(): Warning: Lumped Element "
             "capacity is too small for its size! skipping.  ID: 6 @ "
             "Property: load_3")
    port = ("Operator::Calc_LumpedElements(): Warning: Lumped Element "
            "snapping failed! Dimension is: 0 skipping.  ID: 6 @ Property: "
            "port_resist_1")
    r0 = ("Operator_Ext_LumpedRLC::BuildExtension(): Warning: R = 0 in a "
          "parallel circuit would be a short circuit; use AddMetal() for an "
          "intentional short. Treating as absent (open). ID: 5 @ Property: "
          "load_1")
    m = L.LOAD_FAULT_RE.search(fault)
    check("openEMS's 'capacity is too small ... skipping' and 'R = 0' about "
          "a load are load faults (load 3, load 1); a port's is not",
          m and m.group(1) == "3" and L.LOAD_FAULT_RE.search(r0).group(1)
          == "1" and not L.LOAD_FAULT_RE.search(port))
    un = "Unused primitive (type: Box) detected in property: load_ut_2!"
    check("an unused load probe or element names its load",
          L.LOAD_UNUSED_RE.search(un).group(1) == "2"
          and L.LOAD_UNUSED_RE.search(un.replace("load_ut_2", "load_4"))
          .group(1) == "4")
    m = L.TIMESTEP_RE.search("FDTD timestep is: 2.01965e-12 s; Nyquist rate")
    check("openEMS's time step line is read", m and float(m.group(1))
          == 2.01965e-12)

    # 6. ---------------------------------------------------------------
    print("-- 6. the written form, the Fixed refusal, the circuit")
    bad = []
    for lt in ("Series R-L-C", "Parallel R-L-C"):
        for r, l, c in ((50, 0, 0), (0, 2e-8, 0), (0, 0, 1e-12)):
            f = L.written_form(lt, r, l, c)
            vals = [f[k] for k in ("R", "L", "C")]
            if f["form"] != "parallel" or any(v == 0 for v in vals) \
                    or f["pass_cnat"] != (l > 0):
                bad.append((lt, r, l, c, f))
    check("one element alone -> PARALLEL, absent ones None (never 0); an "
          "inductor alone gets the gap's C", not bad, repr(bad)[:150])
    f = L.written_form("Series R-L-C", 10, 2e-8, 1.5e-12)
    f2 = L.written_form("Parallel R-L-C", 200, 1e-8, 0)
    check("two or more stay as typed (series RLC series; parallel R+L "
          "parallel, C passed)", f["form"] == "series" and not f["pass_cnat"]
          and f2["form"] == "parallel" and f2["pass_cnat"]
          and f2["C"] is None)
    errs = 0
    for args in (("Series R-L-C", 0, 0, 0), ("Fixed R + jX", 10, 0, 0)):
        try:
            L.written_form(*args)
        except ValueError:
            errs += 1
    check("an all-zero load and a Fixed R + jX are refused by the rule",
          errs == 2)
    txt = L.fixed_refusal("X", 10.0, 40.0, 9e8)
    txt2 = L.fixed_refusal("X", 0.0, -40.0, 9e8)
    check("Fixed R + jX's refusal gives L = X/(2 pi f0) = 7.074 nH and "
          "C = -1/(2 pi f0 X) = 4.421 pF",
          "7.074 nH" in txt and "4.421 pF" in txt2)
    w = 2 * math.pi * 1e9
    zs = L.circuit_z("Series R-L-C", 10, 2e-8, 1e-12, 1e9)
    zp = L.circuit_z("Parallel R-L-C", 200, 1e-8, 2.533e-12, 1e9)
    check("the circuit impedance as typed (series and parallel)",
          abs(zs - complex(10, w * 2e-8 - 1 / (w * 1e-12))) < 1e-9
          and abs(zp - 1 / (1 / 200 + 1 / (1j * w * 1e-8)
                            + 1j * w * 2.533e-12)) < 1e-9)

    # 7. ---------------------------------------------------------------
    print("-- 7. the read-out (result.load_power)")
    freqs = [0.5e9 + 0.1e9 * k for k in range(11)]
    rec = {"name": "load_1", "k": 1, "obj": "EMLoad", "label": "Coil",
           "edge": "Gap:Edge1", "load_type": "Parallel R-L-C",
           "typed": {"R": 200.0, "L": 1e-8, "C": 2.533e-12},
           "form": "parallel", "R": 200.0, "L": 1e-8, "C": 2.533e-12,
           "shunt_own_f": 2.533e-12}
    info = {"loads": [rec]}
    rows = []
    for f in freqs:
        w = 2 * math.pi * f
        y = 1 / 200.0 + 1 / (1j * w * 1e-8) + 1j * w * 2.533e-12
        v = 3.0 + 1.0j
        i = -v * y               # the port convention: a passive load reads -Z
        rows.append((f, v, i, 0.05))     # a share of 0.5: passive
    lp = R.build(info, {"load_1": rows})
    keys = {"solver", "freq_hz", "ref_power_w", "pin_w", "loads", "budget",
            "check"}
    check("the contract's keys, solver 'openems', one value per frequency",
          set(lp) == keys and lp["solver"] == "openems"
          and len(lp["loads"][0]["p_w"]) == len(freqs))
    check("probes exactly on the model: every frequency passes its check",
          all(lp["check"]["ok_per_freq"]) and lp["check"]["worst"] < 1e-9)
    p_exp = 0.5 * abs(3 + 1j) ** 2 / 200.0 / 0.05
    v_exp = abs(3 + 1j) * math.sqrt(1 / 0.05)
    L0 = lp["loads"][0]
    check("per 1 W delivered: P = |V|^2 / 2R / pin, V by sqrt(1/pin)",
          abs(L0["p_w"][0] - p_exp) <= 1e-9 * p_exp
          and abs(L0["v_pk_v"][0] - v_exp) <= 1e-9 * v_exp
          and abs(L0["share"][0] - p_exp) <= 1e-9 * p_exp)
    # The shared contract's stress shape: ONE key, the typed form, whose
    # entries are lists (one value per frequency, like every other per-load
    # field) or None for an absent element — the shape the NEC-2 read-out
    # produces too, so one Loads tab reads both.
    stp = L0["stress"]
    check("stress is {'parallel': {i_r, i_l, i_c}}, each a list of one value "
          "per frequency", set(stp) == {"parallel"}
          and set(stp["parallel"]) == {"i_r", "i_l", "i_c"}
          and all(isinstance(v, list) and len(v) == len(freqs)
                  for v in stp["parallel"].values()), repr(stp)[:150])
    st = stp["parallel"]
    w0 = 2 * math.pi * freqs[0]
    vr = v_exp / math.sqrt(2)
    check("parallel stress: branch rms currents V/R, V/wL, V wC",
          abs(st["i_r"][0] - vr / 200) < 1e-9
          and abs(st["i_l"][0] - vr / (w0 * 1e-8)) < 1e-9
          and abs(st["i_c"][0] - vr * w0 * 2.533e-12) < 1e-9)
    rows2 = list(rows)
    f5, v5, i5, p5 = rows2[5]
    rows2[5] = (f5, v5, i5 * 1.10, p5)       # 10 % off at ONE frequency
    lp2 = R.build(info, {"load_1": rows2})
    ok2 = lp2["check"]["ok_per_freq"]
    st2 = lp2["loads"][0]["stress"]["parallel"]
    check("one frequency 10 % off the element is NaN there and ONLY there "
          "(stress included), with a reason", ok2.count(False) == 1
          and not ok2[5]
          and math.isnan(lp2["loads"][0]["p_w"][5])
          and not math.isnan(lp2["loads"][0]["p_w"][4])
          and all(math.isnan(v[5]) and not math.isnan(v[4])
                  for v in st2.values())
          and "'Coil'" in lp2["check"]["reason"], lp2["check"]["reason"])
    rows6 = list(rows)
    f3, v3, i3, _p3 = rows6[3]
    rows6[3] = (f3, v3, i3, 0.0)            # the feed took NO power here
    try:
        lp6, why6 = R.build(info, {"load_1": rows6}), ""
    except Exception as exc:                                   # noqa: BLE001
        lp6, why6 = None, "{0}: {1}".format(type(exc).__name__, exc)
    ok6 = lp6["check"]["ok_per_freq"] if lp6 else []
    check("a frequency whose feed accepted no power is NaN there and only "
          "there, the reason saying so (never a division by it)",
          lp6 is not None and ok6.count(False) == 1 and not ok6[3]
          and math.isnan(lp6["loads"][0]["v_pk_v"][3])
          and "accepted no power" in lp6["check"]["reason"],
          (lp6["check"]["reason"] if lp6 else why6)[:100])
    rows3 = [(f, v, i, 1e-4) for f, v, i, _p in rows]
    lp3 = R.build(info, {"load_1": rows3})
    check("loads taking more than all the delivered power: NaN everywhere",
          not any(lp3["check"]["ok_per_freq"])
          and "more than all" in lp3["check"]["reason"])
    # A LOSSLESS trap (parallel L C, no R) whose probes carry a small phase
    # error, inside the V/I tolerance, that makes -0.5 Re(V I*) come out at
    # +11 % or -10 % of the delivered power: MEASURED on the gate's saved
    # parallel 100 nH run (review, 2026-10-21) — 0.1136 of the power "in" a
    # lossless coil, its check OK. The power is the ELEMENT's (from V and
    # the element as written): exactly 0, whatever the probes' phase.
    lc = dict(rec, typed={"R": 0.0, "L": 1e-8, "C": 2.533e-12}, R=None)
    for sign, tag_ in ((-1.0, "negative"), (1.0, "positive")):
        rows5 = []
        for f in freqs:
            w = 2 * math.pi * f
            y = 1 / (1j * w * 1e-8) + 1j * w * 2.533e-12
            y_bad = y + sign * 0.03 * abs(y)     # a spurious conductance
            v = 3.0 + 1.0j
            p_bad = 0.5 * abs(v) ** 2 * 0.03 * abs(y)
            rows5.append((f, v, -v * y_bad, p_bad / 0.11))   # |Re VI*| 11 %
        lp5 = R.build({"loads": [lc]}, {"load_1": rows5})
        check("a LOSSLESS trap whose probes read a 3 %% %s conductance (V/I "
              "check passes; the probes' Re(V I*) would be %s11 %% of the "
              "delivered power): its share is exactly 0 at every frequency — "
              "the element's power, never the probes'" % (
                  tag_, "-" if sign < 0 else "+"),
              lp5["check"]["worst"] < R.lumped.READOUT_Z_TOL
              and all(lp5["check"]["ok_per_freq"])
              and all(x == 0.0 for x in lp5["loads"][0]["share"]),
              repr(lp5["loads"][0]["share"][:3]))
    # A SERIES R-L-C as written: P = 0.5 |V / Z_element|^2 R, from the
    # voltage across it (the probe current also carries the cell's own
    # capacitive current, which takes no power).
    sr = dict(rec, load_type="Series R-L-C", form="series", R=30.0, L=2e-8,
              C=1.5e-12, typed={"R": 30.0, "L": 2e-8, "C": 1.5e-12},
              shunt_own_f=5e-15)
    rows7 = []
    for f in freqs:
        w = 2 * math.pi * f
        z = 30.0 + 1j * w * 2e-8 + 1 / (1j * w * 1.5e-12)
        v = 2.0 - 0.5j
        rows7.append((f, v, -v * (1 / z + 1j * w * 5e-15), 0.5))
    lp7 = R.build({"loads": [sr]}, {"load_1": rows7})
    w7 = 2 * math.pi * freqs[4]
    z7 = 30.0 + 1j * w7 * 2e-8 + 1 / (1j * w7 * 1.5e-12)
    p7 = 0.5 * abs((2.0 - 0.5j) / z7) ** 2 * 30.0
    check("a series R-L-C's power is 0.5 |V / Z_element|^2 R per 1 W "
          "delivered (%.5g W)" % (p7 / 0.5),
          all(lp7["check"]["ok_per_freq"])
          and abs(lp7["loads"][0]["p_w"][4] - p7 / 0.5) <= 1e-9 * p7 / 0.5,
          repr(lp7["loads"][0]["p_w"][4]))
    # The remainder's label: with more than one port it also holds what the
    # other ports' terminations absorb (review: the gate's own microstrip
    # sends most of its power out of port 2, which is not "radiated").
    lp8 = R.build(info, {"load_1": rows}, n_ports=2)
    check("the budget's remainder names the other ports' terminations when "
          "the analysis has more than one port (and only then)",
          "other ports" in lp8["budget"]["remainder_label"]
          and "other ports" not in lp["budget"]["remainder_label"])
    srec = dict(rec, load_type="Series R-L-C", form="series",
                typed={"R": 0.0, "L": 1e-8, "C": 2.533e-12}, R=None,
                shunt_own_f=1e-15)
    rows4 = []
    for f in freqs:
        w = 2 * math.pi * f
        z = 1j * w * 1e-8 + 1 / (1j * w * 2.533e-12)
        y = 1 / z + 1j * w * 1e-15
        rows4.append((f, 2.0 + 0j, -2.0 * y, 10.0))
    lp4 = R.build({"loads": [srec]}, {"load_1": rows4})
    check("a series LC through its own resonance (1 GHz) is judged on the "
          "element's size, not on a zero: every frequency passes",
          all(lp4["check"]["ok_per_freq"]), lp4["check"]["reason"])
    s4 = lp4["loads"][0]["stress"]
    # 700 MHz, off the 1 GHz resonance (where |Z| -> 0 and the element's
    # current is limited only by float noise in this lossless model).
    w2 = 2 * math.pi * freqs[2]
    z2 = abs(1j * w2 * 1e-8 + 1 / (1j * w2 * 2.533e-12))
    i2 = abs(2.0) * math.sqrt(1 / 10.0) / z2     # the ELEMENT's peak current
    check("series stress: {'series': {v_r None (absent), v_l = |I| wL, v_c = "
          "|I| / wC}} from the element's own current (700 MHz)",
          set(s4) == {"series"} and s4["series"]["v_r"] is None
          and abs(s4["series"]["v_l"][2] - i2 * w2 * 1e-8)
          <= 1e-9 * i2 * w2 * 1e-8
          and abs(s4["series"]["v_c"][2] - i2 / (w2 * 2.533e-12))
          <= 1e-9 * i2 / (w2 * 2.533e-12), repr(s4)[:150])

    print("%d checks executed" % len(RAN))
    if FAILURES:
        print("OPENEMS LUMPED GUARD GATE FAILED: %d check(s): %s" % (
            len(FAILURES), FAILURES))
        return 1
    print("OPENEMS LUMPED GUARD GATE PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
