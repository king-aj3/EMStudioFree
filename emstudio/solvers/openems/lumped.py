# SPDX-License-Identifier: LGPL-2.1-or-later
"""openEMS lumped R/L/C loads — the half that needs no FreeCAD.

``EMStudio::LumpedLoad`` (emstudio/objects/load.py) is the NEC-2 load object.
Since v1.15.0 it has an openEMS meaning too: a CSXCAD ``LumpedElement`` on a
LINE drawn across a gap (the feed port's own idiom) or on a BOX across a
conductor's whole cross-section. The writer (FreeCAD side) reads the object
and the geometry; this module holds everything that must run WITHOUT FreeCAD:

* the rules a load is written by (:func:`written_form`) — pure, so the FAST
  gate pins them without a solver;
* a block of deck code, pasted into every deck that holds a load (between the
  markers below, read by :func:`deck_block` — the preflight.py pattern, so the
  deck runs exactly the code the gate tests). It runs on the FINAL grid,
  because every number the stability guard needs (openEMS's time step, each
  grid edge's capacitance) exists only there;
* the protocol the runner reads back (:data:`GUARD_PREFIX`, the fault and NaN
  patterns), importable by the runner without FreeCAD.

⚠ NO numpy AT IMPORT. The writer imports this module, and FreeCAD 0.21.2 on
macOS cannot import numpy at all (an upstream duplicate LC_RPATH); an import
here would take openEMS down there for every model, loaded or not. Each deck
function imports numpy itself (the deck has it; the FAST gate has it).

WHAT THE RULES ARE, AND THE MEASUREMENTS BEHIND THEM (openEMS v0.37.0-rc1,
build-logs/openems-lumped-element-2026-10-20/, design + critic + build):

* openEMS takes a parallel element WITHOUT an inductor through its base
  operator (Operator::Calc_LumpedElements), which never adjusts a cell; series
  elements, and parallel ones WITH an inductor, go through the lumped-RLC
  extension, which CUTS a cell's capacitance to 1/(2 pi fmax Zmin 20)
  (LUMPED_RLC_Z_FACT) when the element's impedance is high. Below about
  0.64 (c dt)^2 (1/da^2 + 1/db^2) of the cell's vacuum capacitance the run
  goes NaN — exit 0, no warning, "Energy: ~ -nan" from the first progress
  line. Hence: a SINGLE element is always written PARALLEL (never cut; an
  inductor alone gets the gap's own capacitance passed as its C so the
  extension keeps the cell), and a genuine series combination gets the time
  step reduced (TimeStepFactor t) until the cut cell is stable with a 1.5x
  margin — refused below t = 0.25.
* openEMS reads a NaN as "absent" and a 0 as a VALUE: a parallel R = 0 is
  made PEC by the base operator (a short — measured within 0.9 % of a
  shorted gap on the design probe's grid, and within 0.11 % of a gap filled
  with metal in the upstream reproducer, whose load gap sits exactly on grid
  lines) while the extension's own warning says "treating as absent
  (open)". So absent elements are OMITTED, never passed as 0.
* the series/inductor extension does not exist before v0.37.0-rc1 (v0.0.36's
  CSXCAD accepts L and IGNORES it, and refuses LEtype), and its ADE bugs were
  fixed on 2026-05-17, inside that tag: every load is refused on an older
  openEMS (the fallback version string of a source build without the fix is
  0.0.36, so the check cannot be fooled by one).
"""

from __future__ import annotations

import math
import os
import re

#: The oldest openEMS a lumped load is written for, as the user reads it.
OPENEMS_MIN_VERSION_TEXT = "v0.37.0-rc1"

#: The deck prints this, then ``dt0=<s> src=<replica|measured> t=<factor>
#: nrts=<n> guard=<on|off> need=<name>:<ratio>:<K>;...`` — everything the
#: runner needs to check the guard against the time step openEMS ACTUALLY
#: uses (it prints "FDTD timestep is: ..." before the first timestep).
GUARD_PREFIX = "EMStudio: LOAD GUARD"

#: The runner hands openEMS's MEASURED time step back to a re-run through
#: this variable (seconds, before any TimeStepFactor). The deck's own figure
#: is a copy of openEMS's vacuum formula: exact for a model without
#: dielectrics (measured to openEMS's six printed digits on five grids), but
#: a substrate under the smallest cells raises openEMS's step by up to
#: sqrt(eps_r) (measured 2.10x at eps_r 4.4) — and only the run itself can
#: say by how much.
LOAD_DT_ENV = "EMSTUDIO_OPENEMS_LOAD_DT"

#: GATE HOOK, never set in normal use: ``off`` writes every load with t = 1
#: and no refusal, so the gate can prove the RUNNER's NaN abort catches what
#: the guard would have prevented (the guard is the fix; the abort is the
#: backstop, and a backstop nobody has seen fire is not one).
GUARD_HOOK_ENV = "EMSTUDIO_OPENEMS_LOAD_GUARD"

#: GATE HOOK, never set in normal use: the deck reports THIS as openEMS's
#: version, so the gate can prove the refusal of an old openEMS on a machine
#: that only has a new one.
VERSION_HOOK_ENV = "EMSTUDIO_OPENEMS_VERSION_TEST"

#: What the deck writes beside its results (before openEMS starts): every
#: load's placement on the final grid, the capacitance kept across it, the
#: time step it was guarded with, and the notes the results pane shows.
INFO_FILE = "loads_info.json"

#: openEMS's property names for a load and its two probes. The number is the
#: load's place in the analysis (1-based) — the runner maps it back to the
#: object through INFO_FILE.
ELEMENT_NAME = "load_{0}"
PROBE_U_NAME = "load_ut_{0}"
PROBE_I_NAME = "load_it_{0}"

#: openEMS's progress line once its energy is not a number. The design's
#: probes measured it from the FIRST progress line of every unstable run
#: ("Energy: ~  -nan (- 0.00dB)"), and the runner used to read that as a
#: 0 dB decay and let the run burn every remaining timestep (390 s for one
#: 200,000-step probe) before blaming a port. An infinite energy is the same
#: verdict one step earlier.
NAN_ENERGY_RE = re.compile(r"Energy:\s*~\s*[-+]?(?:nan|inf)", re.IGNORECASE)

#: openEMS's own report of the time step it uses (openems.cpp SetupFDTD),
#: printed before the engine starts — after any TimeStepFactor.
TIMESTEP_RE = re.compile(r"FDTD timestep is:\s*([0-9.eE+-]+)\s*s")

#: Any openEMS WARNING naming a load's property is a FAULT: snapping failed,
#: zero (snapped) length, "capacity is too small for its size! skipping"
#: (the base operator then keeps the gap's own C instead of the user's — a
#: silently wrong element), a zero or negative value, an invalid direction.
#: EMStudio never writes a load that should provoke one, so seeing one means
#: the element in the run is not the one the user typed.
LOAD_FAULT_RE = re.compile(r"Warning:.*@ Property: load_(\d+)\b")

