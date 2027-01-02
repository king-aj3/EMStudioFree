# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: the openEMS ROUND WAVEGUIDE PORT (TE11) measures.

**Why it exists.** Until this port, a pipe-fed model — a dish feed, a lens in
a tube, a round horn — could only be driven in openEMS by a probe pin, which
needs a back-short a quarter GUIDE wavelength behind it and is a design
problem of its own. openEMS has had a round waveguide port all along
(``AddCircWaveGuidePort``); EMStudio did not write it. This gate is what the
new port type stands on.

**Three structures with no unknowns**, in the spirit of
``waveguide_port_openems``:

1. *A matched pipe* (PML at both ends, straight through openEMS): nothing to
   reflect from, so |S11| -> 0 and P_acc/P_inc = 1.
2. *A pipe with a closed end, through the PRODUCT's own path* (document ->
   deck -> run -> result): everything comes back, so |S11| = 1 whatever the
   generator side does, and the PHASE of that reflection across the band is
   the pipe's own dispersion — which gives its cut-off back.
3. *An open-ended pipe, through the product*: the far field on the axis is
   linearly polarised along the port's ``Direction``.

⛳ **MEASURED while this was written (2026-12-30, openEMS 0.37.0-rc1):**

| rig | grid | result |
|---|---|---|
| matched, thick wall | 15 / 20 / 25 / 35 cells per wavelength | worst \\|S11\\| above 10 GHz -17.0 / -21.6 / -23.2 / -26.7 dB; P_acc/P_inc 0.987 / 0.996 / 0.997 / 0.999; \\|S21\\| 0.9994-1.0001 |
| matched, 0.9 mm wall at 15 cells | — | \\|S11\\| up to **+4.9 dB**: the wall is thinner than the cell and leaks. The rig's fault, not the port's — hence the thick wall here |
| closed end, product, MeshResolution 15 / 20 / 30 | — | \\|S11\\| 0.9989-1.0000 / 0.9999-1.0002 / 0.980-1.008; cut-off read back 8.595 / 8.425 / 8.505 GHz against 8.697 |
| open end, product | 20 | Direction +X: E_theta 9.0 dB against E_phi at the floor in the phi = 0 cut, the reverse at phi = 90; Direction +Y: exactly swapped |

⚠ **What the numbers say about the port's own floor.** The mode openEMS
imposes is the analytic TE11 of a perfect circle; the pipe on the grid is a
staircase. The mismatch between the two is a reflection of about -17 to -27 dB
that falls as the grid is refined, and the stepped bore reads 1-3 % low in
cut-off (it is seated a little outside the drawn surface). So an |S11| this
port reports below roughly -20 dB is at its floor on an ordinary grid, and the
checks below are set against what a WRONG port does (0 dB, a third of the
power, the other polarisation), not against the last decibel.

⚠ **Only TE11.** openEMS's class accepts nine TE names, but its expressions
are written for n = 1 whatever the name says, so the writer refuses the rest
(check 1g). If upstream fixes that, widen the writer and this gate together.

⚠ **Not proved here:** a port near a step or a flare; a dielectric-filled
bore (openEMS hard-wires ``ref_index = 1``); the BACK lobe of a pipe-fed
radiator, which the far-field box cannot see (it is cut at the port plane,
as for the rectangular port).

SOLVER tier: one raw rig run twice and three product runs, about four minutes.

