# SPDX-License-Identifier: LGPL-2.1-or-later
"""Headless smoke test for the EMStudio workbench.

Runs under FreeCAD's console interpreter:

    freecadcmd tests/smoke.py

Exit code 0 means the Phase-0 skeleton is healthy. It checks:
  * the workbench package imports (no GUI required),
  * version strings agree between version.py and package.xml,
  * an EM Analysis object can be created in a document and is a proper group,
  * the object survives a save/reload round-trip,
  * solver detection runs and returns the full backend registry.

The script is defensive about being run outside FreeCAD (plain python) so it can also be
imported by pytest for the Qt-free parts.
"""

import os
import sys
import traceback

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

_failures = []


def _log(msg):
    """Emit a line that survives freecadcmd.

    Plain ``print`` output is buffered and can be dropped when a freecadcmd script
    exits, so when FreeCAD is present we write through its C++ console (unbuffered).
    We also print+flush for the plain-python/pytest paths.
    """
    line = str(msg)
    try:
        import FreeCAD

        FreeCAD.Console.PrintMessage(line + "\n")
        return  # console handled it; avoid double output on stdout
    except Exception:
        pass
    try:
        print(line, flush=True)
    except Exception:
        print(line)


def check(name, fn):
    try:
        fn()
        _log("  ok   - {0}".format(name))
    except Exception as exc:  # noqa: BLE001  (smoke test wants every failure)
        _failures.append((name, exc))
        _log("  FAIL - {0}: {1}".format(name, exc))
        traceback.print_exc()


# --- Qt-free checks (work in plain python too) -----------------------------
def _import_package():
    import emstudio  # noqa: F401
    from emstudio import version

    assert version.__version__, "version string empty"


def _version_matches_package_xml():
    from emstudio import version

    xml = os.path.join(_ROOT, "package.xml")
    with open(xml, "r", encoding="utf-8") as fh:
        text = fh.read()
    tag = "<version>{0}</version>".format(version.__version__)
    assert tag in text, "package.xml <version> != version.py ({0})".format(version.__version__)

    # ⚠⚠ AND THE PRO OVERLAY, which is the one that actually drifted. There are
    # THREE version strings, not two: package.xml, emstudio/version.py and
    # pro/emstudio_pro/__init__.py. Until 2026-08-22 only the first two were
    # gated; the Pro one was compared against them ONLY inside
    # build_pro_zip.py, i.e. only if somebody happened to run a build. That is
    # exactly how it sat at 0.77.0 through FIVE releases — a check that runs
    # only when you already suspect a problem is not a check.
    # ⛳ Absent pro/ is the NORMAL case in the exported free tree, so its
    # absence is a skip, never a failure. The strictness lives where it can:
    # in the Pro tree, which is the source of truth.
    pro_init = os.path.join(_ROOT, "pro", "emstudio_pro", "__init__.py")
    if os.path.isfile(pro_init):
        with open(pro_init, "r", encoding="utf-8") as fh:
            pro_text = fh.read()
        want = '__version__ = "{0}"'.format(version.__version__)
        assert want in pro_text, (
            "pro/emstudio_pro/__init__.py version != version.py ({0}) — all "
            "THREE version strings must agree".format(version.__version__))

    # ⛳ AND THE README's Status line — the one version string nothing gated,
    # flagged by the 2026-08-20 sweep and found three releases stale (v0.99.0
    # while 1.2.0 shipped, then v1.5.0 while 1.5.1 shipped). The README is
    # exported to the public repo, so this holds in both trees. Absent README
    # would be a broken checkout, so unlike pro/ it is NOT a skip.
    readme = os.path.join(_ROOT, "README.md")
    with open(readme, "r", encoding="utf-8") as fh:
        readme_text = fh.read()
    want_readme = "**Status:** v{0}".format(version.__version__)
    assert want_readme in readme_text, (
        "README.md Status line != version.py ({0}) — the README is a version "
        "surface too, and it has drifted twice".format(version.__version__))


def _package_xml_subdirectory_guard():
    """Regression guard for the invisible-workbench bug (2026-07-05).

    With package.xml present, FreeCAD runs Init/InitGui ONLY from the workbench
    content item's subdirectory — which defaults to the workbench NAME, i.e.
    Mod/EMStudio/EMStudio/. Our init scripts live at the addon root, so package.xml
    MUST carry the SINGULAR element <subdirectory>./</subdirectory> (0.21 parses the
    singular form; a plural <subdirectories> is silently ignored). Without it the
    workbench never appears in the GUI while every headless check still passes.
    """
    xml = os.path.join(_ROOT, "package.xml")
    with open(xml, "r", encoding="utf-8") as fh:
        text = fh.read()
    assert "<subdirectory>./</subdirectory>" in text, (
        "package.xml lost <subdirectory>./</subdirectory> — the workbench will "
        "silently vanish from the FreeCAD GUI (FreeCAD looks in Mod/EMStudio/EMStudio/)"
    )


def _solver_detection_runs():
    from emstudio.setup import solvers

    results = solvers.detect_all()
    assert set(results) == set(solvers.BACKENDS), "detect_all missing backends"
    for key, info in results.items():
        # Found-ness varies by machine; the contract is that it never raises and
        # every entry is a well-formed SolverInfo.
        assert hasattr(info, "found"), "SolverInfo malformed for " + key
        assert info.backend.key == key


def _elmer_env_fortran_compiler():
    """A zip-layout Elmer gets ELMER_Fortran_COMPILER when it ships a compiler.

    `elmerf90` (which builds Elmer USER FUNCTIONS) in the rel26.1 zip has the
    BUILD HOST's compiler path baked in, so on any other machine it compiles
    nothing — measured exit 127, no output. `ELMER_Fortran_COMPILER` is the
    runtime override, and that zip ships GNU Fortran 10.2.0 under
    `stripped_gfortran/`; pointed there, elmerf90 built a real `USE DefUtils`
    UDF (95 812-byte DLL). ⚠ That was not under the full elmer_env: its
    ELMER_LIB breaks the link on both zips (measured 2026-10-07,
    docs/upstream/elmer-repin-2026-10-07.md). The snapshot pinned since
    2026-10-07 has no `stripped_gfortran/` (its elmerf90 relocates to the
    gfortran in bin/), so there the override stays dormant; this check pins
    the override's logic on the layout that needs it.

    EMStudio ships no UDF today, so this changes nothing that runs — which is
    exactly why it needs a check, or it would rot unnoticed until the first
    user function fails for a reason nobody would connect to a compiler path.
    """
    import shutil
    import tempfile

    from emstudio.solvers.elmer import runner

    if os.name != "nt":
        return "skipped off Windows (elmer_env returns None by design)"

    root = tempfile.mkdtemp()
    # Removed on the way out, pass or fail: it used to stay in the temp
    # folder after every Windows run (2026-11-13).
    try:
        os.makedirs(os.path.join(root, "share", "elmersolver", "lib"))
        os.makedirs(os.path.join(root, "bin"))
        exe = os.path.join(root, "bin", "ElmerSolver.exe")
        open(exe, "w").close()

        # no shipped compiler -> the variable must NOT be invented
        env = runner.elmer_env(exe)
        assert env and env.get("ELMER_HOME") == root, "elmer_env broke"
        assert "ELMER_Fortran_COMPILER" not in env, \
            "pointed at a compiler that is not there"

        # shipped compiler present -> wired up
        gf = os.path.join(root, "stripped_gfortran", "bin",
                          "x86_64-w64-mingw32-gfortran.exe")
        os.makedirs(os.path.dirname(gf))
        open(gf, "w").close()
        env = runner.elmer_env(exe)
        assert env.get("ELMER_Fortran_COMPILER") == gf, \
            "shipped gfortran not wired: {0}".format(env.get("ELMER_Fortran_COMPILER"))

        # a user's own choice always wins
        os.environ["ELMER_Fortran_COMPILER"] = "C:/mine/gfortran.exe"
        try:
            env = runner.elmer_env(exe)
            assert "ELMER_Fortran_COMPILER" not in env, \
                "overrode the user's own ELMER_Fortran_COMPILER"
        finally:
            os.environ.pop("ELMER_Fortran_COMPILER", None)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return "wired to the shipped stripped_gfortran"


def _gate_runner_one_transcript():
    """tests/run_gate.py delivers a gate's transcript EXACTLY ONCE, keeps it
    through a hard exit, and still says why a failing gate failed.

    What this guards, all measured:
    * 2026-08-06: a bare freecadcmd run drops print() when the script ends in
      sys.exit / SystemExit (Python's stdout buffer is never flushed on that
      path), so a failing gate was exit 1 with a zero-byte stderr and got
      mis-attributed. The shim exists for that.
    * 2026-09-25: the shim TEED — stream copy AND Console copy — so every
      printed check line reached stdout twice and `run_battery --all`
      counted both: every published --all total was ~9 % high, and once the
      output passed the C stdio buffer (~4 KiB) the two writers spliced lines.
    * 2026-09-25, the review: Console output sits in C stdio until a NORMAL
      exit, so a crash in FreeCAD's teardown or an os._exit lost everything
      unless the shim flushes it per line.
    This check used to grep run_gate.py for the word "Console.PrintMessage",
    which the doubling shim satisfied. It now RUNS a fixture gate through the
    real shim under freecadcmd, captured exactly as run_battery captures it,
    and counts with run_battery's own regex: a pass; a SystemExit("msg")
    failure (the message once); an uncaught exception (the traceback); an
    integer exit code (kept); an os._exit with nothing flushed (every line
    still there); and ~77 KiB of INTERLEAVED print() and Console lines.
    Skips out loud where freecadcmd is absent (CI).
    """
    import shutil as _shutil
    import subprocess as _subprocess
    import tempfile as _tempfile

    fc = _shutil.which("freecadcmd")
    if not fc:
        # _log, not print: under a freecadcmd host a bare print is dropped,
        # and a skip nobody can see reads exactly like a pass
        _log("       (no freecadcmd on PATH — run_gate's transcript not "
             "exercised here)")
        return
    sys.path.insert(0, os.path.join(_ROOT, "tests", "validation"))
    try:
        import run_battery as _rb
    finally:
        sys.path.pop(0)
    shim = os.path.join(_ROOT, "tests", "run_gate.py")
    fixture = (
        "import os, sys\n"
        "import FreeCAD\n"
        "N, K, PAD = (int(os.environ[k]) for k in ('FX_N', 'FX_K', 'FX_PAD'))\n"
        # INTERLEAVED, the way a mixed gate writes: a second writer's line
        # landing between two of the first's is what lets a buffer boundary
        # splice them — a fixture that writes in two blocks never exercises it
        "for i in range(max(N, K)):\n"
        "    if i < N:\n"
        "        print('  ok    fixture print check %04d \u2014 %s' % (i, 'x' * PAD))\n"
        "    if i < K:\n"
        "        FreeCAD.Console.PrintMessage('  ok    fixture console check %04d \u2014 %s\\n' % (i, 'y' * PAD))\n"
        "mode = os.environ['FX_MODE']\n"
        "if mode == 'fail':\n"
        "    raise SystemExit('FIXTURE GATE FAILED: on purpose')\n"
        "if mode == 'raise':\n"
        "    raise RuntimeError('FIXTURE GATE CRASHED: on purpose')\n"
        "if mode == 'exit2':\n"
        "    sys.exit(2)\n"
        "if mode == 'osexit':\n"
        "    os._exit(3)\n"
        "print('FIXTURE GATE PASSED')\n"
        "sys.exit(0)\n")
    # Scrubbed because smoke also runs under the 1.1.x AppImage host (1.1.4 by
    # default), which exports these for its own mount; there `freecadcmd` on
    # PATH is the AppImage's OWN, so that leg exercises the shim under 1.1.x.
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONHOME", "PYTHONPATH", "LD_LIBRARY_PATH")}
    env["PYTHONIOENCODING"] = "utf-8"
    cases = [                       # mode, print, Console, pad, rc, must arrive once
        ("pass", 11, 0, 20, 0, "FIXTURE GATE PASSED"),
        ("fail", 11, 0, 20, 1, "FIXTURE GATE FAILED: on purpose"),
        # the traceback's LAST line (its source line also quotes the text)
        ("raise", 11, 0, 20, 1, "RuntimeError: FIXTURE GATE CRASHED: on purpose"),
        ("exit2", 11, 0, 20, 2, None),
        ("osexit", 11, 0, 20, 3, None),         # nothing flushed by the gate
        ("pass", 400, 400, 60, 0, "FIXTURE GATE PASSED"),   # ~77 KiB, mixed
    ]
    with _tempfile.TemporaryDirectory() as tmp:
        gate = os.path.join(tmp, "fixture_gate.py")
        with open(gate, "x", encoding="utf-8") as fh:
            fh.write(fixture)
        for mode, n, k, pad, want_rc, banner in cases:
            home = _tempfile.mkdtemp(dir=tmp)   # isolated: no Mod, fast start
            run_env = dict(env, FX_MODE=mode, FX_N=str(n), FX_K=str(k),
                           FX_PAD=str(pad), FREECAD_USER_HOME=home)
            proc = _subprocess.run([fc, shim, gate], capture_output=True,
                                   text=True, encoding="utf-8",
                                   errors="replace", env=run_env, timeout=180,
                                   stdin=_subprocess.DEVNULL)
            out = (proc.stdout or "") + (proc.stderr or "")
            counted = len(_rb._CHECK_LINE_RE.findall(out))
            what = "%s, %d print + %d Console lines" % (mode, n, k)
            assert counted == n + k, (
                "run_gate delivered %d check lines for %d (%s) — the transcript "
                "is %s" % (counted, n + k, what,
                           "DOUBLED" if counted > n + k else "LOSSY"))
            assert proc.returncode == want_rc, (
                "run_gate turned exit %d into %d (%s)"
                % (want_rc, proc.returncode, what))
            if banner:
                assert out.count(banner) == 1, (
                    "%r arrived %d times (%s) — a failing gate must say why, "
                    "once" % (banner, out.count(banner), what))


def _gate_runner_imports_its_own_tree():
    """A gate run through tests/run_gate.py imports ITS OWN tree's emstudio.

    FreeCAD imports `emstudio` at start-up from whatever its Mod dir links to
    (on the home box the dev symlink: EMStudioPro), so until 2026-09-25 a
    FREE-tree battery's freecadcmd gates silently tested the PRO package.
    Here a DECOY `emstudio` is planted in an isolated FreeCAD Mod dir; its
    Init.py announces itself, so a run where the decoy never loaded (a host
    that does not read that Mod dir) is told apart from a fixed one instead
    of passing vacuously. The fixture, run through the real shim, must
    report the emstudio of THIS repo.
    """
    import shutil as _shutil
    import subprocess as _subprocess
    import tempfile as _tempfile

    fc = _shutil.which("freecadcmd")
    if not fc:
        _log("       (no freecadcmd on PATH — run_gate's import isolation not "
             "exercised here)")
        return
    shim = os.path.join(_ROOT, "tests", "run_gate.py")
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONHOME", "PYTHONPATH", "LD_LIBRARY_PATH")}
    with _tempfile.TemporaryDirectory() as tmp:
        decoy = os.path.join(tmp, "home", "Mod", "EMStudio")
        os.makedirs(os.path.join(decoy, "emstudio"))
        with open(os.path.join(decoy, "Init.py"), "x", encoding="utf-8") as fh:
            fh.write("import emstudio\nimport FreeCAD\n"
                     "FreeCAD.Console.PrintMessage('DECOY-LOADED\\n')\n")
        with open(os.path.join(decoy, "emstudio", "__init__.py"), "x",
                  encoding="utf-8") as fh:
            fh.write("DECOY = True\n")
        gate = os.path.join(tmp, "fixture_gate.py")
        with open(gate, "x", encoding="utf-8") as fh:
            fh.write("import os, sys\nimport emstudio\n"
                     "print('EMSTUDIO-AT=' + os.path.realpath(emstudio.__file__))\n"
                     "sys.exit(0)\n")
        proc = _subprocess.run(
            [fc, shim, gate], capture_output=True, text=True, encoding="utf-8",
            errors="replace", stdin=_subprocess.DEVNULL, timeout=180,
            env=dict(env, PYTHONIOENCODING="utf-8",
                     FREECAD_USER_HOME=os.path.join(tmp, "home")))
    out = (proc.stdout or "") + (proc.stderr or "")
    assert "DECOY-LOADED" in out, (
        "the decoy Mod was not loaded at FreeCAD start-up, so this host cannot "
        "show whether run_gate isolates the import — rc %d, tail %r"
        % (proc.returncode, out.strip().splitlines()[-3:]))
    at = [l.split("=", 1)[1] for l in out.splitlines()
          if l.startswith("EMSTUDIO-AT=")]
    own = os.path.realpath(os.path.join(_ROOT, "emstudio", "__init__.py"))
    assert at and at[0] == own, (
        "a gate run through run_gate.py imported emstudio from %r, not this "
        "tree (%s) — FreeCAD's start-up copy leaked into the gate"
        % (at[0] if at else None, _ROOT))


#: A stand-in FreeCAD for _test_runner_runs_the_named_script. It reproduces what
#: real FreeCAD was MEASURED doing on 2026-10-18 (0.21.2 Linux + macOS, 1.1.4
#: Linux + macOS, 1.1.3 Windows), taking the worst case of each, and records
#: what the runner handed it:
#:   * a file that is not there: "Exception while processing file" and EXIT 0
#:     (every freecadcmd; only the Linux AppImage exits 1, and only when the
#:     bad path is the first file);
#:   * the script sees FreeCAD's whole command line in sys.argv, the Linux
#:     AppImage's own --console included, under its basename as __name__;
#:   * every argument after the script is then run as a file of its own,
#:     unless the script raised SystemExit — whose message FreeCAD never prints.
#: (Not runpy.run_path: that rewrites sys.argv[0] to the script, which FreeCAD
#: does not, and run_gate.py finds itself in sys.argv.)
_STANDIN_FREECAD = r'''
import json, os, sys, types
args = sys.argv[1:]
with open(os.environ["STANDIN_LOG"], "a", encoding="utf-8") as fh:
    fh.write(json.dumps({"argv": args,
                         "gate_args": os.environ.get("EMSTUDIO_GATE_ARGS")}) + "\n")
sys.modules["FreeCAD"] = types.ModuleType("FreeCAD")   # no Console: plain stdout
for f in [a for a in args if not a.startswith("--")]:
    if not os.path.isfile(f):
        sys.stderr.write("Exception while processing file: %s [Unknown file]\n" % f)
        continue
    try:
        with open(f, encoding="utf-8") as fh:
            code = compile(fh.read(), f, "exec")
        exec(code, {"__name__": os.path.splitext(os.path.basename(f))[0],
                    "__file__": f, "__builtins__": __builtins__})
    except SystemExit as exc:
        c = exc.code
        sys.exit(c if isinstance(c, int) else (0 if c is None else 1))
sys.exit(0)
'''


def _test_runner_runs_the_named_script():
    """tests/run_pro_freecad.{sh,py} run the script they are given, or refuse
    it OUT LOUD before FreeCAD starts; run_gate.py gets its gate and the gate's
    arguments. Never a pass that ran nothing.

    What this guards, measured 2026-10-18 (see _STANDIN_FREECAD for the builds):
    * FreeCAD exits 0 on a script that is not there, and the .sh handed it
      "$REPO/$SCRIPT" — so an ABSOLUTE path became "<tree>//abs/…" and the
      run reported success having run nothing;
    * FreeCAD runs every argument after the script as a file of its own, and
      the Linux AppImage puts --console in sys.argv[1], which run_gate.py took
      for the gate's name: `run_pro_freecad.sh tests/run_gate.py <gate>`
      exited 1 with no output (FreeCAD prints no SystemExit message).
    Both runners are driven against the stand-in FreeCAD above, in a
    throwaway tree holding a probe script, a probe gate and a copy of the
    real run_gate.py, so no FreeCAD is needed and CI runs it. The .sh runs on
    Linux and macOS — macOS through its Linux leg with a stand-in `uname`,
    because its own leg needs /Applications/FreeCAD-<ver>.app, and the
    resolution under test sits above the platform switch. The .py's Windows
    leg (_run_windows, with the stand-in as its FreeCAD) runs on every OS.
    Each case asserts the exit code, the message, what the stand-in was
    handed and what actually ran, so a refusal cannot pass for a run.
    """
    import json as _json
    import shutil as _shutil
    import subprocess as _subprocess
    import tempfile as _tempfile

    # A plain python for the stand-in. Under a FreeCAD host sys.executable is
    # FreeCAD itself, and under the 1.1.4 AppImage PATH leads with its own
    # mount, whose python needs the environment scrubbed below.
    exe = sys.executable or ""
    py = exe if os.path.basename(exe).lower().startswith("python") else None
    if py is None and os.name == "nt":
        cand = os.path.join(os.path.dirname(exe), "python.exe")
        py = cand if os.path.isfile(cand) else None
    if py is None:
        appdir = os.environ.get("APPDIR")
        path = os.pathsep.join(
            p for p in os.environ.get("PATH", "").split(os.pathsep)
            if not (appdir and p.startswith(appdir)))
        py = _shutil.which("python3", path=path) or _shutil.which("python", path=path)
    assert py, "no plain python found to run the stand-in FreeCAD"
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONHOME", "PYTHONPATH", "LD_LIBRARY_PATH",
                        "EMSTUDIO_GATE_ARGS", "EMSTUDIO_TREE", "FREECAD_VER",
                        "GUI_SMOKE_LOG")}
    env["PYTHONIOENCODING"] = "utf-8"
    tests = os.path.join(_ROOT, "tests")
    covered = []

    def norm(p):
        return os.path.normcase(os.path.realpath(p))

    with _tempfile.TemporaryDirectory() as tmp:
        tree = os.path.join(tmp, "tree")
        os.makedirs(os.path.join(tree, "tests", "validation"))
        _shutil.copy(os.path.join(tests, "run_gate.py"),
                     os.path.join(tree, "tests", "run_gate.py"))
        probe = ("import os\n"
                 "with open(os.environ['PROBE_OUT'], 'a') as fh:\n"
                 "    fh.write('SCRIPT-RAN\\n')\n")
        for where in (os.path.join(tree, "tests"), tmp):    # tmp: OUTSIDE the tree
            with open(os.path.join(where, "probe_script.py"), "w",
                      encoding="utf-8") as fh:
                fh.write(probe)
        with open(os.path.join(tree, "tests", "validation", "probe_gate.py"),
                  "w", encoding="utf-8") as fh:
            fh.write("import json, os, sys\n"
                     "with open(os.environ['PROBE_OUT'], 'a') as fh:\n"
                     "    fh.write('GATE-RAN %s %s\\n' % (json.dumps(sys.argv[1:]),\n"
                     "             json.dumps(os.environ.get('EMSTUDIO_GATE_ARGS'))))\n"
                     "print('PROBE GATE RAN')\n"
                     "sys.exit(int(sys.argv[1]) if len(sys.argv) > 1 else 0)\n")
        standin_py = os.path.join(tmp, "standin_freecad.py")
        with open(standin_py, "w", encoding="utf-8") as fh:
            fh.write(_STANDIN_FREECAD)

        abs_script = os.path.join(tree, "tests", "probe_script.py")
        cases = [   # label, argv, rc (None = any non-zero), message, script ran,
                    # gate run (its argv), argv the stand-in gets, gate args env
            ("a relative script", ["tests/probe_script.py"],
             0, None, True, None, [abs_script], None),
            ("an ABSOLUTE script inside the tree", [abs_script],
             0, None, True, None, [abs_script], None),
            ("a missing relative script", ["tests/no_such_script.py"],
             None, "no such script", False, None, None, None),
            ("a missing ABSOLUTE script",
             [os.path.join(tree, "tests", "no_such_script.py")],
             None, "no such script", False, None, None, None),
            ("a script OUTSIDE the tree", [os.path.join(tmp, "probe_script.py")],
             None, "outside the tree under test", False, None, None, None),
            ("arguments for a script that is not run_gate.py",
             ["tests/probe_script.py", "tests/probe_script.py"],
             None, "takes no arguments", False, None, None, None),
            ("a gate and its argument through run_gate.py",
             ["tests/run_gate.py", "tests/validation/probe_gate.py", "3"],
             3, "PROBE GATE RAN", False, ["3"],
             [os.path.join(tree, "tests", "run_gate.py")],
             "tests/validation/probe_gate.py\n3"),
            ("a missing gate through run_gate.py",
             ["tests/run_gate.py", "tests/validation/no_such_gate.py"],
             None, "run_gate: no such gate", False, None,
             [os.path.join(tree, "tests", "run_gate.py")],
             "tests/validation/no_such_gate.py"),
            ("run_gate.py with no gate", ["tests/run_gate.py"],
             None, "usage: run_gate.py", False, None,
             [os.path.join(tree, "tests", "run_gate.py")], None),
            ("a gate argument holding a newline",
             ["tests/run_gate.py", "tests/validation/probe_gate.py\n3"],
             None, "holds a newline", False, None, None, None),
        ]

        legs = []
        if os.name != "nt" and _shutil.which("bash"):
            home = os.path.join(tmp, "home")
            os.makedirs(os.path.join(home, "Downloads"))
            appimage = os.path.join(home, "Downloads",
                                    "FreeCAD_0.0.0-standin.AppImage")
            with open(appimage, "w", encoding="utf-8") as fh:
                fh.write("#!%s\n%s" % (py, _STANDIN_FREECAD))
            os.chmod(appimage, 0o755)
            sh_env = dict(env, HOME=home, FREECAD_VER="0.0.0", EMSTUDIO_TREE=tree)
            if sys.platform == "darwin":
                fake_bin = os.path.join(tmp, "bin")
                os.makedirs(fake_bin)
                with open(os.path.join(fake_bin, "uname"), "w") as fh:
                    fh.write("#!/bin/sh\necho Linux\n")
                os.chmod(os.path.join(fake_bin, "uname"), 0o755)
                sh_env["PATH"] = fake_bin + os.pathsep + sh_env.get("PATH", "")
            legs.append((".sh", ["bash", os.path.join(tests, "run_pro_freecad.sh")],
                         sh_env))
        else:
            _log("       (run_pro_freecad.sh not driven here: %s — the Windows "
                 "runner's own leg is)" % ("Windows" if os.name == "nt"
                                          else "no bash"))
        if os.name == "nt":
            standin = os.path.join(tmp, "standin_freecad.bat")
            with open(standin, "w", encoding="utf-8") as fh:
                fh.write('@"%s" "%s" %%*\n@exit /b %%ERRORLEVEL%%\n'
                         % (py, standin_py))
        else:
            standin = os.path.join(tmp, "standin_freecad")
            with open(standin, "w", encoding="utf-8") as fh:
                fh.write("#!%s\n%s" % (py, _STANDIN_FREECAD))
            os.chmod(standin, 0o755)
        driver = ("import os, sys\n"
                  "sys.path.insert(0, os.environ['RUNNER_DIR'])\n"
                  "import run_pro_freecad as r\n"
                  "sys.exit(r._run_windows(sys.argv[1:], find_freecad="
                  "lambda ver, gui: os.environ['STANDIN']))\n")
        legs.append((".py Windows leg", [py, "-c", driver],
                     dict(env, RUNNER_DIR=tests, STANDIN=standin,
                          EMSTUDIO_TREE=tree)))

        for leg, cmd, leg_env in legs:
            for (label, argv, want_rc, msg, script_ran, gate_argv,
                 handed, gate_args) in cases:
                what = "%s, %s" % (leg, label)
                log = os.path.join(tmp, "standin.log")
                out_file = os.path.join(tmp, "probe.out")
                for f in (log, out_file):
                    if os.path.exists(f):
                        os.remove(f)
                proc = _subprocess.run(
                    cmd + argv, cwd=tmp, capture_output=True, text=True,
                    encoding="utf-8", errors="replace", timeout=120,
                    stdin=_subprocess.DEVNULL,
                    env=dict(leg_env, STANDIN_LOG=log, PROBE_OUT=out_file))
                out = (proc.stdout or "") + (proc.stderr or "")
                tail = out.strip().splitlines()[-3:]
                ran = (open(out_file, encoding="utf-8").read().splitlines()
                       if os.path.exists(out_file) else [])
                calls = ([_json.loads(l) for l in open(log, encoding="utf-8")]
                         if os.path.exists(log) else [])
                # Most specific first, so a regression names itself: whether
                # FreeCAD started, what ran, what FreeCAD was handed, then the
                # exit code and the words.
                if handed is None:
                    assert not calls, (
                        "%s: FreeCAD was started (handed %r) — the refusal "
                        "must come first" % (what, [c["argv"] for c in calls]))
                else:
                    assert len(calls) == 1, (
                        "%s: FreeCAD started %d times, wanted once (tail %r)"
                        % (what, len(calls), tail))
                assert ran.count("SCRIPT-RAN") == (1 if script_ran else 0), (
                    "%s: the probe script ran %d times, wanted %d (stand-in "
                    "handed %r)" % (what, ran.count("SCRIPT-RAN"),
                                    1 if script_ran else 0,
                                    [c["argv"] for c in calls]))
                if handed is not None:
                    files = [a for a in calls[0]["argv"] if not a.startswith("--")]
                    assert [norm(f) for f in files] == [norm(h) for h in handed], (
                        "%s: FreeCAD was handed %r, wanted only %r — anything "
                        "after the script, FreeCAD runs as a file of its own"
                        % (what, calls[0]["argv"], handed))
                    assert calls[0]["gate_args"] == gate_args, (
                        "%s: EMSTUDIO_GATE_ARGS was %r, wanted %r"
                        % (what, calls[0]["gate_args"], gate_args))
                if want_rc is None:
                    assert proc.returncode != 0, (
                        "%s: exit 0 — a run that should have been REFUSED "
                        "passed (tail %r)" % (what, tail))
                else:
                    assert proc.returncode == want_rc, (
                        "%s: exit %d, wanted %d (tail %r)"
                        % (what, proc.returncode, want_rc, tail))
                if msg:
                    assert out.count(msg) == 1, (
                        "%s: %r appeared %d times, wanted once — a run must "
                        "say what it did or why it refused (tail %r)"
                        % (what, msg, out.count(msg), tail))
                gates = [l for l in ran if l.startswith("GATE-RAN ")]
                if gate_argv is None:
                    assert not gates, "%s: a gate ran: %r" % (what, gates)
                else:
                    assert gates == ["GATE-RAN %s null" % _json.dumps(gate_argv)], (
                        "%s: the probe gate ran as %r, wanted once with argv %r "
                        "and EMSTUDIO_GATE_ARGS gone from its environment"
                        % (what, gates, gate_argv))
                covered.append(what)
    _log("       (%d runner cases: %s × %d — %s)"
         % (len(covered), " + ".join(l[0] for l in legs), len(cases),
            "; ".join(c[0] for c in cases)))


def _every_check_line_is_countable():
    """Every gate's ok AND FAIL line is one `run_battery` can count.

    The battery measures COVERAGE by counting `_CHECK_LINE_RE` lines. Until
    2026-09-25 21 gates printed failures as "  FAIL - x" / "  FAIL x" (one
    space) and the regex wanted two, so a FAILED check vanished from a red
    run's count; the regex's FAIL half was widened. This keeps the two in
    step: a gate printing a format the counter cannot read goes red here.

    Every gate is read three ways, and BOTH outcomes of every gate must be
    read by at least one — a gate (or an outcome) nothing could read is a
    FAILURE here, never a quiet skip:
    * DYNAMIC — every function named `check` / `_check`, at ANY depth (some
      gates nest it inside main()), is lifted with `ast` and called in an
      isolated namespace, with and without a detail, once passing, once
      failing. Output printed before an error still counts as read. FreeCAD
      is stubbed through a private `__import__`, NEVER in sys.modules (a fake
      FreeCAD there makes gate files run themselves).
    * TEMPLATES — every `"ok…" if c else "FAIL…"` choice is rendered through
      its `%` / `.format` template (or as the head of a `+` concatenation).
    * LITERALS — every string that starts a line with ok / PASS / FAIL and
      carries text after it (a second printer, a failure-only message, an
      inline check line) must itself be countable.
    """
    import ast as _ast
    import builtins as _bi
    import contextlib as _cl
    import glob as _glob
    import io as _io
    import re as _re

    sys.path.insert(0, os.path.join(_ROOT, "tests", "validation"))
    try:
        import run_battery as _rb
    finally:
        sys.path.pop(0)
    rx = _rb._CHECK_LINE_RE
    probe = "probe-label-7c1"
    # a line that LOOKS like a check result: indent, the word, then a
    # separator or text (bare "FAIL" tokens are template branches, read above)
    looks = _re.compile(r"^\s*(ok|PASS|FAIL)(?=[\s:\-\]|])")

    class _Con(object):
        def __init__(self, sink):
            self.sink = sink

        def PrintMessage(self, t):
            self.sink.append(t)
        PrintError = PrintWarning = PrintLog = PrintMessage

    class _FC(object):
        pass

    def _run_lifted(fn, path, ok):
        """Probe-bearing output lines of the lifted check(): the union over
        both call forms and both global shapes. Output printed BEFORE an
        error counts — an error after the line is the gate's business."""
        got = []
        for args in ((probe, ok), (probe, ok, "detail")):
            for glb in ({"CHECKS": [], "_FAILED": [], "EXECUTED": {}, "RAN": 0},
                        {"CHECKS": 0, "_FAILED": 0, "EXECUTED": 0, "RAN": []}):
                sink = []
                fc = _FC()
                fc.Console = _Con(sink)
                real_import = _bi.__import__

                def _imp(name, *a, **k):
                    return fc if name == "FreeCAD" else real_import(name, *a, **k)
                ns = dict(glb, FAILURES=[], failures=[], _FAILS=[],
                          _TIER=["probe"], FreeCAD=fc, sys=sys, os=os,
                          __builtins__=dict(vars(_bi), __import__=_imp))
                buf = _io.StringIO()
                try:
                    exec(compile(_ast.Module(body=[fn], type_ignores=[]),
                                 path, "exec"), ns)
                    with _cl.redirect_stdout(buf):
                        ns[fn.name](*args)
                except BaseException:   # noqa: BLE001 — keep what printed
                    pass
                lines = [l for l in (buf.getvalue() + "".join(sink)).splitlines()
                         if probe in l]
                if lines:
                    got.extend(lines)
                    break               # this call form is read
        return got

    def _templates(tree):
        """(outcome, rendered line) for every ok/FAIL choice we can render."""
        out = []
        parents = {}
        for node in _ast.walk(tree):
            for child in _ast.iter_child_nodes(node):
                parents[child] = node
        for node in _ast.walk(tree):
            if not (isinstance(node, _ast.IfExp)
                    and all(isinstance(b, _ast.Constant)
                            and isinstance(b.value, str)
                            for b in (node.body, node.orelse))):
                continue
            words = [node.body.value.strip(), node.orelse.value.strip()]
            if not any(w.startswith("FAIL") for w in words):
                continue
            up, pos = parents.get(node), 0   # the choice's slot in a `%` tuple
            if isinstance(up, _ast.Tuple):
                pos = up.elts.index(node)
                up = parents.get(up)
            for branch in (node.body.value, node.orelse.value):
                outcome = "FAIL" if branch.strip().startswith("FAIL") else "ok"
                if (isinstance(up, _ast.BinOp) and isinstance(up.op, _ast.Mod)
                        and isinstance(up.left, _ast.Constant)):
                    args = [probe] * up.left.value.count("%s")
                    if pos < len(args):
                        args[pos] = branch
                    try:
                        out.append((outcome, up.left.value % tuple(args)))
                    except (TypeError, ValueError):
                        pass
                elif (isinstance(up, _ast.Call)
                      and isinstance(up.func, _ast.Attribute)
                      and up.func.attr == "format"
                      and isinstance(up.func.value, _ast.Constant)):
                    try:
                        out.append((outcome, up.func.value.value.format(
                            branch, probe, "", "", "")))
                    except (IndexError, KeyError, ValueError):
                        pass
                elif (isinstance(up, _ast.BinOp) and isinstance(up.op, _ast.Add)
                      and up.left is node):
                    out.append((outcome, branch + probe))  # ("  FAIL " …) + msg
        return out

    def _literals(tree):
        """(outcome, line) for every check-result-looking line a string starts."""
        out = []
        # docstrings and other bare string STATEMENTS are never printed — a
        # prose line in one that happens to begin "PASS …" is not a check line
        silent = {id(n.value) for n in _ast.walk(tree)
                  if isinstance(n, _ast.Expr) and isinstance(n.value, _ast.Constant)}
        for node in _ast.walk(tree):
            if id(node) in silent:
                continue
            if isinstance(node, _ast.JoinedStr):
                parts = [v.value for v in node.values[:1]
                         if isinstance(v, _ast.Constant)]
            elif isinstance(node, _ast.Constant) and isinstance(node.value, str):
                parts = [node.value]
            else:
                continue
            for text in parts:
                segs = [text.split("\n")[0]] + text.split("\n")[1:]
                for seg in segs:
                    m = looks.match(seg)
                    if not m or len(seg.strip()) <= len(m.group(1)) + 1:
                        continue        # bare token: a template branch
                    line = _re.sub(r"\{[^{}]*\}|%[sdrf]", "x", seg)
                    out.append((m.group(1).replace("PASS", "ok"), line))
        return out

    bad, uncovered, n_dyn, n_tpl, n_lit = [], [], 0, 0, 0
    gates = sorted(g for g in _glob.glob(os.path.join(
        _ROOT, "tests", "validation", "*.py"))
        if os.path.basename(g) not in ("run_battery.py", "__init__.py"))
    for path in gates:
        name = os.path.basename(path)[:-3]
        with open(path, encoding="utf-8") as fh:
            tree = _ast.parse(fh.read())
        read = {"ok": False, "FAIL": False}
        for fn in [n for n in _ast.walk(tree) if isinstance(n, _ast.FunctionDef)
                   and n.name in ("check", "_check")]:
            for ok in (True, False):
                lines = _run_lifted(fn, path, ok)
                if not lines:
                    continue
                n_dyn += 1
                read["ok" if ok else "FAIL"] = True
                if not any(rx.match(l) for l in lines):
                    bad.append("%s %s: %r" % (name, "ok" if ok else "FAIL",
                                              lines[0]))
        for kind, rows in (("template", _templates(tree)),
                           ("literal", _literals(tree))):
            for outcome, line in rows:
                if kind == "template":
                    n_tpl += 1
                else:
                    n_lit += 1
                read[outcome] = True
                if not rx.match(line):
                    bad.append("%s (%s): %r" % (name, kind, line))
        missing = [k for k, v in read.items() if not v]
        if name in _rb.SUMMARY_COVERAGE_GATES:
            # the battery's OWN declared exception: coverage is one summary
            # line on success, so there is no ok line to read — its FAIL
            # lines are still read and must still count
            missing = [k for k in missing if k != "ok"]
        if missing:
            uncovered.append("%s (no readable %s line)" % (name, "/".join(missing)))
    _log("       (count-format audit: %d gates; %d check() probes, %d "
         "templates, %d literal lines read)" % (len(gates), n_dyn, n_tpl, n_lit))
    assert not uncovered, (
        "gates whose check-line format this audit could not read — extend it "
        "rather than let them go unchecked: %s" % uncovered)
    assert not bad, ("check lines run_battery cannot count (FAILED checks "
                     "would vanish from a red run's coverage): %s" % bad)


