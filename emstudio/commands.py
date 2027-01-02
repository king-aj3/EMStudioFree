# SPDX-License-Identifier: LGPL-2.1-or-later
"""FreeCAD GUI command definitions for EMStudio.

Only imported when the GUI is up (from ``InitGui.py``). Commands stay thin: they
delegate to the Qt-free logic in ``emstudio.objects`` / ``emstudio.solvers`` /
``emstudio.setup`` so behavior is unit-testable headlessly.

Selection-driven workflow (CENOS-style, no task panels yet): select geometry, then
click Material/Port — the selection becomes the object's ``References``.
"""

from __future__ import annotations

import FreeCAD
import FreeCADGui

from emstudio.ui import enter_keys
from emstudio.resources import icon_path

CMD_ANALYSIS = "EMStudio_Analysis"
CMD_ANTENNA_FROM_SEL = "EMStudio_AntennaFromSelection"
CMD_MATERIAL = "EMStudio_Material"
CMD_PORT = "EMStudio_LumpedPort"
CMD_LOAD = "EMStudio_LumpedLoad"
CMD_LEAVE_OUT = "EMStudio_LeaveOut"
CMD_LEFT_OUT_LOOK = "EMStudio_LeftOutLook"
CMD_WAVE_PORTS = "EMStudio_WavePortsFromSelection"
CMD_COIL = "EMStudio_Coil"
CMD_SOLVER_NEC2 = "EMStudio_SolverNEC2"
CMD_SOLVER_OPENEMS = "EMStudio_SolverOpenEMS"
CMD_SOLVER_ELMER = "EMStudio_SolverElmer"
CMD_SOLVER_OPENFOAM = "EMStudio_SolverOpenFOAM"
CMD_CONVECTION = "EMStudio_Convection"
CMD_CONVECTION_FIELD = "EMStudio_ConvectionField"
CMD_SOLID_CONVECTION = "EMStudio_SolidConvection"
CMD_CHT = "EMStudio_ChtConvection"
CMD_WIND = "EMStudio_WindLoading"
CMD_SOLVER_PALACE = "EMStudio_SolverPalace"
CMD_PATTERN_FREQS = "EMStudio_PatternFrequencies"
CMD_RUN = "EMStudio_RunSolver"
CMD_SHOW_RESULTS = "EMStudio_ShowResults"
CMD_TPL_DIPOLE = "EMStudio_TemplateDipole"
CMD_TPL_MONOPOLE = "EMStudio_TemplateMonopole"
CMD_TPL_PATCH = "EMStudio_TemplatePatch"
CMD_TPL_INDUCTION = "EMStudio_TemplateInduction"
CMD_TPL_WPT = "EMStudio_TemplateWpt"
CMD_TPL_SOLENOID3D = "EMStudio_TemplateSolenoid3D"
CMD_TPL_CAVITY = "EMStudio_TemplateCavity"
CMD_TPL_CYLCAVITY = "EMStudio_TemplateCylCavity"
CMD_TPL_WAVEGUIDE = "EMStudio_TemplateWaveguide"
CMD_TPL_CIRCWG = "EMStudio_TemplateCircWaveguide"
CMD_TPL_COAX = "EMStudio_TemplateCoax"
CMD_TPL_MSL = "EMStudio_TemplateMsl"
CMD_SWEEP_GAP = "EMStudio_SweepGap"
# the Cable Designer keeps the historical id so saved user toolbars stay valid
CMD_LITZ = "EMStudio_LitzDesigner"
CMD_ELEMENT = "EMStudio_ElementDesigner"
CMD_SYSTEM_MATCHING = "EMStudio_SystemMatching"
CMD_FILTER = "EMStudio_FilterDesigner"
CMD_ARRAY = "EMStudio_ArrayDesigner"
CMD_SMALL_ANTENNA = "EMStudio_SmallAntenna"
CMD_TPL_COSITE_PAIR = "EMStudio_TemplateCositePair"
CMD_ISOLATION = "EMStudio_IsolationMatrix"
CMD_COSITE = "EMStudio_Cosite"
CMD_LINK = "EMStudio_LinkBudget"
CMD_COVERAGE = "EMStudio_Coverage"
CMD_MULTICOVERAGE = "EMStudio_MultiCoverage"
CMD_RFDF = "EMStudio_RFDF"
CMD_ASSISTANT = "EMStudio_Assistant"
CMD_DETECT = "EMStudio_DetectSolvers"
CMD_ABOUT = "EMStudio_About"
CMD_LEGAL = "EMStudio_Legal"
CMD_LICENCE = "EMStudio_Licence"

ALL_COMMANDS = [
    CMD_ANTENNA_FROM_SEL,
    CMD_ANALYSIS,
    CMD_MATERIAL,
    CMD_PORT,
    CMD_LOAD,
    CMD_WAVE_PORTS,
    CMD_COIL,
    CMD_LEAVE_OUT,
    CMD_LEFT_OUT_LOOK,
    CMD_SOLVER_NEC2,
    CMD_SOLVER_OPENEMS,
    CMD_SOLVER_ELMER,
    CMD_SOLVER_OPENFOAM,
    CMD_CONVECTION,
    CMD_CONVECTION_FIELD,
    CMD_SOLID_CONVECTION,
    CMD_CHT,
    CMD_WIND,
    CMD_SOLVER_PALACE,
    CMD_PATTERN_FREQS,
    CMD_RUN,
    CMD_SHOW_RESULTS,
    "Separator",
    CMD_TPL_DIPOLE,
    CMD_TPL_MONOPOLE,
    CMD_TPL_PATCH,
    CMD_TPL_INDUCTION,
    CMD_TPL_WPT,
    CMD_TPL_SOLENOID3D,
    CMD_TPL_CAVITY,
    CMD_TPL_CYLCAVITY,
    CMD_TPL_WAVEGUIDE,
    CMD_TPL_CIRCWG,
    CMD_TPL_COAX,
    CMD_TPL_MSL,
    CMD_TPL_COSITE_PAIR,
    CMD_SWEEP_GAP,
    CMD_LITZ,
    CMD_ELEMENT,
    CMD_SYSTEM_MATCHING,
    CMD_FILTER,
    CMD_ARRAY,
    CMD_SMALL_ANTENNA,
    CMD_RFDF,
    CMD_ASSISTANT,
    CMD_ISOLATION,
    CMD_COSITE,
    CMD_LINK,
    CMD_COVERAGE,
    CMD_MULTICOVERAGE,
    "Separator",
    CMD_DETECT,
    "Separator",
    CMD_LICENCE,
    CMD_ABOUT,
    CMD_LEGAL,
]

# Logical groupings for the toolbar and menu. FreeCAD toolbars are flat, so each
# group becomes its OWN toolbar ("EMStudio Analysis", "EMStudio Templates", …) —
# that is how a workbench presents grouped/sectioned tools — and its own submenu
# under the EMStudio menu. ``COMMAND_GROUPS`` is the single source of truth for the
# GUI layout; a smoke check asserts it covers exactly the registered commands.
COMMAND_GROUPS = [
    ("Analysis", [
        CMD_ANTENNA_FROM_SEL, "Separator",
        CMD_ANALYSIS, CMD_MATERIAL, CMD_PORT, CMD_LOAD, CMD_WAVE_PORTS, CMD_COIL,
        CMD_LEAVE_OUT, CMD_LEFT_OUT_LOOK,
        "Separator",
        CMD_SOLVER_NEC2, CMD_SOLVER_OPENEMS, CMD_SOLVER_ELMER, CMD_SOLVER_PALACE,
        CMD_SOLVER_OPENFOAM, CMD_CONVECTION, CMD_CONVECTION_FIELD,
        CMD_SOLID_CONVECTION, CMD_CHT, CMD_WIND,
        "Separator", CMD_PATTERN_FREQS, CMD_RUN, CMD_SHOW_RESULTS, CMD_SWEEP_GAP,
    ]),
    ("Templates", [
        # antennas
        CMD_TPL_DIPOLE, CMD_TPL_MONOPOLE, CMD_TPL_PATCH, CMD_TPL_COSITE_PAIR,
        "Separator",
        # waveguide / resonator / transmission-line RF
        CMD_TPL_CAVITY, CMD_TPL_CYLCAVITY, CMD_TPL_WAVEGUIDE, CMD_TPL_CIRCWG,
        CMD_TPL_COAX, CMD_TPL_MSL,
        "Separator",
        # magnetics
        CMD_TPL_INDUCTION, CMD_TPL_WPT, CMD_TPL_SOLENOID3D,
    ]),
    # §1 and §2: designing ONE thing.
    ("Tools", [
        CMD_LITZ, CMD_ELEMENT, CMD_SMALL_ANTENNA,
        CMD_LINK, CMD_COVERAGE, CMD_MULTICOVERAGE,
    ]),
    # §7 and §5: designing a SYSTEM of them. Grouped together (S7) because the
    # user question is different — not "what shape is this antenna" but "how do
    # these pieces work together". In EMStudioFree the matching/array/RFDF
    # entries are absent and this group holds the co-site pair; EMStudio Pro
    # adds them back through the emstudio_pro extension point.
    ("System", [
        CMD_SYSTEM_MATCHING, CMD_FILTER, CMD_ARRAY, CMD_RFDF, "Separator",
        CMD_ISOLATION, CMD_COSITE,
    ]),
    ("Setup", [
        CMD_DETECT,
    ]),
    # Help is LAST so About / Legal sit at the bottom of the EMStudio menu
    # where users look for them. Both are always enabled — a user must be able
    # to reach the disclaimer with no document open and no solver installed.
    ("Help", [
        CMD_ASSISTANT, CMD_LICENCE, "Separator",
        CMD_ABOUT, CMD_LEGAL,
    ]),
]


def grouped_commands():
    """Every command placed in a toolbar/menu group (separators dropped)."""
    out = []
    for _name, cmds in COMMAND_GROUPS:
        out += [c for c in cmds if c != "Separator"]
    return out


# --- helpers -----------------------------------------------------------------
def _selection_references():
    """Current selection as a References LinkSubList value."""
    refs = []
    for sel in FreeCADGui.Selection.getSelectionEx():
        subs = tuple(s for s in sel.SubElementNames if s) or ("",)
        refs.append((sel.Object, subs))
    return refs


def _active_analysis(create=False):
    """The analysis to operate on: selected one, else first in document."""
    from emstudio.objects import analysis as analysis_mod
    from emstudio.objects import query

    doc = FreeCAD.ActiveDocument
    if doc is None:
        return None
    for sel in FreeCADGui.Selection.getSelection():
        if query.is_em_type(sel, "EMStudio::Analysis"):
            return sel
        parent = query.get_parent_analysis(sel)
        if parent is not None:
            return parent
    analyses = query.find_analyses(doc)
    if analyses:
        return analyses[0]
    if create:
        return analysis_mod.makeAnalysis(doc)
    return None


def _warn(text):
    from PySide import QtWidgets

    QtWidgets.QMessageBox.warning(FreeCADGui.getMainWindow(), "EMStudio", text)


# --- commands ------------------------------------------------------------------

def _iso_work(analysis):
    """Work measure for an N-antenna isolation matrix: it is N solves, not one."""
    try:
        from emstudio.objects import query
        n = max(1, len(list(query.get_ports(analysis))))
    except Exception:                                      # noqa: BLE001
        n = 1
    return float(n * n * 100)