Run:  freecadcmd tests/run_gate.py tests/validation/circ_waveguide_port_openems.py
"""

import math
import os
import shutil
import subprocess
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []

#: A 20.2 mm bore (the common 22 mm copper water pipe), which is where the
#: request for this port came from: TE11 cuts off at 8.70 GHz, so the 10 GHz
#: band sits where a round guide is normally used — and close enough to
#: cut-off that a wrong radius or a wrong cut-off constant shows at once.
R_MM = 10.1
#: Outer radius of the rig's pipe. THICK on purpose (see the table above).
RO_MM = 12.5
F1, F2 = "9.5 GHz", "12 GHz"
F1_HZ, F2_HZ = 9.5e9, 12.0e9
#: The analytic cut-off as openEMS computes it: 1.841 c / (2 pi a).
FC_HZ = 1.841 * 299792458.0 / (2.0 * math.pi * R_MM * 1e-3)

#: Matched pipe: this gate's own rig measures -26.5 dB above 10 GHz (check
#: 2a prints it); the de-risk study's coarser 20-cells-per-wavelength rig
#: read -21.6 dB. -15 leaves 6 dB under the worse of the two for the
#: staircase and is 13 dB clear of the -1.3 dB a 50-ohm reference produces.
MATCH_S11_MAX_DB = -15.0
#: ...and P_acc/P_inc measured 0.998 here (0.996 in the de-risk rig); a
#: wrong reference gives about 0.25.
MATCH_PACC_TOL = 0.03
#: Closed end: |S11| measured within 0.002 of 1 at MeshResolution 20 and
#: within 0.02 at 30. A port that mixes its incident and reflected waves is
#: off by tens of percent.
SHORT_MAG_TOL = 0.05
#: Cut-off read back from the reflection's phase: measured 1.2-3.1 % low.
#: 6 % holds that and still fails the constants a mistake would produce: the
#: radius taken as the diameter halves the cut-off, and TE01's or TM01's
#: constant in place of TE11's moves it by +108 % / +31 %.
SHORT_FC_TOL = 0.06
#: Open end: the wanted component stands this far above the crossed one in
#: the principal cuts. Measured: 69 dB (the crossed one is at the plot floor).
POL_MIN_DB = 30.0


def check(name, ok, detail=""):
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


_RIG = '''
import os, numpy as np
from CSXCAD import ContinuousStructure
from openEMS import openEMS
from openEMS.physical_constants import C0
here = os.path.dirname(os.path.abspath(__file__))
R, RO, L, RES, ZREF = {r!r}, {ro!r}, 80.0, {res!r}, {zref!r}
f1, f2 = {f1!r}, {f2!r}
FDTD = openEMS(EndCriteria=1e-5, NrTS=200000)
FDTD.SetGaussExcite(0.5*(f1+f2), 0.5*(f2-f1))
# PEC around, PML at both ends: a perfectly matched line.
FDTD.SetBoundaryCond(['PEC']*4 + ['PML_8', 'PML_8'])
CSX = ContinuousStructure(); FDTD.SetCSX(CSX)
mesh = CSX.GetGrid(); mesh.SetDeltaUnit(1e-3)
h = C0/f2/1e-3/RES
n = int(np.ceil(2*RO/h))
mesh.AddLine('x', np.linspace(-RO, RO, n+1)); mesh.AddLine('y', np.linspace(-RO, RO, n+1))
z = np.linspace(0, L, int(np.ceil(L/h))+1); mesh.AddLine('z', z)
# metal from the bore out to past the PEC box: no wall to leak through
CSX.AddMetal('pipe').AddCylindricalShell([0,0,0],[0,0,L], 0.5*(R+2*RO), 2*RO-R)
dz = z[1]-z[0]
p1 = FDTD.AddCircWaveGuidePort(1, [-R,-R,12*dz], [R,R,16*dz], 'z', R*1e-3, 'TE11', 0, excite=1)
FDTD.Run(here, cleanup=False, verbose=0)
f = np.linspace(f1, f2, 26)
p1.CalcPort(here, f, ref_impedance=ZREF)
keep = f >= 10.0e9      # clear of cut-off, where the staircase matters least
s11 = np.abs(p1.uf_ref/p1.uf_inc)[keep]
ratio = (np.real(np.ravel(p1.P_acc))/np.real(np.ravel(p1.P_inc)))[keep]
print('RIGRESULT %.6f %.6f' % (20*np.log10(max(s11.max(), 1e-12)),
                               ratio[np.argmax(np.abs(ratio-1.0))]))
'''


def _run_rig(python, z_ref, res=20.0):
    """Solve the matched pipe once: (worst |S11| dB, worst P_acc/P_inc)."""
    d = tempfile.mkdtemp(prefix="emstudio_circrig_")
    try:
        deck = os.path.join(d, "rig.py")
        with open(deck, "w", encoding="utf-8") as fh:
            fh.write(_RIG.format(r=R_MM, ro=RO_MM, res=res, zref=z_ref,
                                 f1=F1_HZ, f2=F2_HZ))
        # FreeCAD's AppImage exports PYTHONHOME; openEMS's own python must
        # not inherit it (see waveguide_port_openems._run_rig).
        from emstudio.solvers.base import foreign_python_env
        proc = subprocess.run([python, deck], cwd=d, capture_output=True,
                              text=True, timeout=900,
                              env=foreign_python_env(dict(os.environ)))
        if proc.returncode != 0:
            raise RuntimeError("rig exited {0}: {1}".format(
                proc.returncode, (proc.stderr or "")[-400:]))
        for line in proc.stdout.splitlines():
            if line.startswith("RIGRESULT"):
                _, s11, ratio = line.split()
                return float(s11), float(ratio)
        raise RuntimeError("rig produced no RIGRESULT line")
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _model(doc, direction="+X", prop="+Z", closed_at=None, face_z=10.0,
           back_wall=False, far_field=False, mr=20, f1=F1, f2=F2,
           mode=None, face_shape=None):
    """A PEC pipe along z (0..60 mm) with a round port face inside it.

    ``closed_at``: the bore stops there (a closed end facing the port).
    ``back_wall``: the bore starts 2 mm in (a wall BEHIND the port, so the
    half of the soft source that leaves backwards comes back instead of
    radiating out of the rear — what a real feed has).
    """
    import FreeCAD
    import Part

    from emstudio.objects import analysis as analysis_mod
    from emstudio.objects import material as material_mod
    from emstudio.objects import ports as ports_mod
    from emstudio.objects import solver_objs

    V = FreeCAD.Vector
    z0 = 2.0 if back_wall else -1.0
    z1 = closed_at if closed_at is not None else 61.0
    pipe = doc.addObject("Part::Feature", "Pipe")
    pipe.Shape = Part.makeCylinder(RO_MM, 60.0).cut(
        Part.makeCylinder(R_MM, z1 - z0, V(0, 0, z0)))
    face = doc.addObject("Part::Feature", "PortFace")
    face.Shape = face_shape if face_shape is not None else Part.Face(
        Part.Wire(Part.makeCircle(R_MM, V(0, 0, face_z))))
    ana = analysis_mod.makeAnalysis(doc)
    ana.FrequencyStart = f1
    ana.FrequencyStop = f2
    ana.FrequencyPoints = 26
    ana.MeshResolution = mr
    ana.DomainPaddingWavelengths = 1.0 if far_field else 0.5
    for s in ("Xmin", "Xmax", "Ymin", "Ymax", "Zmin", "Zmax"):
        setattr(ana, "Boundary" + s, "PML_8")
    m = material_mod.makeMaterial(doc, ana, name="PipePEC")
    m.References = [(pipe, "")]
    port = ports_mod.makeLumpedPort(doc, ana, name="WGPort", direction=direction)
    port.PortType = "CircWaveguide"
    if mode is not None:
        port.WaveguideMode = mode
    port.PropagationDirection = prop
    port.References = [(face, "")]
    solver = solver_objs.makeSolverOpenEMS(doc, ana)
    solver.ComputeFarField = bool(far_field)
    solver.NearFieldPlane = "None"
    doc.recompute()
    return ana, solver, port


def _deck(ana, solver, work, name):
    from emstudio.solvers.openems import writer
    d = os.path.join(work, name)
    os.makedirs(d, exist_ok=True)
    path, _z0, _nr = writer.write_deck(ana, solver, d)
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def _fmt_whole_ok():
    """writer._fmt_vf on whole and fractional numbers, by value AND by text."""
    from emstudio.solvers.openems import writer
    t = writer._fmt_vf((-10.0, 15, 18.633848))
    return t == "[-10.0, 15.0, 18.633848]" and eval(t) == [-10.0, 15.0, 18.633848]


def _port_line(deck):
    # the CALL, not the guard line above it that only names the method
    return [ln for ln in deck.splitlines()
            if ln.startswith("ports[") and "AddCircWaveGuidePort(" in ln][0]


def _pol_of(deck):
    """pol_ang (rad) as written: the argument after the mode name."""
    return float(_port_line(deck).split("'TE11', ")[1].split(",")[0])


def _refusal(fn):
    from emstudio.solvers.openems.writer import OpenEMSModelError
    try:
        fn()
    except OpenEMSModelError as exc:
        return str(exc)
    return None


def _deck_section(work):
    """1. What the writer WRITES, and what it refuses — no solve."""
    import FreeCAD
    import numpy as np
    import Part

    from emstudio.solvers.openems import writer

    V = FreeCAD.Vector

    def fresh(name, **kw):
        doc = FreeCAD.newDocument(name)
        return (doc,) + _model(doc, **kw)

    doc, ana, solver, port = fresh("circ_a", far_field=True, back_wall=True)
    deck = _deck(ana, solver, work, "a")
    line = _port_line(deck)
    check("1a. the deck drives openEMS's round port with the bore's RADIUS "
          "in metres, TE11",
          "'z', 0.0101, 'TE11', 0, excite=1.0)" in line, line.strip()[:120])
    check("1b. the source and probe planes are put ON the grid (a plane "
          "between two lines is dropped by openEMS: 'Unused primitive')",
          "mesh.AddLine('z', [10, " in deck and "source and probe planes" in deck)
    # openEMS builds the probe box from np.array(start): three whole numbers
    # make an INTEGER array and the probe plane is truncated on the way in
    # (writer._fmt_vf). This model's 10.1 mm bore hides that, so the text is
    # checked here and a whole-number model is SOLVED in section 5.
    check("1b2. the port's corners are written as decimals ('10.0', never "
          "'10'): a whole-number start makes openEMS truncate the probe plane",
          "(1, [-10.1, -10.1, 10.0], [10.1, 10.1, " in line
          and _fmt_whole_ok(), line.strip()[:90])
    check("1c. the port keeps its MODAL reference impedance, and the z0 "
          "column carries it",
          "_WG_PORTS = [1]" in deck
          and "z0_col = np.real(np.ravel(port.ZL))" in deck)
    check("1d. the far-field box drops the face behind the port, as for the "
          "rectangular port",
          "directions=[1, 1, 1, 1, 0, 1]" in deck
          and "_nf_start[2] = max(_nf_start[2], 10)" in deck)
    cut = writer.waveguide_cutoffs(ana)
    check("1e. the cut-off the runner is told is openEMS's own: 1.841 c / "
          "(2 pi a) = %.4f GHz" % (FC_HZ / 1e9),
          len(cut) == 1 and cut[0][1] == "TE11"
          and abs(cut[0][2] - FC_HZ) < 1.0,
          "%r" % (cut,))
    FreeCAD.closeDocument(doc.Name)

    # -- Direction -> pol_ang, on two propagation axes ----------------------
    # openEMS: pol_ang 0 = E along (prop+1)%3, pi/2 = along (prop+2)%3.
    want = [("+X", "+Z", 0.0), ("+Y", "+Z", 0.5 * math.pi),
            ("-X", "+Z", math.pi), ("-Y", "+Z", 1.5 * math.pi)]
    got = []
    for i, (d_, p_, w_) in enumerate(want):
        doc, ana, solver, port = fresh("circ_b%d" % i, direction=d_, prop=p_)
        got.append(_pol_of(_deck(ana, solver, work, "b%d" % i)))
        FreeCAD.closeDocument(doc.Name)
    check("1f. Direction is the E-field axis: +X, +Y, -X, -Y on a +Z guide "
          "are written as 0, pi/2, pi, 3pi/2",
          all(abs(g - w[2]) < 1e-6 for g, w in zip(got, want)),
          "%r" % ([round(g, 6) for g in got],))

    # -- the other guides: -Z, +X and -Y (the review's gap: only +Z was held) --
    # openEMS: pol_ang 0 puts E along axis (prop + 1) % 3, pi/2 along
    # (prop + 2) % 3. So on an X guide +Y is 0 and +Z is pi/2; on a Y guide
    # +Z is 0 and +X is pi/2. The probe plane lies DOWNSTREAM of the source
    # plane: lower for a minus guide.
    def parts(deck):
        ln = _port_line(deck)
        st = [float(v) for v in ln.split("(1, [")[1].split("]")[0].split(",")]
        sp = [float(v) for v in ln.split("], [")[1].split("]")[0].split(",")]
        return ln, st, sp

    half_pi = 0.5 * math.pi
    cases = (("-Z", "+X", None, 2, -1, "'z'", 0.0),
             ("+X", "+Z", Part.Face(Part.Wire(Part.makeCircle(
                 R_MM, V(5, 0, 30), V(1, 0, 0)))), 0, +1, "'x'", half_pi),
             ("-Y", "-X", Part.Face(Part.Wire(Part.makeCircle(
                 R_MM, V(0, 5, 30), V(0, 1, 0)))), 1, -1, "'y'", 3.0 * half_pi))
    bad = []
    for i, (p_, d_, shape, ax, sgn, word, ang) in enumerate(cases):
        doc, ana, solver, port = fresh("circ_o%d" % i, direction=d_, prop=p_,
                                       face_shape=shape)
        deck = _deck(ana, solver, work, "o%d" % i)
        ln, st, sp = parts(deck)
        ok = (word in ln and abs(_pol_of(deck) - ang) < 1e-6
              and sgn * (sp[ax] - st[ax]) > 0.5
              and "mesh.AddLine(%s, [" % word in deck)
        if not ok:
            bad.append("%s/%s: %s" % (p_, d_, ln.strip()[:110]))
        FreeCAD.closeDocument(doc.Name)
    check("1f2. a -Z, a +X and a -Y guide: the axis, the polarisation angle "
          "(0, pi/2, 3pi/2) and the probe plane DOWNSTREAM of the source",
          not bad, "; ".join(bad))

    # -- the two refusals the DECK makes for itself ----------------------------
    doc, ana, solver, port = fresh("circ_p")
    deck = _deck(ana, solver, work, "p")
    FreeCAD.closeDocument(doc.Name)
    check("1f3. an openEMS without the round port is told so in words, before "
          "the call that would raise a bare AttributeError",
          deck.index("if not hasattr(FDTD, 'AddCircWaveGuidePort'):")
          < deck.index("ports[1] = FDTD.AddCircWaveGuidePort")
          and "has no round waveguide port" in deck)
    lines = deck.splitlines()
    i0 = [k for k, l in enumerate(lines) if l.startswith("_pl = np.asarray(mesh.GetLines('z')")][0]
    guard = "\n".join(lines[i0:i0 + 6])

    def sliver(extra):
        class _M(object):
            def GetLines(self, _ax):
                return [0.0, 5.0, 10.0, 12.5, 14.996541, 20.0] + extra
        try:
            exec(guard, {"np": np, "mesh": _M(), "mesh_res": 1.25})
        except SystemExit as exc:
            return str(exc)
        return None

    said = sliver([14.9975])
    check("1f4. a grid line a hair from the port's probe plane (a sliver cell: "
          "the time step would collapse) is REFUSED in words, and the same "
          "grid without it is not",
          said is not None and "sliver" in said and "Move the port face" in said
          and sliver([]) is None and "raise SystemExit" in guard, str(said)[:120])

    # -- refusals ------------------------------------------------------------
    doc, ana, solver, port = fresh("circ_c", mode="TE21")
    msg = _refusal(lambda: _deck(ana, solver, work, "c"))
    check("1g. TE21 is REFUSED (openEMS would give it TE11's one-lobed "
          "field with TE21's cut-off)",
          msg is not None and "TE11" in msg and "TE21" in msg, str(msg)[:110])
    FreeCAD.closeDocument(doc.Name)

    doc, ana, solver, port = fresh("circ_d", mode="TE10")
    line = _port_line(_deck(ana, solver, work, "d"))
    check("1h. the property's untouched default, TE10 (no mode of a round "
          "guide), is read as TE11", "'TE11'" in line)
    FreeCAD.closeDocument(doc.Name)

    doc, ana, solver, port = fresh("circ_e", direction="+Z")
    msg = _refusal(lambda: _deck(ana, solver, work, "e"))
    check("1i. a Direction ALONG the guide is refused (the E field lies "
          "across it)", msg is not None and "ACROSS" in msg, str(msg)[:110])
    FreeCAD.closeDocument(doc.Name)

    rect = Part.Face(Part.makePolygon([V(-10.1, -5, 10), V(10.1, -5, 10),
                                       V(10.1, 5, 10), V(-10.1, 5, 10),
                                       V(-10.1, -5, 10)]))
    doc, ana, solver, port = fresh("circ_f", face_shape=rect)
    msg = _refusal(lambda: _deck(ana, solver, work, "f"))
    check("1j. a face that is not round is refused, and the message names "
          "the rectangular port type",
          msg is not None and "ROUND" in msg and "RectWaveguide" in msg,
          str(msg)[:110])
    FreeCAD.closeDocument(doc.Name)

    # -- the band against the cut-off ---------------------------------------
    doc, ana, solver, port = fresh("circ_g", f1="6 GHz", f2="8 GHz")
    msg = _refusal(lambda: _deck(ana, solver, work, "g"))
    check("1k. a band wholly below cut-off is refused, in the round port's "
          "own words ('bore 20.2 mm across', 8.697 GHz)",
          msg is not None and "bore 20.2 mm across" in msg
          and "8.697 GHz" in msg, str(msg)[:140])
    FreeCAD.closeDocument(doc.Name)

    doc, ana, solver, port = fresh("circ_h", f1="8 GHz", f2="12 GHz")
    deck = _deck(ana, solver, work, "h")
    check("1l. a band that STARTS below cut-off keeps the samples above it "
          "and says so", "bore 20.2 mm across" in deck and "f = f[" in deck)
    FreeCAD.closeDocument(doc.Name)

    # -- an older document's port gets the new type --------------------------
    doc, ana, solver, port = fresh("circ_i")
    port.PortType = ["Lumped", "MSL", "RectWaveguide"]   # as saved before
    port.PortType = "MSL"
    port.Proxy._ensure_properties(port)
    have = list(port.getEnumerationsOfProperty("PortType"))
    check("1m. a port saved before this type existed is given it on "
          "restore, and keeps its own choice",
          "CircWaveguide" in have and str(port.PortType) == "MSL",
          "%r, %s" % (have, port.PortType))
    FreeCAD.closeDocument(doc.Name)

    # -- the rectangular port's deck is not touched --------------------------
    from emstudio.templates import horn as horn_tpl
    ana = horn_tpl.makeHorn()
    solver = [o for o in ana.Group
              if "Solver" in str(getattr(o, "EMStudioType", ""))][0]
    # With Auto-Fine Mesh (v1.18.0) off: with it on the rectangular port's
    # two planes go on the grid too, by that switch's own rule.
    ana.AutoFineMesh = False
    deck = _deck(ana, solver, work, "horn")
    check("1n. CONTROL: the shipped horn's deck still uses the rectangular "
          "port and gets no extra grid line from this change",
          "AddRectWaveGuidePort" in deck and "AddCircWaveGuidePort" not in deck
          and "source and probe planes" not in deck)
    FreeCAD.closeDocument(ana.Document.Name)


def _fit_cutoff(freq, s11, d_m):
    """The cut-off (Hz) that best explains a closed end's reflection phase.

    Gamma = -exp(-2j beta d) at the probe plane, so the phase falls by
    2 d (beta(f2) - beta(f1)) between two samples. Fitted on those
    DIFFERENCES: the absolute phase carries the closed end's position to a
    fraction of a cell, the slope carries the dispersion.
    """
    c0 = 299792458.0
    ph = [math.atan2(s.imag, s.real) for s in s11]
    for i in range(1, len(ph)):
        while ph[i] - ph[i - 1] > math.pi:
            ph[i] -= 2.0 * math.pi
        while ph[i] - ph[i - 1] < -math.pi:
            ph[i] += 2.0 * math.pi
    best = None
    fc = 0.5 * FC_HZ
    while fc < min(freq) - 1e6:
        kc = 2.0 * math.pi * fc / c0
        err = 0.0
        for i in range(1, len(freq)):
            b1 = math.sqrt((2.0 * math.pi * freq[i] / c0) ** 2 - kc ** 2)
            b0 = math.sqrt((2.0 * math.pi * freq[i - 1] / c0) ** 2 - kc ** 2)
            err += ((ph[i] - ph[i - 1]) + 2.0 * d_m * (b1 - b0)) ** 2
        if best is None or err < best[0]:
            best = (err, fc)
        fc += 5e6
    return best[1], math.sqrt(best[0] / (len(freq) - 1))


def _product_section(work):
    """3 and 4. The port through the product's own run."""
    import FreeCAD
    import numpy as np

    from emstudio.solvers.openems import runner

    # -- 3. a closed end ------------------------------------------------------
    doc = FreeCAD.newDocument("circ_short")
    ana, solver, port = _model(doc, closed_at=50.0)
    d = os.path.join(work, "short")
    print("  .... solving the closed pipe through the product")
    res = runner.run(ana, solver, workdir=d)
    deck = open(os.path.join(d, [f for f in os.listdir(d)
                                 if f.endswith(".py")][0]),
                encoding="utf-8").read()
    z_probe = float(_port_line(deck).split("], [")[1].split("]")[0]
                    .split(",")[2])
    mag = np.abs(np.asarray(res.s11))
    check("3a. a closed pipe reflects EVERYTHING: |S11| = 1 across the band",
          float(np.max(np.abs(mag - 1.0))) <= SHORT_MAG_TOL,
          "|S11| %.4f .. %.4f over %d samples"
          % (mag.min(), mag.max(), mag.size))
    fc, rms = _fit_cutoff([float(f) for f in res.freq], list(res.s11),
                          (50.0 - z_probe) * 1e-3)
    check("3b. the reflection's phase is the pipe's own dispersion: the "
          "cut-off read back from it is TE11's, within %d %%"
          % round(100 * SHORT_FC_TOL),
          abs(fc - FC_HZ) <= SHORT_FC_TOL * FC_HZ and rms < 0.1,
          "%.3f GHz against %.3f (%.1f %%), fit residual %.3f rad"
          % (fc / 1e9, FC_HZ / 1e9, 100.0 * (fc - FC_HZ) / FC_HZ, rms))
    z0c = np.real(np.asarray(res.z0_f))
    k = 2.0 * math.pi * np.asarray(res.freq) / 299792458.0
    zl = 376.730313668 * k / np.sqrt(k ** 2 - (1.841 / (R_MM * 1e-3)) ** 2)
    check("3c. the result's reference impedance is the TE11 wave impedance "
          "at every frequency (674 ohm at 10.5 GHz), not 50",
          z0c.shape == zl.shape and float(np.max(np.abs(z0c / zl - 1.0))) < 1e-3,
          "%.1f .. %.1f ohm" % (z0c.min(), z0c.max()))
    FreeCAD.closeDocument(doc.Name)

    # -- 4. an open end: polarisation follows Direction ----------------------
    seen = {}
    for direction in ("+X", "+Y"):
        doc = FreeCAD.newDocument("circ_open")
        ana, solver, port = _model(doc, direction=direction, back_wall=True,
                                   face_z=14.8, far_field=True)
        print("  .... solving the open pipe, Direction " + direction)
        res = runner.run(ana, solver,
                         workdir=os.path.join(work, "open" + direction[1]))
        ff = res.farfield
        it = int(np.argmin(np.abs(ff.theta - 10.0)))
        i0 = int(np.argmin(np.abs(ff.phi - 0.0)))
        i90 = int(np.argmin(np.abs(ff.phi - 90.0)))
        gt, gp = ff.component_gain("theta"), ff.component_gain("phi")
        seen[direction] = (gt[it, i0] - gp[it, i0], gp[it, i90] - gt[it, i90],
                           float(ff.gain.max()))
        FreeCAD.closeDocument(doc.Name)
    # 10 degrees off the axis: in the phi = 0 cut theta-hat is x there, in
    # the phi = 90 cut phi-hat is -x. So an x-polarised feed is all E_theta
    # in the first and all E_phi in the second; a y-polarised one the reverse.
    x0, x90, gx = seen["+X"]
    y0, y90, gy = seen["+Y"]
    check("4a. Direction +X radiates x-polarised: E_theta leads in the "
          "phi = 0 cut and E_phi in the phi = 90 cut, by over %d dB"
          % POL_MIN_DB, x0 >= POL_MIN_DB and x90 >= POL_MIN_DB,
          "%.1f dB and %.1f dB; peak %.2f dBi" % (x0, x90, gx))
    check("4b. Direction +Y radiates y-polarised: exactly the reverse",
          -y0 >= POL_MIN_DB and -y90 >= POL_MIN_DB,
          "%.1f dB and %.1f dB; peak %.2f dBi" % (y0, y90, gy))
    check("4c. the same pipe radiates the same gain either way round",
          abs(gx - gy) < 0.3, "%.2f against %.2f dBi" % (gx, gy))


