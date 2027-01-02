# SPDX-License-Identifier: LGPL-2.1-or-later
"""SOLVER gate: a lumped R/L/C load on openEMS (EMStudio::LumpedLoad).

WHY IT EXISTS. Since v1.15.0 the NEC-2 load object is also an openEMS
element: a CSXCAD LumpedElement on a LINE drawn across a gap (the feed
port's idiom) or on a BOX over a conductor's whole cross-section. openEMS
gets it wrong in ways that are SILENT — a run that goes NaN and exits 0, a
parallel R = 0 made a short, a capacitor skipped with one warning line, a
line bypassed by the metal beside it — so every number here is checked
against something OUTSIDE the writer: network theory from openEMS's own
ports, circuit formulas and the cells' capacitance computed in THIS file
from the deck's final grid, and nec2c on hand-written decks. Everything runs
through the product's own path: document -> writer -> deck -> runner.

THE MODEL (the design probe's): a 150 mm centre-fed strip dipole along z, a
2 mm wide zero-thickness PEC sheet, 0.3-1.5 GHz, a 1 mm feed gap and a 1 mm
load gap at z = 36.585 mm (the centre of segment 31 of a 41-segment wire,
for nec2c). About 148,000 cells; 8-60 s per openEMS run on 8 threads.

THE ANCHORS
1. **Network theory, exact.** A run with a second lumped PORT in the load
   gap (FullSMatrix, both excitations) gives the two-port Z matrix; every
   loaded run must then match Zin = Z11 - Z12 Z21 / (Z22 + ZL) over 0.4-1.4
   GHz within |dGamma| <= A1_TOL. ZL is the typed circuit, as the product
   must write it, in parallel with the capacitance openEMS keeps across the
   element's own grid edges — the gate computes that from the deck's grid
   (read back from openEMS's own XML) and openEMS's Z_FACT rule, never from
   the product. ⚠ The Z matrix is taken from the ports' VOLTAGES AND
   CURRENTS, with each port's own cell capacitance on the TERMINATION side:
   the plain S -> Z conversion puts it inside the network and was 0.016 off
   for a 20 nH coil on this grid (measured; the design probe's 9 fF cell hid
   it, this grid's 85 fF does not). Measured residual with it: 1e-4..1e-3.
2. **nec2c, power share.** The share of the delivered power the load takes
   at 900 MHz, from the product's per-load read-out (the element's own V/I
   probes), against nec2c on the same dipole as a 0.5 mm wire with an LD
   card on segment 31 (design probe: 0.295 vs 0.296 for 50 ohm).
3. **Two openEMS code paths.** A resistor written through the series
   extension (R 50 + a 1 uF short) and through the base operator (R 50
   alone, written parallel) must agree within A3_TOL.
4. **Stability.** With the guard OFF (a gate hook) a load far below the
   stability law must be stopped by the RUNNER at the first progress line,
   naming the load — never run to MaxTimesteps and blamed on a port; with
   it ON the same load runs, finite, meets Anchor 1, and the run's NrTS and
   time step are the scaled ones the deck announced. On a grid where the
   LOAD cell sets openEMS's time step (a 2 x 2 mm bar with a 0.2 mm load
   gap, shorter than the thirds-rule slivers EMStudio's mesh puts beside
   every conductor end — the critic's demand; his u2 family went NaN at the
   0.50 the design called safe) the stability law is tested from both
   sides with the guard off — NaN at half of it, finite at 1.6 x — and the
   half-law load runs finite with the guard on. A dielectric under the
   smallest cells makes openEMS's step larger than the deck's air copy:
   the runner must notice and re-run once with the measured step (on the
   microstrip, section 9).
5. **Box loads.** A strip-wide box meets Anchor 1 against a box port; a box
   over an UNCUT strip equals the box across a gap; a line and a box on a
   10 mm strip stay within LINE_BOX_TOL of each other, and the line's notes
   report the whole gap's capacitance and advise a box.
6. **Refusals**, each on message and type; and the decks with NO load are
   byte-identical to v1.14.0's (frozen here).
7. **A microstrip cut by the load** (independent of any antenna, section
   9): a THRU run calibrates the line, then S21 = 2 Zc / (ZL + 2 Zc) x
   S21_thru, and the same fixture seen from port 1 (Gamma = ZL / (ZL +
   2 Zc) = 1 - T at the load plane — the S21 relation at the other port,
   not a separate anchor); ZL includes the gap's capacitance ON the
   substrate. Each S21 case proves it can fail (the element removed misses
   by more than the tolerance); the 3 kohm + 30 nH part is NOT checked in
   S21 (its |S21| is under the tolerance itself — an open gap passed).
8. **The read-out against exact network theory**: on every Anchor-1 line
   and box load, the per-load read-out's share of the delivered power
   equals |Z21|^2 Re(ZL) / (|Z22 + ZL|^2 Re(Zin)) within READOUT_SHARE_TOL
   (0 for a lossless load: the read-out's power is the ELEMENT's, from the
   measured voltage — the probes' Re(V I*) made a lossless coil "take"
   11 %, review 2026-10-21). Two cases again at the product's DEFAULT
   end criterion (-40 dB), against the -80 dB Z matrix. And (the owner's
   ruling of 2026-10-25: as the NEC-2 runner does) the read-out's two run
   OUTPUTS, in section 4: the one "Loads at ..." note line, at the best
   match, with the read-out's own numbers, and loads.csv in the run folder,
   every value the read-out's, byte for byte the tab's Export CSV...; then
   the runner's read-out step on a fixture from the run's own probe files —
   a refused frequency with no number in the CSV or the line, and a CSV
   that cannot be written a warning, never a failed run. 7 mutations of
   that step and of this file's CSV reader, all caught by named checks
   (record build-logs/tl-line-on-fed-edge-2026-10-20/fixup-2026-10-25/
   mutations/). Since its second review round (2026-10-26): the CSV's
   s11_abs is the port's |S11| on a one-port run (empty, header "not
   available", where the port's sweep is not the read-out's frequencies
   and on two ports); a note line that cannot be made, and an EMPTY probe
   file (which failed the run, StopIteration), are each one warning and
   never a failed run; and in sections 9 and 11 every loaded microstrip
   run's note names its sweep point "(band centre: S11 flat)" exactly
   when its S11 is flat (the word is the shared load_power.pattern_note's
   — the openEMS runner had a copy of the choice no check read). Record
   build-logs/tl-line-on-fed-edge-2026-10-20/fix2-2026-10-26/mutations/.
9. **Placement** (section 10, writer and deck plan only): loads to GROUND
   on the shipped PIFA and patch templates, a loop drawn as one object,
   a microstrip made by its MSL ports, a box picked by a face, a rectangle
   beside the conductor, a conductor cut part-way across.
10. **A load to ground through the substrate** (section 11, the critic's
   "line terminated in the load" in its shunt form, and the first load
   inside a dielectric volume): S21 = 2 / (2 + Zc dY) x S21_thru and the
   port-1 reflection, against a THRU over the same drawn ground.
Every comparison treats a NaN as infinitely wrong (_wmax); the run prints
how many checks it executed, and any LLOE_* knob that skips or loosens
something makes it PARTIAL (a non-zero exit), never PASSED.

Run:  freecadcmd tests/run_gate.py tests/validation/lumped_load_openems.py
Pass: exit 0, '<n> checks executed, 0 failed; ... overrides: none' and
'LUMPED LOAD OPENEMS GATE PASSED'.
Evidence, mutation table and the runs: build-logs/openems-lumped-element-
2026-10-20/build/.
"""

import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []
RUNS = []          # (tag, wall s, cells) of every openEMS run, for the record

C0 = 299792458.0
EPS0 = 8.85418781762e-12      # openEMS's own (tools/constants.h)

HALF = 75.0
FEED_GAP = 1.0
Z_LOAD = 150.0 / 41.0 * 10.0
F1, F2, NPTS = 300e6, 1500e6, 121
#: Every comparison over 0.4-1.4 GHz: openEMS checks its end criterion on a
#: wall-clock interval, so identical fields can stop one interval apart, and
#: that moved the 300 MHz band-edge Zin by 2.5 % in the design probe (where
#: Re(Zin) < 0 already).
INNER = (0.4e9, 1.4e9)

#: Anchor 1: |dGamma| over the inner band. Measured on this grid with the
#: exact extraction: 1e-4..1.4e-3 (the design probe's own grid: <= 0.0031).
#: A 10 % L error moves it ~0.07 (design), dropping the shunt C ~0.03.
A1_TOL = 0.005
#: Anchor 3, the two code paths: the design measured 8.5e-4.
A3_TOL = 2e-3
#: Anchor 2: nec2c against openEMS, absolute share. Measured on the build's
#: full runs: 0.0027 (50 ohm) and 0.0044 (parallel RLC); the bare dipoles
#: already differ by 1.8 % in resonance (a strip with gaps against a wire).
#: ⚠ 0.02 until the review round (2026-10-21): by nec2c's own sensitivity
#: that equals a 10 % R slip (+0.019 / +0.021 on these two cases), so each
#: case alone passed a 10 % R error one way. 0.01 still allows 2.3 x the
#: worst measured offset, and the self-check below proves a 10 % R slip on
#: the nec2c card now fails it.
A2_TOL = 0.01
#: The read-out's share of the delivered power against EXACT network theory
#: (the same port-in-gap Z matrix as Anchor 1): share = |Z21|^2 Re(ZL) /
#: (|Z22 + ZL|^2 Re(Zin)). Measured on the build's three full runs with the
#: element-power read-out (review, 2026-10-21): worst 0.001 over every line
#: and box case, 0 for every lossless load; a 10 % R slip in a resistor's
#: read-out moves the 50 ohm case's 0.62 share by ~0.06.
READOUT_SHARE_TOL = 0.005
#: (case, element) pairs whose 10 % slip Anchor 1 CANNOT see on this grid —
#: measured with the gate's own anchor1() on the build's saved runs (review,
#: 2026-10-21): the 10 ohm of the series RLC (0.0038 line, 0.0036 box) and
#: the 20 nH of the series 1 kohm + 20 nH (0.0013: the resistor and the
#: cell's capacitance decide that load). Every OTHER element of every case
#: carries its own self-check below; these are said, not claimed. The L of
#: a guarded series load is seen by sR300L100, added for that.
A1_BLIND = {("sRLC", "R"), ("sR1kL20", "L"), ("box_sRLC", "R")}
#: A line and a strip-wide box of the same 50 ohm on a conductor several
#: cells wide are DIFFERENT models (a point element beside an air gap,
#: against the element across the whole width): the critic measured 0.0117
#: at 10 mm with 1 mm cells; this product grid (MeshResolution 60, five
#: lines across, ~2.5 mm cells) measured 0.0059 with the box's sides fitted
#: inward (0.040 while they were still added as new grid lines — a
#: different box). The bound, about 3x what either grid measured, says the
#: line is not wildly off — a line shorted by metal reads 0.53 — and the
#: notes say to prefer the box.
LINE_BOX_TOL = 0.02
#: The box over an uncut strip against the box across a gap: the design
#: measured 0.66 % in Zin.
UNCUT_TOL = 0.01

#: The short-gap bar family's load gap: under the 0.33 mm thirds-rule
#: slivers EMStudio's mesh puts beside the bar's ends, so the load cell is
#: the smallest one.
SG_GAP = 0.2

#: The microstrip anchor: complex S21 within this of the closed form.
#: Measured residual 0.011-0.023 (the gap region's own discontinuity); a
#: 10 % slip in the 3 nH coil moves it 0.068.
MSL_TOL = float(os.environ.get("LLOE_MSL_TOL", "0.03"))
#: The same fixture seen from port 1: the line TERMINATED in the load (and
#: the matched line beyond it), S11 = (Z_T - Zc) / (Z_T + Zc) at the load
#: plane with Z_T = ZL + Zc — the critic's form — referred to port 1 through
#: the THRU. Measured residual 0.0064-0.0078 over three runs of the three
#: lumped cases (2026-10-21, on the build's saved runs), where a 10 % slip in
#: the 3 nH coil moves it 0.054, in the 1 pF capacitor 0.049 and in the
#: 50 ohm resistor 0.025 — so 0.02: 2.5 x the right answer's worst, and
#: under every 10 % slip measured.
MSL_S11_TOL = float(os.environ.get("LLOE_MSL_S11_TOL", "0.02"))
#: openEMS's fmax for the fixture's Z_FACT rule: the sweep's top.
F_MSL_MAX = 5e9
#: The fixture's genuine series load, sized so the guard needs t < 1 with
#: the AIR time step — and openEMS's real step, larger on the substrate,
#: needs smaller still: the runner must notice and re-run.
MSL_RL_R = float(os.environ.get("LLOE_MSL_RL_R", "3000"))
MSL_RL_L = float(os.environ.get("LLOE_MSL_RL_L", "30e-9"))

#: v1.14.0's openEMS decks for documents with no load, SHA-256 of the deck
#: text, written by that release's writer (the tree at the v1.15.0 base) on
#: the documents this file builds: the open-gap dipole, and the shipped
#: patch template. A deck without a load must not move by a byte.
FROZEN_V1140 = {
    # measured 2026-10-20 with the v1.15.0 base tree's writer (no lumped-
    # load code in it) through build/scripts/deck_identity.py; the same
    # script found all seven no-load decks it writes (both dipoles and the
    # patch, notch, horn, IFA and PIFA templates) byte-identical after.
    "dipole_open": "d4de5a971412d3b5692d7a9c74dac6b2"
                   "5a945c5a85f104f4c25c84dab9b3a8c9",
    # ⚠ RE-PINNED 2026-11-08, deliberately: the band-edge gain fix (no
    # "gain" where the port accepts too little power to measure the
    # efficiency — writer.accepted_floor) changed every openEMS deck WITH A
    # FAR FIELD by one block of lines, and the patch template has one. Proved
    # with tools/deck_snapshot.py: 12 of 14 openEMS cases moved, all by the
    # same lines, on 0.21.2 and 1.1.4, NEC-2 / Elmer / Palace and the decks
    # without a far field byte-identical (PROJECT_MEMORY 2026-11-08). The
    # dipole has no far field and keeps v1.14.0's hash. Measured twice, in
    # two folders: the hash does not depend on the path.
    # (That 2026-11-08 value, e3978f62…1a3b4e, stood until 2026-12-27.)
    # ⚠ RE-PINNED AGAIN 2026-12-27, deliberately, from e3978f62…1a3b4e: the
    # polarisation outputs (the deck also writes farfield_pol_port_<n>.csv)
    # added 18 lines to every openEMS deck WITH A FAR FIELD and removed
    # none. Proved three ways: tools/deck_snapshot.py (12 of 14 openEMS cases
    # moved, all by the same 18 lines; everything else byte-identical —
    # build-logs/polarization-2026-12-27/); the tree BEFORE that change still
    # writes e3978f62… for this template; and a diff of the two decks is 18
    # added, 0 removed. The new hash is the same under FreeCAD 26.3 and
    # 0.21.2, in two folders.
    # ⚠ It was caught LATE: the change was pushed on the strength of the
    # affected gates and the FAST tier, and only the next full --all run
    # (build-logs/full-battery-2026-12-27/, 128 ok / 1 failed — this check)
    # reached this pin. A deck change needs this gate run before the push.
    "patch_template": "1c169f9912e09eb5a0204d7c74319d0a"
                      "dd406b9b5d28886a9fe97eae80fcafc2",
}


#: Every check this run executed (the PASSED line states the count).
RAN = []
#: Environment knobs that skip sections or cases or move a tolerance. Any
#: of them set makes a run PARTIAL — never "PASSED" (review, 2026-10-21: a
#: knob left in a shell, LLOE_ONLY=anchor2 say, ran 2 checks of 125 and the
#: gate printed PASSED; run_battery passes os.environ through).
OVERRIDE_ENV = ("LLOE_ONLY", "LLOE_CASES", "LLOE_MSL_TOL", "LLOE_MSL_S11_TOL",
                "LLOE_ENDC", "LLOE_MSL_ENDC", "LLOE_MSL_RL_R", "LLOE_MSL_RL_L")


def _wmax(values, start=0.0):
    """max() that a NaN cannot hide in: a non-finite value is +inf. (Python's
    max(0.0, nan) is 0.0 and `nan > worst` is False, so an all-NaN S11 read
    Anchor 1 = 0.0, a PASS — review, 2026-10-21. "Silent NaN is the
    enemy" holds for the gate's own arithmetic too.)"""
    worst = start
    for v in values:
        v = float(v)
        if not math.isfinite(v):
            return float("inf")
        worst = max(worst, v)
    return worst


def check(msg, ok, detail=""):
    RAN.append(msg)
    line = ("  ok   " if ok else "  FAIL ") + msg + (" — " + detail if detail else "")
    try:
        import FreeCAD
        FreeCAD.Console.PrintMessage(line + "\n")
    except Exception:                                          # noqa: BLE001
        print(line)
    if not ok:
        FAILURES.append(msg)


def say(msg):
    try:
        import FreeCAD
        FreeCAD.Console.PrintMessage(msg + "\n")
    except Exception:                                          # noqa: BLE001
        print(msg)


# ---------------------------------------------------------------------------
# The gate's OWN model of what openEMS keeps across a load — written here,
# not imported from the product (lumped.py), so a wrong formula there cannot
# make this agree with it. openEMS's sources: operator.cpp (GetDiscDelta,
# EC_C = eps * dual area / edge length, SnapToMeshLine, Calc_LumpedElements'
# series/parallel sum) and operator_ext_lumpedRLC.cpp (the Z_FACT = 20 cut).
# ---------------------------------------------------------------------------
def g_deltas(l):
    n = len(l)
    prim = [l[i + 1] - l[i] for i in range(n - 1)] + [l[-1] - l[-2]]
    mids = [0.5 * (l[i] + l[i + 1]) for i in range(n - 1)] + [
        l[-1] + 0.5 * (l[-1] - l[-2])]
    dual = [l[1] - l[0]] + [mids[i] - mids[i - 1] for i in range(1, n)]
    return prim, dual


def g_snap(l, v):
    mids = [0.5 * (l[i] + l[i + 1]) for i in range(len(l) - 1)] + [
        l[-1] + 0.5 * (l[-1] - l[-2])]
    for i, m in enumerate(mids):
        if v <= m:
            return i
    return len(l) - 1


def g_own_edges(lines, start, stop, ax):
    """([(i_ax, i_a1, i_a2, C_vacuum F)], lo idx, hi idx) of the box's own
    E-field edges along ``ax``."""
    a1, a2 = (ax + 1) % 3, (ax + 2) % 3
    lo = [g_snap(lines[k], start[k]) for k in range(3)]
    hi = [g_snap(lines[k], stop[k]) for k in range(3)]
    P = [g_deltas(lines[k])[0] for k in range(3)]
    D = [g_deltas(lines[k])[1] for k in range(3)]
    out = []
    for i in range(lo[ax], hi[ax]):
        for j in range(lo[a1], hi[a1] + 1):
            for q in range(lo[a2], hi[a2] + 1):
                out.append((i, j, q,
                            EPS0 * D[a1][j] * D[a2][q] / P[ax][i] * 1e-3))
    return out, lo, hi


def g_total(edges, per_edge):
    """openEMS's sum: edges in a plane add, planes along the axis in series."""
    planes = {}
    for e, c in zip(edges, per_edge):
        planes.setdefault(e[0], []).append(c)
    return 1.0 / sum(1.0 / sum(v) for v in planes.values())


def g_cvac(lines, start, stop, ax):
    """The total vacuum capacitance of a box's own grid edges."""
    edges = g_own_edges(lines, start, stop, ax)[0]
    return g_total(edges, [e[3] for e in edges])


def g_gap_total(lines, w, zlo, zhi):
    """The vacuum capacitance of the WHOLE strip gap a line sits in: every
    z edge across the strip (x lines within its width, y = 0) between the
    gap's two grid lines — the edges a line leaves as air capacitors beside
    it (critic: a line and a box are different models). openEMS's sum:
    edges in one plane add, the planes along z are in series."""
    xs = [x for x in lines[0] if -w / 2 - 1e-6 <= x <= w / 2 + 1e-6]
    edges = []
    for x in xs:
        edges += g_own_edges(lines, [x, 0.0, zlo], [x, 0.0, zhi], 2)[0]
    return g_total(edges, [e[3] for e in edges])


def share_theory(z, zl):
    """The share of the delivered power the load takes, by exact network
    theory: with I1 = 1 the load's current is -Z21 / (Z22 + ZL), so it
    takes |Z21|^2 Re(ZL) / |Z22 + ZL|^2 / 2 of the feed's Re(Zin) / 2."""
    zin = z[0, 0] - z[0, 1] * z[1, 0] / (z[1, 1] + zl)
    return (abs(z[1, 0]) ** 2 * zl.real
            / (abs(z[1, 1] + zl) ** 2 * zin.real))


def g_case(lines, start, stop, ax, kind, r, l, c, fmax=F2):
    """(form, {R, L, C} openEMS must get, ZL(f)) for a typed load: the
    product's rules restated from the design, the capacitance from this
    file's own grid arithmetic."""
    form = g_form(kind, r, l, c)
    exp = {"R": r or None, "L": l or None, "C": c or None}
    if form == "parallel" and l and not c:
        exp["C"] = g_cvac(lines, start, stop, ax)
    kept = g_shunt(lines, start, stop, ax, form, exp["R"], exp["L"],
                   exp["C"], fmax)
    cz = exp["C"] if form == "series" else None
    return form, exp, (lambda f: g_zl(form, exp["R"], exp["L"], cz, kept, f))


def g_form(kind, r, l, c):
    """What the product must write (lumped.written_form's RULE, restated
    from the design, not imported): one element alone -> parallel; else as
    typed."""
    present = [v for v in (r, l, c) if v]
    if len(present) == 1:
        return "parallel"
    return "series" if kind.startswith("Series") else "parallel"


def g_shunt(lines, start, stop, ax, form, R, L, C, fmax):
    """The capacitance openEMS keeps across the element's own grid edges
    once it is in (vacuum: this file's loads sit in air)."""
    edges, lo, hi = g_own_edges(lines, start, stop, ax)
    n0 = hi[ax] - lo[ax]
    npar = len(edges) // n0
    cvac = [e[3] for e in edges]
    if form == "parallel":
        return C if C else g_total(edges, cvac)
    w = 2 * math.pi * fmax
    dR, dL = (R or 0) * npar / n0, (L or 0) * npar / n0
    dC = (C or 0) * n0 / npar
    zmin = math.hypot(dR, w * dL - (1 / (w * dC) if dC else 0.0))
    cut = []
    for cv in cvac:
        if zmin > 0 and 1 / (w * cv) < 20.0 * zmin:
            cv = 1 / (w * zmin * 20.0)
        cut.append(cv)
    return g_total(edges, cut)


