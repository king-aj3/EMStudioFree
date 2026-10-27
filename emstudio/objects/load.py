# SPDX-License-Identifier: LGPL-2.1-or-later
"""Lumped load at a point on a wire (NEC-2 ``LD`` card types 0, 1 and 4).

A ``LumpedLoad`` puts a lumped impedance IN SERIES with one wire, at one point:
a loading coil, a trap, a resistor, a series capacitor — or a ferrite
common-mode choke on a coax shield drawn as a wire down a mast, the question
that asked for this object (a FreeCAD-forum user isolating a J-pole from its
mast, 2026-10-18).

WHERE the load sits follows the feed port's rule, so there is nothing new to
learn: reference ONE wire edge and the load lands on that edge's CENTRE
segment. The writer forces that edge to an odd segment count, so on a
STRAIGHT edge the centre segment's centre IS the edge midpoint at any segment
count — re-segmenting (a new sweep, a different ``SegmentsPerWavelength``)
cannot move the load. (A CURVED edge is chords: the load rides the chord
nearest the midpoint, up to half a chord — lambda/20 — off it, and the run
notes say how far.) The rule is per EDGE. To
put a choke part-way down a long wire, draw the wire as a polyline with a
short edge there; a real choke has a length, and that edge can be it. If the
edge also carries the EXCITED port, the load goes on the FEED segment, in
series with the source (a base-loading coil, a series matching capacitor) —
on a grounded monopole that is the base segment, not the centre, and on a
curve standing on the ground the base segment of its foot chord (where it
is fed since 2026-10-26).

On a TRANSMISSION-LINE END (every element of a generated LPDA — the Element
Designer's LPDA family, or the shipped lpda_54_216MHz example — is one) the
load is allowed since 2026-10-21 and sits in series with the WIRE: the line
connects across the segment's gap and sees the wire's impedance plus the
load (measured on nec2c and nec2++). It takes the line end's segment — on
an edge standing on the ground with no excited port (the passive vertical
of a phased pair, since 2026-10-25) that is the BASE segment, so the line
drives the vertical through the load, as through a base-loading coil. Two
consequences, both said in the run notes and, the first, when the load is
created:

* a part ACROSS the line — a termination, such as an LPDA's rear resistor —
  is NOT a load: it is the line's ``Y1``/``Y2`` shunt admittance, in
  siemens, one value at every frequency (exact for a resistor, right at one
  frequency only for a coil or a capacitor);
* on a feed segment that is also a line end (an LPDA's fed element, or —
  since 2026-10-25, when a line end on a fed edge began to follow the feed —
  a grounded monopole fed at its base with a line on that edge) the load
  is NOT in series with the source: the source drives the line and the
  loaded wire in parallel. For a series matching part there, delete the
  load; then either add the part's impedance to the Zin of a run WITHOUT it
  (exact while that is the only excited port — with more, the part changes
  every port's active impedance through the coupling), or design the match
  on that run with the Pro System Matching Designer (its live sweep runs
  the document's analysis, so a load left in place would be counted too).

The three types, with nec2c 1.3.1's behaviour MEASURED rather than assumed
(probe decks against the hand-computed circuit impedance, 2026-10-18):

* ``Series R-L-C`` (LD 0): Z = R + jwL + 1/(jwC). ⚠ A ZERO entry means that
  element is ABSENT — and for the capacitor that means a SHORT (no capacitor),
  the opposite of what "C = 0" suggests on a schematic. NEC-2's convention.
* ``Parallel R-L-C`` (LD 1): 1/Z = 1/R + 1/(jwL) + jwC, a zero entry being an
  absent (open) branch. ⚠ All three zero gives nec2c NO impedance at all, with
  exit code 0 — so the writer refuses it rather than ship a silent empty run.
* ``Fixed R + jX`` (LD 4): the same R + jX at EVERY frequency of a sweep (not
  frequency-scaled). Right for one measured value at one frequency.

Loads on one segment ADD in series (nec2c says so in its loading table), and a
lumped load on a lossy ``Conductor`` wire adds to that segment's conductivity
loss — both are the correct physics, not something to work around.

OPENEMS (since v1.15.0). The same object is a CSXCAD lumped element there,
on one of two references — never on a wire (openEMS has no bare-wire metal):

* a LINE: one straight edge along X, Y or Z drawn ACROSS a gap in a
  conductor, from one conductor's face to the other's — the feed port's own
  idiom; its direction is the element's;
* a BOX: an axis-aligned box or rectangle over the conductor's WHOLE
  cross-section (gap cut or not — openEMS's element replaces the metal
  inside it), with ``Axis`` set to the direction along the conductor.
  Prefer it for a conductor wider than about 2-3 grid cells: a line is a
  point element, and the rest of its gap stays an air capacitor beside it.

A capacitance always sits across an openEMS load: the gap's own (a line's
whole gap, a box's own edges), reported in the run notes. A parallel C
REPLACES it for a box and ADDS to the rest of the gap for a line. A single
element (R, L or C alone) is always written as a PARALLEL element — the form
openEMS never destabilises — and a genuine series combination gets the time
step reduced when its impedance would make openEMS go NaN. Fixed R + jX has no
time-domain form and is refused there (with the equivalent Series R-L-C at
band centre). The rules and the measurements behind them:
emstudio/solvers/openems/lumped.py.

Palace and the multi-port co-site / array decks REFUSE an analysis holding a
load rather than solve it without one: a run that silently leaves the choke
out looks exactly like a run that modelled it.
"""

