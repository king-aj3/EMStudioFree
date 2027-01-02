# SPDX-License-Identifier: LGPL-2.1-or-later
"""NEC2 backend orchestration: Prepare -> Solve -> Results."""

from __future__ import annotations

import os

from emstudio.setup import solvers as solver_setup
from emstudio.solvers import console, progress
from emstudio.solvers.base import (NEC2_TIMEOUT_S, SolverError, SolverJob,
                                   current_cancel_scope, make_workdir,
                                   nec2_argv, nec2_engine)

from . import parser, pattern_band, writer

#: The marker that means "one sweep point is done", in NEC2's OUTPUT FILE.
#:
#: It must match the DATUM line and NOT the banner above it. nec2++ writes
#: BOTH for every point:
#:
#:     --------- FREQUENCY --------      <- banner, no ':' or '='
#:     FREQUENCY=  2.0000E+02 MHZ        <- the datum
#:
#: so a bare "FREQUENCY" counts twice per point and the bar reaches 100 % at
#: the halfway mark. Measured on a real 201-point deck: 402 occurrences of
#: "FREQUENCY", 201 of this pattern. The `[:=]` also covers both engines —
#: nec2c writes "FREQUENCY : ... MHz", nec2++ "FREQUENCY= ... MHZ" — which is
#: why parser.py uses the same discriminator to split result blocks.
#:
#: Exported so the validation gate can test the REAL pattern rather than a
#: copy of it that could drift.
FREQ_MARKER = r"FREQUENCY\s*[:=]"


def with_junction_notes(exc, job, junctions):
    """``exc`` (a failed NEC-2 run's SolverError), with the run's junction
    notes appended when the deck had any — or ``exc`` itself.

    The notes used to be built only AFTER a successful run, so the one run
    where they explain the most — the engine stopping on the model — showed
    nec2++'s "WIRE #1 INTERSECTS WIRE #2" in deck numbers and nothing in the
    user's names (audit, 2026-10-20). They change no verdict; they put the
    Labels, the point and the fix beside the engine's own words — after a
    failure exit or the time limit alike. Not for a run that was ABORTED
    (Cancel, or a cancelled pipeline): it says "aborted", and notes about
    the model under it would read as the cause of a stop the user asked for.
    """
    if not junctions or getattr(job, "aborted", False):
        return exc
    notes = writer.junction_notes(junctions)
    return SolverError(
        "{0}\n\nEMStudio's notes on the model it was given (from the deck, "
        "before the run):\n{1}".format(
            exc, "\n".join("  * " + n for n in notes)))


def read_load_power(result, deck, outfile, loads, engine, workdir, warnings):
    """Build ``result.load_power`` (:mod:`emstudio.post.load_power`) from
    the sweep's own output, write ``loads.csv`` beside ``port_1.csv``, and
    return the ONE note line for the results pane — or ``[]``.

    NON-FATAL, on purpose: every NEC-2 analysis with a load reaches here,
    not only Run Solver's — the Pro System Matching Designer's live sweep
    runs ``nec2.run`` on the document's own analysis (``_ingest_antenna``),
    loads included. (The Element Designer's verify documents are built from
    templates and hold no load; only the Lumped Load command makes one.) The
    impedance this run solved is right whatever happens to the read-out, so
    a read-out that cannot be built (an output it cannot read, a deck with
    no FR card) becomes a WARNING in ``warnings`` (the dialog's amber
    channel, ``meta["warnings"]``) with ``result.load_power`` left None —
    never a failed run. A frequency the run-time check refuses is refused
    INSIDE the object (amber in the Loads tab, a warning here)."""
    from emstudio.post import load_power

    try:
        import numpy as np

        lp = load_power.nec2_load_power(
            deck, outfile, loads, engine=engine, result_freq=result.freq,
            s11_abs=np.abs(result.s11))
        # The note's frequency is the SAME sweep point the pattern pass
        # uses, in pattern_frequency()'s own words: the best match on a
        # resonant sweep, the band centre on a flat one — where a bare
        # "(best match)" would be false, and flat S11 is exactly what a
        # heavily loaded antenna has (design review, 2026-10-20). One
        # helper for both runners (load_power.pattern_note), indexed here
        # by the sweep's own frequencies, as it always was.
        note = load_power.pattern_note(lp, result, result.freq)
        load_power.write_csv(lp, os.path.join(workdir, "loads.csv"))
    except Exception as exc:                                 # noqa: BLE001
        result.load_power = None
        warnings.append(
            "The per-load current / power read-out could not be built ({0}: "
            "{1}). Nothing else in this run depends on it — Zin, S11 and "
            "the patterns are as solved.".format(type(exc).__name__, exc))
        return []
    result.load_power = lp
    if not all(lp["check"]["ok_per_freq"]):
        warnings.append(
            "Load read-out: {0}. The run-time check compares the loads' "
            "total power with NEC-2's own STRUCTURE LOSS; a frequency that "
            "fails it shows no load numbers at all (Results > Loads).".format(
                lp["check"]["reason"]))
    return [note]


