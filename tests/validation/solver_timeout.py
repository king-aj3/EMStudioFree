# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate — a solver run's timeout and abort fire on a SILENT solver.

FAST tier: no solver needed. Stand-in python processes play the solver: one
that prints nothing, one that prints a line and then nothing, one that
ignores SIGTERM, one that closes its output and runs on, one that writes its
reason only to a report file, and one shaped like gmsh.

Exists because ``SolverJob.run_blocking`` checked its deadline only inside
``for line in stdout`` — once per printed line — so a solver that prints
nothing could never time out. nec2c and nec2++ print nothing at all (results
go to the -o file), and nec2c 1.3.1 on a near-miss wire junction loops
forever while its memory grows (measured 2026-10-18), so every NEC-2 time
limit in the product had never fired. And the Run Solver dialog's Cancel
never stopped a solver: it called ``state.abort_cb``, which nothing had ever
set. This gate proves, on whatever OS runs it (Linux, macOS, Windows):

* the timeout fires ON THE CLOCK for a silent solver, a solver gone silent
  after one line, and one that closed its output but runs on;
* the process is really gone afterwards — a solver that ignores SIGTERM is
  killed after the grace (on Windows terminate is already final);
* the caller's callback still runs on the caller's thread, gets every line,
  and can abort its own job from inside (the openEMS deck watch does);
* a report file's last lines reach the failure message (nec2c's
  "SEGMENT CONNECTION ERROR" lives only there);
* a CancelScope stops the job running under it, refuses the next one, reaches
  a thread pool through ``carry_cancel_scope``, and stops NOTHING outside it;
* every thread or process pool built anywhere in the product hands its work
  over wrapped in ``carry_cancel_scope`` where it dispatches it (process
  pools are refused outright), read from EVERY module under emstudio/ and
  pro/ — until 2026-10-20 only from modules naming both ThreadPoolExecutor
  and SolverJob, on a variable called "pool"; EVERY use of a pool must be
  read (one handed on, re-bound or returned fails, even if it is also used
  properly; a module's pool is read wherever it is imported or reached as
  an attribute, and a pool class named in a string or taken in as a
  parameter fails), the scan's reach is itself checked two ways (a glob of
  the modules, a token count of the pool-class references, module by
  module), and its detectors are run on made-up shapes with known answers
  (see ``_pool_scan`` for what it still cannot see);
* every NEC-2 run in the product uses ``NEC2_TIMEOUT_S`` and hands
  ``report_file`` — read from the source, since the GUI paths cannot run here;
* a solver that EXITS while a child it started still holds the output returns
  its own exit code after a short drain, not "timed out"; the output reader
  stops once the run has returned; and the deadline runs on a monotonic clock
  (a 5 h wall-clock jump is not solver time) — the review round's findings;
* the time limit, abort and Cancel stop the solver's WHOLE TREE (2026-10-19):
  a stand-in shaped like Palace's ``palace -np N`` — a launcher that does not
  exec, a "mpirun" below it, three "ranks" in process groups of their own as
  Open MPI places them — is entirely gone afterwards, a rank that exits
  cleanly on SIGTERM is given the grace to, a child born DURING the stop is
  caught, each stop ends within the grace + 1 s, and a process BESIDE every
  solver run is untouched; the walk's parts (descendants, the zombie and
  recycled-pid rules, both table parsers) are checked on made-up data, and
  the REAL stop is run against scripted process tables (a recycled pid, a
  reaped solver whose pid is recycled, a zombie, a tree gone at once);
