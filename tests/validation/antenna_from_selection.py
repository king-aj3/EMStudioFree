#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate — "Antenna from Selection".

The command exists because assembling a wire antenna by hand takes four
objects created in the right order under a selection rule that is not
discoverable: the MATERIAL wants the whole object, the PORT wants a named
``EdgeN`` picked in the 3-D VIEW (not the tree, not a face). Getting it wrong
yields "port must reference a wire edge" — a symptom, not a cure. A real user
hit that on a solid, then hit "edge is not straight" on a curve.

So this pins the whole path end to end, both from a SOLID and from a CURVE,
including the thing a novice most needs: that the tool SAYS what it assumed
and why, rather than silently substituting a wire for the thing they drew.

Needs freecadcmd (every check below builds real FreeCAD geometry).

Exit codes -- a run that tested NOTHING must never read as a pass:
  0  every check ran and passed ('ANTENNA-FROM-SELECTION GATE PASSED')
  1  a check failed ('ANTENNA-FROM-SELECTION GATE FAILED: ...')
  2  FreeCAD itself is unavailable ('ANTENNA-FROM-SELECTION GATE SKIPPED') --
     the battery declares this gate in run_battery.NEEDS_FREECAD and skips it
     BEFORE spawning, so this code is only ever reached on a by-hand python3
     run
