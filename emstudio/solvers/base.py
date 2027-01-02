# SPDX-License-Identifier: LGPL-2.1-or-later
"""Common solver-run machinery.

``SolverJob`` wraps one external solver process: it launches the command in a working
directory, streams stdout/stderr lines to a callback (Report view, log file, test
capture), supports abort, and reports the exit code. Backends build on it with a
functional pipeline mirroring FEM's Machine states:

    workdir = make_workdir(...)
    write_inputs(analysis, solver, workdir)     # Prepare  (backend writer)
    job = SolverJob(cmd, cwd=workdir, ...)      # Solve
    rc = job.run_blocking()
    result = read_results(workdir)              # Results  (backend reader)

The GUI runs the same pipeline on a worker thread (``ui/run_gui.py``) inside a
``CancelScope``, which is how its Cancel button reaches whichever SolverJob that
pipeline happens to be running; tests call it blocking. Qt-free by design.
"""

from __future__ import annotations

import contextlib
import os
import queue
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

from emstudio import procutil


class SolverError(RuntimeError):
    """Raised when a solver run fails; message carries the tail of its output."""


def make_workdir(prefix, base=None):
    """Create (or wipe-and-recreate) a working directory for a solver run."""
    if base:
        path = os.path.abspath(base)
        if os.path.isdir(path):
            shutil.rmtree(path, ignore_errors=True)
        os.makedirs(path, exist_ok=True)
        return path
    return tempfile.mkdtemp(prefix=prefix)


def nec2_argv(exe, deck, out):
    """argv for one nec2c run, using BASENAMES — pass ``cwd=dirname(deck)``.

    nec2c has a fixed-size input-filename buffer and aborts with
    ``nec2c: Input file name too long - aborting`` (exit 255) past it. Absolute
    paths used to be passed here, which fit on Linux (`/tmp/emstudio_nec2_xxxx/
    case.nec`, ~36 chars) and did NOT on macOS, where tempfile yields
    `/var/folders/9k/8lz3v_hd6yq5h4y7_4x2f3rw0000gn/T/...` and the same deck is
    ~80 chars. Reported from macOS 26.5 on 2026-08-02, after the reporter had
    built nec2c himself — the run got all the way to the solver and died there.

    Every caller already sets ``cwd`` to the deck's directory, so the basename
    is sufficient and is what Elmer, FastHenry and Palace were already doing.
    """
    d_dir, d_name = os.path.split(os.path.abspath(deck))
    o_dir, o_name = os.path.split(os.path.abspath(out))
    if d_dir != o_dir:
        raise ValueError(
            "nec2 deck and output must share a directory (cwd is set to it): "
            "%r vs %r" % (d_dir, o_dir))
    return [exe, "-i", d_name, "-o", o_name]


#: The nec2++ BUILDS whose intersection test EMStudio has MEASURED and
#: transcribed (``writer.nec2pp_card_intersections``), by the SHA-256 of the
#: executable — only these get nec2++'s refusal before the run.
#:
#: WHY BY HASH, NOT BY NAME OR VERSION (review, 2026-10-20): upstream necpp
#: REPLACED that test on 2026-08-06, after tag v2.3.4, with a segment-level
#: one ("SEGMENT #n ... MIDPOINT LIES WITHIN SEGMENT #m") that joins segments
#: meeting at a node — a T on a segment boundary runs there, and most
#: crossings do — and master still calls itself 2.3.4 (its CMakeLists
#: VERSION; ``-v`` prints "nec2++ 2.3.4 [<the day it was configured>]"). And
#: EMStudio's own manual-build hints (the macOS one, Windows' manual
#: alternative) clone master. Judged by its name, such a build would have
#: models refused that it RUNS, quoting a message it never prints — the one
#: thing this refusal must not do. The executable's hash names the build
#: exactly: it embeds that configure date, so every rebuild changes it, and
#: the libnecpp.dll the test lives in comes out of the same sha256-pinned zip
#: (``setup/solvers.py`` WIN_INSTALL_PLANS["nec2"]; the provenance row in
#: ``tests/smoke.py`` _NEC2PP_BUILDS records this very exe hash, and
#: nec2_connection_check fails if the shipped build is not listed here).
#: A new build is ADDED here only after its verdicts are measured.
NEC2PP_MEASURED_BUILDS = {
    "dbac0e6814871a6c8dddcd3ceddbfa71421663b1bb5b809f5a7f44d2cd3de1c4":
        "nec2++ 2.3.4, EMStudio's one-click Windows build (release "
        "nec2pp-2.3.4-win64; upstream tag v2.3.4, commit 46f7fbd)",
}

#: What :func:`nec2_engine` calls any OTHER nec2++ — one built from source, a
#: distro package, a later release. Held to nec2c's connection rule alone,
#: like nec2c: if it refuses the model itself, its own message arrives with
#: the junction notes appended (``runner.with_junction_notes``).
NEC2PP_UNMEASURED = "nec2++ (a build EMStudio has not measured)"

# (realpath, size, mtime_ns) -> sha256: Run Solver names the engine up to
# three times per run (preflight, runner, pattern pass); a ~0.2 MB executable
# is hashed once per change of the file, not each time.
_SHA_CACHE = {}