from __future__ import annotations

import FreeCAD

# The circuit rules live in a FreeCAD-free module since 2026-10-25 (fix
# load-current-power): the per-load read-out evaluates them at every swept
# frequency, and its FAST gate runs under plain python3, where this module's
# ``import FreeCAD`` fails. Re-exported here unchanged, so every caller of
# ``load.circuit_impedance`` / ``load.NEC_LD_TYPE`` / ``load.LOAD_TYPES``
# reads the SAME objects (lumped_load_nec2 pins the identity).
from emstudio.objects.load_circuit import (  # noqa: F401
    LOAD_TYPES, NEC_LD_TYPE, circuit_impedance, element_impedances)

_GROUP = "EMStudio"

#: openEMS only: which way the current flows through a load BOX. A LINE takes
#: its own direction ("Auto"); a box has three, so the user says which.
LOAD_AXES = ["Auto", "X", "Y", "Z"]


class LumpedLoad:
    """Proxy for a lumped load on a wire."""

    Type = "EMStudio::LumpedLoad"

    def __init__(self, obj):
        obj.Proxy = self
        self._ensure_properties(obj)

    def _ensure_properties(self, obj):
        props = obj.PropertiesList
        if "EMStudioType" not in props:
            obj.addProperty("App::PropertyString", "EMStudioType", _GROUP, "EMStudio type tag")
            obj.EMStudioType = self.Type
            obj.setEditorMode("EMStudioType", 1)
        if "References" not in props:
            obj.addProperty(
                "App::PropertyLinkSubList",
                "References",
                _GROUP,
                # The line-end exception (2026-10-21): a tooltip that promised
                # "in series with the source" on every feed edge would be
                # false on an LPDA's fed element, where NEC-2 cannot do it.
                # (Saved with the document: reaches NEW loads only; loads were
                # unreleased when it changed.) The openEMS half (v1.15.0, the
                # lumped element) names that solver's two references; the two
                # halves were written in separate trees and joined here, each
                # kept whole, NEC-2 first.
                "NEC-2: ONE wire edge; the load sits on its centre segment "
                "— or on the feed segment, in series with the source, when "
                "the edge also carries the excited port. On a "
                "transmission-line end it is in series with the WIRE (a "
                "termination across a line is the line's Y1/Y2 instead), "
                "on the line end's segment — the base, on an edge standing "
                "on the ground — and not with the source on a feed segment "
                "the line shares. "
                "openEMS: ONE straight line across a gap in a conductor, or "
                "ONE box over the conductor's whole cross-section (set Axis)",
            )
        if "Axis" not in props:
            obj.addProperty(
                "App::PropertyEnumeration",
                "Axis",
                _GROUP,
                "openEMS only: the direction the current flows through a load "
                "BOX (X, Y or Z, along the conductor). A LINE across a gap "
                "takes its own direction: leave Auto. NEC-2 ignores it",
            )
            obj.Axis = LOAD_AXES
            obj.Axis = "Auto"
        if "LoadType" not in props:
            obj.addProperty(
                "App::PropertyEnumeration",
                "LoadType",
                _GROUP,
                "Series R-L-C (NEC-2 LD 0), Parallel R-L-C (LD 1) or Fixed "
                "R + jX (LD 4, the same value at every frequency)",
            )
            obj.LoadType = LOAD_TYPES
            obj.LoadType = LOAD_TYPES[0]
        # All values default to ZERO on purpose. A load nobody filled in is
        # refused by the writer ("it changes nothing"); a non-zero default
        # would instead slip a coil nobody chose into the deck.
        # ⚠ Every tooltip says to TYPE THE UNIT. ASSIGNED in a script, "50 Ω"
        # (the symbol) or a bare 50 is 50 of FreeCAD's INTERNAL units — 5e-5
        # ohm for a resistance — silently (measured, 0.21.2 and 1.1.4). In
        # the property editor the symbol is REFUSED (the field keeps its old
        # value) and a bare number takes the unit the field shows: under the
        # default unit system (Standard) and MKS, Ohm for any Resistance or
        # Reactance under 1 kohm, filled or empty, nH in an empty Inductance,
        # pF in an empty Capacitance; under every other unit system FreeCAD's
        # internal unit (measured 2026-10-20 in the real Property view and
        # through FreeCAD's unit API; lumped_load_nec2 9b pins the display).
        # So a bare number typed into an ohm-range Resistance under Standard
        # IS ohms, and the Resistance tooltip used to say "a bare number is
        # NOT ohms" — false there, in the editor's default case (second
        # review round, 2026-10-20). It now says only what holds everywhere: the
        # editor refuses the symbol, a bare number takes the unit the field
        # shows, and in a script it is not ohms. The L and C tooltips' "a
        # bare number is NOT henries / farads" stand: a bare number takes the
        # shown nH-mH or pF-uF, the internal unit (uH; 1e+6 F) elsewhere and
        # in scripts — never the SI unit, except a FILLED Inductance under
        # MKS on 0.21.2, which can show H. A changed tooltip reaches only
        # NEW loads (FreeCAD saves a dynamic property's tooltip with the
        # document); lumped loads were unreleased when this changed.
        if "Resistance" not in props:
            obj.addProperty(
                "App::PropertyElectricalResistance",
                "Resistance",
                _GROUP,
                "R — type the unit: '50 Ohm', '1.5 kOhm' (the editor "
                "refuses the Omega symbol; a bare number takes the unit the "
                "field shows, and in a script it is NOT ohms). Series: 0 = "
                "no resistor. Parallel: 0 = no resistor branch (open). "
                "Fixed: the resistive part",
            )
            obj.Resistance = "0 Ohm"
        if "Inductance" not in props:
            obj.addProperty(
                "App::PropertyElectricalInductance",
                "Inductance",
                _GROUP,
                "L — type the unit, e.g. '2.5 uH' (a bare number is NOT "
                "henries). R-L-C types only. 0 = no inductor (series: a "
                "short; parallel: an open branch)",
            )
            obj.Inductance = 0.0
        if "Capacitance" not in props:
            obj.addProperty(
                "App::PropertyElectricalCapacitance",
                "Capacitance",
                _GROUP,
                "C — type the unit, e.g. '10 pF' (a bare number is NOT "
                "farads). R-L-C types only. ⚠ 0 = NO capacitor: in SERIES "
                "that is a SHORT, not an open (NEC-2's convention); in "
                "parallel it is an absent branch",
            )
            obj.Capacitance = 0.0
        if "Reactance" not in props:
            obj.addProperty(
                "App::PropertyElectricalResistance",
                "Reactance",
                _GROUP,
                "X of a Fixed R + jX load — type the unit: '-40 Ohm'; "
                "negative = capacitive. Used at EVERY swept frequency "
                "unchanged",
            )
            obj.Reactance = "0 Ohm"

    def onDocumentRestored(self, obj):
        self._ensure_properties(obj)

    def execute(self, obj):
        return

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


