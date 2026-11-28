# SPDX-License-Identifier: LGPL-2.1-or-later
"""Build a runnable NEC2 antenna analysis from whatever the user selected.

Why this exists
---------------
Modelling an antenna by hand means creating four objects in the right order
with a selection rule that is not discoverable: the MATERIAL wants the whole
object, the PORT wants one named ``EdgeN`` picked in the 3-D view (not the
tree, not a face), and getting it wrong produces "port must reference a wire
edge", which says what is wrong but not what to do. A real user drew a solid,
then a curve, and hit a different refusal each time.

So: hand this a solid, a curve or an edge and it produces the analysis.

  * a SOLID conductor is reduced to a thin-wire model by
    :mod:`emstudio.geometry.wire_extract` — centreline plus the equivalent
    round radius of its cross-section;
  * a CURVE (or polyline) is used as-is, and the radius must be supplied
    because a curve carries no cross-section to measure;
  * the frequency sweep defaults around the half-wave resonance implied by
    the conductor's own length, which is the frequency the user almost
    certainly wants to look at first.

Everything derived is REPORTED (see :func:`describe`), because a wire model
standing in for a solid is exactly the kind of substitution a user must be
able to audit. Nothing here touches the GUI, so it is testable headlessly.

Where EMStudio puts the port it places (the owner's rulings of 2026-10-26)
-------------------------------------------------------------------------
On the MIDDLE edge — a centre feed — except over a ground plane, where a
wire with exactly ONE end standing on the ground is fed on that END edge,
at its foot. "Feed it at its foot" (a whip drawn as a solid, which the
NEC-2 writer already did for a CURVE standing on the ground); "Yes, feed at
the base" (a straight multi-link solid — a rod, an inverted L); "Accept
it" (Antenna from Selection's analysis is in free space, so Run Solver
re-places the port EMStudio put there for the ground of each run, both
ways, never a port the user moved); "Same treatment" (the same for a
multi-edge wire the user drew themselves and picked for Antenna from
Selection — only EMStudio's port moves, the user's wire is never edited).
Until then a helical whip drawn as a solid was fed on its middle link, in
mid-air, while the same whip drawn as a curve was fed at its foot: measured
by the engine review of 2026-10-26 (nec2c, radius 30 mm, pitch 80 mm, 6
turns, 2 mm wire, perfect ground, 100 MHz): 43.0 + j190 ohm fed 240 mm up,
32.7 + j129 ohm fed at its foot, 34.7 + j138 ohm drawn as a curve — the
9.7 ohm between those two is discretization, not the feed: the wire
model's 77 links against the curve's 104 chords (the analytic helix as 77
straight chords fed at its foot reads 32.8 + j129, as 104 chords 34.5 +
j137). See
:func:`_default_feed` for the test and why it is the writer's own.

Since review 4 (2026-10-26) the re-placement runs on every path that solves
the user's NEC-2 analysis — Run Solver, the System Matching Designer's
antenna sweep, the Antenna Isolation Matrix — through
:func:`say_default_feeds`; a port with a load or a transmission line the
user attached on its edge is left where it is, with the reason in the
Report view (the implementer's default: :func:`place_default_feeds`).

Every shape question goes through :mod:`emstudio.geometry.kernel` (phase 5e,
2026-11-12), as the solvers' have since 2026-11-01: inside FreeCAD the
kernel makes the same Part reads in the same order, and a program with no
FreeCAD asks its own kernel — and runs this module as it is: one copy of the
feed rules, not two.
"""

from __future__ import annotations

import math

from emstudio.geometry import kernel

C0 = 299792458.0


class AntennaBuildError(ValueError):
    """The selection cannot be turned into a wire antenna."""


def classify(shape):
    """What did the user hand us? Returns 'solid', 'wire' or raises."""
    if shape is None:
        raise AntennaBuildError("nothing selected")
    if kernel.solids(shape):
        return "solid"
    if kernel.edges(shape):
        return "wire"
    raise AntennaBuildError(
        "the selection has neither solids nor edges — select the conductor "
        "(a solid) or its path (a curve/polyline)")


def half_wave_hz(length_mm):
    """Free-space half-wave resonance of a conductor of this length."""
    if length_mm <= 0.0:
        raise AntennaBuildError("conductor length is zero")
    return C0 / (2.0 * length_mm * 1e-3)