* the Elmer 3-D meshing step (``gmsh_3d.mesh_3d``, until 2026-10-19 a bare
  ``subprocess.run`` that Run Solver's Cancel could not reach) is stopped by
  a Cancel and by its time limit, tells a stop by the abort flag even when
  the stopped process exits 1 (Windows' shape), passes gmsh's lines on as
  gmsh prints them, still reports a gmsh failure or crash as a
  ``Mesh3DError`` quoting gmsh's Error line (colour codes removed) and a
  crash's last words, reports a gmsh that cannot start as the job's error,
  and keeps its 15 min limit; and no module under emstudio/meshing/ starts a
  process outside SolverJob (read from the source);
* a solver found by a RELATIVE path (a path preference, ``EMSTUDIO_<KEY>``
  for every generic backend, a relative PATH entry, a probe folder, a bare
  name, Elmer's two resolvers, ElmerGrid's PATH fallback through a relative
  and an empty entry, the openEMS interpreter's variable) comes back
  ABSOLUTE — the working folder joined on, nothing tidied, so a path that
  climbs out of a symlinked folder still names the file the search found —
  and an absolute one comes back byte for byte through every route
  (gmsh_3d's own guard included); each route's version probe is handed the
  path it returns; a deleted working folder breaks nothing; and on Linux and
  macOS ElmerGrid and ElmerSolver found that way start from another folder
  through SolverJob (2026-10-20: until then each failed with "could not
  start", since every runner starts its solver in the run's folder). The
  section is held to its own check count;
* NEC-2's pattern pass honours a Cancel (2026-10-20; until then the runner's
  ``except`` around it filed the abort away as ``meta["farfield_error"]``
  and returned the sweep, so the Element Designer's Yagi/LPDA verify went
  on to write its own pattern deck after the user said stop): a Cancel
  after the sweep, one while the pattern's solver runs, and one whose pass
  then fails some other way (a read of a deleted document object) each end
  ``nec2.run`` with "solver run aborted", the pattern solver never started
  or stopped; and without a Cancel (no scope, or a scope not cancelled) a
  failing pattern pass still returns the sweep with its reason, as before.
  The runner itself runs, with stand-ins only at its edges (the solver's
  command, the deck writer, the sweep's parse). The section is held to its
  own check count.

151 checks on Linux; 150 on macOS (one reads /proc, Linux only); 135 on
Windows, which has no SIGTERM to grace, to ignore or to start a child from —
the older SIGTERM-grace check and ten of the tree checks are POSIX-only, and
so are four of section 13's (two launch checks, where a stand-in is a
/bin/sh script; a symlinked folder; a deleted working folder). All three
are measured: Windows first on 2026-10-20 (the test VM, python 3.14.3: 134
earlier that day with the first version of section 11, 135 with its
known-answer check — until then it was worked out from the 104 measured
before section 13), macOS on the build host under FreeCAD 1.1.4. Section
14's nine (six held to its count, the count check itself, and the two
absence checks of its running case) and section 11's seven (the pool scan,
a source read) run on every OS.

⚠ "The process is gone" is an ABSENCE test, so the instrument is shown to
see a presence first: each stand-in rewrites a heartbeat file every 50 ms
(its first write before anything else), the gate requires that heartbeat to
have been SEEN when the run returns, and only then that it stands still
afterwards. No process table is read for that, so the same instrument works
on all three OSes, and no stand-in is ever killed by name.

⚠ A regression here HANGS rather than fails (that is the bug). Every case
therefore runs on a helper thread with its own wall-clock bound; a case that
does not return is a FAIL, and its stand-in is killed by the Popen handle.
"""
import ast
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []

#: Exit code for "this gate did NOT run" — never 0, never mistaken for a pass.
_SKIP_RC = 3

#: The stand-in solver. Each rewrites HEARTBEAT with a rising counter every
#: 50 ms until stopped — and gives up on its own after 120 s, so a gate that
#: breaks badly cannot leave a permanent orphan behind.
_STANDIN = r'''
import os, signal, sys, time
mode, beat = sys.argv[1], sys.argv[2]
# argv[3]: the report file to write, or for a gmsh-* mode the .msh to write
report = sys.argv[3] if len(sys.argv) > 3 and not mode.startswith("gmsh") else None
def tick(n):
    with open(beat + ".tmp", "w") as fh:
        fh.write(str(n))
    # Windows refuses the replace while the gate has the file open to read
    # it (PermissionError); one refusal must not kill the stand-in.
    for _ in range(50):
        try:
            os.replace(beat + ".tmp", beat)
            return
        except PermissionError:
            time.sleep(0.005)
tick(1)                 # alive from the first instant, before any output
if report:
    with open(report, "w") as fh:
        fh.write("  GEOMETRY DATA\n\n\n   TOTAL SEGMENTS USED: 60\n\n"
                 "  SBF - SEGMENT CONNECTION ERROR FOR SEGMENT 5\n\n")
if mode.startswith("gmsh"):
    # gmsh 4.12.1's shape (measured 2026-10-19): Info lines on stdout, its
    # Error line ALONE on stderr, printed where it happens (near the top of a
    # failing .geo); meshing carries on after it, the .msh is STILL written,
    # and it exits 1. 100 lines follow it: more than SolverJob keeps.
    print("Info    : Reading 'model3d.geo'...", flush=True)
    if mode == "gmsh-error":
        sys.stderr.write("Error   : terminal selection picked 0 surfaces, "
                         "expected 1\n")
        sys.stderr.flush()
    if mode == "gmsh-crash":
        # The Error line in colour, as gmsh writes it on Windows when TERM
        # names a terminal (even into a pipe); 40 warnings after it, more
        # than a 2000-character quote holds; then the C++ runtime's last
        # words, no gmsh message, and an abnormal exit (134 = 128 + SIGABRT,
        # without dumping core).
        sys.stderr.write("\x1b[1m\x1b[31mError   : out of luck in the 3-D "
                         "mesher\x1b[0m\n")
        for i in range(40):
            sys.stderr.write("Warning : %d ill-shaped tetrahedra in volume %d "
                             "(quality < 0.01), optimisation could not fix "
                             "them\n" % (i + 3, i + 1))
        sys.stderr.flush()
        for i in range(20):
            print("Info    : Optimizing volume %d" % (i + 1), flush=True)
        sys.stderr.write("terminate called after throwing an instance of "
                         "'std::bad_alloc'\n  what():  std::bad_alloc\n")
        sys.stderr.flush()
        os._exit(134)
    for i in range(100):
        print("Info    : [%3d%%] Meshing surface %d" % (i, i + 1), flush=True)
    with open(sys.argv[3], "w") as fh:
        fh.write("$MeshFormat\n2.2 0 8\n$EndMeshFormat\n")
    sys.exit(1 if mode == "gmsh-error" else 0)
if mode == "lines":
    for i in range(2000):
        print("line %d" % i)
    sys.exit(0)
if mode == "fail":
    sys.exit(255)
if mode == "one-line":
    print("started", flush=True)
if mode == "term-exit1":
    # Windows' shape on every OS: a process stopped there exits 1, the same
    # code a failing gmsh exits with.
    signal.signal(signal.SIGTERM, lambda *_a: os._exit(1))
    print("started", flush=True)
if mode == "ignore-term":
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    print("ignoring SIGTERM", flush=True)
if mode == "close-output":
    sys.stdout.flush()
    os.close(1)
    os.close(2)
if mode == "leave-child":
    # A child that INHERITS the output and chatters on, as a launcher's
    # leftover would; then this process exits 0 at once.
    import subprocess
    kid = subprocess.Popen([sys.executable, sys.argv[0], "child", beat + "-kid"],
                           stdout=sys.stdout, stderr=sys.stderr)
    with open(beat + "-kid.pid", "w") as fh:
        fh.write(str(kid.pid))
    print("parent done", flush=True)
    sys.exit(0)
if mode == "child":
    t0, n = time.time(), 1
    while time.time() - t0 < 60:
        n += 1
        tick(n)
        print("child %d" % n, flush=True)
        time.sleep(0.05)
    sys.exit(0)
# --- A tree shaped like Palace's: tree (bash) -> middle (mpirun) -> ranks.
if mode == "tree":
    # The launcher does NOT exec, as `palace -np N` (a bash script) does not:
    # it starts "mpirun" and waits on it, and SIGTERM ends it at once.
    import subprocess
    mid = subprocess.Popen([sys.executable, sys.argv[0], "middle",
                            beat + "-mid"])
    print("tree up", flush=True)
    mid.wait()
    sys.exit(0)
if mode == "middle":
    import subprocess
    root = beat[:-len("-mid")]
    with open(beat + ".pid", "w") as fh:
        fh.write(str(os.getpid()))
    # Each rank in a process group of its OWN, as Open MPI places them (4.1.6
    # Linux, 5.0.9 macOS): the reason a group kill cannot reach them.
    kw = {} if os.name == "nt" else {"preexec_fn": os.setpgrp}
    kids = [subprocess.Popen([sys.executable, sys.argv[0], m, root + "-" + m],
                             **kw) for m in ("r0", "r1", "r2")]
    if os.name != "nt":
        with open(root + "-groups", "w") as fh:
            fh.write(" ".join("own" if os.getpgid(k.pid) != os.getpgid(0)
                              else "shared" for k in kids))
        late = []
        def on_term(*_a):
            # A child born DURING the stop, after the tree was first read,
            # and one that ignores SIGTERM: only a re-read finds it in time.
            if not late:
                late.append(subprocess.Popen(
                    [sys.executable, sys.argv[0], "late", root + "-late"]))
        signal.signal(signal.SIGTERM, on_term)
    t0, n = time.time(), 1
    while time.time() - t0 < 60:
        n += 1
        tick(n)
        time.sleep(0.05)
    sys.exit(0)
if mode in ("r0", "r1", "r2", "late"):
    with open(beat + ".pid", "w") as fh:
        fh.write(str(os.getpid()))
    stop = []
    if mode in ("r1", "late"):
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    elif mode == "r2":
        signal.signal(signal.SIGTERM, lambda *_a: stop.append(1))
    t0, n = time.time(), 1
    while time.time() - t0 < 60:
        n += 1
        tick(n)
        time.sleep(0.05)
        if stop:
            # Exits CLEANLY 0.4 s after SIGTERM, if it is given the time.
            time.sleep(0.4)
            open(beat + ".clean", "w").close()
            sys.exit(0)
    sys.exit(0)
t0, n = time.time(), 1
while time.time() - t0 < 120:
    n += 1
    tick(n)
    time.sleep(0.05)
'''


#: Every check() call, passed or failed. Section 13 is held to its own count
#: with it (main), so a section skipped or cut short cannot stay green.
_CHECKS = [0]


def check(label, ok, detail=""):
    _CHECKS[0] += 1
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", label,
                                 " - " + detail if detail else ""))
    if not ok:
        FAILURES.append(label)


def _python():
    """``(argv0, env_filter)`` for a plain python, or ``(None, None)``.

    The FAST battery runs this under python, so ``sys.executable`` is it.
    Under freecadcmd (``tests/run_gate.py``) it is FreeCAD, so a python is
    found on PATH and run through ``foreign_python_env`` — FreeCAD's AppImage
    exports a PYTHONHOME that would otherwise break it. ``python`` first on
    Windows: ``python3`` there can be the Store's alias stub.
    """
    from emstudio.solvers import base
    if os.path.basename(sys.executable).lower().startswith("python"):
        return sys.executable, None
    names = ("python", "python3") if os.name == "nt" else ("python3", "python")
    for n in names:
        p = shutil.which(n)
        if p:
            return p, base.foreign_python_env
    return None, None


class _Rig:
    """One stand-in run: its job, its heartbeat, and how it ended."""

    def __init__(self, wd, py, env_filter, name):
        self.wd, self.py, self.env_filter = wd, py, env_filter
        self.beat = os.path.join(wd, name + ".beat")
        self.script = os.path.join(wd, "standin.py")
        self.lines = []
        self.callback_threads = set()
        self.job = None
        self.error = None
        self.rc = None
        self.elapsed = None
        self.returned = False

    def make(self, mode, report=None, on_line=None):
        from emstudio.solvers import base
        argv = [self.py, self.script, mode, self.beat]
        if report:
            argv.append(report)

        def cb(line):
            self.lines.append(line)
            self.callback_threads.add(threading.get_ident())
            if on_line is not None:
                on_line(self, line)
        self.job = base.SolverJob(argv, cwd=self.wd, line_callback=cb,
                                  env_filter=self.env_filter,
                                  report_file=report)
        return self.job

    def run(self, timeout, bound, scope=None):
        """``run_blocking(timeout)`` on THIS thread, recorded."""
        from emstudio.solvers import base
        t0 = time.monotonic()
        try:
            if scope is not None:
                with base.cancel_scope(scope):
                    self.rc = self.job.run_blocking(timeout=timeout)
            else:
                self.rc = self.job.run_blocking(timeout=timeout)
        except base.SolverError as exc:
            self.error = str(exc)
        except Exception as exc:                           # noqa: BLE001
            self.error = "UNEXPECTED {0}: {1}".format(type(exc).__name__, exc)
        self.elapsed = time.monotonic() - t0
        self.returned = True

    def run_bounded(self, timeout, bound, scope=None):
        """``run`` on a helper thread; False (and the stand-in killed) when it
        has not returned within ``bound`` wall seconds — the old hang."""
        th = threading.Thread(target=self.run, args=(timeout, bound, scope),
                              daemon=True)
        th.start()
        th.join(bound)
        if th.is_alive():
            self.kill_hard()
            th.join(10)
            return False
        return True

    def kill_hard(self):
        p = self.job.process if self.job is not None else None
        if p is not None and p.poll() is None:
            try:
                p.kill()
            except OSError:
                pass

    def heartbeat(self):
        try:
            with open(self.beat) as fh:
                return int(fh.read().strip() or 0)
        except (OSError, ValueError):
            return 0



#: ``(rig, label, heartbeat at return)`` awaiting the absence check, which is
#: made ONCE for all of them at the end (one 0.6 s wait, not one per case).
_PENDING = []


def _wait_for(cond, limit):
    t_end = time.monotonic() + limit
    while not cond() and time.monotonic() < t_end:
        time.sleep(0.02)


def _heartbeat_of(path):
    try:
        with open(path) as fh:
            return int(fh.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def _kill_pid_file(path):
    """Kill the stand-in child whose pid the stand-in wrote — by that pid
    alone, never by name (another gate run may be using the same names)."""
    import signal
    try:
        with open(path) as fh:
            pid = int(fh.read().strip())
        os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))
    except (OSError, ValueError):
        pass


class _JumpingClock:
    """The ``time`` module, except that ``time()`` jumps ``jump`` seconds
    ahead once ``after`` seconds have passed — a wall clock across a sleep."""

    def __init__(self, real, after, jump):
        self._real, self._after, self._jump = real, after, jump
        self._t0 = real.monotonic()

    def time(self):
        late = self._real.monotonic() - self._t0 > self._after
        return self._real.time() + (self._jump if late else 0.0)

    def __getattr__(self, name):
        return getattr(self._real, name)


def _expect_stopped(rig, label):
    """Record the heartbeat NOW — the run has just returned, so the stand-in
    must already be dead; ``_settle`` checks that it never moves again."""
    _PENDING.append((rig, label, rig.heartbeat()))


#: ``(label, {part: (heartbeat path, heartbeat at return)})`` for the tree
#: cases, checked by ``_settle`` with the rest.
_PENDING_TREE = []


def _tree_parts():
    """The processes below a tree stand-in's launcher that must be seen
    running and then gone. "late" is born of SIGTERM, which Windows never
    delivers (its stop is TerminateProcess), so it exists on POSIX only."""
    parts = ["mid", "r0", "r1", "r2"]
    if os.name != "nt":
        parts.append("late")
    return parts


def _expect_tree_stopped(rig, label):
    paths = {p: rig.beat + "-" + p for p in _tree_parts()}
    _PENDING_TREE.append((label, {p: (path, _heartbeat_of(path))
                                  for p, path in paths.items()}))


def _settle():
    time.sleep(0.6)                           # 12 heartbeats at 50 ms
    for rig, label, h1 in _PENDING:
        h2 = rig.heartbeat()
        detail = "heartbeat {0} at return, {1} 0.6 s later".format(h1, h2)
        check(label + ": the stand-in was alive (its heartbeat was seen)",
              h1 > 0, detail)
        check(label + ": ...and is GONE afterwards (heartbeat stands still)",
              h1 > 0 and h2 == h1, detail)
    for label, parts in _PENDING_TREE:
        now = {p: _heartbeat_of(path) for p, (path, _h) in parts.items()}
        detail = ", ".join("{0} {1}->{2}".format(p, h, now[p])
                           for p, (_path, h) in parts.items())
        check(label + ": every process below the solver was running "
              "({0} - heartbeats seen)".format("/".join(parts)),
              all(h > 0 for _path, h in parts.values()), detail)
        check(label + ": ...and EVERY one is gone afterwards (heartbeats "
              "stand still)", all(h > 0 and now[p] == h
                                  for p, (_path, h) in parts.items()), detail)


#: What the stand-in gmsh is called. No such program exists, so if the
#: substitution in ``_mesh3d_run`` were ever bypassed the meshing step would
#: fail to START, never run a real gmsh on the box.
_GMSH_STANDIN = "emstudio-standin-gmsh"

#: A one-box model for ``gmsh_3d.mesh_3d``, which writes a real .geo first.
_MESH3D_BODIES = [{"name": "core", "lc": 0.002,
                   "shape": {"kind": "box", "origin": (0.0, 0.0, 0.0),
                             "size": (0.01, 0.01, 0.01)}}]


def _mesh3d_lines():
    """Every line the stand-in gmsh prints on a good run, in order."""
    return (["Info    : Reading 'model3d.geo'..."]
            + ["Info    : [%3d%%] Meshing surface %d" % (i, i + 1)
               for i in range(100)])


def _mesh3d_run(rig, mode, workdir, timeout_s, scope=None, bound=8.0,
                gmsh_path=_GMSH_STANDIN, substitute=True, on_line=None):
    """``gmsh_3d.mesh_3d`` with the stand-in playing gmsh, on a helper thread
    bounded like ``_Rig.run_bounded``. True when it came back.

    The stand-in replaces gmsh in the one place that works on every OS: the
    SolverJob that mesh_3d builds is handed the stand-in's command line in
    place of gmsh's (the one mesh_3d asked for is kept in ``rig.asked``), and
    gmsh is "found" at ``gmsh_path`` (``_GMSH_STANDIN``, or a relative path
    to it). Everything else (the job's run, the CancelScope, the time limit,
    mesh_3d's own handling) is the product's. Any OTHER command is refused,
    so no real program can run here; ``substitute=False`` hands the job the
    stand-in's name as it is, which no system can start. ``rig.live``
    records, per line, whether the process was still running when the
    callback got it; ``on_line(rig, line)`` is called after that.
    """
    import types

    from emstudio.meshing import gmsh_3d
    from emstudio.solvers import base

    rig.asked, rig.live = [], []

    class _StandinGmsh(base.SolverJob):
        def __init__(self, cmd, *args, **kwargs):
            rig.asked.append(list(cmd))
            if not cmd or os.path.basename(cmd[0]) != _GMSH_STANDIN:
                raise AssertionError("section 12 refuses to run {0!r}: only "
                                     "the stand-in may run here".format(cmd))
            if substitute:
                cmd = [rig.py, rig.script, mode, rig.beat]
                if mode.startswith("gmsh"):
                    cmd.append(rig.asked[-1][-1])           # the .msh path
                kwargs["env_filter"] = rig.env_filter
            super().__init__(cmd, *args, **kwargs)
            rig.job = self

    def cb(line):
        rig.lines.append(line)
        proc = rig.job.process if rig.job is not None else None
        rig.live.append(proc is not None and proc.poll() is None)
        if on_line is not None:
            on_line(rig, line)

    def go():
        t0 = time.monotonic()
        try:
            with base.cancel_scope(scope) if scope is not None else \
                    _no_scope():
                rig.rc = gmsh_3d.mesh_3d(
                    _MESH3D_BODIES, workdir, air={"kind": "pad", "pad": 0.02},
                    lc_air=0.01, line_callback=cb, timeout_s=timeout_s)
        except gmsh_3d.Mesh3DError as exc:
            rig.error = "Mesh3DError: {0}".format(exc)
        except base.SolverError as exc:
            rig.error = "SolverError: {0}".format(exc)
        except Exception as exc:                           # noqa: BLE001
            rig.error = "UNEXPECTED {0}: {1}".format(type(exc).__name__, exc)
        rig.elapsed = time.monotonic() - t0
        rig.returned = True

    real_job = gmsh_3d.__dict__.get("SolverJob")
    real_setup = gmsh_3d.solver_setup
    gmsh_3d.SolverJob = _StandinGmsh
    # mesh_3d completes a relative path with the product's own rule
    # (_absolute), so the stand-in module hands that one through unchanged.
    # Looked up only when called: a product without it (an older tree) is a
    # FAIL of the check whose run asked, not a crash of the whole gate.
    gmsh_3d.solver_setup = types.SimpleNamespace(
        find_backend=lambda name: types.SimpleNamespace(
            backend=name, found=True, path=gmsh_path),
        _absolute=lambda path: real_setup._absolute(path))
    try:
        th = threading.Thread(target=go, daemon=True)
        th.start()
        th.join(bound)
        if th.is_alive():
            rig.kill_hard()
            th.join(10)
            return False
        return True
    finally:
        gmsh_3d.solver_setup = real_setup
        if real_job is None:
            gmsh_3d.__dict__.pop("SolverJob", None)
        else:
            gmsh_3d.SolverJob = real_job


class _no_scope:
    """``with`` that does nothing — mesh_3d run outside any CancelScope."""

    def __enter__(self):
        return None

    def __exit__(self, *exc):
        return False


#: What the stand-in NEC-2 is called (section 14). No such program exists, so
#: if the substitution in ``_nec2_run`` were ever bypassed the run would fail
#: to START, never run a real nec2c on the box.
_NEC2_STANDIN = "emstudio-standin-nec2"

#: Section 14's check count, which main() holds it to (every one runs on all
#: three OSes). The two absence checks of its running case are made later by
#: ``_settle``, with every other case's, and are not part of this count.
_PAT_CHECKS = 6


class _PatCallback:
    """The runner's line callback, with the ``progress`` method a GUI
    reporter has. The runner reports "Radiation pattern" on the WORKER
    thread after the sweep has finished and before the pattern deck is
    written; cancelling ``scope`` there is a Cancel landing at the start of
    the pattern pass, at the same instant on every run and every OS."""

    def __init__(self, scope=None, cancel_at=None):
        self.scope, self.cancel_at, self.notes = scope, cancel_at, []

    def __call__(self, line):
        pass

    def progress(self, done, total, note=""):
        self.notes.append(note)
        if self.scope is not None and note == self.cancel_at:
            self.scope.cancel()


def _nec2_run(wd, name, sweep, pat, pattern_mode, scope=None, cb=None,
              ff_raises=None, during=None, bound=15.0):
    """``emstudio.solvers.nec2.runner.run`` with stand-ins playing nec2c, on
    a helper thread bounded like ``_Rig.run_bounded``. Returns ``(back,
    record)``; ``record`` holds the run's result or error and how many
    pattern decks were written.

    Only the edges are replaced: nec2c is "found" at ``_NEC2_STANDIN``; its
    two runs are handed the stand-in's command line (the sweep, case.nec, as
    "lines": it prints and exits 0; the pattern pass, case_ff.nec, as
    ``pattern_mode``); the writer writes placeholder decks; and the sweep's
    output is read as a fixed three-point SweepResult. Everything between —
    the pattern pass, its SolverJob, the CancelScope, the runner's handling
    of a failed pass — is the product's. Any OTHER command is refused, so no
    real program can run here. ``ff_raises``: an exception for the pattern
    deck's writer to raise instead (the designers' closed document raised a
    ReferenceError there). ``during()`` runs on THIS thread while the run is
    going, as the GUI's poll does.
    """
    import types

    from emstudio.post.sparams import SweepResult
    from emstudio.solvers import base
    from emstudio.solvers.nec2 import runner

    rec = {"result": None, "error": None, "ff_decks": 0, "returned": False}

    class _StandinNec2(base.SolverJob):
        def __init__(self, cmd, *args, **kwargs):
            if not cmd or os.path.basename(cmd[0]) != _NEC2_STANDIN:
                raise AssertionError("section 14 refuses to run {0!r}: only "
                                     "the stand-in may run here".format(cmd))
            r = pat if "case_ff.nec" in cmd else sweep
            mode = pattern_mode if r is pat else "lines"
            kwargs["env_filter"] = r.env_filter
            super().__init__([r.py, r.script, mode, r.beat], *args, **kwargs)
            r.job = self

    # ``engine``: since v1.15.0 the runner names the NEC-2 engine from the
    # resolved binary (base.nec2_engine(info.path, info.version), for
    # nec2++'s junction refusal) and hands it to BOTH deck writers. The
    # stand-ins take it and ignore it — this section is about Cancel, not
    # decks. Added at the v1.15.0 integration (2026-10-25): this gate and
    # that runner change were built in separate trees, and joined, every
    # section-14 run died on "SimpleNamespace has no attribute 'version'"
    # before its first process started (8 checks FAILED, measured).
    def write_nec(analysis, solver, deck, report=None, engine=None):
        with open(deck, "w") as fh:
            fh.write("CE stand-in sweep\nEN\n")
        return None, (100e6, 200e6, 3), 50.0

    def write_nec_farfield(analysis, solver, deck, f_hz, npts=None,
                           f2_hz=None, engine=None):
        rec["ff_decks"] += 1
        if ff_raises is not None:
            raise ff_raises
        with open(deck, "w") as fh:
            fh.write("CE stand-in pattern\nEN\n")

    def parse_output(path, z0=50.0):
        return SweepResult([100e6, 150e6, 200e6],
                           [30 + 20j, 50 + 0j, 70 - 20j], z0=z0)

    def never(*_a, **_k):
        # No case here lets the pattern pass succeed; a parse means the
        # stand-in's failure was not seen, which must be loud.
        raise AssertionError("section 14: the pattern pass cannot succeed "
                             "here, yet its output was parsed")

    def go():
        try:
            with base.cancel_scope(scope) if scope is not None else \
                    _no_scope():
                rec["result"] = runner.run(
                    types.SimpleNamespace(Label="stand-in analysis"),
                    types.SimpleNamespace(),
                    workdir=os.path.join(wd, "nec2pat_" + name),
                    line_callback=cb)
        except base.SolverError as exc:
            rec["error"] = str(exc)
        except Exception as exc:                           # noqa: BLE001
            rec["error"] = "UNEXPECTED {0}: {1}".format(type(exc).__name__,
                                                        exc)
        rec["returned"] = True

    saved = (runner.SolverJob, runner.solver_setup, runner.writer,
             runner.parser)
    runner.SolverJob = _StandinNec2
    runner.solver_setup = types.SimpleNamespace(
        # version="": the runner reads it (see write_nec above); a stand-in
        # named for no engine is judged as nec2c, which is what it is not
        # asked to be judged on here.
        find_backend=lambda b: types.SimpleNamespace(
            backend=b, found=True, path=_NEC2_STANDIN, version=""),
        install_hint=lambda b: "")
    runner.writer = types.SimpleNamespace(
        write_nec=write_nec, write_nec_farfield=write_nec_farfield)
    runner.parser = types.SimpleNamespace(
        parse_output=parse_output, NecParseError=ValueError,
        parse_radiation_patterns=never, parse_radiation_patterns_all=never,
        parse_currents=never, parse_currents_all=never)
    try:
        th = threading.Thread(target=go, daemon=True)
        th.start()
        if during is not None:
            during()
        th.join(bound)
        if th.is_alive():
            sweep.kill_hard()
            pat.kill_hard()
            th.join(10)
            return False, rec
        return True, rec
    finally:
        (runner.SolverJob, runner.solver_setup, runner.writer,
         runner.parser) = saved


def _nec2_pattern_checks(wd, rig):
    """Section 14: NEC-2's pattern pass honours a Cancel, and nothing else
    changed. ``rig(name)`` is main()'s factory, so every stand-in is killed
    by its Popen handle if the gate fails."""
    from emstudio.solvers import base

    # ⚠ The only section that needs numpy (the NEC-2 runner and SweepResult
    # import it); every other section runs on a bare python. A python
    # without it gets this ONE plain failure (and the section count's), never
    # a pass: the FAST battery's python has numpy (CI installs it) and so
    # does FreeCAD, so run the gate there — e.g. through tests/run_gate.py
    # under FreeCAD on the macOS build host, whose system python3 has none.
    try:
        import numpy  # noqa: F401
    except ImportError as exc:
        check("NEC-2 pattern pass: numpy is importable here (the NEC-2 "
              "runner needs it; run this gate with the FAST battery's python "
              "or under FreeCAD)", False, str(exc))
        return

    def detail(rec, cb=None):
        res = rec["result"]
        return "error {0!r}; result {1}; pattern decks {2}{3}".format(
            rec["error"], "None" if res is None else
            "returned, farfield_error {0!r}".format(
                res.meta.get("farfield_error")), rec["ff_decks"],
            "" if cb is None else "; progress notes {0}".format(cb.notes))

    try:
        # 14a. Cancel between the sweep and the pattern pass.
        scope = base.CancelScope()
        sweep, pat = rig("nec2pat_a_sweep"), rig("nec2pat_a_pattern")
        cb = _PatCallback(scope, "Radiation pattern")
        back, rec = _nec2_run(wd, "a", sweep, pat, "silent", scope=scope,
                              cb=cb)
        check("NEC-2 pattern pass: a Cancel after the sweep ENDS the run "
              "with 'solver run aborted' (it used to return the sweep with "
              "the abort filed as a far-field error)",
              back and rec["error"] == "solver run aborted"
              and rec["result"] is None
              and cb.notes[-1:] == ["Radiation pattern"], detail(rec, cb))
        # The pattern's job may be refused at its launch (today: the
        # runner's except turns the refusal into the abort) or never built
        # at all (a runner that checks the scope BEFORE the pass — the
        # other honest design; review 2026-10-20: it failed this check
        # until "never built" was allowed). Either way no process. A job
        # that IS built under the cancelled scope must still be refused:
        # mutant B1 (the refusal gone) fails this check, and the earlier
        # "a cancelled scope REFUSES the pipeline's next job" too.
        check("  ...and the pattern pass's solver never started (the sweep's "
              "stand-in was seen running; the pattern's never was)",
              back and sweep.heartbeat() > 0
              and (pat.job is None or pat.job.process is None)
              and pat.heartbeat() == 0,
              "sweep heartbeat {0}; pattern process {1!r}, heartbeat "
              "{2}".format(sweep.heartbeat(), getattr(pat.job, "process",
                                                       None),
                           pat.heartbeat()))

        # 14b. Cancel WHILE the pattern pass's solver runs, from another
        # thread as the GUI's poll calls it, once its heartbeat is seen.
        scope = base.CancelScope()
        sweep, pat = rig("nec2pat_b_sweep"), rig("nec2pat_b_pattern")

        def cancel_when_running():
            _wait_for(lambda: pat.heartbeat() > 0, 10.0)
            scope.cancel()
        back, rec = _nec2_run(wd, "b", sweep, pat, "silent", scope=scope,
                              cb=_PatCallback(), during=cancel_when_running)
        check("NEC-2 pattern pass: a Cancel WHILE its solver runs ends the "
              "run with 'solver run aborted', within the bound",
              back and rec["error"] == "solver run aborted"
              and rec["result"] is None, detail(rec))
        _expect_stopped(pat, "NEC-2 pattern pass cancelled while running")

        # 14c. Under a cancelled scope, a failure of ANOTHER kind — the
        # designers' closed document raised a ReferenceError in the deck
        # writer — is still the run's abort, not a far-field error. One
        # deck write (the failure is met and turned into the abort) or
        # none (a runner that checks the scope before the pass never
        # reaches the writer) are both right; two would be wrong.
        scope = base.CancelScope()
        sweep, pat = rig("nec2pat_c_sweep"), rig("nec2pat_c_pattern")
        cb = _PatCallback(scope, "Radiation pattern")
        back, rec = _nec2_run(
            wd, "c", sweep, pat, "silent", scope=scope, cb=cb,
            ff_raises=ReferenceError("Cannot access attribute "
                                     "'FrequencyStart' of deleted object"))
        check("NEC-2 pattern pass: under a cancelled scope a failure of "
              "another kind (a read of a deleted document object) also "
              "ends the run with 'solver run aborted'",
              back and rec["error"] == "solver run aborted"
              and rec["result"] is None and rec["ff_decks"] in (0, 1),
              detail(rec, cb))

        # 14d/e. Unchanged without a Cancel: a pattern pass that fails is
        # best effort — the sweep comes back, the reason in farfield_error.
        # Its stand-in exits 255 after one heartbeat, so this is also where
        # the gate sees that a pattern stand-in DOES start when nothing
        # stops it (14a's absence has a presence to compare with).
        for key, label, scope in (
                ("d", "no scope (a script's run)", None),
                ("e", "inside a scope NOT cancelled (every GUI run)",
                 base.CancelScope())):
            sweep, pat = rig("nec2pat_{0}_sweep".format(key)), \
                rig("nec2pat_{0}_pattern".format(key))
            back, rec = _nec2_run(wd, key, sweep, pat, "fail", scope=scope,
                                  cb=_PatCallback())
            res = rec["result"]
            ffe = (res.meta.get("farfield_error") or "") if res else ""
            check("NEC-2 pattern pass, no Cancel, {0}: a failing pattern "
                  "solver still RETURNS the sweep, the reason in "
                  "meta['farfield_error']".format(label),
                  back and rec["error"] is None and res is not None
                  and res.farfield is None and "255" in ffe
                  and pat.heartbeat() > 0,
                  detail(rec) + "; pattern heartbeat {0}".format(
                      pat.heartbeat()))
    except Exception as exc:                               # noqa: BLE001
        import traceback
        traceback.print_exc()
        check("NEC-2 pattern pass: section 14 ran to its end", False,
              "{0}: {1}".format(type(exc).__name__, exc))


def main():
    from emstudio.solvers import base

    py, env_filter = _python()
    if py is None:
        print("SKIPPED: no python on PATH to run the stand-in solver")
        return _SKIP_RC
    print("platform: os.name={0!r} sys.platform={1!r}; stand-in python {2}"
          .format(os.name, sys.platform, py))
    wd = tempfile.mkdtemp(prefix="emstudio_solver_timeout_")
    # ⚠ ASCII only, and written as UTF-8 explicitly: Windows' default
    # encoding (cp1252) once wrote an em-dash in a comment here as byte 0x97,
    # and every stand-in died of a SyntaxError (VM, 2026-10-19).
    assert _STANDIN.isascii(), "the stand-in script must stay ASCII"
    with open(os.path.join(wd, "standin.py"), "w", encoding="utf-8") as fh:
        fh.write(_STANDIN)
    rigs = []
    bystander = None

    def rig(name):
        r = _Rig(wd, py, env_filter, name)
        rigs.append(r)
        return r

    try:
        # A bystander — the gate's own child, a SIBLING of every solver run
        # below — must come through every stop in this gate untouched.
        by_beat = os.path.join(wd, "bystander.beat")
        bystander = subprocess.Popen(
            [py, os.path.join(wd, "standin.py"), "silent", by_beat],
            cwd=wd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env=env_filter(dict(os.environ)) if env_filter else None)

        # 1. Silent from the first instant — nec2c's case.
        r = rig("silent")
        r.make("silent")
        back = r.run_bounded(timeout=1.0, bound=8.0)
        check("silent solver: run_blocking RETURNS (the timeout fired)", back,
              "still blocked after 8 s" if not back else
              "{0:.2f} s".format(r.elapsed))
        check("silent solver: on time — not before 1 s, within 1 s + 1.5 s",
              back and 0.95 <= r.elapsed <= 2.5,
              "{0}".format(r.elapsed))
        check("silent solver: SolverError says it timed out and was stopped",
              back and r.error is not None and "timed out after 1 s and was "
              "stopped" in r.error, repr(r.error)[:160])
        check("silent solver: job.timed_out is set", r.job.timed_out is True)
        check("silent solver: the message says the solver printed nothing",
              back and "(the solver printed nothing)" in (r.error or ""))
        _expect_stopped(r, "silent solver")

        # 2. One line, then silence: the line passes the per-line deadline
        # check long before the deadline, and the old loop then blocked.
        r = rig("oneline")
        r.make("one-line")
        back = r.run_bounded(timeout=1.0, bound=8.0)
        check("one line then silent: the timeout fires", back
              and r.error is not None and "timed out" in r.error,
              repr(r.error)[:120])
        check("one line then silent: the line reached the callback",
              r.lines == ["started"], repr(r.lines))
        check("one line then silent: ...and the output tail",
              back and "started" in (r.error or "").split(
                  "--- output tail ---")[-1])
        _expect_stopped(r, "one line then silent")

        # 3. Ignores SIGTERM: stopped only by the kill after the grace. The
        # grace is shortened for the gate; the escalation is what is tested.
        real_grace = base._KILL_GRACE_S
        base._KILL_GRACE_S = 1.0
        try:
            r = rig("ignoreterm")
            r.make("ignore-term")
            back = r.run_bounded(timeout=1.0, bound=10.0)
        finally:
            base._KILL_GRACE_S = real_grace
        check("ignores SIGTERM: run_blocking still returns, timed out", back
              and r.error is not None and "timed out" in r.error,
              repr(r.error)[:120])
        check("ignores SIGTERM: the stand-in really ignored it (it said so)",
              r.lines == ["ignoring SIGTERM"], repr(r.lines))
        if os.name == "nt":
            print("  (Windows: terminate is TerminateProcess, already final — "
                  "no grace phase exists to exercise; the kill below is that)")
        else:
            check("ignores SIGTERM (POSIX): it outlived terminate — the kill "
                  "after the grace is what ended it (>= 1 + 1 s)",
                  back and r.elapsed >= 1.9, "{0}".format(r.elapsed))
        _expect_stopped(r, "ignores SIGTERM")

        # 4. Closes its output and runs on: EOF arrives at once; the old
        # code then waited on the process with no deadline at all.
        r = rig("closed")
        r.make("close-output")
        back = r.run_bounded(timeout=1.0, bound=8.0)
        check("closed its output but runs on: the timeout fires", back
              and r.error is not None and "timed out" in r.error,
              repr(r.error)[:120])
        _expect_stopped(r, "closed its output")

        # 5. A normal run: every line, in order, on the CALLER's thread.
        r = rig("lines")
        r.make("lines")
        back = r.run_bounded(timeout=30.0, bound=30.0)
        check("2000 lines: exit 0 returned", back and r.rc == 0
              and r.error is None, repr(r.error)[:120])
        check("2000 lines: every line reached the callback, in order",
              r.lines == ["line %d" % i for i in range(2000)],
              "{0} lines, last {1!r}".format(len(r.lines),
                                            r.lines[-1:] if r.lines else None))
        caller = []

        def _direct():
            caller.append(threading.get_ident())
            r2.run(30.0, 30.0)
        r2 = rig("thread")
        r2.make("lines")
        th = threading.Thread(target=_direct, daemon=True)
        th.start()
        th.join(30)
        check("the callback runs on the thread that called run_blocking",
              r2.returned and r2.callback_threads == set(caller),
              "{0} vs {1}".format(sorted(r2.callback_threads), caller))

        # 6. Exit 255 with the reason only in the report file (nec2c).
        r = rig("fail")
        rep = os.path.join(wd, "case.out")
        r.make("fail", report=rep)
        back = r.run_bounded(timeout=30.0, bound=30.0)
        err = r.error or ""
        check("report file: a failure quotes its last lines",
              back and "--- last lines of case.out ---" in err
              and err.rstrip().endswith(
                  "SBF - SEGMENT CONNECTION ERROR FOR SEGMENT 5"), err[-200:])
        check("report file: the headline is still the exit code",
              err.startswith("python") and "exited with code 255" in
              err.splitlines()[0] if err else False, err[:80])
        # ...relative to cwd, as the NEC-2 call sites could pass it.
        r = rig("fail_rel")
        r.make("fail", report="case_rel.out")      # the stand-in's cwd is wd
        back = r.run_bounded(timeout=30.0, bound=30.0)
        check("report file: a path relative to cwd is found",
              back and "SEGMENT CONNECTION ERROR" in (r.error or ""),
              (r.error or "")[-120:])
        # ...and on a timeout too: where a hung nec2c stopped writing.
        r = rig("slowrep")
        r.make("silent", report=os.path.join(wd, "slow.out"))
        back = r.run_bounded(timeout=1.0, bound=8.0)
        check("report file: a timeout quotes it as well",
              back and "timed out" in (r.error or "")
              and "TOTAL SEGMENTS USED: 60" in (r.error or ""),
              (r.error or "")[-160:])
        _expect_stopped(r, "timeout with a report file")

        # 7. abort() from another thread (the installer's Abort button).
        r = rig("abort")
        r.make("silent")
        threading.Timer(0.6, r.job.abort).start()
        back = r.run_bounded(timeout=None, bound=8.0)
        check("abort() from another thread stops a SILENT run promptly",
              back and r.elapsed < 3.0 and r.error == "solver run aborted",
              "{0} {1!r}".format(r.elapsed, r.error))
        _expect_stopped(r, "abort from another thread")

        # 7b. ...of a solver that IGNORES SIGTERM: the run loop must notice
        # the abort on the clock and kill after the grace. Elsewhere a
        # terminated stand-in closes its output at once, which ends the loop
        # whatever the loop does — this is the case that tests the loop.
        real_grace = base._KILL_GRACE_S
        base._KILL_GRACE_S = 1.0
        try:
            r = rig("abort_ignoreterm")
            r.make("ignore-term")
            threading.Timer(0.6, r.job.abort).start()
            back = r.run_bounded(timeout=None, bound=8.0)
        finally:
            base._KILL_GRACE_S = real_grace
        check("abort() of a solver that ignores SIGTERM still ends it "
              "(killed after the grace on POSIX; final at once on Windows)",
              back and r.error == "solver run aborted" and r.elapsed < 4.0,
              "{0} {1!r}".format(r.elapsed, r.error))
        _expect_stopped(r, "abort of a solver ignoring SIGTERM")

        # 8. abort() from INSIDE the callback (the openEMS deck watch).
        r = rig("cbabort")
        r.make("one-line", on_line=lambda rg, ln: rg.job.abort())
        back = r.run_bounded(timeout=None, bound=8.0)
        check("abort() from inside the callback stops the run",
              back and r.error == "solver run aborted",
              "{0} {1!r}".format(r.elapsed, r.error))
        _expect_stopped(r, "abort from the callback")

        # 9. CancelScope — what the GUI's Cancel uses.
        scope = base.CancelScope()
        r = rig("scope")
        r.make("silent")
        threading.Timer(0.6, scope.cancel).start()
        back = r.run_bounded(timeout=None, bound=8.0, scope=scope)
        check("CancelScope.cancel() stops the job running under it",
              back and r.error == "solver run aborted" and r.elapsed < 3.0,
              "{0} {1!r}".format(r.elapsed, r.error))
        _expect_stopped(r, "scope cancel")
        r = rig("scope_next")
        r.make("silent")
        back = r.run_bounded(timeout=None, bound=8.0, scope=scope)
        check("a cancelled scope REFUSES the pipeline's next job (never "
              "launched)", back and r.error == "solver run aborted"
              and r.job.process is None and r.heartbeat() == 0,
              "process={0!r} heartbeat={1}".format(r.job.process,
                                                    r.heartbeat()))
        own = base.CancelScope()
        with base.cancel_scope(own):
            inside_ok = base.current_cancel_scope() is own
        check("cancel_scope sets this thread's scope and puts it back after",
              inside_ok and base.current_cancel_scope() is None,
              "inside {0}, after {1!r}".format(inside_ok,
                                               base.current_cancel_scope()))

        # ...through a thread pool (Elmer and FastHenry sweep in one).
        from concurrent.futures import ThreadPoolExecutor
        scope = base.CancelScope()
        pool_rigs = [rig("pool%d" % i) for i in range(2)]
        for pr in pool_rigs:
            pr.make("silent")

        def _sweep():
            with base.cancel_scope(scope):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    list(pool.map(base.carry_cancel_scope(
                        lambda pr: pr.run(20.0, 20.0)), pool_rigs))
        t0 = time.monotonic()
        th = threading.Thread(target=_sweep, daemon=True)
        th.start()
        threading.Timer(0.8, scope.cancel).start()
        th.join(15)
        took = time.monotonic() - t0
        if th.is_alive():
            for pr in pool_rigs:
                pr.kill_hard()
        check("carry_cancel_scope: a Cancel reaches jobs in a thread pool",
              not th.is_alive() and took < 5.0 and all(
                  pr.error == "solver run aborted" for pr in pool_rigs),
              "{0:.1f} s, {1}".format(took, [pr.error for pr in pool_rigs]))
        for i, pr in enumerate(pool_rigs):
            _expect_stopped(pr, "pool job %d" % i)

        # ...and it stops NOTHING outside itself: a job on another thread,
        # in no scope, runs on to its own timeout. The outside job starts
        # only once the inside one is RUNNING in its scope, so a scope that
        # leaked across threads would be there for it to pick up.
        scope = base.CancelScope()
        inside, outside = rig("inside"), rig("outside")
        inside.make("silent")
        outside.make("silent")
        th_in = threading.Thread(target=inside.run, args=(None, 8.0, scope),
                                 daemon=True)
        th_in.start()
        _wait_for(lambda: inside.heartbeat() > 0, 8.0)
        th_out = threading.Thread(target=outside.run, args=(2.0, 8.0),
                                  daemon=True)
        th_out.start()
        _wait_for(lambda: outside.heartbeat() > 0, 8.0)
        scope.cancel()
        th_in.join(8)
        th_out.join(8)
        if th_in.is_alive():
            inside.kill_hard()
        check("a cancel stops ONLY its own scope's jobs (the other ran on "
              "to its 2 s timeout)", inside.error == "solver run aborted"
              and outside.returned and outside.job.timed_out
              and outside.elapsed >= 1.9,
              "inside {0!r}; outside {1!r} after {2}".format(
                  inside.error, outside.error, outside.elapsed))
        if th_out.is_alive():
            outside.kill_hard()
        _expect_stopped(inside, "the cancelled scope's job")
        _expect_stopped(outside, "the job outside the scope (by its timeout)")

        # 9b. The solver EXITS 0 while a child it started holds the output
        # open and chatters: its own exit code, after a short drain — not a
        # wait for the child and then "timed out and was stopped" (review).
        r = rig("leavechild")
        r.make("leave-child")
        back = r.run_bounded(timeout=6.0, bound=12.0)
        kid_beat = r.beat + "-kid"
        kid_alive = _heartbeat_of(kid_beat) > 0
        check("a solver that exits 0 while its child holds the output "
              "returns 0 promptly (not 'timed out')",
              back and r.rc == 0 and r.error is None
              and not r.job.timed_out and r.elapsed < 4.5,
              "{0} rc={1!r} {2!r}".format(r.elapsed, r.rc, r.error))
        check("  ...its own last line arrived, and the child really did hold "
              "the output (the child's heartbeat was seen)",
              "parent done" in r.lines and kid_alive,
              "lines {0}, child heartbeat {1}".format(
                  r.lines[:2], _heartbeat_of(kid_beat)))
        _wait_for(lambda: r.job._reader is not None
                  and not r.job._reader.is_alive(), 2.0)
        check("  ...and the output reader STOPS once the run has returned "
              "(it no longer queues the child's lines for nobody)",
              r.job._reader is not None and not r.job._reader.is_alive())
        _kill_pid_file(kid_beat + ".pid")

        # 9c. A monotonic deadline: a wall clock that jumps 5 h (a laptop
        # waking, a clock change) is not solver time (review).
        real_time_mod = base.time
        base.time = _JumpingClock(real_time_mod, after=0.3, jump=18000.0)
        try:
            r = rig("clockjump")
            r.make("silent")
            back = r.run_bounded(timeout=1.5, bound=8.0)
        finally:
            base.time = real_time_mod
        check("a 5 h wall-clock jump mid-run is not solver time: the 1.5 s "
              "limit fires at 1.5 s and duration_s stays real",
              back and r.job.timed_out and r.elapsed >= 1.4
              and r.job.duration_s < 10.0,
              "elapsed {0}, duration_s {1}".format(r.elapsed,
                                                    r.job.duration_s))
        _expect_stopped(r, "clock jump")

        # 9d. The solver's whole TREE (2026-10-19): Palace's `palace -np N` is
        # a bash wrapper with no exec, so the solver EMStudio starts is a
        # launcher, mpirun is below it and the ranks below that. The stand-in:
        # a launcher that dies at once on SIGTERM ("tree"), a "middle" that
        # ignores it and starts a child when it arrives ("late", which
        # ignores it too), and three ranks in process groups of their own
        # (Open MPI's layout): r0 plain, r1 ignoring SIGTERM, r2 exiting
        # cleanly 0.4 s after it. Until then only the launcher was stopped
        # and everything below it ran on (measured on all three OSes).
        tree_rigs = []
        real_grace = base._KILL_GRACE_S
        base._KILL_GRACE_S = 1.0
        try:
            for how in ("timeout", "abort", "cancel"):
                r = rig("tree_" + how)
                tree_rigs.append(r)
                r.make("tree")
                scope = base.CancelScope() if how == "cancel" else None
                asked = []                  # when the stop was asked for
                if how != "timeout":
                    def _stopper(r=r, how=how, scope=scope, asked=asked):
                        # Stop only once every rank is running: the stop
                        # must find a whole tree, not a half-started one.
                        _wait_for(lambda: all(
                            _heartbeat_of(r.beat + "-" + p) > 0
                            for p in ("mid", "r0", "r1", "r2")), 15.0)
                        asked.append(time.monotonic())
                        (r.job.abort if how == "abort" else scope.cancel)()
                    threading.Thread(target=_stopper, daemon=True).start()
                t_run = time.monotonic()
                back = r.run_bounded(
                    timeout=4.0 if how == "timeout" else None, bound=25.0,
                    scope=scope)
                want = ("timed out" if how == "timeout"
                        else "solver run aborted")
                check("tree, {0}: run_blocking returns ({1!r})".format(
                    how, want), back and want in (r.error or ""),
                      "{0} {1!r}".format(r.elapsed, (r.error or "")[:120]))
                # ...and not long after it was asked to: the grace (1 s
                # here; nothing on Windows) plus a second for the loop's
                # 0.25 s poll and the table reads, measured from the stop.
                t_ask = asked[0] if asked else t_run + 4.0
                took = (t_run + r.elapsed - t_ask) if r.elapsed else None
                check("tree, {0}: the stop ends within the grace + 1 s of "
                      "being asked for".format(how), back and took is not None
                      and took <= base._KILL_GRACE_S + 1.0,
                      "{0} s after the {1}".format(
                          None if took is None else round(took, 2),
                          "deadline" if how == "timeout" else how))
                _expect_tree_stopped(r, "tree, " + how)
                if os.name != "nt":
                    check("tree, {0} (POSIX): the rank that exits cleanly "
                          "0.4 s after SIGTERM was given the time to (the "
                          "grace waits for the WHOLE tree, not for the "
                          "launcher, which died at once)".format(how),
                          os.path.exists(r.beat + "-r2.clean"))
        finally:
            base._KILL_GRACE_S = real_grace
        if os.name != "nt":
            try:
                with open(tree_rigs[0].beat + "-groups") as fh:
                    groups = fh.read().strip()
            except OSError:
                groups = "(not written)"
            check("tree (POSIX): the stand-in's ranks really sit in process "
                  "groups of their own, as Open MPI's do (so a group kill "
                  "would miss them)", groups == "own own own", groups)

        # 9e. The walk's parts, on data made up to show each rule.
        table = {10: (1, True, "a"), 11: (10, True, "b"), 12: (11, True, "c"),
                 13: (11, True, "d"), 14: (12, True, "e"),
                 20: (1, True, "f"), 21: (20, True, "g")}
        got = base._descendants(table, [10])
        check("_descendants: everything below the solver at any depth, "
              "parents first, and nothing beside it", got == [11, 12, 13, 14],
              repr(got))
        table = {11: (10, True, "b"), 12: (11, False, "c"),
                 13: (11, True, "RECYCLED"), 14: (11, True, None)}
        got = base._still_alive([(11, "b"), (14, None), (15, "gone")], table)
        check("_still_alive: a running member counts; a pid gone from the "
              "table does not", got == [11, 14], repr(got))
        got = base._still_alive([(12, "c")], table)
        check("_still_alive: a zombie (exited, not yet reaped) is not waited "
              "for or killed", got == [], repr(got))
        got = base._still_alive([(13, "d")], table)
        check("_still_alive: a pid now held by ANOTHER process (start time "
              "changed: recycled) is never treated as ours", got == [],
              repr(got))
        # The two table readers' parsers, on made-up output (so every OS
        # checks both). A /proc command name may hold spaces and ")" itself.
        live = ("1234 (my (odd) name) S 42 1234 1234 0 -1 4194560 100 0 0 0 "
                "0 0 0 0 20 0 1 0 777 1000 50")
        dead = live.replace(") S 42", ") Z 42")
        got = (base._parse_proc_stat(live), base._parse_proc_stat(dead))
        check("/proc parser: parent and start time past a name holding "
              "\") \", and a zombie read as exited",
              got == ((42, True, "777"), (42, False, "777")), repr(got))
        got = base._parse_ps("  101     1 Ss\n  202   101 Z+\n  junk\n"
                             "  303   101 R+\n")
        check("ps parser: parent per pid, a STAT starting Z read as exited, "
              "a garbled line skipped", got == {101: (1, True, None),
                                                202: (101, False, None),
                                                303: (101, True, None)},
              repr(got))
        if os.name != "nt":
            _fake_table_checks(base)
            table = base._process_table()
            me = table.get(os.getpid()) if table else None
            check("the process table (POSIX) reads this process, alive, with "
                  "its real parent", me is not None and me[1]
                  and me[0] == os.getppid(), repr(me))
            if sys.platform.startswith("linux"):
                check("Linux: the table comes from /proc (start times "
                      "present, the recycled-pid guard has data)",
                      me is not None and me[2] is not None, repr(me))

        # 10. Every NEC-2 run in the product: the shared limit and its .out.
        sites, problems = _nec2_sites()
        print("  NEC-2 SolverJob sites read: {0}".format(
            ", ".join("{0}:{1}".format(f, ln) for f, ln in sites)))
        runner_sites = [s for s in sites
                        if s[0] == "emstudio/solvers/nec2/runner.py"]
        check("the NEC-2 runner's sweep AND pattern runs are both among the "
              "sites read (the scan sees what it must)",
              len(runner_sites) == 2, repr(runner_sites))
        check("every NEC-2 run hands report_file and waits NEC2_TIMEOUT_S",
              sites and not problems, "; ".join(problems))
        # 10b. (1.18.0) ONE limit for every solver, the user's: 24 h unless
        # changed in Solver Setup, 0 = never. Until then openEMS and NEC-2
        # stopped at a fixed 4 h and Palace / Elmer / FastHenry at 1 h, and a
        # legitimate 4.3 h run was lost to it.
        from emstudio.setup import solvers as _setup

        class _Prefs(object):
            def __init__(self, value):
                self.value = value

            def GetString(self, key, default=""):             # noqa: N802
                return self.value if key == base.SOLVE_LIMIT_PREF else default

            def SetString(self, key, value):                  # noqa: N802
                assert key == base.SOLVE_LIMIT_PREF, key
                self.value = value

        real_params, real_env = _setup.params, os.environ.pop(base.SOLVE_LIMIT_ENV, None)
        try:
            def limit(pref, env=None):
                prefs = _Prefs(pref)
                _setup.params = lambda: prefs
                if env is None:
                    os.environ.pop(base.SOLVE_LIMIT_ENV, None)
                else:
                    os.environ[base.SOLVE_LIMIT_ENV] = env
                return base.solve_limit_hours(), base.solve_timeout_s()

            check("NEC2_TIMEOUT_S is the user's solver limit, and so is every "
                  "NEC-2 run",
                  base.NEC2_TIMEOUT_S is base.SOLVE_LIMIT, repr(base.NEC2_TIMEOUT_S))
            got = [limit(""), limit("6"), limit("0"), limit("6", env="2.5"),
                   limit("6", env="0")]
            check("the limit: 24 h when nothing is set, the saved figure when "
                  "one is, 0 = no limit at all, and the environment outranks "
                  "the saved figure",
                  got == [(24.0, 86400.0), (6.0, 21600.0), (0.0, None),
                          (2.5, 9000.0), (0.0, None)], repr(got))
            bad = [limit(v)[0] for v in ("abc", "-1", "nan", "1e9")] \
                + [limit("6", env="oops")[0]]
            check("an unreadable figure is the DEFAULT (or the next source "
                  "down), never 'no limit': a typo must not remove the safety",
                  bad == [24.0, 24.0, 24.0, 24.0, 6.0], repr(bad))
            prefs = _Prefs("")
            _setup.params = lambda: prefs
            os.environ.pop(base.SOLVE_LIMIT_ENV, None)
            saved = base.set_solve_limit_hours(36)
            try:
                base.set_solve_limit_hours(-3)
                refused = False
            except ValueError:
                refused = True
            check("Solver Setup's box saves the figure and refuses a negative one",
                  saved == 36.0 and prefs.value == "36" and refused
                  and base.solve_limit_hours() == 36.0, repr((saved, prefs.value, refused)))
            # a real run, stopped by the user's limit: the message is in the
            # user's terms and says where the limit is
            limit("", env="{0:.6f}".format(1.0 / 3600.0))      # one second
            t0 = time.monotonic()
            try:
                base.SolverJob([sys.executable, "-c", "import time; time.sleep(60)"],
                               cwd=tempfile.gettempdir()).run_blocking(
                                   timeout=base.SOLVE_LIMIT)
                msg = ""
            except base.SolverError as exc:
                msg = str(exc)
            took = time.monotonic() - t0
            check("a run that outlasts the user's limit is stopped at it, and "
                  "told so in hours with where to change it",
                  0.8 < took < 20.0
                  and "solver time limit of 0.000278 hours" in msg    # HOURS, as set
                  and "Solver Setup" in msg and "timed out after" not in msg,
                  "{0:.1f} s: {1}".format(took, msg[:160]))
            limit("", env="0")
            t0 = time.monotonic()
            base.SolverJob([sys.executable, "-c", "import time; time.sleep(2.5)"],
                           cwd=tempfile.gettempdir()).run_blocking(
                               timeout=base.SOLVE_LIMIT)
            check("with the limit at 0 a run is never stopped by it",
                  time.monotonic() - t0 >= 2.4, "{0:.1f} s".format(time.monotonic() - t0))
        finally:
            _setup.params = real_params
            os.environ.pop(base.SOLVE_LIMIT_ENV, None)
            if real_env is not None:
                os.environ[base.SOLVE_LIMIT_ENV] = real_env
        # every solver's own run waits THAT limit, not a figure of its own
        # ⚠ COUNTED, and every other timeout in the file must be a NAME: the
        # first version asked only "is the needle in the text", which one of
        # Palace's two solve sites (or FastHenry's) satisfied for both, and
        # it looked for two spellings of a fixed figure where any number
        # would do (the one review round: timeout=1800 and 7200 passed).
        import re as _re

        wants = {"openems/runner.py": [("job.run_blocking(timeout=SOLVE_LIMIT)", 1)],
                 "palace/runner.py": [("_SOLVE_TIMEOUT_S = SOLVE_LIMIT", 1),
                                      ("job.run_blocking(timeout=_SOLVE_TIMEOUT_S)", 2)],
                 "elmer/runner.py": [("_SOLVE_TIMEOUT_S = SOLVE_LIMIT", 1),
                                     ("job.run_blocking(timeout=_SOLVE_TIMEOUT_S)", 1)],
                 "elmer/runner3d.py": [("_SOLVE_TIMEOUT_S = SOLVE_LIMIT", 1),
                                       ("job.run_blocking(timeout=_SOLVE_TIMEOUT_S)", 1)],
                 "fasthenry/runner.py": [("run_blocking(timeout=SOLVE_LIMIT)", 2)]}
        missing = []
        for rel, needles in sorted(wants.items()):
            text = open(os.path.join(_ROOT, "emstudio", "solvers", rel),
                        encoding="utf-8").read()
            missing += ["{0}: {1} x{2}, wanted x{3}".format(rel, n, text.count(n), k)
                        for n, k in needles if text.count(n) != k]
            literal = _re.findall(r"run_blocking\(\s*timeout\s*=\s*[0-9(][^)]*\)", text)
            if literal:
                missing.append("{0}: a run waits a figure of its own: {1}".format(
                    rel, literal))
        check("openEMS, Palace, Elmer (both) and FastHenry wait the user's "
              "limit, with no fixed figure left", not missing, "; ".join(missing))

        # 11. Every thread pool in the product carries the scope. Read from
        # the source, every module (see _pool_scan for what it can and
        # cannot see).
        _pool_checks()

        # 12. The Elmer 3-D meshing step (gmsh_3d.mesh_3d). Until 2026-10-19
        # a bare subprocess.run outside SolverJob, which Run Solver's Cancel
        # could not reach, so gmsh ran on for up to 15 minutes.
        # A stand-in plays gmsh; see _mesh3d_run.
        def mesh_dir(name):
            d = os.path.join(wd, "mesh3d_" + name)
            os.makedirs(d)
            return d

        # 12a. Cancel from ANOTHER thread, as the GUI's poll calls it, 0.3 s
        # after gmsh's first line (so it cannot land before the launch, how
        # ever slow the box). The stand-in exits 1 when stopped, as every
        # stopped process does on Windows and as a failed gmsh does.
        scope = base.CancelScope()
        r = rig("mesh3d_cancel")

        def _cancel_soon(_rig, line):
            if line == "started":
                threading.Timer(0.3, scope.cancel).start()
        back = _mesh3d_run(r, "term-exit1", mesh_dir("cancel"), timeout_s=900,
                           scope=scope, on_line=_cancel_soon)
        check("Elmer 3-D meshing: Cancel stops gmsh, and mesh_3d returns "
              "promptly (it used to run on for up to 15 min)",
              back and r.elapsed < 3.0,
              "still blocked after 8 s" if not back else
              "{0:.2f} s".format(r.elapsed))
        check("Elmer 3-D meshing: a Cancel is the job's 'solver run aborted', "
              "not 'gmsh failed (exit 1)', though the stopped stand-in exits "
              "1 (told by the abort flag, never the exit code)",
              back and r.error == "SolverError: solver run aborted",
              repr(r.error)[:160])
        check("Elmer 3-D meshing: gmsh's line reached the callback WHILE gmsh "
              "ran (live, not replayed after it ended)",
              r.lines[:1] == ["started"] and r.live[:1] == [True],
              "{0} / live {1}".format(r.lines[:1], r.live[:1]))
        _expect_stopped(r, "Elmer 3-D meshing, cancelled")

        # 12b. The time limit, on a gmsh that prints nothing.
        r = rig("mesh3d_timeout")
        back = _mesh3d_run(r, "silent", mesh_dir("timeout"), timeout_s=1.0)
        check("Elmer 3-D meshing: the time limit fires on the clock for a "
              "silent gmsh (not before 1 s, within 2.5 s)",
              back and 0.95 <= r.elapsed <= 2.5, "{0}".format(r.elapsed))
        check("Elmer 3-D meshing: ...as the job's SolverError 'timed out "
              "after 1 s and was stopped'",
              back and (r.error or "").startswith("SolverError: ")
              and "timed out after 1 s and was stopped" in r.error,
              repr(r.error)[:160])
        _expect_stopped(r, "Elmer 3-D meshing, time limit")

        # 12c. gmsh's own failure: Error line near the top, 100 lines after
        # it, the .msh written anyway, exit 1 (real gmsh's shape).
        r = rig("mesh3d_fail")
        d = mesh_dir("fail")
        back = _mesh3d_run(r, "gmsh-error", d, timeout_s=900)
        msg = r.error or ""
        check("Elmer 3-D meshing: a gmsh failure is still a Mesh3DError "
              "'gmsh failed (exit 1):'",
              back and msg.startswith("Mesh3DError: gmsh failed (exit 1):"),
              repr(msg)[:160])
        check("  ...quoting gmsh's Error line ALONE, as when its stderr was "
              "read apart (100 Info lines followed it, more than the job "
              "keeps)",
              back and "Error   : terminal selection picked 0 surfaces" in msg
              and "Info    :" not in msg, repr(msg[-160:]))
        check("  ...and it failed on the EXIT CODE: the stand-in wrote the "
              ".msh, as gmsh does", back and os.path.isfile(
                  os.path.join(d, "model3d.msh")))

        # 12c2. A gmsh CRASH (out of memory, say): a coloured Error line at
        # the top, 40 warnings, then the C++ runtime's own last words.
        r = rig("mesh3d_crash")
        back = _mesh3d_run(r, "gmsh-crash", mesh_dir("crash"), timeout_s=900)
        msg = r.error or ""
        check("Elmer 3-D meshing: a gmsh crash is still a Mesh3DError 'gmsh "
              "failed (exit 134):'",
              back and msg.startswith("Mesh3DError: gmsh failed (exit 134):"),
              repr(msg)[:160])
        check("  ...quoting its Error line without the colour codes gmsh adds "
              "on Windows when TERM is set, though 40 warnings follow it "
              "(more than the quote's 2000 characters)",
              back and "Error   : out of luck in the 3-D mesher" in msg
              and "\x1b" not in msg, repr(msg[:200]))
        check("  ...and the crash's own last words, which are no gmsh message "
              "(std::bad_alloc)", back and "std::bad_alloc" in msg,
              repr(msg[-160:]))

        # 12d. A good run, given a RELATIVE work folder (gmsh now runs in
        # it, so its paths must be absolute).
        r = rig("mesh3d_ok")
        mesh_dir("ok")
        here = os.getcwd()
        os.chdir(wd)
        try:
            cwd_in = os.getcwd()
            back = _mesh3d_run(r, "gmsh-ok", "mesh3d_ok", timeout_s=900,
                               gmsh_path=os.path.join("bin", _GMSH_STANDIN))
        finally:
            os.chdir(here)
        want = [os.path.join(cwd_in, "bin", _GMSH_STANDIN), "-3", "-format",
                "msh22",
                os.path.join(cwd_in, "mesh3d_ok", "model3d.geo"), "-o",
                os.path.join(cwd_in, "mesh3d_ok", "model3d.msh")]
        check("Elmer 3-D meshing: a good run returns its .msh (a relative "
              "work folder, returned as given)",
              back and r.error is None
              and r.rc == os.path.join("mesh3d_ok", "model3d.msh"),
              "{0!r} / {1!r}".format(r.rc, r.error))
        check("  ...run through SolverJob with gmsh's command line unchanged "
              "but for absolute paths (gmsh's own, found by a relative path, "
              "included)", r.asked == [want], repr(r.asked))
        check("  ...and every line reached the callback, in order",
              r.lines == _mesh3d_lines(),
              "{0} lines".format(len(r.lines)))

        # 12d2. An ABSOLUTE gmsh path is the user's own spelling and reaches
        # SolverJob byte for byte. Until the 2026-10-20 review round mesh_3d
        # ran os.path.abspath on it, which tidies "." and collapses
        # "link/.." by text (the kernel climbs from the link's TARGET), so a
        # working /opt/x/link/../bin/gmsh became a missing file and every
        # Elmer 3-D mesh failed to start (measured with the real gmsh). The
        # "." is there so that any normalising shows, on every OS.
        r = rig("mesh3d_abs")
        given = os.path.join(wd, "gmshbin", ".", _GMSH_STANDIN)
        back = _mesh3d_run(r, "gmsh-ok", mesh_dir("abs"), timeout_s=900,
                           gmsh_path=given)
        check("Elmer 3-D meshing: an ABSOLUTE gmsh path is started exactly "
              "as given (not normalised: '.' and 'link/..' kept)",
              back and r.error is None and len(r.asked) == 1
              and r.asked[0][0] == given,
              "{0!r} from {1!r} / {2!r}".format(
                  r.asked[0][0] if r.asked else None, given, r.error))

        # 12f. A gmsh that cannot be started: the job's "could not start",
        # not "gmsh failed (exit None)" over an empty quote.
        r = rig("mesh3d_nostart")
        back = _mesh3d_run(r, None, mesh_dir("nostart"), timeout_s=900,
                           substitute=False)
        check("Elmer 3-D meshing: a gmsh that cannot be started is the job's "
              "'could not start ...', not 'gmsh failed (exit None)'",
              back and (r.error or "").startswith(
                  "SolverError: could not start " + _GMSH_STANDIN),
              repr(r.error)[:160])

        # 12e. No mesher starts a process of its own: read from the source.
        jobs, bare = _meshing_launches()
        print("  meshing modules running SolverJob: {0}".format(
            ", ".join(jobs)))
        check("the meshing scan finds gmsh_3d.py's SolverJob (the scan sees "
              "what it must)", "emstudio/meshing/gmsh_3d.py" in jobs,
              repr(jobs))
        check("no module under emstudio/meshing/ starts a process outside "
              "SolverJob: subprocess in any spelling, os.system/popen/"
              "spawn*/exec*, multiprocessing, asyncio subprocesses",
              not bare, repr(bare))
        limit, passed = _mesh3d_limit()
        check("the Elmer 3-D meshing limit is still 15 min: mesh_3d's "
              "default is 900 s and run_model3d passes none of its own",
              limit == 900 and passed == [],
              "default {0!r}; run_model3d passes {1!r}".format(
                  limit, passed))

        # 13. A solver found by a RELATIVE path starts from the run's folder.
        # Held to its own count: a section that is skipped, returns early or
        # is cut short by an exception left this gate green at 116 before
        # (review round, 2026-10-20), since nothing pins a gate's total.
        n_before = _CHECKS[0]
        _relative_path_checks(wd)
        n13 = _CHECKS[0] - n_before
        check("relative solver path: section 13 recorded all {0} of its "
              "checks".format(_REL_CHECKS), n13 == _REL_CHECKS,
              "{0} recorded".format(n13))

        # 14. NEC-2's pattern pass honours a Cancel. Until 2026-10-20 the
        # runner's `except Exception` around it filed the abort away as
        # meta["farfield_error"] and returned the sweep, so the Element
        # Designer's Yagi/LPDA verify carried on into its own pattern deck
        # after the user said stop. Held to its own count, as section 13.
        n_before = _CHECKS[0]
        _nec2_pattern_checks(wd, rig)
        n14 = _CHECKS[0] - n_before
        check("NEC-2 pattern pass: section 14 recorded all {0} of its "
              "checks".format(_PAT_CHECKS), n14 == _PAT_CHECKS,
              "{0} recorded".format(n14))

        # The absence checks of every case above, after one shared wait —
        # across which the bystander must keep beating.
        by_before = _heartbeat_of(by_beat)
        _settle()
        by_after = _heartbeat_of(by_beat)
        check("a process BESIDE the solver (the gate's own child) is still "
              "running after every stop above", by_before > 0
              and by_after > by_before and bystander.poll() is None,
              "heartbeat {0} -> {1}, exit {2!r}".format(
                  by_before, by_after, bystander.poll()))
    finally:
        for r in rigs:
            r.kill_hard()
        if bystander is not None and bystander.poll() is None:
            bystander.kill()
        # A gate that failed must not leave a tree running behind it. Each
        # stand-in wrote "<heartbeat>.pid"; kill by that pid alone, and only
        # one whose heartbeat still MOVES — a pid file outlives its process,
        # and Windows soon hands the pid to someone else.
        import glob
        pid_files = glob.glob(os.path.join(wd, "*.pid"))
        before = {f: _heartbeat_of(f[:-4]) for f in pid_files}
        time.sleep(0.2)
        for pid_file in pid_files:
            if _heartbeat_of(pid_file[:-4]) != before[pid_file]:
                _kill_pid_file(pid_file)
        shutil.rmtree(wd, ignore_errors=True)

    print("")
    if FAILURES:
        print("solver-timeout gate: {0} FAILED".format(len(FAILURES)))
        return 1
    print("solver-timeout gate: all checks PASSED")
    return 0


class _FakeProc:
    """Stands in for the solver's Popen in ``_fake_table_checks``: it dies
    on terminate, and ``poll`` reaps it (sets ``returncode``) as Popen does."""

    def __init__(self, pid):
        self.pid, self.returncode, self._dead = pid, None, False

    def poll(self):
        if self._dead and self.returncode is None:
            self.returncode = -15
        return self.returncode

    def terminate(self):
        self._dead = True

    kill = terminate

    def wait(self, timeout=None):
        self._dead = True
        return self.poll()


#: Pids for the scripted tables: above every pid_max (Linux 4,194,304; macOS
#: 99,998), so no real process can have them — a mutated stop that signalled
#: one for real would reach nothing.
_P = 9000100


def _fake_stop(base, tables, grace):
    """Run the REAL ``_stop_tree_posix`` against a scripted process table
    (each read returns the next one, the last repeats) and a fake solver,
    recording every signal sent below it. No process is touched.

    Returns ``(sent, seconds, returned)``. It runs on a helper thread with a
    bound, as every case here does: a stop that never ends must FAIL, not
    hang the gate. An abandoned run is poisoned — its next table read or
    signal raises — so it ends without ever reaching the real functions.
    """
    import signal
    sent, script, last, poison = [], list(tables), [tables[-1]], []

    def table():
        if poison:
            raise RuntimeError("scripted stop abandoned")
        if script:
            last[0] = script.pop(0)
        return last[0]

    def send(pid, sig):
        if poison:
            raise RuntimeError("scripted stop abandoned")
        sent.append((pid, signal.Signals(sig).name))

    saved = (base._process_table, base._signal_pid, base._KILL_GRACE_S)
    base._process_table, base._signal_pid = table, send
    base._KILL_GRACE_S = grace
    took = []

    def run():
        t0 = time.monotonic()
        try:
            base.SolverJob._stop_tree_posix(_FakeProc(_P))
        except RuntimeError:
            return
        took.append(time.monotonic() - t0)
    th = threading.Thread(target=run, daemon=True)
    th.start()
    th.join(grace + 3.0)
    if th.is_alive():
        poison.append(True)
        th.join(5.0)
    if not th.is_alive():
        base._process_table, base._signal_pid, base._KILL_GRACE_S = saved
    return sent, (took[0] if took else None), bool(took)


def _fake_table_checks(base):
    """The stop's rules where it USES them, on scripted tables (POSIX).

    The solver is P, with P+1 and P+2 below it and P+4 below P+2. At the
    first re-read the solver has died (unreaped), P+1 has exited and its pid
    has gone to an UNRELATED process (another start time), P+4 is a zombie,
    and P+2 ignores SIGTERM. At the second the solver has been reaped and its
    pid recycled too, by a process with a child P+3. The review round found
    five single edits to the stop that passed every live check while
    signalling such strangers or always waiting the full grace.
    """
    P = _P
    t1 = {P: (1, True, "s0"), P + 1: (P, True, "s1"),
          P + 2: (P, True, "s2"), P + 4: (P + 2, True, "s4")}
    t2 = {P: (1, False, "s0"), P + 1: (1, True, "NEW1"),
          P + 2: (1, True, "s2"), P + 4: (P + 2, False, "s4")}
    t3 = {P: (1, True, "NEW0"), P + 1: (1, True, "NEW1"),
          P + 2: (1, True, "s2"), P + 4: (P + 2, False, "s4"),
          P + 3: (P, True, "s3")}
    sent, _took, back = _fake_stop(base, [t1, t2, t3], grace=0.3)
    detail = ("" if back else "THE STOP NEVER RETURNED; ") + repr(
        [(p - P, s) for p, s in sent])
    check("stop (scripted table): a member whose pid was RECYCLED is never "
          "signalled after it exited", back and (P + 1, "SIGKILL") not in sent
          and sent.count((P + 1, "SIGTERM")) == 1, detail)
    check("stop (scripted table): once the solver is reaped, the children of "
          "a new process given its pid are never adopted",
          back and all(p != P + 3 for p, _s in sent), detail)
    check("stop (scripted table): a zombie member is not killed",
          back and (P + 4, "SIGKILL") not in sent, detail)
    check("stop (scripted table): every member got SIGTERM first, and the "
          "one ignoring it is killed at the grace", back and sent ==
          [(P + 1, "SIGTERM"), (P + 2, "SIGTERM"), (P + 4, "SIGTERM"),
           (P + 2, "SIGKILL")], detail)
    gone = {7: (1, True, "x")}
    sent, took, back = _fake_stop(
        base, [{P: (1, True, "s0"), P + 1: (P, True, "s1")}, gone],
        grace=2.0)
    check("stop (scripted table): the grace ENDS when the whole tree has "
          "gone (a 2 s grace, the tree gone at the first re-read)",
          back and took < 1.0 and sent == [(P + 1, "SIGTERM")],
          "{0}, {1!r}".format("never returned" if not back else
                              "{0:.2f} s".format(took),
                              [(p - P, s) for p, s in sent]))


def _name_of(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _nec2_sites():
    """Every ``SolverJob(nec2_argv(...), ...)`` under emstudio/ and pro/.

    Per site: it passes ``report_file=``, and every ``run_blocking`` in the
    same function waits ``NEC2_TIMEOUT_S`` (a literal there is the bug this
    replaced: 300/600/1200 s figures that had never been enforced).
    """
    sites, problems = [], []
    for top in ("emstudio", "pro"):
        base_dir = os.path.join(_ROOT, top)
        for dirpath, _dirs, files in os.walk(base_dir):
            for fn in files:
                if not fn.endswith(".py"):
                    continue
                path = os.path.join(dirpath, fn)
                rel = os.path.relpath(path, _ROOT).replace(os.sep, "/")
                with open(path, encoding="utf-8") as fh:
                    src = fh.read()
                if "nec2_argv(" not in src:
                    continue
                tree = ast.parse(src)
                for func in ast.walk(tree):
                    if not isinstance(func, (ast.FunctionDef,
                                             ast.AsyncFunctionDef)):
                        continue
                    jobs, waits = [], []
                    for node in ast.walk(func):
                        if not isinstance(node, ast.Call):
                            continue
                        name = _name_of(node.func)
                        if (name == "SolverJob" and node.args
                                and isinstance(node.args[0], ast.Call)
                                and _name_of(node.args[0].func)
                                == "nec2_argv"):
                            jobs.append(node)
                        elif name == "run_blocking":
                            waits.append(node)
                    if not jobs:
                        continue
                    # Nested functions are walked twice (outer and inner);
                    # record each site once, by line.
                    for j in jobs:
                        key = (rel, j.lineno)
                        if key in sites:
                            continue
                        sites.append(key)
                        if not any(k.arg == "report_file" for k in j.keywords):
                            problems.append("{0}:{1} no report_file".format(
                                rel, j.lineno))
                    for w in waits:
                        arg = next((k.value for k in w.keywords
                                    if k.arg == "timeout"),
                                   w.args[0] if w.args else None)
                        if _name_of(arg) != "NEC2_TIMEOUT_S":
                            msg = "{0}:{1} run_blocking timeout is {2}".format(
                                rel, w.lineno, ast.dump(arg) if arg is not None
                                else "absent")
                            if msg not in problems:
                                problems.append(msg)
    sites.sort()
    return sites, problems


#: Where each pool class comes from, and what its workers are: THREADS of
#: this process, which ``carry_cancel_scope`` can hand the caller's scope to,
#: or other PROCESSES, which no CancelScope reaches (a scope is a thread-local
#: in THIS process). Keyed by (module, name) as imported, because the name
#: alone lies: ``multiprocessing.dummy.Pool`` is a THREAD pool, and matching
#: names alone refused it as a process pool even when wrapped (review,
#: 2026-10-20).
_POOL_ORIGINS = {
    ("concurrent.futures", "ThreadPoolExecutor"): "thread",
    ("concurrent.futures.thread", "ThreadPoolExecutor"): "thread",
    ("concurrent.futures", "ProcessPoolExecutor"): "process",
    ("concurrent.futures.process", "ProcessPoolExecutor"): "process",
    ("multiprocessing", "Pool"): "process",
    ("multiprocessing.pool", "Pool"): "process",
    ("multiprocessing.pool", "ThreadPool"): "thread",
    ("multiprocessing.dummy", "Pool"): "thread",
}

#: The class names, and the kind each is ASSUMED to be when the scan cannot
#: tell where it came from — ``ctx.Pool(4)`` on a multiprocessing context, a
#: class re-exported through another module. An unresolved one is checked as
#: a pool, never waved through. The one exception is a bare name the module
#: binds itself (``class Pool:``): the product's own class, not a pool.
_POOL_CLASSES = {"ThreadPoolExecutor": "thread",
                 "ProcessPoolExecutor": "process",
                 "ThreadPool": "thread", "Pool": "process"}

#: The methods that hand a pool work to run (both libraries' spellings).
_POOL_DISPATCH = frozenset(("map", "submit", "imap", "imap_unordered",
                            "starmap", "apply", "apply_async", "map_async",
                            "starmap_async"))

#: Methods a pool may be CALLED with that give it no work. Any other use of a
#: pool (handed to a function, bound to another name, returned, a method taken
#: without calling it) is work the scan cannot follow, and fails as "unread".
_POOL_HARMLESS = frozenset(("shutdown", "close", "join", "terminate",
                            "__enter__", "__exit__"))


def _product_modules():
    """``[(rel, path)]`` for every .py under emstudio/ and pro/ (emstudio/
    system/ included — it is under emstudio/), __pycache__ excluded."""
    out = []
    for top in ("emstudio", "pro"):
        for dirpath, dirs, files in os.walk(os.path.join(_ROOT, top)):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            for fn in sorted(files):
                if fn.endswith(".py"):
                    path = os.path.join(dirpath, fn)
                    out.append((os.path.relpath(path, _ROOT).replace(
                        os.sep, "/"), path))
    return out


def _pool_token_refs(src):
    """Line numbers of every NAME in the module's CODE that spells a pool
    class, or a ``from … import <class> as <alias>`` alias of one — the
    second instrument beside the AST scan in ``_pool_scan``, built from
    tokens and knowing nothing of the AST. Docstrings and comments are not
    NAME tokens (base.py names ThreadPoolExecutor only in prose); import
    statements and the name after ``def``/``class`` are left out (they bind,
    they do not use). ``None`` when the source does not tokenize.

    ⚠ It counts REFERENCES, one per token, not modules: until 2026-10-20 it
    only said WHICH modules named a pool class, so a second, unread pool in
    a module that already built a read one hid behind the first (review: an
    ``_Exec = ThreadPoolExecutor`` alias beside the Elmer sweep's pool).

    It also counts every STRING whose value is exactly a pool class's name
    (``getattr(cf, "ThreadPoolExecutor")``): a class reached by name builds
    pools no NAME token shows, so they went unseen by both instruments
    (second review round, 2026-10-20). The AST scan fails each one as
    unread; counting it here keeps the two counts equal when it does.
    """
    import io
    import tokenize
    import warnings
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return None
    # Pass 1: which tokens sit in an import statement (a logical line opened
    # by ``import``/``from``), and the aliases those statements bind.
    in_import, aliases = set(), set()
    start, importing = True, False
    for i, tok in enumerate(toks):
        if tok.type in (tokenize.NEWLINE, tokenize.ENDMARKER) or (
                tok.type == tokenize.OP and tok.string == ";"):
            start, importing = True, False
            continue
        if tok.type in (tokenize.NL, tokenize.COMMENT, tokenize.INDENT,
                        tokenize.DEDENT):
            continue
        if start:
            importing = tok.type == tokenize.NAME and tok.string in (
                "import", "from")
            start = False
        if importing:
            in_import.add(i)
            if (tok.type == tokenize.NAME and tok.string == "as" and i
                    and toks[i - 1].string in _POOL_CLASSES
                    and i + 1 < len(toks)):
                aliases.add(toks[i + 1].string)
    # Pass 2: the uses.
    lines = []
    for i, tok in enumerate(toks):
        if i in in_import:
            continue
        # "Pool" is in every pool class's name, so a string without it is
        # skipped unevaluated: evaluating every string in 207 modules would
        # cost time, and a non-raw "\d" would print a SyntaxWarning (3.12+).
        if tok.type == tokenize.STRING and "Pool" in tok.string:
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    value = ast.literal_eval(tok.string)
            except (ValueError, SyntaxError):
                # An f-string before Python 3.12 is ONE STRING token that
                # literal_eval refuses; the AST side skips f-string parts too.
                continue
            if isinstance(value, str) and value in _POOL_CLASSES:
                lines.append(tok.start[0])
            continue
        if tok.type != tokenize.NAME:
            continue
        prev = toks[i - 1] if i else None
        after_dot = prev is not None and prev.string == "."
        if prev is not None and prev.string in ("def", "class"):
            continue
        if tok.string in _POOL_CLASSES or (tok.string in aliases
                                           and not after_dot):
            lines.append(tok.start[0])
    return lines


def _scope_of(node, parent, tree):
    """The function (or lambda) a node runs in; the module at top level.
    Comprehensions are NOT a scope here: what they run is the function's."""
    n = parent.get(node)
    while n is not None and not isinstance(
            n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        n = parent.get(n)
    return n if n is not None else tree


def _own_nodes(scope):
    """Every node that runs IN ``scope`` itself: nested functions, lambdas
    and classes are cut off (their def/class node is kept — it binds a name
    here). The scope's own parameters are not Name nodes; see ``_carried``."""
    todo = list(ast.iter_child_nodes(scope))
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef,
                              ast.Lambda, ast.ClassDef)):
            todo.extend(ast.iter_child_nodes(n))


def _carried(fn, call, parent, tree):
    """True when the callable ``fn`` handed to the dispatch ``call`` carries
    the caller's CancelScope: ``carry_cancel_scope(…)`` itself, or a name
    that the DISPATCHING function binds ONLY from ``carry_cancel_scope(…)``,
    at least once before the dispatch.

    ⚠ Until 2026-10-20 a name counted as wrapped if ``name =
    carry_cancel_scope(…)`` appeared ANYWHERE in the function's subtree —
    a nested helper's wrap, a wrap overwritten by ``task = run`` before the
    dispatch, or one written after it all passed (review: each measured
    green). Any other binding of the name in the function — a parameter, a
    loop or ``with`` target, a second assignment, an import, a ``global`` —
    makes it unwrapped: the scan cannot tell which binding reaches the pool.
    So does a NESTED function that can re-bind it (``nonlocal task; task =
    run``, or ``global task`` for a name bound at module level): the walk
    below cuts nested functions off, and the second review round measured
    that shape green (2026-10-20).
    """
    if isinstance(fn, ast.Call) and _name_of(fn.func) == "carry_cancel_scope":
        return True
    if not isinstance(fn, ast.Name):
        # A lambda, a functools.partial, an attribute: not provably wrapped.
        return False
    scope = _scope_of(call, parent, tree)
    if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        a = scope.args
        params = [x.arg for x in (getattr(a, "posonlyargs", []) + a.args
                                  + a.kwonlyargs)]
        params += [v.arg for v in (a.vararg, a.kwarg) if v is not None]
        if fn.id in params:
            return False
    # A function's local can be re-bound from a nested function only by
    # ``nonlocal``; a module-level name by ``global`` from any function. A
    # nested ``global task`` in a FUNCTION scope names the module's ``task``,
    # not this one, so it is not a re-binding here.
    rebind = ast.Global if scope is tree else ast.Nonlocal
    if any(isinstance(n, rebind) and fn.id in n.names
           for n in ast.walk(scope)):
        return False
    wraps = []
    for n in _own_nodes(scope):
        if isinstance(n, ast.Name) and n.id == fn.id \
                and not isinstance(n.ctx, ast.Load):
            up = parent.get(n)
            if (isinstance(up, ast.Assign) and n in up.targets
                    or isinstance(up, ast.AnnAssign) and up.target is n) \
                    and isinstance(up.value, ast.Call) \
                    and _name_of(up.value.func) == "carry_cancel_scope":
                wraps.append(n)
            else:
                return False
        elif (isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)) and n.name == fn.id) \
                or (isinstance(n, (ast.Global, ast.Nonlocal))
                    and fn.id in n.names) \
                or (isinstance(n, ast.ExceptHandler) and n.name == fn.id) \
                or (isinstance(n, (ast.Import, ast.ImportFrom))
                    and any((al.asname or al.name.split(".")[0]) == fn.id
                            for al in n.names)):
            return False
    return any((w.lineno, w.col_offset) < (call.lineno, call.col_offset)
               for w in wraps)


