# SPDX-License-Identifier: LGPL-2.1-or-later
"""A run's analysis, copied out of the document when the run starts.

``take(analysis, solver)`` returns plain-Python copies of the analysis, every
member of its group and the solver, and a backend's ``run`` hands THOSE to its
deck writer. Two reasons:

* A run reads data fixed at its start. A property edited, an object deleted or
  a document closed while the deck is being written cannot reach the deck.
* The writers stop depending on the document object model — on how a property
  is stored, how a link resolves, which FreeCAD build answers.

The copy keeps the interface the writers already read, so a deck written from
it is byte for byte the deck written from the document:

* every property under its own name — ``getattr(port, "Impedance", default)``
  answers as before; enumerations are their strings, lists are copied;
* a quantity (``Frequency``, ``Length``, ``ElectricalResistance`` …) is a
  :class:`Quantity` holding the value ``getValueAs`` gave for each unit the
  code asks for, taken from FreeCAD's own ``getValueAs`` — the numbers are
  FreeCAD's, not a conversion redone here;
* ``Name``, ``Label`` and ``EMStudioType``; ``Group`` on the analysis, in the
  group's order;
* ``References`` and every other link as :class:`Reference` objects (one per
  linked document object, so two links to one object are still ``is`` the
  same), with ``query.resolved_references`` answered from the resolution
  done once, here, by ``query`` itself.

⚠ What is NOT copied is not there: a writer reading a property kind this
module skips (a placement, an expression, a proxy) gets an AttributeError, not
a silently different deck — and the deck snapshot (``tools/deck_snapshot.py``)
runs every shipped example and template through it.
"""
from __future__ import annotations

#: Every unit the writers pass to ``getValueAs`` (grep the package for
#: ``getValueAs(``). A unit missing here fails loudly in :meth:`Quantity.
#: getValueAs` — add it, never convert by hand.
UNITS = ("Hz", "mm", "m", "Ohm", "K", "A", "H", "F")


class Quantity(object):
    """A FreeCAD quantity's readings, unit by unit, as FreeCAD gave them."""

    __slots__ = ("_by_unit", "_text")

    def __init__(self, by_unit, text=""):
        self._by_unit = dict(by_unit)
        self._text = text

    def getValueAs(self, unit):                       # noqa: N802 (FreeCAD's name)
        try:
            return self._by_unit[unit]
        except KeyError:
            raise ValueError(
                "quantity {0!r} was not read in {1!r} when the run started "
                "(add the unit to emstudio.model.snapshot.UNITS)".format(
                    self._text, unit)) from None

    def __str__(self):
        return self._text

    def __repr__(self):
        return "Quantity({0!r})".format(self._text)


class Reference(object):
    """A linked document object: its name, label, type and shape."""

    __slots__ = ("Name", "Label", "TypeId", "Shape")

    def __init__(self, name, label, type_id, shape):
        self.Name, self.Label, self.TypeId, self.Shape = name, label, type_id, shape

    def __repr__(self):
        return "Reference({0!r})".format(self.Name)


class Item(object):
    """One document object's properties as attributes (see the module)."""

    def __init__(self, name, label, type_id):
        self.Name, self.Label, self.TypeId = name, label, type_id
        # query.resolved_references' answers, by its ``subobjects`` flag.
        self._resolved = None
        # query.link_element's answers, by property then sub-element; one
        # that did not resolve holds its exception, raised when asked for.
        self._links = {}
        # query.reference_leaves' answer (leaves, issues), or the exception
        # it raised — raised again only if a writer asks.
        self._leaves = None

    def __repr__(self):
        return "Item({0!r}, {1!r})".format(self.Name, getattr(self, "EMStudioType", ""))


def _is_basic(value):
    if value is None or isinstance(value, (bool, int, float, str)):
        return True
    if isinstance(value, (list, tuple)):
        return all(_is_basic(v) for v in value)
    return False