class _AntennaFromSelection:
    """One click: selection -> a runnable NEC2 wire-antenna analysis.

    Exists because assembling this by hand needs four objects created in the
    right order under a selection rule that is not discoverable (the material
    wants the whole object, the port wants a named EdgeN picked in the 3-D
    view). Getting it wrong yields "port must reference a wire edge", which
    states the symptom and not the cure.
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_antenna_from_selection.svg"),
            "MenuText": "Antenna from Selection",
            "ToolTip": "Turn the selected conductor — a SOLID or a curve — "
                       "into a runnable NEC2 antenna: wire model, PEC "
                       "material, centre feed, sweep and solver, with every "
                       "derived value reported",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from PySide import QtWidgets

        from emstudio.antenna import from_selection as fs

        sel = FreeCADGui.Selection.getSelectionEx()
        if not sel:
            _warn("Select the conductor first — the solid you drew, or its "
                  "path as a curve/polyline.")
            return
        obj = sel[0].Object
        shape = getattr(obj, "Shape", None)
        if shape is None:
            _warn("'{0}' has no shape to work from.".format(obj.Label))
            return

        # A SOLID carries its own cross-section, so the radius is measured. A
        # CURVE does not — it is already only a centre line — so it has to be
        # asked for rather than invented. Ask BEFORE the worker starts, since
        # a dialog cannot be raised from the worker thread.
        radius_mm = None
        if fs.classify(shape) == "wire":
            guess = max(sum(e.Length for e in shape.Edges) / 2000.0, 0.5)
            val, ok = QtWidgets.QInputDialog.getDouble(
                FreeCADGui.getMainWindow(),
                "EMStudio — conductor radius",
                "A curve is only a centre line, so it carries no thickness.\n"
                "What is the conductor's radius?\n\n"
                "For a round wire this is its radius; for a bar or tube use\n"
                "the equal-area radius, sqrt(cross-section area / pi).",
                guess, 0.0001, 1e6, 4)
            if not ok:
                return
            radius_mm = float(val)

        # Extraction from a solid is a boolean march and can take minutes on a
        # large body, so it never runs on the GUI thread.
        from emstudio.ui import run_gui

        def work(_a, _b, _log):
            # _log is a reporter: callable for lines, .progress() for the bar.
            return fs.plan(shape, radius_mm=radius_mm,
                           progress_cb=getattr(_log, "progress", None))

        def done(p):
            # ASSIST, don't just warn. If the conductor is too thick for the
            # wire solver at the frequency it will actually be swept at, say so
            # in plain words and offer the fix as the DEFAULT button — the user
            # should not have to know which solver is which, go and read what a
            # thin-wire approximation is, then rebuild the analysis by hand.
            adv = p.get("solver_advice")
            if adv:
                box = QtWidgets.QMessageBox(FreeCADGui.getMainWindow())
                box.setIcon(QtWidgets.QMessageBox.Warning)
                box.setWindowTitle("EMStudio — that is the wrong solver")
                box.setText(adv["plain"])
                use = box.addButton("Use openEMS  (recommended)",
                                    QtWidgets.QMessageBox.AcceptRole)
                keep = box.addButton("Keep NEC2 anyway",
                                     QtWidgets.QMessageBox.DestructiveRole)
                box.addButton(QtWidgets.QMessageBox.Cancel)
                box.setDefaultButton(use)
                box.exec_()
                clicked = box.clickedButton()
                if clicked is use:
                    p["solver"] = "openems"
                elif clicked is not keep:
                    return                      # Cancel, or the dialog closed

            text = fs.describe(p)
            ans = QtWidgets.QMessageBox.question(
                FreeCADGui.getMainWindow(), "EMStudio — antenna from selection",
                text + "\n\nCreate this analysis?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.Yes)
            if ans != QtWidgets.QMessageBox.Yes:
                return
            try:
                ana, _wire = fs.build(FreeCAD.ActiveDocument, obj, p)
            except Exception as exc:                     # noqa: BLE001
                _warn("Could not build the analysis: {0}".format(exc))
                return
            FreeCAD.ActiveDocument.recompute()
            FreeCAD.Console.PrintMessage("EMStudio: " + text + "\n")
            QtWidgets.QMessageBox.information(
                FreeCADGui.getMainWindow(), "EMStudio",
                "'{0}' is ready — press Run Solver.\n\n{1}".format(
                    ana.Label, text))

        def failed(exc):
            _warn("Could not read that selection as a conductor:\n\n{0}"
                  .format(exc))

        run_gui.run_generic_gui("Deriving the wire model", work, done,
                                parent=FreeCADGui.getMainWindow(),
                                on_error=failed)


class _CreateAnalysis:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_analysis.svg"),
            "MenuText": "New EM Analysis",
            "ToolTip": "Create an EMStudio electromagnetic analysis container",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        FreeCADGui.addModule("emstudio.objects.analysis")
        FreeCADGui.doCommand("emstudio.objects.analysis.makeAnalysis(FreeCAD.ActiveDocument)")
        FreeCAD.ActiveDocument.recompute()


class _CreateMaterial:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_material.svg"),
            "MenuText": "EM Material",
            "ToolTip": "Assign an EM material (PEC/dielectric) to the selected geometry",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import material

        ana = _active_analysis(create=True)
        obj = material.makeMaterial(FreeCAD.ActiveDocument, ana, references=_selection_references())
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(obj)
        FreeCAD.ActiveDocument.recompute()


class _CreatePort:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_port.svg"),
            "MenuText": "Lumped Port",
            "ToolTip": "Create a lumped port on the selected edge/face (the feed point)",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import ports

        ana = _active_analysis(create=True)
        obj = ports.makeLumpedPort(FreeCAD.ActiveDocument, ana, references=_selection_references())
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(obj)
        FreeCAD.ActiveDocument.recompute()


class _CreateLoad:
    """A lumped R-L-C / R + jX load: on the selected wire edge (NEC-2 LD
    card), or on a line drawn across a gap / a box over a conductor (openEMS
    lumped element, since v1.15.0).

    Refuses anything but ONE edge, ONE face or ONE whole line/box object up
    front, rather than creating an object the writer will refuse at Run
    time: the moment of selection is when the user can still act on "pick
    the edge, not the vertex".
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_load.svg"),
            "MenuText": "Lumped Load",
            "ToolTip": "Put a lumped load on the selected wire EDGE, at its "
                       "centre (NEC-2; on an edge carrying the excited port, "
                       "its feed segment; on an edge standing on the ground "
                       "where a transmission line ends, its base, with the "
                       "line end), or on a straight line drawn across a "
                       "gap in a conductor / a box over it (openEMS): series "
                       "or parallel R-L-C (NEC-2 also fixed R + jX) — a "
                       "loading coil, a trap, a resistor, a ferrite choke",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    @staticmethod
    def _line_or_box(obj):
        """A WHOLE object that can carry a load: one straight edge and no
        face (a Part::Line — an openEMS gap line), one face, or a solid (an
        openEMS box). A multi-edge wire is still refused here, as before:
        NEC-2 needs ONE of its edges."""
        try:
            shp = obj.Shape
            return bool(shp.Solids) or len(shp.Faces) == 1 or (
                not shp.Faces and len(shp.Edges) == 1)
        except Exception:                                  # noqa: BLE001
            return False

    @staticmethod
    def _is_solid(obj):
        """True when ``obj``'s shape holds a solid (a load BOX)."""
        try:
            return bool(obj.Shape.Solids)
        except Exception:                                  # noqa: BLE001
            return False

    @staticmethod
    def _owning_analysis(doc, picked, chosen, sub=""):
        """(analysis, None) or (None, why) for a load on ``picked``.

        A wire is not a member of any analysis, so the usual "selected
        analysis, else the first one" rule put a load into the FIRST analysis
        of a two-analysis document, whichever one solves that wire — and that
        one then ran without it, silently (review, 2026-10-18). The analysis
        whose material covers the picked object is the one meant; an
        analysis selected together with the edge settles any doubt.

        ⚠ An openEMS gap LINE is covered by NO material (it is drawn in the
        gap, between the conductors), so it used to fall through to "the
        first analysis" — in a document with a NEC-2 and an openEMS analysis
        the load could land in the NEC-2 one, which refuses it, while the
        openEMS one ran WITHOUT it and said nothing (critic, 2026-10-20).
        Now the analysis whose conductors the line's ENDS touch is the one
        meant; when that is not exactly one and the document has more than
        one analysis, the user is asked to select it.
        """
        from emstudio.objects import query

        if len(chosen) > 1:
            return None, ("Two analyses are selected ({0}); select at most "
                          "one with the edge.".format(
                              ", ".join("'%s'" % a.Label for a in chosen)))
        if chosen:
            return chosen[0], None
        owners = []
        for a in query.find_analyses(doc):
            for mat in query.get_materials(a):
                if any(link is picked for link, _shp, _sub
                       in query.resolved_references(mat)):
                    owners.append(a)
                    break
        if len(owners) > 1:
            return None, ("'{0}' is in {1} analyses ({2}). Select the "
                          "analysis the load belongs to together with the "
                          "edge.".format(picked.Label, len(owners), ", ".join(
                              "'%s'" % a.Label for a in owners)))
        if owners:
            return owners[0], None
        analyses = query.find_analyses(doc)
        if len(analyses) <= 1:
            # One analysis (or none yet): no doubt about where it goes. The
            # writer refuses the load at run time until it can model it.
            return _active_analysis(create=True), None
        touched = _CreateLoad._touching_analyses(analyses, picked, sub)
        if len(touched) == 1:
            return touched[0], None
        return None, (
            "'{0}' is not part of any analysis' material, and it touches "
            "the conductors of {1}. Select the analysis the load belongs to "
            "together with the line or box.\n\nAn analysis that holds both "
            "a NEC-2 and an openEMS solver cannot use one load for both "
            "(NEC-2 loads a wire edge, openEMS a line across a gap): split "
            "it into one analysis per solver, each with its own "
            "load.".format(
                picked.Label,
                "{0} analyses ({1})".format(len(touched), ", ".join(
                    "'%s'" % a.Label for a in touched)) if touched
                else "no analysis"))

    @staticmethod
    def _touching_analyses(analyses, picked, sub):
        """The analyses with a material part touching the picked load
        geometry, within a micrometre: either END of a line, or anywhere on
        a box / rectangle.

        A LINE is probed at its end vertices: its ends are where it joins
        the conductors, and its interior must touch no metal at all (the
        writer refuses a line that runs on or into metal). A BOX or a face
        is probed WHOLE. ⚠ Probing a box at its corners missed the
        commonest box of all — one drawn over an uncut strip: its corners
        sit off the metal (half the box's thickness above and below a
        sheet), so in a two-analysis document the load was refused as
        touching "no analysis" (reproduced 2026-10-21 on the resumed
        build: build-logs/.../resume2/logs/box_touch_before.txt)."""
        import Part

        from emstudio.objects import query

        try:
            shape = picked.Shape.getElement(sub) if sub else picked.Shape
            if list(getattr(shape, "Faces", None) or []):
                # A box or a rectangle: any contact or overlap with the
                # metal counts (distToShape is 0 for shapes that intersect).
                probe = [shape]
            else:
                ends = [v.Point for v in shape.Vertexes] or []
                probe = [Part.Vertex(p) for p in ends] if ends else [shape]
        except Exception:                                  # noqa: BLE001
            return []
        out = []
        for a in analyses:
            hit = False
            for mat in query.get_materials(a):
                leaves, _issues = query.reference_leaves(mat)
                for rec in leaves:
                    geo = rec.get("shape")
                    if geo is None:
                        continue
                    for pr in probe:
                        try:
                            if geo.distToShape(pr)[0] <= 1e-3:
                                hit = True
                                break
                        except Exception:                  # noqa: BLE001
                            continue
                    if hit:
                        break
                if hit:
                    break
            if not hit:
                # ⚠ An MSL port MAKES its strip (no material holds it): a
                # load between two port-made strips - the shipped
                # msl_filter template's line is made that way - touches no
                # material at all, so without these it was refused as
                # touching "no analysis" in a several-analysis document
                # (review, 2026-10-21).
                try:
                    from emstudio.solvers.openems import writer as _oew
                    rects = _oew.msl_strip_rects(a)
                except Exception:                          # noqa: BLE001
                    rects = []
                for lo, hi, _lab in rects:
                    try:
                        geo = _oew._occ_box(lo, hi)
                    except Exception:                      # noqa: BLE001
                        continue
                    for pr in probe:
                        try:
                            if geo.distToShape(pr)[0] <= 1e-3:
                                hit = True
                                break
                        except Exception:                  # noqa: BLE001
                            continue
                    if hit:
                        break
            if hit:
                out.append(a)
        return out

    def Activated(self):
        from emstudio.objects import load
        from emstudio.objects import query

        sel = FreeCADGui.Selection.getSelectionEx()
        chosen = [x.Object for x in sel
                  if query.is_em_type(x.Object, "EMStudio::Analysis")]
        geo = [x for x in sel
               if not query.is_em_type(x.Object, "EMStudio::Analysis")]
        refs = [(x.Object, tuple(n for n in x.SubElementNames if n) or ("",))
                for x in geo]
        subs = [n for _o, ns in refs for n in ns]
        ok = len(subs) == 1 and (subs[0].startswith("Edge")
                                 or subs[0].startswith("Face")
                                 or (subs[0] == ""
                                     and self._line_or_box(refs[0][0])))
        whole_note = ""
        if ok and subs[0].startswith("Face") and self._is_solid(refs[0][0]):
            # ⚠ A click on a load BOX in the 3-D view selects one of its
            # FACES - and a face is a flat load of its own: MEASURED (review,
            # 2026-10-21), the side face of a box over an uncut strip put the
            # element in air beside the strip, bypassed (the load's share
            # 0.000 against 0.348), with no warning. A face of a SOLID is
            # never the load meant: the box is - so the load references it
            # whole (the openEMS writer refuses a face of a solid made any
            # other way).
            refs = [(refs[0][0], ("",))]
            subs = [""]
            whole_note = " (the whole box: you clicked one of its faces)"
        if not ok:
            got = ", ".join(n or "a whole object" for n in subs) or "nothing"
            # "in series with the source" has one exception since 2026-10-21:
            # a feed segment that is also a transmission-line end (an LPDA's
            # fed element), where NEC-2 puts the load in series with the
            # wire only. Named here so this text stays true.
            _warn("Select ONE wire EDGE in the 3-D view first (you selected "
                  "{0}).\n\nNEC-2: the load sits at the centre of that edge "
                  "— or on the feed, in series with the source, if the edge "
                  "carries the excited port (unless a transmission line also "
                  "ends on that segment). To place it part-way along a "
                  "long wire, draw the wire with a short edge at that spot; a "
                  "choke or a coil has a real length, and that edge can be "
                  "it.\n\nopenEMS: select ONE straight line drawn across a "
                  "gap in the conductor (from one conductor's face to the "
                  "other's), or ONE box over the conductor's whole "
                  "cross-section. (You may also select the analysis it "
                  "belongs to.)".format(got))
            return
        ana, why = self._owning_analysis(FreeCAD.ActiveDocument,
                                         refs[0][0], chosen, subs[0])
        if ana is None:
            _warn(why)
            return
        obj = load.makeLumpedLoad(FreeCAD.ActiveDocument, ana, references=refs)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(obj)
        FreeCAD.ActiveDocument.recompute()
        FreeCAD.Console.PrintMessage(
            "EMStudio: load '{0}' created in '{1}' on '{2}' {3}. Set its "
            "LoadType and values in the property editor, typing the unit "
            "('50 Ohm', '2.5 uH', '10 pF') — a 0 means 'element absent' "
            "(NEC-2's convention: a series C of 0 is a SHORT). For an "
            "openEMS BOX also set its Axis.\n".format(
                obj.Label, ana.Label, refs[0][0].Label,
                (subs[0] or "(whole object)") + whole_note))
        kinds = {query.em_type(s) for s in query.get_solvers(ana)}
        if {"EMStudio::SolverNEC2", "EMStudio::SolverOpenEMS"} <= kinds:
            FreeCAD.Console.PrintWarning(
                "EMStudio: '{0}' holds both a NEC-2 and an openEMS solver. "
                "One load cannot serve both (NEC-2 loads a wire edge, openEMS "
                "a line across a gap): split it into one analysis per solver, "
                "each with its own load.\n".format(ana.Label))
        # On a transmission-line END (every LPDA element) the load is allowed
        # (2026-10-21) and is in series with the WIRE. The likeliest reason to
        # put a resistor on an LPDA's rear element is a termination ACROSS the
        # feeder, which a load is not — and it would solve, without a word,
        # as something else. So it is said NOW, while the user can still put
        # the part where it belongs (the owner's ruling, 2026-10-20). After
        # the load exists (it is kept: a series part there is legitimate),
        # and in the Report view too, which outlives the dialog.
        # An openEMS pick (a whole line or box: subs[0] == "") goes through
        # this too (integration of the openEMS lumped element with the
        # line-end warning, 2026-10-25): a TransmissionLine is NEC-2's TL
        # card and the openEMS writer refuses one, so a working openEMS
        # analysis has no line end to find and this says nothing - and the
        # "could not check" text below names the whole object rather than
        # printing an empty sub-name.
        from emstudio.solvers.nec2 import writer as _wr

        try:
            line_warning = _wr.line_end_load_warning(ana, refs[0][0], subs[0])
        except Exception as exc:              # noqa: BLE001 — never block it
            line_warning = None
            FreeCAD.Console.PrintWarning(
                "EMStudio: could not check '{0}' {1} for a transmission-line "
                "end: {2}\n".format(refs[0][0].Label,
                                    subs[0] or "(whole object)", exc))
        if line_warning:
            FreeCAD.Console.PrintWarning("EMStudio: " + line_warning + "\n")
            _warn(line_warning)


