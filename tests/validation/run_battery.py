# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation-gate battery runner.

Runs the repo's validation gates as subprocesses and fails (exit 1) if any
gate fails — the regression net that used to require typing 17 paths by hand.

    python3 tests/validation/run_battery.py            # FAST tier (~40 s)
    python3 tests/validation/run_battery.py --all      # + the SOLVER tier
    python3 tests/validation/run_battery.py --list     # show the tiers

Tiers (every gate file MUST be listed in exactly one — the runner refuses to
start if a ``tests/validation/*.py`` file is missing from both, so a new gate
cannot be silently left out of the battery):

* FAST — pure python3 + numpy/scipy/matplotlib, no solver binaries, seconds
  each. This is what CI runs on every push. Gates whose local data is absent
  (the ITU digital maps are integral products and cannot ship in-repo) are
  SKIPPED with a reason, not failed.
* SOLVER — need nec2c / openEMS / Elmer / Palace / FastHenry and minutes-to-
  15-minutes each (the release tier). Run with ``--all`` before a release on
  a machine with the backends installed.

python3-only by design (each GATE also runs standalone under freecadcmd where
it applies; the runner itself does not).

Each gate runs with a TMPDIR of its own, /tmp/emstudio_gate_* (Windows: its
temp folder): removed when the gate passes, kept — and named under its FAIL
line — when it does not (``_gate_tmpdir``).
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))

# gate name -> optional requirement checked before running (None = always run)
FAST = {
    "cable": None,
    "cht_setup": None,
    "cosite": None,
    "coverage": None,
    "element_designer": None,
    "fasthenry_guidance": None,
    "foam_vtk_export": None,
    "freq_guard": None,
    "horn": None,
    "lfmf": None,
    "lib_present_platforms": None,
    "litz_noscipy": "pymod:scipy",
    "material_loss": None,
    "palace_radiation": None,
    "openfoam_runner_cancel": None,
    "openfoam_setup": None,
    "p1546": None,
    "p1812": None,
    "p2001": "itu_maps:P2001.npz",
    "p452": "itu_maps:P452.npz",
    "pattern_vtu": None,
    "polarization_math": None,
    "pattern_sweep": None,
    # Real nec2c + nec2++ NaN output must be refused, never read as 0 + j0.
    # Fixture files only — no solver, so CI runs it on every push.
    "nec2_parser_nonfinite": None,
    # The per-load current / power read-out (NEC-2 lumped loads) on real
    # nec2c + nec2++ output: its run-time check, refusals and CSV. Fixture
    # files only — no solver, no FreeCAD — so CI runs it on every push.
    "load_power_parse": None,
    "palace_farfield": None,
    "palace_gpu_plan": None,
    "propagation": None,
    "small_antenna": None,
    "smith": None,
    "dishfeed": None,
    "solid_setup": None,
    "solve_estimate": None,
    # The openEMS grid preflight, pure half (limits, RAM branch, the pasted
    # deck code, solver-process plumbing). Live half: preflight_live_openems.
    "openems_preflight": None,
    # The openEMS lumped load's pure half: the deck's stability guard (a
    # copy of openEMS's time-step formula, pinned to its own printed step),
    # the version rule, the runner's NaN / fault patterns and the per-load
    # read-out. Live half: lumped_load_openems.
    "openems_lumped_guard": None,
    "solver_progress": None,
    # A solver run's timeout and abort fire on a SILENT solver, and Cancel
    # reaches it (stand-in processes; no solver needed).
    "solver_timeout": None,
    "thermal": None,
    "touchstone_export": None,
    "two_port_excitation": None,
    "auto_fine_mesh": None,
    "n_port_smatrix": None,
    "wind_transient": None,
    "ui_attr_collisions": None,
    "solve_confirm_coverage": None,
    "tutorials_doc": None,
    "declared_ports": None,
    "solver_versions": None,
    # The customer's own artefacts, read (C14). Skips honestly on any box
    # without the split install — the path IS the prerequisite.
}

SOLVER = [
    "amr_palace", "antenna_from_selection", "openfoam_bundle", "openfoam_cavity", "openfoam_cht",
    "openfoam_cht_convection",
    "openfoam_cylinder",
    "openfoam_ras_cavity",
    "openfoam_ras_solid",
    "openfoam_solid",
    "openfoam_wind",
    "openfoam_wind_ras",
    "openfoam_wind_transient",
    "bh_elmer", "cavity_palace", "circwaveguide_palace",
    "coax_palace", "coil_inductance_elmer", "curved_wire_nec2",
    "cylcavity_palace", "dipole_nec2",
    "fastsweep_palace",
    "groundplane_868_nec2",
    "heat_ktemp_elmer", "heat_radiation_elmer", "heat_sigma_elmer",
    "induction_elmer", "isolation_nec2", "isolation_openems",
    "horn_openems",
    "ifa_openems",
    "pifa_openems",
    "isolation_patch_openems", "lpda_nec2", "lumped_load_nec2",
    "lumped_load_openems",
    "mmwave_palace", "monopole_nec2",
    "msl_notch_openems", "nec2_connection_check", "open_coil_elmer",
    "palace_dipole_farfield", "palace_gpu_agreement",
    "patch_auto_openems",
    "patch_n78_openems",
    "patch_openems",
    "patch_stl_openems",
    "polarization_nec2",
    "polarization_openems",
    "preflight_live_openems", "solenoid3d_elmer",
    "stl_mesh_openems", "n_port_live_palace",
    "team7_elmer", "two_port_openems", "two_port_palace", "waveguide_palace",
    "waveguide_port_openems", "circ_waveguide_port_openems",
    "coax_probe_waveguide_openems",
    "auto_fine_openems",
    "leave_out_openems",
    "whitney3d_elmer",
    "wire_current_sharing", "wire_fasthenry", "wire_from_solid",
    "wire_junction_nec2", "wpt_elmer",
    "yagi_nec2",
]

_NOT_GATES = {"run_battery", "__init__"}


def _tier_audit():
    """Every tests/validation/*.py file must be tiered exactly once."""
    on_disk = {os.path.splitext(f)[0] for f in os.listdir(_HERE)
               if f.endswith(".py")} - _NOT_GATES
    tiered = set(FAST) | set(SOLVER)
    missing = sorted(on_disk - tiered)
    stale = sorted(tiered - on_disk)
    dupes = sorted(set(FAST) & set(SOLVER))
    # The FreeCAD-routing sets are tier-audited too: a FAST name in either
    # would silently slow CI-mirroring runs, and overlap would make the
    # routing ambiguous. ⚠ Audited against files ON DISK — the free export
    # strips Pro-only gates from the tiers but not from these sets, so a
    # Pro-only name (system_match_nec2, array_nec2) is legitimately absent
    # in the public repo and must not fail its battery.
    fc_present = (NEEDS_FREECAD | WANTS_FREECAD) & on_disk
    if not fc_present <= set(SOLVER):
        raise SystemExit("run_battery tier audit FAILED: NEEDS_FREECAD/"
                         "WANTS_FREECAD name(s) not in the SOLVER tier: {0}".format(
                             sorted(fc_present - set(SOLVER))))
    if not WANTS_FREECAD.isdisjoint(NEEDS_FREECAD):
        raise SystemExit("run_battery tier audit FAILED: in both FreeCAD "
                         "sets: {0}".format(sorted(WANTS_FREECAD & NEEDS_FREECAD)))
    if missing or stale or dupes:
        msgs = []
        if missing:
            msgs.append("gate files not tiered (add to FAST or SOLVER in "
                        "run_battery.py): {0}".format(missing))
        if stale:
            msgs.append("tiered names with no file: {0}".format(stale))
        if dupes:
            msgs.append("in both tiers: {0}".format(dupes))
        raise SystemExit("run_battery tier audit FAILED: " + "; ".join(msgs))


#: Requirements for SOLVER-tier gates. A gate that needs a backend the box may
#: not have belongs HERE, not in an `if missing: print("PASSED"); return 0`
#: inside itself.
#:
#: WHY: the four openEMS gates used to self-skip and return 0, so the battery
#: printed "ok" and a standalone run printed "GATE PASSED" — on a box with no
#: openEMS, four gates reported success while testing nothing, and because
#: freecadcmd drops print() on exit the exit code was the ONLY signal a caller
#: saw. Found 2026-08-05 while proving the gates really ran at home; it took a
#: separate probe of find_openems_python() under freecadcmd to tell a pass from
#: a skip, which is precisely the question a gate is supposed to answer itself.
#: Declared here, the battery says "skip" honestly, and running one BY HAND
#: fails loudly when the backend is absent — correct, because you asked for it.
SOLVER_REQS = {
    "n_port_live_palace": "palace",
    "palace_dipole_farfield": "palace",
    # ⚠ Needs a GPU-LINKED Palace *and* a matching GPU — which on the
    # reference box is the side build at ~/opt/palace-hip, NOT the resolved
    # ~/opt/palace. find_gpu_palace() probes for it; a skip here on a
    # GPU-equipped machine means the side build went missing, and the skip
    # reason says so rather than printing a pass that proved nothing.
    "palace_gpu_agreement": "palace_gpu",
    "openfoam_cavity": "openfoam",
    "openfoam_cylinder": "openfoam",
    "openfoam_bundle": "openfoam",
    "openfoam_wind": "openfoam",
    "openfoam_cht": "openfoam",
    "openfoam_cht_convection": "openfoam",
    "openfoam_wind_transient": "openfoam",
    "patch_openems": "openems_python",
    "msl_notch_openems": "openems_python",
    "patch_auto_openems": "openems_python",
    "patch_n78_openems": "openems_python",
    "patch_stl_openems": "openems_python",
    "polarization_openems": "openems_python",
    "two_port_openems": "openems_python",
    "waveguide_port_openems": "openems_python",
    "circ_waveguide_port_openems": "openems_python",
    "coax_probe_waveguide_openems": "openems_python",
    "auto_fine_openems": "openems_python",
    # ⚠ These five were tiered SOLVER but never declared a backend, so on a box
    # without the solver they returned 0 from their own skip branch and the
    # battery printed "ok". A gate that reports a pass it did not earn is worse
    # than one that is missing. Declared here, the battery says "skip".
    "horn_openems": "openems_python",
    "ifa_openems": "openems_python",
    "pifa_openems": "openems_python",
    "isolation_openems": "openems_python",
    "isolation_patch_openems": "openems_python",
    "stl_mesh_openems": "openems_python",
    "preflight_live_openems": "openems_python",
    # 37 small openEMS runs (one at a time, 8 threads) — the anchors, the
    # guard, the refusals, two microstrip fixtures; FreeCAD throughout
    # (NEEDS_FREECAD).
    "lumped_load_openems": "openems_python",
    "openfoam_solid": "openfoam",
    "openfoam_ras_cavity": "openfoam",
    "openfoam_ras_solid": "openfoam",
    "openfoam_wind_ras": "openfoam",
}


def freecad_v11_mod_dir():
    """The customer FreeCAD's user ``Mod`` directory on THIS platform, or None:
    26.3's (``v26-3``) where it exists, else 1.1's (``v1-1``) - and never a
    folder whose ``EMStudio`` is a LINK to the source tree (the home box's
    v26-3 since 2026-12-30; see the end of this function). The name is
    from when 1.1 was the only versioned folder; three callers import it.

    ⚠⚠ THREE branches, because ``os.name`` is ``"posix"`` on macOS AND Linux —
    the trap this project has already shipped once (Solver Setup told macOS
    users to run ``sudo apt install``). Getting it wrong here is quieter and
    worse: the gate that reads the customer's install simply SKIPS, and an
    install rots unwatched. It did: the Windows work box's copy sat at v1.0.0,
    **ten releases** behind, with every gate on the box green, because this
    path was hard-coded to the Linux layout (found 2026-08-27).

    ⛳ Ground truth, not memory: the Windows root is what FreeCAD 1.1's own
    ``getUserAppDataDir()`` returned on the work box —
    ``C:\\Users\\<user>\\AppData\\Roaming\\FreeCAD\\v1-1\\``. The Linux root is
    the documented split install this repo's CLAUDE.md describes and the home
    box runs. **The macOS root is FreeCAD's documented location but has NOT
    been verified on a Mac from here** — which is exactly why this returns the
    first candidate that EXISTS rather than asserting one: a wrong guess makes
    the gate skip honestly, never fail confusingly or read the wrong tree.

    Callers: the ``freecad_mod:`` requirement kind below, the
    ``installed_copy`` gate, and ``tools/check_installed.py`` — all three
    resolve through THIS function so a layout change moves one line, not
    three. (``installed_copy`` is Pro-only and cannot be imported from here;
    the dependency deliberately points this way.)
    """
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        roots = [os.path.join(home, "Library", "Application Support", "FreeCAD")]
    elif os.name == "nt":
        roots = [os.path.join(os.environ.get("APPDATA")
                              or os.path.join(home, "AppData", "Roaming"),
                              "FreeCAD")]
    else:
        roots = [os.path.join(home, ".local", "share", "FreeCAD")]
    # The NEWEST versioned folder that exists wins: FreeCAD 26.3 (the tooling
    # default since 2026-12-06) keeps its add-ons in v26-3 — on Linux it
    # copied every 1.1 add-on there on its first start, and from then on the
    # Add-on Manager updates THAT copy, so watching v1-1 alone would watch a
    # copy nobody refreshes. A box with no 26.3 yet (no v26-3 folder) still
    # reads v1-1, so its install is not dropped from the watch.
    # ...and of those, one that HOLDS an EMStudio beats one that does not: a
    # v26-3/Mod with no EMStudio in it (26.3 started once, nothing copied)
    # beside the real install in v1-1 must not make the gate skip.
    found = [os.path.join(root, ver, "Mod") for root in roots
             for ver in ("v26-3", "v1-1")
             if os.path.isdir(os.path.join(root, ver, "Mod"))]
    # A LINK is never a customer copy: since 2026-12-30 (AJ: the latest
    # FreeCAD is what everything runs through) the home box's v26-3 holds the
    # live source tree as a symlink, and the Add-on Manager's own install -
    # the customer's view - lives in v1-1. Reading the link would compare the
    # working tree with itself: a gate that cannot fail. So a folder whose
    # EMStudio is a link is passed over, for the copy check AND as the
    # nothing-found fallback.
    # islink alone misses a Windows JUNCTION (not a symlink to Python), which
    # is what the same layout would be there: so also ask where the folder
    # really is, and whether that is this very tree.
    _tree = os.path.realpath(os.path.join(os.path.dirname(
        os.path.abspath(__file__)), os.pardir, os.pardir))

    def _dev_link(mod):
        p = os.path.join(mod, "EMStudio")
        return os.path.islink(p) or (
            os.path.isdir(p) and os.path.realpath(p) == _tree)
    for cand in found:
        if os.path.isdir(os.path.join(cand, "EMStudio")) and not _dev_link(cand):
            return cand
    found = [cand for cand in found if not _dev_link(cand)]
    return found[0] if found else None


def _requirement_missing(req):
    """Return a skip reason if the requirement is unavailable, else None."""
    if req is None:
        return None
    kind, _, arg = req.partition(":")
    if kind == "openems_python":
        sys.path.insert(0, _ROOT)
        try:
            from emstudio.setup.solvers import find_openems_python
            if find_openems_python() is None:
                return ("no openEMS python environment — set "
                        "EMSTUDIO_OPENEMS_PYTHON, or install openEMS with its "
                        "venv beside the binary")
        finally:
            sys.path.pop(0)
        return None
    if kind == "openfoam":
        sys.path.insert(0, _ROOT)
        try:
            from emstudio.setup import openfoam as _of
            info = _of.find_openfoam()
            if not info.found:
                return ("no OpenFOAM — install it from Solver Setup "
                        "(Windows: ESI's native build, no admin needed)")
            if not info.usable:
                return ("OpenFOAM found but NOT usable: {0} — {1}".format(
                    info.describe(), _of.status_note() or "probe unhappy"))
        finally:
            sys.path.pop(0)
        return None
    if kind == "freecad_mod":
        # A subdirectory of the customer FreeCAD's user Mod dir, resolved PER PLATFORM
        # (see freecad_v11_mod_dir). Replaces a hard-coded Linux `path:` that
        # made installed_copy skip silently on Windows and macOS — the reason
        # a ten-releases-stale install went unnoticed. The gate resolves
        # through the same function, so the requirement and the gate cannot
        # disagree about where the install is.
        mod = freecad_v11_mod_dir()
        if mod is None:
            return ("no FreeCAD 26.3 or 1.1 user Mod directory for this platform "
                    "({0}) — the split install is not set up on this box"
                    .format(sys.platform))
        target = os.path.join(mod, arg)
        if not os.path.isdir(target):
            return "no {0} on this box".format(target)
        return None
    if kind == "path":
        # Generic filesystem prerequisite (first user: installed_copy, which
        # reads the Add-on-Manager install — a directory only boxes with the
        # split install have). Declared HERE in the same commit as its first
        # user, because f95129d proved a kind can be declared without being
        # handled and the tier audit will not notice.
        import os as _os
        if not _os.path.isdir(_os.path.expanduser(arg)):
            return "no {0} on this box".format(arg)
        return None
    if kind == "palace":
        # ⚠ This kind was DECLARED (n_port_live_palace, f95129d) before it was
        # HANDLED — `--all` died mid-battery on "unknown requirement kind:
        # palace" the moment the plan reached that gate. The audit below only
        # guards tier membership, not requirement kinds, so keep this branch.
        sys.path.insert(0, _ROOT)
        try:
            from emstudio.setup.solvers import find_backend
            if not find_backend("palace").found:
                return "no Palace — install it from Solver Setup"
        finally:
            sys.path.pop(0)
        return None
    if kind == "palace_gpu":
        sys.path.insert(0, _ROOT)
        try:
            from emstudio.setup import accel
            path = accel.find_gpu_palace()
            if not path:
                return ("no GPU-linked Palace (the resolved install is "
                        "CPU-only and no palace-hip/-cuda sibling exists) — "
                        "build one per docs/PALACE_GPU_BUILD.md")
            if not accel.accel_report(path)["gpu_usable"]:
                return ("GPU-linked Palace at {0} but no matching GPU on "
                        "this machine".format(path))
        finally:
            sys.path.pop(0)
        return None
    if kind == "pymod":
        # A FAST gate whose comparison NEEDS a python module (litz_noscipy
        # compares the SciPy-less fallback against the exact SciPy kernel).
        # Declared here so the battery reports an honest "skip" where the
        # gate used to print a vacuous pass from its own skip branch — the
        # same shape as the eight FreeCAD self-skippers below. Standalone,
        # the gate itself now FAILS loudly instead.
        import importlib.util
        if importlib.util.find_spec(arg) is None:
            return ("python module {0!r} not importable in this interpreter "
                    "- the gate compares against it and cannot run".format(arg))
        return None
    if kind == "itu_maps":
        sys.path.insert(0, _ROOT)
        try:
            from emstudio.coverage import itu_maps
            if itu_maps.find_npz(arg) is None:
                return ("ITU maps not installed ({0}) — integral products, "
                        "never bundled; install_*_maps() once".format(arg))
        finally:
            sys.path.pop(0)
        return None
    raise SystemExit("unknown requirement kind: {0}".format(req))


#: SOLVER gates whose MAIN path does `import FreeCAD` — under the python3
#: battery every one of them dies in 0.2 s with ModuleNotFoundError, which is
#: what the FIRST complete `--all` run (2026-08-23) found: the runner had been
#: crashing at n_port_live_palace's requirement since f95129d, and that crash
#: was MASKING ten gates the python3 runner can never execute. They are routed
#: through freecadcmd + tests/run_gate.py (the shim that keeps their print()
#: output and exit codes alive), and SKIP honestly when freecadcmd is absent.
NEEDS_FREECAD = {
    "dipole_nec2", "isolation_nec2", "monopole_nec2",
    # Builds real documents (whip, dipole, arc) and runs the NEC-2 engine
    # find_backend resolves — nec2c, or nec2++ on Windows; the gate passes
    # on both (2026-10-20) — on the product's decks and its own hand-written
    # ones. FreeCAD throughout.
    "lumped_load_nec2",
    # Builds documents (a dipole + shield, a T top hat, a choke) and runs
    # the NEC-2 engine (nec2c or nec2++) on the product's decks and on hand
    # decks written here.
    "wire_junction_nec2",
    # Executes tutorial 40's own drawing block out of docs/TUTORIALS.md in a
    # FreeCAD document and runs the NEC-2 engine on it (and on two
    # comparison drawings).
    "groundplane_868_nec2",
    # Draws a turnstile (twice, opposite phases) and one dipole; three NEC-2
    # solves through the product.
    "polarization_nec2",
    # Builds documents (near-miss wires, whips a hair off the ground, a 40 m
    # vertical) and runs the NEC-2 engine (nec2c or nec2++) — under a
    # timeout, and a memory cap on POSIX only (Windows has none: see the
    # gate's _Nec.run) — on the product's decks and on hand decks written
    # here.
    "nec2_connection_check",
    "msl_notch_openems", "patch_auto_openems", "patch_n78_openems",
    "patch_openems",
    # Draws a crossed dipole and the tutorial patch, two live FDTD runs.
    "polarization_openems",
    "patch_stl_openems", "two_port_openems", "waveguide_port_openems",
    # A pipe, a port face and three product runs: needs FreeCAD throughout.
    "circ_waveguide_port_openems",
    # Tutorial 43's blocks, built and solved four times: FreeCAD throughout.
    "coax_probe_waveguide_openems",
    "auto_fine_openems",
    # Leave Out of Simulation, FreeCAD's Suppress, idle air and the port
    # fix, at the deck: documents and PartDesign bodies, nothing solved (no
    # openEMS needed — in this tier only because it needs FreeCAD).
    "leave_out_openems",
    "n_port_live_palace",
    # ⚠ These eight SELF-SKIP under python3 with exit 0 — `--all` printed
    # "ok" for runs that tested NOTHING (the 2026-08-05 defect class, found
    # again by the 2026-08-23 Gate-B audit). Their whole body needs FreeCAD,
    # so they belong here: an honest battery skip when freecadcmd is absent
    # beats a vacuous pass every time.
    "lpda_nec2", "yagi_nec2", "antenna_from_selection",
    "curved_wire_nec2", "solenoid3d_elmer", "stl_mesh_openems",
    "horn_openems", "ifa_openems", "pifa_openems",
    # Builds its decks from the shipped patch template, so FreeCAD throughout.
    "preflight_live_openems",
    # Builds documents (strip and bar dipoles, a microstrip) and runs them
    # through the product's writer and runner — FreeCAD throughout.
    "lumped_load_openems",
}

#: SOLVER gates that RUN under python3 but carry a FreeCAD-only template half
#: ("Gate B/C") that silently self-skips there — the half no automated runner
#: had EVER exercised (2026-08-23 audit). Routed through freecadcmd +
#: run_gate.py when freecadcmd exists so --all exercises the template half;
#: fall back to python3 (Gate A only, with the gate's own honest "Gate B
#: skipped" line) when it does not — never skip outright, unlike
#: NEEDS_FREECAD, because half a gate is better than none.
WANTS_FREECAD = {
    "amr_palace", "cavity_palace", "circwaveguide_palace", "coax_palace",
    "cylcavity_palace", "fastsweep_palace", "waveguide_palace",
    "induction_elmer", "wpt_elmer",
    "wire_from_solid",          # partial FreeCAD tiers
}

#: Per-gate SOLVER timeouts where the default is structurally too small.
#: Measured 2026-08-23 on the reference box, unloaded: openfoam_solid ~75 min
#: (two solves, 12000 + 8000 iterations), openfoam_bundle ~40 min (five
#: rungs), openfoam_cht_convection ~35 min. The first complete `--all` killed
#: all three at the 1800 s default while they also fought each other for
#: cores. A timeout below a gate's honest unloaded runtime is not a timeout,
#: it is a scheduled failure.
SLOW_GATES_TIMEOUT_S = {
    "openfoam_solid": 7200.0,
    "openfoam_bundle": 5400.0,
    "openfoam_cht_convection": 5400.0,
    # One ~3 h RAS solve (measured 2026-08-23) — the turbulent-regime anchor.
    "openfoam_ras_solid": 14400.0,
    # One ~3 h serial URANS shedding solve (38.5k steps, 19.2k cells; the
    # 4-rank dev run measured 2026-08-24 — serial budgeted at ~3x that).
    "openfoam_wind_ras": 21600.0,
    # Measured 1622 s unloaded on the v1.12.0 `--all` — only 11% inside the
    # 1800 s default, so it dies the moment the box is doing anything else. It
    # did exactly that on 2026-09-23, killed at 1800.1 s in both of two
    # concurrent runs. Margin that thin is a scheduled failure, not a timeout.
    "palace_dipole_farfield": 3600.0,
    # 37 openEMS runs one at a time: measured 878-905 s wall on 8 threads in
    # the review round's final runs (FreeCAD 0.21.2 and 1.1.4) on the
    # 128-core home box, 2026-10-21 and -25 (the build's 31-run version took
    # 685-741 s). The 1800 s default is ~2x that — too thin for a busy box
    # or a slower CPU (the timeout trap above), so 5400 s, ~6x.
    "lumped_load_openems": 5400.0,
}


#: Where each gate's own temp folder is made (see _gate_tmpdir). ⚠ SHORT on
#: purpose, and /tmp on macOS too: names under TMPDIR reach programs with
#: fixed-size name buffers. nec2c 1.3.1 refuses an -i/-o file name longer than
#: 75 characters (measured 2026-11-13: 75 solved, 76 "Input file name too
#: long"), and lpda_nec2 and yagi_nec2 handed it ABSOLUTE names 33 characters
#: past TMPDIR until that day — under a 65-character TMPDIR both failed. They
#: pass basenames now, like every other nec2c run; the budget below keeps a
#: gate written that way inside the limit regardless. "/tmp/emstudio_gate_
#: XXXXXXXX" is 27; macOS's own temp folder (/var/folders/…/T) is ~49 by
#: itself. None on Windows, which has no /tmp: its temp folder is used.
GATE_TMP_PARENT = None if os.name == "nt" else "/tmp"

#: A gate's TMPDIR on Linux and macOS is at most this long (75 - 33: nec2c's
#: limit less what such a gate adds) — checked by smoke.
GATE_TMPDIR_MAX_CHARS = 42


def _gate_tmpdir():
    """A new, empty folder to be ONE gate's TMPDIR, or None.

    WHY (2026-11-13): gates make their files through tempfile and most never
    remove them — one FAST run left 15 folders in /tmp, one ``--all`` 160
    (11 GB, 10 GB of it openEMS's run folders) and Open MPI's runtime files
    beside them. main() runs each gate with a folder of its own: removed when
    the gate PASSES, kept when it fails (what the failure wrote is evidence;
    main() prints where). None when no folder can be made: the gate then runs
    as it always did. ⚠ On Windows only what reads TMPDIR lands there —
    Python's tempfile does, first; most Windows programs take TMP/TEMP, which
    this leaves alone.
    """
    import tempfile
    parent = GATE_TMP_PARENT
    if parent and not os.path.isdir(parent):
        parent = None               # tempfile's own choice, as before
    try:
        return tempfile.mkdtemp(prefix="emstudio_gate_", dir=parent)
    except OSError:
        return None


def _run_gate_in_own_tmp(name, timeout_s, run=None):
    """:func:`_run_gate` with a TMPDIR of the gate's own (:func:`_gate_tmpdir`).

    ``(rc, seconds, transcript, kept)``: ``kept`` is the folder when the gate
    did not pass (a FAIL or a TIMEOUT — left in place, with what the gate
    wrote), else None (removed, or never made). ``run`` stands in for
    :func:`_run_gate` in smoke's check of this rule.
    """
    run = run or _run_gate
    tmp = _gate_tmpdir()
    rc, dt, out = run(name, timeout_s, tmpdir=tmp)
    if tmp is None or rc != 0:
        return rc, dt, out, tmp
    import shutil
    # ignore_errors: what the gate made undeletable (a read-only folder; on
    # Windows a read-only file) stays behind, which is what every gate's
    # files did before; a removal error must never turn a PASS red.
    shutil.rmtree(tmp, ignore_errors=True)
    return rc, dt, out, None


def _run_gate(name, timeout_s, tmpdir=None):
    """Run one gate: ``(returncode, seconds, transcript)``.

    ``tmpdir``, when given, is the gate's TMPDIR. None leaves the environment
    as it always was — a caller that sets TMPDIR itself and reads what each
    gate leaves there (a record kit) keeps working unchanged.
    """
    path = os.path.join(_HERE, name + ".py")
    timeout_s = SLOW_GATES_TIMEOUT_S.get(name, timeout_s)
    t0 = time.time()
    # Force UTF-8 on the child's stdout. Without it a gate's exit code depends
    # on WHICH SHELL launched the battery: gates print arrows and "±", and on
    # Windows a child inheriting a cp1252 console dies with
    # "'charmap' codec can't encode character '→'" — a UnicodeEncodeError
    # that reads exactly like a physics failure. Measured 2026-08-05:
    # element_designer passed from PowerShell and failed from Git Bash, at the
    # SAME commit. A gate must report on the code, not on the terminal.
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if tmpdir:
        env["TMPDIR"] = tmpdir
    import shutil
    if name in NEEDS_FREECAD or (name in WANTS_FREECAD
                                 and shutil.which("freecadcmd")):
        # NEEDS_FREECAD availability was already checked in main() (a missing
        # freecadcmd is an honest SKIP there, per the SOLVER_REQS
        # philosophy); WANTS_FREECAD upgrades to freecadcmd only when it is
        # actually present.
        argv = [shutil.which("freecadcmd"),
                os.path.join(_ROOT, "tests", "run_gate.py"), path]
    else:
        argv = [sys.executable, path]
    try:
        proc = subprocess.run(argv, cwd=_ROOT,
                              capture_output=True, text=True, env=env,
                              encoding="utf-8", errors="replace",
                              timeout=timeout_s)
        rc, out = proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired:
        rc, out = -1, "TIMEOUT after {0:.0f}s".format(timeout_s)
    return rc, time.time() - t0, out


#: A gate's executed-check lines. Every gate in this directory prints one line
#: per check — "  ok    <what>" on a pass, "  FAIL <what>" in one of a few
#: spellings on a failure (see any gate's check()) — so counting them measures
#: COVERAGE rather than exit status.
#: ⚠ FAIL takes ANY whitespace after it, not two (2026-09-25). 21 gates print
#: failures as "  FAIL - <what>" or "  FAIL <what>" — one space — so until then
#: a FAILED check was missing from a red run's count: the counter could see a
#: gate pass but not what it failed. ok/PASS keep the two-space rule; every
#: gate's ok line already meets it, and "  ok <word>" in narrative text must
#: not start counting. smoke's _every_check_line_is_countable renders every
#: gate's ok AND FAIL line through this regex, so a new format cannot drift.
_CHECK_LINE_RE = re.compile(r"^\s*(?:(?:ok|PASS)\s\s|FAIL\s)", re.M)

#: Gates that legitimately report COVERAGE as a summary line rather than one
#: line per check. Counting zero for these is a formatting fact, not a
#: vacuity finding - so they are named here instead of being warned about
#: every run. ⚠ Adding a name here SILENCES the zero-coverage warning for that
#: gate: only do it after reading the gate and confirming it really does state
#: its coverage some other way.
#: EMPTY since 2026-10-20. Its one member, solve_confirm_coverage, printed
#: only a summary, so every FAST total counted one gate fewer than ran
#: ("across 56 gate(s)" for 57 on AJ's checkout, 2026-10-19), and a run of it
#: that checked nothing would never have been warned about. It now prints one
#: counted line per check. Kept (empty) because smoke's count-format audit
#: and the zero-check warning below both read it: a gate that cannot print
#: per-check lines has a place to be declared, with its reason, instead of a
#: silent special case.
SUMMARY_COVERAGE_GATES = set()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--all", action="store_true",
                    help="also run the SOLVER tier (needs the backends)")
    ap.add_argument("--list", action="store_true", help="list tiers and exit")
    ap.add_argument("--fast-timeout", type=float, default=300.0)
    ap.add_argument("--solver-timeout", type=float, default=1800.0)
    args = ap.parse_args(argv)

    _tier_audit()
    if args.list:
        for name in sorted(FAST):
            req = FAST[name]
            print("FAST    {0}{1}".format(name,
                  "  [needs {0}]".format(req) if req else ""))
        for name in SOLVER:
            print("SOLVER  {0}".format(name))
        return 0

    plan = [(n, FAST[n], args.fast_timeout) for n in sorted(FAST)]
    if args.all:
        plan += [(n, SOLVER_REQS.get(n), args.solver_timeout) for n in SOLVER]

    print("EMStudio validation battery — {0} gate(s), tier: {1}".format(
        len(plan), "FAST+SOLVER" if args.all else "FAST"))
    failures, skips = [], []
    counts = {}
    t_start = time.time()
    for name, req, timeout_s in plan:
        reason = _requirement_missing(req)
        if reason is None and name in NEEDS_FREECAD:
            import shutil
            if not shutil.which("freecadcmd"):
                reason = ("gate imports FreeCAD and no freecadcmd is on "
                          "PATH — run on a machine with FreeCAD installed")
        if reason:
            skips.append(name)
            print("  skip  {0:<24s} — {1}".format(name, reason))
            continue
        rc, dt, out, kept = _run_gate_in_own_tmp(name, timeout_s)
        # ⚠⚠ COUNT WHAT THE GATE ACTUALLY EXECUTED, and print it on the PASS
        # line too. Until 2026-08-29 this branch printed only a name and a time,
        # and the child's stdout was kept ONLY in the failure branch — so the
        # battery discarded, on every green run, the single piece of evidence
        # that distinguishes a gate which checked 59 things from one which
        # checked none and printed its own PASS banner. (That gate,
        # antenna_from_selection, read 118 here until 2026-09-25: run_gate.py
        # delivered every freecadcmd-routed transcript twice, and this counter
        # read both copies. A count is only as honest as the stream it reads.)
        # An audit found 32 gates
        # of the second kind. A count is not a guarantee, but it is a number a
        # human can read and a future check can compare against: a gate whose
        # executed count silently drops is the shape this project keeps paying
        # for. Read the coverage, never the exit code.
        n_exec = len(_CHECK_LINE_RE.findall(out or ""))
        counts[name] = n_exec
        if rc == 0:
            print("  ok    {0:<24s} {1:6.1f}s  {2:>4d} checks".format(
                name, dt, n_exec))
        else:
            failures.append(name)
            print("  FAIL  {0:<24s} {1:6.1f}s (rc={2})".format(name, dt, rc))
            tail = [l for l in out.splitlines() if l.strip()][-12:]
            # The gate's own FAIL lines first — each carries its check's
            # DETAIL (the measured values), and a gate that prints dozens of
            # lines after a failure pushes it out of the last 12: on 11-14
            # CI showed only "FAILED 1 check(s): <label>" for
            # openfoam_runner_cancel, and why it failed was gone with the
            # runner. Capped, so a gate failing everywhere cannot flood the
            # log; a line the tail shows anyway is not repeated.
            fails = [l for l in out.splitlines()
                     if re.match(r"^\s*FAIL\s", l) and l not in tail][:10]
            for line in fails + tail:
                print("        | " + line)
            if kept:
                # Inside the "        | " block on purpose: battery_proof's
                # report copies a FAIL line and the block under it, so the
                # folder is named wherever the failure is.
                print("        | temp folder kept: " + kept)
    print("-" * 60)
    if counts:
        lean = sorted(n for n, c in counts.items()
                      if c == 0 and n not in SUMMARY_COVERAGE_GATES)
        print("executed checks: {0} across {1} gate(s)".format(
            sum(counts.values()), len([c for c in counts.values() if c])))
        if lean:
            print("⚠ gates that printed ZERO per-check lines — read them, "
                  "they may be checking nothing: {0}".format(lean))
    print("{0} ok, {1} failed, {2} skipped in {3:.1f}s".format(
        len(plan) - len(failures) - len(skips), len(failures), len(skips),
        time.time() - t_start))
    if failures:
        print("BATTERY FAILED: {0}".format(failures))
        return 1
    print("BATTERY PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
