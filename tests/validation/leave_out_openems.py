# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: leaving a part out of a run, air that costs nothing, and
the port check that offers its own cure (v1.17.0).

**Why it exists.** A forum user (2026-12-31) wanted a patch and its reflector
out of a run so a probe could be tuned faster, and every way he tried failed:

* he HID them — EMStudio solves whatever has a material, visible or not;
* he SUPPRESSED them in FreeCAD — which works for a feature built on another
  one, but a Body whose first or only feature is suppressed keeps its last
  good solid, and EMStudio simulated that stale solid without a word;
* he set them to AIR — a thin dielectric plate is gridded finely over its
  whole face, so the run got eight times bigger (1.91 M -> 15.47 M cells,
  measured on his model) for two bodies that alter no field;
* and his port line ran 0.1 mm into the wall, which the run's notes said only
  afterwards.

What this holds, at the deck (nothing is solved, and openEMS itself is not
needed; SOLVER tier only because every check builds a FreeCAD document):

A. **Leave Out of Simulation** — ``analysis.LeftOut`` and
   ``objects.analysis.toggle_left_out``: a left-out part is passed over as if
   no material referenced it (the deck equals the unreferenced one, byte for
   byte but for the note), the run says so FIRST, and toggling back restores
   the first deck exactly.
B. **FreeCAD's Suppress** — a Body with every feature suppressed is left out
   and named; one with only its top feature suppressed is not touched.
   (Skipped, and said, on a FreeCAD with no ``Suppressed`` property: 0.21.)
C. **Idle air** — a material that is exactly free space and takes no space
   from another part gets no refinement and a NOTE; air that CARVES a
   dielectric (higher Priority) or ties with it keeps its cells.
D. **The port check** — ``writer.port_findings`` and
   ``ui.run_gui.confirm_ports``: Cancel stops, Run anyway changes nothing,
   Fix it turns on ``TrimToAir`` and the deck's port then ends ON the metal —
   the very deck of the same model drawn correctly.

⚠ **Not proved here:** that a trimmed port SOLVES like a correctly drawn one
(it is the same deck, D4, and coax_probe_waveguide_openems solves that deck);
the dialog's own buttons (a person's click; ``ask`` stands in for it).

Run:  freecadcmd tests/run_gate.py tests/validation/leave_out_openems.py
"""

import os
import re
import shutil
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []


def check(name, ok, detail=""):
    print("  %s %s%s" % ("ok  " if ok else "FAIL", name,
                         (" — " + str(detail)) if detail else ""))
    if not ok:
        FAILURES.append(name)


def _model(tag, line_from=1.5, plate="box"):
    """A wall, a pin 1 mm above it, a port line across the gap (drawn from
    z = ``line_from``: 2.0 is the wall's face, lower runs INTO the wall), and
    a thin plate well off to one side with a material of its own.

    ``plate``: "box" (a Part::Box), "holed" (the same with a round hole: an
    irregular solid), "body1" (a PartDesign Body of one Pad) or
    "body2" (a Body of two Pads, the second on top of the first)."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as Mt
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as S

    V = FreeCAD.Vector
    doc = FreeCAD.newDocument("LeaveOut" + tag)
    wall = doc.addObject("Part::Box", "Wall")
    wall.Length, wall.Width, wall.Height = 10, 10, 2
    pin = doc.addObject("Part::Box", "Pin")
    pin.Length, pin.Width, pin.Height = 1, 1, 5
    pin.Placement.Base = V(4.5, 4.5, 3)
    line = doc.addObject("Part::Feature", "PortLine")
    line.Shape = Part.makeLine(V(5, 5, line_from), V(5, 5, 3))
    if plate == "box":
        pl = doc.addObject("Part::Box", "Plate")
        pl.Length, pl.Width, pl.Height = 40, 40, 1
        pl.Placement.Base = V(30, -15, 0)
    elif plate == "holed":
        # a hole makes it an IRREGULAR solid: the kind the writer refines
        # part by part (a plain box is written as a box and never blanketed)
        pl = doc.addObject("Part::Feature", "Plate")
        pl.Shape = Part.makeBox(40, 40, 1, V(30, -15, 0)).cut(
            Part.makeCylinder(4, 1, V(50, 5, 0)))
    else:
        pl = doc.addObject("PartDesign::Body", "Plate")
        sk = pl.newObject("Sketcher::SketchObject", "PlateSketch")
        pts = [V(30, -15, 0), V(70, -15, 0), V(70, 25, 0), V(30, 25, 0)]
        for i in range(4):
            sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4]), False)
        pad = pl.newObject("PartDesign::Pad", "PlatePad")
        pad.Profile = sk
        pad.Length = 1.0
        if plate == "body2":
            sk2 = pl.newObject("Sketcher::SketchObject", "BossSketch")
            sk2.Placement.Base = V(0, 0, 1)
            q = [V(40, 0, 0), V(50, 0, 0), V(50, 10, 0), V(40, 10, 0)]
            for i in range(4):
                sk2.addGeometry(Part.LineSegment(q[i], q[(i + 1) % 4]), False)
            boss = pl.newObject("PartDesign::Pad", "BossPad")
            boss.Profile = sk2
            boss.Length = 1.0
    ana = A.makeAnalysis(doc)
    ana.FrequencyStart, ana.FrequencyStop = "9 GHz", "11 GHz"
    ana.FrequencyPoints = 5
    ana.MeshResolution = 20
    metal = Mt.makeMaterial(doc, ana, name="Metal")
    metal.References = [(wall, ""), (pin, "")]
    pmat = Mt.makeMaterial(doc, ana, name="PlateMat")
    pmat.References = [(pl, "")]
    port = P.makeLumpedPort(doc, ana, name="Feed", direction="+Z")
    port.References = [(line, "")]
    sol = S.makeSolverOpenEMS(doc, ana)
    sol.ComputeFarField = False
    sol.NearFieldPlane = "None"
    doc.recompute()
    return {"doc": doc, "ana": ana, "sol": sol, "wall": wall, "pin": pin,
            "line": line, "plate": pl, "metal": metal, "pmat": pmat,
            "port": port}


