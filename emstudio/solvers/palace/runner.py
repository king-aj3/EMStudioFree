# SPDX-License-Identifier: LGPL-2.1-or-later
"""Palace pipeline: Prepare -> Mesh -> Solve -> Results.

Eigenmode was the first analysis; the module also runs driven S-parameter
sweeps (``run_waveguide``, ``run_waveguide_brep``, ``run_coax``) and reads the
far-field pattern back off the driven run — see :func:`_read_farfields`.

⚠⚠ **A pattern only comes back when the CONFIG asked Palace for one, and no
bundled template asks yet.** Palace writes ``farfield-rE.csv`` only where
``Boundaries.Postprocessing.FarField`` sits on an absorbing (open) boundary.
``writer.radiation_boundaries`` builds exactly that block and NOTHING calls it:
all three config builders tag the whole outer boundary PEC, and a closed metal
box correctly radiates nothing. So on the shipped waveguide/coax geometries
this read-back finds no file and the result carries no pattern.

⚠ This docstring claimed the read-back unconditionally from v1.10.0 until
2026-08-29, while the runner in fact never read a far field at all — the list
it collected into was assigned and never used. The runner half is real now; the
writer half (an open-domain driven config) is still missing, so until it lands
a Palace pattern cannot reach the results dialog from a bundled template. Do
not restate the unconditional claim here without checking the writer first.

Pipeline::

    msh    = gmsh_box.mesh_box(size_mm, workdir)      # 3-D tet mesh (msh2.2)
    config = writer.build_eigenmode_config(...)        # config.json
    palace -np 1 config.json                           # solve
    modes  = parser.parse_eigenvalues(postpro/eig.csv) # results

Palace is invoked through its MPI wrapper (``palace -np N config.json``);
the binary is resolved via ``emstudio.setup.solvers.find_backend("palace")``.
FreeCAD-free ``run_cavity`` for gates; ``run`` for the FreeCAD analysis.
"""
from __future__ import annotations

import math
import os

from emstudio.meshing import gmsh_box, gmsh_brep, gmsh_coax
from emstudio.setup import solvers as solver_setup
from emstudio.solvers import progress
from emstudio.solvers.base import SOLVE_LIMIT, SolverError, SolverJob, make_workdir

from . import parser, writer

_SOLVE_TIMEOUT_S = SOLVE_LIMIT   # the user's limit (was a fixed 1 h)
_C0 = 299792458.0




def _ceed_backend_of(device, info=None, line_callback=None):
    """The ``Solver.Backend`` string for this run, or "" to let Palace choose.

    ⚠⚠ THIS EXISTS BECAUSE EMStudio's OWN GPU PATH ABORTED WITHOUT IT, and the
    abort stayed invisible until somebody ran the PRODUCT rather than a
    hand-written config. Palace defaults to ``/gpu/hip/magma`` on HIP, but MAGMA
    cannot target gfx1100 at all — its VALID_GFXS list stops at gfx1033 — so a
    working RDNA3 build must be made without MAGMA, and Palace's default then
    names a backend that is not there::

        Backend not currently compiled: /gpu/hip/magma

    ⚠ Returns "" unless the default is PROVABLY missing. A literal backend would
    abort on a CPU-only or NVIDIA machine and would discard the tuned backend on
    a CDNA card where MAGMA works, so this must stay a probe of the installed
    binary and never a constant.
    """
    if device != "GPU":
        return ""
    from emstudio.setup import accel

    path = getattr(info, "path", None) if info else None
    if not path:
        return ""
    override = accel.ceed_backend_override(path, accel.solver_gpu_backend(path))
    if override and line_callback is not None:
        line_callback(
            "EMStudio: this Palace build has no MAGMA, which is what it would "
            "choose by default - using %s instead (measured to reproduce the "
            "CPU result exactly)." % override)
    return override


def _device_of(solver, info=None, line_callback=None):
    """"CPU" or "GPU" for the MFEM device, from the solver object.

    Defaults to CPU when the solver is absent or the property predates this
    release — an unknown device must never silently become GPU, because a GPU
    request on a CPU-only Palace build is a fallback the user will not notice.
    """
    d = str(getattr(solver, "Device", "CPU") or "CPU").upper()
    if d != "GPU":
        return "CPU"
    # ⚠⚠ A GPU REQUEST WE CANNOT HONOUR MUST NOT PASS SILENTLY. Palace decides
    # GPU support at COMPILE time: a CPU-only build accepts Device=GPU, notes
    # the fallback in its own log where nobody reads it, and solves on the CPU.
    # The user then believes their GPU was used. That is precisely the defect
    # class v1.4.0 was released to remove, so it is not being reintroduced by
    # the feature that adds GPU support.
    from emstudio.setup import accel
    rep = accel.accel_report(getattr(info, "path", None) if info else None)
    if rep["gpu_usable"]:
        return "GPU"
    if line_callback is not None:
        line_callback("EMStudio: GPU requested but NOT available - %s "
                      "Running on CPU." % rep["why"])
    return "CPU"