#: Tutorial 42's table (docs/TUTORIALS.md), as windows. Reference run, FreeCAD
#: 26.3 + openEMS v0.37.0-rc1, MeshResolution 30: |S11| -13.5 dB, 8.02 dBi,
#: aperture 70.6 %, spillover 80.8 %, taper 8.2 dB, best f/D 0.40, focus at
#: z = 60.6 mm. MeshResolution 20 and 40 gave 70.4 % and 70.9 %, so the windows
#: are wide enough for a different build's grid and far too narrow for a wrong
#: polarisation rule (which halves the aperture) or a wrong phase sign (which
#: moves the focus by tens of millimetres).
TUT_S11_MAX_DB = -11.0
TUT_GAIN_DBI = (7.5, 8.5)
TUT_APERTURE = (0.68, 0.73)
TUT_SPILL = (0.79, 0.84)
TUT_TAPER_DB = (7.5, 9.5)
TUT_BEST_FD = (0.35, 0.45)
TUT_FOCUS_Z_MM = (59.0, 62.0)
_DOC = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "docs", "TUTORIALS.md")


def _tutorial_block():
    """The python tutorial 42 tells the reader to paste, as written."""
    import re

    with open(_DOC, encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r"<!-- tutorial-42-pipe-feed -->\s*```python\n(.*?)```\s*"
                  r"<!-- /tutorial-42-pipe-feed -->", text, re.S)
    return m.group(1) if m else None