def _deck(m, work, tag):
    """(text, notes, warnings) of the deck written for model ``m``. One work
    folder per tag, emptied first: a deck names its STL files by path."""
    from emstudio.solvers.openems import writer as wr

    wd = os.path.join(work, tag)
    shutil.rmtree(wd, ignore_errors=True)
    os.makedirs(wd)
    deck = wr.write_deck(m["ana"], m["sol"], wd)[0]
    with open(deck, encoding="utf-8") as fh:
        text = fh.read().replace(wd, "<work>")
    got = wr.deck_model_notes(deck)
    return (text, [t for lvl, t in got if lvl == "note"],
            [t for lvl, t in got if lvl == "warning"])


def _without(text, *needles):
    """The deck minus every line holding one of ``needles`` (a note that is
    the only intended difference between two decks)."""
    # ...and minus the notes block's heading and blank lines: a deck with
    # no note at all has no such heading, and that is not a difference in
    # what it solves.
    return "\n".join(ln for ln in text.splitlines()
                     if ln.strip() and "# EMStudio model notes" not in ln
                     and not any(n in ln for n in needles))


def _port_line(text):
    m = re.search(r"AddLumpedPort\(1, [^,]+, \[([^\]]+)\], \[([^\]]+)\]", text)
    return ([float(x) for x in m.group(1).split(",")],
            [float(x) for x in m.group(2).split(",")]) if m else None


def _cells(m):
    from emstudio.solvers.openems import writer as wr

    g = wr.grid_estimate(m["ana"], m["sol"])
    n = g["lines"]
    return n[0] * n[1] * n[2], tuple(round(e, 6) for e in g["extent_mm"])


