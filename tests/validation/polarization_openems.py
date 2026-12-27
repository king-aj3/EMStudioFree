# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: polarisation of the openEMS far field.

Two live FDTD runs, chosen because the answer to each is known before the
solver starts:

1. **A single-feed crossed dipole — circular, and of a KNOWN HAND.** Two strip
   dipoles share one feed gap. The one along X is cut short of resonance, so
   its current LEADS the feed voltage; the one along Y is cut long, so its
   current LAGS. Seen from +Z the field therefore turns from +X toward +Y — a
   right-hand screw along +Z — so the antenna radiates RIGHT-hand circular
   toward +Z and, the same rotation seen from behind, LEFT-hand toward -Z.
   Nothing about that depends on a sign convention inside the solver or inside
   EMStudio, which is the point: it pins the hand of everything the
   Polarisation tab draws.

2. **The tutorial patch — linear.** Equal right- and left-hand parts, each
   3.01 dB under the total, an axial ratio at the cap, and a cross-polar level
   far below the co-polar one in both principal cuts.

Both also check the bookkeeping: the components are written to a second file,
and their combined power must reproduce the gain pattern in the first.

Run:  freecadcmd tests/run_gate.py tests/validation/polarization_openems.py
Pass: exit 0 and 'POLARIZATION GATE PASSED'.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []

#: Crossed-dipole arms, mm (tip to tip). Tuned once against this gate's own
#: axial-ratio reading; see the module docstring for why SHORT is on X.
L_SHORT_X = float(os.environ.get("EMSTUDIO_POL_LX", "50.0"))
L_LONG_Y = float(os.environ.get("EMSTUDIO_POL_LY", "66.0"))
STRIP_W = 2.0
GAP = 2.0
F0 = 2.4e9


def check(name, ok, detail=""):
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


def _verdict():
    if FAILURES:
        print("POLARIZATION GATE FAILED: {0}".format(FAILURES))
        return 1
    print("POLARIZATION GATE PASSED")
    return 0


