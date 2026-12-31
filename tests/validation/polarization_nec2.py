# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: polarisation of the NEC-2 far field.

The RP block prints E(theta) and E(phi), magnitude and phase, on every row;
the pattern parsers used to keep the total-gain column only. This gate solves
three antennas whose polarisation is known before the engine starts:

1. **A turnstile — circular, of a KNOWN HAND.** Two identical half-wave
   dipoles at right angles, each with its own feed, the one along Y driven a
   quarter cycle LATE (PhaseDeg -90). Identical dipoles at right angles do not
   couple, so their currents stand in the same quadrature as their voltages:
   the field toward +Z turns from +X to +Y, a right-hand screw along +Z.
   RIGHT-hand circular toward +Z, LEFT-hand toward -Z — from the drive phases
   alone, with no reference to the engine's own SENSE column. Solved twice:
   as drawn here, and by executing tutorial 41's own pasted block out of
   docs/TUTORIALS.md.
2. **The same turnstile with the phase reversed** must swap hands. A parser
   that returned a constant would pass (1) by luck half the time.
3. **One dipole alone — linear.** Equal hands, 3.01 dB under the total.

Each also checks that the field columns, on ONE scale for the whole pattern,
reproduce the gain column the pattern was built from.

Needs FreeCAD and a NEC-2 engine (nec2c or nec2++).
Run:  freecadcmd tests/run_gate.py tests/validation/polarization_nec2.py
Pass: exit 0 and 'POLARIZATION NEC2 GATE PASSED'.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []

C0 = 299792458.0
F0 = 300e6
HALF_LEN_FRAC = 0.2389          # the co-site template's resonant half length
#: The two dipoles cannot share a point (their feed segments would be one
#: junction), so they sit this far apart along Z, either side of the origin.
#: lambda/200: a 1.8 degree path difference, and the whole of the 0.27 dB
#: axial ratio this gate reads (measured 2026-12-27: lambda/2000 -> 0.03 dB,
#: lambda/50 -> 1.09 dB). Tutorial 41 quotes all three.
Z_SPLIT_FRAC = 0.005


def check(name, ok, detail=""):
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