#: ...and CSXCAD's unused-primitive summary, the only report for a load (or
#: one of its probes) outside the domain.
LOAD_UNUSED_RE = re.compile(
    r"Unused primitive \(type: \w+\) detected in property: "
    r"load_(?:ut_|it_)?(\d+)!")

#: A load whose readout V/I disagrees with the circuit it was written as by
#: more than this (relative, at one frequency) gets NaN at that frequency in
#: result.load_power, never a number. The element's own probes are built like
#: openEMS's lumped-port probes; the design measured them within 1.8 %
#: (series 20 nH), 1.0 % (parallel RLC) and 0.7 % (50 ohm) of the circuit
#: over 0.4-1.4 GHz. 5 % keeps every one of those with margin; a dropped L, a
#: 10 % L slip or a load at the wrong place lands far outside (the gate
#: proves it).
READOUT_Z_TOL = 0.05

#: A frequency where the loads together take more than this share of the
#: power the feed delivered (or one takes a NEGATIVE share below
#: -READOUT_P_SLACK) fails the readout's power check: a passive load cannot.
#: 2 %: the probes' own accuracy, not a physics allowance.
READOUT_P_SLACK = 0.02

# ---------------------------------------------------------------------------
# The rules a load is written by (pure: the writer calls them, the FAST gate
# pins them)
# ---------------------------------------------------------------------------
def written_form(load_type, r, l, c):
    """How a load is handed to openEMS.

    ``load_type`` is the object's LoadType ("Series R-L-C" | "Parallel
    R-L-C"); ``r``, ``l``, ``c`` its values in SI units, 0 meaning ABSENT
    (NEC-2's convention, which the object keeps). Returns ``{"form":
    "series"|"parallel", "R": float|None, "L": ..., "C": ..., "pass_cnat":
    bool, "why": str}`` — None = left OUT of the openEMS call (openEMS reads a
    missing value as absent; a 0 it reads as a value, and a parallel R = 0 is
    a SHORT). ``pass_cnat``: the deck sets C to the gap's own natural
    capacitance (an inductor in a parallel element with no capacitor would
    otherwise let openEMS cut the cell's capacitance — 100 nH went NaN that
    way, and stable with the gap's C passed). ``why`` is the plain-English
    reason for the form, for the run notes.

    Raises ValueError for a type openEMS cannot take or a load with nothing
    in it; the writer turns it into its refusal.
    """
    vals = {"R": float(r), "L": float(l), "C": float(c)}
    present = [k for k in ("R", "L", "C") if vals[k] > 0.0]
    if load_type not in ("Series R-L-C", "Parallel R-L-C"):
        raise ValueError("openEMS takes Series R-L-C or Parallel R-L-C, not "
                         "{0!r}".format(load_type))
    if not present:
        raise ValueError("every element is 0 (absent)")
    out = {k: (vals[k] if k in present else None) for k in ("R", "L", "C")}
    if len(present) == 1:
        # ⚠ ONE element is the same component in series or in parallel, and
        # the PARALLEL path is the one openEMS never destabilises: R or C
        # alone go through the base operator (no cell adjustment at all), L
        # alone gets the gap's C passed. Written series, a 1 kohm resistor or
        # an 80 nH coil went NaN in a 1 mm cell (design probe).
        out["form"] = "parallel"
        out["pass_cnat"] = present == ["L"]
        out["why"] = ("one element alone is the same component in series or "
                      "in parallel, and openEMS's parallel element is the one "
                      "it never destabilises")
        return out
    out["form"] = "series" if load_type == "Series R-L-C" else "parallel"
    out["pass_cnat"] = (out["form"] == "parallel" and out["L"] is not None
                        and out["C"] is None)
    out["why"] = "as typed"
    return out


def fixed_refusal(label, r, x, f0_hz):
    """The refusal for a Fixed R + jX load on openEMS, with the equivalent
    Series R-L-C at band centre. A frequency-independent reactance has no
    time-domain form, and converting it silently would make NEC-2 and openEMS
    disagree across the band with no visible reason."""
    w0 = 2.0 * math.pi * float(f0_hz)
    if x > 0.0:
        eq = "L = X / (2 pi f0) = {0:.4g} nH".format(x / w0 * 1e9)
    elif x < 0.0:
        eq = "C = -1 / (2 pi f0 X) = {0:.4g} pF".format(-1.0 / (w0 * x) * 1e12)
    else:
        eq = "no L or C at all"
    return ("load '{0}' is Fixed R + jX ({1:g} {2} j{3:g} ohm), which openEMS "
            "cannot model: a reactance that stays the same at every frequency "
            "has no time-domain form. Make it a Series R-L-C load with R = "
            "{1:g} ohm and {4} — exact at the band centre ({5:.6g} MHz), and "
            "then right across the band, which a fixed X never is.".format(
                label, r, "-" if x < 0 else "+", abs(x), eq, f0_hz / 1e6))


def circuit_z(load_type, r, l, c, f_hz):
    """The load AS TYPED, at ``f_hz`` (0 = absent, NEC-2's convention), for
    the run notes and the readout. Pure, so the FAST gate can call it; the
    object module's twin (load.circuit_impedance) imports FreeCAD."""
    w = 2.0 * math.pi * float(f_hz)
    if load_type == "Series R-L-C":
        z = complex(r, w * l)
        if c > 0.0:
            z += 1.0 / (1j * w * c)
        return z
    y = 0j
    if r > 0.0:
        y += 1.0 / r
    if l > 0.0:
        y += 1.0 / (1j * w * l)
    if c > 0.0:
        y += 1j * w * c
    return 1.0 / y if y != 0 else complex("inf")


def version_ok(text):
    """True when openEMS's ``__version__`` is v0.37.0-rc1 or later."""
    key = _ld_version_key(text)
    return key is not None and key >= _LD_MIN_VERSION


# >>> EMStudio openEMS lumped loads (deck block) >>>
# Pasted into every deck that holds a lumped load (writer.write_deck), right
# after the imports; called once the grid is FINAL. Plain functions on numpy
# and the openEMS / CSXCAD objects, nothing from EMStudio. Names start _ld_
# so they cannot collide with the deck's own.

#: openEMS's own constants (tools/constants.h), so the copies of its formulas
#: below reproduce its numbers to the digit.
_LD_EPS0 = 8.85418781762e-12
_LD_MUE0 = 1.256637062e-6
_LD_C0 = 299792458.0

#: openEMS's LUMPED_RLC_Z_FACT (operator_ext_lumpedRLC.h): the extension cuts
#: a cell's capacitance once its reactance at fmax falls under 20x the
#: element's own per-cell impedance there.
_LD_Z_FACT = 20.0