def _tutorial_section(work):
    """5. Tutorial 42, run from its own words, against its own table.

    The block is executed as the reader's console would execute it, nothing
    substituted. It is ALSO the whole-number model check 1b2 promises: a
    20 mm bore with its port face at z = 15 has an all-integer start corner,
    and at this MeshResolution openEMS truncated the probe plane and wrote no
    port files until the writer gave it decimals (writer._fmt_vf). So a
    regression there fails 5a outright, not by a fraction of a decibel.
    """
    import FreeCAD
    import numpy as np

    from emstudio.post import dishfeed
    from emstudio.solvers.openems import runner

    block = _tutorial_block()
    check("5. docs/TUTORIALS.md carries the tutorial-42-pipe-feed block",
          bool(block) and 'port.PortType = "CircWaveguide"' in block
          and "PORT_Z = 15.0" in block)
    if not block:
        return
    FreeCAD.setActiveDocument(FreeCAD.newDocument("circ_tutorial").Name)
    ns = {}
    exec(compile(block, "tutorial-42-pipe-feed", "exec"), ns)
    print("  .... solving tutorial 42's pipe feed")
    try:
        res = runner.run(ns["ana"], ns["solver"],
                         workdir=os.path.join(work, "tutorial"))
    except Exception as exc:            # the truncated probe plane lands here
        check("5a. the tutorial's model solves (whole-number corners and all)",
              False, str(exc)[:160])
        return
    f = np.asarray(res.freq)
    s11 = 20.0 * np.log10(np.abs(np.asarray(res.s11)))
    k = int(np.argmin(np.abs(f - 10.5e9)))
    check("5a. the tutorial's model solves (whole-number corners and all) "
          "and its open end is a fair match at 10.5 GHz",
          np.all(np.isfinite(s11)) and s11[k] <= TUT_S11_MAX_DB,
          "|S11| = %.2f dB" % s11[k])
    ff = min(res.farfields, key=lambda x: abs(x.freq - 10.5e9))
    peak = float(np.max(ff.gain))
    check("5b. peak gain at 10.5 GHz",
          abs(ff.freq - 10.5e9) < 1e6 and TUT_GAIN_DBI[0] <= peak <= TUT_GAIN_DBI[1],
          "%.2f dBi at %.3f GHz" % (peak, ff.freq / 1e9))
    rows = dishfeed.sweep(ff, [0.25, 0.30, 0.35, 0.40, 0.45, 0.50, 0.60], axis="+z")
    one = [r for r in rows if abs(r["f_over_d"] - 0.40) < 1e-9][0]
    check("5c. aperture efficiency and spillover at f/D 0.40, linear along "
          "the Direction the port was given",
          TUT_APERTURE[0] <= one["aperture"] <= TUT_APERTURE[1]
          and TUT_SPILL[0] <= one["spillover"] <= TUT_SPILL[1]
          and one["polarization"] == "linear",
          "aperture %.1f %%, spillover %.1f %%, %s" % (
              100 * one["aperture"], 100 * one["spillover"], one["polarization"]))
    best = max(rows, key=lambda r: r["aperture"])
    check("5d. the edge taper at f/D 0.40, and the f/D the feed suits best",
          TUT_TAPER_DB[0] <= one["taper_db"] <= TUT_TAPER_DB[1]
          and TUT_BEST_FD[0] <= best["f_over_d"] <= TUT_BEST_FD[1],
          "taper %.1f dB, best f/D %.2f" % (one["taper_db"], best["f_over_d"]))
    deep = [r for r in rows if abs(r["f_over_d"] - 0.25) < 1e-9][0]
    flat = [r for r in rows if abs(r["f_over_d"] - 0.60) < 1e-9][0]
    check("5d2. the figures the tutorial's 'Reading the curves' quotes: a "
          "deep dish catches 93 % and is lit 66 %, 13 dB down at the rim; a "
          "shallow one catches 60 % and is lit 96 %",
          abs(deep["spillover"] - 0.932) < 0.025 and abs(deep["illumination"] - 0.663) < 0.03
          and abs(deep["taper_db"] - 13.2) < 1.0
          and abs(flat["spillover"] - 0.601) < 0.03 and abs(flat["illumination"] - 0.964) < 0.02,
          "f/D 0.25: %.1f %%, %.1f %%, %.1f dB; f/D 0.60: %.1f %%, %.1f %%" % (
              100 * deep["spillover"], 100 * deep["illumination"], deep["taper_db"],
              100 * flat["spillover"], 100 * flat["illumination"]))
    origin = (ff.meta or {}).get("phase_origin_mm")
    z = (origin[2] + 1e3 * one["phase_centre_m"]) if origin else float("nan")
    check("5e. the dish's focus is named as a MODEL point, just outside the "
          "pipe's mouth at z = 60 mm",
          origin is not None and TUT_FOCUS_Z_MM[0] <= z <= TUT_FOCUS_Z_MM[1],
          "origin %r, focus z = %.2f mm" % (origin, z))
    FreeCAD.closeDocument(FreeCAD.ActiveDocument.Name)


