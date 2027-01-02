# SPDX-License-Identifier: LGPL-2.1-or-later
"""The EM Analysis container object.

An *EM Analysis* is the root of every EMStudio simulation. Like FreeCAD FEM's
``Fem::FemAnalysis``, it is a **group** that owns the child objects of a study
(solver settings, material assignments, ports, boundary conditions, mesh, results).
We implement it as a scripted ``App::DocumentObjectGroupPython`` via the Proxy pattern,
because the C++ analysis type cannot be subclassed from Python.

Design notes
------------
* GUI-safe: the ViewProvider is only defined/attached when ``FreeCAD.GuiUp`` is true,
  so this module imports cleanly under ``freecadcmd`` and plain pytest.
* Serialization uses the FreeCAD 1.x ``dumps``/``loads`` protocol with ``__getstate__``/
  ``__setstate__`` shims so the same code loads under 0.21.x.
* ``makeAnalysis`` is the public factory the command layer and tests call.
"""

from __future__ import annotations

import FreeCAD

# Property group label shown in the FreeCAD property editor.
_GROUP = "EMStudio"
_GROUP_FREQ = "Frequency Sweep"
_GROUP_DOMAIN = "Simulation Domain"
_GROUP_MESH = "Mesh"

# openEMS boundary condition names (applied per domain face).
BOUNDARY_CONDITIONS = ["PML_8", "MUR", "PEC", "PMC"]


