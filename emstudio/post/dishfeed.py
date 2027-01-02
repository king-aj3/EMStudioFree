# SPDX-License-Identifier: LGPL-2.1-or-later
"""How well a feed's pattern lights a parabolic dish.

A dish builder does not want the feed's gain; they want to know what fraction
of the dish's area the feed turns into gain, for THEIR dish — and where along
the feed to put the focus. Both are integrals over the pattern the solver
already returned, so they cost nothing more than the run.

For a prime-focus paraboloid of focal ratio f/D the rim sits at a half angle

    psi0 = 2 atan(1 / (4 f/D))

off the feed's axis. With g(psi, xi) the feed's complex CO-POLAR amplitude,
normalised so that |g|^2 integrates to 4 pi over the whole sphere together
with the crossed component (so it is referred to RADIATED power):

    spillover     e_s  = power inside the cone psi <= psi0 / all power
    aperture      e_ap = cot^2(psi0/2) | (1/2pi) INT INT g tan(psi/2) dpsi dxi |^2
    illumination  e_i  = e_ap / e_s

``e_ap`` is the textbook aperture efficiency of the feed-plus-dish (Silver;
Balanis' "Antenna Theory", reflector chapter, gives the same integral for a
rotationally symmetric feed). ``e_i`` is therefore everything that is NOT
spillover — amplitude taper, phase error and crossed polarisation together —
which is how dish-feed curves are usually drawn: spillover falling with f/D,
illumination rising, their product peaking where the feed suits the dish.

⚠ WHAT IS NOT IN HERE, so nobody reads the number as the dish's gain:
blockage by the feed and its struts, surface error, and the feed's own
ohmic and mismatch loss. Multiply those in separately.

⚠ THE PATTERN MUST COVER THE WHOLE SPHERE for the spillover denominator.
A waveguide-fed openEMS model records nothing behind its port plane (the
far-field box is cut there on purpose), so its back lobe is missing from
"all power" and the spillover reads a little high. ``efficiencies`` reports
the fraction of the sphere's power found behind the feed so a caller can say
so.

PHASE CENTRE. A solver reports phase about whatever point it took as origin;
a feed's fields curve about its own phase centre, some way along the axis.
With e^{+jwt} phasors (FarFieldResult's convention, and both openEMS's and
NEC-2's), a source sitting a distance d along the axis from that origin
carries the factor exp(+j k d cos psi) in its far field. Taking that factor
OUT — multiplying g by exp(-j k d cos psi) — and looking for the d that
maximises e_ap finds where the fields really come from: the point to put at
the dish's focus. ``phase_centre`` scans for it. It depends on f/D (the cone
it is fitted over), as it does on a real feed.
⚠ The sign is the whole result. Written the other way round first, it placed
the phase centre of a lens feed 41 mm down inside its pipe instead of 13 mm
in front of the lens, where the lens's own drawing marks it (14 mm). The
efficiency is the same either way, so only a feed whose answer is known
shows it (tests/validation/dishfeed.py, check 5).

⚠ THE RAMP COMES OFF ON THE SOLVER'S OWN GRID, BEFORE ANY INTERPOLATION. A
feed standing d from the origin turns its phase by k d sin(theta) per radian
of angle: at d = 3 wavelengths that is 1.6 radians between two samples of a
5-degree grid, and interpolating THAT loses amplitude (measured: a cos^8 feed
2.5 wavelengths off read its edge taper 1.5 dB wrong and its aperture 2 %
low; at 4 wavelengths, 4.4 dB). Multiplying the solver's samples by
exp(-j k d cos psi) at their own directions is exact for any d, and what is
left is smooth. So every figure here is taken from the pattern re-referred to
the focus first, and the search for the phase centre does the same for each
candidate.

GUI-free and solver-free: numpy and a FarFieldResult carrying field
components (``has_polarization``).
"""

import math

import numpy as np

C0 = 299792458.0

