# SPDX-License-Identifier: LGPL-2.1-or-later
"""Turn a solved OpenFOAM case into VTK files FreeCAD can display.

The convection solve distils a whole temperature and velocity field into ONE
number (the bundle factor). This is the other half: the field itself, in the
3-D view, so what the solver actually did can be looked at rather than trusted.

⚠ `foamToVTK` writes a MULTI-BLOCK set, not one file:

    VTK/<case>_<time>/internal.vtu          <- the volume field
    VTK/<case>_<time>/boundary/<patch>.vtp  <- one per patch
    VTK/<case>_<time>.vtm, VTK/<case>.vtm.series

Only `internal.vtu` is an unstructured grid FreeCAD's `Fem::FemPostPipeline`
reads directly, which is why this returns it separately rather than handing
back the `.vtm`.

⚠ The flag is `-latestTime`. `-latest-time` is REJECTED by v2512 — it exits
non-zero with "Invalid option", and if that is run through a shell pipeline the
pipeline's exit status hides it. Never pipe the converter.

The converter runs through ``SolverJob`` and is meant to be called off the GUI
thread (``ui.run_gui.run_generic_gui``), so its progress dialog's Cancel and
the time limit stop it. ⚠ Until 2026-10-19 it was a bare ``subprocess.run`` on
the GUI thread: FreeCAD froze for the whole conversion, with no way to stop
it — about 4 s on a 360k-cell case, about 36 s on a 2.9M-cell one (measured
twice, OpenFOAM v2512). Loading the converted field into the 3-D view is
document work and still runs on the GUI thread, after the conversion.

⚠ On Windows' WSL route a stop reaches the converter only BY NAME (``pkill
-f foamToVTK`` inside the distro, ``stop_in_wsl``), and a name cannot tell
one conversion from another. Until 2026-10-20 a conversion started while an
earlier one's stop was still on its way (the progress dialog closes at the
Cancel; the pkill lands later — in a Linux simulation it went in 0.4 s after
the Cancel reached the job, before wsl.exe's own round trip — 0.09 s on the
Windows VM, 2026-12-07) was killed by it, and its cut-short ``internal.vtu`` was then
returned as a success — reproduced with a simulated WSL route in 10 of 12
timings (build-logs/foamtovtk-wsl-lock-2026-10-20/). Now, WITHIN THIS
FREECAD, a stop and the next launch on that route do not overlap, and a run
during which one of this FreeCAD's stops by name went in is a failure
(``_WslStops``). On Linux and macOS a converter ended by a stop signal from
outside is a failure too (``_stopped_by_signal``).

A stop by name from OUTSIDE this FreeCAD (a second FreeCAD converting in the
same distro, the user's own ``pkill``) is a failure too since 2026-12-07:
wsl.exe was measured to exit with the bare signal number, 15 or 9, when the
process it started is killed, and with bash's 143 / 137 when only the
converter under it is (``_WSL_RELAY_STOP_CODES``).

⚠ NOT covered, and still judged by what the converter wrote: on Windows'
native route a converter killed from outside, which exits with its killer's
code (``taskkill /F``: 1), not a signal; and on the WSL route one ended by
SIGHUP or SIGINT at the relay (exit 1 or 2 — 1 is foamToVTK's own failure
exit).
"""
from __future__ import annotations

import collections
import os
import subprocess
import threading
import time

from emstudio import legal as _legal
from emstudio import procutil
from emstudio.solvers.base import SolverError, SolverJob, current_cancel_scope

#: Lines of the converter's output kept for a failure message.
_KEEP_LINES = 200

#: Seconds the stop's own ``wsl.exe … pkill`` call may take (its
#: subprocess.run timeout). Bounded so a WSL that does not answer cannot
#: hold the worker, and the stop's pending mark, for ever. The same 15 s the
#: OpenFOAM runner gives its own stop by name (``runner._kill_job``).
_WSL_STOP_TIMEOUT_S = 15.0

#: Seconds a launch on the WSL route waits for another conversion's stop
#: before it REFUSES — launching anyway is the very race the wait closes.
#: Longer than ``_WSL_STOP_TIMEOUT_S`` (the gate holds it so), so a stop
#: whose wsl.exe call answers inside its own bound normally lets the launch
#: go. ⚠ Not every stop that finishes fits: before that call the worker
#: notices the Cancel (up to base._POLL_S, 0.25 s) and stops the wsl.exe
#: relay (Windows: ``taskkill`` bounded at 30 s, then a 5 s grace —
#: base.SolverJob._stop_tree_windows), so a slow stop can stay pending about
#: 50 s, and a launch is then refused rather than started: the safe
#: direction, with a message saying to try again. (A module global: the
#: gate shortens it.)
_WSL_STOP_WAIT_S = 30.0