def g_zl(form, R, L, C, c_shunt, f):
    """The load as openEMS holds it: the element, written in ``form``, in
    parallel with the capacitance kept across it (for a parallel element
    with a C, that C IS the capacitance kept)."""
    w = 2 * math.pi * f
    y = 1j * w * c_shunt
    if form == "series":
        z = complex(R or 0.0, w * (L or 0.0))
        if C:
            z += 1 / (1j * w * C)
        return 1 / (y + 1 / z)
    if R:
        y += 1 / R
    if L:
        y += 1 / (1j * w * L)
    return 1 / y


# ---------------------------------------------------------------------------
# documents, built through the product's own objects
# ---------------------------------------------------------------------------
def _sheet(doc, name, x0, x1, z0, z1, y=0.0):
    import FreeCAD
    import Part
    V = FreeCAD.Vector
    o = doc.addObject("Part::Feature", name)
    o.Shape = Part.Face(Part.makePolygon(
        [V(x0, y, z0), V(x1, y, z0), V(x1, y, z1), V(x0, y, z1), V(x0, y, z0)]))
    return o


def _line(doc, name, a, b):
    import FreeCAD
    import Part
    o = doc.addObject("Part::Feature", name)
    o.Shape = Part.makeLine(FreeCAD.Vector(*a), FreeCAD.Vector(*b))
    return o


def _box(doc, name, lo, hi):
    import FreeCAD
    import Part
    o = doc.addObject("Part::Feature", name)
    o.Shape = Part.makeBox(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2],
                           FreeCAD.Vector(*lo))
    return o


def _analysis(doc, maxts=60000, endc=-80.0, nthreads=8, mr=20):
    from emstudio.objects import analysis as A
    from emstudio.objects import solver_objs as SO
    ana = A.makeAnalysis(doc)
    # Auto-Fine Mesh (v1.18.0) out: see the note at this gate's frozen decks.
    ana.removeProperty("AutoFineMesh")
    ana.FrequencyStart = "{0!r} Hz".format(F1)
    ana.FrequencyStop = "{0!r} Hz".format(F2)
    ana.FrequencyPoints = NPTS
    ana.MeshResolution = mr
    for b in ("BoundaryXmin", "BoundaryXmax", "BoundaryYmin", "BoundaryYmax",
              "BoundaryZmin", "BoundaryZmax"):
        setattr(ana, b, "PML_8")
    sol = SO.makeSolverOpenEMS(doc, ana)
    sol.ComputeFarField = False
    sol.NearFieldPlane = "None"
    # -80 dB: Anchor 1's residual is truncation — the 100 nH load's sharp
    # 470 MHz resonance read 0.0099 at -60 dB and 0.0012 at -80 (measured),
    # every other case <= 0.0009 at -60. The cost is ~25 % more timesteps.
    sol.EndCriteriaDB = float(os.environ.get("LLOE_ENDC", endc))
    sol.MaxTimesteps = maxts
    sol.NumThreads = nthreads
    return ana, sol


def dipole(doc, gap="load", w=2.0, gap_mm=1.0, shape="line", load=None,
           uncut=False, maxts=60000, axis="Z", line_x=0.0):
    """(analysis, solver, geo) — the strip dipole with ``gap`` "load" (a
    LumpedLoad on a line or a box), "port" (a second lumped port, for the Z
    matrix) or "open" in its load gap."""
    from emstudio.objects import material as M, ports as P, load as LD
    import FreeCAD
    lo_z, hi_z = Z_LOAD - gap_mm / 2, Z_LOAD + gap_mm / 2
    arms = [_sheet(doc, "ArmLow", -w / 2, w / 2, -HALF, -FEED_GAP / 2)]
    if uncut:
        arms.append(_sheet(doc, "ArmUp", -w / 2, w / 2, FEED_GAP / 2, HALF))
    else:
        arms.append(_sheet(doc, "ArmUp1", -w / 2, w / 2, FEED_GAP / 2, lo_z))
        arms.append(_sheet(doc, "ArmUp2", -w / 2, w / 2, hi_z, HALF))
    feed = _line(doc, "Feed", (0, 0, -FEED_GAP / 2), (0, 0, FEED_GAP / 2))
    if shape == "line":
        elem = _line(doc, "Gap", (line_x, 0, lo_z), (line_x, 0, hi_z))
        ref = (elem, "Edge1")
        start, stop = [line_x, 0.0, lo_z], [line_x, 0.0, hi_z]
    else:
        elem = _sheet(doc, "GapBox", -w / 2, w / 2, lo_z, hi_z)
        ref = (elem, "")
        start, stop = [-w / 2, 0.0, lo_z], [w / 2, 0.0, hi_z]
    ana, sol = _analysis(doc, maxts=maxts)
    mat = M.makeMaterial(doc, ana)
    mat.References = [(a, "") for a in arms]
    p1 = P.makeLumpedPort(doc, ana)
    p1.References = [(feed, "Edge1")]
    ld = None
    if gap == "port":
        p2 = P.makeLumpedPort(doc, ana)
        p2.References = [ref]
        p2.PortNumber = 2
        p2.Excited = False
    elif gap == "load":
        kind, r, l, c = load
        ld = LD.makeLumpedLoad(doc, ana, references=[ref], load_type=kind,
                               r_ohm=r, l_h=l, c_f=c,
                               axis=None if shape == "line" else axis)
        ld.Label = "Load"
    doc.recompute()
    return ana, sol, {"start": start, "stop": stop, "ax": 2, "load": ld,
                      "feed": ([0.0, 0.0, -FEED_GAP / 2],
                               [0.0, 0.0, FEED_GAP / 2]),
                      "elem": elem, "arms": arms, "mat": mat}


_CTX = {"wd": None, "py": None}


def run(ana, sol, tag, full=False, env=None):
    """openems.run through the product, timed; the run is recorded. ``env``
    is set in os.environ for the run only (the deck inherits it)."""
    from emstudio.solvers import openems
    wd = os.path.join(_CTX["wd"], tag)
    os.makedirs(wd, exist_ok=True)
    log = []
    saved = {k: os.environ.get(k) for k in (env or {})}
    os.environ.update(env or {})
    t0 = time.time()
    res, err = None, None
    try:
        res = openems.run(ana, sol, workdir=wd, line_callback=log.append,
                          full_smatrix=full)
    except Exception as exc:                                   # noqa: BLE001
        err = exc
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        with open(os.path.join(wd, "gate_log.txt"), "w") as fh:
            fh.write("\n".join(str(x) for x in log))
    wall = time.time() - t0
    cells = None
    m = re.search(r"EMStudio: FDTD grid .*?= ([0-9,]+) cells",
                  "\n".join(str(x) for x in log))
    if m:
        cells = int(m.group(1).replace(",", ""))
    RUNS.append((tag, wall, cells))
    if res is not None:
        res.gate_log = log
        res.gate_dir = wd
        return res
    err.gate_log = log
    err.gate_dir = wd
    raise err


def preview(wd):
    """openEMS's own record of a deck: ``python case_openems.py --preview``
    writes case.xml (the CSX as openEMS reads it). Returns {"lines": [x, y,
    z] mm, "elements": {name: {attr: value, "box": (p1, p2)}}, "probes":
    {names}}."""
    # ⚠ A preview runs the deck's load block again — WITHOUT the measured
    # time step a re-run was given — and rewrites loads_info.json: keep the
    # run's own record.
    info = os.path.join(wd, "loads_info.json")
    saved = open(info, "rb").read() if os.path.isfile(info) else None
    # ⚠ The openEMS venv is NOT FreeCAD's python: under the 1.1.x AppImage
    # the inherited PYTHONHOME names the AppImage's stdlib, and the venv then
    # cannot import 'encodings' (measured 2026-10-20: every preview died).
    # The product's own runs strip it with foreign_python_env; so must this.
    from emstudio.solvers.base import foreign_python_env
    try:
        r = subprocess.run([_CTX["py"], "case_openems.py", "--preview"],
                           cwd=wd, capture_output=True, text=True,
                           timeout=300,
                           env=foreign_python_env(dict(os.environ)))
    finally:
        if saved is not None:
            with open(info, "wb") as fh:
                fh.write(saved)
    path = os.path.join(wd, "case.xml")
    if r.returncode != 0 or not os.path.isfile(path):
        raise RuntimeError("preview failed in {0}: {1}".format(
            wd, (r.stdout + r.stderr)[-400:]))
    x = open(path).read()
    lines = [[float(v) for v in re.search(
        r"<%sLines[^>]*>([^<]*)<" % a, x).group(1).split(",")] for a in "XYZ"]
    els = {}
    for m in re.finditer(r'<LumpedElement ([^>]*)>(.*?)</LumpedElement>', x,
                         re.S):
        attrs = dict(re.findall(r'(\w+)="([^"]*)"', m.group(1)))
        pts = re.findall(r'<P[12] X="([^"]*)" Y="([^"]*)" Z="([^"]*)"',
                         m.group(2))
        attrs["box"] = tuple(tuple(float(v) for v in p) for p in pts[:2])
        els[attrs.get("Name")] = attrs
    probes = set(re.findall(r'<ProbeBox [^>]*Name="([^"]*)"', x))
    return {"lines": lines, "elements": els, "probes": probes}


def zmatrix_exact(zres, c1, c2, z0=50.0):
    """The two-port Z matrix from a FullSMatrix result, from the ports'
    VOLTAGES and CURRENTS: each driven port's V/I from its own S, each
    terminated port's V and I from its S term AND its termination — the
    port's R (z0) in parallel with its own cell's capacitance (c1 / c2,
    which this file computes from the grid). openEMS's S terms assume a
    port terminated in exactly z0; the cell capacitance makes that untrue,
    and folding it into the network was 0.016 off for a 20 nH load here."""
    import numpy as np
    f = np.asarray(zres.freq)
    w = 2 * np.pi * f
    s11, s21 = np.asarray(zres.s_at(1, 1)), np.asarray(zres.s_at(2, 1))
    s12, s22 = np.asarray(zres.s_at(1, 2)), np.asarray(zres.s_at(2, 2))
    zt1 = 1 / (1 / z0 + 1j * w * c1)
    zt2 = 1 / (1 / z0 + 1j * w * c2)
    # excitation 1: I1 = 1 into port 1, V1 = Zin1 = z0 (1+S11)/(1-S11)
    v1a, i1a = z0 * (1 + s11) / (1 - s11), np.ones_like(s11)
    uref2 = s21 * (v1a + z0 * i1a) / 2
    i2a = -2 * uref2 / (zt2 + z0)
    v2a = -zt2 * i2a
    v2b, i2b = z0 * (1 + s22) / (1 - s22), np.ones_like(s22)
    uref1 = s12 * (v2b + z0 * i2b) / 2
    i1b = -2 * uref1 / (zt1 + z0)
    v1b = -zt1 * i1b
    out = []
    for k in range(len(f)):
        V = np.array([[v1a[k], v1b[k]], [v2a[k], v2b[k]]])
        I = np.array([[i1a[k], i1b[k]], [i2a[k], i2b[k]]])
        out.append(V @ np.linalg.inv(I))
    return out


def zmatrix_plain(zres, z0=50.0):
    """The textbook S -> Z (the design probe's extraction): kept only as the
    instrument's own self-check — it must be measurably worse here."""
    import numpy as np
    out = []
    for k in range(len(zres.freq)):
        S = np.array([[zres.s_at(1, 1)[k], zres.s_at(1, 2)[k]],
                      [zres.s_at(2, 1)[k], zres.s_at(2, 2)[k]]])
        I = np.eye(2)
        out.append(z0 * (I + S) @ np.linalg.inv(I - S))
    return out


def gamma(z, z0=50.0):
    return (z - z0) / (z + z0)


def inner_idx(freq):
    return [k for k, f in enumerate(freq) if INNER[0] - 1 <= f <= INNER[1] + 1]


def anchor1(Z, res, zl_fun):
    """Worst |dGamma| over the inner band between the loaded run's S11 and
    network theory with ``zl_fun(f)`` as the load (a NaN anywhere is inf)."""
    out = []
    for k in inner_idx(res.freq):
        z = Z[k]
        zl = zl_fun(res.freq[k])
        zin = z[0, 0] - z[0, 1] * z[1, 0] / (z[1, 1] + zl)
        out.append(abs(gamma(zin) - res.s11[k]))
    return _wmax(out)


def zl_slip(form, exp, kept, which, fac):
    """ZL(f) with ONE element of the load as openEMS holds it slipped by
    ``fac`` (for a parallel element, C is the capacitance kept across it) —
    the instrument's own teeth, per element."""
    R, L, C, kept2 = exp["R"], exp["L"], exp["C"], kept
    if which == "R":
        R = R * fac
    elif which == "L":
        L = L * fac
    elif which == "C":
        if form == "series":
            C = C * fac
        else:
            kept2 = kept * fac
    if form == "series":
        return lambda f: g_zl("series", R, L, C, kept2, f)
    return lambda f: g_zl("parallel", R, L, None, kept2, f)


def teeth(tag, Z, res, form, exp, kept, lines_txt=""):
    """Per element of a case: a 10 % slip must fail Anchor 1 (except the
    measured-blind pairs in A1_BLIND, which are SAID, never claimed)."""
    blind = []
    for which in ("R", "L", "C"):
        if exp[which] is None:
            continue
        w = anchor1(Z, res, zl_slip(form, exp, kept, which, 1.1))
        if (tag, which) in A1_BLIND:
            blind.append("%s %.4f" % (which, w))
            continue
        check("reference self-check {0}: a 10 % slip in its {1} fails Anchor 1"
              .format(tag, which), w > A1_TOL, "%.4f" % w)
    if blind:
        say("  {0}: Anchor 1 does NOT see a 10 % slip in {1} (measured "
            "blind on this grid; tolerance {2})".format(
                tag, ", ".join(blind), A1_TOL))


def readout_vs_theory(tag, res, Z, zl_fun, tol=READOUT_SHARE_TOL):
    """The run's per-load read-out (result.load_power) must exist, pass its
    own check at every inner-band frequency, and give the share of the
    delivered power that exact network theory gives (a lossless load: 0).
    ⚠ A missing read-out is a FAIL, never a skipped check (review,
    2026-10-21: three read-out checks were skipped without a word whenever
    load_power was None, and no box load's read-out was checked at all)."""
    lp = getattr(res, "load_power", None)
    check("{0}: the run carries a per-load read-out (result.load_power)"
          .format(tag), lp is not None)
    if lp is None:
        return
    L0 = lp["loads"][0]
    ok = lp["check"]["ok_per_freq"]
    idx = inner_idx(res.freq)
    bad = [res.freq[k] / 1e6 for k in idx if not ok[k]]
    worst = _wmax(abs(L0["share"][k] - share_theory(Z[k], zl_fun(res.freq[k])))
                  for k in idx)
    check("{0}: the read-out passes its own check at every inner-band "
          "frequency and its share of the delivered power is network "
          "theory's within {1:g}".format(tag, tol),
          not bad and worst <= tol,
          "worst %.4f; NaN at %s MHz; V/I worst %.4f" % (
              worst, bad[:4], lp["check"]["worst"]))


def log_has(res_or_exc, pattern):
    rx = re.compile(pattern)
    return [ln for ln in getattr(res_or_exc, "gate_log", []) if rx.search(str(ln))]


def _cases():
    return [
        # tag, (LoadType, R, L, C) — the design's set, through the product
        ("sR50", ("Series R-L-C", 50.0, 0, 0)),
        # a lone 1 kohm (a choke's loss as R, written parallel through the
        # base operator): the gap's own 85 fF is 1.3 kohm at 1.4 GHz, so here
        # the shunt C in ZL decides Anchor 1 — at 50 ohm it is invisible
        ("pR1k", ("Parallel R-L-C", 1000.0, 0, 0)),
        ("sL20", ("Series R-L-C", 0, 20e-9, 0)),
        ("sC1", ("Series R-L-C", 0, 0, 1e-12)),
        ("sRLC", ("Series R-L-C", 10.0, 20e-9, 1.5e-12)),
        ("pLC", ("Parallel R-L-C", 0, 10e-9, 2.533e-12)),
        ("pRLC", ("Parallel R-L-C", 200.0, 10e-9, 2.533e-12)),
        # alone, an inductor would let openEMS cut the cell (NaN measured);
        # the product passes the gap's own C
        ("pL100", ("Parallel R-L-C", 0, 100e-9, 0)),
        # a genuine series combination openEMS would NaN on (ratio ~0.06 on
        # this grid): the guard must reduce the time step
        ("sR1kL20", ("Series R-L-C", 1000.0, 20e-9, 0)),
        # ...and one where the INDUCTOR decides the load (X_L 250-880 ohm
        # over the inner band against R 300): Anchor 1 cannot see sR1kL20's
        # 20 nH (a 10 % slip moves it 0.0013, measured), so the guarded
        # series path's L is anchored here (review, 2026-10-21).
        ("sR300L100", ("Series R-L-C", 300.0, 100e-9, 0)),
    ]


#: The product's DEFAULT end criterion. Every anchor above runs at -80 dB
#: (truncation is then far below the tolerances); the docs quote accuracy
#: for the setting a user actually has, so two cases run again at it.
ENDC_DEFAULT = -40.0
#: ...and their bounds, MEASURED over the review round's runs at it
#: (2026-10-21; build-logs/.../review_fixup, README "the -40 dB runs"):
#: Anchor 1 0.0017-0.0043 for the 20 nH coil (0.0001 at -80) and
#: 0.0005-0.0011 for the parallel RLC; the read-out's share 0.012-0.0185
#: off network theory for the RLC (0.0003-0.0007 at -80), and NaN — its own
#: check failing, as it must — at the band's bottom 300-380 MHz, where the
#: truncated signal shows first. Bounds 2.3 x and 1.6 x the worst of those;
#: the docs quote the default-setting figures, so the gate holds them.
#: ⚠ "-40 dB" is NOT where these runs stop: openEMS tests its end criterion
#: only when 4 s of WALL-CLOCK time have passed since its last progress line
#: (openems.cpp RunFDTD: `if (t_diff>4)`), so a 12 s run is tested three
#: times and stopped wherever the first test below -40 dB fell — measured
#: -42.6 to -60.1 dB on this box. A slower machine tests more often and
#: stops nearer -40 dB, with more truncation: the stop level is printed in
#: each check, and the docs say the figures are this box's.
A1_TOL_DEFAULT = 0.01
READOUT_SHARE_TOL_DEFAULT = 0.03


def stop_decay_db(res):
    """The energy decay (dB, positive) openEMS reported at its LAST progress
    line — where a run on an end criterion actually stopped — or None."""
    found = re.findall(r"Energy: ~\s*[-+0-9.eE]+\s*\(-\s*([0-9.]+)dB\)",
                       "\n".join(str(x) for x in getattr(res, "gate_log",
                                                         ()) or ()))
    return float(found[-1]) if found else None


