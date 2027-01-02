# SPDX-License-Identifier: LGPL-2.1-or-later
"""openEMS backend orchestration: Prepare -> Solve -> Results.

The deck runs under the openEMS *venv* Python (never FreeCAD's interpreter), which
decouples EMStudio from FreeCAD's bundled-Python version differences (0.21 = 3.12
system, 1.1 AppImage = 3.11).
"""

from __future__ import annotations

import math
import os
import re

from emstudio.model import snapshot
from emstudio.post.sparams import (NonFiniteResultError, SweepResult,
                                   require_finite)
from emstudio.setup import solvers as solver_setup
from emstudio.solvers import console, progress
from emstudio.solvers.base import (SOLVE_LIMIT, GRID_PREFIX, SolverError, SolverJob,
                                   foreign_python_env, make_workdir)

from . import lumped, writer


#: What openEMS writes (to stderr, openems.cpp RunFDTD) when it stops at NrTS
#: with the field energy still above EndCriteria. Matched on this stable
#: middle of the sentence: the dB figure and the "Warning:" prefix around it
#: are formatted at run time.
_NRTS_HIT = "Max. number of timesteps was reached before the end-criteria"

#: The deck's own banner, which states the timestep cap it was written with.
_NRTS_RE = re.compile(r"EMStudio: starting openEMS run \(NrTS=(\d+), "
                      r"EndCriteria=([0-9.eE+-]+)\)")

#: openEMS's periodic progress line ends "|| Energy: ~7.62e-16 (-30.23dB)" —
#: the decay since the peak, MEASURED. ``setw(5)`` can pad the figure, so
#: whitespace is allowed inside the brackets.
_ENERGY_RE = re.compile(r"Energy:\s*~\s*\S+\s*\(-\s*([0-9.]+)\s*dB\)")

#: openEMS's SetupFDTD states the cap against the excitation pulse's own
#: length: "Max. number of timesteps: 1000 ( --> 0.364829 * Excitation signal
#: length)". Below 3 it warns itself; below 1 the pulse is not even finished.
_EXC_RATIO_RE = re.compile(r"Max\. number of timesteps:\s*\d+\s*\(\s*-->\s*"
                           r"([0-9.eE+-]+)\s*\*\s*Excitation signal length")

#: openEMS's own minimum, from the same SetupFDTD warning ("smaller than three
#: times the excitation"). Below it truncation is CERTAIN, measured or not.
_MIN_EXC_RATIO = 3.0

#: ...and when NrTS is shorter than the pulse itself openEMS CUTS the pulse
#: and then reports the ratio as 1 (measured on the patch at NrTS 1000:
#: "Requested excitation pusle would be 2741 timesteps ... Cutting to max
#: number of timesteps!" — "pusle" is openEMS's own spelling, matched loosely).
_PULSE_CUT_RE = re.compile(r"excitation pu\w*e would be (\d+) timesteps.*Cutting")

#: ⚠⚠ openEMS's words when it could not place a lumped element. They are a
#: WARNING to openEMS: it SKIPS the element (operator.cpp Calc_LumpedElements;
#: the RLC extension prints the same for series RLC), carries on, exits 0, and
#: the deck then prints "openEMS deck finished OK" over a port that was never
#: in the simulation. Measured on the forum J-pole (v0.37.0-rc1): "Operator::
#: Calc_LumpedElements(): Warning: Lumped Element snapping failed! Dimension
#: is: 0 skipping.  ID: 6 @ Property: port_resist_1", and an all-NaN
#: port_1.csv that loaded as a result. The property is named by openEMS's
#: python ports ('port_resist_<n>'), so the PORT NUMBER is in the line.
_LUMPED_FAULT_RE = re.compile(
    r"Lumped (?:Element|RLC) (?:snapping failed|with zero \(snapped\) length)"
    r".*@ Property: port_[A-Za-z]+_(\d+)")

#: ...and the summary CSXCAD prints after setup (WarnUnusedPrimitves) for
#: every primitive no part of the operator took: for a port that is its
#: excitation ('port_excite_<n>' — no source at all), its resistor
#: ('port_resist_<n>' — an unterminated port 2 makes S21 meaningless) or a
#: probe ('port_ut_<n>', MSL's 'port_ut_<n>A' — nothing measured). It is also
#: the ONLY report for a port outside the domain: openEMS prints no snapping
#: line for that case ("Snap_Dimension == -2 ... probably marked as unused").
#: ⚠ Only ``port_`` properties: an unused metal or field dump is not a port.
_UNUSED_PORT_RE = re.compile(
    r"Unused primitive \(type: \w+\) detected in property: "
    r"port_[A-Za-z]+_(\d+)[A-Za-z]*!")

#: The openEMS python binding's own words when SetupFDTD fails — after which
#: it RETURNS (openEMS.pyx Run) and the deck carries on into post-processing
#: on a run that never happened.
_SETUP_FAILED = "Run: Setup failed, error code"

#: The line openEMS prints once setup is complete and timestepping begins
#: (openems.cpp RunFDTD). Port faults are all printed BEFORE it, so this is
#: where a faulted run is stopped: every fault has been heard, and not one
#: timestep has been spent on a model without its port.
_ENGINE_START = "Running FDTD engine"


def fdtd_progress(line_callback):
    """The progress reader for one FDTD run: openEMS's own lines in, a
    fraction and a note out (progress.DecayProgress says how).

    A function of its own so that the gate drives THESE patterns with real
    openEMS lines. The first version's gate built its own copy of them, and
    a pattern broken here (one that never matches) passed it: the run then
    quietly fell back to counting to the cap, which is the fault this
    exists to end.
    """
    return progress.DecayProgress(
        line_callback,
        step_pattern=r"Timestep:?\s+(\d+)",
        decay_pattern=_ENERGY_RE.pattern,
        target_pattern=r"EndCriteria\s*=\s*([0-9.eE+-]+)",
        total_pattern=r"NrTS\s*=\s*(\d+)",
        note="Running FDTD", base=0.0, span=0.90)