#: The stability law the critic fitted on four grid families (two of them
#: built so the LOAD cell sets openEMS's time step): a cut cell runs finite
#: while C_cut / C_vacuum >= KAPPA (c dt)^2 (1/da^2 + 1/db^2), da and db the
#: cell sizes across the load's edge; KAPPA fitted 0.621-0.653. 0.64 with
#: the 1.5x margin below: the design's "0.5 is safe" went NaN at exactly 0.50
#: on the 1x1x2 mm family, which this law puts at 0.55 (unsafe).
_LD_KAPPA = 0.64
_LD_MARGIN = 1.5

#: A LINE load across a gap with more grid lines than this side by side
#: (two cells or more) gets the advice to draw a box. MEASURED, a line and a
#: strip-wide box of the same typed part are different models: on a 2 mm
#: strip (three lines across) the critic measured 0.033 in |dGamma| for a
#: parallel LC, 0.023 for a series 1 kohm and 0.011 for 20 nH (0.0042 for
#: 50 ohm); on a 10 mm strip 0.0117 for 50 ohm with 1 mm cells and the gate
#: 0.0059 with ~2.5 mm cells. A line is a point element; the current crowds
#: into it. ⚠ Until the review round (2026-10-21) this was 4 (five lines or
#: more), so the note never fired on the 2 mm strip where the largest
#: differences were measured.
_LD_WIDE_GAP_LINES = 2

#: The smallest time-step factor EMStudio applies on its own: below it the
#: run would take more than 4x as long, and a load that needs that much is
#: one whose GEOMETRY should change (a longer gap, a line instead of a box)
#: — refused with that advice rather than quietly made very slow.
#: (What the advice rests on, from openEMS's own rule: the cut cell's
#: margin, C_cut / C_vac over K dt^2, grows with the gap's LENGTH and falls
#: with the number of grid edges side by side and with the element's
#: impedance — and does NOT depend on how many cells the gap's length is
#: split into: C_cut and C_vac both scale with the cell count. So "longer"
#: means the gap's length, never "more cells"; a part spread over several
#: cells is not lumped any more — see the multi-cell note in _ld_build.)
_LD_T_MIN = 0.25

#: (major, minor, patch, stage, n): stage -1 dev, 0 alpha, 1 beta, 2 rc,
#: 3 final. v0.37.0-rc1 is the first openEMS with the series/inductor
#: extension AND its 2026-05-17 ADE fixes.
_LD_MIN_VERSION = (0, 37, 0, 2, 1)


def _ld_ascii(text):
    """What the deck PRINTS (and every refusal it exits with) as ASCII:
    writer._ascii's rule, restated because the deck never imports EMStudio.
    On Windows the pipe is encoded in the locale's code page, and a load
    label it cannot encode (a 'Choke 2kΩ') would crash the deck on the
    very line meant to inform the user. The notes keep their full text in
    loads_info.json, which is what the results pane shows."""
    return (str(text).replace("—", "-").replace("–", "-")
            .encode("ascii", "replace").decode("ascii"))


def _ld_version_key(text):
    """openEMS.__version__ as a comparable tuple, or None if unreadable.
    '0.37.0rc1.post1.dev1+g5115701' -> (0, 37, 0, 2, 1); '0.0.36' -> final
    0.0.36; a dev build of a release counts BELOW its pre-releases."""
    import re as _re
    m = _re.match(r"\s*v?(\d+)\.(\d+)\.(\d+)"
                  r"(?:[-.]?(alpha|beta|dev|rc|a|b)\.?(\d*))?",
                  str(text or ""))
    if not m:
        return None
    stage = {"dev": -1, "a": 0, "alpha": 0, "b": 1, "beta": 1,
             "rc": 2}.get(m.group(4), 3)
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)), stage,
            int(m.group(5) or 0) if m.group(4) else 0)


def _ld_version_refusal(text):
    """None when this openEMS can take a lumped load, else the refusal
    (a REFUSED line: the runner makes it the error's headline).

    ⚠ The version is the Python package's metadata (openEMS/__init__.py:
    importlib.metadata, else its fallback string, else '0.0.0'). A package
    installed without metadata therefore reads '0.0.0' and is REFUSED —
    the safe direction (a refusal, never a silently wrong element), but on
    an install that IS v0.37.0-rc1 it would refuse every load. NOT MEASURED
    on the Windows one-click install (its wheels come from the upstream
    zip; review, 2026-10-21), so that refusal names the metadata, not an
    old openEMS, and says what to check."""
    key = _ld_version_key(text)
    if key is not None and key >= _LD_MIN_VERSION:
        return None
    if str(text or "").strip() in ("", "0.0.0", "unknown"):
        return ("EMStudio: REFUSED - this model holds lumped load(s), which "
                "need openEMS v0.37.0-rc1 or later, and this openEMS's Python "
                "package reports no usable version ('{0}': its install "
                "metadata is missing or unreadable), so EMStudio cannot tell "
                "whether it has the series R-L-C element and the May 2026 "
                "element fixes. Reinstall openEMS (Setup > Solver Setup) so "
                "that 'import openEMS; print(openEMS.__version__)' in its "
                "Python prints the real version, or solve the loads with "
                "NEC-2.".format(text or "unknown"))
    return ("EMStudio: REFUSED - this model holds lumped load(s), which need "
            "openEMS v0.37.0-rc1 or later, and this openEMS reports version "
            "'{0}'. Older builds have no series R-L-C element and ignore an "
            "inductor without a word (v0.0.36), or carry the element bugs "
            "fixed in May 2026. Update openEMS (Setup > Solver Setup), or "
            "solve the loads with NEC-2.".format(text or "unknown"))


def _ld_deltas(l):
    """openEMS's GetDiscDelta for every line of one axis: (primary, dual).
    Primary: the cell from line i to i+1 (the last repeats the one before);
    dual: from the midpoint before line i to the one after it (the first is
    the first cell, the last midpoint lies half a cell beyond the grid)."""
    import numpy as np
    l = np.asarray(l, dtype=float)
    P = np.empty(len(l))
    P[:-1] = np.diff(l)
    P[-1] = l[-1] - l[-2]
    mid = np.empty(len(l))
    mid[:-1] = 0.5 * (l[:-1] + l[1:])
    mid[-1] = l[-1] + 0.5 * (l[-1] - l[-2])
    D = np.empty(len(l))
    D[1:] = np.diff(mid)
    D[0] = l[1] - l[0]
    return P, D