class Analysis:
    """Proxy for an EMStudio EM Analysis group object."""

    Type = "EMStudio::Analysis"

    def __init__(self, obj):
        obj.Proxy = self
        self._ensure_properties(obj)
        # A NEW analysis: see the AutoFineMesh note in _ensure_properties.
        obj.AutoFineMesh = True

    # -- property setup -----------------------------------------------------
    def _ensure_properties(self, obj):
        """Add EMStudio properties idempotently (safe on reload/migration)."""
        props = obj.PropertiesList
        if "EMStudioType" not in props:
            obj.addProperty(
                "App::PropertyString",
                "EMStudioType",
                _GROUP,
                "Object type tag used by EMStudio to identify this object",
            )
            obj.EMStudioType = self.Type
            obj.setEditorMode("EMStudioType", 1)  # read-only in the editor
        if "SchemaVersion" not in props:
            obj.addProperty(
                "App::PropertyInteger",
                "SchemaVersion",
                _GROUP,
                "EMStudio data-schema version, for forward migration",
            )
            obj.SchemaVersion = 1
            obj.setEditorMode("SchemaVersion", 1)
        # Frequency sweep
        if "FrequencyStart" not in props:
            obj.addProperty(
                "App::PropertyFrequency",
                "FrequencyStart",
                _GROUP_FREQ,
                "Sweep start frequency",
            )
            obj.FrequencyStart = "100 MHz"
        if "FrequencyStop" not in props:
            obj.addProperty(
                "App::PropertyFrequency",
                "FrequencyStop",
                _GROUP_FREQ,
                "Sweep stop frequency",
            )
            obj.FrequencyStop = "1 GHz"
        if "FrequencyPoints" not in props:
            obj.addProperty(
                "App::PropertyInteger",
                "FrequencyPoints",
                _GROUP_FREQ,
                "Number of frequency points in post-processed sweeps",
            )
            obj.FrequencyPoints = 201
        # Simulation domain (openEMS)
        for bc_name, default in (
            ("BoundaryXmin", "MUR"), ("BoundaryXmax", "MUR"),
            ("BoundaryYmin", "MUR"), ("BoundaryYmax", "MUR"),
            ("BoundaryZmin", "MUR"), ("BoundaryZmax", "MUR"),
        ):
            if bc_name not in props:
                obj.addProperty(
                    "App::PropertyEnumeration",
                    bc_name,
                    _GROUP_DOMAIN,
                    "Absorbing/reflecting boundary on this domain face (openEMS)",
                )
                setattr(obj, bc_name, BOUNDARY_CONDITIONS)
                setattr(obj, bc_name, default)
        if "DomainPaddingWavelengths" not in props:
            obj.addProperty(
                "App::PropertyFloat",
                "DomainPaddingWavelengths",
                _GROUP_DOMAIN,
                "Air padding around the geometry, in wavelengths at the center frequency",
            )
            obj.DomainPaddingWavelengths = 0.25
        # Mesh (openEMS FDTD grid)
        if "MeshResolution" not in props:
            # ⚠ The COST of this number was invisible until v1.14.0: a forum
            # user followed an EMStudio refusal to "raise MeshResolution", set
            # 2700, and built a 9.4e9-cell grid openEMS cannot index (and ~1.2
            # TB of RAM). Cells grow as its CUBE, so the tooltip says so in
            # numbers. ⚠ Kept App::PropertyInteger on purpose — changing the
            # type (e.g. to a constrained integer) would change what saved
            # documents load as; the preflight is the real guard. The limits
            # quoted here are openems/preflight.py's constants — keep them in
            # step. Saved documents keep the tooltip they were created with.
            obj.addProperty(
                "App::PropertyInteger",
                "MeshResolution",
                _GROUP_MESH,
                "openEMS: target mesh lines per wavelength at the highest "
                "sweep frequency. The FDTD cell count grows as the CUBE of "
                "this (doubling it is ~8x the cells and ~16x the run time). "
                "Typical 20-60; small parts are refined locally. openEMS "
                "cannot index 1,431,655,765 cells or more, and a run needs "
                "about 125 bytes per cell (1.25 GB per 10 million) - EMStudio "
                "prints the cell count and refuses a grid over either limit "
                "before openEMS starts.",
            )
            obj.MeshResolution = 20
        if "MeshSmoothRatio" not in props:
            obj.addProperty(
                "App::PropertyFloat",
                "MeshSmoothRatio",
                _GROUP_MESH,
                "Maximum ratio between neighboring mesh cell sizes",
            )
            obj.MeshSmoothRatio = 1.4

        if "LeftOut" not in props:
            # ⚠ NAMES, not links (2026-12-31). A link list would make every
            # listed body a dependency of the analysis: touching the body
            # would mark the analysis for recompute, and FreeCAD would refuse
            # to delete a listed body without a dependency prompt. A Name is
            # unique and never changes in a document (the Label may), and a
            # name whose object has been deleted is simply passed over
            # (query.left_out_report). A program with no FreeCAD links
            # at all keeps the very same list of its body names.
            obj.addProperty(
                "App::PropertyStringList",
                "LeftOut",
                _GROUP,
                "Parts left out of the simulation, by internal name (and "
                "FreeCAD's object number after a bar). A part "
                "listed here is ignored by every solver as if no material "
                "referenced it; the drawing and its material are untouched. "
                "Set it with the Leave Out of Simulation command (select the "
                "parts, click it; click again to put them back).",
            )
            obj.LeftOut = []
        if "AutoFineMesh" not in props:
            # ⚠ OFF HERE, ON IN __init__ — the owner's ruling (2026-12-30).
            # This method also runs on every document RESTORED from before
            # the switch existed, and such a model's saved results were
            # computed on the grid it had: turning the rules on under it
            # would move its answers (and lengthen its runs) without the
            # user touching anything. So the property is born off; only
            # __init__, which runs for a NEW analysis and never on restore,
            # turns it on. A saved model whose grid the rules would change
            # is told so by a note on its next run (writer._auto_fine_note).
            obj.addProperty(
                "App::PropertyBool",
                "AutoFineMesh",
                _GROUP_MESH,
                "openEMS: refine the grid automatically where one cell is "
                "not enough - two cells across the wall of a thin curved or "
                "slanted metal part (a tube, a cone), a grid line on every "
                "flat wall inside an irregular metal solid, two across a "
                "small metal part (a post, a tab), and MeshResolution cells "
                "per wavelength INSIDE each dielectric, not only in air. On "
                "for a new analysis. Off on a model saved before v1.18.0, so "
                "it keeps the grid its results were computed on; turning it "
                "on there adds cells (and run time) and can move the "
                "answer - toward the right one. Not applied to a microstrip "
                "(MSL port) model or one holding a lumped load: both keep "
                "the earlier mesher.",
            )
            obj.AutoFineMesh = False

    # -- typed sweep accessors (Hz floats, for writers) ----------------------
    @staticmethod
    def freq_range_hz(obj):
        """Return (f_start, f_stop, n_points) in plain Hz floats."""
        # One reading for the document object and a run's copy of it.
        from emstudio.model.snapshot import freq_range_hz

        return freq_range_hz(obj)

    @staticmethod
    def boundary_list(obj):
        """openEMS boundary list [xmin, xmax, ymin, ymax, zmin, zmax]."""
        from emstudio.model.snapshot import boundary_list

        return boundary_list(obj)

    # -- lifecycle hooks ----------------------------------------------------
    def onDocumentRestored(self, obj):
        # Re-assert properties for documents saved by older EMStudio versions.
        self._ensure_properties(obj)

    def execute(self, obj):
        # The container itself computes nothing; children carry the work.
        return

    # -- serialization (1.x dumps/loads + 0.21 getstate/setstate) ----------
    def dumps(self):
        return None

    def loads(self, state):
        return None

    # 0.21 fallback names
    __getstate__ = dumps
    __setstate__ = loads