#: Seconds every launch is held after a stop by name whose ``wsl.exe`` call
#: TIMED OUT. Ending the relay does not end what it started inside the
#: distro (the very reason ``stop_in_wsl`` exists), so that pkill may still
#: run later, and a conversion launched meanwhile would be killed by a stop
#: that nothing counts against it (review, 2026-10-20: in the simulation a
#: launch released at the timeout came back as a success on a cut-short
#: file). As long again as the call's own bound: an ASSUMPTION — the call
#: itself took 0.09 s on the Windows VM (2026-12-07), but one that timed out
#: was not provoked — and a pkill landing later than that can still cut a
#: conversion short. (A module global: the gate shortens it.)
_WSL_LATE_STOP_HOLD_S = 15.0

#: How often a waiting launch looks at its own Cancel. CancelScope.cancel()
#: does not wake the condition below, so the wait is sliced; a tenth of a
#: second is well inside the progress dialog's own 200 ms poll.
_WAIT_POLL_S = 0.1

#: Signals that STOP a process: SIGHUP, SIGINT (Ctrl-C), SIGKILL (the
#: out-of-memory killer) and SIGTERM (pkill). POSIX numbers — also the Linux
#: ones inside a WSL distro. A converter ended by one was cut off, so its
#: internal.vtu can be short. ⚠ NOT the crash signals (SIGSEGV, SIGABRT…):
#: a converter that wrote internal.vtu and then died in its teardown is
#: still judged by its output, the module's long-standing rule.
_STOP_SIGNALS = {1: "SIGHUP", 2: "SIGINT", 9: "SIGKILL", 15: "SIGTERM"}


#: What ``wsl.exe`` exits with when the process IT started in the distro
#: was ended by SIGKILL or SIGTERM: the bare signal number. Measured on the
#: Windows VM 2026-12-07 (inbox WSL; record wslexit-2026-12-07.txt in the
#: WSL build log named at ``setup.openfoam.WSL_EXEC``): a stop by name that
#: reached the step's bash gave 15, with -9 gave 9; a child killed under a
#: bash that lived gave bash's 143 / 137, passed on unchanged; an ordinary
#: ``exit 7`` gave 7. ⚠ Only 9 and 15: 1 and 2 are SIGHUP's and SIGINT's
#: numbers too, but 1 is also foamToVTK's own failure exit, so those two
#: stay judged by the output.
_WSL_RELAY_STOP_CODES = {9: "SIGKILL", 15: "SIGTERM"}


def _stopped_by_signal(returncode, wsl=False):
    """The stop signal's name when ``returncode`` says one ended the
    converter, else ''.

    Two spellings of one death: ``-N`` when the process the job started was
    itself killed (Linux, macOS), ``128 + N`` when the shell above it (the
    command is ``bash -lc … foamToVTK``) reported its child's. foamToVTK
    exits 0 or 1 and the command's own refusals are 90/91, so 129-143 is
    never an ordinary exit. Windows has no signals — a killed process exits
    with its killer's code (``taskkill /F``: 1) — so on the native route
    nothing is caught here.

    ``wsl`` (the run went through a WSL distro) adds a third spelling, the
    relay's: a bare 9 or 15 (``_WSL_RELAY_STOP_CODES``). That is what a stop
    by name from OUTSIDE this FreeCAD produces — ``pkill -f foamToVTK``
    matches the ``bash -lc`` above the converter as well, so the relay's own
    process dies by the signal — and until 2026-12-07 it read as an ordinary
    exit, the converter judged by a file it may not have finished. The
    128 + N form reaches here through the relay unchanged. (This FreeCAD's
    own stops are caught earlier and do not depend on any of it:
    ``_WslStops``.)
    """
    try:
        rc = int(returncode)
    except (TypeError, ValueError):
        return ""                       # None: it never ran (raised before)
    if wsl and rc in _WSL_RELAY_STOP_CODES:
        return _WSL_RELAY_STOP_CODES[rc]
    return _STOP_SIGNALS.get(-rc if rc < 0 else rc - 128, "")


