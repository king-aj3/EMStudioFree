# SPDX-License-Identifier: LGPL-2.1-or-later
"""Backend solver discovery.

EMStudio drives external open-source solvers as isolated subprocesses (the CENOS
licensing model: we never link or bundle GPL solver code). Before a backend can run we
must locate its executable. This module is deliberately Qt-free and GUI-free so it can
be exercised headlessly (``freecadcmd``, plain pytest) and reused by Solver Setup
(including its per-solver path field, which writes the preference below — only
after the pick passes ``check_path``) and the guided installer.

Resolution order for each binary:

1. An explicit path saved in FreeCAD preferences
   (``User parameter:BaseApp/Preferences/Mod/EMStudio/<key>``), when FreeCAD is present.
2. The ``EMSTUDIO_<KEY>`` environment variable.
3. A plain ``shutil.which`` lookup on ``PATH``.
4. A short list of common platform install locations (``Backend.extra_dirs``,
   e.g. ``~/opt/openEMS/bin`` then ``/opt/openEMS/bin`` for openEMS).

Nothing here raises on a missing solver; callers inspect the returned
:class:`SolverInfo` and surface guidance through the UI.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import threading

from emstudio import legal as _legal
from emstudio import procutil
import sys
from dataclasses import dataclass, field

# Import-light (stdlib only at module level), so this cannot cycle: the
# openfoam module imports solvers strictly inside functions.
from emstudio.setup import openfoam as _openfoam


def wsl2_clause(lead):
    """The WSL2 advice a Windows user of the WORKBENCH gets, after ``lead``
    — "install FreeCAD + EMStudio inside WSL2 (Ubuntu)": every Linux recipe
    then applies. "" for a host program without FreeCAD (``legal.HOST``):
    whether that program's own Linux build runs under WSL2 has not been
    measured, and advice nobody has tried is not given."""
    if _legal.in_freecad():
        return lead + "install FreeCAD + EMStudio inside WSL2 (Ubuntu)"
    return ""


def _own_interpreter_words():
    """The Python this program runs on, in words (it cannot host openEMS's
    wheels): FreeCAD's in the workbench, the host program's otherwise."""
    return "{0}'s own interpreter".format(_legal.host())


def _is_mac():
    """True on macOS. Read at CALL time so tests can patch ``sys.platform``.

    macOS is ``os.name == "posix"``, so every ``if os.name == "nt" ... else``
    in this module used to hand Mac users Debian apt commands. That is not a
    cosmetic wording bug: `sudo apt install …` cannot run on macOS at all, so
    Solver Setup was unusable there. Reported on the FreeCAD forum, 2026-08-01.
    """
    return sys.platform == "darwin"

#: Directories worth probing on macOS regardless of which backend we are after.
#: Homebrew installs to /opt/homebrew (Apple Silicon) or /usr/local (Intel), and
#: **FreeCAD launched from Finder does not inherit your shell PATH** — so
#: `brew install gmsh` could succeed while Detect Solvers still said MISSING.
#: Telling the user to fix their PATH was the 0.77.1 answer; looking in the
#: right place is the better one. MacPorts' /opt/local/bin is here for the same
#: reason (nec2c has a MacPorts port but no Homebrew formula).
MACOS_PROBE_DIRS = (
    "/opt/homebrew/bin",        # Homebrew, Apple Silicon
    "/usr/local/bin",           # Homebrew, Intel
    "/opt/local/bin",           # MacPorts
)


#: Homebrew's two bin folders (not MacPorts': the Mac build recipes name brew
#: formulae). check_prereqs looks here for a "bin" prerequisite, and
#: _MAC_PATH puts them first for every step of a Mac build plan — the same
#: Finder-PATH problem, at build time.
_MAC_BREW_BINS = MACOS_PROBE_DIRS[:2]
_MAC_PATH = 'export PATH="{0}:$PATH"; '.format(":".join(_MAC_BREW_BINS))


def _platform_dirs():
    """Extra probe directories that apply to every backend on this platform."""
    return MACOS_PROBE_DIRS if _is_mac() else ()


#: The ONLY definition of FastHenry's build flags. Every hint, plan and doc
#: string must interpolate this rather than spell the flags out.
#:
#: It is a single constant because the flag list had been written out in three
#: separate places, and a constant repeated in three places cannot be gated —
#: moving one copy changes nothing and the gate stays green. That is exactly how
#: this bug reached a user twice: v0.77.2 added the implicit-* pair for Apple
#: clang 15, and Apple clang 21 then made `-Wreturn-mismatch` an error too,
#: which the enumerated gate could not have caught.
#:
#: EXPECT THIS LIST TO GROW. FastHenry is K&R-era C; each compiler generation
#: promotes another legacy diagnostic to an error. Append, do not rewrite.
#:
#: `-std=gnu17` is NOT a suppression and is the reason the pattern above is not
#: quite enough on its own. GCC 15 defaults to **C23**, where an empty parameter
#: list `()` means "takes no parameters" instead of "unspecified". Every K&R
#: call in FastHenry then fails with `too many arguments to function` — a
#: SEMANTIC error that no `-Wno-` flag can reach, so the four suppressions below
#: were necessary but not sufficient. Pinning the dialect is the fix; older
#: GCC and every clang accept the flag, so it is safe everywhere. Found by
#: building on GCC 15.2.0, 2026-08-04.
FASTHENRY_CFLAGS = (
    "-O -DFOUR -m64 -fcommon -std=gnu17 "
    "-Wno-implicit-int "                    # main(argc, argv) with no return type
    "-Wno-implicit-function-declaration "   # calls before declaration
    "-Wno-return-mismatch"                  # bare `return;` from a non-void function
)

#: Individual flags, for gates that need to assert each is present.
FASTHENRY_REQUIRED_FLAGS = (
    "-fcommon",
    "-std=gnu17",
    "-Wno-implicit-int",
    "-Wno-implicit-function-declaration",
    "-Wno-return-mismatch",
)

# --- FastHenry on NATIVE WINDOWS ---------------------------------------------
# ⚠ The POSIX recipe above does NOT build on Windows, and no combination of
# flags makes it. MEASURED 2026-08-13 by building it here with mingw-w64 gcc
# 16.2.0 (ucrt64) — four distinct blockers, in the order they appear:
#
#   1. `-DFOUR` selects the BSD getrusage timers in resusage.h, which include
#      <sys/resource.h>. That header does not exist on mingw. Dropping FOUR
#      (and not defining FIVE) takes the header's own `#else` branch: no-op
#      timers, no POSIX includes. Cost is the timing report, not the solve.
#   2. induct.c defines a SunOS-era `matherr(struct exception *)`. mingw's
#      math.h does `#define matherr _matherr` and prototypes it taking
#      `struct _exception *`, so the definition collides. ⚠ A `-D` on the
#      command line CANNOT fix this — math.h is included first and its macro
#      wins. The rename has to happen in the source.
#   3. parse_command_line.c declares `long clock` and passes `&clock` to
#      `time()`. ⚠ THIS IS A REAL 64-BIT BUG, not a warning to silence:
#      Windows is LLP64, so `long` is 4 bytes while `time_t` is 8, and the
#      call writes 8 bytes into a 4-byte object. Linux is LP64 (both 8),
#      which is why it only ever bites here. Reported upstream.
#   4. `sbrk` and `gethostname` are unresolved at LINK time. Both are used
#      for REPORTING only — the run header's host line and the memory
#      statistics — so a shim object is honest. ⚠ The memory figures it
#      produces are meaningless on Windows and must not be quoted as
#      measurements.
#
# Plus one build-system quirk: the Makefile recurses with a bare `cd sparse;
# make`, and mingw installs the binary as `mingw32-make.exe` only, so the
# sub-make dies with "command not found" AFTER every source file has compiled.
# A `make.exe` copy on PATH is enough.
#
# Verified end to end: the resulting binary SOLVES (a 10 mm x 1 mm^2 copper bar
# at 1 MHz returns R = 0.000172414 ohm, exactly rho*L/A, and X = 0.0358 ohm =
# 5.7 nH), and runs on a bare `C:\Windows\system32` PATH — self-contained, so
# EMStudio can drive it as a plain subprocess.

#: Windows flags = the POSIX set minus -DFOUR. Derived, never spelled out, for
#: the same reason FASTHENRY_CFLAGS is a single constant.
FASTHENRY_WIN_CFLAGS = " ".join(
    f for f in FASTHENRY_CFLAGS.split() if f != "-DFOUR")

#: Source edits the Windows build requires: (relative path, old, new, why).
#: Each anchor must appear EXACTLY once or the build refuses — upstream moving
#: the line must fail loudly, not patch the wrong thing.
FASTHENRY_WIN_PATCHES = (
    ("induct.c", "int matherr(exc)", "int fh_unused_matherr(exc)",
     "collides with mingw math.h's _matherr prototype; a -D cannot win"),
    ("parse_command_line.c", "  long clock;", "  time_t clock;",
     "LLP64: time() writes 8 bytes into a 4-byte long"),
)

#: Link shim for the two POSIX symbols. Reporting only — see the note above.
FASTHENRY_WIN_SHIM_C = """\
/* Windows shims for POSIX symbols FastHenry uses for REPORTING only. */
#include <string.h>
#include <windows.h>

/* Memory accounting only. A constant makes the reported usage meaningless,
   which is preferable to a fake plausible number. */
void *sbrk(long incr) { (void)incr; return (void *)0; }