def make_crossed_dipole(doc):
    """The single-feed crossed dipole. Returns (analysis, solver)."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as analysis_mod
    from emstudio.objects import material as material_mod
    from emstudio.objects import ports as ports_mod
    from emstudio.objects import solver_objs

    hz = GAP / 2.0
    w2 = STRIP_W / 2.0
    arms = []
    # Upper terminal (z = +gap/2) carries the +X and +Y arms, the lower one
    # the -X and -Y arms: both dipoles see the SAME feed voltage, same sign.
    for name, corner, lx, ly in (
            ("ArmPX", (0.0, -w2, hz), L_SHORT_X / 2.0, STRIP_W),
            ("ArmPY", (-w2, 0.0, hz), STRIP_W, L_LONG_Y / 2.0),
            ("ArmNX", (-L_SHORT_X / 2.0, -w2, -hz), L_SHORT_X / 2.0, STRIP_W),
            ("ArmNY", (-w2, -L_LONG_Y / 2.0, -hz), STRIP_W, L_LONG_Y / 2.0)):
        o = doc.addObject("Part::Feature", name)
        o.Shape = Part.makePlane(lx, ly, FreeCAD.Vector(*corner))
        arms.append(o)
    feed = doc.addObject("Part::Feature", "FeedLine")
    feed.Shape = Part.makeLine(FreeCAD.Vector(0, 0, -hz), FreeCAD.Vector(0, 0, hz))

    ana = analysis_mod.makeAnalysis(doc)
    ana.FrequencyStart = "1.4 GHz"
    ana.FrequencyStop = "3.4 GHz"
    ana.FrequencyPoints = 201
    metal = material_mod.makeMaterial(doc, ana, name="ArmsPEC",
                                      category="Metal (PEC)")
    metal.References = [(a, "") for a in arms]
    metal.Priority = 10
    port = ports_mod.makeLumpedPort(doc, ana, name="FeedPort", direction="+Z")
    port.References = [(feed, "Edge1")]
    solver = solver_objs.makeSolverOpenEMS(doc, ana)
    # Three patterns from the one recording; the reported one is the middle,
    # 2.4 GHz. (One pattern would be taken at the best match instead, which
    # is not where a crossed dipole is circular.) All three land on sweep
    # samples: 1.4-3.4 GHz in 201 points is a 10 MHz step.
    solver.PatternFrequencies = 3
    solver.PatternFreqStart = "2.3 GHz"
    solver.PatternFreqStop = "2.5 GHz"
    doc.recompute()
    return ana, solver


def _at(np, ff, theta_deg, phi_deg=0.0):
    i = int(np.argmin(np.abs(ff.theta - theta_deg)))
    j = int(np.argmin(np.abs(ff.phi - phi_deg)))
    return i, j


def _bookkeeping(np, ff, tag):
    """The component file must be THIS pattern's, on THIS pattern's scale."""
    check("{0}: the run carries field components".format(tag),
          ff is not None and ff.has_polarization)
    if ff is None or not ff.has_polarization:
        return False
    total = 10.0 * np.log10(np.maximum(
        np.abs(ff.e_theta) ** 2 + np.abs(ff.e_phi) ** 2, 1e-30))
    live = ff.gain > ff.gain.max() - 30.0       # away from the clipped nulls
    worst = float(np.max(np.abs(total[live] - ff.gain[live])))
    check("{0}: |E_theta|^2 + |E_phi|^2 reproduces the gain pattern over "
          "{1} directions (two files, one scale)".format(tag, int(live.sum())),
          worst < 0.01 and int(live.sum()) > 500,
          "worst {0:.4f} dB".format(worst))
    return True


def circular_checks(np, FreeCAD, openems):
    doc = FreeCAD.newDocument("pol_crossed")
    ana, solver = make_crossed_dipole(doc)
    result = openems.run(ana, solver)
    ff = getattr(result, "farfield", None)
    print("crossed dipole: {0:.0f} x {1:.0f} mm, run {2:.1f} s".format(
        L_SHORT_X, L_LONG_Y, result.meta.get("duration_s", -1)))
    if not _bookkeeping(np, ff, "crossed dipole"):
        return
    check("pattern is at the asked 2.4 GHz", abs(ff.freq - F0) < 0.02e9,
          "{0:.4f} GHz".format(ff.freq / 1e9))
    rh, lh = ff.component_gain("rhcp"), ff.component_gain("lhcp")
    ar = ff.axial_ratio_db()
    up, dn = _at(np, ff, 0.0), _at(np, ff, 180.0)
    print("  +Z: RHCP {0:.2f} LHCP {1:.2f} dBic, AR {2:.2f} dB".format(
        rh[up], lh[up], ar[up]))
    print("  -Z: RHCP {0:.2f} LHCP {1:.2f} dBic, AR {2:.2f} dB".format(
        rh[dn], lh[dn], ar[dn]))
    check("toward +Z the field is RIGHT-hand (short arm on X leads, long arm "
          "on Y lags)", rh[up] - lh[up] > 10.0 and ff.sense(*up) == "right-hand",
          "RHCP is {0:.1f} dB above LHCP".format(rh[up] - lh[up]))
    check("toward -Z the same rotation is LEFT-hand",
          lh[dn] - rh[dn] > 10.0 and ff.sense(*dn) == "left-hand",
          "LHCP is {0:.1f} dB above RHCP".format(lh[dn] - rh[dn]))
    check("axial ratio on both axes is circular-class (<= 3 dB)",
          ar[up] <= 3.0 and ar[dn] <= 3.0,
          "{0:.2f} / {1:.2f} dB".format(ar[up], ar[dn]))
    check("the two axes mirror each other (a planar antenna in free space)",
          abs(rh[up] - lh[dn]) < 0.3 and abs(ar[up] - ar[dn]) < 0.5,
          "RHCP(+Z) {0:.2f} vs LHCP(-Z) {1:.2f} dBic".format(rh[up], lh[dn]))
    # In the plane of the arms the field has no component along Z, so it is
    # LINEAR there: the axial ratio must climb from circular to the cap
    # somewhere between the axis and the horizon. A constant array would not.
    side = _at(np, ff, 90.0, 45.0)
    check("in the plane of the arms the field is linear (axial ratio >= 20 dB)",
          ar[side] >= 20.0, "{0:.1f} dB".format(ar[side]))
    co, cross, label = ff.co_cross()
    i, j = np.unravel_index(int(np.argmax(ff.gain)), ff.gain.shape)
    want = "co-polar = RHCP" if ff.theta[i] < 90.0 else "co-polar = LHCP"
    check("co/cross-polar picks the hand radiated at the peak",
          label == want, "{0} (peak at theta {1:.0f})".format(label, ff.theta[i]))


def linear_checks(np, FreeCAD, openems):
    from emstudio.post.farfield import AXIAL_RATIO_CAP_DB
    from emstudio.templates import patch

    doc = FreeCAD.newDocument("pol_patch")
    ana = patch.makePatch(doc)
    solver = [o for o in ana.Group
              if getattr(o, "EMStudioType", "") == "EMStudio::SolverOpenEMS"][0]
    result = openems.run(ana, solver)
    ff = getattr(result, "farfield", None)
    if not _bookkeeping(np, ff, "patch"):
        return
    rh, lh = ff.component_gain("rhcp"), ff.component_gain("lhcp")
    ar = ff.axial_ratio_db()
    g, th, ph = ff.peak()
    i, j = np.unravel_index(int(np.argmax(ff.gain)), ff.gain.shape)
    print("  patch peak {0:.2f} dBi at theta {1:.0f}: RHCP {2:.2f} LHCP {3:.2f} "
          "dBic, AR {4:.1f} dB".format(g, th, rh[i, j], lh[i, j], ar[i, j]))
    check("a linear patch splits evenly: RHCP = LHCP within 0.2 dB at the peak",
          abs(rh[i, j] - lh[i, j]) < 0.2,
          "{0:.3f} dB apart".format(abs(rh[i, j] - lh[i, j])))
    check("...and each hand is 3.01 dB under the total",
          abs((g - rh[i, j]) - 3.0103) < 0.15,
          "{0:.3f} dB under".format(g - rh[i, j]))
    check("axial ratio at the peak is linear-class (>= 30 dB)",
          ar[i, j] >= 30.0, "{0:.1f} dB (cap {1:.0f})".format(
              ar[i, j], AXIAL_RATIO_CAP_DB))
    co, cross, label = ff.co_cross()
    check("co-polar reference is linear, along the feed axis (X)",
          label.startswith("co-polar = linear, Ludwig-3")
          and (label.endswith(" 0 deg from +X") or label.endswith(" 180 deg from +X")
               or label.endswith(" 179 deg from +X") or label.endswith(" 1 deg from +X")),
          label)
    worst = -1e9
    for phi_deg in (0.0, 90.0, 180.0, 270.0):
        jj = int(np.argmin(np.abs(ff.phi - phi_deg)))
        sel = ff.theta <= 30.0
        worst = max(worst, float(np.max(cross[sel, jj] - co[sel, jj])))
    check("cross-polar is >= 15 dB under co-polar within 30 deg of boresight, "
          "both principal planes", worst <= -15.0,
          "worst {0:.1f} dB".format(worst))


def main():
    from emstudio.setup.solvers import find_openems_python

    if find_openems_python() is None:
        # A direct run must fail loudly; skipping is the battery's job
        # (run_battery.SOLVER_REQS). See patch_openems.py.
        raise SystemExit(
            "openEMS is required for this gate and was not found -- set "
            "EMSTUDIO_OPENEMS_PYTHON, or install openEMS with its venv beside "
            "the binary.")
    import FreeCAD
    import numpy as np

    from emstudio.solvers import openems

    circular_checks(np, FreeCAD, openems)
    if not os.environ.get("EMSTUDIO_POL_ONLY_CIRCULAR"):
        linear_checks(np, FreeCAD, openems)
    return _verdict()


_UNDER_PYTEST = "pytest" in sys.modules
_UNDER_FREECAD = "FreeCAD" in sys.modules
if (__name__ == "__main__") or (_UNDER_FREECAD and not _UNDER_PYTEST):
    # freecadcmd exits 0 on uncaught exceptions — convert EVERY failure into
    # SystemExit, which does propagate a non-zero exit code.
    try:
        rc = main()
    except SystemExit:
        raise
    except BaseException as exc:
        import traceback
        traceback.print_exc()
        raise SystemExit("validation failed: {0}".format(exc))
    if rc != 0:
        raise SystemExit("polarization validation failed")
    sys.exit(0)