def _windows():
    """``os.name == "nt"``, in one place so the gate can play the WSL route.
    Two-way on purpose: WSL is Windows-only; macOS and Linux share a route."""
    return os.name == "nt"


def _wsl_route(info, windows=None):
    """True when ``info`` runs the converter inside a WSL distro.

    The same precedence as ``runner._command``: a native Windows install
    (``native_root``) is used before a distro, so a stop by name inside a
    distro would reach nothing of this run's there. ``windows`` overrides
    the platform test, for the gate.
    """
    if windows is None:
        windows = _windows()
    return bool(windows and getattr(info, "wsl_distro", "")
                and not getattr(info, "native_root", ""))


class _Ticket:
    """One conversion's place in ``_WslStops``: ``stopping`` from the moment
    its stop is decided until ``stop_in_wsl`` has returned; ``open`` until
    convert() leaves, so a Cancel that arrives after that marks nothing."""

    __slots__ = ("open", "stopping")

    def __init__(self):
        self.open = True
        self.stopping = False


class _WslStops:
    """Keeps a stop by name and the next launch apart (WSL route only).

    ⚠ ``pkill -f foamToVTK`` reaches EVERY converter in the distro (see the
    module docstring for what that did). Two guarantees, both needed:

    * a launch waits while any stop is pending (``clear_to_launch``). A stop
      is pending from its DECISION — a Cancel reaching the job's ``abort()``,
      or the time limit firing — until ``stop_in_wsl`` returns, and is HELD
      ``_WSL_LATE_STOP_HOLD_S`` longer when its wsl.exe call timed out
      (``hold``: that pkill may still land). Marking at the Cancel matters:
      the worker notices it up to ``_POLL_S`` later and stops the relay
      first, and a re-click in that gap would otherwise launch unhindered.
      ⚠ In FreeCAD the Cancel reaches ``abort()`` at the progress dialog's
      next poll, up to 200 ms after the click (the dialog hides AT the
      click), so a re-click inside those 200 ms launches unheld — and is
      then failed by the next guarantee. A count under a Condition, not a
      held Lock: the stop is decided on one thread and finished on another,
      and two runs may be stopping at once;
    * a run during which a stop by name WAS sent fails (``sent_since``):
      that 200 ms re-click, and — from a macro, not the GUI, since every
      conversion runs behind a modal progress box and the dialogs that start
      one are modal themselves — two conversions at once, or a launch in
      the gap before a time limit is decided. The count moves BEFORE the
      pkill is sent, so a run it killed always sees it moved.

    ⚠ Per process: a stop by name sent by ANOTHER FreeCAD in the same
    distro, or by the user's own ``pkill``, is invisible here.
    """

    def __init__(self):
        self._cond = threading.Condition()
        #: Stops decided whose pkill has not returned yet.
        self.pending = 0
        #: Stops by name sent so far (only ever grows).
        self.sent = 0
        #: ``time.monotonic()`` until which every launch is held after a stop
        #: whose wsl.exe call timed out (``hold``); 0.0: none yet.
        self.held_until = 0.0

    def ticket(self):
        return _Ticket()

    def _busy(self):
        """A stop is pending, or held after a timeout. Caller holds the lock.
        (No notify when a hold runs out: the wait is sliced, see
        ``_WAIT_POLL_S``, so it is seen within a slice.)"""
        return self.pending > 0 or time.monotonic() < self.held_until

    def hold(self, seconds):
        """A stop by name whose outcome is NOT known (its wsl.exe call timed
        out): hold every launch ``seconds`` from now, as if it were still
        pending. ``stop_in_wsl`` calls it before returning, so before the
        stop's ``end`` — a waiting launch never sees a gap between them."""
        with self._cond:
            self.held_until = max(self.held_until,
                                  time.monotonic() + seconds)

    def stop_on_abort(self, job, ticket):
        """Mark ``ticket`` stopping the moment ``job`` is told to abort: the
        INSTANCE's ``abort`` is wrapped (CancelScope.cancel() and run_blocking
        both call it), marking first so another thread's launch sees the
        stop before this run can react to it."""
        real_abort = job.abort

        def abort():
            self.begin(ticket)
            real_abort()
        job.abort = abort

    def begin(self, ticket):
        """The stop of ``ticket``'s run is decided (idempotent)."""
        with self._cond:
            if ticket.open and not ticket.stopping:
                ticket.stopping = True
                self.pending += 1

    def end(self, ticket):
        """``ticket``'s stop is over, or its run is (idempotent); a waiting
        launch may go once no other stop is pending or held."""
        with self._cond:
            ticket.open = False
            if ticket.stopping:
                ticket.stopping = False
                self.pending -= 1
                self._cond.notify_all()

    def note_sent(self):
        with self._cond:
            self.sent += 1

    def clear_to_launch(self, say, wait_s):
        """Wait until no stop is pending or held; return ``sent`` to compare
        later.

        Raises the job's own "solver run aborted" when this run is
        cancelled while it waits (nothing launched, nothing to stop), and a
        SolverError after ``wait_s`` rather than launching into a stop that
        never finished.
        """
        scope = current_cancel_scope()
        with self._cond:
            busy = self._busy()
        if busy:
            # Said OUTSIDE the lock: the callback is the caller's. ⚠ In
            # FreeCAD it reaches the Report view only: run_gui's reporter
            # prints lines there, and the progress dialog keeps its
            # "Converting …" bar (only a reported fraction changes its text).
            say("waiting for an earlier conversion's stop to finish inside "
                "WSL (it stops every foamToVTK there by name)")
        deadline = time.monotonic() + wait_s
        with self._cond:
            while self._busy():
                if scope is not None and scope.cancelled:
                    raise SolverError("solver run aborted")
                left = deadline - time.monotonic()
                if left <= 0:
                    raise SolverError(
                        "an earlier conversion's stop inside WSL did not "
                        "finish within {0:g} s (or its wsl.exe call timed "
                        "out, so whether it has landed is not known), so "
                        "this conversion was not started: that stop ends "
                        "every foamToVTK in the distro by name, this one "
                        "included. Try again in a moment, or restart "
                        "{1}.".format(wait_s, _legal.host()))
                self._cond.wait(min(left, _WAIT_POLL_S))
            return self.sent

    def sent_since(self, mark):
        with self._cond:
            return self.sent != mark