#: Step of the feed-centred grid the pattern is resampled onto, degrees. The
#: solvers hand over 5-degree samples; a rim angle is not a multiple of 5, and
#: a cone cut on the coarse grid moves the spillover by whole percent. One
#: degree in psi (with the rim itself made a node) holds the closed-form
#: cos^n cases to better than 0.1 % (tests/validation/dishfeed.py).
_PSI_STEP_DEG = 1.0
_XI_STEP_DEG = 5.0

#: A feed whose on-axis axial ratio is below this is treated as circular, and
#: its stronger hand as the wanted polarisation. 3 dB is the usual line
#: between "circular" and "elliptical" (and FarFieldResult's CIRCULAR_AR_DB).
_CIRCULAR_AR_DB = 3.0


def _trapz(y, x, axis=-1):
    """Trapezoid rule. numpy renamed its own (trapz -> trapezoid, and the
    old name is gone from current releases), and this module runs on the
    numpy of whichever FreeCAD it is loaded in."""
    y = np.asarray(y)
    x = np.asarray(x, dtype=float)
    y = np.moveaxis(y, axis, -1)
    return np.sum(0.5 * (y[..., 1:] + y[..., :-1]) * np.diff(x), axis=-1)


def rim_half_angle_deg(f_over_d):
    """Half angle the dish's rim subtends at the focus, degrees."""
    f_over_d = float(f_over_d)
    if f_over_d <= 0.0:
        raise ValueError("f/D must be positive")
    return math.degrees(2.0 * math.atan(1.0 / (4.0 * f_over_d)))


def _unit(v):
    v = np.asarray(v, dtype=float)
    n = float(np.linalg.norm(v))
    if n <= 0.0:
        raise ValueError("zero-length axis")
    return v / n


_AXES = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+y": (0, 1, 0),
         "-y": (0, -1, 0), "+z": (0, 0, 1), "-z": (0, 0, -1)}


#: The phase-centre search starts over this many wavelengths either side of
#: the pattern's origin and DOUBLES while the best point sits on the edge of
#: the window, up to the limit. The origin of an openEMS pattern is the middle
#: of the simulation box, so a long horn's phase centre can be many
#: wavelengths from it; a fixed +/-3 wavelengths returned its own edge for a
#: feed 3.5 wavelengths off, with no sign that it had (review, 2026-12-30).
_SPAN_START_WL = 4.0
_SPAN_LIMIT_WL = 64.0
#: Coarse step of that search, wavelengths. The aperture integral's peak in d
#: is at least a quarter wavelength wide (a 90-degree rim; wider for a
#: shallower dish), so an eighth cannot step over it.
_COARSE_STEP_WL = 0.125
#: Fine pass: this many steps across one coarse step either side of the best
#: coarse point, then a parabola through the best three.
_FINE_STEPS = 40


