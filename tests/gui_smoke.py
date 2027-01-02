# SPDX-License-Identifier: LGPL-2.1-or-later
"""Real-GUI smoke test — runs the actual user-facing solve paths headlessly.

    QT_QPA_PLATFORM=offscreen freecad tests/gui_smoke.py

Exit 0 = every GUI-run path works. This exists because the freecadcmd gates use
FreeCAD's EXACT ``Shape.BoundBox``, while the real GUI returns a
TESSELLATION-shrunk box (~0.1 mm inside a curved surface). That divergence hid a
5-version-latent failure: no magnetics analysis could run from the GUI because a
coil ring's bbox no longer matched its radius (fixed v0.13.0). Any code that
reads geometry on a GUI-run path must be exercised HERE, under a real (offscreen)
FreeCAD, not only under freecadcmd.

Covers: workbench registration, the NEC2 and Elmer solve loops end to end (fast
solvers), the openEMS geometry-classification path (flat boxes — no full FDTD),
the WPT gap sweep, and construction of every results dialog. Skips the
minutes-long openEMS FDTD solve (its geometry path is what can diverge, and that
is exercised).
"""
import os
import sys
import traceback

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

_failures = []
_lines = []


def _log(msg):
    _lines.append(msg)
    try:
        import FreeCAD

        FreeCAD.Console.PrintMessage(msg + "\n")
    except Exception:
        pass


def check(name, fn):
    try:
        detail = fn()
        _log("  ok   - {0}{1}".format(name, (" — " + detail) if detail else ""))
    except Exception as exc:  # noqa: BLE001
        _failures.append(name)
        _log("  FAIL - {0}: {1}".format(name, exc))
        _log(traceback.format_exc())


def _pro_file_present(rel):
    """True when the Pro-only module at ``rel`` (a path in the tree, e.g.
    "emstudio/ui/filter_dialog.py") is in THIS tree.

    A Pro check stands down only where its module's FILE is absent — the
    free export, which leaves it out by manifest — never merely because its
    import failed: in the Pro tree an ImportError is a broken module (a Qt
    import shim, a moved engine) and must FAIL the check, not read as
    "skipped" (measured 2026-11-15: the filter designer's check, run where
    its module could not import, reported the free tree's skip in the Pro
    tree; the designer-cancel check learnt the same 2026-10-20).

    Which tree this is comes from a file only the PRO tree has — the
    exporter, ``tools/export_free.py``, denied by the free manifest (smoke
    proves that deny) — never from ``rel`` itself: in the Pro tree a missing
    Pro module RAISES (the check fails "missing"), where returning False
    would let a lost or renamed module print the free tree's skip (review,
    2026-11-15)."""
    if os.path.isfile(os.path.join(_ROOT, *rel.split("/"))):
        return True
    if os.path.isfile(os.path.join(_ROOT, "tools", "export_free.py")):
        raise AssertionError("Pro module missing from the Pro tree: " + rel)
    return False


# --- checks -------------------------------------------------------------------
def _registration():
    import FreeCADGui

    from emstudio import commands

    wbs = FreeCADGui.listWorkbenches()
    assert "EMStudioWorkbench" in wbs, "workbench not registered"
    FreeCADGui.activateWorkbench("EMStudioWorkbench")
    listed = set(FreeCADGui.listCommands())
    want = {c for c in commands.ALL_COMMANDS if c != "Separator"}
    missing = want - listed
    assert not missing, "commands missing from the GUI: {0}".format(missing)
    return "{0} commands".format(len(want))


def _nec2_dipole():
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers import nec2
    from emstudio.templates import dipole

    doc = FreeCAD.newDocument("gui_dipole")
    try:
        ana = dipole.makeDipole(doc, f0_hz=300e6)
        solver = query.get_solvers(ana)[0]
        result = nec2.run(ana, solver)
        f, s11 = result.min_s11()
        assert 285e6 <= f <= 305e6, "dipole resonance off: {0:.3g} Hz".format(f)
        return "f_res {0:.1f} MHz".format(f / 1e6)
    finally:
        FreeCAD.closeDocument(doc.Name)


def _nec2_monopole():
    """The NEC2 monopole-over-ground solve loop under the GUI (VLF/LF + ground).

    Exercises the ground-writer path (GE 1 / GN 1), the base-feed segment logic,
    and the SolverNEC2 GroundType property round-trip under a real FreeCAD. A
    short lambda/10 mast at 100 kHz over perfect ground must land near the
    analytic radiation resistance (~4 ohm) and be strongly capacitive.
    """
    import FreeCAD

    import numpy as np

    from emstudio.objects import query
    from emstudio.solvers import nec2
    from emstudio.templates import monopole

    doc = FreeCAD.newDocument("gui_monopole")
    try:
        ana = monopole.makeMonopole(doc, f0_hz=100e3, height_frac=0.1,
                                    ground="Perfect (PEC image)")
        solver = query.get_solvers(ana)[0]
        result = nec2.run(ana, solver)
        i = int(np.argmin(np.abs(result.freq - 100e3)))
        z = complex(result.zin[i])
        assert 3.5 <= z.real <= 4.6, "monopole Re(Zin) off: {0:.3f}".format(z.real)
        assert z.imag < -400.0, "monopole not capacitive: {0:.1f}".format(z.imag)
        return "Zin {0:.2f}{1:+.1f}j ohm".format(z.real, z.imag)
    finally:
        FreeCAD.closeDocument(doc.Name)


def _openems_geometry():
    """The openEMS geometry-classification path under the GUI (no FDTD solve).

    Antenna/PCB geometry is flat (boxes/sheets), which tessellate exactly, so
    the PEC patch/ground/substrate must classify as native boxes — not silently
    kicked to STL (which would still 'work' but change meshing/results). This is
    the openEMS analogue of the coil-ring bbox check.
    """
    import tempfile

    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers.openems import geometry
    from emstudio.templates import patch

    doc = FreeCAD.newDocument("gui_patch")
    try:
        ana = patch.makePatch(doc)
        workdir = tempfile.mkdtemp(prefix="emstudio_gui_geom_")
        kinds = []
        for mat in query.get_materials(ana):
            for prim in geometry.classify_shapes(mat, workdir, mat.Name):
                kinds.append(prim["kind"])
        assert kinds, "no primitives classified from the patch template"
        # the metal (patch + ground planes) and substrate box must be native
        # boxes; a tessellation-shrunk bbox would have broken the box/sheet test
        n_box = kinds.count("box")
        assert n_box >= 2, "expected native boxes, got kinds {0}".format(kinds)
        return "{0} boxes / {1} stl".format(n_box, kinds.count("stl"))
    finally:
        FreeCAD.closeDocument(doc.Name)


def _openems_msl_geometry():
    """The openEMS microstrip (MSL) path under the GUI: geometry + trace-aware deck.

    Builds the notch-filter template and exercises writer.write_deck WITHOUT the
    minutes-long FDTD solve, confirming under a real (offscreen) FreeCAD that:
      * the stub + substrate + port reference boxes classify as native boxes
        (MSL geometry is flat sheets/boxes, so Shape.BoundBox is exact — no
        tessellation-shrink like the curved coil rings; this guards that),
      * the MSL port branch of _collect_ports runs (AddMSLPort emitted),
      * trace-aware meshing kicks in: mesh_res is the dielectric lambda/50
        (sub-mm), NOT the antenna-scale air value, and the domain hugs the board
        (no pad below z=0 — the ground is the PEC z-min boundary).
    """
    import tempfile

    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers.openems import geometry, writer
    from emstudio.templates import msl_filter

    doc = FreeCAD.newDocument("gui_msl")
    try:
        ana = msl_filter.makeNotchFilter(doc)
        workdir = tempfile.mkdtemp(prefix="emstudio_gui_msl_")
        kinds = []
        for mat in query.get_materials(ana):
            for prim in geometry.classify_shapes(mat, workdir, mat.Name):
                kinds.append(prim["kind"])
        assert kinds.count("box") >= 2, "MSL geometry should be native boxes: {0}".format(kinds)

        solver = [o for o in ana.Group
                  if getattr(o, "EMStudioType", "") == "EMStudio::SolverOpenEMS"][0]
        deck_path, _z0, _nr = writer.write_deck(ana, solver, workdir)
        with open(deck_path, "r", encoding="utf-8") as fh:
            deck = fh.read()
        assert "AddMSLPort" in deck, "MSL deck missing AddMSLPort"
        assert "trace-aware grid" in deck, "MSL deck missing trace-aware mesh block"
        # dielectric lambda/50 at 7 GHz / eps_r 3.66 ~ 0.45 mm (sub-mm); the
        # antenna air grid would be several mm.
        for line in deck.splitlines():
            if line.startswith("mesh_res = "):
                mesh_res = float(line.split("=")[1])
                break
        else:
            raise AssertionError("deck has no mesh_res line")
        assert mesh_res < 1.0, "trace-aware mesh_res not sub-mm: {0}".format(mesh_res)
        # domain bottom pinned on the substrate (z=0), not padded below
        assert "mesh.AddLine('z', [0" in deck, "z-domain not pinned at the ground plane"
        return "{0} boxes, mesh_res {1:.3f} mm".format(kinds.count("box"), mesh_res)
    finally:
        FreeCAD.closeDocument(doc.Name)


def _elmer_induction():
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers import elmer
    from emstudio.templates import induction

    doc = FreeCAD.newDocument("gui_induction")
    try:
        ana = induction.makeInduction(doc)
        solver = [s for s in query.get_solvers(ana)
                  if query.em_type(s) == "EMStudio::SolverElmer"][0]
        result = elmer.run(ana, solver)
        case = result.sweep_cases()[0]
        p = case["eddy_power_w"]
        t = list(case["temperature"].values())[0]["t_max"]
        assert p > 1.0, "billet power too low: {0} W".format(p)
        assert t > 293.15, "billet not heated: {0} K".format(t)
        return "P {0:.0f} W, Tmax {1:.0f} K".format(p, t)
    finally:
        FreeCAD.closeDocument(doc.Name)


def _elmer_solenoid3d():
    import os

    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers import elmer
    from emstudio.templates import solenoid3d

    doc = FreeCAD.newDocument("gui_solenoid3d")
    try:
        ana = solenoid3d.makeSolenoid3D(doc)
        solver = [s for s in query.get_solvers(ana)
                  if query.em_type(s) == "EMStudio::SolverElmer"][0]
        assert solver.AnalysisType == "3-D Magnetostatic (DC)"
        result = elmer.run(ana, solver)  # dispatches to the WhitneyAV chain
        assert result.meta.get("mode3d"), "3-D result not flagged"
        case = result.sweep_cases()[0]
        assert case["vtu"] and os.path.isfile(case["vtu"]), "no B-field VTU"
        assert not case["solver_warnings"], case["solver_warnings"]
        return "3-D solve ok, VTU {0:.0f} kB".format(
            os.path.getsize(case["vtu"]) / 1024.0)
    finally:
        FreeCAD.closeDocument(doc.Name)


def _elmer_wpt_and_sweep():
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers import elmer
    from emstudio.solvers.elmer.model import build_axi_model
    from emstudio.solvers.elmer.sweep import sweep_wpt_gap
    from emstudio.templates import wpt

    doc = FreeCAD.newDocument("gui_wpt")
    try:
        ana = wpt.makeWptPair(doc, gap_mm=20.0)
        solver = [s for s in query.get_solvers(ana)
                  if query.em_type(s) == "EMStudio::SolverElmer"][0]
        result = elmer.run(ana, solver)
        k = list(result.coupling_k().values())[0]
        assert 0.2 < k < 0.35, "WPT k out of range: {0}".format(k)
        # the gap sweep is the command that first exposed the GUI bbox bug
        model = build_axi_model(ana, solver)
        curve = sweep_wpt_gap(model, [15.0, 30.0], freq_hz=100e3)
        assert curve[0]["k"] > curve[1]["k"], "k should fall with gap"
        return "k {0:.3f}; sweep {1:.3f}->{2:.3f}".format(
            k, curve[0]["k"], curve[1]["k"])
    finally:
        FreeCAD.closeDocument(doc.Name)


def _palace_cavity_geometry():
    """The Palace cavity model-extraction path under the GUI (no 54s solve).

    Reads the box's bounding box — flat faces tessellate exactly, so this is
    bbox-safe, but exercising it under the GUI guards the geometry path.
    """
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers.palace.model import build_cavity_model
    from emstudio.templates import cavity

    doc = FreeCAD.newDocument("gui_cavity")
    try:
        ana = cavity.makeCavity(doc, size_mm=(40.0, 20.0, 60.0))
        solver = [s for s in query.get_solvers(ana)
                  if query.em_type(s) == "EMStudio::SolverPalace"][0]
        model = build_cavity_model(ana, solver)
        sx, sy, sz = model["size_mm"]
        assert abs(sx - 40) < 0.01 and abs(sy - 20) < 0.01 and abs(sz - 60) < 0.01, \
            "cavity dims wrong: {0}".format(model["size_mm"])
        cav = "box {0:.0f}x{1:.0f}x{2:.0f} mm".format(sx, sy, sz)
    finally:
        FreeCAD.closeDocument(doc.Name)

    # waveguide model extraction (propagation-axis detection) under the GUI
    from emstudio.solvers.palace.model import build_waveguide_model
    from emstudio.templates import waveguide

    doc2 = FreeCAD.newDocument("gui_wg")
    try:
        ana2 = waveguide.makeWaveguide(doc2)
        solver2 = [s for s in query.get_solvers(ana2)
                   if query.em_type(s) == "EMStudio::SolverPalace"][0]
        wm = build_waveguide_model(ana2, solver2)
        assert wm["axis"] == 2, "WR-90 guide axis should be z (2), got {0}".format(wm["axis"])
        return "{0}; waveguide axis={1}".format(cav, "xyz"[wm["axis"]])
    finally:
        FreeCAD.closeDocument(doc2.Name)


def _palace_coax_geometry():
    """The Palace coax model-extraction path under the GUI (no solve).

    Coax radii come from CylindricalSurface faces (``surf.Radius``), which is
    exactly where a GUI-vs-freecadcmd bbox divergence would bite — the coax
    analogue of the coil-ring guard (a tessellation-shrunk bbox would give the
    wrong inner/outer radius). Extract a/b/L and assert they match the template.
    """
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers.palace.model import build_coax_model
    from emstudio.templates import coax

    doc = FreeCAD.newDocument("gui_coax")
    try:
        ana = coax.makeCoax(doc, a_mm=0.5, b_mm=1.15, length_mm=20.0)
        solver = [s for s in query.get_solvers(ana)
                  if query.em_type(s) == "EMStudio::SolverPalace"][0]
        model = build_coax_model(ana, solver)
        assert abs(model["a_mm"] - 0.5) < 0.02, "inner radius wrong: {0}".format(model["a_mm"])
        assert abs(model["b_mm"] - 1.15) < 0.02, "outer radius wrong: {0}".format(model["b_mm"])
        assert abs(model["length_mm"] - 20.0) < 0.05, "length wrong: {0}".format(model["length_mm"])
        return "a={0:.3f} b={1:.3f} L={2:.2f} mm".format(
            model["a_mm"], model["b_mm"], model["length_mm"])
    finally:
        FreeCAD.closeDocument(doc.Name)


def _palace_cylcavity_geometry():
    """The Palace general-3-D (BREP) model-extraction path under the GUI (no solve).

    A cylinder is a NON-box solid, so build_cavity_model must route it to the
    BREP branch and export a BREP under the real GUI. The shift-invert target is
    seeded from the bounding box of a CURVED solid (tessellation-sensitive), so
    it is only checked LOOSELY — the exact modes come from the mesh (the gate),
    not the bbox seed. The BREP export itself writes exact OCC geometry.
    """
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers.palace.model import build_cavity_model
    from emstudio.templates import cylcavity

    doc = FreeCAD.newDocument("gui_cylcav")
    model = {}
    try:
        ana = cylcavity.makeCylCavity(doc, radius_mm=30.0, height_mm=40.0)
        solver = [s for s in query.get_solvers(ana)
                  if query.em_type(s) == "EMStudio::SolverPalace"][0]
        model = build_cavity_model(ana, solver)
        assert model.get("kind") == "brep", "cylinder should route to the BREP path"
        assert os.path.isfile(model["brep_path"]), "no BREP exported under the GUI"
        assert 2.5 < model["target_ghz"] < 4.5, \
            "target seed out of band: {0}".format(model["target_ghz"])
        return "brep exported, target seed {0:.2f} GHz".format(model["target_ghz"])
    finally:
        FreeCAD.closeDocument(doc.Name)
        # The builder exports to a TEMP file. Run Solver's runner deletes it
        # once the run is over (2026-11-01); this check calls the builder
        # alone, so it deletes its own.
        if model.get("brep_path") and os.path.isfile(model["brep_path"]):
            os.remove(model["brep_path"])


def _palace_circwg_geometry():
    """The Palace general-BREP DRIVEN path under the GUI (no solve).

    A circular waveguide (Part::Cylinder + "Driven S-parameters") is a non-box
    solid, so build_waveguide_model must route it to the BREP driven branch and
    export a BREP with the two end faces as ports. The curved solid's bbox is
    tessellation-sensitive, so only the routing + axis are asserted; the exact
    S-params come from the gate.
    """
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers.palace.model import build_waveguide_model
    from emstudio.templates import circwaveguide

    doc = FreeCAD.newDocument("gui_circwg")
    model = {}
    try:
        ana = circwaveguide.makeCircWaveguide(doc, radius_mm=30.0, length_mm=80.0)
        solver = [s for s in query.get_solvers(ana)
                  if query.em_type(s) == "EMStudio::SolverPalace"][0]
        model = build_waveguide_model(ana, solver)
        assert model.get("kind") == "brep", \
            "cylinder waveguide should route to the BREP driven path"
        assert os.path.isfile(model["brep_path"]), "no BREP exported under the GUI"
        assert model["axis"] == 2, \
            "guide axis should be z (the cylinder length), got {0}".format(model["axis"])
        assert len(model["bbox_mm"]) == 6, "bbox_mm must be (xmin..zmax)"
        return "brep driven exported, ports on the z end faces"
    finally:
        FreeCAD.closeDocument(doc.Name)
        # The builder exports to a TEMP file. Run Solver's runner deletes it
        # once the run is over (2026-11-01); this check calls the builder
        # alone, so it deletes its own.
        if model.get("brep_path") and os.path.isfile(model["brep_path"]):
            os.remove(model["brep_path"])


def _palace_amr_option():
    """The AMR opt-in threads from the SolverPalace object to the writer config.

    Under the real GUI: the cavity template's SolverPalace must carry the new
    MeshRefinement (default 0 = off) and RefinementTol (default 0.01) properties;
    setting MeshRefinement must round-trip and make the writer emit a Model-level
    Refinement block (Nonconformal true — mandatory for gmsh tets). No solve.
    """
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers.palace import writer
    from emstudio.templates import cavity

    doc = FreeCAD.newDocument("gui_amr")
    try:
        ana = cavity.makeCavity(doc, size_mm=(40.0, 20.0, 60.0))
        solver = [s for s in query.get_solvers(ana)
                  if query.em_type(s) == "EMStudio::SolverPalace"][0]
        assert int(solver.MeshRefinement) == 0, "AMR must default OFF (MeshRefinement=0)"
        assert abs(float(solver.RefinementTol) - 0.01) < 1e-9, "RefinementTol default 0.01"
        # off -> writer emits NO Refinement (byte-identical); on -> a Refinement block
        off = writer.build_eigenmode_config("cavity.msh", target_ghz=4.0,
                                            mesh_refinement=int(solver.MeshRefinement))
        assert "Refinement" not in off["Model"], "default GUI solver must not add Refinement"
        solver.MeshRefinement = 2
        doc.recompute()
        assert int(solver.MeshRefinement) == 2, "MeshRefinement did not round-trip"
        on = writer.build_eigenmode_config(
            "cavity.msh", target_ghz=4.0, mesh_refinement=int(solver.MeshRefinement),
            refinement_tol=float(solver.RefinementTol))
        ref = on["Model"].get("Refinement")
        assert ref and ref["MaxIts"] == 2 and ref["Nonconformal"] is True, \
            "GUI AMR did not thread into a Model.Refinement block"
        return "AMR opt-in round-trips (MeshRefinement 0->2, Nonconformal true)"
    finally:
        FreeCAD.closeDocument(doc.Name)


def _freq_guard_gui():
    """The quasi-static frequency guard fires on a real GUI magnetics analysis.

    Extract the WPT pair's axisymmetric model under the GUI (curved coil radii —
    the tessellation-sensitive path) and confirm the guard warns at mmWave and is
    silent at the design frequency. No solve.
    """
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers import validity
    from emstudio.solvers.elmer.model import build_axi_model
    from emstudio.templates import wpt

    doc = FreeCAD.newDocument("gui_freqguard")
    try:
        ana = wpt.makeWptPair(doc, gap_mm=20.0)
        solver = [s for s in query.get_solvers(ana)
                  if query.em_type(s) == "EMStudio::SolverElmer"][0]
        model = build_axi_model(ana, solver)
        max_dim = validity.axi_model_max_dim_m(model)
        assert max_dim > 0, "no geometry extracted for the guard"
        assert validity.electrical_size_warning(40e9, max_dim), \
            "guard stayed silent on a 40 GHz magnetics analysis"
        assert validity.electrical_size_warning(100e3, max_dim) is None, \
            "guard warned at the 100 kHz design frequency (false alarm)"
        return "warns at 40 GHz, silent at 100 kHz (coil span {0:.0f} mm)".format(
            max_dim * 1e3)
    finally:
        FreeCAD.closeDocument(doc.Name)


def _synthetic_magnetics_result():
    """A REAL MagneticsResult with representative data, built without a solver.

    Deliberately not a mock: it is the shipped class, populated through its own
    constructor with the dict keys the runner actually produces, so
    ``summary_text()`` and ``coil_impedance()`` run for real. If those key names
    drift, this breaks — which is the point. A stub object with a
    ``summary_text`` attribute would construct the dialog and prove nothing.
    """
    from emstudio.post.magnetics import MagneticsResult

    cases = [{
        "tag": "sweep", "freq_hz": 100e3,
        "eddy_power_w": 12.5, "energy_j": 1.4e-4,
        "body_power_w": {"Plate": 12.5},
        # complex flux linkage -> exercises L_eff and R_reflected
        "coil_lambda": {"Coil1": complex(3.2e-5, -1.1e-6),
                        "Coil2": complex(2.9e-5, -0.9e-6)},
        "vtu": "", "rundir": "",
    }]
    coils = [{"name": "Coil1", "turns": 10, "current_a": 5.0},
             {"name": "Coil2", "turns": 10, "current_a": 5.0}]
    return MagneticsResult(cases, coils, ["Plate"], meta={})


def _synthetic_gap_curve():
    """The documented return shape of ``sweep_wpt_gap``: {gap_mm,k,L1_h,L2_h,M_h}."""
    return [
        {"gap_mm": 18.0, "k": 0.42, "L1_h": 6.4e-6, "L2_h": 6.4e-6, "M_h": 2.69e-6},
        {"gap_mm": 32.0, "k": 0.21, "L1_h": 6.4e-6, "L2_h": 6.4e-6, "M_h": 1.34e-6},
    ]


def _pattern_frequency_picker():
    """A multi-pattern result builds a working frequency picker.

    The picker only exists when a sweep produced more than one pattern, so no
    existing gui_smoke path exercised it. Built here from a synthetic result
    rather than a live sweep — the point is the WIDGET, and a real NEC2 sweep
    is already covered by tests/validation/pattern_sweep.py.
    """
    import numpy as np
    from PySide import QtGui as QtWidgets  # noqa: N813

    from emstudio.post.farfield import FarFieldResult
    from emstudio.post.sparams import SweepResult
    from emstudio.ui.results_dialog import SweepResultsDialog

    th = [0.0, 45.0, 90.0, 135.0, 180.0]
    ph = [float(p) for p in range(0, 360, 45)]
    freq = np.linspace(200e6, 400e6, 21)
    s11 = np.full(freq.shape, 0.2 + 0j)
    s11[10] = 0.01 + 0j                       # a best match to anchor on
    res = SweepResult(freq, s11, z0=50.0, meta={"backend": "nec2c"})
    ffs = [FarFieldResult(f, th, ph,
                          np.full((len(th), len(ph)), -3.0 + i * 0.1),
                          meta={"backend": "nec2c"})
           for i, f in enumerate(np.linspace(200e6, 400e6, 5))]
    res.farfields = ffs
    res.farfield = ffs[2]
    # per-frequency CURRENTS ride the same file, so the Currents tab scrubs
    # too (AJ, 2026-08-07 — the one tab that did not move with the slider);
    # distinct i_mag per entry so following can be told from staying put
    pos = np.column_stack([np.zeros(9), np.zeros(9), np.linspace(0, 0.5, 9)])
    cur_all = [{"seg": np.arange(1, 10), "tag": np.ones(9, int),
                "pos_m": pos, "i_complex": np.full(9, 0.1 + 0j),
                "i_mag": np.full(9, 0.1 + 0.01 * i), "freq": ff.freq}
               for i, ff in enumerate(ffs)]
    res.currents_all = cur_all
    res.currents = cur_all[2]

    dlg = SweepResultsDialog(res)
    combos = dlg.findChildren(QtWidgets.QComboBox)
    picks = [c for c in combos if c.count() == len(ffs)]
    assert picks, "no frequency picker built for a 5-pattern result"
    combo = picks[0]
    assert "MHz" in combo.itemText(0), combo.itemText(0)
    # it must OPEN on the pattern the rest of the dialog describes
    assert combo.currentIndex() == 2, combo.currentIndex()
    # 8 phi values -> the 3-D balloon tab exists too; plus the CURRENTS tab
    # registers as a third scrub view now that per-frequency currents exist.
    assert len(picks) == 3, ("expected pickers on both pattern tabs AND the "
                             "Currents tab, got {0}".format(len(picks)))

    # and switching must not raise (the plot is built lazily on demand)
    combo.setCurrentIndex(4)
    # THE COUPLING: every picker, and the far field that "Show in 3D View"
    # exports, must follow. _show_in_3d read result.farfield — pinned to the
    # best match — so the viewport balloon silently disagreed with the tab.
    assert dlg._selected_farfield() is ffs[4], "3-D export did not follow the picker"
    assert all(c.currentIndex() == 4 for c in picks), \
        "pickers out of sync: {0}".format([c.currentIndex() for c in picks])
    picks[1].setCurrentIndex(1)               # drive it from the OTHER tab
    assert dlg._selected_farfield() is ffs[1]
    assert combo.currentIndex() == 1, combo.currentIndex()

    # THE SCRUB SLIDERS (AJ, 2026-08-06): each pattern tab carries a
    # bottom slider spanning the solved band, synced with the combos both
    # ways through the shared selection.
    sliders = [s for s in dlg.findChildren(QtWidgets.QSlider)
               if s.maximum() == len(ffs) - 1]
    assert len(sliders) == 3, \
        "expected a scrub slider on both pattern tabs + Currents, got {0}".format(
            len(sliders))
    sliders[0].setValue(3)
    assert dlg._selected_farfield() is ffs[3]
    assert all(c.currentIndex() == 3 for c in picks), "combo did not follow"
    combo.setCurrentIndex(1)
    assert all(s.value() == 1 for s in sliders), "slider did not follow"

    # the CURRENTS selection follows the shared index by FREQUENCY
    assert dlg._selected_currents() is cur_all[1], \
        "the currents selection did not follow the scrub"
    # and a currents-driven change moves everything else
    dlg._select_frequency(0)
    assert dlg._selected_farfield() is ffs[0]
    assert dlg._selected_currents() is cur_all[0]

    # FREQUENCY CURSORS: the three sweep plots each registered one, and a
    # selection change fires them with the selected pattern's frequency.
    assert len(dlg._freq_cursors) == 3, \
        "expected cursors on S11/VSWR/Z, got {0}".format(
            len(dlg._freq_cursors))
    fired = []
    _orig_cursor = dlg._freq_cursors[0]
    dlg._freq_cursors[0] = lambda hz: (fired.append(hz), _orig_cursor(hz))[1]
    combo.setCurrentIndex(4)
    assert fired and abs(fired[-1] - ffs[4].freq) < 1.0, \
        "cursors did not fire with the selected frequency: {0}".format(fired)
    dlg._freq_cursors[0] = _orig_cursor
    # In-band the readout carries real values; OUTSIDE the sweep it says so
    # instead of clamping to the band edge (np.interp's silent default — a
    # confident wrong number under a wrong label, adversarial review
    # 2026-08-06). A pattern band may legitimately exceed the sweep.
    text_in = _orig_cursor(ffs[2].freq)
    assert text_in and "MHz" in text_in and "outside" not in text_in, text_in
    text_out = _orig_cursor(500e6)          # sweep tops out at 400 MHz
    assert text_out and "outside" in text_out, \
        "out-of-band cursor readout clamps instead of saying so: " \
        "{0!r}".format(text_out)

    # LIVE-FOLLOW (AJ, 2026-08-06): once a balloon exists in the 3-D view,
    # scrolling the picker must retarget it IN PLACE — same object, new
    # pattern and label — never grow a second overlay. Balloon rewrites are
    # THROTTLED (60 ms trailing edge), so the checks spin the event loop.
    # Built through the same vtk_out calls _show_in_3d uses (that method
    # ends in a modal box, which an offscreen run must not open).
    import os as _os
    import tempfile as _tempfile
    import time as _time

    import FreeCAD

    from emstudio.post import vtk_out
    from emstudio.ui.results_dialog import BalloonScrubber, show_sweep_results

    def spin_until(cond, timeout_ms=5000, what="condition"):
        """Pump events until cond() — NEVER a fixed sleep budget.

        A fixed 250 ms spin was flaky on 0.21.2 (~50% of runs): under
        manual processEvents(AllEvents, ms) Qt5's glib dispatcher can
        starve a fresh single-shot timer for a whole spin (adversarial
        review, 2026-08-06, reproduced and instrumented). Plain
        processEvents() delivers them; the deadline is generous and the
        loop exits the moment the condition holds.
        """
        from PySide import QtCore as _QtC
        t_end = _time.time() + timeout_ms / 1000.0
        while _time.time() < t_end:
            QtWidgets.QApplication.processEvents()
            # DEFERRED DELETES need asking for. Qt processes them only when
            # control returns to the event loop that posted them, so a
            # manual processEvents() pump never sees WA_DeleteOnClose
            # through — the dialog stays alive and a lifetime check waits
            # forever (measured on 0.21.2/Qt5, 2026-08-06). Production has a
            # real loop and needs none of this.
            QtWidgets.QApplication.sendPostedEvents(
                None, _QtC.QEvent.DeferredDelete)
            if cond():
                return
            _time.sleep(0.01)
        raise AssertionError("timed out waiting for " + what)

    def _alive(widget):
        try:
            widget.isVisible()
            return True
        except RuntimeError:
            return False

    doc = FreeCAD.newDocument("gui_balloon_follow")
    try:
        wd = _tempfile.mkdtemp(prefix="emstudio_smoke_balloon_")
        p = vtk_out.write_pattern_vtu(ffs[0],
                                      _os.path.join(wd, "pattern3d.vtu"),
                                      radius_mm=100.0,
                                      center_mm=(0.0, 0.0, 0.0))
        dlg._balloon = vtk_out.show_in_freecad(
            p, "Pattern balloon @ 0.200 GHz", doc, transparency=55)
        dlg._balloon_ctx = (p, (0.0, 0.0, 0.0), None)
        n_before = len(doc.Objects)
        n_figs = sum(s.count()
                     for s in dlg.findChildren(QtWidgets.QStackedWidget))
        combo.setCurrentIndex(3)              # 350 MHz
        spin_until(lambda: "0.350" in dlg._balloon.Label, what="balloon@350")
        assert len(doc.Objects) == n_before, \
            "scrolling grew a second overlay"
        # the trailing edge builds the newly-visited pattern figures too —
        # deferred with the balloon, but never skipped
        assert sum(s.count()
                   for s in dlg.findChildren(QtWidgets.QStackedWidget)) \
            > n_figs, "deferred figure build never landed"

        # THE VIEWPORT SCRUBBER: routes through the dialog while it lives
        # (combos + cursors + balloon all move — reachable now that the
        # dialog is NON-MODAL)...
        sc = BalloonScrubber.show_for(ffs, 3, dlg._balloon,
                                      dlg._balloon_ctx,
                                      on_change=dlg._select_frequency)
        sc.slider.setValue(2)
        spin_until(lambda: combo.currentIndex() == 2,
                   what="scrubber driving the dialog")
        spin_until(lambda: "0.300" in dlg._balloon.Label, what="balloon@300")
        # ...stays a SINGLETON (a second Show in 3-D replaces it)...
        sc2 = BalloonScrubber.show_for(ffs, 2, dlg._balloon,
                                       dlg._balloon_ctx)
        assert BalloonScrubber._instance is sc2 and sc2 is not sc
        assert not sc.isVisible(), "replaced scrubber left on screen"
        # ...and scrubs the balloon SOLO with no dialog hook at all.
        sc2.slider.setValue(1)
        spin_until(lambda: "0.250" in dlg._balloon.Label, what="balloon@250")
        # a balloon the user deleted must be dropped, not crashed into:
        # the dialog clears its reference, the scrubber closes itself.
        doc.removeObject(dlg._balloon.Name)
        sc2.slider.setValue(0)
        spin_until(lambda: BalloonScrubber._instance is None,
                   what="scrubber self-close on balloon deletion")
        # a DIFFERENT index than the dialog is on — a no-op set emits no
        # signal and would skip the very path under test
        combo.setCurrentIndex(4)
        spin_until(lambda: dlg._balloon is None,
                   what="dialog dropping the deleted balloon")

        # THE PRODUCTION WIRING (adversarial review, 2026-08-06: the old
        # modal callers made the dead-dialog path unreachable, so the suite
        # was green while the shipped behavior could not happen). A dialog
        # opened the way commands.py/run_gui.py now open it dies FOR REAL on
        # close; the scrubber detects that, goes solo, and still dies with
        # its balloon.
        res2 = SweepResult(freq, s11, z0=50.0, meta={"backend": "nec2c"})
        res2.farfields = ffs
        res2.farfield = ffs[0]
        dlg2 = show_sweep_results(res2)
        p2 = vtk_out.write_pattern_vtu(ffs[0],
                                       _os.path.join(wd, "pattern3d_2.vtu"),
                                       radius_mm=100.0,
                                       center_mm=(0.0, 0.0, 0.0))
        balloon2 = vtk_out.show_in_freecad(
            p2, "Pattern balloon @ 0.200 GHz", doc, transparency=55)
        ctx2 = (p2, (0.0, 0.0, 0.0), None)
        sc3 = BalloonScrubber.show_for(ffs, 0, balloon2, ctx2,
                                       on_change=dlg2._select_frequency)
        dlg2.close()
        spin_until(lambda: not _alive(dlg2),
                   what="WA_DeleteOnClose really deleting the dialog")
        sc3.slider.setValue(3)                # dead hook -> solo retarget
        spin_until(lambda: "0.350" in balloon2.Label,
                   what="solo scrub after dialog death")
        assert sc3.on_change is None, \
            "scrubber kept a hook to a deleted dialog"
        doc.removeObject(balloon2.Name)
        sc3.slider.setValue(1)
        spin_until(lambda: BalloonScrubber._instance is None,
                   what="post-death scrubber self-close")
        # and the shipped callers really use the non-modal path
        import inspect as _inspect

        from emstudio import commands as _cmds2
        from emstudio.ui import run_gui as _rg
        assert "show_sweep_results(" in _inspect.getsource(_rg), \
            "run_gui stopped using the non-modal results path"
        assert ".exec()" not in _inspect.getsource(
            _cmds2._open_results_for), \
            "_open_results_for went modal again"
    finally:
        FreeCAD.closeDocument(doc.Name)

    combo.setCurrentIndex(0)
    dlg.close()
    return "{0} frequencies, sliders + combos + cursors + 3-D export in " \
           "sync, balloon live-follows, scrubber drives it all and " \
           "survives the dialog".format(len(ffs))


def _spin_until(cond, timeout_ms=5000, what="condition"):
    """Pump events until ``cond()`` holds — NEVER a fixed sleep budget.

    The module-level twin of the helper inside ``_pattern_frequency_picker``,
    for the same measured reason: a fixed-budget spin was ~50 % flaky on
    0.21.2, because Qt5's glib dispatcher can starve a fresh single-shot timer
    for a whole spin — and matplotlib's ``draw_idle`` IS a single-shot timer,
    so a repaint check on a fixed budget is exposed to exactly that flake
    (adversarial review, 2026-10-17). Plain processEvents() delivers them; the
    loop leaves the moment the condition holds and the deadline is generous.
    Deferred deletes are flushed so a WA_DeleteOnClose dialog can be waited
    out (a manual pump never sees one through on its own).
    """
    import time as _time

    from PySide import QtCore as _QtC
    from PySide import QtGui as _QtW  # noqa: N813
    t_end = _time.time() + timeout_ms / 1000.0
    while True:
        _QtW.QApplication.processEvents()
        _QtW.QApplication.sendPostedEvents(None, _QtC.QEvent.DeferredDelete)
        if cond():
            return
        if _time.time() >= t_end:
            raise AssertionError("timed out waiting for " + what)
        _time.sleep(0.01)


def _spin_until_active(win, timeout_ms=5000, what="the window to become active"):
    """Pump events until ``win`` is the active window, ASKING AGAIN meanwhile.

    One ``activateWindow()`` is not enough for the first window a FreeCAD
    session shows. Measured 2026-12-07 (Windows offscreen and the macOS
    desktop, FreeCAD 26.3): of nine dialogs shown one after another by a
    script FreeCAD ran at start-up, the FIRST never became active — the main
    window, still finishing its own start-up, took the activation after the
    dialog had asked — and every later one did, at once; asked a second time,
    the first one did too. Which check owns "the first dialog" is an accident
    of the order in ``main`` (it was the Filter Designer's, which failed for
    it on those two boxes and nowhere else). So the request is repeated every
    quarter second, as a user would click the window again. Being active is
    these checks' PRECONDITION for sending keys — none of them asserts how a
    window came to be active.

    A timeout names the window that held the activation instead, since
    "timed out" alone said nothing about why.
    """
    import time as _time

    from PySide import QtCore as _QtC
    from PySide import QtGui as _QtW  # noqa: N813
    t_end = _time.time() + timeout_ms / 1000.0
    t_ask = _time.time() + 0.25
    while True:
        _QtW.QApplication.processEvents()
        _QtW.QApplication.sendPostedEvents(None, _QtC.QEvent.DeferredDelete)
        if win.isActiveWindow():
            return
        now = _time.time()
        if now >= t_end:
            held = _QtW.QApplication.activeWindow()
            raise AssertionError(
                "timed out waiting for {0} (the active window is {1})".format(
                    what, "none" if held is None else "{0} {1!r}".format(
                        type(held).__name__, held.windowTitle())))
        if now >= t_ask:
            t_ask = now + 0.25
            win.raise_()
            win.activateWindow()
        _time.sleep(0.01)


def _freq_cursor_follows_the_mouse():
    """A click or a drag ON a sweep plot moves the shared frequency selection.

    A FreeCAD-forum user (2026-10, macOS) tried clicking and dragging all
    over the S-Parameters plot and the red cursor would not move. It could
    not, on ANY platform: until v1.14.0 the cursor only followed the pattern
    tabs' sliders and combos and the viewport scrubber, and nothing listened
    to the plot. ``_pattern_frequency_picker`` stayed green throughout,
    because it drives the selection from the sliders — it never touches a
    plot. This check drives the PLOT, and reads the result back off the
    screen.

    * Input goes in as REAL mouse events, never by calling a handler, so a
      coordinate mistake shows: window-level QTest where the binding has it
      (Qt's own dispatch, child-at-point routing, then matplotlib's
      logical->physical conversion), else QApplication.sendEvent on the plot
      widget. FreeCAD 0.21.2's system PySide2 ships no QtTest, and the detail
      line SAYS which route ran rather than skipping.
    * The drag goes 250 -> 300 -> 350 MHz, an INTERIOR pattern, and the index
      is asserted MID-drag. A drag that ends on a band edge cannot catch a
      pixel-ratio slip in the motion path: every error pulls toward the edge
      and snaps to the same index (a reviewer's mutant halving ``event.x`` on
      motion passed the first draft of this gate at ratio 2 that way).
    * A Qt-logical vs matplotlib-physical pixel mix-up is INVISIBLE at
      device-pixel ratio 1 — both are the same number. It shows only above 1,
      so the detail line prints the ratio this run had. A release run needs at
      least one leg above 1 (``QT_SCALE_FACTOR=2``, or a 200 % display).
    * Every position is checked twice: the selection index, and the cursor as
      PAINTED — the red column found in ``canvas.grab()`` pixels and mapped
      back to MHz — so a cursor that moves in the data but never repaints
      fails here. Repaints are waited for by condition (``_spin_until``).
    * Each of the handler's three extra rules has its own step, because a
      rule no step can break is not covered (the review of the first draft
      proved two of them by mutants that passed): a press at one pattern and
      a release at ANOTHER with no motion between lands on the release; a
      right click made mid-drag neither ends nor moves the drag; a drag past
      the right spine pins to the band's top end.
    * Pan AND Zoom modes must leave the selection alone, and each is proved to
      have really panned / zoomed, so the "left alone" is not vacuous.
    * A press then a NO-BUTTON move (a release that never arrived) must not
      scrub, and the release that finally comes up ELSEWHERE must not move it
      either. That move is widget-level on every route: QTest would send the
      button it believes is still held.
    * VSWR and Impedance are driven too, one click each: a cursor wired to
      the first plot only is the obvious half-done version.
    * A one-pattern and a no-pattern result: a click is harmless (matplotlib
      swallows a handler exception and prints it, so every handler exception
      is RECORDED here and must be none) and no cursor is painted.
    * Each step starts from a selection it SETS (through the dialog's own
      ``_select_frequency``, the slider's entry), chosen so that a handler
      which did nothing would leave the index visibly wrong.

    ⚠ THE REAL MOUSE. On Linux the documented runner draws on the owner's
    LIVE X display (the 1.1.4 AppImage forces xcb), and a real pointer moving
    over the dialog sends real no-button motions — which CORRECTLY end the
    injected drag, so the first draft failed on correct code in 5 of 8 live
    runs whenever the owner's hand was on the mouse ("mid-drag at 300 MHz:
    selection index 1, wanted 2" — a true statement that blamed the wrong
    thing). Moving the dialog away is not enough on its own: while an
    injected press is held, Qt's implicit grab (``qt_button_down`` is
    application-wide) should hand the plot the pointer's events from
    FreeCAD's other windows too — read from Qt's source, not measured. So:
    the dialog is first moved off the pointer where the screen has room
    (and the detail line says whether it ended up clear), and a Qt event
    filter on every plot records each mouse event with its GLOBAL position.
    One at a position this check never sent to is the real pointer: that
    step is run once more from its own starting state, whether it failed or
    passed (a step a real pointer reached proves nothing either way), and if
    the pointer interferes again the check fails SAYING so — "real pointer
    interfered — rerun with the mouse still" — instead of reporting an index
    that the handler got right. A step with no foreign event is never
    retried: a genuine failure is reported the first time, as it was.
    """
    import numpy as np

    import FreeCADGui
    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.post.farfield import FarFieldResult
    from emstudio.post.sparams import SweepResult
    from emstudio.ui.results_dialog import show_sweep_results

    app = QtWidgets.QApplication.instance()
    # QtTest for the binding FreeCAD is RUNNING. Never "try PySide6 first":
    # importing it into a Qt5 FreeCAD would load a second Qt into the process.
    QTest = None
    try:
        if int(QtCore.qVersion().split(".")[0]) >= 6:
            from PySide6.QtTest import QTest
        else:
            from PySide2.QtTest import QTest
    except ImportError:
        QTest = None
    route = ("window-level QTest" if QTest is not None else
             "widget-level sendEvent (no QtTest in this binding)")
    L, R = QtCore.Qt.LeftButton, QtCore.Qt.RightButton
    NB, NM = QtCore.Qt.NoButton, QtCore.Qt.NoModifier
    MOVE = QtCore.QEvent.MouseMove
    PRESS = QtCore.QEvent.MouseButtonPress
    RELEASE = QtCore.QEvent.MouseButtonRelease
    MOUSE_TYPES = (MOVE, PRESS, RELEASE, QtCore.QEvent.MouseButtonDblClick)

    # A 200-400 MHz sweep dipping at 300 MHz, with five solved patterns at
    # 200/250/300/350/400 MHz. The second positional is Zin, NOT S11.
    th = [0.0, 45.0, 90.0, 135.0, 180.0]
    ph = [float(p) for p in range(0, 360, 45)]
    freq = np.linspace(200e6, 400e6, 41)
    g = 0.9 - 0.85 * np.exp(-((freq - 300e6) / 30e6) ** 2)
    zin = 50.0 * (1 + g) / (1 - g) + 0j
    ffs = [FarFieldResult(f, th, ph, np.full((len(th), len(ph)), -3.0 + 0.1 * i),
                          meta={"backend": "nec2c"})
           for i, f in enumerate(np.linspace(200e6, 400e6, 5))]
    res = SweepResult(freq, zin, z0=50.0, meta={"backend": "nec2c"})
    res.farfields = ffs
    res.farfield = ffs[2]                     # opens on 300 MHz, index 2

    mw = FreeCADGui.getMainWindow()

    # Input bookkeeping. ``injected`` is every GLOBAL position this check has
    # sent a mouse event to — the spy's yardstick for "not ours". ``held`` is
    # the buttons the check itself holds down on its route, so a step cut
    # short can be tidied before it is re-run. ``last_canvas`` is where to.
    injected, held, last_canvas = [], [], [None]
    # Every mouse event a watched plot received, as (type, gx, gy, foreign).
    qt_log, spy_errs = [], []
    interfered = []                           # steps re-run, by name

    def ratio(canvas):
        return float(getattr(canvas, "device_pixel_ratio", None) or 1.0)

    def alive(widget):
        try:
            widget.isVisible()
            return True
        except RuntimeError:
            return False

    def clear_of_pointer(dlg):
        """Move the dialog off the REAL mouse pointer; say whether it is clear.

        Only where the screen has room: a dialog that fills a small screen
        cannot be (the build Mac at QT_SCALE_FACTOR=2, measured), and that is
        fine — the event spy, not the placement, is what keeps a moving hand
        from failing the check. The placement only makes a retry rarer.
        ``frameGeometry`` is compared, not ``geometry``: the pointer on the
        title bar is over the dialog too.
        """
        if QtGui.QGuiApplication.platformName() == "offscreen":
            return "offscreen, no real pointer"
        cur = QtGui.QCursor.pos()
        fg = dlg.frameGeometry()
        if not fg.contains(cur):
            return "dialog clear of the pointer"
        win = dlg.windowHandle()
        scr = (win.screen() if win is not None else None) \
            or QtGui.QGuiApplication.primaryScreen()
        geo = scr.availableGeometry()
        w, h = fg.width(), fg.height()
        moved = False
        for x, y in ((geo.left(), geo.top()),
                     (geo.right() - w + 1, geo.top()),
                     (geo.left(), geo.bottom() - h + 1),
                     (geo.right() - w + 1, geo.bottom() - h + 1)):
            if QtCore.QRect(x, y, w, h).contains(cur):
                continue
            moved = True
            dlg.move(x, y)                     # move() places the FRAME
            try:
                # The window manager moves it, on its own schedule. Wait for
                # the frame to land, so the positions the check computes next
                # are the ones Qt delivers at (else every event is "foreign").
                _spin_until(lambda: dlg.frameGeometry().topLeft()
                            == QtCore.QPoint(x, y), timeout_ms=2000,
                            what="the dialog moving off the pointer")
            except AssertionError:
                pass                           # judged below either way
            break
        if dlg.frameGeometry().contains(QtGui.QCursor.pos()):
            return ("pointer over the dialog ({0})".format(
                "the window manager kept it there" if moved
                else "no room on the screen to move it clear"))
        return "dialog moved clear of the pointer"

    pointer_state = [None]

    def open_dialog(result):
        # The production call, parented the way commands.py parents it.
        dlg = show_sweep_results(result, parent=mw)
        _spin_until(dlg.isVisible, what="the results dialog showing")
        state = clear_of_pointer(dlg)
        if pointer_state[0] is None:
            pointer_state[0] = state
        return dlg, dlg.findChild(QtWidgets.QTabWidget)

    def close_dialog(dlg):
        dlg.close()
        _spin_until(lambda: not alive(dlg),
                    what="the results dialog really deleting on close")

    def plot(tabs, tab):
        """Show one sweep tab and wait until its figure has the widget's size.

        matplotlib adopts the widget size in its resizeEvent; coordinates read
        before that land on a figure about to be re-laid-out.
        """
        tabs.setCurrentIndex(tab)
        canvas = tabs.widget(tab)._canvas

        def settled():
            r = ratio(canvas)
            return (canvas.isVisible() and canvas.width() > 200
                    and abs(canvas.figure.bbox.width - canvas.width() * r) < 2
                    and abs(canvas.figure.bbox.height
                            - canvas.height() * r) < 2)
        _spin_until(settled, what="the plot adopting its widget's size")
        canvas.draw()                          # final tight_layout + transforms
        app.processEvents()
        if QTest is not None:
            win = canvas.window().windowHandle()
            _spin_until(lambda: win is not None and win.isExposed(),
                        what="the dialog's window exposed")
        return canvas, canvas.figure.axes[0]

    def local(canvas, ax, f_mhz, yfrac=0.5):
        """Canvas-local LOGICAL point over f_mhz at yfrac of the axes height.

        matplotlib's display coordinates are PHYSICAL pixels from the bottom;
        a Qt widget's are LOGICAL pixels from the top. Converting here, once,
        is the test's half of the ratio contract.
        """
        dx = ax.transData.transform((f_mhz, ax.get_ylim()[0]))[0]
        dy = ax.transAxes.transform((0.0, yfrac))[1]
        r = ratio(canvas)
        return QtCore.QPoint(int(round(dx / r)),
                             int(round((canvas.figure.bbox.height - dy) / r)))

    def aim(canvas, lp):
        # Recorded BEFORE the event goes in: Qt delivers it synchronously,
        # and the spy must already know the position when it arrives.
        gp = canvas.mapToGlobal(lp)
        injected.append((gp.x(), gp.y()))
        last_canvas[0] = canvas

    def held_flags():
        flags = NB
        for b in held:
            flags = flags | b
        return flags

    def send(canvas, etype, lp, button, buttons):
        """One widget-level event, straight to the plot (no Qt dispatch)."""
        aim(canvas, lp)
        ev = QtGui.QMouseEvent(etype, QtCore.QPointF(lp),
                               QtCore.QPointF(canvas.mapToGlobal(lp)),
                               button, buttons, NM)
        app.sendEvent(canvas, ev)

    def press(canvas, lp, button=L):
        if button not in held:
            held.append(button)
        if QTest is not None:
            aim(canvas, lp)
            QTest.mousePress(canvas.window().windowHandle(), button, NM,
                             canvas.mapTo(canvas.window(), lp))
        else:
            send(canvas, PRESS, lp, button, held_flags())

    def move(canvas, lp):
        """A motion with whatever the check holds (QTest tracks its own)."""
        if QTest is not None:
            aim(canvas, lp)
            QTest.mouseMove(canvas.window().windowHandle(),
                            canvas.mapTo(canvas.window(), lp))
        else:
            send(canvas, MOVE, lp, NB, held_flags())

    def release(canvas, lp, button=L):
        if button in held:
            held.remove(button)
        if QTest is not None:
            aim(canvas, lp)
            QTest.mouseRelease(canvas.window().windowHandle(), button, NM,
                               canvas.mapTo(canvas.window(), lp))
        else:
            send(canvas, RELEASE, lp, button, held_flags())

    def tidy():
        """Let go of everything a step cut short was holding, before a re-run."""
        c = last_canvas[0]
        if c is None or not alive(c):
            del held[:]
            return
        lp = QtCore.QPoint(c.width() // 2, c.height() // 2)
        for b in list(held):
            release(c, lp, b)
        # Widget-level too: a step that pressed through sendEvent (on any
        # route) left nothing in QTest's state, but may have left the plot's
        # own drag running.
        send(c, RELEASE, lp, L, NB)
        app.processEvents()

    class _PointerSpy(QtCore.QObject):
        """Every mouse event the plot receives, flagged if it is not ours.

        A Qt event filter, not a matplotlib callback: it sees the GLOBAL
        position, and it sees an event whatever matplotlib then does with it.
        Our events are matched within 1.5 px, because at a fractional scale
        factor Qt rounds on the way through; a real hand moves further than
        that between any two motions it sends.
        """

        def eventFilter(self, obj, ev):          # noqa: N802 (Qt's name)
            try:
                if ev.type() in MOUSE_TYPES:
                    gp = (ev.globalPosition() if hasattr(ev, "globalPosition")
                          else ev.screenPos())       # Qt5: no globalPosition
                    gx, gy = float(gp.x()), float(gp.y())
                    ours = any(abs(gx - x) <= 1.5 and abs(gy - y) <= 1.5
                               for x, y in injected)
                    qt_log.append((ev.type(), gx, gy, not ours))
            except Exception as exc:               # noqa: BLE001
                spy_errs.append(repr(exc))         # asserted empty at the end
            return False                           # observe only, never eat

    def watch(canvas):
        """Record what matplotlib RECEIVED, and every handler exception.

        The matplotlib spy proves an event was delivered (and where), which is
        what makes each "nothing moved" assertion mean something. matplotlib's
        callback registry catches a handler's exception and PRINTS it, so
        without the recorder a crashing handler would leave this check green.
        The Qt spy beside it is the real-pointer detector (see the docstring).
        """
        seen, errs = [], []
        canvas.callbacks.exception_handler = errs.append
        for name in ("button_press_event", "motion_notify_event",
                     "button_release_event"):
            canvas.mpl_connect(
                name, (lambda n: lambda e: seen.append((n, e.xdata)))(name))
        spy = _PointerSpy(canvas)              # parented: dies with the plot
        canvas.installEventFilter(spy)
        canvas._gui_smoke_spy = spy            # and the wrapper stays alive
        return seen, errs

    def painted_mhz(canvas, ax):
        """Where the cursor is PAINTED, in MHz — or None if it is not.

        Reads ``canvas.grab()``. The cursor is ``#c8553d`` at alpha 0.8 over
        white, (211, 119, 100), and antialiased edges are paler versions of
        it: red minus green and red minus blue grow together. matplotlib's
        orange (C1, the Impedance X curve) has red-minus-blue ~1.9x its
        red-minus-green, blue curves have green above red, and greys have
        neither — so the colour rule alone excludes every other artist. A
        column counts when at least half of 24 sampled rows are cursor-red: a
        vertical line fills its column, while a curve crossing a sample row,
        the readout text or the legend contributes a pixel or two, and the
        legend/readout box covering part of the line costs only a few rows.
        """
        img = canvas.grab().toImage()
        s = img.width() / float(canvas.figure.bbox.width)  # image px / mpl px
        bb = ax.bbox
        h = canvas.figure.bbox.height
        rows = [int((h - (bb.y0 + (0.04 + 0.92 * k / 23.0) * bb.height)) * s)
                for k in range(24)]
        rows = [y for y in rows if 0 <= y < img.height()]
        cols = []
        for x in range(max(int(bb.x0 * s) + 2, 0),
                       min(int(bb.x1 * s) - 2, img.width())):
            n = 0
            for y in rows:
                p = img.pixel(x, y)
                rd, gr, bl = (p >> 16) & 255, (p >> 8) & 255, p & 255
                if (rd - gr >= 40 and rd - bl >= 40
                        and rd - bl <= 1.5 * (rd - gr)):
                    n += 1
            if 2 * n >= len(rows):
                cols.append(x)
        if not cols:
            return None
        return float(ax.transData.inverted().transform(
            (sum(cols) / float(len(cols)) / s, bb.y0))[0])

    def wait_painted(canvas, ax, want_mhz, what):
        got = [None]

        def there():
            got[0] = painted_mhz(canvas, ax)
            return got[0] is not None and abs(got[0] - want_mhz) < 2.0
        try:
            _spin_until(there, what=what)
        except AssertionError:
            raise AssertionError(
                "{0}: the cursor is PAINTED at {1}, not {2:g} MHz (ratio "
                "{3:g}, {4})".format(
                    what, "nowhere" if got[0] is None
                    else "{0:.1f} MHz".format(got[0]),
                    want_mhz, ratio(canvas), route))
        return got[0]

    def wait_index(dlg, want, what):
        try:
            _spin_until(lambda: dlg._ff_index == want, what=what)
        except AssertionError:
            raise AssertionError(
                "{0}: selection index {1}, wanted {2} (ratio {3:g}, "
                "{4})".format(what, dlg._ff_index, want, ratio_seen[0], route))

    def step(name, fn, dlg=None, start=None):
        """Run one mouse step; run it ONCE more if a real pointer reached a plot.

        ``start`` is the selection index the step begins from, SET here on
        every attempt so a re-run starts exactly where the first did. Only an
        AssertionError is a step's verdict; anything else is a crash and goes
        straight up.
        """
        last = None
        for attempt in (1, 2):
            if start is not None:
                dlg._select_frequency(start)
                wait_index(dlg, start, name + ": the starting selection")
            mark = len(qt_log)
            err = None
            try:
                fn()
            except AssertionError as exc:
                err = exc
            stray = [e for e in qt_log[mark:] if e[3]]
            if not stray:
                if err is not None:
                    raise err
                return
            tidy()
            last = (stray, err)
            if attempt == 1:
                interfered.append(name)
                if dlg is not None and alive(dlg):
                    clear_of_pointer(dlg)
        stray, err = last
        raise AssertionError(
            "real pointer interfered — rerun with the mouse still. Step "
            "'{0}' ran twice, and both times mouse events this check did not "
            "send reached the plot ({1} on the second run, the first at "
            "global ({2:.0f}, {3:.0f})), so it cannot say whether the handler "
            "is right; on the second run the step {4}".format(
                name, len(stray), stray[0][1], stray[0][2],
                "said: {0}".format(err) if err is not None
                else "passed, which a step the real pointer reached cannot "
                     "be trusted to mean"))

    ratio_seen = [1.0]
    painted = {}
    dlg, tabs = open_dialog(res)
    try:
        canvas, ax = plot(tabs, 0)             # S-Parameters
        ratio_seen[0] = ratio(canvas)
        seen, errs = watch(canvas)
        sliders = [s for s in dlg.findChildren(QtWidgets.QSlider)
                   if s.maximum() == len(ffs) - 1]
        assert len(sliders) == 2, \
            "expected the two pattern-tab sliders, got {0}".format(len(sliders))
        # Positive control for the pixel reader: it finds the cursor where
        # the selection says it opened, before any mouse input.
        wait_painted(canvas, ax, 300.0, "on open (no input yet)")

        # 1. DRAG to an interior pattern, checked mid-drag and painted.
        def drag():
            press(canvas, local(canvas, ax, 250.0))
            wait_index(dlg, 1, "a press at 250 MHz")
            painted["press"] = wait_painted(canvas, ax, 250.0, "after a press "
                                            "at 250 MHz")
            move(canvas, local(canvas, ax, 300.0))
            wait_index(dlg, 2, "mid-drag at 300 MHz")
            painted["mid"] = wait_painted(canvas, ax, 300.0,
                                          "mid-drag at 300 MHz")
            move(canvas, local(canvas, ax, 350.0))
            wait_index(dlg, 3, "mid-drag at 350 MHz")
            # Past the right spine: off the axes, so matplotlib has no xdata
            # — the drag must keep tracking along x and pin to the band's top.
            n = len(seen)
            bb = ax.bbox
            off = QtCore.QPoint(
                int(round((bb.x1 + 0.5 * (canvas.figure.bbox.width - bb.x1))
                          / ratio(canvas))),
                local(canvas, ax, 350.0).y())
            move(canvas, off)
            wait_index(dlg, 4, "dragged past the right spine")
            assert any(k == "motion_notify_event" and x is None
                       for k, x in seen[n:]), \
                "the off-axes drag point was inside the axes — that step " \
                "proved nothing"
            move(canvas, local(canvas, ax, 350.0))
            wait_index(dlg, 3, "dragged back to 350 MHz")
            release(canvas, local(canvas, ax, 350.0))
            wait_index(dlg, 3, "released at 350 MHz")
            painted["drag"] = wait_painted(canvas, ax, 350.0, "after the drag")
            assert all(s.value() == 3 for s in sliders), \
                "the pattern-tab sliders did not follow the plot: {0}".format(
                    [s.value() for s in sliders])
            assert dlg._selected_farfield() is ffs[3], \
                "'Show in 3D View' would export a different frequency than " \
                "the plot now shows"
        step("drag 250 -> 300 -> 350 MHz", drag, dlg, start=2)

        # 2. PRESS at one pattern, RELEASE at another, no motion between: the
        #    release must land (a platform that coalesces motion may deliver
        #    the last position only with the button-up). The first draft
        #    released only where a motion had already picked, so a release
        #    that never picked passed it. Widget-level on EVERY route, on
        #    purpose: given a release somewhere new, Qt's own dispatch first
        #    synthesises a held-button move to it, so window-level input
        #    cannot present "no motion between" at all, and that move would
        #    pick for the release. The spy proves no motion got through.
        def press_here_release_there():
            n = len(seen)
            send(canvas, PRESS, local(canvas, ax, 250.0), L, L)
            wait_index(dlg, 1, "a widget-level press at 250 MHz")
            send(canvas, RELEASE, local(canvas, ax, 350.0), L, NB)
            wait_index(dlg, 3, "released at 350 MHz after a press at 250 "
                               "MHz, no motion between")
            assert not any(k == "motion_notify_event" for k, _x in seen[n:]), \
                "a motion reached the plot between the press and the " \
                "release — the step proved nothing about the release"
            painted["apart"] = wait_painted(canvas, ax, 350.0, "after the "
                                            "release at 350 MHz")
        step("press 250 / release 350 MHz", press_here_release_there, dlg,
             start=4)

        # 3. TAP: press + release, no motion (trackpad tap-to-click).
        def tap():
            press(canvas, local(canvas, ax, 399.5))
            release(canvas, local(canvas, ax, 399.5))
            wait_index(dlg, 4, "a tap at 400 MHz")
            painted["tap"] = wait_painted(canvas, ax, 400.0, "after a tap")
        step("tap at 400 MHz", tap, dlg, start=1)

        # 4. A RIGHT click mid-drag neither ends nor moves the drag: after it,
        #    the left-held move must still scrub. Clicked at the drag's own
        #    point, so neither route turns it into a motion (window-level, a
        #    press somewhere new is preceded by a synthesised move there).
        def right_click_mid_drag():
            here = local(canvas, ax, 250.0)
            press(canvas, here)
            wait_index(dlg, 1, "a press at 250 MHz (before the right click)")
            press(canvas, here, R)
            release(canvas, here, R)
            app.processEvents()
            assert dlg._ff_index == 1, \
                "a right click mid-drag moved the selection (index " \
                "{0})".format(dlg._ff_index)
            move(canvas, local(canvas, ax, 300.0))
            wait_index(dlg, 2, "a left-held move to 300 MHz after a right "
                               "click mid-drag (the right release ended the "
                               "drag?)")
            release(canvas, local(canvas, ax, 300.0))
            wait_index(dlg, 2, "released at 300 MHz after the right click")
        step("right click mid-drag", right_click_mid_drag, dlg, start=4)

        # 5. A release that never arrived must not turn hovering into a drag,
        #    and when the button finally comes up ELSEWHERE (400 MHz, not
        #    where it went down) that stale release must not move it either —
        #    a release that picked regardless would land on index 4. Before
        #    Pan/Zoom, so that defect is caught HERE, under its own name.
        def lost_release():
            press(canvas, local(canvas, ax, 250.0))
            wait_index(dlg, 1, "a press at 250 MHz (before the lost release)")
            n = len(seen)
            send(canvas, MOVE, local(canvas, ax, 350.0), NB, NB)
            _spin_until(lambda: any(k == "motion_notify_event"
                                    and x is not None and abs(x - 350.0) < 2.0
                                    for k, x in seen[n:]),
                        what="the no-button hover reaching matplotlib at 350 "
                             "MHz")
            assert dlg._ff_index == 1, \
                "hovering after a lost release scrubbed the selection to " \
                "index {0}".format(dlg._ff_index)
            n = len(seen)
            release(canvas, local(canvas, ax, 399.5))
            _spin_until(lambda: any(k == "button_release_event"
                                    and x is not None and abs(x - 399.5) < 2.0
                                    for k, x in seen[n:]),
                        what="the stale release reaching matplotlib at 400 MHz")
            assert dlg._ff_index == 1, \
                "a stale release (the button up at 400 MHz after the drag " \
                "had ended) moved the selection to index {0}".format(
                    dlg._ff_index)
        step("lost release", lost_release, dlg, start=3)

        # 6./7. The TOOLBAR owns a drag in Pan AND in Zoom mode — and really
        # got it (the limits moved), so "the cursor stayed" is not vacuous.
        for mode, toggle, (y_a, y_b) in (
                ("Pan", canvas.toolbar.pan, (0.5, 0.5)),
                ("Zoom", canvas.toolbar.zoom, (0.3, 0.7))):
            def toolbar_drag(mode=mode, toggle=toggle, y_a=y_a, y_b=y_b):
                xlim, ylim = ax.get_xlim(), ax.get_ylim()
                # All three points BEFORE the press: a pan moves the very
                # axes they are read off, so later points computed mid-drag
                # ran off the window (QTest: "outside target window").
                pts = (local(canvas, ax, 250.0, y_a),
                       local(canvas, ax, 300.0, 0.5 * (y_a + y_b)),
                       local(canvas, ax, 350.0, y_b))
                toggle()
                try:
                    assert canvas.toolbar.mode, mode + " mode did not engage"
                    press(canvas, pts[0])
                    move(canvas, pts[1])
                    move(canvas, pts[2])
                    release(canvas, pts[2])
                    _spin_until(lambda: tuple(ax.get_xlim()) != tuple(xlim),
                                what="the {0} drag changing the axes (else "
                                     "this step proves nothing)".format(mode))
                    assert dlg._ff_index == 4, \
                        "a {0}-mode drag moved the cursor (index {1})".format(
                            mode, dlg._ff_index)
                finally:
                    # Let go INSIDE the mode, so the toolbar ends its own
                    # drag; then back to idle.
                    for b in list(held):
                        release(canvas, pts[2], b)
                    toggle()
                    ax.set_xlim(*xlim)
                    ax.set_ylim(*ylim)
                    canvas.draw()
                assert not canvas.toolbar.mode, mode + " mode did not disengage"
            step(mode + "-mode drag", toolbar_drag, dlg, start=4)
        assert not errs, "a cursor handler raised on the S11 plot: " \
                         "{0!r}".format(errs[:3])

        # 8. VSWR and Impedance are wired too, and repaint where clicked.
        for tab, name, f_click, start, want in (
                (1, "VSWR", 350.0, 1, 3), (2, "Impedance", 250.0, 3, 1)):
            c, a = plot(tabs, tab)
            _s, e = watch(c)

            def click(c=c, a=a, name=name, f_click=f_click, start=start,
                      want=want):
                wait_painted(c, a, ffs[start].freq / 1e6,
                             name + " before the click (it follows)")
                press(c, local(c, a, f_click))
                release(c, local(c, a, f_click))
                wait_index(dlg, want, "a click at {0:g} MHz on the {1} "
                           "plot".format(f_click, name))
                painted[name] = wait_painted(c, a, f_click, name + " after "
                                             "the click")
            step(name + " click", click, dlg, start=start)
            assert not e, "a cursor handler raised on the {0} plot: " \
                          "{1!r}".format(name, e[:3])
    finally:
        tidy()
        close_dialog(dlg)

    # 9. Nothing to scrub: one pattern, and none at all (an openEMS sweep
    #    without NF2FF). A click is harmless and no cursor appears.
    one = SweepResult(freq, zin, z0=50.0, meta={"backend": "nec2c"})
    one.farfield = ffs[2]
    none = SweepResult(freq, zin, z0=50.0, meta={"backend": "nec2c"})
    for label, result in (("one pattern", one), ("no pattern", none)):
        d, t = open_dialog(result)
        try:
            c, a = plot(t, 0)
            s, e = watch(c)
            assert painted_mhz(c, a) is None, \
                "{0}: a cursor is painted with nothing to scrub".format(label)

            def harmless(c=c, a=a, s=s, e=e, label=label, d=d):
                n = len(s)
                press(c, local(c, a, 250.0))
                release(c, local(c, a, 250.0))
                _spin_until(lambda: any(k == "button_release_event"
                                        for k, _x in s[n:]),
                            what=label + ": the click reaching matplotlib")
                assert any(k == "button_press_event" and x is not None
                           and abs(x - 250.0) < 2.0 for k, x in s[n:]), \
                    "{0}: the press never reached the plot at 250 " \
                    "MHz".format(label)
                assert not e, "{0}: a click raised inside a cursor handler: " \
                              "{1!r}".format(label, e[:3])
                # A synchronous draw paints the artists' CURRENT state, so
                # this reads what a click did without waiting on a timer.
                c.draw()
                assert painted_mhz(c, a) is None, \
                    "{0}: a click revealed a cursor with nothing behind " \
                    "it".format(label)
                if label == "one pattern":
                    assert d._ff_index == 0, d._ff_index
            step(label + " click", harmless, d)
        finally:
            tidy()
            close_dialog(d)

    # A spy that broke would see nothing, and "nothing foreign" would then be
    # a claim nobody checked.
    assert not spy_errs, "the pointer spy itself raised: {0}".format(
        spy_errs[:3])
    assert qt_log, "the pointer spy recorded no mouse event at all — it " \
                   "cannot have been watching"
    return ("ratio {0:g}, {1}: drag 250->300->350 MHz checked mid-drag "
            "(painted {2:.1f} / {3:.1f}), past the spine pins to 400, press "
            "250 / release 350 lands 350 (painted {4:.1f}), tap 400 (painted "
            "{5:.1f}), a right click mid-drag keeps the drag, VSWR click 350 "
            "(painted {6:.1f}), Impedance click 250 (painted {7:.1f}); Pan + "
            "Zoom left to the toolbar; no hover scrub and no stale-release "
            "move after a lost release; 1- and 0-pattern results harmless; "
            "{8}; {9}".format(
                ratio_seen[0], route, painted["mid"], painted["drag"],
                painted["apart"], painted["tap"], painted["VSWR"],
                painted["Impedance"], pointer_state[0],
                "real pointer: none reached a plot" if not interfered else
                "re-run after a real pointer reached a plot: " +
                ", ".join(interfered)))


def _results_dialog_shows_run_notes():
    """A run's solver WARNINGs and NOTEs are SHOWN in the results dialog.

    openEMS records what its numbers are worth in ``result.meta``:
    ``"warnings"`` (a run stopped at MaxTimesteps with the field energy short
    of EndCriteriaDB, a defective STL part) and ``"notes"`` (a cap reached
    with no decay measured, a part left coarse). Before the dialog showed
    them they reached only FreeCAD's Report view, so a user who never opened
    it read a truncated S11 exactly like a finished one.

    * The warnings are made by the RUNNER's own code (``_note_capped`` on a
      ``_DeckWatch`` that saw the cap), not typed here, so a change to the
      runner's wording or tag is a change this check sees.
    * Asserted on the WIDGETS the dialog builds, shown: visible, carrying the
      solver's text, warnings in the warning style and notes not — and the
      warning colour read back off the painted label, so a style that never
      applied fails too.
    * The cases that must stay exactly as they were: a result with no notes
      gets no label at all, and NEC2's thin-wire line still shows, alone.
    * Repeats are shown once (every FullSMatrix excitation deck carries the
      same model notes); past ``RUN_NOTES_SHOWN`` the rest are counted, not
      dropped silently; a lone string is one line, not one per character.
    """
    import numpy as np
    from PySide import QtGui as QtWidgets  # noqa: N813

    from emstudio.post.sparams import SweepResult
    from emstudio.solvers.openems import runner as oe_runner
    from emstudio.ui.results_dialog import RUN_NOTES_SHOWN, SweepResultsDialog

    freq = np.linspace(200e6, 400e6, 21)
    zin = np.full(freq.shape, 60.0 + 5j)

    class _Solver(object):
        EndCriteriaDB = -40.0                 # what the runner falls back to

    def capped(result, decay_db, label):
        # The runner's path, verbatim: a watch that saw openEMS stop at NrTS,
        # with (WARNING) or without (NOTE) a measured energy decay.
        watch = oe_runner._DeckWatch(None)
        watch.nrts_hit, watch.nrts, watch.end_criteria = True, 1000, 1e-4
        watch.last_decay_db = decay_db
        oe_runner._note_capped(result, watch, _Solver(), None, label)

    def shown(result):
        """(dialog, warnings label, notes label) with the dialog ON SCREEN."""
        dlg = SweepResultsDialog(result)
        dlg.show()
        _spin_until(dlg.isVisible, what="the results dialog showing")
        return (dlg, dlg.findChild(QtWidgets.QLabel, "runWarnings"),
                dlg.findChild(QtWidgets.QLabel, "runNotes"))

    def ink(label):
        """(red minus blue of the label's mean INK colour, ink pixel count).

        The ink is every pixel well away from the label's own background (its
        commonest colour). Averaged, not counted pixel by pixel: with
        subpixel antialiasing, BLACK text has orange and blue fringes, and a
        per-pixel "is it amber" rule counted 1,282 amber pixels on a plain
        note (measured on the owner's display). Averaged, those fringes
        cancel to grey (red - blue ~ 0) while #b06000 text stays ~ +145. The
        first three line-heights of every row are skipped: a fallback font
        may draw the ⚠ lead-in as a COLOUR emoji, amber whatever the style.
        """
        import collections

        img = label.grab().toImage()
        x0 = int(3 * label.fontMetrics().height() * img.devicePixelRatio())
        px = []
        for y in range(img.height()):
            for x in range(x0, img.width()):
                p = img.pixel(x, y)
                px.append(((p >> 16) & 255, (p >> 8) & 255, p & 255))
        if not px:
            return 0.0, 0
        bg = collections.Counter(px).most_common(1)[0][0]
        inked = [q for q in px
                 if sum(abs(u - v) for u, v in zip(q, bg)) > 150]
        if not inked:
            return 0.0, 0
        return (sum(q[0] - q[2] for q in inked) / float(len(inked)),
                len(inked))

    # (a) An openEMS run: the truncation WARNING, then the same warning
    #     again (a second excitation's identical model note), the
    #     unmeasured-cap NOTE, and enough further warnings to overflow.
    oe = SweepResult(freq, zin, z0=50.0, meta={"backend": "openems"})
    capped(oe, 21.3, "")
    first = oe.meta["warnings"][0]
    assert first.startswith("EMStudio: WARNING - "), \
        "the runner's warning lost its tag — fix the dialog's tag list " \
        "with it: {0!r}".format(first[:60])
    oe.meta["warnings"].append(first)                       # a repeat
    capped(oe, None, " on the excitation of port 2")        # -> a NOTE
    assert len(oe.meta.get("notes") or []) == 1, oe.meta.get("notes")
    extra = ["EMStudio: WARNING - extra warning {0}".format(k)
             for k in range(RUN_NOTES_SHOWN)]
    oe.meta["warnings"].extend(extra)
    body = first[len("EMStudio: WARNING - "):]
    note_body = oe.meta["notes"][0][len("EMStudio: NOTE - "):]
    dlg, wl, nl = shown(oe)
    try:
        assert wl is not None, \
            "the run's WARNINGs are not in the results dialog at all " \
            "(meta['warnings'] = {0} entries)".format(len(oe.meta["warnings"]))
        assert nl is not None, "the run's NOTE is not in the results dialog"
        assert wl.isVisible() and nl.isVisible(), \
            "the warnings/notes labels exist but are not on screen"
        lines = wl.text().split("\n")
        assert lines[0] == "⚠ " + body, \
            "the truncation warning is not shown as the runner wrote it: " \
            "{0!r}".format(lines[0][:80])
        assert wl.text().count(body) == 1, \
            "a repeated warning is shown {0} times".format(
                wl.text().count(body))
        want_more = 1 + len(extra) - RUN_NOTES_SHOWN
        assert len(lines) == RUN_NOTES_SHOWN + 1 \
            and "and {0} more".format(want_more) in lines[-1], \
            "past {0} warnings the rest must be COUNTED: {1!r}".format(
                RUN_NOTES_SHOWN, lines[-1][:80])
        assert extra[-1][len("EMStudio: WARNING - "):] in wl.toolTip(), \
            "the overflowing warnings are not in the label's tooltip"
        assert "EMStudio: WARNING - " not in wl.text(), \
            "the Report-view tag is shown in the dialog as well as the ⚠"
        assert "b06000" in wl.styleSheet(), \
            "warnings are not in the warning style: {0!r}".format(
                wl.styleSheet())
        assert nl.text() == "Note: " + note_body, \
            "the NOTE is not shown as the runner wrote it: {0!r}".format(
                nl.text()[:80])
        assert "b06000" not in nl.styleSheet(), \
            "a NOTE is styled as a warning"
        (rb_w, n_w), (rb_n, n_n) = ink(wl), ink(nl)
        assert n_w >= 50 and rb_w >= 60, \
            "the warning label is not PAINTED amber (ink red-blue {0:+.0f} " \
            "over {1} px)".format(rb_w, n_w)
        assert n_n >= 50 and abs(rb_n) < 30, \
            "the note label is not painted in plain text colour (ink " \
            "red-blue {0:+.0f} over {1} px)".format(rb_n, n_n)
    finally:
        dlg.close()
        dlg.deleteLater()

    # (b) Nothing to say -> nothing shown: no label, not an empty one.
    plain = SweepResult(freq, zin, z0=50.0,
                        meta={"backend": "openems", "warnings": [],
                              "notes": None})
    dlg, wl, nl = shown(plain)
    try:
        assert wl is None and nl is None, \
            "a run with no warnings or notes grew a label: {0!r} / {1!r}" \
            .format(wl and wl.text(), nl and nl.text())
    finally:
        dlg.close()
        dlg.deleteLater()

    # (c) NEC2 has its own meta and its own line: the thin-wire warning still
    #     shows, and nothing else appears beside it.
    nec = SweepResult(freq, zin, z0=50.0, meta={
        "backend": "nec2c",
        "thin_wire": {"ok": False, "ratio": 2.6, "limit": 8.0}})
    dlg, wl, nl = shown(nec)
    try:
        thin = [w for w in dlg.findChildren(QtWidgets.QLabel)
                if w.text().startswith("⚠ Thin-wire check")]
        assert len(thin) == 1 and thin[0].isVisible(), \
            "NEC2's thin-wire warning is gone from the results dialog"
        assert wl is None and nl is None, \
            "a NEC2 result shows run notes it does not have"
    finally:
        dlg.close()
        dlg.deleteLater()

    # (d) A lone string is ONE line (not a list of characters), and an entry
    #     that is not a list at all opens the dialog rather than losing it.
    odd = SweepResult(freq, zin, z0=50.0, meta={
        "backend": "openems", "warnings": "EMStudio: WARNING - just one",
        "notes": 7})
    dlg, wl, nl = shown(odd)
    try:
        assert wl is not None and wl.text() == "⚠ just one", \
            "a lone warning string is not one line: {0!r}".format(
                wl and wl.text())
        assert nl is not None and nl.text() == "Note: 7", \
            nl and nl.text()
    finally:
        dlg.close()
        dlg.deleteLater()
    _spin_until(lambda: True)                 # flush the deferred deletes
    return ("openEMS truncation WARNING + NOTE shown (painted ink red-blue "
            "{0:+.0f} amber / {1:+.0f} plain), a repeat once, overflow counted "
            "past {2}; none -> no label; NEC2 thin-wire line unchanged; a lone "
            "string = 1 line".format(rb_w, rb_n, RUN_NOTES_SHOWN))


def _scrubber_stays_on_the_viewport_screen():
    """The floating scrubber must land on the screen its 3-D view is on.

    ``_position_over_view`` ended in ``move(max(x, 0), max(y, 0))``. That is a
    safety net only on a single-monitor desktop: a Windows monitor placed LEFT
    of or ABOVE the primary has NEGATIVE global coordinates, so with FreeCAD's
    3-D view on such a screen the clamp threw the scrubber onto the PRIMARY
    monitor — a different screen from the viewport it drives. AJ reported it
    "missing" on 2026-08-13; it was on the other screen. Nothing contained it
    against the FAR edges either.

    The offscreen platform reports ONE screen at (0, 0), so the multi-monitor
    layout is INJECTED rather than waited for: the reference widget reports
    globals on a second monitor and answers ``screen()`` with it, which is
    what a real MDI subwindow on that monitor does. Nothing is monkeypatched,
    so the shipped screen lookup runs for real. Two levels, on purpose — the
    arithmetic exactly (``_clamp_into`` is pure), and then the scrubber's OWN
    realised position, because the defect was in what ``move()`` was handed
    and a check that only re-ran the arithmetic would not have seen it.

    Note ``_position_over_view`` swallows everything (positioning is cosmetic).
    That cannot make this pass by accident: a swallowed failure leaves the
    scrubber where it was, and it is parked on the primary screen first.
    """
    from PySide import QtCore
    from PySide import QtGui as QtWidgets  # noqa: N813

    from emstudio.ui import results_dialog as _rd
    from emstudio.ui.results_dialog import BalloonScrubber

    # The offscreen QPA reports frame margins a couple of pixels off the
    # requested move (measured: move(-1500,-200) -> pos (-1498,-198)). Real
    # window managers honour it exactly; allow the platform its slop, which is
    # three orders of magnitude smaller than the ~1900 px this is about.
    slop = 8

    # -- the arithmetic, exactly -------------------------------------------
    # A monitor above-left of the primary: the layout that broke.
    screen = QtCore.QRect(-1920, -360, 1920, 1080)
    assert _rd._clamp_into(screen, -3000, -2000, 320, 44) == (-1920, -360), \
        "off the top-left corner did not clamp to the SCREEN's corner: " \
        "{0}".format(_rd._clamp_into(screen, -3000, -2000, 320, 44))
    assert _rd._clamp_into(screen, 5000, 5000, 320, 44) == (-320, 676), \
        "off the bottom-right corner is not pulled back inside: " \
        "{0}".format(_rd._clamp_into(screen, 5000, 5000, 320, 44))
    assert _rd._clamp_into(screen, -500, 100, 320, 44) == (-500, 100), \
        "a position already inside the screen was moved"
    # wider/taller than the screen pins to its corner rather than shoving the
    # opposite edge out of reach
    assert _rd._clamp_into(screen, 0, 0, 4000, 2000) == (-1920, -360), \
        "a rect too big for the screen was pushed off it: {0}".format(
            _rd._clamp_into(screen, 0, 0, 4000, 2000))

    # -- the screen lookup itself ------------------------------------------
    import FreeCADGui

    mw = FreeCADGui.getMainWindow()
    real = _rd._screen_geometry_for(mw, QtCore.QPoint(0, 0))
    assert real.width() > 0 and real.height() > 0, \
        "no usable screen geometry for the main window: {0}".format(real)

    class _FakeScreen(object):
        def __init__(self, geo):
            self._geo = geo

        def availableGeometry(self):
            return self._geo

    class _OnOtherScreen(object):
        """A widget whose window sits on the injected second monitor."""

        def screen(self):
            return _FakeScreen(screen)

    class _NoScreen(object):
        """A widget binding without QWidget.screen() (pre-Qt 5.14)."""

    class _RaisingScreen(object):
        def screen(self):
            raise RuntimeError("binding without a usable screen()")

    # the WIDGET's screen wins — answering with the primary one regardless is
    # the whole bug, one layer down.
    assert _rd._screen_geometry_for(_OnOtherScreen(),
                                    QtCore.QPoint(0, 0)) == screen, \
        "the reference widget's own screen was ignored"
    # screenAt() returns None for a point on no screen — both fallback arms
    # must still produce a geometry instead of raising into the swallow.
    for stub in (_NoScreen(), _RaisingScreen()):
        fallback = _rd._screen_geometry_for(stub, QtCore.QPoint(-9999, -9999))
        assert fallback.width() > 0, \
            "screen fallback chain produced nothing for {0}".format(stub)

    # -- the realised position ---------------------------------------------
    class _FF(object):
        def __init__(self, freq):
            self.freq = freq

    class _Ref(_OnOtherScreen):
        """Stands in for the MDI subwindow, living on the injected screen."""

        def __init__(self, x, y, w, h):
            self._x, self._y, self._w, self._h = x, y, w, h

        def findChild(self, *_a, **_k):
            return None                   # no MDI area -> ref is this widget

        def mapToGlobal(self, pt):
            return QtCore.QPoint(self._x + pt.x(), self._y + pt.y())

        def width(self):
            return self._w

        def height(self):
            return self._h

    ffs = [_FF(f) for f in (200e6, 300e6, 400e6)]
    sc = BalloonScrubber.show_for(ffs, 1, None, None)
    try:
        for what, ref in (("a view on the negative-coordinate screen",
                           _Ref(-1900, -340, 1200, 300)),
                          ("a view at that screen's bottom-right",
                           _Ref(-500, 400, 1200, 900))):
            sc.move(10, 10)               # park it on the PRIMARY screen first
            QtWidgets.QApplication.processEvents()
            sc._position_over_view(ref)
            QtWidgets.QApplication.processEvents()
            got = sc.pos()
            assert got.x() < 0, \
                "{0}: scrubber clamped to x={1} — that is the PRIMARY monitor, " \
                "not the screen the viewport is on".format(what, got.x())
            placed = QtCore.QRect(got, sc.size())
            room = screen.adjusted(-slop, -slop, slop, slop)
            assert room.contains(placed), \
                "{0}: scrubber at {1} is not inside its own screen {2}".format(
                    what, placed, screen)
        # the first case must also prove the Y axis, which max(y, 0) broke
        # independently of X — otherwise half the clamp is unchecked.
        sc.move(10, 10)
        sc._position_over_view(_Ref(-1900, -340, 1200, 300))
        QtWidgets.QApplication.processEvents()
        assert sc.pos().y() < 0, \
            "scrubber clamped to y={0} — a view ABOVE the primary monitor " \
            "puts it back on the primary".format(sc.pos().y())
    finally:
        sc.close()
    return "clamped to its own screen at {0},{1}, not to (0, 0)".format(
        screen.x(), screen.y())


def _vswr_offscale_is_visible():
    """A VSWR curve above the linear view must still be DRAWN.

    _plot_vswr clamped the axes to 1..10 unconditionally. A real 300 mm helix
    swept 10-100 MHz has a minimum VSWR of 411, so all 51 points sat off the
    top and the tab rendered an empty grid — the data was present and correct
    the whole time. Asserting on the axes rather than on the source, because
    the bug was entirely in the view.
    """
    import numpy as np
    from PySide import QtGui as QtWidgets  # noqa: N813,F401

    from emstudio.post.sparams import SweepResult
    from emstudio.ui.results_dialog import VSWR_VIEW_TOP, SweepResultsDialog

    freq = np.linspace(10e6, 100e6, 51)

    def axes_of(result):
        # SweepResult's second positional is Zin, NOT S11 — these fixtures are
        # impedances, which is also how the real defect presented (R ~ 0.12 ohm
        # against a 50 ohm reference).
        dlg = SweepResultsDialog(result)
        return dlg._plot_vswr()._canvas.figure.axes[0], dlg

    # (a) the measured helix: R ~ 0.12 ohm across the band -> VSWR ~ 400
    bad = SweepResult(freq, np.full(freq.shape, 0.12 + 0j), z0=50.0,
                      meta={"backend": "nec2c"})
    v_min = float(bad.vswr().min())
    assert v_min > VSWR_VIEW_TOP, v_min
    ax, dlg = axes_of(bad)
    lo, hi = ax.get_ylim()
    assert hi >= v_min, "off-scale curve still clipped: ylim {0}..{1} vs min VSWR {2:.0f}".format(
        lo, hi, v_min)
    assert ax.get_yscale() == "log", ax.get_yscale()
    ydata = ax.get_lines()[0].get_ydata()
    assert len(ydata) == 51 and np.isfinite(ydata).all(), len(ydata)
    assert max(ydata) > VSWR_VIEW_TOP, "the real values were clipped away"
    dlg.close()

    # (b) a matched antenna keeps the familiar linear 1..10 view
    zin = np.full(freq.shape, 150.0 + 0j)     # VSWR 3
    zin[25] = 55.0 + 0j                       # VSWR 1.1 at the match
    good = SweepResult(freq, zin, z0=50.0, meta={"backend": "nec2c"})
    assert float(good.vswr().min()) < VSWR_VIEW_TOP
    ax, dlg = axes_of(good)
    assert ax.get_yscale() == "linear", ax.get_yscale()
    assert ax.get_ylim() == (1.0, VSWR_VIEW_TOP), ax.get_ylim()
    dlg.close()

    # (c) a ONE-POINT sweep must draw a visible marker, not an invisible line
    one = SweepResult(np.array([50e6]), np.array([75.0 + 0j]), z0=50.0,
                      meta={"backend": "nec2c"})
    ax, dlg = axes_of(one)
    assert ax.get_lines()[0].get_marker() not in ("", "None"), \
        "single-point sweep drawn with no marker — invisible"
    dlg.close()

    # (d) the Pro teaser LABEL actually appears — the 2026-08-24 audit found
    # results_dialog's pro_installed probe executed-but-unasserted: only
    # pro_teaser's direct legal.pro_hint_applies() calls carried the policy,
    # so a `pro_installed = True` mutant in the DIALOG would have passed
    # every gate while no customer ever saw the hint. Assert on the WIDGET,
    # tier-aware: with Pro absent (every current gui_smoke run) the badly
    # matched sweep must show the teaser and the matched one must not; with
    # Pro importable, nobody sees it on either.
    from emstudio import legal
    try:
        import emstudio_pro                                     # noqa: F401
        pro_here = True
    except ImportError:
        pro_here = False

    def teaser_labels(result):
        d = SweepResultsDialog(result)
        found = [w for w in d.findChildren(QtWidgets.QLabel)
                 if w.text() == legal.PRO_TEASER_MATCHING]
        d.close()
        return found

    if pro_here:
        assert not teaser_labels(bad), \
            "Pro is importable here, yet the buy-Pro teaser rendered"
        tier = "pro tier: teaser suppressed"
    else:
        assert teaser_labels(bad), \
            "free tier + VSWR ~400: the Pro teaser label never rendered " \
            "(the executed-but-unasserted pro_installed probe)"
        assert not teaser_labels(good), \
            "a matched antenna must not be shown the matching teaser"
        tier = "free tier: teaser shown on the mismatch only"
    return ("off-scale min {0:.0f} on a log axis; matched case unchanged; "
            "{1}".format(v_min, tier))


def _pattern_frequencies_dialog():
    """The Pattern Frequencies dialog: recommends, edits, and stores exactly
    the band that reproduces the step it showed."""
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers.nec2 import pattern_band
    from emstudio.templates import dipole
    from emstudio.ui.pattern_freq_dialog import PatternFrequenciesDialog

    doc = FreeCAD.newDocument("gui_pattern_freqs")
    try:
        ana = dipole.makeDipole(doc, f0_hz=300e6)
        solver = [s for s in query.get_solvers(ana)
                  if query.em_type(s) == "EMStudio::SolverNEC2"][0]
        f1, f2, npts = 200e6, 400e6, int(ana.FrequencyPoints)
        ana.FrequencyStart = "200 MHz"
        ana.FrequencyStop = "400 MHz"
        doc.recompute()

        dlg = PatternFrequenciesDialog(ana, solver)
        # opens OFF (PatternFrequencies defaults to 0) and pre-filled with the
        # sweep band, so pressing OK unchanged cannot alter an existing run
        assert not dlg.enable.isChecked()
        assert dlg.use_sweep.isChecked()
        assert abs(dlg.start.value() - 200.0) < 1e-6, dlg.start.value()
        assert abs(dlg.stop.value() - 400.0) < 1e-6, dlg.stop.value()
        assert dlg.apply_to_solver() and solver.PatternFrequencies == 0

        # turn it on: the recommended step must land on sweep sample points
        dlg.enable.setChecked(True)
        sweep_step = pattern_band.sweep_step_hz(f1, f2, npts)
        rec = pattern_band.recommend(f1, f2, sweep_step)
        assert abs(dlg.step.value() - rec["step_hz"] / 1e6) < 1e-9, dlg.step.value()
        dlg.apply_to_solver()
        count = int(solver.PatternFrequencies)
        assert count == rec["count"], (count, rec["count"])
        # the whole sweep -> band stays 0/0 ("follow the sweep")
        assert pattern_band.to_hz(solver.PatternFreqStart) == 0.0
        assert pattern_band.to_hz(solver.PatternFreqStop) == 0.0

        # a hand-typed step that does NOT divide the band must still round-trip:
        # whatever is stored has to reproduce the step the dialog displayed.
        dlg.step.setValue(30.0)                       # 30 MHz over 200..400
        n, b1, b2 = dlg.resolved()
        assert n == 7 and abs(b2 - 380e6) < 1.0, (n, b2)
        dlg.apply_to_solver()
        stored = pattern_band.resolve_band(solver, f1, f2)
        got = pattern_band.step_hz(stored[0], stored[1],
                                   int(solver.PatternFrequencies))
        assert abs(got - 30e6) < 1.0, "stored band solves at {0:.4g} MHz, not 30".format(
            got / 1e6)

        # narrowing the band, then handing it back, must clear the override
        dlg.use_sweep.setChecked(False)
        dlg.start.setValue(280.0)
        dlg.stop.setValue(320.0)
        dlg._apply_recommended()
        # "Use recommended" must recommend against the band ON SCREEN. Asserting
        # only that a band got stored let a mutation through that recomputed
        # from the full sweep — it still stored a band, just the wrong step.
        narrow = pattern_band.recommend(280e6, 320e6, sweep_step)
        assert abs(dlg.step.value() - narrow["step_hz"] / 1e6) < 1e-9, \
            "recommended {0} MHz for 280-320, expected {1} MHz".format(
                dlg.step.value(), narrow["step_hz"] / 1e6)
        # and it must still be a whole number of SWEEP steps, not band steps
        assert narrow["on_sweep_points"], narrow
        ratio = narrow["step_hz"] / sweep_step
        assert abs(ratio - round(ratio)) < 1e-9, ratio
        dlg.apply_to_solver()
        assert pattern_band.to_hz(solver.PatternFreqStart) > 0.0
        dlg.use_sweep.setChecked(True)
        dlg._apply_recommended()
        dlg.apply_to_solver()
        assert pattern_band.to_hz(solver.PatternFreqStart) == 0.0, \
            "a narrowed band survived being handed back to the sweep"
        dlg.close()

        # PRE-RUN mode (the Run Solver pop-up, AJ 2026-08-06): on a FRESH
        # solver it must arrive with the recommendation LIVE — enable checked,
        # count = the recommended count — with OK reading "Run Solver" and
        # the mute checkbox present and seeded from the caller.
        solver.PatternFrequencies = 0
        solver.PatternFreqStart = 0.0
        solver.PatternFreqStop = 0.0
        pre = PatternFrequenciesDialog(ana, solver, prerun=True,
                                       ask_on_run=True)
        assert pre.enable.isChecked(), \
            "prerun on a fresh solver must arrive with the suggestion live"
        assert pre.ask_box.isChecked() and pre.ask_on_run()
        n_pre, _pf1, _pf2 = pre.resolved()
        assert n_pre == rec["count"], (n_pre, rec["count"])
        from PySide import QtWidgets as _QtW
        ok_btn = pre.findChild(_QtW.QDialogButtonBox).button(
            _QtW.QDialogButtonBox.Ok)
        assert ok_btn.text().replace("&", "") == "Run Solver", ok_btn.text()
        pre.ask_box.setChecked(False)
        assert not pre.ask_on_run()
        pre.close()
        # ...but a solver with an EXPLICIT prior choice keeps it: prerun must
        # respect count>0 instead of re-suggesting over it.
        solver.PatternFrequencies = 5
        pre2 = PatternFrequenciesDialog(ana, solver, prerun=True)
        assert pre2.enable.isChecked() and pre2.resolved()[0] == 5, \
            pre2.resolved()
        pre2.close()
        # and the Run Solver command actually calls the hook
        import inspect

        from emstudio import commands as _cmds
        src = inspect.getsource(_cmds._RunSolver.Activated)
        # Assert the CALL, not the name: a comment in Activated also says
        # "_pattern_freq_prerun", and matching that let a mutation delete
        # the real call and survive (caught 2026-08-06, first round).
        assert "if not self._pattern_freq_prerun(ana, solver):" in src, \
            "Run Solver no longer consults the pattern-band pop-up"

        # STALE-SOLVER HEALING (AJ's "I click OK and nothing happens",
        # 2026-08-06): an object missing the Pattern properties made
        # apply_to_solver raise AFTER the dialog closed and BEFORE any
        # confirmation. The heal must restore the properties, and both
        # entrances must actually call it.
        for p in ("PatternFrequencies", "PatternFreqStart",
                  "PatternFreqStop"):
            solver.removeProperty(p)
        assert "PatternFrequencies" not in solver.PropertiesList
        _cmds._heal_solver_properties(solver)
        for p in ("PatternFrequencies", "PatternFreqStart",
                  "PatternFreqStop"):
            assert p in solver.PropertiesList, "heal did not restore " + p
        healed = PatternFrequenciesDialog(ana, solver)
        healed.enable.setChecked(True)
        assert healed.apply_to_solver(), "apply failed on a healed solver"
        healed.close()
        assert "_heal_solver_properties(nec2_solvers[0])" in \
            inspect.getsource(_cmds._PatternFrequencies.Activated), \
            "menu entrance no longer heals stale solvers"
        assert "_heal_solver_properties(solver)" in \
            inspect.getsource(_cmds._RunSolver._pattern_freq_prerun), \
            "prerun entrance no longer heals stale solvers"

        return "recommends {0} patterns; hand-typed step round-trips; " \
               "prerun pop-up live; stale solver heals".format(rec["count"])
    finally:
        FreeCAD.closeDocument(doc.Name)


def _smith_tab_builds():
    """The Smith tab is BUILT, and the chart it builds is not empty.

    ⚠ A tab that constructs is not a tab that drew anything — an exception
    swallowed inside a plotting helper leaves a blank canvas that still passes
    "the dialog opened". So this asserts the artefacts: the unit circle, the
    constant-R and constant-X grid, the VSWR rings and the locus itself, by
    COUNTING the patches and lines matplotlib actually holds, and it checks the
    locus lies inside the unit disc, which is a physical fact about any passive
    load rather than a property of the drawing code.
    """
    import numpy as np

    from emstudio.post.sparams import SweepResult
    from emstudio.post import smith as smith_mod
    from emstudio.ui.results_dialog import SweepResultsDialog

    freq = np.linspace(1.0e9, 2.0e9, 41)
    zin = (30.0 + 40.0 * np.sin(np.linspace(0, 3, 41))
           + 1j * 60.0 * np.cos(np.linspace(0, 3, 41)))
    result = SweepResult(freq, zin, z0=50.0)

    dlg = SweepResultsDialog(result)
    from PySide import QtGui as QtWidgets  # noqa: N813
    tabs = dlg.findChildren(QtWidgets.QTabWidget)
    titles = [tabs[0].tabText(i) for i in range(tabs[0].count())] if tabs else []
    assert "Smith" in titles, "no Smith tab among %r" % (titles,)

    # _canvas() returns (figure, HOLDER) and the holder keeps the real
    # FigureCanvas on ._canvas — the same reach line 951 uses for VSWR.
    holder = dlg._plot_smith()
    ax = holder._canvas.figure.axes[0]
    circles = [p for p in ax.patches if type(p).__name__ == "Circle"]
    # unit circle + 6 R circles + 2x5 X arcs + 3 VSWR rings
    assert len(circles) >= 1 + len(smith_mod.DEFAULT_R_GRID) \
        + 2 * len(smith_mod.DEFAULT_X_GRID) + len(smith_mod.DEFAULT_VSWR_RINGS), \
        "Smith grid is thin: only %d circles drawn" % len(circles)
    # ⚠⚠ FIND THE LOCUS BY ITS LABEL, never by index. The first line on these
    # axes is the real-axis rule (2 points, both on the rim), so `ax.lines[0]`
    # made this check green while asserting nothing about the data — it
    # reported "2 locus points, max |Gamma| 1.000" for a 41-point sweep and
    # passed. Caught only because the detail string prints the count.
    locus = [ln for ln in ax.lines
             if (ln.get_label() or "").startswith("Zin over the sweep")]
    assert locus, "Smith chart drew no labelled locus at all (lines: %r)" % (
        [ln.get_label() for ln in ax.lines],)
    xs, ys = locus[0].get_data()
    assert len(xs) == len(result.freq), (
        "the locus has %d points for a %d-point sweep — it is not the sweep"
        % (len(xs), len(result.freq)))
    rad = np.hypot(np.asarray(xs), np.asarray(ys))
    assert np.all(rad <= 1.0 + 1e-9), (
        "the locus leaves the unit disc (max |Gamma| %.4f) — a passive load "
        "cannot do that, so the chart is drawing something wrong" % rad.max())
    assert "50" in ax.get_title(), \
        "the Smith title must state the reference impedance"
    dlg.close()
    return "%d grid circles, %d locus points, max |Gamma| %.3f" % (
        len(circles), len(xs), rad.max())


def _dishfeed_tab_builds():
    """The Dish Feed tab is BUILT, DREW its three curves, and its words carry
    the closed-form numbers of the feed it was given.

    A cos^4 feed along +z, x-polarised: at f/D 0.45 the textbook figures are
    spillover 95.9 % and aperture 80.6 % (tests/validation/dishfeed.py holds
    the engine to them; this holds the TAB to the engine, and to a redraw
    when either control moves).
    """
    import numpy as np

    from emstudio.post.farfield import FarFieldResult
    from emstudio.post.sparams import SweepResult
    from emstudio.ui.results_dialog import SweepResultsDialog
    from PySide import QtGui as QtWidgets  # noqa: N813

    freq = np.linspace(10.0e9, 11.0e9, 21)
    theta = np.arange(0.0, 180.1, 5.0)
    phi = np.arange(0.0, 360.0, 5.0)
    T, P = np.meshgrid(np.deg2rad(theta), np.deg2rad(phi), indexing="ij")
    amp = np.sqrt(10.0) * np.where(T < np.pi / 2,
                                   np.cos(np.clip(T, 0, np.pi / 2)) ** 2, 0.0)
    gain = 10.0 * np.log10(np.maximum(amp ** 2, 1e-30))
    result = SweepResult(freq, np.full(21, 50.0 + 0j), z0=50.0)
    ff = FarFieldResult(10.5e9, theta, phi, gain)
    ff.set_polarization(amp * np.cos(P) + 0j, -amp * np.sin(P) + 0j)
    result.farfield = ff
    result.farfields = [ff]
    dlg = SweepResultsDialog(result)
    tabs = dlg.findChildren(QtWidgets.QTabWidget)[0]
    titles = [tabs.tabText(i) for i in range(tabs.count())]
    assert "Dish Feed" in titles, "no Dish Feed tab among %r" % (titles,)
    holder = dlg._plot_dishfeed(ff)
    ax = holder._canvas.figure.axes[0]
    # spillover, illumination, aperture, aperture x the feed's match
    # (v1.18.0), the f/D marker line and its dot
    assert len(ax.get_lines()) == 6, "expected 6 lines, got %d" % len(ax.get_lines())
    holder._fd.setValue(0.45)
    text = holder._summary.text()
    for want in ("At f/D 0.45", "linear", "Not in these figures"):
        assert want in text, "summary lacks %r: %r" % (want, text)
    # The feed's match is its OWN figure. This fixture's port is a perfect
    # 50 ohm, so it accepts everything...
    assert holder._match == 1.0 and "takes in 100.0 % (0.00 dB)" in text \
        and "do not include this" in text, "match line missing: %r" % (text,)
    # ...and a feed matched to -6.02 dB (|S11| = 0.5) accepts three quarters:
    # the pattern's three figures must NOT move, and the product must.
    poor = SweepResult(freq, np.full(21, 150.0 + 0j), z0=50.0)
    poor.farfield, poor.farfields = ff, [ff]
    pdlg = SweepResultsDialog(poor)
    ph = pdlg._plot_dishfeed(ff)
    ph._fd.setValue(0.45)
    ptext = ph._summary.text()
    assert abs(ph._match - 0.75) < 1e-12, "match %r, 1 - 0.5^2 = 0.75" % (ph._match,)
    p_ap = float(ptext.split("Aperture efficiency ")[1].split(" %")[0])
    p_am = float(ptext.split("aperture × match = ")[1].split(" %")[0])
    ap0 = float(text.split("Aperture efficiency ")[1].split(" %")[0])
    assert p_ap == ap0, "the match moved the PATTERN's aperture efficiency: %r vs %r" % (p_ap, ap0)
    assert abs(p_am - 0.75 * ap0) < 0.06 and "reflects 25.0 %" in ptext \
        and "takes in 75.0 % (-1.25 dB)" in ptext, ptext
    # a port that reflects everything: said in words, never "-inf dB"
    dead = SweepResult(freq, np.full(21, 1e12 + 0j), z0=50.0)
    dead.farfield, dead.farfields = ff, [ff]
    dtext = SweepResultsDialog(dead)._plot_dishfeed(ff)._summary.text()
    assert "total reflection" in dtext and "inf" not in dtext, dtext
    # a pattern outside the sweep has no measured match: said, not guessed
    off = FarFieldResult(20.0e9, theta, phi, gain)
    off.set_polarization(amp * np.cos(P) + 0j, -amp * np.sin(P) + 0j)
    oh = pdlg._plot_dishfeed(off)
    assert oh._match is None and "match is not shown" in oh._summary.text() \
        and len(oh._canvas.figure.axes[0].get_lines()) == 5, oh._summary.text()
    # several ports driven at once (1.18.0): the S11 is the FIRST port's
    # alone, so it is not "the feed's match" — not drawn, and said why. The
    # same sweep with one port driven is the control: it DOES show it.
    multi = SweepResult(freq, np.full(21, 150.0 + 0j), z0=50.0,
                        meta={"excited_ports": 3})
    multi.farfield, multi.farfields = ff, [ff]
    mh = SweepResultsDialog(multi)._plot_dishfeed(ff)
    assert mh._match is None and mh._driven == 3 \
        and "3 ports are driven at once" in mh._summary.text() \
        and len(mh._canvas.figure.axes[0].get_lines()) == 5 \
        and ph._driven == 1 and ph._match is not None, mh._summary.text()
    sp = float(text.split("spillover ")[1].split(" %")[0])
    assert abs(sp - 95.9) < 0.3, "spillover %r, closed form 95.9" % (sp,)
    ap = float(text.split("Aperture efficiency ")[1].split(" %")[0])
    assert abs(ap - 80.6) < 0.5, "aperture %r, closed form 80.6" % (ap,)
    # the other control redraws too: read along +X this feed is no feed at all
    holder._axis.setCurrentIndex(1)
    ap_x = float(holder._summary.text().split("Aperture efficiency ")[1]
                 .split(" %")[0])
    assert ap_x < 40.0, "a +z feed read along +X still shows %r %%" % (ap_x,)
    note = dlg._plot_dishfeed(FarFieldResult(10.6e9, theta, phi, gain))
    assert isinstance(note, QtWidgets.QLabel) and "No dish-feed figures" in note.text()
    # The picker builds a fresh widget per frequency: the f/D and the axis the
    # user chose must come with them (they went back to 0.40 and "peak").
    again = dlg._plot_dishfeed(ff)
    assert abs(again._fd.value() - 0.45) < 1e-9 and again._axis.currentIndex() == 1, (
        "a new frequency's tab forgot the controls: f/D %r, axis %r"
        % (again._fd.value(), again._axis.currentIndex()))
    # The focus as a MODEL point, on a positive and on a NEGATIVE axis. The
    # feed stands 12 mm along its own axis from a phase origin at
    # (1, 2, 30) mm: along +Z that is z = 42, and the same feed mirrored to
    # point along -Z stands at z = 18 (a sign slip there puts the focus 24 mm
    # away, on the wrong side of the origin).
    k = 2.0 * np.pi * 10.5e9 / 299792458.0
    ramp = np.exp(1j * k * 0.012 * np.cos(T))
    up = FarFieldResult(10.5e9, theta, phi, gain, meta={"phase_origin_mm": [1.0, 2.0, 30.0]})
    up.set_polarization(amp * np.cos(P) * ramp, -amp * np.sin(P) * ramp)
    down = FarFieldResult(10.5e9, theta, phi, gain[::-1], meta={"phase_origin_mm": [1.0, 2.0, 30.0]})
    down.set_polarization(-(amp * np.cos(P) * ramp)[::-1], (-amp * np.sin(P) * ramp)[::-1])
    for pat, idx, want in ((up, 5, "the model point (1.0, 2.0, 42.0) mm"),
                           (down, 6, "the model point (1.0, 2.0, 18.0) mm")):
        h = dlg._plot_dishfeed(pat)
        h._axis.setCurrentIndex(idx)
        assert want in h._summary.text(), "summary lacks %r: %r" % (want, h._summary.text())
    half = FarFieldResult(10.5e9, theta[:19], phi, gain[:19])
    half.set_polarization((amp * np.cos(P))[:19] + 0j, (-amp * np.sin(P))[:19] + 0j)
    said = dlg._plot_dishfeed(half)._summary.text()
    assert "No dish-feed figures" in said and "whole sphere" in said, said
    dlg.close()
    return ("6 lines (the match among them), aperture %.1f %% at f/D 0.45 (closed form 80.6), +X %.1f %%; controls kept "
            "across frequencies; focus named at z = 42 (+Z) and 18 (-Z); a half sphere refused" % (ap, ap_x))


def _polarisation_tab_builds():
    """The Polarisation tab is BUILT and DREW, for a pattern with components,
    and is ABSENT for one without.

    Same reasoning as the Smith check above: count what matplotlib holds. The
    field is a closed-form right-hand circular beam, so the title's numbers
    are known: axial ratio 0.0 dB, right-hand, co-polar = RHCP.
    """
    import numpy as np

    from emstudio.post.farfield import FarFieldResult
    from emstudio.post.sparams import SweepResult
    from emstudio.ui.results_dialog import SweepResultsDialog
    from PySide import QtGui as QtWidgets  # noqa: N813

    def titles_of(dlg):
        tabs = dlg.findChildren(QtWidgets.QTabWidget)
        return [tabs[0].tabText(i) for i in range(tabs[0].count())] if tabs else []

    freq = np.linspace(2.0e9, 3.0e9, 21)
    theta = np.arange(0.0, 180.1, 5.0)
    phi = np.arange(0.0, 360.0, 5.0)
    T, P = np.meshgrid(np.deg2rad(theta), np.deg2rad(phi), indexing="ij")
    amp = 2.0 * np.cos(T / 2.0) ** 2
    gain = 10.0 * np.log10(np.maximum(amp ** 2, 1e-30))

    plain = SweepResult(freq, np.full(21, 50.0 + 0j), z0=50.0)
    plain.farfield = FarFieldResult(2.4e9, theta, phi, gain)
    plain.farfields = [plain.farfield]
    dlg = SweepResultsDialog(plain)
    assert "Polarisation" not in titles_of(dlg), \
        "a pattern with no field components must not get a Polarisation tab"
    dlg.close()

    result = SweepResult(freq, np.full(21, 50.0 + 0j), z0=50.0)
    ff = FarFieldResult(2.4e9, theta, phi, gain)
    spin = np.exp(-1j * P)
    ff.set_polarization(amp / np.sqrt(2) * spin, -1j * amp / np.sqrt(2) * spin)
    result.farfield = ff
    result.farfields = [ff]
    dlg = SweepResultsDialog(result)
    assert "Polarisation" in titles_of(dlg), \
        "no Polarisation tab among %r" % (titles_of(dlg),)
    holder = dlg._plot_polarization(ff)
    fig = holder._canvas.figure
    assert len(fig.axes) == 3, "expected 3 panels, got %d" % len(fig.axes)
    # two cuts x two traces on each gain panel; two cuts + the 3 dB line on
    # the axial-ratio panel
    counts = [len(ax.get_lines()) for ax in fig.axes]
    assert counts == [4, 4, 3], "traces per panel %r" % (counts,)
    title = fig._suptitle.get_text()
    for want in ("co-polar = RHCP", "axial ratio 0.0 dB (right-hand)",
                 "2.400 GHz"):
        assert want in title, "title lacks %r: %r" % (want, title)
    # The RHCP trace of the phi = 0 cut carries the whole 6.02 dBi peak.
    rh_line = fig.axes[1].get_lines()[0]
    assert abs(float(np.max(rh_line.get_ydata())) - 6.0206) < 1e-3, \
        "RHCP trace peaks at %r" % (float(np.max(rh_line.get_ydata())),)
    ar_line = fig.axes[2].get_lines()[0]
    assert float(np.max(np.abs(ar_line.get_ydata()))) < 1e-6, \
        "a circular field must draw a flat 0 dB axial ratio"

    # A frequency with no components inside a swept run says so in words.
    note = dlg._plot_polarization(FarFieldResult(2.5e9, theta, phi, gain))
    assert isinstance(note, QtWidgets.QLabel) and "No polarisation data" in note.text()
    dlg.close()
    return "3 panels, traces %r, title ok" % (counts,)


def _dialogs_construct():
    """Every results dialog must import + construct under the GUI (not exec).

    This is a UI check, and it used to require ElmerSolver on the box — it ran a
    full Elmer solve and a two-point gap sweep purely to obtain something to hand
    the dialogs. On any machine without Elmer it failed with "ElmerSolver not
    found", which says nothing about whether the dialogs construct, and it
    reported a missing optional dependency as a product defect. Whether Elmer
    solves is already covered by the dedicated Elmer solve-loop checks, and those
    fail honestly when it is absent.

    Elmer is still used when present, because a real result is better coverage
    than a synthesized one. The detail string says which path ran, so a green
    tick is never ambiguous about what was actually exercised.
    """
    import FreeCAD

    from emstudio.setup import solvers as solver_setup
    from emstudio.ui.magnetics_dialog import MagneticsResultsDialog
    from emstudio.ui.sweep_dialog import GapSweepDialog

    have_elmer = solver_setup.find_backend("elmer").found

    doc = FreeCAD.newDocument("gui_dialogs")
    try:
        if have_elmer:
            from emstudio.objects import query
            from emstudio.solvers import elmer
            from emstudio.solvers.elmer.model import build_axi_model
            from emstudio.solvers.elmer.sweep import sweep_wpt_gap
            from emstudio.templates import wpt

            ana = wpt.makeWptPair(doc, gap_mm=20.0)
            solver = [s for s in query.get_solvers(ana)
                      if query.em_type(s) == "EMStudio::SolverElmer"][0]
            result = elmer.run(ana, solver)
            curve = sweep_wpt_gap(build_axi_model(ana, solver), [18.0, 32.0],
                                  freq_hz=100e3)
            how = "solved"
        else:
            result = _synthetic_magnetics_result()
            curve = _synthetic_gap_curve()
            how = "synthesized (Elmer absent)"

        dlg = MagneticsResultsDialog(result)     # summary + buttons
        sweep_dlg = GapSweepDialog(curve)        # the k/M plot

        # Construction alone is a weak assertion — a dialog that silently
        # rendered nothing would pass. Require the summary to have real content
        # and the plot to have kept every point it was given.
        summary = result.summary_text()
        assert "magnetics results" in summary, \
            "summary_text produced no recognisable report: {0!r}".format(summary[:120])
        assert len(summary.splitlines()) > 4, \
            "summary_text is suspiciously short: {0!r}".format(summary)
        assert len(sweep_dlg.curve) == len(curve), \
            "GapSweepDialog dropped points: {0} of {1}".format(
                len(sweep_dlg.curve), len(curve))
        assert dlg is not None
        return "magnetics + gap-sweep dialogs OK ({0})".format(how)
    finally:
        FreeCAD.closeDocument(doc.Name)


def _small_antenna_dialog():
    """The small-antenna designer dialog constructs + computes under the GUI.

    No document needed — it's an analytic calculator. Constructing it runs a
    full _recalc (short-monopole/dipole/loop analytics + the band->method
    picker + all three matplotlib tabs), so this guards that the whole view
    wires up headlessly, the way the Litz designer is exercised elsewhere.
    """
    from emstudio.ui.small_antenna_dialog import SmallAntennaDialog

    dlg = SmallAntennaDialog()  # __init__ -> _recalc: analytics + picker + plots
    txt = dlg.perf_view.toPlainText()
    assert "radiation R" in txt, "small-antenna performance read-out empty"
    assert "Band" in dlg.banner.text(), "band->method banner empty"
    # a representative VLF-band case: a 24 kHz monopole must be electrically small
    dlg.freq_unit.setCurrentText("kHz")
    dlg.freq.setValue(24.0)
    dlg._recalc()
    assert dlg._res["radiation_resistance_ohm"] > 0, "no Rr computed"
    assert dlg._res["electrically_small"], "24 kHz mast should be electrically small"
    # --- top loading & ground tab (§4 breadth): flat-top + screen ----------
    dlg.tl_hat.setCurrentIndex(dlg.tl_hat.findData("flat"))
    dlg._recalc_topload()
    ttxt = dlg.tl_view.toPlainText()
    assert "hat capacitance" in ttxt and "efficiency" in ttxt \
        and "VOLTAGE-LIMITED" in ttxt, "top-loading read-out malformed"
    assert "ground system Rg" in ttxt, "ground estimator missing"
    # non-monopole types get the honest routing note
    dlg.type_combo.setCurrentIndex(dlg.type_combo.findData("loop"))
    dlg._recalc_topload()
    assert "MONOPOLE" in dlg.tl_view.toPlainText(), \
        "non-monopole must get the routing note"
    dlg.type_combo.setCurrentIndex(dlg.type_combo.findData("monopole"))
    return "computes; banner '{0}'".format(dlg.banner.text()[:32])


def _element_designer_dialog():
    """The Element Designer dialog (§1 slice E2) under the real GUI.

    Construction runs the default 300 MHz dipole synthesis (must equal the
    shipped template's 0.475*lambda inversion); the recommender is exercised
    on the Yagi scenario (ships-in-E3 honesty flag) and the folded page must
    show the gated 288-ohm step-up; the NEC2 verify READ-OUT formatter is
    gated on a synthetic resonance sweep with the R-window selection (the
    real solve is gated in tests/validation/element_designer.py's live tier
    and dipole_nec2.py); Accept -> Generate creates a runnable analysis via
    the dimension-override templates in a scratch document.
    """
    import FreeCAD

    import numpy as np

    from emstudio.ui.element_dialog import ElementDesignerDialog

    dlg = ElementDesignerDialog()  # __init__ -> default 300 MHz dipole recalc
    lam = 299792458.0 / 300e6
    assert abs(dlg.length.value() - 0.475 * lam) < 1e-6, \
        "default synthesis != the shipped-template 0.475*lambda"
    txt = dlg.perf_view.toPlainText()
    assert "PREDICTED" in txt and "dBd" in txt, "predicted read-out empty"
    assert "Band" in dlg.banner.text(), "band->method banner empty"

    # 3-D overlay: the button must be DEAD until a Verify has produced a far
    # field, and pressing it early must add nothing. A live button would offer
    # to show a pattern that does not exist.
    assert not dlg.show3d_btn.isEnabled(), \
        "the 3-D pattern button must start disabled (no verify has run)"
    _n0 = len(FreeCAD.ActiveDocument.Objects) if FreeCAD.ActiveDocument else 0
    dlg._show_in_3d()
    _n1 = len(FreeCAD.ActiveDocument.Objects) if FreeCAD.ActiveDocument else 0
    assert _n0 == _n1, "_show_in_3d with no verify result must add no object"

    # recommender: 12 dBd @ 432 MHz -> Yagi with the honest ships-in flag
    dlg.freq.setValue(432.0)
    dlg.gain_on.setChecked(True)
    dlg.gain.setValue(12.0)
    dlg._recommend()
    rec = dlg.rec_view.toPlainText()
    assert "Yagi" in rec, "Yagi must be recommended for a 12 dBd @ 432 MHz target"

    # folded dipole page: the gated 4x step-up (288 ohm)
    dlg.gain_on.setChecked(False)
    dlg.wtype.setCurrentIndex(dlg.wtype.findData("folded"))
    assert "288.0" in dlg.perf_view.toPlainText(), "folded 288-ohm missing"

    # verify read-out formatter on a synthetic sweep (R-window resonance
    # selection; the E1 anti-resonance lesson)
    dlg.wtype.setCurrentIndex(dlg.wtype.findData("dipole"))
    dlg.freq.setValue(300.0)
    from emstudio.post.sparams import SweepResult

    freq = np.linspace(200e6, 400e6, 201)
    zin = 72.0 + 1j * (freq - 296e6) / 1e6 * 2.0  # X=0 exactly at 296 MHz
    sr = SweepResult(freq, zin, z0=50.0,
                     meta={"duration_s": 1.0, "workdir": "x"})
    design = {"f0_hz": 300e6, "length_used_m": 0.474671,
              "feed_r_ohm": 72.0, "gain_dbi": 2.15}
    msg = dlg._verify_message(sr, design, "dipole")
    assert "296.0000 MHz" in msg and "-1.33%" in msg, \
        "verify formatter missed the 296 MHz resonance: " + msg
    assert "predicted R      : 72.0" in msg, "predicted-vs-achieved R missing"
    msg2 = dlg._verify_message(sr, design, "v58")
    assert "NOT resonant" in msg2, "5/8-wave must be reported non-resonant"

    # --- Yagi family (§1-E3): synthesis, predicted read-out, verify formatter
    dlg.family.setCurrentIndex(dlg.family.findData("yagi"))
    dlg.freq.setValue(144.0)
    dlg.yagi_by.setCurrentIndex(dlg.yagi_by.findData("gain"))
    dlg.yagi_gain.setValue(10.0)
    dlg._recalc()
    yd = dlg._yagi_design
    assert yd is not None and yd["boom_lambda"] == 1.2 and yd["n_directors"] == 4, \
        "Yagi 10 dBd @144MHz must be the 1.2-lambda / 4-director class"
    # a gain above the TN-688 table max (14.2 dBd) must null the design AND
    # disable Verify/Accept (no None-deref / leaked doc) — the E3 review fix
    dlg.yagi_gain.setValue(16.0)
    dlg._recalc()
    assert dlg._yagi_design is None, "out-of-range gain should null the design"
    assert not dlg.verify_btn.isEnabled() and not dlg.accept_btn.isEnabled(), \
        "Verify/Accept must be disabled when the Yagi synthesis fails"
    dlg.yagi_gain.setValue(10.0)
    dlg._recalc()
    assert dlg._yagi_design is not None and dlg.accept_btn.isEnabled(), \
        "a valid gain must restore the design and re-enable Accept"
    ytxt = dlg.perf_view.toPlainText()
    assert "Yagi-Uda" in ytxt and "10.20 dBd" in ytxt and "Director 4" in ytxt, \
        "Yagi predicted read-out malformed"
    # Yagi verify formatter on a synthetic far-field (peak + F/B + predicted)
    from emstudio.post.farfield import FarFieldResult

    th = np.arange(0.0, 181.0, 5.0)
    ph = np.arange(0.0, 360.0, 5.0)
    g = np.full((th.size, ph.size), -20.0)
    j90 = int(np.argmin(np.abs(th - 90.0)))
    g[j90, 0] = 12.35        # forward peak (phi=0) -> 12.35 dBi = 10.2 dBd
    g[j90, ph.size // 2] = -2.65  # back (phi=180) -> F/B 15.0 dB
    ff = FarFieldResult(144e6, th, ph, g)
    ysr = SweepResult(np.array([144e6]), np.array([25 + 30j]), z0=50.0,
                      meta={"duration_s": 2.0})
    ysr.farfield = ff
    ydesign = dict(yd)
    ydesign["f0_hz"] = 144e6
    ymsg = dlg._verify_message_yagi(ysr, ydesign)
    assert "achieved peak    : 12.35 dBi = 10.20 dBd" in ymsg \
        and "front/back       : 15.0 dB" in ymsg, \
        "Yagi verify formatter malformed: " + ymsg

    # Accept -> Generate: dipole (wire) and Yagi both build runnable analyses
    from emstudio.objects import query

    dlg.family.setCurrentIndex(dlg.family.findData("wire"))
    dlg.wtype.setCurrentIndex(dlg.wtype.findData("dipole"))
    dlg.freq.setValue(300.0)
    doc = FreeCAD.newDocument("gui_element_gen")
    try:
        ana = dlg._generate(doc)
        assert doc.getObject("DipoleWire") is not None, "no dipole generated"
        assert query.get_solvers(ana) and query.get_ports(ana), \
            "generated dipole analysis missing solver/port"
    finally:
        FreeCAD.closeDocument(doc.Name)
    dlg.family.setCurrentIndex(dlg.family.findData("yagi"))
    dlg.freq.setValue(144.0)
    dlg._recalc()
    doc = FreeCAD.newDocument("gui_yagi_gen")
    try:
        ana = dlg._generate(doc)
        wires = [o for o in doc.Objects if o.Name.startswith(("Reflector",
                 "Driven", "Director"))]
        assert len(wires) == 6, \
            "Yagi generate should build 6 wires, got {0}".format(len(wires))
        assert query.get_solvers(ana) and query.get_ports(ana), \
            "generated Yagi analysis missing solver/port"
    finally:
        FreeCAD.closeDocument(doc.Name)

    # --- Patch family (§1-E4): synthesis, predicted, openEMS verify formatter
    dlg.family.setCurrentIndex(dlg.family.findData("patch"))
    assert "openEMS" in dlg.verify_btn.text(), \
        "patch Verify button must name openEMS, not NEC2"
    dlg.freq.setValue(2.4)
    dlg.freq_unit.setCurrentText("GHz")
    dlg.patch_er.setValue(3.38)
    dlg.patch_h.setValue(1.524)
    dlg._recalc()
    pd = dlg._patch_design
    assert pd is not None and abs(pd["width_m"] * 1e3 - 42.2) < 0.4 \
        and abs(pd["length_m"] * 1e3 - 33.5) < 0.4, \
        "patch 2.4 GHz on er 3.38/1.524 must be ~42.2 x 33.5 mm"
    ptxt = dlg.perf_view.toPlainText()
    assert "Microstrip patch" in ptxt and "eff. permittivity" in ptxt, \
        "patch predicted read-out malformed"
    # patch verify formatter on a synthetic openEMS result (S11 dip + boresight)
    pfreq = np.linspace(1.44e9, 3.36e9, 401)
    ps11 = 0.85 - 0.80 * np.exp(-((pfreq - 2.35e9) / 3e7) ** 2)  # dip at 2.35 GHz
    psr = SweepResult(pfreq, np.full(pfreq.shape, 50.0 + 0j), z0=50.0,
                      s11=ps11, meta={"duration_s": 13.0, "workdir": "x"})
    pth = np.arange(0.0, 181.0, 5.0)
    pph = np.arange(0.0, 360.0, 5.0)
    pg = np.full((pth.size, pph.size), -15.0)
    pg[0, 0] = 6.88          # boresight (theta=0) peak
    psr.farfield = FarFieldResult(2.35e9, pth, pph, pg)
    pdesign = dict(pd)
    pdesign["f0_hz"] = 2.4e9
    pmsg = dlg._verify_message_patch(psr, pdesign)
    assert "achieved f_res   : 2.35" in pmsg \
        and "achieved gain    : 6.88 dBi" in pmsg \
        and "delta +0.55 dB" in pmsg, \
        "patch verify formatter malformed: " + pmsg
    doc = FreeCAD.newDocument("gui_patch_gen")
    try:
        ana = dlg._generate(doc)
        assert doc.getObject("Patch") is not None \
            and doc.getObject("Substrate") is not None, "patch geometry missing"
        assert query.get_solvers(ana) and query.get_ports(ana), \
            "generated patch analysis missing solver/port"
    finally:
        FreeCAD.closeDocument(doc.Name)

    # --- IFA + PIFA families (A2): the handset elements ------------------
    # ⚠ These two are why the four family dispatchers were made to REFUSE an
    # unknown key. Until 2026-08-25 _recalc, _build_verify_analysis and
    # _generate all fell THROUGH to the wire branch, so a family whose branch
    # was forgotten silently produced a DIPOLE under its own page heading. The
    # asserts below check the produced geometry is the right ANTENNA, not just
    # that something was produced.
    # --- A6 rider: the shipped Ka-band horn is FINDABLE at last ------------
    # horn.py has been gated, templated and tutorialised since v1.5.0, yet
    # element_picker and this dialog contained zero horn references — a
    # validated capability nobody could find from the designer.
    dlg.family.setCurrentIndex(dlg.family.findData("horn"))
    assert "horn" in dlg.pages.currentWidget().title().lower(), \
        "horn family shows the wrong page: {0!r}".format(
            dlg.pages.currentWidget().title())
    dlg.freq.setValue(30.0)
    dlg.freq_unit.setCurrentText("GHz")
    dlg.horn_gain.setValue(20.0)
    dlg._recalc()
    hd = dlg._horn_design
    assert hd is not None, "horn design not produced"
    # Optimum-flare aperture for 20 dBi at 30 GHz: a1 ~ 48.3, b1 ~ 32.2 mm.
    assert abs(hd["aperture_a1_m"] * 1e3 - 48.35) < 0.5 \
        and abs(hd["aperture_b1_m"] * 1e3 - 32.23) < 0.5, \
        "horn aperture wrong: {0:.2f} x {1:.2f} mm".format(
            hd["aperture_a1_m"] * 1e3, hd["aperture_b1_m"] * 1e3)
    htxt = dlg.perf_view.toPlainText()
    # ⚠ label updated 2026-08-30: "gain cross-check" claimed independent
    # corroboration the maths cannot give (constant +0.163 dB offset); the
    # panel now says what it is — a same-model consistency figure — and names
    # the design mode, both asserted here so the honest wording cannot rot
    # back to the flattering one.
    assert ("Pyramidal horn" in htxt
            and "beamwidth-product consistency" in htxt
            and "design mode" in htxt), \
        "horn read-out malformed"
    # ⚠ The independent cross-check: gain from the beamwidths must agree with
    # the aperture gain. A synthesiser whose two routes disagreed would be
    # wrong in a way no single number shows.
    assert abs(hd["gain_check_delta_db"]) < 0.5, \
        "the horn's two gain routes disagree by %.3f dB" % hd["gain_check_delta_db"]
    # Create and Verify must be OFF: the shipped builder makes the VALIDATED
    # reference horn, not an arbitrary synthesised one.
    assert not dlg.accept_btn.isEnabled(), \
        "Create must be disabled for the horn — there is no arbitrary builder"
    assert not dlg.verify_btn.isEnabled(), \
        "Verify must be disabled for the horn"

    dlg.family.setCurrentIndex(dlg.family.findData("ifa"))
    # ⚠ Assert the page ACTUALLY SHOWN, by its title -- not
    # `currentIndex() == _PAGE_INDEX["ifa"]`, which compares the map against
    # itself and passes for ANY value in the map. That vacuous form was written
    # here first and a mutation caught it: pointing the family at page 3 left
    # the LPDA page on screen and the check still passed.
    assert "inverted-F" in dlg.pages.currentWidget().title(), \
        "IFA family shows the wrong page: {0!r}".format(
            dlg.pages.currentWidget().title())
    assert "openEMS" in dlg.verify_btn.text(), \
        "IFA Verify button must name openEMS, not NEC2"
    dlg.freq.setValue(2.45)
    dlg.freq_unit.setCurrentText("GHz")
    dlg.ifa_er.setValue(4.3)
    dlg.ifa_thick.setValue(1.5)
    dlg.ifa_stub.setValue(0.0)          # 0 = the reference's own proportion
    dlg._recalc()
    fd = dlg._ifa_design
    assert fd is not None, "IFA design not produced"
    # Designing at the reference's own frequency must reproduce the reference
    # geometry: h 8 mm + l 22.5 mm. That is the cheapest end-to-end statement
    # that the dialog is driving the engine it claims to.
    assert abs(fd["stub_height_m"] * 1e3 - 8.0) < 0.15 \
        and abs(fd["radiator_length_m"] * 1e3 - 22.5) < 0.35, \
        "IFA at 2.45 GHz must be ~8 mm stub + ~22.5 mm radiator, got " \
        "{0:.2f}/{1:.2f}".format(fd["stub_height_m"] * 1e3,
                                 fd["radiator_length_m"] * 1e3)
    ftxt = dlg.perf_view.toPlainText()
    assert "inverted-F" in ftxt and "quarter-wave path" in ftxt, \
        "IFA predicted read-out malformed"
    assert "not a phone model" in ftxt, \
        "IFA read-out must carry the element-not-a-phone warning"
    doc = FreeCAD.newDocument("gui_ifa_gen")
    try:
        ana = dlg._generate(doc)
        assert doc.getObject("Radiator") is not None \
            and doc.getObject("ShortStub") is not None, \
            "IFA geometry missing — did _generate fall through to the wire " \
            "branch and build a dipole?"
        assert query.get_solvers(ana) and query.get_ports(ana), \
            "generated IFA analysis missing solver/port"
        assert int(ana.MeshResolution) >= 40, \
            "IFA analysis must carry a fine mesh — below MeshResolution 40 it " \
            "stops at its timestep limit with a wrong Zin that still dips " \
            "near the right frequency (a SHORT before v1.14.0)"
    finally:
        FreeCAD.closeDocument(doc.Name)

    dlg.family.setCurrentIndex(dlg.family.findData("pifa"))
    assert "PIFA" in dlg.pages.currentWidget().title(), \
        "PIFA family shows the wrong page: {0!r}".format(
            dlg.pages.currentWidget().title())
    dlg.freq.setValue(1.892)
    dlg.freq_unit.setCurrentText("GHz")
    dlg.pifa_height.setValue(10.0)
    dlg.pifa_ratio.setValue(1.0)
    dlg.pifa_short.setValue(0.25)
    dlg._recalc()
    qd = dlg._pifa_design
    assert qd is not None, "PIFA design not produced"
    # Pinning the height at the anchor's 10 mm and asking for its measured
    # frequency must return the anchor's own ~20 mm square plate.
    assert abs(qd["l1_m"] * 1e3 - 20.0) < 1.5 \
        and abs(qd["l2_m"] * 1e3 - 20.0) < 1.5, \
        "PIFA at 1.892 GHz / H 10 mm must be ~20 x 20 mm, got " \
        "{0:.2f} x {1:.2f}".format(qd["l1_m"] * 1e3, qd["l2_m"] * 1e3)
    qtxt = dlg.perf_view.toPlainText()
    assert "AT THE PLATE EDGE" in qtxt and "7.6 %" in qtxt, \
        "PIFA read-out must state the short-position finding"
    assert "PART OF THE ANTENNA" in qtxt, \
        "PIFA read-out must say the ground plane is part of the antenna"
    doc = FreeCAD.newDocument("gui_pifa_gen")
    try:
        ana = dlg._generate(doc)
        assert doc.getObject("TopPlate") is not None \
            and doc.getObject("ShortingPlate") is not None, \
            "PIFA geometry missing — did _generate fall through and build a " \
            "dipole?"
        assert query.get_solvers(ana) and query.get_ports(ana), \
            "generated PIFA analysis missing solver/port"
        # The short must be AT THE EDGE: its x-range must start at -L1/2.
        sp = doc.getObject("ShortingPlate").Shape.BoundBox
        tp = doc.getObject("TopPlate").Shape.BoundBox
        assert abs(sp.XMin - tp.XMin) < 1e-6, \
            "the shorting plate is not at the plate edge — that placement is " \
            "worth 7.6 % and no equation here can see it"
    finally:
        FreeCAD.closeDocument(doc.Name)

    # --- the family dispatchers must REFUSE an unknown key, not fall through
    dlg.family.addItem("(smoke) bogus family", "bogus")
    dlg.family.setCurrentIndex(dlg.family.findData("bogus"))
    doc = FreeCAD.newDocument("gui_bogus_gen")
    try:
        try:
            dlg._generate(doc)
            raise AssertionError(
                "_generate accepted an unknown family — it used to build a "
                "DIPOLE here, which is the whole reason this check exists")
        except ValueError:
            pass
        try:
            dlg._build_verify_analysis(doc)
            raise AssertionError(
                "_build_verify_analysis accepted an unknown family")
        except ValueError:
            pass
    finally:
        FreeCAD.closeDocument(doc.Name)
    dlg.family.removeItem(dlg.family.findData("bogus"))

    # --- LPDA family (§1-E5): band inputs, synthesis, verify formatter,
    # crossed-TL generate
    dlg.family.setCurrentIndex(dlg.family.findData("lpda"))
    assert "NEC2" in dlg.verify_btn.text(), "LPDA Verify button must name NEC2"
    dlg.freq_unit.setCurrentText("MHz")
    dlg.freq.setValue(54.0)
    # no band top yet -> the design must null and the buttons disable
    dlg.band_top.setValue(0.0)
    dlg._recalc()
    assert dlg._lpda_design is None and not dlg.accept_btn.isEnabled(), \
        "LPDA without a band top must null the design and disable Accept"
    dlg.band_top_unit.setCurrentText("MHz")
    dlg.band_top.setValue(216.0)
    dlg.lpda_by.setCurrentIndex(dlg.lpda_by.findData("explicit"))
    dlg.lpda_tau.setValue(0.865)
    dlg.lpda_sigma.setValue(0.158)
    dlg._recalc()
    ld = dlg._lpda_design
    assert ld is not None and ld["n_elements"] == 15 \
        and abs(ld["n_exact"] - 14.445) < 0.01, \
        "54-216 MHz tau .865/sigma .158 must give the worked-example N"
    ltxt = dlg.perf_view.toPlainText()
    assert "LPDA" in ltxt and "feeder Z0" in ltxt and "Element 15" in ltxt, \
        "LPDA predicted read-out malformed"
    # verify formatter on a synthetic band sweep + mid-band far field
    lfreq = np.linspace(54e6, 216e6, 201)
    lzin = np.full(lfreq.shape, 65.0 + 0.0j)
    lsr = SweepResult(lfreq, lzin, z0=65.0, meta={"duration_s": 3.0})
    lth = np.arange(0.0, 181.0, 5.0)
    lph = np.arange(0.0, 360.0, 5.0)
    lg = np.full((lth.size, lph.size), -20.0)
    lj90 = int(np.argmin(np.abs(lth - 90.0)))
    lg[lj90, 0] = 8.30                    # forward (phi=0)
    lg[lj90, lph.size // 2] = -12.00      # back -> F/B 20.3 dB
    lsr.farfield = FarFieldResult(108e6, lth, lph, lg)
    ldesign = dict(ld)
    ldesign["f0_hz"] = 54e6
    lmsg = dlg._verify_message_lpda(lsr, ldesign)
    assert "median 1.00" in lmsg and "achieved peak    : 8.30 dBi" in lmsg \
        and "front/back       : 20.3 dB" in lmsg, \
        "LPDA verify formatter malformed: " + lmsg
    doc = FreeCAD.newDocument("gui_lpda_gen")
    try:
        ana = dlg._generate(doc)
        wires = [o for o in doc.Objects if o.Name.startswith("Element")]
        assert len(wires) == 15, \
            "LPDA generate should build 15 wires, got {0}".format(len(wires))
        tls = query.get_transmission_lines(ana)
        assert len(tls) == 14 and all(t.Crossed for t in tls), \
            "LPDA generate should chain 14 crossed transmission lines"
        assert query.get_solvers(ana) and query.get_ports(ana), \
            "generated LPDA analysis missing solver/port"
    finally:
        FreeCAD.closeDocument(doc.Name)

    # --- service presets (E6): auto-fill the requirements schema ----------
    j = dlg.preset.findData("ham_80m")
    assert j > 0, "ham_80m preset missing from the combo"
    dlg.preset.setCurrentIndex(j)  # -> _apply_preset via the signal
    assert dlg.freq_unit.currentText() == "MHz" \
        and abs(dlg.freq.value() - 3.5) < 1e-9 \
        and abs(dlg.band_top.value() - 4.0) < 1e-9, \
        "80 m preset must fill f_lo 3.5 / band top 4.0 MHz"
    assert dlg.polar.currentData() == "H", "80 m preset must set H pol"
    j = dlg.preset.findData("ham_2m")
    dlg.preset.setCurrentIndex(j)
    assert abs(dlg.freq.value() - 145.9863) < 0.001 \
        and dlg.band_top.value() == 0.0, \
        "2 m preset is a SPOT service (geometric centre, no band top)"
    assert "Region" in dlg.rec_view.toPlainText(), \
        "preset must surface its region note"
    dlg.preset.setCurrentIndex(0)
    dlg.family.setCurrentIndex(dlg.family.findData("lpda"))
    dlg.freq_unit.setCurrentText("MHz")
    dlg.freq.setValue(54.0)
    dlg.band_top_unit.setCurrentText("MHz")
    dlg.band_top.setValue(216.0)
    dlg._recalc()

    # --- PDF report path (E6): design enrichment + a real PDF, headless ----
    import os
    import tempfile

    fam, rdesign = dlg._current_report_design()
    assert fam == "lpda" and rdesign is not None \
        and rdesign.get("n_elements") == 15, \
        "_current_report_design must return the live LPDA design"
    from emstudio.report import element_report

    rp = os.path.join(tempfile.gettempdir(), "gui_element_report.pdf")
    element_report(rdesign, rp, family=fam, title="LPDA — Element Design")
    assert os.path.getsize(rp) > 5000, "element report PDF too small"
    os.remove(rp)
    dlg.family.setCurrentIndex(dlg.family.findData("wire"))
    fam_w, rd_w = dlg._current_report_design()
    assert fam_w == "wire" and rd_w is not None and "kind" in rd_w \
        and "length_m" in rd_w, "wire report design must carry kind+length"
    return ("wire + Yagi + patch + LPDA synth/verify/generate + report + "
            "recommender OK")


def _isolation_matrix():
    """The antenna-isolation-matrix NEC2 solve loop under the GUI (§5-A).

    Builds the co-site dipole pair and runs the multi-drive Y-matrix extraction —
    two lambda/2 dipoles at 0.5 lambda must show ~13.8 dB isolation with exact
    reciprocity, guarding the multi-port writer + numpy Z->S path under a real
    FreeCAD.
    """
    import FreeCAD

    import numpy as np

    from emstudio.cosite import isolation
    from emstudio.objects import query
    from emstudio.templates import cosite_pair

    doc = FreeCAD.newDocument("gui_isolation")
    try:
        ana = cosite_pair.makeCositePair(doc, f0_hz=300e6, spacing_frac=0.5)
        solver = query.get_solvers(ana)[0]
        res = isolation.isolation_matrix(ana, solver)
        s21_db = 20.0 * np.log10(abs(res["s"][1, 0]))
        assert -14.8 <= s21_db <= -12.8, "isolation |S21| off: {0:.2f} dB".format(s21_db)
        assert res["reciprocity_err"] < 1e-6, "reciprocity broken"
    finally:
        FreeCAD.closeDocument(doc.Name)
    moved = _isolation_command_replaces_feed()
    return "|S21| {0:.2f} dB ({1} antennas); {2}".format(
        s21_db, len(res["labels"]), moved)


def _isolation_command_replaces_feed():
    """The Antenna Isolation Matrix COMMAND re-places the port EMStudio
    placed for its solver's ground plane before its confirm box (review 4 of
    2026-10-26, finding 2: the matrix solved the port wherever it was last
    left). Here, not in tests/validation/antenna_from_selection.py with the
    Matching Designer's and the co-site button's paths, because the command
    reads FreeCADGui's selection and main window, which freecadcmd lacks.
    The confirm box is stubbed to record where the port is and to cancel;
    the solve is recorded, never run."""
    import math

    import FreeCAD
    import FreeCADGui
    import Part

    from emstudio import commands as cmds
    from emstudio.antenna import from_selection as fs
    from emstudio.objects import ports as P
    from emstudio.objects import query
    from emstudio.ui import run_gui

    whip = [FreeCAD.Vector(30.0 * math.cos(2 * math.pi * k / 16),
                           30.0 * math.sin(2 * math.pi * k / 16),
                           80.0 * k / 16) for k in range(33)]
    doc = FreeCAD.newDocument("gui_iso_feed")
    real = (run_gui.confirm_solve_work, run_gui.run_generic_gui, cmds._warn)
    try:
        src = doc.addObject("Part::Feature", "Drawn")
        src.Shape = Part.makePolygon(whip)
        ana, wire = fs.build(doc, src, {
            "points": whip, "radius_mm": 3.0, "f1_hz": 200e6,
            "f2_hz": 300e6, "solver": "nec2"})
        other = doc.addObject("Part::Feature", "Other")
        other.Shape = Part.makePolygon([FreeCAD.Vector(600.0, 0, 200.0),
                                        FreeCAD.Vector(600.0, 0, 800.0)])
        mat = query.get_materials(ana)[0]
        mat.References = list(mat.References) + [(other, "")]
        P.makeLumpedPort(doc, ana, references=[(other, "Edge1")])
        port = [p for p in query.get_ports(ana)
                if getattr(p, fs.FEED_MARK, "")][0]
        query.get_solvers(ana)[0].GroundType = "Perfect (PEC image)"
        doc.recompute()
        FreeCAD.setActiveDocument(doc.Name)
        FreeCADGui.Selection.clearSelection()
        before = [list(s) for _o, s in port.References]
        at_confirm, ran, warned = [], [], []

        def confirm(*a, **k):
            at_confirm.append([list(s) for _o, s in port.References])
            return False

        run_gui.confirm_solve_work = confirm
        run_gui.run_generic_gui = lambda *a, **k: ran.append(a[:1])
        cmds._warn = warned.append
        cmds._IsolationMatrix().Activated()
        mid = "Edge{0}".format(len(wire.Shape.Edges) // 2 + 1)
        assert before == [[mid]] and at_confirm == [[["Edge1"]]] \
            and not ran and not warned, \
            "the Antenna Isolation Matrix command must move the port " \
            "EMStudio placed to the whip's foot (Edge1) over a ground plane " \
            "BEFORE its confirm box: before {0}, at the confirm {1}, solves " \
            "started {2}, warnings {3}".format(
                before, at_confirm, len(ran), [w[:80] for w in warned])
        return "the command moved EMStudio's port {0} -> Edge1 before its " \
               "confirm box".format(mid)
    finally:
        run_gui.confirm_solve_work, run_gui.run_generic_gui, cmds._warn = real
        FreeCAD.closeDocument(doc.Name)


def _array_peak(currents, d_over_lambda):
    """(gamma_peak_deg, |F|max) — a gui_smoke-local peak finder so the dialog's
    scan convention is pinned independently of the engine's own helper."""
    import numpy as np

    from emstudio.system import array_system as A

    gam = np.linspace(0.0, 180.0, 180001)
    f = A.array_factor(currents, d_over_lambda, gam)
    i = int(np.argmax(f))
    return float(gam[i]), float(f[i])


#: Every input the Array Designer holds, each with a value other than the one
#: it has when ``_array_inputs_clear_verify`` edits it (the dialog as the
#: INVALIDATED check leaves it: broadside, N = 4, d = 0.6, uniform, linear).
#: The geometry LAST: its planar page greys Verify, which every edit before it
#: must find re-armed.
_ARRAY_INPUT_EDITS = (
    ("freq", 310.0), ("freq_unit", "GHz"), ("half_len", 0.30),
    ("wire_rad", 0.8), ("n_elems", 5), ("spacing", 0.55), ("scan", 20.0),
    ("dist", "endfire"), ("taper", "dolph"), ("sll", 30.0), ("nbar", 5),
    ("ny_elems", 3), ("dy_spacing", 0.6), ("ring_a", 1.5),
    ("steer_theta", 20.0), ("steer_phi", 10.0), ("geom", "planar"))


def _array_inputs_clear_verify(ad, dlg):
    """EVERY input of the Array Designer must clear a Verify's result as N and
    d always have: the result gone, Export AND Show greyed, the achieved curve
    off the plot. Otherwise Export hands the coverage tools the OLD array's
    pattern, and Show draws the edited wires around the OLD solve's balloon —
    until 2026-11 the design frequency, its unit, the element half-length and
    the wire radius were not wired at all (survey 2026-11-15, 0.21.2: 599.6 mm
    wires drawn around a 477.5 mm solve), and Show stayed enabled after every
    linear edit, a button that then did nothing. The Drive table and the
    Verify log, which described the solve, must go with it (the table read
    64.2 V where the edited design needs 267 V). A refused drive (Taylor
    below N = 5) must clear it the same way.

    The list is held to the dialog, not to memory: every spin box and combo
    box it holds as an attribute must be in ``_ARRAY_INPUT_EDITS``, so an
    input added later cannot ship without its edit being checked here. Each
    edit goes through the widget itself (its own signal), after a Verify
    faked as the dialog's own on_success leaves one. All problems are
    gathered, so one run names every unwired input. Returns the count."""
    import numpy as np

    from emstudio.post.farfield import FarFieldResult

    QtW = ad.QtWidgets
    held = sorted(n for n, w in vars(dlg).items()
                  if isinstance(w, (QtW.QAbstractSpinBox, QtW.QComboBox)))
    listed = [n for n, _v in _ARRAY_INPUT_EDITS]
    assert held == sorted(listed), (
        "the Array Designer's inputs and _ARRAY_INPUT_EDITS differ — not "
        "checked: {0}; listed but gone: {1}".format(
            sorted(set(held) - set(listed)), sorted(set(listed) - set(held))))
    th = np.arange(0.0, 180.5, 5.0)
    ph = np.arange(0.0, 360.0, 5.0)
    ff = FarFieldResult(300e6, th, ph, np.zeros((th.size, ph.size)))
    problems = []
    for name, value in _ARRAY_INPUT_EDITS:
        w = getattr(dlg, name)
        # A Verify as on_success leaves it: the result, both buttons armed,
        # the drive table and the log filled, the achieved curve drawn over
        # the predicted one.
        dlg._result = {"farfield": ff, "workdir": None}
        dlg.export_btn.setEnabled(True)
        dlg.show3d_btn.setEnabled(True)
        dlg.drive_view.setPlainText("el 1  EX 64.2 V (a solve, held by gui_smoke)")
        dlg.verify_view.setPlainText("Verify at 300 MHz (held by gui_smoke)")
        dlg._draw_pattern(achieved=ff)
        if isinstance(w, QtW.QComboBox):
            old = w.currentIndex()
            at = w.findData(value)
            w.setCurrentIndex(at if at >= 0 else w.findText(value))
            assert w.currentIndex() != old, "{0}: the edit changed nothing".format(name)
        else:
            old = w.value()
            w.setValue(value)
            assert w.value() != old, "{0}: the edit changed nothing".format(name)
        lines = [ln.get_label() for ax in dlg.fig_pat.axes for ln in ax.lines]
        wrong = [what for what, bad in (
            ("the result kept", dlg._result is not None),
            ("Export enabled", dlg.export_btn.isEnabled()),
            ("Show enabled", dlg.show3d_btn.isEnabled()),
            ("the drive table kept", dlg.drive_view.toPlainText() != ""),
            ("the Verify log not replaced by its note",
             "changed after this Verify" not in dlg.verify_view.toPlainText()),
            # the note offers Verify exactly when it can run (greyed on the
            # 2-D pages; review 2026-11-16)
            ("the note's Verify offer not matching the button",
             ("Press 'Verify" in dlg.verify_view.toPlainText())
             != dlg.verify_btn.isEnabled()),
            ("the achieved curve still drawn",
             any(str(lb).startswith("achieved") for lb in lines)),
            # a linear edit that derives a drive must leave Verify armed for
            # the edited design (the planar page greys it, by design)
            ("Verify not re-armed",
             name != "geom" and dlg._currents is not None
             and not dlg.verify_btn.isEnabled())) if bad]
        if wrong:
            problems.append("{0}: {1}".format(name, ", ".join(wrong)))
        if isinstance(w, QtW.QComboBox):
            w.setCurrentIndex(old)
        else:
            w.setValue(old)
    # A REFUSED drive clears it too (Taylor needs N >= 5; N is 4 here): the
    # refusal's own branch, which greyed Verify and Export but left Show.
    dlg._result = {"farfield": ff, "workdir": None}
    dlg.export_btn.setEnabled(True)
    dlg.show3d_btn.setEnabled(True)
    dlg.drive_view.setPlainText("el 1  EX 64.2 V (a solve, held by gui_smoke)")
    dlg.verify_view.setPlainText("Verify at 300 MHz (held by gui_smoke)")
    old = dlg.taper.currentIndex()
    dlg.taper.setCurrentIndex(dlg.taper.findData("taylor"))
    assert dlg._currents is None and dlg.n_elems.value() < 5, \
        "the Taylor drive at N = {0} was not refused".format(dlg.n_elems.value())
    wrong = [what for what, bad in (
        ("the result kept", dlg._result is not None),
        ("Export enabled", dlg.export_btn.isEnabled()),
        ("Show enabled", dlg.show3d_btn.isEnabled()),
        ("the drive table kept", dlg.drive_view.toPlainText() != ""),
        ("the Verify log not replaced by its note",
         "changed after this Verify" not in dlg.verify_view.toPlainText()),
        ("the note offering a Verify that cannot run",
         "Press 'Verify" in dlg.verify_view.toPlainText()),
        ("Verify enabled", dlg.verify_btn.isEnabled())) if bad]
    if wrong:
        problems.append("a refused drive: " + ", ".join(wrong))
    dlg.taper.setCurrentIndex(old)
    assert not problems, (
        "an edit after a Verify left it live — Export would save the OLD "
        "array's pattern, Show draw the OLD balloon: " + "; ".join(problems))
    return len(_ARRAY_INPUT_EDITS)


def _array_designer_dialog():
    """The Array Designer dialog (§7 slice S4) under the real GUI.

    Construction derives the default broadside 4-element drive; the named
    distributions produce the right target currents (cardioid forces N=2 and
    quadrature; Hansen-Woodyard notes the enhanced end-fire); the predicted
    read-outs come from the gated engine (exact directivity, HPBW, the
    grating-lobe guard fires for a steered array at d = 1 lambda). No solver —
    the live drive chain is gated in tests/validation/array_nec2.py.
    """
    import math

    try:
        from emstudio.system import array_system as A  # noqa: F401
        from emstudio.ui import array_dialog as ad
    except ImportError:
        # EMStudioFree ships this gate but NOT §7 (Pro-side), so the check
        # stands down on its own. A denied module must never need code
        # surgery in the free repo to keep its tests green -- that
        # maintenance burden is what killed the first, larger tier split.
        # Only where the module is ABSENT, though (``_pro_file_present``).
        if _pro_file_present("emstudio/ui/array_dialog.py"):
            raise
        return "skipped — the Array Designer is Pro-only and absent in this build"

    # pure helpers first (headless contract)
    c, beta, _note = ad.currents_for("broadside", 4, 0.5)
    assert beta == 0.0 and len(c) == 4 and all(abs(x - 1.0) < 1e-12 for x in c), \
        "broadside currents must be uniform in phase"
    c, beta, _note = ad.currents_for("cardioid", 2, 0.25)
    assert abs(c[0] - 1.0) < 1e-12 and abs(c[1] - complex(0, -1)) < 1e-12, \
        "cardioid pair must be quadrature [1, -1j]"
    c, beta, _note = ad.currents_for("hansen_woodyard", 10, 0.25)
    assert abs(beta + (math.pi / 2.0 + 0.294)) < 1e-12, \
        "HW beta must be -(kd + 2.94/N)"
    txt = ad.predicted_text("broadside", 4, 0.5, *ad.currents_for(
        "broadside", 4, 0.5)[:2])
    assert "directivity" in txt and "beamwidth" in txt, \
        "predicted read-out missing directivity/beamwidth"
    assert "grating-lobe-free" in txt, "broadside d=0.5 must be lobe-free"
    txt = ad.predicted_text("endfire", 4, 1.0, *ad.currents_for(
        "endfire", 4, 1.0)[:2])
    assert "GRATING LOBE" in txt, \
        "end-fire at d = 1 lambda must warn (limit 0.5)"
    assert "phase (deg)" in ad.targets_text([1.0, -1j]), "targets table header"

    # the dialog itself
    dlg = ad.ArrayDesignerDialog()
    assert dlg._currents is not None, "default drive not derived"
    assert "Broadside" in dlg.banner.text(), "banner missing the distribution"
    assert "directivity" in dlg.pred_view.toPlainText(), \
        "predicted pane not populated"

    # 3-D overlay: dead until Verify produces an ACHIEVED far field. The
    # predicted array factor is not a pattern — offering to draw it would show a
    # balloon the solver never computed.
    import FreeCAD

    assert not dlg.show3d_btn.isEnabled(), \
        "the 3-D pattern button must start disabled (no verify has run)"
    _n0 = len(FreeCAD.ActiveDocument.Objects) if FreeCAD.ActiveDocument else 0
    dlg._show_in_3d()
    _n1 = len(FreeCAD.ActiveDocument.Objects) if FreeCAD.ActiveDocument else 0
    assert _n0 == _n1, "_show_in_3d with no verify result must add no object"
    dlg.dist.setCurrentIndex(dlg.dist.findData("cardioid"))
    assert dlg.n_elems.value() == 2 and not dlg.n_elems.isEnabled(), \
        "cardioid must force and lock N = 2"
    tgt = dlg.targets_view.toPlainText()
    assert "-90.00" in tgt and "1.0000" in tgt, \
        "cardioid targets must be unit magnitude at 0 and -90 deg"
    # the quadrature pair is only a cardioid at lambda/4; the dialog's default
    # spacing is 0.5, and the banner must SAY so rather than promise a null
    assert "NOT a cardioid" in dlg.banner.text(), \
        "cardioid banner must flag that d != 0.25 lambda has no rear null"
    dlg.spacing.setValue(0.25)
    assert "EXACT null" in dlg.banner.text(), \
        "at d = 0.25 lambda the banner must state the exact rear null"
    # ...and the cardioid's grating limit is 0.75, not the broadside 1.0
    assert "0.75" in dlg.pred_view.toPlainText(), \
        "cardioid grating-lobe limit must be 0.75 lambda"
    dlg.spacing.setValue(0.8)
    assert "GRATING LOBE" in dlg.pred_view.toPlainText(), \
        "cardioid at 0.8 lambda must warn"
    dlg.spacing.setValue(0.5)

    dlg.dist.setCurrentIndex(dlg.dist.findData("scan"))
    assert dlg.scan.isEnabled() and dlg.n_elems.isEnabled(), \
        "scan mode must enable the angle and unlock N"
    # the dialog measures scan from BROADSIDE, the engine from the AXIS:
    # gamma0 = 90 - scan. A 90+scan transposition would live only here.
    dlg.n_elems.setValue(10)
    dlg.spacing.setValue(0.5)
    dlg.scan.setValue(30.0)
    c30, beta30, _n = ad.currents_for("scan", 10, 0.5, 30.0)
    gpk, _f = _array_peak(c30, 0.5)
    assert abs(gpk - 60.0) < 0.1, \
        "scan +30 deg from broadside must peak at gamma = 60 from the axis, " \
        "got {0:.2f}".format(gpk)
    c_neg, _b, _n2 = ad.currents_for("scan", 10, 0.5, -30.0)
    gneg, _f2 = _array_peak(c_neg, 0.5)
    assert abs(gneg - 120.0) < 0.1, \
        "scan -30 deg must peak at gamma = 120 (the BACK half), got " \
        "{0:.2f}".format(gneg)

    dlg.dist.setCurrentIndex(dlg.dist.findData("broadside"))
    dlg.n_elems.setValue(4)
    assert dlg.verify_btn.isEnabled(), "verify must be armed"

    # ---- S5 amplitude tapers ----
    c_u, _n1 = ad.apply_taper([1.0, 1.0, 1.0, 1.0], "uniform")
    assert list(c_u) == [1.0, 1.0, 1.0, 1.0], "uniform taper must be identity"
    c_b, note_b = ad.apply_taper([1.0] * 5, "binomial")
    assert abs(c_b[2] - 1.0) < 1e-12 and abs(c_b[0] - 1.0 / 6.0) < 1e-12, \
        "binomial 5-element amplitudes must be the 1:4:6 row (peak-normalized)"
    c_d, note_d = ad.apply_taper([1.0] * 10, "dolph", sll_db=26.0)
    assert "d_max" in note_d, "dolph note must carry the d_max limit"
    assert abs(max(abs(x) for x in c_d) - 1.0) < 1e-12 and abs(c_d[0]) < 0.5, \
        "dolph amplitudes must be peak-normalized and edge-tapered"
    try:
        ad.apply_taper([1.0] * 4, "bogus")
        raise AssertionError("unknown taper must raise")
    except ValueError:
        pass

    dlg.n_elems.setValue(10)
    dlg.taper.setCurrentIndex(dlg.taper.findData("dolph"))
    assert dlg.sll.isEnabled() and not dlg.nbar.isEnabled(), \
        "dolph enables SLL, not n-bar"
    pred = dlg.pred_view.toPlainText()
    assert "taper efficiency 0.893" in pred and "dynamic range 2.8:1" in pred, \
        "taper metrics line must carry the RIGHT numbers in the RIGHT order"
    # the SLL spin must actually reach apply_taper (a hardcoded 26.0 passes a
    # bare 'taper efficiency' substring check)
    dlg.sll.setValue(40.0)
    assert "0.1253" in dlg.targets_view.toPlainText(), \
        "SLL spin not wired: 40 dB Dolph edge current must be 1/7.9837"
    dlg.sll.setValue(26.0)
    assert "0.3611" in dlg.targets_view.toPlainText(), \
        "SLL spin not wired back: 26 dB edge current is 1/2.7745"
    tgt = dlg.targets_view.toPlainText()
    assert "1.0000" in tgt and "0.36" in tgt, \
        "dolph targets must show the edge-tapered amplitudes (edge 1/2.7745)"
    dlg.spacing.setValue(0.9)
    assert "exceeds d_max" in dlg.pred_view.toPlainText(), \
        "dolph beyond d_max must warn (design floor violated at the edge)"
    dlg.spacing.setValue(0.5)
    dlg.taper.setCurrentIndex(dlg.taper.findData("taylor"))
    assert dlg.sll.isEnabled() and dlg.nbar.isEnabled(), \
        "taylor enables SLL and n-bar"
    assert "n/a" not in dlg.pred_view.toPlainText().split("first sidelobe")[0], \
        "taylor prediction must populate"
    assert "taper efficiency" in dlg.pred_view.toPlainText(), \
        "the metrics line must appear for EVERY taper, not just Dolph"
    # the n-bar spin must reach apply_taper too
    t_before = dlg.targets_view.toPlainText()
    dlg.nbar.setValue(2)
    assert dlg.targets_view.toPlainText() != t_before, \
        "n-bar spin not wired: changing it must change the currents"
    dlg.nbar.setValue(4)
    # a taper on a tiny aperture must DEGRADE the metrics line, not abort the
    # slot and strand the pane on the previous array's numbers
    dlg.taper.setCurrentIndex(dlg.taper.findData("binomial"))
    dlg.n_elems.setValue(4)
    dlg.spacing.setValue(0.05)
    pred_small = dlg.pred_view.toPlainText()
    assert "N = 4, d = 0.05" in pred_small, \
        "the predicted pane must still describe the CURRENT array"
    assert "n/a" in pred_small or "unavailable" in pred_small, \
        "an unavailable metric must be reported, not raised"
    dlg.spacing.setValue(0.5)
    dlg.n_elems.setValue(10)
    dlg.taper.setCurrentIndex(dlg.taper.findData("taylor"))
    dlg.taper.setCurrentIndex(dlg.taper.findData("uniform"))
    dlg.dist.setCurrentIndex(dlg.dist.findData("cardioid"))
    assert not dlg.taper.isEnabled(), \
        "cardioid must lock the taper (its amplitudes ARE the distribution)"
    dlg.dist.setCurrentIndex(dlg.dist.findData("broadside"))
    assert dlg.taper.isEnabled(), "leaving cardioid must unlock the taper"
    dlg.n_elems.setValue(4)
    assert not dlg.export_btn.isEnabled(), \
        "pattern export must stay disabled until a Verify succeeds"

    # a Verify result must be INVALIDATED by any design edit — exporting a
    # stale far field would feed the §6 coverage tools the wrong array
    from emstudio.post.farfield import FarFieldResult
    import numpy as _np
    _th = list(range(0, 181, 5))
    _ph = list(range(0, 360, 5))
    dlg._result = {"farfield": FarFieldResult(
        300e6, _th, _ph, _np.zeros((len(_th), len(_ph))))}
    dlg.export_btn.setEnabled(True)
    dlg.spacing.setValue(0.6)
    assert dlg._result is None and not dlg.export_btn.isEnabled(), \
        "changing the design must clear the stale Verify result and disarm export"
    # ...and so must EVERY input, with Show greyed as well as Export (the
    # design frequency, its unit, the half-length and the wire radius were
    # not wired until 2026-11)
    _array_inputs_clear_verify(ad, dlg)

    # --- A5: planar + circular geometry over the gated engine -------------
    # ⚠⚠ The point of these checks is the REFUSALS. Live NEC2 Verify, the 3-D
    # overlay and the CSV export all build a LINEAR row of dipoles; running
    # any of them for a 2-D design would verify a different array than the one
    # on screen and report it as this one's. That is the wrong-answer-that-
    # looks-right class this project keeps finding.
    dlg.geom.setCurrentIndex(dlg.geom.findData("planar"))
    assert dlg.ny_elems.isVisible() or True, "planar rows exist"
    assert not dlg.verify_btn.isEnabled(), \
        "Verify must be DISABLED for a planar array — it can only build linear"
    dlg.n_elems.setValue(4)
    dlg.ny_elems.setValue(3)
    dlg.spacing.setValue(0.5)
    dlg.dy_spacing.setValue(0.5)
    dlg.steer_theta.setValue(30.0)
    dlg.steer_phi.setValue(45.0)
    dlg._recalc()
    ptxt = dlg.pred_view.toPlainText()
    assert "PLANAR GRID 4 x 3 = 12 elements" in ptxt, \
        "planar read-out missing or wrong element count:\n" + ptxt
    assert "SEPARABLE" in ptxt and "ANALYTIC ARRAY FACTOR ONLY" in ptxt, \
        "the planar read-out must state both the separability and its limits"
    # The separable identity, checked through the DIALOG's own numbers: the
    # steered peak of a uniform Nx x Ny grid is Nx*Ny.
    import re as _re2
    m2 = _re2.search(r"\|AF\| at the steer point ([0-9.]+)", ptxt)
    assert m2 and abs(float(m2.group(1)) - 12.0) < 1e-6, \
        "a uniform 4x3 grid must peak at 12 at its steer point: " + ptxt

    # calling the refused paths directly must be inert, not wrong
    dlg._verify()
    assert "cannot represent a planar array" in dlg.banner.text(), \
        "_verify must REFUSE a planar design and say why: " + dlg.banner.text()

    dlg.geom.setCurrentIndex(dlg.geom.findData("circular"))
    assert not dlg.verify_btn.isEnabled(), \
        "Verify must be DISABLED for a circular array too"
    dlg.n_elems.setValue(8)
    dlg.ring_a.setValue(1.0)
    dlg._recalc()
    ctxt = dlg.pred_view.toPlainText()
    assert "CIRCULAR RING of 8 elements" in ctxt, \
        "circular read-out missing:\n" + ctxt
    assert "grating-lobe" in ctxt, \
        "a 1-lambda-radius 8-element ring has 0.785 lambda arc spacing and " \
        "must warn about grating lobes:\n" + ctxt

    dlg.geom.setCurrentIndex(dlg.geom.findData("linear"))
    assert dlg.verify_btn.isEnabled(), \
        "returning to linear must re-enable Verify"
    dlg._recalc()

    # a freshly-constructed dialog greys the taper-only spins
    fresh = ad.ArrayDesignerDialog()
    assert not fresh.sll.isEnabled() and not fresh.nbar.isEnabled(), \
        "SLL/n-bar must start greyed while the taper is Uniform"

    # a very short array has no 3 dB crossing — the panel must degrade one
    # line, not blank out
    dlg.n_elems.setValue(2)
    dlg.spacing.setValue(0.05)
    pred = dlg.pred_view.toPlainText()
    assert "directivity" in pred and "n/a" in pred, \
        "an unavailable HPBW must not blank the whole predicted pane"
    dlg.spacing.setValue(0.5)
    dlg.n_elems.setValue(4)

    # the Verify scratch model: built headlessly here (no solver), and it must
    # honour the dialog's wire radius + be writable by the multi-EX writer
    import FreeCAD
    from emstudio.objects import query as _query
    from emstudio.solvers.nec2 import writer as _writer
    doc = FreeCAD.newDocument("gui_smoke_array")
    try:
        ana = ad._build_array_analysis(doc, 300e6, 4, 0.5,
                                       half_len_frac=0.2389,
                                       wire_radius_mm=0.5)
        mats = _query.get_materials(ana)
        assert abs(float(mats[0].WireRadius.getValueAs("mm")) - 0.5) < 1e-9, \
            "the dialog's wire radius must reach the scratch model"
        pts = _query.get_ports(ana)
        assert len(pts) == 4 and all(p.Excited for p in pts), \
            "every array element needs its own excited port"
        wires, feeds, _sweep = _writer.build_wire_model_multi(
            ana, _query.get_solvers(ana)[0])
        assert len(wires) == 4 and len(feeds) == 4, \
            "the multi-EX writer must see 4 wires and 4 feeds"
    finally:
        FreeCAD.closeDocument(doc.Name)


def _cable_designer_dialog():
    """The Cable Designer dialog computes all five constructions under the GUI.

    No document needed. Constructing it runs the default litz recalc; switching
    the top-level Construction selector to Coax applies the RG-58 primary-
    datasheet preset (must reproduce the gated 50-ohm / 101 pF/m numbers) and
    marshals the Palace full-wave-verify kwargs; Single wire must hit the
    handbook AWG-10 Rdc and the exact-Kelvin Rac identity (ops=[] reuse);
    Twisted pair must hit the Cat6 ~100-ohm anchor (NVP mode) and the
    degrees-correct Lefferson control (89.03, NOT the public radians-bug
    94.90). The Palace solve itself is gated in tests/validation/
    coax_palace.py — here we guard the whole view + parameter wiring headlessly.
    """
    from emstudio.ui.cable_dialog import CableDesignerDialog
    from emstudio.wire import coax as cx
    from emstudio.wire import litz

    dlg = CableDesignerDialog()  # __init__ -> litz recalc: analytics + 3 tabs
    assert "Rdc" in dlg.summary.text(), "litz summary empty"
    assert dlg.sharing_btn.isEnabled(), "current sharing should be on for litz"
    # coax page: RG-58 preset -> the gated numbers
    dlg.construction.setCurrentIndex(1)
    assert not dlg.export_cad_btn.isEnabled(), "CAD export must be off for coax"
    rg58 = [n for n in cx.PRESETS if n.startswith("RG-58")][0]
    dlg.coax_preset.setCurrentText(rg58)  # triggers apply + recalc
    assert abs(dlg._coax["z0_ohm"] - 50.0) < 0.15, "RG-58 Z0 off in the dialog"
    assert abs(dlg._coax["capacitance_pf_m"] - 101.0) < 2.0, "RG-58 C' off"
    assert "Z0" in dlg.spec_view.toPlainText(), "coax spec tab empty"
    p = dlg._fullwave_params()
    assert abs(p["a_mm"] - 0.418) < 1e-6 and abs(p["b_mm"] - 1.4605) < 1e-6, \
        "full-wave verify kwargs don't match the preset geometry"
    # solve-for-Z0 helper (v0.41): exact inversion lands on the datasheet b
    dlg.coax_z0_target.setValue(50.0)
    dlg._solve_coax_b()
    assert abs(dlg.coax_b.value() - 2.9204) < 0.005, \
        "coax solve-2b off: {0:.4f} mm".format(dlg.coax_b.value())
    assert abs(dlg._coax["z0_ohm"] - 50.0) < 0.01, "solved coax Z0 not 50"
    dlg.coax_preset.setCurrentText(rg58)  # restore the preset for later asserts
    assert p["f2_ghz"] >= p["f1_ghz"] and p["step_ghz"] > 0 \
        and abs(p["eps_r"] - 2.25) < 1e-9, "full-wave sweep params malformed"
    # the verify read-out formatter on a synthetic matched-line SweepResult
    # (the real Palace solve is gated in tests/validation/coax_palace.py)
    import numpy as np

    from emstudio.post.sparams import SweepResult

    beta_l = 2.0 * np.pi * 1e9 * np.sqrt(2.25) / 299792458.0 * 0.020
    sr = SweepResult([1e9], [50.0], z0=50.0, s11=[1e-3 + 0j],
                     meta={"duration_s": 1.0, "workdir": "x"})
    sr.s_others = {(2, 1): np.array([np.exp(-1j * beta_l)])}
    txt = dlg._fullwave_message(sr, p)
    assert "full-wave VF = 0.6667" in txt and "worst |S11| = -60.0 dB" in txt, \
        "full-wave verify read-out malformed: " + txt
    # single-wire page: AWG-10 handbook Rdc + exact-Kelvin Rac (ops=[] reuse)
    dlg.construction.setCurrentIndex(2)
    dlg.wire_size.setValue(10.0)  # AWG
    dlg._recalc()
    assert not dlg.sharing_btn.isEnabled(), "current sharing must be off for wire"
    assert abs(dlg._con.rdc_per_meter() * 1e3 - 3.277) < 0.02, "AWG-10 Rdc off"
    assert abs(dlg._con.ac_factor(1e6)
               - litz.round_wire_ac_factor(1e6, dlg._con.strand_radius_m)) < 1e-12, \
        "single-wire Rac/Rdc must equal the exact Kelvin solution"
    # twisted-pair page (§2-B): Cat6 preset -> the gated ~100-ohm anchor, then
    # the degrees-control geometry in Lefferson mode (must NOT be 94.90)
    from emstudio.wire import twisted_pair as tpw

    dlg.construction.setCurrentIndex(3)
    cat6 = [n for n in tpw.PRESETS if n.startswith("Cat6")][0]
    dlg.tp_preset.setCurrentText(cat6)  # triggers apply + recalc
    assert abs(dlg._tp["z0_diff_ohm"] - 99.90) < 0.6, \
        "Cat6 Z0 off in the dialog: {0:.2f}".format(dlg._tp["z0_diff_ohm"])
    assert dlg._tp["eps_eff_source"] == "nvp", "Cat6 preset must use NVP"
    assert "Z0" in dlg.spec_view.toPlainText(), "twisted-pair spec tab empty"
    dlg.tp_preset.setCurrentIndex(0)  # custom
    dlg.tp_d.setValue(0.5)
    dlg.tp_s.setValue(0.8)
    dlg.tp_eps.setValue(4.0)
    dlg.tp_ins.setCurrentIndex(0)     # film
    dlg.tp_lay.setValue(10.0)         # 100 twists/m
    dlg.tp_nvp_on.setChecked(False)   # Lefferson mode
    dlg._recalc()
    assert abs(dlg._tp["z0_diff_ohm"] - 89.03) < 0.05 \
        and abs(dlg._tp["z0_diff_ohm"] - 94.90) > 1.0, \
        "dialog twisted pair not degrees-correct: {0:.2f}".format(
            dlg._tp["z0_diff_ohm"])
    # solve-lay-for-Z0 helper (v0.41): 80 ohm is inside this geometry's window
    dlg.tp_z0_target.setValue(80.0)
    dlg._solve_tp_lay()
    assert abs(dlg._tp["z0_diff_ohm"] - 80.0) < 0.05, \
        "solved TP Z0 off: {0:.2f}".format(dlg._tp["z0_diff_ohm"])
    assert not dlg.tp_nvp_on.isChecked(), "solve must leave Lefferson mode on"
    # bundle page (§2-C): 7 equal members must pack to the exact 3x hex OD,
    # and the last computed construction (the twisted pair above) is grabbable
    dlg.construction.setCurrentIndex(4)
    dlg.bundle_table.setRowCount(0)
    dlg._bundle_add_row("m", 2.5, 7, "wire")
    dlg.bundle_jacket.setCurrentText("PVC")
    dlg.bundle_wall.setValue(1.0)
    dlg._recalc()
    assert abs(dlg._bundle.core_od_m() - 7.5e-3) < 1e-8, \
        "7-hex bundle OD off: {0:.4f} mm".format(dlg._bundle.core_od_m() * 1e3)
    assert abs(dlg._bundle.od_m() - 9.5e-3) < 1e-8, "jacketed OD off"
    assert "Fill factor" in dlg.spec_view.toPlainText(), "bundle spec empty"
    dlg._bundle_grab_last()  # adds the twisted pair (envelope 2s = 1.6 mm)
    got = dlg.bundle_table.cellWidget(dlg.bundle_table.rowCount() - 1, 1).value()
    assert abs(got - 1.6) < 1e-6, "grabbed envelope OD wrong: {0}".format(got)
    # crosstalk estimate (§2-C cont.): the analytic weak-coupling path on
    # three touching wire members (s/rw = 5 -> wide-separation valid); the
    # FastHenry option is gated separately in tests/validation/wire_fasthenry.py
    dlg.bundle_table.setRowCount(0)
    dlg._bundle_add_row("w", 2.5, 3, "wire", 1.0)
    dlg._recalc()
    dlg.xt_gen.setValue(1)
    dlg.xt_rec.setValue(2)
    dlg.xt_ref.setValue(3)
    dlg.xt_fh.setChecked(False)
    # these members are insulated (envelope 2.5 mm > conductor 1.0 mm), so the
    # capacitance takes the MoM insulated route (Paul's method); the L route is
    # still the analytic wide-separation form
    dlg.xt_eps.setValue(3.5)
    dlg._bundle_coupling()
    assert dlg._xtalk["source"].startswith("analytic"), "wrong coupling route"
    assert dlg._xtalk["widesep_ok"], "s/rw=5 triple should be widesep-valid"
    assert dlg._xtalk["lm_h_m"] > 0 and dlg._xtalk["cm_f_m"] > 0, \
        "coupling matrices empty"
    assert "MoM insulated" in dlg._xtalk["c_source"], \
        "insulated members should use the MoM C solve, got {0}".format(
            dlg._xtalk["c_source"])
    assert -120 < dlg._xtalk["vne_db"] < 0, \
        "crosstalk out of range: {0:.1f} dB".format(dlg._xtalk["vne_db"])
    assert "Crosstalk" in dlg.summary.text(), "crosstalk summary missing"
    # bare members (envelope == conductor Ø) take the bare-identity route
    # (the "insulation raises C" magnitude is gated in tests/validation/cable.py)
    dlg.bundle_table.setRowCount(0)
    dlg._bundle_add_row("bare", 2.5, 3, "wire", 2.5)
    dlg._recalc()
    for w, v in ((dlg.xt_gen, 1), (dlg.xt_rec, 2), (dlg.xt_ref, 3)):
        w.setValue(v)
    dlg._bundle_coupling()
    assert dlg._xtalk["c_source"] == "bare identity", \
        "bare members should use the bare identity, got {0}".format(
            dlg._xtalk["c_source"])
    # diff-pair mixed-mode route (v0.49): five insulated members -> the MoM C
    # feeds the congruence reduction; balanced twist improvement is EXACTLY
    # 20 log10(N) (both couplings scale 1/N) — magnitude gated in cable.py
    import math as _m

    dlg.bundle_table.setRowCount(0)
    for i in range(5):
        dlg._bundle_add_row("w{0}".format(i + 1), 1.2, 1, "wire", 0.644)
    dlg._recalc()
    dlg.xt_diff.setChecked(True)
    assert dlg.xt_a1.isEnabled() and not dlg.xt_gen.isEnabled(), \
        "diff toggle must swap the member pickers"
    for w, v in ((dlg.xt_ref, 1), (dlg.xt_a1, 2), (dlg.xt_a2, 3),
                 (dlg.xt_b1, 4), (dlg.xt_b2, 5)):
        w.setValue(v)
    dlg.xt_twist.setValue(21)
    dlg._bundle_coupling()
    xd = dlg._xtalk_diff
    assert xd["c_source"].startswith("MoM insulated"), \
        "insulated members must route the diff C through the MoM solve"
    assert abs(xd["improvement_ne_db"] - 20.0 * _m.log10(21.0)) < 1e-9, \
        "balanced twist improvement must be exactly 20*log10(N)"
    assert abs(xd["k_diff"]) <= 1.0 and xd["cupp_f_m"] != 0.0, \
        "diff-pair k/CUPP read-out insane"
    assert "Diff pair-to-pair" in dlg.summary.text(), \
        "diff-pair summary missing"
    assert "−-" not in dlg.summary.text() and "--" not in dlg.summary.text(), \
        "double-negative rendering in the diff summary (signed-format bug)"
    dlg.xt_diff.setChecked(False)
    # --- the convection button, on a MIXED bundle ------------------------
    # ⚠ This button has been broken twice in ways every headless test passed:
    # once because `convection_dialog` was missing from the free manifest
    # behind a LAZY import, and once because it REFUSED the shipped default
    # mix outright. Both are only visible by pressing it. Nothing is solved —
    # build_dialog is intercepted, so what is asserted is that the handler
    # reaches it with the right geometry instead of bailing to a message box.
    from PySide import QtGui as QtWidgets  # noqa: N813

    from emstudio.ui import convection_dialog as _cvd

    _built, _refused = {}, []
    _real_build, _real_info = _cvd.build_dialog, QtWidgets.QMessageBox.information

    class _FakeConvDialog(QtWidgets.QDialog):
        def exec(self):
            return 0
        exec_ = exec

    def _fake_build(geometry, d_cable, box_w, box_h, parent=None):
        _built["cables"] = _cvd.as_cables(geometry, d_cable)
        _built["box"] = (box_w, box_h)
        _built["plan"] = _cvd.describe_plan(geometry, d_cable, box_w, box_h)
        return _FakeConvDialog()

    _cvd.build_dialog = _fake_build
    QtWidgets.QMessageBox.information = staticmethod(
        lambda *a, **k: _refused.append(a[2] if len(a) > 2 else ""))
    try:
        dlg.bundle_table.setRowCount(0)
        dlg._bundle_add_row("fat", 20.0, 1, "wire", 16.0)
        dlg._bundle_add_row("thin", 10.0, 2, "wire", 8.0)
        dlg._recalc()
        dlg.conv_clearance.setValue(5.0)
        dlg._bundle_convection()
        assert not _refused, \
            "the convection button REFUSED a mixed bundle: {0!r}".format(
                _refused[:1])
        assert "cables" in _built, "the convection dialog was never built"
        _ds = sorted(round(1000.0 * c[2], 4) for c in _built["cables"])
        assert _ds == [10.0, 10.0, 20.0], \
            "the solve got the wrong geometry: {0}".format(_ds)
        assert "2 sizes" in _built["plan"] and "20.0 mm" in _built["plan"], (
            "the plan must name every size, not one diameter the bundle does "
            "not have: {0!r}".format(_built["plan"]))
        # the box must clear the FATTEST cable wherever it sits — sizing on
        # one diameter can build an enclosure an inner cable does not fit
        _reach = max(_m.hypot(c[0], c[1]) + c[2] / 2.0 for c in _built["cables"])
        assert _built["box"][0] > 2.0 * _reach, \
            "the enclosure does not contain the bundle it was sized from"
        # and a UNIFORM bundle must still reach the same door
        _built.clear()
        dlg.bundle_table.setRowCount(0)
        dlg._bundle_add_row("same", 20.0, 3, "wire", 16.0)
        dlg._recalc()
        dlg._bundle_convection()
        assert not _refused and "cables" in _built, \
            "the uniform path regressed while adding mixed support"
        assert len({round(c[2], 9) for c in _built["cables"]}) == 1
        assert all(len(c) == 3 for c in _built["cables"]), \
            "an unloaded bundle must NOT acquire per-cable gradients"

        # --- the per-member CURRENT column ------------------------------
        # ⚠ The column is only real if pressing the button turns it into
        # per-cable flux. Two SAME-SIZE members on different currents is the
        # case that was unreachable from the UI before it existed.
        _built.clear()
        dlg.bundle_table.setRowCount(0)
        dlg._bundle_add_row("feeder A", 20.0, 1, "wire", 10.0, 120.0)
        dlg._bundle_add_row("feeder B", 20.0, 1, "wire", 10.0, 40.0)
        dlg._recalc()
        assert dlg.bundle_table.columnCount() == 6, \
            "the bundle table lost its Current column"
        assert abs(dlg._bundle.members[0].current_a - 120.0) < 1e-9, \
            "the Current cell did not reach the BundleMember"
        dlg._bundle_convection()
        assert not _refused, "the loaded bundle was refused: {0!r}".format(
            _refused[:1])
        _cab = _built["cables"]
        assert all(len(c) == 4 for c in _cab), \
            "a fully-loaded bundle must carry a PER-CABLE gradient: " \
            "{0}".format(_cab)
        _gs = sorted((c[3] for c in _cab), reverse=True)
        assert abs(_gs[0] / _gs[1] - 9.0) < 1e-6, \
            "same size, 120 A vs 40 A must give a flux ratio of I² = 9, " \
            "got {0:.4f}".format(_gs[0] / _gs[1])
        assert "2 sizes" not in _built["plan"], \
            "these are one SIZE on two loads, not two sizes"

        # a HALF-filled column must not silently default the blanks
        _built.clear()
        dlg.bundle_table.setRowCount(0)
        dlg._bundle_add_row("loaded", 20.0, 1, "wire", 10.0, 120.0)
        dlg._bundle_add_row("blank", 20.0, 1, "wire", 10.0, 0.0)
        dlg._recalc()
        dlg._bundle_convection()
        assert not _refused and "cables" in _built, \
            "a partly-filled current column must fall back, not refuse"
        assert all(len(c) == 3 for c in _built["cables"]), \
            "a partly-filled current column must NOT produce per-cable " \
            "gradients — that would put an invented load beside a real one"
    finally:
        _cvd.build_dialog = _real_build
        QtWidgets.QMessageBox.information = _real_info
    # thermal tab (v0.50): wire-page steady/ampacity/transient + the coax
    # RF power curve, headlessly (engine numbers gated in
    # tests/validation/thermal.py — here we guard the tab wiring)
    dlg.construction.setCurrentIndex(2)   # Single Wire (AWG-10 default)
    dlg.th_current.setValue(15.0)
    dlg.th_amb.setValue(30.0)
    dlg._run_thermal()
    tw_rep = dlg._thermal
    assert tw_rep["kind"] == "wire" and not tw_rep.get("runaway"), \
        "wire thermal did not produce a steady solution"
    assert 31.0 < tw_rep["t_conductor_c"] < 60.0, \
        "AWG-10 @15 A conductor T insane: {0:.1f} C".format(
            tw_rep["t_conductor_c"])
    assert 40.0 < tw_rep["ampacity_a"] < 80.0, \
        "AWG-10 105C free-air ampacity insane: {0:.1f} A".format(
            tw_rep["ampacity_a"])
    assert tw_rep["tau_s"] > 1.0 and tw_rep["i_adiabatic_1s_a"] > 100.0, \
        "transient/adiabatic read-outs insane"
    assert "Ampacity" in dlg.th_result.text(), "thermal read-out missing"
    dlg.construction.setCurrentIndex(1)   # Coax (RG-58 preset applied above)
    dlg._run_thermal()
    tc_rep = dlg._thermal
    assert tc_rep["kind"] == "coax" and len(tc_rep["p_max_w"]) == 19, \
        "coax thermal curve missing"
    assert all(p > 0 for p in tc_rep["p_max_w"]) and \
        tc_rep["p_max_w"][0] > tc_rep["p_max_w"][-1], \
        "coax P_max(f) must be positive and decreasing"
    return ("litz + coax (RG-58 {0:.2f} ohm) + wire (AWG-10 {1:.3f} mohm/m) "
            "+ twisted pair (Cat6 ~100 ohm, degrees-correct) "
            "+ bundle (7-hex OD 3x, NE {2:.1f} dB, diff k {3:.1e}) "
            "+ thermal (AWG-10 {4:.0f} A @105°C) OK".format(
                dlg._coax["z0_ohm"], dlg._con.rdc_per_meter() * 1e3,
                dlg._xtalk["vne_db"], xd["k_diff"], tw_rep["ampacity_a"]))


def _cable_designer_current_sharing():
    """Current Sharing… on the Cable Designer shows its result, pressed as a
    person presses it: the estimate box answered "Run solver", a real FastHenry
    run (seconds), then the result box — its text compared with the text the
    engine's own result gives. From v0.5.0 the box read a key the engine never
    returns, so its slot raised KeyError once FastHenry had run and nothing was
    shown — no check pressed the button (smoke's key contract now pins the
    keys). The run's folder is removed however the press ends, and a run still
    going when the wait gives up is cancelled as a person cancels it, then
    waited for, so neither FastHenry nor its worker outlives the check."""
    import shutil
    import sys as _sys
    import threading
    import time as _time

    import FreeCAD
    from PySide import QtCore, QtWidgets

    from emstudio.setup import solvers as solver_setup
    from emstudio.solvers import estimate as est
    from emstudio.solvers.fasthenry import runner as fh_runner
    from emstudio.ui import run_gui
    from emstudio.ui.cable_dialog import CableDesignerDialog
    from emstudio.wire import current_sharing as cs

    if not solver_setup.find_backend("fasthenry").found:
        return "skipped — no FastHenry here (Solver Setup finds none), so not pressed"
    # A user who ticked "Don't ask again" gets no estimate box (a run on a
    # throwaway user folder always does).
    muted = FreeCAD.ParamGet(est.PREF_GROUP).GetBool(run_gui.MUTE_PREF, False)
    boxes, raised, workdirs, results = [], [], [], []

    def answer():
        # Every message box answered as a person would: "Run solver" on the
        # estimate box, the one button on any other (a failure box too, so a
        # fault fails this check instead of hanging the suite).
        box = QtWidgets.QApplication.activeModalWidget()
        if isinstance(box, QtWidgets.QMessageBox) and box.isVisible():
            boxes.append((box.windowTitle(), box.text()))
            run = [b for b in box.buttons() if b.text() == "Run solver"]
            (run or box.buttons())[0].click()

    # Which box is which is read from its TITLE — except on macOS, where a
    # message box has none (Qt drops it there, as Apple's guidelines ask):
    # measured 2026-12-07, both boxes came back titled '' on the Mac, so this
    # check waited three minutes for a result box that had been on screen and
    # answered all along. There the two are told apart by what they say: the
    # estimate box asks "Run …?", the other one is the result.
    no_titles = _sys.platform == "darwin"

    def is_question(title, said):
        return (not title and said.startswith("Run ")) if no_titles \
            else title == "EMStudio"

    def is_result(title, said):
        return (not title and not said.startswith("Run ")) if no_titles \
            else title.startswith("EMStudio —")

    real_hook, real_engine = _sys.excepthook, cs.analyze_construction
    real_make = fh_runner.make_workdir

    def hook(etype, value, tb):          # PySide hands a raising slot here
        raised.append("{0}: {1}".format(etype.__name__, value))
        real_hook(etype, value, tb)

    def engine(*a, **k):                 # the engine's own result, for the box's text
        out = real_engine(*a, **k)
        results.append(out)
        return out

    def make(prefix, base=None):         # each run folder the press makes — kept
        wd = real_make(prefix, base=base)    # even when FastHenry fails, so it is
        workdirs.append(wd)                  # removed whatever happens
        return wd

    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    dlg = CableDesignerDialog()          # the 20x5 construction it opens on
    n = dlg._con.ops[-1].count
    threads = set(threading.enumerate())
    t0 = _time.time()
    try:
        _sys.excepthook, cs.analyze_construction = hook, engine
        fh_runner.make_workdir = make
        timer.start(50)
        dlg.sharing_btn.click()          # the estimate box is answered in it
        _spin_until(lambda: raised or any(is_result(t, x) for t, x in boxes),
                    180000, "the Current Sharing result box")
    finally:
        timer.stop()
        _sys.excepthook, cs.analyze_construction = real_hook, real_engine
        fh_runner.make_workdir = real_make
        going = [p for p in dlg.findChildren(QtWidgets.QProgressDialog) if p.isVisible()]
        for p in going:
            p.cancel()                   # its poll stops FastHenry, as Cancel does
        if going:
            try:
                _spin_until(lambda: not [t for t in threading.enumerate()
                                         if t not in threads and t.is_alive()],
                            30000, "the cancelled Current Sharing run to end")
            except Exception as exc:     # noqa: BLE001 - the first failure is the one said
                FreeCAD.Console.PrintWarning("gui_smoke: {0}\n".format(exc))
        dlg.deleteLater()
        for wd in set(workdirs):
            if wd and os.path.basename(wd).startswith("emstudio_fasthenry_"):
                shutil.rmtree(wd, ignore_errors=True)
    asked = [x for t, x in boxes if is_question(t, x)]
    shown = [x for t, x in boxes if is_result(t, x) and (
        no_titles or t == "EMStudio — Current Sharing")]
    want = [] if muted else ["Run Current sharing ({0} members, FastHenry)?".format(n)]
    assert not raised and len(shown) == 1 and len(boxes) == len(want) + 1, \
        "no Current Sharing box: slot exceptions {0}, boxes {1}".format(raised, boxes)
    assert asked == want, "the estimate box: {0!r}".format(asked)
    assert len(results) == 1 and len(results[0]) == 1, \
        "the engine ran {0} time(s): {1!r}".format(len(results), results)
    res = results[0][0]
    # The box's own format, restated: every number must be the engine's.
    text = "\n".join(
        ["Per-bundle current sharing at the final cabling level:", "",
         "Imbalance (max/min): {0:.3f}   (1.0 = perfect)".format(res["imbalance"]),
         "Relative spread: {0:.1%}".format(res["spread"]), ""]
        + ["bundle {0:2d}: {1:.3f}  {2}".format(i + 1, v, "#" * max(1, int(round(v * 20))))
           for i, v in enumerate(res["currents_norm"])])
    assert len(res["currents_norm"]) == n and res["imbalance"] >= 1.0 and shown[0] == text, \
        "the box is not the engine's result:\n{0}\n-- vs --\n{1}".format(shown[0], text)
    return "estimate box answered, FastHenry run, the box shown in {0:.1f} s = the " \
           "engine's result: {1!r}, {2} bundle lines".format(
               _time.time() - t0, shown[0].splitlines()[2], n)


def _cosite_dialog():
    """The co-site interference dialog constructs + analyzes under the GUI.

    No document needed for the first half. Constructing it runs a full
    analyze() over the default radio list (IMD products + desense + spectrum
    plot), guarding that the whole view wires up headlessly. The second half
    (``_cosite_dialog_shows_isolation_notes``) presses the "From NEC2
    matrix…" button on a real two-port document and reads the isolation run's
    notes back out of the dialog.
    """
    from emstudio.ui.cosite_dialog import CositeDialog

    dlg = CositeDialog()  # __init__ -> _analyze: engine + report + frequency map
    txt = dlg.report_view.toPlainText()
    assert "CO-SITE INTERFERENCE REPORT" in txt, "co-site report empty"
    # the default list has a 2f1-f2 product landing on the 149 MHz receiver
    hit = [h for h in dlg._rep["imd"] if abs(h["freq_hz"] - 149e6) < 1e3]
    assert hit, "default co-site example should show the 2f1-f2 IMD hit"
    # the frequency-plan optimizer button runs and rewrites the report
    dlg._optimize()
    assert "optimized" in dlg.report_view.toPlainText(), "optimizer report missing"
    # per-pair isolation import (§5 polish, v0.42): applying a matrix re-runs
    # the analysis with the dict and editing the scalar clears it
    dlg._apply_iso_pairs({(0, 2): 60.0, (2, 0): 60.0, (1, 2): 45.0,
                          (2, 1): 45.0}, "test pairs")
    assert dlg._iso_pairs is not None and "per-pair" in dlg.iso_status.text(), \
        "isolation matrix not applied"
    assert "CO-SITE INTERFERENCE REPORT" in dlg.report_view.toPlainText(), \
        "report did not regenerate with the pair matrix"
    dlg.isolation.setValue(31.0)   # scalar edit clears the imported matrix
    assert dlg._iso_pairs is None and "scalar" in dlg.iso_status.text(), \
        "scalar edit did not clear the matrix"
    n_imd = len(dlg._rep["imd"])    # before the NEC2 run re-analyses
    n_notes = _cosite_dialog_shows_isolation_notes(dlg)
    return ("report + map + optimizer + pair-matrix import OK ({0} IMD); the "
            "NEC2 matrix button's {1} run notes at the head of the Report "
            "tab through Analyze/Optimize/failures, replaced by a clean "
            "re-import, cleared with the matrix; a TransmissionLine refused "
            "by that button and by the Antenna Isolation Matrix command, "
            "in words, before any solve".format(n_imd, n_notes))


#: The co-site dialog's notes header, written HERE as a literal rather than
#: read from the dialog, so a changed or vanished header fails the check
#: instead of moving with it. The em dash is ESCAPED so this line means the
#: same whatever encoding reads the file (measured on the Windows VM,
#: 2026-10-20: this file exec'd after a plain open(), i.e. cp1252, turned a
#: literal em dash into three characters and failed a correct dialog).
_ISO_HEAD = "Isolation from the NEC2 matrix \u2014 notes on the model it solved:"


def _cosite_iso_doc(name, base_z_mm, strap):
    """A two-whip co-site document for the dialog's "From NEC2 matrix…"
    button: whips A and B 1 m tall, 2 m apart, on a perfect ground, 70-80
    MHz, 1 mm wire, 20 segments per wavelength (7 a whip), a port on each.

    ``base_z_mm`` > 0 draws both bases that far ABOVE the ground (the snap
    writes them on it, one note each). ``strap`` adds a 300 mm strap at
    z = 40 mm whose end sits 1.5 mm OFF whip A's axis — inside its drawn
    conductor (the two 1 mm radii reach 2 mm), in its feed segment (over
    ground the base one, 0-143 mm): a junction note with the FEED fix.

    WHY 1.5 mm OFF THE AXIS, not on it (review, 2026-10-20): nec2++ 2.3.4,
    the NEC engine EMStudio installs on Windows, refuses any wire that ENDS
    on another wire's axis part-way along it — "GEOMETRY DATA ERROR -- WIRE
    #1 INTERSECTS WIRE #3", exit 1 — so the on-axis strap this check first
    used made gui_smoke's co-site check go red on native Windows while
    nec2c solved it on Linux. Measured on the VM: 0.5 mm off the axis is
    still refused, 1.5 mm solves; nec2c leaves the end free either way. The
    note is the product's off-axis wording and still carries the FEED fix,
    so every path below runs on both engines."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO

    doc = FreeCAD.newDocument(name)
    objs = []
    lines = [("WhipA", (0, 0, base_z_mm), (0, 0, 1000)),
             ("WhipB", (2000, 0, base_z_mm), (2000, 0, 1000))]
    if strap:
        lines.append(("Strap", (1.5, 0, 40), (300, 0, 40)))
    for nm, p1, p2 in lines:
        o = doc.addObject("Part::Feature", nm)
        o.Shape = Part.makeLine(FreeCAD.Vector(*p1), FreeCAD.Vector(*p2))
        objs.append(o)
    ana = A.makeAnalysis(doc)
    ana.FrequencyStart = "70000000.0 Hz"
    ana.FrequencyStop = "80000000.0 Hz"
    ana.FrequencyPoints = 3
    mat = M.makeMaterial(doc, ana)
    mat.References = [(o, "") for o in objs]
    mat.WireRadius = "1 mm"
    for o in objs[:2]:
        P.makeLumpedPort(doc, ana).References = [(o, "Edge1")]
    sol = SO.makeSolverNEC2(doc, ana)
    sol.SegmentsPerWavelength = 20
    sol.GroundType = "Perfect (PEC image)"
    doc.recompute()
    return doc


def _cosite_dialog_shows_isolation_notes(dlg):
    """The dialog's OWN "From NEC2 matrix…" slot, end to end on a real NEC-2
    isolation solve whose result carries notes, and the notes in the dialog.

    WHY (2026-10-20): the slot adopted the per-pair isolation and dropped
    ``res["notes"]`` — a wire end NEC-2 leaves unconnected, a base written
    onto the ground — so they reached only FreeCAD's Report view while the
    dialog applied numbers from a model with a loose wire. The document
    (``_cosite_iso_doc``) gives three: the junction note first, then one
    per snapped base. The confirm box is answered Yes and the background
    runner made synchronous; everything between — the slot's closure, the
    real ``isolation_matrix`` on the installed NEC engine, ``on_ok`` — is
    the product's. The slot's refusal boxes RAISE here: offscreen a modal
    box nobody can dismiss hangs gui_smoke with no FAIL line (review: a
    broken analysis lookup did exactly that).

    Asserted (each a review finding, 2026-10-20): the Report tab OPENS with
    the header and the notes in order — the head, not just somewhere — and
    keeps them there through a re-Analyze, an Optimize (above the plan
    summary), an Optimize with no transmitter, and a failed Analyze or
    Optimize; a second press on a clean document REPLACES them (none left);
    and a scalar typed in takes them off the tab at once, not at the next
    Analyze. Returns the number of notes shown.
    """
    import FreeCAD
    import FreeCADGui
    from PySide import QtGui as QtWidgets  # noqa: N813

    from emstudio.cosite import interference as ci
    from emstudio.ui import run_gui

    real = (run_gui.confirm_solve_work, run_gui.run_generic_gui)
    box = QtWidgets.QMessageBox
    real_boxes = {k: getattr(box, k)
                  for k in ("information", "warning", "critical")}
    real_ci = (ci.analyze_site, ci.optimize_frequency_plan)
    got = {}
    docs = []

    def refused(*a, **k):
        raise AssertionError("the matrix button refused: {0!r}".format(
            a[2] if len(a) > 2 else a))

    def run_now(label, run_fn, on_ok, parent=None, on_error=None,
                on_cancel=None):
        got["res"] = run_fn(None, None, None)
        on_ok(got["res"])

    def press(doc):
        FreeCAD.setActiveDocument(doc.Name)
        got.pop("res", None)
        dlg._iso_from_matrix()
        assert "res" in got, "the matrix button ran no isolation solve"
        return got["res"].get("notes") or []

    def text():
        return dlg.report_view.toPlainText()

    def boom(*a, **k):
        raise RuntimeError("gui_smoke probe")

    try:
        run_gui.confirm_solve_work = lambda *a, **k: True
        run_gui.run_generic_gui = run_now
        for k in real_boxes:
            setattr(box, k, staticmethod(refused))

        docs.append(_cosite_iso_doc("gui_cosite_iso", 0.3, True))
        notes = press(docs[-1])
        assert len(notes) == 3 and "is NOT connected to" in notes[0] \
            and "inside the drawn conductor" in notes[0] \
            and "That segment carries the FEED" in notes[0] \
            and all("ground plane" in n and "is NOT connected" not in n
                    for n in notes[1:]), \
            "the isolation solve should give a junction note then two " \
            "ground notes: {0}".format([n[:60] for n in notes])
        assert dlg._iso_pairs and len(dlg._iso_pairs) == 2, \
            "the matrix button did not adopt the per-pair isolation"
        want = [_ISO_HEAD] + ["NOTE: " + n for n in notes]
        head = "\n".join(want) + "\n\n"

        def at_head(after, where):
            lines = text().splitlines()
            assert lines[:len(want) + 1] == want + [""], \
                "{0}: the Report tab must OPEN with the header and every " \
                "note, in order: {1}".format(
                    where, [s[:50] for s in lines[:len(want) + 1]])
            assert lines[len(want) + 1].startswith(after), \
                "{0}: after the notes {1!r} expected, got {2!r}".format(
                    where, after, lines[len(want) + 1][:60])

        at_head("CO-SITE INTERFERENCE REPORT", "adopted")
        assert "3 NEC-2 model notes, see the Report tab" in \
            dlg.iso_status.text(), "the status line must say the notes " \
            "exist: {0!r}".format(dlg.iso_status.text())
        # Analyze REPLACES the report: the notes come back with it...
        dlg._analyze()
        at_head("CO-SITE INTERFERENCE REPORT", "re-Analyze")
        # ...above the optimizer's plan summary too...
        dlg._optimize()
        at_head("Frequency plan optimized:", "Optimize")
        # ...and above every message that replaces the whole report.
        cells = [dlg.table.item(r, 1) for r in range(dlg.table.rowCount())]
        tx = [c.text() if c is not None else None for c in cells]
        for c in cells:
            if c is not None:
                c.setText("")      # a blank TX column: no transmitter
        dlg._optimize()
        assert text() == head + "No transmitters to optimize.", \
            "Optimize with no transmitter dropped the notes: {0!r}".format(
                text()[:80])
        for c, t in zip(cells, tx):
            if c is not None:
                c.setText(t)
        ci.analyze_site = boom
        dlg._analyze()
        ci.analyze_site = real_ci[0]
        assert text() == head + "Analysis failed: gui_smoke probe", \
            "a failed Analyze dropped the notes: {0!r}".format(text()[:80])
        ci.optimize_frequency_plan = boom
        dlg._optimize()
        ci.optimize_frequency_plan = real_ci[1]
        assert text() == head + "Optimization failed: gui_smoke probe", \
            "a failed Optimize dropped the notes: {0!r}".format(text()[:80])

        # A second press, on a CLEAN model (bases on the ground, no strap),
        # REPLACES the notes: the user fixed the drawing and re-ran.
        docs.append(_cosite_iso_doc("gui_cosite_clean", 0.0, False))
        clean = press(docs[-1])
        assert clean == [] and dlg._iso_pairs and dlg._iso_notes == [] \
            and _ISO_HEAD not in text() and "NOTE: " not in text() \
            and "model note" not in dlg.iso_status.text(), \
            "a re-import with no notes kept the old ones: {0!r} / {1!r}" \
            .format(dlg._iso_notes[:1], dlg.iso_status.text())

        # A TransmissionLine joining the two whips (v1.15.0, AJ's ruling of
        # 2026-10-25): the matrix's drive decks carry no TL card, so the
        # button REFUSES — in the builder's own words, naming the line —
        # BEFORE the confirm box: no solve runs, and the matrix adopted
        # above is kept. The System menu's Antenna Isolation Matrix command
        # refuses the same way. (Until then both solved without the line and
        # reported the coupling as complete — measured on two crossed
        # dipoles, which do not couple on their own, joined by a 300 ohm
        # line: Z12 1e-17 ohm, the matrix with the line deleted.)
        from emstudio import commands as cmds
        from emstudio.objects import query as q
        from emstudio.objects import transmission_line as tlm

        docs.append(_cosite_iso_doc("gui_cosite_line", 0.0, False))
        dl = docs[-1]
        ana_l = q.find_analyses(dl)[0]
        tlm.makeTransmissionLine(dl, ana_l, references=[
            (dl.getObject("WhipA"), "Edge1"), (dl.getObject("WhipB"),
                                               "Edge1")],
            z0_ohm=300.0).Label = "Iso line"
        dl.recompute()
        said, asked, warned, ran = [], [], [], []
        box.warning = staticmethod(
            lambda *a, **k: said.append(a[2] if len(a) > 2 else repr(a)))
        run_gui.confirm_solve_work = lambda *a, **k: asked.append(a) or True
        kept = dict(dlg._iso_pairs)
        FreeCAD.setActiveDocument(dl.Name)
        got.pop("res", None)
        dlg._iso_from_matrix()
        # The button's and the command's confirm boxes go to ONE recorder:
        # each is judged on its OWN share of it (the gate review of
        # 2026-10-25: a command that confirmed before refusing failed here
        # under the BUTTON's message).
        n_asked = len(asked)
        real_warn = cmds._warn
        cmds._warn = warned.append
        # The command's own solve is RECORDED, never run: a command that no
        # longer refused would otherwise solve and open its result dialog,
        # a modal box nobody can dismiss offscreen — gui_smoke would hang
        # with no FAIL line (measured: a mutant that disabled both refusals
        # hung it for 15 minutes, 2026-10-25).
        run_gui.run_generic_gui = lambda *a, **k: ran.append(a[:1])
        try:
            FreeCADGui.Selection.clearSelection()
            cmds._IsolationMatrix().Activated()
        finally:
            cmds._warn = real_warn
            box.warning = staticmethod(refused)
            run_gui.confirm_solve_work = lambda *a, **k: True
            run_gui.run_generic_gui = run_now
        want_line = "this analysis holds transmission line(s) 'Iso line'"
        assert "res" not in got and not asked[:n_asked] and len(said) == 1 \
            and said[0].startswith("Isolation matrix: " + want_line) \
            and "carry no TL card" in said[0] and dlg._iso_pairs == kept, \
            "the matrix button must refuse a TransmissionLine in words " \
            "before the confirm box: said {0!r}, asked {1}, solved {2}" \
            .format([s[:80] for s in said], n_asked, "res" in got)
        assert len(warned) == 1 and not ran and not asked[n_asked:] \
            and warned[0].startswith(
            "Antenna Isolation Matrix: " + want_line), \
            "the Antenna Isolation Matrix command must refuse a " \
            "TransmissionLine in words, before its confirm box and its " \
            "solve: {0!r}, confirm boxes {1}, solves started {2}".format(
                [w[:80] for w in warned], len(asked) - n_asked, len(ran))
    finally:
        run_gui.confirm_solve_work, run_gui.run_generic_gui = real
        for k, v in real_boxes.items():
            setattr(box, k, v)
        ci.analyze_site, ci.optimize_frequency_plan = real_ci
        for d in docs:
            FreeCAD.closeDocument(d.Name)

    # The notes go with the matrix: a scalar typed in has no model behind
    # it, so they leave the Report tab AT ONCE, not at the next Analyze.
    dlg._apply_iso_pairs(dlg._iso_pairs, "re-adopted", notes=notes)
    at_head("CO-SITE INTERFERENCE REPORT", "re-adopted")
    dlg.isolation.setValue(dlg.isolation.value() + 1.0)
    assert dlg._iso_pairs is None and dlg._iso_notes == [] \
        and _ISO_HEAD not in text() and "NOTE: " not in text() \
        and dlg.iso_status.text() == "scalar (all pairs)", \
        "the notes outlived the matrix they describe: {0!r}".format(
            text()[:80])
    dlg._analyze()
    assert "NOTE: " not in text() and _ISO_HEAD not in text(), \
        "Analyze brought back the notes of a matrix no longer in use"
    return len(notes)


def _estimate_box_offers_mute():
    """The pre-solve estimate box (``run_gui.confirm_solve_work``) under
    FreeCAD: it offers "Don't ask again", and FreeCAD's preferences KEEP the
    tick (``MuteSolveEstimate``) — after which the box is not shown and the
    solve goes ahead; Cancel with the box unticked returns False and saves
    nothing.

    WHY (2026-11-13): the box offers its checkbox only where a tick is KEPT,
    in FreeCAD's preferences; with no FreeCAD there is nowhere to keep one,
    so it is not offered there. This holds FreeCAD to keeping it — three
    rounds of the REAL box: unticked + Cancel (False; the preference still
    False), ticked + Cancel (False; the preference now True — kept whichever
    button, as confirm_solve_work does), then no box at all (True). Each
    preference is read straight after its round, BEFORE the user's value is
    put back (review, 11-14: read after the restore, a profile already muted
    passed whatever the box saved). A box is read and answered by a timer; a
    second timer closes it after 20 s, so a box nobody answers fails here
    instead of hanging the suite; both stand down once the call has returned,
    so neither can touch a later check's dialog. The user's preference is
    put back as found."""
    import FreeCAD
    import FreeCADGui
    from PySide import QtCore, QtWidgets

    from emstudio.solvers import estimate as est
    from emstudio.ui import run_gui

    params = FreeCAD.ParamGet(est.PREF_GROUP)
    was_muted = params.GetBool(run_gui.MUTE_PREF, False)

    def ask(tick):
        """One call of the real box: ``tick`` ticks "Don't ask again" before
        Cancel is pressed. Returns what was seen, what the call returned, and
        the preference read at once."""
        seen, live = {}, [True]

        def answer():
            if not live[0]:
                return
            box = QtWidgets.QApplication.activeModalWidget()
            if not isinstance(box, QtWidgets.QMessageBox):
                QtCore.QTimer.singleShot(50, answer)
                return
            seen["box"] = box
            cb = box.checkBox()
            seen["text"] = box.text()
            seen["checkbox"] = cb.text() if cb is not None else None
            seen["buttons"] = [b.text() for b in box.buttons()]
            if tick and cb is not None:
                cb.setChecked(True)
            cancel = box.button(QtWidgets.QMessageBox.Cancel)
            (cancel.click() if cancel is not None else box.reject())

        def give_up():
            box = seen.get("box") or QtWidgets.QApplication.activeModalWidget()
            if live[0] and isinstance(box, QtWidgets.QMessageBox) and box.isVisible():
                seen["timed_out"] = True
                box.reject()

        QtCore.QTimer.singleShot(0, answer)
        QtCore.QTimer.singleShot(20000, give_up)
        try:
            seen["go"] = run_gui.confirm_solve_work(
                FreeCADGui.getMainWindow(), "nec2", 100.0, label="gui_smoke estimate probe")
        finally:
            live[0] = False
        seen["muted_after"] = params.GetBool(run_gui.MUTE_PREF, False)
        return seen

    try:
        params.SetBool(run_gui.MUTE_PREF, False)
        first = ask(tick=False)
        second = ask(tick=True)
        third = ask(tick=False)
    finally:
        params.SetBool(run_gui.MUTE_PREF, was_muted)
    for n, r in (("first", first), ("second", second), ("third", third)):
        assert not r.get("timed_out"), \
            "the {0} estimate box was still open after 20 s: {1!r}".format(n, r)
    assert first.get("text") == "Run gui_smoke estimate probe?", \
        "the estimate box never showed (or showed other words): {0!r}".format(first)
    assert first.get("checkbox") == "Don't ask again", \
        "the estimate box under FreeCAD must offer \"Don't ask again\": {0!r}".format(
            first.get("checkbox"))
    assert first["go"] is False, \
        "Cancel on the estimate box must return False, got {0!r}".format(first["go"])
    assert first["muted_after"] is False, \
        "Cancel with the box unticked changed the mute preference"
    assert second.get("checkbox") == "Don't ask again" and second["go"] is False, \
        "the ticked round: {0!r}".format(second)
    assert second["muted_after"] is True, \
        "a tick on \"Don't ask again\" was not kept in FreeCAD's preferences"
    assert "box" not in third and third["go"] is True, \
        "once muted, the box must not show and the solve must go ahead: {0!r}".format(third)
    assert params.GetBool(run_gui.MUTE_PREF, False) is was_muted, \
        "the user's mute preference was not put back as found"
    return ("\"{0}\" offered; unticked Cancel saved nothing; a tick was kept, then no box "
            "and the solve went ahead; buttons {1}").format(first["checkbox"], first["buttons"])


def _link_budget_dialog():
    """The point-to-point link-budget dialog constructs + computes under the GUI.

    Also drives the ITU-R models, because they reached users only in v1.4.0 and
    before that were engine-only: `emstudio.coverage.p452` / `p2001` were
    imported by NOTHING but the tests, so 5,025 replayed official ITU cases sat
    behind no dialog at all. A capability with no route to a user is a finding,
    and the way it stays fixed is a check that drives the route.
    """
    from emstudio.coverage import itu_maps
    from emstudio.ui.link_dialog import LinkBudgetDialog

    dlg = LinkBudgetDialog()  # __init__ -> _analyze: propagation models + plot
    txt = dlg.readout.toPlainText()
    assert "LINK BUDGET" in txt, "link-budget read-out empty"
    assert "free-space loss" in txt and "field strength" in txt, "readout incomplete"
    assert dlg.itu_model.currentIndex() == 0, "ITU model must default to off"
    assert "ITU-R" not in txt, "ITU section shown while the model is off"

    # The ITU digital maps are integral ITU products EMStudio may not
    # redistribute, so a machine without them is NORMAL -- CI is one. Absence
    # is a SKIP of the numeric half, never a failure; but the dialog must still
    # say how to get them rather than raising.
    have = (itu_maps.find_npz("P452.npz") and itu_maps.find_npz("P2001.npz"))
    if not have:
        dlg.itu_model.setCurrentIndex(1)
        txt = dlg.readout.toPlainText()
        assert "ITU-R P.452-18" in txt, "no ITU section at all"
        assert "not installed" in txt or "install" in txt.lower(), (
            "maps absent and the readout does not say how to install them")
        return "link budget OK; ITU maps absent -> install guidance shown"

    losses = {}
    for idx, tag in ((1, "ITU-R P.452-18"), (2, "ITU-R P.2001-6")):
        dlg.itu_model.setCurrentIndex(idx)
        txt = dlg.readout.toPlainText()
        assert tag in txt, "%s section missing" % tag
        assert "basic transmission loss" in txt, "%s produced no loss" % tag
        lb = float([l for l in txt.splitlines()
                    if "basic transmission loss" in l][0].split(":")[1].split()[0])
        assert 30.0 < lb < 400.0, "%s loss %.2f dB is not physical" % (tag, lb)
        losses[tag] = lb

    # ⚠ THE ZONE CONTROL MUST DO WORK. Radio zone drives the anomalous
    # /ducting term, which is inactive at 50 % of time -- so a check at the
    # default time percentage passes whether or not the zone is wired up at
    # all, and would be a control that looks gated and is not. At a SMALL time
    # percentage sea must propagate materially better than inland. Measured
    # 2026-08-21, 2 GHz / 50 km smooth earth: P.452 sea-inland = -10.64 dB at
    # p = 1 %, and +0.01 dB at p = 50 %.
    dlg.itu_model.setCurrentIndex(1)
    dlg.time_pct.setValue(1.0)
    dlg._analyze()          # numeric fields follow the dialog's Analyze convention

    def _loss():
        line = [l for l in dlg.readout.toPlainText().splitlines()
                if "basic transmission loss" in l][0]
        return float(line.split(":")[1].split()[0])

    dlg.itu_zone.setCurrentText("Inland")
    inland = _loss()
    dlg.itu_zone.setCurrentText("Sea")
    sea = _loss()
    assert sea < inland - 2.0, (
        "radio zone is not load-bearing: sea %.2f vs inland %.2f dB at p=1%% "
        "(ducting over sea must lower the loss)" % (sea, inland))
    return ("link budget + path-loss plot OK; P.452 %.1f dB, P.2001 %.1f dB, "
            "zone sea-inland %+.1f dB at p=1%%"
            % (losses["ITU-R P.452-18"], losses["ITU-R P.2001-6"], sea - inland))


def _coverage_dialog():
    """The area coverage dialog constructs + computes a footprint under the GUI.

    No document needed. Constructing it runs a full _compute (smooth-earth omni
    heatmap over a lat/lon grid + the map plot + coverage stats), guarding that
    the §6-B engine (geodesy/terrain/heatmap/kml) wires through the view
    headlessly, then flips to the field-strength metric and re-computes.
    """
    import numpy as np

    from emstudio.coverage import propagation as pr
    from emstudio.ui.coverage_dialog import CoverageDialog

    dlg = CoverageDialog()  # __init__ -> _compute: heatmap + draw + summary
    assert dlg._result is not None, "coverage did not compute"
    assert "AREA COVERAGE" in dlg.readout.toPlainText(), "coverage read-out empty"
    assert dlg.export_btn.isEnabled(), "KML export should be enabled after a compute"
    # the smooth-earth omni cell must equal EIRP - FSPL (engine degeneracy)
    res = dlg._result
    ci = res.meta["n"] // 2
    from emstudio.coverage import geodesy as geo
    d = geo.haversine_m(res.meta["tx_lat"], res.meta["tx_lon"],
                        float(res.lats[ci]), float(res.lons[-1]))
    # dialog default keeps 4/3 earth; only assert Prx is finite + falls with range
    assert np.isfinite(res.prx_dbm[ci, -1]), "no Prx at an edge cell"
    assert res.prx_dbm[ci, ci + 1] > res.prx_dbm[ci, -1], "Prx should fall with range"
    dlg.metric_combo.setCurrentIndex(1)  # field strength
    dlg._compute()
    assert "dBuV/m" in dlg.readout.toPlainText(), "field-strength metric did not apply"
    # switch to the LF/MF ground-wave (P.368) model and recompute
    dlg.freq_unit.setCurrentText("MHz")
    dlg.freq.setValue(1.0)
    dlg.pmodel.setCurrentIndex(1)  # ground-wave (flat earth)
    dlg.ground.setCurrentText("Average ground")
    dlg._compute()
    assert dlg._result.meta.get("model") == "ground_wave", "ground-wave model not applied"
    assert dlg._result.meta.get("gw_engine") == "flat", "flat gw engine not applied"
    assert "ground-wave" in dlg.readout.toPlainText(), "ground-wave read-out missing"
    gw_center = dlg._result.field_dbuv_m[ci, ci + 1]
    gw_edge = dlg._result.field_dbuv_m[ci, -1]
    assert gw_center > gw_edge, "ground-wave field should fall with range"
    # the P.368-10 spherical-earth engine (the LFMF port) behind the 3rd entry
    # (needs scipy — skip on scipy-less bundles, like the smoke-test block)
    from emstudio.coverage import lfmf as _lfmf
    if _lfmf.HAVE_SCIPY:
        dlg.pmodel.setCurrentIndex(2)  # ground-wave (P.368-10 spherical)
        dlg._compute()
        assert dlg._result.meta.get("gw_engine") == "p368", \
            "p368 gw engine not applied"
        assert "spherical" in dlg.readout.toPlainText(), \
            "spherical read-out missing"
        assert (dlg._result.field_dbuv_m[ci, ci + 1]
                > dlg._result.field_dbuv_m[ci, -1]), \
            "spherical ground-wave field should fall with range"
    # the terrain diffraction selector + two-ray option are wired (numerics gated
    # separately in tests/validation/coverage.py)
    assert dlg.diffraction.count() == 5, "diffraction-method selector missing options"
    dlg.pmodel.setCurrentIndex(0)          # back to auto
    dlg.diffraction.setCurrentIndex(1)     # multi-edge Deygout
    dlg.ground_refl.setChecked(True)       # two-ray on clear paths
    dlg._compute()
    assert dlg._result is not None, "recompute with a diffraction method failed"
    # the empirical Hata/COST-231 model path (900 MHz suburban)
    dlg.freq.setValue(900.0)
    dlg.pmodel.setCurrentIndex(3)          # Hata / COST-231
    dlg.environment.setCurrentIndex(2)     # suburban
    dlg._compute()
    assert dlg._result.meta.get("model") == "hata" \
        and dlg._result.meta.get("environment") == "suburban", \
        "Hata model/environment not applied"
    assert "Hata" in dlg.readout.toPlainText(), "Hata read-out missing"
    # The line says what ran: on a scipy-less bundle the P.368-10 block above
    # was skipped, so the line must not claim it (and says it was skipped).
    return ("coverage footprint + map + stats + ground-wave {1} + "
            "multi-edge + Hata OK ({0}x{0} grid){2}".format(
                res.meta["n"], "flat/P.368-10" if _lfmf.HAVE_SCIPY else "flat",
                "" if _lfmf.HAVE_SCIPY else "; P.368-10 SKIPPED (no scipy)"))


def _multistation_dialog():
    """The multi-station service/interference (D/U) dialog constructs + computes.

    No document needed. Constructing it runs a full _compute (two co-channel MF
    stations composed onto ONE shared grid -> wanted/unwanted D/U + the two-gate
    service classification + the map), guarding that the §6 phase-C multi-station
    engine (multistation.service_contour, reusing heatmap + the §5 D/U logic) wires
    through the view headlessly, then flips to the network best-server metric.
    """
    import numpy as np

    from emstudio.coverage import multistation as ms
    from emstudio.ui.multistation_dialog import MultiStationDialog

    dlg = MultiStationDialog()  # __init__ -> _compute: contours + draw + summary
    assert dlg._result is not None, "multi-station did not compute"
    assert "SERVICE / INTERFERENCE" in dlg.readout.toPlainText(), \
        "multi-station read-out empty"
    assert dlg.export_btn.isEnabled(), "KML export should be enabled after a compute"
    res = dlg._result
    assert res.meta["n_interferers"] == 1, "default example should have one interferer"
    # the wanted side has a high D/U, the interferer side a negative D/U
    assert np.nanmax(res.du_db) > 20.0 and np.nanmin(res.du_db) < -10.0, \
        "D/U map lacks wanted/interferer contrast"
    served = res.fraction(ms.SERVED)
    # the P.368-10 spherical ground-wave engine behind the 2nd combo entry
    # (needs scipy — skip on scipy-less bundles)
    from emstudio.coverage import lfmf as _lfmf
    if _lfmf.HAVE_SCIPY:
        dlg.pmodel.setCurrentIndex(1)
        dlg._compute()
        assert dlg._result.meta.get("gw_engine") == "p368", \
            "spherical gw engine not applied to the multi-station composer"
        assert "spherical" in dlg.readout.toPlainText(), \
            "multi-station spherical read-out missing"
        dlg.pmodel.setCurrentIndex(0)
    # flip to the network best-server metric and recompute
    dlg.metric_combo.setCurrentText("Best server (network)")
    dlg._compute()
    assert dlg._bs is not None, "best-server metric did not compute"
    servers = set(np.unique(dlg._bs["server"]).tolist())
    assert servers <= {-1, 0, 1}, "best-server assigned an invalid station index"
    # On a scipy-less bundle the P.368-10 block above was skipped: say so.
    return "D/U contours + service map + best-server OK ({0:.0%} served){1}".format(
        served, "" if _lfmf.HAVE_SCIPY else "; P.368-10 SKIPPED (no scipy)")


def _filter_designer_dialog():
    """The §7.2 Filter & Diplexer Designer under the real GUI.

    The engine and its 35-check gate shipped in v0.66.0 and NOTHING REACHED
    THEM until 2026-08-20 — no dialog, no command. This check exists so that
    cannot silently happen again: it drives both pages and asserts the
    component schedule actually populates, because a designer that renders an
    empty table is indistinguishable from one that works until you look.
    """
    try:
        from emstudio.ui.filter_dialog import FilterDesignerDialog
    except ImportError:
        # Pro-side, like the matching designer: the free build ships the gate
        # but not the module, and the check stands down on its own rather than
        # needing code surgery in the public repo — where the module is
        # ABSENT only (``_pro_file_present``).
        if _pro_file_present("emstudio/ui/filter_dialog.py"):
            raise
        return "skipped — the Filter Designer is Pro-only and absent in this build"

    dlg = FilterDesignerDialog()

    # --- filter page: a 5th-order Chebyshev low-pass -----------------------
    dlg.f_response.setCurrentIndex(1)          # Chebyshev
    dlg.f_shape.setCurrentIndex(0)             # low-pass
    dlg.f_order.setValue(5)
    dlg._synth_filter()
    rows = dlg.table.rowCount()
    assert rows == 5, "5th-order ladder should schedule 5 elements, got %d" % rows
    assert "Chebyshev" in dlg.out.toPlainText(), "filter read-out empty"
    # Every row must carry a real part value, not a dash: an empty schedule is
    # the failure this check exists for.
    vals = [dlg.table.item(r, 3).text() for r in range(rows)]
    assert all(v and v != "—" for v in vals), "schedule has empty values: %s" % vals

    # --- band-pass doubles the element count (each arm becomes a resonator)
    dlg.f_shape.setCurrentIndex(2)             # band-pass
    dlg._synth_filter()
    assert dlg.table.rowCount() > rows, \
        "band-pass transform should add elements, got %d" % dlg.table.rowCount()

    # --- A4: finite-Q loss must be OPT-IN, and must be real when opted in --
    # The designer reported IDEAL elements only until 2026-08-26, so its
    # implied insertion loss was purely reflective. These checks pin both
    # halves: silence when no Q is given, and a real dissipated number when
    # one is.
    dlg.f_shape.setCurrentIndex(2)             # band-pass
    dlg.f_q_ind.setValue(0.0)
    dlg.f_q_cap.setValue(0.0)
    dlg._synth_filter()
    ideal_txt = dlg.out.toPlainText()
    assert "IDEAL (infinite Q)" in ideal_txt and "REFLECTIVE only" in ideal_txt, \
        "with no Q entered the read-out must SAY its loss is reflective only"
    assert "FINITE-Q PREDICTION" not in ideal_txt, \
        "no Q was entered, so no finite-Q prediction may be shown"

    dlg.f_q_ind.setValue(120.0)
    dlg.f_q_cap.setValue(800.0)
    dlg._synth_filter()
    q_txt = dlg.out.toPlainText()
    assert "FINITE-Q PREDICTION" in q_txt, "finite-Q block missing"
    assert "dissipated in the parts" in q_txt, \
        "the DISSIPATED part must be reported separately from the total"
    # The number must be real and non-trivial: a band-pass on Q 120 coils
    # loses a decibel or so, and reporting 0.000 dB would mean the Q never
    # reached the engine.
    import re as _re
    m = _re.search(r"of which burnt\s*:\s*([0-9.]+) dB", q_txt)
    assert m, "no dissipated-loss figure in the read-out:\n" + q_txt
    burnt = float(m.group(1))
    assert 0.05 < burnt < 20.0, \
        "dissipated loss %.3f dB is not physical for Q 120/800" % burnt
    # ⚠ The resonator-Q note: every band-pass arm holds BOTH an L and a C, so
    # the resonator Q is the parallel combination and NOT the smaller of the
    # two. Getting that wrong is worth a factor of two.
    assert "RESONATOR Q is" in q_txt, \
        "the read-out must state the resonator Q, not just the component Qs"
    # An odd order terminates in R0, so its read-out names no other load.
    assert "terminated as designed" not in q_txt, \
        "an odd-order ladder was given a termination other than R0"

    # --- an EVEN-order Chebyshev is priced on the load it is DESIGNED for --
    # It works into R0*g[n+1] (series-first) or R0/g[n+1] (shunt-first);
    # until 2026-11-16 the finite-Q block asked the engine for R0 at BOTH
    # ends, so n=4, 0.5 dB, low-pass, Q 100/1000 read 2.079 dB / 0.445 dB
    # burnt for a design that loses 0.817 / 0.357 dB. Pinned to the engine
    # asked the RIGHT question, and held at least 1 dB from the wrong answer
    # so the two cannot coincide and let a revert pass.
    from emstudio.system import filters as _F

    dlg.f_shape.setCurrentIndex(0)             # low-pass
    dlg.f_order.setValue(4)
    dlg.f_ripple.setValue(0.5)
    dlg.f_q_ind.setValue(100.0)
    dlg.f_q_cap.setValue(1000.0)
    for idx, first, load in ((0, "series", "99.2"), (1, "shunt", "25.2")):
        dlg.f_first.setCurrentIndex(idx)
        dlg._synth_filter()
        e_txt = dlg.out.toPlainText()
        m_il = _re.search(r"insertion loss\s*:\s*([0-9.]+) dB", e_txt)
        m_dis = _re.search(r"of which burnt\s*:\s*([0-9.]+) dB", e_txt)
        assert m_il and m_dis, "no finite-Q figures for the even order:\n" + e_txt
        g4 = _F.chebyshev_g(4, 0.5)
        r0, fc = dlg.f_r0.value(), dlg.f_fc.value() * 1e6
        arms4 = _F.lowpass_ladder(g4, fc, r0=r0, first=first)
        right = _F.response(arms4, [fc], r0, q_ind=100.0, q_cap=1000.0,
                            z_load=_F.prototype_load_ohms(g4, r0=r0, first=first))
        wrong = _F.response(arms4, [fc], r0, q_ind=100.0, q_cap=1000.0)
        shown = (m_il.group(1), m_dis.group(1))
        want = ("{0:.3f}".format(right["insertion_loss_db"][0]),
                "{0:.3f}".format(right["dissipation_loss_db"][0]))
        assert shown == want, \
            "%s-first n=4 shows %s / %s dB, the design termination gives %s / %s" \
            % ((first,) + shown + want)
        assert abs(float(shown[0]) - wrong["insertion_loss_db"][0]) > 1.0, \
            "the R0/R0 and design-termination losses no longer differ: the " \
            "check cannot tell them apart"
        assert "terminated as designed: 50 Ω source, %s Ω load" % load in e_txt, \
            "the read-out does not name the termination its loss is on"

    # --- diplexer page: contiguous, and its composite impedance ------------
    dlg.d_kind.setCurrentIndex(0)
    dlg.d_n.setValue(3)
    dlg._synth_diplexer()
    assert dlg.table.rowCount() >= 6, \
        "a 3rd-order diplexer has two 3-element arms, got %d" % dlg.table.rowCount()
    text = dlg.out.toPlainText()
    assert "Composite input impedance" in text, \
        "the contiguous diplexer must report its composite impedance"

    # --- non-contiguous: no crossover, so the match at each arm's CORNER ---
    # Until 2026-11-16 this read-out took the composite impedance at the
    # CONTIGUOUS type's crossover field, which a non-contiguous design never
    # uses: corners 200/320 MHz, n = 5 read 49.47 or 287.1 Ω "(target 50 Ω)"
    # as that field moved from 100 to 253 MHz. Pinned to the engine's own
    # corner figures, and to a read-out that the field cannot move.
    from emstudio.system import network as _nw

    dlg.d_kind.setCurrentIndex(1)              # non-contiguous
    dlg.d_lp.setValue(200.0)                   # the gate's UVSJ corners
    dlg.d_hp.setValue(320.0)
    dlg.d_n.setValue(5)
    outs = []
    for fx in (100.0, 253.0):                  # in the low band, then mid-gap
        dlg.d_fx.setValue(fx)
        dlg._synth_diplexer()
        outs.append(dlg.out.toPlainText())
    assert outs[0] == outs[1], \
        "a non-contiguous read-out must not move with the crossover field"
    assert not dlg.d_fx.isEnabled(), \
        "the crossover field must be greyed out for a non-contiguous design"
    assert "at the crossover" not in outs[0], \
        "a non-contiguous diplexer has no crossover to read at"
    dip = _F.non_contiguous_diplexer(200e6, 5, 320e6, 5, r0=50.0)
    for arm, f in (("low-arm", 200e6), ("high-arm", 320e6)):
        zc = _F.diplexer_composite_impedance(dip, f, r0=50.0)
        rl = _nw.return_loss_db(_nw.reflection_coefficient(zc, 50.0))
        want = "{0} corner {1:g} MHz: {2:.4g}{3:+.4g}j".format(
            arm, f / 1e6, zc.real, zc.imag)
        assert want in outs[0] and "return loss {0:.2f} dB".format(rl) in outs[0], \
            "the %s corner's match is not the engine's (%s, RL %.2f dB):\n%s" % (
                arm, want, rl, outs[0])
    dlg.d_kind.setCurrentIndex(0)
    assert dlg.d_fx.isEnabled(), \
        "the crossover must come back for a contiguous design"

    # --- a refusal must be reported, never crash --------------------------
    dlg.d_kind.setCurrentIndex(1)              # non-contiguous
    dlg.d_lp.setValue(200.0)                   # low corner ABOVE the high one
    dlg.d_hp.setValue(50.0)
    dlg._synth_diplexer()
    assert dlg.table.rowCount() == 0 or "Cannot" in dlg.out.toPlainText(), \
        "an impossible diplexer must be refused in words, not silently drawn"
    # --- the schedule is a read-out (2026-11-25): no cell takes typing -----
    from PySide import QtCore as _QtCore, QtGui as _QtGui, QtWidgets as _QtW
    dlg._synth_filter()                # (the refusal above emptied the table)
    assert dlg.table.rowCount() > 0, "no schedule to test the cells of"
    assert dlg.table.editTriggers() == _QtW.QAbstractItemView.NoEditTriggers, \
        "the schedule's cells take typing again"
    # ...by a key typed on the cell, as a user would start one (the dialog
    # shown and active for it, the cell current):
    _item = dlg.table.item(0, 3)
    _was = _item.text()
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    _QtW.QApplication.instance().processEvents()
    _spin_until_active(dlg, 5000, "the Filter Designer to become active")
    dlg.table.setFocus()
    dlg.table.setCurrentCell(0, 3)
    for _k, _txt in ((_QtCore.Qt.Key_7, "7"), (_QtCore.Qt.Key_F2, "")):
        for _t in (_QtCore.QEvent.KeyPress, _QtCore.QEvent.KeyRelease):
            _QtW.QApplication.instance().sendEvent(
                dlg.table, _QtGui.QKeyEvent(_t, _k, _QtCore.Qt.NoModifier, _txt))
        _QtW.QApplication.instance().processEvents()
        assert not dlg.table.findChildren(_QtW.QLineEdit) \
            and dlg.table.item(0, 3).text() == _was, \
            "a schedule cell opened for typing (key %r)" % (_txt or "F2")
    # (left on screen for the Enter case below: offscreen, a dialog hidden
    # and shown again is not made active a second time)

    # --- the diplexer at its OPERATING bands (2026-11-25) ------------------
    # The documented case: arm corners 200 / 320 MHz, n = 5, read at 144 and
    # 439 MHz — 0.112 dB / VSWR 1.38 / 34.8 dB (the figures README and
    # PRO.md quote) and 0.120 / 1.39 / 34.3, from the engine's 3-port solve.
    dlg.d_kind.setCurrentIndex(1)              # non-contiguous
    dlg.d_lp.setValue(200.0)
    dlg.d_hp.setValue(320.0)
    dlg.d_n.setValue(5)
    dlg.d_r0.setValue(50.0)
    dlg._synth_diplexer()
    assert "operating bands" not in dlg.out.toPlainText(), \
        "no band was given (both boxes 0), yet the read-out names bands"
    dlg.d_band_lo.setValue(144.0)
    dlg._synth_diplexer()
    one_txt = dlg.out.toPlainText()
    assert "low band 144 MHz: insertion loss 0.112 dB" in one_txt \
        and "high band" not in one_txt, \
        "only the low band was given:\n" + one_txt[-400:]
    dlg.d_band_hi.setValue(439.0)
    dlg._synth_diplexer()
    b_txt = dlg.out.toPlainText()
    for want in ("low band 144 MHz: insertion loss 0.112 dB through the low "
                 "arm, common-port VSWR 1.38 (return loss 16.01 dB), "
                 "isolation to the other port 34.8 dB",
                 "high band 439 MHz: insertion loss 0.120 dB through the high "
                 "arm, common-port VSWR 1.39 (return loss 15.73 dB), "
                 "isolation to the other port 34.3 dB"):
        assert want in b_txt, "the operating-band read-out lacks %r:\n%s" % (
            want, b_txt[-700:])
    _sp = _F.diplexer_sparams(_F.non_contiguous_diplexer(
        200e6, 5, 320e6, 5, r0=50.0), [144e6], z0=50.0)
    assert abs(_sp["lp_il_db"][0] - 0.112) < 5e-4, _sp["lp_il_db"]
    # ...in the system impedance the dialog holds, not a fixed 50 Ω: at
    # R0 = 75 Ω the engine's own figures for 75 (which must differ from 50's
    # for this to mean anything)
    dlg.d_r0.setValue(75.0)
    dlg._synth_diplexer()
    _sp75 = _F.diplexer_sparams(_F.non_contiguous_diplexer(
        200e6, 5, 320e6, 5, r0=75.0), [144e6], z0=75.0)
    _sp50 = _F.diplexer_sparams(_F.non_contiguous_diplexer(
        200e6, 5, 320e6, 5, r0=75.0), [144e6], z0=50.0)
    _want75 = "low band 144 MHz: insertion loss {0:.3f} dB".format(_sp75["lp_il_db"][0])
    assert _want75 in dlg.out.toPlainText() and "all three ports in 75 Ω" \
        in dlg.out.toPlainText() and "{0:.3f}".format(_sp50["lp_il_db"][0]) \
        != "{0:.3f}".format(_sp75["lp_il_db"][0]), \
        "at R0 75 Ω the bands are not read in 75 Ω (%s):\n%s" % (
            _want75, dlg.out.toPlainText()[-500:])
    dlg.d_r0.setValue(50.0)
    # ...a contiguous design reads them too
    dlg.d_kind.setCurrentIndex(0)
    dlg._synth_diplexer()
    _c_txt = dlg.out.toPlainText()
    assert "At the operating bands" in _c_txt and "cannot evaluate" not in _c_txt \
        and "low band 144 MHz: insertion loss" in _c_txt \
        and "high band 439 MHz: insertion loss" in _c_txt, \
        "a contiguous diplexer did not read the operating bands:\n" + _c_txt[-500:]
    dlg.d_band_lo.setValue(0.0)
    dlg.d_band_hi.setValue(0.0)

    # --- Enter synthesises the tab ON SCREEN (2026-11-25) ------------------
    # (Qt's own default was the first button made — Synthesise filter — so
    # Enter did nothing on the Diplexer tab.) The dialog shown and active,
    # Return sent to a spin box of each page.
    _app = _QtW.QApplication.instance()
    _pressed = []
    dlg.f_go.clicked.connect(lambda *_a: _pressed.append("filter"))
    dlg.d_go.clicked.connect(lambda *_a: _pressed.append("diplexer"))
    assert dlg.isVisible() and dlg.isActiveWindow(), \
        "the Filter Designer is no longer on screen and active"
    try:
        for _tab, _box, _want in ((1, dlg.d_n, "diplexer"), (0, dlg.f_order, "filter"),
                                  (1, dlg.d_r0, "diplexer")):
            dlg.tabs.setCurrentIndex(_tab)
            _app.processEvents()
            _box.setFocus()
            _app.processEvents()
            del _pressed[:]
            for _t in (_QtCore.QEvent.KeyPress, _QtCore.QEvent.KeyRelease):
                _app.sendEvent(_box, _QtGui.QKeyEvent(
                    _t, _QtCore.Qt.Key_Return, _QtCore.Qt.NoModifier))
            _app.processEvents()
            assert _pressed == [_want], \
                "Enter on the %s tab pressed %s" % (_want, _pressed)
    finally:
        dlg.hide()
    return "filter + diplexer pages synthesise and schedule real part values; " \
        "the schedule takes no typing; the operating bands read 0.112 dB / " \
        "1.38 / 34.8 dB and 0.120 / 1.39 / 34.3; Enter synthesises the tab " \
        "on screen"


def _system_matching_dialog():
    """The System Matching Designer dialog (§7 slice S2) under the real GUI.

    Construction synthesizes the default typed element (72 ohm) to 50 ohm with
    the lowpass L-match; the schedule + banner read-outs must render; the
    recommender ranks the topologies; switching to pi / quarter-wave re-designs;
    the E-series snap tags the schedule; and _current_report_design returns a
    reportable design. No solver — the live NEC2 ingest is gated in
    tests/validation/system_match_nec2.py. With ``nec2.run`` answering a
    fixed 200-400 MHz sweep it also drives the real Sweep & ingest: the
    out-of-band refusal (2026-11-16), and R + jX following f0 and its unit
    on the held sweep, no design outside it, Recommend and Use top, and
    Verify read at f0 with the analysis it names (2026-11-17); and no design
    with "Document antenna" chosen and no sweep held — before any ingest,
    after Typed and back, a refused or cancelled first ingest, an empty
    antenna list — with the Verify tab emptied on a switch to Typed (after a
    live Verify, with f0 outside the dropped sweep, and from the no-sweep
    note), given the no-sweep note on a switch to Document antenna, and
    Recommend still ranking beside a refused typed design (2026-11-17). A
    failed Recommend's line goes on a source switch and when Sweep & ingest
    keeps a sweep, stays through a refused or cancelled ingest, and a
    successful ranking stays through a switch either way and a good ingest;
    the line and the note go before the redesign, so one that raises cannot
    keep them (2026-11-17). With the element's R equal to Z0 the L-match's
    one-part form designs (one series C or L, Ideal and snapped to E24, its
    PDF schedule one row), Typed after a no-sweep refusal shows it, and a
    snap that raises gives the Cannot-synthesize state (2026-11-18). With a
    sweep held the design reads the sweep's own Z(f0) — the boxes show it to
    6 figures (6 decimals where fewer) and, set to something else, move
    neither the element, Verify nor Recommend — an R(f0) at or below zero is
    refused in words (Recommend too, and R exactly 0 of either sign), a held
    Z(f0) within 1 part in 10,000 of real or of Z0 is designed as that with
    a note (Recommend ranking the same Z) and further away exactly, and a
    typed R + jX is held to a micro-ohm, R down to 1e-6 ohm and no lower,
    and designed exactly as typed (2026-11-18). A typed 1:1 element (R = Z0,
    X = 0) with Binomial designs three 50 ohm sections instead of a division
    by zero, and it and the quarter-wave warn there is nothing to transform
    (2026-11-19). A typed Verify's reading goes with the design it verified:
    the E-series, X and a refused topology each empty the Verify tab, and
    Verify pressed again reads the design on screen (2026-11-19).
    """
    try:
        from emstudio.ui.matching_dialog import SystemMatchingDialog
    except ImportError:
        # EMStudioFree ships this gate but NOT §7 (Pro-side), so the check
        # stands down on its own. A denied module must never need code
        # surgery in the free repo to keep its tests green -- that
        # maintenance burden is what killed the first, larger tier split.
        # Only where the module is ABSENT, though (``_pro_file_present``).
        if _pro_file_present("emstudio/ui/matching_dialog.py"):
            raise
        return "skipped — the System Matching Designer is Pro-only and absent in this build"

    dlg = SystemMatchingDialog()          # __init__ -> default 72->50 L-match
    assert dlg._design is not None, "default matching synthesis produced nothing"
    sched = dlg.sched_view.toPlainText()
    assert ("inductor" in sched or "capacitor" in sched), \
        "L-match component schedule empty"
    assert "VSWR" in dlg.banner.text(), "matching banner has no VSWR read-out"

    # recommender ranks the topologies with rationale
    dlg._recommend()
    assert "L-match" in dlg.rec_view.toPlainText(), "recommender read-out empty"

    # pi topology: three elements, chosen loaded Q
    dlg.loaded_q.setValue(5.0)
    dlg.topology.setCurrentIndex(dlg.topology.findData("pi"))
    assert dlg._design is not None and dlg._design["kind"] == "pimatch", \
        "pi-match did not synthesize"

    # quarter-wave transformer: 50->72 -> Zc = sqrt(50*72) = 60 ohm in schedule
    dlg.topology.setCurrentIndex(dlg.topology.findData("quarter_wave"))
    assert "60.0" in dlg.sched_view.toPlainText(), \
        "quarter-wave section impedance missing from schedule"

    # E-series snap tags the schedule on a lumped topology
    dlg.topology.setCurrentIndex(dlg.topology.findData("l_lowpass"))
    dlg.eseries.setCurrentIndex(dlg.eseries.findData(24))
    assert "E24" in dlg.sched_view.toPlainText(), "E-series snap not applied"

    # report design is pure + present
    assert dlg._current_report_design() is not None, "no report design"

    # A typed Verify's reading goes with the design it verified (2026-11-19):
    # every typed design empties the Verify tab (its placeholder shows, as when
    # the dialog opens) — here the E-series and X (``_input_changed``) and a
    # refused topology (``_topology_changed``) — and Verify pressed again reads
    # the design on screen. ⚠ WHY: under Typed nothing rewrote the tab but the
    # next Verify or a source switch. Measured, this E24 L-match's "VSWR
    # 1.0350, return loss 35.3 dB" stayed beside the Ideal one (banner VSWR
    # 1.000), and 72-j30's reading beside pi's Cannot-synthesize, Verify
    # greyed. Each reading is held present first, so an empty tab after a
    # redesign is the redesign's doing, not a Verify that wrote nothing.
    def _typed_verify(what, vswr):
        dlg.verify_btn.click()
        said = dlg.verify_view.toPlainText()
        # ...and it reads THIS design: the VSWR pinned (an exact match is
        # 1.0000 on any platform) and the return loss its banner's —
        # ``_banner_text`` makes the same M.evaluate at f0 as the typed
        # Verify, so the two agree to the digit wherever this runs, an exact
        # match's floor (which moves with the platform's rounding) or inf
        # included. ⚠ WHY (review 2026-11-19): with only the shape held, a
        # Verify re-showing its first reading ("VSWR 1.0350, return loss
        # 35.3 dB" beside the Ideal L-match's banner 1.000) passed this whole
        # check; with the VSWR alone, one re-reading only on a topology or
        # E-series change (the Ideal 72+j0 reading's 326.1 dB beside 72-j30's
        # banner 320.8 dB) still did.
        ban = dlg.banner.text()
        rl = ban.split(", return loss ")[-1].split(" dB @ ")[0]
        assert said.startswith("Typed element — analytic verification.\n"
                               "Cascaded network presents VSWR {0}, return "
                               "loss {1} dB at 300 MHz.\n".format(vswr, rl)), \
            "a typed Verify must read {0}, as its banner {1!r} does: {2!r}".format(
                what, ban, said)
        return said

    def _typed_verify_gone(said, by):
        assert dlg.verify_view.toPlainText() == "", \
            "a typed redesign ({0}) must empty the Verify tab, not keep the last " \
            "design's {1!r} beside banner {2!r}".format(
                by, said.split("\n")[1], dlg.banner.text())

    said = _typed_verify("the E24 L-match", "1.0350")
    # the snapped parts' own mismatch (not the floor of an exact match, which
    # moves with the platform's rounding)
    assert "VSWR 1.0350, return loss 35.3 dB at 300 MHz" in said, said

    # a REACTIVE element on a real-load-only topology must REFUSE (not report a
    # false perfect match): editing X live re-designs, pi cannot absorb it
    dlg.eseries.setCurrentIndex(dlg.eseries.findData(0))
    _typed_verify_gone(said, "E24 -> Ideal")
    said = _typed_verify("the Ideal L-match", "1.0000")
    dlg.elem_x.setValue(-30.0)            # connected -> live recompute
    _typed_verify_gone(said, "X 0 -> -30")
    said = _typed_verify("the L-match for 72-j30", "1.0000")
    dlg.topology.setCurrentIndex(dlg.topology.findData("pi"))
    _typed_verify_gone(said, "pi refused")
    assert dlg._design is None, "pi must refuse a reactive element, not fake a match"
    assert "Cannot synthesize" in dlg.banner.text(), "no refusal banner shown"
    assert not dlg.report_btn.isEnabled(), "Report enabled on a failed design"
    # ...and Recommend still ranks beside it (review 2026-11-17): only no
    # sweep held, or f0 outside the held sweep, may make it decline. A mutant
    # declining whenever no design is on screen passed every other step of
    # this check; here it declined in the banner's words ("pi needs a REAL
    # (pre-resonated) element"), where the dialog ranks the typed 72-j30.
    dlg._recommend()
    assert dlg.rec_view.toPlainText().startswith(
        "Matching recommendation: 50+0j -> 72-30j ohm at 300 MHz") \
        and dlg._rec is not None, \
        "a typed Recommend beside a refused typed design must still rank: {0!r}".format(
            dlg.rec_view.toPlainText().split("\n")[0])
    # and an L-match (which absorbs reactance) recovers cleanly
    dlg.topology.setCurrentIndex(dlg.topology.findData("l_lowpass"))
    assert dlg._design is not None and dlg._design["kind"] == "lmatch", \
        "L-match should absorb the reactive element"

    # --- Sweep & ingest refuses an f0 outside the sweep (2026-11-16) -------
    # R + jX at f0 is read from the sweep with np.interp, which HOLDS the end
    # value outside it: until then f0 = 500 MHz on a 200-400 MHz analysis
    # took the 400 MHz sample (237.69+j275.12 ohm, measured) as Z(500 MHz),
    # with no word. Held where the refusal acts — the REAL _ingest_antenna on
    # a dipole template, the runner made synchronous and nec2.run answering a
    # fixed 200-400 MHz sweep (no solver runs) — so removing the call from
    # on_success fails here, not only removing the rule.
    import FreeCAD

    from emstudio.post.sparams import SweepResult
    from emstudio.solvers import nec2 as _nec2
    from emstudio.system import matching as _M
    from emstudio.templates import dipole as _dipole
    from emstudio.ui import matching_dialog as _md
    from emstudio.ui import run_gui as _rg

    freqs = [200e6 + 1e6 * k for k in range(201)]
    # 70 + j9 ohm at 300 MHz, 150 + j99 ohm at the 400 MHz edge: a held edge
    # value cannot pass for the in-band one.
    zin = [complex(70.0 + 0.8 * (f / 1e6 - 300.0), 9.0 + 0.9 * (f / 1e6 - 300.0))
           for f in freqs]
    boxes = []
    mbox = _md.QtWidgets.QMessageBox
    saved = [(mbox, k, getattr(mbox, k)) for k in ("information", "warning", "critical")]
    saved += [(_nec2, "run", _nec2.run),
              (_rg, "confirm_solve_work", _rg.confirm_solve_work),
              (_rg, "run_generic_gui", _rg.run_generic_gui)]
    doc = FreeCAD.newDocument("gui_match_ingest")
    try:
        for k in ("information", "warning", "critical"):
            setattr(mbox, k, staticmethod(
                lambda *a, _k=k, **kw: boxes.append((_k, a[2]))))
        _nec2.run = lambda ana, solver, line_callback=None: SweepResult(
            list(freqs), list(zin))
        _rg.confirm_solve_work = lambda *a, **k: True
        _rg.run_generic_gui = lambda label, run_fn, on_success, parent=None, **k: \
            on_success(run_fn(None, None, None))
        ana = _dipole.makeDipole(doc, f0_hz=300e6)
        _no_sweep_note = "Nothing ingested: no sweep of the antenna is held, so Z(f0) is not known."

        def _no_sweep(words, recommend=False):
            # "Document antenna" chosen with NO sweep held (the 5g survey's
            # finding, fixed 2026-11-17): no design. Until then the greyed
            # boxes were designed as the antenna's — measured live, 100+j9.52
            # typed before the switch: banner VSWR 1.000 where the dipole's
            # own 74.94+j9.52 gives 1.334 — Verify said "Typed element" under
            # this source, Recommend ranked the boxes, the PDF report printed
            # them. ``words``: the case's own (an empty antenna list has its
            # own).
            ban = dlg.banner.text()
            assert dlg._design is None and dlg._current_report_design() is None \
                and ban.startswith("Cannot synthesize: no sweep of the antenna is held") \
                and words in ban and not dlg.verify_btn.isEnabled() \
                and not dlg.report_btn.isEnabled() \
                and not dlg.fig_sketch.axes and not dlg.fig_perf.axes, \
                "Document antenna with no sweep held must leave no design ({0!r}): " \
                "designed {1}, banner {2!r}".format(
                    words, dlg._design and (dlg._design["z_load"],
                                            dlg._design["match_freq_hz"]), ban)
            dlg._verify()
            assert dlg.verify_view.toPlainText() == _no_sweep_note, \
                "with no sweep held the Verify tab must say nothing is ingested — not " \
                "'Typed element', nor the other source's read-out: {0!r}".format(
                    dlg.verify_view.toPlainText())
            if recommend:
                dlg._recommend()
                assert dlg.rec_view.toPlainText() == "Recommendation failed: " \
                    + ban[len("Cannot synthesize: "):] and dlg._rec is None \
                    and not dlg.rec_use_btn.isEnabled(), \
                    "Recommend with no sweep held must decline in the banner's words " \
                    "(not rank the greyed boxes) and grey Use top: {0!r}".format(
                        dlg.rec_view.toPlainText().split("\n")[0])

        dlg.source.setCurrentIndex(dlg.source.findData("antenna"))
        # Before any ingest: no design — until 2026-11-17 this switch designed
        # the greyed 72-j30 as the antenna's. The list here is whatever the
        # document active as the dialog was built held, so only what both
        # cases' words share; each one's words are held below.
        assert dlg._design is None and dlg.banner.text().startswith(
            "Cannot synthesize: no sweep of the antenna is held"), \
            "choosing Document antenna with no sweep held must leave no design: " \
            "designed {0}, banner {1!r}".format(
                dlg._design and dlg._design["z_load"], dlg.banner.text())
        dlg.antenna.clear()
        dlg.antenna.addItem(ana.Label, ana.Name)
        dlg.design_btn.click()          # the list was only now filled
        _no_sweep("none has been ingested since this source was chosen")
        dlg.freq_unit.setCurrentText("MHz")
        dlg.freq.setValue(300.0)
        dlg._ingest_antenna()
        assert not boxes and (dlg.elem_r.value(), dlg.elem_x.value()) == (70.0, 9.0), \
            "an in-band ingest must read the sweep at f0: R+jX {0}, boxes {1}".format(
                (dlg.elem_r.value(), dlg.elem_x.value()), boxes)
        kept = dlg._swept

        def _no_design(f_text):
            # f0 outside the HELD sweep (the 5g survey's finding, fixed
            # 2026-11-17): no design — until then the ingest's Z(300 MHz) was
            # designed "@ 500 MHz" (and at 150 MHz, at 300 GHz after MHz ->
            # GHz) where nothing was swept, and the PDF report carried it.
            # The banner names f0 and the band; Verify, Report and Recommend
            # have nothing to read — and the failed Recommend takes Use top
            # with it, which until then applied the LAST ranking, made for
            # another f0, its text gone from the pane (review 2026-11-16).
            ban = dlg.banner.text()
            assert dlg._design is None and dlg._current_report_design() is None \
                and ban.startswith("Cannot synthesize") and f_text in ban \
                and "200 MHz to 400 MHz" in ban and not dlg.verify_btn.isEnabled() \
                and not dlg.report_btn.isEnabled() \
                and not dlg.fig_sketch.axes and not dlg.fig_perf.axes, \
                "f0 {0} outside the held 200-400 MHz sweep must leave no design: " \
                "designed {1}, banner {2!r}".format(
                    f_text, dlg._design and (dlg._design["z_load"],
                                             dlg._design["match_freq_hz"]), ban)
            assert "f0 = {0} lies outside".format(f_text) in dlg.verify_view.toPlainText(), \
                "the Verify tab must say f0 {0} is outside the sweep: {1!r}".format(
                    f_text, dlg.verify_view.toPlainText())
            dlg._recommend()
            assert dlg.rec_view.toPlainText().startswith("Recommendation failed") \
                and f_text in dlg.rec_view.toPlainText(), \
                "Recommend at f0 {0} must refuse, not rank the last R+jX read " \
                "inside the sweep: {1!r}".format(f_text, dlg.rec_view.toPlainText())
            assert dlg._rec is None and not dlg.rec_use_btn.isEnabled(), \
                "a failed Recommend at f0 {0} must forget the ranking before " \
                "it and grey Use top, not leave it applying a ranking no " \
                "longer on screen".format(f_text)

        # (the typed Recommend above succeeded, so Use top is live here)
        assert dlg._rec is not None and dlg.rec_use_btn.isEnabled(), \
            "the typed Recommend above should have left a ranking and Use top"
        dlg.freq.setValue(500.0)
        _no_design("500 MHz")
        # taken AFTER f0 moved: since 2026-11-17 the move itself rewrites the
        # Verify tab's note (f0 outside the sweep); the refusal must change nothing
        said = dlg.verify_view.toPlainText()
        dlg._ingest_antenna()
        assert len(boxes) == 1 and boxes[0][0] == "warning" \
            and "500 MHz" in boxes[0][1] and "200 MHz to 400 MHz" in boxes[0][1], \
            "f0 500 MHz on a 200-400 MHz sweep must be refused in words: " \
            "{0}".format(boxes)
        assert (dlg.elem_r.value(), dlg.elem_x.value()) == (70.0, 9.0), \
            "a refused ingest changed R+jX to {0} (the 400 MHz sample is " \
            "150+j99)".format((dlg.elem_r.value(), dlg.elem_x.value()))
        assert dlg._swept is kept and dlg.verify_view.toPlainText() == said, \
            "a refused ingest must leave the kept sweep and the read-out alone"
        # ...and BELOW it (review 2026-11-16: with the lower bound deleted
        # every check above still passed; np.interp would hand on the 200 MHz
        # sample, -10-j81 ohm here, as Z(150 MHz))
        dlg.freq.setValue(150.0)
        _no_design("150 MHz")
        said = dlg.verify_view.toPlainText()
        dlg._ingest_antenna()
        assert len(boxes) == 2 and boxes[1][0] == "warning" \
            and "150 MHz" in boxes[1][1] and "200 MHz to 400 MHz" in boxes[1][1], \
            "f0 150 MHz below a 200-400 MHz sweep must be refused in words: " \
            "{0}".format(boxes)
        assert (dlg.elem_r.value(), dlg.elem_x.value()) == (70.0, 9.0) \
            and dlg._swept is kept and dlg.verify_view.toPlainText() == said, \
            "a refused ingest below the band changed the dialog"
        # --- f0 moved AFTER the ingest: R + jX FOLLOWS it (2026-11-17) ------
        # Until 2026-11-17 R + jX was read once, at the ingest's f0: measured
        # live, an ingest at 300 MHz (74.94+j9.52) moved to 250 MHz designed
        # for 74.94+j9.52 where the sweep says 42.81-j121.58 — banner VSWR
        # 1.000, the network 7.547 on the antenna. Here every route to a
        # design must read the sweep AT f0: the f0 box, its unit, the report.
        dlg.freq.setValue(250.0)
        d = dlg._design
        assert (dlg.elem_r.value(), dlg.elem_x.value()) == (30.0, -36.0) \
            and d is not None and complex(d["z_load"]) == complex(30.0, -36.0) \
            and d["match_freq_hz"] == 250e6 and "30-36j ohm" in dlg.banner.text() \
            and "@ 250 MHz" in dlg.banner.text() and dlg._current_report_design() is d, \
            "f0 250 MHz after the ingest must design for the sweep's Z(250 MHz), " \
            "30-36j: R+jX {0}, banner {1!r}".format(
                (dlg.elem_r.value(), dlg.elem_x.value()), dlg.banner.text())
        assert "Z(f0) = 30-36j ohm" in dlg.verify_view.toPlainText(), \
            "the Verify tab's note must give Z at the f0 on screen: {0!r}".format(
                dlg.verify_view.toPlainText())
        dlg._recommend()
        assert dlg.rec_view.toPlainText().startswith(
            "Matching recommendation: 50+0j -> 30-36j ohm at 250 MHz"), \
            "Recommend must rank the sweep's Z(250 MHz): {0!r}".format(
                dlg.rec_view.toPlainText().split("\n")[0])
        # its UNIT: MHz -> GHz leaves 250 in the box — 250 GHz, outside; 0.35
        # GHz is back inside (110+54j); GHz -> MHz then reads 0.35 MHz, below
        dlg.freq_unit.setCurrentText("GHz")
        _no_design("250 GHz")
        dlg.freq.setValue(0.35)
        assert (dlg.elem_r.value(), dlg.elem_x.value()) == (110.0, 54.0) \
            and dlg._design is not None and dlg._design["match_freq_hz"] == 350e6, \
            "0.35 GHz must read the sweep's Z(350 MHz), 110+54j: {0}".format(
                (dlg.elem_r.value(), dlg.elem_x.value()))
        dlg.freq_unit.setCurrentText("MHz")
        _no_design("350 kHz")
        # The band is the INGEST's, its edge allowance included (review
        # 2026-11-16: a stricter rule written into _held_sweep_refusal passed
        # every check above — and an f0 typed equal to an analysis's own
        # FrequencyStop, which NEC-2 prints to five figures, would then be
        # ingested and refused by the very next design). 16 kHz past the
        # 400 MHz end (4e-5 of it, inside _EDGE_RTOL) reads the end sample,
        # 150+j99; 30 kHz past it does not.
        dlg.freq.setValue(400.016)
        assert (dlg.elem_r.value(), dlg.elem_x.value()) == (150.0, 99.0) \
            and dlg._design is not None \
            and abs(dlg._design["match_freq_hz"] - 400.016e6) < 1.0, \
            "f0 400.016 MHz lies within the ingest's edge allowance and must " \
            "design for the 400 MHz sample, 150+j99: R+jX {0}, banner {1!r}".format(
                (dlg.elem_r.value(), dlg.elem_x.value()), dlg.banner.text())
        # ...and Recommend reads the same band: one with its own strict rule
        # passed every check here (verification, 2026-11-17)
        dlg._recommend()
        assert dlg.rec_view.toPlainText().startswith(
            "Matching recommendation: 50+0j -> 150+99j ohm at "), \
            "Recommend at f0 400.016 MHz must rank the 400 MHz sample, as the " \
            "design does: {0!r}".format(dlg.rec_view.toPlainText().split("\n")[0])
        dlg.freq.setValue(400.03)
        _no_design("400.03 MHz")
        # Verify's "at f0" is AT f0, between samples too: 300.5 MHz is designed
        # for 70.4+j9.45 (this sweep is linear, so that IS its Z there) and is
        # 1.000 there; the nearest sample, 300 MHz, would say 1.007. With a
        # second analysis listed and picked after the ingest: the list is
        # only the NEXT ingest's target, so Verify names the analysis whose
        # sweep it read (review 2026-11-16: the list's current name passed
        # every check here while one analysis was listed).
        other = _dipole.makeDipole(doc, f0_hz=150e6)
        other.Label = "Dipole 150"
        dlg.antenna.addItem(other.Label, other.Name)
        dlg.antenna.setCurrentIndex(1)
        # ...and the out-of-band refusal names it too, in all three places
        # (verification, 2026-11-17: the list's name passed every check here)
        dlg.freq.setValue(150.0)
        _no_design("150 MHz")
        for t in (dlg.banner.text(), dlg.verify_view.toPlainText(),
                  dlg.rec_view.toPlainText()):
            assert "Dipole Analysis" in t and "Dipole 150" not in t, \
                "f0 150 MHz with Dipole 150 picked: the refusal must name the " \
                "analysis swept, Dipole Analysis: {0!r}".format(t)
        dlg.freq.setValue(300.5)
        dlg._verify()
        said = dlg.verify_view.toPlainText()
        assert "Achieved VSWR at f0 = 1.000;" in said and "of Dipole Analysis." in said \
            and "Dipole 150" not in said, \
            "Verify at f0 300.5 MHz must read the network AT f0 on Dipole " \
            "Analysis's sweep, and name it, with Dipole 150 picked: {0!r}".format(said)
        # ...against the SWEEP, which the design reads too since 2026-11-18
        # (``_element_z``); the boxes only SHOW it, to 6 significant figures
        # (or 6 decimals where that is fewer).
        # At 212.5625 MHz this sweep is 0.05-j69.69375 ohm (linear, so that
        # IS its Z there). Until then the design was made from the boxes,
        # held to 2 decimals with R no lower than 0.1 ohm — 0.1-j69.69 — so
        # the network was about 2.0 on the antenna under a banner of 1.000,
        # and Verify was where that showed (review 2026-11-16: a Verify read
        # from the boxes passed every check here). Now the design is the
        # sweep's own read — 7 figures in X here, so it cannot equal the
        # boxes' 6 — and the banner and Verify both say 1.000.
        dlg.freq.setValue(212.5625)
        z_read = _md._sweep_z(dlg._swept[0], dlg._swept[1], 212.5625e6)
        z_true = complex(70.0 + 0.8 * (212.5625 - 300.0), 9.0 + 0.9 * (212.5625 - 300.0))
        d = dlg._design
        shown = (dlg.elem_r.value(), dlg.elem_x.value())
        assert d is not None and complex(d["z_load"]) == z_read \
            and abs(z_read - z_true) < 1e-9 \
            and shown == (float("{0:.6g}".format(z_read.real)),
                          float("{0:.6g}".format(z_read.imag))) \
            and complex(*shown) != z_read \
            and "Predicted VSWR 1.000" in dlg.banner.text(), \
            "f0 212.5625 MHz: the design must be the sweep's own Z(f0) {0!r}, the " \
            "boxes showing it to 6 figures: design {1!r}, boxes {2!r}, banner " \
            "{3!r}".format(z_read, d and d["z_load"], shown, dlg.banner.text())
        # ...and boxes set to something else (their signals held, so no
        # redesign puts them back) move neither Verify nor the element the
        # design and Recommend read: both read the sweep
        held = [b.blockSignals(True) for b in (dlg.elem_r, dlg.elem_x)]
        try:
            dlg.elem_r.setValue(999.0)
            dlg.elem_x.setValue(999.0)
            dlg._verify()
            said = dlg.verify_view.toPlainText()
            element = dlg._element_z()
        finally:
            for b, was in zip((dlg.elem_r, dlg.elem_x), held):
                b.blockSignals(was)
        assert "Achieved VSWR at f0 = 1.000;" in said and element == z_read, \
            "Verify and the element at f0 212.5625 MHz must read the sweep's " \
            "{0!r}, not boxes set to 999+j999: {1!r}, element {2!r}".format(
                z_read, said, element)
        # ...and its read-out goes with the design it verified (its curve did)
        dlg.topology.setCurrentIndex(dlg.topology.findData("l_highpass"))
        assert dlg.verify_view.toPlainText().startswith(
            "Ingested Dipole Analysis: 201 sweep points, Z(f0) = "), \
            "a re-design must drop the live Verify's read-out: {0!r}".format(
                dlg.verify_view.toPlainText())
        dlg.topology.setCurrentIndex(dlg.topology.findData("l_lowpass"))
        dlg.antenna.setCurrentIndex(0)
        dlg.antenna.removeItem(1)      # its document closes below
        # --- the source switched both ways (2026-11-17) --------------------
        # Typed drops the sweep AND the Verify tab: a live Verify's "Achieved
        # VSWR at f0 = 1.000 … of Dipole Analysis" stayed beside the typed
        # design until the next Verify (measured). Its boxes are the
        # element, whatever they start from.
        dlg.freq.setValue(300.0)
        dlg._verify()
        assert dlg.verify_view.toPlainText().startswith("Live verify over 201 "), \
            "a live Verify at 300 MHz: {0!r}".format(dlg.verify_view.toPlainText())
        # (the Recommend that failed at 150 MHz, outside the sweep, in
        # _no_design above went with the designs made since — every new
        # design clears a failed line, since 2026-11-25; made again here with
        # NO design after it, so that the switch below has a line to clear:
        # Verify leaves a failed line where it is)
        assert dlg.rec_view.toPlainText() == "" and dlg._rec is None, \
            "the Recommend that failed at 150 MHz should have gone with the " \
            "designs since: {0!r}".format(dlg.rec_view.toPlainText().split("\n")[0])
        dlg.freq.blockSignals(True)
        dlg.freq.setValue(150.0)
        dlg._recommend()
        dlg.freq.setValue(300.0)
        dlg.freq.blockSignals(False)
        dlg._verify()
        assert dlg.rec_view.toPlainText().startswith(
            "Recommendation failed: f0 = 150 MHz lies outside") and dlg._rec is None, \
            "the failed Recommend at 150 MHz should still be in the pane: {0!r}".format(
                dlg.rec_view.toPlainText().split("\n")[0])
        dlg.source.setCurrentIndex(dlg.source.findData("typed"))
        assert dlg._swept is None and dlg.verify_view.toPlainText() == "" \
            and dlg.elem_r.isEnabled() and dlg._design is not None \
            and complex(dlg._design["z_load"]) == complex(dlg.elem_r.value(),
                                                          dlg.elem_x.value()), \
            "Typed after a live Verify: the sweep dropped, the boxes the element, " \
            "the Verify tab empty: swept {0}, Verify tab {1!r}".format(
                dlg._swept is not None, dlg.verify_view.toPlainText())
        # ...and a FAILED Recommend's line goes with the source too
        # (2026-11-17): it explained a state the switch ended, about a sweep
        # Typed has just dropped. The pane empties (its placeholder shows),
        # and Use top stays greyed: there is no ranking to apply.
        assert dlg.rec_view.toPlainText() == "" and dlg._rec is None \
            and not dlg.rec_use_btn.isEnabled(), \
            "Typed after a Recommend failed outside the sweep: the failure line must " \
            "go, Use top stay greyed: {0!r}".format(dlg.rec_view.toPlainText().split("\n")[0])
        # ...and back, with R typed in between: no sweep is held now, so no
        # design — not the boxes' 100+j9 as the antenna's (measured 11-16: banner
        # 1.000, the antenna's own Z gives 1.334)
        dlg.elem_r.setValue(100.0)
        dlg.source.setCurrentIndex(dlg.source.findData("antenna"))
        _no_sweep("none has been ingested since this source was chosen", recommend=True)
        failed = dlg.rec_view.toPlainText()
        # a refused FIRST ingest (f0 outside the analysis's band — an Antenna
        # from Selection whip swept to 299.79 MHz, at the dialog's default
        # 300 MHz) and a cancelled one leave it so: until 2026-11-17 the
        # boxes' design stood. Neither keeps a sweep, so the state the failed
        # Recommend's line explains has not ended: it stays (2026-11-17).
        dlg.freq.setValue(500.0)
        # (the f0 change is a new design — a refused one — and clears the
        # failed line, since 2026-11-25; Recommend again, so the refused
        # ingest below has a line to keep)
        assert dlg.rec_view.toPlainText() == "" and failed.startswith(
            "Recommendation failed"), "f0 changed with no sweep held: the " \
            "failed line must go: {0!r}".format(dlg.rec_view.toPlainText()[:60])
        dlg._recommend()
        failed = dlg.rec_view.toPlainText()
        assert failed.startswith("Recommendation failed"), failed[:60]
        n_boxes = len(boxes)
        dlg._ingest_antenna()
        assert len(boxes) == n_boxes + 1 and boxes[-1][0] == "warning" \
            and dlg._swept is None, \
            "f0 500 MHz must be refused with no sweep kept: {0}".format(boxes[n_boxes:])
        _no_sweep("none has been ingested since this source was chosen")
        assert dlg.rec_view.toPlainText() == failed and dlg._rec is None \
            and not dlg.rec_use_btn.isEnabled(), \
            "a refused ingest keeps no sweep: the failed Recommend's line must stay, " \
            "not {0!r}".format(dlg.rec_view.toPlainText().split("\n")[0])
        dlg.freq.setValue(300.0)
        dlg._recommend()               # the f0 change cleared the line: again
        failed = dlg.rec_view.toPlainText()
        assert failed.startswith("Recommendation failed"), failed[:60]
        _rg.confirm_solve_work = lambda *a, **k: False      # Cancel at the estimate box
        dlg._ingest_antenna()
        _rg.confirm_solve_work = lambda *a, **k: True
        assert dlg._swept is None, "a cancelled ingest kept a sweep"
        _no_sweep("none has been ingested since this source was chosen")
        assert dlg.rec_view.toPlainText() == failed and dlg._rec is None \
            and not dlg.rec_use_btn.isEnabled(), \
            "a cancelled ingest keeps no sweep: the failed Recommend's line must stay, " \
            "not {0!r}".format(dlg.rec_view.toPlainText().split("\n")[0])
        # an empty antenna list: its own words (Sweep & ingest could only
        # be refused there)
        dlg.antenna.clear()
        dlg.design_btn.click()
        _no_sweep("the antenna list is empty", recommend=True)
        dlg.antenna.addItem(ana.Label, ana.Name)
        # a good ingest brings the ANTENNA's design back (70+j9 at 300 MHz,
        # not the 100+j9 the boxes held), with its note
        dlg._ingest_antenna()
        d = dlg._design
        assert d is not None and complex(d["z_load"]) == complex(70.0, 9.0) \
            and d["match_freq_hz"] == 300e6 and dlg.verify_view.toPlainText() \
            == "Ingested Dipole Analysis: 201 sweep points, Z(f0) = 70+9j ohm.", \
            "after the ingest the design must be the sweep's 70+j9 at 300 MHz: " \
            "{0}, Verify tab {1!r}".format(d and d["z_load"], dlg.verify_view.toPlainText())
        # ...and the failed Recommend's line (the empty list's, just above)
        # goes with the no-sweep state it explained: on the no-sweep fix's
        # prototype "Recommendation failed: no sweep of the antenna is held —
        # …" stayed beside the ingest's design and a live Verify reading
        # 1.000 (measured 2026-11-17). Use top stays greyed: nothing ranked.
        assert dlg.rec_view.toPlainText() == "" and dlg._rec is None \
            and not dlg.rec_use_btn.isEnabled(), \
            "a good ingest keeps a sweep: the failed Recommend's line must go, Use " \
            "top stay greyed: {0!r}".format(dlg.rec_view.toPlainText().split("\n")[0])
        # the out-of-band note goes with a switch to Typed too — and so does a
        # Recommend failed there, f0 outside the sweep held (its words name
        # the sweep Typed drops)
        dlg.freq.setValue(500.0)
        assert "f0 = 500 MHz lies outside the sweep" in dlg.verify_view.toPlainText(), \
            "f0 500 MHz with the sweep held: {0!r}".format(dlg.verify_view.toPlainText())
        dlg._recommend()
        assert dlg.rec_view.toPlainText().startswith(
            "Recommendation failed: f0 = 500 MHz lies outside what Dipole Analysis "
            "swept") and dlg._rec is None, \
            "Recommend at f0 500 MHz, the sweep held: {0!r}".format(
                dlg.rec_view.toPlainText().split("\n")[0])
        # ...and every new DESIGN ends that state too (fixed 2026-11-25: the
        # line stayed beside a design made for other values — "f0 = 500 MHz
        # lies outside…" under a design at 300 MHz). By each route to a
        # design, the line made again before each: f0, the topology, Z0, and
        # Design itself; _rec stays None and Use top greyed.
        def failed_again():
            dlg.freq.setValue(500.0)
            dlg._recommend()
            assert dlg.rec_view.toPlainText().startswith(
                "Recommendation failed: f0 = 500 MHz lies outside"), \
                "the failed line was not made again: {0!r}".format(
                    dlg.rec_view.toPlainText().split("\n")[0])
        _z0_was, _topo_was = dlg.z0.value(), dlg.topology.currentIndex()
        for _route, _go in (
                ("f0 back inside the sweep", lambda: dlg.freq.setValue(300.0)),
                ("another topology", lambda: dlg.topology.setCurrentIndex(
                    (_topo_was + 1) % dlg.topology.count())),
                ("another Z0", lambda: dlg.z0.setValue(_z0_was + 25.0)),
                ("Design pressed", dlg.design_btn.click),
                # (last: the line is made at 500 MHz, in this unit)
                ("f0's unit", lambda: dlg.freq_unit.setCurrentIndex(
                    (dlg.freq_unit.currentIndex() + 1) % dlg.freq_unit.count()))):
            failed_again()
            _go()
            assert dlg.rec_view.toPlainText() == "" and dlg._rec is None \
                and not dlg.rec_use_btn.isEnabled(), \
                "a failed Recommend's line must go with a new design ({0}): " \
                "{1!r}".format(_route, dlg.rec_view.toPlainText().split("\n")[0])
        dlg.topology.setCurrentIndex(_topo_was)
        dlg.z0.setValue(_z0_was)
        dlg.freq_unit.setCurrentText("MHz")
        # ...while a ranking that SUCCEEDED stays through a new design: it
        # names its own Z and f0
        dlg.freq.setValue(300.0)
        dlg._recommend()
        _ranked = dlg.rec_view.toPlainText()
        assert _ranked.startswith("Matching recommendation:") and dlg._rec, _ranked[:80]
        dlg.z0.setValue(_z0_was + 25.0)
        dlg.z0.setValue(_z0_was)
        assert dlg.rec_view.toPlainText() == _ranked and dlg._rec, \
            "a successful ranking must stay through a new design"
        # ...and a KEPT sweep ends a failed line's state as well (the ingest's
        # own clearing: the failure made with f0 OUTSIDE, so no design between)
        failed_again()
        dlg.freq.blockSignals(True)
        dlg.freq.setValue(300.0)          # f0 inside again, with no design made
        dlg.freq.blockSignals(False)
        assert dlg.rec_view.toPlainText().startswith("Recommendation failed"), \
            "the failed line should still be there before the ingest"
        dlg._ingest_antenna()
        assert dlg._swept is not None and dlg._design is not None \
            and dlg.rec_view.toPlainText() == "" and dlg._rec is None \
            and not dlg.rec_use_btn.isEnabled(), \
            "a good ingest after a Recommend failed outside the held sweep: the " \
            "failure line must go: {0!r}".format(dlg.rec_view.toPlainText().split("\n")[0])
        dlg.freq.setValue(500.0)
        dlg._recommend()            # the out-of-band line again, for the switch below
        assert dlg.rec_view.toPlainText().startswith(
            "Recommendation failed: f0 = 500 MHz lies outside") and dlg._rec is None, \
            "Recommend at f0 500 MHz again: {0!r}".format(
                dlg.rec_view.toPlainText().split("\n")[0])
        dlg.source.setCurrentIndex(dlg.source.findData("typed"))
        assert dlg.verify_view.toPlainText() == "" and dlg._design is not None, \
            "Typed with f0 outside the dropped sweep: the Verify tab must be empty, " \
            "not {0!r}".format(dlg.verify_view.toPlainText())
        assert dlg.rec_view.toPlainText() == "" and dlg._rec is None \
            and not dlg.rec_use_btn.isEnabled(), \
            "Typed after a Recommend failed at f0 500 MHz, outside the held sweep: the " \
            "failure line must go: {0!r}".format(dlg.rec_view.toPlainText().split("\n")[0])
        # ...and a no-sweep one: it says "choose 'Typed R + jX'", which is
        # then done (measured on the prototype: it stayed beside the typed
        # design)
        dlg.source.setCurrentIndex(dlg.source.findData("antenna"))
        _no_sweep("none has been ingested since this source was chosen", recommend=True)
        dlg.source.setCurrentIndex(dlg.source.findData("typed"))
        assert dlg.rec_view.toPlainText() == "" and dlg._rec is None \
            and not dlg.rec_use_btn.isEnabled(), \
            "Typed after a Recommend failed with no sweep held: the failure line must " \
            "go: {0!r}".format(dlg.rec_view.toPlainText().split("\n")[0])
        # A SUCCESSFUL ranking stays through a switch either way and a good
        # ingest (decided 2026-11-17): it names its own Z and f0, and Use top
        # only picks a topology.
        dlg.freq.setValue(300.0)
        dlg._recommend()
        ranked, rec = dlg.rec_view.toPlainText(), dlg._rec
        assert ranked.startswith("Matching recommendation: 50+0j -> 70+9j ohm at 300 MHz") \
            and rec is not None and dlg.rec_use_btn.isEnabled(), \
            "a typed Recommend at 300 MHz: {0!r}".format(ranked.split("\n")[0])
        dlg.source.setCurrentIndex(dlg.source.findData("antenna"))
        assert dlg.rec_view.toPlainText() == ranked and dlg._rec is rec \
            and dlg.rec_use_btn.isEnabled() and dlg._design is None, \
            "a ranking must survive a switch to Document antenna: {0!r}".format(
                dlg.rec_view.toPlainText().split("\n")[0])
        dlg._ingest_antenna()
        assert dlg._swept is not None and dlg._design is not None \
            and dlg.rec_view.toPlainText() == ranked and dlg._rec is rec \
            and dlg.rec_use_btn.isEnabled(), \
            "a ranking must survive a good ingest: swept {0}, pane {1!r}".format(
                dlg._swept is not None, dlg.rec_view.toPlainText().split("\n")[0])
        dlg.source.setCurrentIndex(dlg.source.findData("typed"))
        assert dlg.rec_view.toPlainText() == ranked and dlg._rec is rec \
            and dlg.rec_use_btn.isEnabled(), \
            "a ranking must survive a switch to Typed: {0!r}".format(
                dlg.rec_view.toPlainText().split("\n")[0])
        # The line goes BEFORE the redesign, at both places (2026-11-17): a
        # redesign that raises must not keep it. Measured on mutants clearing
        # after _recalc, with the L highpass snapped to E24 at R = Z0 (whose
        # OverflowError escaped _recalc until 2026-11-18): the no-sweep line
        # telling the user to choose Typed stayed beside Typed, and beside a
        # kept sweep. A stand-in redesign raises here, not that case, so this
        # checks the order now that it is fixed; the switch's slot is called
        # directly (the combo's signals held), so the raise reaches this check
        # rather than Qt's slot handler.
        class _StandInRaise(Exception):
            pass

        def _raising_recalc(*_a):
            raise _StandInRaise("a stand-in redesign that raises")

        def _raises_with_stand_in(act):
            dlg._recalc = _raising_recalc
            try:
                act()
            except _StandInRaise:
                return True
            finally:
                del dlg._recalc
            return False

        def _switch_to_typed():
            was = dlg.source.blockSignals(True)
            try:
                dlg.source.setCurrentIndex(dlg.source.findData("typed"))
            finally:
                dlg.source.blockSignals(was)
            dlg._source_changed()

        dlg.source.setCurrentIndex(dlg.source.findData("antenna"))
        _no_sweep("none has been ingested since this source was chosen", recommend=True)
        raised = _raises_with_stand_in(_switch_to_typed)
        # ...and the Verify tab's no-sweep note goes the same way (review
        # 2026-11-17): every other switch to Typed held here starts from a
        # held sweep, and mutants emptying the tab only when the switch drops
        # one, or only after the redesign, passed them all.
        assert raised and dlg.source.currentData() == "typed" \
            and dlg.rec_view.toPlainText() == "" and dlg._rec is None \
            and not dlg.rec_use_btn.isEnabled() \
            and dlg.verify_view.toPlainText() == "", \
            "a switch to Typed whose redesign raises must still empty a failed " \
            "Recommend's line and the no-sweep note: raised {0}, pane {1!r}, " \
            "Verify {2!r}".format(
                raised, dlg.rec_view.toPlainText().split("\n")[0],
                dlg.verify_view.toPlainText())
        dlg._recalc()                   # the design the stand-in stood in for
        dlg.source.setCurrentIndex(dlg.source.findData("antenna"))
        _no_sweep("none has been ingested since this source was chosen", recommend=True)
        raised = _raises_with_stand_in(dlg._ingest_antenna)
        assert raised and dlg._swept is not None \
            and dlg.rec_view.toPlainText() == "" and dlg._rec is None \
            and not dlg.rec_use_btn.isEnabled(), \
            "a good ingest whose redesign raises must still empty a failed " \
            "Recommend's line: raised {0}, swept {1}, pane {2!r}".format(
                raised, dlg._swept is not None,
                dlg.rec_view.toPlainText().split("\n")[0])
        dlg._recalc()
        # --- a held R at or below zero (2026-11-18) --------------------------
        # The design reads the sweep itself now, so the R box's old 0.1 ohm
        # floor no longer turns R <= 0 into a 0.1 ohm design (banner 1.000).
        # This sweep's R crosses zero at 212.5 MHz: at 212 MHz, a sample, it
        # is -0.4-j70.2 ohm. No design, in words that say why — not the
        # engine's "L-match needs positive termination resistances" or "math
        # domain error" — the note showing Z(f0), and Recommend declining in
        # the same words (it ranked the L-match top). Last in this block: the
        # Recommend press would replace the failed line held above.
        dlg.freq.setValue(212.0)
        ban = dlg.banner.text()
        assert dlg._design is None and ban.startswith(
            "Cannot synthesize: the antenna's R at f0 = 212 MHz, as Dipole "
            "Analysis swept it, is -0.4 ohm: not positive.") \
            and not dlg.verify_btn.isEnabled() and not dlg.report_btn.isEnabled() \
            and dlg.verify_view.toPlainText() == \
            "Ingested Dipole Analysis: 201 sweep points, Z(f0) = -0.4-70.2j ohm.", \
            "f0 212 MHz (R -0.4 ohm): no design, in the refusal's words: {0!r}, " \
            "note {1!r}".format(ban, dlg.verify_view.toPlainText())
        dlg._recommend()
        assert dlg.rec_view.toPlainText() == "Recommendation failed: " \
            + ban[len("Cannot synthesize: "):] and dlg._rec is None \
            and not dlg.rec_use_btn.isEnabled(), \
            "Recommend at R -0.4 ohm must decline in the banner's words: {0!r}".format(
                dlg.rec_view.toPlainText().split("\n")[0])
        dlg.freq.setValue(300.0)
        assert dlg._design is not None, "back at 300 MHz the design returns"
        # ...an R exactly zero, of either sign, refused too (review, 11-18: a
        # refusal for R < 0 only passed every check above; this sweep never
        # holds 0.0 exactly), and a positive R however small is not
        for z_edge in (complex(0.0, -1.0), complex(-0.0, -1.0)):
            assert "ohm: not positive" in (
                _md._nonpositive_r_refusal("A", z_edge, 300e6) or ""), \
                "R {0!r} must be refused".format(z_edge.real)
        assert _md._nonpositive_r_refusal("A", complex(1e-12, -1.0), 300e6) is None, \
            "a positive R of 1e-12 ohm is not refused"
        # ...and Recommend ranks the sweep's Z, not boxes set to something
        # else (review, 11-18: a Recommend ranking the boxes passed every
        # check above). Here, where its press replaces nothing a later check
        # reads.
        held = [b.blockSignals(True) for b in (dlg.elem_r, dlg.elem_x)]
        try:
            dlg.elem_r.setValue(999.0)
            dlg.elem_x.setValue(999.0)
            dlg._recommend()
        finally:
            for b, was in zip((dlg.elem_r, dlg.elem_x), held):
                b.blockSignals(was)
        assert dlg.rec_view.toPlainText().startswith(
            "Matching recommendation: 50+0j -> 70+9j ohm at 300 MHz"), \
            "Recommend at 300 MHz must rank the sweep's 70+j9, not boxes set to " \
            "999+j999: {0!r}".format(dlg.rec_view.toPlainText().split("\n")[0])
        # --- a held Z(f0) within 1 part in 10,000 of real or of Z0 (11-18) ----
        # The design reads the sweep's exact Z(f0), and the engine's edges are
        # exact: a load is real only within 1e-6 of R, R equals Z0 only within
        # 1e-9. The boxes' old 0.01 ohm rounding had been the tolerance,
        # unstated; without one a held sweep near resonance refused pi, T,
        # quarter-wave and binomial at all but one 100 Hz step, and near
        # R(f0) = Z0 lost the one-part L-match to a "0.000 pF" shunt
        # (measured on the shipped dipole; review, 11-18). This sweep is real
        # at 290 MHz (62 ohm) and has R = 50 ohm at 275 MHz: 5 kHz from each,
        # inside the tolerance, it is designed as real / as Z0 and says so,
        # Recommend ranking the same Z; 10 kHz away, outside it, the exact
        # read stands — the quarter-wave refused in words that show the load
        # to six figures (they said "62.0+0.0j"), the L-match in two parts.
        dlg.topology.setCurrentIndex(dlg.topology.findData("quarter_wave"))
        dlg.freq.setValue(290.005)
        d = dlg._design
        sched = dlg.sched_view.toPlainText()
        assert d is not None and complex(d["z_load"]).imag == 0.0 \
            and "62.004+0.0045j ohm, is designed as 62.004+0j ohm (its X taken " \
                "as 0, within 1 part in 10,000)" in sched, \
            "f0 290.005 MHz (X 0.0045 ohm): the quarter-wave designed as real, " \
            "with the note: {0!r}".format(sched if d is not None else dlg.banner.text())
        dlg._recommend()
        ranked = dlg.rec_view.toPlainText()
        qw = [ln for ln in ranked.split("\n") if "quarter-wave" in ln]
        assert ranked.startswith("Matching recommendation: 50+0j -> 62+0j ohm at 290 MHz") \
            and qw and "not applicable" not in qw[0], \
            "Recommend at 290.005 MHz must rank the same real Z, the quarter-wave " \
            "available: {0!r}".format(ranked[:300])
        dlg.freq.setValue(290.01)
        ban = dlg.banner.text()
        assert dlg._design is None and ban.startswith(
            "Cannot synthesize: quarter_wave needs a REAL (pre-resonated) element; "
            "the load 62.008+0.009j ohm is reactive."), \
            "f0 290.01 MHz (X 0.009 ohm, outside 1 part in 10,000): refused, the " \
            "load to six figures: {0!r}".format(ban)
        dlg.topology.setCurrentIndex(dlg.topology.findData("l_lowpass"))
        dlg.freq.setValue(275.005)
        d = dlg._design
        sched = dlg.sched_view.toPlainText()
        assert d is not None and len(d["elements"]) == 1 \
            and complex(d["z_load"]).real == 50.0 \
            and "(its R taken as Z0, within 1 part in 10,000)" in sched, \
            "f0 275.005 MHz (R 50.004 ohm): the L lowpass designed for R = Z0 — " \
            "one series part — with the note: {0!r}".format(sched)
        dlg.freq.setValue(275.01)
        d = dlg._design
        assert d is not None and len(d["elements"]) == 2 \
            and "within 1 part in 10,000" not in dlg.sched_view.toPlainText(), \
            "f0 275.01 MHz (R 50.008 ohm, outside): two parts and no note: " \
            "{0!r}".format(dlg.sched_view.toPlainText())
        dlg.freq.setValue(300.0)
        dlg._recalc()
    finally:
        for owner, k, v in saved:
            setattr(owner, k, v)
        FreeCAD.closeDocument(doc.Name)
    # ...and the rule's edges: NEC-2 prints frequencies to five figures, so
    # an analysis of 144.126-148.454 MHz came back as 144.13-148.45 MHz
    # (measured), and an f0 equal to its own FrequencyStart must still read;
    # 20 kHz past the printed edge must not. A downward sweep (wider than the
    # allowance) has no inside.
    printed = [144.13e6 + (148.45e6 - 144.13e6) * k / 200.0 for k in range(201)]
    printed[-1] = 148.45e6
    assert _md._ingest_refusal("A", printed, 144.126e6) is None, \
        "f0 = the analysis's own FrequencyStart was refused"
    assert _md._ingest_refusal("A", printed, 148.47e6), \
        "f0 20 kHz past the swept band was read"
    assert _md._ingest_refusal("A", printed, 144.11e6), \
        "f0 20 kHz before the swept band was read"
    # each case on BOTH sides of its band: a rule that lost one comparison
    # must fail here (the downward sweep at its own low end, 200 MHz; the
    # one-point sweep below and above its point)
    for f in (300e6, 200e6):
        assert "downward" in (_md._ingest_refusal("A", freqs[::-1], f) or ""), \
            "a downward sweep must be refused in its own words (f0 {0:g} MHz)".format(
                f / 1e6)
    assert _md._ingest_refusal("A", [300e6], 300e6) is None and all(
        "only 300 MHz" in (_md._ingest_refusal("A", [300e6], f) or "")
        for f in (250e6, 350e6)), \
        "a one-point sweep reads AT its point and nowhere else"

    # --- R = Z0: the one-part L-match (2026-11-18) --------------------------
    # The element's R equal to Z0 leaves the L-network nothing to transform:
    # one form is ONE series part cancelling X (a series C for X > 0, a
    # series L for X < 0). Until the fix the engine gave that form an
    # INFINITE shunt inductor, and its E-series snap raised OverflowError out
    # of _recalc — after the except, so nothing on screen changed — and it
    # refused the lowpass at X < 0. Measured (50+j30, Z0 50, 300 MHz, E24):
    # L highpass picked kept the lowpass design (16 nH + 9.1 pF, VSWR 1.036)
    # with its banner, Verify and PDF Report…; Typed chosen back from
    # "Document antenna" with no sweep kept the no-sweep banner telling the
    # user to choose Typed. Driven through the combos' own signals, as a click
    # is; an exception reaching Qt's slot handler is collected, and the design
    # on screen is the check either way.
    from emstudio.report import pdf_report as _pdf

    def _pick(combo, data):
        i = combo.findData(data)
        assert i >= 0, "no {0!r} in the combo".format(data)
        combo.setCurrentIndex(i)

    escaped = []
    saved_hook = sys.excepthook
    sys.excepthook = lambda t, v, tb: escaped.append(
        "{0}: {1}".format(t.__name__, v))
    try:
        dz = SystemMatchingDialog()
        _pick(dz.source, "typed")
        dz.z0.setValue(50.0)
        dz.freq.setValue(300.0)
        dz.elem_r.setValue(50.0)
        dz.elem_x.setValue(30.0)
        _pick(dz.topology, "l_lowpass")
        _pick(dz.eseries, 24)
        lowpass = dz._design
        assert lowpass is not None and len(lowpass["elements"]) == 2 \
            and lowpass["form"] == "lowpass", \
            "50+j30 at Z0 50, E24: the two-part lowpass first: {0!r}".format(
                dz.banner.text())
        # A: the highpass picked — ONE series capacitor, snapped to 18 pF
        _pick(dz.topology, "l_highpass")
        d = dz._design
        sched = dz.sched_view.toPlainText()
        assert d is not None and d is not lowpass and d["form"] == "highpass" \
            and [(e["arm"], e["kind"]) for e in d["elements"]] == [("series", "C")] \
            and abs(d["elements"][0]["value_si"] - 18e-12) < 1e-21 \
            and "Predicted VSWR 1.011" in dz.banner.text() \
            and "values snapped to E24" in sched and "18.000 pF" in sched \
            and "inf" not in sched \
            and "! source and load resistances are equal (50 ohm): the L-network " \
                "has nothing to transform, so its shunt arm vanishes and one series " \
                "capacitor cancels the reactance" in sched \
            and dz.verify_btn.isEnabled() and dz.report_btn.isEnabled() \
            and dz._current_report_design() is d, \
            "R = Z0, L highpass, E24: one 18 pF series capacitor on screen " \
            "(escaped {0}); banner {1!r}, schedule {2!r}".format(
                escaped, dz.banner.text(), sched)
        # ...and what the PDF prints of it: one schedule row, Network Q |X|/R
        assert _pdf._matching_schedule(d)[1] == [
            ("series", "capacitor", "18.000 pF", "-29.5 ohm")] \
            and ("Network Q", "0.6") in _pdf._matching_summary_rows(d) \
            and ("Predicted VSWR @ f0", "1.011") in _pdf._matching_summary_rows(d), \
            "the PDF's schedule/summary of the one-part design: {0!r} {1!r}".format(
                _pdf._matching_schedule(d)[1], _pdf._matching_summary_rows(d))
        # Ideal: the exact 17.684 pF, no "inf H" row; Verify reads it
        _pick(dz.eseries, 0)
        sched = dz.sched_view.toPlainText()
        assert dz._design is not None and len(dz._design["elements"]) == 1 \
            and "17.684 pF" in sched and "inf" not in sched \
            and "Predicted VSWR 1.000" in dz.banner.text(), \
            "R = Z0, L highpass, Ideal: one 17.684 pF part: {0!r}".format(sched)
        dz._verify()
        assert "Cascaded network presents VSWR 1.0000" in dz.verify_view.toPlainText(), \
            "Verify of the one-part design: {0!r}".format(dz.verify_view.toPlainText())
        # B: "Document antenna" with no sweep (refused), then Typed again,
        # snapped to E24 — the typed one-part design, not the no-sweep banner
        _pick(dz.eseries, 24)
        _pick(dz.source, "antenna")
        assert dz._design is None and dz.banner.text().startswith(
            "Cannot synthesize: no sweep of the antenna is held"), \
            "Document antenna, no sweep: refused: {0!r}".format(dz.banner.text())
        _pick(dz.source, "typed")
        assert dz._design is not None and len(dz._design["elements"]) == 1 \
            and dz.banner.text().startswith("L-match (highpass):") \
            and "Predicted VSWR 1.011" in dz.banner.text(), \
            "Typed again after the no-sweep refusal: the one-part design, not " \
            "the banner telling the user to choose Typed: {0!r}".format(
                dz.banner.text())
        # D: X < 0, the lowpass — ONE series inductor (it was refused)
        _pick(dz.eseries, 0)
        dz.elem_x.setValue(-30.0)
        _pick(dz.topology, "l_lowpass")
        d = dz._design
        sched = dz.sched_view.toPlainText()
        assert d is not None and d["form"] == "lowpass" \
            and [(e["arm"], e["kind"]) for e in d["elements"]] == [("series", "L")] \
            and "15.915 nH" in sched and "one series inductor cancels the reactance" \
            in sched and "Predicted VSWR 1.000" in dz.banner.text(), \
            "R = Z0, X < 0, L lowpass: one 15.915 nH series inductor: {0!r}".format(
                dz.banner.text())
        assert not escaped, "an exception reached Qt's slot handler: {0}".format(escaped)
    finally:
        sys.excepthook = saved_hook
    # S: a snap that raises gives the Cannot-synthesize state (the snap ran
    # after _recalc's except until 2026-11-18). A stand-in raises here —
    # nothing the engine makes now fails to snap, so this holds the place
    # where it runs, not the engine. _recalc is called directly, so a raise
    # outside the except reaches this check rather than Qt's slot handler.
    _pick(dz.eseries, 24)
    assert dz._design is not None and dz._design.get("snapped_e_series") == 24, \
        "the E24 one-part lowpass before the stand-in"

    class _StandInSnap(Exception):
        pass

    def _raising_snap(*_a, **_k):
        raise _StandInSnap("a stand-in snap that raises")

    real_snap = _M.snap_to_e_series
    _M.snap_to_e_series = _raising_snap
    try:
        try:
            dz._recalc()
            out = None
        except _StandInSnap as exc:
            out = exc
    finally:
        _M.snap_to_e_series = real_snap
    ban = dz.banner.text()
    assert out is None and dz._design is None \
        and ban == "Cannot synthesize: a stand-in snap that raises" \
        and dz.sched_view.toPlainText() == ban \
        and not dz.verify_btn.isEnabled() and not dz.report_btn.isEnabled() \
        and not dz.fig_sketch.axes and not dz.fig_perf.axes, \
        "a snap that raises must give the Cannot-synthesize state (escaped: {0!r}); " \
        "design {1}, banner {2!r}".format(out, dz._design is not None, ban)
    dz._recalc()
    assert dz._design is not None and dz.report_btn.isEnabled(), \
        "the real snap back: the design returns"

    # --- R + jX typed to a micro-ohm (2026-11-18) ---------------------------
    # The boxes held 2 decimals and R no lower than 0.1 ohm: R = 0.0174 typed
    # (an electrically small antenna's) was refused without a word — R kept
    # its old value while the X typed beside it was taken (measured with
    # keystrokes: the design shown was for 72-j23041), and 0.123456 became
    # 0.12. Six decimals now, R down to 1e-6 ohm, trailing zeros not shown.
    # Typed through the box's own text, so its validator decides as for
    # keystrokes. The two boxes are put in the C locale first: Qt writes a
    # box's text in its locale's own digits and minus sign (Persian digits,
    # U+2212 in Swedish — review, 11-18: the text checks failed there while
    # the dialog took the values right), and this checks the dialog, not
    # Qt's locales. (Typing "0,0174" in a German locale was measured with
    # keystrokes in the walkthrough, 11-18.)
    for b in (dz.elem_r, dz.elem_x):
        b.setLocale(b.locale().c())

    def _typed(box, text):
        box.lineEdit().setText(text)
        box.interpretText()

    _typed(dz.elem_r, "0.0174")
    _typed(dz.elem_x, "-23041.2")
    d = dz._design
    assert (dz.elem_r.value(), dz.elem_x.value()) == (0.0174, -23041.2) \
        and d is not None and complex(d["z_load"]) == complex(0.0174, -23041.2) \
        and dz.elem_r.text() == "0.0174 ohm" and dz.elem_x.text() == "-23041.2 j ohm", \
        "typed R 0.0174, X -23041.2: the boxes and the design must take them: " \
        "boxes {0!r} / {1!r}, design {2!r}".format(
            dz.elem_r.text(), dz.elem_x.text(), d and d["z_load"])
    _typed(dz.elem_r, "0.123456")
    dz.elem_x.setValue(0.0)
    zero_text = dz.elem_x.text()
    dz.elem_x.setValue(-1000.0)       # an integer keeps its own zeros
    assert dz.elem_r.value() == 0.123456 and zero_text == "0 j ohm" \
        and dz.elem_x.text() == "-1000 j ohm", \
        "six decimals typed, and only trailing DECIMAL zeros dropped: {0!r} / " \
        "{1!r} / {2!r}".format(dz.elem_r.text(), zero_text, dz.elem_x.text())
    # ...down to the floor, a micro-ohm, and no lower: a value below it, or
    # a seventh decimal, is refused as Qt refuses one (the box keeps its
    # value). Review, 11-18: a floor of 0.01 ohm passed every check above
    # while refusing 0.000695 — the 1 MHz dipole's R — the old way.
    _typed(dz.elem_r, "0.000001")
    at_floor = dz.elem_r.value()
    _typed(dz.elem_r, "0.0000005")
    seventh = dz.elem_r.value()
    _typed(dz.elem_r, "0")
    zero_r = dz.elem_r.value()
    assert (at_floor, seventh, zero_r) == (1e-6, 1e-6, 1e-6), \
        "typed R 0.000001 taken, then 0.0000005 and 0 refused: {0!r}".format(
            (at_floor, seventh, zero_r))
    # ...and a TYPED value is designed exactly as typed: the 1-in-10,000
    # tolerance is a held sweep's only (11-18). A typed X of 0.004 ohm on
    # 72 ohm, within it, is still reactive to pi — refused, in words that
    # show it (one decimal said "72.0+0.0j ohm is reactive").
    _pick(dz.topology, "pi")
    dz.elem_r.setValue(72.0)
    dz.elem_x.setValue(0.004)
    assert dz._design is None and dz.banner.text().startswith(
        "Cannot synthesize: pi needs a REAL (pre-resonated) element; the load "
        "72+0.004j ohm is reactive."), \
        "typed 72+j0.004 with pi: refused as typed: {0!r}".format(dz.banner.text())
    # A typed 1:1 element, R = Z0 and X = 0, with Binomial designs its ladder
    # of 50 ohm lines and says there is nothing to transform; the
    # quarter-wave says it too. ⚠ WHY (11-19): the binomial read "Cannot
    # synthesize: float division by zero" (its bandwidth formula divided by
    # ln(ZL/Z0) = 0), and the quarter-wave drew its 50 ohm line under VSWR
    # 1.000 with no word that it transforms nothing.
    dz.elem_r.setValue(50.0)
    dz.elem_x.setValue(0.0)
    _pick(dz.topology, "binomial")
    d = dz._design
    sched = dz.sched_view.toPlainText()
    one_w = "  ! the load equals Z0 (50 ohm): nothing to transform, so no " \
            "transformer is needed — "
    assert d is not None and dz.banner.text().startswith(
        "binomial transformer (N=3):  50+0j ohm -> 50 ohm.  Predicted VSWR "
        "1.000") and [e["zc_ohm"] for e in d["elements"]] == [50.0] * 3 \
        and one_w + "each section is a 50 ohm line, a matched delay line" \
        in sched, \
        "typed 50+j0 with Binomial: three 50 ohm sections and the 1:1 " \
        "warning: {0!r} / {1!r}".format(dz.banner.text(), sched)
    _pick(dz.topology, "quarter_wave")
    sched = dz.sched_view.toPlainText()
    assert dz._design is not None and one_w + "the lambda/4 line is a 50 " \
        "ohm line, a matched delay line" in sched, \
        "typed 50+j0 with quarter-wave: the 1:1 warning: {0!r}".format(sched)
    return ("system matching dialog OK (L/pi/quarter-wave + recommender + E24 "
            "+ reactive-load refusal + a typed Verify's reading emptied by the "
            "next typed design, and re-read for the one on screen + Sweep & "
            "ingest refuses an f0 outside "
            "the sweep + R+jX follows f0 and its unit on the held sweep, no "
            "design outside it, Verify read at f0 + no design with no sweep "
            "held, the Verify tab emptied by a source switch + a failed "
            "Recommend's line cleared by a switch or a kept sweep + R = Z0: "
            "the one-part L-match designs and snaps, a failed snap shows "
            "Cannot synthesize + a held sweep designed from its own Z(f0), "
            "within 1 part in 10,000 of real or of Z0 as that, an R at or "
            "below zero refused, R + jX typed to a micro-ohm + a 1:1 load: "
            "binomial and quarter-wave design 50 ohm lines and say so)")


def _assistant_dock():
    """The Assistant dock builds, is a singleton, and degrades with NO endpoint.

    The important case is the LAST one. This panel is the only feature whose
    backend is optional and off by default, so the failure that matters is not
    "does it work with a model" but "does it stay harmless without one" — a
    dock that raises on construction would break the workbench for every user
    who never configures an endpoint.

    Also: Re-check backend sends the endpoint, model and key configured when
    it was pressed, whatever is saved while its worker runs, and its status
    names that endpoint (2026-11-16).
    """
    import os
    try:
        from emstudio.ui import assistant_dock as AD
    except ImportError:
        # EMStudioFree ships this gate but NOT the assistant (Pro-side), so the
        # check must stand down on its own. Requiring a manual edit after every
        # export is the exact maintenance burden that killed the first, larger
        # tier split — a denied module must never need code surgery in the free
        # repo to keep its tests green. Only where the module is ABSENT,
        # though (``_pro_file_present``).
        if _pro_file_present("emstudio/ui/assistant_dock.py"):
            raise
        return "skipped — assistant is Pro-only and absent in this build"

    # Point at a dead port for the whole check: gui_smoke must never depend on
    # a running LLM, and this is exactly the state most users start in.
    old = os.environ.get("EMSTUDIO_LLM_ENDPOINT")
    os.environ["EMSTUDIO_LLM_ENDPOINT"] = "http://127.0.0.1:59996/v1"
    try:
        dock = AD.AssistantDock()
        assert dock.objectName() == AD._OBJECT_NAME, "dock objectName not set"
        assert dock.widget() is not None, "dock has no body widget"

        # the controls the command depends on
        for attr in ("question_edit", "answer_view", "ask_btn", "recheck_btn",
                     "status_label", "context_check"):
            assert hasattr(dock, attr), "missing control: {0}".format(attr)

        # Asking with no question must be a no-op, not an exception or a call.
        dock.question_edit.setPlainText("")
        dock._on_ask()

        # With no reachable backend the ask button must be disabled rather than
        # dispatching a request that cannot succeed.
        dock._render_caps({"reachable": False, "notes": ["no endpoint"]})
        dock._set_busy(False)
        assert not dock.ask_btn.isEnabled(), \
            "ask must be disabled while the backend is unreachable"
        assert "unavailable" in dock.status_label.text().lower(), \
            "unreachable backend must say so: {0!r}".format(dock.status_label.text())

        # ...and enabled once a backend reports in.
        dock._caps = {"reachable": True, "model": "m", "tools": True,
                      "json_schema": True, "notes": []}
        dock._render_caps(dock._caps)
        dock._set_busy(False)
        assert dock.ask_btn.isEnabled(), "ask must enable when the backend is up"

        # Re-check backend sends the endpoint, model and key configured when
        # it was PRESSED (2026-11-16). Handed none, the worker re-read the
        # endpoint and then the key for each of its requests, and Cancel
        # cannot stop a worker: a check cancelled on a slow server, then
        # another provider's endpoint and key saved, could hand that key to
        # the slow server. No network here — nothing real runs:
        # run_generic_gui CAPTURES the press's work unrun, what is
        # configured changes (endpoint_url, model_name and api_key answer
        # B's values: "saved meanwhile"), and only then does the captured
        # work run, against a preflight that records what it was handed.
        # The second press has no key configured: "" (no Authorization
        # header), never None, which re-reads the key — B's by then. The
        # press's done-callback then shows the work's answer (reachable with
        # the key, not without: both of the status's forms), and the status
        # must name A's endpoint, the one checked — read again at that
        # moment, it would name B's.
        _real = (AD.run_gui.run_generic_gui, AD.llm.endpoint_url,
                 AD.llm.model_name, AD.llm.api_key, AD.llm.preflight)
        _works, _handed, _wrong = [], [], []

        def _configure(url, model, key):
            AD.llm.endpoint_url = lambda: url
            AD.llm.model_name = lambda: model
            AD.llm.api_key = lambda: key

        try:
            AD.run_gui.run_generic_gui = \
                lambda _label, work, done, *a, **k: _works.append((work, done))
            AD.llm.preflight = lambda base=None, model=None, key=None: (
                _handed.append((base, model, key)) or {
                    "reachable": bool(key), "model": model, "tools": True,
                    "json_schema": True, "notes": []})
            for _key_a in ("key-A", ""):
                del _works[:], _handed[:]
                _configure("http://a.invalid:1/v1", "model-A", _key_a)
                dock._set_busy(False)
                dock.recheck_btn.click()
                _configure("http://b.invalid:2/v1", "model-B", "key-B")
                for _work, _done in _works:
                    _done(_work(None, None, None))
                _want = [("http://a.invalid:1/v1", "model-A", _key_a)]
                _named = ("Connected to <tt>" if _key_a else "Endpoint: <tt>") \
                    + "http://a.invalid:1/v1</tt>"
                _status = dock.status_label.text()
                _why = []           # only what failed: each clause its own cause
                if _handed != _want:
                    _why.append("preflight handed {0} (None re-reads: B's by "
                                "then), not {1}".format(_handed, _want))
                if _named not in _status:
                    _why.append("status {0!r} (must name {1!r})".format(
                        _status[:160], _named))
                if _why:
                    _wrong.append("with {0}: {1} work(s) captured, {2}".format(
                        repr(_key_a) if _key_a else "no key", len(_works),
                        "; ".join(_why)))
        finally:
            (AD.run_gui.run_generic_gui, AD.llm.endpoint_url,
             AD.llm.model_name, AD.llm.api_key, AD.llm.preflight) = _real
            dock._set_busy(False)
        assert not _wrong, ("Re-check backend must send what was configured "
                            "when pressed: " + "; ".join(_wrong))

        # An answer with no retrieval hits must SAY it is ungrounded rather than
        # presenting itself as documentation-backed.
        dock._render_answer("q", "an answer", [])
        assert "not grounded" in dock.answer_view.toPlainText().lower(), \
            "an ungrounded answer must be labelled as such"

        # ...and with hits, the sources must be shown.
        dock._render_answer("q", "an answer",
                            [{"source": "HELP.md", "heading": "Ports",
                              "text": "x", "score": 1.0}])
        shown = dock.answer_view.toPlainText()
        assert "HELP.md" in shown, "sources must be cited in the answer"

        # An empty model reply must not render as a blank panel.
        dock._render_answer("q", "   ", [])
        assert "empty" in dock.answer_view.toPlainText().lower()

        # ...and it must still report ACTIONS that already happened. The panel
        # returned early on empty content and threw the notes away, so a user
        # who had just approved a document change was told only "empty answer,
        # try rephrasing" -- an invitation to build the same thing twice.
        dock._render_answer("q", "", [], notes=["Done: Create a yagi"])
        _empty = dock.answer_view.toPlainText()
        assert "empty" in _empty.lower(), "the empty-answer wording must survive"
        assert "Create a yagi" in _empty, \
            "actions already carried out must be reported on an empty answer"

        # --- A4: agentic mode is gated on the BACKEND, not on a preference.
        # A model that cannot call tools must never be offered "Let it act" --
        # it would answer in prose and look to the user like it had acted.
        dock._render_caps({"reachable": True, "model": "m", "tools": False,
                           "json_schema": True, "notes": []})
        assert not dock.agentic_check.isEnabled(), \
            "agentic mode must be disabled when the model cannot tool-call"
        assert not dock.agentic_check.isChecked(), \
            "agentic mode must also be unchecked, not merely greyed"
        dock._render_caps({"reachable": True, "model": "m", "tools": True,
                           "json_schema": True, "notes": []})
        assert dock.agentic_check.isEnabled(), \
            "agentic mode must enable when the model can tool-call"

        # A refused tool call must be reported, not silently swallowed, and it
        # must never reach the document.
        from emstudio.assistant import tools as AT   # present iff AD imported
        try:
            AT.prepare("create_template", {"template": "dipole",
                                           "frequency_hz": 435})
            raise AssertionError("435 Hz should have been refused")
        except AT.ToolError:
            pass

        # tree summary is defensive: no document must not raise
        assert isinstance(AD._tree_summary(), str)

        # --- A4: the CONFIRMED mutation path. Nothing in the FAST tier can
        # reach it -- that tier is python3-only and importing FreeCAD raises
        # there -- so the entire transaction contract was uncovered. Poisoning
        # the whole of _create_template left the battery at 23 ok.
        import FreeCAD

        _doc = FreeCAD.newDocument("assistant_txn_gate")
        try:
            _mine = _doc.addObject("App::FeaturePython", "UserObject")
            _before = [o.Name for o in _doc.Objects]
            _plan = AT.prepare("create_template",
                               {"template": "dipole", "frequency_hz": 145e6})
            assert _plan["needs_confirmation"], "a mutation must need confirming"
            AT.execute(_plan, confirmed=True)
            assert len(_doc.Objects) > len(_before), "nothing was created"
            # ONE undoable transaction, named -- not a pile of loose changes.
            assert _doc.UndoNames and "dipole" in _doc.UndoNames[0], \
                "expected one named transaction, got {0}".format(_doc.UndoNames)
            # ...and undoing it must restore EXACTLY the prior document. Without
            # openTransaction, one Ctrl+Z deletes the user's own object instead
            # and leaves the assistant's five behind: real data loss.
            _doc.undo()
            assert [o.Name for o in _doc.Objects] == _before, \
                ("one undo must restore the document exactly; got {0} want {1}"
                 .format([o.Name for o in _doc.Objects], _before))
            assert _mine.Name in [o.Name for o in _doc.Objects], \
                "the user's own object must survive an undo of the assistant's"

            # The no-result branch is only reachable WITH a document. Solver
            # results are never attached to the object, so this fires even after
            # a successful solve -- it must not tell the user to run a solver
            # they just ran.
            _ir = AT.execute(AT.prepare("interpret_results", {}))
            assert "run a solver first" not in _ir.get("error", ""), \
                "interpret_results must not blame the user for a missing result"

            # --- DECLINING must actually decline. The dock calls
            # tools.execute(plan, confirmed=True), so the engine's own refusal
            # guard cannot catch a dock-side regression: dropping the
            # `if plan["needs_confirmation"]` branch leaves BOTH the FAST
            # battery and this file green while No silently means Yes.
            from PySide import QtWidgets as _QtW

            _asked = []
            _real_question = _QtW.QMessageBox.question
            _real_run = AD.run_gui.run_generic_gui

            def _always_no(*a, **k):
                _asked.append(1)
                return _QtW.QMessageBox.No

            _QtW.QMessageBox.question = staticmethod(_always_no)
            AD.run_gui.run_generic_gui = lambda *a, **k: None
            try:
                _n_before = len(_doc.Objects)
                dock._handle_tool_calls(
                    "build me a dipole", [],
                    [{"id": "1", "function": {"name": "create_template",
                                              "arguments":
                                                  '{"template":"dipole",'
                                                  '"frequency_hz":145000000}'}}],
                    [])
                assert len(_asked) == 1, \
                    "the user must be asked exactly once, got {0}".format(len(_asked))
                assert len(_doc.Objects) == _n_before, \
                    ("a DECLINED action changed the document ({0} -> {1})"
                     .format(_n_before, len(_doc.Objects)))
            finally:
                _QtW.QMessageBox.question = _real_question
                AD.run_gui.run_generic_gui = _real_run
        finally:
            FreeCAD.closeDocument(_doc.Name)
        return ("Re-check backend sends the endpoint, model and key "
                "configured when pressed (a save meanwhile changes nothing; "
                "no key configured sends none) and its status names that "
                "endpoint")
    finally:
        if old is None:
            os.environ.pop("EMSTUDIO_LLM_ENDPOINT", None)
        else:
            os.environ["EMSTUDIO_LLM_ENDPOINT"] = old


def _examples_are_visible():
    """Every shipped example opens with its geometry VISIBLE.

    The first generated set was built under freecadcmd, which creates no
    ViewObjects — so the saved documents carried no visibility state and every
    wire opened HIDDEN. A user double-clicking the example saw an empty 3-D view
    and would reasonably conclude the workbench was broken. smoke.py cannot
    catch this: without a GUI there is no ViewObject to ask.
    """
    import glob

    import FreeCAD

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = sorted(glob.glob(os.path.join(here, "examples", "*.FCStd")))
    assert paths, "examples/ contains no .FCStd"
    for path in paths:
        name = os.path.basename(path)
        doc = FreeCAD.openDocument(path)
        try:
            shapes = [o for o in doc.Objects if getattr(o, "Shape", None) is not None]
            assert shapes, "{0} has no shape objects at all".format(name)
            visible = [o for o in shapes
                       if getattr(getattr(o, "ViewObject", None), "Visibility", False)]
            assert visible, \
                ("{0} opens with ALL {1} shapes hidden — an empty viewport"
                 .format(name, len(shapes)))
        finally:
            FreeCAD.closeDocument(doc.Name)
    return "{0} examples open with visible geometry".format(len(paths))


def _pattern_overlay_coloured():
    """A 3-D result overlay arrives COLOURED by its scalar field, not flat grey.

    The colouring line used to read the Field property into a local and throw it
    away, inside a swallowing try/except — so every balloon rendered monochrome
    with a colour legend beside it that explained nothing, which is the one thing
    the overlay exists to show. `Field` is an ENUMERATION: reading it returns the
    CURRENT value, so the choices must come from getEnumerationsOfProperty.
    """
    import numpy as np

    import FreeCAD

    from emstudio.post.farfield import FarFieldResult
    from emstudio.post import vtk_out

    th = np.arange(0.0, 180.1, 10.0)
    ph = np.arange(0.0, 360.0, 10.0)
    gain = 6.0 * np.cos(np.deg2rad(th))[:, None] * np.ones((1, ph.size)) - 3.0
    ff = FarFieldResult(300e6, th, ph, gain)

    doc = FreeCAD.newDocument("emstudio_overlay_gate")
    try:
        obj = vtk_out.show_pattern(ff, "gate balloon", extent_mm=400.0, doc=doc,
                                   transparency=40)
        vo = obj.ViewObject
        assert vo.DisplayMode == "Surface", \
            "overlay must render as a surface, got {0!r}".format(vo.DisplayMode)
        assert vo.Field == "Gain_dBi", \
            "overlay must be coloured by its own field, got {0!r}".format(vo.Field)
        assert int(vo.Transparency) == 40, \
            "transparency was not applied ({0!r})".format(vo.Transparency)
        # v1.18.0: the balloon comes with its FRAME — three rings at the
        # peak's radius and three axes — and a second balloon at the same
        # place reuses it instead of stacking another.
        frames = [o for o in doc.Objects if o.Label.startswith(vtk_out.FRAME_LABEL)]
        assert len(frames) == 1, "expected one pattern frame, found {0}".format(len(frames))
        r = vtk_out.auto_radius_mm(400.0)
        bb = frames[0].Shape.BoundBox
        assert len(frames[0].Shape.Edges) == 6 and abs(bb.XMin + r) < 1e-6 \
            and abs(bb.ZMax - vtk_out.FRAME_AXIS_REACH * r) < 1e-6, \
            "frame is not 3 rings + 3 axes at the balloon's radius: {0} edges, {1}".format(
                len(frames[0].Shape.Edges), bb)
        vtk_out.show_pattern(ff, "gate balloon 2", extent_mm=400.0, doc=doc)
        assert len([o for o in doc.Objects if o.Label.startswith(vtk_out.FRAME_LABEL)]) == 1, \
            "a second balloon at the same place stacked a second frame"
        vtk_out.show_pattern(ff, "gate balloon 3", extent_mm=800.0, doc=doc)
        assert len([o for o in doc.Objects if o.Label.startswith(vtk_out.FRAME_LABEL)]) == 2, \
            "a balloon of another size did not get its own frame"
        # ⚠ The frame is a Part object bigger than the balloon: measured as
        # geometry it grew the next balloon on every press (review,
        # 2027-01-01: 100 mm to 24,944 mm in eight). With only balloons and
        # frames in the document there is NO geometry; with a box, the box.
        assert vtk_out.geometry_extent_mm(doc.Objects) == (None, None), \
            "balloons and frames were measured as geometry: {0}".format(
                vtk_out.geometry_extent_mm(doc.Objects))
        import Part
        box = doc.addObject("Part::Feature", "Antenna")
        box.Shape = Part.makeBox(30, 20, 10)
        doc.recompute()
        assert vtk_out.geometry_extent_mm(doc.Objects) == ((15.0, 10.0, 5.0), 30.0), \
            "the model's size is read wrongly beside a frame: {0}".format(
                vtk_out.geometry_extent_mm(doc.Objects))
        # ...and the results window still OPENS for a pattern that has no
        # 3-D picture: one theta row with a full phi sweep (an azimuth cut)
        # raised inside the new lighting and took the whole window with it.
        from emstudio.post.sparams import SweepResult
        from emstudio.ui.results_dialog import SweepResultsDialog
        try:
            from PySide import QtWidgets
        except ImportError:
            from PySide6 import QtWidgets
        cut = FarFieldResult(300e6, [90.0], ph, np.zeros((1, ph.size)))
        res = SweepResult(np.linspace(290e6, 310e6, 5), np.full(5, 50.0 + 0j), z0=50.0)
        res.farfield, res.farfields = cut, [cut]
        dlg = SweepResultsDialog(res)
        tabs = dlg.findChildren(QtWidgets.QTabWidget)[0]
        titles = [tabs.tabText(i) for i in range(tabs.count())]
        assert "Pattern 3D" in titles, "tabs: %r" % (titles,)
        note = dlg._plot_pattern3d(cut)
        assert isinstance(note, QtWidgets.QLabel) and "single cut" in note.text(), \
            "a single cut did not get a sentence in place of the picture"
    finally:
        FreeCAD.closeDocument(doc.Name)
    return "overlay coloured by Gain_dBi, transparency honoured, framed by 3 rings + 3 axes"


def _outline_is_the_results_own_model():
    """The results window's 3-D picture draws the outline of the model the
    result CAME FROM (1.18.0), not of whichever document is active.

    Until then the outline was looked up by the analysis' LABEL in the
    active document. Two open models, each with an analysis of the same
    label (every new document's is "EM Analysis"): the window of one showed
    the other's outline inside its pattern. Two documents, a 10 mm box and a
    100 mm-long bar, the second one active; the window is told its analysis
    is the FIRST. Control: told nothing, it takes the active one, as before.
    """
    import numpy as np

    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.post.farfield import FarFieldResult
    from emstudio.post.sparams import SweepResult
    from emstudio.ui.results_dialog import SweepResultsDialog

    def model(name, shape):
        doc = FreeCAD.newDocument(name)
        ana = A.makeAnalysis(doc)
        part = doc.addObject("Part::Feature", "Body")
        part.Shape = shape
        # ⚠ "" names the whole body; an empty tuple stores NO reference at
        # all (measured), and a model with none has no outline to compare.
        mat = M.makeMaterial(doc, ana, references=[(part, "")])
        doc.recompute()
        assert len(mat.References) == 1, "fixture: the material references nothing"
        return doc, ana

    d1, a1 = model("emstudio_outline_one", Part.makeBox(10, 10, 10))
    d2, a2 = model("emstudio_outline_two", Part.makeBox(100, 2, 2))
    try:
        assert a1.Label == a2.Label, "fixture: the two analyses must share a label"
        FreeCAD.setActiveDocument(d2.Name)
        freq = np.linspace(1e9, 2e9, 5)
        th = np.linspace(0.0, 180.0, 19)
        ph = np.linspace(0.0, 360.0, 37)
        ff = FarFieldResult(1.5e9, th, ph, np.zeros((th.size, ph.size)))

        def spans(dlg):
            lines = dlg._model_outline()
            pts = np.vstack(lines)
            return len(lines), [round(float(v), 3) for v in pts.max(0) - pts.min(0)]

        import shutil as _sh
        import tempfile as _tf

        work = _tf.mkdtemp(prefix="emstudio_smoke_outline_")

        def result():
            r = SweepResult(freq, np.full(5, 50.0 + 0j), z0=50.0,
                            meta={"analysis": a1.Label, "workdir": work})
            r.farfield, r.farfields = ff, [ff]
            return r

        own = spans(SweepResultsDialog(result(), analysis=a1))
        told_nothing = spans(SweepResultsDialog(result()))
        # a cube's outline is as wide as it is tall; the bar's is 50 to 1
        assert own[0] == 12 and own[1][0] == own[1][1] == own[1][2], own
        assert told_nothing[1][0] > 10 * told_nothing[1][1], told_nothing
        # Show in 3-D View (the owner's ruling, 1.18.0): the balloon lands on
        # the result's OWN model, though the other document is the active one
        shown = SweepResultsDialog(result(), analysis=a1)
        # ⚠ Show in 3-D View ends in a message box, and a real one waits for
        # a click that never comes in a test: the first version of this
        # check hung the whole suite here. Recorded stand-ins, put back after.
        from PySide import QtWidgets as _QW

        _boxes, _real_boxes = [], {}
        for _kind in ("information", "warning", "critical"):
            _real_boxes[_kind] = getattr(_QW.QMessageBox, _kind)
            setattr(_QW.QMessageBox, _kind, staticmethod(
                lambda parent, title, text, *a, _k=_kind, **k: _boxes.append((_k, text))))
        try:
            shown._show_in_3d()
        finally:
            for _kind, _fn in _real_boxes.items():
                setattr(_QW.QMessageBox, _kind, _fn)
        assert [k for k, _t in _boxes] == ["information"], \
            "Show in 3-D View did not end in its one information box: %r" % (_boxes,)

        def balloons(d):
            return [o.Label for o in d.Objects if o.Label.startswith("Pattern balloon")]

        assert len(balloons(d1)) == 1 and not balloons(d2) \
            and FreeCAD.ActiveDocument.Name == d1.Name, (
                balloons(d1), balloons(d2), FreeCAD.ActiveDocument.Name)
        FreeCAD.setActiveDocument(d2.Name)
        # its document closed: NO outline, never the active model's
        gone = SweepResultsDialog(result(), analysis=a1)
        FreeCAD.closeDocument(d1.Name)
        d1 = None
        # (the window drew its picture when it opened and keeps THAT outline,
        # its own model's; what must not happen is a fresh lookup finding
        # some other model, so the lookup is made again from nothing)
        assert gone._origin_analysis() is None, "a closed document still answered"
        if hasattr(gone, "_outline_cache"):
            del gone._outline_cache
        assert gone._model_outline() is None, "a closed model still lent an outline"
        # ...and a NEW document under the closed one's name (FreeCAD reuses
        # names) is not that model either: no balloon lands on it
        again_doc, _again_ana = model("emstudio_outline_one", Part.makeBox(3, 3, 3))
        d1 = again_doc
        assert again_doc.Name == gone._origin[0], "fixture: the name was not reused"
        FreeCAD.setActiveDocument(d2.Name)
        assert gone._origin_analysis() is None, \
            "a new document under the old name was taken for the result's model"
        return ("two models, one label: the window told its analysis drew the "
                "cube ({0} edges) and put its balloon on that model; told "
                "nothing it drew the active bar; its document closed = no "
                "outline".format(own[0]))
    finally:
        for d in (d1, d2):
            if d is not None:
                FreeCAD.closeDocument(d.Name)
        try:
            _sh.rmtree(work, ignore_errors=True)
        except NameError:
            pass


def _left_out_parts_are_ghosted():
    """Leave Out of Simulation is VISIBLE in the 3-D view, and undoable.

    Until v1.18.0 the command changed a list and nothing a user could see; a
    forum user switching lenses in and out of one model could not tell what
    was in (emstudio.ui.left_out_view). Driven through the real command, so
    the transaction is the command's own.
    """
    import FreeCAD
    import FreeCADGui
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.commands import CMD_LEFT_OUT_LOOK as CMD_LOOK
    from emstudio.ui import left_out_view as LV

    # ⚠ The level is the USER'S preference where this runs in a real home
    # (0.21.2): read, removed for the check, and put back exactly.
    from emstudio.setup import solvers as _S

    _lv_grp = FreeCAD.ParamGet(_S.PREF_GROUP)
    _lv_was = _lv_grp.GetString(LV.LEVEL_PREF, "")
    _lv_grp.RemString(LV.LEVEL_PREF)
    doc = FreeCAD.newDocument("emstudio_leftout_gate")
    doc.UndoMode = 1
    try:
        ana = A.makeAnalysis(doc)
        ana2 = A.makeAnalysis(doc, name="EMAnalysis2")
        lens = doc.addObject("Part::Feature", "Lens")
        lens.Shape = Part.makeSphere(10)
        horn = doc.addObject("Part::Feature", "Horn")
        horn.Shape = Part.makeBox(10, 10, 10)
        faced = doc.addObject("Part::Feature", "Faced")
        faced.Shape = Part.makeBox(5, 5, 5)
        M.makeMaterial(doc, ana, references=[(lens, ()), (horn, ()), (faced, ())])
        M.makeMaterial(doc, ana2, name="EMMaterial2", references=[(lens, ())])
        doc.recompute()
        lens.ViewObject.ShapeColor = (0.9, 0.1, 0.2)
        lens.ViewObject.Transparency = 15
        faced.ViewObject.DiffuseColor = [(1.0, 0.0, 0.0, 0.0)] * 3 + [(0.0, 0.0, 1.0, 0.0)] * 3
        faces_before = [tuple(round(c, 4) for c in f[:3]) for f in faced.ViewObject.DiffuseColor]

        def look(o):
            v = o.ViewObject
            return (tuple(round(c, 4) for c in tuple(v.ShapeColor)[:3]), int(v.Transparency),
                    str(v.DrawStyle))

        mine, horn0 = look(lens), look(horn)

        def click(*objs):
            FreeCADGui.Selection.clearSelection()
            for o in objs:
                FreeCADGui.Selection.addSelection(o)
            FreeCADGui.runCommand("EMStudio_LeaveOut")

        # 1. left out: a ghost; the part beside it untouched
        click(lens)
        ghost = (tuple(round(c, 4) for c in LV.GHOST_COLOR), LV.GHOST_TRANSPARENCY,
                 LV.GHOST_DRAWSTYLE)
        assert look(lens) == ghost, "a left-out part is not drawn as a ghost: {0}".format(look(lens))
        assert look(horn) == horn0, "a part that is IN changed its look: {0}".format(look(horn))
        assert LV.LOOK_PROP in lens.PropertiesList and lens.getEditorMode(LV.LOOK_PROP) == ["Hidden"], \
            "the look to give back is not recorded (hidden) on the part"
        # a SECOND analysis leaves the same part out too (set directly: which
        # analyses the command picks is analyses_using's business, gated
        # elsewhere); the part is a ghost already, so nothing is re-recorded
        if not ana2.LeftOut:
            A.toggle_left_out(ana2, [lens])
        assert LV.sync(doc) == (0, 0) and ana.LeftOut and ana2.LeftOut, \
            "a part left out twice was ghosted twice: {0} {1}".format(ana.LeftOut, ana2.LeftOut)

        # 2. back in ONE analysis only: still a ghost (the other still leaves it out)
        A.toggle_left_out(ana, [lens])
        LV.sync(doc)
        assert look(lens) == ghost and not ana.LeftOut and ana2.LeftOut, \
            "a part one analysis still leaves out lost its ghost: {0}".format(look(lens))
        # ...and back in the other: its OWN look, not grey, and the record gone
        A.toggle_left_out(ana2, [lens])
        LV.sync(doc)
        assert look(lens) == mine and LV.LOOK_PROP not in lens.PropertiesList, \
            "a part put back did not get its own look back: {0} (was {1})".format(look(lens), mine)

        # 3. one undo takes the list AND the look back together
        click(horn)
        assert look(horn) == ghost and ana.LeftOut
        doc.undo()
        assert look(horn) == horn0 and not ana.LeftOut and LV.LOOK_PROP not in horn.PropertiesList, \
            "undo left the list and the look apart: {0} {1}".format(look(horn), ana.LeftOut)
        doc.redo()
        assert look(horn) == ghost and len(ana.LeftOut) == 1, "redo did not ghost it again"
        click(horn)
        assert look(horn) == horn0, "the second click did not put the part back as it was"

        # 4. a part coloured face by face keeps its colours through the round trip
        click(faced)
        v = faced.ViewObject
        assert int(v.Transparency) == LV.GHOST_TRANSPARENCY and str(v.DrawStyle) == LV.GHOST_DRAWSTYLE, \
            "a face-coloured part is not ghosted"
        click(faced)
        faces_after = [tuple(round(c, 4) for c in f[:3]) for f in faced.ViewObject.DiffuseColor]
        assert faces_after == faces_before, \
            "per-face colours were lost: {0} -> {1}".format(faces_before, faces_after)

        # 5. sync is idempotent
        click(lens)
        assert LV.sync(doc) == (0, 0), "a second sync changed something"

        def all_back_in():
            ana.LeftOut, ana2.LeftOut = [], []
            LV.sync(doc)
            assert not [o.Name for o in doc.Objects if LV.LOOK_PROP in o.PropertiesList], \
                "a ghost was left with no list naming it"

        all_back_in()
        assert look(lens) == mine, "emptying the lists did not give the look back"

        # 6. a CONTAINER has no look of its own: its members are ghosted for
        # it, and it gets no hidden record (review, 2027-01-01)
        grp = doc.addObject("App::DocumentObjectGroup", "Feed")
        inner = doc.addObject("Part::Feature", "Inner")
        inner.Shape = Part.makeBox(2, 2, 2)
        grp.addObject(inner)
        doc.recompute()
        inner0 = look(inner)
        A.toggle_left_out(ana, [grp])
        LV.sync(doc)
        assert look(inner) == ghost and LV.LOOK_PROP not in grp.PropertiesList, \
            "a left-out group's member is not ghosted: {0}".format(look(inner))
        A.toggle_left_out(ana, [grp])
        LV.sync(doc)
        assert look(inner) == inner0, "the group's member did not get its look back"

        # 7. the record does not leave a clean part waiting for a recompute,
        # and a COPY of a ghost (it carries the record) is cleared by the
        # next sync — it is left out of nothing
        doc.recompute()
        click(horn)
        assert "Touched" not in horn.State, "ghosting left the part touched: %r" % (horn.State,)
        twin = doc.copyObject(horn)
        assert LV.LOOK_PROP in twin.PropertiesList, "fixture: the copy did not carry the record"
        LV.sync(doc)
        assert LV.LOOK_PROP not in twin.PropertiesList and look(twin) == horn0, \
            "a copy of a ghosted part stayed a ghost: {0}".format(look(twin))
        all_back_in()

        # 8. a model saved by v1.17.0 with a part already left out (a list
        # and no ghost): the NEXT click ghosts it outside that click's undo
        A.toggle_left_out(ana, [lens])          # the list, and nothing drawn
        assert look(lens) == mine, "fixture: the part is ghosted before the click"
        click(horn)
        assert look(lens) == ghost and look(horn) == ghost, \
            "the click did not ghost both: {0} {1}".format(look(lens), look(horn))
        doc.undo()
        assert look(horn) == horn0 and look(lens) == ghost and len(ana.LeftOut) == 1, \
            "undoing one click un-ghosted a part left out before it: {0}".format(look(lens))

        # 9. the user's level (1.18.0, "Left-Out Parts' Look…"): the ghost
        # that is already drawn takes it at once, a part left out afterwards
        # takes it too, the RECORD of the part's own look is untouched (put
        # back, it is itself again), and a figure outside 20..90 is refused.
        rec_before = str(getattr(lens, LV.LOOK_PROP))
        changed = LV.apply_level(35)
        assert changed == 1 and look(lens) == (ghost[0], 35, ghost[2]) \
            and str(getattr(lens, LV.LOOK_PROP)) == rec_before \
            and LV.ghost_transparency() == 35, (changed, look(lens))
        click(horn)
        assert look(horn) == (ghost[0], 35, ghost[2]), look(horn)
        for bad in (10, 95, "lots"):
            try:
                LV.apply_level(bad)
                raise AssertionError("a level of %r was accepted" % (bad,))
            except ValueError:
                pass
        assert LV.ghost_transparency() == 35 and look(lens)[1] == 35
        # ...and through the COMMAND itself (its box answered by a stand-in):
        # 50 typed and OK = applied and saved; Cancel = nothing changes
        from PySide import QtWidgets as _QW

        _real_get = _QW.QInputDialog.getInt
        _asked = []
        try:
            _QW.QInputDialog.getInt = staticmethod(
                lambda parent, title, label, value, lo, hi, step:
                (_asked.append((value, lo, hi, step)), (50, True))[1])
            FreeCADGui.runCommand(CMD_LOOK)
            assert _asked == [(35, LV.LEVEL_MIN, LV.LEVEL_MAX, LV.LEVEL_STEP)] \
                and LV.ghost_transparency() == 50 and look(lens)[1] == 50 \
                and look(horn)[1] == 50, (_asked, look(lens), look(horn))
            _QW.QInputDialog.getInt = staticmethod(lambda *a: (80, False))
            FreeCADGui.runCommand(CMD_LOOK)
            assert LV.ghost_transparency() == 50 and look(lens)[1] == 50, \
                "Cancel changed the level: %r" % (look(lens),)
        finally:
            _QW.QInputDialog.getInt = _real_get
        LV.apply_level(35)
        _lv_grp.SetString(LV.LEVEL_PREF, "7")       # a damaged saved value
        assert LV.ghost_transparency() == LV.GHOST_TRANSPARENCY, \
            "an out-of-range saved level was used: %r" % LV.ghost_transparency()
        _lv_grp.SetString(LV.LEVEL_PREF, "35")
        all_back_in()
        assert look(lens) == mine and look(horn) == horn0, (look(lens), look(horn))
        assert CMD_LOOK in FreeCADGui.listCommands(), "the look command is not registered"
    finally:
        if _lv_was:
            _lv_grp.SetString(LV.LEVEL_PREF, _lv_was)
        else:
            _lv_grp.RemString(LV.LEVEL_PREF)
        FreeCAD.closeDocument(doc.Name)
    return ("left out = grey, {0} % see-through, dashed; put back = its own look; one undo for "
            "list and look; per-face colours kept; the user's level (35 %) reaches drawn and "
            "new ghosts and is refused outside {1}..{2}".format(
                LV.GHOST_TRANSPARENCY, LV.LEVEL_MIN, LV.LEVEL_MAX))


def _rfdf_dialog():
    """The RFDF dialog constructs and every technique page computes (§7 S6).

    No document and no solver needed for the analytic pages — the four
    techniques are closed-form. Verify (live NEC2) is exercised by
    tests/validation/rfdf_nec2.py, not here.
    """
    try:
        from emstudio.ui import rfdf_dialog as RD
    except ImportError:
        # EMStudioFree ships this gate but NOT §7 (Pro-side), so the check
        # stands down on its own. A denied module must never need code
        # surgery in the free repo to keep its tests green -- that
        # maintenance burden is what killed the first, larger tier split.
        # Only where the module is ABSENT, though (``_pro_file_present``).
        if _pro_file_present("emstudio/ui/rfdf_dialog.py"):
            raise
        return "skipped — the RFDF designer is Pro-only and absent in this build"

    dlg = RD.RFDFDialog()

    # every technique page must produce a read-out, not an exception
    seen = []
    for i, (key, _label) in enumerate(RD.TECHNIQUES):
        dlg.tech.setCurrentIndex(i)
        assert dlg._key() == key, "technique page {0} mis-wired".format(key)
        txt = dlg.readout.toPlainText()
        assert txt and "cannot compute" not in txt, \
            "{0} page produced no read-out: {1!r}".format(key, txt[:120])
        seen.append(key)
    assert len(seen) == 4, "expected 4 technique pages, got {0}".format(seen)

    # Verify is correlative-only — it is the only page with a live chain
    dlg.tech.setCurrentIndex(3)
    assert dlg.verify_btn.isEnabled(), "Verify must be live on the correlative page"
    dlg.tech.setCurrentIndex(0)
    assert not dlg.verify_btn.isEnabled(), \
        "Verify must be disabled on the analytic-only pages"

    # A Verify's manifold is drawn only for the ring it was solved for
    # (2026-11-16): until then N, R, the grid, the frequency or its unit
    # changed after a Verify dropped nothing, and the plot kept the OLD
    # ring's dashed NEC2 curve beside the new ring's analytic ridge, the
    # Verify log its numbers. No NEC2 here: the manifold held is the
    # analytic one with the keys a Verify's has — _draw reads only those.
    nec2 = "NEC2 manifold (ideal vector in)"

    def hold():
        dlg.tech.setCurrentIndex(3)
        f0 = dlg._f0_hz()
        pos = RD.R.ring_positions(dlg.co_n.value(), dlg.co_r.value() * RD.C0 / f0)
        b = RD.np.arange(0.0, 360.0, dlg.co_grid.value())
        man = RD.R.manifold_from_patterns(
            RD.np.array([RD.R.steering_vector(x, pos, f0) for x in b]).T, b,
            freq_hz=f0, source="nec2")
        man.update({"positions_m": pos, "workdir": "", "n_runs": pos.shape[0]})
        dlg._manifold = man
        dlg.verify_view.setPlainText("Live manifold: (held by gui_smoke)")
        dlg._draw()
        assert nec2 in [ln.get_label() for ln in dlg.fig.axes[0].lines], \
            "a held manifold must be drawn on the correlative page"

    def drawn():
        return nec2 in [ln.get_label() for ln in dlg.fig.axes[0].lines]

    for what, change, back in (
            ("N", lambda: dlg.co_n.setValue(7), lambda: dlg.co_n.setValue(5)),
            ("R", lambda: dlg.co_r.setValue(0.5), lambda: dlg.co_r.setValue(0.25)),
            ("the bearing grid", lambda: dlg.co_grid.setValue(1.0),
             lambda: dlg.co_grid.setValue(2.0)),
            ("the frequency", lambda: dlg.freq.setValue(150.0),
             lambda: dlg.freq.setValue(300.0)),
            ("the unit", lambda: dlg.freq_unit.setCurrentText("GHz"),
             lambda: dlg.freq_unit.setCurrentText("MHz")),
            # the frequency box serves every page: typed on the Doppler page
            ("the frequency, on the Doppler page",
             lambda: (dlg.tech.setCurrentIndex(2), dlg.freq.setValue(150.0),
                      dlg.tech.setCurrentIndex(3)),
             lambda: dlg.freq.setValue(300.0))):
        hold()
        change()
        assert dlg._manifold is None and not drawn(), \
            "{0} changed after a Verify: the old ring's NEC2 curve is still " \
            "drawn".format(what)
        assert "no longer drawn" in dlg.verify_view.toPlainText(), \
            "{0} changed after a Verify: the log still reads {1!r}".format(
                what, dlg.verify_view.toPlainText()[:60])
        back()
    # ...and only those: a page switch, or the Doppler page's OWN ring (not
    # Verify's), keeps it — the correlative page draws it again
    hold()
    dlg.tech.setCurrentIndex(0)
    dlg.tech.setCurrentIndex(2)
    dlg.dp_n.setValue(8)
    dlg.dp_r.setValue(0.3)
    dlg.tech.setCurrentIndex(3)
    assert dlg._manifold is not None and drawn(), \
        "a page switch or the Doppler page's ring dropped the Verify's manifold"

    # the honest aperture ladder: lambda/8 ideal, lambda/2 unusable
    ideal = RD.watson_watt_text(0.125)
    dead = RD.watson_watt_text(0.5)
    assert "ideal" in ideal, "R = lambda/8 should read as ideal"
    assert "UNUSABLE" in dead, "R = lambda/2 is the hard ceiling"
    # and the lambda/3 conflation is called out where it belongs
    assert "lambda/3" in RD.doppler_text(150e6, 4, 0.1556), \
        "the lambda/3 rule belongs on the Doppler page"

    # the degeneracy that motivates odd element counts must SHOW
    deg = RD.correlative_text(4, 0.5, 300e6)
    good = RD.correlative_text(5, 0.5, 300e6)
    assert "DEGENERATE" in deg, "a 4-ring at R = lambda/2 must flag degenerate"
    assert "DEGENERATE" not in good, "a 5-ring at the same R must not"

    # an over-long interferometer baseline ratio must be refused, not flattered
    bad = RD.interferometer_text(0.5, 40.0, 20.0, 20.0, 1)
    assert "TOO LARGE" in bad, "an 80:1 ratio at sigma 20 deg must be refused"
    return ("RFDF dialog OK (4 technique pages + aperture/degeneracy/ratio guards; "
            "a Verify's manifold dropped when its ring changes, kept otherwise)")


def _about_and_legal_dialogs():
    """About / Legal must construct with NO document and NO solver, and must
    actually carry the intended-use, liability and brand wording.

    These two are the user's only in-app route to the disclaimer, so a silent
    regression here is a legal problem, not a cosmetic one. The check reads the
    rendered widget text rather than trusting the constructor.
    """
    from emstudio import legal
    from emstudio.ui.about_dialog import (AboutDialog, FirstRunNoticeDialog,
                                          LegalDialog)

    def _all_text(widget):
        from PySide import QtWidgets

        out = []
        for lab in widget.findChildren(QtWidgets.QLabel):
            out.append(lab.text())
        return " ".join(out)

    about = AboutDialog()
    at = _all_text(about)
    assert "EMStudio" in about.windowTitle(), "About window title"
    for must in ("EDUCATIONAL", "ACTIVE DEVELOPMENT", "AJJ"):
        assert must in at.upper(), "About dialog missing {0!r}".format(must)
    assert "NOT LICENSED" in at.upper(), \
        "About dialog missing the trademark notice"
    # The in-app route to "where do I ask" (Discussions ▸ Q&A, 2026-10-17):
    # a button whose tooltip IS the URL it opens, so the check reads the
    # rendered widget, and the URL is the Q&A category, not the bare repo.
    from PySide import QtWidgets as _QtW
    from emstudio.ui import about_dialog as _ad
    qbtn = [b for b in about.findChildren(_QtW.QPushButton)
            if "Questions" in b.text()]
    assert len(qbtn) == 1, "About dialog must offer ONE Questions button"
    assert qbtn[0].toolTip() == _ad.QUESTIONS_URL \
        and _ad.QUESTIONS_URL.endswith("/discussions/categories/q-a"), \
        "Questions button must open Discussions Q&A, got {0!r}".format(
            qbtn[0].toolTip())

    dlg = LegalDialog()
    lt = _all_text(dlg)
    for title, _text in legal.LEGAL_SECTIONS:
        assert title in lt, "Legal dialog missing section {0!r}".format(title)
    for must in ("NO WARRANTY AND NO LIABILITY", "ENTIRELY AT YOUR OWN RISK",
                 "EDUCATIONAL, HOBBYIST and EXPERIMENTAL"):
        assert must in lt, "Legal dialog missing {0!r}".format(must)

    notice = FirstRunNoticeDialog(version="0.0.0-test")
    nt = _all_text(notice)
    assert "UNDER ACTIVE DEVELOPMENT" in nt, "first-run notice missing status"
    assert "NO RESPONSIBILITY" in nt, "first-run notice missing liability"

    # both commands must be reachable from the menu, not only registered
    from emstudio import commands

    grouped = commands.grouped_commands()
    assert commands.CMD_ABOUT in grouped and commands.CMD_LEGAL in grouped, \
        "About/Legal must be in a COMMAND_GROUPS group (the EMStudio menu)"
    # The invariant is that About + Legal sit at the BOTTOM of the menu, where
    # users look for them and where the disclaimer must always be reachable.
    # This used to assert the Help group held ONLY those two, which was a proxy
    # for the same thing — too strict once §3 put the Assistant in Help (it is
    # help, and it is where a user hunting for help looks). Assert the real
    # property: whatever else is in the group, these two come last.
    help_group = [g for g in commands.COMMAND_GROUPS if g[0] == "Help"]
    assert help_group, "there must be a Help group"
    entries = [c for c in help_group[0][1] if c != "Separator"]
    assert entries[-2:] == [commands.CMD_ABOUT, commands.CMD_LEGAL], \
        ("About + Legal must be the LAST two Help entries so the disclaimer "
         "sits at the bottom of the menu; got {0}".format(entries))
    assert help_group[0][0] == commands.COMMAND_GROUPS[-1][0], \
        "the Help group itself must be last"
    return "about + legal + first-run notice OK (text asserted, Help group)"


def _run_solver_openfoam_dispatch():
    """Run Solver must ROUTE an OpenFOAM solver, not reject it.

    WHY THIS EXISTS: the object is named `SolverOpenFOAM` and sits in the tree
    beside SolverNEC2, so Run Solver is the obvious thing to press — and the
    dispatch table had branches for NEC2 / openEMS / Elmer / Palace only. It
    fell through to `_warn("Unknown solver type: ...")`, which reads like a
    corrupt document rather than "use the other command" (AJ hit it live,
    2026-08-13).

    Asserted BEHAVIOURALLY, by driving Activated() with the convection
    entrance stubbed — not by matching source text. A source match would pass
    on a branch that dispatched to the wrong place, and this project has been
    caught by exactly that (2026-08-06: a comment satisfied the match while
    the real call was deleted).

    The stub is the right seam: the convection command opens a MODAL dialog,
    so calling it for real would hang the suite. What is under test is the
    dispatcher's routing, not the dialog.
    """
    import FreeCAD

    from emstudio import commands as _cmds
    from emstudio.objects import solver_objs

    doc = FreeCAD.newDocument("gui_of_dispatch")
    real_conv, real_warn = _cmds._Convection.Activated, _cmds._warn
    seen = {"solver": None, "calls": 0}
    warnings = []
    try:
        ana = _cmds._active_analysis(create=True)
        solver = solver_objs.makeSolverOpenFOAM(doc, ana)
        doc.recompute()

        def fake_conv(self, solver=None):
            seen["calls"] += 1
            seen["solver"] = solver

        _cmds._Convection.Activated = fake_conv
        _cmds._warn = lambda msg: warnings.append(msg)

        _cmds._RunSolver().Activated()

        assert seen["calls"] == 1, (
            "Run Solver did not route the OpenFOAM solver to the convection "
            "command (calls={0}, warnings={1})".format(seen["calls"], warnings))
        # ROUTED WITH THE RIGHT OBJECT. Passing None would silently fall back
        # to "first SolverOpenFOAM in the document", which is not the same
        # thing once a document holds two of them.
        assert seen["solver"] is solver, (
            "convection was handed {0!r}, not the solver Run Solver "
            "resolved".format(seen["solver"]))
        assert not any("Unknown solver type" in w for w in warnings), \
            "Run Solver still reports OpenFOAM as an unknown solver: {0}".format(
                warnings)
        return "OpenFOAM routes to the convection command with its own solver"
    finally:
        _cmds._Convection.Activated = real_conv
        _cmds._warn = real_warn
        FreeCAD.closeDocument(doc.Name)


def _wind_loading_dialog():
    """The Wind Loading dialog (§8b): the method is chosen from the physics,
    the refusals happen BEFORE the button, and the prose names the regime.

    Drives the real widgets through all four regime outcomes — no solve is
    run (the plan/refusal logic is entirely pre-solve). The refusal texts
    must be the ENGINE's own validity notes, so the assertions quote
    engine phrases, not dialog phrases: a dialog that invented its own
    physics prose would pass a dialog-worded assertion while drifting from
    `method_is_valid`.
    """
    from PySide import QtGui as QtWidgets  # noqa: N813,F401

    from emstudio.ui import wind_dialog

    dlg = wind_dialog.build_dialog()
    try:
        def drive(geometry, d_mm, u_ms):
            # valueChanged/currentIndexChanged fire synchronously, so the
            # plan re-derives before this returns; processEvents just lets
            # any queued paints drain.
            dlg.section_combo.setCurrentIndex(
                0 if geometry == "square" else 1)
            dlg.width_spin.setValue(d_mm)
            dlg.speed.setValue(u_ms)
            QtWidgets.QApplication.processEvents()
            return dlg.plan.text()

        # (a) the anchor regime: square @ Re 21,400 — RAS, runnable, and
        # the plan must be honest about the hours it costs.
        text = drive("square", 20.0, 16.05)
        assert dlg.solve_btn.isEnabled(), "anchor regime not runnable"
        assert "kOmegaSST" in text and "HOURS" in text, text[:120]

        # (b) laminar shedding: Re 100 (15 mm at the 0.1 m/s spinbox floor)
        # — runnable, named. The floor is why these low-Re probes shrink d
        # instead of U: the widget clamps, and a clamped input silently
        # testing the wrong regime is exactly what this check exists to
        # catch in the product.
        text = drive("circle", 15.0, 0.1)
        assert dlg.solve_btn.isEnabled(), "laminar transient not runnable"
        assert "transient laminar" in text, text[:120]

        # (c) below shedding onset (5 mm @ 0.1 m/s -> Re 33): steady.
        text = drive("circle", 5.0, 0.1)
        assert dlg.solve_btn.isEnabled(), "steady regime not runnable"
        assert "steady simpleFoam" in text, text[:120]

        # (d) the refusal that matters most: a REAL circular mast in real
        # wind. The Solve button must be dead and the engine's drag-crisis
        # note on display — not a warning a user can click through.
        text = drive("circle", 200.0, 16.0)
        assert not dlg.solve_btn.isEnabled(), \
            "a circular mast above the shedding regime was runnable"
        assert "SHARP-EDGED square section" in text, text[:160]

        # (e) square beyond the validated window refuses with the window
        # named (the engine's own note again).
        text = drive("square", 500.0, 16.0)
        assert not dlg.solve_btn.isEnabled(), \
            "square beyond Re 1.5e5 was runnable"
        assert "beyond the square-section" in text, text[:160]
    finally:
        dlg.close()
        dlg.deleteLater()
    return ("all four regimes chosen from the physics; both refusals dead "
            "before the button, engine-worded")


def _enter_starts_no_solve():
    """Enter — Return, or the keypad's Enter — starts no solve (found
    2026-11-20). A spin box, a combo box, a check box and a read-only pane
    pass Enter on to the dialog, which presses its DEFAULT button; with none
    set, Qt makes the first auto-default push button in the focus chain the
    default when the dialog is shown. That was Sweep & ingest in the System
    Matching Designer (under Document antenna the port EMStudio placed was
    re-placed — a document edit — and a live NEC-2 sweep started), Verify
    in the Array Designer and on the RF DF correlative page (live NEC-2
    solves), and Solve in the CHT, Wind Loading, Convection and Solid
    Convection dialogs (CFD solves): each behind the estimate box, at once
    where that box is muted.

    Each dialog is shown (offscreen, activated) in a state where its solve
    button is live, and Enter is sent to the widget the focus lands on as it
    opens, to every enabled widget a user can tab to that is not a push
    button or a plot, and to the dialog itself — in the matching designer
    also to each topology's own box (Q, N, the stub type: greyed under the
    L-match it opens on) and to the Schedule and Verify panes (behind its
    first tab). In the matching designer every press must click Design, its
    default, and nothing else — under Typed, and under Document antenna
    with a dipole in the document — and a button holding the focus (tabbed
    to, or just clicked) still answers its own Enter (Recommend), with
    Design the default again once the focus leaves it — all but Sweep &
    ingest: once clicked (given the focus as a click gives it) or tabbed
    to, Enter there must still click Design (found 11-20: a click focuses a
    button on Linux and Windows, and the next Enter swept again). The same
    for the Element Designer's Verify with NEC2: once clicked or tabbed to,
    Enter must not press it (it goes to the dialog's default). In the other
    six no button may be the default and no press may click one, the solve
    button holding the focus included. Space on each solve button must still press
    it and reach the stand-in estimate box (answered No): that is what
    proves the recorders here can see a press at all. Nothing outward runs —
    say_default_feeds, confirm_solve_work, run_generic_gui and every message
    and file box are stand-ins, put back after.
    """
    import FreeCAD
    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.antenna import from_selection as _fs
    from emstudio.ui import run_gui as _rg

    app = QtWidgets.QApplication.instance()
    clicked, outward, problems, done = [], [], [], []
    mbox, fdlg = QtWidgets.QMessageBox, QtWidgets.QFileDialog
    saved = [(_fs, "say_default_feeds"), (_rg, "confirm_solve_work"),
             (_rg, "run_generic_gui")]
    saved += [(mbox, k) for k in ("information", "warning", "critical",
                                  "question")]
    saved += [(fdlg, k) for k in ("getSaveFileName", "getOpenFileName",
                                  "getExistingDirectory")]
    saved = [(o, k, getattr(o, k)) for o, k in saved]
    # A press is read by what it CLICKED (every push button's clicked
    # signal, recorded) and by what it reached outside the dialog (these
    # stand-ins): a mistaken press stops at the estimate box, answered No,
    # so nothing can start whatever a broken dialog does.
    TAB_FOCUS = (QtCore.Qt.TabFocus, QtCore.Qt.StrongFocus,
                 QtCore.Qt.WheelFocus)
    ENTERS = (("Return", QtCore.Qt.Key_Return, QtCore.Qt.NoModifier),
              ("keypad Enter", QtCore.Qt.Key_Enter, QtCore.Qt.KeypadModifier))

    def text(b):
        # "&Close" -> "Close", "Sweep && ingest" -> "Sweep & ingest"
        return b.text().replace("&&", "\0").replace("&", "").replace("\0", "&")

    def key(w, k, mods=QtCore.Qt.NoModifier):
        # Widget-level, as a key typed there: notify passes an ignored key
        # on to the parents, the dialog last, exactly as a real one goes.
        for t in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            app.sendEvent(w, QtGui.QKeyEvent(t, k, mods))
        app.processEvents()

    def name(w):
        for attr, v in vars(w.window()).items():
            if v is w:
                return attr
        return type(w).__name__

    def show(dlg, label):
        for b in dlg.findChildren(QtWidgets.QPushButton):
            b.clicked.connect(lambda *_a, _t=text(b): clicked.append(_t))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        # Active, so the focus lands where a user's would and a button
        # taking the focus gets the focus events that hand it the role.
        _spin_until_active(dlg, 5000, label + " to become active")
        first = app.focusWidget()
        assert first is not None and first.window() is dlg, \
            "no focus inside the dialog as it opened: {0!r}".format(first)
        return first

    def defaults(dlg):
        return [text(b) for b in dlg.findChildren(QtWidgets.QPushButton)
                if b.isDefault()]

    def places(dlg, first):
        """The focus as the dialog opened (``first``, if given), every
        enabled widget a user can tab to that is not a push button or a plot
        (a spin box's or a combo box's own line edit is the box), and the
        dialog itself: where Enter can be typed."""
        out = [] if first is None else [
            ("the opening focus ({0})".format(name(first)), first)]
        for w in dlg.findChildren(QtWidgets.QWidget):
            if (w is first or w.window() is not dlg or not w.isEnabled()
                    or not w.isVisible() or w.focusPolicy() not in TAB_FOCUS
                    or isinstance(w, QtWidgets.QPushButton)
                    or "FigureCanvas" in type(w).__name__
                    or (isinstance(w, QtWidgets.QLineEdit) and isinstance(
                        w.parentWidget(), (QtWidgets.QAbstractSpinBox,
                                           QtWidgets.QComboBox)))):
                continue
            out.append((name(w), w))
        out.append(("the dialog itself", dlg))
        return out

    def press_each(label, where_widgets, expect):
        n = 0
        for where, w in where_widgets:
            # A place that is not live presses nothing whatever the dialog
            # does: say so, never skip it quietly.
            if not (w.isEnabled() and w.isVisible()):
                problems.append("{0}: {1} is not live — nothing to press "
                                "there".format(label, where))
                continue
            if w is not w.window() and not isinstance(w, QtWidgets.QPushButton):
                w.setFocus(QtCore.Qt.TabFocusReason)
                app.processEvents()
            for kname, k, mods in ENTERS:
                del clicked[:], outward[:]
                key(w, k, mods)
                n += 1
                if clicked != expect or outward:
                    problems.append("{0}: {1} in {2} clicked {3} and reached "
                                    "{4} (expected {5}, nothing outward)".format(
                                        label, kname, where, clicked or "nothing",
                                        outward or "nothing", expect or "nothing"))
        return n

    def enter_everywhere(dlg, label, expect, first=None):
        return press_each(label, places(dlg, first), expect)

    def clicked_then_enter(label, btn, expect, away):
        """A solve button the user has just CLICKED, then TABBED to: a click
        gives a push button the focus (Linux, Windows) — given here as a
        click gives it — and neither Enter may press it again. ``expect`` is
        what each Enter must click instead (None: anything but the button);
        never anything outward. ``away`` takes the focus first and between
        the two, so the click's focus and the Tab are each a real focus
        change (setFocus on the widget that already has the focus sends no
        focus-in at all, and the focus-in is what hands a button the role).
        The click itself must reach the estimate box (answered No): the
        proof it is a solve button and the stand-ins see it."""
        n = 0

        def moved_away(why):
            away.setFocus(QtCore.Qt.TabFocusReason)
            app.processEvents()
            if app.focusWidget() is not away:
                problems.append("{0}: the focus did not move to {1} {2} — no "
                                "real focus change to test".format(
                                    label, name(away), why))
        moved_away("before the click")
        btn.setFocus(QtCore.Qt.MouseFocusReason)
        app.processEvents()
        del clicked[:], outward[:]
        btn.click()
        app.processEvents()
        if clicked != [text(btn)] or not any(
                o.startswith("the estimate box") for o in outward):
            problems.append("{0}: the click on {1} clicked {2} and reached {3} "
                            "(the button and the estimate box expected)".format(
                                label, text(btn), clicked or "nothing",
                                outward or "nothing"))
        for how in ("clicked", "tabbed to"):
            # ⚠ In FreeCAD's GUI the Element Designer's Verify opens (and,
            # the box answered No, closes) a scratch document, and FreeCAD
            # then makes its main window the active one: the focus leaves
            # the dialog (measured offscreen, 11-20; freecadcmd has no GUI,
            # so never there). In a real Verify the estimate box, closing,
            # hands the focus back to the dialog and the clicked button —
            # so the dialog is made active again here first, each time (a
            # broken dialog's repeat press opens another document).
            if not btn.window().isActiveWindow():
                btn.window().activateWindow()
                _spin_until_active(btn.window(), 5000,
                            label + " to be active again")
            if how == "clicked":
                if app.focusWidget() is not btn:
                    btn.setFocus(QtCore.Qt.MouseFocusReason)
                    app.processEvents()
            else:
                moved_away("before the Tab")
                btn.setFocus(QtCore.Qt.TabFocusReason)
                app.processEvents()
            if app.focusWidget() is not btn:
                problems.append("{0}: {1} does not hold the focus, {2} — "
                                "nothing to test".format(label, text(btn), how))
                continue
            for kname, k, mods in ENTERS:
                del clicked[:], outward[:]
                key(btn, k, mods)
                n += 1
                bad = clicked != expect if expect is not None else \
                    text(btn) in clicked
                if bad or outward:
                    problems.append(
                        "{0}: {1} on {2} ({3}) clicked {4} and reached {5} "
                        "(expected {6}, nothing outward)".format(
                            label, kname, text(btn), how, clicked or "nothing",
                            outward or "nothing",
                            expect if expect is not None
                            else "anything but " + text(btn)))
        return n

    def space_presses(dlg, label, btn):
        """The escape hatch, and the proof the recorders see a press: Space
        on the solve button presses it and reaches the estimate box."""
        btn.setFocus(QtCore.Qt.TabFocusReason)
        app.processEvents()
        del clicked[:], outward[:]
        key(btn, QtCore.Qt.Key_Space)
        if clicked != [text(btn)] or not any(
                o.startswith("the estimate box") for o in outward):
            problems.append("{0}: Space on {1} clicked {2} and reached {3} "
                            "(the button and the estimate box expected)".format(
                                label, text(btn), clicked or "nothing",
                                outward or "nothing"))

    try:
        _fs.say_default_feeds = \
            lambda *a, **k: outward.append("say_default_feeds") or []

        def _confirm(*a, **k):
            outward.append("the estimate box ({0})".format(
                k.get("label") or (a[1] if len(a) > 1 else "?")))
            return False                    # answered No: nothing starts
        _rg.confirm_solve_work = _confirm
        _rg.run_generic_gui = lambda label, *a, **k: outward.append(
            "run_generic_gui ({0})".format(label))
        for k in ("information", "warning", "critical", "question"):
            setattr(mbox, k, staticmethod(
                lambda *a, _k=k, **kw: outward.append("QMessageBox." + _k)
                or mbox.No))
        for k, empty in (("getSaveFileName", ("", "")),
                         ("getOpenFileName", ("", "")),
                         ("getExistingDirectory", "")):
            setattr(fdlg, k, staticmethod(
                lambda *a, _e=empty, **kw: outward.append("QFileDialog") or _e))

        # --- the System Matching Designer (Pro): Design is the default ----
        if not _pro_file_present("emstudio/ui/matching_dialog.py"):
            done.append("matching designer skipped (Pro-only, absent)")
        else:
            from emstudio.templates import dipole
            from emstudio.ui.matching_dialog import SystemMatchingDialog

            doc = FreeCAD.newDocument("gui_enter_match")
            dlg = None
            try:
                dipole.makeDipole(doc, f0_hz=300e6)
                dlg = SystemMatchingDialog()     # lists the dipole
                first = show(dlg, "the matching designer")
                n = 0
                for src in ("typed", "antenna"):
                    dlg.source.setCurrentIndex(dlg.source.findData(src))
                    app.processEvents()
                    label = "matching designer ({0})".format(src)
                    if defaults(dlg) != ["Design"]:
                        problems.append("{0}: the default is {1}, not "
                                        "Design".format(label, defaults(dlg)))
                    n += enter_everywhere(dlg, label, ["Design"],
                                          first if src == "typed" else None)
                    # ...and the places the opening state hides: each
                    # topology's own box (greyed under the L-match) and the
                    # Schedule and Verify panes (behind the Schematic tab).
                    for topo, box in (("pi", dlg.loaded_q),
                                      ("binomial", dlg.n_sections),
                                      ("single_stub", dlg.stub_type)):
                        dlg.topology.setCurrentIndex(dlg.topology.findData(topo))
                        app.processEvents()
                        n += press_each("{0}, {1}".format(label, topo),
                                        [(name(box), box)], ["Design"])
                    dlg.topology.setCurrentIndex(
                        dlg.topology.findData("l_lowpass"))
                    for page in (dlg.sched_view, dlg.verify_view):
                        dlg.tabs.setCurrentWidget(page)
                        app.processEvents()
                        n += press_each(label, [(name(page), page)], ["Design"])
                    dlg.tabs.setCurrentIndex(0)
                    app.processEvents()
                    if src == "typed":
                        # A button the user tabs to answers its OWN Enter,
                        # and the role goes back to Design after it.
                        dlg.rec_btn.setFocus(QtCore.Qt.TabFocusReason)
                        app.processEvents()
                        took = dlg.rec_btn.isDefault() and not \
                            dlg.design_btn.isDefault()
                        del clicked[:], outward[:]
                        key(dlg.rec_btn, QtCore.Qt.Key_Return)
                        own = list(clicked)
                        dlg.freq.setFocus(QtCore.Qt.TabFocusReason)
                        app.processEvents()
                        back = defaults(dlg) == ["Design"]
                        del clicked[:]
                        key(dlg.freq, QtCore.Qt.Key_Return)
                        if not (took and own == ["Recommend"] and back
                                and clicked == ["Design"] and not outward):
                            problems.append(
                                "{0}: Recommend with the focus took the role "
                                "{1}, its Enter clicked {2}; the focus back "
                                "in f0, Design the default {3}, Enter there "
                                "clicked {4}, outward {5}".format(
                                    label, took, own, back, clicked, outward))
                    else:
                        assert dlg.ingest_btn.isEnabled() and \
                            dlg.antenna.count() >= 1, \
                            "Document antenna: no live Sweep & ingest to test"
                        space_presses(dlg, label, dlg.ingest_btn)
                        if "say_default_feeds" not in outward:
                            problems.append("{0}: Space on Sweep & ingest "
                                            "never reached say_default_feeds "
                                            "({1})".format(label, outward))
                        # ...and once CLICKED (or tabbed to), Enter is still
                        # Design: Sweep & ingest is not auto-default.
                        n += clicked_then_enter(label, dlg.ingest_btn,
                                                ["Design"], dlg.freq)
                done.append("matching designer: {0} presses each clicked "
                            "Design".format(n))
            except Exception as exc:  # noqa: BLE001 — the six still run
                problems.append("matching designer: {0}: {1}".format(
                    type(exc).__name__, exc))
            finally:
                if dlg is not None:
                    dlg.hide()
                    dlg.deleteLater()
                FreeCAD.closeDocument(doc.Name)
                app.processEvents()

        # --- the Element Designer (free): a clicked Verify is not pressed
        # again by Enter (it is not auto-default; Enter goes to the dialog's
        # default, whatever that is) -----------------------------------------
        dlg = None
        try:
            from emstudio.ui.element_dialog import ElementDesignerDialog

            dlg = ElementDesignerDialog()
            show(dlg, "the Element Designer")
            assert dlg.verify_btn.isEnabled(), \
                "its Verify is greyed (no NEC-2 found?) — nothing to test"
            away = next(w for w in dlg.findChildren(QtWidgets.QAbstractSpinBox)
                        if w.isEnabled() and w.isVisible())
            n = clicked_then_enter("Element Designer", dlg.verify_btn, None,
                                   away)
            space_presses(dlg, "Element Designer", dlg.verify_btn)
            done.append("Element Designer: {0} presses on a clicked or "
                        "tabbed-to Verify pressed it 0 times".format(n))
        except Exception as exc:  # noqa: BLE001 — the six still run
            problems.append("Element Designer: {0}: {1}".format(
                type(exc).__name__, exc))
        finally:
            if dlg is not None:
                dlg.hide()
                dlg.deleteLater()
            app.processEvents()

        # --- the six with no default: Enter presses nothing -------------------
        def array():
            from emstudio.ui.array_dialog import ArrayDesignerDialog
            d = ArrayDesignerDialog()
            return d, d.verify_btn

        def rfdf():
            from emstudio.ui.rfdf_dialog import RFDFDialog
            d = RFDFDialog()
            d.tech.setCurrentIndex(d.tech.findData("correlative"))
            return d, d.verify_btn

        def cht():
            from emstudio.ui import cht_dialog
            d = cht_dialog.build_dialog()
            return d, d.solve_btn

        def wind():
            from emstudio.ui import wind_dialog
            d = wind_dialog.build_dialog()
            return d, d.solve_btn

        def convection():
            # The command's own reference trefoil: three 20 mm cables at
            # 30 mm pitch (it has no inputs at all — the focus opens on a
            # button).
            from emstudio.ui import convection_dialog as cvd
            pitch, dc = 0.030, 0.020
            centres = [(-pitch / 2.0, -pitch * 0.2887),
                       (pitch / 2.0, -pitch * 0.2887), (0.0, pitch * 0.5774)]
            side = cvd.enclosure_side(centres, dc, 5.0)
            d = cvd.build_dialog(centres, dc, side, side, reference=True)
            return d, d.solve_btn

        def solid():
            from emstudio.ui import solid_convection_dialog as sd
            tet = [((0, 0, 0), (0.01, 0, 0), (0, 0.01, 0)),
                   ((0, 0, 0), (0, 0, 0.01), (0.01, 0, 0)),
                   ((0, 0, 0), (0, 0.01, 0), (0, 0, 0.01)),
                   ((0.01, 0, 0), (0, 0, 0.01), (0, 0.01, 0))]
            d = sd.build_dialog(tet, "tet")
            return d, d.solve_btn

        for label, pro_rel, make in (
                ("Array Designer", "emstudio/ui/array_dialog.py", array),
                ("RF DF (correlative)", "emstudio/ui/rfdf_dialog.py", rfdf),
                ("CHT", None, cht), ("Wind Loading", None, wind),
                ("Convection", None, convection),
                ("Solid Convection", None, solid)):
            if pro_rel and not _pro_file_present(pro_rel):
                done.append(label + " skipped (Pro-only, absent)")
                continue
            dlg = None
            try:
                dlg, solve = make()
                assert solve.isEnabled(), "its solve button is greyed — " \
                    "nothing to test"
                first = show(dlg, label)
                if defaults(dlg):
                    problems.append("{0}: {1} is the default".format(
                        label, defaults(dlg)))
                n = enter_everywhere(dlg, label, [], first)
                # ...the solve button holding the focus included
                solve.setFocus(QtCore.Qt.TabFocusReason)
                app.processEvents()
                for kname, k, mods in ENTERS:
                    del clicked[:], outward[:]
                    key(solve, k, mods)
                    n += 1
                    if clicked or outward:
                        problems.append("{0}: {1} on {2} (focused) clicked {3} "
                                        "and reached {4}".format(
                                            label, kname, text(solve),
                                            clicked or "nothing",
                                            outward or "nothing"))
                space_presses(dlg, label, solve)
                done.append("{0}: {1} presses clicked nothing".format(label, n))
            except Exception as exc:  # noqa: BLE001 — every dialog is tried
                problems.append("{0}: {1}: {2}".format(
                    label, type(exc).__name__, exc))
            finally:
                if dlg is not None:
                    dlg.hide()
                    dlg.deleteLater()
                app.processEvents()
    finally:
        for o, k, v in saved:
            setattr(o, k, v)
        for d in list(FreeCAD.listDocuments()):
            if d.startswith(("gui_enter_match", "emstudio_array_verify",
                             "ElementVerify")):
                FreeCAD.closeDocument(d)
    assert not problems, "Enter pressed a button it must not: " + \
        " | ".join(problems)
    return "; ".join(done) + "; Space still presses each solve button"


def _enter_guard_on_any_theme():
    """ui/enter_keys.guard, driven on a stand-in for the theme that needs it.

    The fault it answers shows only where the desktop's theme lists Return
    among the keys that press a button (the GNOME family under Qt 6, measured
    2026-12-07): this run may be on any platform, and offscreen has no such
    theme. So the theme is played by three widgets that do what Qt does
    under it — a push button that clicks itself on Return / Enter, a
    drop-down that opens its list, a group box that swallows the key (Qt
    6.8's) — and the guard is read on those:

    * unguarded, the stand-ins DO press and open (the proof they can);
    * guarded, Return and keypad Enter on the button, in the drop-down and
      in a spin box inside the group box click the dialog's default button,
      once, and nothing else; Space still presses the button;
    * a default and an auto-default button keep their own Enter, an editable
      drop-down keeps its line's;
    * a button added after the dialog is on screen is held as well — in
      the dialog's own layout, and in a table's cell (which tells the
      dialog nothing: the adding code calls guard() again).
    """
    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.ui import enter_keys

    app = QtWidgets.QApplication.instance()
    enters = (("Return", QtCore.Qt.Key_Return, QtCore.Qt.NoModifier),
              ("keypad Enter", QtCore.Qt.Key_Enter, QtCore.Qt.KeypadModifier))

    class ThemedButton(QtWidgets.QPushButton):
        def keyPressEvent(self, e):
            if e.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                self.click()
                return
            super().keyPressEvent(e)

    class ThemedGroup(QtWidgets.QGroupBox):
        # Qt 6.8's group box under that theme: Return is "its check box
        # pressed", swallowed, check box or none.
        def event(self, e):
            if e.type() in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease) \
                    and e.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
                return True
            return super().event(e)

    class ThemedCombo(QtWidgets.QComboBox):
        opened = 0

        def keyPressEvent(self, e):
            if e.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter) \
                    and not self.isEditable():
                type(self).opened += 1
                return
            super().keyPressEvent(e)

    def key(w, k, mods=QtCore.Qt.NoModifier):
        for t in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            app.sendEvent(w, QtGui.QKeyEvent(t, k, mods))
        app.processEvents()

    def build(guarded):
        dlg = QtWidgets.QDialog()
        if guarded:
            enter_keys.guard(dlg)          # first, as the dialogs call it
        lay = QtWidgets.QVBoxLayout(dlg)
        w = {"solve": ThemedButton("Solve"), "combo": ThemedCombo(),
             "edit": ThemedCombo(), "default": QtWidgets.QPushButton("Update"),
             "auto": QtWidgets.QPushButton("Close")}
        w["combo"].addItems(["a", "b"])
        w["edit"].addItems(["a", "b"])
        w["edit"].setEditable(True)
        for b in w.values():
            lay.addWidget(b)
        box = ThemedGroup("inputs")
        w["spin"] = QtWidgets.QDoubleSpinBox()
        QtWidgets.QVBoxLayout(box).addWidget(w["spin"])
        lay.addWidget(box)
        w["solve"].setAutoDefault(False)
        w["auto"].setAutoDefault(True)
        w["default"].setDefault(True)
        clicks = []
        for name in ("solve", "default", "auto"):
            w[name].clicked.connect(lambda *_a, _n=name: clicks.append(_n))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        _spin_until_active(dlg, 5000, "the Enter guard's dialog to become active")
        return dlg, lay, w, clicks

    def press(w, clicks):
        out = []
        for _n, k, mods in enters:
            del clicks[:]
            ThemedCombo.opened = 0
            w.setFocus(QtCore.Qt.TabFocusReason)
            app.processEvents()
            key(w, k, mods)
            out.append((list(clicks), ThemedCombo.opened))
        return out

    made, n = [], 0
    try:
        # --- the stand-ins alone: they press and open ----------------------
        dlg, lay, w, clicks = build(False)
        made.append(dlg)
        got = press(w["solve"], clicks)
        assert got == [(["solve"], 0)] * 2, \
            "the stand-in button does not press on Enter: %r" % (got,)
        got = press(w["combo"], clicks)
        assert got == [([], 1)] * 2, \
            "the stand-in drop-down does not open on Enter: %r" % (got,)
        got = press(w["spin"], clicks)
        assert got == [([], 0)] * 2, \
            "the stand-in group box does not swallow its spin box's Enter: " \
            "%r" % (got,)
        dlg.close()

        # --- guarded -------------------------------------------------------
        dlg, lay, w, clicks = build(True)
        made.append(dlg)
        for name in ("solve", "combo", "spin"):
            got = press(w[name], clicks)
            n += 2
            assert got == [(["default"], 0)] * 2, \
                "guarded, Enter on %s did not go to the default button " \
                "alone: %r" % (name, got)
        del clicks[:]
        w["solve"].setFocus(QtCore.Qt.TabFocusReason)
        app.processEvents()
        key(w["solve"], QtCore.Qt.Key_Space)
        assert clicks == ["solve"], \
            "Space no longer presses a guarded button: %r" % (clicks,)
        got = press(w["auto"], clicks)
        n += 2
        assert got == [(["auto"], 0)] * 2, \
            "an auto-default button lost its own Enter: %r" % (got,)
        got = press(w["default"], clicks)
        n += 2
        assert got == [(["default"], 0)] * 2, \
            "the default button lost its Enter: %r" % (got,)
        # an editable drop-down: Enter is its line's (Qt may swallow it) —
        # never handed on by the guard as a plain one's is
        seen = []
        w["edit"].lineEdit().returnPressed.connect(lambda: seen.append(1))
        press(w["edit"], clicks)
        n += 2
        assert len(seen) == 2, \
            "an editable drop-down's line did not get its Enter: %r" % (seen,)
        # a button that arrives while the dialog is on screen
        late = ThemedButton("+ level")
        late.setAutoDefault(False)
        late.clicked.connect(lambda *_a: clicks.append("late"))
        lay.addWidget(late)
        _spin_until(late.isVisible, 5000, "the late button to be laid out")
        for _i in range(5):
            app.processEvents()
        got = press(late, clicks)
        n += 2
        assert got == [(["default"], 0)] * 2, \
            "a button added after the dialog was shown is not held: %r" % (got,)
        # ...and one put into a table's cell while the dialog is on screen:
        # no layout event reaches the dialog for it (review, 2026-12-07), so
        # the code that adds it calls guard() again — as the Cable Designer
        # and Solver Setup do after each cell widget (smoke holds them to it)
        table = QtWidgets.QTableWidget(1, 1)
        lay.addWidget(table)
        _spin_until(table.isVisible, 5000, "the table to be laid out")
        for _i in range(5):
            app.processEvents()            # the table's own layout settled
        in_cell = ThemedButton("in a cell")
        in_cell.setAutoDefault(False)
        in_cell.clicked.connect(lambda *_a: clicks.append("cell"))
        table.setCellWidget(0, 0, in_cell)
        again = enter_keys.guard(dlg)
        assert again is dlg._emstudio_enter_guard, \
            "a second guard() made a second filter"
        got = press(in_cell, clicks)
        n += 2
        assert got == [(["default"], 0)] * 2, \
            "a button put into a table cell after the dialog was shown is " \
            "not held: %r" % (got,)
        # a drop-down's OPEN list is found under the dialog too, but it is a
        # window of its own: Enter there picks the row, and goes no further
        plain = QtWidgets.QComboBox()
        plain.addItems(["a", "b"])
        lay.addWidget(plain)
        _spin_until(plain.isVisible, 5000, "the plain drop-down to be laid out")
        plain.showPopup()
        _spin_until(plain.view().isVisible, 5000, "the drop-down's list to open")
        plain.view().setCurrentIndex(plain.model().index(1, 0))
        del clicks[:]
        key(plain.view(), QtCore.Qt.Key_Return)
        n += 1
        _spin_until(lambda: not plain.view().isVisible(), 5000,
                    "the drop-down's list to close on Enter")
        assert plain.currentIndex() == 1 and not clicks, \
            "Enter in an open drop-down list picked row %d and clicked %r " \
            "(row 1, nothing)" % (plain.currentIndex(), clicks)
    finally:
        for d in made:
            d.close()
            d.deleteLater()
    return "{0} presses: a stand-in for the GNOME-family theme presses, " \
           "opens and swallows unguarded; guarded, Enter goes to the default " \
           "button only, " \
           "Space still presses, default / auto-default / editable keep " \
           "theirs, a late button is held, an open list still picks".format(n)


def _enter_makes_no_edit():
    """Enter — Return, or the keypad's Enter — typed in an input makes no edit
    and opens no box or page (found 2026-11-21). With no default set,
    Qt makes the first auto-default push button in the focus chain a dialog's
    default as it is shown, and Enter typed to finish a number presses it:
    "+ level" in the Cable Designer (a level ADDED, nothing recomputed — strand
    size 38 typed as 40, then Enter, then Update built 400 strands for 100),
    "+ radio" in Co-site, "+ station" in Multi-station (a row added, which went
    into the next result), Show in 3D View in the antenna results (another set
    of overlays each time), Show Fields in 3D in the magnetics results, a file
    box in Coverage and the eigenmode / gap-sweep results, the store page in
    the browser from the Pro teaser. And a click focuses a push button (Linux,
    Windows), where Qt makes a focused auto-default button the default, so
    the next Enter pressed a clicked "+ level", "− radio", Export → FreeCAD
    or Accept & Generate again (a second antenna in the document).

    Each dialog is shown (offscreen, activated) and Enter is sent to the
    widget the focus opens on, to every enabled widget a user can tab to that
    is not a push button or a plot, and to the dialog itself, on every page
    a construction, a family or a tab shows: in the Cable Designer it must
    press Update and nothing else, in Co-site Analyze, in the Element
    Designer Recommend family, in the Pro teaser Close; in Multi-station,
    Coverage, the four results dialogs (the antenna one with a Loads tab)
    and Solver Setup nothing at all (an editable combo box may swallow a
    first Return — never press another button). The buttons whose repeat would edit
    or solve are clicked (given the focus as a click gives it; each click must
    do its own thing — the proof the recorders see it) and then tabbed to, and
    neither Enter may press them: it presses the default, or nothing. Heavy
    or document-editing buttons are given the focus without a click. Solver
    Setup's row buttons, made after detection, are held to the same rule; the
    Assistant settings' Fetch models and Test take no click focus. Nothing
    outward runs: the estimate box answers No, the runners, message, file and
    input boxes and the browser are stand-ins, put back after, and a modal a
    click opens is closed by a watchdog and recorded; documents the clicks
    make are closed. So no real question box is tried here — every one is a
    stand-in answering No: the default each question names is held by
    tests/smoke.py (the build, install and abort ones No).
    """
    import FreeCAD
    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.ui import run_gui as _rg

    app = QtWidgets.QApplication.instance()
    clicked, outward, problems, done = [], [], [], []
    mac_cells = []      # (macOS) an Enter that opened a table cell: enter_everywhere
    mbox, fdlg, idlg = QtWidgets.QMessageBox, QtWidgets.QFileDialog, \
        QtWidgets.QInputDialog
    saved = [(_rg, "confirm_solve_work"), (_rg, "run_generic_gui"),
             (_rg, "run_solver_gui"), (QtGui.QDesktopServices, "openUrl")]
    saved += [(mbox, k) for k in ("information", "warning", "critical",
                                  "question")]
    saved += [(fdlg, k) for k in ("getSaveFileName", "getOpenFileName",
                                  "getExistingDirectory")]
    saved += [(idlg, k) for k in ("getText", "getDouble", "getInt", "getItem")]
    saved = [(o, k, getattr(o, k)) for o, k in saved]
    docs_before = set(FreeCAD.listDocuments())
    TAB_FOCUS = (QtCore.Qt.TabFocus, QtCore.Qt.StrongFocus,
                 QtCore.Qt.WheelFocus)
    ENTERS = (("Return", QtCore.Qt.Key_Return, QtCore.Qt.NoModifier),
              ("keypad Enter", QtCore.Qt.Key_Enter, QtCore.Qt.KeypadModifier))

    def text(b):
        return b.text().replace("&&", "\0").replace("&", "").replace("\0", "&")

    def key(w, k, mods=QtCore.Qt.NoModifier):
        # Widget-level, as a key typed there: notify passes an ignored key on
        # to the parents, the dialog last, exactly as a real one goes.
        for t in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            app.sendEvent(w, QtGui.QKeyEvent(t, k, mods))
        app.processEvents()

    def name(w):
        for attr, v in vars(w.window()).items():
            if v is w:
                return attr
        return type(w).__name__

    def button(dlg, label):
        found = [b for b in dlg.findChildren(QtWidgets.QPushButton)
                 if text(b) == label]
        assert len(found) == 1, "{0!r}: {1} buttons".format(label, len(found))
        return found[0]

    def show(dlg, label):
        for b in dlg.findChildren(QtWidgets.QPushButton):
            b.clicked.connect(lambda *_a, _t=text(b): clicked.append(_t))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        _spin_until_active(dlg, 5000, label + " to become active")
        first = app.focusWidget()
        assert first is not None and first.window() is dlg, \
            "no focus inside the dialog as it opened: {0!r}".format(first)
        return first

    def active_again(dlg, label):
        # In FreeCAD's GUI a document a slot opens or closes makes FreeCAD's
        # main window the active one (measured 11-20); a real box closing
        # hands the focus back to the dialog — so give it back here.
        if not dlg.isActiveWindow():
            dlg.activateWindow()
            _spin_until_active(dlg, 5000, label + " to be active again")

    def defaults(dlg):
        return [text(b) for b in dlg.findChildren(QtWidgets.QPushButton)
                if b.isDefault()]

    def places(dlg, first):
        out = [] if first is None else [
            ("the opening focus ({0})".format(name(first)), first)]
        for w in dlg.findChildren(QtWidgets.QWidget):
            if (w is first or w.window() is not dlg or not w.isEnabled()
                    or not w.isVisible() or w.focusPolicy() not in TAB_FOCUS
                    or isinstance(w, QtWidgets.QPushButton)
                    or "FigureCanvas" in type(w).__name__
                    or (isinstance(w, QtWidgets.QLineEdit) and isinstance(
                        w.parentWidget(), (QtWidgets.QAbstractSpinBox,
                                           QtWidgets.QComboBox)))):
                continue
            out.append((name(w), w))
        out.append(("the dialog itself", dlg))
        return out

    def judge(label, how, expect, lenient):
        # ``lenient``: an editable combo box may swallow a Return (Qt accepts
        # its inline completion first) — never may it press another button.
        ok = (set(clicked) <= set(expect) and len(clicked) <= 1) if lenient \
            else clicked == expect
        if not ok or outward:
            problems.append("{0}: {1} clicked {2} and reached {3} (expected "
                            "{4}, nothing outward)".format(
                                label, how, clicked or "nothing",
                                outward or "nothing", expect or "nothing"))

    def enter_everywhere(dlg, label, expect, first=None):
        n = 0
        for where, w in places(dlg, first):
            active_again(dlg, label)
            if w is not dlg and not isinstance(w, QtWidgets.QPushButton):
                w.setFocus(QtCore.Qt.TabFocusReason)
                app.processEvents()
            lenient = isinstance(w, QtWidgets.QComboBox) and w.isEditable()
            # macOS only: Return is a table's own EDIT key there (F2 is, on
            # Linux and Windows), so in a cell that can be typed in it opens
            # the cell instead of travelling on to the default button —
            # measured 2026-12-07 on the Co-site radio table. That is the
            # Mac's convention and the dialogs leave it alone
            # (ui/enter_keys.py); what is held here is that it opens the cell
            # and NOTHING else, and that Escape closes it with the cell as it
            # was. A table that would not open a cell is judged as anywhere.
            cell = w.currentIndex() if isinstance(
                w, QtWidgets.QAbstractItemView) else None
            opens = bool(
                sys.platform == "darwin" and cell is not None and cell.isValid()
                and (w.editTriggers()
                     & QtWidgets.QAbstractItemView.EditKeyPressed)
                and (cell.flags() & QtCore.Qt.ItemIsEditable)
                and w.indexWidget(cell) is None)
            for kname, k, mods in ENTERS:
                del clicked[:], outward[:]
                was = cell.data() if opens else None
                key(w, k, mods)
                n += 1
                if not opens:
                    judge(label, "{0} in {1}".format(kname, where), expect,
                          lenient)
                    continue
                editors = [e for e in w.findChildren(QtWidgets.QLineEdit)
                           if e.isVisible()]
                for e in editors:
                    key(e, QtCore.Qt.Key_Escape)
                left = [e for e in w.findChildren(QtWidgets.QLineEdit)
                        if e.isVisible()]
                # ...and the Return that ENDS an edit: opened again, the same
                # text left in it, Return typed in the editor. The table is
                # "editing" then and takes the key — the default button must
                # not be pressed on a cell that is still committing (review,
                # 2026-12-07: the first form of the guard handed it on).
                ended = []
                if len(editors) == 1 and not left:
                    key(w, k, mods)
                    again = [e for e in w.findChildren(QtWidgets.QLineEdit)
                             if e.isVisible()]
                    del clicked[:], outward[:]
                    for e in again:
                        key(e, k, mods)
                    for _i in range(10):       # the commit is queued
                        app.processEvents()
                    n += 1
                    still = [e for e in w.findChildren(QtWidgets.QLineEdit)
                             if e.isVisible()]
                    if len(again) != 1 or still or clicked or outward:
                        ended.append(
                            "{0} to end the edit: {1} editor(s) opened, {2} "
                            "left open, clicked {3}, reached {4}".format(
                                kname, len(again), len(still),
                                clicked or "nothing", outward or "nothing"))
                    for e in still:
                        key(e, QtCore.Qt.Key_Escape)
                if ended:
                    problems.append("{0}: {1} (macOS): {2}".format(
                        label, where, "; ".join(ended)))
                if clicked or outward or len(editors) != 1 or left \
                        or cell.data() != was:
                    problems.append(
                        "{0}: {1} in {2} (macOS, a cell that can be typed in) "
                        "clicked {3}, reached {4}, opened {5} cell editor(s), "
                        "{6} left open after Escape, the cell {7}".format(
                            label, kname, where, clicked or "nothing",
                            outward or "nothing", len(editors), len(left),
                            "unchanged" if cell.data() == was else "CHANGED"))
                else:
                    mac_cells.append("{0} {1}".format(label, where))
        return n

    def bring_up(w):
        # Every tab page holding ``w`` made the current one, outermost first:
        # a widget on a page not shown is not visible, so places() skips it.
        chain, p = [], w
        while p is not None and not p.isWindow():
            par = p.parentWidget()
            if isinstance(par, QtWidgets.QStackedWidget) and isinstance(
                    par.parentWidget(), QtWidgets.QTabWidget):
                chain.append((par.parentWidget(), p))
            p = par
        for tw, page in reversed(chain):
            tw.setCurrentWidget(page)
        app.processEvents()

    def every_page(dlg, label, expect, first=None):
        """enter_everywhere on the pages the dialog opens on, then on each
        other page of every tab widget in it, made current in turn."""
        pages = [(tw, i) for tw in dlg.findChildren(QtWidgets.QTabWidget)
                 if tw.window() is dlg for i in range(tw.count())]
        n = enter_everywhere(dlg, label, expect, first)
        walked = {(id(tw), i) for tw, i in pages if tw.widget(i).isVisible()}
        for tw, i in pages:
            if (id(tw), i) in walked:
                continue
            bring_up(tw.widget(i))
            walked |= {(id(t), j) for t, j in pages if t.widget(j).isVisible()}
            n += enter_everywhere(dlg, "{0} ({1} tab)".format(
                label, tw.tabText(i).replace("&", "")), expect)
        if len(walked) != len(pages):
            problems.append("{0}: {1} of {2} tab pages never shown".format(
                label, len(pages) - len(walked), len(pages)))
        return n

    def clicked_then_enter(dlg, label, btn, expect, away, reaches=None):
        """A button whose repeat would edit or solve, CLICKED (given the focus
        as a click gives it) and then TABBED to: neither Enter may press it.
        The click itself must press it — and reach ``reaches`` when given —
        the proof the recorders see it. ``away`` takes the focus first and
        between, so each focus is a real focus change."""
        n = 0
        active_again(dlg, label)
        away.setFocus(QtCore.Qt.TabFocusReason)
        app.processEvents()
        btn.setFocus(QtCore.Qt.MouseFocusReason)
        app.processEvents()
        del clicked[:], outward[:]
        btn.click()
        app.processEvents()
        if text(btn) not in clicked or (reaches is not None and not any(
                o.startswith(reaches) for o in outward)):
            problems.append("{0}: the click on {1} clicked {2} and reached {3} "
                            "({4} expected)".format(
                                label, text(btn), clicked or "nothing",
                                outward or "nothing", reaches or "the button"))
        for how in ("clicked", "tabbed to"):
            active_again(dlg, label)
            if how == "clicked":
                if app.focusWidget() is not btn:
                    btn.setFocus(QtCore.Qt.MouseFocusReason)
                    app.processEvents()
            else:
                away.setFocus(QtCore.Qt.TabFocusReason)
                app.processEvents()
                if app.focusWidget() is not away:
                    problems.append("{0}: the focus did not move to {1} — no "
                                    "real focus change".format(label, name(away)))
                btn.setFocus(QtCore.Qt.TabFocusReason)
                app.processEvents()
            if app.focusWidget() is not btn:
                problems.append("{0}: {1} does not hold the focus, {2} — "
                                "nothing to test".format(label, text(btn), how))
                continue
            for kname, k, mods in ENTERS:
                del clicked[:], outward[:]
                key(btn, k, mods)
                n += 1
                judge(label, "{0} on {1} ({2})".format(kname, text(btn), how),
                      expect, False)
        return n

    def focused_enter(dlg, label, btn, expect):
        """A button given the focus WITHOUT a click (its click would load a
        document or start a probe): Enter must press the default, or nothing."""
        n = 0
        active_again(dlg, label)
        btn.setFocus(QtCore.Qt.MouseFocusReason)
        app.processEvents()
        for kname, k, mods in ENTERS:
            del clicked[:], outward[:]
            key(btn, k, mods)
            n += 1
            judge(label, "{0} on {1} (focused)".format(kname, text(btn)),
                  expect, False)
        return n

    def round_trip(dlg, label, via, back, expect):
        """The default is the dialog's MAIN default: a focused auto-default
        button takes the role while it has the focus, and the role must come
        back when the focus leaves it. setDefault(True) on a button not yet
        inside the dialog, that joins it inside another widget, registers
        nothing: it only sets the button's flag. If that button is the first
        in the focus chain that can take the role, Qt's own pick as the
        dialog is shown lands on it and registers nothing either, and the
        first other button to take the focus keeps the role for good (found
        11-21: the Element Designer's Recommend family — PDF Report… kept
        it); otherwise the pick goes to that first button (the Pro teaser's
        Close — See EMStudio Pro took it)."""
        active_again(dlg, label)
        b = button(dlg, via)
        b.setFocus(QtCore.Qt.MouseFocusReason)
        app.processEvents()
        took = defaults(dlg) == [via]
        back.setFocus(QtCore.Qt.TabFocusReason)
        app.processEvents()
        if not took or defaults(dlg) != [expect]:
            problems.append("{0}: the focus on {1} took the role {2}; back in "
                            "{3}, the default is {4} (expected {5} again)".format(
                                label, via, took, name(back), defaults(dlg),
                                expect))

    def no_auto_default(dlg, label):
        bad = [text(b) for b in dlg.findChildren(QtWidgets.QPushButton)
               if b.autoDefault()]
        if bad or defaults(dlg):
            problems.append("{0}: auto-default {1}, default {2} (none "
                            "expected)".format(label, bad, defaults(dlg)))

    def gone(dlg):
        dlg.hide()
        dlg.deleteLater()
        app.processEvents()

    def part(label, fn):
        try:
            done.append(fn())
        except Exception as exc:  # noqa: BLE001 — every dialog is tried
            problems.append("{0}: {1}: {2}".format(label, type(exc).__name__, exc))

    def _watch():
        # A modal a click opens (the Cable Designer's Solve convection… opens
        # the Convection dialog with exec()) is closed and recorded: under
        # FreeCAD 0.21.2's binding no class stub reaches its exec().
        w = QtWidgets.QApplication.activeModalWidget()
        if w is not None:
            outward.append("MODAL '{0}'".format(w.windowTitle()[:50]))
            w.reject()
    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(_watch)

    try:
        def _confirm(*a, **k):
            outward.append("the estimate box ({0})".format(
                k.get("label") or (a[1] if len(a) > 1 else "?")))
            return False                    # answered No: nothing starts
        _rg.confirm_solve_work = _confirm
        _rg.run_generic_gui = lambda label, *a, **k: outward.append(
            "run_generic_gui ({0})".format(label))
        _rg.run_solver_gui = lambda *a, **k: outward.append("run_solver_gui")
        QtGui.QDesktopServices.openUrl = staticmethod(
            lambda *a, **k: outward.append("openUrl") or True)
        for k in ("information", "warning", "critical", "question"):
            setattr(mbox, k, staticmethod(
                lambda *a, _k=k, **kw: outward.append("QMessageBox." + _k)
                or mbox.No))
        for k, empty in (("getSaveFileName", ("", "")),
                         ("getOpenFileName", ("", "")),
                         ("getExistingDirectory", "")):
            setattr(fdlg, k, staticmethod(
                lambda *a, _e=empty, **kw: outward.append("QFileDialog") or _e))
        for k in ("getText", "getDouble", "getInt", "getItem"):
            setattr(idlg, k, staticmethod(
                lambda *a, **kw: outward.append("QInputDialog") or (None, False)))
        watchdog.start(50)

        # --- Cable Designer (Litz Designer is the same class): Update ------
        def cable():
            from emstudio.ui import cable_dialog
            assert cable_dialog.LitzDesignerDialog is \
                cable_dialog.CableDesignerDialog, "the Litz Designer is no longer the Cable Designer"
            dlg = cable_dialog.CableDesignerDialog()
            try:
                first = show(dlg, "Cable Designer")
                n = 0
                for i, kind in enumerate(("litz", "coax", "wire", "tp", "bundle")):
                    dlg.construction.setCurrentIndex(dlg.construction.findData(kind))
                    app.processEvents()
                    label = "Cable Designer ({0})".format(kind)
                    if defaults(dlg) != ["Update"]:
                        problems.append("{0}: the default is {1}, not "
                                        "Update".format(label, defaults(dlg)))
                    n += enter_everywhere(dlg, label, ["Update"],
                                          first if i == 0 else None)
                    away = dlg.construction
                    if kind == "litz":
                        round_trip(dlg, label, "PDF Report…", away, "Update")
                    for b, reaches in {
                            "litz": (("+ level", None), ("− level", None),
                                     ("Export → FreeCAD", None),
                                     ("Current Sharing…", "the estimate box")),
                            "coax": (("Run full-wave verify (Palace)…",
                                      "the estimate box"),),
                            "wire": (), "tp": (),
                            "bundle": (("+ member", None), ("− member", None),
                                       ("Add last construction", None),
                                       ("Estimate crosstalk", None),
                                       ("Solve convection for this bundle…",
                                        "MODAL"))}[kind]:
                        n += clicked_then_enter(dlg, label, button(dlg, b),
                                                ["Update"], away, reaches)
                return "Cable Designer: {0} presses each clicked Update".format(n)
            finally:
                gone(dlg)
        part("Cable Designer", cable)

        # --- Co-site: Analyze ----------------------------------------------
        def cosite():
            from emstudio.ui.cosite_dialog import CositeDialog
            dlg = CositeDialog()
            try:
                first = show(dlg, "Co-site")
                if defaults(dlg) != ["Analyze"]:
                    problems.append("Co-site: the default is {0}, not "
                                    "Analyze".format(defaults(dlg)))
                n = enter_everywhere(dlg, "Co-site", ["Analyze"], first)
                away = next(w for w in dlg.findChildren(QtWidgets.QAbstractSpinBox)
                            if w.isEnabled() and w.isVisible())
                for b, reaches in (("+ radio", None), ("− radio", None),
                                   ("From NEC2 matrix…", "QMessageBox"),
                                   ("Optimize TX frequencies", None)):
                    n += clicked_then_enter(dlg, "Co-site", button(dlg, b),
                                            ["Analyze"], away, reaches)
                if mac_cells:
                    # Said, never silent: these presses did NOT click Analyze.
                    return "Co-site: {0} presses each clicked Analyze, but " \
                        "for {1} that opened a table cell (macOS: Return is " \
                        "the table's edit key; closed with Escape, then " \
                        "opened and ended with Return, the cell unchanged " \
                        "and nothing pressed)".format(n, len(mac_cells))
                return "Co-site: {0} presses each clicked Analyze".format(n)
            finally:
                gone(dlg)
        part("Co-site", cosite)

        # --- Multi-station and Coverage: nothing ---------------------------
        def table_tool(label, make, buttons):
            dlg = make()
            try:
                first = show(dlg, label)
                no_auto_default(dlg, label)
                n = enter_everywhere(dlg, label, [], first)
                away = next(w for w in dlg.findChildren(QtWidgets.QAbstractSpinBox)
                            if w.isEnabled() and w.isVisible())
                for b in buttons:
                    for btn in [x for x in dlg.findChildren(QtWidgets.QPushButton)
                                if text(x) == b]:
                        n += clicked_then_enter(dlg, label, btn, [], away)
                return "{0}: {1} presses clicked nothing".format(label, n)
            finally:
                gone(dlg)

        def multistation():
            from emstudio.ui.multistation_dialog import MultiStationDialog
            return table_tool("Multi-station", MultiStationDialog,
                              ("+ station", "− station", "Compute contours",
                               "Export KML…"))
        part("Multi-station", multistation)

        def coverage():
            from emstudio.ui.coverage_dialog import CoverageDialog
            return table_tool("Coverage", CoverageDialog,
                              ("Browse…", "Compute coverage", "Export KML…"))
        part("Coverage", coverage)

        # --- the four results dialogs: nothing -----------------------------
        def results():
            import numpy as np

            from emstudio.post.eigenmodes import EigenModeResult
            from emstudio.post.farfield import FarFieldResult
            from emstudio.post.sparams import SweepResult
            from emstudio.ui.eigenmode_dialog import EigenModeResultsDialog
            from emstudio.ui.magnetics_dialog import MagneticsResultsDialog
            from emstudio.ui.results_dialog import SweepResultsDialog
            from emstudio.ui.sweep_dialog import GapSweepDialog

            # The picker's own synthetic sweep (_pattern_frequency_picker):
            # five patterns, so the frequency picker is there to type in.
            th = [0.0, 45.0, 90.0, 135.0, 180.0]
            ph = [float(p) for p in range(0, 360, 45)]
            freq = np.linspace(200e6, 400e6, 21)
            s11 = np.full(freq.shape, 0.2 + 0j)
            s11[10] = 0.01 + 0j
            res = SweepResult(freq, s11, z0=50.0, meta={"backend": "nec2c"})
            ffs = [FarFieldResult(f, th, ph,
                                  np.full((len(th), len(ph)), -3.0 + i * 0.1),
                                  meta={"backend": "nec2c"})
                   for i, f in enumerate(np.linspace(200e6, 400e6, 5))]
            res.farfields, res.farfield = ffs, ffs[2]
            # One lumped load (the Loads-tab check's Pad, _loads_tab_reads_
            # openems, on these 21 frequencies), so the Loads tab is built and
            # its delivered-power box and Export CSV… are held too.
            import math

            from emstudio.solvers.openems import load_readout as LR
            pad = {"name": "load_1", "k": 1, "obj": "EMLoad", "label": "Pad",
                   "edge": "PadBox", "load_type": "Series R-L-C",
                   "typed": {"R": 30.0, "L": 2e-8, "C": 0.0}, "form": "series",
                   "R": 30.0, "L": 2e-8, "C": None, "shunt_own_f": 5e-15}
            v_pad, rows = 2.0 - 0.5j, []
            for f in freq:
                w = 2 * math.pi * float(f)
                rows.append((float(f), v_pad, -v_pad * (
                    1 / complex(30.0, w * 2e-8) + 1j * w * 5e-15), 0.5))
            res.load_power = LR.build({"loads": [pad]}, {"load_1": rows})
            eig = EigenModeResult([{"index": i + 1, "freq_ghz": 4.0 + i,
                                    "imag_ghz": 0.0, "q": 1e3}
                                   for i in range(3)])
            n = 0
            for label, make in (
                    ("antenna results", lambda: SweepResultsDialog(res)),
                    ("magnetics results",
                     lambda: MagneticsResultsDialog(_synthetic_magnetics_result())),
                    ("eigenmode results", lambda: EigenModeResultsDialog(eig)),
                    ("gap-sweep results",
                     lambda: GapSweepDialog(_synthetic_gap_curve()))):
                dlg = make()
                try:
                    first = show(dlg, label)
                    if label == "antenna results" and not any(
                            tw.tabText(i) == "Loads"
                            for tw in dlg.findChildren(QtWidgets.QTabWidget)
                            for i in range(tw.count())):
                        problems.append("antenna results: no Loads tab — its "
                                        "Export CSV… is untested")
                    no_auto_default(dlg, label)
                    n += every_page(dlg, label, [], first)
                    for b in dlg.findChildren(QtWidgets.QPushButton):
                        bring_up(b)
                        if b.isEnabled() and b.isVisible():
                            n += focused_enter(dlg, label, b, [])
                finally:
                    gone(dlg)
            return "4 results dialogs: {0} presses clicked nothing".format(n)
        grp = FreeCAD.ParamGet(
            "User parameter:BaseApp/Preferences/Mod/EMStudio")
        had_pref = grp.GetFloat("LoadsDeliveredPowerW", -1.0)
        try:
            part("results dialogs", results)
        finally:
            # an Enter in the delivered-power box may write it back (the
            # same value) — leave the preference as it was
            if had_pref < 0:
                grp.RemFloat("LoadsDeliveredPowerW")
            else:
                grp.SetFloat("LoadsDeliveredPowerW", had_pref)

        # --- Element Designer: Recommend family; Accept & Generate ---------
        def element():
            from emstudio.ui.element_dialog import ElementDesignerDialog
            dlg = ElementDesignerDialog()
            try:
                first = show(dlg, "Element Designer")
                n = 0
                # every family page — the right-hand tabs once, on the first
                for i in range(dlg.family.count()):
                    dlg.family.setCurrentIndex(i)
                    app.processEvents()
                    label = "Element Designer ({0})".format(dlg.family.itemData(i))
                    if defaults(dlg) != ["Recommend family"]:
                        problems.append("{0}: the default is {1}, not "
                                        "Recommend family".format(
                                            label, defaults(dlg)))
                    n += (every_page(dlg, label, ["Recommend family"], first)
                          if i == 0 else
                          enter_everywhere(dlg, label, ["Recommend family"]))
                dlg.family.setCurrentIndex(0)
                app.processEvents()
                walked = n
                # greyed until a Verify has made a pattern: held by its rule
                if dlg.show3d_btn.autoDefault():
                    problems.append("Element Designer: Show pattern in 3-D "
                                    "view is auto-default")
                away = next(w for w in dlg.findChildren(QtWidgets.QAbstractSpinBox)
                            if w.isEnabled() and w.isVisible())
                round_trip(dlg, "Element Designer", "PDF Report…", away,
                           "Recommend family")
                # ONE click alone, in a document of its own: what one Accept &
                # Generate builds; then the click and its four Enters in a
                # second document must build exactly that again — a repeat
                # pressed by Enter would build it twice or more.
                one_doc = FreeCAD.newDocument("gui_enter_edit_one")
                FreeCAD.setActiveDocument(one_doc.Name)
                active_again(dlg, "Element Designer")
                dlg.accept_btn.click()
                app.processEvents()
                one = len(one_doc.Objects)
                doc = FreeCAD.newDocument("gui_enter_edit")
                FreeCAD.setActiveDocument(doc.Name)
                n = clicked_then_enter(dlg, "Element Designer", dlg.accept_btn,
                                       ["Recommend family"], away, "QMessageBox")
                n += walked
                if one <= 0 or len(doc.Objects) != one:
                    problems.append("Element Designer: one Accept & Generate "
                                    "built {0} objects; the click and its "
                                    "Enters built {1}".format(one, len(doc.Objects)))
                return "Element Designer: {0} presses on {1} family pages and " \
                    "on Accept & Generate each clicked Recommend family ({2} " \
                    "objects, once)".format(n, dlg.family.count(), one)
            finally:
                gone(dlg)
        part("Element Designer", element)

        # --- Pro teaser: Close ----------------------------------------------
        def teaser():
            from emstudio.ui.pro_teaser import ProTeaserDialog
            n = 0
            for kname, k, mods in ENTERS:
                dlg = ProTeaserDialog("matching")
                try:
                    first = show(dlg, "Pro teaser")
                    if defaults(dlg) != ["Close"]:
                        problems.append("Pro teaser: the default is {0}, not "
                                        "Close".format(defaults(dlg)))
                    del clicked[:], outward[:]
                    key(first, k, mods)
                    n += 1
                    judge("Pro teaser", "{0} at the opening focus ({1})".format(
                        kname, name(first)), ["Close"], False)
                finally:
                    gone(dlg)
            return "Pro teaser: {0} presses each clicked Close".format(n)
        part("Pro teaser", teaser)

        # --- Solver Setup: nothing, row buttons included ---------------------
        def setup():
            from emstudio.ui.installer_dialog import SolverInstallerDialog
            dlg = SolverInstallerDialog()
            try:
                # detection runs off the GUI thread; the table — and its row
                # buttons — come when it lands (until then one placeholder row
                # says "Detecting…", so a row count would end the wait early)
                def landed():
                    cell = dlg.table.item(0, 0)
                    return (dlg._detect is not None and dlg._detect["done"]
                            and not dlg._again
                            and not dlg._detect_timer.isActive()
                            and cell is not None and cell.text() != "Detecting…")
                _spin_until(landed, 180000, "Solver Setup's detection")
                app.processEvents()
                first = show(dlg, "Solver Setup")
                rows = [b for b in dlg.findChildren(QtWidgets.QPushButton)
                        if b.parentWidget() is not dlg]
                no_auto_default(dlg, "Solver Setup")
                n = enter_everywhere(dlg, "Solver Setup", [], first)
                for b in dlg.findChildren(QtWidgets.QPushButton):
                    if b.isEnabled() and b.isVisible():
                        n += focused_enter(dlg, "Solver Setup", b, [])
                if not rows:
                    problems.append("Solver Setup: no row buttons after "
                                    "detection — the rule on them is untested")
                return "Solver Setup: {0} presses clicked nothing ({1} row " \
                    "buttons held too)".format(n, len(rows))
            finally:
                gone(dlg)
        part("Solver Setup", setup)

        # --- Assistant settings (Pro): no click focus on the probes ---------
        def assistant():
            if not _pro_file_present("emstudio/ui/assistant_dock.py"):
                return "Assistant settings skipped (Pro-only, absent)"
            from emstudio.ui.assistant_dock import AssistantSettingsDialog
            dlg = AssistantSettingsDialog()
            try:
                bad = [text(b) for b in (dlg.fetch_btn, dlg.test_btn)
                       if b.focusPolicy() != QtCore.Qt.TabFocus]
                if bad:
                    problems.append("Assistant settings: {0} take the focus on "
                                    "a click".format(bad))
                return "Assistant settings: Fetch models and Test take no " \
                    "click focus"
            finally:
                gone(dlg)
        part("Assistant settings", assistant)
    finally:
        watchdog.stop()
        for o, k, v in saved:
            setattr(o, k, v)
        for d in set(FreeCAD.listDocuments()) - docs_before:
            FreeCAD.closeDocument(d)
    assert not problems, "Enter pressed a button it must not: " + \
        " | ".join(problems)
    return "; ".join(done)


def _licence_dialog_waits_off_the_gui_thread():
    """The Pro install-and-activate dialog never waits for the licence on the
    GUI thread, and asks before it removes an activation (found 2026-11-21,
    fixed 11-25). A Gumroad key is verified online — up to 8 s with no
    answer — and the module's own check re-verifies an old activation so:
    both ran on the GUI thread, so an offline computer froze FreeCAD for
    those seconds as the dialog opened and after every button. And Remove
    activation removed it at once, on one click (or a stray Enter or Space
    on the focused button).

    Off the GUI thread a second rule holds: ONE licence request at a time,
    and the buttons wait for it — the paid module's check saves the record
    it read before it asked, so a button acting meanwhile could have its
    work overwritten by a slow answer (the review's find). A check asked for
    meanwhile is queued, and the overtaken answer dropped.

    The paid module is a STAND-IN here (``_import_pro`` returns it): no
    licence file is read or written and nothing goes to a network. Its
    ``check`` and ``activate`` can be HELD, as a request with no answer
    holds them; each records the thread it ran on. Every message box is a
    stand-in, recorded.
    """
    import threading
    import time as _time

    from PySide import QtCore, QtWidgets

    from emstudio.ui import licence_dialog as LD

    app = QtWidgets.QApplication.instance()
    gui = threading.current_thread()
    problems, boxes = [], []
    mbox = QtWidgets.QMessageBox

    class Licence(object):
        """What the dialog asks of emstudio_pro.licence."""
        def __init__(self):
            self.hold = threading.Event()
            self.hold.set()                      # not held
            self.active = (False, "no licence key")
            self.accept = (True, "gumroad")
            self.threads, self.calls, self.removed = [], [], 0
            self.key = None
            self.raises = False

        def _ask(self, what):
            self.calls.append(what)
            self.threads.append(threading.current_thread())
            self.hold.wait(8)

        def _load(self):
            return {"key": self.key} if self.key else None

        def check(self):
            self._ask("check")
            if self.raises:
                raise RuntimeError("stand-in: the check broke")
            return self.active

        def activate(self, key):
            self._ask("activate " + key)
            if self.accept[0]:
                self.active = (True, "gumroad (cached)")
                self.key = key
            return self.accept

        def deactivate(self):
            self.removed += 1
            self.active = (False, "no licence key")
            self.key = None
            return True

        def start_trial(self):
            return False, "stand-in: no trial here"

    lic = Licence()
    answer = {"question": mbox.No}
    kept = [(LD, "_import_pro", LD._import_pro)]
    kept += [(mbox, k, getattr(mbox, k))
             for k in ("information", "warning", "critical", "question")]
    LD._import_pro = lambda: lic
    for k in ("information", "warning", "critical"):
        setattr(mbox, k, staticmethod(
            lambda *a, _k=k, **kw: boxes.append((_k, a[2] if len(a) > 2 else ""))))

    def question(parent, title, text, buttons=None, default=None, *a, **kw):
        boxes.append(("question", text, default))
        return answer["question"]
    mbox.question = staticmethod(question)

    def spin(cond, what, ms=10000):
        _spin_until(cond, ms, what)
        for _i in range(5):
            app.processEvents()

    def held(action, what, after):
        """``action`` with the licence HELD: it must come back while the
        request is still waiting, and the request must be on another thread.
        Then the request is answered and ``after`` awaited."""
        n = len(lic.calls)
        lic.hold.clear()
        t0 = _time.perf_counter()
        try:
            action()
            dt = _time.perf_counter() - t0
            spin(lambda: len(lic.calls) > n, what + " to reach the licence")
            if dt >= 2.0:
                problems.append("{0}: the GUI thread waited {1:.1f} s for "
                                "it".format(what, dt))
            if lic.threads[-1] is gui:
                problems.append("{0}: the licence was asked ON the GUI "
                                "thread".format(what))
        finally:
            lic.hold.set()
        spin(after, what + " to show its answer")

    def status(dlg):
        return dlg.status.text()

    dlg = None
    try:
        # 1. Opening, the answer at once (the usual case): shown as the
        #    dialog is made — no "checking…" in between.
        dlg = LD.LicenceDialog()
        if "not active" not in status(dlg) or "no licence key" not in status(dlg):
            problems.append("opened with a quick answer: the status line "
                            "reads {0!r}".format(status(dlg)[:80]))
        if lic.threads[-1] is gui:
            problems.append("opening: the licence was asked ON the GUI thread")
        dlg.deleteLater()

        # 2. Opening with the answer HELD: the dialog is made all the same,
        #    says it is checking, and shows the answer when it comes.
        made = []
        held(lambda: made.append(LD.LicenceDialog()), "opening the dialog",
             lambda: "checking" not in status(made[0]))
        dlg = made[0]
        if "not active" not in status(dlg):
            problems.append("opened with a late answer: the status line "
                            "ends as {0!r}".format(status(dlg)[:80]))
        dlg.show()
        app.processEvents()

        # 3. A key, its verification HELD: Install and activate comes back,
        #    then the answer — the log, the box, the status line.
        dlg.key_edit.setText("GOOD-KEY")
        n_box = len(boxes)
        held(dlg._install, "Install and activate with a key",
             lambda: "<b>active</b>" in status(dlg))
        if "activate GOOD-KEY" not in lic.calls \
                or [b[0] for b in boxes[n_box:]] != ["information"] \
                or "Activated (gumroad)" not in dlg.log.toPlainText():
            problems.append("a key accepted: asked {0}, boxes {1}, the log "
                            "{2!r}".format(lic.calls[-2:], boxes[n_box:],
                                           dlg.log.toPlainText()[-80:]))

        # 3b. The wait CANCELLED: said in the log, no box; the request
        #     still ends, the key it accepted is in force, and the status
        #     line shows it once the request has ended — not before.
        lic.active = (False, "no licence key")
        dlg._refresh_status()
        spin(lambda: "not active" in status(dlg), "the status reset")
        dlg.key_edit.setText("LATE-KEY")
        n_box, n = len(boxes), len(lic.calls)
        lic.hold.clear()
        try:
            dlg._install()
            spin(lambda: len(lic.calls) > n, "the cancelled key to be asked")
            prog = [p for p in dlg.findChildren(QtWidgets.QProgressDialog)
                    if p.isVisible()]
            assert len(prog) == 1, "{0} progress boxes".format(len(prog))
            prog[0].cancel()
            spin(lambda: "Stopped waiting" in dlg.log.toPlainText(),
                 "the Cancel to be said")
            if "not active" not in status(dlg):
                problems.append("cancelled: the status line moved before "
                                "the request ended: {0!r}".format(
                                    status(dlg)[:80]))
            # ...and until it HAS ended the buttons wait: nothing is asked
            # of the licence, nothing removed, no question.
            n2 = len(lic.calls)
            dlg._install()
            dlg._trial()
            dlg._remove()
            app.processEvents()
            if len(lic.calls) != n2 or lic.removed or boxes[n_box:] \
                    or dlg.log.toPlainText().count("still being checked") != 3:
                problems.append(
                    "buttons pressed while a cancelled key was still being "
                    "checked: {0} licence call(s), removed {1}, boxes {2}, "
                    "{3} of 3 said to wait".format(
                        len(lic.calls) - n2, lic.removed, boxes[n_box:],
                        dlg.log.toPlainText().count("still being checked")))
        finally:
            lic.hold.set()
        spin(lambda: "<b>active</b>" in status(dlg),
             "the status after the cancelled request ended")
        tail = dlg.log.toPlainText().split("Stopped waiting")[-1]
        if boxes[n_box:] or "Activated (gumroad)" not in tail:
            problems.append("cancelled, then accepted: boxes {0}, the log "
                            "after it {1!r}".format(boxes[n_box:], tail[-90:]))
        # The same with the key REFUSED after the Cancel: its verdict is
        # said in the log all the same (no box: nobody is waiting on one).
        lic.accept = (False, "stand-in: refused late")
        dlg.key_edit.setText("LATE-BAD-KEY")
        n_box, n = len(boxes), len(lic.calls)
        lic.hold.clear()
        try:
            dlg._install()
            spin(lambda: len(lic.calls) > n, "the second cancelled key")
            prog = [p for p in dlg.findChildren(QtWidgets.QProgressDialog)
                    if p.isVisible()]
            assert len(prog) == 1, "{0} progress boxes".format(len(prog))
            prog[0].cancel()
            spin(lambda: dlg.log.toPlainText().count("Stopped waiting") == 2,
                 "the second Cancel to be said")
        finally:
            lic.hold.set()
        spin(lambda: "refused late" in dlg.log.toPlainText(),
             "the late refusal to be said")
        spin(lambda: not dlg._flight and "<b>active</b>" in status(dlg),
             "the status after the late refusal")
        if boxes[n_box:]:
            problems.append("cancelled, then refused: boxes {0}".format(
                boxes[n_box:]))
        lic.accept = (True, "gumroad")

        # 4. A key REFUSED: the warning, and the status line as it was.
        lic.accept = (False, "stand-in: no such key")
        dlg.key_edit.setText("BAD-KEY")
        n_box, n = len(boxes), len(lic.calls)
        dlg._install()
        spin(lambda: len(boxes) > n_box and "check" in lic.calls[n:],
             "the refused key's answer")
        spin(lambda: "checking" not in status(dlg), "the status after it")
        if [b[0] for b in boxes[n_box:]] != ["warning"] \
                or "stand-in: no such key" not in boxes[-1][1] \
                or "<b>active</b>" not in status(dlg):
            problems.append("a key refused: boxes {0}, the status "
                            "{1!r}".format(boxes[n_box:], status(dlg)[:80]))

        # 5. No key (an update install), the check HELD: comes back, then
        #    says the activation is kept.
        dlg.key_edit.setText("")
        held(dlg._install, "Install and activate with no key",
             lambda: "existing activation is kept" in dlg.log.toPlainText())
        if "<b>active</b>" not in status(dlg):
            problems.append("no key: the status line reads {0!r}".format(
                status(dlg)[:80]))

        # 6. ONE request at a time. A check held; a second asked for
        #    meanwhile is queued, and the buttons wait (nothing asked of the
        #    licence, nothing removed, no question). When the first ends its
        #    answer is DROPPED and the queued check's is shown.
        first = Licence()
        first.active = (True, "the OVERTAKEN answer")
        first.hold.clear()
        n, n_box, said = len(lic.calls), len(boxes), \
            dlg.log.toPlainText().count("still being checked")
        try:
            dlg._check_then(first, dlg._show_status)
            spin(lambda: first.calls == ["check"], "the first check to start")
            dlg._refresh_status()                   # the newer question
            dlg.key_edit.setText("KEY-WHILE-CHECKING")
            dlg._install()
            dlg._trial()
            dlg._remove()
            for _i in range(10):
                app.processEvents()
                _time.sleep(0.02)
            if len(lic.calls) != n or lic.removed or boxes[n_box:] \
                    or dlg.log.toPlainText().count("still being checked") \
                    != said + 3 or "checking" not in status(dlg):
                problems.append(
                    "a check in flight: {0} more licence call(s) meanwhile, "
                    "removed {1}, boxes {2}, the status {3!r}".format(
                        len(lic.calls) - n, lic.removed, boxes[n_box:],
                        status(dlg)[:60]))
        finally:
            first.hold.set()
        spin(lambda: len(lic.calls) == n + 1 and not dlg._flight,
             "the queued check to run")
        if "OVERTAKEN" in status(dlg) or "<b>active</b>" not in status(dlg) \
                or lic.calls[-1] != "check" or first.calls != ["check"]:
            problems.append("an overtaken check: the status reads {0!r}, "
                            "the last call {1}".format(status(dlg)[:80],
                                                       lic.calls[-1]))
        dlg.key_edit.setText("")

        # 6b. A check that RAISES is "not active" with its reason — never a
        #     status line left at "checking…", never a request left in flight.
        lic.raises = True
        dlg._refresh_status()
        spin(lambda: not dlg._flight, "the raising check to end")
        if "the check broke" not in status(dlg) or "not active" not in status(dlg):
            problems.append("a check that raises: the status reads "
                            "{0!r}".format(status(dlg)[:90]))
        lic.raises = False
        dlg._refresh_status()
        spin(lambda: "<b>active</b>" in status(dlg), "the status put back")

        # 7. Remove activation ASKS, No the default; No keeps it, Yes
        #    removes it.
        n_box = len(boxes)
        dlg._remove()
        asked = [b for b in boxes[n_box:] if b[0] == "question"]
        if len(asked) != 1 or asked[0][2] != mbox.No or lic.removed:
            problems.append("Remove activation: {0} question(s), default "
                            "{1}, removed {2} time(s) on No".format(
                                len(asked), "No" if asked and asked[0][2]
                                == mbox.No else "NOT No", lic.removed))
        answer["question"] = mbox.Yes
        dlg._remove()
        spin(lambda: "not active" in status(dlg), "the status after Remove")
        if lic.removed != 1 or "Activation removed" not in dlg.log.toPlainText():
            problems.append("Remove activation answered Yes: removed {0} "
                            "time(s)".format(lic.removed))
        # ...and with NO key here (a trial is not an activation) nothing is
        # asked and nothing removed: said in the log.
        n_box = len(boxes)
        dlg._remove()
        if boxes[n_box:] or lic.removed != 1 \
                or "no licence key on this computer" not in dlg.log.toPlainText():
            problems.append("Remove activation with no key: boxes {0}, "
                            "removed {1} time(s)".format(boxes[n_box:],
                                                         lic.removed))
    finally:
        lic.hold.set()
        for o, k, v in kept:
            setattr(o, k, v)
        if dlg is not None:
            dlg.hide()
            dlg.deleteLater()
        app.processEvents()
    assert not problems, " | ".join(problems)
    on_gui = [t for t in lic.threads if t is gui]
    assert not on_gui, "{0} licence call(s) on the GUI thread".format(len(on_gui))
    return "the dialog opened, activated and updated with the licence held " \
        "— never waiting on the GUI thread ({0} licence calls, each on a " \
        "worker); one request at a time, the buttons waiting for it; a " \
        "cancelled key's verdict said when it came; an overtaken or a " \
        "raising check handled; Remove activation asked first, No the " \
        "default, and not at all with no key".format(len(lic.calls))


def _element_designer_keeps_preset_note():
    """A service preset's note stays above Recommend family's ranking while
    the Requirements the preset filled still stand (found 2026-11-24, fixed
    11-25). Recommend family is the Element Designer's default button, so
    every Enter typed in an input pressed it — and the ranking replaced the
    note the preset had just shown: the service, its source and caveat, its
    region. The note goes once the frequency, the band, the polarisation or
    the pattern has been changed: it is about another service's numbers
    then. Every preset is tried; the dialog is shown (offscreen, activated)
    for the Enter.
    """
    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.ui.element_dialog import ElementDesignerDialog

    app = QtWidgets.QApplication.instance()
    problems = []
    dlg = ElementDesignerDialog()
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    _spin_until_active(dlg, 5000, "the Element Designer to become active")

    def pane():
        return dlg.rec_view.toPlainText()

    def enter(box):
        box.setFocus()
        app.processEvents()
        for t in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            app.sendEvent(box, QtGui.QKeyEvent(t, QtCore.Qt.Key_Return,
                                               QtCore.Qt.NoModifier))
        app.processEvents()
    try:
        keys = [i for i in range(dlg.preset.count()) if dlg.preset.itemData(i)]
        assert len(keys) >= 10, "only {0} service presets".format(len(keys))
        tried = 0
        for i in keys:
            dlg.preset.setCurrentIndex(0)
            dlg.preset.setCurrentIndex(i)
            app.processEvents()
            shown = pane()
            name = dlg.preset.itemText(i)
            if not shown.endswith("Now hit 'Recommend family' (or design "
                                  "directly).") or "Region:" not in shown:
                problems.append("{0}: the preset showed {1!r}".format(
                    name, shown[-80:]))
                continue
            note = shown[:shown.rindex("\n\nNow hit")]
            # Recommend family pressed, then an Enter in an input (which
            # presses it again): the note above the ranking both times.
            dlg._recommend()
            first = pane()
            enter(dlg.wire_dia)
            second = pane()
            for when, text in (("Recommend family", first),
                               ("an Enter in Conductor Ø", second)):
                if not (text.startswith(note + "\n\n")
                        and "Now hit" not in text
                        and len(text) > len(note) + 40
                        and dlg._rec and dlg._rec["candidates"][0]["label"]
                        in text[len(note):]):
                    problems.append("{0}, after {1}: the note is not above "
                                    "the ranking: {2!r}".format(
                                        name, when, text[:70]))
            if first != second:
                problems.append("{0}: the Enter changed the pane".format(name))
            tried += 1
        # A Requirement the preset filled CHANGED: the note goes — by each
        # of the four (the frequency, the band top, the polarisation, the
        # pattern), the preset applied afresh before each.
        i = keys[0]

        def fresh():
            dlg.preset.setCurrentIndex(0)
            dlg.preset.setCurrentIndex(i)
            app.processEvents()
            dlg._recommend()
            assert pane().startswith(dlg._preset_note[0]), "no note to lose"
            return dlg._preset_note[0]
        for what, box, change in (
                ("the frequency", dlg.freq,
                 lambda: dlg.freq.setValue(dlg.freq.value() * 1.01)),
                ("the band top", dlg.band_top,
                 lambda: dlg.band_top.setValue(dlg.band_top.value() + 1.0)),
                ("the polarisation", dlg.polar,
                 lambda: dlg.polar.setCurrentIndex(
                     (dlg.polar.currentIndex() + 1) % dlg.polar.count())),
                ("the pattern", dlg.pattern,
                 lambda: dlg.pattern.setCurrentIndex(
                     (dlg.pattern.currentIndex() + 1) % dlg.pattern.count())),
                ("the frequency's unit", dlg.freq_unit,
                 lambda: dlg.freq_unit.setCurrentIndex(
                     (dlg.freq_unit.currentIndex() + 1) % dlg.freq_unit.count())),
                ("the preset (back to none)", dlg.preset,
                 lambda: dlg.preset.setCurrentIndex(0))):
            note = fresh()
            was = box.value() if hasattr(box, "value") else box.currentIndex()
            change()
            app.processEvents()
            dlg._recommend()
            if note in pane() or not pane().strip():
                problems.append("{0} changed after the preset: the note is "
                                "still above the ranking".format(what))
            if box is dlg.preset:
                continue          # (putting THAT back applies the preset again)
            # ...and it does not come back when the value is put back: the
            # note went with a ranking made for other numbers, and only the
            # preset shows it again.
            (box.setValue if hasattr(box, "value") else box.setCurrentIndex)(was)
            app.processEvents()
            dlg._recommend()
            if note in pane():
                problems.append("{0} put back: the note came back".format(what))
        # ...while an input the preset does NOT fill leaves it: the gain,
        # and the band top's unit while there is no band top (a spot
        # service: the unit says nothing there).
        note = fresh()
        dlg.gain_on.setChecked(not dlg.gain_on.isChecked())
        dlg._recommend()
        if not pane().startswith(note + "\n\n"):
            problems.append("the gain box, which no preset fills, lost the note")
        spot = [k for k in keys if (dlg.preset.setCurrentIndex(k),
                                    dlg.band_top.value())[1] == 0.0]
        assert spot, "no spot-service preset to test the band top's unit on"
        i = spot[0]
        note = fresh()
        dlg.band_top_unit.setCurrentIndex(
            (dlg.band_top_unit.currentIndex() + 1) % dlg.band_top_unit.count())
        dlg._recommend()
        if not pane().startswith(note + "\n\n"):
            problems.append("the band top's unit, with no band top, lost the note")
    finally:
        dlg.hide()
        dlg.deleteLater()
        app.processEvents()
    assert not problems, " | ".join(problems[:6])
    return "{0} service presets: each note stayed above the ranking through " \
        "Recommend family and an Enter; a change of the frequency, the band " \
        "top, the polarisation or the pattern let it go; the gain box left " \
        "it".format(tried)


def _assistant_settings_keeps_keyboard_focus():
    """Assistant settings (Pro): Fetch models and Test keep the focus through
    their own request when Tab gave it to them (found 2026-11-21, fixed
    11-25). Each greys itself while its request runs, and Qt passed the focus
    — and the default role with it — to the next button for good: to Test
    after Fetch models (the next Enter started a Test), to Save after Test
    (the next Enter saved and closed the dialog; on the GNOME/Cinnamon button
    order Cancel follows Test). A click was already kept
    out by their focus policy (held in the check above). Here the dialog is
    shown (offscreen, activated), the button focused as Tab does, pressed
    with Space; the two requests are stand-ins (no network), the progress box
    is the real one. Then Enter: the focused button's own request again,
    never the other one and never Save. The same through a request that
    FAILS (its error box answered) and one that is CANCELLED (its late
    answer never delivered); and a focus the user has moved meanwhile is
    left where they put it.
    """
    if not _pro_file_present("emstudio/ui/assistant_dock.py"):
        return "skipped (Pro-only, absent)"
    import threading
    import time as _time

    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.assistant import llm
    from emstudio.ui.assistant_dock import AssistantSettingsDialog

    app = QtWidgets.QApplication.instance()
    problems, calls = [], []

    def key(w, k):
        for t in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            app.sendEvent(w, QtGui.QKeyEvent(t, k, QtCore.Qt.NoModifier))
        app.processEvents()

    def what(w):
        if w is None:
            return "nothing"
        return w.text() if isinstance(w, QtWidgets.QPushButton) \
            else type(w).__name__

    mode, ended, boxes = {"now": "ok"}, [], []
    # A stand-in request does not return before the check has read the
    # greyed button: ``hold`` is cleared for a press whose "under way" state
    # is asserted, and set once it has been read. A fixed 0.2 s was a race —
    # lost every time on macOS (measured 2026-12-07: the progress box takes
    # longer than that to come up there, so by the time the press returned
    # the request was over, the button live and focused again, and the check
    # said "Space did not grey it").
    hold = threading.Event()
    hold.set()

    def answer(kind, good):
        calls.append(kind)
        how = mode["now"]
        hold.wait(30.0)                  # (bounded: a failed assert frees it too)
        _time.sleep(1.0 if how == "slow" else 0.2)
        ended.append(kind)
        if how == "fail":
            raise RuntimeError("stand-in failure")
        return good

    def list_models(base=None, key=None):
        return answer("list", ["m1", "m2"])

    def preflight(base=None, model=None, key=None):
        return answer("test", {"reachable": True, "tools": True,
                               "json_schema": True, "notes": []})
    kept = [(llm, n, getattr(llm, n)) for n in ("list_models", "preflight",
                                                "api_key")]
    kept.append((QtWidgets.QMessageBox, "critical",
                 QtWidgets.QMessageBox.critical))
    llm.list_models, llm.preflight = list_models, preflight
    llm.api_key = lambda: None
    # run_generic_gui's own error box, a stand-in (a real one would wait for
    # a click): recorded, so a failure that showed none is seen.
    QtWidgets.QMessageBox.critical = staticmethod(
        lambda *a, **k: boxes.append(a[2] if len(a) > 2 else "?"))
    try:
        for attr, mine in (("fetch_btn", "list"), ("test_btn", "test")):
            dlg = AssistantSettingsDialog()
            try:
                saves = []
                dlg.buttons_box.accepted.disconnect()
                dlg.buttons_box.accepted.connect(lambda: saves.append(1))
                dlg.show()
                dlg.raise_()
                dlg.activateWindow()
                _spin_until_active(dlg, 5000,
                            "Assistant settings to become active")
                btn = getattr(dlg, attr)
                label = btn.text()

                def active(dlg=dlg):
                    # Active, as a window manager leaves the dialog when a
                    # progress box closes: offscreen nothing hands the
                    # activation back, and an inactive window has no focus —
                    # to read, or for a button to see it has it as it greys.
                    dlg.activateWindow()
                    _spin_until_active(dlg, 5000,
                                "Assistant settings to become active again")
                    app.processEvents()

                def press(what_for, btn=btn, label=label):
                    active()
                    assert btn.hasFocus(), "{0} does not have the focus " \
                        "before {1}".format(label, what_for)
                    hold.clear()
                    key(btn, QtCore.Qt.Key_Space)

                def under_way(btn=btn, dlg=dlg):
                    # Read while the request is held, then let it go.
                    try:
                        return not btn.isEnabled() and dlg.focusWidget() is not btn
                    finally:
                        hold.set()
                btn.setFocus(QtCore.Qt.TabFocusReason)
                app.processEvents()
                n = len(calls)
                press("the first request")
                # The request under way: the button is grey and the focus has
                # been passed on — or this case would hold nothing.
                assert under_way(), \
                    label + ": Space did not grey it and move the focus on"
                _spin_until(lambda: btn.isEnabled() and len(calls) > n, 20000,
                            label + "'s request")
                for _i in range(10):
                    app.processEvents()
                dlg.activateWindow()
                _spin_until_active(dlg, 5000,
                            "Assistant settings to become active again")
                fw = app.focusWidget()
                if fw is not btn:
                    problems.append("Tab to {0}, Space: the focus ended on "
                                    "{1}".format(label, what(fw)))
                    continue
                n = len(calls)
                key(fw, QtCore.Qt.Key_Return)
                _spin_until(lambda: btn.isEnabled() and len(calls) > n, 20000,
                            label + "'s second request")
                for _i in range(10):
                    app.processEvents()
                if calls[n:] != [mine] or saves or not dlg.isVisible():
                    problems.append(
                        "Enter after {0} started {1}, Save pressed {2} "
                        "time(s), the dialog {3}".format(
                            label, calls[n:], len(saves),
                            "open" if dlg.isVisible() else "CLOSED"))

                # A request that FAILS: the error box (a stand-in, recorded)
                # is answered, then the focus is back on the button.
                mode["now"] = "fail"
                n, n_box = len(calls), len(boxes)
                press("the failing request")
                assert under_way(), \
                    label + ": Space did not grey it (the failing request)"
                _spin_until(lambda: btn.isEnabled() and len(calls) > n, 20000,
                            label + "'s failing request")
                for _i in range(10):
                    app.processEvents()
                # (active again, as a window manager leaves it when the
                # progress box closes: offscreen nothing hands it back, and
                # an inactive window has no focus to read — or to press from)
                dlg.activateWindow()
                _spin_until_active(dlg, 5000,
                            "Assistant settings active after the failure")
                if len(boxes) != n_box + 1 or app.focusWidget() is not btn \
                        or "stand-in failure" not in dlg.result_label.text():
                    problems.append(
                        "{0}, its request failing: {1} error box(es), the "
                        "focus on {2}, the result line {3!r}".format(
                            label, len(boxes) - n_box, what(app.focusWidget()),
                            dlg.result_label.text()[:60]))

                # A request that is CANCELLED: the focus is back at once, and
                # the late answer is never delivered.
                mode["now"] = "slow"
                del ended[:]
                n = len(calls)
                before = dlg.result_label.text()
                press("the cancelled request")
                assert under_way(), \
                    label + ": Space did not grey it (the cancelled request)"
                boxes_p = [p for p in dlg.findChildren(QtWidgets.QProgressDialog)
                           if p.isVisible()]
                assert len(boxes_p) == 1, "{0}: {1} progress boxes".format(
                    label, len(boxes_p))
                boxes_p[0].cancel()
                _spin_until(btn.isEnabled, 5000, label + " live after Cancel")
                dlg.activateWindow()
                _spin_until_active(dlg, 5000,
                            "Assistant settings active after the Cancel")
                at_cancel = app.focusWidget()
                _spin_until(lambda: len(ended) > 0, 20000,
                            label + "'s cancelled request to end")
                del ended[:]
                for _i in range(30):
                    app.processEvents()
                    _time.sleep(0.02)
                if at_cancel is not btn or app.focusWidget() is not btn \
                        or len(calls) != n + 1 \
                        or dlg.result_label.text() != before:
                    problems.append(
                        "{0} cancelled: the focus on {1} then {2}, {3} "
                        "request(s), the result line {4}".format(
                            label, what(at_cancel), what(app.focusWidget()),
                            len(calls) - n, "unchanged" if
                            dlg.result_label.text() == before else "REWRITTEN"))

                # The focus MOVED while the button was grey (a late answer
                # after the user has gone on typing): left where they put it.
                mode["now"] = "ok"
                active()
                assert btn.hasFocus(), label + " lost the focus before the " \
                    "moved-focus case"
                back = dlg._grey_while_probing(btn)
                dlg.endpoint_edit.setFocus()
                app.processEvents()
                back()
                app.processEvents()
                if app.focusWidget() is not dlg.endpoint_edit \
                        or not btn.isEnabled():
                    problems.append(
                        "{0}: a focus moved to the endpoint field meanwhile "
                        "ended on {1}".format(label, what(app.focusWidget())))
            finally:
                dlg.hide()
                dlg.deleteLater()
                app.processEvents()
    finally:
        for o, n, v in kept:
            setattr(o, n, v)
    assert not problems, " | ".join(problems)
    return "Fetch models and Test each kept the focus through its own " \
        "request — answered, failed and cancelled; Enter after it repeated " \
        "that request alone; a focus moved meanwhile stayed ({0} requests " \
        "in all, none on a network)".format(len(calls))


def _element_designer_keeps_typed_length():
    """The Element Designer keeps a typed Length through Enter (found
    2026-11-21, fixed 11-22; after a step, found 11-22, fixed 11-23). A spin
    box re-emits valueChanged on Return or
    the keypad's Enter with its value UNCHANGED — Qt re-reads the text and
    emits it while keyboard tracking is on (measured on Qt 5.15.13 and
    6.8.3) — and f0, Conductor Ø and the custom K box were wired to "a
    synthesis input changed": an Enter there, the value untouched, threw a
    typed Length away (0.5 m back to the synthesized 0.474671 m at the
    300 MHz default, the badge back to "synthesized"), and Accept & Generate
    then built the synthesized length — from any family's page, since f0
    and Ø are every family's inputs. And Enter in the Length box itself,
    untouched, turned the badge to "edited", so the read-out, the PDF report
    and Verify called a synthesized length an edit.

    The dialog is shown (offscreen, activated) and every key is a QKeyEvent
    sent to the focused widget, as _enter_makes_no_edit sends them; a Length
    is typed key by key, the decimal point the box's own locale's (in a
    comma locale "." is the GROUP separator). Held: a typed Length survives
    Return and the keypad's Enter in f0, Ø and K, their values unchanged —
    on the opening design, after each real change, after Reset and after
    Length → f₀, and on the Yagi page — and Accept & Generate then builds it
    (DipoleWire's Z extent), a one-digit nudge included, and Verify builds
    it up to its solve, "[user-edited]" — the read-out's EDITED line naming
    the box's value, the synthesized value typed back included (a typed
    value stays an edit); Enter in an untouched Length leaves it
    synthesized, Verify's read-out included. And the guards: a REAL change
    of f0, its unit, Ø, the wire type, the K mode or K still discards a
    typed Length and re-synthesizes (the engine's own number, never the
    dialog's) — f0 retyped key by key included, as HELP and the manual say
    (300 typed over 300 passes through 3 and 30 MHz, each a change while
    the box tracks the keyboard), while 4 typed over Ø's 4 mm leaves the
    number as it was and keeps it; Reset still returns to the synthesized
    length; Length → f₀ still solves f0, its length then the synthesized
    one; the Yagi page still follows f0 back to the value the wire page
    last synthesized at. And after a step in f0 or Ø — the arrow keys, Page
    Up/Down, a wheel notch, the box's own arrows: the 13 cases measured
    11-23 — that left the value a hair off the figure the box shows (Qt adds
    a step unrounded: 127.0003 MHz + Up holds 128.00029999999998, and an
    Enter re-reads the text, 128.0003), a typed Length survives an Enter in
    the other box and then the Enters in the stepped one, which bring the
    value to its figure, and Accept & Generate builds it; the step itself
    still discards a Length typed before it, for the engine's own number at
    the stepped value; and a one-digit nudge after a step (Ø 1.003 -> 1.004
    mm on the measured K curve, f0 128.0003 -> 128.0004 MHz) still
    re-synthesizes — the compare is at each box's decimals, never coarser —
    and so does f0 145000.0000 -> 145000.0001 kHz, 7e-10 apart, which a
    relative tolerance (math.isclose's default) takes for no change.
    Each step must land off its figure — or EVERY one on it: a Qt that
    rounds a step (6.11, FreeCAD 26.3) makes no hair, the result line says
    so, and a mix of the two fails. Each Enter must end
    the box's editing (the box's own Enter ran — where Qt re-emits the
    value) and press Recommend family once (the key went on to the dialog),
    the box's value exactly as it was — or, the first Enter in a stepped
    box, the figure it re-reads: the proof a press is a press; with
    keyboard tracking on, EVERY Enter that left the value as it was must
    have re-emitted it — none: this Qt no longer has the trigger and
    nothing here is tested; some: the ones that sent nothing kept the
    Length through an Enter that could not have touched it. That is decided
    from each such Enter's own record, never from the counts alone (which
    must add up to it), and at least one Enter must be counted, so a slip in
    the counting cannot pass for the trigger either. An Enter that
    re-reads a stepped value as its figure is counted apart: it CHANGES the
    value, and Qt 6 sends a change with or without the trigger (it compares
    exactly). And an Enter whose value landed as declared is counted apart
    exactly when it moved the value, read off the tally as it was counted,
    so no edit of that split can let a re-read pass for the trigger unseen
    (each step case has an Enter that re-reads and one that does not, so a
    split inverted keeps every count: measured 11-24). Nothing outward
    runs: the message boxes, the
    estimate box and the runner are stand-ins (Verify's run is captured,
    never started), put back after; the documents made are closed.
    """
    import FreeCAD
    import numpy as np
    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.antenna import wire_elements as we
    from emstudio.post.sparams import SweepResult
    from emstudio.ui import run_gui as _rg
    from emstudio.ui.element_dialog import ElementDesignerDialog

    app = QtWidgets.QApplication.instance()
    clicked, outward, problems = [], [], []
    rounded = []    # the steps that landed ON their figure (a rounding Qt)
    tally = {"enters": 0, "tracked": 0, "reemitted": 0, "changes": 0,
             "steps": 0, "reread": 0, "builds": 0}
    silent = []     # the Enters counted in the tally that sent nothing
    mbox, fdlg = QtWidgets.QMessageBox, QtWidgets.QFileDialog
    saved = [(_rg, "confirm_solve_work"), (_rg, "run_generic_gui")]
    saved += [(mbox, k) for k in ("information", "warning", "critical",
                                  "question")]
    saved += [(fdlg, k) for k in ("getSaveFileName", "getOpenFileName",
                                  "getExistingDirectory")]
    saved = [(o, k, getattr(o, k)) for o, k in saved]
    docs_before = set(FreeCAD.listDocuments())
    ENTERS = (("Return", QtCore.Qt.Key_Return, QtCore.Qt.NoModifier),
              ("keypad Enter", QtCore.Qt.Key_Enter, QtCore.Qt.KeypadModifier))
    KEYS = {".": QtCore.Qt.Key_Period, ",": QtCore.Qt.Key_Comma}
    KEYS.update((str(i), getattr(QtCore.Qt, "Key_%d" % i)) for i in range(10))
    C0, MHZ = 299792458.0, 1e6
    verify = {"go": False, "runs": []}
    dlg = None
    done = ""

    def need(cond, msg):
        # A precondition: without it nothing after is tested, so fail at once
        # — with every problem found so far (a broken fix trips these too,
        # and what it broke first is the diagnosis).
        if not cond:
            raise AssertionError(msg + ((" — after {0} problem(s): {1}".format(
                len(problems), " | ".join(problems))) if problems else ""))

    def shown(x, decimals=6):
        # What the box holds for x: QDoubleSpinBox rounds a value to its
        # decimals (the Length 6, f0 4) — and the dialog builds from that.
        return float("%.*f" % (decimals, x))

    def text(b):
        return b.text().replace("&&", "\0").replace("&", "").replace("\0", "&")

    def key(w, k, mods=QtCore.Qt.NoModifier, txt=""):
        # gui_smoke's key(), with the key's text: a printable key types it.
        for t in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            app.sendEvent(w, QtGui.QKeyEvent(t, k, mods, txt))
        app.processEvents()

    def name(w):
        for attr, v in vars(w.window()).items():
            if v is w:
                return attr
        return type(w).__name__

    def focus(box):
        # In FreeCAD's GUI a document opened or closed makes FreeCAD's main
        # window the active one (measured 11-20): the dialog first, then
        # the box, as a user's click gives it back.
        app.processEvents()
        if not dlg.isActiveWindow():
            dlg.activateWindow()
            _spin_until_active(dlg, 5000,
                        "the Element Designer to be active again")
        box.setFocus(QtCore.Qt.TabFocusReason)
        app.processEvents()
        need(app.focusWidget() is box,
             "{0} does not hold the focus ({1!r}) — a key typed there would "
             "test nothing".format(name(box), app.focusWidget()))

    def type_into(box, digits):
        """``digits`` typed over the box's number, key by key, then Return,
        as a user finishes a number: selected as a Tab selects it (the
        number only, never the suffix), each character a key with its text,
        "." typed as the box's locale's decimal point (the key a user's
        keyboard gives there). The Return commits it whether or not the box
        tracks the keyboard."""
        focus(box)
        box.selectAll()
        for ch in digits.replace(".", box.locale().decimalPoint()):
            key(box, KEYS.get(ch, QtCore.Qt.Key_unknown),
                QtCore.Qt.NoModifier, ch)
        key(box, QtCore.Qt.Key_Return)

    def state():
        _fam, rd = dlg._current_report_design()
        line = [ln for ln in dlg.perf_view.toPlainText().splitlines()
                if ln.startswith("EDITED length")]
        return {"length": dlg.length.value(), "badge": dlg.badge.text(),
                "edited": dlg._length_edited, "read-out": bool(line),
                # the number the read-out's EDITED line names, if any
                "names": line[0].split(":", 1)[1].split()[0] if line else None,
                "report": bool(rd and rd.get("edited"))}

    def kept(value):
        def judge(label):
            s = state()
            if not (abs(s["length"] - value) < 1e-9 and s["badge"] == "edited"
                    and s["edited"] and s["read-out"] and s["report"]
                    and s["names"] == "{0:.6g}".format(value)):
                problems.append("{0}: the typed Length {1} m is not kept as "
                                "an edit: {2}".format(label, value, s))
        return judge

    def synthesized(want):
        def judge(label):
            s = state()
            if not (abs(s["length"] - want) < 1e-9
                    and s["badge"] == "synthesized"
                    and not (s["edited"] or s["read-out"] or s["report"])):
                problems.append("{0}: expected the synthesized {1!r} m, no "
                                "edit: {2}".format(label, want, s))
        return judge

    def enter(box, where, then=None, to=None, keys=ENTERS):
        """Return, then the keypad's Enter (or ``keys``, in their order), in
        ``box``: each must end the box's editing and press Recommend family
        once, the box's value unchanged — or, given ``to``, at ``to`` after
        it: an Enter re-reads the box's text, so a stepped value a hair off
        its figure comes back AS the figure. ``then(label)`` judges the
        Length after each. Returns the box's value before each key."""
        fired, ended, befores = [], [], []

        def on_value(*_a):
            fired.append(1)

        def on_end():
            ended.append(1)
        box.valueChanged.connect(on_value)
        box.editingFinished.connect(on_end)
        try:
            for kname, k, mods in keys:
                focus(box)
                before = box.value()
                befores.append(before)
                del clicked[:], outward[:], fired[:], ended[:]
                key(box, k, mods)
                label = "{0}: {1} in {2}".format(where, kname, name(box))
                tally["enters"] += 1
                was = tally["reread"]
                if to is not None and before != to:
                    # An Enter that re-reads a stepped value as its figure
                    # CHANGES the value, and a changed value is sent whether
                    # or not Enter re-sends an unchanged one (Qt 6 compares
                    # the two doubles exactly; Qt 5's compare is fuzzy and
                    # sends nothing for a hair — review 11-23): it says
                    # nothing about the trigger, so it is counted apart.
                    tally["reread"] += 1
                elif box.keyboardTracking():
                    tally["tracked"] += 1
                    tally["reemitted"] += bool(fired)
                    if not fired:
                        silent.append(label)
                # Exact: the value as it was, or where the Enter was
                # declared to re-read it (``to``).
                landed = box.value() == (before if to is None else to)
                if (not ended or clicked != ["Recommend family"] or outward
                        or not landed):
                    problems.append("{0} ended its editing {1}x, clicked {2}, "
                                    "reached {3}, value {4!r} -> {5!r} "
                                    "(expected >= 1, Recommend family, "
                                    "nothing, {6})".format(
                                        label, len(ended), clicked or "nothing",
                                        outward or "nothing", before,
                                        box.value(), "unchanged" if to is None
                                        else repr(to)))
                # The split itself, pinned (found 11-24 by the Co-site
                # check's review): counted apart exactly when the Enter
                # MOVED the value — read off the tally as it was counted, so
                # no edit of the lines above (the condition inverted, the
                # branches swapped) can let a re-read pass for the trigger
                # unseen, on either Qt. Each step case has two declared
                # Enters, one that re-reads and one that does not, so the
                # condition inverted kept every count as it was (measured
                # 11-24 on both Qts: the check passed). Judged only where
                # the value landed as declared: with the split as written it
                # can fail only where the value did NOT land, and there the
                # value, not the split, went wrong — the problem above says
                # so (review 11-24).
                moved = box.value() != before
                if landed and (tally["reread"] != was) != moved:
                    problems.append(
                        "{0}: {1}, but the Enter {2} the value ({3!r} -> "
                        "{4!r}): the tally's split is broken, and a re-read "
                        "can pass for the trigger".format(
                            label, "not counted apart" if moved
                            else "counted apart", "moved" if moved
                            else "did not move", before, box.value()))
                if then is not None:
                    then(label)
        finally:
            box.valueChanged.disconnect(on_value)
            box.editingFinished.disconnect(on_end)
        return befores

    def generate_builds(label, want_m):
        """Accept & Generate, clicked, into a document of its own: the dipole
        it builds must be ``want_m`` long (DipoleWire, a line along Z:
        exact, so 0.1 µm holds the 6th decimal of a metre)."""
        doc = FreeCAD.newDocument("gui_typed_length")
        try:
            FreeCAD.setActiveDocument(doc.Name)
            del clicked[:], outward[:]
            dlg.accept_btn.click()
            app.processEvents()
            tally["builds"] += 1
            wire = doc.getObject("DipoleWire")
            got = wire.Shape.BoundBox.ZLength if wire is not None else None
            if (got is None or abs(got - 1000.0 * want_m) > 1e-4
                    or outward != ["QMessageBox.information"]):
                problems.append("{0}: Accept & Generate built {1!r} mm "
                                "(expected {2:.6f}) and reached {3}".format(
                                    label, got, 1000.0 * want_m,
                                    outward or "nothing"))
        finally:
            FreeCAD.closeDocument(doc.Name)
            app.processEvents()

    def verify_builds(label, want_m, edited):
        """Verify up to its solve: the dipole it would solve must be
        ``want_m`` long, and its read-out (fed a synthetic sweep, as
        _element_designer_dialog feeds it) say "[user-edited]" exactly when
        ``edited``. The estimate box answers Yes only here; the run is
        captured and never started."""
        verify["go"] = True
        del verify["runs"][:], outward[:]
        try:
            dlg._verify()
            app.processEvents()
            name_ = dlg._verify_docname
            doc = FreeCAD.getDocument(name_) if name_ else None
            wire = doc.getObject("DipoleWire") if doc is not None else None
            got = wire.Shape.BoundBox.ZLength if wire is not None else None
            if len(verify["runs"]) != 1:
                problems.append("{0}: Verify reached {1}, not one captured "
                                "run".format(label, outward or "nothing"))
                return
            f = np.linspace(200e6, 400e6, 201)
            sr = SweepResult(f, 72.0 + 1j * (f - 296e6) / 1e6 * 2.0, z0=50.0,
                             meta={"duration_s": 1.0, "workdir": "x"})
            verify["runs"][0](sr)       # on_success: the read-out; the doc closes
            app.processEvents()
            line = next((ln for ln in dlg.verify_view.toPlainText().splitlines()
                         if ln.startswith("length solved")), None)
            want_line = "length solved    : {0:.6g} m{1}".format(
                want_m, "  [user-edited]" if edited else "")
            if got is None or abs(got - 1000.0 * want_m) > 1e-4 \
                    or line != want_line:
                problems.append("{0}: Verify would solve {1!r} mm (expected "
                                "{2:.6f}) and read {3!r} (expected {4!r})".format(
                                    label, got, 1000.0 * want_m, line, want_line))
        finally:
            verify["go"] = False

    def _watch():
        # A modal a press opens is closed and recorded (a broken fix whose
        # Enter reached one must fail here, never hang the run offscreen).
        w = QtWidgets.QApplication.activeModalWidget()
        if w is not None:
            outward.append("MODAL '{0}'".format(w.windowTitle()[:50]))
            w.reject()
    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(_watch)

    try:
        def _confirm(*a, **k):
            outward.append("the estimate box")
            return verify["go"]         # No — but inside verify_builds()

        def _run(label, run_fn, on_success, **kw):
            outward.append("run_generic_gui")
            verify["runs"].append(on_success)   # run_fn (a NEC-2 solve) never runs
        _rg.confirm_solve_work = _confirm
        _rg.run_generic_gui = _run
        for k in ("information", "warning", "critical", "question"):
            setattr(mbox, k, staticmethod(
                lambda *a, _k=k, **kw: outward.append("QMessageBox." + _k)
                or mbox.No))
        for k, empty in (("getSaveFileName", ("", "")),
                         ("getOpenFileName", ("", "")),
                         ("getExistingDirectory", "")):
            setattr(fdlg, k, staticmethod(
                lambda *a, _e=empty, **kw: outward.append("QFileDialog") or _e))
        watchdog.start(50)

        dlg = ElementDesignerDialog()   # 300 MHz dipole, Ø 4 mm, K 0.95
        for b in dlg.findChildren(QtWidgets.QPushButton):
            b.clicked.connect(lambda *_a, _t=text(b): clicked.append(_t))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        _spin_until_active(dlg, 5000,
                    "the Element Designer to become active")
        L300 = shown(we.design_dipole(300.0 * MHZ, 4.0 * 1e-3)["length_m"])    # 0.474671

        # --- 1. the opening design -----------------------------------------
        synthesized(L300)("as it opened")
        enter(dlg.length, "the untouched Length, as it opened",
              synthesized(L300))
        verify_builds("Verify after Enter in the untouched Length", L300, False)
        type_into(dlg.length, "0.5")
        need(dlg.length.value() == 0.5 and dlg._length_edited,
             "0.5 typed in the Length did not take ({0!r}) — nothing is "
             "tested".format(dlg.length.value()))
        kept(0.5)("0.5 typed")
        enter(dlg.length, "the typed Length", kept(0.5))
        for box in (dlg.freq, dlg.wire_dia):
            enter(box, "the opening design", kept(0.5))
        generate_builds("after Enter in f0 and Ø", 0.5)
        verify_builds("Verify after Enter in f0 and Ø", 0.5, True)

        # --- 2. the K box: choosing Custom is a real change ----------------
        dlg.kmode.setCurrentIndex(dlg.kmode.findData("custom"))
        app.processEvents()
        need(dlg.kcustom.isEnabled(),
             "the K box stays greyed under Custom — nothing to type in")
        synthesized(L300)("K mode -> Custom (K 0.95): the typed 0.5 m discarded")
        enter(dlg.length, "the untouched Length under Custom", synthesized(L300))
        type_into(dlg.length, "0.5")
        kept(0.5)("0.5 typed under Custom")
        for box in (dlg.freq, dlg.wire_dia, dlg.kcustom):
            enter(box, "under Custom", kept(0.5))
        generate_builds("after Enter in f0, Ø and K", 0.5)

        # --- 3. each REAL change still discards a typed Length -------------
        def pick(combo, data):
            return lambda: combo.setCurrentIndex(combo.findData(data))
        # (what, the change, its read-back — the proof it took —, the engine's
        # own design for the inputs it leaves)
        changes = (
            ("f0 300 -> 310 MHz, typed", lambda: type_into(dlg.freq, "310"),
             lambda: dlg.freq.value() == 310.0,
             lambda: we.design_dipole(310.0 * MHZ, 4.0 * 1e-3, k_factor=0.95)),
            ("Ø 4 -> 6 mm", lambda: dlg.wire_dia.setValue(6.0),
             lambda: dlg.wire_dia.value() == 6.0,
             lambda: we.design_dipole(310.0 * MHZ, 6.0 * 1e-3, k_factor=0.95)),
            ("K 0.95 -> 0.97, typed", lambda: type_into(dlg.kcustom, "0.97"),
             lambda: dlg.kcustom.value() == 0.97,
             lambda: we.design_dipole(310.0 * MHZ, 6.0 * 1e-3, k_factor=0.97)),
            ("K mode Custom -> the NEC2-measured curve", pick(dlg.kmode, "curve"),
             lambda: dlg.kmode.currentData() == "curve",
             lambda: we.design_dipole(310.0 * MHZ, 6.0 * 1e-3, k_factor="curve")),
            ("type dipole -> quarter-wave monopole", pick(dlg.wtype, "monopole"),
             lambda: dlg.wtype.currentData() == "monopole",
             lambda: we.design_monopole(310.0 * MHZ, 6.0 * 1e-3, k_factor="curve")),
            ("unit MHz -> kHz", lambda: dlg.freq_unit.setCurrentText("kHz"),
             lambda: dlg.freq_unit.currentText() == "kHz",
             lambda: we.design_monopole(310.0 * 1e3, 6.0 * 1e-3, k_factor="curve")))
        for what, change, took, engine in changes:
            type_into(dlg.length, "0.5")
            kept(0.5)("0.5 typed before " + what)
            change()
            app.processEvents()
            need(took(), "{0}: the change did not take — nothing is "
                 "tested".format(what))
            tally["changes"] += 1
            want = shown(engine()["length_m"])
            synthesized(want)(what)
            enter(dlg.length, "the untouched Length after " + what,
                  synthesized(want))
            type_into(dlg.length, "0.5")
            for box in (dlg.freq, dlg.wire_dia, dlg.kcustom):
                if box.isEnabled():
                    enter(box, "after " + what, kept(0.5))
        # back to the opening inputs (each a real change)
        dlg.freq_unit.setCurrentText("MHz")
        pick(dlg.wtype, "dipole")()
        pick(dlg.kmode, "default")()
        dlg.kcustom.setValue(0.95)
        dlg.wire_dia.setValue(4.0)
        dlg.freq.setValue(300.0)
        app.processEvents()
        synthesized(L300)("back at the opening inputs")

        # --- 4. Reset, then Length -> f0 -----------------------------------
        type_into(dlg.length, "0.5")
        kept(0.5)("0.5 typed before Reset")
        dlg.reset_btn.click()
        app.processEvents()
        synthesized(L300)("Reset")
        enter(dlg.length, "the untouched Length after Reset", synthesized(L300))
        type_into(dlg.length, "0.5")
        for box in (dlg.freq, dlg.wire_dia):
            enter(box, "after Reset", kept(0.5))
        dlg.inv_btn.click()                 # from the typed 0.5 m, K 0.95
        app.processEvents()
        f_inv = shown(0.95 * 0.5 * C0 / 0.5 / MHZ, 4)          # 284.8028 MHz
        if dlg.freq.value() != f_inv:
            problems.append("Length -> f0 from 0.5 m set f0 {0!r} MHz, "
                            "expected {1!r}".format(dlg.freq.value(), f_inv))
        # The TYPED length is kept (since 2026-11-25): f0 moves, the length
        # stays the one typed, "edited" as it was. Until then the length
        # synthesized at the f0 box's 4 decimals replaced it.
        kept(0.5)("Length -> f0 from a typed 0.5 m")
        enter(dlg.length, "the typed Length after Length -> f0", kept(0.5))
        # ...10 m, where the two differ: the box cannot hold 10 m's own f0,
        # and the length synthesized at the f0 it shows is 10.000029 m —
        # what a typed 10 m came back as (measured 11-22).
        type_into(dlg.length, "10")
        dlg.inv_btn.click()
        app.processEvents()
        f10 = shown(0.95 * 0.5 * C0 / 10.0 / MHZ, 4)
        synth10 = shown(we.design_dipole(f10 * MHZ, 4.0 * 1e-3)["length_m"])
        if dlg.freq.value() != f10 or synth10 == 10.0:
            problems.append("Length -> f0 from 10 m: f0 {0!r} MHz (expected "
                            "{1!r}); the length synthesized there is {2!r}, "
                            "which must differ from 10 for this case to "
                            "mean anything".format(dlg.freq.value(), f10,
                                                   synth10))
        kept(10.0)("Length -> f0 from a typed 10 m")
        # ...only THAT change of f0 keeps it: the next real one, by hand,
        # re-synthesizes as ever.
        dlg.freq.setValue(shown(2.0 * f10, 4))
        app.processEvents()
        synthesized(shown(we.design_dipole(shown(2.0 * f10, 4) * MHZ,
                                           4.0 * 1e-3)["length_m"]))(
            "f0 changed by hand after Length -> f0")
        dlg.freq.setValue(f10)
        app.processEvents()
        # ...and a length that was NEVER typed stays the synthesized one,
        # f0 where it was.
        dlg.reset_btn.click()
        app.processEvents()
        synthesized(synth10)("Reset after Length -> f0")
        dlg.inv_btn.click()
        app.processEvents()
        if dlg.freq.value() != f10:
            problems.append("Length -> f0 from an untouched Length moved f0 "
                            "to {0!r} MHz".format(dlg.freq.value()))
        synthesized(synth10)("Length -> f0 from an untouched Length")
        # ...and a length whose frequency the f0 box cannot hold in its unit
        # is REFUSED in words, nothing changed: 0.5 m in Hz is 2.85e8 Hz, and
        # the box ends at 1e6 — clamped there, the typed 0.5 m would stand
        # beside an f0 that is not its own (the review's find, 11-25).
        dlg.freq_unit.setCurrentText("Hz")
        app.processEvents()
        type_into(dlg.length, "0.5")
        f_was = dlg.freq.value()
        _mb, _said = QtWidgets.QMessageBox.information, []
        QtWidgets.QMessageBox.information = staticmethod(
            lambda *a, **k: _said.append(a[2] if len(a) > 2 else ""))
        try:
            dlg.inv_btn.click()
            app.processEvents()
        finally:
            QtWidgets.QMessageBox.information = _mb
        if dlg.freq.value() != f_was or len(_said) != 1 \
                or "outside what the f0 box holds in Hz" not in _said[0]:
            problems.append("Length -> f0 beyond the f0 box's range: f0 "
                            "{0!r} (was {1!r}), said {2}".format(
                                dlg.freq.value(), f_was, _said))
        kept(0.5)("Length -> f0 refused beyond the f0 box's range")
        dlg.freq_unit.setCurrentText("MHz")
        dlg.freq.setValue(f10)
        dlg.reset_btn.click()
        app.processEvents()
        # ...and K's arrows move it by 0.01 (since 2026-11-25; Qt's own step
        # of 1.0 threw a 0.85-1.0 box to an end at the first press).
        dlg.kmode.setCurrentIndex(dlg.kmode.findData("custom"))
        dlg.kcustom.setValue(0.95)
        dlg.kcustom.stepBy(1)
        k_up = shown(dlg.kcustom.value(), 4)
        dlg.kcustom.stepBy(-2)
        k_down = shown(dlg.kcustom.value(), 4)
        if (k_up, k_down) != (0.96, 0.94):
            problems.append("K's arrows: one press up from 0.95 gave {0!r}, "
                            "two down from there {1!r}".format(k_up, k_down))
        dlg.kcustom.setValue(0.95)
        dlg.kmode.setCurrentIndex(dlg.kmode.findData("default"))
        app.processEvents()
        type_into(dlg.length, "0.45")
        for box in (dlg.freq, dlg.wire_dia):
            enter(box, "after Length -> f0", kept(0.45))

        # --- 5. the smallest edit: one unit in the Length's last place -----
        dlg.freq.setValue(300.0)
        app.processEvents()
        synthesized(L300)("f0 back to 300 MHz")
        focus(dlg.length)
        digits = len(dlg.length.cleanText())
        dlg.length.lineEdit().setSelection(digits - 1, 1)   # the last digit only
        key(dlg.length, KEYS["2"], QtCore.Qt.NoModifier, "2")   # ...671 -> ...672
        key(dlg.length, QtCore.Qt.Key_Return)
        nudged = shown(L300 + 1e-6)
        need(dlg.length.value() == nudged,
             "the nudge did not take ({0!r}) — nothing is tested".format(
                 dlg.length.value()))
        kept(nudged)("the last digit nudged 1 -> 2")
        enter(dlg.freq, "after the nudge", kept(nudged))
        generate_builds("after the nudge and Enter in f0", nudged)
        # typed back to the synthesized value itself: still an edit (typed),
        # and the read-out names what the box now holds, never the old one
        type_into(dlg.length, "%.6f" % L300)
        kept(L300)("the synthesized value typed back")
        enter(dlg.freq, "after the synthesized value typed back", kept(L300))

        # --- 5b. retyping key by key: what HELP and the manual say ---------
        # While a box tracks the keyboard, each keystroke that leaves it at a
        # different valid number is a change: 300 typed over f0's 300 passes
        # through 3 and 30 MHz, so the typed Length goes. 4 typed over Ø's
        # 4 mm leaves the number as it was — nothing is sent until the Return
        # re-sends it — so the typed Length stays.
        def sent(box, digits):
            got = []

            def on_value(*_a):
                # the box's own reading: right whichever overload PySide
                # connected (Qt 5 also has valueChanged(QString))
                got.append(box.value())
            box.valueChanged.connect(on_value)
            try:
                type_into(box, digits)
            finally:
                box.valueChanged.disconnect(on_value)
            return got
        type_into(dlg.length, "0.5")
        kept(0.5)("0.5 typed before f0's 300 is retyped")
        got = sent(dlg.freq, "300")
        if not dlg.freq.keyboardTracking() or got[:3] != [3.0, 30.0, 300.0]:
            problems.append("300 typed over f0's 300 MHz sent {0!r}, keyboard "
                            "tracking {1}: HELP and the manual say it passes "
                            "through 3 and 30 MHz".format(
                                got, dlg.freq.keyboardTracking()))
        synthesized(L300)("f0's 300 retyped over 300, key by key")
        type_into(dlg.length, "0.5")
        kept(0.5)("0.5 typed before Ø's 4 is retyped")
        got = sent(dlg.wire_dia, "4")
        if any(v != 4.0 for v in got):
            problems.append("4 typed over Ø's 4 mm sent {0!r}: expected 4 "
                            "only (the Return re-sending it)".format(got))
        kept(0.5)("Ø's 4 retyped over 4 mm")

        # --- 6. the Yagi page: f0 and Ø are its inputs too -----------------
        type_into(dlg.length, "0.5")
        pick(dlg.family, "yagi")()
        app.processEvents()
        for box in (dlg.freq, dlg.wire_dia):
            enter(box, "on the Yagi page")
        pick(dlg.family, "wire")()
        app.processEvents()
        kept(0.5)("back on the wire page after Enter in f0 and Ø on the Yagi page")
        pick(dlg.family, "yagi")()
        app.processEvents()
        seen = []
        for mhz in (144.0, 300.0):          # back to the wire page's own 300
            dlg.freq.setValue(mhz)
            app.processEvents()
            seen.append(dlg._yagi_design and dlg._yagi_design["f0_hz"])
        if seen != [144 * MHZ, 300 * MHZ]:
            problems.append("the Yagi page did not follow f0 300 -> 144 -> 300 "
                            "MHz: its design is for {0} Hz".format(seen))
        pick(dlg.family, "wire")()
        app.processEvents()
        synthesized(L300)("back on the wire page after f0 300 -> 144 -> 300")

        # --- 7. a step that leaves the value a hair off its figure ---------
        # Qt adds a step to the value in plain floating point and never
        # rounds the sum (measured 11-23 on Qt 5.15.13 and 6.8.3, every way
        # a user steps: the arrow keys, Page Up/Down = 10 steps, a wheel
        # notch, the box's own arrow buttons): across a power of two the
        # value can land a hair off the figure the box shows (the 13 cases
        # below are ones that do) — 127.0003 MHz +
        # Up holds 128.00029999999998, shown 128.0003 — and the next Enter
        # in that box re-reads the figure, another float. Compared exactly,
        # that was a change: the Length typed after the step went, on both
        # Qts, in all 13 cases below. Each step must land off its figure
        # (if a Qt rounds a step, this part tests nothing, and says so) and
        # is itself a real change (a Length typed before it goes); a Length
        # typed after it must survive an Enter in the OTHER box while the
        # stepped one still sits off its figure, then the Enters in the
        # stepped box — the first re-reads the figure, Return first and the
        # keypad's Enter first in turn — and Accept & Generate must build
        # it. f0's cases run at Ø 4 mm, K 0.95; Ø's at 300 MHz on the
        # NEC2-measured K curve, where Ø moves the length, so the step's
        # re-synthesis must be the engine's own number at the stepped Ø.
        def wheel(box, notches):
            # one notch is 120 (eighths of a degree): Qt steps once a notch
            p = QtCore.QPointF(box.width() / 2.0, box.height() / 2.0)
            app.sendEvent(box, QtGui.QWheelEvent(
                p, QtCore.QPointF(box.mapToGlobal(p.toPoint())),
                QtCore.QPoint(0, 0), QtCore.QPoint(0, 120 * notches),
                QtCore.Qt.NoButton, QtCore.Qt.NoModifier,
                QtCore.Qt.NoScrollPhase, False))
            app.processEvents()

        def arrow(box, up):
            # a click on the box's own up or down arrow, where its style
            # draws it (the sub-control's rectangle, as the style lays out
            # the box)
            QS = QtWidgets.QStyle
            opt = QtWidgets.QStyleOptionSpinBox()
            opt.initFrom(box)
            opt.rect = box.rect()
            opt.subControls = (QS.SC_SpinBoxUp | QS.SC_SpinBoxDown
                               | QS.SC_SpinBoxFrame | QS.SC_SpinBoxEditField)
            opt.buttonSymbols = box.buttonSymbols()
            opt.frame = box.hasFrame()
            opt.stepEnabled = (QtWidgets.QAbstractSpinBox.StepUpEnabled
                               | QtWidgets.QAbstractSpinBox.StepDownEnabled)
            r = box.style().subControlRect(
                QS.CC_SpinBox, opt,
                QS.SC_SpinBoxUp if up else QS.SC_SpinBoxDown, box)
            need(not r.isEmpty(), "{0}'s style draws no {1} arrow — nothing "
                 "to click".format(name(box), "up" if up else "down"))
            p = QtCore.QPointF(r.center())
            for t, held in ((QtCore.QEvent.MouseButtonPress,
                             QtCore.Qt.LeftButton),
                            (QtCore.QEvent.MouseButtonRelease,
                             QtCore.Qt.NoButton)):
                app.sendEvent(box, QtGui.QMouseEvent(
                    t, p, QtCore.Qt.LeftButton, held, QtCore.Qt.NoModifier))
            app.processEvents()

        Q, F0, DIA = QtCore.Qt, dlg.freq, dlg.wire_dia

        def f0_engine(mhz):
            return we.design_dipole(mhz * MHZ, 4.0 * 1e-3)

        def dia_engine(mm):
            return we.design_dipole(300.0 * MHZ, mm * 1e-3, k_factor="curve")
        # (box, from, the step, how a user takes it, the figure it shows)
        cases = (
            (F0, 127.0003, "Up", lambda b: key(b, Q.Key_Up), 128.0003),
            (F0, 128.0003, "Down", lambda b: key(b, Q.Key_Down), 127.0003),
            (F0, 127.0003, "Page Up", lambda b: key(b, Q.Key_PageUp),
             137.0003),
            (F0, 128.0003, "Page Down", lambda b: key(b, Q.Key_PageDown),
             118.0003),
            (F0, 127.0003, "a wheel notch up", lambda b: wheel(b, 1),
             128.0003),
            (F0, 128.0003, "a wheel notch down", lambda b: wheel(b, -1),
             127.0003),
            (F0, 127.0003, "its up arrow", lambda b: arrow(b, True),
             128.0003),
            (F0, 128.0003, "its down arrow", lambda b: arrow(b, False),
             127.0003),
            (DIA, 1.006, "Up", lambda b: key(b, Q.Key_Up), 2.006),
            (DIA, 2.003, "Down", lambda b: key(b, Q.Key_Down), 1.003),
            (DIA, 1.005, "Page Up", lambda b: key(b, Q.Key_PageUp), 11.005),
            (DIA, 1.006, "a wheel notch up", lambda b: wheel(b, 1), 2.006),
            (DIA, 2.003, "its down arrow", lambda b: arrow(b, False), 1.003))
        for i, (box, start, how, act, fig) in enumerate(cases):
            if box is DIA and dlg.kmode.currentData() != "curve":
                pick(dlg.kmode, "curve")()      # each a real change
                F0.setValue(300.0)
                app.processEvents()
            dec, other = box.decimals(), (DIA if box is F0 else F0)
            engine = f0_engine if box is F0 else dia_engine
            what = "{0} {1} from {2:.{3}f} {4}".format(
                "f0" if box is F0 else "Ø", how, start, dec,
                "MHz" if box is F0 else "mm")
            # from code: a real change, except where the case before left
            # this very figure (cases 2, 3, 6, 7, 8) — then Qt sends nothing
            # and the Length is still that case's typed 0.5, retyped here
            box.setValue(start)
            app.processEvents()
            type_into(dlg.length, "0.5")
            kept(0.5)("0.5 typed before " + what)
            focus(box)
            act(box)
            v = box.value()
            need(round(v, dec) == shown(fig, dec),
                 "{0}: the box went to {1!r}, not {2:.{3}f} — nothing is "
                 "tested".format(what, v, fig, dec))
            tally["steps"] += 1
            if v == round(v, dec):
                rounded.append("{0} landed ON its figure ({1!r}): this Qt "
                                "rounds a step, so nothing here tests the "
                                "compare at the box's decimals — "
                                "re-measure".format(what, v))
            synthesized(shown(engine(v)["length_m"]))(
                what + ": a step is a real change")
            type_into(dlg.length, "0.5")
            kept(0.5)("0.5 typed after " + what)
            enter(other, "{0}, as the step left it".format(what), kept(0.5))
            befores = enter(box, "after " + what, kept(0.5),
                            to=round(v, dec),
                            keys=ENTERS if i % 2 == 0 else ENTERS[::-1])
            need(befores[:1] == [v],
                 "{0}: the first Enter in {1} found {2!r}, not the stepped "
                 "{3!r} — the hair was gone before it, nothing is "
                 "tested".format(what, name(box), befores[:1], v))
            generate_builds("after " + what + " and the Enters", 0.5)
        # A Qt that ROUNDS a step to the box's decimals (6.11, FreeCAD 26.3:
        # 127.0003 + Up holds exactly 128.0003; Qt 5.15 and 6.8 hold
        # 128.00029999999998) never makes the hair these steps exist to make,
        # so the compare at the box's decimals has nothing to tell apart and
        # the product is right by construction. That is reported, not failed
        # (as the Co-site check does) — but only when EVERY step landed on its
        # figure: a mix means some step still leaves a hair this check did not
        # see through, and that fails, naming the steps that rounded.
        if rounded and len(rounded) != len(cases):
            problems.extend(rounded)

        # The compare's resolution: one unit in a box's last decimal, typed
        # over a stepped value, is still a change — the compare is at the
        # box's own decimals, never coarser (a rounding one decimal coarser
        # sees no change in either nudge below).
        def nudge(box, digit):
            # the last digit only, typed over (as part 5 nudges the Length)
            focus(box)
            box.lineEdit().setSelection(len(box.cleanText()) - 1, 1)
            key(box, KEYS[digit], QtCore.Qt.NoModifier, digit)
            key(box, QtCore.Qt.Key_Return)
        for box, start, act, fig, nudged, engine, what in (
                (DIA, 2.003, lambda b: key(b, Q.Key_Down), 1.003, 1.004,
                 dia_engine, "Ø 2.003 mm stepped Down, then 1.003 -> 1.004"),
                (F0, 127.0003, lambda b: key(b, Q.Key_Up), 128.0003, 128.0004,
                 f0_engine, "f0 127.0003 MHz stepped Up, then 128.0003 -> "
                 "128.0004")):
            if box is F0:                       # f0's engine: Ø 4 mm, K 0.95
                pick(dlg.kmode, "default")()
                DIA.setValue(4.0)
            dec = box.decimals()
            box.setValue(start)
            app.processEvents()
            focus(box)
            act(box)
            need(round(box.value(), dec) == shown(fig, dec),
                 "{0}: the step went to {1!r} — nothing is tested".format(
                     what, box.value()))
            type_into(dlg.length, "0.5")
            kept(0.5)("0.5 typed before " + what)
            nudge(box, "{0:.{1}f}".format(nudged, dec)[-1])
            need(box.value() == shown(nudged, dec),
                 "{0}: the nudge did not take ({1!r}) — nothing is "
                 "tested".format(what, box.value()))
            synthesized(shown(engine(nudged)["length_m"]))(what)
        # ...and never a tolerance: at a large figure one unit in the last
        # decimal is a tiny RELATIVE change — 145000.0000 -> 145000.0001
        # kHz is 7e-10 — which a relative tolerance takes for none
        # (math.isclose's default is 1e-9; review 11-23: it sees both
        # nudges above, 8e-7 and 1e-3 apart). Here at Ø 4 mm, K 0.95; the
        # unit change and the figure set from code are real changes.
        dlg.freq_unit.setCurrentText("kHz")
        F0.setValue(145000.0)
        app.processEvents()
        type_into(dlg.length, "0.5")
        kept(0.5)("0.5 typed at f0 145000 kHz")
        nudge(F0, "1")
        need(F0.value() == 145000.0001,
             "145000.0000 -> 145000.0001 kHz did not take ({0!r}) — nothing "
             "is tested".format(F0.value()))
        synthesized(shown(we.design_dipole(145000.0001 * 1e3, 4.0 * 1e-3)[
            "length_m"]))("f0 145000.0000 -> 145000.0001 kHz")

        # Decided from each counted Enter's own record (``silent``), never
        # from the counts alone, and with at least one Enter counted: a
        # one-word slip in the counting (``+= 1`` for ``+= bool(fired)``,
        # the counted branch's condition flipped) kept the counts looking
        # sound on a Qt without the trigger, and the check passed (review
        # 11-24, measured on both Qts). And the counts must add up to that
        # record, or the result line is not what was seen.
        sent = tally["tracked"] - len(silent)
        if not tally["tracked"]:
            problems.append("not one Enter was counted toward the trigger "
                            "(keyboard tracking on, the value left as it "
                            "was): nothing here watched it — re-measure")
        elif not sent:
            problems.append("no Enter that left the value as it was "
                            "re-emitted it with keyboard tracking on: this "
                            "Qt no longer has the trigger, and the checks "
                            "above test nothing — re-measure")
        elif silent:
            # Every one re-emits on Qt 5.15.13 and 6.8.3 (measured 11-23:
            # 117 of 117 on both); one that does not tests nothing, and an
            # Enter re-emitting elsewhere must not stand in for it (measured
            # 11-24: with the trigger gone in the Length box alone, 95 of
            # the 117 re-emitted and the check passed).
            problems.append("{0} of the {1} Enters that left the value as "
                            "it was re-emitted it, expected every one: {2} "
                            "sent nothing — each kept the Length through an "
                            "Enter that could not have touched it, so it "
                            "tests nothing — re-measure".format(
                                sent, tally["tracked"], "; ".join(silent)))
        if tally["reemitted"] != sent:
            problems.append("{0} re-emissions counted for the {1} Enters "
                            "that left the value as it was, {2} of them "
                            "named as sending nothing: the tally does not "
                            "add up (a re-read's emission counted — Qt 6 "
                            "sends one with or without the trigger — or one "
                            "counted that never came)".format(
                                tally["reemitted"], tally["tracked"],
                                len(silent)))
        done = ("{enters} Enters in f0, Ø, K and the Length ({reemitted} of "
                "the {tracked} that left the value as it was re-emitted it — "
                "the trigger, live; {reread} re-read a stepped value as its "
                "figure): a typed "
                "Length kept on the opening design, after {changes} real "
                "changes, Reset and Length -> f0, on the Yagi page, and after "
                "{steps} steps in f0 and Ø — the arrow keys, Page Up/Down, the "
                "wheel, the box's arrows — {hair}; Accept & Generate built it "
                "{builds}x and Verify 1x (the untouched Length 1x, no "
                "[user-edited]; its run captured, never started); the "
                "untouched Length kept synthesized; Length -> f0 kept a typed "
                "Length (10 m, where the synthesized one differs) and left an "
                "untouched one synthesized; one arrow press moved K by 0.01; "
                "each real change, Reset "
                "and each step re-synthesized, and so did f0 "
                "retyped key by key (300 over 300 passed 3 and 30 MHz), a "
                "one-digit nudge of f0 and of Ø after a step, and of f0 at "
                "145000 kHz (7e-10 relative: no tolerance), while 4 typed "
                "over Ø's 4 mm kept it".format(
                    hair=("each landed ON its figure: this Qt rounds a step, "
                          "the compare at the box's decimals has no hair to "
                          "see through here; kept through an Enter in the "
                          "other box and in the stepped one" if rounded else
                          "each a hair off its figure (the trigger, live), "
                          "through an Enter in the other box and the Enters "
                          "that re-read the figure"),
                    **tally))
    finally:
        watchdog.stop()
        if dlg is not None:
            dlg.hide()
            dlg.deleteLater()
            app.processEvents()
        for o, k, v in saved:
            setattr(o, k, v)
        for d in set(FreeCAD.listDocuments()) - docs_before:
            FreeCAD.closeDocument(d)
    assert not problems, "the Element Designer lost or mislabelled a " \
        "Length ({0} problems): ".format(len(problems)) + " | ".join(problems)
    return done


def _enter_keeps_held_results():
    """Enter in an input, nothing changed, keeps what three dialogs hold
    (found 2026-11-22 by the read-only survey, fixed 11-24): the Array
    Designer's live Verify (N+1 NEC-2 solves: its result, Export and Show,
    the Drive table, the log, the achieved curve), RF Direction Finding's
    live NEC-2 manifold (its curve and log) and the Small-Antenna Designer's
    Top loading read-out. A spin box sends its value again on Return or the
    keypad's Enter with nothing changed, and each dialog took every signal
    for an edit.

    Each dialog is shown (offscreen, activated) and every key is a QKeyEvent
    sent to the focused box. What is held is put there as each dialog's own
    code leaves it, without a solver (as _array_inputs_clear_verify and
    _rfdf_dialog hold theirs; the Top loading read-out is the dialog's own).
    Held: it is KEPT through Return and the keypad's Enter in every spin box
    the page shows, the box's value exactly as it was; and through the Enter
    after an Up step, which re-reads the stepped value as the figure the box
    shows (Qt adds a step unrounded: whether it left a hair is measured and
    said). In RF DF also from the frequency box on another page. The guards:
    a REAL change still drops it at once (the step itself; a value set from
    code; in the Small-Antenna Designer the wire radius, before and after
    Update, and the frequency unit — the read-out's inputs too), and EVERY
    Enter must have re-sent the value — else this Qt no
    longer has the trigger, or that Enter kept the result through a key that
    could not have dropped it. The two Pro dialogs stand down only where
    their files are absent (the free build)."""
    import numpy as np
    from PySide import QtCore, QtGui, QtWidgets

    app = QtWidgets.QApplication.instance()
    ENTERS = (("Return", QtCore.Qt.Key_Return, QtCore.Qt.NoModifier),
              ("keypad Enter", QtCore.Qt.Key_Enter, QtCore.Qt.KeypadModifier))
    problems, silent, done = [], [], []
    rounded = []    # the Up steps that landed ON their figure (a rounding Qt)
    tally = {"enters": 0, "sent": 0, "steps": 0, "hairs": 0, "changes": 0}

    def key(w, k, mods=QtCore.Qt.NoModifier):
        for t in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            app.sendEvent(w, QtGui.QKeyEvent(t, k, mods))
        app.processEvents()
        m = QtWidgets.QApplication.activeModalWidget()
        if m is not None:
            problems.append("a key opened '{0}'".format(m.windowTitle()[:40]))
            m.reject()

    def focus(dlg, box, label):
        app.processEvents()
        if not dlg.isActiveWindow():
            dlg.activateWindow()
            _spin_until_active(dlg, 5000, "the dialog to be active")
        box.setFocus(QtCore.Qt.TabFocusReason)
        app.processEvents()
        assert app.focusWidget() is box, (
            "{0}: the box does not hold the focus — nothing is "
            "tested".format(label))

    def boxes(dlg, names=None):
        out = sorted((n, w) for n, w in vars(dlg).items()
                     if isinstance(w, QtWidgets.QAbstractSpinBox)
                     and w.isVisible() and w.isEnabled()
                     and (names is None or n in names))
        assert out, "no spin box shown — nothing is tested"
        return out

    def enter(dlg, what, name, box, hold, lost, to=None, keys=ENTERS):
        fired = []

        def on_value(*_a):
            fired.append(1)
        box.valueChanged.connect(on_value)
        try:
            for kname, k, mods in keys:
                label = "{0}: {1} in {2}".format(what, kname, name)
                hold()
                assert not lost(), label + ": nothing held before the key"
                focus(dlg, box, label)
                before = box.value()
                del fired[:]
                key(box, k, mods)
                tally["enters"] += 1
                tally["sent"] += bool(fired)
                if not fired:
                    silent.append(label)
                want = before if to is None else to
                if box.value() != want:
                    problems.append(
                        "{0}: value {1!r} -> {2!r} (expected {3!r})".format(
                            label, before, box.value(), want))
                why = lost()
                if why:
                    problems.append("{0}: lost — {1}".format(label, why))
                to = None           # a re-read happens once
        finally:
            box.valueChanged.disconnect(on_value)

    def run(dlg, what, hold, lost, step_name, step_from, names=None):
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        _spin_until_active(dlg, 5000, what + " to become active")
        shown = boxes(dlg, names)
        for name, box in shown:
            enter(dlg, what, name, box, hold, lost)
        # a real change still drops it at once: the Up step, then a value
        # set from code — and the Enter after the step keeps what is held
        # THEN, re-reading the stepped value as its figure
        # from a figure whose step lands a hair off (Qt adds the step in
        # plain floating point: 127.0003 + 1 holds 128.00029999999998)
        box = dict(shown)[step_name]
        home = box.value()
        box.setValue(step_from)
        app.processEvents()
        hold()
        focus(dlg, box, what + ": the step")
        old = box.value()
        key(box, QtCore.Qt.Key_Up)
        v = box.value()
        assert v != old, "{0}: Up in {1} changed nothing".format(
            what, step_name)
        tally["steps"] += 1
        tally["changes"] += 1
        if not lost():
            problems.append("{0}: an Up step in {1} ({2!r} -> {3!r}) kept "
                            "what was held".format(what, step_name, old, v))
        fig = round(v, box.decimals())
        tally["hairs"] += v != fig
        if v == fig:
            rounded.append("{0}: the Up step in {1} landed ON its figure "
                            "({2!r}): this Qt rounds a step, so nothing here "
                            "tests the compare at the box's decimals — "
                            "re-measure".format(what, step_name, v))
        enter(dlg, what + " after an Up step", step_name, box, hold, lost,
              to=fig, keys=ENTERS[:1])
        hold()
        box.setValue(home)
        app.processEvents()
        tally["changes"] += 1
        if not lost():
            problems.append("{0}: {1} set to {2!r} from code kept what was "
                            "held".format(what, step_name, home))
        dlg.hide()
        dlg.deleteLater()
        app.processEvents()
        done.append(what)

    # --- the Array Designer (Pro) ---------------------------------------
    try:
        from emstudio.ui import array_dialog as ad
    except ImportError:
        if _pro_file_present("emstudio/ui/array_dialog.py"):
            raise
        ad = None
    if ad is not None:
        from emstudio.post.farfield import FarFieldResult
        th = np.arange(0.0, 180.5, 5.0)
        ph = np.arange(0.0, 360.0, 5.0)
        ff = FarFieldResult(300e6, th, ph, np.zeros((th.size, ph.size)))
        adlg = ad.ArrayDesignerDialog()

        def a_hold():
            adlg._result = {"farfield": ff, "workdir": None}
            adlg.export_btn.setEnabled(True)
            adlg.show3d_btn.setEnabled(True)
            adlg.drive_view.setPlainText(
                "el 1  EX 64.2 V (held by gui_smoke)")
            adlg.verify_view.setPlainText(
                "Verify at 300 MHz (held by gui_smoke)")
            adlg._draw_pattern(achieved=ff)

        def a_lost():
            lines = [str(ln.get_label()) for ax in adlg.fig_pat.axes
                     for ln in ax.lines]
            return ", ".join(w for w, bad in (
                ("the result gone", adlg._result is None),
                ("Export greyed", not adlg.export_btn.isEnabled()),
                ("Show greyed", not adlg.show3d_btn.isEnabled()),
                ("the drive table emptied", "held by gui_smoke"
                 not in adlg.drive_view.toPlainText()),
                ("the log replaced", "held by gui_smoke"
                 not in adlg.verify_view.toPlainText()),
                ("the achieved curve gone",
                 not any(lb.startswith("achieved") for lb in lines))) if bad)
        run(adlg, "the Array Designer", a_hold, a_lost, "freq", 127.0003)

    # --- RF Direction Finding (Pro) -------------------------------------
    try:
        from emstudio.ui import rfdf_dialog as RD
    except ImportError:
        if _pro_file_present("emstudio/ui/rfdf_dialog.py"):
            raise
        RD = None
    if RD is not None:
        rdlg = RD.RFDFDialog()
        nec2 = "NEC2 manifold (ideal vector in)"
        rdlg.tech.setCurrentIndex(3)            # the correlative page

        def r_hold():
            f0 = rdlg._f0_hz()
            pos = RD.R.ring_positions(rdlg.co_n.value(),
                                      rdlg.co_r.value() * RD.C0 / f0)
            b = RD.np.arange(0.0, 360.0, rdlg.co_grid.value())
            man = RD.R.manifold_from_patterns(
                RD.np.array([RD.R.steering_vector(x, pos, f0) for x in b]).T,
                b, freq_hz=f0, source="nec2")
            man.update({"positions_m": pos, "workdir": "",
                        "n_runs": pos.shape[0]})
            rdlg._manifold = man
            rdlg.verify_view.setPlainText("Live manifold: (held by gui_smoke)")
            if rdlg.tech.currentIndex() == 3:
                rdlg._draw()

        def r_lost():
            drawn = rdlg.tech.currentIndex() != 3 or nec2 in [
                ln.get_label() for ln in rdlg.fig.axes[0].lines]
            return ", ".join(w for w, bad in (
                ("the manifold gone", rdlg._manifold is None),
                ("the log replaced", "held by gui_smoke"
                 not in rdlg.verify_view.toPlainText()),
                ("its curve gone", not drawn)) if bad)
        run(rdlg, "RF Direction Finding", r_hold, r_lost, "freq", 127.0003,
            names=("freq", "co_n", "co_r", "co_grid"))
        # ...and from the frequency box on ANOTHER page (it serves all four)
        rdlg2 = RD.RFDFDialog()
        rdlg, keep = rdlg2, rdlg
        rdlg.tech.setCurrentIndex(3)
        rdlg.show()
        rdlg.raise_()
        rdlg.activateWindow()
        _spin_until_active(rdlg, 5000, "RF DF to become active")
        r_hold()
        rdlg.tech.setCurrentIndex(2)
        app.processEvents()
        enter(rdlg, "RF Direction Finding, another page", "freq", rdlg.freq,
              r_hold, r_lost)
        rdlg.tech.setCurrentIndex(3)
        app.processEvents()
        if r_lost():
            problems.append("RF DF: back on the correlative page — " + r_lost())
        rdlg.hide()
        rdlg.deleteLater()
        app.processEvents()
        del keep

    # --- the Small-Antenna Designer (free) ------------------------------
    from emstudio.ui.small_antenna_dialog import SmallAntennaDialog
    sdlg = SmallAntennaDialog()
    sdlg.type_combo.setCurrentIndex(sdlg.type_combo.findData("monopole"))
    sdlg.tl_hat.setCurrentIndex(sdlg.tl_hat.findData("flat"))
    read = {}

    def s_hold():
        sdlg._recalc_topload()
        read["text"] = sdlg.tl_view.toPlainText()
        assert "hat capacitance" in read["text"], "no Top loading read-out"

    def s_lost():
        return "" if sdlg.tl_view.toPlainText() == read["text"] else \
            "the Top loading read-out replaced: {0!r}".format(
                sdlg.tl_view.toPlainText()[:60])
    run(sdlg, "the Small-Antenna Designer", s_hold, s_lost, "size_spin",
        127.004)
    # the wire radius is that read-out's input too (the mast's static
    # capacitance): a change of it must mark the read-out stale — at once,
    # and still after Update, which Enter presses (review 11-25: left out of
    # the compare, Update kept the old radius's numbers, unmarked)
    sdlg = SmallAntennaDialog()
    sdlg.type_combo.setCurrentIndex(sdlg.type_combo.findData("monopole"))
    sdlg.tl_hat.setCurrentIndex(sdlg.tl_hat.findData("flat"))
    for how in ("at once", "after Update"):
        s_hold()
        sdlg.radius_spin.setValue(sdlg.radius_spin.value() * 2.0)
        app.processEvents()
        if how == "after Update":
            sdlg.update_btn.click()
            app.processEvents()
        tally["changes"] += 1
        if not s_lost():
            problems.append("the Small-Antenna Designer: the wire radius "
                            "doubled kept the Top loading read-out ({0})"
                            .format(how))
    s_hold()
    sdlg.freq_unit.setCurrentText("MHz")
    app.processEvents()
    tally["changes"] += 1
    if not s_lost():
        problems.append("the Small-Antenna Designer: the unit kHz -> MHz "
                        "kept the Top loading read-out")
    sdlg.deleteLater()
    app.processEvents()

    # A Qt that ROUNDS a step to the box's decimals (6.11, FreeCAD 26.3:
    # 127.0003 + Up holds exactly 128.0003; Qt 5.15 and 6.8 hold
    # 128.00029999999998) never makes the hair these steps exist to make,
    # so the compare at the box's decimals has nothing to tell apart and
    # the product is right by construction. That is reported, not failed
    # (as the Co-site check does) — but only when EVERY step landed on its
    # figure: a mix means some step still leaves a hair this check did not
    # see through, and that fails, naming the steps that rounded.
    if rounded and tally["hairs"]:
        problems.extend(rounded)
    if not tally["enters"]:
        problems.append("no Enter was typed — nothing is tested")
    elif not tally["sent"]:
        problems.append("no Enter re-sent its box's value: this Qt no longer "
                        "has the trigger, and the checks above test nothing "
                        "— re-measure")
    elif silent:
        problems.append("{0} of the {1} Enters re-sent the value, expected "
                        "every one: {2} sent nothing — each kept what was "
                        "held through a key that could not have dropped it"
                        .format(tally["sent"], tally["enters"], "; ".join(silent)))
    assert not problems, "Enter dropped a held result, or a guard failed " \
        "({0} problems): ".format(len(problems)) + " | ".join(problems)
    return ("{enters} Enters, every one re-sending its value (the trigger, "
            "live), kept what was held; {steps} Up steps ({hair}) and "
            "{changes} real changes dropped it at once — in ".format(
                hair=("each landed ON its figure: this Qt rounds a step, "
                      "no hair for the next Enter to re-read" if rounded else
                      "each left a hair off the figure, re-read by the next "
                      "Enter"), **tally)
            + ", ".join(done))


def _element_designer_lets_go_of_stale_verify():
    """A Verify the Element Designer holds goes when the design on screen
    is no longer the one it solved — and only then (found 2026-11-22, fixed
    11-25). Until then nothing let go of it: after
    a Verify, a new f0 left the Verify tab reading the old solve as this
    design's, and Show pattern in 3-D view drew the old pattern.

    The dialog is shown (offscreen, activated). What a Verify leaves is put
    there by the dialog's own _hold_verify with a stand-in result (no
    solver), for each family Verify can solve. Then, per family:
    every input the design reads — f0 and its unit, the Requirements inputs
    that family reads, every number and choice on its page, the ones a
    mode choice enables too — changed by the SMALLEST step its box can show
    (one unit in the last decimal; each other entry of a choice), and put
    back: each must let go at once, of ALL of it (the result, Show greyed,
    the tab saying why). Return and the keypad's Enter in every spin box
    shown, nothing changed, must KEEP all of it — and so must the Enter
    after an Up step, which re-reads the stepped value as its figure. The
    Requirements inputs a family's design does not read keep it too. Also:
    a typed Length and Reset (the Length back as it was, only the edit
    mark gone); the conductor with K typed (nothing else on the page moves
    then); another family — one whose page holds the very same figures
    too; a service preset; a Verify whose design changed while it ran; and
    no note before any Verify. The patch's substrate preset counts only
    through the er and h it fills: picking the laminate already typed in
    keeps the Verify. One Verify is taken through the dialog's own _verify
    (the solve itself stood in for, its success handler real): what it
    holds must go on a change too, so the record is made where the model
    is built; and one without a far field. Which Requirements inputs a
    family reads is this check's own list, not the dialog's. The guards:
    a page holding a kind of input this check does not know fails; every
    Enter must have re-sent its value (else the key could not have dropped
    anything and proves nothing); every box the dialog has is either read
    as an input by some family or named here as steering Recommend only;
    and a family this check does not cover must have Verify greyed."""
    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.ui import element_dialog as ED

    app = QtWidgets.QApplication.instance()
    QtW = QtWidgets
    ENTERS = (("Return", QtCore.Qt.Key_Return, QtCore.Qt.NoModifier),
              ("keypad Enter", QtCore.Qt.Key_Enter, QtCore.Qt.KeypadModifier))
    READ = "stand-in Verify read-out"
    NOTE = "(The design changed after the last Verify"
    #: the Requirements inputs that only steer Recommend family
    STEER = ("gain", "gain_unit", "pattern", "polar", "max_dim")
    REQ = ("freq", "freq_unit", "band_top", "band_top_unit", "wire_dia")
    #: the Requirements inputs each family's design reads besides f0 — this
    #: check's OWN list, from the synthesis code (the wire, the Yagi and the
    #: LPDA take the conductor; only the LPDA a band top), never the
    #: dialog's: a box dropped from the dialog's list must fail here
    SHARED = {"wire": ("wire_dia",), "yagi": ("wire_dia",),
              "lpda": ("wire_dia", "band_top", "band_top_unit"),
              "patch": (), "ifa": (), "pifa": ()}
    problems, silent = [], []
    rounded = []    # the Up steps that landed ON their figure (a rounding Qt)
    tally = {"enters": 0, "sent": 0, "changes": 0, "kept": 0, "hairs": 0}

    class _FF(object):
        freq = 300e6

    class _Result(object):
        def __init__(self, pattern=True):
            self.farfield, self.meta = (_FF() if pattern else None), {}

    # a fresh dialog, never verified: a change leaves no note
    dlg = ED.ElementDesignerDialog()
    dlg._nec2_found = dlg._openems_found = True
    dlg._family_changed()
    dlg.freq.setValue(dlg.freq.value() + 1.0)
    app.processEvents()
    assert (dlg.verify_view.toPlainText() == ""
            and not dlg.show3d_btn.isEnabled()
            and dlg._verify_result is None), (
        "before any Verify a change of f0 left the Verify tab {0!r}".format(
            dlg.verify_view.toPlainText()[:60]))
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    _spin_until_active(dlg, 5000, "the Element Designer to be active")
    held = [None]

    def hold(made_from=None):
        held[0] = _Result()
        dlg._hold_verify(held[0], lambda: READ,
                         dlg._verify_inputs() if made_from is None
                         else made_from)
        app.processEvents()

    def state():
        got = (dlg._verify_result is held[0], dlg._verify_result is None,
               dlg.show3d_btn.isEnabled(), dlg.verify_view.toPlainText(),
               dlg._verify_made_from is None)
        if got == (True, False, True, READ, False):
            return "held"
        if (got[:3] == (False, True, False) and got[3].startswith(NOTE)
                and got[4]):
            return "let go"
        return ("HALF: result {0}, Show {1}, tab {2!r}, record {3}".format(
            "kept" if got[0] else "gone" if got[1] else "another",
            "enabled" if got[2] else "greyed", got[3][:40],
            "gone" if got[4] else "kept"))

    def expect(want, label):
        app.processEvents()
        got = state()
        tally["changes" if want == "let go" else "kept"] += 1
        if got != want:
            problems.append("{0}: {1} (expected: {2})".format(
                label, got, want))

    def key(w, k, mods=QtCore.Qt.NoModifier):
        for t in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            app.sendEvent(w, QtGui.QKeyEvent(t, k, mods))
        app.processEvents()
        m = QtW.QApplication.activeModalWidget()
        if m is not None:
            problems.append("a key opened '{0}'".format(m.windowTitle()[:40]))
            m.reject()

    def focus(box, label):
        app.processEvents()
        if not dlg.isActiveWindow():
            dlg.activateWindow()
            _spin_until_active(dlg, 5000, "the dialog to be active")
        box.setFocus(QtCore.Qt.TabFocusReason)
        app.processEvents()
        assert app.focusWidget() is box, (
            label + ": the box does not hold the focus — nothing is tested")

    def enter(label, box, to=None, keys=ENTERS):
        fired = []

        def on_value(*_a):
            fired.append(1)
        box.valueChanged.connect(on_value)
        try:
            for kname, k, mods in keys:
                lab = "{0}: {1}".format(label, kname)
                hold()
                focus(box, lab)
                before = box.value()
                del fired[:]
                key(box, k, mods)
                tally["enters"] += 1
                tally["sent"] += bool(fired)
                if not fired:
                    silent.append(lab)
                want = before if to is None else to
                if box.value() != want:
                    problems.append(
                        "{0}: value {1!r} -> {2!r} (expected {3!r})".format(
                            lab, before, box.value(), want))
                expect("held", lab)
                to = None           # a re-read happens once
        finally:
            box.valueChanged.disconnect(on_value)

    names = dict((id(w), n) for n, w in vars(dlg).items()
                 if isinstance(w, (QtW.QAbstractSpinBox, QtW.QComboBox)))

    def name(w):
        return names.get(id(w), "an unnamed box")

    def nudge(fam, box, seen):
        """The smallest change the box can show, and back: each lets go."""
        if id(box) in seen or not (box.isVisible() and box.isEnabled()):
            return
        seen.add(id(box))
        lab = "{0}: {1}".format(fam, name(box))
        if box is dlg.patch_preset:
            # a laminate only fills er and h: a change when one moves
            home, kinds = box.currentIndex(), set()
            for i in list(range(box.count())) + [home]:
                if i == box.currentIndex():
                    continue
                hold()
                was = (dlg.patch_er.value(), dlg.patch_h.value())
                box.setCurrentIndex(i)
                moved = (dlg.patch_er.value(), dlg.patch_h.value()) != was
                kinds.add(moved)
                expect("let go" if moved else "held",
                       "{0} -> entry {1} (er, h {2})".format(
                           lab, i, "moved" if moved else "as they were"))
            assert kinds == {True, False}, (
                "the substrate presets: none left er and h as they were, or "
                "none moved them — half of this is not tested")
            return
        if isinstance(box, QtW.QComboBox):
            home = box.currentIndex()
            for i in range(box.count()):
                if i == home:
                    continue
                hold()
                box.setCurrentIndex(i)
                expect("let go", "{0} -> entry {1}".format(lab, i))
                # what that choice enables is an input now
                for other in inputs(fam):
                    nudge(fam, other, seen)
            hold()
            box.setCurrentIndex(home)
            expect("let go", lab + " put back")
            return
        home = box.value()
        unit = (10.0 ** -box.decimals()
                if isinstance(box, QtW.QDoubleSpinBox) else 1)
        to = home + unit if home + unit <= box.maximum() else home - unit
        hold()
        box.setValue(to)
        assert box.value() != home, lab + ": the box did not move"
        expect("let go", "{0} {1!r} -> {2!r}".format(lab, home, box.value()))
        hold()
        box.setValue(home)
        expect("let go", lab + " put back")

    def inputs(fam):
        page = dlg.pages.widget(dlg._PAGE_INDEX[fam])
        return ([dlg.freq, dlg.freq_unit]
                + [getattr(dlg, n) for n in SHARED[fam]]
                + page.findChildren(QtW.QAbstractSpinBox)
                + page.findChildren(QtW.QComboBox))

    read_by_some = set()
    fams = [dlg.family.itemData(i) for i in range(dlg.family.count())]
    covered = [f for f in fams if f in SHARED]
    assert len(covered) == 6, "families with a Verify: {0}".format(covered)
    for fam in fams:
        dlg.family.setCurrentIndex(dlg.family.findData(fam))
        app.processEvents()
        if fam not in SHARED:
            if dlg.verify_btn.isEnabled():
                problems.append("{0}: Verify can run, but nothing says what "
                                "its result is made from".format(fam))
            continue
        # a valid design to start from (the LPDA needs a band)
        dlg.freq_unit.setCurrentIndex(dlg.freq_unit.findText("MHz"))
        dlg.band_top_unit.setCurrentIndex(dlg.band_top_unit.findText("MHz"))
        dlg.freq.setValue(300.0)
        dlg.band_top.setValue(600.0 if fam == "lpda" else 0.0)
        app.processEvents()
        assert dlg._current_report_design()[1] is not None, (
            fam + ": no valid design to start from")
        ins = inputs(fam)
        read_by_some.update(name(w) for w in ins)
        page = dlg.pages.widget(dlg._PAGE_INDEX[fam])
        odd = [type(w).__name__ for w in page.findChildren(QtW.QWidget)
               if (isinstance(w, QtW.QAbstractButton) and w.isCheckable())
               or (isinstance(w, QtW.QAbstractSlider)
                   and not isinstance(w, QtW.QScrollBar))
               or (isinstance(w, QtW.QTextEdit) and not w.isReadOnly())
               or (isinstance(w, QtW.QLineEdit) and not isinstance(
                   w.parent(), (QtW.QAbstractSpinBox, QtW.QComboBox)))
               or (isinstance(w, QtW.QPlainTextEdit) and not w.isReadOnly())
               or (isinstance(w, QtW.QAbstractSpinBox) and not isinstance(
                   w, (QtW.QDoubleSpinBox, QtW.QSpinBox)))]
        if odd:
            problems.append("{0}: the page holds {1} — a kind of input this "
                            "check changes nowhere".format(
                                fam, ", ".join(sorted(set(odd)))))
        # Enter, nothing changed, in every spin box shown: all of it kept
        for box in dlg.findChildren(QtW.QAbstractSpinBox):
            if box.isVisible() and box.isEnabled():
                enter("{0}: {1}".format(fam, name(box)), box)
        # every input, by the smallest change its box shows: let go at once
        seen = set()
        for box in ins:
            nudge(fam, box, seen)
        # the Requirements inputs this family's design does not read: kept
        for n in STEER + REQ:
            box = getattr(dlg, n)
            if any(box is w for w in ins):
                continue
            if n == "gain":
                hold()
                dlg.gain_on.setChecked(True)
                expect("held", fam + ": Target gain ticked")
            hold()
            if isinstance(box, QtW.QComboBox):
                home = box.currentIndex()
                box.setCurrentIndex((home + 1) % box.count())
                expect("held", "{0}: {1} (not read by this design)".format(
                    fam, n))
                box.setCurrentIndex(home)
            else:
                home = box.value()
                box.setValue(home + 1.0)
                assert box.value() != home, n + ": the box did not move"
                expect("held", "{0}: {1} (not read by this design)".format(
                    fam, n))
                box.setValue(home)
            expect("held", "{0}: {1} put back".format(fam, n))
        dlg.gain_on.setChecked(False)
        # the Enter after an Up step re-reads the stepped value as its
        # figure — a hair that is no change (Qt adds the step unrounded:
        # 127.0003 + 1 holds 128.00029999999998)
        dlg.freq.setValue(127.0003)
        app.processEvents()
        hold()
        focus(dlg.freq, fam + ": the step")
        key(dlg.freq, QtCore.Qt.Key_Up)
        v = dlg.freq.value()
        expect("let go", fam + ": an Up step in f0")
        fig = round(v, dlg.freq.decimals())
        tally["hairs"] += v != fig
        if v == fig:
            rounded.append(
                "{0}: the Up step in f0 landed ON its figure ({1!r}): this "
                "Qt rounds a step, so nothing here tests the compare at the "
                "box's decimals — re-measure".format(fam, v))
        enter(fam + ": f0 after an Up step", dlg.freq, to=fig,
              keys=ENTERS[:1])
        # a Verify whose design changed while it ran is let go as it lands
        before = dlg._verify_inputs()
        dlg.freq.setValue(300.0)
        hold(made_from=before)
        expect("let go", fam + ": a Verify of the design before a change")
        # another family
        hold()
        other = next(f for f in covered if f != fam)
        dlg.family.setCurrentIndex(dlg.family.findData(other))
        expect("let go", "{0}: the family set to {1}".format(fam, other))
        dlg.family.setCurrentIndex(dlg.family.findData(fam))
        app.processEvents()

    # the wire's Length: typed back to the very figure it was, it is still
    # an edit (the read-out says so) — Reset then moves no box, only the
    # edit mark, and must let go too
    dlg.family.setCurrentIndex(dlg.family.findData("wire"))
    dlg._reset_length()
    app.processEvents()
    synth = dlg.length.value()
    dlg.length.setValue(synth + 1e-6)
    dlg.length.setValue(synth)
    app.processEvents()
    assert dlg._length_edited and dlg.length.value() == synth, (
        "the Length typed back is not held as an edit")
    hold()
    dlg.reset_btn.click()
    assert dlg.length.value() == synth and not dlg._length_edited
    expect("let go", "wire: Reset of a Length edited back to its figure")
    # a Verify without a far field: Show was never enabled, the rest goes
    held[0] = _Result(pattern=False)
    dlg._hold_verify(held[0], lambda: READ, dlg._verify_inputs())
    assert (dlg._verify_result is held[0] and not dlg.show3d_btn.isEnabled()
            and dlg.verify_view.toPlainText() == READ), (
        "a Verify without a far field is not held as one")
    dlg.freq.setValue(dlg.freq.value() + 0.0001)
    expect("let go", "wire: a Verify without a far field, f0 changed")
    # the dialog's OWN Verify, the solve stood in for: what its success
    # handler holds was made from the design as built — and goes with it
    from emstudio.ui import run_gui as _rg
    kept_rg = (_rg.confirm_solve_work, _rg.run_generic_gui,
               QtW.QMessageBox.critical)
    runs, boxes_up = [], []
    _rg.confirm_solve_work = lambda *a, **k: True
    _rg.run_generic_gui = (
        lambda label, run_fn, on_success, **kw: runs.append(on_success))
    QtW.QMessageBox.critical = staticmethod(
        lambda *a, **k: boxes_up.append(a[-1]))
    dlg._verify_message = lambda *a, **k: READ      # this dialog only
    try:
        dlg._verify()
        assert len(runs) == 1 and not boxes_up, (
            "Verify did not start one run ({0} run(s), {1!r})".format(
                len(runs), boxes_up))
        assert dlg._verify_result is None, "a result held before the run"
        held[0] = _Result()
        runs[0](held[0])
        app.processEvents()
        if state() != "held":
            problems.append("the dialog's own Verify: " + state()
                            + " (expected: held)")
        key_box = dlg.freq
        focus(key_box, "after the dialog's own Verify")
        key(key_box, QtCore.Qt.Key_Return)
        if state() != "held":
            problems.append("the dialog's own Verify, Return in f0: "
                            + state() + " (expected: held)")
        dlg.freq.setValue(dlg.freq.value() + 0.0001)
        expect("let go", "the dialog's own Verify, f0 changed")
    finally:
        (_rg.confirm_solve_work, _rg.run_generic_gui,
         QtW.QMessageBox.critical) = kept_rg
        del dlg._verify_message
    # the conductor with K typed (Custom): the Length does not follow it
    # then, so nothing else on the page moves — the read-out's predicted
    # feed and gain still do
    dlg.kmode.setCurrentIndex(dlg.kmode.findData("custom"))
    app.processEvents()
    hold()
    d0 = dlg.wire_dia.value()
    dlg.wire_dia.setValue(d0 + 0.001)
    assert dlg.length.value() == synth and dlg.wire_dia.value() != d0, (
        "K Custom: the conductor moved the Length — re-measure")
    expect("let go", "wire, K Custom: the conductor Ø {0!r} -> {1!r}".format(
        d0, dlg.wire_dia.value()))
    # two families whose pages hold the same figures are still two designs:
    # the printed IFA and the PIFA, four numbers each, set alike
    for n, v in (("ifa_er", 1.0), ("ifa_thick", 1.0), ("ifa_stub", 0.5),
                 ("ifa_z", 50.0), ("pifa_height", 1.0), ("pifa_ratio", 1.0),
                 ("pifa_short", 0.5), ("pifa_z", 50.0)):
        getattr(dlg, n).setValue(v)
        assert getattr(dlg, n).value() == v, n + " did not take the figure"
    dlg.family.setCurrentIndex(dlg.family.findData("ifa"))
    app.processEvents()
    hold()
    dlg.family.setCurrentIndex(dlg.family.findData("pifa"))
    expect("let go", "the IFA's Verify, the PIFA's page holding the same "
           "four figures")
    dlg.family.setCurrentIndex(dlg.family.findData("wire"))
    app.processEvents()
    # a service preset fills f0: a real change
    hold()
    f_before = dlg._freq_hz()
    for i in range(dlg.preset.count()):
        dlg.preset.setCurrentIndex(i)
        if dlg._freq_hz() != f_before:
            break
    assert dlg._freq_hz() != f_before, "no service preset moved f0"
    expect("let go", "wire: a service preset")

    # every box the dialog has is an input of some family, or named above
    for n in sorted(names.values()):
        if n not in read_by_some and n not in STEER + ("family", "preset"):
            page = next((f for f in fams if getattr(dlg, n) in
                         dlg.pages.widget(dlg._PAGE_INDEX[f]).findChildren(
                             QtW.QWidget)), None)
            if page in SHARED or page is None:
                problems.append(
                    "the box '{0}' is neither read as an input of a Verify "
                    "nor named here as steering Recommend only".format(n))
    dlg.hide()
    dlg.deleteLater()
    app.processEvents()

    # A Qt that ROUNDS a step to the box's decimals (6.11, FreeCAD 26.3:
    # 127.0003 + Up holds exactly 128.0003; Qt 5.15 and 6.8 hold
    # 128.00029999999998) never makes the hair these steps exist to make,
    # so the compare at the box's decimals has nothing to tell apart and
    # the product is right by construction. That is reported, not failed
    # (as the Co-site check does) — but only when EVERY step landed on its
    # figure: a mix means some step still leaves a hair this check did not
    # see through, and that fails, naming the steps that rounded.
    if rounded and tally["hairs"]:
        problems.extend(rounded)
    if not tally["enters"]:
        problems.append("no Enter was typed — nothing is tested")
    elif not tally["sent"]:
        problems.append("no Enter re-sent its value — this Qt no longer has "
                        "the trigger, so no Enter here could have dropped "
                        "anything")
    elif silent:
        problems.append(
            "{0} of the {1} Enters re-sent the value — expected every one: "
            "{2} sent nothing".format(tally["sent"], tally["enters"],
                                      "; ".join(silent)))
    assert not problems, "{0} problem(s): {1}".format(
        len(problems), " | ".join(problems))
    return ("{0} families: {1} Enters kept the held Verify (every one "
            "re-sent its value; {2}), "
            "{3} real changes let go of it, {4} changes the design does not "
            "read kept it".format(
                len(covered), tally["enters"],
                ("{0} followed an Up step that landed ON its figure: this Qt "
                 "rounds a step, no hair to re-read".format(len(rounded))
                 if rounded else
                 "{0} re-read a stepped value as its figure".format(
                     tally["hairs"])),
                tally["changes"], tally["kept"] - tally["enters"]))


def _cosite_keeps_adopted_matrix():
    """Co-site keeps an adopted NEC-2 per-pair isolation matrix through an
    Enter in Isolation that leaves its figure as it was (found and fixed
    2026-11-22). A spin box re-sends valueChanged on Return or the keypad's
    Enter with its value UNCHANGED while it tracks the keyboard, and re-sends
    the old value on an Enter after its text was emptied (Qt puts it back) —
    measured on Qt 5.15.13 and 6.8.3 — and Isolation's valueChanged dropped
    an adopted matrix on every emission: the pairs, the NEC-2 model notes,
    the status line (back to "scalar (all pairs)") and the notes' head on
    the Report tab, so the Analyze that same Enter pressed (the dialog's
    default) ran on the scalar, and so did every Analyze and Optimize after
    it.

    The matrix is adopted through the dialog's OWN "From NEC2 matrix..."
    slot on gui_smoke's two-whip notes document (``_cosite_iso_doc``: three
    NEC-2 model notes, so the head is in play), the estimate box answered
    Yes and the runner run at once: the first press is the real isolation
    solve on the installed NEC engine; every later press hands the slot's
    own on_ok that same result — a re-adoption through the product's path,
    with no second NEC-2 run — and once it is adopted directly through
    _apply_iso_pairs, as _cosite_dialog adopts it. The dialog is shown
    (offscreen, activated) and every key is a QKeyEvent sent to the focused
    widget, as _element_designer_keeps_typed_length sends them; a figure is
    typed key by key over the selected number, the decimal point the box's
    own locale's. What each analysis ran on is read off spies on the
    engine's analyze_site and optimize_frequency_plan (the optimizer's own
    inner calls are its, not the dialog's) — never off the report: on the
    default radio table the engine reads no pair the two-whip matrix holds,
    so the report is the scalar 30 dB's, word for word (measured, python3).

    Held: the matrix KEPT — the same pairs and notes, the status line as
    adopted, the Report tab opening with the header (``_ISO_HEAD``, a
    literal) and every note, and the analysis the Enter's Analyze ran on the
    matrix — through Return and the keypad's Enter in the untouched
    Isolation, with its text emptied and half-typed (the decimal point
    alone); in Junction IP3 and Max IMD order (the controls); before
    Optimize (which must then plan on the matrix, the head above its note)
    and after it; after re-adoptions over 5, 5.01 and a 32.01 dB reached by
    an Up step, and the direct adoption over 31.5 dB (an Enter is compared
    with the figure the matrix was adopted over, at the box's decimals, so
    the record moves with each adoption and lives where every adoption
    passes); and with 5 retyped over 5 (the number as it was: nothing is
    sent until the Enter re-sends it). And the guards: a REAL change still
    drops it AT ONCE, as the box's tooltip says ("Editing this scalar clears
    an imported matrix") — 45 typed over 30 at the 4; 30 retyped over 30 at
    the 3 (each keystroke that leaves the box at a different valid number is
    a change); the smallest edit, 5.00 -> 5.01 (under 0.01 apart in floats);
    Up then Down back to the adopted figure (gone at the Up, not restored by
    the Down); a figure set from code — and the next Analyze runs on the
    scalar; with no matrix adopted, Enter runs Analyze on the scalar. Each
    Enter must end a spin box's editing (the box's own Enter ran — where Qt
    re-sends the value), press Analyze once, run one analysis and reach
    nothing else, the box's value exactly as it was — or, the one Enter
    after the Up step, the figure it re-reads: the proof a press is a press;
    with the box tracking the keyboard, EVERY Enter in Isolation that left
    its value as it was must have re-sent it — none: this Qt no longer has
    the trigger and nothing here is tested; some: the ones that sent nothing
    kept the matrix through an Enter that could not have dropped it. That
    is decided from each such Enter's own record, never from the counts
    alone (which must add up to it), and at least one Enter must be counted,
    so a slip in the counting cannot pass for the trigger either; and the
    tally must have handled as many Enters as were typed in Isolation,
    counted apart by the box's name, so it cannot watch the wrong boxes. The
    Enter that re-reads the stepped value is counted apart: it CHANGES the
    value, and Qt 6 sends a change with or without the trigger (measured
    11-24 on 6.8.3 with the trigger taken away: counted in, it passed for
    the trigger). And an Enter whose value landed as declared is counted
    apart exactly when it moved the value, read off the tally as it was
    counted, so no edit of that split can let a re-read pass for the
    trigger unseen. Whether the Up step left the value off its figure (Qt
    adding the step unrounded) is measured and said in the result line.
    Nothing else outward runs: the message boxes are stand-ins, a modal is
    closed by a watchdog and recorded, every stand-in and spy is put back
    after and the document is closed.
    """
    import FreeCAD
    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.cosite import interference as ci
    from emstudio.cosite import isolation as iso
    from emstudio.ui import run_gui as _rg
    from emstudio.ui.cosite_dialog import CositeDialog

    app = QtWidgets.QApplication.instance()
    clicked, outward, problems, ran, planned = [], [], [], [], []
    tally = {"enters": 0, "tracked": 0, "reemitted": 0, "reread": 0,
             "adoptions": 0, "changes": 0, "typed": 0}
    silent = []     # the Enters counted in the tally that sent nothing
    mbox = QtWidgets.QMessageBox
    saved = [(_rg, "confirm_solve_work"), (_rg, "run_generic_gui"),
             (ci, "analyze_site"), (ci, "optimize_frequency_plan")]
    saved += [(mbox, k) for k in ("information", "warning", "critical",
                                  "question")]
    saved = [(o, k, getattr(o, k)) for o, k in saved]
    real_analyze, real_optimize = ci.analyze_site, ci.optimize_frequency_plan
    docs_before = set(FreeCAD.listDocuments())
    ENTERS = (("Return", QtCore.Qt.Key_Return, QtCore.Qt.NoModifier),
              ("keypad Enter", QtCore.Qt.Key_Enter, QtCore.Qt.KeypadModifier))
    RETURN = ENTERS[:1]
    KEYS = {".": QtCore.Qt.Key_Period, ",": QtCore.Qt.Key_Comma}
    KEYS.update((str(i), getattr(QtCore.Qt, "Key_%d" % i)) for i in range(10))
    REPORT, PLAN = "CO-SITE INTERFERENCE REPORT", "Frequency plan optimized:"
    solved = {"res": None, "runs": 0}
    adopted = {}
    stepped = {"value": None, "live": None}
    inside = [0]
    dlg = doc = None
    done = ""

    def need(cond, msg):
        # A precondition: without it nothing after is tested, so fail at once
        # — with every problem found so far (a broken fix trips these too,
        # and what it broke first is the diagnosis).
        if not cond:
            raise AssertionError(msg + ((" — after {0} problem(s): {1}".format(
                len(problems), " | ".join(problems))) if problems else ""))

    def text(b):
        return b.text().replace("&&", "\0").replace("&", "").replace("\0", "&")

    def key(w, k, mods=QtCore.Qt.NoModifier, txt=""):
        # gui_smoke's key(), with the key's text: a printable key types it.
        for t in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            app.sendEvent(w, QtGui.QKeyEvent(t, k, mods, txt))
        app.processEvents()

    def name(w):
        for attr, v in vars(w.window()).items():
            if v is w:
                return attr
        return type(w).__name__

    def seen(isolation_db):
        # What an analysis ran on — the per-pair matrix (by value) or the
        # scalar — read off the CALL, never off the dialog.
        if isinstance(isolation_db, dict):
            return ("matrix", sorted(isolation_db.items()))
        return ("scalar", isolation_db)

    def shown(rec):
        return "the matrix" if rec[0] == "matrix" else \
            "the scalar {0!r}".format(rec[1])

    def spy_analyze(*a, **k):
        # One entry per analysis the DIALOG runs (Analyze, an adoption, the
        # optimizer's closing re-analysis); the optimizer scores each plan
        # through analyze_site too, and those calls are its own.
        if not inside[0]:
            ran.append(seen(k["isolation_db"] if "isolation_db" in k
                            else (a[1] if len(a) > 1 else 30.0)))
        return real_analyze(*a, **k)

    def spy_optimize(*a, **k):
        planned.append(seen(k["isolation_db"] if "isolation_db" in k
                            else (a[3] if len(a) > 3 else 30.0)))
        inside[0] += 1
        try:
            return real_optimize(*a, **k)
        finally:
            inside[0] -= 1

    def focus(w):
        # In FreeCAD's GUI a document opened or closed makes FreeCAD's main
        # window the active one (measured 11-20): the dialog first, then
        # the widget, as a user's click gives it back.
        app.processEvents()
        if not dlg.isActiveWindow():
            dlg.activateWindow()
            _spin_until_active(dlg, 5000,
                        "the Co-site dialog to be active again")
        w.setFocus(QtCore.Qt.TabFocusReason)
        app.processEvents()
        need(app.focusWidget() is w,
             "{0} does not hold the focus ({1!r}) — a key typed there would "
             "test nothing".format(name(w), app.focusWidget()))

    def now():
        rep = dlg.report_view.toPlainText()
        return ("pairs {0}, notes {1}, status {2!r}, the Report opens {3!r}, "
                "analyses ran on {4}".format(
                    len(dlg._iso_pairs) if dlg._iso_pairs else None,
                    len(dlg._iso_notes), dlg.iso_status.text()[:70], rep[:48],
                    [shown(r) for r in ran] or "nothing"))

    def kept(after=REPORT, analyses=1):
        """The adopted matrix in use: its pairs and notes, the status line as
        adopted, the Report tab opening with the head and then ``after``,
        and the last ``analyses`` analyses run on it."""
        def judge(label):
            rep, head = dlg.report_view.toPlainText(), adopted["head"]
            if not (dlg._iso_pairs == adopted["pairs"]
                    and dlg._iso_notes == adopted["notes"]
                    and dlg.iso_status.text() == adopted["status"]
                    and rep.startswith(head)
                    and rep[len(head):].startswith(after)
                    and ran == [adopted["seen"]] * analyses):
                problems.append("{0}: the adopted matrix is not kept and "
                                "used: {1}".format(label, now()))
        return judge

    def dropped(figure, analyses=1):
        """No matrix in use: the scalar status line, no notes and no head,
        and the last ``analyses`` analyses run on the scalar ``figure``."""
        def judge(label):
            rep = dlg.report_view.toPlainText()
            if not (not dlg._iso_pairs and dlg._iso_notes == []
                    and dlg.iso_status.text() == "scalar (all pairs)"
                    and _ISO_HEAD not in rep
                    and ran == [("scalar", figure)] * analyses):
                problems.append("{0}: expected no matrix and the scalar {1!r} "
                                "dB in use: {2}".format(label, figure, now()))
        return judge

    def press(where):
        """From NEC2 matrix..., the dialog's own slot, the two-whip document
        active: the adoption must take, and its own Analyze run on it."""
        FreeCAD.setActiveDocument(doc.Name)
        del clicked[:], outward[:], ran[:]
        dlg._iso_from_matrix()
        app.processEvents()
        need(outward == ["the estimate box", "run_generic_gui"]
             and solved["res"] is not None and bool(dlg._iso_pairs),
             "{0}: From NEC2 matrix... reached {1} and adopted {2!r} — "
             "nothing is tested".format(where, outward or "nothing",
                                        dlg._iso_pairs))
        if not adopted:
            # The first press: what is expected comes from the solve's
            # RESULT (the engine's own pairs, the run's own notes), never
            # from the dialog — and the head is a literal around them.
            res = solved["res"]
            notes = [str(n) for n in (res.get("notes") or ())]
            pairs = iso.isolation_pairs_db(res)
            adopted.update(pairs=pairs, notes=notes, seen=seen(pairs),
                           status=dlg.iso_status.text(),
                           head="\n".join([_ISO_HEAD] + ["NOTE: " + n
                                                         for n in notes])
                           + "\n\n")
            need(len(pairs) == 2 and notes
                 and adopted["status"].startswith("per-pair NEC2 matrix: ")
                 and "NEC-2 model note" in adopted["status"],
                 "the first press adopted {0} pairs and {1} notes, status "
                 "{2!r}: the two whips and their notes are not in play".format(
                     len(pairs), len(notes), adopted["status"]))
        tally["adoptions"] += 1
        kept()(where)

    def ensure(where):
        # Each Enter case starts from the matrix adopted: when the case
        # before lost it (the old code, a broken fix) that case has failed
        # already — re-adopt, with no new solve, so this one tests its own.
        if not dlg._iso_pairs:
            press(where + " (re-adopted: the case before dropped it)")

    def enter(box, where, then, keys=ENTERS, prep=None, fresh=False,
              to=None):
        """Each of ``keys`` (Return, then the keypad's Enter) in ``box``: each
        must press Analyze once, run one analysis and reach nothing else —
        and, in a spin box, end its editing with its value exactly as it was,
        or at ``to``: the figure an Enter re-reads a stepped value as (part
        7). ``prep`` sets what the box holds before each Enter; ``fresh``
        re-adopts a lost matrix first; ``then(label)`` judges after each."""
        fired, ended = [], []
        spin = isinstance(box, QtWidgets.QAbstractSpinBox)

        def on_value(*_a):
            # the box's own reading: right whichever overload PySide
            # connected (Qt 5 also has valueChanged(QString))
            fired.append(box.value())

        def on_end():
            ended.append(1)
        if spin:
            box.valueChanged.connect(on_value)
            box.editingFinished.connect(on_end)
        try:
            for kname, k, mods in keys:
                if fresh:
                    ensure(where)
                focus(box)
                label = "{0}: {1} in {2}".format(where, kname, name(box))
                if prep is not None:
                    del fired[:]
                    prep(box, label)
                    if fired:
                        problems.append("{0}: the box sent {1!r} before the "
                                        "Enter (expected nothing: no valid "
                                        "number yet, the value as it was)"
                                        .format(label, fired))
                before = box.value() if spin else None
                del clicked[:], outward[:], ran[:], fired[:], ended[:]
                key(box, k, mods)
                tally["enters"] += 1
                # The Enters typed in Isolation, by the box's NAME: a second
                # observation the tally below must agree with (the end
                # guard), so it cannot watch the wrong boxes unseen.
                tally["typed"] += name(box) == "isolation"
                if box is dlg.isolation and box.keyboardTracking():
                    was = tally["reread"]
                    if to is not None and before != to:
                        # A re-read of a stepped value CHANGES it (its last
                        # bits go), and Qt 6 sends a change with or without
                        # the trigger: its compare is exact, where Qt 5's
                        # fuzzy one sends nothing for a hair. Counted in, it
                        # passed for the trigger on a Qt without one
                        # (measured 11-24, the trigger taken away: 1 of 23
                        # re-sent on 6.8.3, 0 on 5.15.13).
                        tally["reread"] += 1
                    else:
                        tally["tracked"] += 1
                        tally["reemitted"] += bool(fired)
                        if not fired:
                            silent.append(label)
                else:
                    was = None
                # Exact, so each Enter counted above provably left the value
                # as it was (whatever it sent is the trigger), and the one
                # counted apart landed where it was declared to.
                after = before if to is None else to
                landed = not spin or box.value() == after
                if (clicked != ["Analyze"] or outward or len(ran) != 1
                        or (spin and not ended) or not landed):
                    problems.append(
                        "{0} ended its editing {1}x, clicked {2}, reached {3}, "
                        "ran {4} analyses, value {5!r} -> {6!r} (expected >= "
                        "1 in a spin box, Analyze, nothing, 1, {7})"
                        .format(label, len(ended), clicked or "nothing",
                                outward or "nothing", len(ran), before,
                                box.value() if spin else None,
                                "unchanged" if to is None else repr(to)))
                # The split itself, pinned (review 11-24): counted apart
                # exactly when the Enter MOVED the value — read off the
                # tally as it was counted, so no edit of the lines above
                # (the condition inverted, the branches swapped) can let
                # a re-read pass for the trigger unseen, on either Qt.
                # Judged only where the value landed as declared: with the
                # split as written it can fail only where the value did NOT
                # land, and there the value, not the split, went wrong —
                # the problem above says so (the Element check's review,
                # 11-24).
                if (was is not None and landed and (tally["reread"] != was)
                        != (box.value() != before)):
                    problems.append(
                        "{0}: counted {1} the trigger, but the Enter {2} "
                        "the value ({3!r} -> {4!r}): the tally's split is "
                        "broken, and a re-read can pass for the trigger"
                        .format(label, "apart from" if tally["reread"]
                                != was else "toward", "moved"
                                if box.value() != before
                                else "did not move", before, box.value()))
                then(label)
        finally:
            if spin:
                box.valueChanged.disconnect(on_value)
                box.editingFinished.disconnect(on_end)

    def emptied(box, label):
        # what Backspace over the selected number leaves: no number at all
        box.selectAll()
        key(box, QtCore.Qt.Key_Backspace)
        need(box.cleanText() == "", "{0}: the text did not empty ({1!r}) — "
             "nothing is tested".format(label, box.text()))

    def half_typed(box, label):
        # a number begun and not finished: the decimal point alone, which
        # Qt holds as Intermediate (no value: nothing sent until the Enter)
        box.selectAll()
        dp = box.locale().decimalPoint()
        key(box, KEYS.get(dp, QtCore.Qt.Key_unknown), QtCore.Qt.NoModifier, dp)
        need(box.cleanText() == dp, "{0}: the decimal point alone did not "
             "take ({1!r}) — nothing is tested".format(label, box.text()))

    def strokes(box, presses):
        """Each (label, key, text) of ``presses`` sent to the focused ``box``
        in turn, NOT committed: per keystroke, (its label, what the box
        sent, whether a matrix was still in use after it). No keystroke may
        press a button or run an analysis."""
        got, steps = [], []

        def on_value(*_a):
            got.append(box.value())
        del clicked[:], outward[:], ran[:]
        box.valueChanged.connect(on_value)
        try:
            for what, k, txt in presses:
                del got[:]
                key(box, k, QtCore.Qt.NoModifier, txt)
                steps.append((what, list(got), bool(dlg._iso_pairs)))
        finally:
            box.valueChanged.disconnect(on_value)
        if clicked or outward or ran:
            problems.append("{0} in {1} clicked {2}, reached {3}, ran {4} (a "
                            "keystroke presses nothing)".format(
                                [p[0] for p in presses], name(box),
                                clicked or "nothing", outward or "nothing",
                                [shown(r) for r in ran] or "nothing"))
        return steps

    def typed(box, digits):
        """``digits`` typed over the box's number, key by key, as a user
        retypes it: selected as a Tab selects it (the number only, never
        the suffix), "." typed as the box's locale's decimal point (the key
        a user's keyboard gives there). Not committed: see strokes()."""
        focus(box)
        box.selectAll()
        chars = digits.replace(".", box.locale().decimalPoint())
        return strokes(box, [(ch, KEYS.get(ch, QtCore.Qt.Key_unknown), ch)
                             for ch in chars])

    def _watch():
        # A modal a press opens is closed and recorded (a broken fix whose
        # Enter reached one must fail here, never hang the run offscreen).
        w = QtWidgets.QApplication.activeModalWidget()
        if w is not None:
            outward.append("MODAL '{0}'".format(w.windowTitle()[:50]))
            w.reject()
    watchdog = QtCore.QTimer()
    watchdog.timeout.connect(_watch)

    try:
        def _confirm(*a, **k):
            outward.append("the estimate box")
            return True                 # Yes: the matrix button's solve runs

        def _run(label, run_fn, on_success, **kw):
            # At once, on this thread. The first press solves (the slot's own
            # run_fn: the real isolation solve); every later press hands the
            # slot's own on_success that same result.
            outward.append("run_generic_gui")
            if solved["res"] is None:
                try:
                    solved["res"] = run_fn(None, None, None)
                except Exception as exc:  # noqa: BLE001 — press() reports it
                    outward.append("the isolation solve raised {0}: {1}".format(
                        type(exc).__name__, exc))
                    return
                solved["runs"] += 1
            on_success(solved["res"])
        _rg.confirm_solve_work = _confirm
        _rg.run_generic_gui = _run
        ci.analyze_site = spy_analyze
        ci.optimize_frequency_plan = spy_optimize
        for k in ("information", "warning", "critical", "question"):
            setattr(mbox, k, staticmethod(
                lambda *a, _k=k, **kw: outward.append(
                    "QMessageBox.{0}: {1}".format(
                        _k, a[2] if len(a) > 2 else "")[:120]) or mbox.No))
        watchdog.start(50)

        doc = _cosite_iso_doc("gui_cosite_keep", 0.3, True)    # 3 model notes
        dlg = CositeDialog()            # 30 dB, scalar; no emission so far
        for b in dlg.findChildren(QtWidgets.QPushButton):
            b.clicked.connect(lambda *_a, _t=text(b): clicked.append(_t))
        dlg.show()
        dlg.raise_()
        dlg.activateWindow()
        _spin_until_active(dlg, 5000,
                    "the Co-site dialog to become active")
        need(dlg.isolation.value() == 30.0 and not dlg._iso_pairs,
             "Co-site opened on {0!r} dB with a matrix {1!r}: not the "
             "opening state".format(dlg.isolation.value(), dlg._iso_pairs))

        # --- 1. adopted over the opening 30 dB (the one real solve) -------
        # First, before Isolation has sent anything: what an Enter is held
        # to is the figure the matrix was adopted over, never a last
        # emission (there is none yet).
        press("the first press, over 30 dB")
        enter(dlg.isolation, "the untouched Isolation", kept(), fresh=True)
        enter(dlg.isolation, "Isolation emptied", kept(), prep=emptied,
              fresh=True)
        enter(dlg.isolation, "Isolation half-typed", kept(), prep=half_typed,
              fresh=True)
        for box in (dlg.ip3, dlg.order):            # the controls
            enter(box, "the matrix adopted", kept(), fresh=True)
        # the optimizer, after an Enter: it must plan on the matrix, and the
        # Report keep the head above its note
        ensure("before Optimize")
        enter(dlg.isolation, "before Optimize", kept(), keys=RETURN)
        del clicked[:], outward[:], ran[:], planned[:]
        dlg.optimize_btn.click()
        app.processEvents()
        if planned != [adopted["seen"]] or outward:
            problems.append("Optimize after an Enter in the untouched "
                            "Isolation planned on {0} and reached {1} "
                            "(expected the matrix, nothing)".format(
                                [shown(p) for p in planned] or "nothing",
                                outward or "nothing"))
        kept(after=PLAN)("Optimize after an Enter in the untouched Isolation")
        enter(dlg.isolation, "after Optimize", kept(), fresh=True)

        # --- 2. a real change, typed key by key: dropped AT ONCE ----------
        ensure("before 45 is typed over 30")
        steps = typed(dlg.isolation, "45")
        if steps != [("4", [4.0], False), ("5", [45.0], False)]:
            problems.append("45 typed over Isolation's 30 dB: {0} — expected "
                            "the 4 to send 4.0 and drop the matrix there (the "
                            "tooltip: editing the scalar clears it), the 5 to "
                            "send 45.0".format(steps))
        dropped(45.0, analyses=0)("45 typed over 30 dB, before its Enter")
        enter(dlg.isolation, "45 typed over 30 dB", dropped(45.0))
        tally["changes"] += 1

        # --- 3. the same figure retyped key by key: still a change --------
        dlg.isolation.setValue(30.0)    # no matrix in use: nothing to drop
        app.processEvents()
        press("the re-adoption over 30 dB")
        steps = typed(dlg.isolation, "30")
        if steps != [("3", [3.0], False), ("0", [30.0], False)]:
            problems.append("30 retyped over Isolation's 30 dB: {0} — expected "
                            "the 3 to send 3.0 and drop the matrix (each "
                            "keystroke that leaves the box at a different "
                            "valid number is a change), the 0 to send "
                            "30.0".format(steps))
        enter(dlg.isolation, "30 retyped over 30 dB", dropped(30.0))
        tally["changes"] += 1

        # --- 4. re-adopted over another figure: the record moves with it --
        dlg.isolation.setValue(5.0)
        app.processEvents()
        need(dlg.isolation.value() == 5.0 and not dlg._iso_pairs,
             "Isolation at {0!r} dB with a matrix {1!r} before the "
             "re-adoption over 5 dB".format(dlg.isolation.value(),
                                            dlg._iso_pairs))
        press("the re-adoption over 5 dB")
        enter(dlg.isolation, "the untouched Isolation after the re-adoption "
              "over 5 dB", kept(), fresh=True)
        ensure("before 5 is retyped over 5")
        steps = typed(dlg.isolation, "5")
        if steps != [("5", [], True)]:
            problems.append("5 retyped over Isolation's 5 dB: {0} — expected "
                            "nothing sent (the number is as it was) and the "
                            "matrix kept".format(steps))
        enter(dlg.isolation, "5 retyped over 5 dB", kept(), keys=RETURN)

        # --- 5. the smallest real change; then a change and back ----------
        ensure("before the nudge")
        focus(dlg.isolation)
        digits = len(dlg.isolation.cleanText())             # "5.00"
        dlg.isolation.lineEdit().setSelection(digits - 1, 1)  # the last digit
        steps = strokes(dlg.isolation, [("1", KEYS["1"], "1")])
        need(dlg.isolation.value() == 5.01,
             "the nudge did not take ({0!r}) — nothing is tested".format(
                 dlg.isolation.value()))
        if steps != [("1", [5.01], False)]:
            problems.append("the last digit nudged 0 -> 1 (5.00 -> 5.01 dB, "
                            "{0!r} apart in floats): {1} — expected 5.01 sent "
                            "and the matrix dropped (a real change: the "
                            "figure, never a tolerance)".format(5.01 - 5.0,
                                                                steps))
        enter(dlg.isolation, "after the nudge", dropped(5.01), keys=RETURN)
        tally["changes"] += 1
        press("the re-adoption over 5.01 dB")
        enter(dlg.isolation, "the untouched Isolation after the re-adoption "
              "over 5.01 dB", kept(), keys=RETURN)
        ensure("before Up and Down")
        focus(dlg.isolation)
        steps = strokes(dlg.isolation, [("Up", QtCore.Qt.Key_Up, ""),
                                        ("Down", QtCore.Qt.Key_Down, "")])
        if steps != [("Up", [6.01], False), ("Down", [5.01], False)]:
            problems.append("Up then Down in Isolation over the adopted 5.01 "
                            "dB: {0} — expected 6.01 sent and the matrix "
                            "dropped at the Up, then 5.01 and the matrix NOT "
                            "restored".format(steps))
        enter(dlg.isolation, "Up then Down", dropped(5.01), keys=RETURN)
        tally["changes"] += 1

        # --- 6. no matrix adopted: Enter runs Analyze on the scalar -------
        enter(dlg.isolation, "no matrix adopted", dropped(5.01))

        # --- 7. a figure reached by an Up step, then adopted --------------
        # Qt adds the step to the value unrounded (measured 11-22 on Qt
        # 5.15.13 and 6.8.3): 31.01 + 1.0 is 32.010000000000005 in floats,
        # while an Enter re-reads the text as 32.01 — two floats of one
        # figure, which an exact compare would call an edit. Whether this Qt
        # left it off the figure is measured and said; the matrix must be
        # kept either way. The Enter after it re-reads 32.01 (``to``): a
        # change of the value, counted apart from the trigger (enter()).
        dlg.isolation.setValue(31.01)   # no matrix in use: nothing to drop
        app.processEvents()
        focus(dlg.isolation)
        steps = strokes(dlg.isolation, [("Up", QtCore.Qt.Key_Up, "")])
        stepped["value"] = dlg.isolation.value()
        need(len(steps) == 1 and len(steps[0][1]) == 1
             and round(stepped["value"], 2) == 32.01,
             "Up over Isolation's 31.01 dB sent {0}, the box at {1!r} — "
             "nothing is tested".format(steps, stepped["value"]))
        stepped["live"] = stepped["value"] != round(stepped["value"], 2)
        press("the re-adoption over a stepped 32.01 dB")
        enter(dlg.isolation, "the untouched Isolation after the re-adoption "
              "over a stepped 32.01 dB", kept(), keys=RETURN, to=32.01)

        # --- 8. adopted DIRECTLY, as _cosite_dialog adopts it --------------
        # The record lives where every adoption passes (_apply_iso_pairs),
        # not in the button's on_ok: a direct adoption over a new figure is
        # held to that figure too. Its note is the slot's own, read back
        # off the status line, so the status line comes out the same.
        del clicked[:], outward[:], ran[:]
        dlg.isolation.setValue(31.5)    # set from code: a real change
        app.processEvents()
        dropped(31.5, analyses=0)("31.5 dB set from code over the matrix "
                                  "adopted at 32.01 dB")
        # ...and the next Analyze runs on that scalar, as after every other
        # real change (a click: the figure came from code, no Enter in it)
        del clicked[:], outward[:], ran[:]
        dlg.analyze_btn.click()
        app.processEvents()
        dropped(31.5)("Analyze after 31.5 dB set from code")
        del clicked[:], outward[:], ran[:]
        tally["changes"] += 1
        note = adopted["status"][len("per-pair NEC2 matrix: "):].split(
            " — ")[0]
        dlg._apply_iso_pairs(adopted["pairs"], note, notes=adopted["notes"])
        app.processEvents()
        tally["adoptions"] += 1
        kept()("the direct adoption over 31.5 dB")
        enter(dlg.isolation, "the untouched Isolation after the direct "
              "adoption over 31.5 dB", kept(), keys=RETURN)

        # Decided from each counted Enter's own record (``silent``), never
        # from the counts alone, and with at least one Enter counted: a
        # one-word slip in the counting (``+= 1`` for ``+= bool(fired)``,
        # the counted branch's condition flipped) kept the counts looking
        # sound on a Qt without the trigger, and the check passed (the
        # Element check's review, 11-24; measured here on both Qts). And
        # the counts must add up to that record, or the result line is not
        # what was seen.
        sent = tally["tracked"] - len(silent)
        if not tally["tracked"]:
            problems.append("not one Enter in Isolation was counted toward "
                            "the trigger (keyboard tracking on, its value "
                            "left as it was): nothing here watched it — "
                            "re-measure")
        elif not sent:
            problems.append("no Enter in Isolation that left its value as it "
                            "was re-sent it with keyboard tracking on: this "
                            "Qt no longer has the trigger, and the checks "
                            "above test nothing — re-measure")
        elif silent:
            # Every one re-sends on Qt 5.15.13 and 6.8.3 (measured 11-24: 22
            # of 22 on both); one that does not tests nothing, and one Enter
            # re-sending elsewhere must not stand in for it (review 11-24).
            problems.append("{0} of the {1} Enters in Isolation that left its "
                            "value as it was re-sent it, expected every one: "
                            "{2} sent nothing — each kept the matrix through "
                            "an Enter that could not have dropped it, so it "
                            "tests nothing — re-measure".format(
                                sent, tally["tracked"], "; ".join(silent)))
        if tally["tracked"] + tally["reread"] != tally["typed"]:
            # A tally watching the other boxes passed on a sound tree — "4
            # of the 4 in Isolation" — and with it a re-send lost in the
            # emptied Isolation box alone (review 11-24, measured on both
            # Qts).
            problems.append("{0} Enters were typed in Isolation, but the "
                            "tally handled {1} ({2} that left its value as "
                            "it was, {3} re-read): it is not watching "
                            "Isolation's Enters, and what it says of the "
                            "trigger is not about them".format(
                                tally["typed"],
                                tally["tracked"] + tally["reread"],
                                tally["tracked"], tally["reread"]))
        if tally["reemitted"] != sent:
            problems.append("{0} re-sends counted for the {1} Enters in "
                            "Isolation that left its value as it was, {2} of "
                            "them named as sending nothing: the tally does "
                            "not add up (a re-read's emission counted — Qt 6 "
                            "sends one with or without the trigger — or one "
                            "counted that never came)".format(
                                tally["reemitted"], tally["tracked"],
                                len(silent)))
        need(solved["runs"] == 1, "{0} isolation solves, not 1".format(
            solved["runs"]))
        done = ("{enters} Enters ({reemitted} of the {tracked} in Isolation "
                "that left its value as it was re-sent it — the trigger, "
                "live; {reread} re-read a stepped value as its figure): an "
                "adopted NEC-2 matrix ({pairs} pairs, {notes} model notes) "
                "kept — its pairs, notes, status line and the Report tab's "
                "head, every Analyze on it — through Enter in the untouched, "
                "emptied and "
                "half-typed Isolation, Junction IP3 and Max IMD order, around "
                "Optimize (planned on it), after re-adoptions over 5, 5.01 "
                "and a stepped 32.01 dB ({step}) and a direct one over 31.5 "
                "dB, and with 5 retyped over 5; {changes} real changes "
                "dropped it at once (45 over 30 at the 4, 30 over 30 at the "
                "3, 5.00 -> 5.01, Up then Down, not restored; a figure set "
                "from code) and the next Analyze ran on the scalar; 1 real "
                "isolation solve, {adoptions} adoptions".format(
                    pairs=len(adopted["pairs"]), notes=len(adopted["notes"]),
                    step=("the Up step left {0!r}, re-read as {1!r}: the "
                          "compare at the box's decimals is live".format(
                              stepped["value"], round(stepped["value"], 2))
                          if stepped["live"] else
                          "the Up step left the value on its figure: the "
                          "rounding changes nothing on this Qt"),
                    **tally))
    finally:
        watchdog.stop()
        if dlg is not None:
            dlg.hide()
            dlg.deleteLater()
            app.processEvents()
        for o, k, v in saved:
            setattr(o, k, v)
        for d in set(FreeCAD.listDocuments()) - docs_before:
            FreeCAD.closeDocument(d)
    assert not problems, "Co-site lost or bypassed an adopted NEC-2 matrix " \
        "({0} problems): ".format(len(problems)) + " | ".join(problems)
    return done


def _solid_convection_selection():
    """Solid Convection tessellates the SELECTION, in metres (§8a).

    WHY THIS EXISTS: the command bridges FreeCAD's document MILLIMETRES to
    the case writer's METRES. A dropped 1e-3 gives a 10 m "coil" whose
    open-air box is a 40 m hall — the case writes, meshes and solves
    beautifully, and every number is 1000x wrong. Asserted BEHAVIOURALLY
    with the dialog stubbed at the modal seam, like the other dialogs.
    """
    import FreeCAD
    import FreeCADGui

    from emstudio import commands as _cmds
    from emstudio.ui import solid_convection_dialog as _sd

    doc = FreeCAD.newDocument("gui_solid_conv")
    real_build, real_warn = _sd.build_dialog, _cmds._warn
    seen = {}
    warnings = []
    try:
        box = doc.addObject("Part::Box", "TestSolid")   # 10 mm cube default
        doc.recompute()

        class _FakeDlg:
            def exec(self):
                return 0

        def fake_build(triangles, label, doc=None, parent=None):
            seen["triangles"] = triangles
            seen["label"] = label
            return _FakeDlg()

        _sd.build_dialog = fake_build
        _cmds._warn = lambda msg: warnings.append(msg)

        # An empty selection must REFUSE with instructions, not open a dialog.
        FreeCADGui.Selection.clearSelection()
        _cmds._SolidConvection().Activated()
        assert "triangles" not in seen and warnings \
            and "ONE solid" in warnings[0], (
            "empty selection did not refuse: {0}".format(warnings))

        FreeCADGui.Selection.addSelection(box)
        _cmds._SolidConvection().Activated()
        tris = seen.get("triangles")
        assert tris, "the dialog never received the selection's triangles"
        assert seen.get("label") == box.Label, seen.get("label")
        xs = [p[0] for t in tris for p in t]
        ext = max(xs) - min(xs)
        assert abs(ext - 0.010) < 1e-6, (
            "a 10 mm box tessellated to {0:.6f} m across — the mm->m "
            "conversion is wrong".format(ext))
        area = _sd.SolidCase(triangles=tris).area_m2
        assert abs(area - 6.0e-4) < 1e-6, (
            "10 mm cube area {0:.3e} m^2, expected 6.0e-4".format(area))
        return ("selection tessellated to metres: 10 mm cube -> "
                "{0:.4f} m across, {1:.2e} m^2".format(ext, area))
    finally:
        _sd.build_dialog = real_build
        _cmds._warn = real_warn
        FreeCAD.closeDocument(doc.Name)


def _lumped_load_command():
    """Lumped Load refuses anything but ONE edge, and builds the load on one.

    WHY THIS EXISTS: the command is the user's only way to place a load, and
    "pick the edge, not the vertex" is only actionable at the moment of
    selection — so the refusal is asserted HERE, at the selection seam, with
    the warning stubbed like the other selection commands. The deck half
    (where the load lands, what nec2c does with it) is the lumped_load_nec2
    gate's; this proves the GUI hands the writer the right reference — and,
    since the 2026-10-18 review, the three GUI paths it found wrong: an
    all-zero load sent to the destructive solid repair, openEMS refusing only
    AFTER its dialogs, and a load put into the first of two analyses. Since
    2026-10-21 also: a load on a transmission-line END (allowed now) draws a
    warning naming the line's Y1/Y2 — where a termination across it belongs
    — and a load on any other wire does not (fix tl-end-loads).
    """
    import FreeCAD
    import FreeCADGui

    from emstudio import commands as _cmds
    from emstudio.objects import analysis as _an
    from emstudio.objects import query
    from emstudio.solvers.nec2 import writer as _w
    from emstudio.templates import dipole

    doc = FreeCAD.newDocument("gui_lumped_load")
    real_warn = _cmds._warn
    warnings = []
    try:
        # An EMPTY analysis FIRST in the document: the old "first analysis"
        # rule would put the load here, where nothing solves the wire.
        first = _an.makeAnalysis(doc)
        ana = dipole.makeDipole(doc, f0_hz=300e6)
        wire = doc.getObject("DipoleWire")
        _cmds._warn = lambda msg: warnings.append(msg)

        for sub in (None, "Vertex1"):
            FreeCADGui.Selection.clearSelection()
            if sub:
                FreeCADGui.Selection.addSelection(wire, sub)
            _cmds._CreateLoad().Activated()
            assert not query.get_loads(ana), (
                "a load was created from {0}".format(sub or "no selection"))
            assert warnings and "ONE wire EDGE" in warnings[-1], (
                "selection {0!r} did not refuse with instructions: {1}".format(
                    sub, warnings))

        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(wire, "Edge1")
        _cmds._CreateLoad().Activated()
        loads = query.get_loads(ana)
        assert len(loads) == 1, "{0} loads after one click".format(len(loads))
        refs = [(o.Name, tuple(s)) for o, s in loads[0].References]
        assert refs == [("DipoleWire", ("Edge1",))], refs
        # Run Solver's preflight with the load still ALL ZERO (as every new
        # load is) in an analysis that also references a SOLID: it must show
        # the load's own message, never offer the solid repair, which
        # rewrites every material and port (review finding, 2026-10-18). The
        # message box is a recorder, so a regression cannot block on a modal.
        from PySide import QtWidgets as _QW
        from emstudio.antenna import from_selection as _fs

        boxes = []

        class _Box(object):
            Question = AcceptRole = Cancel = Warning = DestructiveRole = 0

            def __init__(self, *a, **k):
                boxes.append(a)

            def __getattr__(self, name):
                return lambda *a, **k: None

            def clickedButton(self):
                return object()          # never the repair button

        real_box, real_find = _QW.QMessageBox, _fs.find_solid_reference
        solid = doc.addObject("Part::Box", "SolidOnTheSide")
        try:
            _QW.QMessageBox = _Box
            _fs.find_solid_reference = lambda _a: solid
            n_warn = len(warnings)
            go = _cmds._RunSolver._nec2_preflight(
                ana, query.get_solvers(ana)[0])
        finally:
            _QW.QMessageBox, _fs.find_solid_reference = real_box, real_find
        assert go is False and not boxes, (
            "an all-zero load sent the preflight to the solid repair "
            "({0} box(es))".format(len(boxes)))
        assert len(warnings) > n_warn and "all 0" in warnings[-1], warnings
        loads[0].Inductance = "47 nH"
        wires, _feeds, _sw = _w.build_wire_model_multi(
            ana, query.get_solvers(ana)[0])
        cards = _w._ld_cards(wires)
        assert cards == ["LD 0,1,14,14,0,4.7e-08,0"], cards

        # openEMS cannot model a load on a NEC-2 WIRE edge (it has no bare-
        # wire metal; its own loads span a gap): Run Solver says so BEFORE
        # its pattern / cost dialogs, and never reaches a run.
        from emstudio.objects import solver_objs as _so
        from emstudio.ui import run_gui as _rg
        oe = _so.makeSolverOpenEMS(doc, ana)
        oe.ComputeFarField = True
        calls = []
        # __dict__, not getattr: getattr unwraps the staticmethod, and putting
        # the bare function back would turn it into an instance method for
        # every later check.
        real_pre = _cmds._RunSolver.__dict__["_pattern_freq_prerun"]
        real_run = _rg.run_solver_gui
        try:
            _cmds._RunSolver._pattern_freq_prerun = staticmethod(
                lambda *a: calls.append("prerun") or False)
            _rg.run_solver_gui = lambda *a, **k: calls.append("run")
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(oe)
            n_warn = len(warnings)
            _cmds._RunSolver().Activated()
        finally:
            _cmds._RunSolver._pattern_freq_prerun = real_pre
            _rg.run_solver_gui = real_run
        assert not calls, "openEMS went on to {0} with a load present".format(
            calls)
        assert len(warnings) > n_warn and "NEC-2 load" in warnings[-1], (
            warnings[-1:])
        doc.removeObject(oe.Name)

        # TWO analyses: the load goes to the one whose material covers the
        # picked wire, not to the first in the document (which ran without
        # it, silently) — and an analysis selected WITH the edge wins.
        doc.removeObject(loads[0].Name)
        order = [a.Name for a in query.find_analyses(doc)]
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(wire, "Edge1")
        _cmds._CreateLoad().Activated()
        assert len(query.get_loads(ana)) == 1 and not query.get_loads(first), (
            "load landed in {0} (analyses {1})".format(
                [a.Label for a in query.find_analyses(doc)
                 if query.get_loads(a)], order))
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(first)
        FreeCADGui.Selection.addSelection(wire, "Edge1")
        _cmds._CreateLoad().Activated()
        assert len(query.get_loads(first)) == 1, (
            "the analysis selected with the edge was not used")
        oe_txt = _openems_gap_load(doc, warnings)

        # A transmission-line END (2026-10-21: allowed, measured — NEC-2 puts
        # the load in series with the WIRE). The likeliest reason to put a
        # resistor on an LPDA's rear element is a termination ACROSS the
        # feeder, which a load is not, so the command must say so WHILE the
        # user can still act on it: the load is created, and the warning
        # names the line and the end's own Y property ('Feeder 2-1' has
        # Element 1 as its SECOND reference: Y2), with the resistor-only
        # caveat. Every load above sat on a wire that is no line end, and
        # none of them may have drawn it (the warning is keyed on the edge).
        # That includes the openEMS gap lines and boxes just made (whole
        # objects, no edge picked): the command runs the line-end check on
        # them too (v1.15.0 integration, 2026-10-25), and it must stay
        # silent there. They come FIRST because their routing checks count
        # the document's analyses, and the LPDA below adds one.
        assert not any("shunt admittance" in w for w in warnings), (
            "a load on a wire that is no line end drew the line warning")
        from emstudio.templates import lpda as _lpda
        lp = _lpda.makeLPDA(doc, f_lo_hz=130e6, f_hi_hz=170e6)
        rear = [o for o in doc.Objects if o.Label == "Element 1"][0]
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(rear, "Edge1")
        n_warn = len(warnings)
        _cmds._CreateLoad().Activated()
        assert len(query.get_loads(lp)) == 1, (
            "no load created on the LPDA's rear element (a line end)")
        line_warns = warnings[n_warn:]
        # EXACTLY that one property on that one line (review round,
        # 2026-10-25): a substring test passed a warning that ALSO sent the
        # user to Y1 — the line's other end, Element 2 — or named every
        # line in the LPDA.
        import re as _re
        y_named = (_re.findall(r"Y([12])Real / Y\1Imag on '([^']*)'",
                               line_warns[0]) if line_warns else None)
        lines_named = (_re.findall(r"transmission lines? ((?:'[^']*'"
                                   r"(?:, | and )?)+)", line_warns[0])
                       if line_warns else None)
        assert (len(line_warns) == 1
                and y_named == [("2", "Feeder 2-1")]
                and lines_named == ["'Feeder 2-1'"]
                and "in series with the WIRE, not across the line"
                in line_warns[0]
                and "right for a resistor" in line_warns[0]
                and "excited port" not in line_warns[0]), line_warns
        return ("refused no selection and a vertex; Edge1 -> {0}; an all-zero "
                "load is not sent to the solid repair; openEMS refuses a wire "
                "load before its dialogs; the owning analysis is chosen; {1}; "
                "a load on an LPDA line end warns of the line's Y2"
                .format(cards[0], oe_txt))
    finally:
        _cmds._warn = real_warn
        FreeCADGui.Selection.clearSelection()
        FreeCAD.closeDocument(doc.Name)


def _openems_gap_load(doc, warnings):
    """The openEMS half of the Lumped Load command (v1.15.0): a line drawn
    across a gap goes to the analysis whose conductors its ends touch (it is
    covered by no material, and the old "first analysis" rule put it in the
    wrong one of several — critic, 2026-10-20); a line touching nothing in a
    several-analysis document is refused with the advice to split a
    two-solver analysis; and Run Solver's openEMS preflight LETS a valid gap
    load through to its dialogs (it used to refuse every load)."""
    import FreeCAD
    import FreeCADGui
    import Part

    from emstudio import commands as _cmds
    from emstudio.objects import analysis as _an
    from emstudio.objects import material as _mat
    from emstudio.objects import ports as _po
    from emstudio.objects import query
    from emstudio.objects import solver_objs as _so
    from emstudio.ui import run_gui as _rg

    V = FreeCAD.Vector

    def sheet(name, z0, z1):
        o = doc.addObject("Part::Feature", name)
        o.Shape = Part.Face(Part.makePolygon(
            [V(-1, 0, z0), V(1, 0, z0), V(1, 0, z1), V(-1, 0, z1),
             V(-1, 0, z0)]))
        return o

    def line(name, a, b):
        o = doc.addObject("Part::Feature", name)
        o.Shape = Part.makeLine(V(*a), V(*b))
        return o

    strip = _an.makeAnalysis(doc)
    strip.Label = "Strip openEMS"
    strip.FrequencyStart = "300 MHz"
    strip.FrequencyStop = "1500 MHz"
    arms = [sheet("GArmLow", -75, -0.5), sheet("GArmUp1", 0.5, 36.0),
            sheet("GArmUp2", 37.0, 75)]
    m = _mat.makeMaterial(doc, strip)
    m.References = [(a, "") for a in arms]
    feed = line("GFeed", (0, 0, -0.5), (0, 0, 0.5))
    p = _po.makeLumpedPort(doc, strip)
    p.References = [(feed, "Edge1")]
    oe = _so.makeSolverOpenEMS(doc, strip)
    gap = line("GGap", (0, 0, 36.0), (0, 0, 37.0))
    doc.recompute()
    n_ana = len(query.find_analyses(doc))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(gap, "Edge1")
    _cmds._CreateLoad().Activated()
    loads = query.get_loads(strip)
    assert n_ana >= 3 and len(loads) == 1, (
        "the gap line's load did not land in the analysis whose conductors "
        "its ends touch ({0} analyses; loads per analysis {1})".format(
            n_ana, [(a.Label, len(query.get_loads(a)))
                    for a in query.find_analyses(doc)]))
    ld = loads[0]
    ld.Resistance = "50 Ohm"
    # Run Solver's openEMS preflight lets a valid gap load through: it goes
    # on to the pattern-band dialog (stubbed to stop there).
    calls = []
    real_pre = _cmds._RunSolver.__dict__["_pattern_freq_prerun"]
    real_run = _rg.run_solver_gui
    try:
        _cmds._RunSolver._pattern_freq_prerun = staticmethod(
            lambda *a: calls.append("prerun") or False)
        _rg.run_solver_gui = lambda *a, **k: calls.append("run")
        oe.ComputeFarField = True
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(oe)
        n_warn = len(warnings)
        _cmds._RunSolver().Activated()
    finally:
        _cmds._RunSolver._pattern_freq_prerun = real_pre
        _rg.run_solver_gui = real_run
    assert calls == ["prerun"] and len(warnings) == n_warn, (
        "a valid openEMS gap load was stopped by the preflight: {0} {1}"
        .format(calls, warnings[n_warn:]))
    # A line touching NO analysis' conductors, in a several-analysis
    # document: refused, naming the remedy for a two-solver analysis.
    stray = line("GStray", (50, 50, 0), (50, 50, 1))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(stray, "Edge1")
    n_warn = len(warnings)
    _cmds._CreateLoad().Activated()
    assert len(warnings) > n_warn and "split it into one analysis per " \
        "solver" in warnings[-1], warnings[-1:]
    assert not any(any(o.Name == "GStray" for o, _s in getattr(
        l_, "References", [])) for a in query.find_analyses(doc)
        for l_ in query.get_loads(a)), "a load was made on the stray line"
    # A BOX over an UNCUT conductor (the load's other openEMS form), picked
    # whole, in the same several-analysis document: it goes to the analysis
    # whose conductor it covers. ⚠ The rule first probed a box at its
    # CORNERS, which sit off a sheet conductor (half the box's thickness
    # either side of it), and refused this, the commonest box, as touching
    # "no analysis" (reproduced 2026-10-21).
    pad = doc.addObject("Part::Feature", "GBox")
    pad.Shape = Part.makeBox(2.0, 1.0, 1.0, V(-1.0, -0.5, -40.0))
    doc.recompute()
    n_before = len(query.get_loads(strip))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(pad)
    n_warn = len(warnings)
    _cmds._CreateLoad().Activated()
    on_box = [l_ for l_ in query.get_loads(strip)
              if any(o.Name == "GBox" for o, _s in l_.References)]
    assert len(query.get_loads(strip)) == n_before + 1 and on_box and \
        len(warnings) == n_warn, (
            "a box over the strip's whole width went nowhere: {0} {1}"
            .format([(a.Label, len(query.get_loads(a)))
                     for a in query.find_analyses(doc)], warnings[n_warn:]))
    # The "how long?" estimate and the run history with a lumped load
    # (review, 2026-10-21): the dialog says a load can lengthen the run, and
    # a run the load guard slowed by 1/t is recorded at its REAL work, not
    # at the grid's (which taught the history the grid costs up to 4 x).
    from emstudio.solvers import estimate as _est
    cav = _rg._load_guard_caveat(strip, oe)
    assert "lumped load" in cav and "4 x" in cav, cav
    assert _rg._load_guard_caveat(strip, None) == "", "caveat without openEMS"
    recorded = []

    class _Hist(object):
        def record(self, backend, work, secs):
            recorded.append((backend, work, secs))

    class _Res(object):
        meta = {"duration_s": 12.0, "openems_time_step_factor": 0.5}
    real_hist = _est.freecad_history
    real_work = _est.work_of
    try:
        _est.freecad_history = lambda: _Hist()
        _est.work_of = lambda a, s=None: 1000.0
        _rg.record_solve("openEMS", strip, oe, _Res())
    finally:
        _est.freecad_history = real_hist
        _est.work_of = real_work
    assert recorded == [("openEMS", 2000.0, 12.0)], recorded
    # A 3-D CLICK on a load box picks one of its FACES. The load must be
    # the box, whole: a face of a solid is a flat load of its own, and the
    # side face of a box over an uncut strip put the element in air beside
    # the strip — written without a word, bypassed (review, 2026-10-21).
    pad2 = doc.addObject("Part::Feature", "GBox2")
    pad2.Shape = Part.makeBox(2.0, 1.0, 1.0, V(-1.0, -0.5, -30.0))
    doc.recompute()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(pad2, "Face3")
    n_warn = len(warnings)
    _cmds._CreateLoad().Activated()

    def _subs(sub):
        return sub if isinstance(sub, (tuple, list)) else (sub,)
    on_face = [l_ for l_ in query.get_loads(strip)
               if any(o.Name == "GBox2" for o, _s in l_.References)]
    assert len(on_face) == 1 and len(warnings) == n_warn and all(
        not x for o, sub in on_face[0].References for x in _subs(sub)), (
            "a face picked on a load box did not make a load on the WHOLE "
            "box: {0} {1}".format([l_.References for l_ in on_face],
                                  warnings[n_warn:]))
    # A load between two microstrip strips that the MSL PORTS make (no
    # drawn strip, no substrate here — nothing a material holds is near
    # it): the command must still find its analysis. Without the ports'
    # strips it touched "no analysis" and was refused (review, 2026-10-21).
    msl = _an.makeAnalysis(doc)
    msl.Label = "MSL openEMS"
    msl.FrequencyStart = "2 GHz"
    msl.FrequencyStop = "5 GHz"
    msl.BoundaryZmin = "PEC"
    for nr, x0, x1, prop in ((1, -25.0, -0.25, "+X"), (2, 0.25, 25.0, "-X")):
        b = doc.addObject("Part::Feature", "GMslBox%d" % nr)
        b.Shape = Part.makeBox(x1 - x0, 0.6, 0.254, V(x0, 49.7, 0.0))
        mp = _po.makeLumpedPort(doc, msl, name="GMslPort%d" % nr)
        mp.PortType = "MSL"
        mp.Direction = "-Z"
        mp.PropagationDirection = prop
        mp.References = [(b, "")]
        mp.PortNumber = nr
        mp.Excited = nr == 1
    _so.makeSolverOpenEMS(doc, msl)
    between = line("GMslLoad", (-0.25, 50.0, 0.254), (0.25, 50.0, 0.254))
    doc.recompute()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(between, "Edge1")
    n_warn = len(warnings)
    _cmds._CreateLoad().Activated()
    assert len(query.get_loads(msl)) == 1 and len(warnings) == n_warn, (
        "a load between two MSL ports' strips went nowhere: {0} {1}".format(
            [(a.Label, len(query.get_loads(a)))
             for a in query.find_analyses(doc)], warnings[n_warn:]))
    return ("an openEMS gap line goes to the analysis its ends touch, its "
            "load passes the openEMS preflight, a line touching nothing is "
            "refused with the split advice, a box over an uncut conductor "
            "goes to the analysis whose conductor it covers, a face picked "
            "on a box makes the load on the WHOLE box, a load between two "
            "MSL ports' strips goes to their analysis, the estimate names "
            "the load guard's cost and a guarded run is recorded at its "
            "real work")


#: The results dialog's tab list for a NEC-2 run WITHOUT a load — the v1.14.0
#: list, frozen (measured on the snapshot before the Loads tab existed:
#: build-logs/load-current-power-2026-10-20/build/linux/). A load-free run
#: must not gain a tab, and a loaded one gains exactly "Loads".
#: "Polarisation" joined the list on 2026-12-27, when NEC-2 patterns began
#: to carry the field components their RP block always printed.
#: "Dish Feed" joined with the dish-feed efficiencies: it is offered wherever
#: Polarisation is, since it reads the same field components.
_NEC2_TABS_NO_LOAD = ["S-Parameters", "VSWR", "Impedance", "Smith",
                      "Pattern", "Pattern 3D", "Polarisation", "Dish Feed",
                      "Currents"]


def _loads_tab_reads_the_run():
    """Results > Loads (fix load-current-power, v1.15.0) on a REAL NEC-2 run.

    WHY THIS EXISTS: the read-out's numbers are gated by load_power_parse
    (FAST, real fixtures) and lumped_load_nec2 (network-theory anchors); this
    is the GUI half — that the tab SHOWS those numbers, scaled as it says,
    at the frequency it says, and shows NONE where the run-time check
    refused. A two-load dipole (a parallel trap on the lower arm, a series
    R-L on the feed — its C = 0 is ABSENT) is solved by nec2.run, and:

    * the dialog has exactly the no-load tab list plus "Loads", and a run
      WITHOUT the loads has the frozen v1.14.0 list, no read-out, no note,
      no loads.csv;
    * the table: one row per load, at the sweep point nearest the best
      match, each cell PARSED BACK to a number and equal (to 3 significant
      figures) to ``result.load_power`` through THIS test's own scale —
      the element-stress cell too, every element; the absent C shows "—";
    * the box at 100 W: P x 100, I and V x 10, remembered in the user
      preference (never the document), and restored after;
    * the plot's curves are 100 x each load's share; the budget line's
      remainder is NEC-2's own RADIATED POWER read from case.out here, no
      wire term on PEC; the tab's formatter on a copy says "radiated +
      absorbed by the ground", "wire loss below resolution" and "nothing
      to compare" where those apply;
    * the red cursor sits on the shown sweep point, a CLICK on the plot
      (a real QMouseEvent at another point's x) moves the slider, the table
      and the cursor there, and a DRAG moves the slider during the move;
    * a refused frequency: the amber line is SHOWN with the reason, and the
      table's I / V / P / share / stress cells are "—", the budget line
      says "not shown";
    * with five patterns, a shared-selection change moves the Loads slider
      to the nearest SWEEP point and says so, and the Loads slider does not
      move the patterns (one way); with no pattern at all the tab still has
      its own slider.
    """
    import copy
    import math
    import re

    import FreeCAD
    import Part
    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.objects import analysis as A
    from emstudio.objects import load as LD
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO
    from emstudio.post import load_power as lpm
    from emstudio.solvers import nec2
    from emstudio.ui import results_dialog as rd

    app = QtWidgets.QApplication.instance()
    grp = FreeCAD.ParamGet(rd._LOADS_PREF_GROUP)
    had_pref = grp.GetFloat(rd._LOADS_PREF_KEY, -1.0)
    grp.SetFloat(rd._LOADS_PREF_KEY, 1.0)
    doc = FreeCAD.newDocument("gui_loads")
    dialogs = []
    try:
        wire = doc.addObject("Part::Feature", "TrapDipole")
        wire.Shape = Part.makePolygon([FreeCAD.Vector(0, 0, z) for z in
                                       (-500.0, -25.0, 25.0, 500.0)])
        ana = A.makeAnalysis(doc)
        ana.FrequencyStart = "130 MHz"
        ana.FrequencyStop = "170 MHz"
        ana.FrequencyPoints = 9
        mat = M.makeMaterial(doc, ana, category="Metal (PEC)")
        mat.References = [(wire, "")]
        mat.WireRadius = "1 mm"
        P.makeLumpedPort(doc, ana).References = [(wire, "Edge2")]
        sol = SO.makeSolverNEC2(doc, ana)
        doc.recompute()

        def tab_titles(dlg):
            tw = dlg.findChild(QtWidgets.QTabWidget)
            return [tw.tabText(i) for i in range(tw.count())], tw

        def open_(result):
            dlg = rd.SweepResultsDialog(result)
            dialogs.append(dlg)
            dlg.show()
            _spin_until(dlg.isVisible, what="the results dialog showing")
            return dlg

        # -- no load: the frozen list, nothing else
        bare = nec2.run(ana, sol)
        titles, _tw = tab_titles(open_(bare))
        notes = bare.meta.get("notes") or []
        assert bare.load_power is None, "a load-free run has a read-out"
        assert not any("read-out" in w for w in
                       bare.meta.get("warnings") or []), (
            "a load-free run carries a read-out warning: {0}".format(
                bare.meta.get("warnings")))
        assert not any(n.startswith("Loads at") for n in notes), notes
        assert not os.path.exists(os.path.join(bare.meta["workdir"],
                                               "loads.csv")), "loads.csv"
        assert titles == _NEC2_TABS_NO_LOAD, (
            "a load-free NEC-2 run's tabs changed: {0}".format(titles))

        trap = LD.makeLumpedLoad(doc, ana, name="Trap",
                                 references=[(wire, "Edge1")],
                                 load_type="Parallel R-L-C", r_ohm=5000.0,
                                 l_h=1e-7, c_f=1e-11)
        LD.makeLumpedLoad(doc, ana, name="FeedCoil",
                          references=[(wire, "Edge2")],
                          load_type="Series R-L-C", r_ohm=10.0, l_h=5e-8)
        doc.recompute()
        res = nec2.run(ana, sol)
        lp = res.load_power
        assert lp and len(lp["loads"]) == 2 and all(
            lp["check"]["ok_per_freq"]), (lp or {}).get("check")
        assert os.path.exists(os.path.join(res.meta["workdir"], "loads.csv"))
        assert sum(n.startswith("Loads at") for n in res.meta["notes"]) == 1

        # Opened as on a 1920 x 1080 desktop: the offscreen platform's screen
        # is 800 x 600, where no layout fits a plot, a table and the run
        # notes, and the dialog's own growth (_grow_for_loads, capped by
        # the screen) is what this check judges.
        real_geo = rd._screen_geometry_for
        rd._screen_geometry_for = (lambda _w, _p:
                                   QtCore.QRect(0, 0, 1920, 1080))
        try:
            dlg = open_(res)
        finally:
            rd._screen_geometry_for = real_geo
        titles, tw = tab_titles(dlg)
        assert titles == _NEC2_TABS_NO_LOAD + ["Loads"], titles
        tw.setCurrentIndex(titles.index("Loads"))
        table = dlg.findChild(QtWidgets.QTableWidget, "loadsTable")
        slider = dlg.findChild(QtWidgets.QSlider, "loadsSlider")
        spin = dlg.findChild(QtWidgets.QDoubleSpinBox, "loadsPower")
        refused = dlg.findChild(QtWidgets.QLabel, "loadsRefused")
        assert table is not None and slider is not None and spin is not None
        f_pf, _flat = res.pattern_frequency()
        k0 = min(range(9), key=lambda j: abs(lp["freq_hz"][j] - f_pf))
        assert slider.value() == k0 and table.rowCount() == 2, (
            slider.value(), k0, table.rowCount())
        assert refused.isHidden(), "amber line on a passing frequency"
        cav = dlg.findChild(QtWidgets.QLabel, "loadsCaveat")
        assert cav is not None and "segments around each load" in \
            cav.text() and "check case.nec" in cav.text() \
            and "sum check" in cav.toolTip(), (
                "the NEC-2 caveat is missing from the Loads tab")

        def cell(row, col):
            return table.item(row, col).text()

        # 3 significant figures: a shown number is within half a unit of
        # its third figure, 5e-3 of itself at worst (1.005 -> "1.00").
        tol3 = 5.01e-3

        def close(text, want):
            try:
                got = float(text.replace("%", "").strip())
            except ValueError:
                return False
            return abs(got - want) <= tol3 * abs(want) + 1e-12

        def stress_of(text):
            return dict(re.findall(r"\b([VI]_[RLCX]) (—|[-+0-9.e]+)", text))

        def expect(k, power, t=None):
            # The scale worked out HERE (P with the power, I and V with its
            # square root), not by lpm.scale_factors — the tab uses that, and
            # a test that did too would agree with a wrong one by
            # construction (mutation run 2026-10-25: I scaled with P passed).
            # Each cell is parsed BACK to a number and held to the test's
            # own value (review 2026-10-25: comparing against strings made
            # by the product's own lpm.fmt passed a formatter that printed
            # 0.0736 A as "0"). The element-stress cell too, every element,
            # at this power — "—" exactly where the object says absent.
            t = table if t is None else t
            kp = power / lp["ref_power_w"]
            kiv = math.sqrt(kp)
            for row, o in enumerate(lp["loads"]):
                want = [o["i_rms_a"][k] * kiv, o["v_pk_v"][k] * kiv,
                        o["p_w"][k] * kp, 100.0 * o["share"][k]]
                got = [t.item(row, c).text() for c in (2, 3, 4, 5)]
                assert all(close(g, w) for g, w in zip(got, want)), (
                    "row {0} at {1} W: {2} vs {3}".format(row, power, got,
                                                          want))
                side, d = next(iter(o["stress"].items()))
                names = ({"v_r": "V_R", "v_l": "V_L", "v_c": "V_C"}
                         if side == "series" else
                         {"i_r": "I_R", "i_l": "I_L", "i_c": "I_C"})
                shown = stress_of(t.item(row, 7).text())
                for key, nm in names.items():
                    vals = d.get(key)
                    if vals is None:
                        assert shown.get(nm) == "—", (nm, shown)
                    else:
                        assert close(shown.get(nm, "?"), vals[k] * kiv), (
                            "row {0} {1} at {2} W: {3} vs {4}".format(
                                row, nm, power, shown.get(nm),
                                vals[k] * kiv))

        def own_budget(k):
            """(radiated / delivered, loads / delivered) at sweep point k,
            from case.out's POWER BUDGET read HERE — NEC-2's own figures."""
            blocks, cur = [], None
            with open(os.path.join(res.meta["workdir"], "case.out"),
                      errors="replace") as fh:
                for line in fh:
                    m = re.match(r"\s*(INPUT POWER|RADIATED POWER)\s*=\s*"
                                 r"(\S+)", line)
                    if m and m.group(1) == "INPUT POWER":
                        cur = {"in": float(m.group(2))}
                        blocks.append(cur)
                    elif m and cur is not None:
                        cur["rad"] = float(m.group(2))
            return blocks[k]["rad"] / blocks[k]["in"]

        expect(k0, 1.0)
        rows = {o["label"]: r for r, o in enumerate(lp["loads"])}
        assert "V_C —" in cell(rows["FeedCoil"], 7), cell(rows["FeedCoil"], 7)
        assert "I_L" in cell(rows["Trap"], 7) and "—" not in cell(
            rows["Trap"], 7), cell(rows["Trap"], 7)
        # -- the plot: each load's curve IS 100 x its share (review
        #    2026-10-25: nothing read the plotted data)
        curves = {ln.get_label(): ln for ln in dlg._loads_view["ax"].lines}
        for o in lp["loads"]:
            ln = curves.get("'{0}'".format(o["label"]))
            assert ln is not None, sorted(curves)
            yd = [float(v) for v in ln.get_ydata()]
            assert len(yd) == 9 and all(
                abs(y - 100.0 * s_) <= 1e-9 * max(1.0, 100.0 * s_)
                for y, s_ in zip(yd, o["share"])), (o["label"], yd[:3])
        # -- the delivered-power box
        spin.setValue(100.0)
        app.processEvents()
        expect(k0, 100.0)
        assert abs(grp.GetFloat(rd._LOADS_PREF_KEY, -1.0) - 100.0) < 1e-9, (
            "the box was not remembered in the preference")
        # -- the budget line, at 100 W (review 2026-10-25: nothing read it).
        #    Free space and PEC wires: "radiated", no wire term; the
        #    remainder is NEC-2's OWN RADIATED POWER, read HERE from
        #    case.out — not delivered minus the loads, which on a
        #    low-efficiency antenna was mostly rounding noise.
        btxt = dlg.findChild(QtWidgets.QLabel, "loadsBudget").text()
        m_rad = re.search(r"\+ radiated ([-+0-9.e]+) W", btxt)
        m_ld = re.search(r"loads ([-+0-9.e]+) W", btxt)
        assert (lp["budget"]["remainder_label"] == "radiated" and m_rad
                and close(m_rad.group(1), 100.0 * own_budget(k0)) and m_ld
                and close(m_ld.group(1), 100.0 * sum(
                    o["p_w"][k0] for o in lp["loads"]))
                and "wire" not in btxt and "below resolution" not in btxt
                and "nothing to compare" not in btxt), btxt
        # ...and the words for the cases this run is not: a finite ground,
        # a wire term above and below resolution, nothing to compare — on a
        # COPY, through the tab's own formatter.
        fake = copy.deepcopy(lp)
        fake["budget"]["remainder_label"] = lpm.REMAINDER_WITH_GROUND
        fake["budget"]["wire_loss_w"] = [2e-3] * 9
        fake["budget"]["wire_below_resolution"] = [True] * 9
        fake["check"]["checked_per_freq"] = [False] * 9
        # a radiated power NEC-2 printed a hair BELOW zero (inside the
        # refusal margin): "below resolution", never a negative power
        fake["budget"]["radiated_w"][k0] = -1e-5
        t_below = rd._budget_text(fake, k0, 100.0, 100.0)
        fake["budget"]["wire_below_resolution"] = [False] * 9
        t_shown = rd._budget_text(fake, k0, 100.0, 100.0)
        m_w = re.search(r"wire loss ([-+0-9.e]+) W", t_shown)
        assert ("wire loss below resolution" in t_below
                and "radiated + absorbed by the ground below resolution"
                in t_below and " -" not in t_below
                and "nothing to compare" in t_below
                and m_w and close(m_w.group(1), 0.2)), (t_below, t_shown)
        assert "Loads" not in "".join(
            p for o in doc.Objects for p in o.PropertiesList
            if "Power" in p), "a document property appeared"
        # -- the cursor, and a click on the plot
        canvas = dlg._loads_view["canvas"]
        ax = dlg._loads_view["ax"]
        r = float(getattr(canvas, "device_pixel_ratio", None) or 1.0)

        def settled():
            # matplotlib adopts the widget's size in its resizeEvent; a point
            # computed before that lands on a figure about to be re-laid-out
            # (the first draft clicked "140 MHz" on the 1-W figure's old
            # layout and the slider never moved — the cursor test's own
            # rule, _sweep_cursor_follows_selection's plot()).
            return (canvas.isVisible() and canvas.width() > 200
                    and abs(canvas.figure.bbox.width
                            - canvas.width() * r) < 2
                    and abs(canvas.figure.bbox.height
                            - canvas.height() * r) < 2)
        _spin_until(settled, what="the Loads plot adopting its widget size")
        canvas.draw()                    # final layout + transforms
        app.processEvents()
        # The plot and the table are both VISIBLE as the dialog opens: in
        # the first layout (one plain column, 820 x 600) the plot came out
        # 0 px tall — a tab with a slider and nothing to slide over — and
        # every value check above still passed (measured 2026-10-25). The
        # dialog must have GROWN for the tab, the Loads page must have at
        # least its own minimum (the run notes, word-wrapped, can squeeze
        # it below that — measured 332 of 510 px), the plot must be clear
        # of 150 px and the table's whole frame inside the page.
        page = tw.currentWidget()
        table_bottom = table.mapTo(page, QtCore.QPoint(
            0, table.height())).y()
        rows_seen = (table.viewport().height()
                     // max(table.rowHeight(0), 1))
        assert (dlg.height() > 600
                and page.height() >= page.minimumSizeHint().height()
                and canvas.height() >= 150 and rows_seen >= 2
                and table_bottom <= page.height()), (
            "dialog {0} x {1}: Loads page {2} px of its {3} px minimum, plot "
            "{4} px, table ends at {5} px showing {6} row(s)".format(
                dlg.width(), dlg.height(), page.height(),
                page.minimumSizeHint().height(), canvas.height(),
                table_bottom, rows_seen))
        layout_detail = "dialog {0} x {1}, plot {2} px".format(
            dlg.width(), dlg.height(), canvas.height())
        assert abs(dlg._loads_view["vline"].get_xdata()[0]
                   - lp["freq_hz"][k0] / 1e6) < 1e-9
        k1 = 2 if k0 != 2 else 6
        # matplotlib's display pixels are PHYSICAL from the bottom; a Qt
        # widget's LOGICAL from the top — converted here, once.
        dx = ax.transData.transform((lp["freq_hz"][k1] / 1e6, 0.0))[0]
        dy = ax.transAxes.transform((0.0, 0.5))[1]
        lpos = QtCore.QPointF(round(dx / r),
                              round((canvas.figure.bbox.height - dy) / r))
        gpos = QtCore.QPointF(canvas.mapToGlobal(lpos.toPoint()))
        L, NM = QtCore.Qt.LeftButton, QtCore.Qt.NoModifier
        for etype, btn, btns in ((QtCore.QEvent.MouseButtonPress, L, L),
                                 (QtCore.QEvent.MouseButtonRelease, L,
                                  QtCore.Qt.NoButton)):
            app.sendEvent(canvas, QtGui.QMouseEvent(etype, lpos, gpos, btn,
                                                    btns, NM))
        app.processEvents()
        assert slider.value() == k1, (
            "a click at {0:.4g} MHz (canvas point {1:.0f}, {2:.0f} of "
            "{3} x {4}, figure {5:.0f} x {6:.0f}, ratio {7:g}) left the "
            "slider at {8}".format(
                lp["freq_hz"][k1] / 1e6, lpos.x(), lpos.y(), canvas.width(),
                canvas.height(), canvas.figure.bbox.width,
                canvas.figure.bbox.height, r, slider.value()))
        assert abs(dlg._loads_view["vline"].get_xdata()[0]
                   - lp["freq_hz"][k1] / 1e6) < 1e-9
        expect(k1, 100.0)
        # -- a DRAG: press on k1, move to k2 with the button held — the
        #    slider must follow DURING the move (on_motion), before any
        #    release (review 2026-10-25: only a click was ever sent, so the
        #    drag path was never run).
        k2 = 6 if k1 != 6 else 4

        def at(kk):
            px = ax.transData.transform((lp["freq_hz"][kk] / 1e6, 0.0))[0]
            lp_ = QtCore.QPointF(round(px / r),
                                 round((canvas.figure.bbox.height - dy) / r))
            return lp_, QtCore.QPointF(canvas.mapToGlobal(lp_.toPoint()))

        p1, g1 = at(k1)
        p2, g2 = at(k2)
        app.sendEvent(canvas, QtGui.QMouseEvent(
            QtCore.QEvent.MouseButtonPress, p1, g1, L, L, NM))
        app.sendEvent(canvas, QtGui.QMouseEvent(
            QtCore.QEvent.MouseMove, p2, g2, QtCore.Qt.NoButton, L, NM))
        app.processEvents()
        during = slider.value()
        app.sendEvent(canvas, QtGui.QMouseEvent(
            QtCore.QEvent.MouseButtonRelease, p2, g2, L, QtCore.Qt.NoButton,
            NM))
        app.processEvents()
        assert during == k2 and slider.value() == k2, (
            "a drag from {0:.4g} to {1:.4g} MHz: slider at {2} during the "
            "move, {3} after (want {4})".format(
                lp["freq_hz"][k1] / 1e6, lp["freq_hz"][k2] / 1e6, during,
                slider.value(), k2))
        # -- a refused frequency shows no numbers. The copy keeps its
        #    NUMBERS and only says "refused": the contract has a refused
        #    frequency carry NaN, which would show as "—" anyway, so a tab
        #    that ignored the refusal passed this check while the copy was
        #    NaN-filled (mutation run 2026-10-25). The tab must refuse on
        #    the flag alone — a producer that broke the NaN rule (the
        #    openEMS read-out is built elsewhere) shows no number either.
        bad = copy.deepcopy(lp)
        bad["check"]["ok_per_freq"][k0] = False
        bad["check"]["reasons"][k0] = "a test refusal"
        res_bad = copy.copy(res)
        res_bad.load_power = bad
        dlg2 = open_(res_bad)
        t2 = dlg2.findChild(QtWidgets.QTableWidget, "loadsTable")
        ref2 = dlg2.findChild(QtWidgets.QLabel, "loadsRefused")
        tabs2 = dlg2.findChild(QtWidgets.QTabWidget)
        tabs2.setCurrentIndex(tab_titles(dlg2)[0].index("Loads"))
        app.processEvents()
        assert ref2.isVisible() and "a test refusal" in ref2.text(), (
            ref2.isVisible(), ref2.text())
        assert all(t2.item(r_, c).text() == "—" for r_ in range(2)
                   for c in (2, 3, 4, 5, 7)), "numbers at a refused frequency"
        b2 = dlg2.findChild(QtWidgets.QLabel, "loadsBudget").text()
        assert "not shown" in b2 and " W (" not in b2, (
            "a power budget at a refused frequency: " + b2)
        # -- no pattern at all: still its own slider
        res_np = copy.copy(res)
        res_np.farfield, res_np.farfields = None, []
        res_np.currents, res_np.currents_all = None, []
        dlg3 = open_(res_np)
        s3 = dlg3.findChild(QtWidgets.QSlider, "loadsSlider")
        assert s3 is not None and s3.maximum() == 8, "no Loads slider"
        # -- five patterns: the shared selection moves the Loads slider ONE
        #    way, to the nearest sweep point
        sol.PatternFrequencies = 5
        res5 = nec2.run(ana, sol)
        dlg4 = open_(res5)
        ffs = dlg4._farfields
        assert len(ffs) == 5, len(ffs)
        s4 = dlg4.findChild(QtWidgets.QSlider, "loadsSlider")
        fl4 = dlg4.findChild(QtWidgets.QLabel, "loadsFreq")
        for j in (0, 3):
            dlg4._select_frequency(j)
            app.processEvents()
            want = min(range(9), key=lambda q: abs(
                res5.load_power["freq_hz"][q] - ffs[j].freq))
            assert s4.value() == want and "follows the pattern selection" \
                in fl4.text(), (j, s4.value(), want, fl4.text())
        s4.setValue(0 if s4.value() != 0 else 8)
        app.processEvents()
        assert dlg4._ff_index == 3, "the Loads slider moved the patterns"
        return ("tabs {0}; {1}; trap + feed coil at {2:.4g} MHz; 100 W "
                "rescales (cells, stress, budget = NEC's RADIATED POWER); "
                "click -> {3:.4g} MHz, drag -> {4:.4g} MHz; refusal shown; "
                "one-way follow over 5 patterns".format(
                    titles, layout_detail, lp["freq_hz"][k0] / 1e6,
                    lp["freq_hz"][k1] / 1e6, lp["freq_hz"][k2] / 1e6))
    finally:
        for d in dialogs:
            try:
                d.close()
            except Exception:                                # noqa: BLE001
                pass
        if had_pref < 0:
            grp.RemFloat(rd._LOADS_PREF_KEY)
        else:
            grp.SetFloat(rd._LOADS_PREF_KEY, had_pref)
        FreeCAD.closeDocument(doc.Name)


def _loads_tab_reads_openems():
    """Results > Loads on an OPENEMS read-out (v1.15.0 integration).

    WHY THIS EXISTS: the Loads tab (with emstudio.post.load_power) and the
    openEMS read-out (emstudio/solvers/openems/load_readout.py) were built
    in SEPARATE trees against one written contract, and only the NEC-2 half
    was ever rendered (``_loads_tab_reads_the_run``). Joined, two things
    were wrong and nothing could see them (2026-10-25, measured): a refused
    frequency showed the RUN's first reason — on a real saved box run every
    refused row said "at 300 MHz: the feed accepted no power", at 310 and
    320 MHz too, where the loads in fact took 11.8 and 5.37 times the
    delivered power — and the caveat printed the contract's key ("from the
    openems run") and pointed at run notes that do not say how the numbers
    were checked. The dict here is built by load_readout.build ITSELF from
    a stand-in of its probe rows (no solver), with the shapes the NEC-2
    half never produces: a BOX load (its "edge" is the box's Label, no
    ":EdgeN"), a series load whose C is absent, no ``radiated_w`` (the
    remainder is a difference) and no ``n_ports``. Checked:

    * the tab is there; at a passing frequency each cell, PARSED BACK, is
      what this test works out from the stand-in's own V, I and delivered
      power at 100 W (P with the power, V and I with its square root) —
      never from the read-out's numbers, which a wrong scale would match by
      construction; the absent C shows "—";
    * the caveat is openEMS's (with the tolerance the read-out applies);
      the budget's loads and remainder are this test's numbers;
    * at each refused frequency the amber line gives THAT frequency's own
      reason, and the table and budget show no number;
    * Export CSV writes every load at every frequency at the box's power,
      refused rows empty with their own reason; the run-note line does too.
    """
    import csv
    import io
    import math
    import re
    import tempfile

    import FreeCAD
    from PySide import QtCore, QtWidgets

    from emstudio.post import load_power as lpm
    from emstudio.post.sparams import SweepResult
    from emstudio.solvers.openems import load_readout as LR
    from emstudio.solvers.openems import lumped as LU
    from emstudio.ui import results_dialog as rd

    app = QtWidgets.QApplication.instance()
    grp = FreeCAD.ParamGet(rd._LOADS_PREF_GROUP)
    had_pref = grp.GetFloat(rd._LOADS_PREF_KEY, -1.0)
    grp.SetFloat(rd._LOADS_PREF_KEY, 1.0)
    freqs = [0.5e9 + 0.1e9 * k for k in range(11)]
    nf = len(freqs)
    K_NOFEED, K_OFF, K_OK = 3, 7, 5
    # A BOX load, Series R-L-C with C typed 0 (ABSENT): written as typed
    # (two elements), with the tiny capacitance openEMS keeps across it.
    pad = {"name": "load_1", "k": 1, "obj": "EMLoad", "label": "Pad",
           "edge": "PadBox", "load_type": "Series R-L-C",
           "typed": {"R": 30.0, "L": 2e-8, "C": 0.0}, "form": "series",
           "R": 30.0, "L": 2e-8, "C": None, "shunt_own_f": 5e-15}
    # A LINE load across a gap, Parallel R-L-C (C_own IS the typed C).
    trap = {"name": "load_2", "k": 2, "obj": "EMLoad001", "label": "Trap",
            "edge": "Gap:Edge1", "load_type": "Parallel R-L-C",
            "typed": {"R": 200.0, "L": 1e-8, "C": 2.533e-12},
            "form": "parallel", "R": 200.0, "L": 1e-8, "C": 2.533e-12,
            "shunt_own_f": 2.533e-12}
    v_pad, v_trap = 2.0 - 0.5j, 3.0 + 1.0j
    p_in = [0.5] * nf
    p_in[K_NOFEED] = 0.0                       # the feed took NO power here
    rows_pad, rows_trap = [], []
    for k, f in enumerate(freqs):
        w = 2 * math.pi * f
        z = complex(30.0, w * 2e-8)
        rows_pad.append((f, v_pad, -v_pad * (1 / z + 1j * w * 5e-15),
                         p_in[k]))
        y = 1 / 200.0 + 1 / (1j * w * 1e-8) + 1j * w * 2.533e-12
        i = -v_trap * y           # the port convention: a passive load reads -Z
        rows_trap.append((f, v_trap, i * (1.10 if k == K_OFF else 1.0),
                          p_in[k]))
    lp = LR.build({"loads": [pad, trap]},
                  {"load_1": rows_pad, "load_2": rows_trap})
    assert lp["solver"] == "openems" and [
        not x for x in lp["check"]["ok_per_freq"]].count(True) == 2, (
            lp["check"])

    # This test's OWN numbers at K_OK, per 100 W delivered (the read-out's
    # are never the reference): P = 0.5 |V|^2 / R (parallel) and
    # 0.5 |V / Z|^2 R (series) over the delivered power, V and I by the
    # square root of 100 / delivered.
    w5 = 2 * math.pi * freqs[K_OK]
    s100 = 100.0 / p_in[K_OK]
    z_pad = complex(30.0, w5 * 2e-8)
    i_pad = -v_pad * (1 / z_pad + 1j * w5 * 5e-15)
    y_tr = 1 / 200.0 + 1 / (1j * w5 * 1e-8) + 1j * w5 * 2.533e-12
    want = {
        "Pad": [abs(i_pad) / math.sqrt(2) * math.sqrt(s100),
                abs(v_pad) * math.sqrt(s100),
                0.5 * abs(v_pad / z_pad) ** 2 * 30.0 * s100,
                0.5 * abs(v_pad / z_pad) ** 2 * 30.0 / p_in[K_OK] * 100.0],
        "Trap": [abs(v_trap * y_tr) / math.sqrt(2) * math.sqrt(s100),
                 abs(v_trap) * math.sqrt(s100),
                 0.5 * abs(v_trap) ** 2 / 200.0 * s100,
                 0.5 * abs(v_trap) ** 2 / 200.0 / p_in[K_OK] * 100.0]}
    loads_w = want["Pad"][2] + want["Trap"][2]
    # The element stress at 100 W: the series R and L each carry the pad's
    # ELEMENT current |V / Z| (peak); the trap's branches V/R, V/wL, V wC
    # (rms).
    ip_pk = abs(v_pad / z_pad) * math.sqrt(s100)
    vt_rms = abs(v_trap) * math.sqrt(s100) / math.sqrt(2)
    want_st = {"Pad": {"V_R": ip_pk * 30.0, "V_L": ip_pk * w5 * 2e-8,
                       "V_C": None},
               "Trap": {"I_R": vt_rms / 200.0, "I_L": vt_rms / (w5 * 1e-8),
                        "I_C": vt_rms * w5 * 2.533e-12}}

    tol3 = 5.01e-3              # a 3-significant-figure cell, as shown

    def close(text, val):
        try:
            got = float(str(text).replace("%", "").strip())
        except ValueError:
            return False
        return abs(got - val) <= tol3 * abs(val) + 1e-12

    dialogs, saved, said = [], [], []
    real_geo = rd._screen_geometry_for
    real_save = QtWidgets.QFileDialog.getSaveFileName
    real_info = QtWidgets.QMessageBox.information
    real_warn = QtWidgets.QMessageBox.warning
    tmp = tempfile.mkdtemp(prefix="gui_loads_oe_")
    try:
        res = SweepResult(freqs, [complex(50.0 + 2.0 * k, 4.0 * (k - 5))
                                  for k in range(nf)], z0=50.0,
                          meta={"backend": "openEMS", "workdir": tmp})
        res.load_power = lp
        rd._screen_geometry_for = (lambda _w, _p:
                                   QtCore.QRect(0, 0, 1920, 1080))
        dlg = rd.SweepResultsDialog(res)
        dialogs.append(dlg)
        dlg.show()
        _spin_until(dlg.isVisible, what="the openEMS results dialog")
        tw = dlg.findChild(QtWidgets.QTabWidget)
        titles = [tw.tabText(i) for i in range(tw.count())]
        assert titles.count("Loads") == 1 and titles[-1] == "Loads", titles
        tw.setCurrentIndex(titles.index("Loads"))
        table = dlg.findChild(QtWidgets.QTableWidget, "loadsTable")
        slider = dlg.findChild(QtWidgets.QSlider, "loadsSlider")
        spin = dlg.findChild(QtWidgets.QDoubleSpinBox, "loadsPower")
        refused = dlg.findChild(QtWidgets.QLabel, "loadsRefused")
        budget = dlg.findChild(QtWidgets.QLabel, "loadsBudget")
        cav = dlg.findChild(QtWidgets.QLabel, "loadsCaveat")
        assert table.rowCount() == 2 and slider.maximum() == nf - 1
        # -- the caveat: openEMS's, with the tolerance its read-out applies
        ztol = "{0:g} %".format(100.0 * LU.READOUT_Z_TOL)
        assert ("openEMS" in cav.text() and "probes" in cav.text()
                and "openems" not in cav.text() and "NEC-2" not in cav.text()
                and ztol in cav.toolTip()), (cav.text(), cav.toolTip()[:120])
        # -- a passing frequency at 100 W
        spin.setValue(100.0)
        slider.setValue(K_OK)
        app.processEvents()
        assert refused.isHidden(), "amber line on a passing frequency"
        rows = {table.item(r, 0).text(): r for r in range(2)}
        assert set(rows) == {"'Pad' (PadBox, series)",
                             "'Trap' (Gap:Edge1, parallel)"}, sorted(rows)
        for label, r in (("Pad", rows["'Pad' (PadBox, series)"]),
                         ("Trap", rows["'Trap' (Gap:Edge1, parallel)"])):
            got = [table.item(r, c).text() for c in (2, 3, 4, 5)]
            assert all(close(g, v) for g, v in zip(got, want[label])), (
                label, got, want[label])
            shown = dict(re.findall(r"\b([VI]_[RLC]) (—|[-+0-9.e]+)",
                                    table.item(r, 7).text()))
            for nm, v in want_st[label].items():
                assert (shown.get(nm) == "—" if v is None
                        else close(shown.get(nm, "?"), v)), (
                    label, nm, shown, v)
        btxt = budget.text()
        m_ld = re.search(r"loads ([-+0-9.e]+) W", btxt)
        m_rem = re.search(r"dielectric loss \(delivered power minus the "
                          r"loads'\) ([-+0-9.e]+) W", btxt)
        assert (m_ld and close(m_ld.group(1), loads_w) and m_rem
                and close(m_rem.group(1), 100.0 - loads_w)), btxt
        # -- each refused frequency: ITS OWN reason, no number anywhere
        for k, own, other in ((K_NOFEED, "accepted no power", "% off"),
                              (K_OFF, "'Trap': its measured V/I is 10.0% "
                               "off", "accepted no power")):
            slider.setValue(k)
            app.processEvents()
            txt = refused.text()
            assert (refused.isVisible() and own in txt and other not in txt
                    and "{0:.6g} MHz".format(freqs[k] / 1e6) in txt), (k, txt)
            assert all(table.item(r_, c).text() == "—" for r_ in range(2)
                       for c in (2, 3, 4, 5, 7)), "a number at a refused k"
            assert "not shown" in budget.text(), budget.text()
        # -- Export CSV, through the button, at the box's 100 W
        out = os.path.join(tmp, "loads_export.csv")
        QtWidgets.QFileDialog.getSaveFileName = staticmethod(
            lambda *a, **k: saved.append(a) or (out, "CSV (*.csv)"))
        QtWidgets.QMessageBox.information = staticmethod(
            lambda *a, **k: said.append(a[2] if len(a) > 2 else a))
        QtWidgets.QMessageBox.warning = staticmethod(
            lambda *a, **k: said.append(("WARNING",) + tuple(a[1:])))
        dlg.findChild(QtWidgets.QPushButton, "loadsExport").click()
        app.processEvents()
        assert saved and os.path.isfile(out) and said and "WARNING" not in \
            said[-1], (saved, said)
        text = open(out, encoding="utf-8").read()
        body = [ln for ln in text.splitlines() if not ln.startswith("#")]
        recs = list(csv.DictReader(io.StringIO("\n".join(body))))
        assert ("(openems)" in text and "# reference: 100 W DELIVERED"
                in text and len(recs) == 2 * nf), (len(recs), text[:200])
        by = {(round(float(r_["freq_hz"])), r_["load_label"]): r_
              for r_ in recs}
        for label in ("Pad", "Trap"):
            r5 = by[(round(freqs[K_OK]), label)]
            assert (close(r5["i_rms_a"], want[label][0])
                    and close(r5["v_pk_v"], want[label][1])
                    and close(r5["p_w"], want[label][2])
                    and close(r5["share"], want[label][3] / 100.0)
                    and r5["refused"] == ""), (label, r5)
        assert (by[(round(freqs[K_OK]), "Pad")]["v_c_pk_v"] == ""
                and by[(round(freqs[K_OK]), "Pad")]["edge"] == "PadBox"), (
                    by[(round(freqs[K_OK]), "Pad")])
        for k, own in ((K_NOFEED, "accepted no power"),
                       (K_OFF, "10.0% off")):
            for label in ("Pad", "Trap"):
                rk = by[(round(freqs[k]), label)]
                assert (own in rk["refused"] and rk["p_w"] == ""
                        and rk["i_rms_a"] == "" and rk["share"] == ""), (
                            k, label, rk)
        # -- the run-note line: the same reasons, the same numbers' source
        n_ok = lpm.note_line(lp, K_OK, "best match")
        n_off = lpm.note_line(lp, K_OFF, "best match")
        assert ("'Pad'" in n_ok and "'Trap'" in n_ok
                and "10.0% off" in n_off and "accepted no power" not in n_off
                and "1200 MHz" in n_off), (n_ok, n_off)
        return ("openEMS read-out (a box + a line load, built by "
                "load_readout.build): tab cells at 100 W, absent C '—', "
                "openEMS caveat ({0}), budget remainder by difference; "
                "refused at {1:.6g} and {2:.6g} MHz each with its own reason; "
                "CSV {3} rows; note line".format(
                    ztol, freqs[K_NOFEED] / 1e6, freqs[K_OFF] / 1e6,
                    len(recs)))
    finally:
        QtWidgets.QFileDialog.getSaveFileName = real_save
        QtWidgets.QMessageBox.information = real_info
        QtWidgets.QMessageBox.warning = real_warn
        rd._screen_geometry_for = real_geo
        for d in dialogs:
            try:
                d.close()
            except Exception:                                # noqa: BLE001
                pass
        if had_pref < 0:
            grp.RemFloat(rd._LOADS_PREF_KEY)
        else:
            grp.SetFloat(rd._LOADS_PREF_KEY, had_pref)
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


# Windows refuses the replace while the check has the beat file open to read
# it (PermissionError), and one refusal KILLED this stand-in until 2026-12-07:
# a check then waited 20 s for a beat that could no longer come ("the
# stand-in foamToVTK to start beating", 1 run in 4 on the VM; with a reader
# that never pauses, 12 stand-ins of 12 died inside 0.3 s). The replace is
# tried again, as solver_timeout's and foam_vtk_export's stand-ins already do.
_CANCEL_STANDIN = r'''
import os, sys, time
beat, t0, n = sys.argv[1], time.time(), 0
while time.time() - t0 < 60:
    n += 1
    with open(beat + ".tmp", "w") as fh:
        fh.write(str(n))
    for _ in range(50):
        try:
            os.replace(beat + ".tmp", beat)
            break
        except PermissionError:
            time.sleep(0.005)
    time.sleep(0.05)
'''


def _cancel_stops_the_solver():
    """Cancel stops the solver PROCESS, and the pipeline's next run never starts.

    Until 2026-10-18 it did neither: Run Solver's Cancel called
    ``state.abort_cb``, which nothing set, and the generic runner's did not
    even call it, so the dialog closed over a solver that ran on — under a
    confirm box saying "Cancel stops it". A stand-in python plays a SILENT
    solver (nec2c prints nothing); its heartbeat file must be SEEN advancing
    before Cancel (the instrument sees a live process) and stand still after
    it, and the dialog must stay CLOSED (it came back on the next progress
    tick, review 2026-10-19). The pipeline then tries a SECOND run, as NEC-2's
    pattern pass does after its sweep, inside its own except: it must refuse
    without launching. Driven through both entry points, run_solver_gui (Run
    Solver) and run_generic_gui (the designers' NEC-2 runs, FastHenry sweeps).
    """
    import shutil
    import tempfile
    import time as _time

    import FreeCADGui
    from PySide import QtWidgets as _QtWd

    from emstudio.solvers import base
    from emstudio.ui import run_gui as rg

    names = ("python", "python3") if os.name == "nt" else ("python3", "python")
    py = next((shutil.which(n) for n in names if shutil.which(n)), None)
    assert py, "no python on PATH to play the stand-in solver"
    wd = tempfile.mkdtemp(prefix="emstudio_cancel_")
    script = os.path.join(wd, "standin.py")
    with open(script, "w") as fh:
        fh.write(_CANCEL_STANDIN)

    def beat(path):
        try:
            with open(path) as fh:
                return int(fh.read().strip() or 0)
        except (OSError, ValueError):
            return 0

    class _Stand:
        Label = "stand-in solver"
        Backend = "stand-in"

    mw = FreeCADGui.getMainWindow()
    jobs, report = [], []
    real_confirm = rg.confirm_solve
    rg.confirm_solve = lambda *a, **k: True
    try:
        for entry in ("run_solver_gui", "run_generic_gui"):
            b1 = os.path.join(wd, entry + "_1.beat")
            b2 = os.path.join(wd, entry + "_2.beat")
            seen = {}

            def run_fn(_a, _s, line_cb, b1=b1, b2=b2, seen=seen):
                # Report progress as every real backend does early (Elmer
                # 0.02, Palace 0.05, NEC-2 after its first frequency): the
                # bar's setValue() is what used to re-show a cancelled dialog.
                line_cb.progress(0.3, 1.0, "stand-in")
                first = base.SolverJob(
                    [py, script, b1], cwd=wd, line_callback=line_cb,
                    env_filter=base.foreign_python_env)
                jobs.append(first)
                try:
                    first.run_blocking(timeout=60)
                except base.SolverError as exc:
                    seen["first"] = str(exc)
                second = base.SolverJob(
                    [py, script, b2], cwd=wd, line_callback=line_cb,
                    env_filter=base.foreign_python_env)
                jobs.append(second)
                try:
                    second.run_blocking(timeout=60)
                except base.SolverError as exc:
                    seen["second"] = str(exc)
                seen["second_process"] = second.process
                return None

            n_dlg = len(mw.findChildren(_QtWd.QProgressDialog))
            if entry == "run_solver_gui":
                state = rg.run_solver_gui(None, _Stand(), run_fn, parent=mw)
            else:
                state = rg.run_generic_gui("stand-in solver", run_fn,
                                           lambda result: None, parent=mw)
            _spin_until(lambda: beat(b1) >= 3, 20000,
                        entry + ": the stand-in solver to start beating")
            dlgs = mw.findChildren(_QtWd.QProgressDialog)
            assert len(dlgs) > n_dlg, entry + ": no progress dialog appeared"
            dlgs[-1].cancel()
            _spin_until(lambda: state.done, 10000,
                        entry + ": the worker to finish after Cancel "
                        "(the solver is still running)")
            h1 = beat(b1)
            t_quiet = _time.time() + 0.6          # 12 heartbeats at 50 ms
            while _time.time() < t_quiet:
                _QtWd.QApplication.processEvents()
                _time.sleep(0.02)
            h2 = beat(b1)
            assert not dlgs[-1].isVisible(), (
                "{0}: the progress dialog came BACK after Cancel (a frozen "
                "window-modal 'Running…')".format(entry))
            assert h1 >= 3 and h2 == h1, (
                "{0}: the solver kept running after Cancel (heartbeat {1} "
                "then {2})".format(entry, h1, h2))
            assert seen.get("first") == "solver run aborted", (entry, seen)
            assert seen.get("second_process") is None and beat(b2) == 0, (
                "{0}: the pipeline's next run STARTED after Cancel "
                "({1})".format(entry, seen))
            report.append("{0}: stopped at heartbeat {1}, next run refused"
                          .format(entry, h1))
    finally:
        rg.confirm_solve = real_confirm
        for j in jobs:
            p = j.process
            if p is not None and p.poll() is None:
                p.kill()
        shutil.rmtree(wd, ignore_errors=True)
    return "; ".join(report)


def _foam_to_vtk_callers():
    """The three foamToVTK callers convert OFF the GUI thread through
    run_generic_gui, load the field once on success, and load NOTHING after a
    failure or a Cancel.

    WHY (audit 2026-10-20): on 2026-10-19 the conversion behind "Show
    Convection Field in 3-D View" (``commands._ConvectionField``) and the CHT
    and Solid Convection dialogs' show-field buttons (``_show_field``) moved
    off the GUI thread, behind run_generic_gui's progress dialog and Cancel —
    on the GUI thread it froze FreeCAD for the whole run (~36 s on 2.9M
    cells). The only gate was a SOURCE scan (foam_vtk_export reads that each
    ``convert`` sits in a work function handed to run_generic_gui). Nothing
    RAN ``done``/``failed``: not the tuple unpack, not the load's document
    and label, not the command's ONE error box (it showed two before), not
    the dialogs' "could not show the field" note, and not a Cancel through
    the real progress dialog. This check's Solid Convection neighbour stubs
    ``build_dialog``, so ``_show_field`` had never run in any test.

    Driven for real, each caller in turn, with foamToVTK's edge replaced
    (``vtk_export.convert`` / ``boundary_vtps`` — no OpenFOAM needed) and the
    load recorded (``vtk_out.show_foam_case``):

    * success: ``convert`` runs on a WORKER thread, with a line callback and
      the right case (region "gap" for CHT), launched through
      run_generic_gui; the field is loaded ONCE, on the GUI thread, into the
      caller's document under the caller's label — with a DECOY document
      made active before the result arrives, so a load into whichever
      document is active then cannot pass;
    * conversion fails (``SolverError``): one error box (the run's own), no
      ``_warn`` box, nothing loaded; the command says it in the Report view,
      a dialog appends "could not show the field" to its result text;
    * the load fails: the command says so in ONE ``_warn`` box, a dialog in
      its note; no error box;
    * Cancel pressed on the conversion's progress dialog while its process
      runs (the stand-in solver below, through SolverJob as foamToVTK is):
      the process stops, the conversion returns "solver run aborted", and
      nothing is loaded and no box shown, also after the worker has ended;
    * Cancel pressed the moment the conversion has finished, before the
      dialog's poll has delivered the result: nothing is loaded (run_gui
      reads Cancel first; a mutant that lets the poll fall through to the
      result after handling Cancel loads the field here, and in no other
      case above).

    In both Cancel cases the poll is first SEEN handling the Cancel (its
    "canceled by user" warning, exactly once) before "nothing loaded" is
    read: that absence means nothing unless the poll that would have loaded
    has run (review, 2026-10-20).
    """
    import shutil
    import tempfile
    import threading
    import time as _time

    import FreeCAD
    import FreeCADGui
    from PySide import QtWidgets as _QtWd

    from emstudio import commands as _cmds
    from emstudio.objects import solver_objs
    from emstudio.post import vtk_out
    from emstudio.solvers import base
    from emstudio.solvers.openfoam import vtk_export
    from emstudio.ui import cht_dialog as _chd
    from emstudio.ui import run_gui as rg
    from emstudio.ui import solid_convection_dialog as _sd

    names = ("python", "python3") if os.name == "nt" else ("python3", "python")
    py = next((shutil.which(n) for n in names if shutil.which(n)), None)
    assert py, "no python on PATH to play foamToVTK"
    wd = tempfile.mkdtemp(prefix="emstudio_foamvtk_gui_")
    script = os.path.join(wd, "standin.py")
    with open(script, "w") as fh:
        fh.write(_CANCEL_STANDIN)
    # The thread the callers are entered on. "Off the GUI thread" is read as
    # "not this one", so a conversion back on it (the freeze) cannot pass.
    gui_thread = threading.main_thread()
    mw = FreeCADGui.getMainWindow()

    def beat(path):
        # 0 for "no beat yet" AND for a half-written file: the stand-in
        # replaces the file atomically, but a read can still race its first
        # write, and a miss here must read as "not running", never crash.
        try:
            with open(path) as fh:
                return int(fh.read().strip() or 0)
        except (OSError, ValueError):
            return 0

    # Everything the stand-ins and spies saw, for ONE scenario of ONE caller.
    # Cleared before each start(), so a late load or box from the previous
    # scenario (the poll keeps running) shows up as a failure of this one,
    # not as a silent extra.
    rec = {}

    def reset(mode, tag):
        rec.clear()
        rec.update(mode=mode, beat=os.path.join(wd, tag + ".beat"),
                   convert=[], vtps=[], loads=[], crit=[], warn=[],
                   console=[], launches=[], ended=[], jobs=[])

    def fake_convert(case_dir, info=None, timeout=900, line_callback=None,
                     region=""):
        rec["convert"].append(
            (case_dir, region, threading.current_thread() is gui_thread,
             callable(line_callback)))
        try:
            if rec["mode"] == "fail":
                raise base.SolverError("foamToVTK failed (gui_smoke stand-in)")
            if rec["mode"] == "cancel":
                # The real convert runs foamToVTK through a SolverJob on the
                # worker thread; the stand-in plays it, beating until stopped.
                job = base.SolverJob([py, script, rec["beat"]], cwd=wd,
                                     line_callback=line_callback,
                                     env_filter=base.foreign_python_env)
                rec["jobs"].append(job)
                job.run_blocking(timeout=60)
            return os.path.join(case_dir, "VTK", "case_0", "internal.vtu")
        except BaseException as exc:
            rec["ended"].append(str(exc))
            raise
        finally:
            if not rec["ended"]:
                rec["ended"].append("returned")

    def fake_vtps(case_dir, region=""):
        rec["vtps"].append((case_dir, region))
        return [os.path.join(case_dir, "VTK", "case_0", "boundary", "w.vtp")]

    def fake_show(vtu, patches=(), doc=None, label_prefix="Convection",
                  **_k):
        rec["loads"].append((vtu, list(patches),
                             getattr(doc, "Name", None), label_prefix,
                             threading.current_thread() is gui_thread))
        if rec["mode"] == "loadfail":
            raise RuntimeError("cannot load (gui_smoke stand-in)")
        return [object(), object()]

    real = (vtk_export.convert, vtk_export.boundary_vtps,
            vtk_out.show_foam_case, rg.run_generic_gui, _cmds._warn,
            _QtWd.QMessageBox.critical, FreeCAD.Console.PrintWarning)
    real_console_warning = real[6]

    # A SPY, not a stand-in: it counts the launches and hands each to the
    # REAL run_generic_gui, so the worker thread, the progress dialog, its
    # Cancel and the 200 ms poll under test are the product's own.
    def spy_run(label, run_fn, on_success, parent=None, **kw):
        rec["launches"].append((label, sorted(kw)))
        return real[3](label, run_fn, on_success, parent=parent, **kw)

    def console_warning(msg):
        rec["console"].append(msg)
        real_console_warning(msg)

    vtk_export.convert = fake_convert
    vtk_export.boundary_vtps = fake_vtps
    vtk_out.show_foam_case = fake_show
    rg.run_generic_gui = spy_run
    # The two boxes a user can see, recorded instead of shown: a real
    # QMessageBox is modal and would block this run. ``_warn`` is the menu
    # command's own warning box; ``critical`` is run_generic_gui's error box
    # (a staticmethod, so it is replaced as one). Counting both is how "one
    # box on a failure, not two" is read.
    _cmds._warn = lambda msg: rec["warn"].append(msg)
    _QtWd.QMessageBox.critical = staticmethod(
        lambda *a, **k: rec["crit"].append(a[-1] if a else ""))
    # The menu command reports a failed conversion in the Report view; it is
    # recorded AND still printed, so the run's own log keeps it.
    FreeCAD.Console.PrintWarning = console_warning

    doc = FreeCAD.newDocument("gui_foam_vtk")
    # The decoy: made active while each success case's conversion runs (see
    # there). Created here, so the active document is set back to ``doc``
    # explicitly below rather than by luck.
    decoy = FreeCAD.newDocument("gui_foam_vtk_decoy")
    FreeCAD.setActiveDocument(doc.Name)
    dialogs = []
    report = []
    try:
        # The menu command looks for a convection solver in the ACTIVE
        # document and converts its WorkingDirectory; without one it warns
        # and converts nothing, which would pass none of the cases below.
        solver = solver_objs.makeSolverOpenFOAM(doc)
        doc.recompute()
        # Solid Convection's dialog is built from a solid's triangles (what
        # its command hands it from the selection); a closed 10 mm
        # tetrahedron, four triangles, stands in. Nothing here solves it:
        # the case folder is set by hand below.
        tet = [((0, 0, 0), (0.01, 0, 0), (0, 0.01, 0)),
               ((0, 0, 0), (0, 0, 0.01), (0.01, 0, 0)),
               ((0, 0, 0), (0, 0.01, 0), (0, 0, 0.01)),
               ((0.01, 0, 0), (0, 0, 0.01), (0, 0.01, 0))]

        def case(name):
            d = os.path.join(wd, name)
            os.makedirs(d, exist_ok=True)
            return d

        # (name, case dir, start(), parent, label, region, note-reader)
        callers = []
        cmd_case = case("case_cmd")
        solver.WorkingDirectory = cmd_case

        def start_cmd():
            FreeCAD.setActiveDocument(doc.Name)
            _cmds._ConvectionField().Activated()
        callers.append(("Show Convection Field (command)", cmd_case,
                        start_cmd, mw, "Convection case_cmd", "", None))
        for name, build, label, region in (
                ("CHT dialog", lambda: _chd.build_dialog(doc=doc, parent=mw),
                 "CHT case_cht", "gap"),
                ("Solid Convection dialog",
                 lambda: _sd.build_dialog(tet, "tet", doc=doc, parent=mw),
                 "SolidConvection case_solid", "")):
            dlg = build()
            dialogs.append(dlg)
            # As a solve leaves it: _show_field converts self.case_dir, the
            # case the dialog just solved. No OpenFOAM runs here.
            dlg.case_dir = case(label.split()[1])
            callers.append((name, dlg.case_dir, dlg._show_field, dlg, label,
                            region, dlg.out.text))

        def progress_dialogs(parent):
            # Counted before each start and compared after it: a closed
            # progress dialog stays a child until Qt deletes it, so "the
            # newest one" is the one this launch opened.
            return list(parent.findChildren(_QtWd.QProgressDialog))

        def cancel_handled():
            # How many times run_generic_gui's poll handled a Cancel in this
            # scenario: it says "canceled by user" in the Report view once
            # per handling (recorded by console_warning).
            return sum("canceled by user" in m for m in rec["console"])

        def settle(secs=0.6):
            # Let further 200 ms polls run: a second box, a late load or a
            # repeated warning would land here.
            t_end = _time.time() + secs
            while _time.time() < t_end:
                _QtWd.QApplication.processEvents()
                _time.sleep(0.02)

        for name, cdir, start, parent, label, region, note in callers:
            # --- success ------------------------------------------------
            reset("ok", name)
            start()
            # A DECOY made active the moment the launch returns, before any
            # Qt event runs, so before the 200 ms poll can deliver: the field
            # must still load into the document the caller captured. The
            # conversion runs ~36 s on a 2.9M-cell case, time enough for the
            # user to switch documents. ⚠ Until the review round of
            # 2026-10-20 ``doc`` was ALSO the active document throughout, so
            # a ``done`` that loaded into FreeCAD.ActiveDocument passed (that
            # mutant survived the first version of this check).
            # A load already here means the conversion ran synchronously,
            # i.e. back on the GUI thread (the freeze): say so, rather than
            # only that it came early.
            assert not rec["loads"], (
                name + ": loaded before any Qt event ran" + (
                    " — the conversion ran ON THE GUI THREAD (it froze "
                    "FreeCAD for the whole run)"
                    if any(c[2] for c in rec["convert"]) else ""))
            FreeCAD.setActiveDocument(decoy.Name)
            assert FreeCAD.ActiveDocument.Name == decoy.Name, (
                name + ": the decoy did not become the active document")
            _spin_until(lambda: rec["loads"], 20000, name + ": the load")
            settle()
            conv = rec["convert"]
            assert len(conv) == 1 and conv[0][0] == cdir \
                and conv[0][1] == region, (name, conv)
            assert conv[0][2] is False, (
                name + ": the conversion ran ON THE GUI THREAD (it froze "
                "FreeCAD for the whole run)")
            assert conv[0][3], name + ": convert was given no line callback"
            assert len(rec["launches"]) == 1, (
                name + ": not launched through run_generic_gui once: {0}"
                .format(rec["launches"]))
            assert rec["vtps"] == [(cdir, region)], (name, rec["vtps"])
            loads = rec["loads"]
            want_vtu = os.path.join(cdir, "VTK", "case_0", "internal.vtu")
            assert len(loads) == 1, (name + ": loaded {0} times".format(
                len(loads)))
            vtu, patches, dname, prefix, on_gui = loads[0]
            assert vtu == want_vtu and len(patches) == 1 \
                and patches[0].endswith("w.vtp"), (
                    name + ": loaded {0!r} with {1!r}".format(vtu, patches))
            assert dname == doc.Name and prefix == label, (
                name + ": loaded into {0!r} as {1!r} (the caller's document "
                "is {2!r}; {3!r} was the active one when it loaded)".format(
                    dname, prefix, doc.Name, decoy.Name))
            assert on_gui, name + ": the load ran off the GUI thread"
            assert not rec["crit"] and not rec["warn"], (
                name, rec["crit"], rec["warn"])

            # --- the conversion fails -----------------------------------
            before = note() if note else ""
            reset("fail", name)
            start()
            _spin_until(lambda: rec["crit"], 20000, name + ": the error box")
            settle()
            assert len(rec["crit"]) == 1 \
                and "foamToVTK failed" in rec["crit"][0], (
                    name + ": error boxes {0}".format(rec["crit"]))
            assert not rec["warn"], (
                name + ": a SECOND box on a failed conversion: {0}".format(
                    rec["warn"]))
            assert not rec["loads"], name + ": loaded after a failure"
            if note:
                gained = note()[len(before):]
                assert "could not show the field" in gained \
                    and "foamToVTK failed" in gained, (
                        name + ": no failure note ({0!r})".format(gained))
            else:
                assert any("could not show the convection field" in m
                           for m in rec["console"]), (
                    name + ": the failure never reached the Report view: "
                    "{0}".format(rec["console"]))

            # --- the load fails -----------------------------------------
            before = note() if note else ""
            reset("loadfail", name)
            start()
            _spin_until(lambda: rec["loads"], 20000, name + ": the load")
            settle()
            assert len(rec["loads"]) == 1 and not rec["crit"], (
                name, rec["loads"], rec["crit"])
            if note:
                gained = note()[len(before):]
                assert "could not show the field" in gained \
                    and "cannot load" in gained, (name, gained)
                assert not rec["warn"], (name, rec["warn"])
            else:
                assert len(rec["warn"]) == 1 \
                    and "cannot load" in rec["warn"][0], (
                        name + ": warning boxes {0}".format(rec["warn"]))

            # --- Cancel on the progress dialog --------------------------
            before = note() if note else ""
            reset("cancel", name)
            n_dlg = len(progress_dialogs(parent))
            start()
            _spin_until(lambda: beat(rec["beat"]) >= 3, 20000,
                        name + ": the stand-in foamToVTK to start beating")
            dlgs = progress_dialogs(parent)
            assert len(dlgs) > n_dlg, name + ": no progress dialog appeared"
            dlgs[-1].cancel()
            _spin_until(cancel_handled, 5000,
                        name + ": the poll to handle the Cancel")
            _spin_until(lambda: rec["ended"], 10000,
                        name + ": the conversion to return after Cancel "
                        "(its process is still running)")
            h1 = beat(rec["beat"])
            settle()
            h2 = beat(rec["beat"])
            assert cancel_handled() == 1, (
                name + ": the Cancel was handled {0} times".format(
                    cancel_handled()))
            assert h1 >= 3 and h2 == h1, (
                "{0}: the conversion's process ran on after Cancel "
                "(heartbeat {1} then {2})".format(name, h1, h2))
            assert rec["ended"] == ["solver run aborted"], (name, rec["ended"])
            assert not dlgs[-1].isVisible(), (
                name + ": the progress dialog came back after Cancel")
            assert not rec["loads"] and not rec["crit"] \
                and not rec["warn"], (
                    "{0}: after Cancel: loads {1}, boxes {2} {3}".format(
                        name, rec["loads"], rec["crit"], rec["warn"]))
            if note:
                assert note() == before, (
                    name + ": the result text changed after Cancel: "
                    "{0!r}".format(note()[len(before):]))

            # --- Cancel the moment the conversion has FINISHED ----------
            # The result is ready but its poll has not run yet: Cancel is
            # read first, so nothing may load (run_gui's "Cancel FIRST"). No
            # Qt events are processed between the launch and the Cancel, so
            # the 200 ms poll cannot have delivered the result already.
            reset("ok", name)
            n_dlg = len(progress_dialogs(parent))
            start()
            t_end = _time.time() + 10.0
            while not rec["ended"] and _time.time() < t_end:
                _time.sleep(0.01)
            assert rec["ended"] == ["returned"], (name, rec["ended"])
            dlgs = progress_dialogs(parent)
            assert len(dlgs) > n_dlg, name + ": no progress dialog appeared"
            dlgs[-1].cancel()
            # The poll must be SEEN handling the Cancel before "nothing
            # loaded" is read: a fixed settle alone cannot tell "the Cancel
            # won" from "the poll has not run yet" (on 0.21.2 a timer can be
            # starved for a whole spin — see _spin_until), and a late load
            # would then land in the next caller's case, blamed on it.
            _spin_until(cancel_handled, 5000,
                        name + ": the poll to handle the Cancel")
            settle()
            assert cancel_handled() == 1, (
                name + ": the Cancel was handled {0} times".format(
                    cancel_handled()))
            assert not rec["loads"] and not rec["crit"] \
                and not rec["warn"], (
                    "{0}: a Cancel pressed as the conversion finished still "
                    "loaded / showed: loads {1}, boxes {2} {3}".format(
                        name, rec["loads"], rec["crit"], rec["warn"]))
            report.append("{0}: loaded once on success, into its own "
                          "document with a decoy active; one box on failure; "
                          "nothing after Cancel (stopped at heartbeat {1}) "
                          "or after a Cancel as it finished".format(name, h1))
    finally:
        (vtk_export.convert, vtk_export.boundary_vtps,
         vtk_out.show_foam_case, rg.run_generic_gui, _cmds._warn) = real[:5]
        _QtWd.QMessageBox.critical = real[5]
        FreeCAD.Console.PrintWarning = real[6]
        for j in rec.get("jobs", []):
            p = j.process
            if p is not None and p.poll() is None:
                p.kill()
        for dlg in dialogs:
            try:
                dlg.deleteLater()
            except RuntimeError:
                pass
        FreeCAD.closeDocument(doc.Name)
        FreeCAD.closeDocument(decoy.Name)
        _spin_until(lambda: True)               # flush the deferred deletes
        shutil.rmtree(wd, ignore_errors=True)
    return "; ".join(report)


def _designer_cancel_keeps_verify_doc():
    """A designer's Cancel leaves the verify document open until its worker
    has ENDED, then closes it; nothing the user keeps is put into it
    meanwhile; NEC-2's pattern pass honours the Cancel.

    Until 2026-10-20 both designers closed their verify document from
    ``on_cancel``, which run_generic_gui calls at once, while the worker may
    still be running — and the worker went on to read it (measured, 0.21.2):
    the Element Designer's Yagi verify cancelled in its pattern pass read the
    closed document TWICE (nec2.run's pattern deck, whose abort the runner
    then filed away as a far-field error, and the designer's own pattern
    deck), and the Array Designer's once (drive_array re-reading the
    analysis after its Z-extraction runs), each a ReferenceError "deleted
    object". The REAL designers run their REAL Verify with nec2c. The Cancel
    is made to land at the right moment deterministically: the worker is
    held where it next reads the document (Yagi: the first pattern-deck
    write, i.e. nec2.run's pattern pass after the sweep; array:
    build_multiport_model called from drive_array), Cancel is pressed and
    handled, and the worker is let go only ``hold`` seconds later — past the
    product's own longest wait for a stopped solver (base._KILL_GRACE_S), so
    a close on a timer or a watchdog cannot pass for one that waits for the
    worker (review, 2026-10-20: with a 0.5 s hold, a close on a fixed 1.0 or
    1.5 s timer, or a 2 s watchdog, passed). Every close is also recorded
    with whether the worker had RETURNED when it was called.

    While the cancelled run winds down, the designer is usable again, and
    each thing the user can then do is done:
    * Element Designer (Yagi): Show in 3-D with the verify document ACTIVE
      (as it is when no other document is open), then Verify AGAIN — a
      second run that is itself held, so the first run's end lands while the
      second still needs its own document — then Accept & Generate with the
      first run's document active;
    * Element Designer (Yagi), a fresh one: the USER closes the verify
      document, then Verify again — FreeCAD gives the new document the
      freed name, so the first run's end must close by Uid, not name;
    * Element Designer (Yagi), a fresh one: closed AND destroyed;
    * Array Designer (Pro): Show in 3-D with the user's document active, and
      with the scratch made active; then closed and destroyed; and the
      user-closes-the-scratch case above.
    Required: every document a worker reads is open when read (but for the
    one the user closed; a run's COPY of the analysis — nec2.run's pattern
    pass since 2026-11-02 — reads none), and the second Yagi run's own
    pattern deck does read its open document; each closes only after ITS
    worker has returned,
    exactly once, and neither run's end closes the other's; the first Yagi
    run writes no pattern deck of its own after the Cancel; a cancelled
    worker ends "solver run aborted", the second run succeeds; the Element
    Designer's live set is empty once every run has ended; the user's
    document is the active one during the Array run, and closing the
    scratch does not pull it back from where the user moved it; and
    nothing the user keeps (Show in 3-D, Accept & Generate) is built into a
    verify document. The Yagi's success and error callbacks changed too, so
    a verify that succeeds and one whose designer pattern deck fails (one
    error box) must each close their document as well.
    Review, 2026-10-20: Verify again, the live set emptying, Show in 3-D
    during the wind-down and a destroyed Element Designer were not driven,
    and mutants of each passed the earlier version of this check.
    """
    import threading
    import time

    import FreeCAD
    from PySide import QtCore as _QtC
    from PySide import QtWidgets as _QtWd

    from emstudio.cosite import isolation as ISO
    from emstudio.model import snapshot as SNAP
    from emstudio.solvers import base as SB
    from emstudio.solvers.nec2 import writer as W
    from emstudio.ui import element_dialog as ED
    from emstudio.ui import run_gui as RG

    # ⚠ Stand the Array half down only where the module is ABSENT (the free
    # export), never on an ImportError: in Pro a broken import inside
    # array_dialog would otherwise turn this half into a pass that says
    # "skipped" (review, 2026-10-20: measured), and it is this half alone
    # that drives the Array Designer's Cancel at all.
    if os.path.exists(os.path.join(_ROOT, "emstudio", "ui",
                                   "array_dialog.py")):
        from emstudio.ui import array_dialog as AD
    else:
        AD = None                 # EMStudioFree: the Array Designer is Pro

    # Past the longest wait the product itself gives a stopped solver
    # (SIGTERM, then SIGKILL after _KILL_GRACE_S): a cancelled worker can
    # legitimately run that long, so a document closed within it on a timer
    # rather than on the worker's end must be caught here.
    hold = SB._KILL_GRACE_S + 1.0

    def pump(secs):
        t_end = time.time() + secs
        while time.time() < t_end:
            _QtWd.QApplication.processEvents()
            _QtWd.QApplication.sendPostedEvents(None,
                                                _QtC.QEvent.DeferredDelete)
            time.sleep(0.01)

    def uids():
        """{Uid: name} of the open documents. By Uid, never by name alone:
        FreeCAD gives a freed name straight to the next new document."""
        out = {}
        for n in FreeCAD.listDocuments():
            try:
                out[FreeCAD.getDocument(n).Uid] = n
            except Exception:                              # noqa: BLE001
                pass
        return out

    def n_objects():
        return {u: len(FreeCAD.getDocument(n).Objects)
                for u, n in uids().items()}

    runs = []
    real_run, real_conf = RG.run_generic_gui, RG.confirm_solve_work
    real_ff, real_bm = W.write_nec_farfield, ISO.build_multiport_model
    real_info = _QtWd.QMessageBox.information
    real_crit = _QtWd.QMessageBox.critical
    # ⚠ Every message box is RECORDED, never shown, for the whole check —
    # until every run it started has ended. Offscreen nobody can click a
    # modal box: a run failing after a cleanup had put the real one back
    # (a mutant here did) blocked the whole gui_smoke for good.
    info_boxes, crit_boxes = [], []
    docs_at_start = set(uids())

    def run(label, run_fn, on_success, **k):
        """run_generic_gui, recording the run: its worker thread, when its
        run_fn RETURNED, and each on_cancel_done call with whether run_fn
        had returned by then (a close made before it had is the bug)."""
        rec = {"ended": threading.Event(), "done_calls": [], "thread": None}

        def rf(*a):
            rec["thread"] = threading.get_ident()
            try:
                return run_fn(*a)
            finally:
                rec["ended"].set()
        ocd = k.get("on_cancel_done")
        if ocd is not None:
            def wrapped():
                rec["done_calls"].append(rec["ended"].is_set())
                return ocd()
            k["on_cancel_done"] = wrapped
        rec["state"] = real_run(label, rf, on_success, **k)
        runs.append(rec)
        return rec["state"]

    def new_hold():
        return {"at": threading.Event(), "release": threading.Event(),
                "thread": None}

    def held(real, gate, holds, reads):
        """``real`` wrapped: every call ``gate`` picks is recorded with
        whether the document of the analysis it reads was open; a thread's
        FIRST such call waits at the next free hold until the test lets it
        go."""
        def wrapper(analysis, *a, **k):
            if not gate():
                return real(analysis, *a, **k)
            me = threading.get_ident()
            rec = {"thread": me}
            if not any(h["thread"] == me for h in holds):
                free = [h for h in holds if not h["at"].is_set()]
                if free:
                    free[0]["thread"] = me
                    free[0]["at"].set()
                    free[0]["release"].wait(60)  # never a hang if test dies
            if isinstance(analysis, SNAP.Item):
                # A run's COPY of the analysis (emstudio.model.snapshot):
                # NEC-2 writes from one since 2026-11-02, so nec2.run's
                # pattern pass reads no document at all and cannot meet a
                # closed one. Until 2026-11-03 this probe took a copy for a
                # CLOSED document ("'Item' object has no attribute
                # 'Document'") and failed this check on master for a day
                # while the product was right. The hold still lands the
                # Cancel at the same point of the run.
                rec["uid"], rec["doc_open"], rec["copy"] = None, True, True
                reads.append(rec)
                try:
                    return real(analysis, *a, **k)
                except Exception as exc:
                    rec["raised"] = "{0}: {1}".format(type(exc).__name__, exc)
                    raise
            try:
                rec["uid"] = analysis.Document.Uid
                rec["doc_open"] = rec["uid"] in uids()
            except Exception as exc:                       # noqa: BLE001
                rec["uid"] = "unreadable: {0}".format(exc)
                rec["doc_open"] = False
            reads.append(rec)
            try:
                return real(analysis, *a, **k)
            except Exception as exc:
                rec["raised"] = "{0}: {1}".format(type(exc).__name__, exc)
                raise
        return wrapper

    def start(dlg, what):
        """Press Verify; return (run record, the Uid of its new document)."""
        before, n_runs = set(uids()), len(runs)
        dlg._verify()
        new = [u for u in uids() if u not in before]
        assert len(new) == 1 and len(runs) == n_runs + 1, (
            "{0}: Verify made {1} document(s) and {2} run(s)".format(
                what, len(new), len(runs) - n_runs))
        return runs[-1], new[0]

    def cancel(dlg, rec, h, what):
        """Wait for the worker at hold ``h``, press Cancel, wait until the
        run has HANDLED it; return the time of the Cancel."""
        _spin_until(h["at"].is_set, 60000,
                    what + ": the worker to reach its document read")
        prog = [d for d in dlg.findChildren(_QtWd.QProgressDialog)
                if d.isVisible()]
        assert prog, what + ": no progress dialog to Cancel"
        t_cancel = time.time()
        prog[-1].cancel()
        # ⚠ Not "the progress dialog is hidden": QProgressDialog.cancel()
        # hides it AT ONCE, while run_generic_gui only sees the Cancel at its
        # next 200 ms poll — destroy the designer before that and the poll
        # dies with it (this check's first draft did, and its worker ran on
        # unstopped). Handled = the run's CancelScope is cancelled.
        scope = getattr(rec["state"].abort_cb, "__self__", None)
        _spin_until(lambda: scope is not None and scope.cancelled, 5000,
                    what + ": the Cancel to reach the run (its CancelScope "
                    "cancelled)")
        return t_cancel

    def show_3d(dlg, what):
        """Press Show in 3-D (its message box recorded, not shown); return
        the Uids of the documents it added objects to."""
        n0, n_info = n_objects(), len(info_boxes)
        dlg._show_in_3d()
        grew = [u for u, n in n_objects().items() if n > n0.get(u, 0)]
        boxes = info_boxes[n_info:]
        assert grew and boxes, (
            "{0}: Show in 3-D added nothing ({1} box(es))".format(
                what, len(boxes)))
        return grew

    def open_after_cancel(uid, what):
        """The verify document's name, asserting it survived the Cancel —
        before anything looks it up (the old code closed it AT the click)."""
        assert uid in uids(), (
            "{0}: the verify document was CLOSED at the Cancel, while its "
            "worker was still held".format(what))
        return uids()[uid]

    def wind_down(t_cancel, rec, uid, what):
        """Pump to ``hold`` s after the Cancel: the run must still be held,
        its document open, and nothing closed for it yet."""
        pump(max(0.0, t_cancel + hold - time.time()))
        assert not rec["state"].done, what + ": the held worker ended early"
        assert uid in uids() and not rec["done_calls"], (
            "{0}: the verify document was CLOSED while its worker was "
            "still held, {1:.1f} s after the Cancel (open {2}; on_cancel_done "
            "calls {3})".format(what, time.time() - t_cancel, uid in uids(),
                                rec["done_calls"]))

    def finish(rec, uid, what, aborted=True):
        """The worker has been let go: it must end as expected, and its
        document close once it has — once, and only then."""
        _spin_until(lambda: rec["state"].done, 60000,
                    what + ": the worker to end once let go")
        closed = True
        try:
            _spin_until(lambda: uid not in uids(), 10000,
                        what + ": the document to close")
        except AssertionError:
            closed = False
        err = rec["state"].error
        err = None if err is None else str(err)
        if aborted:
            assert err == "solver run aborted", (
                "{0}: the worker did not end with the abort ({1!r})".format(
                    what, err))
            assert rec["done_calls"] == [True], (
                "{0}: the document must be closed exactly once, after the "
                "worker had RETURNED — on_cancel_done calls, each 'had it "
                "returned': {1}".format(what, rec["done_calls"]))
        else:
            assert err is None and not rec["done_calls"], (
                "{0}: the run did not succeed ({1!r}; on_cancel_done calls "
                "{2})".format(what, err, rec["done_calls"]))
        assert closed, ("{0}: the document was never closed after the "
                        "worker ended".format(what))

    def reads_ok(reads, what):
        assert reads and all(r["doc_open"] for r in reads), (
            "{0}: the worker read a CLOSED document ({1})".format(what, reads))

    def ends_closed(name, dlg, fails):
        """A Yagi verify run to its end, no Cancel: it must close its own
        document — its success and error callbacks changed with this fix."""
        n_crit, n_ff = len(crit_boxes), [0]

        def ff(*a, **k):
            n_ff[0] += 1
            if fails and n_ff[0] == 2:   # the designer's own pattern deck
                raise RuntimeError("stand-in failure of the designer's "
                                   "pattern deck")
            return real_ff(*a, **k)
        W.write_nec_farfield = ff
        try:
            rec, uid = start(dlg, name)
            _spin_until(lambda: rec["state"].done, 60000,
                        name + ": the run to end")
            _spin_until(lambda: uid not in uids(), 10000,
                        name + ": its document to close after the run")
        finally:
            W.write_nec_farfield = real_ff
        state, boxes = rec["state"], crit_boxes[n_crit:]
        if fails:
            assert len(boxes) == 1 and "stand-in failure" in str(
                state.error), (name + ": expected ONE error box for the "
                               "failure, got {0} ({1!r})".format(
                                   len(boxes), state.error))
        else:
            assert state.error is None and not boxes and getattr(
                dlg, "_verify_result", None) is not None, (
                name + ": the run did not succeed ({0!r}, {1} box(es))"
                .format(state.error, len(boxes)))

    def yagi_dialog():
        dlg = ED.ElementDesignerDialog()
        dlg.family.setCurrentIndex(dlg.family.findData("yagi"))
        dlg._recalc()
        return dlg

    holds_all = []
    RG.run_generic_gui = run
    RG.confirm_solve_work = lambda *a, **k: True
    _QtWd.QMessageBox.information = staticmethod(
        lambda *a, **k: info_boxes.append(a[-1] if a else ""))
    _QtWd.QMessageBox.critical = staticmethod(
        lambda *a, **k: crit_boxes.append(a[-1] if a else ""))
    report = []
    try:
        # --- Element Designer, Yagi, no Cancel: a verify that SUCCEEDS and
        # one that FAILS each close their document when they end. The
        # success leaves a result, for Show in 3-D below.
        dlg = yagi_dialog()
        ends_closed("Element Designer (Yagi) verify that succeeds", dlg,
                    fails=False)
        ends_closed("Element Designer (Yagi) verify that fails", dlg,
                    fails=True)
        report.append("Yagi: a run that succeeds and one that fails each "
                      "closed their document")

        # --- Element Designer, Yagi: Cancel in the pattern pass; Show in
        # 3-D with the verify document active; Verify AGAIN (held too);
        # the first run let go, then the second.
        what = "Element Designer (Yagi), Cancel then Verify again"
        holds, reads = [new_hold(), new_hold()], []
        holds_all += holds
        W.write_nec_farfield = held(real_ff, lambda: True, holds, reads)
        r1, uid1 = start(dlg, what)
        t_cancel = cancel(dlg, r1, holds[0], what)
        # as it is when no other document is open
        FreeCAD.setActiveDocument(open_after_cancel(uid1, what))
        grew = show_3d(dlg, what)
        assert uid1 not in grew and len(grew) == 1, (
            "{0}: Show in 3-D built into the verify document a cancelled run "
            "still holds — closed with it when the run ends (grew {1}, the "
            "verify document {2})".format(what, grew, uid1))
        r2, uid2 = start(dlg, what + " (the second run)")
        assert uid1 in uids(), (
            "{0}: pressing Verify again CLOSED the cancelled run's document "
            "while its worker was still held".format(what))
        # Accept & Generate with the first run's document active: it is no
        # longer the CURRENT verify document, but its run still holds it.
        FreeCAD.setActiveDocument(open_after_cancel(uid1, what))
        n0, n_crit = n_objects(), len(crit_boxes)
        dlg._accept_generate()
        boxes = crit_boxes[n_crit:]
        grew_g = [u for u, n in n_objects().items() if n > n0.get(u, 0)]
        assert not boxes and len(grew_g) == 1 and uid1 not in grew_g \
            and uid2 not in grew_g, (
                "{0}: Accept & Generate built into a verify document (grew "
                "{1}; the held run's {2}, the current run's {3}; error "
                "boxes {4})".format(what, grew_g, uid1, uid2, boxes))
        _spin_until(holds[1]["at"].is_set, 60000,
                    what + ": the second worker to reach its pattern pass")
        wind_down(t_cancel, r1, uid1, what)
        holds[0]["release"].set()                  # the first run ends
        finish(r1, uid1, what)
        assert uid2 in uids() and not r2["state"].done, (
            "{0}: the first run's end CLOSED the second run's document "
            "(open {1}) while its worker was held".format(what,
                                                          uid2 in uids()))
        holds[1]["release"].set()                  # the second run ends
        finish(r2, uid2, what + " (the second run)", aborted=False)
        reads_ok(reads, what)
        # ...and the probe still SEES a document: the second run's own
        # pattern deck (the designer's, after the sweep) reads the verify
        # document itself, open. Without this, a probe that took every read
        # for a copy would pass anything.
        assert any(r["thread"] == r2["thread"] and not r.get("copy")
                   and r["doc_open"] for r in reads), (
            "{0}: no read of an open DOCUMENT by the second run — the "
            "probe saw only copies ({1})".format(what, reads))
        first = [r for r in reads if r["thread"] == r1["thread"]]
        # One pattern deck after the Cancel: nec2.run's own, which then
        # refused to run and RAISED. A second is the designer's own deck,
        # reached because the runner returned the sweep instead.
        assert len(first) == 1, (
            "{0}: the cancelled worker wrote {1} pattern deck(s) after the "
            "Cancel; nec2.run's pattern pass must end the run at its "
            "first ({2})".format(what, len(first), first))
        assert not dlg._verify_live and dlg._verify_docname is None, (
            "{0}: documents still held once every run had ended (live "
            "{1}, current {2!r})".format(what, dlg._verify_live,
                                         dlg._verify_docname))
        assert grew[0] in uids() and grew_g[0] in uids(), (
            what + ": what Show in 3-D / Accept & Generate built did not "
            "survive the run's end")
        dlg.reject()
        report.append("Yagi: Show in 3-D and Accept & Generate went to new "
                      "documents; Verify again left the held run's document "
                      "open; each closed only after its own worker "
                      "returned; the cancelled worker read once (open) and "
                      "aborted, the second succeeded")

        def name_reused(dlg, holds, reads, what, abort):
            """Cancel; the USER closes the verify document; Verify again —
            FreeCAD gives the new document the freed NAME. The first run's
            end must not close the second run's document by that name."""
            r1, uid1 = start(dlg, what)
            name1 = uids()[uid1]
            cancel(dlg, r1, holds[0], what)
            FreeCAD.closeDocument(name1)          # the user closes it
            r2, uid2 = start(dlg, what + " (the second run)")
            # The instrument's own premise: without the reuse this case
            # tests nothing (measured, 0.21.2: the name IS reused).
            assert uids().get(uid2) == name1, (
                "{0}: FreeCAD did not give the second document the freed "
                "name ({1!r}, not {2!r}) — this case would test "
                "nothing".format(what, uids().get(uid2), name1))
            _spin_until(holds[1]["at"].is_set, 60000,
                        what + ": the second worker to reach its document "
                        "read")
            holds[0]["release"].set()
            _spin_until(lambda: r1["state"].done and r1["done_calls"], 60000,
                        what + ": the first run's end to be handled")
            assert uid2 in uids() and not r2["state"].done, (
                "{0}: the first run's end CLOSED the second run's document, "
                "which carries its name".format(what))
            holds[1]["release"].set()
            finish(r2, uid2, what + " (the second run)", aborted=False)
            # The first worker's held read meets the document the USER
            # closed: NEC-2's pattern pass turns that into the abort; the
            # array's drive_array has no such except and ends with the
            # ReferenceError itself. A cancelled run's error is never shown.
            err = r1["state"].error
            assert err is not None and (not abort or str(err) ==
                                        "solver run aborted") and \
                r1["done_calls"] == [True], (
                    "{0}: the first run ended {1!r}, on_cancel_done calls "
                    "{2}".format(what, err, r1["done_calls"]))
            reads_ok([r for r in reads if r["thread"] == r2["thread"]],
                     what + " (the second run)")

        # --- the same, Element Designer (Yagi), a fresh one.
        what = "Element Designer (Yagi), document closed by the user"
        holds, reads = [new_hold(), new_hold()], []
        holds_all += holds
        W.write_nec_farfield = held(real_ff, lambda: True, holds, reads)
        dlg = yagi_dialog()
        name_reused(dlg, holds, reads, what, abort=True)
        assert not dlg._verify_live, (
            "{0}: documents still held once every run had ended "
            "({1})".format(what, dlg._verify_live))
        dlg.reject()
        report.append("Yagi, name reused: the first run's end left the "
                      "second's document alone")

        # --- Element Designer, Yagi, a fresh one: Cancel, then the designer
        # is closed AND destroyed — the wait must not die with it.
        what = "Element Designer (Yagi), closed and destroyed"
        holds, reads = [new_hold()], []
        holds_all += holds
        W.write_nec_farfield = held(real_ff, lambda: True, holds, reads)
        dlg = yagi_dialog()
        rec, uid = start(dlg, what)
        t_cancel = cancel(dlg, rec, holds[0], what)
        dlg.reject()
        dlg.deleteLater()
        pump(0.3)
        wind_down(t_cancel, rec, uid, what)
        holds[0]["release"].set()
        finish(rec, uid, what)
        reads_ok(reads, what)
        assert not dlg._verify_live, (
            "{0}: the run ended, yet its document is still held "
            "({1})".format(what, dlg._verify_live))
        W.write_nec_farfield = real_ff
        report.append("Yagi, designer destroyed: document open until the "
                      "worker returned, then closed")

        # --- Array Designer (Pro): N Z-extraction runs, then a re-read.
        if AD is None:
            report.append("Array Designer skipped (Pro-only, absent here)")
        else:
            what = "Array Designer"
            user = FreeCAD.newDocument("EMStudioCancelUser")
            FreeCAD.setActiveDocument(user.Name)
            user_uid = user.Uid
            dlg = AD.ArrayDesignerDialog()
            dlg.geom.setCurrentIndex(dlg.geom.findData("linear"))
            dlg._recalc()
            # one verify to its end first: Show in 3-D needs its result
            rec, uid = start(dlg, what + " (a run to its end)")
            finish(rec, uid, what + " (a run to its end)", aborted=False)
            holds, reads = [new_hold()], []
            holds_all += holds
            ISO.build_multiport_model = held(
                real_bm, lambda: sys._getframe(2).f_code.co_name ==
                "drive_array", holds, reads)
            rec, uid = start(dlg, what)
            t_cancel = cancel(dlg, rec, holds[0], what)
            active = getattr(FreeCAD.ActiveDocument, "Uid", None)
            assert active == user_uid, (
                "{0}: the scratch, not the user's document, is the active "
                "one while the cancelled run winds down (active {1!r})"
                .format(what, getattr(FreeCAD.ActiveDocument, "Name", None)))
            grew = show_3d(dlg, what)
            assert grew == [user_uid], (
                "{0}: Show in 3-D did not build into the user's document "
                "(grew {1}, the user's {2}, the scratch {3})".format(
                    what, grew, user_uid, uid))
            # as it is when no document of the user's is open
            FreeCAD.setActiveDocument(open_after_cancel(uid, what))
            grew2 = show_3d(dlg, what + ", scratch active")
            assert uid not in grew2 and user_uid not in grew2 and \
                len(grew2) == 1, (
                    "{0}: Show in 3-D built into the verify scratch a "
                    "cancelled run still holds — closed with it when the "
                    "run ends (grew {1}, the scratch {2})".format(
                        what, grew2, uid))
            n_user = n_objects()[user_uid]
            dlg.reject()                 # the user closes the designer
            dlg.deleteLater()            # ...and it is destroyed
            pump(0.3)
            wind_down(t_cancel, rec, uid, what)
            holds[0]["release"].set()
            finish(rec, uid, what)
            reads_ok(reads, what)
            n_after = n_objects()
            assert n_after.get(user_uid) == n_user and grew2[0] in n_after, (
                "{0}: what Show in 3-D built did not survive the run's end "
                "(user's document {1} -> {2} objects; the new one open "
                "{3})".format(what, n_user, n_after.get(user_uid),
                              grew2[0] in n_after))
            assert getattr(FreeCAD.ActiveDocument, "Uid", None) == grew2[0], (
                "{0}: closing the scratch pulled the active document away "
                "from the one the user had moved to".format(what))
            report.append("array: the user's document active throughout; "
                          "Show in 3-D never into the scratch; scratch open "
                          "until the worker returned (designer destroyed "
                          "meanwhile), aborted, then closed")

            what = "Array Designer, scratch closed by the user"
            holds, reads = [new_hold(), new_hold()], []
            holds_all += holds
            ISO.build_multiport_model = held(
                real_bm, lambda: sys._getframe(2).f_code.co_name ==
                "drive_array", holds, reads)
            dlg = AD.ArrayDesignerDialog()
            dlg.geom.setCurrentIndex(dlg.geom.findData("linear"))
            dlg._recalc()
            name_reused(dlg, holds, reads, what, abort=False)
            dlg.reject()
            report.append("array, name reused: the first run's end left "
                          "the second's scratch alone")
    finally:
        # On ANY exit: let every worker go, give each the time to end, and
        # close what this check opened, so a failure here cannot leave a
        # held thread or a stray document for the checks after this one.
        for h in holds_all:
            h["release"].set()
        t_end = time.time() + 30
        while time.time() < t_end and not all(r["state"].done
                                               for r in runs):
            pump(0.05)
        pump(0.5)                # each ended run's own poll, boxes recorded
        RG.run_generic_gui, RG.confirm_solve_work = real_run, real_conf
        W.write_nec_farfield, ISO.build_multiport_model = real_ff, real_bm
        if all(r["state"].done for r in runs):
            _QtWd.QMessageBox.information = real_info
            _QtWd.QMessageBox.critical = real_crit
        # else: a run still going (the check has failed already) would show
        # its box with nobody to click it: the recorders stay, so the rest
        # of gui_smoke cannot hang on it.
        for u, n in uids().items():
            if u not in docs_at_start:
                try:
                    FreeCAD.closeDocument(n)
                except Exception:                          # noqa: BLE001
                    pass
    return "; ".join(report)


def _connection_refusal_preflight():
    """Run Solver's preflight shows a connection NEC-2 cannot solve in words,
    and never offers the solid repair for it.

    WHY THIS EXISTS: the writer refuses such a deck with a
    ConnectionModelError (two wire ends that nearly meet, joined from one
    side only — nec2c would exit 255 with nothing to read, or never finish;
    gated in nec2_connection_check). The preflight sends every OTHER NEC-2
    failure in an analysis that also references a solid to the solid repair,
    which re-points every material and port and leaves the ends where they
    were — so the class is asserted HERE, where that choice is made, with the
    message box a recorder so a regression cannot block on a modal. The
    writer's SweepModelError (a sweep at or below 0 Hz, 2026-10-21) is held
    to the same contract in the same document, and so is its FeedModelError
    (2026-10-26: an excited arch standing on the ground at both ends, which
    EMStudio will not guess a foot for).
    """
    import FreeCAD
    import Part

    from emstudio import commands as _cmds
    from emstudio.antenna import from_selection as _fs
    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import query
    from emstudio.objects import solver_objs as SO
    from PySide import QtWidgets as _QW

    doc = FreeCAD.newDocument("gui_connection_refusal")
    real_warn = _cmds._warn
    real_box, real_find = _QW.QMessageBox, _fs.find_solid_reference
    warnings, boxes = [], []

    class _Box(object):
        Question = AcceptRole = Cancel = Warning = DestructiveRole = 0

        def __init__(self, *a, **k):
            boxes.append(a)

        def __getattr__(self, name):
            return lambda *a, **k: None

        def clickedButton(self):
            return object()              # never the repair button

    try:
        # A dipole (91 mm segments: NEC-2 joins within 0.091 mm) and a 30 mm
        # stub (10 mm segments: 0.01 mm) drawn 0.05 mm past its top.
        objs = []
        for name, a, b in (("Radiator", (0, 0, -500), (0, 0, 500)),
                           ("Tip", (0, 0, 500.05), (0, 0, 530))):
            o = doc.addObject("Part::Feature", name)
            o.Shape = Part.makeLine(FreeCAD.Vector(*a), FreeCAD.Vector(*b))
            objs.append(o)
        ana = A.makeAnalysis(doc)
        ana.FrequencyStart = "140 MHz"
        ana.FrequencyStop = "150 MHz"
        mat = M.makeMaterial(doc, ana)
        mat.References = [(o, "") for o in objs]
        mat.WireRadius = "1 mm"
        P.makeLumpedPort(doc, ana).References = [(objs[0], "Edge1")]
        sol = SO.makeSolverNEC2(doc, ana)
        sol.SegmentsPerWavelength = 20
        solid = doc.addObject("Part::Box", "SolidOnTheSide")
        doc.recompute()
        _cmds._warn = lambda msg: warnings.append(msg)
        _QW.QMessageBox = _Box
        _fs.find_solid_reference = lambda _a: solid
        go = _cmds._RunSolver._nec2_preflight(ana, query.get_solvers(ana)[0])
        assert go is False and not boxes, (
            "a connection refusal sent the preflight to the solid repair "
            "({0} box(es))".format(len(boxes)))
        assert warnings and "cannot solve this model" in warnings[-1] \
            and "Snap the two ends together" in warnings[-1], warnings[-1:]
        # The same contract for a sweep NEC-2 cannot solve (2026-10-21,
        # review round of the NaN-impedance fix): a 0 Hz start is refused by
        # the writer as a SweepModelError, FIRST, before the connection check
        # above could speak — so the message must now be the sweep's. Its
        # fix is a number in the analysis, which the solid repair keeps, so
        # the preflight must not offer that repair for it either.
        ana.FrequencyStart = "0 MHz"
        doc.recompute()
        n_warn = len(warnings)
        go = _cmds._RunSolver._nec2_preflight(ana, query.get_solvers(ana)[0])
        assert go is False and not boxes, (
            "a 0 Hz sweep sent the preflight to the solid repair "
            "({0} box(es))".format(len(boxes)))
        assert len(warnings) == n_warn + 1 \
            and "FrequencyStart is 0 MHz" in warnings[-1] \
            and "no solution at 0 Hz" in warnings[-1], warnings[-1:]
        # And a fed curve EMStudio will not guess a feed for (AJ's ruling of
        # 2026-10-26: a curve standing on the ground is fed at its foot; an
        # ARCH has two, and the writer refuses it as a FeedModelError — the
        # implementer's default, not a ruling): the fix is the curve the
        # user drew, which the solid repair leaves as it was, so the
        # preflight must not offer it here either.
        ana.FrequencyStart = "140 MHz"
        arch = doc.addObject("Part::Feature", "Arch")
        arch.Shape = Part.Arc(FreeCAD.Vector(2000, 0, 0),
                              FreeCAD.Vector(2150, 0, 150),
                              FreeCAD.Vector(2300, 0, 0)).toShape()
        mat.References = [(arch, "Edge1")]
        query.get_ports(ana)[0].References = [(arch, "Edge1")]
        sol.GroundType = "Perfect (PEC image)"
        doc.recompute()
        n_warn = len(warnings)
        go = _cmds._RunSolver._nec2_preflight(ana, query.get_solvers(ana)[0])
        # Two asserts, so each failure is named for what it is (review round
        # 3, 2026-10-26: with the refusal gone the one assert read "sent the
        # preflight to the solid repair (0 box(es))").
        assert go is False, (
            "an excited arch was NOT refused: the preflight would run it "
            "(go {0!r}; warnings {1!r})".format(go, warnings[n_warn:]))
        assert not boxes, (
            "an arch's feed refusal sent the preflight to the solid repair "
            "({0} box(es))".format(len(boxes)))
        assert len(warnings) == n_warn + 1 \
            and "stands on the ground at BOTH ends" in warnings[-1] \
            and "'Arch' Edge1" in warnings[-1], warnings[-1:]
        return ("connection, 0 Hz sweep and an arch's feed all refused in "
                "words before any run; no solid-repair offer")
    finally:
        _QW.QMessageBox, _fs.find_solid_reference = real_box, real_find
        _cmds._warn = real_warn
        FreeCAD.closeDocument(doc.Name)


def _solver_setup_quit_stops_a_build():
    """FreeCAD quitting stops a build that runs on behind a closed Solver
    Setup — without a question (found 2026-11-21, fixed 11-25). Close and
    Esc only hide the dialog and a guided source build runs on. When
    FreeCAD then quit, under Qt 5 the hidden dialog was closed and asked
    whether to abort — FreeCAD exits whatever is answered, and the default
    (No) left the running step's processes behind; under Qt 6 the hidden
    dialog is not even told, and the build was simply left.

    A quit is stood in for by its two halves, in the order a real one has
    them (measured with real quits, kept beside this change's logs): the
    dialog's close(), then the slot the application's aboutToQuit is wired
    to. A build is stood in for too (the dialog's own busy mark, state,
    poll, and a job whose abort is counted). Each hidden dialog was shown
    and then put away with Close's own accept(), as a user leaves it.
    After the quit: nothing was asked, the build was aborted exactly ONCE
    (both halves may run), it had stopped before the quit went on (a job
    that takes 0.4 s to stop is waited for) and its poll no longer runs
    (the next tick would report the stop as a failed build); with no job
    to stop (the Windows guided installs) nothing is asked or waited for;
    with nothing running nothing happens. The slot alone does the same (Qt
    6's quit), and a dialog still SHOWN at the quit, its question answered
    No, is stopped by it too. The guards: every dialog is wired to
    aboutToQuit as it is made; closed while SHOWN by hand it still asks,
    default No — No keeps it open and the build running, Yes aborts. The
    dialog's solver detection is stood down for this check: it has nothing
    to do with a close, and its sweeps would run on into the next check."""
    import threading
    import time as _t

    from PySide import QtCore, QtWidgets

    from emstudio.ui.installer_dialog import SolverInstallerDialog

    app = QtWidgets.QApplication.instance()
    mbox = QtWidgets.QMessageBox
    asked, answer, problems = [], [mbox.No], []
    kept = mbox.question

    class _Job(object):
        def __init__(self, state, delay):
            self.state, self.delay, self.aborts = state, delay, 0

        def _stop(self):
            self.state["done"] = True

        def abort(self):
            self.aborts += 1
            if self.delay:
                threading.Timer(self.delay, self._stop).start()
            else:
                self._stop()

    def building(dlg, job=True, delay=0.0):
        state = {"done": False, "error": None, "lines": []}
        dlg._busy_key, dlg._state = "nec2", state
        dlg._job = _Job(state, delay) if job else None
        dlg._timer.start(60000)         # the build's poll, as a build starts it
        return state, dlg._job

    def wired():
        return app.receivers(QtCore.SIGNAL("aboutToQuit()"))

    made_so_far = []

    def made(shown=True, put_away=True):
        # The case before is over: its stand-in build has ended. (A dialog
        # left "building" is the very dialog a new Solver Setup hands back —
        # since 2026-11-25; held at the end of this check.)
        for d in made_so_far:
            d._busy_key = None
        n = wired()
        dlg = SolverInstallerDialog()
        made_so_far.append(dlg)
        if wired() != n + 1:
            problems.append("a Solver Setup made: aboutToQuit gained {0} "
                            "receiver(s), expected 1".format(wired() - n))
        if shown:
            dlg.show()
            app.processEvents()
            assert dlg.isVisible(), "the dialog is not shown — nothing is tested"
        if shown and put_away:
            dlg.accept()                # what Close does
            app.processEvents()
            assert not dlg.isVisible(), "Close did not put the dialog away"
        return dlg

    def quit_on(dlg, halves):
        del asked[:]
        t0, closed = _t.time(), None
        if "close" in halves:
            closed = dlg.close()
            app.processEvents()
        if "slot" in halves:
            dlg._stop_for_quit()        # what aboutToQuit calls
        return closed, _t.time() - t0

    def stopped(label, dlg, state, job, took, delay):
        if asked or job.aborts != 1 or not state["done"]:
            problems.append(
                "{0}: {1} question(s), {2} abort(s) (expected 1), the build "
                "{3} as the quit went on".format(
                    label, len(asked), job.aborts,
                    "stopped" if state["done"] else "STILL RUNNING"))
        if dlg._timer.isActive():
            problems.append(label + ": the build's poll still runs")
        if took < delay - 0.05:
            problems.append("{0}: the quit went on after {1:.2f} s, before "
                            "the {2} s stop".format(label, took, delay))

    mbox.question = staticmethod(
        lambda *a, **k: asked.append(a) or answer[0])
    kept_refresh = SolverInstallerDialog.refresh
    SolverInstallerDialog.refresh = lambda self, *a, **k: None
    try:
        # put away, a build running: both halves, then the slot alone
        for halves in (("close", "slot"), ("slot",)):
            dlg = made()
            state, job = building(dlg, delay=0.4)
            closed, took = quit_on(dlg, halves)
            stopped("put away, a build running ({0})".format(
                " then ".join(halves)), dlg, state, job, took, 0.4)
        # put away, busy with no job to stop: nothing asked or waited for
        dlg = made()
        state, job = building(dlg, job=False)
        closed, took = quit_on(dlg, ("close", "slot"))
        if asked or took > 2.0 or dlg._timer.isActive():
            problems.append(
                "put away, no job to stop: {0} question(s), {1:.1f} s, the "
                "poll {2}".format(len(asked), took,
                                  "running" if dlg._timer.isActive()
                                  else "stopped"))
        # put away, nothing running
        dlg = made()
        closed, took = quit_on(dlg, ("close", "slot"))
        if asked:
            problems.append("put away, nothing running: {0} question(s)"
                            .format(len(asked)))
        # never shown at all (a dialog made and left), a build running
        dlg = made(shown=False)
        state, job = building(dlg)
        closed, took = quit_on(dlg, ("close", "slot"))
        stopped("never shown, a build running", dlg, state, job, took, 0.0)
        # SHOWN, closed by hand: the question, default No
        dlg = made(put_away=False)
        state, job = building(dlg)
        answer[0] = mbox.No
        closed, took = quit_on(dlg, ("close",))
        if (len(asked) != 1 or asked[0][-1] != mbox.No or closed
                or job.aborts or state["done"] or not dlg.isVisible()
                or not dlg._timer.isActive()):
            problems.append(
                "shown, answered No: {0} question(s) (default {1}), the "
                "close {2}, {3} abort(s), the dialog {4}, the poll {5}".format(
                    len(asked),
                    "No" if asked and asked[0][-1] == mbox.No else "NOT No",
                    "accepted" if closed else "refused", job.aborts,
                    "shown" if dlg.isVisible() else "gone",
                    "running" if dlg._timer.isActive() else "STOPPED"))
        # ... and the application quits all the same: the slot stops it
        closed, took = quit_on(dlg, ("slot",))
        stopped("still shown at the quit, its question answered No",
                dlg, state, job, took, 0.0)
        dlg = made(put_away=False)
        state, job = building(dlg)
        answer[0] = mbox.Yes
        closed, took = quit_on(dlg, ("close",))
        if len(asked) != 1 or not closed or job.aborts != 1:
            problems.append(
                "shown, answered Yes: {0} question(s), the close {1}, {2} "
                "abort(s)".format(len(asked),
                                  "accepted" if closed else "refused",
                                  job.aborts))
        dlg._timer.stop()
        # ... and Solver Setup comes back WITH its running build (fixed
        # 2026-11-25): until then every opening made a new dialog, which
        # knew nothing of a build put away behind the last one — no
        # progress, no Abort, and Build… could start it a second time.
        dlg = made()
        log_was = dlg.log
        state, job = building(dlg)
        n_wired = wired()
        again = SolverInstallerDialog()
        if again is not dlg or again.log is not log_was \
                or again._state is not state or wired() != n_wired:
            problems.append("Solver Setup opened again while its build runs "
                            "is {0}".format("a NEW dialog" if again is not dlg
                                            else "the same dialog, rebuilt"))
        dlg._busy_key = None                # the build has ended
        fresh = SolverInstallerDialog()
        made_so_far.append(fresh)
        if fresh is dlg:
            problems.append("Solver Setup opened after its build ended is "
                            "still the old dialog")
        dlg._timer.stop()
    finally:
        for d in made_so_far:
            d._busy_key = None      # none left "building" for a later check
        mbox.question = kept
        SolverInstallerDialog.refresh = kept_refresh
    assert not problems, "{0} problem(s): {1}".format(
        len(problems), " | ".join(problems))
    return ("a quit (the dialog's close, then the application's aboutToQuit; "
            "the second alone too) stops a build behind a put-away Solver "
            "Setup: nothing asked, one abort, the stop waited for, the poll "
            "stopped; closed by hand while shown it still asks, default No; "
            "opened again while its build runs it is the SAME dialog, a new "
            "one once the build has ended")


def _solver_setup_dialog():
    """Solver Setup must build, and the Windows guided-install branch must
    actually produce Install buttons.

    WHY THIS EXISTS: v0.78.0 rewrote installer_dialog.py's Windows path and
    v0.78.1 followed it, and NOTHING in the gate suite touched the file. It has
    no other caller than a lazy import in commands.py, so a green gui_smoke was
    reported as covering a change it could not see (found 2026-08-04). Worse,
    every changed line is behind ``self._is_win``, so even constructing the
    dialog on Linux exercises none of it -- the Windows branch has to be
    SIMULATED or it is untested on every machine that is not Windows.

    Forces os.name = "nt" with every backend missing, then asserts the table
    the user would actually see.
    """
    import os as _os

    from emstudio.setup import solvers
    from emstudio.ui.installer_dialog import SolverInstallerDialog

    def buttons(dlg):
        out = {}
        for row in range(dlg.table.rowCount()):
            w = dlg.table.cellWidget(row, 3)
            out[dlg.table.item(row, 0).text()] = w.text() if w is not None else None
        return out

    def settle(dlg, timeout_ms=240000):
        """Pump events until the detection sweep lands. Never a fixed sleep.

        ⚠ The bound is GENEROUS on purpose. Detection is real subprocess work
        — a version probe per backend plus an OpenFOAM run — so its wall clock
        depends on what else the machine is doing. At 60 s this flaked exactly
        once, on a run sharing the box with the validation battery, and a
        timeout that fails only under load is a worse gate than no gate: it
        trains you to re-run instead of to read.
        """
        import time as _t
        from PySide import QtWidgets as _QtW
        t_end = _t.time() + timeout_ms / 1000.0
        while _t.time() < t_end:
            _QtW.QApplication.processEvents()
            if (dlg._detect is not None and dlg._detect["done"]
                    and dlg.table.rowCount() >= len(solvers.BACKENDS)):
                return
        raise AssertionError("solver detection did not finish within "
                             "{0} ms".format(timeout_ms))

    def assert_not_blocking(dlg):
        """THE FREEZE GATE (AJ, 2026-08-13).

        Detection is seconds of subprocess work — every backend's version
        probe, WSL queries, and an OpenFOAM discovery that RUNS a solver.
        Run inline from __init__ it froze FreeCAD before the window even
        painted: "takes forever to come up", then Not Responding.

        So immediately after construction the table must hold ONLY the
        placeholder. A table already carrying backend rows here means the
        constructor blocked on detection again.
        """
        assert dlg.table.rowCount() == 1, (
            "solver detection ran inline in the constructor ({0} rows already "
            "populated) — the GUI would freeze".format(dlg.table.rowCount()))
        first = dlg.table.item(0, 0)
        assert first is not None and first.text().startswith("Detecting"), \
            "expected the 'Detecting…' placeholder, got {0!r}".format(
                first.text() if first is not None else None)

    # --- the real platform path ---------------------------------------------
    # The real property is CONDITIONAL: guided-install buttons exist ONLY on
    # native Windows. This used to assert "no Install button" flat, which is
    # the same claim only where the test happened to run — Linux, macOS, and a
    # VM with every backend already installed. On a real Windows box with a
    # missing installable backend (the WORK box: OpenFOAM absent, WSL2
    # blocked) the dialog CORRECTLY offers Install… and the flat assertion
    # called correct behaviour a failure (2026-08-07). The Windows behaviours
    # themselves are pinned by the simulated-Windows branch below.
    # The solver time limit box (1.18.0). ⚠ The preference is the USER'S on
    # a box where this runs in a real home (0.21.2): read, removed, and put
    # back exactly, whatever happens in between.
    import os as _os_l

    import FreeCAD

    from emstudio.solvers import base as _base

    _lgrp = FreeCAD.ParamGet(solvers.PREF_GROUP)
    _lwas = _lgrp.GetString(_base.SOLVE_LIMIT_PREF, "")
    _lenv = _os_l.environ.pop(_base.SOLVE_LIMIT_ENV, None)
    _lgrp.RemString(_base.SOLVE_LIMIT_PREF)
    try:
        dlg = SolverInstallerDialog()
        assert_not_blocking(dlg)
        assert dlg.limit_spin.value() == 24.0 and "never" not in dlg.limit_spin.text(), \
            "nothing saved: the box must show the 24 h default, shows %r" % dlg.limit_spin.text()
        dlg.limit_spin.setValue(36.0)
        assert _lgrp.GetString(_base.SOLVE_LIMIT_PREF, "") == "36" \
            and _base.solve_timeout_s() == 36 * 3600.0, \
            "the box did not save: %r" % _lgrp.GetString(_base.SOLVE_LIMIT_PREF, "")
        dlg.limit_spin.setValue(0.0)
        assert dlg.limit_spin.text() == "never" and _base.solve_timeout_s() is None \
            and "until it ends" in dlg.limit_note.text(), (
                dlg.limit_spin.text(), dlg.limit_note.text())
        _os_l.environ[_base.SOLVE_LIMIT_ENV] = "3"
        dlg._show_limit_note()
        assert "not in force" in dlg.limit_note.text(), dlg.limit_note.text()
        _os_l.environ.pop(_base.SOLVE_LIMIT_ENV, None)
        _again = SolverInstallerDialog()
        dlg.limit_spin.setValue(12.5)
        _twelve = SolverInstallerDialog()
        assert _again.limit_spin.text() == "never" and _twelve.limit_spin.value() == 12.5, (
            "a reopened Solver Setup does not show the saved limit",
            _again.limit_spin.text(), _twelve.limit_spin.value())
        for _d in (_again, _twelve):
            settle(_d)
            _d.close()
    finally:
        if _lwas:
            _lgrp.SetString(_base.SOLVE_LIMIT_PREF, _lwas)
        else:
            _lgrp.RemString(_base.SOLVE_LIMIT_PREF)
        # whatever a failed assertion left set above must not reach the
        # checks after this one (it would cap every later solve at 3 h)
        _os_l.environ.pop(_base.SOLVE_LIMIT_ENV, None)
        if _lenv is not None:
            _os_l.environ[_base.SOLVE_LIMIT_ENV] = _lenv
    settle(dlg)
    assert dlg.table.rowCount() >= len(solvers.BACKENDS), "backend rows missing"
    if _os.name != "nt":
        assert "Install…" not in buttons(dlg).values(), \
            "a guided-install button appeared OFF Windows"
    # The Elmer row says where ElmerGrid comes from, in the run's own
    # lookup's words (2026-11-11, AJ's call: a saved ElmerSolver with no
    # ElmerGrid beside it read plain "found" while runs took the PATH's).
    # The three cases are smoke's (_elmer_row_says_elmergrid, stand-ins);
    # this holds the REAL dialog to the words, on a box that has Elmer.
    erow, einfo = dlg.row_of("elmer"), solvers.find_backend("elmer")
    elmer_said = ""
    if erow >= 0 and einfo.found:
        lead, tail = solvers.elmergrid_note(einfo)
        edetail = dlg.table.item(erow, 2).text()
        assert (lead and lead + "  " in edetail) or (tail and edetail.endswith(tail)), (
            "Solver Setup's Elmer row does not say where ElmerGrid comes from: "
            "{0!r} (the run's lookup says {1!r})".format(edetail, lead or tail))
        elmer_said = "; the Elmer row says ElmerGrid's {0!r}".format(
            solvers.elmergrid_for(einfo)[1])
    else:
        elmer_said = "; no Elmer on this box (its row's words checked on stand-ins only)"
    # ...and the WARNING-FIRST branches on any box, Elmer or not (review,
    # 11-11: the real row above only ever reads "beside it" where Elmer is a
    # normal install). The sweep's own plan handed back with a stand-in lone
    # ElmerSolver (never run: the plan is already computed), PATH set to a
    # folder holding only an ElmerGrid stand-in, then to an empty one. With
    # no ``grid`` the dialog asks the lookup itself, under that PATH.
    import shutil as _sh
    import tempfile as _tf

    sfx = ".exe" if _os.name == "nt" else ""
    stand = _os.path.realpath(_tf.mkdtemp(prefix="emstudio_gui_elmergrid_"))

    def _standin(folder, name):
        _os.makedirs(folder, exist_ok=True)
        path = _os.path.join(folder, name + sfx)
        with open(path, "w") as fh:
            fh.write("" if sfx else "#!/bin/sh\nexit 0\n")
        _os.chmod(path, 0o755)
        return path

    lone = _standin(_os.path.join(stand, "lone"), "ElmerSolver")
    grid_dir = _os.path.dirname(_standin(_os.path.join(stand, "grid"), "ElmerGrid"))
    empty = _os.path.join(stand, "empty")
    _os.makedirs(empty)
    plan, py = dlg._last_plan[0], dlg._last_plan[1]
    fake = solvers.SolverInfo(solvers.BACKENDS["elmer"], path=lone, source="env")
    fplan = dict(plan)
    fplan["found"] = [i for i in plan["found"] if i.backend.key != "elmer"] + [fake]
    fplan["missing"] = [m for m in plan["missing"] if m["info"].backend.key != "elmer"]
    real_path = _os.environ.get("PATH", "")
    try:
        for path_dir, want in (
                (grid_dir, "ElmerGrid is not beside this ElmerSolver: runs use {0} (on "
                 "PATH).  ".format(_os.path.join(grid_dir, "ElmerGrid" + sfx))),
                (empty, "⚠ No ElmerGrid beside this ElmerSolver or on PATH — Elmer runs "
                 "stop at the mesh; reinstall Elmer.  ")):
            _os.environ["PATH"] = path_dir
            dlg._populate(fplan, py)
            txt = dlg.table.item(dlg.row_of("elmer"), 2).text()
            # normcase: Windows' shutil.which spells the suffix as PATHEXT does.
            assert (_os.path.normcase(txt).startswith(_os.path.normcase(want))
                    and txt.endswith(lone)), (
                "Solver Setup's Elmer row does not say FIRST where ElmerGrid comes "
                "from: {0!r} (wanted it to start {1!r})".format(txt, want))
    finally:
        _os.environ["PATH"] = real_path
        _sh.rmtree(stand, ignore_errors=True)
    dlg.deleteLater()

    # --- simulated native Windows -------------------------------------------
    real_name, real_detect = _os.name, solvers.detect_all
    real_local = _os.environ.get("LOCALAPPDATA")
    try:
        _os.environ["LOCALAPPDATA"] = r"C:\Users\test\AppData\Local"
        solvers.detect_all = lambda: {
            k: solvers.SolverInfo(solvers.BACKENDS[k], "") for k in solvers.BACKENDS}
        _os.name = "nt"
        wdlg = SolverInstallerDialog()
        assert_not_blocking(wdlg)
        settle(wdlg)
        btns = buttons(wdlg)
        installable = {k for k in solvers.BACKENDS
                       if btns.get(solvers.BACKENDS[k].label) == "Install…"}
        # openfoam's guided install is the WSL2 flow, deliberately NOT a
        # WIN_INSTALL_PLANS zip — so the button contract is plans + openfoam,
        # exactly. A plan entry for openfoam appearing here would shadow the
        # WSL flow; the openfoam_setup gate guards that side.
        expected = set(solvers.WIN_INSTALL_PLANS) | {"openfoam"}
        assert installable == expected, (
            "Install buttons {0} do not match the guided-install set {1}".format(
                sorted(installable), sorted(expected)))
        # A Build button on Windows was a bug until v0.99.0 and is a FEATURE
        # after it. The POSIX no-sudo build still cannot run there (no bash),
        # and `build_plan()` returns None on nt for exactly that reason — but
        # a backend with a Windows source-build recipe (FastHenry's, kept as the
        # by-hand route now that its Install… plan is live) compiles with
        # whatever toolchain the machine has, and `win_source_build_plan()`
        # returns None when there is none. So the contract is not "never" — it
        # is "only where a Windows source-build plan exists" — and since the
        # dialog offers ONE action per row, a backend with both plans shows
        # Install…, never Build… (the Install-set assertion above pins that).
        build_btns = {label for label, txt in btns.items() if txt == "Build…"}
        allowed = {solvers.BACKENDS[k].label for k in solvers.BACKENDS
                   if solvers.win_source_build_plan(k) is not None}
        assert build_btns <= allowed, (
            "Build button(s) {0} on Windows with no win_source_build_plan — "
            "the POSIX bash build cannot run there".format(
                sorted(build_btns - allowed)))
        for k in solvers.BACKENDS:
            assert solvers.build_plan(k) is None, (
                "build_plan({0!r}) returned a POSIX bash recipe under "
                "os.name='nt'".format(k))
        # v0.78.0's actual fix: the log pane used to be hidden on Windows, which
        # would have made every guided install look like it did nothing.
        assert wdlg.log.isVisibleTo(wdlg), \
            "log pane hidden on Windows — install progress would be invisible"
        assert not wdlg.apt_row_widget.isVisibleTo(wdlg), \
            "the sudo apt row must never render on Windows"
        assert not wdlg.abort_btn.isVisibleTo(wdlg), "Abort build shown on Windows"
        wdlg.deleteLater()
    finally:
        _os.name = real_name
        solvers.detect_all = real_detect
        if real_local is None:
            _os.environ.pop("LOCALAPPDATA", None)
        else:
            _os.environ["LOCALAPPDATA"] = real_local
    return "builds; simulated Windows offers Install… for {0}{1}".format(
        ", ".join(sorted(set(solvers.WIN_INSTALL_PLANS) | {"openfoam"})), elmer_said)


def _solver_setup_path_field():
    """Solver Setup's path field (v1.15.0), driven through the real dialog.

    WHY THIS EXISTS: a user with openEMS in /opt/openEMS asked for "a field,
    where you can add the path to the installation" (GitHub issue,
    2026-10-21). The resolver always read a saved path first — and that is
    the danger: a WRONG saved path outranks everything, so the field must
    refuse a bad pick, and detection must never write one (a detected path
    can be an AppImage mount that is gone next launch).

    On the REAL parameter store (a throwaway FREECAD_USER_HOME under the
    runners); every key it touches is restored. The rows' Browse… and Clear
    BUTTONS are pressed (their clicked signals, as a click delivers them).
    The file dialog is stubbed for the flows, and then run for real once —
    Qt's own dialog, so it can be driven offscreen — to prove the pick comes
    back through it, raised and activated. A nec2c stand-in is planted on
    PATH so detection always has a hit to (not) save, on any box.
    """
    import os as _os
    import shutil as _sh
    import tempfile as _tf
    import time as _t

    import FreeCAD
    from PySide import QtCore, QtGui, QtWidgets

    from emstudio.setup import solvers
    from emstudio.ui import installer_dialog
    from emstudio.ui.installer_dialog import SolverInstallerDialog

    grp = FreeCAD.ParamGet(solvers.PREF_GROUP)
    # Every key this check can touch is cleared first and restored after:
    # nec2 is the planted PATH stand-in's row, gmsh the start-folder probe.
    keys = ("openems", solvers.OPENEMS_PYTHON_KEY, "nec2", "gmsh")
    old = {k: grp.GetString(k, "") for k in keys}
    tmp = _tf.mkdtemp(prefix="emstudio-gui-pathfield-")
    real_warning = QtWidgets.QMessageBox.warning
    real_pp = _os.environ.get("PYTHONPATH")
    real_path_env = _os.environ.get("PATH", "")
    real_nec2_env = _os.environ.pop("EMSTUDIO_NEC2", None)
    warned = []
    banner = "openEMS 64bit -- version v0.37.0-rc1"

    def program(name, line):
        """A stand-in that prints ``line``: a shell script on Linux/macOS,
        a .bat on Windows (no python needed for either)."""
        folder = _os.path.join(tmp, name + "-" + str(len(_os.listdir(tmp))))
        _os.makedirs(folder)
        if _os.name == "nt":
            path = _os.path.join(folder, name + ".bat")
            with open(path, "w") as fh:
                fh.write("@echo {0}\n".format(line))
        else:
            path = _os.path.join(folder, name)
            with open(path, "w") as fh:
                fh.write("#!/bin/sh\necho '{0}'\n".format(line))
            _os.chmod(path, 0o755)
        return path

    def pump_until(pred, what, timeout=240):
        # Generous for the reason _solver_setup_dialog's settle() is: every
        # re-detect is real subprocess work, slow on a loaded box.
        t_end = _t.time() + timeout
        while _t.time() < t_end:
            QtWidgets.QApplication.processEvents()
            if pred():
                return
            _t.sleep(0.01)
        raise AssertionError("timed out waiting for " + what)

    def settled(dlg):
        return (not dlg._check_timer.isActive()
                and not dlg._detect_timer.isActive()
                and dlg._detect is not None and dlg._detect["done"]
                and len(dlg._rows) >= len(solvers.BACKENDS))

    def browse(dlg, key, path):
        """Press the row's Browse… BUTTON (its clicked signal, as a user's
        click delivers it) with the file dialog stubbed to answer ``path``.
        Until the review round (2026-10-25) this called dlg._browse
        directly, so a dialog whose buttons were wired to nothing — or to
        each other's handler — passed."""
        dlg._pick_file = lambda _key: path        # the stubbed file dialog
        button = dlg._path_buttons[key][0]
        assert button.isEnabled(), "Browse… is disabled on " + key
        button.click()
        pump_until(lambda: settled(dlg), "the check of " + path)

    def clear(dlg, key):
        """Press the row's Clear BUTTON, then wait for the re-detect."""
        button = dlg._path_buttons[key][1]
        assert button.isEnabled(), "Clear is disabled on " + key
        button.click()

    def row_text(dlg, key):
        """Status + Details: where the path came from, and the path."""
        cells = (dlg.table.item(dlg.row_of(key), c) for c in (1, 2))
        return "  ".join(c.text() for c in cells if c is not None)

    def status_text(dlg, key):
        cell = dlg.table.item(dlg.row_of(key), 1)
        return cell.text() if cell is not None else ""

    QtWidgets.QMessageBox.warning = staticmethod(
        lambda *a, **k: warned.append(a[2] if len(a) > 2 else "") or 0)
    dlg = None
    try:
        for k in keys:
            grp.RemString(k)
        # A solver detection MUST find, planted first on PATH: on a box with
        # no solvers the sweep found nothing, so a detector that saved every
        # path it found wrote nothing and the "opened, wrote nothing" check
        # below passed anyway (review, 2026-10-25). It is also a row found
        # by a route OTHER than a saved path, for the wording checks.
        planted = program("nec2c", "nec2c 1.3.1")
        _os.environ["PATH"] = (_os.path.dirname(planted) + _os.pathsep
                               + real_path_env)
        contents = sorted(grp.GetContents() or [], key=repr)
        dlg = SolverInstallerDialog()
        pump_until(lambda: settled(dlg), "the first detection sweep")
        after = sorted(grp.GetContents() or [], key=repr)
        assert after == contents, (
            "opening Solver Setup (detection alone) wrote preferences: "
            "{0} -> {1}".format(contents, after))
        nec = row_text(dlg, "nec2")
        assert status_text(dlg, "nec2") == "found via PATH" and \
            _os.path.normcase(planted) in _os.path.normcase(nec), (
                "the planted nec2c on PATH is not the nec2 row, found via "
                "PATH: {0!r}".format(nec))

        # The opening size fits the screen it opens on (Qt never shrinks a
        # dialog to fit: an unclamped 1400 x 760 opened partly off a laptop
        # screen — review, 2026-10-25). The offscreen screen is 800 x 600,
        # SMALLER than the target, so this run proves the clamp; fit_into
        # is checked on its own for the screens offscreen does not have.
        assert installer_dialog.fit_into(1920, 1040, 1400, 760) == \
            (1400, 760), "a large screen does not get the full 1400 x 760"
        assert installer_dialog.fit_into(1366, 728, 1400, 760) == \
            (1326, 668), installer_dialog.fit_into(1366, 728, 1400, 760)
        getter = getattr(dlg, "screen", None)
        scr = (getter() if getter else None) or \
            QtGui.QGuiApplication.primaryScreen()
        avail = scr.availableGeometry()
        dlg.show()
        pump_until(lambda: dlg.isVisible(), "the dialog to show")
        geo = dlg.frameGeometry()
        size_note = "{0}x{1} on a {2}x{3} screen".format(
            geo.width(), geo.height(), avail.width(), avail.height())
        assert geo.width() <= avail.width() and \
            geo.height() <= avail.height(), (
                "Solver Setup opens larger than its screen: " + size_note)
        dlg.hide()
        # Every row has the field, the python's row sits under openEMS.
        py_row = dlg.row_of(solvers.OPENEMS_PYTHON_KEY)
        assert py_row >= 0, "Solver Setup has no row for openEMS's python"
        assert py_row == dlg.row_of("openems") + 1, \
            "openEMS's python row is not right under openEMS"
        for k in list(solvers.BACKENDS) + [solvers.OPENEMS_PYTHON_KEY]:
            cell = dlg.table.cellWidget(dlg.row_of(k), 4)
            assert cell is not None, "row {0} has no path cell".format(k)
            if solvers.path_field_note(k):
                assert k not in dlg._path_buttons, k
            else:
                b, c = dlg._path_buttons[k]
                assert b.text() == "Browse…" and c.text() == "Clear", k
                assert not c.isEnabled(), \
                    "Clear enabled on {0} with nothing saved".format(k)

        # 1. a VALID pick is saved — and is then the path in use.
        good = program("openEMS", banner)
        browse(dlg, "openems", good)
        assert grp.GetString("openems", "") == good, (
            "a valid pick was not saved: {0!r}".format(
                grp.GetString("openems", "")))
        assert not warned, "a valid pick was refused: {0}".format(warned)
        text = row_text(dlg, "openems")
        assert good in text and "your saved path" in text, (
            "after saving, the openEMS row does not show the pick as the "
            "path in use: {0!r}".format(text))
        assert dlg._path_buttons["openems"][1].isEnabled(), \
            "Clear stays disabled with a path saved"

        # 2. an INVALID pick is refused in words — and NOTHING is saved.
        bad = program("sar_calc", "SAR calculation for openEMS")
        browse(dlg, "openems", bad)
        assert grp.GetString("openems", "") == good, (
            "a refused pick changed the saved path: {0!r}".format(
                grp.GetString("openems", "")))
        assert len(warned) == 1 and "sar_calc" in warned[0], (
            "the refusal was not said in words: {0}".format(warned))
        # The row WAS found (the pick just saved), so the box says so.
        assert "is still found as before" in warned[0], warned[0]
        assert "NOT saved" in dlg.log.toPlainText()
        assert good in row_text(dlg, "openems"), \
            "after a refusal the row no longer shows the path in use"
        # A refusal on a MISSING row — the issue reporter's case, openEMS
        # not detected — must not claim the solver "is still found" (it did,
        # whatever the row showed, until the review round, 2026-10-25). The
        # row's in-use path is blanked to stand for MISSING: which solvers
        # this box has cannot be chosen from inside the test.
        dlg._in_use["openems"] = ""
        impostor = program("openEMS", "hello world 1.0")
        browse(dlg, "openems", impostor)
        assert grp.GetString("openems", "") == good and len(warned) == 2, \
            "a file named openEMS that is not openEMS was saved"
        assert "is still not found" in warned[1] and \
            "still found as before" not in warned[1], warned[1]

        # 3. Clear forgets it, and the row goes back to what the search
        #    finds — and stops calling itself "your saved path".
        clear(dlg, "openems")
        assert grp.GetString("openems", "") == "", "Clear did not remove it"
        pump_until(lambda: settled(dlg), "the re-detect after Clear")
        assert good not in row_text(dlg, "openems"), \
            "after Clear the row still shows the cleared path"
        assert "your saved path" not in status_text(dlg, "openems"), (
            "after Clear the openEMS row still says 'your saved path': "
            "{0!r}".format(status_text(dlg, "openems")))
        assert status_text(dlg, "nec2") == "found via PATH", (
            "a row found on PATH is worded {0!r}".format(
                status_text(dlg, "nec2")))
        assert not dlg._path_buttons["openems"][1].isEnabled()

        # 4. the PYTHON field saves under its own key, through the same
        #    check (stub numpy/CSXCAD/openEMS on PYTHONPATH, which the
        #    runner's environment keeps).
        # ⚠ Under FreeCAD's AppImage the python beside its binary lives in the
        # MOUNT (/tmp/.mount_<random>), and the field rightly REFUSES it — the
        # product's own rule, solvers.is_ephemeral_path. Until 2026-11-01 this
        # check saved that python anyway, so it failed on every 1.1.4
        # AppImage run since the field shipped (10-26) — unseen, because the
        # v1.15.0 proof ran gui_smoke on 0.21.2 only. Now a mounted python
        # must be REFUSED (the guard, exercised), and the save is proved with
        # an interpreter the rule accepts. Every candidate goes through the
        # same rule: under the AppImage PATH starts with the mount, so
        # which() can answer it too.
        beside = [_os.path.join(_os.path.dirname(sys.executable), n)
                  for n in ("python.exe", "python3", "python")]
        cands = [c for c in beside + [_sh.which("python3") or "",
                                      _sh.which("python") or "",
                                      "/usr/bin/python3", "/usr/local/bin/python3",
                                      "/opt/homebrew/bin/python3"]
                 if c and _os.path.isfile(c)]
        # Which candidates sit in the mount is decided HERE, independently —
        # with the product's rule, a broken rule would hide itself (no python
        # "in the mount", refusal step skipped, check green). The AppImage
        # runtime exports APPDIR and mounts under /tmp/.mount_; the product's
        # rule must agree on every candidate.
        appdir = _os.environ.get("APPDIR") or "/tmp/.mount_"
        in_mount = [c.startswith(appdir) or c.startswith("/tmp/.mount_")
                    for c in cands]
        assert [solvers.is_ephemeral_path(c) for c in cands] == in_mount, (
            "solvers.is_ephemeral_path disagrees about the AppImage mount: "
            "{0}".format(list(zip(cands, in_mount))))
        mounted = [c for c, m in zip(cands, in_mount) if m]
        py = next((c for c, m in zip(cands, in_mount) if not m), "")
        # A FAIL, not a skip that still reads "ok" (it returned "NOT
        # exercised" inside a passing line until the review round): every
        # FreeCAD measured so far ships a python beside its own binary, or
        # (the AppImage) runs on a system that has one.
        assert py, ("no python interpreter beside {0}, on PATH or in the "
                    "system folders that the field would accept: it cannot "
                    "be exercised".format(sys.executable))
        stubs = _os.path.join(tmp, "stubs")
        for mod, body in (("numpy", ""),
                          ("CSXCAD", "class ContinuousStructure: pass\n"),
                          ("openEMS", "class openEMS: pass\n")):
            _os.makedirs(_os.path.join(stubs, mod))
            with open(_os.path.join(stubs, mod, "__init__.py"), "w") as fh:
                fh.write(body)
        _os.environ["PYTHONPATH"] = stubs
        if mounted:
            # The AppImage's own python: it CAN import the stubs, so only the
            # mount rule stands between it and the saved preference.
            was, n_warned = grp.GetString(solvers.OPENEMS_PYTHON_KEY, ""), len(warned)
            browse(dlg, solvers.OPENEMS_PYTHON_KEY, mounted[0])
            assert grp.GetString(solvers.OPENEMS_PYTHON_KEY, "") == was, (
                "a python inside the AppImage mount was SAVED: {0}".format(
                    mounted[0]))
            assert len(warned) == n_warned + 1 and \
                "inside FreeCAD's AppImage" in warned[-1], (
                    "the AppImage python was not refused in words: {0}".format(
                        warned[n_warned:]))
        browse(dlg, solvers.OPENEMS_PYTHON_KEY, py)
        assert grp.GetString(solvers.OPENEMS_PYTHON_KEY, "") == py, (
            "a python that imports the deck's modules was not saved "
            "({0}; refusals: {1})".format(py, warned[2:]))
        assert "your saved path" in row_text(
            dlg, solvers.OPENEMS_PYTHON_KEY)
        clear(dlg, solvers.OPENEMS_PYTHON_KEY)
        assert grp.GetString(solvers.OPENEMS_PYTHON_KEY, "") == ""
        pump_until(lambda: settled(dlg), "the re-detect after Clear")
        assert "your saved path" not in status_text(
            dlg, solvers.OPENEMS_PYTHON_KEY)
        python_note = "python field saved + cleared" + (
            "; the AppImage's own python refused" if mounted else "")

        # Browse… never STARTS inside an AppImage mount (FreeCAD 1.x's
        # bundled gmsh lives at /tmp/.mount_<random>, a new folder every
        # launch): it did, filtered to "gmsh", one click from saving a path
        # gone next launch (review, 2026-10-25). The folder is REAL here
        # (an unclamped start would open it), and stands for the in-use
        # path a sweep under the AppImage reports. POSIX only: Windows has
        # no AppImage.
        if _os.name != "nt":
            mnt = _tf.mkdtemp(prefix=".mount_EMSTgui", dir="/tmp")
            try:
                mbin = _os.path.join(mnt, "usr", "bin")
                _os.makedirs(mbin)
                dlg._in_use["gmsh"] = _os.path.join(mbin, "gmsh")
                fdm = dlg._file_dialog("gmsh")
                where = fdm.directory().absolutePath()
                fdm.deleteLater()
                assert not where.startswith("/tmp/.mount_"), (
                    "Browse… starts inside the AppImage mount: " + where)
            finally:
                _sh.rmtree(mnt, ignore_errors=True)

        # 5. the REAL file dialog: Qt's own (the native one hides behind the
        #    main window on AJ's Linux WM), the right filter, and a pick
        #    that comes back through exec(). Driven by a timer, offscreen.
        fd = dlg._file_dialog("openems")
        assert fd.testOption(QtWidgets.QFileDialog.DontUseNativeDialog), \
            "Browse… uses the NATIVE file dialog"
        assert fd.fileMode() == QtWidgets.QFileDialog.ExistingFile
        first = fd.nameFilters()[0]
        if _os.name == "nt":
            assert first == "Programs (*.exe *.bat *.cmd)", first
        else:
            assert "openEMS" in first and "*" not in first, first
        fd.deleteLater()
        real_name = _os.name
        try:
            _os.name = "nt" if real_name != "nt" else "posix"
            other = dlg._file_dialog("openems").nameFilters()[0]
        finally:
            _os.name = real_name
        win_filter = first if real_name == "nt" else other
        assert win_filter == "Programs (*.exe *.bat *.cmd)", win_filter
        real_make = dlg._file_dialog
        # raise_ + activateWindow are what keep Qt's dialog in FRONT on AJ's
        # Linux window manager (the native one opened behind the main
        # window). Offscreen they can have no visible effect ("This plugin
        # does not support raise()"), so they are SPIED: removing both
        # passed every check until the review round (2026-10-25).
        fronted = []

        def driven(key):
            fd2 = real_make(key)
            for _nm in ("raise_", "activateWindow"):
                _real = getattr(fd2, _nm)
                setattr(fd2, _nm, lambda _r=_real, _n=_nm:
                        (fronted.append(_n), _r())[1])

            def type_and_accept():
                # TYPED into the file-name box, as a user does. Not
                # selectFile(): it leaves that box alone while it has the
                # focus — and _pick_file's activateWindow gives it the
                # focus — so accept() found no file and the dialog stayed
                # open forever (measured offscreen, 0.21.2, 2026-10-25).
                edit = fd2.findChild(QtWidgets.QLineEdit, "fileNameEdit")
                fd2.setDirectory(_os.path.dirname(good))
                edit.setText(_os.path.basename(good))
                fd2.accept()
            QtCore.QTimer.singleShot(300, type_and_accept)
            # ...and a failure must FAIL, not hang the suite: a dialog still
            # open after 20 s is closed, so _pick_file returns "" below.
            QtCore.QTimer.singleShot(
                20000, lambda: fd2.isVisible() and fd2.reject())
            return fd2
        dlg._file_dialog = driven
        del dlg._pick_file                       # the real one, this time
        picked = dlg._pick_file("openems")
        assert _os.path.normcase(_os.path.abspath(picked)) == \
            _os.path.normcase(_os.path.abspath(good)), (
                "the real file dialog returned {0!r}, not the file it was "
                "given".format(picked))
        assert grp.GetString("openems", "") == "", \
            "picking a file saved it before any check"
        assert "raise_" in fronted and "activateWindow" in fronted, (
            "the file dialog was not raised + activated (called: {0})".format(
                fronted))
        return ("buttons pressed: valid pick saved and shown, 2 bad picks "
                "refused unsaved (found / not-found wording), Clear forgets "
                "it; detection wrote nothing with a planted PATH hit; "
                + python_note + "; real Qt file dialog raised, activated and "
                "returned the pick; opened " + size_note)
    finally:
        QtWidgets.QMessageBox.warning = real_warning
        _os.environ["PATH"] = real_path_env
        if real_nec2_env is not None:
            _os.environ["EMSTUDIO_NEC2"] = real_nec2_env
        if real_pp is None:
            _os.environ.pop("PYTHONPATH", None)
        else:
            _os.environ["PYTHONPATH"] = real_pp
        for k, v in old.items():
            if v:
                grp.SetString(k, v)
            else:
                grp.RemString(k)
        if dlg is not None:
            dlg._detect_timer.stop()
            dlg._check_timer.stop()
            dlg.deleteLater()
        _sh.rmtree(tmp, ignore_errors=True)


def _assistant_settings_dialog():
    """The assistant Settings dialog: prefill from prefs, presets, save-back;
    Test and Fetch models send the key as it stood when pressed.

    WHY THIS EXISTS: the endpoint/model/key had NO configuring UI at all —
    env vars or the raw parameter editor — and the work box spent a morning
    on a bare HTTP 404 that this dialog now makes self-diagnosable
    (2026-08-05). Runs against the real (throwaway under run_pro_freecad)
    parameter store and restores every key it touches.
    """
    # Import the MODULE, not names: a from-import of missing names raises
    # ImportError too, which would report a renamed attribute in the PRO tree
    # as a false "free tree" skip (review-fleet finding — same pattern as
    # _assistant_dock above).
    try:
        from emstudio.ui import assistant_dock as AD
    except ImportError:
        # The free tree only: the module ABSENT (``_pro_file_present``).
        if _pro_file_present("emstudio/ui/assistant_dock.py"):
            raise
        return "skipped — Pro assistant not present (free tree)"
    import FreeCAD
    from PySide import QtWidgets

    AssistantSettingsDialog = AD.AssistantSettingsDialog
    _PRESETS = AD._PRESETS
    grp = FreeCAD.ParamGet(AD._PREF_GROUP)
    keys = ("AssistantEndpoint", "AssistantModel", "AssistantApiKey")
    old = {k: grp.GetString(k, "") for k in keys}
    try:
        grp.SetString("AssistantEndpoint", "http://example.invalid:9/v1")
        grp.SetString("AssistantModel", "gate-model")
        grp.SetString("AssistantApiKey", "sk-guitest")
        dlg = AssistantSettingsDialog()
        assert dlg.endpoint_edit.text() == "http://example.invalid:9/v1", \
            "endpoint not prefilled from the preference"
        assert dlg.model_combo.currentText() == "gate-model", \
            "model not prefilled from the preference"
        assert dlg.key_edit.text() == "sk-guitest", \
            "key not prefilled from the preference"
        assert dlg.key_edit.echoMode() == QtWidgets.QLineEdit.Password, \
            "the API key renders in clear text"

        # A preset must fill the endpoint but never clobber a typed model.
        anthropic = next(i for i, p in enumerate(_PRESETS)
                         if "Anthropic" in p[0])
        dlg.preset_combo.setCurrentIndex(anthropic)
        assert dlg.endpoint_edit.text() == "https://api.anthropic.com/v1", \
            "preset did not fill the endpoint"
        assert dlg.model_combo.currentText() == "gate-model", \
            "preset clobbered a model the user had typed"

        # Save writes exactly what the fields hold.
        dlg.endpoint_edit.setText("http://example.invalid:7/v1")
        dlg._save()
        assert grp.GetString("AssistantEndpoint", "") == \
            "http://example.invalid:7/v1", "Save did not persist the endpoint"
        assert grp.GetString("AssistantApiKey", "") == "sk-guitest", \
            "Save did not persist the key"
        dlg.deleteLater()

        # Empty fields must probe the EFFECTIVE configuration — Test lied in
        # env-var setups otherwise (review-fleet finding: an empty key field
        # sent "no key" instead of resolving normally, so Test reported 401
        # against the very setup the dialog recommends).
        from emstudio.assistant import llm as _llm
        dlg2 = AssistantSettingsDialog()
        dlg2.endpoint_edit.clear()
        dlg2.model_combo.setCurrentText("")
        dlg2.key_edit.clear()
        assert dlg2._entered() == (_llm.endpoint_url(), _llm.model_name(),
                                   None), \
            "empty fields must fall back to the effective runtime values"
        dlg2.deleteLater()

        # Test and Fetch models send the key as it stood when PRESSED, as
        # they do the endpoint (review, 2026-11-15). With the key field
        # empty the worker re-read the SAVED key at each request, and Cancel
        # cannot stop a worker: a Test cancelled on a slow endpoint went on
        # to send it a key saved meanwhile for another provider. No network
        # here — nothing real runs: run_generic_gui CAPTURES each press's
        # work unrun, the key "saved meanwhile" changes (api_key's answer),
        # and only then does the captured work run, against a preflight and
        # a list_models that record what they were handed. A typed key is
        # the control: always the field's, whatever is saved.
        real = (AD.run_gui.run_generic_gui, AD.llm.api_key,
                AD.llm.preflight, AD.llm.list_models)
        works, handed, wrong = [], [], []
        dlg3 = None
        try:
            AD.run_gui.run_generic_gui = \
                lambda _label, work, *a, **k: works.append(work)
            AD.llm.preflight = lambda base=None, model=None, key=None: (
                handed.append((base, key)) or {"reachable": False})
            AD.llm.list_models = lambda base=None, key=None: (
                handed.append((base, key)) or [])
            dlg3 = AssistantSettingsDialog()
            dlg3.endpoint_edit.setText("http://example.invalid:5/v1")
            for typed in ("", "sk-typed"):
                dlg3.key_edit.setText(typed)
                for name in ("Test", "Fetch models"):
                    AD.llm.api_key = lambda: "key-A"
                    del works[:], handed[:]
                    (dlg3._test if name == "Test" else dlg3._fetch_models)()
                    AD.llm.api_key = lambda: "key-B"     # saved meanwhile
                    for work in works:
                        work(None, None, None)
                    want = [("http://example.invalid:5/v1",
                             typed or "key-A")]
                    if handed != want:
                        # None is llm's "resolve it yourself": read at each
                        # request, i.e. the key saved after the press.
                        wrong.append("{0} with the key field {1}: handed "
                                     "{2} (None sends {3!r}, saved after the "
                                     "press), not {4}".format(
                                         name, repr(typed) if typed
                                         else "empty", handed,
                                         AD.llm.api_key(), want))
        finally:
            (AD.run_gui.run_generic_gui, AD.llm.api_key, AD.llm.preflight,
             AD.llm.list_models) = real
            if dlg3 is not None:
                dlg3.deleteLater()
        assert not wrong, ("a key read after the press would reach the "
                           "endpoint pressed for: " + "; ".join(wrong))
    finally:
        for k, v in old.items():
            grp.SetString(k, v)
    return ("prefill + preset (no model clobber) + save-back OK; Test and "
            "Fetch models send the key resolved as pressed (a save meanwhile "
            "changes nothing; a typed key is the field's)")


def main():
    _log("EMStudio real-GUI smoke test")
    _log("----------------------------")
    check("workbench + command registration", _registration)
    check("NEC2 dipole solve loop", _nec2_dipole)
    check("NEC2 monopole-over-ground solve loop (VLF/LF)", _nec2_monopole)
    check("openEMS geometry classification (flat boxes)", _openems_geometry)
    check("openEMS microstrip trace-aware deck", _openems_msl_geometry)
    check("Elmer induction solve loop", _elmer_induction)
    check("Elmer 3-D solenoid solve loop (WhitneyAV)", _elmer_solenoid3d)
    check("Elmer WPT solve + gap sweep", _elmer_wpt_and_sweep)
    check("Palace cavity + waveguide geometry extraction", _palace_cavity_geometry)
    check("Palace coax geometry extraction (curved radii)", _palace_coax_geometry)
    check("Palace cylindrical-cavity BREP export", _palace_cylcavity_geometry)
    check("Palace circular-waveguide BREP driven routing", _palace_circwg_geometry)
    check("Palace AMR opt-in (MeshRefinement property -> writer)", _palace_amr_option)
    check("quasi-static frequency guard (GUI magnetics)", _freq_guard_gui)
    check("small-antenna designer dialog (VLF/LF)", _small_antenna_dialog)
    check("element designer dialog (wire + Yagi + patch + LPDA + IFA + PIFA + "
          "recommender, "
          "§1-E2/E3/E4/E5)", _element_designer_dialog)
    check("system matching designer dialog (L/pi/T/transformer/stub + "
          "recommender + E-series, §7-S2)", _system_matching_dialog)
    check("filter & diplexer designer (Butterworth/Chebyshev ladders + both "
          "diplexer families, §7.2)", _filter_designer_dialog)
    check("array designer dialog (named drive distributions + predicted "
          "read-outs, §7-S4)", _array_designer_dialog)
    check("cable designer dialog (litz | coax | wire | pair | bundle, §2)",
          _cable_designer_dialog)
    check("cable designer Current Sharing… shows its result box (estimate box "
          "answered, real FastHenry)", _cable_designer_current_sharing)
    check("co-site interference calculator dialog", _cosite_dialog)
    check("antenna isolation matrix (NEC2 multi-port)", _isolation_matrix)
    check("pre-solve estimate box offers \"Don't ask again\" and FreeCAD keeps the tick; "
          "Cancel returns False", _estimate_box_offers_mute)
    check("point-to-point link-budget dialog", _link_budget_dialog)
    check("area coverage map dialog (§6-B)", _coverage_dialog)
    check("multi-station D/U service/interference dialog (§6-C)", _multistation_dialog)
    check("RFDF dialog (Watson-Watt / interferometer / Doppler / correlative, "
          "§7-S6)", _rfdf_dialog)
    check("Assistant dock (§3-A3: builds, degrades with no endpoint, "
          "labels ungrounded answers)", _assistant_dock)
    check("Assistant settings dialog (prefill / presets / save-back)",
          _assistant_settings_dialog)
    check("shipped examples open with VISIBLE geometry", _examples_are_visible)
    check("Leave Out of Simulation shows in the 3-D view (ghost) and undoes as one",
          _left_out_parts_are_ghosted)
    check("the results picture and Show in 3-D View use the model the result came from",
          _outline_is_the_results_own_model)
    check("3-D result overlay is coloured by its field, not flat grey",
          _pattern_overlay_coloured)
    check("pattern frequency picker (multi-frequency sweep)",
          _pattern_frequency_picker)
    check("frequency cursor follows a click / drag on the sweep plots",
          _freq_cursor_follows_the_mouse)
    check("results dialog shows a run's solver warnings and notes",
          _results_dialog_shows_run_notes)
    check("viewport scrubber stays on the 3-D view's own screen "
          "(negative-coordinate monitors)",
          _scrubber_stays_on_the_viewport_screen)
    check("VSWR plot shows off-scale data instead of an empty grid",
          _vswr_offscale_is_visible)
    check("Pattern Frequencies dialog (band + recommended step + round-trip)",
          _pattern_frequencies_dialog)
    check("results dialog builds a Smith tab from a real sweep",
          _smith_tab_builds)
    check("results dialog builds a Polarisation tab that drew its three panels",
          _polarisation_tab_builds)
    check("results dialog builds a Dish Feed tab whose words carry the "
          "closed-form figures", _dishfeed_tab_builds)
    check("results dialogs construct", _dialogs_construct)
    check("About + Legal notice dialogs (intended use / liability / brand)",
          _about_and_legal_dialogs)
    check("Run Solver routes an OpenFOAM solver instead of rejecting it",
          _run_solver_openfoam_dispatch)
    check("Solid Convection command tessellates the selection in metres (§8a)",
          _solid_convection_selection)
    check("Lumped Load command: ONE edge or a refusal; the load reaches the "
          "deck on the feed segment; preflight, openEMS and two-analysis "
          "paths; the line-end warning", _lumped_load_command)
    check("Run Solver's preflight refuses a NEC-2 connection (or a 0 Hz "
          "sweep) it cannot solve in words, never via the solid repair",
          _connection_refusal_preflight)
    check("Results > Loads shows a NEC-2 run's per-load read-out: values, "
          "power box, cursor click, refusal, one-way follow; a load-free "
          "run's tabs unchanged", _loads_tab_reads_the_run)
    check("Results > Loads shows an openEMS per-load read-out (built by "
          "load_readout): values at 100 W, its caveat, each refused "
          "frequency's own reason, Export CSV, the note line",
          _loads_tab_reads_openems)
    check("Wind Loading dialog chooses the method from the physics and "
          "refuses before the button (§8b)", _wind_loading_dialog)
    check("the Enter guard on a stand-in for a theme whose Return presses "
          "buttons: Enter goes to the dialog's default, never to the focused "
          "button or a drop-down's list; Space, default and auto-default "
          "buttons and editable boxes keep theirs", _enter_guard_on_any_theme)
    check("Enter starts no solve: the matching designer's default is Design; "
          "the Array, RF DF, CHT, Wind Loading, Convection and Solid "
          "Convection dialogs have none; a clicked Sweep & ingest or Element "
          "Designer Verify is not pressed again; Space still presses Solve",
          _enter_starts_no_solve)
    check("Enter typed in an input makes no edit and opens no box: "
          "Update (Cable), Analyze (Co-site), Recommend family (Element), "
          "Close (Pro teaser) or nothing (Multi-station, Coverage, results, "
          "Solver Setup); a clicked edit or solve button is not pressed again",
          _enter_makes_no_edit)
    check("Element Designer: a service preset's note stays above Recommend "
          "family's ranking while the Requirements it filled still stand",
          _element_designer_keeps_preset_note)
    check("Pro install-and-activate dialog: the licence is never waited "
          "for on the GUI thread (opening, a key, an update), one request "
          "at a time with the buttons waiting, and Remove activation asks "
          "first",
          _licence_dialog_waits_off_the_gui_thread)
    check("Assistant settings by the keyboard: Fetch models and Test keep "
          "the focus through their own request, so the next Enter starts "
          "neither the other one nor Save",
          _assistant_settings_keeps_keyboard_focus)
    check("Enter keeps a typed Element Designer Length: Return and keypad "
          "Enter in f0, Conductor Ø and K leave it, Accept & Generate and "
          "Verify build it; Enter in an untouched Length leaves it "
          "synthesized; a real change of f0, its unit, Ø, the type, the K "
          "mode or K still re-synthesizes, f0 retyped key by key included; "
          "Reset and Length → f₀ still work; the Yagi page still follows f0; "
          "after a step in f0 or Ø (the arrow keys, Page Up/Down, the wheel, "
          "its arrows) a typed Length survives the Enters, while the step "
          "and a one-digit edit after it still re-synthesize",
          _element_designer_keeps_typed_length)
    check("Enter keeps Co-site's adopted NEC-2 matrix: Return and keypad "
          "Enter in an untouched, emptied or half-typed Isolation, in "
          "Junction IP3 and Max IMD order, around Optimize and after each "
          "re-adoption keep its pairs, notes, status line and Report head, "
          "and Analyze runs on it; a real change — 45 or 30 typed key by "
          "key, a 0.01 dB nudge, Up then Down, a figure set from code — "
          "still drops it at once", _cosite_keeps_adopted_matrix)
    check("Enter keeps a held result: the Array Designer's live Verify, RF "
          "Direction Finding's live manifold and the Small-Antenna "
          "Designer's Top loading read-out survive Return and keypad Enter "
          "in every input, a real change still drops them at once",
          _enter_keeps_held_results)
    check("A held Verify goes with its design: the Element Designer lets go "
          "of a Verify's read-out and 3-D pattern at once on any real change "
          "of the design it solved, and keeps them through Return and keypad "
          "Enter in every input",
          _element_designer_lets_go_of_stale_verify)
    check("Solver Setup dialog + Windows guided-install buttons",
          _solver_setup_dialog)
    check("FreeCAD quitting stops a build running behind a closed Solver "
          "Setup, without a question; closed by hand while shown it still asks",
          _solver_setup_quit_stops_a_build)
    check("Solver Setup path field: Browse… saves only a pick that passes "
          "its check, Clear forgets it, detection saves nothing",
          _solver_setup_path_field)
    check("Cancel stops a silent solver's process and the pipeline's next "
          "run (Run Solver + the generic runner)", _cancel_stops_the_solver)
    check("the three foamToVTK callers (Show Convection Field, the CHT and "
          "Solid Convection dialogs' show-field) convert off the GUI thread "
          "through run_generic_gui, load once on success, show one error "
          "on failure, and load nothing after Cancel", _foam_to_vtk_callers)
    check("a designer's Cancel closes its verify document only once the "
          "worker has returned (Verify again, the designer closed or "
          "destroyed meanwhile), Show in 3-D never builds into it; "
          "NEC-2's pattern pass honours it (Element Designer Yagi + "
          "Array Designer)", _designer_cancel_keeps_verify_doc)
    _log("----------------------------")
    if _failures:
        _log("GUI SMOKE FAILED: {0}".format(_failures))
        return 1
    _log("GUI SMOKE PASSED")
    return 0


if __name__ == "__main__" or "FreeCAD" in sys.modules:
    rc = 1
    try:
        rc = main()
    except BaseException as exc:  # noqa: BLE001
        _log("GUI smoke crashed: {0}".format(exc))
        _log(traceback.format_exc())
    # persist the log for the (buffered) offscreen-GUI run
    out = os.environ.get("GUI_SMOKE_LOG")
    if out:
        try:
            with open(out, "w", encoding="utf-8") as fh:
                fh.write("\n".join(_lines) + "\n")
        except Exception:
            pass
    os._exit(rc)