class _Taker(object):
    """One snapshot: one Item per document object, one Reference per linked
    object — shared, so identity inside the copy matches identity outside."""

    def __init__(self):
        self._items = {}
        self._refs = {}

    def ref(self, obj):
        if obj is None:
            return None
        hit = self._refs.get(id(obj))
        if hit is not None and hit[0] is obj:
            return hit[1]
        try:
            # A broken feature's Shape can raise more than AttributeError
            # (query._own_shape tolerates anything): no shape, then — what
            # the document's own resolution reads it as.
            shape = getattr(obj, "Shape", None)
        except Exception:                                      # noqa: BLE001
            shape = None
        r = Reference(getattr(obj, "Name", ""), getattr(obj, "Label", ""),
                      getattr(obj, "TypeId", ""), shape)
        self._refs[id(obj)] = (obj, r)          # obj HELD: its id cannot be reused
        return r

    def item(self, obj):
        # ⚠ Not a document object (no PropertiesList): already plain data —
        # a gate's stand-in, a caller's own object. It passes through as it
        # is; copying it by PropertiesList would copy NOTHING and every read
        # would fall back to its default (measured 2026-11-02: pattern_sweep's
        # stand-in solver came back with 1 point and no pattern band).
        if not hasattr(obj, "PropertiesList"):
            return obj
        hit = self._items.get(id(obj))
        if hit is not None and hit[0] is obj:
            return hit[1]
        from emstudio.objects import query

        it = Item(getattr(obj, "Name", ""), getattr(obj, "Label", ""),
                  getattr(obj, "TypeId", ""))
        self._items[id(obj)] = (obj, it)
        for prop in list(getattr(obj, "PropertiesList", []) or []):
            if prop in ("Name", "Label", "TypeId", "Proxy", "ExpressionEngine",
                        "Group"):
                continue
            try:
                value = getattr(obj, prop)
            except Exception:                                  # noqa: BLE001
                continue
            kind = ""
            try:
                kind = obj.getTypeIdOfProperty(prop)
            except Exception:                                  # noqa: BLE001
                pass
            copied = self._copy(kind, value)
            if copied is not _SKIP:
                setattr(it, prop, copied)
            if kind.startswith("App::PropertyLinkSub") and "List" not in kind and value:
                link_obj, subs = value
                by_sub = {}
                for sub in (subs if isinstance(subs, (list, tuple)) else (subs,)) or ():
                    try:
                        by_sub[sub] = link_obj.Shape.getElement(sub)
                    except Exception as exc:                   # noqa: BLE001
                        by_sub[sub] = exc
                it._links[prop] = by_sub
        if hasattr(obj, "References"):
            it._resolved = {
                flag: [(self.ref(o), shape, sub)
                       for o, shape, sub in query.resolved_references(obj, subobjects=flag)]
                for flag in (False, True)}
            # ⚠ The leaves MUST be resolved here, on the live document: on a
            # copy, reference_leaves' FreeCAD calls (getSubObject, Mesh,
            # Placement, isDerivedFrom …) are all guarded, so it would NOT
            # fail — groups would stop splitting into their parts and parts
            # picked through a group, and imported meshes, would be dropped,
            # silently. Each leaf's document objects become References.
            try:
                leaves, issues = query.reference_leaves(obj)
                it._leaves = ([self._leaf(r) for r in leaves], list(issues))
            except Exception as exc:                           # noqa: BLE001
                it._leaves = exc
        if hasattr(obj, "Group"):
            it.Group = [self.item(m) for m in (getattr(obj, "Group", []) or [])]
        if query.is_em_type(obj, "EMStudio::Analysis"):
            # What this run leaves out, read ONCE on the live document with
            # the references above: a copy has no Tip to walk for FreeCAD's
            # suppression, and the note a writer prints must name exactly
            # what the resolution passed over (query.left_out_report).
            try:
                it._left_out = [tuple(x) for x in query.left_out_report(obj)]
            except Exception:                                  # noqa: BLE001
                it._left_out = []
            try:
                it._left_out_unhonoured = [
                    tuple(x) for x in query.left_out_unhonoured(obj)]
            except Exception:                                  # noqa: BLE001
                it._left_out_unhonoured = []
        return it

    def _leaf(self, rec):
        out = dict(rec)
        for key in ("root", "leaf", "expanded_from"):
            if out.get(key) is not None:
                out[key] = self.ref(out[key])
        if out.get("objs") is not None:
            out["objs"] = [self.ref(o) for o in out["objs"]]
        return out

    def _copy(self, kind, value):
        if kind in ("App::PropertyLinkSubList", "App::PropertyLinkSubListGlobal",
                    "App::PropertyLinkSubListChild", "App::PropertyLinkSubListHidden"):
            return [(self.ref(o), tuple(subs) if isinstance(subs, (list, tuple)) else (subs,))
                    for o, subs in (value or [])]
        if kind.startswith("App::PropertyLinkSub"):
            if not value:
                return None
            o, subs = value
            return (self.ref(o), tuple(subs) if isinstance(subs, (list, tuple)) else (subs,))
        if kind.startswith("App::PropertyLinkList"):
            return [self.ref(o) for o in (value or [])]
        if kind.startswith("App::PropertyLink"):
            return self.ref(value)
        if hasattr(value, "getValueAs"):
            by_unit = {}
            for unit in UNITS:
                try:
                    by_unit[unit] = float(value.getValueAs(unit))
                except Exception:                              # noqa: BLE001
                    pass                    # not this quantity's dimension
            return Quantity(by_unit, str(getattr(value, "UserString", value)))
        if _is_basic(value):
            return list(value) if isinstance(value, list) else value
        return _SKIP


_SKIP = object()


def take(analysis, solver=None):
    """``(analysis, solver)`` copied as :class:`Item` objects; the solver's
    copy is the very Item in the analysis' ``Group`` when it is a member.
    Already-taken copies come back unchanged, so a backend can take one at
    the top of ``run`` whoever called it."""
    if isinstance(analysis, Item):
        return analysis, solver
    t = _Taker()
    return t.item(analysis), (t.item(solver) if solver is not None else None)


def boundary_list(analysis):
    """The six boundary conditions ``[xmin, xmax, ymin, ymax, zmin, zmax]`` —
    ``Analysis.boundary_list``'s reading, of the object or its copy alike."""
    return [
        analysis.BoundaryXmin, analysis.BoundaryXmax,
        analysis.BoundaryYmin, analysis.BoundaryYmax,
        analysis.BoundaryZmin, analysis.BoundaryZmax,
    ]


def freq_range_hz(analysis):
    """``(f_start, f_stop, n_points)`` in Hz — ``Analysis.freq_range_hz``'s
    reading, of the document object or its copy alike."""
    f1 = float(analysis.FrequencyStart.getValueAs("Hz"))
    f2 = float(analysis.FrequencyStop.getValueAs("Hz"))
    return f1, f2, int(analysis.FrequencyPoints)