class _Feed:
    """A pattern held on a grid centred on the feed's axis.

    Holds the complex E vector (Cartesian, scaled like the FarFieldResult:
    |E|^2 is linear gain) on the solver's own (theta, phi) grid, and hands
    out its azimuth averages on fixed one-degree rings about the axis, for
    the pattern re-referred to any point along that axis.
    """

    def __init__(self, ff, axis):
        if not getattr(ff, "has_polarization", False):
            raise ValueError("the pattern carries no field components, so "
                             "its co-polar part cannot be found")
        th_deg = np.asarray(ff.theta, dtype=float)
        ph_deg = np.asarray(ff.phi, dtype=float)
        if th_deg.size < 3 or ph_deg.size < 4:
            raise ValueError("the pattern is not a full theta/phi grid")
        # ⚠ THE WHOLE SPHERE, or no answer. A NEC-2 run over a ground plane
        # writes theta 0..90 only; clamping the missing half to the horizon
        # row gave a cos^8 feed along +x a spillover of 87 % against 99.7 %
        # and a taper of 9.9 dB against 22.1 (review, 2026-12-30) — numbers
        # with nothing wrong on their face.
        if th_deg.min() > 1e-6 or th_deg.max() < 180.0 - 1e-6:
            raise ValueError(
                "the pattern covers theta {0:g} to {1:g} degrees only, and "
                "the dish-feed figures need the whole sphere (a run over a "
                "ground plane has no lower half)".format(
                    th_deg.min(), th_deg.max()))
        et = np.asarray(ff.e_theta)
        ep = np.asarray(ff.e_phi)
        # phi in [0, 360), ascending, each direction once: a grid written
        # -180..175 or closed at 360 is the same pattern, and read as it
        # came it was not (aperture 50.9 % against 63.4 %).
        ph_mod = np.mod(ph_deg, 360.0)
        order = np.argsort(ph_mod, kind="stable")
        keep = [order[0]]
        for j in order[1:]:
            if ph_mod[j] - ph_mod[keep[-1]] > 1e-9:
                keep.append(j)
        keep = np.asarray(keep)
        ph_deg, et, ep = ph_mod[keep], et[:, keep], ep[:, keep]
        gaps = np.diff(np.append(ph_deg, ph_deg[0] + 360.0))
        if gaps.max() > 30.0:
            raise ValueError("the pattern does not go all the way round in "
                             "phi (a gap of {0:g} degrees)".format(gaps.max()))
        th = np.radians(th_deg)
        ph = np.radians(ph_deg)
        self.freq = float(ff.freq)
        self.k = 2.0 * math.pi * self.freq / C0
        T, P = np.meshgrid(th, ph, indexing="ij")
        st, ct, sp, cp = np.sin(T), np.cos(T), np.sin(P), np.cos(P)
        # E = E_theta theta-hat + E_phi phi-hat, as Cartesian components. A
        # VECTOR interpolates across the poles; the two spherical components
        # do not (theta-hat turns with phi there).
        self._e = np.stack([et * ct * cp - ep * sp,
                            et * ct * sp + ep * cp,
                            -et * st], axis=-1)
        self._th, self._ph = th, ph
        self.axis = self._pick_axis(axis, T, P)
        # cos(psi) of every solver sample, for taking the phase ramp off there
        self._cospsi_native = (st * cp * self.axis[0] + st * sp * self.axis[1]
                               + ct * self.axis[2])
        # A right-handed frame (u, v, a) about the axis.
        a = self.axis
        seed = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
        self.u = _unit(seed - np.dot(seed, a) * a)
        self.v = np.cross(a, self.u)
        # FIXED one-degree rings from the axis to straight behind. Fixed, so a
        # cone's power is a partial sum of the very terms the whole sphere's
        # power is made of and can never exceed it (with nodes respaced per
        # cone it did, by 1e-5: "spillover 100.001 %").
        self._psi = np.radians(np.arange(0.0, 180.0 + 1e-9, _PSI_STEP_DEG))
        self._xi = np.radians(np.arange(0.0, 360.0, _XI_STEP_DEG))
        self._stencil = self._make_stencil()
        self._ref = None
        self._rings = {}

    def _pick_axis(self, axis, T, P):
        if isinstance(axis, str):
            key = axis.strip().lower()
            if key in _AXES:
                return _unit(_AXES[key])
            if key != "peak":
                raise ValueError("axis must be one of +x -x +y -y +z -z, "
                                 "'peak' or a vector; got %r" % (axis,))
            g = np.sum(np.abs(self._e) ** 2, axis=-1)
            i, j = np.unravel_index(int(np.argmax(g)), g.shape)
            return _unit([math.sin(T[i, j]) * math.cos(P[i, j]),
                          math.sin(T[i, j]) * math.sin(P[i, j]),
                          math.cos(T[i, j])])
        return _unit(axis)

    def _make_stencil(self):
        """Where each (ring, azimuth) point falls in the solver's grid: the
        four corners and their bilinear weights, worked out once (the search
        resamples the pattern for hundreds of candidate focus positions)."""
        PS, XI = np.meshgrid(self._psi, self._xi, indexing="ij")
        r = (np.sin(PS)[..., None] * (np.cos(XI)[..., None] * self.u
                                      + np.sin(XI)[..., None] * self.v)
             + np.cos(PS)[..., None] * self.axis)
        theta = np.arccos(np.clip(r[..., 2], -1.0, 1.0))
        phi = np.mod(np.arctan2(r[..., 1], r[..., 0]), 2.0 * math.pi)
        th, ph = self._th, self._ph
        ti = np.clip(np.searchsorted(th, theta) - 1, 0, th.size - 2)
        tw = np.clip((theta - th[ti]) / (th[ti + 1] - th[ti]), 0.0, 1.0)
        # phi is periodic: one more column, a full turn on from the first
        phx = np.append(ph, ph[0] + 2.0 * math.pi)
        phi = np.where(phi < phx[0], phi + 2.0 * math.pi, phi)
        pi_ = np.clip(np.searchsorted(phx, phi) - 1, 0, phx.size - 2)
        pw = np.clip((phi - phx[pi_]) / (phx[pi_ + 1] - phx[pi_]), 0.0, 1.0)
        pj = np.mod(pi_ + 1, ph.size)
        # the co-polar frame at every point (Ludwig's third definition: the
        # reference carried to each direction by the shortest rotation,
        # which is what a paraboloid turns into a uniform aperture
        # polarisation)
        cu, su = np.cos(XI)[..., None], np.sin(XI)[..., None]
        cps, sps = np.cos(PS)[..., None], np.sin(PS)[..., None]
        rho = cu * self.u + su * self.v
        tan = -su * self.u + cu * self.v
        psi_hat = cps * rho - sps * self.axis
        return {"ti": ti, "pi": pi_, "pj": pj, "tw": tw[..., None],
                "pw": pw[..., None], "ur": cu * psi_hat - su * tan,
                "vr": su * psi_hat + cu * tan}

    def _field(self, shift_m):
        """E vector on the (ring, azimuth) grid, for the pattern re-referred
        to the point ``shift_m`` along the axis. The ramp comes off at the
        solver's own samples (exact), THEN the smooth remainder is
        interpolated — see the module text."""
        e = self._e
        if shift_m:
            e = e * np.exp(-1j * self.k * shift_m * self._cospsi_native)[..., None]
        s = self._stencil
        ti, pi_, pj, tw, pw = s["ti"], s["pi"], s["pj"], s["tw"], s["pw"]
        return ((1 - tw) * (1 - pw) * e[ti, pi_] + (1 - tw) * pw * e[ti, pj]
                + tw * (1 - pw) * e[ti + 1, pi_] + tw * pw * e[ti + 1, pj])

    def reference(self, polarization="auto"):
        """What 'co-polar' means for this feed: ('linear', unit vector across
        the axis) or ('rhcp' / 'lhcp', None), read off the field on the axis.
        (A shift along the axis only turns the on-axis field's phase, so the
        answer does not depend on where the focus is put.)
        """
        e0 = self._field(0.0)[0].mean(axis=0)
        eu, ev = np.dot(e0, self.u), np.dot(e0, self.v)
        # circular components about the feed's axis (wave leaving along +a,
        # e^{+jwt}: right-hand turns from u toward v) — the same convention
        # as FarFieldResult.circular, with (theta-hat, phi-hat) -> (u, v).
        rh, lh = (eu + 1j * ev) / math.sqrt(2), (eu - 1j * ev) / math.sqrt(2)
        if polarization == "auto":
            big, small = max(abs(rh), abs(lh)), min(abs(rh), abs(lh))
            # equal hands = a LINEAR field, whose axial ratio is infinite
            ar_db = (20.0 * math.log10((big + small) / (big - small))
                     if big > small else float("inf"))
            if ar_db <= _CIRCULAR_AR_DB:
                polarization = "rhcp" if abs(rh) >= abs(lh) else "lhcp"
            else:
                polarization = "linear"
        if polarization in ("rhcp", "lhcp"):
            return polarization, None
        if polarization != "linear":
            raise ValueError("polarization must be auto, linear, rhcp or lhcp")
        # major axis of the on-axis ellipse: tilt = arg(rh / lh) / 2
        tilt = 0.5 * np.angle(rh * np.conj(lh)) if abs(rh) * abs(lh) > 0 else (
            math.atan2(abs(ev), abs(eu)))
        return "linear", math.cos(tilt) * self.u + math.sin(tilt) * self.v

    def set_reference(self, kind, p):
        self._ref = (kind, None if p is None else np.asarray(p, dtype=float))
        self._rings = {}

    def rings(self, shift_m):
        """(g, w, c): per ring, the azimuth-mean complex co-polar amplitude,
        the azimuth-mean |E|^2 and the azimuth-mean |co-polar|^2, for the
        pattern re-referred to ``shift_m``. Kept per shift: one f/D sweep
        asks for the same few shifts over and over."""
        key = round(float(shift_m), 12)
        hit = self._rings.get(key)
        if hit is not None:
            return hit
        kind, p = self._ref
        e = self._field(shift_m)
        s = self._stencil
        eu = np.sum(e * s["ur"], axis=-1)
        ev = np.sum(e * s["vr"], axis=-1)
        if kind == "linear":
            co = np.dot(p, self.u) * eu + np.dot(p, self.v) * ev
        else:
            co = ((eu + 1j * ev) if kind == "rhcp" else (eu - 1j * ev)) / math.sqrt(2)
        out = (co.mean(axis=1), np.sum(np.abs(e) ** 2, axis=-1).mean(axis=1),
               (np.abs(co) ** 2).mean(axis=1))
        if len(self._rings) > 4096:        # a long search; do not keep it all
            self._rings = {}
        self._rings[key] = out
        return out