def plan(shape, radius_mm=None, freq_hz=None, span=1.5, progress_cb=None):
    """Work out the wire model + sweep WITHOUT touching the document.

    Separated from :func:`build` so the decision can be shown to the user (and
    gated) before anything is created.
    """
    kind = classify(shape)
    notes = []
    if kind == "solid":
        from emstudio.geometry import wire_extract

        info = wire_extract.extract(shape, freq_hz=freq_hz,
                                    progress_cb=progress_cb)
        points = info["points"]
        length_mm = info["length_mm"]
        derived_radius = info["radius_mm"]
        notes.extend(info["notes"])
        method = "solid -> centreline ({0} chords)".format(info["chords"])
    else:
        edges = kernel.edges(shape)
        length_mm = float(sum(kernel.length(e) for e in edges))
        points = None                       # geometry already usable as-is
        derived_radius = None
        method = "curve used as drawn ({0} edge(s))".format(len(edges))

    radius = float(radius_mm) if radius_mm else derived_radius
    if not radius or radius <= 0.0:
        raise AntennaBuildError(
            "no conductor radius: a curve carries no cross-section, so give "
            "the wire radius explicitly (for a polygonal bar use the "
            "equal-area radius, sqrt(area/pi))")
    if derived_radius and radius_mm and abs(radius / derived_radius - 1.0) > 0.01:
        notes.append(
            "using the radius you gave ({0:.4g} mm) rather than the {1:.4g} mm "
            "measured from the solid".format(radius, derived_radius))

    f_res = half_wave_hz(length_mm)
    if freq_hz:
        f_res = float(freq_hz)
    f1 = f_res / span
    f2 = f_res * span
    return {
        "kind": kind,
        "method": method,
        "points": points,
        "length_mm": length_mm,
        "radius_mm": radius,
        "f_res_hz": f_res,
        "f1_hz": f1,
        "f2_hz": f2,
        "notes": notes,
        # Which solver this plan will actually create. `build` reads it, so a
        # caller can flip it after the user chooses.
        "solver": "nec2",
        # THE GUARD HAS TO RUN AT THE FREQUENCY THE ANTENNA IS ACTUALLY SWEPT
        # AT. It used to be evaluated inside wire_extract.extract() against the
        # caller's OPTIONAL freq_hz — which the GUI command never passes — so
        # it saw None and returned None every time, while the real sweep
        # frequency (f_res, derived from the length) was not computed until
        # afterwards. The check was therefore dead on the ordinary path: a
        # conductor of any thickness sailed through at its own half-wave
        # resonance. Found 2026-08-05. Evaluated HERE, after f_res is known.
        "solver_advice": solver_advice(radius, f_res, kind),
    }


def solver_advice(radius_mm, f_res_hz, kind="solid"):
    """Is the wire solver honest about THIS conductor at THIS frequency?

    Returns None when NEC2 is fine, else a dict the UI can turn into a choice.
    NEC2 is a THIN-WIRE method of moments code: it represents a conductor as a
    filament carrying current, which stops being true once the conductor is an
    appreciable fraction of a wavelength across. openEMS is full-wave and
    models the actual body, so it stays right where NEC2 stops being.
    """
    from emstudio.geometry import wire_extract

    detail = wire_extract.thin_wire_warning(radius_mm, f_res_hz)
    if detail is None:
        return None
    lam_mm = C0 / float(f_res_hz) * 1000.0
    across = 2.0 * float(radius_mm) / lam_mm
    return {
        "current": "nec2",
        "recommended": "openems",
        "diam_over_lambda": across,
        "limit": wire_extract.THIN_WIRE_DIAM_OVER_LAMBDA,
        "detail": detail,
        # Plain enough to act on without knowing what a moment method is.
        "plain": (
            "This conductor is too THICK for the wire solver at "
            "{0:.4g} MHz.\n\n"
            "It is {1:.3g} wavelengths across, and the wire solver (NEC2) is "
            "only accurate below {2:.3g}. NEC2 treats a conductor as an "
            "infinitely thin filament, which this one is not, so its answer "
            "would look reasonable and be wrong.\n\n"
            "openEMS is a full-wave solver: it models the solid you actually "
            "drew, so it stays accurate here. It is slower."
            .format(float(f_res_hz) / 1e6, across,
                    wire_extract.THIN_WIRE_DIAM_OVER_LAMBDA)),
        # openEMS wants the BODY, not the extracted centreline — modelling a
        # filament in a full-wave solver would throw away the very thickness
        # that made NEC2 invalid.
        "uses_solid": kind == "solid",
    }


