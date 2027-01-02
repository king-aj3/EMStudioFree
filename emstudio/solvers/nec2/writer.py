# SPDX-License-Identifier: LGPL-2.1-or-later
"""NEC2 input deck writer.

Walks an EM Analysis, extracts wire geometry from PEC materials, and emits a ``.nec``
card deck (nec2c's comma-separated free format):

* every straight edge referenced by a ``Metal (PEC)`` material becomes a ``GW`` card
  (units: meters; radius from the material's ``WireRadius``),
* the excited ``EMLumpedPort``'s referenced edge gets the ``EX`` voltage source on its
  center segment (segment count forced odd) — over a ground plane, an edge
  standing on the ground on its BASE segment (:func:`_feed_segment`), and a
  CURVE standing on it on the base segment of its FOOT chord (AJ's ruling of
  2026-10-26; at a foot the ground snap held, as a straight wire there is;
  never a closed loop, fed as in v1.14.0; an excited arch with both feet
  down is refused, the implementer's default — :func:`_feed_curves_at_foot`),
* every ``EMStudio::TransmissionLine`` becomes a ``TL`` card between the center
  segments of the two wires it references (both forced to odd segment counts;
  ``Crossed`` emits the negative-Z0 crossed-line convention — the LPDA feeder)
  — except that an end on an edge carrying an EXCITED port connects on that
  port's FEED segment, the one its EX card names (on a grounded monopole fed
  at its base, the base segment; on an edge fed at its centre the two are
  one segment), and an end on any other edge STANDING ON THE GROUND on its
  BASE segment, port or no port (AJ, 2026-10-25) — see :func:`_line_ends`,
* every ``EMStudio::LumpedLoad`` becomes an ``LD`` 0/1/4 card on the centre
  segment of the edge it references (forced odd), or on the feed segment when
  that edge carries the excited port, or on a transmission-line end's own
  segment — see :func:`_attach_loads`; on a
  transmission-line end NEC-2 puts it in series with the WIRE, the line
  connecting across the segment's gap (:func:`_line_ends`),
* the analysis frequency sweep becomes the ``FR`` card.

A wire END drawn onto the middle of another wire's segment is NOT joined by
NEC-2 (it joins segment ends only); :func:`junction_report` finds those ends
for the run notes, and changes no card. A connection NEC-2 cannot solve AT
ALL — an end joined from one side only, a wire under the ground plane or
lying in it — is refused before nec2c starts (:func:`connection_problems`),
and a wire end drawn a hair off the ground plane, where EMStudio and NEC-2
would disagree about whether it stands on it, is written ON it
(:func:`snap_to_ground`). When the run's engine is nec2++ (the Windows
one), the wires it refuses as INTERSECTING — an end on another wire's
interior, a crossing, a wire inside another, all of which nec2c runs — are
refused too, by nec2++'s own rule (:func:`nec2pp_intersections`). Wires
drawn IN THE SAME PLACE — an edge listed twice, a copy left on top of
another, an overlap — which every engine runs, exit 0, into a meaningless
answer, are refused for every engine (:func:`duplicate_wires`).

Curved edges are DISCRETIZED into chords (NEC needs piecewise-straight wires):
a chord's deflection is held to one wire radius, so the modelled wire never
leaves the conductor it stands for, and any chord still longer than lambda/10
is split. A straight edge takes an untouched code path and emits the identical
card it always did — the frozen-deck gates depend on that.
"""

from __future__ import annotations

import math

from emstudio.geometry import kernel
from emstudio.objects import query

C0 = 299792458.0  # m/s

MM_TO_M = 1e-3

#: Chord deflection for a discretized curve, as a fraction of the wire radius.
#: MEASURED, not chosen — see :func:`_edge_chords` for the convergence table
#: this came from. Raising it coarsens the model; 1.0 costs 4.3 % of the
#: input resistance on the analytic loop benchmark.
CHORD_DEFLECTION_FRAC = 0.25

#: NEC-2's thin-wire kernel is derived assuming a segment is LONG against the
#: conductor radius; the Burke & Poggio guideline is segment length >= ~8 radii
#: for the standard kernel. Below that the kernel is being used outside its
#: derivation, and NEC has no way to say so — it returns a number either way.
#:
#: This is a REPORTING threshold and a cap on gratuitous over-segmentation, NOT
#: a claim that results beneath it are wrong. Measured on a real 6 m helix at
#: d/a = 7.9 / 2.6 / 1.6 / 0.9 the feed resistance moved 0.1246 -> 0.1239 ohm
#: (0.6 %), so this model was insensitive to it. Another might not be, and the
#: point of the guard is that the user is TOLD which side of the line they are
#: on rather than having to know that NEC has such a line at all.
THIN_WIRE_MIN_SEG_RADII = 8.0


class WireModelError(ValueError):
    """The analysis cannot be expressed as a NEC2 wire model."""


class LoadModelError(WireModelError):
    """A lumped load cannot be written as it stands.

    Its own class so that a caller can tell "fix the load" from "fix the
    geometry": Run Solver's preflight offers to rebuild a SOLID as a wire for
    any other failure, and that repair re-points every material and port —
    the wrong cure for a load whose values were never filled in, and one that
    still leaves the load refused (review finding, 2026-10-18).
    """


class ConnectionModelError(WireModelError):
    """The wires connect in a way NEC-2 cannot solve at all — an end joined
    from one side only, a wire below the ground plane or lying in it — see
    :func:`connection_problems`; or two wires lie in the same place (an edge
    listed twice, a copy, an overlap), which NEC-2 solves without an error
    into a meaningless answer — see :func:`duplicate_wires`.

    Its own class for the reason :class:`LoadModelError` has one: the fix is
    to move an END the user drew, and Run Solver's offer to rebuild a solid
    as a wire is the wrong cure for that (it re-points every material and
    port, and the ends are where they were).
    """


class SweepModelError(WireModelError):
    """The analysis's frequency sweep is one NEC-2 cannot solve at all — see
    :func:`sweep_refusal`.

    Its own class for the reason :class:`LoadModelError` has one: the fix is
    a number in the analysis's sweep, and Run Solver's offer to rebuild a
    solid as a wire would change everything else and leave the sweep as it
    was.
    """


class FeedModelError(WireModelError):
    """The excited port's edge has no one place EMStudio can feed it without
    guessing — an open curve standing on the ground at BOTH ends (an arch:
    two feet, and a curve standing on the ground is fed at its foot; see
    :func:`_feed_curves_at_foot`). A closed loop is never refused for its
    seam: it never counts as standing on the ground (:func:`_edge_bases`).

    Its own class for the reason :class:`LoadModelError` has one: the fix is
    to redraw the fed edge (a short edge of its own where the feed belongs),
    and Run Solver's offer to rebuild a solid as a wire re-points every
    material and port and leaves the curve as drawn.
    """


def sweep_refusal(f1_hz, f2_hz):
    """None, or the plain-English reason NEC-2 cannot run this sweep.

    ⚠ WHY (review round of the NaN-impedance fix, 2026-10-21). NEC-2 has no
    solution at 0 Hz: a sweep starting there prints NaN at 0 Hz and finite
    numbers above it (measured: nec2c 1.3.1 on Linux, nec2c and nec2++ on
    macOS). Before the NaN fix the reader skipped that row, so the other
    points came back and the 0 Hz one was silently missing. Since the fix,
    the reader refuses the whole run, which is right for the reader but
    named loads and geometry as the cause. Below 0 Hz is worse: nec2c 1.3.1
    given "FR 0,3,0,0,-140.,140." printed its -140 MHz banner and then ran
    with no output for 124 s until it was killed, so only the time limit or
    Cancel would have ended it. Nothing refused either sweep before NEC ran.

    BOTH ends are checked, whatever the point count: every FR step lies
    between them, and the stop frequency also sets the segmentation
    (lam_min = C0 / f2 in build_wire_model_multi, a ZeroDivisionError at
    0 Hz and a negative wavelength below it). ``not (f > 0)`` rather than
    ``f <= 0`` so that a NaN frequency is refused too: NaN compares False
    with everything, and a silent NaN is the thing this whole fix is about.
    """
    bad = []
    for name, f in (("FrequencyStart", f1_hz), ("FrequencyStop", f2_hz)):
        if not (math.isfinite(f) and f > 0.0):
            # MHz, as the FR card and the NaN error both say it: "-140 MHz"
            # reads at a glance where "-1.4e+08 Hz" does not.
            bad.append("{0} is {1}".format(
                name, "{0:g} MHz".format(f / 1e6) if math.isfinite(f)
                else "not a number"))
    if not bad:
        return None
    return ("The analysis sweep cannot be run by NEC-2: {0}. NEC-2 has no "
            "solution at 0 Hz (DC) or below — it prints NaN there, and a "
            "negative frequency can keep nec2c running until the time limit. "
            "Set both FrequencyStart and FrequencyStop above 0 Hz.".format(
                "; ".join(bad)))


def _is_straight(edge):
    return kernel.is_line(edge)


def _achieved_deflection_mm(edge, pts):
    """How far the chords ACTUALLY stray from the curve, in mm."""
    worst = 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        # (a + b) * 0.5 is a.add(b).multiply(0.5), the spelling before the
        # kernel move: the same two IEEE operations per component.
        mid = (a + b) * 0.5
        try:
            worst = max(worst, kernel.point_distance(edge, mid))
        except Exception:                                    # noqa: BLE001
            return float("inf")        # cannot verify -> treat as a failure
    return worst


def _discretize_within(edge, defl_mm, tol=1.5):
    """Points along ``edge`` whose chords are VERIFIED within ``defl_mm``.

    ``discretize(Deflection=...)`` cannot be trusted: on a B-spline built by
    interpolation OCC ignores the request entirely. MEASURED on a spline
    through a 150 mm-radius helix, budget 2.372 mm:

        Deflection       108 pts   achieved 124.481 mm   (52x over, one
                                   chord 296 mm)
        QuasiDeflection  129 pts   achieved   1.868 mm   (honoured)
        Number=640       640 pts   achieved   0.076 mm   (honoured)

    while the same path as an ANALYTIC helix honours Deflection (2.151 mm).
    A 124 mm error on a 9.5 mm conductor puts the modelled wire thirteen
    radii outside the metal — silently, which is the failure class this
    project treats as worst. So the result is measured and, if the budget is
    missed, retried by a method that holds; a path that cannot be brought
    inside the budget raises rather than being quietly returned.
    """
    best = None
    attempts = [("Deflection", {"Deflection": defl_mm}),
                ("QuasiDeflection", {"QuasiDeflection": defl_mm})]
    n_est = max(2, int(math.ceil(kernel.length(edge) / max(defl_mm * 4.0, 1e-9))))
    for mult in (1, 2, 4, 8):
        attempts.append(("Number", {"Number": min(n_est * mult, 20000)}))

    for _name, kw in attempts:
        try:
            pts = kernel.discretize(edge, **kw)
        except Exception:                                    # noqa: BLE001
            continue
        if not pts or len(pts) < 2:
            continue
        got = _achieved_deflection_mm(edge, pts)
        if best is None or got < best[0]:
            best = (got, pts)
        if got <= defl_mm * tol:
            return pts

    if best is None:
        raise WireModelError(
            "could not discretize curved edge (length {0:.4g} mm)".format(
                kernel.length(edge)))
    got, pts = best
    raise WireModelError(
        "a curved edge could not be represented within {0:.4g} mm of the "
        "conductor: the closest discretization strays {1:.4g} mm, which is "
        "outside the wire itself. Split the curve or model it as an explicit "
        "polyline.".format(defl_mm, got))


def _edge_chords(edge, radius_m, lam_min_m):
    """Straight chords approximating a CURVED edge, as [(p1_m, p2_m), ...].

    NEC2 has no curved primitive: a GW card *is* a straight wire. A curve is
    therefore represented by chords, and the only question is how many.

    Two criteria, whichever is finer:

    * **Geometric** — the chord must not stray far inside the real conductor.
      A chord's maximum departure from the arc it replaces is its deflection,
      and one wire RADIUS is the outer bound worth considering (beyond it the
      modelled current leaves the metal it stands for). One radius is NOT the
      right default, though — that was assumed once and then MEASURED, on a
      loop whose radiation resistance is analytic (300 mm loop, 3 mm wire,
      20 MHz, C/lambda 0.126). Input resistance against chord density:

          deflection    chords    R [ohm]    vs converged
            1.00 r        23       0.05713      -4.3 %
            0.50 r        32       0.05810      -2.7 %
            0.25 r        45       0.05870      -1.7 %
            0.10 r        71       0.05917      -0.9 %
            0.05 r       100       0.05941      -0.4 %
            0.02 r       158       0.05966       ref

      It converges, and CHORD_DEFLECTION_FRAC = 0.25 buys the knee: within
      2 % of the converged answer for half the wires of a 0.1 r model. (The
      converged value sits ~21 % above the leading-order small-loop formula
      R = 31171 (A/lambda^2)^2; refinement moves monotonically AWAY from that
      formula and then stops, so the gap is the formula's own idealization —
      uniform current, infinitely thin wire — not a discretization error.)
    * **Electrical** — NEC2's thin-wire kernel wants segments short against
      the wavelength; the deck's own ``SegmentsPerWavelength`` (>= 10) is
      applied to each chord downstream, and a chord longer than lambda/10 is
      split here so that rule can be met at all.

    Curvature can vary along the edge, so the deflection criterion is applied
    by OCC (``discretize(Deflection=...)``) rather than assumed uniform.
    """
    defl_mm = max(radius_m / MM_TO_M * CHORD_DEFLECTION_FRAC, 1e-9)
    pts = _discretize_within(edge, defl_mm)
    if len(pts) < 2:
        raise WireModelError(
            "could not discretize curved edge (length {0:.4g} mm)".format(
                kernel.length(edge)))

    max_chord_m = lam_min_m / 10.0
    out = []
    for a, b in zip(pts[:-1], pts[1:]):
        p1 = (a.x * MM_TO_M, a.y * MM_TO_M, a.z * MM_TO_M)
        p2 = (b.x * MM_TO_M, b.y * MM_TO_M, b.z * MM_TO_M)
        seg_len = math.dist(p1, p2)
        if seg_len <= 0.0:
            continue
        # Split anything still longer than lambda/10 so the segment rule is
        # satisfiable. Straight-line split: these pieces are already chords.
        n_split = max(1, int(math.ceil(seg_len / max_chord_m)))
        if n_split == 1:
            out.append((p1, p2))
            continue
        for i in range(n_split):
            t0 = i / float(n_split)
            t1 = (i + 1) / float(n_split)
            out.append((
                tuple(p1[k] + (p2[k] - p1[k]) * t0 for k in range(3)),
                tuple(p1[k] + (p2[k] - p1[k]) * t1 for k in range(3)),
            ))
    if not out:
        raise WireModelError("curved edge discretized to nothing")
    return out


def thin_wire_report(wires):
    """Worst segment-length-to-radius ratio in a built wire model.

    Returns ``{"ratio": float, "limit": float, "ok": bool, "segments": int}``,
    or None when nothing has a radius to measure against.

    Derived from the wire list rather than accumulated while building it, so it
    cannot drift out of step with the deck that actually gets written — the
    ratio it reports is the one the GW cards encode.
    """
    worst = None
    total = 0
    for w in wires:
        total += int(w["nseg"])
        radius = float(w.get("radius") or 0.0)
        if radius <= 0.0 or not w["nseg"]:
            continue
        seg_len = math.dist(w["p1"], w["p2"]) / int(w["nseg"])
        ratio = seg_len / radius
        if worst is None or ratio < worst:
            worst = ratio
    if worst is None:
        return None
    return {"ratio": worst, "limit": THIN_WIRE_MIN_SEG_RADII,
            "ok": worst >= THIN_WIRE_MIN_SEG_RADII, "segments": total}


# ---------------------------------------------------------------------------
# Wire ends that land INSIDE another wire — joined in the drawing, not in NEC-2
# ---------------------------------------------------------------------------
#: NEC-2's junction rule, MEASURED on nec2c 1.3.1 (2026-10-18) rather than
#: recalled: a segment END is joined to another segment end when the two are
#: within 1e-3 x the length of the segment whose end it is, measured as the
#: TAXICAB distance |dx| + |dy| + |dz|. An end 1.2e-4 m off along two axes of
#: a 0.2 m segment (straight-line 1.7e-4, inside the 2e-4) stayed FREE, and
#: 1.8e-4 m off along one axis joined: L1, and the end's OWN segment length.
#: Nothing else joins wires — an end that lands part-way along another wire's
#: segment is a free end (I- / I+ = 0 in nec2c's SEGMENTATION DATA), however
#: squarely it sits on that wire's axis.
NEC_JOIN_FRAC = 1e-3


def _deck_xyz(p):
    """A point as the GW card writes it (``.6g``): the coordinates NEC-2
    actually reads. A junction is judged on the DECK, because a pair of ends
    the rounding pulls apart is apart for NEC-2 too."""
    return tuple(float("{0:.6g}".format(v)) for v in p)


def wire_ends(wires, ground_active=False):
    """Every wire END of a BUILT wire model, judged the way NEC-2 joins it.

    One dict per end, in deck order (wire 1 end 1, wire 1 end 2, wire 2 ...):
    ``{wire, end, at_m, state, inside}``. ``wire`` indexes ``wires`` (deck
    tag - 1); ``end`` is 1 or 2, the GW card's first or second point;
    ``state`` is what nec2c prints in that end's I- / I+ column — "ground"
    (its own segment number: the end touches a ground plane), "joined"
    (another segment) or "free" (0). ``inside`` lists the wires this end lands
    INSIDE without being joined to, as ``[{wire, seg, off_m, radial_m,
    on_axis}]``: the segment it sits beside, how far along the wire it is from
    that segment's nearest end, how far it is from the wire's centre line,
    and whether that is close enough for NEC-2 to join it at all.

    "Inside" means within the other wire's span, its ends included, and
    STRICTLY nearer its axis than the two radii added — the conductors drawn
    OVERLAP, so they cannot be separate wires, and NEC-2 will leave them
    apart. Conductors that merely touch (a close-wound coil's turns, pitch =
    2 radii) are not inside: insulated wires touch (review, 2026-10-18: "<="
    put 386 notes on such a coil). The span's ends count: a wire drawn from a
    thick mast's RIM at its top is beside the mast's end, off its axis, and
    free (review: a strict 0 < t < 1 hid it, and the vertex advice then hid
    it again). ⚠ An end can be "joined" and still be inside a third wire: two
    booms drawn from one point on a mast's axis join EACH OTHER and pass the
    mast by (measured: nec2c's junction table then lists no mast segment).

    Derived from the wire list, like :func:`thin_wire_report`, so it judges
    the GW cards actually written. Report-only: it changes no card.

    ``state``, and whether an end counts as joined to a wire it lands on, are
    read from :func:`nec_connections` — nec2c's own connection table — not
    re-derived here: an end within its tolerance of a wire's segment end can
    still be left out of that wire's junction (another end nearer in nec2c's
    search order took it), and over a ground plane what an end sees depends
    on deck order, because nec2c moves a grounded end to z = 0 when it
    reaches it (review, 2026-10-18: a strap drawn at a whip's base was
    reported "joined" where nec2c left it free).
    """
    import bisect

    geo = []
    for w in wires:
        p1, p2 = _deck_xyz(w["p1"]), _deck_xyz(w["p2"])
        d = tuple(p2[k] - p1[k] for k in range(3))
        geo.append((p1, p2, d, math.sqrt(sum(c * c for c in d)),
                    int(w["nseg"]),
                    float("{0:.6g}".format(float(w.get("radius") or 0.0)))))
    conn = nec_connections(wires, ground_active)
    first, last = {}, {}
    for s, (_e1, _e2, wi) in enumerate(conn["segs"]):
        first.setdefault(wi, s)
        last[wi] = s
    ends = []
    for i, (p1, p2, _d, length, n, r) in enumerate(geo):
        tol = NEC_JOIN_FRAC * length / max(n, 1)
        for end, at in ((1, p1), (2, p2)):
            state, ring = "free", set()
            if i in first:
                s = first[i] if end == 1 else last[i]
                icon = (conn["icon1"] if end == 1 else conn["icon2"])[s]
                if icon == s + 1:
                    state = "ground"           # nec2c's I- / I+ = itself
                elif icon != 0:
                    state = "joined"
                    ring = _ring_wires(conn, s, end)
            ends.append({"wire": i, "end": end, "at_m": at, "state": state,
                         "inside": [], "_tol": tol, "_r": r, "_ring": ring})
    if not ends:
        return []

    # Candidates sorted along the axis the ends spread over most, so a wire is
    # compared with the ends near it and not with every end in the model (on
    # x alone a screen in the x = 0 plane was quadratic: 5,000 wires 4.6 s).
    ax = max(range(3), key=lambda k: (max(e["at_m"][k] for e in ends)
                                      - min(e["at_m"][k] for e in ends)))
    order = sorted(range(len(ends)), key=lambda k: ends[k]["at_m"][ax])
    xs = [ends[k]["at_m"][ax] for k in order]
    r_max = max(e["_r"] for e in ends)
    tol_max = max(e["_tol"] for e in ends)
    for j, (p1, p2, d, length, n, r) in enumerate(geo):
        if length <= 0.0 or n < 1:
            continue
        pad = r + r_max + tol_max
        lo = [min(p1[k], p2[k]) - pad for k in range(3)]
        hi = [max(p1[k], p2[k]) + pad for k in range(3)]
        for idx in order[bisect.bisect_left(xs, lo[ax]):
                         bisect.bisect_right(xs, hi[ax])]:
            e = ends[idx]
            at = e["at_m"]
            if e["wire"] == j or e["state"] == "ground" or not all(
                    lo[k] <= at[k] <= hi[k] for k in range(3)):
                continue
            # Joined to this wire: one of its segments is in the end's
            # junction ring — interior boundaries count (a T onto a segment
            # boundary is a real junction), and so does a ring that reaches
            # this wire through a third one.
            if j in e["_ring"]:
                continue
            t = sum((at[k] - p1[k]) * d[k] for k in range(3)) / (length ** 2)
            if not 0.0 <= t <= 1.0:
                continue
            foot = tuple(p1[k] + d[k] * t for k in range(3))
            radial = math.dist(at, foot)
            if radial < (e["_r"] + r) * (1.0 - 1e-9):
                seg = min(n, int(t * n) + 1)
                frac = t * n - (seg - 1)
                e["inside"].append({
                    "wire": j, "seg": seg, "radial_m": radial,
                    "off_m": min(frac, 1.0 - frac) * length / n,
                    # Off the centre line by more than the join tolerance, no
                    # vertex there can join it: the end must move ONTO the axis.
                    "on_axis": radial <= e["_tol"]})
    for e in ends:
        del e["_tol"], e["_r"], e["_ring"]
    return ends


def _edge_labels(analysis):
    """{object Name: Label} for every object a wire material references: the
    names a user knows, for messages about wires."""
    out = {}
    for mat in query.get_materials(analysis):
        for link_obj, _shape, _sub in query.resolved_references(mat):
            out[link_obj.Name] = getattr(link_obj, "Label", link_obj.Name)
    return out


def _wire_name(w, labels):
    """"'Shield' Edge1" — a deck wire in the user's names."""
    name, sub = w.get("key") or ("?", "")
    return "'{0}' {1}".format((labels or {}).get(name, name), sub).strip()


def junction_report(wires, ground_active=False, labels=None):
    """The wire ends NEC-2 will leave UNCONNECTED although they land inside
    another wire, from :func:`wire_ends` — one dict per (end, wire it lands
    in), in deck order: ``{end_tag, end, at_m, end_edge, state, on_tag,
    on_edge, seg, nseg, off_m, radial_m, on_axis, seg_len_m, on_feed,
    on_loads}``. An edge is never reported against itself.

    ``on_feed`` / ``on_loads`` say that the segment it lands in carries the
    feed or a lumped load — the case that reached a forum user (2026-10-18):
    a shield wire drawn to start "at the feed point", which EMStudio puts on
    the centre of a segment, is a free end."""
    out = []
    for e in wire_ends(wires, ground_active):
        for hit in e["inside"]:
            w = wires[hit["wire"]]
            # One edge's own chords against each other (a curve that runs
            # into itself): not this trap, and "'Coil' Edge1 is NOT connected
            # to 'Coil' Edge1" helps nobody (review, 2026-10-18).
            if w.get("key") is not None and \
                    w.get("key") == wires[e["wire"]].get("key"):
                continue
            out.append({
                "end_tag": e["wire"] + 1, "end": e["end"], "at_m": e["at_m"],
                "end_edge": _wire_name(wires[e["wire"]], labels),
                "state": e["state"], "on_tag": hit["wire"] + 1,
                "on_edge": _wire_name(w, labels), "seg": hit["seg"],
                "nseg": int(w["nseg"]), "off_m": hit["off_m"],
                "radial_m": hit["radial_m"], "on_axis": hit["on_axis"],
                "seg_len_m": math.dist(w["p1"], w["p2"]) / int(w["nseg"]),
                "on_feed": bool(w.get("fed")) and hit["seg"] == _feed_segment(
                    w, ground_active),
                "on_loads": [ld["label"] for ld in w.get("loads", ())
                             if ld.get("seg") == hit["seg"]]})
    return out


def junction_notes(junctions):
    """Plain-English lines for the results pane: one per pair of edges (the
    first point named, any more counted), in deck order."""
    groups = {}
    for j in junctions:
        groups.setdefault((j["end_edge"], j["on_edge"]), []).append(j)
    notes = []
    for (end_edge, on_edge), js in groups.items():
        j = js[0]
        at = tuple(v * 1e3 for v in j["at_m"])
        if j["on_axis"]:
            text = ("{0} is NOT connected to {1}: its end at ({2:.6g}, {3:.6g}, "
                    "{4:.6g}) mm lies part-way along a segment of {1}, {5:.3g} "
                    "mm from that segment's nearest end, and NEC-2 joins wires "
                    "only where segment ENDS meet.".format(
                        end_edge, on_edge, at[0], at[1], at[2],
                        j["off_m"] * 1e3))
        else:
            # Off the centre line no vertex can help: NEC-2 models a wire as
            # its axis, and an end on the conductor's SURFACE is beside it.
            text = ("{0} is NOT connected to {1}: its end at ({2:.6g}, {3:.6g}, "
                    "{4:.6g}) mm lies inside the drawn conductor of {1} but "
                    "{5:.3g} mm off its centre line, and NEC-2 joins wires only "
                    "where segment ENDS meet ON the centre line.".format(
                        end_edge, on_edge, at[0], at[1], at[2],
                        j["radial_m"] * 1e3))
        # Not "the current gets there by coupling alone": the loose wire may
        # be joined, and even driven, somewhere else. What is always true is
        # that the junction drawn is absent from the model solved.
        if j["state"] == "joined":
            text += (" The wires that END at that point are joined to each "
                     "other, but not to {0}: NEC-2 solves them as if they did "
                     "not touch it".format(on_edge))
        else:
            text += " NEC-2 solves the two as if they did not touch"
        text += (", so the results can look plausible for a structure you did "
                 "not draw.")
        if not j["on_axis"] and (j["on_feed"] or j["on_loads"]):
            text += (" Draw the end ON {0}'s centre line, not on its surface."
                     .format(on_edge))
        # A feed or a load sits in the MIDDLE of a segment — the edge's centre
        # segment, or the base segment of a monopole fed on a ground plane
        # (review, 2026-10-18: "the centre of its edge" was wrong there) — so
        # nothing can be joined where it is. The forum case. Say so, and the fix.
        if j["on_feed"]:
            text += (" That segment carries the FEED, and a feed sits in the "
                     "middle of a segment, where nothing can join it: give the "
                     "feed its own short edge and join {0} at one END of that "
                     "edge.".format(end_edge))
        elif j["on_loads"]:
            text += (" That segment carries the load '{0}', and a load sits in "
                     "the middle of a segment, where nothing can join it: join "
                     "{2} at one END of {1} — on a long edge, give the load a "
                     "short edge of its own first.".format(
                         j["on_loads"][0], on_edge, end_edge))
        elif j["on_axis"]:
            # "...in its material": a material that names Edge1 (or the old
            # object) does not reach the edges a split creates (review).
            text += (" To join them, make that point a vertex of {0} (draw it "
                     "as two edges meeting there, both kept in its material): "
                     "an edge's ends are always segment ends.".format(on_edge))
        else:
            text += (" To join them, draw the end ON {0}'s centre line, at a "
                     "vertex of it — the surface is not enough (if the point "
                     "is not a vertex yet, draw {0} as two edges meeting "
                     "there, both kept in its material).".format(on_edge))
        # Distinct POINTS: an object referenced by two materials is written
        # twice, and its copies are not "more such points" (review). (Since
        # 2026-10-20 such a deck is refused before any note is made —
        # duplicate_wires — but a caller handing in its own wire list can
        # still have copies, so the count stays by point.)
        points = []
        for x in js:
            if x["at_m"] not in points:
                points.append(x["at_m"])
        if len(points) > 1:
            text += " ({0} more such point{1} between these two.)".format(
                len(points) - 1, "" if len(points) == 2 else "s")
        # Deck numbers last, only so the line can be matched to the .nec file.
        text += " (Deck wire {0}, end {1}; inside wire {2}, segment {3}.)".format(
            j["end_tag"], j["end"], j["on_tag"], j["seg"])
        notes.append(text)
    return notes


# ---------------------------------------------------------------------------
# Connections NEC-2 cannot solve at all — refused before nec2c starts
# ---------------------------------------------------------------------------
#: How NEC-2 connects wires, READ from nec2c 1.3.1's conect() (geometry.c)
#: and its basis-function walks tbf / sbf / trio (calculations.c), and from
#: nec2++ 2.3.4's conect() (c_geometry.cpp: the same rule, search order and
#: ground move), then checked against nec2c itself (2026-10-18, record
#: build-logs/nec2-connection-2026-10-18/): on 400 randomized decks the
#: verdict "runs / cannot run" agreed 400 times out of 400, and on the 335
#: that ran the whole I- / I+ table agreed, every segment.
#:
#: Every segment END, in deck order, looks for the FIRST other segment end —
#: from the next segment on, wrapping round, end 1 before end 2 of each —
#: within NEC_JOIN_FRAC x its OWN segment length (taxicab), and points at it.
#: A junction works only if those pointers close into a ring. An end that
#: points at one which does not point back sends the walk either to an end
#: that points nowhere — nec2c exits 255, "SEGMENT CONNECTION ERROR", a text
#: it writes only into its .out file, so the user read "nec2c exited with
#: code 255" over an EMPTY output tail — or round a ring it can never leave:
#: nec2c then never finishes and grows memory without limit (measured: a
#: one-sided join onto another wire's interior segment boundary).
_PCHCON = 100000      # nec2c's patch-connection offset; no deck here has one