def _upto(psi, y, psi0):
    """(nodes, values) of ``y`` on the fixed rings up to ``psi0``, with the
    rim itself made the last node (its value read between its two rings: a
    cone cut on whole degrees moves the spillover by parts in a thousand)."""
    n = int(np.searchsorted(psi, psi0 - 1e-12))
    if n >= psi.size:
        return psi, y
    y0 = y[n - 1] + (y[n] - y[n - 1]) * (psi0 - psi[n - 1]) / (psi[n] - psi[n - 1])
    return np.append(psi[:n], psi0), np.append(y[:n], y0)


def _power(feed, w, psi0):
    """INT |E|^2 dOmega inside the cone psi <= psi0 about the feed's axis."""
    x, y = _upto(feed._psi, w, psi0)
    return float(_trapz(y * np.sin(x), x) * 2.0 * math.pi)


def _aperture(feed, g, psi0, total):
    """The aperture efficiency integral for one rim angle."""
    x, y = _upto(feed._psi, g, psi0)
    integral = _trapz(y * np.tan(x / 2.0), x)
    return float((1.0 / math.tan(psi0 / 2.0)) ** 2 * abs(integral) ** 2
                 * (4.0 * math.pi / total))


def _ready(ff, axis, polarization):
    feed = ff if isinstance(ff, _Feed) else _Feed(ff, axis)
    if feed._ref is None or polarization != "auto":
        feed.set_reference(*feed.reference(polarization))
    return feed