class ViewProviderAnalysis:
    """Minimal ViewProvider so the analysis shows an icon and acts as active study."""

    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.ViewObject = vobj
        self.Object = vobj.Object

    def getIcon(self):
        from emstudio.resources import icon_path

        return icon_path("emstudio_analysis.svg")

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def parts_of_selection(selected):
    """The geometry parts a selection means for Leave Out of Simulation.

    * a material or a coil stands for every part it references;
    * a PartDesign FEATURE (a Pad picked in the 3-D view while its Body is
      active) stands for its Body — the Body is what a material references,
      and a feature's name in the list would switch nothing off;
    * any other EMStudio object (a port, a solver, the analysis) is not a
      part and is passed over;
    * anything that is not a part at all (a loose sketch, a datum, a line:
      :func:`_is_part`) is passed over;
    * everything else is taken as picked.

    Order kept, each part once."""
    from emstudio.objects import query

    out, seen = [], set()

    def add(obj):
        name = str(getattr(obj, "Name", "") or "")
        if obj is not None and name and name not in seen and _is_part(obj):
            seen.add(name)
            out.append(obj)

    for obj in selected or ():
        kind = query.em_type(obj)
        if kind in ("EMStudio::Material", "EMStudio::Coil"):
            for link_obj, _subs in getattr(obj, "References", []) or []:
                add(link_obj)
            continue
        if kind:
            continue
        type_id = str(getattr(obj, "TypeId", "") or "")
        if type_id.startswith("PartDesign::") and type_id != "PartDesign::Body":
            body = next((p for p in (getattr(obj, "InList", None) or ())
                         if str(getattr(p, "TypeId", "")) == "PartDesign::Body"),
                        None)
            add(body if body is not None else obj)
            continue
        add(obj)
    return out


def _is_part(obj):
    """Something a solver could fill space with: a shape with faces, a mesh,
    or a container of such. A loose sketch, a datum or a port's own line is
    not, and listing one would only put a false "left out" in every run's
    notes (the one review round, 2026-12-31)."""
    if getattr(obj, "Mesh", None) is not None:
        return True
    try:
        shape = getattr(obj, "Shape", None)
        if shape is not None and not shape.isNull() and len(shape.Faces) > 0:
            return True
    except Exception:                                        # noqa: BLE001
        pass
    try:
        return bool(obj.getSubObjects()) and not obj.isDerivedFrom("Part::Feature")
    except Exception:                                        # noqa: BLE001
        return False


def analyses_using(doc, parts):
    """The analyses of ``doc`` in which a material or a coil references any
    of ``parts`` directly. A selected BODY has no analysis of its own (it is
    not in any analysis' group; its material is), so "the first analysis in
    the document" switched the part off in the wrong study when there were
    two (the one review round)."""
    from emstudio.objects import query

    names = {str(p.Name) for p in parts}
    out = []
    for ana in query.find_analyses(doc):
        for member in query.get_members(ana):
            if query.em_type(member) not in ("EMStudio::Material", "EMStudio::Coil"):
                continue
            if any(getattr(o, "Name", None) in names
                   for o, _subs in getattr(member, "References", []) or []):
                out.append(ana)
                break
    return out


def toggle_left_out(analysis, parts):
    """Leave ``parts`` out of ``analysis``, or put them back; returns the
    sentence that says what happened.

    ONE rule, so the button never surprises: if every part given is already
    left out, they all come back; otherwise they are all left out (a mixed
    selection therefore ends all out, never half and half). Entries whose
    object no longer exists — or is a NEW object that took a deleted one's
    name (query.left_out_entry) — are dropped from the list on the way."""
    from emstudio.objects import query

    def lab(obj):
        return "'{0}'".format(getattr(obj, "Label", None) or obj.Name)

    live = query.live_left_out(analysis)
    listed = {str(obj.Name): entry for entry, obj in live}
    names = [str(p.Name) for p in parts]
    if names and all(n in listed for n in names):
        analysis.LeftOut = [e for n, e in listed.items() if n not in names]
        return ("back in the simulation: {0}.".format(
            ", ".join(lab(p) for p in parts)))
    analysis.LeftOut = list(listed.values()) + [
        query.left_out_entry(p) for p in parts if str(p.Name) not in listed]
    return ("left out of the simulation: {0}. The drawing and the materials "
            "are unchanged (in the 3-D view a left-out part is shown grey "
            "and see-through); select the same part(s) and click Leave Out "
            "of Simulation again to put them back.".format(
                ", ".join(lab(p) for p in parts)))


def makeAnalysis(doc=None, name="EMAnalysis"):
    """Create and return a new EM Analysis in ``doc`` (active document by default)."""
    if doc is None:
        doc = FreeCAD.ActiveDocument
    if doc is None:
        doc = FreeCAD.newDocument()
    obj = doc.addObject("App::DocumentObjectGroupPython", name)
    Analysis(obj)
    if FreeCAD.GuiUp:
        ViewProviderAnalysis(obj.ViewObject)
    obj.Label = "EM Analysis"
    return obj