int gethostname(char *name, int len)
{
    DWORD n = (DWORD)len;
    if (GetComputerNameA(name, &n)) return 0;
    if (len > 0) { strncpy(name, "windows", len - 1); name[len - 1] = 0; }
    return 0;
}
"""

#: Source archive. A zip, not a clone: git is not a given on Windows.
FASTHENRY_WIN_SRC_URL = (
    "https://github.com/ediloren/FastHenry2/archive/refs/heads/master.zip")


# Preferences group used for per-backend binary overrides.
PREF_GROUP = "User parameter:BaseApp/Preferences/Mod/EMStudio"


@dataclass(frozen=True)
class Prereq:
    """A build/runtime prerequisite that must exist before installing a backend.

    ``kind`` selects the probe:
      * ``bin``  — an executable on PATH (``token`` = program name).
      * ``lib``  — a shared library (``token`` = library stem, e.g. ``openblas``).
      * ``pip``  — an importable python module (``token`` = module name).
      * ``xcode`` — macOS only: the Xcode command-line tools are installed.
    ``apt`` is the Debian/Ubuntu/Mint package that provides it, ``brew`` the
    Homebrew formula; ``why`` explains the failure it prevents (these are the
    install pitfalls learned the hard way). Leave ``brew`` empty when no
    formula is known — an invented formula name is worse than silence, because
    the user runs it, it fails, and they no longer trust any of the guidance.
    """

    name: str
    kind: str  # 'bin' | 'lib' | 'pip'
    token: str
    apt: str = ""
    why: str = ""
    brew: str = ""


@dataclass(frozen=True)
class Backend:
    """Static description of a solver backend EMStudio can drive."""

    key: str  # stable identifier, e.g. "openems"
    label: str  # human name, e.g. "openEMS (FDTD)"
    method: str  # numerical method, e.g. "FDTD"
    executables: tuple  # candidate binary names, first found wins
    version_args: tuple = ("--version",)
    # Package hints for the guided installer, per platform family.
    apt_package: str = ""
    brew_package: str = ""  # Homebrew formula, ONLY where one really exists
    pip_package: str = ""
    manual_hint: str = ""  # free-text instructions when no package exists
    homepage: str = ""
    # Extra directories to probe beyond PATH (platform-specific install spots).
    extra_dirs: tuple = ()
    # Source-build prerequisites, checked BEFORE a build so failures like the
    # missing-OpenBLAS one surface up front instead of mid-compile.
    prerequisites: tuple = ()
    # True when there is no distro package — the backend is built from source.
    source_build: bool = False
    # macOS ONLY, and only where the Mac build is a DIFFERENT build: when
    # non-empty these REPLACE ``prerequisites`` on a Mac (check_prereqs). A
    # second list rather than a platform flag per entry, because for openEMS
    # the two builds share almost nothing — the Linux one needs VTK, CGAL and
    # a packaged TinyXML; the measured Mac one needs none of the three.
    mac_prerequisites: tuple = ()


@dataclass
class SolverInfo:
    """Result of probing a :class:`Backend` on this machine."""

    backend: Backend
    # Resolved path, or "" if not found. find_backend's generic resolver makes
    # it ABSOLUTE (see _absolute: every runner starts it from another folder);
    # this comment has said "absolute" since v0.3.0 (2026-07-05), before any
    # code made it so.
    # OpenFOAM's is the bashrc its own resolver (setup/openfoam.py) chose.
    path: str = ""
    version: str = ""  # first line of `--version` output, best effort
    source: str = ""  # how it was found: pref | env | path | probe
    found: bool = field(init=False, default=False)

    def __post_init__(self):
        self.found = bool(self.path)


# --- Backend registry ------------------------------------------------------
# Written when Phase 1 shipped openEMS + NEC2 and Elmer/Palace were declared
# ahead of their writers so the preferences page and installer could enumerate
# the full roadmap. All of those writers exist now (emstudio/solvers/elmer/
# writer.py + writer3d.py, emstudio/solvers/palace/writer.py), each driven by a
# full runner, and OpenFOAM/FastHenry/Gmsh have since joined the registry.

BACKENDS = {
    "openems": Backend(
        key="openems",
        label="openEMS (FDTD)",
        method="EC-FDTD",
        executables=("openEMS", "openEMS.sh", "openems"),
        # ⚠⚠ "--help", NOT "--version": openEMS HAS NO --version. Since
        # v0.37 its command line is boost::program_options, and an unknown
        # option is an exception nobody catches, so "openEMS --version"
        # prints its banner and then ABORTS (SIGABRT, "terminate called
        # after throwing ... unrecognised option '--version'"; measured
        # 2026-10-17, v0.37.0-rc1 Linux). Every Detect Solvers and every
        # gate run probed it, and systemd-coredump kept each crash — 261 and
        # 409 cores in two of the v1.14.0 stages' gate runs alone (on
        # Windows the same uncaught throw is an abort() that Windows Error
        # Reporting records; macOS's ReportCrash keeps one too).
        # ⚠ A child RLIMIT_CORE of 0 would NOT have stopped it on this box:
        # its core_pattern pipes to systemd-coredump with the limit written
        # into the pattern itself, so a 0 limit is overridden (only the
        # kernel's special value 1 aborts a piped dump). Not crashing is the
        # fix, not hiding the crash.
        # "--help" is a real option there: same banner, then usage, exit 0.
        # The banner's "| openEMS 64bit -- version v0.37.0-rc1" is still the
        # FIRST line _probe_version accepts (the rule line above it starts
        # with "-", the usage lines below say "usage"/"option" or carry no
        # digit), so the reported version is byte-identical. Older builds
        # (v0.0.35/36, hand-parsed argv) take any first argument as the XML
        # file and print the same banner before failing to open it — as
        # they did for "--version".
        version_args=("--help",),
        # Dropped from Ubuntu 24.04+/Mint 22 archives — source build is the
        # official path on modern Linux; Windows has prebuilt zips.
        manual_hint=(
            "Linux: build from source — git clone --recursive "
            "https://github.com/thliebig/openEMS-Project.git && "
            "./update_openEMS.sh ~/opt/openEMS --python\n"
            "Windows: prebuilt zip from https://www.openems.de/"
        ),
        homepage="https://www.openems.de/",
        extra_dirs=(
            # The per-user prefix openEMS's own build instructions use
            # (`update_openEMS.sh ~/opt/openEMS --python`). FIRST, so every
            # install that resolved before /opt/openEMS was added below still
            # resolves to the same binary: a box with both keeps the one the
            # user built for themselves.
            os.path.expanduser("~/opt/openEMS/bin"),
            # The SYSTEM-WIDE prefix: `update_openEMS.sh /opt/openEMS
            # --python` puts the binary at /opt/openEMS/bin/openEMS and the
            # python venv at /opt/openEMS/venv (build_python.sh's default
            # venv dir is "venv" under the install path), so
            # find_openems_python's venv-beside-the-binary probe finds that
            # venv once this finds the binary. It was never probed: a Linux
            # user with exactly this install reported "the setup does not
            # detect that" (GitHub issue on EMStudioFree, 2026-10-21), and a
            # private-namespace /opt/openEMS reproduced it here (2026-10-25:
            # found=False, no python). POSIX only — on Windows "/opt/..." is
            # a drive-relative path that names nothing an installer writes.
            # No other system prefix is added: none has been reported or
            # measured, and a guessed one is a folder nobody installs to.
            *(() if os.name == "nt" else ("/opt/openEMS/bin",)),
            r"C:\opt\openEMS",
            r"C:\openEMS",
        ),
        source_build=True,
        prerequisites=(
            Prereq("C++ toolchain", "bin", "g++", "build-essential"),
            Prereq("CMake", "bin", "cmake", "cmake", brew="cmake"),
            Prereq("git", "bin", "git", "git", brew="git"),
            Prereq("HDF5 dev", "lib", "hdf5", "libhdf5-dev", brew="hdf5"),
            # No ``brew=`` on the next three since 2026-12-27: this list is the
            # LINUX build's. A Mac uses mac_prerequisites below, which needs
            # neither VTK nor CGAL and builds TinyXML itself.
            Prereq("VTK 9 dev", "lib", "vtkCommonCore", "libvtk9-dev"),
            Prereq("Boost dev", "lib", "boost_system", "libboost-all-dev", brew="boost"),
            Prereq("CGAL dev", "lib", "gmp", "libcgal-dev libgmp-dev"),
            Prereq("TinyXML dev", "lib", "tinyxml", "libtinyxml-dev"),
            Prereq("python venv", "bin", "python3", "python3-venv python3-setuptools cython3",
                   "PEP 668: python modules must install into a venv on Ubuntu 24.04+"),
        ),
        # THE MAC BUILD, as measured (MAC_BUILD_PLANS["openems"]). Until
        # 2026-12-27 a Mac was checked against the Linux list above, and three
        # of its rows could never be satisfied there or were never needed:
        #   * "boost_system" — Boost 1.92 ships no libboost_system at all (it
        #     is header-only now), so the row read MISSING on a Mac with Boost
        #     fully installed and the Build… button could not be pressed;
        #   * VTK and CGAL — the finished Mac build links neither (read off
        #     it with otool), and VTK alone drags in about 3.5 GB;
        #   * TinyXML — not in homebrew-core; the plan builds it.
        # python3.12 by name, not python3: Apple's own python3 is 3.9, and
        # the build was measured on Homebrew's 3.12.
        mac_prerequisites=(
            # kind "xcode", not ("bin", "clang++"): macOS ships /usr/bin/clang++
            # and /usr/bin/git as STUBS that exist with no tools installed, so
            # a which() test could never read "missing" (audit, 2026-12-27).
            Prereq("Xcode command-line tools (xcode-select --install)",
                   "xcode", "xcode-select"),
            Prereq("CMake", "bin", "cmake", brew="cmake"),
            Prereq("git", "bin", "git", brew="git"),
            Prereq("HDF5", "lib", "hdf5", brew="hdf5"),
            Prereq("Boost", "lib", "boost_thread", brew="boost"),
            Prereq("Python 3.12", "bin", "python3.12", brew="python@3.12"),
        ),
    ),
    "nec2": Backend(
        key="nec2",
        label="NEC2 (MoM wire antennas)",
        method="MoM",
        executables=("nec2c", "nec2", "nec2++"),
        # nec2c DOES have a version flag -- its own help advertises
        # "-v: print nec2c version number and exit", and it prints "nec2c 1.3".
        # This was "-h" with a comment claiming otherwise, which made
        # _probe_version scrape the help text and report the literal string
        # "-v: print nec2c version number and exit." as the version, straight
        # into the Solver Setup dialog. Measured on the M1 build host 2026-08-03.
        version_args=("-v",),
        apt_package="nec2c",
        homepage="https://www.qsl.net/5b4az/",
        # Same gap Elmer had, found by the same audit (2026-08-03): no Homebrew
        # formula means macOS users ALWAYS source-build this, and it declared no
        # search path at all. The user who reported the macOS bugs escaped it
        # only because he happened to `make install` into /usr/local/bin, which
        # MACOS_PROBE_DIRS covers. Someone building into ~/opt would not have.
        # Both paths are real: autotools with --prefix gives <prefix>/bin, and a
        # plain `make` leaves the binary in the source root (measured).
        extra_dirs=(
            os.path.expanduser("~/opt/nec2c/bin"),
            os.path.expanduser("~/opt/nec2c"),
            # nec2++ (necpp) is the other engine this backend accepts; CMake
            # leaves the binary in the build tree's src/.
            os.path.expanduser("~/opt/necpp-build/src"),
            os.path.expanduser("~/opt/necpp/build/src"),
        ),
    ),
    "fasthenry": Backend(
        key="fasthenry",
        label="FastHenry (quasi-static wire/bundle impedance)",
        method="PEEC/filament",
        executables=("fasthenry",),
        version_args=("-help",),
        # Not packaged in Ubuntu 24.04/Mint 22 — small C source build. FastHenry
        # is K&R-era C and every modern compiler needs the flag set in
        # FASTHENRY_CFLAGS; see that constant for why each entry is there.
        # Each became an ERROR by default one compiler generation apart, which is
        # how a build that worked for years starts failing: Apple clang 15 / GCC 14
        # promoted the implicit-* pair (20 errors in induct.c, reported on macOS
        # 26.5 arm64 2026-08-01), Apple clang 21 then promoted return-mismatch
        # (2 more errors in induct.c, measured on the M1 build host 2026-08-03),
        # and GCC 15 changed the DEFAULT DIALECT to C23, which is not a warning
        # at all (measured 2026-08-04). ADDING A COMPILER IS NOT A FIX: the list
        # only ever grows, so treat a new hard error here as expected
        # maintenance, not a surprise.
        #
        # LICENCE — the story moved TWICE; state it precisely or not at all.
        # It said "LGPL" from the first commit until 2026-08-04: wrong (no such
        # grant exists for the M.I.T. material). Then "1994 M.I.T. header,
        # redistribution prohibited" until 2026-08-19: ALSO wrong — the 1994
        # header surviving on `master` is a backporting accident; the governing
        # text is the 2003 M.I.T. re-release (use/copy/modify/sell/distribute
        # for any purpose; notice must travel; no M.I.T. name in publicity),
        # and FastFieldSolvers' own modifications are LGPL per their General
        # Manager's written statement, 2026-08-13. Full record + email archive:
        # docs/launch/fasthenry-2003-licence-resolution.md. M.I.T.'s own
        # Technology Licensing Office confirmed the 2003 licence accurate on
        # 2026-09-15 (on Prof. White's word), and the guided Windows install went
        # LIVE in WIN_INSTALL_PLANS["fasthenry"] on that confirmation. The
        # source build stays as the route for Linux/macOS (no CLI is published
        # for those) and as the Windows fallback.
        manual_hint=(
            "Build from source (no compiled CLI is published for this "
            "platform): git clone https://github.com/ediloren/FastHenry2.git "
            "&& cd FastHenry2/src/fasthenry "
            "&& make fasthenry CFLAGS=\"{0}\"".format(FASTHENRY_CFLAGS)
        ),
        homepage="https://www.fastfieldsolvers.com/",
        extra_dirs=(os.path.expanduser("~/opt/FastHenry2/bin"),),
        source_build=True,
        prerequisites=(
            Prereq("C toolchain", "bin", "cc", "build-essential"),
            Prereq("git", "bin", "git", "git", brew="git"),
            # the hard-won one: default -fno-common in GCC>=10 breaks the link
            Prereq("(build flag)", "bin", "cc", "",
                   "MUST compile with CFLAGS containing -fcommon (GCC >= 10, or the "
                   "link fails with 'multiple definition of timestuff') PLUS "
                   "-Wno-implicit-int -Wno-implicit-function-declaration, which "
                   "Apple clang 15+ and GCC 14+ turn into hard errors on this "
                   "K&R-era source, PLUS -Wno-return-mismatch, which Apple clang "
                   "21 turns into a hard error as well"),
        ),
    ),
    "elmer": Backend(
        key="elmer",
        label="Elmer (FEM magnetodynamics / VectorHelmholtz)",
        method="FEM",
        executables=("ElmerSolver", "ElmerSolver_mpi"),
        version_args=("--version",),
        # apt_package is EMPTY on purpose and must stay that way — the same
        # reason OpenFOAM's is (see that entry below). `elmerfem-csc` is
        # published ONLY by the CSC PPA; it is in NO Debian/Ubuntu/Mint archive
        # (measured 2026-08-29: apt-cache policy sources it from
        # ppa.launchpadcontent.net/elmer-csc-ubuntu, while nec2c and gmsh come
        # from archive.ubuntu.com). It therefore is not a plain apt package and
        # must never join install_plan()'s combined one-command sudo line:
        # ⚠ APT ABORTS THE WHOLE TRANSACTION on a package it cannot locate, so
        # one unreachable name in that line installed NOTHING — not nec2c, not
        # gmsh, not a single build prerequisite. The user copies the one command
        # Solver Setup offers, gets "E: Unable to locate package elmerfem-csc",
        # and concludes the guided install is broken. Measured before the fix:
        # apt_line == "sudo apt install -y nec2c elmerfem-csc gmsh".
        # The two commands that DO work live in manual_hint below.
        # ⛳ Emptying this field is ALSO what puts the PPA requirement into the
        # Solver Setup dialog's VISIBLE Details column: that column falls back
        # to manual_hint's first line exactly when apt_package is empty
        # (installer_dialog.py), instead of promising "in the sudo step below
        # (apt: elmerfem-csc)" and hiding the PPA in a tooltip.
        manual_hint=(
            "Needs the official CSC PPA first:\n"
            "sudo add-apt-repository -y ppa:elmer-csc-ubuntu/elmer-csc-ppa && "
            "sudo apt update && sudo apt install -y elmerfem-csc"
        ),
        homepage="https://www.elmerfem.org/",
        prerequisites=(
            Prereq("C/C++/Fortran toolchain", "bin", "gfortran",
                   "build-essential gfortran", brew="gcc"),
            Prereq("CMake", "bin", "cmake", "cmake", brew="cmake"),
            Prereq("git", "bin", "git", "git", brew="git"),
        ),
        # Elmer had no guided build,
        # so on macOS it is always source-built -- and until 2026-08-03 it had no
        # extra_dirs at all, which meant a correctly built Elmer sitting in the
        # conventional ~/opt prefix was INVISIBLE to detection. Every other
        # source-built backend already declared its ~/opt path; Elmer was the
        # holdout, because on Linux `apt install elmerfem-csc` puts it on PATH
        # and the gap never showed. Found by building it on the M1 host and
        # having Detect Solvers still report MISSING.
        extra_dirs=(
            os.path.expanduser("~/opt/elmer/bin"),
            os.path.expanduser("~/opt/elmerfem/bin"),
        ),
    ),
    "palace": Backend(
        key="palace",
        label="Palace (FEM full-wave, eigenmode, AMR)",
        method="FEM",
        executables=("palace",),
        version_args=("--help",),
        # No distro package — CMake superbuild, no sudo needed:
        manual_hint=(
            "Build from source (Apache-2.0): git clone "
            "https://github.com/awslabs/palace.git ~/opt/palace-src && cmake -S "
            "~/opt/palace-src -B ~/opt/palace-src/build "
            "-DCMAKE_INSTALL_PREFIX=$HOME/opt/palace && cmake --build "
            "~/opt/palace-src/build -j $(nproc)"
            "  |  GPU (optional): this default build is CPU-ONLY, so "
            "Solver Device=GPU will be offered and then correctly refused. "
            "Add -DPALACE_WITH_CUDA=ON (NVIDIA) or -DPALACE_WITH_HIP=ON "
            "(AMD) — the AMD path needs three more flags and one small patch, "
            "all measured and written out in docs/PALACE_GPU_BUILD.md."
        ),
        homepage="https://github.com/awslabs/palace",
        extra_dirs=(
            os.path.expanduser("~/opt/palace/bin"),
            os.path.expanduser("~/opt/palace-src/build/bin"),
        ),
        source_build=True,
        prerequisites=(
            Prereq("C++/Fortran toolchain", "bin", "gfortran", "build-essential gfortran",
                       brew="gcc"),
            Prereq("CMake >= 3.21", "bin", "cmake", "cmake", brew="cmake"),
            Prereq("git", "bin", "git", "git", brew="git"),
            Prereq("MPI", "bin", "mpicc", "libopenmpi-dev openmpi-bin", brew="open-mpi"),
            # the one that bit us: Palace's superbuild requires OpenBLAS
            # specifically, not the reference BLAS
            Prereq("OpenBLAS", "lib", "openblas", "libopenblas-dev",
                   why="Palace's configure fails with 'Could NOT find BLAS' unless "
                       "OpenBLAS (not reference BLAS) is installed",
                   brew="openblas"),
        ),
    ),
    # OpenFOAM is NOT resolved by the generic path/probe machinery below —
    # find_backend() delegates it to emstudio.setup.openfoam, which answers
    # the four questions a suite-behind-a-sourced-environment needs (where,
    # which fork, are the required tools there, do function objects WORK).
    # This entry exists so the Solver Setup table, install_plan() and the
    # first-run wizard enumerate it like any other backend.
    "openfoam": Backend(
        key="openfoam",
        label="OpenFOAM (CFD conjugate heat / enclosure airflow)",
        method="FVM",
        executables=("buoyantSimpleFoam",),  # representative only; see above
        version_args=(),
        # apt_package is EMPTY on purpose and must stay that way: the
        # Ubuntu-archive 'openfoam' package is the defective v1912 build
        # whose function objects abort (error in IOstream "sha1", measured
        # 2026-08-06) — it must never join the one-command sudo line. The
        # ESI route needs their repo added first, so it cannot be a plain
        # apt_package either; the two commands live in manual_hint.
        manual_hint=(
            "ESI (openfoam.com) build required — two commands:\n"
            "curl -s {0} | sudo bash\n"
            "sudo apt-get install -y {1}\n"
            "Do NOT install the Ubuntu-archive 'openfoam' package: that is "
            "the v1912 build whose function objects abort at runtime "
            "(EMStudio detects it and explains, but cannot use it)."
            .format(_openfoam.ESI_REPO_SCRIPT_URL, _openfoam.APT_PACKAGE)),
        homepage="https://www.openfoam.com/",
    ),
    # Meshing/support tools, discovered the same way.
    "gmsh": Backend(
        key="gmsh",
        label="Gmsh (mesh generator)",
        method="mesh",
        executables=("gmsh",),
        version_args=("--version",),
        apt_package="gmsh",
        brew_package="gmsh",
        pip_package="gmsh",
        homepage="https://gmsh.info/",
    ),
}


def _pref_path(key):
    """Return a user-configured binary path from FreeCAD prefs, or ''.

    Import of FreeCAD is done lazily so this module stays usable without it.
    """
    try:
        return params().GetString(key, "")
    except Exception:
        return ""


#: Extracted from a version line, in priority order. A "v"/"version" marker
#: wins over a bare dotted number, because some tools print a DATE alongside
#: the version and a naive "first number-ish token" picks the wrong one.
_VER_MARKED = re.compile(r"(?:\bv(?:er(?:sion)?)?\.?\s*)"
                         r"(\d+(?:\.\d+)+(?:[-+][A-Za-z0-9.]+)?)", re.I)
_VER_DOTTED = re.compile(r"(\d+(?:\.\d+)+(?:[-+][A-Za-z0-9.]+)?)")
_VER_BARE = re.compile(r"\bv(\d{4})\b", re.I)       # OpenFOAM's "v2606"


def version_number(raw):
    """The bare version out of a backend's own ``--version`` chatter, or "".

    **This is what Solver Setup shows the user**, and every backend spells it
    differently. Measured on 2026-08-20, the raw strings this has to survive:

    ======================  ==================================================
    ``gmsh``                ``4.12.1``
    ``nec2c``               ``nec2c 1.3.1``
    ``ElmerSolver``         ``ELMER SOLVER (v 26.2) STARTED AT: 2026/08/20 19:15:27``
    ``openEMS``             ``| openEMS 64bit -- version v0.37.0-rc1``
    ``FastHenry``           ``FastHenry Version 3.0.1 (28May12)   see file ...``
    ``OpenFOAM``            ``OpenFOAM v2606 (ESI, apt-esi)``
    ``palace``              *(empty — it prints no version at all)*
    ======================  ==================================================

    ⚠ **Elmer is why the marked pattern is tried first.** Its line carries a
    RUN TIMESTAMP, so the displayed "version" changed every time the user
    pressed Re-detect — a version that is different each time you look at it is
    worse than none. The date is ``2026/08/20`` with slashes and the clock is
    ``19:15:27`` with colons, so neither matches a DOTTED number; but a looser
    pattern would have picked one, which is exactly the trap.

    ⚠ **Never invent one.** Palace prints no version, so this returns ``""`` and
    the dialog shows the path alone. A plausible-looking wrong version is worse
    than a blank, because a user would report it back to us as fact.
    """
    text = (raw or "").strip()
    if not text:
        return ""
    for pattern in (_VER_MARKED, _VER_DOTTED, _VER_BARE):
        hit = pattern.search(text)
        if hit:
            return hit.group(1)
    return ""


def _probe_version(path, version_args):
    """Best-effort version string: first output line that carries a digit.

    Rejects help text as well as blank lines. The "usage"/"option" filter alone
    was not enough: nec2c's help includes the line

        -v: print nec2c version number and exit.

    which contains a digit (in "nec2c"), says neither "usage" nor "option", and
    was duly reported to the user as the installed version. Any line that starts
    with "-" is a flag being documented, never a version, so it is skipped —
    which makes the heuristic safe even when a backend is pointed at the wrong
    flag. Verified against gmsh, nec2c and ElmerSolver on macOS, none of whose
    real version lines begin with "-".
    """
    try:
        out = _run_version_probe(path, version_args)
        return _first_version_line((out.stdout or out.stderr or "").strip())
    except Exception:
        return ""


#: Seconds a version probe may take. The value detection has always used
#: (ElmerSolver, the slowest, starts the solver and answers in ~0.7 s here).
VERSION_PROBE_TIMEOUT_S = 10


def _run_version_probe(path, version_args):
    """The version probe's ONE subprocess call: ``[path, *version_args]``.

    Shared by detection (:func:`_probe_version`) and by Solver Setup's path
    field (:func:`validate_solver_path`), so a file the field accepts was run
    exactly the way Detect runs it — the same arguments (``--help`` for
    openEMS, NEVER ``--version``: see the BACKENDS entry, it aborts), the
    same timeout, no console window on Windows. Raises what
    ``subprocess.run`` raises; callers decide what a failure means.

    ⚠ On Linux and macOS the program gets a TMPDIR of its OWN, removed as
    soon as it returns (2026-11-13). An ElmerSolver built with MPI answers
    ``--version`` by starting Open MPI, and Open MPI leaves its runtime files
    in TMPDIR every time: two ``pmix-gds-shmem.*`` files and an
    ``ompi.<host>.<uid>/jf.*`` job folder per probe, measured — a solve
    leaves none, so it is the probe alone. Probes run on every Detect, every
    Browse… pick and twice per Elmer run, and the reference box's /tmp held
    2,482 of those files and 1,231 job folders one morning. The rules are
    :func:`_probe_tmpdir`'s.

    ⚠ One case still leaves a folder: a probe of an Open MPI 4.x ElmerSolver
    that TIMES OUT while Open MPI is starting. The kill reaches ElmerSolver
    but not the ``orted`` it started (that runs in a session of its own),
    which later re-creates the removed folder with ``mkdir -p`` and leaves it
    there, empty (review, 2026-11-13: 9 of 9 kills inside the first ~0.15 s).
    A box that slow already shows no version and refuses the pick.
    """
    tmp = _probe_tmpdir()
    try:
        return subprocess.run(
            [path, *version_args],
            capture_output=True,
            text=True,
            creationflags=procutil.CREATE_NO_WINDOW,
            timeout=VERSION_PROBE_TIMEOUT_S,
            # None inherits this process's environment: every probe before
            # 2026-11-13, and still every probe on Windows.
            env=None if tmp is None else dict(os.environ, TMPDIR=tmp),
        )
    finally:
        if tmp is not None:
            # ignore_errors: a folder left behind is what every probe left
            # before; an exception HERE would blank the version Detect shows
            # (_probe_version swallows it) or refuse a correct Browse… pick
            # ("The check itself failed").
            shutil.rmtree(tmp, ignore_errors=True)


def _probe_tmpdir():
    """A new, empty folder to be one version probe's TMPDIR, or None — and
    None means the probe inherits this process's environment, as before.

    * None on Windows, where the probe is left exactly as it was. What this
      catches is Open MPI's (PMIx's ``pmix-gds-shmem.*`` files, the
      ``ompi.*`` session folder), and no Windows Elmer starts Open MPI: the
      one EMStudio installs is CSC's nompi build, and CSC's mpi builds (a
      Browse… pick, or on PATH) need MS-MPI. Most Windows programs take
      their temp folder from TMP/TEMP, not TMPDIR.
    * None when the folder cannot be made (the temp folder full, read-only,
      gone): a probe is never refused for want of somewhere to tidy up.
    * A NEW folder per call, handed to the child alone (``env=``), never set
      in ``os.environ``: Solver Setup probes from several threads at once,
      and a process-wide TMPDIR would reach every program any of them —
      or anything else in this process — starts meanwhile.
    """
    if os.name == "nt":
        return None
    import tempfile
    try:
        return tempfile.mkdtemp(prefix="emstudio_probe_")
    except OSError:
        return None


def _first_version_line(text):
    """The first line of probe output that carries a digit and is not help
    text (see :func:`_probe_version` for why each rule is there), or ""."""
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("-"):
            continue
        if any(c.isdigit() for c in line) and "usage" not in line.lower() \
                and "option" not in line.lower():
            return line[:70]
    return ""


#: The preference holding the openEMS PYTHON a user chose in Solver Setup
#: (same group as the binaries, PREF_GROUP). Not a BACKENDS key: it is the
#: interpreter the deck runs under, which the binary's resolver cannot find
#: when the modules live anywhere but a venv beside the binary —
#: update_openEMS.sh's "--python-venv-mode auto" reuses whatever venv was
#: ACTIVE during the build, and "disable" installs into the system python.
OPENEMS_PYTHON_KEY = "openems_python"


def find_openems_python():
    """Interpreter carrying the openEMS/CSXCAD python modules, or None.

    The path half of :func:`openems_python_info`; see it for the order.
    """
    return openems_python_info()[0] or None


def openems_python_info(openems=None):
    """``(interpreter, source)`` for openEMS's python, or ``("", "")``.

    ``source`` is ``"env"``, ``"pref"`` or ``"venv"`` — the row Solver Setup
    shows says which, so a user can tell their saved choice from a venv the
    search found. ``openems`` is an already-probed ``find_backend("openems")``
    result (Solver Setup passes the one its sweep made, so the binary is not
    probed twice); omitted, it is probed here.

    openEMS is the one backend EMStudio drives through a PYTHON module rather
    than a CLI, so "is openEMS usable?" is a question about an interpreter, not
    an executable. Order: the interpreter saved in Solver Setup (preference
    ``openems_python``) -> ``EMSTUDIO_OPENEMS_PYTHON`` -> a venv beside the
    detected openEMS binary (the layout the guided install produces) -> None.

    The SAME order as every binary (find_backend: preference, then
    environment), by AJ's ruling of 2026-10-25. The first build put the
    variable first (it was the only override for two years); the ruling was
    that one rule on every Solver Setup row beats an exception a user has to
    remember. Nobody loses a setting: the saved field is new in v1.15.0, so
    no existing setup has both, and a user who saves a python in the dialog
    has just chosen it. A saved path that cannot be used falls through to
    the variable, and the row says so (saved_path_note).

    It lives HERE, in the FreeCAD-free resolver, rather than in the openEMS
    runner: importing that runner drags in ``writer`` -> ``objects.analysis``
    -> ``import FreeCAD``, so a caller who only wants to ask whether the
    backend exists could not ask without FreeCAD. That is precisely why four
    openEMS gates FAILED where they should have skipped.

    BOTH venv layouts are probed. Python puts a virtualenv's interpreter at
    ``venv/bin/python`` on POSIX but ``venv\\Scripts\\python.exe`` on Windows,
    and only the POSIX one was ever checked — so a working Windows openEMS
    install could never be found.
    """
    # The saved choice first. Only a FILE counts: a saved interpreter that
    # has since been deleted (a venv rebuilt elsewhere) must fall through to
    # the variable and the search rather than hand the runner a path that
    # cannot start. Solver Setup tells the user it was skipped
    # (saved_path_note), so the fall-through is not silent.
    pref = _pref_path(OPENEMS_PYTHON_KEY)
    if pref and os.path.isfile(pref):
        # Absolute for the reason find_backend's paths are (see _absolute):
        # the openEMS runner starts this interpreter IN the run's folder.
        return _absolute(pref), "pref"
    env = os.environ.get("EMSTUDIO_OPENEMS_PYTHON", "")
    if env and os.path.isfile(env):
        return _absolute(env), "env"
    info = openems if openems is not None else find_backend("openems")
    if info.found:
        # TWO prefix candidates per binary (W1 of docs/OPENEMS_WINDOWS_PLAN.md):
        # the exe's OWN directory first — the FLAT layouts the Windows zip and
        # the managed install dir produce (C:\opt\openEMS\openEMS.exe ->
        # C:\opt\openEMS\venv\...) — then the POSIX <prefix>/bin/openEMS shape
        # (-> <prefix>/venv/...). Only the second was ever probed, so a venv
        # placed beside a flat Windows exe was INVISIBLE: `prefix` came out
        # one level too high (C:\opt\venv). Probing the exe dir first is
        # harmless on POSIX (~/opt/openEMS/bin/venv never exists).
        for prefix in (os.path.dirname(info.path),
                       os.path.dirname(os.path.dirname(info.path))):
            for parts in (("venv", "bin", "python"),
                          ("venv", "Scripts", "python.exe"),
                          ("venv", "bin", "python.exe")):
                cand = os.path.join(prefix, *parts)
                if os.path.isfile(cand):
                    return cand, "venv"
    return "", ""


def _absolute(path):
    """``path`` made absolute against the current directory; as given if it
    already is, if it is empty, or if the working folder has been deleted.

    ⚠ Every runner starts its solver IN the run's folder
    (``SolverJob(..., cwd=workdir)``), and on Linux and macOS a relative
    program path is looked up relative to THAT folder. So a solver found by a
    relative path — a relative ``EMSTUDIO_<KEY>``, a relative path
    preference (the solver's key under BaseApp/Preferences/Mod/EMStudio, set
    in FreeCAD's parameter editor), or a relative PATH entry such as ``bin``
    — was "found" (Solver Setup even showed its version: find_backend's file
    check and the ``--version`` probe both run from the folder FreeCAD was
    started from, its working folder) and then could not start: "could not
    start elmbin/ElmerGrid: [Errno 2] No such file or directory", measured
    2026-10-20 for every generic backend and on the real Elmer 3-D and
    axisymmetric pipelines. Until then only the Elmer 3-D gmsh step made its
    path absolute (gmsh_3d.mesh_3d).

    The base is the working folder, the one the ``isfile``/``access`` checks
    in find_backend have just used, so the result names the file that was
    checked. That holds for a BARE name too (``EMSTUDIO_NEC2=nec2c``, the
    file in the working folder): left bare, the run searches PATH for that
    name instead, so it starts whatever program of that name PATH holds, or
    none ("could not start", measured with a name PATH did not hold).

    An absolute path is returned UNCHANGED, byte for byte — no normalising —
    so every setup that works today runs, and is shown, exactly the path it
    always was.
    """
    # An absolute path leaves here untouched. On Windows that guard is what
    # keeps abspath (below) from tidying it; on Linux and macOS the join
    # would hand it back as is anyway, and this also skips getcwd().
    if not path or os.path.isabs(path):
        return path
    try:
        if os.name == "nt":
            # Windows (only): abspath. It collapses ".." by text, which is
            # what Windows itself does to a path before the file system sees
            # it, so it names the file the check found; and it is the only
            # spelling that completes a drive-relative "C:bin\\x.exe" (each
            # drive keeps its own working folder there).
            return os.path.abspath(path)
        # Linux AND macOS: the working folder JOINED on, nothing tidied.
        # ⚠ Not abspath: that collapses "link/.." by text, but the kernel
        # reads ".." after a symlinked folder as the parent of the link's
        # TARGET. "link/../bin/nec2c" (link -> real/a/b) is real/a/bin/nec2c
        # to the kernel and <here>/bin/nec2c to abspath — a file that does
        # not exist, which Solver Setup then showed as found (no version)
        # and every run failed to start (measured 2026-10-20 with nec2c, the
        # review round). os.getcwd() is the PHYSICAL folder (no symlinks in
        # it, on Linux and on macOS, both measured), so the joined text
        # resolves exactly as the relative one just did.
        return os.path.join(os.getcwd(), path)
    except OSError:
        # The working folder has been DELETED (FreeCAD started from a folder
        # removed since). getcwd() then raises FileNotFoundError, yet the
        # kernel still resolves "../bin/x" from it (Linux and macOS, both
        # measured), so find_backend's check passed. Raising here would make
        # Solver Setup show that error in place of EVERY solver (its worker
        # catches it for the whole table); the path as given only fails this
        # one solver's runs, with "could not start", as before the fix.
        return path


def _found(backend, path, source):
    """The :class:`SolverInfo` for a hit: the path made absolute FIRST, so the
    version Solver Setup shows is probed from the same file the runs start."""
    path = _absolute(path)
    return SolverInfo(backend, path, _probe_version(path, backend.version_args),
                      source)


def find_backend(key):
    """Locate a single backend by registry key. Returns a :class:`SolverInfo`.

    The path of a hit is absolute (see ``_absolute``), whichever of the four
    routes found it. OpenFOAM is resolved by its own module and is not.
    """
    backend = BACKENDS[key]

    # OpenFOAM is a suite behind a sourced environment, not an executable —
    # its resolver answers fork/tools/capability questions the generic path
    # below cannot ask. found here means USABLE (right fork, required tools
    # present, function objects actually work); a found-but-unusable install
    # surfaces through openfoam_status_note() instead, so the user learns
    # WHY it is not offered rather than seeing a bare MISSING.
    if key == "openfoam":
        rich = _openfoam.find_openfoam()
        if rich.usable:
            return SolverInfo(backend, rich.bashrc, rich.describe(),
                              rich.source)
        return SolverInfo(backend, "")

    # Every hit below goes through _found, which makes its path absolute: a
    # relative one could not start from the run's folder (see _absolute).

    # 1) explicit FreeCAD preference
    pref = _pref_path(key)
    if pref and os.path.isfile(pref) and os.access(pref, os.X_OK):
        return _found(backend, pref, "pref")

    # 2) environment override
    env = os.environ.get("EMSTUDIO_" + key.upper(), "")
    if env and os.path.isfile(env) and os.access(env, os.X_OK):
        return _found(backend, env, "env")

    # 3) PATH lookup on each candidate name. shutil.which returns a RELATIVE
    #    path for a relative PATH entry ("bin" gives "bin/nec2c") and a bare
    #    name for an empty one (a trailing ":" in PATH means "here").
    for name in backend.executables:
        hit = shutil.which(name)
        if hit:
            return _found(backend, hit, "path")

    # 4) common platform-specific directories (probe .exe/.bat variants on
    #    Windows), plus the per-user managed dirs the guided Windows installer
    #    extracts into — PATH-independent by design, so an install works even
    #    when FreeCAD was launched from a shortcut with a bare environment.
    suffixes = ("", ".exe", ".bat", ".cmd") if os.name == "nt" else ("",)
    for directory in tuple(backend.extra_dirs) + _managed_dirs(key) + _platform_dirs():
        for name in backend.executables:
            for sfx in suffixes:
                cand = os.path.join(directory, name + sfx)
                if os.path.isfile(cand) and os.access(cand, os.X_OK):
                    # These folders are absolute as written; _found keeps
                    # that true even if one is built from a relative value
                    # (the managed dirs follow LOCALAPPDATA, which a user
                    # could set to a relative path).
                    return _found(backend, cand, "probe")

    return SolverInfo(backend, "")


def detect_all():
    """Probe every registered backend. Returns ``{key: SolverInfo}``.

    CAUTION for future preferences UI: detected paths may be EPHEMERAL. Inside the
    FreeCAD AppImage, PATH exposes bundled tools under /tmp/.mount_FreeCAxxxx/ (e.g.
    gmsh), and that mount point changes every launch. Detected paths are safe to USE
    within the current session but must never be auto-persisted to preferences —
    re-detect each session; only user-entered paths belong in prefs.
    """
    return {key: find_backend(key) for key in BACKENDS}


def is_ephemeral_path(path):
    """True if a detected path lives in a transient location (AppImage mount)."""
    return path.startswith("/tmp/.mount_")


# --- Solver Setup's path field ------------------------------------------------
# A user with openEMS in /opt/openEMS asked for "a field, where you can add
# the path to the installation" (GitHub issue on EMStudioFree, 2026-10-21).
# The RESOLVER already honoured one — find_backend reads the backend's key
# under PREF_GROUP before anything else — but nothing in the GUI could set
# it: the only way in was Tools > Edit parameters, by hand, knowing the key.
#
# Everything the dialog needs lives HERE, Qt-free, so a FAST gate can drive
# it with stand-ins and no FreeCAD: where a path came from, whether a pick is
# the solver (validate_*), and the two preference writes. The dialog only
# shows and asks.
#
# ⚠⚠ ONLY A PICK THAT PASSED ITS CHECK IS EVER WRITTEN (save_path takes the
# PathCheck, not a path). Detection never writes — see the CAUTION on
# detect_all: a detected path can be an AppImage mount that is gone next
# launch, and a preference outranks everything, so a saved stale path would
# shadow the next session's correct detection. A wrong saved path is worse
# than none for the same reason: it is consulted FIRST.

#: Words for where a path came from, shown on the Solver Setup row's
#: Status cell ("found via ..."). The keys are the ``source`` values the
#: resolvers return. SHORT on purpose: that cell is sized to its text so it
#: never elides, and every word it takes is taken from the path beside it.
_SOURCE_WORDS = {
    "pref": "your saved path",
    "path": "PATH",
    "probe": "standard folder",
    "venv": "venv beside openEMS",
}

#: Windows program suffixes a pick may carry — the ones find_backend's own
#: probe tries there. Windows has no execute bit (os.access X_OK is true for
#: any file that exists), so the suffix is what says "a program".
_WIN_PROGRAM_SUFFIXES = (".exe", ".bat", ".cmd")

#: A bare version as the WHOLE first line (gmsh's --version prints exactly
#: "4.12.1", measured; it is the one backend whose probe never names itself).
_BARE_VERSION = re.compile(r"^v?\d+(?:\.\d+)+\S*$")

#: The backends whose probe answer may be a bare version INSTEAD of naming
#: the program — gmsh alone. Every other backend's answer names itself
#: (see version_number's table), so for them a bare number is no evidence
#: at all: a script called openEMS that printed "1.0" was ACCEPTED as
#: openEMS v1.0 while this rule covered every backend (review, 2026-10-25).
_BARE_VERSION_KEYS = frozenset({"gmsh"})

#: Exit codes after which a probe's output cannot vouch for the program:
#: 126/127 are the dynamic loader's "cannot execute" / "not found" — what a
#: binary missing one of its shared libraries returns, and the loader's
#: message NAMES the binary, so its output would otherwise pass the
#: identity check below.
_POSIX_COULD_NOT_RUN = (126, 127)

#: NTSTATUS error severity: Windows reports a process that died before or
#: while running (0xC0000135 a missing DLL, 0xC000007B the wrong
#: architecture, 0xC0000005 a crash) as a large positive exit code.
_NTSTATUS_ERROR = 0xC0000000

#: Seconds the openEMS python check may take to import the modules. The
#: import is ~0.2 s here (venv on an NVMe disk, measured 2026-10-25), but
#: the first import on Windows loads ~70 DLLs that an antivirus scans on
#: first touch; generous, because it runs off the GUI thread and a refusal
#: caused by a slow disk would be refusing a correct pick.
OPENEMS_IMPORT_TIMEOUT_S = 60

#: The names a python interpreter goes by: a venv's ``python``/``python3``,
#: a versioned ``python3.12``, Windows' ``python.exe``/``pythonw.exe`` (the
#: suffix is stripped there before matching). Case-insensitive: Windows and
#: macOS file systems ignore case.
_PYTHON_NAME = re.compile(r"^pythonw?(\d+(\.\d+)*)?$", re.I)

#: Printed by the openEMS python check only after every import succeeded; a
#: zero exit WITHOUT it (a wrapper that never ran the code) is not a pass.
_OPENEMS_IMPORT_MARK = "EMSTUDIO-OPENEMS-IMPORT-OK"

#: The deck's own Windows DLL wiring and imports, as writer.py writes them
#: (its lines before ``sim_path = ...``), so the check imports the modules
#: exactly the way a run will — on Windows the upstream wheels import only
#: after os.add_dll_directory (see writer.py). REPEATED, not imported:
#: writer.py needs FreeCAD and this module must not. The solver_versions
#: gate reads writer.py's lines from ``import os, sys`` up to ``sim_path``
#: and requires them to equal this tuple IN ORDER AND IN FULL — a line added
#: there, or the DLL wiring moved below the imports, fails it. (It checked
#: only that each line here appeared somewhere there until the review round,
#: 2026-10-25: an extra import added to writer.py passed.)
_OPENEMS_DECK_PREAMBLE = (
    "import os, sys",
    "if sys.platform == 'win32':",
    "    for _d in (os.environ.get('EMSTUDIO_OPENEMS_DLL_DIR', ''),",
    "               os.path.dirname(os.path.dirname(os.path.dirname(",
    "                   os.path.abspath(sys.executable))))):",
    "        if _d and os.path.isfile(os.path.join(_d, 'CSXCAD.dll')):",
    "            os.add_dll_directory(_d)",
    "import numpy as np",
    "from CSXCAD import ContinuousStructure",
    "from openEMS import openEMS",
)


@dataclass(frozen=True)
class PathCheck:
    """The verdict on a path picked in Solver Setup.

    ``reason`` is plain words either way: on a refusal it is what the user
    is told (and nothing is saved); on a pass, what was accepted.
    """

    key: str        # backend key, or OPENEMS_PYTHON_KEY
    path: str       # exactly as picked
    ok: bool
    reason: str
    version: str = ""


def source_words(key, source):
    """Where a path in use came from, in words for the Solver Setup row."""
    if source == "env":
        return ("EMSTUDIO_OPENEMS_PYTHON" if key == OPENEMS_PYTHON_KEY
                else "EMSTUDIO_" + key.upper())
    if source in _SOURCE_WORDS:
        return _SOURCE_WORDS[source]
    # OpenFOAM's own discovery sources (setup/openfoam.py OpenFoamInfo).
    if source.startswith("wsl:"):
        return "WSL distro " + source.split(":", 1)[1]
    if source.startswith("win-native:"):
        return "native install"
    if source in ("apt-esi", "apt-foundation", "distro", "source", "app"):
        return _SOURCE_WORDS["probe"]
    return source


def path_field_note(key):
    """``""`` when Solver Setup offers a path field for ``key``; otherwise
    the reason it does not, in words for the row.

    Only OpenFOAM on Windows has none. Its resolver reads the ``openfoam``
    preference as a bashrc path on Linux and macOS only (find_openfoam's
    ``os.name != "nt"`` guard): on Windows the install is EMStudio's own
    native tree or a WSL2 distro, found where its installer put it, and a
    bashrc path names nothing Windows can source. A field there would save
    a value nothing reads — a control that does nothing.
    """
    if key == "openfoam" and os.name == "nt":
        return ("On Windows OpenFOAM is found where its installer put it "
                "(EMStudio's native install, or its WSL2 distro); a bashrc "
                "path is only read on Linux and macOS.")
    return ""


def saved_path(key):
    """The path saved in Solver Setup for ``key`` (``""`` if none)."""
    return _pref_path(key)


def saved_path_note(key, source):
    """One sentence when a SAVED path exists but is not the one in use.

    Every resolver silently skips a saved path it cannot use (deleted, not
    executable) and carries on searching — correct for the run, and exactly
    the silent absence this project keeps paying for in the dialog: the row
    would show some other path with no word about the one the user saved.
    """
    saved = _pref_path(key)
    if not saved or source == "pref":
        return ""
    if key == "openfoam" and os.name == "nt":
        # This row has NO Browse…/Clear on Windows (path_field_note), so the
        # common tail below would send the user to buttons that are not
        # there (review, 2026-10-25). The value is harmless — nothing reads
        # it on Windows — and only a hand edit can have put it there, so
        # the hand route out is named instead.
        return ("Your saved path {0} is not being used: a bashrc path is "
                "not read on Windows. It does no harm; to remove it, delete "
                "the 'openfoam' entry under Tools ▸ Edit parameters… ▸ "
                "BaseApp/Preferences/Mod/EMStudio.".format(saved))
    # No "the variable comes first" case: since 2026-10-25 a usable saved
    # python always wins (openems_python_info), so a saved path that is not
    # in use is one the file checks below can name.
    if not os.path.exists(saved):
        why = "it no longer exists"
    elif os.path.isdir(saved):
        why = "it is a folder, not a file"
    elif key == "openfoam":
        why = "OpenFOAM's own check did not accept it"
    elif key != OPENEMS_PYTHON_KEY and not os.access(saved, os.X_OK):
        why = "it is not executable"
    else:
        why = "it was not usable"
    return ("Your saved path {0} is not being used: {1}. Clear it, or "
            "Browse… to another.".format(saved, why))


def elmergrid_for(info):
    """Where an Elmer run takes ElmerGrid from, for ElmerSolver ``info``
    (``find_backend("elmer")``'s answer): ``(path, how)`` — ``how`` is
    ``"beside"`` (in ElmerSolver's own folder), ``"PATH"``, or ``""`` with
    ``path`` ``""`` when there is none.

    ⚠ THE one rule: ``elmer.runner.find_elmergrid`` (both Elmer pipelines)
    asks it, and Solver Setup's Elmer row says its answer
    (``elmergrid_note``), so the row and the run cannot disagree. ElmerGrid
    is a companion tool of the ``elmer`` backend, not a backend of its own,
    so it has no row, no saved path and no ``EMSTUDIO_`` variable: it is
    found relative to ElmerSolver. Until 2026-11-11 the row said nothing
    about it: a saved ElmerSolver with no ElmerGrid in its folder read
    "found via your saved path" while every run quietly took the PATH's
    ElmerGrid — possibly another Elmer's (measured; AJ's call to say it).

    The path is ABSOLUTE: both pipelines start ElmerGrid in the run's
    folder (``cwd=workdir``), where a relative path is not found ("could
    not start elmbin/ElmerGrid", measured 2026-10-20 with
    ``EMSTUDIO_ELMER=elmbin/ElmerSolver``). Cheap — file checks and a PATH
    search, no program is run — so the dialog asks it on the GUI thread, as
    it asks ``saved_path_note``.
    """
    if info is not None and info.found:
        # Same suffix rule as find_backend: a Windows sibling is ElmerGrid.exe,
        # and the bare name misses it (caught live on the guided Windows
        # install, 2026-08-04 — ElmerSolver detected, ElmerGrid "not found"
        # while sitting in the same bin directory).
        # The sibling is absolute because info.path is: find_backend makes
        # every hit absolute, once, for every backend (_absolute) — not
        # repeated here, so there is one rule to keep.
        # It is looked for beside ElmerSolver AS FOUND, never beside a
        # symlink's target: a folder of links (bin/ElmerSolver -> another
        # install) keeps its ElmerGrid beside the link, and that is where
        # this has always looked (solver_timeout 13g holds it to it).
        suffixes = ("", ".exe") if os.name == "nt" else ("",)
        for sfx in suffixes:
            cand = os.path.join(os.path.dirname(info.path), "ElmerGrid" + sfx)
            if os.path.isfile(cand) and os.access(cand, os.X_OK):
                return cand, "beside"
    which = shutil.which("ElmerGrid")
    if which:
        # shutil.which answers relative to THIS process's folder for a
        # relative PATH entry ("pathrel/ElmerGrid") or a bare name for an
        # empty one, and checked the file there. Left relative it could not
        # start from the run's folder. find_backend's own rule (a bare name
        # included, which is why not gmsh_3d's "only with a folder part"),
        # so an absolute answer stays exactly as PATH spelled it.
        return _absolute(which), "PATH"
    return "", ""


def elmergrid_note(info):
    """What Solver Setup's Elmer row says about ElmerGrid, for a FOUND
    ElmerSolver ``info``: ``(lead, tail)`` — ``lead`` goes BEFORE the path
    (a warning: the Details cell drops the MIDDLE of a long text, so a
    warning goes first, as ``saved_path_note``'s does), ``tail`` after the
    version. The words follow ``elmergrid_for``, the run's own lookup.

    It SEARCHES PATH (``elmergrid_for``), which can stall on an unreachable
    network folder: Solver Setup asks it in its detection sweep, off the GUI
    thread (review, 11-11)."""
    path, how = elmergrid_for(info)
    if how == "beside":
        return "", " · ElmerGrid beside it"
    if how == "PATH":
        return ("ElmerGrid is not beside this ElmerSolver: runs use {0} (on "
                "PATH).".format(path), "")
    # A SAVED ElmerSolver is used before every other: reinstalling Elmer
    # would change nothing while it stays saved (review, 11-11).
    fix = ("clear your saved path, or Browse… to an ElmerSolver that has "
           "ElmerGrid beside it." if info is not None and info.source == "pref"
           else "reinstall Elmer.")
    return ("⚠ No ElmerGrid beside this ElmerSolver or on PATH — Elmer runs "
            "stop at the mesh; " + fix, "")


def _refuse(key, path, reason):
    return PathCheck(key, path, False, reason)


def _file_refusal(key, path, program=True):
    """The refusal for a path that is not a runnable file, or None."""
    if not path:
        return _refuse(key, path, "No file was chosen.")
    # FIRST, before anything else is looked at or run: a file inside an
    # AppImage's mount. FreeCAD 1.x's AppImage mounts itself at
    # /tmp/.mount_<random> — a NEW folder every launch — and its bundled
    # tools (gmsh) live there, which is exactly the path the CAUTION on
    # detect_all says must never become a preference. Measured in review
    # (2026-10-25, the 1.1.4 AppImage): find_backend('gmsh') answered
    # /tmp/.mount_FreeCA…/usr/bin/gmsh, this check ACCEPTED it, and from
    # the next launch the row said the saved path "no longer exists" in
    # every session until the user pressed Clear. The rule is this
    # module's own (is_ephemeral_path), on the path as picked and as made
    # absolute (a relative pick resolves against FreeCAD's working folder).
    if is_ephemeral_path(path) or is_ephemeral_path(os.path.abspath(path)):
        return _refuse(key, path, (
            "{0} is inside {1}'s AppImage, which is mounted at a new "
            "folder every launch, so it cannot be saved. Choose a copy "
            "installed on the system; while {1} runs from the AppImage, "
            "Detect still finds the bundled one for that session.").format(
                path, _legal.host()))
    if os.path.isdir(path):
        return _refuse(key, path, "{0} is a folder. Choose the program file "
                       "inside it.".format(path))
    if not os.path.isfile(path):
        return _refuse(key, path, "{0} does not exist.".format(path))
    if not program:
        return None
    if os.name == "nt":
        if os.path.splitext(path)[1].lower() not in _WIN_PROGRAM_SUFFIXES:
            return _refuse(key, path, "{0} is not a program Windows can run "
                           "(it should end in .exe).".format(
                               os.path.basename(path)))
    elif not os.access(path, os.X_OK):
        return _refuse(key, path, "{0} is not executable. If it is the right "
                       "file, make it executable (chmod +x) and choose it "
                       "again.".format(path))
    return None


def _ran_badly(path, args, rc, text):
    """Why a probe's exit says the program did not really run, or ""."""
    shown = "{0} {1}".format(os.path.basename(path), " ".join(args)).strip()
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    if rc < 0:
        from emstudio.solvers.base import describe_exit
        return "it crashed answering `{0}`{1}.".format(
            shown, describe_exit(rc) or " (signal {0})".format(-rc))
    if os.name != "nt" and rc in _POSIX_COULD_NOT_RUN:
        return "it could not run here (exit {0}): {1}".format(
            rc, first or "no message")
    if os.name == "nt" and (rc & 0xFFFFFFFF) >= _NTSTATUS_ERROR:
        return ("it could not run here (exit 0x{0:08X}; on Windows that is "
                "usually a DLL it needs that is missing).".format(
                    rc & 0xFFFFFFFF))
    return ""


def validate_solver_path(key, path):
    """Is ``path`` this backend's program? A :class:`PathCheck`. Never raises.

    Refuses, in words, unless ALL of these hold:

    1. it is a file (not a folder) that exists, and not inside an AppImage
       mount (a new folder every launch — see ``_file_refusal``);
    2. it can be run: executable on Linux/macOS, a ``.exe``/``.bat``/``.cmd``
       on Windows;
    3. it has a name detection itself looks for (``Backend.executables``;
       ``.exe`` etc. allowed on Windows) — measured necessary, not
       pedantry: openEMS's own ``sar_calc --help`` prints "SAR calculation
       for openEMS" and ``nf2ff --help`` "... transformation for openEMS",
       and ``ElmerGrid --version`` names Elmer, so no output-only rule could
       tell them from the solver (2026-10-25);
    4. the solver's OWN version probe runs it (``_run_version_probe``: the
       same arguments and timeout detection uses) and it answers: started,
       finished in time, not crashed, not a loader failure;
    5. the answer identifies it: names the program (path removed first, so
       a loader message quoting the path cannot pass), or — for gmsh ONLY,
       whose answer never names itself — is a bare version number.
    """
    try:
        return _validate_solver_path(key, path)
    except Exception as exc:                  # noqa: BLE001 — the verdict
        return _refuse(key, path, "The check itself failed: {0}".format(exc))


def _validate_solver_path(key, path):
    backend = BACKENDS[key]
    path = (path or "").strip()
    refused = _file_refusal(key, path)
    if refused is not None:
        return refused
    base = os.path.basename(path)
    name = os.path.splitext(base)[0] if os.name == "nt" else base
    # Windows and macOS file systems ignore case by default, so a name that
    # differs only in case IS the file detection would have found there.
    fold = os.name == "nt" or _is_mac()
    wanted = [n.lower() if fold else n for n in backend.executables]
    if (name.lower() if fold else name) not in wanted:
        return _refuse(key, path, (
            "EMStudio runs {0} as {1}, and this file is called {2}. Choose "
            "the {3} program itself.").format(
                backend.label, " or ".join(backend.executables), base,
                backend.executables[0]))
    args = list(backend.version_args)
    shown = "{0} {1}".format(base, " ".join(args)).strip()
    try:
        out = _run_version_probe(path, args)
    except subprocess.TimeoutExpired:
        return _refuse(key, path, "{0} did not answer `{1}` within {2} s, so "
                       "it was not saved.".format(path, shown,
                                                  VERSION_PROBE_TIMEOUT_S))
    except OSError as exc:
        # e.g. "[Errno 8] Exec format error": built for another kind of
        # computer, or a script whose interpreter line names nothing.
        return _refuse(key, path, "{0} could not be started: {1}".format(
            path, exc))
    text = "\n".join(s for s in (out.stdout, out.stderr) if s)
    bad = _ran_badly(path, args, out.returncode, text)
    if bad:
        return _refuse(key, path, "{0} is not usable: {1}".format(path, bad))
    # Identity. The path is cut out FIRST: loaders and some solvers
    # (FastHenry's usage line) echo argv[0], and the path holds the
    # program's own name. Spaces, "_" and "-" are squashed so Elmer's
    # "ELMER SOLVER (v 26.2)" banner matches "ElmerSolver". On Windows and
    # macOS the path is cut regardless of case: the file system ignores it,
    # so a program may echo its own path in a case the pick did not use.
    def squash(s):
        return re.sub(r"[\s_\-]+", "", s).lower()
    said = text
    for spelled in {path, os.path.abspath(path)}:
        said = re.sub(re.escape(spelled), "", said, flags=re.I if fold else 0)
    names = [squash(os.path.splitext(n)[0]) for n in backend.executables]
    first = next((ln.strip() for ln in (out.stdout or "").splitlines()
                  if ln.strip()), "")
    # The bare-number escape is gmsh's ONLY (_BARE_VERSION_KEYS): for any
    # other backend a lone number proves nothing about what answered.
    if not any(n and n in squash(said) for n in names) \
            and not (key in _BARE_VERSION_KEYS and _BARE_VERSION.match(first)):
        return _refuse(key, path, (
            "{0} ran, but its answer to `{1}` does not mention {2}, so it "
            "does not look like {2}{3}").format(
                path, shown, backend.executables[0],
                (": " + first[:80]) if first else " (it printed nothing)."))
    version = version_number(_first_version_line(
        (out.stdout or out.stderr or "").strip()))
    return PathCheck(key, path, True, "{0}{1} — {2}".format(
        backend.label, (" v" + version) if version else "", path), version)


def validate_openems_python(path):
    """Can ``path`` run an openEMS deck? A :class:`PathCheck`. Never raises.

    The check is the deck's own first lines (``_OPENEMS_DECK_PREAMBLE``:
    the Windows DLL wiring, numpy, CSXCAD, openEMS) run by that interpreter
    with the environment the runner gives it (``foreign_python_env`` — under
    the FreeCAD 1.1.4 AppImage an inherited PYTHONHOME kills a venv python
    before its first line, measured 2026-10-17, so a check without it would
    refuse a correct pick there). A pass needs a python's NAME (checked
    before anything runs), exit 0, AND the marker the code prints after the
    last import.
    """
    key = OPENEMS_PYTHON_KEY
    try:
        path = (path or "").strip()
        refused = _file_refusal(key, path)
        if refused is not None:
            return refused
        # A python, by NAME, before anything is run with "-c": the check
        # hands the file python source code, and a program that is not a
        # python takes "-c" as an option it does not know. Measured
        # 2026-10-25: the openEMS binary picked here ABORTED on "-c"
        # (SIGABRT, a core dump kept by systemd-coredump — the very crash
        # the openEMS --help probe exists to avoid).
        base = os.path.basename(path)
        stem = os.path.splitext(base)[0] if os.name == "nt" else base
        if not _PYTHON_NAME.match(stem):
            return _refuse(key, path, (
                "{0} is not a python interpreter (EMStudio needs the python "
                "the openEMS modules were installed for — usually "
                "<openEMS prefix>/venv/bin/python, or venv\\Scripts\\"
                "python.exe on Windows).").format(base))
        from emstudio.solvers.base import foreign_python_env
        code = "\n".join(_OPENEMS_DECK_PREAMBLE + (
            "import openEMS as _m",
            "print({0!r}, getattr(_m, '__version__', ''))".format(
                _OPENEMS_IMPORT_MARK),))
        try:
            out = subprocess.run(
                [path, "-c", code], capture_output=True, text=True,
                stdin=subprocess.DEVNULL,
                env=foreign_python_env(os.environ),
                creationflags=procutil.CREATE_NO_WINDOW,
                timeout=OPENEMS_IMPORT_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return _refuse(key, path, "{0} did not finish importing the "
                           "openEMS modules within {1} s.".format(
                               path, OPENEMS_IMPORT_TIMEOUT_S))
        except OSError as exc:
            return _refuse(key, path, "{0} could not be started: {1}".format(
                path, exc))
        mark = next((ln for ln in (out.stdout or "").splitlines()
                     if ln.startswith(_OPENEMS_IMPORT_MARK)), None)
        if out.returncode != 0 or mark is None:
            last = [ln.strip() for ln in (out.stderr or "").splitlines()
                    if ln.strip()]
            why = last[-1] if last else "exit {0} and no answer".format(
                out.returncode)
            # Windows' "DLL load failed" means the modules ARE installed for
            # this python but openEMS's DLLs were not found — the deck (and
            # so this check) looks for CSXCAD.dll only three folders above
            # the interpreter (the venv-beside-openEMS layout the guided
            # install makes) or in EMSTUDIO_OPENEMS_DLL_DIR. A python kept
            # anywhere else is refused with only the import's own words
            # unless the remedy is said here (review, 2026-10-25).
            if "DLL load failed" in why:
                why += (" — openEMS's DLLs were not found. A run looks for "
                        "CSXCAD.dll three folders above this python (a venv "
                        "inside the openEMS folder) or in the folder named "
                        "by the EMSTUDIO_OPENEMS_DLL_DIR variable.")
            return _refuse(key, path, (
                "{0} cannot run an openEMS model: {1}").format(path, why))
        version = mark[len(_OPENEMS_IMPORT_MARK):].strip()
        return PathCheck(key, path, True, "python with openEMS{0} — {1}".format(
            (" " + version) if version else "", path), version)
    except Exception as exc:                  # noqa: BLE001 — the verdict
        return _refuse(key, path, "The check itself failed: {0}".format(exc))


def validate_openfoam_bashrc(path):
    """Is ``path`` an OpenFOAM ``etc/bashrc`` EMStudio can drive?

    Refused unless OpenFOAM's OWN discovery, run on exactly this file the
    way it would run on it as the ``openfoam`` preference
    (``openfoam.inspect_bashrc``: fork, required tools, and the runtime
    probe that runs a function object), calls it USABLE. Saving anything
    less would be worse than saving nothing: that preference REPLACES the
    search AND the EMSTUDIO_OPENFOAM variable (find_openfoam looks no
    further once it names a file — the order every other backend has), so
    a Foundation or defective bashrc there would hide a working install.
    """
    key = "openfoam"
    try:
        note = path_field_note(key)
        if note:
            return _refuse(key, path, note)
        path = (path or "").strip()
        refused = _file_refusal(key, path, program=False)
        if refused is not None:
            return refused
        info = _openfoam.inspect_bashrc(path)
        if not info.version:
            return _refuse(key, path, (
                "{0} does not look like an OpenFOAM etc/bashrc: it sets no "
                "WM_PROJECT_VERSION.").format(path))
        if not info.usable:
            return _refuse(key, path, _openfoam.note_for(info) or (
                "{0} is not usable.".format(path)))
        return PathCheck(key, path, True, "{0} — {1}".format(
            info.describe(), path), info.version)
    except Exception as exc:                  # noqa: BLE001 — the verdict
        return _refuse(key, path, "The check itself failed: {0}".format(exc))


def check_path(key, path):
    """The check for whichever field ``key`` names (dispatch only)."""
    if key == OPENEMS_PYTHON_KEY:
        return validate_openems_python(path)
    if key == "openfoam":
        return validate_openfoam_bashrc(path)
    return validate_solver_path(key, path)


#: Where the saved paths live in a process with NO FreeCAD: a JSON file a host
#: names before Solver Setup is used; None = nothing saved, nothing read.
#: Inside FreeCAD this is never consulted — FreeCAD's own preferences are.
PREFS_FILE = None

#: Reads and saves of ``PREFS_FILE`` take turns within this process (review,
#: 2026-11-15). A worker thread read the file — the assistant's backend check
#: resolved its endpoint and key there at EVERY request — and a Cancel on its
#: progress frees the window while that worker runs on, so Settings…' Save
#: could rewrite the file in the middle of a read. Since 2026-11-16 that check,
#: like Settings…' own Test and Fetch models (2026-11-15), resolves them as it
#: starts, and an Ask's worker reads them only as it starts its one request,
#: under a window-modal progress: no assistant worker reads during a Save now,
#: so for the assistant this lock is defence in depth. On Windows a read that
#: holds the file open makes the save's ``os.replace`` raise WinError 5, and
#: Save stopped after one or two of its three keys (4, then 6, of 10
#: Cancel-then-Saves with Windows' sharing rule simulated; none of 10 with this
#: lock). Held by the five public methods — a set's whole read-modify-write, so
#: no read falls inside one — and never inside ``_read`` / ``_write``: a check
#: that times those times the file access alone, never a wait. Re-entrant: a
#: method that calls another cannot deadlock itself. ``_JsonPrefs`` is built
#: only without FreeCAD (``params``), so inside FreeCAD this lock is never
#: taken.
_PREFS_LOCK = threading.RLock()


class _JsonPrefs(object):
    """The five ``ParamGet`` calls this module and Solver Setup make, on the
    JSON file ``PREFS_FILE``. Written whole and atomically (a temp file
    renamed over it), so a crash mid-save never leaves half a file."""

    def __init__(self, path):
        self.path = path

    def _read(self, to_write=False):
        """The file's settings. A file that is not there is no settings.
        One that is there and cannot be read is no settings for a READ
        (the caller's default answers) — but ``to_write`` says the caller
        is about to write the whole file back, and then (2026-11-25):

        * a file that cannot be OPENED (a sharing violation, a permission)
          raises: until then it read as empty, and the save that followed
          replaced every saved solver path and the assistant's key with the
          one value being set;
        * a file that opens but is not this program's JSON is first kept
          beside itself as ``<name>.unreadable``, then replaced."""
        import json
        if not self.path:
            return {}                   # (_write says there is no file named)
        # Read as BYTES: a file that is not UTF-8 is "not this program's
        # JSON" like any other damage, never an exception out of a read.
        try:
            with open(self.path, "rb") as fh:
                raw = fh.read()
        except FileNotFoundError:
            return {}
        except (OSError, TypeError):
            if to_write:
                raise
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError:                  # (UnicodeDecodeError is one)
            data = None
        if isinstance(data, dict):
            return data
        if to_write and raw.strip():
            # Kept for its owner alone, as the settings file is (it may
            # still hold the assistant's key).
            try:
                fd = os.open(self.path + ".unreadable",
                             os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0),
                             0o600)
                with os.fdopen(fd, "wb") as fh:
                    fh.write(raw)
            except OSError:
                pass
        return {}

    def _write(self, data):
        import json
        if not self.path:
            raise RuntimeError("no preferences file named (solvers.PREFS_FILE)")
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        tmp = self.path + ".tmp"
        # Readable by its owner only (0600): the file can hold an API key
        # (the assistant's AssistantApiKey), and open(…, "w") made it 0664
        # under a 0002 umask — readable by every account on the machine.
        # The mode is given as the temp file is CREATED, so the key is never
        # readable in between; os.replace keeps it on the file itself. A temp
        # file a crash left behind is removed first: O_CREAT keeps an
        # existing file's mode. O_BINARY (Windows only): open() sets it
        # itself, a bare os.open does not, and the C runtime would then turn
        # every newline the text layer already wrote as "\r\n" into "\r\r\n".
        try:
            os.remove(tmp)
        except OSError:
            pass
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0),
                     0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=1, sort_keys=True)
        os.replace(tmp, self.path)

    # Each public method holds ``_PREFS_LOCK`` (see there) around its file
    # access: a worker's read and the GUI thread's save take turns.
    def GetString(self, key, default=""):                       # noqa: N802
        with _PREFS_LOCK:
            v = self._read().get(key)
        return v if isinstance(v, str) else default

    def SetString(self, key, value):                            # noqa: N802
        with _PREFS_LOCK:
            data = self._read(to_write=True)
            data[key] = str(value)
            self._write(data)

    def RemString(self, key):                                   # noqa: N802
        with _PREFS_LOCK:
            data = self._read(to_write=True)
            if data.pop(key, None) is not None:
                self._write(data)

    def GetBool(self, key, default=False):                      # noqa: N802
        with _PREFS_LOCK:
            v = self._read().get(key)
        return v if isinstance(v, bool) else default

    def SetBool(self, key, value):                              # noqa: N802
        with _PREFS_LOCK:
            data = self._read(to_write=True)
            data[key] = bool(value)
            self._write(data)


def params():
    """Where saved solver paths live: FreeCAD's preferences inside FreeCAD
    (exactly as before), the ``PREFS_FILE`` JSON outside it."""
    try:
        import FreeCAD  # noqa: PLC0415  (intentional lazy import)
    except ImportError:
        return _JsonPrefs(PREFS_FILE)
    return FreeCAD.ParamGet(PREF_GROUP)


def _params():
    return params()


def save_path(check):
    """Save a pick that PASSED its check. The ONLY writer of these keys.

    Takes the :class:`PathCheck`, not a path, so nothing can be saved that
    was not checked: a refused or forged check raises instead of writing.
    """
    if not (isinstance(check, PathCheck) and check.ok and check.path):
        raise ValueError("only a pick that passed its check can be saved")
    _params().SetString(check.key, check.path)


def clear_saved_path(key):
    """Remove the saved path for ``key`` (the resolver searches again)."""
    _params().RemString(key)


def openfoam_status_note():
    """The found-but-unusable OpenFOAM diagnostic, or ''. Never raises.

    Surfaced wherever a MISSING row would otherwise hide the real story
    (wrong fork / missing tools / the defective distro build) — the dialog
    and the text report both append it.
    """
    try:
        return _openfoam.status_note()
    except Exception:
        return ""


#: Where the FastFieldSolvers Windows bundle installs FastHenry2. Its presence
#: is the ANSWER to "I installed FastHenry, why does this still say MISSING?"
_FFS_DIRS = (
    r"C:\Program Files (x86)\FastFieldSolvers\FastHenry2",
    r"C:\Program Files\FastFieldSolvers\FastHenry2",
)


def fasthenry_status_note():
    """Found-the-GUI-but-it-is-unusable diagnostic, or ''. Never raises.

    An installed FastHenry2 shows as MISSING and that looks like a detection
    bug — AJ hit exactly that (2026-08-13). It is not: EMStudio drives solvers
    as subprocesses and FastHenry2.exe is Automation-only. Saying so beats a
    bare MISSING, which is the same silent-absence class the v0.91.0 fixes
    were about. Detection itself is deliberately NOT taught this binary: it
    would report FastHenry usable and every solve would hang to its timeout.
    """
    try:
        if os.name != "nt":
            return ""
        for d in _FFS_DIRS:
            if os.path.isfile(os.path.join(d, "FastHenry2.exe")):
                return ("FastHenry2 IS installed at {0}, but it is the "
                        "Automation (COM) build: its own release notes record "
                        "that command-line arguments were removed in 2004, and "
                        "it hangs when given any. EMStudio needs a command-line "
                        "'fasthenry' — click Install… for EMStudio's own CLI "
                        "build, or compile one from source.".format(d))
        return ""
    except Exception:                          # noqa: BLE001 — advisory only
        return ""


def openfoam_clear_cache():
    """Forget cached OpenFOAM discovery (Re-detect / post-install)."""
    try:
        _openfoam.clear_cache()
    except Exception:
        pass


def _lib_present(stem):
    """True if a shared library with this stem can be found on this platform.

    ⚠ **`ldconfig` is glibc, i.e. Linux only.** macOS has no such tool and
    Windows has no such concept, so the original implementation's bare
    ``except: return False`` reported EVERY "lib" prerequisite as missing on
    those platforms — permanently, and with no way for the user to satisfy it.
    On macOS that blocked the guided source builds behind prerequisites that
    were very often already installed by Homebrew.

    ⛳ **`os.name` is "posix" on macOS AND Linux**, which is the trap this
    project has hit before and why the branch below tests
    ``sys.platform == "darwin"`` explicitly rather than assuming posix means
    Linux.

    macOS is probed through Homebrew's own prefix (``/opt/homebrew`` on Apple
    silicon, ``/usr/local`` on Intel) in **two** places, because Homebrew puts
    libraries in two places: ``<prefix>/lib`` for ordinary formulae, and
    ``<prefix>/opt/<name>/lib`` for **keg-only** ones it refuses to symlink
    into ``lib`` at all. ``openblas`` and ``lapack`` are keg-only (they collide
    with Apple's Accelerate framework), so checking only ``<prefix>/lib``
    answers "missing" for a library that is fully installed — verified on the
    build host, where the ``lib`` glob finds nothing and the ``opt`` glob finds
    ``libopenblas.dylib``.

    If Homebrew is absent there is nothing left to consult, and the honest
    answer is **True** rather than False: an unprovable prerequisite must not
    masquerade as a proven-missing one and block a build that would have
    worked. A genuinely missing library still fails the compile with its own,
    accurate error.
    """
    if sys.platform == "darwin":
        import glob

        prefixes = []
        try:
            # creationflags even on the macOS-only branch: the smoke gate
            # enforces it on EVERY spawn rather than reasoning about which
            # platform each one can reach, which is why it caught this one.
            out = subprocess.run(
                ["brew", "--prefix"], capture_output=True, text=True,
                timeout=10,
                creationflags=procutil.CREATE_NO_WINDOW).stdout.strip()
            if out:
                prefixes.append(out)
        except Exception:
            pass
        prefixes += ["/opt/homebrew", "/usr/local"]
        for prefix in prefixes:
            libdir = os.path.join(prefix, "lib")
            if glob.glob(os.path.join(libdir, "lib" + stem + "*.dylib")):
                return True
            # ⚠⚠ KEG-ONLY FORMULAE LIVE SOMEWHERE ELSE, AND openblas IS ONE.
            # Homebrew deliberately does not symlink some formulae into
            # <prefix>/lib -- openblas and lapack among them, because they
            # collide with Apple's own Accelerate framework. They install
            # fully, under <prefix>/opt/<name>/lib. Globbing only <prefix>/lib
            # therefore answers "missing" on a machine where `brew install
            # openblas` has already succeeded, which is precisely the false
            # negative this entire branch exists to prevent.
            # MEASURED on the arm64 build host 2026-08-21: openblas installed,
            # /opt/homebrew/lib/libopenblas*.dylib -> no matches, while
            # /opt/homebrew/opt/openblas/lib/libopenblas.dylib IS there. Before
            # this line _lib_present("openblas") returned False on that box.
            kegdir = os.path.join(prefix, "opt", stem, "lib")
            if glob.glob(os.path.join(kegdir, "lib" + stem + "*.dylib")):
                return True
        # Homebrew present and the library genuinely absent -> False; Homebrew
        # absent -> we cannot tell, so do not claim it is missing.
        return not any(os.path.isdir(os.path.join(p, "lib")) for p in prefixes)
    if os.name == "nt":
        # Windows resolves DLLs per-process at load time; there is no registry
        # to consult, and the guided installers carry their own dependencies.
        # Claiming "missing" here would block installs that work.
        return True
    try:
        out = subprocess.run(["ldconfig", "-p"], capture_output=True, text=True,
                             timeout=10,
                             creationflags=procutil.CREATE_NO_WINDOW).stdout
    except Exception:
        # ldconfig missing on a non-Darwin posix box (musl, a slim container):
        # unprovable, not proven-missing. Same reasoning as the macOS branch.
        return True
    # ⚠⚠ A RUNTIME SONAME IS NOT A BUILD PREREQUISITE, AND THIS TEST USED TO
    # ACCEPT ONE. It was `("lib" + stem) in out` — a substring search of the
    # whole cache — but every "lib" Prereq in this file names a **-dev**
    # package (libopenblas-dev, libhdf5-dev, libvtk9-dev, libboost-all-dev,
    # libgmp-dev, libtinyxml-dev). On Linux the dev/runtime split is real:
    # `libfoo.so.N` (the versioned SONAME) ships in the RUNTIME package, which
    # FreeCAD, numpy and half the desktop already pull in, while the headers
    # and the unversioned `libfoo.so` link the compiler needs come from the
    # -dev package (Debian Policy §8.1 vs §8.4). So the old test answered True
    # on a box with no headers at all, check_prereqs passed, and Palace's
    # 30-90 minute superbuild then died at configure with "Could NOT find
    # BLAS" — the exact message the OpenBLAS Prereq's `why` promises to
    # prevent. MEASURED here 2026-08-29: `_lib_present("absl_base")` returned
    # True while `gcc -labsl_base` could not link (libabsl-dev absent, only
    # the runtime libabsl_base.so.20220623 in the cache).
    #
    # So require a DEVELOPMENT entry: a cached name that ends in a bare `.so`.
    # ldconfig caches the -dev symlink under its own file name as well as the
    # SONAME, verified on this box: `libopenblas.so`, `libhdf5_serial.so`
    # (libhdf5-dev), `libvtkCommonCore-9.1.so` (libvtk9-dev) are all listed
    # when the dev package is installed and all absent when it is not.
    #
    # ⛳ The character AFTER the stem is load-bearing, not pedantry: a plain
    # prefix test makes `libgmpxx.so` answer for stem "gmp", and — worse —
    # `libtinyxml2.so` answer for "tinyxml", when homebrew's own note above
    # records that tinyxml2 is a DIFFERENT API that builds and then fails
    # further in. Only `.` (nothing left but ".so"), `-` (VTK's ABI tag) and
    # `_` (HDF5's serial/openmpi flavour) continue the same library's name.
    #
    # Residual risk, recorded where the next person will hit it. Measured over
    # 60 random stems on this box against `gcc -l<stem>`: the old substring
    # test disagreed with the linker 42 times, this one 4. Three of the four
    # are ROCm libraries under /opt/rocm-6.4.2/lib — this answers True and is
    # RIGHT (the dev link is there); `ld` simply does not read ld.so.conf, so
    # the linker proxy is what is narrow. The fourth is the real false-negative
    # class: ⛳ **a -dev "library" can be an ASCII LINKER SCRIPT, not an ELF
    # symlink** — /usr/lib/x86_64-linux-gnu/libncurses.so is the 31-byte text
    # `INPUT(libncurses.so.6 -ltinfo)` — and ldconfig cannot cache a file that
    # is not an object, so no dev entry appears for it. All six stems this
    # file actually asks about are plain ELF symlinks and answer True
    # (verified: openblas, hdf5, vtkCommonCore, boost_system, gmp, tinyxml).
    # A false negative here only disables the Build button, and the row still
    # names the apt package while manual_hint carries the full recipe —
    # recoverable, where the old direction cost the user a 90-minute compile.
    # If a linker-script prerequisite ever joins the registry, add a
    # filesystem glob of the linker's search dirs as a FALLBACK; do not widen
    # the match back to a substring.
    prefix = "lib" + stem
    for line in out.splitlines():
        name = line.strip().split(" ", 1)[0]
        if not name.startswith(prefix) or not name.endswith(".so"):
            continue
        rest = name[len(prefix):-len(".so")]
        if rest == "" or rest[0] in "-_.":
            return True
    return False


def check_prereqs(backend):
    """Probe a backend's build prerequisites. Returns list of (Prereq, ok: bool).

    Advisory entries (empty apt AND a why-note, like FastHenry's -fcommon flag)
    always report ok=True — they are surfaced as notes, not blockers.
    """
    results = []
    prereqs = backend.prerequisites
    if _is_mac() and backend.mac_prerequisites:
        prereqs = backend.mac_prerequisites
    for p in prereqs:
        if not p.apt and p.why:
            results.append((p, True))  # advisory note
            continue
        if p.kind == "bin":
            # ⚠ On a Mac, ALSO Homebrew's own bin folders. FreeCAD started
            # from the Finder inherits launchd's PATH, which has neither
            # /opt/homebrew/bin nor /usr/local/bin in it, so `which cmake`
            # answers "missing" for a cmake brew installed a minute ago. The
            # build steps put the same folders on their PATH (_MAC_PATH).
            ok = shutil.which(p.token) is not None or any(
                os.path.isfile(os.path.join(d, p.token))
                for d in _MAC_BREW_BINS if _is_mac())
        elif p.kind == "lib":
            ok = _lib_present(p.token)
        elif p.kind == "xcode":
            # `xcode-select -p` prints the active developer directory and
            # exits 0 only when one is installed (2 otherwise).
            try:
                ok = subprocess.run(
                    ["xcode-select", "-p"], capture_output=True, timeout=10,
                    creationflags=procutil.CREATE_NO_WINDOW).returncode == 0
            except Exception:
                ok = False
        elif p.kind == "pip":
            try:
                __import__(p.token)
                ok = True
            except Exception:
                ok = False
        else:
            ok = False
        results.append((p, ok))
    return results


#: Where the GPU build recipe lives. Referenced from the installer hint and
#: from :func:`palace_gpu_plan`, so the two can never drift apart.
PALACE_GPU_DOC = "docs/PALACE_GPU_BUILD.md"


def palace_gpu_plan(gpus=None, platform=None):
    """What it would take to get a GPU-capable Palace on THIS machine.

    Returns a dict:
      supported   — bool, can a GPU build work on this OS at all
      vendor/arch — "AMD"/"NVIDIA" and e.g. "gfx1100", "" when unknown
      reason      — why not, when ``supported`` is False (always populated then)
      flags       — the exact cmake flags, in order
      patch       — "" or a one-line description of the source edit still needed
      missing     — [(what, how to get it), ...] prerequisites NOT found
      doc         — where the full recipe with the reasoning lives

    ⚠⚠ THE POINT OF THIS FUNCTION IS THAT A GPU BUILD MUST NOT FAIL SILENTLY OR
    FAIL LATE. Palace's superbuild is a 30-60 minute compile; discovering
    halfway through that ROCm or nvcc is absent wastes all of it. Worse, one of
    the AMD defects produces a build that SUCCEEDS and yields a CPU-only
    libCEED, so "it compiled" is not evidence of anything. Everything knowable
    up front is checked up front, and the artefact check is in the doc.

    ⚠ ALL THREE PLATFORMS, and they genuinely differ — this is not a case where
    one branch covers two. ``os.name`` is "posix" on macOS AND Linux, so macOS
    needs its own test.
    """
    import sys as _sys

    plat = platform or ("nt" if os.name == "nt"
                        else ("darwin" if _sys.platform == "darwin" else "linux"))
    out = {"supported": False, "vendor": "", "arch": "", "reason": "",
           "flags": [], "patch": "", "missing": [], "doc": PALACE_GPU_DOC,
           "platform": plat}

    if plat == "darwin":
        # ⚠ PERMANENT, not a gap waiting to be closed. Palace declares exactly
        # two GPU options, PALACE_WITH_CUDA and PALACE_WITH_HIP (verified by
        # reading its CMakeLists: no SYCL, Metal or OpenCL path exists), and
        # Apple silicon has neither CUDA nor ROCm. Saying "not yet" here would
        # be a promise nobody can keep.
        out["reason"] = (
            "macOS cannot run a GPU solve: Palace offers only CUDA and HIP "
            "back ends, and Apple silicon has neither. This is a limit of the "
            "solver, not of EMStudio, and it is not expected to change. Macs "
            "use the CPU path, which is fully supported.")
        return out

    if gpus is None:
        try:
            from emstudio.setup.accel import detect_gpus
            gpus = detect_gpus()
        except Exception:                                        # noqa: BLE001
            gpus = []
    if not gpus:
        out["reason"] = (
            "No CUDA or ROCm GPU was detected, so there is nothing for a GPU "
            "build to run on. EMStudio will keep using the CPU path.")
        return out

    gpu = gpus[0]
    out["vendor"] = gpu.get("vendor", "")
    out["arch"] = gpu.get("arch", "")

    if plat == "nt":
        # Palace has no native Windows build (see WIN_HINTS), so a Windows GPU
        # solve inherits WSL2's story. NVIDIA supports CUDA inside WSL2;
        # ROCm-in-WSL2 is not a route this project has tested, and saying
        # otherwise would be guessing on the user's time.
        out["reason"] = (
            "Palace has no native Windows build, so a GPU solve would have to "
            "run inside WSL2. NVIDIA supports CUDA there; AMD ROCm under WSL2 "
            "is not a route EMStudio has tested, so it is not claimed. Build "
            "inside the WSL2 distribution following {0}.".format(PALACE_GPU_DOC))
        return out

    common = ["-DCMAKE_INSTALL_PREFIX=$HOME/opt/palace"]
    if "NVIDIA" in out["vendor"].upper():
        out["supported"] = True
        arch = "".join(c for c in out["arch"] if c.isdigit()) or "<sm_XX>"
        out["flags"] = common + ["-DPALACE_WITH_CUDA=ON",
                                 "-DCMAKE_CUDA_ARCHITECTURES=" + arch]
        for name, token, how in (
                ("CUDA compiler (nvcc)", "nvcc",
                 "Install the NVIDIA CUDA Toolkit for your distribution: "
                 "https://developer.nvidia.com/cuda-downloads"),
                ("NVIDIA driver tools", "nvidia-smi",
                 "Install the NVIDIA proprietary driver package for your "
                 "distribution"),
        ):
            if shutil.which(token) is None:
                out["missing"].append((name, how))
        # ⚠ NOT VALIDATED HERE — no NVIDIA card exists on any machine this
        # project owns. The flags are Palace's own documented ones and the AMD
        # defects below are all AMD-specific, but "expected" is not "measured".
        out["reason"] = ("CUDA flags are Palace's documented ones and have NOT "
                         "been run on hardware by this project.")
        return out

    if "AMD" in out["vendor"].upper():
        out["supported"] = True
        rocm = _rocm_root()
        arch = out["arch"] or "<gfxNNNN>"
        out["flags"] = common + [
            "-DPALACE_WITH_HIP=ON",
            "-DCMAKE_HIP_ARCHITECTURES=" + arch,
            "-DROCM_DIR=" + (rocm or "/opt/rocm"),
            "-DCMAKE_CXX_COMPILER=" + (rocm or "/opt/rocm") + "/lib/llvm/bin/clang++",
            "-DBUILD_SHARED_LIBS=ON",
            "-DPALACE_WITH_MAGMA=OFF",
        ]
        out["patch"] = (
            "cmake/ExternalMFEM.cmake needs three -D*_TARGET_NAMES lines added "
            "for ROCm >= 6 (see {0}); without them MFEM's configure fails with "
            "'rocsparse: unknown target'.".format(PALACE_GPU_DOC))
        for name, token, how in (
                ("HIP compiler (hipcc)", "hipcc",
                 "Install ROCm: https://rocm.docs.amd.com/ (AMD's "
                 "amdgpu-install script is the supported route)"),
                ("ROCm device query (rocminfo)", "rocminfo",
                 "Part of ROCm — install the rocminfo component"),
        ):
            if shutil.which(token) is None:
                out["missing"].append((name, how))
        if rocm and not os.path.isfile(
                os.path.join(rocm, "lib", "llvm", "bin", "clang++")):
            out["missing"].append(
                ("ROCm clang++ ({0}/lib/llvm/bin/clang++)".format(rocm),
                 "Install the ROCm LLVM component; MFEM cannot be compiled by "
                 "GNU g++ when HIP is on"))
        if rocm and not os.path.isfile(
                os.path.join(rocm, "lib", "libamdhip64.so")):
            # This is THE silent one: libCEED probes for exactly this file and
            # drops every /gpu/hip backend without a word if it is absent.
            out["missing"].append(
                ("HIP runtime ({0}/lib/libamdhip64.so)".format(rocm),
                 "Install the ROCm HIP runtime. Without it the build SUCCEEDS "
                 "and produces a CPU-only libCEED with no warning"))
        return out

    out["reason"] = (
        "A GPU was detected but its vendor ({0!r}) is neither NVIDIA nor AMD, "
        "and Palace supports only CUDA and HIP.".format(out["vendor"]))
    return out


def _rocm_root():
    """The ROCm INSTALL ROOT, or "" — never the lib/llvm subdirectory.

    ⚠ This distinction is the whole of AMD defect (1): on ROCm >= 6 the HIP
    compiler lives at <root>/lib/llvm/bin, so anything deriving the root from
    the compiler's path lands two levels too deep, in a directory with no
    lib/libamdhip64.so.
    """
    import glob as _glob

    for cand in sorted(_glob.glob("/opt/rocm-*"), reverse=True) + ["/opt/rocm"]:
        if os.path.isfile(os.path.join(cand, "lib", "libamdhip64.so")):
            return cand
    return ""


def install_plan():
    """Complete machine-readable install report — the guided installer's engine.

    Returns dict:
      found:    [SolverInfo, ...]
      missing:  [{info, apt_line or '', steps, prereqs_ok, missing_prereqs,
                  advisories}, ...]
      apt_line: one combined 'sudo apt install ...' covering every missing
                apt-installable backend AND every missing build prerequisite,
                so a user gets ONE command for the sudo part. Empty off Linux.
      brew_line: the macOS equivalent, 'brew install ...'. Empty off macOS.
    """
    is_win = os.name == "nt"
    is_mac = _is_mac()
    found, missing = [], []
    apt_pkgs = []
    brew_pkgs = []
    for info in detect_all().values():
        if info.found:
            found.append(info)
            continue
        b = info.backend
        if is_mac:
            # macOS: Homebrew for what has a formula, source builds for the
            # rest. Never apt — that was the reported bug.
            prereqs = check_prereqs(b)
            missing_prereqs = [p for p, ok in prereqs if not ok]
            for p in missing_prereqs:
                brew_pkgs.extend(p.brew.split())
            if b.brew_package:
                brew_pkgs.extend(b.brew_package.split())
            missing.append({
                "info": info,
                "steps": install_hint(b),
                "prereqs_ok": not missing_prereqs,
                "missing_prereqs": missing_prereqs,
                "advisories": [p for p, ok in prereqs if ok and p.why and not p.apt],
            })
            continue
        if is_win:
            # Windows: no apt, no from-source build prerequisites — native
            # installers / WSL2 only. Keep the entry free of Linux concepts.
            missing.append({
                "info": info,
                "steps": install_hint(b),
                "prereqs_ok": True,
                "missing_prereqs": [],
                "advisories": [],
            })
            continue
        prereqs = check_prereqs(b)
        missing_prereqs = [p for p, ok in prereqs if not ok]
        advisories = [p for p, ok in prereqs if ok and p.why and not p.apt]
        for p in missing_prereqs:
            apt_pkgs.extend(p.apt.split())
        if b.apt_package and not b.source_build:
            apt_pkgs.extend(b.apt_package.split())
        missing.append({
            "info": info,
            "steps": install_hint(b),
            "prereqs_ok": not missing_prereqs,
            "missing_prereqs": missing_prereqs,
            "advisories": advisories,
        })
    # dedupe, keep order
    seen = set()
    apt_pkgs = [p for p in apt_pkgs if not (p in seen or seen.add(p))]
    seen = set()
    brew_pkgs = [p for p in brew_pkgs if not (p in seen or seen.add(p))]
    return {
        "found": found,
        "missing": missing,
        # apt is a Debian concept — never surfaced on Windows OR macOS
        "apt_line": "" if (is_win or is_mac) else (
            ("sudo apt install -y " + " ".join(apt_pkgs)) if apt_pkgs else ""),
        # ...and brew is a macOS one. Exactly one of these is ever non-empty.
        "brew_line": ("brew install " + " ".join(brew_pkgs))
                     if (is_mac and brew_pkgs) else "",
    }


#: Every Homebrew formula named anywhere in this file, VERIFIED to exist in
#: homebrew-core (checked against formulae.brew.sh/api/formula/<name>.json on
#: 2026-08-02). A gate in tests/smoke.py refuses any `brew=` or `brew_package`
#: outside this set. This exists because `tinyxml` was added here from memory,
#: shipped, and does not exist — the exact failure the macOS fix was FOR: a
#: confident command that cannot run. If you add a formula, curl the API first
#: and add it here in the same commit.
VERIFIED_BREW_FORMULAE = {
    "gmsh", "cmake", "git", "hdf5", "vtk", "boost", "cgal", "gmp",
    "open-mpi", "openblas", "gcc",
    # formulae.brew.sh/api/formula/python@3.12.json -> 200, 2026-12-27
    "python@3.12",
}

#: The apt half of the same allow-list, and it was MISSING until 2026-08-29 —
#: which is how `elmerfem-csc` (a CSC-PPA-only package) reached the combined
#: `sudo apt install` line and made the one command Solver Setup offers install
#: NOTHING. Every name here was checked with `apt-cache policy <name>` on Ubuntu
#: 24.04 / Mint 22 and comes from archive.ubuntu.com, i.e. a stock sources.list
#: can resolve it with no repository added first.
#:
#: ⚠ THE FAILURE MODE IS ALL-OR-NOTHING, which is why an apt name is far less
#: forgiving than a brew one: apt refuses the WHOLE transaction on a single name
#: it cannot locate ("E: Unable to locate package …"), so one bad entry in a
#: fifteen-package line installs zero packages, not fourteen. Homebrew installs
#: what it can and complains about the rest.
#:
#: A package that needs a PPA / third-party repo added first does NOT belong
#: here and must NOT be set as a backend's `apt_package` or a `Prereq.apt` —
#: put its two commands in `manual_hint` instead (Elmer and OpenFOAM both do).
#: If you add a name, run `apt-cache policy` first and add it in the same commit.
VERIFIED_APT_PACKAGES = {
    # backends
    "nec2c", "gmsh",
    # build prerequisites
    "build-essential", "gfortran", "cmake", "git",
    "libhdf5-dev", "libvtk9-dev", "libboost-all-dev", "libcgal-dev",
    "libgmp-dev", "libtinyxml-dev", "libopenblas-dev",
    "libopenmpi-dev", "openmpi-bin",
    "python3-venv", "python3-setuptools", "cython3",
}

# macOS install guidance per backend. Homebrew where a formula really exists,
# an honest "build it / see the docs" where it does not. Deliberately NOT a
# copy of the Linux text with apt swapped for brew: most of these have no
# formula at all, and inventing one is how a user ends up with a command that
# fails and guidance they stop believing.
MACOS_HINTS = {
    # Since 2026-12-27 this describes the MEASURED Mac build, the one the
    # Build… button runs (MAC_BUILD_PLANS["openems"]) and USER_MANUAL.md
    # writes out command by command. Before that it was the Linux recipe
    # with brew swapped in, which had never been run on a Mac.
    # ⚠ The smoke test refuses the bare formula-like word for TinyXML in this
    # text (it is not in homebrew-core); "TinyXML" is prose and passes.
    "openems": "No Homebrew formula: a source build, and the Build… button "
               "runs it (about 2 minutes, no sudo, into ~/opt/openEMS). "
               "First: xcode-select --install, then brew install cmake git "
               "hdf5 boost python@3.12. The build fetches TinyXML v1 (2.6.2; "
               "homebrew-core has only the different-API version 2), checks "
               "its SHA-256 and compiles it into ~/opt/openEMS, makes a "
               "Python 3.12 venv beside the program, clones "
               "https://github.com/thliebig/openEMS-Project.git and builds "
               "it with the geometry viewer off (so neither VTK nor CGAL is "
               "needed), then builds the Python modules into the venv. The "
               "same commands, to run by hand, are in USER_MANUAL.md, "
               "section 'openEMS on macOS'.",
    "nec2": "No Homebrew formula in homebrew-core for ANY NEC engine (checked: "
            "nec2c, necpp, opennec, xnec2c — none exist). Two engines work, and "
            "EMStudio reads both. nec2++ (necpp) is the better-maintained one and "
            "builds with CMake: git clone https://github.com/tmolteno/necpp.git "
            "~/opt/necpp && cmake -S ~/opt/necpp -B ~/opt/necpp-build "
            "-DCMAKE_BUILD_TYPE=Release && cmake --build ~/opt/necpp-build. "
            "nec2c is the smaller C build (https://www.qsl.net/5b4az/, or the "
            "KJ7LNW fork with autoconf/automake). Measured 2026-08-03 on Apple "
            "Silicon: the two agree to 4 significant figures on the shipped "
            "dipole benchmark (296.28 MHz, 71.92 ohm, 2.13 dBi), so pick either.",
    "fasthenry": "No Homebrew formula. Build from source: git clone "
                 "https://github.com/ediloren/FastHenry2.git && cd "
                 "FastHenry2/src/fasthenry && make fasthenry "
                 "CFLAGS=\"{0}\"  — Apple clang 15+ and GCC 14+ make the "
                 "implicit-* diagnostics errors, Apple clang 21 adds "
                 "return-mismatch, and GCC 15 defaults to C23 (which needs "
                 "-std=gnu17 or every K&R call becomes 'too many arguments'). "
                 "Every flag shown is required, not optional. No compiled "
                 "CLI is published for macOS — you build your own "
                 "copy.".format(FASTHENRY_CFLAGS),
    "elmer": "No Homebrew formula. CSC publishes macOS builds — see "
             "https://www.elmerfem.org/ (Download → macOS), or build with "
             "brew install cmake open-mpi openblas first.",
    # The tap command below is deliberately NOT in brew_package /
    # VERIFIED_BREW_FORMULAE: those gate homebrew-CORE formulae, and core has
    # no openfoam at all (formulae.brew.sh/api/formula/openfoam.json → 404,
    # checked 2026-08-06). The gerlero tap packages the ESI fork EXCLUSIVELY
    # and ships a sourceable etc/bashrc shim inside the .app — both verified
    # from the repo source the same day.
    "openfoam": "{0}  — the community OpenFOAM.app (ESI fork, exactly what "
                "EMStudio needs; Apple-silicon Macs on macOS 14+; Intel Macs "
                "cap at v2506 via app release 2.1.2). Manual alternative: "
                "download the release zip from "
                "https://github.com/gerlero/openfoam-app and drop the .app "
                "in /Applications (unnotarized: right-click → Open once). "
                "The openfoam.org Foundation fork does NOT work with "
                "EMStudio's cases.".format(_openfoam.MACOS_BREW_CMD),
    "palace": "No Homebrew formula. macOS IS supported by the CMake superbuild: "
              "xcode-select --install, brew install cmake open-mpi openblas gcc, then "
              "git clone https://github.com/awslabs/palace.git ~/opt/palace-src && "
              "cmake -S ~/opt/palace-src -B ~/opt/palace-src/build "
              "-DCMAKE_INSTALL_PREFIX=$HOME/opt/palace && cmake --build "
              "~/opt/palace-src/build -j $(sysctl -n hw.ncpu)",
    "gmsh": "brew install gmsh  — or the official .dmg from https://gmsh.info/",
}

# Windows install guidance per backend (native installers where they exist,
# honest WSL pointers where they don't).
WINDOWS_HINTS = {
    # NATIVE WINDOWS WORKS as of 2026-08-24 — proven live on the Windows VM
    # through the unmodified runner before the button existed: patch gate
    # -28.34 dB @ 2.4350 GHz, msl notch 3.6623 GHz == the stored reference.
    # The one measured trap is DLL closure: the upstream wheels do NOT bundle
    # their DLLs, and Python >= 3.8 does not consult PATH for the dependent
    # DLLs of extension modules, so a bare `pip install <wheel>` venv dies
    # "DLL load failed while importing CSXCAD". Two fixes ship: the guided
    # install writes a .pth that add_dll_directory()s the install root, and
    # every generated deck carries an nt-guarded add_dll_directory for hand
    # venvs that follow the venv-beside-binary convention.
    "openems": "One-click guided install available — the Install button "
               "downloads the official openEMS Windows build (~50 MB, "
               "per-user, no admin rights) and builds the Python environment "
               "the run pipeline needs from the zip's own wheels. Requires a "
               "system Python 3.13 or 3.14 (python.org) — the wheels cannot "
               "run on FreeCAD's bundled interpreter, and the button says so "
               "up front instead of failing after the download. Manual "
               "alternative: unzip to C:\\opt\\openEMS, create a venv AT "
               "C:\\opt\\openEMS\\venv with Python 3.13/3.14, and pip install "
               "the python\\*.whl files plus numpy and h5py — EMStudio "
               "detects that venv beside the binary automatically. WSL2 "
               "remains a supported alternative.",
    # VERIFIED on Windows 2026-08-03 (MinGW-w64 GCC 15.2.0 + CMake 4.4.2): the
    # nec2++ output is BYTE-IDENTICAL to the Linux build's on the shipped dipole
    # deck, so Windows finally has a native NEC engine instead of "use WSL2".
    # Two traps, both of which cost real time and neither of which prints
    # anything useful, so they are in the user-facing text:
    #   * a MinGW-built nec2++.exe needs FOUR DLLs beside it: libnecpp.dll —
    #     necpp's OWN shared library, which this list omitted until 2026-08-04
    #     and which no amount of MinGW-runtime hunting would have supplied —
    #     plus libstdc++-6.dll and libgcc_s_seh-1.dll, which pull in
    #     libwinpthread-1.dll transitively. Measured as a full `objdump -p`
    #     import closure, not guessed. Without any one of them it exits
    #     0xC0000135 (STATUS_DLL_NOT_FOUND) with NO message and NO output file.
    #   * `cmake --build` with no target fails at 100% linking nec2++_tests.exe
    #     (`__imp__set_abort_behavior` is MSVC-only CRT). The ENGINE is already
    #     built at that point — build `--target nec2++` and skip the tests.
    "nec2": "One-click guided install available — the Install button downloads "
            "nec2++ 2.3.4 (~1.5 MB, per-user, no admin rights), built from "
            "unmodified upstream source and published by the EMStudio project "
            "because no NEC engine has an official Windows build. Verified "
            "byte-identical to the Linux build on the shipped dipole deck. "
            "Manual alternative: git clone "
            "https://github.com/tmolteno/necpp.git, then cmake -S necpp -B "
            "build -G \"MinGW Makefiles\" -DCMAKE_BUILD_TYPE=Release && cmake "
            "--build build --target nec2++  (use --target nec2++, or the test "
            "executable fails to link at 100% with __imp__set_abort_behavior — "
            "that is MSVC-only CRT and does NOT mean the engine failed). Keep "
            "build/src/nec2++.exe together with libnecpp.dll from the same "
            "build, plus libstdc++-6, libgcc_s_seh-1 and libwinpthread-1 from "
            "your toolchain — miss any one and it exits 0xC0000135 silently, "
            "with no message and no output file.",
    # ⚠ Link the DIRECT file list, not the site root. The root's "download"
    # page (download.htm) is a registration FORM that lists no files at all,
    # so the old hint sent users somewhere that showed them nothing. Probed
    # 2026-08-12: the URL below is HTTP 200, application/octet-stream,
    # 27,202,233 bytes, no login and no redirect.
    # ⚠ The bundle does NOT give EMStudio a usable FastHenry, and the hint
    # used to say it did ("install it, then point EMStudio at fasthenry.exe").
    # It ships no fasthenry.exe at all, and its FastHenry2.exe cannot be driven
    # by argv — MEASURED 2026-08-13 on an installed copy: both `-help` and a
    # real .inp deck hang with no output and no Zc.mat. That is deliberate,
    # from their own History.txt shipped beside the binary: version 3.0
    # (2004/12/10) "Removed the possibility to pass arguments to FastHenry when
    # launching from the command line (must use Automation)". EMStudio drives
    # solvers as SUBPROCESSES, so an Automation-only binary is unusable here
    # and adding "FastHenry2.exe" to `executables` would be worse than the bug:
    # detection would report FastHenry found and every solve would then hang to
    # its timeout.
    "fasthenry": "One-click guided install available — the Install button "
                 "downloads EMStudio's own command-line FastHenry build "
                 "(fasthenry-win64.zip, ~0.24 MB, per-user, no admin rights, "
                 "no compiler), published on the EMStudioFree releases page "
                 "together with the exact source it was compiled from. "
                 "Licensing: the M.I.T. material under its 2003 licence "
                 "(use, copy, modify, sell and/or distribute for any purpose; "
                 "the notice travels in every copy) and FastFieldSolvers' own "
                 "modifications under the LGPL, as they stated in writing "
                 "(2026-08-13); both licence texts are inside the zip. ⚠ The "
                 "FastFieldSolvers Windows bundle is NOT a substitute: it "
                 "ships no fasthenry.exe, and its FastHenry2.exe is an "
                 "Automation (COM) application whose own release notes record "
                 "that command-line arguments were REMOVED in 2004 — measured "
                 "here, it hangs with no output. It is still worth having for "
                 "the FastHenry2 GUI itself: "
                 "https://www.fastfieldsolvers.com/dwnld02.htm (direct "
                 "download, no registration). If the download is blocked on "
                 "your network, a source build still works: with a MinGW "
                 "toolchain, git clone https://github.com/ediloren/FastHenry2 "
                 "and run make in src/fasthenry with the flags Solver Setup "
                 "prints (the Install button replaces the Build… button here; "
                 "Build… remains the route on Linux and macOS).",
    "elmer": "One-click guided install available — the Install button downloads the "
             "official CSC Windows build (~354 MB zip, per-user, no admin rights) "
             "and EMStudio detects it automatically. Manual alternative: the "
             "official installer at https://www.elmerfem.org/.",
    "palace": "No native Windows support (Linux/macOS only) — use WSL2.",
    # ⚠ SUPERSEDED 2026-08-08, and this hint said otherwise until 2026-08-26.
    # The 2026-08-06 measurement found ESI's native mingw binary 404ing and
    # concluded WSL2 was the only route. It 404s only at the wiki's
    # UNVERSIONED /source/latest/ name; the VERSIONED path exists, and the
    # native build was then measured end-to-end on the VM — silent, per-user,
    # NO admin. It is now the RECOMMENDED route and the dialog's default
    # button, with WSL2 offered beside it as the fuller one.
    "openfoam": "Two guided installs, and the Install button offers both. "
                "RECOMMENDED — ESI's native Windows build ({1}): silent, "
                "per-user, NO admin rights, and it ships its own MSYS2 bash. "
                "FULLER — EMStudio's own WSL2 distro ('{0}': Ubuntu rootfs, "
                "SHA256-verified, no Microsoft Store) with the official ESI "
                "packages inside it, which adds parallel runs and "
                "runtime-compiled code; that route alone has a ONE-TIME "
                "prerequisite needing Administrator + a reboot (enabling WSL2 "
                "itself, wsl --install --no-distribution) — the button "
                "explains it when needed instead of failing. Uninstall the "
                "WSL route with: wsl --unregister {0}."
                .format(_openfoam.WSL_DISTRO, _openfoam.WIN_NATIVE_VERSION),
    "gmsh": "One-click guided install available — the Install button downloads the "
            "official gmsh Windows zip (~37 MB, per-user, no admin rights). "
            "Manual alternative: https://gmsh.info/.",
}


# --- Windows guided installs ------------------------------------------------
# The Linux/macOS guided path COMPILES from source through bash. Native Windows
# has no bash, usually no compiler and often no admin rights, so its guided
# path is different in kind: DOWNLOAD the official prebuilt binaries into a
# per-user managed directory and extract them with the stdlib — no shell, no
# NSIS installer, no UAC prompt. Only backends whose upstream publishes real
# Windows binaries belong here; the rest keep their honest WINDOWS_HINTS
# (⚠ CORRECTED 2026-08-12: this said "fastfieldsolvers.com gates downloads
# behind a form". Its download.htm does, but dwnld02.htm serves the bundle
# installer directly — probed, 200 + octet-stream + 27 MB, no login. FastHenry
# stays out of the guided installs on the LICENCE question alone, not on
# availability. ⚠ CORRECTED AGAIN 2026-08-24: this block excluded openEMS
# because "the python-driven run pipeline is not wired on native Windows, so
# installing one would produce a 'found' solver that cannot run — worse than
# honesty". The pipeline was wired and PROVEN that night — see the openems
# plan below — and the same worse-than-honesty rule is why its install
# refuses up front when no wheel-compatible python exists. ⚠ CORRECTED
# AGAIN 2026-09-19: "FastHenry stays out … on the LICENCE question" is
# history — two entries here are SELF-HOSTED EMStudio builds, nec2++ since
# 2026-08 and FastHenry since the 2003 M.I.T. licence was confirmed accurate
# by M.I.T.'s licensing office on 2026-09-15; see the fasthenry entry).

def win_install_root():
    """Per-user root for guided Windows installs (%LOCALAPPDATA%/EMStudio/solvers)."""
    base = os.environ.get("LOCALAPPDATA") or os.path.join(
        os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, "EMStudio", "solvers")


def _managed_dirs(key):
    """Probe dirs for guided Windows installs. Empty off Windows."""
    if os.name != "nt":
        return ()
    root = os.path.join(win_install_root(), key)
    return (os.path.join(root, "bin"), root)


#: Guided Windows installs: official prebuilt archives only, from the
#: publisher's own distribution point (funet is CSC's mirror — CSC writes
#: Elmer; gmsh.info is gmsh's home).
#:
#: The Elmer URL is PINNED BY SHA-256 to CSC's 2026-09-17 devel snapshot
#: (upstream commit 11c118114) since 2026-10-07, on AJ's go. The rolling
#: "current build" name must never come back: CSC's NIGTLY_BUILD_IS_BROKEN.txt
#: (funet, 2026-08-05, citing our ElmerCSC/elmerfem#858) says the nightly
#: zips had AGAIN stopped bundling the MinGW runtime DLLs, the nightly is
#: abandoned ("we will not try to repair"), and the rolling names hold a
#: restored July-1 build.
#: History: rel26.1/ (release-pinned, stable name AND content) from
#: 2026-08-06 to 2026-10-07. It was left because its elmerf90 execs an
#: absolute D:/msys64/mingw64/bin/gfortran.exe from CSC's build machine
#: (exit 127 anywhere else; no PATH shim reaches an absolute exec), so a
#: Windows user could not compile a UDF. The snapshot carries upstream's
#: relocation arc (#911/#912/#917/#918/#921; our retests are in
#: docs/upstream/), so its elmerf90 finds the compiler it ships. funet
#: listed it from 09-17 but served it 403 until at least 10-04 (our note on
#: #858); it downloads since 10-07.
#: The snapshot's name carries its date and commit, so unlike the rolling
#: name it is not reused for new bytes; the hash makes that checkable rather
#: than assumed. It is also the hash GitHub recorded for the same build as
#: an Actions artifact (run 35218380847, commit 11c118114), so the funet
#: bytes are CSC's CI output, not a re-pack.
#: VERIFIED before switching (2026-10-07, the exact zip below, downloaded
#: and inspected): 371,522,563 bytes, 7563 entries under ONE top-level
#: folder (run_win_install finds the tree by the proof file, so the folder
#: name does not matter), bin/ElmerSolver.exe + ElmerGrid.exe + ElmerGUI.exe,
#: 231 DLLs in bin/ including every runtime DLL in the completion list
#: (plus libgomp-1.dll), no msmpi.dll.
#: Elmer gui/nompi is deliberate on BOTH axes: nompi because EMStudio drives
#: a headless serial ElmerSolver and MS-MPI needs its own admin installer;
#: gui — NOT nogui — because when this was chosen (rel26.1 era) the nogui
#: zip shipped no MinGW runtime DLLs at all, so its ElmerSolver.exe died
#: 0xC0000135 before printing a byte. The snapshot is published as one
#: nompi zip that INCLUDES ElmerGUI (verified above), so that choice holds
#: without a variant switch.
WIN_INSTALL_PLANS = {
    "elmer": {
        "estimate": "3-20 min (a ~354 MB download; no compile)",
        "url": "https://www.nic.funet.fi/pub/sci/physics/elmer/bin/windows/"
               "elmerfem-nompi-devel-26.2-11c118114-20260917_Windows-AMD64.zip",
        "sha256": "3ee35c8a1851319466b15e1d17ad6fe682bf13c048849404d141c7c3b47bb4ef",
        # The file that proves extraction found the real tree, relative to it.
        "proof": os.path.join("bin", "ElmerSolver.exe"),
        # UPSTREAM FIXED THIS — the completion step below is now normally a
        # NO-OP. When ElmerCSC/elmerfem#858 was filed the Windows zips shipped
        # NO MinGW runtime DLLs and ElmerSolver.exe died 0xC0000135 before
        # printing a byte. CSC refreshed the funet build on **2026-08-05** and
        # that build carried 316 DLLs in bin/, beside the exe (the snapshot
        # pinned since 2026-10-07 carries 231, all five below included).
        # VERIFIED on the
        # Windows VM the same day: extracted the refreshed zip, stripped PATH
        # to C:\Windows, ran NO completion step — ElmerSolver reached "ELMER
        # SOLVER FINISHED" (exit 0) and ElmerGrid ran (exit 0). It is genuinely
        # self-contained.
        #
        # The completion path is KEPT as a fallback. It was written when the
        # zip was a rolling "current build" URL that CSC could rebuild without
        # the runtime; the pinned snapshot carries all five (verified
        # 2026-10-07), so on it this is a no-op. ⚠ It was built and verified
        # for the rel26.1-era MINGW64 (msvcrt) zips; the pinned snapshot is a
        # UCRT64 build (its DLLs import api-ms-win-crt, not msvcrt.dll) made
        # with GCC 16.2.0, so these MINGW64 packages would be the wrong runtime
        # flavour for it. Before relying on this at a future re-pin, re-measure
        # (or switch runtime_pkgs to the ucrt64 names). `need` is computed
        # per-DLL, so on a complete zip nothing is downloaded at all.
        #
        # **libgomp-1.dll was REMOVED from this list on 2026-08-05.** It was
        # here because MSYS2's OpenBLAS is an OpenMP build — but CSC's own
        # libopenblas is not, so the refreshed zip neither ships it nor needs
        # it. Leaving it listed made `need` permanently non-empty, which fired
        # the MSYS2 download on every install of an already-complete tree and
        # turned a working install into a hard failure on any box whose
        # tar.exe cannot read zstd. A VERIFY list must describe what the
        # binary actually imports, or it stops being a check and becomes a
        # trigger.
        #
        # MSYS2 package names, measured against the live index 2026-08-04:
        # libgcc_s_seh-1 + libquadmath-0 come from gcc-libs, libgfortran-5
        # from gcc-LIBGFORTRAN, libwinpthread-1 from libwinpthread (the old
        # "-git" suffixed name is GONE from the index). GCC's Windows runtime
        # is backward-compatible — libgfortran so-version 5 covers GCC 8
        # through current — so a newer runtime under the GCC 10-built rel26.1
        # was the supported direction (the pinned snapshot is GCC 16.2.0 and
        # UCRT64 — see the ⚠ above).
        "runtime_dlls": ("libgfortran-5.dll", "libgcc_s_seh-1.dll",
                         "libquadmath-0.dll", "libwinpthread-1.dll",
                         "libopenblas.dll"),
        "runtime_pkgs": ("mingw-w64-x86_64-gcc-libs",
                         "mingw-w64-x86_64-gcc-libgfortran",
                         "mingw-w64-x86_64-libwinpthread",
                         "mingw-w64-x86_64-openblas"),
    },
    "gmsh": {
        "estimate": "1-3 min (a ~37 MB download; no compile)",
        "url": "https://gmsh.info/bin/Windows/gmsh-stable-Windows64.zip",
        "proof": "gmsh.exe",
    },
    # openEMS joined the guided installs 2026-08-24, ending the "python-driven
    # runs are not wired on native Windows" era: the whole pipeline was proven
    # live on the Windows VM first (patch gate -28.34 dB @ 2.4350 GHz, msl
    # notch 3.6623 GHz == the stored reference), through the UNMODIFIED
    # runner, before this entry existed.
    #
    # The pin points at upstream's v0.37.0-rc1 MSVC build, and the choice is
    # forced, not preference: it is the ONLY upstream zip whose bundled wheels
    # (cp313/cp314) can be hosted by any python a user can currently obtain —
    # the "Latest" v0.0.36 (2023) ships cp310-only wheels, and the nightly
    # names float. A GitHub release asset is mutable in place, so the pin
    # makes silent replacement fail loudly (nec2's rule; upstream rather than
    # self-hosted, hence no source-offer duty — thliebig distributes, we
    # point).
    #
    # `py_env` is what makes the install honest: the binary alone is a
    # "found" solver that cannot run (the pipeline drives the PYTHON module,
    # not the exe). The completion builds <target>\venv from a system Python
    # matching the wheel tags, installs the zip's own wheels + numpy + h5py,
    # writes the DLL-path .pth (the wheels do NOT bundle their DLLs and
    # Python >= 3.8 ignores PATH for extension-module deps — measured, see
    # WINDOWS_HINTS), and proves the import before declaring success. The
    # matching-python probe runs BEFORE the download so a box with only
    # FreeCAD's bundled 3.11 gets told what to install instead of a broken
    # tree.
    "openems": {
        "estimate": "3-10 min (a ~50 MB download + a local Python venv; "
                    "no compile)",
        "url": "https://github.com/thliebig/openEMS-Project/releases/"
               "download/v0.37.0-rc1/openEMS_x64_v0.37.0-rc1_msvc.zip",
        "proof": "openEMS.exe",
        # Hashed from the live asset 2026-08-24 (50,137,868 bytes; contents
        # verified: exe + DLLs + python/ wheels cp313+cp314 + Tutorials).
        "sha256": "7ed0e3a271b4d1d0446cafcdaf1cb2a8e77fbf05f970e37faf620364f6556a4c",
        "py_env": {
            "wheels_dir": "python",
            "py_tags": ("3.13", "3.14"),
            "pip_extra": ("numpy", "h5py"),
        },
    },
    # The one SELF-HOSTED entry, and the only one that needs justifying: every
    # other plan points at the publisher's own distribution point, because the
    # button rule is "official prebuilt binaries only". NOBODY publishes a
    # Windows build of any NEC engine — checked upstream for nec2c, necpp,
    # opennec and xnec2c — so Windows had no NEC engine at all short of WSL2,
    # while nec2++ itself runs natively and correctly there. So we build and
    # publish it ourselves, from UNMODIFIED upstream source, as a release asset
    # on the public EMStudioFree repo:
    #
    #   https://github.com/king-aj3/EMStudioFree/releases/tag/nec2pp-2.3.4-win64
    #
    # necpp is GPL-2, so that same release carries the complete corresponding
    # source (`nec2pp-source-46f7fbd.zip`, a verbatim git archive of the exact
    # commit, plus BUILD-WINDOWS.txt) — that is the section 3 offer, and it must
    # stay published for as long as this URL is live. Bump BOTH together.
    #
    # The URL is version-pinned rather than a floating "current build" name,
    # unlike gmsh: we control this one, so a rebuild gets a new tag and an
    # explicit edit here, which is auditable instead of silently shifting under
    # users. (Elmer's, an upstream URL, is pinned by name AND hash since
    # 2026-10-07.)
    #
    # NO runtime_dlls: that key exists to COMPLETE a deficient upstream zip from
    # MSYS2 (CSC's Elmer zips shipped none when it was written; the pinned one
    # ships all five). Ours ships its own complete set and was
    # clean-room verified with PATH stripped to C:\Windows, so there is nothing
    # to complete — and libnecpp.dll has no MSYS2 package anyway, so a fallback
    # attempt could only fail confusingly.
    #
    # The zip carries FIVE files that must travel together. nec2++.exe imports
    # libnecpp.dll (necpp's OWN shared library, easy to miss — the DLL list in
    # WINDOWS_HINTS omitted it until 2026-08-04) plus libstdc++-6 and
    # libgcc_s_seh-1, which pull in libwinpthread-1 transitively. Measured as a
    # full import closure with `objdump -p`, then negative-controlled: delete
    # libnecpp.dll and the run exits -1073741515 (0xC0000135) writing nothing
    # at all — no message, no output file.
    "nec2": {
        "estimate": "1-2 min (a ~1.5 MB download; no compile)",
        "url": "https://github.com/king-aj3/EMStudioFree/releases/download/"
               "nec2pp-2.3.4-win64/nec2pp-win64.zip",
        "proof": "nec2++.exe",
        # The GPL-2 section 3 offer. This is not documentation — the smoke gate
        # REQUIRES it for any self-hosted plan and requires it to sit in the
        # same release folder as the binary, so a rebuild published under a new
        # tag must bring a source zip with it. What smoke cannot prove is that
        # the zip is the binary's ACTUAL source: its provenance table
        # (`_NEC2PP_BUILDS`) ties each published build, by zip sha256, to a
        # commit someone recorded, and a row that copies the old commit passes.
        "source_offer": "https://github.com/king-aj3/EMStudioFree/releases/"
                        "download/nec2pp-2.3.4-win64/nec2pp-source-46f7fbd.zip",
        # We publish this asset, and a GitHub release asset is mutable in
        # place — the pin makes silent replacement fail loudly on the user's
        # machine instead of executing. Hashed from the LIVE asset
        # 2026-08-19 (1,529,511 bytes, contents verified: exe + 4 DLLs +
        # COPYING + README). The smoke gate REQUIRES a pin on every
        # self-hosted plan; a rebuild gets a new tag AND a new hash, edited
        # together here.
        "sha256": "2e7af13f5f3552150ba2a1ccdaf6437225c723c44bef0220888cb22c5f68c48c",
    },
    # FastHenry: an EMStudio-built CLI (upstream ediloren/FastHenry2 `master`
    # at 363e43e + our LLP64/compiler patches, tools/build_fasthenry_dist.py).
    # SELF-HOSTED, so the licence obligations are ours: the 2003 M.I.T.
    # re-release (use/copy/modify/sell/distribute for any purpose; notice must
    # travel) — confirmed accurate by M.I.T.'s Technology Licensing Office on
    # 2026-09-15, on Prof. White's word — plus FastFieldSolvers' own
    # modifications under LGPL per their General Manager (2026-08-13). Both
    # zips carry both licence texts. Record: docs/launch/
    # fasthenry-2003-licence-resolution.md. This entry sat STAGED (outside
    # this table) from 2026-08-19 until that confirmation arrived.
    "fasthenry": {
        "estimate": "under 1 min (a ~0.24 MB download; no compile, no toolchain)",
        "url": "https://github.com/king-aj3/EMStudioFree/releases/download/"
               "fasthenry-3.0.1-win64/fasthenry-win64.zip",
        # detection probes <root>/fasthenry/bin — a flat zip would install
        # somewhere detection never looks
        "proof": os.path.join("bin", "fasthenry.exe"),
        # LGPL corresponding source + the 2003 notice discipline: the exact
        # patched tree the binary was compiled from, same release tag (the
        # smoke gate enforces tag equality).
        "source_offer": "https://github.com/king-aj3/EMStudioFree/releases/"
                        "download/fasthenry-3.0.1-win64/"
                        "fasthenry-source-363e43e.zip",
        # Hashed from the LIVE asset (published 2026-08-19, re-verified
        # 2026-09-16: 240,723 bytes). We publish this asset and a GitHub
        # release asset is mutable in place — the pin makes a silent
        # replacement fail loudly on the user's machine instead of executing.
        "sha256": "a3a393a897ba762f16aa11b38f91f1bcb77354b5a2f5c31bdb404f8073e6e917",
    },
}

#: Host we publish our own solver builds from. A plan whose URL points here is
#: SELF-HOSTED: we are the distributor, so the licence obligations are ours and
#: the smoke gate enforces the source offer.
SELF_HOSTED_PREFIX = "https://github.com/king-aj3/EMStudioFree/releases/"


def is_self_hosted(plan):
    """True when WE publish this backend's Windows binary rather than upstream."""
    return plan.get("url", "").startswith(SELF_HOSTED_PREFIX)


def _release_tag(url):
    """The release tag inside a GitHub release-download URL, or ''."""
    marker = "/releases/download/"
    if marker not in url:
        return ""
    return url.split(marker, 1)[1].split("/", 1)[0]


def win_install_plan(key):
    """The guided Windows install for a backend, or None (always None off nt)."""
    if os.name != "nt":
        return None
    return WIN_INSTALL_PLANS.get(key)


def _file_sha256(path):
    """Hex sha256 of a file, chunked so a 200 MB zip does not load whole."""
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


_MSYS2_MINGW64 = "https://mirror.msys2.org/mingw/mingw64/"


def _zstd_tar():
    """Windows' built-in bsdtar IF it can read zstd, else None.

    MSYS2 packages are .pkg.tar.zst. libarchive gained zstd recently, so a
    Windows 10-era tar.exe cannot read them — capability is PROBED, never
    assumed, and the caller degrades to an honest error.
    """
    tar = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                       "System32", "tar.exe")
    if not os.path.isfile(tar):
        return None
    try:
        out = subprocess.run([tar, "--version"], capture_output=True,
                             text=True, timeout=15,
                             creationflags=procutil.CREATE_NO_WINDOW)
    except Exception:
        return None
    return tar if "libzstd" in (out.stdout or "") else None