def _pool_scan(sources):
    """Every thread or process pool built in ``sources`` (``[(rel, src)]``),
    and what it runs. ``_pool_sites`` hands it the product; section 11's
    known-answer check hands it made-up shapes.

    WHY: a pool's worker threads have no CancelScope of their own (a scope is
    thread-local), so a solver a pool runs is out of the GUI Cancel's reach
    unless the callable handed to it was wrapped in ``carry_cancel_scope`` on
    the thread that owns the scope. Elmer's and FastHenry's frequency sweeps
    are pools.

    ⚠ Until 2026-10-20 the gate read only modules naming BOTH
    ``ThreadPoolExecutor`` and ``SolverJob``, and only ``.map``/``.submit``
    on a variable whose name contained "pool": a pool in a module that runs a
    RUNNER (``nec2.run``) instead of SolverJob, ``with ThreadPoolExecutor() as
    ex``, an executor bound by assignment, an aliased import, a process pool
    and a pool handed to another function were all invisible, so "every pool
    is wired" held only because the product had just these two (review
    finding, never addressed until the 2026-10-20 audit; measured missing all
    eight such shapes in build-logs/test-gaps-2026-10-20/). Its first
    rewrite that day still let a pool used ONCE as it should be also be
    handed on, re-bound or dispatched again bare (the review round measured
    each green); the rules below close those. A second review round that
    evening measured four more shapes green: a pool built at module level
    (or through ``global``) and dispatched bare from another module or
    another function, a wrap undone by a nested function's ``nonlocal``,
    a pool class taken in as a parameter, and one named in a string
    (``getattr(cf, "ThreadPoolExecutor")``). Each is read now.

    A POOL is any call of a pool class, resolved through the module's imports
    (``_POOL_ORIGINS``; an unresolved spelling is assumed a pool, see
    ``_POOL_CLASSES``). Every other reference to a pool class — ``_Exec =
    ThreadPoolExecutor``, ``functools.partial(ThreadPoolExecutor, 2)``, the
    class passed along, a parameter or keyword spelled like one, its name in
    a string — is UNREAD: the pools it goes on to build are not read. Where
    a pool is bound — ``with P(…) as X``; ``X = P(…)`` in a function (every
    use in that function); ``X = P(…)`` at module level, in a class body or
    through ``global X`` (every use in its module, every ``from … import X
    [as Y]`` elsewhere, and every ``.X`` anywhere in the product);
    ``self.X = P(…)`` (``.X`` anywhere in the product) — EVERY use of that
    name is read, and must be
    the receiver of a ``_POOL_DISPATCH`` call (a SITE) or of a
    ``_POOL_HARMLESS`` one; anything else (an argument, ``ex = pool``,
    ``return pool``, ``sub = pool.submit``) is UNREAD, even when the same pool
    is also dispatched properly. ``P(…).map(…)`` at once is a site; a pool
    built and handed straight on is unread, and so is one given no work the
    scan can see. A site is BARE unless its callable carries the scope
    (``_carried``); every process-pool site is bare. ⚠ EVERY pool is held to
    that, not only those that "run a solver": whether a callable reaches a
    solver goes through runners (FastHenry's pool runs ``make_task`` →
    ``_run_single`` → SolverJob), a call graph this scan cannot follow, and
    the wrap costs nothing for work that starts none.

    Returns a dict: ``modules`` (every module read), ``named`` (modules whose
    code names a pool class, by tokens), ``pools`` ``(rel, line, class)``,
    ``sites`` ``(rel, line, col)``, ``bare`` and ``unread`` ``(rel, line,
    why)``, ``dismissed`` ``(rel, line, name)`` (the product's own class of a
    pool's name, an assignment to one, or a ``global``/``nonlocal``/``except
    … as`` so spelled) and ``mismatch`` ``(rel, tokens,
    ast)``: a module where the token count of pool-class references differs
    from the AST's (pools + unread class references + dismissed), i.e. a
    reference one instrument saw and the other did not.

    ⚠ What it still cannot see: bare ``threading.Thread`` workers — not
    pools, so not read here: run_gui's two (which enter their scope
    themselves), the OpenFOAM dialogs' and the installer's, and the progress
    ticker's and SolverJob's own output reader (a grep of the product on
    2026-10-20 found 13) — and ``threading.Timer`` (one: the OpenFOAM
    installer's step runner, ``SolverJobStream``, kills an install step with
    it at its time limit); asyncio's default executor
    (``loop.run_in_executor(None, fn)``, ``asyncio.to_thread``) and Qt's
    ``QThreadPool`` (none in the product that day); a pool class reached by
    ``getattr`` (or a ``__dict__`` lookup) with a COMPUTED name — a literal
    name is a string, read and failed above; and a pool built OUTSIDE the
    product (a library's) and handed in. It fails LOUDLY, rather than
    misses, on a wrap done in another function than the dispatch, a
    parameter or keyword spelled like a pool class, and an unrelated
    attribute or import that shares a pool's name.
    """
    res = {"modules": [], "named": [], "pools": [], "sites": [], "bare": [],
           "unread": [], "dismissed": [], "mismatch": []}
    info = {}           # rel -> (tree, parent)
    bound = []          # (how, rel, scope, name, call, kind)
    seen_sites, unread = set(), set()

    def site(rel, call, kind):
        # One record per dispatch CALL (line AND column: two on one line are
        # two sites — the first rewrite keyed them by line and let the
        # second, bare one pass behind a wrapped first).
        key = (rel, call.lineno, call.col_offset)
        if key in seen_sites:
            return
        seen_sites.add(key)
        res["sites"].append(key)
        tree, parent = info[rel]
        fn = call.args[0] if call.args else next(
            (k.value for k in call.keywords if k.arg in ("fn", "func")), None)
        if kind == "process":
            res["bare"].append((rel, call.lineno, "a process pool, which no "
                                "CancelScope reaches"))
        elif fn is None or not _carried(fn, call, parent, tree):
            res["bare"].append((rel, call.lineno, "callable not wrapped in "
                                "carry_cancel_scope where it is dispatched"))

    def use(rel, node, kind, what):
        """One read use of a bound pool: a site, harmless, or unread.
        Returns True for a site."""
        parent = info[rel][1]
        up = parent.get(node)
        if isinstance(up, ast.Attribute) and up.value is node:
            call = parent.get(up)
            if isinstance(call, ast.Call) and call.func is up:
                if up.attr in _POOL_DISPATCH:
                    site(rel, call, kind)
                    return True
                if up.attr in _POOL_HARMLESS:
                    return False
        elif isinstance(up, ast.withitem) and up.context_expr is node:
            return False
        unread.add((rel, node.lineno, "{0}: used other than as the receiver "
                    "of map/submit (handed on, re-bound, returned, or a method "
                    "taken without a call), so the work given to it there is "
                    "not read".format(what)))
        return False

    for rel, src in sources:
        res["modules"].append(rel)
        tok_lines = _pool_token_refs(src)
        if tok_lines:
            res["named"].append(rel)
        tree = ast.parse(src)
        parent = {}
        for node in ast.walk(tree):
            for child in ast.iter_child_nodes(node):
                parent[child] = node
        info[rel] = (tree, parent)
        # How this module reaches the pool classes and their modules.
        origin_names, modalias, own = {}, {}, set()
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                for al in node.names:
                    local = al.asname or al.name
                    if al.name == "*":
                        for (m, n), kind in _POOL_ORIGINS.items():
                            if m == node.module:
                                origin_names[n] = kind
                    elif (node.module, al.name) in _POOL_ORIGINS:
                        origin_names[local] = _POOL_ORIGINS[
                            (node.module, al.name)]
                    elif any(m == node.module + "." + al.name
                             or m.startswith(node.module + "." + al.name
                                             + ".")
                             for m, _n in _POOL_ORIGINS):
                        # ``from concurrent import futures as F``
                        modalias[local] = node.module + "." + al.name
                    elif al.name in _POOL_CLASSES:
                        # A pool class re-exported by another module
                        # (``from .runner import ThreadPoolExecutor``):
                        # assumed a pool, never the product's own.
                        origin_names[local] = _POOL_CLASSES[al.name]
                    else:
                        own.add(local)
            elif isinstance(node, ast.Import):
                for al in node.names:
                    if al.asname:
                        modalias[al.asname] = al.name
                    else:
                        head = al.name.split(".")[0]
                        modalias[head] = head
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                   ast.ClassDef)):
                own.add(node.name)
            elif isinstance(node, ast.Name) and not isinstance(node.ctx,
                                                               ast.Load):
                own.add(node.id)
            elif isinstance(node, ast.arg):
                own.add(node.arg)
        watch = set(_POOL_CLASSES) | set(origin_names)
        # Places that NAME a class without building or passing one: an
        # annotation, and isinstance()/issubclass()'s class argument. Not
        # pools, and not unread — ``def f(p: ThreadPoolExecutor)`` must not
        # fail the gate.
        naming_only = set()
        for node in ast.walk(tree):
            notes = []
            if isinstance(node, ast.arg) and node.annotation is not None:
                notes.append(node.annotation)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and node.returns is not None:
                notes.append(node.returns)
            elif isinstance(node, ast.AnnAssign):
                notes.append(node.annotation)
            elif isinstance(node, ast.Call) and _name_of(node.func) in (
                    "isinstance", "issubclass") and len(node.args) == 2:
                notes.append(node.args[1])
            for note in notes:
                naming_only.update(id(n) for n in ast.walk(note))

        def kind_of(ref):
            """``thread``/``process`` for a pool class reference, None for
            the product's own class of that name."""
            if isinstance(ref, ast.Name):
                if ref.id in origin_names:
                    return origin_names[ref.id]
                if ref.id in own:
                    return None
                return _POOL_CLASSES.get(ref.id)
            dotted = []
            n = ref
            while isinstance(n, ast.Attribute):
                dotted.append(n.attr)
                n = n.value
            if isinstance(n, ast.Name) and n.id in modalias:
                full = ".".join([modalias[n.id]] + dotted[::-1])
                mod, _dot, name = full.rpartition(".")
                if (mod, name) in _POOL_ORIGINS:
                    return _POOL_ORIGINS[(mod, name)]
            return _POOL_CLASSES[ref.attr]

        refs = 0
        for node in ast.walk(tree):
            # A parameter, a keyword argument, a ``global`` or an ``except
            # … as`` spelled like a pool class binds or names it without a
            # Name node; the token scan counts each, so they are counted
            # here too — else the two instruments disagree.
            #
            # ⚠ A PARAMETER or KEYWORD so spelled is UNREAD, not dismissed
            # (second review round, 2026-10-20): ``def f(ThreadPoolExecutor,
            # run, xs)`` takes a pool class in from a caller, and the pools
            # it builds were dismissed as "the module's own class" — the
            # docstring said such a spelling failed, the code waved it
            # through. A ``global``/``nonlocal``/``except … as`` so spelled
            # binds a name whose own uses are classified below, so it is
            # only counted.
            spelled = []
            if isinstance(node, ast.arg) and node.arg in watch:
                spelled = [node.arg]
            elif isinstance(node, ast.keyword) and node.arg in watch:
                spelled = [node.arg]
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                spelled = [n for n in node.names if n in watch]
            elif isinstance(node, ast.ExceptHandler) and node.name in watch:
                spelled = [node.name]
            for name in spelled:
                refs += 1
                line = getattr(node, "lineno", 0)
                if isinstance(node, (ast.arg, ast.keyword)):
                    unread.add((rel, line, "{0}: a parameter or keyword "
                                "spelled like a pool class, so a pool class "
                                "taken in or handed on by that name builds "
                                "pools that are not read".format(name)))
                else:
                    res["dismissed"].append((rel, line, name))
            # A pool class NAMED in a string — ``getattr(cf,
            # "ThreadPoolExecutor")``, a lookup by name — builds pools no
            # NAME shows; the token scan counts the same strings. A part of
            # an f-string is not a string token before Python 3.12, nor
            # counted there, so it is skipped here too.
            if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                    and node.value in _POOL_CLASSES \
                    and not isinstance(parent.get(node), ast.JoinedStr):
                refs += 1
                unread.add((rel, node.lineno, "{0!r}: a pool class named in "
                            "a string (getattr, a lookup by name), so the "
                            "pools it builds are not read".format(node.value)))
                continue
            if isinstance(node, ast.Name) and node.id in watch:
                name = node.id
            elif isinstance(node, ast.Attribute) and node.attr in _POOL_CLASSES:
                name = node.attr
            else:
                continue
            refs += 1
            kind = kind_of(node) if isinstance(node.ctx, ast.Load) else None
            up = parent.get(node)
            if kind is None or id(node) in naming_only:
                res["dismissed"].append((rel, node.lineno, name))
                continue
            if not (isinstance(up, ast.Call) and up.func is node):
                unread.add((rel, node.lineno, "{0}: the pool CLASS handed on "
                            "(assigned, passed or wrapped), so the pools it "
                            "builds are not read".format(name)))
                continue
            call = up
            res["pools"].append((rel, call.lineno, name))
            holder = parent.get(call)
            target = None
            if isinstance(holder, ast.withitem) \
                    and holder.context_expr is call:
                target = holder.optional_vars
            elif isinstance(holder, (ast.Assign, ast.AnnAssign)) \
                    and holder.value is call:
                targets = holder.targets if isinstance(holder, ast.Assign) \
                    else [holder.target]
                target = targets[0] if len(targets) == 1 else None
            elif isinstance(holder, ast.Attribute) and holder.value is call:
                # ``ThreadPool(4).map(fn, xs)`` — built and used at once.
                use(rel, call, kind, name + " built and used at once")
                continue
            if isinstance(target, ast.Name):
                bound.append(("name", rel, _scope_of(call, parent, tree),
                              target.id, call, kind))
            elif isinstance(target, ast.Attribute):
                bound.append(("attr", rel, None, target.attr, call, kind))
            else:
                unread.add((rel, call.lineno, "{0}: built and handed straight "
                            "on (returned, passed, stored in a container), so "
                            "its work is not read".format(name)))
        if tok_lines is None or len(tok_lines) != refs:
            res["mismatch"].append((rel, "does not tokenize" if tok_lines
                                    is None else len(tok_lines), refs))

    def attr_uses(name, kind, what):
        """Every ``.name`` read anywhere in the product: how an attribute
        pool (``self._pool``), a class-body pool or a module's pool reached
        as ``runner.SWEEP_POOL`` is used. An unrelated attribute of the same
        name is read too, and fails loudly rather than hides one."""
        n = 0
        for urel, (utree, _p) in info.items():
            for node in ast.walk(utree):
                if isinstance(node, ast.Attribute) and node.attr == name \
                        and isinstance(node.ctx, ast.Load):
                    n += use(urel, node, kind, what)
        return n

    def imported_uses(home, name, kind, what):
        """Every read, in every OTHER module, of a name imported from
        anywhere as ``name`` (``from .runner import SWEEP_POOL [as SP]``,
        or a ``*`` import). The import's source module is not resolved:
        any module importing that name is read, so a same-named import of
        something else fails loudly rather than hides a pool."""
        n = 0
        for urel, (utree, _p) in info.items():
            if urel == home:
                continue
            local = set()
            for node in ast.walk(utree):
                if isinstance(node, ast.ImportFrom):
                    for al in node.names:
                        if al.name == name:
                            local.add(al.asname or al.name)
                        elif al.name == "*":
                            local.add(name)
            for node in ast.walk(utree):
                if isinstance(node, ast.Name) and node.id in local \
                        and isinstance(node.ctx, ast.Load):
                    n += use(urel, node, kind, what)
        return n

    # Every use of every bound pool — after all modules are parsed, because
    # an attribute pool (``self._pool``) or a module's pool can be used from
    # any of them.
    for how, rel, scope, name, call, kind in bound:
        what = "{0} (the pool built at {1}:{2})".format(name, rel, call.lineno)
        before = len(unread)
        n_sites = 0
        home_tree = info[rel][0]
        if how == "name" and (scope is home_tree or any(
                isinstance(n, ast.Global) and name in n.names
                for n in _own_nodes(scope))):
            # A MODULE's pool: bound at top level (or in a class body), or
            # in a function through ``global``. Until the second review
            # round (2026-10-20) only the binding scope was read, so the
            # same pool dispatched bare from another module (imported by
            # name or reached as ``runner.SWEEP_POOL``), or from another
            # function of its own module after ``global _POOL``, passed
            # every check while its home used it properly once. Now: every
            # read of the name in its module, every import of it elsewhere,
            # and every ``.name`` attribute in the product.
            for node in ast.walk(home_tree):
                if isinstance(node, ast.Name) and node.id == name \
                        and isinstance(node.ctx, ast.Load):
                    n_sites += use(rel, node, kind, what)
            n_sites += imported_uses(rel, name, kind, what)
            n_sites += attr_uses(name, kind, what)
        elif how == "name":
            for node in ast.walk(scope):
                if isinstance(node, ast.Name) and node.id == name \
                        and isinstance(node.ctx, ast.Load):
                    n_sites += use(rel, node, kind, what)
        else:
            n_sites += attr_uses(name, kind, what)
        if not n_sites and len(unread) == before:
            unread.add((rel, call.lineno, "{0}: given no work the scan can "
                        "read".format(what)))
    res["unread"] = sorted(unread)
    for k in ("pools", "sites", "bare", "dismissed", "mismatch"):
        res[k].sort()
    return res