"""

from __future__ import annotations

import math
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(_HERE)))

FAILURES = []

#: Exit code for "FreeCAD -- the backend the BATTERY declares -- is absent".
#: Distinct from 1 (a real failure) so a caller can tell "nothing ran" from
#: "the physics moved", and non-zero so a by-hand run can never read as
#: success.
_RC_SKIPPED = 2


def check(label, ok, detail=""):
    if not ok:
        FAILURES.append(label)
    print("  {0} - {1}{2}".format("ok  " if ok else "FAIL", label,
                                  ("   [" + str(detail)[:74] + "]") if detail else ""))


def main():
    print("EMStudio antenna-from-selection gate")
    try:
        import FreeCAD
        import Part
    except ImportError:
        # ImportError ONLY. The bare `except Exception` this replaces would
        # swallow a REAL regression raised during FreeCAD's own import (a
        # broken .so, a half-installed Mod dir, a bad user config) and launder
        # it into "no FreeCAD on this box". Anything that is not an
        # ImportError must escape from here and fail loudly.
        #
        # run_battery.py DECLARES this gate in NEEDS_FREECAD, so on a box with
        # no freecadcmd the battery skips it honestly BEFORE spawning it and
        # never reaches this branch. The only way here is a BY-HAND python3
        # run -- where the caller explicitly ASKED for the gate, so it must
        # not read as success. It used to print the PASS token and return 0
        # having run ZERO checks; now it prints the SKIPPED token (never the
        # PASS token) and returns a distinct non-zero code. Found 2026-08-29,
        # the 2026-08-05 defect class again.
        print("  skip  needs FreeCAD — run under freecadcmd")
        print("ANTENNA-FROM-SELECTION GATE SKIPPED — nothing was tested, "
              "this is NOT a pass")
        return _RC_SKIPPED

    from emstudio.antenna import from_selection as fs
    from emstudio.objects import query

    # ---- classification -------------------------------------------------
    rod = Part.makeCylinder(4.0, 600.0)
    curve = Part.makeHelix(31.0758, 200.0, 150.0)
    check("a solid is classified as a solid", fs.classify(rod) == "solid")
    check("a curve is classified as a wire", fs.classify(curve) == "wire")
    try:
        fs.classify(None)
        check("an empty selection is refused", False)
    except fs.AntennaBuildError:
        check("an empty selection is refused", True)

    # ---- a CURVE needs an explicit radius, and says so ------------------
    try:
        fs.plan(curve)
        check("a curve with no radius is refused (it has no cross-section)",
              False)
    except fs.AntennaBuildError as exc:
        check("a curve with no radius is refused (it has no cross-section)",
              "radius" in str(exc), str(exc)[:60])

    # ---- a SOLID measures its own radius --------------------------------
    p = fs.plan(rod)
    check("a solid's radius is measured, not asked for",
          abs(p["radius_mm"] / 4.0 - 1.0) < 0.02,
          "{0:.4g} mm vs 4.0".format(p["radius_mm"]))
    check("a solid's length is recovered",
          abs(p["length_mm"] / 600.0 - 1.0) < 0.02,
          "{0:.4g} mm vs 600".format(p["length_mm"]))
    # half-wave of 600 mm of wire is 249.8 MHz
    check("the sweep is centred on the half-wave resonance",
          abs(p["f_res_hz"] / 249.8e6 - 1.0) < 0.02,
          "{0:.4g} MHz".format(p["f_res_hz"] / 1e6))
    check("the sweep brackets that resonance",
          p["f1_hz"] < p["f_res_hz"] < p["f2_hz"])

    # ---- it EXPLAINS, because the audience is a novice first ------------
    text = fs.describe(p)
    for token in ("Why it was modelled this way", "thin-wire",
                  "half wavelength", "What to look at after Run Solver",
                  "reactance"):
        check("the explanation covers {0!r}".format(token), token in text)
    check("the terse form omits the teaching block",
          "Why it was modelled this way" not in fs.describe(p, teach=False))
    check("the explanation states the thinness ratio",
          "wavelength across" in text)

    # ---- end to end: the built analysis is actually runnable ------------
    doc = FreeCAD.newDocument("afs_gate")
    obj = doc.addObject("Part::Feature", "Rod")
    obj.Shape = rod
    doc.recompute()
    ana, wire = fs.build(doc, obj, p)

    mats = query.get_materials(ana)
    ports = query.get_ports(ana)
    solvers = query.get_solvers(ana)
    check("one PEC material was created", len(mats) == 1
          and str(mats[0].Category).startswith("Metal"))
    check("the material carries the derived radius",
          abs(float(mats[0].WireRadius.getValueAs("mm")) / p["radius_mm"] - 1.0)
          < 1e-6)
    check("one excited port was created", len(ports) == 1 and ports[0].Excited)
    check("one NEC2 solver was created", len(solvers) == 1)

    # THE rule the user could not discover: the port must name an EdgeN whose
    # key is also one of the material's wire edges.
    refs = [(l.Name, list(s)) for l, s in ports[0].References]
    check("the port references a named EdgeN (not the object, not a face)",
          len(refs) == 1 and len(refs[0][1]) == 1
          and refs[0][1][0].startswith("Edge"), refs)
    check("the port's edge belongs to the same object the material covers",
          refs[0][0] == wire.Name)
    n_edges = len(wire.Shape.Edges)
    check("the feed is the MIDDLE edge (a centre-fed wire)",
          refs[0][1][0] == "Edge{0}".format(n_edges // 2 + 1),
          "{0} of {1} edges".format(refs[0][1][0], n_edges))

    # the real proof: the NEC2 writer accepts what was built
    from emstudio.solvers.nec2 import writer as wr

    # build_wire_model is the SINGLE-excitation API: it returns
    # (wires, feed_INDEX, sweep) where the middle value is an int index into
    # `wires`. This gate originally unpacked it as `feeds` and called len() on
    # it -- that is build_wire_model_MULTI's signature -- so it raised
    # TypeError before reaching a single assertion. It had never passed
    # (SOLVER tier; the work box runs FAST). Found 2026-08-05.
    wires, feed_index, _ = wr.build_wire_model(ana, solvers[0])
    check("the NEC2 writer accepts the built analysis",
          len(wires) >= 1 and isinstance(feed_index, int)
          and 0 <= feed_index < len(wires),
          "{0} wire(s), feed at index {1}".format(len(wires), feed_index))
    check("exactly one wire is fed", sum(1 for w in wires if w["fed"]) == 1)

    # ---- and from a CURVE, with the radius supplied ---------------------
    doc2 = FreeCAD.newDocument("afs_gate2")
    obj2 = doc2.addObject("Part::Feature", "Helix")
    obj2.Shape = curve
    doc2.recompute()
    p2 = fs.plan(curve, radius_mm=9.488)
    ana2, wire2 = fs.build(doc2, obj2, p2)
    check("a curve is used as drawn (no new geometry)", wire2.Name == obj2.Name)
    solvers2 = query.get_solvers(ana2)
    wires2, feed_index2, _ = wr.build_wire_model(ana2, solvers2[0])
    check("the NEC2 writer accepts the curve-based analysis too",
          len(wires2) > 1 and isinstance(feed_index2, int)
          and 0 <= feed_index2 < len(wires2),
          "{0} chords".format(len(wires2)))

    gate_wrong_solver_assist()
    gate_progress_is_real()
    gate_solid_analysis_repair()
    gate_solid_whip_fed_at_its_foot()

    print("-------------------")
    if FAILURES:
        raise SystemExit("ANTENNA-FROM-SELECTION GATE FAILED: "
                         + "; ".join(FAILURES))
    print("ANTENNA-FROM-SELECTION GATE PASSED")
    return 0


def gate_wrong_solver_assist():
    """The wrong-solver assist: does it FIRE, and does accepting it work?

    This exists because the guard it replaces was DEAD. wire_extract's
    thin-wire warning was evaluated against plan()'s optional freq_hz, which
    the GUI command never passes, so it saw None and returned None every time
    while the real sweep frequency was computed afterwards. A conductor of any
    thickness passed silently. So the FIRST check here is simply that a fat
    conductor at its own half-wave resonance is caught at all.
    """
    import FreeCAD
    import Part

    from emstudio.antenna import from_selection as fs
    from emstudio.geometry import wire_extract

    print("wrong-solver assist")

    # A THIN wire must NOT be nagged -- an assist that fires on everything is
    # noise, and users learn to click past it.
    thin = fs.solver_advice(radius_mm=1.0, f_res_hz=300e6, kind="solid")
    check("a thin conductor is left alone (no false alarm)", thin is None)

    # A FAT conductor at the frequency it will actually be swept at.
    fat = fs.solver_advice(radius_mm=40.0, f_res_hz=300e6, kind="solid")
    check("a too-thick conductor is caught", fat is not None)
    if fat:
        check("it recommends the full-wave solver",
              fat["recommended"] == "openems" and fat["current"] == "nec2")
        check("it quantifies the problem", fat["diam_over_lambda"] >
              wire_extract.THIN_WIRE_DIAM_OVER_LAMBDA,
              "{0:.3g} lambda across vs limit {1:.3g}".format(
                  fat["diam_over_lambda"], fat["limit"]))
        check("it says so WITHOUT jargon a beginner would have to look up",
              "too THICK" in fat["plain"] and "wrong" in fat["plain"]
              and "moment" not in fat["plain"].lower())

    # THE REGRESSION THAT MATTERS: plan() must evaluate the guard at the
    # DERIVED resonance, with no freq_hz supplied -- exactly how the GUI calls
    # it. A fat bar 500 mm long resonates near 300 MHz, where 80 mm across is
    # 0.08 lambda: far outside thin-wire.
    doc = FreeCAD.newDocument("assist_gate")
    box = doc.addObject("Part::Feature", "FatBar")
    box.Shape = Part.makeBox(500.0, 80.0, 80.0)
    doc.recompute()
    p = fs.plan(box.Shape)                      # no freq_hz -- the GUI path
    check("plan() fires the guard with NO frequency supplied (the dead path)",
          p.get("solver_advice") is not None,
          "f_res {0:.4g} MHz, r {1:.4g} mm".format(
              p["f_res_hz"] / 1e6, p["radius_mm"]))
    check("the plan still defaults to NEC2 until the user chooses",
          p["solver"] == "nec2")

    # Accepting the assist must actually change what gets built.
    p["solver"] = "openems"
    ana, used = fs.build(doc, box, p)
    solvers = [o for o in ana.Group
               if getattr(o, "EMStudioType", "") == "EMStudio::SolverOpenEMS"]
    nec2s = [o for o in ana.Group
             if getattr(o, "EMStudioType", "") == "EMStudio::SolverNEC2"]
    check("accepting the switch creates an openEMS solver", len(solvers) == 1)
    check("and does NOT also leave a NEC2 solver behind", not nec2s)
    check("the full-wave run models the SOLID, not the derived centreline",
          used.Name == box.Name,
          "used {0}".format(used.Name))
    check("describe() reflects the solver actually chosen",
          "openEMS (full-wave)" in fs.describe(p))
    FreeCAD.closeDocument(doc.Name)


def gate_progress_is_real():
    """The progress bar must carry INFORMATION, not just motion.

    An indeterminate bar says only "not hung". These checks pin the two things
    that make it worth having: a fraction that advances toward a known total,
    and a time estimate that degrades gracefully instead of printing nonsense.
    """
    import FreeCAD
    import Part

    from emstudio.antenna import from_selection as fs
    from emstudio.ui import run_gui

    print("progress reporting")
    doc = FreeCAD.newDocument("progress_gate")
    bar = doc.addObject("Part::Feature", "LongBar")
    bar.Shape = Part.makeBox(2000.0, 20.0, 20.0)
    doc.recompute()

    seen = []
    fs.plan(bar.Shape, progress_cb=lambda d, t, n="": seen.append((d, t, n)))
    check("the long extraction reports progress at all", len(seen) >= 2,
          "{0} report(s)".format(len(seen)))
    if seen:
        ds = [d for d, _t, _n in seen]
        check("progress only ever advances",
              all(b >= a for a, b in zip(ds, ds[1:])))
        check("progress never exceeds its total",
              all(d <= t for d, t, _n in seen))
        check("the total is a real length, not a step count",
              all(t > 0 for _d, t, _n in seen),
              "total {0:.0f} mm".format(seen[-1][1]))
        check("it reaches most of the way (a bar stuck at 10% is a lie)",
              seen[-1][0] / seen[-1][1] > 0.75,
              "{0:.0%}".format(seen[-1][0] / seen[-1][1]))
        check("it says what it is doing", bool(seen[-1][2].strip()))

    class _S:
        t_start = time.time() - 30.0

    # These assert BEHAVIOUR, not the exact string. They used to demand
    # `== "0%"`, which broke in v0.89.0 the moment the label grew the three
    # other numbers AJ asked for (done / to go / elapsed / ETA) even though
    # every property they existed to protect still held. An over-specified
    # assertion fails on an intended improvement and says nothing about the
    # thing it was guarding.
    early = run_gui._eta_text(_S(), 0, 100)
    check("ETA is withheld until it would be meaningful",
          "left" not in early and "0%" in early, early)
    check("ETA appears once there is evidence",
          "left" in run_gui._eta_text(_S(), 50, 100))
    unknown = run_gui._eta_text(_S(), 5, 0)
    check("an unknown total never divides by zero",
          "0%" in unknown and "left" not in unknown, unknown)
    check("a finished job shows no countdown",
          "left" not in run_gui._eta_text(_S(), 100, 100))
    FreeCAD.closeDocument(doc.Name)


def gate_solid_analysis_repair():
    """The path a real user actually takes, and what happens when it fails.

    AJ drew a SOLID helix, attached a material, a lumped port ON A FACE and a
    NEC2 solver, pressed Run, and got "port 'EMPort' must reference a wire
    edge" with nowhere to go. Every one of those steps is reasonable; NEC2
    simply cannot use a body. Nothing pointed at "Antenna from Selection",
    so the workbench looked broken.

    So this pins BOTH halves: the message has to be actionable, and the
    workbench has to be able to REPAIR the analysis in place rather than make
    the user rebuild it.
    """
    import FreeCAD
    import Part

    from emstudio.antenna import from_selection as fs
    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import query
    from emstudio.objects import solver_objs as S
    from emstudio.solvers.nec2 import writer as wr

    print("solid analysis -> assisted repair")
    doc = FreeCAD.newDocument("repair_gate")
    path = Part.Wire(Part.makeHelix(60.0, 300.0, 100.0).Edges)
    e0 = path.Edges[0]
    prof = Part.Wire(Part.makeCircle(6.0, path.Vertexes[0].Point,
                                     e0.tangentAt(e0.FirstParameter)))
    mk = Part.BRepOffsetAPI.MakePipeShell(path)
    mk.setFrenetMode(True)
    mk.add(prof, True, True)
    mk.build()
    mk.makeSolid()
    obj = doc.addObject("Part::Feature", "SolidHelix")
    obj.Shape = mk.shape()
    doc.recompute()

    ana = A.makeAnalysis(doc)
    mat = M.makeMaterial(doc, ana, name="EMMaterial", category="Metal (PEC)",
                         references=[(obj, "")])
    mat.WireRadius = "6 mm"
    port = P.makeLumpedPort(doc, ana, name="EMPort",
                            references=[(obj, "Face1")])
    port.Excited = True
    S.makeSolverNEC2(doc, ana)
    doc.recompute()

    # 1. the failure must EXPLAIN and PRESCRIBE, not just refuse
    try:
        wr.build_wire_model(ana, query.get_solvers(ana)[0])
        check("a port on a solid's face is refused", False)
        msg = ""
    except Exception as exc:                            # noqa: BLE001
        msg = str(exc)
        check("a port on a solid's face is refused", True)
    check("the message names the actual object", "SolidHelix" in msg)
    check("it says WHY a solid cannot be used", "thin-wire" in msg)
    check("it prescribes a concrete next action",
          "Antenna from Selection" in msg)
    check("it is not a bare one-liner", len(msg.splitlines()) >= 3)

    # 2. the workbench can find the culprit on its own
    solid = fs.find_solid_reference(ana)
    check("the offending solid is identified automatically",
          solid is not None and solid.Name == obj.Name)

    # 3. and REPAIR it in place, keeping what the user set up
    info = fs.repair_for_wire_solver(doc, ana, source_obj=solid)
    wires, feed_index, _ = wr.build_wire_model(ana, query.get_solvers(ana)[0])
    check("after the repair the NEC2 model builds", len(wires) > 1,
          "{0} wires".format(len(wires)))
    check("the feed is a valid index into the wires",
          isinstance(feed_index, int) and 0 <= feed_index < len(wires))
    check("the feed sits mid-conductor (a centre feed)",
          abs(feed_index / float(len(wires)) - 0.5) < 0.1,
          "index {0} of {1}".format(feed_index, len(wires)))
    check("the user's own solver object was kept",
          len(query.get_solvers(ana)) == 1)
    check("the repair reports what it changed", len(info["changed"]) >= 2)
    check("the radius came from the solid, not a guess",
          abs(info["plan"]["radius_mm"] / 6.0 - 1.0) < 0.05,
          "{0:.4g} mm".format(info["plan"]["radius_mm"]))
    FreeCAD.closeDocument(doc.Name)


#: The repair's words when it feeds a wire model at its foot — the user's
#: only sign of where the port went and why — and v1.14.0's words for the
#: middle link, which every case it already fed must keep byte for byte.
FOOT_WORDS = ("— the edge standing on the ground, so the wire is fed at its "
              "foot, as a curve standing on the ground is")
MIDDLE_WORDS = "— the middle of the wire, which is a centre feed"


def _helix_pts(z0=0.0, turns=2.0, r=30.0, pitch=80.0, per_turn=16):
    """A helical whip's centre line as a polyline (mm), from z = z0 up."""
    import FreeCAD

    n = int(turns * per_turn)
    return [FreeCAD.Vector(r * math.cos(2 * math.pi * k / per_turn),
                           r * math.sin(2 * math.pi * k / per_turn),
                           z0 + pitch * k / per_turn) for k in range(n + 1)]