# ---------------------------------------------------------------------------
# sections
# ---------------------------------------------------------------------------
def sec_anchor1(ctx):
    """Anchor 1 on the line idiom, plus the facts each run must show."""
    import FreeCAD
    say("-- 1. network theory (line in a 1 mm gap)")
    doc = FreeCAD.newDocument("lloe_z")
    ana, sol, geo = dipole(doc, gap="port")
    zres = run(ana, sol, "zmat_line", full=True)
    FreeCAD.closeDocument(doc.Name)
    zprev = preview(zres.gate_dir)
    lines = zprev["lines"]
    c_feed = g_cvac(lines, geo["feed"][0], geo["feed"][1], 2)
    c_gap = g_cvac(lines, geo["start"], geo["stop"], 2)
    Z = zmatrix_exact(zres, c_feed, c_gap)
    Zp = zmatrix_plain(zres)
    rec = _wmax(abs(Z[k][0, 1] - Z[k][1, 0]) / abs(Z[k][1, 0])
                for k in inner_idx(zres.freq))
    check("reference self-check: the port-in-gap two-port is reciprocal "
          "(Z12 = Z21 within 1 %)", rec <= 0.01, "worst %.4f" % rec)

    class _NaNRun(object):
        freq = list(zres.freq)
        s11 = [complex(float("nan"), float("nan"))] * len(zres.freq)
    w_nan = anchor1(Z, _NaNRun(), lambda f: 50.0)
    check("reference self-check: an all-NaN S11 FAILS Anchor 1 (a NaN is "
          "never a pass — max() ignored it, review 2026-10-21)",
          not w_nan <= A1_TOL, repr(w_nan))
    ctx["Z_line"], ctx["zgrid_line"] = Z, lines
    ctx["c_gap_line"] = c_gap
    sel = os.environ.get("LLOE_CASES")
    for tag, load in _cases():
        if sel and tag not in sel.split(","):
            continue
        doc = FreeCAD.newDocument("lloe_" + tag)
        ana, sol, geo = dipole(doc, gap="load", load=load,
                               maxts=150000 if tag == "pL100" else 60000)
        try:
            res = run(ana, sol, tag)
        except Exception as exc:                               # noqa: BLE001
            # A run that fails is a FAILED check naming it, never a crash
            # that hides which case broke.
            FreeCAD.closeDocument(doc.Name)
            check("{0}: the run completes".format(tag), False,
                  str(exc)[:200].replace("\n", " | "))
            continue
        FreeCAD.closeDocument(doc.Name)
        ctx[tag] = res
        pv = preview(res.gate_dir)
        ctx[tag + "_pv"] = pv
        kind, r, l, c = load
        form, exp, zl = g_case(pv["lines"], geo["start"], geo["stop"], 2,
                               kind, r, l, c)
        el = pv["elements"].get("load_1", {})
        want_le = "1" if form == "series" else "0"
        given = {k: el.get(k) for k in ("R", "L", "C")}
        # What openEMS must get: the typed values that are non-zero, never a
        # 0; an inductor in a parallel element with no C gets C = the gap's
        # own capacitance (computed here).
        ok_vals = all(
            (exp[k] is None and given[k] is None)
            or (exp[k] is not None and given[k] is not None
                and abs(float(given[k]) - exp[k]) <= 1e-5 * exp[k])
            for k in ("R", "L", "C"))
        check("{0}: openEMS gets LEtype {1} ({2}) and exactly {3}, never a 0"
              .format(tag, want_le, form, {k: v for k, v in exp.items()
                                           if v is not None}),
              el.get("LEtype", "").startswith(want_le) and ok_vals
              and not any(float(v) == 0.0 for v in given.values() if v),
              repr({k: el.get(k) for k in ("LEtype", "R", "L", "C")}))
        check("{0}: the deck builds the SAME grid as the port-in-gap deck "
              "(what makes Anchor 1 exact)".format(tag),
              pv["lines"] == lines,
              "x %d/%d y %d/%d z %d/%d" % (len(pv["lines"][0]), len(lines[0]),
                                           len(pv["lines"][1]), len(lines[1]),
                                           len(pv["lines"][2]), len(lines[2])))
        w1 = anchor1(Z, res, zl)
        ctx[tag + "_a1"] = w1
        check("Anchor 1 {0}: |dGamma| vs network theory, 0.4-1.4 GHz, <= {1}"
              .format(tag, A1_TOL), w1 <= A1_TOL, "worst %.4f" % w1)
        kept = g_shunt(pv["lines"], geo["start"], geo["stop"], 2, form,
                       exp["R"], exp["L"], exp["C"], F2)
        teeth(tag, Z, res, form, exp, kept)
        readout_vs_theory(tag, res, Z, zl)
        if tag == "sR50":
            # The WHOLE gap's capacitance the run notes report, against this
            # file's own sum on the deck's own grid (review, 2026-10-21: it
            # was checked by shape only — "more than the own edge").
            info = json.load(open(os.path.join(res.gate_dir,
                                               "loads_info.json")))
            rec = info["loads"][0]
            g_all = g_gap_total(info["lines_mm"], 2.0, geo["start"][2],
                                geo["stop"][2])
            check("sR50: the notes' whole-gap capacitance is the gate's own "
                  "sum over every grid edge across the strip ({0:.4g} fF), "
                  "its own edge's share the gate's too".format(g_all * 1e15),
                  abs(rec["shunt_total_f"] - g_all) <= 1e-6 * g_all
                  and abs(rec["shunt_own_f"] - g_cvac(
                      info["lines_mm"], geo["start"], geo["stop"], 2))
                  <= 1e-6 * rec["shunt_own_f"],
                  "%.6g / %.6g fF" % (rec["shunt_total_f"] * 1e15,
                                      rec["shunt_own_f"] * 1e15))
        if tag == "pR1k":
            # The instrument's shunt C has teeth here: without the gap's own
            # capacitance in ZL, the 1 kohm case must fail Anchor 1.
            w_c = anchor1(Z, res, lambda f: g_zl("parallel", 1000.0, None,
                                                 None, 0.0, f))
            check("reference self-check: the gap capacitance left out of a "
                  "lone 1 kohm's ZL fails Anchor 1", w_c > A1_TOL,
                  "%.4f" % w_c)
        if tag == "sL20":
            # The anchor's own teeth, on this run: a 10 % L slip, the
            # shunt C left out, and the textbook extraction must all fail.
            w_l = anchor1(Z, res, lambda f: g_zl("parallel", None, 22e-9,
                                                 None, exp["C"], f))
            w_c = anchor1(Z, res, lambda f: g_zl("parallel", None, 20e-9,
                                                 None, 0.0, f))
            w_p = anchor1(Zp, res, zl)
            check("reference self-check: a 10 % L slip fails Anchor 1 by "
                  "more than 3x its tolerance", w_l > 3 * A1_TOL,
                  "%.4f" % w_l)
            check("reference self-check: the cell capacitance left out of "
                  "ZL fails Anchor 1", w_c > A1_TOL, "%.4f" % w_c)
            check("reference self-check: the textbook S -> Z extraction "
                  "(port cell C inside the network) fails it here — why this "
                  "file extracts from V and I", w_p > A1_TOL, "%.4f" % w_p)
    say("  Anchor 1 worst per case: " + ", ".join(
        "%s %.4f" % (t, ctx[t + "_a1"]) for t, _l in _cases()
        if t + "_a1" in ctx))
    # THE PRODUCT'S DEFAULT end criterion (review, 2026-10-21: every
    # accuracy the docs quoted was measured at -80 or -50 dB, and nothing
    # said which). Two cases again at -40 dB, against the same -80 dB Z
    # matrix: a coil (Anchor 1 is most sensitive to truncation at its
    # sharp features) and the parallel RLC (the read-out).
    for tag, load in (("sL20", ("Series R-L-C", 0, 20e-9, 0)),
                      ("pRLC", ("Parallel R-L-C", 200.0, 10e-9, 2.533e-12))):
        if sel and tag not in sel.split(","):
            continue
        doc = FreeCAD.newDocument("lloe_d40" + tag)
        ana, sol, geo = dipole(doc, gap="load", load=load)
        sol.EndCriteriaDB = ENDC_DEFAULT
        doc.recompute()
        try:
            res = run(ana, sol, tag + "_d40")
        except Exception as exc:                               # noqa: BLE001
            FreeCAD.closeDocument(doc.Name)
            check("{0} at -40 dB: the run completes".format(tag), False,
                  str(exc)[:200].replace("\n", " | "))
            continue
        FreeCAD.closeDocument(doc.Name)
        pv = preview(res.gate_dir)
        kind, r, l, c = load
        form, exp, zl = g_case(pv["lines"], geo["start"], geo["stop"], 2,
                               kind, r, l, c)
        w1 = anchor1(Z, res, zl)
        ctx[tag + "_d40_a1"] = w1
        # Where the run REALLY stopped (see ENDC_DEFAULT): it must have
        # stopped on its end criterion — a run that hit MaxTimesteps first
        # would not be the default setting's result at all.
        dec = stop_decay_db(res)
        ctx[tag + "_d40_stop"] = dec
        check("{0} at the product's DEFAULT EndCriteriaDB (-40 dB): the run "
              "stopped on it (openEMS tests it every ~4 s of wall clock, so "
              "the stop level varies run to run)".format(tag),
              dec is not None and dec >= 40.0 and not log_has(
                  res, "Max. number of timesteps was reached"),
              "stopped at -%.1f dB" % dec if dec is not None else "no "
              "energy line")
        check("{0} at the product's DEFAULT EndCriteriaDB (-40 dB): Anchor 1 "
              "within {1:g}".format(tag, A1_TOL_DEFAULT),
              w1 <= A1_TOL_DEFAULT, "worst %.4f (stopped at %s dB)" % (
                  w1, "-%.1f" % dec if dec is not None else "?"))
        readout_vs_theory(tag + "_d40", res, Z, zl,
                          tol=READOUT_SHARE_TOL_DEFAULT)


def _k_at(freq, f0):
    return min(range(len(freq)), key=lambda k: abs(freq[k] - f0))


def sec_anchor3(ctx):
    """The same resistor through openEMS's two code paths."""
    import FreeCAD
    say("-- 3. two openEMS code paths (series extension vs base operator)")
    if "sR50" not in ctx:
        doc = FreeCAD.newDocument("lloe_a3p")
        ana, sol, _g = dipole(doc, load=("Series R-L-C", 50.0, 0, 0))
        ctx["sR50"] = run(ana, sol, "sR50")
        FreeCAD.closeDocument(doc.Name)
    # 50 ohm in series with 1 uF (-j0.0002 ohm at 0.4 GHz: a short) is TWO
    # elements, so the product writes it through the SERIES extension;
    # 50 ohm alone goes parallel, through the base operator.
    doc = FreeCAD.newDocument("lloe_a3s")
    ana, sol, _g = dipole(doc, load=("Series R-L-C", 50.0, 0, 1e-6))
    try:
        res = run(ana, sol, "sR50C1u")
    except Exception as exc:                                   # noqa: BLE001
        FreeCAD.closeDocument(doc.Name)
        check("sR50C1u: the run completes", False,
              str(exc)[:200].replace("\n", " | "))
        return
    FreeCAD.closeDocument(doc.Name)
    pv = preview(res.gate_dir)
    el = pv["elements"].get("load_1", {})
    check("R 50 + C 1 uF is written through the SERIES path (LEtype 1)",
          el.get("LEtype", "").startswith("1") and el.get("C") is not None,
          repr({k: el.get(k) for k in ("LEtype", "R", "C")}))
    base = ctx["sR50"]
    worst = _wmax(abs(res.s11[k] - base.s11[k]) for k in inner_idx(res.freq))
    check("Anchor 3: the resistor through the series extension and through "
          "the base operator agree within {0:g} in Gamma".format(A3_TOL),
          worst <= A3_TOL, "worst %.2e" % worst)


def _nec_share(nec_exe, wd, ld_card):
    """nec2c on the dipole as a 0.5 mm wire (the strip's equivalent radius
    w/4), 41 segments, fed on 21, LD on 31 (z = 36.585 mm), at 900 MHz:
    (input W, structure-loss W) from nec2c's POWER BUDGET."""
    deck = ["CM lumped_load_openems cross-solver reference", "CE",
            "GW 1 41 0 0 -0.075 0 0 0.075 0.0005", "GE 0", ld_card,
            "EX 0 1 21 0 1 0", "FR 0 1 0 0 900 0", "XQ", "EN"]
    os.makedirs(wd, exist_ok=True)
    with open(os.path.join(wd, "ref.nec"), "w") as fh:
        fh.write("\n".join(deck) + "\n")
    # basenames + cwd: nec2c aborts on a long input path. The environment
    # without the AppImage's library paths, as the product's runs get it.
    from emstudio.solvers.base import foreign_python_env
    subprocess.run([nec_exe, "-iref.nec", "-oref.out"], cwd=wd, check=True,
                   capture_output=True, timeout=120,
                   env=foreign_python_env(dict(os.environ)))
    txt = open(os.path.join(wd, "ref.out")).read()
    pin = float(re.search(r"INPUT POWER\s*=\s*([0-9.Ee+-]+)", txt).group(1))
    loss = float(re.search(r"STRUCTURE LOSS\s*=\s*([0-9.Ee+-]+)",
                           txt).group(1))
    return pin, loss


def sec_anchor2(ctx):
    """nec2c: the share of the delivered power the load takes, 900 MHz."""
    import FreeCAD
    from emstudio.setup import solvers as solver_setup
    say("-- 2. nec2c, share of the power in the load at 900 MHz")
    info = solver_setup.find_backend("nec2")
    if not info.found:
        check("nec2c is installed (the cross-solver anchor needs it)", False)
        return
    # Both loads are PARALLEL elements, so the capacitance openEMS keeps
    # across the gap can be put on the same nec2c LD card: the comparison is
    # then of one circuit in two solvers. Left off the card, the rest of the
    # gap (0.198 pF beside the parallel RLC's own edge) put nec2c 0.030 from
    # openEMS (0.5972 against 0.6272, a dev run of the build) — a model
    # difference, not an element error; the run below prints it again.
    for tag, load in (("sR50", ("Series R-L-C", 50.0, 0, 0)),
                      ("pRLC", ("Parallel R-L-C", 200.0, 10e-9, 2.533e-12))):
        if tag not in ctx:
            doc = FreeCAD.newDocument("lloe_a2" + tag)
            ana, sol, _g = dipole(doc, load=load)
            ctx[tag] = run(ana, sol, tag)
            FreeCAD.closeDocument(doc.Name)
        res = ctx[tag]
        pv = ctx.get(tag + "_pv") or preview(res.gate_dir)
        lines = pv["lines"]
        zlo, zhi = Z_LOAD - 0.5, Z_LOAD + 0.5
        kind, r, l, c = load
        form, exp, _zl = g_case(lines, [0, 0, zlo], [0, 0, zhi], 2, kind,
                                r, l, c)
        own_nat = g_cvac(lines, [0, 0, zlo], [0, 0, zhi], 2)
        kept_own = g_shunt(lines, [0, 0, zlo], [0, 0, zhi], 2, form,
                           exp["R"], exp["L"], exp["C"], F2)
        c_all = kept_own + g_gap_total(lines, 2.0, zlo, zhi) - own_nat
        card = "LD 1 1 31 31 {0:.9g} {1:.9g} {2:.9g}".format(
            exp["R"] or 0.0, exp["L"] or 0.0, c_all)
        lp = res.load_power
        k = _k_at(res.freq, 900e6)
        share_oe = lp["loads"][0]["share"][k] if lp else float("nan")
        pin, loss = _nec_share(info.path, os.path.join(_CTX["wd"], "nec_" + tag),
                               card)
        share_nec = loss / pin
        ctx["share_" + tag] = (share_oe, share_nec)
        check("Anchor 2 {0}: share of the delivered power in the load at "
              "900 MHz, openEMS (its own V/I probes) vs nec2c with the same "
              "gap capacitance ({1:.3g} pF) on its LD card, within {2:g}"
              .format(tag, c_all * 1e12, A2_TOL),
              abs(share_oe - share_nec) <= A2_TOL,
              "openEMS %.4f nec2c %.4f" % (share_oe, share_nec))
        # The anchor's own teeth (review, 2026-10-21: it had none, and at
        # 0.02 each case passed a 10 % R slip one way): nec2c with R 10 %
        # high on the same card must land outside the tolerance.
        card_s = "LD 1 1 31 31 {0:.9g} {1:.9g} {2:.9g}".format(
            (exp["R"] or 0.0) * 1.1, exp["L"] or 0.0, c_all)
        pin_s, loss_s = _nec_share(info.path, os.path.join(
            _CTX["wd"], "nec_" + tag + "_r110"), card_s)
        check("reference self-check {0}: nec2c with R 10 % high on its card "
              "lands outside Anchor 2's tolerance".format(tag),
              abs(share_oe - loss_s / pin_s) > A2_TOL,
              "openEMS %.4f nec2c(R x1.1) %.4f" % (share_oe, loss_s / pin_s))
        # What the gap capacitance is worth here (printed, not checked: a
        # model difference, which is why the card carries it).
        card_n = "LD 1 1 31 31 {0:.9g} {1:.9g} {2:.9g}".format(
            exp["R"] or 0.0, exp["L"] or 0.0, kept_own)
        pin_n, loss_n = _nec_share(info.path, os.path.join(
            _CTX["wd"], "nec_" + tag + "_owncell"), card_n)
        say("  {0}: with only the element's own cell on the card ({1:.3g} pF, "
            "the rest of the gap left off) nec2c reads {2:.4f}, {3:.4f} from "
            "openEMS".format(tag, kept_own * 1e12, loss_n / pin_n,
                              abs(share_oe - loss_n / pin_n)))


def sec_readout(ctx):
    """result.load_power: the contract's shape, its arithmetic, and NaN —
    never a number — where its own check fails."""
    import copy
    import FreeCAD
    import numpy as np
    from emstudio.solvers.openems import load_readout
    say("-- 4. the per-load read-out (result.load_power)")
    for tag, load in (("sR50", ("Series R-L-C", 50.0, 0, 0)),
                      ("pRLC", ("Parallel R-L-C", 200.0, 10e-9, 2.533e-12)),
                      ("sRLC", ("Series R-L-C", 10.0, 20e-9, 1.5e-12))):
        if tag not in ctx:
            doc = FreeCAD.newDocument("lloe_ro" + tag)
            ana, sol, _g = dipole(doc, load=load)
            ctx[tag] = run(ana, sol, tag)
            FreeCAD.closeDocument(doc.Name)
    res = ctx["sR50"]
    lp = res.load_power
    keys = {"solver", "freq_hz", "ref_power_w", "pin_w", "loads", "budget",
            "check"}
    lkeys = {"name", "label", "edge", "load_type", "z_ohm", "i_rms_a",
             "v_pk_v", "p_w", "share", "stress"}
    # + "s11_abs" since 2026-10-26: this dipole's analysis has ONE port,
    # and the read-out carries its |S11| (checked in _readout_outputs)
    check("load_power has exactly the shared contract's keys (and s11_abs: "
          "a one-port analysis), solver 'openems', ref_power_w 1.0",
          isinstance(lp, dict) and set(lp) == keys | {"s11_abs"}
          and lp["solver"] == "openems" and lp["ref_power_w"] == 1.0
          and set(lp["budget"]) == {"wire_loss_w", "network_loss_w",
                                    "remainder_label"},
          repr(sorted(lp) if isinstance(lp, dict) else lp))
    n = len(res.freq)
    L0 = lp["loads"][0] if lp else {}
    st_all = L0.get("stress") or {}
    st_lists = [v for d in st_all.values() for v in d.values()
                if v is not None]
    check("one load entry with exactly the contract's keys, every list one "
          "value per solved frequency (%d) — the stress's too" % n,
          len(lp["loads"]) == 1 and set(L0) == lkeys
          and lp["freq_hz"] == list(res.freq)
          and all(len(L0[k]) == n for k in lkeys
                  if k not in ("name", "label", "edge", "load_type",
                               "stress"))
          and st_lists and all(len(v) == n for v in st_lists))
    check("...naming the object (Name 'EMLoad', Label 'Load', edge "
          "'Gap:Edge1', load_type 'series')",
          (L0["name"], L0["label"], L0["edge"], L0["load_type"])
          == ("EMLoad", "Load", "Gap:Edge1", "series"),
          repr((L0["name"], L0["label"], L0["edge"], L0["load_type"])))
    chk = lp["check"]
    check("its own check passes at every frequency of a clean run (worst "
          "V/I mismatch against the element as written < 1 %)",
          all(chk["ok_per_freq"]) and chk["worst"] < 0.01,
          "worst %.2e %s" % (chk["worst"], chk["reason"]))
    # The arithmetic, against the probe file THIS file reads.
    raw = np.loadtxt(os.path.join(res.gate_dir, "load_1.csv"), delimiter=",",
                     skiprows=1)
    v = raw[:, 1] + 1j * raw[:, 2]
    i = raw[:, 3] + 1j * raw[:, 4]
    pin = raw[:, 5]
    k = _k_at(res.freq, 900e6)
    sc = 1.0 / pin[k]
    exp_v = abs(v[k]) * math.sqrt(sc)
    exp_i = abs(i[k]) / math.sqrt(2) * math.sqrt(sc)
    # The element's power, from the voltage across it (the element is the
    # 50 ohm written parallel): 0.5 |V|^2 / R — never the probes' Re(V I*),
    # which made a lossless coil "take" 11 % (review, 2026-10-21).
    exp_p = 0.5 * abs(v[k]) ** 2 / 50.0 * sc
    check("v_pk, i_rms and p are the probes' scaled to 1 W delivered "
          "(V, I by sqrt(1/pin), P = 0.5 |V|^2 / R by 1/pin) — 900 MHz",
          abs(L0["v_pk_v"][k] - exp_v) <= 1e-9 * exp_v
          and abs(L0["i_rms_a"][k] - exp_i) <= 1e-9 * exp_i
          and abs(L0["p_w"][k] - exp_p) <= 1e-9 * abs(exp_p)
          and abs(L0["share"][k] - exp_p) <= 1e-9 * abs(exp_p),
          "v %.4g/%.4g i %.4g/%.4g p %.4g/%.4g" % (
              L0["v_pk_v"][k], exp_v, L0["i_rms_a"][k], exp_i,
              L0["p_w"][k], exp_p))
    p_meas = -0.5 * (v[k] * np.conj(i[k])).real * sc
    check("...and physically: the probes' own measured power -0.5 Re(V I*) "
          "agrees with it within 0.5 % for the 50 ohm resistor (where that "
          "is well conditioned)", abs(L0["p_w"][k] - p_meas)
          <= 5e-3 * L0["p_w"][k],
          "%.5g vs %.5g" % (L0["p_w"][k], p_meas))
    st = L0["stress"]
    check("series stress {'series': {v_r, v_l, v_c}}: v_r = |I_element| R = "
          "the load voltage for R alone; v_l, v_c None (absent)",
          set(st) == {"series"}
          and set(st["series"]) == {"v_r", "v_l", "v_c"}
          and abs(st["series"]["v_r"][k] - exp_v) <= 1e-9 * exp_v
          and st["series"]["v_l"] is None and st["series"]["v_c"] is None,
          repr({a: {b: (c[k] if c else c) for b, c in d.items()}
                for a, d in st.items()}))
    z_ok = all(abs(L0["z_ohm"][j] - 50.0) < 1e-9 for j in range(n))
    check("z_ohm is the load AS TYPED (50 + j0 at every frequency)", z_ok)
    rp = ctx["pRLC"].load_power["loads"][0]
    kp = _k_at(ctx["pRLC"].freq, 900e6)
    st = rp["stress"].get("parallel") or {}
    vr = rp["v_pk_v"][kp] / math.sqrt(2)
    w = 2 * math.pi * ctx["pRLC"].freq[kp]
    sv = {key: (st.get(key) or [float("nan")] * (kp + 1))[kp]
          for key in ("i_r", "i_l", "i_c")}
    check("parallel stress {'parallel': {i_r, i_l, i_c}}: branch rms "
          "currents V/R, V/wL, V wC (pRLC, 900 MHz)",
          set(rp["stress"]) == {"parallel"}
          and abs(sv["i_r"] - vr / 200) <= 1e-9 * sv["i_r"]
          and abs(sv["i_l"] - vr / (w * 10e-9)) <= 1e-9 * sv["i_l"]
          and abs(sv["i_c"] - vr * w * 2.533e-12) <= 1e-9 * sv["i_c"],
          repr(sv))
    for tg in ("pRLC", "sRLC"):
        c2 = ctx[tg].load_power["check"]
        check("{0}: the read-out's own check passes at every frequency "
              "(worst {1:.2e})".format(tg, c2["worst"]),
              all(c2["ok_per_freq"]) and c2["worst"] < 0.01, c2["reason"])
    # NaN, never a number: the same probes against a load recorded wrongly.
    info = json.load(open(os.path.join(res.gate_dir, "loads_info.json")))
    data = {"load_1": [(raw[j, 0], v[j], i[j], pin[j])
                       for j in range(len(raw))]}
    bad = copy.deepcopy(info)
    bad["loads"][0]["R"] = 60.0          # the element is 50 ohm

    def built(inf, dat):
        # A read-out that raises is a FAILED check naming it, never a crash
        # that ends the gate (a mutant that dropped the "feed took no
        # power" test crashed on sqrt(-1) here, 2026-10-20).
        try:
            return load_readout.build(inf, dat), ""
        except Exception as exc:                               # noqa: BLE001
            return None, "{0}: {1}".format(type(exc).__name__, exc)
    lpb, why_b = built(bad, data)
    vals = lpb["loads"][0] if lpb else {}
    check("a load whose probes disagree with what it was written as (50 vs "
          "60 ohm) reads NaN at EVERY frequency (stress included), check "
          "False, a reason",
          lpb is not None and not any(lpb["check"]["ok_per_freq"])
          and all(math.isnan(x) for key in ("v_pk_v", "i_rms_a", "p_w",
                                            "share") for x in vals[key])
          and all(math.isnan(x) for x in vals["stress"]["series"]["v_r"])
          and "'Load'" in lpb["check"]["reason"],
          (lpb["check"]["reason"] if lpb else why_b)[:120])
    data2 = {"load_1": list(data["load_1"])}
    f9, v9, i9, _p9 = data2["load_1"][k]
    data2["load_1"][k] = (f9, v9, i9, -1.0)
    lpc, why_c = built(info, data2)
    oks = lpc["check"]["ok_per_freq"] if lpc else []
    check("one frequency whose feed took no power is NaN there and only "
          "there, the reason saying so", lpc is not None
          and (not oks[k]) and sum(1 for o in oks if not o) == 1
          and math.isnan(lpc["loads"][0]["p_w"][k])
          and not math.isnan(lpc["loads"][0]["p_w"][k - 1])
          and "accepted no power" in lpc["check"]["reason"],
          (lpc["check"]["reason"] if lpc else why_c)[:100])
    _readout_outputs(res, lp)