def _pool_sites():
    """``_pool_scan`` of every module under emstudio/ and pro/."""
    sources = []
    for rel, path in _product_modules():
        with open(path, encoding="utf-8") as fh:
            sources.append((rel, fh.read()))
    return _pool_scan(sources)


_T = "from concurrent.futures import ThreadPoolExecutor\n"
_W = "from emstudio.solvers.base import carry_cancel_scope\n"

#: Section 11's known answers: made-up pool shapes and the verdict each must
#: get — the set of what is wrong ("bare", "unread"), empty for a clean one.
#: The product has no bare or unread pool, so without these the two absence
#: checks below would pass whether or not their detectors still work (review,
#: 2026-10-20). Every shape that a reviewer measured passing the first
#: rewrite is here, with the clean shapes that must NOT raise an alarm.
_POOL_KNOWN_ANSWERS = (
    ("wrapped where it is dispatched", set(), {"p.py": _T + _W + (
        "def go(run, xs):\n"
        "    task = carry_cancel_scope(run)\n"
        "    with ThreadPoolExecutor() as ex:\n"
        "        return list(ex.map(task, xs))\n")}),
    ("wrapped, then shut down", set(), {"p.py": _T + _W + (
        "def go(run, xs):\n"
        "    ex = ThreadPoolExecutor(2)\n"
        "    try:\n"
        "        return list(ex.map(carry_cancel_scope(run), xs))\n"
        "    finally:\n"
        "        ex.shutdown(wait=True)\n")}),
    ("multiprocessing.dummy.Pool (threads), wrapped", set(), {"p.py": _W + (
        "from multiprocessing.dummy import Pool\n"
        "def go(run, xs):\n"
        "    with Pool(4) as p:\n"
        "        return p.map(carry_cancel_scope(run), xs)\n")}),
    ("the product's own class named Pool", set(), {"p.py": (
        "class Pool:\n"
        "    pass\n"
        "def go():\n"
        "    return Pool()\n")}),
    ("bare, aliased import", {"bare"}, {"p.py": (
        "from concurrent.futures import ThreadPoolExecutor as _TPE\n"
        "def go(run, xs):\n"
        "    with _TPE() as w:\n"
        "        return list(w.map(run, xs))\n")}),
    ("a process pool, wrapped", {"bare"}, {"p.py": _W + (
        "import multiprocessing as mp\n"
        "def go(run, xs):\n"
        "    return mp.Pool(2).map(carry_cancel_scope(run), xs)\n")}),
    ("wrap overwritten before the dispatch", {"bare"}, {"p.py": _T + _W + (
        "def go(run, xs):\n"
        "    task = carry_cancel_scope(run)\n"
        "    task = run\n"
        "    with ThreadPoolExecutor() as ex:\n"
        "        return list(ex.map(task, xs))\n")}),
    ("wrap only in a nested helper", {"bare"}, {"p.py": _T + _W + (
        "def go(run, xs):\n"
        "    def helper():\n"
        "        task = carry_cancel_scope(run)\n"
        "        return task\n"
        "    task = run\n"
        "    with ThreadPoolExecutor() as ex:\n"
        "        return list(ex.map(task, xs))\n")}),
    ("wrap written after the dispatch", {"bare"}, {"p.py": _T + _W + (
        "def go(run, xs):\n"
        "    with ThreadPoolExecutor() as ex:\n"
        "        out = list(ex.map(task, xs))\n"
        "    task = carry_cancel_scope(run)\n"
        "    return out\n")}),
    ("two dispatches on one line, the second bare", {"bare"},
     {"p.py": _T + _W + (
         "def go(run):\n"
         "    with ThreadPoolExecutor() as ex:\n"
         "        return ex.submit(carry_cancel_scope(run)), ex.submit(run)\n")}),
    ("an attribute pool dispatched bare from another module", {"bare"}, {
        "p.py": _T + _W + (
            "class Sweep:\n"
            "    def __init__(self):\n"
            "        self._sweep_pool = ThreadPoolExecutor(2)\n"
            "    def warm(self, run):\n"
            "        return self._sweep_pool.submit(carry_cancel_scope(run))\n"),
        "q.py": (
            "def go(sweep, run):\n"
            "    return sweep._sweep_pool.submit(run)\n")}),
    ("used wrapped, then handed to a helper", {"unread"}, {"p.py": _T + _W + (
        "def helper(ex, run, xs):\n"
        "    return [ex.submit(carry_cancel_scope(run), x) for x in xs]\n"
        "def go(run, xs):\n"
        "    with ThreadPoolExecutor() as ex:\n"
        "        first = ex.submit(carry_cancel_scope(run), xs[0])\n"
        "        return [first] + helper(ex, run, xs[1:])\n")}),
    ("used wrapped, then re-bound to another name", {"unread"},
     {"p.py": _T + _W + (
         "def go(run, xs):\n"
         "    with ThreadPoolExecutor() as pool:\n"
         "        out = list(pool.map(carry_cancel_scope(run), xs))\n"
         "        ex = pool\n"
         "        return out, ex.submit(run)\n")}),
    ("a bound submit taken without a call", {"unread"}, {"p.py": _T + _W + (
        "def go(run, xs):\n"
        "    with ThreadPoolExecutor() as ex:\n"
        "        ex.submit(carry_cancel_scope(run))\n"
        "        sub = ex.submit\n"
        "        return [sub(run, x) for x in xs]\n")}),
    ("an attribute pool copied to a local", {"unread"}, {"p.py": _T + _W + (
        "class Sweep:\n"
        "    def __init__(self):\n"
        "        self._pool = ThreadPoolExecutor(4)\n"
        "    def warm(self, run):\n"
        "        return self._pool.submit(carry_cancel_scope(run))\n"
        "    def go(self, run, xs):\n"
        "        pool = self._pool\n"
        "        return list(pool.map(run, xs))\n")}),
    ("the pool class bound by assignment, beside a read pool", {"unread"},
     {"p.py": _T + _W + (
         "def go(run, xs):\n"
         "    with ThreadPoolExecutor() as pool:\n"
         "        out = list(pool.map(carry_cancel_scope(run), xs))\n"
         "    _Exec = ThreadPoolExecutor\n"
         "    with _Exec(2) as w:\n"
         "        return out + list(w.map(run, xs))\n")}),
    ("a pool returned", {"unread"}, {"p.py": _T + (
        "def make():\n"
        "    return ThreadPoolExecutor(2)\n")}),
    # Second review round (2026-10-20): each shape below passed the first
    # review's version, with its home module using the pool properly once.
    # One sweep pool shared by two runners is a plausible refactor, which is
    # why a module's pool is read wherever it is imported or reached.
    ("a module pool used bare in another module, imported by name",
     {"bare"}, {
         "p.py": _T + _W + (
             "SWEEP_POOL = ThreadPoolExecutor(4)\n"
             "def warm(run):\n"
             "    return SWEEP_POOL.submit(carry_cancel_scope(run))\n"),
         "q.py": (
             "from .p import SWEEP_POOL\n"
             "def go(run, xs):\n"
             "    return list(SWEEP_POOL.map(run, xs))\n")}),
    ("a module pool used bare in another module, under an import alias",
     {"bare"}, {
         "p.py": _T + _W + (
             "SWEEP_POOL = ThreadPoolExecutor(4)\n"
             "def warm(run):\n"
             "    return SWEEP_POOL.submit(carry_cancel_scope(run))\n"),
         "system/q.py": (
             "from emstudio.p import SWEEP_POOL as SP\n"
             "def go(run):\n"
             "    return SP.submit(run)\n")}),
    ("a module pool used bare through a module attribute", {"bare"}, {
        "p.py": _T + _W + (
            "SWEEP_POOL = ThreadPoolExecutor(4)\n"
            "def warm(run):\n"
            "    return SWEEP_POOL.submit(carry_cancel_scope(run))\n"),
        "q.py": (
            "from emstudio import p\n"
            "def go(run):\n"
            "    return p.SWEEP_POOL.submit(run)\n")}),
    ("a global pool built (wrapped) in one function, bare in another",
     {"bare"}, {"p.py": _T + _W + (
         "_POOL = None\n"
         "def start(run):\n"
         "    global _POOL\n"
         "    _POOL = ThreadPoolExecutor(2)\n"
         "    return _POOL.submit(carry_cancel_scope(run))\n"
         "def go(run, xs):\n"
         "    return list(_POOL.map(run, xs))\n")}),
    ("a wrap undone by a nested function's nonlocal", {"bare"},
     {"p.py": _T + _W + (
         "def go(run, xs):\n"
         "    task = carry_cancel_scope(run)\n"
         "    def unwrap():\n"
         "        nonlocal task\n"
         "        task = run\n"
         "    unwrap()\n"
         "    with ThreadPoolExecutor() as ex:\n"
         "        return list(ex.map(task, xs))\n")}),
    ("a pool class reached by getattr with a literal name", {"unread"},
     {"p.py": (
         "import concurrent.futures as cf\n"
         "P = getattr(cf, 'ThreadPoolExecutor')\n"
         "def go(run, xs):\n"
         "    with P(2) as ex:\n"
         "        return list(ex.map(run, xs))\n")}),
    ("a pool class taken in as a parameter", {"unread"}, {"p.py": (
        "def go(ThreadPoolExecutor, run, xs):\n"
        "    with ThreadPoolExecutor(2) as ex:\n"
        "        return list(ex.map(run, xs))\n")}),
    ("a module pool wrapped in every module that uses it", set(), {
        "p.py": _T + _W + (
            "SWEEP_POOL = ThreadPoolExecutor(4)\n"
            "def warm(run):\n"
            "    return SWEEP_POOL.submit(carry_cancel_scope(run))\n"),
        "q.py": _W + (
            "from .p import SWEEP_POOL\n"
            "from emstudio import p\n"
            "def go(run, xs):\n"
            "    task = carry_cancel_scope(run)\n"
            "    return list(SWEEP_POOL.map(task, xs)) + [\n"
            "        p.SWEEP_POOL.submit(carry_cancel_scope(run))]\n")}),
    ("a global pool wrapped wherever it is dispatched", set(),
     {"p.py": _T + _W + (
         "_POOL = None\n"
         "def start(run):\n"
         "    global _POOL\n"
         "    _POOL = ThreadPoolExecutor(2)\n"
         "    return _POOL.submit(carry_cancel_scope(run))\n"
         "def go(run, xs):\n"
         "    return list(_POOL.map(carry_cancel_scope(run), xs))\n")}),
)