class _WavePortsFromSelection:
    """One wave port per SELECTED FACE, numbered in selection order.

    The driven Palace path reads the document's ports and solves N of them
    (``palace/model.declared_port_boxes``). Declaring three ports by hand meant
    creating three port objects and attaching a face to each -- possible, but
    tedious enough that nobody would, which is why N-port stayed theoretical
    long after the engine could do it.

    ⚠ **Selection order IS the port numbering**, and that is deliberate rather
    than convenient: port 1 is the one Palace excites by default and the one
    whose S11 the sweep reports, and only the person clicking knows which
    physical connector that should be. Sorting the faces geometrically would be
    guessing at something the user is in the middle of telling us.
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_port.svg"),
            "MenuText": "Wave Ports from Selection",
            "ToolTip": "Create one wave port per selected FACE, numbered in "
                       "the order you picked them (port 1 first). Select two "
                       "or more faces of one solid, e.g. the mouths of a "
                       "T-junction.",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from PySide import QtWidgets

        from emstudio.objects import ports

        # Faces only. An edge is a lumped / MSL feed, and the existing
        # "Lumped Port" command already covers it -- silently accepting one
        # here would create a "wave port" the mesher cannot select.
        faces, skipped = [], []
        for sel in FreeCADGui.Selection.getSelectionEx():
            for sub in sel.SubElementNames:
                if sub.startswith("Face"):
                    faces.append((sel.Object, sub))
                elif sub:
                    skipped.append(sub)

        if len(faces) < 2:
            QtWidgets.QMessageBox.information(
                FreeCADGui.getMainWindow(), "EMStudio",
                "Select TWO OR MORE FACES first — one per port, in the order "
                "you want them numbered.\n\nA single face is a lumped or "
                "microstrip feed: use Analysis \u25b8 Lumped Port for that.\n\n"
                "Selected faces: {0}{1}".format(
                    len(faces),
                    "" if not skipped else
                    "   (ignored {0} non-face selection(s): {1})".format(
                        len(skipped), ", ".join(skipped[:4]))))
            return

        ana = _active_analysis(create=True)
        made = []
        for obj, sub in faces:
            port = ports.makeLumpedPort(FreeCAD.ActiveDocument, ana,
                                        references=[(obj, sub)])
            # ⚠ Only PORT 1 is excited. Every port defaults to Excited=True,
            # and openEMS solves ONE excitation per run — creating N excited
            # ports would build a model its own writer now refuses (and which,
            # before 2026-08-20, it silently accepted and answered wrongly).
            # The N-port answer comes from FullSMatrix, which drives each port
            # in turn; the document just has to say which faces the ports are.
            port.Excited = (port.PortNumber == 1)
            made.append((port.PortNumber, sub))
        FreeCAD.ActiveDocument.recompute()

        FreeCAD.Console.PrintMessage(
            "EMStudio: created {0} wave ports — {1}\n".format(
                len(made), ", ".join("port {0} = {1}".format(n, f)
                                     for n, f in made)))
        QtWidgets.QMessageBox.information(
            FreeCADGui.getMainWindow(), "EMStudio",
            "Created {0} wave ports, numbered in selection order:\n\n{1}\n\n"
            "Run Solver will now solve all {0} of them and export an .s{0}p.{2}"
            .format(len(made),
                    "\n".join("  port {0}  \u2190  {1}".format(n, f)
                               for n, f in made),
                    "" if not skipped else
                    "\n\nIgnored {0} non-face selection(s).".format(len(skipped))))


class _LeftOutLook:
    """How see-through a left-out part is drawn — the user's choice.

    WHY (2027-01-01, the day the ghost was built). At 80 % a small part all
    but vanished; 60 % became the default, and the owner asked that the user
    be able to set it. One number, saved as a preference, shown at once on
    every part that is left out in every open document. It changes the
    DRAWING only: no model, no list, no deck.
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_left_out_look.svg"),
            "MenuText": "Left-Out Parts' Look…",
            "ToolTip": "Set how see-through a part left out of the "
                       "simulation is drawn in the 3-D view (20 to 90 per "
                       "cent; 60 unless you change it). Applies at once to "
                       "every left-out part, and is remembered.",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from PySide import QtWidgets

        from emstudio.ui import left_out_view

        value, ok = QtWidgets.QInputDialog.getInt(
            FreeCADGui.getMainWindow(), "Left-out parts' look",
            "How see-through a left-out part is drawn\n"
            "(per cent: higher is fainter)",
            left_out_view.ghost_transparency(), left_out_view.LEVEL_MIN,
            left_out_view.LEVEL_MAX, left_out_view.LEVEL_STEP)
        if not ok:
            return
        try:
            left_out_view.set_ghost_transparency(value)
        except Exception as exc:                             # noqa: BLE001
            _warn("The level could not be saved: {0}".format(exc))
            return
        try:
            changed = left_out_view.apply_level(value)
        except Exception as exc:                             # noqa: BLE001
            # saved, then a part could not be redrawn: say THAT, not "not
            # saved" (the one review round)
            _warn("The level is saved ({0} %), but a left-out part could not "
                  "be redrawn: {1}".format(value, exc))
            return
        FreeCAD.Console.PrintMessage(
            "EMStudio: left-out parts are now drawn {0} % see-through "
            "({1} part(s) redrawn).\n".format(value, changed))


