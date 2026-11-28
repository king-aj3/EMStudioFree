# SPDX-License-Identifier: LGPL-2.1-or-later
"""Antenna-to-antenna isolation / coupling matrix from NEC2 (co-site §5 phase A).

The device-level input to the co-site interference calculator: how much of one
antenna's power couples into another. For N wire antennas this is a multi-port MoM
solve. NEC2 has no direct impedance-matrix print, but the admittance matrix falls
out cleanly with the **Y-matrix method** (de-risked against the Balanis parallel-
dipole mutual-impedance table):

* drive antenna *i* with a 1 V source at its feed segment and leave every other
  antenna as a **continuous, unfed wire** — an unfed centre gap is a short, i.e.
  exactly the "all other ports shorted" boundary condition of the Y-parameters;
* read each antenna's feed-segment current from the CURRENTS AND LOCATION table →
  that is column *i* of the admittance matrix Y (``I_j = Y_ji`` when ``V_i = 1``);
* after N single-drive runs, invert Y → Z, then convert Z → S at the reference
  impedance. Isolation ``= -20*log10|S_ij|`` (dB).

Reciprocity (``Z_ij == Z_ji``) is exact and is used as a self-check. Free space by
default; the solver's GroundType is honoured (monopoles over ground). Qt-free and
FreeCAD-free: the wires are read through the geometry kernel
(``emstudio.geometry.kernel``, FreeCAD's ``Part`` inside FreeCAD), the sweep through
the run's-copy reader (``model.snapshot.freq_range_hz``) and the notes are said
through ``solvers.console`` (FreeCAD's Report view inside FreeCAD); the numerics are
plain numpy.

The drive decks are WIRES and feeds only: an analysis holding a lumped load
or a TransmissionLine is REFUSED in words (``query.loads_refusal``,
:func:`lines_refusal`) rather than solved without it — until v1.15.0 a line
joining two ports was silently absent from the matrix.

The result carries run NOTES from the same checks and wording Run Solver's
writer uses, applied to THIS model's own wires: a wire end drawn onto another
wire that NEC-2 leaves unconnected (``nec_writer.junction_report``), first,
then a base written onto the ground plane (``snap_to_ground``). They change
no card — every drive deck is byte for byte what it was without them. They
match Run Solver's notes word for word only where the two models are
segmented alike: here every port's edge gets an odd segment count and counts
as fed, Excited or not, and there is no thin-wire cap, so a note's segment
numbers and distances — and occasionally whether there is a note at all —
can differ from Run Solver's for the same drawing (measured, review
2026-10-20: a port left un-Excited, 11 segments here against Run Solver's 10,
puts a strap from its centre mid-segment here and on a segment end there).
Each note describes the deck it is printed beside.
"""
from __future__ import annotations

import math
import os

import numpy as np

from emstudio.objects import query
from emstudio.setup import solvers as solver_setup
from emstudio.solvers.base import (NEC2_TIMEOUT_S, SolverError, SolverJob,
                                   make_workdir, nec2_argv, nec2_engine)
from emstudio.solvers.nec2 import parser
from emstudio.solvers.nec2 import writer as nec_writer
from emstudio.solvers.nec2.runner import with_junction_notes

C0 = 299792458.0
MM_TO_M = 1e-3


class IsolationModelError(ValueError):
    """The analysis cannot be expressed as a multi-port NEC2 wire model."""


