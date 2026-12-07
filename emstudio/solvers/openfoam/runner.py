# SPDX-License-Identifier: LGPL-2.1-or-later
"""Drive an OpenFOAM case through whichever install discovery resolved.

One dispatch point for all three routes so the rest of the package never has
to know which it got:

* **native Windows** — ESI's mingw build, driven through the MSYS2 bash it
  ships. ⚠ Always from a plain ``subprocess``; a parent MSYS shell (Git Bash)
  hands the child its own mount table and ``/home/ofuser`` stops resolving,
  which looks exactly like a broken install.
* **WSL2 distro** — ``wsl -d <distro> --exec bash -lc`` (never ``--``: see
  ``setup.openfoam.WSL_EXEC``).
* **POSIX** — the local shell.

A LOGIN shell (``-l``) is required on the native route: without it MSYS2's own
PATH is unset, ``dirname`` is missing, and sourcing OpenFOAM's bashrc dies
half-way, leaving a plausible-looking but truncated result.

⚠ **The exit code of a piped command is the LAST command's.** ``blockMesh |
head`` returns 0 while blockMesh is dying. Nothing here pipes; each step's own
status is what gets recorded.
"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import sys
import time

from emstudio import procutil
from emstudio.setup import openfoam as _setup
from emstudio.solvers.base import SolverError
from emstudio.solvers.openfoam.bundle import BundleCase, write_bundle
from emstudio.solvers.openfoam.wind import WindCase, write_wind
from emstudio.solvers.openfoam.cylinder import CylinderCase, write_cylinder
from emstudio.solvers.openfoam.parser import (MixedBundleNusselt,
                                              latest_time_dir,
                                              nusselt_cylinder_from_field,
                                              nusselt_from_field,
                                              nusselt_from_patch,
                                              read_internal_field,
                                              read_patch_values,
                                              forces_from_log,
                                              force_history_from_log)
from emstudio.solvers.openfoam.writer import CavityCase, L, write_cavity
from emstudio.solvers.openfoam.cht import (ChtCase, write_cht,
                                           write_region_fields,
                                           SOLID_REGION as _CHT_SOLID,
                                           FLUID_REGION as _CHT_FLUID)
from emstudio.solvers.openfoam.solid import (SolidCase, SolidResult,
                                             write_solid)

__all__ = ["run_chain", "run_cavity", "run_cylinder", "run_bundle",
           "run_wind", "run_solid"]

#: The meshing + solving chain for the cavity. blockMesh only — no
#: snappyHexMesh, which is what keeps this runnable as a gate.
CAVITY_STEPS = ("blockMesh", "checkMesh", "buoyantBoussinesqSimpleFoam")


def _to_posix(path):
    r"""C:\a\b -> /c/a/b for the MSYS2 and WSL shells alike."""
    path = os.path.abspath(path)
    drive, rest = os.path.splitdrive(path)
    if not drive:
        return path
    return "/" + drive[0].lower() + rest.replace("\\", "/")


#: Put first in every step that runs inside a WSL distro. ⚠ WHY: EMStudio's
#: own distro (and a stock imported rootfs) has ONE user, root, and Open MPI
#: refuses to start as root — "mpirun has detected an attempt to run as
#: root", exit 1 — unless BOTH of these are set. Measured on the Windows VM
#: 2026-12-07: a 2-rank cavity chain through the distro got as far as
#: decomposePar and failed at mpirun, so the one route Windows has to a
#: parallel run (the native build has no MPI) had never run one. Open MPI's
#: reason for refusing is the damage a slip can do to a machine's file
#: system as root; here that machine is a distro that exists to run these
#: steps and holds nothing else. Only for root, so a distro with a user of
#: its own is asked nothing; only on this route, so Linux and macOS keep Open
#: MPI's protection as it is.
_WSL_ROOT_MPI = ('if [ "$(id -u)" = 0 ]; then export OMPI_ALLOW_RUN_AS_ROOT=1 '
                 'OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1; fi\n')


def _command(info, script, case_dir):
    """The argv that runs `script` with the OpenFOAM environment sourced.

    ⚠ **Both interpolations are shell-quoted, and they have to be.** This text
    is handed to ``bash -lc``, so every character in the case directory and in
    the bashrc path is shell SYNTAX, not data. Hand-rolled ``'%s'`` quoting
    breaks on the first apostrophe — a path like ``/home/bob's cases/run`` ends
    the quote and the remainder is executed as commands. The bashrc was not
    quoted at all, so a space in it silently truncated the source line and the
    step then failed with a misleading "OpenFOAM environment not found".
    Neither is exotic: FreeCAD documents live wherever the user keeps them, and
    macOS puts things under "Application Support".
    """
    posix_case = _to_posix(case_dir)
    cd = "cd %s || exit 91\n" % shlex.quote(posix_case)
    full = ". %s >/dev/null 2>&1 || exit 90\n%s%s" % (
        shlex.quote(info.bashrc), cd, script)
    if getattr(info, "native_root", ""):
        return [info.native_bash, "-lc", full]
    if getattr(info, "wsl_distro", ""):
        # WSL sees the Windows disk under /mnt/<drive>, not /<drive>.
        # ⚠ Rebuild the cd line rather than string-replacing it: the old
        # replace searched for the hand-quoted form, so the moment quoting
        # changed it would have matched nothing and silently left the path
        # un-translated — the case would run in the wrong directory.
        full = _WSL_ROOT_MPI + full.replace(
            cd, "cd %s || exit 91\n" % shlex.quote("/mnt" + posix_case), 1)
        # --exec, never "--": with "--" the distro's default shell expanded
        # the step's `$?` first and every step read rc=0 (see WSL_EXEC).
        return [_setup._wsl_exe(), "-d", info.wsl_distro, _setup.WSL_EXEC,
                "bash", "-lc", full]
    return ["bash", "-lc", full]


#: The step's parent-death watchdog (POSIX), started first in the step's
#: bash. ⚠ WHY: each step runs in a SESSION of its own (the MPI-rank stop
#: needs that handle — see ``_stop_session``), so nothing that ends FreeCAD
#: reaches it. Measured 2026-10-19 (build-logs/openfoam-step-outlives-
#: freecad-2026-10-19/): Ctrl-C, `timeout`'s SIGTERM and a closed terminal
#: sent to FreeCAD's group, a SIGKILL and a segfault of FreeCAD — the step
#: ran on in 40 of 40 cases (0.21.2 and 1.1.4, Linux and macOS, serial and
#: MPI); a CFD solve would have run for hours to an end nobody reads.
#:
#: How: run_chain keeps the WRITE end of a pipe and hands the step only the
#: read end (``pass_fds``; os.pipe() fds are not inherited by anything
#: else, and ``_watch_pipe`` keeps both ends off fds 0-2). ``cat`` blocks
#: on it, costing nothing, and ends — exit 0 — the instant the last write
#: end closes, which the kernel does however this process dies, crash and
#: SIGKILL included. No polling, so no pid that could be recycled is ever
#: trusted. Then: SIGTERM the step's process group (bash, mpirun, a serial
#: solver; mpirun stops its ranks itself, 1-2.2 s, measured), and SIGKILL
#: the group ``_WATCHDOG_KILL_S`` later for anything that ignored it.
#: ⚠ Ranks lead groups of their own, so that SIGKILL cannot reach them:
#: they rest on mpirun's own SIGTERM handling.
#:
#: ⚠ ``cat``, NOT bash's ``read``: bash applies ``TMOUT`` to every ``read``,
#: and hardened machines set ``readonly TMOUT=900`` in /etc/profile.d, which
#: ``bash -l`` sources for every step — the watchdog then took a timeout for
#: FreeCAD's death and killed a healthy step at 15 minutes (review,
#: 2026-10-19: reproduced with TMOUT=2, step failed at 2.02 s; on bash 3.2 a
#: timed-out ``read`` returns the same status as end-of-file, and
#: ``readonly`` blocks unsetting it). ``&&``: only a CLEAN end-of-file
#: counts — a ``cat`` killed by an ordinary Cancel's SIGTERM exits 143 and
#: the watchdog does nothing. ``trap "" TERM`` comes only after that, so
#: while it waits the watchdog dies with the session on a Cancel — one that
#: ignored SIGTERM throughout would hold every stop to the full grace.
#: On normal completion the step's bash SIGKILLs the watchdog shell before
#: exiting (its ``cat`` then ends harmlessly when run_chain closes the write
#: end, with no shell left to act). Output goes to /dev/null so it never
#: holds the pipes communicate() reads. ``$$`` in a ( ) subshell is the
#: step's bash — the session and group leader.
_WATCHDOG = ('( cat <&%(fd)d >/dev/null && { trap "" TERM; kill -TERM -- -$$; '
             'sleep %(kill_s)d; kill -KILL -- -$$; } ) </dev/null >/dev/null 2>&1 &\n'
             'emst_watchdog=$!\n')

#: Seconds between the watchdog's SIGTERM and its SIGKILL. Longer than
#: anything mpirun needs to stop its ranks (2.2 s at most, measured) — a
#: SIGKILL inside that would orphan them, the very race ``_stop_session``
#: exists to avoid — and nobody is waiting: FreeCAD is already gone.
_WATCHDOG_KILL_S = 10


def _watch_pipe():
    """The watchdog's pipe, ``(read_end, write_end)``, both at fd 3 or above.

    ⚠ os.pipe() takes the LOWEST free fds. In a process started with stdin,
    stdout or stderr closed, an end lands on 0, 1 or 2 — and the step's own
    redirections (Popen's dup2 of stdout/stderr, the watchdog's ``</dev/null
    >/dev/null``) replace exactly those before the watchdog reads, so it saw
    end-of-file at once and stopped EVERY step at once (review, 2026-10-19,
    reproduced for each of the three). Both ends stay non-inheritable.
    """
    import fcntl                        # POSIX only, like this function
    fds = list(os.pipe())
    try:
        for i, fd in enumerate(fds):
            if fd <= 2:
                fds[i] = fcntl.fcntl(fd, fcntl.F_DUPFD, 3)
                os.close(fd)
                os.set_inheritable(fds[i], False)
    except OSError:
        for fd in fds:
            try:
                os.close(fd)
            except OSError:
                pass
        raise
    return fds[0], fds[1]


def _step_script(step, watch_fd=None):
    """The shell text that runs ``step``: its log, its exit code, and — when
    ``watch_fd`` (the read end of the parent-death pipe) is given — the
    watchdog around it. The step itself gets that fd closed (``N<&-``)."""
    log = "log.%s" % step.split()[0]
    if watch_fd is None:
        return "%s > %s 2>&1; echo rc=$?" % (step, log)
    return ((_WATCHDOG % {"fd": watch_fd, "kill_s": _WATCHDOG_KILL_S})
            + "%s %d<&- > %s 2>&1; echo rc=$?\n" % (step, watch_fd, log)
            + "kill -KILL $emst_watchdog 2>/dev/null\n")


#: Seconds a stopped step — every process in its session — gets to exit
#: after SIGTERM before the survivors are SIGKILLed (Linux and macOS).
#: Open MPI needs about one of them: on SIGTERM mpirun stops its ranks itself
#: and clears its session directory and shared-memory files, and it takes
#: ~2.1 s over ranks that ignore SIGTERM (it stops those itself; measured,
#: Open MPI 4.1.6, 2026-10-19). The review's 52 cancels of real mpirun steps
#: took 0.17-0.32, 1.13-1.28 or 2.10-2.22 s — about 0.8 s of margin. Past
#: the grace the ranks are still stopped (SIGKILL); only mpirun's tidy-up of
#: its /tmp and /dev/shm files would be cut short.
_KILL_GRACE_S = 3.0

#: How often a stop re-reads the process table while it waits out the
#: grace. One read cost 36 ms for 1,694 processes from Linux's /proc and
#: 12.5 ms for 716 from macOS's ``ps`` (2026-10-19), paid only while a
#: stopped step winds down: the ranks are gone by the first re-read, and
#: mpirun's own clean-up takes ~1 s (about 8 reads) when it lingers.
_STOP_POLL_S = 0.1


def _session_pids_proc(sid):
    """Live pids in session ``sid``, read from Linux's /proc; None if /proc
    cannot be listed.

    Field 2 of ``/proc/<pid>/stat`` is the command name in parentheses, and
    the name may hold spaces and ")" itself: split after the LAST ")". What
    follows is field 3 (state) onwards, so field N is index N - 3 — state at
    0, session at 3. A zombie ("Z") or dead ("X") task has already exited;
    it is skipped, never waited for.
    """
    try:
        names = os.listdir("/proc")
    except OSError:
        return None
    out = []
    for name in names:
        if not name.isdigit():
            continue
        try:
            with open("/proc/" + name + "/stat", "rb") as fh:
                fields = fh.read().rsplit(b")", 1)[-1].split()
        except OSError:
            continue                        # it exited while we looked
        try:
            if int(fields[3]) == sid and fields[0] not in (b"Z", b"X"):
                out.append(int(name))
        except (IndexError, ValueError):
            continue
    return out


def _session_pids_ps(sid):
    """Live pids in session ``sid``, from ``ps`` and ``os.getsid``; None if
    the process table cannot be read.

    ⚠ macOS has no /proc, and ``pgrep -s <sid>`` returned NOTHING there for
    a session that held four processes (Open MPI 5.0.9, 2026-10-19), and its
    ``ps`` "sess" column is a kernel address, not a session id. So ``ps``
    lists every pid with its state and ``os.getsid`` asks each one — that
    returned the right session for every rank on both OSes. An empty ``ps``
    (no rows at all — it always lists itself) is a table we cannot see,
    reported as None, never as "the session is empty". A zombie is skipped
    by its STAT; on macOS ``getsid`` refuses one anyway (ESRCH), but on
    Linux it answers with the dead process's session (measured 2026-10-19),
    so the STAT test is what keeps this route right there.
    """
    try:
        out = subprocess.run(["ps", "-A", "-o", "pid=,stat="],
                             capture_output=True, text=True, timeout=10,
                             creationflags=procutil.CREATE_NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    pids, rows = [], 0
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 2 or not parts[0].isdigit():
            continue
        rows += 1
        if parts[1].startswith("Z"):
            continue
        try:
            if os.getsid(int(parts[0])) == sid:
                pids.append(int(parts[0]))
        except OSError:
            continue                        # exited since ps listed it
    return pids if rows else None


def _session_pids(sid):
    """Every live process in session ``sid``; None if the table is unreadable.

    Linux reads /proc (falling back to ``ps`` if it cannot); macOS — whose
    ``os.name`` is "posix" too — has no /proc and asks ``ps``. Windows never
    gets here: ``taskkill /T`` walks its tree (see ``_kill_job``).
    """
    if sys.platform.startswith("linux"):
        pids = _session_pids_proc(sid)
        if pids is not None:
            return pids
    return _session_pids_ps(sid)


def _trusted_scan(job, sid):
    """``_session_pids(sid)``, or None when the answer cannot be believed.

    ⚠ The step's bash leads the session, so while it RUNS it must be in the
    list. When it is missing, the table read is not the one the step lives
    in — a /proc mounted from another pid namespace, or reads refused — and
    "empty" would mean "signal nothing". Review, 2026-10-19: under
    ``unshare -Urpf`` (no ``--mount-proc``) the scan returned [] and the stop
    returned in 0.04 s with the step still running. None sends the caller to
    the group kill instead. Read before ``poll()``: a bash alive at the poll
    was alive at the read, so it cannot have been missed for having exited.
    """
    pids = _session_pids(sid)
    if pids is not None and sid not in pids and job.poll() is None:
        return None
    return pids


def _signal_pids(pids, sig):
    for pid in pids:
        try:
            os.kill(pid, sig)
        except OSError:
            pass                            # exited since the table was read


def _stop_session(job, grace=_KILL_GRACE_S):
    """SIGTERM every process in the step's session, wait up to ``grace`` for
    the session to empty, SIGKILL whatever is left. POSIX only.

    ⚠ WHY the SESSION and not the process group (measured 2026-10-19,
    build-logs/openfoam-rank-kill-2026-10-19/): Open MPI puts EVERY RANK IN
    ITS OWN PROCESS GROUP (4.1.6 on Linux, 5.0.9 on macOS), so a group kill
    reaches the step's bash and mpirun and not one rank. The ranks keep the
    step's session, though — ``start_new_session`` made the bash its leader,
    and a session id survives re-parenting, which a parent-pid walk does
    not. Until 2026-10-19 this was "SIGTERM the group, wait for the LEADER,
    SIGKILL the group": bash dies at once, so the SIGKILL hit mpirun ~0 s
    in, inside the ~1 s it spends stopping its ranks. Silent stand-in ranks
    then ran on, 3/3 on Linux (build-logs/solver-tree-kill-2026-10-19/
    foam_killjob.py, reproduced in this record). Real OpenFOAM ranks died
    anyway, but only by accident — rank 0 of SIGPIPE on its next print into
    the dead mpirun's pipe, rank 1 when Open MPI noticed mpirun had gone
    (exit 195, ~1.1 s) — and every cancel on Linux left an Open MPI session
    directory in /tmp and two shared-memory files in /dev/shm behind.
    Signalling the whole session stops the ranks by the first re-read
    (~0.17 s); the stop then waits for mpirun's own clean-up (0.17 s, or
    ~1.1 s when it lingers), and on Linux nothing is left behind (macOS's
    leftovers were never measured either way).

    The step's own children cannot escape this short of calling setsid()
    themselves. If the process table cannot be read (or cannot be trusted —
    see ``_trusted_scan``), the old group kill is the best left: it still
    stops the bash and a serial solver, but NOT an MPI step's ranks.
    """
    sid = job.pid           # start_new_session: the step's bash leads it
    pids = _trusted_scan(job, sid)
    if pids is None:
        try:
            os.killpg(job.pid, signal.SIGTERM)
            try:
                job.wait(timeout=grace)
            except subprocess.TimeoutExpired:
                pass
            os.killpg(job.pid, signal.SIGKILL)
        except (OSError, subprocess.SubprocessError):
            pass                # the group died between the check and the kill
        return
    _signal_pids(pids, signal.SIGTERM)
    signalled = set(pids)
    deadline = time.monotonic() + grace
    while pids:
        # Reap the leader as soon as it dies. A zombie is skipped by the
        # scan anyway; this just frees it now rather than at _reap.
        job.poll()
        if time.monotonic() >= deadline:
            break
        time.sleep(_STOP_POLL_S)
        seen = _trusted_scan(job, sid)
        if seen is None:
            break               # cannot see any more: SIGKILL the last list
        pids = seen
        # A process FORKED after the first SIGTERM (bash running its next
        # command) is not in the first list, so it gets its own. ⚠ ONE
        # SIGTERM each, never a repeat. Open MPI 4.1.6's mpirun, given ONE,
        # stopped ranks that ignore SIGTERM itself (2.16 s); given a second
        # or third it quit within 0.4-0.6 s and LEFT THEM RUNNING, printing
        # nothing (measured 2026-10-19, mpirun_terms.py in the record).
        fresh = [pid for pid in pids if pid not in signalled]
        _signal_pids(fresh, signal.SIGTERM)
        signalled.update(fresh)
    if pids:
        _signal_pids(pids, signal.SIGKILL)
        # ⚠ And the step's process group in ONE call: a step still forking
        # at the deadline has children born after the last read of the
        # table, which no per-pid kill can name. Review, 2026-10-19: a bash
        # that ignored SIGTERM and forked in a loop left 6-7 children
        # running, 5/5, with the per-pid kill alone; 0/5 with this added.
        # Only when something was left: an empty session's group id is
        # free, and is not ours to signal.
        try:
            os.killpg(sid, signal.SIGKILL)
        except OSError:
            pass                # the group had emptied already


def _kill_job(job, info=None, step=""):
    """Terminate a chain step AND every process it started.

    ⚠ The step is a sourcing bash whose CHILD is the actual solver, so
    killing ``job.pid`` alone orphans the very process the user is trying to
    stop — it keeps solving with its parent gone. A parallel step goes one
    level further: bash → mpirun → one rank per core, each rank in a process
    group of its own. POSIX: the step is started as its own session
    (``start_new_session``) and everything in that session is stopped —
    see ``_stop_session``. Windows native/MSYS: ``taskkill /T`` walks the
    tree.

    ⚠ The WSL route is the exception ``taskkill`` cannot cover: the solver is
    a Linux process inside the distro's VM, invisible to the Windows process
    tree — killing the ``wsl.exe`` relay orphans it and it keeps burning CPU
    in Vmmem. So on that route the step binary is ALSO pkilled by name
    inside the distro, best-effort. For a parallel step that name is
    ``mpirun`` — and ``pkill -f`` matches whole command lines, so it also
    reaches the step's own bash (whose script names mpirun) and anything
    else in the distro that mentions it. It sends SIGTERM only, and mpirun's
    own clean-up stops its ranks. Measured on the Windows VM 2026-12-07
    (EMStudio-OpenFOAM distro, a cavity solve cancelled mid-run): serial,
    no solver process was left at the first look a second later; 2 ranks,
    one process was still ending at the first look and none at the second,
    and no mpirun was left; the chain returned "cancelled" in about a
    second either way.
    """
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(job.pid)],
                           capture_output=True,
                           creationflags=procutil.CREATE_NO_WINDOW)
            if step and info is not None and getattr(info, "wsl_distro", ""):
                try:
                    subprocess.run(
                        [_setup._wsl_exe(), "-d", info.wsl_distro,
                         _setup.WSL_EXEC, "pkill", "-f", step.split()[0]],
                        capture_output=True, timeout=15,
                        creationflags=procutil.CREATE_NO_WINDOW)
                except (OSError, subprocess.SubprocessError):
                    pass        # the relay is gone; nothing more to reach
        else:
            _stop_session(job)
    except (OSError, subprocess.SubprocessError):
        pass                    # the step died between the check and the kill


def _reap(job):
    """Collect a killed step WITHOUT blocking on its pipes.

    ⚠ A bare ``communicate()`` here waits for EOF on stdout/stderr, and a
    grandchild that escaped the session (or survived a partial kill)
    holds those pipes open — turning "cancel" into a silent wait for the very
    solve the user stopped. Bounded waits, then give up: the session has been
    signalled, and a stray fd is the lesser evil than a frozen cancel.
    """
    try:
        job.communicate(timeout=5)
    except subprocess.TimeoutExpired:
        job.kill()
        try:
            job.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            pass
    except (OSError, subprocess.SubprocessError):
        pass


#: A step is a SOLVER (and so worth running under MPI) if its name ends in
#: "Foam". That is OpenFOAM's own naming convention for applications that
#: advance a solution — buoyantBoussinesqSimpleFoam, chtMultiRegionFoam,
#: potentialFoam. Utilities do not follow it (blockMesh, checkMesh,
#: decomposePar), which is exactly the distinction we need. A heuristic, but a
#: documented one: get it wrong and the step simply runs serial, never wrong.
def _is_solver_step(step):
    return step.split()[0].endswith("Foam")


def write_decompose_par_dict(case_dir, ranks):
    """Write ``system/decomposeParDict`` for ``ranks`` subdomains.

    ⛳ **scotch**, not simple. `simple` needs the user to hand-pick an n-by-n-by-n
    split that must multiply to exactly the rank count, and a bad guess either
    refuses to run or produces wildly unbalanced subdomains. `scotch` partitions
    the actual mesh graph and needs nothing but a number — which is the only
    input we can honestly ask a workbench user for.
    """
    txt = (
        "FoamFile\n{\n    version     2.0;\n    format      ascii;\n"
        "    class       dictionary;\n    object      decomposeParDict;\n}\n\n"
        "numberOfSubdomains %d;\n\nmethod          scotch;\n" % int(ranks))
    sysdir = os.path.join(case_dir, "system")
    if not os.path.isdir(sysdir):
        os.makedirs(sysdir)
    path = os.path.join(sysdir, "decomposeParDict")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(txt)
    return path


def parallel_chain(steps, ranks):
    """Rewrite a serial step chain into a decompose / mpirun / reconstruct one.

    ⚠⚠ **Until 2026-08-22 EMStudio had NO parallel path at all** — decomposePar
    and reconstructPar sat in the tool list, were probed for at install time,
    and were never invoked. Every CFD case in this product's history ran on ONE
    core, on machines with dozens, and CFD is by far the slowest thing it does.

    Only SOLVER steps get MPI. Meshing stays serial on purpose: blockMesh is
    serial by nature, and running snappyHexMesh in parallel needs its own
    decomposition and reconstruction dance that is not worth coupling to this
    change.

    ⛳ `reconstructPar` is appended ONCE, after the last solver step, not after
    each. Reconstructing between solvers would throw away the decomposition the
    next one is about to need.

    ⚠⚠ **MORE RANKS IS NOT MONOTONICALLY BETTER.** Measured on this box
    (Threadripper 3990X, 64 physical cores, ONE NUMA node), 4,096,000-cell
    simpleFoam, steady s/iter:

        ranks    1      4      8     16     32     64
        s/iter  10.37   3.78   2.93   2.33   1.93   1.76
        speedup  1.00x  2.75x  3.54x  4.46x  5.38x  5.88x
        eff      100%    69%    44%    28%    17%     9%

    The knee is between 8 and 16 and it saturates hard: 64 ranks buys 5.9x for
    64x the cores, because this machine is memory-BANDWIDTH bound, not core
    bound. Do not expect cluster-shaped scaling on a workstation.

    ⚠ **And the serial overhead is not small.** decomposePar 48-59 s and
    reconstructPar ~50 s on that mesh — about 103 s wrapped around the parallel
    section. Over 20 iterations N=32 was the best wall clock (2.42x) and **N=64
    was WORSE than N=32 (2.39x)**, entirely because of it. Over a realistic
    3750-iteration run the overhead amortises to ~1.4 % and 16-32 wins.
    That is why the default is capped rather than "use every core".

    ⛳ **scotch, and only scotch, by default.** decomposePar advertises ten
    methods; `metis` and `kahip` are FATAL on this install because they ship as
    dummy stub libraries ("Attempted to use <metis> without the metisDecomp
    library loaded"). scotch/simple/hierarchical work, and only scotch needs no
    geometry knowledge from the user.
    ⚠ OpenFOAM's own RunFunctions adds `--oversubscribe` to mpirun. **Do not
    copy that** — it exists so tutorials run on small CI boxes, and here it
    would let ranks contend for cores that do not exist.
    """
    if int(ranks) <= 1 or not any(_is_solver_step(s) for s in steps):
        return list(steps)
    out = []
    for step in steps:
        if _is_solver_step(step):
            if "decomposePar" not in out:
                out.append("decomposePar -force")
            out.append("mpirun -np %d %s -parallel" % (int(ranks), step))
        else:
            out.append(step)
    out.append("reconstructPar -latestTime")
    return out


def run_chain(case_dir, info=None, steps=CAVITY_STEPS, timeout=3600,
              ranks=1,
              cancel=None):
    """Run each step in order. Returns a report; does NOT raise on a bad step.

    The log of the step that failed is the thing worth reading, so a failure
    is reported rather than thrown.

    ``cancel`` is anything with ``is_set()`` (a ``threading.Event``). When it
    fires mid-step every process the step started is stopped (on Linux and
    macOS MPI ranks included — see ``_stop_session``) and the report
    comes back ``ok=False`` with ``cancelled=True`` — distinguishable from a
    failed solve, because "the user stopped it" and "it broke" call for
    different messages.
    """
    info = info or _setup.find_openfoam()
    if not info.found:
        raise SolverError("no OpenFOAM found — install it from Solver Setup")
    if info.fork != "esi":
        raise SolverError(
            "this case is the ESI flavour (transportProperties, "
            "buoyantBoussinesqSimpleFoam) and will fail on the first "
            "dictionary read against %s" % info.describe())

    if int(ranks) > 1:
        write_decompose_par_dict(case_dir, ranks)
        steps = parallel_chain(steps, ranks)
    report = {"ok": True, "install": info.describe(), "steps": [],
              "ranks": int(ranks)}
    for step in steps:
        # A cancel that fired between steps (or before the chain started —
        # the dialog closed the instant after Solve) must not spawn a doomed
        # step just to kill it half a second later.
        if cancel is not None and cancel.is_set():
            report.update(ok=False, failed_at=step, cancelled=True,
                          error="cancelled by user")
            return report
        # POSIX: the step also watches this process (see _WATCHDOG). Its
        # read end goes to the step alone; the write end stays HERE.
        # ⚠ Everything from the pipe's creation on sits inside the try: an
        # exception anywhere after it — a Ctrl-C inside Popen itself, a step
        # _command cannot build — must still close both ends, and closing
        # the write end is what stops a step that had already started
        # (review, 2026-10-19: a KeyboardInterrupt raised inside Popen left
        # the step running and both fds open).
        watch = os.name != "nt"
        watch_r = watch_w = job = None
        try:
            try:
                if watch:
                    watch_r, watch_w = _watch_pipe()
                argv = _command(info, _step_script(step, watch_r), case_dir)
                # ⚠ Popen, not subprocess.run: a blocking run() gives the
                # caller no moment in which a cancel could ever be honoured
                # — which is exactly how the convection dialog shipped a
                # Cancel button that could not work. `start_new_session`
                # makes the step its own SESSION (and process group) so
                # `_kill_job` can take down the solver child and its MPI
                # ranks, not just the bash (False on Windows — the default —
                # where `taskkill /T` covers it).
                job = subprocess.Popen(argv, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE,
                                       start_new_session=watch,
                                       pass_fds=((watch_r,) if watch
                                                 else ()),
                                       creationflags=procutil.CREATE_NO_WINDOW)
            except (OSError, subprocess.SubprocessError) as exc:
                # No pipe (out of file descriptors) or no process: a failed
                # step, as a failed launch always was — never an exception.
                report.update(ok=False, failed_at=step, error=str(exc))
                return report
            if watch_r is not None:
                os.close(watch_r)       # the step holds its own copy
                watch_r = None
            deadline = time.monotonic() + timeout
            while True:
                try:
                    out_b, _err = job.communicate(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    if cancel is not None and cancel.is_set():
                        _kill_job(job, info, step)
                        _reap(job)
                        report.update(ok=False, failed_at=step,
                                      cancelled=True,
                                      error="cancelled by user")
                        return report
                    if time.monotonic() >= deadline:
                        _kill_job(job, info, step)
                        _reap(job)
                        report.update(ok=False, failed_at=step,
                                      error="timed out after %ds" % timeout)
                        return report
                except (OSError, subprocess.SubprocessError) as exc:
                    _kill_job(job, info, step)
                    report.update(ok=False, failed_at=step, error=str(exc))
                    return report
        except BaseException:
            # ⚠ Anything else leaving the wait — KeyboardInterrupt above all
            # — used to leave the step running. Measured 2026-10-19: Ctrl-C
            # under freecadcmd (0.21.2 and 1.1.4, Linux and macOS) raises
            # KeyboardInterrupt right here, mid-communicate, and the step
            # (serial solver or MPI ranks) ran on, 8/8. Stop it, then let
            # the exception go on its way unchanged. Linux and macOS only:
            # on Windows this path is as it was (not measured there — AJ's
            # scope for this change, 2026-10-19).
            if watch and job is not None:
                _kill_job(job, info, step)
                _reap(job)
            raise
        finally:
            # Only now, with the step stopped or finished: closing the write
            # end while the step still ran would fire its watchdog.
            for fd in (watch_r, watch_w):
                if fd is not None:
                    os.close(fd)
        out = (out_b or b"").decode("utf-8", "replace")
        rc = 0 if "rc=0" in out else 1
        log = os.path.join(case_dir, "log.%s" % step.split()[0])
        tail = ""
        if os.path.isfile(log):
            with open(log, encoding="utf-8", errors="replace") as fh:
                tail = fh.read()[-3000:]
        # ⚠ rc == 0 means the binary exited cleanly, NOT that the solve
        # converged: SIMPLE exits 0 just as happily when it runs out of
        # iterations with its residuals still falling. Recorded separately so
        # a caller can tell "finished" from "finished converging" — which
        # cost a 34 %-wrong Nusselt number before it was recorded here.
        report["steps"].append({"step": step, "rc": rc, "tail": tail,
                                "converged": "SIMPLE solution converged"
                                             in tail})
        if rc != 0:
            report.update(ok=False, failed_at=step)
            return report
    return report


def run_cavity(case_dir, case=None, info=None, timeout=3600):
    """Write, run and read a cavity case. Returns (report, NusseltResult|None).

    ``NusseltResult`` is None whenever the chain did not get far enough to
    produce one — never a zero, because a zero Nu is a physical claim and
    "nothing ran" is not.

    ``report["converged"]`` says whether ``residualControl`` actually fired.
    Read it before reading ``nu_avg``: the two are independent, and a clean
    exit code establishes neither.
    """
    case = write_cavity(case_dir, case or CavityCase())
    report = run_chain(case_dir, info=info, timeout=timeout)
    report["case"] = {"ra": case.ra, "pr": case.pr, "cells": case.cells,
                      "ra_written": case.ra_written}
    if not report["ok"]:
        return report, None

    time_dir = latest_time_dir(case_dir)
    if not time_dir:
        report.update(ok=False, failed_at="write",
                      error="the solver exited 0 but wrote no time directory")
        return report, None
    report["time_dir"] = time_dir

    try:
        values = read_internal_field(os.path.join(case_dir, time_dir, "T"))
        # ⚠ length must be the CASE's width, not the module constant — since
        # CavityCase grew `width` (T2), a square non-metre cavity would land
        # here with len(values) == n*n and a metre-scaled dx, and the Nu would
        # be silently wrong by width/L. (Non-square cases still fail loudly in
        # nusselt_from_field's cell-count check.)
        result = nusselt_from_field(values, case.cells, case.t_hot,
                                    case.t_cold, length=case.width)
    except (OSError, ValueError) as exc:
        report.update(ok=False, failed_at="read", error=str(exc))
        return report, None
    report["nu_avg"] = result.nu_avg

    # ⚠ rc == 0 is not convergence — SIMPLE exits 0 just as happily when it
    # runs out of iterations with residuals still falling. This was recorded
    # for the cylinder and NOT wired through here, which left the cavity gate
    # running a fixed 1200 iterations with no way to say whether that was
    # enough.
    #
    # ⚠ And `imbalance` does not close that gap. It is a genuine energy
    # conservation check — hot-wall and cold-wall Nusselt numbers are the same
    # number measured at opposite ends — but a partially-converged field that
    # is still symmetric satisfies it, so a small imbalance is NECESSARY for
    # convergence and not SUFFICIENT. Treating it as sufficient is how an
    # under-converged Nu gets read as a physical result.
    solve = [s for s in report["steps"] if s["step"].startswith("buoyant")]
    report["converged"] = bool(solve and solve[0]["converged"])
    if not report["converged"]:
        result.warnings.append(
            "residualControl never fired in %d iterations — the run stopped at "
            "endTime with its residuals still falling, so this Nu is a "
            "snapshot of an unconverged solve, whatever the imbalance says"
            % case.iterations)
    return report, result


#: Identical to CAVITY_STEPS by coincidence, not by sharing: the two cases are
#: independent on purpose (see cylinder.py's "third case writer" note), so a
#: future snappyHexMesh step on one must not silently appear in the other.
CYLINDER_STEPS = ("blockMesh", "checkMesh", "buoyantBoussinesqSimpleFoam")


def run_cylinder(case_dir, case=None, info=None, timeout=3600):
    """Write, run and read a cylinder case. Returns (report, CylinderNusselt|None).

    ``None`` whenever the chain did not get far enough to produce a reading —
    never a zero, for the same reason as :func:`run_cavity`: a zero Nu is a
    physical claim and "nothing ran" is not.
    """
    case = write_cylinder(case_dir, case or CylinderCase())
    report = run_chain(case_dir, info=info, steps=CYLINDER_STEPS,
                       timeout=timeout)
    report["case"] = {"ra_d": case.ra_d, "pr": case.pr, "d_m": case.d_m,
                      "mode": case.mode, "radius_ratio": case.radius_ratio,
                      "n_r": case.n_r, "n_theta": case.n_theta,
                      "grading": case.grading,
                      "first_cell_m": case.first_cell_m,
                      "ra_written": case.ra_written}
    if not report["ok"]:
        return report, None

    time_dir = latest_time_dir(case_dir)
    if not time_dir:
        report.update(ok=False, failed_at="write",
                      error="the solver exited 0 but wrote no time directory")
        return report, None
    report["time_dir"] = time_dir

    try:
        values = read_internal_field(os.path.join(case_dir, time_dir, "T"))
        # The outer wall is only a wall in annulus mode; passing its geometry
        # in far-field mode would compute a "balance" against an open boundary,
        # which is a number with no meaning.
        extra = ({"last_cell_m": case.last_cell_m, "r_out": case.r_out}
                 if case.mode == "annulus" else {})
        result = nusselt_cylinder_from_field(
            values, case.n_r, case.n_theta, case.t_wall, case.t_amb,
            case.d_m, case.first_cell_m, **extra)
    except (OSError, ValueError) as exc:
        report.update(ok=False, failed_at="read", error=str(exc))
        return report, None
    report["nu_d"] = result.nu_d
    solve = [s for s in report["steps"] if s["step"].startswith("buoyant")]
    report["converged"] = bool(solve and solve[0]["converged"])

    # ⚠ residualControl is the WRONG convergence test for the open domain.
    # Measured: a far-field case at Ra 1e4 held Nu at 4.821 +-0.01 % from
    # iteration 2500 all the way to 30000 while its residuals sat around 1e-3
    # and the control (1e-6/1e-7) never fired. The residual floor comes from
    # the open boundary; the quantity of interest had long since settled.
    # So when intermediate snapshots exist, the honest test is that Nu itself
    # stopped moving — reported here rather than left for each caller to
    # reinvent. It costs nothing: the snapshots are from the same run.
    report["nu_drift"] = None
    times = sorted(
        (t for t in (_as_time(n) for n in os.listdir(case_dir)
                     if os.path.isdir(os.path.join(case_dir, n))) if t),
        key=lambda p: p[0])
    if len(times) >= 2:
        try:
            prev = read_internal_field(
                os.path.join(case_dir, times[-2][1], "T"))
            earlier = nusselt_cylinder_from_field(
                prev, case.n_r, case.n_theta, case.t_wall, case.t_amb,
                case.d_m, case.first_cell_m)
            if earlier.nu_d:
                report["nu_drift"] = abs(result.nu_d - earlier.nu_d) \
                                     / abs(earlier.nu_d)
                report["nu_d_previous"] = earlier.nu_d
                report["previous_time"] = times[-2][1]
        except (OSError, ValueError):
            pass                      # a snapshot we cannot read is not a claim

    if not report["converged"] and report["nu_drift"] is None:
        result.warnings.append(
            "residualControl never fired in %d iterations and no intermediate "
            "snapshot was written, so nothing here establishes convergence — "
            "set write_interval to get a drift measurement" % case.iterations)
    return report, result


def _as_time(name):
    """(value, name) if `name` is a positive time directory, else None."""
    try:
        value = float(name)
    except ValueError:
        return None
    return (value, name) if value > 0 else None


#: The bundle needs a MESHING chain the structured cases do not: an STL, its
#: feature edges, and snappyHexMesh. checkMesh stays in, because a snapped mesh
#: can be invalid in ways a blockMesh one cannot.
BUNDLE_STEPS = ("blockMesh", "surfaceFeatureExtract", "snappyHexMesh -overwrite",
                "checkMesh", "buoyantBoussinesqSimpleFoam")


def run_bundle(case_dir, case=None, info=None, timeout=7200, cancel=None):
    """Write, mesh, run and read a bundle case.

    Returns ``(report, BundleNusselt | MixedBundleNusselt | None)``.

    ``None`` whenever the chain did not reach a reading — never a zero, for the
    same reason as the other two runners: a zero Nu is a physical claim and
    "nothing ran" is not.

    ⚠ Ra is an OUTPUT here. The wall FLUX is prescribed and the surface
    temperature is solved for, so ``result.ra_d`` is what the solve produced
    and any correlation comparison must be made at THAT Ra.

    ⚠ A MIXED-diameter bundle returns :class:`MixedBundleNusselt` — one reading
    per size patch, and NO single ``nu_d``. A uniform bundle returns the same
    :class:`BundleNusselt` it always did, from the same single ``cables``
    patch, so the measured ladder still describes exactly this path.
    """
    case = write_bundle(case_dir, case or BundleCase())
    report = run_chain(case_dir, info=info, steps=BUNDLE_STEPS,
                       timeout=timeout, cancel=cancel)
    nu_f, alpha_f = case.properties
    report["case"] = {"cables": case.n_cables, "d_cable": case.d_cable,
                      "box": (case.box_w, case.box_h),
                      "gradient": case.gradient, "cells_x": case.cells_x,
                      "cable_area_m2": case.cable_area_m2,
                      "fluid_volume_m3": case.fluid_volume_m3,
                      "mixed": case.mixed,
                      "groups": [{"patch": g.patch, "d_cable": g.d_cable,
                                  "gradient": g.gradient, "n": g.n_cables,
                                  "refine": (g.refine_min, g.refine_max)}
                                 for g in case.groups]}
    if not report["ok"]:
        return report, None

    time_dir = latest_time_dir(case_dir)
    if not time_dir:
        report.update(ok=False, failed_at="write",
                      error="the solver exited 0 but wrote no time directory")
        return report, None
    report["time_dir"] = time_dir

    def read_all(tdir):
        """One BundleNusselt per size patch, keyed by patch, largest first."""
        path = os.path.join(case_dir, tdir, "T")
        out = {}
        for g in case.groups:
            out[g.patch] = nusselt_from_patch(
                read_patch_values(path, g.patch), g.d_cable, g.gradient,
                case.t_amb, nu=nu_f, alpha=alpha_f)
        return out

    try:
        per_patch = read_all(time_dir)
    except (OSError, ValueError) as exc:
        report.update(ok=False, failed_at="read", error=str(exc))
        return report, None

    if case.mixed:
        result = MixedBundleNusselt(
            by_patch=per_patch,
            diameter={g.patch: g.d_cable for g in case.groups},
            gradient={g.patch: g.gradient for g in case.groups})
        report["nu_d"] = None            # there is no single one — by design
        report["ra_d"] = None
        report["by_patch"] = {
            p: {"nu_d": r.nu_d, "ra_d": r.ra_d, "faces": r.faces,
                "t_surface": r.t_surface, "dt": r.dt, "spread": r.spread,
                "d_cable": result.diameter[p], "gradient": result.gradient[p]}
            for p, r in per_patch.items()}
    else:
        result = per_patch[case.groups[0].patch]
        report["nu_d"] = result.nu_d
        report["ra_d"] = result.ra_d

    solve = [s for s in report["steps"] if s["step"].startswith("buoyant")]
    report["converged"] = bool(solve and solve[0]["converged"])

    # Same lesson as the cylinder: residualControl may be unreachable, so the
    # honest convergence test is that Nu itself stopped moving.
    #
    # ⚠ On a mixed bundle the reported drift is the WORST size's, not a mean.
    # One settled size says nothing about another, and a mean would let a
    # settled large cable hide a still-moving small one.
    report["nu_drift"] = None
    times = sorted(
        (t for t in (_as_time(n) for n in os.listdir(case_dir)
                     if os.path.isdir(os.path.join(case_dir, n))) if t),
        key=lambda p: p[0])
    if len(times) >= 2:
        try:
            earlier = read_all(times[-2][1])
            drifts = {p: abs(per_patch[p].nu_d - e.nu_d) / abs(e.nu_d)
                      for p, e in earlier.items() if e.nu_d}
            if drifts:
                report["nu_drift"] = max(drifts.values())
                report["nu_drift_by_patch"] = drifts
                if not case.mixed:
                    report["nu_d_previous"] = earlier[
                        case.groups[0].patch].nu_d
        except (OSError, ValueError):
            pass
    if not report["converged"] and report["nu_drift"] is None:
        result.warnings.append(
            "residualControl never fired in %d iterations and no intermediate "
            "snapshot exists, so nothing here establishes convergence"
            % case.iterations)
    return report, result


WIND_STEPS = ("blockMesh", "checkMesh", "simpleFoam")
WIND_TRANSIENT_STEPS = ("blockMesh", "checkMesh", "pimpleFoam")

#: ⚠ The region split is a MESH step, and the order matters: topoSet makes the
#: cellZones, splitMeshRegions turns them into regions AND generates the
#: `<region>_to_<neighbour>` interface patches, and only then can
#: changeDictionary attach the coupled BC to a patch that exists. Read off the
#: shipped v2512 tutorial rather than guessed.
#: ⚠ The split copies EVERY field into EVERY region, so the solid ends up with
#: U/p/p_rgh/alphat that mean nothing there. The shipped tutorial removes them
#: explicitly ("important for post-processing"); so do we.
#: ⚠ Two chains with a PYTHON step between them, not one. The interface patch
#: does not exist until splitMeshRegions has run, so the per-region fields that
#: reference it cannot be written before the mesh is split — and the tool that
#: normally bridges that gap (`changeDictionary`) crashes on `U` in v2512.
#: `write_region_fields` writes them whole instead.
CHT_MESH_STEPS = ("blockMesh", "topoSet",
                  "splitMeshRegions -cellZones -overwrite")
CHT_SOLVE_STEPS = ("chtMultiRegionSimpleFoam",)


def run_cht(case_dir, case=None, info=None, timeout=3600, cancel=None):
    """Write, run and read a conjugate two-region case.

    Returns ``(report, {region: mean T})``. The means are the check: for a
    LINEAR profile on uniform cells the cell-average equals the analytic mean
    exactly, so they can be compared to closed form without a mesh-convergence
    argument. See :mod:`emstudio.solvers.openfoam.cht`.

    ``cancel``: a ``threading.Event`` — same contract as ``run_solid`` and
    the bundle chain, so the CHT dialog's Cancel actually kills the solver
    (the 08-17 lesson: an uncancellable CFD freezes FreeCAD's Close button).
    """
    case = write_cht(case_dir, case or ChtCase())
    report = run_chain(case_dir, info=info, steps=CHT_MESH_STEPS,
                       timeout=timeout, cancel=cancel)
    if report["ok"]:
        # The interface patch exists only now. Write the fields that name it,
        # then solve. A failure here is a case-setup failure, not a solver one,
        # and is reported as such rather than as a mysterious solver abort.
        try:
            report["patches"] = write_region_fields(case_dir, case)
        except (OSError, ValueError) as exc:
            report.update(ok=False, failed_at="write_region_fields",
                          error=str(exc))
        else:
            solve = run_chain(case_dir, info=info, steps=CHT_SOLVE_STEPS,
                              timeout=timeout, cancel=cancel)
            report["steps"].extend(solve["steps"])
            if not solve["ok"]:
                # ``cancelled`` travels too — run_chain's contract is that it
                # distinguishes "the user stopped it" from "it broke", and a
                # solve-phase cancel must not read as a solver failure.
                report.update(ok=False, failed_at=solve.get("failed_at"),
                              error=solve.get("error"),
                              cancelled=bool(solve.get("cancelled")))
    report["case"] = {
        "t_hot": case.t_hot, "t_cold": case.t_cold,
        "k_solid": case.k_solid, "k_fluid": case.k_fluid,
        "flux_exact": case.flux, "t_interface_exact": case.t_interface,
        "t_solid_mean_exact": case.t_solid_mean,
        "t_fluid_mean_exact": case.t_fluid_mean,
    }
    if not report["ok"]:
        return report, None

    means = {}
    for region in (_CHT_SOLID, _CHT_FLUID):
        latest = latest_time_dir(os.path.join(case_dir))
        path = os.path.join(case_dir, latest or "", region, "T")
        if not os.path.isfile(path):
            report.update(ok=False, failed_at="read",
                          error="no T field for region %r at %r" % (region, path))
            return report, None
        try:
            values = read_internal_field(path)
        except (OSError, ValueError) as exc:
            report.update(ok=False, failed_at="read", error=str(exc))
            return report, None
        if not values:
            report.update(ok=False, failed_at="read",
                          error="empty T field for region %r" % region)
            return report, None
        means[region] = sum(values) / len(values)

    report["t_solid_mean"] = means[_CHT_SOLID]
    report["t_fluid_mean"] = means[_CHT_FLUID]
    return report, means


#: Same chain as the bundle: snappy carves the solid out of the box.
SOLID_STEPS = ("blockMesh", "surfaceFeatureExtract", "snappyHexMesh -overwrite",
               "checkMesh", "buoyantBoussinesqSimpleFoam")


def run_solid(case_dir, case, info=None, timeout=7200, cancel=None):
    """Write, mesh, run and read an open-air solid-convection case.

    Returns ``(report, SolidResult | None)`` — ``None`` whenever the chain
    did not reach a surface reading, never a zero, for the same reason as
    every other runner here: a zero dT is a physical claim and "nothing ran"
    is not.

    ⚠ No default case: this path exists to solve the USER'S geometry, and a
    silent built-in default is exactly the confusion the reference-trefoil
    episode taught (2026-08-17).
    """
    case = write_solid(case_dir, case)
    report = run_chain(case_dir, info=info, steps=SOLID_STEPS,
                       timeout=timeout, cancel=cancel)
    report["case"] = {"power_w": case.power_w, "area_m2": case.area_m2,
                      "flux_w_m2": case.flux_w_m2, "t_amb": case.t_amb,
                      "open_air": case.open_air, "box_half": case.box_half,
                      "cells_bg": case.cells_bg, "gravity": case.gravity,
                      "triangles": len(case.triangles)}
    if not report["ok"]:
        return report, None

    time_dir = latest_time_dir(case_dir)
    if not time_dir:
        report.update(ok=False, failed_at="write",
                      error="the solver exited 0 but wrote no time directory")
        return report, None
    report["time_dir"] = time_dir

    k, nu_f, alpha_f, _pr = case.air

    def surface_mean(tdir):
        values = read_patch_values(
            os.path.join(case_dir, tdir, "T"), case.patch)
        if not values:
            raise ValueError("no surface values on patch %r" % case.patch)
        return values

    try:
        values = surface_mean(time_dir)
    except (OSError, ValueError) as exc:
        report.update(ok=False, failed_at="read", error=str(exc))
        return report, None

    result = SolidResult(
        t_mean=sum(values) / len(values), t_min=min(values),
        t_max=max(values), t_amb=case.t_amb, flux_w_m2=case.flux_w_m2,
        k_fluid=k, nu_fluid=nu_f, alpha_fluid=alpha_f, beta=case.beta,
        gravity=case.gravity, faces=len(values),
        provenance="open-air solid, %d triangles, box %.3g m, %s cells_bg %d"
                   % (len(case.triangles), 2.0 * case.box_half,
                      time_dir, case.cells_bg))
    solve = [s for s in report["steps"] if s["step"].startswith("buoyant")]
    report["converged"] = bool(solve and solve[0]["converged"])
    result.converged = report["converged"]

    # Drift of the surface mean between the last two snapshots — the same
    # honesty the cylinder path records: residuals establish less than the
    # quantity of interest having stopped moving.
    report["dt_drift"] = None
    times = sorted(
        (t for t in (_as_time(n) for n in os.listdir(case_dir)
                     if os.path.isdir(os.path.join(case_dir, n))) if t),
        key=lambda p: p[0])
    if len(times) >= 2:
        try:
            prev = surface_mean(times[-2][1])
            dt_prev = sum(prev) / len(prev) - case.t_amb
            if dt_prev:
                result.drift = abs(result.dt - dt_prev) / abs(dt_prev)
                report["dt_drift"] = result.drift
                report["previous_time"] = times[-2][1]
        except (OSError, ValueError):
            pass                      # a snapshot we cannot read is not a claim
    if not report["converged"] and report["dt_drift"] is None:
        result.warnings.append(
            "residualControl never fired in %d iterations and no intermediate "
            "snapshot was written, so nothing here establishes convergence — "
            "set write_interval to get a drift measurement" % case.iterations)
    return report, result


def run_wind(case_dir, case=None, info=None, timeout=3600, cancel=None):
    """Write, run and read a cross-flow case. Returns (report, WindForces|None).

    ⚠ The forces come from the SOLVER LOG, not from ``postProcessing``:
    measured on v2512 this function object reports to the log and writes no
    files under this configuration. The report therefore carries the log tail
    that produced the numbers, so a reader can check them by eye.

    ``cancel``: same contract as ``run_solid``/``run_cht`` (a
    ``threading.Event``) — grown 2026-08-24 with the wind DIALOG, because a
    caller with a Close button must be able to actually stop a multi-hour
    URANS solve (the 08-17 lesson: an uncancellable CFD freezes FreeCAD).
    """
    case = write_wind(case_dir, case or WindCase())
    steps = WIND_TRANSIENT_STEPS if case.transient else WIND_STEPS
    app = steps[-1]
    report = run_chain(case_dir, info=info, steps=steps, timeout=timeout,
                       cancel=cancel)
    report["case"] = {"reynolds": case.reynolds, "d_ref": case.d_ref,
                      "u_inf": case.u_inf, "q_ref": case.q_ref,
                      "radius_ratio": case.radius_ratio,
                      "steady_is_valid": case.steady_is_valid,
                      "transient": case.transient,
                      "method_is_valid": case.method_is_valid}
    # ⚠ Surfaced whether or not it is asked for: a drag number produced above
    # the shedding onset is not a wind load, and the caller must not have to
    # know that to be told.
    note = case.validity_note()
    if note:
        report["validity"] = note
    if not report["ok"]:
        return report, None

    solve = [s for s in report["steps"] if s["step"] == app]
    report["converged"] = bool(solve and solve[0]["converged"])
    log_path = os.path.join(case_dir, "log." + app)

    if case.transient:
        # ⚠ ALWAYS the whole log, never the tail: the tail is the last few
        # thousand characters and a transient answer is the SHAPE of the
        # history, not its end. Reading the tail would give a handful of
        # samples off one arbitrary phase of the cycle.
        try:
            with open(log_path, encoding="utf-8", errors="replace") as fh:
                hist = force_history_from_log(
                    fh.read(), case.q_ref, case.d_ref, case.u_inf,
                    settle_time=case.settle_time)
        except (OSError, ValueError) as exc:
            report.update(ok=False, failed_at="read", error=str(exc))
            return report, None
        report["cd"] = hist.cd_mean
        report["cl_amplitude"] = hist.cl_amplitude
        report["strouhal"] = hist.strouhal
        report["cycles_measured"] = hist.cycles_measured
        if note:
            hist.warnings.append(note)
        return report, hist

    try:
        result = forces_from_log(solve[0]["tail"] if solve else "", case.q_ref)
    except (IndexError, ValueError) as exc:
        # the tail is only the last 3000 chars; fall back to the whole log
        try:
            with open(log_path, encoding="utf-8", errors="replace") as fh:
                result = forces_from_log(fh.read(), case.q_ref)
        except (OSError, ValueError):
            report.update(ok=False, failed_at="read", error=str(exc))
            return report, None
    if note:
        result.warnings.append(note)
    report["cd"], report["cl"] = result.cd, result.cl
    return report, result
