# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: the 868 MHz quarter-wave ground-plane antenna of tutorial 40.

WHY IT EXISTS. Tutorial 40 (docs/TUTORIALS.md) was written for a FreeCAD-forum
user who wanted LoRa 868 MHz antennas, and it makes three claims a reader can
check: the drawing it gives resonates in the EU 868 band with a feed-point
resistance near 50 ohm; flat radials would give about half that; and a first
cut at a full quarter wavelength lands low by the amount the tuning rule
(length scales as 1/frequency) then corrects. A tutorial's numbers rot the day
the writer's segmentation changes, so every figure it quotes is asserted here.

THE DRAWING IS THE TUTORIAL'S OWN. Part 1 does not rebuild the geometry from
this file's idea of it: it reads the python block between the two
``tutorial-40-geometry`` markers in docs/TUTORIALS.md and executes THAT in a
new document, so the text a reader pastes into the FreeCAD console is the text
this gate solved. The material and port are then made the way the GUI
commands make them (``_selection_references``: a tree selection is a whole
object, a click in the 3-D view is one edge), and the solver is left at its
defaults, as the tutorial leaves it.

PHYSICS REFERENCES (what the windows are set against, not this project's own
numbers):
* A quarter-wave monopole over a perfect ground is 36.5 ohm (half the dipole's
  73; Balanis, Antenna Theory, ch. 4). Radials are not a perfect ground: four
  horizontal quarter-wave radials leave the feed lower, in the low-to-mid
  20s of ohms, and bending them down raises it — at about 45 degrees it
  passes through 50 ohm, which is why the ground-plane antenna is built that
  way (ARRL Antenna Book, the ground-plane antenna). The bent-down limit, 90
  degrees, is a vertical half-wave dipole, 73 ohm.
* With the radials bent down the pattern is close to a dipole's: peak near
  the horizon, omnidirectional in azimuth, gain close to 2.15 dBi.

Reference run 2026-12-19, nec2c 1.3.1, FreeCAD 0.21.2 (Linux). The windows
allow about 2 % in frequency and 10 % in resistance for another NEC-2 engine
(nec2++ on Windows) or version.

MUTANTS RUN 2026-12-19 (each failed the gate; the baseline passed): the
tutorial's block with L = 80.0, with the feed edge L / 6 long, with the
radials at 30 degrees, and with Radial3 started 3 mm up the radiator (NEC-2
leaves it loose; the junction note appears); the writer's thin-wire cap at 4
radii where it is 8; the NEC-2 solver's default at 20 segments per wavelength.