#: The one instance: every conversion in this FreeCAD, whichever command or
#: dialog started it. A single set for every distro — two distros converting
#: at once is not a case anyone has, and sharing only ever makes a launch
#: wait or a run fail, never wrongly succeed.
_WSL_STOPS = _WslStops()


def vtk_dir(case_dir, region=""):
    """The VTK output directory for a case (may not exist yet).

    ``region``: a multi-region (CHT) case's region name. MEASURED on v2512
    (2026-08-19, tiny conduction case): ``foamToVTK -region gap`` writes the
    SAME layout one level deeper — ``VTK/gap/<case>_<time>/internal.vtu`` —
    so region support is a path prefix, nothing else.
    """
    return os.path.join(case_dir, "VTK", region) if region else os.path.join(
        case_dir, "VTK")


def find_internal_vtu(case_dir, region=""):
    """Newest ``internal.vtu`` under the case's VTK dir, or ''.

    Newest by the TIME in the directory name where that parses, because
    `<case>_300` and `<case>_400` sort lexically in an order that is only
    sometimes the physical one — `_1000` sorts before `_300`.
    """
    root = vtk_dir(case_dir, region)
    if not os.path.isdir(root):
        return ""
    found = []
    for name in os.listdir(root):
        vtu = os.path.join(root, name, "internal.vtu")
        if os.path.isfile(vtu):
            try:
                t = float(name.rsplit("_", 1)[-1])
            except (ValueError, IndexError):
                t = -1.0
            found.append((t, name, vtu))
    if not found:
        return ""
    found.sort(key=lambda r: (r[0], r[1]))
    return found[-1][2]


def boundary_vtps(case_dir, region=""):
    """Patch surface files beside the newest ``internal.vtu``. Possibly empty."""
    vtu = find_internal_vtu(case_dir, region)
    if not vtu:
        return []
    bdir = os.path.join(os.path.dirname(vtu), "boundary")
    if not os.path.isdir(bdir):
        return []
    return sorted(os.path.join(bdir, f) for f in os.listdir(bdir)
                  if f.lower().endswith(".vtp"))


