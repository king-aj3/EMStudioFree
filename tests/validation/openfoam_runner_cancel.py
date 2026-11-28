# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate — run_chain cancellation actually stops the chain.

FAST tier: no OpenFOAM needed. The chain is driven against a FAKE install
whose bashrc is an empty file, so the "steps" are plain shell commands — a
long ``sleep`` stands in for a multi-minute solver step.

Exists because the convection dialog shipped a Cancel button that could not
work: the solve ran synchronously on the GUI thread, so the click that was
meant to stop it queued behind it (AJ, 2026-08-17). The cancellation now
lives in ``run_chain``, and this gate proves three things a green dialog
cannot:

* a fired cancel returns PROMPTLY, not at the step's natural end,
* the report says ``cancelled=True`` — distinct from a failed step,
* ⚠ the step's CHILD process dies too. Each step is a sourcing bash whose
  child is the real solver; killing the bash alone ORPHANS the solver, which
  keeps burning CPU behind a "cancelled" UI. The kill therefore reaches every
  process in the step's session, and the child-is-dead check here is the one
  that fails if that regresses.
* ⚠ and a PARALLEL step's MPI ranks die too, on cancel AND on timeout.
  Open MPI puts every rank in a process group of its own, so the group kill
  this runner used until 2026-10-19 reached bash and mpirun and SIGKILLed
  mpirun inside the ~1 s it spends stopping its ranks: silent ranks ran on,
  3/3 on Linux (build-logs/openfoam-rank-kill-2026-10-19/). The legs below
  drive the real ``parallel_chain`` path (``mpirun -np 2 fakeFoam
  -parallel``) against an mpirun-shaped STAND-IN — a launcher that gives
  each rank its own process group in the step's session and takes 0.5 s
  over its clean-up, as Open MPI does — so they run where no MPI is
  installed (CI). One leg's ranks ignore SIGTERM and their launcher abandons
  them, so only the stop's final SIGKILL can reach them. Where a real
  ``mpirun`` is on PATH it gets a leg of its own; where it is not, the gate
  says so and the stand-in legs carry the proof.
* ⚠ and the step does not outlive what runs it (2026-10-19): each step runs
  in a session of its own, so nothing that ended FreeCAD reached it (40 of
  40 measured). ``_watchdog_checks`` kills a plain-python parent mid-step
  (serial, MPI, a step that ignores SIGTERM), raises KeyboardInterrupt and
  SystemExit inside the wait and inside the launch itself, and covers what
  the review round found: a shell read timeout (``TMOUT``), a parent with
  its standard streams closed, running out of file descriptors, a leaked
  pipe, a watchdog woken by a signal rather than FreeCAD's exit, and the
  fallback stop's SIGKILL half.

⚠ That child-is-dead check is an ABSENCE test, and an absence test is only
worth its exit code when the instrument can see a presence. Two ways it used
to read "pass" while proving nothing, both closed here:

* it never ran at all. ``main`` opened with ``if os.name == "nt": print(
  "skip"); return 0`` — and ``run_battery.FAST`` lists this gate with
  requirement ``None``, so on every Windows box the battery printed **ok** for
  a gate that had executed zero checks. The skip is now a NON-SUCCESS
  (``_SKIP_RC``) with its own token, so neither a battery run nor a hand run
  can read it as a pass. See ``_unavailable``.
* the probe was blind. ``ps -eo args`` returning nothing at all — no ``ps``,
  an empty table, an argv format the exact-match never matches — yields the
  same empty list as a correctly killed child. A POSITIVE CONTROL now proves
  the probe can see a live process of exactly that shape first.
"""
import glob
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []

#: Exit code for "this gate did NOT run". Distinct from 0 (a pass it earned)
#: and from 1 (a check that failed), so a hand run cannot be mistaken for
#: success and the battery cannot count it as ok.
#:
#: ⚠ ``run_battery.FAST`` currently declares this gate's requirement as
#: ``None``, so the battery has no honest "skip" line to print for it: on a
#: box that cannot run the gate the battery will now report FAIL rather than
#: ok. That is deliberate and it is the lesser evil — printing "ok" for a
#: gate that ran nothing is the 2026-08-05 defect class (see SOLVER_REQS in
#: run_battery.py). The proper cure is a declared prerequisite for this gate
#: in run_battery.py; until that exists, red-and-honest beats green-and-blind.
_SKIP_RC = 3


def _unavailable():
    """Why this gate cannot run on this box, or "" when it can.

    Probed UP FRONT, and reported by the caller as a NON-SUCCESS. The whole
    body of this gate drives a real ``bash`` and then reads a POSIX process
    table; there is no partial mode, so "cannot run" has to be said out loud
    rather than returned as a zero.
    """
    if os.name == "nt":
        # The live checks drive a real `bash`; the Windows boxes reach bash
        # only through MSYS/WSL installs this gate must not depend on, and
        # `ps -eo args` has no equivalent there (the Windows kill path is
        # `taskkill /T`, a different mechanism needing a different gate).
        return ("live-subprocess checks are POSIX-only (os.name={0!r}) — the "
                "cancellation path is exercised on Linux/macOS".format(os.name))
    # Probed with `shutil.which` BEFORE anything is launched, so a missing
    # tool reports itself by name instead of surfacing as a FileNotFoundError
    # traceback from somewhere in the middle of the chain.
    for tool in ("bash", "ps"):
        if shutil.which(tool) is None:
            return ("no {0!r} on PATH — the chain steps are bash and the "
                    "orphan check reads `ps -eo args`".format(tool))
    return ""


def _argv_alive(argv_line):
    """Process-table lines whose argv is EXACTLY ``argv_line``.

    Exact equality, not substring: any harness that carries this gate's source
    text on ITS command line (a heredoc, a ``-c`` string) would otherwise
    match itself and report a phantom orphan — measured, first run of this
    gate. Kept as one function so the orphan check and its positive control
    below cannot drift apart and ask the process table different questions.
    """
    ps = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True)
    return [ln for ln in ps.stdout.splitlines() if ln.strip() == argv_line]


#: Every marker this gate greps for carries THIS process's pid in its digits
#: (``sleep 987.71<n><pid>`` — GNU/BSD sleep read any decimal), so two copies
#: of the gate — two batteries at once, Pro and Free — never see each other's
#: live child as an orphan. Until 2026-09-25 the markers were fixed strings
#: (``sleep 987.653`` …): a second battery's live child read as THIS run's
#: orphan, and one run's ``pkill -f`` KILLED the other's test process
#: (measured). The bases were moved off 987.65x on purpose: an OLD copy of the
#: gate still pkills ``sleep 987.654`` as a regex, which would match
#: ``sleep 987.654<pid>`` — no new marker contains an old one.
_PID = "%d" % os.getpid()


def _marker(base):
    return "sleep %s%s" % (base, _PID)


def _kill_exact(argv_line):
    """Kill only processes whose argv is EXACTLY ``argv_line`` — never a
    ``pkill -f`` regex, which reaches any process merely CONTAINING it."""
    ps = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True,
                        text=True)
    for ln in ps.stdout.splitlines():
        pid, _, args = ln.strip().partition(" ")
        if args.strip() == argv_line and pid.isdigit():
            try:
                os.kill(int(pid), 9)
            except OSError:
                pass


def check(label, ok, detail=""):
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", label,
                                 " - " + detail if detail else ""))
    if not ok:
        FAILURES.append(label)


class _KillpgSpy:
    """Stands in for the runner module's ``os`` while one stop runs: every
    ``killpg(pgid, sig)`` is recorded, in order, and then really sent; all
    else is the real ``os``. Set as ``runner.os`` only, so nothing outside
    the runner — this gate's own clean-up included — goes through it."""

    def __init__(self, real, sent):
        self._real = real
        self._sent = sent

    def killpg(self, pgid, sig):
        self._sent.append((pgid, sig))
        return self._real.killpg(pgid, sig)

    def __getattr__(self, name):
        return getattr(self._real, name)