#: loads.csv's columns, written HERE as a literal — not imported from
#: emstudio.post.load_power — so a file whose shape changed fails the check
#: instead of moving with it. The NEC-2 file has the same columns (its FAST
#: gate, load_power_parse, pins them too).
_LOADS_CSV_COLUMNS = (
    "freq_hz", "load_name", "load_label", "edge", "load_type", "z_re_ohm",
    "z_im_ohm", "i_rms_a", "i_pk_a", "v_pk_v", "v_rms_v", "p_w", "share",
    "v_r_pk_v", "v_l_pk_v", "v_c_pk_v", "i_r_rms_a", "i_l_rms_a", "i_c_rms_a",
    "s11_abs", "refused")

#: "Loads at 900 MHz (best match), per 1 W delivered to the feed: 'Load'
#: 29.6 % (0.0544 A rms, 0.153 V pk). Highest over ..." — the note line as
#: THIS file reads it: frequency, the words for it, then each load's share,
#: current and voltage, to be held against the read-out's own numbers.
_LOADS_NOTE = re.compile(
    r"^Loads at (?P<f>[0-9.e+-]+) MHz \((?P<how>[^)]*)\), per 1 W delivered "
    r"to the feed: 'Load' (?P<share>[0-9.e+-]+) % \((?P<i>[0-9.e+-]+) A rms, "
    r"(?P<v>[0-9.e+-]+) V pk\)\.")


def _read_loads_csv(path):
    """(comment lines, header, rows as dicts) of a loads.csv, read by THIS
    file with the csv module — or (None, None, None) when there is none."""
    import csv
    if not os.path.isfile(path):
        return None, None, None
    with open(path, newline="", encoding="utf-8") as fh:
        text = fh.read().splitlines()
    comments = [l for l in text if l.startswith("#")]
    body = list(csv.reader([l for l in text if not l.startswith("#")]))
    if not body:
        return comments, None, []
    return comments, tuple(body[0]), [dict(zip(body[0], r)) for r in body[1:]]


def _readout_outputs(res, lp):
    """The read-out's run outputs (AJ's ruling of 2026-10-25: an openEMS run
    with loads gets the SAME "Loads at ..." note line under the results
    summary and the SAME loads.csv in the run folder as the NEC-2 runner
    writes — until then it had the Loads tab and result.load_power alone).

    On the REAL run (sR50, through openems.run): the note line, once, at
    the sweep point THIS file picks (the deepest |S11| on this resonant
    dipole — the NEC-2 runner's "best match") and with the read-out's own
    numbers; loads.csv in the run folder, read here with the csv module,
    every value the read-out's own, and byte for byte what Results > Loads
    > Export CSV... writes at 1 W. Then through the runner's read-out step
    itself (runner._attach_loads) on a FIXTURE built from that run's own
    probe files: one frequency whose feed took no power is refused — no
    numbers in its CSV row, its reason under 'refused', and the note
    counting it (or, refused at the note's own frequency, saying "not
    shown" and why) — and a run folder where loads.csv cannot be written
    gives a WARNING, never a failed run, the note and the read-out kept."""
    import copy
    import math as _m
    import shutil
    import tempfile

    import numpy as np

    from emstudio.post import load_power as LPM
    from emstudio.solvers.openems import lumped as OL
    from emstudio.solvers.openems import runner as OR

    # -- the real run --------------------------------------------------------
    notes = [t for t in (res.meta.get("notes") or [])
             if str(t).startswith("Loads at ")]
    s11 = np.abs(np.asarray(res.s11, dtype=complex))
    db = 20.0 * np.log10(np.maximum(s11, 1e-300))
    kb = int(np.argmin(db))
    fb = float(res.freq[kb])
    m = _LOADS_NOTE.match(notes[0]) if len(notes) == 1 else None
    L0 = lp["loads"][0] if lp else {}
    ok_f = lp["check"]["ok_per_freq"] if lp else []
    top = max(((s, f) for s, f, o in zip(L0.get("share") or [],
                                         lp.get("freq_hz") or [], ok_f)
               if o and _m.isfinite(s)), default=(None, None))

    def near(text, v, rel=5.01e-3):
        """``text`` (3 significant figures, as the line prints) is ``v``."""
        try:
            return abs(float(text) - v) <= rel * abs(v)
        except (TypeError, ValueError):
            return False

    check("the real run's note line: ONE 'Loads at ...' line under the "
          "results summary, at the sweep point of the deepest |S11| (this "
          "file's own pick on a resonant sweep), 'best match', with the "
          "read-out's own share, A rms and V pk there, the highest share "
          "over the sweep, and exactly the shared note_line's words",
          float(db.max() - db.min()) > 3.0 and m is not None
          and near(m.group("f"), fb / 1e6, 5e-6)
          and m.group("how") == "best match"
          and near(m.group("share"), 100.0 * L0["share"][kb])
          and near(m.group("i"), L0["i_rms_a"][kb])
          and near(m.group("v"), L0["v_pk_v"][kb])
          and top[0] is not None
          and "Highest over the sweep: 'Load' {0} at {1:.6g} MHz.".format(
              LPM.pct(top[0]), top[1] / 1e6) in notes[0]
          and notes[0].endswith(" Every frequency: Results > Loads.")
          and notes[0] == LPM.note_line(lp, kb, "best match"),
          "{0!r} (deepest |S11| at {1:.6g} MHz; read-out there: share "
          "{2:.4g}, {3:.4g} A rms, {4:.4g} V pk)".format(
              notes[:2], fb / 1e6, L0.get("share", [0] * (kb + 1))[kb],
              L0.get("i_rms_a", [0] * (kb + 1))[kb],
              L0.get("v_pk_v", [0] * (kb + 1))[kb])[:400])
    wdir = res.meta.get("workdir") or ""
    path = os.path.join(wdir, "loads.csv")
    comments, header, rows = _read_loads_csv(path)
    tmpd = tempfile.mkdtemp(prefix="lloe_csv_")
    try:
        LPM.write_csv(lp, os.path.join(tmpd, "export.csv"))
        export = open(os.path.join(tmpd, "export.csv"), "rb").read()
    except Exception as exc:                                 # noqa: BLE001
        export = repr(exc).encode()
    same = os.path.isfile(path) and open(path, "rb").read() == export
    bad = []
    for j, r in enumerate(rows or []):
        try:
            good = (abs(float(r["freq_hz"]) - lp["freq_hz"][j])
                    <= 1e-9 * lp["freq_hz"][j]
                    and (r["load_name"], r["load_label"], r["edge"],
                         r["load_type"]) == ("EMLoad", "Load", "Gap:Edge1",
                                             "series")
                    and r["refused"] == ""
                    and abs(float(r["s11_abs"]) - s11[j])
                    <= 1e-8 * max(s11[j], 1e-12)
                    and all(abs(float(r[c]) - L0[key][j])
                            <= 1e-8 * abs(L0[key][j])
                            for c, key in (("i_rms_a", "i_rms_a"),
                                           ("v_pk_v", "v_pk_v"),
                                           ("p_w", "p_w"),
                                           ("share", "share")))
                    and abs(float(r["i_pk_a"]) - L0["i_rms_a"][j]
                            * _m.sqrt(2.0)) <= 1e-8 * L0["i_rms_a"][j] * 2)
        except (KeyError, ValueError, IndexError) as exc:
            good = False
            r = dict(r, error=repr(exc))
        if not good:
            bad.append((j, {c: r.get(c) for c in ("freq_hz", "i_rms_a",
                                                  "refused", "error")}))
    check("the real run's loads.csv in the run folder: the openEMS header, "
          "1 W delivered, the shared columns, one row per load per frequency "
          "with the read-out's own values (current, voltage, power, share; "
          "nothing refused; s11_abs the port's |S11| there), and byte for "
          "byte what Results > Loads > Export CSV... writes at 1 W",
          comments is not None and bool(comments)
          and comments[0].startswith("# EMStudio per-load current and power "
                                     "read-out (openems)")
          and any("1 W DELIVERED to the feed" in c for c in comments)
          and any(c.startswith("# s11_abs:") and "this run has one port" in c
                  for c in comments)
          and header == _LOADS_CSV_COLUMNS
          and len(rows) == len(lp["freq_hz"]) and not bad and same,
          "{0}: header {1}, {2} rows of {3}, bad {4}, same as the export "
          "{5}".format(path, "ok" if header == _LOADS_CSV_COLUMNS else header,
                       len(rows or []), len(lp["freq_hz"]) if lp else "?",
                       bad[:2], same)[:400])

    # -- the runner's read-out step, on a fixture from that run's files -----
    def fixture(refuse_k, csv_blocked=False, pf_raises=False,
                empty_probe=False, freq_scale=1.0, n_ports=1):
        """runner._attach_loads on a copy of the run's loads_info.json and
        load_1.csv with frequency ``refuse_k``'s delivered power set to
        -1 W (the read-out's 'feed accepted no power'; None: none);
        ``csv_blocked`` puts a DIRECTORY where loads.csv goes;
        ``pf_raises``: the result's pattern_frequency() raises (the note
        line cannot be made); ``empty_probe``: load_1.csv is ZERO bytes;
        ``freq_scale``: the port sweep's frequencies scaled (no longer the
        read-out's); ``n_ports``: the analysis' port count handed to the
        step. Returns (result, folder, error)."""
        d = tempfile.mkdtemp(prefix="lloe_fx_")
        shutil.copy(os.path.join(res.gate_dir, OL.INFO_FILE), d)
        src = open(os.path.join(res.gate_dir, "load_1.csv")).read().split(
            "\n")
        rows_ = [l for l in src[1:] if l.strip()]
        if refuse_k is not None:
            c = rows_[refuse_k].split(",")
            c[5] = "-1"
            rows_[refuse_k] = ",".join(c)
        with open(os.path.join(d, "load_1.csv"), "w") as fh:
            if not empty_probe:
                fh.write("\n".join([src[0]] + rows_) + "\n")
        if csv_blocked:
            os.makedirs(os.path.join(d, "loads.csv"))
        r = copy.copy(res)
        r.meta = {}
        r.load_power = None
        if freq_scale != 1.0:
            r.freq = [f * freq_scale for f in res.freq]
        if pf_raises:
            def _boom():
                raise RuntimeError("gate stub: no pattern frequency")
            r.pattern_frequency = _boom
        try:
            OR._attach_loads(r, d, n_ports=n_ports)
        except BaseException as exc:                         # noqa: BLE001
            # BaseException: a StopIteration out of a reader (the empty
            # probe file, engine review 2026-10-25) must FAIL a named check
            # here, never end the gate
            return r, d, "{0}: {1}".format(type(exc).__name__, exc)
        return r, d, ""

    jx = kb + 3 if kb + 3 < len(res.freq) else kb - 3
    r1, d1, e1 = fixture(jx)
    r2, d2, e2 = fixture(kb)
    n1 = [t for t in r1.meta.get("notes") or [] if t.startswith("Loads at ")]
    n2 = [t for t in r2.meta.get("notes") or [] if t.startswith("Loads at ")]
    _c1, h1, rows1 = _read_loads_csv(os.path.join(d1, "loads.csv"))
    lp1 = r1.load_power or {}
    ok1 = (lp1.get("check") or {}).get("ok_per_freq") or []
    vals = ("i_rms_a", "i_pk_a", "v_pk_v", "v_rms_v", "p_w", "share",
            "v_r_pk_v")
    row_x = (rows1 or [{}] * (jx + 1))[jx] if rows1 and len(rows1) > jx \
        else {}
    row_k = rows1[kb] if rows1 and len(rows1) > kb else {}
    check("the runner's read-out step (runner._attach_loads) on a fixture "
          "from that run's probe files, one frequency's feed taking no "
          "power: that frequency REFUSED and ONLY that one — its loads.csv "
          "row with every value cell empty and the reason under 'refused', "
          "the others with numbers — and the note line still at the best "
          "match, counting it ('Not shown at 1 frequency'); refused AT the "
          "note's own frequency, the line says 'not shown' and why, with no "
          "number",
          not e1 and not e2 and len(ok1) == len(res.freq)
          and ok1.count(False) == 1 and not ok1[jx]
          and h1 == _LOADS_CSV_COLUMNS
          and all(row_x.get(c) == "" for c in vals)
          and "accepted no power" in row_x.get("refused", "")
          and row_x.get("z_re_ohm", "") != ""
          and all(row_k.get(c, "") != "" for c in vals)
          and row_k.get("refused") == ""
          and len(n1) == 1 and _LOADS_NOTE.match(n1[0]) is not None
          and "Not shown at 1 frequency (run-time check)." in n1[0]
          and len(n2) == 1
          and n2[0].startswith("Loads at {0:.6g} MHz (best match): not shown "
                               "— load 'Load': the feed accepted no power"
                               .format(fb / 1e6))
          and "Every frequency the check passed: Results > Loads." in n2[0]
          and not re.search(r"A rms|V pk|%", n2[0]),
          "errors {0!r}/{1!r}; refused {2}; row {3}: {4}; note {5!r}; at the "
          "note's frequency {6!r}".format(
              e1, e2, [j for j, o in enumerate(ok1) if not o], jx,
              {c: row_x.get(c) for c in ("p_w", "refused")}, n1[:1],
              n2[:1])[:400])
    r3, _d3, e3 = fixture(jx, csv_blocked=True)
    warns = [w for w in r3.meta.get("warnings") or []
             if "loads.csv could not be written" in w]
    n3 = [t for t in r3.meta.get("notes") or [] if t.startswith("Loads at ")]
    check("writing the read-out never fails a run: a run folder where "
          "loads.csv cannot be written gives ONE warning naming loads.csv "
          "(the run's warnings, its 'EMStudio: WARNING - ' form), no "
          "exception, and the read-out and its note line are kept",
          not e3 and len(warns) == 1
          and warns[0].startswith("EMStudio: WARNING - ")
          and r3.load_power is not None and len(n3) == 1,
          "error {0!r}; warnings {1!r}; notes {2}".format(
              e3, [w[:90] for w in r3.meta.get("warnings") or []],
              len(n3))[:300])

    # |S11| beside the read-out (2026-10-26; the engine review found
    # s11_abs left empty on openEMS while result.s11 is the one port's
    # reflection): this ONE-port run's read-out carries |S11| at each of
    # its own frequencies — the run's port sweep, the same list — and so
    # do its loads.csv and the export (above). Where the port's sweep is
    # NOT the read-out's frequency list (a fixture with it scaled 1 %),
    # and on an analysis with two ports, it stays EMPTY, and the header
    # says it is not available — never a number from another frequency.
    s11l = lp.get("s11_abs") if lp else None
    r4, d4, e4 = fixture(None, freq_scale=1.01)
    r5, d5, e5 = fixture(None, n_ports=2)
    c4, _h4, rows4 = _read_loads_csv(os.path.join(d4, "loads.csv"))
    c5, _h5, rows5 = _read_loads_csv(os.path.join(d5, "loads.csv"))

    def empty_s11(r_, c_, rows_):
        return (r_.load_power is not None
                and "s11_abs" not in r_.load_power and bool(rows_)
                and all(x.get("s11_abs") == "" for x in rows_)
                and any(c.startswith("# s11_abs:")
                        and "not available for this run" in c
                        for c in c_ or ()))
    check("s11_abs on a ONE-port run: the read-out carries the port's |S11| "
          "at each of its own frequencies (to 1e-12), as a single-port NEC-2 "
          "run's does; with the port's sweep not the read-out's frequencies, "
          "and on a two-port analysis, it stays empty and the header says "
          "'not available for this run'",
          s11l is not None and len(s11l) == len(s11)
          and lp["freq_hz"] == list(res.freq)
          and all(abs(a - b) <= 1e-12 * max(b, 1e-12)
                  for a, b in zip(s11l, s11))
          and not e4 and not e5 and empty_s11(r4, c4, rows4)
          and empty_s11(r5, c5, rows5),
          "{0} values (first {1}); scaled sweep: {2}; two ports: {3}{4}"
          .format(len(s11l or []), (s11l or [None])[0],
                  "empty" if empty_s11(r4, c4, rows4) else "NOT empty",
                  "empty" if empty_s11(r5, c5, rows5) else "NOT empty",
                  "; " + (e4 or e5) if (e4 or e5) else "")[:300])

    # The note line that CANNOT be made (the gate review of 2026-10-25:
    # this branch never ran, and a step that re-raised there — failing the
    # run — passed): the result's pattern_frequency() raising gives ONE
    # warning saying the note line could not be made, in the run's
    # 'EMStudio: WARNING - ' form, no exception, no note line — and
    # loads.csv still written, every row.
    r6, d6, e6 = fixture(None, pf_raises=True)
    w6 = [w for w in r6.meta.get("warnings") or []
          if "note line could not" in w]
    n6 = [t for t in r6.meta.get("notes") or [] if t.startswith("Loads at")]
    _c6, h6, rows6 = _read_loads_csv(os.path.join(d6, "loads.csv"))
    check("a note line that cannot be made never fails a run: the result's "
          "pattern_frequency() raising gives ONE warning that the note line "
          "could not be made ('EMStudio: WARNING - ' form), no exception, no "
          "note line, and loads.csv still written with every row",
          not e6 and len(w6) == 1 and w6[0].startswith("EMStudio: WARNING - ")
          and "gate stub: no pattern frequency" in w6[0] and not n6
          and r6.load_power is not None and h6 == _LOADS_CSV_COLUMNS
          and len(rows6 or []) == len(res.freq),
          "error {0!r}; warnings {1!r}; notes {2}; csv rows {3}".format(
              e6, [w[:100] for w in r6.meta.get("warnings") or []], len(n6),
              len(rows6 or []))[:300])

    # A ZERO-BYTE probe file (the engine review of 2026-10-25: the reader's
    # next() raised StopIteration, which the step did not catch, so the RUN
    # failed although its S-parameters were good — contradicting its own
    # "a WARNING" docstring): ONE warning that the read-out could not be
    # built, no exception, no read-out, no note line, no loads.csv.
    r7, d7, e7 = fixture(None, empty_probe=True)
    w7 = [w for w in r7.meta.get("warnings") or []
          if "read-out could not be built" in w]
    n7 = [t for t in r7.meta.get("notes") or [] if t.startswith("Loads at")]
    check("an EMPTY probe file (load_1.csv, zero bytes) never fails a run: "
          "ONE warning that the per-load read-out could not be built, naming "
          "the file, no exception, no read-out, no note line, no loads.csv",
          not e7 and len(w7) == 1 and "load_1.csv is empty" in w7[0]
          and r7.load_power is None and not n7
          and not os.path.exists(os.path.join(d7, "loads.csv")),
          "error {0!r}; warnings {1!r}; notes {2}".format(
              e7, [w[:120] for w in r7.meta.get("warnings") or []],
              len(n7))[:300])