class _LeaveOut:
    """Leave the selected parts out of the simulation, or put them back.

    WHY A COMMAND (2026-12-31). A forum user wanted his patch and reflector
    out of a run to tune a probe faster. Hiding them did nothing (EMStudio
    solves what has a material, visible or not), FreeCAD's Suppress left the
    Body's old solid behind, and setting them to air made the run eight times
    bigger; he ended up deleting them from a copy of his file. This is the
    switch he asked for: the drawing and the materials stay as they are, and
    the analysis keeps a list of the parts every solver passes over
    (analysis.LeftOut; emstudio.objects.analysis.toggle_left_out).
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_leave_out.svg"),
            "MenuText": "Leave Out of Simulation",
            "ToolTip": "Leave the selected parts out of the simulation, or "
                       "put them back (click again). The drawing and the "
                       "materials are not changed: every solver simply "
                       "passes over a part that is left out, and the run's "
                       "notes name it. In the 3-D view a left-out part is "
                       "drawn grey, see-through and with dashed edges. "
                       "Select bodies, or a material to switch every part "
                       "it holds.",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import analysis as analysis_mod

        from emstudio.objects import query

        picked = list(FreeCADGui.Selection.getSelection())
        doc = FreeCAD.ActiveDocument
        parts = analysis_mod.parts_of_selection(picked)
        # WHICH analysis: every one whose materials hold a picked part (a
        # body is in no analysis' group itself). Only when none does — a
        # part with no material yet — the usual "active analysis" rule.
        targets = analysis_mod.analyses_using(doc, parts) if parts else []
        if not targets:
            ana = _active_analysis(create=False)
            targets = [ana] if ana is not None else []
        from emstudio.ui import left_out_view

        def show_state():
            # The view is an aid: a drawing error must never undo, or stand
            # in the way of, the change to the simulation itself.
            try:
                left_out_view.sync(doc)
            except Exception as exc:                        # noqa: BLE001
                FreeCAD.Console.PrintWarning(
                    "EMStudio: could not mark the left-out parts in the 3-D "
                    "view ({0}); the simulation's list is correct.\n".format(exc))

        # FIRST, outside the transaction below: bring the view up to date
        # with lists that were edited without this command — a model saved
        # by v1.17.0 (which ghosted nothing), an analysis deleted since, a
        # copy of a ghosted part. Done inside, ONE undo of this click would
        # have un-ghosted every such part while its list stayed as it was.
        show_state()
        if not targets:
            _warn("There is no EM Analysis in this document yet, so there is "
                  "no simulation to leave a part out of.")
            return
        if not parts:
            _warn("Select the parts to leave out of the simulation first: "
                  "one or more bodies, or a material (for every part it "
                  "holds). Selecting them again puts them back.")
            return
        several = len(query.find_analyses(doc)) > 1
        doc.openTransaction("Leave Out of Simulation")
        try:
            said = []
            for ana in targets:
                t = analysis_mod.toggle_left_out(ana, parts)
                said.append(("in '{0}': ".format(ana.Label) if several else "") + t)
            # ...and SHOW it: a left-out part is drawn as a grey, see-through
            # ghost with dashed edges, and gets its own look back when it
            # comes back in. INSIDE the transaction, so one undo restores the
            # list and the look together (emstudio.ui.left_out_view).
            show_state()
            doc.commitTransaction()
        except Exception:
            doc.abortTransaction()
            raise
        text = " ".join(said)
        FreeCAD.Console.PrintMessage("EMStudio: " + text + "\n")
        try:
            FreeCADGui.getMainWindow().statusBar().showMessage(
                "EMStudio: " + text, 15000)
        except Exception:                                  # noqa: BLE001
            pass


class _CreateCoil:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_coil.svg"),
            "MenuText": "Coil Excitation",
            "ToolTip": "Mark the selected ring/tube solid as a current-driven "
                       "coil winding (Elmer magnetics)",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import coil

        ana = _active_analysis(create=True)
        obj = coil.makeCoil(FreeCAD.ActiveDocument, ana, references=_selection_references())
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(obj)
        FreeCAD.ActiveDocument.recompute()


class _AddSolverNEC2:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_solver_nec2.svg"),
            "MenuText": "Add NEC2 Solver",
            "ToolTip": "Add a NEC2 (wire MoM) solver to the analysis",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import solver_objs

        ana = _active_analysis(create=True)
        solver_objs.makeSolverNEC2(FreeCAD.ActiveDocument, ana)
        FreeCAD.ActiveDocument.recompute()


class _AddSolverOpenEMS:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_solver_openems.svg"),
            "MenuText": "Add openEMS Solver",
            "ToolTip": "Add an openEMS (FDTD) solver to the analysis",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import solver_objs

        ana = _active_analysis(create=True)
        solver_objs.makeSolverOpenEMS(FreeCAD.ActiveDocument, ana)
        FreeCAD.ActiveDocument.recompute()


class _AddSolverElmer:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_solver_elmer.svg"),
            "MenuText": "Add Elmer Magnetics Solver",
            "ToolTip": "Add an Elmer (FEM magnetodynamics) solver: induction "
                       "heating, eddy currents, coil coupling (axisymmetric)",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import solver_objs

        ana = _active_analysis(create=True)
        solver_objs.makeSolverElmer(FreeCAD.ActiveDocument, ana)
        FreeCAD.ActiveDocument.recompute()


class _AddSolverOpenFOAM:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_solver_elmer.svg"),
            "MenuText": "Add Convection (OpenFOAM) Solver",
            "ToolTip": "Solve natural convection for a cable bundle in an "
                       "enclosure and derive a bundle factor for ampacity. "
                       "Churchill-Chu assumes ONE cable in unbounded still "
                       "air; measured, it over-predicts a trefoil by ~25 % "
                       "in the unsafe direction. Takes minutes, not seconds",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import solver_objs

        ana = _active_analysis(create=True)
        solver_objs.makeSolverOpenFOAM(FreeCAD.ActiveDocument, ana)
        FreeCAD.ActiveDocument.recompute()


class _Convection:
    """Solve the bundle factor and cache it on the SolverOpenFOAM object.

    The solve takes MINUTES, so it is an explicit user action and never a side
    effect of editing a property. The factor is consumed inside
    solve_steady's ~80-evaluation bisection, which is precisely why it is
    cached rather than recomputed.
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_solver_elmer.svg"),
            "MenuText": "Solve Convection (reference trefoil)...",
            "ToolTip": "Solve natural convection for the BUILT-IN reference "
                       "trefoil (three 20 mm cables at 30 mm pitch) and "
                       "cache the factor on the OpenFOAM solver. This does "
                       "NOT read your document's geometry - solve your own "
                       "bundle from the Cable Designer's Bundle tab. "
                       "Churchill-Chu assumes ONE cable in unbounded still "
                       "air and over-predicts a trefoil by ~25 %, in the "
                       "unsafe direction",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self, solver=None):
        from emstudio.objects import query as _q
        from emstudio.ui import convection_dialog

        doc = FreeCAD.ActiveDocument
        # Run Solver hands us the solver the user SELECTED; the menu command
        # passes nothing and takes the document's first. FreeCAD invokes
        # Activated() with no arguments, so the default leaves that untouched.
        if solver is None:
            for o in doc.Objects:
                if _q.em_type(o) == "EMStudio::SolverOpenFOAM":
                    solver = o
                    break
        if solver is None:
            FreeCAD.Console.PrintError(
                "No convection solver in this document - add one with "
                "'Add Convection (OpenFOAM) Solver' first.\n")
            return

        pitch, d_cable = 0.030, 0.020
        centres = [(-pitch / 2.0, -pitch * 0.2887),
                   (pitch / 2.0, -pitch * 0.2887),
                   (0.0, pitch * 0.5774)]
        side = convection_dialog.enclosure_side(
            centres, d_cable, float(getattr(solver, "EnclosureClearance", 5.0)))

        dlg = convection_dialog.build_dialog(
            centres, d_cable, side, side, parent=FreeCADGui.getMainWindow(),
            reference=True)
        dlg.exec()
        res = getattr(dlg, "result_obj", None)
        if res is None:
            return
        # ⚠ A mixed bundle has one factor PER GROUP, so it is stored through a
        # different door: `store_factor` would have to read `.factor`, which a
        # MixedBundleFactor refuses to have.
        #
        # ⚠ Detect on `by_group`, NOT `by_size`. `by_size` is a property that
        # raises ValueError when one diameter carries several groups, and
        # `hasattr` only swallows AttributeError — so `hasattr(res, "by_size")`
        # would propagate on exactly the arrangement this branch exists for.
        if hasattr(res, "by_group"):
            solver.Proxy.store_mixed_factors(solver, res)
            headline = "per-size factors %s" % \
                solver.Proxy.format_size_factors(res)
        else:
            solver.Proxy.store_factor(solver, res)
            headline = "factor %.4f" % res.factor
        # Remember WHERE it was solved. The factor is one number distilled
        # from a whole temperature and velocity field; without this the field
        # is unreachable the moment the dialog closes, and "Show Convection
        # Field" has nothing to open.
        case_dir = getattr(res, "case_dir", "")
        if case_dir:
            try:
                solver.WorkingDirectory = case_dir
            except Exception:                  # noqa: BLE001 — advisory
                pass
        doc.recompute()
        FreeCAD.Console.PrintMessage(
            "Convection solved: %s - %s\n" % (headline, res.provenance))


class _ConvectionField:
    """Show the solved OpenFOAM temperature field in the 3-D view.

    The bundle factor is ONE number distilled from a full field. This opens the
    field it came from, so the solve can be looked at rather than trusted —
    which matters most when the number is surprising.
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_solver_elmer.svg"),
            "MenuText": "Show Convection Field in 3-D View",
            "ToolTip": "Convert the solved OpenFOAM case to VTK and load the "
                       "temperature field into the 3-D view. Needs a "
                       "convection solve to have been run first",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        import os

        from emstudio.objects import query as _q
        from emstudio.post import vtk_out
        from emstudio.solvers.openfoam import vtk_export

        doc = FreeCAD.ActiveDocument
        solver = None
        for o in doc.Objects:
            if _q.em_type(o) == "EMStudio::SolverOpenFOAM":
                solver = o
                break
        if solver is None:
            _warn("No convection solver in this document — add one with "
                  "'Add Convection (OpenFOAM) Solver' and solve it first.")
            return
        case_dir = getattr(solver, "WorkingDirectory", "")
        if not case_dir:
            # Be specific: "nothing to show" reads like a bug when the user
            # remembers solving. They may have solved before this shipped.
            _warn("This solver has no solved case recorded yet. Run 'Solve "
                  "Convection (reference trefoil)...' first — the case "
                  "directory is stored when the solve finishes.")
            return

        from emstudio.ui import run_gui

        name = os.path.basename(case_dir.rstrip("\\/"))

        # ⚠ The conversion runs OFF the GUI thread, behind a progress dialog
        # whose Cancel stops foamToVTK (see vtk_export): on the GUI thread it
        # froze FreeCAD for its whole run, about 36 s on a 2.9M-cell case
        # (measured 2026-10-19), with no way out. Loading the result is
        # document work and stays on the GUI thread (``done``).
        def work(_analysis, _solver, log):
            vtu = vtk_export.convert(case_dir, line_callback=log)
            return vtu, vtk_export.boundary_vtps(case_dir)

        def done(result):
            vtu, patches = result
            try:
                objs = vtk_out.show_foam_case(
                    vtu, patches, doc,
                    label_prefix="Convection {0}".format(name))
            except Exception as exc:            # noqa: BLE001 — surfaced
                _warn("Could not show the convection field: {0}".format(exc))
                return
            FreeCAD.Console.PrintMessage(
                "EMStudio: convection field loaded from %s (%d boundary "
                "patch(es))\n" % (vtu, len(objs) - 1))
            try:
                FreeCADGui.SendMsgToActiveView("ViewFit")
            except Exception:                   # noqa: BLE001 — cosmetic
                pass

        def failed(exc):
            # run_generic_gui has already shown the conversion's error in a
            # box; a second box with the same text would be one too many.
            FreeCAD.Console.PrintWarning(
                "EMStudio: could not show the convection field: "
                "{0}\n".format(exc))

        run_gui.run_generic_gui("Converting {0} to VTK".format(name), work,
                                done, parent=FreeCADGui.getMainWindow(),
                                on_error=failed)


class _WindLoading:
    """Cross-flow wind drag on a mast/member section — ROADMAP §8b.

    The door the wind engine waited a year for, built the day AFTER its
    forced-convection anchor went green (AJ's order, 2026-08-24 — the
    triage's B6 insisted on that order). Parametric like the CHT dialog:
    the section is typed, not selected, because the case is a 2-D
    cross-flow benchmark geometry, not a tessellation of the document. The
    method is CHOSEN from the physics and named; configurations no anchor
    covers are refused before the button, not disclaimed after.
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_analysis.svg"),
            "MenuText": "Solve Wind Loading (cross-flow drag)...",
            "ToolTip": "Steady-wind drag on a square or circular member: "
                       "type the section width, wind speed and length, and "
                       "OpenFOAM solves the cross-flow — steady below "
                       "shedding, transient laminar to Re 200, and "
                       "kOmegaSST URANS on the validated square-section "
                       "anchor (Lyn/Tian, Re 21,400) to Re 1.5e5. Circular "
                       "masts above the shedding regime are refused — "
                       "their drag crisis has no single-Re anchor",
        }

    def IsActive(self):
        # Parametric — no document or selection required; the result is
        # numbers, not document objects.
        return True

    def Activated(self):
        from emstudio.ui import wind_dialog
        dlg = wind_dialog.build_dialog(parent=FreeCADGui.getMainWindow())
        dlg.exec()