def _nec_segments(wires):
    """Every segment of the deck as nec2c builds it from the GW cards:
    ``[[end1, end2, wire index]]``, ends as lists (nec2c moves grounded ones).
    The same arithmetic as its wire(): a step of (end - start) / NS added
    segment after segment, and the last end set to the card's own point —
    from the card's six-figure numbers, which are what nec2c reads."""
    segs = []
    for wi, w in enumerate(wires):
        n = int(w["nseg"])
        if n < 1:
            continue
        a, b = _deck_xyz(w["p1"]), _deck_xyz(w["p2"])
        step = tuple((b[k] - a[k]) / float(n) for k in range(3))
        s1 = a
        for _ in range(n):
            s2 = tuple(s1[k] + step[k] for k in range(3))
            segs.append([list(s1), list(s2), wi])
            s1 = s2
        segs[-1][1] = list(b)
    return segs


def nec_connections(wires, ground_active=False):
    """nec2c's connection table for a BUILT wire model — the I- / I+ columns
    of its SEGMENTATION DATA — worked out before it runs.

    Returns ``{"segs", "tol", "icon1", "icon2", "grounded", "geometry"}``:
    ``segs`` as :func:`_nec_segments` with every grounded end moved to z = 0
    (nec2c moves them too); ``tol[i]`` the join (and ground) tolerance of
    segment i+1; ``icon1[i]`` / ``icon2[i]`` exactly as nec2c sets them for
    segment i+1 — 0 a free end, i+1 itself an end on the ground plane, -k the
    same-numbered end of segment k, +k its other end; ``grounded[i]`` a pair
    of flags; ``geometry`` every GEOMETRY DATA ERROR nec2c would stop on, in
    deck order, as ``{kind: "below" | "in_plane", seg, end}`` (nec2c stops at
    the first; all are listed, and the table is completed past them).

    ⚠ ORDER MATTERS over a ground plane: nec2c grounds an end (z <= its own
    tolerance; z <= -tolerance is "below ground") and moves it to z = 0 when
    it reaches THAT segment, so a later segment searching nearby sees it on
    the ground and an earlier one sees it where it was drawn. Measured: a
    short strap drawn from a whip's base, which the whip's tolerance grounds
    and the strap's does not, is joined to the base when the strap comes
    first in the deck — and nec2c never finishes — and is left free when the
    whip comes first.

    Candidates come from a grid of cells, so a large model is not compared
    end against end; the FIRST match in nec2c's search order is then picked
    from them, which is the only thing the grid could otherwise change.
    """
    segs = _nec_segments(wires)
    n = len(segs)
    out = {"segs": segs, "tol": [], "icon1": [0] * n, "icon2": [0] * n,
           "grounded": [[False, False] for _ in range(n)], "geometry": []}
    if not n:
        return out
    tol = out["tol"]
    for e1, e2, _wi in segs:
        # nec2c: sqrt(dx*dx + dy*dy + dz*dz) * SMIN, summed in this order.
        dx, dy, dz = e2[0] - e1[0], e2[1] - e1[1], e2[2] - e1[2]
        tol.append(math.sqrt(dx * dx + dy * dy + dz * dz) * NEC_JOIN_FRAC)
    gnd = out["grounded"]
    if ground_active:
        for i, (e1, e2, _wi) in enumerate(segs):
            t = tol[i]
            for k, p in ((0, e1), (1, e2)):
                if p[2] <= -t:
                    out["geometry"].append({"kind": "below", "seg": i,
                                            "end": k + 1})
                elif p[2] <= t:
                    gnd[i][k] = True
            if gnd[i][0] and gnd[i][1]:
                out["geometry"].append({"kind": "in_plane", "seg": i})

    # The grids: cells of a few typical tolerances, so a search reads one
    # to eight cells; a search from a long segment (a far larger tolerance)
    # reads a coarser grid of the same ends, cells x4 per level, built when
    # first needed — one grid scanned whole cost 12 s on 18k chords beside
    # 200 long elements (review, 2026-10-18). Ends are indexed where they
    # were DRAWN: a search can never meet an end nec2c has already moved to
    # z = 0 — the searching end would have to be within its own tolerance of
    # the plane, and then nec2c grounds it instead of searching (mutation
    # N8 changed nothing, 2026-10-18).
    pos = sorted(t for t in tol if t > 0.0)
    h0 = 4.0 * pos[len(pos) // 2] if pos else 1.0
    grids = {}

    def _grid(t):
        level = 0
        while h0 * 4.0 ** level < t:
            level += 1
        if level not in grids:
            h = h0 * 4.0 ** level
            cells = {}
            for i, (e1, e2, _wi) in enumerate(segs):
                for k, p in ((0, e1), (1, e2)):
                    cells.setdefault(tuple(math.floor(c / h) for c in p),
                                     set()).add((i, k))
            grids[level] = (h, cells)
        return grids[level]

    def _first_match(i, p):
        """nec2c's search from segment i+1's end at ``p``: the first other
        segment end within tol[i] in its order, as (segment, end 0/1), or
        None."""
        t = tol[i]
        h, grid = _grid(t)
        lo = [math.floor((p[k] - t) / h) for k in range(3)]
        hi = [math.floor((p[k] + t) / h) for k in range(3)]
        keys = [(a, b, c) for a in range(lo[0], hi[0] + 1)
                for b in range(lo[1], hi[1] + 1)
                for c in range(lo[2], hi[2] + 1)]
        best = None
        for key in keys:
            for ic, k in grid.get(key, ()):
                if ic == i:
                    continue
                q = segs[ic][k]
                # Already moved to the ground if nec2c reached it first (and
                # then out of reach, as above); still where it was drawn if
                # not — which is how a short wire's end at a whip's base joins
                # the base when the short wire comes first.
                qz = 0.0 if gnd[ic][k] and ic < i else q[2]
                if abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - qz) <= t:
                    order = ((ic - i) % n, k)
                    if best is None or order < best[0]:
                        best = (order, ic, k)
        return None if best is None else (best[1], best[2])

    for i, (e1, e2, _wi) in enumerate(segs):
        for k, p in ((0, e1), (1, e2)):
            icon = out["icon1"] if k == 0 else out["icon2"]
            if gnd[i][k]:
                icon[i] = i + 1
                continue
            hit = _first_match(i, p)
            if hit is not None:
                ic, kk = hit
                # The same-numbered end is negative, the other end positive.
                icon[i] = -(ic + 1) if kk == k else ic + 1
    for i in range(n):
        for k in (0, 1):
            if gnd[i][k]:
                segs[i][k][2] = 0.0
    return out


def _ring_walk(conn, s, end):
    """The walk nec2c's tbf() / sbf() / trio() make from segment s+1's end
    (1 or 2) round its junction: ``(verdict, states)``, verdict "closed",
    "error" (an end that points nowhere: SEGMENT CONNECTION ERROR) or "loop"
    (a ring that never comes back: nec2c never finishes), states the
    (segment index, end) visited in order, the start first."""
    icon1, icon2 = conn["icon1"], conn["icon2"]
    seg = s + 1
    jcox = (icon1 if end == 1 else icon2)[s]
    states = [(s, end)]
    if jcox == 0 or jcox == seg or jcox > _PCHCON:
        return "closed", states
    jend = -1 if end == 1 else 1
    seen = set()
    while True:
        if jcox < 0:
            jcox = -jcox
        else:
            jend = -jend
        if jcox == seg:
            return "closed", states
        state = (jcox - 1, 1 if jend == -1 else 2)
        if state in seen:
            return "loop", states + [state]
        seen.add(state)
        states.append(state)
        nxt = (icon2 if jend == 1 else icon1)[jcox - 1]
        if abs(nxt) == seg:
            return "closed", states
        if nxt == 0:
            return "error", states
        jcox = nxt


def _ring_wires(conn, s, end):
    """{wire index} of every segment in the junction ring at segment s+1's
    end — the wires nec2c joins that end to."""
    return {conn["segs"][si][2] for si, _e in _ring_walk(conn, s, end)[1]}


def connection_problems(wires, ground_active=False):
    """What nec2c CANNOT solve in a built wire model, before it runs: a list
    of dicts, empty when the deck is fine. Kinds:

    * ``below`` / ``in_plane`` — nec2c's GEOMETRY DATA ERRORs (a segment end
      more than its tolerance under the ground plane; a segment with BOTH
      ends within it of the plane), ``{kind, wire, seg, at_m, tol_m}``. When
      there are any, nothing else is judged: nec2c stops on them first.
    * ``one_sided`` — end ``a`` points at end ``b`` but ``b``'s ring does not
      lead back to ``a``'s segment: ``b`` points nowhere ("SEGMENT CONNECTION
      ERROR") or round a ring of its own (nec2c never finishes).
    * ``ground`` — the same, with ``b`` an end nec2c has put ON the ground
      plane while ``a``'s own tolerance does not reach it.

    A ``one_sided`` / ``ground`` problem is ``{kind, a, b, verdict}``, each
    end ``{wire, seg (segment index), end (1/2), local (1-based segment of
    its wire), wire_end (True at the GW card's own point, False at a
    boundary or chord vertex the writer made), at_m (as drawn, deck
    figures), tol_m,
    seg_len_m}``. One per pair of ends, however many walks cross it.
    """
    conn = nec_connections(wires, ground_active)
    segs, tol = conn["segs"], conn["tol"]
    first = {}
    for si, (_e1, _e2, wi) in enumerate(segs):
        first.setdefault(wi, si)
    drawn = _nec_segments(wires)    # before nec2c's ground move

    def end_info(si, end):
        wi = segs[si][2]
        local = si - first[wi] + 1
        nseg = int(wires[wi]["nseg"])
        # An END of the edge the user drew: the GW card's own point, and not
        # one where a curve was cut into chords (review: "the end of 'Arc'
        # Edge1" was printed for a chord vertex mid-arc).
        vertex = wires[wi].get("edge_ends", (True, True))
        return {"wire": wi, "seg": si, "end": end, "local": local,
                "wire_end": (end == 1 and local == 1 and vertex[0])
                or (end == 2 and local == nseg and vertex[1]),
                "at_m": tuple(drawn[si][end - 1]), "tol_m": tol[si],
                "seg_len_m": tol[si] / NEC_JOIN_FRAC}

    if conn["geometry"]:
        out = []
        for g in conn["geometry"]:
            si = g["seg"]
            info = end_info(si, g.get("end", 1))
            out.append({"kind": g["kind"], "wire": info["wire"],
                        "seg": info["local"], "at_m": info["at_m"],
                        "other_m": tuple(drawn[si][1]),
                        "tol_m": tol[si]})
        return out

    out, seen = [], set()
    for si in range(len(segs)):
        for end in (1, 2):
            verdict, states = _ring_walk(conn, si, end)
            if verdict == "closed":
                continue
            # The broken link. A grounded end entered from another end comes
            # first (nec2c then walks on along that wire); else the end that
            # points nowhere, or the first state of the ring that never
            # comes back — each entered from the state before it.
            grounded = [m for m in range(1, len(states))
                        if conn["grounded"][states[m][0]][states[m][1] - 1]]
            if grounded:
                m, kind = grounded[0], "ground"
            elif verdict == "error":
                m, kind = len(states) - 1, "one_sided"
            else:
                m, kind = states.index(states[-1]), "one_sided"
            a, b = states[m - 1], states[m]
            key = frozenset((a, b))
            if key in seen:
                continue
            seen.add(key)
            out.append({"kind": kind, "verdict": verdict,
                        "a": end_info(*a), "b": end_info(*b)})
    return out


def _end_words(info, labels, wires):
    """"the end of 'Strap' Edge1" or "a point part-way along 'Mast' Edge1
    (...)" — a segment boundary, or a vertex where a curve was cut into
    chords."""
    name = _wire_name(wires[info["wire"]], labels)
    if info["wire_end"]:
        return "the end of {0}".format(name), name
    return ("a point part-way along {0} (where EMStudio divides it into "
            "segments, not a vertex you drew)".format(name), name)


def _mm_words(v_m):
    """A length in mm for a sentence: three figures, never an exponent
    ("1000", not "1e+03" — which .3g gives for 999.9999 as well, review)."""
    v = v_m * 1e3
    txt = "{0:.3g}".format(v)
    return "{0:.0f}".format(v) if "e" in txt else txt


def _mm_point(p_m):
    """"(x, y, z) mm" at the deck's six figures, with FreeCAD's float noise
    (1.22465e-14 mm off an axis) printed as the 0 it is."""
    return "({0}, {1}, {2}) mm".format(*(
        "{0:.6g}".format(0.0 if abs(v) < 1e-9 else v * 1e3) for v in p_m))


def connection_message(problems, wires, labels=None, limit=6):
    """The refusal's text: what NEC-2 cannot solve, where, and the fix —
    every edge by its Label, every point in mm."""
    mm = _mm_words
    pt = _mm_point

    # A wire lying along the ground fails on every segment: one line per
    # wire and kind, its first segment named, the rest counted.
    shown, extra = [], {}
    for p in problems:
        if p["kind"] in ("below", "in_plane"):
            key = (p["kind"], p["wire"])
            if key in extra:
                extra[key] += 1
                continue
            extra[key] = 0
        shown.append(p)
    lines = []
    for p in shown[:limit]:
        if p["kind"] in ("below", "in_plane"):
            name = _wire_name(wires[p["wire"]], labels)
            more = extra[(p["kind"], p["wire"])]
            also = (" ({0} more of its segments too.)".format(more)
                    if more else "")
            if p["kind"] == "below":
                lines.append(
                    "{0} goes below the ground plane: its segment {1} reaches "
                    "{2}, {3} mm under it, and NEC-2 allows an end only {4} mm "
                    "below (1/1000 of that segment's length). Keep every "
                    "point at z >= 0.{5}".format(name, p["seg"], pt(p["at_m"]),
                                                mm(-p["at_m"][2]),
                                                mm(p["tol_m"]), also))
            else:
                lines.append(
                    "{0} lies in the ground plane: both ends of its segment "
                    "{1}, {2} and {3}, are within {4} mm of z = 0 (1/1000 of "
                    "the segment's length), and NEC-2 refuses a wire lying "
                    "along the ground. Lift it clear of the plane, or remove "
                    "it.{5}".format(name, p["seg"], pt(p["at_m"]),
                                   pt(p["other_m"]), mm(p["tol_m"]), also))
            continue
        a, b = p["a"], p["b"]
        a_words, a_name = _end_words(a, labels, wires)
        b_words, b_name = _end_words(b, labels, wires)
        if p["kind"] == "ground":
            text = ("{0}, at {1}, is beside {2}, which NEC-2 puts ON the "
                    "ground plane (it grounds an end within 1/1000 of its own "
                    "segment length: {3} mm for {4}, but only {5} mm for "
                    "{6}, which therefore stays {7} mm up) — and NEC-2 then "
                    "joins {6} to a grounded end, a connection it cannot "
                    "solve. Draw that point ON the ground plane (z = 0), so "
                    "every end there stands on it — a wire leaving it must "
                    "rise, NEC-2 cannot model one lying along the ground — or "
                    "keep {6} clear of the ground plane.".format(a_words[0].upper() + a_words[1:],
                                     pt(a["at_m"]), b_words, mm(b["tol_m"]),
                                     b_name, mm(a["tol_m"]), a_name,
                                     mm(a["at_m"][2])))
        else:
            sep = sum(abs(a["at_m"][k] - b["at_m"][k]) for k in range(3))
            if sep > b["tol_m"]:
                why = ("it joins an end to another only within 1/1000 of "
                       "the end's OWN segment length, which reaches across "
                       "from {0} ({1} mm, {2} mm segments) but not back from "
                       "{3} ({4} mm, {5} mm segments), so the junction is "
                       "made from one side only".format(
                           a_name, mm(a["tol_m"]), mm(a["seg_len_m"]),
                           b_name, mm(b["tol_m"]), mm(b["seg_len_m"])))
            else:
                why = ("several ends meet there within NEC-2's tolerances "
                       "(1/1000 of each end's own segment length) but not "
                       "all within each other's, so NEC-2 joins {0} to {1} "
                       "and {1} to another end, and the junction does not "
                       "close".format(a_name, b_name))
            text = ("{0} and {1} nearly meet, at {2} and {3}, {4} mm apart "
                    "(|dx| + |dy| + |dz|, as NEC-2 measures it), and NEC-2 "
                    "cannot solve that: {5}.".format(
                        a_words[0].upper() + a_words[1:], b_words,
                        pt(a["at_m"]), pt(b["at_m"]), mm(sep), why))
            if a["wire_end"] and b["wire_end"]:
                text += (" Snap the two ends together: draw both edges to "
                         "one shared vertex.")
            elif not (a["wire_end"] or b["wire_end"]):
                text += (" Make that point a vertex of both edges (draw each "
                         "as two edges meeting there, kept in its material).")
            else:
                inner = b if not b["wire_end"] else a
                outer = a if inner is b else b
                text += (" Make that point a vertex of {0} (draw it as two "
                         "edges meeting there, both kept in its material) "
                         "and draw {1} to it.".format(
                             _wire_name(wires[inner["wire"]], labels),
                             _end_words(outer, labels, wires)[0]))
            text += (" (If they are not meant to touch, move them more than "
                     "{0} mm apart.)".format(
                         mm(max(a["tol_m"], b["tol_m"]))))
        lines.append(text)
    head = ("NEC-2 cannot solve this model as drawn — nec2c would stop with "
            "an error or never finish:")
    more = len(shown) - len(lines)
    tail = ["...and {0} more such place{1}.".format(
        more, "" if more == 1 else "s")] if more > 0 else []
    return "\n".join([head] + ["  * " + ln for ln in lines] + tail)


# ---------------------------------------------------------------------------
# Wires drawn IN THE SAME PLACE — refused before any engine starts
# ---------------------------------------------------------------------------
#: MEASURED 2026-10-20 on nec2c 1.3.1 and on nec2++ 2.3.4 (EMStudio's
#: Windows engine, on the VM) — record
#: build-logs/nec2-duplicate-wire-refusal-2026-10-20/. A wire drawn twice —
#: one edge in two materials, a copy left on top of the original, a line
#: drawn twice in a sketch — EXITS 0 on both engines with a meaningless
#: answer, and nothing in the output says so (140 MHz, 21 segments):
#:
#: * a 1 m centre-fed dipole (66.7 - j24.8 ohm alone) drawn twice reads
#:   6.1e-11 - j0.00019 ohm, with a 5,200 A feed current from 1 V — and so
#:   it does whatever the copy's segment count (1 to 63), its radius (0.1 to
#:   5 mm) or its direction; three copies, 9.0e-12 - j0.00014;
#: * a 2-element Yagi whose REFLECTOR is drawn twice reads a PLAUSIBLE
#:   17.0 - j37.8 ohm instead of 20.0 - j6.0 — not near zero, so no
#:   impedance check could catch it: the refusal has to be geometric. (And
#:   "it settles as the segmentation changes" is no proof of a real answer
#:   either: the same doubled reflector with the copy cut into two more
#:   segments settles near 63 - j14, three times the right resistance.);
#: * a copy shifted ALONG the wire (an overlap), or a wire lying inside
#:   another on its axis, gives an answer that depends on where the
#:   segments fall, not on the drawing: an overlap of a fixed length swings
#:   by up to 137 % as the segment count changes, and never settles;
#: * why: two wires in the same place give NEC-2's interaction matrix two
#:   (nearly) identical rows, so it solves an inconsistent system — the
#:   copies carry huge opposite currents, or an arbitrary split.
#:
#: WHAT IS REFUSED: two EDGES of which one's CENTRE LINE runs inside the
#: other's conductor — within the larger of the two radii of its centre
#: line, inside its span — along a stretch that ENDS AT WIRE ENDS on both
#: sides (an end of either edge, a vertex the user drew), not where the two
#: part; and is longer than that radius, or covers both edges whole (a copy,
#: however short).
#:
#: A CURVE is many deck wires (chords, :func:`_edge_chords`), and the points
#: where EMStudio cut it are NOT wire ends: the stretch is followed from one
#: chord into the next (and from one chord of the other edge into its next)
#: and judged as ONE run per pair of edges (review 2026-10-20: judged chord
#: by chord, two arcs leaving a vertex at 1-2 degrees were refused as "the
#: same wire twice ... delete one" because a chord ended inside the other
#: arc's conductor, while straight wires at the same angle were not — and
#: nec2c settles on both, spread 0.02-0.04; and one copied arc got two or
#: three contradictory lines). A POLYLINE's links (Antenna from Selection,
#: a Draft Wire) are separate edges, so its vertices ARE wire ends — it is
#: judged link by link, as before.
#:
#: Why those three limits:
#: * WITHIN THE LARGER RADIUS — a JUDGEMENT on a smooth measured curve, not
#:   a settling point. A copy offset sideways and cut into two more segments
#:   than the original jumps with the segmentation: spread over 11 / 21 / 41
#:   segments 1.78 at a tenth of the radius, 0.58 at 0.3, 0.28 at half, and
#:   0.072 at one radius (refused just inside it, not on it) — first under
#:   0.05 at about 1.5 radii (0.033), 0.025 at two. One radius is where the
#:   centre line leaves the other CONDUCTOR, which is the line a user can
#:   see; the conductors still overlap until two radii (touching). With
#:   unequal radii the LARGER one sets the scale (a 4 mm wire beside a 1 mm
#:   one: still 0.18 at 1 mm, 0.02 at 4 mm). Cut ALIKE, the same pair
#:   settles at every offset (0.005 at a tenth of the radius) — into a
#:   near-short when fed (-j0.047 ohm at 0.1 mm) or, for a parasite, the
#:   single wire's answer: NEC-2 solves two coincident conductors as a line
#:   shorted almost to nothing. Settling is not what makes them legitimate.
#: * ENDS AT WIRE ENDS. Two wires that MEET at a point and part — a V, a
#:   fan, a T, a crossing — are inside each other near that point too, for
#:   (radius / sin angle): 29 mm for a 2-degree V of 1 mm wire. They are not
#:   refused while they part before either ENDS. One that never parts —
#:   its far end still inside the other conductor, an angle under
#:   (radius / length): 0.057 degree for a 1 m arm of 1 mm wire — IS refused,
#:   as the copy it is. In between nothing is refused, and nothing is
#:   reliable either: a V settles only from about 2 degrees (spread 0.047;
#:   1 degree 0.16, 0.1 degree 0.67); crossings were not measured for
#:   convergence. Nor is a NEAR-COPY that never meets the other wire — one
#:   end inside its conductor, the far end drifting out (0.5 mm off at one
#:   end, 1.2 mm at the other, 1 mm wire: a near-short, -j0.72 to -j0.94
#:   ohm, spread 0.16 cut alike, 1.34 cut differently); only the junction
#:   note flags it. Refusing those would refuse fans and V's people draw.
#: * LONGER THAN THE RADIUS. An end drawn up to one radius INTO another
#:   wire, overlapping its end along its line, is the junction note's case
#:   (its end lies part-way along a segment; NEC-2 leaves them unconnected,
#:   and the run says so). Measured (6 segment counts, 11-121): the answer
#:   moves with the overlap AS A FRACTION OF A SEGMENT — within 3 % of the
#:   unconnected answer at a twentieth, within 7 % at a tenth, 18-52 % at a
#:   quarter, then swinging by up to 137 % — so a fixed overlap gets WORSE
#:   as the segments shrink. One radius is at most an eighth of a segment at
#:   the thin-wire floor (THIN_WIRE_MIN_SEG_RADII: segments of 8 radii),
#:   where an overlap just under it is off by up to about 4 % (0.83 mm at
#:   8.26 mm segments: 3.6 %) — the junction note's regime — and is where
#:   the refusal starts. A short wire lying inside a long one is refused by
#:   the same limit although NEC-2 can get it right (2-20 mm inside a dipole
#:   changed nothing, under 0.07 %; 100 mm swung it by 84 %): a wire inside
#:   another's conductor is a drawing error either way, and when its answer
#:   goes wrong depends on the segmentation. COPIES are refused whatever
#:   their length (an edge listed twice is two wires in the same place,
#:   however short).
#:
#: Judged on the DECK — six figures, as the GW cards are written and as both
#: engines read them — like every other check here. Applies to every engine:
#: nec2c and nec2++ alike run these decks (nec2++ refuses most overlaps
#: itself, as intersections; never an exact copy — its tests skip wires
#: whose ends meet, and parallel lines). A pair the six figures put in the
#: same place although it is drawn apart (far from the origin a coordinate
#: steps in whole millimetres) is refused too — the deck IS what NEC-2
#: solves — but its words say why (:func:`duplicate_message`).
DUP_OVERLAP_MIN_RADII = 1.0

#: "Inside" is STRICTLY nearer than the radius (a centre line exactly on the
#: other conductor's surface is outside), with a relative margin of 1e-9 so
#: that float ARITHMETIC on a model drawn exactly to a radius does not decide
#: it; the same convention as wire_ends' "inside" test. It does not absorb
#: the deck's six-figure ROUNDING, which can move a wire drawn exactly one
#: radius away to either side (measured: of 2,000 random placements of two
#: 1 mm wires drawn exactly 1 mm apart within 3 m of the origin, 1, 0 and 2
#: — three seeds — were written up to 0.002 mm inside and refused) — the
#: check judges what NEC-2 reads, and a model drawn exactly on the limit is
#: on the limit.
_DUP_INSIDE_FRAC = 1.0 - 1e-9

#: A stretch boundary counts as "where the two PART" only when the radius
#: test binds there by more than this fraction of the wire's length over the
#: other limits (the wire's own end, the other's span) — two limits that
#: coincide to rounding are an END: a copy turned by a hair has its end on
#: the radius and on the span at once.
_DUP_PART_EPS = 1e-9

#: The drawn coordinates are judged again (the six figures' doing, or the
#: drawing's? — :func:`duplicate_wires`) only for a pair whose wires the
#: deck's rounding moved by more than this fraction of the larger radius.
#: Near the origin it moves them by 1e-7 m or less (1e-4 of a 1 mm radius),
#: and a verdict that 1 % of the radius could flip belongs to a model drawn
#: on a limit, where calling it a copy is as true as calling it apart.
_DUP_PRECISION_FRAC = 0.01

#: Two stretch boundaries continue each other — one run, not two — when they
#: are within this many of the larger radius of each other along BOTH edges
#: (positions measured along each edge from its start). Where EMStudio cut
#: a curve the stretch on one chord ends and the next chord's begins at the
#: same point; where the OTHER edge bends at a chord vertex the two spans'
#: end planes cross, leaving a gap or an overlap on the stretch of at most
#: (offset x tan(bend)), under one radius for any bend a chord of a curve
#: makes (its deflection is held to one radius). Two radii — the conductor's
#: diameter — covers that with room, and no real parting is that short.
_DUP_JOIN_RADII = 2.0


def _along(b0, b1, a0, a1, rho):
    """Where straight wire b0-b1 runs INSIDE wire a0-a1's conductor: the
    stretch of b's centre line nearer than ``rho`` to a's centre line and
    inside a's span (between the planes through a's ends, square to it).

    Returns ``(lo, hi, lim_lo, lim_hi, sep, s_lo, s_hi)`` — the stretch as
    fractions 0..1 of b's length; at each end WHAT bounds it: ``"part"``
    when the radius does (the two part there), else a tuple naming the
    limits that bind there to within ``_DUP_PART_EPS`` — "b0" / "b1" (b's
    own first / second end), "a0" / "a1" (a's span ending at its first /
    second end);
    ``sep`` the larger distance between the centre lines at the stretch's two
    ends (it is the largest anywhere along it: the distance is convex);
    ``s_lo`` / ``s_hi`` a's span parameter (0..1) at the stretch's two ends —
    or None when b never runs inside a.

    Closed form, not sampling: along b, a's span parameter is LINEAR and the
    squared distance from a's axis QUADRATIC, so each limit is an interval
    and the stretch is their intersection."""
    ux, uy, uz = a1[0] - a0[0], a1[1] - a0[1], a1[2] - a0[2]
    vx, vy, vz = b1[0] - b0[0], b1[1] - b0[1], b1[2] - b0[2]
    la2 = ux * ux + uy * uy + uz * uz
    lb2 = vx * vx + vy * vy + vz * vz
    if la2 == 0.0 or lb2 == 0.0:
        # A zero-length deck wire has no centre line to lie along (nec2++'s
        # NaN on such a wire is the intersection check's business).
        return None
    wx, wy, wz = b0[0] - a0[0], b0[1] - a0[1], b0[2] - a0[2]
    # a's span parameter along b: s(t) = s0 + t * ds, 0..1 inside a's span.
    s0 = (wx * ux + wy * uy + wz * uz) / la2
    ds = (vx * ux + vy * uy + vz * uz) / la2
    inf = float("inf")
    if ds == 0.0:
        # b square to a: inside a's span everywhere or nowhere.
        if not 0.0 <= s0 <= 1.0:
            return None
        ts_lo, ts_hi, span_lo, span_hi = -inf, inf, None, None
    else:
        ta, tb = -s0 / ds, (1.0 - s0) / ds      # s = 0 at ta, s = 1 at tb
        # Which of a's ends bounds the stretch at b's low end depends on the
        # direction b runs along a (a reversed copy meets a1 first).
        if ta <= tb:
            ts_lo, ts_hi, span_lo, span_hi = ta, tb, "a0", "a1"
        else:
            ts_lo, ts_hi, span_lo, span_hi = tb, ta, "a1", "a0"
    # b's offset from a's AXIS, square to it: p(t) = p0 + t * dp.
    p0x, p0y, p0z = wx - s0 * ux, wy - s0 * uy, wz - s0 * uz
    dpx, dpy, dpz = vx - ds * ux, vy - ds * uy, vz - ds * uz
    qa = dpx * dpx + dpy * dpy + dpz * dpz
    qb = 2.0 * (p0x * dpx + p0y * dpy + p0z * dpz)
    qc = p0x * p0x + p0y * p0y + p0z * p0z - rho * rho
    if qa == 0.0:
        # Exactly parallel: at one distance all along.
        if not qc < 0.0:
            return None
        tp_lo, tp_hi = -inf, inf
    else:
        disc = qb * qb - 4.0 * qa * qc
        if not disc > 0.0:
            return None
        # A copy in place: dp ~ 1e-17 m of float noise, so qa is tiny and the
        # roots are huge — outside 0..1 on both sides, as they should be.
        root = math.sqrt(disc)
        tp_lo, tp_hi = (-qb - root) / (2.0 * qa), (-qb + root) / (2.0 * qa)
    lo = max(0.0, ts_lo, tp_lo)
    hi = min(1.0, ts_hi, tp_hi)
    if not hi > lo:
        return None
    eps = _DUP_PART_EPS
    # What bounds each end. The radius binding strictly beyond the others
    # is a PARTING; else every limit within eps of the boundary binds there
    # (b's end and a's span can coincide: a copy, chord for chord). Spelled
    # out rather than a helper: this runs twice per candidate pair, and on
    # a refused 18,000-chord coil that is half a million times.
    if tp_lo > max(0.0, ts_lo) + eps:
        lim_lo = "part"
    else:
        lim_lo = (("b0",) if lo <= eps else ()) + (
            (span_lo,) if span_lo is not None and lo - ts_lo <= eps else ())
    if tp_hi < min(1.0, ts_hi) - eps:
        lim_hi = "part"
    else:
        lim_hi = (("b1",) if 1.0 - hi <= eps else ()) + (
            (span_hi,) if span_hi is not None and ts_hi - hi <= eps else ())
    xl, yl, zl = p0x + lo * dpx, p0y + lo * dpy, p0z + lo * dpz
    xh, yh, zh = p0x + hi * dpx, p0y + hi * dpy, p0z + hi * dpz
    sep = math.sqrt(max(xl * xl + yl * yl + zl * zl,
                        xh * xh + yh * yh + zh * zh))
    s_lo, s_hi = s0 + lo * ds, s0 + hi * ds
    return (lo, hi, lim_lo, lim_hi, sep,
            0.0 if s_lo < 0.0 else 1.0 if s_lo > 1.0 else s_lo,
            0.0 if s_hi < 0.0 else 1.0 if s_hi > 1.0 else s_hi)