def sec_deck(ctx):
    """The decks: v1.14.0's byte for byte without a load; with one, what the
    deck says before openEMS sees anything."""
    import ast
    import hashlib
    import FreeCAD
    from emstudio.solvers.openems import writer as W
    from emstudio.templates import patch
    say("-- 0. decks")
    for tag, make in (("dipole_open",
                       lambda d: dipole(d, gap="open")[:2]),
                      ("patch_template", lambda d: (
                          patch.makePatch(d), None))):
        doc = FreeCAD.newDocument("lloe_frz" + tag)
        ana, sol = make(doc)
        # These two pins ARE the claim "without Auto-Fine Mesh = the deck
        # every release since v1.14.0 wrote": a new analysis has it on
        # (v1.18.0). ⚠ Every model of this gate has the property REMOVED
        # (a gate stand-in's state: off, and no note): the load machinery
        # it proves was measured on that grid, and an analysis holding a
        # load keeps that grid in the product too (writer._auto_fine_on).
        if "AutoFineMesh" in ana.PropertiesList:
            ana.removeProperty("AutoFineMesh")
        if sol is None:
            sol = [o for o in ana.Group if getattr(o, "EMStudioType", "")
                   == "EMStudio::SolverOpenEMS"][0]
        wd = os.path.join(_CTX["wd"], "frozen_" + tag)
        os.makedirs(wd, exist_ok=True)
        deck, _z0, _nr = W.write_deck(ana, sol, wd)
        FreeCAD.closeDocument(doc.Name)
        # ...but for the block a switched-off model's deck gains when the
        # rules WOULD change its grid: the notes header, the printed
        # Auto-Fine note and a blank line (diffed against v1.17.0's deck,
        # 2027-01-01: those three lines and nothing else).
        import re
        raw = re.sub(rb"# EMStudio model notes[^\n]*\n"
                     rb"print\(\"EMStudio: NOTE - Auto-Fine Mesh is off[^\n]*\n\n",
                     b"", open(deck, "rb").read())
        h = hashlib.sha256(raw).hexdigest()
        check("no load: the {0} deck is v1.14.0's, byte for byte".format(tag),
              h == FROZEN_V1140[tag], h[:16])
    doc = FreeCAD.newDocument("lloe_decktext")
    ana, sol, geo = dipole(doc, load=("Series R-L-C", 10.0, 20e-9, 1.5e-12))
    wd = os.path.join(_CTX["wd"], "decktext")
    os.makedirs(wd, exist_ok=True)
    deck, _z0, _nr = W.write_deck(ana, sol, wd)
    FreeCAD.closeDocument(doc.Name)
    txt = open(deck).read()
    i_ver = txt.find("raise SystemExit(_ld_why)")
    i_fdtd = txt.find("FDTD = openEMS(")
    i_geo = txt.find("CSX.AddMetal")
    check("the version refusal runs before openEMS or any geometry is "
          "touched", 0 < i_ver < i_fdtd and i_ver < i_geo,
          "%d %d %d" % (i_ver, i_fdtd, i_geo))
    m = re.search(r"^_LD_SPECS = (.*)$", txt, re.M)
    specs = ast.literal_eval(m.group(1)) if m else []
    vals = [sp.get(key) for sp in specs for key in ("R", "L", "C")]
    check("the deck's load specs carry the values to write and NO zero",
          len(specs) == 1 and None not in [specs[0]["R"], specs[0]["L"],
                                           specs[0]["C"]]
          and all(v is None or v > 0 for v in vals), repr(vals))
    check("both load ends become grid lines (_port_end, like a port's)",
          len(re.findall(r"_port_end\('z', 3[67]\.\d+, .*# load 'Load'",
                         txt)) == 2)
    check("the run banner announces the NrTS the guard set, not a literal",
          "(NrTS=%d, EndCriteria=" in txt and "_ld_info['nrts']" in txt)
    # A LINE's own transverse position goes onto the grid (a port's
    # edges2grid rule). Drawn where nothing else puts a grid line — 0.6 mm
    # off the strip's centre — it must still be one. On the centre line (the
    # feed port's own) this was invisible: a mutant that dropped the line
    # survived every other check (2026-10-20).
    doc = FreeCAD.newDocument("lloe_offaxis")
    ana, sol, geo = dipole(doc, load=("Series R-L-C", 50.0, 0, 0),
                           line_x=0.6)
    wd = os.path.join(_CTX["wd"], "offaxis")
    os.makedirs(wd, exist_ok=True)
    W.write_deck(ana, sol, wd)
    FreeCAD.closeDocument(doc.Name)
    try:
        pv, err = preview(wd), ""
    except Exception as exc:                                   # noqa: BLE001
        pv, err = None, str(exc)
    xs = pv["lines"][0] if pv else []
    near = sorted(xs, key=lambda x: abs(x - 0.6))[:3]
    check("a load line drawn off every other grid line (x = 0.6 mm) is put "
          "on the grid itself, as a port's line is",
          any(abs(x - 0.6) < 1e-6 for x in xs),
          "nearest x lines %s" % near if pv else err[:120])
    # The runner's truncation warning on a GUARDED run (review, 2026-10-21:
    # it said "NrTS = 144928, from MaxTimesteps" while MaxTimesteps was
    # 60,000 — the guard had raised it by 1/t). Fed openEMS's own lines.
    from emstudio.solvers.openems import runner as R_

    class _Sol(object):
        MaxTimesteps = 60000
        EndCriteriaDB = -80.0
    wt = R_._DeckWatch(None)
    for ln in ("EMStudio: LOAD GUARD dt0=2.019650000e-12 src=replica "
               "t=0.414 nrts=144928 guard=on need=load_1:0.06:1e22",
               "EMStudio: starting openEMS run (NrTS=144928, "
               "EndCriteria=1e-08)...",
               "[@        8s] Timestep:         4059 || Speed:   74.5 MC/s "
               "(1.983e-03 s/TS) || Energy: ~4.05e-20 (-51.63dB)",
               "Max. number of timesteps was reached before the end-criteria "
               "of -80dB was reached."):
        wt(ln)
    got = wt.warning(_Sol()) or ("", "")
    check("a guarded run's truncation warning says NrTS 144928 is "
          "MaxTimesteps 60000 raised by 1/t for the load guard, not 'from "
          "MaxTimesteps'", got[0] == "warning"
          and "NrTS = 144928, MaxTimesteps 60000 raised by 1/t = 2.42"
          in got[1] and "from MaxTimesteps" not in got[1], got[1][:160])


def _bar_dipole(doc, load, gap=2.0, side=2.0, feed_gap=2.0):
    """The critic's u2 family through the product: square-bar arms (side x
    side mm, solid PEC), feed and load gaps ``gap`` mm, a load line on the
    bar's axis. Every cell beside the gaps is side/2 x side/2 x gap: the
    load cell is (one of) the smallest, so IT sets openEMS's time step."""
    from emstudio.objects import material as M, ports as P, load as LD
    h = side / 2
    zlo, zhi = Z_LOAD - gap / 2, Z_LOAD + gap / 2
    fg = feed_gap / 2
    arms = [_box(doc, "BarLow", (-h, -h, -HALF), (h, h, -fg)),
            _box(doc, "BarUp1", (-h, -h, fg), (h, h, zlo)),
            _box(doc, "BarUp2", (-h, -h, zhi), (h, h, HALF))]
    feed = _line(doc, "Feed", (0, 0, -fg), (0, 0, fg))
    gl = _line(doc, "Gap", (0, 0, zlo), (0, 0, zhi))
    ana, sol = _analysis(doc, endc=-60.0)
    mat = M.makeMaterial(doc, ana)
    mat.References = [(a, "") for a in arms]
    p1 = P.makeLumpedPort(doc, ana)
    p1.References = [(feed, "Edge1")]
    kind, r, l, c = load
    ld = LD.makeLumpedLoad(doc, ana, references=[(gl, "Edge1")],
                           load_type=kind, r_ohm=r, l_h=l, c_f=c)
    ld.Label = "Load"
    doc.recompute()
    return ana, sol, {"start": [0, 0, zlo], "stop": [0, 0, zhi], "load": ld}


def _nan_failure(exc):
    msg = str(exc)
    return ("not a number (NaN)" in msg and "first progress report" in msg
            and "never in the simulation" not in msg)


def sec_stability(ctx):
    """The guard, the NaN abort, the scaled NrTS, the dt re-run."""
    import FreeCAD
    from emstudio.solvers.base import SolverError
    from emstudio.solvers.openems import runner as R
    from emstudio.solvers.openems import lumped
    say("-- 5. stability")
    load = ("Series R-L-C", 1000.0, 20e-9, 0)
    # (a) guard OFF: the run must be stopped at the first progress line.
    doc = FreeCAD.newDocument("lloe_off")
    ana, sol, _g = dipole(doc, load=load)
    t0 = time.time()
    try:
        run(ana, sol, "guard_off", env={lumped.GUARD_HOOK_ENV: "off"})
        err = None
    except SolverError as exc:
        err = exc
    wall = time.time() - t0
    FreeCAD.closeDocument(doc.Name)
    msg = str(err) if err else ""
    m = re.search(r"at timestep (\d+), its first progress report", msg)
    check("guard OFF, R 1 k + L 20 nH (ratio ~0.06): the RUNNER stops it at "
          "the first progress line with a NaN error naming 'Load'",
          err is not None and _nan_failure(err) and "'Load'" in msg
          and "guard was OFF" in msg, msg[:160].replace("\n", " | "))
    check("...within the first few thousand of its 60,000 timesteps and "
          "seconds (not MaxTimesteps — 390 s for the design's probe)",
          m is not None and int(m.group(1)) < 6000 and wall < 60,
          "timestep %s, %.1f s" % (m.group(1) if m else "?", wall))
    # (b) guard ON (Anchor 1's sR1kL20): t < 1, NrTS and dt as announced.
    if "sR1kL20" not in ctx:
        doc = FreeCAD.newDocument("lloe_on")
        ana, sol, _g = dipole(doc, load=load)
        ctx["sR1kL20"] = run(ana, sol, "sR1kL20")
        FreeCAD.closeDocument(doc.Name)
    res = ctx["sR1kL20"]
    info = json.load(open(os.path.join(res.gate_dir, "loads_info.json")))
    t = info["t"]
    banner = log_has(res, r"starting openEMS run \(NrTS=(\d+)")
    nb = int(re.search(r"NrTS=(\d+)", banner[0]).group(1)) if banner else -1
    mx = log_has(res, r"Max\. number of timesteps: (\d+)")
    nmax = int(re.search(r"timesteps: (\d+)", mx[0]).group(1)) if mx else -2
    dts = log_has(res, r"FDTD timestep is:")
    dt_run = float(lumped.TIMESTEP_RE.search(dts[0]).group(1)) if dts else 0
    check("guard ON: the time step is reduced (0.25 <= t < 1) and the run "
          "is finite", 0.25 <= t < 1.0 and all(
              math.isfinite(abs(x)) for x in res.s11), "t = %g" % t)
    check("the deck announces NrTS = ceil(MaxTimesteps / t) and openEMS runs "
          "to exactly that cap",
          nb == math.ceil(60000 / t) == nmax and info["nrts"] == nb,
          "banner %d, openEMS %d, expected %d" % (nb, nmax,
                                                  math.ceil(60000 / t)))
    check("openEMS's own time step is t x the deck's (the deck's copy of "
          "openEMS's formula, to its 6 printed digits)",
          abs(dt_run - t * info["dt0_s"]) <= 1e-5 * dt_run,
          "%.6g vs %.6g" % (dt_run, t * info["dt0_s"]))
    # The same grid with NO reduction (Anchor 1's 50 ohm run). ⚠ Run here
    # when this section runs alone (the mutation runs do): the fallback used
    # to be THIS run, whose step IS reduced, and the check then failed on
    # every stability-only run whatever the mutant — a catch by the gate's
    # own wiring, not by the product (found 2026-10-20).
    if "sR50" not in ctx:
        doc = FreeCAD.newDocument("lloe_st_r50")
        ana, sol, _g = dipole(doc, load=("Series R-L-C", 50.0, 0, 0))
        ctx["sR50"] = run(ana, sol, "sR50")
        FreeCAD.closeDocument(doc.Name)
    zl = log_has(ctx["sR50"], r"FDTD timestep is:")
    dt_free = (float(lumped.TIMESTEP_RE.search(zl[0]).group(1)) if zl
               else float("nan"))
    check("...and on a run with no reduction openEMS's step IS the deck's "
          "copy (same grid)", abs(dt_free - info["dt0_s"]) <= 1e-5 * dt_free,
          "%.6g vs %.6g" % (dt_free, info["dt0_s"]))
    notes = res.meta.get("notes", [])
    # The note's NUMBERS against the run (review, 2026-10-21: only its
    # words were checked, and a note printing the un-raised NrTS and t in
    # place of 1/t passed).
    nn = None
    for n_ in notes:
        m_ = re.search(r"time step is ([0-9.eE+-]+) x openEMS's own \(([0-9.eE+-]+)"
                       r" ps instead of ([0-9.eE+-]+) ps\).*NrTS was raised "
                       r"from (\d+) to (\d+).*takes about ([0-9.eE+-]+) x "
                       r"as long", n_)
        if m_:
            nn = m_.groups()
    check("the results notes say the step was reduced, by how much, and what "
          "it costs — t, both steps, NrTS 60000 -> the cap openEMS ran to, "
          "and 1/t, each as the run had them",
          nn is not None and abs(float(nn[0]) - float("%.3g" % t)) < 1e-12
          and abs(float(nn[1]) - float("%.4g" % (t * info["dt0_s"] * 1e12)))
          < 1e-9 and abs(float(nn[2]) - float("%.4g" % (info["dt0_s"] * 1e12)))
          < 1e-9 and int(nn[3]) == 60000 == info["nrts_asked"]
          and int(nn[4]) == nb == info["nrts"]
          and abs(float(nn[5]) - float("%.2g" % (1.0 / t))) < 1e-9,
          repr(nn))
    # (c) NaN abort on a run with NO load, and a load fault, fed to the
    #     watch directly (both are the same code path the runs above take).
    class _J(object):
        n = 0

        def abort(self):
            self.n += 1
    w = R._DeckWatch(None)
    w.job = _J()
    w("[@        4s] Timestep:         2030 || Speed:   83.5 MC/s "
      "(1.992e-03 s/TS) || Energy: ~  -nan (- 0.00dB)")
    e = w.fault_error("", None)
    check("the NaN abort is for EVERY openEMS run: a NaN progress line with "
          "no load aborts at once and says no load is in the model",
          w.job.n == 1 and e is not None
          and "No lumped load is in this model" in str(e), str(e)[:80])
    w = R._DeckWatch(None)
    w.job = _J()
    w("Operator::Calc_LumpedElements(): Warning: Lumped Element capacity is "
      "too small for its size! skipping.  ID: 6 @ Property: load_1")
    w("Running FDTD engine... this may take a while... grab a cup of coffee?!?")
    e = w.fault_error("", {"loads": [{"k": 1, "label": "Choke"}]})
    check("openEMS's 'capacity is too small ... skipping' about a load is a "
          "FAULT: the run is stopped at the engine start, the load named",
          w.job.n == 1 and e is not None and "'Choke'" in str(e),
          str(e)[:80])
    # (d) A grid where the LOAD cell sets openEMS's time step (the critic's
    #     demand). EMStudio's own meshes put thirds-rule slivers (0.33 mm on
    #     this bar, 0.67 mm on the strip) beside every conductor end, and
    #     those set the step — the design probe's situation, which gave its
    #     loads hidden headroom. A load gap SHORTER than the slivers makes
    #     the load cell the smallest: a 2 x 2 mm bar, a 0.2 mm load gap.
    #     There the law is tested from both sides with the guard OFF — NaN
    #     at half of it, finite at 1.6 x — and with the guard ON at half.
    doc = FreeCAD.newDocument("lloe_sg")
    ana, sol, geo = _bar_dipole(doc, ("Series R-L-C", 50.0, 0, 0),
                                gap=SG_GAP)
    r0 = run(ana, sol, "sg_r50")
    pv = preview(r0.gate_dir)
    lines = pv["lines"]
    edges, lo, hi = g_own_edges(lines, geo["start"], geo["stop"], 2)
    P = [g_deltas(l)[0][:-1] for l in lines]
    cells = [1.0 / math.sqrt(1 / a ** 2 + 1 / b ** 2 + 1 / c ** 2)
             for a in P[0] for b in P[1] for c in P[2]]
    j, q, i = lo[0], lo[1], lo[2]
    mine = 1.0 / math.sqrt(1 / P[0][j] ** 2 + 1 / P[1][q] ** 2
                           + 1 / P[2][i] ** 2)
    check("short-gap bar: the load's own cell is the grid's smallest (its "
          "Courant step is the minimum), so it sets openEMS's time step",
          mine <= min(cells) * (1 + 1e-6),
          "load cell %.4g x %.4g x %.4g mm" % (P[0][j], P[1][q], P[2][i]))
    dts = log_has(r0, r"FDTD timestep is:")
    dt = float(lumped.TIMESTEP_RE.search(dts[0]).group(1)) if dts else 0.0
    da = min(P[0][j - 1], P[0][j]) * 1e-3
    db = min(P[1][q - 1], P[1][q]) * 1e-3
    law = 0.64 * (C0 * dt) ** 2 * (1 / da ** 2 + 1 / db ** 2)
    cvac = edges[0][3]

    def l_for(ratio, r=100.0):
        zmin = 1.0 / (2 * math.pi * F2 * ratio * cvac * 20.0)
        return math.sqrt(zmin ** 2 - r ** 2) / (2 * math.pi * F2)

    for fac, expect_nan in ((0.5, True), (1.6, False)):
        geo["load"].Resistance = "100 Ohm"
        geo["load"].Inductance = "{0!r} H".format(l_for(fac * law))
        doc.recompute()
        try:
            rr = run(ana, sol, "sg_off_%g" % fac,
                     env={lumped.GUARD_HOOK_ENV: "off"})
            err = None
        except SolverError as exc:
            err, rr = exc, None
        if expect_nan:
            check("short-gap bar, guard OFF, cut cell at 0.5 x the law "
                  "(ratio %.3g, L %.3g uH): NaN, stopped by the runner"
                  % (fac * law, l_for(fac * law) * 1e6),
                  err is not None and _nan_failure(err),
                  str(err)[:90].replace("\n", " | ") if err else "ran clean")
        else:
            check("short-gap bar, guard OFF, cut cell at 1.6 x the law "
                  "(ratio %.3g): finite — the law is not wildly cautious, "
                  "and the guard's 1.5 x margin sits between" % (fac * law),
                  rr is not None and all(math.isfinite(abs(x))
                                         for x in rr.s11),
                  str(err)[:90] if err else "")
    geo["load"].Inductance = "{0!r} H".format(l_for(0.5 * law))
    # -80 dB for THIS run: its read-out is checked at EVERY frequency, and
    # near the band top, where the Gaussian excitation is weakest, the probe
    # ratio of this 1.8 kohm cell is truncation-limited — the same deck at
    # -60 dB read worst 0.0095, 0.044 and 0.069 in three runs (openEMS's end
    # check is on a wall-clock interval), the last over the read-out's 5 %;
    # at -80 dB 0.0066 (build-logs, dev_sg_on_endc80.log).
    sol.EndCriteriaDB = float(os.environ.get("LLOE_ENDC", "-80"))
    doc.recompute()
    try:
        r_on = run(ana, sol, "sg_on")
        err = None
    except SolverError as exc:
        err, r_on = exc, None
    FreeCAD.closeDocument(doc.Name)
    t_on = json.load(open(os.path.join(r_on.gate_dir, "loads_info.json")))[
        "t"] if r_on is not None else None
    check("short-gap bar: the same 0.5 x-law load with the guard ON runs "
          "finite at t = %s (< 1)" % t_on,
          r_on is not None and t_on is not None and t_on < 1.0
          and all(math.isfinite(abs(x)) for x in r_on.s11),
          str(err)[:100] if err else "")
    # ⚠ A missing read-out is a FAIL here, never a skipped check (review,
    # 2026-10-21: this check used to be skipped when load_power was None).
    lp_on = getattr(r_on, "load_power", None) if r_on is not None else None
    c3 = lp_on["check"] if lp_on else {"ok_per_freq": [False], "worst":
                                        float("nan"), "reason": "no read-out"}
    check("short-gap bar: ...and its element measures as written "
          "(read-out present, its check passing at every frequency, worst "
          "%.2e)" % c3["worst"], lp_on is not None and all(c3["ok_per_freq"]),
          c3["reason"])


def sec_box(ctx):
    """Box loads: Anchor 1 against a box port; a box over an UNCUT strip
    equals the box across a gap; a line and a box on a wide conductor."""
    import FreeCAD
    say("-- 7. box loads")
    doc = FreeCAD.newDocument("lloe_zbox")
    ana, sol, geo = dipole(doc, gap="port", shape="box")
    zres = run(ana, sol, "zmat_box", full=True)
    FreeCAD.closeDocument(doc.Name)
    zprev = preview(zres.gate_dir)
    lines = zprev["lines"]
    c_feed = g_cvac(lines, geo["feed"][0], geo["feed"][1], 2)
    c_gap = g_cvac(lines, geo["start"], geo["stop"], 2)
    Z = zmatrix_exact(zres, c_feed, c_gap)
    for tag, load in (("box_sR50", ("Series R-L-C", 50.0, 0, 0)),
                      ("box_sL20", ("Series R-L-C", 0, 20e-9, 0)),
                      ("box_sRLC", ("Series R-L-C", 10.0, 20e-9, 1.5e-12))):
        doc = FreeCAD.newDocument("lloe_" + tag)
        ana, sol, geo = dipole(doc, load=load, shape="box")
        try:
            res = run(ana, sol, tag)
        except Exception as exc:                               # noqa: BLE001
            FreeCAD.closeDocument(doc.Name)
            check("{0}: the run completes".format(tag), False,
                  str(exc)[:200].replace("\n", " | "))
            continue
        FreeCAD.closeDocument(doc.Name)
        ctx[tag] = res
        pv = preview(res.gate_dir)
        kind, r, l, c = load
        form, exp, zl = g_case(pv["lines"], geo["start"], geo["stop"], 2,
                               kind, r, l, c)
        el = pv["elements"].get("load_1", {})
        box = el.get("box", ((0, 0, 0), (0, 0, 0)))
        check("{0}: openEMS gets the box across the strip's whole width "
              "({1}) as drawn".format(tag, form),
              abs(box[0][0] + 1) < 1e-5 and abs(box[1][0] - 1) < 1e-5
              and pv["lines"] == lines, repr(box))
        w1 = anchor1(Z, res, zl)
        check("Anchor 1 {0} against a BOX port: |dGamma| <= {1}".format(
            tag, A1_TOL), w1 <= A1_TOL, "worst %.4f" % w1)
        kept = g_shunt(pv["lines"], geo["start"], geo["stop"], 2, form,
                       exp["R"], exp["L"], exp["C"], F2)
        teeth(tag, Z, res, form, exp, kept)
        # The box loads' read-out (review, 2026-10-21: none was checked, so
        # losing it for every box load left the gate green).
        readout_vs_theory(tag, res, Z, zl)
    # Option B: the box over an UNCUT strip — the element replaces the metal
    # inside it (CalcPEC runs before the lumped elements).
    doc = FreeCAD.newDocument("lloe_uncut")
    ana, sol, geo = dipole(doc, load=("Series R-L-C", 0, 20e-9, 0),
                           shape="box", uncut=True)
    res_u = run(ana, sol, "box_uncut_sL20")
    FreeCAD.closeDocument(doc.Name)
    ref = ctx["box_sL20"]
    zu = _wmax(abs(res_u.zin[k] - ref.zin[k]) / abs(ref.zin[k])
               for k in inner_idx(ref.freq))
    check("a box drawn over an UNCUT strip is the load across a gap "
          "(Zin within {0:.0%})".format(UNCUT_TOL), zu <= UNCUT_TOL,
          "worst %.4f" % zu)
    # Line vs box on a 10 mm strip (several cells wide at MR 60).
    out = {}
    for shape in ("line", "box"):
        doc = FreeCAD.newDocument("lloe_w10" + shape)
        ana, sol, geo = dipole(doc, load=("Series R-L-C", 50.0, 0, 0),
                               shape=shape, w=10.0)
        ana.MeshResolution = 60
        # -50 dB: these two grids are the gate's largest, and the bound
        # (LINE_BOX_TOL 0.02) is an order above the truncation residual
        # (~1e-3 at -50 dB on this dipole).
        sol.EndCriteriaDB = -50.0
        doc.recompute()
        out[shape] = run(ana, sol, "w10_" + shape)
        FreeCAD.closeDocument(doc.Name)
    lb = _wmax(abs(out["line"].s11[k] - out["box"].s11[k])
               for k in inner_idx(out["line"].freq))
    info = json.load(open(os.path.join(out["line"].gate_dir,
                                       "loads_info.json")))
    rec = info["loads"][0]
    check("10 mm strip: a line and a box of the same 50 ohm stay within "
          "{0:g} in Gamma (they are different models: measured, not "
          "assumed)".format(LINE_BOX_TOL), lb <= LINE_BOX_TOL,
          "worst %.4f, gap %d lines across" % (lb, rec["gap_lines"]))
    notes = " ".join(out["line"].meta.get("notes", []))
    # The VALUE, against this file's own sum on the deck's own grid (review,
    # 2026-10-21: "more than 1.5 x its own edge" was all that was checked,
    # and a doubled gap capacitance passed).
    g_w10 = g_gap_total(info["lines_mm"], 10.0, Z_LOAD - 0.5, Z_LOAD + 0.5)
    check("...the line's notes report the WHOLE gap's capacitance — the "
          "gate's own sum over every grid edge across the 10 mm strip, "
          "{0:.4g} fF — and advise a box".format(g_w10 * 1e15),
          abs(rec["shunt_total_f"] - g_w10) <= 1e-6 * g_w10
          and rec["shunt_total_f"] > rec["shunt_own_f"] * 1.5
          and "draw a BOX" in notes and "in all" in notes,
          "own %.4g fF, gap %.4g fF" % (rec["shunt_own_f"] * 1e15,
                                        rec["shunt_total_f"] * 1e15))