def convert(case_dir, info=None, timeout=900, line_callback=None,
            region=""):
    """Run ``foamToVTK -latestTime`` on ``case_dir``. Returns the internal.vtu.

    ``region`` converts ONE region of a multi-region (CHT) case — without it
    foamToVTK reads the parent mesh, which after splitMeshRegions carries no
    solved fields at all, and the caller would get geometry with nothing on it.

    Raises :class:`SolverError` when the case is not there, OpenFOAM cannot be
    found, or the converter produced nothing — and, from the job, when it
    could not start or a Cancel (the calling thread's CancelScope) or
    ``timeout`` stopped it. Also (2026-10-20), because what it left can be
    cut short: on the WSL route when one of this FreeCAD's stops by name
    went in while it ran, and on any route when its exit code says a stop
    signal ended it (Linux and macOS report one; so does the WSL relay,
    as 128 + N or as a bare 9 / 15 — measured 2026-12-07).
    """
    from emstudio.setup import openfoam as of_setup
    from emstudio.solvers.openfoam import runner as of_runner

    say = line_callback or (lambda _line: None)
    if not case_dir or not os.path.isdir(case_dir):
        raise SolverError(
            "no OpenFOAM case at {0!r} — solve the convection case first, and "
            "note a case in a temp directory does not survive a "
            "reboot".format(case_dir))
    if not os.path.isdir(os.path.join(case_dir, "system")):
        raise SolverError(
            "{0} is not an OpenFOAM case (no system/ directory)".format(case_dir))

    info = info or of_setup.find_openfoam()
    if info is None or not getattr(info, "bashrc", ""):
        raise SolverError(
            "OpenFOAM was not found — Solver Setup can install it. The case "
            "itself is still on disk at " + case_dir)

    # NOT piped: a pipeline's exit status is the LAST command's, which would
    # hide a converter that refused its arguments.
    cmd = "foamToVTK -latestTime"
    if region:
        cmd += " -region " + region
    argv = of_runner._command(info, cmd + "\n", case_dir)
    say("converting case to VTK: " + case_dir)

    output = collections.deque(maxlen=_KEEP_LINES)

    def _line(line):
        if line.strip():
            output.append(line)
            say(line)

    # The WSL route's stop is by NAME, so this run's launch and any other
    # conversion's stop are kept apart (see _WslStops). Every other route
    # stops a converter through its own process tree and keeps its timing.
    wsl = _wsl_route(info)
    ticket = _WSL_STOPS.ticket() if wsl else None
    try:
        # Taken and given back BEFORE the launch: a launch waits out any
        # pending stop, and holds nothing while it converts (a conversion
        # can take minutes; its own stop is marked through the ticket).
        sent_at_launch = (_WSL_STOPS.clear_to_launch(say, _WSL_STOP_WAIT_S)
                          if wsl else None)
        # cwd=None: the command cds into the case itself (see _command), as
        # it did before this ran through SolverJob. UTF-8 with replacement,
        # as the bare subprocess.run decoded it: foamToVTK prints the case
        # path, which can hold bytes the Windows locale cannot decode (see
        # SolverJob).
        job = SolverJob(argv, None, line_callback=_line, encoding="utf-8",
                        errors="replace")
        if wsl:
            # A Cancel is the stop's DECISION: marked when it reaches the
            # job — in FreeCAD at the progress dialog's poll, on the GUI
            # thread, within 200 ms of the click — not when the worker gets
            # round to it (_WslStops).
            _WSL_STOPS.stop_on_abort(job, ticket)
        try:
            job.run_blocking(timeout=timeout)
        except SolverError:
            # Only a converter that was LAUNCHED can be running in the
            # distro: a Cancel before the launch (a cold WSL can take seconds
            # to answer find_openfoam) must not pkill a conversion that is
            # not ours.
            if (job.aborted or job.timed_out) and job.process is not None:
                if wsl:
                    # The time limit is decided inside the job: marked here.
                    # (A Cancel was marked at the click; this is a no-op.)
                    _WSL_STOPS.begin(ticket)
                stop_in_wsl(info)
                if wsl:
                    # The pkill has returned (or timed out, and launches are
                    # already held — see _WslStops.hold): a waiting launch
                    # may go once nothing holds it, not after this run's own
                    # error handling.
                    _WSL_STOPS.end(ticket)
            # Stopped (Cancel, the time limit) or never started: the job's
            # own error. A converter that EXITED non-zero is judged by its
            # output below, as it always was — never by the exit code alone
            # — unless that exit says it was STOPPED (below).
            if job.timed_out or job.aborted or job.returncode is None:
                raise
        if wsl and _WSL_STOPS.sent_since(sent_at_launch):
            # Another conversion's stop by name went in while this one ran,
            # so this one may have been cut off, whatever its exit code says
            # (a relay that reports the kill is caught below as well; this
            # also covers a converter that had exited 0 a moment earlier).
            # Refused even if it finished first: a re-run costs seconds, a
            # cut-short field shown as the answer costs trust.
            raise SolverError(
                "foamToVTK may have been stopped before it finished: a "
                "Cancel or time limit of another conversion stops every "
                "foamToVTK in the WSL distro by name, and one was sent while "
                "this conversion ran. Its output is not used — run the "
                "conversion again.")
    finally:
        if wsl:
            # Whatever happened, this run's place is given up (and a stop
            # still marked is released): a ticket left pending would make
            # every later launch wait _WSL_STOP_WAIT_S and refuse.
            _WSL_STOPS.end(ticket)

    stopped_by = _stopped_by_signal(job.returncode, wsl=wsl)
    if stopped_by:
        # Not this run's own Cancel or limit (those raised above): something
        # else stopped it mid-conversion (the out-of-memory killer, a Ctrl-C
        # in FreeCAD's terminal, a pkill). The written-then-non-zero rule
        # below is for a converter that FINISHED writing and then failed.
        # ⚠ Only as good as the exit code: Linux and macOS report the
        # signal; the WSL relay reports 128+N or the bare 9 / 15 (measured
        # 2026-12-07); on Windows' native route a killed converter exits
        # with its killer's code and is not caught here.
        raise SolverError(
            "foamToVTK was stopped by {0} (exit {1}) before it finished; "
            "whatever internal.vtu it left may be cut short and is not "
            "used. Last output: {2}".format(
                stopped_by, job.returncode,
                "\n".join(output).strip()[-300:] or "(none)"))

    vtu = find_internal_vtu(case_dir, region)
    # Trust the OUTPUT over the exit code, but only in the direction that is
    # safe: a missing file is a failure whatever the code said.
    if not vtu:
        raise SolverError(
            "foamToVTK produced no internal.vtu (exit {0}). Last output: "
            "{1}".format(job.returncode,
                         "\n".join(output).strip()[-300:] or "(none)"))
    say("wrote " + vtu)
    return vtu