def _ld_dt_block(P, D, inner):
    """CalcTimestep_Var3 over one block of the grid (x rows ``inner`` count;
    the rows around them are the halo a +-1 shift reads)."""
    import numpy as np
    shape = [len(P[0]), len(P[1]), len(P[2])]
    C, L = [], []
    for n in range(3):
        nP, nPP = (n + 1) % 3, (n + 2) % 3
        a = [None, None, None]
        a[n], a[nP], a[nPP] = 1.0 / P[n], D[nP], D[nPP]
        x, y, z = np.ix_(a[0], a[1], a[2])
        C.append(np.broadcast_to(_LD_EPS0 * x * y * z, shape))
        b = [None, None, None]
        b[n], b[nP], b[nPP] = 1.0 / D[n], P[nP], P[nPP]
        x, y, z = np.ix_(b[0], b[1], b[2])
        L.append(np.broadcast_to(_LD_MUE0 * x * y * z, shape))

    def sh(arr, ax, step):
        # openEMS shifts with SetReflection2Cell: a shift past either end of
        # the grid lands back on the cell itself — a clamped index.
        idx = np.clip(np.arange(arr.shape[ax]) + step, 0, arr.shape[ax] - 1)
        return np.take(arr, idx, axis=ax)

    best = float("inf")
    for n in range(3):
        nP, nPP = (n + 1) % 3, (n + 2) % 3
        Cn, LnP, LnPP = C[n], L[nP], L[nPP]
        # wqp: the four (L, C) pairs of operator.cpp, in its order. ⚠ The
        # fourth pair reads (nP-1, nPP-1): openEMS's Shift() keeps the nP
        # shift when it sets nPP — copied as it is, because the point is
        # to reproduce openEMS's number, not to correct its formula.
        Cn_p = sh(Cn, nP, -1)
        LnPP_p = sh(LnPP, nP, -1)
        LnP_pp = sh(sh(LnP, nP, -1), nPP, -1)
        Cn_pp = sh(Cn_p, nPP, -1)
        w = (1.0 / (LnPP * sh(Cn, nP, 1)) + 1.0 / (LnPP * Cn)
             + 1.0 / (LnP * sh(Cn, nPP, 1)) + 1.0 / (LnP * Cn)
             + 1.0 / (LnPP_p * Cn) + 1.0 / (LnPP_p * Cn_p)
             + 1.0 / (LnP_pp * Cn_p) + 1.0 / (LnP_pp * Cn_pp))
        for CnP, CnPP in ((C[nP], C[nPP]),
                          (sh(C[nP], n, 1), sh(C[nPP], n, 1))):
            t0 = 1.0 / (LnPP * CnP)
            t1 = 1.0 / (sh(LnPP, nP, -1) * CnP)
            t2 = 1.0 / (LnP * CnPP)
            t3 = 1.0 / (sh(LnP, nPP, -1) * CnPP)
            m = np.minimum(np.minimum(t0, t1), np.minimum(t2, t3))
            w = w + t0 + t1 + t2 + t3 - 2.0 * m
        new_t = 2.0 / np.sqrt(w[inner[0]:inner[1]])
        best = min(best, float(new_t.min()))
    return best