def efficiencies(ff, f_over_d, axis="+z", polarization="auto",
                 phase_centre_m="auto"):
    """Spillover, illumination and aperture efficiency for one f/D.

    ``axis``: where the feed points — '+z' ... '-x', 'peak' (the pattern's
    maximum) or a vector. ``polarization``: 'auto' (read off the field on
    the axis), 'linear', 'rhcp' or 'lhcp'. ``phase_centre_m``: where along
    the axis the dish's focus is put, measured from the pattern's phase
    origin, positive toward the dish. 'auto' (the default) puts it at the
    feed's own phase centre for this f/D — what a builder does — and a
    number fixes it (0.0 = the solver's origin, which is rarely where the
    feed radiates from: a lens feed read about its origin lost a third of
    its aperture efficiency to phase error alone).

    Returns a dict: ``spillover``, ``illumination``, ``aperture`` (fractions),
    ``rim_deg``, ``taper_db`` (how far the co-polar pattern is down at the
    rim, azimuth-averaged power), ``polarization``, ``phase_centre_m`` (the
    focus position used), ``phase_centre_found`` (False when the search ran
    to its limit with the best point still on the edge of its window: the
    position and the efficiency are then NOT the feed's, and a caller must
    say so), ``behind`` (fraction of the sphere's power in the half space
    behind the feed — small or zero for a pattern whose recording surface
    could not see backwards, see the module text).
    """
    feed = _ready(ff, axis, polarization)
    kind = feed._ref[0]
    psi0 = math.radians(rim_half_angle_deg(f_over_d))
    found = True
    if isinstance(phase_centre_m, str):
        phase_centre_m, _e, found = _best_shift(feed, psi0)
    phase_centre_m = float(phase_centre_m)
    g, w, c = feed.rings(phase_centre_m)
    total = _power(feed, w, math.pi)
    e_s = _power(feed, w, psi0) / total
    e_ap = _aperture(feed, g, psi0, total)
    rim = float(_upto(feed._psi, c, psi0)[1][-1])
    axis0 = float(c[0])
    return {
        "f_over_d": float(f_over_d),
        "rim_deg": math.degrees(psi0),
        "spillover": float(e_s),
        "aperture": float(e_ap),
        "illumination": float(e_ap / e_s) if e_s > 0 else float("nan"),
        "taper_db": (float(10.0 * math.log10(axis0 / rim))
                     if rim > 0 and axis0 > 0 else float("nan")),
        "polarization": kind,
        "phase_centre_m": phase_centre_m,
        "phase_centre_found": bool(found),
        "behind": float(max(0.0, 1.0 - _power(feed, w, 0.5 * math.pi) / total)),
    }