def _pool_checks():
    """Section 11: every pool in the product carries the GUI's CancelScope.

    Seven checks, on every OS (a source scan). Two prove the scan's reach
    rather than the product: it read every module (counted a second way, by
    glob), and a token scan that knows nothing of the AST counts, module by
    module, the same pool-class references the AST classified. One proves
    its DETECTORS: the known-answer shapes above each get their verdict.
    """
    import glob
    res = _pool_sites()
    print("  thread-pool scan: {0} modules read ({1} under emstudio/system/); "
          "pools built at {2}; work handed to them at {3}".format(
              len(res["modules"]),
              sum(1 for m in res["modules"]
                  if m.startswith("emstudio/system/")),
              ", ".join("{0}:{1} {2}".format(*p) for p in res["pools"])
              or "none",
              ", ".join("{0}:{1}".format(*s) for s in res["sites"])
              or "none"))
    # A different instrument for "every module": glob, not os.walk.
    globbed = sorted(
        os.path.relpath(p, _ROOT).replace(os.sep, "/")
        for top in ("emstudio", "pro")
        for p in glob.glob(os.path.join(_ROOT, top, "**", "*.py"),
                           recursive=True)
        if "__pycache__" not in p)
    has_system = os.path.isdir(os.path.join(_ROOT, "emstudio", "system"))
    check("thread-pool scan reads EVERY module under emstudio/ and pro/ "
          "(emstudio/system/ included where it exists), not only those "
          "naming SolverJob",
          res["modules"] and sorted(res["modules"]) == globbed
          and (not has_system or any(m.startswith("emstudio/system/")
                                     for m in res["modules"])),
          "{0} read, {1} on disk".format(len(res["modules"]), len(globbed)))
    check("thread-pool scan: in every module, the pool-class references a "
          "token scan finds in the CODE (names, and strings spelling a "
          "class; docstrings, comments and imports excluded) are as many as "
          "the AST scan classified (pool built, class handed on or named in "
          "a string, or the product's own class of that name)",
          res["named"] and not res["mismatch"],
          "named in {0}; (module, tokens, AST) differing: {1}".format(
              res["named"], res["mismatch"]))
    check("the Elmer sweep's pool is among the sites read (the scan sees "
          "what it must)", any(s[0] == "emstudio/solvers/elmer/runner.py"
                               for s in res["sites"]), repr(res["sites"]))
    check("the FastHenry sweep's pool is among the sites read (the scan "
          "sees what it must)",
          any(s[0] == "emstudio/solvers/fasthenry/runner.py"
              for s in res["sites"]), repr(res["sites"]))
    check("every pool built in the product has EVERY use read (each one the "
          "receiver of a map/submit or a shutdown: none handed on, re-bound, "
          "returned, or its class passed along)",
          res["pools"] and not res["unread"], repr(res["unread"]))
    check("every pool's work carries the caller's CancelScope (each "
          "map/submit wraps its callable in carry_cancel_scope where it is "
          "dispatched; no process pool; else Cancel stops none of it)",
          res["sites"] and not res["bare"], repr(res["bare"]))
    wrong = []
    for label, want, mods in _POOL_KNOWN_ANSWERS:
        r = _pool_scan(sorted(("emstudio/" + k, v) for k, v in mods.items()))
        got = {k for k in ("bare", "unread", "mismatch") if r[k]}
        if got != want:
            wrong.append("{0}: {1} (want {2})".format(
                label, sorted(got) or "clean", sorted(want) or "clean"))
    n_flag = sum(1 for _l, w, _m in _POOL_KNOWN_ANSWERS if w)
    check("thread-pool scan: known answers — {0} made-up shapes flagged and "
          "{1} clean ones passed, each as expected (the detectors work, not "
          "only the product)".format(n_flag,
                                     len(_POOL_KNOWN_ANSWERS) - n_flag),
          not wrong, "; ".join(wrong))


