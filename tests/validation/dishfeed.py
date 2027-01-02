# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: dish-feed efficiencies against closed forms.

``emstudio/post/dishfeed.py`` turns a feed's far field into the three numbers
a dish builder wants (spillover, illumination, aperture efficiency against
f/D) and the point on the feed to put at the focus. It is all integration, so
it is checked on feeds whose integrals are known.

**The benchmark: G = 2(n+1) cos^n(theta)** in the forward half space and
nothing behind — the feed model every reflector text uses, because both
integrals close:

    spillover  = 1 - cos^(n+1)(psi0)
    aperture   = cot^2(psi0/2) | INT_0^psi0 sqrt(G) tan(psi/2) dpsi |^2

and for n = 2 the second is the printed textbook result
24 { sin^2(psi0/2) + ln[cos(psi0/2)] }^2 cot^2(psi0/2), which is checked as
well so the reference integral here is itself held by a formula nobody in
this repo typed twice.

⛳ MEASURED while this was written, on the solvers' own 5-degree grid:
n = 2, 4, 8 at f/D 0.30 / 0.45 / 0.65 agree with the closed forms to better
than 0.5 % of full scale. Two faults were caught by exactly these numbers
before the module was ever used: a linear feed was classed as circular
(half its power counted as crossed: every aperture figure exactly halved),
and the whole-sphere power was taken on a coarser rule than the cone's
(spillover 100.4 % for n = 8).

The feed is given as FIELD COMPONENTS on a theta/phi grid, exactly as a
solver hands them over, in four ways the engine must not care about: pointed
along +z or along +x; linear or circular; with its phase taken about its own
centre or about a point 12 mm behind it (which ``phase_centre`` must find).

FAST tier: numpy only, no FreeCAD, no solver.