def mismatch_efficiency(freq_hz, sweep_freq_hz, sweep_s11):
    """The fraction of the power offered to the feed that it ACCEPTS at
    ``freq_hz``: ``1 - |S11|^2``, read off the run's own sweep. None when the
    sweep does not reach that frequency or holds no finite value there.

    WHY IT IS A SEPARATE FIGURE (2027-01-01). The efficiencies above are
    referred to RADIATED power on purpose: they describe the pattern, and a
    pattern does not change when the match does. A forum user read them as
    including the match ("clearly taking into account the feed matching"),
    looked at them off the matched frequency, and asked for a third line.
    He was right that the match belongs on the page: a feed 6 dB matched
    throws away a quarter of the power before the dish sees any of it. So
    it is shown BESIDE the pattern's figures, multiplied in only where the
    result is named as such — never folded into "aperture efficiency",
    whose textbook meaning has no mismatch in it.

    |S11|^2 is interpolated linearly between the two sweep points either
    side (power, as everywhere a level is interpolated here). ⚠ No
    extrapolation: a pattern asked for outside the sweep has no measured
    match, and a guessed one would be printed as if it were.
    """
    f = np.asarray(sweep_freq_hz, dtype=float).ravel()
    s = np.abs(np.asarray(sweep_s11)).ravel().astype(float) ** 2
    if f.size == 0 or f.size != s.size:
        return None
    order = np.argsort(f)
    f, s = f[order], s[order]
    # A pattern's frequency and the sweep point it was computed at are the
    # same number written by two code paths; a part in a million is far
    # inside any sweep step and far outside rounding (a one-point sweep 30 Hz
    # from its own 10 GHz pattern was refused at 1e-9 — review, 2027-01-01).
    tol = 1e-6 * max(abs(float(freq_hz)), 1.0)
    if not (f[0] - tol <= float(freq_hz) <= f[-1] + tol):
        return None
    refl = float(np.interp(min(max(float(freq_hz), f[0]), f[-1]), f, s))
    if not math.isfinite(refl):
        return None
    # An active or badly de-embedded port can read |S11| > 1; "accepts less
    # than nothing" is not an efficiency. Clamped, so the product is never
    # negative — the S11 tab is where such a port shows for what it is.
    return min(1.0, max(0.0, 1.0 - refl))


