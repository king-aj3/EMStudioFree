# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: the solved OpenFOAM field reaches the 3-D view.

Pass: exit 0 and 'FOAM-VTK-EXPORT GATE PASSED'.

WHY THIS EXISTS. The convection solve distils a whole temperature and velocity
field into ONE number, the bundle factor. Until now that field was unreachable:
the case directory was created inside `solve_bundle_factor` and never returned,
so the moment the solve finished nobody could find it. A number you cannot go
back and look at is a number you have to take on faith — and this one is
surprising often enough (a trefoil is ~25 % off the Churchill-Chu correlation,
in the unsafe direction) that being able to open it matters.

Five properties — FAST tier, no OpenFOAM run (the last two run stand-in
processes):

* the case directory SURVIVES the solve, on both the uniform and mixed paths;
* the newest time directory is picked by TIME, not by lexical name
  (`_1000` sorts before `_300`, so a lexical max returns an old field —
  silently, since both are valid files);
* the converter REFUSES clearly when there is no case, rather than producing
  an empty view;
* the conversion can be STOPPED (2026-10-19): with a stand-in playing
  foamToVTK, a Cancel stops it promptly and it is gone, the time limit fires,
  its lines reach the caller while it runs, a stop (and only a stop of a
  converter that was launched) calls the WSL stop, output the locale cannot
  decode does not end the run, a non-zero exit that still wrote
  internal.vtu is still a success, and every caller runs it through the
  progress runner (read from the source). Until then it ran on the GUI
  thread: FreeCAD froze for the whole conversion (36-37 s on a 2.9M-cell
  case, measured) with no Cancel;