def _battery_forces_utf8():
    """The gate battery must not let the CONSOLE decide a gate's exit code.

    Gates print arrows and "±". On Windows a child inheriting a cp1252 console
    dies with "'charmap' codec can't encode character '→'" — a
    UnicodeEncodeError indistinguishable, from the outside, from a physics
    failure. Measured 2026-08-05: element_designer PASSED from PowerShell and
    FAILED from Git Bash at the same commit.
    """
    src = open(os.path.join(_ROOT, "tests", "validation", "run_battery.py"),
               encoding="utf-8").read()
    assert 'PYTHONIOENCODING="utf-8"' in src,         "run_battery does not force the child's stdout encoding"
    assert 'encoding="utf-8"' in src,         "run_battery does not decode gate output as UTF-8"


def _battery_gives_each_gate_its_own_tmpdir():
    """The battery runs each gate with a TMPDIR of its own: removed when the
    gate PASSES, kept — and named under its FAIL line — when it does not.

    WHY (2026-11-13): gates make files through tempfile and most never remove
    them — one FAST run left 15 folders in /tmp, one ``--all`` 160 (11 GB)
    and Open MPI's runtime files beside them. Pinned:

    1. the rule, with a stand-in for the gate run: a pass's folder is gone, a
       failure's and a timeout's are kept with what the gate wrote, every
       gate is handed a NEW, empty folder, and with no folder to be had the
       gate runs as before (no TMPDIR handed on);
    2. on Linux and macOS the folder stays inside ``GATE_TMPDIR_MAX_CHARS`` —
       what nec2c's 75-character file names leave a gate that hands it
       absolute names, as lpda_nec2 and yagi_nec2 did until 2026-11-13 —
       even when this process's temp folder is longer than macOS's;
    3. under plain python, real children: a gate started by ``_run_gate``
       writes its tempfile INTO the folder it is handed, and with none into
       this process's TMPDIR, as before (a record kit calls it so); and
       ``main()`` on a two-gate plan of stand-ins removes the passing gate's
       folder and keeps the failing one's, named inside the FAIL block that
       battery_proof's report copies.
    """
    import contextlib
    import io
    import re
    import shutil as _shutil
    import tempfile as _tempfile

    sys.path.insert(0, os.path.join(_ROOT, "tests", "validation"))
    try:
        import run_battery as _rb
    finally:
        sys.path.pop(0)

    own = os.path.realpath(_tempfile.mkdtemp(prefix="emstudio_batterycheck_"))
    saved = {n: getattr(_rb, n) for n in (
        "GATE_TMP_PARENT", "FAST", "SOLVER", "_HERE", "_tier_audit")}
    saved_tempdir = _tempfile.tempdir
    saved_env = os.environ.get("TMPDIR")
    made = []           # folders made OUTSIDE own, removed at the end
    try:
        # --- 1. the rule -----------------------------------------------------
        handed = []

        def standin(code):
            def run(name, timeout_s, tmpdir=None):
                handed.append(tmpdir)
                if tmpdir is not None:
                    assert os.path.isdir(tmpdir) and not os.listdir(tmpdir), \
                        "gate %s was not handed a new, empty folder: %r" % (
                            name, tmpdir)
                    with open(os.path.join(tmpdir, "left_by_" + name), "w") as fh:
                        fh.write("evidence")
                return code, 0.1, "stand-in"
            return run

        _rb.GATE_TMP_PARENT = own
        _rc, _dt, _out, kept = _rb._run_gate_in_own_tmp(
            "passes", 1.0, run=standin(0))
        assert handed[-1] and kept is None and not os.path.exists(handed[-1]), \
            "a PASSING gate's folder was not removed: %r" % handed[-1]
        for name, code in (("fails", 1), ("times_out", -1)):
            _rc, _dt, _out, kept = _rb._run_gate_in_own_tmp(
                name, 1.0, run=standin(code))
            assert kept == handed[-1] and os.path.isfile(
                os.path.join(kept, "left_by_" + name)), (
                "a gate that did not pass (rc=%d) lost its folder or what it "
                "wrote: %r" % (code, kept))
        assert len(set(handed)) == len(handed), \
            "two gates shared a folder: %r" % handed
        assert all(os.path.dirname(h) == own for h in handed), \
            "a gate's folder was not made where GATE_TMP_PARENT says: %r" % handed
        _rb.GATE_TMP_PARENT = os.path.join(own, "missing")
        _tempfile.tempdir = os.path.join(own, "missing")
        try:
            _rc, _dt, _out, kept = _rb._run_gate_in_own_tmp(
                "no_folder", 1.0, run=standin(1))
        finally:
            _tempfile.tempdir = saved_tempdir
        assert handed[-1] is None and kept is None, (
            "with no folder to be had the gate did not run as before: "
            "handed %r" % handed[-1])

        # --- 2. nec2c's budget, with a temp folder longer than macOS's -------
        _rb.GATE_TMP_PARENT = saved["GATE_TMP_PARENT"]
        if os.name != "nt":
            long_tmp = os.path.join(own, "x" * 40)
            os.makedirs(long_tmp)
            _tempfile.tempdir = long_tmp
            try:
                d = _rb._gate_tmpdir()
            finally:
                _tempfile.tempdir = saved_tempdir
            if d:
                made.append(d)
            assert d and len(d) <= _rb.GATE_TMPDIR_MAX_CHARS, (
                "a gate's TMPDIR %r is %d characters: a gate handing nec2c "
                "absolute names under it would pass nec2c's 75"
                % (d, len(d or "")))

        # --- 3. real children (plain python: under FreeCAD, sys.executable
        # is FreeCAD itself, which the battery never runs as) -------------
        if "FreeCAD" in sys.modules or not os.path.basename(
                sys.executable).lower().startswith("python"):
            _log("       (under FreeCAD: the battery's real-child legs run "
                 "under python3 smoke)")
            return
        gates = os.path.join(own, "gates")
        os.makedirs(gates)
        for name, code in (("standin_pass", 0), ("standin_fail", 1)):
            with open(os.path.join(gates, name + ".py"), "w") as fh:
                fh.write("import os, sys, tempfile\n"
                         "fd, p = tempfile.mkstemp(prefix=%r)\n"
                         "os.close(fd)\n"
                         "print('  ok    wrote ' + p)\n"
                         "sys.exit(%d)\n" % (name + "_", code))
        _rb._HERE = gates
        x = _tempfile.mkdtemp(prefix="handed_", dir=own)
        rc, _dt, out = _rb._run_gate("standin_pass", 60.0, tmpdir=x)
        assert rc == 0 and [n[:13] for n in os.listdir(x)] == ["standin_pass_"], (
            "a gate handed a folder did not write its tempfile there: %r %r"
            % (out, os.listdir(x)))
        y = _tempfile.mkdtemp(prefix="inherited_", dir=own)
        os.environ["TMPDIR"] = y
        try:
            rc, _dt, out = _rb._run_gate("standin_pass", 60.0)
        finally:
            if saved_env is None:
                os.environ.pop("TMPDIR", None)
            else:
                os.environ["TMPDIR"] = saved_env
        assert rc == 0 and [n[:13] for n in os.listdir(y)] == ["standin_pass_"], (
            "a gate handed NO folder did not use this process's TMPDIR as "
            "before: %r %r" % (out, os.listdir(y)))

        _rb.FAST = {"standin_pass": None, "standin_fail": None}
        _rb.SOLVER = []
        _rb._tier_audit = lambda: None
        mainp = os.path.join(own, "main")       # step 1's kept folders are in own
        os.makedirs(mainp)
        _rb.GATE_TMP_PARENT = mainp
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = _rb.main([])
        text = buf.getvalue()
        # battery_proof's own pattern for a FAIL line and the block under it
        blocks = [m.group(0) for m in re.finditer(
            r"^  FAIL\s.*(?:\n        \|.*)*", text, re.M)]
        named = re.findall(r"^        \| temp folder kept: (.+)$", text, re.M)
        assert code == 1 and len(blocks) == 1 and "standin_fail" in blocks[0] \
            and len(named) == 1 and named[0] in blocks[0], (
                "main() did not name the failing gate's folder inside its "
                "FAIL block:\n" + text)
        kept = named[0]
        assert os.path.isdir(kept) and [n[:13] for n in os.listdir(kept)] \
            == ["standin_fail_"], (
                "the failing gate's folder does not hold what it wrote: %r"
                % (os.listdir(kept) if os.path.isdir(kept) else kept))
        left = sorted(os.listdir(mainp))
        assert left == [os.path.basename(kept)] and \
            os.path.dirname(kept) == mainp, (
                "main() left %r — the passing gate's folder must be gone" % left)
    finally:
        for n, v in saved.items():
            setattr(_rb, n, v)
        _tempfile.tempdir = saved_tempdir
        if saved_env is None:
            os.environ.pop("TMPDIR", None)
        else:
            os.environ["TMPDIR"] = saved_env
        _shutil.rmtree(own, ignore_errors=True)
        for d in made:
            _shutil.rmtree(d, ignore_errors=True)


def _openems_python_resolver():
    """:func:`_openems_python_search` with the user's SAVED solver paths out
    of the way.

    The check below is about the search and the variables. A path saved in
    Solver Setup comes before both (AJ's ruling of 2026-10-25), so on a box
    whose real preferences hold a saved openEMS python every one of its
    asserts got the saved path back and failed — measured 2026-12-30, the
    first smoke under FreeCAD 26.3's REAL home after a saved choice existed
    there. The saved-path order has its own checks; here it is switched off,
    and put back whatever happens (a leaked stub would blind every later
    check that reads a saved path).
    """
    from emstudio.setup import solvers
    saved = solvers._pref_path
    solvers._pref_path = lambda key: ""
    try:
        _openems_python_search()
    finally:
        solvers._pref_path = saved


def _openems_python_search():
    """openEMS's interpreter is found on BOTH venv layouts, and asks no FreeCAD.

    openEMS is the one backend driven through a python module rather than a
    CLI, so "is it usable?" is a question about an interpreter. Two things are
    pinned here:

    1. The resolver must be importable WITHOUT FreeCAD. It used to live in
       ``solvers/openems/runner.py``, whose import chain reaches
       ``objects.analysis`` -> ``import FreeCAD`` — so a gate could not ask
       whether openEMS existed without FreeCAD, and four openEMS gates FAILED
       where they should have skipped.
    2. Windows puts a virtualenv's interpreter at ``venv\\Scripts\\python.exe``,
       not ``venv/bin/python``. Only the POSIX layout was probed, so a working
       Windows install could never be detected.
    """
    import subprocess
    import tempfile

    from emstudio.setup import solvers

    # (1) FreeCAD-free: prove it in a CHILD interpreter, because this one may
    # already have FreeCAD imported.
    #
    # Compare BEFORE and AFTER rather than asserting absence: under freecadcmd
    # `sys.executable` IS freecadcmd, so the child has FreeCAD loaded by
    # construction and a bare "not in sys.modules" fails on a correct resolver.
    # (It did — caught by running the free export under FreeCAD, which is the
    # whole reason that rule exists.) The check is strict under `python3
    # smoke`, which is what CI runs, and degrades to a no-op under freecadcmd.
    probe = ("import sys; sys.path.insert(0, {0!r});"
             "before = 'FreeCAD' in sys.modules;"
             "import emstudio.setup.solvers as s;"
             "after = 'FreeCAD' in sys.modules;"
             "assert before or not after, 'importing the resolver pulled in FreeCAD';"
             "assert callable(s.find_openems_python)").format(_ROOT)
    out = subprocess.run([sys.executable, "-c", probe], capture_output=True,
                         text=True)
    assert out.returncode == 0, \
        "find_openems_python is not FreeCAD-free: " + (out.stderr or "")[-200:]

    # (2) both venv layouts, against a synthetic install tree.
    # The fake binary is made EXECUTABLE: find_backend's env override requires
    # os.access(.., X_OK), which a bare empty file fails on POSIX. An earlier
    # draft tolerated a None result instead, and that branch was unfalsifiable
    # — deleting the Windows layout still passed. Assert the exact path.
    # The tree is removed on the way out, pass or fail: it used to stay in
    # the temp folder after every smoke run (2026-11-13).
    import shutil
    root = tempfile.mkdtemp()
    try:
        for parts in (("venv", "bin", "python"), ("venv", "Scripts", "python.exe")):
            tree = os.path.join(root, parts[1])
            exe = os.path.join(tree, "bin", "openEMS")
            os.makedirs(os.path.dirname(exe), exist_ok=True)
            open(exe, "w").close()
            os.chmod(exe, 0o755)
            cand = os.path.join(tree, *parts)
            os.makedirs(os.path.dirname(cand), exist_ok=True)
            open(cand, "w").close()
            os.environ["EMSTUDIO_OPENEMS"] = exe
            try:
                got = solvers.find_openems_python()
            finally:
                os.environ.pop("EMSTUDIO_OPENEMS", None)
            assert got == cand, \
                "venv layout {0} not resolved: got {1}".format("/".join(parts), got)

        # (2b) the FLAT Windows layout — exe at <root>/openEMS.exe with the venv
        # BESIDE it (what the zip install and the managed dir produce). W1 of
        # docs/OPENEMS_WINDOWS_PLAN.md: before 2026-08-23 the resolver assumed a
        # bin/ level and probed one directory too high, so this venv was invisible
        # — and this check could not catch it, because both synthetic trees above
        # include bin/. Deleting the exe-dir probe turns this red (mutation-proved
        # at commit time).
        flat = os.path.join(root, "flat")
        exe = os.path.join(flat, "openEMS")
        os.makedirs(flat, exist_ok=True)
        open(exe, "w").close()
        os.chmod(exe, 0o755)
        cand = os.path.join(flat, "venv", "Scripts", "python.exe")
        os.makedirs(os.path.dirname(cand), exist_ok=True)
        open(cand, "w").close()
        os.environ["EMSTUDIO_OPENEMS"] = exe
        try:
            got = solvers.find_openems_python()
        finally:
            os.environ.pop("EMSTUDIO_OPENEMS", None)
        assert got == cand, \
            "FLAT layout venv beside the exe not resolved: got {0}".format(got)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # the env override always wins and needs no install tree at all
    with tempfile.NamedTemporaryFile(suffix=".exe", delete=False) as fh:
        fake = fh.name
    os.environ["EMSTUDIO_OPENEMS_PYTHON"] = fake
    try:
        assert solvers.find_openems_python() == fake
    finally:
        os.environ.pop("EMSTUDIO_OPENEMS_PYTHON", None)
        os.unlink(fake)


def _openems_gates_skip_without_openems():
    """The four live-FDTD gates SKIP a missing backend; they must not fail.

    Absence of an optional backend is not a defect in EMStudio. These four
    raised SolverError instead, turning every openEMS-less machine's battery
    red — the same correction the nec2c gates got in v0.83.0.
    """
    gates = ("patch_openems", "msl_notch_openems", "patch_auto_openems",
             "patch_stl_openems")
    for name in gates:
        path = os.path.join(_ROOT, "tests", "validation", name + ".py")
        src = open(path, encoding="utf-8").read()
        assert "from emstudio.setup.solvers import find_openems_python" in src, \
            name + " does not probe openEMS through the FreeCAD-free resolver"
        head = src.split("def main():", 1)[1].split("import FreeCAD", 1)[0]
        assert "find_openems_python() is None" in head, \
            name + " probes openEMS only AFTER importing FreeCAD, so it cannot skip"
        assert "return 0" in head, name + " does not return 0 on the skip path"


#: Every nec2++ Windows build EMStudio has published, keyed by the PINNED
#: zip's sha256 — one full row per build. nec2++ has no builder in this repo
#: (it was compiled by hand on the Windows VM on 2026-08-03), so these rows are
#: its provenance: `commit` is from the release notes' provenance table and
#: was confirmed on tmolteno/necpp on 2026-09-25 ("chore: bump version to
#: 2.3.4"); the two sha256s are GitHub's own asset digests (API, 2026-09-25);
#: `exe_sha256` is from the release notes.
#: ⚠ What this can and cannot do: a rebuild changes the pinned zip sha256, so
#: the check below goes red until a NEW ROW is written — tag AND the full
#: upstream commit the binary was compiled from — and the source offer must
#: then name that commit. Nothing offline can prove the commit is the true one
#: (FastHenry's builder FETCHES its pinned commit; nothing fetches this one):
#: copying the previous row's commit into a new row would pass. Read the
#: commit from the build, never from the row above.
_NEC2PP_BUILDS = {
    "2e7af13f5f3552150ba2a1ccdaf6437225c723c44bef0220888cb22c5f68c48c": {
        "tag": "nec2pp-2.3.4-win64",
        "upstream": "tmolteno/necpp",
        "commit": "46f7fbdef6763205637d8f20c6815098e57fe624",
        # documentation: the other two published hashes of this build
        "exe_sha256": "dbac0e6814871a6c8dddcd3ceddbfa71421663b1bb5b809f5a7f44d2cd3de1c4",
        "source_zip_sha256": "462f01b2f2176cfb56600d1a16ec817004706ba5ad41be53935ad1b9f0b66c36",
    },
}


def _nec2pp_offer_bound_to_commit():
    """nec2++'s GPL-2 source offer names the commit its binary was built from.

    Found by follow-up 2's review (2026-09-25): FastHenry's offer filename is
    bound to its builder's pinned commit; nec2++'s was bound to nothing, so a
    rebuild could ship a new binary beside the OLD source zip and every other
    check would pass (same tag, same folder). Now the shipped zip's sha256 must
    have a provenance row (a rebuild forces a new one, commit included), the
    plan's tag must be that row's, and the offer must be exactly
    `nec2pp-source-<first 7 of that commit>.zip`. Its limit is in the comment
    on _NEC2PP_BUILDS.
    """
    import re as _re
    from emstudio.setup import solvers

    plan = solvers.WIN_INSTALL_PLANS.get("nec2")
    assert plan is not None, "the nec2 guided-install plan is gone"
    assert solvers.is_self_hosted(plan), (
        "nec2 is no longer a self-hosted build (%s) — the GPL source offer "
        "is then upstream's to make: retire _NEC2PP_BUILDS and this check "
        "rather than editing them" % plan["url"])
    row = _NEC2PP_BUILDS.get(plan["sha256"])
    last = list(_NEC2PP_BUILDS.values())[-1]
    assert row is not None, (
        "the nec2 plan pins a zip (sha256 %s…) with no provenance row — add one "
        "to _NEC2PP_BUILDS naming its release tag and the FULL upstream commit "
        "it was compiled from, read from the build itself (the last row says "
        "%s: is that really what this binary was built from?)"
        % (plan["sha256"][:12], last["commit"]))
    assert _re.fullmatch(r"[0-9a-f]{40}", row["commit"]), (
        "the nec2++ provenance row needs the FULL 40-hex commit: %r"
        % row["commit"])
    tag = solvers._release_tag(plan["url"])
    assert tag == row["tag"], (
        "the nec2 plan ships tag %r but its provenance row says %r"
        % (tag, row["tag"]))
    want = "nec2pp-source-%s.zip" % row["commit"][:7]
    got = plan["source_offer"].rsplit("/", 1)[1]
    assert got == want, (
        "nec2++ source offer %r does not name the commit the binary was built "
        "from (%s) — expected %r" % (got, row["commit"], want))


def _openems_win_pipeline_pieces():
    """The native-Windows openEMS pieces: DLL healing + the wheel-python probe.

    All three were born from MEASURED failures on the Windows VM
    (2026-08-24): the upstream wheels bundle no DLLs, Python >= 3.8 ignores
    PATH for extension-module deps, and the zip's wheels are cp313/cp314 only
    while FreeCAD bundles 3.11. Each piece is checked as behaviour or exact
    content, not as "the table has an entry".
    """
    import subprocess as _subprocess
    import tempfile as _tempfile

    from emstudio.setup import solvers

    # 1. The .pth line the installer writes must be the executable form
    # (site.py runs lines starting with "import ") and must heal the DLL
    # closure of the exact install root it was written for.
    line = solvers._openems_pth_line(r"C:\fake\openEMS")
    assert line.startswith("import os; "), (
        "not the executable .pth form — site.py would treat it as a path: %r"
        % line)
    assert "add_dll_directory" in line and r"C:\fake\openEMS" in line, line
    assert "\n" not in line, ".pth executable lines must be single lines"

    # 2. Every generated deck carries the nt-guarded DLL wiring BEFORE the
    # CSXCAD import — hand venvs never see the installer's .pth. Source-level
    # check, same pattern as the gate-skip contract above.
    wsrc = open(os.path.join(_ROOT, "emstudio", "solvers", "openems",
                             "writer.py"), encoding="utf-8").read()
    guard = wsrc.find("add_dll_directory")
    imp = wsrc.find('w("from CSXCAD import ContinuousStructure")')
    assert 0 < guard < imp, (
        "the deck's DLL guard is missing or emitted after the CSXCAD import "
        "— a fresh venv on Windows dies 'DLL load failed' (measured)")

    # 3. The wheel-python probe matches on the printed X.Y, not on hope: a
    # fake `py` launcher proves the match and the reject. POSIX-runnable —
    # subprocess + PATH behave the same, which is the point of probing
    # through a subprocess instead of the registry.
    tmp = _tempfile.mkdtemp(prefix="emstudio_pyprobe_")
    made = []
    try:
        if os.name == "nt":
            fake = os.path.join(tmp, "py.bat")
            body = "@echo 3.13\r\n@echo C:\\fake\\py313\\python.exe\r\n"
        else:
            fake = os.path.join(tmp, "py")
            body = "#!/bin/sh\necho 3.13\necho /fake/py313/python\n"
        with open(fake, "w") as fh:
            fh.write(body)
        os.chmod(fake, 0o755)
        made.append(fake)
        real_path = os.environ.get("PATH", "")
        os.environ["PATH"] = tmp
        try:
            got = solvers._find_wheel_python(("3.13", "3.14"))
            assert got is not None and got[1] == "3.13", (
                "probe missed a matching fake launcher: %r" % (got,))
            assert got[0].endswith("python.exe") or got[0].endswith("python"), got
            got = solvers._find_wheel_python(("3.99",))
            assert got is None, (
                "probe accepted a non-matching python: %r" % (got,))
        finally:
            os.environ["PATH"] = real_path
    finally:
        for p in made:
            try:
                os.unlink(p)
            except OSError:
                pass
        try:
            os.rmdir(tmp)
        except OSError:
            pass

    # 4. A plan that promises a python completion must say what it needs —
    # the structural half _win_guided_install_contract cannot know py_env
    # semantics.
    plan = solvers.WIN_INSTALL_PLANS.get("openems")
    assert plan and plan.get("py_env"), "openems plan lost its py_env"
    env = plan["py_env"]
    assert env.get("wheels_dir") and env.get("py_tags"), env
    assert plan.get("sha256", ""), (
        "the openems zip is a GitHub release asset (mutable in place) — "
        "the pin is what makes silent replacement fail loudly")


def _release_tool_contract():
    """tools/release.py: green on a healthy tree, refuses a wrong version,
    and structurally CANNOT commit, tag, push or touch a storefront.

    The behavioral pair runs the real tool in --check mode: against the
    version package.xml carries it must agree end to end (artefact
    read-backs included); against a version nothing carries it must refuse
    non-zero. The structural half greps the tool's SOURCE for the verbs it
    promises never to run — a later edit that adds `git push` to the
    "mechanical half" would turn a verification tool into an outward
    actor, and that is a boundary decision (recorded in the tool's own
    docstring), not a feature request.
    """
    import re as _re
    import shutil as _shutil
    import subprocess as _subprocess

    # The tool is a plain-python CLI, and the check runs under THREE hosts
    # (python3, freecadcmd, the 1.1.x AppImage). sys.executable is FreeCAD
    # itself under freecadcmd, and the AppImage's bundled python cannot run
    # scripts outside its mount — both produce garbage that reads like a
    # refusal. The SYSTEM python is the tool's real runtime; prefer it
    # unconditionally and fall back to sys.executable only when the box has
    # no python on PATH at all.
    py = (_shutil.which("python3") or _shutil.which("python")
          or (sys.executable
              if "python" in os.path.basename(sys.executable) else None))
    assert py, "no python interpreter found for the release-tool subprocess"
    # ...and the AppImage host EXPORTS PYTHONHOME/PYTHONPATH/LD_LIBRARY_PATH
    # pointing into its own mount, which kills any system python it spawns
    # before main() (empty output, nonzero exit — indistinguishable from a
    # refusal). Scrub the interpreter-poisoning variables for the child.
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONHOME", "PYTHONPATH", "LD_LIBRARY_PATH")}

    src_path = os.path.join(_ROOT, "tools", "release.py")
    if not os.path.isfile(src_path):
        # The free export DENIES the release tool on purpose (it orchestrates
        # the PRIVATE repo's ritual — Pro zip, site page, sibling clones), so
        # in the public tree this check's subject is absent BY MANIFEST, not
        # by accident. That is the one legitimate self-skip shape: the skip
        # asserts the reason is deliberate rather than returning quietly.
        _log("       (free tree: tools/release.py is manifest-denied — "
             "the ritual is the private repo's)")
        return
    # ...and in the Pro tree that note is PROVED, not assumed: until
    # 2026-09-25 it was printed while release.py was only left out of the
    # include list, which a future "tools/**" include would have undone.
    # Asked of the exporter's own plan() — the function the export runs.
    sys.path.insert(0, os.path.join(_ROOT, "tools"))
    try:
        import export_free as _ef
        _denied = dict(_ef.plan(_ef._load_manifest(_ef.MANIFEST),
                                _ef._tracked_files())[1])
    finally:
        sys.path.pop(0)
    assert "tools/release.py" in _denied, (
        "tools/release.py is not denied by the free manifest (only left out "
        "of the include list) — the free-tree note above would be false")
    # The contract covers release.py AND every tools/ module it imports
    # (scripts it merely launches as subprocesses are their own contracts).
    # release.py imports tools/site_sample.py (the site-sample stamper),
    # which has its own subprocess.run — an outward verb added there would
    # run under release.py while a release.py-only scan stayed green (review
    # 2026-09-24).
    import ast as _ast
    tools_dir = os.path.dirname(src_path)
    scanned = [src_path]
    for node in _ast.walk(_ast.parse(open(src_path, encoding="utf-8").read())):
        names = ([a.name for a in node.names] if isinstance(node, _ast.Import)
                 else [node.module] if isinstance(node, _ast.ImportFrom)
                 and node.module else [])
        for n in names:
            cand = os.path.join(tools_dir, n.split(".")[0] + ".py")
            if os.path.isfile(cand) and cand not in scanned:
                scanned.append(cand)
    if os.path.isfile(os.path.join(tools_dir, "site_sample.py")):
        assert os.path.join(tools_dir, "site_sample.py") in scanned, (
            "release.py no longer imports tools/site_sample.py by a name this "
            "scan resolves — the outward-verb contract would miss it")
    for path in scanned:
        src = open(path, encoding="utf-8").read()
        for verb in ("git commit", "git push", "git tag", "gumroad",
                     "cloudflare"):
            calls = [m for m in _re.finditer(_re.escape(verb), src, _re.I)
                     if _re.search(r"run\(|subprocess",
                                   src[max(0, m.start()-80):m.start()])]
            assert not calls, (
                "%s appears to EXECUTE %r — the release tool's contract is "
                "verify-and-refuse, never outward"
                % (os.path.basename(path), verb))
        # ...and the LIST form, which the literal-string scan cannot see —
        # run(["git", ...]) is how release.py spells its git calls. An AST
        # walk, not a regex: a regex needing the verb right after "git"
        # missed ["git", "-C", dir, "push"] (review 2026-09-24).
        for node in _ast.walk(_ast.parse(src)):
            if isinstance(node, (_ast.List, _ast.Tuple)) and node.elts \
                    and isinstance(node.elts[0], _ast.Constant) \
                    and node.elts[0].value == "git":
                verbs = [e.value for e in node.elts[1:]
                         if isinstance(e, _ast.Constant)
                         and e.value in ("commit", "push", "tag")]
                assert not verbs, (
                    "%s builds a `git %s` argv (line %d) — the release tool's "
                    "contract is verify-and-refuse, never outward"
                    % (os.path.basename(path), verbs[0], node.lineno))
    print("       (outward-verb scan: %s)"
          % ", ".join(os.path.basename(p) for p in scanned))

    with open(os.path.join(_ROOT, "package.xml"), encoding="utf-8") as fh:
        current = _re.search(r"<version>([0-9.]+)</version>", fh.read()).group(1)
    ok = _subprocess.run([py, src_path, "--check",
                          "--version", current],
                         capture_output=True, text=True, timeout=300,
                         cwd=_ROOT, env=env)
    assert ok.returncode == 0, (
        "release --check refused the CURRENT version %s:\nstdout: %s\n"
        "stderr: %s" % (current, ok.stdout[-300:], ok.stderr[-300:]))
    bad = _subprocess.run([py, src_path, "--check",
                           "--version", "9.9.9"],
                          capture_output=True, text=True, timeout=300,
                          cwd=_ROOT, env=env)
    assert bad.returncode != 0, "release --check accepted a version no surface carries"
    assert "9.9.9" in bad.stdout, "the refusal does not name the version"


def _installer_build_plans():
    """Guided-build recipes are well-formed and never touch sudo."""
    from emstudio.setup import solvers

    source_built = [k for k, b in solvers.BACKENDS.items() if b.source_build]
    assert source_built, "no source-built backends registered"
    for key in source_built:
        plan = solvers.BUILD_PLANS.get(key)
        assert plan, "source-built backend '{0}' has no BUILD_PLANS recipe".format(key)
        assert plan.get("estimate") and plan.get("prefix"), key
        assert plan["steps"], "empty build steps for " + key
        for desc, cmd in plan["steps"]:
            assert desc and isinstance(cmd, list) and cmd, (key, desc)
            joined = " ".join(cmd)
            assert "sudo" not in joined, "build step must not use sudo: " + joined
    # non-source backends must have no recipe; build_plan() filters them
    assert solvers.build_plan("nec2") is None
    if os.name != "nt":
        assert solvers.build_plan(source_built[0]) is not None


def _elmer3d_backend_headless():
    """The 3-D WhitneyAV backend imports headless and writes .geo + .sif."""
    import tempfile

    from emstudio.meshing import gmsh_3d
    from emstudio.solvers.elmer import runner3d, writer3d  # noqa: F401

    bodies = [
        {"name": "coil",
         "shape": {"kind": "tube", "center": (0.0, 0.0), "r_in": 0.045,
                   "r_out": 0.055, "z0": -0.1, "z1": 0.1},
         "mu_r": 1.0, "lc": 0.005,
         "coil": {"amp_turns": -100.0, "normal": (0.0, 0.0, 1.0)}}]
    geo = os.path.join(tempfile.gettempdir(), "emstudio_smoke_3d.geo")
    gmsh_3d.write_geo_3d(bodies, geo,
                         air={"kind": "cylinder", "r": 0.5, "z0": -0.5,
                              "z1": 0.5}, lc_air=0.08)
    with open(geo, "r", encoding="utf-8") as fh:
        text = fh.read()
    assert "BooleanFragments" in text, "3-D .geo missing conformal fragments"
    assert 'Physical Volume("coil"' in text and 'Physical Volume("air", 1)' in text
    assert 'Physical Surface("outer"' in text, "3-D .geo missing outer skin"
    assert "Mesh.MeshSizeExtendFromBoundary = 0" in text, "size tiering off"
    sif = os.path.join(tempfile.gettempdir(), "emstudio_smoke_3d.sif")
    writer3d.write_sif3d({"bodies": bodies}, sif, {"air": 1, "coil": 2},
                         {"outer": 3})
    with open(sif, "r", encoding="utf-8") as fh:
        deck = fh.read()
    assert '"MagnetoDynamics" "WhitneyAVSolver"' in deck
    assert "Linear System Preconditioning = none" in deck, "ungauged AV needs Krylov"
    assert "Desired Coil Current = Real -100" in deck
    for p in (geo, sif):
        try:
            os.remove(p)
        except OSError:
            pass