class _FakeInfo:
    """Just enough of an OpenFoamInfo for `_command` to build a bash argv."""

    found = True
    fork = "esi"
    native_root = ""
    wsl_distro = ""

    def __init__(self, bashrc):
        self.bashrc = bashrc

    def describe(self):
        return "fake OpenFOAM (cancellation gate)"


#: The mpirun-shaped stand-in (2026-10-19), one script in three roles:
#:
#: * ``mpirun -np N CMD...`` — Open MPI's launcher, as measured: every rank
#:   is started in a process group OF ITS OWN (``setpgid(0, 0)``), inside the
#:   step's session. On SIGTERM, or when a rank dies by a signal, it spends
#:   ``CLEANUP_S`` before it stops the rest and exits — Open MPI 4.1.6 took
#:   ~1 s, and any non-zero time is enough to lose the race the old group
#:   kill ran (SIGKILL ~0 s after the SIGTERM). It logs each SIGTERM it
#:   receives: one is the contract (Open MPI's mpirun reads a second as
#:   "abort is already in progress", a third as "forcibly terminate"). On
#:   its first SIGTERM it also starts a clean-up ``helper`` (and logs its
#:   pid) — a process BORN DURING THE STOP, which the stop must find on a
#:   later read of the table and SIGTERM too, or wait out the whole grace
#:   for it. ``EMSTUDIO_FAKE_MPIRUN=abandon`` makes it exit at once on
#:   SIGTERM and leave its ranks behind.
#: * ``rank`` — silent, like a rank between two prints (a real OpenFOAM rank
#:   died of SIGPIPE on its next print into the dead mpirun's pipe; a silent
#:   one does not). Writes "pid pgid sid" first, then a heartbeat every
#:   50 ms; ``EMSTUDIO_FAKE_RANK_IGNORES_TERM`` makes it ignore SIGTERM. It
#:   gives up on its own after 120 s, so a gate that breaks badly cannot
#:   leave a permanent orphan behind.
#: * ``zombie`` — forks a child that exits at once and is never reaped,
#:   prints the child's pid, and sleeps: a session holding one zombie.
_MPI_STANDIN = r'''
import os, signal, subprocess, sys, time
CLEANUP_S = 0.5
role = sys.argv[1]

def rank():
    if os.environ.get("EMSTUDIO_FAKE_RANK_IGNORES_TERM"):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    # Open MPI sets the first two, MPICH / Intel MPI the third; the pid
    # keeps two ranks of an unknown launcher apart rather than sharing files.
    r = (os.environ.get("OMPI_COMM_WORLD_RANK") or os.environ.get("PMIX_RANK")
         or os.environ.get("PMI_RANK") or "pid%d" % os.getpid())
    beat = os.environ["EMSTUDIO_FAKE_BEAT"] + "." + r
    if os.environ.get("EMSTUDIO_FAKE_RANK_NOTES_TERM"):
        # Catch SIGTERM, note that it came, and run on: only SIGKILL stops
        # it, and the note proves SIGTERM really arrived and did not.
        def note_term(signum, frame):
            with open(beat + ".term", "w") as fh:
                fh.write("SIGTERM")
        signal.signal(signal.SIGTERM, note_term)
    with open(beat + ".start", "w") as fh:
        fh.write(repr(time.time()))
    with open(beat + ".ids.tmp", "w") as fh:
        fh.write("%d %d %d" % (os.getpid(), os.getpgid(0), os.getsid(0)))
    os.replace(beat + ".ids.tmp", beat + ".ids")
    t0, n = time.time(), 0
    while time.time() - t0 < 120:
        n += 1
        with open(beat + ".tmp", "w") as fh:
            fh.write(str(n))
        os.replace(beat + ".tmp", beat)
        time.sleep(0.05)

def mpirun():
    args = sys.argv[2:]
    i = args.index("-np")
    n, cmd = int(args[i + 1]), args[i + 2:]
    abandon = os.environ.get("EMSTUDIO_FAKE_MPIRUN") == "abandon"
    log = os.environ["EMSTUDIO_FAKE_BEAT"] + ".mpirun-terms"
    got = []
    def on_term(signum, frame):
        with open(log, "a") as fh:
            fh.write("SIGTERM\n")
        if abandon:
            os._exit(143)
        if not got:
            helper = subprocess.Popen([sys.executable, sys.argv[0], "helper"])
            with open(log, "a") as fh:
                fh.write("helper %d\n" % helper.pid)
        got.append(signum)
    signal.signal(signal.SIGTERM, on_term)
    ranks = [subprocess.Popen(cmd, env=dict(os.environ, OMPI_COMM_WORLD_RANK=str(r)),
                              preexec_fn=lambda: os.setpgid(0, 0))
             for r in range(n)]
    while not got and all(p.poll() is None for p in ranks):
        time.sleep(0.02)
    if got or any((p.poll() or 0) < 0 for p in ranks):
        time.sleep(CLEANUP_S)
        for p in ranks:
            if p.poll() is None:
                p.terminate()
    for p in ranks:
        p.wait()
    sys.exit(143 if got else max(abs(p.returncode) for p in ranks))

def zombie():
    pid = os.fork()
    if pid == 0:
        os._exit(0)
    print(pid, flush=True)
    time.sleep(30)

def helper():
    time.sleep(30)

{"rank": rank, "mpirun": mpirun, "zombie": zombie, "helper": helper}[role]()
'''


def _python():
    """``(argv0, env_filter)`` for a plain python, or ``(None, None)``.

    The FAST battery runs this under python, so ``sys.executable`` is it.
    Under freecadcmd (``tests/run_gate.py``) it is FreeCAD, so a python is
    found on PATH and given ``foreign_python_env`` — FreeCAD's AppImage
    exports a PYTHONHOME that would otherwise break it (the same rule as
    solver_timeout's).
    """
    from emstudio.solvers import base
    if os.path.basename(sys.executable).lower().startswith("python"):
        return sys.executable, None
    for n in ("python3", "python"):
        p = shutil.which(n)
        if p:
            return p, base.foreign_python_env
    return None, None


def _env_lines(env_filter):
    """sh lines giving the stand-in the environment ``env_filter`` would."""
    if env_filter is None:
        return ""
    want = env_filter(dict(os.environ))
    lines = []
    for k in sorted(set(os.environ) | set(want)):
        if k not in want:
            lines.append("unset %s\n" % k)
        elif os.environ.get(k) != want[k]:
            lines.append("export %s=%s\n" % (k, shlex.quote(want[k])))
    return "".join(lines)


