# SPDX-License-Identifier: LGPL-2.1-or-later
"""SOLVER gate: Auto-Fine Mesh closes a leaking wall and puts inner walls on the grid.

``auto_fine_mesh`` (FAST) pins the refinement PLAN. This gate is the physics
the plan exists for, through the product's own runner, with the failure it
cures RUN as a negative control each time — a gate that only solved the good
case could not say whether the switch did anything.

**1. The switch itself.** A new analysis has ``AutoFineMesh`` on; an analysis
restored from a document saved before the property existed has it off (the
owner's ruling, 2026-12-30: a saved model keeps the grid its results were
computed on).

**2. A thin curved wall.** A 22 mm pipe with a 0.9 mm wall, fed by a TE11
round waveguide port, with a plastic lens (eps_r 2.7) in its mouth, at
10.5 GHz and MeshResolution 20. At one cell across the wall the wall is a
staircase with holes and LEAKS:

    switch off   on axis -10.6 dBi, straight back -10.6 dBi   (a null ON AXIS)
    switch on    on axis   8.28 dBi, straight back -21.1 dBi
    reference    on axis   8.30 dBi  (MeshResolution 40, measured 2026-12-31)

**3. Walls inside an irregular solid.** A WR-90 guide cut from one block
(four inner walls and a back short that are nobody's bounding box) with a
1.27 mm square probe pin 6 mm ahead of the back short, its 50 ohm port across
the 1 mm gap at the wall. Frequency of best match:

    switch off, MeshResolution 20          10.88 GHz   (walls up to half a cell off)
    switch on,  MeshResolution 20          11.40 GHz
    switch on,  MeshResolution 30/40/60    11.26 / 11.44 / 11.30 GHz

(measured 2027-01-01). ⚠ An earlier "converged 11.12-11.22 GHz" was taken on
grids without the wall lines and is NOT the reference. The pin itself is
left alone here: a conductor a lumped port sits on keeps its grid.

⚠ The windows below are wider than any one run's digits on purpose: an
openEMS solve stops on a wall-clock check and is not repeatable to the last
figure (never compare two solves' digits).

⚠ What this gate does NOT prove: the dielectric rule's accuracy (measured
against transmission-line theory on a slab, recorded beside the constants in
the writer, not re-run here), or that two cells is enough for every wall.

Run:  freecadcmd tests/run_gate.py tests/validation/auto_fine_openems.py
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

FAILURES = []
N = [0]


def check(msg, ok, detail=""):
    N[0] += 1
    print(("  ok   " if ok else "  FAIL ") + msg + ((" — " + str(detail)) if detail else ""))
    if not ok:
        FAILURES.append(msg)


def _lens_feed(FreeCAD, Part, auto_fine):
    from emstudio.objects import analysis as A, material as Mt, ports as P, solver_objs as S
    V = FreeCAD.Vector
    r_bore, r_out, z_back = 10.1, 11.0, -62.0
    doc = FreeCAD.newDocument("af_lens")
    pipe = doc.addObject("Part::Feature", "Pipe")
    pipe.Shape = Part.makeCylinder(r_out, -z_back, V(0, 0, z_back)).cut(
        Part.makeCylinder(r_bore, -z_back - 1.0, V(0, 0, z_back + 2.0)))
    face = doc.addObject("Part::Feature", "PortFace")
    face.Shape = Part.Face(Part.Wire(Part.makeCircle(r_bore, V(0, 0, z_back + 14.8))))
    # three matching steps inside the bore and a hemisphere on the mouth
    prof = [(0, -20.181), (2.94, -20.181), (2.94, -10.881), (6.37, -10.881),
            (6.37, -4.65), (r_bore, -4.65), (r_bore, 0.0), (0, 0.0), (0, -20.181)]
    lens = doc.addObject("Part::Feature", "Lens")
    lens.Shape = Part.Face(Part.makePolygon([V(r, 0, z) for r, z in prof])).revolve(
        V(0, 0, 0), V(0, 0, 1), 360).fuse(
            Part.makeSphere(11.0, V(0, 0, 0), V(0, 0, 1), 0, 90, 360)).removeSplitter()
    ana = A.makeAnalysis(doc)
    born_on = bool(ana.AutoFineMesh)
    ana.AutoFineMesh = auto_fine
    ana.FrequencyStart, ana.FrequencyStop, ana.FrequencyPoints = "10 GHz", "11 GHz", 41
    ana.MeshResolution, ana.DomainPaddingWavelengths = 20, 1.0
    for sd in ("Xmin", "Xmax", "Ymin", "Ymax", "Zmin", "Zmax"):
        setattr(ana, "Boundary" + sd, "PML_8")
    m = Mt.makeMaterial(doc, ana, name="PEC")
    m.References = [(pipe, "")]
    d = Mt.makeMaterial(doc, ana, name="Plastic", category="Dielectric")
    d.RelPermittivity, d.LossTangent, d.Priority = 2.7, 0.001, 5
    d.References = [(lens, "")]
    port = P.makeLumpedPort(doc, ana, name="WG", direction="+X")
    port.PortType, port.PropagationDirection = "CircWaveguide", "+Z"
    port.References = [(face, "")]
    sol = S.makeSolverOpenEMS(doc, ana)
    sol.ComputeFarField, sol.NearFieldPlane = True, "None"
    sol.PatternFrequencies = 3
    sol.PatternFreqStart, sol.PatternFreqStop = "10.39 GHz", "10.59 GHz"
    doc.recompute()
    return doc, ana, sol, born_on


def _probe(FreeCAD, Part, auto_fine):
    from emstudio.objects import analysis as A, material as Mt, ports as P, solver_objs as S
    V = FreeCAD.Vector
    a, b, t = 22.86, 10.16, 1.27
    z_back, z_end, flange = 24.0, 29.0, 5.0
    gap, w, length, from_back = 1.0, 1.27, 6.4, 6.0
    doc = FreeCAD.newDocument("af_probe")
    g = doc.addObject("Part::Feature", "Guide")
    body = Part.makeBox(a + 2 * t, b + 2 * t, z_end, V(-a / 2 - t, -b / 2 - t, 0))
    body = body.fuse(Part.makeBox(41.4, 41.4, flange, V(-20.7, -20.7, 0)))
    g.Shape = body.cut(Part.makeBox(a, b, z_back, V(-a / 2, -b / 2, 0))).removeSplitter()
    zp = z_back - from_back
    pin = doc.addObject("Part::Box", "Probe")
    pin.Length, pin.Width, pin.Height = w, length - gap, w
    pin.Placement.Base = V(-w / 2, b / 2 - length, zp - w / 2)
    line = doc.addObject("Part::Feature", "PortLine")
    line.Shape = Part.makeLine(V(0, b / 2 - gap, zp), V(0, b / 2, zp))
    ana = A.makeAnalysis(doc)
    ana.AutoFineMesh = auto_fine
    ana.FrequencyStart, ana.FrequencyStop, ana.FrequencyPoints = "8 GHz", "12 GHz", 201
    ana.MeshResolution, ana.DomainPaddingWavelengths = 20, 0.5
    for sd in ("Xmin", "Xmax", "Ymin", "Ymax", "Zmin", "Zmax"):
        setattr(ana, "Boundary" + sd, "PML_8")
    m = Mt.makeMaterial(doc, ana, name="PEC")
    m.References = [(g, ""), (pin, "")]
    port = P.makeLumpedPort(doc, ana, name="Feed", direction="+Y")
    port.References = [(line, "")]
    sol = S.makeSolverOpenEMS(doc, ana)
    sol.ComputeFarField, sol.NearFieldPlane = False, "None"
    doc.recompute()
    return doc, ana, sol


def _grid(wd):
    """openEMS's own grid (lines per axis): the run's deck, run again up to
    its grid line (--preview solves nothing). None if it cannot be read."""
    import re
    import subprocess
    from emstudio.solvers.openems import runner
    deck = [os.path.join(wd, x) for x in os.listdir(wd) if x.endswith(".py")][0]
    # the openEMS python must not inherit FreeCAD's own (an AppImage's
    # PYTHONHOME makes it die before it starts)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith("PYTHON") and k != "LD_LIBRARY_PATH"}
    r = subprocess.run([runner.find_openems_python(), deck, "--preview"], cwd=wd,
                       capture_output=True, text=True, env=env, timeout=600)
    m = re.search(r"EMStudio: FDTD grid (\d+) x (\d+) x (\d+)", r.stdout + r.stderr)
    return tuple(int(x) for x in m.groups()) if m else None


def main():
    import numpy as np
    import FreeCAD
    import Part
    from emstudio.objects import analysis as A
    from emstudio.solvers.openems import runner
    from emstudio.solvers.openems import writer as W

    if not runner.find_openems_python():
        print("  SKIP: no openEMS python environment")
        return 2
    work = tempfile.mkdtemp(prefix="emstudio_autofine_")
    try:
        # -- 1. the switch ----------------------------------------------------
        doc = FreeCAD.newDocument("af_prop")
        ana = A.makeAnalysis(doc)
        check("1a. a NEW analysis has AutoFineMesh on", ana.AutoFineMesh is True)
        ana.removeProperty("AutoFineMesh")
        ana.Proxy.onDocumentRestored(ana)
        check("1b. an analysis restored WITHOUT the property (saved before v1.18.0) gets it OFF",
              "AutoFineMesh" in ana.PropertiesList and ana.AutoFineMesh is False)
        ana.AutoFineMesh = True
        ana.Proxy.onDocumentRestored(ana)
        check("1c. a restore never changes a switch the document has", ana.AutoFineMesh is True)
        FreeCAD.closeDocument(doc.Name)

        # -- 2. the leaking wall ---------------------------------------------
        got = {}
        for on in (False, True):
            doc, ana, sol, born = _lens_feed(FreeCAD, Part, on)
            wd = os.path.join(work, "lens_on" if on else "lens_off")
            res = runner.run(ana, sol, workdir=wd)
            ffs = list(getattr(res, "farfields", None) or [res.farfield])
            ff = min(ffs, key=lambda x: abs(x.freq - 10.49e9))
            i0 = int(np.argmin(abs(ff.theta)))
            i180 = int(np.argmin(abs(ff.theta - 180)))
            deck = open([os.path.join(wd, x) for x in os.listdir(wd)
                         if x.endswith(".py")][0], encoding="utf-8").read()
            if on:
                lens_floor = tuple(W.grid_estimate(ana)["lines"])
                lens_grid = _grid(wd)
            got[on] = (float(ff.gain[i0].max()), float(ff.gain[i180].max()),
                       list((res.meta or {}).get("notes") or []), deck)
            FreeCAD.closeDocument(doc.Name)
        ax_off, back_off, notes_off, _deck_off = got[False]
        ax_on, back_on, notes_on, deck_on = got[True]
        check("2a. CONTROL, switch off: the one-cell pipe wall leaks — the pattern has a NULL on "
              "its own axis (under 0 dBi; measured -10.6) and as much straight back",
              ax_off < 0.0 and back_off > ax_off - 6.0,
              "on axis %.2f dBi, back %.2f dBi" % (ax_off, back_off))
        check("2b. switch on: the axis gain is the MeshResolution 40 reference's 8.30 dBi within "
              "0.5 dB, and the back lobe is 20 dB under it",
              abs(ax_on - 8.30) < 0.5 and back_on < ax_on - 20.0,
              "on axis %.2f dBi, back %.2f dBi" % (ax_on, back_on))
        af_notes = [n for n in notes_off if "Auto-Fine Mesh is off" in n]
        check("2c. switch off: the run carries ONE note naming the pipe and the lens and the switch",
              len(af_notes) == 1 and "'Pipe'" in af_notes[0] and "'Lens'" in af_notes[0]
              and "AutoFineMesh" in af_notes[0], [n[:120] for n in af_notes])
        check("2d. switch on: no such note", not any("Auto-Fine Mesh" in n for n in notes_on))
        def _steps(deck):
            import re
            return [float(x) for ln in deck.splitlines() if ln.startswith("_refine(")
                    for x in re.findall(r",\s*([0-9.eE+-]+)\)", ln)]
        s_off, s_on = _steps(_deck_off), _steps(deck_on)
        check("2e. the decks say why: off, the pipe's finest lines are its wall (about 0.98 mm, "
              "one cell); on, half of that, plus the lens's in-material cell",
              s_off and s_on and 0.9 < min(s_off) < 1.05 and 0.45 < min(s_on) < 0.52
              and any(0.8 < x < 0.88 for x in s_on),
              "off min %s, on %s" % (min(s_off) if s_off else None, sorted(set(s_on))[:4]))

        # -- 3. walls inside an irregular solid ------------------------------
        best, probe_deck = {}, ""
        for on in (False, True):
            doc, ana, sol = _probe(FreeCAD, Part, on)
            wd = os.path.join(work, "probe_on" if on else "probe_off")
            res = runner.run(ana, sol, workdir=wd)
            if on:
                probe_floor = tuple(W.grid_estimate(ana)["lines"])
                probe_grid = _grid(wd)
                probe_deck = open([os.path.join(wd, x) for x in os.listdir(wd)
                                   if x.endswith(".py")][0], encoding="utf-8").read()
            f = np.asarray(res.freq) / 1e9
            s = np.abs(np.asarray(res.s11))
            best[on] = float(f[int(np.argmin(s))])
            FreeCAD.closeDocument(doc.Name)
        check("3a. CONTROL, switch off: the guide's inner walls are off the grid and the probe's "
              "best match is LOW (under 10.98 GHz; measured 10.88)",
              best[False] < 10.98, "%.3f GHz" % best[False])
        check("3b. switch on: the best match is within the walls-on-grid scatter of every finer "
              "grid, 11.16-11.50 GHz (MeshResolution 30 / 40 / 60: 11.26 / 11.44 / 11.30)",
              11.16 <= best[True] <= 11.50, "%.3f GHz" % best[True])
        check("3c. switch on: the deck puts the four inner walls and the back short on the grid",
              all(t in probe_deck for t in ("-11.43", "11.43", "-5.08", "5.08"))
              and "# the part's faces" in probe_deck
              and any("'z'" in ln and "24" in ln for ln in probe_deck.splitlines()
                      if "# the part's faces" in ln))
        # -- 3d. which thin parts ARE walls, read from real shapes -----------
        # The box test alone also called a rod off the axes, a wire helix
        # and a bracket bent square to the grid "walls" (cells for nothing:
        # none of them can leak). geometry.off_axis_wall reads the faces.
        from emstudio.geometry.measure import min_feature_mm
        from emstudio.solvers.openems import geometry as G
        V = FreeCAD.Vector

        def _swept(profile, pitch):
            return Part.Wire(Part.makeHelix(pitch, 30, 10)).makePipeShell(
                [Part.Wire(profile)], True, True)

        bar = Part.makeBox(2, 2, 60)
        bar.rotate(V(0, 0, 0), V(1, 1, 0), 40)
        sheet = Part.makeBox(40, 30, 1)
        sheet.rotate(V(0, 0, 0), V(0, 1, 0), 25)
        shapes = (
            ("a tube", Part.makeCylinder(11, 80).cut(Part.makeCylinder(10.1, 80)), True),
            ("a cone", Part.makeCone(10, 25, 40).cut(Part.makeCone(9.2, 24.2, 40)), True),
            ("a tilted sheet", sheet, True),
            ("a dish", Part.makeSphere(40).cut(Part.makeSphere(39)).common(
                Part.makeBox(100, 100, 20, V(-50, -50, 25))), True),
            ("a tape helix", _swept(Part.makePolygon(
                [V(9.85, 0, -2), V(10.15, 0, -2), V(10.15, 0, 2), V(9.85, 0, 2),
                 V(9.85, 0, -2)]), 8), True),
            ("a round rod off the axes", Part.makeCylinder(1, 60, V(0, 0, 0), V(1, 1, 1)), False),
            ("a square bar off the axes", bar, False),
            ("a wire helix", _swept(Part.Circle(V(10, 0, 0), V(0, 1, 0), 0.8).toShape(), 6),
             False),
            ("a bracket bent square to the grid", Part.makeBox(30, 20, 1).fuse(
                Part.makeBox(1, 20, 30)).removeSplitter(), False),
            ("a rectangular guide along an axis", Part.makeBox(25, 12, 60).cut(
                Part.makeBox(22.86, 10.16, 60, V(1.07, 0.92, 0))), False),
        )
        wrong, boxed = [], 0
        for name, shp, want in shapes:
            bb = shp.BoundBox
            f = min_feature_mm(shape=shp)
            src = {"start": (bb.XMin, bb.YMin, bb.ZMin), "stop": (bb.XMax, bb.YMax, bb.ZMax),
                   "solid": shp}
            # every one of them passes the BOX test — that is the point
            boxed += W._thin_off_axis({"start": src["start"], "stop": src["stop"]}, f)
            if G.off_axis_wall(shp, f) is not want or W._thin_off_axis(src, f) is not want:
                wrong.append(name)
        check("3d. walls by their faces: a tube, a cone, a tilted sheet, a dish and a tape "
              "helix are walls; a rod and a bar off the axes, a wire helix, a bracket and a "
              "guide square to the grid are NOT — and the box test alone called all %d walls"
              % len(shapes), not wrong and boxed == len(shapes),
              "wrong: %s; box test caught %d" % (", ".join(wrong) or "none", boxed))
        check("3e. a part with no faces to read keeps the box test's verdict (None)",
              G.off_axis_wall(None, 1.0) is None and G.off_axis_wall(object(), 1.0) is None)
        # -- 4. the cell estimate of a switch-on grid ------------------------
        for tag, fl, gr in (("lens", lens_floor, lens_grid), ("probe", probe_floor, probe_grid)):
            check("4. %s: the writer's count is a true FLOOR of openEMS's own grid on every axis "
                  "(a count over the truth refuses models that fit) and at least 0.6 of it"
                  % tag, gr is not None and all(0.6 * g <= f <= g for f, g in zip(fl, gr)),
                  "%r vs %r" % (fl, gr))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    if FAILURES:
        print("AUTO-FINE OPENEMS GATE FAILED (%d): %s" % (len(FAILURES), "; ".join(FAILURES)))
        return 1
    print("AUTO-FINE OPENEMS GATE PASSED (%d checks)" % N[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
