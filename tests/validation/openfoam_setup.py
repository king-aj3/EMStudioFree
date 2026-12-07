# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: OpenFOAM discovery, classification and install guidance.

Pass: exit 0 and 'OPENFOAM-SETUP GATE PASSED'.

OpenFOAM is the backend where being WRONG is quiet: the two forks share a
name, a widely-installed distro build passes every existence check and then
aborts on its first function object, and the Windows story lives inside WSL2
where nothing is directly inspectable. So this gate pins the CLASSIFIERS
(fork, version, probe-output triage), the guidance text (the exact commands a
user will paste), and the registry integration — all pure logic, no solver
run, FAST tier. When an install IS present the gate additionally asserts the
live discovery agrees with itself (found-in-the-table == usable), which on
this project's own dev box exercises the defective-v1912 path against the
real defective build.
"""
import os
import re
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []


def check(name, ok, detail=""):
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


def main():
    from emstudio.setup import openfoam as of
    from emstudio.setup import solvers

    print("EMStudio OpenFOAM setup gate")

    # --- fork / version classification ------------------------------------
    print(" fork and version classification:")
    for ver, want in (("v2606", "esi"), ("v2512", "esi"), ("v1912", "esi"),
                      ("1912", "esi"), ("2506", "esi"),
                      ("12", "foundation"), ("9", "foundation"),
                      ("v12", "foundation"),
                      ("", "unknown"), ("dev", "unknown")):
        got = of.fork_of(ver)
        check("fork_of({0!r}) == {1}".format(ver, want), got == want,
              "got {0}".format(got))
    check("version rank orders v2512 > v1912 > 12",
          of._version_rank("v2512") > of._version_rank("v1912")
          > of._version_rank("12"))

    # --- bashrc static version parse --------------------------------------
    print(" bashrc parsing:")
    cases = (("export WM_PROJECT_VERSION=v2512\n", "v2512"),
             ("WM_PROJECT_VERSION=v1912\n", "v1912"),
             ("  export WM_PROJECT_VERSION='12'\n", "12"),
             ("# a bashrc with no version line at all\n", ""))
    with tempfile.TemporaryDirectory() as td:
        for i, (content, want) in enumerate(cases):
            p = os.path.join(td, "bashrc{0}".format(i))
            with open(p, "w") as fh:
                fh.write("# preamble\n" + content)
            got = of.bashrc_version(p)
            check("bashrc_version parses {0!r}".format(content.strip()[:40]),
                  got == want, "got {0!r}".format(got))
        check("bashrc_version('' / missing file) == ''",
              of.bashrc_version(os.path.join(td, "nope")) == "")

    # --- candidate ranking -------------------------------------------------
    print(" candidate ranking:")
    esi_new = of._Candidate("/a/etc/bashrc", "apt-esi", "v2512", "esi")
    esi_old = of._Candidate("/b/etc/bashrc", "distro", "v1912", "esi")
    foundation = of._Candidate("/c/etc/bashrc", "apt-foundation", "12",
                               "foundation")
    check("ESI v2512 beats ESI v1912",
          of._pick_best([esi_old, esi_new]) is esi_new)
    check("any ESI beats the Foundation fork",
          of._pick_best([foundation, esi_old]) is esi_old)
    check("a lone Foundation install is still REPORTED (not hidden)",
          of._pick_best([foundation]) is foundation)
    check("no candidates -> None", of._pick_best([]) is None)

    # --- probe transcript triage -------------------------------------------
    # These transcripts are the three real behaviours measured on 2026-08-06:
    # a healthy install, Ubuntu's defective v1912 build (blockMesh PASSES,
    # postProcess dies with the sha1 IOstream error), and outright breakage.
    print(" probe output triage:")

    def triage(text):
        return of._classify_probe(of._parse_probe_output(text))

    healthy = ("OFPROBE:VERSION:v2512\nOFPROBE:PREFIX:/usr/lib/openfoam/"
               "openfoam2512\nOFPROBE:BLOCKMESH:0\nOFPROBE:FUNCOBJ:0\n"
               "OFPROBE:SHA1:no\n")
    defective = ("OFPROBE:VERSION:v1912\nOFPROBE:PREFIX:/usr/share/openfoam\n"
                 "OFPROBE:BLOCKMESH:0\nOFPROBE:FUNCOBJ:1\nOFPROBE:SHA1:yes\n")
    other_fail = ("OFPROBE:VERSION:v2406\nOFPROBE:BLOCKMESH:0\n"
                  "OFPROBE:FUNCOBJ:1\nOFPROBE:SHA1:no\n")
    broken = "OFPROBE:VERSION:v2406\nOFPROBE:BLOCKMESH:1\nOFPROBE:FUNCOBJ:1\n"
    check("healthy transcript -> ok", triage(healthy) == "ok",
          triage(healthy))
    check("the measured v1912 signature -> defective-sha1",
          triage(defective) == "defective-sha1", triage(defective))
    check("function objects failing without sha1 -> failed",
          triage(other_fail) == "failed", triage(other_fail))
    check("blockMesh failing -> broken", triage(broken) == "broken",
          triage(broken))
    parsed = of._parse_probe_output(
        healthy + "OFPROBE:MISSING:snappyHexMesh\nOFPROBE:MISSING:postProcess\n"
        "solver chatter that must be ignored\n")
    check("MISSING markers parsed", parsed["missing"]
          == ["snappyHexMesh", "postProcess"], str(parsed["missing"]))
    check("probe version wins over the static guess",
          parsed["version"] == "v2512")

    # wsl.exe speaks UTF-16-LE; a Linux tool through it speaks UTF-8. The
    # NUL-sniffing decoder must read both.
    utf16 = "Ubuntu\r\nEMStudio-OpenFOAM\r\n".encode("utf-16-le")
    check("UTF-16-LE wsl output decodes",
          "EMStudio-OpenFOAM" in of._decode(utf16))
    check("plain UTF-8 output decodes", of._decode(b"v2512\n") == "v2512\n")

    # --- the probe case itself ---------------------------------------------
    print(" probe case content:")
    files = dict(of._PROBE_FILES)
    cd = files.get("system/controlDict", "")
    check("controlDict carries a functions block (the load-bearing part — "
          "without a function object the defective build looks healthy)",
          "functions" in cd and "systemInfo" in cd)
    check("probe case is complete (controlDict/blockMeshDict/fvSchemes/"
          "fvSolution)",
          set(files) == {"system/controlDict", "system/blockMeshDict",
                         "system/fvSchemes", "system/fvSolution"})
    script = of._probe_script("/x/etc/bashrc")
    check("probe script sources the given bashrc", '"/x/etc/bashrc"' in script)
    check("probe script checks every required tool",
          all(t in script for t in of.REQUIRED_TOOLS))
    check("probe script cleans up its temp dir", "rm -rf" in script)

    # --- install guidance --------------------------------------------------
    print(" install guidance:")
    check("REQUIRED_TOOLS is the documented five (OPENFOAM_REQUIREMENTS.md)",
          of.REQUIRED_TOOLS == ("blockMesh", "surfaceFeatureExtract",
                                "snappyHexMesh", "checkMesh",
                                "buoyantSimpleFoam"))
    check("APT_PACKAGE is version-pinned openfoamVVVV-default",
          re.fullmatch(r"openfoam\d{4}-default", of.APT_PACKAGE) is not None,
          of.APT_PACKAGE)
    l1, l2 = of.linux_install_lines()
    check("line 1 pipes OpenCFD's own repo script through sudo",
          of.ESI_REPO_SCRIPT_URL in l1 and "sudo" in l1, l1)
    check("line 2 installs the pinned package", of.APT_PACKAGE in l2, l2)
    bare = re.compile(r"apt(-get)?\s+install\s+(-y\s+)?openfoam(\s|$)")
    check("guidance never names the defective bare 'openfoam' package",
          not bare.search(l1) and not bare.search(l2)
          and not bare.search(solvers.BACKENDS["openfoam"].manual_hint))
    check("rootfs SHA256 is pinned (64 hex chars)",
          re.fullmatch(r"[0-9a-f]{64}", of.WSL_ROOTFS_SHA256) is not None)
    check("rootfs URL is https and on the /wsl/releases/ path (the sibling "
          "/wsl/<name>/current/ dirs hold no tarballs — verified 2026-08-06)",
          of.WSL_ROOTFS_URL.startswith("https://")
          and "/wsl/releases/" in of.WSL_ROOTFS_URL)
    check("WSL distro name is wsl-argument-safe (no spaces)",
          " " not in of.WSL_DISTRO and of.WSL_DISTRO)

    # --- the native Windows tier (measured on the VM 2026-08-08) -----------
    print(" native Windows tier:")
    check("the native URL carries the VERSION in the FILENAME — the "
          "unversioned name the wiki advertises has 404'd for years",
          "OpenFOAM-{0}-windows-mingw.exe".format(of.WIN_NATIVE_VERSION)
          in of.WIN_NATIVE_URL, of.WIN_NATIVE_URL)
    check("native URL is version-pinned, never /latest/ (v2606 has NO "
          "Windows build; 'latest' is exactly what breaks)",
          "/source/latest/" not in of.WIN_NATIVE_URL
          and of.WIN_NATIVE_VERSION in of.WIN_NATIVE_URL)
    check("the native installer is PINNED: a SHA-256 is recorded, so the one "
          "guided install that RUNS what it downloads refuses a changed file "
          "(empty from 2026-08-08 to 2026-11-26: said to the user, not checked)",
          re.fullmatch(r"[0-9a-f]{64}", of.WIN_NATIVE_SHA256) is not None,
          repr(of.WIN_NATIVE_SHA256))
    check("the bundled MSYS2 bash path is where the package puts it",
          of.WIN_NATIVE_BASH.replace("\\", "/")
          == "msys64/usr/bin/bash.exe", of.WIN_NATIVE_BASH)
    check("the posix bashrc path matches the pinned version",
          of.WIN_NATIVE_BASHRC
          == "/home/ofuser/OpenFOAM/OpenFOAM-{0}/etc/bashrc".format(
              of.WIN_NATIVE_VERSION), of.WIN_NATIVE_BASHRC)
    check("native_bash is derived from the install root",
          of.OpenFoamInfo(native_root=os.path.join("X", "Y")).native_bash
          == os.path.join("X", "Y", of.WIN_NATIVE_BASH))
    check("no native_root -> no native bash (posix installs are unaffected)",
          of.OpenFoamInfo(bashrc="/usr/lib/openfoam/openfoam2512/etc/bashrc")
          .native_bash == "")

    # THE PSTREAM REPAIR. A silent install leaves the MPI-linked Pstream
    # active with no MS-MPI on the box, so every solver exits 0xC0000135
    # with no message. Exercised against a FIXTURE tree, because the bug is
    # a file-size/identity question, not a Windows question.
    print(" Pstream repair (the 0xC0000135 trap):")
    with tempfile.TemporaryDirectory() as td:
        bindir = os.path.join(td, of.WIN_NATIVE_BINDIR)
        os.makedirs(bindir)
        active = os.path.join(bindir, "libPstream.dll")
        msmpi_b = b"M" * 172544          # the sizes measured on the VM
        dummy_b = b"D" * 36864
        for name, data in (("libPstream.dll", msmpi_b),
                           ("libPstream.dll-msmpi", msmpi_b),
                           ("libPstream.dll-dummy", dummy_b)):
            with open(os.path.join(bindir, name), "wb") as fh:
                fh.write(data)
        real_probe, of._msmpi_present = of._msmpi_present, lambda: False
        try:
            said = []
            res = of.pstream_repair(td, said.append)
            check("with no MS-MPI, the msmpi Pstream is swapped for the dummy",
                  res == "swapped-to-dummy", res)
            check("the active Pstream is now the dummy",
                  os.path.getsize(active) == len(dummy_b))
            check("the msmpi build is kept as a backup (parallel is "
                  "recoverable once MS-MPI is installed)",
                  os.path.isfile(active + ".emstudio-backup-msmpi"))
            check("the swap is EXPLAINED, not silent", bool(said))
            check("re-running is idempotent",
                  of.pstream_repair(td) == "already-serial")

            # THE RESTORE. This is the half that shipped MISSING in v0.95.0,
            # and the reason the old gate could not see it: it overwrote
            # `active` with the msmpi bytes FIRST and only then asserted that
            # nothing changed — setting up the already-correct state and
            # checking it stayed correct. The state that actually matters is
            # MS-MPI present WITH THE DUMMY STILL ACTIVE, which is precisely
            # what a machine looks like after the user installs MS-MPI. Do
            # not "simplify" this back by writing `active` before the call.
            of._msmpi_present = lambda: True
            said2 = []
            res2 = of.pstream_repair(td, said2.append)
            check("MS-MPI appearing later RESTORES the parallel build",
                  res2 == "restored-msmpi", res2)
            check("the active Pstream is the msmpi build again",
                  os.path.getsize(active) == len(msmpi_b))
            check("the restore is EXPLAINED, not silent", bool(said2))
            # ...and it must NOT keep rewriting a machine already parallel.
            check("with the msmpi build active, it is LEFT ALONE",
                  of.pstream_repair(td) == "msmpi-present"
                  and os.path.getsize(active) == len(msmpi_b))
        finally:
            of._msmpi_present = real_probe
    with tempfile.TemporaryDirectory() as td2:
        check("a tree with no Pstream files is left alone, not crashed on",
              of.pstream_repair(td2) == "no-pstream")

    # --- registry integration ----------------------------------------------
    print(" registry integration:")
    check("'openfoam' is a registered backend", "openfoam" in solvers.BACKENDS)
    check("apt_package stays EMPTY (the defective distro package must never "
          "join the one-command sudo line)",
          solvers.BACKENDS["openfoam"].apt_package == "")
    hint = solvers.WINDOWS_HINTS.get("openfoam", "")
    check("Windows hint names the Install button and the honest admin step",
          "Install button" in hint and "Administrator" in hint)
    mac = solvers.MACOS_HINTS.get("openfoam", "")
    check("macOS hint carries the verified tap and the fork warning",
          "gerlero/openfoam" in mac and "Foundation" in mac)
    check("openfoam is NOT a WIN_INSTALL_PLANS zip (its dialog flow is the "
          "WSL one; a plan entry here would shadow it)",
          "openfoam" not in solvers.WIN_INSTALL_PLANS)
    # Pinned = a hash the installer checks before extracting AND a dated
    # snapshot or a release zip by name. funet's rolling names (ElmerFEM-{gui,nogui}-{nompi,mpi}-Windows-
    # AMD64.zip) carry no date and were refilled under the same name; a hash
    # pinned to one of them breaks every install at CSC's next refill.
    _elmer_plan = solvers.WIN_INSTALL_PLANS["elmer"]
    _elmer_zip = _elmer_plan["url"].rsplit("/", 1)[-1]
    check("Elmer's Windows zip is pinned by SHA-256 to a dated snapshot or a "
          "release zip, never a rolling funet name (that nightly was abandoned "
          "upstream 2026-08-05)",
          re.fullmatch(r"[0-9a-f]{64}", _elmer_plan.get("sha256", ""))
          is not None
          and re.fullmatch(r"ElmerFEM-(gui|nogui)-(nompi|mpi)-Windows-AMD64"
                           r"\.zip", _elmer_zip) is None
          and re.search(r"(?<!\d)20\d{6}(?!\d)|-rel\d+\.\d+\.zip$",
                        _elmer_zip) is not None,
          "sha256=%r zip=%s" % (_elmer_plan.get("sha256", "")[:12], _elmer_zip))

    # --- Solver Setup's bashrc field (v1.15.0) ------------------------------
    # A bashrc picked in Solver Setup is saved as the 'openfoam' preference,
    # which REPLACES discovery's search (find_openfoam looks no further once
    # it is set) — so a pick is judged by discovery's own rules
    # (inspect_bashrc) and saved only if USABLE. The runtime probe is a
    # stand-in here (a transcript, as above); no OpenFOAM is run.
    print(" Solver Setup bashrc field:")
    _bashrc_field_checks(of, solvers)
    _wsl_argv_checks(of)

    # --- live discovery self-consistency ------------------------------------
    # Environment-independent assertions: they hold on a box with no
    # OpenFOAM, a healthy ESI install, OR the defective distro build (this
    # project's dev box — where this path exercises the sha1 triage against
    # the real defective binary).
    print(" live discovery self-consistency:")
    rich = of.find_openfoam(refresh=True)
    table = solvers.find_backend("openfoam")
    check("Solver Setup 'found' means USABLE, exactly",
          table.found == rich.usable,
          "table={0} usable={1}".format(table.found, rich.usable))
    if rich.found and not rich.usable:
        note = of.status_note()
        check("a found-but-unusable install explains itself", bool(note),
              "" if note else "status_note() is empty")
    if rich.usable:
        check("a usable install carries fork=esi and a version",
              rich.fork == "esi" and bool(rich.version))

    # --- Windows-only surface refuses elsewhere -----------------------------
    if os.name != "nt":
        try:
            of.run_windows_install()
            check("run_windows_install refuses off Windows", False,
                  "did not raise")
        except Exception as exc:
            check("run_windows_install refuses off Windows",
                  "Windows" in str(exc), str(exc)[:60])

    if FAILURES:
        print("OPENFOAM-SETUP GATE FAILED: {0} check(s): {1}".format(
            len(FAILURES), "; ".join(FAILURES[:5])))
        return 1
    print("OPENFOAM-SETUP GATE PASSED")
    return 0


def _wsl_argv_checks(of):
    """Every wsl.exe call that carries a bash script starts bash with --exec.

    WHY this is pinned: with "--" the distro's default shell expands the
    script's `$...` before bash reads it (measured on the Windows VM
    2026-12-06, see ``of.WSL_EXEC``) — the probe then left a test case in
    FreeCAD's start folder and scored its tests passed unread, and every run
    step read rc=0. No WSL exists on the box CI runs on, so what is checked
    is the argv the product builds, by calling it, plus the source of the two
    modules for the form coming back at a call this check does not reach.
    """
    from emstudio.solvers.openfoam import runner
    seen = []

    class _Out(object):
        stdout, stderr, returncode = b"", b"", 0

    real_run = of.subprocess.run
    of.subprocess.run = lambda cmd, *a, **k: (seen.append(list(cmd)), _Out())[1]
    try:
        of._run_probe("/usr/lib/openfoam/openfoam2512/etc/bashrc",
                      wsl_distro="Some-Distro")
        of._wsl_bashrc_version("Some-Distro", "/x/etc/bashrc")
    finally:
        of.subprocess.run = real_run

    class _Info(object):
        bashrc = "/usr/lib/openfoam/openfoam2512/etc/bashrc"
        wsl_distro, native_root, native_bash = "Some-Distro", "", ""

    seen.append(runner._command(_Info(), runner._step_script("blockMesh"),
                                tempfile.gettempdir()))
    check("the WSL probe, the version read and a run step each start bash "
          "with --exec (3 argvs built by the product)",
          len(seen) == 3 and all(
              c[1:5] == ["-d", "Some-Distro", "--exec", "bash"] for c in seen),
          repr([c[:6] for c in seen]))
    step = seen[-1][-1] if seen else ""
    check("...and the run step's script still carries the literal $? that "
          "only bash may expand", "echo rc=$?" in step, repr(step[-12:]))
    # The bashrc listing and the install script are not called above (one
    # needs a WSL to list, the other installs), so every site is ALSO read
    # from source: each argv that starts at _wsl_exe() and reaches a bash
    # must name WSL_EXEC on the way — whatever the quoting, and counted, so
    # a site that stops matching fails rather than drops out (review
    # 2026-12-06: the first form of this looked only for '"--", "bash"').
    good, bad = [], []
    for mod in (of, runner):
        path = mod.__file__
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        for m in re.finditer(r'_wsl_exe\(\),[^\]]*?bash\b', text, re.S):
            where = "%s:%d" % (os.path.basename(path),
                               text.count("\n", 0, m.start()) + 1)
            (good if "WSL_EXEC" in m.group(0) else bad).append(where)
    check("all five wsl.exe argvs that reach a bash (4 in setup/openfoam.py, "
          "1 in the OpenFOAM runner) name WSL_EXEC",
          len(good) == 5 and not bad,
          "with it: %s; without: %s" % (", ".join(good), ", ".join(bad) or "none"))

    # The two stops by name (2026-12-07): no script, so "--" did no harm
    # there, but one form everywhere means no call is left to the distro's
    # default shell at all. The runner's is built here by calling it (the
    # converter's is pinned by foam_vtk_export); both are read from source.
    from emstudio.solvers.openfoam import vtk_export
    ran = []

    class _Job(object):
        pid = 4242

    real_name, real_sp = runner.os.name, runner.subprocess.run
    runner.subprocess.run = lambda cmd, *a, **k: (ran.append(list(cmd)), _Out())[1]
    try:
        runner.os.name = "nt"
        runner._kill_job(_Job(), _Info(), "mpirun -np 2 someFoam -parallel")
    finally:
        runner.os.name, runner.subprocess.run = real_name, real_sp
    stops = [c for c in ran if "pkill" in c]
    check("a cancelled WSL step is stopped by name with 'wsl -d <distro> "
          "--exec pkill -f <its first word>' (built by the runner)",
          len(stops) == 1 and stops[0][1:] == [
              "-d", "Some-Distro", "--exec", "pkill", "-f", "mpirun"],
          repr(ran))
    good, bad = [], []
    for mod in (runner, vtk_export):
        path = mod.__file__
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        for m in re.finditer(r'_wsl_exe\(\),[^\]]*?pkill\b', text, re.S):
            where = "%s:%d" % (os.path.basename(path),
                               text.count("\n", 0, m.start()) + 1)
            (good if "WSL_EXEC" in m.group(0) else bad).append(where)
    check("both wsl.exe argvs that reach a pkill (the runner's, the "
          "converter's) name WSL_EXEC",
          len(good) == 2 and not bad,
          "with it: %s; without: %s" % (", ".join(good), ", ".join(bad) or "none"))

    # A parallel step inside the distro (2026-12-07): its one user is root,
    # and Open MPI refuses root unless told twice — measured, the first
    # 2-rank chain through WSL failed at mpirun. The WSL step opens with the
    # two variables, for root only; no other route carries them.
    wsl_step = seen[2][-1] if len(seen) == 3 else ""

    class _Linux(object):
        bashrc = _Info.bashrc
        wsl_distro, native_root, native_bash = "", "", ""

    class _Native(object):
        bashrc = _Info.bashrc
        wsl_distro, native_root, native_bash = "", "C:/of", "C:/of/bash.exe"

    others = [runner._command(i, runner._step_script("blockMesh"),
                              tempfile.gettempdir())[-1]
              for i in (_Linux(), _Native())]
    lead = wsl_step.split("\n")[0]
    check("a WSL step opens by letting Open MPI run as root — both "
          "variables, only when the user IS root — before OpenFOAM's "
          "environment is read",
          lead.startswith('if [ "$(id -u)" = 0 ]; then export ')
          and "OMPI_ALLOW_RUN_AS_ROOT=1" in lead
          and "OMPI_ALLOW_RUN_AS_ROOT_CONFIRM=1" in lead
          and lead.endswith("; fi")
          and wsl_step.split("\n")[1].startswith(". "), repr(lead))
    check("...and the Linux/macOS and the native Windows steps carry "
          "neither (Open MPI's own protection stays)",
          len(others) == 2 and not any("OMPI_" in s for s in others),
          repr([s[:60] for s in others]))

    # The listing inside a distro asks in the DISTRO's terms (2026-12-07):
    # the home entry is bash's ~, never this machine's home — on Windows
    # that was C:\Users\<name>\..., which matched nothing and, with a quote
    # or an ampersand in the name, emptied the whole listing.
    listed = []
    real_run, real_avail = of.subprocess.run, of.wsl_available
    real_native, real_distros = of._windows_native_candidates, of.wsl_distros
    real_pref = of._pref_string
    of.subprocess.run = lambda cmd, *a, **k: (listed.append(list(cmd)), _Out())[1]
    of.wsl_available = lambda: True
    of._windows_native_candidates = lambda: []
    of.wsl_distros = lambda: []
    of._pref_string = lambda key: ""
    try:
        of._windows_candidates()
    finally:
        of.subprocess.run, of.wsl_available = real_run, real_avail
        of._windows_native_candidates, of.wsl_distros = real_native, real_distros
        of._pref_string = real_pref
    home = os.path.expanduser("~")
    ls = listed[0][-1] if listed else ""
    check("the listing inside a distro is one --exec bash call whose home "
          "entry is ~/OpenFOAM/OpenFOAM-*/etc/bashrc, with nothing of this "
          "machine's home ({0}) or a backslash in it".format(home),
          len(listed) == 1 and listed[0][1:6] == [
              "-d", of.WSL_DISTRO, "--exec", "bash", "-c"]
          and " ~/OpenFOAM/OpenFOAM-*/etc/bashrc " in ls
          and home not in ls and "\\" not in ls
          and len(of.WSL_BASHRC_GLOBS) == len(of.LINUX_BASHRC_GLOBS)
          and sum(a != b for a, (b, _s) in zip(
              of.WSL_BASHRC_GLOBS, of.LINUX_BASHRC_GLOBS)) == 1, repr(ls))


def _bashrc_field_checks(of, solvers):
    healthy = ("OFPROBE:VERSION:v2512\nOFPROBE:BLOCKMESH:0\nOFPROBE:FUNCOBJ:0\n"
               "OFPROBE:SHA1:no\n")
    sha1 = ("OFPROBE:VERSION:v1912\nOFPROBE:BLOCKMESH:0\nOFPROBE:FUNCOBJ:1\n"
            "OFPROBE:SHA1:yes\n")
    lacking = healthy + "OFPROBE:MISSING:snappyHexMesh\n"
    transcript = {"text": healthy}
    real_probe, real_cache = of._run_probe, of._cache
    tmp = tempfile.mkdtemp(prefix="emstudio-ofpick-")

    def bashrc(rel, body):
        path = os.path.join(tmp, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body)
        return path

    def judged(path, text):
        transcript["text"] = text
        if os.name == "nt":
            # No field on Windows (path_field_note): judge the inspection
            # the field would have used, so the rules are still pinned here.
            info = of.inspect_bashrc(path)
            return info.usable, of.note_for(info) or info.describe()
        c = solvers.check_path("openfoam", path)
        return c.ok, c.reason

    try:
        of._run_probe = lambda bashrc, wsl_distro="", bash_exe="": \
            of._parse_probe_output(transcript["text"])
        esi = bashrc("esi/openfoam2512/etc/bashrc",
                     "export WM_PROJECT_VERSION=v2512\n")
        sentinel = object()
        of._cache = sentinel
        ok, why = judged(esi, healthy)
        check("a healthy ESI bashrc is accepted", ok, why)
        check("...and checking it leaves discovery's cache alone (a pick "
              "being checked is not the install in use)",
              of._cache is sentinel)
        of._cache = real_cache
        ok, why = judged(esi, sha1)
        check("REFUSED: the defective sha1 build, in status_note's words",
              not ok and "sha1" in why, why)
        ok, why = judged(esi, lacking)
        check("REFUSED: a tree lacking a required tool",
              not ok and "snappyHexMesh" in why, why)
        fdn = bashrc("fdn/etc/bashrc", "export WM_PROJECT_VERSION=12\n")
        ok, why = judged(fdn, healthy)
        check("REFUSED: the Foundation fork", not ok
              and "the Foundation fork" in why, why)
        odd = bashrc("odd/etc/bashrc", "export WM_PROJECT_VERSION=dev\n")
        ok, why = judged(odd, healthy)
        # This sentence read "is the an unidentified fork" until v1.15.0.
        check("an unidentified fork is named in plain English",
              not ok and "is an unidentified fork" in why
              and "the an " not in why, why)
        # The macOS app's bashrc is a shim with NO WM_PROJECT_VERSION; its
        # version is in the app's name. Named by the preference it used to
        # come out fork "unknown" and could never be usable.
        app = bashrc("Apps/OpenFOAM-v2512.app/Contents/Resources/etc/bashrc",
                     "# mount the volume, then source the real bashrc\n")
        ok, why = judged(app, healthy)
        check("a macOS OpenFOAM-vXXXX.app bashrc takes its version from the "
              "app's name (as discovery's own app search does)", ok, why)
        if os.name != "nt":
            ok, why = judged(bashrc("none/etc/bashrc", "echo hi\n"), healthy)
            check("REFUSED: a file that is not an OpenFOAM bashrc",
                  not ok and "WM_PROJECT_VERSION" in why, why)
            # ...and the PREFERENCE route itself honours the app (not only
            # the field's check): find_openfoam with it as the saved value.
            real_pref = of._pref_string
            of._pref_string = lambda key: app if key == "openfoam" else ""
            try:
                rich = of.find_openfoam(refresh=True)
            finally:
                of._pref_string = real_pref
            check("find_openfoam honours an app bashrc saved as the "
                  "preference", rich.usable and rich.source == "pref"
                  and rich.version == "v2512",
                  "usable=%r source=%r version=%r" % (
                      rich.usable, rich.source, rich.version))
            # The saved bashrc OUTRANKS EMSTUDIO_OPENFOAM, as every other
            # backend's saved path outranks its variable. Until the review
            # round (2026-10-25) both were candidates and the NEWER won, so
            # a pick that passed its check and was saved lost to a variable
            # naming a newer install while the row blamed the saved one.
            # The saved one is the OLDER here (v2412 vs v2512), so the old
            # newest-wins rule fails this check.
            old = bashrc("pref2412/etc/bashrc",
                         "export WM_PROJECT_VERSION=v2412\n")
            new = bashrc("env2512/etc/bashrc",
                         "export WM_PROJECT_VERSION=v2512\n")
            real_env = os.environ.get("EMSTUDIO_OPENFOAM")
            of._pref_string = lambda key: old if key == "openfoam" else ""
            os.environ["EMSTUDIO_OPENFOAM"] = new
            transcript["text"] = healthy
            try:
                rich = of.find_openfoam(refresh=True)
            finally:
                of._pref_string = real_pref
                if real_env is None:
                    os.environ.pop("EMSTUDIO_OPENFOAM", None)
                else:
                    os.environ["EMSTUDIO_OPENFOAM"] = real_env
            check("a saved bashrc OUTRANKS the EMSTUDIO_OPENFOAM variable "
                  "(even one naming a newer install)",
                  rich.source == "pref" and rich.bashrc == old,
                  "source=%r bashrc=%r" % (rich.source, rich.bashrc))
            # ...and with nothing saved, the variable is still honoured.
            of._pref_string = lambda key: ""
            os.environ["EMSTUDIO_OPENFOAM"] = new
            try:
                rich = of.find_openfoam(refresh=True)
            finally:
                of._pref_string = real_pref
                if real_env is None:
                    os.environ.pop("EMSTUDIO_OPENFOAM", None)
                else:
                    os.environ["EMSTUDIO_OPENFOAM"] = real_env
            check("...and with nothing saved, EMSTUDIO_OPENFOAM is still used",
                  rich.source == "env" and rich.bashrc == new,
                  "source=%r bashrc=%r" % (rich.source, rich.bashrc))
        else:
            c = solvers.check_path("openfoam", esi)
            check("REFUSED on Windows: no bashrc field there, said in words",
                  not c.ok and c.reason == solvers.path_field_note("openfoam"),
                  c.reason)
        # A probe-failed install's note, per platform: Linux/macOS may point
        # the preference at a working bashrc (the row's Browse…); Windows
        # reads no bashrc preference, so advising one there sent the user to
        # a setting that does nothing (review, 2026-10-25). Windows is
        # SIMULATED off Windows (note_for reads os.name at call time).
        import types as _types
        failed = of.OpenFoamInfo(bashrc="/x/etc/bashrc", prefix="/x",
                                 version="v2512", fork="esi",
                                 source="wsl:EMStudio-OpenFOAM")
        failed.function_objects = "failed"
        notes = {}
        real_os = of.os
        for name in ("nt", "posix"):
            fake = _types.ModuleType("os")
            fake.__dict__.update(real_os.__dict__)
            fake.name = name
            of.os = fake
            try:
                notes[name] = of.note_for(failed)
            finally:
                of.os = real_os
        check("a probe-failed install's advice fits the platform: Windows "
              "is told to reinstall (no preference), Linux/macOS may point "
              "the preference at a bashrc",
              "Install" in notes["nt"] and "preference" not in notes["nt"]
              and "'openfoam' preference" in notes["posix"], repr(notes))
    finally:
        of._run_probe = real_probe
        of.clear_cache()
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)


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
        raise SystemExit("openfoam-setup validation failed")
    sys.exit(0)