def _whip_solid(z0=0.0):
    """A SOLID helical whip, 2 turns of 3 mm wire (radius 30 mm, pitch
    80 mm), its first cap on z = z0 — the engine review's whip (finding 3,
    6 turns of 2 mm) cut short and thickened so the march is quick."""
    import FreeCAD
    import Part

    path = Part.Wire(Part.makeHelix(80.0, 160.0, 30.0).Edges)
    e0 = path.Edges[0]
    prof = Part.Wire(Part.makeCircle(3.0, e0.valueAt(e0.FirstParameter),
                                     e0.tangentAt(e0.FirstParameter)).Edges)
    mk = Part.BRepOffsetAPI.MakePipeShell(path)
    mk.setFrenetMode(True)
    mk.add(prof, False, False)
    mk.build()
    mk.makeSolid()
    s = mk.shape()
    s.translate(FreeCAD.Vector(0, 0, z0))
    return s


def _fed(ana, sol):
    """(EX card, fed wire dict, its fed segment, the point it is fed at the
    ground from — None when not fed at a base) of the analysis' deck, from
    the NEC-2 writer itself."""
    from emstudio.solvers.nec2 import writer as wr

    wires, feeds, _sw = wr.build_wire_model_multi(ana, sol)
    ground = wr._ground_cards(sol)[2]
    w = wires[feeds[0]["wire"]]
    end = wr._feed_base_end(w, ground)
    return (wr._ex_cards(wires, feeds, ground)[0], w,
            wr._feed_segment(w, ground),
            None if end is None else w["p%d" % end])


def _port_edge(port):
    return [(o.Name, list(s)) for o, s in port.References]