* a STOPPED converter is not shown as the field (2026-10-20): one cut off
  by a stop signal (exit 128+N or -N for HUP/INT/KILL/TERM) after writing
  part of internal.vtu fails — on the native route and on the simulated WSL
  route — while a crash or an ordinary exit is still judged by its output;
  and on a SIMULATED WSL route (only the platform answer faked;
  ``_WslRace``), this process's stop by name (`pkill -f foamToVTK`, which
  reaches every converter in the distro) and the next launch do not
  overlap — a re-click at the very instant a Cancel reaches the job, or as
  a time limit's stop goes in, launches only after that stop returned and
  converts to its end; a stop whose wsl.exe call TIMES OUT (its pkill
  landing later) holds launches past it; one cancelled while it waits
  answers within 0.17 s at every phase tried; a stop that never finishes
  is refused after a bound (the shipped bound pinned above the stop's own);
  and a run during which another conversion's stop was sent fails even
  though its exit (a plain 1, or 0) and its half-written file could not
  tell. Before, a re-click inside that second was killed and its
  half-written internal.vtu came back as the field (reproduced,
  build-logs/foamtovtk-wsl-lock-2026-10-20/). NOT covered (no process can
  see it): a stop by name from ANOTHER FreeCAD in the same distro.
"""
import ast
import os
import shutil
import sys
import tempfile
import threading
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []


def check(name, ok, detail=""):
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


def _fake_vtk_tree(case, times, region=""):
    """A case with VTK output for each of ``times``.

    ``region`` reproduces the MEASURED v2512 multi-region layout: foamToVTK
    -region <name> writes the same tree one level deeper, VTK/<region>/…
    """
    for t in times:
        d = os.path.join(case, "VTK", region, "case_%s" % t)
        os.makedirs(os.path.join(d, "boundary"), exist_ok=True)
        with open(os.path.join(d, "internal.vtu"), "w") as fh:
            fh.write("<VTKFile/>")
        for patch in ("hot", "cold"):
            with open(os.path.join(d, "boundary", patch + ".vtp"), "w") as fh:
                fh.write("<VTKFile/>")


#: The stand-in foamToVTK: ``mode heartbeat case``. It rewrites the heartbeat
#: every 50 ms until stopped (its first write before anything else) and
#: gives up on its own after 60 s. ASCII only: Windows writes a script in
#: cp1252 unless told otherwise.
_STANDIN = r'''
import os, sys, time
mode, beat, case = sys.argv[1], sys.argv[2], sys.argv[3]
def tick(n):
    with open(beat + ".tmp", "w") as fh:
        fh.write(str(n))
    for _ in range(50):
        try:
            os.replace(beat + ".tmp", beat)
            return
        except PermissionError:
            time.sleep(0.005)
tick(1)
with open(beat + ".pid", "w") as fh:
    fh.write(str(os.getpid()))
if mode == "wrote-then-failed":
    d = os.path.join(case, "VTK", "case_300")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "internal.vtu"), "w") as fh:
        fh.write("<VTKFile/>")
    print("Time = 300", flush=True)
    sys.exit(1)
if mode == "fatal":
    print("--> FOAM FATAL ERROR: cannot find file 0/T", flush=True)
    sys.exit(1)
if mode == "bad-bytes":
    # A UTF-8 path (a user name such as "Alvaro" with an accent) and a byte
    # no encoding accepts, as foamToVTK's banner can print them.
    sys.stdout.buffer.write(b"Case : /tmp/\xc3\x81lvaro/run \xff\n")
    sys.stdout.buffer.flush()
    d = os.path.join(case, "VTK", "case_300")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "internal.vtu"), "w") as fh:
        fh.write("<VTKFile/>")
    sys.exit(0)
if mode in ("slow-write", "slow-write-0"):
    # The WSL race's converter: a PARTIAL internal.vtu at once, finished
    # 1.0 s later. A SIGTERM (the simulated pkill) ends it with a PLAIN
    # exit -- 1, or 0 for "slow-write-0" (a relay that reports success) --
    # never the signal's own code. Windows' TerminateProcess gives 1 as
    # well. (wsl.exe reports 15 / 9 for a killed process, measured
    # 2026-12-07 -- the "stopped-15" mode below; a plain code like these is
    # the case no exit-code rule can catch.)
    if os.name != "nt":
        import signal
        code = 0 if mode == "slow-write-0" else 1
        signal.signal(signal.SIGTERM, lambda *a: os._exit(code))
    d = os.path.join(case, "VTK", "case_300")
    os.makedirs(d, exist_ok=True)
    out = open(os.path.join(d, "internal.vtu"), "w")
    out.write('<VTKFile type="UnstructuredGrid">')
    out.flush()
    print("Time = 300", flush=True)
    t0, n = time.time(), 1
    while time.time() - t0 < 1.0:
        n += 1
        tick(n)
        time.sleep(0.05)
    out.write("</VTKFile>\n")
    out.close()
    sys.exit(0)
if mode in ("stopped-143", "stopped-15", "sigkill"):
    # Cut off mid-write by a STOP signal: "stopped-143" exits with the
    # shell's spelling of a SIGTERM death itself (every OS); "stopped-15"
    # with wsl.exe's (the bare number: what the relay reported on the
    # Windows VM, 2026-12-07, when the bash it started was killed);
    # "sigkill" (Linux/macOS only) is really killed, and the shell above it
    # reports.
    d = os.path.join(case, "VTK", "case_300")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "internal.vtu"), "w") as fh:
        fh.write('<VTKFile type="UnstructuredGrid">')
    print("Time = 300", flush=True)
    if mode == "sigkill":
        import signal
        os.kill(os.getpid(), signal.SIGKILL)
    sys.exit(15 if mode == "stopped-15" else 143)
if mode == "converting":
    print("Time = 300", flush=True)
t0, n = time.time(), 1
while time.time() - t0 < 60:
    n += 1
    tick(n)
    time.sleep(0.05)
'''


def _python():
    """A python to run the stand-in (``-I`` keeps FreeCAD's PYTHONHOME out)."""
    if os.path.basename(sys.executable).lower().startswith("python"):
        return sys.executable
    names = ("python", "python3") if os.name == "nt" else ("python3", "python")
    for n in names:
        found = shutil.which(n)
        if found:
            return found
    return None


def _beat(path):
    try:
        with open(path) as fh:
            return int(fh.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def _kill_standin(beat):
    """Kill a stand-in that outlived a FAILED case, by its own pid only.
    Call it only for one whose heartbeat is seen MOVING: a pid file outlives
    its process, and Windows soon hands the pid to someone else."""
    import signal
    try:
        with open(beat + ".pid") as fh:
            os.kill(int(fh.read().strip()),
                    getattr(signal, "SIGKILL", signal.SIGTERM))
    except (OSError, ValueError):
        pass


def _convert_run(vtk_export, py, script, wd, name, mode, timeout=900,
                 cancel_after_line=None, bound=8.0, cancel_first=False):
    """``vtk_export.convert`` with the stand-in as foamToVTK, on a helper
    thread bounded by ``bound`` wall seconds (a regression here HANGS).

    The real convert(), SolverJob and CancelScope run; only the command
    (``runner._command``) and the OpenFOAM lookup are replaced, and every
    call of ``stop_in_wsl`` is recorded (it still runs, and does nothing
    off Windows). The job is recorded too (``r["job"]``), for its exit code.

    ⚠ On Linux and macOS the stand-in runs UNDER a shell that stays its
    parent (``sh -c '"$@"; exit $?'``), the shape of the real command (bash
    -lc … foamToVTK): a stop that ended only the process it started would
    leave the converter running, and the "gone" checks see it. On Windows
    the stand-in is the job's own process (cmd.exe quoting is not worth the
    risk here); the tree stop there is ``taskkill /T``, gated in
    solver_timeout. ``cancel_after_line``: seconds after the CONVERTER'S first
    line (convert() announces itself first; that line is its own) at which
    another thread cancels the run's scope, as the progress dialog's Cancel
    does. ``cancel_first``: the scope is cancelled before convert() starts,
    as a Cancel pressed while OpenFOAM is still being looked up.
    """
    from emstudio.setup import openfoam as of_setup
    from emstudio.solvers import base
    from emstudio.solvers.openfoam import runner as of_runner

    case = os.path.join(wd, name)
    os.makedirs(os.path.join(case, "system"))
    beat = os.path.join(wd, name + ".beat")
    r = {"lines": [], "beat_at_line": None, "stops": [], "error": None,
         "vtu": None, "returned": False, "elapsed": None, "beat": beat,
         "job": None, "cancel_at": None, "returned_at": None}
    scope = base.CancelScope()
    if cancel_first:
        scope.cancel()

    class _Info:
        bashrc = "stand-in"
        wsl_distro = ""

    info = r["info"] = _Info()

    def cancel():
        r["cancel_at"] = time.monotonic()
        scope.cancel()

    def line(text):
        if text.startswith("converting case to VTK"):
            return                      # convert()'s own, before the launch
        if not r["lines"]:
            r["beat_at_line"] = _beat(beat)
            if cancel_after_line is not None:
                threading.Timer(cancel_after_line, cancel).start()
        r["lines"].append(text)

    def go():
        t0 = time.monotonic()
        try:
            with base.cancel_scope(scope):
                r["vtu"] = vtk_export.convert(case, line_callback=line,
                                              timeout=timeout)
        except base.SolverError as exc:
            r["error"] = str(exc)
        except Exception as exc:                # noqa: BLE001
            r["error"] = "UNEXPECTED {0}: {1}".format(type(exc).__name__, exc)
        r["returned_at"] = time.monotonic()
        r["elapsed"] = r["returned_at"] - t0
        r["returned"] = True

    # getattr: a convert() that went back to a bare subprocess (no SolverJob
    # in the module) must FAIL the checks below, not crash the harness.
    real = (of_setup.find_openfoam, of_runner._command, vtk_export.stop_in_wsl,
            getattr(vtk_export, "SolverJob", None))
    real_stop, real_job = real[2], real[3] or object

    def stop_rec(info_arg, windows=None):
        r["stops"].append(info_arg)
        return real_stop(info_arg, windows)

    class _Job(real_job):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            r["job"] = self

    argv = [py, "-I", script, mode, beat, case]
    if os.name != "nt":
        argv = ["/bin/sh", "-c", '"$@"; exit $?', "sh"] + argv
    try:
        of_setup.find_openfoam = lambda: info
        of_runner._command = lambda info_arg, cmd, cwd: list(argv)
        vtk_export.stop_in_wsl = stop_rec
        if real[3] is not None:
            vtk_export.SolverJob = _Job
        th = threading.Thread(target=go, daemon=True)
        th.start()
        th.join(bound)
        if th.is_alive():
            _kill_standin(beat)
            th.join(10)
    finally:
        of_setup.find_openfoam, of_runner._command = real[0], real[1]
        vtk_export.stop_in_wsl = real[2]
        if real[3] is not None:
            vtk_export.SolverJob = real[3]
    r["beat_at_return"] = _beat(beat)
    return r


#: The simulated ``wsl.exe ... pkill -f foamToVTK`` round trip, split around
#: the kill. BEFORE: wsl.exe reaching into the distro — the window in which
#: the old code let a re-click launch and then be killed (reproduced:
#: build-logs/foamtovtk-wsl-lock-2026-10-20/). AFTER: the relay's return once
#: pkill is done; without it a stop counted only AFTER it returned would
#: still be counted before the run it killed noticed, and that mutation
#: would pass.
_PKILL_BEFORE_S = 0.5
_PKILL_AFTER_S = 0.15


class _WslRace:
    """Several conversions at once on a SIMULATED WSL route.

    There is no OpenFOAM distro to run the real route on, so only the
    platform answer is faked (``vtk_export._windows`` -> True, and an info
    with ``wsl_distro`` set): the real convert(), SolverJob, CancelScope,
    route test, stop bookkeeping and ``stop_in_wsl`` all run. Its one
    ``subprocess.run`` of ``wsl.exe … pkill -f foamToVTK`` is intercepted and
    does what that command does inside the distro: after
    ``_PKILL_BEFORE_S`` it stops EVERY stand-in converter still running —
    whose ever it is — then returns ``_PKILL_AFTER_S`` later. (POSIX: SIGTERM
    to the stand-in itself, which the shell above it survives — the shape of
    a bash that exec'd foamToVTK; Windows: TerminateProcess of the stand-in,
    which is the job's own process there.) Every other subprocess.run passes
    through. ``stops`` records each simulated pkill: argv, start, end, when
    its kill landed, and whose converters it killed.

    ``times_out = (hang, late)``: the wsl.exe call instead RAISES
    subprocess.TimeoutExpired after ``hang`` s, as run() does at its
    timeout, and the kill still lands ``late`` s after that — ending a relay
    need not end what it started inside the distro.
    """

    def __init__(self, vtk_export, py, script, wd):
        self.vx, self.py, self.script, self.wd = vtk_export, py, script, wd
        self.modes, self.runs, self.jobs, self.stops = {}, [], {}, []
        self.extra = []                 # stop_later's and late kills' threads
        self.on_stop_start = None      # called as a stop by name starts
        self.times_out = None          # (hang, late): see the docstring

        class _Info:
            bashrc = "stand-in"
            wsl_distro = "EMStudio-OpenFOAM"
            native_root = ""

        self.info = _Info()

    def __enter__(self):
        import subprocess as _sp
        from emstudio.setup import openfoam as of_setup
        from emstudio.solvers.openfoam import runner as of_runner
        vx = self.vx
        self._sp, self._of, self._run = _sp, of_setup, of_runner
        self._real = (of_setup.find_openfoam, of_setup._wsl_exe,
                      of_runner._command, _sp.run,
                      getattr(vx, "_windows", None), vx.SolverJob)
        race, real_job = self, vx.SolverJob

        class _Job(real_job):
            def run_blocking(self, timeout=None):
                # The launch, as the job is about to start the converter.
                self.launched_at = time.monotonic()
                race.jobs[self.cmd[-1]] = self
                return super().run_blocking(timeout)

        def command(info_arg, cmd, case_dir):
            argv = [self.py, "-I", self.script, self.modes[case_dir],
                    case_dir + ".beat", case_dir]
            if os.name != "nt":
                argv = ["/bin/sh", "-c", '"$@"; exit $?', "sh"] + argv
            return argv

        of_setup.find_openfoam = lambda: self.info
        of_setup._wsl_exe = lambda: "wsl.exe"
        of_runner._command = command
        _sp.run = self._intercept
        vx._windows = lambda: True
        vx.SolverJob = _Job
        return self

    def __exit__(self, *exc):
        (self._of.find_openfoam, self._of._wsl_exe, self._run._command,
         self._sp.run, windows, self.vx.SolverJob) = self._real
        if windows is not None:
            self.vx._windows = windows
        else:                           # a module that never had the seam
            self.vx.__dict__.pop("_windows", None)
        return False

    def _intercept(self, argv, *args, **kwargs):
        if not (isinstance(argv, (list, tuple)) and list(argv[:1])
                == ["wsl.exe"] and "pkill" in argv):
            return self._real[3](argv, *args, **kwargs)
        rec = {"argv": list(argv), "start": time.monotonic(), "killed": []}
        self.stops.append(rec)
        if self.on_stop_start is not None:
            self.on_stop_start()
        if self.times_out is not None:
            hang, late = self.times_out
            time.sleep(hang)
            th = threading.Timer(late, self._kill_running, (rec,))
            self.extra.append(th)
            th.start()
            rec["end"] = time.monotonic()
            raise self._sp.TimeoutExpired(list(argv), kwargs.get("timeout"))
        time.sleep(_PKILL_BEFORE_S)
        self._kill_running(rec)
        time.sleep(_PKILL_AFTER_S)
        rec["end"] = time.monotonic()
        return self._sp.CompletedProcess(list(argv), 0, b"", b"")

    def _kill_running(self, rec):
        """What `pkill -f foamToVTK` does inside the distro: stop EVERY
        stand-in converter still running, whose ever it is."""
        import signal
        for case, job in list(self.jobs.items()):
            proc = job.process
            if proc is None or proc.poll() is not None:
                continue                # gone, or never launched
            try:
                if os.name == "nt":
                    proc.terminate()    # the stand-in IS the job's process
                else:
                    # Its pid file is current while the shell above it is
                    # still running: the stand-in is the shell's child and
                    # is not reaped (so not reused) until the shell waits.
                    with open(case + ".beat.pid") as fh:
                        os.kill(int(fh.read().strip()), signal.SIGTERM)
                rec["killed"].append(os.path.basename(case))
            except (OSError, ValueError):
                pass
        rec["landed"] = time.monotonic()

    def start(self, name, mode, timeout=60, on_line=None):
        """convert() on a thread of its own, under its own CancelScope (as
        a progress dialog runs it); returns its record at once."""
        from emstudio.solvers import base
        case = os.path.join(self.wd, name)
        os.makedirs(os.path.join(case, "system"))
        self.modes[case] = mode
        r = {"name": name, "case": case, "beat": case + ".beat",
             "scope": base.CancelScope(), "lines": [], "notes": [],
             "error": None, "vtu": None, "returned_at": None,
             "cancel_at": None, "started_at": time.monotonic()}

        def line(text):
            if text.startswith("converting case to VTK"):
                return                  # convert()'s own, before the launch
            if text.startswith("waiting for"):
                r["notes"].append(text)  # convert()'s own, while it waits
                return
            r["lines"].append(text)
            if len(r["lines"]) == 1 and on_line is not None:
                on_line(r)

        def go():
            try:
                with base.cancel_scope(r["scope"]):
                    r["vtu"] = self.vx.convert(case, line_callback=line,
                                               timeout=timeout)
            except base.SolverError as exc:
                r["error"] = str(exc)
            except Exception as exc:            # noqa: BLE001
                r["error"] = "UNEXPECTED {0}: {1}".format(
                    type(exc).__name__, exc)
            r["returned_at"] = time.monotonic()

        r["thread"] = threading.Thread(target=go, daemon=True)
        self.runs.append(r)
        r["thread"].start()
        return r

    @staticmethod
    def cancel(r):
        r["cancel_at"] = time.monotonic()
        r["scope"].cancel()

    def stop_later(self, delay):
        """``stop_in_wsl(info)`` from another thread ``delay`` s from now,
        as another conversion's convert() sends it."""
        th = threading.Timer(delay, self.vx.stop_in_wsl, (self.info,))
        self.extra.append(th)
        th.start()

    def finish(self, bound=15.0):
        """Wait for every run, including runs started WHILE waiting, and
        every stop sent (bounded: a regression here HANGS)."""
        end = time.monotonic() + bound
        i = 0
        while i < len(self.runs):      # runs are only ever appended
            self.runs[i]["thread"].join(max(0.0, end - time.monotonic()))
            i += 1
        for th in self.extra:
            th.join(max(0.0, end - time.monotonic()))

    def job(self, r):
        return self.jobs.get(r["case"])

    def launched(self, r):
        j = self.job(r)
        return getattr(j, "launched_at", None)

    @staticmethod
    def vtu_state(r):
        """'complete', 'CUT SHORT' or 'absent': the stand-in's internal.vtu."""
        p = os.path.join(r["case"], "VTK", "case_300", "internal.vtu")
        try:
            with open(p) as fh:
                body = fh.read()
        except OSError:
            return "absent"
        return "complete" if body.rstrip().endswith("</VTKFile>") \
            else "CUT SHORT"


def _convert_call_sites():
    """``(sites, bare)``: every call of ``vtk_export.convert`` under emstudio/
    (the module itself aside), and those NOT run off the GUI thread.

    A call counts however the module or the function was imported
    (``vtk_export.convert``, an ``import ... as`` alias, ``from vtk_export
    import convert [as x]``). It is off the GUI thread only when it sits in
    a function ``work`` that its enclosing function hands to
    ``run_generic_gui`` as the work, and does NOT also call directly (a
    "fast path" ``done(work(...))`` would run it on the GUI thread again).
    """
    sites, bare = [], []
    top = os.path.join(_ROOT, "emstudio")
    for dirpath, _dirs, files in os.walk(top):
        for fn in sorted(files):
            if not fn.endswith(".py"):
                continue
            path = os.path.join(dirpath, fn)
            rel = os.path.relpath(path, _ROOT).replace(os.sep, "/")
            if rel == "emstudio/solvers/openfoam/vtk_export.py":
                continue
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read())
            modules, funcs = {"vtk_export"}, set()
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    mod = node.module or ""
                    for a in node.names:
                        if a.name == "vtk_export":
                            modules.add(a.asname or a.name)
                        elif a.name == "convert" and mod.endswith("vtk_export"):
                            funcs.add(a.asname or a.name)
                elif isinstance(node, ast.Import):
                    for a in node.names:
                        if a.name.endswith(".vtk_export") and a.asname:
                            modules.add(a.asname)
            parent = {}
            for node in ast.walk(tree):
                for child in ast.iter_child_nodes(node):
                    parent[child] = node

            def is_convert(call):
                f = call.func
                if isinstance(f, ast.Attribute) and f.attr == "convert":
                    v = f.value
                    return ((isinstance(v, ast.Name) and v.id in modules)
                            or (isinstance(v, ast.Attribute)
                                and v.attr == "vtk_export"))
                return isinstance(f, ast.Name) and f.id in funcs

            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and is_convert(node)):
                    continue
                where = "{0}:{1}".format(rel, node.lineno)
                sites.append(where)
                work = node
                while work is not None and not isinstance(
                        work, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    work = parent.get(work)
                outer = parent.get(work) if work is not None else None
                while outer is not None and not isinstance(
                        outer, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    outer = parent.get(outer)
                handed = called = False
                if work is not None and outer is not None:
                    for call in ast.walk(outer):
                        if not isinstance(call, ast.Call):
                            continue
                        if (isinstance(call.func, ast.Name)
                                and call.func.id == work.name):
                            called = True
                        if (isinstance(call.func, ast.Attribute)
                                and call.func.attr == "run_generic_gui"):
                            args = list(call.args[1:2]) + [
                                k.value for k in call.keywords
                                if k.arg == "run_fn"]
                            if any(isinstance(a, ast.Name)
                                   and a.id == work.name for a in args):
                                handed = True
                if not handed or called:
                    bare.append(where + (" (work also called directly)"
                                         if handed and called else ""))
    return sites, bare


def main():
    from emstudio.solvers.base import SolverError
    from emstudio.solvers.openfoam import vtk_export
    from emstudio.wire import bundle_convection as bc

    print("EMStudio OpenFOAM VTK-export gate")

    # --- the case dir survives the solve ----------------------------------
    print(" case directory is carried out of the solve:")
    check("BundleFactor has a case_dir field",
          "case_dir" in bc.BundleFactor.__dataclass_fields__)
    check("MixedBundleFactor has a case_dir field",
          "case_dir" in bc.MixedBundleFactor.__dataclass_fields__)

    # Drive the real solve function with a stub runner: no OpenFOAM needed,
    # and it proves the plumbing rather than the dataclass default.
    class _Res:
        nu_d = 4.0
        ra_d = 1.0e5
        warnings = []

    def _runner(case_dir, case):
        return {"ok": True, "converged": True, "nu_drift": 0.0}, _Res()

    def _case_factory(**kw):
        return object()

    tmp_case = tempfile.mkdtemp(prefix="gatecase_")
    try:
        f = bc.solve_bundle_factor(
            [(0.0, 0.0), (0.03, 0.0)], 0.02, box_w=0.2, box_h=0.2,
            gradient=400.0, runner=_runner, case_factory=_case_factory,
            case_dir=tmp_case)
        check("the uniform solve returns the case it used",
              f.case_dir == tmp_case,
              "got {0!r}".format(f.case_dir))
    except Exception as exc:                    # noqa: BLE001
        check("the uniform solve returns the case it used", False, str(exc))
    finally:
        shutil.rmtree(tmp_case, ignore_errors=True)

    # --- newest-by-TIME, not by name --------------------------------------
    print(" newest time directory:")
    case = tempfile.mkdtemp(prefix="vtkpick_")
    try:
        # 1000 is the newest field but sorts BEFORE 300 lexically. A max() on
        # the name returns case_300 — a real, older field, so nothing looks
        # wrong. This is the check that catches it.
        _fake_vtk_tree(case, ["300", "1000"])
        got = vtk_export.find_internal_vtu(case)
        check("picks the latest TIME, not the lexical max",
              os.path.basename(os.path.dirname(got)) == "case_1000",
              "got {0}".format(os.path.basename(os.path.dirname(got))))
        check("boundary patches found beside it",
              len(vtk_export.boundary_vtps(case)) == 2,
              str([os.path.basename(p) for p in vtk_export.boundary_vtps(case)]))
    finally:
        shutil.rmtree(case, ignore_errors=True)

    empty = tempfile.mkdtemp(prefix="vtkempty_")
    try:
        check("no VTK output -> empty string, not a crash",
              vtk_export.find_internal_vtu(empty) == "")
        check("no VTK output -> no patches",
              vtk_export.boundary_vtps(empty) == [])
    finally:
        shutil.rmtree(empty, ignore_errors=True)

    # --- multi-region (CHT) output ----------------------------------------
    # foamToVTK -region <name> writes the SAME layout one level deeper —
    # VTK/<region>/<case>_<time>/… — MEASURED on v2512 (2026-08-19, tiny
    # conduction case) and pinned here in BOTH directions: the region lookup
    # must find the region tree, and the region-less lookup must NOT (a
    # swapped path would show a CHT user the parent mesh with no fields, an
    # hour after their solve started).
    print(" multi-region output:")
    rcase = tempfile.mkdtemp(prefix="vtkregion_")
    try:
        _fake_vtk_tree(rcase, ["300"], region="gap")
        got = vtk_export.find_internal_vtu(rcase, region="gap")
        check("region lookup resolves VTK/<region>/... ",
              got.endswith("internal.vtu")
              and os.path.join("VTK", "gap", "case_300") in got,
              got)
        check("region patches found beside it",
              len(vtk_export.boundary_vtps(rcase, region="gap")) == 2)
        check("the region-less lookup does NOT see region output",
              vtk_export.find_internal_vtu(rcase) == "",
              "the layouts are distinct trees, not aliases")

        # The FLAG, behaviorally: the real convert() must ask foamToVTK for
        # the region. The command builder is captured; the subprocess is a
        # no-op; the pre-built tree satisfies the output check — everything
        # else is the shipping path.
        from emstudio.setup import openfoam as of_setup
        from emstudio.solvers.openfoam import runner as of_runner

        cmds = []
        real_find, real_cmd = of_setup.find_openfoam, of_runner._command

        class _Info:
            bashrc = "fake"

        try:
            of_setup.find_openfoam = lambda: _Info()
            of_runner._command = lambda info, cmd, cwd: (
                cmds.append(cmd) or [sys.executable, "-c", "pass"])
            os.makedirs(os.path.join(rcase, "system"), exist_ok=True)
            vtu = vtk_export.convert(rcase, region="gap")
            check("convert(region=...) passes -region to foamToVTK",
                  any("-region gap" in c for c in cmds), str(cmds))
            check("  ...and returns the REGION'S vtu",
                  os.path.join("VTK", "gap") in vtu, vtu)
            cmds[:] = []
            _fake_vtk_tree(rcase, ["300"])          # plain output too
            vtk_export.convert(rcase)
            check("region-less convert stays region-less",
                  cmds and all("-region" not in c for c in cmds), str(cmds))
        finally:
            of_setup.find_openfoam = real_find
            of_runner._command = real_cmd
    finally:
        shutil.rmtree(rcase, ignore_errors=True)

    # --- refuse clearly, never show an empty view -------------------------
    print(" the converter refuses rather than showing nothing:")
    for label, path in (("a path that does not exist",
                         os.path.join(tempfile.gettempdir(), "no_such_case_x")),
                        ("a directory that is not a case", tempfile.gettempdir())):
        raised = ""
        try:
            vtk_export.convert(path)
        except SolverError as exc:
            raised = str(exc)
        except Exception as exc:                # noqa: BLE001
            raised = "WRONG TYPE: " + type(exc).__name__
        check(label + " -> SolverError",
              bool(raised) and not raised.startswith("WRONG TYPE"),
              raised[:80])

    # --- volume + boundary patches reach the view -------------------------
    # show_in_freecad() imports FreeCAD INSIDE the function, so the module is
    # importable headless and the orchestration can be gated without a GUI.
    print(" what gets loaded, and how:")
    from emstudio.post import vtk_out

    calls = []
    real_show = vtk_out.show_in_freecad
    try:
        def _rec(path, label, doc=None, transparency=0):
            calls.append({"path": path, "label": label,
                          "transparency": transparency})
            return "obj:" + os.path.basename(path)

        vtk_out.show_in_freecad = _rec
        objs = vtk_out.show_foam_case(
            "/case/VTK/c_300/internal.vtu",
            ["/case/VTK/c_300/boundary/cold.vtp",
             "/case/VTK/c_300/boundary/hot.vtp"])
        check("volume and every patch are loaded", len(calls) == 3 and len(objs) == 3,
              "{0} calls".format(len(calls)))
        check("the VOLUME goes first", calls[0]["path"].endswith("internal.vtu"),
              "it carries the answer; the patches are context")
        check("the volume is OPAQUE", calls[0]["transparency"] == 0)
        # THE LOAD-BEARING ONE: the enclosure patch wraps the volume, so an
        # opaque patch hides the field the view exists to show.
        check("patches are TRANSPARENT",
              all(c["transparency"] >= 50 for c in calls[1:]),
              "got {0}".format([c["transparency"] for c in calls[1:]]))
        check("patches are named after their patch",
              [c["label"].rsplit("— ", 1)[-1] for c in calls[1:]] == ["cold", "hot"],
              str([c["label"] for c in calls[1:]]))

        # A patch that will not load must not cost us the field.
        calls[:] = []

        def _flaky(path, label, doc=None, transparency=0):
            calls.append(path)
            if path.endswith(".vtp"):
                raise RuntimeError("no reader for this patch")
            return "obj"

        vtk_out.show_in_freecad = _flaky
        objs = vtk_out.show_foam_case("/case/internal.vtu", ["/case/b/x.vtp"])
        check("a failed patch does not lose the field", objs == ["obj"],
              "got {0!r}".format(objs))

        # --- metres become millimetres (2026-11-27) ------------------------
        # OpenFOAM writes metres and FreeCAD draws a file's numbers as
        # millimetres: shown as written, the field was a thousandth the size
        # of the part beside it. What is loaded is a COPY with its points in
        # millimetres; the case's own files are never changed.
        import base64
        import struct
        import tempfile as _tf

        def _file(kind, pts, header="UInt64", fmt="binary", extra=""):
            raw = struct.pack("<%df" % len(pts), *pts)
            head = struct.pack("<Q" if header == "UInt64" else "<I", len(raw))
            body = (base64.b64encode(head + raw).decode() if fmt == "binary"
                    else " ".join(repr(p) for p in pts))
            return ("<?xml version='1.0'?>\n<VTKFile type='{k}' version='0.1' "
                    "byte_order='LittleEndian' header_type='{h}'{x}>\n  <{k}>\n"
                    "    <Piece NumberOfPoints='{n}'>\n      <PointData>\n"
                    "        <DataArray type='Float32' Name='T' format='binary'>\n"
                    "{t}        </DataArray>\n      </PointData>\n      <Points>\n"
                    "        <DataArray type='Float32' Name='Points' "
                    "NumberOfComponents='3' format='{f}'>\n{b}\n"
                    "        </DataArray>\n      </Points>\n    </Piece>\n  </{k}>\n"
                    "</VTKFile>\n").format(
                        k=kind, h=header, x=extra, n=len(pts) // 3, f=fmt, b=body,
                        t=base64.b64encode(struct.pack("<Q3f", 12, 300.0, 310.0,
                                                       320.0)).decode())

        def _points(path):
            text = open(path).read()
            blob = text.split("<Points>")[1].split(">")[1].split("<")[0]
            raw = base64.b64decode("".join(blob.split()))
            return list(struct.unpack("<%df" % ((len(raw) - 8) // 4), raw[8:]))

        tmp = _tf.mkdtemp(prefix="emstudio-foam-mm-")
        try:
            tdir = os.path.join(tmp, "VTK", "c_300")
            os.makedirs(os.path.join(tdir, "boundary"))
            pts = [0.0, 0.0, 0.0, 0.04, 0.02, 0.01, -0.183, 0.5, 1.25]
            vtu = os.path.join(tdir, "internal.vtu")
            vtp = os.path.join(tdir, "boundary", "hot.vtp")
            old = os.path.join(tdir, "boundary", "ascii.vtp")
            open(vtu, "w").write(_file("UnstructuredGrid", pts))
            open(vtp, "w").write(_file("PolyData", pts[:6]))
            open(old, "w").write(_file("PolyData", pts[:6], fmt="ascii"))
            before = {p: open(p, "rb").read() for p in (vtu, vtp, old)}
            calls[:] = []
            vtk_out.show_in_freecad = _rec
            vtk_out.show_foam_case(vtu, [old, vtp])
            got = [c["path"] for c in calls]
            mm = os.path.join(tdir, vtk_out.FOAM_MM_DIR, "internal.vtu")
            mmp = os.path.join(tdir, "boundary", vtk_out.FOAM_MM_DIR, "hot.vtp")
            check("FreeCAD is handed MILLIMETRE copies of the volume and of each "
                  "patch (a file in another layout as it is), named after the "
                  "patch all the same", got == [mm, old, mmp]
                  and [c["label"].rsplit("— ", 1)[-1] for c in calls[1:]]
                  == ["ascii", "hot"], repr(got))
            want = struct.unpack("<9f", struct.pack("<9f", *[1000.0 * p for p in
                   struct.unpack("<9f", struct.pack("<9f", *pts))]))
            src, new = open(vtu).read(), open(mm).read()
            cut = lambda t: (t.split("<Points>")[0], t.split("</Points>")[1])
            named = lambda t: t.replace("Name='T'", "Name='T_temperature'")
            check("  ...the copy's points are the file's times 1000 "
                  "(0.04 m -> 40 mm) and every other byte is the same but "
                  "the field's NAME (the temperatures untouched)",
                  _points(mm) == list(want) and _points(mmp) == list(want[:6])
                  and cut(new) == tuple(named(t) for t in cut(src))
                  and cut(new) != cut(src), repr(_points(mm)[:6]))
            # FreeCAD 0.21.2 cannot show a field whose name is shorter than
            # three characters (it reads the name's last three; the load of
            # the whole object fails and NOTHING is drawn — measured
            # 2026-11-28). OpenFOAM's are T, U and p.
            names = [vtk_out.foam_field_name(n) for n in
                     ("T", "U", "p", "k", "nu", "Zz", "p_rgh", "alphat", "abc")]
            check("  ...and a field name shorter than three characters is "
                  "given one FreeCAD 0.21.2 can show (T, U, p by what they "
                  "are; any other with '_field'); three or more are kept",
                  names == ["T_temperature", "U_velocity", "p_pressure",
                            "k_turbulence_energy", "nu_viscosity", "Zz_field",
                            "p_rgh", "alphat", "abc"]
                  and all(len(n) >= 3 for n in names), repr(names))
            got_xml = vtk_out._foam_names(
                b"<PointData Scalars='p' Vectors=\"U\"><DataArray Name='T' "
                b"format='binary'><DataArray Name='p_rgh'><Piece "
                b"NumberOfPoints='42'>")
            check("  ...in the file: every DataArray's Name and the Scalars / "
                  "Vectors that point at one, and nothing else (a count, a "
                  "longer name)",
                  got_xml == b"<PointData Scalars='p_pressure' Vectors=\""
                  b"U_velocity\"><DataArray Name='T_temperature' "
                  b"format='binary'><DataArray Name='p_rgh'><Piece "
                  b"NumberOfPoints='42'>", repr(got_xml))
            check("  ...and the solved case's own files are not changed",
                  all(open(p, "rb").read() == b for p, b in before.items()))
            from emstudio.solvers.openfoam import vtk_export as _ve
            check("  ...nor is a copy ever taken for a converted file: the newest "
                  "volume and the patch list are what they were",
                  _ve.find_internal_vtu(tmp) == vtu
                  and _ve.boundary_vtps(tmp) == [old, vtp],
                  repr((_ve.find_internal_vtu(tmp), _ve.boundary_vtps(tmp))))
            def _short(text):
                # the POINTS block four base64 characters (three bytes) short
                a_, b_ = text.split("<Points>")
                blob = b_.split(">")[1].split("<")[0]
                return a_ + "<Points>" + b_.replace(blob, blob.rstrip()[:-4] + "\n", 1)

            refused = []
            for label, text in (
                    ("ascii points", _file("PolyData", pts[:6], fmt="ascii")),
                    ("a compressed file", _file("PolyData", pts[:6],
                                                extra=" compressor='vtkZLibDataCompressor'")),
                    ("a short block", _short(_file("PolyData", pts[:6]))),
                    ("appended data", _file("PolyData", pts[:6]).replace(
                        "</VTKFile>", "<AppendedData encoding='raw'>_x"
                        "</AppendedData></VTKFile>")),
                    ("not VTK", "hello")):
                p = os.path.join(tmp, "odd.vtp")
                open(p, "w").write(text)
                if os.path.exists(os.path.join(tmp, "odd-out.vtp")):
                    os.remove(os.path.join(tmp, "odd-out.vtp"))
                try:
                    vtk_out.foam_mm_copy(p, os.path.join(tmp, "odd-out.vtp"))
                    refused.append((label, "accepted"))
                except ValueError:
                    refused.append((label, os.path.exists(
                        os.path.join(tmp, "odd-out.vtp"))))
            check("  ...a layout that is not foamToVTK's is REFUSED, nothing "
                  "written (ascii points, a compressed file, a block shorter "
                  "than its header says, appended data, a file that is not "
                  "VTK)",
                  [r[1] for r in refused] == [False] * 5, repr(refused))
            p32 = os.path.join(tmp, "h32.vtp")
            open(p32, "w").write(_file("PolyData", pts[:6], header="UInt32"))
            ok32 = open(vtk_out.foam_mm_copy(p32, os.path.join(tmp, "h32-out.vtp"))
                        ).read()
            raw32 = base64.b64decode("".join(
                ok32.split("<Points>")[1].split(">")[1].split("<")[0].split()))
            check("  ...a 32-bit block header is read as one",
                  list(struct.unpack("<6f", raw32[4:])) == list(want[:6]))
            vtk_out.show_foam_case(os.path.join(tmp, "missing", "internal.vtu"), [])
            check("  ...and a file that is not there makes no folder",
                  not os.path.exists(os.path.join(tmp, "missing")))
        finally:
            import shutil as _sh
            _sh.rmtree(tmp, ignore_errors=True)
    finally:
        vtk_out.show_in_freecad = real_show

    # --- the conversion can be stopped, and runs off the GUI thread -------
    print(" the conversion can be stopped (a stand-in plays foamToVTK):")
    py = _python()
    check("a python to run the stand-in converter is present", bool(py),
          py or "none on PATH: the stop checks below could not run")
    wd = tempfile.mkdtemp(prefix="emstudio_foamvtk_stop_")
    pending = []
    race_runs = []                  # the WSL race's runs, for the cleanup
    try:
        script = os.path.join(wd, "standin.py")
        assert _STANDIN.isascii(), "the stand-in script must stay ASCII"
        with open(script, "w", encoding="utf-8") as fh:
            fh.write(_STANDIN)

        # Cancel from ANOTHER thread 0.3 s after the converter's first line,
        # as the progress dialog's Cancel arrives.
        r = _convert_run(vtk_export, py, script, wd, "cancel", "converting",
                         cancel_after_line=0.3)
        took = ((r["returned_at"] - r["cancel_at"])
                if r["returned"] and r["cancel_at"] else None)
        check("Cancel stops a RUNNING conversion, and convert() returns "
              "within 2 s of it (it used to run to its end on the GUI "
              "thread)", r["lines"] != [] and took is not None and took < 2.0,
              "still blocked after 8 s" if not r["returned"] else
              "{0} s after the Cancel".format(
                  None if took is None else round(took, 2)))
        check("  ...as the job's 'solver run aborted', never a 'produced no "
              "internal.vtu' (a stop is not a failed conversion)",
              r["returned"] and r["error"] == "solver run aborted",
              repr(r["error"])[:120])
        check("  ...and the converter's line reached the caller WHILE it ran "
              "(its heartbeat moved on after the line arrived)",
              r["lines"][:1] == ["Time = 300"]
              and (r["beat_at_line"] or 0) > 0
              and r["beat_at_return"] > r["beat_at_line"],
              "{0} / beat {1} at the line, {2} at return".format(
                  r["lines"][:1], r["beat_at_line"], r["beat_at_return"]))
        check("  ...and the stop called the WSL stop once, with the run's "
              "OpenFOAM install", r["stops"] == [r["info"]],
              "{0} call(s)".format(len(r["stops"])))
        pending.append(("Cancel", r))

        r = _convert_run(vtk_export, py, script, wd, "limit", "silent",
                         timeout=1.0)
        check("the time limit fires on the clock for a silent converter "
              "(not before 1 s, within 2.5 s)",
              r["returned"] and 0.95 <= r["elapsed"] <= 2.5,
              "{0}".format(r["elapsed"]))
        check("  ...as the job's 'timed out after 1 s and was stopped'",
              r["returned"] and "timed out after 1 s and was stopped"
              in (r["error"] or ""), repr(r["error"])[:120])
        check("  ...and the stop called the WSL stop, with the run's install",
              r["stops"] == [r["info"]], "{0} call(s)".format(
                  len(r["stops"])))
        pending.append(("time limit", r))

        r = _convert_run(vtk_export, py, script, wd, "early", "converting",
                         cancel_first=True)
        check("a Cancel BEFORE the launch is the job's 'solver run aborted' "
              "and sends nothing into WSL (no converter of ours is running "
              "there)", r["returned"] and r["error"] == "solver run aborted"
              and r["stops"] == [] and r["lines"] == [],
              "{0!r}, {1} stop call(s), {2} line(s)".format(
                  r["error"], len(r["stops"]), len(r["lines"])))

        r = _convert_run(vtk_export, py, script, wd, "bytes", "bad-bytes")
        check("output the locale cannot decode (a UTF-8 path, a stray byte) "
              "does not end the conversion: read as UTF-8 with replacement, "
              "as before", r["returned"] and r["error"] is None
              and (r["vtu"] or "").endswith("internal.vtu")
              and any("\u00c1lvaro" in ln for ln in r["lines"]),
              "{0!r} / {1!r}".format(r["error"], r["lines"][:1]))

        r = _convert_run(vtk_export, py, script, wd, "wrote", "wrote-then-"
                         "failed")
        rc = r["job"].returncode if r["job"] is not None else None
        check("a converter that wrote internal.vtu and THEN exited 1 is "
              "still a success (output trusted over the exit code, as "
              "before)", r["returned"] and r["error"] is None and rc == 1
              and (r["vtu"] or "").endswith("internal.vtu"),
              "exit {0!r}: {1!r} / {2!r}".format(rc, r["vtu"], r["error"]))
        check("  ...and an exit is no stop: nothing sent into WSL",
              r["returned"] and r["error"] is None and bool(r["vtu"])
              and r["stops"] == [], "{0} call(s)".format(len(r["stops"])))

        r = _convert_run(vtk_export, py, script, wd, "fatal", "fatal")
        check("a converter that wrote nothing fails as 'produced no "
              "internal.vtu (exit 1)', quoting its own last output",
              r["returned"] and "produced no internal.vtu (exit 1)"
              in (r["error"] or "") and "FOAM FATAL ERROR"
              in (r["error"] or ""), repr(r["error"])[:160])

        # A converter STOPPED by something other than this run's own Cancel
        # or limit (2026-10-20). The written-then-non-zero rule above is for
        # a converter that FINISHED writing and then failed; one cut off by
        # a stop signal may not have finished, and the part it wrote was
        # returned as the field. The partial file is checked to EXIST, so
        # the old rule really would have returned it.
        r = _convert_run(vtk_export, py, script, wd, "stopped", "stopped-143")
        part = os.path.join(wd, "stopped", "VTK", "case_300", "internal.vtu")
        check("a converter cut off by a stop signal after writing PART of "
              "internal.vtu (exit 143: the shell's spelling of a SIGTERM "
              "death) is a failure naming it, never a success on that part",
              r["returned"] and r["vtu"] is None and os.path.isfile(part)
              and "stopped by SIGTERM (exit 143)" in (r["error"] or ""),
              "{0!r} / partial file there: {1}".format(
                  (r["error"] or "")[:90], os.path.isfile(part)))
        if os.name != "nt":
            r = _convert_run(vtk_export, py, script, wd, "killed", "sigkill")
            part = os.path.join(wd, "killed", "VTK", "case_300",
                                "internal.vtu")
            rc = r["job"].returncode if r["job"] is not None else None
            check("  ...and one REALLY killed (SIGKILL, as the out-of-memory "
                  "killer sends) under a real shell, which reports it as "
                  "exit 137, fails the same way", r["returned"]
                  and r["vtu"] is None and os.path.isfile(part) and rc == 137
                  and "stopped by SIGKILL (exit 137)" in (r["error"] or ""),
                  "exit {0!r}: {1!r}".format(rc, (r["error"] or "")[:90]))
        else:
            print("  n/a   a converter REALLY killed by a signal: Windows has "
                  "no signals (a killed process exits with its killer's "
                  "code; the WSL route has its own guard, below)")
        rule = getattr(vtk_export, "_stopped_by_signal", None)
        stop_codes = {-1: "SIGHUP", -2: "SIGINT", -9: "SIGKILL",
                      -15: "SIGTERM", 129: "SIGHUP", 130: "SIGINT",
                      137: "SIGKILL", 143: "SIGTERM"}
        # Ordinary exits (foamToVTK's 0/1, the command's own 90/91), the
        # signal NUMBERS as plain codes, crashes in either spelling (SIGABRT
        # 6/134, SIGSEGV 11/139) and a Windows status: all still judged by
        # the output, as before.
        plain = (None, 0, 1, 2, 9, 15, 90, 91, 134, 139, -6, -11, 255,
                 3221225477)
        got = {rc: rule(rc) for rc in stop_codes} if rule else {}
        check("the stop-signal rule reads HUP, INT, KILL and TERM in both "
              "spellings (-N from the process itself, 128+N from a shell "
              "above it)", got == stop_codes, repr(got))
        got = {rc: rule(rc) for rc in plain} if rule else {}
        check("  ...and nothing else: an ordinary exit, a bare signal "
              "number, a crash (SIGABRT, SIGSEGV) or a Windows status is "
              "still judged by its output", bool(got)
              and all(v == "" for v in got.values()),
              repr({k: v for k, v in got.items() if v}))

        # The stop inside WSL itself: the command, and only on that route.
        from emstudio.setup import openfoam as of_setup
        import subprocess as _sp

        ran = []
        real_run, real_wsl = _sp.run, of_setup._wsl_exe

        class _Wsl:
            wsl_distro = "EMStudio-OpenFOAM"

        class _Native:
            wsl_distro = ""

        class _Both:
            # A native install AND a distro: runner._command runs the
            # native one, so a stop by name in the distro reaches nothing
            # of this run's (and a launch must not wait on WSL stops).
            wsl_distro = "EMStudio-OpenFOAM"
            native_root = r"C:\OpenFOAM"

        kws = []
        try:
            _sp.run = lambda argv, **kw: ran.append(list(argv)) or kws.append(
                kw)
            of_setup._wsl_exe = lambda: "wsl.exe"
            got = vtk_export.stop_in_wsl(_Wsl(), windows=True)
            check("on the WSL route a stop runs `wsl -d <distro> --exec pkill -f "
                  "foamToVTK` inside the distro (the runner's own way)",
                  ran == [["wsl.exe", "-d", "EMStudio-OpenFOAM", "--exec",
                           "pkill", "-f", "foamToVTK"]] and got == ran[0],
                  repr(ran))
            # The SHIPPED bounds (review, 2026-10-20: the race scenarios
            # below shorten them, so nothing else reads them; a 2 s wait
            # passed every check). The launch wait must outlast the stop's
            # own wsl.exe bound, or a healthy but slow stop makes every
            # re-click refuse; the hold after a timed-out stop is the
            # documented assumption (as long again as that bound), and the
            # bound must be what stop_in_wsl really hands subprocess.run.
            num = (int, float)
            t_stop = getattr(vtk_export, "_WSL_STOP_TIMEOUT_S", None)
            t_wait = getattr(vtk_export, "_WSL_STOP_WAIT_S", None)
            t_hold = getattr(vtk_export, "_WSL_LATE_STOP_HOLD_S", None)
            given = kws[0].get("timeout") if kws else None
            check("  ...bounded by _WSL_STOP_TIMEOUT_S ({0} s, what it hands "
                  "subprocess.run: {1}); the shipped launch wait ({2} s) is "
                  "LONGER, and the hold after a timed-out stop ({3} s) at "
                  "least as long".format(t_stop, given, t_wait, t_hold),
                  all(isinstance(v, num) for v in (t_stop, t_wait, t_hold))
                  and given == t_stop and t_stop > 0 and t_wait > t_stop
                  and t_hold >= t_stop,
                  "stop {0!r}, given {1!r}, wait {2!r}, hold {3!r}".format(
                      t_stop, given, t_wait, t_hold))
            ran[:] = []
            none = (vtk_export.stop_in_wsl(_Native(), windows=True),
                    vtk_export.stop_in_wsl(_Wsl(), windows=False),
                    vtk_export.stop_in_wsl(_Both(), windows=True))
            check("  ...and on no other route (native Windows; not Windows; "
                  "a native install, which runner._command picks before a "
                  "distro)", ran == [] and none == (None, None, None),
                  repr(ran))
            route = getattr(vtk_export, "_wsl_route", None)
            table = ([route(i, w) for i, w in ((_Wsl(), True), (_Wsl(), False),
                                               (_Native(), True),
                                               (_Both(), True))]
                     if route else None)
            check("  ...and convert()'s own route test (what makes a launch "
                  "wait for a stop by name) agrees: WSL only for a distro on "
                  "Windows with no native install",
                  table == [True, False, False, False], repr(table))
            ran[:] = []
            here = vtk_export.stop_in_wsl(_Wsl())
            want = ([["wsl.exe", "-d", "EMStudio-OpenFOAM", "--exec",
                      "pkill", "-f", "foamToVTK"]] if os.name == "nt" else [])
            check("  ...and left to the platform, this one ({0}) decides "
                  "right".format(os.name), ran == want
                  and here == (want[0] if want else None), repr(ran))
        finally:
            _sp.run, of_setup._wsl_exe = real_run, real_wsl

        # --- the WSL route: a stop by name never reaches the next one ------
        # (2026-10-20.) `pkill -f foamToVTK` reaches EVERY converter in the
        # distro. Before this, a conversion started in the second or so
        # between a Cancel and its pkill landing was killed by it, and the
        # internal.vtu it had half-written came back as the field —
        # reproduced, simulated route, 10 of 12 timings (record below).
        print(" the WSL route: a stop by name never reaches the next "
              "conversion (simulated route, stand-ins):")
        wsl_cmd = ["wsl.exe", "-d", "EMStudio-OpenFOAM", "--exec", "pkill",
                   "-f", "foamToVTK"]
        stops_obj = getattr(vtk_export, "_WSL_STOPS", None)

        def _t(when, origin):
            return None if when is None or origin is None else round(
                when - origin, 2)

        # 1. The audit's re-click, at its worst: B starts at the very
        #    instant A's Cancel reaches its job (in FreeCAD, the progress
        #    dialog's poll, within 200 ms of the click; a re-click inside
        #    those 200 ms is the sent-count case, 3 below), before A's
        #    worker has even noticed it.
        with _WslRace(vtk_export, py, script, wd) as race:
            box = {}

            def a_line(r, race=race, box=box):
                def cancel_and_reclick():
                    race.cancel(r)
                    box["b"] = race.start("reclick_b", "slow-write")
                threading.Timer(0.3, cancel_and_reclick).start()

            a = race.start("reclick_a", "converting", on_line=a_line)
            race.finish()
        race_runs.extend(race.runs)
        b, st = box.get("b"), (race.stops[0] if race.stops else {})
        b_at = race.launched(b) if b else None
        check("re-click: A's Cancel stops it ('solver run aborted') and "
              "sends ONE stop by name into the distro",
              a["error"] == "solver run aborted"
              and [s["argv"] for s in race.stops] == [wsl_cmd],
              "{0!r}, {1} stop(s)".format(a["error"], len(race.stops)))
        check("  ...B, started at the very instant that Cancel reached A's "
              "job, launches only AFTER the stop has returned (before "
              "2026-10-20 it launched at once, and the stop killed it)",
              b_at is not None and "end" in st and b_at >= st["end"],
              "B launched {0} s after the Cancel; the stop ran {1}-{2} s"
              .format(_t(b_at, a["cancel_at"]),
                      _t(st.get("start"), a["cancel_at"]),
                      _t(st.get("end"), a["cancel_at"])))
        # (Its line callback: in FreeCAD that is the Report view; the
        # progress dialog itself keeps its "Converting …" bar.)
        check("  ...says why it waits",
              b is not None and len(b["notes"]) == 1
              and "earlier conversion's stop" in b["notes"][0],
              repr(b["notes"] if b else None))
        # The negative control (review, 2026-10-20: a note said on EVERY
        # WSL launch passed): A launched with nothing pending.
        check("  ...and A, launched with nothing pending, says no such "
              "thing", a["notes"] == [] and a["lines"] != [],
              "notes {0!r}, {1} line(s)".format(a["notes"], len(a["lines"])))
        check("  ...and converts to its END: a success, its internal.vtu "
              "complete, nothing of it killed", b is not None
              and b["error"] is None and (b["vtu"] or "").endswith(
                  "internal.vtu") and race.vtu_state(b) == "complete"
              and st.get("killed") == [],
              "{0!r} / {1} / killed {2}".format(
                  b and b["error"], b and race.vtu_state(b),
                  st.get("killed")))
        # CancelScope.cancel() copies its job list, then aborts OUTSIDE its
        # lock, so a Cancel can reach a job that has just finished. A stop
        # it marked then would be left pending for good, and every later
        # launch would wait 30 s and refuse.
        jb = race.job(b) if b else None
        if jb is not None:
            jb.abort()
        check("  ...and a Cancel reaching B's job after it finished leaves "
              "no stop pending", jb is not None and stops_obj is not None
              and stops_obj.pending == 0,
              "pending {0}".format(getattr(stops_obj, "pending", None)))

        # 2. Cancelled while it waits: nothing launched, and no wait out.
        with _WslRace(vtk_export, py, script, wd) as race:
            box = {}

            def a_line(r, race=race, box=box):
                def go():
                    race.cancel(r)
                    nb = box["b"] = race.start("waitcancel_b", "slow-write")
                    threading.Timer(0.2, race.cancel, (nb,)).start()
                threading.Timer(0.3, go).start()

            race.start("waitcancel_a", "converting", on_line=a_line)
            race.finish()
        race_runs.extend(race.runs)
        b, st = box.get("b"), (race.stops[0] if race.stops else {})
        took = (_t(b["returned_at"], b["cancel_at"]) if b else None)
        check("a re-click cancelled WHILE it waits returns at once as "
              "'solver run aborted' (within 0.3 s, before the stop it waited "
              "for ended) and never launches", b is not None
              and b["error"] == "solver run aborted" and took is not None
              and took < 0.3 and "end" in st and b["returned_at"] < st["end"]
              and race.launched(b) is None and b["lines"] == [],
              "{0!r}, {1} s after its Cancel, launched: {2}".format(
                  b and b["error"], took, b and race.launched(b) is not None))

        # 3. Another conversion's stop lands mid-run. From the GUI that is a
        #    re-click inside the 200 ms before the dialog's poll acts on a
        #    Cancel; two at once, as here, needs a macro (every conversion
        #    runs behind a modal box). The killed stand-in exits a PLAIN 1
        #    with a half-written file, so neither the exit code nor the file
        #    can tell — only convert()'s count of stops sent can.
        with _WslRace(vtk_export, py, script, wd) as race:
            b = race.start("together_b", "slow-write",
                           on_line=lambda r, race=race: race.stop_later(0.2))
            race.finish()
        race_runs.extend(race.runs)
        st = race.stops[0] if race.stops else {}
        jb = race.job(b)
        rc = jb.returncode if jb is not None else None
        check("two at once: a run during which another conversion's stop by "
              "name was sent is a FAILURE saying so — never a success on "
              "what that stop cut short", b["vtu"] is None
              and "another conversion" in (b["error"] or ""),
              repr((b["error"] or "")[:100]))
        check("  ...and that stop DID cut it short: its internal.vtu is "
              "partial and its exit a plain 1", st.get("killed")
              == ["together_b"] and race.vtu_state(b) == "CUT SHORT"
              and rc == 1, "killed {0}, file {1}, exit {2!r}".format(
                  st.get("killed"), race.vtu_state(b), rc))
        check("  ...and B, launched with nothing pending, said nothing about "
              "waiting", b["notes"] == [] and b["lines"] != [],
              "notes {0!r}".format(b["notes"]))
        # The rule fails such a run WHATEVER its exit says (review,
        # 2026-10-20: the case above exits 1, so a rule relaxed to non-zero
        # exits passed every check — and a relay that reports 0 for a
        # killed converter then returned the cut-short file as the field).
        if os.name != "nt":
            with _WslRace(vtk_export, py, script, wd) as race:
                b0 = race.start("together0_b", "slow-write-0",
                                on_line=lambda r, race=race:
                                race.stop_later(0.2))
                race.finish()
            race_runs.extend(race.runs)
            st0 = race.stops[0] if race.stops else {}
            jb0 = race.job(b0)
            rc0 = jb0.returncode if jb0 is not None else None
            check("  ...and the same when the cut-short converter EXITS 0 (a "
                  "relay that reports success): still a FAILURE saying so",
                  b0["vtu"] is None and "another conversion"
                  in (b0["error"] or "") and st0.get("killed")
                  == ["together0_b"] and race.vtu_state(b0) == "CUT SHORT"
                  and rc0 == 0,
                  "{0!r}; killed {1}, file {2}, exit {3!r}".format(
                      (b0["error"] or "")[:60], st0.get("killed"),
                      race.vtu_state(b0), rc0))
        else:
            print("  n/a   ...the same with a cut-short converter exiting 0: "
                  "TerminateProcess here always gives 1 (checked above)")

        # 3b. The stop-signal rule on the WSL route too (review, 2026-10-20:
        #     it ran only on the native route, so skipping it on this one
        #     passed). No stop of this process is sent: only the exit code
        #     can tell. Real wsl.exe passes 143/137 on and reports a bare
        #     15 / 9 when its own process is killed (measured 2026-12-07);
        #     this pins that convert() reads all of them on this route.
        with _WslRace(vtk_export, py, script, wd) as race:
            s143 = race.start("wslsig_143", "stopped-143")
            s137 = (race.start("wslsig_137", "sigkill")
                    if os.name != "nt" else None)
            race.finish()
        race_runs.extend(race.runs)
        ok137 = s137 is None or (
            s137["vtu"] is None and race.vtu_state(s137) == "CUT SHORT"
            and "stopped by SIGKILL (exit 137)" in (s137["error"] or ""))
        check("on the WSL route too, a converter whose exit says a stop "
              "signal ended it after a partial write fails naming it (143; "
              "and 137, REALLY killed, on Linux/macOS), with no stop of "
              "ours sent", race.stops == [] and s143["vtu"] is None
              and race.vtu_state(s143) == "CUT SHORT"
              and "stopped by SIGTERM (exit 143)" in (s143["error"] or "")
              and ok137, "{0!r} / {1!r}; {2} stop(s)".format(
                  (s143["error"] or "")[:50],
                  s137 and (s137["error"] or "")[:50], len(race.stops)))

        # 3c. The relay's own spelling (2026-12-07): a stop by name from
        #     OUTSIDE this FreeCAD kills the bash wsl.exe started, and
        #     wsl.exe then exits with the bare signal number. On the WSL
        #     route that is a stopped converter; on any other route 15 is an
        #     ordinary exit, still judged by the output.
        with _WslRace(vtk_export, py, script, wd) as race:
            s15 = race.start("wslsig_15", "stopped-15")
            race.finish()
        race_runs.extend(race.runs)
        check("on the WSL route a converter whose relay exits 15 after a "
              "partial write (killed from outside this FreeCAD) fails "
              "naming SIGTERM, with no stop of ours sent",
              race.stops == [] and s15["vtu"] is None
              and race.vtu_state(s15) == "CUT SHORT"
              and "stopped by SIGTERM (exit 15)" in (s15["error"] or ""),
              "{0!r}; {1} stop(s)".format((s15["error"] or "")[:60],
                                          len(race.stops)))
        wsl_rule = {rc: rule(rc, wsl=True) for rc in (
            9, 15, 137, 143, 0, 1, 2, 7, 90, 91)} if rule else {}
        check("  ...the rule on that route: 9 and 15 are SIGKILL and SIGTERM "
              "beside 137 and 143; 0, 1 (foamToVTK's own failure), 2, 7, "
              "90 and 91 are ordinary exits",
              wsl_rule == {9: "SIGKILL", 15: "SIGTERM", 137: "SIGKILL",
                           143: "SIGTERM", 0: "", 1: "", 2: "", 7: "",
                           90: "", 91: ""}, repr(wsl_rule))

        # 4. A stop that never finishes (a bug, or a wsl.exe past its own
        #    15 s bound): the launch must refuse, never launch into it.
        #    Beside it, 8 more launches wait on the same stuck stop and are
        #    cancelled at 8 phases, 0.04 s apart, of the wait's look-out for
        #    its own Cancel (review, 2026-10-20: one Cancel at 0.2 s fell on
        #    the grid of a 0.25 s look-out as well as of the shipped 0.1 s,
        #    so a 2.5x slower one passed). Spread over 0.28 s, one phase
        #    lands just after a look-out of any period up to that, so the
        #    slowest answer is ~the period: 0.1 s shipped; 0.17 s allowed
        #    (scheduling margin); a 0.25 s look-out answers in >= 0.21 s.
        with _WslRace(vtk_export, py, script, wd) as race:
            stuck = stops_obj.ticket() if stops_obj is not None else None
            real_wait = getattr(vtk_export, "_WSL_STOP_WAIT_S", None)
            phase = []
            try:
                if stuck is not None:
                    stops_obj.begin(stuck)
                vtk_export._WSL_STOP_WAIT_S = 0.5
                b = race.start("stuck_b", "converting")
                for i in range(8):
                    w = race.start("phase_%d" % i, "converting")
                    threading.Timer(0.13 + 0.04 * i, race.cancel,
                                    (w,)).start()
                    phase.append(w)
                race.finish(bound=5.0)
            finally:
                if real_wait is None:
                    vtk_export.__dict__.pop("_WSL_STOP_WAIT_S", None)
                else:
                    vtk_export._WSL_STOP_WAIT_S = real_wait
                if stuck is not None:
                    stops_obj.end(stuck)
        race_runs.extend(race.runs)
        took = _t(b["returned_at"], b["started_at"])
        check("a stop that never finishes: the launch waits its bound "
              "(shortened to 0.5 s here; the shipped one is pinned above) "
              "and then REFUSES, launching nothing",
              "did not finish within 0.5 s" in (b["error"] or "")
              and race.launched(b) is None and took is not None
              and 0.45 <= took <= 2.0,
              "{0!r} after {1} s, launched: {2}".format(
                  (b["error"] or "")[:60], took,
                  race.launched(b) is not None))
        tooks = [_t(w["returned_at"], w["cancel_at"]) for w in phase]
        check("  ...and a launch cancelled while it waits answers within "
              "0.17 s at EVERY one of 8 phases of its look-out (0.1 s "
              "shipped), as 'solver run aborted', never launching",
              len(phase) == 8 and all(
                  w["error"] == "solver run aborted"
                  and race.launched(w) is None for w in phase)
              and all(t is not None and t < 0.17 for t in tooks),
              "answered {0} s after each Cancel; errors {1}".format(
                  tooks, sorted({(w["error"] or "")[:30] for w in phase})))

        # 5. The time limit is decided INSIDE the job, not at a click: a
        #    conversion started just as that stop goes into WSL must wait
        #    for it too.
        with _WslRace(vtk_export, py, script, wd) as race:
            box = {}
            race.on_stop_start = lambda race=race, box=box: box.setdefault(
                "b", race.start("limit_b", "slow-write"))
            a = race.start("limit_a", "silent", timeout=1.0)
            race.finish()
        race_runs.extend(race.runs)
        b, st = box.get("b"), (race.stops[0] if race.stops else {})
        b_at = race.launched(b) if b else None
        check("the time limit too: A's limit-stop sends one stop by name, "
              "and a conversion started as it goes into WSL launches only "
              "after it returned, then converts to its end",
              "timed out after 1 s" in (a["error"] or "")
              and len(race.stops) == 1 and b_at is not None and "end" in st
              and b_at >= st["end"] and b["error"] is None
              and race.vtu_state(b) == "complete",
              "{0!r}; B launched {1} s after the stop began (it ended at "
              "{2} s): {3!r}".format(
                  (a["error"] or "")[:40], _t(b_at, st.get("start")),
                  _t(st.get("end"), st.get("start")),
                  b and b["error"]))

        # 6. A stop whose wsl.exe call TIMES OUT (review, 2026-10-20). run()
        #    ends wsl.exe at its bound, but ending a relay need not end what
        #    it started inside the distro: here the pkill lands 0.5 s after
        #    the timeout, on whatever runs then. Released at the timeout, a
        #    waiting re-click launched, was killed by it and came back as a
        #    success on a cut-short file (its launch mark already counted
        #    that stop). The hold is shortened to 1.0 s here (15 s shipped).
        #    C, converting since before the stop, is the POSITIVE control:
        #    the late kill must reach it, or "nothing of B was killed" would
        #    pass with a kill that never landed.
        with _WslRace(vtk_export, py, script, wd) as race:
            race.times_out = (0.2, 0.5)
            real_hold = getattr(vtk_export, "_WSL_LATE_STOP_HOLD_S", None)
            box = {}
            try:
                vtk_export._WSL_LATE_STOP_HOLD_S = 1.0

                def a_line(r, race=race, box=box):
                    def cancel_and_reclick():
                        race.cancel(r)
                        box["b"] = race.start("late_b", "slow-write")
                    threading.Timer(0.3, cancel_and_reclick).start()

                c = race.start("late_c", "converting")
                a = race.start("late_a", "converting", on_line=a_line)
                race.finish()
            finally:
                if real_hold is None:
                    vtk_export.__dict__.pop("_WSL_LATE_STOP_HOLD_S", None)
                else:
                    vtk_export._WSL_LATE_STOP_HOLD_S = real_hold
        race_runs.extend(race.runs)
        b, st = box.get("b"), (race.stops[0] if race.stops else {})
        b_at = race.launched(b) if b else None
        check("a stop whose wsl.exe call TIMES OUT, its pkill landing 0.5 s "
              "later: a re-click is held past that (1.0 s here), launches "
              "after it landed and converts to its end — never a success on "
              "what it cut short", a["error"] == "solver run aborted"
              and len(race.stops) == 1 and "landed" in st
              and b_at is not None and b_at >= st["landed"]
              and b["error"] is None and race.vtu_state(b) == "complete"
              and "late_b" not in st.get("killed", ["late_b"]),
              "B launched {0} s after the timeout, the kill landed at {1} s "
              "(killed {2}); B: {3!r}, file {4}".format(
                  _t(b_at, st.get("end")), _t(st.get("landed"), st.get("end")),
                  st.get("killed"), b and (b["error"] or "")[:60],
                  b and race.vtu_state(b)))
        check("  ...and that late kill DID land: it killed C, converting "
              "since before the stop, which fails as one a stop by name went "
              "in on", st.get("killed") == ["late_c"] and c["vtu"] is None
              and "another conversion" in (c["error"] or ""),
              "killed {0}; C: {1!r}".format(st.get("killed"),
                                            (c["error"] or "")[:60]))
        check("  ...and leaves no stop pending", stops_obj is not None
              and stops_obj.pending == 0,
              "pending {0}".format(getattr(stops_obj, "pending", None)))

        # Every caller hands the conversion to the progress runner.
        sites, bare = _convert_call_sites()
        print("  convert() call sites read: {0}".format(", ".join(sites)))
        check("the three callers are found (Show Convection Field, the "
              "Solid Convection and CHT dialogs: the scan sees what it "
              "must)",
              # At least these three: a tree may hold a further caller of
              # its own, and the next check holds EVERY one found — theirs
              # too — to running off the GUI thread.
              len(sites) >= 3 and {s.split(":")[0] for s in sites}
              >= {"emstudio/commands.py",
                  "emstudio/ui/solid_convection_dialog.py",
                  "emstudio/ui/cht_dialog.py"}
              and len([s for s in sites if s.split(":")[0] in (
                  "emstudio/commands.py", "emstudio/ui/solid_convection_dialog.py",
                  "emstudio/ui/cht_dialog.py")]) == 3, repr(sites))
        check("every one runs the conversion in a function handed to "
              "run_generic_gui (off the GUI thread, with a Cancel)",
              sites and not bare, repr(bare))

        # The absence checks, after one shared wait.
        time.sleep(0.6)
        for label, r in pending:
            now = _beat(r["beat"])
            detail = "heartbeat {0} at return, {1} 0.6 s later".format(
                r["beat_at_return"], now)
            check("{0}: the stand-in was alive (its heartbeat was seen)"
                  .format(label), r["beat_at_return"] > 0, detail)
            check("{0}: ...and is GONE afterwards (heartbeat stands still)"
                  .format(label), r["beat_at_return"] > 0
                  and now == r["beat_at_return"], detail)
    finally:
        # Only a stand-in still BEATING is killed (see _kill_standin).
        before = {r["beat"]: _beat(r["beat"]) for _l, r in pending}
        before.update((r["beat"], _beat(r["beat"])) for r in race_runs)
        time.sleep(0.2)
        for beat_path, h in before.items():
            if _beat(beat_path) != h:
                _kill_standin(beat_path)
        shutil.rmtree(wd, ignore_errors=True)

    print("")
    if FAILURES:
        print("FAILED {0} check(s): {1}".format(
            len(FAILURES), "; ".join(FAILURES[:5])))
        return 1
    print("FOAM-VTK-EXPORT GATE PASSED")
    return 0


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
    if rc != 0:
        raise SystemExit("foam-vtk-export validation failed")
    sys.exit(0)