class ViewProviderLumpedLoad:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.ViewObject = vobj
        self.Object = vobj.Object

    def getIcon(self):
        from emstudio.resources import icon_path

        return icon_path("emstudio_load.svg")

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def load_values(obj):
    """(LoadType, R_ohm, L_H, C_F, X_ohm) of a load, in SI units."""
    return (str(obj.LoadType),
            float(obj.Resistance.getValueAs("Ohm")),
            float(obj.Inductance.getValueAs("H")),
            float(obj.Capacitance.getValueAs("F")),
            float(obj.Reactance.getValueAs("Ohm")))


def makeLumpedLoad(doc=None, analysis=None, name="EMLoad", references=None,
                   load_type="Series R-L-C", r_ohm=None, l_h=None, c_f=None,
                   x_ohm=None, axis=None):
    """Create a lumped load on a wire edge (NEC-2), or on a line across a gap
    or a box over a conductor (openEMS; ``axis`` "X"/"Y"/"Z" for a box).

    ``r_ohm`` / ``l_h`` / ``c_f`` / ``x_ohm`` are plain SI numbers, set here
    through unit STRINGS. Scripters: do not assign a bare float to the
    properties yourself — ``obj.Capacitance = 10e-12`` is 10e-12 of FreeCAD's
    internal unit, i.e. 10 uF, not 10 pF.
    """
    if doc is None:
        doc = FreeCAD.ActiveDocument
    obj = doc.addObject("App::FeaturePython", name)
    LumpedLoad(obj)
    obj.LoadType = load_type
    for prop, val, unit in (("Resistance", r_ohm, "Ohm"),
                            ("Inductance", l_h, "H"),
                            ("Capacitance", c_f, "F"),
                            ("Reactance", x_ohm, "Ohm")):
        if val is not None:
            setattr(obj, prop, "{0!r} {1}".format(float(val), unit))
    if axis is not None:
        obj.Axis = str(axis)
    if references:
        obj.References = references
    if FreeCAD.GuiUp:
        ViewProviderLumpedLoad(obj.ViewObject)
    if analysis is not None:
        analysis.addObject(obj)
    return obj
