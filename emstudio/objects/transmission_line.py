# SPDX-License-Identifier: LGPL-2.1-or-later
"""Ideal transmission-line network element (NEC2 ``TL`` card).

A ``TransmissionLine`` connects two wire segments with a lossless ideal line of
given characteristic impedance — NEC2 solves the network without the line
radiating. The canonical user is the LPDA's crossed (transposed) boom feeder
(slice E5): consecutive dipole centers are chained with ``Crossed = True``
lines, which the NEC2 writer emits as negative-Z0 ``TL`` cards (the standard
NEC crossed-line convention, reported as ``CROSSED`` in nec2c's NETWORK DATA
table). The §7 System Designer will reuse this object for general feed
networks.

Semantics (mirrors the NEC2 TL card, verified live on nec2c 1.3.1):

* ``References`` — exactly two wire edges; the line runs between the CENTER
  segments of the two wires (their segment counts are forced odd) — except
  that an end on an edge carrying an EXCITED port connects on that port's
  FEED segment, the one its EX card names (the base segment of a grounded
  monopole fed at its base; the foot of a curve standing on the ground,
  fed there since 2026-10-26; the centre of an edge fed at its centre, so
  nothing moves there), and an end on an edge STANDING ON THE GROUND with
  no excited port — the passive vertical of a phased pair, port or no
  port — connects on its BASE segment, judged by NEC-2's own grounding
  test (1/1000 of a segment). So the Excited box moves no line end on an
  edge standing on the ground — except at a base the ground snap HELD (a
  wire leaves it level; its run note says so), where EMStudio's 1 mm feed
  rule and NEC-2's grounding test disagree, on a straight edge and a curve
  alike (the writer's ``_ground_end``). Until 2026-10-25 every end took
  the centre: a phasing line between verticals joined them halfway up.
  The rule is per EDGE: a vertical drawn as two edges, the line on the
  upper one, takes that edge's centre — end the line on the edge that
  stands on the ground. An end on an open curve standing on the ground at
  BOTH ends (an arch) is refused; a closed loop never counts as standing
  on the ground, whatever its seam (as in v1.14.0). A load on a line-end
  edge shares the line end's segment. (The NEC-2 writer's
  ``_line_end_place``.)
* ``Z0`` — characteristic impedance (always positive here; ``Crossed`` adds
  the 180° phase reversal via the card's sign convention).
* ``LineLength`` — electrical length in meters; 0 = use the straight-line
  distance between the two connection segments (NEC2's default).
* ``Y1Real``/``Y1Imag``/``Y2Real``/``Y2Imag`` — optional fixed shunt
  admittances (S) across end 1 / end 2 of the line. ONE value, written to
  the TL card unchanged at every swept frequency: exact for a resistor
  across the line (an LPDA's rear termination: Y = 1/R), right at only the
  one frequency it was worked out for when the part is a coil or a
  capacitor, whose susceptance changes with frequency (design review,
  2026-10-20). A LUMPED LOAD on a line-end edge is not this: NEC-2 puts it
  in series with the WIRE, not across the line (measured 2026-10-21; see
  the NEC-2 writer's lumped-loads section).
"""

from __future__ import annotations

import FreeCAD

_GROUP = "EMStudio"


class TransmissionLine:
    """Proxy for an ideal (non-radiating) transmission-line connection."""

    Type = "EMStudio::TransmissionLine"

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
                # The tooltip is saved with the document: lines created
                # before v1.15.0 keep the old "connects their center
                # segments", which is still true wherever an edge is fed at
                # its centre, or not fed and clear of the ground.
                "Exactly two wire edges; the line connects their center "
                "segments — or, on an edge carrying an excited port, that "
                "port's feed segment, and on an edge standing on the "
                "ground, its base segment",
            )
        if "Z0" not in props:
            obj.addProperty(
                "App::PropertyElectricalResistance",
                "Z0",
                _GROUP,
                "Characteristic impedance of the line (positive; use Crossed "
                "for the 180-degree transposition)",
            )
            obj.Z0 = "50 Ohm"
        if "Crossed" not in props:
            obj.addProperty(
                "App::PropertyBool",
                "Crossed",
                _GROUP,
                "Crossed (transposed) line — 180-degree phase reversal between "
                "ends (the LPDA feeder convention; NEC2 negative-Z0 card)",
            )
            obj.Crossed = False
        if "LineLength" not in props:
            obj.addProperty(
                "App::PropertyLength",
                "LineLength",
                _GROUP,
                "Electrical line length; 0 = straight-line distance between "
                "the connection segments (NEC2 default)",
            )
            obj.LineLength = "0 mm"
        for name, doc in (
            # The frequency caveat is in the tooltip because this is where a
            # termination ACROSS a line is typed (a lumped load on the line's
            # end edge is in series with the wire instead) — and a coil or a
            # capacitor typed here as one susceptance is right at one
            # frequency only (design review, 2026-10-20). Tooltips are saved
            # with the document: this reaches lines created from now on.
            # (A resistor lands in the REAL part, 1/R, and is exact; a coil
            # or a capacitor lands in the IMAGINARY part, -1/(wL) or wC, and
            # is right at the one frequency w it was worked out for.)
            ("Y1Real", "Shunt admittance across end 1, real part (S) — one "
                       "value at every frequency; a resistor across the "
                       "line is 1/R, exact"),
            ("Y1Imag", "Shunt admittance across end 1, imaginary part (S) "
                       "— one value at every frequency, so a coil "
                       "(-1/(wL)) or a capacitor (wC) is right at one "
                       "frequency only"),
            ("Y2Real", "Shunt admittance across end 2, real part (S) — one "
                       "value at every frequency; a resistor across the "
                       "line is 1/R, exact"),
            ("Y2Imag", "Shunt admittance across end 2, imaginary part (S) "
                       "— one value at every frequency, so a coil "
                       "(-1/(wL)) or a capacitor (wC) is right at one "
                       "frequency only"),
        ):
            if name not in props:
                obj.addProperty("App::PropertyFloat", name, _GROUP, doc)
                setattr(obj, name, 0.0)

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


class ViewProviderTransmissionLine:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.ViewObject = vobj
        self.Object = vobj.Object

    def getIcon(self):
        from emstudio.resources import icon_path

        return icon_path("emstudio_port.svg")

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


def makeTransmissionLine(doc=None, analysis=None, name="EMTransmissionLine",
                         references=None, z0_ohm=50.0, crossed=False):
    """Create a transmission-line connection between two wire edges."""
    if doc is None:
        doc = FreeCAD.ActiveDocument
    obj = doc.addObject("App::FeaturePython", name)
    TransmissionLine(obj)
    obj.Z0 = "{0} Ohm".format(float(z0_ohm))
    obj.Crossed = bool(crossed)
    if references:
        obj.References = references
    if FreeCAD.GuiUp:
        ViewProviderTransmissionLine(obj.ViewObject)
    if analysis is not None:
        analysis.addObject(obj)
    return obj