class _SolidConvection:
    """Natural-convection CFD on the SELECTED solid — ROADMAP §8a.

    The door carries the problem (AJ, 2026-08-17): this command solves the
    geometry the user selected in the document — the coil, PCB or antenna
    they are looking at — never a built-in. The domain is OPEN AIR (a
    far-wall box at ambient), which is the honest default when the document
    contains no enclosure; a designated enclosure solid is a planned
    extension the dialog names rather than silently ignores.
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_solver_elmer.svg"),
            "MenuText": "Solve Convection on Selected Solid (open air)...",
            "ToolTip": "Tessellate the SELECTED solid, immerse it in open "
                       "air and solve its natural convection with OpenFOAM: "
                       "enter the dissipated power, get the surface "
                       "temperature rise and mean film coefficient, and "
                       "show the solved field in the 3-D view. Anchored on "
                       "a sphere: exact conduction bounds plus the "
                       "Churchill correlation",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.ui import solid_convection_dialog

        sel = FreeCADGui.Selection.getSelection()
        solids = [o for o in sel
                  if hasattr(o, "Shape") and getattr(o.Shape, "Solids", None)]
        if len(solids) != 1:
            _warn("Select exactly ONE solid to solve (got {0}). This "
                  "command attaches the CFD to the thing you select — "
                  "that is its point.".format(len(solids)))
            return
        obj = solids[0]
        # ⚠ "One solid" means ONE: a fused/compound Shape with several
        # solids would silently spread the entered power over every body's
        # surface at once, which is not what the message promises.
        if len(obj.Shape.Solids) != 1:
            _warn("'{0}' contains {1} solids. Select an object with exactly "
                  "one — for several bodies, solve them one at a time (each "
                  "with its own power).".format(obj.Label,
                                               len(obj.Shape.Solids)))
            return
        # ⚠ A sealed internal void is a silent power leak: its faces land in
        # the STL and the flux is spread over ALL of them, but snappy keeps
        # only the exterior air, so the inner surface's share of the power
        # simply vanishes from the solve.
        if len(obj.Shape.Solids[0].Shells) > 1:
            _warn("'{0}' has a sealed internal void. The dissipated power "
                  "would be spread over inner AND outer surfaces while only "
                  "the outer ones meet the air — part of the power would "
                  "silently vanish. Model the outer envelope "
                  "instead.".format(obj.Label))
            return
        try:
            gp = obj.getGlobalPlacement()
            if gp is not None and gp != obj.Placement:
                FreeCAD.Console.PrintWarning(
                    "EMStudio: '%s' sits in a placed container; it is "
                    "solved in its LOCAL orientation, so gravity (-z) may "
                    "not be the viewport's down for this body.\n" % obj.Label)
        except AttributeError:
            pass
        # ⚠ FreeCAD tessellates in DOCUMENT millimetres; the case is metres.
        try:
            pts, facets = obj.Shape.tessellate(
                solid_convection_dialog.TESS_TOL_MM)
            triangles = [tuple((pts[i].x * 1e-3, pts[i].y * 1e-3,
                                pts[i].z * 1e-3) for i in tri)
                         for tri in facets]
            dlg = solid_convection_dialog.build_dialog(
                triangles, obj.Label, doc=FreeCAD.ActiveDocument,
                parent=FreeCADGui.getMainWindow())
        except ValueError as exc:
            _warn("Cannot solve this selection: {0}".format(exc))
            return
        dlg.exec()


class _ChtConvection:
    """Conjugate heat transfer on the slab + air-gap stack — ROADMAP §8c.

    ⚠ PARAMETRIC, and honest about it: this command solves a planar stack
    the user types in — it does NOT read document geometry (the
    reference-trefoil lesson). CHT on a selected assembly is the extension
    this rung anchors: conduction is exact (gated), and the buoyant gap
    agrees with the vertical-cavity correlations within their own scatter —
    the gate's 40x60 mesh reads Nu 6.85 at interface Ra 8.49e5, A = 4, and a
    three-grid refinement study puts the mesh-independent value at about 6.5,
    between the two in-range correlations (Berkovsky-Polevikov 6.64,
    ElSherbiny-class 6.41).

    ⚠ Do NOT restore the words "mid-window" here, and do not cite MacGregor &
    Emery (~8.4) as the upper bracket: it is published for 10 < H/L < 40 and
    1 < Pr < 2e4, and this case is A = 4, Pr = 0.7 — out of range on both.
    "Mid-window" was only true while that out-of-range value was treated as
    a bound. See docs/results/cht_refinement_fixedmesh.txt.
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_solver_elmer.svg"),
            "MenuText": "Solve Conjugate Heat Transfer (slab + air gap)...",
            "ToolTip": "Solve a solid layer against a vertical air gap with "
                       "the solid and the fluid COUPLED — the interface "
                       "temperature comes out of the solve instead of being "
                       "assumed. Parametric stack, typed in the dialog (it "
                       "does not read the document). Anchored: exact "
                       "conduction limit + the gap Nusselt number inside "
                       "the vertical-cavity correlation window",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.ui import cht_dialog

        dlg = cht_dialog.build_dialog(doc=FreeCAD.ActiveDocument,
                                      parent=FreeCADGui.getMainWindow())
        dlg.exec()


class _AddSolverPalace:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_solver_palace.svg"),
            "MenuText": "Add Palace Solver",
            "ToolTip": "Add an AWS Palace (FEM full-wave) solver: resonant-cavity "
                       "eigenmodes",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import solver_objs

        ana = _active_analysis(create=True)
        solver_objs.makeSolverPalace(FreeCAD.ActiveDocument, ana)
        FreeCAD.ActiveDocument.recompute()