Run:  python3 tests/validation/dishfeed.py
"""

import math
import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import numpy as np  # noqa: E402

FAILURES = []

#: Full-scale agreement asked of an efficiency. Measured worst case 0.0045
#: (the n = 8 beam, 22 dB down at a 58-degree rim, on 5-degree samples).
TOL = 0.006
FREQ = 10.0e9


def check(name, ok, detail=""):
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


def _grid():
    th = np.arange(0.0, 180.1, 5.0)       # the deck's own far-field grid
    ph = np.arange(0.0, 360.0, 5.0)
    return th, ph


def _feed(n, kind="linear", axis="z", shift_m=0.0):
    """A cos^n feed as a FarFieldResult with field components.

    Built as a Cartesian E vector and projected onto theta-hat / phi-hat, so
    pointing it along x is a change of two symbols and not a second
    derivation that could hide the same mistake as the engine's.
    """
    from emstudio.post.farfield import FarFieldResult

    th, ph = _grid()
    T, P = np.meshgrid(np.radians(th), np.radians(ph), indexing="ij")
    r = np.stack([np.sin(T) * np.cos(P), np.sin(T) * np.sin(P), np.cos(T)], -1)
    if axis == "z":
        a, u, v = np.eye(3)[2], np.eye(3)[0], np.eye(3)[1]
    elif axis == "-z":                     # along -z: (u, v, a) = (x, -y, -z)
        a, u, v = -np.eye(3)[2], np.eye(3)[0], -np.eye(3)[1]
    else:                                  # along +x: (u, v, a) = (y, z, x)
        a, u, v = np.eye(3)[0], np.eye(3)[1], np.eye(3)[2]
    cpsi = r @ a
    psi = np.arccos(np.clip(cpsi, -1.0, 1.0))
    xi = np.arctan2(r @ v, r @ u)
    amp = math.sqrt(2.0 * (n + 1)) * np.where(
        cpsi > 0.0, np.clip(cpsi, 0.0, 1.0) ** (n / 2.0), 0.0)
    # Ludwig-3 basis carried from the axis to each direction
    rho = np.cos(xi)[..., None] * u + np.sin(xi)[..., None] * v
    tan = -np.sin(xi)[..., None] * u + np.cos(xi)[..., None] * v
    psi_hat = np.cos(psi)[..., None] * rho - np.sin(psi)[..., None] * a
    ur = np.cos(xi)[..., None] * psi_hat - np.sin(xi)[..., None] * tan
    vr = np.sin(xi)[..., None] * psi_hat + np.cos(xi)[..., None] * tan
    if kind == "linear":
        e = amp[..., None] * ur
    else:                                  # right-hand about the axis
        e = amp[..., None] * (ur - 1j * vr) / math.sqrt(2.0)
    if shift_m:
        k = 2.0 * math.pi * FREQ / 299792458.0
        # a source standing shift_m along the axis from the phase origin
        # (e^{+jwt}): its far field carries exp(+j k d cos psi)
        e = e * np.exp(1j * k * shift_m * cpsi)[..., None]
    th_hat = np.stack([np.cos(T) * np.cos(P), np.cos(T) * np.sin(P), -np.sin(T)], -1)
    ph_hat = np.stack([-np.sin(P), np.cos(P), np.zeros_like(P)], -1)
    ff = FarFieldResult(FREQ, th, ph,
                        10.0 * np.log10(np.maximum(amp ** 2, 1e-12)))
    ff.set_polarization(np.sum(e * th_hat, -1), np.sum(e * ph_hat, -1))
    return ff


def _regrid(ff, rows=None, cols=None, phi=None):
    """The same pattern on a cut-down or re-labelled grid (rows of theta,
    columns of phi, and what those columns are called)."""
    from emstudio.post.farfield import FarFieldResult

    rows = np.arange(len(ff.theta)) if rows is None else np.asarray(rows)
    cols = np.arange(len(ff.phi)) if cols is None else np.asarray(cols)
    ph = np.asarray(ff.phi, dtype=float)[cols] if phi is None else np.asarray(phi)
    out = FarFieldResult(ff.freq, np.asarray(ff.theta)[rows], ph,
                         np.asarray(ff.gain)[np.ix_(rows, cols)])
    out.set_polarization(np.asarray(ff.e_theta)[np.ix_(rows, cols)],
                         np.asarray(ff.e_phi)[np.ix_(rows, cols)])
    return out


def _exact(n, f_over_d):
    psi0 = 2.0 * math.atan(1.0 / (4.0 * f_over_d))
    t = np.linspace(0.0, psi0, 200001)
    y = math.sqrt(2.0 * (n + 1)) * np.cos(t) ** (n / 2.0) * np.tan(t / 2.0)
    integral = float(np.sum(0.5 * (y[1:] + y[:-1]) * np.diff(t)))
    return (1.0 - math.cos(psi0) ** (n + 1),
            integral ** 2 / math.tan(psi0 / 2.0) ** 2, psi0)


def main():
    print("== dish-feed efficiencies vs the cos^n closed forms ==")
    from emstudio.post import dishfeed as D

    check("1. the rim angle: f/D 0.25 puts the rim at 90 degrees, 0.65 at "
          "42.08", abs(D.rim_half_angle_deg(0.25) - 90.0) < 1e-9
          and abs(D.rim_half_angle_deg(0.65) - 42.075) < 0.01)

    # -- 2. the textbook's own n = 2 formula holds the reference integral ---
    worst = 0.0
    for fd in (0.3, 0.45, 0.65):
        _s, ap, t0 = _exact(2, fd)
        book = (24.0 * (math.sin(t0 / 2) ** 2 + math.log(math.cos(t0 / 2))) ** 2
                / math.tan(t0 / 2) ** 2)
        worst = max(worst, abs(ap - book))
    check("2. the reference integral reproduces the printed n = 2 result",
          worst < 1e-6, "worst difference %.2e" % worst)

    # -- 3. the engine on nine cases -----------------------------------------
    rows, worst_s, worst_a = [], 0.0, 0.0
    for n in (2, 4, 8):
        ff = _feed(n)
        for fd in (0.3, 0.45, 0.65):
            r = D.efficiencies(ff, fd, phase_centre_m=0.0)
            es, ea, _t = _exact(n, fd)
            worst_s = max(worst_s, abs(r["spillover"] - es))
            worst_a = max(worst_a, abs(r["aperture"] - ea))
            rows.append((n, fd, r, es, ea))
    check("3a. spillover matches 1 - cos^(n+1)(psi0) for n = 2, 4, 8 at "
          "f/D 0.30, 0.45, 0.65", worst_s < TOL, "worst %.4f" % worst_s)
    check("3b. aperture efficiency matches the closed form on the same nine",
          worst_a < TOL, "worst %.4f" % worst_a)
    check("3c. no spillover above 100 % (the two power integrals use one rule)",
          all(r["spillover"] <= 1.0 + 1e-9 for _n, _f, r, _s, _a in rows),
          "max %.5f" % max(r["spillover"] for _n, _f, r, _s, _a in rows))
    check("3d. illumination is aperture / spillover, and a linear feed is "
          "recognised as linear",
          all(abs(r["illumination"] * r["spillover"] - r["aperture"]) < 1e-12
              and r["polarization"] == "linear" for _n, _f, r, _s, _a in rows))
    n, fd, r, es, ea = rows[4]                 # n = 4 at f/D 0.45
    check("3e. the edge taper of cos^4 at a 58.1-degree rim is "
          "-40 log10(cos) = 11.07 dB",
          abs(r["taper_db"] - (-40.0 * math.log10(math.cos(math.radians(
              r["rim_deg"]))))) < 0.05, "%.2f dB" % r["taper_db"])
    check("3f. a feed with nothing behind it reports nothing behind it",
          r["behind"] < 1e-3, "%.4f" % r["behind"])

    # -- 4. things the engine must not care about ---------------------------
    base = D.efficiencies(_feed(4), 0.45)
    rc = D.efficiencies(_feed(4, kind="circular"), 0.45)
    check("4a. the same pattern circularly polarised gives the same "
          "figures, and its hand is named",
          abs(rc["aperture"] - base["aperture"]) < 2e-3
          and rc["polarization"] == "rhcp",
          "%.4f against %.4f, %s" % (rc["aperture"], base["aperture"],
                                     rc["polarization"]))
    wrong = D.efficiencies(_feed(4, kind="circular"), 0.45, polarization="lhcp")
    check("4b. ...and asked for the OTHER hand it finds no aperture "
          "efficiency at all (crossed power is not counted)",
          wrong["aperture"] < 1e-3, "%.5f" % wrong["aperture"])
    rx = D.efficiencies(_feed(4, axis="x"), 0.45, axis="+x")
    check("4c. pointed along +x and told so, the figures are the same",
          abs(rx["aperture"] - base["aperture"]) < TOL
          and abs(rx["spillover"] - base["spillover"]) < TOL,
          "aperture %.4f, spillover %.4f" % (rx["aperture"], rx["spillover"]))
    rp = D.efficiencies(_feed(4, axis="x"), 0.45, axis="peak")
    check("4d. ...and 'peak' finds that axis by itself",
          abs(rp["aperture"] - base["aperture"]) < TOL,
          "%.4f" % rp["aperture"])
    rz = D.efficiencies(_feed(4, axis="x"), 0.45, axis="+z")
    check("4e. CONTROL: the +x feed read along +z is NOT the same (so 4c "
          "can fail)", abs(rz["aperture"] - base["aperture"]) > 0.2,
          "%.4f" % rz["aperture"])

    # -- 5. the phase centre -------------------------------------------------
    shifted = _feed(4, shift_m=0.012)
    lost = D.efficiencies(shifted, 0.45, phase_centre_m=0.0)["aperture"]
    d, best = D.phase_centre(shifted, 0.45)
    check("5a. a feed standing 12 mm in FRONT of the phase origin, read about "
          "that origin, loses aperture efficiency", lost < base["aperture"] - 0.02,
          "%.4f against %.4f" % (lost, base["aperture"]))
    check("5b. phase_centre finds it at +12 mm (toward the dish, not behind), "
          "to a tenth of a millimetre, and the efficiency there is the "
          "unshifted feed's",
          abs(d - 0.012) < 1e-4 and abs(best - base["aperture"]) < 1e-3,
          "%.3f mm, %.4f" % (d * 1e3, best))
    again = D.efficiencies(shifted, 0.45, phase_centre_m=d)["aperture"]
    check("5c. efficiencies(phase_centre_m=...) applies that same shift",
          abs(again - best) < 1e-9, "%.4f" % again)
    auto = D.efficiencies(shifted, 0.45)
    check("5d. by default the focus is put at the phase centre: the shifted "
          "feed reports the unshifted feed's efficiency and says where",
          abs(auto["aperture"] - base["aperture"]) < 1e-3
          and abs(auto["phase_centre_m"] - 0.012) < 1e-4,
          "%.4f at %.3f mm" % (auto["aperture"], auto["phase_centre_m"] * 1e3))

    # -- 6. a sweep is the single calls --------------------------------------
    sw = D.sweep(_feed(4), [0.3, 0.45, 0.65])
    check("6. sweep() returns what three single calls return",
          all(abs(a["aperture"] - D.efficiencies(_feed(4), a["f_over_d"])
                  ["aperture"]) < 1e-12 for a in sw))

    # -- 7. refusals ----------------------------------------------------------
    from emstudio.post.farfield import FarFieldResult
    th, ph = _grid()
    bare = FarFieldResult(FREQ, th, ph, np.zeros((th.size, ph.size)))
    try:
        D.efficiencies(bare, 0.45)
        said = None
    except ValueError as exc:
        said = str(exc)
    check("7. a pattern with no field components is refused, not guessed at",
          said is not None and "field components" in said, str(said)[:80])

    # -- 8. the model point the phase centre is measured from -------------------
    # The tab can only say WHERE to put the dish's focus if it knows the point
    # the far field's phases are referred to. The openEMS runner reads it back
    # from the deck that ran (CalcNF2FF's ``center``, metres); a wrong unit or
    # a wrong axis order here would send the user to the wrong place by a
    # factor of a thousand or onto the wrong axis, with every other number right.
    import tempfile
    from emstudio.solvers.openems import runner as R
    with tempfile.TemporaryDirectory() as td:
        d1 = os.path.join(td, "a.py")
        with open(d1, "w", encoding="utf-8") as fh:
            fh.write("theta = 1\nff = nf2ff_box.CalcNF2FF(sim_path, f_ff_list, "
                     "theta, phi, center=[0.001, -0.002, -0.0255])\n")
        d2 = os.path.join(td, "b.py")
        with open(d2, "w", encoding="utf-8") as fh:
            fh.write("# a deck with no far field\n")
        got = R._phase_origin_mm(d1)
        none = (R._phase_origin_mm(d2), R._phase_origin_mm(os.path.join(td, "nope.py")))
    check("8a. the pattern's phase origin is read from the deck that ran, in "
          "mm and in x, y, z order",
          got is not None and max(abs(g - w) for g, w in
                                  zip(got, (1.0, -2.0, -25.5))) < 1e-9, str(got))
    check("8b. a deck with no far field, or no deck, gives no origin (the tab "
          "then keeps its plain wording) and not a made-up one",
          none == (None, None), str(none))

    # -- 9. what the one review round found (2026-12-30) ------------------------
    # Each of these returned a confident wrong number before it was fixed.
    lam = 299792458.0 / FREQ
    base = D.efficiencies(_feed(8), 0.45)
    worst_ap = worst_tp = worst_d = 0.0
    for wl in (2.5, 3.5, 8.0, -5.0):
        r = D.efficiencies(_feed(8, shift_m=wl * lam), 0.45)
        worst_ap = max(worst_ap, abs(r["aperture"] - base["aperture"]))
        worst_tp = max(worst_tp, abs(r["taper_db"] - base["taper_db"]))
        worst_d = max(worst_d, abs(r["phase_centre_m"] - wl * lam))
        if not r["phase_centre_found"]:
            worst_d = float("inf")
    check("9a. a feed 2.5, 3.5, 8 and -5 wavelengths from the phase origin is "
          "FOUND there and reads the same aperture and the same edge taper as "
          "at the origin (the search once stopped at 3 wavelengths and said "
          "nothing; the taper once moved 1.5 dB with the offset)",
          worst_d < 1e-4 and worst_ap < 0.003 and worst_tp < 0.05,
          "worst: position %.3f mm, aperture %.4f, taper %.3f dB" % (
              1e3 * worst_d, worst_ap, worst_tp))
    far = _feed(8, shift_m=3.5 * lam)
    try:
        D.phase_centre(far, 0.45, span_wavelengths=1.0, limit_wavelengths=2.0)
        said = None
    except ValueError as exc:
        said = str(exc)
    feed = D._ready(far, "+z", "auto")
    edge = D._best_shift(feed, math.radians(D.rim_half_angle_deg(0.45)), 1.0, 2.0)
    check("9b. a phase centre beyond the search's limit is REPORTED as not "
          "found, never returned as the window's edge",
          said is not None and "not found" in said and edge[2] is False
          and abs(abs(edge[0]) - 2.0 * lam) < 1e-9, "%s | %r" % (said, edge[2]))
    half = _regrid(_feed(8, axis="x"), rows=np.arange(0, 19))      # theta 0..90
    try:
        D.efficiencies(half, 0.45, axis="+x")
        said = None
    except ValueError as exc:
        said = str(exc)
    check("9c. a pattern that stops at the horizon (a run over a ground "
          "plane) is refused in words: its missing half was once filled in "
          "from the horizon row",
          said is not None and "whole sphere" in said, str(said)[:90])
    ref = _feed(8, kind="rhcp", shift_m=0.012)
    n_ph = len(ref.phi)
    roll = np.roll(np.arange(n_ph), n_ph // 2)                      # -180..175
    rolled = _regrid(ref, cols=roll, phi=np.asarray(ref.phi)[roll] - 360.0 * (
        np.asarray(ref.phi)[roll] >= 180.0))
    closed = _regrid(ref, cols=np.append(np.arange(n_ph), 0),
                     phi=np.append(np.asarray(ref.phi), 360.0))
    r0 = D.efficiencies(ref, 0.45)
    worst = max(abs(D.efficiencies(x, 0.45)[k] - r0[k])
                for x in (rolled, closed)
                for k in ("aperture", "spillover", "phase_centre_m"))
    check("9d. the same pattern with phi written -180..175, or closed at 360, "
          "gives the same figures (read as it came, the first lost a fifth "
          "of its aperture)", rolled.phi[0] == -180.0 and worst < 1e-9,
          "worst difference %.2e" % worst)
    down = D.efficiencies(_feed(4, axis="-z", shift_m=0.012), 0.45, axis="-z")
    check("9e. a feed pointing along -z, standing 12 mm along ITS axis, is "
          "found +12 mm along that axis and reads the +z feed's figures",
          abs(down["phase_centre_m"] - 0.012) < 1e-4
          and abs(down["aperture"] - D.efficiencies(_feed(4), 0.45)["aperture"]) < 0.003,
          "%.3f mm, %.4f" % (1e3 * down["phase_centre_m"], down["aperture"]))

    # -- 10. the feed's own match, a figure of its own (v1.18.0) ------------
    f = np.array([10.0e9, 10.2e9, 10.4e9])
    s = np.array([0.5 + 0j, 0.0 + 0j, 0.0 - 0.5j])
    m = [D.mismatch_efficiency(x, f, s) for x in (10.0e9, 10.2e9, 10.4e9, 10.1e9)]
    check("10a. the feed accepts 1 - |S11|^2 of the power offered: 0.75 at "
          "|S11| 0.5 (whatever its phase), 1 at a perfect match, and halfway "
          "between two sweep points the mean of the two POWERS (0.875)",
          np.allclose(m, [0.75, 1.0, 0.75, 0.875], atol=1e-12), repr(m))
    check("10b. no match is given outside the sweep (never extrapolated), for "
          "an empty sweep, or where the sweep holds no finite value",
          D.mismatch_efficiency(9.9e9, f, s) is None
          and D.mismatch_efficiency(10.5e9, f, s) is None
          and D.mismatch_efficiency(10.2e9, [], []) is None
          and D.mismatch_efficiency(10.1e9, f, [0.5, float("nan"), 0.5]) is None)
    check("10c. a port reading |S11| > 1 is clamped to accepting nothing, "
          "never a negative efficiency; an unsorted sweep reads the same",
          D.mismatch_efficiency(10.0e9, f, [1.2, 0.0, 0.0]) == 0.0
          and abs(D.mismatch_efficiency(10.1e9, f[::-1], s[::-1]) - 0.875) < 1e-12)
    base = D.efficiencies(_feed(4), 0.45)
    check("10d. the match is NOT in the pattern's figures: efficiencies() "
          "returns no such key, so nothing can fold it into 'aperture'",
          not any("match" in k for k in base), ", ".join(sorted(base)))

    if FAILURES:
        print("DISH FEED GATE FAILED (%d)" % len(FAILURES))
        return 1
    print("DISH FEED GATE PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