def _dup_scan(cards, wires, live):
    """The pairs of EDGES lying along each other, judged on ``cards`` (deck
    or drawn coordinates, one ``(p1, p2, radius, nseg)`` per wire) for the
    wires ``live`` — the work of :func:`duplicate_wires`, which also runs it
    a second time on the drawn coordinates of the pairs it refuses.

    Returns ``{(e1, e2): record}`` for every refused pair of edge ids (in a
    fixed order, so the drawn re-scan finds the same key; an edge id is
    ``("k", key, ref)``, or ``("w", index)`` for a wire with no key — ``e1 ==
    e2`` for one edge along itself), the record holding the runs found both
    ways round (see :func:`duplicate_wires` for what the caller makes of
    them)."""
    # -- the edges: which deck wires each is, in order, and where along it
    # each wire starts (m). A curve's chords are written in order along it,
    # first to last (build_wire_model_multi), each p1 -> p2.
    eid, order = {}, {}
    for q in live:
        w = wires[q]
        key = w.get("key")
        e = ("k", key, w.get("ref", 0)) if key is not None else ("w", q)
        eid[q] = e
        order.setdefault(e, []).append(q)
    pos, wlen, elen, first, last = {}, {}, {}, {}, {}
    for e, qs in order.items():
        p = 0.0
        for q in qs:
            pos[q] = p
            wlen[q] = math.dist(cards[q][0], cards[q][1])
            p = pos[q] + wlen[q]
        elen[e], first[e], last[e] = p, qs[0], qs[-1]

    # Each wire's two ends: a vertex the user drew (True) or a point where
    # EMStudio cut a curve into chords (False). A hand wire list without the
    # flag: every end is real, as before chords were followed. And the first
    # and last wire NEC-2 SEES of an edge end it, whatever the flag: a chord
    # the deck's six figures make zero-long is not in ``live``, and the cut
    # before it is then where the edge ends (else a curve whose last chord
    # vanished would have nothing to continue into, and could lie along
    # another wire unrefused).
    ee = {}
    for q in live:
        f = wires[q].get("edge_ends", (True, True))
        ee[q] = (f[0] or q == first[eid[q]], f[1] or q == last[eid[q]])

    r_max = max(cards[q][2] for q in live)
    span = max([abs(v) for q in live for p in cards[q][:2] for v in p]
               + [1.0])
    # Each box widened by the largest radius: two wires within ``rho`` (at
    # most r_max) of each other always have overlapping boxes; the relative
    # pad covers rounding in coordinates up to ``span``.
    pad = r_max * (1.0 + 1e-6) + 1e-9 * span
    pairs = _pp_candidates([cards[q] for q in live], pad)

    # -- every stretch of one wire inside another, BOTH ways round (a short
    # wire inside a long one is "inside" seen from the short one, and only
    # the end of a span seen from the long one). A boundary is an END (a
    # vertex the user drew, of either wire), a PART (the radius binds), or
    # CONT (a point where a curve was cut: the run goes on into the next
    # chord of one edge or the other, to be joined below).
    st = []          # [b, a, rho, lo, hi, k_lo, k_hi, sep, s_lo, s_hi]
    for jj, ii in pairs:
        j, i = live[jj], live[ii]
        rho = max(cards[j][2], cards[i][2])
        for b, a in ((i, j), (j, i)):
            hit = _along(cards[b][0], cards[b][1], cards[a][0], cards[a][1],
                         rho * _DUP_INSIDE_FRAC)
            if hit is None:
                continue
            lo, hi, lim_lo, lim_hi, sep, s_lo, s_hi = hit
            eb, ea = ee[b], ee[a]
            kinds = []
            for t, s, lim in ((lo, s_lo, lim_lo), (hi, s_hi, lim_hi)):
                if lim == "part":
                    kinds.append("part")
                    continue
                k = "cont"
                for n in lim:            # at most two names: "b1", "a0"...
                    if (eb if n[0] == "b" else ea)[n[1] == "1"]:
                        k = "end"
                # (One edge meeting ITSELF where it was cut needs no rule of
                # its own: a chord and the next are inside each other's
                # span near their shared point only when the edge turns
                # back by more than 90 degrees there, and then BOTH ways
                # round, the two stretches' cut ends at the same point along
                # the edge both ways — so they are joined below, and a
                # hairpin doubling back from that point is followed to its
                # ends and refused. A smooth curve's chords are in neither
                # span there: nothing to judge. A rule calling that point
                # an end was written first and removed: every verdict of
                # the gate was the same without it — review-round mutation
                # run 1, N02.)
                kinds.append(k)
            st.append([b, a, rho, lo, hi, kinds[0], kinds[1], sep, s_lo,
                       s_hi])

    # -- join CONT boundaries into runs: same pair of edges, the two points
    # within _DUP_JOIN_RADII of the larger radius along BOTH edges.
    parent = list(range(len(st)))

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    matched = [[False, False] for _ in st]
    # Boundaries bucketed by position along both edges, in cells TWICE the
    # largest join distance: a match then lies in the point's own cell or
    # the neighbour on the side of the cell it is in — 2 x 2 cells, not
    # 3 x 3 — so a refused 18,000-chord coil (some 140,000 stretches) is
    # not every boundary against every other.
    buckets = {}
    cell = 2.0 * _DUP_JOIN_RADII * r_max
    get = buckets.get
    for n, (b, a, rho, lo, hi, k_lo, k_hi, _sep, s_lo, s_hi) in \
            enumerate(st):
        for end, (t, s, k) in enumerate(((lo, s_lo, k_lo),
                                         (hi, s_hi, k_hi))):
            if k != "cont":
                continue
            pb, pa = pos[b] + t * wlen[b], pos[a] + s * wlen[a]
            grp = (eid[b], eid[a])
            fb, fa = pb / cell, pa / cell
            ib, ia = int(math.floor(fb)), int(math.floor(fa))
            for db in ((-1, 0) if fb - ib < 0.5 else (0, 1)):
                for da in ((-1, 0) if fa - ia < 0.5 else (0, 1)):
                    for m, m_end, qb, qa in get(
                            (grp, ib + db, ia + da), ()):
                        if m == n:
                            # A stretch shorter than the join distance must
                            # not continue ITSELF (both its ends "joined").
                            continue
                        lim = _DUP_JOIN_RADII * max(rho, st[m][2])
                        if abs(qb - pb) <= lim and abs(qa - pa) <= lim:
                            matched[n][end] = matched[m][m_end] = True
                            parent[root(n)] = root(m)
            buckets.setdefault((grp, ib, ia), []).append((n, end, pb, pa))

    runs = {}
    for n in range(len(st)):
        runs.setdefault(root(n), []).append(n)

    # -- judge each run: it LIES ALONG only if every boundary of every piece
    # is an END or joined to the next piece — a PART anywhere, or a cut that
    # leads nowhere (the curve went on and left), and the two part.
    # A pair's key: its two edges, the one written first in the deck first
    # (an index, not the ids compared: "k" and "w" ids do not order).
    eidx = {}
    for q in live:
        eidx.setdefault(eid[q], len(eidx))
    out = {}
    for members in runs.values():
        ok = True
        for n in members:
            r = st[n]
            if not ((r[5] == "end" or (r[5] == "cont" and matched[n][0]))
                    and (r[6] == "end" or (r[6] == "cont"
                                           and matched[n][1]))):
                ok = False
                break
        if not ok:
            continue
        b0_, a0_ = st[members[0]][0], st[members[0]][1]
        e_in, e_on = eid[b0_], eid[a0_]
        if len(members) == 1:
            # One piece (two straight wires — most pairs, and every pair of
            # a polyline's links): no union to take.
            r = st[members[0]]
            ivals = [(pos[b0_] + r[3] * wlen[b0_],
                      pos[b0_] + r[4] * wlen[b0_])]
            length, rho, sep = ivals[0][1] - ivals[0][0], r[2], r[7]
            exact = (b0_ == first[e_in] and r[3] == 0.0
                     and b0_ == last[e_in] and r[4] == 1.0)
            w_in, w_on = [b0_], [a0_]
        else:
            ivals = sorted((pos[st[n][0]] + st[n][3] * wlen[st[n][0]],
                            pos[st[n][0]] + st[n][4] * wlen[st[n][0]])
                           for n in members)
            # The run's length: the union of its pieces along the edge
            # inside (the pieces overlap where the other edge bends).
            length, cur_lo, cur_hi = 0.0, None, None
            for x_lo, x_hi in ivals:
                if cur_hi is None or x_lo > cur_hi:
                    if cur_hi is not None:
                        length += cur_hi - cur_lo
                    cur_lo, cur_hi = x_lo, x_hi
                elif x_hi > cur_hi:
                    cur_hi = x_hi
            length += cur_hi - cur_lo
            rho = max(st[n][2] for n in members)
            sep = max(st[n][7] for n in members)
            # EXACTLY the whole inside edge, first end to last (the copy
            # test, "however short"; see duplicate_wires): its first wire
            # from t = 0 and its last to t = 1, in this one run.
            exact = (any(st[n][0] == first[e_in] and st[n][3] == 0.0
                         for n in members)
                     and any(st[n][0] == last[e_in] and st[n][4] == 1.0
                             for n in members))
            w_in = sorted({st[n][0] for n in members})
            w_on = sorted({st[n][1] for n in members})
        key = ((e_in, e_on) if eidx[e_in] <= eidx[e_on] else (e_on, e_in))
        rec = out.setdefault(key, {"runs": []})
        rec["runs"].append({
            "in": e_in, "on": e_on, "len_m": length, "rho_m": rho,
            "exact": exact, "sep_m": sep, "lo_pos": ivals[0][0],
            "hi_pos": max(x[1] for x in ivals), "ivals": ivals,
            "wires_in": w_in, "wires_on": w_on})
    # Keep a pair only if it is refused: a run longer than the radius, or a
    # copy — each edge exactly inside the other, end to end, however short.
    refused = {}
    for key, rec in out.items():
        rs = rec["runs"]
        copy = any(r["exact"] and r["in"] == key[0] for r in rs) and any(
            r["exact"] and r["in"] == key[1] for r in rs)
        long_ = [r for r in rs if r["len_m"] > DUP_OVERLAP_MIN_RADII
                 * r["rho_m"] * (1.0 + 1e-9)]
        if copy or long_:
            refused[key] = {"runs": (rs if copy else long_), "copy": copy,
                            "elen": elen, "order": order, "pos": pos,
                            "wlen": wlen}
    return refused


def duplicate_wires(wires):
    """Pairs of EDGES drawn IN THE SAME PLACE, which NEC-2 solves into a
    meaningless answer without an error (see the measurements above): one
    record per refused pair, in deck order —

    ``{wire, on, wires, lo_m, hi_m, len_m, edge_len_m, places, sep_m, rho_m,
    r_sum_m, whole, copy, precision}``: the edge whose deck wire ``wire``
    starts the run lies inside the edge of deck wire ``on``, from ``lo_m``
    to ``hi_m`` (points on its centre line, deck figures), ``len_m`` in all
    (the union of its runs along that edge, ``places`` of them;
    ``edge_len_m`` that edge's length); the centre lines at most ``sep_m``
    apart there; ``rho_m`` the larger radius, ``r_sum_m`` the two added;
    ``wires`` every deck wire of the two edges in a run; ``whole`` the set of
    ``wire`` / ``on`` whose WHOLE edge the runs cover (to within two radii —
    for the words; the verdict's "a copy, however short" uses the exact ends:
    ``copy``); ``precision`` — None, or ``{span_m, step_m}`` when the pair is
    NOT refused as drawn and only the deck's six figures put it there.

    One edge running along ITSELF (a coil whose turns are inside each other)
    is a pair too, ``wire`` and ``on`` on the same edge, ``len_m`` the length
    of that edge lying along another part of it.

    Judged on the GW cards as written (``.6g``), like the other checks, and
    on every engine. Candidate pairs come from the same box sweep as the
    nec2++ check, so a big coil is not every chord against every chord."""
    cards = []
    for w in wires:
        p1, p2 = _deck_xyz(w["p1"]), _deck_xyz(w["p2"])
        cards.append((p1, p2, float("{0:.6g}".format(
            float(w.get("radius") or 0.0))), int(w["nseg"])))
    live = [q for q, c in enumerate(cards) if c[3] >= 1 and c[0] != c[1]]
    if len(live) < 2:
        return []
    if not max(cards[q][2] for q in live) > 0.0:
        # No radius anywhere: no conductor for a centre line to be inside.
        return []
    found = []

    def union(iv):
        # The length a set of (lo, hi) stretches along one edge covers.
        total, c_lo, c_hi = 0.0, None, None
        for x_lo, x_hi in sorted(iv):
            if c_hi is None or x_lo > c_hi:
                total += 0.0 if c_hi is None else c_hi - c_lo
                c_lo, c_hi = x_lo, x_hi
            elif x_hi > c_hi:
                c_hi = x_hi
        return total + (0.0 if c_hi is None else c_hi - c_lo)

    for (e1, e2), rec in _dup_scan(cards, wires, live).items():
        rs, order = rec["runs"], rec["order"]
        elen, pos, wlen = rec["elen"], rec["pos"], rec["wlen"]
        rho = max(r["rho_m"] for r in rs)
        # Covered WHOLE (for the words): the runs along an edge leave less
        # than two radii of it uncovered in all.
        covered = {}
        for r in rs:
            covered.setdefault(r["in"], []).extend(r["ivals"])
        cover = {e: union(iv) for e, iv in covered.items()}
        whole_e = {e for e, c in cover.items()
                   if c >= elen[e] - 2.0 * rho * (1.0 + 1e-9)}
        if e1 == e2:
            # One edge along itself: every point of it in a run, either way
            # round (turn 2 inside turn 1, turn 1 inside turn 2 — the same
            # edge): the union, never more than the edge (review: summed
            # chord pair by chord pair, a 1,884 mm coil said "5191 mm").
            pres_in = pres_on = e1
        else:
            # The way round to name: the edge lying WHOLE inside the other
            # (one way only: "inside"); else the one with more length in
            # runs; a tie (a copy, an overlap) — the later edge inside the
            # earlier, as written in the deck.
            pres_in = max((e1, e2), key=lambda e: (
                e in whole_e and len(whole_e) == 1,
                round(cover.get(e, 0.0), 12), order[e][0]))
            pres_on = e2 if pres_in == e1 else e1
        length = cover[pres_in]
        mine = sorted((r for r in rs if r["in"] == pres_in),
                      key=lambda r: r["lo_pos"])
        lo_pos = mine[0]["lo_pos"]
        hi_pos = mine[0]["hi_pos"] if len(mine) > 1 else max(
            r["hi_pos"] for r in mine)
        wires_in = sorted({q for r in mine for q in r["wires_in"]})
        wires_on = sorted({q for r in mine for q in r["wires_on"]})
        everyone = sorted({q for r in rs
                           for q in r["wires_in"] + r["wires_on"]})
        w_in, w_on = wires_in[0], wires_on[0]
        whole = set()
        if pres_in in whole_e:
            whole.add(w_in)
        if pres_on in whole_e and pres_on != pres_in:
            whole.add(w_on)
        r_in = max(cards[q][2] for q in order[pres_in])
        r_on = max(cards[q][2] for q in order[pres_on])
        found.append({
            "wire": w_in, "on": w_on, "wires": everyone,
            "wires_in": wires_in,
            "lo_m": _edge_point(cards, order[pres_in], pos, wlen, lo_pos),
            "hi_m": _edge_point(cards, order[pres_in], pos, wlen, hi_pos),
            "len_m": length, "edge_len_m": elen[pres_in],
            "places": len(mine),
            # The LARGER separation (a copy turned by a hair is named at its
            # far end, not 0 at the shared one) — but for one edge along
            # itself the nearest of its runs: a coil at 0.5 mm pitch also
            # has each turn inside the turn after next, 0.99998 mm off,
            # which would read "1 mm apart — inside its radius (1 mm)".
            "sep_m": (min if e1 == e2 else max)(r["sep_m"] for r in rs),
            "rho_m": rho, "r_sum_m": r_in + r_on, "whole": whole,
            "copy": rec["copy"], "precision": None,
            "_edges": (e1, e2)})
    # Drawn apart, written together? A pair of DIFFERENT edges is judged
    # once more on the drawn coordinates (their wires only): if it is not
    # refused as drawn, it is the deck's six figures that put the two in one
    # place (review: 1234.5671 m and 3 mm beside it are both written
    # 1234.57) — still refused, the deck being what NEC-2 solves, but not
    # called a copy to delete. Only where the rounding moved a wire by more
    # than _DUP_PRECISION_FRAC of the radius: under that, the drawing can
    # differ from the deck only for a model drawn on a limit to within that
    # fraction, where "a copy" and "drawn apart" are the same thing — and
    # the re-scan of every pair would cost a refused polyline coil (Antenna
    # from Selection's: every link its own edge) one scan per pair of
    # links (measured: 14 s instead of 0.7 s for 5,000 links).
    moved, by_edge = {}, {}
    if found:
        moved = {q: max(abs(c - float(v)) for c, v in zip(
            cards[q][0] + cards[q][1], tuple(wires[q]["p1"])
            + tuple(wires[q]["p2"]))) for q in live}
        for q in live:
            by_edge.setdefault(_wire_edge(wires[q], q), []).append(q)
    for d in found:
        e1, e2 = d.pop("_edges")
        if e1 == e2 or (e1[0] == "k" and e2[0] == "k" and e1[1] == e2[1]):
            continue                          # one edge: no drawing apart
        sub = sorted(by_edge[e1] + by_edge[e2])
        if not max(moved[q] for q in sub) > _DUP_PRECISION_FRAC * d["rho_m"]:
            continue
        drawn = {q: (tuple(map(float, wires[q]["p1"])),
                     tuple(map(float, wires[q]["p2"])), cards[q][2],
                     cards[q][3]) for q in sub}
        if (e1, e2) in _dup_scan(drawn, wires, sub):
            continue
        span_m = max(abs(v) for q in sub for p in cards[q][:2] for v in p)
        d["precision"] = {
            "span_m": span_m,
            # Six significant figures of a coordinate this far out step in
            # 10^(floor(log10 |x|) - 5): 10 mm at 1,234 m, 0.1 mm at 12 m.
            "step_m": 10.0 ** (math.floor(math.log10(span_m)) - 5)
            if span_m > 0.0 else 0.0}
    found.sort(key=lambda d: (min(d["wire"], d["on"]),
                              max(d["wire"], d["on"])))
    return found


def _edge_point(cards, qs, pos, wlen, x):
    """The deck point ``x`` metres along the edge whose wires are ``qs``
    (in order; ``pos`` / ``wlen`` where each starts along it, and its
    length) — for the words' "from ... to ..."."""
    for q in qs:
        if x <= pos[q] + wlen[q] or q == qs[-1]:
            t = 0.0 if wlen[q] == 0.0 else min(1.0, max(
                0.0, (x - pos[q]) / wlen[q]))
            return tuple(cards[q][0][k] + (cards[q][1][k] - cards[q][0][k])
                         * t for k in range(3))
    return cards[qs[0]][0]


def _wire_edge(w, q):
    """The edge id :func:`_dup_scan` gives wire ``w`` (deck index ``q``)."""
    key = w.get("key")
    return ("k", key, w.get("ref", 0)) if key is not None else ("w", q)


def _dup_point(p_m):
    """"(x, y, z) mm" at the deck's six figures, as :func:`_mm_point` — but
    never an exponent: 1,234.57 m is "1234570", not "1.23457e+06" (review),
    and a hair off an axis "0.00001", not "1e-05"."""
    def fig(v):
        v = 0.0 if abs(v) < 1e-9 else v * 1e3
        txt = "{0:.6g}".format(v)
        if "e" not in txt:
            return txt
        if abs(v) >= 1.0:
            return "{0:.0f}".format(float(txt))
        return "{0:.9f}".format(float(txt)).rstrip("0").rstrip(".")
    return "({0}, {1}, {2}) mm".format(*(fig(v) for v in p_m))


def _deck_ranges(idx):
    """Deck wire numbers (1-based) as ranges: "1-20", "3", "1-3, 7"."""
    nums = sorted(q + 1 for q in idx)
    out, start, prev = [], None, None
    for n in nums + [None]:
        if start is not None and n == prev + 1:
            prev = n
            continue
        if start is not None:
            out.append(str(start) if start == prev else
                       "{0}-{1}".format(start, prev))
        start = prev = n
    return ", ".join(out)


def duplicate_message(dups, wires, labels=None, limit=6):
    """The refusal's text for :func:`duplicate_wires`: one line per pair of
    EDGES (a curve copied in place is many deck wires, and one line), both
    by Label, where and how long in mm, and the fix."""
    mm = _mm_words
    pt = _dup_point

    def sep_words(d, own=False):
        # FreeCAD's float noise (1e-17 m) is "on top of each other"; a real
        # offset is named, with the radius it is inside of.
        if d["sep_m"] < 1e-9:
            return ""
        return (", their centre lines {0} mm apart — inside {1} radius "
                "({2} mm)".format(mm(d["sep_m"]),
                                  "its" if own else "the larger",
                                  mm(d["rho_m"])))

    lines = []
    for d in dups:
        a, b = wires[d["wire"]], wires[d["on"]]
        a_name, b_name = _wire_name(a, labels), _wire_name(b, labels)
        same = a.get("key") is not None and a.get("key") == b.get("key")
        if same and a.get("ref", 0) != b.get("ref", 0):
            kind = "twice"
        elif same:
            kind = "self"
        elif d["precision"]:
            kind = "precision"
        elif len(d["whole"]) == 2:
            kind = "copy"
        elif d["whole"]:
            kind = "inside"
        else:
            kind = "overlap"
        # A CURVE (its run over two or more chords): the length is along
        # it, not the straight line between the two points named.
        span = "{0} mm{1}, from {2} to {3}".format(
            mm(d["len_m"]), " along the curve" if len(d["wires_in"]) > 1
            else "", pt(d["lo_m"]), pt(d["hi_m"]))
        if d["places"] > 1 and kind != "self":
            span = "{0} mm in all, in {1} places — the first from {2}".format(
                mm(d["len_m"]), d["places"], pt(d["lo_m"]))
        # The earlier deck edge first, for the kinds that name two edges
        # alike ("'Dipole' Edge1 and 'Dipole copy' Edge1").
        first, second = ((b_name, a_name) if d["on"] < d["wire"]
                         else (a_name, b_name))
        if kind == "twice":
            # The SAME edge yielded twice by the materials: name them, or the
            # fix ("remove it from one") has nowhere to point.
            mats = [w.get("material") for w in (b, a)]
            if mats[0] and mats[0] == mats[1]:
                # One material naming it twice (the whole object AND its
                # Edge1, say): the fix is inside that one material.
                who = "material '{0}' lists it twice".format(mats[0])
                fix = ("Remove one of the two references to it from "
                       "'{0}'.".format(mats[0]))
            else:
                who = ("materials '{0}' and '{1}' both list it".format(*mats)
                       if all(mats) else "two materials list it")
                fix = ("A wire belongs to ONE material: remove it from one "
                       "of them.")
            text = ("{0} is in the model twice: {1}, so it is written as two "
                    "wires in the same place ({2}). {3}".format(
                        a_name, who, span, fix))
        elif kind == "self":
            text = ("{0} of {1} (where EMStudio cut it into straight "
                    "pieces) lie along each other over {2} mm of its {3} mm "
                    "length{4}: the edge runs along itself — for a coil, its "
                    "turns closer together, centre to centre, than the "
                    "wire's radius (measured square to the wire, so a pitch "
                    "of exactly the radius is too close). Re-route it: more "
                    "pitch, or a thinner radius.".format(
                        "Two straight pieces" if len(d["wires"]) == 2 else
                        "Straight pieces", a_name, mm(d["len_m"]),
                        mm(d["edge_len_m"]), sep_words(d, own=True)))
        elif kind == "precision":
            text = ("{0} and {1} are apart as drawn, but {2} m from the "
                    "origin the deck's six significant figures write them "
                    "inside each other's conductor — a coordinate there "
                    "steps in {3} mm — along {4}{5}, and NEC-2 would solve "
                    "them as one wire drawn twice. Move the model nearer "
                    "the origin.".format(
                        first, second, "{0:.0f}".format(
                            d["precision"]["span_m"]),
                        mm(d["precision"]["step_m"]), span, sep_words(d)))
        elif kind == "copy":
            text = ("{0} and {1} lie on top of each other along their whole "
                    "length ({2}){3}: the same wire twice — a copy left in "
                    "place, or a line drawn twice. Delete one of them, or "
                    "remove it from its material.".format(
                        first, second, span, sep_words(d)))
        elif kind == "inside":
            inner, outer = ((a_name, b_name) if d["wire"] in d["whole"]
                            else (b_name, a_name))
            text = ("{0} lies inside {1} along its whole length ({2}){3}: a "
                    "wire within another's conductor. If it is a stray copy, "
                    "delete it; if it is a separate conductor, move it so the "
                    "centre lines are at least {4} mm apart (the two radii "
                    "added: the conductors then touch) — better, several "
                    "radii.".format(inner, outer, span, sep_words(d),
                                    mm(d["r_sum_m"])))
        else:
            text = ("{0} and {1} overlap along {2}{3}: one runs on inside "
                    "the other. If they are meant to join, trim one so they "
                    "meet END to END at a shared vertex — NEC-2 joins wires "
                    "only where their ends meet; if one is a stray copy, "
                    "delete it.".format(first, second, span, sep_words(d)))
        # Deck numbers last, only so the line can be matched to the .nec file.
        ins = [q for q in d["wires"] if _same_edge(wires[q], q, a, d["wire"])]
        ons = [q for q in d["wires"] if q not in ins]
        if kind == "self" or not ons:
            text += " (Deck wires {0}.)".format(_deck_ranges(d["wires"]))
        else:
            lo_, hi_ = sorted((ins, ons), key=min)
            text += " (Deck wires {0} and {1}.)".format(_deck_ranges(lo_),
                                                        _deck_ranges(hi_))
        lines.append(text)
    head = ("NEC-2 cannot solve this model as drawn: wires lie along each "
            "other in the same place, and NEC-2 solves that WITHOUT an error "
            "into a meaningless result (measured at 140 MHz: a dipole drawn "
            "twice reads about 0 - j0.0002 ohm instead of 66.7 - j24.8; a "
            "Yagi whose reflector is drawn twice, a plausible but wrong "
            "17.0 - j37.8 instead of 20.0 - j6.0):")
    shown = lines[:limit]
    more = len(lines) - len(shown)
    tail = ["...and {0} more such place{1}.".format(
        more, "" if more == 1 else "s")] if more > 0 else []
    return "\n".join([head] + ["  * " + ln for ln in shown] + tail)


def _same_edge(w, q, ref_w, ref_q):
    """True when deck wire ``w`` (index ``q``) is on the same edge as
    ``ref_w`` (index ``ref_q``) — :func:`_wire_edge`'s ids compared."""
    return _wire_edge(w, q) == _wire_edge(ref_w, ref_q)


def check_connections(wires, ground_active, labels=None, error=None,
                      engine=None):
    """Raise ``error`` (default :class:`ConnectionModelError`) when the NEC-2
    engine cannot solve the deck these wires make — before it is started.

    ``engine`` is the engine the run will use, as
    :func:`emstudio.solvers.base.nec2_engine` names it. Every engine gets
    nec2c's connection rule (:func:`connection_problems` — nec2++'s conect()
    is the same rule, measured on 459 decks). ``"nec2++"`` also gets its
    INTERSECTION rule (:func:`nec2pp_intersections`), which nec2c does not
    have: the same deck runs under nec2c, so a caller that does not know the
    engine (``None``, every script and gate written before 2026-10-20)
    keeps exactly the old behaviour. Both lists go into ONE message, the
    intersections first (nec2++ stops on them before it connects anything),
    so a user fixes the drawing once rather than meeting the second refusal
    after fixing the first.

    Every engine also gets the refusal of wires drawn IN THE SAME PLACE
    (:func:`duplicate_wires`: an edge listed twice, a copy left on top of
    another, an overlap) — which nec2c and nec2++ both RUN, exit 0, into a
    meaningless answer (2026-10-20). It comes FIRST in the message: deleting
    a stray copy can clear the other lines too, and it is the one problem no
    engine would ever have reported."""
    dups = duplicate_wires(wires)
    problems = connection_problems(wires, ground_active)
    crossings = (nec2pp_intersections(wires) if engine == NEC2PP_ENGINE
                 else [])
    if dups or problems or crossings:
        parts = []
        if dups:
            parts.append(duplicate_message(dups, wires, labels))
        if crossings:
            parts.append(intersection_message(crossings, wires, labels,
                                              ground_active))
        if problems:
            parts.append(connection_message(problems, wires, labels))
        raise (error or ConnectionModelError)("\n\n".join(parts))


# ---------------------------------------------------------------------------
# Wires nec2++ refuses as INTERSECTING — refused before it starts
# ---------------------------------------------------------------------------
#: The name :func:`emstudio.solvers.base.nec2_engine` gives nec2++ — the one
#: engine whose intersection rule :func:`check_connections` adds.
NEC2PP_ENGINE = "nec2++"