def _elmer_backend_headless():
    """The magnetics backend imports without FreeCAD/Qt and writes a .geo."""
    import tempfile

    from emstudio.meshing import gmsh_axi
    from emstudio.post import magnetics  # noqa: F401
    from emstudio.solvers.elmer import parser, runner, sweep, writer  # noqa: F401

    regions = [{"name": "billet", "r0": 0.0, "r1": 10.0, "z0": -20.0, "z1": 20.0,
                "lc": 2.0}]
    path = os.path.join(tempfile.gettempdir(), "emstudio_smoke_axi.geo")
    gmsh_axi.write_geo(regions, path)
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    assert 'Physical Surface("billet", 1)' in text, ".geo missing body group"
    assert 'Physical Curve("router"' in text, ".geo missing boundary group"
    try:
        os.remove(path)
    except OSError:
        pass

    # Palace backend imports headless + writes a valid box .geo / config
    from emstudio.meshing import gmsh_box
    from emstudio.post import eigenmodes  # noqa: F401
    from emstudio.solvers.palace import parser as pparser  # noqa: F401
    from emstudio.solvers.palace import runner, writer  # noqa: F401

    box_geo = os.path.join(tempfile.gettempdir(), "emstudio_smoke_box.geo")
    gmsh_box.write_geo((40.0, 20.0, 60.0), box_geo)
    with open(box_geo, "r", encoding="utf-8") as fh:
        btext = fh.read()
    assert 'Physical Volume("interior", 1)' in btext, "box .geo missing volume group"
    assert 'Physical Surface("pec_walls", 2)' in btext, "box .geo missing wall group"
    cfg = writer.build_eigenmode_config("cavity.msh", n_modes=6, target_ghz=4.0)
    assert cfg["Model"]["L0"] == 1e-3, "Palace L0 must be 1e-3 for a mm mesh"
    assert cfg["Boundaries"]["PEC"]["Attributes"] == [2], "PEC must be attribute 2"
    # adaptive mesh refinement (AMR) is OPT-IN: default off = NO Model.Refinement
    # key (byte-identical to the pre-AMR writer); on = a Model-level Refinement
    # block with Nonconformal true (mandatory for gmsh tets).
    assert "Refinement" not in cfg["Model"], \
        "default eigenmode config must NOT carry Model.Refinement (no regression)"
    cfg_amr = writer.build_eigenmode_config("cavity.msh", n_modes=6, target_ghz=4.0,
                                            mesh_refinement=2, refinement_tol=0.01)
    ref = cfg_amr["Model"].get("Refinement")
    assert ref and ref["MaxIts"] == 2 and ref["Nonconformal"] is True \
        and ref["Tol"] == 0.01 and ref["UpdateFraction"] == 0.7, \
        "AMR on must emit Model.Refinement with MaxIts + Nonconformal true"
    assert "Refinement" not in writer.build_driven_config("wg.msh", 8.0, 12.0, 0.5)["Model"], \
        "default driven config must NOT carry Model.Refinement (no regression)"
    assert "Refinement" in writer.build_driven_config(
        "wg.msh", 8.0, 12.0, 0.5, mesh_refinement=1)["Model"], \
        "driven AMR on must emit Model.Refinement (AMR works for driven too)"
    try:
        os.remove(box_geo)
    except OSError:
        pass

    # Palace driven (waveguide) writer/mesher: 4 physical groups, WavePort config
    wg_geo = os.path.join(tempfile.gettempdir(), "emstudio_smoke_wg.geo")
    gmsh_box.write_geo_waveguide((22.86, 10.16, 30.0), wg_geo, axis=2)
    with open(wg_geo, "r", encoding="utf-8") as fh:
        wtext = fh.read()
    for grp in ('Physical Surface("port1", 2)', 'Physical Surface("port2", 3)',
                'Physical Surface("walls", 4)'):
        assert grp in wtext, "waveguide .geo missing " + grp
    dcfg = writer.build_driven_config("wg.msh", 8.0, 12.0, 0.5)
    assert dcfg["Problem"]["Type"] == "Driven"
    wp = dcfg["Boundaries"]["WavePort"]
    assert wp[0]["Excitation"] == 1 and "Excitation" not in wp[1], \
        "driven: port 1 excited, port 2 passive"
    # adaptive fast frequency sweep is OPT-IN: default off = flat direct sweep,
    # on = a Samples grid + AdaptiveTol (Palace interpolates the dense band).
    assert "Samples" not in dcfg["Solver"]["Driven"], \
        "default driven sweep must be the flat direct block (no regression)"
    dfast = writer.build_driven_config("wg.msh", 8.0, 12.0, 0.1, fast_sweep=True)
    dsw = dfast["Solver"]["Driven"]
    assert "Samples" in dsw and "MinFreq" not in dsw and dsw["AdaptiveTol"] == 1e-3 \
        and dsw["Samples"][0]["Type"] == "Linear", "fast sweep must emit Samples+AdaptiveTol"
    try:
        os.remove(wg_geo)
    except OSError:
        pass

    # Palace coax (lumped-port) mesher/writer: annulus .geo with 4 physical
    # groups, LumpedPort config (driven "+R" port + passive port)
    from emstudio.meshing import gmsh_coax

    coax_geo = os.path.join(tempfile.gettempdir(), "emstudio_smoke_coax.geo")
    gmsh_coax.write_geo_coax(0.5, 1.15, 20.0, coax_geo)
    with open(coax_geo, "r", encoding="utf-8") as fh:
        ctext = fh.read()
    for name in ('"dielectric"', '"pec"', '"port1"', '"port2"'):
        assert name in ctext, "coax .geo missing physical group " + name
    assert "Abs( Boundary" in ctext, "coax .geo lost the Abs() wall selection"
    ccfg = writer.build_lumped_coax_config("coax.msh", 2.0, 6.0, 1.0, 0.5, 1.15)
    assert ccfg["Problem"]["Type"] == "Driven", "coax config not Driven"
    lp = ccfg["Boundaries"]["LumpedPort"]
    assert lp[0]["Excitation"] == lp[0]["Index"] and "Excitation" not in lp[1], \
        "coax: port 1 driven (Excitation==Index), port 2 passive"
    assert lp[0]["Direction"] == "+R", "coax lumped port must be radial (+R)"
    assert "Samples" not in ccfg["Solver"]["Driven"], "coax default sweep must be flat"
    ccfg_fast = writer.build_lumped_coax_config("coax.msh", 2.0, 6.0, 0.1, 0.5, 1.15,
                                                fast_sweep=True)
    assert "Samples" in ccfg_fast["Solver"]["Driven"], "coax fast sweep must emit Samples"
    assert abs(writer.coax_z0(0.5, 1.15, 1.0) - 49.94) < 0.1, "coax Z0 formula drift"
    try:
        os.remove(coax_geo)
    except OSError:
        pass

    # Palace general-3D BREP mesher: tags any imported solid's interior=1 and
    # its whole boundary=2 (PEC), so build_eigenmode_config is reused unchanged.
    from emstudio.meshing import gmsh_brep

    dummy_brep = os.path.join(tempfile.gettempdir(), "emstudio_smoke_dummy.brep")
    open(dummy_brep, "w").close()  # write_geo_brep only needs the path to exist
    brep_geo = os.path.join(tempfile.gettempdir(), "emstudio_smoke_brep.geo")
    gmsh_brep.write_geo_brep(dummy_brep, brep_geo, elem_mm=4.0)
    with open(brep_geo, "r", encoding="utf-8") as fh:
        btext = fh.read()
    assert "Merge" in btext, "BREP .geo missing Merge"
    assert 'Physical Volume ("interior", 1)' in btext, "BREP .geo missing interior=1"
    assert 'Physical Surface("pec_walls", 2)' in btext, "BREP .geo missing pec_walls=2"
    assert "Abs(Boundary" in btext, "BREP .geo lost the Abs(Boundary) wall selection"
    # general-BREP DRIVEN mesher: same solid tagged with TWO ports + PEC walls
    # (reuses the box waveguide's attr numbers so the driven config is unchanged)
    drv_geo = os.path.join(tempfile.gettempdir(), "emstudio_smoke_brepdrv.geo")
    gmsh_brep.write_geo_brep_driven(dummy_brep, drv_geo, axis=2,
                                    bbox_mm=(0, 0, 0, 20.0, 10.0, 40.0), elem_mm=4.0)
    with open(drv_geo, "r", encoding="utf-8") as fh:
        dtext = fh.read()
    assert 'Physical Surface("port1", 2)' in dtext, "BREP-driven .geo missing port1=2"
    assert 'Physical Surface("port2", 3)' in dtext, "BREP-driven .geo missing port2=3"
    assert 'Physical Surface("walls", 4)' in dtext, "BREP-driven .geo missing walls=4"
    assert "walls() -= port1();" in dtext and "Abs( Boundary" in dtext, \
        "BREP-driven .geo must subtract ports from Abs(Boundary) walls"
    for _p in (dummy_brep, brep_geo, drv_geo):
        try:
            os.remove(_p)
        except OSError:
            pass

    # Quasi-static frequency-validity guard: silent when electrically small,
    # warns (never blocks) when the structure is >= lambda/10.
    from emstudio.solvers import validity

    assert validity.electrical_size_warning(100e3, 0.10) is None, \
        "guard must stay silent for a 10 cm coil at 100 kHz (quasi-static)"
    _w = validity.electrical_size_warning(40e9, 0.10)
    assert _w and "quasi-static" in _w, \
        "guard must warn for a 10 cm structure at 40 GHz"
    assert abs(validity.axi_model_max_dim_m(
        {"bodies": [{"r0": 0.0, "r1": 50.0, "z0": -20.0, "z1": 20.0}]}) - 0.10) < 1e-9, \
        "axi max-dim must be the 100 mm diameter"

    # electrically-small (VLF/LF) antenna analytics: short-monopole Rr formula
    import math as _math

    from emstudio.antenna import small_antenna as _sa

    _lam = 299792458.0 / 30e6
    _m = _sa.short_monopole(_lam * 0.1, 30e6)
    assert abs(_m["radiation_resistance_ohm"] - 40 * _math.pi ** 2 * 0.01) < 1e-9, \
        "short-monopole Rr formula drift"

    # element-family recommender (Element Designer E2): deterministic rules,
    # Qt-free — 24 kHz must route to the small-antenna family
    from emstudio.antenna import element_picker as _ep

    _rec = _ep.recommend_element({"f0_hz": 24e3})
    assert _rec["candidates"][0]["family"] == "small_antenna", \
        "24 kHz must route to the small-antenna family"


def _nec2_ground_cards():
    """NEC2 ground writer: free space byte-identical; ground/base-feed opt-in works."""
    from emstudio.solvers.nec2 import writer

    class _S:  # minimal stand-in for the SolverNEC2 object
        def __init__(self, **kw):
            self.__dict__.update(kw)

    # default / free space -> GE 0, no GN, inactive (byte-identical to pre-ground)
    ge, gn, active = writer._ground_cards(_S(GroundType="None (free space)"))
    assert ge == "GE 0" and gn is None and active is False, "free-space ground drift"
    # a free-space (vertical, off-ground) wire keeps the CENTER feed
    w = {"nseg": 11, "p1": (0, 0, 1.0), "p2": (0, 0, -1.0)}
    assert writer._feed_segment(w, False) == 6, "free-space feed must be centered"
    # perfect ground -> GE 1 / GN 1
    ge, gn, active = writer._ground_cards(_S(GroundType="Perfect (PEC image)"))
    assert ge == "GE 1" and gn == "GN 1" and active, "perfect ground cards wrong"
    # finite ground -> GE 1 / GN 2 with eps,sigma
    ge, gn, active = writer._ground_cards(
        _S(GroundType="Finite (Sommerfeld)", GroundEpsilonR=13.0,
           GroundConductivity=0.005))
    assert ge == "GE 1" and gn.startswith("GN 2,0,0,0,13,0.005") and active, \
        "finite ground GN card wrong: {0}".format(gn)
    # a grounded monopole (base at z=0) is fed at its BASE segment
    mono = {"nseg": 21, "p1": (0, 0, 0.0), "p2": (0, 0, 300.0)}
    assert writer._feed_segment(mono, True) == 1, "grounded monopole must feed at base"


def _cosite_engine():
    """Co-site interference engine: IMD products + intercept-point level (Qt-free)."""
    from emstudio.cosite import interference as ci

    prods = ci.intermod_products([150e6, 151e6], max_order=3)
    lo = [p for p in prods if abs(p["freq_hz"] - 149e6) < 1.0]
    assert lo and lo[0]["order"] == 3, "two-tone 2f1-f2 (149 MHz) product missing"
    # classic: two -10 dBm tones, IP3 +30 -> IMD3 -90 dBm
    assert abs(ci.imd_level_dbm(lo[0], [-10.0, -10.0], 30.0) - (-90.0)) < 1e-9, \
        "IMD3 intercept-point level drift"
    site = [ci.Radio("A", tx_freq_hz=150e6, tx_power_dbm=40.0),
            ci.Radio("B", tx_freq_hz=151e6, tx_power_dbm=40.0),
            ci.Radio("C", rx_freq_hz=149e6, rx_bw_hz=25e3, rx_sens_dbm=-110.0,
                     rx_blocking_dbm=20.0)]
    rep = ci.analyze_site(site, isolation_db=30.0, junction_ip3_dbm=20.0)
    assert any(abs(h["freq_hz"] - 149e6) < 1e3 for h in rep["imd"]), \
        "analyze_site missed the 2f1-f2 IMD hit on the victim receiver"
    # the frequency-plan optimizer clears the (frequency-fixable) IMD hit
    opt = ci.optimize_frequency_plan(site, tunable=[0, 1],
                                     candidates=[150e6, 155e6, 160e6],
                                     isolation_db=30.0, junction_ip3_dbm=20.0)
    assert opt["cost"] < ci.plan_cost(rep), "optimizer did not improve the plan"


def _propagation_engine():
    """Point-to-point propagation models (Qt-free): FSPL + knife-edge + plane-earth."""
    from emstudio.coverage import propagation as pr

    assert abs(pr.free_space_path_loss_db(1000.0, 300e6) - 81.98) < 0.05, "FSPL drift"
    assert abs(pr.knife_edge_loss_db(0.0) - 6.02) < 0.1, "knife-edge J(0) drift"
    assert pr.knife_edge_loss_db(-1.0) == 0.0, "clear path must be 0 dB"
    # plane-earth d^4: doubling the range adds 12 dB
    a = pr.plane_earth_loss_db(1000.0, 10.0, 10.0)
    b = pr.plane_earth_loss_db(2000.0, 10.0, 10.0)
    assert abs((b - a) - 12.041) < 1e-2, "plane-earth d^4 law drift"
    assert abs(pr.field_strength_dbuv_m(1000.0, 1000.0) - 104.77) < 0.1, \
        "field-strength relation drift"
    res = pr.terrain_profile_loss([(0.0, 0.0), (1000.0, 50.0), (2000.0, 0.0)],
                                  ht_m=20.0, hr_m=20.0, freq_hz=300e6)
    assert res["edge_index"] == 1 and res["diffraction_db"] > 15.0, \
        "terrain single-edge diffraction drift"
    # multi-edge diffraction (Deygout recursive + Epstein-Peterson) vs NTIA TR-26-580
    _F15 = 299792458.0 / 0.2  # lambda 0.2 m = 1500 MHz
    _p2 = [(0.0, 0.0), (1600.0, 240.0), (4000.0, 200.0), (5600.0, 0.0)]
    assert abs(pr.deygout_multiedge_loss_db(_p2, 0, 0, _F15) - 73.292) < 0.1, \
        "Deygout multi-edge drift (NTIA Case 23)"
    assert abs(pr.epstein_peterson_loss_db(_p2, 0, 0, _F15) - 70.517) < 0.2, \
        "Epstein-Peterson multi-edge drift (NTIA Case 23)"
    _p1 = [(0.0, 0.0), (1600.0, 240.0), (5600.0, 0.0)]
    assert abs(pr.deygout_multiedge_loss_db(_p1, 0, 0, _F15)
               - pr.terrain_profile_loss(_p1, 0, 0, _F15)["diffraction_db"]) < 1e-9, \
        "multi-edge single obstacle must equal the shipped single-edge loss"
    assert abs(pr.bullington_loss_db(_p2, 0, 0, _F15) - 43.168) < 0.1, \
        "Bullington equivalent-edge drift (NTIA Case 23)"
    # empirical Okumura-Hata / COST-231 (verified example + clutter ordering)
    from emstudio.coverage import empirical as emp

    assert abs(emp.okumura_hata_loss_db(4000.0, 900e6, 100.0, 2.0) - 137.048) < 0.05, \
        "Okumura-Hata verified-example drift"
    _lu = emp.okumura_hata_loss_db(5000.0, 900e6, 30.0, 1.5, "urban")
    _ls = emp.okumura_hata_loss_db(5000.0, 900e6, 30.0, 1.5, "suburban")
    _lo = emp.okumura_hata_loss_db(5000.0, 900e6, 30.0, 1.5, "open")
    assert _lu > _ls > _lo, "Hata clutter ordering broken"
    assert abs(emp.cost231_hata_loss_db(1000.0, 1.8e9, 30.0, 1.5, metropolitan=True)
               - 139.197) < 0.02, "COST-231-Hata drift"
    # §2 Cable Designer coax engine: RG-58 anchors (Belden 8262)
    from emstudio.wire import coax as _cx

    assert abs(_cx.coax_z0_ohm(0.418e-3, 1.4605e-3, 2.25) - 50.0) < 0.15, \
        "coax RG-58 Z0 drift"
    assert abs(_cx.velocity_factor(2.25) - 2.0 / 3.0) < 1e-9, "coax VF drift"
    assert abs(_cx.capacitance_f_m(0.418e-3, 1.4605e-3, 2.25) * 1e12 - 101.0) < 2.0, \
        "coax capacitance drift"
    # §2 phase A UI slice: RG presets + single-wire (ops=[]) litz reuse
    assert any(k.startswith("RG-58") for k in _cx.PRESETS) \
        and any(k.startswith("RG-142") for k in _cx.PRESETS), "coax PRESETS missing"
    _p58 = [_cx.PRESETS[k] for k in _cx.PRESETS if k.startswith("RG-58")][0]
    assert abs(_cx.analyze(_p58["a_m"], _p58["b_m"], _p58["eps_r"],
                           _p58["tan_delta"])["z0_ohm"] - 50.0) < 0.15, \
        "RG-58 preset Z0 drift"
    from emstudio.wire import litz as _lz
    from emstudio.wire import units as _un

    _w = _lz.LitzConstruction(strand_diameter_m=_un.awg_to_m(10), ops=[])
    assert abs(_w.rdc_per_meter() * 1e3 - 3.277) < 0.02, "solid AWG-10 Rdc drift"
    assert abs(_w.ac_factor(1e6)
               - _lz.round_wire_ac_factor(1e6, _w.strand_radius_m)) < 1e-12, \
        "single-wire Rac/Rdc must equal the exact Kelvin solution"
    # §2 phase B: twisted pair — Cat6 primary anchor + the degrees control
    from emstudio.wire import twisted_pair as _tp

    assert abs(_tp.z0_diff_ohm(1.029e-3, 0.573e-3, 1.0 / 0.70 ** 2)
               - 99.90) < 0.6, "Cat6 twisted-pair Z0 drift"
    _th = _tp.twist_angle_deg(100.0, 0.8e-3)
    _zd = _tp.z0_diff_ohm(0.8e-3, 0.5e-3, _tp.eps_effective(4.0, _th, "film"))
    assert abs(_zd - 89.03) < 0.05 and abs(_zd - 94.90) > 1.0, \
        "twisted-pair theta must be DEGREES (89.03), not the radians bug (94.90)"
    # §2 phase C: bundle packing — the exact 7-hex anchor
    from emstudio.wire import bundle as _bn

    _pl, _re = _bn.pack_and_center([1.0] * 7)
    assert abs(_re - 3.0) < 1e-6, "7-hex packing drift"
    assert all(
        (( _pl[i][0] - _pl[j][0]) ** 2 + (_pl[i][1] - _pl[j][1]) ** 2) ** 0.5
        >= _pl[i][2] + _pl[j][2] - 1e-8
        for i in range(7) for j in range(i + 1, 7)), "bundle members overlap"
    # §2 phase C cont.: coupling — Paul ribbon L anchor + crosstalk MNE
    from emstudio.wire import coupling as _cp

    _MIL = 25.4e-6
    _L = _cp.widesep_l_matrix([(0.0, 0.0), (50 * _MIL, 0.0), (100 * _MIL, 0.0)],
                              [7.5 * _MIL] * 3)
    assert abs(_L[0][0] * 1e6 - 0.75885) < 5e-4, "coupling wide-sep L drift"
    _xt = _cp.crosstalk_weak(0.5077e-6, 18.716e-12, 2.0)
    assert abs(_xt["mne_s"] - 5.5449e-9) / 5.5449e-9 < 0.005, \
        "Paul crosstalk MNE drift"
    # §2 extras: insulated-bundle C via MoM reproduces Paul problem 5.15
    from emstudio.wire import electrostatics as _es

    _ct = _es.bundle_c_mom([(0.0, 0.0), (50 * _MIL, 0.0), (100 * _MIL, 0.0)],
                           [7.5 * _MIL] * 3, er=3.5, wall=10 * _MIL, ref=1)
    assert abs(_ct["c_tl"][0][0] * 1e12 - 24.98) < 0.01 \
        and abs(_ct["c_tl"][0][1] * 1e12 + 6.266) < 0.01, \
        "insulated-bundle MoM C drift (Paul 5.15 24.98/-6.266 pF/m)"
    # §2 extras: diff-pair mixed-mode — oracle closed form + eq 4-3 parity
    from emstudio.wire import mixed_mode as _mmx

    _L4 = _cp.widesep_l_matrix(
        [(0.0, 0.0), (0.0, 10e-3), (2e-3, 10e-3),
         (20e-3, 10e-3), (22e-3, 10e-3)], [0.5e-3] * 5)
    _dq = _mmx.diff_pair_coupling(_L4, _cp.c_matrix_from_l(_L4))
    assert abs(_dq["mdd"] + 2.010067171e-9) / 2.010067171e-9 < 1e-6, \
        "diff-pair Mdd drift (full-MTL oracle closed form)"
    assert _mmx.xi_twp(226) == 0 and _mmx.xi_twp(225) == 1 \
        and _mmx.xi_swp(226) == 226, "eq 4-3/4-6 twist parity algebra broken"
    # §2 thermal slice: IEC 60287-2-1 T1 worked example (full precision —
    # the printed 0.816 is a truncation) + IEC 60949 adiabatic J0
    from emstudio.wire import thermal as _th

    assert abs(_th.layer_t_k_m_w(1.0 / 0.182, 33.7e-3, 26.02e-3)
               - 0.8166061944818844) < 1e-9, "IEC 60287-2-1 T1 drift"
    assert abs(_th.adiabatic_current_a(1.0, 1.0, 90.0, 250.0, "Cu")
               - 143.08) < 0.05 \
        and abs(_th.k_factor(90.0, 250.0, "Cu") - 143.0) < 0.5, \
        "IEC 60949 adiabatic constants drift"
    # §6-D P.1546-6: the vendored WP3K reference engine imports headlessly
    # (lazy matplotlib) and the wrapper computes + enforces validity
    from emstudio.coverage import p1546 as _p15

    _e, _l = _p15.field_strength_dbuv_m(600.0, 50.0, 75.0, 10.0, 50.0)
    assert 0.0 < _e < 120.0 and _l > 50.0, "P.1546 wrapper spot value insane"
    try:
        _p15.field_strength_dbuv_m(10.0, 50.0, 75.0, 10.0, 50.0)
        raise AssertionError("P.1546 wrapper must reject 10 MHz (no "
                             "extrapolation)")
    except ValueError:
        pass
    # §6-D P.1812-6: the vendored engine imports WITHOUT the ITU digital maps
    # (lazy load) and the delta-Bullington wrapper computes + guards validity
    from emstudio.coverage import p1812 as _p18

    _db = _p18.delta_bullington_intermediates(
        [0.0, 5.0, 10.0], [0.0, 120.0, 0.0], 0.0, 4, 10.0, 10.0, 0.6)
    assert _db["ld50_db"] > 0.0 and _db["lbulla"] > 0.0, \
        "delta-Bullington spot value insane"
    try:
        _p18.check_validity(10.0, 50.0, 100.0)
        raise AssertionError("P.1812 wrapper must reject 10 MHz")
    except ValueError:
        pass
    # legal notices: DISCLAIMER.md ships, and generated artifacts carry the
    # disclaimer (spec/BOM exports + PDF report footer)
    from emstudio import legal as _lg

    _root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert os.path.isfile(os.path.join(_root, "DISCLAIMER.md")), \
        "DISCLAIMER.md missing"
    assert "verify" in _lg.SHORT_DISCLAIMER and "WARRANT" in \
        _lg.SHORT_DISCLAIMER.upper(), "short disclaimer text malformed"
    assert "DISCLAIMER" in _lz.LitzConstruction(
        strand_diameter_m=_un.awg_to_m(10), ops=[]).spec_markdown(), \
        "wire spec export lost the disclaimer footer"
    from emstudio.report import pdf_report as _pr

    assert _lg.SHORT_DISCLAIMER in _pr.FOOTER, "PDF footer lost the disclaimer"