#: Calls that start a process, under whatever name they are reached: the os
#: module's, and asyncio's.
_PROCESS_CALLS = frozenset((
    "system", "popen", "startfile", "fork", "forkpty", "posix_spawn",
    "posix_spawnp", "execl", "execle", "execlp", "execlpe", "execv", "execve",
    "execvp", "execvpe", "spawnl", "spawnle", "spawnlp", "spawnlpe", "spawnv",
    "spawnve", "spawnvp", "spawnvpe", "create_subprocess_exec",
    "create_subprocess_shell"))

#: Modules a mesher has no reason to use except to start processes itself.
_PROCESS_MODULES = frozenset(("subprocess", "multiprocessing", "pty"))


def _meshing_launches():
    """``(jobs, bare)`` for the modules under emstudio/meshing/: those that
    build a SolverJob, and every place one could start a process another
    way, out of Cancel's and the time limit's reach: the subprocess module in
    any spelling (imported, or reached as ``procutil.subprocess``), ``Popen``,
    multiprocessing, pty, and the calls in ``_PROCESS_CALLS`` under any alias
    or ``from`` import.

    Read from the source, so it sees only emstudio/meshing/. ⚠ The meshers'
    own ``find_backend("gmsh")`` runs ``gmsh --version`` from
    setup/solvers.py with a bare subprocess call (capped at 10 s); that probe
    is outside this scan and outside Cancel's reach.
    """
    jobs, bare = [], []
    top = os.path.join(_ROOT, "emstudio", "meshing")

    def flag(rel, node, what):
        entry = "{0}:{1} {2}".format(rel, getattr(node, "lineno", 0), what)
        if entry not in bare:
            bare.append(entry)

    for dirpath, _dirs, files in os.walk(top):
        for fn in sorted(files):
            if not fn.endswith(".py"):
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, _ROOT).replace(os.sep, "/")
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for a in node.names:
                        if a.name.split(".")[0] in _PROCESS_MODULES:
                            flag(rel, node, "import " + a.name)
                elif isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    if (mod.split(".")[0] in _PROCESS_MODULES
                            or mod == "asyncio.subprocess"
                            or any(a.name in _PROCESS_CALLS
                                   or a.name == "Popen" for a in node.names)):
                        flag(rel, node, "from " + mod + " import")
                elif (isinstance(node, ast.Attribute)
                        and node.attr in ("subprocess", "Popen")):
                    flag(rel, node, "." + node.attr)
                elif (isinstance(node, ast.Name)
                        and node.id in ("subprocess", "Popen")):
                    flag(rel, node, node.id)
                elif isinstance(node, ast.Call):
                    name = _name_of(node.func)
                    if name == "SolverJob":
                        if rel not in jobs:
                            jobs.append(rel)
                    elif name in _PROCESS_CALLS:
                        flag(rel, node, name + "()")
    jobs.sort()
    return jobs, bare