#: nec2++ 2.3.4 — the engine EMStudio's one-click Windows install puts there,
#: built unmodified from upstream tag v2.3.4 (tmolteno/necpp, commit 46f7fbd;
#: its source zip is published beside the binary) — checks the GW wires for
#: INTERSECTION before it connects a single segment, and stops the run:
#: ``GEOMETRY DATA ERROR -- WIRE #m (TAG ID #m) INTERSECTS WIRE #n (TAG ID
#: #n)`` on stderr, exit 1. The check is ON by default
#: (``_check_intersections = true`` in c_geometry's constructor) and 2.3.4's
#: command line has no switch for it. MEASURED on the Windows VM (2026-10-19,
#: record build-logs/nec2-connection-2026-10-18/nec2pp/): 113 decks nec2c
#: runs are refused this way — among them a T exactly onto a mast's segment
#: boundary, which nec2c joins as a real junction.
#:
#: Two tests, READ from that source (c_geometry.cpp ``wire()`` and
#: ``geometry_complete()``, nec_wire.h) and transcribed below operation for
#: operation, in the same order — doubles both sides, no fast-math, no FMA in
#: its build — because "within a radius" is decided in the last bits when a
#: model is drawn exactly to it:
#:
#: * ``wire()``, as each GW card is read: the MIDPOINT of the new wire's first
#:   (and last) segment must not lie within an EARLIER wire's radius of that
#:   wire's centre-line segment — unless the new wire's first (last) END is
#:   within that radius of one of the earlier wire's ends (a junction END to
#:   END). This one catches wires that run along each other.
#: * ``geometry_complete()``, at GE: every pair, by the closest approach of
#:   the two infinite centre LINES. Closer than the two radii added, at
#:   parameters inside both wires (each widened at both ends by the OTHER
#:   wire's radius), the pair is cut there — and more than two pieces, i.e.
#:   an END of one on the INTERIOR of the other, or two interiors crossing, is
#:   refused. Two ENDS meeting give two pieces and pass: that is why drawing
#:   the junction point as a vertex of both wires satisfies nec2++ (and nec2c,
#:   which joins segment ends).
#:
#: Exact or useless: a check stricter than nec2++ refuses models Windows
#: users can run today, and a looser one lets nec2++ refuse in deck wire
#: numbers after all. Gated against nec2++'s own verdicts on 1,196 decks
#: measured on the VM (nec2_connection_check: 726 recorded, 437 near-cases,
#: 33 from the review round) — a match on every one, not a proof. The
#: operation ORDER is measured too where it can be: on 14 decks where x1
#: for parametrize(1.0), hypot for Eigen's norm, |x1-x0|^2 for the point
#: test's denominator, >= for > or <= for < gives the OTHER verdict, nec2++
#: sided with the code below every time (review, 2026-10-20). For
#: int_solve's x, z, y sum no such deck was found in 100,000 tries: that
#: one rests on reading the source.
_PP_NO_SOLUTION = (9.0e9, 2.0, 2.0)   # int_solve's "parallel lines" result


def _ieee_div(num, den):
    """``num / den`` as a C++ double divides it: +-inf for a non-zero over
    zero and NaN for zero over zero, where Python raises. nec2++ divides by
    zero on a zero-length wire and then COMPARES the NaN, and a NaN distance
    is not greater than any radius — so a zero-length wire can be
    "intersected" by a wire anywhere in the model (measured on the VM: one
    0.4 m away, refused). That verdict must be reproduced, not trapped by a
    ZeroDivisionError here."""
    if den != 0.0:
        return num / den
    if num != num or num == 0.0:
        return math.nan
    return math.copysign(math.inf, num) * math.copysign(1.0, den)


def _pp_norm(v):
    """Eigen's ``norm()`` of a double 3-vector (nec2++'s nec_3vector is an
    Eigen::Matrix<double, 3, 1>): sqrt((x*x + y*y) + z*z) — its SSE2 sum adds
    the first two as one packet, the third after."""
    return math.sqrt((v[0] * v[0] + v[1] * v[1]) + v[2] * v[2])


def _pp_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _pp_param(x0, x1, s):
    """``nec_wire::parametrize``: x0 + (x1 - x0) * s, per component. At s = 1
    that need not be x1 to the last bit — and nec2++ compares with it."""
    return tuple(x0[k] + (x1[k] - x0[k]) * s for k in range(3))


def _pp_point_den(x0, x1):
    """The denominator of ``nec_wire::intersect(point)``'s projection —
    |x1 - x0|^2 EXPANDED, as nec2++ writes it, so it can come out exactly 0
    (a zero-length wire, or cancellation) where |x1 - x0|^2 would not."""
    a0x, a0y, a0z = x0
    a1x, a1y, a1z = x1
    return (-2.0 * a0x * a1x - 2 * a0y * a1y - 2.0 * a0z * a1z + a0x * a0x
            + a0y * a0y + a0z * a0z + a1x * a1x + a1y * a1y + a1z * a1z)


def _pp_point_hit(x0, x1, radius, p, den):
    """``nec_wire::intersect(point)``: True when ``p`` is within ``radius``
    of the segment x0-x1 (the projection clamped to it), compared as nec2++
    compares — ``not distance > radius``, so a NaN distance (``den`` = 0 and
    a zero numerator) is a hit there too. ``den`` = :func:`_pp_point_den`."""
    a0x, a0y, a0z = x0
    a1x, a1y, a1z = x1
    b0x, b0y, b0z = p
    num = (a1x * b0x + a1y * b0y + a1z * b0z - a0x * a1x - a0x * b0x
           - a0y * a1y - a0y * b0y - a0z * a1z - a0z * b0z + a0x * a0x
           + a0y * a0y + a0z * a0z)
    sa = _ieee_div(num, den)
    if sa < 0:
        sa = 0.0
    if sa > 1.0:
        sa = 1.0
    return not _pp_norm(_pp_sub(_pp_param(x0, x1, sa), p)) > radius


def _pp_int_solve(a0, a1, b0, b1):
    """``nec_wire::int_solve``: (distance, sa, sb) — the closest approach of
    the two infinite LINES and where it falls on each (0..1 spans a wire).
    Parallel lines (its determinant exactly 0) give 9e9 and 2, 2: never an
    intersection, however the wires overlap — :func:`_pp_point_hit` is the
    test that sees those."""
    a0x, a0y, a0z = a0
    b0x, b0y, b0z = b0
    a1x, a1y, a1z = a1
    b1x, b1y, b1z = b1
    a01x = a0x - a1x
    a01y = a0y - a1y
    a01z = a0z - a1z
    b01x = b0x - b1x
    b01y = b0y - b1y
    b01z = b0z - b1z
    moda = a01x * a01x + a01y * a01y + a01z * a01z
    modb = b01x * b01x + b01y * b01y + b01z * b01z
    tmp2 = a01x * b01x + a01y * b01y + a01z * b01z
    den = -4.0 * tmp2 * tmp2 + 4.0 * moda * modb
    if den == 0:
        return _PP_NO_SOLUTION
    tmp3 = (-4.0 * (a0x * a0x + a0y * a0y + a1x * b0x - a0x * (a1x + b0x)
                    + a1y * b0y - a0y * (a1y + b0y) + a01z * (a0z - b0z)) * tmp2
            + 4.0 * moda * ((a0x - b0x) * b01x + (a0y - b0y) * b01y
                            + (a0z - b0z) * b01z))
    sa = _ieee_div(a0x * a01x + a0y * a01y + a0z * a01z - a01x * b0x
                   - a01y * b0y - a01z * b0z - tmp3 * tmp2 / den, moda)
    sb = -(tmp3 / den)
    tx = a0x - b0x + sa * (a1x - a0x) - sb * (b1x - b0x)
    ty = a0y - b0y + sa * (a1y - a0y) - sb * (b1y - b0y)
    tz = a0z - b0z + sa * (a1z - a0z) - sb * (b1z - b0z)
    # pow(t, 2) is t * t in its build (GCC folds it); summed x, z, THEN y.
    return math.sqrt(tx * tx + tz * tz + ty * ty), sa, sb


def _pp_pieces(a, b):
    """``a.intersect(b)`` (``nec_wire``), as geometry_complete() calls it with
    ``a`` the LATER wire: ``(pieces of a, pieces of b, distance, sa, sb)``.
    nec2++ refuses the pair when the pieces add up to more than 2. A wire
    gives 2 pieces when the crossing is in its interior, 1 near an end."""
    (a0, a1, ra), (b0, b1, rb) = a, b
    d, sa, sb = _pp_int_solve(a0, a1, b0, b1)
    # Each wire's span widened by the OTHER's radius: an end that stops just
    # short of the other conductor's centre line still lands on it.
    epsa = _ieee_div(rb, _pp_norm(_pp_sub(a0, a1)))
    epsb = _ieee_div(ra, _pp_norm(_pp_sub(b0, b1)))
    if d > ra + rb:
        return 0, 0, d, sa, sb
    if not (sa >= -epsa and sa <= 1.0 + epsa
            and sb >= -epsb and sb <= 1.0 + epsb):
        return 0, 0, d, sa, sb
    return ((sa > epsa) + (sa < 1.0 - epsa), (sb > epsb) + (sb < 1.0 - epsb),
            d, sa, sb)


def _pp_candidates(cards, pad):
    """Every pair (j, i), j < i, of cards whose bounding boxes — each widened
    by ``pad`` — overlap: the only pairs either test can refuse when ``pad``
    is at least twice the largest radius (see :func:`nec2pp_card_intersections`).
    A sweep along the axis the model spans most, so a 300-wire deck is not
    300 x 300 pair tests (nec2++ itself does all of them, in C++)."""
    import heapq

    if len(cards) < 2:
        return []
    lo = [tuple(min(c[0][k], c[1][k]) - pad for k in range(3)) for c in cards]
    hi = [tuple(max(c[0][k], c[1][k]) + pad for k in range(3)) for c in cards]
    ax = max(range(3), key=lambda k: max(h[k] for h in hi)
             - min(l_[k] for l_ in lo))
    active, pairs = [], []
    for i in sorted(range(len(cards)), key=lambda q: lo[q][ax]):
        while active and active[0][0] < lo[i][ax]:
            heapq.heappop(active)
        (lx, ly, lz), (hx, hy, hz) = lo[i], hi[i]
        # Spelled out, not all(... for k): this loop is the whole cost on a
        # big coil (18,000 chords: 2.7 s with the generator).
        for _h, j in active:
            (mx, my, mz), (nx, ny, nz) = lo[j], hi[j]
            if (lx <= nx and mx <= hx and ly <= ny and my <= hy
                    and lz <= nz and mz <= hz):
                pairs.append((min(i, j), max(i, j)))
        heapq.heappush(active, (hi[i][ax], i))
    return pairs


def nec2pp_card_intersections(cards, tags=None):
    """nec2++ 2.3.4's intersection verdict on a deck's GW cards, as it reads
    them: ``cards`` = ``[(p1, p2, radius, nseg)]`` in deck order, the numbers
    as the deck WRITES them (nec2++ reads the text). ``tags`` = each card's
    tag (default: its position + 1, which is how EMStudio numbers them).

    Returns every pair nec2++ would refuse — not only the first, which is
    the one nec2++ itself reports and stops on — in nec2++'s own order: the
    ``wire()`` midpoint refusals first (by new wire, then earlier wire,
    first segment before last), then ``geometry_complete()``'s pairs (by
    later wire, then earlier). Each is a dict: ``kind`` ("overlap" for a
    midpoint, "tee" for an end on another wire's interior, "cross" for two
    interiors), ``wire`` and ``on`` (card indices: the new / later wire and
    the earlier one), ``at_m`` (the point the words name), ``dist_m`` (centre
    line to centre line there), ``nec2pp`` (the exact message nec2++ prints
    for it), plus per kind: "overlap" ``end`` (1 = first segment, 2 = last);
    "tee" ``tee`` / ``end`` (which wire ENDS there, and which of its ends)
    and ``through`` (the other); "cross" ``s`` ({card index: parameter 0..1
    along it}).

    A GW card with no segments is skipped, as nec2++ skips it."""
    live = [q for q, c in enumerate(cards) if int(c[3]) >= 1]
    # nec2++ numbers wires by m_wires — the cards it kept — in its messages.
    num = {q: k + 1 for k, q in enumerate(live)}
    tag = {q: (tags[q] if tags is not None else q + 1) for q in live}
    w = {q: (tuple(cards[q][0]), tuple(cards[q][1]), float(cards[q][2]))
         for q in live}
    if len(live) < 2:
        return []
    r_max = max(w[q][2] for q in live)
    span = max([abs(v) for q in live for p in w[q][:2] for v in p] + [1.0])
    # Twice the largest radius bounds both tests: a midpoint hit is within
    # one radius of the earlier wire; a pair hit has each closest point within
    # its wire widened by the other's radius, and the two within the radii
    # added — four largest radii in all, two on each box. The relative pad
    # covers rounding in coordinates up to ``span``.
    pad = 2.0 * r_max * (1.0 + 1e-6) + 1e-9 * span
    pairs = {(live[j], live[i]) for j, i in _pp_candidates(
        [w[q] for q in live], pad)}
    den = {q: _pp_point_den(w[q][0], w[q][1]) for q in live}
    # A wire whose projection denominator is EXACTLY 0 is "hit" by any point
    # whose numerator is 0 too (NaN, above) — anywhere in the model, so no
    # box can stand for it: every later wire is tested against it.
    for jj, j in enumerate(live):
        if den[j] == 0.0:
            pairs.update((j, i) for i in live[jj + 1:])

    found = []
    for j, i in sorted(pairs):
        # j: the EARLIER card (already in nec2++'s m_wires); i: the later.
        (j0, j1, rj), (i0, i1, _ri) = w[j], w[i]
        # -- wire(), reading card i: its end-segment midpoints vs wire j.
        # dx is one segment, (end - start) / NS; the midpoints are formed
        # as nec2++ forms them (``start + (dx/2)*delz``, ``end -
        # dx*delz/2``, delz = 1 for an untapered wire — every EMStudio GW).
        n_seg = float(int(cards[i][3]))
        dx = tuple((i1[k] - i0[k]) / n_seg for k in range(3))
        j_start, j_end = _pp_param(j0, j1, 0.0), _pp_param(j0, j1, 1.0)
        for end, tip, mid in (
                (1, i0, tuple(i0[k] + (dx[k] / 2) * 1.0 for k in range(3))),
                (2, i1, tuple(i1[k] - (dx[k] * 1.0) / 2 for k in range(3)))):
            # The END on that side within j's radius of one of j's ends is a
            # junction end to end: nec2++ skips that midpoint (strict <).
            shares = (_pp_norm(_pp_sub(tip, j_start)) < rj
                      or _pp_norm(_pp_sub(tip, j_end)) < rj)
            if not shares and _pp_point_hit(j0, j1, rj, mid, den[j]):
                found.append(((0, num[i], num[j], end), {
                    "kind": "overlap", "wire": i, "on": j, "end": end,
                    "at_m": mid, "dist_m": _seg_dist(mid, j0, j1),
                    "nec2pp": "GEOMETRY DATA ERROR -- {0} SEGMENT MIDPOINT OF "
                              "WIRE #{1} (TAG ID #{2}) INTERSECTS WIRE #{3} "
                              "(TAG ID #{4})".format(
                                  "FIRST" if end == 1 else "LAST", num[i],
                                  tag[i], num[j], tag[j])}))
        # -- geometry_complete(): the pair, called on the LATER wire i.
        p_i, p_j, d, s_i, s_j = _pp_pieces(w[i], w[j])
        if p_i + p_j <= 2:
            continue
        rec = {"wire": i, "on": j,
               "nec2pp": "GEOMETRY DATA ERROR -- WIRE #{0} (TAG ID #{1}) "
                         "INTERSECTS WIRE #{2} (TAG ID #{3})".format(
                             num[j], tag[j], num[i], tag[i])}
        if p_i == 2 and p_j == 2:
            q_i, q_j = _pp_param(i0, i1, s_i), _pp_param(j0, j1, s_j)
            rec.update(kind="cross", s={i: s_i, j: s_j}, dist_m=d,
                       at_m=tuple((q_i[k] + q_j[k]) / 2.0 for k in range(3)))
        else:
            # One wire gives ONE piece: the crossing is at its END, the side
            # of its span its parameter is on (it is within eps of 0 or 1).
            tee, through = (i, j) if p_i == 1 else (j, i)
            end = 2 if (s_i if tee == i else s_j) > 0.5 else 1
            at = w[tee][end - 1]
            rec.update(kind="tee", tee=tee, through=through, end=end,
                       at_m=at, s={through: s_j if through == j else s_i},
                       dist_m=_seg_dist(at, w[through][0], w[through][1]))
        found.append(((1, num[i], num[j], 0), rec))
    found.sort(key=lambda kv: kv[0])
    return [rec for _key, rec in found]


def _seg_dist(p, a0, a1):
    """Plain distance from point ``p`` to the segment a0-a1 — for the words,
    never for a verdict (that is :func:`_pp_point_hit`'s, bit for bit)."""
    d = _pp_sub(a1, a0)
    ll = sum(c * c for c in d)
    t = 0.0 if ll == 0.0 else max(0.0, min(1.0, sum(
        (p[k] - a0[k]) * d[k] for k in range(3)) / ll))
    return math.dist(p, tuple(a0[k] + d[k] * t for k in range(3)))


def nec2pp_intersections(wires):
    """:func:`nec2pp_card_intersections` on a BUILT wire model, judged on the
    GW cards the writer writes from it (six figures, ``.6g`` — the numbers
    nec2++ reads), tags 1..N in wire order. Indices are into ``wires``."""
    return nec2pp_card_intersections([
        (_deck_xyz(w["p1"]), _deck_xyz(w["p2"]),
         float("{0:.6g}".format(float(w.get("radius") or 0.0))),
         int(w["nseg"])) for w in wires])


def _pp_where(wires, q, s, ground_active):
    """Where parameter ``s`` falls along deck wire ``q``: (segment 1..n,
    True when it is within NEC-2's join tolerance of a segment END — where
    nec2c joins an end that lands there, and nec2++ still refuses it — and
    the feed / load words for that segment, as the junction note words
    them)."""
    w = wires[q]
    n = int(w["nseg"])
    pos = min(max(s, 0.0), 1.0) * n
    seg = min(n, int(pos) + 1)
    frac = pos - (seg - 1)
    at_boundary = min(frac, 1.0 - frac) <= NEC_JOIN_FRAC
    on_feed = bool(w.get("fed")) and seg == _feed_segment(w, ground_active)
    on_loads = [ld["label"] for ld in w.get("loads", ())
                if ld.get("seg") == seg]
    return seg, at_boundary, on_feed, on_loads


def intersection_message(crossings, wires, labels=None, ground_active=False,
                         limit=6):
    """The refusal's text for :func:`nec2pp_intersections`' list: every edge
    by its Label, every point in mm, and the fix — one line per pair of
    edges and kind (the first point named, any more counted), nec2++'s
    order, nec2++'s own message last on each line."""
    mm = _mm_words
    pt = _mm_point

    def on_axis(q, dist_m):
        # Within NEC-2's join tolerance of the centre line: "on" it, as far
        # as either engine can tell (FreeCAD's float noise is ~1e-14 m).
        w = wires[q]
        return dist_m <= NEC_JOIN_FRAC * math.dist(w["p1"], w["p2"]) / int(
            w["nseg"])

    def feed_words(q, s, other, axis=True):
        """How to join ``other`` to wire q at parameter s when q's EDGE
        carries a feed or a lumped load: ``(replaces, text)`` — ``replaces``
        True when the text IS the fix (the plain "make that point a vertex,
        two edges" must not be given), False when it is a caution added to
        it; ``(False, "")`` for an edge with neither. ``axis`` False: the
        point is off q's centre line, so the words also say to draw it on.

        Why the plain fix is wrong on such an edge: a port feeds the MIDDLE
        of the edge it names (a straight edge is one deck wire; a curve, the
        chord nearest its middle — or, standing on the ground, its foot
        chord, which the base branch below words) and a load sits there
        too, so splitting the
        edge in two at the junction MOVES the feed or the load to the middle
        of whichever piece names it — the forum shield-wire trap, now on a
        hard stop the user must redraw to clear. Until the review of
        2026-10-20 the caution came only when the point was ON the feed's own
        segment, so a T 250 mm up a centre-fed dipole was told to split it."""
        key = wires[q].get("key")
        pieces = [w for w in wires if key is not None and w.get("key") == key]
        fed = [w for w in pieces or [wires[q]] if w.get("fed")]
        loads = [ld["label"] for w in pieces or [wires[q]]
                 for ld in w.get("loads", ())]
        if not fed and not loads:
            return False, ""
        name = _wire_name(wires[q], labels)
        _seg, at_b, on_feed, on_loads = _pp_where(wires, q, s, ground_active)
        if (on_feed or on_loads) and not at_b:
            # INSIDE the very segment that carries it (the forum case): a
            # feed or a load sits in the middle of a segment, so nothing can
            # join it there at any split — it needs an edge of its own. At
            # that segment's END (at_b) this is not so: the three-edge fix
            # below joins there, with the feed's edge that very segment.
            thing = "the FEED" if on_feed else "the load '{0}'".format(
                on_loads[0])
            return True, (
                " That point is inside the segment of {0} that carries {1}, "
                "which sits in the middle of that segment, where nothing can "
                "join it: give {2} its own short edge and join {3} at one "
                "END of that edge.".format(
                    name, thing, "the feed" if on_feed else "the load",
                    other))
        if fed and _feed_base_end(fed[0], ground_active) is not None:
            # A grounded monopole is fed at its BASE segment: split it and
            # the feed stays at the base — if the port names the piece that
            # stands on the ground. The plain fix holds; say which piece. A
            # load on a fed edge rides the FEED segment (_attach_loads), so
            # it must stay on that piece too.
            return False, (
                " {0} is fed at its base: keep the port{1} on the piece that "
                "stands on the ground, or the feed moves with it.".format(
                    name, "".join(" and the load '{0}'".format(ld)
                                  for ld in loads[:1])))
        thing, rule, holder = (
            ("the FEED", "a port feeds the middle of the edge it names",
             "the port") if fed else
            ("the load '{0}'".format(loads[0]),
             "a load sits in the middle of the edge it names", "the load"))
        # Off the axis the three edges are not enough on their own: NEC-2
        # models a wire as its centre line, so the end must be drawn onto
        # it (the plain fix's off-axis words, kept).
        onto = ("" if axis else " Draw the end of {0} ON {1}'s centre line "
                "there: NEC-2 models a wire as its centre line.".format(
                    other, name))
        return True, (
            " {0} carries {1}, and {2}, so splitting {0} in two at that point "
            "would MOVE it. To join them, draw {0} as THREE edges instead — "
            "a middle one carrying {3}, centred where it is now and ending at "
            "that point, and one each side, all kept in its material — so "
            "the wires meet END to END, which nec2++ and nec2c both join.{4}"
            .format(name, thing, rule, holder, onto))

    def zero_length(q):
        # nec2++'s point test divides by the wire's length squared, written
        # out as nec2++ writes it; on a wire the deck's six figures made
        # ZERO long that is 0/0 for many points — a NaN nec2++ compares as
        # "within its radius" — so it refuses wires nowhere near it (the
        # verdict is right; review, 2026-10-20: the words were not).
        w = wires[q]
        return _pp_point_den(_deck_xyz(w["p1"]), _deck_xyz(w["p2"])) == 0.0

    groups = {}
    for c in crossings:
        names = tuple(sorted((_wire_name(wires[c["wire"]], labels),
                              _wire_name(wires[c["on"]], labels))))
        groups.setdefault((names, c["kind"]), []).append(c)
    lines = []
    for (_names, kind), cs in groups.items():
        c = cs[0]
        same_edge = (wires[c["wire"]].get("key") is not None and
                     wires[c["wire"]].get("key") == wires[c["on"]].get("key"))
        if kind == "tee":
            tee, thr = wires[c["tee"]], wires[c["through"]]
            t_name = _wire_name(tee, labels)
            h_name = _wire_name(thr, labels)
            sum_r = float(tee.get("radius") or 0.0) + float(
                thr.get("radius") or 0.0)
            vertex = tee.get("edge_ends", (True, True))[c["end"] - 1]
            who = ("The end of {0}".format(t_name) if vertex else
                   "A point where EMStudio cut {0} into straight pieces "
                   "(not a vertex you drew)".format(t_name))
            s_thr = c["s"][c["through"]]
            seg, at_b, _f, _l = _pp_where(wires, c["through"], s_thr,
                                          ground_active)
            axis = on_axis(c["through"], c["dist_m"])
            if axis:
                # At a segment END, on the axis, nec2c joins it (a real T):
                # that is why the same drawing solves under nec2c.
                where = ("on its centre line, at one of its segment ends "
                         "(nec2c joins it there as a junction)" if at_b else
                         "on its centre line, inside its segment {0}".format(
                             seg))
            else:
                where = "{0} mm from its centre line, at its segment {1}".format(
                    mm(c["dist_m"]), seg)
            text = ("{0}, at {1}, lands part-way along {2}, {3}, and nec2++ "
                    "refuses a wire that ENDS on another's interior.".format(
                        who, pt(c["at_m"]), h_name, where))
            if same_edge:
                # One edge running into itself (a coil's turns drawn
                # touching): there is no second edge to keep clear of, so no
                # clearance hint below — "keep that end away from itself"
                # contradicted the line (docs review, 2026-10-20).
                text += (" Both are pieces of the same edge, so it runs into "
                         "itself there: re-route it so it does not touch "
                         "itself (more pitch, for a coil), or give it a "
                         "thinner radius.")
            else:
                replaces, fw = feed_words(c["through"], s_thr, t_name, axis)
                if replaces:
                    # The edge carries a feed or a load: splitting it in TWO
                    # would move it, so the plain fix below is not given.
                    text += fw
                elif axis:
                    text += (" To join them, make that point a vertex of {0} "
                             "— draw it as two edges meeting there, both kept "
                             "in its material — so the wires meet END to END, "
                             "which nec2++ and nec2c both join.{1}".format(
                                 h_name, fw))
                else:
                    # Off the axis a vertex alone is not enough: NEC-2 models
                    # a wire as its centre line (the junction note's words).
                    text += (" To join them, draw the end ON {0}'s centre "
                             "line, at a vertex of it (if the point is not a "
                             "vertex yet, draw {0} as two edges meeting "
                             "there, both kept in its material), so the wires "
                             "meet END to END.{1}".format(h_name, fw))
                # A clearance that is ENOUGH, not nec2++'s exact edge: its
                # test is the closest approach of the two infinite LINES,
                # which an end can satisfy from further than the radii added.
                # Measured on the VM (2026-10-20): an end stopping short of
                # the axis along its own direction is refused only within the
                # OTHER wire's radius, one beside the axis within the two
                # radii added; the furthest an end can be and still be
                # refused is sqrt(r_through^2 + (ra + rb)^2) — oblique to the
                # axis, 2.24 mm for two 1 mm wires — which twice the radii
                # added (4 mm there) always clears (the gate checks it, and
                # that half of it would not).
                text += (" (If they are not meant to touch, keep that end "
                         "more than {0} mm — twice the two radii added — "
                         "from {1}.)".format(mm(2.0 * sum_r), h_name))
        elif kind == "cross":
            a, b = wires[c["wire"]], wires[c["on"]]
            a_name, b_name = _wire_name(a, labels), _wire_name(b, labels)
            sum_r = float(a.get("radius") or 0.0) + float(b.get("radius")
                                                         or 0.0)
            gap = ("their centre lines meet there"
                   if on_axis(c["wire"], c["dist_m"]) else
                   "{0} mm apart centre to centre, within the two radii added "
                   "({1} mm)".format(mm(c["dist_m"]), mm(sum_r)))
            if same_edge:
                text = ("Two pieces of {0} (where EMStudio cut it into "
                        "straight pieces) cross near {1}, {2}, and nec2++ "
                        "refuses wires that cross: re-route it so it does not "
                        "touch itself, or give it a thinner radius.".format(
                            a_name, pt(c["at_m"]), gap))
            else:
                text = ("{0} and {1} cross near {2}, {3}, and nec2++ refuses "
                        "wires that cross. If they are meant to join there, "
                        "make that point a vertex of BOTH (draw each as two "
                        "edges meeting there, kept in its material); if not, "
                        "re-route one so their centre lines pass more than "
                        "{4} mm apart.".format(a_name, b_name, pt(c["at_m"]),
                                               gap, mm(sum_r)))
                # The "vertex of BOTH" above splits each in two: for an edge
                # carrying a feed or a load that MOVES it, so its own words
                # follow (both, when both carry one).
                on_ax = on_axis(c["wire"], c["dist_m"])
                text += "".join(
                    feed_words(q, c["s"][q], other, on_ax)[1]
                    for q, other in ((c["wire"], b_name), (c["on"], a_name)))
        elif zero_length(c["on"]):
            # The cause is the TINY edge, not the wire refused: name it, and
            # never print "N mm from its centre line, within its radius" for
            # a point hundreds of mm away (review, 2026-10-20 — the old words
            # said exactly that). Reachable only for an edge shorter than the
            # deck's six figures can write: 1 um at 1 m out, 1 mm at a few
            # hundred metres (the VLF scale).
            new, old = wires[c["wire"]], wires[c["on"]]
            n_name, o_name = _wire_name(new, labels), _wire_name(old, labels)
            text = ("{0} is too short for the deck's six significant figures: "
                    "both its ends are written as {1}, so it is ZERO long in "
                    "the deck, and nec2++'s test against a zero-length wire "
                    "can refuse a wire anywhere in the model — here {2}, "
                    "whose {3} segment's middle is at {4}, {5} mm from it. "
                    "Lengthen {0} so its ends are written apart, or remove "
                    "it.".format(o_name, pt(_deck_xyz(old["p1"])), n_name,
                                 "first" if c["end"] == 1 else "last",
                                 pt(c["at_m"]), mm(c["dist_m"])))
        else:
            new, old = wires[c["wire"]], wires[c["on"]]
            n_name, o_name = _wire_name(new, labels), _wire_name(old, labels)
            r_old = float(old.get("radius") or 0.0)
            text = ("{0} runs inside {1}: the middle of its {2} segment, at "
                    "{3}, is {4} mm from {1}'s centre line, within its radius "
                    "({5} mm) — the conductors overlap there, and nec2++ "
                    "refuses that. Draw them so they meet only END to END and "
                    "part at an angle (the middle of each end segment clear "
                    "of the other conductor), or move them apart.".format(
                        "Part of {0}".format(n_name) if same_edge else n_name,
                        o_name, "first" if c["end"] == 1 else "last",
                        pt(c["at_m"]), mm(c["dist_m"]), mm(r_old)))
        # Distinct POINTS: an object referenced by two materials is written
        # twice, and its copies are not "more such points" (as the junction
        # note counts them).
        points = []
        for x in cs:
            if x["at_m"] not in points:
                points.append(x["at_m"])
        if len(points) > 1:
            text += " ({0} more such point{1} between these two.)".format(
                len(points) - 1, "" if len(points) == 2 else "s")
        # nec2++'s own words last, only so the line can be matched to what
        # nec2++ would have printed (deck wire numbers).
        text += " (nec2++: {0}.)".format(c["nec2pp"])
        lines.append(text)
    # Named by ENGINE, not by platform (review, 2026-10-20): EMStudio's own
    # macOS hint suggests building nec2++, so "nec2c, the Linux and macOS
    # engine" was wrong for some Macs — and this refusal is given only for
    # the nec2++ build EMStudio has measured (base.NEC2PP_MEASURED_BUILDS).
    head = ("nec2++, the NEC-2 engine this run would use, cannot run this "
            "model as drawn: it stops before solving anything on a wire that "
            "ends part-way along another wire, crosses it or runs inside it "
            "(\"GEOMETRY DATA ERROR ... INTERSECTS WIRE\") — even where "
            "nec2c runs it:")
    shown = lines[:limit]
    more = len(lines) - len(shown)
    tail = ["...and {0} more such place{1}.".format(
        more, "" if more == 1 else "s")] if more > 0 else []
    return "\n".join([head] + ["  * " + ln for ln in shown] + tail)


