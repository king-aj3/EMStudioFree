# SPDX-License-Identifier: LGPL-2.1-or-later
"""GUI solver execution: background thread + progress dialog + results plot.

Keeps the FreeCAD UI responsive while a backend runs. The solver pipeline executes in
a Python thread; a QTimer polls for completion; solver output lines stream to the
Report view. Cancel ASKS the run to stop (``base.CancelScope.cancel`` ->
``SolverJob.abort``, which only sets a flag); the run loop then ends the solver's
whole process tree (MPI ranks included), and the scope refuses the pipeline's next
launch. One process that tree stop cannot reach: on Windows' WSL route the
foamToVTK conversion runs inside the distro, outside the Windows process tree, so
the OpenFOAM layer also stops it there by name (``vtk_export.stop_in_wsl``).
⚠ Until 2026-10-20 this said "Cancel terminates the solver process", which was out
of date twice over: the stop is a request the run loop carries out (at its next
poll), and it reaches every process below the solver, not one.
"""

from __future__ import annotations

import sys
import threading
import time

try:
    from FreeCAD import Console
except ImportError:
    Console = None                  # no FreeCAD in this process: see below
try:
    from PySide import QtCore, QtWidgets
except ImportError:
    # ``PySide`` is FreeCAD's own wrapper module; outside FreeCAD the same
    # names come from PySide6. Inside FreeCAD the try always succeeds (0.21's
    # wrapper over PySide2, 1.x's over PySide6), so nothing there changes.
    from PySide6 import QtCore, QtWidgets

from emstudio.solvers.base import CancelScope, cancel_scope


class _LineConsole(object):
    """``FreeCAD.Console``'s three calls, for a process with no FreeCAD.

    Each message goes to ``sink(kind, text)`` — ``kind`` is "message",
    "warning" or "error" — or to stdout while no sink is set.
    ⚠ The solver's own lines arrive on the WORKER thread (``_Reporter``), so
    a sink must be safe to call from any thread: queue the text, never touch
    a widget from it.
    """

    sink = None

    def _put(self, kind, text):
        if self.sink is not None:
            self.sink(kind, text)
        else:
            sys.stdout.write(text)

    def PrintMessage(self, text):                              # noqa: N802
        self._put("message", text)

    def PrintWarning(self, text):                              # noqa: N802
        self._put("warning", text)

    def PrintError(self, text):                                # noqa: N802
        self._put("error", text)


if Console is None:
    Console = _LineConsole()


#: Last successful result per analysis Name. A solve is expensive and the
#: results dialog was ONLY reachable from the run that produced it — close it
#: and the numbers were gone until you paid for the whole solve again. Keeping
#: the object costs nothing (it is already in memory) and turns "Show Results"
#: into a lookup. In-process only: a FreeCAD restart clears it, which is
#: honest, because nothing is persisted to the document.
_LAST_RESULTS = {}


def remember_result(analysis, result):
    """Record a completed result so Show Results can reopen it."""
    key = getattr(analysis, "Name", None)
    if key and result is not None:
        _LAST_RESULTS[key] = result


def last_result(analysis):
    """The last result for this analysis in THIS session, or None."""
    return _LAST_RESULTS.get(getattr(analysis, "Name", None))


def forget_result(analysis):
    """Drop the result remembered for this analysis, if any.

    For a program that REPLACES its analysis with another (a project opened,
    an antenna rebuilt): the store is keyed by Name alone, and a new analysis
    usually has the old one's name, so without this the old model's numbers
    would be read back as the new model's — by Show Results, and by the
    assistant's interpret_results. Nothing in the workbench calls it: a
    FreeCAD document keeps its analysis objects, and a restart clears the
    store."""
    _LAST_RESULTS.pop(getattr(analysis, "Name", None), None)


class _JobState:
    def __init__(self):
        self.result = None
        self.error = None
        self.done = False
        self.abort_cb = None
        #: (done, total, note) from the worker, or None while unknown.
        self.progress = None
        self.t_start = time.time()