def run(analysis, solver, workdir=None, line_callback=None):
    """Run the full NEC2 pipeline for an analysis. Returns a SweepResult.

    Writes deck + results (CSV, Touchstone) into the working directory.
    """
    from emstudio.model import snapshot

    # The deck is written from a copy taken now, never the live document.
    analysis, solver = snapshot.take(analysis, solver)
    info = solver_setup.find_backend("nec2")
    if not info.found:
        raise SolverError(
            "nec2c not found.\n" + solver_setup.install_hint(info.backend)
        )

    # The engine decides what the deck may contain: nec2++ refuses a wire
    # that ends part-way along another, or crosses it, where nec2c runs it
    # (measured: 113 such decks). Named from the binary this run will start,
    # so the refusal below happens exactly when that engine would refuse.
    engine = nec2_engine(info.path, info.version)

    workdir = make_workdir("emstudio_nec2_", base=workdir)
    deck = os.path.join(workdir, "case.nec")
    outfile = os.path.join(workdir, "case.out")

    deck_report = {}
    _, sweep, z0 = writer.write_nec(analysis, solver, deck, report=deck_report,
                                    engine=engine)

    # A determinate bar, polled from NEC2's OUTPUT FILE — not from the line
    # callback, which can never work here: nec2++ writes ZERO bytes to stdout
    # and stderr (measured), putting everything in the -o file. That file IS
    # written incrementally (measured), so polling it gives a true fraction.
    #
    # The marker is the one parser.py already splits blocks on, so it is
    # verified against BOTH nec2c ("FREQUENCY : 3.0E+02 MHz") and nec2++
    # ("FREQUENCY=  3.0E+02 MHZ") wordings, and it deliberately does NOT match
    # the "--------- FREQUENCY --------" banner that precedes each one — the
    # file carries two "FREQUENCY" strings per point and only one is a datum.
    #
    # The sweep gets 90 % of the bar and the pattern pass the last 10 %: the
    # pattern is one frequency, but its RP evaluation over a full sphere is
    # not instant on a large model, and the bar should not sit at 100 % there.
    npts = int(sweep[2]) if sweep and len(sweep) > 2 else 0

    job = SolverJob(
        nec2_argv(info.path, deck, outfile),
        cwd=workdir,
        line_callback=line_callback,
        report_file=outfile,
    )
    with progress.FileWatcher(
            outfile, FREQ_MARKER, npts, line_callback,
            note="Sweeping {0} frequencies".format(npts) if npts
                 else "Sweeping",
            base=0.0, span=0.90):
        try:
            job.run_blocking(timeout=NEC2_TIMEOUT_S)
        except SolverError as exc:
            noted = with_junction_notes(exc, job, deck_report.get("junctions"))
            if noted is exc:
                raise
            raise noted from exc

    result = parser.parse_output(outfile, z0=z0)
    result.meta.update(
        {"workdir": workdir, "duration_s": job.duration_s, "analysis": analysis.Label}
    )
    if deck_report.get("excited"):
        result.meta["excited_ports"] = int(deck_report["excited"])
    if deck_report.get("thin_wire"):
        result.meta["thin_wire"] = deck_report["thin_wire"]
    notes = []
    if deck_report.get("junctions"):
        # A wire end drawn onto the MIDDLE of another wire's segment is not a
        # junction to NEC-2: the wire is loose there, the deck solves, and
        # the plots look complete (measured 2026-10-18: a shield wire from a
        # dipole's feed point carried 3e-11 A, and a choke on it changed Zin
        # by nothing). First in the list — it says the structure solved is
        # not the one drawn, which qualifies every note after it.
        result.meta["junctions"] = deck_report["junctions"]
        notes += writer.junction_notes(deck_report["junctions"])
    if deck_report.get("line_notes"):
        # A line end at the centre of an edge stacked on one standing on the
        # ground (writer.line_end_notes): the per-edge rule, said where it
        # surprises. Before the ground-snap notes, beside the junction ones:
        # both are about where the deck joins what the user drew.
        notes += deck_report["line_notes"]
    if deck_report.get("ground_snaps"):
        # A wire end drawn a hair off the ground plane was WRITTEN on it
        # (writer.snap_to_ground): the deck differs from the drawing by up to
        # 1 mm, and the note says where and why (as drawn, NEC-2 would have
        # left a base-fed whip floating — measured, Zin 56.9 - j3614 ohm
        # instead of 40.5 + j23.7).
        result.meta["ground_snaps"] = deck_report["ground_snaps"]
        notes += writer.ground_snap_notes(deck_report["ground_snaps"])
    warnings = []
    if deck_report.get("loads"):
        # WHERE each lumped load landed (wire, segment, feed or centre) and
        # its impedance, beside the numbers it changed — the results pane
        # shows meta["notes"]. A load is invisible in the plots themselves.
        result.meta["loads"] = deck_report["loads"]
        notes += writer.load_notes(deck_report["loads"], sweep)
        # ...and what each load CARRIES: current, voltage, power, share of
        # the delivered power, at every swept frequency (one note line; the
        # rest in Results > Loads and loads.csv). After the placement notes,
        # which it qualifies, and before the best-effort pattern pass.
        notes += read_load_power(result, deck, outfile, deck_report["loads"],
                                 engine, workdir, warnings)
    if warnings:
        # The dialog's amber channel (results_dialog._add_run_notes): what
        # the run-time check refused is shown beside the plots, never left
        # to a log.
        result.meta["warnings"] = (list(result.meta.get("warnings") or [])
                                   + warnings)
        # ...and in the Report view (``console.say``: FreeCAD's, or the report
        # pane of a program with no FreeCAD; nowhere in a plain-python gate).
        for w in warnings:
            try:
                console.say("EMStudio: WARNING - " + w + "\n", warning=True)
            except Exception:                                # noqa: BLE001
                pass                # a broken log sink must not fail a solve
    if notes:
        result.meta["notes"] = list(result.meta.get("notes") or []) + notes
        # ...and in the Report view, as the openEMS notes are: the dialog's
        # copy is gone once it closes, and a scripted run has no dialog.
        for n in notes:
            try:
                console.say("EMStudio: " + n + "\n")
            except Exception:                                # noqa: BLE001
                pass                # a broken log sink must not fail a solve
    result.save_csv(os.path.join(workdir, "port_1.csv"))
    result.write_touchstone(os.path.join(workdir, "port_1.s1p"))

    # second pass: radiation pattern at the best-match frequency (cheap for MoM)
    result.farfield = None
    progress.report(line_callback, 0.90, "Radiation pattern")
    result.farfields = []
    try:
        # ⚠ NOT min_s11(): on a FLAT band a bare argmin is mesh noise and the
        # reported frequency moves with the grid (the openEMS horn measured
        # 28.45 GHz at one mesh, 39.55 at another). pattern_frequency() is
        # the shared guard — argmin on a resonant sweep, the band CENTRE with
        # a surfaced note on a flat one. NEC2 lacked this until 2026-08-24;
        # the openEMS writer's own comment had named the gap out loud.
        f_ff, flat_note = result.pattern_frequency()
        if flat_note:
            progress.report(line_callback, 0.90, flat_note)
        # How many patterns the user asked for. 0 = one at the best match,
        # which is what every document produced before this existed.
        n_pat = int(getattr(solver, "PatternFrequencies", 0) or 0)
        f1, f2 = (float(sweep[0]), float(sweep[1])) if sweep else (f_ff, f_ff)
        # PatternFreqStart/Stop narrow the pattern pass to part of the sweep;
        # both 0 (the default, and every pre-0.91 document) keeps the sweep.
        f1, f2 = pattern_band.resolve_band(solver, f1, f2)
        multi = n_pat > 1 and f2 > f1
        ff_deck = os.path.join(workdir, "case_ff.nec")
        ff_out = os.path.join(workdir, "case_ff.out")
        if multi:
            # ONE extra run gives a pattern at every step of the FR card.
            writer.write_nec_farfield(analysis, solver, ff_deck, f1,
                                      npts=n_pat, f2_hz=f2, engine=engine)
        else:
            writer.write_nec_farfield(analysis, solver, ff_deck, f_ff,
                                      engine=engine)
        SolverJob(
            nec2_argv(info.path, ff_deck, ff_out),
            cwd=workdir,
            line_callback=line_callback,
            report_file=ff_out,
        ).run_blocking(timeout=NEC2_TIMEOUT_S)
        if multi:
            # parse_radiation_patterns() would pour every frequency into ONE
            # grid and silently return a pattern belonging to no frequency.
            result.farfields = parser.parse_radiation_patterns_all(ff_out)
            if not result.farfields:
                raise parser.NecParseError(
                    "pattern sweep produced no radiation-pattern blocks")
            # .farfield stays the SINGLE best-match pattern so that every
            # existing caller — the 2-D cuts, the 3-D balloon, the PDF report,
            # gui_smoke — is untouched by this feature.
            result.farfield = min(result.farfields,
                                  key=lambda ff: abs(ff.freq - f_ff))
        else:
            result.farfield = parser.parse_radiation_patterns(ff_out, f_ff)
            result.farfields = [result.farfield]
        result.farfield.save_csv(os.path.join(workdir, "farfield_port_1.csv"))
        # The field components beside it, under the name openEMS uses, so a
        # run folder reads the same whichever engine filled it.
        # ⚠ REMOVED when this run has none: a work folder is reused, and a
        # component file left from an earlier solve beside a new pattern is
        # two files that say they belong together and do not.
        pol_csv = os.path.join(workdir, "farfield_pol_port_1.csv")
        if result.farfield.has_polarization:
            result.farfield.save_polarization_csv(pol_csv)
        elif os.path.isfile(pol_csv):
            os.remove(pol_csv)
        # the same single-frequency output carries the current distribution
        result.currents = parser.parse_currents(ff_out, f_ff)
        # Per-frequency currents ride the same one-run output as the
        # patterns; the dialog scrubs them together. Single-frequency runs
        # get a one-entry list, so callers never branch.
        result.currents_all = parser.parse_currents_all(ff_out) or [result.currents]
        progress.report(line_callback, 1.0, "Done")
    except Exception as exc:  # noqa: BLE001 — far field is best-effort extra
        # ⚠ ...but a CANCEL is not a far-field failure. Until 2026-10-20 this
        # filed the abort away as meta["farfield_error"] and returned the
        # sweep as if the run had finished, so a caller that goes on to read
        # the document did so after the user said stop: the Element
        # Designer's Yagi verify (its LPDA branch has the same shape) went on
        # to write its own pattern deck from a document Cancel had already
        # closed (measured, 0.21.2: this pass's deck and then the
        # designer's, both ReferenceError "deleted object"). Under a
        # cancelled scope the run ends with the job's own "solver run
        # aborted" — whatever this pass failed with, since a pass cut short
        # by a Cancel can fail in more ways than the job's refusal, and a
        # stop is told by that message everywhere else. With no scope, or
        # one not cancelled, nothing changes: the sweep is still returned
        # with the reason the pattern is missing.
        scope = current_cancel_scope()
        if scope is not None and scope.cancelled:
            raise SolverError("solver run aborted") from exc
        result.meta["farfield_error"] = str(exc)
    return result