def lines_refusal(analysis):
    """Why the isolation matrix must refuse this analysis, in words naming
    every TransmissionLine object in it — or None when it holds none.

    ⚠ Until v1.15.0 the matrix walked past them in silence: its drive decks
    (:func:`_write_drive_deck`) carry no TL card, and nothing here reads
    that type, so the coupling came back for the antennas WITHOUT the line
    and was reported as complete — the same Z matrix, to the last digit, as
    with the line deleted. MEASURED (tl-line-on-fed-edge fix-up,
    2026-10-25, nec2c 1.3.1, 150 MHz) on two CROSSED dipoles with a port
    each — orthogonal and on each other's axis of symmetry, so they do not
    couple on their own (Z11 60.09 - j59.30, Z22 21.55 - j403.20 ohm) —
    joined by an ideal 300 ohm line 0.7 m long: Z12 = -2.0e-18 - j1.0e-17
    ohm, isolation 393.7 dB one way and 400.4 the other, with the line and
    without it alike. Every bit of their coupling would have been the
    line's; a pair that couples through space (the isolation gate's
    parallel half-wave dipoles half a wavelength apart, Z21 measured there
    -15.0 - j28.0 ohm on nec2c) is left with that alone.
    A line joining two antennas couples them directly; no figure from this
    model can say by how much. Refused in words, the way the Pro array
    drive (system/array_system.drive_array) and openEMS
    (solvers/openems/writer._tl_refusal) refuse a line — ANY line in the
    analysis, between two ported antennas or to an element with no port
    (an LPDA's feeder, a phasing line to a passive vertical), which the
    isolation gate checks both. One function, so the builder below and the
    two GUI buttons (System ▸ Antenna Isolation Matrix, and the co-site
    calculator's "From NEC2 matrix…") cannot word it differently. Pure: no
    FreeCAD GUI, no engine."""
    tls = query.get_transmission_lines(analysis)
    if not tls:
        return None
    return (
        "this analysis holds transmission line(s) {0}: an ideal line between "
        "two wire edges, which is NEC-2's TL card. The isolation matrix's "
        "drive decks carry no TL card, so it would solve the antennas "
        "WITHOUT the line and report their coupling as complete — the same "
        "matrix, to the last digit, as with the line deleted. An antenna "
        "fed through a line — an LPDA's feeder, a phasing line — cannot be "
        "one of its antennas yet. Run Solver's NEC-2 sweep models the line; for the coupling "
        "between antennas meant WITHOUT it, run the matrix on a copy of the "
        "analysis with the TransmissionLine object(s) removed.".format(
            ", ".join("'{0}'".format(getattr(t, "Label", "?")) for t in tls)))


