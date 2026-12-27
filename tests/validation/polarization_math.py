# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: the polarisation maths of a far-field pattern, no solver.

``emstudio.post.farfield.FarFieldResult`` derives right/left-hand gain, axial
ratio and co/cross-polar levels from the complex E_theta / E_phi a backend
hands it. Every field below is written down in closed form, so every number
this gate expects is known before any code runs. The HAND convention itself
is pinned against a live solve by ``polarization_openems.py``; this gate holds
the arithmetic and the file contract, and runs in CI.

Run:  python3 tests/validation/polarization_math.py
Pass: exit 0 and 'POLARIZATION MATH GATE PASSED'.
"""

import os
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


def _raises(fn):
    try:
        fn()
    except (ValueError, KeyError):
        return True
    return False


def main():
    import numpy as np

    from emstudio.post.farfield import (AXIAL_RATIO_CAP_DB, GAIN_FLOOR_DBI,
                                        FarFieldResult)

    theta = np.arange(0.0, 180.1, 5.0)
    phi = np.arange(0.0, 360.0, 5.0)
    T, P = np.meshgrid(np.deg2rad(theta), np.deg2rad(phi), indexing="ij")
    # A broadside beam along +Z, peak linear gain 4 (6.02 dBi).
    amp = 2.0 * np.cos(T / 2.0) ** 2
    gain = 10.0 * np.log10(np.maximum(amp ** 2, 1e-30))

    def pattern(e_theta, e_phi, g=gain):
        ff = FarFieldResult(2.4e9, theta, phi, g)
        ff.set_polarization(e_theta, e_phi)
        return ff

    check("a pattern with no components says so, and refuses to invent them",
          not FarFieldResult(2.4e9, theta, phi, gain).has_polarization
          and _raises(FarFieldResult(2.4e9, theta, phi, gain).axial_ratio_db))

    # --- right-hand circular: E = (theta-hat - j phi-hat)/sqrt(2), e^{+jwt} ---
    spin = np.exp(-1j * P)                    # single-valued at the pole
    rhcp = pattern(amp / np.sqrt(2) * spin, -1j * amp / np.sqrt(2) * spin)
    ar = rhcp.axial_ratio_db()
    check("theta-hat - j phi-hat is RIGHT-hand: axial ratio 0 dB everywhere",
          float(np.max(np.abs(ar))) < 1e-9 and rhcp.sense(0, 0) == "right-hand",
          "max {0:.2e} dB".format(float(np.max(np.abs(ar)))))
    check("...all of the gain is RHCP, none LHCP",
          abs(rhcp.component_gain("rhcp")[0, 0] - 6.0206) < 1e-3
          and rhcp.component_gain("lhcp")[0, 0] == GAIN_FLOOR_DBI,
          "RHCP {0:.4f} dBic, LHCP {1:.1f}".format(
              rhcp.component_gain("rhcp")[0, 0],
              rhcp.component_gain("lhcp")[0, 0]))
    co, cross, label = rhcp.co_cross()
    check("...and co-polar is the RHCP part", label == "co-polar = RHCP"
          and abs(co[0, 0] - 6.0206) < 1e-3 and cross[0, 0] == GAIN_FLOOR_DBI,
          label)

    lhcp = pattern(amp / np.sqrt(2) * spin, +1j * amp / np.sqrt(2) * spin)
    check("the conjugate field is LEFT-hand, co-polar = LHCP",
          lhcp.sense(0, 0) == "left-hand"
          and lhcp.co_cross()[2] == "co-polar = LHCP"
          and abs(lhcp.component_gain("lhcp")[0, 0] - 6.0206) < 1e-3)

    # --- an ellipse of known shape: axes 2 : 1 -> 20 log10(2) = 6.02 dB ---
    k = 1.0 / np.sqrt(5.0)                    # keeps |E|^2 = amp^2
    ell = pattern(2.0 * k * amp * spin, -1j * k * amp * spin)
    ar0 = float(ell.axial_ratio_db()[0, 0])
    check("a 2:1 ellipse reads 6.02 dB axial ratio, right-hand",
          abs(ar0 - 6.0206) < 1e-3 and ell.sense(0, 0) == "right-hand",
          "{0:.4f} dB".format(ar0))
    rh, lh = ell.component_gain("rhcp"), ell.component_gain("lhcp")
    check("...its two hands add back to the total",
          abs(10 * np.log10(10 ** (rh[0, 0] / 10) + 10 ** (lh[0, 0] / 10))
              - gain[0, 0]) < 1e-6)

    # --- linear, X-polarised (Ludwig-3): E = theta cos(phi) - phi sin(phi) ---
    lin = pattern(amp * np.cos(P), -amp * np.sin(P))
    co, cross, label = lin.co_cross()
    check("an X-polarised beam: Ludwig-3 at 0 deg, no cross-polar anywhere",
          label == "co-polar = linear, Ludwig-3, 0 deg from +X"
          and float(np.max(np.abs(co - lin.gain))) < 1e-6
          and float(cross.max()) == GAIN_FLOOR_DBI, label)
    check("...axial ratio at the cap, and the two hands 3.01 dB under the total",
          float(lin.axial_ratio_db()[0, 0]) == AXIAL_RATIO_CAP_DB
          and abs(lin.gain[0, 0] - lin.component_gain("rhcp")[0, 0] - 3.0103) < 1e-3
          and abs(lin.component_gain("rhcp")[0, 0]
                  - lin.component_gain("lhcp")[0, 0]) < 1e-9)
    tilt = np.deg2rad(30.0)
    slant = pattern(amp * np.cos(P - tilt), -amp * np.sin(P - tilt))
    label = slant.co_cross()[2]
    check("the same beam turned 30 deg is found at 30 deg",
          label == "co-polar = linear, Ludwig-3, 30 deg from +X", label)

    # --- the same X-polarised beam facing DOWN (-Z) ---
    # At theta = 180 theta-hat is (-cos phi, -sin phi, 0): an X-polarised
    # field is E_theta = -cos(phi), E_phi = -sin(phi). The +Z formula applied
    # here calls a clean linear beam cross-polarised (review, 2026-12-27).
    amp_dn = 2.0 * np.sin(T / 2.0) ** 2
    gain_dn = 10.0 * np.log10(np.maximum(amp_dn ** 2, 1e-30))
    down = pattern(-amp_dn * np.cos(P), -amp_dn * np.sin(P), g=gain_dn)
    co, cross, label = down.co_cross()
    check("an X-polarised beam toward -Z: Ludwig-3 about -Z at 0 deg, no "
          "cross-polar anywhere",
          label == "co-polar = linear, Ludwig-3 about -Z, 0 deg from +X"
          and float(np.max(np.abs(co - down.gain))) < 1e-6
          and float(cross.max()) == GAIN_FLOOR_DBI,
          "{0}; cross max {1:.1f}".format(label, float(cross.max())))
    # ...and the answer may not depend on which phi column the peak's argmax
    # lands in: at the pole every column is the same direction.
    labels = set()
    for j_pk in (0, 9, 21, 45):
        g2 = gain_dn.copy()
        g2[-1, j_pk] += 1e-9
        labels.add(pattern(-amp_dn * np.cos(P), -amp_dn * np.sin(P),
                           g=g2).co_cross()[2])
    check("...whichever phi column holds the peak", len(labels) == 1
          and labels == {label}, repr(sorted(labels)))
    slant_dn = pattern(-amp_dn * np.cos(P - tilt), -amp_dn * np.sin(P - tilt),
                       g=gain_dn)
    label = slant_dn.co_cross()[2]
    check("...and turned 30 deg it is found at 30 deg",
          label == "co-polar = linear, Ludwig-3 about -Z, 30 deg from +X", label)

    # --- a Z dipole: E_theta = sin(theta), peak on the horizon ---
    dip_amp = np.sqrt(1.5) * np.sin(T)
    dip_gain = 10.0 * np.log10(np.maximum(dip_amp ** 2, 1e-30))
    dip = pattern(dip_amp.astype(complex), np.zeros_like(dip_amp, dtype=complex),
                  g=dip_gain)
    co, cross, label = dip.co_cross()
    check("a beam on the horizon is NOT given a Ludwig-3 reference about +Z",
          label == "co-polar = E-theta" and float(cross.max()) == GAIN_FLOOR_DBI,
          label)
    check("an exact null (the dipole's axis) reports the axial-ratio cap, "
          "not NaN", float(dip.axial_ratio_db()[0, 0]) == AXIAL_RATIO_CAP_DB
          and bool(np.all(np.isfinite(dip.axial_ratio_db()))))

    # --- the file an openEMS deck writes beside its pattern ---
    with tempfile.TemporaryDirectory() as tmp:
        def write(path, f_hz, e_th, e_ph, th=theta, ph=phi, skip=None):
            rows = []
            for i, t in enumerate(th):
                for j, p in enumerate(ph):
                    if skip == (i, j):
                        continue
                    rows.append((f_hz, t, p, e_th[i, j].real, e_th[i, j].imag,
                                 e_ph[i, j].real, e_ph[i, j].imag))
            np.savetxt(path, np.asarray(rows), delimiter=",", comments="",
                       header=FarFieldResult.POL_CSV_HEADER)

        good = os.path.join(tmp, "pol.csv")
        write(good, 2.4e9, ell.e_theta, ell.e_phi)
        back = FarFieldResult(2.4e9, theta, phi, gain)
        back.load_polarization_csv(good)
        check("the component file round-trips exactly",
              float(np.max(np.abs(back.e_theta - ell.e_theta))) < 1e-12
              and float(np.max(np.abs(back.e_phi - ell.e_phi))) < 1e-12)
        saved = os.path.join(tmp, "saved.csv")
        ell.save_polarization_csv(saved)
        with open(good) as fa, open(saved) as fb:
            same = fa.read() == fb.read()
        check("...and what the container saves is byte for byte the file a "
              "deck writes (NEC-2 runs save theirs this way)", same)

        other_f = os.path.join(tmp, "f.csv")
        write(other_f, 2.5e9, ell.e_theta, ell.e_phi)
        check("a component file for ANOTHER frequency is refused",
              _raises(lambda: FarFieldResult(2.4e9, theta, phi, gain)
                      .load_polarization_csv(other_f)))
        other_g = os.path.join(tmp, "g.csv")
        write(other_g, 2.4e9, ell.e_theta, ell.e_phi, ph=phi + 1.0)
        check("...for another angular grid is refused",
              _raises(lambda: FarFieldResult(2.4e9, theta, phi, gain)
                      .load_polarization_csv(other_g)))
        holed = os.path.join(tmp, "h.csv")
        write(holed, 2.4e9, ell.e_theta, ell.e_phi, skip=(3, 7))
        check("...with a direction missing is refused",
              _raises(lambda: FarFieldResult(2.4e9, theta, phi, gain)
                      .load_polarization_csv(holed)))
    check("components of the wrong shape are refused",
          _raises(lambda: FarFieldResult(2.4e9, theta, phi, gain)
                  .set_polarization(ell.e_theta[:-1], ell.e_phi[:-1])))

    if FAILURES:
        print("POLARIZATION MATH GATE FAILED: {0}".format(FAILURES))
        return 1
    print("POLARIZATION MATH GATE PASSED")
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
        raise SystemExit("polarization-math validation failed: {0}".format(exc))
    if rc != 0:
        raise SystemExit("polarization-math validation failed")
    sys.exit(0)