def main():
    print("== openEMS round waveguide port (TE11) on a 20.2 mm pipe ==")

    from emstudio.setup.solvers import find_openems_python
    python = find_openems_python()
    if not python:
        print("  skip — openEMS python modules not installed")
        return 0
    try:
        import FreeCAD  # noqa: F401
    except Exception:
        print("  skip — needs freecadcmd for the deck/geometry checks")
        return 0

    work = tempfile.mkdtemp(prefix="emstudio_circwg_")
    try:
        _deck_section(work)

        # -- 2. the matched pipe, straight through openEMS -------------------
        print("  .... solving the matched pipe (2 short runs)")
        s11, ratio = _run_rig(python, None)
        check("2a. a matched pipe reflects (almost) nothing above 10 GHz",
              s11 <= MATCH_S11_MAX_DB, "worst |S11| = %.2f dB" % s11)
        check("2b. ...and accepts all the power offered to it",
              abs(ratio - 1.0) <= MATCH_PACC_TOL,
              "worst P_acc/P_inc = %.4f" % ratio)
        # The mutation proof, run: the reference the writer must NOT hand
        # this port (check 1c) breaks the same rig.
        bad_s11, bad_ratio = _run_rig(python, 50.0)
        check("2c. NEGATIVE CONTROL: a 50-ohm reference breaks the split on "
              "the same pipe",
              bad_s11 > MATCH_S11_MAX_DB and abs(bad_ratio - 1.0) > MATCH_PACC_TOL,
              "|S11| = %.2f dB, P_acc/P_inc = %.4f" % (bad_s11, bad_ratio))

        _product_section(work)
        _tutorial_section(work)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    if FAILURES:
        print("ROUND WAVEGUIDE PORT GATE FAILED (%d)" % len(FAILURES))
        return 1
    print("ROUND WAVEGUIDE PORT GATE PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