def _coverage_engine():
    """Coverage §6-B engine (Qt-free): geodesy + .hgt round-trip + heatmap + KML."""
    import math as _math
    import tempfile

    import numpy as np

    from emstudio.coverage import geodesy as geo
    from emstudio.coverage import groundwave as gw
    from emstudio.coverage import heatmap, kml, terrain
    from emstudio.coverage import propagation as pr

    # geodesy: 1 deg of longitude at the equator, bearing due east
    assert abs(geo.haversine_m(0, 0, 0, 1) - 111195.0) < 400.0, "haversine drift"
    assert abs(geo.initial_bearing_deg(0, 0, 0, 1) - 90.0) < 1e-6, "bearing drift"

    # .hgt round-trip: a small tile with a central bump, bilinear at the peak
    size = 61
    step = 1.0 / (size - 1)
    arr = np.zeros((size, size), dtype=">i2")
    arr[size // 2, size // 2] = 100  # peak at tile centre (lat 0.5, lon 0.5)
    path = os.path.join(tempfile.gettempdir(), "emstudio_smoke_N00E000.hgt")
    # name encodes the SW corner; write then read back through the engine
    hgt = os.path.join(tempfile.gettempdir(), "N00E000.hgt")
    arr.tofile(hgt)
    tile = terrain.read_hgt(hgt)
    assert tile.data.shape == (size, size), "hgt shape wrong"
    assert abs(tile.lat_max - 1.0) < 1e-9 and abs(tile.lon_min) < 1e-9, "hgt corner wrong"
    assert tile.elevation(0.5, 0.5) > 50.0, "hgt bilinear lost the central peak"
    assert _math.isnan(tile.elevation(9.0, 9.0)), "hgt out-of-tile must be NaN"
    for _p in (path, hgt):
        try:
            os.remove(_p)
        except OSError:
            pass

    # heatmap: a cleared omni link degenerates EXACTLY to EIRP - FSPL
    cov = heatmap.coverage_grid(40.0, -100.0, 200.0, 300e6, tx_power_dbm=50.0,
                                dem=None, radius_m=20000.0, n=21, peak_gain_dbi=0.0,
                                rx_height_m=200.0, k_factor=1e12)
    ci = 10
    d = geo.haversine_m(40.0, -100.0, cov.lats[ci], cov.lons[-1])
    exp = 50.0 - pr.free_space_path_loss_db(d, 300e6)
    assert abs(cov.prx_dbm[ci, -1] - exp) < 0.05, \
        "heatmap cleared-omni cell != EIRP - FSPL ({0} vs {1})".format(
            cov.prx_dbm[ci, -1], exp)

    # LF/MF ground-wave (ITU-R P.368): the ITU Handbook worked example
    p_gw, _ = gw.numerical_distance(20e3, 2e6, 15.0, 5e-5)
    assert abs(p_gw - 26.0) < 1.5, "ground-wave numerical distance drift: {0}".format(p_gw)
    assert abs(gw.attenuation_factor(p_gw) - 0.0226) < 0.003, "ground-wave |A| drift"
    assert abs(gw.field_strength_dbuv_m(1000.0, 1e6, 70.0, 5.0) - 109.54) < 1.0, \
        "P.368 300 mV/m-at-1-km reference drift"
    # Millington reciprocity (land<->sea swap gives the same field)
    _ls = gw.millington_field_dbuv_m([(50e3, 5.0, 1e-3), (50e3, 70.0, 5.0)], 1e6)
    _sl = gw.millington_field_dbuv_m([(50e3, 70.0, 5.0), (50e3, 5.0, 1e-3)], 1e6)
    assert abs(_ls - _sl) < 1e-6, "Millington reciprocity broken"

    # vendored ITU-R P.452-18 / P.2001-6 reference engines: must import
    # WITHOUT the ITU digital maps (they are never bundled), enforce their
    # validity ranges, and the map installer must know where maps live.
    # (Full official-set replays live in tests/validation/{p452,p2001}.py.)
    from emstudio.coverage import itu_maps as _im
    from emstudio.coverage import p2001 as _p2001w
    from emstudio.coverage import p452 as _p452w
    from emstudio.vendor.py2001 import P2001 as _P2001  # noqa: F401
    from emstudio.vendor.py452 import P452 as _P452  # noqa: F401

    assert _im.maps_dir(), "itu_maps.maps_dir() empty"
    assert "install_p452_maps" in _im.missing_message("P452"), \
        "P452 missing-maps message lost its install instructions"
    for _bad in (lambda: _p452w.check_validity(60.0, 20.0),
                 lambda: _p452w.check_validity(1.0, 80.0),
                 lambda: _p2001w.check_validity(60.0, 50.0, 100.0),
                 lambda: _p2001w.check_validity(1.0, 0.0, 100.0)):
        try:
            _bad()
            raise AssertionError("P.452/P.2001 validity must be enforced")
        except ValueError:
            pass

    # P.368-10 spherical earth (the LFMF port): the same 1-km CMF reference,
    # far more loss than flat earth at 1000 km, and the <10 kHz hard-stop.
    # scipy-less FreeCAD bundles skip this block (the spherical engine needs
    # scipy.special; requirements.txt says so, and the workbench + flat model
    # keep working without it) — full numerics live in tests/validation/lfmf.py.
    from emstudio.coverage import lfmf as _lfmf
    if _lfmf.HAVE_SCIPY:
        _e1 = gw.spherical_field_strength_dbuv_m(1000.0, 1e4, 70.0, 5.0)
        assert abs(_e1 - 109.54) < 0.1, \
            "P.368-10 1-km CMF reference drift: {0}".format(_e1)
        _ef = gw.field_strength_dbuv_m(1000e3, 1e6, 13.0, 5e-3)
        _es = gw.spherical_field_strength_dbuv_m(1000e3, 1e6, 13.0, 5e-3)
        assert _es < _ef - 30.0, \
            "spherical earth must out-attenuate flat at 1000 km"
        try:
            gw.spherical_field_strength_dbuv_m(100e3, 9e3, 70.0, 5.0)
            raise AssertionError("<10 kHz must hard-stop (P.684 band)")
        except ValueError:
            pass

    # multi-station D/U: incoherent power-sum combine (+3.0103 dB) + the two-gate
    # classify + the source-tagged protection-ratio library (§6 phase C cont.)
    from emstudio.coverage import multistation as ms

    _e60 = np.array([[60.0]])
    assert abs(ms.combine_fields_dbuv_m([_e60, _e60])[0, 0] - 63.0103) < 1e-3, \
        "D/U field power-sum combine drift (two equal fields must add 10log10(2))"
    _cls, _du = ms.classify(np.array([[50.0]]), np.array([[38.0]]), 41.0, 15.27)
    assert _cls[0, 0] == ms.INTERFERENCE_LIMITED and abs(_du[0, 0] - 12.0) < 1e-9, \
        "two-gate D/U classify drift"
    assert ms.PROTECTION_RATIOS["FM co-channel (FCC 73.215)"][0] == 20.0 \
        and ms.PROTECTION_RATIOS["AM/MF co-channel (FCC / ITU Region 2)"][0] == 26.0, \
        "protection-ratio reference library drift"

    # KML GroundOverlay xml is well-formed (N>S, E>W, href, placemark)
    import xml.etree.ElementTree as ET

    xml = kml.kml_groundoverlay_xml(1.0, 0.0, 2.0, 0.5, "coverage.png",
                                    tx_lat=0.5, tx_lon=1.0)
    root = ET.fromstring(xml)
    ns = "{http://www.opengis.net/kml/2.2}"
    box = root.find(".//{0}LatLonBox".format(ns))
    assert box is not None, "KML missing LatLonBox"
    assert float(box.find(ns + "north").text) > float(box.find(ns + "south").text), \
        "KML north must exceed south"


def _nec2_filename_length():
    """nec2c aborts on a long input filename — pass basenames, not abs paths.

    nec2c has a fixed-size input-filename buffer and exits 255 with
    "Input file name too long - aborting". Absolute paths fit on Linux
    (/tmp/emstudio_nec2_xxxx/case.nec, ~36 chars) and do NOT on macOS, where
    tempfile yields /var/folders/<hash>/T/... and the same deck runs ~80.
    Reported 2026-08-02 from macOS 26.5 by a user who had built nec2c himself,
    so the run reached the solver and died there.

    Two checks: the helper behaves, and no call site bypasses it.
    """
    import re
    from emstudio.solvers.base import nec2_argv

    argv = nec2_argv("/usr/local/bin/nec2c",
                     "/var/folders/9k/8lz3v_hd6yq5h4y7_4x2f3rw0000gn/T/"
                     "emstudio_nec2_a1b2c3d4/case.nec",
                     "/var/folders/9k/8lz3v_hd6yq5h4y7_4x2f3rw0000gn/T/"
                     "emstudio_nec2_a1b2c3d4/case.out")
    assert argv[1:] == ["-i", "case.nec", "-o", "case.out"], argv
    for a in argv[1:]:
        assert os.sep not in a, "nec2 argv must carry basenames only: %r" % a
    # a deck and output in different directories cannot both be reached from
    # one cwd — that must be refused loudly, not silently truncated
    try:
        nec2_argv("nec2c", "/tmp/a/case.nec", "/tmp/b/case.out")
    except ValueError:
        pass
    else:
        raise AssertionError("mismatched deck/out directories must raise")

    # No call site may build the argv by hand again.
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bad = []
    pat = re.compile(r'\[\s*[\w.]+\s*,\s*"-i"')
    for dirpath, dirs, files in os.walk(os.path.join(root, "emstudio")):
        dirs[:] = [d for d in dirs if d not in ("__pycache__",)]
        for fn in files:
            if not fn.endswith(".py"):
                continue
            full = os.path.join(dirpath, fn)
            # solvers/base.py DEFINES the helper; its own return line is the
            # one legitimate place the argv is built literally.
            if os.path.relpath(full, root) == os.path.join(
                    "emstudio", "solvers", "base.py"):
                continue
            with open(full, encoding="utf-8") as fh:
                for i, line in enumerate(fh, 1):
                    if pat.search(line):
                        bad.append("%s:%d" % (os.path.relpath(full, root), i))
    assert not bad, ("nec2 argv built by hand instead of via nec2_argv() at: %s"
                     % ", ".join(bad))


def _battery_proof_contract():
    """tools/battery_proof.py (the proof-run launcher) can never clobber a
    proof, and its verdict reads completeness, not just failures.

    Its predecessor was retired because, run again, it would have RENAMED the
    log a CHANGELOG line cites and DELETED that run's verdict. The structural
    half makes that impossible to re-add quietly: no rename/remove/rmtree/
    copy-over call anywhere in the tool, no shell, every write-mode open() is
    "x" (O_EXCL) or "a" — and launch()'s FIRST open of the log is "x" — and no
    git write verb. The behavioural half feeds report_text() seven synthetic
    logs — clean, failed, a skipped gate, cut short, killed before its summary,
    a gate missing from a finished run, and two runs sharing one file (the
    2026-09-23 morning's shape) — and each must get its own verdict.
    """
    import ast as _ast
    import importlib.util as _ilu
    import tempfile as _tempfile

    path = os.path.join(_ROOT, "tools", "battery_proof.py")
    if not os.path.isfile(path):
        # Denied by tools/free_manifest.toml on purpose: it launches the
        # PRIVATE repo's proof runs. Absent by manifest, not by accident.
        print("       (free tree: tools/battery_proof.py is manifest-denied)")
        return
    with open(path, encoding="utf-8") as fh:
        tree = _ast.parse(fh.read())
    # os./shutil. calls that move or delete; plus the pathlib spellings no
    # str method shares (a bare .replace() is str.replace — not flagged).
    banned_mod = {"os": {"remove", "unlink", "rename", "renames", "replace",
                         "rmdir", "removedirs", "system", "popen"},
                  "shutil": {"rmtree", "move", "copy", "copy2", "copyfile",
                             "copyfileobj", "copytree"}}
    bad = []
    for node in _ast.walk(tree):
        if not isinstance(node, _ast.Call):
            continue
        fn = node.func
        name = fn.attr if isinstance(fn, _ast.Attribute) else getattr(fn, "id", "")
        owner = (fn.value.id if isinstance(fn, _ast.Attribute)
                 and isinstance(fn.value, _ast.Name) else None)
        if (name in banned_mod.get(owner, ())
                or (isinstance(fn, _ast.Attribute)
                    and name in ("unlink", "rmdir", "rename", "write_text",
                                 "write_bytes"))):
            bad.append("%s() at line %d" % (name, node.lineno))
        if any(k.arg == "shell" and not (isinstance(k.value, _ast.Constant)
                                         and k.value.value is False)
               for k in node.keywords):
            bad.append("shell= at line %d" % node.lineno)
        if name == "open":
            mode = node.args[1] if len(node.args) > 1 else next(
                (k.value for k in node.keywords if k.arg == "mode"), None)
            if isinstance(mode, _ast.Constant) and "w" in str(mode.value):
                bad.append('open(..., "%s") at line %d — use "x" or "a"'
                           % (mode.value, node.lineno))
        # argv literals, including `["git"] + ["push"]`: every string
        # constant inside the first argument, wherever it sits
        if isinstance(node.args[0] if node.args else None,
                      (_ast.List, _ast.Tuple, _ast.BinOp)):
            words = {c.value for c in _ast.walk(node.args[0])
                     if isinstance(c, _ast.Constant) and isinstance(c.value, str)}
            hit = words & {"commit", "push", "tag", "branch", "checkout",
                           "switch", "reset", "stash", "add", "rm", "mv"}
            if "git" in words and hit:
                bad.append("git %s at line %d" % (sorted(hit), node.lineno))
        if (isinstance(node.args[0] if node.args else None, (_ast.List, _ast.Tuple))
                and node.args[0].elts
                and isinstance(node.args[0].elts[0], _ast.Constant)
                and node.args[0].elts[0].value in ("rm", "mv", "rmdir")):
            bad.append("%s subprocess at line %d"
                       % (node.args[0].elts[0].value, node.lineno))
    # _git(*args) builds its argv at run time; its CALLERS are the verbs.
    for node in _ast.walk(tree):
        if (isinstance(node, _ast.Call) and getattr(node.func, "id", "") == "_git"
                and node.args and isinstance(node.args[0], _ast.Constant)
                and node.args[0].value not in ("rev-parse", "rev-list",
                                               "status", "merge-base")):
            bad.append("_git(%r) at line %d" % (node.args[0].value, node.lineno))
    # launch()'s FIRST open of the log must be O_EXCL. "a" is legal later (the
    # battery appends to it), so the blanket rule above cannot see an "x"
    # quietly turned into an "a" on the header write.
    launch = next(n for n in tree.body
                  if isinstance(n, _ast.FunctionDef) and n.name == "launch")
    log_opens = sorted(
        (n.lineno, n.args[1].value if len(n.args) > 1
         and isinstance(n.args[1], _ast.Constant) else None)
        for n in _ast.walk(launch)
        if isinstance(n, _ast.Call) and getattr(n.func, "id", "") == "open"
        # (the first argument by its NAME node, not ``ast.unparse``: that
        # is Python 3.9, and FreeCAD 0.21 on Windows and macOS runs 3.8)
        and n.args and isinstance(n.args[0], _ast.Name)
        and n.args[0].id == "log")
    if not log_opens or log_opens[0][1] != "x":
        bad.append("launch() first opens the log with %r, not 'x'"
                   % (log_opens[0][1] if log_opens else None))
    assert not bad, "battery_proof.py can clobber or act on git: " + "; ".join(bad)

    spec = _ilu.spec_from_file_location("_battery_proof_under_test", path)
    mod = _ilu.module_from_spec(spec)
    saved_path = list(sys.path)
    try:
        spec.loader.exec_module(mod)    # inserts tests/validation on sys.path
    finally:
        sys.path[:] = saved_path        # ...which must not leak into later checks
    head = "tree: abc on master\n"
    banner = "EMStudio validation battery — 2 gate(s), tier: FAST\n"
    ok2 = "  ok    alpha      0.1s    3 checks\n  ok    beta       0.2s    4 checks\n"
    tail = ("executed checks: 7 across 2 gate(s)\n"
            "2 ok, 0 failed, 0 skipped in 0.3s\nBATTERY PASSED\n")
    logs = {
        "CLEAN": head + banner + ok2 + tail,
        "RED": head + banner + "  ok    alpha      0.1s    3 checks\n"
               "  FAIL  beta       0.2s (rc=1)\n        | boom\n"
               "1 ok, 1 failed, 0 skipped in 0.3s\nBATTERY FAILED: ['beta']\n",
        # cut short mid-run, and killed after its last gate but before the
        # summary — "every gate ok" is not a verdict without the summary
        "INCOMPLETE": head + banner + "  ok    alpha      0.1s    3 checks\n",
        "INCOMPLETE ": head + banner + ok2,
        # a finished run that reported only one of its two gates
        "INCOMPLETE  ": head + banner + "  ok    alpha      0.1s    3 checks\n"
                        + tail,
        # a skipped gate is NOT a pass: preflight only WARNS on a missing
        # backend precisely because this verdict refuses the skip
        "NOT CLEAN": head + banner + "  ok    alpha      0.1s    3 checks\n"
                     "  skip  beta                     — nec2c not on PATH\n"
                     "1 ok, 0 failed, 1 skipped in 0.1s\nBATTERY PASSED\n",
        "NOT CLEAN ": head + banner + ok2 + tail + banner + ok2 + tail,
    }
    with _tempfile.TemporaryDirectory() as tmp:
        for i, (want, body) in enumerate(logs.items()):
            want = want.strip()
            lp = os.path.join(tmp, "case%d.log" % i)
            with open(lp, "x", encoding="utf-8") as fh:
                fh.write(body)
            text, clean = mod.report_text(lp)
            verdict = text.strip().splitlines()[-1]
            assert verdict.startswith("VERDICT: " + want), (
                "%s log read as %r" % (want, verdict))
            assert clean == (want == "CLEAN"), (want, clean)


def _nec_parser_reads_both_dialects():
    """The NEC2 parser must read nec2c AND nec2++ output.

    `nec2++` has been in the nec2 backend's ``executables`` tuple since the
    backend was written, so EMStudio has always claimed to support it — but the
    frequency regex required a colon, and nec2++ writes an equals sign:

        nec2c   FREQUENCY : 3.0000E+02 MHz
        nec2++  FREQUENCY=  3.0000E+02 MHZ

    A user with nec2++ installed therefore got a solver that DETECTED fine and
    then died at "impedance row before any FREQUENCY line". Measured 2026-08-03
    against a real nec2++ build: with the separator accepted, it reproduces
    nec2c to 4 significant figures on the shipped dipole gate (296.283 vs
    296.287 MHz, both 71.92 ohm).

    The banner assertion matters as much as the two positive ones: the same
    output contains a "--------- FREQUENCY --------" rule, and relaxing the
    separator to optional would match it and parse a frequency of nothing.
    """
    import tempfile as _tempfile
    from emstudio.solvers.nec2 import parser as necparser

    # The deck's CM comments are ECHOED into the output ABOVE the real frequency
    # line, so a comment mentioning a frequency is the actual hazard here — not
    # the banner rule, which carries no "MHz" and can never match. A user whose
    # deck says "CM Yagi FREQUENCY 144 MHz" must still get 300 MHz.
    comment = ("                     - - - - COMMENTS - - - -\n"
               "                     Yagi FREQUENCY 144 MHz design\n\n")
    header = (comment +
              "                        --------- FREQUENCY --------\n"
              "{0}\n\n"
              "                        --------- ANTENNA INPUT PARAMETERS ---------\n"
              "  TAG   SEG       VOLTAGE (VOLTS)         CURRENT (AMPS)         "
              "IMPEDANCE (OHMS)        ADMITTANCE (MHOS)     POWER\n"
              "    1    11  1.0000E+00  0.0000E+00  1.3128E-02 -1.7160E-03  "
              "7.4894E+01  9.7899E+00  1.3128E-02 -1.7160E-03  6.5639E-03\n")
    dialects = {
        "nec2c":  "                                FREQUENCY : 3.0000E+02 MHz",
        "nec2++": "                               FREQUENCY=  3.0000E+02 MHZ",
    }
    for name, freq_line in dialects.items():
        fd, path = _tempfile.mkstemp(suffix=".out")
        try:
            with os.fdopen(fd, "w") as fh:
                fh.write(header.format(freq_line))
            res = necparser.parse_output(path, z0=50.0)
            assert len(res.freq) == 1, \
                "{0}: expected 1 frequency, got {1}".format(name, len(res.freq))
            assert abs(res.freq[0] - 300e6) < 1e3, \
                "{0}: frequency {1} != 300 MHz".format(name, res.freq[0])
            assert abs(res.zin[0].real - 74.894) < 0.01, \
                "{0}: R {1} != 74.894".format(name, res.zin[0].real)
            assert abs(res.zin[0].imag - 9.7899) < 0.01, \
                "{0}: X {1} != 9.7899".format(name, res.zin[0].imag)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    # Assert the regex property directly. Scope, stated honestly: end-to-end the
    # comment's value would be OVERWRITTEN by the real FREQUENCY line that always
    # follows it, so this is a defensive property of the pattern rather than a
    # demonstrated wrong answer. It is kept because it costs nothing and the
    # alternative invites a whole class of prose matching.
    # (An earlier version asserted the "--------- FREQUENCY --------" banner rule
    # instead. That can never match — it carries no "MHz" — so the assertion
    # could not fail. Mutation testing is the only reason that was caught.)
    assert not necparser._FREQ_RE.search("Yagi FREQUENCY 144 MHz design"), \
        "a frequency mentioned in a deck COMMENT must not parse as the run frequency"


def _version_probe_rejects_help_text():
    """`_probe_version` must return a version, or nothing — never help text.

    nec2's `version_args` was `-h`, with a comment asserting nec2c had no version
    flag. It does (`-v` -> "nec2c 1.3"). The help output's third line is

        -v: print nec2c version number and exit.

    which carries a digit (in "nec2c") and says neither "usage" nor "option", so
    the probe returned it verbatim and Solver Setup displayed that whole sentence
    as the installed version. Measured on the M1 build host, 2026-08-03.

    Both halves matter. Asserting only that help is rejected would pass if
    `_probe_version` were mutated to always return "" — so a real version string
    must still come back.
    """
    import stat as _stat
    import tempfile as _tempfile
    from emstudio.setup import solvers

    made = []

    def _fake(body):
        if os.name == "nt":
            # A shebang script cannot execute on native Windows, and cmd.exe
            # would eat the help text's <angle brackets> if echoed — so the
            # fake is a batch file that types a sidecar text file verbatim.
            fd, txt = _tempfile.mkstemp(suffix=".txt")
            with os.fdopen(fd, "w") as fh:
                fh.write(body + "\n")
            fd, path = _tempfile.mkstemp(suffix=".cmd")
            with os.fdopen(fd, "w") as fh:
                fh.write('@type "{0}"\r\n'.format(txt))
            made.extend([txt, path])
            return path
        fd, path = _tempfile.mkstemp(suffix=".sh")
        with os.fdopen(fd, "w") as fh:
            fh.write("#!/bin/sh\ncat <<'EOF'\n{0}\nEOF\n".format(body))
        os.chmod(path, os.stat(path).st_mode | _stat.S_IEXEC)
        made.append(path)
        return path

    help_like = _fake(
        "usage: nec2c [-i<input-file-name>] [-o<output-file-name>]\n"
        "       -h: print this usage information and exit.\n"
        "       -v: print nec2c version number and exit.")
    real_like = _fake("nec2c 1.3")
    try:
        got = solvers._probe_version(help_like, ())
        assert got == "", (
            "help text was reported as a version: %r" % got)
        got = solvers._probe_version(real_like, ())
        assert got == "nec2c 1.3", (
            "a real version line must still be returned, got %r" % got)
    finally:
        for p in made:
            try:
                os.unlink(p)
            except OSError:
                pass


def _version_probe_has_its_own_tmpdir():
    """A version probe's program gets a TMPDIR of its OWN, gone when the probe
    returns — on Linux and macOS. On Windows the probe is left as it was.

    WHY (2026-11-13): an ElmerSolver built with MPI answers ``--version`` by
    starting Open MPI, which leaves two ``pmix-gds-shmem.*`` files and an
    ``ompi.*/jf.*`` job folder in TMPDIR on EVERY probe — /tmp on the
    reference box held 2,482 of those files and 1,231 job folders one
    morning. Pinned with a stand-in ElmerSolver that leaves such files in
    whatever TMPDIR it is given and prints where that was, with this
    process's temp folder pointed at a folder of the check's own:

    * each probe's TMPDIR is a NEW folder inside this process's temp folder,
      and nothing is left — after Detect's probe and after Browse…'s
      (``check_path``) — while this process's own TMPDIR is untouched AT THE
      MOMENT THE PROGRAM STARTS (a recorder stands in for the module's
      ``subprocess``): a probe that set it for the whole process, even only
      until it returned, would hand it to every program any other thread
      starts meanwhile — and then delete it under them (review, 2026-11-13);
    * probes that FAIL leave nothing either: a program that cannot be
      started (its interpreter line names nothing) and one that writes and
      then does not answer in time — each refused by Browse…, blank to
      Detect;
    * the version still comes back, and the pick is still accepted, when the
      folder cannot be REMOVED (the stand-in leaves a folder that cannot be
      emptied; not as root, which removes it anyway — said so when it runs);
    * a temp folder that cannot be USED runs the probe as before: the
      program inherits this process's TMPDIR, and writes there;
    * on Windows the probe is left as it was: no environment is handed on,
      the program inherits this process's TMPDIR, and nothing is left.
    """
    import shutil as _shutil
    import stat as _stat
    import subprocess as _subprocess
    import tempfile as _tempfile

    from emstudio.setup import solvers

    calls = []      # (this process's TMPDIR, the child's), at call time

    class _Recorder(object):
        """``solvers.subprocess`` for this check: notes the two TMPDIRs as
        the program STARTS, then runs it for real. Everything else (e.g.
        ``TimeoutExpired``, which the Browse… check catches) is the module's
        own."""

        def __getattr__(self, name):
            return getattr(_subprocess, name)

        def run(self, *args, **kwargs):
            env = kwargs.get("env")
            calls.append((os.environ.get("TMPDIR"),
                          None if env is None else env.get("TMPDIR")))
            return _subprocess.run(*args, **kwargs)

    nt = os.name == "nt"
    banner = "ELMER SOLVER (v 26.2) STARTED AT: 2026/11/13 05:21:22"
    own = os.path.realpath(_tempfile.mkdtemp(prefix="emstudio_probecheck_"))
    progs = os.path.realpath(_tempfile.mkdtemp(prefix="emstudio_probeprogs_"))
    prog = os.path.join(progs, "ElmerSolver" + (".cmd" if nt else ""))
    lock = os.path.join(progs, "lock")      # present = leave a locked folder
    if nt:
        with open(prog, "w", newline="") as fh:
            fh.write("@echo {0}\r\n@echo TMPDIR=%TMPDIR%\r\n".format(banner))
    else:
        with open(prog, "w") as fh:
            fh.write(
                "#!/bin/sh\n"
                "echo '{0}'\n"
                "echo \"TMPDIR=$TMPDIR\"\n"
                "[ -n \"$TMPDIR\" ] || exit 0\n"
                # what Open MPI leaves behind, by the same names
                "mkdir -p \"$TMPDIR/ompi.standin.1000/jf.0\"\n"
                ": > \"$TMPDIR/pmix-gds-shmem.standin\"\n"
                "if [ -e '{1}' ]; then\n"
                "  mkdir \"$TMPDIR/locked\" && : > \"$TMPDIR/locked/f\" && "
                "chmod 500 \"$TMPDIR/locked\"\n"
                "fi\n".format(banner, lock))
        os.chmod(prog, os.stat(prog).st_mode | _stat.S_IEXEC)

    def tmpdir_of(result):
        lines = (result.stdout or "").splitlines()
        assert lines and lines[0] == banner, \
            "the probe's answer changed: %r" % (result.stdout,)
        for line in lines:
            if line.startswith("TMPDIR="):
                return line[len("TMPDIR="):].strip()
        raise AssertionError("the stand-in printed no TMPDIR: %r"
                             % (result.stdout,))

    def unlock_and_remove(top):
        # chmod first: rmtree cannot empty a folder the stand-in locked
        for dirpath, dirnames, _files in os.walk(top):
            for d in dirnames:
                try:
                    os.chmod(os.path.join(dirpath, d), 0o700)
                except OSError:
                    pass
        _shutil.rmtree(top, ignore_errors=True)

    saved_env = os.environ.get("TMPDIR")
    saved_tempdir = _tempfile.tempdir
    saved_sub = solvers.subprocess
    saved_timeout = solvers.VERSION_PROBE_TIMEOUT_S
    os.environ["TMPDIR"] = own
    _tempfile.tempdir = own
    try:
        solvers.subprocess = _Recorder()

        def handed_own_folder(what):
            # this process's TMPDIR as the program started, and the child's
            here, child = calls[-1] if calls else (None, None)
            assert here == own and child and child != own, (
                "%s: this process's TMPDIR was %r as the program started "
                "(must stay %r) and the program's %r (must be a folder of "
                "its own)" % (what, here, own, child))
            return child

        if nt:
            t = tmpdir_of(solvers._run_version_probe(prog, ()))
            assert t == own and calls[-1] == (own, None), (
                "on Windows the probe must hand on nothing, but its program "
                "saw TMPDIR=%r (recorded %r)" % (t, calls[-1:]))
            assert not os.listdir(own), \
                "on Windows the probe made %r" % os.listdir(own)
            assert solvers._probe_version(prog, ()) == banner, \
                "Detect's version changed"
            c = solvers.check_path("elmer", prog)
            assert c.ok, "a correct pick was refused: " + c.reason
            _log("       (Windows: the probe hands on no environment, as "
                 "before)")
            return

        seen = []
        for _ in range(2):
            t = tmpdir_of(solvers._run_version_probe(prog, ()))
            seen.append(t)
            assert (os.path.basename(t).startswith("emstudio_probe_")
                    and os.path.realpath(os.path.dirname(t)) == own), (
                "the probe's program was not given a folder of its own in "
                "this process's temp folder: TMPDIR=%r" % t)
            assert not os.listdir(own), \
                "the probe left %r behind" % os.listdir(own)
            assert handed_own_folder("a probe") == t
            assert os.environ.get("TMPDIR") == own, \
                "the probe changed this process's own TMPDIR"
        assert seen[0] != seen[1], "two probes shared a folder: %r" % seen[0]
        got = solvers._probe_version(prog, ())
        handed_own_folder("Detect's probe")
        assert got == banner, "Detect's version changed: %r" % got
        c = solvers.check_path("elmer", prog)
        handed_own_folder("Browse…'s probe")
        assert c.ok and c.version == "26.2", \
            "a correct pick was refused: %s %r" % (c.reason, c.version)
        assert not os.listdir(own), \
            "Detect's or Browse…'s probe left %r behind" % os.listdir(own)

        # Probes that FAIL: one that cannot be started (OSError), and one that
        # writes into its TMPDIR, then does not answer in time (TimeoutExpired;
        # `exec`, so the timeout's kill reaches the program itself).
        broken = os.path.join(progs, "broken", "ElmerSolver")
        hangs = os.path.join(progs, "hangs", "ElmerSolver")
        for p, body in ((broken, "#!/nonexistent/interpreter\n"),
                        (hangs, "#!/bin/sh\n"
                                "mkdir -p \"$TMPDIR/ompi.standin.1000/jf.0\"\n"
                                "exec sleep 30\n")):
            os.makedirs(os.path.dirname(p))
            with open(p, "w") as fh:
                fh.write(body)
            os.chmod(p, os.stat(p).st_mode | _stat.S_IEXEC)
        solvers.VERSION_PROBE_TIMEOUT_S = 0.5
        for p, refusal in ((broken, "could not be started"),
                           (hangs, "did not answer")):
            c = solvers.check_path("elmer", p)
            handed_own_folder("Browse…'s failing probe")
            assert not c.ok and refusal in c.reason, \
                "Browse… did not refuse as before: %r" % c.reason
            got = solvers._probe_version(p, ())
            handed_own_folder("Detect's failing probe")
            assert got == "", "Detect showed a version for it: %r" % got
            assert not os.listdir(own), "a probe that %s left %r behind" % (
                refusal, os.listdir(own))
        solvers.VERSION_PROBE_TIMEOUT_S = saved_timeout

        # The folder cannot be REMOVED.
        open(lock, "w").close()
        try:
            got = solvers._probe_version(prog, ())
            c = solvers.check_path("elmer", prog)
        finally:
            os.unlink(lock)
        assert got == banner, \
            "a probe whose folder could not be removed lost its version: %r" % got
        assert c.ok, ("a correct pick was refused when its probe's folder "
                      "could not be removed: " + c.reason)
        left = sorted(os.listdir(own))
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            _log("       (running as root: the locked folder was removed "
                 "anyway, so a FAILED removal was not exercised)")
        else:
            assert len(left) == 2 and all(
                n.startswith("emstudio_probe_") for n in left), (
                "the stand-in's locked folders did not stay, so the failed "
                "removal was not tested: %r" % left)
        for n in left:
            unlock_and_remove(os.path.join(own, n))

        # The temp folder cannot be USED.
        _tempfile.tempdir = os.path.join(own, "missing")
        try:
            t = tmpdir_of(solvers._run_version_probe(prog, ()))
        finally:
            _tempfile.tempdir = own
        assert t == own and calls[-1] == (own, None), (
            "a probe that could not make its folder did not run as before: "
            "its program saw TMPDIR=%r (recorded %r)" % (t, calls[-1:]))
        assert os.path.isfile(os.path.join(own, "pmix-gds-shmem.standin")), \
            "the stand-in did not write into the TMPDIR it inherited"
    finally:
        solvers.subprocess = saved_sub
        solvers.VERSION_PROBE_TIMEOUT_S = saved_timeout
        if saved_env is None:
            os.environ.pop("TMPDIR", None)
        else:
            os.environ["TMPDIR"] = saved_env
        _tempfile.tempdir = saved_tempdir
        unlock_and_remove(own)
        unlock_and_remove(progs)


def _elmer_row_says_elmergrid():
    """Solver Setup's Elmer row says where ElmerGrid comes from, and it is
    where the run takes it from (AJ's call, 2026-11-11).

    WHY THIS EXISTS: ElmerGrid has no row of its own — the run looks for it
    beside the ElmerSolver found, else on PATH. A saved ElmerSolver with no
    ElmerGrid in its folder read plain "found via your saved path" while
    every run quietly took the PATH's ElmerGrid, maybe another Elmer's
    (measured 2026-11-11). Now ``setup.solvers.elmergrid_for`` is the ONE
    lookup: the run (``elmer.runner.find_elmergrid``) asks it, the row says
    ``elmergrid_note``'s words for it. Stand-in installs, no program run
    (the ElmerSolver answer is handed in, as the dialog's sweep hands its
    own): ElmerGrid beside it; only on PATH; on Linux/macOS one beside it
    that cannot be run (the run would fail to start it — so PATH's);
    nowhere, for a SAVED ElmerSolver (the way out is Clear or Browse…:
    reinstalling changes nothing while it stays saved) and a searched one
    (reinstall) — the row's words and the run's program (or its refusal)
    agree in each.
    """
    import shutil as _shutil
    import tempfile as _tempfile

    from emstudio.setup import solvers
    from emstudio.solvers import base
    from emstudio.solvers.elmer import runner as elmer_runner

    nt = os.name == "nt"
    sfx = ".exe" if nt else ""
    tmp = os.path.realpath(_tempfile.mkdtemp(prefix="emstudio_elmergrid_"))

    def standin(folder, name):
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name + sfx)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("" if nt else "#!/bin/sh\nexit 0\n")
        if not nt:
            os.chmod(path, 0o755)
        return path

    def same(a, b):
        # shutil.which spells a Windows suffix as PATHEXT does (.EXE).
        return os.path.normcase(a or "") == os.path.normcase(b or "")

    paired = standin(os.path.join(tmp, "paired"), "ElmerSolver")
    paired_grid = standin(os.path.join(tmp, "paired"), "ElmerGrid")
    lone = standin(os.path.join(tmp, "lone"), "ElmerSolver")
    on_path = standin(os.path.join(tmp, "gridonly"), "ElmerGrid")
    empty = os.path.join(tmp, "empty")
    os.makedirs(empty)
    if not nt:
        # Every file passes X_OK on Windows: this case is POSIX-only.
        noexec = standin(os.path.join(tmp, "noexec"), "ElmerSolver")
        os.chmod(standin(os.path.join(tmp, "noexec"), "ElmerGrid"), 0o644)
    real_find, real_path = solvers.find_backend, os.environ.get("PATH", "")
    try:
        cases = [
            ("ElmerGrid beside it", paired, os.path.dirname(on_path),
             paired_grid, "beside", "pref"),
            ("ElmerGrid only on PATH", lone, os.path.dirname(on_path), on_path, "PATH",
             "pref"),
            ("no ElmerGrid anywhere (a saved ElmerSolver)", lone, empty, "", "", "pref"),
            ("no ElmerGrid anywhere (one found on PATH)", lone, empty, "", "", "path"),
        ]
        if not nt:
            cases.append(("an ElmerGrid beside it that cannot be run", noexec,
                          os.path.dirname(on_path), on_path, "PATH", "pref"))
        for what, solver, path_dir, want, how, source in cases:
            info = solvers.SolverInfo(solvers.BACKENDS["elmer"], path=solver,
                                      source=source)
            solvers.find_backend = lambda key, _i=info: (
                _i if key == "elmer" else real_find(key))
            os.environ["PATH"] = path_dir
            got, got_how = solvers.elmergrid_for(info)
            lead, tail = solvers.elmergrid_note(info)
            assert same(got, want) and got_how == how, (
                "%s: elmergrid_for gave %r / %r, not %r / %r"
                % (what, got, got_how, want, how))
            try:
                run_grid = elmer_runner.find_elmergrid()
            except base.SolverError as exc:
                run_grid = "SolverError: " + str(exc).splitlines()[0]
            if how == "beside":
                assert (lead, tail) == ("", " · ElmerGrid beside it"), (lead, tail)
                assert same(run_grid, want), (
                    "%s: the run takes %r, the row says beside" % (what, run_grid))
            elif how == "PATH":
                assert tail == "" and lead == (
                    "ElmerGrid is not beside this ElmerSolver: runs use {0} "
                    "(on PATH).".format(got)), (lead, tail)
                assert same(run_grid, want), (
                    "%s: the run takes %r, the row names %r" % (what, run_grid, got))
            else:
                fix = ("clear your saved path, or Browse… to an ElmerSolver that "
                       "has ElmerGrid beside it." if source == "pref" else
                       "reinstall Elmer.")
                assert tail == "" and lead == (
                    "⚠ No ElmerGrid beside this ElmerSolver or on PATH — Elmer runs "
                    "stop at the mesh; " + fix), (what, lead, tail)
                assert run_grid == ("SolverError: ElmerGrid not found (needed to "
                                    "convert gmsh meshes)."), (
                    "%s: the run did not stop on it: %r" % (what, run_grid))
    finally:
        solvers.find_backend = real_find
        os.environ["PATH"] = real_path
        _shutil.rmtree(tmp, ignore_errors=True)


def _win_guided_install_contract():
    """Guided Windows installs: plans well-formed; the pipeline installs + probes.

    The structural half runs on every platform (CI is Linux, so this is what
    guards a bad URL from shipping): every plan names a real backend, an https
    URL and a proof file. The behavioral half is Windows-only, because the
    feature is nt-only by design: a fake archive served over file:// goes
    through the REAL ``run_win_install`` — download, extract, nested-topdir
    discovery, move-into-place — and then ``find_backend`` must locate the
    result through the managed-dir probe with PATH stripped and the install
    root redirected to a temp dir. Asserting the VALUE (the plan table exists)
    instead of this behaviour is the exact mistake the 0.77.4 probe gate made.
    """
    import shutil as _shutil
    import tempfile as _tempfile
    import zipfile as _zipfile

    from emstudio.setup import solvers

    assert solvers.WIN_INSTALL_PLANS, "the guided Windows install table is empty"
    for key, plan in solvers.WIN_INSTALL_PLANS.items():
        assert key in solvers.BACKENDS, "plan for unknown backend %r" % key
        assert plan["url"].startswith("https://"), "non-https URL for %r" % key
        assert plan["proof"] and plan["estimate"], "incomplete plan for %r" % key
        if plan.get("runtime_dlls"):
            assert plan.get("runtime_pkgs"), (
                "runtime_dlls without runtime_pkgs for %r" % key)
        # A backend that HAS a button must say so where the user looks. The
        # Windows hint is the only text shown in the Details column, and it
        # used to describe a manual build for backends that now install
        # themselves — stale guidance reads as "there is no button".
        hint = solvers.WINDOWS_HINTS.get(key, "")
        assert "Install button" in hint, (
            "%r has a guided install but its WINDOWS_HINTS text never mentions "
            "the Install button" % key)
        # SELF-HOSTED plans carry licence obligations that upstream ones do not:
        # we are the distributor. nec2++ is GPL-2, so section 3 requires the
        # complete corresponding source to be offered alongside the binary, and
        # a source zip from a DIFFERENT release than the binary is not that.
        # Tying the two tags together is what makes "bump both" enforceable
        # rather than a comment someone has to remember.
        if solvers.is_self_hosted(plan):
            offer = plan.get("source_offer", "")
            assert offer.startswith("https://"), (
                "self-hosted %r ships no source_offer — we are the distributor "
                "here, so the source offer is not optional" % key)
            bin_tag = solvers._release_tag(plan["url"])
            src_tag = solvers._release_tag(offer)
            assert bin_tag and src_tag, (
                "cannot read release tags for %r (%r / %r)" % (key, bin_tag, src_tag))
            assert bin_tag == src_tag, (
                "%r binary is published under tag %r but its source offer points "
                "at %r — a rebuild left the source zip behind"
                % (key, bin_tag, src_tag))
            # ...and the SAME release, not merely the same tag NAME. A tag is
            # only a string: an offer on another host, or in another repo's
            # release that reuses the name, passes the check above and is not
            # "alongside the binary". Same folder = same host, repo AND tag.
            # And it must name a FILE other than the binary: the binary's own
            # URL, or the bare folder, passes both checks and offers nothing.
            src_dir, src_file = offer.rsplit("/", 1)
            bin_dir, bin_file = plan["url"].rsplit("/", 1)
            assert src_dir == bin_dir, (
                "%r source offer is not in the binary's release folder: %r vs %r"
                % (key, src_dir, bin_dir))
            assert (src_file and src_file != bin_file
                    and src_file not in (".", "..")
                    and __import__("re").fullmatch(r"[A-Za-z0-9._+-]+", src_file)), (
                "%r source offer names no plain source file of its own: %r "
                "(a query, fragment, encoding or dot-segment is not a file)"
                % (key, offer))
            # Self-hosted implies PINNED. A GitHub release asset is mutable
            # in place, so an unpinned self-hosted zip can be silently
            # replaced under users and run_win_install would execute whatever
            # is there. An upstream plan on a rolling name (gmsh) legitimately
            # refreshes its bytes and may stay unpinned (elmer's dated
            # snapshot is pinned anyway, and openfoam_setup checks it); ours
            # must not.
            sha = plan.get("sha256", "")
            assert len(sha) == 64 and all(
                c in "0123456789abcdef" for c in sha.lower()), (
                "self-hosted %r has no sha256 pin (or a malformed one: %r) — "
                "we publish this asset, so integrity is our obligation"
                % (key, sha[:20]))
    if os.name != "nt":
        return

    tmp_root = _tempfile.mkdtemp(prefix="emstudio_wininst_")
    fake_zip = os.path.join(tmp_root, "fake.zip")
    with _zipfile.ZipFile(fake_zip, "w") as zf:
        zf.writestr("Fake-Elmer-1.0/bin/ElmerSolver.exe", "@echo off\r\n")
        zf.writestr("Fake-Elmer-1.0/bin/ElmerGrid.exe", "@echo off\r\n")
    plan = {
        "estimate": "test",
        "url": "file:///" + fake_zip.replace("\\", "/"),
        "proof": os.path.join("bin", "ElmerSolver.exe"),
    }
    orig_root = solvers.win_install_root
    orig_path = os.environ.get("PATH", "")
    orig_env = os.environ.pop("EMSTUDIO_ELMER", None)
    lines = []
    try:
        solvers.win_install_root = lambda: os.path.join(tmp_root, "managed")
        os.environ["PATH"] = ""
        info = solvers.run_win_install("elmer", line_callback=lines.append,
                                       _plan=plan)
        assert info.found and info.source == "probe", (
            "guided install not found via the managed-dir probe: %r" % (info,))
        assert info.path.startswith(os.path.join(tmp_root, "managed")), info.path
        assert os.path.isfile(os.path.join(
            tmp_root, "managed", "elmer", "bin", "ElmerGrid.exe")), (
            "sibling files were not moved with the tree")
        assert any("installed to" in ln for ln in lines), "no progress lines"
        # ElmerGrid must resolve as a SIBLING of the managed ElmerSolver —
        # the bare name missed ElmerGrid.exe on Windows (caught live
        # 2026-08-04: solver detected, companion "not found" from the same
        # bin directory).
        from emstudio.solvers.elmer import runner as _elmer_runner
        grid = _elmer_runner.find_elmergrid()
        assert grid.startswith(os.path.join(tmp_root, "managed")), (
            "ElmerGrid not resolved beside the managed ElmerSolver: %r" % grid)
    finally:
        solvers.win_install_root = orig_root
        os.environ["PATH"] = orig_path
        if orig_env is not None:
            os.environ["EMSTUDIO_ELMER"] = orig_env
        _shutil.rmtree(tmp_root, ignore_errors=True)


def _install_text_platform_segregation():
    """Install instructions must be platform-pure: no Linux commands on Windows.

    A Windows user must never see a standalone `sudo apt install` line or a
    Linux source-build recipe mixed in with Windows guidance (that confusing
    mix was reported 2026-07-06). Forces two backends missing and renders each
    platform via a monkeypatched os.name / sys.platform.

    macOS was added 2026-08-01 after a forum report: `os.name` is "posix" on a
    Mac, so it fell through the Windows check into the Debian branch and Solver
    Setup told Mac users to run `sudo apt install`. The Windows half of this
    check passed the whole time — testing two of three platforms is what let
    it ship.

    ⚠ Detection here runs this machine's REAL programs while os.name pretends
    to be Windows, so the version probe takes its Windows branch (no TMPDIR
    of its own) and an MPI-built ElmerSolver leaves Open MPI's runtime files
    in TMPDIR: two probes' worth every run (measured 2026-11-13). Those
    programs get a TMPDIR of this check's own, removed after.
    """
    import shutil as _shutil
    import tempfile as _tempfile

    tmp = _tempfile.mkdtemp(prefix="emstudio_installtext_")
    saved = os.environ.get("TMPDIR")
    os.environ["TMPDIR"] = tmp
    try:
        _install_text_platform_segregation_checks()
    finally:
        if saved is None:
            os.environ.pop("TMPDIR", None)
        else:
            os.environ["TMPDIR"] = saved
        _shutil.rmtree(tmp, ignore_errors=True)