Run:  freecadcmd tests/run_gate.py tests/validation/groundplane_868_nec2.py
Pass: exit 0 and 'GROUNDPLANE 868 GATE PASSED'.
"""

import math
import os
import re
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

_DOC = os.path.join(_ROOT, "docs", "TUTORIALS.md")

#: The design frequency: the centre of the EU 868 MHz SRD band's LoRaWAN
#: channels (868.1 / 868.3 / 868.5 MHz), inside 863-870 MHz.
F0_HZ = 868.0e6
BAND_HZ = (863.0e6, 870.0e6)

#: The sweep the tutorial tells the reader to set (step 5): 1 MHz steps, wide
#: enough to hold the first cut's resonance (~792 MHz) and the flat-radial
#: one (~936 MHz) as well as the tuned antenna's.
SWEEP = (780.0e6, 960.0e6, 181)

FAILURES = []


def check(name, ok, detail=""):
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


def _verdict():
    if FAILURES:
        print("GROUNDPLANE 868 GATE FAILED: {0}".format(FAILURES))
        return 1
    print("GROUNDPLANE 868 GATE PASSED")
    return 0


def _tutorial_block():
    """The python the tutorial tells the reader to paste, as written."""
    with open(_DOC, encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r"<!-- tutorial-40-geometry -->\s*```python\n(.*?)```\s*"
                  r"<!-- /tutorial-40-geometry -->", text, re.S)
    return m.group(1) if m else None


def _feed_mm(length_mm):
    """The block's feed-edge rule: ``L / int(L / 8)``.

    EMStudio does not cut a wire into segments shorter than 8 wire radii
    (writer.THIN_WIRE_MIN_SEG_RADII), 8 mm at the default 1 mm radius, and at
    these frequencies that cap, not SegmentsPerWavelength, sets the count:
    a wire of length L gets int(L / 8) segments. A feed edge L / n long, n =
    int(L / 8), then leaves the rest of the radiator exactly n - 1 segments
    of the same length, and each radial n.
    """
    return length_mm / int(length_mm / 8.0)


def _draw(doc, length_mm, droop_deg, feed_mm=None):
    """The same six-point drawing at another length or radial angle.

    Used ONLY for the two comparison runs (flat radials, the untuned first
    cut). The tuned antenna comes from the tutorial's own block; part 1 also
    requires this function to reproduce that block's coordinates, so the
    comparisons cannot drift onto a different construction.
    """
    import FreeCAD
    import Part

    feed = _feed_mm(length_mm) if feed_mm is None else feed_mm
    d = math.radians(droop_deg)
    out = length_mm * math.cos(d)
    down = -length_mm * math.sin(d)
    pts = {"Radiator": [(0, 0, 0), (0, 0, feed), (0, 0, length_mm)],
           "Radial1": [(0, 0, 0), (out, 0, down)],
           "Radial2": [(0, 0, 0), (0, out, down)],
           "Radial3": [(0, 0, 0), (-out, 0, down)],
           "Radial4": [(0, 0, 0), (0, -out, down)]}
    for name, p in pts.items():
        doc.addObject("Part::Feature", name).Shape = Part.makePolygon(
            [FreeCAD.Vector(*q) for q in p])
    doc.recompute()


def _analysis(doc, radius_mm=None):
    """Material, port and solver as the tutorial's GUI steps make them."""
    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO

    names = ["Radiator", "Radial1", "Radial2", "Radial3", "Radial4"]
    objs = [doc.getObject(n) for n in names]
    ana = A.makeAnalysis(doc)
    ana.FrequencyStart = "{0!r} Hz".format(SWEEP[0])
    ana.FrequencyStop = "{0!r} Hz".format(SWEEP[1])
    ana.FrequencyPoints = SWEEP[2]
    # Step 3: the five objects selected in the TREE -> whole-object references
    # (commands._selection_references gives ("",) for an object with no
    # sub-element picked). WireRadius is left at the command's default.
    mat = M.makeMaterial(doc, ana, references=[(o, ("",)) for o in objs])
    if radius_mm is not None:
        mat.WireRadius = "{0!r} mm".format(radius_mm)
    # Step 4: one click on the radiator's short bottom edge in the 3-D view.
    port = P.makeLumpedPort(doc, ana, references=[(objs[0], ("Edge1",))])
    sol = SO.makeSolverNEC2(doc, ana)
    doc.recompute()
    return ana, sol, mat, port, objs


def _vertices(obj):
    return [(round(v.X, 3), round(v.Y, 3), round(v.Z, 3))
            for v in obj.Shape.Vertexes]


def _gw_cards(workdir):
    cards = []
    with open(os.path.join(workdir, "case.nec")) as fh:
        for line in fh:
            if line.startswith("GW"):
                f = line[2:].replace(",", " ").split()
                cards.append((int(f[0]), int(f[1]),
                              tuple(float(x) for x in f[2:8]), float(f[8])))
            elif line.startswith("EX"):
                cards.append(("EX",) + tuple(
                    line[2:].replace(",", " ").split()[:3]))
    return cards


def _deck_checks(tag, res, seg_mm):
    """The deck facts every run here must share with the tutorial's own.

    Parts 2 to 4 once checked only their results: a comparison run whose
    source had slid off the junction, or whose radials NEC-2 had left loose,
    would have quoted a number for a different antenna.
    """
    cards = _gw_cards(res.meta.get("workdir", ""))
    gws = [c for c in cards if c[0] != "EX"]
    ex = [c for c in cards if c[0] == "EX"]
    ok_n = len(gws) == 6
    check(tag + ": five wires in six GW cards", ok_n, "{0}".format(len(gws)))
    if not ok_n:
        return None
    seg = [math.dist(c[2][:3], c[2][3:]) / c[1] * 1e3 for c in gws]
    check(tag + ": the feed edge is ONE segment standing on the junction, "
          "and the source is on it",
          gws[0][1] == 1 and gws[0][2][:3] == (0.0, 0.0, 0.0)
          and len(ex) == 1 and ex[0][2:4] == ("1", "1"),
          "{0} segment(s), EX {1}".format(gws[0][1], ex))
    if seg_mm is not None:
        check(tag + ": every segment is the same {0:.2f} mm".format(seg_mm),
              max(seg) - min(seg) < 0.02 and abs(seg[0] - seg_mm) < 0.01,
              "{0:.3f}-{1:.3f} mm".format(min(seg), max(seg)))
    check(tag + ": the radials start at the junction, the radiator on the "
          "feed edge", all(c[2][:3] == (0.0, 0.0, 0.0) for c in gws[2:])
          and gws[1][2][:3] == gws[0][2][3:])
    notes = res.meta.get("notes") or []
    check(tag + ": no junction or placement note", not notes,
          repr(notes)[:200])
    return gws, seg