def stop_in_wsl(info, windows=None):
    """Stop a converter running inside the WSL distro, best effort.

    ⚠ On the WSL route foamToVTK is a Linux process inside the distro's VM,
    invisible to the Windows process tree: stopping the ``wsl.exe`` relay
    (what SolverJob's ``taskkill /T`` reaches) orphans it, and it converts on.
    So, as the OpenFOAM runner does for its own steps (``runner._kill_job``),
    it is also stopped by name inside the distro. Measured on the Windows VM
    2026-12-07: a process named foamToVTK in the distro was gone after this
    call (1 running before, 0 after; the call took 0.09 s and its relay
    exited 15). ``windows`` overrides the platform test, for the gate.
    Returns the command run, or None.

    ⚠ By name means EVERY converter in the distro: within this FreeCAD,
    convert() keeps this and the next launch apart, and fails a run during
    which one was sent (``_WslStops``); another FreeCAD's conversion in the
    same distro is reached too, and nothing here can tell it.
    """
    from emstudio.setup import openfoam as of_setup

    if not _wsl_route(info, windows):
        return None
    argv = [of_setup._wsl_exe(), "-d", info.wsl_distro, of_setup.WSL_EXEC,
            "pkill", "-f", "foamToVTK"]
    # Counted BEFORE it is sent: a running conversion it kills can only see
    # its exit after this, so it always finds the count moved (sent_since).
    _WSL_STOPS.note_sent()
    try:
        subprocess.run(argv, capture_output=True, timeout=_WSL_STOP_TIMEOUT_S,
                       creationflags=procutil.CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        # FIRST (it is a SubprocessError too). run() has ended wsl.exe, but
        # ending the relay need not end what it started in the distro — the
        # pkill may still land, on a conversion launched after this returns,
        # and nothing would count it (review, 2026-10-20). Its outcome is not
        # known, so every launch is held as if it were still pending; this
        # runs before convert() ends the stop's pending mark.
        _WSL_STOPS.hold(_WSL_LATE_STOP_HOLD_S)
    except (OSError, subprocess.SubprocessError):
        pass            # wsl.exe never ran: nothing reached the distro
    return argv