def _mesh3d_limit():
    """``(default, passed)``: ``mesh_3d``'s ``timeout_s`` default, and the
    ``timeout_s`` values ``run_model3d`` hands it (read from the source; the
    real run needs gmsh and Elmer)."""
    import inspect

    from emstudio.meshing import gmsh_3d
    default = inspect.signature(gmsh_3d.mesh_3d).parameters["timeout_s"].default
    path = os.path.join(_ROOT, "emstudio", "solvers", "elmer", "runner3d.py")
    with open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    passed = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and _name_of(node.func) == "mesh_3d":
            # By keyword, by position (the 8th) or through **opts.
            passed += [ast.dump(k.value) if k.arg else "**" + ast.dump(k.value)
                       for k in node.keywords if k.arg in ("timeout_s", None)]
            passed += [ast.dump(a) for a in node.args[7:]]
    calls = sum(1 for node in ast.walk(tree) if isinstance(node, ast.Call)
                and _name_of(node.func) == "mesh_3d")
    return (default if calls else None), passed


#: Section 13's stand-in solver (POSIX). It records the folder it was started
#: in, which is what the launch checks read: a run that never started leaves
#: no file, so the check cannot pass by construction.
_REL_STANDIN = "#!/bin/sh\npwd > started_here.txt\nexit 0\n"

#: Section 13's check count, which main() holds it to, so a section skipped
#: or cut short cannot stay green: 19 on Linux and on macOS (both measured,
#: every check runs on both); 15 on Windows, which skips the two launch
#: checks (a stand-in there is an empty .exe), the symlinked-folder one (a
#: symlink needs a privilege there) and the deleted-folder one (Windows will
#: not delete a folder a process is in) — worked out first, then measured
#: on 2026-10-20 (the test VM, python 3.14.3: "recorded all 15").
_REL_CHECKS = 15 if os.name == "nt" else 19