class _ShowResults:
    """Reopen the last solve's results WITHOUT solving again.

    The results dialog used to exist only for the lifetime of the run that
    produced it: close it and the plots, the Touchstone export, the PDF report
    and "Show in 3D View" were all unreachable until you paid for the entire
    solve a second time. The result object is still in memory — there was
    simply no way back to it.
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_run.svg"),
            "MenuText": "Show Results",
            "ToolTip": "Reopen the last solve's results for this analysis "
                       "(plots, Touchstone, PDF report, Show in 3D View) "
                       "without running the solver again",
        }

    def IsActive(self):
        if FreeCAD.ActiveDocument is None:
            return False
        from emstudio.ui import run_gui

        ana = _active_analysis()
        return ana is not None and run_gui.last_result(ana) is not None

    def Activated(self):
        from emstudio.ui import run_gui

        ana = _active_analysis()
        if ana is None:
            _warn("No EM Analysis in this document yet.")
            return
        result = run_gui.last_result(ana)
        if result is None:
            _warn("No results for '{0}' yet in this session.\n\n"
                  "Press Run Solver once; afterwards this reopens the same "
                  "results without solving again. Results are not saved with "
                  "the document, so a FreeCAD restart clears them."
                  .format(ana.Label))
            return
        _open_results_for(result, ana)


def _open_results_for(result, analysis=None):
    """Open the right results dialog for whatever kind of result this is."""
    from emstudio.ui.results_dialog import show_sweep_results

    show_sweep_results(result, parent=FreeCADGui.getMainWindow(),
                       analysis=analysis)


#: Preference: pop the Pattern Frequencies dialog up inside Run Solver
#: (NEC2). Default ON — the pre-run pop-up exists because the menu command
#: alone was not discoverable (AJ could not find the scroll feature twice in
#: one day, v0.91.0 and again the same evening).
_PATTERN_ASK_PREF = "PatternFreqAskOnRun"


def _heal_solver_properties(solver):
    """Re-run the proxy's property migration on a live object. Never raises.

    ``onDocumentRestored`` adds new properties to old documents — but only
    for documents restored under THIS version. An object that slipped past
    that (created or restored under an older tree in a mixed-install
    session) simply lacks the new properties, and writing to it raises
    AttributeError. The proxy's ``_ensure_properties`` is idempotent by
    design, so calling it here is free on a healthy object and a repair on
    a stale one. Measured failure this guards: OK in Pattern Frequencies
    doing visibly nothing (AJ, 2026-08-06).
    """
    try:
        proxy = getattr(solver, "Proxy", None)
        ensure = getattr(proxy, "_ensure_properties", None)
        if ensure:
            ensure(solver)
    except Exception as exc:                  # noqa: BLE001 — best effort
        FreeCAD.Console.PrintWarning(
            "EMStudio: property migration on '{0}' failed: {1}\n".format(
                getattr(solver, "Label", "?"), exc))


class _PatternFrequencies:
    """Choose the band and spacing of the NEC2 radiation-pattern pass.

    Lives beside Run Solver because it is a pre-run decision, and it is a
    COMMAND rather than three properties in the editor because that is where
    it was: the switch existed from v0.90.0 and a user who wanted a swept
    pattern could not find it, which is a discoverability bug, not a docs one.
    """

    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_pattern_freq.svg"),
            "MenuText": "Pattern Frequencies…",
            "ToolTip": ("Compute a radiation pattern at several frequencies so "
                        "the results dialog can scroll the band (NEC2). One "
                        "extra solver run whatever the count."),
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from PySide import QtWidgets

        from emstudio.objects import query
        from emstudio.ui.pattern_freq_dialog import PatternFrequenciesDialog

        ana = _active_analysis()
        if ana is None:
            _warn("No EM Analysis in this document yet.")
            return
        # ⚠ openEMS belongs here too, as of 2026-08-22. Its solver now
        # DECLARES PatternFrequencies (it never did, so the horn template's
        # attempt to pin ~30 GHz sat behind a guard that was always False), and
        # a property the engine honours but no dialog can reach is only a
        # quieter version of the same defect. The dialog's cost sentence is
        # per backend — see PatternFrequenciesDialog.
        _PATTERN_TYPES = ("EMStudio::SolverNEC2", "EMStudio::SolverOpenEMS")
        pat_solvers = [s for s in query.get_solvers(ana)
                       if query.em_type(s) in _PATTERN_TYPES]
        # Selected solver wins, exactly as Run Solver does.
        for sel in FreeCADGui.Selection.getSelection():
            if query.em_type(sel) in _PATTERN_TYPES:
                pat_solvers = [sel]
                break
        if not pat_solvers:
            _warn("Per-frequency radiation patterns need a NEC2 or openEMS "
                  "solver — add one to this analysis first.")
            return
        if len(pat_solvers) > 1:
            _warn("Multiple pattern-capable solvers present — select the one "
                  "to set up.")
            return
        nec2_solvers = pat_solvers

        from emstudio.setup.solvers import PREF_GROUP
        params = FreeCAD.ParamGet(PREF_GROUP)
        _heal_solver_properties(nec2_solvers[0])
        dlg = PatternFrequenciesDialog(
            ana, nec2_solvers[0], parent=FreeCADGui.getMainWindow(),
            ask_on_run=params.GetBool(_PATTERN_ASK_PREF, True))
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return
        # This menu entrance is also where the Run Solver pop-up gets turned
        # back ON after being muted — the muted user cannot reach the
        # checkbox any other way.
        params.SetBool(_PATTERN_ASK_PREF, dlg.ask_on_run())
        try:
            summary = dlg.apply_to_solver()
        except Exception as exc:              # noqa: BLE001 — MUST be visible
            # An exception here previously died AFTER the dialog closed and
            # BEFORE any confirmation — the user pressed OK and "nothing
            # happened" (AJ, 2026-08-06, on a solver object missing the
            # Pattern properties). Whatever goes wrong past OK gets SAID.
            _warn("Could not store the pattern choice:\n\n{0}".format(exc))
            return
        FreeCAD.ActiveDocument.recompute()
        FreeCAD.Console.PrintMessage(
            "EMStudio: pattern frequencies — {0}\n".format(summary))
        QtWidgets.QMessageBox.information(
            FreeCADGui.getMainWindow(), "EMStudio — Pattern Frequencies",
            "{0}\n\nRun Solver to compute them.".format(summary))


class _RunSolver:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_run.svg"),
            "MenuText": "Run Solver",
            "ToolTip": "Run the selected solver (or the analysis' only solver) and plot results",
        }

    @staticmethod
    def _pattern_freq_prerun(ana, solver):
        """Pattern Frequencies as part of pressing Run (AJ, 2026-08-06).

        True = go ahead and solve; False = the user cancelled the run. The
        dialog appears pre-filled — recommendation live on a fresh solver,
        the stored choice otherwise — with OK relabelled "Run Solver", so
        the decision happens exactly where the cost is about to be paid.
        Muted via its own checkbox (preference), and skipped entirely when
        the analysis has no band to scroll (a single-frequency solve).
        """
        from PySide import QtWidgets

        from emstudio.objects.analysis import Analysis
        from emstudio.setup.solvers import PREF_GROUP
        from emstudio.ui.pattern_freq_dialog import PatternFrequenciesDialog

        params = FreeCAD.ParamGet(PREF_GROUP)
        if not params.GetBool(_PATTERN_ASK_PREF, True):
            return True
        f1, f2, pts = Analysis.freq_range_hz(ana)
        if pts < 2 or f2 <= f1:
            return True                      # nothing to scroll — no pop-up

        _heal_solver_properties(solver)
        dlg = PatternFrequenciesDialog(ana, solver,
                                       parent=FreeCADGui.getMainWindow(),
                                       prerun=True, ask_on_run=True)
        if dlg.exec_() != QtWidgets.QDialog.Accepted:
            return False
        params.SetBool(_PATTERN_ASK_PREF, dlg.ask_on_run())
        try:
            summary = dlg.apply_to_solver()
        except Exception as exc:              # noqa: BLE001 — MUST be visible
            _warn("Could not store the pattern choice:\n\n{0}".format(exc))
            return False
        FreeCAD.ActiveDocument.recompute()
        FreeCAD.Console.PrintMessage(
            "EMStudio: pattern frequencies — {0}\n".format(summary))
        return True

    @staticmethod
    def _nec2_preflight(ana, solver):
        """True to go ahead. Offers to REPAIR a solid-based analysis first.

        Returns False when the user cancelled or the repair failed — the caller
        must not start the run in that case.
        """
        from PySide import QtWidgets

        from emstudio.antenna import from_selection as fs
        from emstudio.setup import solvers as solver_setup
        from emstudio.solvers.base import nec2_engine
        from emstudio.solvers.nec2 import writer as wr

        # The engine the run will start, resolved as the runner resolves it:
        # nec2++ refuses wires that end part-way along another or cross it,
        # which nec2c runs, so the preflight must judge the model by the
        # engine's rules or it waves through a run the runner then refuses.
        # Nothing found: None (nec2c's rules) — the run itself then says
        # what to install.
        info = solver_setup.find_backend("nec2")
        engine = nec2_engine(info.path, info.version) if info.found else None
        # FEED IT AT ITS FOOT (AJ's rulings of 2026-10-26: "Feed it at its
        # foot", "Accept it", "Same treatment") — the port EMStudio placed on
        # a wire model it derived from a solid, or on a multi-edge wire the
        # user drew and picked for Antenna from Selection. Antenna from
        # Selection makes a FREE-SPACE analysis, so it feeds the middle edge;
        # a user who then gives this solver a ground plane would be fed in
        # mid-air — the model builds, so the solid repair below never runs
        # again, and the writer feeds a straight edge where it is. So, before
        # the model is built, every port still exactly where EMStudio put it
        # (its mark) is re-placed for THIS run's ground (its foot over a
        # ground plane, the middle edge in free space) and the move is said
        # in the Report view, with why; a port the user moved is never
        # touched, one with a load or line the user attached on its edge is
        # left (and that is said), and the user's wire is never edited
        # (from_selection.place_default_feeds). One helper for every path
        # that solves the analysis — this preflight, the Matching Designer's
        # antenna sweep, the Antenna Isolation Matrix (review 4, 2026-10-26:
        # an inline block here left the other paths solving the port
        # wherever it was last left). It never raises and never stops a run.
        fs.say_default_feeds(ana, solver)
        try:
            wr.build_wire_model(ana, solver, engine=engine)
            return True                       # already runnable, say nothing
        except (wr.LoadModelError, wr.ConnectionModelError,
                wr.SweepModelError, wr.FeedModelError) as exc:
            # A LOAD's problem (values never filled in, a vertex picked...) is
            # never the solid repair's to fix: that repair re-points every
            # material and port, and the load is still refused afterwards.
            # Before this, a fresh all-zero load in an analysis that also
            # referenced a solid offered exactly that (review, 2026-10-18).
            # Nor is a connection NEC-2 cannot solve (two ends that nearly
            # meet, a wire under the ground plane, a T or a crossing nec2++
            # refuses): the fix is an END the user drew, which the repair
            # leaves where it was. Nor a sweep at or below 0 Hz (2026-10-21):
            # the fix is the analysis's FrequencyStart / FrequencyStop, which
            # the repair keeps. Nor a fed curve EMStudio will not guess a
            # feed for (2026-10-26: an excited arch standing on the ground at
            # both ends): the fix is the curve the user drew, which the
            # repair leaves as it was.
            _warn(str(exc))
            return False
        except Exception as exc:              # noqa: BLE001 — reported below
            problem = str(exc)

        solid = fs.find_solid_reference(ana)
        if solid is None:
            # Not the solid case. Still show the (now actionable) message.
            _warn(problem)
            return False

        box = QtWidgets.QMessageBox(FreeCADGui.getMainWindow())
        box.setIcon(QtWidgets.QMessageBox.Question)
        box.setWindowTitle("EMStudio — this needs a wire model first")
        box.setText(
            "'{0}' is a SOLID, and NEC2 cannot solve a solid.\n\n"
            "NEC2 is a thin-wire solver: it models a conductor as a centre "
            "line plus a radius. Your coil has both — they just have to be "
            "measured off the body first.\n\n"
            "I can do that now: follow the conductor's centreline, take its "
            "radius from the cross-section, point your material and feed at "
            "the result, and keep your solver and sweep. Nothing you have set "
            "up is thrown away.".format(solid.Label))
        fix = box.addButton("Build the wire model and run  (recommended)",
                            QtWidgets.QMessageBox.AcceptRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        box.setDefaultButton(fix)
        box.exec_()
        if box.clickedButton() is not fix:
            return False

        try:
            # The ground of the solver this run starts decides the feed: the
            # middle link, or the wire model's foot over a ground plane.
            info = fs.repair_for_wire_solver(FreeCAD.ActiveDocument, ana,
                                             source_obj=solid, solver=solver)
        except Exception as exc:              # noqa: BLE001
            _warn("Could not derive the wire model from '{0}':\n\n{1}"
                  .format(solid.Label, exc))
            return False

        # If it is now the WRONG solver for this conductor, say so here too --
        # the same assist the Antenna-from-Selection path gives.
        adv = info["plan"].get("solver_advice")
        extra = ""
        if adv:
            extra = "\n\nHEADS UP:\n" + adv["plain"]
        QtWidgets.QMessageBox.information(
            FreeCADGui.getMainWindow(), "EMStudio — fixed",
            "Wire model built from '{0}':\n\n  {1}\n\nRunning now.{2}".format(
                solid.Label, "\n  ".join(info["changed"]), extra))
        return True

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import query
        from emstudio.ui import run_gui

        ana = _active_analysis()
        if ana is None:
            _warn("No EM Analysis in this document yet.")
            return
        # selected solver wins; else the analysis' single solver
        solver = None
        for sel in FreeCADGui.Selection.getSelection():
            if query.em_type(sel).startswith("EMStudio::Solver"):
                solver = sel
                break
        if solver is None:
            solvers = query.get_solvers(ana)
            if len(solvers) == 1:
                solver = solvers[0]
            elif not solvers:
                _warn("Add a solver to the analysis first (NEC2 or openEMS).")
                return
            else:
                _warn("Multiple solvers present — select the one to run.")
                return

        stype = query.em_type(solver)
        # A load openEMS cannot take (a NEC-2 wire edge, a Fixed R + jX, an
        # all-zero one, a slanted line...) and a TransmissionLine object are
        # refused by the openEMS writer; any load is refused by Palace. Say
        # so HERE, before the pattern and cost dialogs ask the user to
        # confirm a run that cannot happen.
        if stype == "EMStudio::SolverOpenEMS":
            from emstudio.solvers.openems import writer as _oew

            why = _oew.loads_preflight(ana)
            if why:
                _warn(why)
                return
        if stype == "EMStudio::SolverPalace":
            why = query.loads_refusal(
                ana, "Palace",
                remedy="Palace's own lumped element would be a parallel "
                       "R-L-C on a mesh face, which EMStudio does not build "
                       "yet. Remove the load(s), or solve this analysis with "
                       "NEC-2 (a load on a wire edge) or openEMS (a load "
                       "across a gap).")
            if why:
                _warn(why)
                return
        if stype == "EMStudio::SolverNEC2":
            from emstudio.solvers import nec2

            # PREFLIGHT, AND OFFER THE FIX. Building the wire model is cheap
            # and it is exactly what the run does first, so failing here costs
            # nothing and lets us respond with an action instead of an error.
            #
            # WHY: a user drew a solid helix, attached a material, a port and
            # this solver, pressed Run, and got "port must reference a wire
            # edge" with nowhere to go. Every one of those steps was
            # reasonable. NEC2 simply cannot use a body — and the workbench
            # already knows how to derive the centreline from one, so refusing
            # was a choice, not a limitation.
            if not self._nec2_preflight(ana, solver):
                return

            # The pattern-band choice rides the Run click itself — see
            # _pattern_freq_prerun. AFTER the preflight: a repaired wire
            # model can change nothing about the band, but a cancelled
            # repair must not leave a half-configured solver behind.
            if not self._pattern_freq_prerun(ana, solver):
                return

            def run_fn(a, s, cb):
                return nec2.run(a, s, line_callback=cb)
        elif stype == "EMStudio::SolverOpenEMS":
            from emstudio.solvers import openems

            # Same pre-run pattern-band choice as NEC2, and only when this run
            # will actually produce a far field — asking about pattern
            # frequencies before an S-parameter-only solve would be a dialog
            # about nothing.
            if bool(getattr(solver, "ComputeFarField", False)):
                if not self._pattern_freq_prerun(ana, solver):
                    return

            def run_fn(a, s, cb):
                return openems.run(
                    a, s, line_callback=cb,
                    full_smatrix=bool(getattr(s, "FullSMatrix", False)))
        elif stype == "EMStudio::SolverElmer":
            # magnetics result is not an S11 sweep — generic runner + own dialog
            from emstudio.solvers import elmer

            def run_elmer(_a, _s, cb):
                return elmer.run(ana, solver, line_callback=cb)

            def on_success(result):
                from emstudio.ui.magnetics_dialog import MagneticsResultsDialog

                FreeCAD.Console.PrintMessage(
                    "EMStudio: magnetics solve finished in {0:.1f}s "
                    "(results in {1})\n".format(
                        result.meta.get("duration_s", -1.0),
                        result.meta.get("workdir", "?")))
                MagneticsResultsDialog(result, parent=FreeCADGui.getMainWindow()).exec()

            if not run_gui.confirm_solve(FreeCADGui.getMainWindow(), "elmer",
                                         ana, solver, label=solver.Label):
                FreeCAD.Console.PrintMessage(
                    "EMStudio: solve cancelled before it started.\n")
                return

            def on_success_timed(result):
                run_gui.record_solve("elmer", ana, solver, result)
                on_success(result)

            run_gui.run_generic_gui("Running {0}".format(solver.Label), run_elmer,
                                    on_success_timed,
                                    parent=FreeCADGui.getMainWindow())
            return
        elif stype == "EMStudio::SolverPalace":
            from emstudio.solvers import palace

            driven = str(getattr(solver, "AnalysisType", "Eigenmode")).startswith(
                "Driven S-parameters")  # wave (waveguide) or coax (lumped) ports

            def run_palace(_a, _s, cb):
                return palace.run(ana, solver, line_callback=cb)

            if driven:
                # S-parameter sweep — reuse the antenna results dialog
                def on_success(result):
                    from emstudio.ui.results_dialog import show_sweep_results

                    f_min, s11_min = result.min_s11()
                    FreeCAD.Console.PrintMessage(
                        "EMStudio: Palace S-parameter solve finished in {0:.1f}s "
                        "(results in {1})\n".format(
                            result.meta.get("duration_s", -1.0),
                            result.meta.get("workdir", "?")))
                    show_sweep_results(result,
                                       parent=FreeCADGui.getMainWindow(),
                                       analysis=ana)
            else:
                def on_success(result):
                    from emstudio.ui.eigenmode_dialog import EigenModeResultsDialog

                    FreeCAD.Console.PrintMessage(
                        "EMStudio: eigenmode solve finished in {0:.1f}s — "
                        "fundamental {1:.5f} GHz (results in {2})\n".format(
                            result.meta.get("duration_s", -1.0),
                            result.dominant_ghz() or 0.0,
                            result.meta.get("workdir", "?")))
                    EigenModeResultsDialog(result, parent=FreeCADGui.getMainWindow()).exec()

            if not run_gui.confirm_solve(FreeCADGui.getMainWindow(), "palace",
                                         ana, solver, label=solver.Label):
                FreeCAD.Console.PrintMessage(
                    "EMStudio: solve cancelled before it started.\n")
                return

            def on_success_timed(result):
                run_gui.record_solve("palace", ana, solver, result)
                on_success(result)

            run_gui.run_generic_gui("Running {0}".format(solver.Label), run_palace,
                                    on_success_timed,
                                    parent=FreeCADGui.getMainWindow())
            return
        elif stype == "EMStudio::SolverOpenFOAM":
            # Convection is not a sweep: it runs through its OWN dialog, which
            # owns the factor caching (mixed bundles store per-group, so a
            # second copy of that logic here would be a second place to get it
            # wrong). Delegate rather than duplicate.
            #
            # Without this branch Run Solver fell through to "Unknown solver
            # type", which reads like a corrupt document rather than "use the
            # other command" — and the object is named `Solver...` and sits in
            # the tree beside SolverNEC2, so Run Solver is the obvious thing to
            # press (AJ hit exactly this, 2026-08-13).
            _Convection().Activated(solver)
            return
        else:
            _warn("Unknown solver type: {0}".format(stype))
            return

        run_gui.run_solver_gui(ana, solver, run_fn, parent=FreeCADGui.getMainWindow())


class _TemplateDipole:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_dipole.svg"),
            "MenuText": "Template: Wire Dipole",
            "ToolTip": "Create a ready-to-run center-fed half-wave dipole (NEC2)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.dipole")
        FreeCADGui.doCommand("emstudio.templates.dipole.makeDipole()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateMonopole:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_monopole.svg"),
            "MenuText": "Template: Monopole over Ground (VLF/LF)",
            "ToolTip": "Create a ready-to-run vertical monopole over a ground plane "
                       "(NEC2): a short lambda/10 mast at 100 kHz — base-fed, "
                       "perfect ground by default (switch the solver's GroundType "
                       "to Finite for real earth loss / efficiency)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.monopole")
        FreeCADGui.doCommand("emstudio.templates.monopole.makeMonopole()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplatePatch:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_patch.svg"),
            "MenuText": "Template: Patch Antenna",
            "ToolTip": "Create a ready-to-run 2.4 GHz microstrip patch antenna (openEMS)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.patch")
        FreeCADGui.doCommand("emstudio.templates.patch.makePatch()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateSolenoid3D:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_solenoid3d.svg"),
            "MenuText": "Template: 3-D Solenoid (Magnetostatic)",
            "ToolTip": "Create a ready-to-run GENERAL 3-D magnetostatic "
                       "analysis: an air-core tube coil solved by the "
                       "WhitneyAV chain (Elmer) — swap in any closed coil "
                       "solid",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.solenoid3d")
        FreeCADGui.doCommand("emstudio.templates.solenoid3d.makeSolenoid3D()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateInduction:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_induction.svg"),
            "MenuText": "Template: Induction Heating",
            "ToolTip": "Create a ready-to-run induction-heating analysis: "
                       "coil + aluminum billet (Elmer, axisymmetric)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.induction")
        FreeCADGui.doCommand("emstudio.templates.induction.makeInduction()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateWpt:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_wpt.svg"),
            "MenuText": "Template: WPT Coil Pair",
            "ToolTip": "Create a ready-to-run wireless-power coil pair: "
                       "L, M and coupling k (Elmer, axisymmetric)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.wpt")
        FreeCADGui.doCommand("emstudio.templates.wpt.makeWptPair()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateCavity:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_cavity.svg"),
            "MenuText": "Template: Resonant Cavity",
            "ToolTip": "Create a ready-to-run rectangular-cavity eigenmode "
                       "analysis (Palace FEM); fundamental ~4.5 GHz",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.cavity")
        FreeCADGui.doCommand("emstudio.templates.cavity.makeCavity()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateCylCavity:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_cylcavity.svg"),
            "MenuText": "Template: Cylindrical Cavity",
            "ToolTip": "Create a ready-to-run cylindrical-cavity eigenmode "
                       "analysis (Palace FEM, general 3-D geometry via BREP); "
                       "fundamental TM010 ~3.82 GHz",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.cylcavity")
        FreeCADGui.doCommand("emstudio.templates.cylcavity.makeCylCavity()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateWaveguide:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_waveguide.svg"),
            "MenuText": "Template: WR-90 Waveguide",
            "ToolTip": "Create a ready-to-run WR-90 waveguide S-parameter "
                       "analysis (Palace FEM, wave ports, X-band)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.waveguide")
        FreeCADGui.doCommand("emstudio.templates.waveguide.makeWaveguide()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateCircWaveguide:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_circwg.svg"),
            "MenuText": "Template: Circular Waveguide",
            "ToolTip": "Create a ready-to-run circular-waveguide S-parameter "
                       "analysis (Palace FEM, general-BREP wave ports on a "
                       "cylinder); dominant TE11, cutoff ~2.93 GHz at R=30 mm",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.circwaveguide")
        FreeCADGui.doCommand("emstudio.templates.circwaveguide.makeCircWaveguide()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateCoax:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_coax.svg"),
            "MenuText": "Template: Coaxial Line",
            "ToolTip": "Create a ready-to-run coaxial-line S-parameter analysis "
                       "(Palace FEM, radial lumped ports); ~50 ohm air line",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.coax")
        FreeCADGui.doCommand("emstudio.templates.coax.makeCoax()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateMsl:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_msl.svg"),
            "MenuText": "Template: Microstrip Notch Filter",
            "ToolTip": "Create a ready-to-run microstrip notch filter: two-port "
                       "S-parameters with a quarter-wave open stub (openEMS, "
                       "trace-aware meshing); notch ~3.7 GHz",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.msl_filter")
        FreeCADGui.doCommand("emstudio.templates.msl_filter.makeNotchFilter()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _TemplateCositePair:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_tpl_cosite_pair.svg"),
            "MenuText": "Template: Co-site Antenna Pair",
            "ToolTip": "Create two parallel half-wave dipoles (NEC2, two ports) at "
                       "0.5-wavelength spacing — run 'Antenna Isolation Matrix' on "
                       "it to extract the coupling/isolation between them",
        }

    def IsActive(self):
        return True

    def Activated(self):
        FreeCADGui.addModule("emstudio.templates.cosite_pair")
        FreeCADGui.doCommand("emstudio.templates.cosite_pair.makeCositePair()")
        doc = FreeCAD.ActiveDocument
        if doc is not None:
            doc.recompute()
        if FreeCAD.GuiUp:
            FreeCADGui.SendMsgToActiveView("ViewFit")


class _IsolationMatrix:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_isolation.svg"),
            "MenuText": "Antenna Isolation Matrix",
            "ToolTip": "Extract the antenna-to-antenna isolation/coupling matrix of "
                       "the active analysis (needs 2+ ports on wire antennas; NEC2 "
                       "Y-matrix, one solve per port) — the co-site coupling input. "
                       "An analysis holding a transmission line or a lumped load "
                       "is refused, naming it: the drive decks are wires and "
                       "feeds only",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import query
        from emstudio.ui import run_gui

        ana = _active_analysis()
        if ana is None:
            _warn("No EM Analysis in this document yet.")
            return
        if len(query.get_ports(ana)) < 2:
            _warn("Antenna isolation needs at least two ports (one feed per "
                  "antenna). Try Template: Co-site Antenna Pair.")
            return
        solvers = [s for s in query.get_solvers(ana)
                   if query.em_type(s) == "EMStudio::SolverNEC2"]
        if not solvers:
            _warn("Add a NEC2 solver to the analysis first.")
            return
        solver = solvers[0]
        from emstudio.cosite import isolation

        # A TransmissionLine in the analysis is refused HERE, in the
        # builder's own words, before the user is asked to confirm N solves
        # that could only end in the same refusal (isolation.lines_refusal:
        # the drive decks carry no TL card, and the matrix used to come back
        # without the line, unsaid).
        why = isolation.lines_refusal(ana)
        if why:
            _warn("Antenna Isolation Matrix: " + why)
            return
        # The port EMStudio placed (Antenna from Selection's) follows THIS
        # solver's ground plane, as in Run Solver — here, on the GUI thread,
        # before the confirm box and the worker (review 4, 2026-10-26: the
        # matrix solved the port wherever it was last left).
        from emstudio.antenna import from_selection as fs

        fs.say_default_feeds(ana, solver)

        def run_iso(_a, _s, cb):
            return isolation.isolation_matrix(ana, solver, line_callback=cb)

        def on_success(result):
            from emstudio.cosite import isolation
            from PySide import QtGui, QtWidgets

            FreeCAD.Console.PrintMessage(
                "EMStudio: isolation matrix ({0} antennas) in {1}\n".format(
                    len(result["labels"]), result.get("workdir", "?")))
            dlg = QtWidgets.QDialog(FreeCADGui.getMainWindow())
            enter_keys.guard(dlg)        # Enter never presses a merely focused button
            dlg.setWindowTitle("EMStudio — Antenna Isolation")
            lay = QtWidgets.QVBoxLayout(dlg)
            view = QtWidgets.QPlainTextEdit()
            view.setReadOnly(True)
            view.setFont(QtGui.QFont("Monospace"))
            view.setPlainText(isolation.summary_text(result))
            lay.addWidget(view)
            btn = QtWidgets.QPushButton("Close")
            btn.clicked.connect(dlg.accept)
            lay.addWidget(btn)
            dlg.resize(520, 380)
            dlg.exec()

        if not run_gui.confirm_solve_work(
                FreeCADGui.getMainWindow(), "nec2", _iso_work(ana),
                label="Antenna isolation matrix (NEC2)"):
            return
        run_gui.run_generic_gui("Antenna isolation matrix", run_iso, on_success,
                                parent=FreeCADGui.getMainWindow())


class _SweepGap:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_sweep.svg"),
            "MenuText": "WPT: Sweep Coil Gap",
            "ToolTip": "Parametric study: solve coupling k across a range of "
                       "coil-pair gaps and plot k(gap) (Elmer, needs 2 coils)",
        }

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        from emstudio.objects import query
        from emstudio.solvers.elmer.model import build_axi_model
        from emstudio.solvers.elmer.sweep import sweep_wpt_gap
        from emstudio.ui import run_gui

        ana = _active_analysis()
        if ana is None:
            _warn("No EM Analysis in this document yet.")
            return
        solvers = [s for s in query.get_solvers(ana)
                   if query.em_type(s) == "EMStudio::SolverElmer"]
        if not solvers:
            _warn("Add an Elmer Magnetics Solver and two coils first.")
            return
        try:
            model = build_axi_model(ana, solvers[0])
        except Exception as exc:  # noqa: BLE001 — surface the model error
            _warn("Cannot build the magnetics model:\n{0}".format(exc))
            return
        coils = [b for b in model["bodies"] if b.get("coil")]
        if len(coils) != 2:
            _warn("Gap sweep needs exactly two coils (found {0}).".format(len(coils)))
            return
        # current centroid separation, then a range around it (clamped so the
        # coils never overlap)
        cz = sorted(0.5 * (b["z0"] + b["z1"]) for b in coils)
        gap0 = cz[1] - cz[0]
        min_gap = max(b["z1"] - b["z0"] for b in coils) * 1.2
        gaps = [max(min_gap, gap0 * f) for f in (0.5, 0.75, 1.0, 1.5, 2.0, 3.0)]
        gaps = sorted(set(round(g, 3) for g in gaps))

        def run_fn(_a, _s, cb):
            return sweep_wpt_gap(model, gaps, line_callback=cb)

        def on_success(curve):
            from emstudio.ui.sweep_dialog import GapSweepDialog

            GapSweepDialog(curve, parent=FreeCADGui.getMainWindow()).exec()

        if not run_gui.confirm_solve_work(
                FreeCADGui.getMainWindow(), "elmer", float(len(gaps)) * 1000.0,
                label="WPT gap sweep ({0} Elmer solves)".format(len(gaps))):
            return
        run_gui.run_generic_gui("WPT gap sweep ({0} points)".format(len(gaps)),
                                run_fn, on_success,
                                parent=FreeCADGui.getMainWindow())


class _CableDesigner:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_cable.svg"),
            "MenuText": "Cable Designer",
            "ToolTip": "Cable Designer: Litz constructions (Types 1-9, AC "
                       "resistance), coax TEM analytics (Z0/VF/attenuation + "
                       "Palace full-wave verify), single-wire skin "
                       "effect/ampacity, and twisted-pair differential Z0 "
                       "(UTP/STP, Cat5e/Cat6 presets)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.ui.cable_dialog import CableDesignerDialog

        dlg = CableDesignerDialog(parent=FreeCADGui.getMainWindow())
        dlg.exec()


class _ElementDesigner:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_element.svg"),
            "MenuText": "Element Designer",
            "ToolTip": "Design one radiating element from requirements: "
                       "recommended family with rationale, wire synthesis "
                       "(dipole/monopole/folded/fraction verticals, measured "
                       "K curve), predicted Z/gain, NEC2 verify, and "
                       "Accept -> Generate a runnable analysis. Eight "
                       "families: wire, Yagi-Uda, microstrip patch, LPDA, "
                       "small antenna, pyramidal horn, printed inverted-F "
                       "and PIFA (ROADMAP section 1)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.ui.element_dialog import ElementDesignerDialog

        dlg = ElementDesignerDialog(parent=FreeCADGui.getMainWindow())
        dlg.exec()


class _SmallAntennaDesigner:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_small_antenna.svg"),
            "MenuText": "Small-Antenna Designer (VLF/LF)",
            "ToolTip": "Electrically-small antenna analytics: short monopole/dipole/"
                       "loop radiation resistance, effective height, efficiency, "
                       "Chu Q/bandwidth, loading — with a band->method picker",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.ui.small_antenna_dialog import SmallAntennaDialog

        dlg = SmallAntennaDialog(parent=FreeCADGui.getMainWindow())
        dlg.exec()


class _CositeCalculator:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_cosite.svg"),
            "MenuText": "Co-site Interference Calculator",
            "ToolTip": "Co-site EMC: intermodulation products, receiver "
                       "desensitization, broadband noise and frequency-plan "
                       "clashes over a list of co-located radios",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.ui.cosite_dialog import CositeDialog

        dlg = CositeDialog(parent=FreeCADGui.getMainWindow())
        dlg.exec()


class _LinkBudget:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_link.svg"),
            "MenuText": "Point-to-Point Link Budget",
            "ToolTip": "Propagation path loss (free-space + two-ray plane-earth), "
                       "received power, fade margin and field strength for a "
                       "point-to-point link (ROADMAP §6 coverage/propagation)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.ui.link_dialog import LinkBudgetDialog

        dlg = LinkBudgetDialog(parent=FreeCADGui.getMainWindow())
        dlg.exec()


class _Coverage:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_coverage.svg"),
            "MenuText": "Area Coverage Map",
            "ToolTip": "Predict a transmitter's coverage footprint (received power / "
                       "field strength) over a lat/lon grid, with optional DEM "
                       "terrain shadowing and antenna-pattern modulation, and "
                       "export to a Google-Earth KML (ROADMAP §6 coverage)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.ui.coverage_dialog import CoverageDialog

        dlg = CoverageDialog(parent=FreeCADGui.getMainWindow())
        dlg.exec()


class _MultiStationCoverage:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_multicoverage.svg"),
            "MenuText": "Multi-Station Service / Interference",
            "ToolTip": "Compose two or more transmitters' coverage into wanted/"
                       "unwanted (D/U) service & interference contours: per cell "
                       "threshold on the wanted-to-unwanted field ratio against an "
                       "FCC/ITU protection ratio (served / interference-limited / "
                       "no-service), plus a best-server view and KML (ROADMAP §6)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.ui.multistation_dialog import MultiStationDialog

        dlg = MultiStationDialog(parent=FreeCADGui.getMainWindow())
        dlg.exec()


class _DetectSolvers:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_solverdetect.svg"),
            "MenuText": "Detect / Install Solvers",
            "ToolTip": "Solver setup wizard: detect openEMS / NEC2 / "
                       "FastHenry / Elmer / Palace / Gmsh / OpenFOAM, "
                       "one-line apt command, guided no-sudo source builds, "
                       "and one-click Install buttons on Windows",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.setup import solvers

        report = solvers.install_report_text()
        FreeCAD.Console.PrintMessage(report + "\n")

        from emstudio.ui.installer_dialog import SolverInstallerDialog

        SolverInstallerDialog(parent=FreeCADGui.getMainWindow()).exec()


class _ProTeaser:
    """Stands in for a Pro command in the FREE build only.

    Never registered here: ``tools/export_free.py`` re-points the paid
    ``addCommand`` lines at ``_ProTeaser("<key>")`` on the way out, so in this
    private tree the real designers are registered and this class is unused.
    It lives in commands.py rather than in the exported diff so that the free
    build's registration line stays a one-liner the exporter can write, and so
    this file still parses and imports identically in both trees.

    All of the copy and the dialog live in ``emstudio/ui/pro_teaser.py``.
    """

    def __init__(self, key):
        self.key = key

    def _feature(self):
        from emstudio.ui.pro_teaser import FEATURES

        return FEATURES[self.key]

    def GetResources(self):
        feat = self._feature()
        return {
            "Pixmap": icon_path("emstudio_pro.svg"),
            "MenuText": feat["menu"],
            "ToolTip": feat["blurb"],
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.ui.pro_teaser import show_teaser

        show_teaser(self.key, FreeCADGui.getMainWindow())


class _Licence:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_licence.svg"),
            "MenuText": "EMStudio Pro — install / activate",
            "ToolTip": "Install the EMStudio Pro module from the zip you "
                       "downloaded after purchase, and enter your licence key. "
                       "Also shows whether Pro is currently active.",
        }

    def IsActive(self):
        # Always available: a user must be able to reach this with no document
        # open, and BEFORE Pro is installed — that is the whole point of it.
        return True

    def Activated(self):
        from emstudio.ui.licence_dialog import show_licence_dialog

        show_licence_dialog(FreeCADGui.getMainWindow())


class _About:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_about.svg"),
            "MenuText": "About EMStudio",
            "ToolTip": "What EMStudio is, its version and development status, "
                       "the solver backends it drives, and credits",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.ui.about_dialog import show_about

        show_about(FreeCADGui.getMainWindow())


class _Legal:
    def GetResources(self):
        return {
            "Pixmap": icon_path("emstudio_legal.svg"),
            "MenuText": "Legal notice && disclaimer",
            "ToolTip": "Intended use (educational / hobbyist / experimental), "
                       "no warranty, no liability, your duty to verify every "
                       "result, and the EMStudio / AJJ3 brand notice",
        }

    def IsActive(self):
        return True

    def Activated(self):
        from emstudio.ui.about_dialog import show_legal

        show_legal(FreeCADGui.getMainWindow())


def register():
    """Register all EMStudio commands with FreeCADGui (idempotent)."""
    FreeCADGui.addCommand(CMD_ANTENNA_FROM_SEL, _AntennaFromSelection())
    FreeCADGui.addCommand(CMD_SHOW_RESULTS, _ShowResults())
    FreeCADGui.addCommand(CMD_ANALYSIS, _CreateAnalysis())
    FreeCADGui.addCommand(CMD_MATERIAL, _CreateMaterial())
    FreeCADGui.addCommand(CMD_PORT, _CreatePort())
    FreeCADGui.addCommand(CMD_LOAD, _CreateLoad())
    FreeCADGui.addCommand(CMD_WAVE_PORTS, _WavePortsFromSelection())
    FreeCADGui.addCommand(CMD_COIL, _CreateCoil())
    FreeCADGui.addCommand(CMD_LEAVE_OUT, _LeaveOut())
    FreeCADGui.addCommand(CMD_LEFT_OUT_LOOK, _LeftOutLook())
    FreeCADGui.addCommand(CMD_SOLVER_NEC2, _AddSolverNEC2())
    FreeCADGui.addCommand(CMD_SOLVER_OPENEMS, _AddSolverOpenEMS())
    FreeCADGui.addCommand(CMD_SOLVER_ELMER, _AddSolverElmer())
    FreeCADGui.addCommand(CMD_SOLVER_OPENFOAM, _AddSolverOpenFOAM())
    FreeCADGui.addCommand(CMD_CONVECTION, _Convection())
    FreeCADGui.addCommand(CMD_CONVECTION_FIELD, _ConvectionField())
    FreeCADGui.addCommand(CMD_SOLID_CONVECTION, _SolidConvection())
    FreeCADGui.addCommand(CMD_CHT, _ChtConvection())
    FreeCADGui.addCommand(CMD_WIND, _WindLoading())
    FreeCADGui.addCommand(CMD_SOLVER_PALACE, _AddSolverPalace())
    FreeCADGui.addCommand(CMD_PATTERN_FREQS, _PatternFrequencies())
    FreeCADGui.addCommand(CMD_RUN, _RunSolver())
    FreeCADGui.addCommand(CMD_TPL_DIPOLE, _TemplateDipole())
    FreeCADGui.addCommand(CMD_TPL_MONOPOLE, _TemplateMonopole())
    FreeCADGui.addCommand(CMD_TPL_PATCH, _TemplatePatch())
    FreeCADGui.addCommand(CMD_TPL_INDUCTION, _TemplateInduction())
    FreeCADGui.addCommand(CMD_TPL_WPT, _TemplateWpt())
    FreeCADGui.addCommand(CMD_TPL_SOLENOID3D, _TemplateSolenoid3D())
    FreeCADGui.addCommand(CMD_TPL_CAVITY, _TemplateCavity())
    FreeCADGui.addCommand(CMD_TPL_CYLCAVITY, _TemplateCylCavity())
    FreeCADGui.addCommand(CMD_TPL_WAVEGUIDE, _TemplateWaveguide())
    FreeCADGui.addCommand(CMD_TPL_CIRCWG, _TemplateCircWaveguide())
    FreeCADGui.addCommand(CMD_TPL_COAX, _TemplateCoax())
    FreeCADGui.addCommand(CMD_TPL_MSL, _TemplateMsl())
    FreeCADGui.addCommand(CMD_TPL_COSITE_PAIR, _TemplateCositePair())
    FreeCADGui.addCommand(CMD_ISOLATION, _IsolationMatrix())
    FreeCADGui.addCommand(CMD_SWEEP_GAP, _SweepGap())
    FreeCADGui.addCommand(CMD_LITZ, _CableDesigner())
    FreeCADGui.addCommand(CMD_ELEMENT, _ElementDesigner())
    FreeCADGui.addCommand(CMD_SYSTEM_MATCHING, _ProTeaser("matching"))
    FreeCADGui.addCommand(CMD_FILTER, _ProTeaser("filters"))
    FreeCADGui.addCommand(CMD_ARRAY, _ProTeaser("array"))
    FreeCADGui.addCommand(CMD_SMALL_ANTENNA, _SmallAntennaDesigner())
    FreeCADGui.addCommand(CMD_COSITE, _CositeCalculator())
    FreeCADGui.addCommand(CMD_LINK, _LinkBudget())
    FreeCADGui.addCommand(CMD_COVERAGE, _Coverage())
    FreeCADGui.addCommand(CMD_MULTICOVERAGE, _MultiStationCoverage())
    FreeCADGui.addCommand(CMD_RFDF, _ProTeaser("rfdf"))
    FreeCADGui.addCommand(CMD_ASSISTANT, _ProTeaser("assistant"))
    FreeCADGui.addCommand(CMD_DETECT, _DetectSolvers())
    FreeCADGui.addCommand(CMD_ABOUT, _About())
    FreeCADGui.addCommand(CMD_LEGAL, _Legal())
    FreeCADGui.addCommand(CMD_LICENCE, _Licence())