# ---------------------------------------------------------------------------
# Wire ends drawn a hair off the ground plane — written ON it
# ---------------------------------------------------------------------------
def _nec_grounds(z, nec_tol):
    """NEC-2's OWN test for a wire end at height ``z`` (the deck's figures,
    metres) over a ground plane: grounded within ``nec_tol`` = NEC_JOIN_FRAC
    (1/1000) x the wire's own segment length, "below ground" (exit 255) at
    -nec_tol or lower — nec2c's conect(), measured 2026-10-18 (see
    :func:`snap_to_ground`). ONE function for the two places that ask it:
    the ground snap, and where a transmission-line end on an edge standing
    on the ground connects (:func:`_ground_end`) — so a line end can never
    be judged on the ground by one rule and not by the other (review round
    of tl-line-on-fed-edge, 2026-10-25: the line rule judged "on the ground"
    by EMStudio's 1 mm instead, and a 40 m vertical drawn 2 mm up — grounded
    by NEC-2, whose 1/1000 of a 3.64 m segment is 3.6 mm — was taken as
    standing in the air)."""
    return -nec_tol < z <= nec_tol


def _join_index(wires, conn):
    """``(state_of, end_of, at_point)`` for :func:`_join_group`, from a BUILT
    wire model and its :func:`nec_connections` table: ``state_of`` maps a
    wire end (index, 1 or 2) to its segment state (segment index, end) in
    ``conn``, ``end_of`` the reverse (a wire's first and last segment only),
    and ``at_point`` every wire end by the DECK point it is written at."""
    first, last = {}, {}
    for si, (_e1, _e2, wi) in enumerate(conn["segs"]):
        first.setdefault(wi, si)
        last[wi] = si
    state_of, end_of = {}, {}
    for wi in first:
        for end, st in ((1, (first[wi], 1)), (2, (last[wi], 2))):
            state_of[(wi, end)] = st
            end_of[st] = (wi, end)
    at_point = {}
    for wi, w in enumerate(wires):
        for end in (1, 2):
            at_point.setdefault(_deck_xyz(w["p%d" % end]), []).append(
                (wi, end))
    return state_of, end_of, at_point


def _join_group(conn, state_of, end_of, ends):
    """``(group, closed)`` — the JUNCTION the wire ``ends`` (the ends written
    at one deck point) belong to, as NEC-2 makes it: those ends and every
    end nec2c's walk round their junction meets (:func:`_ring_walk` over
    ``conn``, which joins ends within NEC-2's own tolerance — not only at
    the same deck point), each as (wire index, end), or ("boundary", state)
    for another wire's segment boundary; ``closed`` False when a walk does
    not close (a junction nec2c cannot solve). ONE grouping for the ground
    snap (:func:`snap_to_ground`) and the per-edge line note's walk
    (:func:`_stacked_on_ground`), so the note can never call a point a
    single join that NEC-2 joins three ways — review round 3 of
    tl-line-on-fed-edge, 2026-10-26: an arch's two arcs meeting under a
    vertical, one of them ending 2.1e-17 m off the other's deck point, was
    walked as a single join and the note named one of the arch's feet."""
    group, closed = set(ends), True
    for wi, end in ends:
        if (wi, end) not in state_of:
            continue
        verdict, states = _ring_walk(conn, *state_of[(wi, end)])
        closed = closed and verdict == "closed"
        for st in states[1:]:
            # Another wire's segment boundary in the ring: not a base.
            group.add(end_of.get(st, ("boundary", st)))
    return group, closed


def snap_to_ground(wires, ground_active, fed=None):
    """Write a BASE drawn a hair off the ground plane ON it (z = 0) where
    EMStudio and NEC-2 disagree about whether it stands there. Changes
    ``wires`` in place; records each move as ``w["ground_snap"]``, and a base
    it could NOT move as ``w["ground_held"]``; returns the number of bases
    moved. ``fed`` = the indices of fed wires (default: ``w["fed"]``).

    The two disagreements, both MEASURED (nec2c, 2026-10-18):

    * EMStudio calls an end within ``_GROUND_Z_TOL`` (1 mm) of z = 0 "on the
      ground" and feeds a monopole there at its base (:func:`_feed_segment`),
      but NEC-2 grounds an end only within 1/1000 of its own segment length.
      A 1 m quarter-wave whip of 11 segments drawn 0.15 mm up: Zin
      56.9 - j3614 ohm instead of 40.5 + j23.7 — it FLOATS, its feed beside
      the ground, silently. Drawn 0.15 mm under: nec2c exits 255.
    * The reverse, on long segments: a 40 m vertical of 11 segments drawn
      2 mm up is inside NEC-2's 3.6 mm, so NEC-2 grounds it, but 2 mm is
      over 1 mm, so it was fed at its CENTRE: 66.7 - j29.5 ohm instead of
      the base-fed 34.6 - j15.6. Moved only on a FED wire — elsewhere NEC-2
      grounds it anyway and nothing is wrong.

    Judged per JUNCTION — the ends at one deck point and every end nec2c
    joins to them (:func:`nec_connections`, as drawn) — and only at a BASE:
    every end in it a vertex the user drew (never a point where a curve was
    cut into chords, nor another wire's segment boundary), no wire coming
    DOWN to it, and EVERY wire leaving it RISING (far end above it and above
    1/1000 of the wire's length, so its first segment clears NEC-2's
    in-plane test once the base is on the plane). Reviews, 2026-10-18: a
    helix drawn from z = 0 had a chord vertex 0.8-0.9 mm up pulled onto the
    ground (Zin 0.25 + j0.48 -> 0.25 - j4.03 ohm), and a radial leaving a
    whip's base LEVEL was dragged into the plane and the deck — one nec2c
    ran — refused. A base that disagrees but has a wire leaving it level is
    left where it was drawn and recorded as held (a note says so); a
    junction nec2c cannot close is left to :func:`connection_problems`. A
    point at z = 0 (or -0), or one the two rules agree on, is never touched.
    """
    if not ground_active:
        return 0
    if fed is None:
        fed = {i for i, w in enumerate(wires) if w.get("fed")}
    conn = nec_connections(wires, True)
    state_of, end_of, at_point = _join_index(wires, conn)

    def judge(wi, end):
        """(z, rising, kind or None, numbers) for one end of a junction."""
        w = wires[wi]
        a, b = _deck_xyz(w["p1"]), _deck_xyz(w["p2"])
        z, far = (a[2], b[2]) if end == 1 else (b[2], a[2])
        length = math.dist(a, b)
        seg_len = length / max(int(w["nseg"]), 1)
        nec_tol = NEC_JOIN_FRAC * seg_len
        rising = far > z and far > NEC_JOIN_FRAC * length
        # nec2c: z <= -tol is "below ground", z <= tol is grounded. The two
        # kinds cannot meet at one point (|z| <= 1 mm for the first, > 1 mm
        # for the second).
        nec_grounds = _nec_grounds(z, nec_tol)
        kind = None
        if z != 0.0 and abs(z) <= _GROUND_Z_TOL and not nec_grounds:
            kind = "below" if z < 0.0 else "float"
        elif nec_grounds and abs(z) > _GROUND_Z_TOL and wi in fed:
            kind = "nec_grounds"
        return z, far, rising, kind, {"nec_tol_m": nec_tol,
                                      "seg_len_m": seg_len}

    moved, seen = 0, set()
    for p, ends in at_point.items():
        if p[2] == 0.0:
            continue
        group, closed = _join_group(conn, state_of, end_of, ends)
        key = frozenset(group)
        if key in seen or not closed:
            continue
        seen.add(key)
        if any(m[0] == "boundary" or not wires[m[0]].get(
                "edge_ends", (True, True))[m[1] - 1] for m in group):
            continue                     # a chord vertex or a boundary
        judged = {m: judge(*m) for m in group}
        if any(far < z for z, far, _r, _k, _n in judged.values()):
            continue                     # a wire comes down to it
        kinds = [(m, j) for m, j in sorted(judged.items()) if j[3] and j[2]]
        if not kinds:
            continue
        (_m, (_z, _f, _r, kind, why)) = kinds[0]
        level = sorted(m for m, j in judged.items() if not j[2])
        record = dict(why, kind=kind, at_m=p)
        if level:
            # Moving it would lay these along the plane (NEC-2 refuses that)
            # or leave them loose beside it: leave the base as drawn, say so.
            for wi, end in sorted(group):
                wires[wi].setdefault("ground_held", []).append(dict(
                    record, end=end, fed=wi in fed,
                    level=(wi, end) in level))
            continue
        moved += 1
        for wi, end in sorted(group):
            w = wires[wi]
            q = list(w["p%d" % end])
            q[2] = 0.0
            w["p%d" % end] = tuple(q)
            w.setdefault("ground_snap", []).append(dict(
                record, end=end, fed=wi in fed))
    return moved


def ground_snap_report(wires, labels=None):
    """The bases :func:`snap_to_ground` moved — and the ones it held back —
    one dict per base in deck order: ``{at_m (as drawn, deck figures), kind,
    moved, edges, fed_edges, level_edges (names), nec_tol_m, seg_len_m}``."""
    out, index = [], {}
    for w in wires:
        name = _wire_name(w, labels)
        for field, moved in (("ground_snap", True), ("ground_held", False)):
            for s in w.get(field, ()):
                key = (s["at_m"], moved)
                if key not in index:
                    index[key] = len(out)
                    out.append({"at_m": s["at_m"], "kind": s["kind"],
                                "moved": moved, "edges": [], "fed_edges": [],
                                "level_edges": [],
                                "nec_tol_m": s["nec_tol_m"],
                                "seg_len_m": s["seg_len_m"]})
                rec = out[index[key]]
                for lst, cond in (("edges", True), ("fed_edges", s["fed"]),
                                  ("level_edges", s.get("level"))):
                    if cond and name not in rec[lst]:
                        rec[lst].append(name)
    return out


def ground_snap_notes(snaps):
    """Plain-English lines for the results pane, one per moved point."""
    notes = []
    for s in snaps:
        edges = " and ".join(s["edges"])
        fed = " and ".join(s.get("fed_edges") or ())
        at = _mm_point(s["at_m"])
        z_mm = _mm_words(abs(s["at_m"][2]))
        rule = ("1/1000 of its own segment length ({0} mm for this "
                "{1} mm segment)".format(_mm_words(s["nec_tol_m"]),
                                        _mm_words(s["seg_len_m"])))
        if not s.get("moved", True):
            level = " and ".join(s.get("level_edges") or ())
            if s["kind"] == "nec_grounds":
                what = ("NEC-2 grounds it (it grounds an end within {0}), "
                        "while EMStudio feeds {1} at its centre, as a wire "
                        "standing more than 1 mm off the ground".format(
                            rule, fed or edges))
            elif s["kind"] == "below":
                what = ("NEC-2 refuses an end further below the plane than "
                        "{0}".format(rule))
            else:
                what = ("NEC-2 leaves it FLOATING (it grounds an end only "
                        "within {0}){1}".format(
                            rule, ", while EMStudio feeds {0} there as a "
                            "monopole on the ground".format(fed) if fed
                            else ""))
            notes.append(
                "{0}: the base at {1}, drawn {2} mm {3} the ground plane, "
                "was NOT written on the plane, because {4} leave{5} it along "
                "the ground and would then lie in the plane — so as drawn "
                "{6}. Draw the base at z = 0 with every wire rising from it, "
                "or lift the whole junction clear of the ground.".format(
                    edges, at, z_mm, "below" if s["at_m"][2] < 0 else "above",
                    level, "s" if " and " not in level else "", what))
            continue
        if s["kind"] == "nec_grounds":
            notes.append(
                "{0}: the base at {1}, {2} mm above the ground plane, is "
                "written ON it (z = 0) and {3} is fed at its base, as a "
                "monopole standing on the ground: NEC-2 grounds an end within "
                "{4}, so it stands there in NEC-2 anyway, and EMStudio would "
                "otherwise have fed it at its centre (it feeds at the base "
                "only within 1 mm of the ground).".format(
                    edges, at, z_mm, fed or edges, rule))
            continue
        how = ("as a base standing on it, and {0} is fed there as a monopole "
               "on the ground".format(fed) if fed else "as a base standing on "
               "it")
        if s["kind"] == "below":
            text = ("{0}: the base at {1}, drawn {2} mm BELOW the ground "
                    "plane, is written ON it (z = 0), {3}. NEC-2 refuses an "
                    "end further below the plane than {4}, so as drawn nec2c "
                    "would have stopped with an error.".format(
                        edges, at, z_mm, how, rule))
        else:
            text = ("{0}: the base at {1}, drawn {2} mm above the ground "
                    "plane, is written ON it (z = 0), {3}. NEC-2 grounds an "
                    "end only within {4}, so as drawn it would have floated, "
                    "unconnected to the ground, and the results would have "
                    "been for a different antenna.".format(
                        edges, at, z_mm, how, rule))
        notes.append(text)
    return notes


def _edge_key(link_obj, subname):
    return (link_obj.Name, subname)


def _iter_material_edges(analysis, with_polyline_flag=False,
                         with_material=False):
    """Yield (edge_shape, radius_m, key) for every wire edge of every PEC material.

    With ``with_polyline_flag`` a fourth element is yielded: True when the edge
    is one of SEVERAL contributed by the same object, i.e. a POLYLINE link in a
    chain rather than a standalone wire. That distinction decides the segment
    floor — see :func:`build_wire_model_multi`.

    With ``with_material`` the material's Label is appended LAST — for the
    refusal of an edge listed twice (:func:`duplicate_wires`), which must say
    WHICH materials list it, or the user is told "remove it from one of
    them" with nothing to say where to look. Off by default, so every
    caller's tuple unpack keeps its shape.
    """
    for mat in query.get_materials(analysis):
        # ⚠⚠ "Conductor" USED TO BE DROPPED HERE, SILENTLY. material.py offers
        # three categories — "Metal (PEC)", "Dielectric", "Conductor" — and a
        # user who picked Conductor and typed a real sigma got a deck with NO
        # WIRES from that material at all: not a lossless answer, an absent
        # structure, with nothing said. A wrong number is bad; missing geometry
        # that still solves and reports is worse, because it looks like a
        # result. Conductor is now a first-class wire material and its
        # conductivity reaches NEC2 as an LD card (see _ld_cards).
        category = str(mat.Category)
        if not (category.startswith("Metal") or category.startswith("Conductor")):
            continue
        # PEC stays PEC: sigma <= 0 means "no LD card", byte-identical to the
        # decks this project has always written.
        try:
            sigma = float(mat.Conductivity)
        except Exception:
            sigma = 0.0
        if category.startswith("Metal"):
            sigma = 0.0
        radius_m = float(mat.WireRadius.getValueAs("m"))
        tail = (getattr(mat, "Label", mat.Name),) if with_material else ()
        for link_obj, shape, sub in query.resolved_references(mat):
            if shape is None:
                continue
            if sub == "":  # whole object: take all its edges
                edges = kernel.edges(shape)
                poly = len(edges) > 1
                for i, edge in enumerate(edges):
                    key = _edge_key(link_obj, "Edge{0}".format(i + 1))
                    yield ((edge, radius_m, key, poly, sigma)
                           if with_polyline_flag
                           else (edge, radius_m, key, sigma)) + tail
            elif sub.startswith("Edge"):
                yield ((shape, radius_m, _edge_key(link_obj, sub), False, sigma)
                       if with_polyline_flag
                       else (shape, radius_m, _edge_key(link_obj, sub), sigma)
                       ) + tail
            # faces/solids are ignored by the wire backend


def _port_edge_key(port):
    """The (object, subname) key of the edge a port references."""
    for link_obj, shape, sub in query.resolved_references(port):
        if sub.startswith("Edge"):
            return _edge_key(link_obj, sub)
        if sub == "" and shape is not None and len(kernel.edges(shape)) == 1:
            return _edge_key(link_obj, "Edge1")
    # An error is only useful if it says what to DO. This one used to name the
    # symptom and stop, and a real user hit it on a solid coil, had nothing to
    # act on, and reasonably concluded the workbench was broken. Say what is
    # wrong, WHY it is wrong, and the one action that fixes it.
    what = []
    solid_obj = None
    for link_obj, shape, sub in query.resolved_references(port):
        name = getattr(link_obj, "Label", "?")
        if sub:
            what.append("{0}:{1}".format(name, sub))
        else:
            what.append(name)
        # Check the PARENT's shape, not the resolved sub-shape: a port on
        # Face1 resolves to a Face, which has no .Solids, so testing only the
        # sub-shape misses the very case this message exists for.
        parent = getattr(link_obj, "Shape", None)
        if (shape is not None and kernel.solids(shape)) or \
                (parent is not None and kernel.solids(parent)):
            solid_obj = name
    got = ", ".join(what) or "nothing"
    if solid_obj:
        raise WireModelError(
            "port '{0}' is attached to a SOLID ({1}), and NEC2 cannot use a "
            "solid.\n\n"
            "NEC2 is a thin-wire solver: it models a conductor as a centre "
            "line plus a radius, so it needs an EDGE to feed, not a face or a "
            "body.\n\n"
            "FIX: select the solid and use EMStudio -> Tools -> 'Antenna from "
            "Selection'. It measures the conductor's centreline and radius "
            "from the solid, builds the wire, the PEC material and a centre "
            "feed, and leaves you ready to press Run Solver."
            .format(port.Label, solid_obj))
    raise WireModelError(
        "port '{0}' must reference a wire EDGE for the NEC2 backend, but it "
        "references {1}.\n\n"
        "NEC2 models conductors as centre lines, so the feed has to sit on an "
        "edge. Pick the edge in the 3-D VIEW (not in the tree, and not a "
        "face) when you create the port.\n\n"
        "If you started from a solid body, use EMStudio -> Tools -> 'Antenna "
        "from Selection' instead — it derives the wire model for you."
        .format(port.Label, got))


def _tl_edge_keys(tl):
    """The two (object, subname) edge keys a transmission line connects, in
    References order."""
    keys = []
    for link_obj, shape, sub in query.resolved_references(tl):
        if sub.startswith("Edge"):
            keys.append(_edge_key(link_obj, sub))
        elif sub == "" and shape is not None and len(kernel.edges(shape)) == 1:
            keys.append(_edge_key(link_obj, "Edge1"))
    if len(keys) != 2:
        raise WireModelError(
            "transmission line '{0}' must reference exactly two wire edges "
            "(found {1})".format(tl.Label, len(keys)))
    if keys[0] == keys[1]:
        raise WireModelError(
            "transmission line '{0}' connects an edge to itself".format(tl.Label))
    return keys


def _tl_wire_keys(analysis):
    """Every edge key referenced by any transmission line in the analysis."""
    keys = set()
    for tl in query.get_transmission_lines(analysis):
        keys.update(_tl_edge_keys(tl))
    return keys


def _centre_chords(wires):
    """{edge key: index into ``wires`` of the chord carrying that edge's
    centre} — or, on a curve standing on the ground with an excited port,
    its FOOT chord, where :func:`_feed_curves_at_foot` moved the feed and
    the ``center`` mark with it. A straight edge is one wire; a discretized
    curve contributes MANY wires under one key, and a line end (or a load)
    belongs on the chord marked ``center``, not on whichever chord is
    enumerated last — which is what a plain dict assignment would pick. One lookup, shared by the TL
    cards and the loads (:func:`_line_ends`, :func:`_attach_loads`), so the
    two can never choose different chords of one edge."""
    index = {}
    for i, w in enumerate(wires):
        if w["key"] in index and not w.get("center"):
            continue
        index[w["key"]] = i
    return index