class _MpiLeg:
    """One parallel step run through ``run_chain(ranks=2)``.

    Its own case directory holds a ``bin/`` that the leg's bashrc puts first
    on PATH — ``decomposePar`` / ``reconstructPar`` that do nothing, the rank
    stand-in as ``fakeFoam`` (a name ``_is_solver_step`` takes for a solver)
    and, unless ``mpirun`` is None, the launcher stand-in as ``mpirun``.
    Every rank is found through the files it writes in that directory —
    never by name in the process table, so two copies of this gate cannot
    see or kill each other's ranks.
    """

    def __init__(self, wd, name, py, env_filter, mpirun="openmpi",
                 stubborn=False, notes_term=False):
        self.dir = os.path.join(wd, name)
        bindir = os.path.join(self.dir, "bin")
        os.makedirs(bindir)
        self.beat = os.path.join(self.dir, "rank")
        standin = os.path.join(wd, "mpi_standin.py")
        env = _env_lines(env_filter)

        def run(role):
            return env + 'exec %s %s %s "$@"\n' % (
                shlex.quote(py), shlex.quote(standin), role)
        tools = {"decomposePar": "exit 0\n", "reconstructPar": "exit 0\n",
                 "fakeFoam": run("rank")}
        if mpirun:
            tools["mpirun"] = run("mpirun")
        for tool, body in tools.items():
            path = os.path.join(bindir, tool)
            with open(path, "w") as fh:
                fh.write("#!/bin/sh\n" + body)
            os.chmod(path, 0o755)
        bashrc = os.path.join(self.dir, "bashrc")
        with open(bashrc, "w") as fh:
            fh.write('export PATH=%s:"$PATH"\n' % shlex.quote(bindir))
            fh.write("export EMSTUDIO_FAKE_BEAT=%s\n" % shlex.quote(self.beat))
            if mpirun:
                fh.write("export EMSTUDIO_FAKE_MPIRUN=%s\n" % mpirun)
            if stubborn:
                fh.write("export EMSTUDIO_FAKE_RANK_IGNORES_TERM=1\n")
            if notes_term:
                fh.write("export EMSTUDIO_FAKE_RANK_NOTES_TERM=1\n")
        self.info = _FakeInfo(bashrc)
        self.seen = {}

    def ids(self):
        """``{rank: (pid, pgid, sid)}`` for every rank that has started."""
        out = {}
        for path in glob.glob(self.beat + ".*.ids"):
            try:
                with open(path) as fh:
                    pid, pgid, sid = (int(v) for v in fh.read().split())
            except (OSError, ValueError):
                continue
            out[path[len(self.beat) + 1:-len(".ids")]] = (pid, pgid, sid)
        return out

    def beats(self):
        out = {}
        for r in self.ids():
            try:
                with open("%s.%s" % (self.beat, r)) as fh:
                    out[r] = int(fh.read() or 0)
            except (OSError, ValueError):
                out[r] = 0
        return out

    def wait_running(self, n=2, timeout=20.0):
        """True once ``n`` ranks' heartbeats have been seen ADVANCING."""
        t_end = time.monotonic() + timeout
        while time.monotonic() < t_end:
            b1 = self.beats()
            if len(b1) >= n:
                time.sleep(0.2)
                b2 = self.beats()
                if all(b2.get(r, 0) > b1[r] for r in b1):
                    return True
            time.sleep(0.05)
        return False

    def starts(self):
        """``{rank: wall-clock time it started}``."""
        out = {}
        for r in self.ids():
            try:
                with open("%s.%s.start" % (self.beat, r)) as fh:
                    out[r] = float(fh.read())
            except (OSError, ValueError):
                pass
        return out

    def still_running(self):
        """Ranks whose heartbeat still moves over 0.6 s."""
        b1 = self.beats()
        time.sleep(0.6)
        b2 = self.beats()
        return sorted(r for r in b2 if b2[r] > b1.get(r, 0))

    def _launcher_log(self):
        try:
            with open(self.beat + ".mpirun-terms") as fh:
                return fh.read()
        except OSError:
            return ""

    def terms(self):
        """How many SIGTERMs the launcher stand-in received."""
        return self._launcher_log().count("SIGTERM")

    def helper_pid(self):
        """The clean-up helper the launcher started on SIGTERM, or None."""
        for line in self._launcher_log().splitlines():
            if line.startswith("helper "):
                return int(line.split()[1])
        return None

    def cancel_when_running(self, cancel, probe=None, n=2):
        """Fire ``cancel`` once both ranks run (after ``probe(self)``, which
        reads the process table while the step is still whole). Fires anyway
        after 20 s, with ``seen["running"]`` False — a positive control below
        then fails instead of the leg hanging."""
        def watch():
            self.seen["running"] = self.wait_running(n=n)
            if probe is not None and self.seen["running"]:
                probe(self)
            self.seen["t"] = time.monotonic()
            cancel.set()
        threading.Thread(target=watch, name="cancel-watch",
                         daemon=True).start()

    def log_tail(self, name="log.mpirun"):
        try:
            with open(os.path.join(self.dir, name), errors="replace") as fh:
                return " | ".join(fh.read().strip().splitlines()[-3:])
        except OSError:
            return "(no %s)" % name

    def hygiene(self):
        """SIGKILL any rank still alive — only a pid still in the session it
        recorded, so a recycled pid is never touched. The launcher's helper
        lives in the same session as the ranks."""
        ids = list(self.ids().values())
        pids = [(pid, sid) for pid, _pgid, sid in ids]
        if ids and self.helper_pid():
            pids.append((self.helper_pid(), ids[0][2]))
        for pid, sid in pids:
            try:
                if os.getsid(pid) == sid:
                    os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


def _ps_state(pid):
    """``ps``'s STAT for ``pid``: "" when there is no such process."""
    return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)],
                          capture_output=True, text=True).stdout.strip()


def main():
    from emstudio.solvers.openfoam import runner

    print("EMStudio run_chain cancellation gate")
    why = _unavailable()
    if why:
        print("  SKIP: {0}".format(why))
        print("")
        print("OPENFOAM-RUNNER-CANCEL GATE SKIPPED — NOT RUN, NOTHING PROVED")
        return _SKIP_RC

    wd = tempfile.mkdtemp(prefix="emstudio-cancelgate-")
    try:
        _checks(wd)
        _mpi_checks(wd)
    finally:
        shutil.rmtree(wd, ignore_errors=True)

    print("")
    if FAILURES:
        print("FAILED {0} check(s): {1}".format(
            len(FAILURES), "; ".join(FAILURES[:5])))
        return 1
    print("OPENFOAM-RUNNER-CANCEL GATE PASSED")
    return 0


def _checks(wd):
    from emstudio.solvers.openfoam import runner

    bashrc = os.path.join(wd, "bashrc")
    with open(bashrc, "w") as fh:
        fh.write("# empty on purpose: sourcing this is a no-op\n")
    info = _FakeInfo(bashrc)

    # --- control: an uncancelled chain still runs and reports ok -----------
    rep = runner.run_chain(wd, info=info, steps=("true",), timeout=60)
    check("control chain (no cancel) completes ok",
          rep.get("ok") is True and not rep.get("cancelled"),
          str({k: rep.get(k) for k in ("ok", "failed_at", "error")}))

    # --- cancel mid-step: must stop THE WHOLE TREE, promptly ---------------
    marker = _marker("987.711")         # unique argv, ps-greppable
    cancel = threading.Event()
    threading.Timer(0.7, cancel.set).start()
    t0 = time.monotonic()
    rep = runner.run_chain(wd, info=info, steps=(marker,), timeout=120,
                           cancel=cancel)
    elapsed = time.monotonic() - t0
    check("cancelled chain returns promptly", elapsed < 15.0,
          "%.1f s (the step alone would run ~987 s)" % elapsed)
    check("report says cancelled, not merely failed",
          rep.get("cancelled") is True and rep.get("ok") is False
          and rep.get("failed_at") == marker,
          str({k: rep.get(k) for k in ("ok", "cancelled", "failed_at",
                                       "error")}))

    # ⚠ The CHILD must be dead, not orphaned. Give the group kill a moment,
    # then look for the child's EXACT argv in the process table.
    time.sleep(1.0)

    # ⚠ POSITIVE CONTROL, and it is not ceremony. The check below passes on an
    # EMPTY match list — which is also what a blind probe returns: no `ps`, a
    # `ps` that errored, an argv rendering this exact-match can never equal.
    # Any of those would make the one check that catches an orphaned solver
    # pass on every box forever, which is precisely the regression this gate
    # exists to catch. So prove the instrument can see a live process of
    # exactly this shape before believing it that the real child is gone.
    # A distinct number (…998) so it can never collide with a chain marker,
    # and it is held by a handle we kill ourselves — never pkill'd by name.
    sentinel_argv = _marker("987.719")
    sentinel = subprocess.Popen(sentinel_argv.split())
    try:
        time.sleep(0.4)
        seen = _argv_alive(sentinel_argv)
        check("orphan probe can SEE a live process (detector not blind)",
              bool(seen), "ps -eo args matched %d exact line(s)" % len(seen))
    finally:
        sentinel.kill()
        sentinel.wait()

    alive = _argv_alive(marker)
    check("the step's child process is dead (no orphaned solver)",
          not alive, "; ".join(alive[:3]))
    if alive:                           # never leave a stray behind on a FAIL
        _kill_exact(marker)

    # --- run_cht THREADS cancel through — both chains ----------------------
    # The mechanism above lives in run_chain; the CHT dialog's "real Cancel"
    # headline additionally depends on run_cht PASSING cancel to its two
    # run_chain calls. Dropping either `cancel=cancel` reverts to the
    # pre-08-17 uncancellable behavior with the whole battery green — this
    # pins the plumbing. The chain steps are monkeypatched to sleeps (the
    # chain itself is proven above); write_region_fields is stubbed for the
    # solve-phase case because only a genuinely split mesh has the interface
    # patches it discovers — the subject here is cancel/cancelled PLUMBING.
    from emstudio.solvers.openfoam.cht import ChtCase

    tiny = ChtCase(n_solid=3, n_fluid=3, iterations=10)
    real_mesh = runner.CHT_MESH_STEPS
    real_solve = runner.CHT_SOLVE_STEPS
    real_wrf = runner.write_region_fields
    try:
        # (a) cancel during the MESH chain
        runner.CHT_MESH_STEPS = (_marker("987.712"),)
        cancel = threading.Event()
        threading.Timer(0.7, cancel.set).start()
        t0 = time.monotonic()
        wd_a = os.path.join(wd, "cht_a")
        rep, means = runner.run_cht(wd_a, tiny, info=info, timeout=120,
                                    cancel=cancel)
        check("run_cht cancels during the mesh chain, promptly",
              time.monotonic() - t0 < 15.0 and means is None
              and rep.get("cancelled") is True and rep.get("ok") is False,
              str({k: rep.get(k) for k in ("ok", "cancelled", "failed_at")}))

        # (b) cancel during the SOLVE chain — and the ``cancelled`` marker
        # must SURVIVE into run_cht's merged report (it was dropped once).
        runner.CHT_MESH_STEPS = ("true",)
        runner.CHT_SOLVE_STEPS = (_marker("987.713"),)
        runner.write_region_fields = lambda case_dir, case=None: {}
        cancel = threading.Event()
        threading.Timer(0.7, cancel.set).start()
        t0 = time.monotonic()
        wd_b = os.path.join(wd, "cht_b")
        rep, means = runner.run_cht(wd_b, tiny, info=info, timeout=120,
                                    cancel=cancel)
        check("run_cht cancels during the solve chain, promptly",
              time.monotonic() - t0 < 15.0 and means is None
              and rep.get("ok") is False,
              str({k: rep.get(k) for k in ("ok", "cancelled", "failed_at")}))
        check("a solve-phase cancel reads as CANCELLED, not solver failure",
              rep.get("cancelled") is True,
              "run_chain's contract: cancelled distinguishes 'the user "
              "stopped it' from 'it broke' — run_cht must not drop it "
              "when merging the solve sub-report")
    finally:
        runner.CHT_MESH_STEPS = real_mesh
        runner.CHT_SOLVE_STEPS = real_solve
        runner.write_region_fields = real_wrf
    for m in (_marker("987.712"), _marker("987.713")):
        _kill_exact(m)                  # hygiene; nothing should match