def build_multiport_model(analysis, solver, f_hz=None, engine=None):
    """Collect the wires + the per-port (wire, feed-segment) map.

    Returns (wires, ports, f_hz). ``wires`` is a list of dicts
    {p1, p2, radius, nseg, key}, a port's wire also ``fed: True``; ``ports``
    is a list of {label, wire, feed_seg} (feed_seg is the 1-based local
    segment on that wire). Ports must sit on PEC wires; at least two are
    required.

    ``engine``: the NEC-2 engine the drive decks are for
    (``base.nec2_engine``) — ``"nec2++"`` also refuses the wires it would
    refuse as intersecting, as Run Solver's writer does; ``None`` keeps
    nec2c's rules alone (every caller before 2026-10-20).
    """
    # The run's-copy sweep reader — the very function the document class's
    # Analysis.freq_range_hz returns — and the geometry kernel: no FreeCAD
    # import here (the seam checks in tests/smoke.py hold this module to it).
    from emstudio.geometry import kernel
    from emstudio.model.snapshot import freq_range_hz

    # The drive decks below carry no LD cards, so a lumped load would be
    # silently absent from the Y/Z matrix. This builder is shared with the Pro
    # array drive chain, so the one refusal covers both.
    why = query.loads_refusal(
        analysis, "The multi-port NEC-2 model (isolation matrix / array "
                  "drive)",
        remedy="Remove the load(s), or run this on a copy of the analysis "
               "without them. Run Solver's NEC-2 sweep does model them.")
    if why:
        raise IsolationModelError(why)
    # ...and no TL card either: a line between the antennas would be absent
    # from the Y/Z matrix, silently (lines_refusal). Before anything is
    # built or run — the same place as the loads, for the same reason.
    why = lines_refusal(analysis)
    if why:
        raise IsolationModelError(why)

    f1, f2, _npts = freq_range_hz(analysis)
    f_hz = float(f_hz) if f_hz else f2
    seg_per_wl = max(10, int(solver.SegmentsPerWavelength))
    lam_min = C0 / max(f_hz, 1.0)

    wires = []
    key_to_wire = {}
    # sigma is carried for the LD cards the single-port writer emits; the
    # multi-port isolation model is PEC-only today, so it is unpacked and
    # ignored rather than silently dropped by a short tuple.
    for edge, radius_m, key, _sigma in nec_writer._iter_material_edges(analysis):
        if not nec_writer._is_straight(edge):
            raise IsolationModelError(
                "edge {0} is not straight; NEC2 wires must be line segments".format(key))
        # The NEC-2 writer's own read of a straight edge's ends (its first
        # vertex and its last; FreeCAD's ``[v.Point for v in Vertexes]``).
        ends = kernel.vertex_points(edge)
        v1, v2 = ends[0], ends[-1]
        p1 = (v1.x * MM_TO_M, v1.y * MM_TO_M, v1.z * MM_TO_M)
        p2 = (v2.x * MM_TO_M, v2.y * MM_TO_M, v2.z * MM_TO_M)
        length = math.dist(p1, p2)
        if length <= 0.0:
            continue
        nseg = max(3, int(math.ceil(length / lam_min * seg_per_wl)))
        if key not in key_to_wire:
            key_to_wire[key] = len(wires)
            wires.append({"p1": p1, "p2": p2, "radius": radius_m, "nseg": nseg,
                          "key": key})

    port_objs = query.get_ports(analysis)
    if len(port_objs) < 2:
        raise IsolationModelError(
            "isolation needs at least two ports (found {0})".format(len(port_objs)))

    ge_card, gn_card, ground_active = nec_writer._ground_cards(solver)
    port_wires = []
    for p in port_objs:
        key = nec_writer._port_edge_key(p)
        if key not in key_to_wire:
            raise IsolationModelError(
                "port '{0}' is not on any PEC wire".format(p.Label))
        widx = key_to_wire[key]
        # a fed wire needs an odd segment count for a true centre segment
        if wires[widx]["nseg"] % 2 == 0:
            wires[widx]["nseg"] += 1
        # Marked the way the single-port writer marks its fed wire, for ONE
        # reader: junction_report, whose note tells a wire end landing on the
        # feed segment "give the feed its own short edge". Without the mark it
        # says "make that point a vertex" instead — and splitting the fed edge
        # there MOVES the feed (a port feeds the edge it names at its centre,
        # or over ground at its base) — the forum shield-wire trap again.
        # Every port counts as fed: each is driven in one of the N decks. No
        # deck writer reads "fed" (the snap below is handed the fed set
        # explicitly), so no card changes.
        wires[widx]["fed"] = True
        port_wires.append((p, widx))
    # The two pre-run checks Run Solver's deck gets (solvers.nec2.writer), on
    # the finished segmentation: a base drawn a hair off the ground plane is
    # written ON it before the feed segment is read from its z, and a
    # connection nec2c cannot solve is refused rather than run once per port
    # (nec2c would exit 255 with nothing to read, or never finish).
    nec_writer.snap_to_ground(wires, ground_active,
                              fed={widx for _p, widx in port_wires})
    nec_writer.check_connections(wires, ground_active,
                                 nec_writer._edge_labels(analysis),
                                 error=IsolationModelError, engine=engine)
    ports = []
    for p, widx in port_wires:
        feed_seg = nec_writer._feed_segment(wires[widx], ground_active)
        ports.append({"label": p.Label, "wire": widx, "feed_seg": feed_seg})

    return wires, ports, (f_hz, ge_card, gn_card)


def ground_snap_notes(analysis, wires):
    """The run notes for the ends :func:`build_multiport_model` wrote onto the
    ground plane (``nec_writer.snap_to_ground``)."""
    return nec_writer.ground_snap_notes(nec_writer.ground_snap_report(
        wires, nec_writer._edge_labels(analysis)))


def wire_junctions(analysis, solver, wires):
    """The wire ends NEC-2 leaves UNCONNECTED although they are drawn onto
    another wire, in the model :func:`build_multiport_model` built —
    ``nec_writer.junction_report`` on these wires, exactly as Run Solver's
    writer calls it on its own: the deck's coordinates (after the ground
    snap, which can move an end), the solver's ground flag and the user's
    Labels.

    The ground flag is re-read from the solver here rather than returned by
    the builder (its return shape is shared with the Pro array chain and the
    gates): ``_ground_cards`` is a pure function of the solver's GroundType,
    the same call the builder makes. It matters twice: over a ground plane a
    port's feed is its BASE segment (so a wire ending there gets the feed
    advice, not the vertex one), and a grounded end is never "inside"
    anything."""
    return nec_writer.junction_report(
        wires, nec_writer._ground_cards(solver)[2],
        nec_writer._edge_labels(analysis))