class _DeckWatch(object):
    """Pass every line through to ``downstream`` and remember what it said.

    The runner needs facts it can only learn from the stream: the grid line
    the deck's preflight printed, and whether openEMS stopped at its timestep
    CAP instead of at the energy criterion. ⚠ That second one is not an error
    and openEMS still exits 0 — which is exactly why it has to be caught here:
    the run "finishes OK" and the S-parameters may come from a time signal cut
    off while the structure was still ringing.

    ⚠⚠ openEMS's own "Max. number of timesteps was reached" warning is NOT
    proof of truncation. RunFDTD starts with ``change = 1`` and re-measures
    the energy only inside its every-4-seconds progress block (openems.cpp),
    so a run shorter than ~4 s of wall time never measures it at all and
    prints the warning whatever the fields did. Hence the evidence ladder in
    :meth:`warning`: a WARNING when openEMS MEASURED a shortfall, or when the
    cap is under 3x the excitation pulse (truncation certain without any
    measurement — openEMS's own minimum); a NOTE when nothing was measured —
    never a claim the log cannot back.

    ⚠⚠ Since v1.14.0 it also hears openEMS DROP a port: a lumped element it
    could not snap to the grid, any port primitive left unused (the only sign
    of a port outside the domain), or a failed setup. Those are not notes but
    FAILURES (:meth:`fault_error`), and the run is aborted the moment
    timestepping starts, because openEMS itself only warns, exits 0, and
    leaves an all-NaN port file behind.
    """

    def __init__(self, downstream):
        self._down = downstream
        #: ``(timestep or None, openEMS line)`` once the field energy is NaN
        #: (or infinite): the run is aborted on the spot — see __call__.
        self.nan_energy = None
        #: The deck's lumped-load guard line, parsed (lumped.parse_guard_line)
        #: — what each load needs of the time step openEMS really uses.
        self.load_guard = None
        #: openEMS's own time step, from "FDTD timestep is: ..." (s).
        self.dt_actual = None
        #: Loads whose stability the ACTUAL time step breaks, found before
        #: the first timestep: [(property name, ratio, needed)]. The run is
        #: stopped and set up again with the measured step (_run_watched).
        self.dt_violations = []
        #: ``(load number, openEMS line)`` for every warning openEMS printed
        #: about a load: the element in the run is not the one typed.
        self.load_faults = []
        self.grid_line = None
        self.nrts = None
        self.end_criteria = None
        self.nrts_hit = False
        #: Last MEASURED energy decay in dB below the peak (positive), or None.
        self.last_decay_db = None
        #: NrTS as a multiple of the excitation pulse length, or None.
        self.exc_ratio = None
        #: Timesteps the pulse needed when openEMS had to CUT it, or None.
        self.pulse_needed = None
        #: ``(port_nr or None, openEMS line)`` for every fault that means a
        #: port is not in the simulation (or the setup itself failed).
        self.port_faults = []
        #: The SolverJob this watch serves, once the caller attaches it: a
        #: faulted run is ABORTED at the start of timestepping (see
        #: _ENGINE_START) instead of running to NrTS on a portless model.
        self.job = None
        self.stopped_for_fault = False

    def __call__(self, line):
        if line.startswith(GRID_PREFIX):
            self.grid_line = line
        elif line.startswith(lumped.GUARD_PREFIX):
            self.load_guard = lumped.parse_guard_line(line)
        elif lumped.NAN_ENERGY_RE.search(line):
            # ⚠⚠ A NaN (or infinite) field energy is never recoverable: every
            # number the run would produce is NaN. openEMS prints it from its
            # FIRST progress line, exits 0 and warns nothing; until v1.15.0
            # this watch read "-nan (- 0.00dB)" as a 0 dB decay, let the run
            # burn every remaining timestep (390 s for one 200,000-step
            # probe) and then blamed a port "never in the simulation". Stop
            # NOW, for every openEMS run, loaded or not.
            if self.nan_energy is None:
                m = re.search(r"Timestep:?\s+(\d+)", line)
                self.nan_energy = (int(m.group(1)) if m else None,
                                   line.strip())
                if self.job is not None:
                    self.job.abort()
        elif _NRTS_HIT in line:
            self.nrts_hit = True
        elif _ENGINE_START in line:
            if (self.port_faults or self.load_faults) and self.job is not None:
                # ⛳ Fail FAST. The forum J-pole at MeshResolution 60 would
                # otherwise have spent its full 30000 timesteps (and a
                # far-field transform) computing a model with no source.
                self.stopped_for_fault = True
                self.job.abort()
        elif _SETUP_FAILED in line:
            self.port_faults.append((None, line.strip()))
        elif "@ Property: load_" in line or "property: load_" in line:
            m = lumped.LOAD_FAULT_RE.search(line) or \
                lumped.LOAD_UNUSED_RE.search(line)
            if m:
                self.load_faults.append((int(m.group(1)), line.strip()))
        elif "Lumped" in line or "Unused primitive" in line:
            m = _LUMPED_FAULT_RE.search(line) or _UNUSED_PORT_RE.search(line)
            if m:
                self.port_faults.append((int(m.group(1)), line.strip()))
        elif "FDTD timestep is:" in line:
            m = lumped.TIMESTEP_RE.search(line)
            if m:
                self.dt_actual = float(m.group(1))
                # The deck guarded its loads with its own copy of openEMS's
                # time-step formula, exact without a dielectric. Here is the
                # step openEMS really uses: a load it breaks would go NaN, so
                # the run stops BEFORE the first timestep and is set up again
                # with this step (_run_watched).
                self.dt_violations = lumped.guard_violations(
                    self.load_guard, self.dt_actual)
                if self.dt_violations and self.job is not None:
                    self.job.abort()
        else:
            for rx, attr in ((_ENERGY_RE, "last_decay_db"),
                             (_EXC_RATIO_RE, "exc_ratio"),
                             (_PULSE_CUT_RE, "pulse_needed")):
                m = rx.search(line)
                if m:
                    try:
                        setattr(self, attr, float(m.group(1)))
                    except ValueError:
                        pass
                    break
            else:
                m = _NRTS_RE.search(line)
                if m:
                    self.nrts = int(m.group(1))
                    self.end_criteria = float(m.group(2))
        if self._down is not None:
            self._down(line)

    def fault_error(self, label="", loads=None):
        """A :class:`SolverError` naming the dropped port(s), a NaN field, or
        a load openEMS did not build as typed — or None.

        The headline says WHICH port and what that does to the result; the
        openEMS lines follow verbatim (at most six — every one names its
        property, so more add nothing), then what to look at in the model.
        ``loads`` is the deck's loads_info.json (or None), for the labels.
        """
        if self.nan_energy is not None:
            return SolverError(_nan_message(self.nan_energy, label, loads))
        if self.load_faults:
            names = _load_labels(loads)
            nrs = sorted({nr for nr, _ in self.load_faults})
            quoted = [ln for _, ln in self.load_faults][:6]
            return SolverError(
                "openEMS did not build load{s} {who}{lbl} as written, so the "
                "run would not describe the model (openEMS itself only warns "
                "and carries on).\nopenEMS said:\n  {lines}\nCheck that the "
                "load spans its gap from one conductor to the other, inside "
                "the simulation domain.".format(
                    s="s" if len(nrs) > 1 else "",
                    who=", ".join("'{0}'".format(names.get(n, "load_%d" % n))
                                  for n in nrs),
                    lbl=label, lines="\n  ".join(quoted)))
        if not self.port_faults:
            return None
        nrs = sorted({nr for nr, _ in self.port_faults if nr is not None})
        if nrs:
            head = (
                "openEMS could not place port{s} {ports}{lbl} on the FDTD grid "
                "and left {it} out of the simulation, so the run has no valid "
                "S-parameters (openEMS itself only warns and carries on to an "
                "all-NaN or meaningless result).".format(
                    s="s" if len(nrs) > 1 else "",
                    ports=", ".join(str(n) for n in nrs), lbl=label,
                    it="them" if len(nrs) > 1 else "it"))
            hint = (
                "Check that each port's edge runs across the feed gap from one "
                "conductor to the other, with both ends ON metal, along the "
                "port's Direction, and inside the simulation domain.")
        else:
            head = "openEMS setup failed{0}; the run did not happen.".format(label)
            hint = "See the openEMS output above for the reason."
        quoted = [ln for _, ln in self.port_faults][:6]
        return SolverError("{0}\nopenEMS said:\n  {1}\n{2}".format(
            head, "\n  ".join(quoted), hint))

    def _crit_db(self, solver):
        import math
        if self.end_criteria and self.end_criteria > 0:
            return 10.0 * math.log10(self.end_criteria)
        return float(getattr(solver, "EndCriteriaDB", -40.0))

    def _nrts_source(self, solver):
        """Where this run's NrTS came from, in words. ⚠ With a lumped
        load the deck's stability guard may have lowered the time step and
        raised NrTS by 1/t (lumped._ld_build), so the cap openEMS ran to is
        NOT the MaxTimesteps the user typed: "NrTS = 144928, from
        MaxTimesteps" sent the user looking for a setting that holds 60,000
        (review, 2026-10-21)."""
        t = (self.load_guard or {}).get("t")
        if t and 0.0 < t < 1.0:
            try:
                m = max(1000, int(getattr(solver, "MaxTimesteps", 0) or 0))
            except (TypeError, ValueError):
                m = "?"
            return ("MaxTimesteps {0} raised by 1/t = {1:.3g} because the "
                    "lumped-load stability guard lowered the time step to "
                    "t = {2:.3g} x openEMS's own".format(m, 1.0 / t, t))
        return "from MaxTimesteps"

    def warning(self, solver, label=""):
        """``("warning" | "note", text)`` for a run that hit NrTS, or None."""
        if not self.nrts_hit:
            return None
        n = self.nrts if self.nrts else "?"
        src = self._nrts_source(solver)
        crit = self._crit_db(solver)
        if self.last_decay_db is not None:
            return "warning", (
                "EMStudio: WARNING - openEMS stopped at its timestep limit{lbl} "
                "(NrTS = {n}, {src}) with the field energy last "
                "measured at -{dec:.1f} dB, short of EndCriteriaDB ({crit:.0f} "
                "dB). The S-parameters come from a truncated time signal and "
                "can be wrong, most of all near a sharp resonance. Raise "
                "MaxTimesteps and re-run.".format(
                    lbl=label, n=n, src=src, dec=self.last_decay_db,
                    crit=crit))
        if self.pulse_needed:
            return "warning", (
                "EMStudio: WARNING - openEMS had to CUT its excitation pulse"
                "{lbl}: the pulse alone needs {p:.0f} timesteps and "
                "MaxTimesteps allows {n}. The S-parameters come from a "
                "truncated time signal and are not to be trusted. Raise "
                "MaxTimesteps (openEMS asks for at least {mn:g} x the pulse) "
                "and re-run.".format(lbl=label, p=self.pulse_needed, n=n,
                                     mn=_MIN_EXC_RATIO))
        if self.exc_ratio is not None and self.exc_ratio < _MIN_EXC_RATIO:
            return "warning", (
                "EMStudio: WARNING - openEMS stopped at its timestep limit{lbl} "
                "(NrTS = {n}, {src}), only {r:.2g} x the length of "
                "its own excitation pulse - openEMS asks for at least {mn:g} x. "
                "The S-parameters come from a truncated time signal and are "
                "not to be trusted. Raise MaxTimesteps and re-run.".format(
                    lbl=label, n=n, src=src, r=self.exc_ratio,
                    mn=_MIN_EXC_RATIO))
        return "note", (
            "EMStudio: NOTE - openEMS ran all {n} timesteps{lbl} ({src}) "
            "without measuring the field energy: it measures only every ~4 s "
            "of run time and this run was shorter, so the EndCriteriaDB "
            "({crit:.0f} dB) decay was not confirmed. If S11 looks rippled or "
            "noisy, raise MaxTimesteps and re-run.".format(
                lbl=label, n=n, src=("MaxTimesteps" if src ==
                                     "from MaxTimesteps" else src),
                crit=crit))