def _install_text_platform_segregation_checks():
    """The body of :func:`_install_text_platform_segregation`."""
    import sys as _sys
    from emstudio.setup import solvers

    real_detect = solvers.detect_all
    real_os = os.name
    real_platform = _sys.platform
    linux_only = ["sudo apt install -y", "./update_openEMS", "make fasthenry", "-fcommon"]
    try:
        def fake_detect():
            res = real_detect()
            for key in ("openems", "nec2"):  # a source-build + an apt backend
                res[key] = solvers.SolverInfo(solvers.BACKENDS[key], "")
            return res
        solvers.detect_all = fake_detect

        os.name = "nt"
        plan = solvers.install_plan()
        blob = solvers.install_report_text() + "\n".join(m["steps"] for m in plan["missing"])
        assert plan["apt_line"] == "", "Windows must not offer an apt line"
        leaked = [s for s in linux_only if s in blob]
        assert not leaked, "Linux commands leaked into Windows install text: {0}".format(leaked)
        assert "WSL2" in blob, "Windows guidance should mention WSL2"

        os.name = "posix"
        _sys.platform = "linux"
        plan = solvers.install_plan()
        rpt = solvers.install_report_text()
        assert plan["apt_line"].startswith("sudo apt install"), "Linux should offer apt"
        assert plan["brew_line"] == "", "Linux must not offer a brew line"
        assert "WSL2" not in rpt, "WSL2 (Windows-only) must not appear on Linux"

        # macOS: posix like Linux, but apt does not exist there.
        _sys.platform = "darwin"
        plan = solvers.install_plan()
        rpt = solvers.install_report_text()
        blob = rpt + "\n".join(m["steps"] for m in plan["missing"])
        assert plan["apt_line"] == "", "macOS must not offer an apt line"
        assert "sudo apt" not in blob, \
            "apt commands leaked into the macOS install text"
        assert "WSL2" not in blob, "WSL2 (Windows-only) must not appear on macOS"
        # What THIS machine happens to have installed must not decide whether
        # the check can fail, so force a known-missing prerequisite. Without
        # this the whole macOS branch of install_plan() could be deleted and
        # every other assertion here would still pass (proved by mutation).
        # Pin BOTH inputs: which backends are missing AND which prereqs are
        # missing. Forcing only the prereqs was not enough — install_plan also
        # folds in each missing backend's own brew_package, so on a machine
        # WITHOUT gmsh the line became "brew install vtk gmsh" and on one WITH
        # gmsh it was "brew install vtk". That shipped, red, four times: it
        # passed here and failed every CI run, because CI has no gmsh. An
        # assertion whose result depends on the host is not a gate — which is
        # the exact lesson this block was written to enforce.
        real_prereqs = solvers.check_prereqs
        real_detect_p = solvers.detect_all
        try:
            # (Named ``vtk`` for the formula this check used until 2026-12-27,
            # when openEMS's Mac build stopped needing VTK; any one prereq
            # with a formula serves, and HDF5 is one the Mac build keeps.)
            vtk = [p for p in solvers.BACKENDS["openems"].mac_prerequisites
                   if p.brew == "hdf5"][0]
            solvers.check_prereqs = lambda b: [(vtk, False)]
            # exactly one missing backend, and one with no brew_package of its
            # own, so the only formula in the line comes from the prereq
            assert solvers.BACKENDS["openems"].brew_package == "", \
                "this check assumes openems has no brew formula"
            solvers.detect_all = lambda: {
                "openems": solvers.SolverInfo(solvers.BACKENDS["openems"], "")}
            forced = solvers.install_plan()
            assert forced["brew_line"] == "brew install hdf5", (
                "macOS must roll missing prerequisites into ONE brew command, got: %r"
                % forced["brew_line"])
            assert forced["apt_line"] == "", "still no apt on macOS"
        finally:
            solvers.check_prereqs = real_prereqs
            solvers.detect_all = real_detect_p

        # openEMS ON A MAC IS ITS OWN BUILD (2026-12-27). Until then a Mac got
        # the Linux recipe with brew swapped in: a Boost row no Mac could
        # satisfy (libboost_system no longer exists), VTK and CGAL the build
        # never links, and update_openEMS.sh, which fetches third-party
        # patches. Measured on Apple silicon; pinned here so it cannot drift
        # back. (Still inside the faked-macOS block.)
        oems = solvers.BACKENDS["openems"]
        mac_names = [p.name for p, _ok in solvers.check_prereqs(oems)]
        assert mac_names == [p.name for p in oems.mac_prerequisites] and mac_names, \
            "macOS must check openEMS against its OWN prerequisites: %r" % mac_names
        mac_brew = " ".join(p.brew for p in oems.mac_prerequisites).split()
        assert mac_brew == ["cmake", "git", "hdf5", "boost", "python@3.12"], mac_brew
        assert not {"vtk", "cgal", "gmp"} & set(mac_brew), \
            "the Mac build of openEMS needs neither VTK nor CGAL"
        assert not any(p.token == "boost_system" for p in oems.mac_prerequisites), \
            "Boost 1.92 has no libboost_system: this row can never be satisfied on a Mac"
        mplan = solvers.build_plan("openems")
        assert mplan is solvers.MAC_BUILD_PLANS["openems"], \
            "macOS must be offered the measured Mac plan for openEMS"
        mtext = " ".join(" ".join(cmd) for _d, cmd in mplan["steps"])
        assert "update_openEMS" not in mtext, \
            "the Mac plan must not run update_openEMS.sh (third-party patch downloads)"
        assert "-DBUILD_APPCSXCAD=NO" in mtext and "build_python.sh" in mtext
        assert solvers._TINYXML_SHA256 in mtext and "shasum -a 256 -c" in mtext, \
            "the TinyXML download must be checked against its pinned SHA-256"
        assert len(solvers._TINYXML_SHA256) == 64
        for _d, cmd in mplan["steps"]:
            assert cmd[:2] == ["bash", "-c"] and solvers._MAC_PATH in cmd[2] \
                and cmd[2].startswith("set -e; "), \
                "every Mac step: stop on the first error, Homebrew on PATH: %r" % _d
        ohint = solvers.install_hint(oems)
        assert "update_openEMS" not in ohint and "brew install cmake git hdf5 " \
            "boost python@3.12" in ohint, \
            "the macOS openEMS hint must describe the measured recipe: " + ohint
        assert "USER_MANUAL" in ohint and "python@3.12" in ohint
        # ...and the Linux plan is untouched by any of it.
        ltext = " ".join(" ".join(cmd) for _d, cmd in
                         solvers.BUILD_PLANS["openems"]["steps"])
        assert "update_openEMS.sh ~/opt/openEMS --python" in ltext
        assert [p.token for p in oems.prerequisites if p.kind == "lib"] == \
            ["hdf5", "vtkCommonCore", "boost_system", "gmp", "tinyxml"]

        assert (not plan["brew_line"]) or plan["brew_line"].startswith("brew install"), \
            "a non-empty brew line must be a brew command: " + plan["brew_line"]
        gmsh_hint = solvers.install_hint(solvers.BACKENDS["gmsh"])
        assert "brew install gmsh" in gmsh_hint, \
            "macOS gmsh guidance should use Homebrew, got: " + gmsh_hint
        assert "apt" not in gmsh_hint, "apt leaked into macOS gmsh guidance"
        assert "macOS" in rpt, "the macOS report should say so"
        assert "xcode-select" in rpt, \
            "macOS needs the compiler step; the source builds are useless without it"
        # nproc is coreutils — absent on a stock Mac. The Palace build step must
        # not depend on it.
        for plan_steps in (solvers.BUILD_PLANS.get("palace") or {}).get("steps", []):
            cmd = " ".join(plan_steps[1])
            assert "$(nproc)" not in cmd, \
                "build step uses bare $(nproc), which fails on macOS: " + cmd

        # FastHenry is K&R-era C, and each compiler generation promotes another
        # of its legacy diagnostics to a hard error:
        #   Apple clang 15 / GCC 14 -> implicit-int + implicit-function-declaration
        #                              (~20 errors in induct.c; reported by a user
        #                               on macOS 26.5 arm64, 2026-08-01)
        #   Apple clang 21          -> return-mismatch (2 more; measured on the M1
        #                              build host 2026-08-03, AFTER the first fix
        #                              had shipped and was believed complete)
        #
        # This check used to ENUMERATE the flags it knew about, which is why the
        # second wave got through: the list it tested was the list that was
        # already right. It now reads solvers.FASTHENRY_REQUIRED_FLAGS, so adding
        # a compiler's flag to that tuple makes every surface below required to
        # carry it — and forgetting one surface is what turns this red.
        required = solvers.FASTHENRY_REQUIRED_FLAGS
        # Raise this with the tuple. It is a ratchet, so leaving it at the old
        # count lets a flag be dropped again in silence — which is the exact
        # failure mode this whole check exists for. 5 as of 0.79.0 (-std=gnu17,
        # for GCC 15's C23 default).
        assert len(required) >= 5, \
            "FASTHENRY_REQUIRED_FLAGS shrank; flags are appended, never removed"
        # The single definition and the assertion list must agree, or the
        # constant silently stops meaning anything.
        for flag in required:
            assert flag in solvers.FASTHENRY_CFLAGS, \
                "FASTHENRY_CFLAGS is missing a required flag: " + flag

        fh_cmds = [" ".join(st[1])
                   for st in (solvers.BUILD_PLANS.get("fasthenry") or {}).get("steps", [])
                   if "make fasthenry" in " ".join(st[1])]
        assert fh_cmds, "no FastHenry compile step found to check"
        # All THREE user-facing surfaces, not just the two checked before: the
        # macOS hint was missing from this list and could have drifted silently.
        surfaces = [("build step", c) for c in fh_cmds]
        surfaces.append(("manual_hint", solvers.BACKENDS["fasthenry"].manual_hint))
        surfaces.append(("MACOS_HINTS", solvers.MACOS_HINTS["fasthenry"]))
        for label, text in surfaces:
            for flag in required:
                assert flag in text, \
                    "FastHenry {0} is missing {1}: {2}".format(label, flag, text)

        # FOURTH SURFACE, found 2026-08-04: README.md carried its own copy of the
        # flags and had drifted by THREE of them, because the three checks above
        # never looked at a doc. The fix is not "add README to the list" -- a doc
        # that restates the flags will drift again. It must POINT at the constant
        # instead, so this asserts no shipped doc spells a flag list out at all.
        docs_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for doc in ("README.md", "HELP.md", "docs/USER_MANUAL.md"):
            path = os.path.join(docs_root, doc)
            if not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8") as fh:
                body = fh.read()
            assert "-DFOUR" not in body, (
                "{0} spells out the FastHenry CFLAGS. That list grows with every "
                "compiler generation and has already drifted once -- point at "
                "solvers.FASTHENRY_CFLAGS instead of restating it.".format(doc))

        # A backend with no Homebrew formula is ALWAYS source-built on macOS, so
        # it must declare where it lands — PATH cannot be relied on (FreeCAD from
        # Finder does not inherit it) and MACOS_PROBE_DIRS only covers the three
        # package-manager prefixes. Elmer and nec2 both declared NOTHING until
        # 2026-08-03: Elmer built correctly into ~/opt/elmer and Detect Solvers
        # still said MISSING. This is stated as the invariant rather than as
        # "elmer must have extra_dirs", because the point is that the NEXT
        # formula-less backend must not repeat it.
        for _k, _b in solvers.BACKENDS.items():
            if "No Homebrew formula" in solvers.MACOS_HINTS.get(_k, ""):
                assert _b.extra_dirs, (
                    "{0} has no Homebrew formula, so macOS users source-build it "
                    "— it must declare extra_dirs or it is undiscoverable".format(_k))

        # Homebrew's bin dirs must be PROBED, not merely mentioned in prose.
        # FreeCAD launched from Finder does not inherit the shell PATH, so
        # `brew install gmsh` can succeed while detection still says MISSING.
        # 0.77.1 shipped that as advice to the user; probing is the actual fix.
        assert "/opt/homebrew/bin" in solvers.MACOS_PROBE_DIRS, \
            "Apple Silicon Homebrew bin dir must be probed"
        assert "/usr/local/bin" in solvers.MACOS_PROBE_DIRS, \
            "Intel Homebrew bin dir must be probed"
        assert solvers._platform_dirs() == solvers.MACOS_PROBE_DIRS, \
            "macOS probe dirs are not being applied on darwin"
        _sys.platform = "linux"
        assert solvers._platform_dirs() == (), \
            "macOS probe dirs must NOT leak onto Linux"
        _sys.platform = "darwin"

        # ...and the SEARCH must actually consult them. Asserting the constant
        # exists is not enough: deleting `_platform_dirs()` from the probe loop
        # left every other assertion here green (proved by mutation). Plant a
        # binary in a fake Homebrew dir and require find_backend to locate it.
        import shutil as _sh
        import stat as _stat
        import tempfile as _tf
        _probe_dir = _tf.mkdtemp(prefix="emstudio-brewprobe-")
        _real_dirs = solvers.MACOS_PROBE_DIRS
        _real_backends = dict(solvers.BACKENDS)
        try:
            fake_exe = "emstudio-probe-canary"
            assert _sh.which(fake_exe) is None, "canary must not be on PATH"
            planted = os.path.join(_probe_dir, fake_exe)
            with open(planted, "w") as fh:
                fh.write("#!/bin/sh\nexit 0\n")
            os.chmod(planted, os.stat(planted).st_mode | _stat.S_IEXEC)
            solvers.MACOS_PROBE_DIRS = (_probe_dir,)
            solvers.BACKENDS["_canary"] = solvers.Backend(
                key="_canary", label="canary", method="none",
                executables=(fake_exe,), version_args=("--version",))
            info = solvers.find_backend("_canary")
            assert info.found and info.source == "probe", (
                "a binary in a Homebrew-style dir was not found on macOS — the "
                "probe loop is ignoring MACOS_PROBE_DIRS (found=%r source=%r)"
                % (info.found, info.source))
        finally:
            solvers.MACOS_PROBE_DIRS = _real_dirs
            solvers.BACKENDS.clear()
            solvers.BACKENDS.update(_real_backends)
            _sh.rmtree(_probe_dir, ignore_errors=True)

        # Every Homebrew formula we name must be one someone actually verified
        # exists. `tinyxml` was added from memory, shipped, and is not in
        # homebrew-core (only tinyxml2, a different API) — which is precisely
        # the failure the macOS fix existed to stop: a confident command that
        # cannot run. Offline check against a curated set; verify with
        # formulae.brew.sh/api/formula/<name>.json before adding to it.
        named = set()
        for b in solvers.BACKENDS.values():
            named.update(b.brew_package.split())
            for pq in tuple(b.prerequisites) + tuple(b.mac_prerequisites):
                named.update(pq.brew.split())
        unverified = named - solvers.VERIFIED_BREW_FORMULAE
        assert not unverified, (
            "unverified Homebrew formula name(s): %s — curl "
            "formulae.brew.sh/api/formula/<name>.json, then add to "
            "VERIFIED_BREW_FORMULAE" % sorted(unverified))
        # ...and the prose hints must not smuggle one past that check.
        for key, hint in solvers.MACOS_HINTS.items():
            for tok in hint.split():
                if tok in ("tinyxml", "tinyxml2"):
                    raise AssertionError(
                        "MACOS_HINTS[%r] names %s as if installable; TinyXML v1 "
                        "is not in homebrew-core" % (key, tok))
    finally:
        solvers.detect_all = real_detect
        os.name = real_os
        _sys.platform = real_platform


def _axi_revolution_tolerance():
    """The full-revolution guard accepts tessellation-shrunk boxes, rejects arcs.

    Regression for the GUI bbox bug (2026-07-06): Shape.BoundBox is
    tessellation-dependent and sits ~0.1 mm inside the true radius under the
    GUI, so a tight tolerance rejected valid coil rings for GUI users while the
    freecadcmd gates (exact box) stayed green.
    """
    from emstudio.solvers.elmer.model import AxiModelError, _check_full_revolution

    # a valid 51 mm ring whose displayed bbox shrank ~0.1 mm (facet chords)
    _check_full_revolution(51.0, (51.0, 50.90, 50.98, 50.98), "ring")  # must not raise
    # a partial revolution (half ring: one extent collapses toward the axis)
    try:
        _check_full_revolution(51.0, (51.0, 0.0, 51.0, 51.0), "half")
    except AxiModelError:
        pass
    else:
        raise AssertionError("partial revolution was not rejected")


# --- FreeCAD-dependent checks ----------------------------------------------
def _examples_open():
    """Every shipped example opens and contains a real EMStudio analysis.

    These are the first thing a new user double-clicks, and they are the one
    shipped artifact with no other regression net: a document that opens empty,
    or fails to open at all, reads as "this workbench is broken" before the user
    has run anything. Regenerate with ``freecadcmd tools/gen_examples.py``.
    """
    import glob

    import FreeCAD

    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = sorted(glob.glob(os.path.join(here, "examples", "*.FCStd")))
    assert paths, "examples/ contains no .FCStd — run tools/gen_examples.py"
    for path in paths:
        name = os.path.basename(path)
        doc = FreeCAD.openDocument(path)
        try:
            assert len(doc.Objects) >= 2, \
                "{0} opened with {1} object(s)".format(name, len(doc.Objects))
            assert any(getattr(o, "EMStudioType", "") == "EMStudio::Analysis"
                       for o in doc.Objects), \
                "{0} has no EMStudio::Analysis — it would open as inert geometry".format(name)
        finally:
            FreeCAD.closeDocument(doc.Name)
    return "{0} examples open with an analysis".format(len(paths))


def _analysis_roundtrip():
    import FreeCAD

    from emstudio.objects import (analysis, coil, material, ports, query,
                                  solver_objs, transmission_line)

    doc = FreeCAD.newDocument("emstudio_smoke")
    obj = analysis.makeAnalysis(doc)
    assert obj is not None, "makeAnalysis returned None"
    assert obj.EMStudioType == "EMStudio::Analysis"
    assert obj.isDerivedFrom("App::DocumentObjectGroupPython"), "analysis is not a group"

    # data-model members survive alongside the container
    _mat = material.makeMaterial(doc, obj, category="Dielectric")
    # A new dielectric starts BELOW metal (seat_priority, v1.17.0): made by
    # script, and by the GUI's route (EM Material, then set Category). A
    # typed Priority is kept. Here, not in a FreeCAD-free gate, because the
    # category arrives through onChanged on a REAL object.
    import os as _os
    import tempfile as _tf
    _d2 = FreeCAD.newDocument("emstudio_smoke_prio")
    _a2 = analysis.makeAnalysis(_d2)
    _met = material.makeMaterial(_d2, _a2)
    assert (int(_mat.Priority), int(_met.Priority)) == (5, 10), \
        "new dielectric / metal Priority is %r, want (5, 10)" % (
            (int(_mat.Priority), int(_met.Priority)),)
    _met.Category = "Dielectric"
    assert int(_met.Priority) == 5, "Category -> Dielectric left Priority %d" % _met.Priority
    _met.Category = "Conductor"
    assert int(_met.Priority) == 10, "Category -> metal left Priority %d" % _met.Priority
    _met.Priority = 20
    _met.Category = "Dielectric"
    assert int(_met.Priority) == 20, "a typed Priority was overwritten (%d)" % _met.Priority
    # ...and a SAVED model keeps what it was solved with: a dielectric saved
    # at 10 (every model before v1.17.0) must come back at 10, not be seated
    # on load, or an old file's overlaps would change winner silently.
    _old = material.makeMaterial(_d2, _a2, name="OldLens", category="Dielectric")
    _old.Priority = 10
    _d2.recompute()
    _tmp = _tf.mkdtemp(prefix="emstudio_smoke_prio_")
    _path = _os.path.join(_tmp, "old.FCStd")
    try:
        _d2.saveAs(_path)
        FreeCAD.closeDocument(_d2.Name)
        _d3 = FreeCAD.openDocument(_path)
        _back = _d3.getObject("OldLens")
        assert _back is not None and str(_back.Category) == "Dielectric" \
            and int(_back.Priority) == 10, \
            "a saved dielectric at Priority 10 came back at %r" % (
                None if _back is None else int(_back.Priority),)
        # ...and stays there through a later, unrelated edit: another
        # dielectric PRESET on the old substrate (the review round's case —
        # the first version of the seat dropped it to 5 here).
        _back.Preset = "FR-4 (typical)"
        _back.Preset = "PTFE (Teflon)"
        assert str(_back.Category) == "Dielectric" and int(_back.Priority) == 10, \
            "an old dielectric at Priority 10 moved to %d on a preset pick" % _back.Priority
        FreeCAD.closeDocument(_d3.Name)
    finally:
        import shutil as _sh
        _sh.rmtree(_tmp, ignore_errors=True)
    # ...and the guard that promise rests on is PINNED (1.18.0). FreeCAD does
    # not deliver "Preset changed" to onChanged while a document is restored,
    # so the open/save round trip above passes with or without the
    # `Restoring` guard in Material.onChanged: the mutant that deleted it
    # survived (PROJECT_MEMORY 2026-12-31). A later FreeCAD may deliver it,
    # and then a saved model's hand-typed numbers would be replaced by its
    # preset's on load. So the handler is called DIRECTLY, with a stand-in
    # that is the real object in every way but its document's Restoring flag.
    class _RestDoc(object):
        def __init__(self, restoring):
            self.Restoring = restoring

    class _AsIf(object):
        def __init__(self, real, restoring):
            object.__setattr__(self, "_real", real)
            object.__setattr__(self, "Document", _RestDoc(restoring))

        def __getattr__(self, name):
            return getattr(object.__getattribute__(self, "_real"), name)

        def __setattr__(self, name, value):
            setattr(object.__getattribute__(self, "_real"), name, value)

    _cust = material.makeMaterial(doc, obj, name="Restored", category="Dielectric")
    _cust.Preset = "PTFE (Teflon)"
    _lib_eps = float(_cust.RelPermittivity)
    _cust.RelPermittivity = _lib_eps + 1.25      # the user's own number
    _cust.Priority = 10
    _mp = _cust.Proxy
    _mp.onChanged(_AsIf(_cust, True), "Preset")
    assert abs(float(_cust.RelPermittivity) - (_lib_eps + 1.25)) < 1e-9, \
        "a Preset change DURING A RESTORE overwrote a saved permittivity (%r)" % (
            float(_cust.RelPermittivity),)
    _mp._was_category = "Metal (PEC)"
    _mp.onChanged(_AsIf(_cust, True), "Category")
    assert int(_cust.Priority) == 10, \
        "a Category change DURING A RESTORE re-seated a saved Priority (%d)" % _cust.Priority
    # control: the same call outside a restore DOES move the number, so the
    # two asserts above are about the guard and not about a dead handler
    _mp.onChanged(_AsIf(_cust, False), "Preset")
    assert abs(float(_cust.RelPermittivity) - _lib_eps) < 1e-9, \
        "control: a Preset change outside a restore did not apply (%r)" % (
            float(_cust.RelPermittivity),)
    doc.removeObject(_cust.Name)
    FreeCAD.setActiveDocument(doc.Name)
    # k(T) coefficient (v0.52) exists on the material, defaults to constant k
    assert "ThermalConductivityTempCoeff" in _mat.PropertiesList \
        and abs(_mat.ThermalConductivityTempCoeff) < 1e-12, \
        "Material ThermalConductivityTempCoeff missing or non-zero default"
    # σ(T) coefficient (v0.53) exists on the material, defaults to constant σ
    assert "ConductivityTempCoeff" in _mat.PropertiesList \
        and abs(_mat.ConductivityTempCoeff) < 1e-12, \
        "Material ConductivityTempCoeff missing or non-zero default"
    # B-H curve lists (v0.54) exist and default EMPTY (= linear material)
    assert "BHCurveB" in _mat.PropertiesList and "BHCurveH" in _mat.PropertiesList \
        and not list(_mat.BHCurveB) and not list(_mat.BHCurveH), \
        "Material BHCurveB/BHCurveH missing or non-empty default"
    ports.makeLumpedPort(doc, obj)
    solver_objs.makeSolverNEC2(doc, obj)
    solver_elmer = solver_objs.makeSolverElmer(doc, obj)
    # radiation BC (v0.51): the emissivity/radiation-temp properties exist
    # and default OFF (convection-only, byte-identical decks)
    assert "SurfaceEmissivity" in solver_elmer.PropertiesList \
        and abs(solver_elmer.SurfaceEmissivity) < 1e-12, \
        "SolverElmer SurfaceEmissivity missing or non-zero default"
    assert "RadiationTemperature" in solver_elmer.PropertiesList, \
        "SolverElmer RadiationTemperature property missing"
    # analysis-type enum (v0.54 static DC + v0.56 3-D): harmonic default
    _modes = solver_elmer.getEnumerationsOfProperty("AnalysisType")
    assert solver_elmer.AnalysisType == "Harmonic (AC)" \
        and "Static (DC)" in _modes \
        and "3-D Magnetostatic (DC)" in _modes, \
        "SolverElmer AnalysisType missing, wrong default, or missing modes"
    solver_pal = solver_objs.makeSolverPalace(doc, obj)
    solver_oe = solver_objs.makeSolverOpenEMS(doc, obj)
    # coax lumped-port analysis type (v0.17.0) is available on the Palace solver
    assert "Driven S-parameters (coax)" in \
        solver_pal.getEnumerationsOfProperty("AnalysisType"), \
        "SolverPalace missing the coax AnalysisType"
    # --- Full2Port -> FullSMatrix migration (v1.2.0) ---
    # ⚠ Lives here rather than in a validation gate because it needs a REAL
    # document object: the migration runs from onDocumentRestored, and the
    # failure mode is that it silently never runs at all — which no FreeCAD-free
    # gate can see. The switch never reached a customer, so the only documents
    # carrying the old name are the ones saved on the dev machines while the
    # 2-port path was being proven; losing their setting would quietly turn a
    # full-matrix solve back into a single column.
    for _sv, _who in ((solver_pal, "SolverPalace"), (solver_oe, "SolverOpenEMS")):
        assert "FullSMatrix" in _sv.PropertiesList, \
            "%s is missing FullSMatrix" % _who
        assert "Full2Port" not in _sv.PropertiesList, \
            "%s still carries the pre-1.2.0 Full2Port name" % _who
        assert bool(_sv.FullSMatrix) is False, \
            "%s must default to a single excitation" % _who
        _sv.addProperty("App::PropertyBool", "Full2Port", "EMStudio", "legacy")
        _sv.Full2Port = True
        _sv.Proxy.onDocumentRestored(_sv)
        assert bool(_sv.FullSMatrix) is True, \
            "%s: a pre-1.2.0 Full2Port=True was DROPPED, not migrated" % _who
        assert "Full2Port" not in _sv.PropertiesList, \
            "%s: the migrated property was left behind" % _who
        _sv.FullSMatrix = False          # leave the default for later checks
    # --- SolverOpenFOAM: the convection solve behind the ampacity factor ---
    # ⚠ Unlike every other solver object this one CACHES a result, because the
    # factor it produces is consumed inside solve_steady's ~80-evaluation
    # bisection. So the staleness contract is the part that matters: a factor
    # solved for a different arrangement must NOT silently carry over, since
    # confinement and spacing are exactly what it measures.
    solver_of = solver_objs.makeSolverOpenFOAM(doc, obj)
    assert solver_of.EMStudioType == "EMStudio::SolverOpenFOAM"
    assert abs(solver_of.BundleFactor - 1.0) < 1e-12,         "a fresh OpenFOAM solver must default to the bare correlation (1.0)"
    assert solver_of.FactorConverged is False,         "a fresh solver must not claim convergence"
    _of_proxy = solver_of.Proxy
    assert _of_proxy.factor_stale(solver_of, "some-key"),         "with NO solved geometry the factor must read STALE — 'cannot be "         "shown to match' must never read as 'matches'"

    class _StoredFactor:
        factor, geometry, converged = 0.8028, "trefoil-key", True
        provenance = "OpenFOAM: Nu 3.1542 vs CC 3.9291 at Ra 6341 (converged)"
    _of_proxy.store_factor(solver_of, _StoredFactor)
    assert abs(solver_of.BundleFactor - 0.8028) < 1e-9
    assert solver_of.FactorConverged is True
    assert "Nu" in solver_of.FactorProvenance,         "a stored factor must carry its provenance — an untraceable factor "         "is worse than none"
    assert not _of_proxy.factor_stale(solver_of, "trefoil-key")
    assert _of_proxy.factor_stale(solver_of, "different-key"),         "a factor solved for a DIFFERENT arrangement must read stale"
    assert solver_of.SizeFactors == "",         "a uniform bundle has ONE factor; the per-size field must stay empty "         "rather than restating it as a one-entry map"
    assert abs(_of_proxy.factor_for(solver_of, 0.020) - 0.8028) < 1e-9,         "on a uniform bundle every size gets the single stored factor"

    # ⚠ MIXED bundles: one factor PER GROUP, where a group is one diameter at
    # one wall flux. The scalar BundleFactor is set to the WORST group
    # deliberately — something will read it without knowing the bundle is
    # mixed, and under-rating the cables that cool well is the safe way to be
    # wrong.
    def _grp(d, grad, factor):
        return type("F", (), {"d_cable": d, "gradient": grad,
                              "factor": factor})()

    class _StoredMixed:
        def __init__(self, by_group, provenance="OpenFOAM mixed bundle"):
            self.by_group = by_group
            self.geometry, self.converged = "mixed-key", True
            self.provenance = provenance

        @property
        def sizes(self):
            return sorted({f.d_cable for f in self.by_group.values()},
                          reverse=True)

        @property
        def worst(self):
            return min(self.by_group.values(), key=lambda f: f.factor)

    _of_proxy.store_mixed_factors(solver_of, _StoredMixed(
        {"g0": _grp(0.020, 400.0, 0.8017), "g1": _grp(0.010, 400.0, 0.8360)}))
    assert abs(solver_of.BundleFactor - 0.8017) < 1e-9,         "the scalar factor on a mixed bundle must be the WORST group's — the "         "unsafe direction is over-predicting cooling"
    assert "conservative floor" in solver_of.FactorProvenance,         "the scalar must SAY it is a floor, not the bundle's factor"
    # ⚠ unambiguous sizes keep the BARE key, so documents written before groups
    # existed still read back identically
    assert "@" not in solver_of.SizeFactors,         "a bundle with one group per size must not gain flux keys it does not "         "need: {0!r}".format(solver_of.SizeFactors)
    _round = _of_proxy.parse_size_factors(solver_of.SizeFactors)
    assert sorted(_round) == [0.010, 0.020],         "per-size factors must round-trip through the document property: "         "{0!r}".format(solver_of.SizeFactors)
    assert abs(_of_proxy.factor_for(solver_of, 0.010) - 0.8360) < 1e-6,         "each size must read back ITS OWN factor, not the floor"
    assert abs(_of_proxy.factor_for(solver_of, 0.020) - 0.8017) < 1e-6
    try:
        _of_proxy.factor_for(solver_of, 0.015)
        raise AssertionError(
            "a size that was never solved must be REFUSED, not handed the "
            "conservative floor dressed up as its own measurement")
    except ValueError:
        pass
    try:
        _of_proxy.parse_size_factors("20.0:0.80; garbage")
        raise AssertionError("an unreadable per-group string must raise rather "
                             "than return a partial map")
    except ValueError:
        pass

    # ⚠ MIXED LOADING: two groups of ONE diameter, on different fluxes. Keyed
    # by size this silently lost a group; the document format therefore carries
    # the flux, and reading it back by size alone must REFUSE rather than pick.
    _of_proxy.store_mixed_factors(solver_of, _StoredMixed(
        {"g0": _grp(0.020, 400.0, 0.9453), "g1": _grp(0.020, 100.0, 0.9812),
         "g2": _grp(0.010, 400.0, 0.8439)}))
    assert "20@400:" in solver_of.SizeFactors         and "20@100:" in solver_of.SizeFactors,         "a diameter carrying two groups must key them by flux: {0!r}".format(
            solver_of.SizeFactors)
    assert "10:" in solver_of.SizeFactors,         "...while the unambiguous 10 mm keeps the bare key: {0!r}".format(
            solver_of.SizeFactors)
    _groups = _of_proxy.parse_group_factors(solver_of.SizeFactors)
    assert len(_groups) == 3,         "all three groups must round-trip, not two: {0!r}".format(_groups)
    assert abs(_of_proxy.factor_for(solver_of, 0.020, gradient=100.0)
               - 0.9812) < 1e-6,         "a same-size group must read back by its own flux"
    assert abs(_of_proxy.factor_for(solver_of, 0.010) - 0.8439) < 1e-6,         "an unambiguous size must still answer without a flux"
    for _bad, _why in (
            (lambda: _of_proxy.factor_for(solver_of, 0.020),
             "an AMBIGUOUS diameter must refuse rather than pick a group"),
            (lambda: _of_proxy.factor_for(solver_of, 0.020, gradient=250.0),
             "a flux that was never solved must refuse, not nearest-match"),
            (lambda: _of_proxy.parse_size_factors(solver_of.SizeFactors),
             "keying by SIZE must refuse when a diameter carries two groups — "
             "the v0.97.0 collision")):
        try:
            _bad()
            raise AssertionError(_why)
        except ValueError:
            pass
    assert abs(solver_of.BundleFactor - 0.8439) < 1e-9,         "the floor must be the worst group across ALL groups"

    _of_proxy.store_factor(solver_of, _StoredFactor)
    assert solver_of.SizeFactors == "",         "re-solving as a UNIFORM bundle must clear the stale per-group map — "         "leaving it would rate cables against a geometry no longer solved"

    coil_obj = coil.makeCoil(doc, obj, turns=42, current_a=2.5)
    # transmission line (v0.61, LPDA feeder): maker args land; LineLength
    # defaults to 0 (auto distance) and the shunt admittances to zero
    tl_obj = transmission_line.makeTransmissionLine(doc, obj, z0_ohm=73.0,
                                                    crossed=True)
    assert tl_obj.EMStudioType == "EMStudio::TransmissionLine"
    assert abs(float(tl_obj.Z0.getValueAs("Ohm")) - 73.0) < 1e-9
    assert tl_obj.Crossed is True
    assert abs(float(tl_obj.LineLength.getValueAs("m"))) < 1e-12, \
        "TransmissionLine LineLength must default to 0 (auto distance)"
    assert all(abs(getattr(tl_obj, p)) < 1e-12
               for p in ("Y1Real", "Y1Imag", "Y2Real", "Y2Imag")), \
        "TransmissionLine shunt admittances must default to 0"
    assert len(query.get_materials(obj)) == 1
    assert len(query.get_ports(obj)) == 1
    assert len(query.get_coils(obj)) == 1
    assert len(query.get_transmission_lines(obj)) == 1
    # ⚠ Assert WHICH solvers, not merely how many. A bare count says nothing
    # about what is there and has to be edited every time one is added — this
    # one silently guarded "4" until SolverOpenFOAM made it 5, and a count that
    # only ever gets bumped is not testing anything.
    _solver_types = {query.em_type(s) for s in query.get_solvers(obj)}
    assert _solver_types == {"EMStudio::SolverNEC2", "EMStudio::SolverElmer",
                             "EMStudio::SolverPalace", "EMStudio::SolverOpenEMS",
                             "EMStudio::SolverOpenFOAM"}, \
        "unexpected solver set in the analysis: {0}".format(sorted(_solver_types))
    # trace-aware mesh mode (v0.16.0) defaults to Auto — a no-op unless an MSL
    # port is present, so antenna analyses are unaffected.
    assert solver_oe.MicrostripMeshMode == "Auto", "MicrostripMeshMode default changed"
    assert coil_obj.Turns == 42
    assert abs(float(coil_obj.Current.getValueAs("A")) - 2.5) < 1e-9
    f1, f2, npts = analysis.Analysis.freq_range_hz(obj)
    assert f1 < f2 and npts > 1, "bad default frequency sweep"

    # Save/reload round-trip through a temp file.
    import tempfile

    path = os.path.join(tempfile.gettempdir(), "emstudio_smoke.FCStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    doc2 = FreeCAD.openDocument(path)
    restored = doc2.Objects[0]
    assert restored.EMStudioType == "EMStudio::Analysis", "type lost on reload"
    assert restored.Proxy is not None, "proxy not reattached on reload"
    FreeCAD.closeDocument(doc2.Name)
    try:
        os.remove(path)
    except OSError:
        pass


def _no_console_windows_on_spawn():
    """Every subprocess spawn passes creationflags (CREATE_NO_WINDOW).

    FreeCAD.exe is a GUI-subsystem process, so each console-subsystem child
    it spawns flashes a NEW black console over the viewport unless the spawn
    says creationflags=procutil.CREATE_NO_WINDOW. One NEC2 solve was three
    such windows; a user read it as "something is broken" (AJ, 2026-08-07).
    The constant is 0 off Windows, so there is no branching at call sites --
    which is what makes this statically checkable: EVERY spawn must carry it.
    """
    import glob
    import re

    bad = []
    for p in glob.glob(os.path.join(_ROOT, "emstudio", "**", "*.py"),
                       recursive=True):
        src = open(p, encoding="utf-8").read()
        for m in re.finditer(
                r"subprocess\.(Popen|run|check_output|check_call|call)\(",
                src):
            depth, i = 1, m.end()
            while depth and i < len(src):
                depth += {"(": 1, ")": -1}.get(src[i], 0)
                i += 1
            if "creationflags" not in src[m.start():i]:
                bad.append("{0}:{1}".format(
                    os.path.relpath(p, _ROOT),
                    src[:m.start()].count(chr(10)) + 1))
    assert not bad, (
        "subprocess spawns without creationflags (each pops a console "
        "window on Windows under the GUI): " + ", ".join(bad))


#: Modules that ask ``emstudio.geometry.kernel`` every shape question. Each
#: entry is a move proved byte-identical (every deck the shipped examples and
#: templates write, before vs after, on FreeCAD 0.21.2 and 1.1.4); the list
#: grows one module per move and never shrinks.
_KERNEL_ONLY = (
    "emstudio/geometry/kernel.py",
    "emstudio/solvers/palace/model.py",
    "emstudio/solvers/elmer/model.py",
    "emstudio/solvers/elmer/model3d.py",
    "emstudio/geometry/wire_extract.py",
    "emstudio/solvers/nec2/writer.py",
    "emstudio/solvers/openems/geometry.py",
    "emstudio/solvers/openems/writer.py",
    "emstudio/geometry/measure.py",
    # 2026-11-12: Antenna from Selection's feed rules and wire model, which
    # a program with no FreeCAD runs as they are.
    "emstudio/antenna/from_selection.py",
    # 2026-11-13: the isolation matrix (its wire ends read as the NEC-2
    # writer reads them; every line of the gates that drive it identical,
    # before vs after, on 0.21.2).
    "emstudio/cosite/isolation.py",
)
#: Top-level module names a kernel-only module may not import. Mesh/MeshPart
#: are FreeCAD's mesh modules (the openEMS STL path uses MeshPart).
_FREECAD_IMPORTS = frozenset(("FreeCAD", "FreeCADGui", "Part", "MeshPart", "Mesh"))


def _freecad_imports_in(src):
    """(line, name) of every FreeCAD import in ``src``, at ANY depth — the
    house style imports FreeCAD inside functions, so a module-level scan
    would see nothing. ``__import__("Part")`` counts too."""
    import ast

    hits = []
    for node in ast.walk(ast.parse(src)):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        elif isinstance(node, ast.Call) and getattr(node.func, "id", "") == "__import__" \
                and node.args and isinstance(node.args[0], ast.Constant):
            names = [str(node.args[0].value)]
        hits += [(node.lineno, n) for n in names
                 if n.split(".")[0] in _FREECAD_IMPORTS]
    return hits


def _geometry_seam_holds():
    """A module moved behind the geometry kernel never imports FreeCAD again,
    and the kernel's question list is closed.

    The kernel (``emstudio/geometry/kernel.py``) is the one place the solvers
    ask shape questions. A moved module that quietly re-imports ``Part`` for
    "just one call" re-opens the dependency the move removed, and nothing else
    would notice: every deck would still be byte-identical.
    """
    import inspect

    from emstudio.geometry import kernel, kernel_freecad

    # Negative control: the scanner must see an import buried in a function,
    # a from-import and an __import__ — and must NOT read FreeCADx as FreeCAD.
    planted = ("def f():\n    import Part\n"
               "from FreeCAD import Vector\n"
               "x = __import__('MeshPart')\n"
               "import FreeCADx\n")
    seen = sorted(n for _l, n in _freecad_imports_in(planted))
    assert seen == ["FreeCAD", "MeshPart", "Part"], \
        "import scanner is blind (control read {0})".format(seen)

    bad = []
    for rel in _KERNEL_ONLY:
        src = open(os.path.join(_ROOT, rel), encoding="utf-8").read()
        bad += ["{0}:{1} imports {2}".format(rel, line, name)
                for line, name in _freecad_imports_in(src)]
    assert not bad, ("a module behind the geometry kernel imports FreeCAD "
                     "directly — ask emstudio.geometry.kernel: " + ", ".join(bad))

    # The FreeCAD backend may import Part, but only inside a function: at
    # module level it would make the kernel unloadable without FreeCAD.
    import ast

    tree = ast.parse(open(inspect.getsourcefile(kernel_freecad), encoding="utf-8").read())
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    top_names = [a.name for n in top if isinstance(n, ast.Import) for a in n.names] + \
        [n.module for n in top if isinstance(n, ast.ImportFrom) and n.module]
    assert not [n for n in top_names if n.split(".")[0] in _FREECAD_IMPORTS], \
        "kernel_freecad imports FreeCAD at module level: {0}".format(top_names)

    # Any OTHER backend in this tree (emstudio/geometry/kernel_<name>.py; a
    # tree may have none). It may not touch FreeCAD at any depth, and at
    # module level it may import only __future__, math and emstudio — its own
    # kernel inside functions, as kernel_freecad does — so this check, and
    # CI, can load it without that kernel installed.
    import importlib

    backends = [kernel, kernel_freecad]
    geo = os.path.join(_ROOT, "emstudio", "geometry")
    for fn in sorted(os.listdir(geo)):
        if not (fn.startswith("kernel_") and fn.endswith(".py")) or fn == "kernel_freecad.py":
            continue
        src = open(os.path.join(geo, fn), encoding="utf-8").read()
        hits = _freecad_imports_in(src)
        assert not hits, "{0} imports FreeCAD: {1}".format(fn, hits)
        top = [n for n in ast.parse(src).body
               if isinstance(n, (ast.Import, ast.ImportFrom))]
        top_names = [a.name for n in top if isinstance(n, ast.Import) for a in n.names] + \
            [n.module for n in top if isinstance(n, ast.ImportFrom) and n.module]
        stray = [n for n in top_names
                 if n.split(".")[0] not in ("__future__", "math", "emstudio")]
        assert not stray, "{0} imports {1} at module level".format(fn, stray)
        backends.append(importlib.import_module("emstudio.geometry." + fn[:-3]))

    # ONE BACKEND PER PROCESS: naming the backend in use is a no-op, any other
    # raises. The process's backend is restored after, for the checks below.
    import types

    kernel._backend()
    saved = kernel._impl
    try:
        kernel._use(saved)
        try:
            kernel._use(types.ModuleType("another_kernel"))
        except RuntimeError:
            pass
        else:
            raise AssertionError("kernel._use let a second backend replace the first")
    finally:
        kernel._impl = saved

    # The question list is closed: kernel and each backend define exactly API.
    for mod in backends:
        public = sorted(n for n, f in vars(mod).items()
                        if inspect.isfunction(f) and not n.startswith("_")
                        and f.__module__ == mod.__name__)
        assert public == sorted(kernel.API), \
            "{0} defines {1}, kernel.API lists {2}".format(
                mod.__name__, public, sorted(kernel.API))

    # The forgiving reads the plain-python gates rely on (declared_ports hands
    # in stand-in shapes): a non-shape has no box and no solids, FreeCAD-free.
    assert kernel.bbox(object()) is None and kernel.solids(object()) == [], \
        "kernel.bbox/solids no longer forgive a non-shape"
    return "{0} modules kernel-only, {1} questions, {2} backend(s)".format(
        len(_KERNEL_ONLY), len(kernel.API), len(backends) - 1)


#: Modules a solver run reaches once it reads its COPY of the analysis
#: (``emstudio.model.snapshot``) instead of the document. Each entry is a
#: backend moved and proved byte-identical (the deck snapshot on FreeCAD 0.21.2
#: and 1.1.4, plus a mutant of the copy that moves that backend's decks and no
#: other's); the list grows one backend per move and never shrinks.
_MODEL_ONLY = (
    "emstudio/model/snapshot.py",
    "emstudio/solvers/palace/runner.py",
    "emstudio/solvers/elmer/runner.py",
    "emstudio/solvers/nec2/runner.py",
    "emstudio/solvers/openems/runner.py",
    # 2026-11-13: the isolation matrix's N drive runs — listed for the reach
    # scan only: it reads the LIVE analysis it is given (no snapshot is
    # taken, unlike the four backends' runs), through the copy's reader
    # (snapshot.freq_range_hz), and says its notes through solvers.console.
    "emstudio/cosite/isolation.py",
)
#: Where a run may still meet FreeCAD, each with the reason it is safe.
#: The geometry kernel's FreeCAD backend is the designed boundary: a run
#: without FreeCAD names another backend before its first shape question.
_FREECAD_BOUNDARY = {
    "emstudio/geometry/kernel_freecad.py":
        "the geometry kernel's FreeCAD backend (another is named with kernel._use)",
}
#: Functions that import FreeCAD unguarded but are never on a run's path.
#: (Empty since 2026-11-04: ``setup/solvers._params`` — the one entry — now
#: imports FreeCAD behind a try, falling back to ``PREFS_FILE``.)
_FREECAD_OFF_RUN = {}


def _freecad_reach(roots, read):
    """Every unguarded FreeCAD import reachable from ``roots`` through
    ``emstudio`` imports at ANY depth, as (chain, line, name).

    Static on purpose: a run's imports happen inside functions (the house
    style), so importing a module proves nothing about what calling it pulls
    in. The 2026-11-02 survey found exactly that: ``openems/writer.py`` imports
    ``objects.analysis`` — FreeCAD at module level — and a direct-import scan
    passed it. An import inside ``try`` whose handler catches ImportError or
    Exception degrades without FreeCAD and is not a reach; ``read(path)``
    returns a module's source or None."""
    import ast

    hits, seen = [], set()
    todo = [(r, (r,)) for r in roots]
    while todo:
        path, chain = todo.pop()
        if path in seen or path in _FREECAD_BOUNDARY:
            continue
        seen.add(path)
        src = read(path)
        if src is None:
            continue
        tree = ast.parse(src)
        guarded, owner = set(), {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Try) and any(
                    h.type is None or getattr(h.type, "id", "") in ("ImportError", "Exception",
                                                                    "ModuleNotFoundError")
                    for h in node.handlers):
                for inner in node.body:
                    for sub in ast.walk(inner):
                        guarded.add(id(sub))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for sub in ast.walk(node):
                    owner.setdefault(id(sub), node.name)
        pkg = path[:-len("/__init__.py")] if path.endswith("/__init__.py") \
            else path.rsplit("/", 1)[0]
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    parts = pkg.split("/")[:len(pkg.split("/")) - node.level + 1]
                    base = ".".join(parts + ([node.module] if node.module else []))
                mods = [base] + [base + "." + a.name for a in node.names]
            for m in mods:
                top = m.split(".")[0]
                if top in _FREECAD_IMPORTS:
                    if id(node) not in guarded and \
                            (path, owner.get(id(node))) not in _FREECAD_OFF_RUN:
                        hits.append((chain, node.lineno, m))
                    break               # one report per import statement
                elif top == "emstudio":
                    base = m.replace(".", "/")
                    for cand in (base + ".py", base + "/__init__.py"):
                        if read(cand) is not None:
                            todo.append((cand, chain + (cand,)))
                            break
    return hits


def _model_seam_holds():
    """A backend moved onto the run's copy of the analysis reaches FreeCAD
    nowhere — not directly, not through a module it imports, at any depth —
    except through the geometry kernel's FreeCAD backend."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def read(rel):
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            return None
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    # Negative control: a FreeCAD import two modules away, inside a function,
    # must be seen through a relative import; a guarded one must not be.
    fake = {"emstudio/a.py": "from . import b\n",
            "emstudio/b.py": "def f():\n    import Part\n",
            "emstudio/c.py": "def g():\n    try:\n        import FreeCAD\n"
                             "    except ImportError:\n        return ''\n"}
    got = _freecad_reach(["emstudio/a.py", "emstudio/c.py"], fake.get)
    assert [(c, n) for c, _l, n in got] == [(("emstudio/a.py", "emstudio/b.py"), "Part")], \
        "the reach scanner misread its control: {0}".format(got)

    for rel in _MODEL_ONLY:
        assert read(rel) is not None, "{0} is listed but missing".format(rel)
    bad = _freecad_reach(list(_MODEL_ONLY), read)
    assert not bad, "a run on the copy can reach FreeCAD: " + "; ".join(
        "{0} line {1} imports {2}".format(" -> ".join(c), l, n) for c, l, n in bad)
    return "{0} root(s), no FreeCAD reachable".format(len(_MODEL_ONLY))


#: The run path's dialogs: the progress/run code, the results dialog it
#: opens, Solver Setup (which finds the solvers a run needs), the
#: Pattern Frequencies choice Run asks first, the eigenmode results a
#: cavity run opens and the magnetics results an Elmer run opens. Importing
#: them must need no FreeCAD — their FreeCAD uses live inside functions or
#: behind an import shim. ``PySide`` counts: it is FreeCAD's own wrapper.
#: ⚠ IMPORT only: no button is clicked here. Without FreeCAD, the results
#: dialog's Show in 3D View and the magnetics dialog's Show Fields in 3D
#: draw into the view a program hands ``results_dialog.viewer`` (a program
#: with no FreeCAD has its own; its checks click them); with neither FreeCAD nor a
#: view, the results dialog does not offer it and the magnetics dialog's
#: fails on its FreeCAD import, as it always did.
_RUN_DIALOGS = ("emstudio/ui/run_gui.py", "emstudio/ui/results_dialog.py",
                "emstudio/ui/installer_dialog.py", "emstudio/ui/pattern_freq_dialog.py",
                "emstudio/ui/eigenmode_dialog.py", "emstudio/ui/magnetics_dialog.py")

#: The Tools dialogs that need no model: each opens on its own and computes
#: from what is typed into it — and the gap sweep's k(gap) plot
#: (``sweep_dialog``), opened with a finished sweep's curve. The same rule
#: holds for all of them: importing one must need no FreeCAD, AND no
#: function in it may import FreeCAD's Qt wrapper (``PySide``) or PySide2
#: unguarded: the import-time scan alone passed the Small-Antenna Designer
#: while it could not be BUILT without FreeCAD (two ``from PySide import
#: QtGui`` inside its methods, run only when the dialog is made). Grows as
#: each tool's FreeCAD ties are taken out. (The co-site calculator's "From
#: NEC2 matrix…" button reads a model: FreeCAD's active document, else the
#: one a program hands it — ``cosite_dialog.analysis_source``.) ``litz_dialog``
#: re-exports the Cable Designer under its old name, so it is listed with it.
_TOOL_DIALOGS = ("emstudio/ui/small_antenna_dialog.py", "emstudio/ui/link_dialog.py",
                 "emstudio/ui/coverage_dialog.py", "emstudio/ui/multistation_dialog.py",
                 "emstudio/ui/cosite_dialog.py", "emstudio/ui/cable_dialog.py",
                 "emstudio/ui/litz_dialog.py", "emstudio/ui/sweep_dialog.py")


def _import_time_freecad(roots, read):
    """Every unguarded FreeCAD (or ``PySide``) import that RUNS when ``roots``
    are imported, as (chain, line, name): module-level statements and class
    bodies — not function bodies, which run later — following module-level
    ``emstudio`` imports at any depth, ``from emstudio.X import a`` into
    ``X/a.py`` as well as ``X/__init__.py`` (the form the Pro dialogs import
    their engines in; a name that is no submodule finds no file and drops
    out). Guarded = inside a ``try`` whose handler catches ImportError /
    ModuleNotFoundError / Exception."""
    import ast

    names = _FREECAD_IMPORTS | {"PySide"}
    hits, seen = [], set()
    todo = [(r, (r,)) for r in roots]
    catches = ("ImportError", "ModuleNotFoundError", "Exception")

    def visit(stmts, guarded, path, chain):
        for node in stmts:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                continue                        # runs when CALLED, not on import
            if isinstance(node, ast.Try):
                g = guarded or any(h.type is None or getattr(h.type, "id", "") in catches
                                   for h in node.handlers)
                visit(node.body, g, path, chain)
                for h in node.handlers:
                    visit(h.body, guarded, path, chain)
                visit(node.orelse, guarded, path, chain)
                visit(node.finalbody, guarded, path, chain)
                continue
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module] if node.level == 0 else []
                if node.level == 0 and node.module.split(".")[0] == "emstudio":
                    # ``from emstudio.system import filters`` RUNS
                    # system/filters.py too, not only system/__init__.py —
                    # until 2026-11-15 the scan read just the package, so a
                    # FreeCAD import in an engine a dialog pulls in this way
                    # passed it (review, 2026-11-15: measured with a planted
                    # ``import FreeCAD`` in filters.py).
                    mods += [node.module + "." + a.name for a in node.names if a.name != "*"]
            for m in mods:
                if m.split(".")[0] in names and not guarded:
                    hits.append((chain, node.lineno, m))
                elif m.split(".")[0] == "emstudio":
                    base = m.replace(".", "/")
                    for cand in (base + ".py", base + "/__init__.py"):
                        if read(cand) is not None:
                            todo.append((cand, chain + (cand,)))
                            break
            for field in ("body", "orelse"):    # if / with / for / class bodies
                if isinstance(node, (ast.If, ast.With, ast.For, ast.While, ast.ClassDef)):
                    visit(getattr(node, field, []), guarded, path, chain)

    while todo:
        path, chain = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        src = read(path)
        if src is not None:
            visit(ast.parse(src).body, False, path, chain)
    return hits


def _run_dialogs_import_without_freecad():
    """The run path's dialogs import with no FreeCAD in the process."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def read(rel):
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            return None
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    # Negative control: an unguarded import one emstudio module away, and one
    # in a class body, are seen; one in a function or behind a shim is not.
    fake = {"emstudio/a.py": "import emstudio.b\ndef f():\n    import FreeCADGui\n",
            "emstudio/b.py": "class K:\n    from PySide import QtCore\n",
            "emstudio/c.py": "try:\n    import FreeCAD\nexcept ImportError:\n    FreeCAD = None\n"}
    got = _import_time_freecad(["emstudio/a.py", "emstudio/c.py"], fake.get)
    assert [(c, n) for c, _l, n in got] == [(("emstudio/a.py", "emstudio/b.py"), "PySide")], \
        "the import-time scanner misread its control: {0}".format(got)

    bad = _import_time_freecad(list(_RUN_DIALOGS), read)
    assert not bad, "importing a run dialog needs FreeCAD: " + "; ".join(
        "{0} line {1} imports {2}".format(" -> ".join(c), l, n) for c, l, n in bad)
    return "{0} module(s), no FreeCAD at import".format(len(_RUN_DIALOGS))


def _unguarded_qt_wrapper_imports(paths, read):
    """Every ``PySide`` or ``PySide2`` import in ``paths`` that no ``try``
    guards, at ANY depth — module level, class bodies, functions, methods,
    functions nested in them — as (path, line, name). A call of
    ``__import__`` or ``import_module`` with a literal name counts too, as
    does one of a name either is bound to in the file (``from importlib
    import import_module as im``; ``load = importlib.import_module``).

    Guarded = the import RUNS inside a ``try`` body whose first handler that
    catches it (ImportError / ModuleNotFoundError / Exception, or a bare
    ``except:``) does not itself raise. Not guarded, so:
      * an import in a handler, an ``else`` or a ``finally``;
      * the BODY of a function, method or lambda merely defined in a try
        body: it runs when CALLED, outside that try (what runs at the
        definition — decorators, default values — is inside it);
      * a try whose catching handler raises at its top level (``raise``,
        ``raise X from e``): the failure gets out. One that raises only on a
        condition — the house's "substitute or fail" — guards.

    The listed files only: what they import at module level is the
    import-time scan's to follow. Any depth, because a dialog's methods run
    when it is BUILT, and ``_import_time_freecad`` skips function bodies on
    purpose (they do not run on import). ``PySide`` is FreeCAD's own wrapper
    module and PySide2 is 0.21's binding under it: with no FreeCAD neither
    exists, so such an import guarded by nothing fails the moment its line
    runs."""
    import ast

    wrappers = ("PySide", "PySide2")
    catches = ("ImportError", "ModuleNotFoundError", "Exception")
    loader_names = ("__import__", "import_module")

    def catches_import(handler):
        if handler.type is None:
            return True                         # a bare ``except:`` catches it
        kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
        return any(getattr(k, "id", getattr(k, "attr", "")) in catches for k in kinds)

    def guards(try_node):
        # Python runs only the FIRST handler that matches, so that one
        # decides; a ``raise`` among its own statements lets the failure out.
        for h in try_node.handlers:
            if catches_import(h):
                return not any(isinstance(s, ast.Raise) for s in h.body)
        return False

    def runs_in(body):
        """The nodes that run when ``body`` runs: a function or lambda defined
        there contributes only what runs at its definition."""
        todo, out = list(body), []
        while todo:
            sub = todo.pop()
            out.append(sub)
            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                a = sub.args
                todo.extend(list(getattr(sub, "decorator_list", [])) + list(a.defaults)
                            + [d for d in a.kw_defaults if d is not None])
            else:
                todo.extend(ast.iter_child_nodes(sub))
        return out

    hits = []
    for path in paths:
        src = read(path)
        if src is None:
            continue
        tree = ast.parse(src)
        # The names an import function goes by in this file, followed until
        # nothing new is bound. Only a call with a literal "PySide…" name is
        # reported through them, so a name bound to something else as well
        # cannot make a false report of anything but such a call.
        loaders = set(loader_names)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in ("importlib", "builtins"):
                loaders.update(a.asname for a in node.names if a.asname and a.name in loader_names)
        grew = True
        while grew:
            grew = False
            for node in ast.walk(tree):
                if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                    v = node.value
                    if (isinstance(v, ast.Name) and v.id in loaders) or \
                            (isinstance(v, ast.Attribute) and v.attr in loader_names):
                        for t in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                            if isinstance(t, ast.Name) and t.id not in loaders:
                                loaders.add(t.id)
                                grew = True
        guarded = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Try) and guards(node):
                guarded.update(id(sub) for sub in runs_in(node.body))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                names = [node.module]
            elif isinstance(node, ast.Call) and node.args and \
                    isinstance(node.args[0], ast.Constant) and \
                    isinstance(node.args[0].value, str) and \
                    ((isinstance(node.func, ast.Name) and node.func.id in loaders)
                     or (isinstance(node.func, ast.Attribute) and node.func.attr in loader_names)):
                names = [node.args[0].value]
            for name in names:
                if name.split(".")[0] in wrappers and id(node) not in guarded:
                    hits.append((path, node.lineno, name))
                    break                       # one report per statement
    return sorted(hits)