def _echo_notes(notes):
    """Each note to the Report view, once — a dialog's copy is gone once it
    closes, and a scripted run has none. Through ``console.say``: inside
    FreeCAD the same ``FreeCAD.Console.PrintMessage`` call; with no FreeCAD,
    the report pane of a program that gives it one (``console.sink``), else
    nothing, as before."""
    from emstudio.solvers import console

    for n in notes:
        console.say("EMStudio: " + n + "\n")


def _write_drive_deck(wires, ports, drive_idx, f_hz, ge_card, gn_card, path):
    """Write a single-frequency deck that drives one port; others left continuous."""
    lines = ["CM EMStudio isolation drive deck (port {0})".format(drive_idx + 1), "CE"]
    for i, w in enumerate(wires):
        lines.append(
            "GW {tag:d},{nseg:d},{x1:.6g},{y1:.6g},{z1:.6g},"
            "{x2:.6g},{y2:.6g},{z2:.6g},{rad:.6g}".format(
                tag=i + 1, nseg=w["nseg"],
                x1=w["p1"][0], y1=w["p1"][1], z1=w["p1"][2],
                x2=w["p2"][0], y2=w["p2"][1], z2=w["p2"][2], rad=w["radius"]))
    lines.append(ge_card)
    if gn_card:
        lines.append(gn_card)
    port = ports[drive_idx]
    drive_tag = port["wire"] + 1
    lines.append("EX 0,{0:d},{1:d},0,1.,0.".format(drive_tag, port["feed_seg"]))
    lines.append("FR 0,1,0,0,{0:.9g},0.".format(f_hz / 1e6))
    lines.append("XQ")
    lines.append("EN")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def _feed_current(currents, wire_tag, feed_seg):
    """Complex current at the feed_seg-th (1-based) segment of a wire tag."""
    tags = currents["tag"]
    ivals = currents["i_complex"]
    order = [k for k in range(len(tags)) if int(tags[k]) == wire_tag]
    if len(order) < feed_seg:
        raise SolverError(
            "wire tag {0} has {1} segments, need feed segment {2}".format(
                wire_tag, len(order), feed_seg))
    return complex(ivals[order[feed_seg - 1]])


def z_to_s(z, z0):
    """N-port impedance matrix → scattering matrix at a common real reference z0."""
    n = z.shape[0]
    zn = z / float(z0)
    ident = np.eye(n, dtype=complex)
    return (zn - ident) @ np.linalg.inv(zn + ident)