class _Reporter:
    """What a worker is handed to talk back with.

    It is CALLABLE, so every existing worker that just does ``log("...")``
    keeps working untouched — there are two dozen call sites and none of them
    needed changing. Workers that can say how far along they are call
    ``log.progress(done, total, note)`` and the dialog stops being a
    meaningless swinging bar.

    WHY: an indeterminate bar tells the user nothing except "not hung". On a
    job that can run for minutes — the centreline march over a large solid is
    the standard example — the two things worth knowing are how much is left
    and roughly how long that is. Both are cheap once the worker reports a
    fraction.
    """

    def __init__(self, state, prefix):
        self._state = state
        self._prefix = prefix

    def __call__(self, line):
        Console.PrintMessage("[{0}] {1}\n".format(self._prefix, line))

    def progress(self, done, total, note=""):
        """Report progress. ``total`` <= 0 means 'still unknown'."""
        try:
            self._state.progress = (float(done), float(total), str(note))
        except (TypeError, ValueError):
            pass


def _clock(seconds):
    """A duration a human reads at a glance: '45 s', '3 min 07 s', '1 h 12 m'."""
    seconds = max(0.0, float(seconds))
    if seconds < 60:
        return "{0:.0f} s".format(seconds)
    if seconds < 3600:
        return "{0:.0f} min {1:02.0f} s".format(seconds // 60, seconds % 60)
    return "{0:.0f} h {1:02.0f} m".format(seconds // 3600, (seconds % 3600) // 60)


def _eta_text(state, done, total, upper=False):
    """The four numbers AJ asked for: done, to go, elapsed, and the ETA.

    ``42% done  ·  58% to go  ·  elapsed 1 min 20 s  ·  about 2 min left``

    Elapsed is shown from the FIRST report — it is a measured fact and always
    honest. The ETA is not: it extrapolates, so it is withheld until there is
    enough evidence to be worth reading (3 s and 5 % done). An estimate
    offered at 1 % is off by whatever the first mesh happened to cost, and a
    number that swings from "8 hours" to "20 s" teaches the user to ignore
    the field. Better to show three true numbers and add the fourth when it
    means something.

    The ETA is also deliberately COARSE — rounded to 5 s, then whole minutes.
    A countdown re-rendered every 200 ms that ticks 97, 94, 96, 91 reads as
    broken even when it is perfectly accurate.

    ``upper``: the fraction is of the WORST case (an openEMS run before its
    energy has started to fall is measured against its timestep cap, which
    it will almost never reach), so the figure is "at most", never "about".
    Saying "about an hour" there and finishing in minutes is what a user
    reported on 2027-01-01.
    """
    pct = 0.0 if total <= 0 else max(0.0, min(1.0, done / total))
    elapsed = time.time() - state.t_start
    parts = ["{0:.0f}% done".format(pct * 100.0),
             "{0:.0f}% to go".format((1.0 - pct) * 100.0),
             "elapsed " + _clock(elapsed)]
    if elapsed < 3.0 or pct < 0.05 or pct >= 1.0:
        return "  ·  ".join(parts)
    remain = elapsed * (1.0 - pct) / pct
    word = "at most" if upper else "about"
    if remain < 10:
        eta = "a few seconds left"
    elif remain < 90:
        eta = "{0} {1:.0f} s left".format(word, round(remain / 5.0) * 5.0)
    elif remain < 3600:
        eta = "{0} {1:.0f} min left".format(word, remain / 60.0)
    else:
        eta = word + " " + _clock(remain) + " left"
    parts.append(eta)
    return "  ·  ".join(parts)


def _apply_progress(dlg, state, label):
    """Move the dialog from indeterminate to a REAL bar once numbers arrive."""
    p = state.progress
    if not p:
        return
    done, total, note = p
    if total <= 0:
        return
    if dlg.maximum() == 0:                   # first real report: switch modes
        dlg.setRange(0, 1000)
    dlg.setValue(int(max(0.0, min(1.0, done / total)) * 1000))
    head = note or label
    from emstudio.solvers import progress as _progress
    dlg.setLabelText("{0}\n{1}".format(
        head, _eta_text(state, done, total,
                        upper=_progress.is_upper_limit(note))))


def _remember_and_finish(state, parent, analysis):
    if state.error is None and state.result is not None:
        remember_result(analysis, state.result)
    _finish(state, parent, analysis)


#: Preference that mutes the pre-solve estimate dialog, like the Pattern
#: Frequencies prompt. Muting is per-user and never per-run: a user who has
#: seen it once should not have to keep dismissing it.
MUTE_PREF = "MuteSolveEstimate"


def confirm_solve_work(parent, backend, work, label="", extra=""):
    """Pre-solve estimate for a caller that knows its own work measure.

    ``extra``: a sentence about what the estimate leaves out (an openEMS
    analysis with lumped loads: see confirm_solve), shown under it.

    The parametric CFD dialogs have no analysis or solver object to read a size
    from — they are typed-in stacks — so they state their work directly. Those
    are also the LONGEST solves in the product (the CHT dialog's own docs say
    tens of minutes), which makes them the ones that most need asking first.
    """
    try:
        from emstudio.solvers import estimate as est

        params = None
        try:
            import FreeCAD as _FC
            params = _FC.ParamGet(est.PREF_GROUP)
            if params.GetBool(MUTE_PREF, False):
                return True
        except Exception:                                  # noqa: BLE001
            params = None

        hist = est.freecad_history()
        box = QtWidgets.QMessageBox(parent)
        box.setWindowTitle("EMStudio")
        box.setIcon(QtWidgets.QMessageBox.Information)
        box.setText("Run {0}?".format(label or backend))
        box.setInformativeText(
            "{0}{1}\n\nProgress is reported as a percentage with a live ETA "
            "once the solve is under way, and Cancel stops it.".format(
                est.describe(backend, work, hist),
                ("\n\n" + extra) if extra else ""))
        run_btn = box.addButton("Run solver", QtWidgets.QMessageBox.AcceptRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        mute = QtWidgets.QCheckBox("Don't ask again")
        # Offered only where it is KEPT: FreeCAD's preferences (``params``).
        # With no FreeCAD there is nowhere to keep it, and a tick would save
        # nothing — the next solve would ask again regardless.
        if params is not None:
            box.setCheckBox(mute)
        box.exec_()
        if params is not None and mute.isChecked():
            params.SetBool(MUTE_PREF, True)
        return box.clickedButton() is run_btn
    except Exception as exc:                               # noqa: BLE001
        Console.PrintWarning(
            "EMStudio: pre-solve estimate unavailable ({0}); running anyway.\n"
            .format(exc))
        return True


def record_solve_work(backend, work, seconds):
    """Remember a completed solve whose caller knows its own work measure."""
    try:
        from emstudio.solvers import estimate as est
        est.freecad_history().record(backend, work, seconds)
    except Exception:                                      # noqa: BLE001
        pass


def confirm_solve(parent, backend, analysis, solver_obj=None, label=""):
    """Show what this solve is expected to cost, and let the user back out.

    Returns True to proceed. Answers the question a user actually has before
    a long run — thirty seconds or forty minutes — using measured history and
    saying plainly when there is none. See :mod:`emstudio.solvers.estimate`
    for why it does not fall back to a cost model.

    Never blocks a solve on its own failure: anything unexpected here returns
    True, because a broken estimate must not stop work.
    """
    _say_left_out(backend, analysis)
    try:
        from emstudio.solvers import estimate as est

        params = None
        try:
            import FreeCAD as _FC
            params = _FC.ParamGet(est.PREF_GROUP)
            if params.GetBool(MUTE_PREF, False):
                return True
        except Exception:                                  # noqa: BLE001
            params = None

        return confirm_solve_work(parent, backend,
                                  est.work_of(analysis, solver_obj), label,
                                  extra=_load_guard_caveat(analysis,
                                                           solver_obj))
    except Exception as exc:                               # noqa: BLE001
        Console.PrintWarning(
            "EMStudio: pre-solve estimate unavailable ({0}); running anyway.\n"
            .format(exc))
        return True


def port_fix(analysis, names):
    """Turn TrimToAir on for the ports named (their object Names); returns
    the labels of those it switched. One loop for a FreeCAD document's ports
    and a run's plain copies alike: both take a plain attribute. On a
    FreeCAD document it is ONE undo step of its own ("Trim port to air")."""
    from emstudio.objects import query

    doc = getattr(analysis, "Document", None)
    tx = doc is not None and hasattr(doc, "openTransaction")
    if tx:
        doc.openTransaction("Trim port to air")
    done = []
    try:
        for port in query.get_ports(analysis):
            if str(getattr(port, "Name", "")) in names:
                port.TrimToAir = True
                done.append(str(getattr(port, "Label", "") or port.Name))
    except Exception:
        if tx:
            doc.abortTransaction()
        raise
    if tx:
        doc.commitTransaction()
    return done


def _ask_ports(parent, found, fixable):
    """The dialog itself: "fix" | "run" | "cancel"."""
    ports = sorted({f["nr"] for f in found})
    texts = ["Port {0}: {1}".format(f["nr"], _port_words(f["text"]))
             for f in found]
    cured = sorted({f["nr"] for f in found if f["fixable"]})
    box = QtWidgets.QMessageBox(parent)
    box.setWindowTitle("EMStudio — check the port before running")
    box.setIcon(QtWidgets.QMessageBox.Warning)
    box.setText("A port needs attention before this run." if len(ports) == 1
                else "{0} ports need attention before this run.".format(len(ports)))
    tail = ""
    if fixable:
        tail = ("\n\nFix it: the run uses only the part of the line that is "
                "in air (TrimToAir is turned on for port {0}; your drawing "
                "is not changed).".format(", ".join(str(n) for n in cured)))
        if len(cured) < len(ports):
            # said BEFORE the click: Fix it does not cure a shorted port,
            # and the question comes back for those
            tail += (" It cannot cure port {0}: that one is asked about "
                     "again.".format(", ".join(str(n) for n in ports
                                               if n not in cured)))
    box.setInformativeText("\n\n".join(texts) + tail)
    fix_btn = (box.addButton("Fix it", QtWidgets.QMessageBox.AcceptRole)
               if fixable else None)
    run_btn = box.addButton("Run anyway", QtWidgets.QMessageBox.DestructiveRole)
    cancel_btn = box.addButton(QtWidgets.QMessageBox.Cancel)
    # Enter takes the SAFE answer: the cure when there is one, else Cancel —
    # never "run a model the check just called wrong".
    box.setDefaultButton(fix_btn if fix_btn is not None else cancel_btn)
    box.exec_()
    hit = box.clickedButton()
    return ("fix" if fix_btn is not None and hit is fix_btn
            else "run" if hit is run_btn else "cancel")


def confirm_ports(parent, analysis, solver_obj, ask=None):
    """openEMS: say what is wrong with a lumped port BEFORE the run, and
    offer the cure. Returns True to go on with the solve.

    WHY (2026-12-31). A port line that metal shorts returns |S11| = 1; one
    drawn a little way into the metal returns a plausible, WRONG match
    (0.6 mm too far: -27 dB became -15 dB, measured). Both were caught by
    the deck writer — as a line in the notes of a run that had already cost
    its hour. The user those warnings were written for asked for the check
    "before running", and the owner's rule for it is: warn first, then offer
    to change it, ignore it or cancel.

    * "Fix it" (offered only when a line is merely dug in at an end): turns
      on those ports' TrimToAir, so the run uses the in-air part of each
      line. The drawing is not edited; the switch is in the port's
      properties and can be turned off again. ⚠ Then the model is CHECKED
      AGAIN: a second port that metal shorts is not cured by this, and the
      first version ran straight on with a port the same dialog had just
      called shorted (the one review round). What is still wrong is asked
      about once more, with no fix on offer.
    * "Run anyway": the run goes ahead as drawn; its notes repeat the
      warnings.
    * Cancel: nothing runs.

    ``ask(texts, fixable) -> "fix" | "run" | "cancel"`` replaces the dialog
    (the gates drive it that way). The CHECK never blocks a solve on its own
    failure — a model it cannot read is left to the run, which refuses it in
    its own words — but a failure AFTER the user answered Fix it stops the
    run: "fix" must never turn into a run of the line as drawn.
    """
    try:
        from emstudio.solvers import estimate as est

        if (str(getattr(solver_obj, "EMStudioType", "") or "")
                != est.OPENEMS_SOLVER_TYPE):
            return True
        from emstudio.solvers.openems import writer

        found = writer.port_findings(analysis)
    except Exception as exc:                               # noqa: BLE001
        Console.PrintWarning(
            "EMStudio: pre-run port check unavailable ({0}); running "
            "anyway.\n".format(exc))
        return True
    for _round in range(2):             # the question, then at most one more
        if not found:
            return True
        fixable = sorted({f["name"] for f in found if f["fixable"] and f["name"]})
        if ask is not None:
            choice = ask(["Port {0}: {1}".format(f["nr"], _port_words(f["text"]))
                          for f in found], bool(fixable))
        else:
            try:
                choice = _ask_ports(parent, found, bool(fixable))
            except Exception as exc:                       # noqa: BLE001
                Console.PrintWarning(
                    "EMStudio: pre-run port question unavailable ({0}); "
                    "running anyway.\n".format(exc))
                return True
        if choice == "run":
            return True
        if choice != "fix" or not fixable:
            return False
        try:
            done = port_fix(analysis, fixable)
            Console.PrintMessage(
                "EMStudio: TrimToAir turned on for {0}: the run uses only "
                "the part of the port line that is in air.\n".format(
                    ", ".join("'{0}'".format(d) for d in done)))
            found = writer.port_findings(analysis)
        except Exception as exc:                           # noqa: BLE001
            Console.PrintError(
                "EMStudio: the port could not be fixed ({0}); nothing was "
                "run.\n".format(exc))
            return False
    return not found


def _port_words(text):
    """A finding's text without its leading "port N" — the dialog numbers
    each line itself: "port 1's line runs ..." -> "its line runs ...",
    "port 2 lies ON ..." -> "it lies ON ..."."""
    import re

    m = re.match(r"^port \d+('s line)?\s+", text)
    if not m:
        return text
    return ("its line " if m.group(1) else "it ") + text[m.end():]


def _say_left_out(backend, analysis):
    """Print what this run leaves out (query.left_out_note) to the Report
    view, for the backends whose own notes do not carry it.

    Here because confirm_solve is the one call every GUI solve makes, in the
    workbench and outside FreeCAD alike, BEFORE its "don't ask again"
    short cut. openEMS is passed over: its deck writer puts the same note
    first among the run's notes (and so in the results dialog), and a second
    copy would only bury the first. Never stops a solve."""
    try:
        if str(backend).lower().startswith("openems"):
            return
        from emstudio.objects import query

        note = query.left_out_note(analysis)
        if note:
            Console.PrintWarning(note + "\n")
    except Exception:                                      # noqa: BLE001
        pass


def _load_guard_caveat(analysis, solver_obj):
    """The sentence the openEMS estimate needs when the analysis holds a
    lumped load, else "".

    ⚠ The estimate is priced from the grid alone (estimate.openems_work),
    and a load's time-step factor t is known only once the deck has the
    final grid (lumped._ld_build): a guarded series load runs 1/t as many
    timesteps — up to 4 x (t >= 0.25; 2.4 x measured at t = 0.414 in
    lumped_load_openems). Said here rather than guessed (review,
    2026-10-21: the dialog quoted such a run at a fraction of its length)."""
    try:
        from emstudio.objects import query
        from emstudio.solvers import estimate as est

        if (str(getattr(solver_obj, "EMStudioType", "") or "")
                != est.OPENEMS_SOLVER_TYPE or not query.get_loads(analysis)):
            return ""
    except Exception:                                      # noqa: BLE001
        return ""
    return ("This analysis holds lumped load(s). A high-impedance series "
            "load can need a smaller time step — up to 4 x this run's "
            "length (EMStudio's stability guard; the run's notes say by how "
            "much) — which this estimate does not include.")


def record_solve(backend, analysis, solver_obj, result):
    """Remember how long a completed solve took, for the next estimate.

    Best effort by construction — a result with no duration, or an unwritable
    preference, simply teaches it nothing.

    ⚠ An openEMS run whose lumped-load guard lowered the time step to t
    (``meta["openems_time_step_factor"]``, runner._attach_loads) ran 1/t as
    many timesteps as its grid alone implies. Recorded at the grid's work it
    would teach the history that this grid costs up to 4 x what it does, and
    quote that to the next run of the same size with no load — the "priced
    like a fraction of itself" trap estimate.py's docstring warns about, in
    reverse. So it is recorded at its REAL work, the grid's / t.
    """
    try:
        from emstudio.solvers import estimate as est

        meta = result.meta or {}
        secs = meta.get("duration_s")
        work = est.work_of(analysis, solver_obj)
        try:
            t = float(meta.get("openems_time_step_factor") or 1.0)
        except (TypeError, ValueError):
            t = 1.0
        if 0.0 < t < 1.0:
            work = work / t
        est.freecad_history().record(backend, work, secs)
    except Exception:                                      # noqa: BLE001
        pass


def run_solver_gui(analysis, solver_obj, run_fn, parent=None):
    """Run ``run_fn(analysis, solver_obj, line_callback)`` off the GUI thread.

    Shows an indeterminate progress dialog with Cancel; on success opens the
    SweepResultsDialog.
    """
    backend = str(getattr(solver_obj, "Backend", "") or
                  getattr(solver_obj, "Label", "solver"))
    # A port metal shorts, or a line dug into it: asked FIRST, before the
    # "how long will it take" box — nobody should weigh the cost of a run
    # that the check already knows is wrong.
    if not confirm_ports(parent, analysis, solver_obj):
        Console.PrintMessage("EMStudio: solve cancelled at the port check, "
                             "before it started.\n")
        return _JobState()
    if not confirm_solve(parent, backend, analysis, solver_obj,
                         label=getattr(solver_obj, "Label", backend)):
        Console.PrintMessage("EMStudio: solve cancelled before it "
                                     "started.\n")
        return _JobState()

    state = _JobState()
    # ⚠ Until 2026-10-18 nothing set abort_cb, so Cancel closed this dialog
    # and printed "canceled by user" while the solver ran on — and the
    # confirm box above says "Cancel stops it". The SolverJobs are created
    # deep in the backend runners, out of reach from here; every one started
    # on the worker thread registers with this scope instead, and cancel()
    # stops it and refuses the pipeline's next run (see base.CancelScope).
    scope = CancelScope()
    state.abort_cb = scope.cancel

    line_cb = _Reporter(state, "solver")

    def work():
        try:
            with cancel_scope(scope):
                state.result = run_fn(analysis, solver_obj, line_cb)
            record_solve(backend, analysis, solver_obj, state.result)
        except Exception as exc:  # noqa: BLE001 - surfaced to the user below
            state.error = exc
        finally:
            state.done = True

    dlg = QtWidgets.QProgressDialog(
        "Running {0}…".format(solver_obj.Label), "Cancel", 0, 0, parent
    )
    dlg.setWindowTitle("EMStudio")
    dlg.setWindowModality(QtCore.Qt.WindowModal)
    dlg.setMinimumDuration(0)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()

    timer = QtCore.QTimer(dlg)

    def poll():
        # ⚠ Cancel is read FIRST, and progress is never applied after it.
        # QProgressDialog.cancel() resets the dialog, so the next setValue()
        # SHOWED IT AGAIN — a frozen window-modal "Running…" over FreeCAD
        # until a second Cancel — and a tick reaching the maximum
        # auto-reset the cancel flag, losing the Cancel (review, 2026-10-19).
        if dlg.wasCanceled():
            timer.stop()
            state.abort_cb()
            dlg.close()
            Console.PrintWarning("EMStudio: solver run canceled by user.\n")
            return
        if state.done:
            timer.stop()
            dlg.reset()
            dlg.close()
            _remember_and_finish(state, parent, analysis)
            return
        _apply_progress(dlg, state, "Running {0}".format(solver_obj.Label))

    timer.timeout.connect(poll)
    timer.start(200)
    dlg.show()
    return state


def run_generic_gui(label, run_fn, on_success, parent=None,
                    on_error=None, on_cancel=None, on_cancel_done=None):
    """Run ``run_fn(None, None, line_cb)`` off the GUI thread with a progress dialog.

    On success calls ``on_success(result)``; on error shows a message box. Used for
    non-solver background work (e.g. FastHenry current-sharing sweeps).

    :param on_error: optional callback ``(exc)`` invoked (after the message box)
        when ``run_fn`` raises — callers use it to release resources they set up
        before dispatching (e.g. a scratch document). Defaults to no-op.
    :param on_cancel: optional callback ``()`` invoked when the user cancels,
        after the running solver has been told to stop (the worker then ends
        with "solver run aborted", unreported). It runs AT ONCE, while the
        worker may still be running — for UI state only (the assistant
        un-greys its input). Never release here anything the worker uses.
        Defaults to no-op.
    :param on_cancel_done: optional callback ``()`` invoked on the GUI thread
        once a CANCELLED worker has actually returned — where a caller
        releases what the worker reads, such as its scratch document.
        ⚠ Until 2026-10-20 the two designers closed their verify document
        from ``on_cancel``, i.e. while the worker was still running, and the
        worker went on to read it: the Element Designer's Yagi verify read
        the closed document twice and the Array Designer's once, each a
        ReferenceError "deleted object" (measured, 0.21.2). With it given,
        exactly one of ``on_success`` / ``on_error`` / ``on_cancel_done``
        runs per call, each only after the worker has ended. A worker that
        never returns never reaches it: what it holds is kept, never pulled
        from under it. (Cancel cannot stop an LLM call, which is why the
        assistant uses ``on_cancel`` alone.)
    """
    state = _JobState()

    line_cb = _Reporter(state, "emstudio")

    # Cancel stops the solver this work is running, as in run_solver_gui.
    scope = CancelScope()
    state.abort_cb = scope.cancel

    def work():
        try:
            with cancel_scope(scope):
                state.result = run_fn(None, None, line_cb)
        except Exception as exc:  # noqa: BLE001
            state.error = exc
        finally:
            state.done = True

    dlg = QtWidgets.QProgressDialog(label + "…", "Cancel", 0, 0, parent)
    dlg.setWindowTitle("EMStudio")
    dlg.setWindowModality(QtCore.Qt.WindowModal)
    dlg.setMinimumDuration(0)
    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    timer = QtCore.QTimer(dlg)
    #: Set once Cancel has been handled; from then on poll() only waits for
    #: the worker to end (on_cancel_done). A flag of our own, not
    #: dlg.wasCanceled(): that is QProgressDialog state, and it must not be
    #: what decides whether the cancel is handled a second time.
    cancelled = []

    def poll():
        if cancelled:
            # Cancel was handled; the worker is winding down (a stopped
            # solver returns within the run loop's poll, plus the SIGTERM
            # grace for one that ignores it). Nothing but this wait from
            # here on: no progress, no result, no error box.
            if state.done:
                timer.stop()
                timer.deleteLater()
                try:
                    on_cancel_done()
                except Exception as exc:                   # noqa: BLE001
                    # A cleanup failure is said, never swallowed silently.
                    Console.PrintWarning(
                        "EMStudio: cleanup after a cancelled run failed: "
                        "{0}\n".format(exc))
            return
        # Cancel FIRST, and no progress after it — see run_solver_gui.
        if dlg.wasCanceled():
            # ⚠ The mode is decided BEFORE any callback runs: were on_cancel
            # to raise after it, a still-running timer would see
            # wasCanceled() again and abort + call it every 200 ms.
            if on_cancel_done is None:
                timer.stop()
            else:
                cancelled.append(True)
                # The wait must not die with the dialogs. The timer is a
                # child of the progress dialog, a child of the caller's
                # window; a caller deleted before its worker ends would
                # take the timer with it and on_cancel_done would never run
                # (a scratch document left open for good). The application
                # outlives both; deleteLater() above lets go of it.
                timer.setParent(QtWidgets.QApplication.instance())
            state.abort_cb()
            dlg.close()
            Console.PrintWarning("EMStudio: canceled by user.\n")
            if on_cancel is not None:
                on_cancel()
            return
        if state.done:
            timer.stop()
            dlg.reset()
            dlg.close()
            if state.error is not None:
                QtWidgets.QMessageBox.critical(parent, "EMStudio — failed", str(state.error))
                if on_error is not None:
                    on_error(state.error)
            else:
                on_success(state.result)
            return
        _apply_progress(dlg, state, label)

    timer.timeout.connect(poll)
    timer.start(200)
    dlg.show()
    return state


def _finish(state, parent, analysis=None):
    if state.error is not None:
        QtWidgets.QMessageBox.critical(
            parent, "EMStudio — solver failed", str(state.error)
        )
        return
    result = state.result
    f_min, s11_min = result.min_s11()
    Console.PrintMessage(
        "EMStudio: solve finished in {0:.2f}s — best match {1:.2f} dB at {2:.3f} MHz "
        "(results in {3})\n".format(
            result.meta.get("duration_s", -1.0),
            s11_min,
            f_min / 1e6,
            result.meta.get("workdir", "?"),
        )
    )
    from emstudio.ui.results_dialog import show_sweep_results

    # Non-modal on purpose: the results feed the 3-D viewport (balloon +
    # floating scrubber), and a modal dialog would input-block both.
    show_sweep_results(result, parent=parent, analysis=analysis)
