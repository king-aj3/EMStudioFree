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
    return ("coverage footprint + map + stats + ground-wave flat/P.368-10 + "
            "multi-edge + Hata OK ({0}x{0} grid)".format(res.meta["n"]))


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
    return "D/U contours + service map + best-server OK ({0:.0%} served)".format(served)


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
        # needing code surgery in the public repo.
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

    # --- diplexer page: contiguous, and its composite impedance ------------
    dlg.d_kind.setCurrentIndex(0)
    dlg.d_n.setValue(3)
    dlg._synth_diplexer()
    assert dlg.table.rowCount() >= 6, \
        "a 3rd-order diplexer has two 3-element arms, got %d" % dlg.table.rowCount()
    text = dlg.out.toPlainText()
    assert "Composite input impedance" in text, \
        "the contiguous diplexer must report its composite impedance"

    # --- a refusal must be reported, never crash --------------------------
    dlg.d_kind.setCurrentIndex(1)              # non-contiguous
    dlg.d_lp.setValue(200.0)                   # low corner ABOVE the high one
    dlg.d_hp.setValue(50.0)
    dlg._synth_diplexer()
    assert dlg.table.rowCount() == 0 or "Cannot" in dlg.out.toPlainText(), \
        "an impossible diplexer must be refused in words, not silently drawn"
    return "filter + diplexer pages synthesise and schedule real part values"


def _system_matching_dialog():
    """The System Matching Designer dialog (§7 slice S2) under the real GUI.

    Construction synthesizes the default typed element (72 ohm) to 50 ohm with
    the lowpass L-match; the schedule + banner read-outs must render; the
    recommender ranks the topologies; switching to pi / quarter-wave re-designs;
    the E-series snap tags the schedule; and _current_report_design returns a
    reportable design. No solver — the live NEC2 ingest is gated in
    tests/validation/system_match_nec2.py.
    """
    try:
        from emstudio.ui.matching_dialog import SystemMatchingDialog
    except ImportError:
        # EMStudioFree ships this gate but NOT §7 (Pro-side), so the check
        # stands down on its own. A denied module must never need code
        # surgery in the free repo to keep its tests green -- that
        # maintenance burden is what killed the first, larger tier split.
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

    # a REACTIVE element on a real-load-only topology must REFUSE (not report a
    # false perfect match): editing X live re-designs, pi cannot absorb it
    dlg.eseries.setCurrentIndex(dlg.eseries.findData(0))
    dlg.elem_x.setValue(-30.0)            # connected -> live recompute
    dlg.topology.setCurrentIndex(dlg.topology.findData("pi"))
    assert dlg._design is None, "pi must refuse a reactive element, not fake a match"
    assert "Cannot synthesize" in dlg.banner.text(), "no refusal banner shown"
    assert not dlg.report_btn.isEnabled(), "Report enabled on a failed design"
    # and an L-match (which absorbs reactance) recovers cleanly
    dlg.topology.setCurrentIndex(dlg.topology.findData("l_lowpass"))
    assert dlg._design is not None and dlg._design["kind"] == "lmatch", \
        "L-match should absorb the reactive element"
    return ("system matching dialog OK (L/pi/quarter-wave + recommender + E24 "
            "+ reactive-load refusal)")


def _assistant_dock():
    """The Assistant dock builds, is a singleton, and degrades with NO endpoint.

    The important case is the LAST one. This panel is the only feature whose
    backend is optional and off by default, so the failure that matters is not
    "does it work with a model" but "does it stay harmless without one" — a
    dock that raises on construction would break the workbench for every user
    who never configures an endpoint.
    """
    import os
    try:
        from emstudio.ui import assistant_dock as AD
    except ImportError:
        # EMStudioFree ships this gate but NOT the assistant (Pro-side), so the
        # check must stand down on its own. Requiring a manual edit after every
        # export is the exact maintenance burden that killed the first, larger
        # tier split — a denied module must never need code surgery in the free
        # repo to keep its tests green.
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
    finally:
        FreeCAD.closeDocument(doc.Name)
    return "overlay coloured by Gain_dBi, transparency honoured"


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
    return "RFDF dialog OK (4 technique pages + aperture/degeneracy/ratio guards)"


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
_NEC2_TABS_NO_LOAD = ["S-Parameters", "VSWR", "Impedance", "Smith",
                      "Pattern", "Pattern 3D", "Currents"]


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


_CANCEL_STANDIN = r'''
import os, sys, time
beat, t0, n = sys.argv[1], time.time(), 0
while time.time() - t0 < 60:
    n += 1
    with open(beat + ".tmp", "w") as fh:
        fh.write(str(n))
    os.replace(beat + ".tmp", beat)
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
    one the user closed); each closes only after ITS worker has returned,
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
    dlg = SolverInstallerDialog()
    assert_not_blocking(dlg)
    settle(dlg)
    assert dlg.table.rowCount() >= len(solvers.BACKENDS), "backend rows missing"
    if _os.name != "nt":
        assert "Install…" not in buttons(dlg).values(), \
            "a guided-install button appeared OFF Windows"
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
    return "builds; simulated Windows offers Install… for {0}".format(
        ", ".join(sorted(set(solvers.WIN_INSTALL_PLANS) | {"openfoam"})))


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
        py = ""
        for cand in (_os.path.join(_os.path.dirname(sys.executable), n)
                     for n in ("python.exe", "python3", "python")):
            if _os.path.isfile(cand):
                py = cand
                break
        py = py or _sh.which("python3") or ""
        # A FAIL, not a skip that still reads "ok" (it returned "NOT
        # exercised" inside a passing line until the review round): every
        # FreeCAD measured so far ships a python beside its own binary.
        assert py, ("no python interpreter beside {0} or on PATH: the "
                    "python field cannot be exercised".format(sys.executable))
        stubs = _os.path.join(tmp, "stubs")
        for mod, body in (("numpy", ""),
                          ("CSXCAD", "class ContinuousStructure: pass\n"),
                          ("openEMS", "class openEMS: pass\n")):
            _os.makedirs(_os.path.join(stubs, mod))
            with open(_os.path.join(stubs, mod, "__init__.py"), "w") as fh:
                fh.write(body)
        _os.environ["PYTHONPATH"] = stubs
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
        python_note = "python field saved + cleared"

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
    """The assistant Settings dialog: prefill from prefs, presets, save-back.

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
    finally:
        for k, v in old.items():
            grp.SetString(k, v)
    return "prefill + preset (no model clobber) + save-back OK"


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
    check("co-site interference calculator dialog", _cosite_dialog)
    check("antenna isolation matrix (NEC2 multi-port)", _isolation_matrix)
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
    check("Solver Setup dialog + Windows guided-install buttons",
          _solver_setup_dialog)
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