def main():
    try:
        import FreeCAD
    except ImportError:
        print("SKIP: this gate builds FreeCAD documents — run it under "
              "freecadcmd (tests/run_gate.py).")
        return 0

    import Part

    from emstudio.model import snapshot
    from emstudio.objects import analysis as A
    from emstudio.objects import material as Mt
    from emstudio.objects import query
    from emstudio.solvers.openems import writer as wr
    from emstudio.ui import run_gui

    work = tempfile.mkdtemp(prefix="emstudio_leave_out_")
    try:
        # ------------------------------------------------------------ A
        m = _model("A", line_from=2.0)
        base, base_notes, base_warn = _deck(m, work, "a")
        n_base, ext_base = _cells(m)
        check("A1. the model as drawn: the plate's material is in the deck, "
              "nothing is left out, the exact port line draws no WARNING",
              "PlateMat" in base and not query.left_out_report(m["ana"])
              and not any("left out" in t for t in base_notes)
              and not base_warn, base_warn[:1])

        said = A.toggle_left_out(m["ana"], [m["plate"]])
        out, out_notes, _w = _deck(m, work, "a")
        n_out, ext_out = _cells(m)
        check("A2. Leave Out of Simulation: the analysis lists the plate by "
              "name, its material is gone from the deck, the model is "
              "smaller, and the run says so FIRST among its notes",
              [e.split("|")[0] for e in m["ana"].LeftOut] == [m["plate"].Name]
              and list(m["ana"].LeftOut) == [query.left_out_entry(m["plate"])]
              and "PlateMat" not in out and n_out < n_base
              and ext_out[0] < ext_base[0]
              and bool(out_notes) and "left out of this run: 'Plate'" in out_notes[0]
              and "left out of the simulation: 'Plate'" in said,
              (list(m["ana"].LeftOut), n_base, n_out, out_notes[:1]))

        check("A2b. BOTH of query's readings pass the part over — the plain "
              "one Elmer, Palace and NEC-2 read, and the part-by-part one "
              "openEMS reads — while the wall's material reads as before",
              list(query.resolved_references(m["pmat"])) == []
              and query.reference_leaves(m["pmat"])[0] == []
              and len(list(query.resolved_references(m["metal"]))) == 2
              and len(query.reference_leaves(m["metal"])[0]) == 2)

        snap_ana, snap_sol = snapshot.take(m["ana"], m["sol"])
        wd = os.path.join(work, "a")
        shutil.rmtree(wd)
        os.makedirs(wd)
        with open(wr.write_deck(snap_ana, snap_sol, wd)[0], encoding="utf-8") as fh:
            snap = fh.read().replace(wd, "<work>")
        check("A3. a RUN's copy of the analysis writes the very same deck, "
              "note included (the copy has no document to ask)",
              snap == out)

        ref = _model("Aref", line_from=2.0)
        ref["pmat"].References = []
        ref["doc"].recompute()
        unref = _deck(ref, work, "a")[0]
        check("A4. left out IS 'as if no material referenced it': the deck "
              "equals the one with the plate's reference removed, byte for "
              "byte but for the note",
              _without(out, "left out of this run") == _without(unref),
              [(a, b) for a, b in zip(_without(out, "left out of this run").splitlines(),
                                      _without(unref).splitlines()) if a != b][:2])

        m["port"].References = [(m["plate"], "Edge1")]
        m["doc"].recompute()
        span = wr._port_span(m["port"])
        m["port"].References = [(m["line"], "")]
        m["doc"].recompute()
        check("A5. only materials and coils honour it: a PORT on an edge of "
              "the left-out plate still reads where that edge is",
              span is not None and span[0][0] >= 30.0 - 1e-9, span)

        m["ana"].LeftOut = list(m["ana"].LeftOut) + ["NoSuchObject"]
        rep = query.left_out_report(m["ana"])
        check("A6. a name whose object is gone is passed over, not an error",
              [r[0] for r in rep] == ["Plate"] and rep[0][1] == query.LEFT_OUT,
              rep)

        said = A.toggle_left_out(m["ana"], [m["plate"]])
        back = _deck(m, work, "a")[0]
        check("A7. the same click again puts it back: the list is empty "
              "(the stale name went too) and the deck is the first deck, "
              "byte for byte",
              list(m["ana"].LeftOut) == [] and back == base
              and "back in the simulation: 'Plate'" in said,
              list(m["ana"].LeftOut))

        parts = A.parts_of_selection([m["pmat"], m["port"], m["ana"], m["wall"]])
        check("A8. what a selection means: a material stands for the parts "
              "it holds, a port and the analysis for nothing, a body for "
              "itself",
              [p.Name for p in parts] == [m["plate"].Name, m["wall"].Name],
              [p.Name for p in parts])

        A.toggle_left_out(m["ana"], [m["plate"]])
        said = A.toggle_left_out(m["ana"], [m["plate"], m["pin"]])
        check("A9. a mixed selection (one out, one in) ends ALL out, never "
              "half and half",
              sorted(e.split("|")[0] for e in m["ana"].LeftOut)
              == sorted([m["plate"].Name, m["pin"].Name])
              and "left out of the simulation" in said, list(m["ana"].LeftOut))
        # --- the one review round's findings, each held ---
        m["ana"].LeftOut = []
        ghost = m["doc"].addObject("Part::Box", "Ghost")
        ghost.Placement.Base = FreeCAD.Vector(-40, 0, 0)
        m["doc"].recompute()
        A.toggle_left_out(m["ana"], [ghost])
        old_entry = list(m["ana"].LeftOut)
        m["doc"].removeObject("Ghost")
        reborn = m["doc"].addObject("Part::Box", "Ghost")
        reborn.Placement.Base = FreeCAD.Vector(-40, 0, 0)
        gmat = Mt.makeMaterial(m["doc"], m["ana"], name="GhostMat")
        gmat.References = [(reborn, "")]
        m["doc"].recompute()
        check("A11. a NEW part that takes a deleted part's name is not born "
              "left out (FreeCAD reuses names; the entry carries the old "
              "object's number and no longer matches)",
              reborn.Name == "Ghost" and old_entry == list(m["ana"].LeftOut)
              and len(query.reference_leaves(gmat)[0]) == 1
              and query.left_out_report(m["ana"]) == [],
              (reborn.Name, old_entry, query.left_out_report(m["ana"])))
        said = A.toggle_left_out(m["ana"], [reborn])
        check("A11b. ...and leaving the new one out replaces the dead entry",
              list(m["ana"].LeftOut) == [query.left_out_entry(reborn)]
              and query.left_out_report(m["ana"]) == [("Ghost", query.LEFT_OUT)],
              list(m["ana"].LeftOut))
        m["ana"].LeftOut = []

        arm_a = m["doc"].addObject("Part::Box", "ArmA")
        arm_a.Length, arm_a.Width, arm_a.Height = 20, 2, 2
        arm_a.Placement.Base = FreeCAD.Vector(-80, 0, 0)
        arm_b = m["doc"].addObject("Part::Box", "ArmB")
        arm_b.Length, arm_b.Width, arm_b.Height = 2, 20, 2
        arm_b.Placement.Base = FreeCAD.Vector(-80, 0, 0)
        fused = m["doc"].addObject("Part::MultiFuse", "Fused")
        fused.Shapes = [arm_a, arm_b]
        gmat.References = [(fused, "")]
        m["doc"].recompute()
        A.toggle_left_out(m["ana"], [arm_b])
        fz, fz_notes, fz_warn = _deck(m, work, "a")
        check("A12. an ingredient of a fused solid CANNOT be left out on its "
              "own, and the run says so: a WARNING naming it and the solid "
              "that holds it, and NO note claiming the solver does not see "
              "it",
              any("'ArmB' is on the Leave Out of Simulation list but it is "
                  "NOT left out" in t and "'Fused'" in t for t in fz_warn)
              and not any("left out of this run" in t for t in fz_notes)
              and query.left_out_report(m["ana"]) == [], (fz_warn[:1], fz_notes[:1]))
        m["ana"].LeftOut = []
        m["doc"].removeObject("Fused")
        gmat.References = []

        loose = m["doc"].addObject("Part::Feature", "LooseLine")
        loose.Shape = Part.makeLine(FreeCAD.Vector(0, 0, 50), FreeCAD.Vector(0, 0, 60))
        m["doc"].recompute()
        check("A13. something that is not a part (a loose line, the port's "
              "own line) is not taken as a part to leave out",
              A.parts_of_selection([loose, m["line"], m["wall"]]) == [m["wall"]])

        ana2 = A.makeAnalysis(m["doc"], name="Second")
        mat2 = Mt.makeMaterial(m["doc"], ana2, name="SecondMat")
        mat2.References = [(arm_a, "")]
        m["doc"].recompute()
        check("A14. WHICH analysis: the one whose material holds the part, "
              "not the first in the document",
              A.analyses_using(m["doc"], [arm_a]) == [ana2]
              and A.analyses_using(m["doc"], [m["wall"]]) == [m["ana"]]
              and A.analyses_using(m["doc"], [loose]) == [])
        m["doc"].removeObject(mat2.Name)
        m["doc"].removeObject(ana2.Name)

        A.toggle_left_out(m["ana"], [m["wall"], m["pin"], m["plate"]])
        try:
            _deck(m, work, "a")
            refusal = ""
        except Exception as exc:                           # noqa: BLE001
            refusal = str(exc)
        check("A15. with EVERY part left out the refusal says that, not "
              "'no geometry'",
              "every part is left out of this run" in refusal
              and "'Wall'" in refusal, refusal[:200])
        m["ana"].LeftOut = []

        A.toggle_left_out(m["ana"], [m["plate"]])
        saved = os.path.join(work, "saved.FCStd")
        m["doc"].saveAs(saved)
        name, sol_name = m["doc"].Name, m["sol"].Name
        FreeCAD.closeDocument(name)
        m["doc"] = FreeCAD.openDocument(saved)
        for k, n in (("ana", "EMAnalysis"), ("plate", "Plate"), ("pmat", "PlateMat"),
                     ("wall", "Wall"), ("pin", "Pin"), ("line", "PortLine"),
                     ("metal", "Metal"), ("port", "Feed"), ("sol", sol_name)):
            m[k] = m["doc"].getObject(n)
        check("A16. saved and opened again, the part is still left out (the "
              "object number in the entry is saved with the document)",
              query.left_out_report(m["ana"]) == [("Plate", query.LEFT_OUT)]
              and query.reference_leaves(m["pmat"])[0] == [],
              (list(m["ana"].LeftOut), query.left_out_report(m["ana"])))

        # a part left out INSIDE a group that a material references whole
        m["ana"].LeftOut = []
        grp = m["doc"].addObject("App::DocumentObjectGroup", "Feed")
        extra = m["doc"].addObject("Part::Box", "Stub")
        extra.Length, extra.Width, extra.Height = 2, 2, 2
        extra.Placement.Base = FreeCAD.Vector(-20, 0, 0)
        grp.addObject(m["plate"])
        grp.addObject(extra)
        m["pmat"].References = [(grp, "")]
        m["doc"].recompute()
        both = sorted(r["label"] for r in query.reference_leaves(m["pmat"])[0])
        A.toggle_left_out(m["ana"], [extra])
        one = sorted(r["label"] for r in query.reference_leaves(m["pmat"])[0])
        plain = [getattr(o, "Name", "?") for o, _s, _sub
                 in query.resolved_references(m["pmat"])]
        check("A10. a part left out INSIDE a group the material references "
              "whole is passed over too, in BOTH of query's readings; the "
              "group's other part stays, and the note names the part",
              len(both) == 2 and len(one) == 1 and "Plate" in one[0]
              and not any("Stub" in x for x in one) and plain == ["Plate"]
              and query.left_out_report(m["ana"]) == [("Stub", query.LEFT_OUT)],
              (both, one, plain, query.left_out_report(m["ana"])))
        FreeCAD.closeDocument(m["doc"].Name)
        FreeCAD.closeDocument(ref["doc"].Name)

        # ------------------------------------------------------------ B
        b1 = _model("B1", line_from=2.0, plate="body1")
        pad = b1["doc"].getObject("PlatePad")
        if not hasattr(pad, "Suppressed"):
            print("  NOTE B. this FreeCAD has no 'Suppressed' property on a "
                  "feature (0.21): nothing to honour, checks B1-B3 not run.")
        else:
            with_plate = _deck(b1, work, "b")[0]
            check("B0. a PartDesign Body's feature picked in the 3-D view "
                  "stands for its Body (the Body is what a material holds)",
                  [p.Name for p in A.parts_of_selection([pad])] == [b1["plate"].Name])
            pad.Suppressed = True
            b1["doc"].recompute()
            stale = (not b1["plate"].Shape.isNull()
                     and b1["plate"].Shape.Volume > 1.0)
            print("  note B. FreeCAD after suppressing the Body's ONLY "
                  "feature: the Body's own shape is %s (the stale solid this "
                  "gate exists for)." % ("STILL THERE" if stale else "gone"))
            sup, sup_notes, _w = _deck(b1, work, "b")
            check("B1. a Body with EVERY feature suppressed is left out of "
                  "the run and named, with FreeCAD's suppression as the "
                  "reason",
                  query.fully_suppressed(b1["plate"]) and "PlateMat" not in sup
                  and "PlateMat" in with_plate and bool(sup_notes)
                  and "'Plate' (" + query.SUPPRESSED + ")" in sup_notes[0],
                  sup_notes[:1])
            grp = b1["doc"].addObject("App::DocumentObjectGroup", "Feed")
            grp.addObject(b1["plate"])
            b1["pmat"].References = [(grp, "")]
            b1["doc"].recompute()
            check("B1b. the same Body reached THROUGH a group the material "
                  "references whole: passed over, and NAMED (the first "
                  "version dropped it without a word)",
                  query.reference_leaves(b1["pmat"])[0] == []
                  and query.left_out_report(b1["ana"]) == [("Plate", query.SUPPRESSED)],
                  query.left_out_report(b1["ana"]))
            grp.removeObject(b1["plate"])
            b1["pmat"].References = [(b1["plate"], "")]
            pad.Suppressed = False
            b1["doc"].recompute()
            check("B2. un-suppressed, it is back: the first deck, byte for "
                  "byte", _deck(b1, work, "b")[0] == with_plate)

            b2 = _model("B2", line_from=2.0, plate="body2")
            b2["doc"].getObject("BossPad").Suppressed = True
            b2["doc"].recompute()
            top, top_notes, _w = _deck(b2, work, "b2")
            check("B3. only the TOP feature suppressed: FreeCAD's own shape "
                  "is right, the Body stays in the run, nothing is said",
                  not query.fully_suppressed(b2["plate"]) and "PlateMat" in top
                  and not any("left out" in t for t in top_notes),
                  (query.fully_suppressed(b2["plate"]), "PlateMat" in top,
                   top_notes[:1]))
            FreeCAD.closeDocument(b2["doc"].Name)
        FreeCAD.closeDocument(b1["doc"].Name)

        # ------------------------------------------------------------ C
        c = _model("C", line_from=2.0, plate="holed")
        n_metal, ext_metal = _cells(c)
        c["pmat"].Category = "Dielectric"
        c["pmat"].RelPermittivity = 1.0001          # NOT free space
        c["doc"].recompute()
        n_diel = _cells(c)[0]
        diel_deck = _deck(c, work, "c")[0]
        c["pmat"].RelPermittivity = 1.0             # free space
        c["doc"].recompute()
        air, air_notes, _w = _deck(c, work, "c")
        n_air, ext_air = _cells(c)
        check("C1. a plate of AIR that takes no space from another part: a "
              "NOTE naming its material, the model the same size, and none "
              "of the cells a real thin dielectric plate costs",
              any("material 'PlateMat' is air" in t for t in air_notes)
              and ext_air == ext_metal and n_air < n_diel
              and "PlateMat" in air,
              (n_metal, n_diel, n_air, air_notes[:1]))
        thin = "np.linspace(0, 1, 5)"       # the plate's 1 mm, five lines
        check("C1c. ...nor the five grid lines a thin dielectric gets "
              "through its thickness (the real dielectric's deck has them)",
              thin in diel_deck and thin not in air,
              (diel_deck.count("np.linspace("), air.count("np.linspace(")))
        check("C1b. ...and that real dielectric plate DID cost them (the "
              "comparison above is not between two equal numbers)",
              n_diel > 1.5 * n_air, (n_diel, n_air))

        # air CARVING a dielectric: the plate becomes a lens, a small air
        # pocket inside it wins on Priority, so its faces are the model
        c["pmat"].RelPermittivity = 2.5
        import FreeCAD as _F
        pocket = c["doc"].addObject("Part::Box", "Pocket")
        pocket.Length, pocket.Width, pocket.Height = 6, 6, 1
        pocket.Placement.Base = _F.Vector(45, 0, 0)
        amat = Mt.makeMaterial(c["doc"], c["ana"], name="PocketAir")
        amat.Category = "Dielectric"
        amat.RelPermittivity = 1.0
        amat.References = [(pocket, "")]
        amat.Priority = int(c["pmat"].Priority) + 1
        c["doc"].recompute()
        notes_hi = _deck(c, work, "c")[1]
        amat.Priority = int(c["pmat"].Priority)
        c["doc"].recompute()
        notes_tie = _deck(c, work, "c")[1]
        amat.Priority = int(c["pmat"].Priority) - 1
        c["doc"].recompute()
        notes_lo = _deck(c, work, "c")[1]
        check("C2. air that CARVES a dielectric (higher Priority) is a real "
              "instruction and keeps its cells: no idle-air NOTE; nor at a "
              "TIE (openEMS's undefined case); with the LOWER Priority the "
              "dielectric wins everywhere, so the air is idle and says so",
              not any("'PocketAir' is air" in t for t in notes_hi)
              and not any("'PocketAir' is air" in t for t in notes_tie)
              and any("'PocketAir' is air" in t for t in notes_lo),
              (len(notes_hi), len(notes_tie), len(notes_lo)))
        sheet = c["doc"].addObject("Part::Plane", "SheetPatch")
        sheet.Length, sheet.Width = 20, 20
        sheet.Placement.Base = _F.Vector(-60, 0, 0)
        smat = Mt.makeMaterial(c["doc"], c["ana"], name="SheetMetal")
        smat.References = [(sheet, "")]
        slot = c["doc"].addObject("Part::Box", "Slot")
        slot.Length, slot.Width, slot.Height = 10, 2, 2
        slot.Placement.Base = _F.Vector(-55, 9, -1)
        slmat = Mt.makeMaterial(c["doc"], c["ana"], name="SlotAir")
        slmat.Category = "Dielectric"
        slmat.RelPermittivity = 1.0
        slmat.References = [(slot, "")]
        slmat.Priority = int(smat.Priority) + 5
        c["doc"].recompute()
        notes_slot = _deck(c, work, "c")[1]
        check("C3. air cut ACROSS a zero-thickness metal sheet at the higher "
              "Priority is a slot, not idle air (a sheet has no volume for "
              "the overlap test to find)",
              not any("'SlotAir' is air" in t for t in notes_slot),
              [t[:60] for t in notes_slot if "is air" in t])
        FreeCAD.closeDocument(c["doc"].Name)

        # ------------------------------------------------------------ D
        good = _model("Dgood", line_from=2.0)
        exact = _deck(good, work, "d")[0]
        n_exact = _cells(good)[0]
        check("D0. the line drawn wall to pin exactly: the check has nothing "
              "to say and asks nothing",
              wr.port_findings(good["ana"]) == []
              and run_gui.confirm_ports(None, good["ana"], good["sol"],
                                        ask=lambda *_a: "cancel") is True)

        d = _model("D", line_from=1.5)
        found = wr.port_findings(d["ana"])
        check("D1. the line drawn 0.5 mm into the wall: one finding, marked "
              "fixable, naming the port object and the depth",
              len(found) == 1 and found[0]["fixable"] and found[0]["kind"] == "dig"
              and found[0]["name"] == d["port"].Name
              and "0.5 mm into 'Wall'" in found[0]["text"]
              and not found[0]["text"].startswith("EMStudio:"), found)

        asked = []

        def ask(answer):
            def _ask(texts, fixable):
                asked.append((list(texts), fixable))
                return answer
            return _ask

        r_cancel = run_gui.confirm_ports(None, d["ana"], d["sol"], ask=ask("cancel"))
        r_run = run_gui.confirm_ports(None, d["ana"], d["sol"], ask=ask("run"))
        check("D2. Cancel stops the solve and Run anyway lets it go; neither "
              "changes the model, and the question offered the fix",
              r_cancel is False and r_run is True
              and not bool(d["port"].TrimToAir) and len(asked) == 2
              and asked[0][1] is True and "Port 1: its line runs" in asked[0][0][0],
              (r_cancel, r_run, asked[:1]))
        as_drawn, _n, warn_drawn = _deck(d, work, "d")
        check("D3. run anyway: the deck holds the line AS DRAWN (z 1.5 to 3) "
              "and the WARNING",
              _port_line(as_drawn) == ([5.0, 5.0, 1.5], [5.0, 5.0, 3.0])
              and any("0.5 mm into 'Wall'" in t for t in warn_drawn),
              _port_line(as_drawn))

        r_fix = run_gui.confirm_ports(None, d["ana"], d["sol"], ask=ask("fix"))
        fixed, fixed_notes, fixed_warn = _deck(d, work, "d")
        check("D4. Fix it: TrimToAir is on, the solve goes ahead, the port "
              "now ends ON the wall, the WARNING is gone, a NOTE says what "
              "was done — and the deck IS the correctly drawn model's deck",
              r_fix is True and bool(d["port"].TrimToAir)
              and not any("into 'Wall'" in t for t in fixed_warn)
              and any("TrimToAir" in t and "port 1" in t for t in fixed_notes)
              and _without(fixed, "TrimToAir") == _without(exact),
              (_port_line(fixed), fixed_warn[:1]))
        check("D5. after the fix the check is silent (asked again, it asks "
              "nothing) and the grid estimate is the correct model's",
              wr.port_findings(d["ana"]) == []
              and run_gui.confirm_ports(None, d["ana"], d["sol"],
                                        ask=ask("cancel")) is True
              and len(asked) == 3 and _cells(d)[0] == n_exact,
              (len(asked), _cells(d)[0], n_exact))

        d["port"].TrimToAir = False
        d["doc"].recompute()
        check("D6. the switch off again gives the drawn line back, byte for "
              "byte", _deck(d, work, "d")[0] == as_drawn)

        d["line"].Shape = Part.makeLine(FreeCAD.Vector(5, 5, 0.5),
                                        FreeCAD.Vector(5, 5, 1.5))
        d["doc"].recompute()
        short = wr.port_findings(d["ana"])
        asked[:] = []
        r_short = run_gui.confirm_ports(None, d["ana"], d["sol"], ask=ask("fix"))
        check("D7. a line wholly INSIDE the wall is not fixable: the "
              "question offers no fix, and an answer of 'fix' is not taken "
              "as leave to run",
              len(short) == 1 and not short[0]["fixable"]
              and asked and asked[0][1] is False and r_short is False
              and not bool(d["port"].TrimToAir), (short, r_short))

        d["port"].TrimToAir = True
        d["doc"].recompute()
        _t, _n, warn_in = _deck(d, work, "d")
        check("D8. ...and TrimToAir on such a port trims nothing: the "
              "shorted-port WARNING stands",
              any("INSIDE the metal of 'Wall'" in t for t in warn_in),
              warn_in[:1])

        two = _model("D2", line_from=1.5)
        from emstudio.objects import ports as P
        bad_line = two["doc"].addObject("Part::Feature", "BuriedLine")
        bad_line.Shape = Part.makeLine(FreeCAD.Vector(2, 2, 0.5),
                                       FreeCAD.Vector(2, 2, 1.5))
        p2 = P.makeLumpedPort(two["doc"], two["ana"], name="Buried", direction="+Z")
        p2.References = [(bad_line, "")]
        p2.PortNumber = 2
        p2.Excited = False
        two["doc"].recompute()
        asked[:] = []
        answers = ["fix", "cancel"]
        r_two = run_gui.confirm_ports(
            None, two["ana"], two["sol"],
            ask=lambda texts, fixable: (asked.append((list(texts), fixable))
                                        or answers[len(asked) - 1]))
        check("D10. one port dug in and one shorted: Fix it cures the first "
              "and the question COMES BACK for the second with no fix on "
              "offer; Cancel there stops the run",
              r_two is False and len(asked) == 2 and asked[0][1] is True
              and len(asked[0][0]) == 2 and asked[1][1] is False
              and len(asked[1][0]) == 1 and asked[1][0][0].startswith("Port 2:")
              and bool(two["port"].TrimToAir) and not bool(p2.TrimToAir),
              (r_two, [(len(t), f) for t, f in asked]))
        FreeCAD.closeDocument(two["doc"].Name)

        class _Other(object):
            EMStudioType = "EMStudio::SolverNEC2"

        check("D9. another solver is not asked at all",
              run_gui.confirm_ports(None, d["ana"], _Other(),
                                    ask=lambda *_a: "cancel") is True)
        FreeCAD.closeDocument(d["doc"].Name)
        FreeCAD.closeDocument(good["doc"].Name)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return _done()


def _done():
    if FAILURES:
        print("LEAVE OUT GATE FAILED (%d)" % len(FAILURES))
        return 1
    print("LEAVE OUT GATE PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