def _install_msys2_dlls(bin_dir, pkgs, dlls, say):
    """Copy MinGW runtime DLLs from MSYS2's official repo into ``bin_dir``.

    The package index (mingw64.db, a stable name) resolves current package
    filenames, so nothing here goes stale with MSYS2 releases. Extraction is
    Windows' own tar.exe — no shell scripts, no execution of anything
    downloaded, no admin rights.
    """
    import re as _re
    import tempfile

    from emstudio.solvers.base import SolverError

    tar = _zstd_tar()
    if tar is None:
        raise SolverError(
            "this install needs MinGW runtime DLLs ({0}) and this Windows' "
            "tar.exe cannot read zstd — run the official installer instead "
            "(see Details).".format(", ".join(dlls)))

    tmp = tempfile.mkdtemp(dir=win_install_root())
    try:
        db = os.path.join(tmp, "mingw64.db")
        _download_archive(_MSYS2_MINGW64 + "mingw64.db", db, say)
        listing = subprocess.run([tar, "-tf", db], capture_output=True,
                                 text=True, timeout=120,
                                 creationflags=procutil.CREATE_NO_WINDOW)
        if listing.returncode != 0:
            raise SolverError("cannot read the MSYS2 package index: "
                              + (listing.stderr or "")[:200])
        wanted = {}
        for line in listing.stdout.splitlines():
            top = line.strip("/").split("/")[0]
            for p in pkgs:
                # dir is <pkg>-<version>-<rel>; requiring a digit after the
                # hyphen stops gcc-libs from matching gcc-libs-multilib etc.
                rest = top[len(p) + 1:] if top.startswith(p + "-") else ""
                if rest[:1].isdigit():
                    wanted[p] = top
        missing_pkgs = [p for p in pkgs if p not in wanted]
        if missing_pkgs:
            raise SolverError(
                "the MSYS2 index lacks {0}".format(", ".join(missing_pkgs)))

        for p in pkgs:
            desc = subprocess.run([tar, "-xOf", db, wanted[p] + "/desc"],
                                  capture_output=True, text=True, timeout=60,
                                  creationflags=procutil.CREATE_NO_WINDOW)
            m = _re.search(r"%FILENAME%\s*\n(\S+)", desc.stdout or "")
            fname = m.group(1) if m else wanted[p] + "-any.pkg.tar.zst"
            arch = os.path.join(tmp, fname)
            say("fetching runtime package " + fname)
            _download_archive(_MSYS2_MINGW64 + fname, arch, say)
            ex = subprocess.run([tar, "-xf", arch, "-C", tmp],
                                capture_output=True, text=True, timeout=300,
                                creationflags=procutil.CREATE_NO_WINDOW)
            if ex.returncode != 0:
                raise SolverError("cannot extract {0}: {1}".format(
                    fname, (ex.stderr or "")[:200]))
        # Copy EVERY DLL the runtime packages ship, not just the declared
        # list — cherry-picking invited whack-a-mole (libopenblas turned out
        # to want libgomp-1, found via the import closure). The declared
        # list is the post-condition below.
        src_bin = os.path.join(tmp, "mingw64", "bin")
        for f in sorted(os.listdir(src_bin) if os.path.isdir(src_bin) else ()):
            if f.lower().endswith(".dll"):
                shutil.copy2(os.path.join(src_bin, f),
                             os.path.join(bin_dir, f))
                say("  + " + f)
        remaining = [d for d in dlls
                     if not os.path.isfile(os.path.join(bin_dir, d))]
        if remaining:
            raise SolverError("runtime DLLs not found in the MSYS2 packages: "
                              + ", ".join(sorted(remaining)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _download_archive(url, dest, say):
    """Download ``url`` to the file path ``dest``, streaming progress via say().

    urllib first (works everywhere TLS is honest, and carries the smoke gate's
    file:// fixture). Corporate networks that intercept TLS re-sign traffic
    with a private CA whose INTERMEDIATE OpenSSL cannot chase, so urllib dies
    with CERTIFICATE_VERIFY_FAILED even though the CA is in the Windows store
    — measured on the work-network box this feature was built for (2026-08-04;
    git on the same box works because Windows git speaks schannel). Fallback:
    Windows' built-in curl.exe, whose schannel backend trusts the Windows
    certificate store and chases intermediates. TLS verification is NEVER
    disabled — a failure past both routes is reported, not worked around.
    """
    import ssl
    import urllib.error
    import urllib.request

    from emstudio.solvers.base import SolverError

    try:
        with urllib.request.urlopen(url, timeout=60) as resp, \
                open(dest, "wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            done, next_mark = 0, 16 << 20
            while True:
                chunk = resp.read(512 << 10)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if done >= next_mark:
                    say("  {0} MB{1}".format(
                        done >> 20,
                        " / ~{0} MB".format(total >> 20) if total else ""))
                    next_mark += 16 << 20
        return
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        if not isinstance(reason, ssl.SSLCertVerificationError):
            raise SolverError("download failed: {0}".format(exc))
        say("  TLS verification failed (corporate proxy interception?) — "
            "retrying through Windows curl/schannel...")

    curl = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                        "System32", "curl.exe")
    if not os.path.isfile(curl):
        raise SolverError(
            "the network intercepts TLS and curl.exe is unavailable — "
            "download {0} manually and extract it under {1}".format(
                url, win_install_root()))
    say("  (curl shows no progress until it finishes)")
    job = subprocess.run(
        [curl, "-fsSL", "--connect-timeout", "30", "--retry", "2",
         "-o", dest, url],
        capture_output=True, text=True, timeout=1800,
        creationflags=procutil.CREATE_NO_WINDOW)
    if job.returncode != 0:
        raise SolverError("curl download failed (exit {0}): {1}".format(
            job.returncode, (job.stderr or "").strip()[:300]))
    say("  downloaded via curl ({0} MB)".format(os.path.getsize(dest) >> 20))


def _find_wheel_python(tags):
    """A system python whose X.Y matches one of ``tags``, or None.

    Probes the py launcher per tag first (the deterministic route), then a
    bare ``python`` (PATH may hold one the launcher does not list). Returns
    (exe_path, tag). The probe prints version and executable on separate
    lines because a path with spaces would shred a split-on-whitespace.
    """
    probe = ("-c", "import sys;"
                   "print('%d.%d' % sys.version_info[:2]);"
                   "print(sys.executable)")
    candidates = [("py", "-" + t) for t in tags] + [("python",)]
    for cmd in candidates:
        try:
            job = subprocess.run(
                cmd + probe, capture_output=True, text=True, timeout=30,
                creationflags=procutil.CREATE_NO_WINDOW)
        except (OSError, subprocess.SubprocessError):
            continue
        lines = (job.stdout or "").strip().splitlines()
        if job.returncode == 0 and len(lines) >= 2 and lines[0] in tags:
            return lines[1].strip(), lines[0]
    return None


def _complete_openems_py_env(target, env, say):
    """Build the venv the openEMS python pipeline needs, from the zip's wheels.

    The binary alone is a "found" solver that cannot run — EMStudio drives
    openEMS through its python module, and the upstream zip ships that module
    as cp-tagged WHEELS with no interpreter and no bundled DLLs (both
    measured 2026-08-24). Steps, each of which raises rather than leaving a
    half-state detection would trust:

    1. venv at <target>/venv — exactly where ``find_openems_python`` probes.
    2. pip install the zip's own wheels for the matched tag + numpy + h5py.
    3. write a .pth that ``os.add_dll_directory``s the install root: the
       wheels' extension modules import DLLs that live beside openEMS.exe,
       and Python >= 3.8 will not find them via PATH. The .pth heals every
       entry into the venv (REPL and tutorials included), not just decks —
       decks additionally carry their own nt-guarded add_dll_directory for
       hand venvs that never ran this installer.
    4. prove ``import CSXCAD, openEMS`` in that venv before reporting success.
    """
    from emstudio.solvers.base import SolverError

    found = _find_wheel_python(env["py_tags"])
    if found is None:
        raise SolverError(
            "no system Python matching the bundled wheels (need one of: {0}). "
            "Install Python {1} from https://www.python.org/downloads/ and "
            "retry — {2} cannot host these wheels."
            .format(", ".join(env["py_tags"]), env["py_tags"][0],
                    _own_interpreter_words()))
    py, tag = found
    cp = "cp" + tag.replace(".", "")
    wheel_dir = os.path.join(target, env["wheels_dir"])
    wheels = sorted(
        os.path.join(wheel_dir, n) for n in os.listdir(wheel_dir)
        if n.endswith(".whl") and ("-%s-" % cp) in n)
    if not wheels:
        raise SolverError(
            "the archive's {0}/ folder holds no {1} wheels — upstream layout "
            "changed; report this".format(env["wheels_dir"], cp))

    venv_dir = os.path.join(target, "venv")
    say("building the python environment (venv, Python {0})...".format(tag))
    steps = (
        ([py, "-m", "venv", "--clear", venv_dir], "venv creation"),
        ([os.path.join(venv_dir, "Scripts", "python.exe"), "-m", "pip",
          "install", "--quiet"] + wheels + list(env.get("pip_extra", ())),
         "wheel install"),
    )
    for cmd, what in steps:
        job = subprocess.run(cmd, capture_output=True, text=True,
                             timeout=1800,
                             creationflags=procutil.CREATE_NO_WINDOW)
        if job.returncode != 0:
            raise SolverError("{0} failed (exit {1}): {2}".format(
                what, job.returncode, (job.stderr or "").strip()[:300]))

    pth = os.path.join(venv_dir, "Lib", "site-packages", "openems_dlls.pth")
    with open(pth, "w", encoding="ascii") as fh:
        fh.write(_openems_pth_line(target) + "\n")

    say("verifying the python modules import...")
    job = subprocess.run(
        [os.path.join(venv_dir, "Scripts", "python.exe"), "-c",
         "import CSXCAD, openEMS"],
        capture_output=True, text=True, timeout=120,
        creationflags=procutil.CREATE_NO_WINDOW)
    if job.returncode != 0:
        raise SolverError(
            "the installed python modules do not import: {0}".format(
                (job.stderr or "").strip()[:300]))
    say("python environment ready (venv beside the binary)")


def _openems_pth_line(target):
    """The one executable .pth line that heals the wheels' DLL closure.

    A .pth line starting with ``import`` is executed by site.py at interpreter
    start — the classic mechanism, used here because it fixes EVERY entry into
    the venv, not just our decks. Kept as its own function so the smoke test
    can check the exact content without running an installer.
    """
    return "import os; os.add_dll_directory(r'{0}')".format(target)


def run_win_install(key, line_callback=None, _plan=None):
    """Download + extract a backend's official Windows build. Returns SolverInfo.

    Stdlib + Windows built-ins only: no shell scripts, no installer, no admin
    rights. The archive is extracted into a temp dir and moved into place only
    after the proof executable is found, so an interrupted download can never
    leave a half-install that probing would trust. ``_plan`` exists for the
    smoke gate, which feeds a file:// URL — everything downstream of the URL
    is exactly the shipping path.
    """
    import tempfile
    import zipfile as _zipfile

    from emstudio.solvers.base import SolverError

    def say(line):
        if line_callback:
            line_callback(line)

    plan = _plan if _plan is not None else win_install_plan(key)
    if plan is None:
        raise SolverError(
            "no guided Windows install for '{0}' on this platform".format(key))

    # Plans with a python completion refuse BEFORE the download when no
    # wheel-compatible interpreter exists: failing after 50 MB would leave a
    # binary that detection reports "found" while the pipeline cannot run —
    # the exact worse-than-honesty state that kept openEMS out of this table
    # until 2026-08-24.
    if plan.get("py_env") and _find_wheel_python(
            plan["py_env"]["py_tags"]) is None:
        raise SolverError(
            "openEMS's bundled python wheels need a system Python matching "
            "one of: {0}. Install one from "
            "https://www.python.org/downloads/ and retry — nothing was "
            "downloaded.".format(", ".join(plan["py_env"]["py_tags"])))

    root = win_install_root()
    target = os.path.join(root, key)
    os.makedirs(root, exist_ok=True)

    say("downloading " + plan["url"])
    fd, tmp_zip = tempfile.mkstemp(suffix=".zip", dir=root)
    os.close(fd)
    tmp_dir = None
    try:
        _download_archive(plan["url"], tmp_zip, say)
        # Verify BEFORE extraction, not after: extraction is the first step
        # that feeds attacker-controllable bytes to code, and a GitHub release
        # asset (the self-hosted plans) is mutable in place — a pinned hash is
        # what makes "the zip we verified is the zip users get" checkable.
        # Optional per plan: gmsh points at an upstream rolling URL whose
        # content legitimately shifts, so pinning it would break every
        # refresh. Elmer's snapshot name is dated, so it IS pinned
        # (2026-10-07): if CSC ever refilled it, this check would refuse the
        # new bytes instead of installing them unverified.
        want = plan.get("sha256", "")
        if want:
            say("verifying sha256...")
            got = _file_sha256(tmp_zip)
            if got.lower() != want.lower():
                raise SolverError(
                    "download hash mismatch for {0}: expected {1}, got {2} — "
                    "refusing to install; the published asset changed or the "
                    "download was tampered with".format(key, want, got))
        say("extracting...")
        tmp_dir = tempfile.mkdtemp(dir=root)
        try:
            with _zipfile.ZipFile(tmp_zip) as zf:
                zf.extractall(tmp_dir)
        except _zipfile.BadZipFile as exc:
            raise SolverError("corrupt download: {0}".format(exc))
    finally:
        try:
            os.unlink(tmp_zip)
        except OSError:
            pass

    # The zip may or may not carry a top-level folder — find the tree that
    # actually contains the proof executable rather than assuming a layout.
    tree = None
    for dirpath, _dirs, _files in os.walk(tmp_dir):
        if os.path.isfile(os.path.join(dirpath, plan["proof"])):
            tree = dirpath
            break
    if tree is None:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise SolverError(
            "archive did not contain {0} — upstream layout changed; "
            "report this".format(plan["proof"]))

    if os.path.isdir(target):
        say("replacing the previous install...")
        shutil.rmtree(target)
    shutil.move(tree, target)
    shutil.rmtree(tmp_dir, ignore_errors=True)
    say("installed to " + target)

    dlls = plan.get("runtime_dlls")
    if dlls:
        bin_dir = os.path.dirname(os.path.join(target, plan["proof"]))
        need = tuple(d for d in dlls
                     if not os.path.isfile(os.path.join(bin_dir, d)))
        if need:
            say("completing the tree with MinGW runtime DLLs "
                "(the upstream zip ships none)...")
            _install_msys2_dlls(bin_dir, plan["runtime_pkgs"], need, say)

    if plan.get("py_env"):
        _complete_openems_py_env(target, plan["py_env"], say)

    info = find_backend(key)
    if not info.found:
        raise SolverError(
            "installed to {0} but detection cannot see it — report this".format(target))
    say("detected: {0}{1}".format(
        info.path, (" — " + info.version) if info.version else ""))
    return info


# --- guided source build on NATIVE WINDOWS -----------------------------------
# The Linux/macOS Build button runs a bash recipe; there is no bash here, so
# this path does the whole thing in Python. It exists for FastHenry alone,
# because FastHenry is the one backend with no usable Windows binary at all —
# see the FASTHENRY_WIN_* block for why the vendor's own executable cannot be
# driven, and for each of the four things the POSIX recipe gets wrong here.

#: Where a mingw toolchain plausibly lives, most specific first. The OpenFOAM
#: guided install brings an MSYS2 with `pacman` but NO compiler in it, so a box
#: that has OpenFOAM may still need `pacman -S mingw-w64-ucrt-x86_64-gcc
#: mingw-w64-ucrt-x86_64-make` first. That is the user's call, not ours: we
#: detect and explain, we never bootstrap a toolchain behind their back.
def _win_toolchain_dirs():
    if os.name != "nt":
        return ()
    of_root = os.path.join(win_install_root(), "openfoam", "msys64")
    return tuple(os.path.join(of_root, sub, "bin")
                 for sub in ("ucrt64", "mingw64", "clang64"))


def win_build_toolchain():
    """``(cc, make)`` absolute paths for a native Windows source build.

    Either may be ``None``. `make` is accepted under its mingw name
    ``mingw32-make.exe`` as well — the packages install only that spelling.
    """
    cc = make = None
    for d in _win_toolchain_dirs() + (None,):
        for name in ("gcc.exe", "cc.exe"):
            cand = os.path.join(d, name) if d else shutil.which(name[:-4])
            if cand and os.path.isfile(cand) and cc is None:
                cc = cand
        for name in ("mingw32-make.exe", "make.exe"):
            cand = os.path.join(d, name) if d else shutil.which(name[:-4])
            if cand and os.path.isfile(cand) and make is None:
                make = cand
    return cc, make


#: Guided source builds available on native Windows.
WIN_SOURCE_BUILDS = {
    "fasthenry": {
        "estimate": "~2 min (small C build; ~1.3 MB of source downloaded)",
        "proof": "fasthenry.exe",
        "url": FASTHENRY_WIN_SRC_URL,
    },
}


def win_source_build_plan(key):
    """The native-Windows source-build recipe for a backend, or None.

    None off Windows, for a backend with no recipe, or when no compiler can be
    found — an offered button that cannot possibly work is worse than none.
    """
    if os.name != "nt":
        return None
    plan = WIN_SOURCE_BUILDS.get(key)
    if plan is None:
        return None
    cc, make = win_build_toolchain()
    if not cc or not make:
        return None
    return plan


def win_build_toolchain_note():
    """Why the Windows source build is unavailable, or '' when it is available."""
    if os.name != "nt":
        return ""
    cc, make = win_build_toolchain()
    if cc and make:
        return ""
    missing = ", ".join(n for n, v in (("a C compiler", cc), ("make", make))
                        if not v)
    return ("Building FastHenry here needs {0}. EMStudio does not install a "
            "toolchain for you. If you already have EMStudio's OpenFOAM, its "
            "MSYS2 ships pacman but no compiler — add one with: pacman -S "
            "mingw-w64-ucrt-x86_64-gcc mingw-w64-ucrt-x86_64-make".format(missing))


#: The Makefile line the shim object is appended to. NONUNIOBJS appears in BOTH
#: the prerequisite list and the link line, so adding it there gets the object
#: built and linked without touching CFLAGS (reused on every compile).
FASTHENRY_WIN_MAKE_ANCHOR = "NONUNIOBJS = find_nonuni_path.o read_tree.o contact.o"


def prepare_fasthenry_win_source(src, say=None):
    """Apply every Windows source change in ``src``. Idempotent.

    Separated from the build so it is testable without a network fetch or a
    compiler — the anchor discipline below is the part worth gating.

    ⚠ Every anchor must match EXACTLY ONCE. Upstream moving one of these lines
    must STOP the build loudly, never silently patch something that merely
    looks similar: a wrong patch here produces a binary that compiles and is
    subtly wrong, which is far worse than a failed build.
    """
    # Imported here, not at module scope, like every other user of it in this
    # file — emstudio.solvers.base imports back into setup.
    from emstudio.solvers.base import SolverError

    say = say or (lambda _line: None)
    for rel, old, new, why in FASTHENRY_WIN_PATCHES:
        path = os.path.join(src, rel)
        try:
            with open(path, "r", encoding="latin-1") as fh:
                text = fh.read()
        except OSError as exc:
            raise SolverError("cannot read {0}: {1}".format(rel, exc))
        if new in text:
            continue                          # already patched
        n = text.count(old)
        if n != 1:
            raise SolverError(
                "{0}: expected exactly one '{1}', found {2} — upstream "
                "changed; the Windows patch needs review".format(rel, old, n))
        with open(path, "w", encoding="latin-1") as fh:
            fh.write(text.replace(old, new))
        say("patched {0} ({1})".format(rel, why))

    with open(os.path.join(src, "win_compat.c"), "w",
              encoding="ascii", newline="\n") as fh:
        fh.write(FASTHENRY_WIN_SHIM_C)
    say("wrote win_compat.c (sbrk/gethostname shims)")

    mk = os.path.join(src, "Makefile")
    try:
        with open(mk, "r", encoding="latin-1") as fh:
            mtext = fh.read()
    except OSError as exc:
        raise SolverError("cannot read Makefile: {0}".format(exc))
    if "win_compat.o" not in mtext:
        if mtext.count(FASTHENRY_WIN_MAKE_ANCHOR) != 1:
            raise SolverError(
                "Makefile: NONUNIOBJS line not found as expected — upstream "
                "changed; the Windows patch needs review")
        with open(mk, "w", encoding="latin-1") as fh:
            fh.write(mtext.replace(FASTHENRY_WIN_MAKE_ANCHOR,
                                   FASTHENRY_WIN_MAKE_ANCHOR + " win_compat.o"))
        say("patched Makefile to link win_compat.o")


def run_fasthenry_win_build(line_callback=None, src_zip=None):
    """Build FastHenry from source on native Windows. Returns its SolverInfo.

    Every step is the one MEASURED to work on 2026-08-13; see FASTHENRY_WIN_*
    for why each exists. Raises SolverError with a usable message rather than
    leaving a half-built tree.

    ``src_zip``: path to an already-downloaded source archive. Exists for
    tools/build_fasthenry_dist.py, which must compile the SAME bytes it
    archives as corresponding source — the upstream URL is a moving branch
    ref, so two independent downloads can straddle an upstream push and the
    provenance claim would be silently false. The user-facing Build… button
    passes nothing and downloads as before.
    """
    import tempfile
    import zipfile as _zipfile

    from emstudio.solvers.base import SolverError

    say = line_callback or (lambda _line: None)
    if os.name != "nt":
        raise SolverError("the Windows source build is native-Windows only")

    cc, make = win_build_toolchain()
    if not cc or not make:
        raise SolverError(win_build_toolchain_note())
    say("compiler: " + cc)
    say("make    : " + make)

    root = win_install_root()
    os.makedirs(root, exist_ok=True)
    tmp_dir = tempfile.mkdtemp(dir=root, prefix="fhbuild_")
    try:
        zip_path = os.path.join(tmp_dir, "src.zip")
        if src_zip:
            say("using provided source archive " + src_zip)
            shutil.copy2(src_zip, zip_path)
        else:
            say("downloading " + FASTHENRY_WIN_SRC_URL)
            _download_archive(FASTHENRY_WIN_SRC_URL, zip_path, say)
        say("extracting...")
        try:
            with _zipfile.ZipFile(zip_path) as zf:
                zf.extractall(tmp_dir)
        except _zipfile.BadZipFile as exc:
            raise SolverError("corrupt source download: {0}".format(exc))

        # Locate by a FILE THAT MUST BE THERE, not by an assumed folder name:
        # the archive's top-level directory carries the branch name.
        src = None
        for dirpath, _dirs, files in os.walk(tmp_dir):
            if "induct.c" in files and "Makefile" in files:
                src = dirpath
                break
        if src is None:
            raise SolverError(
                "source archive has no fasthenry/induct.c — upstream layout "
                "changed; report this")
        say("source: " + src)

        prepare_fasthenry_win_source(src, say)

        # The Makefile recurses with a bare `cd sparse; make`; mingw installs
        # only mingw32-make.exe, so the sub-make dies AFTER everything compiled.
        shim_dir = os.path.join(tmp_dir, "makeshim")
        os.makedirs(shim_dir, exist_ok=True)
        shutil.copy2(make, os.path.join(shim_dir, "make.exe"))

        env = dict(os.environ)
        env["PATH"] = os.pathsep.join(
            [shim_dir, os.path.dirname(cc), os.path.dirname(make),
             env.get("PATH", "")])
        os.makedirs(os.path.join(os.path.dirname(os.path.dirname(src)), "bin"),
                    exist_ok=True)      # the Makefile's `mv` target

        say("building (CFLAGS: {0})...".format(FASTHENRY_WIN_CFLAGS))
        proc = subprocess.run(
            [make, "fasthenry", "CC=" + cc, "CFLAGS=" + FASTHENRY_WIN_CFLAGS],
            cwd=src, env=env, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=1800,
            # Without this the compile flashes a console window per spawn under
            # the FreeCAD GUI — a smoke invariant, not a preference.
            creationflags=procutil.CREATE_NO_WINDOW)
        for line in (proc.stdout + proc.stderr).splitlines():
            if line.strip():
                say(line)

        built = None
        for dirpath, _dirs, files in os.walk(tmp_dir):
            for f in files:
                if f.lower() == "fasthenry.exe":
                    built = os.path.join(dirpath, f)
                    break
            if built:
                break
        # Trust the OUTPUT FILE over the exit code: make's `mv` step can report
        # oddly on Windows while having produced a perfectly good binary.
        if built is None:
            raise SolverError(
                "build produced no fasthenry.exe (make exit {0}); the last "
                "lines above say why".format(proc.returncode))

        target_dir = os.path.join(root, "fasthenry", "bin")
        os.makedirs(target_dir, exist_ok=True)
        target = os.path.join(target_dir, "fasthenry.exe")
        shutil.copy2(built, target)
        say("installed to " + target)
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    info = find_backend("fasthenry")
    if not info.found:
        raise SolverError(
            "built and installed to {0} but detection cannot see it — "
            "report this".format(target))
    say("detected: {0}{1}".format(
        info.path, (" — " + info.version) if info.version else ""))
    return info


def install_report_text():
    """Human-readable installation report (Detect Solvers, docs, CLI).

    Platform-aware: on Windows the apt line is replaced by per-backend Windows
    guidance (native installers where they exist, WSL2 pointers where they don't).
    """
    plan = install_plan()
    if os.name == "nt":
        lines = ["EMStudio solver installation report (Windows)", ""]
        for info in plan["found"]:
            ver = (" — " + info.version) if info.version else ""
            lines.append("  [OK]      {0}: {1}{2}".format(info.backend.label, info.path, ver))
        for m in plan["missing"]:
            b = m["info"].backend
            lines.append("  [MISSING] {0}".format(b.label))
        note = openfoam_status_note()
        if note:
            lines += ["", "  note: " + note]
        lines += ["", "Windows install guidance:"]
        for m in plan["missing"]:
            b = m["info"].backend
            lines.append("  {0}: {1}".format(
                b.label, WINDOWS_HINTS.get(b.key, b.homepage or "see documentation")))
        advice = wsl2_clause("For the complete 6-backend experience on Windows, ")
        if advice:
            lines += ["", advice + " — every Linux recipe then applies unchanged."]
        return "\n".join(lines)

    if _is_mac():
        lines = ["EMStudio solver installation report (macOS)", ""]
        for info in plan["found"]:
            ver = (" — " + info.version) if info.version else ""
            lines.append("  [OK]      {0}: {1}{2}".format(
                info.backend.label, info.path, ver))
        for m in plan["missing"]:
            lines.append("  [MISSING] {0}".format(m["info"].backend.label))
        note = openfoam_status_note()
        if note:
            lines += ["", "  note: " + note]
        if plan["brew_line"]:
            lines += ["", "Homebrew packages (one command):", "  " + plan["brew_line"]]
        lines += ["", "Per-backend guidance:"]
        for m in plan["missing"]:
            b = m["info"].backend
            lines.append("  {0}: {1}".format(
                b.label, MACOS_HINTS.get(b.key, b.homepage or "see documentation")))
        lines += ["", "A compiler is required for the source builds: "
                      "xcode-select --install", ""]
        lines += ["Homebrew itself: https://brew.sh — Apple Silicon installs under "
                  "/opt/homebrew, Intel under /usr/local; make sure that bin "
                  "directory is on PATH before {0} starts.".format(_legal.host())]
        return "\n".join(lines)

    lines = ["EMStudio solver installation report", ""]
    for info in plan["found"]:
        ver = (" — " + info.version) if info.version else ""
        lines.append("  [OK]      {0}: {1}{2}".format(info.backend.label, info.path, ver))
    for m in plan["missing"]:
        b = m["info"].backend
        lines.append("  [MISSING] {0}".format(b.label))
    note = openfoam_status_note()
    if note:
        lines += ["", "  note: " + note]
    if plan["apt_line"]:
        lines += ["", "One command covers all missing packages/prerequisites:",
                  "  " + plan["apt_line"]]
    for m in plan["missing"]:
        b = m["info"].backend
        lines += ["", "Then for {0}:".format(b.label),
                  "  " + m["steps"].replace("\n", "\n  ")]
        for p in m["missing_prereqs"]:
            note = (" — " + p.why) if p.why else ""
            mgr, pkg = ("brew", p.brew) if _is_mac() else ("apt", p.apt)
            lines.append("  requires first: {0}{1}{2}".format(
                p.name, (" ({0}: {1})".format(mgr, pkg)) if pkg else "", note))
        for p in m["advisories"]:
            lines.append("  note: {0}".format(p.why))
    return "\n".join(lines)


def install_hint(backend):
    """Return a human-readable install suggestion for a missing backend.

    Platform-segregated: on Windows this returns ONLY the Windows guidance
    (native installer / WSL2), on macOS ONLY the Homebrew/source recipe, and on
    Linux ONLY the apt/pip/source-build recipe. Callers never mix the two.
    """
    if os.name == "nt":
        win = WINDOWS_HINTS.get(backend.key)
        if win:
            return win
        return "Docs:  " + backend.homepage if backend.homepage else \
            "See the backend's documentation to install it."
    if _is_mac():
        parts = []
        if backend.brew_package:
            parts.append("Homebrew:  brew install " + backend.brew_package)
        mac = MACOS_HINTS.get(backend.key)
        if mac:
            parts.append(mac)
        if backend.pip_package:
            parts.append("pip:  pip install " + backend.pip_package)
        if backend.homepage:
            parts.append("Docs:  " + backend.homepage)
        return "\n".join(parts) if parts else \
            "See the backend's documentation to install it."
    parts = []
    if backend.apt_package:
        parts.append("Debian/Ubuntu/Mint:  sudo apt install " + backend.apt_package)
    if backend.pip_package:
        parts.append("pip:  pip install " + backend.pip_package)
    if backend.manual_hint:
        parts.append(backend.manual_hint)
    if backend.homepage:
        parts.append("Docs:  " + backend.homepage)
    return "\n".join(parts) if parts else "See the backend's documentation to install it."


# --- guided source builds ----------------------------------------------------
# Machine-runnable, NO-SUDO build recipes for the source-built backends — the
# exact commands that produced the working installs on the reference machine
# (2026-07-05): openEMS at ~/opt/openEMS (+ sibling PEP-668 venv), FastHenry at
# ~/opt/FastHenry2/bin (the -fcommon build), Palace superbuild ~/opt/palace-src
# -> ~/opt/palace. Steps are idempotent (`test -d || git clone`) so a wizard
# retry resumes instead of failing on an existing clone.

_HOME = os.path.expanduser("~")

#: openEMS's Mac build keeps TinyXML v1 here until it is compiled.
_TINYXML_URL = ("https://downloads.sourceforge.net/project/tinyxml/tinyxml/"
                "2.6.2/tinyxml_2_6_2.tar.gz")
#: SHA-256 of that tarball — the figure openEMS's own build script pins, and
#: the one measured on the download of 2026-12-27. The step REFUSES any other.
_TINYXML_SHA256 = ("15bdfdcec58a7da30adc87ac2b078e4417dbe539"
                   "2f3afb719f9ba6d062645593")

#: Builds that are a DIFFERENT recipe on a Mac. build_plan() prefers an entry
#: here over BUILD_PLANS on macOS.
#:
#: openEMS — MEASURED on Apple silicon, macOS 26, 2026-12-27, twice: by hand,
#: and then by this plan through run_build() on a Mac with VTK and CGAL
#: removed and no ~/opt/openEMS. What differs from the Linux recipe, and why:
#:   * NOT ./update_openEMS.sh. On macOS that script builds TinyXML itself
#:     from patches it downloads from third-party sites; its two real steps
#:     (the CMake superbuild, scripts/build_python.sh) are run directly.
#:   * -DBUILD_APPCSXCAD=NO: the geometry viewer wants Qt; a solver does not,
#:     and without it nothing links VTK or CGAL.
#:   * TinyXML v1 (2.6.2, not in homebrew-core) is compiled INTO the openEMS
#:     prefix with -DTIXML_USE_STL, where CMake and the Python build find it
#:     with no extra flag. The header gets the define prepended, because
#:     CSXCAD includes it without one and the two must agree on the ABI.
#:   * A retry resumes: a finished TinyXML is kept, a half-made venv or a
#:     half-fetched tarball is rebuilt, an existing clone is updated.
#: ⚠ The unpatched 2.6.2 release: EMStudio only hands it files EMStudio wrote.
MAC_BUILD_PLANS = {
    "openems": {
        "estimate": "about 2 min on an M1 (measured 110 s; longer the first "
                    "time, while pip downloads)",
        "prefix": os.path.join(_HOME, "opt", "openEMS"),
        "steps": [
            ("fetch TinyXML v1 (checked against its SHA-256) and build it "
             "into ~/opt/openEMS",
             ["bash", "-c",
              "set -e; " + _MAC_PATH +
              'P="$HOME/opt/openEMS"; D="$HOME/opt/src-dl/tinyxml"; '
              'mkdir -p "$P/lib" "$P/include" "$D"; cd "$D"; '
              'test -f "$P/lib/libtinyxml.dylib" -a -f "$P/include/tinyxml.h" && '
              "{{ echo 'TinyXML already built'; exit 0; }}; "
              # Always a fresh download: a tarball left by an interrupted run
              # fails the checksum below, and this step would then fail forever.
              "rm -rf tinyxml tinyxml_2_6_2.tar.gz; "
              "curl -fsSL -o tinyxml_2_6_2.tar.gz {url}; "
              "echo '{sha}  tinyxml_2_6_2.tar.gz' | shasum -a 256 -c -; "
              "tar -xzf tinyxml_2_6_2.tar.gz; cd tinyxml; "
              "clang++ -O2 -fPIC -DTIXML_USE_STL -dynamiclib "
              '-install_name "$P/lib/libtinyxml.dylib" -current_version 2.6.2 '
              '-compatibility_version 2.6.0 -o "$P/lib/libtinyxml.dylib" '
              "tinyxml.cpp tinyxmlparser.cpp tinyxmlerror.cpp; "
              "(echo '#ifndef TIXML_USE_STL'; echo '#define TIXML_USE_STL'; "
              "echo '#endif'; cat tinyxml.h) > \"$P/include/tinyxml.h\"".format(
                  url=_TINYXML_URL, sha=_TINYXML_SHA256)]),
            # A venv is kept only if it is COMPLETE and recent enough: one
            # interrupted before pip landed has a python and no pip (every
            # retry then died at pip), and one made by Apple's python 3.9 was
            # reused in silence (audit, 2026-12-27). Anything else is rebuilt;
            # it lives inside our own prefix and holds nothing of the user's.
            ("create the python venv beside the program (Homebrew python 3.12)",
             ["bash", "-c",
              "set -e; " + _MAC_PATH +
              'P="$HOME/opt/openEMS"; '
              'if ! {{ test -x "$P/venv/bin/pip" && "$P/venv/bin/python" -c '
              "'import sys; sys.exit(sys.version_info[:2] < (3, 10))'; }}; then "
              'rm -rf "$P/venv"; python3.12 -m venv "$P/venv"; fi; '
              '"$P/venv/bin/pip" install --upgrade pip; '
              '"$P/venv/bin/pip" install cython numpy h5py setuptools matplotlib'.format()]),
            # ⚠ AN EXISTING CLONE IS BROUGHT UP TO DATE, not trusted. "No VTK,
            # no CGAL" is a property of upstream at v0.37.0-137, not of this
            # recipe: a clone from June 2026 (v0.37.0-rc1) still has
            # find_package(CGAL REQUIRED) and find_package(VTK REQUIRED), and
            # -DBUILD_APPCSXCAD=NO does not skip them (audit, 2026-12-27). A
            # pull that cannot fast-forward (local edits) is reported and the
            # clone left alone; the submodule update also repairs a recursive
            # clone whose submodule fetch was interrupted.
            ("clone openEMS-Project, or bring an existing clone up to date",
             ["bash", "-c",
              "set -e; " + _MAC_PATH +
              'S="$HOME/opt/openEMS-Project"; '
              'if test -d "$S/.git"; then git -C "$S" pull --ff-only || '
              "echo 'EMStudio: could not fast-forward the existing clone; "
              "building it as it is'; "
              'else rm -rf "$S"; git clone --recursive '
              'https://github.com/thliebig/openEMS-Project.git "$S"; fi; '
              'git -C "$S" submodule update --init --recursive'.format()]),
            # ⚠ NO PROGRAM = NO TRUST IN THE BUILD FOLDER. The superbuild
            # records "installed" in its own stamps; with ~/opt/openEMS
            # deleted and ~/opt/openEMS-build kept (the natural way to "start
            # over") make did nothing and the run ended with no program —
            # measured 2026-12-27. The C++ build is under a minute, so a
            # missing program costs a clean rebuild rather than a diagnosis.
            ("build openEMS (CMake superbuild, viewer off)",
             ["bash", "-c",
              "set -e; " + _MAC_PATH +
              'source "$HOME/opt/openEMS/venv/bin/activate"; '
              'test -x "$HOME/opt/openEMS/bin/openEMS" || '
              'rm -rf "$HOME/opt/openEMS-build"; '
              'mkdir -p "$HOME/opt/openEMS-build"; cd "$HOME/opt/openEMS-build"; '
              'cmake "$HOME/opt/openEMS-Project" -DBUILD_APPCSXCAD=NO '
              '-DCMAKE_INSTALL_PREFIX="$HOME/opt/openEMS"; '
              "make -j $(sysctl -n hw.ncpu)"]),
            ("build the python modules into the venv",
             ["bash", "-c",
              "set -e; " + _MAC_PATH +
              'source "$HOME/opt/openEMS/venv/bin/activate"; '
              'cd "$HOME/opt/openEMS-Project"; '
              './scripts/build_python.sh --cpp-install-dir "$HOME/opt/openEMS"']),
        ],
    },
}

BUILD_PLANS = {
    "openems": {
        "estimate": "15–60 min (large C++ build; all cores)",
        "prefix": os.path.join(_HOME, "opt", "openEMS"),
        "steps": [
            ("clone openEMS-Project (recursive)",
             ["bash", "-c",
              "test -d ~/opt/openEMS-Project || git clone --recursive "
              "https://github.com/thliebig/openEMS-Project.git ~/opt/openEMS-Project"]),
            ("create PEP-668-safe python venv",
             ["bash", "-c",
              "mkdir -p ~/opt/openEMS && python3 -m venv --system-site-packages "
              "~/opt/openEMS/venv"]),
            ("build openEMS + python modules (this is the long step)",
             ["bash", "-c",
              "source ~/opt/openEMS/venv/bin/activate && cd ~/opt/openEMS-Project "
              "&& ./update_openEMS.sh ~/opt/openEMS --python"]),
        ],
    },
    "fasthenry": {
        "estimate": "~1 min",
        "prefix": os.path.join(_HOME, "opt", "FastHenry2"),
        "steps": [
            ("clone FastHenry2",
             ["bash", "-c",
              "test -d ~/opt/FastHenry2 || git clone "
              "https://github.com/ediloren/FastHenry2.git ~/opt/FastHenry2"]),
            ("build (K&R-era C: needs -fcommon + three diagnostic suppressions)",
             ["bash", "-c",
              "cd ~/opt/FastHenry2/src/fasthenry && "
              "make fasthenry CFLAGS=\"{0}\"".format(FASTHENRY_CFLAGS)]),
        ],
    },
    "elmer": {
        # Measured on an 8-core M1 (8 GB): ~18 min at -j8.
        "estimate": "15–35 min (CMake; all cores)",
        "prefix": os.path.join(_HOME, "opt", "elmer"),
        "steps": [
            # release-26.2.1 is a git TAG, not a branch — Elmer publishes no
            # release-X.Y.Z branches at all (full branch list checked
            # 2026-08-06). `git clone -b` resolves tags, so this works; any
            # future change fetching refs/heads/release-* explicitly would
            # not. The PPA is a different beast again: it ships dated devel
            # snapshots versioned 9.0-0ppa0-<date>, never "26.2.1".
            ("clone Elmer (release tag)",
             ["bash", "-c",
              "test -d ~/opt/elmerfem || git clone --depth 1 "
              "-b release-26.2.1 https://github.com/ElmerCSC/elmerfem.git "
              "~/opt/elmerfem"]),
            # WITH_OpenMP=OFF is NOT a style choice: Apple clang ships no OpenMP
            # runtime, and CMake dies at "Could NOT find OpenMP_C (missing:
            # OpenMP_C_FLAGS OpenMP_C_LIB_NAMES)" before writing a Makefile.
            # ELMERGUI=OFF avoids pulling Qt for a solver we drive headlessly;
            # MPI=OFF keeps it to the plain ElmerSolver the runner invokes.
            ("configure (GUI/MPI/OpenMP off — see comment: OpenMP breaks on Apple clang)",
             ["bash", "-c",
              "cmake -S ~/opt/elmerfem -B ~/opt/elmer-build "
              "-DCMAKE_INSTALL_PREFIX=$HOME/opt/elmer "
              "-DWITH_ELMERGUI=OFF -DWITH_MPI=OFF -DWITH_OpenMP=OFF "
              "-DCMAKE_BUILD_TYPE=Release"]),
            ("build (the long step)",
             ["bash", "-c",
              "cmake --build ~/opt/elmer-build "
              "-j $(nproc 2>/dev/null || sysctl -n hw.ncpu)"]),
            ("install to ~/opt/elmer",
             ["bash", "-c", "cmake --install ~/opt/elmer-build"]),
        ],
    },
    "palace": {
        "estimate": "30–90 min (CMake superbuild; all cores)",
        "prefix": os.path.join(_HOME, "opt", "palace"),
        "steps": [
            ("clone Palace",
             ["bash", "-c",
              "test -d ~/opt/palace-src || git clone "
              "https://github.com/awslabs/palace.git ~/opt/palace-src"]),
            ("configure superbuild",
             ["bash", "-c",
              "cmake -S ~/opt/palace-src -B ~/opt/palace-src/build "
              "-DCMAKE_INSTALL_PREFIX=$HOME/opt/palace"]),
            ("build + install (the long step)",
             ["bash", "-c",
              # nproc is coreutils and does not exist on a stock macOS; fall
              # back to sysctl so the same recipe builds on both.
              "cmake --build ~/opt/palace-src/build "
              "-j $(nproc 2>/dev/null || sysctl -n hw.ncpu)"]),
        ],
    },
}


def build_plan(key):
    """The no-sudo source-build recipe for a backend, or None.

    None when the backend is not source-built, has no recipe, or the platform
    has no bash (native Windows — use WINDOWS_HINTS there).
    """
    if os.name == "nt":
        return None
    backend = BACKENDS.get(key)
    if backend is None:
        return None
    # A backend can be package-managed on one platform and source-built on
    # another. Elmer is a two-command PPA install on Linux (add-apt-repository
    # + apt install elmerfem-csc — see its manual_hint) but has NO Homebrew
    # formula, so on macOS the guided build is the only route there is. Gating
    # purely on the source_build flag forced a bad choice: leave it False and
    # macOS never gets a Build button, or flip it True and Linux is offered a
    # 30-minute compile in place of a 30-second package install. Deciding per
    # platform avoids both.
    # ⚠ The flag USED to carry a second job — keeping `elmerfem-csc` inside
    # install_plan's `apt_package and not source_build` test — and that is gone
    # as of 2026-08-29: the package is PPA-only, so Elmer's apt_package is now
    # empty (see the registry entry) and flipping this flag no longer moves any
    # name in or out of the apt line. Do not restore that reasoning.
    offers_build = backend.source_build or (_is_mac() and not backend.brew_package)
    if not offers_build:
        return None
    if _is_mac() and key in MAC_BUILD_PLANS:
        return MAC_BUILD_PLANS[key]
    return BUILD_PLANS.get(key)


def run_build(key, line_callback=None, job_slot=None):
    """Run a backend's source build, streaming output lines. Returns SolverInfo.

    Preflights :func:`check_prereqs` FIRST and raises ``SolverError`` with the
    missing packages (and the apt one-liner) before any compile starts — the
    Palace/OpenBLAS lesson. ``job_slot``, when given, receives each live
    ``SolverJob`` so a GUI can abort the current step.
    """
    from emstudio.solvers.base import SolverError, SolverJob

    plan = build_plan(key)
    if plan is None:
        raise SolverError("no guided build available for '{0}' on this platform".format(key))
    backend = BACKENDS[key]

    missing = [p for p, ok in check_prereqs(backend) if not ok]
    if missing:
        if _is_mac():
            pkgs = " ".join(dict.fromkeys(" ".join(p.brew for p in missing).split()))
            install_cmd = ("  brew install {0}".format(pkgs) if pkgs else
                           "  xcode-select --install   (and see https://brew.sh)")
        else:
            pkgs = " ".join(dict.fromkeys(" ".join(p.apt for p in missing).split()))
            install_cmd = "  sudo apt install -y {0}".format(pkgs)
        raise SolverError(
            "build prerequisites missing for {0}:\n{1}\n\nInstall them first:\n"
            "{2}".format(
                backend.label,
                "\n".join("  - {0}{1}".format(p.name, (" — " + p.why) if p.why else "")
                          for p in missing),
                install_cmd))

    emit = line_callback or (lambda line: None)
    for desc, cmd in plan["steps"]:
        emit("==> {0}".format(desc))
        job = SolverJob(cmd, cwd=_HOME, line_callback=line_callback)
        if job_slot is not None:
            job_slot(job)
        job.run_blocking(timeout=4 * 3600)

    info = find_backend(key)
    if not info.found:
        raise SolverError(
            "build finished but {0} was not detected afterwards — check the log; "
            "expected under {1}".format(backend.label, plan["prefix"]))
    emit("==> {0} installed: {1}".format(backend.label, info.path))
    return info