def _phase_origin_mm(deck_path):
    """Where the far field's phase is referred to, as a MODEL point in mm.

    The deck hands openEMS ``CalcNF2FF(..., center=[x, y, z])`` in METRES (the
    middle of the simulation domain), and every far-field phase is measured
    from that point. The Dish Feed tab finds the feed's phase centre as a
    distance from it; without the point itself it could only say "12 mm in
    front of the pattern's phase origin", which nobody can find on a drawing.
    Read back from the deck that RAN, never recomputed, so it cannot disagree
    with the phases beside it; and read here, not written into the far-field
    meta file, so no shipped deck changes by a byte. None when the deck has no
    such line (no far field asked for) or cannot be read: the tab then keeps
    its plainer wording, which is right for a result whose origin is unknown.
    """
    import re
    try:
        with open(deck_path, "r", encoding="utf-8") as fh:
            m = re.search(r"CalcNF2FF\([^\n]*center=\[([^\]]+)\]", fh.read())
        if not m:
            return None
        xyz = [float(v) * 1e3 for v in m.group(1).split(",")]
    except (OSError, ValueError):
        return None
    return xyz if len(xyz) == 3 else None


def _note_directivity(result, solver):
    """Say in the result WHICH patterns are directivity, not gain, and why.

    The deck reports directivity (``eta_rad`` NaN in its far-field meta) where
    it cannot measure the radiation efficiency, and prints why — but only to
    the Report view, so the results dialog showed such a pattern under a
    "Gain" title with nothing on screen to say otherwise. Three cases, from the
    deck's own numbers, ONE line each listing every such frequency (an
    11-pattern sweep must not bury the banner under eleven):

    * the port accepted less of the incident power than this run measures the
      efficiency from (writer.accepted_floor) — a NOTE, first among the notes
      (the banner shows four): expected at a badly matched band edge;
    * the efficiency came out outside 0..1.05 although the port accepted
      enough — a WARNING: the port's numbers are not the accepted power there;
    * the radiated power is not positive (or the directivity is NaN) — a
      WARNING that the pattern is not even a directivity: noise, usually where
      the pulse has almost no energy. ⚠ Never the benign note (review,
      2026-11-08): a low share there says nothing about why it is NaN.
    """
    from . import writer

    floor = writer.accepted_floor(solver)
    db = float(getattr(solver, "EndCriteriaDB", -40.0))
    low, failed, dead = [], [], []
    for ff in getattr(result, "farfields", None) or ():
        m = getattr(ff, "meta", None) or {}
        eta = m.get("eta_rad")
        if eta is None or eta == eta:
            continue
        acc, d_dbi = m.get("accepted_frac"), m.get("directivity_dbi")
        p_rad, p_acc = m.get("p_rad_w"), m.get("p_acc_w")
        if d_dbi is None or d_dbi != d_dbi or p_rad is None or not (p_rad > 0):
            dead.append(ff.freq)
        elif acc is not None and not (acc >= floor):
            low.append((ff.freq, acc))
        else:
            failed.append((ff.freq, (p_rad / p_acc) if p_acc else float("nan")))
    if low:
        _add_meta_line(result, "notes", (
            "EMStudio: NOTE - the pattern{s} at {fl} {v} DIRECTIVITY, not gain: "
            "the port accepts only {al} of the incident power there, below the "
            "{fp:.3g} % this run measures radiation efficiency from (EndCriteriaDB "
            "{db:g} dB). The true gain is at or below it; each 20 dB deeper "
            "EndCriteriaDB lowers that share tenfold.").format(
                s="s" if len(low) > 1 else "", v="are" if len(low) > 1 else "is",
                fl=_freq_list([f for f, _a in low]),
                al=_items([_share(a) for _f, a in low]),
                fp=100.0 * floor, db=db), first=True)
    if failed:
        _add_meta_line(result, "warnings", (
            "EMStudio: WARNING - the pattern{s} at {fl} {v} DIRECTIVITY, not "
            "gain: the radiated and accepted power there give no efficiency "
            "between 0 and 1.05 (P_rad/P_acc = {r}), so none was applied. The "
            "true gain is at or below it.").format(
                s="s" if len(failed) > 1 else "", v="are" if len(failed) > 1 else "is",
                fl=_freq_list([f for f, _r in failed]),
                r=_items(["{0:.3g}".format(r) for _f, r in failed])))
    if dead:
        _add_meta_line(result, "warnings", (
            "EMStudio: WARNING - the pattern{s} at {fl} {v} not a valid "
            "directivity either: the radiated power the far-field transform "
            "found there is not positive — noise, usually where the excitation "
            "pulse has almost no energy. Ignore {it}.").format(
                s="s" if len(dead) > 1 else "", v="are" if len(dead) > 1 else "is",
                fl=_freq_list(dead), it="them" if len(dead) > 1 else "it"))