def gate_solid_whip_fed_at_its_foot():
    """AJ's ruling of 2026-10-26, "Feed it at its foot", on a wire model
    derived from a SOLID (Run Solver's solid repair, Antenna from Selection).

    The engine review of 2026-10-26 (finding 3) found the repair feeding a
    helical whip drawn as a solid on its MIDDLE link, 237 mm up in mid-air
    (nec2c, 100 MHz: 43.0 + j190 ohm), while the same whip drawn as a curve
    was fed at its foot (34.7 + j138) — the writer's curve rule, which the
    repair never reached because it hands NEC-2 a polyline of straight
    links. So this pins: over a ground plane, a model with exactly ONE end
    standing on the ground is fed on that end link at its base, said in
    words — "standing" and "fed" as the writer judges a curve's foot after
    the curve fix (either grounding rule stands it, the link rising; the
    1 mm feed rule feeds it: "Match the straight wire"), so a held foot
    within 1 mm is fed there and one NEC-2 alone grounds 2 mm up is not;
    everything else keeps v1.14.0's middle link and words — free space,
    lifted, both ends down, a foot both rules leave floating, an end link
    lying along the plane, a dip to the plane at an inner bend; and Run
    Solver's re-placement (place_default_feeds) follows the ground both
    ways, only for a port still where EMStudio put it.
    """
    import FreeCAD
    import Part

    from emstudio.antenna import from_selection as fs
    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import query
    from emstudio.objects import solver_objs as S

    print("a solid whip over a ground plane is fed at its foot")
    perfect, free = "Perfect (PEC image)", "None (free space)"

    # ---- 1. Run Solver's repair on a SOLID whip standing on z = 0 --------
    def repaired(z0, ground, sweep_unset=False, shape=None):
        doc = FreeCAD.newDocument("foot_repair")
        obj = doc.addObject("Part::Feature", "SolidWhip")
        obj.Shape = shape if shape is not None else _whip_solid(z0)
        ana = A.makeAnalysis(doc)
        if sweep_unset:
            # the repair then sets the sweep itself — BEFORE it chooses the
            # feed, which is a trial build of the model and refuses 0 Hz
            ana.FrequencyStart = "0 Hz"
        else:
            ana.FrequencyStart, ana.FrequencyStop = "200 MHz", "300 MHz"
            ana.FrequencyPoints = 3
        M.makeMaterial(doc, ana, name="EMMaterial", category="Metal (PEC)",
                       references=[(obj, "")])
        port = P.makeLumpedPort(doc, ana, name="EMPort",
                                references=[(obj, "")])
        port.Excited = True
        sol = S.makeSolverNEC2(doc, ana)
        sol.GroundType = ground
        doc.recompute()
        info = fs.repair_for_wire_solver(doc, ana, source_obj=obj)
        return doc, ana, sol, port, info

    doc, ana, sol, port, info = repaired(0.0, perfect, sweep_unset=True)
    wire = info["wire"]
    n = len(wire.Shape.Edges)
    first_z = [v.Point.z for v in wire.Shape.Edges[0].Vertexes]
    foot = "Edge1" if min(first_z) < 1e-6 else "Edge{0}".format(n)
    check("repair, perfect ground: the port goes on the END link standing "
          "on the ground (not the middle link)",
          _port_edge(port) == [(wire.Name, [foot])] and n > 2
          and foot != "Edge{0}".format(n // 2 + 1),
          "{0} of {1} links; {2}".format(_port_edge(port), n, first_z))
    card, w, seg, base = _fed(ana, sol)
    check("  ...and the deck feeds that link on its BASE segment, on the "
          "ground",
          w["key"] == (wire.Name, foot) and base is not None
          and seg == (1 if base is w["p1"] else w["nseg"])
          and abs(base[2]) < 1e-9, "{0}; base {1}".format(card, base))
    words = [c for c in info["changed"] if c.startswith("port ")]
    check("  ...and says so: 'moved to {0} — the edge standing on the "
          "ground, so the wire is fed at its foot ...'".format(foot),
          words == ["port 'EMPort' moved to {0} {1}".format(foot,
                                                            FOOT_WORDS)],
          words)
    check("  ...the sweep the repair set is still reported, LAST",
          info["changed"][-1].startswith("sweep set to ")
          and len(info["changed"]) == 3, info["changed"])
    check("  ...and the choice is recorded on the PORT ('<wire>.<edge>'), "
          "nothing on the wire model",
          getattr(port, fs.FEED_MARK, None) == "{0}.{1}".format(wire.Name,
                                                                foot)
          and fs.FEED_MARK not in wire.PropertiesList,
          getattr(port, fs.FEED_MARK, None))
    solid_base = base
    FreeCAD.closeDocument(doc.Name)

    # the same whip DRAWN as a curve: the writer's own curve rule (fix 2)
    # feeds it at its foot — the solid-derived twin must be fed there too
    doc = FreeCAD.newDocument("foot_curve_twin")
    c = doc.addObject("Part::Feature", "CurveWhip")
    c.Shape = Part.makeHelix(80.0, 160.0, 30.0)
    ana = A.makeAnalysis(doc)
    ana.FrequencyStart, ana.FrequencyStop = "200 MHz", "300 MHz"
    mat = M.makeMaterial(doc, ana, category="Metal (PEC)",
                         references=[(c, "")])
    mat.WireRadius = "3 mm"
    P.makeLumpedPort(doc, ana, references=[(c, "Edge1")]).Excited = True
    sol = S.makeSolverNEC2(doc, ana)
    sol.GroundType = perfect
    doc.recompute()
    _card, _cw, _cseg, cbase = _fed(ana, sol)
    check("  ...at the same point on the ground as the same whip drawn as a "
          "curve (within 0.1 mm)",
          cbase is not None and solid_base is not None
          and math.dist(cbase, solid_base) < 1e-4 and abs(cbase[2]) < 1e-9,
          "curve {0}, solid {1}".format(cbase, solid_base))
    FreeCAD.closeDocument(doc.Name)

    doc, ana, sol, port, info = repaired(50.0, perfect)
    wire = info["wire"]
    mid = "Edge{0}".format(len(wire.Shape.Edges) // 2 + 1)
    words = [c for c in info["changed"] if c.startswith("port ")]
    check("repair, lifted 50 mm off a perfect ground: the MIDDLE link, in "
          "v1.14.0's words",
          _port_edge(port) == [(wire.Name, [mid])]
          and words == ["port 'EMPort' moved to {0} {1}".format(
              mid, MIDDLE_WORDS)], words)
    FreeCAD.closeDocument(doc.Name)

    # a stub so short its wire model is ONE link: the writer already fed it
    # at its base (v1.14.0's deck stands) — but the words said "centre feed"
    doc, ana, sol, port, info = repaired(
        0.0, perfect, shape=Part.makeCylinder(10.0, 100.0))
    wire = info["wire"]
    words = [c for c in info["changed"] if c.startswith("port ")]
    card, w, seg, base = _fed(ana, sol)
    check("repair, a one-link stub on a perfect ground: Edge1 as before, fed "
          "at its base, and now SAID to be fed at its foot",
          len(wire.Shape.Edges) == 1
          and _port_edge(port) == [(wire.Name, ["Edge1"])]
          and base is not None and abs(base[2]) < 1e-9 and w["nseg"] > 1
          and words == ["port 'EMPort' moved to Edge1 {0}".format(
              FOOT_WORDS)], "{0}; {1}".format(card, words))
    FreeCAD.closeDocument(doc.Name)

    # ---- 2. Antenna from Selection, then a ground plane, then Run --------
    # Hand-made centre lines through build() (no extraction: quick), each
    # in the free-space analysis Antenna from Selection makes; then the user
    # gives its solver a ground plane and presses Run — Run Solver's
    # preflight calls place_default_feeds before the model is built.
    def afs(points, extra=None, band=(200e6, 300e6)):
        doc = FreeCAD.newDocument("foot_afs")
        src = doc.addObject("Part::Feature", "Drawn")
        src.Shape = Part.makePolygon(points)
        p = {"points": points, "radius_mm": 3.0, "f1_hz": band[0],
             "f2_hz": band[1], "solver": "nec2"}
        ana, wire = fs.build(doc, src, p)
        if extra:
            o = doc.addObject("Part::Feature", "Radial")
            o.Shape = Part.makePolygon(extra)
            mat = query.get_materials(ana)[0]
            mat.References = list(mat.References) + [(o, "")]
        doc.recompute()
        return (doc, ana, query.get_solvers(ana)[0], query.get_ports(ana)[0],
                wire)

    def moved_to(points, ground=perfect, extra=None, band=(200e6, 300e6)):
        """The edge the port sits on after place_default_feeds over
        ``ground``, the middle edge, and the words."""
        doc, ana, sol, port, wire = afs(points, extra, band)
        sol.GroundType = ground
        said = fs.place_default_feeds(ana, sol)
        got = _port_edge(port)[0][1][0]
        mid = "Edge{0}".format(len(wire.Shape.Edges) // 2 + 1)
        FreeCAD.closeDocument(doc.Name)
        return got, mid, said

    whip = _helix_pts()
    doc, ana, sol, port, wire = afs(whip)
    n = len(wire.Shape.Edges)
    mid = "Edge{0}".format(n // 2 + 1)
    check("Antenna from Selection (a free-space analysis): the MIDDLE link, "
          "as v1.14.0, recorded on its port",
          _port_edge(port) == [(wire.Name, [mid])]
          and getattr(port, fs.FEED_MARK, None) == "{0}.{1}".format(
              wire.Name, mid),
          "{0}; mark {1}".format(_port_edge(port),
                                 getattr(port, fs.FEED_MARK, None)))
    check("  ...in free space Run Solver leaves it there (nothing said)",
          fs.place_default_feeds(ana, sol) == []
          and _port_edge(port) == [(wire.Name, [mid])])
    sol.GroundType = perfect
    said = fs.place_default_feeds(ana, sol)
    card, w, seg, base = _fed(ana, sol)
    check("  ...given a perfect ground, Run Solver moves it to Edge1, the "
          "edge standing on the ground, fed at its base",
          _port_edge(port) == [(wire.Name, ["Edge1"])]
          and card.startswith("EX 0,1,1,") and base is w["p1"]
          and abs(base[2]) < 1e-9,
          "{0}; {1}".format(_port_edge(port), card))
    check("  ...and says where and why",
          said == ["port 'AntennaFeed' moved to Edge1 {0}".format(
              FOOT_WORDS)], said)
    check("  ...and Run Solver again moves nothing",
          fs.place_default_feeds(ana, sol) == [])
    sol.GroundType = free
    said = fs.place_default_feeds(ana, sol)
    check("  ...back in free space it returns to the middle link, in "
          "v1.14.0's words",
          _port_edge(port) == [(wire.Name, [mid])]
          and said == ["port 'AntennaFeed' moved to {0} {1}".format(
              mid, MIDDLE_WORDS)], said)
    port.References = [(wire, "Edge5")]
    sol.GroundType = perfect
    check("  ...a port the user moved to another link is never touched",
          fs.place_default_feeds(ana, sol) == []
          and _port_edge(port) == [(wire.Name, ["Edge5"])],
          _port_edge(port))
    # Review 4 (2026-10-26), finding 3: the run that saw it moved CLEARED its
    # mark, so the user putting it back on the very edge the mark named
    # (the middle link) does not hand it back to EMStudio — a run over the
    # ground leaves it there (before the fix it went to Edge1).
    cleared = getattr(port, fs.FEED_MARK, None)
    port.References = [(wire, mid)]
    said = fs.place_default_feeds(ana, sol)
    check("  ...and once a run has seen it moved it is the user's for good: "
          "its mark cleared, and put back on {0} a run over the ground "
          "leaves it there".format(mid),
          cleared == "" and said == []
          and _port_edge(port) == [(wire.Name, [mid])],
          "mark {0!r}; {1}; {2}".format(cleared, said, _port_edge(port)))
    FreeCAD.closeDocument(doc.Name)

    # ---- 2b. review 4 (2026-10-26): what Run Solver must NOT move --------
    # Finding 1: a load, then a transmission line, the user hung on the
    # middle edge EMStudio fed. Moving the port to the foot would leave the
    # load mid-whip (no longer in series with the source) and the line
    # ending where no feed is — so the port stays, and the words say why and
    # name the part (the implementer's default: EMStudio never edits the
    # user's own objects to follow it).
    from emstudio.objects import load as LD
    from emstudio.objects import transmission_line as TL

    def held_words(mid, part):
        return ["port 'AntennaFeed' left on {0}: '{1}' on that edge would be "
                "left behind; move them with the port yourself to feed the "
                "wire at Edge1".format(mid, part)]

    doc, ana, sol, port, wire = afs(whip)
    mid = "Edge{0}".format(len(wire.Shape.Edges) // 2 + 1)
    LD.makeLumpedLoad(doc, ana, references=[(wire, mid)],
                      load_type="Series R-L-C", r_ohm=10.0, l_h=0.0, c_f=0.0)
    doc.recompute()
    sol.GroundType = perfect
    said = fs.place_default_feeds(ana, sol)
    check("a LOAD the user put on the middle edge EMStudio fed: over a "
          "ground plane the port stays with it, and the words name the load "
          "and why",
          _port_edge(port) == [(wire.Name, [mid])]
          and getattr(port, fs.FEED_MARK, None) == "{0}.{1}".format(
              wire.Name, mid)
          and said == held_words(mid, "EMLoad"),
          "{0}; {1}".format(_port_edge(port), said))
    FreeCAD.closeDocument(doc.Name)

    doc, ana, sol, port, wire = afs(whip)
    rod2 = doc.addObject("Part::Feature", "Rod2")
    rod2.Shape = Part.makePolygon([FreeCAD.Vector(400.0, 0, 0),
                                   FreeCAD.Vector(400.0, 0, 480.0)])
    mat = query.get_materials(ana)[0]
    mat.References = list(mat.References) + [(rod2, "")]
    TL.makeTransmissionLine(doc, ana, references=[(wire, mid),
                                                  (rod2, "Edge1")],
                            z0_ohm=50.0)
    doc.recompute()
    sol.GroundType = perfect
    said = fs.place_default_feeds(ana, sol)
    check("  ...a TRANSMISSION LINE from that edge to a second rod: the port "
          "stays where the line meets it, and the words name the line",
          _port_edge(port) == [(wire.Name, [mid])]
          and said == held_words(mid, "EMTransmissionLine"),
          "{0}; {1}".format(_port_edge(port), said))
    FreeCAD.closeDocument(doc.Name)

    # Finding 4: several NEC-2 solvers and NONE named (the API's
    # place_default_feeds(analysis); Run Solver always names its own) — the
    # foot only when EVERY one has a ground plane (the implementer's
    # default), else the middle edge.
    doc, ana, sol, port, wire = afs(whip)
    sol.GroundType = perfect
    sol2 = S.makeSolverNEC2(doc, ana)
    doc.recompute()
    one = fs.place_default_feeds(ana)
    at_one = _port_edge(port)
    sol2.GroundType = perfect
    both = fs.place_default_feeds(ana)
    check("two NEC-2 solvers, none named: one with a ground plane leaves the "
          "middle edge; both grounded, Edge1",
          one == [] and at_one == [(wire.Name, [mid])]
          and _port_edge(port) == [(wire.Name, ["Edge1"])] and len(both) == 1,
          "{0} {1} -> {2} {3}".format(one, at_one, both, _port_edge(port)))
    FreeCAD.closeDocument(doc.Name)

    got, mid, _said = moved_to(list(reversed(whip)))
    check("the same whip drawn TOP-DOWN: its foot is the LAST link",
          got == "Edge{0}".format(len(whip) - 1), got)
    got, mid, _said = moved_to(whip, ground="Finite (Sommerfeld)")
    check("over a Sommerfeld (finite) ground too", got == "Edge1", got)
    rod = [FreeCAD.Vector(0, 0, 100.0 * k) for k in range(7)]
    got, mid, _said = moved_to(rod)
    check("a STRAIGHT rod of six links standing on the ground: its foot "
          "link (v1.14.0: half-way up)", got == "Edge1", got)
    span = [FreeCAD.Vector(250.0 - 250.0 * math.cos(math.pi * k / 16), 0,
                           250.0 * math.sin(math.pi * k / 16))
            for k in range(17)]
    got, mid, said = moved_to(span)
    check("an ARCH, both ends on the ground: the middle link (the top), "
          "unchanged", got == mid and said == [], (got, mid, said))
    got, mid, said = moved_to(_helix_pts(z0=50.0))
    check("lifted 50 mm: the middle link, unchanged",
          got == mid and said == [], (got, mid, said))
    got, mid, said = moved_to(_helix_pts(z0=0.5))
    check("a foot drawn 0.5 mm up (the ground snap writes it on the "
          "plane): fed at its foot", got == "Edge1", (got, said))
    got, mid, said = moved_to(_helix_pts(z0=1.5))
    check("a foot drawn 1.5 mm up (floating to NEC-2 and to the 1 mm "
          "rule): the middle link, unchanged", got == mid, (got, said))
    # A foot the ground snap HOLDS (a level wire leaves it): AJ's "Match the
    # straight wire" (2026-10-26) — the curve does what a straight vertical
    # there does, and each link here IS a straight wire: within 1 mm it is
    # fed at its foot by EMStudio's 1 mm feed rule (though NEC-2 leaves it
    # floating — the writer's documented held-base exception).
    held = _helix_pts(z0=0.5)
    got, mid, said = moved_to(held, extra=[held[0], held[0] + FreeCAD.Vector(
        300.0, 0, 0)])
    check("a foot 0.5 mm up HELD by a level wire: fed at its foot, as a "
          "straight vertical held there is (the 1 mm feed rule)",
          got == "Edge1", (got, said))
    lying = [FreeCAD.Vector(300, 0, 0.3), FreeCAD.Vector(0, 0, 0.3),
             FreeCAD.Vector(0, 0, 500.3)]
    got, mid, said = moved_to(lying)
    check("an end link LYING along the ground (0.3 mm up, level) does not "
          "stand on it — not rising: the middle link", got == mid,
          (got, said))
    # Long links (a 40 m mast of four 10 m links, 1.8-2.2 MHz: 3.3 m
    # segments, so NEC-2 grounds an end within 3.3 mm), its foot drawn 2 mm
    # up — over EMStudio's 1 mm, inside NEC-2's tolerance. Fed there, the
    # ground snap writes it on the plane and the writer feeds it at its base;
    # held by a level wire it stays 2 mm up and the writer would feed that
    # link at its CENTRE — so the port must stay on the middle link.
    mast = [FreeCAD.Vector(0, 0, 2.0 + 10000.0 * k) for k in range(5)]
    got, mid, said = moved_to(mast, band=(1.8e6, 2.2e6))
    check("a 40 m mast of 10 m links, foot 2 mm up (NEC-2 grounds it; the "
          "snap writes a fed base on the plane): fed at its foot",
          got == "Edge1", (got, said))
    got, mid, said = moved_to(mast, band=(1.8e6, 2.2e6), extra=[
        mast[0], mast[0] + FreeCAD.Vector(500.0, 0, 0)])
    check("  ...the same foot HELD by a level wire (the writer would feed "
          "that link at its centre): the middle link", got == mid,
          (got, said))
    # Both ends standing — one fed by the 1 mm rule, the other grounded by
    # NEC-2 alone (held 2 mm up on long links): two feet by EITHER rule, the
    # curve's arch case — the middle link, as v1.14.0.
    vee2 = [FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10000.0, 0, 10000.0),
            FreeCAD.Vector(20000.0, 0, 2.0)]
    got, mid, said = moved_to(vee2, band=(1.8e6, 2.2e6), extra=[
        vee2[2], vee2[2] + FreeCAD.Vector(500.0, 0, 0)])
    check("  ...an inverted V on long links: one foot on the plane, the "
          "other held 2 mm up (NEC-2's test alone): two feet, the middle "
          "link", got == mid, (got, said))
    vee = [FreeCAD.Vector(0, 0, 300), FreeCAD.Vector(100, 0, 0),
           FreeCAD.Vector(200, 0, 100), FreeCAD.Vector(300, 0, 300)]
    got, mid, said = moved_to(vee)
    check("a wire touching the ground only at an inner bend (both ends "
          "up): the middle link", got == mid, (got, said))

    # ---- 3. ... and Run Solver's NEC-2 preflight is what calls it --------
    # (emstudio/commands.py, before the model is built): Antenna from
    # Selection's free-space analysis, its solver then given a perfect
    # ground, Run pressed — the run goes ahead, fed at the whip's foot.
    from emstudio import commands as C

    # every path calls the ONE helper (review 4, finding 2); record what it
    # says — the real helper runs, this only keeps its lines
    real_say, told = fs.say_default_feeds, []

    def say_rec(a, s=None):
        lines = real_say(a, s)
        told.append(lines)
        return lines

    fs.say_default_feeds = say_rec
    doc, ana, sol, port, wire = afs(whip)
    sol.GroundType = perfect
    warned, real_warn = [], C._warn
    C._warn = lambda text: warned.append(text)
    try:
        go = C._RunSolver._nec2_preflight(ana, sol)
    finally:
        C._warn = real_warn
        fs.say_default_feeds = real_say
    check("Run Solver's preflight on it: the port moved to Edge1, its foot, "
          "before the model is built, and the run goes ahead",
          go is True and not warned
          and _port_edge(port) == [(wire.Name, ["Edge1"])],
          "{0} {1} {2}".format(go, warned[:1], _port_edge(port)))
    # finding 5: the Report-view line says WHY the port moved
    check("  ...the Report view says why: the port EMStudio placed follows "
          "this run's ground plane",
          told == [["EMStudio: the port EMStudio placed follows this run's "
                    "ground plane (over a ground plane): port 'AntennaFeed' "
                    "moved to Edge1 {0}".format(FOOT_WORDS)]], told)
    FreeCAD.closeDocument(doc.Name)

    # ---- 3b. ... and so do the other paths that solve the analysis -------
    # (review 4, finding 2): the System Matching Designer's antenna sweep
    # (Pro) and the co-site dialog's "From NEC2 matrix…" button re-place
    # the port BEFORE their confirm box — the confirm is stubbed to record
    # where the port is at that moment and to cancel, so no solve runs.
    # Both are reached headless: the dialogs' methods are called on a
    # stand-in for the dialog (they read only the document and, here,
    # nothing of the widget but the antenna picker). The Antenna Isolation
    # Matrix COMMAND needs FreeCADGui (the selection, the main window), so
    # it is covered in gui_smoke's _isolation_matrix instead.
    import types

    from emstudio.ui import run_gui
    from PySide import QtWidgets as _QtW

    def path_check(name, call, pair=False):
        doc, ana, sol, port, wire = afs(whip)
        if pair:
            # the matrix needs two antennas: a lifted rod with its own port
            other = doc.addObject("Part::Feature", "Other")
            other.Shape = Part.makePolygon([FreeCAD.Vector(600.0, 0, 200.0),
                                            FreeCAD.Vector(600.0, 0, 800.0)])
            mat = query.get_materials(ana)[0]
            mat.References = list(mat.References) + [(other, "")]
            P.makeLumpedPort(doc, ana, references=[(other, "Edge1")])
        sol.GroundType = perfect
        doc.recompute()
        FreeCAD.setActiveDocument(doc.Name)
        at_confirm, boxes, told[:] = [], [], []
        real = (run_gui.confirm_solve_work, run_gui.run_generic_gui)
        box = _QtW.QMessageBox
        real_boxes = {k: getattr(box, k)
                      for k in ("information", "warning", "critical")}

        def confirm(*a, **k):
            at_confirm.append(_port_edge(port))
            return False                      # cancel: nothing is solved

        run_gui.confirm_solve_work = confirm
        run_gui.run_generic_gui = lambda *a, **k: boxes.append("solve")
        for k in real_boxes:
            setattr(box, k, staticmethod(
                lambda *a, **kw: boxes.append(a[2] if len(a) > 2 else a)))
        fs.say_default_feeds = say_rec
        try:
            call(ana)
        finally:
            run_gui.confirm_solve_work, run_gui.run_generic_gui = real
            for k, v in real_boxes.items():
                setattr(box, k, v)
            fs.say_default_feeds = real_say
        check("{0}: the port EMStudio placed moved to Edge1 BEFORE its "
              "confirm box, and the move said".format(name),
              at_confirm == [[(wire.Name, ["Edge1"])]] and not boxes
              and len(told) == 1 and len(told[0]) == 1
              and told[0][0].endswith("moved to Edge1 " + FOOT_WORDS),
              "{0}; boxes {1}; said {2}".format(at_confirm, boxes, told))
        FreeCAD.closeDocument(doc.Name)

    try:
        from emstudio.ui import matching_dialog as md
    except ImportError:
        # EMStudioFree ships this gate but NOT the System Matching Designer
        # (Pro-only, §7): the check stands down on its own, as gui_smoke's
        # Pro checks do.
        md = None
        print("  skip  the System Matching Designer's antenna sweep — "
              "Pro-only, absent in this build")
    if md is not None:
        path_check("the System Matching Designer's antenna sweep (Pro)",
                   lambda a: md.SystemMatchingDialog._ingest_antenna(
                       types.SimpleNamespace(antenna=types.SimpleNamespace(
                           currentData=lambda: a.Name))))
    from emstudio.ui import cosite_dialog as cd

    path_check("the co-site dialog's From NEC2 matrix… button",
               lambda a: cd.CositeDialog._iso_from_matrix(
                   types.SimpleNamespace()), pair=True)

    # ---- 4. "Same treatment": a multi-edge wire the USER drew -------------
    # (AJ, 2026-10-26), picked for Antenna from Selection: EMStudio's port on
    # its middle edge, re-placed by Run Solver for each run's ground like a
    # derived wire model's — and the user's wire is never edited.
    def drawn(shape, radius=3.0):
        doc = FreeCAD.newDocument("foot_drawn")
        src = doc.addObject("Part::Feature", "Drawn")
        src.Shape = shape
        doc.recompute()
        props = sorted(src.PropertiesList)
        pts = [tuple(v.Point) for v in src.Shape.Vertexes]
        p = fs.plan(src.Shape, radius_mm=radius)
        ana, wire = fs.build(doc, src, p)
        return (doc, ana, query.get_solvers(ana)[0], query.get_ports(ana)[0],
                src, props, pts, wire)

    def untouched(src, props, pts):
        return (sorted(src.PropertiesList) == props
                and [tuple(v.Point) for v in src.Shape.Vertexes] == pts)

    doc, ana, sol, port, src, props, pts, wire = drawn(
        Part.makePolygon(whip))
    n = len(src.Shape.Edges)
    mid = "Edge{0}".format(n // 2 + 1)
    check("Antenna from Selection on a whip the USER drew as {0} edges: the "
          "wire used as drawn, EMStudio's port on its middle edge, marked "
          "on the port".format(n),
          wire is src and _port_edge(port) == [("Drawn", [mid])]
          and getattr(port, fs.FEED_MARK, None) == "Drawn." + mid,
          "{0}; mark {1}".format(_port_edge(port),
                                 getattr(port, fs.FEED_MARK, None)))
    sol.GroundType = perfect
    said = fs.place_default_feeds(ana, sol)
    card, w, seg, base = _fed(ana, sol)
    check("  ...given a perfect ground, Run Solver moves it to Edge1, fed at "
          "its base on the ground, and says so",
          _port_edge(port) == [("Drawn", ["Edge1"])]
          and card.startswith("EX 0,1,1,") and base is w["p1"]
          and abs(base[2]) < 1e-9
          and said == ["port 'AntennaFeed' moved to Edge1 {0}".format(
              FOOT_WORDS)], "{0}; {1}; {2}".format(_port_edge(port), card,
                                                   said))
    sol.GroundType = free
    said = fs.place_default_feeds(ana, sol)
    check("  ...back in free space, the middle edge again, v1.14.0's words",
          _port_edge(port) == [("Drawn", [mid])]
          and said == ["port 'AntennaFeed' moved to {0} {1}".format(
              mid, MIDDLE_WORDS)], said)
    check("  ...and the wire the user drew was never edited (no property "
          "added, not a vertex moved)", untouched(src, props, pts),
          sorted(set(src.PropertiesList) - set(props)))
    # moved by the user to ANOTHER object's edge of the same number: the
    # mark names the object, so this is the user's choice, not EMStudio's
    other = doc.addObject("Part::Feature", "Other")
    other.Shape = Part.makePolygon(
        [q + FreeCAD.Vector(500.0, 0, 0) for q in whip])
    mat = query.get_materials(ana)[0]
    mat.References = list(mat.References) + [(other, "")]
    port.References = [(other, mid)]
    sol.GroundType = perfect
    doc.recompute()
    check("  ...a port the user moved to ANOTHER wire's {0} (the same "
          "number) is never touched".format(mid),
          fs.place_default_feeds(ana, sol) == []
          and _port_edge(port) == [("Other", [mid])], _port_edge(port))
    FreeCAD.closeDocument(doc.Name)

    # Run Solver's own preflight, on a wire the user drew: an inverted L of
    # two edges, whose middle edge is its LEVEL TOP (v1.14.0 fed its centre)
    ell = Part.makePolygon([FreeCAD.Vector(0, 0, 0),
                            FreeCAD.Vector(0, 0, 500),
                            FreeCAD.Vector(500, 0, 500)])
    doc, ana, sol, port, src, props, pts, wire = drawn(ell)
    first = _port_edge(port)
    sol.GroundType = perfect
    warned, real_warn = [], C._warn
    C._warn = lambda text: warned.append(text)
    try:
        go = C._RunSolver._nec2_preflight(ana, sol)
    finally:
        C._warn = real_warn
    card, w, seg, base = _fed(ana, sol)
    check("an inverted L the user drew as two edges: built on Edge2 (its "
          "level top); Run Solver's preflight moves it to Edge1, the upright, "
          "fed at its base, and runs",
          first == [("Drawn", ["Edge2"])] and go is True and not warned
          and _port_edge(port) == [("Drawn", ["Edge1"])]
          and base is not None and abs(base[2]) < 1e-9
          and untouched(src, props, pts),
          "{0} -> {1}; {2}; go {3}".format(first, _port_edge(port), card, go))
    FreeCAD.closeDocument(doc.Name)

    # its foot drawn as a CURVE (a quarter arc standing on the ground, then a
    # level line): the arc edge is the foot, and the writer feeds the arc at
    # ITS foot chord (the curve rule)
    arc = Part.Arc(FreeCAD.Vector(0, 0, 0),
                   FreeCAD.Vector(300.0 * (1 - math.cos(math.pi / 4)), 0,
                                  300.0 * math.sin(math.pi / 4)),
                   FreeCAD.Vector(300.0, 0, 300.0)).toShape()
    top = Part.LineSegment(FreeCAD.Vector(300.0, 0, 300.0),
                           FreeCAD.Vector(700.0, 0, 300.0)).toShape()
    doc, ana, sol, port, src, props, pts, wire = drawn(Part.Wire([arc, top]))
    sol.GroundType = perfect
    fs.place_default_feeds(ana, sol)
    card, w, seg, base = _fed(ana, sol)
    check("a wire the user drew whose foot edge is an ARC: the port on the "
          "arc, fed on the arc's foot chord at its base",
          _port_edge(port) == [("Drawn", ["Edge1"])]
          and w["key"] == ("Drawn", "Edge1") and base is not None
          and abs(base[2]) < 1e-9, "{0}; {1}".format(_port_edge(port), card))
    FreeCAD.closeDocument(doc.Name)

    # one CURVE (a single edge) picked: the writer already feeds it at its
    # foot chord; the port stays on Edge1 and nothing is said
    doc, ana, sol, port, src, props, pts, wire = drawn(
        Part.makeHelix(80.0, 160.0, 30.0))
    sol.GroundType = perfect
    said = fs.place_default_feeds(ana, sol)
    card, w, seg, base = _fed(ana, sol)
    check("one curve picked (a helix, a single edge): the port stays on "
          "Edge1, nothing said, and the writer feeds it at its foot chord",
          said == [] and _port_edge(port) == [("Drawn", ["Edge1"])]
          and base is not None and abs(base[2]) < 1e-9, card)
    FreeCAD.closeDocument(doc.Name)

    # a CLOSED wire (a triangle resting near its seam on a level side 0.3 mm
    # up): a loop never stands on the ground ("As v1.14.0") — middle edge
    tri = Part.makePolygon([FreeCAD.Vector(0, 0, 0.3),
                            FreeCAD.Vector(300.0, 0, 0.3),
                            FreeCAD.Vector(150.0, 0, 300.0),
                            FreeCAD.Vector(0, 0, 0.3)])
    doc, ana, sol, port, src, props, pts, wire = drawn(tri)
    sol.GroundType = perfect
    said = fs.place_default_feeds(ana, sol)
    check("a CLOSED wire the user drew (a triangle near its seam): the "
          "middle edge stays, as v1.14.0",
          said == [] and _port_edge(port) == [("Drawn", ["Edge2"])],
          (said, _port_edge(port)))
    FreeCAD.closeDocument(doc.Name)

    # edges that do not run end to end (an upright on the ground and a
    # separate level piece): "its two ends" mean nothing — middle edge
    apart = Part.makeCompound([
        Part.LineSegment(FreeCAD.Vector(0, 0, 0),
                         FreeCAD.Vector(0, 0, 400)).toShape(),
        Part.LineSegment(FreeCAD.Vector(600, 0, 400),
                         FreeCAD.Vector(900, 0, 400)).toShape()])
    doc, ana, sol, port, src, props, pts, wire = drawn(apart)
    sol.GroundType = perfect
    said = fs.place_default_feeds(ana, sol)
    check("edges picked that do not run end to end: the middle edge stays",
          said == [] and _port_edge(port) == [("Drawn", ["Edge2"])],
          (said, _port_edge(port)))
    FreeCAD.closeDocument(doc.Name)

    # a port the USER placed on a polyline they drew (no mark): never moved
    doc = FreeCAD.newDocument("foot_user_poly")
    o = doc.addObject("Part::Feature", "UserWire")
    o.Shape = Part.makePolygon(whip)
    ana = A.makeAnalysis(doc)
    ana.FrequencyStart, ana.FrequencyStop = "200 MHz", "300 MHz"
    mat = M.makeMaterial(doc, ana, category="Metal (PEC)",
                         references=[(o, "")])
    mat.WireRadius = "3 mm"
    port = P.makeLumpedPort(doc, ana, references=[(o, "Edge17")])
    sol = S.makeSolverNEC2(doc, ana)
    sol.GroundType = perfect
    doc.recompute()
    check("a port the user placed themselves on a polyline they drew (no "
          "mark): Run Solver leaves it where they put it",
          fs.place_default_feeds(ana, sol) == []
          and _port_edge(port) == [("UserWire", ["Edge17"])])
    FreeCAD.closeDocument(doc.Name)


if __name__ == "__main__" or "FreeCAD" in sys.modules:
    # main() returns 0 (everything ran and passed) or _RC_SKIPPED (FreeCAD
    # absent); a failed check raises SystemExit with its own message. The skip
    # code can only arise under plain python3 -- freecadcmd always HAS FreeCAD
    # -- so the "sys.exit is unreliable under freecadcmd" caveat cannot apply
    # to it, and the distinct code survives to the caller.
    sys.exit(main())
