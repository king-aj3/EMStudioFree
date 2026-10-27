# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: the version Solver Setup shows you is a version.

**This gate exists to give Solver Setup a user-visible NUMBER.** It was the one
capability in `docs/TUTORIALS.md` with no anchor — installing a backend has no
measurable output, so its tutorial said so out loud rather than inventing one.
The standing order calls an unanchored capability a FINDING, and this closes it:
the number a user can check is **the version string in the Solver Setup table**.

Writing it found four real defects, all user-visible, none failing any test:

======================  ==================================================
``ElmerSolver``         ``ELMER SOLVER (v 26.2) STARTED AT: 2026/08/20 19:15:27``
``openEMS``             ``| openEMS 64bit -- version v0.37.0-rc1``
``FastHenry``           ``FastHenry Version 3.0.1 (28May12)   see file ...``
``palace``              *(prints no version at all)*
======================  ==================================================

⚠⚠ **Elmer is the bad one.** Its line carries a RUN TIMESTAMP, so the version
column changed every time the user pressed Re-detect. A version that is
different each time you look at it is worse than no version, because it makes
the whole table look untrustworthy — and nothing caught it, because nothing
read that column.

**What is asserted, and why each rule:**

1. **Every backend's REAL ``--version`` output normalises to its true version.**
   The fixtures below are verbatim strings captured from the binaries on
   2026-08-20 — not invented, and not paraphrased.
2. **A timestamp is never mistaken for a version.** Elmer's date is
   ``2026/08/20`` (slashes) and its clock ``19:15:27`` (colons); a looser
   pattern would pick one of them, which is precisely the trap.
3. **An absent version stays absent.** Palace prints none, so the answer is
   ``""``. A plausible-looking invented version is worse than a blank, because
   a user would report it back to us as fact.
4. **Help text is not a version.** Several backends run their version line
   straight into usage output.
5. **The fixtures still match the binaries on THIS box.** Every backend
   actually installed is probed for real and must report the version the
   docs quote — and since 2026-08-29 that half **enforces by default**
   rather than waiting to be switched on. See the long comment at check 6
   for why a fixture alone was not enough, and why an opt-IN was no better
   than no check at all.
6. **Solver Setup's path field (v1.15.0) — where a path comes from, and
   what may be saved.** The table's version column is only as good as the
   file it was read from, and since v1.15.0 a user can CHOOSE that file:
   * ``/opt/openEMS/bin`` is searched (Linux/macOS), and an openEMS there
     brings its ``/opt/openEMS/venv`` python with it — the exact install a
     GitHub issue reported as undetected, driven through find_backend on
     stand-in files, no root needed;
   * a saved path outranks the variable, PATH and the search, and a stale
     one falls through AND is said on the row (``saved_path_note``);
   * openEMS's python honours its own saved path (``openems_python``),
     between the variable and the venv search;
   * a pick is saved only when its check passes: the name detection looks
     for, a probe that starts / finishes / does not crash / is not a loader
     failure, and an answer that names the solver with the path cut out;
     for the python, a python's name, the deck's own imports and the marker;
   * ``save_path`` writes exactly where ``find_backend`` reads, refuses a
     check that did not pass, and detection writes nothing at all.
   Stand-in programs only (python scripts, ``.bat`` on Windows): no solver
   is needed and none is run here.