def _s11_at(result, f_hz):
    import numpy as np
    i = int(np.argmin(np.abs(np.asarray(result.freq, dtype=float) - f_hz)))
    return float(result.s11_db()[i])


def main():
    import FreeCAD

    import numpy as np

    from emstudio.solvers import nec2

    # ------------------------------------------------------------------
    # 1. The tutorial's own drawing, solved as its steps set it up.
    # ------------------------------------------------------------------
    print("1. tutorial 40's drawing, as pasted")
    block = _tutorial_block()
    check("docs/TUTORIALS.md carries the tutorial-40-geometry block",
          bool(block))
    if not block:
        return _verdict()

    doc = FreeCAD.newDocument("gp868_tutorial")
    FreeCAD.setActiveDocument(doc.Name)
    exec(compile(block, "tutorial-40-geometry", "exec"), {})
    doc = FreeCAD.ActiveDocument
    ana, sol, mat, port, objs = _analysis(doc)

    check("the block draws the five wires the steps name",
          all(o is not None for o in objs),
          ", ".join(o.Name for o in objs if o is not None))
    length = max(v[2] for v in _vertices(objs[0]))
    check("the radiator is 78.5 mm tall, as the tutorial's table says",
          abs(length - 78.5) < 1e-6, "{0:.3f} mm".format(length))
    check("the radiator is two edges: the feed edge, then the rest",
          len(objs[0].Shape.Edges) == 2,
          "{0} edges".format(len(objs[0].Shape.Edges)))
    tips = [_vertices(o)[-1] for o in objs[1:]]
    d = round(78.5 * 0.70711, 3)
    check("the four radials run 55.508 mm out and 55.508 mm down (45 degrees)",
          sorted(tips) == sorted([(d, 0, -d), (0, d, -d), (-d, 0, -d),
                                  (0, -d, -d)]), repr(tips[0]))
    check("the default wire radius is the 1 mm the tutorial states",
          abs(float(mat.WireRadius.getValueAs("mm")) - 1.0) < 1e-9,
          str(mat.WireRadius))
    check("the default NEC-2 solver is 40 segments per wavelength, no ground",
          int(sol.SegmentsPerWavelength) == 40
          and str(sol.GroundType).startswith("None"),
          "{0}, {1}".format(sol.SegmentsPerWavelength, sol.GroundType))

    res = nec2.run(ana, sol)
    deck = _deck_checks("tutorial", res, 8.722)
    if deck:
        gws, seg = deck
        check("the segments are at NEC-2's 8-radius thin-wire guideline or "
              "over it", min(seg) >= 8.0 * gws[0][3] * 1e3,
              "{0:.2f} radii".format(min(seg) / (gws[0][3] * 1e3)))
        check("the block's feed edge is this gate's rule, L / int(L / 8)",
              abs(_feed_mm(78.5) - 78.5 / 9.0) < 1e-12
              and abs(gws[0][2][5] * 1e3 - _feed_mm(78.5)) < 1e-3,
              "{0:.4f} mm".format(gws[0][2][5] * 1e3))

    rl = res.resonances()
    check("the sweep has one resonance", len(rl) == 1,
          ", ".join("{0:.2f}".format(f / 1e6) for f in rl))
    if not rl:
        return _verdict()
    f_res = rl[0]
    r_res = res.r_at(f_res)
    f_min, s_min = res.min_s11()
    s_f0 = _s11_at(res, F0_HZ)
    s_band = max(_s11_at(res, f) for f in np.arange(BAND_HZ[0],
                                                    BAND_HZ[1] + 1, 1e6))
    print("   f_res {0:.2f} MHz, R {1:.2f} ohm, best match {2:.1f} dB at "
          "{3:.0f} MHz, S11(868) {4:.1f} dB, worst in 863-870 {5:.1f} dB"
          .format(f_res / 1e6, r_res, s_min, f_min / 1e6, s_f0, s_band))
    check("resonance within 858-878 MHz (ref 868.73)",
          858e6 <= f_res <= 878e6, "{0:.2f} MHz".format(f_res / 1e6))
    check("feed-point R at resonance within 44-54 ohm (ref 48.46)",
          44.0 <= r_res <= 54.0, "{0:.2f} ohm".format(r_res))
    check("S11 at 868 MHz better than -20 dB vs 50 ohm (ref -35.2)",
          s_f0 < -20.0, "{0:.1f} dB".format(s_f0))
    check("S11 better than -20 dB across the whole 863-870 MHz band "
          "(ref -28.3 at the worst edge)", s_band < -20.0,
          "{0:.1f} dB".format(s_band))

    ff = res.farfield
    check("NEC-2 produced a far field", ff is not None,
          "" if ff is not None else str(res.meta.get("farfield_error")))
    if ff is not None:
        g_peak, th_peak, _ = ff.peak()
        i90 = int(np.argmin(np.abs(ff.theta - 90.0)))
        ripple = float(ff.gain[i90].max() - ff.gain[i90].min())
        up = float(ff.cut(0.0)[1][0])
        print("   peak {0:.2f} dBi at theta {1:.0f}, azimuth ripple {2:.3f} "
              "dB, straight up {3:.1f} dBi".format(g_peak, th_peak, ripple, up))
        check("peak gain within 1.9-2.6 dBi (a dipole's 2.15; ref 2.27)",
              1.9 <= g_peak <= 2.6, "{0:.2f} dBi".format(g_peak))
        check("the peak is at the horizon (theta 80-100 deg)",
              80.0 <= th_peak <= 100.0, "theta {0:.0f}".format(th_peak))
        check("omnidirectional: under 0.2 dB round the horizon (ref 0.01)",
              ripple < 0.2, "{0:.3f} dB".format(ripple))
        check("a null straight up, below -15 dBi", up < -15.0,
              "{0:.1f} dBi".format(up))

    # The comparison runs use _draw; it must be the tutorial's construction.
    doc2 = FreeCAD.newDocument("gp868_same")
    _draw(doc2, 78.5, 45.0)
    same = all(
        len(_vertices(doc2.getObject(o.Name))) == len(_vertices(o))
        and all(math.dist(a, b) < 2e-3 for a, b in
                zip(_vertices(doc2.getObject(o.Name)), _vertices(o)))
        for o in objs)
    check("this gate's own drawing equals the tutorial's block, point for "
          "point (to 2 um: the block rounds cos 45 to five figures)", same)
    FreeCAD.closeDocument(doc2.Name)
    FreeCAD.closeDocument(doc.Name)

    # ------------------------------------------------------------------
    # 2. What the bend buys: the same wires with the radials flat.
    # ------------------------------------------------------------------
    print("2. the same lengths with flat radials")
    doc = FreeCAD.newDocument("gp868_flat")
    _draw(doc, 78.5, 0.0)
    ana, sol = _analysis(doc)[:2]
    flat = nec2.run(ana, sol)
    _deck_checks("flat", flat, 8.722)
    rl_flat = flat.resonances()
    check("the flat-radial antenna resonates in the sweep", bool(rl_flat))
    if rl_flat:
        r_flat = flat.r_at(rl_flat[0])
        s_flat = flat.min_s11()[1]
        print("   f_res {0:.2f} MHz, R {1:.2f} ohm, best match {2:.1f} dB"
              .format(rl_flat[0] / 1e6, r_flat, s_flat))
        check("flat radials: feed-point R within 20-29 ohm (ref 24.79)",
              20.0 <= r_flat <= 29.0, "{0:.2f} ohm".format(r_flat))
        check("flat radials: no better than -12 dB vs 50 ohm (ref -9.8)",
              s_flat > -12.0, "{0:.1f} dB".format(s_flat))
        check("bending the radials down about doubles the resistance "
              "(ratio 1.7-2.3; ref 1.95)", 1.7 <= r_res / r_flat <= 2.3,
              "{0:.2f}".format(r_res / r_flat))
        check("flat radials resonate higher, by 5-11 % (ref +7.7 %)",
              1.05 <= rl_flat[0] / f_res <= 1.11,
              "{0:+.1f} %".format((rl_flat[0] / f_res - 1) * 100))
    FreeCAD.closeDocument(doc.Name)

    # ------------------------------------------------------------------
    # 3. The first cut and the tuning rule the tutorial teaches.
    # ------------------------------------------------------------------
    print("3. the first cut at a full quarter wavelength, and the rule")
    quarter = 299792458.0 / F0_HZ / 4.0 * 1e3
    check("a quarter wavelength at 868 MHz is the 86.3 mm the tutorial says",
          abs(quarter - 86.3) < 0.05, "{0:.3f} mm".format(quarter))
    doc = FreeCAD.newDocument("gp868_firstcut")
    _draw(doc, 86.3, 45.0)
    ana, sol = _analysis(doc)[:2]
    first = nec2.run(ana, sol)
    _deck_checks("first cut", first, 8.63)
    rl_first = first.resonances()
    check("the first cut resonates in the sweep", bool(rl_first))
    if rl_first:
        f1 = rl_first[0]
        print("   first cut f_res {0:.2f} MHz".format(f1 / 1e6))
        check("the first cut resonates LOW, at 782-802 MHz (ref 792.08)",
              782e6 <= f1 <= 802e6, "{0:.2f} MHz".format(f1 / 1e6))
        scaled = 86.3 * f1 / F0_HZ
        check("length x (measured / wanted frequency) gives the tutorial's "
              "78.5 mm to within 2 % (ref 78.75)",
              abs(scaled / 78.5 - 1.0) < 0.02, "{0:.2f} mm".format(scaled))
    FreeCAD.closeDocument(doc.Name)

    # ------------------------------------------------------------------
    # 4. "Moving it": the two figures that section quotes.
    # ------------------------------------------------------------------
    print("4. the 915 MHz scaling, and a thinner wire")
    l915 = round(78.5 * 868.0 / 915.0, 1)
    check("78.5 mm x 868 / 915 is the 74.5 mm the tutorial says",
          l915 == 74.5, "{0}".format(l915))
    doc = FreeCAD.newDocument("gp868_915")
    _draw(doc, 74.5, 45.0)
    ana, sol = _analysis(doc)[:2]
    us = nec2.run(ana, sol)
    _deck_checks("915", us, 74.5 / 9.0)
    rl_us = us.resonances()
    check("the 74.5 mm antenna resonates in the sweep", bool(rl_us))
    if rl_us:
        s_us = max(_s11_at(us, f) for f in np.arange(902e6, 928e6 + 1, 1e6))
        print("   915: f_res {0:.2f} MHz, R {1:.2f} ohm, worst S11 in "
              "902-928 MHz {2:.1f} dB".format(rl_us[0] / 1e6,
                                               us.r_at(rl_us[0]), s_us))
        check("scaled to 915 MHz it resonates at 905-925 MHz (ref 913.98)",
              905e6 <= rl_us[0] <= 925e6, "{0:.2f} MHz".format(rl_us[0] / 1e6))
        check("and holds -15 dB across the US 902-928 MHz band (ref -23.5)",
              s_us < -15.0, "{0:.1f} dB".format(s_us))
    FreeCAD.closeDocument(doc.Name)

    doc = FreeCAD.newDocument("gp868_thin")
    # At 0.5 mm radius the 8-radius floor is 4 mm and no longer binds:
    # SegmentsPerWavelength (40, at the sweep's 960 MHz top: 7.81 mm) sets
    # the count, 11 for a 78.5 mm wire. The block's L / 9 feed edge would be
    # cut in THREE there and the source would sit one short segment up from
    # the junction (measured: 3 segments, EX on segment 2), so the tutorial
    # gives L / 11 for this wire and this run uses it.
    _draw(doc, 78.5, 45.0, feed_mm=78.5 / 11.0)
    ana, sol = _analysis(doc, radius_mm=0.5)[:2]
    thin = nec2.run(ana, sol)
    _deck_checks("1 mm wire", thin, 78.5 / 11.0)
    rl_thin = thin.resonances()
    check("the same drawing in 1 mm wire resonates in the sweep",
          bool(rl_thin))
    if rl_thin:
        up = (rl_thin[0] / f_res - 1.0) * 100.0
        s_edge = _s11_at(thin, BAND_HZ[0])
        print("   1 mm wire: f_res {0:.2f} MHz ({1:+.2f} %), S11 at 863 MHz "
              "{2:.1f} dB".format(rl_thin[0] / 1e6, up, s_edge))
        check("1 mm wire (0.5 mm radius) resonates 1-2.5 % higher "
              "(ref +1.66 %)", 1.0 <= up <= 2.5, "{0:+.2f} %".format(up))
        check("which is enough to lose -20 dB at the 863 MHz band edge "
              "(ref -17.8 dB)", s_edge > -20.0,
              "{0:.1f} dB".format(s_edge))
    FreeCAD.closeDocument(doc.Name)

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
        raise SystemExit("groundplane 868 validation failed")
    sys.exit(0)