#: What ``parallel_chain`` turns the stand-in solver step into.
_MPI_STEP = "mpirun -np 2 fakeFoam -parallel"

#: A process that runs ``run_chain`` and is then killed, as FreeCAD dies:
#: ``parent.py ROOT CASE BASHRC RANKS KILL_S``. ``KILL_S`` shortens the
#: watchdog's SIGTERM-to-SIGKILL gap so the gate need not wait 10 s
#: (``shipped`` keeps runner's own value — the serial and MPI legs use it);
#: ``KILL_S = closed-std`` instead closes fds 0-2 and runs one short step.
_PARENT = r'''
import os, sys
root, case, bashrc, ranks, kill_s = sys.argv[1:6]
sys.path.insert(0, root)
from emstudio.solvers.openfoam import runner
class Info:
    found, fork, native_root, wsl_distro = True, "esi", "", ""
    def __init__(self, bashrc):
        self.bashrc = bashrc
    def describe(self):
        return "fake OpenFOAM (watchdog parent)"
if kill_s == "closed-std":
    # A FreeCAD started with stdin/stdout/stderr CLOSED: a bare os.pipe()
    # now lands on them (the positive control, recorded), and run_chain must
    # still run a step to its end.
    for fd in (0, 1, 2):
        os.close(fd)
    probe = os.pipe()
    for fd in probe:
        os.close(fd)
    rep = runner.run_chain(case, info=Info(bashrc), steps=("sleep 1.5",),
                           timeout=60)
    with open(os.path.join(case, "closed-std.result"), "w") as fh:
        fh.write("%d %d %s" % (probe[0], probe[1], rep.get("ok")))
    os._exit(0)
if kill_s != "shipped":
    runner._WATCHDOG_KILL_S = int(kill_s)
runner.run_chain(case, info=Info(bashrc), steps=("fakeFoam",),
                 ranks=int(ranks), timeout=600)
'''


def _gone_within(leg, seconds):
    """Poll until no rank's heartbeat moves; the ranks still beating at the
    deadline (empty = all gone in time)."""
    t_end = time.monotonic() + seconds
    alive = leg.still_running()
    while alive and time.monotonic() < t_end:
        alive = leg.still_running()
    return alive


def _session_routes():
    """``[(name, scan)]`` — every session scan this OS can run. Linux runs
    both, so a break in the macOS route (``ps``) is caught here too, not
    only on a Mac."""
    from emstudio.solvers.openfoam import runner
    routes = [("ps", runner._session_pids_ps)]
    if sys.platform.startswith("linux"):
        routes.insert(0, ("/proc", runner._session_pids_proc))
    return routes