def describe(p, teach=True):
    """What was derived, and — for a first-time user — WHY.

    The audience is a hobbyist before it is an RF engineer, so this explains
    the modelling decision rather than only recording it. Every number below
    is one the user could otherwise only get by knowing to ask for it, and
    the reasoning is what turns a black box into something learnable. Set
    ``teach=False`` for the terse provenance block alone.
    """
    lam_mm = C0 / p["f_res_hz"] * 1000.0
    thin = lam_mm / max(2.0 * p["radius_mm"], 1e-9)
    lines = [
        "Antenna model from the selection",
        "  source            {0}".format(p["method"]),
        "  conductor length  {0:.1f} mm".format(p["length_mm"]),
        "  wire radius       {0:.4g} mm".format(p["radius_mm"]),
        "  half-wave near    {0:.4g} MHz".format(p["f_res_hz"] / 1e6),
        "  sweep             {0:.4g} - {1:.4g} MHz".format(
            p["f1_hz"] / 1e6, p["f2_hz"] / 1e6),
    ]
    for n in p["notes"]:
        lines.append("  NOTE: " + n)

    # The solver line always states which one will be created, so a user who
    # accepted a switch sees it reflected rather than having to remember.
    lines.append("  solver            {0}".format(
        "openEMS (full-wave)" if p.get("solver") == "openems"
        else "NEC2 (thin wire)"))

    adv = p.get("solver_advice")
    if adv and p.get("solver") != adv["recommended"]:
        lines.append("")
        lines.append("  *** WRONG SOLVER FOR THIS CONDUCTOR ***")
        for ln in adv["plain"].splitlines():
            lines.append("  " + ln if ln else "")

    if not teach:
        return "\n".join(lines)

    lines.append("")
    lines.append("Why it was modelled this way")
    if p["kind"] == "solid":
        lines.append(
            "  You drew a SOLID. NEC2 is a thin-wire solver: it represents a")
        lines.append(
            "  conductor by its centre line plus a radius, because RF current")
        lines.append(
            "  flows on the surface and the radiated field cannot tell a")
        lines.append(
            "  polygonal bar from a round wire of the same cross-section.")
        lines.append(
            "  So the centre line was traced through your solid and its")
        lines.append(
            "  cross-section converted to the equal-area radius above.")
    else:
        lines.append(
            "  You drew a CURVE, which is already a centre line. NEC2 needs")
        lines.append(
            "  straight pieces, so curves are cut into short chords fine")
        lines.append(
            "  enough that the model never leaves the real conductor.")
    lines.append(
        "  This is the ACCURATE method, not a shortcut, while the conductor")
    lines.append(
        "  is thin against the wavelength. Yours is 1/{0:.0f} of a".format(thin))
    lines.append(
        "  wavelength across at {0:.4g} MHz — comfortably thin.".format(
            p["f_res_hz"] / 1e6)
        if thin >= 100.0 else
        "  wavelength across at {0:.4g} MHz — getting THICK; treat the "
        "results with care.".format(p["f_res_hz"] / 1e6))
    lines.append("")
    lines.append(
        "  The sweep is centred on {0:.4g} MHz because a wire is naturally"
        .format(p["f_res_hz"] / 1e6))
    lines.append(
        "  resonant when it is a half wavelength long, and yours is")
    lines.append(
        "  {0:.3f} m of conductor. Expect the reactance to cross zero near"
        .format(p["length_mm"] / 1000.0))
    lines.append(
        "  there; that is the frequency the antenna 'wants' to work at.")
    lines.append("")
    lines.append("What to look at after Run Solver")
    lines.append(
        "  S11 / VSWR  - how much power goes in rather than reflecting back.")
    lines.append(
        "  Impedance   - resonance is where the reactance X crosses zero;")
    lines.append(
        "                the resistance R there is what you must match to 50.")
    lines.append(
        "  Pattern     - the shape of where the energy actually goes.")
    return "\n".join(lines)


#: The property EMStudio leaves on a PORT whose feed it chose (:func:`build`
#: — Antenna from Selection's own port — and :func:`repair_for_wire_solver`,
#: which re-points the analysis' ports): where it put it, as FreeCAD writes
#: a sub-element, "<object Name>.<EdgeN>". WHY it exists: where the port
#: belongs depends on the ground plane, which belongs to the NEC-2 solver and
#: can change after the port is placed — Antenna from Selection always makes
#: a FREE-SPACE analysis, so it feeds the middle edge, and a user who then
#: gives its solver a ground plane would be left fed in mid-air (the writer
#: feeds a straight edge where it is, and the solid repair never runs again:
#: the model builds). :func:`place_default_feeds` re-chooses the edge for
#: each run's ground while the port is still exactly where the mark says (the
#: owner's rulings "Accept it", "Same treatment"); a port the user has moved
#: anywhere else — another edge, another object — is theirs and never
#: touched (the first run that sees it moved clears the mark, so it stays
#: theirs even if put back). WHY on the port, not the wire: the port is the thing EMStudio
#: placed (and, from Antenna from Selection, the object it created); the
#: wire may be one the user drew, and "Same treatment" moves only the port —
#: the user's wire is never edited, not even by a property. The object's
#: Name rides in the mark so a port re-pointed at another object's EdgeN of
#: the same number is not mistaken for EMStudio's choice.
FEED_MARK = "EMStudioFeedEdge"

#: How this module points a port at an edge (and puts it back). None — inside
#: FreeCAD, and in every gate — is plain assignment, as it always was. A
#: program that holds its analysis as a run's COPY rather than a FreeCAD
#: document sets a function ``(obj, refs)`` here that also stores what the
#: references now reach: the copy's writers read that, never live resolution,
#: so without it :func:`_foot_at`'s trial build and a moved port would be
#: written where the port WAS.
set_refs = None