def _refuses(label, fn, phrase, exc_type=Exception):
    try:
        fn()
    except Exception as exc:                                   # noqa: BLE001
        msg = str(exc)
        check("refuses: " + label, isinstance(exc, exc_type)
              and phrase.lower() in msg.lower(),
              "{0}: {1}".format(type(exc).__name__,
                                msg[:140].replace("\n", " | ")))
        return msg
    check("refuses: " + label, False, "no error raised")
    return ""


def sec_refusals(ctx):
    """Each refusal on its message AND its type."""
    import FreeCAD
    import Part
    from emstudio.objects import load as LD, material as M
    from emstudio.objects import transmission_line as TL
    from emstudio.objects import solver_objs as SO
    from emstudio.solvers.base import SolverError
    from emstudio.solvers.openems import writer as W, lumped
    from emstudio.solvers.palace import runner as PR
    say("-- 8. refusals")
    E = W.OpenEMSModelError
    wd = os.path.join(_CTX["wd"], "refuse")
    os.makedirs(wd, exist_ok=True)

    def write(ana, sol):
        return W.write_deck(ana, sol, wd)

    doc = FreeCAD.newDocument("lloe_ref")
    ana, sol, geo = dipole(doc, load=("Series R-L-C", 50.0, 0, 0))
    ld = geo["load"]

    def with_vals(kind, r=0.0, l=0.0, c=0.0, x=0.0):
        ld.LoadType = kind
        ld.Resistance = "{0!r} Ohm".format(r)
        ld.Inductance = "{0!r} H".format(l)
        ld.Capacitance = "{0!r} F".format(c)
        ld.Reactance = "{0!r} Ohm".format(x)

    with_vals("Fixed R + jX", r=10.0, x=40.0)
    msg = _refuses("Fixed R + jX, with the Series R-L-C at band centre",
                   lambda: write(ana, sol), "L = X / (2 pi f0) = 7.074 nH", E)
    check("...and Run Solver's preflight says the same before its dialogs",
          W.loads_preflight(ana) == msg)
    with_vals("Series R-L-C")
    _refuses("an all-zero series load", lambda: write(ana, sol),
             "R, L and C all 0", E)
    with_vals("Parallel R-L-C")
    _refuses("an all-zero parallel load", lambda: write(ana, sol),
             "an open gap", E)
    with_vals("Series R-L-C", r=-5.0)
    _refuses("a negative R", lambda: write(ana, sol), "NEGATIVE", E)
    with_vals("Series R-L-C", l=1e-8, x=5.0)
    _refuses("Reactance set on an R-L-C load", lambda: write(ana, sol),
             "would be IGNORED", E)
    with_vals("Series R-L-C", r=50.0)
    # geometry of the reference
    zlo, zhi = geo["start"][2], geo["stop"][2]
    slant = _line(doc, "Slant", (0, 0, zlo), (0.3, 0, zhi))
    ld.References = [(slant, "Edge1")]
    _refuses("a line that is not along X, Y or Z", lambda: write(ana, sol),
             "does not run along X, Y or Z", E)
    arc = doc.addObject("Part::Feature", "Arc")
    arc.Shape = Part.makeCircle(0.5, FreeCAD.Vector(0, 0, Z_LOAD),
                                FreeCAD.Vector(0, 1, 0), 0, 180)
    ld.References = [(arc, "Edge1")]
    _refuses("a curved edge", lambda: write(ana, sol), "CURVED", E)
    ld.References = [(geo["elem"], "Vertex1")]
    _refuses("a vertex", lambda: write(ana, sol), "VERTEX", E)
    ld.References = [(geo["elem"], "Edge1")]
    ld.Axis = "X"
    _refuses("a line whose Axis says otherwise", lambda: write(ana, sol),
             "direction IS its axis", E)
    ld.Axis = "Auto"
    box = _sheet(doc, "Pad", -1, 1, zlo, zhi)
    ld.References = [(box, "")]
    _refuses("a box with no Axis", lambda: write(ana, sol),
             "set the load's Axis", E)
    ld.References = [(geo["arms"][1], "Edge1")]
    _refuses("a load on an edge of the conductor itself",
             lambda: write(ana, sol), "part of the conductor itself", E)
    # a separate line lying ON the strip, below the gap
    on = _line(doc, "OnMetal", (0, 0, 10.0), (0, 0, 11.0))
    ld.References = [(on, "Edge1")]
    _refuses("a line drawn ON the conductor (the metal beside it shorts "
             "it)", lambda: write(ana, sol), "runs ON or INTO metal", E)
    into = _line(doc, "IntoMetal", (0, 0, zlo - 0.4), (0, 0, zhi))
    ld.References = [(into, "Edge1")]
    _refuses("a line reaching INTO the conductor", lambda: write(ana, sol),
             "runs ON or INTO metal", E)
    narrow = _sheet(doc, "Narrow", -0.5, 0.5, 10.0, 11.0)
    ld.References = [(narrow, "")]
    ld.Axis = "Z"
    _refuses("a box over the conductor that does not cover its whole width "
             "(the metal beside it would carry the current around it)",
             lambda: write(ana, sol), "does not cover the whole "
             "cross-section", E)
    # ...and the other side of that guard: metal crossing the box's plane
    # ELSEWHERE (a twin line's other wire, 20 mm away) says nothing about a
    # box that covers its own conductor — until the guard tested each piece
    # of the cut on its own, it refused every such box.
    cover = _sheet(doc, "Cover", -1, 1, 10.0, 11.0)
    far = _sheet(doc, "FarWire", 19.0, 21.0, 5.0, 60.0)
    geo["mat"].References = [(a, "") for a in geo["arms"]] + [(far, "")]
    ld.References = [(cover, "")]
    doc.recompute()
    try:
        write(ana, sol)
        err = None
    except Exception as exc:                                   # noqa: BLE001
        err = exc
    check("...but a box covering its own conductor's whole width is NOT "
          "refused for metal crossing the same plane elsewhere (a twin "
          "line's other wire)", err is None,
          str(err)[:140].replace("\n", " | ") if err else "")
    geo["mat"].References = [(a, "") for a in geo["arms"]]
    ld.Axis = "Auto"
    ld.References = [(geo["elem"], "Edge1")]
    other = LD.makeLumpedLoad(doc, ana, references=[(geo["elem"], "Edge1")],
                              load_type="Series R-L-C", r_ohm=10.0)
    _refuses("two loads on one line", lambda: write(ana, sol), "overlap", E)
    doc.removeObject(other.Name)
    feedload = LD.makeLumpedLoad(doc, ana,
                                 references=[(doc.getObject("Feed"), "Edge1")],
                                 load_type="Series R-L-C", r_ohm=10.0)
    _refuses("a load on the feed port's own line", lambda: write(ana, sol),
             "overlaps port 1", E)
    doc.removeObject(feedload.Name)
    tl = TL.makeTransmissionLine(doc, ana, references=[
        (doc.getObject("Feed"), "Edge1"), (geo["elem"], "Edge1")])
    _refuses("a TransmissionLine object (walked past in silence before "
             "v1.15.0)", lambda: write(ana, sol), "transmission line(s)", E)
    doc.removeObject(tl.Name)
    # a line with its ends in air (4 mm off the strip's edge, more than a
    # tenth of the 10 mm local cell): a WARNING, like a port's
    short = _line(doc, "Aside", (5.0, 0, zlo), (5.0, 0, zhi))
    ld.References = [(short, "Edge1")]
    deck, _z0, _n = write(ana, sol)
    warns = [t for k, t in W.deck_model_notes(deck) if k == "warning"]
    check("a line end touching no metal is a WARNING in the deck's notes "
          "(like a port's), not a refusal",
          any("load 'Load' touches no metal at either end" in t
              for t in warns),
          repr(warns)[:120])
    ld.References = [(geo["elem"], "Edge1")]
    # deck-time refusals (they need the final grid): through the runner
    with_vals("Parallel R-L-C", r=50.0, c=1e-15)
    _refuses("a parallel C below the gap's own capacitance (openEMS would "
             "skip it, keeping the gap's)", lambda: run(ana, sol, "ref_lowc"),
             "cannot make a gap hold LESS", SolverError)
    with_vals("Series R-L-C", r=10000.0, l=2e-7)
    _refuses("a series load beyond what t = 0.25 can hold, with geometry "
             "advice", lambda: run(ana, sol, "ref_tmin"),
             "too high an impedance", SolverError)
    with_vals("Series R-L-C", r=50.0)
    _refuses("openEMS older than v0.37.0-rc1 (version patched to 0.0.36)",
             lambda: run(ana, sol, "ref_ver",
                         env={lumped.VERSION_HOOK_ENV: "0.0.36"}),
             "this openEMS reports version '0.0.36'", SolverError)
    pa = SO.makeSolverPalace(doc, ana)
    _refuses("Palace (its lumped element would be a parallel R-L-C on a "
             "mesh face, not built)",
             lambda: PR.run(ana, pa, workdir=os.path.join(wd, "pa")),
             "parallel R-L-C on a mesh face", SolverError)
    FreeCAD.closeDocument(doc.Name)
    # a NEC-2 wire load in an analysis with an openEMS solver
    doc = FreeCAD.newDocument("lloe_wire")
    from emstudio.templates import dipole as dip
    ana2 = dip.makeDipole(doc, f0_hz=300e6)
    wire = doc.getObject("DipoleWire")
    LD.makeLumpedLoad(doc, ana2, references=[(wire, "Edge1")],
                      load_type="Series R-L-C", l_h=47e-9)
    oe = SO.makeSolverOpenEMS(doc, ana2)
    _refuses("a load on a NEC-2 wire edge, with the advice to split a "
             "two-solver analysis", lambda: W.write_deck(ana2, oe, wd),
             "split it into one analysis per solver", E)
    check("...and Run Solver's preflight refuses it too",
          "NEC-2 load" in (W.loads_preflight(ana2) or ""))
    FreeCAD.closeDocument(doc.Name)


#: The microstrip fixture: RO4350B-like (eps_r 3.66, 0.254 mm), a 0.6 mm
#: strip (the shipped notch template's line, ~50 ohm), cut by a 0.5 mm gap
#: at x = 0 with the load as a BOX across the strip's width in the gap (an
#: SMD part's footprint), 25 mm of line and an MSL port on each side.
MSL_W, MSL_H, MSL_ER, MSL_LEN, MSL_GAP = 0.6, 0.254, 3.66, 25.0, 0.5
#: 2-5 GHz: the MSL ports leave the strips floating at DC, so whatever DC
#: the pulse carries stays as a static field that never decays — measured,
#: the energy sat at -20 dB (0.5-5 GHz) and -34 dB (1-5 GHz) for 200,000
#: steps; from 2 GHz it decays to -81 dB in 18,000.
MSL_F1, MSL_F2, MSL_N = 2e9, 5e9, 31


def hj_zc(w, h, er):
    """Hammerstad & Jensen's microstrip Zc (zero thickness): the textbook
    closed form, accurate to ~0.2 % for these dimensions."""
    u = w / h
    a = 1 + math.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) / 49 \
        + math.log(1 + (u / 18.1) ** 3) / 18.7
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    eeff = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * b)
    fu = 6 + (2 * math.pi - 6) * math.exp(-(30.666 / u) ** 0.7528)
    z01 = 60 * math.log(fu / u + math.sqrt(1 + (2 / u) ** 2))
    return z01 / math.sqrt(eeff)


def msl_fixture(doc, load):
    """(analysis, solver, geo): the microstrip through-line, the load box in
    its gap. Ports, substrate and boundaries as the shipped notch template
    builds them (trace-aware mesh, PML on x, PEC ground)."""
    from emstudio.objects import analysis as A, material as M
    from emstudio.objects import ports as P, load as LD
    from emstudio.objects import solver_objs as SO
    import FreeCAD
    g, w, h = MSL_GAP / 2, MSL_W / 2, MSL_H
    sub = _box(doc, "Substrate", (-MSL_LEN, -15 * MSL_W, 0),
               (MSL_LEN, 15 * MSL_W, h))
    pb1 = _box(doc, "Port1Box", (-MSL_LEN, -w, 0), (-g, w, h))
    pb2 = _box(doc, "Port2Box", (g, -w, 0), (MSL_LEN, w, h))
    # The strip itself is made by the MSL ports; two 1 mm PEC pads at its
    # ends in the gap are the conductor faces the load must touch.
    pads = [_sheet_xy(doc, "PadL", -g - 1.0, -g, -w, w, h),
            _sheet_xy(doc, "PadR", g, g + 1.0, -w, w, h)]
    part = _sheet_xy(doc, "Part", -g, g, -w, w, h)
    if load is None:
        # THE THRU: the gap bridged by metal and no load at all — it
        # calibrates the line on either side of the load (its Zc and its
        # electrical length, as THIS grid models them).
        pads.append(part)
    ana = A.makeAnalysis(doc)
    # Auto-Fine Mesh (v1.18.0) out: see the note at this gate's frozen decks.
    ana.removeProperty("AutoFineMesh")
    ana.FrequencyStart = "{0!r} Hz".format(MSL_F1)
    ana.FrequencyStop = "{0!r} Hz".format(MSL_F2)
    ana.FrequencyPoints = MSL_N
    ana.BoundaryXmin = "PML_8"
    ana.BoundaryXmax = "PML_8"
    ana.BoundaryZmin = "PEC"
    m = M.makeMaterial(doc, ana, name="Pads", category="Metal (PEC)")
    m.References = [(p, "") for p in pads]
    m.Priority = 10
    s = M.makeMaterial(doc, ana, name="Sub", category="Dielectric")
    s.References = [(sub, "")]
    s.RelPermittivity = MSL_ER
    s.Priority = 0
    for nr, box, prop, exc in ((1, pb1, "+X", True), (2, pb2, "-X", False)):
        p = P.makeLumpedPort(doc, ana, name="Port%d" % nr)
        p.PortType = "MSL"
        p.Direction = "-Z"
        p.PropagationDirection = prop
        p.References = [(box, "")]
        p.PortNumber = nr
        p.Excited = exc
    ld = None
    if load is not None:
        kind, r, l, c = load
        ld = LD.makeLumpedLoad(doc, ana, references=[(part, "")],
                               load_type=kind, r_ohm=r, l_h=l, c_f=c,
                               axis="X")
        ld.Label = "Part"
    sol = SO.makeSolverOpenEMS(doc, ana)
    sol.ComputeFarField = False
    sol.NearFieldPlane = "None"
    sol.MicrostripMeshMode = "Auto"
    sol.EndCriteriaDB = float(os.environ.get("LLOE_MSL_ENDC", "-50"))
    sol.MaxTimesteps = 120000
    sol.NumThreads = 8
    doc.recompute()
    return ana, sol, {"start": [-g, -w, h], "stop": [g, w, h], "load": ld}


def _sheet_xy(doc, name, x0, x1, y0, y1, z):
    import FreeCAD
    import Part
    V = FreeCAD.Vector
    o = doc.addObject("Part::Feature", name)
    o.Shape = Part.Face(Part.makePolygon(
        [V(x0, y0, z), V(x1, y0, z), V(x1, y1, z), V(x0, y1, z), V(x0, y0, z)]))
    return o


def g_msl_cnat(lines, start, stop):
    """The box's own natural capacitance on the substrate's surface, by
    openEMS's quarter-cell averaging restated: each x edge at z = h has two
    quarters below (substrate) and two above (air), weighted by the z cells
    either side (the y weights are common to both and cancel)."""
    edges, lo, hi = g_own_edges(lines, start, stop, 0)
    Pz = g_deltas(lines[2])[0]
    k = lo[2]
    eeff = (Pz[k] * 1.0 + Pz[k - 1] * MSL_ER) / (Pz[k] + Pz[k - 1])
    return g_total(edges, [e[3] * eeff for e in edges]), edges, eeff