def _mpi_checks(wd):
    from emstudio.solvers.openfoam import runner

    print("")
    print("  -- parallel steps: MPI ranks in process groups of their own --")
    py, env_filter = _python()
    check("a plain python for the MPI stand-ins", py is not None,
          py or "none on PATH, and this process is not one")
    if py is None:
        return
    with open(os.path.join(wd, "mpi_standin.py"), "w") as fh:
        fh.write(_MPI_STANDIN)
    rank_pids = {}

    # --- the session scans, read while a parallel step is whole ------------
    scans = {}

    def probe(leg):
        ids = leg.ids()
        sid = next(iter(ids.values()))[2]
        rank_pids.update((r, v[0]) for r, v in ids.items())
        for name, scan in _session_routes():
            scans[name] = scan(sid)
        scans["dispatch"] = runner._session_pids(sid)

    # --- leg 1: cancel, Open MPI-shaped launcher ----------------------------
    leg = _MpiLeg(wd, "mpi_cancel", py, env_filter)
    try:
        cancel = threading.Event()
        leg.cancel_when_running(cancel, probe)
        rep = runner.run_chain(leg.dir, info=leg.info, steps=("fakeFoam",),
                               ranks=2, timeout=120, cancel=cancel)
        stop_s = time.monotonic() - leg.seen.get("t", time.monotonic())
        ids = leg.ids()
        sids = {v[2] for v in ids.values()}
        # ⚠ POSITIVE CONTROL: without Open MPI's layout — every rank leading
        # its own group, inside the step's session — this leg would pass
        # against the old group kill too, and prove nothing.
        check("stand-in ranks ran, each leading its OWN process group inside "
              "the step's session (Open MPI's layout)",
              leg.seen.get("running") is True and len(ids) == 2
              and all(pgid == pid and pgid != sid
                      for pid, pgid, sid in ids.values())
              and len(sids) == 1 and os.getsid(0) not in sids,
              "running=%r ids=%r" % (leg.seen.get("running"), ids))
        want = set(rank_pids.values())
        for name, scan in _session_routes():
            got = scans.get(name)
            check("session scan (%s) finds both ranks of a live step" % name,
                  got is not None and want <= set(got),
                  "ranks %s, scan %s" % (sorted(want), got))
        if sys.platform.startswith("linux"):
            check("the /proc and ps session scans agree",
                  scans.get("/proc") is not None
                  and set(scans.get("/proc") or ()) == set(scans.get("ps") or ()),
                  "/proc %s vs ps %s" % (scans.get("/proc"), scans.get("ps")))
        check("_session_pids (the scan _kill_job uses) finds both ranks",
              want <= set(scans.get("dispatch") or ()),
              "ranks %s, scan %s" % (sorted(want), scans.get("dispatch")))
        check("parallel cancel: report says cancelled, at the mpirun step",
              rep.get("cancelled") is True and rep.get("ok") is False
              and rep.get("failed_at") == _MPI_STEP,
              str({k: rep.get(k) for k in ("ok", "cancelled", "failed_at")}))
        # A stop that waits out the whole grace has SIGKILLed mpirun in the
        # middle of its own clean-up (Open MPI's session dir and /dev/shm
        # files are then left behind) — it means SIGTERM reached nobody, or
        # something already gone still counted as alive.
        check("parallel cancel returns inside the grace (%.0f s)"
              % runner._KILL_GRACE_S, stop_s < runner._KILL_GRACE_S,
              "%.2f s from the cancel" % stop_s)
        check("mpirun got exactly ONE SIGTERM", leg.terms() == 1,
              "%d received" % leg.terms())
        # The helper mpirun started on that SIGTERM was not in the stop's
        # first list. Gone now, inside the grace (checked above), means a
        # later read found it and SIGTERMed it — a stop that only killed
        # what it saw first would have waited out the grace for it.
        helper = leg.helper_pid()
        state = _ps_state(helper) if helper else "?"
        check("a process born DURING the stop (mpirun's clean-up helper) is "
              "stopped too", helper is not None
              and (state == "" or state.startswith("Z")),
              "helper pid %r, ps STAT %r" % (helper, state))
        alive = leg.still_running()
        check("parallel cancel: no MPI rank left running", not alive,
              "ranks still beating: %s" % alive)
    finally:
        leg.hygiene()

    # --- leg 2: timeout, same launcher -------------------------------------
    leg = _MpiLeg(wd, "mpi_timeout", py, env_filter)
    try:
        # The step's limit runs from ITS launch, after decomposePar, so a
        # rank that started before t0 + 3 s started before the limit hit.
        t0 = time.time()
        rep = runner.run_chain(leg.dir, info=leg.info, steps=("fakeFoam",),
                               ranks=2, timeout=3)
        beats, starts = leg.beats(), leg.starts()
        # ⚠ "Its heartbeat moved" is not enough: a rank started AFTER the
        # limit is caught by the stop a moment later and can still tick
        # twice (a mutant that delays the ranks past the limit passed that
        # way, 2026-10-19). Started before the limit, and ran >= 0.5 s.
        check("timeout leg: both ranks started before the limit and were "
              "running when it hit", len(beats) == 2 and len(starts) == 2
              and all(t < t0 + 3.0 for t in starts.values())
              and all(v >= 10 for v in beats.values()),
              "heartbeats %s, started %s s after the chain"
              % (beats, sorted(round(t - t0, 2) for t in starts.values())))
        check("parallel timeout: report says timed out, at the mpirun step",
              rep.get("ok") is False and not rep.get("cancelled")
              and rep.get("failed_at") == _MPI_STEP
              and "timed out" in str(rep.get("error")),
              str({k: rep.get(k) for k in ("ok", "failed_at", "error")}))
        alive = leg.still_running()
        check("parallel timeout: no MPI rank left running", not alive,
              "ranks still beating: %s" % alive)
    finally:
        leg.hygiene()

    # --- leg 3: ranks ignore SIGTERM and their launcher abandons them -------
    leg = _MpiLeg(wd, "mpi_abandoned", py, env_filter, mpirun="abandon",
                  stubborn=True)
    try:
        cancel = threading.Event()
        leg.cancel_when_running(cancel)
        rep = runner.run_chain(leg.dir, info=leg.info, steps=("fakeFoam",),
                               ranks=2, timeout=120, cancel=cancel)
        stop_s = time.monotonic() - leg.seen.get("t", time.monotonic())
        # ⚠ POSITIVE CONTROL: the stop must have had to wait out the grace —
        # proof the ranks really outlived SIGTERM, so that what stopped them
        # was the SIGKILL this leg exists to exercise.
        check("abandoned ranks outlived SIGTERM: the stop waited out the "
              "grace", leg.seen.get("running") is True
              and stop_s >= runner._KILL_GRACE_S - 0.2
              and rep.get("cancelled") is True,
              "running=%r, %.2f s from the cancel, cancelled=%r"
              % (leg.seen.get("running"), stop_s, rep.get("cancelled")))
        alive = leg.still_running()
        check("ranks that ignore SIGTERM, abandoned by their launcher, are "
              "SIGKILLed", not alive, "ranks still beating: %s" % alive)
    finally:
        leg.hygiene()

    # --- leg 3b: abandoned ranks that DO honour SIGTERM ---------------------
    # The legs above cannot tell who stopped the ranks: in leg 1 the
    # launcher stand-in stops its own, and in leg 3 the ranks ignore SIGTERM.
    # Here the launcher walks away and nothing but the stop's OWN SIGTERM
    # reaches a rank, so a stop that signalled only bash's process group
    # waits out the grace (review, 2026-10-19: that mutant passed the gate).
    leg = _MpiLeg(wd, "mpi_abandoned_obedient", py, env_filter,
                  mpirun="abandon")
    try:
        cancel = threading.Event()
        leg.cancel_when_running(cancel)
        rep = runner.run_chain(leg.dir, info=leg.info, steps=("fakeFoam",),
                               ranks=2, timeout=120, cancel=cancel)
        stop_s = time.monotonic() - leg.seen.get("t", time.monotonic())
        alive = leg.still_running()
        check("ranks abandoned by their launcher get the stop's OWN SIGTERM "
              "(gone inside the grace)", leg.seen.get("running") is True
              and rep.get("cancelled") is True
              and stop_s < runner._KILL_GRACE_S and not alive,
              "running=%r, %.2f s from the cancel, ranks still beating: %s"
              % (leg.seen.get("running"), stop_s, alive))
    finally:
        leg.hygiene()

    # --- leg 4: the REAL mpirun, where there is one -------------------------
    real = shutil.which("mpirun")
    if real is None:
        print("  ----  real mpirun: none on PATH — leg not run (the stand-in "
              "legs above carry the proof)")
    else:
        leg = _MpiLeg(wd, "mpi_real", py, env_filter, mpirun=None)
        try:
            cancel = threading.Event()
            leg.cancel_when_running(cancel)
            rep = runner.run_chain(leg.dir, info=leg.info,
                                   steps=("fakeFoam",), ranks=2,
                                   timeout=120, cancel=cancel)
            seen_ranks = len(leg.ids())
            if not leg.seen.get("running") and seen_ranks == 0:
                # An mpirun that cannot start a rank here (one core, a
                # broken install) is this box's problem, not the runner's.
                print("  ----  real mpirun (%s) started no rank in 20 s — leg "
                      "not run: %s" % (real, leg.log_tail()))
            elif not leg.seen.get("running"):
                # Ranks STARTED but were not seen running as two: that is
                # this leg failing, never "not run" (review, 2026-10-19: an
                # MPICH-shaped mpirun, before PMI_RANK, wrote both ranks to
                # one file and the leg reported itself not run, gate green).
                check("real mpirun (%s): both ranks seen running" % real,
                      False, "%d rank file(s); %s"
                      % (seen_ranks, leg.log_tail()))
            else:
                alive = leg.still_running()
                check("real mpirun (%s): cancel stops every rank" % real,
                      rep.get("cancelled") is True and not alive,
                      "cancelled=%r, ranks still beating: %s"
                      % (rep.get("cancelled"), alive))
        finally:
            leg.hygiene()

    # --- the process table is lost in the middle of a stop ----------------
    # The first scan works, every later one cannot read the table: the stop
    # must SIGKILL the last list it saw at once — not wait out the grace
    # blind, and not give up with the ranks alive.
    real_scan = runner._session_pids
    calls = []

    def blind_after_first(sid):
        calls.append(sid)
        return real_scan(sid) if len(calls) == 1 else None
    leg = _MpiLeg(wd, "mpi_blind", py, env_filter, mpirun="abandon",
                  stubborn=True)
    try:
        runner._session_pids = blind_after_first
        cancel = threading.Event()
        leg.cancel_when_running(cancel)
        rep = runner.run_chain(leg.dir, info=leg.info, steps=("fakeFoam",),
                               ranks=2, timeout=120, cancel=cancel)
        stop_s = time.monotonic() - leg.seen.get("t", time.monotonic())
        runner._session_pids = real_scan
        alive = leg.still_running()
        check("process table lost mid-stop: the last list seen is SIGKILLed "
              "at once", leg.seen.get("running") is True
              and rep.get("cancelled") is True and len(calls) >= 2
              and not alive and stop_s < runner._KILL_GRACE_S,
              "running=%r scans=%d, %.2f s from the cancel, ranks still "
              "beating: %s" % (leg.seen.get("running"), len(calls), stop_s,
                               alive))
    finally:
        runner._session_pids = real_scan
        leg.hygiene()

    # --- a step still forking at the deadline -----------------------------
    # A bash that ignores SIGTERM and forks in a loop: children born after
    # the stop's last read of the table can only be reached by killing the
    # step's process group in one call (review, 2026-10-19: the per-pid
    # SIGKILL alone left 6-7 running, 5/5). Its children inherit the ignored
    # SIGTERM, so all of them must fall to the SIGKILL.
    forker = os.path.join(wd, "forker.sh")
    with open(forker, "w") as fh:
        # It stops forking by itself after 8 s (bash's SECONDS; the leg needs
        # ~4) and its children sleep 10 s, so a gate that breaks badly leaves
        # nothing for long. ⚠ Measured why: a forker with neither limit,
        # orphaned by a killed mutation run, kept ~3,000 sleeps alive for
        # 7 minutes (2026-10-19).
        fh.write('echo $$ > %s\ntrap "" TERM\nend=$((SECONDS + 8))\n'
                 'while [ "$SECONDS" -lt "$end" ]; do sleep 10 & sleep 0.005;'
                 " done\n" % shlex.quote(forker + ".pid"))
    fork_seen = {}
    cancel = threading.Event()

    def watch_forker():
        t_end = time.monotonic() + 20
        while time.monotonic() < t_end and "sid" not in fork_seen:
            try:
                with open(forker + ".pid") as fh:
                    pid = int(fh.read())
                fork_seen["sid"] = os.getsid(pid)
                fork_seen["pid"] = pid
            except (OSError, ValueError):
                time.sleep(0.05)
        time.sleep(0.5)
        fork_seen["t"] = time.monotonic()
        cancel.set()
    threading.Thread(target=watch_forker, name="forker-watch",
                     daemon=True).start()
    # ⚠⚠ The clean-up below SIGKILLs a whole SESSION and its group. If the
    # step ever ran in THIS process's session (a regression that drops
    # start_new_session), that would kill the gate and whatever started it
    # — a battery, a terminal, FreeCAD. It did, in a mutation run
    # (2026-10-19): the suite and its shell died. So the session must be a
    # different one, or nothing is touched and the leg fails.
    own_sid = os.getsid(0)
    sid = None
    try:
        rep = runner.run_chain(wd, info=_FakeInfo(os.path.join(wd, "bashrc")),
                               steps=("bash " + shlex.quote(forker),),
                               timeout=120, cancel=cancel)
        stop_s = time.monotonic() - fork_seen.get("t", time.monotonic())
        sid = fork_seen.get("sid")
        if sid == own_sid:
            sid = None                  # not the step's own: hands off
        time.sleep(0.3)
        left = real_scan(sid) if sid else None
        check("forking step, in a session of its own, ignored SIGTERM: the "
              "stop waited out the grace",
              sid is not None and rep.get("cancelled") is True
              and stop_s >= runner._KILL_GRACE_S - 0.2,
              "session %r (this gate's: %d), %.2f s from the cancel"
              % (fork_seen.get("sid"), own_sid, stop_s))
        check("a step still forking at the deadline leaves nothing in its "
              "session (its group SIGKILLed in one call)", left == [],
              "%s left: %s" % (len(left) if left is not None else "?",
                               (left or [])[:8]))
    finally:
        if fork_seen.get("sid") == own_sid and fork_seen.get("pid"):
            # In OUR session: stop the forker alone, by its pid (its
            # children are 10 s sleeps that end by themselves).
            try:
                os.kill(fork_seen["pid"], signal.SIGKILL)
            except OSError:
                pass
        if sid and sid != own_sid:      # never leave the forker's brood
            for pid in real_scan(sid) or ():
                try:
                    os.kill(pid, signal.SIGKILL)
                except OSError:
                    pass
            try:
                os.killpg(sid, signal.SIGKILL)
            except OSError:
                pass

    _watchdog_checks(wd, py, env_filter)

    # --- a zombie in the session is not waited for -------------------------
    # The stop waits for the session to EMPTY; a zombie has exited already
    # and cannot be killed, so a scan that counted one would hold every
    # stop to the full grace and then SIGKILL everything.
    env = env_filter(dict(os.environ)) if env_filter else None
    holder = subprocess.Popen([py, os.path.join(wd, "mpi_standin.py"),
                               "zombie"], stdout=subprocess.PIPE, text=True,
                              env=env, start_new_session=True)
    try:
        child = int(holder.stdout.readline().strip() or 0)
        state = ""
        t_end = time.monotonic() + 5
        while child and time.monotonic() < t_end:
            state = _ps_state(child)
            if state.startswith("Z"):
                break
            time.sleep(0.05)
        check("zombie control: the holder's child is a zombie in its session",
              state.startswith("Z"), "pid %d state %r" % (child, state))
        for name, scan in _session_routes():
            got = scan(holder.pid)
            check("session scan (%s) skips a zombie, keeps the live holder"
                  % name, got is not None and holder.pid in got
                  and child not in got,
                  "holder %d, zombie %d, scan %s" % (holder.pid, child, got))
    finally:
        holder.kill()
        holder.wait()
        holder.stdout.close()