def _exe_sha256(exe):
    """Hex SHA-256 of the file ``exe`` (a symlink's target), or "" when it
    cannot be read — a path that names nothing on this host (a Windows path
    read on Linux), a permission error. Never raises."""
    import hashlib

    try:
        real = os.path.realpath(exe)
        st = os.stat(real)
        key = (real, st.st_size, st.st_mtime_ns)
        if key not in _SHA_CACHE:
            h = hashlib.sha256()
            with open(real, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            _SHA_CACHE[key] = h.hexdigest()
        return _SHA_CACHE[key]
    except (OSError, ValueError):
        return ""


def nec2_engine(exe, version=""):
    """Which NEC-2 engine a resolved binary is, for the rules its deck is
    judged by: ``"nec2++"`` — a nec2++ build in :data:`NEC2PP_MEASURED_BUILDS`
    (by the file's SHA-256, whatever it is called), whose intersection
    refusal ``writer.check_connections`` reproduces before the run, in the
    user's names; :data:`NEC2PP_UNMEASURED` — any other binary that calls
    itself nec2++; ``"nec2c"`` — anything else (nec2c, a ``nec2`` on PATH);
    ``""`` when nothing was resolved. The last two, and an unmeasured nec2++,
    are held to nec2c's connection rule alone.

    Called itself nec2++: by the binary's NAME (``nec2++`` / ``nec2++.exe``)
    on the path as given and on the file a symlink resolves to, or by the
    version line it printed (``nec2++ 2.3.4 [date] compiler: ...`` from
    ``nec2++ -v``; nec2c prints ``nec2c 1.3.1``)."""
    if not exe:
        return ""
    if _exe_sha256(exe) in NEC2PP_MEASURED_BUILDS:
        return "nec2++"
    # Split on BOTH separators: a Windows path handed over as text (a pref,
    # an EMSTUDIO_NEC2 value) is still read right on any host.
    names = [exe]
    try:
        names.append(os.path.realpath(exe))
    except (OSError, ValueError):
        pass
    for path in names:
        name = path.replace("\\", "/").rsplit("/", 1)[-1]
        stem = name.lower()
        if stem.endswith(".exe"):
            stem = stem[:-4]
        if stem.startswith("nec2++"):
            return NEC2PP_UNMEASURED
    if (version or "").strip().lower().startswith("nec2++"):
        return NEC2PP_UNMEASURED
    return "nec2c"


#: Wall-time limit for ONE nec2c / nec2++ run, used by every NEC-2 call site.
#: ⚠ Until 2026-10-18 no NEC-2 limit could fire at all — the deadline was only
#: checked when the solver printed a line, and NEC-2 prints none (see
#: SolverJob.run_blocking) — so the 300/600/1200 s figures the call sites
#: carried had never been enforced, and making them real would have killed
#: sweeps that complete today. MEASURED on nec2c 1.3.1 (home box), one
#: frequency: 500 segments 0.09 s, 1000 0.62 s, 2000 6.0 s — cubic, so a
#: 201-point sweep at 2000 segments is ~20 min here and longer on a laptop.
#: 4 h (openEMS's figure) cuts nothing a user would wait for and still ends a
#: silent hang. It does NOT save memory from nec2c's near-miss-junction hang,
#: which grew ~450 MB/s here — refusing that geometry before the run does.
#: AJ's call, 2026-10-18.
#: ⚠ Since 1.18.0 this is the USER'S solver limit (SOLVE_LIMIT below, 24 h
#: unless changed in Solver Setup), not the fixed 4 h this comment argues
#: for: a legitimate 4.3 h openEMS run was stopped at 4 h and lost (patch at
#: Mesh Resolution 300, 2026-12-29), and the owner's ruling is one limit for
#: every solver, changeable, 24 h by default. The name stays because every
#: NEC-2 call site passes it (solver_timeout holds them to that).
#: (Defined after SOLVE_LIMIT, below.)


class _SolveLimit(object):
    """The value to pass as ``run_blocking(timeout=...)`` for a SOLVE: "as
    long as the user allows". Resolved when the run starts, so a limit
    changed in Solver Setup applies to the next run without a restart."""

    def __repr__(self):
        return "SOLVE_LIMIT"


SOLVE_LIMIT = _SolveLimit()
NEC2_TIMEOUT_S = SOLVE_LIMIT

#: Hours a solver may run before it is stopped, when the user set nothing.
#: 24: longer than any solve measured here (the longest, 4.3 h), so nothing a
#: user is waiting for is cut, and a run that hangs silently overnight is
#: still ended by morning. Cancel stops a run at any time regardless.
SOLVE_LIMIT_DEFAULT_H = 24.0
#: The preference (a string of hours; "0" = never stop) and the environment
#: variable that outranks it (a gate or a batch script sets that one).
SOLVE_LIMIT_PREF = "SolverTimeLimitHours"
SOLVE_LIMIT_ENV = "EMSTUDIO_SOLVER_LIMIT_H"
#: The largest limit accepted: 10,000 h is over a year, i.e. "never" typed
#: as a number; beyond it a typo (24000000) is more likely than a wish.
SOLVE_LIMIT_MAX_H = 10000.0


def _limit_hours(text):
    """``text`` as hours, or None when it is not a usable figure."""
    try:
        h = float(str(text).strip())
    except (TypeError, ValueError):
        return None
    if h != h or h < 0 or h > SOLVE_LIMIT_MAX_H:
        return None
    return h


def solve_limit_hours():
    """The solver limit in hours: the environment, else the saved
    preference, else 24. ``0.0`` means never stop. ⚠ An unreadable value is
    the DEFAULT, never "no limit": a typo must not remove the safety."""
    h = _limit_hours(os.environ.get(SOLVE_LIMIT_ENV, ""))
    if h is not None:
        return h
    try:
        from emstudio.setup import solvers as _setup

        h = _limit_hours(_setup.params().GetString(SOLVE_LIMIT_PREF, ""))
    except Exception:                                       # noqa: BLE001
        h = None
    return SOLVE_LIMIT_DEFAULT_H if h is None else h


def set_solve_limit_hours(hours):
    """Save the solver limit (Solver Setup's box). Raises ValueError for a
    figure outside 0..SOLVE_LIMIT_MAX_H."""
    h = _limit_hours(hours)
    if h is None:
        raise ValueError("the solver time limit must be 0 (never) to "
                         "{0:.0f} hours".format(SOLVE_LIMIT_MAX_H))
    from emstudio.setup import solvers as _setup

    _setup.params().SetString(SOLVE_LIMIT_PREF, "{0:g}".format(h))
    return h


def solve_timeout_s():
    """The solver limit in seconds for run_blocking, or None for no limit."""
    h = solve_limit_hours()
    return (h * 3600.0) if h > 0 else None


#: Variables a FreeCAD host exports for ITS OWN embedded interpreter. A child
#: that is a DIFFERENT python (the openEMS venv) must not inherit them.
#: ⛳ MEASURED 2026-10-17: the 1.1.4 AppImage's AppRun exports
#: ``PYTHONHOME=$APPDIR/usr`` for GUI and --console alike (and FreeCAD leaves
#: ``PYTHONPATH=''``), and the openEMS venv python launched under it died
#: before the deck's first line with "No module named encodings" — it went
#: looking for its standard library inside the AppImage mount. That AppRun
#: has its LD_LIBRARY_PATH export COMMENTED OUT and FreeCAD 1.1.4 on macOS
#: sets none of the three, so LD_LIBRARY_PATH is filtered rather than
#: dropped: only entries inside an AppImage mount ($APPDIR) go, because a
#: user's own entry may be exactly what lets their openEMS build load.
_HOST_PYTHON_HOME = "PYTHONHOME"


def _under(path, roots):
    p = os.path.normcase(os.path.abspath(path))
    for r in roots:
        r = os.path.normcase(os.path.abspath(r))
        if p == r or p.startswith(r.rstrip(os.sep) + os.sep):
            return True
    return False


def foreign_python_env(environ):
    """``environ`` made safe for a python that is NOT FreeCAD's own.

    * ``PYTHONHOME`` is dropped: it names the HOST's standard library, and a
      venv given another interpreter's stdlib cannot even import ``encodings``.
    * ``PYTHONPATH`` keeps the user's own entries and drops only empty ones and
      those inside the host (the AppImage mount, the host's PYTHONHOME) — a
      user who points PYTHONPATH at a hand-built openEMS module keeps it.
    * ``LD_LIBRARY_PATH`` loses only entries inside an AppImage mount.

    Pure: takes and returns a mapping, so a gate can test it without spawning.
    """
    env = dict(environ)
    host_home = env.pop(_HOST_PYTHON_HOME, None)
    appdir = env.get("APPDIR") or ""
    py_roots = [r for r in (appdir, host_home) if r]

    def _filtered(name, roots):
        raw = env.get(name)
        if raw is None:
            return
        keep = [p for p in raw.split(os.pathsep)
                if p and not (roots and _under(p, roots))]
        if keep:
            env[name] = os.pathsep.join(keep)
        else:
            del env[name]

    _filtered("PYTHONPATH", py_roots)
    _filtered("LD_LIBRARY_PATH", [appdir] if appdir else [])
    return env


#: Protocol lines an EMStudio-generated deck prints, kept OUTSIDE the rolling
#: tail because the lines that matter most scroll out of it first: the
#: preflight prints its grid line BEFORE openEMS builds the polyhedra, and a
#: real model then prints hundreds of "Trying reverse order" warnings (466 on
#: the forum J-pole) before the crash the grid line explains.
REFUSED_PREFIX = "EMStudio: REFUSED"
GRID_PREFIX = "EMStudio: FDTD grid"

#: Plain words for the signals a solver dies of. A FACT about how the process
#: ended, never a diagnosis: the same over-limit openEMS grid ends -11, -6, -9
#: or exit 1 depending on OS, memory caps and openEMS version, so the cause is
#: told by the numbers the deck printed (GRID_PREFIX), not by this table.
_SIGNAL_WORDS = {
    "SIGSEGV": "segmentation fault in the solver",
    "SIGABRT": "the solver aborted itself",
    "SIGKILL": "the solver was killed from outside, e.g. by the system",
    "SIGBUS": "bus error in the solver",
    "SIGILL": "illegal instruction in the solver",
    "SIGFPE": "arithmetic fault in the solver",
    "SIGTERM": "the solver was asked to terminate",
}

#: Windows has no signals: a crashed process exits with an NTSTATUS, which
#: Python reports as a large POSITIVE code (0xC0000005 -> 3221225477).
_NTSTATUS_WORDS = {
    0xC0000005: "STATUS_ACCESS_VIOLATION: the solver crashed",
    0xC00000FD: "STATUS_STACK_OVERFLOW: the solver crashed",
    0xC0000409: "STATUS_STACK_BUFFER_OVERRUN / fail-fast: the solver aborted",
    0xC0000017: "STATUS_NO_MEMORY: the solver ran out of memory",
}


def describe_exit(returncode):
    """' (SIGSEGV: segmentation fault in the solver)' or '' — for a headline."""
    try:
        rc = int(returncode)
    except (TypeError, ValueError):
        return ""
    if rc < 0:
        import signal
        try:
            name = signal.Signals(-rc).name
        except (ValueError, AttributeError):
            return " (killed by signal {0})".format(-rc)
        words = _SIGNAL_WORDS.get(name)
        return " ({0}: {1})".format(name, words) if words else " ({0})".format(name)
    words = _NTSTATUS_WORDS.get(rc & 0xFFFFFFFF) if rc > 0xFFFF else None
    return " (0x{0:08X} {1})".format(rc & 0xFFFFFFFF, words) if words else ""


#: How often ``run_blocking``'s thread wakes while the solver is SILENT, to
#: look at the clock and the abort flag. A quarter second is invisible next
#: to any solve and costs nothing (a blocked queue read, not a spin).
_POLL_S = 0.25

#: Seconds a stopped solver — and every process below it — gets to exit
#: after SIGTERM before SIGKILL (Linux and macOS). A solver may trap or
#: ignore SIGTERM (nec2c traps it, prints "termination request received" and
#: exits 15 — measured mid-hang, 2026-10-18 — but nothing obliges the next
#: one to). Windows has no such step: TerminateProcess is already final.
_KILL_GRACE_S = 5.0

#: How often a stop re-reads the process table while it waits out the grace
#: for the solver's whole tree. Reading it cost 43 ms for 1,856 processes
#: from Linux's /proc and 13 ms for 724 from macOS's ``ps`` (2026-10-19),
#: and it is paid only while a stopped run winds down.
_TREE_POLL_S = 0.1

#: Seconds the output may stay open after the solver process has EXITED. A
#: child it started can inherit stdout and hold it open long after (review,
#: 2026-10-19); without this the run waited for that child, then reported a
#: solver that had exited 0 as "timed out and was stopped". The solver's own
#: last lines arrive well inside this.
_DRAIN_S = 2.0

#: Lines of the solver's own report file quoted in a failure message.
_REPORT_TAIL_LINES = 10

_EOF = object()


class _ReadFailure:
    """An exception raised while READING the solver's output, carried across
    to the thread that reports it (the reader thread cannot raise to it)."""

    def __init__(self, exc):
        self.exc = exc


def _pump(stream, sink, stop):
    """Reader thread: every output line into ``sink``, then ``_EOF``.

    It only moves lines. Everything that interprets them (the tail, the
    protocol lines, the caller's callback) stays on the thread that called
    ``run_blocking`` — the openEMS deck watch aborts its own job from inside
    the callback, and every callback was written for that thread.

    ``stop`` is set when run_blocking has returned: the next line ends the
    thread. ⚠ Without it, a child that outlived a stopped solver and kept the
    pipe open was read into a queue nobody read any more — 6.07 million lines
    in 6 s, measured by the review — growing FreeCAD's memory until it exited.
    """
    try:
        for line in stream:
            if stop.is_set():
                break
            sink.put(line)
    except BaseException as exc:                           # noqa: BLE001
        # A solver printing bytes the locale cannot decode raised out of
        # run_blocking before this thread existed; it still does (re-raised
        # there), rather than dying here and leaving the caller waiting.
        sink.put(_ReadFailure(exc))
    finally:
        sink.put(_EOF)


# ---------------------------------------------------------------------------
# The solver's process TREE (Linux and macOS; Windows uses taskkill /T).
#
# ⚠ WHY a walk by parent id, and not a process group or session (measured
# 2026-10-19, build-logs/solver-tree-kill-2026-10-19/):
# * Open MPI puts EVERY RANK IN ITS OWN PROCESS GROUP (4.1.6 on Linux,
#   5.0.9 on macOS), so a group kill reaches Palace's bash wrapper and
#   mpirun but not one rank. The ranks then die only if mpirun survives long
#   enough to kill them itself (~1 s on Linux); a SIGKILL in that second —
#   "terminate the group, wait for the leader, kill the group", where the
#   leader is a bash that dies at once — left both ranks running, 3/3.
# * Starting the solver in a session of its own would let a session kill
#   catch them, but FreeCAD dies OUTRIGHT on Ctrl-C, on
#   `timeout`'s SIGTERM and on a closed terminal, running no Python at all
#   (measured: freecadcmd 0.21.2 and the 1.1.4 AppImage's --console).
#   Today those signals reach the solver too, because it shares FreeCAD's
#   group; in a session of its own it would run on. AJ chose the walk, which
#   leaves the launch exactly as it was (2026-10-19).
# The walk's limit: it finds a process only through a parent still running
# when the table is read. One whose parent exits first — before the stop, or
# during it (a launcher that forks during a table read and then dies of the
# SIGTERM: reproduced by the review round with a fork timed into the ~40 ms
# /proc read; 0 of 28 real bash -> mpirun trees) — is re-parented to
# init/launchd and missed. Freezing the tree with SIGSTOP while reading it
# would close that window but leave a frozen tree behind if a stop were ever
# interrupted half-way; not done (2026-10-19).
# ---------------------------------------------------------------------------

def _parse_proc_stat(raw):
    """``(ppid, alive, start)`` from one /proc/<pid>/stat line, or None.

    ``alive`` is False for a zombie (exited, not yet reaped by its parent).
    ``start`` is the kernel's start time in clock ticks: a pid later seen
    with ANOTHER start time is a different process that was handed a
    recycled pid, and ``_still_alive`` never counts it as one of ours.
    Field 2 is the command name in parentheses, and the name may hold spaces
    and ")" itself: split after the LAST ")". What follows is field 3
    (state) onwards, so field N is index N - 3.
    """
    fields = raw.rsplit(")", 1)[-1].split()
    try:
        return int(fields[1]), fields[0] not in ("Z", "X"), fields[19]
    except (IndexError, ValueError):
        return None


def _proc_table_linux():
    """``{pid: (ppid, alive, start)}`` read from /proc, or None.

    /proc rather than ``ps``: it is there in every Linux FreeCAD runs on,
    sandboxed builds included, where a ``ps`` binary may not be — and only
    it gives the start time the recycled-pid guard needs.
    """
    try:
        names = os.listdir("/proc")
    except OSError:
        return None
    table = {}
    for name in names:
        if not name.isdigit():
            continue
        try:
            with open("/proc/" + name + "/stat", "rb") as fh:
                row = _parse_proc_stat(fh.read().decode("ascii", "replace"))
        except OSError:
            continue                        # it exited while we looked
        if row is not None:
            table[int(name)] = row
    return table or None


def _parse_ps(out):
    """``{pid: (ppid, alive, None)}`` from ``ps -A -o pid=,ppid=,stat=``.

    ``start`` is None: BSD ``ps`` gives start times to the second only, so a
    pid's identity rests on the pid alone over the few seconds of a stop
    (macOS hands out pids in sequence, so one is not reused that fast).
    A STAT beginning "Z" is a zombie.
    """
    table = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        try:
            table[int(parts[0])] = (int(parts[1]),
                                    not parts[2].startswith("Z"), None)
        except ValueError:
            continue
    return table


def _proc_table_ps():
    """The same table from ``ps`` (macOS, and any other POSIX), or None."""
    try:
        out = subprocess.run(
            ["ps", "-A", "-o", "pid=,ppid=,stat="], capture_output=True,
            text=True, timeout=10,
            creationflags=procutil.CREATE_NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return _parse_ps(out) or None


def _process_table():
    """Every process, as ``{pid: (ppid, alive, start)}``; None if unreadable.

    Linux reads /proc (falling back to ``ps`` if it cannot); macOS — whose
    ``os.name`` is "posix" too — has no /proc and asks ``ps``. Windows never
    gets here: ``taskkill /T`` walks its tree (see ``SolverJob._stop``).
    """
    if sys.platform.startswith("linux"):
        table = _proc_table_linux()
        if table is not None:
            return table
    return _proc_table_ps()


def _descendants(table, roots):
    """Every pid in ``table`` below any of ``roots``, parents first."""
    children = {}
    for pid, row in table.items():
        children.setdefault(row[0], []).append(pid)
    out, todo, seen = [], list(roots), set(roots)
    while todo:
        for kid in sorted(children.get(todo.pop(0), ())):
            if kid not in seen:
                seen.add(kid)
                out.append(kid)
                todo.append(kid)
    return out


def _still_alive(members, table):
    """The pids of ``members`` (``(pid, start)`` pairs) still running.

    A zombie has already exited, and a pid whose start time changed belongs
    to a different process now — neither is ours to wait for or to kill.
    """
    out = []
    for pid, start in members:
        row = table.get(pid)
        if row is not None and row[1] and (start is None or row[2] == start):
            out.append(pid)
    return out


def _signal_pid(pid, sig):
    try:
        os.kill(pid, sig)
    except OSError:
        pass                                # exited since the table was read


def _taskkill_exe():
    """taskkill.exe by full path. A bare name is searched for in FreeCAD's
    own folder and the current directory BEFORE System32 (CreateProcess's
    order), so a stray taskkill.exe there would run instead."""
    root = os.environ.get("SystemRoot") or os.environ.get("windir")
    if root:
        path = os.path.join(root, "System32", "taskkill.exe")
        if os.path.isfile(path):
            return path
    return "taskkill"


class CancelScope:
    """Lets a GUI stop whatever SolverJob its worker thread is running.

    ⚠ WHY: the Run Solver dialog's Cancel called ``state.abort_cb``, and
    from the first commit (v0.3.0) to 2026-10-18 NOTHING ever set it — Cancel
    closed the dialog and printed "canceled by user" while the solver ran on,
    although the confirm dialog says "Cancel stops it" and USER_MANUAL §6q
    says Cancel works. The jobs are created deep inside two dozen backend
    runners whose signatures carry no handle to them, so the GUI cannot
    reach a job directly. Instead the worker runs inside a scope
    (``with cancel_scope(scope):``) and every SolverJob started on that
    thread registers with it while it runs.

    ``cancel()`` aborts every registered job AND marks the scope, so the
    pipeline's NEXT job (NEC-2's pattern pass after its sweep, the next
    frequency of a pooled Elmer/FastHenry sweep) refuses to start instead of
    launching after the user said stop.

    A worker that hands jobs to a thread pool must wrap the callable in
    ``carry_cancel_scope`` — a scope is per THREAD (thread-local, so it dies
    with its thread and never leaks to a later run reusing the thread id).
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._jobs = set()
        self.cancelled = False

    def cancel(self):
        """Abort every running job in this scope and refuse any new one."""
        with self._lock:
            self.cancelled = True
            jobs = list(self._jobs)
        for job in jobs:
            try:
                job.abort()
            except Exception:                              # noqa: BLE001
                # abort() only sets a flag today, but one job failing to
                # take it must never spare the others.
                pass
        return len(jobs)

    def _attach(self, job):
        """Register a started job; False when the scope is already cancelled
        (the caller then aborts it — a cancel that raced its launch)."""
        with self._lock:
            if self.cancelled:
                return False
            self._jobs.add(job)
            return True

    def _detach(self, job):
        with self._lock:
            self._jobs.discard(job)


_SCOPE = threading.local()


def current_cancel_scope():
    """The CancelScope this thread runs under, or None."""
    return getattr(_SCOPE, "scope", None)


@contextlib.contextmanager
def cancel_scope(scope):
    """Run the body with ``scope`` as this thread's CancelScope."""
    prev = getattr(_SCOPE, "scope", None)
    _SCOPE.scope = scope
    try:
        yield scope
    finally:
        _SCOPE.scope = prev


def carry_cancel_scope(fn):
    """``fn`` wrapped to run under the CALLER's CancelScope on any thread.

    For ``ThreadPoolExecutor.map``/``submit``: the pool's threads have no
    scope of their own, so without this a Cancel would stop nothing they
    run. Captured when this is called, i.e. on the thread that owns the
    scope. With no scope there, ``fn`` comes back unchanged.
    """
    scope = current_cancel_scope()
    if scope is None:
        return fn

    def _in_scope(*args, **kwargs):
        with cancel_scope(scope):
            return fn(*args, **kwargs)
    return _in_scope


class SolverJob:
    """One external solver process with line-streamed output and abort support."""

    def __init__(self, cmd, cwd, env=None, line_callback=None, env_filter=None,
                 report_file=None, encoding=None, errors=None):
        self.cmd = list(cmd)
        self.cwd = cwd
        #: How the solver's output is decoded. None, the default, is the
        #: locale's encoding with strict errors, as it always was. ⚠ A solver
        #: that prints a path can print bytes the locale cannot decode (WSL's
        #: UTF-8 under a cp1252 Windows locale, for a user name such as
        #: "Álvaro"), and a strict decode then ends the run with a
        #: UnicodeDecodeError: a caller whose output carries paths passes
        #: ``encoding="utf-8", errors="replace"`` (review, 2026-10-19).
        self.encoding = encoding
        self.errors = errors
        self.env = env
        # ``env_filter(mapping) -> mapping`` runs on the FINAL environment
        # (os.environ + ``env``). ``env`` can only add or replace; dropping a
        # host variable such as PYTHONHOME needs this — see foreign_python_env.
        self.env_filter = env_filter
        self.line_callback = line_callback or (lambda line: None)
        #: A file the solver writes its own report to, quoted in a failure
        #: message. ⚠ nec2c prints NOTHING to stdout or stderr — a fatal
        #: geometry error such as "SBF - SEGMENT CONNECTION ERROR FOR SEGMENT
        #: 5" exits 255 with the reason only as the last line of its -o file
        #: (measured 2026-10-18), so without this the user read "nec2c exited
        #: with code 255" over an empty tail.
        self.report_file = report_file
        self.process = None
        self.output_tail = []  # last lines, for error reporting
        #: Last line seen for each protocol prefix (REFUSED_PREFIX, GRID_PREFIX).
        self.protocol_lines = {}
        self._abort = threading.Event()
        self.returncode = None
        self.duration_s = 0.0
        #: True once the timeout stopped the run.
        self.timed_out = False
        #: The output-reader thread of the current run (a gate checks that it
        #: ends once the run has returned).
        self._reader = None

    def abort(self):
        """Ask the run to stop; ``run_blocking`` stops the whole tree.

        Safe from any thread, including the line callback. It only sets a
        flag, which the run loop looks at at least every ``_POLL_S``.
        ⚠ Until 2026-10-19 this also terminated the solver HERE, before
        anything had listed its children. A launcher that does not ``exec``
        (Palace's bash wrapper) dies at once on SIGTERM, and its children are
        re-parented the same instant, so the stop that followed could no
        longer find them: mpirun and every rank ran on.
        """
        self._abort.set()

    def run_blocking(self, timeout=None):
        """Run to completion. Returns the exit code; raises SolverError on failure.

        ``timeout`` is seconds from launch, checked on the CLOCK.
        ⚠ Until 2026-10-18 it was checked only inside ``for line in
        stdout`` — once per printed line — so a solver that prints nothing
        could never time out: nec2c and nec2++ print nothing (their results go
        to the -o file), and nec2c 1.3.1 on a near-miss wire junction loops
        forever while its memory grows (~450 MB/s measured). Now a reader
        thread moves lines to a queue and this thread wakes every ``_POLL_S``
        whether or not anything arrived. At the deadline, on abort and on
        any exception, the solver AND every process below it are stopped
        (``_stop``): SIGTERM, then SIGKILL after ``_KILL_GRACE_S`` on Linux
        and macOS; ``taskkill /F /T`` on Windows.

        A solver that exits by itself is not touched afterwards: a child it
        left behind holding the output runs on (only the reading stops).

        The clock is ``time.monotonic()``: a wall clock counts a laptop's
        sleep, or a clock change, as solver time (review, 2026-10-19: a 3 s
        run "timed out after 14400 s" across a simulated 5 h jump).
        """
        scope = current_cancel_scope()
        if scope is not None and scope.cancelled:
            # Cancelled between two jobs of one pipeline: never launch.
            self._abort.set()
            raise SolverError("solver run aborted")
        t0 = time.monotonic()
        env = dict(os.environ)
        if self.env:
            env.update(self.env)
        if self.env_filter is not None:
            env = self.env_filter(env)
        try:
            self.process = subprocess.Popen(
                self.cmd,
                cwd=self.cwd,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding=self.encoding,
                errors=self.errors,
                bufsize=1,
                creationflags=procutil.CREATE_NO_WINDOW,
            )
        except OSError as exc:
            raise SolverError("could not start {0}: {1}".format(self.cmd[0], exc))

        finished = False
        stop_reader = threading.Event()
        # ⚠ The try opens HERE, straight after the launch: anything below
        # that fails (a thread that cannot start, a KeyboardInterrupt) must
        # still stop the process and leave the scope (review, 2026-10-19).
        try:
            if scope is not None and not scope._attach(self):
                self.abort()
            # A solve's limit is the user's, read NOW (see SOLVE_LIMIT).
            self._limit_is_users = timeout is SOLVE_LIMIT
            if self._limit_is_users:
                timeout = solve_timeout_s()
            deadline = (time.monotonic() + timeout) if timeout else None
            lines = queue.Queue()
            self._reader = threading.Thread(
                target=_pump, args=(self.process.stdout, lines, stop_reader),
                name="SolverJob-output", daemon=True)
            self._reader.start()
            exited_at = None
            next_poll = 0.0
            while True:
                wait = _POLL_S
                if deadline is not None:
                    wait = max(0.0, min(wait, deadline - time.monotonic()))
                try:
                    item = lines.get(timeout=wait)
                except queue.Empty:
                    item = None
                if item is _EOF:
                    break
                if isinstance(item, _ReadFailure):
                    raise item.exc
                if item is not None:
                    self._take_line(item)
                now = time.monotonic()
                if deadline is not None and now > deadline:
                    self.timed_out = True
                    break
                if self._abort.is_set():
                    break
                if now >= next_poll:
                    # Exited, but the output is still open: a child holds it.
                    # Give the solver's own last lines _DRAIN_S, then stop
                    # reading — its exit code stands.
                    next_poll = now + _POLL_S
                    if exited_at is None and self.process.poll() is not None:
                        exited_at = now
                    if exited_at is not None and now - exited_at >= _DRAIN_S:
                        break
            if not (self.timed_out or self._abort.is_set()):
                # The output closed (or the solver exited and drained). A
                # solver normally exits with its output, but one that closes
                # stdout and runs on is held to the same deadline.
                self._wait_exit(deadline)
            finished = True
        finally:
            stop_reader.set()
            if (not finished or self.timed_out or self._abort.is_set()
                    or self.process.poll() is None):
                self._stop()
            else:
                self.process.wait()
            if scope is not None:
                scope._detach(self)
            self.duration_s = time.monotonic() - t0
            self.returncode = self.process.returncode

        if self.timed_out:
            raise SolverError(self._timeout_message(timeout))
        if self._abort.is_set():
            raise SolverError("solver run aborted")
        if self.returncode != 0:
            raise SolverError(self._failure_message())
        return self.returncode

    def _take_line(self, line):
        line = line.rstrip("\n")
        self.output_tail.append(line)
        if len(self.output_tail) > 60:
            self.output_tail.pop(0)
        for _pfx in (REFUSED_PREFIX, GRID_PREFIX):
            if line.startswith(_pfx):
                self.protocol_lines[_pfx] = line
        try:
            self.line_callback(line)
        except Exception:
            pass

    def _wait_exit(self, deadline):
        """Wait for the process after its output closed; sets ``timed_out``
        when the deadline passes first. Returns early on abort (the caller
        then stops it)."""
        while True:
            wait = _POLL_S
            if deadline is not None:
                wait = max(0.0, min(wait, deadline - time.monotonic()))
            try:
                self.process.wait(timeout=wait)
                return
            except subprocess.TimeoutExpired:
                pass
            if deadline is not None and time.monotonic() > deadline:
                self.timed_out = True
                return
            if self._abort.is_set():
                return

    def _stop(self):
        """End the solver AND every process below it, then reap the solver.

        ⚠ Until 2026-10-19 only the process started here was stopped, on
        Linux, macOS and Windows alike (measured): a launcher's child ran on,
        and Palace's ``palace -np N`` is a bash wrapper with no ``exec`` —
        abort, the time limit and Cancel all left mpirun and its ranks
        computing with nothing left to read them.
        """
        if os.name == "nt":
            self._stop_tree_windows(self.process)
        else:
            self._stop_tree_posix(self.process)

    @staticmethod
    def _stop_tree_windows(proc):
        """``taskkill /F /T``: the solver and everything below it, at once.

        taskkill walks parent ids, and a parent id can be STALE — Windows
        recycles pids, and a child of a long-dead process still names it as
        its parent. taskkill checks creation times and leaves such a process
        alone (measured on the VM, 2/2: an unrelated process whose dead
        parent's pid had been handed to the target survived the tree kill).
        It finds nothing once the solver itself has exited.
        """
        if proc.poll() is None:
            try:
                done = subprocess.run(
                    [_taskkill_exe(), "/F", "/T", "/PID", str(proc.pid)],
                    capture_output=True, timeout=30,
                    creationflags=procutil.CREATE_NO_WINDOW).returncode == 0
            except (OSError, subprocess.SubprocessError):
                done = False
            if not done:
                # taskkill missing, refused or partial: the solver itself at
                # once, as before 2026-10-19 — not after a wait for a stop
                # that was never sent (VM mutation run, 2026-10-19: 5 s).
                try:
                    proc.kill()
                except OSError:
                    pass
            try:
                # TerminateProcess returns before the process is gone.
                proc.wait(timeout=_KILL_GRACE_S)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass
        proc.wait()

    @staticmethod
    def _stop_tree_posix(proc):
        """SIGTERM the solver and every process below it; SIGKILL whatever
        is still running after ``_KILL_GRACE_S``.

        The tree is read BEFORE the first signal — once the solver dies its
        children are re-parented and can no longer be found from it — and
        re-read while the grace runs, so a child started during the stop by
        a process that is still running at the next read is caught too (the
        block comment above says which one is not). The grace ends when the
        WHOLE tree has gone, not when the solver has: Palace's bash wrapper
        dies at once, and a kill sent then would land on mpirun in the
        middle of stopping its own ranks.
        """
        if proc.poll() is not None:
            # Exited (and now reaped): anything it left was re-parented the
            # moment it exited, so there is nothing to walk from.
            proc.wait()
            return
        table = _process_table()
        if table is None:
            # No process table (no /proc and no ps): the solver alone, as
            # before 2026-10-19 — never an error on top of a stop.
            try:
                proc.terminate()
            except OSError:
                pass
            try:
                proc.wait(timeout=_KILL_GRACE_S)
            except subprocess.TimeoutExpired:
                try:
                    proc.kill()
                except OSError:
                    pass
            proc.wait()
            return
        members = {}                        # pid -> start, below the solver

        def _take(table):
            # Walk from the solver while it is still OURS (not yet reaped:
            # until then its pid cannot be recycled) and from every member
            # still running as the same process.
            roots = [proc.pid] if proc.returncode is None else []
            roots += _still_alive(members.items(), table)
            fresh = [p for p in _descendants(table, roots)
                     if p not in members]
            for p in fresh:
                members[p] = table[p][2]
            return fresh

        fresh = _take(table)
        try:
            proc.terminate()
        except OSError:
            pass
        for pid in fresh:
            _signal_pid(pid, signal.SIGTERM)
        t_end = time.monotonic() + _KILL_GRACE_S
        while True:
            time.sleep(_TREE_POLL_S)
            table = _process_table()
            if table is None:
                # Lost the table mid-stop: count every member as running.
                left = list(members)
            else:
                for pid in _take(table):
                    _signal_pid(pid, signal.SIGTERM)
                left = _still_alive(members.items(), table)
            solver_left = proc.poll() is None
            if not left and not solver_left:
                break
            if time.monotonic() >= t_end:
                if solver_left:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                for pid in left:
                    _signal_pid(pid, signal.SIGKILL)
                break
        proc.wait()

    def _report_tail(self):
        """The last non-blank lines of ``report_file``, or [] (never raises)."""
        path = self.report_file
        if not path:
            return []
        if self.cwd and not os.path.isabs(path):
            path = os.path.join(self.cwd, path)
        try:
            with open(path, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - 16384))
                text = fh.read().decode("utf-8", "replace")
        except OSError:
            return []
        rows = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
        return rows[-_REPORT_TAIL_LINES:]

    def _tails(self, tail_lines):
        """The output tail, then the report file's, as message text."""
        out = "\n--- output tail ---\n{0}".format(
            "\n".join(tail_lines) if tail_lines else
            "(the solver printed nothing)")
        report = self._report_tail()
        if report:
            out += "\n--- last lines of {0} ---\n{1}".format(
                os.path.basename(self.report_file), "\n".join(report))
        return out

    def _timeout_message(self, timeout):
        exe = os.path.basename(self.cmd[0])
        if getattr(self, "_limit_is_users", False):
            # In the user's own terms, with the way out: until 1.18.0 this
            # read "python timed out after 14400 s" for an openEMS run, which
            # named neither the solver's limit nor where it could be changed.
            return ("{0} was stopped at the solver time limit of {1:g} hours. "
                    "Nothing was wrong with the run: it needed longer. The "
                    "limit is in Solver Setup (\"Stop a solver after\"; 0 "
                    "means never), and Cancel stops a run at any time.{2}"
                    .format(exe, timeout / 3600.0,
                            self._tails(self.output_tail[-15:])))
        return "{0} timed out after {1:.0f} s and was stopped{2}".format(
            exe, timeout, self._tails(self.output_tail[-15:]))

    def _failure_message(self):
        """Headline first: the deck's own refusal, else how the process ended.

        ⚠ A refused deck exits 1 with its reason as the LAST line, and until
        v1.14.0 the user read "python exited with code 1" above a tail they had
        to scroll — the reason was there and was not the headline. A crash
        reads "exited with code -11" plus the signal's name, and then the
        deck's grid line (cells, GB needed, GB present) even when hundreds of
        geometry warnings pushed it out of the tail, because that line — not
        the signal — is what says whether the grid was the cause.
        """
        exe = os.path.basename(self.cmd[0])
        tail_lines = self.output_tail[-15:]
        head = "{0} exited with code {1}{2}".format(
            exe, self.returncode, describe_exit(self.returncode))
        refused = self.protocol_lines.get(REFUSED_PREFIX)
        if refused:
            head = "{0}\n({1})".format(refused, head)
            tail_lines = [ln for ln in tail_lines if ln != refused]
        else:
            grid = self.protocol_lines.get(GRID_PREFIX)
            if grid and grid not in tail_lines:
                head = "{0}\n{1}".format(head, grid)
        return head + self._tails(tail_lines)

    @property
    def aborted(self):
        """True once this run was aborted: ``abort()``, a Cancel reaching it
        through its CancelScope, or a cancelled scope refusing to launch it.
        A caller telling a stop from a solver failure reads THIS, never the
        exit code: a process stopped on Windows exits 1, as a failing solver
        can. ``gmsh_3d.mesh_3d`` reads it for that."""
        return self._abort.is_set()