def _tool_dialogs_import_without_freecad():
    """The Tools dialogs, and the gap sweep's k(gap) plot, import with no
    FreeCAD in the process, and nothing in them — not even a method run only
    when the dialog is built — imports FreeCAD's Qt wrapper unguarded."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def read(rel):
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            return None
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    # Negative control, line by line below: x.py — an unguarded wrapper import
    # in a method, and those in a function nested inside it (a statement and
    # an ``__import__``), are seen; the module's own shim and a guarded one in
    # a method are not; nor is one in a file that is imported but not listed
    # (y.py). z.py — what a try body does NOT guard. w.py — import_module
    # under other names.
    fake = {"emstudio/ui/x.py": (
                "try:\n"
                "    from PySide import QtWidgets\n"
                "except ImportError:\n"
                "    from PySide6 import QtWidgets\n"
                "import emstudio.ui.y\n"
                "class D(QtWidgets.QDialog):\n"
                "    def f(self):\n"
                "        from PySide import QtGui\n"                # 8: seen
                "        def g():\n"
                "            import PySide2.QtCore\n"               # 10: seen
                "            return __import__('PySide.QtSvg')\n"   # 11: seen
                "    def h(self):\n"
                "        try:\n"
                "            from PySide import QtGui\n"
                "        except ImportError:\n"
                "            QtGui = None\n"),
            "emstudio/ui/y.py": "def k():\n    from PySide import QtCore\n",
            "emstudio/ui/z.py": (
                "try:\n"
                "    import numpy\n"
                "    def helper():\n"
                "        from PySide import QtCore\n"               # 4: seen — runs when called
                "    class M:\n"
                "        def f(self):\n"
                "            from PySide import QtGui\n"            # 7: seen — a method's body
                "    probe = lambda: __import__('PySide.QtSvg')\n"  # 8: seen — a lambda's body
                "    def k(m=__import__('PySide.QtNetwork')):\n"    # 9: NOT — a default runs here
                "        return m\n"
                "except ImportError:\n"
                "    helper = M = probe = k = None\n"
                "try:\n"
                "    import numpy\n"
                "except ImportError:\n"
                "    from PySide import QtWidgets\n"                # 16: seen — in a handler
                "else:\n"
                "    from PySide import QtOpenGL\n"                 # 18: seen — in else
                "finally:\n"
                "    import PySide2\n"                              # 20: seen — in finally
                "def g():\n"
                "    try:\n"
                "        from PySide import QtXml\n"                # 23: seen — let out again
                "    except ImportError:\n"
                "        raise\n"
                "def g2():\n"
                "    try:\n"
                "        from PySide import QtSql\n"                # 28: seen — raised as another
                "    except ImportError as e:\n"
                "        raise RuntimeError('no') from e\n"
                "def g3():\n"
                "    try:\n"
                "        from PySide import QtTest\n"               # 33: seen — the FIRST handler
                "    except ImportError:\n"                         #     that catches it decides
                "        raise\n"
                "    except Exception:\n"
                "        pass\n"
                "def h(v):\n"
                "    try:\n"
                "        from PySide import QtHelp\n"               # 40: NOT — raises only on a
                "    except ImportError:\n"                         #     condition: substitute
                "        if v is None:\n"                           #     or fail, the house's
                "            raise\n"),                             #     shape
            "emstudio/ui/w.py": (
                "import importlib\n"
                "from importlib import import_module as im\n"
                "load = importlib.import_module\n"
                "again = load\n"
                "def f():\n"
                "    im('PySide.QtGui')\n"                          # 6: seen — another name
                "    load('PySide2.QtCore')\n"                      # 7: seen — bound to a name
                "    again('PySide.QtSvg')\n"                       # 8: seen — and bound on
                "    im('json')\n"                                  # 9: NOT — not a wrapper
                "    print('PySide.QtGui')\n")}                     # 10: NOT — not an import
    got = _unguarded_qt_wrapper_imports(["emstudio/ui/x.py", "emstudio/ui/z.py",
                                         "emstudio/ui/w.py"], fake.get)
    want = [("emstudio/ui/w.py", 6, "PySide.QtGui"), ("emstudio/ui/w.py", 7, "PySide2.QtCore"),
            ("emstudio/ui/w.py", 8, "PySide.QtSvg"),
            ("emstudio/ui/x.py", 8, "PySide"), ("emstudio/ui/x.py", 10, "PySide2.QtCore"),
            ("emstudio/ui/x.py", 11, "PySide.QtSvg")] + \
        [("emstudio/ui/z.py", n, m) for n, m in (
            (4, "PySide"), (7, "PySide"), (8, "PySide.QtSvg"), (16, "PySide"), (18, "PySide"),
            (20, "PySide2"), (23, "PySide"), (28, "PySide"), (33, "PySide"))]
    assert got == want, "the wrapper-import scanner misread its control: {0}".format(
        sorted(set(got) ^ set(want)))

    for rel in _TOOL_DIALOGS:
        # A listed file the scans cannot read would pass them unread.
        assert read(rel) is not None, "{0} is listed but missing".format(rel)
    bad = _import_time_freecad(list(_TOOL_DIALOGS), read)
    assert not bad, "importing a tool dialog needs FreeCAD: " + "; ".join(
        "{0} line {1} imports {2}".format(" -> ".join(c), l, n) for c, l, n in bad)
    bad = _unguarded_qt_wrapper_imports(list(_TOOL_DIALOGS), read)
    assert not bad, "a tool dialog imports FreeCAD's Qt wrapper unguarded: " + "; ".join(
        "{0} line {1} imports {2}".format(p, l, n) for p, l, n in bad)
    return "{0} module(s): no FreeCAD at import, no unguarded PySide".format(len(_TOOL_DIALOGS))


#: The Pro dialogs held to the same rule as ``_TOOL_DIALOGS``: importing one
#: needs no FreeCAD, and nothing in it names FreeCAD's Qt wrapper unguarded —
#: so a program can show it with no FreeCAD in the process (each grows the
#: list as its FreeCAD ties are taken out; inside FreeCAD each keeps doing
#: exactly what it did). A list of its own, NOT ``_TOOL_DIALOGS``: these
#: files are Pro-only, absent from the free export by manifest, and that
#: check fails on a listed file that is missing — in the free tree it would
#: fail for ever.
_PRO_DIALOGS = ("emstudio/ui/filter_dialog.py",
                "emstudio/ui/matching_dialog.py",
                "emstudio/ui/rfdf_dialog.py",
                "emstudio/ui/array_dialog.py",
                "emstudio/ui/assistant_dock.py")

#: Pro modules that are no dialog but that a listed dialog reaches, and that
#: declare hooks of their own (phase 5g step 5: the assistant's tools and
#: retrieval, which the Assistant dock calls) — their hooks held as the
#: dialogs' are (``_PRO_HOOK_DEFAULTS``), and present or absent with them:
#: both are Pro-only by manifest. Not scanned as dialogs: the dock's import
#: scan already follows its imports into them.
_PRO_HOOK_MODULES = ("emstudio/assistant/tools.py",
                     "emstudio/assistant/retrieval.py")

#: The module-level hooks each listed Pro dialog declares, by file: each
#: hook's name and the default it must hold AS WRITTEN, in source text
#: ("None") — compared with its one module-level assignment, read from the
#: source (never imported: a Pro dialog may import FreeCAD's wrapper first).
#: A hook is what a program with no FreeCAD sets before it opens the dialog;
#: set at import time, or given another default, it would be live inside
#: FreeCAD too, where nothing sets it and the dialog must do exactly what it
#: always did. Every file listed above has an entry (empty: it declares none).
_PRO_HOOK_DEFAULTS = {
    "emstudio/ui/filter_dialog.py": {},
    # The live source's analysis and its refusal's words (phase 5g, step 3).
    "emstudio/ui/matching_dialog.py": {"analysis_source": "None", "analysis_words": "None"},
    "emstudio/ui/rfdf_dialog.py": {},
    "emstudio/ui/array_dialog.py": {},
    "emstudio/ui/assistant_dock.py": {"document_summary": "None", "words": "None"},
    "emstudio/assistant/tools.py": {"withheld": "frozenset()", "document_source": "None",
                                    "words": "None"},
    "emstudio/assistant/retrieval.py": {"corpus_root": "None", "corpus_files": "None"},
}


def _hook_default_problems(rel, src, declared):
    """What is wrong with ``rel``'s module-level hooks against ``declared``
    (``{name: the default's source text}``), as a list of words — empty
    when every declared name is written exactly ONCE by the code that runs
    at import, to the declared default by STRUCTURE (its syntax tree:
    ``None`` is not ``0``, nor ``False``, nor a call that returns None), and
    no function writes it (``global``). "Runs at import": module-level
    statements and every block nested in them — an ``if``, a ``try`` and its
    handlers, a loop, a ``with`` — but no function or class body; so a hook
    given a value in a module-level ``try`` (set at import time) is a second
    write. An augmented assignment, an import ``as`` the name or a loop
    over it counts as a write too."""
    import ast

    tree = ast.parse(src)
    problems = []
    written = {}

    def visit(stmts):
        for node in stmts:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue                        # runs when CALLED, not on import
            targets = []
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, (ast.AnnAssign, ast.AugAssign, ast.For, ast.AsyncFor)):
                targets = [node.target]
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                targets = [ast.Name(id=(a.asname or a.name).split(".")[0]) for a in node.names]
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                targets = [i.optional_vars for i in node.items if i.optional_vars is not None]
            for t in targets:
                for n in ast.walk(t):
                    if isinstance(n, ast.Name) and n.id in declared:
                        written.setdefault(n.id, []).append(node)
            for field in ("body", "orelse", "finalbody"):
                visit(getattr(node, field, None) or [])
            for h in getattr(node, "handlers", None) or []:
                visit(h.body)

    visit(tree.body)
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            for name in node.names:
                if name in declared:
                    problems.append("{0}: line {1} writes {2} from a function (global)".format(
                        rel, node.lineno, name))
    for name, default in sorted(declared.items()):
        nodes = written.get(name, [])
        if len(nodes) != 1:
            problems.append("{0}: {1} is assigned {2} time(s) at module level, not once".format(
                rel, name, len(nodes)))
            continue
        node = nodes[0]
        want = ast.dump(ast.parse(default, mode="eval").body, include_attributes=False)
        value = node.value if isinstance(node, (ast.Assign, ast.AnnAssign)) else None
        if value is None or isinstance(node, ast.AugAssign) \
                or ast.dump(value, include_attributes=False) != want:
            # The offending text as written: ``ast.get_source_segment``
            # (Python 3.8), never ``ast.unparse`` (3.9) — this check runs in
            # the free tree too, and FreeCAD 0.21's Windows build bundles
            # Python 3.8 (review, 2026-11-15).
            shown = ast.get_source_segment(src, node if value is None else value) \
                or ast.dump(node if value is None else value)
            problems.append("{0}: line {1} sets {2} to {3}, not its default {4}".format(
                rel, node.lineno, name, shown, default))
    return problems


def _pro_dialogs_import_without_freecad():
    """The Pro dialogs in ``_PRO_DIALOGS`` import with no FreeCAD in the
    process, nothing in them names FreeCAD's Qt wrapper unguarded, and their
    module-level hooks hold their declared defaults — or, in a tree with NONE
    of them (the free export: Pro-only by manifest), the check stands down,
    saying so."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def read(rel):
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            return None
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    # Planted controls, each scanner on the shape a Pro dialog had before its
    # FreeCAD ties came out: a module-level FreeCAD import, then the wrapper
    # with a PySide2 fallback (one module away too, by ``import emstudio.ui.q``
    # and by ``from emstudio.ui import r`` — the form the dialogs import their
    # engines in). Both scans must see theirs, and neither may see the shim
    # or an import inside a function. The wrapper scan reads every module the
    # import-time scan REACHED (``reached``): an engine with a PySide2
    # fallback blocks the dialog in a process without FreeCAD exactly as the
    # dialog's own would.
    fake = {"emstudio/ui/p.py": (
                "import os\n"
                "import FreeCAD\n"                                  # 2: import-time
                "try:\n"
                "    from PySide import QtWidgets\n"
                "except ImportError:\n"
                "    from PySide2 import QtWidgets\n"               # 6: wrapper, unguarded
                "import emstudio.ui.q\n"
                "from emstudio.ui import r\n"                       # 8: the engines' form
                "def say(text):\n"
                "    try:\n"
                "        import FreeCAD\n"
                "    except ImportError:\n"
                "        return\n"),
            "emstudio/ui/q.py": "from PySide import QtCore\n",       # 1: one module away
            "emstudio/ui/r.py": ("import Part\n"                     # 1: through ``from … import r``
                                 "try:\n    from PySide import QtCore\n"
                                 "except ImportError:\n    from PySide2 import QtCore\n")}  # 5

    def reader(table, into):
        """``table``'s read, noting each file it returns (in order, once)."""
        def read_noting(rel):
            src = table(rel)
            if src is not None and rel not in into:
                into.append(rel)
            return src
        return read_noting
    reached = []
    got = _import_time_freecad(["emstudio/ui/p.py"], reader(fake.get, reached))
    want = [(("emstudio/ui/p.py",), 2, "FreeCAD"),
            (("emstudio/ui/p.py", "emstudio/ui/q.py"), 1, "PySide"),
            (("emstudio/ui/p.py", "emstudio/ui/r.py"), 1, "Part")]
    assert sorted(got) == sorted(want), \
        "the import-time scanner misread its Pro control: {0}".format(got)
    got = _unguarded_qt_wrapper_imports(reached, fake.get)
    assert got == [("emstudio/ui/p.py", 6, "PySide2"), ("emstudio/ui/q.py", 1, "PySide"),
                   ("emstudio/ui/r.py", 5, "PySide2")], \
        "the wrapper-import scanner misread its Pro control: {0}".format(got)
    # ...and the hook reader: hooks at their defaults pass (a None and a
    # frozenset() as written; a function's own local of the same name is not
    # the hook); one set by a call, set twice, given a value of another
    # type, augmented, set again at import time in a module-level try,
    # written from a function, or declared but never assigned — each is seen.
    good = ("source = None\nwithheld = frozenset()\n"
            "def f():\n    source = 1\n    return source\n")
    assert not _hook_default_problems("g.py", good, {"source": "None",
                                                     "withheld": "frozenset()"}), \
        "the hook reader refused hooks at their defaults"
    for src, why in (("source = make()\n", "set by a call"),
                     ("source = None\nsource = None\n", "set twice"),
                     ("source = 0\n", "of another type"),
                     ("source = False\n", "of another type"),
                     ("source: object = None\nsource += 1\n", "augmented"),
                     ("source = None\ntry:\n    import FreeCAD\nexcept ImportError:\n"
                      "    source = make\n", "set at import time in a try"),
                     ("source = None\ndef f():\n    global source\n    source = 1\n",
                      "written from a function"),
                     ("words = None\n", "never assigned")):
        assert _hook_default_problems("b.py", src, {"source": "None"}), \
            "the hook reader passed a hook {0}".format(why)

    # Every file whose hooks are held: the dialogs, then the modules they reach.
    held = list(_PRO_DIALOGS) + list(_PRO_HOOK_MODULES)
    assert set(_PRO_HOOK_DEFAULTS) == set(held), (
        "_PRO_HOOK_DEFAULTS must have an entry (empty if it declares none) for exactly the "
        "files of _PRO_DIALOGS and _PRO_HOOK_MODULES: {0} vs {1}".format(
            sorted(_PRO_HOOK_DEFAULTS), sorted(held)))
    present = [rel for rel in held if read(rel) is not None]
    # Which tree this is, from a file only the PRO tree has — the exporter
    # (``tools/export_free.py``, denied by the free manifest; proved below) —
    # never from the listed files themselves: a Pro tree that has lost or
    # renamed one must FAIL "listed but missing", not stand down in the free
    # tree's words (review, 2026-11-15: a renamed filter dialog printed the
    # free tree's line and passed).
    pro_tree = read("tools/export_free.py") is not None
    if not present and not pro_tree:
        # The free export DENIES these files (the Pro zip carries them), so
        # here the check's subject is absent BY MANIFEST — the one shape in
        # which it may stand down. In the Pro tree, below, the deny is PROVED.
        _log("       (free tree: the {0} Pro dialog(s) and {1} module(s) they reach are "
             "manifest-denied — the Pro zip carries them)".format(len(_PRO_DIALOGS),
                                                                 len(_PRO_HOOK_MODULES)))
        return "stood down: no Pro dialog in this tree"
    # In the Pro tree every listed file must be there: a Pro dialog lost, or
    # one listed before it exists, is never a reason to scan fewer. (A free
    # tree holding some of them is no tree that ships, and fails here too.)
    assert len(present) == len(held), "listed but missing: {0}".format(
        ", ".join(rel for rel in held if rel not in present))
    assert pro_tree, ("the Pro dialogs are here but the exporter is not: no tree that "
                      "ships looks like this")
    # The free tree's stand-down above is true only while the free export
    # leaves every listed file — and the exporter it reads the tree by — out
    # by a DENY (an include merely not matching them could be undone by a
    # later glob): asked of the exporter's own plan(), the function the
    # export runs, given these files.
    marked = list(held) + ["tools/export_free.py"]
    sys.path.insert(0, os.path.join(root, "tools"))
    try:
        import export_free as _ef
        _denied = dict(_ef.plan(_ef._load_manifest(_ef.MANIFEST), marked)[1])
    finally:
        sys.path.pop(0)
    assert all(rel in _denied for rel in marked), (
        "not denied by the free manifest (the free-tree stand-down would be false): "
        "{0}".format(", ".join(rel for rel in marked if rel not in _denied)))
    reached = []
    bad = _import_time_freecad(list(_PRO_DIALOGS), reader(read, reached))
    assert not bad, "importing a Pro dialog needs FreeCAD: " + "; ".join(
        "{0} line {1} imports {2}".format(" -> ".join(c), l, n) for c, l, n in bad)
    bad = _unguarded_qt_wrapper_imports(reached, read)
    assert not bad, "a Pro dialog (or a module it imports) names FreeCAD's Qt wrapper " \
        "unguarded: " + "; ".join("{0} line {1} imports {2}".format(p, l, n) for p, l, n in bad)
    hooks = []
    for rel in held:
        hooks += _hook_default_problems(rel, read(rel), _PRO_HOOK_DEFAULTS[rel])
    assert not hooks, "a Pro module's hook is not at its default: " + "; ".join(hooks)
    return "{0} module(s), {1} file(s) read: no FreeCAD at import, no unguarded PySide, {2} " \
           "hook(s) at their defaults (in {3} file(s))".format(
               len(_PRO_DIALOGS), len(reached), sum(len(v) for v in _PRO_HOOK_DEFAULTS.values()),
               len(held))


def _old_colormap_calls(paths, read):
    """Every reach in ``paths`` for the colour-map call matplotlib 3.11
    removed, as (path, line, True) when it is the FALLBACK of a colour-map
    shim, (path, line, False) when it is not:
      * ``from matplotlib.cm import get_cmap`` (under any alias);
      * every attribute ``get_cmap`` — called or not: ``f = cm.get_cmap``
        and ``def g(fn=mcm.get_cmap)`` reach it too — whose base is not
        ``pyplot`` / ``plt`` or ``colormaps``: ``pyplot.get_cmap`` and
        ``matplotlib.colormaps.get_cmap`` are still there in 3.11.2 (and
        ``kml.py`` uses the first), so they are not reported.

    The fallback, under the guarded-``try`` rules of
    ``_unguarded_qt_wrapper_imports`` (what RUNS where; the first handler
    that catches decides; a handler that raises guards nothing) applied to
    the fallback's own place, the handler: the reach RUNS in the body of a
    try's first handler that catches the ImportError ``from matplotlib
    import colormaps`` raises on a matplotlib older than 3.5 — ``except
    ImportError`` / ``Exception`` / ``BaseException`` or a bare ``except:``
    — the handler does not itself raise, and that import is the ONLY
    ImportError the try's body can raise: the one import that runs there is
    ``from matplotlib import colormaps`` alone (no other name, no other
    import), and every call that runs there is made on something taken from
    ``colormaps`` (``colormaps["jet"].copy()``). So NOT a fallback:
      * a reach anywhere else — the try's own body included, where 3.11's
        AttributeError is not caught;
      * under ``except ModuleNotFoundError``: that import fails with "cannot
        import name", a plain ImportError, so such a handler never runs for
        it (the next handler that catches it decides);
      * in a later handler than the first that catches it (never runs);
      * in a try whose body imports anything else, or calls anything not
        taken from ``colormaps`` (its handler runs on 3.11 whenever that
        fails);
      * the BODY of a function or lambda defined in the handler: it runs
        when CALLED, outside the handler;
      * in a handler that raises at its top level: no fallback, the failure
        gets out.
    A shim of another shape (``except AttributeError`` around
    ``matplotlib.colormaps``, a flag set by the import) is reported too, on
    purpose: ONE shape for the whole folder, the results dialog's."""
    import ast

    catches = ("ImportError", "Exception", "BaseException")
    allowed_bases = ("pyplot", "plt", "colormaps")

    def catches_import(handler):
        if handler.type is None:
            return True                         # a bare ``except:``
        kinds = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
        return any(getattr(k, "id", getattr(k, "attr", "")) in catches for k in kinds)

    def runs_in(body):
        """The nodes that run when ``body`` runs: a function or lambda defined
        there contributes only what runs at its definition."""
        todo, out = list(body), []
        while todo:
            sub = todo.pop()
            out.append(sub)
            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                a = sub.args
                todo.extend(list(getattr(sub, "decorator_list", [])) + list(a.defaults)
                            + [d for d in a.kw_defaults if d is not None])
            else:
                todo.extend(ast.iter_child_nodes(sub))
        return out

    def from_colormaps(node):
        """Whether ``node`` is ``colormaps``, or taken from it by item and
        attribute (``colormaps["jet"]``, ``colormaps["jet"].copy``)."""
        while isinstance(node, (ast.Attribute, ast.Subscript, ast.Call)):
            node = node.func if isinstance(node, ast.Call) else node.value
        return isinstance(node, ast.Name) and node.id == "colormaps"

    def only_colormaps_import(body):
        nodes = runs_in(body)
        imports = [n for n in nodes if isinstance(n, (ast.Import, ast.ImportFrom))]
        calls = [n for n in nodes if isinstance(n, ast.Call)]
        return (len(imports) == 1 and isinstance(imports[0], ast.ImportFrom)
                and imports[0].module == "matplotlib" and not imports[0].level
                and [a.name for a in imports[0].names] == ["colormaps"]
                and all(from_colormaps(c.func) for c in calls))

    def base_name(attr):
        v = attr.value
        return v.id if isinstance(v, ast.Name) else v.attr if isinstance(v, ast.Attribute) else None

    found = []
    for path in paths:
        src = read(path)
        if src is None:
            continue
        tree = ast.parse(src)
        fallback = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Try) and only_colormaps_import(node.body):
                # Python runs only the FIRST handler that matches.
                first = next((h for h in node.handlers if catches_import(h)), None)
                if first is not None and not any(isinstance(s, ast.Raise) for s in first.body):
                    fallback.update(id(sub) for sub in runs_in(first.body))
        for node in ast.walk(tree):
            reach = (isinstance(node, ast.ImportFrom) and node.module == "matplotlib.cm"
                     and any(a.name == "get_cmap" for a in node.names)) or \
                    (isinstance(node, ast.Attribute) and node.attr == "get_cmap"
                     and base_name(node) not in allowed_bases)
            if reach:
                found.append((path, node.lineno, id(node) in fallback))
    return sorted(found)


def _ui_colormaps_survive_matplotlib_3_11():
    """No dialog in emstudio/ui reaches for the colour-map call matplotlib
    3.11 removed (``cm.get_cmap``), except as the fallback for a matplotlib
    older than 3.5 (``try: from matplotlib import colormaps`` / ``except
    ImportError:``) — the shape the results and Cable Designer dialogs
    already have. With 3.11 such a call broke the whole results dialog, and
    the area coverage map (it draws while it is built) could not open at
    all."""
    import glob

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def read(rel):
        p = os.path.join(root, rel)
        if not os.path.isfile(p):
            return None
        with open(p, encoding="utf-8") as fh:
            return fh.read()

    # Negative control. Seen: the old call at function level; in the try's
    # own body; under a handler that cannot catch the import's ImportError;
    # the name imported from matplotlib.cm (aliased too) and a bound or
    # default-argument reference never called; under a try that imports
    # something else (another module, or another name beside colormaps) or
    # calls something not from colormaps; in a lambda the handler only
    # defines; in a handler that raises; in a handler after the first that
    # catches. Not seen as removed: pyplot's and colormaps' own get_cmap.
    # Accepted as fallbacks: the house shape, behind a ModuleNotFoundError
    # handler (which a plain ImportError passes), with matplotlib.cm imported
    # inside the handler as the Cable Designer does, and with get_cmap
    # imported there.
    fake = {"emstudio/ui/x.py": (
                "import matplotlib\n"                                   # 1
                "from matplotlib.cm import get_cmap\n"                  # 2 seen
                "from matplotlib.cm import get_cmap as gc\n"            # 3 seen
                "import matplotlib.pyplot as plt\n"                     # 4
                "def a():\n"                                            # 5
                "    return matplotlib.cm.get_cmap('jet').copy()\n"    # 6 seen
                "def b():\n"                                            # 7
                "    try:\n"                                            # 8
                "        cmap = cm.get_cmap('jet')\n"                   # 9 seen
                "    except ImportError:\n"                             # 10
                "        cmap = None\n"                                 # 11
                "def c():\n"                                            # 12
                "    try:\n"                                            # 13
                "        from matplotlib import colormaps\n"            # 14
                "        cmap = colormaps['jet'].copy()\n"              # 15
                "    except ImportError:\n"                             # 16
                "        cmap = matplotlib.cm.get_cmap('jet').copy()\n"  # 17 fallback
                "def d():\n"                                            # 18
                "    try:\n"                                            # 19
                "        from matplotlib import colormaps\n"            # 20
                "    except ModuleNotFoundError:\n"                     # 21
                "        cmap = mcm.get_cmap('inferno')\n"              # 22 seen
                "def e():\n"                                            # 23
                "    f = cm2.get_cmap\n"                                # 24 seen
                "    def g(fn=mcm.get_cmap):\n"                         # 25 seen
                "        return fn('jet')\n"                            # 26
                "    return plt.get_cmap('RdYlGn'), matplotlib.colormaps.get_cmap('jet')\n"  # 27
                "def f():\n"                                            # 28
                "    try:\n"                                            # 29
                "        import foo\n"                                  # 30
                "    except ImportError:\n"                             # 31
                "        cmap = cm.get_cmap('jet')\n"                   # 32 seen
                "def g():\n"                                            # 33
                "    try:\n"                                            # 34
                "        from matplotlib import colormaps, not_there\n"  # 35
                "    except ImportError:\n"                             # 36
                "        cmap = cm.get_cmap('jet')\n"                   # 37 seen
                "def h():\n"                                            # 38
                "    try:\n"                                            # 39
                "        from matplotlib import colormaps\n"            # 40
                "        cmap = build(colormaps)\n"                     # 41
                "    except ImportError:\n"                             # 42
                "        cmap = cm.get_cmap('jet')\n"                   # 43 seen
                "def i():\n"                                            # 44
                "    try:\n"                                            # 45
                "        from matplotlib import colormaps\n"            # 46
                "    except ImportError:\n"                             # 47
                "        later = lambda: cm.get_cmap('jet')\n"          # 48 seen
                "def j():\n"                                            # 49
                "    try:\n"                                            # 50
                "        from matplotlib import colormaps\n"            # 51
                "    except ImportError:\n"                             # 52
                "        cmap = cm.get_cmap('jet')\n"                   # 53 seen
                "        raise\n"                                       # 54
                "def k():\n"                                            # 55
                "    try:\n"                                            # 56
                "        from matplotlib import colormaps\n"            # 57
                "    except Exception:\n"                               # 58
                "        cmap = None\n"                                 # 59
                "    except ImportError:\n"                             # 60
                "        cmap = cm.get_cmap('jet')\n"                   # 61 seen
                "def m():\n"                                            # 62
                "    try:\n"                                            # 63
                "        from matplotlib import colormaps\n"            # 64
                "    except ModuleNotFoundError:\n"                     # 65
                "        cmap = None\n"                                 # 66
                "    except (ValueError, ImportError):\n"               # 67
                "        from matplotlib import cm as mcm\n"            # 68
                "        cmap = mcm.get_cmap('inferno')\n"              # 69 fallback
                "def n():\n"                                            # 70
                "    try:\n"                                            # 71
                "        from matplotlib import colormaps\n"            # 72
                "        base = colormaps['tab10']\n"                   # 73
                "    except ImportError:\n"                             # 74
                "        from matplotlib.cm import get_cmap as old\n"   # 75 fallback
                "        base = old('tab10')\n")}                       # 76
    got = _old_colormap_calls(["emstudio/ui/x.py"], fake.get)
    want = [("emstudio/ui/x.py", line, ok) for line, ok in (
        (2, False), (3, False), (6, False), (9, False), (17, True), (22, False), (24, False),
        (25, False), (32, False), (37, False), (43, False), (48, False), (53, False),
        (61, False), (69, True), (75, True))]
    assert got == want, "the colour-map scanner misread its control: {0}".format(got)

    paths = sorted(os.path.relpath(p, root).replace(os.sep, "/")
                   for p in glob.glob(os.path.join(root, "emstudio", "ui", "*.py")))
    # An empty glob would pass every file it did not read.
    assert len(paths) > 10, "emstudio/ui holds only {0} .py file(s)?".format(len(paths))
    calls = _old_colormap_calls(paths, read)
    bad = [(p, l) for p, l, ok in calls if not ok]
    assert not bad, "the colour-map call matplotlib 3.11 removed, outside an older " \
        "matplotlib's fallback: " + "; ".join("{0} line {1}".format(p, l) for p, l in bad)
    kept = sorted(set(p for p, _l, ok in calls if ok))
    return "{0} file(s) in emstudio/ui; get_cmap only as the pre-3.5 fallback ({1} in {2})".format(
        len(paths), len(calls), ", ".join(os.path.basename(p) for p in kept))


def _itu_install_words():
    """The ITU-R maps' "not installed" text (``itu_maps.missing_message``):
    with ``install_how`` unset — inside FreeCAD nothing sets it — it still
    names the installer call a person types into FreeCAD's Python console,
    the Recommendation's download address and the maps folder; a program
    with no such console that sets ``install_how`` gets back EXACTLY what
    its callable returns, for the model exactly as given (the vendored
    engines pass "P452" / "P2001", the link-budget dialog "p452" / "p2001").
    The attribute is put back as it was found."""
    from emstudio.coverage import itu_maps as im

    saved = im.install_how
    try:
        im.install_how = None
        for model, call, url in (("P452", "install_p452_maps()", im.P452_ZIP_URL),
                                 ("P2001", "install_p2001_maps()", im.P2001_ZIP_URL)):
            text = im.missing_message(model)
            assert call in text and url in text and im.maps_dir() in text, \
                "{0}: the default text lost its install call, address or folder: {1}".format(
                    model, text)
        # The dialog's lower-case key keeps the install call too (its address
        # is the bare "itu.int": the dialog's own wording, unchanged here).
        assert "install_p452_maps()" in im.missing_message("p452"), \
            "the link-budget dialog's lower-case key lost the install call"
        given = []

        def how(model):
            given.append(model)
            return "<{0}: installed some other way>".format(model)

        im.install_how = how
        for model in ("P452", "p2001"):
            got = im.missing_message(model)
            assert got == "<{0}: installed some other way>".format(model), \
                "install_how's words were not returned unchanged for {0}: {1!r}".format(model, got)
        assert given == ["P452", "p2001"], \
            "install_how was not given the model exactly as asked: {0!r}".format(given)
    finally:
        im.install_how = saved
    assert im.install_how is saved, "install_how was not put back"
    return "default text names the call and address; a set install_how is returned unchanged"


#: The questions that start a source build or a guided install, or abort a
#: running build: their default must be No (found 2026-11-21). The count per
#: file is held too, so a new question there is looked at rather than passed
#: by default. (A program that shows the licence dialog without FreeCAD holds
#: its own Remove-key question to No in its own check.)
_QUESTIONS_DEFAULT_NO = {"emstudio/ui/installer_dialog.py": 5}


def _question_defaults(sources):
    """``sources``: {repo-relative path: text}. Every ``QMessageBox.question``
    call found — dotted (``QtWidgets.QMessageBox.question``) or bare
    (``QMessageBox.question``); an alias of the class is not followed — as
    (path, line, default): the default the call names (its fifth positional
    argument or ``defaultButton=``), as source text, or None. The text comes
    from ``ast.get_source_segment`` (Python 3.8), never ``ast.unparse`` (3.9):
    this check runs in the free tree too, under FreeCAD 0.21's Python 3.8."""
    import ast

    def is_qmessagebox(value):
        return (isinstance(value, ast.Attribute) and value.attr == "QMessageBox") or \
            (isinstance(value, ast.Name) and value.id == "QMessageBox")

    out = []
    for rel, text in sorted(sources.items()):
        for node in ast.walk(ast.parse(text, rel)):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "question" and is_qmessagebox(node.func.value)):
                default = node.args[4] if len(node.args) >= 5 else next(
                    (k.value for k in node.keywords if k.arg == "defaultButton"), None)
                out.append((rel, node.lineno, None if default is None
                            else ast.get_source_segment(text, default)))
    return out