#: Frequencies a directivity note lists before it says "...".
_LIST_MAX = 6


def _items(texts):
    """At most :data:`_LIST_MAX` items, comma-separated, then ``...``."""
    return ", ".join(texts[:_LIST_MAX]) + (", ..." if len(texts) > _LIST_MAX else "")


def _freq_list(freqs):
    """``"1.44, 1.68 GHz"`` — at most :data:`_LIST_MAX`, then ``...``."""
    return _items(["{0:.4g}".format(f / 1e9) for f in freqs]) + " GHz"


def _share(acc):
    """An accepted share as a percentage; ``nan %`` says the port saw no power."""
    return "{0:.2g} %".format(100.0 * acc)


def _add_meta_line(result, key, text, first=False):
    """One line into ``result.meta[key]``, once; ``first`` puts it ahead of the
    others (the results banner shows four of each kind before counting)."""
    items = result.meta.setdefault(key, [])
    if text in items:
        return
    if first:
        items.insert(0, text)
    else:
        items.append(text)


def _load_labels(loads):
    """{load number: the user's label} from loads_info.json, or {}."""
    out = {}
    for rec in (loads or {}).get("loads") or ():
        try:
            out[int(rec["k"])] = str(rec["label"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def _read_loads_info(workdir):
    """The deck's loads_info.json (written before openEMS starts), or None."""
    import json

    path = os.path.join(workdir or "", lumped.INFO_FILE)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _nan_message(nan, label, loads):
    """The error for a run whose field energy went NaN.

    ⚠ Its geometry advice is the deck refusal's in substance
    (lumped._ld_build). The review round (2026-10-21) found the advice
    contradicting itself — the refusal said "draw its gap longer (more cells
    along it)", the manual "one cell keeps the part lumped" — and a few-kohm
    choke spread over three cells is exactly the msl_RL case whose read-out
    is NaN everywhere. openEMS's own rule: the cut cell's headroom grows
    with the gap's LENGTH, not with how many cells it is split into."""
    ts, line = nan
    head = ("openEMS's field energy is not a number (NaN){lbl} at {when}: the "
            "simulation became numerically unstable, so every result it "
            "would produce is NaN. EMStudio stopped it there instead of "
            "letting it run every remaining timestep.\nopenEMS said:\n  "
            "{line}\n").format(
                lbl=label, line=line,
                when=("timestep {0}, its first progress report".format(ts)
                      if ts is not None else "its first progress report"))
    recs = (loads or {}).get("loads") or ()
    if recs:
        who = "; ".join(
            "'{0}' ({1}, {2} on {3})".format(
                r.get("label"), r.get("load_type"),
                r.get("form", "?") + " element", r.get("edge"))
            for r in recs)
        guard = (loads or {}).get("guard")
        return head + (
            "This model holds lumped load(s): {who}. A high-impedance load in "
            "a small grid cell is the usual cause: openEMS cuts the cell's "
            "own capacitance below what its time step can carry.{g} Give the "
            "load more room: a longer gap (the gap's LENGTH is what counts, "
            "not how many grid cells it spans; one cell keeps the part "
            "lumped), a line instead of a box (more headroom, at the cost of "
            "the box's accuracy on a wide conductor), or a lower "
            "impedance.".format(
                who=who,
                g=(" EMStudio's stability guard was OFF for this run (a test "
                   "hook)." if guard == "off" else
                   " EMStudio's stability guard ran with a time-step factor "
                   "of {0:.3g}; this model needs more than it can tell from "
                   "the grid.".format(float((loads or {}).get("t", 1.0))))))
    return head + (
        "No lumped load is in this model. Look for a material with an "
        "extreme value (a huge permittivity, conductivity or permeability "
        "in a tiny cell) or an STL part openEMS could not read cleanly.")


#: Re-exported for every existing caller. The implementation LIVES in
#: ``emstudio.setup.solvers``, which is FreeCAD-free: a gate that only wants to
#: ask "is openEMS available?" must be able to do so without FreeCAD, or it
#: cannot skip cleanly — which is exactly why four openEMS gates were failing
#: instead of skipping. (Until 2026-11-02 this package itself pulled FreeCAD in,
#: ``writer`` -> ``objects.analysis``; it no longer does — the writer reads a
#: run's copy — but the lookup stays where it cannot come back.)
find_openems_python = solver_setup.find_openems_python


def _run_watched(job, watch, label=""):
    """``job.run_blocking`` — and a dropped port reported as exactly that.

    The watch is attached first, so a port fault STOPS the run as soon as
    openEMS starts timestepping (``_DeckWatch``); the abort then surfaces here
    as "solver run aborted", and the port error replaces it. A fault in a run
    that finished anyway (exit 0, which is what openEMS does) is raised too:
    exit status says nothing about whether the port was in the model.

    ⚠ LUMPED LOADS: the deck guards each load with its own copy of openEMS's
    time-step formula, exact on a grid with no dielectric. A substrate under
    the smallest cells makes openEMS's real step larger (2.10x measured at
    eps_r 4.4); the watch compares the two before the first timestep and
    stops the run if a load would go NaN at the real one. It is then set up
    ONCE more, with openEMS's measured step handed to the deck
    (lumped.LOAD_DT_ENV), so the guard is exact the second time. A second
    shortfall is an error, never a third run.
    Returns the job that completed (a retry replaces the one passed in).
    """
    watch.job = job
    for attempt in (0, 1):
        try:
            job.run_blocking(timeout=SOLVE_LIMIT)
        except SolverError as exc:
            if watch.dt_violations and attempt == 0 and \
                    not (job.aborted and watch.nan_energy) and \
                    _guard_retry_ok(watch):
                job = _retry_job(job, watch)
                continue
            err = watch.fault_error(label, _read_loads_info(job.cwd))
            if err is None and watch.dt_violations:
                err = SolverError(_dt_message(watch, label))
            if err is not None:
                raise err from exc
            raise
        break
    err = watch.fault_error(label, _read_loads_info(job.cwd))
    if err is not None:
        raise err
    return job


def _guard_retry_ok(watch):
    """True when a re-run with openEMS's measured step can fix the shortfall
    (the deck computed its own step; a deck already given the measured one
    that still falls short is an error, not a loop)."""
    return bool(watch.load_guard) and \
        watch.load_guard.get("src") == "replica" and \
        watch.dt_actual is not None and watch.load_guard.get("t", 0) > 0


def _retry_job(job, watch):
    """The same deck, run again with openEMS's measured time step (before
    any TimeStepFactor) for the guard; the watch is reset for it."""
    dt0 = watch.dt_actual / float(watch.load_guard["t"])
    env = dict(job.env or {})
    env[lumped.LOAD_DT_ENV] = "{0:.9e}".format(dt0)
    for attr, val in (("nan_energy", None), ("load_guard", None),
                      ("dt_actual", None), ("dt_violations", []),
                      ("load_faults", []), ("port_faults", []),
                      ("nrts_hit", False), ("last_decay_db", None),
                      ("stopped_for_fault", False)):
        setattr(watch, attr, val)
    # The progress bar learned its total from the first banner; the re-run
    # announces a larger one (a smaller step, NrTS raised by 1/t), so let it
    # learn again — it never moves backwards (StreamProgress keeps its last
    # fraction).
    down = getattr(watch, "_down", None)
    if isinstance(down, progress.StreamProgress):
        down._total = 0
    # Every setting of the first job carried over (decoding included: a
    # caller that needed errors="replace" for a path in the output needs it
    # on the re-run too), only the environment gains the measured step.
    new = SolverJob(job.cmd, cwd=job.cwd, env=env,
                    line_callback=job.line_callback,
                    env_filter=job.env_filter,
                    report_file=getattr(job, "report_file", None),
                    encoding=getattr(job, "encoding", None),
                    errors=getattr(job, "errors", None))
    watch.job = new
    try:
        new.line_callback(
            "EMStudio: re-running with openEMS's own time step for this "
            "model ({0:.4g} ps): the lumped-load guard's air value was too "
            "small for it.".format(dt0 * 1e12))
    except Exception:                                          # noqa: BLE001
        pass
    return new


def _dt_message(watch, label):
    """The error when even openEMS's measured time step leaves a load short."""
    v = watch.dt_violations
    return ("openEMS's time step for this model ({0:.4g} ps) is too large for "
            "lumped load property {1}{2}: it needs its cell's capacitance at "
            "{3:.3g} of the vacuum value and has {4:.3g}, so the run would go "
            "NaN. Give the load more room (a longer gap, a line instead of a "
            "box) or lower its impedance.".format(
                (watch.dt_actual or 0.0) * 1e12, v[0][0], label, v[0][2],
                v[0][1]))


def _below_cutoff(path, analysis):
    """``(port_nr, mode, cut-off Hz)`` when EVERY non-finite row of a result
    CSV lies at or below a waveguide port's cut-off, else None.

    ⚠⚠ Below its mode's cut-off openEMS's waveguide port returns NaN BY
    DESIGN (beta = sqrt(k^2 - kc^2) on a real array, see
    writer._waveguide_band), and the writer leaves those samples out of the
    deck's grid. This is the backstop for a deck that kept them anyway (one
    edited or re-run by hand, an older EMStudio's, a margin case): such a
    NaN must never be reported as "the port was never in the simulation" —
    the v1.14.0 review caught exactly that message on a WR-28 run whose
    port was fine and whose 18 samples above 21.08 GHz were all finite.
    None (never an exception) when the file cannot be re-read or the
    analysis has no waveguide port: the caller then keeps its own message.
    """
    import numpy as np

    if analysis is None:
        return None
    cuts = writer.waveguide_cutoffs(analysis)
    if not cuts:
        return None
    try:
        data = np.atleast_2d(np.loadtxt(path, delimiter=",", skiprows=1))
    except Exception:                                      # noqa: BLE001
        return None
    bad = ~np.all(np.isfinite(data), axis=1)
    if not bad.any() or not np.all(np.isfinite(data[:, 0])):
        return None
    worst = max(cuts, key=lambda c: c[2])
    # 1e-6 (21 kHz at WR-28's cut-off): far wider than the writer's own
    # 1e-9 margin, far narrower than a real sweep's step — so a NaN even one
    # sample above cut-off is NOT this case and keeps the dropped-port error.
    if float(np.max(data[bad, 0])) <= worst[2] * (1.0 + 1e-6):
        return worst
    return None


def _cutoff_error(what, exc, cut):
    """The SolverError for NaN samples that lie below a waveguide cut-off."""
    nr, mode, fc = cut
    return SolverError(
        "openEMS finished, but {0} has no number below {1:.4g} GHz ({2}). "
        "That is the {3} cut-off of waveguide port {4}: below it the mode "
        "does not propagate and openEMS's waveguide port returns NaN by "
        "design — the port itself is fine. Start the band above {1:.4g} GHz "
        "(EMStudio's own decks leave those samples out; this one kept them)."
        .format(what, fc / 1e9, exc, mode, nr))


def _load_port_csv(path, port_nr, label="", analysis=None):
    """``SweepResult.load_csv`` with a NaN result named for the user.

    ⚠ Until v1.14.0 an all-NaN ``port_<n>.csv`` LOADED: numpy parses 'nan'
    happily, and the run read "openEMS deck finished OK" (forum J-pole,
    2026-10-17). load_csv now refuses it; this says which port and why that
    usually happens — and, given the ``analysis``, tells a NaN below a
    waveguide port's cut-off apart from a port that was never there
    (:func:`_below_cutoff`).
    """
    try:
        return SweepResult.load_csv(path, meta={"backend": "openEMS"})
    except NonFiniteResultError as exc:
        cut = _below_cutoff(path, analysis)
        if cut is not None:
            raise _cutoff_error("the result for port {0}{1}".format(
                port_nr, label), exc, cut) from exc
        loads = _read_loads_info(os.path.dirname(path))
        if loads and loads.get("loads"):
            # A loaded model's NaN is most likely the load making the run
            # unstable (the watch stops a NaN energy at once, so this is the
            # backstop for a deck run without it) — never "the port".
            raise SolverError(
                "openEMS finished, but the result for port {0}{1} is not a "
                "number ({2}). This model holds lumped load(s) ({3}): a load "
                "that made the simulation unstable gives exactly this. Give "
                "it more room (a longer gap, a line instead of a box) or "
                "lower its impedance; if the loads are not the cause, check "
                "the port's ends reach the grid.".format(
                    port_nr, label, exc, ", ".join(
                        "'{0}'".format(r.get("label"))
                        for r in loads["loads"]))) from exc
        raise SolverError(
            "openEMS finished, but the result for port {0}{1} is not a "
            "number ({2}). That is what openEMS returns when the port was "
            "never in the simulation (its ends did not reach the grid, or it "
            "lies outside the domain) or carried no signal at all — the "
            "numbers cannot be used.".format(port_nr, label, exc)) from exc


def _load_s_column(path, label="", analysis=None):
    """One ``sparam_<to>_<from>.csv`` transmission column, refused if NaN
    (with the waveguide cut-off told apart, as in :func:`_load_port_csv`)."""
    import numpy as np

    data = np.atleast_2d(np.loadtxt(path, delimiter=",", skiprows=1))
    try:
        require_finite(path, freq=data[:, 0],
                       s=data[:, 1] + 1j * data[:, 2])
    except NonFiniteResultError as exc:
        cut = _below_cutoff(path, analysis)
        if cut is not None:
            raise _cutoff_error("a transmission term{0}".format(label), exc,
                                cut) from exc
        raise SolverError(
            "openEMS finished, but a transmission term{0} is not a number "
            "({1}) — a port of this run was not in the simulation."
            .format(label, exc)) from exc
    return data[:, 1] + 1j * data[:, 2]


def _copy_model_notes(result, deck):
    """The deck's model notes into ``result.meta["warnings"]`` / ``["notes"]``.

    What write_deck said about the MODEL — a reference that reached nothing,
    an STL openEMS will partly refuse, two materials tied on Priority, a
    part refinement had to leave coarse, a port touching no metal, sweep
    samples below a waveguide cut-off — went to the Report view at write
    time and into the deck's own output, where it scrolls away under the
    solver log. The results dialog shows these two lists beside the plots
    (results_dialog._add_run_notes), so the warning sits next to the number
    it qualifies. Read from the DECK (writer.deck_model_notes), the record
    each excitation of a FullSMatrix run carries too; an exact repeat — every
    excitation deck carries the same notes — is not added twice. Same keys,
    same tagged strings, as the timestep notes (:func:`_note_capped`), and
    after them. Not echoed through the line callback: the deck prints its
    notes when it runs, so the log already has them once.
    """
    for kind, text in writer.deck_model_notes(deck):
        items = result.meta.setdefault(
            "warnings" if kind == "warning" else "notes", [])
        if text not in items:
            items.append(text)


def _note_capped(result, watch, solver, line_callback, label):
    """Record and SAY that a run stopped at NrTS rather than at EndCriteria.

    A measured truncation goes into ``result.meta["warnings"]``, an
    unmeasured one into ``result.meta["notes"]`` (lists, so a FullSMatrix run
    can carry one per excitation), and either goes out through the line
    callback, which is the Report view in the GUI. Nothing changes about the
    result itself: the numbers are what openEMS produced; this is what they
    are worth.
    """
    found = watch.warning(solver, label)
    if not found:
        return
    kind, msg = found
    result.meta.setdefault("warnings" if kind == "warning" else "notes",
                           []).append(msg)
    if line_callback is not None:
        try:
            line_callback(msg)
        except Exception:                                  # noqa: BLE001
            pass                        # a broken log sink must not fail a solve


def _attach_loads(result, workdir, n_ports=1):
    """A loaded run's per-load facts into the result: the deck's grid notes
    (where each load landed, the capacitance across it, any time-step
    reduction) into ``result.meta["notes"]`` / ``["warnings"]``, the
    time-step factor the load guard applied as
    ``result.meta["openems_time_step_factor"]`` (the run's history is priced
    with it — run_gui.record_solve), and the per-load read-out as
    ``result.load_power`` (load_readout.build — the shared contract the
    NEC-2 read-out is built to as well), with its one note line and
    ``loads.csv`` in the run folder (:func:`_load_readout_outputs`, as the
    NEC-2 runner writes them). Nothing for a run with no load:
    ``result.load_power`` is then None. ``n_ports``: the analysis' port
    count (the read-out's remainder then names the other ports'
    terminations).

    A read-out that cannot be built at all (a probe file missing) is a
    WARNING on a result whose S-parameters are still good — never a
    silently absent table: the warning says the loads' numbers are missing.
    """
    from . import load_readout

    result.load_power = None
    info = _read_loads_info(workdir)
    if not info:
        return
    for text in info.get("notes") or ():
        key = "warnings" if str(text).startswith("EMStudio: WARNING") \
            else "notes"
        items = result.meta.setdefault(key, [])
        if text not in items:
            items.append(text)
    try:
        t = float(info.get("t", 1.0))
    except (TypeError, ValueError):
        t = 1.0
    if 0.0 < t < 1.0:
        result.meta["openems_time_step_factor"] = t
    try:
        result.load_power = load_readout.read_run(workdir, n_ports=n_ports)
    except (OSError, ValueError, KeyError, IndexError) as exc:
        result.meta.setdefault("warnings", []).append(
            "EMStudio: WARNING - the per-load current and power read-out "
            "could not be built ({0}); the S-parameters above do not depend "
            "on it.".format(exc))
        return
    chk = result.load_power["check"]
    if not all(chk["ok_per_freq"]):
        bad = sum(1 for ok in chk["ok_per_freq"] if not ok)
        # The hint is measured: a high-impedance load's band-top read-out
        # failed at 3 frequencies with the run stopped at -60 dB and at none
        # at -80 dB (the excitation is weakest at the band edges, so a
        # truncated signal shows there first; lumped_load_openems sg_on);
        # a sharp resonance of a high-Q load rings longest and is the other
        # place a truncated signal shows first. Across the whole band it is
        # a part spread over several cells (the multi-cell note).
        result.meta.setdefault("warnings", []).append(
            "EMStudio: WARNING - the per-load read-out failed its own check "
            "at {0} of {1} frequencies, which carry no number (NaN) rather "
            "than a wrong one: {2}. At a band edge, or at a sharp resonance "
            "of a high-Q load, the run usually stopped too early: a deeper "
            "EndCriteriaDB (e.g. -60 or -80 dB) clears it. Across the band, "
            "see the load's notes (a part spread over several grid cells is "
            "not lumped)."
            .format(bad, len(chk["ok_per_freq"]), chk["reason"]))
    # ...then what the NEC-2 runner writes from ITS read-out (AJ,
    # 2026-10-25: openEMS runs with loads get the same): the one "Loads at
    # ..." note line and loads.csv in the run folder.
    _load_readout_outputs(result, workdir, n_ports=n_ports)


def _s11_on_readout(lp, result):
    """|S11| at each of the read-out's OWN frequencies, from the run's
    port sweep — or None when the two lists are not the same frequencies
    (to the 1e-6 the read-out pairs its own probe files by,
    load_readout.build) or a value is not finite: then loads.csv's
    ``s11_abs`` stays empty and its header says "not available", rather
    than carry a number from another frequency, or a NaN."""
    try:
        f = [float(x) for x in result.freq]
        s = [abs(complex(x)) for x in result.s11]
    except (AttributeError, TypeError, ValueError):
        return None
    fl = [float(x) for x in lp["freq_hz"]]
    if len(f) != len(fl) or len(s) != len(f) or any(
            abs(a - b) > 1e-6 * max(1.0, abs(b)) for a, b in zip(f, fl)):
        return None
    if not all(math.isfinite(v) for v in s):
        return None
    return s


def _load_readout_outputs(result, workdir, n_ports=1):
    """The per-load read-out's two outputs, as the NEC-2 runner writes them
    (nec2.runner.read_load_power): the ONE "Loads at ..." line appended to
    ``result.meta["notes"]`` (the results pane shows it under the summary;
    echoed to the Report view as the NEC-2 notes are) and ``loads.csv`` in
    the run folder. The SAME functions on the same contract dict —
    emstudio.post.load_power.pattern_note (the frequency AND its words) and
    write_csv — so the two solvers' lines and files cannot drift apart, and
    the CSV is byte for byte what Results ▸ Loads ▸ Export CSV… writes at
    1 W. Until v1.15.0's integration only the NEC-2 runner wrote either: an
    openEMS run's loads were in the Loads tab and ``result.load_power``
    alone (AJ's ruling, 2026-10-25: parity).

    ``s11_abs`` (since 2026-10-26, the engine review's parity finding): on
    a run of an analysis with ONE port, the port's |S11| at each of the
    read-out's frequencies goes into the read-out — so loads.csv and the
    tab's Export CSV… both carry it, for forward power = delivered / (1 -
    |S11|^2), as a single-port NEC-2 run's do. With more ports it stays
    empty, as on NEC-2 ("single-port runs only", the file's header says):
    the header's one-port wording would not hold. :func:`_s11_on_readout`
    leaves it empty, too, where the port's sweep is not the read-out's
    frequency list.

    The note's frequency is the NEC-2 runner's: the sweep point
    ``result.pattern_frequency()`` names (the best match, or the band centre
    on a flat S11, in its own words), taken on the read-out's OWN frequency
    list — nearest it, never assumed to be the port file's index. A
    frequency the read-out's check refused carries no numbers: note_line
    then says "not shown" and why, write_csv leaves that row's value cells
    empty with the reason under ``refused`` — exactly the NEC-2 path's
    behaviour, from the same code.

    NON-FATAL, on purpose: the S-parameters, the far field and the Loads tab
    do not depend on either output, so a line or a file that cannot be made
    becomes a WARNING in ``result.meta["warnings"]`` (the dialog's amber
    channel, in this runner's "EMStudio: WARNING - " form), never a failed
    run. Nothing for a run with no read-out."""
    lp = getattr(result, "load_power", None)
    if not lp or not lp.get("loads"):
        return
    from emstudio.post import load_power

    if n_ports <= 1 and lp.get("s11_abs") is None:
        s11 = _s11_on_readout(lp, result)
        if s11 is not None:
            lp["s11_abs"] = s11
    try:
        note = load_power.pattern_note(lp, result)
    except Exception as exc:                                 # noqa: BLE001
        result.meta.setdefault("warnings", []).append(
            "EMStudio: WARNING - the per-load read-out's note line could not "
            "be made ({0}: {1}); Results > Loads still shows every frequency, "
            "and the S-parameters do not depend on it.".format(
                type(exc).__name__, exc))
    else:
        result.meta.setdefault("notes", []).append(note)
        try:
            # FreeCAD's Report view, or a FreeCAD-free program's (``console.say``).
            console.say("EMStudio: " + note + "\n")
        except Exception:                                    # noqa: BLE001
            pass                    # a broken log sink must not fail a solve
    try:
        load_power.write_csv(lp, os.path.join(workdir, "loads.csv"))
    except Exception as exc:                                 # noqa: BLE001
        result.meta.setdefault("warnings", []).append(
            "EMStudio: WARNING - loads.csv could not be written in the run "
            "folder ({0}: {1}); Results > Loads > Export CSV... writes the "
            "same table, and the S-parameters do not depend on it.".format(
                type(exc).__name__, exc))


def _analysis_port_numbers(analysis):
    """The port numbers this analysis carries, ascending.

    ⚠ These are the document's own ``PortNumber`` values, NOT ``1..N``. A user
    who deletes a port leaves 1 and 3 behind, and a loop over ``range(1, n+1)``
    would then ask the writer for a port 2 that does not exist and re-run port 1
    under the wrong label. Drive the numbers that are actually there.
    """
    from emstudio.objects import query

    return [int(p.PortNumber) for p in query.get_ports(analysis)]


def _add_excitations(analysis, solver, workdir, python, result, line_callback,
                     port_numbers):
    """Drive each remaining port in its own subdirectory and merge its column in.

    Kept as an EXTENSION of the single-excitation path rather than a rewrite of
    it: run 1 still writes exactly what it always did, in exactly the same
    place, so nothing about the default behaviour moves. Each later run lives in
    ``excN/`` because every run writes ``port_<n>.csv`` and a shared directory
    would have them treading on each other.

    From the run driving port k the NEW terms are Skk (that port's own
    reflection, in ``port_k.csv``) and the ``sparam_<to>_k.csv`` column. Terms
    an earlier run already produced are deliberately not re-read.

    ``port_numbers`` is every port EXCEPT the one run 1 drove — the caller owns
    that decision, because run 1's driven port comes from the document's own
    ``Excited`` flag and is not necessarily port 1.
    """
    import glob

    import numpy as np

    if not port_numbers:
        return
    for i, nr in enumerate(port_numbers):
        sub = os.path.join(workdir, "exc{0}".format(int(nr)))
        os.makedirs(sub, exist_ok=True)
        deck, _z0, driven = writer.write_deck(analysis, solver, sub,
                                              excite_port=int(nr))

        # The extra excitations share the last 8 % of the bar between them, so
        # a 4-port run does not reset the bar three times.
        frac = 0.92 + 0.08 * (i / float(len(port_numbers)))
        progress.report(line_callback, frac,
                        "Excitation {0} of {1} (port {2})".format(
                            i + 2, len(port_numbers) + 1, driven))
        watch = _DeckWatch(line_callback)
        job = SolverJob([python, deck], cwd=sub, line_callback=watch,
                        env_filter=foreign_python_env)
        label = " (excitation of port {0})".format(driven)
        job = _run_watched(job, watch, label)
        _note_capped(result, watch, solver, line_callback,
                     " on the excitation of port {0}".format(driven))

        own = os.path.join(sub, "port_{0}.csv".format(driven))
        if not os.path.isfile(own):
            raise SolverError(
                "openEMS excitation of port {0} produced no results file: {1}"
                .format(driven, own))
        rk = _load_port_csv(own, driven, label, analysis=analysis)
        _copy_model_notes(result, deck)
        if len(rk.freq) != len(result.freq) or not np.allclose(
                rk.freq, result.freq, rtol=1e-9):
            raise SolverError(
                "openEMS: excitation of port {0} swept different frequencies "
                "({1} vs {2} points) — every excitation must share one grid, "
                "and resampling here would fabricate the S-matrix."
                .format(driven, len(rk.freq), len(result.freq)))

        result.s_others[(driven, driven)] = np.asarray(rk.s11, dtype=complex)
        for path in sorted(glob.glob(os.path.join(sub, "sparam_*_*.csv"))):
            base = os.path.basename(path)[len("sparam_"):-len(".csv")]
            try:
                to_port, from_port = (int(t) for t in base.split("_"))
            except ValueError:
                continue
            result.s_others[(to_port, from_port)] = _load_s_column(
                path, " S{0}{1}{2}".format(to_port, from_port, label),
                analysis=analysis)
        result.meta["duration_s"] = (
            result.meta.get("duration_s", 0.0) + job.duration_s)
    result.meta["excitations"] = 1 + len(port_numbers)


def run(analysis, solver, workdir=None, line_callback=None, full_smatrix=False):
    """Run the full openEMS pipeline for an analysis. Returns a SweepResult.

    ``full_smatrix`` adds one FDTD run per remaining port, so the result carries
    the complete NxN S-matrix instead of the single column one excitation
    gives. openEMS solves one excitation per run by construction, so this is
    genuinely N simulations and roughly N times the time — required for a
    .sNp, because no assumption recovers Skk from a port-1 solve.
    """
    # The deck is written from a copy taken now, never the live document.
    analysis, solver = snapshot.take(analysis, solver)
    python = find_openems_python()
    if not python:
        info = solver_setup.find_backend("openems")
        # The Solver Setup path field (v1.15.0) is named FIRST: a user whose
        # openEMS python is not on any searched path can now pick it once in
        # the dialog, and the variable is the scripted route. Until then this
        # sentence pointed only at the variable — the review of the path
        # field's change found it (solver-path-field docs §8; that chain did
        # not own this file, so it was applied at the v1.15.0 integration).
        raise SolverError(
            "openEMS python environment not found.\n"
            + solver_setup.install_hint(info.backend)
            + "\n(or choose it in Setup ▸ Detect / Install Solvers, row 'openEMS "
              "Python' ▸ Browse…, or set EMSTUDIO_OPENEMS_PYTHON to a python "
              "with the openEMS module)"
        )

    workdir = make_workdir("emstudio_openems_", base=workdir)
    deck, z0, port_nr = writer.write_deck(analysis, solver, workdir)

    # A determinate bar from openEMS's own timestep counter. The TOTAL is
    # learned from a line the GENERATED DECK prints ("EMStudio: starting
    # openEMS run (NrTS=..., ...)"), so the runner never duplicates the
    # writer's `max(1000, int(solver.MaxTimesteps))` and the two cannot drift.
    #
    # VERIFIED AGAINST A LIVE RUN 2026-08-24 (openEMS v0.37.0-rc1, native
    # Windows console capture):
    #     [@        4s] Timestep:          585 || Speed:    6.2 MC/s ...
    # The real line has a COLON after "Timestep", which the original
    # documentation-derived pattern (r"Timestep\s+(\d+)") could never match —
    # exactly the silent no-report failure the old comment predicted, on every
    # platform, for as long as this bar has existed. `:?` accepts both the
    # measured line and the colon-less wording the docs show.
    #
    # FDTD gets 0..90 %; the far-field / near-field post-processing the deck
    # does afterwards is the last 10 %.
    # ⚠ DecayProgress, not the plain progress.StreamProgress it extends:
    # openEMS stops when the energy has decayed to EndCriteria, usually long
    # before NrTS, so "timestep / NrTS" made the dialog count down to the CAP
    # ("an hour left", then done in minutes: a user's report, 2027-01-01).
    # The stop is projected from the measured decay instead; until there is
    # a decay to project from, the figure is labelled as the upper limit.
    cb = fdtd_progress(line_callback)
    watch = _DeckWatch(cb if line_callback is not None else None)
    # ⚠ foreign_python_env: the deck runs under the openEMS VENV python, not
    # FreeCAD's. Inherited unfiltered, the 1.1.4 AppImage's PYTHONHOME killed
    # that interpreter before the deck's first line ("No module named
    # encodings", exit 1) — measured 2026-10-17 under --console. Only this
    # child is filtered; Windows' EMSTUDIO_OPENEMS_DLL_DIR passes through.
    job = SolverJob([python, deck], cwd=workdir, line_callback=watch,
                    env_filter=foreign_python_env)
    # ⚠ Not a bare run_blocking: openEMS exits 0 after DROPPING a port it
    # could not place, so the exit code cannot be the whole verdict.
    job = _run_watched(job, watch)
    progress.report(line_callback, 0.90, "Reading results")

    csv_path = os.path.join(workdir, "port_{0}.csv".format(port_nr))
    if not os.path.isfile(csv_path):
        raise SolverError("openEMS deck produced no results file: " + csv_path)
    result = _load_port_csv(csv_path, port_nr, analysis=analysis)
    result.meta.update(
        {"workdir": workdir, "duration_s": job.duration_s, "analysis": analysis.Label}
    )
    if watch.grid_line:
        # The preflight's own line — cells, GB needed, GB present — kept with
        # the result so a report or a bug report can quote what was solved.
        result.meta["fdtd_grid"] = watch.grid_line
    _note_capped(result, watch, solver, line_callback, "")
    _copy_model_notes(result, deck)
    _attach_loads(result, workdir,
                  n_ports=len(_analysis_port_numbers(analysis)) or 1)
    # (Touchstone is written at the end, once the port count is known.)

    # optional far field written by the deck (ComputeFarField)
    result.farfield = None
    result.farfields = []
    ff_path = os.path.join(workdir, "farfield_port_{0}.csv".format(port_nr))
    if os.path.isfile(ff_path):
        import glob as _glob

        import numpy as _np

        from emstudio.post.farfield import FarFieldResult

        # The deck writes directivity and radiation efficiency BESIDE the
        # pattern (see writer.py): the pattern CSV stays four columns because
        # post.farfield.load_csv and NEC2's save_csv both depend on that shape.
        # Carrying eta here is what lets a report say "gain 6.1 dBi at 94 %
        # efficiency" instead of quoting directivity and calling it gain.
        # ⛳ ONE META ROW PER PATTERN FREQUENCY, in the deck's own order, so a
        # multi-frequency run pairs each pattern with ITS OWN efficiency
        # instead of stamping the first one on all of them.
        meta_path = os.path.join(workdir,
                                 "farfield_meta_{0}.csv".format(port_nr))
        meta_rows = []
        if os.path.isfile(meta_path):
            meta_rows = list(_np.atleast_2d(
                _np.loadtxt(meta_path, delimiter=",", skiprows=1)))

        origin_mm = _phase_origin_mm(deck)

        def _meta_for(freq_hz):
            m = {"backend": "openEMS"}
            if origin_mm is not None:   # the Dish Feed tab names the focus by it
                m["phase_origin_mm"] = list(origin_mm)
            if not len(meta_rows):
                return m
            row = min(meta_rows, key=lambda r: abs(float(r[0]) - freq_hz))
            m.update({
                "directivity_dbi": float(row[1]),
                "eta_rad": float(row[2]),
                "p_acc_w": float(row[3]),
                "p_rad_w": float(row[4]),
            })
            if len(row) > 5:            # decks since 2026-11-08 (writer.accepted_floor)
                m["accepted_frac"] = float(row[5])
            return m

        # PatternFrequencies > 1 writes farfield_port_<n>_<k>.csv per frequency
        # and copies the middle one to the plain name. ``.farfield`` therefore
        # stays the single pattern every existing caller already reads — the
        # 2-D cuts, the 3-D balloon, the PDF report, horn_openems — and
        # ``.farfields`` is what the results dialog's picker needs.
        # ⚠ Sorted by FREQUENCY, not by filename: '_10' sorts before '_2'.
        numbered = _glob.glob(os.path.join(
            workdir, "farfield_port_{0}_*.csv".format(port_nr)))
        def _attach_pol(ff, pattern_path):
            # The deck writes the complex E_theta / E_phi beside each pattern
            # (farfield_pol_port_<n>[_<k>].csv). Absent = an older run folder,
            # or a frequency with no finite far field: the pattern simply has
            # no polarisation views. PRESENT BUT WRONG must not pass as
            # absent — load_polarization_csv raises on a grid or frequency
            # that is not this pattern's, and that is a deck bug to see.
            d, name = os.path.split(pattern_path)
            pol = os.path.join(d, name.replace("farfield_port_",
                                               "farfield_pol_port_", 1))
            if os.path.isfile(pol):
                try:
                    ff.load_polarization_csv(pol)
                except ValueError as exc:
                    raise SolverError(
                        "The far field's polarisation file does not belong to "
                        "its pattern, so the run's results cannot be trusted:"
                        "\n  {0}".format(exc))

        for path in numbered:
            ff = FarFieldResult.load_csv(path)
            ff.meta = _meta_for(ff.freq)
            _attach_pol(ff, path)
            result.farfields.append(ff)
        result.farfields.sort(key=lambda ff: ff.freq)

        default_ff = FarFieldResult.load_csv(ff_path)
        default_ff.meta = _meta_for(default_ff.freq)
        if result.farfields:
            # ⚠ THE SAME OBJECT, not an equal one. The plain-named CSV is a COPY
            # of one of the numbered files, so loading it separately would give
            # ``.farfield`` a twin that is equal to an entry of ``.farfields``
            # and is not it — and anything that pairs them by identity (a
            # picker index, a shared selection) would silently disagree. NEC2
            # takes the same care (``min(result.farfields, key=...)``).
            result.farfield = min(result.farfields,
                                  key=lambda ff: abs(ff.freq - default_ff.freq))
        else:
            _attach_pol(default_ff, ff_path)
            result.farfield = default_ff
            result.farfields = [default_ff]
        _note_directivity(result, solver)

    # optional transmission S-parameters (multi-port): sparam_<to>_<from>.csv
    import glob

    import numpy as np

    result.s_others = {}
    for path in sorted(glob.glob(os.path.join(workdir, "sparam_*_*.csv"))):
        base = os.path.basename(path)[len("sparam_"):-len(".csv")]
        try:
            to_port, from_port = (int(t) for t in base.split("_"))
        except ValueError:
            continue
        result.s_others[(to_port, from_port)] = _load_s_column(
            path, " S{0}{1}".format(to_port, from_port), analysis=analysis)

    # -- optional REMAINING excitations, for a complete N-port ---------------
    # Run 1 drove `port_nr` (the document's own Excited port, which need not be
    # port 1), so the runs still owed are every OTHER port. Subtracting the one
    # already driven is what keeps a 2-port at two solves rather than three.
    if full_smatrix:
        others = [nr for nr in _analysis_port_numbers(analysis) if nr != port_nr]
        _add_excitations(analysis, solver, workdir, python, result,
                         line_callback, others)

    # The order is decided by the DATA: .s1p for one excitation, .s2p once the
    # matrix is complete. Writing a fixed .s1p would have mislabelled the file
    # the moment full_smatrix produced four terms.
    n = result.max_complete_ports()
    result.write_touchstone(
        os.path.join(workdir, "port_{0}.s{1}p".format(port_nr, n)), n_ports=n)

    # optional near-field |E| map (NearFieldPlane)
    result.nearfield = None
    nf_path = os.path.join(workdir, "nearfield.npz")
    if os.path.isfile(nf_path):
        result.nearfield = dict(np.load(nf_path, allow_pickle=False))
    progress.report(line_callback, 1.0, "Done")
    return result