def sec_msl(ctx):
    """Anchor 5, independent of any antenna: a microstrip cut by the load.

    openEMS's microstrip ports measure V and I ON the line and run it into
    the PML, so the fixture is a series load in an infinite, matched line:
    S21 = T x S21_thru with T = 2 Zc / (ZL + 2 Zc), whatever the ports' 50
    ohm reference (it scales both waves of port 2 alike). A THRU run — the
    gap bridged by metal, no load — gives S21_thru and the line's own Zc
    as THIS grid models it: its S11 is the reference mismatch alone,
    (Zc - 50) / (Zc + 50), flat across the band (measured -0.037: Zc 46.3
    ohm, Hammerstad & Jensen 47.7). ZL is the load as written in parallel
    with the gap capacitance openEMS keeps across it ON THE SUBSTRATE
    (dielectric-aware, computed here). The residual is the gap region's
    own discontinuity — measured 0.011 (50 ohm) to 0.023 (1 pF) in
    complex S21, where a 10 % slip in a 3 nH coil moves it 0.068.
    The critic asked for a line TERMINATED in the load, S11 = (ZL - Zc) /
    (ZL + Zc) at the load plane. Port 1 sees exactly that, with the
    termination Z_T = ZL + Zc (the load in series with the matched line
    beyond it) — no vertical element through the substrate needed — so S11
    is checked too, referred to port 1 through the THRU (the fixture is
    symmetric about the load, so the round trip to the load plane IS
    S21_thru): measured 0.0064-0.0078, a 10 % L slip 0.054 (added on the
    resumed build, 2026-10-21; same runs, no new openEMS time)."""
    import FreeCAD
    import numpy as np
    say("-- 9. a microstrip cut by the load (antenna-independent)")
    doc = FreeCAD.newDocument("lloe_mslthru")
    ana, sol, geo = msl_fixture(doc, None)
    thru = run(ana, sol, "msl_thru")
    FreeCAD.closeDocument(doc.Name)
    s11t, s21t = np.asarray(thru.s11), np.asarray(thru.s_at(2, 1))
    zcs = 50.0 * (1 + s11t) / (1 - s11t)
    zc_hj = hj_zc(MSL_W, MSL_H, MSL_ER)
    zc_mid = zcs[len(zcs) // 2]
    flat = max(abs(x - s11t[0]) for x in s11t)
    check("reference self-check: the THRU is a matched line seen through "
          "the 50 ohm reference — S11 flat across the band (within 0.01) — "
          "of Zc {0:.2f} ohm, within 5 % of Hammerstad & Jensen's {1:.2f}"
          .format(abs(zc_mid), zc_hj),
          flat <= 0.01 and abs(abs(zc_mid) - zc_hj) <= 0.05 * zc_hj,
          "S11 spread %.4f" % flat)
    for tag, load in (("msl_R50", ("Series R-L-C", 50.0, 0, 0)),
                      ("msl_L3", ("Series R-L-C", 0, 3e-9, 0)),
                      ("msl_C1", ("Series R-L-C", 0, 0, 1e-12)),
                      ("msl_RL", ("Series R-L-C", MSL_RL_R, MSL_RL_L, 0))):
        sel = os.environ.get("LLOE_CASES")
        if sel and tag not in sel.split(","):
            continue
        doc = FreeCAD.newDocument("lloe_" + tag)
        ana, sol, geo = msl_fixture(doc, load)
        try:
            res = run(ana, sol, tag, full=False)
            err = None
        except Exception as exc:                               # noqa: BLE001
            res, err = None, exc
        FreeCAD.closeDocument(doc.Name)
        if res is None:
            check("{0}: the run completes".format(tag), False, str(err)[:200])
            continue
        ctx[tag] = res
        pv = preview(res.gate_dir)
        lines = pv["lines"]
        box = pv["elements"].get("load_1", {}).get("box")
        b_lo = [min(box[0][i], box[1][i]) for i in range(3)] if box else None
        b_hi = [max(box[0][i], box[1][i]) for i in range(3)] if box else None
        inner = [v for v in lines[1] if geo["start"][1] - 1e-6 <= v
                 <= geo["stop"][1] + 1e-6]
        check("{0}: the box's sides sit on the outermost grid lines INSIDE "
              "the drawn box (the conductor's lines), not on new lines at its "
              "edges".format(tag), box is not None and inner
              and abs(b_lo[1] - min(inner)) < 1e-5
              and abs(b_hi[1] - max(inner)) < 1e-5
              and all(abs(v - geo["stop"][1]) > 1e-6 for v in lines[1]),
              "box y %s, inner lines %s" % (
                  (b_lo[1], b_hi[1]) if box else None,
                  (min(inner), max(inner)) if inner else None))
        cnat, edges, eeff = g_msl_cnat(lines, b_lo or geo["start"],
                                       b_hi or geo["stop"])
        kind, r, l, c = load
        form = g_form(kind, r, l, c)
        R_, L_, C_ = r or None, l or None, c or None
        if form == "parallel" and l and not c:
            C_ = cnat
        if form == "parallel":
            kept = C_ if C_ else cnat
        else:
            w = 2 * math.pi * F_MSL_MAX
            npar = len(edges)
            zmin = math.hypot((R_ or 0) * npar, w * (L_ or 0) * npar)
            per = []
            for e in edges:
                cn = e[3] * eeff
                if 1 / (w * cn) < 20 * zmin:
                    cn = 1 / (w * zmin * 20)
                per.append(cn)
            kept = g_total(edges, per)
        s21 = np.asarray(res.s_at(2, 1))

        def pred(zl_fun):
            # (a NaN anywhere is inf: see _wmax)
            worst, at = 0.0, None
            for k, f in enumerate(res.freq):
                zl = zl_fun(f)
                p = 2 * zcs[k] / (zl + 2 * zcs[k]) * s21t[k]
                d = abs(s21[k] - p)
                if not math.isfinite(d):
                    return float("inf"), f
                if d > worst:
                    worst, at = d, f
            return worst, at

        if tag == "msl_L3":
            # The C openEMS was handed for this lone inductor (written
            # parallel) is the gap's NATURAL capacitance ON THE SUBSTRATE —
            # this file's own quarter-cell average — not its vacuum value
            # (review, 2026-10-21: the dielectric-aware C was never checked
            # on a dielectric; a guard using the vacuum value passed).
            el = pv["elements"].get("load_1", {})
            c_given = float(el.get("C") or 0.0)
            check("msl_L3: openEMS gets C = the gap's natural capacitance on "
                  "the substrate ({0:.4g} fF, eps_eff {1:.3g}), not its "
                  "vacuum value".format(cnat * 1e15, eeff),
                  abs(c_given - cnat) <= 1e-6 * cnat,
                  "%.6g fF" % (c_given * 1e15))
        zl_now = (lambda f: g_zl(form, R_, L_, C_ if form == "series"
                                 else None, kept, f))
        # The same gap with NO element: only its natural capacitance.
        zl_open = (lambda f: 1.0 / (1j * 2 * math.pi * f * cnat))
        if tag == "msl_RL":
            # ⚠ NOT checked in S21 (review, 2026-10-21): |S21| of a 3 kohm
            # + 30 nH cut is itself under 0.03 across the band, so the
            # closed form within 0.03 could not tell the typed part from an
            # OPEN gap (element removed: 0.0277, a pass) — a check that
            # cannot fail. The case is here for the dielectric re-run and
            # for its read-out, which flags it below.
            w_open, _a = pred(zl_open)
            say("  msl_RL: S21 not checked — |S21| itself is under {0:g}, "
                "so the closed form cannot tell the part from an open gap "
                "(element removed: {1:.4f})".format(MSL_TOL, w_open))
        else:
            worst, at = pred(zl_now)
            ctx[tag + "_msl"] = worst
            check("{0}: S21 of the cut line = 2 Zc / (ZL + 2 Zc) x S21_thru, "
                  "within {1:g}, {2:.0f}-{3:.0f} GHz (gap "
                  "{4:.3g} fF at eps_eff {5:.3g})".format(
                      tag, MSL_TOL, MSL_F1 / 1e9, MSL_F2 / 1e9, cnat * 1e15,
                      eeff),
                  worst <= MSL_TOL,
                  "worst |dS21| %.4f at %.3g GHz" % (worst, (at or 0) / 1e9))
            w_open, _a = pred(zl_open)
            check("reference self-check {0}: the S21 check can fail here — "
                  "the same gap with the element REMOVED is off by more than "
                  "its tolerance".format(tag), w_open > MSL_TOL,
                  "%.4f" % w_open)
        s11 = np.asarray(res.s11)

        def pred11(zl_fun):
            # The line TERMINATED in the load: what port 1 sees at the load
            # plane is ZL in series with the matched line beyond it, Z_T =
            # ZL + Zc, so Gamma = (Z_T - Zc) / (Z_T + Zc). Referred to port
            # 1's plane by the round trip exp(-2 gamma d1); the fixture is
            # symmetric about the load (ports at +-MSL_LEN, measurement
            # planes the same distance in), so that round trip IS the THRU's
            # one-way S21 (port 2 sees a matched line: S21_thru =
            # exp(-gamma (d1 + d2)) whatever the 50 ohm reference). Then
            # Zin = Zc (1 + G1) / (1 - G1) through the ports' 50 ohm.
            worst_, at_ = 0.0, None
            for k, f in enumerate(res.freq):
                z_t = zl_fun(f) + zcs[k]
                g1 = (z_t - zcs[k]) / (z_t + zcs[k]) * s21t[k]
                zin = zcs[k] * (1 + g1) / (1 - g1)
                d = abs(s11[k] - (zin - 50.0) / (zin + 50.0))
                if not math.isfinite(d):
                    return float("inf"), f
                if d > worst_:
                    worst_, at_ = d, f
            return worst_, at_

        if tag != "msl_RL":
            # Not msl_RL: its element spreads over three cells and is NOT
            # lumped any more (its own read-out says so below) — a closed
            # form for a lumped load says nothing about it.
            # ⚠ This is the SAME series fixture seen from port 1, not a new
            # anchor: for a series load in a matched line, the reflection at
            # the load plane is ZL / (ZL + 2 Zc) = 1 - T — the S21 relation
            # read at the other port (review, 2026-10-21). The critic's line
            # ended in a load to ground is the SHUNT fixture (msl_shunt).
            w11, at11 = pred11(zl_now)
            ctx[tag + "_msl_s11"] = w11
            check("{0}: the same series fixture seen from port 1 — Gamma = "
                  "(Z_T - Zc) / (Z_T + Zc) at the load plane, Z_T = ZL + Zc "
                  "(= 1 - T), referred to port 1 by the THRU — within {1:g}"
                  .format(tag, MSL_S11_TOL), w11 <= MSL_S11_TOL,
                  "worst |dS11| %.4f at %.3g GHz" % (w11, (at11 or 0) / 1e9))
        if tag == "msl_L3":
            w10s, _a = pred11(lambda f: g_zl("parallel", None, 3.3e-9, None,
                                             kept, f))
            check("reference self-check: a 10 % L slip fails the port-1 "
                  "reflection check (by more than its tolerance)",
                  w10s > MSL_S11_TOL, "%.4f" % w10s)
        if tag == "msl_RL":
            # The substrate under the fixture's smallest cells makes
            # openEMS's step larger than the deck's air copy (measured
            # 1.06x here; 2.10x when they lie wholly inside): the guard's
            # first factor is then too generous, the runner must stop the
            # run before its first timestep and set it up again with
            # openEMS's measured step.
            log = res.gate_log
            guards = [ln for ln in log
                      if str(ln).startswith("EMStudio: LOAD GUARD")]
            reran = [ln for ln in log if "re-running with openEMS's own "
                     "time step" in str(ln)]
            t1 = float(re.search(r" t=([0-9.eE+-]+)", guards[0]).group(1)) \
                if guards else None
            info = json.load(open(os.path.join(res.gate_dir,
                                               "loads_info.json")))
            check("a dielectric under the smallest cells: the deck's air "
                  "copy of the step was too small, so the runner stopped the "
                  "run before its first timestep and set it up again with "
                  "openEMS's measured step",
                  len(guards) == 2 and len(reran) == 1
                  and "src=replica" in guards[0]
                  and "src=measured" in guards[1],
                  "%d guard lines, %d re-runs" % (len(guards), len(reran)))
            check("...the second set-up has the smaller factor (t %.3g -> "
                  "%.3g), runs finite, and the notes say why" % (
                      t1 or 0, info["t"]),
                  t1 is not None and info["t"] < t1 < 1.0
                  and info["dt_source"] == "measured"
                  and all(math.isfinite(abs(x)) for x in s21)
                  and any("itself reported" in n
                          for n in res.meta.get("notes", [])))
        if tag == "msl_L3":
            w10, _a = pred(lambda f: g_zl("parallel", None, 3.3e-9, None,
                                          kept, f))
            check("reference self-check: a 10 % L slip fails the microstrip "
                  "anchor (by more than its tolerance)", w10 > MSL_TOL,
                  "%.4f" % w10)
        # ⚠ A missing read-out is a FAIL, never a skipped check (review,
        # 2026-10-21: these two were skipped without a word when load_power
        # was None — a mutant that dropped the box loads' probe files left
        # the section green).
        check("{0}: the run carries a per-load read-out (result.load_power)"
              .format(tag), getattr(res, "load_power", None) is not None)
        if res.load_power and tag != "msl_RL":
            c3 = res.load_power["check"]
            check("{0}: the element measures as written on a substrate (read-"
                  "out check at every frequency, worst {1:.2e})".format(
                      tag, c3["worst"]), all(c3["ok_per_freq"]), c3["reason"])
            check("{0}: ...and the budget's remainder names the other port's "
                  "termination (two ports)".format(tag),
                  "other ports" in res.load_power["budget"]["remainder_label"])
        elif res.load_power:
            # ⚠ MEASURED, and the read-out's reason to exist: a 3 kohm part
            # spread over THREE grid cells along the gap has interior nodes
            # that couple to the ground plane 0.254 mm below, so openEMS's
            # element no longer behaves as the 3 kohm + 30 nH typed (its V/I
            # read 9-27 % off across the build's runs, the same at twice the
            # stability margin — not the guard). The read-out must say so
            # with NaN, never a number.
            c3 = res.load_power["check"]
            lp = res.load_power["loads"][0]
            bad = [k for k, ok in enumerate(c3["ok_per_freq"]) if not ok]
            check("msl_RL: a high-impedance part spread over 3 cells no longer "
                  "measures as typed, and the read-out says so — NaN at those "
                  "frequencies and a WARNING, never a number",
                  bad and all(math.isnan(lp["p_w"][k]) for k in bad)
                  and any("read-out failed its own check" in w_
                          for w_ in res.meta.get("warnings", [])),
                  "%d of %d NaN; worst %.3f" % (len(bad), len(lp["p_w"]),
                                                c3["worst"]))
    _note_words(ctx, ("msl_R50", "msl_L3", "msl_C1", "msl_RL"), "msl")


# ---------------------------------------------------------------------------
# placement: where a load is, on models other than collinear strips
# ---------------------------------------------------------------------------
def _write_and_plan(name, ana, sol, plan=True):
    """(error or None, deck notes [(kind, text)], loads_info or None, deck
    specs) of one document through the product's writer and, when ``plan``,
    the deck's own --preview (which runs the load block on the final grid:
    loads_info.json)."""
    import ast
    from emstudio.solvers.openems import writer as W
    wd = os.path.join(_CTX["wd"], "place_" + name)
    os.makedirs(wd, exist_ok=True)
    try:
        deck, _z0, _nr = W.write_deck(ana, sol, wd)
    except Exception as exc:                                   # noqa: BLE001
        return exc, [], None, []
    notes = W.deck_model_notes(deck)
    m = re.search(r"^_LD_SPECS = (.*)$", open(deck).read(), re.M)
    specs = ast.literal_eval(m.group(1)) if m else []
    info = None
    if plan:
        try:
            preview(wd)
            info = json.load(open(os.path.join(wd, "loads_info.json")))
        except Exception as exc:                               # noqa: BLE001
            return exc, notes, None, specs
    return None, notes, info, specs


def sec_placement(ctx):
    """Loads on the models the collinear-strip fixtures never reach (review,
    2026-10-21): a load from a conductor to GROUND (the shipped PIFA and
    patch templates), a loop drawn as ONE object, a microstrip whose strips
    the MSL ports make, a box picked by one of its faces, a rectangle
    beside the conductor, a conductor cut only part-way across. Each was
    wrong before the review round — refused when right, written when wrong,
    or reported with the whole patch's capacitance across a shunt resistor
    — and each is pinned here through the writer and the deck's own plan
    (no FDTD run)."""
    import FreeCAD
    import Part
    from emstudio.objects import analysis as A, material as M
    from emstudio.objects import ports as P, load as LD, query
    from emstudio.objects import solver_objs as SO
    from emstudio.solvers.openems import writer as W
    say("-- 10. placement (writer and deck plan, no FDTD run)")
    E = W.OpenEMSModelError
    V = FreeCAD.Vector

    def plate_ok(name, err, info, notes):
        rec = (info or {}).get("loads", [{}])[0]
        check("{0}: a load from a conductor to GROUND is written, and its "
              "gap is its own grid edge — not the plate's overlap (no "
              "'draw a BOX' advice, nothing 'in all')".format(name),
              err is None and info is not None
              and rec.get("gap_lines") == 1
              and abs(rec.get("shunt_total_f", -1) - rec.get("shunt_own_f", 1))
              <= 1e-18
              and not any("draw a BOX" in n or "in all:" in n
                          for n in info.get("notes", [])),
              (str(err)[:160] if err else "gap_lines %s, own %.4g fF, total "
               "%.4g fF" % (rec.get("gap_lines"), rec.get("shunt_own_f", 0)
                            * 1e15, rec.get("shunt_total_f", 0) * 1e15)))

    # (1) the shipped PIFA: a 0.5 pF tuning capacitor from ground to the
    # plate's OPEN edge. Was REFUSED: "'Shorting plate' lies along the line
    # between its ends" (the plate's whole footprint was taken as the gap).
    from emstudio.templates import pifa as T_pifa
    doc = FreeCAD.newDocument("lloe_pl_pifa")
    T_pifa.makePIFA(doc)
    ana = query.find_analyses(doc)[0]
    bb = doc.getObject("TopPlate").Shape.BoundBox
    x, y = 0.5 * (bb.XMin + bb.XMax), bb.YMax - 1.0
    ln = doc.addObject("Part::Feature", "CapLine")
    ln.Shape = Part.makeLine(V(x, y, 0.0), V(x, y, bb.ZMax))
    LD.makeLumpedLoad(doc, ana, references=[(ln, "Edge1")],
                      load_type="Parallel R-L-C", c_f=0.5e-12).Label = "TuneCap"
    doc.recompute()
    err, notes, info, _sp = _write_and_plan("pifa", ana,
                                            query.get_solvers(ana)[0])
    FreeCAD.closeDocument(doc.Name)
    plate_ok("PIFA template, plate edge to ground", err, info, notes)

    # (2) the shipped patch: 100 ohm from ground to the radiating edge. Was
    # written with "26.3 pF across the load in all" (the whole patch) and
    # the advice to draw a box.
    from emstudio.templates import patch as T_patch
    doc = FreeCAD.newDocument("lloe_pl_patch")
    ana = T_patch.makePatch(doc)
    ln = doc.addObject("Part::Feature", "ShuntR")
    ln.Shape = Part.makeLine(V(15.0, 0, 0), V(15.0, 0, 1.524))
    LD.makeLumpedLoad(doc, ana, references=[(ln, "Edge1")],
                      load_type="Parallel R-L-C", r_ohm=100.0).Label = "EdgeR"
    doc.recompute()
    err, notes, info, _sp = _write_and_plan("patch", ana,
                                            query.get_solvers(ana)[0])
    FreeCAD.closeDocument(doc.Name)
    plate_ok("patch template, patch edge to ground", err, info, notes)

    # (2b) the same on SOLID plates (a 35 um copper patch, a 0.5 mm ground
    # plate): their faces under the load are large and the plates thin —
    # the structure itself, not one side of a lumped gap
    # (_LOAD_GAP_MAX_LAMBDA), so the gap is again the line's own edge.
    doc = FreeCAD.newDocument("lloe_pl_solid")
    gnd_b = _box(doc, "GroundPlate", (-30, -30, -0.5), (30, 30, 0.0))
    pat_b = _box(doc, "PatchPlate", (-16, -20, 1.524), (16, 20, 1.559))
    pfeed = _line(doc, "PFeed", (-5.0, 0, 0.0), (-5.0, 0, 1.524))
    shunt = _line(doc, "PShunt", (15.0, 0, 0.0), (15.0, 0, 1.524))
    ana = A.makeAnalysis(doc)
    # Auto-Fine Mesh (v1.18.0) out: see the note at this gate's frozen decks.
    ana.removeProperty("AutoFineMesh")
    ana.FrequencyStart = "2 GHz"
    ana.FrequencyStop = "3 GHz"
    ana.FrequencyPoints = 21
    m = M.makeMaterial(doc, ana)
    m.References = [(gnd_b, ""), (pat_b, "")]
    pp = P.makeLumpedPort(doc, ana)
    pp.References = [(pfeed, "Edge1")]
    sol = SO.makeSolverOpenEMS(doc, ana)
    sol.ComputeFarField = False
    sol.NearFieldPlane = "None"
    LD.makeLumpedLoad(doc, ana, references=[(shunt, "Edge1")],
                      load_type="Parallel R-L-C", r_ohm=100.0).Label = "PR"
    doc.recompute()
    err, notes, info, _sp = _write_and_plan("solid_plates", ana, sol)
    FreeCAD.closeDocument(doc.Name)
    plate_ok("SOLID patch and ground plates, edge to ground", err, info, notes)

    # (3) a square loop drawn as ONE sheet object (2 mm wide, 100 mm side),
    # a feed gap at the bottom and a capacitor gap at the top. Was REFUSED:
    # "'Loop' lies along the line between its ends".
    def face_xz(x0, x1, z0, z1):
        return Part.Face(Part.makePolygon([V(x0, 0, z0), V(x1, 0, z0),
                                           V(x1, 0, z1), V(x0, 0, z1),
                                           V(x0, 0, z0)]))
    doc = FreeCAD.newDocument("lloe_pl_loop")
    a_, t_ = 50.0, 2.0
    ring = face_xz(-a_, a_, -a_, a_).cut(face_xz(-a_ + t_, a_ - t_,
                                                 -a_ + t_, a_ - t_))
    ring = ring.cut(Part.makeBox(2.0, 2.0, 4.0, V(-1, -1, a_ - 3)))
    ring = ring.cut(Part.makeBox(1.0, 2.0, 4.0, V(-0.5, -1, -a_ - 1)))
    lp = doc.addObject("Part::Feature", "Loop")
    lp.Shape = ring
    feed = doc.addObject("Part::Feature", "LoopFeed")
    feed.Shape = Part.makeLine(V(-0.5, 0, -a_ + t_ / 2), V(0.5, 0, -a_ + t_ / 2))
    gap = doc.addObject("Part::Feature", "CapGap")
    gap.Shape = Part.makeLine(V(-1.0, 0, a_ - t_ / 2), V(1.0, 0, a_ - t_ / 2))
    ana = A.makeAnalysis(doc)
    # Auto-Fine Mesh (v1.18.0) out: see the note at this gate's frozen decks.
    ana.removeProperty("AutoFineMesh")
    ana.FrequencyStart = "200 MHz"
    ana.FrequencyStop = "400 MHz"
    ana.FrequencyPoints = 21
    m = M.makeMaterial(doc, ana)
    m.References = [(lp, "")]
    pp = P.makeLumpedPort(doc, ana)
    pp.References = [(feed, "Edge1")]
    pp.Direction = "+X"
    sol = SO.makeSolverOpenEMS(doc, ana)
    sol.ComputeFarField = False
    sol.NearFieldPlane = "None"
    LD.makeLumpedLoad(doc, ana, references=[(gap, "Edge1")],
                      load_type="Parallel R-L-C", c_f=10e-12).Label = "TuneC"
    doc.recompute()
    err, notes, info, _sp = _write_and_plan("loop", ana, sol)
    FreeCAD.closeDocument(doc.Name)
    rec = (info or {}).get("loads", [{}])[0]
    check("a loop drawn as ONE object: the capacitor across its top gap is "
          "written, its gap is the bar's cross-section there (more than one "
          "line across) and nothing else of the loop",
          err is None and info is not None and rec.get("gap_lines", 0) >= 2
          and rec.get("shunt_total_f", 0) > rec.get("shunt_own_f", 1)
          and rec.get("shunt_total_f", 1e9) < 2 * rec.get("shunt_own_f", 0),
          (str(err)[:160] if err else "gap_lines %s, own %.4g fF, total "
           "%.4g fF" % (rec.get("gap_lines"), rec.get("shunt_own_f", 0)
                        * 1e15, rec.get("shunt_total_f", 0) * 1e15)))

    # (4) a microstrip whose strips are made by its MSL ports only (the
    # shipped msl_filter template's way): the ports' strips are metal to
    # every load check. Was: a load ON a strip written with a false "touches
    # no metal" warning and shorted (|S21| 0.997 for 1 kohm), a load between
    # two strips given the same false warning.
    def msl_ports_doc(name, a, b):
        doc_ = FreeCAD.newDocument(name)
        g, w = MSL_GAP / 2, MSL_W / 2
        sub = _box(doc_, "Substrate", (-MSL_LEN, -15 * MSL_W, 0),
                   (MSL_LEN, 15 * MSL_W, MSL_H))
        pb1 = _box(doc_, "Port1Box", (-MSL_LEN, -w, 0), (-g, w, MSL_H))
        pb2 = _box(doc_, "Port2Box", (g, -w, 0), (MSL_LEN, w, MSL_H))
        ana_ = A.makeAnalysis(doc_)
        # Auto-Fine Mesh (v1.18.0) out: see the note at this gate's frozen decks.
        ana_.removeProperty("AutoFineMesh")
        ana_.FrequencyStart = "{0!r} Hz".format(MSL_F1)
        ana_.FrequencyStop = "{0!r} Hz".format(MSL_F2)
        ana_.FrequencyPoints = MSL_N
        ana_.BoundaryXmin = "PML_8"
        ana_.BoundaryXmax = "PML_8"
        ana_.BoundaryZmin = "PEC"
        s_ = M.makeMaterial(doc_, ana_, name="Sub", category="Dielectric")
        s_.References = [(sub, "")]
        s_.RelPermittivity = MSL_ER
        for nr, box_, prop, exc in ((1, pb1, "+X", True),
                                    (2, pb2, "-X", False)):
            p_ = P.makeLumpedPort(doc_, ana_, name="Port%d" % nr)
            p_.PortType = "MSL"
            p_.Direction = "-Z"
            p_.PropagationDirection = prop
            p_.References = [(box_, "")]
            p_.PortNumber = nr
            p_.Excited = exc
        ln_ = doc_.addObject("Part::Feature", "LoadLine")
        ln_.Shape = Part.makeLine(V(*a), V(*b))
        LD.makeLumpedLoad(doc_, ana_, references=[(ln_, "")],
                          load_type="Series R-L-C", r_ohm=50.0)
        sol_ = SO.makeSolverOpenEMS(doc_, ana_)
        sol_.ComputeFarField = False
        sol_.NearFieldPlane = "None"
        doc_.recompute()
        return doc_, ana_, sol_
    g = MSL_GAP / 2
    doc, ana, sol = msl_ports_doc("lloe_pl_mslb", (-g, 0, MSL_H), (g, 0, MSL_H))
    err, notes, _i, specs = _write_and_plan("msl_between", ana, sol, plan=False)
    FreeCAD.closeDocument(doc.Name)
    check("microstrip made by its MSL ports: a load between the two port "
          "strips is written with NO 'touches no metal' warning (the "
          "ports' strips are metal to it)", err is None and not any(
              "touches no metal" in t for _k, t in notes),
          str(err)[:140] if err else repr([t[:80] for _k, t in notes
                                           if "WARNING" in t]))
    check("...and a load picked as a WHOLE line object is named "
          "'<Label>:Edge1' in the read-out contract", err is None and specs
          and specs[0].get("edge") == "LoadLine:Edge1",
          repr(specs[0].get("edge") if specs else None))
    doc, ana, sol = msl_ports_doc("lloe_pl_msls", (-10.0, 0, MSL_H),
                                  (-9.0, 0, MSL_H))
    err, _n, _i, _sp = _write_and_plan("msl_onstrip", ana, sol, plan=False)
    FreeCAD.closeDocument(doc.Name)
    check("refuses: a load ON an MSL port's strip (inside the port's box: "
          "the strip openEMS makes there would short it)",
          isinstance(err, E) and "inside MSL port 1's box" in str(err),
          (type(err).__name__ + ": " + str(err)[:120]) if err else
          "written")

    # (5)-(7) on the strip dipole, an UNCUT strip at the load
    def uncut_doc(name):
        doc_ = FreeCAD.newDocument(name)
        ana_, sol_, geo_ = dipole(doc_, gap="open", uncut=True)
        return doc_, ana_, sol_, geo_
    doc, ana, sol, geo = uncut_doc("lloe_pl_face")
    bx = doc.addObject("Part::Box", "LoadBox")
    bx.Length, bx.Width, bx.Height = 2.0, 1.0, 1.0
    bx.Placement.Base = V(-1.0, -0.5, Z_LOAD - 0.5)
    doc.recompute()
    ld = LD.makeLumpedLoad(doc, ana, references=[(bx, "Face3")],
                           load_type="Series R-L-C", r_ohm=50.0, axis="Z")
    doc.recompute()
    err, _n, _i, _sp = _write_and_plan("face3", ana, sol, plan=False)
    check("refuses: a load on ONE FACE of a solid box (what a 3-D click "
          "picks) — measured before the review round: the element sat in "
          "air beside the strip, share 0.000 against 0.348",
          isinstance(err, E) and "ONE FACE of the solid" in str(err),
          (type(err).__name__ + ": " + str(err)[:120]) if err else "written")
    ld.References = [(bx, "")]
    doc.recompute()
    err, _n, _i, specs = _write_and_plan("boxwhole", ana, sol, plan=False)
    check("...and the same box referenced WHOLE is written, as the box",
          err is None and specs and specs[0]["kind"] == "box"
          and abs(specs[0]["start"][1] + 0.5) < 1e-9
          and abs(specs[0]["stop"][1] - 0.5) < 1e-9,
          str(err)[:120] if err else repr(specs[0]["start"]))
    beside = doc.addObject("Part::Feature", "Beside")
    beside.Shape = Part.Face(Part.makePolygon([
        V(-1, -0.5, Z_LOAD - 0.5), V(1, -0.5, Z_LOAD - 0.5),
        V(1, -0.5, Z_LOAD + 0.5), V(-1, -0.5, Z_LOAD + 0.5),
        V(-1, -0.5, Z_LOAD - 0.5)]))
    ld.References = [(beside, "")]
    doc.recompute()
    err, _n, _i, _sp = _write_and_plan("beside", ana, sol, plan=False)
    FreeCAD.closeDocument(doc.Name)
    check("refuses: a load rectangle 0.5 mm BESIDE the strip (within the "
          "ends' contact tolerance of a 10 mm cell, but touching nothing)",
          isinstance(err, E) and "touches no conductor" in str(err),
          (type(err).__name__ + ": " + str(err)[:120]) if err else "written")
    # (7) a strip cut only PART-way across: a 10 mm strip, the gap cut from
    # x = -5 to +1, the metal left at x 1..5 bridging it 1 mm beside a load
    # line at x = 0.
    doc = FreeCAD.newDocument("lloe_pl_notch")
    lo_z, hi_z = Z_LOAD - 0.5, Z_LOAD + 0.5
    full = face_xz(-5, 5, FEED_GAP / 2, HALF)
    notch = face_xz(-5, 1, lo_z, hi_z)
    arm = doc.addObject("Part::Feature", "NotchedArm")
    arm.Shape = full.cut(notch)
    low = _sheet(doc, "ArmLow", -5, 5, -HALF, -FEED_GAP / 2)
    feed = _line(doc, "Feed", (0, 0, -FEED_GAP / 2), (0, 0, FEED_GAP / 2))
    gl = _line(doc, "Gap", (0, 0, lo_z), (0, 0, hi_z))
    ana, sol = _analysis(doc)
    m = M.makeMaterial(doc, ana)
    m.References = [(arm, ""), (low, "")]
    pp = P.makeLumpedPort(doc, ana)
    pp.References = [(feed, "Edge1")]
    LD.makeLumpedLoad(doc, ana, references=[(gl, "Edge1")],
                      load_type="Series R-L-C", r_ohm=50.0)
    doc.recompute()
    err, _n, _i, _sp = _write_and_plan("notch", ana, sol, plan=False)
    FreeCAD.closeDocument(doc.Name)
    check("refuses: a line across a conductor cut only PART-way across (the "
          "metal left 1 mm beside it, within half the local cell, bridges "
          "the gap)", isinstance(err, E) and "is bypassed" in str(err),
          (type(err).__name__ + ": " + str(err)[:120]) if err else "written")


#: The shunt fixture: the THRU line (gap bridged) over a drawn ground plane,
#: with a load from the ground to the strip THROUGH the substrate — a load
#: to ground, inside a dielectric volume, in a matched line. The critic's
#: "line terminated in the load", built as its shunt form: the reflection at
#: the load plane is Gamma = -Zc dY / (2 + Zc dY), the line beyond it
#: matched, and S21 = 2 / (2 + Zc dY) x S21_thru. dY is the load as
#: written, relative to the THRU: the THRU already holds the grid edges'
#: own capacitance there (the line's), so a parallel R adds 1/R and a lone
#: L (its natural C passed back) adds 1/(j w L) — nothing else.
#: Tolerances (|dS21|, |dS11|, read-out share), MEASURED on the review
#: round's dev run (build-logs/.../review_fixup, shunt_residual_dev3.log):
#: the closed form leaves a residual of 0.019 / 0.012 for the 50 ohm and
#: 0.036 / 0.024 for the 3 nH — the element's own path through the
#: substrate adds inductance (a series 0.10-0.16 nH fits most of it,
#: informative only). For the resistor the bounds sit between that and a
#: 10 % slip (0.032 / 0.026 high, 0.036 / 0.031 low; share ~0.02); for the
#: coil they BOUND the model only — a 10 % slip DOWN fails (0.078), one UP
#: does not (0.026: the path's own inductance adds to the coil's), and the
#: check says so. The element removed misses by 0.33 / 0.50.
MSL_SHUNT_TOL = {"msl_sh_R50": (0.025, 0.02, 0.015),
                 "msl_sh_L3": (0.05, 0.04, 0.015)}


def msl_shunt_fixture(doc, load, at=(0.0, 0.0)):
    """The THRU microstrip over a drawn ground sheet, plus (``load``) a line
    from the ground (z = 0) to the strip (z = h) at (x, y) = ``at``."""
    import FreeCAD
    from emstudio.objects import load as LD, query
    ana, sol, geo = msl_fixture(doc, None)
    # The ground is DRAWN here, one substrate thickness above the domain's
    # PEC bottom (the region below it filled with the same dielectric): a
    # load must not start on the domain's outermost grid line (the product
    # refuses that), and the series fixture's ground IS that boundary, at
    # z = 0. ⚠ Tried first: an absorbing (MUR) bottom — the writer gives
    # this model no margin below z = 0, so MUR sat ON the ground sheet and
    # the THRU went to an infinite energy at timestep 26,999 (the runner's
    # NaN abort stopped it, saying no load was in the model; measured in the
    # review round's dev run).
    gnd = _sheet_xy(doc, "Ground", -MSL_LEN, MSL_LEN, -15 * MSL_W,
                    15 * MSL_W, 0.0)
    below = _box(doc, "SubBelow", (-MSL_LEN, -15 * MSL_W, -MSL_H),
                 (MSL_LEN, 15 * MSL_W, 0.0))
    mat = [m for m in query.get_materials(ana) if m.Label == "Pads"][0]
    mat.References = list(mat.References) + [(gnd, "")]
    smat = [m for m in query.get_materials(ana) if m.Label == "Sub"][0]
    smat.References = list(smat.References) + [(below, "")]
    ld = None
    if load is not None:
        ln = _line(doc, "Shunt", (at[0], at[1], 0.0), (at[0], at[1], MSL_H))
        kind, r, l, c = load
        ld = LD.makeLumpedLoad(doc, ana, references=[(ln, "Edge1")],
                               load_type=kind, r_ohm=r, l_h=l, c_f=c)
        ld.Label = "Shunt"
    doc.recompute()
    return ana, sol, {"load": ld}


def sec_msl_shunt(ctx):
    """A load to GROUND through the substrate, in a matched microstrip — a
    closed form independent of any antenna, for the shunt loads the review
    round found unexercised (review, 2026-10-21), and the first load inside
    a dielectric volume."""
    import FreeCAD
    import numpy as np
    say("-- 11. a load to ground through the substrate (microstrip shunt)")
    doc = FreeCAD.newDocument("lloe_shthru")
    ana, sol, _g = msl_shunt_fixture(doc, None)
    try:
        thru, err = run(ana, sol, "msl_thru_g"), None
    except Exception as exc:                                   # noqa: BLE001
        thru, err = None, exc
    FreeCAD.closeDocument(doc.Name)
    if thru is None:
        # A failed calibration run is a FAILED check naming it, never a
        # crash that ends the gate.
        check("msl_thru_g (the shunt fixture's THRU): the run completes",
              False, str(err)[:200].replace("\n", " | "))
        return
    tpv = preview(thru.gate_dir)
    tl = tpv["lines"]
    # On the THRU's own grid lines nearest the strip's centre: the load
    # line then adds no line, and the two runs share one grid.
    x0 = min(tl[0], key=lambda v: abs(v))
    y0 = min(tl[1], key=lambda v: abs(v))
    s11t, s21t = np.asarray(thru.s11), np.asarray(thru.s_at(2, 1))
    zcs = 50.0 * (1 + s11t) / (1 - s11t)
    for tag, load in (("msl_sh_R50", ("Series R-L-C", 50.0, 0, 0)),
                      ("msl_sh_L3", ("Series R-L-C", 0, 3e-9, 0))):
        sel = os.environ.get("LLOE_CASES")
        if sel and tag not in sel.split(","):
            continue
        doc = FreeCAD.newDocument("lloe_" + tag)
        ana, sol, _g = msl_shunt_fixture(doc, load, at=(x0, y0))
        try:
            res, err = run(ana, sol, tag), None
        except Exception as exc:                               # noqa: BLE001
            res, err = None, exc
        FreeCAD.closeDocument(doc.Name)
        if res is None:
            check("{0}: the run completes".format(tag), False, str(err)[:200])
            continue
        ctx[tag] = res
        pv = preview(res.gate_dir)
        # (to 1e-6 mm: the deck writes a line's position to 9 digits)
        same = all(len(a_) == len(b_) and all(abs(u - v) <= 1e-6
                                              for u, v in zip(a_, b_))
                   for a_, b_ in zip(pv["lines"], tl))
        check("{0}: the shunt line sits on the THRU's own grid lines (x {1:.4g}, "
              "y {2:.4g} mm) — the two runs share one grid".format(
                  tag, x0, y0), same,
              "x %d/%d y %d/%d z %d/%d" % tuple(
                  v for a_, b_ in zip(pv["lines"], tl) for v in (len(a_),
                                                                 len(b_))))
        tol21, tol11, tol_sh = MSL_SHUNT_TOL[tag]
        kind, r, l, c = load
        R_, L_ = r or None, l or None

        def dy(f, R_=R_, L_=L_):
            w = 2 * math.pi * f
            return (1.0 / R_ if R_ else 0.0) + (1.0 / (1j * w * L_) if L_
                                                 else 0.0)
        s21 = np.asarray(res.s_at(2, 1))
        s11 = np.asarray(res.s11)

        def worst21(dy_fun):
            return _wmax(abs(s21[k] - 2.0 / (2.0 + zcs[k] * dy_fun(f))
                             * s21t[k]) for k, f in enumerate(res.freq))

        def worst11(dy_fun):
            out = []
            for k, f in enumerate(res.freq):
                gm = -zcs[k] * dy_fun(f) / (2.0 + zcs[k] * dy_fun(f))
                g1 = gm * s21t[k]
                zin = zcs[k] * (1 + g1) / (1 - g1)
                out.append(abs(s11[k] - (zin - 50.0) / (zin + 50.0)))
            return _wmax(out)
        w21, w11 = worst21(dy), worst11(dy)
        ctx[tag + "_s21"], ctx[tag + "_s11"] = w21, w11
        check("{0}: S21 = 2 / (2 + Zc dY) x S21_thru for the load to ground, "
              "within {1:g}".format(tag, tol21), w21 <= tol21,
              "worst |dS21| %.4f" % w21)
        check("{0}: ...and the line seen from port 1 ends in Z_T = ZL || Zc: "
              "Gamma = -Zc dY / (2 + Zc dY) at the load plane, referred to "
              "port 1 by the THRU, within {1:g}".format(tag, tol11),
              w11 <= tol11, "worst |dS11| %.4f" % w11)
        w_gone = worst21(lambda f: 0.0)
        check("reference self-check {0}: the load REMOVED (dY = 0) fails the "
              "shunt S21 check".format(tag), w_gone > tol21, "%.4f" % w_gone)
        if tag == "msl_sh_L3":
            w_slip = worst21(lambda f: dy(f, None, 2.7e-9))
            check("reference self-check msl_sh_L3: a 10 % L slip DOWN fails "
                  "the shunt S21 check (one UP is not resolved: the path's "
                  "own inductance adds to the coil's)", w_slip > tol21,
                  "%.4f" % w_slip)
        else:
            for fac in (1.1, 0.9):
                w_slip = worst21(lambda f: dy(f, 50.0 * fac, None))
                w_s11 = worst11(lambda f: dy(f, 50.0 * fac, None))
                check("reference self-check msl_sh_R50: R x{0:g} fails both "
                      "the shunt S21 and S11 checks".format(fac),
                      w_slip > tol21 and w_s11 > tol11,
                      "%.4f / %.4f" % (w_slip, w_s11))
        lp = getattr(res, "load_power", None)
        check("{0}: the run carries a per-load read-out".format(tag),
              lp is not None)
        if lp is None:
            continue
        ok = lp["check"]["ok_per_freq"]
        L0 = lp["loads"][0]
        # The share by the same closed form: the load takes |1 + Gamma|^2
        # Re(dY) of the |V_inc|^2 / 2, the line delivers Re((1 + Gamma)
        # (1 - Gamma*) / Zc*) of it past the load plane — what the port
        # delivered, the line being lossless.
        shares = []
        for k, f in enumerate(res.freq):
            d_ = dy(f)
            gm = -zcs[k] * d_ / (2.0 + zcs[k] * d_)
            th = (abs(1 + gm) ** 2 * d_.real if isinstance(d_, complex)
                  else abs(1 + gm) ** 2 * d_) / (
                ((1 + gm) * (1 - gm.conjugate()) / zcs[k].conjugate()).real)
            shares.append(abs(L0["share"][k] - th))
        ws = _wmax(shares)
        check("{0}: the read-out passes its own check at every frequency and "
              "its share of the delivered power is the closed form's within "
              "{1:g}".format(tag, tol_sh),
              all(ok) and ws <= tol_sh,
              "worst %.4f; %d of %d checked; V/I worst %.4f" % (
                  ws, sum(1 for o in ok if o), len(ok), lp["check"]["worst"]))
        if tag == "msl_sh_L3":
            # A lone coil in a dielectric VOLUME gets the natural capacitance
            # of its grid edges THERE (all four quarter-cell samples in the
            # substrate: eps_r x vacuum) — the first load inside a
            # dielectric the gate measures.
            el = pv["elements"].get("load_1", {})
            edges, lo_i, hi_i = g_own_edges(pv["lines"], [x0, y0, 0.0],
                                            [x0, y0, MSL_H], 2)
            c_nat = g_total(edges, [e[3] * MSL_ER for e in edges])
            check("msl_sh_L3: openEMS gets C = the natural capacitance of "
                  "its grid edges INSIDE the substrate ({0:.4g} fF = eps_r x "
                  "vacuum)".format(c_nat * 1e15),
                  abs(float(el.get("C") or 0.0) - c_nat) <= 1e-6 * c_nat,
                  "%.6g fF" % (float(el.get("C") or 0.0) * 1e15))
    _note_words(ctx, ("msl_sh_R50", "msl_sh_L3"), "msl_shunt")


def _note_words(ctx, tags, section):
    """The note line's frequency WORD on this section's real loaded runs
    (the gate review of 2026-10-25: the "band centre: S11 flat" / "best
    match" choice was a conditional copied into the openEMS runner that no
    check read — section 4 uses a resonant dipole, "best match" only — so
    a runner that always said "best match" passed, the very bug the NEC-2
    design review of 2026-10-20 fixed for a flat S11). The microstrips
    here are matched lines, so their S11 is flat across most runs: for
    every run, ONE "Loads at ..." line, saying "(band centre: S11 flat)"
    exactly when the result's own pattern_frequency() says the S11 is flat
    and "(best match)" otherwise, at that frequency (to the line's six
    figures); and at least one run of the section flat, so the flat branch
    is really read."""
    rows, bad = [], []
    for tag in tags:
        res = ctx.get(tag)
        if res is None or getattr(res, "load_power", None) is None:
            continue
        f_pf, flat = res.pattern_frequency()
        notes = [t for t in (res.meta.get("notes") or [])
                 if str(t).startswith("Loads at ")]
        word = "(band centre: S11 flat)" if flat else "(best match)"
        lpf = res.load_power["freq_hz"]
        f_k = min(lpf, key=lambda v: abs(v - f_pf))
        ok = (len(notes) == 1 and notes[0].startswith(
            "Loads at {0:.6g} MHz {1}".format(f_k / 1e6, word)))
        rows.append((tag, flat))
        if not ok:
            bad.append((tag, flat, [n[:60] for n in notes]))
    check("{0}: every loaded run's ONE 'Loads at ...' line names its sweep "
          "point in pattern_frequency()'s own words — '(band centre: S11 "
          "flat)' exactly when the S11 is flat, '(best match)' otherwise — "
          "and at least one run is flat".format(section),
          rows and not bad and any(f for _t, f in rows),
          "runs {0}; wrong {1}".format(rows, bad)[:300])


def main():
    import FreeCAD
    import emstudio
    from emstudio.setup import solvers as solver_setup
    say("tree under test: {0}".format(os.path.dirname(emstudio.__file__)))
    _CTX["py"] = solver_setup.find_openems_python()
    if not _CTX["py"]:
        check("the openEMS python environment is installed", False,
              "not found")
        raise SystemExit("lumped_load_openems: no openEMS")
    _CTX["wd"] = os.environ.get("LLOE_WD") or tempfile.mkdtemp(
        prefix="emstudio_lloe_")
    say("work dir: " + _CTX["wd"])
    only = set(filter(None, os.environ.get("LLOE_ONLY", "").split(",")))
    ctx = {}
    ran = []
    for name, fn in (("deck", sec_deck), ("anchor1", sec_anchor1),
                     ("anchor3", sec_anchor3), ("anchor2", sec_anchor2),
                     ("readout", sec_readout), ("stability", sec_stability),
                     ("box", sec_box), ("refusals", sec_refusals),
                     ("placement", sec_placement), ("msl", sec_msl),
                     ("msl_shunt", sec_msl_shunt)):
        if not only or name in only:
            fn(ctx)
            ran.append(name)
    say("openEMS runs ({0}): ".format(len(RUNS)) + "; ".join(
        "%s %.1fs %s" % r for r in RUNS))
    say("openEMS machine time: %.0f s" % sum(r[1] for r in RUNS))
    overrides = ["%s=%s" % (k, os.environ[k]) for k in OVERRIDE_ENV
                 if os.environ.get(k)]
    say("{0} checks executed, {1} failed; sections run: {2}; overrides: {3}"
        .format(len(RAN), len(FAILURES), ", ".join(ran),
                ", ".join(overrides) or "none"))
    if FAILURES:
        raise SystemExit("lumped_load_openems FAILED: %d check(s): %s" % (
            len(FAILURES), FAILURES))
    if overrides:
        # ⚠ Never "PASSED" with a section or case skipped or a tolerance
        # moved: that is a partial run, and says so with a non-zero exit.
        say("LUMPED LOAD OPENEMS GATE PARTIAL - not a pass (overrides: %s)"
            % ", ".join(overrides))
        raise SystemExit("lumped_load_openems PARTIAL: overrides set (%s)"
                         % ", ".join(overrides))
    say("LUMPED LOAD OPENEMS GATE PASSED")
    return 0


# LLOE_NO_AUTORUN: a script that only borrows this file's document builders
# (the deck-identity check in the build record) loads it under FreeCAD, which
# would otherwise run the whole gate on import.
if (__name__ == "__main__" or "FreeCAD" in sys.modules) and \
        not os.environ.get("LLOE_NO_AUTORUN"):
    try:
        main()
    except SystemExit:
        raise
    except BaseException as exc:                               # noqa: BLE001
        import traceback
        traceback.print_exc()
        sys.stderr.write("validation failed: {0}\n".format(exc))
        raise SystemExit("validation failed: {0}".format(exc))