def make_turnstile(doc, phase_y_deg, with_y=True, z_off_mm=0.0):
    """Crossed half-wave dipoles on X and Y. Returns (analysis, solver).

    ``z_off_mm`` lifts the whole antenna up the Z axis (the phase-sense
    check at the end of main needs a source that is NOT at the origin)."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as analysis_mod
    from emstudio.objects import material as material_mod
    from emstudio.objects import ports as ports_mod
    from emstudio.objects import solver_objs

    lam = C0 / F0 * 1000.0
    half = HALF_LEN_FRAC * lam
    dz = Z_SPLIT_FRAC * lam / 2.0
    wx = doc.addObject("Part::Feature", "DipoleX")
    wx.Shape = Part.makeLine(FreeCAD.Vector(-half, 0, dz + z_off_mm),
                             FreeCAD.Vector(half, 0, dz + z_off_mm))
    wires = [wx]
    if with_y:
        wy = doc.addObject("Part::Feature", "DipoleY")
        wy.Shape = Part.makeLine(FreeCAD.Vector(0, -half, -dz + z_off_mm),
                                 FreeCAD.Vector(0, half, -dz + z_off_mm))
        wires.append(wy)

    ana = analysis_mod.makeAnalysis(doc)
    ana.FrequencyStart = "{0} MHz".format(F0 / 1e6)
    ana.FrequencyStop = "{0} MHz".format(F0 / 1e6)
    ana.FrequencyPoints = 1
    mat = material_mod.makeMaterial(doc, ana, name="WiresPEC",
                                    category="Metal (PEC)")
    mat.References = [(w, "Edge1") for w in wires]
    mat.WireRadius = "0.5 mm"
    px = ports_mod.makeLumpedPort(doc, ana, name="FeedX", direction="+X")
    px.References = [(wx, "Edge1")]
    if with_y:
        py = ports_mod.makeLumpedPort(doc, ana, name="FeedY", direction="+Y")
        py.References = [(wy, "Edge1")]
        py.PhaseDeg = float(phase_y_deg)
    solver = solver_objs.makeSolverNEC2(doc, ana)
    doc.recompute()
    return ana, solver


def _at(np, ff, theta_deg, phi_deg=0.0):
    return (int(np.argmin(np.abs(ff.theta - theta_deg))),
            int(np.argmin(np.abs(ff.phi - phi_deg))))


def _bookkeeping(np, ff, tag):
    check("{0}: the pattern carries field components".format(tag),
          ff is not None and ff.has_polarization)
    if ff is None or not ff.has_polarization:
        return False
    total = 10.0 * np.log10(np.maximum(
        np.abs(ff.e_theta) ** 2 + np.abs(ff.e_phi) ** 2, 1e-30))
    live = ff.gain > ff.gain.max() - 20.0
    worst = float(np.max(np.abs(total[live] - ff.gain[live])))
    # The gain column is printed to 0.01 dB and the fields to five figures.
    check("{0}: the field columns, on ONE scale, reproduce the gain column "
          "over {1} directions".format(tag, int(live.sum())),
          worst < 0.03 and int(live.sum()) > 100,
          "worst {0:.4f} dB".format(worst))
    return True


_DOC = os.path.join(_ROOT, "docs", "TUTORIALS.md")


def _tutorial_block():
    """The python tutorial 41 tells the reader to paste, as written."""
    import re

    with open(_DOC, encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r"<!-- tutorial-41-turnstile -->\s*```python\n(.*?)```\s*"
                  r"<!-- /tutorial-41-turnstile -->", text, re.S)
    return m.group(1) if m else None


def _solve_tutorial(FreeCAD, nec2):
    """Run the tutorial's OWN block in a fresh document and solve what it made.

    The block is executed as the reader's console would execute it — nothing
    substituted — so the table beside it is checked against the antenna the
    words actually build, not against this file's copy of it.
    """
    block = _tutorial_block()
    check("docs/TUTORIALS.md carries the tutorial-41-turnstile block",
          bool(block) and "PHASE_Y = -90.0" in block)
    if not block:
        return None
    FreeCAD.setActiveDocument(FreeCAD.newDocument("pol_nec_tutorial").Name)
    ns = {}
    exec(compile(block, "tutorial-41-turnstile", "exec"), ns)
    result = nec2.run(ns["ana"], ns["solver"])
    return getattr(result, "farfield", None)


def _solve(FreeCAD, nec2, name, phase_y_deg, with_y=True):
    doc = FreeCAD.newDocument(name)
    ana, solver = make_turnstile(doc, phase_y_deg, with_y=with_y)
    result = nec2.run(ana, solver)
    return getattr(result, "farfield", None)


def main():
    from emstudio.setup.solvers import find_backend

    if not getattr(find_backend("nec2"), "found", False):
        # A direct run must fail loudly; skipping is the battery's job.
        raise SystemExit("a NEC-2 engine (nec2c or nec2++) is required for "
                         "this gate and was not found.")
    import FreeCAD
    import numpy as np

    from emstudio.solvers import nec2

    # --- 1. Y a quarter cycle LATE: right-hand toward +Z -------------------
    ff = _solve(FreeCAD, nec2, "pol_nec_rh", -90.0)
    if _bookkeeping(np, ff, "turnstile, Y late"):
        rh, lh = ff.component_gain("rhcp"), ff.component_gain("lhcp")
        ar = ff.axial_ratio_db()
        up, dn = _at(np, ff, 0.0), _at(np, ff, 180.0)
        print("  +Z: RHCP {0:.2f} LHCP {1:.2f} dBic, AR {2:.2f} dB".format(
            rh[up], lh[up], ar[up]))
        print("  -Z: RHCP {0:.2f} LHCP {1:.2f} dBic, AR {2:.2f} dB".format(
            rh[dn], lh[dn], ar[dn]))
        check("Y driven a quarter cycle late: RIGHT-hand toward +Z",
              rh[up] - lh[up] > 20.0 and ff.sense(*up) == "right-hand",
              "RHCP is {0:.1f} dB above LHCP".format(rh[up] - lh[up]))
        check("...and LEFT-hand toward -Z",
              lh[dn] - rh[dn] > 20.0 and ff.sense(*dn) == "left-hand",
              "LHCP is {0:.1f} dB above RHCP".format(lh[dn] - rh[dn]))
        check("axial ratio on both axes <= 1 dB (equal dipoles in exact "
              "quadrature)", ar[up] <= 1.0 and ar[dn] <= 1.0,
              "{0:.2f} / {1:.2f} dB".format(ar[up], ar[dn]))
        check("RHCP toward +Z carries the whole of a dipole's 2.1 dBi "
              "(two dipoles, twice the power, the same peak gain)",
              abs(rh[up] - 2.13) < 0.25, "{0:.2f} dBic".format(rh[up]))
        side = _at(np, ff, 90.0, 45.0)
        check("in the plane of the wires the field is linear (axial ratio "
              ">= 20 dB)", ar[side] >= 20.0, "{0:.1f} dB".format(ar[side]))
        rh_up_1, ar_up_1 = float(rh[up]), float(ar[up])
    else:
        rh_up_1 = ar_up_1 = float("nan")

    # --- 1b. the tutorial's own pasted block gives the same antenna --------
    ff = _solve_tutorial(FreeCAD, nec2)
    if ff is not None and _bookkeeping(np, ff, "tutorial 41's block"):
        rh, lh = ff.component_gain("rhcp"), ff.component_gain("lhcp")
        ar = ff.axial_ratio_db()
        up, dn = _at(np, ff, 0.0), _at(np, ff, 180.0)
        check("tutorial 41's block: right-hand up, left-hand down, more than "
              "20 dB between the hands",
              rh[up] - lh[up] > 20.0 and lh[dn] - rh[dn] > 20.0
              and ff.sense(*up) == "right-hand",
              "+Z RHCP {0:.2f} LHCP {1:.2f}; -Z LHCP {2:.2f} RHCP {3:.2f} "
              "dBic".format(rh[up], lh[up], lh[dn], rh[dn]))
        check("tutorial 41's block: RHCP 1.88-2.38 dBic toward +Z and an "
              "axial ratio of at most 1 dB on both axes",
              1.88 <= rh[up] <= 2.38 and ar[up] <= 1.0 and ar[dn] <= 1.0,
              "{0:.2f} dBic, {1:.2f} / {2:.2f} dB".format(rh[up], ar[up], ar[dn]))
        check("tutorial 41's block is the antenna this gate drew itself "
              "(RHCP within 0.02 dB, axial ratio within 0.05 dB)",
              abs(rh[up] - rh_up_1) < 0.02 and abs(ar[up] - ar_up_1) < 0.05,
              "{0:.3f} vs {1:.3f} dBic".format(rh[up], rh_up_1))

    # --- 2. Y a quarter cycle EARLY: the hands swap ------------------------
    ff = _solve(FreeCAD, nec2, "pol_nec_lh", +90.0)
    if _bookkeeping(np, ff, "turnstile, Y early"):
        rh, lh = ff.component_gain("rhcp"), ff.component_gain("lhcp")
        ar = ff.axial_ratio_db()
        up = _at(np, ff, 0.0)
        check("Y driven a quarter cycle EARLY: LEFT-hand toward +Z",
              lh[up] - rh[up] > 20.0 and ff.sense(*up) == "left-hand",
              "LHCP is {0:.1f} dB above RHCP".format(lh[up] - rh[up]))
        check("...a mirror image of the first run (same gain, same axial "
              "ratio)", abs(lh[up] - rh_up_1) < 0.05
              and abs(ar[up] - ar_up_1) < 0.05,
              "LHCP {0:.2f} vs RHCP {1:.2f} dBic".format(lh[up], rh_up_1))
        co, cross, label = ff.co_cross()
        i, j = np.unravel_index(int(np.argmax(ff.gain)), ff.gain.shape)
        want = "co-polar = LHCP" if ff.theta[i] < 90.0 else "co-polar = RHCP"
        check("co/cross-polar picks the hand radiated at the peak",
              label == want, "{0} (peak at theta {1:.0f})".format(
                  label, ff.theta[i]))

    # --- 3. one dipole: linear ---------------------------------------------
    from emstudio.post.farfield import AXIAL_RATIO_CAP_DB

    ff = _solve(FreeCAD, nec2, "pol_nec_lin", 0.0, with_y=False)
    if _bookkeeping(np, ff, "one dipole"):
        rh, lh = ff.component_gain("rhcp"), ff.component_gain("lhcp")
        ar = ff.axial_ratio_db()
        up = _at(np, ff, 0.0)
        check("one dipole splits evenly between the hands, each 3.01 dB "
              "under its total",
              abs(rh[up] - lh[up]) < 0.02
              and abs(ff.gain[up] - rh[up] - 3.0103) < 0.03,
              "RHCP {0:.2f} LHCP {1:.2f} dBic, total {2:.2f} dBi".format(
                  rh[up], lh[up], ff.gain[up]))
        check("...and reads linear (axial ratio >= 35 dB)", ar[up] >= 35.0,
              "{0:.1f} dB (cap {1:.0f})".format(ar[up], AXIAL_RATIO_CAP_DB))
        # An X dipole is uniform round the YZ plane; put the peak on +Z so
        # the reference is the +Z rule's, whichever sample argmax preferred.
        ff.gain[up[0], :] += 1e-6
        co, cross, label = ff.co_cross()
        princ = [int(np.argmin(np.abs(ff.phi - p))) for p in (0.0, 90.0, 180.0, 270.0)]
        sel = np.flatnonzero(ff.theta <= 30.0)
        worst = float(np.max(cross[np.ix_(sel, princ)] - co[np.ix_(sel, princ)]))
        check("...Ludwig-3 along X, with no cross-polar in either principal "
              "plane within 30 deg of +Z",
              label in ("co-polar = linear, Ludwig-3, 0 deg from +X",
                        "co-polar = linear, Ludwig-3, 180 deg from +X")
              and worst <= -30.0, "{0}; worst {1:.1f} dB".format(label, worst))

    # -- the SENSE of NEC-2's far-field phase ----------------------------------
    # The Dish Feed tab tells a builder where to put the dish's focus: the
    # feed's phase centre, found from how the far field's phase bends across
    # the dish (emstudio/post/dishfeed.py). That stands on the solver's phase
    # sense, and a solver with the other sense would put the focus the same
    # distance on the WRONG side of the origin with every efficiency right.
    # openEMS's is pinned by a pipe feed (circ_waveguide_port_openems 5e);
    # this pins NEC-2's with a source whose position is not in doubt.
    from emstudio.post import dishfeed

    doc = FreeCAD.newDocument("pol_nec_offset")
    ana, solver = make_turnstile(doc, 0.0, with_y=False, z_off_mm=250.0)
    ff_off = getattr(nec2.run(ana, solver), "farfield", None)
    want = 0.250 + Z_SPLIT_FRAC * (C0 / F0) / 2.0
    try:
        got = dishfeed.phase_centre(ff_off, 0.45, axis="+z")[0]
        detail = "%.1f mm (drawn at %.1f)" % (1e3 * got, 1e3 * want)
    except Exception as exc:                                    # noqa: BLE001
        got, detail = float("nan"), str(exc)[:120]
    check("a dipole drawn 250 mm up the Z axis is found there, on the +Z "
          "side, by the dish-feed phase-centre search (NEC-2's far-field "
          "phase has the sense the Dish Feed tab assumes)",
          abs(got - want) < 0.005, detail)

    if FAILURES:
        print("POLARIZATION NEC2 GATE FAILED: {0}".format(FAILURES))
        return 1
    print("POLARIZATION NEC2 GATE PASSED")
    return 0


_UNDER_PYTEST = "pytest" in sys.modules
_UNDER_FREECAD = "FreeCAD" in sys.modules
if (__name__ == "__main__") or (_UNDER_FREECAD and not _UNDER_PYTEST):
    try:
        rc = main()
    except SystemExit:
        raise
    except BaseException as exc:
        import traceback
        traceback.print_exc()
        raise SystemExit("validation failed: {0}".format(exc))
    if rc != 0:
        raise SystemExit("polarization-nec2 validation failed")
    sys.exit(0)