def _question_problems(calls):
    unnamed = ["{0}:{1}".format(p, n) for p, n, d in calls if d is None]
    wrong = ["{0}:{1} ({2})".format(p, n, d) for p, n, d in calls
             if p in _QUESTIONS_DEFAULT_NO and d is not None and not d.endswith(".No")]
    counts = {p: sum(1 for q, _n, _d in calls if q == p) for p in _QUESTIONS_DEFAULT_NO}
    return unnamed, wrong, counts


def _questions_name_their_default():
    """Every QMessageBox.question in emstudio names its default button, and
    the ones that start a build or an install, or abort one, default to No.
    With none named, Qt makes the FIRST button of the box's order the
    default — Yes on Windows and KDE — so a stray Enter started a guided
    install or a source build (measured 2026-11-21: six such questions; the
    others name theirs on purpose — No, Yes for the analysis the user has
    just asked for, Cancel)."""
    sources = {}
    for dirpath, _dirs, files in os.walk(os.path.join(_ROOT, "emstudio")):
        if "__pycache__" in dirpath:
            continue
        for f in files:
            if f.endswith(".py"):
                path = os.path.join(dirpath, f)
                rel = os.path.relpath(path, _ROOT).replace(os.sep, "/")
                with open(path, encoding="utf-8") as fh:
                    sources[rel] = fh.read()
    calls = _question_defaults(sources)
    unnamed, wrong, counts = _question_problems(calls)
    # A file absent from this tree holds nothing.
    expected = {p: n for p, n in _QUESTIONS_DEFAULT_NO.items() if p in sources}
    assert calls and not unnamed and not wrong and \
        all(counts[p] == n for p, n in expected.items()), \
        "questions with no default {0}; not No {1}; per file {2} (expected {3})".format(
            unnamed, wrong, counts, expected)
    # Negative controls, planted in copies, each seen as ITS fault: a default
    # removed; a default of Yes where No is required; a new question added
    # to a must-be-No file (the count). Each plant must take, or the control
    # would pass testing nothing.
    rel = "emstudio/ui/installer_dialog.py"
    if rel in sources:
        src = sources[rel]
        tail = ("QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,\n"
                "            QtWidgets.QMessageBox.No)")
        assert src.count(tail) >= 1, "a control's plant site moved"
        dropped = dict(sources, **{rel: src.replace(
            tail, "QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)", 1)})
        yes = dict(sources, **{rel: src.replace(
            tail, tail[:-len("No)")] + "Yes)", 1)})
        extra = dict(sources, **{rel: src + (
            "\n\ndef _extra(self):\n    return QtWidgets.QMessageBox.question("
            "self, 'x', 'y', QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,"
            " QtWidgets.QMessageBox.No)\n")})
        for what, planted, seen in (
                ("a default dropped", dropped, lambda u, w, c: bool(u)),
                ("a default of Yes", yes, lambda u, w, c: bool(w)),
                ("a question added", extra, lambda u, w, c: c[rel] != expected[rel])):
            u, w, c = _question_problems(_question_defaults(planted))
            assert seen(u, w, c), "the control '{0}' was not seen: {1} {2} {3}".format(
                what, u, w, c)
    # The Windows OpenFOAM route box is a box of its own (three buttons, so
    # not a QMessageBox.question): its default is Cancel since 2026-11-25 —
    # it was "Install native", so one stray Enter after Install… started a
    # ~200 MB download and an installer. Held from source, with its control.
    def route_default(text):
        import ast
        fns = [n for n in ast.walk(ast.parse(text))
               if isinstance(n, ast.FunctionDef) and n.name == "_openfoam_install"]
        return [ast.get_source_segment(text, c.args[0])
                for f in fns for c in ast.walk(f)
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
                and c.func.attr == "setDefaultButton" and c.args]
    route = ""
    if rel in sources:
        want = "box.addButton(QtWidgets.QMessageBox.Cancel)"
        got = route_default(sources[rel])
        assert got == [want], \
            "the Windows OpenFOAM route box's default is {0}, not Cancel".format(got)
        assert route_default(sources[rel].replace(
            "box.setDefaultButton(" + want + ")",
            "box.setDefaultButton(native_btn)")) == ["native_btn"], \
            "the route box's control was not seen"
        route = "; the Windows OpenFOAM route box defaults to Cancel"
    return "{0} questions, each naming its default; {1} of them No as required{2}".format(
        len(calls), sum(expected.values()), route)


def _sharing_box_keys(dialog_src, engine_src):
    """What the Cable Designer's Current Sharing box reads from its result and
    what its engine returns, both from SOURCE (no Qt, no FastHenry):
    ``(entry, read, returned, problems)``. The chain is followed, never
    assumed, but for one link — ``run_generic_gui`` hands its success
    callback what the run function returns: the slot ``sharing_btn.clicked``
    is connected to -> its one ``run_generic_gui`` call -> that call's run
    function, whose result is bound once, to ``current_sharing.<entry>(...)``,
    and used only in ``return x[0]`` -> the keys EVERY dict of the list
    ``<entry>`` returns is sure to carry. That list is bound once (to ``[]``
    or to another engine function's list) and touched only by appends of
    dict literals with constant keys (only the keys they ALL carry count, so
    a branch appending fewer is seen) and by loops over it whose body sets
    ``r["key"] = ...`` as a plain statement, with no break, continue or
    return. Any other touch — a pop, a del, a second binding, an append of
    anything else, the list or one of its dicts handed on — cannot be
    followed. The success callback reads its result only as
    ``<result>["key"]``. Anything it cannot follow is a problem, never a
    pass: a box reading its result some other way could read a key no
    engine returns."""
    import ast

    def self_attr(node):
        ok = isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) \
            and node.value.id == "self"
        return node.attr if ok else None

    def calls(fn, attr):
        return [c for c in ast.walk(fn) if isinstance(c, ast.Call)
                and isinstance(c.func, ast.Attribute) and c.func.attr == attr] if fn else []

    def index(sub):
        # A subscript's index. Python 3.8 (FreeCAD 0.21's on Windows and
        # macOS) wraps it in ``ast.Index``; 3.9 and later hand it over bare.
        # Read as it stood, every ``x["key"]`` looked like "not a constant"
        # there and this check failed on a tree with nothing wrong (found
        # 2026-11-21). By the class's NAME: ``ast.Index`` itself is
        # deprecated, and touching it warns on 3.12.
        s = sub.slice
        return s.value if type(s).__name__ == "Index" else s

    cls = [n for n in ast.parse(dialog_src).body
           if isinstance(n, ast.ClassDef) and n.name == "CableDesignerDialog"]
    meth = {f.name: f for f in (cls[0].body if cls else []) if isinstance(f, ast.FunctionDef)}
    slots = [self_attr(c.args[0]) for c in calls(meth.get("__init__"), "connect") if c.args
             and getattr(c.func.value, "attr", "") == "clicked"
             and self_attr(c.func.value.value) == "sharing_btn"]
    press = meth.get(slots[0]) if len(slots) == 1 else None
    runs = calls(press, "run_generic_gui")
    if len(runs) != 1 or len(runs[0].args) < 3:
        return None, set(), set(), ["the Current Sharing slot ({0}) makes {1} run_generic_gui "
                                    "call(s), not one".format(slots, len(runs))]
    fn_name, box = getattr(runs[0].args[1], "id", None), meth.get(self_attr(runs[0].args[2]))
    entry = None
    for fn in ast.walk(press):
        if isinstance(fn, ast.FunctionDef) and fn.name == fn_name:
            rets = [r.value for r in ast.walk(fn) if isinstance(r, ast.Return)]
            v = rets[0] if len(rets) == 1 else None
            if isinstance(v, ast.Subscript) and isinstance(v.value, ast.Name) \
                    and isinstance(index(v), ast.Constant) and index(v).value == 0:
                # Bound once, to the engine call, and used only in the return:
                # a run function that pops or rebinds its result first is not
                # followed (two uses: the binding and ``return x[0]``).
                uses = [n for n in ast.walk(fn) if isinstance(n, ast.Name)
                        and n.id == v.value.id]
                made = [a.value for a in ast.walk(fn) if isinstance(a, ast.Assign)
                        and len(a.targets) == 1 and any(a.targets[0] is u for u in uses)]
                c = made[0] if len(made) == 1 and len(uses) == 2 else None
                if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) \
                        and getattr(c.func.value, "id", "") == "current_sharing":
                    entry = c.func.attr
    eng = {f.name: f for f in ast.parse(engine_src).body if isinstance(f, ast.FunctionDef)}

    def items_of(name, depth=0):
        # The keys every dict of the list ``name`` returns is sure to carry,
        # or None where the list is touched in a way not followed here.
        fn = eng.get(name)
        rets = [r.value for r in ast.walk(fn) if isinstance(r, ast.Return)] if fn else []
        if depth > 3 or len(rets) != 1 or not isinstance(rets[0], ast.Name):
            return None
        var = rets[0].id
        up = {c: p for p in ast.walk(fn) for c in ast.iter_child_nodes(p)}
        binds, sets, loops = 0, [], []
        for n in ast.walk(fn):
            if not (isinstance(n, ast.Name) and n.id == var) or isinstance(up[n], ast.Return):
                continue
            p = up[n]
            if isinstance(p, ast.Assign) and len(p.targets) == 1 and p.targets[0] is n:
                binds += 1
                if isinstance(p.value, ast.List) and not p.value.elts:
                    continue
                if not (isinstance(p.value, ast.Call) and isinstance(p.value.func, ast.Name)):
                    return None
                sets.append(items_of(p.value.func.id, depth + 1))
            elif isinstance(p, ast.Attribute) and p.attr == "append" \
                    and isinstance(up[p], ast.Call) and up[p].func is p:
                d = up[p].args[0] if len(up[p].args) == 1 and not up[p].keywords else None
                if not (isinstance(d, ast.Dict) and all(isinstance(k, ast.Constant)
                                                        for k in d.keys)):
                    return None
                sets.append({k.value for k in d.keys})
            elif isinstance(p, ast.For) and p.iter is n and isinstance(p.target, ast.Name):
                loops.append(p)
            else:
                return None              # a pop, a del, a slice, the list handed on
        if binds != 1 or not sets or None in sets:
            return None
        keys = set.intersection(*sets)
        for loop in loops:
            if any(isinstance(s, (ast.Break, ast.Continue, ast.Return)) for s in ast.walk(loop)):
                return None
            t = loop.target.id
            for n in ast.walk(fn):
                if not (isinstance(n, ast.Name) and n.id == t) or n is loop.target:
                    continue
                sub, st = up[n], up.get(up[n])
                if not (isinstance(sub, ast.Subscript) and sub.value is n
                        and isinstance(index(sub), ast.Constant) and isinstance(st, ast.Assign)
                        and len(st.targets) == 1 and st.targets[0] is sub
                        and any(st is b for b in loop.body)):
                    return None          # the loop's dict touched any other way
                keys.add(index(sub).value)
        return keys

    returned = items_of(entry) if entry else None
    problems = [] if returned is not None else [
        "cannot follow what the run returns (current_sharing.{0})".format(entry or "?")]
    args = [a.arg for a in box.args.args] if box else []
    if len(args) != 2:
        return entry, set(), returned or set(), problems + ["no success callback (self, result)"]
    read, followed = set(), set()
    for n in ast.walk(box):
        if isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) \
                and n.value.id == args[1] and isinstance(index(n), ast.Constant):
            read.add(index(n).value)
            followed.add(id(n.value))
    problems += ["{0} uses its result as more than {1}[\"key\"] (line {2})".format(
        box.name, args[1], n.lineno) for n in ast.walk(box)
        if isinstance(n, ast.Name) and n.id == args[1] and id(n) not in followed]
    return entry, read, returned or set(), problems


def _sharing_box_reads_engine_keys():
    """The Cable Designer's Current Sharing box reads only keys its engine
    returns. From v0.5.0 it read "normalized" (grouped_metrics' key) while
    analyze_construction returns "currents_norm": the slot raised KeyError
    after FastHenry had run, no box ever appeared, and no check saw it — none
    pressed the button."""
    def src(*rel):
        with open(os.path.join(_ROOT, *rel), encoding="utf-8") as fh:
            return fh.read()

    dialog, engine = src("emstudio", "ui", "cable_dialog.py"), src("emstudio", "wire",
                                                                   "current_sharing.py")
    entry, read, returned, problems = _sharing_box_keys(dialog, engine)
    assert not problems and read and read <= returned, \
        "the box reads {0}, current_sharing.{1} returns {2}: {3}".format(
            sorted(read), entry, sorted(returned), problems or sorted(read - returned))
    # Negative controls, planted in copies, each seen as ITS fault: the v0.5.0
    # key back; the result read in a way the scan cannot follow; a key the
    # engine stops writing; the box's key popped in the engine's loop; the
    # list rebuilt before it is returned; a branch appending a dict with fewer
    # keys; the run function touching the result before it returns it. Each
    # plant must take (each site is asserted to occur exactly once), or the
    # control would pass testing nothing.
    line = 'norm = res["currents_norm"]'
    run = "line_callback=cb)\n            return res[0]"
    level = 'r["level"] = "final op ({0} members)".format(op.count)'
    ret = "\n    return out\n"
    loop = "        imbalance, spread, inorm = sharing_metrics(z)\n"
    assert dialog.count(line) == 1 and dialog.count(run) == 1 \
        and engine.count('"spread": spread,') == 1 and engine.count(level) == 1 \
        and engine.count(ret) == 1 and engine.count(loop) == 1, "a control's plant site moved"

    def cannot(r, k, p):
        return any("cannot follow" in x for x in p)

    for d, e, seen in (
            (dialog.replace(line, 'norm = res["normalized"]'), engine,
             lambda r, k, p: "normalized" in r - k),
            (dialog.replace(line, 'norm = res.get("currents_norm")'), engine,
             lambda r, k, p: any("as more than" in x for x in p)),
            (dialog, engine.replace('"spread": spread,', '"spread_": spread,'),
             lambda r, k, p: "spread" in r - k),
            (dialog, engine.replace(level, level + '\n        r.pop("currents_norm")'), cannot),
            (dialog, engine.replace(ret, "\n    out = [dict(o) for o in out]" + ret), cannot),
            (dialog, engine.replace(loop, '        if z is None:\n            out.append('
                                          '{"freq": f, "workdir": workdir})\n'
                                          '            continue\n' + loop),
             lambda r, k, p: "currents_norm" in r - k and not p),
            (dialog.replace(run, 'line_callback=cb)\n            res[0].pop("spread")\n'
                                 '            return res[0]'), engine, cannot)):
        _e, r, k, p = _sharing_box_keys(d, e)
        assert seen(r, k, p), "the key contract missed a planted fault: reads {0}, returns " \
            "{1}, problems {2}".format(sorted(r), sorted(k), p)
    return "the box reads {0}; every dict current_sharing.{1} returns carries {2} " \
        "(7 planted faults, each seen)".format(
            ", ".join(sorted(read)), entry, ", ".join(sorted(returned)))


def _snapshot_copies_faithfully():
    """A run's copy answers every question the writers ask exactly as the
    document object does — on FreeCAD-free stand-ins, so CI checks it too
    (the deck snapshot that proves it on real documents is box-local)."""
    from emstudio.model import snapshot
    from emstudio.objects import query

    class Quantity(object):                     # a FreeCAD quantity's surface
        def __init__(self, hz, text):
            self.hz, self.UserString = hz, text

        def getValueAs(self, unit):             # noqa: N802
            if unit != "Hz":
                raise ValueError("Unit mismatch")
            return self.hz

    class Shape(object):
        Solids = ["a solid"]                    # a part a volume solver models

        def isNull(self):                       # noqa: N802
            return False

        def getElement(self, sub):              # noqa: N802
            if sub == "Face1":
                return ("the face", sub)
            raise ValueError("Invalid shape name " + sub)

    class Obj(object):
        def __init__(self, name, props, kinds):
            self.Name, self.Label, self.TypeId = name, name + " label", "App::FeaturePython"
            self._kinds = kinds
            for k, v in props.items():
                setattr(self, k, v)
            self.PropertiesList = list(props)

        def getTypeIdOfProperty(self, prop):    # noqa: N802
            return self._kinds.get(prop, "App::PropertyString")

    body = Obj("Body", {}, {})
    body.Shape = Shape()
    # An imported mesh: a Mesh and no Shape. Resolved live it is a part; a
    # copy's Reference has no Mesh, so resolving it ON the copy would drop it.
    scan = Obj("Scan", {}, {})
    scan.Mesh = type("M", (), {"CountFacets": 12})()
    coil = Obj("Coil", {"EMStudioType": "EMStudio::Coil", "Turns": 3, "Axis": "+X",
                        "References": [(body, ("",)), (scan, ("",))],
                        "StartFace": (body, ["Face1"]),
                        "EndFace": (body, ["Face9"])},
               {"Turns": "App::PropertyInteger", "Axis": "App::PropertyEnumeration",
                "References": "App::PropertyLinkSubList",
                "StartFace": "App::PropertyLinkSub", "EndFace": "App::PropertyLinkSub"})
    ana = Obj("Analysis", {"EMStudioType": "EMStudio::Analysis",
                           "FrequencyStart": Quantity(1.5e6, "1.5 MHz"),
                           "FrequencyStop": Quantity(2.5e6, "2.5 MHz"),
                           "FrequencyPoints": 5},
              {"FrequencyStart": "App::PropertyFrequency",
               "FrequencyStop": "App::PropertyFrequency",
               "FrequencyPoints": "App::PropertyInteger"})
    ana.Group = [coil]

    a, _none = snapshot.take(ana)
    c = a.Group[0]
    assert snapshot.freq_range_hz(a) == snapshot.freq_range_hz(ana) == (1.5e6, 2.5e6, 5)
    assert (c.Turns, c.Axis, c.Label) == (3, "+X", "Coil label")
    assert query.get_coils(a) == [c] and snapshot.take(a) == (a, None)
    assert [(r.Name, s, n) for r, s, n in query.resolved_references(c)] == \
        [(o.Name, s, n) for o, s, n in query.resolved_references(coil)]
    # One Reference per linked object, so identity inside the copy holds.
    assert c.StartFace[0] is c.References[0][0] is c.EndFace[0]
    assert query.link_element(c, "StartFace", "Face1") == \
        query.link_element(coil, "StartFace", "Face1")
    # A face that does not resolve: the SAME error, at the same point.
    errors = []
    for o in (coil, c):
        try:
            query.link_element(o, "EndFace", "Face9")
        except ValueError as exc:
            errors.append(str(exc))
    assert errors == ["Invalid shape name Face9"] * 2, errors
    # reference_leaves: resolved on the live object when the copy is taken
    # (on a copy its guarded FreeCAD calls would silently resolve less), and
    # handed out as FRESH dicts (a caller caches a box into each).
    live_leaves, live_issues = query.reference_leaves(coil)
    copy_leaves, copy_issues = query.reference_leaves(c)
    assert [(r["label"], r["shape"], r["mesh"]) for r in copy_leaves] == \
        [(r["label"], r["shape"], r["mesh"]) for r in live_leaves] \
        and copy_issues == live_issues and len(copy_leaves) == 2, \
        "the copy's parts differ from the document's: {0}".format(copy_issues)
    assert copy_leaves, "the stand-in reached no leaf: {0}".format(copy_issues)
    copy_leaves[0]["bbox"] = "cached by a caller"
    assert "bbox" not in query.reference_leaves(c)[0][0], "leaves handed out shared"
    assert isinstance(copy_leaves[0]["leaf"], snapshot.Reference)
    c._leaves = ValueError("leaf resolution failed")
    try:
        query.reference_leaves(c)
        raise AssertionError("a failed leaf resolution was not raised again")
    except ValueError:
        pass
    # A stand-in that is not a document object (no PropertiesList) is
    # already plain data: it passes through untouched, never copied empty.
    class StandIn(object):
        EMStudioType, PatternFrequencies = "EMStudio::SolverNEC2", 5
    plain = StandIn()
    stand_ana, stand_sol = snapshot.take(type("A", (), {"Group": [plain]})(), plain)
    assert stand_sol is plain and stand_ana.Group == [plain]
    # Not copied, or a unit never read: loud, never a different answer.
    for probe in (lambda: a.Placement, lambda: a.FrequencyStart.getValueAs("mm")):
        try:
            probe()
        except (AttributeError, ValueError):
            continue
        raise AssertionError("the copy answered a question it was never given")
    return "properties, quantities, members, references, face links and errors"