def sweep(ff, f_over_d_values, axis="+z", polarization="auto",
          phase_centre_m="auto"):
    """:func:`efficiencies` over several f/D, the pattern gridded once."""
    feed = _ready(_Feed(ff, axis), axis, polarization)
    return [efficiencies(feed, v, phase_centre_m=phase_centre_m)
            for v in f_over_d_values]


def _best_shift(feed, psi0, span_wavelengths=None, limit_wavelengths=None):
    """(shift_m, aperture efficiency there, found) at the feed's phase centre
    for the rim angle ``psi0``.

    A coarse scan either side of the origin, widened while its best point is
    on the window's edge; then a fine pass round the best coarse point and a
    parabola through the best three. ``found`` is False when the widest
    window still ends on its edge: the centre is further off than was
    searched, and the numbers returned are the edge's, not the feed's.
    """
    lam = C0 / feed.freq
    span = float(span_wavelengths or _SPAN_START_WL)
    limit = float(limit_wavelengths or max(_SPAN_LIMIT_WL, span))
    total = _power(feed, feed.rings(0.0)[1], math.pi)

    def eff(d):
        return _aperture(feed, feed.rings(d)[0], psi0, total)

    step = _COARSE_STEP_WL * lam
    while True:
        n = int(round(span / _COARSE_STEP_WL))
        d = np.arange(-n, n + 1) * step
        e = np.array([eff(x) for x in d])
        i = int(np.argmax(e))
        if 0 < i < d.size - 1:
            found = True
            break
        if span >= limit:
            found = False
            break
        span = min(limit, 2.0 * span)
    def at(x):
        # The figure REPORTED is normalised by the power of the pattern
        # re-referred to x itself, exactly as efficiencies() does it. The
        # search above ranks candidates against one fixed power (re-gridding
        # hundreds of badly referred patterns for their power would only add
        # their interpolation loss to the ranking); the two differ by parts
        # in a thousand, and a caller comparing this with efficiencies()
        # must not see that.
        g, w, _c = feed.rings(x)
        return _aperture(feed, g, psi0, _power(feed, w, math.pi))

    if not found:
        return float(d[i]), at(float(d[i])), False
    fine = d[i] + np.linspace(-step, step, 2 * _FINE_STEPS + 1)
    ef = np.array([eff(x) for x in fine])
    j = int(np.argmax(ef))
    if 0 < j < fine.size - 1:
        y0, y1, y2 = ef[j - 1], ef[j], ef[j + 1]
        den = y0 - 2.0 * y1 + y2
        off = 0.5 * (y0 - y2) / den if den < 0 else 0.0
        best = float(fine[j] + off * (fine[1] - fine[0]))
        return best, at(best), True
    return float(fine[j]), at(float(fine[j])), True


def phase_centre(ff, f_over_d, axis="+z", polarization="auto",
                 span_wavelengths=None, limit_wavelengths=None):
    """Where along the feed's axis to put the dish's focus.

    Returns ``(shift_m, aperture efficiency there)``: ``shift_m`` is the
    phase centre's position measured from the point the solver took as the
    pattern's phase origin, positive along ``axis`` (toward the dish).
    Raises ValueError when the search ran to ``limit_wavelengths`` (64 by
    default) without closing on it — an answer at the edge of the window is
    not the feed's phase centre, and was once returned as if it were.
    """
    feed = _ready(ff, axis, polarization)
    psi0 = math.radians(rim_half_angle_deg(f_over_d))
    d, e, found = _best_shift(feed, psi0, span_wavelengths, limit_wavelengths)
    if not found:
        raise ValueError(
            "the feed's phase centre is more than {0:g} wavelengths from the "
            "pattern's phase origin: not found".format(
                limit_wavelengths or _SPAN_LIMIT_WL))
    return d, e