Pure python3 — no third-party imports. The parser checks (1-4) need no
binaries, because the fixtures ARE the binaries' output; the live
cross-check (5) probes whatever is installed and says out loud what was
absent. Measured 2026-08-21 with all seven backends present: ~1.5 s, of
which Elmer is ~0.7 s because `ElmerSolver --version` starts the solver.
FAST tier.
Pass: exit 0 and 'SOLVER VERSIONS GATE PASSED'.
Fail: exit 1 and 'SOLVER VERSIONS GATE FAILED'.
Opted out (``EMSTUDIO_VERSION_REFERENCE=0``) **while a live mismatch was
standing**: exit 3 and 'SOLVER VERSIONS GATE SKIPPED' — never the PASS
token, because a run that suppressed a mismatch did not earn one.
"""
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []


def check(name, ok, detail=""):
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


#: VERBATIM ``--version`` output, captured from the real binaries on this
#: project's Linux box, 2026-08-20. Keep them verbatim: the moment one is
#: "tidied up" it stops testing what the tool actually prints, which is the
#: only thing that matters here.
REAL_OUTPUT = [
    ("gmsh", "4.12.1", "4.12.1"),
    ("nec2", "nec2c 1.3.1", "1.3.1"),
    ("elmer", "ELMER SOLVER (v 26.2) STARTED AT: 2026/08/20 19:15:27", "26.2"),
    ("openems", "| openEMS 64bit -- version v0.37.0-rc1", "0.37.0-rc1"),
    ("fasthenry",
     "FastHenry Version 3.0.1 (28May12)        see file default_opts.c for d",
     "3.0.1"),
    # ⚠ 2512, not 2606, and that is DELIBERATE. The resolver was changed to
    # prefer the COMPLETE v2512 tree over the newer-but-hollow
    # `2606.0~rc2-1` stub, so 2512 is what Solver Setup shows a user. This
    # fixture kept quoting 2606 and the live cross-check could not say so,
    # because it only asserted when EMSTUDIO_VERSION_REFERENCE was set and
    # that export lives in ~/.profile — login shells only, so never CI and
    # never an agent run. Corrected 2026-08-29 once the check started
    # enforcing by default and went honestly red.
    ("openfoam", "OpenFOAM v2512 (ESI, apt-esi)", "2512"),
    ("palace", "", ""),
]


def main():
    print("EMStudio Solver Setup version-readout validation gate")
    from emstudio.setup.solvers import version_number

    # 1. every real string normalises to the version a user would quote
    for key, raw, want in REAL_OUTPUT:
        got = version_number(raw)
        check("%s reports %s" % (key, want or "no version (correctly blank)"),
              got == want, "got %r from %r" % (got, raw[:52]))

    # 2. the Elmer trap, stated as its own check so it cannot regress quietly
    elmer = version_number(
        "ELMER SOLVER (v 26.2) STARTED AT: 2026/08/20 19:15:27")
    check("a RUN TIMESTAMP is never read as a version "
          "(the column used to change every Re-detect)",
          elmer == "26.2" and "2026" not in elmer and ":" not in elmer,
          elmer)

    # 2b. ⚠ THE ORDERING RULE, and it needed a fixture to become real.
    # Measured 2026-08-20: on ALL SIX real backend strings the marked pattern
    # and the bare dotted pattern return the SAME answer, so "try the marked
    # one first" was defensive decoration rather than a tested property — a
    # rule that cannot fail is not a rule. Elmer's date escapes the dotted
    # pattern only because it uses SLASHES; a tool printing a DOTTED date is
    # the case that separates them, and dotted dates are a real convention.
    check("a DOTTED date does not beat the marked version "
          "(this is what makes the ordering rule load-bearing)",
          version_number("built 2026.08.20, version 1.2.3") == "1.2.3",
          version_number("built 2026.08.20, version 1.2.3"))

    # 3. never invent one
    for blank in ("", "   ", "no version information available",
                  "usage: solver [options]"):
        check("no version invented from %r" % blank[:34],
              version_number(blank) == "")

    # 4. help text following the version must not be swallowed into it
    check("a version does not run on into help text",
          version_number("FastHenry Version 3.0.1 (28May12)  see file "
                         "default_opts.c for d") == "3.0.1")

    # 5. a date-only line yields nothing rather than a date
    check("a date-only line yields no version, not a date",
          version_number("built 2026/08/20 19:15:27") == "",
          version_number("built 2026/08/20 19:15:27"))

    # 6. ⚠⚠ THE LIVE CROSS-CHECK. Everything above proves the PARSER is right
    # about strings captured on 2026-08-20. None of it proves those strings are
    # still what the binaries on this box print — and a fixture nobody
    # re-measures is exactly the claim that drifts.
    #
    # It is not theoretical. The Elmer CSC PPA ships DATED DEVEL SNAPSHOTS and
    # drops the previous one from the pool, so a routine `apt upgrade` moves
    # the installed solver underneath us without touching a line of EMStudio.
    # Should a snapshot ever bump the banner past "26.2", SEVEN surfaces quote
    # the old number — REAL_OUTPUT below, the docs/TUTORIALS.md version table,
    # two CHANGELOG lines, the version_number() docstring, the Elmer .sif
    # writer header, and the two live Elmer anchors — and before this check
    # every one of them would have stayed GREEN while going quietly wrong.
    # (⛳ The package version and the banner version are different numbers:
    # apt calls it 9.0-0ppa0-<date>, the solver calls itself 26.2. Only the
    # banner is user-visible, so only the banner is gated here.)
    #
    # A mismatch FAILS, and the message names the remedy: usually "the install
    # legitimately moved, update the fixture and the surfaces", not "the parser
    # broke". A gate that fails without saying what to do just gets muted.
    #
    # ⛳ An ABSENT backend is skipped and SAID OUT LOUD — never silently
    # counted as coverage. It must not fail the gate: FAST tier has to pass on
    # a bare box with no solvers, and checks 1-4 genuinely ran there. But a run
    # that live-checked NOTHING must not read like a run that live-checked
    # everything, so the count is printed either way.
    # ⚠⚠ THE LIVE TABLE DESCRIBES ONE MACHINE, SO ONLY THAT MACHINE MAY FAIL
    # ON IT (AJ's ruling, 2026-08-21).
    #
    # REAL_OUTPUT pins the REFERENCE box's versions — the numbers every doc,
    # tutorial and CHANGELOG quotes. That makes a mismatch mean two completely
    # different things depending on where it runs:
    #
    #   * on the reference box  -> the solver moved under the docs. REAL. Fail.
    #   * anywhere else         -> that developer simply has different solvers.
    #
    # Measured on the Windows work box 2026-08-21: gmsh 4.15.2 (table 4.12.1),
    # nec2 2.3.4 (table 1.3.1), OpenFOAM 2512 (table 2606) — three failures,
    # none of them a defect. Meanwhile CI is GREEN because the runner installs
    # none of these, so all seven skip. The gate therefore passed in CI, passed
    # on the reference box, and failed ONLY on a developer box — the one place
    # a developer actually runs the battery, which is how a red gets muted.
    #
    # ⛳ The parser checks (1-4 above) stay HARD everywhere. They test code, and
    # they are what caught the four user-visible defects this gate was written
    # for. Only the live cross-check is scoped, because only it is about one
    # machine's installed binaries.
    #
    # ⚠⚠ **A check nobody enables is a check that never runs — and this one
    # was never enabled.** (Measured 2026-08-29, and it is why the default
    # below is now the other way round.)
    #
    # The scoping above shipped as an OPT-IN: `EMSTUDIO_VERSION_REFERENCE=1`,
    # exported from the reference box's `~/.profile`. `~/.profile` is read by
    # LOGIN shells only, and `~/.bashrc` returns early when non-interactive —
    # so the variable is absent from every shell that actually runs the
    # battery (CI, a `python3 tests/validation/run_battery.py` from an editor
    # or an agent, a cron job). On the reference box itself, on that date, the
    # live probe read **OpenFOAM 2512 against a table saying 2606**, printed
    # the mismatch as advisory, and exited 0 with 'GATE PASSED'.
    #
    # And the mismatch was REAL, not a foreign developer's install: discovery
    # was deliberately changed to prefer the COMPLETE v2512 tree over the
    # newer-but-hollow `2606.0~rc2-1` stub, so the number Solver Setup shows a
    # user moved — while REAL_OUTPUT here and the docs/TUTORIALS.md version
    # table kept quoting 2606. That is EXACTLY the drift this check was
    # written to catch, standing in the open, reported by the gate, and green.
    # An advisory check plus an opt-in nobody's automation exports is not a
    # weaker check; it is decoration.
    #
    # ⛳ **So the default is now ENFORCE: any backend PRESENT on this box must
    # report the version the table claims.** Absent backends still skip, out
    # loud (FAST tier must stay green on a bare box with no solvers, where
    # checks 1-5 genuinely ran).
    #
    # AJ's one-machine ruling survives as an explicit OPT-OUT — set
    # `EMSTUDIO_VERSION_REFERENCE=0` on a developer box that legitimately
    # carries different solvers (the Windows work box: gmsh 4.15.2, nec2
    # 2.3.4). What it CANNOT do is buy a green: if opting out actually
    # suppressed a mismatch, the gate prints SKIPPED, returns 3, and names the
    # drift, because an exit code that claims success the run did not earn is
    # the entire disease this file exists to treat. Opting out on a box whose
    # solvers DO match the table costs nothing — nothing was hidden, so the
    # pass still stands. `=1` keeps working: it is simply the default now.
    from emstudio.setup.solvers import find_backend

    enforce = os.environ.get("EMSTUDIO_VERSION_REFERENCE", "1") not in ("", "0")

    covered, absent, drift = 0, [], []
    for key, _fixture, want in REAL_OUTPUT:
        info = find_backend(key)
        if not info.found:
            absent.append(key)
            continue
        covered += 1
        got = version_number(info.version)
        ok = (got == want)
        detail = ("reports %r" % got) if ok else (
            "installed reports %r but the table says %r — if the install "
            "legitimately moved, update REAL_OUTPUT above AND every surface "
            "quoting it: docs/TUTORIALS.md version table, CHANGELOG, the "
            "version_number() docstring, and for Elmer also "
            "emstudio/solvers/elmer/writer.py plus the open_coil_elmer / "
            "coil_inductance_elmer anchors" % (got, want))
        if not ok:
            drift.append("%s: installed %r vs table %r" % (key, got, want))
        if enforce:
            check("LIVE %s still reports %s" % (key, want or "no version"),
                  ok, detail)
        else:
            print("  {0}  LIVE {1} {2}".format(
                "ok  " if ok else "....", key, detail))

    # 7. Solver Setup's path field — see the docstring's item 6.
    _path_field_checks()

    if not enforce:
        # (!) not the warning-sign glyph: U+26A0 is outside cp1252, and on a
        # default Windows console this print DIED with UnicodeEncodeError
        # BEFORE the advisory text, the drift list and the PASS banner — the
        # exact safety net this branch exists to provide never printed. The
        # battery masked it by forcing PYTHONIOENCODING=utf-8 for child
        # gates; run STANDALONE the gate was a hard red on any stock
        # PowerShell/cmd console (reproduced on the work box, 2026-08-24).
        # Printed OUTPUT here stays ASCII-safe; docstrings can keep glyphs.
        print("  ....  (!) LIVE CROSS-CHECK OPTED OUT ON THIS BOX — "
              "EMSTUDIO_VERSION_REFERENCE=0, so the %d drift(s) above did NOT "
              "fail the checks. Enforcing is the DEFAULT; unset the variable "
              "to restore it. A suppressed drift still ends this run as "
              "SKIPPED (exit 3), never PASSED." % len(drift))
        if drift:
            print("  ....  drift seen (suppressed): %s" % "; ".join(drift))

    if absent:
        print("  ....  live cross-check SKIPPED (not installed): %s"
              % ", ".join(absent))
    print("  ....  live cross-check covered %d of %d backends%s"
          % (covered, len(REAL_OUTPUT),
             "" if covered else
             " — NONE INSTALLED, so nothing was checked against a real binary "
             "on this box"))

    if FAILURES:
        print("SOLVER VERSIONS GATE FAILED (%d)" % len(FAILURES))
        return 1
    # Only reachable with the opt-out set AND a mismatch it swallowed: with
    # enforcement on, a drift is already a FAILURE above. A skip must never
    # print the PASS token, so this prints its own and returns its own code —
    # distinct from 1 so a caller can tell "your box differs from the
    # reference table" from "the parser broke".
    if drift:
        print("SOLVER VERSIONS GATE SKIPPED (live cross-check opted out while "
              "%d drift(s) stood: %s)" % (len(drift), "; ".join(drift)))
        return 3
    print("SOLVER VERSIONS GATE PASSED")
    return 0


# --- Solver Setup's path field (v1.15.0) --------------------------------------

def _fake_os(present=(), name=None, environ=None, which=None):
    """A stand-in ``os`` for the resolver module ONLY (``solvers.os``):

    * ``path.isfile`` / ``access`` answer True for exactly ``present`` —
      a file system with /opt/openEMS in it, without root and without
      touching the real /opt;
    * ``name`` overrides ``os.name`` (simulated Windows);
    * ``environ`` replaces the environment the resolver reads.

    The real ``os`` module is never modified: patching it would reach every
    other module in this process, including the import machinery.
    """
    import types
    fake_path = types.ModuleType("os.path")
    fake_path.__dict__.update(os.path.__dict__)
    fake = types.ModuleType("os")
    fake.__dict__.update(os.__dict__)
    fake.path = fake_path
    if present is not None:
        present = set(present)
        fake_path.isfile = lambda p: p in present
        fake_path.exists = lambda p: p in present
        fake_path.isdir = lambda p: False
        fake.access = lambda p, mode: p in present
    if name is not None:
        fake.name = name
    fake.environ = dict(environ if environ is not None else
                        {k: v for k, v in os.environ.items()
                         if not k.startswith("EMSTUDIO_")})
    return fake


class _Group(object):
    """A FreeCAD parameter group in a dict; records every write."""

    def __init__(self):
        self.d, self.writes = {}, []

    def GetString(self, key, default=""):
        return self.d.get(key, default)

    def SetString(self, key, value):
        self.writes.append(("SetString", key, value))
        self.d[key] = value

    def RemString(self, key):
        self.writes.append(("RemString", key))
        self.d.pop(key, None)

    def GetBool(self, key, default=False):
        return self.d.get(key, default)

    def SetBool(self, key, value):
        self.writes.append(("SetBool", key, value))
        self.d[key] = value


def _program(folder, name, body):
    """A runnable stand-in called ``name`` whose behaviour is python ``body``.

    POSIX: an executable script with this interpreter on its #! line.
    Windows: ``name.bat`` calling this interpreter on ``name_impl.py`` (a
    .bat is a program there, and the resolver's own suffix list has it).
    Returns the path a user would pick. ``ARGV0`` in ``body`` is that path
    on both (on Windows sys.argv[0] would be the _impl.py, not the .bat).

    The interpreter is a real python (_a_python), never sys.executable
    blindly: under freecadcmd / the AppImage sys.executable is FreeCAD
    itself, so every stand-in answered with FreeCAD's banner and the gate
    failed 6-10 of its own checks there (measured 2026-10-25, final check).
    ``-E`` because the 1.1.4 AppImage exports PYTHONHOME=<mount>/usr, which
    a host python inherits through the product's probe and dies on before
    its first line ("No module named 'encodings'"). A stand-in's body uses
    the stdlib only, so ignoring PYTHON* variables costs it nothing.
    """
    os.makedirs(folder, exist_ok=True)
    py = _a_python()
    # No python by name on PATH under FreeCAD: fall back to this process's
    # interpreter (the gate's own "an interpreter named python* exists"
    # check FAILs in that case, so the fallback cannot hide anything).
    interp, flag = (py, " -E") if py else (sys.executable, "")
    if os.name == "nt":
        impl = os.path.join(folder, name + "_impl.py")
        with open(impl, "w", encoding="utf-8") as fh:
            fh.write("import os, sys, time\n"
                     "ARGV0 = os.environ.get('EMST_ARGV0', sys.argv[0])\n"
                     + body)
        prog = os.path.join(folder, name + ".bat")
        with open(prog, "w", encoding="utf-8") as fh:
            # %~f0: the .bat's own full path, for ARGV0. The exit code of
            # the python line is the .bat's own (measured on the VM).
            fh.write('@set "EMST_ARGV0=%~f0"\n@"{0}"{1} "{2}" %*\n'.format(
                interp, flag, impl))
        return prog
    prog = os.path.join(folder, name)
    with open(prog, "w", encoding="utf-8") as fh:
        # One argument after the interpreter is all a Linux #! line takes,
        # so " -E" is the whole of it.
        fh.write("#!{0}{1}\nimport os, sys, time\nARGV0 = sys.argv[0]\n{2}"
                 .format(interp, flag, body))
    os.chmod(prog, 0o755)
    return prog


def _a_python():
    """An interpreter whose NAME is a python's (the check refuses any
    other), for the import half: this one, or python3 from PATH when this
    process runs under another name (freecadcmd)."""
    import re
    import shutil
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    if re.match(r"^pythonw?(\d+(\.\d+)*)?$", base, re.I):
        return sys.executable
    return shutil.which("python3") or shutil.which("python") or ""


def _path_field_checks():
    import shutil
    import tempfile
    import types

    from emstudio.setup import solvers as S

    print(" Solver Setup path field (v1.15.0):")
    saved = {n: getattr(S, n) for n in (
        "os", "shutil", "_pref_path", "_probe_version", "_managed_dirs",
        "_platform_dirs", "VERSION_PROBE_TIMEOUT_S",
        "OPENEMS_IMPORT_TIMEOUT_S")}
    real_fc = sys.modules.get("FreeCAD")
    real_pp = os.environ.get("PYTHONPATH")
    real_path_env = os.environ.get("PATH", "")
    # Where each resolver route says a path came from, as the row words it
    # — filled by 7a-7c from REAL resolver answers, checked after 7c.
    routes = {}
    tmp = tempfile.mkdtemp(prefix="emstudio-pathfield-")
    banner = "| openEMS 64bit -- version v0.37.0-rc1"
    try:
        # Stand-ins every resolver step below shares: no managed (Windows
        # installer) or Homebrew dirs, and a version probe that answers like
        # openEMS without running anything.
        S._managed_dirs = lambda key: ()
        S._platform_dirs = lambda: ()
        S._probe_version = lambda path, args: banner

        # --- 7a. /opt/openEMS is searched (the GitHub issue's install) ----
        oems = S.BACKENDS["openems"]
        posix = os.name != "nt"
        check("/opt/openEMS/bin is searched for openEMS on Linux/macOS "
              "(never on Windows, where it names no install)",
              ("/opt/openEMS/bin" in oems.extra_dirs) == posix,
              str(oems.extra_dirs))
        if posix:
            home = os.path.expanduser("~/opt/openEMS/bin")
            dirs = list(oems.extra_dirs)
            # A named FAIL, never a crash, when either folder is missing.
            check("...AFTER ~/opt/openEMS/bin, so an existing per-user "
                  "install still wins", home in dirs
                  and "/opt/openEMS/bin" in dirs
                  and dirs.index(home) < dirs.index("/opt/openEMS/bin"),
                  str(dirs))
            # The reported layout, on stand-in files: update_openEMS.sh
            # /opt/openEMS --python. Nothing on PATH, no preference, no
            # variable — only the search can find it.
            exe = "/opt/openEMS/bin/openEMS"
            venv_py = "/opt/openEMS/venv/bin/python"
            S.os = _fake_os(present=(exe, venv_py))
            S.shutil = types.SimpleNamespace(which=lambda name: None)
            S._pref_path = lambda key: ""
            info = S.find_backend("openems")
            check("openEMS installed at /opt/openEMS is FOUND (it was "
                  "MISSING before v1.15.0)",
                  info.found and info.path == exe and info.source == "probe",
                  "found=%r path=%r source=%r" % (info.found, info.path,
                                                  info.source))
            routes["standard folder"] = S.source_words("openems", info.source)
            py, src = S.openems_python_info()
            check("...and its /opt/openEMS/venv python with it",
                  (py, src) == (venv_py, "venv"), "%r %r" % (py, src))

        # --- 7b. the saved path outranks the variable, PATH and search ----
        root = os.path.join(tmp, "fs")
        pref = os.path.join(root, "mine", "openEMS")
        env = os.path.join(root, "env", "openEMS")
        on_path = os.path.join(root, "usr", "openEMS")
        prefs = {"openems": pref}
        S.os = _fake_os(present=(pref, env, on_path),
                        environ={"EMSTUDIO_OPENEMS": env})
        S.shutil = types.SimpleNamespace(
            which=lambda name: on_path if name == "openEMS" else None)
        S._pref_path = lambda key: prefs.get(key, "")
        info = S.find_backend("openems")
        check("a saved path wins over EMSTUDIO_OPENEMS, PATH and the search",
              info.source == "pref" and info.path == pref,
              "source=%r path=%r" % (info.source, info.path))
        check("...and the row says so in words",
              S.source_words("openems", info.source) == "your saved path")
        # The variable's route, nothing saved: what the row calls it.
        prefs["openems"] = ""
        info = S.find_backend("openems")
        routes["EMSTUDIO_OPENEMS"] = S.source_words("openems", info.source)
        prefs["openems"] = os.path.join(root, "deleted", "openEMS")
        S.os = _fake_os(present=(on_path,))
        info = S.find_backend("openems")
        check("a saved path that is gone falls through to PATH (the run "
              "still works)", info.source == "path" and info.path == on_path,
              "source=%r" % info.source)
        routes["PATH"] = S.source_words("openems", info.source)
        note = S.saved_path_note("openems", info.source)
        check("...and the row SAYS the saved path is not being used",
              "is not being used" in note and "no longer exists" in note,
              note)
        check("no note when the saved path IS the one in use",
              S.saved_path_note("openems", "pref") == "")

        # --- 7c. openEMS's python honours its own saved path ---------------
        oexe = os.path.join(root, "o", "bin", "openEMS")
        venv_py = os.path.join(root, "o", "venv", "bin", "python")
        mine = os.path.join(root, "myvenv", "bin", "python")
        envpy = os.path.join(root, "envvenv", "bin", "python")
        prefs.clear()
        prefs.update({"openems": oexe, S.OPENEMS_PYTHON_KEY: mine})
        S.os = _fake_os(present=(oexe, venv_py, mine, envpy))
        got = S.openems_python_info()
        check("the saved openEMS python wins over the venv beside openEMS",
              got == (mine, "pref"), str(got))
        check("find_openems_python (what every run calls) returns it",
              S.find_openems_python() == mine, str(S.find_openems_python()))
        # AJ's ruling, 2026-10-25: the saved python outranks the variable,
        # the same order as every binary row (it shipped the other way round
        # in the first build). Both present: the saved one must win.
        S.os = _fake_os(present=(oexe, venv_py, mine, envpy),
                        environ={"EMSTUDIO_OPENEMS_PYTHON": envpy})
        got = S.openems_python_info()
        check("the saved openEMS python outranks EMSTUDIO_OPENEMS_PYTHON "
              "(the same order as every row)", got == (mine, "pref"), str(got))
        check("...and the row has no 'not being used' note then",
              S.saved_path_note(S.OPENEMS_PYTHON_KEY, got[1]) == "")
        # The saved python gone, the variable set: the variable is used, and
        # the row says why the saved one is not.
        S.os = _fake_os(present=(oexe, venv_py, envpy),
                        environ={"EMSTUDIO_OPENEMS_PYTHON": envpy})
        got = S.openems_python_info()
        check("a saved python that is gone falls through to "
              "EMSTUDIO_OPENEMS_PYTHON", got == (envpy, "env"), str(got))
        routes["EMSTUDIO_OPENEMS_PYTHON"] = S.source_words(
            S.OPENEMS_PYTHON_KEY, got[1])
        note = S.saved_path_note(S.OPENEMS_PYTHON_KEY, got[1])
        check("...and the row says the saved one is not used, and why",
              "is not being used" in note and "no longer exists" in note, note)
        S.os = _fake_os(present=(oexe, venv_py))
        got = S.openems_python_info()
        check("a saved python that is gone falls back to the venv search",
              got == (venv_py, "venv"), str(got))
        routes["venv beside openEMS"] = S.source_words(S.OPENEMS_PYTHON_KEY,
                                                       got[1])
        # "your saved path" is the claim this feature exists to make TRUE:
        # a row found by PATH or a search that called itself the user's
        # saved path would be exactly the confusion the field removes (a
        # mutant mapping PATH and the search to it passed every check here
        # until the review round, 2026-10-25). Each route above is a REAL
        # resolver answer, so this pins the words end to end. The /opt
        # (standard folder) route is POSIX-only (7a).
        want = {k: k for k in routes}
        check("every route is named for what it is — 'your saved path' only "
              "for a saved one (%d routes)" % len(routes),
              routes == want and len(routes) >= 4, repr(routes))
        # OpenFOAM's row on Windows has NO Browse…/Clear (path_field_note),
        # so its note must not send the user to them.
        S.os = _fake_os(present=None, name="nt")
        # "bob": a declared example user (doc_counts refuses any other
        # name in a home path in a published file).
        S._pref_path = lambda key: (r"C:\Users\bob\OpenFOAM\etc\bashrc"
                                    if key == "openfoam" else "")
        win_saved = S.saved_path_note("openfoam", "wsl:EMStudio-OpenFOAM")
        # The note is printed through ascii(): it names the menu path with
        # "▸", which a default Windows console (cp1252) cannot encode — the
        # first VM run of this check DIED there with UnicodeEncodeError and
        # took every later check with it (2026-10-25). This gate's printed
        # output stays ASCII-safe (see the opt-out banner's comment).
        check("Windows: a stray 'openfoam' preference is named WITHOUT "
              "pointing at buttons that row does not have",
              "not being used" in win_saved and "Browse" not in win_saved
              and "Clear it" not in win_saved
              and "Edit parameters" in win_saved, ascii(win_saved))

        # --- 7d. what a Browse… pick must pass ------------------------------
        S.os, S.shutil, S._pref_path = saved["os"], saved["shutil"], \
            saved["_pref_path"]
        S._probe_version = saved["_probe_version"]
        progs = os.path.join(tmp, "progs")
        # The ARGUMENT CONTRACT of the real programs, kept by the stand-ins
        # that must pass: the real openEMS answers `--help` and ABORTS on
        # anything else (`--version` included — see BACKENDS), gmsh answers
        # `--version`. A stand-in that printed its banner whatever it was
        # asked let the check be switched to `openEMS --version` with every
        # check green (review, 2026-10-25) — and that call refuses the REAL
        # openEMS as a crash. Here a wrong argument kills the stand-in:
        # SIGTERM on Linux/macOS (no core dump), 0xC0000005 on Windows.
        def answers_only(arg, line):
            return ("if sys.argv[1:] != [%r]:\n"
                    "    sys.stderr.write('stand-in: asked %%r, not %s\\n'"
                    " %% (sys.argv[1:],))\n"
                    "    sys.stderr.flush()\n"
                    "    if os.name == 'nt':\n"
                    "        os._exit(-1073741819)\n"
                    "    import signal\n"
                    "    os.kill(os.getpid(), signal.SIGTERM)\n"
                    "print(%r)\n" % (arg, arg, line))
        good = _program(os.path.join(progs, "good"), "openEMS",
                        answers_only("--help", banner))
        c = S.check_path("openems", good)
        check("a program that answers like openEMS is accepted, with its "
              "version — asked `--help` ONLY, as the real one must be",
              c.ok and c.version == "0.37.0-rc1",
              "%r %r" % (c.ok, c.reason))
        gm = _program(os.path.join(progs, "gm"), "gmsh",
                      answers_only("--version", "4.12.1"))
        c = S.check_path("gmsh", gm)
        check("gmsh's bare-number answer is accepted (it never names "
              "itself) — asked `--version`, its own probe", c.ok, c.reason)
        refused = []

        def refuse(label, key, path, words):
            c = S.check_path(key, path)
            check("REFUSED: " + label, (not c.ok) and words in c.reason,
                  c.reason[:150])
            refused.append(c)

        sar = _program(os.path.join(progs, "sar"), "sar_calc",
                       "print('| SAR calculation for openEMS')\n")
        refuse("a sibling tool whose banner names openEMS (sar_calc — "
               "measured)", "openems", sar, "this file is called")
        imp = _program(os.path.join(progs, "imp"), "openEMS",
                       "print('hello world 1.0')\n")
        refuse("a file named openEMS that does not answer like it", "openems",
               imp, "does not look like openEMS")
        # gmsh's bare-number escape is gmsh's ONLY: a script named openEMS
        # printing "1.0" was accepted as "openEMS (FDTD) v1.0" while the
        # escape covered every backend (review, 2026-10-25). It answers
        # `--help` as the real one does, so only the identity rule can
        # refuse it.
        bare = _program(os.path.join(progs, "bare"), "openEMS",
                        answers_only("--help", "1.0"))
        refuse("a file named openEMS that answers with ONLY a number (the "
               "bare-version form is gmsh's alone)", "openems", bare,
               "does not look like openEMS")
        if posix:
            # A program inside an AppImage's mount — /tmp/.mount_<random>,
            # a new folder every FreeCAD launch. A REAL, otherwise valid
            # gmsh stand-in (the same one accepted above), so only the
            # mount rule can refuse it. FreeCAD 1.1.4's bundled gmsh was
            # accepted and saved there until the review round (2026-10-25).
            mnt = tempfile.mkdtemp(prefix=".mount_EMSTgate", dir="/tmp")
            try:
                mgm = _program(os.path.join(mnt, "usr", "bin"), "gmsh",
                               answers_only("--version", "4.12.1"))
                refuse("a program inside an AppImage's mount (a new folder "
                       "every launch)", "gmsh", mgm, "inside FreeCAD's AppImage")
            finally:
                shutil.rmtree(mnt, ignore_errors=True)
        # The program's own PATH holds the word "openEMS" (folder openEMS-x);
        # an answer that only echoes argv[0] must not pass for the banner.
        echo = _program(os.path.join(progs, "openEMS-tools"), "openEMS",
                        "print(ARGV0 + ' 1.0')\n")
        refuse("an answer that names openEMS only by echoing its own path",
               "openems", echo, "does not look like openEMS")
        # Windows and macOS file systems ignore case, so a program there may
        # echo its path in a case the pick did not use; the cut must still
        # find it. macOS is SIMULATED off Windows/macOS (the fold is read at
        # call time through _is_mac); on Windows it is native.
        shout = _program(os.path.join(progs, "openEMS-loud"), "openEMS",
                         "print(ARGV0.upper() + ' 1.0')\n")
        real_is_mac = S._is_mac
        if os.name != "nt":
            S._is_mac = lambda: True
        try:
            refuse("...echoed in ANOTHER case, on a case-blind file system "
                   "(Windows / macOS)", "openems", shout,
                   "does not look like openEMS")
        finally:
            S._is_mac = real_is_mac
        if os.name == "nt":
            # SIGNED exit codes: os._exit(0xC0000135) overflows a C int on
            # Windows and exits 1 with a traceback instead (measured on the
            # VM, 2026-10-25 — the first Windows run passed these stand-ins
            # for that reason). -1073741515 IS 0xC0000135 as a DWORD.
            loader = _program(os.path.join(progs, "dll"), "openEMS",
                              "print(%r, flush=True)\nos._exit(-1073741515)\n"
                              % banner)
            refuse("a program Windows cannot load (0xC0000135, a missing DLL)",
                   "openems", loader, "could not run here")
            crash = _program(os.path.join(progs, "crash"), "openEMS",
                             "print(%r, flush=True)\nos._exit(-1073741819)\n"
                             % banner)
            refuse("a program that crashes answering (0xC0000005)", "openems",
                   crash, "could not run here")
            txt = os.path.join(progs, "openEMS.txt")
            open(txt, "w").close()
            refuse("a file Windows cannot run (no .exe/.bat/.cmd)", "openems",
                   txt, "not a program Windows can run")
        else:
            loader = _program(os.path.join(progs, "ld"), "openEMS", (
                "sys.stderr.write(sys.argv[0] + ': error while loading shared "
                "libraries: libCSXCAD.so.0: cannot open shared object "
                "file\\n')\nsys.exit(127)\n").replace("sys.argv[0]", "ARGV0"))
            refuse("a loader failure (exit 127) — its message QUOTES the path, "
                   "which names openEMS", "openems", loader,
                   "could not run here (exit 127)")
            # SIGTERM, not SIGABRT: same branch (a negative exit), and no
            # core dump left behind by every gate run.
            crash = _program(os.path.join(progs, "crash"), "openEMS",
                             "print(%r, flush=True)\nimport signal\n"
                             "os.kill(os.getpid(), signal.SIGTERM)\n" % banner)
            refuse("a program killed by a signal while answering", "openems",
                   crash, "it crashed answering")
            noexec = os.path.join(progs, "noexec", "openEMS")
            os.makedirs(os.path.dirname(noexec))
            with open(noexec, "w") as fh:
                fh.write("#!/bin/sh\necho '%s'\n" % banner)
            os.chmod(noexec, 0o644)
            refuse("a file that is not executable", "openems", noexec,
                   "is not executable")
        slow = _program(os.path.join(progs, "slow"), "openEMS",
                        "time.sleep(8)\nprint(%r)\n" % banner)
        S.VERSION_PROBE_TIMEOUT_S = 2         # the gate's clock, not 10 s
        try:
            refuse("a program that does not answer in time", "openems", slow,
                   "did not answer")
        finally:
            S.VERSION_PROBE_TIMEOUT_S = saved["VERSION_PROBE_TIMEOUT_S"]
        refuse("a folder", "openems", progs, "is a folder")
        refuse("a file that does not exist", "openems",
               os.path.join(progs, "nowhere", "openEMS"), "does not exist")
        refuse("nothing chosen", "openems", "", "No file was chosen")

        # The python field. Stub modules on PYTHONPATH stand in for numpy,
        # CSXCAD and openEMS: the check imports exactly what a deck does,
        # and the runner's environment keeps the user's PYTHONPATH.
        stubs = os.path.join(tmp, "stubs")
        for mod, body in (("numpy", ""),
                          ("CSXCAD", "class ContinuousStructure: pass\n"),
                          ("openEMS", "__version__ = '9.9-stub'\n"
                                      "class openEMS: pass\n")):
            os.makedirs(os.path.join(stubs, mod))
            with open(os.path.join(stubs, mod, "__init__.py"), "w") as fh:
                fh.write(body)
        # numpy is stubbed HERE too, so the refusal is CSXCAD's: the deck
        # imports numpy first, and a box whose python has no numpy (the
        # Mac's Command Line Tools python, measured 2026-10-25) would
        # otherwise refuse on numpy and never reach the module under test.
        broken = os.path.join(tmp, "broken")
        os.makedirs(os.path.join(broken, "CSXCAD"))
        os.makedirs(os.path.join(broken, "numpy"))
        open(os.path.join(broken, "numpy", "__init__.py"), "w").close()
        with open(os.path.join(broken, "CSXCAD", "__init__.py"), "w") as fh:
            fh.write("raise ImportError('stub: these modules are absent')\n")
        py = _a_python()
        if py:
            os.environ["PYTHONPATH"] = stubs
            # A PYTHONHOME naming the HOST's library, as FreeCAD's 1.1.4
            # AppImage sets it: a check that inherited it unfiltered would
            # kill the interpreter before its first line ("No module named
            # encodings") and refuse a correct pick. The runner drops it
            # (foreign_python_env); so must the check.
            real_home = os.environ.get("PYTHONHOME")
            os.environ["PYTHONHOME"] = os.path.join(tmp, "not-a-python-home")
            try:
                c = S.check_path(S.OPENEMS_PYTHON_KEY, py)
            finally:
                if real_home is None:
                    os.environ.pop("PYTHONHOME", None)
                else:
                    os.environ["PYTHONHOME"] = real_home
            check("a python that imports what a deck imports is accepted — "
                  "in the RUNNER's environment (a host PYTHONHOME dropped)",
                  c.ok and c.version == "9.9-stub", c.reason[:150])
            os.environ["PYTHONPATH"] = broken
            c = S.check_path(S.OPENEMS_PYTHON_KEY, py)
            check("REFUSED: a python without the openEMS modules, in the "
                  "import's own words", not c.ok and "these modules are absent"
                  in c.reason, c.reason[:150])
            refused.append(c)
            # Windows' "DLL load failed" (the modules are there, openEMS's
            # DLLs are not where a run looks): the refusal must name the
            # remedy, not only the import's words (review, 2026-10-25).
            # Simulated with that exact message, so it runs on every OS.
            dll = os.path.join(tmp, "dll")
            os.makedirs(os.path.join(dll, "CSXCAD"))
            os.makedirs(os.path.join(dll, "numpy"))
            open(os.path.join(dll, "numpy", "__init__.py"), "w").close()
            with open(os.path.join(dll, "CSXCAD", "__init__.py"), "w") as fh:
                fh.write("raise ImportError('DLL load failed while importing "
                         "CSXCAD: The specified module could not be "
                         "found.')\n")
            os.environ["PYTHONPATH"] = dll
            c = S.check_path(S.OPENEMS_PYTHON_KEY, py)
            check("REFUSED: a Windows DLL-load failure names where a run "
                  "looks for openEMS's DLLs (EMSTUDIO_OPENEMS_DLL_DIR)",
                  not c.ok and "DLL load failed" in c.reason
                  and "EMSTUDIO_OPENEMS_DLL_DIR" in c.reason, c.reason[-160:])
            refused.append(c)
        else:
            # A FAIL, not a note: a skip that still ends in PASSED is the
            # shape this project keeps finding in its gates. Unreachable
            # under python3 (sys.executable is a python by name); under
            # freecadcmd _a_python falls back to python3/python on PATH.
            check("an interpreter named python* exists to run the python "
                  "check's import half", False,
                  "none found: sys.executable=%r, no python3/python on PATH"
                  % sys.executable)
        silent = _program(os.path.join(progs, "silent"), "python",
                          "pass\n")
        refuse("a 'python' that exits 0 without running the imports",
               S.OPENEMS_PYTHON_KEY, silent, "cannot run an openEMS model")
        # A python that never finishes importing (a hung network share, an
        # antivirus stall): refused at the check's own timeout. In the
        # dialog the check holds every Browse…/Clear and Re-detect until it
        # returns, so without the timeout the path field would stay dead
        # until the dialog closed. Nothing pinned the timeout until the
        # review round (2026-10-25: removing it passed every check).
        hang = _program(os.path.join(progs, "hang"), "python",
                        "time.sleep(8)\n")
        S.OPENEMS_IMPORT_TIMEOUT_S = 2        # the gate's clock, not 60 s
        try:
            refuse("a 'python' that does not finish importing in time",
                   S.OPENEMS_PYTHON_KEY, hang, "did not finish importing")
        finally:
            S.OPENEMS_IMPORT_TIMEOUT_S = saved["OPENEMS_IMPORT_TIMEOUT_S"]
        # The name is checked BEFORE anything runs: this stand-in writes a
        # file if it is ever started, and must not be.
        ran = os.path.join(tmp, "ran-it")
        tripwire = _program(os.path.join(progs, "trip"), "openEMS",
                            "open(%r, 'w').close()\n" % ran)
        refuse("the openEMS PROGRAM picked as its python (it aborts on -c — "
               "measured)", S.OPENEMS_PYTHON_KEY, tripwire,
               "is not a python interpreter")
        check("...refused WITHOUT being run", not os.path.exists(ran))
        # The check imports the way a deck does ONLY while its lines are the
        # deck's: compare them with writer.py's (which needs FreeCAD to run,
        # so the text is read, not executed). IN ORDER AND IN FULL: every
        # w("...") line from `import os, sys` up to `sim_path = ...`. Until
        # the review round (2026-10-25) this only asked that each line here
        # appear SOMEWHERE in writer.py, so an import added to the deck (or
        # the DLL wiring moved below the imports) passed while the check
        # stopped importing what a run imports.
        import ast
        import re as _re
        # ⚠ ONE conditional block is read apart (v1.15.0 integration,
        # 2026-10-25): the openEMS lumped element (built in a separate tree)
        # writes `if load_specs:` lines between the imports and `sim_path` —
        # the load code and its version guard, for a deck WITH a load only.
        # Read as preamble they were "odd" lines and this check FAILED on a
        # correct writer (measured). They are not what every deck runs, so
        # they are not the check's to copy; what the check must still cover
        # is any MODULE a loaded deck imports there: each literal `import` /
        # `from` w() line in the block must name a module the preamble
        # already imports (today `import openEMS as _ld_oems`: the same
        # package as `from openEMS import openEMS`), or this check fails.
        # (The lumped.py code it pastes imports only inside its functions —
        # numpy, CSXCAD, json, math: the preamble's or the stdlib's.)
        # Anything else unreadable outside that block is still "odd".
        deck, started, odd, loaded = [], False, [], []
        base_ind, in_block = None, False
        w_line = r'^w\(("(?:[^"\\]|\\.)*")\)$'
        with open(os.path.join(_ROOT, "emstudio", "solvers", "openems",
                               "writer.py"), encoding="utf-8") as fh:
            for raw in fh:
                s = raw.strip()
                ind = len(raw) - len(raw.lstrip())
                if not started:
                    started = s == 'w("import os, sys")'
                    if started:
                        deck.append("import os, sys")
                        base_ind = ind
                    continue
                if in_block:
                    if s and ind <= base_ind:
                        in_block = False      # dedented: the block is over
                    else:
                        m = _re.match(w_line, s)
                        if m is not None:
                            loaded.append(ast.literal_eval(m.group(1)))
                        continue
                if s.startswith('w("sim_path'):
                    break
                if not s or s.startswith("#"):
                    continue
                if s == "if load_specs:" and ind == base_ind:
                    in_block = True
                    continue
                m = _re.match(w_line, s)
                if m is None:
                    odd.append(s)             # code the comparison can't read
                    continue
                text = ast.literal_eval(m.group(1))
                if text:                      # w("") is a blank deck line
                    deck.append(text)
        mods = {_re.match(r"(?:import|from)\s+([\w.]+)", t.strip()).group(1)
                .split(".")[0] for t in deck
                if _re.match(r"\s*(?:import|from)\s", t)}
        new_mods = sorted(
            {_re.match(r"(?:import|from)\s+([\w.]+)", t.strip()).group(1)
             .split(".")[0] for t in loaded
             if _re.match(r"\s*(?:import|from)\s", t)} - mods)
        check("the python check's DLL wiring + imports ARE the deck's own "
              "lines (writer.py, from `import os, sys` to `sim_path`), in "
              "order and in full (%d lines)" % len(deck),
              started and not odd and not new_mods
              and tuple(deck) == S._OPENEMS_DECK_PREAMBLE,
              "writer=%r odd=%r check=%r; a loaded deck's block: %d line(s), "
              "modules the preamble does not import: %r" % (
                  deck, odd, S._OPENEMS_DECK_PREAMBLE, len(loaded),
                  new_mods or "none"))

        # --- 7e. what is written, and where --------------------------------
        grp = _Group()
        fake_fc = types.ModuleType("FreeCAD")
        fake_fc.ParamGet = lambda name: grp if name == S.PREF_GROUP \
            else _Group()
        sys.modules["FreeCAD"] = fake_fc
        for c in refused:
            try:
                S.save_path(c)
                check("save_path refuses a check that did not pass", False,
                      "it wrote " + repr(grp.d))
                break
            except ValueError:
                pass
        check("no refused pick was written (%d tried)" % len(refused),
              not grp.writes, repr(grp.writes))
        try:
            S.save_path(good)                  # a path, not a passing check
            check("save_path refuses a bare path", False)
        except ValueError:
            check("save_path refuses a bare path (only a PathCheck that "
                  "passed)", not grp.writes)
        S.save_path(S.check_path("openems", good))
        check("a passing pick is written under the backend's key",
              grp.d.get("openems") == good, repr(grp.d))
        S._probe_version = lambda path, args: banner
        info = S.find_backend("openems")
        check("...which is EXACTLY what find_backend reads (source pref)",
              info.source == "pref" and info.path == os.path.abspath(good),
              "source=%r path=%r" % (info.source, info.path))
        S.clear_saved_path("openems")
        check("Clear removes it", "openems" not in grp.d
              and grp.writes[-1] == ("RemString", "openems"),
              repr(grp.writes[-1:]))
        grp.writes[:] = []
        S._probe_version = lambda path, args: ""
        # A solver detection MUST find, planted first on PATH: on a box
        # with no solvers (the CI runner) install_plan found nothing, so a
        # detector that saved every path it found wrote nothing there and
        # this check passed — measured in review (2026-10-25, `env -i` and
        # an empty PATH). A REAL file found by the REAL shutil.which, so
        # "no writes" now always covers at least this hit.
        planted_dir = os.path.join(tmp, "planted")
        planted = _program(planted_dir, "nec2c", "print('nec2c 1.3.1')\n")
        os.environ["PATH"] = planted_dir + os.pathsep + real_path_env
        # An EMSTUDIO_NEC2 on this box would outrank PATH; set aside here.
        real_nec2_env = os.environ.pop("EMSTUDIO_NEC2", None)
        try:
            plan = S.install_plan()
        finally:
            os.environ["PATH"] = real_path_env
            if real_nec2_env is not None:
                os.environ["EMSTUDIO_NEC2"] = real_nec2_env
        hits = {i.backend.key: i.path for i in plan["found"]}
        check("detection writes NO preference (detect_all + install_plan) — "
              "with %d solver(s) found, the planted one among them"
              % len(hits),
              not grp.writes and os.path.normcase(hits.get("nec2", "")) ==
              os.path.normcase(os.path.abspath(planted)),
              "writes=%r found=%r" % (grp.writes, hits))
        # OpenFOAM on Windows: its resolver reads no bashrc preference
        # there, so a field would save a value nothing reads.
        S.os = _fake_os(present=None, name="nt")
        win_note = S.path_field_note("openfoam")
        c = S.check_path("openfoam", "C:/x/etc/bashrc")
        S.os = saved["os"]
        check("OpenFOAM has no path field on Windows, and the row says why",
              bool(win_note) and not c.ok and c.reason == win_note, win_note)
        check("...every other row has one", not any(
            S.path_field_note(k) for k in list(S.BACKENDS)
            + [S.OPENEMS_PYTHON_KEY] if not (k == "openfoam" and
                                              os.name == "nt")))
    finally:
        for n, v in saved.items():
            setattr(S, n, v)
        if real_fc is None:
            sys.modules.pop("FreeCAD", None)
        else:
            sys.modules["FreeCAD"] = real_fc
        if real_pp is None:
            os.environ.pop("PYTHONPATH", None)
        else:
            os.environ["PYTHONPATH"] = real_pp
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