def _outcome(fn):
    """("ok", value) or ("raised", exception type name) — so a check can ask
    for the same answer OR the same refusal."""
    try:
        return ("ok", fn())
    except Exception as exc:                                   # noqa: BLE001
        return ("raised", type(exc).__name__)


def _geometry_kernel_matches_part():
    """Every FreeCAD-backend answer IS the Part answer, on real shapes.

    The byte-identical deck comparison proves the moved modules on the shipped
    examples; this proves the backend itself on shapes chosen to reach every
    branch — boxes, an off-axis cylinder, a coaxial tube (two radii), a tilted
    cylinder and a sphere (curved, not cylindrical). Exact equality, not a
    tolerance: the backend is meant to be the very same call.
    """
    import tempfile

    import FreeCAD
    import Part

    from emstudio.geometry import kernel

    V = FreeCAD.Vector
    shapes = {
        "box": Part.makeBox(10, 20, 30, V(1, 2, 3)),
        "cylinder": Part.makeCylinder(5, 40, V(0.5, -0.25, 2), V(0, 0, 1)),
        "tube": Part.makeCylinder(3, 20).cut(Part.makeCylinder(1.2, 20)),
        "tilted": Part.makeCylinder(2, 10, V(0, 0, 0), V(1, 1, 0)),
        "sphere": Part.makeSphere(7),
    }
    keys = ("XMin", "YMin", "ZMin", "XMax", "YMax", "ZMax",
            "XLength", "YLength", "ZLength", "DiagonalLength")
    n_faces = n_cyl = n_other = n_normal = 0
    n_line = n_curve = n_plane = 0
    tmp = tempfile.mkdtemp(prefix="emstudio_smoke_kernel_")
    try:
        for name, s in shapes.items():
            bb, ref = kernel.bbox(s), s.BoundBox
            for k in keys:
                assert getattr(bb, k) == getattr(ref, k), \
                    "{0}: bbox.{1} {2!r} != Part {3!r}".format(name, k, getattr(bb, k), getattr(ref, k))
            assert tuple(bb.Center) == tuple(ref.Center), "{0}: bbox.Center differs".format(name)
            assert kernel.volume(s) == s.Volume, "{0}: volume differs".format(name)
            assert kernel.area(s) == s.Area, "{0}: area differs".format(name)
            for got, want, what in ((kernel.solids(s), s.Solids, "solids"),
                                    (kernel.faces(s), s.Faces, "faces"),
                                    (kernel.edges(s), s.Edges, "edges")):
                assert len(got) == len(want) and all(
                    a.isSame(b) for a, b in zip(got, want)), \
                    "{0}: {1} differ".format(name, what)
            c = s.BoundBox.Center
            for probe in (c, c + V(1e4, 0, 0)):           # inside-ish, far outside
                assert kernel.is_inside(s, probe, 1e-6, True) == s.isInside(probe, 1e-6, True), \
                    "{0}: is_inside differs at {1}".format(name, tuple(probe))
            for e in s.Edges:
                # The same answer or the SAME refusal: a sphere's pole edge is
                # degenerate, and Part raises "undefined curve type" for its
                # curve — the product would meet that too, so must the kernel.
                t0, t1 = e.FirstParameter, e.LastParameter
                tm = (t0 + t1) / 2.0
                pairs = (
                    ("is_line", lambda: kernel.is_line(e),
                     lambda: type(e.Curve).__name__ == "Line"),
                    ("is_closed", lambda: kernel.is_closed(e), e.isClosed),
                    ("length", lambda: kernel.length(e), lambda: e.Length),
                    ("parameter_range", lambda: kernel.parameter_range(e),
                     lambda: (t0, t1)),
                    ("value_at", lambda: tuple(kernel.value_at(e, tm)),
                     lambda: tuple(e.valueAt(tm))),
                    ("vertex_points", lambda: [tuple(q) for q in kernel.vertex_points(e)],
                     lambda: [tuple(v.Point) for v in e.Vertexes]),
                    ("point_distance", lambda: kernel.point_distance(e, c),
                     lambda: e.distToShape(Part.Vertex(c))[0]),
                ) + tuple(
                    ("discretize {0}".format(how),
                     (lambda h=how: [tuple(q) for q in kernel.discretize(e, **h)]),
                     (lambda h=how: [tuple(q) for q in e.discretize(**h)]))
                    for how in ({"Number": 7}, {"Deflection": 0.05},
                                {"QuasiDeflection": 0.05}))
                for what, k_fn, p_fn in pairs:
                    got, want = _outcome(k_fn), _outcome(p_fn)
                    assert got == want, "{0}: {1} {2!r} != Part {3!r}".format(
                        name, what, got, want)
                line = _outcome(lambda: type(e.Curve).__name__ == "Line")
                n_line += line == ("ok", True)
                n_curve += line == ("ok", False)
            for face in s.Faces:
                n_faces += 1
                plane = type(face.Surface).__name__ == "Plane"
                n_plane += plane
                assert kernel.is_plane(face) == plane, "{0}: is_plane differs".format(name)
                # normal_at: the same vector, or the same refusal (a sphere's
                # pole has no normal; Part raises there, so must the kernel).
                try:
                    want_n = tuple(face.normalAt(0, 0))
                except Exception as exc:                        # noqa: BLE001
                    want_n = type(exc)
                try:
                    got_n = tuple(kernel.normal_at(face, 0, 0))
                except Exception as exc:                        # noqa: BLE001
                    got_n = type(exc)
                assert got_n == want_n, "{0}: normal_at {1} != Part {2}".format(
                    name, got_n, want_n)
                n_normal += isinstance(want_n, tuple)
                # Per FACE, as the Elmer 3-D path asks it (a terminal cap). A
                # whole boolean result is a generic Part.Shape, which on 0.21.2
                # has no CenterOfMass at all (measured 11-01).
                assert tuple(kernel.center_of_mass(face)) == tuple(face.CenterOfMass) \
                    and kernel.area(face) == face.Area, \
                    "{0}: a face's centre of mass or area differs".format(name)
                cyl, surf = kernel.cylinder(face), face.Surface
                if isinstance(surf, Part.Cylinder):
                    n_cyl += 1
                    want = (surf.Radius, tuple(surf.Center), tuple(surf.Axis))
                    assert cyl is not None and \
                        (cyl.radius, tuple(cyl.center), tuple(cyl.axis)) == want, \
                        "{0}: cylinder {1} != Part {2}".format(name, cyl, want)
                else:
                    n_other += 1
                    assert cyl is None, "{0}: a {1} face read as a cylinder".format(
                        name, type(surf).__name__)
            # A half-plane through the shape's box centre, built and cut the
            # way the Elmer 3-D section does: vector arithmetic, a polygon
            # face, a common — every float must equal the direct Part chain.
            c, d = s.BoundBox.Center, s.BoundBox.DiagonalLength
            n_k = kernel.vector(0.3, 0.4, 0.5).normalize()
            n_p = V(0.3, 0.4, 0.5).normalize()
            assert tuple(n_k) == tuple(n_p) and type(n_k) is type(n_p), \
                "kernel.vector is not FreeCAD's vector"
            r_k = (kernel.vector(1, 0, 0) - n_k * kernel.vector(1, 0, 0).dot(n_k)).normalize()
            r_p = (V(1, 0, 0) - n_p * V(1, 0, 0).dot(n_p)).normalize()
            pts_k = [c - n_k * d, c + n_k * d, c + n_k * d + r_k * d, c - n_k * d + r_k * d]
            pts_p = [c - n_p * d, c + n_p * d, c + n_p * d + r_p * d, c - n_p * d + r_p * d]
            f_k = kernel.polygon_face(pts_k + pts_k[:1])
            f_p = Part.Face(Part.makePolygon(pts_p + pts_p[:1]))
            assert kernel.area(f_k) == f_p.Area, "{0}: polygon face differs".format(name)
            cut_k, cut_p = kernel.common(s, f_k), s.common(f_p)
            assert kernel.area(cut_k) == cut_p.Area and cut_p.Area > 0, \
                "{0}: common area {1!r} != Part {2!r}".format(
                    name, kernel.area(cut_k), cut_p.Area)
            a, b = os.path.join(tmp, name + "_k.brep"), os.path.join(tmp, name + "_p.brep")
            kernel.export_brep(s, a)
            s.exportBrep(b)
            assert open(a, "rb").read() == open(b, "rb").read(), \
                "{0}: BREP bytes differ".format(name)
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)
    # Coverage, so a silently smaller shape set cannot pass: the cylinder and
    # the tilted one give 1 each, the tube 2 (inner + outer wall).
    assert n_cyl >= 4 and n_other >= 10 and n_normal >= 14 \
        and n_line >= 12 and n_curve >= 6 and n_plane >= 6, \
        "coverage shrank: {0} cylindrical, {1} other faces, {2} normals, " \
        "{3} straight / {4} curved edges, {5} planes".format(
            n_cyl, n_other, n_normal, n_line, n_curve, n_plane)
    return "{0} shapes, {1} faces ({2} cylindrical, {3} planar, {4} normals), " \
        "{5} straight + {6} curved edges: every answer equals Part's".format(
            len(shapes), n_faces, n_cyl, n_plane, n_normal, n_line, n_curve)


def _geometry_kernel_builds_like_part():
    """Every shape the kernel BUILDS, cuts, rotates or tessellates is the one
    Part builds — compared by its BREP (or STL) BYTES, the strictest equality
    there is — and every surface/curve reading equals Part's.

    The openEMS questions (2026-11-01). ⚠ ``segment`` and ``line_edge`` are
    checked against DIFFERENT Part calls on purpose: LineSegment().toShape()
    and makeLine() build the same line with different bytes (measured 6 of
    200 BREPs, 3 of 200 distances), and each moved caller keeps its own.
    """
    import tempfile

    import FreeCAD
    import Mesh  # noqa: F401
    import MeshPart
    import Part

    from emstudio.geometry import kernel

    V = FreeCAD.Vector
    tmp = tempfile.mkdtemp(prefix="emstudio_smoke_kernel2_")
    n = [0]

    def same_bytes(a, b, what):
        pa, pb = (os.path.join(tmp, "{0}{1}.brep".format(k, n[0])) for k in "ab")
        n[0] += 1
        a.exportBrep(pa)
        b.exportBrep(pb)
        assert open(pa, "rb").read() == open(pb, "rb").read(), \
            "{0}: BREP bytes differ from Part's".format(what)

    # openems/geometry.py's own pre-move table: TypeId -> (kind, attribute).
    table = {"Part::GeomPlane": ("plane", "Axis"),
             "Part::GeomCylinder": ("cylinder", "Axis"),
             "Part::GeomCone": ("cone", "Axis"),
             "Part::GeomToroid": ("torus", "Axis"),
             "Part::GeomSurfaceOfRevolution": ("revolution", "Direction"),
             "Part::GeomSurfaceOfExtrusion": ("extrusion", "Direction"),
             "Part::GeomSphere": ("sphere", None)}
    box = Part.makeBox(10, 20, 30, V(1, 2, 3))
    shapes = {
        "box": box,
        "cone": Part.makeCone(5, 2, 10),
        "torus": Part.makeTorus(10, 2),
        "sphere": Part.makeSphere(7),
        "tilted": Part.makeCylinder(2, 10, V(0, 0, 0), V(1, 1, 0)),
        # An ELLIPSE, not a circle: OCC turns an extruded circle into a plain
        # cylinder (measured), so only an ellipse gives true extrusion and
        # revolution surfaces.
        "extrusion": Part.Face(Part.Wire(Part.Ellipse(V(0, 0, 0), 5, 3).toShape()))
        .extrude(V(0, 0, 9)),
        "revolution": Part.Ellipse(V(12, 0, 0), 3, 2).toShape().revolve(
            V(0, 0, 0), V(0, 1, 0), 360),
    }
    kinds = set()
    curved = set()
    try:
        for name, s in shapes.items():
            for face in s.Faces:
                kind, d = kernel.surface_axis(face)
                surf = face.Surface
                want_kind, attr = table.get(getattr(surf, "TypeId", ""), ("other", None))
                want_d = tuple(getattr(surf, attr)) if attr else None
                assert (kind, tuple(d) if d is not None else None) == (want_kind, want_d), \
                    "{0}: surface_axis {1} != Part {2}".format(name, (kind, d), (want_kind, want_d))
                kinds.add(kind)
                # curvature_radius: Part's own principal curvatures at the
                # middle of the face's parameter range, the tighter one.
                u1, u2, v1, v2 = face.ParameterRange
                ks = _outcome(lambda: max(abs(c) for c in face.curvatureAt(
                    0.5 * (u1 + u2), 0.5 * (v1 + v2))))
                want_r = (1.0 / ks[1]) if ks[0] == "ok" and ks[1] > 0.0 else float("inf")
                assert kernel.curvature_radius(face) == want_r, \
                    "{0}: curvature_radius {1} != Part {2}".format(
                        name, kernel.curvature_radius(face), want_r)
                curved.add(kernel.curvature_radius(face) < float("inf"))
            for e in s.Edges:
                c = _outcome(lambda: getattr(e, "Curve", None))
                want = _outcome(lambda: (tuple(c[1].Direction)
                                         if getattr(c[1], "TypeId", "") == "Part::GeomLine"
                                         else None)) if c[0] == "ok" else c
                got = _outcome(lambda: (lambda d: tuple(d) if d is not None else None)(
                    kernel.line_direction(e)))
                assert got == want, "{0}: line_direction {1} != Part {2}".format(name, got, want)
            assert kernel.is_null(s) is s.isNull() and kernel.is_valid(s) == s.isValid(), \
                "{0}: is_null/is_valid differ".format(name)
            d_k = kernel.distance(s, box)
            d_p = s.distToShape(box)
            assert (d_k[0], [tuple(map(tuple, q)) for q in d_k[1]]) == \
                (d_p[0], [tuple(map(tuple, q)) for q in d_p[1]]), \
                "{0}: distance differs from distToShape".format(name)
            ka, kb = kernel.bbox(s), s.BoundBox
            assert ka.intersect(box.BoundBox) == kb.intersect(box.BoundBox), \
                "{0}: bbox.intersect differs".format(name)
        assert {"plane", "cylinder", "cone", "torus", "sphere", "extrusion",
                "revolution"} <= kinds, \
            "coverage shrank: surface kinds read {0}".format(sorted(kinds))
        assert curved == {True, False}, \
            "coverage shrank: curvature_radius read only {0}".format(curved)
        rod = Part.makeCylinder(2, 10).Faces[0]
        assert abs(kernel.curvature_radius(rod) - 2.0) < 1e-12, \
            "a 2 mm rod's skin has curvature radius {0}".format(kernel.curvature_radius(rod))
        assert kernel.is_null(Part.Shape()) is True, "an empty shape is not null"
        a, b = V(1, 2, 3), V(-4.5, 7.25, 0.1)
        same_bytes(kernel.vertex(a), Part.Vertex(a), "vertex")
        # ⚠ The first pair builds the SAME bytes both ways, so on it alone a
        # backend that swapped the two builders would pass (measured with a
        # mutant, 2026-11-01). The second pair is one where makeLine and
        # LineSegment().toShape() DIFFER, on 0.21.2 and 1.1.4 alike.
        for pa, pb in ((a, b), (V(-24.440612323030308, -33.675347972362424, -41.551512729206934),
                                V(34.126898185075646, 37.05378212477483, 17.054329790867854))):
            same_bytes(kernel.segment(pa, pb), Part.LineSegment(pa, pb).toShape(), "segment")
            same_bytes(kernel.line_edge(pa, pb), Part.makeLine(pa, pb), "line_edge")
        same_bytes(kernel.box(3, 4, 5, a), Part.makeBox(3, 4, 5, a), "box")
        r2 = 2 ** -0.5
        rows = ((r2, r2, 0.0), (-r2, r2, 0.0), (0.0, 0.0, 1.0))
        ref = box.copy()
        ref.transformShape(FreeCAD.Matrix(r2, r2, 0, 0, -r2, r2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1))
        same_bytes(kernel.rotated_copy(box, rows), ref, "rotated_copy")
        assert box.BoundBox.XMin == 1.0, "rotated_copy moved the ORIGINAL"
        plane = Part.makePlane(100, 100, V(-50, -50, 15))
        same_bytes(kernel.section(box, plane), box.section(plane), "section")
        other = Part.makeBox(10, 10, 10, V(5, 5, 5))
        fused_k, fused_p = kernel.fuse(box, [other]), box.multiFuse([other])
        same_bytes(fused_k, fused_p, "fuse")
        same_bytes(kernel.remove_splitter(fused_k), fused_p.removeSplitter(), "remove_splitter")
        mesh_k = kernel.tessellate(shapes["sphere"], 0.05, 0.35)
        mesh_p = MeshPart.meshFromShape(Shape=shapes["sphere"], LinearDeflection=0.05,
                                        AngularDeflection=0.35, Relative=False)
        sk, sp = os.path.join(tmp, "k.stl"), os.path.join(tmp, "p.stl")
        kernel.write_stl(mesh_k, sk)
        mesh_p.write(sp)
        assert open(sk, "rb").read() == open(sp, "rb").read(), "tessellate/write_stl differ"
        assert kernel.is_mesh(mesh_k) and not kernel.is_mesh(box), "is_mesh misreads"
        assert kernel.facet_count(mesh_k) == mesh_p.CountFacets > 100, "facet_count differs"
        mb, pb = kernel.bbox(mesh_k), mesh_p.BoundBox
        assert (mb.XMin, mb.ZMax) == (pb.XMin, pb.ZMax), "a mesh's bbox differs"
        # measure.min_feature_mm asks a mesh these two (the openEMS STL path).
        assert kernel.volume(mesh_k) == mesh_p.Volume != 0.0, "a mesh's volume differs"
        assert kernel.area(mesh_k) == mesh_p.Area > 0.0, "a mesh's area differs"
        ref_s = Part.Shape()
        ref_s.makeShapeFromMesh(mesh_p.Topology, 1e-6)
        same_bytes(kernel.shape_from_mesh(mesh_k, 1e-6), ref_s, "shape_from_mesh")
        # The exact store: FreeCAD's own binary BREP byte for byte, and what
        # comes back is what went in — by its BREP bytes, a solid's and a
        # placed face's (a face read back must be TYPED, as a document's is).
        bk, bp = os.path.join(tmp, "k.bin"), os.path.join(tmp, "p.bin")
        for label, shp in (("fuse", fused_p), ("face", box.Faces[2])):
            kernel.save_shape(shp, bk)
            shp.exportBinary(bp)
            assert open(bk, "rb").read() == open(bp, "rb").read(), "save_shape differs: " + label
            same_bytes(kernel.load_shape(bk), shp, "load_shape round trip: " + label)
        assert hasattr(kernel.load_shape(bk), "Surface"), "load_shape: a face came back untyped"
        rk, rp = kernel.read_stl(sp), Mesh.Mesh(sp)
        assert (rk.CountFacets, rk.CountPoints) == (rp.CountFacets, rp.CountPoints), \
            "read_stl differs from Mesh.Mesh"
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)
    return "{0} shapes, surface kinds {1}, {2} BREP comparisons: every build " \
        "equals Part's".format(len(shapes), sorted(kinds), n[0])


def _icons_parse_as_xml():
    import xml.dom.minidom as minidom

    from emstudio.resources import ICON_DIR

    icons = [f for f in os.listdir(ICON_DIR) if f.endswith(".svg")]
    assert icons, "no SVG icons found in resources/icons"
    for name in icons:
        path = os.path.join(ICON_DIR, name)
        minidom.parse(path)  # raises on malformed XML


def _gui_registration_contract():
    """Exercise InitGui.py registration against a recorder standing in for FreeCADGui.

    freecadcmd's FreeCADGui is a stub without addWorkbench/addCommand/Workbench, so we
    inject minimal recorders, exec the real InitGui.py, run Initialize(), and assert the
    workbench + commands register correctly. This covers the whole GUI wiring path except
    the actual on-screen render (which needs a display and is confirmed by a human).
    """
    import FreeCADGui

    from emstudio import commands

    reg = {"commands": [], "workbenches": [], "toolbars": [], "menus": []}

    class _FakeBase:
        def appendToolbar(self, name, cmds):
            reg["toolbars"].append((name, list(cmds)))

        def appendMenu(self, name, cmds):
            reg["menus"].append((name, list(cmds)))

    # Save any real attrs so we restore the stub afterwards.
    saved = {k: getattr(FreeCADGui, k, None) for k in
             ("Workbench", "addCommand", "addWorkbench", "addModule", "doCommand")}
    try:
        FreeCADGui.Workbench = _FakeBase
        FreeCADGui.addCommand = lambda name, obj: reg["commands"].append((name, obj))
        FreeCADGui.addWorkbench = lambda wb: reg["workbenches"].append(wb)
        FreeCADGui.addModule = lambda m: None
        FreeCADGui.doCommand = lambda c: None

        initgui = os.path.join(_ROOT, "InitGui.py")
        with open(initgui, "r", encoding="utf-8") as fh:
            code = fh.read()
        # Deliberately do NOT provide __file__: real FreeCAD does not guarantee it when
        # exec'ing InitGui.py, so the workbench must never rely on it. This namespace
        # mirrors the worst case.
        ns = {"__name__": "InitGui"}
        exec(compile(code, initgui, "exec"), ns)  # noqa: S102 (executing our own file)

        assert reg["workbenches"], "InitGui did not call addWorkbench"
        wb = reg["workbenches"][0]
        assert wb.GetClassName() == "Gui::PythonWorkbench", "wrong GetClassName"
        assert type(wb).MenuText == "EMStudio", "wrong MenuText"
        assert os.path.isfile(type(wb).Icon), "workbench Icon path missing: " + str(type(wb).Icon)

        wb.Initialize()
        got_cmds = {name for name, _ in reg["commands"]}
        expected = {c for c in commands.ALL_COMMANDS if c != "Separator"}
        assert got_cmds == expected, (
            "registered commands {0} != ALL_COMMANDS {1}".format(got_cmds, expected)
        )
        assert reg["toolbars"], "no toolbar appended"
        assert reg["menus"], "no menu appended"
        # every registered command must live in exactly one toolbar/menu group,
        # and no group may reference an unregistered command (no orphans).
        grouped = commands.grouped_commands()
        assert len(grouped) == len(set(grouped)), "a command is in two groups"
        assert set(grouped) == expected, (
            "COMMAND_GROUPS must cover exactly the registered commands "
            "(missing {0}, extra {1})".format(expected - set(grouped),
                                               set(grouped) - expected))
        # A toolbar (+ submenu) was appended per group. ⚠⚠ Compare UNIQUE
        # NAMES, not the number of CALLS. FreeCAD MERGES a second
        # appendToolbar carrying a name it already has, and the Pro overlay
        # depends on exactly that to hang its commands off the free core's
        # existing groups (pro/emstudio_pro/commands.py:30-32, which spells out
        # that a different name "would create a second toolbar rather than
        # extend the existing one"). _FakeBase above is a recorder and cannot
        # merge, so it accumulates one entry per call.
        # MEASURED 2026-08-21: free appends 6, Pro appends 2 more onto System
        # and Help -> 8 calls against 6 groups. Counting calls therefore made
        # this assertion impossible to satisfy whenever the Pro overlay was
        # installed — that is, in every PAYING CUSTOMER's configuration — while
        # the GUI itself has always shown 6 toolbars. A stub standing in for a
        # real API must be asserted on the property the REAL API has.
        toolbar_names = {name for name, _ in reg["toolbars"]}
        assert len(toolbar_names) == len(commands.COMMAND_GROUPS), \
            "expected one toolbar per command group (unique names %r vs %d " \
            "groups)" % (sorted(toolbar_names), len(commands.COMMAND_GROUPS))

        # Every command exposes a valid GetResources() with an existing icon.
        for _, cmd in reg["commands"]:
            res = cmd.GetResources()
            for key in ("Pixmap", "MenuText", "ToolTip"):
                assert key in res, "command missing GetResources key: " + key
            assert os.path.isfile(res["Pixmap"]), "command icon missing: " + res["Pixmap"]
    finally:
        for k, v in saved.items():
            if v is None:
                try:
                    delattr(FreeCADGui, k)
                except AttributeError:
                    pass
            else:
                setattr(FreeCADGui, k, v)


def _every_dialog_guards_enter():
    """Every QDialog in the product calls enter_keys.guard on itself as it is
    made: each QDialog CLASS as a statement of its __init__, each QDialog
    built in place (``dlg = QtWidgets.QDialog(...)``) in the function that
    builds it.

    WHY (2026-12-07): on a GNOME-family desktop under Qt 6, Return pressed
    whichever button held the focus — Solve, Export, "+ level" — in every
    dialog (emstudio/ui/enter_keys.py has the measurement). The guard is one
    call per dialog, and a dialog written tomorrow without it would bring the
    fault back where no check looks: gui_smoke only sees it under the
    AppImages, and only in the dialogs it drives. Read from source, so it
    holds in plain python, for a class built inside a function, and for
    dialogs no FreeCAD run loads.

    ⚠ What this cannot see: a dialog class whose base is not spelled
    ``QDialog`` here (a subclass of one of ours inherits the call unless it
    skips super().__init__), and Qt's own boxes (QMessageBox, QFileDialog,
    QProgressDialog, QInputDialog), which are not ours to guard.
    """
    import ast

    def is_guard(call, arg_dump):
        return (isinstance(call, ast.Call)
                and isinstance(call.func, ast.Attribute)
                and call.func.attr == "guard"
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id == "enter_keys"
                and len(call.args) == 1
                and ast.dump(call.args[0]) in arg_dump)

    def is_qdialog(node):
        return (isinstance(node, ast.Attribute) and node.attr == "QDialog") \
            or (isinstance(node, ast.Name) and node.id == "QDialog")

    self_dump = {ast.dump(ast.Name(id="self", ctx=ast.Load()))}
    classes, built, missing = 0, 0, []
    root = os.path.join(_ROOT, "emstudio")
    for folder, _dirs, names in os.walk(root):
        for name in sorted(names):
            if not name.endswith(".py"):
                continue
            path = os.path.join(folder, name)
            rel = os.path.relpath(path, _ROOT).replace(os.sep, "/")
            with open(path, encoding="utf-8") as fh:
                tree = ast.parse(fh.read(), path)
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and any(
                        is_qdialog(b) for b in node.bases):
                    classes += 1
                    init = next((f for f in node.body
                                 if isinstance(f, ast.FunctionDef)
                                 and f.name == "__init__"), None)
                    # a STATEMENT of __init__ itself: not under an if
                    if init is None or not any(
                            isinstance(s, ast.Expr)
                            and is_guard(s.value, self_dump)
                            for s in init.body):
                        missing.append("{0}:{1} class {2}".format(
                            rel, node.lineno, node.name))
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for stmt in ast.walk(node):
                    if not (isinstance(stmt, ast.Assign)
                            and isinstance(stmt.value, ast.Call)
                            and is_qdialog(stmt.value.func)):
                        continue
                    built += 1
                    targets = set()
                    for t in stmt.targets:
                        load = ast.parse(ast.unparse(t), mode="eval").body
                        targets.add(ast.dump(load))
                    if not any(is_guard(c, targets) for c in ast.walk(node)):
                        missing.append("{0}:{1} a QDialog built in {2}()".format(
                            rel, stmt.lineno, node.name))
    # A widget put into a table CELL reaches the dialog as no event, so the
    # guard cannot pick it up by itself (review, 2026-12-07): every function
    # under emstudio/ui that sets a cell widget calls guard(self) again.
    cells = 0
    ui = os.path.join(root, "ui")
    for name in sorted(os.listdir(ui)):
        if not name.endswith(".py"):
            continue
        with open(os.path.join(ui, name), encoding="utf-8") as fh:
            tree = ast.parse(fh.read(), name)
        for node in ast.walk(tree):
            if not isinstance(node, ast.FunctionDef):
                continue
            sets = [c for c in ast.walk(node) if isinstance(c, ast.Call)
                    and isinstance(c.func, ast.Attribute)
                    and c.func.attr == "setCellWidget" and len(c.args) == 3
                    and not (isinstance(c.args[2], ast.Constant)
                             and c.args[2].value is None)]
            if not sets:
                continue
            cells += 1
            if not any(is_guard(c, self_dump) for c in ast.walk(node)):
                missing.append("ui/{0}:{1} {2}() sets a cell widget and does "
                               "not call guard(self) again".format(
                                   name, node.lineno, node.name))
    assert cells >= 3, "only {0} functions setting a cell widget found " \
        "under emstudio/ui (the Cable Designer has two, Solver Setup " \
        "more)".format(cells)
    # (the free tree has fewer than the Pro one: floors, not counts)
    assert classes >= 15, "only {0} QDialog classes found under emstudio — " \
        "the scan is reading the wrong place".format(classes)
    assert built >= 1, "no QDialog built in place found — the scan no " \
        "longer recognises one (about_dialog.py has one in every tree)"
    assert not missing, "{0} dialog(s) without enter_keys.guard: {1}".format(
        len(missing), ", ".join(sorted(set(missing))))


def main():
    _log("EMStudio smoke test")
    _log("-------------------")
    check("import emstudio package", _import_package)
    check("version.py matches package.xml", _version_matches_package_xml)
    check("package.xml keeps <subdirectory>./</subdirectory>", _package_xml_subdirectory_guard)
    check("solver detection runs", _solver_detection_runs)
    check("every dialog hands Enter on from a merely focused button "
          "(enter_keys.guard in each QDialog class and each one built in place)",
          _every_dialog_guards_enter)
    check("Elmer zip layout wires ELMER_Fortran_COMPILER (UDFs on Windows)",
          _elmer_env_fortran_compiler)
    check("gate runner delivers the transcript exactly once (a failing "
          "gate must say why)", _gate_runner_one_transcript)
    check("gate runner imports its OWN tree's emstudio, not FreeCAD's "
          "start-up copy", _gate_runner_imports_its_own_tree)
    check("test runner runs the script it is given, or refuses out loud "
          "(absolute paths, extra arguments, run_gate)",
          _test_runner_runs_the_named_script)
    check("every gate's ok AND FAIL line is countable by the battery",
          _every_check_line_is_countable)
    check("gate battery forces UTF-8 (the console must not decide a "
          "gate's verdict)", _battery_forces_utf8)
    check("gate battery gives each gate its own TMPDIR: removed on a pass, "
          "kept and named on a failure", _battery_gives_each_gate_its_own_tmpdir)
    check("openEMS python resolver: FreeCAD-free, both venv layouts",
          _openems_python_resolver)
    check("openEMS gates SKIP a missing backend (never fail)",
          _openems_gates_skip_without_openems)
    check("geometry seam: moved modules ask the kernel, never FreeCAD; "
          "the question list is closed", _geometry_seam_holds)
    check("model seam: a run on its copy of the analysis reaches FreeCAD "
          "nowhere, at any import depth", _model_seam_holds)
    check("a run's copy of its analysis answers as the document does",
          _snapshot_copies_faithfully)
    check("the run, results and Solver Setup dialogs import with no FreeCAD",
          _run_dialogs_import_without_freecad)
    check("the tool dialogs import with no FreeCAD, and name FreeCAD's Qt wrapper "
          "nowhere unguarded", _tool_dialogs_import_without_freecad)
    check("the Pro dialogs import with no FreeCAD, name FreeCAD's Qt wrapper nowhere "
          "unguarded, and keep their hooks' defaults (absent by manifest in the free tree)",
          _pro_dialogs_import_without_freecad)
    check("the dialogs' colour maps survive matplotlib 3.11 (get_cmap only as an "
          "older matplotlib's fallback)", _ui_colormaps_survive_matplotlib_3_11)
    check("the ITU-R maps' 'not installed' text: the install call by default, a "
          "program's own words when it sets install_how", _itu_install_words)
    check("the Cable Designer's Current Sharing box reads only keys its engine "
          "returns", _sharing_box_reads_engine_keys)
    check("every yes/no question names its default; the build, install and "
          "abort ones default to No", _questions_name_their_default)
    check("icons parse as valid XML/SVG", _icons_parse_as_xml)
    check("no spawn can flash a console window (creationflags everywhere)",
          _no_console_windows_on_spawn)
    check("installer build plans well-formed (no sudo)", _installer_build_plans)
    check("install text is platform-segregated (Win/Linux)", _install_text_platform_segregation)
    check("version probe returns a version, never help text",
          _version_probe_rejects_help_text)
    check("version probe gives its program a TMPDIR of its own, removed after "
          "(Linux/macOS; Windows unchanged)", _version_probe_has_its_own_tmpdir)
    check("Solver Setup's Elmer row says where ElmerGrid comes from — where "
          "the run takes it", _elmer_row_says_elmergrid)
    check("guided Windows install: plans + install/probe pipeline",
          _win_guided_install_contract)
    check("nec2++ source offer names the commit its binary was built from",
          _nec2pp_offer_bound_to_commit)
    check("openEMS native-Windows pipeline pieces (.pth, deck DLL guard, "
          "wheel-python probe)", _openems_win_pipeline_pieces)
    check("release tool verifies, refuses, and cannot act outward",
          _release_tool_contract)
    check("proof-run launcher cannot clobber a proof; verdict reads completeness",
          _battery_proof_contract)
    check("NEC2 parser reads both nec2c and nec2++ output",
          _nec_parser_reads_both_dialects)
    check("nec2 argv uses basenames (macOS temp paths overflow nec2c)",
          _nec2_filename_length)
    check("Elmer magnetics backend imports headless + writes .geo", _elmer_backend_headless)
    check("Elmer 3-D WhitneyAV backend headless (.geo + .sif)", _elmer3d_backend_headless)
    check("axisymmetric full-revolution tolerance (GUI bbox guard)", _axi_revolution_tolerance)
    check("NEC2 ground-card writer (free-space byte-identical + monopole base feed)",
          _nec2_ground_cards)
    check("co-site interference engine (IMD products + intercept-point level)",
          _cosite_engine)
    check("propagation engine (FSPL + knife-edge + plane-earth + field strength)",
          _propagation_engine)
    check("coverage engine (geodesy + .hgt DEM + heatmap + KML)", _coverage_engine)

    have_freecad = False
    try:
        import FreeCAD  # noqa: F401

        have_freecad = True
    except Exception:
        _log("  skip - FreeCAD not importable; skipping document checks")

    if have_freecad:
        check("EM Analysis create + save/reload round-trip", _analysis_roundtrip)
        check("GUI registration contract (InitGui + commands)", _gui_registration_contract)
        check("shipped examples open and carry an EMStudio analysis",
              _examples_open)
        check("geometry kernel (FreeCAD backend) answers exactly what Part "
              "answers", _geometry_kernel_matches_part)
        check("geometry kernel builds, cuts and meshes byte for byte what Part "
              "does", _geometry_kernel_builds_like_part)

    _log("-------------------")
    if _failures:
        _log("SMOKE TEST FAILED: {0} failure(s)".format(len(_failures)))
        return 1
    _log("SMOKE TEST PASSED")
    return 0


# Decide whether to auto-run. Three launch paths, one rule:
#   * plain ``python tests/smoke.py``      -> __name__ == "__main__"
#   * ``freecadcmd tests/smoke.py``        -> __name__ == "smoke" (module basename),
#                                             FreeCAD present, pytest absent
#   * pytest collection                    -> do NOT auto-run (let test_* wrappers call)
# freecadcmd does not honor ``sys.exit`` codes reliably, so on failure we also raise
# to guarantee a non-zero process exit for CI.
_UNDER_PYTEST = "pytest" in sys.modules
_UNDER_FREECAD = "FreeCAD" in sys.modules
_INVOKED_DIRECTLY = (__name__ == "__main__") or (_UNDER_FREECAD and not _UNDER_PYTEST)

if _INVOKED_DIRECTLY:
    _rc = main()
    if _rc != 0:
        raise SystemExit("EMStudio smoke test failed ({0} failure(s))".format(len(_failures)))
    sys.exit(0)