def _watchdog_checks(wd, py, env_filter):
    """The step must not outlive the process that runs it (2026-10-19).

    Each step runs in a session of its own, so nothing that ends FreeCAD —
    Ctrl-C, `timeout`, a closed terminal, a crash — reached it: measured, the
    step ran on in 40 of 40 cases. Now a watchdog in the step's bash reads a
    pipe whose write end only the parent holds and stops the step the moment
    that end closes; and an exception leaving run_chain's wait (Ctrl-C under
    freecadcmd raises KeyboardInterrupt there) stops the step first.
    """
    from emstudio.solvers.openfoam import runner

    print("")
    print("  -- the step does not outlive what runs it --")
    own_sid = os.getsid(0)
    info = _FakeInfo(os.path.join(wd, "bashrc"))

    # --- a finished step: read right, and nothing left behind --------------
    # The watchdog is a second process in the step's session. The step's
    # bash must end it before exiting; a watchdog left behind would wake
    # when run_chain closes its end, and signal a group that no longer
    # holds the step.
    rec = os.path.join(wd, "rec.sh")
    with open(rec, "w") as fh:
        fh.write("echo $PPID > %s\n" % shlex.quote(rec + ".sid"))
    rep = runner.run_chain(wd, info=info, steps=("bash " + shlex.quote(rec),),
                           timeout=60)
    try:
        with open(rec + ".sid") as fh:
            sid = int(fh.read())
    except (OSError, ValueError):
        sid = None
    left = None
    if sid is not None and sid != own_sid:      # never our own session
        t_end = time.monotonic() + 1.5
        left = runner._session_pids(sid)
        while left and time.monotonic() < t_end:
            time.sleep(0.05)
            left = runner._session_pids(sid)
    check("a finished step reads as ok and leaves nothing in its session "
          "(its watchdog included)", rep.get("ok") is True and left == [],
          "ok=%r, session %r, left %r" % (rep.get("ok"), sid, left))
    if left and sid is not None and sid != own_sid:
        for pid in left:
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass
    rep = runner.run_chain(wd, info=info, steps=("false",), timeout=60)
    rcs = [s.get("rc") for s in rep.get("steps", [])]
    check("a failing step still reads as failed (rc 1) through the "
          "watchdog's script", rep.get("ok") is False
          and rep.get("failed_at") == "false" and rcs == [1],
          "ok=%r failed_at=%r rcs=%r" % (rep.get("ok"), rep.get("failed_at"),
                                         rcs))

    # --- the process table cannot be read, or cannot be believed ----------
    # No /proc and no `ps` (a sandbox) → None; a /proc from another pid
    # namespace → an EMPTY list while the step's bash is plainly running
    # (review, 2026-10-19: under `unshare -Urpf` the stop then signalled
    # nothing). Both must fall back to the group kill used before
    # 2026-10-19, which still reaches a serial step's solver. The call count
    # proves the patched scan was the one consulted; "at once" proves the
    # fallback ran (the watchdog would also end the step ~5 s later, once
    # run_chain gave up — a mutant that disabled the fallback passed so).
    # ⚠ The step CATCHES SIGTERM and runs on, so the fallback's SIGKILL half
    # is what must stop it (review, 2026-10-19: deleting the SIGKILL passed;
    # a child that merely ignored SIGTERM passed too once it stopped
    # ignoring it).
    # ⚠ That SIGTERM came FIRST is read from what the runner SENT — every
    # os.killpg it makes, spied in its own module — not from the step's note.
    # Here the group's leader is the step's bash, which dies on SIGTERM at
    # once, so the fallback's SIGKILL follows within milliseconds; the
    # stand-in's handler must be scheduled and create its note file in that
    # gap, and on a busy CI runner it can lose that race to the SIGKILL. It
    # went red so twice in four GitHub runs (11-14; 1 in 40 before), never
    # once in 12 local runs on two loaded cores. The spy's list is fixed by
    # the runner's own calls, so no scheduling can change it: SIGTERM, then
    # SIGKILL, to the step's group. The note is still printed, as evidence.
    real_scan = runner._session_pids
    for n, (answer, what) in enumerate(
            ((None, "process table unreadable"),
             ([], "an EMPTY scan while the step's bash runs"))):
        leg = _MpiLeg(wd, "fallback_%d" % n, py, env_filter, notes_term=True)
        calls = []
        sent = []

        def patched(sid, answer=answer, calls=calls):
            calls.append(sid)
            return answer
        try:
            cancel = threading.Event()
            leg.cancel_when_running(cancel, n=1)
            runner._session_pids = patched
            runner.os = _KillpgSpy(os, sent)
            try:
                rep = runner.run_chain(leg.dir, info=leg.info,
                                       steps=("fakeFoam",), timeout=120,
                                       cancel=cancel)
            finally:
                runner._session_pids = real_scan
                runner.os = os
            stop_s = time.monotonic() - leg.seen.get("t", time.monotonic())
            noted = bool(glob.glob(leg.beat + ".*.term"))
            alive = _gone_within(leg, 1.0)
            # The step's group: the stand-in's own pgid, which it wrote down
            # as it started (the step's bash leads it — start_new_session).
            groups = {ids[1] for ids in leg.ids().values()}
            to_step = [sig for pg, sig in sent if pg in groups]
            check("%s: the group kill still stops the step at once — "
                  "SIGTERM then SIGKILL to its group, and the SIGKILL is what "
                  "stops it (it catches SIGTERM and runs on)" % what,
                  leg.seen.get("running") is True
                  and rep.get("cancelled") is True and bool(calls)
                  and bool(groups)
                  and to_step == [signal.SIGTERM, signal.SIGKILL]
                  and not alive and stop_s < 3.0,
                  "running=%r cancelled=%r scans=%d, sent to the step's group "
                  "%s %s, noted SIGTERM=%r, %.2f s from the cancel, still "
                  "beating: %s"
                  % (leg.seen.get("running"), rep.get("cancelled"),
                     len(calls), sorted(groups),
                     [signal.Signals(s).name for s in to_step], noted,
                     stop_s, alive))
        finally:
            runner.os = os
            leg.hygiene()

    # --- the watchdog's SIGKILL gap ---------------------------------------
    # The parent legs below use runner's own value, but a TERM-ignoring
    # step needs a short one; this pins the shipped number itself. Below
    # mpirun's measured clean-up (2.2 s at most) the watchdog would SIGKILL
    # mpirun mid-clean-up and orphan its ranks — the race _stop_session
    # exists to avoid (review, 2026-10-19: 0 passed the gate).
    check("the watchdog's SIGKILL gap outlasts mpirun's own clean-up "
          "(> 2.2 s, and the stop's grace)",
          runner._WATCHDOG_KILL_S > max(2.2, runner._KILL_GRACE_S),
          "_WATCHDOG_KILL_S = %r, _KILL_GRACE_S = %r"
          % (runner._WATCHDOG_KILL_S, runner._KILL_GRACE_S))

    # --- the parent DIES mid-step -----------------------------------------
    # A plain-python parent runs run_chain and is SIGKILLed, as FreeCAD dies
    # of a crash or `kill -9` (no Python runs; the kernel closes its pipe
    # end, as for every other way FreeCAD dies). Started in a session of its
    # own, like a terminal job, and only ITS pid is ever signalled.
    parent_py = os.path.join(wd, "parent.py")
    with open(parent_py, "w") as fh:
        fh.write(_PARENT)
    env = env_filter(dict(os.environ)) if env_filter else None
    legs = (
        # name, ranks, ranks ignore SIGTERM, watchdog SIGKILL gap, limit
        ("serial", 1, False, "shipped", 3.0),
        ("MPI", 2, False, "shipped", 4.0),
        ("TERM-ignoring serial", 1, True, 2, 5.0),
    )
    for name, ranks, stubborn, kill_s, limit in legs:
        leg = _MpiLeg(wd, "parent_" + name.replace(" ", "_").replace("-", "_"),
                      py, env_filter, stubborn=stubborn)
        parent = subprocess.Popen(
            [py, parent_py, _ROOT, leg.dir, leg.info.bashrc, str(ranks),
             str(kill_s)], env=env, start_new_session=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        try:
            running = leg.wait_running(n=ranks)
            sids = {v[2] for v in leg.ids().values()}
            parent.kill()
            try:
                rc = parent.wait(10)
            except subprocess.TimeoutExpired:
                rc = None
            # ⚠ For the TERM-ignoring step, proof that SIGTERM did NOT stop
            # it — so what does is the watchdog's SIGKILL, the part under
            # test (the gap is 2 s; this window is the first 0.6 s).
            early = leg.still_running() if stubborn else None
            alive = _gone_within(leg, limit)
            check("parent killed mid-step (%s): the step is gone within %.0f s"
                  % (name, limit),
                  running and rc == -signal.SIGKILL and own_sid not in sids
                  and (early if stubborn else True) and not alive,
                  "running=%r parent rc=%r%s, still beating: %s"
                  % (running, rc, (", beating just after: %s" % early)
                     if stubborn else "", alive))
        finally:
            if parent.poll() is None:
                parent.kill()
                parent.wait()
            leg.hygiene()

    # --- Ctrl-C mid-step: KeyboardInterrupt inside run_chain's wait --------
    # Measured under freecadcmd: Ctrl-C raises KeyboardInterrupt in the
    # middle of communicate(). Raised here from the cancel probe, which
    # run_chain calls inside that same wait. ⚠ The launcher ABANDONS its
    # ranks on SIGTERM, so only the session stop can reach them: the step's
    # watchdog (which fires once run_chain lets go of its pipe) signals the
    # group alone, and without the clean-up this leg passed on the watchdog.
    for exc_type in (KeyboardInterrupt, SystemExit):
        leg = _MpiLeg(wd, "interrupted_" + exc_type.__name__, py, env_filter,
                      mpirun="abandon")

        class _Interrupt:
            """A cancel whose is_set() raises ``exc_type`` once both ranks
            run — where a real Ctrl-C lands mid-wait (SystemExit: a signal
            handler that calls sys.exit — a narrower except passed the gate
            on KeyboardInterrupt alone, review 2026-10-19)."""

            fired = False

            def is_set(self, leg=leg, exc_type=exc_type):
                beats = leg.beats()
                if len(beats) >= 2 and all(v >= 2 for v in beats.values()):
                    self.fired = True
                    raise exc_type
                return False
        probe = _Interrupt()
        raised = None
        try:
            try:
                runner.run_chain(leg.dir, info=leg.info, steps=("fakeFoam",),
                                 ranks=2, timeout=60, cancel=probe)
            except exc_type:
                raised = exc_type.__name__
            alive = _gone_within(leg, 3.0)
            check("%s mid-step: the step and its ranks are stopped, and the "
                  "exception still reaches the caller" % exc_type.__name__,
                  probe.fired and raised == exc_type.__name__ and not alive,
                  "fired=%r raised=%r, still beating: %s"
                  % (probe.fired, raised, alive))
        finally:
            leg.hygiene()

    # --- Ctrl-C INSIDE Popen, after the step has started -------------------
    # The window between the pipe's creation and the wait (review,
    # 2026-10-19): the Popen object is lost, so nothing can _kill_job it —
    # only closing the write end (the step's watchdog) stops it. A shim
    # stands in for runner's `subprocess` (only Popen differs), so nothing
    # else in this process is touched.
    leg = _MpiLeg(wd, "ctrlc_in_popen", py, env_filter)
    real_subprocess = runner.subprocess
    started = {}

    class _Shim:
        def __getattr__(self, name):
            return getattr(real_subprocess, name)

        @staticmethod
        def Popen(*args, **kwargs):
            real_subprocess.Popen(*args, **kwargs)     # handle dropped
            started["running"] = leg.wait_running(n=1, timeout=10)
            raise KeyboardInterrupt
    raised = None
    try:
        runner.subprocess = _Shim()
        try:
            runner.run_chain(leg.dir, info=leg.info, steps=("fakeFoam",),
                             timeout=60)
        except KeyboardInterrupt:
            raised = "KeyboardInterrupt"
    finally:
        runner.subprocess = real_subprocess
    try:
        alive = _gone_within(leg, 3.0)
        check("Ctrl-C inside Popen, the step already running: it is still "
              "stopped (its watchdog), and the interrupt still propagates",
              started.get("running") is True and raised == "KeyboardInterrupt"
              and not alive,
              "started=%r raised=%r, still beating: %s"
              % (started.get("running"), raised, alive))
    finally:
        leg.hygiene()

    # --- the watchdog acts on a CLEAN end-of-file only ----------------------
    # A Cancel SIGTERMs the whole session, the watchdog's `cat` included; a
    # watchdog that took ANY end of its `cat` for FreeCAD's death would then
    # stop the step itself. So: kill only the `cat`, by signal, and the step
    # must run on — the watchdog does nothing.
    leg = _MpiLeg(wd, "cat_killed", py, env_filter)
    cancel = threading.Event()
    done = {}

    def run_it():
        done["rep"] = runner.run_chain(leg.dir, info=leg.info,
                                       steps=("fakeFoam",), timeout=60,
                                       cancel=cancel)
    worker = threading.Thread(target=run_it, name="cat-killed", daemon=True)
    worker.start()
    try:
        running = leg.wait_running(n=1)
        sids = {v[2] for v in leg.ids().values()}
        cats = []
        for sid in sids:
            if sid == own_sid:
                continue                # never our own session
            for pid in runner._session_pids(sid) or ():
                comm = subprocess.run(["ps", "-o", "comm=", "-p", str(pid)],
                                      capture_output=True,
                                      text=True).stdout.strip()
                if os.path.basename(comm) == "cat":
                    cats.append(pid)
        for pid in cats:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        time.sleep(1.0)
        alive = leg.still_running()
        check("a watchdog whose cat is killed by a signal (not by FreeCAD's "
              "exit) leaves the step running", running and len(cats) == 1
              and bool(alive),
              "running=%r, watchdog cat(s) found %r, still beating after: %s"
              % (running, cats, alive))
    finally:
        cancel.set()
        worker.join(15)
        leg.hygiene()

    # --- out of file descriptors at launch --------------------------------
    real_pipe = runner._watch_pipe

    def no_fds():
        raise OSError(24, "Too many open files")
    raised = None
    try:
        runner._watch_pipe = no_fds
        rep = runner.run_chain(wd, info=info, steps=("true",), timeout=60)
    except Exception as exc:                            # noqa: BLE001
        rep, raised = {}, repr(exc)
    finally:
        runner._watch_pipe = real_pipe
    check("out of file descriptors at launch: a failed step in the report, "
          "not an exception", raised is None and rep.get("ok") is False
          and rep.get("failed_at") == "true"
          and "Too many open files" in str(rep.get("error")),
          "raised=%s report=%s" % (raised, {k: rep.get(k) for k in
                                           ("ok", "failed_at", "error")}))

    # --- no file descriptor is left open ----------------------------------
    def open_fds():
        return sorted(int(f) for f in os.listdir("/dev/fd") if f.isdigit())
    before = open_fds()
    for steps in (("true",), ("false",)):
        runner.run_chain(wd, info=info, steps=steps, timeout=60)
    after = open_fds()
    check("run_chain leaves no file descriptor open (its pipe closed on "
          "every path)", set(after) <= set(before),
          "before %d, after %d: new %s" % (len(before), len(after),
                                          sorted(set(after) - set(before))))

    # --- a shell with a read timeout (TMOUT) ------------------------------
    # Hardened machines set `readonly TMOUT=...` for every login shell, and
    # bash applies it to `read`: a watchdog built on `read` killed a healthy
    # step at the timeout (review, 2026-10-19). Here the step's own shell
    # carries readonly TMOUT=1 and the step runs 2.5 s.
    tm_rc = os.path.join(wd, "tmout.bashrc")
    with open(tm_rc, "w") as fh:
        fh.write("TMOUT=1\nreadonly TMOUT\nexport TMOUT\n")
    seen = os.path.join(wd, "tmout.seen")
    rep = runner.run_chain(wd, info=_FakeInfo(tm_rc),
                           steps=("sh -c 'echo \"$TMOUT\" > %s; sleep 2.5'"
                                  % seen,), timeout=60)
    try:
        with open(seen) as fh:
            tmout = fh.read().strip()
    except OSError:
        tmout = None
    check("a step whose shell has readonly TMOUT=1 still runs to its end "
          "(the watchdog does not time out)",
          tmout == "1" and rep.get("ok") is True,
          "TMOUT seen by the step %r, ok=%r, error=%r"
          % (tmout, rep.get("ok"), rep.get("error")))

    # --- FreeCAD started with stdin/stdout/stderr closed -------------------
    parent = subprocess.Popen(
        [py, parent_py, _ROOT, wd, info.bashrc, "1", "closed-std"],
        env=env, start_new_session=True, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        parent.wait(60)
    except subprocess.TimeoutExpired:
        parent.kill()
        parent.wait()
    try:
        with open(os.path.join(wd, "closed-std.result")) as fh:
            lo_r, lo_w, ok = fh.read().split()
    except (OSError, ValueError):
        lo_r = lo_w = ok = "?"
    # POSITIVE CONTROL: a bare os.pipe() there really landed on fds 0-2.
    check("a process with stdin/stdout/stderr closed still runs a step to "
          "its end (the pipe kept off fds 0-2)",
          lo_r.isdigit() and int(lo_r) <= 2 and ok == "True",
          "bare pipe there got fds %s,%s; step ok=%s" % (lo_r, lo_w, ok))


_UNDER_PYTEST = "pytest" in sys.modules
_UNDER_FREECAD = "FreeCAD" in sys.modules
if (__name__ == "__main__") or (_UNDER_FREECAD and not _UNDER_PYTEST):
    try:
        rc = main()
    except SystemExit:
        raise
    except BaseException as exc:
        import traceback
        traceback.print_exc()
        raise SystemExit("validation failed: {0}".format(exc))
    if rc == _SKIP_RC:
        # SystemExit(int) so the DISTINCT code survives; a message-form
        # SystemExit would collapse it to 1 and lose "did not run" vs "failed".
        # Written to stderr as well because freecadcmd drops print() on exit.
        sys.stderr.write("openfoam-runner-cancel SKIPPED — the gate did not "
                         "run on this box and proved nothing\n")
        raise SystemExit(_SKIP_RC)
    if rc != 0:
        raise SystemExit("openfoam-runner-cancel validation failed")
    sys.exit(0)