def isolation_matrix(analysis, solver, f_hz=None, z0=50.0, workdir=None,
                     line_callback=None):
    """Extract the N-port isolation/coupling matrix for the analysis' antennas.

    Returns a dict: ``labels`` (list), ``freq_hz``, ``z`` (NxN complex ohms),
    ``s`` (NxN complex), ``isolation_db`` (NxN, -20log10|S_ij|; diagonal 0),
    ``reciprocity_err`` (max |Z_ij - Z_ji|), ``z0``, ``workdir``,
    ``junctions`` (:func:`wire_junctions`' records) and ``notes`` (plain-
    English run notes: the junction notes first, then the ground-snap
    notes — Run Solver's order — each also echoed once to the Report view).
    """
    info = solver_setup.find_backend("nec2")
    if not info.found:
        raise SolverError("nec2c not found.\n" + solver_setup.install_hint(info.backend))

    # nec2++ refuses a T or a crossing nec2c runs: judge the drive decks by
    # the engine that will run them, before the first of N runs starts.
    engine = nec2_engine(info.path, info.version)
    wires, ports, (f_hz, ge_card, gn_card) = build_multiport_model(
        analysis, solver, f_hz, engine=engine)
    # Judged on the finished model, as Run Solver's writer judges its deck:
    # the wires the drive decks below write, after the snap. Report only.
    junctions = wire_junctions(analysis, solver, wires)
    n = len(ports)
    workdir = make_workdir("emstudio_isolation_", base=workdir)

    y = np.zeros((n, n), dtype=complex)
    for i in range(n):
        deck = os.path.join(workdir, "drive_{0}.nec".format(i + 1))
        out = os.path.join(workdir, "drive_{0}.out".format(i + 1))
        _write_drive_deck(wires, ports, i, f_hz, ge_card, gn_card, deck)
        job = SolverJob(nec2_argv(info.path, deck, out), cwd=workdir,
                        line_callback=line_callback, report_file=out)
        try:
            job.run_blocking(timeout=NEC2_TIMEOUT_S)
        except SolverError as exc:
            # The junction notes beside the engine's own words, as Run
            # Solver's runner gives them (runner.with_junction_notes): a
            # failed drive run otherwise showed deck numbers only.
            noted = with_junction_notes(exc, job, junctions)
            if noted is exc:
                raise
            raise noted from exc
        currents = parser.parse_currents(out, f_hz)
        for j in range(n):
            # V_i = 1 V on port i, all others shorted -> I_j = Y_ji
            y[j, i] = _feed_current(currents, ports[j]["wire"] + 1,
                                    ports[j]["feed_seg"])

    z = np.linalg.inv(y)
    s = z_to_s(z, z0)
    with np.errstate(divide="ignore"):
        iso = -20.0 * np.log10(np.abs(s))
    np.fill_diagonal(iso, 0.0)
    reciprocity_err = float(np.max(np.abs(z - z.T)))
    # The junction notes FIRST, as runner.run orders them: one says the
    # structure solved is not the one drawn (a wire the drawing joins is loose
    # in every drive deck — measured, a shield drawn from a dipole's feed
    # point carried 7.5e-11 A against the dipole's 0.011 A), which qualifies
    # every number above and every note after it.
    notes = (nec_writer.junction_notes(junctions)
             + ground_snap_notes(analysis, wires))
    _echo_notes(notes)

    return {
        "labels": [p["label"] for p in ports],
        "freq_hz": f_hz,
        "z": z,
        "s": s,
        "isolation_db": iso,
        "reciprocity_err": reciprocity_err,
        "z0": float(z0),
        "workdir": workdir,
        "junctions": junctions,
        "notes": notes,
    }


def summary_text(result):
    """Human-readable isolation matrix + mutual impedances."""
    labels = result["labels"]
    iso = result["isolation_db"]
    z = result["z"]
    n = len(labels)
    short = [lab[:8] for lab in labels]
    L = ["Antenna isolation @ {0:.4g} MHz".format(result["freq_hz"] / 1e6),
         "Antennas: " + ", ".join(labels), "",
         "Isolation (dB, higher = better coupling loss):"]
    header = "  " + "".join("{0:>10}".format(s) for s in short)
    L.append(header)
    for i in range(n):
        row = "{0:<8}".format(short[i]) + "  "
        for j in range(n):
            row += "{0:>10}".format("—" if i == j else "{0:.1f}".format(iso[i, j]))
        L.append(row)
    L.append("")
    L.append("Self-impedance / mutual impedance (ohm):")
    for i in range(n):
        L.append("  {0}: Zii = {1:.1f}{2:+.1f}j".format(
            short[i], z[i, i].real, z[i, i].imag))
    for i in range(n):
        for j in range(i + 1, n):
            L.append("  {0}<->{1}: Z = {2:.1f}{3:+.1f}j".format(
                short[i], short[j], z[i, j].real, z[i, j].imag))
    L.append("")
    L.append("Reciprocity check (max |Zij-Zji|): {0:.2e}".format(
        result["reciprocity_err"]))
    for note in result.get("notes") or ():
        L.append("NOTE: " + note)
    return "\n".join(L)


def isolation_pairs_db(result):
    """Flatten an isolation result into ``{(i, j): isolation_dB}`` for i<j.

    Ready to hand to ``cosite.interference.analyze_site(isolation_db=...)``.
    """
    iso = result["isolation_db"]
    n = iso.shape[0]
    out = {}
    for i in range(n):
        for j in range(n):
            if i != j:
                out[(i, j)] = float(iso[i, j])
    return out