def _end_segment(w, at_feed, ground_active):
    """The deck segment a lumped LOAD takes on wire ``w`` (the chord carrying
    its edge's centre) when its edge is NOT a transmission-line end — and a
    line end's segment on an edge carrying an EXCITED port: the FEED segment
    when ``w`` carries an excited port, the one its EX card names
    (:func:`_ex_cards` calls the same :func:`_feed_segment`), else the
    CENTRE segment, (nseg + 1) // 2 — the writer forces such an edge to an
    odd count, so on a straight edge that segment's centre is the edge
    midpoint. A line end on an edge with no excited port follows
    :func:`_line_end_place` instead (the edge's BASE where it stands on the
    ground), and so does a load on such an edge (:func:`_attach_loads`): on
    a line-end edge the load and the line end share one segment, decided
    once, so the two can never be put on different segments of one edge by
    two copies of the rule."""
    return (_feed_segment(w, ground_active) if at_feed
            else (w["nseg"] + 1) // 2)


def _ground_end(w, ground_active):
    """1 or 2: the end of wire ``w`` that STANDS ON the ground plane in
    NEC-2's own terms — an end NEC-2 grounds (:func:`_nec_grounds`: within
    1/1000 of the wire's own segment length, on the deck's figures) with the
    wire RISING from it (its far end above it and above 1/1000 of its
    length — :func:`snap_to_ground`'s own "rising", so a wire lying along
    the plane is not "standing" on it) — or None: free space, a wire clear
    of the ground, or one lying in it.

    WHY NEC-2's rule and not EMStudio's 1 mm (:func:`_feed_base_end`, the
    FEED rule): where a line end connects must follow what NEC-2 will
    actually ground. A base inside 1 mm that NEC-2 would leave floating is
    written ON the plane by the ground snap before this is asked (any wire,
    fed or not); a base above 1 mm but inside NEC-2's own tolerance is
    grounded by NEC-2 whether or not EMStudio moves it — the snap moves it
    only on a FED wire, where the 1 mm feed rule must see it. So judged
    here by NEC-2's rule, the answer is the same with the port ticked,
    unticked or absent, wherever the snap could write the base on the plane.
    (NEC-2's own tolerance is the implementer's reading of the 2026-10-25
    ruling — "a line end on an edge standing on the ground connects at its
    base" — so that "on the ground" means what NEC-2 grounds; those are not
    the owner's words.) The one exception is a base the snap HELD (a wire
    leaves it level; its run note says so), where the two rules disagree.
    Drawn within 1 mm but outside NEC-2's tolerance it floats, so a line end
    there takes the centre while an excited port is still fed at that base
    by the 1 mm feed rule — measured, docs review 2026-10-25: TL 1,1,2,6
    un-ticked, 1,1,2,1 ticked. Drawn over 1 mm up inside NEC-2's tolerance
    it is grounded, so a line end there takes the base while an excited
    port is fed at the centre. A curve's foot held there does the same as
    the straight wire (the owner's ruling of 2026-10-26, "Match the
    straight wire": :func:`_feed_curves_at_foot`). A straight wire can rise
    from one end only; so can each chord of a curve, and
    :func:`_edge_bases` asks it of every chord of one."""
    if not ground_active:
        return None
    a, b = _deck_xyz(w["p1"]), _deck_xyz(w["p2"])
    length = math.dist(a, b)
    nec_tol = NEC_JOIN_FRAC * length / max(int(w["nseg"]), 1)
    for end, z, far in ((1, a[2], b[2]), (2, b[2], a[2])):
        if _nec_grounds(z, nec_tol) and far > z \
                and far > NEC_JOIN_FRAC * length:
            return end
    return None


def _edge_bases(wires, key, ref, ground_active):
    """``[(wire index, base segment)]`` — every place where the ONE edge
    ``key`` (its occurrence ``ref``) stands on the ground: a chord of it
    that :func:`_ground_end` says rises from the plane at an end, where that
    end is a vertex the user DREW (``edge_ends``; never a point where a
    curve was cut into chords — a bowl touching the plane at a cut point
    does not stand on it), with the segment on the ground (1, or the last
    when the wire was drawn down to it). Empty in free space and for an
    edge clear of the ground; one entry for a straight edge standing on the
    ground or a curve with one foot; two for an arch with both feet down.
    Empty, too, for a CLOSED edge — a loop whose two ends meet (a circle,
    with its seam anywhere, the ground included): the owner's ruling of
    2026-10-26, "As v1.14.0" — a closed loop never counts as standing on the
    ground, so it is fed and line-ended exactly as in v1.14.0, whatever its
    seam. (Before that ruling a loop resting on its seam was counted TWICE
    here — its first and last chords both rise from the one seam vertex —
    and refused as an arch: whether a loop built depended on a seam the
    user cannot see. Review round 3 of tl-line-on-fed-edge, 2026-10-26.) A
    loop drawn as SEVERAL open edges is open edges: each one meeting the
    ground at a drawn vertex stands on it there.

    The test of where an edge stands on the ground in NEC-2's terms, and so
    THE line rule's (:func:`_line_end_place`, rule 2). The curve FEED rule
    (:func:`_feed_curves_at_foot`, the owner's ruling of 2026-10-26: "Feed
    it at its foot") asks it too, through :func:`_curve_feet`, on the same
    post-snap figures, so a line end and an excited port on one curve can
    never be put at different feet by two copies of the test — which is
    what the Excited box moving a line between a curve's foot and its
    middle was (engine review, 2026-10-25)."""
    if not ground_active:
        return []
    bases = []
    for j, w in enumerate(wires):
        if w["key"] != key or w.get("ref", 0) != ref:
            continue
        if w.get("closed_edge"):
            return []
        end = _ground_end(w, ground_active)
        if end is not None and w.get("edge_ends", (True, True))[end - 1]:
            bases.append((j, 1 if end == 1 else int(w["nseg"])))
    return bases


def _curve_feet(wires, key, ref, ground_active):
    """``[(wire index, end, nec, feed)]`` — every FOOT of the ONE curved edge
    ``key`` (occurrence ``ref``) for the FEED rule (:func:`_feed_curves_at_
    foot`): a drawn end (``edge_ends``; never a point where the curve was
    cut into chords) whose chord RISES from it (its far end above it and
    above 1/1000 of its length — :func:`_ground_end`'s "rising", so a curve
    lying along the plane has no foot) and that EITHER rule puts on the
    ground: ``nec`` — NEC-2's own grounding test (:func:`_ground_end`, the
    line rule's, through which :func:`_edge_bases` finds the same end) —
    or ``feed`` — EMStudio's 1 mm FEED rule (:func:`_feed_base_end`, the one
    :func:`_feed_segment` and so the EX card read). Empty for a CLOSED edge
    (:func:`_edge_bases`: "As v1.14.0") and without a ground.

    WHY both rules, and not NEC-2's alone (the owner's ruling of 2026-10-26,
    "Match the straight wire"): where the ground snap HOLDS a foot (a wire
    leaves it level, so it is left where it was drawn) the two rules can
    disagree, and the curve then does exactly what a straight vertical
    there does — fed where the 1 mm rule says (:func:`_feed_segment`): at
    its foot within 1 mm, though NEC-2 leaves it floating; at its centre
    over 1 mm, though NEC-2 grounds it. A curve with two feet by either
    rule stands on the ground at both ends — an arch."""
    if not ground_active:
        return []
    feet = []
    for j, w in enumerate(wires):
        if w["key"] != key or w.get("ref", 0) != ref:
            continue
        if w.get("closed_edge"):
            return []
        a, b = _deck_xyz(w["p1"]), _deck_xyz(w["p2"])
        length = math.dist(a, b)
        g_end = _ground_end(w, ground_active)
        f_end = _feed_base_end(w, ground_active)
        for end, z, far in ((1, a[2], b[2]), (2, b[2], a[2])):
            if not w.get("edge_ends", (True, True))[end - 1]:
                continue
            if not (far > z and far > NEC_JOIN_FRAC * length):
                continue
            nec, feed = g_end == end, f_end == end
            if nec or feed:
                feet.append((j, end, nec, feed))
    return feet


def _line_end_place(wires, index, key, fed, ground_active):
    """``(wire index, segment)`` where a transmission-line end on edge
    ``key`` connects — or None when that edge stands on the ground at BOTH
    ends (only a curve can: an arch with both feet down), where there is no
    one base to choose (:func:`_line_ends` refuses it by name). ``index`` is
    :func:`_centre_chords`' map, ``fed`` the indices of the fed wires. The
    rule (the owner's rulings of 2026-10-25 and, for curves, 2026-10-26),
    in this order:

    1. an edge carrying an EXCITED port: that port's FEED segment, the one
       its EX card names (:func:`_end_segment`) — the base of a grounded
       monopole fed at its base, the foot of a curve standing on the ground
       (fed there since 2026-10-26, :func:`_feed_curves_at_foot`), the
       centre of an edge fed at its centre;
    2. an edge STANDING ON THE GROUND (:func:`_edge_bases`, NEC-2's own
       grounding test) with no excited port — a port that is not excited, or
       none: the BASE segment, the one on the ground. So a phasing line to
       the passive vertical of a phased pair (driven only through the line,
       the commonest layout) joins it at its base, as the line to the driven
       one does — with the Excited box ticked, unticked, or no port at all;
    3. any other edge: the CENTRE segment of the chord carrying the edge's
       centre (an LPDA element, an elevated dipole, anything in free space).

    Rules 1 and 2 land on the SAME segment of an edge standing on the
    ground — straight or curved — because a curve's feed is moved to the
    foot :func:`_edge_bases` finds (:func:`_feed_curves_at_foot`), so
    ticking Excited moves no line end there — except at a foot the ground
    snap HELD, on a straight edge and a curve alike (:func:`_ground_end`).
    A CLOSED loop never stands on the ground (:func:`_edge_bases`): a line
    end on one takes rule 1 or 3, as in v1.14.0. The rule is PER EDGE: a
    vertical drawn as two edges, the line on the upper one, takes that
    edge's centre (rule 3: the edge itself does not stand on the ground) —
    measured by the engine review of 2026-10-25, 300 mm up a 500 mm stack;
    end the line on the edge that stands on the ground for its base.

    Rule 2 looks at every chord of the edge, not only the centre one: a
    curve standing on the ground (a helical whip drawn from z = 0) touches
    it with its FIRST or LAST chord, and only a vertex the user drew counts
    as its foot (``edge_ends``; never a point where the curve was cut)."""
    i = index[key]
    if i in fed:
        return i, _end_segment(wires[i], True, ground_active)
    bases = _edge_bases(wires, key, wires[i].get("ref", 0), ground_active)
    if len(bases) > 1:
        return None
    if bases:
        return bases[0]
    return i, _end_segment(wires[i], False, ground_active)


def _feed_curves_at_foot(wires, curve_ends, key_to_index, feed_keys,
                         ground_active, labels=None):
    """Move the feed of every CURVED edge that stands on the ground to its
    FOOT — the owner's ruling of 2026-10-26, "Feed it at its foot": a
    curve standing on the ground (a bent whip, a helical whip drawn from
    z = 0) is fed at its foot chord, against the ground, the same as a
    straight grounded edge is fed at its base. Changes ``wires`` and
    ``key_to_index`` in place; called on the post-snap figures, before the
    feeds are read.

    ``curve_ends``: {edge key: (first, last) wire index} of each OPEN curved
    edge carrying an EXCITED port (the builder fed the chord nearest its
    midpoint, marked ``fed`` and ``center``; a CLOSED loop is never in it —
    "As v1.14.0", :func:`_edge_bases`). Where :func:`_curve_feet` finds ONE
    foot and EMStudio's 1 mm FEED rule (:func:`_feed_base_end`, the one
    :func:`_feed_segment` and so the EX card read) puts it on the plane,
    those marks move to the foot chord: the EX card (:func:`_ex_cards`), a
    line end on the edge (:func:`_line_end_place` rule 1) and a load on it
    (:func:`_attach_loads`, the FEED segment) then all sit on the foot's
    base segment. Wherever NEC-2 grounds that foot too — every foot the
    ground snap could write on the plane — that is the segment a line end
    on the edge takes with the port un-ticked or absent (rule 2), so
    ticking Excited moves no line end there. It does move a load on the
    edge with no line end: to the feed segment, in series with the source
    (base loading, as on a straight monopole), from the chord carrying the
    curve's centre; and a foot drawn over 1 mm up but inside NEC-2's
    tolerance is written on the plane once it is fed (the ground snap
    moves such an end only on a fed wire).
    WHY: the builder fed every curve on its middle chord, which on a
    ground-standing curve is a gap in mid-air — measured on a quarter-arc
    whip (300 mm radius, 3 mm wire radius, perfect ground, nec2c,
    150 MHz): 48.57 - j7.00 ohm fed mid-curve, 23.72 - j3.23 at its foot
    (engine review, 2026-10-25; the fix-2 record's hand deck reproduces the
    foot figure, and a whip bent ever less converges on the straight
    base-fed monopole only when fed at its foot); and a line end moved
    between the foot and the middle with the Excited box (4.66 / 1.81 /
    3.83 ohm at 140 / 150 / 160 MHz on that arc). The middle chord keeps
    the odd segment count the builder gave it (nothing sits on it now).

    A foot the ground snap HELD (a wire leaves it level; its run note says
    so) — the owner's ruling of 2026-10-26, "Match the straight wire": the
    curve does exactly what a straight vertical standing there does. Within
    1 mm of the plane it is fed at its foot (the 1 mm rule), though NEC-2
    leaves that foot floating — the held note then says EMStudio feeds it
    there, as it says of the straight wire; over 1 mm it keeps the
    mid-curve feed, as the straight one is fed at its centre, and the held
    note's "feeds it at its centre" is true. A line end and a load then
    follow the straight wire's rules too, so at such a foot — on a straight
    edge and a curve alike — the Excited box can still move a line end
    (:func:`_ground_end`).

    A curve that leaves the ground almost LEVEL still stands on it: the
    "rising" test is NEC-2's 1/1000 of the chord, the same as for a
    straight wire, so a quarter arc tangent to the plane is fed on a foot
    chord rising a few degrees. NEC-2's thin-wire model is poor so close to
    the plane whichever chord is fed (measured by review round 3, a flat
    coil whose foot chord sits inside its own wire radius of the plane) —
    a known limit of the engine, with the same threshold as straight wires.

    A curve NOT standing on the ground (free space, clear of it, a bowl
    touching the plane only where it was cut into chords, any closed loop)
    has no foot here and keeps its mid-curve feed: those decks are byte for
    byte what they were.

    ⚠ REFUSED (:class:`FeedModelError`), never guessed: a curve with TWO
    feet (an arch standing on the ground at both ends) carrying the excited
    port — no one foot, and feeding it mid-air contradicts the ruling. The
    implementer's default (2026-10-26), not a ruling. The alternative, the
    old mid-arch feed, is more than skipping the raise: the snap's "fed"
    words must still be settled for both end chords (the loop at the end
    of this function), and the gate's arch row changed with it."""
    for key, (first, last) in curve_ends.items():
        i = key_to_index[key]
        feet = _curve_feet(wires, key, wires[i].get("ref", 0), ground_active)
        if len(feet) > 1:
            # The default taken without the owner (2026-10-26): refuse.
            raise FeedModelError(
                "{0} carries the excited port '{1}' and stands on the ground "
                "at BOTH ends. A port on a curve standing on the ground "
                "feeds it at its foot, against the ground, and this curve "
                "has two, so EMStudio will not guess which. To feed it at "
                "one foot, redraw the arch with that foot as a short "
                "straight edge of its own, in place of that end of the "
                "curve, and put the port on it. To feed it at its top, "
                "redraw it with a short straight edge in place of the top "
                "of the curve, and put the port on that.".format(
                    _wire_name(wires[i], labels), feed_keys[key].Label))
        # One foot: fed there when the FEED rule puts it on the plane (a
        # foot NEC-2 alone grounds — held over 1 mm up — is fed mid-curve,
        # as a straight wire there is fed at its centre).
        j = feet[0][0] if feet and feet[0][3] else None
        if j is not None and j != i:
            for k, on in ((i, False), (j, True)):
                wires[k]["fed"] = on
                wires[k]["center"] = on
            key_to_index[key] = j
        # The snap was told BOTH end chords were fed (either could be the
        # foot). Where the feed did not go to a chord's foot, a note on a
        # base held there must not say it is fed THERE ("feeds it there as
        # a monopole on the ground"); "feeds it at its centre" (a held base
        # NEC-2 grounds, kind nec_grounds) is true of the mid-curve feed.
        for k in {first, last}:
            if k == key_to_index[key]:
                continue
            for field in ("ground_snap", "ground_held"):
                for rec in wires[k].get(field, ()):
                    if not (field == "ground_held"
                            and rec.get("kind") == "nec_grounds"):
                        rec["fed"] = False

def _line_ends(analysis, wires, feeds, ground_active, strict=True):
    """``[(tl, ((tag1, seg1), (tag2, seg2)))]`` — where each transmission
    line's two ends land in the deck, in the analysis' order of lines.
    ``feeds`` and ``ground_active`` are the model's
    (:func:`build_wire_model_multi`'s feeds, :func:`_ground_cards`' flag):
    they decide which ends sit on a feed segment, so every caller must pass
    the ones its EX cards use.

    ``strict`` (the TL cards): a line with an end on an edge no material
    covers is refused, by name. ``strict=False`` (the loads, while the wire
    model is BUILT — which is Run Solver's preflight) leaves such a line out
    instead, so it is refused where it always was, when the deck is written.
    Refused at the build, it reached the preflight as a plain WireModelError,
    and in an analysis that also references a solid the preflight offers the
    solid repair for that — which re-points every material and port and
    cannot mend a line (review round, 2026-10-25). A line left out here
    cannot reach a load's notes either: its deck is never written. The same
    goes for an end on a curve standing on the ground at both ends (below).

    THE one place a line end's deck segment is decided: the TL cards are
    formatted from it (:func:`_tl_cards`) and a lumped load is matched
    against it (:func:`_attach_loads`), so a load can only ever be said to
    share a segment with a line when the TL card really names that segment.
    (Before 2026-10-21 each computed the centre segment on its own, and a
    refusal or a note keyed on a copy of the rule could drift from the card —
    design review, tl-end-loads.)

    The rule (:func:`_line_end_place`): on an edge carrying an EXCITED port,
    the FEED segment — the one its EX card names; on an edge STANDING ON THE
    GROUND with no excited port, its BASE segment; on any other edge the
    CENTRE segment of the chord carrying the edge's centre. Until 2026-10-25
    it was the centre segment everywhere, and on a grounded vertical the line
    landed at MID-HEIGHT: a phasing line between base-fed verticals joined
    them halfway up, and nothing said so. Measured with nec2c on a base-fed
    whip joined to a dipole that does not couple to it, the engine's Zin
    missed the circuit with the line at the feed by 2,004 to 7,074 of the
    lumped_load_nec2 gate's tolerances (15 rows: no load, three base loads,
    a far-end load); with the line on the EX segment it matches, at most
    0.13 of one (build-logs/tl-line-on-fed-edge-2026-10-20/). The owner
    ruled (2026-10-25) to move it — and then (the same day) that a line end
    on ANY edge standing on the ground connects at its base, port or no
    port, excited or not: the passive vertical of a phased pair, driven only
    through the line, is fed at its base. On a CURVE standing on the ground
    that held only once its feed moved to its foot too (the owner's ruling
    of 2026-10-26, "Feed it at its foot", :func:`_feed_curves_at_foot`):
    until then an excited curve was fed on its middle chord and its line
    end followed the feed there, so the Excited box moved the line between
    the foot and the middle (engine review, 2026-10-25). Now the box moves
    no line end on an edge standing on the ground, straight or curved —
    except at a base the ground snap HELD (:func:`_ground_end`). Where an
    edge is fed at its CENTRE (a dipole, every LPDA element) or stands clear
    of the ground, nothing moves: those decks are byte for byte what they
    were. The rule is per EDGE (:func:`_line_end_place`).

    ⚠ REFUSED by name (strict): an end on an open CURVE that stands on the
    ground at BOTH ends (an arch with two feet) — no one base to put it on,
    and EMStudio will not guess which foot (the implementer's default, not
    a ruling). (With an excited port on it, the build refuses it first:
    :func:`_feed_curves_at_foot`.) A closed loop is not refused: it never
    stands on the ground (:func:`_edge_bases`)."""
    tls = query.get_transmission_lines(analysis)
    if not tls:
        return []
    index = _centre_chords(wires)
    # By wire INDEX, as _attach_loads and _ex_cards read the feeds: a fed
    # edge's feed wire is the chord _centre_chords maps its key to (the
    # builder marks that chord "center" and feeds it), so the two agree.
    fed = {f["wire"] for f in feeds}
    out = []
    for tl in tls:
        k1, k2 = _tl_edge_keys(tl)
        missing = [k for k in (k1, k2) if k not in index]
        if missing and not strict:
            continue                   # refused by _tl_cards, at the write
        for k in missing:
            raise WireModelError(
                "transmission line '{0}' references edge {1}, which is not "
                "part of any PEC material's wires".format(tl.Label, k))
        places = [_line_end_place(wires, index, k, fed, ground_active)
                  for k in (k1, k2)]
        if None in places and not strict:
            continue                   # refused by _tl_cards, at the write
        for k, place in zip((k1, k2), places):
            if place is None:
                # (An EXCITED port on such an arch is refused before this,
                # at the build — _feed_curves_at_foot — so "put the excited
                # port on this edge" is no longer a way out, and these
                # words stopped offering it on 2026-10-26.)
                raise WireModelError(
                    "transmission line '{0}' ends on {1}, a curve that "
                    "stands on the ground at BOTH ends. A line end on an "
                    "edge standing on the ground connects at its base, and "
                    "this edge has two, so EMStudio will not guess which. "
                    "Redraw the arch with the foot the line belongs on as a "
                    "short straight edge of its own, in place of that end "
                    "of the curve, and end the line on it.".format(
                        tl.Label, _wire_name(wires[index[k]],
                                             _edge_labels(analysis))))
        out.append((tl, tuple((j + 1, seg) for j, seg in places)))
    return out


def _stacked_on_ground(wires, i, ground_active):
    """``[edge wire index, ...]`` — the edges, top down, that wire ``i``'s
    EDGE stands on, ending with one that stands on the ground — or None.

    For :func:`line_end_notes`: the line rule is PER EDGE, so a vertical
    drawn as two edges (a short foot edge and the rest), with the line on
    the upper one, connects at that edge's CENTRE — measured by the engine
    review of 2026-10-25: a 100 mm + 400 mm vertical, the line on its upper
    edge, TL at 300 mm up; Zin 150 MHz 42.28 + j11.52 ohm against 40.00 +
    j16.21 with the line on the foot edge (~5.2 ohm). Said only where it
    can be said EXACTLY: from the edge's LOWER drawn end (strictly lower
    than its other end), down through points where exactly ONE other wire
    end meets — in NEC-2's own junction (:func:`_join_group`, the ground
    snap's grouping: every end nec2c joins there, within its tolerance,
    not only those at the same deck point) — and that wire runs DOWN from
    it, to a wire that stands on the ground at a drawn vertex
    (:func:`_ground_end`) and is not a closed loop (which never stands on
    the ground: :func:`_edge_bases`). A branch (three or more ends, or
    another wire's segment boundary, in the junction), a junction nec2c
    cannot close, a level or rising continuation, or no continuation at
    all ends the walk with None — no note rather than a guessed one.
    (Until review round 3, 2026-10-26, ends were grouped by exact deck
    point: an arch's second arc ending 2.1e-17 m off the first one's
    point, under a vertical, was walked as a single join — a note naming
    one of the arch's two feet.)"""
    if not ground_active:
        return None
    w = wires[i]
    if w.get("closed_edge"):
        return None
    key, ref = w["key"], w.get("ref", 0)
    chords = [j for j, v in enumerate(wires)
              if v["key"] == key and v.get("ref", 0) == ref]
    ends = []
    for j in chords:
        ee = wires[j].get("edge_ends", (True, True))
        for e in (1, 2):
            if ee[e - 1]:
                ends.append((j, e))
    if len(ends) != 2:
        return None
    (ja, ea), (jb, eb) = ends
    za = _deck_xyz(wires[ja]["p%d" % ea])[2]
    zb = _deck_xyz(wires[jb]["p%d" % eb])[2]
    if za == zb:
        return None                      # no LOWER end: not a stacked edge
    came, end = (ja, ea) if za < zb else (jb, eb)
    conn = nec_connections(wires, True)
    state_of, end_of, at = _join_index(wires, conn)
    path, seen = [], {came}
    for _step in range(len(wires)):
        p = _deck_xyz(wires[came]["p%d" % end])
        group, closed = _join_group(conn, state_of, end_of, at.get(p, ()))
        others = [m for m in group if m[0] != came]
        if not closed or len(others) != 1 or others[0][0] == "boundary":
            return None
        j, e = others[0]
        far = 3 - e
        v = wires[j]
        if j in seen or _deck_xyz(v["p%d" % far])[2] >= p[2]:
            return None
        seen.add(j)
        if not path or wires[path[-1]]["key"] != v["key"]:
            path.append(j)
        g = _ground_end(v, ground_active)
        if g == far and v.get("edge_ends", (True, True))[far - 1] \
                and not v.get("closed_edge"):
            return path
        came, end = j, far
    return None


def line_end_notes(wires, line_ends, ground_active, labels=None):
    """Plain-English lines for the results pane: one per transmission-line
    END that connects at the CENTRE of an edge stacked on an edge standing
    on the ground (:func:`_stacked_on_ground`) — the place the per-edge line
    rule surprises (engine review, 2026-10-25, finding 2). ``line_ends`` is
    :func:`_line_ends`' list. Empty everywhere else: a line end on a fed
    edge, on an edge standing on the ground, or on an edge not stacked on
    one gets no note, so every other run's notes are word for word what
    they were."""
    notes = []
    for tl, ends in line_ends:
        for tag, seg in ends:
            i = tag - 1
            w = wires[i]
            if w.get("fed") or seg != (int(w["nseg"]) + 1) // 2 or \
                    _edge_bases(wires, w["key"], w.get("ref", 0),
                                ground_active):
                continue                 # not placed by the centre rule
            chain = _stacked_on_ground(wires, i, ground_active)
            if not chain:
                continue
            t = (seg - 0.5) / float(w["nseg"])
            z_mm = (w["p1"][2] + (w["p2"][2] - w["p1"][2]) * t) * 1e3
            names = [_wire_name(wires[j], labels) for j in chain]
            notes.append(
                "Transmission line '{0}' connects at the CENTRE of {1}, "
                "{2:.4g} mm above the ground: a line end on an edge standing "
                "on the ground connects at its base, but {1} stands on {3}, "
                "not on the ground — the rule is per edge. To connect the "
                "line at the base, end it on {4}, the edge standing on the "
                "ground.".format(tl.Label, _wire_name(w, labels), z_mm,
                                 names[0], names[-1]))
    return notes


def _tl_cards(analysis, wires, feeds, ground_active):
    """Format the ``TL`` cards. Each end where :func:`_line_ends` puts it —
    the feed segment of an edge carrying an excited port, the base segment
    of an edge standing on the ground, else the edge's centre segment —
    decided from the same ``feeds`` and ``ground_active`` the EX cards are
    written with; ``Crossed`` flips the Z0 sign (NEC2's crossed/transposed-
    line convention); LineLength 0 lets NEC2 use the straight-line distance
    between the connection points (so moving an end to the base changes
    that length too)."""
    cards = []
    for tl, ((t1, s1), (t2, s2)) in _line_ends(analysis, wires, feeds,
                                               ground_active):
        z0 = float(tl.Z0.getValueAs("Ohm"))
        if z0 <= 0.0:
            raise WireModelError(
                "transmission line '{0}' needs a positive Z0 (use Crossed for "
                "the transposed line)".format(tl.Label))
        if bool(getattr(tl, "Crossed", False)):
            z0 = -z0
        length_m = float(tl.LineLength.getValueAs("m"))
        cards.append(
            "TL {t1:d},{s1:d},{t2:d},{s2:d},{z0:.6g},{L:.6g},"
            "{y1r:.6g},{y1i:.6g},{y2r:.6g},{y2i:.6g}".format(
                t1=t1, s1=s1, t2=t2, s2=s2, z0=z0, L=length_m,
                y1r=float(getattr(tl, "Y1Real", 0.0)),
                y1i=float(getattr(tl, "Y1Imag", 0.0)),
                y2r=float(getattr(tl, "Y2Real", 0.0)),
                y2i=float(getattr(tl, "Y2Imag", 0.0))))
    return cards


# ---------------------------------------------------------------------------
# Lumped loads — LD 0 (series R-L-C), LD 1 (parallel R-L-C), LD 4 (fixed R+jX)
# ---------------------------------------------------------------------------
# nec2c 1.3.1's handling of LD cards was MEASURED before any of this was
# written (probe decks against the hand-computed circuit impedance,
# 2026-10-18). Three of its behaviours are silent, and each guard below names
# the one it stops:
#   * a segment number past the wire's end: the load is IGNORED, exit code 0;
#   * a parallel load with R = L = C = 0: NO impedance at all, exit code 0;
#   * a negative R: accepted without a word (an active, power-SUPPLYING load).
# Loads on one segment ADD in series (nec2c prints "LOADED TWICE - IMPEDANCES
# ADDED"), which is why a lumped load on a Conductor wire correctly adds to
# that segment's LD 5 conductivity loss, in either card order — WITHIN one
# block of LD cards (a TL card between them drops a block: see _ld_cards).
#
# --- a load on a transmission-line END (2026-10-21) --------------------------
# Refused until 2026-10-21 ("not yet measured"), which refused every
# element-centre load on an LPDA (every LPDA element is a line end). MEASURED
# since, on nec2c 1.3.1 AND nec2++ 2.3.4 (EMStudio's Windows engine) with the
# same decks — build-logs/tl-end-loads-2026-10-20/: an LD load is an
# impedance added to its segment's own term, so it is part of the WIRE; a TL
# end is a network port across the segment's gap, as an EX source is. So
# where a load and a line end share a segment, the line's terminals connect
# across the gap and see the wire's impedance PLUS the load:
#   * away from the feed: the line's terminals see the wire's impedance plus
#     the load. Two lines meeting there (every middle LPDA element) are in
#     PARALLEL across the gap, the load in series with the wire only — so no
#     note may call it "in series with the line";
#   * on the FED segment (an LPDA's fed element: source, line and load on
#     one segment; since 2026-10-25 also a grounded monopole fed at its
#     base with a line on that edge, whose line end now follows the feed —
#     _line_ends; on the BASE of a passive vertical the line feeds, line
#     and load share the base segment with no source there, the case
#     above): the source drives the line and the loaded wire in
#     parallel, and the load is in series with the WIRE branch only — NOT
#     with the source. A 10 pF part there moved an LPDA's Zin by 2.6 ohm at
#     140 MHz, where in series with the source it would add -j114 ohm. The
#     owner ruled (2026-10-20) to solve it by NEC-2's own rule and say so in
#     the run notes (load_notes), with what a series matching part needs.
# Matched, worst case, to 0.35 of the lumped-load gate's tolerance (nec2c)
# on the product's LPDA; the competing rules — load across the line, load
# ignored, load in series with the source — miss by 24 to 7,650 tolerances.

# --- the unit-slip note, one per FIELD (2026-10-20) --------------------------
# Until 2026-10-20 the note looked at the load's WHOLE impedance at mid-band,
# so a slipped value hid behind a sound one: a coil-loss R given as 2.85 with
# no unit (2.85e-06 ohm) beside a real 0.9073 mH coil made the load
# 2.85e-06 + j570.1 ohm and nothing was said — the model silently lost its
# loss (measured on the tutorial's 100 kHz mast, FreeCAD 0.21.2 and 1.1.4).
# And a correctly typed series L-C resonant at mid-band (0 + j0 ohm) was told
# to "check its units". So each value is now judged on its OWN impedance at
# mid-band: |R|, |X|, wL, 1/(wC).
#
# What a slip produces, MEASURED (build-logs/lumped-unit-slip-per-field-
# 2026-10-20/): a number given with no unit FreeCAD reads is taken in
# FreeCAD's INTERNAL unit (mm-kg-s-A). For R, X and L that is 1e-6 of the SI
# unit, for C 1e+6 F — so a number taken in the internal unit INSTEAD OF THE
# SI UNIT moves the element's impedance down by exactly 1e6 (C goes up a
# millionfold, so its reactance goes down by the same factor). That happens
# to a script's ``obj.Resistance = 2.85`` (or ``= "2.85 Ω"`` — FreeCAD does
# not read the Omega symbol — or ``obj.Capacitance = "47 μF"`` with the
# GREEK letter mu, U+03BC, which it does not read before F: 47 internal
# units, 4.7e+07 F; the micro sign µ, U+00B5, and 'uF' it reads, and the
# Greek mu before H too — measured on 0.21.2 and 1.1.4, second review
# round). In the property editor a bare number takes the unit the field
# SHOWS, which depends on FreeCAD's unit system (Preferences > General >
# Units; measured, both review rounds):
#   * Standard (the default) and MKS: a Resistance or Reactance under 1 kohm
#     shows Ohm, filled or empty (a bare 2.85 is 2.85 ohm, right); an empty
#     Inductance shows nH (0.9073 meant as mH lands as 0.9073 nH: the same
#     1e-6), an empty Capacitance pF — so a capacitance meant in uF or nF
#     lands too SMALL, its reactance a million or a thousand times too LARGE,
#     which no tiny-impedance rule can see (a high-impedance rule would cry
#     wolf on every insulator modelled as a few pF);
#   * every other unit system (US customary, Imperial, Building, CNC, FEM…:
#     7 of 9 on 0.21.2, 8 of 10 on 1.1.4; 7 of 10 on 26.3, whose FEM
#     system shows mH, C/mV and Ohm instead) shows the INTERNAL unit
#     (mm^2*kg/(s^3*A^2) for ohms), so a bare number there is what a script
#     makes of it. For R, X and C that is the millionfold slip, and it is
#     caught (any C typed bare lands enormous). For L it is NOT: the internal
#     unit is 1e-6 H, a microhenry, so a coil typed bare in uH is RIGHT, and
#     one typed bare in mH is a x1000 slip, caught only if it lands under
#     0.1 ohm (measured in the real Property view on 0.21.2 under US
#     customary: 2.85 -> 2.85e-06 ohm, 0.9073 -> 9.073e-07 H, 100 -> 1e+08 F);
#   * the Omega symbol, and the Greek mu before F (measured on 0.21.2), are
#     REFUSED, the field keeping its old value (often 0, an absent element)
#     — nothing tiny to see.
# (Editor under Standard measured on FreeCAD 0.21.2/Linux and 1.1.3/Windows;
# the unit systems' display read on 0.21.2 and 1.1.4.) A slip between
# PREFIXES — a bare number typed while the field shows µH but meant in mH,
# or 39 meant as uH typed into an EMPTY Inductance (39 nH) — is a factor of
# 1000, not 1e6, and is caught only when it happens to land under a
# threshold below.
#
# Because the millionfold factor is the same for every kind, the threshold
# is an IMPEDANCE at mid-band, one per role: a threshold T catches a slip of
# anything meant to be under T x 1e6, and cries wolf on anything DELIBERATELY
# under T. A per-kind value threshold (say "L under 1 nH") would flag a real
# 0.5 nH at 5 GHz and miss a slipped 100 pF entirely (it lands at 100 uF, a
# real component's size). Not caught, then, by design: a millionfold slip of
# a value meant to be ABOVE T x 1e6 — in series, an R, C or X (either sign)
# meant above 1 kohm (a 10 pF series capacitor assigned as 10e-12 is 10 uF:
# 2.2 mohm at 7.1 MHz; a Fixed load's X of +2400 ohm assigned as 2400 is
# 2.4 mohm).

#: An element that ADDS in series (every field of a Series R-L-C or a Fixed
#: R + jX load, and the one branch of a Parallel load that has only one) is
#: taken for a slip below this at mid-band — except an inductance, below.
#: It catches a slip of anything meant to be under 1 kohm — loss resistors,
#: a 50 ohm termination, a 600 ohm rhombic one — while a deliberate R, C or
#: X under 1 mohm is rare and kept apart from it: a VLF mast's radiation and
#: loss resistances are milliohms to ohms, and a big DC-block capacitor at HF
#: (1 uF at 14 MHz is 11 mohm) really does add next to nothing, which is
#: what the note says. Kept at the value the whole-load note used, so the
#: documented "1 mOhm" still holds. Report-only (a note), never a refusal.
#: It is a FALSE ALARM (wrong about the units, right that the element adds
#: next to nothing) on a deliberate series element under 1 mohm beside a
#: sound one — the old whole-load rule was silent there, the load as a whole
#: being large: a 10 uF DC block beside a resistor above 16 MHz, a 1 uF one
#: above 160 MHz (10 uF at 30 MHz is 0.53 mohm; second review round).
LOAD_TINY_OHM = 1e-3

#: An INDUCTANCE in series is taken for a slip below this, higher than
#: LOAD_TINY_OHM (first review round, 2026-10-20). A loading coil is where a
#: millionfold slip is likeliest (an empty Inductance shows nH, and coils are
#: meant in uH-mH) and its reactance is often ABOVE 1 kohm: a VLF coil of
#: 15.75 mH at 24 kHz is 2.4 kohm, and slipped to 15.75 nH it is 2.4 mohm,
#: which 1 mohm let through (nec2c, the 100 kHz mast run at 24 kHz: Zin
#: 12.1 - j2816 ohm instead of 12.1 - j440, and no note). 0.1 ohm catches
#: any coil meant under 100 kohm — 1.6 H at 10 kHz. A DELIBERATE series
#: inductance under 0.1 ohm is below about 1.1 nH at 14 MHz (about a
#: millimetre of wire) or 0.66 uH at 24 kHz: nothing one models as a
#: component, and next to nothing beside any antenna's own reactance — so
#: the note's "adds next to nothing" stays true even when it is wrong about
#: the units. ("About a millimetre": the thin-wire rule of thumb, ~1 nH per
#: mm.) Not for R or C, whose deliberate values do go that low (above).
#: And NOT for a Fixed load's positive X (second review round, 2026-10-20):
#: the first round judged it here too, by analogy, but the reason above is
#: the Inductance field's nH — a Reactance is an OHM field, shown in Ohm
#: under the default unit system, where a bare number is ohms; a measured,
#: near-resistive termination (50.2 + j0.05 ohm off a VNA) is an ordinary
#: Fixed load; and the R/X note's fix names a NUMBER, so that false alarm
#: told the user to type '50000 Ohm' — following it moved the mast's Zin
#: from 54.2 - j570 to 54.2 + j49,430 ohm (nec2c, measured). So an X
#: of either sign is judged at LOAD_TINY_OHM, and the price is the blind spot
#: above: a coil modelled as a Fixed X above 1 kohm, assigned bare.
LOAD_TINY_INDUCTIVE_OHM = 0.1

#: A BRANCH of a Parallel R-L-C that has at least one other branch is taken
#: for a slip below this. Its threshold is higher because a parallel branch
#: matters by being LARGE: a trap's or a ferrite choke's loss resistance is
#: Q times its reactance, kilohms, and its slip lands at milliohms — measured,
#: a parallel R given as 5000 with no unit is 0.005 ohm, which the series
#: threshold would pass while it shunts the whole choke; likewise a 30 uH
#: choke at 14 MHz assigned as 30e-6 (2.6 mohm). Anything meant to be under
#: 1 Mohm is caught — and so is a x1000 slip of a branch meant under 1 kohm
#: (a choke's 0.9073 mH typed as 0.9073 while the field shows uH: 0.57 ohm).
#: A deliberate parallel branch under 1 ohm turns the load into a near-short
#: (in series with the wire), which no trap or choke is built to be. It is
#: not a slip in two cases, where the note is a FALSE ALARM about the units
#: (true about the branch): a trap resonant far BELOW the band (its C branch
#: a fraction of an ohm), and a big capacitor with a resistor across it — a
#: DC block with its static bleeder (100 kohm across 47 nF at 7.1 MHz: the
#: C branch is 0.48 ohm). A choice left to the owner: judging only an R
#: branch at 1 ohm, and L and C branches at the series thresholds, ends
#: those false alarms and misses a slipped choke L or trap C meant above
#: 1 kohm (100 kohm for L).
LOAD_TINY_BRANCH_OHM = 1.0

#: FreeCAD's internal unit for each load field, in SI — what a number given
#: with no unit becomes (measured on 0.21.2 and 1.1.4: 2.85 -> 2.85e-06 ohm,
#: 0.9073 -> 9.073e-07 H, 100 -> 1e+08 F). Used only to tell the user which
#: number they most likely gave; lumped_load_nec2 checks it against FreeCAD.
_LOAD_FC_INTERNAL_SI = {"Resistance": 1e-6, "Reactance": 1e-6,
                        "Inductance": 1e-6, "Capacitance": 1e6}

#: The unit the property editor SHOWS a field in under every unit system but
#: Standard and MKS: FreeCAD's internal unit, spelled the way FreeCAD spells
#: it (read on 0.21.2 and 1.1.4; lumped_load_nec2 9b(f3) checks this table
#: against FreeCAD's own display). Quoted in the note so a user who typed a
#: bare number there recognises the field they typed it into — the unit
#: string, not the unit system's name, is what is on their screen (second
#: review round: the R, X and C notes named only a script, which such a user
#: never ran).
_LOAD_FC_INTERNAL_SHOWN = {"Resistance": "mm^2*kg/(s^3*A^2)",
                           "Reactance": "mm^2*kg/(s^3*A^2)",
                           "Inductance": "mm^2*kg/(s^2*A^2)",
                           "Capacitance": "s^4*A^2/(mm^2*kg)"}

#: field -> (SI unit printed, the units to suggest typing).
_LOAD_FIELD_UNITS = {"Resistance": ("ohm", "'Ohm', 'kOhm'"),
                     "Reactance": ("ohm", "'Ohm', 'kOhm'"),
                     "Inductance": ("H", "'nH', 'uH', 'mH'"),
                     "Capacitance": ("F", "'pF', 'nF', 'uF'")}


def load_unit_slips(ld, f_hz):
    """The fields of one load (a :func:`load_report` dict) whose value looks
    like a FreeCAD unit slip, in field order:
    ``[{field, value, unit, ohm, branch, limit, type}]`` — ``ohm`` is that
    element's own impedance magnitude at ``f_hz``, ``branch`` True when it is
    a branch of a Parallel load with at least one other branch (judged
    against :data:`LOAD_TINY_BRANCH_OHM`; else an L against
    :data:`LOAD_TINY_INDUCTIVE_OHM`, anything else — R, C, X of either sign
    — :data:`LOAD_TINY_OHM`), ``type`` the load's type (the note's wording
    for a huge C depends on it). EVERY slipped field is returned, not the
    first: a script that assigns bare numbers slips them all at once.

    A zero value is an ABSENT element (NEC-2's rule), never a slip. With no
    frequency (``f_hz`` None) only R and X, which need none, are judged.
    """
    w = 2.0 * math.pi * float(f_hz) if f_hz else None
    if ld["type"] == "Fixed R + jX":
        fields = (("Resistance", ld["r"]), ("Reactance", ld["x"]))
    else:
        fields = (("Resistance", ld["r"]), ("Inductance", ld["l"]),
                  ("Capacitance", ld["c"]))
    present = [(f, v) for f, v in fields if v != 0.0]
    branch = ld["type"] == "Parallel R-L-C" and len(present) > 1
    out = []
    for field, v in present:
        if field in ("Resistance", "Reactance"):
            ohm = abs(v)
        elif w is None:
            continue                       # L and C need a frequency
        elif field == "Inductance":
            ohm = w * v
        else:
            ohm = 1.0 / (w * v)
        if branch:
            limit = LOAD_TINY_BRANCH_OHM
        elif field == "Inductance":
            # A coil in series: its slip can hide above 1 mohm (a VLF loading
            # coil) — see LOAD_TINY_INDUCTIVE_OHM. A Fixed load's X, of
            # either sign, is NOT judged here: an Ohm field, and a sound
            # measured termination's small positive X was told to type a
            # millionfold-wrong value (second review round).
            limit = LOAD_TINY_INDUCTIVE_OHM
        else:
            limit = LOAD_TINY_OHM
        # A NaN would compare False and pass as "fine" — but _load_spec
        # refuses non-finite values before any load reaches a report.
        if ohm < limit:
            out.append({"field": field, "value": v,
                        "unit": _LOAD_FIELD_UNITS[field][0], "ohm": ohm,
                        "branch": branch, "limit": limit,
                        "type": ld["type"]})
    return out


def _unit_slip_note(label, slip, f_hz):
    """The note for one slipped field: what it is, why it changes nothing (or
    shorts the load), the number the user most likely gave, what to type."""
    field, v, unit = slip["field"], slip["value"], slip["unit"]
    given = v / _LOAD_FC_INTERNAL_SI[field]
    if field == "Resistance":
        what = "only {0:.4g} ohm".format(v)
    elif field == "Reactance":
        what = "{0:.4g} ohm".format(v)     # signed: "only -4e-05" misreads
    else:
        what = "{0:.4g} {1}, only {2:.3g} ohm{3} at {4:.6g} MHz".format(
            v, unit, slip["ohm"],
            " of reactance" if field == "Capacitance" else "", f_hz / 1e6)
    if slip["branch"]:
        effect = ("and a parallel branch that small shunts the rest of the "
                  "load")
    elif field == "Capacitance" and slip["type"] == "Series R-L-C":
        # NEC-2's SERIES C = 0 is NO capacitor (a short), so a huge C is the
        # same thing.
        effect = ("and a capacitor that large is a short, the same as none "
                  "(C = 0)")
    elif field == "Capacitance":
        # A Parallel load whose ONLY branch is C (a lone branch is judged as
        # series). There "C = 0" means the branch is ABSENT — an open, and
        # with no other branch the writer refuses the load — so the series
        # wording would be false (review round): say what it does instead.
        effect = ("and a capacitor that large is a short, so the load adds "
                  "nothing")
    else:
        effect = "which adds next to nothing in series"
    # The number the user most likely gave, at 9 significant figures — the
    # LD card's own precision (_lumped_ld_card). At 6, a script's 2.854321
    # came back as '2.85432' in both the quoted script line and the fix,
    # matching neither what they wrote nor what they meant (second review
    # round).
    g = "{0:.9g}".format(given)
    how = "a script's obj.{0} = {1}".format(field, g)
    if field in ("Resistance", "Reactance"):
        # Both routes are SCRIPT assignments: the property editor refuses the
        # Omega symbol outright (keeps the old value), so "or of '2.85 Ω'" on
        # its own read as if typing it there did this (review round).
        how += (" or = '{0} Ω' (FreeCAD does not read the Omega "
                "symbol)".format(g))
        # Ohms is the only unit a resistance is meant in, so the fix can be
        # given whole: the number they gave, with the unit spelled out. The
        # kOhm form is spelled out too, scaled — a bare "(or 'kOhm')" after
        # '5000 Ohm' read as '5000 kOhm', a x1000 slip the other way (review
        # round) — and offered only where kilohms are the natural unit.
        fix = "'{0} Ohm'".format(g)
        if abs(given) >= 1e3:
            fix += " (or '{0:.9g} kOhm')".format(given / 1e3)
    else:
        fix = _LOAD_FIELD_UNITS[field][1]
    if field == "Capacitance":
        # The Greek small letter mu (U+03BC) before F is silently DROPPED in
        # a script: '47 μF' is 47 internal units, 4.7e+07 F — the same huge C
        # as a bare 47 — while the micro sign µ (U+00B5) and 'uF' are read
        # (measured on 0.21.2 and 1.1.4, second review round; the same mu
        # before H IS read). The two characters look alike, so the route is
        # named: a user whose script says '47 μF' would not recognise
        # "obj.Capacitance = 47" as their line.
        how += (" or = '{0} μF' (the Greek letter mu, which FreeCAD "
                "does not read before F)".format(g))
    if field == "Inductance":
        # The property editor's own route to the same 1e-6: an EMPTY
        # Inductance field shows nH under the default unit system, and a
        # bare number takes the unit shown (measured: FreeCAD 0.21.2 on
        # Linux, 1.1.3 on Windows). Said as a condition ("while the field
        # shows nH"), so it stays true under any unit system.
        how += (", or of {0:.9g} typed into the property editor while the "
                "field shows nH ({1} while it shows the internal unit, "
                "{2})".format(v / 1e-9, g, _LOAD_FC_INTERNAL_SHOWN[field]))
    else:
        # Under any unit system but Standard and MKS the editor shows the
        # INTERNAL unit, and a bare number typed there is exactly a script's
        # slip (measured in the real Property view on 0.21.2 under US
        # customary, second review round). The unit string is what that
        # user sees on screen, so it is quoted as FreeCAD spells it.
        how += (", or of {0} typed into the property editor while the "
                "field shows the internal unit, {1}".format(
                    g, _LOAD_FC_INTERNAL_SHOWN[field]))
    return ("Load '{0}': its {1} is {2}, {3} — check its units. That is "
            "{4} of FreeCAD's internal unit ({5:g} {6}), what it makes "
            "of {7}. Type the unit: {8}.".format(
                label, field, what, effect, g,
                _LOAD_FC_INTERNAL_SI[field], unit, how, fix))


def _load_where(load):
    """"'Label' Edge2" — the load's edge in the user's names, for messages."""
    for link_obj, _shape, sub in query.resolved_references(load):
        return "'{0}' {1}".format(getattr(link_obj, "Label", "?"),
                                  sub or "(whole object)")
    return "nothing"


def _load_edge_name(load):
    """"Label:EdgeN" — the load's edge as the per-load read-out names it
    (its ``edge`` field; fix load-current-power, 2026-10-25). A whole
    single-edge object is its Edge1, as :func:`_load_edge_key` reads it.
    Only called after that key resolved, so the reference is one edge."""
    for link_obj, _shape, sub in query.resolved_references(load):
        return "{0}:{1}".format(getattr(link_obj, "Label", "?"),
                                sub or "Edge1")
    return ""


def _load_edge_key(load):
    """The (object, subname) key of the ONE wire edge a load references."""
    refs = list(query.resolved_references(load))
    if not refs:
        raise LoadModelError(
            "load '{0}' references nothing. Select ONE wire EDGE in the 3-D "
            "view, then create the load; it sits at that edge's centre."
            .format(load.Label))
    if len(refs) > 1:
        raise LoadModelError(
            "load '{0}' references {1} sub-elements, but a lumped load sits "
            "at ONE point: it needs exactly one wire edge. Make one load per "
            "point.".format(load.Label, len(refs)))
    link_obj, shape, sub = refs[0]
    if sub.startswith("Edge"):
        return _edge_key(link_obj, sub)
    if sub == "" and shape is not None and len(kernel.edges(shape)) == 1:
        return _edge_key(link_obj, "Edge1")
    name = getattr(link_obj, "Label", "?")
    if sub.startswith("Vertex"):
        # A vertex is the natural thing to click, so it gets its own answer.
        raise LoadModelError(
            "load '{0}' is on a VERTEX ({1}:{2}). NEC-2 puts a load on a wire "
            "SEGMENT, not on the junction between two — and at a vertex "
            "where three wires meet there is no telling which wire is "
            "meant.\n\n"
            "FIX: pick the EDGE the load belongs on; it sits at that edge's "
            "centre. To place it part-way along a long wire, draw the wire "
            "with a short edge at that spot (a choke or a coil has a real "
            "length — that edge can be it).".format(load.Label, name, sub))
    what = "{0}:{1}".format(name, sub) if sub else (
        "the whole of '{0}' ({1} edges)".format(
            name, len(kernel.edges(shape)) if shape is not None else 0))
    raise LoadModelError(
        "load '{0}' must reference ONE wire EDGE for NEC-2, but it references "
        "{1}.\n\n"
        "Pick the edge in the 3-D VIEW (not a face, and not a whole "
        "multi-edge object); the load sits at that edge's centre."
        .format(load.Label, what))


def _load_spec(load):
    """The validated values of one load, as a dict, or a WireModelError that
    says which value is wrong and why."""
    from emstudio.objects import load_circuit as load_mod

    lt, r, l, c, x = load_mod.load_values(load)
    if lt not in load_mod.NEC_LD_TYPE:
        raise LoadModelError("load '{0}' has an unknown LoadType {1!r}".format(
            load.Label, lt))
    if not all(math.isfinite(v) for v in (r, l, c, x)):
        raise LoadModelError(
            "load '{0}' has a non-finite value (R {1!r}, L {2!r}, C {3!r}, "
            "X {4!r})".format(load.Label, r, l, c, x))
    if r < 0.0 or l < 0.0 or c < 0.0:
        raise LoadModelError(
            "load '{0}' has a NEGATIVE resistance, inductance or capacitance "
            "(R {1:g} ohm, L {2:g} H, C {3:g} F). That is an ACTIVE element — "
            "it supplies power — and nec2c accepts it without a word. A "
            "capacitive reactance is a positive C (or a negative X on a Fixed "
            "R + jX load).".format(load.Label, r, l, c))
    if lt == "Fixed R + jX":
        if l != 0.0 or c != 0.0:
            raise LoadModelError(
                "load '{0}' is Fixed R + jX, which uses only Resistance and "
                "Reactance — but its Inductance/Capacitance are set and would "
                "be IGNORED. Set them to 0, or choose Series/Parallel R-L-C."
                .format(load.Label))
        if r == 0.0 and x == 0.0:
            raise LoadModelError(
                "load '{0}' is 0 + j0 ohm, which changes nothing. Set its "
                "Resistance and/or Reactance.".format(load.Label))
    else:
        if x != 0.0:
            raise LoadModelError(
                "load '{0}' is {1}, which does not use Reactance — but "
                "Reactance is set ({2:g} ohm) and would be IGNORED. Set it to "
                "0, or choose Fixed R + jX.".format(load.Label, lt, x))
        if r == 0.0 and l == 0.0 and c == 0.0:
            if lt == "Series R-L-C":
                why = ("a series load with every element absent is a short "
                       "circuit — it changes nothing")
            else:
                why = ("a parallel load with every branch absent is an open "
                       "circuit, and nec2c then returns NO impedance at all "
                       "while reporting success")
            raise LoadModelError(
                "load '{0}' has R, L and C all 0: {1}. Set its values (0 "
                "means 'element absent', NEC-2's convention).".format(
                    load.Label, why))
    return {"label": load.Label, "type": lt,
            "ld": load_mod.NEC_LD_TYPE[lt], "r": r, "l": l, "c": c, "x": x}


def _load_specs(analysis):
    """{edge key: spec} for every load in the analysis, validated."""
    out = {}
    for ld in query.get_loads(analysis):
        key = _load_edge_key(ld)
        spec = _load_spec(ld)
        spec["where"] = _load_where(ld)
        # The document object's Name (unique, never edited by the user) and
        # its edge, for the per-load read-out (result.load_power): a Label
        # can repeat, and the read-out's rows and CSV must still be told
        # apart. Not on the LD card — the deck is unchanged.
        spec["name"] = ld.Name
        spec["edge"] = _load_edge_name(ld)
        if key in out:
            raise LoadModelError(
                "loads '{0}' and '{1}' are on the same edge, so both would land "
                "on its centre segment (NEC-2 would add them in series). "
                "Combine them into one load, or draw a separate edge for "
                "each.".format(out[key]["label"], spec["label"]))
        out[key] = spec
    return out


def _attach_loads(wires, feeds, specs, edge_mids, ground_active,
                  line_ends=()):
    """Map each load to (tag, segment) and hang it on its wire as w["loads"].

    Re-derived from the wire model on every write, never stored, so it always
    describes the GW cards actually written. The load's edge was forced to an
    odd segment count (it is in ``needs_center``), so on a STRAIGHT edge its
    centre segment sits on the edge midpoint at ANY segment count — a
    re-segmented deck cannot move the load. ⚠ A CURVED edge is chords, and the
    load rides the chord nearest the midpoint (on a curve standing on the
    ground that carries the excited port, the FEED segment at its foot —
    below): with an even chord count the
    midpoint is a chord END, so the load sits half a chord (<= lambda/20) off
    it, and which side can change with the sweep (measured by review,
    2026-10-18). The run notes print that offset. On an edge that also carries
    an excited port the load goes on
    the FEED segment instead, in series with the source: that is what a load
    on a feed edge means (a base-loading coil), and on a grounded monopole the
    feed is the base segment, not the centre.

    ``line_ends`` is :func:`_line_ends`' list. A load on an edge that is a
    line END takes that line end's own (tag, segment), read from this list —
    never re-derived — so on a line-end edge the two always share one
    segment: the feed segment of a fed edge (an LPDA's fed element, a
    grounded monopole fed at its base), the BASE segment of an edge standing
    on the ground with no excited port (since 2026-10-25: the passive
    vertical of a phased pair — its line and a load on it at the base, so
    the line drives the vertical through the load, a base-loading coil;
    ``at_base`` marks it for the run note), the centre elsewhere (every
    other LPDA element). A load on any other edge keeps the rule above.
    Such a load gets ``lines`` = [(line Label, end 1 or 2)] for the run
    notes (load_notes): NEC-2 puts it in series with the WIRE there, and on
    the FEED segment that means it is NOT in series with the source (see
    "a load on a transmission-line END" at the head of the lumped-loads
    section, where it was measured). Before 2026-10-25 a grounded monopole's
    line landed at mid-height and a base load on a fed one was in series
    with the source; the lumped_load_nec2 gate pinned that, and pins the
    move now. Still matched by SEGMENT, from the line ends' own list, so a
    note can only name a line the TL card really puts there.
    """
    if not specs:
        return
    # The SAME lookup the TL cards use (_centre_chords): a discretized curve
    # contributes many wires under one key, and the load belongs on the chord
    # carrying the centre — the chord a line on that edge attaches to.
    index = _centre_chords(wires)
    fed = {f["wire"] for f in feeds}
    # (tag, seg) -> [(line Label, end)], from the one rule the TL cards are
    # written by — never re-derived here (it would drift from the card).
    at_line = {}
    # edge key -> (tag, seg) of the line end on it — every line end on one
    # edge is placed by the one rule (_line_end_place), so the first is it.
    end_of_key = {}
    for tl, ends in line_ends:
        for end, ts in enumerate(ends, 1):
            at_line.setdefault(ts, []).append((tl.Label, end))
            end_of_key.setdefault(wires[ts[0] - 1]["key"], ts)
    for key, spec in specs.items():
        if key not in index:
            raise LoadModelError(
                "load '{0}' is on {1}, which is not part of any PEC or "
                "Conductor material's wires — NEC-2 has no wire there to "
                "load. Give that edge a material, or move the load."
                .format(spec["label"], spec["where"]))
        i = index[key]
        at_feed = i in fed
        at_base = False
        if key in end_of_key:
            # A line END: the load takes the line end's own segment (the
            # line ends' rule — the feed, the base on the ground, or the
            # centre), so the two never part on one edge. The chord can
            # differ from the centre one: a curve standing on the ground
            # carries its line end on the chord at its FOOT.
            tag, seg = end_of_key[key]
            i = tag - 1
            ge = _ground_end(wires[i], ground_active)
            at_base = (not at_feed and ge is not None
                       and seg == (1 if ge == 1 else int(wires[i]["nseg"])))
        else:
            seg = _end_segment(wires[i], at_feed, ground_active)
        w = wires[i]
        # ⚠ nec2c IGNORES a segment past the wire's end, silently. The rules
        # above cannot produce one; this states that they did not.
        if not 1 <= seg <= int(w["nseg"]):
            raise LoadModelError(
                "internal: load '{0}' mapped to segment {1} of a {2}-segment "
                "wire".format(spec["label"], seg, w["nseg"]))
        t = (seg - 0.5) / float(w["nseg"])
        at = tuple(w["p1"][k] + (w["p2"][k] - w["p1"][k]) * t for k in range(3))
        # n_excited: the fed-line-end note's remedy (adding a series part's
        # impedance to Zin) is exact only with ONE excited port — with more,
        # the part changes its source's current and, through the coupling,
        # every port's active impedance (review round, 2026-10-25).
        spec = dict(spec, tag=i + 1, seg=seg, at_feed=at_feed,
                    at_base=at_base, at_m=at,
                    edge_mid_m=edge_mids.get(key),
                    seg_len_m=math.dist(w["p1"], w["p2"]) / int(w["nseg"]),
                    lines=list(at_line.get((i + 1, seg), ())),
                    n_excited=len(feeds))
        w.setdefault("loads", []).append(spec)


def _lumped_ld_card(tag, spec):
    """One LD 0/1/4 card. from = thru = the one segment, written explicitly
    (nec2c reads thru = 0 as 'just from' too — measured — but a reader of the
    deck should not need to know that). Values at 9 significant figures: a
    typed '1.23456789 uH' must reach NEC-2 as typed."""
    if spec["ld"] == 4:
        return "LD 4,{0:d},{1:d},{1:d},{2:.9g},{3:.9g}".format(
            tag, spec["seg"], spec["r"], spec["x"])
    return "LD {0:d},{1:d},{2:d},{2:d},{3:.9g},{4:.9g},{5:.9g}".format(
        spec["ld"], tag, spec["seg"], spec["r"], spec["l"], spec["c"])


def load_report(wires):
    """One dict per lumped load in a BUILT wire model, in deck order:
    ``{label, name, edge, type, tag, seg, at_feed, at_base, at_m,
    edge_mid_m, seg_len_m, lines, n_excited, card}`` (``lines``: the line
    ends sharing its segment; ``at_base``: on the base segment of an edge
    standing on the ground, with its line end;
    ``n_excited``: the run's excited ports — :func:`_attach_loads`).
    Derived from the wire list, like :func:`thin_wire_report`, so what it
    reports is what the LD cards encode."""
    out = []
    for i, w in enumerate(wires):
        for spec in w.get("loads", ()):
            out.append(dict(spec, card=_lumped_ld_card(i + 1, spec)))
    return out


def _line_names(lines):
    """"transmission line 'A'" / "transmission lines 'A' and 'B'" for
    [(Label, end)] — the user's names, never deck numbers."""
    names = ["'{0}'".format(label) for label, _end in lines]
    if len(names) == 1:
        return "transmission line " + names[0]
    return "transmission lines {0} and {1}".format(", ".join(names[:-1]),
                                                   names[-1])


def _shunt_props(lines):
    """Where a termination ACROSS each line at this end is set: the line's
    own Y1 (end 1, its first reference) or Y2 (end 2) shunt admittance."""
    return " or ".join("Y{0}Real / Y{0}Imag on '{1}'".format(end, label)
                       for label, end in lines)


#: Said wherever a load meets a line end. A TransmissionLine's Y1/Y2 are
#: plain floats in siemens and go onto the TL card unchanged at every swept
#: frequency, so a termination expressed there is exact only for a frequency-
#: independent part — a resistor. A coil or a capacitor across the line has a
#: susceptance that changes with frequency and is right at the one frequency
#: it was worked out for (design review, 2026-10-20). Said once, here, so the
#: run note and the creation warning cannot drift apart.
_SHUNT_CAVEAT = ("in siemens (100 ohm is 0.01 S). That admittance is one "
                 "fixed value at every frequency: right for a resistor, "
                 "right at only one frequency for a coil or a capacitor")


def _series_part_remedy(n_excited):
    """What a part meant in series with the FEED needs instead of a load on a
    fed line end, after "delete the load; then" — said once, here, so the run
    note and the creation warning cannot drift apart.

    Both routes start from a run WITHOUT the load. The Zin of the run with
    it already holds the load (in the wire branch), so adding the part's
    impedance to that Zin counts the part twice — and the System Matching
    Designer's live source runs the document's own analysis (nec2.run), so a
    match designed with the load still in it is designed around the same
    wrong Zin (review round, 2026-10-25: the earlier wording put "delete the
    load" on the first route only).

    ``n_excited``: the hand sum is EXACT only while one port is excited — a
    part in series with an ideal source then adds its impedance to Zin
    unchanged (measured with nec2c: 0.0003 ohm off, two coupled dipoles, one
    fed). With more excited ports the part changes its source's current and,
    through the coupling, every port's active impedance: the same 10 pF
    missed the engine's port-1 Zin by 65 and 134 ohm with the second dipole
    driven at 1 V and at j1 V (build-logs/tl-end-loads-2026-10-20/
    review-fix/probe/multi_port_series.log). Neither route is exact then —
    the Matching Designer is handed that active Zin too — and the text says
    so instead of promising "exact"."""
    if n_excited <= 1:
        return ("either add the part's impedance to the Zin of a run without "
                "the load (exact for a part in series with the source while "
                "it is the only port excited, though the pattern and "
                "efficiency then leave out the part's loss), or design the "
                "match on that run with the System Matching Designer "
                "(EMStudio Pro, System menu)")
    return ("add the part's impedance to this port's Zin of a run without the "
            "load, or design the match on that run with the System Matching "
            "Designer (EMStudio Pro) — but with {0} ports excited either is "
            "only an approximation: a part in series with one source changes "
            "that source's current and, through the coupling, every port's "
            "active impedance".format(n_excited))


def _line_end_note(label, lines, at_feed, n_excited=1):
    """The run note for a load that shares its deck segment with a line end
    (:func:`load_notes`). Measured physics, both engines: the load is in
    series with the WIRE, and the line(s) connect across the segment's gap.
    ⚠ Never "in series with the line": where two lines meet (a middle LPDA
    element) they are in parallel across the gap, and the load is in series
    with neither of them (design review, 2026-10-20)."""
    names = _line_names(lines)
    many = len(lines) > 1
    if at_feed:
        # The owner's ruling (2026-10-20): allowed, solved by NEC-2's rule,
        # and SAID — a user who put a series matching capacitor here expects
        # it in series with the source, and NEC-2 cannot do that while a line
        # shares the segment. What a series matching part needs instead, and
        # when that is exact: _series_part_remedy.
        return ("Load '{0}' is on the FEED segment, which is also the end of "
                "{1}: it is NOT in series with the source. NEC-2 puts it in "
                "series with the WIRE only; the source drives the line{2} and "
                "the loaded wire in parallel, so the load's impedance does "
                "not simply add to Zin. A part meant in series with the "
                "feed — a matching capacitor, say — is not what this load "
                "models. Delete the load; then {3}.".format(
                    label, names, "s" if many else "",
                    _series_part_remedy(n_excited)))
    return ("Load '{0}' shares its deck segment with the end of {1}. NEC-2 "
            "puts it in series with the WIRE there: the line{2} connect{3} "
            "across the segment's gap{4} and see{3} the wire's own impedance "
            "plus this load. A part ACROSS a line — a termination, such as "
            "an LPDA's rear resistor — is not a load: set it as the line's "
            "shunt admittance at that end ({5}), {6}.".format(
                label, names, "s" if many else "", "" if many else "s",
                ", in parallel," if many else "", _shunt_props(lines),
                _SHUNT_CAVEAT))


def line_end_load_warning(analysis, link_obj, sub):
    """What Analysis > Lumped Load says when the picked edge is a
    transmission-line END in ``analysis`` — None when it is not.

    At creation the load is all zero (the writer refuses it as it stands), so
    this cannot place it on a segment: it is keyed on the EDGE. It says what
    holds for any load on that edge — it is in series with the wire, not
    across the line — and where a termination across the line belongs. The
    likeliest reason to put a resistor on an LPDA's rear element IS such a
    termination, and as a load it solves without a word as something else (a
    50 ohm load on the template's rear element gives a Zin 16 to 73 ohm away
    from the same resistor across the line, set as the line's Y2 = 0.02 S,
    140-160 MHz: measured on nec2c by hand decks, and on nec2c and nec2++ by
    the lumped_load_nec2 gate, which solves that Y2 through this product and
    prints the gap); the owner ruled (2026-10-20) to allow the load and warn
    here. A malformed line is skipped: the writer refuses it, by name, at
    Run.

    The fed-edge sentence is a VERDICT (since 2026-10-25): on an edge that
    carries an excited port, the line end and the load both go on the FEED
    segment (:func:`_end_segment`, one rule for both), so source, line and
    load share it and the load is NOT in series with the source — on an
    element fed at its centre and on a grounded monopole fed at its base
    alike. Until the line end followed the feed, a base-fed monopole's line
    landed at mid-height, its base load WAS in series with the source, and
    this sentence had to be a condition naming that exception (review round,
    2026-10-25: a flat "delete this load" told a base-loading-coil user to
    delete a load the run modelled as meant). Keyed on the edge, it reads
    "excited" from the port as the writer does. On an edge with no excited
    port nothing more is said here: there the line end and the load share
    the edge's centre segment — or, on an edge standing on the ground, its
    base segment (:func:`_line_end_place`) — and the placement note at Run
    names which."""
    key = _edge_key(link_obj, sub or "Edge1")
    hits = []
    for tl in query.get_transmission_lines(analysis):
        try:
            keys = _tl_edge_keys(tl)
        except WireModelError:
            continue
        for end, k in enumerate(keys, 1):
            if k == key:
                hits.append((tl.Label, end))
    if not hits:
        return None
    text = ("'{0}' {1} is an end of {2}. A lumped load here sits in series "
            "with the WIRE, not across the line. If you meant a termination "
            "ACROSS the line (an LPDA's rear resistor, say), delete this "
            "load and set the line's shunt admittance at that end instead: "
            "{3}, {4}.".format(getattr(link_obj, "Label", "?"),
                               sub or "Edge1", _line_names(hits),
                               _shunt_props(hits), _SHUNT_CAVEAT))
    fed, n_excited = False, 0
    for p in query.get_ports(analysis):
        if not bool(getattr(p, "Excited", False)):
            continue
        n_excited += 1
        try:
            fed = fed or _port_edge_key(p) == key
        except WireModelError:
            continue
    if fed:
        # A verdict, not a condition (see the docstring): the line end and
        # the load both take the FEED segment on a fed edge, wherever the
        # feed is — the centre of an LPDA element, the base of a grounded
        # monopole. The remedy is the owner-approved wording, from the one
        # helper the run note uses (_series_part_remedy), unchanged.
        text += (" This edge also carries the excited port, and a line end "
                 "on a fed edge connects on the FEED segment, with the "
                 "source (the centre of an element fed at its centre, such "
                 "as an LPDA's fed element; the base of a grounded monopole "
                 "fed at its base), where the load goes too. So the load is "
                 "NOT in series with the source: the source drives the line "
                 "and the loaded wire in parallel. For a part meant in "
                 "series with the feed, delete this load; then {0}.".format(
                     _series_part_remedy(n_excited)))
    return text


def load_notes(loads, sweep=None):
    """Plain-English lines for the results pane, one per load, then one per
    FIELD of it that looks like a unit slip (:func:`load_unit_slips`), then
    one caveat per Fixed R + jX load on a multi-point sweep."""
    from emstudio.objects import load_circuit as load_mod

    notes = []
    f1, f2, npts = sweep if sweep else (None, None, 1)
    fc = 0.5 * (f1 + f2) if f1 and f2 else None
    for ld in loads:
        # The user's own names and coordinates first: "wire 3, segment 7" are
        # deck numbers a user never sees (review finding, 2026-10-18), kept
        # only so the line can be matched against the .nec file.
        at = tuple(v * 1e3 for v in ld["at_m"])
        # The line(s) whose END shares this load's deck segment (from
        # _line_ends, via _attach_loads) — empty for every load that is not
        # on a line end, whose note is then word for word what it was.
        lines = ld.get("lines") or []
        if ld["at_feed"] and lines:
            # Source, line and load on ONE segment: the load is in series
            # with the wire branch only, NOT with the source (measured; the
            # line note below says so and what to do instead). The words "in
            # series with the source" must not appear on this line.
            where = "on the FEED segment, where {0} also connect{1}".format(
                _line_names(lines), "s" if len(lines) == 1 else "")
        elif ld["at_feed"]:
            where = "on the FEED segment, in series with the source"
        elif ld.get("at_base") and lines:
            # A line end on an edge standing on the ground with no excited
            # port connects at its BASE (_line_end_place), and the load goes
            # with it (_attach_loads): say "base", never an offset from the
            # midpoint, which the branch below would call "a curved edge".
            where = ("on the BASE segment, on the ground, where {0} also "
                     "connect{1}".format(_line_names(lines),
                                         "s" if len(lines) == 1 else ""))
        else:
            off = (math.dist(ld["at_m"], ld["edge_mid_m"]) * 1e3
                   if ld.get("edge_mid_m") else 0.0)
            where = ("at the centre of the edge" if off < 0.5 else
                     "{0:.3g} mm from the edge's midpoint (a curved edge: the "
                     "chord nearest it)".format(off))
            if lines:
                where += ", where {0} connect{1}".format(
                    _line_names(lines), "s" if len(lines) == 1 else "")
        text = ("Load '{0}' ({1}) on {2}: at ({3:.6g}, {4:.6g}, {5:.6g}) mm, "
                "{6} — deck wire {7}, segment {8}, {9:.4g} mm long".format(
                    ld["label"], ld["type"], ld.get("where", "?"), at[0],
                    at[1], at[2], where, ld["tag"], ld["seg"],
                    ld["seg_len_m"] * 1e3))
        z = None
        if fc:
            z = load_mod.circuit_impedance(ld["type"], ld["r"], ld["l"],
                                           ld["c"], ld["x"], fc)
            if math.isfinite(z.real) and math.isfinite(z.imag):
                text += "; {0:.4g} {1} j{2:.4g} ohm at {3:.6g} MHz".format(
                    z.real, "-" if z.imag < 0 else "+", abs(z.imag), fc / 1e6)
        notes.append(text)
        if lines:
            # Straight after its placement note: what the load is in series
            # with, which is NOT what a load on a plain feed edge or wire is.
            # n_excited defaults to 1 for a hand-built report dict (a gate's)
            # that predates the key: that is the single-source wording.
            notes.append(_line_end_note(ld["label"], lines, ld["at_feed"],
                                        int(ld.get("n_excited", 1))))
        # A value given with no unit FreeCAD reads lands a millionth of what
        # was meant (see load_unit_slips) and is accepted without a word.
        # Judged FIELD by FIELD: the load's whole impedance hid a slipped R
        # behind a real coil, and flagged a sound series L-C at resonance.
        for slip in load_unit_slips(ld, fc):
            notes.append(_unit_slip_note(ld["label"], slip, fc))
        if ld["type"] == "Fixed R + jX" and npts and npts > 1:
            notes.append(
                "Load '{0}' is Fixed R + jX: NEC-2 uses the SAME impedance at "
                "every one of the {1} swept frequencies. A real choke or coil "
                "changes with frequency — use Series or Parallel R-L-C across "
                "a band.".format(ld["label"], npts))
    return notes


_GROUND_Z_TOL = 1e-3  # m — an endpoint this close to z=0 sits on the ground plane


def _ground_cards(solver):
    """Return (ge_card, gn_card_or_None, active) for the solver's GroundType.

    Default (free space) yields ``("GE 0", None, False)`` — byte-identical to the
    pre-ground writer, so dipole/free-space analyses are unaffected.
    """
    gt = str(getattr(solver, "GroundType", "None (free space)"))
    if gt.startswith("Perfect"):
        return "GE 1", "GN 1", True
    if gt.startswith("Finite"):
        eps = float(getattr(solver, "GroundEpsilonR", 13.0))
        sigma = float(getattr(solver, "GroundConductivity", 0.005))
        nrad = int(getattr(solver, "GroundRadials", 0) or 0)
        if nrad > 0:
            # ⚠⚠ RADIALS FORCE THE REFLECTION-COEFFICIENT GROUND (GN 0).
            # NEC-2's radial-wire screen is an approximation applied to the
            # reflection-coefficient ground; combined with the Sommerfeld/
            # Norton method it does not work — and it does not TELL you.
            # MEASURED with nec2c 1.3.1 on a 20 m monopole at 3.5 MHz:
            #     GN 0, no radials  -> Z = 0.0028 + j152.91, gain -26.56 dB
            #     GN 0, 16 radials  -> Z = 0.0140 + j 33.02, gain -19.71 dB
            #     GN 2, no radials  -> Z = 0.0040 + j 96.91, gain -24.42 dB
            #     GN 2, 16 radials  -> NO IMPEDANCE, NO PATTERN, NO ERROR
            # The last row is the whole reason this branch exists: a silent
            # empty result is the worst possible failure, because the run
            # "succeeds". So the ground type is switched and the caller is told
            # rather than left to wonder why the numbers vanished.
            rads = float(getattr(solver, "RadialLength",
                                 None).getValueAs("m")) \
                if hasattr(getattr(solver, "RadialLength", None),
                           "getValueAs") else 10.0
            radw = float(getattr(solver, "RadialWireRadius",
                                 None).getValueAs("m")) \
                if hasattr(getattr(solver, "RadialWireRadius", None),
                           "getValueAs") else 0.001
            return ("GE 1",
                    "GN 0,{0:d},0,0,{1:.6g},{2:.6g},{3:.6g},{4:.6g}".format(
                        nrad, eps, sigma, rads, radw),
                    True)
        return "GE 1", "GN 2,0,0,0,{0:.6g},{1:.6g}".format(eps, sigma), True
    return "GE 0", None, False


def _feed_base_end(wire, ground_active):
    """1 or 2: the end of ``wire`` that stands on the ground plane, where a
    grounded monopole is fed (:func:`_feed_segment`) — or None, fed at its
    centre. One rule for both, so nec2++'s refusal can say WHICH piece the
    port must stay on when a fed edge is split (review, 2026-10-20)."""
    if ground_active:
        z1, z2 = wire["p1"][2], wire["p2"][2]
        if abs(z1) <= _GROUND_Z_TOL and abs(z1) <= abs(z2):
            return 1        # base at end 1 (wire defined from the ground up)
        if abs(z2) <= _GROUND_Z_TOL and abs(z2) < abs(z1):
            return 2        # base at end 2
    return None


def _feed_segment(wire, ground_active):
    """Segment to excite: the base (ground-touching) segment of a grounded
    monopole, else the center segment (the dipole/free-space convention)."""
    nseg = wire["nseg"]
    base = _feed_base_end(wire, ground_active)
    if base == 1:
        return 1
    if base == 2:
        return nseg
    return (nseg + 1) // 2  # center feed


def _port_drive(port):
    """Complex drive voltage of an excited port (V). Ports saved before v0.67.0
    have no Amplitude/PhaseDeg yet (onDocumentRestored adds them on load, but a
    bare object in a gate may not) — default to the historic unity drive."""
    amp = float(getattr(port, "Amplitude", 1.0))
    ph = math.radians(float(getattr(port, "PhaseDeg", 0.0)))
    if not math.isfinite(amp) or not math.isfinite(ph):
        raise WireModelError(
            "port '{0}' has a non-finite drive (Amplitude {1!r}, PhaseDeg "
            "{2!r}) — nec2c would parse 'nan' as 0 V and then silently "
            "rewrite it to 1 V".format(port.Label, amp,
                                       getattr(port, "PhaseDeg", 0.0)))
    re = amp * math.cos(ph)
    im = amp * math.sin(ph)
    # snap the float noise of exact 90-degree multiples (cos(90 deg) = 6.1e-17).
    # abs(amp): Amplitude is an unbounded float, and a negative one (== 180 deg
    # of phase) would otherwise make the threshold negative and never fire.
    tol = 1e-12 * abs(amp)
    if abs(re) < tol:
        re = 0.0
    if abs(im) < tol:
        im = 0.0
    return complex(re, im)


def build_wire_model_multi(analysis, solver, engine=None):
    """Extract the wire list + every excited port's feed. Returns
    (wires, feeds, sweep) where ``feeds`` is a list (PortNumber order) of dicts
    {port, wire (index into wires), drive (complex V)}.

    ``engine``: the NEC-2 engine the deck is for, as
    :func:`emstudio.solvers.base.nec2_engine` names it — ``"nec2++"`` adds
    its intersection refusal to the connection check (see
    :func:`check_connections`); ``None`` (a deck for no particular run) keeps
    nec2c's rules alone, byte for byte the old behaviour.

    Multi-excitation rules (§7 S4):

    * every fed wire gets an odd segment count (a true center segment);
    * an excited port with a ZERO drive voltage is refused — nec2c silently
      rewrites a zero-volt EX card to 1 V (verified), so "excited at 0 V" is
      unexpressible: un-excite the port instead;
    * two ports on one edge are refused (one boolean feed per wire);
    * an edge listed twice (one object in two materials, or twice in one) is
      refused, for ANY number of ports, by :func:`duplicate_wires` through
      the connection check — it is written as two wires in the same place,
      which NEC-2 solves into a meaningless answer. (Until 2026-10-20 it was
      refused only with more than one port excited — because the
      Z-extraction path dedupes and the decks must agree — in the raw key's
      words; a single-port deck wrote it twice and solved it.)
    * a sweep starting or stopping at or below 0 Hz is refused
      (:class:`SweepModelError`, see :func:`sweep_refusal`).
    """
    from emstudio.model import snapshot

    f1, f2, npts = snapshot.freq_range_hz(analysis)
    # FIRST, before anything reads the sweep: lam_min below divides by f2,
    # and every deck built from here writes f1..f2 onto its FR card. A sweep
    # NEC-2 cannot solve is refused here rather than run (see sweep_refusal).
    why = sweep_refusal(f1, f2)
    if why:
        raise SweepModelError(why)
    lam_min = C0 / f2
    seg_per_wl = max(10, int(solver.SegmentsPerWavelength))

    ports = [p for p in query.get_ports(analysis) if p.Excited]
    if not ports:
        raise WireModelError("NEC2 backend needs at least one excited port")
    feed_keys = {}
    for p in ports:
        key = _port_edge_key(p)
        if key in feed_keys:
            raise WireModelError(
                "ports '{0}' and '{1}' reference the same wire edge — two feed "
                "points on one wire are not expressible in the NEC2 wire model"
                .format(feed_keys[key].Label, p.Label))
        feed_keys[key] = p
    tl_keys = _tl_wire_keys(analysis)
    load_specs = _load_specs(analysis)
    # A load on a transmission-line END is no longer refused (2026-10-21).
    # Until then it was ("not yet measured" — so every element-centre load on
    # an LPDA, all of whose elements are line ends, was refused). Measured
    # since on nec2c and nec2++: NEC-2 puts the load in series with the WIRE
    # and the line across the segment's gap — see "a load on a
    # transmission-line END" at the head of the lumped-loads section. Nothing
    # about the deck changes for it: the load and the line end were already
    # placed by one rule (now ONE helper, _line_ends / _centre_chords), and
    # the run notes say what the load is in series with (_attach_loads).
    edge_mids = {}

    wires = []
    # How many times each edge has been yielded so far. An edge listed twice
    # (one object in two materials, or the whole object AND its Edge1 in one)
    # is written twice — two wires in the same place — and refused at the end
    # by the connection check (duplicate_wires), for ANY number of ports. The
    # occurrence ("ref") and the material Label ride on each wire so that
    # refusal can tell "listed twice" from a curve running along itself, and
    # name the materials. No card reads either.
    #
    # This replaces a refusal made HERE, only when more than one port was
    # excited, in the raw key's words ("wire edge ('Obj', 'Edge1') is
    # referenced more than once ..."): a single-port deck wrote the edge
    # twice and solved it — measured 2026-10-20, a 1 m dipole listed twice
    # read 6.1e-11 - j0.00019 ohm instead of 66.7 - j24.8, exit 0.
    occurrences = {}
    key_to_index = {}
    # {edge key: (first, last) wire index} of every OPEN curved edge carrying
    # an excited port: fed below on the chord nearest its midpoint, then —
    # when it stands on the ground — moved to its foot (_feed_curves_at_foot).
    # A CLOSED loop is never in it (the owner's ruling of 2026-10-26, "As
    # v1.14.0": a loop never counts as standing on the ground, whatever its
    # seam — _edge_bases).
    curve_ends = {}
    for edge, radius_m, key, is_polyline, sigma, mat_label in \
            _iter_material_edges(analysis, with_polyline_flag=True,
                                 with_material=True):
        ref = occurrences.get(key, 0)
        occurrences[key] = ref + 1
        # A load's edge needs a centre segment exactly as a feed's does: an
        # odd count puts segment (n+1)/2 on the edge midpoint at any n. With
        # no load object this set is empty and every deck is unchanged.
        needs_center = ((key in feed_keys) or (key in tl_keys)
                        or (key in load_specs))
        if key in load_specs:
            t0, t1 = kernel.parameter_range(edge)
            m = kernel.value_at(edge, (t0 + t1) / 2.0)
            edge_mids[key] = (m.x * MM_TO_M, m.y * MM_TO_M, m.z * MM_TO_M)

        straight = _is_straight(edge)
        if straight:
            # UNCHANGED PATH — every existing model must produce the identical
            # card it did before curved edges were supported (frozen decks).
            ends = kernel.vertex_points(edge)
            v1, v2 = ends[0], ends[-1]
            pieces = [((v1.x * MM_TO_M, v1.y * MM_TO_M, v1.z * MM_TO_M),
                       (v2.x * MM_TO_M, v2.y * MM_TO_M, v2.z * MM_TO_M))]
            # A LONE straight wire keeps the 3-segment floor: it is a whole
            # radiator (a dipole arm, a monopole) and needs a centre segment to
            # be fed at all.
            #
            # A straight edge that is one LINK OF A POLYLINE is a different
            # object entirely — it is a chord, exactly like the ones the curved
            # branch below produces, and the 3-segment floor is as wrong here as
            # it is there. It reached this branch only because `Antenna from
            # Selection` hands NEC2 a `Part.makePolygon`, so the curve arrives
            # ALREADY discretized and `_is_straight` is true of every link.
            #
            # Measured on the 300 mm helix that found this: 80 chords x the
            # floor of 3 = 240 segments of 25 mm on a 9.49 mm radius wire,
            # d/a = 2.63 — a third of the thin-wire guideline, produced by a
            # floor that was protecting nothing. At min_seg 1 the same model is
            # 80 segments and d/a = 7.90.
            min_seg = 1 if is_polyline else 3
        else:
            # A curve becomes chords. Each chord IS a straight wire, so the
            # 3-segment floor that gives a lone straight wire a centre segment
            # is not wanted here — it would chop every chord into thirds and
            # drive the segment-length-to-radius ratio under NEC2's thin-wire
            # limit. Only the chord that carries the feed needs a centre.
            pieces = _edge_chords(edge, radius_m, lam_min)
            min_seg = 1

        # The feed (or TL end) lands on the chord nearest the EDGE MIDPOINT —
        # the same place the excitation sat when a curved edge was one wire.
        # A curve STANDING ON THE GROUND is then fed at its foot instead
        # (_feed_curves_at_foot, after the ground snap: whether it stands
        # there is read off the snapped figures, the line rule's own test).
        fed_piece = 0
        if needs_center and len(pieces) > 1:
            t0, t1 = kernel.parameter_range(edge)
            mid = kernel.value_at(edge, (t0 + t1) / 2.0)
            mid_m = (mid.x * MM_TO_M, mid.y * MM_TO_M, mid.z * MM_TO_M)
            fed_piece = min(
                range(len(pieces)),
                key=lambda i: math.dist(
                    tuple((pieces[i][0][k] + pieces[i][1][k]) / 2.0
                          for k in range(3)), mid_m))

        first_piece = len(wires)
        for i, (p1, p2) in enumerate(pieces):
            length = math.dist(p1, p2)
            if length <= 0.0:
                continue
            nseg = max(min_seg,
                       int(math.ceil(length / lam_min * seg_per_wl)))
            # Thin-wire cap. Splitting a piece finer than THIN_WIRE_MIN_SEG_RADII
            # buys nothing NEC-2 can use — past that point extra segments only
            # push the kernel further outside its own derivation — so refuse to
            # over-segment. The floor still wins: a fed wire keeps its centre
            # segment even if that means a short segment, because a model that
            # cannot be fed is worse than one the kernel dislikes.
            if radius_m > 0.0:
                n_thin = max(1, int(length / (THIN_WIRE_MIN_SEG_RADII * radius_m)))
                nseg = max(min_seg, min(nseg, n_thin))
            fed = (key in feed_keys) and i == fed_piece
            if needs_center and i == fed_piece and nseg % 2 == 0:
                nseg += 1  # odd count -> a true center segment (source / TL end)
            if fed or (needs_center and i == fed_piece):
                key_to_index[key] = len(wires)
            wires.append(
                {"p1": p1, "p2": p2, "radius": radius_m, "nseg": nseg,
                 "fed": fed, "key": key, "center": i == fed_piece,
                 "sigma": sigma, "ref": ref, "material": mat_label}
            )
        # Which GW ends are the EDGE's own ends — vertices the user drew — and
        # which are points where a curve was cut into chords. The ground snap
        # and the refusal's words need it; no card reads it.
        for idx in range(first_piece, len(wires)):
            wires[idx]["edge_ends"] = (idx == first_piece,
                                       idx == len(wires) - 1)
        # A CLOSED edge (a loop whose two ends meet: a circle, a closed
        # spline) is marked on its chords — only there, so every other
        # wire's dict is what it was — for the tests that must never count
        # its seam as a foot (_edge_bases, _curve_feet, _stacked_on_ground).
        # Its seam stays a drawn vertex (edge_ends) for everything else: the
        # ground snap, the connection check and the junction words.
        closed = not straight and kernel.is_closed(edge)
        if closed:
            for idx in range(first_piece, len(wires)):
                wires[idx]["closed_edge"] = True
        if key in feed_keys and not straight and not closed \
                and len(wires) > first_piece:
            curve_ends[key] = (first_piece, len(wires) - 1)

    if not wires:
        raise WireModelError("no PEC wire edges found in the analysis")
    ground_active = _ground_cards(solver)[2]
    # Before the feed and the loads are placed: both read the base's z. A
    # curve carrying an excited port counts as fed at BOTH its end chords
    # here: either may be the foot it is fed at (_feed_curves_at_foot), and
    # a foot NEC-2 grounds above 1 mm is written on the plane only for a
    # fed wire, so that the 1 mm FEED rule (_feed_base_end) sees it as a
    # straight fed monopole's base is seen. An end chord whose end is NOT
    # a foot is untouched by it: the snap's fed-only move is of an end
    # NEC-2 grounds with the wire rising from it — a foot by definition.
    fed_snap = {i for i, w in enumerate(wires) if w.get("fed")}
    for first, last in curve_ends.values():
        fed_snap.update((first, last))
    snap_to_ground(wires, ground_active, fed=fed_snap)
    try:
        _feed_curves_at_foot(wires, curve_ends, key_to_index, feed_keys,
                             ground_active, _edge_labels(analysis))
    except FeedModelError:
        # A drawing NEC-2 cannot solve at all, or with wires in the same
        # place (an arch listed in two materials), is refused FIRST, in the
        # connection check's own words — so a user who follows the arch
        # refusal's remedy is not met by the duplicate refusal next (review
        # round 3, 2026-10-26: an excited arch listed twice got the arch
        # words, not the refusal naming both materials). Run on the wires as
        # they stand: snapped, the arch's marks where the builder put them.
        # Only on this refusal path: a model that builds is checked once, at
        # the end, as before.
        check_connections(wires, ground_active, _edge_labels(analysis),
                          engine=engine)
        raise
    feeds = []
    for p in ports:                      # PortNumber order (query.get_ports)
        key = _port_edge_key(p)
        if key not in key_to_index:
            raise WireModelError(
                "the excited port's edge is not part of any PEC material's references"
            )
        drive = _port_drive(p)
        if drive == 0:
            raise WireModelError(
                "port '{0}' is excited with a 0 V drive — NEC2 silently rewrites "
                "a zero-volt source to 1 V; un-tick Excited instead".format(p.Label))
        feeds.append({"port": p, "wire": key_to_index[key], "drive": drive})
    # The line ends only matter to a load, so they are worked out here only
    # when there is one: a model with lines and no load runs exactly the code
    # it ran before (its TL cards are formatted later, from the same helper).
    # NOT strict: a line referencing an edge no material covers — or ending
    # on a curve standing on the ground at both ends, with no one base to
    # connect at (_line_ends) — is left out here and refused when the deck
    # is written (_tl_cards), as it is without a load — so Run Solver's
    # preflight, which builds this model, treats it the same with or without
    # a load. (Refused here, it took the preflight's solid-repair route in an
    # analysis that also references a solid — review round, 2026-10-25; the
    # lumped_load_nec2 gate pins this.) feeds and ground_active: the ones the
    # EX cards use, so a line end on a fed edge lands on the EX segment —
    # and the ground flag the base rule reads, AFTER the snap above wrote a
    # base drawn within 1 mm onto the plane.
    line_ends = (_line_ends(analysis, wires, feeds, ground_active,
                            strict=False) if load_specs else ())
    _attach_loads(wires, feeds, load_specs, edge_mids, ground_active,
                  line_ends)
    # Last, on the finished segmentation: a deck nec2c cannot solve is not
    # written at all (it would exit 255 with nothing to read, or never end) —
    # nor, for nec2++, one it refuses as intersecting (it would stop on it in
    # deck wire numbers: "WIRE #1 INTERSECTS WIRE #2").
    check_connections(wires, ground_active, _edge_labels(analysis),
                      engine=engine)
    return wires, feeds, (f1, f2, npts)


def build_wire_model(analysis, solver, engine=None):
    """Extract the wire list + feed location. Returns (wires, feed_index, sweep).

    wires: list of dicts {p1, p2, radius, nseg, fed}

    Single-excitation view (the historic API): exactly one excited port. The
    multi-excitation general form is :func:`build_wire_model_multi`.
    """
    wires, feeds, sweep = build_wire_model_multi(analysis, solver, engine)
    if len(feeds) != 1:
        raise WireModelError(
            "NEC2 backend needs exactly one excited port (found {0})".format(len(feeds))
        )
    return wires, feeds[0]["wire"], sweep


def _ex_cards(wires, feeds, ground_active):
    """Format one EX card per excited port (PortNumber order).

    The unity drive keeps the exact historic literal ``EX 0,t,s,0,1.,0.`` — the
    frozen-deck gate compares deck text byte-for-byte."""
    cards = []
    for feed in feeds:
        w = wires[feed["wire"]]
        seg = _feed_segment(w, ground_active)
        tag = feed["wire"] + 1
        v = feed["drive"]
        if v == 1.0:                     # the historic single-port literal
            cards.append("EX 0,{0:d},{1:d},0,1.,0.".format(tag, seg))
        else:
            cards.append("EX 0,{0:d},{1:d},0,{2:.9g},{3:.9g}".format(
                tag, seg, v.real, v.imag))
    return cards


def _ld_cards(wires):
    """LD cards giving each finite-conductivity wire its ohmic loss.

    ⚠⚠ **Without these, NEC2 reports 100.00 % efficiency for every antenna it
    has ever solved here.** A bare NEC2 deck is a PERFECT CONDUCTOR — that is
    correct, documented NEC behaviour and every NEC user knows it. What was not
    defensible is that EMStudio let a user pick the "Conductor" material
    category, type sigma = 5.8e7, and then wrote a deck containing no loss and
    no wires from that material, while the results pane reported an efficiency
    figure as though it had been computed.

    ``LD 5`` is NEC-2's wire-conductivity load: tag, segment range (0,0 = every
    segment of that tag), then conductivity in mhos/m. Loss matters most
    exactly where the antenna is small compared with a wavelength — a loop or a
    short vertical can be tens of dB down from its lossless directivity, which
    is the regime this project's users actually work in.

    ⛳ A PEC material yields sigma = 0 and therefore NO card, so every deck this
    project wrote before 2026-08-22 is reproduced byte-for-byte.

    The lumped loads (LD 0/1/4, :func:`_attach_loads`) follow the LD 5 cards.
    Their order WITHIN this block does not matter to NEC-2 — loads on one
    segment add in series either way (measured) — and LD 5 first keeps a
    no-load deck's text unchanged.

    ⚠⚠ What DOES matter is that every LD card is in this ONE block, with no
    other card between them. NEC-2 starts a new loading set at an LD card
    that follows any other card, and a new network set at a TL card that
    follows any other card, dropping the earlier set — silently, exit 0.
    MEASURED on nec2c 1.3.1 and nec2++ 2.3.4 with the same decks
    (2026-10-21, a Conductor LPDA with a load on a line end): LD 5 / TL / LD 0
    loads ONLY the LD 0 (the conductor loss gone); LD 5 / TL / LD 0 / TL
    keeps only the LD 0 and the lines after it (Zin 16 - j378 ohm instead
    of 41 - j31 at 150 MHz). So write_nec
    emits this block whole and THEN :func:`_tl_cards`, and the lumped-load
    gate pins that order on the engine's own loading and network tables.
    """
    cards = []
    for i, w in enumerate(wires):
        sigma = float(w.get("sigma") or 0.0)
        if sigma > 0.0:
            cards.append("LD 5,{tag:d},0,0,{sigma:.6g}".format(tag=i + 1,
                                                               sigma=sigma))
    for i, w in enumerate(wires):
        for spec in w.get("loads", ()):
            cards.append(_lumped_ld_card(i + 1, spec))
    return cards


def write_nec(analysis, solver, path, report=None, engine=None):
    """Write the .nec deck. Returns (path, sweep, z0).

    Emits one EX card per excited port (multi-excitation, §7 S4); a
    single-port unity-drive analysis produces a byte-identical historic deck.
    z0 is the FIRST excited port's reference impedance (multi-port sweeps are
    post-processed per port via ``parser.parse_port_impedances``).

    Pass a dict as ``report`` to receive the thin-wire diagnostic for the deck
    just written (key ``thin_wire``), where its lumped loads landed
    (``loads``), the wire ends NEC-2 will leave unconnected inside another
    wire (``junctions``), the ends written onto the ground plane
    (``ground_snaps``) and the run notes on line ends stacked over the
    ground (``line_notes``, :func:`line_end_notes`). An out-parameter rather than a fourth
    return value so that every existing three-way unpack keeps working, and
    rather than a rebuild in the caller so the numbers reported are provably
    the ones in the GW cards above.

    ``engine``: the engine the run will use (:func:`build_wire_model_multi`)
    — Run Solver passes the one it resolved, so a model nec2++ would refuse
    is refused here, before the deck exists."""
    wires, feeds, (f1, f2, npts) = build_wire_model_multi(analysis, solver,
                                                          engine)
    if report is not None:
        labels = _edge_labels(analysis)
        # How many ports the deck drives at once. The parser keeps the FIRST
        # port's input parameters only, so anything that reads the result's
        # S11 as "the feed's match" needs to know when that is one of several
        # (results_dialog's Dish Feed tab, 1.18.0).
        report["excited"] = len(feeds)
        report["thin_wire"] = thin_wire_report(wires)
        report["loads"] = load_report(wires)
        report["junctions"] = junction_report(
            wires, _ground_cards(solver)[2], labels)
        report["ground_snaps"] = ground_snap_report(wires, labels)
        # NOT strict: a line the TL cards refuse is refused below, by
        # _tl_cards, in its own words — never first by a note's helper.
        report["line_notes"] = line_end_notes(
            wires, _line_ends(analysis, wires, feeds,
                              _ground_cards(solver)[2], strict=False),
            _ground_cards(solver)[2], labels)
    z0 = float(feeds[0]["port"].Impedance.getValueAs("Ohm"))

    f1_mhz = f1 / 1e6
    f2_mhz = f2 / 1e6
    dfrq = (f2_mhz - f1_mhz) / (npts - 1) if npts > 1 else 0.0

    lines = [
        "CM EMStudio generated NEC2 deck",
        "CM analysis: {0}".format(analysis.Label),
        "CE",
    ]
    for i, w in enumerate(wires):
        lines.append(
            "GW {tag:d},{nseg:d},{x1:.6g},{y1:.6g},{z1:.6g},"
            "{x2:.6g},{y2:.6g},{z2:.6g},{rad:.6g}".format(
                tag=i + 1,
                nseg=w["nseg"],
                x1=w["p1"][0], y1=w["p1"][1], z1=w["p1"][2],
                x2=w["p2"][0], y2=w["p2"][1], z2=w["p2"][2],
                rad=w["radius"],
            )
        )
    ge_card, gn_card, ground_active = _ground_cards(solver)
    lines.append(ge_card)
    if gn_card:
        lines.append(gn_card)
    # ONE block of LD cards, then ONE block of TL cards: NEC-2 drops an
    # earlier LD (or TL) group when another card splits them, silently —
    # measured on both engines, see _ld_cards. Never interleave these.
    lines.extend(_ld_cards(wires))
    lines.extend(_tl_cards(analysis, wires, feeds, ground_active))
    lines.extend(_ex_cards(wires, feeds, ground_active))
    lines.append("FR 0,{0:d},0,0,{1:.6f},{2:.6f}".format(npts, f1_mhz, dfrq))
    lines.append("XQ")
    lines.append("EN")

    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path, (f1, f2, npts), z0


def write_nec_farfield(analysis, solver, path, f_hz, npts=1, f2_hz=None,
                       engine=None):
    """Write a deck with an RP card (radiation pattern pass).

    ``npts`` > 1 sweeps ``f_hz`` .. ``f2_hz`` and NEC2 then emits one pattern
    per frequency FROM THE SAME RUN — measured 2026-08-06: 201 points gave 201
    pattern blocks in 7.18 s. Patterns across a whole sweep therefore cost one
    run, not N. ``npts=1`` emits the byte-identical single-frequency deck every
    existing caller and frozen gate depends on.

    Pattern grid: theta 0..180 deg step 2, phi cuts at 0 and 90 deg — matching the
    openEMS backend's far-field sampling so results are directly comparable.

    ``engine``: as for :func:`write_nec` — the same model, the same refusal.
    """
    wires, feeds, _ = build_wire_model_multi(analysis, solver, engine)

    lines = [
        "CM EMStudio generated NEC2 far-field deck",
        "CM analysis: {0}".format(analysis.Label),
        "CE",
    ]
    for i, w in enumerate(wires):
        lines.append(
            "GW {tag:d},{nseg:d},{x1:.6g},{y1:.6g},{z1:.6g},"
            "{x2:.6g},{y2:.6g},{z2:.6g},{rad:.6g}".format(
                tag=i + 1,
                nseg=w["nseg"],
                x1=w["p1"][0], y1=w["p1"][1], z1=w["p1"][2],
                x2=w["p2"][0], y2=w["p2"][1], z2=w["p2"][2],
                rad=w["radius"],
            )
        )
    ge_card, gn_card, ground_active = _ground_cards(solver)
    lines.append(ge_card)
    if gn_card:
        lines.append(gn_card)
    # The same order as write_nec, for the same reason (_ld_cards).
    lines.extend(_ld_cards(wires))
    lines.extend(_tl_cards(analysis, wires, feeds, ground_active))
    lines.extend(_ex_cards(wires, feeds, ground_active))
    if npts > 1 and f2_hz and f2_hz > f_hz:
        # linear sweep: NEC2 runs the RP card at every step of the FR card
        df_mhz = (float(f2_hz) - float(f_hz)) / 1e6 / (npts - 1)
        lines.append("FR 0,{0:d},0,0,{1:.6f},{2:.6f}".format(
            int(npts), f_hz / 1e6, df_mhz))
    else:
        lines.append("FR 0,1,0,0,{0:.6f},0.".format(f_hz / 1e6))
    # Free space: full sphere (theta 0-180 x phi 0-355, 5 deg) for 3-D balloons;
    # the phi=0/90 columns feed the 2-D cuts. Over ground the lower hemisphere is
    # below the earth, so sample only the upper hemisphere (theta 0-90).
    if ground_active:
        lines.append("RP 0,19,72,1000,0.,0.,5.,5.")
    else:
        lines.append("RP 0,37,72,1000,0.,0.,5.,5.")
    lines.append("EN")

    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path