def _set_refs(obj, refs):
    """``obj.References = refs``, or :data:`set_refs`' way when one is set."""
    if set_refs is None:
        obj.References = refs
    else:
        set_refs(obj, refs)


def _middle_edge(n_edges):
    """The middle link of an ``n_edges`` polyline: v1.14.0's centre feed,
    the default everywhere the foot rule below does not apply."""
    return "Edge{0}".format(n_edges // 2 + 1)


def _nec2_solvers(analysis, solver=None):
    """The NEC-2 solver(s) whose ground decides the feed: the one given (the
    solver Run Solver is about to run), else every NEC-2 solver in the
    analysis."""
    if solver is not None:
        return [solver]
    from emstudio.objects import query

    return [s for s in query.get_solvers(analysis)
            if query.em_type(s) == "EMStudio::SolverNEC2"]


def _end_links(shape):
    """``[(edge name, outer end point in metres or None)]`` for the two END
    edges of a wire — Edge1 and EdgeN, each with the vertex that is the
    WIRE's end (not the one it shares with its neighbour). One entry, with
    None (either end), for a wire of a single edge. An edge is found
    standing on the ground only at that outer point: a wire that dips to
    the plane at an inner bend (a V) does not stand on it there, exactly as
    the writer's curve rule ignores a point where a curve was cut into
    chords.

    EMPTY — no foot, so the middle edge, as v1.14.0 — for anything that is
    not one OPEN chain of edges in order: a closed wire or a closed single
    edge (a loop: the owner's "As v1.14.0", which keeps every closed loop
    fed and line-ended as before), and a selection whose edges do not run
    end to end (a branch, a T, pieces apart), where "its two ends" mean
    nothing. A wire model derived from a solid is always an open chain."""
    edges = kernel.edges(shape)
    n = len(edges)
    if n == 1:
        return [] if kernel.is_closed(edges[0]) else [("Edge1", None)]
    tol = 1e-6                                  # mm, FreeCAD's own scale
    for a, b in zip(edges, edges[1:]):
        if min((u - v).Length for u in kernel.vertex_points(a)
               for v in kernel.vertex_points(b)) > tol:
            return []                           # not end to end, in order
    out = []
    for k, nb in ((0, 1), (n - 1, n - 2)):
        near = kernel.vertex_points(edges[nb])
        outer = max(kernel.vertex_points(edges[k]),
                    key=lambda q: min((q - r).Length for r in near))
        out.append(("Edge{0}".format(k + 1),
                    (outer.x * 1e-3, outer.y * 1e-3, outer.z * 1e-3)))
    first, last = out[0][1], out[1][1]
    if _dist(first, last) * 1e3 <= tol:
        return []                               # closed: a loop
    return out


def _foot_at(analysis, solvers, ports, wire_obj, edge, outer):
    """How the NEC-2 writer — with ``ports`` on ``edge`` of ``wire_obj`` —
    stands that END link on the ground at the wire model's ``outer`` end
    (None: a model of one link, either end), for every one of ``solvers``:

    * ``"feed"`` — the link RISES from that end and the writer FEEDS it at
      its base there: EMStudio's 1 mm FEED rule (``_feed_base_end`` — what
      ``_feed_segment`` and so the EX card read) puts the base at that end;
    * ``"nec"`` — the link rises from it and NEC-2's own grounding test
      (``_ground_end``: within 1/1000 of the link's own segment) grounds it
      there, but the feed rule does not: a base the ground snap HELD over
      1 mm up (a wire leaves it level), which the writer feeds at its
      CENTRE, as it does a straight vertical held there;
    * None — the link does not stand on the ground at that end (or any
      refusal on the way: a connection NEC-2 cannot solve elsewhere in the
      model, two excited ports on one edge, ... — the port then keeps the
      middle link, as before, and the run refuses in the writer's words).

    This is, end for end, the writer's own test of a CURVE's foot after the
    curve fix of 2026-10-26 (``_curve_feet``: a drawn end the chord RISES
    from — far end above it and above 1/1000 of its length, so a link lying
    along the plane is no foot — that EITHER rule puts on the ground; fed
    there when the feed rule does: AJ's "Match the straight wire"), and so,
    for a link that IS a straight wire, simply the straight-wire rule. WHY a
    trial build (the ports are put back as they were, whatever happens)
    rather than a test of the drawn points: both rules mean something only
    AFTER the ground snap, which writes a fed link's base on the plane when
    it is within 1 mm or inside NEC-2's tolerance unless a level wire holds
    it there — a copy of that rule here would drift from the writer's; the
    deck the run will write is the deck judged, so this cannot disagree
    with it."""
    from emstudio.solvers.nec2 import writer as wr

    if not solvers:
        return None
    names = {p.Name for p in ports}
    key = (wire_obj.Name, edge)
    saved = [list(p.References) for p in ports]
    kinds = set()
    try:
        for p in ports:
            _set_refs(p, [(wire_obj, edge)])
        for sol in solvers:
            ground = wr._ground_cards(sol)[2]
            if not ground:
                return None
            wires, feeds, _sweep = wr.build_wire_model_multi(analysis, sol)
            mine = [f for f in feeds if f["port"].Name in names]
            if not mine:
                return None
            for f in mine:
                w = wires[f["wire"]]
                if w["key"] != key:
                    return None
                end = _outer_end(wr, w, outer)
                if not _rises_from(wr, w, end):
                    return None             # lies along the plane, or hangs
                if wr._feed_base_end(w, ground) == end:
                    kinds.add("feed")
                elif wr._ground_end(w, ground) == end:
                    kinds.add("nec")
                else:
                    return None
    except Exception:                                   # noqa: BLE001
        return None
    finally:
        for p, refs in zip(ports, saved):
            _set_refs(p, refs)
    return "feed" if kinds == {"feed"} else "nec"


def _outer_end(wr, w, outer):
    """1 or 2: the end of the fed link's GW card at the wire model's ``outer``
    end — so a link standing on the ground at the INNER end it shares with
    its neighbour (a V dipping to the plane at a bend) never counts, as the
    writer's curve rule never counts a point where a curve was cut into
    chords. A model of one link (``outer`` None): its lower end."""
    a, b = wr._deck_xyz(w["p1"]), wr._deck_xyz(w["p2"])
    if outer is None:
        return 1 if a[2] <= b[2] else 2
    return 1 if _dist(a, outer) <= _dist(b, outer) else 2


def _rises_from(wr, w, end):
    """The link rises from ``end``: its far end above it and above 1/1000 of
    its length, on the deck's figures — the writer's own "rising"
    (``_ground_end``, ``snap_to_ground``, the curve-feet test)."""
    a, b = wr._deck_xyz(w["p1"]), wr._deck_xyz(w["p2"])
    z, far = (a[2], b[2]) if end == 1 else (b[2], a[2])
    return far > z and far > wr.NEC_JOIN_FRAC * math.dist(a, b)


def _dist(a, b):
    return math.dist(a, b)


def _default_feed(analysis, wire_obj, ports, solver=None):
    """``(edge name, at_foot)`` — where EMStudio puts a port it places on a
    wire: a wire model it derived from a solid (the solid repair, Antenna
    from Selection) or a multi-edge wire the user drew and picked for
    Antenna from Selection. The owner's rulings of 2026-10-26: "Feed it at
    its foot" (the solid-derived whip), "Yes, feed at the base" (straight
    multi-link solids: rods, inverted Ls), "Same treatment" (the user's own
    drawn wire).

    * Over a ground plane (every NEC-2 solver that decides it has one), a
      wire with exactly ONE end standing on the ground — by either rule,
      :func:`_foot_at` — that the writer FEEDS at its base there gets the
      port on that END EDGE: the whip is fed at its foot, against the
      ground, as the same whip drawn as one curve is, and as a straight edge
      standing on the ground is fed at its base. v1.14.0 fed all of these
      on their middle edge (a straight rod: half-way up; an inverted L drawn
      as two edges: the middle of its level top).
    * Everything else keeps v1.14.0's MIDDLE edge, a centre feed: no ground
      plane (free space); a closed wire or a selection that is not one
      chain of edges end to end (:func:`_end_links`); both ends on the
      ground (an arch, the curve's
      two-feet case — the writer refuses an excited CURVED arch rather than
      guess a foot; a polyline arch's middle link is its top, a sensible
      feed v1.14.0 already gave it, so that choice stands — the
      implementer's default); neither end on it (lifted, or a foot both
      rules leave floating); a foot NEC-2 alone grounds, held over 1 mm up,
      which the writer would feed at its centre (the curve keeps its
      mid-curve feed there too); and any model the trial build refuses.

    Free space costs nothing: no trial build is made."""
    n = len(kernel.edges(wire_obj.Shape))
    middle = _middle_edge(n)
    solvers = _nec2_solvers(analysis, solver)
    if not solvers:
        return middle, False
    from emstudio.solvers.nec2 import writer as wr

    if not all(wr._ground_cards(s)[2] for s in solvers):
        return middle, False
    kinds = [(edge, _foot_at(analysis, solvers, ports, wire_obj, edge, outer))
             for edge, outer in _end_links(wire_obj.Shape)]
    standing = [(edge, kind) for edge, kind in kinds if kind]
    if len(standing) == 1 and standing[0][1] == "feed":
        return standing[0][0], True
    return middle, False


def _feed_words(label, edge, at_foot):
    """What the user is told about where the port went. The middle-link
    words are v1.14.0's, byte for byte, so every case it already fed is
    reported exactly as before."""
    if at_foot:
        return ("port '{0}' moved to {1} — the edge standing on the ground, "
                "so the wire is fed at its foot, as a curve standing on the "
                "ground is".format(label, edge))
    return ("port '{0}' moved to {1} — the middle of the wire, which is a "
            "centre feed".format(label, edge))


def _mark_text(obj, edge):
    """The mark's value: the sub-element as FreeCAD writes it."""
    return "{0}.{1}".format(obj.Name, edge)


def _mark_feed(port, obj, edge):
    """Record on ``port`` that EMStudio put it on ``edge`` of ``obj``
    (:data:`FEED_MARK`). Read-only in the property editor: it is a record,
    not a setting — move the port itself to choose another feed. A run's
    copy (no FreeCAD document: no ``addProperty``) holds it as a plain value,
    as the copy holds every other property."""
    if hasattr(port, "addProperty") and FEED_MARK not in port.PropertiesList:
        port.addProperty(
            "App::PropertyString", FEED_MARK, "EMStudio",
            "Where EMStudio put this port (Antenna from Selection, or the "
            "wire model it built from a solid): the middle edge, or — over a "
            "ground plane, with one end of the wire standing on the ground — "
            "that end edge, its foot. Run Solver (and the System Matching "
            "Designer's antenna sweep, and the Antenna Isolation Matrix) "
            "re-chooses it for each run's ground plane while the port is "
            "still exactly here, unless a load or transmission line you "
            "attached sits on its edge; put the port anywhere else and, once "
            "a run has seen it moved, it stays where you put it.")
        port.setEditorMode(FEED_MARK, 1)
    setattr(port, FEED_MARK, _mark_text(obj, edge))


def _attached_on(analysis, obj, edge):
    """Labels of the loads and transmission lines on ``edge`` of ``obj``:
    parts the user hung on the feed EMStudio placed. Moving the port off
    that edge would leave them behind — a load in series with the source
    left mid-wire, a line that no longer meets the feed (review 4 of
    2026-10-26, measured: a 10 ohm load at the whip's middle edge stayed
    there while the port went to its foot; a line from that edge ended
    mid-whip, undoing "Move it now")."""
    from emstudio.objects import query

    out = []
    for m in query.get_loads(analysis) + query.get_transmission_lines(analysis):
        for o, subs in m.References:
            subs = [subs] if isinstance(subs, str) else list(subs)
            if o is not None and o.Name == obj.Name and edge in subs:
                out.append(m.Label)
                break
    return out


def place_default_feeds(analysis, solver=None):
    """Re-choose the feed of every port that is still exactly where EMStudio
    put it (:data:`FEED_MARK` on the port), for the ground plane of THIS run;
    returns one line per port moved (the :func:`_feed_words`) or held (see
    below), [] when none.

    For every path that solves the user's NEC-2 analysis — Run Solver's
    preflight, the System Matching Designer's antenna sweep, the Antenna
    Isolation Matrix (the command and the co-site dialog's button) — before
    the model is built, through :func:`say_default_feeds`. WHY: the port's
    place depends on the ground plane (:func:`_default_feed`), and Antenna
    from Selection creates a FREE-SPACE analysis — middle edge — which the
    user may then stand on a ground plane. Nothing else would move it: the
    model builds, so the solid repair does not run, and the writer feeds a
    straight edge where it is — the whip would be fed in mid-air. The
    owner's rulings of 2026-10-26: "Accept it" (follow the ground, both
    ways: back to the middle edge in free space, as v1.14.0), and "Same
    treatment" (a multi-edge wire the user drew and picked for Antenna from
    Selection too: its port moves, the wire is never edited).

    A port the user moved — another edge, another object — is never
    touched, and the first run that sees it moved CLEARS its mark: it is
    the user's from then on, even if they put it back on that edge later
    (review 4: without this, a port moved away and back was taken for
    EMStudio's again; moved away and back between two runs, it still is).

    A port with a load or a transmission line the user attached on its edge
    (:func:`_attached_on`) is LEFT where it is, and the returned line says
    why: moving it would leave them behind, and EMStudio never edits the
    user's own objects to follow it (the implementer's default of review 4,
    2026-10-26 — the conservative one: the alternative, moving the parts
    with the port, edits objects the user made). Never raises: a wire it
    cannot judge keeps its port."""
    from emstudio.objects import query

    words = []
    groups = {}
    for port in query.get_ports(analysis):
        mark = getattr(port, FEED_MARK, "") or ""
        refs = list(port.References)
        here = None
        if len(refs) == 1 and refs[0][0] is not None:
            obj, subs = refs[0]
            subs = [subs] if isinstance(subs, str) else list(subs)
            if len(subs) == 1 and mark and mark == _mark_text(obj, subs[0]):
                here = (obj, subs[0])
        if here is not None:
            groups.setdefault(here[0].Name, (here[0], here[1], []))[2].append(
                port)
        elif mark:
            # The user moved it, so it is theirs from now on, even if they
            # later put it back on the edge the mark named.
            setattr(port, FEED_MARK, "")
    for obj, now, ports in groups.values():
        try:
            edge, at_foot = _default_feed(analysis, obj, ports, solver)
            if edge == now:
                continue
            held = _attached_on(analysis, obj, now)
            if held:
                words.extend(
                    "port '{0}' left on {1}: {2} on that edge would be left "
                    "behind; move them with the port yourself to feed the "
                    "wire at {3}".format(
                        p.Label, now,
                        ", ".join("'{0}'".format(h) for h in held), edge)
                    for p in ports)
                continue
            for port in ports:
                _set_refs(port, [(obj, edge)])
                _mark_feed(port, obj, edge)
                words.append(_feed_words(port.Label, edge, at_foot))
        except Exception:                               # noqa: BLE001
            continue
    return words


def say_default_feeds(analysis, solver=None):
    """:func:`place_default_feeds` for one run, each line said in the Report
    view as "EMStudio: …"; returns the lines printed. Called by every path
    that solves the user's NEC-2 analysis, BEFORE its model is built (and
    before any confirm box or worker thread: the document is edited here,
    on the GUI thread): Run Solver's NEC-2 preflight, the System Matching
    Designer's antenna sweep, the Antenna Isolation Matrix command and the
    co-site dialog's matrix button. WHY one helper: review 4 (2026-10-26)
    found the re-placement in Run Solver alone — the Matching Designer
    swept the port wherever it was last left (mid-air over a ground plane,
    or at the foot of an end-fed helix in free space: decks neither
    v1.14.0 nor Run Solver writes). Each line says WHY the port moved: the
    port EMStudio placed follows this run's ground plane. Never raises and
    never stops a run. Said through ``console.say`` (FreeCAD's Report view,
    the same PrintMessage call as before; a program with no FreeCAD, its
    own report pane)."""
    try:
        from emstudio.solvers import console

        lines = place_default_feeds(analysis, solver)
        if not lines:
            return []
        if solver is not None:
            from emstudio.solvers.nec2 import writer as wr

            why = " ({0})".format("over a ground plane"
                                  if wr._ground_cards(solver)[2]
                                  else "free space")
        else:
            why = ""
        out = ["EMStudio: the port EMStudio placed follows this run's ground "
               "plane{0}: {1}".format(why, line) for line in lines]
        for line in out:
            console.say(line + "\n")
        return out
    except Exception:                                   # noqa: BLE001
        return []


def build(doc, source_obj, p, points_label="AntennaWire"):
    """Create the wire geometry (if needed), material, port, analysis, solver.

    Returns ``(analysis, wire_object)``. The port is placed on the MIDDLE edge
    — a centre feed is the sane default for a wire antenna, and it is the one
    place a user would otherwise have to find by hand in the 3-D view. For
    the NEC-2 solver it is :func:`_default_feed`'s choice — the middle edge
    here, since the analysis made below is in free space — recorded on the
    port (:data:`FEED_MARK`), whether the wire is a model derived from a
    solid or one the user drew ("Same treatment"), so that Run Solver (and
    the Matching Designer's antenna sweep, and the Isolation Matrix) moves
    it to the wire's foot once its solver stands it on a ground plane, and
    back (:func:`place_default_feeds`). The user's wire is never edited.
    """
    from emstudio.objects import analysis as analysis_mod
    from emstudio.objects import material as material_mod
    from emstudio.objects import ports as ports_mod
    from emstudio.objects import solver_objs

    # openEMS models the BODY. Building the derived centreline for it would
    # discard the thickness that is the whole reason we switched away from the
    # wire solver, so the full-wave path references the original solid.
    use_openems = p.get("solver") == "openems"

    wire_obj = source_obj
    if p["points"] is not None and not use_openems:
        wire_obj = doc.addObject("Part::Feature", points_label)
        wire_obj.Shape = kernel.polygon(p["points"])
        doc.recompute()

    n_edges = len(kernel.edges(wire_obj.Shape))
    if n_edges < 1:
        raise AntennaBuildError("the wire model has no edges")

    ana = analysis_mod.makeAnalysis(doc)
    ana.Label = "Antenna"
    ana.FrequencyStart = "{0} Hz".format(p["f1_hz"])
    ana.FrequencyStop = "{0} Hz".format(p["f2_hz"])
    ana.FrequencyPoints = 51

    mat = material_mod.makeMaterial(doc, ana, name="AntennaPEC",
                                    category="Metal (PEC)",
                                    references=[(wire_obj, "")])
    mat.WireRadius = "{0} mm".format(p["radius_mm"])

    feed_edge = "Edge{0}".format(n_edges // 2 + 1)
    port = ports_mod.makeLumpedPort(doc, ana, name="AntennaFeed",
                                    references=[(wire_obj, feed_edge)])
    port.Impedance = "50 Ohm"
    port.Excited = True

    if use_openems:
        solver_objs.makeSolverOpenEMS(doc, ana)
    else:
        solver_objs.makeSolverNEC2(doc, ana)
        # A wire model derived here, or a wire the user drew ("Same
        # treatment"). The solver just made is in free space, so this is the
        # middle edge again — asked anyway, so the choice is the ONE rule
        # the repair and Run Solver use, not a second copy of it — and
        # recorded on the port for place_default_feeds.
        edge, _at_foot = _default_feed(ana, wire_obj, [port])
        if edge != feed_edge:
            port.References = [(wire_obj, edge)]
        _mark_feed(port, wire_obj, edge)
    doc.recompute()
    return ana, wire_obj


def find_solid_reference(analysis):
    """The first SOLID a NEC2 analysis references, or None.

    Used to tell "this analysis is unrunnable because it is pointed at a body"
    apart from "the port is on the wrong edge", so the GUI can offer the right
    repair instead of a generic complaint.
    """
    from emstudio.objects import query

    for getter in (query.get_ports, query.get_materials):
        for obj in getter(analysis):
            for link_obj, shape, _sub in query.resolved_references(obj):
                if shape is not None and kernel.solids(shape):
                    return link_obj
    return None


def repair_for_wire_solver(doc, analysis, source_obj=None, radius_mm=None,
                           progress_cb=None, solver=None):
    """Make a solid-based analysis actually runnable on NEC2, IN PLACE.

    The user's mistake is not really a mistake: they drew a solid conductor,
    attached a material, a port and a NEC2 solver, and pressed Run. Everything
    about that is reasonable. NEC2 simply cannot use a body — it needs the
    centre line. So rather than refusing and making them rebuild the analysis
    by hand, derive the wire from the solid they already drew and re-point the
    material and the feed at it. The solver, the sweep and the port impedance
    they set are all kept.

    The feed goes where :func:`_default_feed` says, for the ground plane of
    ``solver`` (Run Solver's; default: every NEC-2 solver in the analysis):
    the middle link, or — over a ground plane, with exactly one end of the
    wire model standing on the ground — that end link, so the wire is fed
    at its foot (the owner's rulings of 2026-10-26, "Feed it at its foot"
    and, for a straight rod or an inverted L, "Yes, feed at the base"). Each
    port carries the mark (:data:`FEED_MARK`) Run Solver re-chooses it by.

    Returns a dict describing what changed, for showing back to the user.
    """
    from emstudio.objects import query

    src = source_obj or find_solid_reference(analysis)
    if src is None:
        raise AntennaBuildError(
            "nothing in this analysis references a solid, so there is no body "
            "to derive a wire model from")
    shape = getattr(src, "Shape", None)
    if shape is None:
        raise AntennaBuildError("'{0}' has no shape".format(src.Label))

    p = plan(shape, radius_mm=radius_mm, progress_cb=progress_cb)
    if p["points"] is None:
        raise AntennaBuildError(
            "'{0}' is not a solid conductor — nothing to extract".format(
                src.Label))

    wire_obj = doc.addObject("Part::Feature", "AntennaWire")
    wire_obj.Shape = kernel.polygon(p["points"])
    doc.recompute()
    n_edges = len(kernel.edges(wire_obj.Shape))
    if n_edges < 1:
        raise AntennaBuildError("the derived wire model has no edges")

    changed = []
    for mat in query.get_materials(analysis):
        if not str(mat.Category).startswith("Metal"):
            continue
        mat.References = [(wire_obj, "")]
        mat.WireRadius = "{0} mm".format(p["radius_mm"])
        changed.append("material '{0}' now covers the wire model, radius "
                       "{1:.4g} mm".format(mat.Label, p["radius_mm"]))

    # Only set the sweep if the user left it at nothing useful; their numbers
    # are theirs. A zero/absent start is the tell-tale of "never touched".
    # Set BEFORE the feed is chosen: the choice is a trial build of the
    # model (_default_feed), whose segmentation reads the sweep and which
    # refuses one at 0 Hz. Its line is still reported last, as it always was.
    sweep_note = []
    try:
        f1 = float(analysis.FrequencyStart.getValueAs("Hz"))
    except Exception:                                   # noqa: BLE001
        f1 = 0.0
    if f1 <= 0.0:
        analysis.FrequencyStart = "{0} Hz".format(p["f1_hz"])
        analysis.FrequencyStop = "{0} Hz".format(p["f2_hz"])
        sweep_note.append("sweep set to {0:.4g}-{1:.4g} MHz around the "
                          "half-wave resonance".format(p["f1_hz"] / 1e6,
                                                       p["f2_hz"] / 1e6))

    # Every port goes on the one feed edge, as it always has: the middle link
    # — or, over a ground plane, the link the wire model stands on, its foot.
    ports = query.get_ports(analysis)
    feed_edge, at_foot = _default_feed(analysis, wire_obj, ports, solver)
    for port in ports:
        port.References = [(wire_obj, feed_edge)]
        _mark_feed(port, wire_obj, feed_edge)
        changed.append(_feed_words(port.Label, feed_edge, at_foot))
    changed.extend(sweep_note)
    doc.recompute()
    return {"plan": p, "wire": wire_obj, "source": src, "changed": changed}