def _rel_exe(rel):
    """A stand-in executable at the RELATIVE path ``rel`` (from the current
    folder); ``rel`` back, with Windows' ``.exe`` added there.

    POSIX: ``_REL_STANDIN``, made executable, so find_backend's ``X_OK`` test
    passes for the reason it would for a real solver. Windows: an empty
    ``.exe`` — every file passes ``X_OK`` there, nothing in this section runs
    it (the version probe is replaced; the launch checks are POSIX-only), and
    the suffix is what find_backend's probe, find_elmergrid's sibling rule
    and shutil.which look for on Windows.
    """
    if os.name == "nt":
        rel += ".exe"
    folder = os.path.dirname(rel)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(rel, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("" if os.name == "nt" else _REL_STANDIN)
    if os.name != "nt":
        os.chmod(rel, 0o755)
    return rel


def _same_text(a, b):
    """Equal as path TEXT: byte for byte on Linux and macOS. On Windows up to
    case (``normcase``) only, because shutil.which there spells the suffix as
    PATHEXT does (``.EXE``) and Windows names are case-blind; ``.`` and
    ``..`` survive normcase, so a tidied path still shows."""
    return (isinstance(a, str) and isinstance(b, str)
            and os.path.normcase(a) == os.path.normcase(b))


def _rel_want(given):
    """The ONE absolute spelling the product must give for the relative
    ``given``: the working folder joined on, nothing tidied (Linux, macOS),
    or ``abspath`` (Windows, which itself collapses ``..`` by text).

    Pinned as TEXT, not only as "names the same file": the review round
    (2026-10-20) showed a canonicalising product (realpath) passing every
    same-file check while moving a symlinked ElmerSolver's ElmerGrid search
    to the link's target ("ElmerGrid not found"), and the first draft's
    textual one (abspath) turning "link/../bin/x" into a missing file.
    """
    if os.name == "nt":
        return os.path.abspath(given)
    return os.path.join(os.getcwd(), given)


def _rel_same(got, given):
    """True when ``got`` is exactly ``_rel_want(given)`` and names the file
    ``given`` (relative, from the current folder) names. ``given`` must
    itself be relative, or a product that returned its input unchanged would
    pass."""
    return (bool(got) and isinstance(got, str) and not os.path.isabs(given)
            and os.path.isabs(got) and _same_text(got, _rel_want(given))
            and os.path.isfile(got) and os.path.samefile(got, given))


def _tidy_differs(path):
    """True when tidying ``path`` by text (normpath) would CHANGE what it
    names: the spelling differs and, on Linux and macOS, the tidied one
    names nothing. Asked of each case built to catch a tidy, so that a case
    which stopped telling the two apart (a link moved, a folder created)
    fails as an instrument rather than passing a tidying product."""
    tidy = os.path.normpath(path)
    return tidy != path and (os.name == "nt" or not os.path.exists(tidy))


def _rel_started_in(path, folder):
    """``(ok, detail)``: ``path`` run through SolverJob with ``cwd=folder``,
    as every runner starts its solver, started and ran IN ``folder``."""
    from emstudio.solvers import base
    os.makedirs(folder)
    try:
        base.SolverJob([path], cwd=folder).run_blocking(timeout=20)
    except base.SolverError as exc:
        return False, "SolverError: {0}".format(exc)
    marker = os.path.join(folder, "started_here.txt")
    if not os.path.isfile(marker):
        return False, "exited without starting the stand-in (no marker)"
    with open(marker, encoding="utf-8") as fh:
        where = fh.read().strip()
    # samefile, not ==: the shell's pwd can print a symlinked spelling of
    # the same folder (macOS /var is /private/var).
    return (os.path.isdir(where) and os.path.samefile(where, folder),
            "ran in {0!r}".format(where))


def _relative_path_checks(wd):
    """Section 13: a solver found by a RELATIVE path is returned ABSOLUTE, so
    it starts from the run's folder; an ABSOLUTE one is returned as spelled.

    ⚠ Until 2026-10-20 find_backend returned a preference, an
    ``EMSTUDIO_<KEY>`` or a relative-PATH hit exactly as given, and every
    runner starts its solver with ``cwd`` = the run's folder, where (Linux,
    macOS) a relative program path is looked up: measured, every generic
    backend "found" by a relative path failed with "could not start
    rel_x/bin/x: [Errno 2]", and so did the real Elmer 3-D and axisymmetric
    pipelines at their ElmerGrid step. Only gmsh_3d made its path absolute
    (12d above).

    Each route find_backend can find a solver by is fed a relative path to a
    stand-in, from a folder of this gate's own (the stand-in for the folder
    FreeCAD was started from): the path preference, ``EMSTUDIO_<KEY>`` for
    every generic backend, a relative PATH entry, a probe folder, and a BARE
    name. Then Elmer's two resolvers (ElmerSolver, here a SYMLINK into a
    folder with no ElmerGrid on Linux and macOS, and ElmerGrid beside it),
    ElmerGrid's PATH fallback (a relative, an absolute and an EMPTY entry)
    and the openEMS interpreter's own variable. Each relative answer must be
    the working folder joined on, as text (``_rel_want``), and name the same
    file; an absolute path must come back byte for byte through the
    variable, the preference, PATH, a probe folder and ElmerGrid's fallback;
    and each route's ``--version`` probe must be handed the path it returns
    (the version Solver Setup shows comes from the file the runs start). On
    Linux and macOS also: a relative path that climbs out of a symlinked
    folder, one given from a working folder that has been deleted (no
    exception), and ElmerGrid and ElmerSolver started through SolverJob from
    another folder, which must run in it. The count is held to
    ``_REL_CHECKS`` by main().

    No solver runs: the version probe is replaced by a recorder, and the
    preference reader by a stub, for the section's duration, and PATH holds
    only an empty folder wherever a check does not set its own. The
    section's cwd, PATH and ``EMSTUDIO_*`` variables are restored
    afterwards, whatever happens; an exception is a FAIL here, never a crash
    of the gate.
    """
    from emstudio.setup import solvers as S
    from emstudio.solvers import base
    from emstudio.solvers.elmer import runner as elmer_runner

    here = os.getcwd()
    saved_env = {k: v for k, v in os.environ.items()
                 if k.startswith("EMSTUDIO_") or k == "PATH"}
    saved = (S._probe_version, S._pref_path, S._managed_dirs,
             S._platform_dirs)
    probed, prefs = [], {}
    nt = os.name == "nt"
    exe_sfx = ".exe" if nt else ""

    def _record_probe(path, version_args):
        probed.append(path)
        return ""

    def _grid():
        """find_elmergrid(), or its SolverError as text: a FAIL of the
        check that asked, never the end of the section."""
        try:
            return elmer_runner.find_elmergrid()
        except base.SolverError as exc:
            return "SolverError: {0}".format(str(exc).splitlines()[0])

    root = os.path.join(wd, "relpaths")
    os.makedirs(root)
    try:
        os.chdir(root)
        # The folder the product completes against, read once it is the
        # current one (macOS: the PHYSICAL /private/var spelling).
        cwd = os.getcwd()
        for k in list(os.environ):
            if k.startswith("EMSTUDIO_"):
                del os.environ[k]
        S._probe_version = _record_probe
        S._pref_path = lambda key: prefs.get(key, "")
        # An EMPTY folder, ABSOLUTE so it means the same after any chdir: no
        # solver installed on this box can answer for a stand-in (this one
        # has a real ElmerGrid in /usr/bin).
        os.makedirs("emptypath")
        no_path = os.path.join(cwd, "emptypath")
        os.environ["PATH"] = no_path

        # 13a. EMSTUDIO_<KEY>, every generic backend (OpenFOAM has its own
        # resolver, a bashrc rather than a program).
        keys = [k for k in S.BACKENDS if k != "openfoam"]
        bad, answers = [], {}
        for key in keys:
            given = _rel_exe(os.path.join(
                "env_" + key, "bin", S.BACKENDS[key].executables[0]))
            os.environ["EMSTUDIO_" + key.upper()] = given
            del probed[:]
            info = S.find_backend(key)
            del os.environ["EMSTUDIO_" + key.upper()]
            answers[key] = (info.path, list(probed))
            if not (_rel_same(info.path, given) and info.source == "env"):
                bad.append("{0}: {1!r} from {2!r} ({3})".format(
                    key, info.path, given, info.source))
        check("relative solver path: EMSTUDIO_<KEY> set to a relative path "
              "comes back ABSOLUTE, naming the same file, for every generic "
              "backend ({0}: {1})".format(len(keys), ", ".join(keys)),
              len(keys) >= 6 and not bad, "; ".join(bad) or "all absolute")
        check("  ...and the --version probe was handed that absolute path "
              "(the version Solver Setup shows comes from the file the runs "
              "start)", len(answers) >= 6 and all(
                  p == [path] and os.path.isabs(path)
                  for path, p in answers.values()),
              repr({k: p for k, (path, p) in answers.items()
                    if p != [path] or not os.path.isabs(path)}))

        # 13b. The path preference (a FreeCAD parameter; no Solver Setup
        # control writes it), read through the stub.
        given = _rel_exe(os.path.join("pref_elmer", "ElmerSolver"))
        prefs["elmer"] = given
        del probed[:]
        info = S.find_backend("elmer")
        prefs.clear()
        check("relative solver path: a relative path PREFERENCE comes back "
              "absolute, and is what the probe ran",
              _rel_same(info.path, given) and info.source == "pref"
              and probed == [info.path], "{0!r} ({1}); probed {2!r}".format(
                  info.path, info.source, probed))

        # 13c. A relative PATH entry: shutil.which answers "pathnec/nec2c".
        given = _rel_exe(os.path.join("pathnec", "nec2c"))
        os.environ["PATH"] = "pathnec"
        del probed[:]
        info = S.find_backend("nec2")
        os.environ["PATH"] = no_path
        check("relative solver path: a hit through a relative PATH entry comes "
              "back absolute, and is what the probe ran",
              _rel_same(info.path, given) and info.source == "path"
              and probed == [info.path], "{0!r} ({1}); probed {2!r}".format(
                  info.path, info.source, probed))

        # 13d. A probe folder given relatively (the managed-install folders
        # follow LOCALAPPDATA). PATH holds the empty folder, and the backend
        # is one whose own extra_dirs do not exist here, so the probe is the
        # route that answers.
        key = next((k for k in keys if not any(
            os.path.isdir(d) for d in S.BACKENDS[k].extra_dirs)), None)
        info, given = None, ""
        if key is not None:
            given = _rel_exe(os.path.join(
                "relprobe", S.BACKENDS[key].executables[0]))
            S._managed_dirs = lambda k: ("relprobe",)
            S._platform_dirs = lambda: ()
            del probed[:]
            info = S.find_backend(key)
            S._managed_dirs, S._platform_dirs = saved[2], saved[3]
        check("relative solver path: a hit in a relative probe folder comes "
              "back absolute, and is what the probe ran (backend {0!r})"
              .format(key), info is not None and _rel_same(info.path, given)
              and info.source == "probe" and probed == [info.path],
              "{0!r} ({1}); probed {2!r}".format(
                  info.path, info.source, probed) if info else
              "no backend without existing extra_dirs to probe with")

        # 13e. A BARE name: find_backend found the file in this folder, but
        # a bare program name is searched for on PATH, never here.
        given = _rel_exe("emstudio-bare-nec2")
        os.environ["EMSTUDIO_NEC2"] = given
        info = S.find_backend("nec2")
        del os.environ["EMSTUDIO_NEC2"]
        check("relative solver path: a BARE name (no folder part) found in "
              "the current folder comes back absolute, not searched for on "
              "PATH at run time", _rel_same(info.path, given)
              and _same_text(os.path.dirname(info.path), cwd),
              repr(info.path))

        # 13f. An absolute path is the user's own spelling and stays it,
        # through EVERY route. The "." segment is there so that a
        # normalising change would show, on every OS.
        name = os.path.basename(_rel_exe(os.path.join("abs_nec2", "nec2c")))
        given = os.path.join(cwd, "abs_nec2", ".", name)
        os.environ["EMSTUDIO_NEC2"] = given
        del probed[:]
        info = S.find_backend("nec2")
        del os.environ["EMSTUDIO_NEC2"]
        check("relative solver path: an ABSOLUTE path comes back byte for "
              "byte (not normalised), and is what the probe ran",
              info.path == given and probed == [given],
              "{0!r} from {1!r}; probed {2!r}".format(info.path, given,
                                                      probed))

        # 13f2. ...through an absolute PATH entry. On Linux and macOS it
        # also climbs out of a SYMLINKED folder: the kernel reads "lnk/.."
        # as the parent of lnk's TARGET (deep/), a textual tidy as this
        # folder, where there is no bin/ (review round: such a tidy kept
        # found=True on a file that does not exist).
        _rel_exe(os.path.join("deep", "bin", "nec2c"))
        if nt:
            entry = os.path.join(cwd, ".", "deep", "bin")
        else:
            os.makedirs(os.path.join("deep", "a"))
            os.symlink(os.path.join(cwd, "deep", "a"), "lnk")
            entry = os.path.join(cwd, ".", "lnk", "..", "bin")
        want = os.path.join(entry, "nec2c" + exe_sfx)
        os.environ["PATH"] = entry
        del probed[:]
        info = S.find_backend("nec2")
        os.environ["PATH"] = no_path
        check("relative solver path: an ABSOLUTE PATH entry's hit comes back "
              "as PATH spells it ('.' and 'link/..' kept), a real file, and "
              "is what the probe ran", _tidy_differs(want)
              and _same_text(info.path, want)
              and info.source == "path" and os.path.isfile(info.path)
              and probed == [info.path], "{0!r}, want {1!r}; probed {2!r}; "
              "a tidy would differ: {3}".format(info.path, want, probed,
                                               _tidy_differs(want)))

        # 13f3. ...through the preference and through a probe folder.
        pref_given = os.path.join(cwd, "abspref", ".", os.path.basename(
            _rel_exe(os.path.join("abspref", "ElmerSolver"))))
        prefs["elmer"] = pref_given
        del probed[:]
        pinfo = S.find_backend("elmer")
        prefs.clear()
        pref_probed, probe_res = list(probed), None
        if key is not None:
            pname = os.path.basename(_rel_exe(os.path.join(
                "absprobe", S.BACKENDS[key].executables[0])))
            pdir = os.path.join(cwd, "absprobe", ".")
            S._managed_dirs = lambda k: (pdir,)
            S._platform_dirs = lambda: ()
            del probed[:]
            info = S.find_backend(key)
            S._managed_dirs, S._platform_dirs = saved[2], saved[3]
            probe_res = (info.path, info.source, os.path.join(pdir, pname),
                         list(probed))
        check("relative solver path: an ABSOLUTE path preference and an "
              "absolute probe folder's hit come back byte for byte, and are "
              "what the probe ran", pinfo.path == pref_given
              and pinfo.source == "pref" and pref_probed == [pref_given]
              and probe_res is not None and probe_res[0] == probe_res[2]
              and probe_res[1] == "probe" and probe_res[3] == [probe_res[2]],
              "pref {0!r} from {1!r} ({2}); probe {3!r}".format(
                  pinfo.path, pref_given, pinfo.source, probe_res))

        # 13g. Elmer's own resolvers. On Linux and macOS ElmerSolver is a
        # SYMLINK into an install folder that has NO ElmerGrid, which sits
        # only beside the link: a canonicalising product (realpath) names
        # the link's target and then finds no ElmerGrid at all (review
        # round). (Windows: plain files; a symlink needs a privilege.)
        if nt:
            solver = _rel_exe(os.path.join("elm", "ElmerSolver"))
        else:
            target = _rel_exe(os.path.join("inst", "bin", "ElmerSolver"))
            os.makedirs("elm")
            solver = os.path.join("elm", "ElmerSolver")
            os.symlink(os.path.join(cwd, target), solver)
        grid = _rel_exe(os.path.join("elm", "ElmerGrid"))
        os.environ["EMSTUDIO_ELMER"] = solver
        try:
            es = elmer_runner._resolve_elmersolver()
        except base.SolverError as exc:
            es = "SolverError: {0}".format(str(exc).splitlines()[0])
        eg = _grid()
        check("relative solver path: Elmer's _resolve_elmersolver() is "
              "absolute for a relative EMSTUDIO_ELMER (the link itself, not "
              "its target)", _rel_same(es, solver), repr(es))
        check("relative solver path: find_elmergrid() is absolute (ElmerGrid "
              "beside a relatively-found ElmerSolver, as found)",
              _rel_same(eg, grid), repr(eg))

        # 13h. find_elmergrid's own PATH fallback: no ElmerGrid beside the
        # (absolute) ElmerSolver; one in a relative PATH entry...
        only = _rel_exe(os.path.join("solveronly", "ElmerSolver"))
        os.environ["EMSTUDIO_ELMER"] = os.path.join(cwd, only)
        fallback = _rel_exe(os.path.join("pathrel", "ElmerGrid"))
        os.environ["PATH"] = "pathrel"
        egw = _grid()
        os.environ["PATH"] = no_path
        check("relative solver path: find_elmergrid()'s PATH fallback "
              "(shutil.which) is absolute for a relative PATH entry",
              _rel_same(egw, fallback), repr(egw))

        # 13h2. ...in an ABSOLUTE entry, kept as PATH spells it (13f2's
        # symlinked climb on Linux and macOS)...
        _rel_exe(os.path.join("deep", "gbin", "ElmerGrid"))
        gentry = os.path.join(cwd, ".", "deep", "gbin") if nt else \
            os.path.join(cwd, ".", "lnk", "..", "gbin")
        gwant = os.path.join(gentry, "ElmerGrid" + exe_sfx)
        os.environ["PATH"] = gentry
        ega = _grid()
        os.environ["PATH"] = no_path
        check("relative solver path: find_elmergrid()'s PATH fallback keeps "
              "an ABSOLUTE entry's answer as PATH spells it ('.' and "
              "'link/..' kept), a real file", _tidy_differs(gwant)
              and _same_text(ega, gwant) and os.path.isfile(ega),
              "{0!r}, want {1!r}; a tidy would differ: {2}".format(
                  ega, gwant, _tidy_differs(gwant)))

        # 13h3. ...and through an EMPTY entry (a leading or trailing ":" in
        # PATH means "here"): shutil.which answers the BARE name
        # "ElmerGrid", which must be completed like any other (a "folder
        # part only" rule, gmsh_3d's, would leave it bare and the run would
        # search PATH for it). Last of the three: on Windows which() looks
        # in the working folder first, and this file is there.
        bare = _rel_exe("ElmerGrid")
        os.environ["PATH"] = os.pathsep + no_path
        egb = _grid()
        os.environ["PATH"] = no_path
        check("relative solver path: find_elmergrid()'s PATH fallback "
              "completes a BARE answer (an empty PATH entry) to this folder",
              _rel_same(egb, bare)
              and _same_text(os.path.dirname(egb), cwd), repr(egb))

        # 13i. The openEMS interpreter's own variable: the openEMS runner
        # starts it in the run's folder too.
        py_given = os.path.join("ompy", "python")
        os.makedirs("ompy")
        open(py_given, "w").close()
        os.environ["EMSTUDIO_OPENEMS_PYTHON"] = py_given
        omp = S.find_openems_python()
        del os.environ["EMSTUDIO_OPENEMS_PYTHON"]
        check("relative solver path: a relative EMSTUDIO_OPENEMS_PYTHON "
              "comes back absolute", _rel_same(omp, py_given), repr(omp))

        if not nt:
            # 13k. A RELATIVE path that climbs out of a symlinked folder:
            # "klink/../bin/nec2c" with klink -> kreal/a/b is
            # kreal/a/bin/nec2c to the kernel (and to find_backend's check);
            # abspath's textual tidy gives <here>/bin/nec2c, which does not
            # exist (the first draft did that; measured with nec2c).
            os.makedirs(os.path.join("kreal", "a", "b"))
            _rel_exe(os.path.join("kreal", "a", "bin", "nec2c"))
            os.symlink(os.path.join(cwd, "kreal", "a", "b"), "klink")
            kgiven = os.path.join("klink", "..", "bin", "nec2c")
            os.environ["EMSTUDIO_NEC2"] = kgiven
            del probed[:]
            info = S.find_backend("nec2")
            del os.environ["EMSTUDIO_NEC2"]
            ktidy = _tidy_differs(os.path.join(cwd, kgiven))
            check("relative solver path: a relative path that climbs out of "
                  "a SYMLINKED folder ('link/../bin/nec2c') is joined, not "
                  "tidied: a real file, and what the probe ran",
                  ktidy and _rel_same(info.path, kgiven)
                  and info.source == "env" and probed == [info.path],
                  "{0!r}; probed {1!r}; a tidy would differ: {2}".format(
                      info.path, probed, ktidy))

            # 13l. The working folder DELETED (FreeCAD started from a folder
            # removed since): getcwd() raises there, yet "../bin/nec2c"
            # still resolves (Linux and macOS, both measured), so
            # find_backend's check passes. Completing it must not raise —
            # Solver Setup would show that error in place of every solver —
            # and the path comes back as given. ``seen`` proves the case
            # really reached the completion (an instrument check).
            _rel_exe(os.path.join("dc", "bin", "nec2c"))
            os.makedirs(os.path.join("dc", "gone"))
            os.chdir(os.path.join("dc", "gone"))
            os.rmdir(os.path.join(cwd, "dc", "gone"))
            dgiven = os.path.join("..", "bin", "nec2c")
            seen = os.path.isfile(dgiven)
            os.environ["EMSTUDIO_NEC2"] = dgiven
            try:
                info, err = S.find_backend("nec2"), None
            except Exception as exc:                       # noqa: BLE001
                info, err = None, "{0}: {1}".format(type(exc).__name__, exc)
            finally:
                os.chdir(cwd)
                del os.environ["EMSTUDIO_NEC2"]
            check("relative solver path: from a DELETED working folder, "
                  "'../bin/nec2c' is still found, returned as given, and "
                  "raises nothing", seen and err is None and info is not None
                  and info.path == dgiven and info.source == "env",
                  "file visible {0}; {1}".format(
                      seen, err or "{0!r} ({1})".format(info.path,
                                                        info.source)))

            # 13j. The consequence: ElmerGrid and ElmerSolver found that way
            # (13g) started from ANOTHER folder, as the pipelines start them.
            os.environ["PATH"] = saved_env.get("PATH", "")
            for name, path in (("ElmerGrid", eg), ("ElmerSolver", es)):
                ok, detail = _rel_started_in(
                    path, os.path.join(root, "run_" + name))
                check("relative solver path: {0} found that way STARTS from "
                      "the run's folder, through SolverJob(cwd=...) as both "
                      "Elmer pipelines run it".format(name), ok, detail)
        else:
            print("  ....  relative solver path: the symlinked-folder, "
                  "deleted-folder and two launch checks are POSIX-only "
                  "(skipped on Windows, by design)")
    except Exception as exc:                               # noqa: BLE001
        import traceback
        traceback.print_exc()
        check("relative solver path: section 13 ran to its end", False,
              "{0}: {1}".format(type(exc).__name__, exc))
    finally:
        os.chdir(here)
        (S._probe_version, S._pref_path, S._managed_dirs,
         S._platform_dirs) = saved
        for k in list(os.environ):
            if k.startswith("EMSTUDIO_") and k not in saved_env:
                del os.environ[k]
        os.environ.update(saved_env)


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
        sys.stderr.write("solver-timeout SKIPPED — the gate did not run on "
                         "this box and proved nothing\n")
        raise SystemExit(_SKIP_RC)
    if rc != 0:
        sys.stderr.write("solver-timeout validation failed\n")
        raise SystemExit("solver-timeout validation failed")
    sys.exit(0)