def _ld_dt0(lines, unit, max_cells=1500000):
    """openEMS's DEFAULT time step for this grid with no material in it, in s.

    A copy of Operator::CalcTimestep_Var3 ("Rennings_2", the default for a
    Cartesian mesh) on a vacuum operator. MEASURED against openEMS's own
    print on five grids (the design probe's, the critic's two families, a
    ragged random grid and a 1 x 5 x 0.2 mm anisotropic one): equal to its
    six printed digits on all five. ⚠ A dielectric raises openEMS's step
    wherever the smallest cells lie inside it (2.10x measured at eps_r 4.4)
    — the deck cannot see that without openEMS's own material averaging over
    every cell, so the RUNNER checks this figure against the step openEMS
    prints and re-runs with the measured one when it was low (LOAD_DT_ENV).
    Computed in x slabs of at most ``max_cells`` (plus a one-row halo for
    the +-1 shifts), so a large grid never holds more than a few hundred MB.
    """
    P, D = [], []
    for l in lines:
        p, d = _ld_deltas(l)
        P.append(p * unit)
        D.append(d * unit)
    nx = len(P[0])
    step = max(1, int(max_cells // max(1, len(P[1]) * len(P[2]))))
    best = float("inf")
    for i0 in range(0, nx, step):
        i1 = min(nx, i0 + step)
        h0, h1 = max(0, i0 - 1), min(nx, i1 + 1)
        best = min(best, _ld_dt_block(
            [P[0][h0:h1], P[1], P[2]], [D[0][h0:h1], D[1], D[2]],
            (i0 - h0, i1 - h0)))
    return best


def _ld_snap(l, v):
    """openEMS's SnapToMeshLine on the primary grid: (index, inside). A value
    snaps to the first line whose following midpoint is not below it — the
    NEAREST line, as openEMS places a lumped element."""
    import numpy as np
    l = np.asarray(l, dtype=float)
    if v < l[0]:
        return 0, False
    if v > l[-1]:
        return len(l) - 1, False
    mid = np.empty(len(l))
    mid[:-1] = 0.5 * (l[:-1] + l[1:])
    mid[-1] = l[-1] + 0.5 * (l[-1] - l[-2])
    return int(np.searchsorted(mid, v, side="left")), True


def _ld_raw(l, i):
    """openEMS's GetRawDiscDelta: the cell from line i to i+1, signed, with
    its out-of-range rules (used for the material sample points)."""
    n = len(l)
    if i < 0:
        return l[0] - l[1]
    if i >= n - 1:
        return l[n - 2] - l[n - 1]
    return l[i + 1] - l[i]


def _ld_eps(CSX, pt, mat_type):
    """Relative permittivity at a point, as openEMS's GetMaterial reads it:
    the highest-priority MATERIAL there (metals, lumped elements and probes
    are other property types), else the background."""
    try:
        prop = CSX.GetPropertyByCoordPriority(list(pt), prop_type=mat_type)
    except Exception:                                          # noqa: BLE001
        prop = None
    if prop is None:
        try:
            return float(CSX.GetBackgroundMaterial().GetEpsilon())
        except Exception:                                      # noqa: BLE001
            return 1.0
    try:
        e = prop.GetMaterialProperty("epsilon")
    except Exception:                                          # noqa: BLE001
        return 1.0
    if isinstance(e, (list, tuple)):
        return float(e[0])
    return float(e)


def _ld_edge_c(CSX, lines, P, D, n, pos, unit, mat_type):
    """(C_vacuum, C_natural) of the E-field grid edge along axis ``n`` that
    starts at grid index ``pos``, in farads.

    C_vacuum = eps0 * dual area / edge length: openEMS's EC_C (Calc_ECPos)
    and the geometry Calc_LumpedElements scales — the design measured the
    open gap at 29.762 fF where this gives 29.760. C_natural weights it by
    openEMS's own quarter-cell average of eps_r (AverageMatQuarterCell: four
    sample points half way along the edge and a quarter cell out, each
    weighted by its quarter of the dual face), so a load on a substrate is
    compared with the capacitance openEMS really keeps there.
    """
    nP, nPP = (n + 1) % 3, (n + 2) % 3
    cvac = (_LD_EPS0 * D[nP][pos[nP]] * D[nPP][pos[nPP]] / P[n][pos[n]]
            * unit)
    c = [float(lines[k][pos[k]]) for k in range(3)]
    dn = _ld_raw(lines[n], pos[n])
    dP, dPP = _ld_raw(lines[nP], pos[nP]), _ld_raw(lines[nPP], pos[nPP])
    dPm = _ld_raw(lines[nP], pos[nP] - 1)
    dPPm = _ld_raw(lines[nPP], pos[nPP] - 1)
    num = den = 0.0
    for oP, oPP, iP, iPP in ((0.25 * dP, 0.25 * dPP, pos[nP], pos[nPP]),
                             (-0.25 * dPm, 0.25 * dPP, pos[nP] - 1, pos[nPP]),
                             (0.25 * dP, -0.25 * dPPm, pos[nP], pos[nPP] - 1),
                             (-0.25 * dPm, -0.25 * dPPm, pos[nP] - 1,
                              pos[nPP] - 1)):
        pt = list(c)
        pt[n] = c[n] + 0.5 * dn
        pt[nP] = c[nP] + oP
        pt[nPP] = c[nPP] + oPP
        a = P[nP][iP] * P[nPP][iPP]
        num += _ld_eps(CSX, pt, mat_type) * a
        den += a
    return cvac, (cvac * num / den if den > 0 else cvac)


def _ld_series_total(planes):
    """A box's total capacitance from its per-edge values, openEMS's way
    (Calc_LumpedElements): edges in one plane across the axis add, the
    planes along the axis are in series."""
    inv = 0.0
    for edges in planes:
        s = sum(edges)
        if s <= 0.0:
            return 0.0
        inv += 1.0 / s
    return 1.0 / inv if inv > 0 else 0.0


def _ld_fmt_f(c):
    """'8.85 fF' / '2.53 pF' — capacitance for a note."""
    if c >= 1e-9:
        return "{0:.3g} nF".format(c * 1e9)
    if c >= 1e-12:
        return "{0:.3g} pF".format(c * 1e12)
    return "{0:.3g} fF".format(c * 1e15)


def _ld_values_text(R, L, C):
    parts = []
    if R is not None:
        parts.append("R {0:.6g} ohm".format(R))
    if L is not None:
        parts.append("L {0:.6g} nH".format(L * 1e9))
    if C is not None:
        parts.append("C {0}".format(_ld_fmt_f(C)))
    return ", ".join(parts)


def _ld_plan(CSX, lines, unit, sp, fmax, mat_type):
    """One load on the final grid: where openEMS will put it, what is
    written, the capacitance kept across it, and its stability margin.
    Returns a record (a dict of plain numbers and strings); ``refusal`` is
    set when the load cannot be written as it stands."""
    import math as _m
    P, D = [], []
    for l in lines:
        p, d = _ld_deltas(l)
        P.append(p)
        D.append(d)
    ax = int(sp["axis"])
    a1, a2 = (ax + 1) % 3, (ax + 2) % 3
    rec = {"name": sp["name"], "k": sp["k"], "obj": sp["obj"],
           "label": sp["label"], "edge": sp["edge"], "kind": sp["kind"],
           "axis": "xyz"[ax], "load_type": sp["load_type"],
           "typed": sp["typed"], "form": sp["form"], "refusal": None,
           "notes": []}
    lo, hi, inside = [0, 0, 0], [0, 0, 0], True
    for k in range(3):
        lo[k], i1 = _ld_snap(lines[k], float(sp["start"][k]))
        hi[k], i2 = _ld_snap(lines[k], float(sp["stop"][k]))
        inside = inside and i1 and i2
    rec["idx_lo"], rec["idx_hi"] = lo, hi
    rec["at_mm"] = [[float(lines[k][lo[k]]), float(lines[k][hi[k]])]
                    for k in range(3)]
    if not inside or min(lo) < 1 or any(hi[k] > len(lines[k]) - 2
                                        for k in range(3)):
        rec["refusal"] = (
            "EMStudio: REFUSED - load '{0}' lies outside the simulation "
            "domain, or on its outermost grid line, so openEMS cannot place "
            "it. Move it inside the model.".format(sp["label"]))
        return rec
    n0 = hi[ax] - lo[ax]
    if n0 < 1:
        rec["refusal"] = (
            "EMStudio: REFUSED - load '{0}': both ends of its {1} span "
            "landed on the same grid line, so it has no length for openEMS "
            "to put an element on. Draw the gap at least one cell long."
            .format(sp["label"], "xyz"[ax]))
        return rec
    npar = (hi[a1] - lo[a1] + 1) * (hi[a2] - lo[a2] + 1)
    rec["n0"], rec["npar"] = n0, npar
    # Every grid edge of the element: per-edge vacuum and natural C, and the
    # transverse cells around it (the stability law's da, db: the smaller of
    # the two cells beside the edge on each transverse axis, in metres).
    edges = []
    for i in range(lo[ax], hi[ax]):
        for j in range(lo[a1], hi[a1] + 1):
            for q in range(lo[a2], hi[a2] + 1):
                pos = [0, 0, 0]
                pos[ax], pos[a1], pos[a2] = i, j, q
                cvac, cnat = _ld_edge_c(CSX, lines, P, D, ax, pos, unit,
                                        mat_type)
                da = min(P[a1][j - 1], P[a1][j]) * unit
                db = min(P[a2][q - 1], P[a2][q]) * unit
                edges.append({"i": i, "cvac": cvac, "cnat": cnat,
                              "da": da, "db": db})
    planes_vac, planes_nat = [], []
    for i in range(lo[ax], hi[ax]):
        planes_vac.append([e["cvac"] for e in edges if e["i"] == i])
        planes_nat.append([e["cnat"] for e in edges if e["i"] == i])
    c_own_vac = _ld_series_total(planes_vac)
    c_own_nat = _ld_series_total(planes_nat)
    rec["c_own_vac_f"], rec["c_own_nat_f"] = c_own_vac, c_own_nat
    w = 2.0 * _m.pi * float(fmax)
    R, L, C = sp["R"], sp["L"], sp["C"]
    if sp.get("pass_cnat"):
        # An inductor in a parallel element with no capacitor: the gap's own
        # capacitance, passed explicitly, so the extension keeps the cell as
        # it is instead of cutting it (parallel 100 nH: NaN -> stable).
        C = c_own_nat
    if sp["form"] == "parallel":
        if sp["C"] is not None and sp["C"] < c_own_nat * (1.0 - 1e-9):
            # ⚠ Below the gap's own capacitance the base operator SKIPS the
            # user's C ("capacity is too small for its size! skipping") and
            # keeps the gap's; the extension writes it over the cell and can
            # push it under its vacuum value — NaN with no Z_FACT involved.
            rec["refusal"] = (
                "EMStudio: REFUSED - load '{0}' has a parallel C of {1}, "
                "less than the {2} the gap itself already holds across {3} "
                "(its own grid edge(s), counting any dielectric). openEMS "
                "cannot make a gap hold LESS than its own capacitance. Model "
                "the capacitor's own value only if it exceeds that: draw the "
                "gap longer, or narrower (a line instead of a box), or leave "
                "C out.".format(sp["label"], _ld_fmt_f(sp["C"]),
                                _ld_fmt_f(c_own_nat),
                                "the line" if sp["kind"] == "line"
                                else "the box"))
            return rec
        if L is None:
            # Base operator: a C replaces the edges' capacitance in
            # proportion to their geometry; no C keeps the natural one.
            for e in edges:
                e["c_after"] = (C * e["cvac"] / c_own_vac if C is not None
                                else e["cnat"])
        else:
            # Extension: the per-edge C is C * N0 / Npar, written over each
            # edge's own.
            for e in edges:
                e["c_after"] = C * n0 / npar
    else:
        dR = (R or 0.0) * npar / n0
        dL = (L or 0.0) * npar / n0
        dC = (C or 0.0) * n0 / npar
        if dC:
            zmin = _m.hypot(dR, w * dL - 1.0 / (w * dC))
        else:
            zmin = _m.hypot(dR, w * dL)
        rec["zmin_cell_ohm"] = zmin
        for e in edges:
            cd = e["cnat"]
            # openEMS's Z_FACT rule, exactly (operator_ext_lumpedRLC.cpp):
            # the cell's own reactance at fmax under 20x the element's.
            if zmin > 0.0 and 1.0 / (w * cd) < _LD_Z_FACT * zmin:
                cd = 1.0 / (w * zmin * _LD_Z_FACT)
            e["c_after"] = cd
    planes_after = []
    for i in range(lo[ax], hi[ax]):
        planes_after.append([e["c_after"] for e in edges if e["i"] == i])
    rec["shunt_own_f"] = _ld_series_total(planes_after)
    rec["R"], rec["L"], rec["C"] = R, L, C
    # Stability: each edge's C after the element against its vacuum C, and
    # the law's coefficient K (requirement ratio >= K dt^2).
    worst = None
    for e in edges:
        ratio = e["c_after"] / e["cvac"]
        kk = (_LD_MARGIN * _LD_KAPPA * _LD_C0 ** 2
              * (1.0 / e["da"] ** 2 + 1.0 / e["db"] ** 2))
        if worst is None or ratio / kk < worst[0] / worst[1]:
            worst = (ratio, kk)
    rec["ratio_min"], rec["k_req"] = worst
    # The WHOLE gap a line sits in: every grid edge across the conductor
    # faces it joins, not only its own (critic: a line's gap keeps its other
    # edges as air capacitors across the same two conductor ends).
    gap_c, gap_cells = rec["shunt_own_f"], 1
    if sp["kind"] == "line" and sp.get("gap_lo") is not None:
        tol = 1e-6
        rng = []
        for k in (a1, a2):
            g_lo, g_hi = float(sp["gap_lo"][k]), float(sp["gap_hi"][k])
            idx = [j for j in range(1, len(lines[k]) - 1)
                   if g_lo - tol <= lines[k][j] <= g_hi + tol]
            if lo[k] not in idx:
                idx.append(lo[k])
            rng.append(sorted(idx))
        gplanes = []
        for i in range(lo[ax], hi[ax]):
            row = []
            for j in rng[0]:
                for q in rng[1]:
                    if j == lo[a1] and q == lo[a2]:
                        row.append([e["c_after"] for e in edges
                                    if e["i"] == i][0])
                        continue
                    pos = [0, 0, 0]
                    pos[ax], pos[a1], pos[a2] = i, j, q
                    row.append(_ld_edge_c(CSX, lines, P, D, ax, pos, unit,
                                          mat_type)[1])
            gplanes.append(row)
        gap_c = _ld_series_total(gplanes)
        gap_cells = max(len(rng[0]), len(rng[1]))
    rec["shunt_total_f"] = gap_c
    rec["gap_lines"] = gap_cells
    rec["pass_cnat"] = bool(sp.get("pass_cnat"))
    return rec


def _ld_note(rec, t):
    """The run note for one load: where it landed, what openEMS got, the
    capacitance across it, its stability margin."""
    ax = "xyz".index(rec["axis"])
    a1, a2 = (ax + 1) % 3, (ax + 2) % 3
    at = rec["at_mm"]
    where = ("a LINE along {0} from {0} = {1:.6g} to {2:.6g} mm ({3} cell{4}) "
             "at {5} = {6:.6g}, {7} = {8:.6g} mm".format(
                 rec["axis"], at[ax][0], at[ax][1], rec["n0"],
                 "s" if rec["n0"] > 1 else "", "xyz"[a1], at[a1][0],
                 "xyz"[a2], at[a2][0])
             if rec["kind"] == "line" else
             "a BOX along {0} from {0} = {1:.6g} to {2:.6g} mm ({3} cell{4}), "
             "{5} {6:.6g}..{7:.6g}, {8} {9:.6g}..{10:.6g} mm ({11} grid "
             "edges side by side)".format(
                 rec["axis"], at[ax][0], at[ax][1], rec["n0"],
                 "s" if rec["n0"] > 1 else "", "xyz"[a1], at[a1][0],
                 at[a1][1], "xyz"[a2], at[a2][0], at[a2][1], rec["npar"]))
    written = "{0} element: {1}".format(
        rec["form"].upper(), _ld_values_text(rec["R"], rec["L"], rec["C"]))
    if rec["pass_cnat"]:
        written += " (C = the gap's own capacitance, passed so openEMS keeps it)"
    if rec["kind"] == "line" and rec["shunt_total_f"] > rec["shunt_own_f"]:
        shunt = ("{0} across the load in all: {1} on its own grid edge(s) and "
                 "{2} on the rest of the gap it bridges ({3} grid lines "
                 "across). A parallel C on a LINE replaces only its own "
                 "edge's share and ADDS to the rest".format(
                     _ld_fmt_f(rec["shunt_total_f"]),
                     _ld_fmt_f(rec["shunt_own_f"]),
                     _ld_fmt_f(rec["shunt_total_f"] - rec["shunt_own_f"]),
                     rec["gap_lines"]))
    else:
        shunt = ("{0} across the load (a parallel C on a BOX replaces the "
                 "gap's own capacitance)".format(_ld_fmt_f(rec["shunt_own_f"]))
                 if rec["kind"] == "box" else
                 "{0} across the load".format(_ld_fmt_f(rec["shunt_own_f"])))
    margin = rec["ratio_min"] / (rec["k_req"] * (t * rec["dt0"]) ** 2)
    return ("EMStudio: NOTE - load '{0}' ({1}): {2}; openEMS gets a {3}; {4}. "
            "Stability margin {5:.2g}x at time step {6:.4g} ps (1 or more is "
            "stable).".format(rec["label"], rec["edge"], where, written,
                              shunt, margin, t * rec["dt0"] * 1e12))


def _ld_build(CSX, FDTD, mesh, specs, fmax, nrts, sim_path):
    """Place every load on the FINAL grid, guard its stability, add it (and
    its two probes) to the model, and set the time step. Returns the info
    dict (also written to loads_info.json) with the NrTS to announce."""
    import json as _json
    import math as _m
    import numpy as _np
    unit = float(mesh.GetDeltaUnit())
    lines = [_np.array(sorted(set(float(v) for v in mesh.GetLines(a))))
             for a in "xyz"]
    try:
        from CSXCAD.CSProperties import PropertyType as _PT
        mat_type = _PT.MATERIAL
    except Exception:                                          # noqa: BLE001
        mat_type = 2
    guard_on = os.environ.get("EMSTUDIO_OPENEMS_LOAD_GUARD", "") != "off"
    hint = os.environ.get("EMSTUDIO_OPENEMS_LOAD_DT", "")
    dt0, src = None, "replica"
    if hint:
        try:
            dt0, src = float(hint), "measured"
        except ValueError:
            dt0 = None
    if not dt0 or not dt0 > 0:
        dt0, src = _ld_dt0(lines, unit), "replica"
    recs = []
    for sp in specs:
        if sp["kind"] == "box":
            # A box's sides lie on the conductor's own edges, which the metal
            # thirds rule keeps OFF the grid; openEMS would snap each side to
            # the NEAREST line — outside the conductor as often as inside.
            # Fit each side onto the outermost grid line INSIDE the box: the
            # lines the conductor's metal covers. (A side with no line inside
            # it is left to openEMS's own snapping.)
            sp = dict(sp, start=list(sp["start"]), stop=list(sp["stop"]))
            for k in range(3):
                if k == int(sp["axis"]):
                    continue
                lo_k, hi_k = float(sp["start"][k]), float(sp["stop"][k])
                if hi_k - lo_k <= 1e-9:
                    continue
                inner = [float(v) for v in lines[k]
                         if lo_k - 1e-6 <= v <= hi_k + 1e-6]
                if inner:
                    sp["start"][k], sp["stop"][k] = min(inner), max(inner)
        rec = _ld_plan(CSX, lines, unit, sp, fmax, mat_type)
        rec["start"], rec["stop"] = list(sp["start"]), list(sp["stop"])
        rec["dt0"] = dt0
        if rec["refusal"]:
            raise SystemExit(_ld_ascii(rec["refusal"]))
        recs.append(rec)
    # The largest factor every load allows: ratio >= K (t dt0)^2.
    t, worst = 1.0, None
    for rec in recs:
        t_max = _m.sqrt(rec["ratio_min"] / rec["k_req"]) / dt0
        rec["t_max"] = t_max
        if t_max < t:
            t, worst = t_max, rec
    if not guard_on:
        t, worst = 1.0, None
    elif t < 1.0:
        # Three significant digits, rounded DOWN, so the factor printed is
        # the factor used and never above what the guard allows.
        mag = 10.0 ** (_m.floor(_m.log10(t)) - 2)
        t = _m.floor(t / mag) * mag
        if t < _LD_T_MIN:
            raise SystemExit(_ld_ascii(
                "EMStudio: REFUSED - load '{0}' is too high an impedance for "
                "the grid cell it sits in: openEMS would go unstable (NaN) "
                "unless its time step were cut to {1:.2g} x, below the {2:g} "
                "x EMStudio applies on its own (the run would take {3:.0f} x "
                "as long). Give the load more room: draw its gap longer (the "
                "gap's length is what counts, not how many grid cells it "
                "spans; one cell also keeps the part lumped), draw it as a "
                "LINE instead of a box (one grid edge has N x the headroom of "
                "N side by side, at the cost of the box's accuracy on a wide "
                "conductor), or lower its impedance (a series R-L in its "
                "parallel form, if that is what the part is).".format(
                    worst["label"], t, _LD_T_MIN, 1.0 / t)))
    nrts_run = int(nrts)
    if t < 1.0:
        FDTD.SetTimeStepFactor(t)
        nrts_run = int(_m.ceil(nrts / t))
        FDTD.SetNumberOfTimeSteps(nrts_run)
    for rec, sp in zip(recs, specs):
        sp = dict(sp, start=rec["start"], stop=rec["stop"])
        kw = {}
        for key in ("R", "L", "C"):
            v = rec[key]
            if v is None:
                continue
            # ⚠ NEVER a zero, a negative or a NaN: openEMS reads 0 as a
            # value (a parallel R = 0 is a SHORT) and NaN as absent.
            if not (v > 0.0 and v < float("inf")):
                raise SystemExit(_ld_ascii(
                    "EMStudio: REFUSED - internal: load '{0}' would hand "
                    "openEMS {1} = {2!r}".format(sp["label"], key, v)))
            kw[key] = float(v)
        ax = int(sp["axis"])
        le = CSX.AddLumpedElement(sp["name"], ny="xyz"[ax], caps=True,
                                  LEtype=1 if sp["form"] == "series" else 0,
                                  **kw)
        le.AddBox(list(sp["start"]), list(sp["stop"]), priority=5)
        # The element's own V and I, built exactly like openEMS's lumped-
        # port probes (ports.py LumpedPort): the voltage along the axis at
        # the box's centre, the current through the box's mid-plane. They
        # are the readout, and the gate's cross-solver anchor.
        mid = [0.5 * (float(sp["start"][i]) + float(sp["stop"][i]))
               for i in range(3)]
        u0, u1 = list(mid), list(mid)
        u0[ax], u1[ax] = float(sp["start"][ax]), float(sp["stop"][ax])
        CSX.AddProbe("load_ut_{0}".format(sp["k"]), p_type=0,
                     weight=-1).AddBox(u0, u1)
        i0, i1 = list(sp["start"]), list(sp["stop"])
        i0[ax] = i1[ax] = mid[ax]
        CSX.AddProbe("load_it_{0}".format(sp["k"]), p_type=1, weight=1,
                     norm_dir=ax).AddBox(i0, i1)
    notes = [_ld_note(rec, t) for rec in recs]
    if t < 1.0:
        notes.append(
            "EMStudio: NOTE - the time step is {0:.3g} x openEMS's own "
            "({1:.4g} ps instead of {2:.4g} ps), because load '{3}' needs it "
            "to stay stable; NrTS was raised from {4} to {5} so the "
            "simulated time is kept, and the run takes about {6:.2g} x as "
            "long.".format(t, t * dt0 * 1e12, dt0 * 1e12, worst["label"],
                           int(nrts), nrts_run, 1.0 / t))
    if src == "measured":
        notes.append(
            "EMStudio: NOTE - the stability guard used the time step openEMS "
            "itself reported for this model ({0:.4g} ps): a dielectric under "
            "the smallest cells makes it larger than the air value the deck "
            "computes first, so the run was set up once more with it."
            .format(dt0 * 1e12))
    if not guard_on:
        notes.append("EMStudio: WARNING - the lumped-load stability guard is "
                     "OFF (EMSTUDIO_OPENEMS_LOAD_GUARD=off, a test hook)")
    for rec in recs:
        if rec["n0"] > 1:
            # MEASURED on a microstrip: a 3 kohm + 30 nH box spread over 3
            # cells read 9-27 % off as typed across the build's runs (its
            # interior nodes couple to the ground plane 0.254 mm below); 50
            # ohm over the same 3 cells read within 0.7 %. The read-out's own
            # check refuses the former.
            notes.append(
                "EMStudio: NOTE - load '{0}' spans {1} grid cells along its "
                "axis. openEMS spreads the element over them, and their "
                "interior grid nodes couple to whatever is near (a ground "
                "plane under a microstrip, the conductor beside it): for a "
                "high-impedance part that changes what the run models, and "
                "the per-load read-out then shows no number (its own check "
                "fails). A gap one grid cell long keeps the part lumped."
                .format(rec["label"], rec["n0"]))
        if rec["kind"] == "line" and rec["gap_lines"] > _LD_WIDE_GAP_LINES:
            notes.append(
                "EMStudio: NOTE - load '{0}' is a LINE across a gap {1} grid "
                "lines across. A line is a point element: the current "
                "crowds into one grid edge, and the rest of the gap stays an air "
                "capacitor beside it, so it is a different model from the "
                "part across the conductor's whole width (measured: up to "
                "0.033 apart in reflection coefficient for a parallel LC on a "
                "strip two cells wide). For a conductor two or more cells "
                "wide, draw a BOX across its whole width (Axis set to the "
                "load's direction); keep the line where the stability guard "
                "needs its headroom.".format(rec["label"], rec["gap_lines"]))
    for n in notes:
        print(_ld_ascii(n), flush=True)
    need = ";".join("{0}:{1:.9g}:{2:.9g}".format(r["name"], r["ratio_min"],
                                                 r["k_req"]) for r in recs)
    print("EMStudio: LOAD GUARD dt0={0:.9e} src={1} t={2:.9g} nrts={3} "
          "guard={4} need={5}".format(dt0, src, t, nrts_run,
                                      "on" if guard_on else "off", need),
          flush=True)
    info = {"version": 1, "dt0_s": dt0, "dt_source": src, "t": t,
            "nrts_asked": int(nrts), "nrts": nrts_run,
            "guard": "on" if guard_on else "off", "fmax_hz": float(fmax),
            "loads": recs, "notes": notes,
            "lines_mm": [l.tolist() for l in lines]}
    with open(os.path.join(sim_path, "loads_info.json"), "w") as fh:
        _json.dump(info, fh)
    return info


def _ld_post(sim_path, f, port, info):
    """After the run: each load's own V and I (its probes) and the power the
    excited port delivered, per frequency, to load_<k>.csv. Raw phasors —
    the runner's readout scales and checks them."""
    import numpy as _np
    from openEMS.ports import UI_data
    pin = 0.5 * _np.real(_np.ravel(port.uf_tot) * _np.conj(_np.ravel(port.if_tot)))
    for rec in info["loads"]:
        u = UI_data(["load_ut_{0}".format(rec["k"])], sim_path, f).ui_f_val[0]
        i = UI_data(["load_it_{0}".format(rec["k"])], sim_path, f).ui_f_val[0]
        _np.savetxt(os.path.join(sim_path, "{0}.csv".format(rec["name"])),
                    _np.column_stack([f, _np.real(u), _np.imag(u),
                                      _np.real(i), _np.imag(i), pin]),
                    delimiter=",", comments="",
                    header="freq_hz,re_v,im_v,re_i,im_i,p_in_w")
# <<< EMStudio openEMS lumped loads (deck block) <<<

_BLOCK_BEGIN = "# >>> EMStudio openEMS lumped loads (deck block) >>>"
_BLOCK_END = "# <<< EMStudio openEMS lumped loads (deck block) <<<"


def deck_block():
    """The source between the markers, read from THIS file (the preflight
    pattern): the deck runs exactly the code the FAST gate calls. Raises if
    the markers are missing — a deck without its guard would be the silent
    NaN this module exists to stop."""
    with open(os.path.splitext(os.path.abspath(__file__))[0] + ".py",
              encoding="utf-8") as fh:
        src = fh.read()
    try:
        start = src.index(_BLOCK_BEGIN)
        stop = src.index(_BLOCK_END, start)
    except ValueError:
        raise RuntimeError("emstudio/solvers/openems/lumped.py: the deck "
                           "block markers are missing — refusing to write a "
                           "deck with lumped loads but no stability guard")
    return src[start:stop + len(_BLOCK_END)].splitlines()


def parse_guard_line(line):
    """The deck's GUARD line as a dict, or None. ``need`` is a list of
    (property name, ratio, K): each load is stable while ratio >= K dt^2."""
    if not line.startswith(GUARD_PREFIX):
        return None
    out = {"need": []}
    for tok in line[len(GUARD_PREFIX):].split():
        key, _, val = tok.partition("=")
        if key == "need":
            for item in val.split(";"):
                if not item:
                    continue
                name, r, kk = item.split(":")
                out["need"].append((name, float(r), float(kk)))
        elif key in ("dt0", "t"):
            out[key] = float(val)
        elif key == "nrts":
            out[key] = int(val)
        else:
            out[key] = val
    return out


def guard_violations(guard, dt_actual):
    """The loads whose stability requirement the time step openEMS ACTUALLY
    uses breaks: [(name, ratio, needed)]. Empty when the guard is off (the
    gate hook: the NaN abort is then what is being tested)."""
    if not guard or guard.get("guard") == "off":
        return []
    out = []
    for name, ratio, kk in guard.get("need", ()):
        need = kk * float(dt_actual) ** 2
        # 1e-6: openEMS prints its step to six digits.
        if ratio < need * (1.0 - 1e-6):
            out.append((name, ratio, need))
    return out