def palace_argv(info, cfg_name, solver=None):
    """Build the ``palace`` command line from the solver object's settings.

    ⚠⚠ **This used to be hard-coded ``-np 1``** — every Palace solve this
    project has ever run used ONE core, on machines with dozens. FEM assembly
    and the linear solve both parallelise, so that was the single largest
    avoidable cost in the product.

    ``MPIRanks = 0`` means AUTO. Auto deliberately leaves headroom rather than
    taking every core: Palace is memory-hungry per rank, the box is usually
    also running FreeCAD, and an oversubscribed run is SLOWER than a serial one
    because the ranks contend. Half the cores, at least 1, capped at 16 — past
    that, FEM scaling is usually bounded by memory bandwidth, not cores.

    ⚠ Threads MULTIPLY ranks. ``-nt`` is passed through only when the user
    asked for more than 1, so a default run cannot accidentally oversubscribe.
    """
    ranks = int(getattr(solver, "MPIRanks", 1) or 0)
    if ranks <= 0:
        try:
            cores = os.cpu_count() or 1
        except Exception:
            cores = 1
        ranks = max(1, min(16, cores // 2))
    argv = [info.path, "-np", str(ranks)]
    threads = int(getattr(solver, "OMPThreads", 1) or 1)
    if threads > 1:
        argv += ["-nt", str(threads)]
    argv.append(cfg_name)
    return argv


def _estimate_target_ghz(size_mm, eps_r=1.0):
    """Rough TE101-ish frequency (GHz) for the shift-invert target.

    Uses the two largest box dimensions (the fundamental has one node across
    each). Only needs to be in the right ballpark to seed the eigensolver.
    """
    dims_m = sorted(s * 1e-3 for s in size_mm)
    a, d = dims_m[-1], dims_m[-2]  # two largest
    f = (_C0 / (2.0 * math.sqrt(eps_r))) * math.sqrt((1.0 / a) ** 2 + (1.0 / d) ** 2)
    return f / 1e9


def run_cavity(size_mm, n_modes=8, order=2, elem_mm=None, eps_r=1.0, mu_r=1.0,
               loss_tan=0.0, target_ghz=None, workdir=None, line_callback=None,
               mesh_refinement=0, refinement_tol=0.01, solver=None):
    """Solve the resonant modes of a rectangular PEC cavity. Returns EigenModeResult.

    :param size_mm: (dx, dy, dz) cavity dimensions in mm.
    :param order: FEM polynomial order. 2 is the default (well under 1% on a
        coarse tet mesh, and much faster than 3 — the order-3 geometric
        multigrid preconditioner setup dominates wall-clock); raise to 3-4 for
        spectral-quality accuracy.
    :param mesh_refinement: AMR iterations (0 = off; adaptive refinement re-solves
        on a mesh refined where the error indicator is largest).
    """
    import time

    t0 = time.time()
    workdir = _prepare_workdir(workdir)
    msh = gmsh_box.mesh_box(size_mm, workdir, elem_mm=elem_mm,
                            line_callback=line_callback)
    if target_ghz is None:
        target_ghz = _estimate_target_ghz(size_mm, eps_r) * 0.95  # just below the fundamental
    return _solve_eigenmodes(
        msh, workdir, t0, n_modes=n_modes, order=order, eps_r=eps_r, mu_r=mu_r,
        loss_tan=loss_tan, target_ghz=target_ghz,
        extra_meta={"size_mm": tuple(size_mm)}, line_callback=line_callback,
        mesh_refinement=mesh_refinement, refinement_tol=refinement_tol, solver=solver)


def run_cavity_brep(brep_path, target_ghz, n_modes=8, order=2, eps_r=1.0, mu_r=1.0,
                    loss_tan=0.0, elem_mm=None, workdir=None, line_callback=None,
                    mesh_refinement=0, refinement_tol=0.01, solver=None):
    """Solve the resonant modes of a general PEC-walled solid (BREP). Returns EigenModeResult.

    The whole outer boundary of the imported solid is the PEC wall — any single
    closed solid works (cylinder, sphere, chamfered box, …), not just a box.

    :param brep_path: BREP file of the cavity interior (mm).
    :param target_ghz: shift-invert target just below the fundamental (the
        caller seeds it from the geometry bounding box — a raw BREP carries no
        size for the box heuristic).
    :param mesh_refinement: AMR iterations (0 = off; adaptive refinement re-solves
        on a mesh refined where the error indicator is largest).
    """
    import time

    t0 = time.time()
    workdir = _prepare_workdir(workdir)
    msh = gmsh_brep.mesh_brep(brep_path, workdir, elem_mm=elem_mm,
                              line_callback=line_callback)
    return _solve_eigenmodes(
        msh, workdir, t0, n_modes=n_modes, order=order, eps_r=eps_r, mu_r=mu_r,
        loss_tan=loss_tan, target_ghz=float(target_ghz),
        extra_meta={"geometry": "brep"}, line_callback=line_callback,
        mesh_refinement=mesh_refinement, refinement_tol=refinement_tol, solver=solver)


def _prepare_workdir(workdir):
    info = solver_setup.find_backend("palace")
    if not info.found:
        raise SolverError("Palace not found.\n" + solver_setup.install_hint(info.backend))
    return make_workdir("emstudio_palace_", base=workdir)


def _solve_eigenmodes(msh, workdir, t0, n_modes, order, eps_r, mu_r, loss_tan,
                      target_ghz, extra_meta=None, line_callback=None,
                      mesh_refinement=0, refinement_tol=0.01, solver=None):
    """Shared eigenmode solve/parse tail for run_cavity and run_cavity_brep.

    Identical config + Palace invocation + parsing for every geometry, so the
    box and BREP paths never diverge.
    """
    import time

    from emstudio.post.eigenmodes import EigenModeResult

    info = solver_setup.find_backend("palace")
    _dev = _device_of(solver, info, line_callback)
    config = writer.build_eigenmode_config(
        os.path.basename(msh), n_modes=n_modes, target_ghz=target_ghz, order=order,
        eps_r=eps_r, mu_r=mu_r, loss_tan=loss_tan, output="postpro",
        mesh_refinement=mesh_refinement, refinement_tol=refinement_tol,
        device=_dev, ceed_backend=_ceed_backend_of(_dev, info, line_callback))
    cfg_path = writer.write_config(config, os.path.join(workdir, "config.json"))

    # PHASE progress only. Palace is one long invocation and is not installed
    # on the machine this was written on, so any regex against its output
    # would be a guess; phase boundaries need no parsing and cannot be wrong.
    # Tighten to a real fraction on a box that has Palace.
    progress.report(line_callback, 0.05, "Solving (Palace)")
    job = SolverJob(palace_argv(info, os.path.basename(cfg_path), solver),
                    cwd=workdir, line_callback=line_callback)
    job.run_blocking(timeout=_SOLVE_TIMEOUT_S)
    progress.report(line_callback, 0.90, "Reading results")

    eig_csv = os.path.join(workdir, "postpro", "eig.csv")
    if not os.path.isfile(eig_csv):
        raise SolverError("Palace produced no eigenvalues at {0}".format(eig_csv))
    modes = parser.parse_eigenvalues(eig_csv)
    meta = {"backend": "palace", "workdir": workdir, "duration_s": time.time() - t0}
    meta.update(extra_meta or {})
    result = EigenModeResult(modes, meta=meta)
    result.save_csv(os.path.join(workdir, "eigenmodes.csv"))
    return result


def _excitation_list(n_ports, full_smatrix):
    """Which ports to drive: every one for a full matrix, else just port 1.

    ⚠ **Not the literal ``[1, 2]``.** That was correct only while every driven
    geometry had exactly two ends. On a 3-port junction it would solve two
    columns of a 3x3, and the export would then refuse to write anything at all
    — which reads like a solver problem and is in fact a caller bug two files
    away. The count comes from the mesh, so the two cannot disagree.
    """
    n = int(n_ports)
    if n < 1:
        raise SolverError("a driven solve needs at least one port; got %r" % (n_ports,))
    return list(range(1, n + 1)) if full_smatrix else [1]


def _read_farfields(out_dir, freq_hz, line_callback=None):
    """Every far-field pattern Palace wrote for ONE excitation, by frequency.

    Palace puts the far field in ``farfield-rE.csv`` beside that excitation's
    ``port-S.csv``, one block per (frequency, excitation), and
    ``parser.parse_farfield`` reads ONE block — so the sweep's own frequency
    list is what asks for them all.

    ⚠ Returns [] and never raises when there is no such file. A driven run
    whose config never requested a far field is the NORMAL case for every
    bundled template (closed PEC boundary, see the module docstring), and a
    missing pattern must not turn a complete S-parameter solve into a failure.

    ⚠ The same guard covers an ``NSample`` spiral: ``parse_farfield`` refuses
    to pretend scattered samples are a grid — which is right, and it arrives as
    a ValueError over data the S-parameters do not depend on. Say so on the log
    and keep the sweep.

    ⚠ Duplicates are dropped by the frequency that came BACK, not the one asked
    for. ``parse_farfield`` snaps to the nearest block in the file, so a config
    sampling the pattern at fewer points than the sweep would otherwise hand
    the picker the same pattern several times over under different labels.
    """
    path = os.path.join(out_dir, parser.FARFIELD_CSV)
    if not os.path.isfile(path):
        return []
    out, seen = [], set()
    for f in freq_hz:
        try:
            ff = parser.parse_farfield(path, freq_hz=float(f))
        except ValueError as exc:
            if line_callback is not None:
                line_callback("EMStudio: Palace wrote a far field this run "
                              "cannot read as a pattern - %s" % exc)
            return []
        key = round(float(ff.freq), 6)
        if key in seen:
            continue
        seen.add(key)
        out.append(ff)
    out.sort(key=lambda ff: ff.freq)
    return out


def _attach_farfields(result, farfields, line_callback=None):
    """Put the patterns a driven run produced onto its SweepResult.

    ``.farfields`` is the results-dialog picker's list; ``.farfield`` is the
    single best-match pattern every existing caller reads (the 2-D cuts, the
    3-D balloon, the PDF report). ``.farfield`` is one OF the list, not an equal
    twin, so anything pairing them by identity agrees — the openEMS and NEC2
    runners take the same care. No-op when the run produced none, which is what
    the shipped closed-box templates do.

    ⚠ NOT ``min_s11()``: on a FLAT band a bare argmin is mesh noise and the
    "best match" frequency moves with the grid. ``pattern_frequency`` is the
    shared guard, and its note has to be surfaced — the same rule the NEC2
    runner follows.
    """
    if not farfields:
        return
    result.farfields = list(farfields)
    f_best, flat_note = result.pattern_frequency()
    if flat_note:
        progress.report(line_callback, 0.90, flat_note)
    result.farfield = min(result.farfields,
                          key=lambda ff: abs(ff.freq - f_best))


def _solve_excitations(info, workdir, build_cfg, ports, line_callback,
                       base=0.05, span=0.85, solver=None):
    """Run one driven solve per excitation and merge them into one S-matrix.

    ``build_cfg(excite_port, output_dir)`` returns the config for that
    excitation. Every run reuses the SAME MESH — only the driven port changes —
    which is what makes the merged matrix consistent: two solves on different
    discretisations would give an S-matrix whose columns disagree about the
    geometry.

    Each excitation writes to its own ``postpro_eN`` so a later run cannot
    overwrite an earlier one's ``port-S.csv``, and the progress span is divided
    evenly, so an N-port run's bar still moves 0 -> 1 across the whole job
    rather than resetting once per excitation.

    Returns ``(freq_hz, {(observed, excited): array}, [FarFieldResult])`` — the
    patterns being empty unless the config asked Palace for a far field.
    """
    from emstudio.post.sparams import merge_excitations

    runs = []
    farfields = []
    n = max(1, len(ports))
    for k, ep in enumerate(ports):
        out = "postpro_e%d" % int(ep)
        cfg = build_cfg(int(ep), out)
        cfg_path = writer.write_config(
            cfg, os.path.join(workdir, "config_e%d.json" % int(ep)))
        progress.report(line_callback, base + span * (k / float(n)),
                        "Solving (Palace), excitation %d of %d" % (k + 1, n))
        job = SolverJob(palace_argv(info, os.path.basename(cfg_path), solver),
                        cwd=workdir, line_callback=line_callback)
        job.run_blocking(timeout=_SOLVE_TIMEOUT_S)

        port_s = os.path.join(workdir, out, "port-S.csv")
        if not os.path.isfile(port_s):
            raise SolverError(
                "Palace produced no S-parameters for excitation {0} at {1}"
                .format(ep, port_s))
        data = parser.parse_sparams(port_s)
        runs.append((data["freq_hz"], data["s"]))
        if k == 0:
            # ⚠ The FIRST excitation only — the one whose port carries the
            # source. Every excitation radiates its own pattern, but
            # ``SweepResult.farfields`` is "one pattern per swept frequency"
            # (post/sparams.py) and the results-dialog picker keys on frequency
            # alone: pouring a full-S run's N drives in would hand it N
            # indistinguishable entries per frequency.
            farfields = _read_farfields(os.path.join(workdir, out),
                                        data["freq_hz"], line_callback)
    freqs, smat = merge_excitations(runs)
    return freqs, smat, farfields


#: |Snn| above this is not a match, it is a port with no travelling mode. A
#: passive guide cannot reflect more than it is offered; +0.5 dB leaves room
#: for a coarse mesh's error on a port that IS carrying its mode (the
#: shipped guides read within 0.1 dB of 0 dB or below).
_NO_MODE_S_DB = 0.5


def _no_mode_warning(result, freqs, smat):
    """Say so when a WAVE port reads |Snn| > 1: below its mode's cut-off.

    WHY (open since 2026-12-29, closed in 1.18.0). Palace normalises a wave
    port by its mode, and below the mode's cut-off there is no travelling
    mode to normalise by: a 20.2 mm pipe (TE11 cut-off 8.70 GHz) read |S11|
    = +46 to +59 dB from 8.0 to 8.7 GHz, then -34 dB at 8.8. Nothing said
    so, and Best match, VSWR and the Smith chart took those samples as
    real. The samples are KEPT — |S21| below cut-off is a true figure and a
    gate reads it — and the run now carries the sentence that says which of
    its numbers are not a match. Lumped ports (the coax) are not touched.
    """
    import numpy as _np

    f = _np.asarray(freqs, dtype=float)
    lines = []
    for (to_p, from_p), col in sorted(smat.items()):
        if to_p != from_p:
            continue
        mag = _np.abs(_np.asarray(col, dtype=complex))
        bad = _np.isfinite(mag) & (mag > 10.0 ** (_NO_MODE_S_DB / 20.0))
        if bad.any() and bad.size == f.size:
            lines.append(
                "port {0} reads |S{0}{0}| above 0 dB at {1} of {2} frequencies "
                "({3:.4g} to {4:.4g} GHz): the port's mode does not travel "
                "there (below its cut-off), so S{0}{0}, VSWR and the input "
                "impedance at those frequencies are not a match. The "
                "transmission figures are still meaningful.".format(
                    to_p, int(bad.sum()), f.size,
                    f[bad].min() / 1e9, f[bad].max() / 1e9))
    if lines:
        result.meta["warnings"] = list(result.meta.get("warnings") or []) + lines
    return lines


def run_waveguide(size_mm, axis=2, f1_ghz=8.0, f2_ghz=12.0, step_ghz=0.5, order=3,
                  eps_r=1.0, mu_r=1.0, loss_tan=0.0, elem_mm=None, workdir=None,
                  line_callback=None, fast_sweep=False, adaptive_tol=1.0e-3,
                  mesh_refinement=0, refinement_tol=0.01, full_smatrix=False,
                  solver=None):
    """Driven S-parameter solve of a 2-port waveguide section. Returns SweepResult.

    :param size_mm: (dx, dy, dz) box dimensions in mm.
    :param axis: propagation axis (0=x, 1=y, 2=z); the two faces perpendicular
        to it are the wave ports.
    :param mesh_refinement: AMR iterations (0 = off; adaptive refinement re-solves
        on a mesh refined where the error indicator is largest).
    """
    import time

    import numpy as np

    from emstudio.post.sparams import SweepResult

    t0 = time.time()
    info = solver_setup.find_backend("palace")
    if not info.found:
        raise SolverError("Palace not found.\n" + solver_setup.install_hint(info.backend))
    workdir = make_workdir("emstudio_palace_", base=workdir)

    msh = gmsh_box.mesh_waveguide(size_mm, workdir, axis=axis, elem_mm=elem_mm,
                                  line_callback=line_callback)
    _dev = _device_of(solver, info, line_callback)

    def build_cfg(excite_port, output):
        return writer.build_driven_config(
            os.path.basename(msh), f1_ghz, f2_ghz, step_ghz, order=order,
            excite_port=excite_port,
            eps_r=eps_r, mu_r=mu_r, loss_tan=loss_tan, output=output,
            fast_sweep=fast_sweep, adaptive_tol=adaptive_tol,
            mesh_refinement=mesh_refinement, refinement_tol=refinement_tol,
        device=_dev, ceed_backend=_ceed_backend_of(_dev, info, line_callback))

    # PHASE progress only. Palace is one long invocation and is not installed
    # on the machine this was written on, so any regex against its output
    # would be a guess; phase boundaries need no parsing and cannot be wrong.
    # Tighten to a real fraction on a box that has Palace.
    # A box section has two ends, so this geometry is a 2-port; the
    # count is stated once here and shared by the mesh and the config.
    n_ports = 2
    ports = _excitation_list(n_ports, full_smatrix)
    freqs, smat, farfields = _solve_excitations(info, workdir, build_cfg, ports,
                                                line_callback, solver=solver)
    progress.report(line_callback, 0.90, "Reading results")

    freqs = np.array(freqs)
    n = len(freqs)
    s11 = np.array(smat.get((1, 1), [0j] * n))
    z0 = 50.0  # nominal; wave-port S-params are already modally normalized
    zin = z0 * (1.0 + s11) / (1.0 - s11)
    result = SweepResult(freqs, zin, z0=z0, s11=s11, meta={
        "backend": "palace",
        "workdir": workdir,
        "duration_s": time.time() - t0,
        "analysis_type": "driven",
    })
    result.s_others = {k: np.array(v) for k, v in smat.items() if k != (1, 1)}
    _no_mode_warning(result, freqs, smat)
    _attach_farfields(result, farfields, line_callback)
    result.save_csv(os.path.join(workdir, "port_1.csv"))
    return result


def run_waveguide_brep(brep_path, axis, bbox_mm, f1_ghz=8.0, f2_ghz=12.0,
                       step_ghz=0.5, order=2, eps_r=1.0, mu_r=1.0, loss_tan=0.0,
                       elem_mm=None, workdir=None, line_callback=None,
                       fast_sweep=False, adaptive_tol=1.0e-3, mesh_refinement=0,
                       refinement_tol=0.01, full_smatrix=False, ports=None,
                       solver=None):
    """Driven S-parameter solve of an N-port waveguide on a GENERAL solid (BREP).

    The general-geometry analogue of :func:`run_waveguide`: any closed solid
    (circular cylinder, tapered/stepped guide, T-junction, …) exported to a
    BREP, with selected faces tagged as wave ports and the rest PEC. Palace's
    ``Mode 1`` wave port finds the dominant mode on each port face
    automatically (e.g. TE11 on a circular face). Returns a SweepResult. Verified
    vs the box waveguide (WR-90) and a circular-waveguide TE11 cutoff 2026-07-07.

    ⚠ **This is the only driven path that can carry more than two ports** — the
    box and coax geometries have two ends and no third face to put a port on.
    An N-port S-matrix therefore means a BREP with ``ports`` given explicitly.

    :param axis: propagation axis (0=x, 1=y, 2=z), used when ``ports`` is not
        given: its two end faces become ports 1 and 2.
    :param bbox_mm: ``(xmin, ymin, zmin, xmax, ymax, zmax)`` of the solid, mm.
    :param order: FEM order — default 2 (order 3 is very slow per point on a
        curved guide, especially at deep-evanescent below-cutoff points).
    :param ports: optional explicit port faces — see
        ``gmsh_brep.normalise_port_faces``. Their ORDER is the port numbering.
    """
    import time

    import numpy as np

    from emstudio.post.sparams import SweepResult

    t0 = time.time()
    info = solver_setup.find_backend("palace")
    if not info.found:
        raise SolverError("Palace not found.\n" + solver_setup.install_hint(info.backend))
    workdir = make_workdir("emstudio_palace_", base=workdir)

    # The port count comes from the SAME normalisation the mesher uses, so the
    # config's port/wall attributes cannot disagree with the mesh's tags. Two
    # sources of truth here is exactly how a wall gets tagged with a port's
    # attribute, which Palace does not report as the error it is.
    faces = gmsh_brep.normalise_port_faces(ports, axis)
    n_ports = len(faces)
    msh = gmsh_brep.mesh_brep_driven(brep_path, workdir, axis, bbox_mm,
                                     elem_mm=elem_mm, line_callback=line_callback,
                                     ports=faces)
    _dev = _device_of(solver, info, line_callback)

    def build_cfg(excite_port, output):
        # ⚠⚠ ``device=`` AND ``ceed_backend=`` MUST reach the writer. Until
        # 2026-08-29 this path computed _dev and then dropped it, so the
        # writer's "CPU" default stood and a Device = GPU request solved on the
        # CPU — SILENTLY, because _device_of only speaks up when the GPU is NOT
        # usable, and _ceed_backend_of's MAGMA-override note was lost with it.
        # This is the path model.py sends every BREP and every multi-port
        # document down, i.e. the whole N-port S-matrix capability, so the
        # timings a user would have quoted as GPU were CPU timings.
        return writer.build_driven_config(
            os.path.basename(msh), f1_ghz, f2_ghz, step_ghz, order=order,
            excite_port=excite_port,
            eps_r=eps_r, mu_r=mu_r, loss_tan=loss_tan, output=output,
            fast_sweep=fast_sweep, adaptive_tol=adaptive_tol,
            mesh_refinement=mesh_refinement, refinement_tol=refinement_tol,
            n_ports=n_ports,
            device=_dev, ceed_backend=_ceed_backend_of(_dev, info, line_callback))

    # PHASE progress only. Palace is one long invocation and is not installed
    # on the machine this was written on, so any regex against its output
    # would be a guess; phase boundaries need no parsing and cannot be wrong.
    # Tighten to a real fraction on a box that has Palace.
    ports = _excitation_list(n_ports, full_smatrix)
    freqs, smat, farfields = _solve_excitations(info, workdir, build_cfg, ports,
                                                line_callback, solver=solver)
    progress.report(line_callback, 0.90, "Reading results")

    freqs = np.array(freqs)
    n = len(freqs)
    s11 = np.array(smat.get((1, 1), [0j] * n))
    z0 = 50.0  # nominal; wave-port S-params are already modally normalized
    zin = z0 * (1.0 + s11) / (1.0 - s11)
    result = SweepResult(freqs, zin, z0=z0, s11=s11, meta={
        "backend": "palace",
        "workdir": workdir,
        "duration_s": time.time() - t0,
        "analysis_type": "driven_brep",
    })
    result.s_others = {k: np.array(v) for k, v in smat.items() if k != (1, 1)}
    _no_mode_warning(result, freqs, smat)
    _attach_farfields(result, farfields, line_callback)
    result.save_csv(os.path.join(workdir, "port_1.csv"))
    return result


def run_coax(a_mm, b_mm, length_mm, f1_ghz=1.0, f2_ghz=5.0, step_ghz=1.0, order=2,
             eps_r=1.0, mu_r=1.0, loss_tan=0.0, elem_mm=None, workdir=None,
             line_callback=None, fast_sweep=False, adaptive_tol=1.0e-3,
             mesh_refinement=0, refinement_tol=0.01, full_smatrix=False,
             solver=None):
    """Driven S-parameter solve of a 2-port coaxial line (radial lumped ports).

    Returns a SweepResult. A default run excites port 1 only, giving S11 and
    S21 — one COLUMN of the S-matrix. Pass ``full_smatrix=True`` to excite each
    port in turn on the SAME mesh and get the complete 2x2, which is what a
    .s2p export needs; it costs a second solve. The port reference
    impedance is the analytic coax Z0, so a uniform line is matched.

    :param a_mm: inner conductor radius (mm); :param b_mm: outer radius (mm).
    :param mesh_refinement: AMR iterations (0 = off; adaptive refinement re-solves
        on a mesh refined where the error indicator is largest).
    """
    import time

    import numpy as np

    from emstudio.post.sparams import SweepResult

    t0 = time.time()
    info = solver_setup.find_backend("palace")
    if not info.found:
        raise SolverError("Palace not found.\n" + solver_setup.install_hint(info.backend))
    workdir = make_workdir("emstudio_palace_", base=workdir)

    msh = gmsh_coax.mesh_coax(a_mm, b_mm, length_mm, workdir, elem_mm=elem_mm,
                              line_callback=line_callback)
    _dev = _device_of(solver, info, line_callback)

    def build_cfg(excite_port, output):
        return writer.build_lumped_coax_config(
            os.path.basename(msh), f1_ghz, f2_ghz, step_ghz, a_mm, b_mm,
            order=order, excite_port=excite_port,
            eps_r=eps_r, mu_r=mu_r, loss_tan=loss_tan, output=output,
            fast_sweep=fast_sweep, adaptive_tol=adaptive_tol,
            mesh_refinement=mesh_refinement, refinement_tol=refinement_tol,
        device=_dev, ceed_backend=_ceed_backend_of(_dev, info, line_callback))

    # PHASE progress only. Palace is one long invocation and is not installed
    # on the machine this was written on, so any regex against its output
    # would be a guess; phase boundaries need no parsing and cannot be wrong.
    # Tighten to a real fraction on a box that has Palace.
    # A coaxial section has two ends — see build_lumped_coax_config.
    n_ports = 2
    ports = _excitation_list(n_ports, full_smatrix)
    freqs, smat, farfields = _solve_excitations(info, workdir, build_cfg, ports,
                                                line_callback, solver=solver)
    progress.report(line_callback, 0.90, "Reading results")

    freqs = np.array(freqs)
    n = len(freqs)
    s11 = np.array(smat.get((1, 1), [0j] * n))
    z0 = writer.coax_z0(a_mm, b_mm, eps_r)  # analytic coax impedance
    zin = z0 * (1.0 + s11) / (1.0 - s11)
    result = SweepResult(freqs, zin, z0=z0, s11=s11, meta={
        "backend": "palace",
        "workdir": workdir,
        "duration_s": time.time() - t0,
        "analysis_type": "driven_coax",
        "z0_ohm": z0,
    })
    result.s_others = {k: np.array(v) for k, v in smat.items() if k != (1, 1)}
    _attach_farfields(result, farfields, line_callback)
    result.save_csv(os.path.join(workdir, "port_1.csv"))
    return result


def _is_coax(solver):
    return str(getattr(solver, "AnalysisType", "Eigenmode")) == \
        "Driven S-parameters (coax)"


def _is_driven(solver):
    return str(getattr(solver, "AnalysisType", "Eigenmode")) == "Driven S-parameters"


def _discard_model_brep(model):
    """Delete the BREP the model builder exported, now the run is over.

    ``model.py`` exports a curved solid with ``mkstemp`` into the SYSTEM temp
    folder (the model is built before the run's work folder exists), and
    until 2026-11-01 nothing deleted it: one BREP per curved-solid run, kept
    for good — Windows never cleans %TEMP%. Nothing reads it once gmsh has
    meshed it (Palace solves the .msh, and no result keeps the path), so it
    goes whether the run succeeded or failed. ⚠ Only the BUILDER's file:
    ``run_cavity_brep``/``run_waveguide_brep`` also take a caller's own BREP,
    and never delete it.
    """
    path = model.get("brep_path")
    if path:
        try:
            os.remove(path)
        except OSError:
            # Already gone, or (Windows) still held by a gmsh a Cancel is
            # stopping: a leftover temp file is not worth failing a run for.
            pass


def run(analysis, solver, workdir=None, line_callback=None):
    """Run the Palace pipeline for a FreeCAD analysis (eigenmode or driven).

    Eigenmode -> EigenModeResult (cavity modes). Driven -> SweepResult
    (waveguide S-parameters). Dispatch on the solver's ``AnalysisType``.
    """
    from emstudio.model import snapshot
    from emstudio.objects import query

    # The deck is written from a copy taken now, never the live document.
    analysis, solver = snapshot.take(analysis, solver)

    # Nothing in the Palace path reads a lumped load, so without this the run
    # would come back for the structure WITHOUT it, looking complete. Palace
    # itself could carry one (a non-excited lumped port: a PARALLEL R-L-C on
    # a mesh face), but EMStudio's Palace paths have no internal face to put
    # it on — that needs gmsh fragmenting and its own anchor, not built.
    why = query.loads_refusal(
        analysis, "Palace",
        remedy="Palace's own lumped element would be a parallel R-L-C on a "
               "mesh face, which EMStudio does not build yet. Remove the "
               "load(s), or solve this analysis with NEC-2 (a load on a wire "
               "edge) or openEMS (a load across a gap).")
    if why:
        raise SolverError(why)

    fast_sweep = bool(getattr(solver, "FastSweep", False))
    adaptive_tol = float(getattr(solver, "AdaptiveTol", 1.0e-3))
    mesh_refinement = int(getattr(solver, "MeshRefinement", 0))
    refinement_tol = float(getattr(solver, "RefinementTol", 0.01))
    full_smatrix = bool(getattr(solver, "FullSMatrix", False))

    if _is_coax(solver):
        from .model import build_coax_model

        model = build_coax_model(analysis, solver)
        f1, f2, npts = snapshot.freq_range_hz(analysis)
        f1_ghz, f2_ghz = f1 / 1e9, f2 / 1e9
        step_ghz = (f2_ghz - f1_ghz) / max(npts - 1, 1) if npts > 1 else 0.5
        result = run_coax(
            model["a_mm"], model["b_mm"], model["length_mm"],
            f1_ghz=f1_ghz, f2_ghz=f2_ghz, step_ghz=step_ghz,
            order=int(getattr(solver, "Order", 2)),
            eps_r=model.get("eps_r", 1.0), mu_r=model.get("mu_r", 1.0),
            loss_tan=model.get("loss_tan", 0.0),
            elem_mm=(model.get("elem_mm") or None),
            workdir=workdir, line_callback=line_callback,
            fast_sweep=fast_sweep, adaptive_tol=adaptive_tol,
            mesh_refinement=mesh_refinement, refinement_tol=refinement_tol,
            full_smatrix=full_smatrix, solver=solver)
        result.meta["analysis"] = analysis.Label
        return result

    if _is_driven(solver):
        from .model import build_waveguide_model

        model = build_waveguide_model(analysis, solver)
        f1, f2, npts = snapshot.freq_range_hz(analysis)
        f1_ghz, f2_ghz = f1 / 1e9, f2 / 1e9
        step_ghz = (f2_ghz - f1_ghz) / max(npts - 1, 1) if npts > 1 else 0.5
        common = dict(
            f1_ghz=f1_ghz, f2_ghz=f2_ghz, step_ghz=step_ghz,
            order=int(getattr(solver, "Order", 3)),
            eps_r=model.get("eps_r", 1.0), mu_r=model.get("mu_r", 1.0),
            loss_tan=model.get("loss_tan", 0.0),
            elem_mm=(model.get("elem_mm") or None),
            workdir=workdir, line_callback=line_callback,
            fast_sweep=fast_sweep, adaptive_tol=adaptive_tol,
            mesh_refinement=mesh_refinement, refinement_tol=refinement_tol,
            full_smatrix=full_smatrix, solver=solver)
        if model.get("kind") == "brep":
            # N-port IS reachable from the document now. An
            # ``EMStudio::LumpedPort`` whose ``References`` name a FACE declares
            # a wave port, and ``build_waveguide_model`` turns those into
            # selection boxes ordered by ``PortNumber`` — so `ports` is a list
            # of N here whenever the user picked faces, and None (the two ends
            # of `axis`, exactly as before) whenever they did not.
            # ⚠ Two or more port faces are required; one is still the lumped /
            # MSL shape and is left to infer, so nothing that worked changed.
            try:
                result = run_waveguide_brep(
                    model["brep_path"], model["axis"], model["bbox_mm"],
                    ports=model.get("ports"), **common)
            finally:
                _discard_model_brep(model)
        else:
            result = run_waveguide(model["size_mm"], axis=model["axis"], **common)
        result.meta["analysis"] = analysis.Label
        return result

    from .model import build_cavity_model

    model = build_cavity_model(analysis, solver)
    common = dict(
        n_modes=int(getattr(solver, "NumModes", 8)),
        order=int(getattr(solver, "Order", 3)),
        elem_mm=(model.get("elem_mm") or None),
        eps_r=model.get("eps_r", 1.0), mu_r=model.get("mu_r", 1.0),
        loss_tan=model.get("loss_tan", 0.0),
        workdir=workdir, line_callback=line_callback,
        mesh_refinement=mesh_refinement, refinement_tol=refinement_tol,
        solver=solver)
    if model.get("kind") == "brep":
        try:
            result = run_cavity_brep(model["brep_path"], model["target_ghz"], **common)
        finally:
            _discard_model_brep(model)
    else:
        result = run_cavity(model["size_mm"], **common)
    result.meta["analysis"] = analysis.Label
    return result
