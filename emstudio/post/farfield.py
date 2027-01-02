# SPDX-License-Identifier: LGPL-2.1-or-later
"""Far-field radiation pattern results shared by every backend.

Whatever the solver (openEMS NF2FF, NEC2 RP cards, later Palace), patterns normalize to
one container: gain in dBi over a (theta, phi) grid at a single frequency. Cuts and
peak lookup feed the polar plots and the validation gates.

Conventions: theta is measured from +Z (zenith), phi from +X, both in degrees — the
standard spherical antenna convention used by both openEMS and NEC2.

Qt-free and FreeCAD-free: usable from solver decks and plain pytest.
"""

from __future__ import annotations

import math

import numpy as np

# Gain floor used for pattern nulls (NEC2 prints -999.99 dB at exact nulls).
GAIN_FLOOR_DBI = -60.0
#: Ceiling on a reported axial ratio (see FarFieldResult.axial_ratio_db).
AXIAL_RATIO_CAP_DB = 40.0
#: At or below this axial ratio at the pattern peak an antenna is treated as
#: circular when choosing its co-polar reference. 6 dB is where the weaker
#: hand is still ~10 dB down: clearly an antenna meant to be circular, however
#: imperfect; a linear one sits at the cap.
CIRCULAR_AR_DB = 6.0


#: Spokes of every polar pattern plot, degrees: a line every 15, a label every
#: 30. matplotlib's own 45-degree spokes leave a beamwidth or a null to be
#: guessed between two lines three times too far apart (a forum user asked for
#: "more angle lines", 2026-12-30). Labelling all 24 crowds the small panels
#: of the Polarisation tab, so every other spoke is a line with no number.
POLAR_SPOKE_DEG = 15
POLAR_LABEL_DEG = 30


def polar_spokes(ax):
    """Give a matplotlib polar axes the house angle lines (see above). One
    function, so the Pattern tab, the Polarisation tab and the PDF report
    cannot drift apart. Takes the axes; imports nothing."""
    angles = list(range(0, 360, POLAR_SPOKE_DEG))
    labels = ["{0}°".format(a) if a % POLAR_LABEL_DEG == 0 else "" for a in angles]
    ax.set_thetagrids(angles, labels)
    ax.grid(True, alpha=0.45)


def pattern_quantity(ff):
    """``"Gain"`` or ``"Directivity"``: what a pattern's dBi values ARE.

    Two backends mark a directivity pattern: an openEMS deck sets
    ``meta["eta_rad"]`` = NaN wherever it cannot measure the radiation
    efficiency (the power budget did not close, or the port accepts too
    little of the incident power — a badly matched band edge), and Palace's
    parser sets ``meta["quantity"] = "directivity"`` on every pattern (it has
    no efficiency at all). Every other pattern (NEC-2's, a measured openEMS
    efficiency) is gain.
    ⚠ A title that said "Gain" over a directivity pattern overstated it by
    the efficiency the run could not measure, with nothing on screen to say
    so: the deck's warning reached the Report view only.
    """
    meta = getattr(ff, "meta", None) or {}
    if str(meta.get("quantity", "")).lower() == "directivity":
        return "Directivity"
    eta = meta.get("eta_rad")
    try:
        return "Directivity" if eta is not None and float(eta) != float(eta) else "Gain"
    except (TypeError, ValueError):
        return "Gain"                   # an unreadable mark is no evidence either way


#: The angular step a 3-D pattern is DRAWN on. A solver's own grid is
#: usually 5 degrees, and a balloon built straight from it shows every patch
#: as a facet — the one thing that made our 3-D pictures look cruder than a
#: commercial tool's on the very same data (a forum user set the two side by
#: side, 2027-01-01). 2.5 gives four drawn patches per solver patch: the
#: facets go, and a full sphere is still only 73 x 145 points, cheap enough
#: to rebuild as a frequency slider is dragged.
DRAW_STEP_DEG = 2.5

#: The fewest phi columns a pattern must have before its phi is refined.
#: Eight is a column every 45 degrees: below that the "pattern" is a
#: handful of principal cuts, and the space between them is not known.
FINE_MIN_PHI = 8


def fine_pattern(ff, step_deg=DRAW_STEP_DEG):
    """``(theta_deg, phi_deg, gain_dbi)`` of ``ff`` on a grid no coarser
    than ``step_deg`` — for DRAWING only.

    ⚠ Nothing is computed from this: peak gain, beamwidths and every number
    a dialog prints are read from the solver's own samples. Interpolating
    adds no information; it only stops the picture showing the sampling.

    Interpolated in linear POWER, not in dB: halfway between 0 dBi and a
    -40 dBi null the truth is near -3 dBi, and the mean of the two dB values
    (-20) would draw every null twice as wide as it is. Phi wraps when the
    solver's cut closes the circle, so the seam is as smooth as anywhere
    else, and the closing column (phi0 + 360) is ADDED so a drawn surface
    has no slit. A grid already as fine as asked is returned as it is.
    """
    return fine_grid(ff.theta, ff.phi, ff.gain, step_deg)


def fine_grid(theta_deg, phi_deg, gain_dbi, step_deg=DRAW_STEP_DEG):
    """:func:`fine_pattern` on bare arrays (the balloon writer has already
    replaced a pattern's NaNs by the time it asks)."""
    theta = np.asarray(theta_deg, dtype=float)
    phi = np.asarray(phi_deg, dtype=float)
    gain = np.asarray(gain_dbi, dtype=float)
    if theta.size < 2 or phi.size < 2:
        return theta, phi, gain
    power = 10.0 ** (gain / 10.0)
    steps = np.diff(phi)
    dphi = float(np.median(steps))
    span = float(phi[-1] - phi[0])
    # ⚠ THREE KINDS OF PHI LIST ARE LEFT EXACTLY AS THEY CAME (review,
    # 2027-01-01). (1) An uneven one: "the step" has no meaning, and a
    # resample changed the spacing the balloon writer reads to decide
    # whether the cut closes — a list ending at 355 gained a slit. (2) One
    # that does not ascend. (3) Fewer than FINE_MIN_PHI columns: two or four
    # principal cuts interpolated round the circle draw a smooth, closed,
    # entirely invented pattern between them.
    even = steps.size > 0 and dphi > 0.0 and \
        float(np.max(np.abs(steps - dphi))) < 1e-6
    refine_phi = even and phi.size >= FINE_MIN_PHI
    wraps = abs(span + dphi - 360.0) < 1e-6        # 0..355: the circle, open
    closed = abs(span - 360.0) < 1e-6              # 0..360: already closed
    if refine_phi and (dphi > step_deg + 1e-9 or wraps):
        n = max(1, int(math.ceil(dphi / step_deg)))
        end = phi[0] + 360.0 if (wraps or closed) else phi[-1]
        count = int(round((end - phi[0]) / (dphi / n))) + 1
        new_phi = np.linspace(phi[0], end, count)
        if wraps or closed:
            src = phi[:-1] if closed else phi
            rows = power[:, :-1] if closed else power
            power = np.vstack([np.interp(new_phi, src, row, period=360.0)
                               for row in rows])
        else:
            power = np.vstack([np.interp(new_phi, phi, row) for row in power])
        phi = new_phi
    tsteps = np.diff(theta)
    dth = float(np.median(tsteps))
    if dth > step_deg + 1e-9 and float(np.max(np.abs(tsteps - dth))) < 1e-6:
        n = int(math.ceil(dth / step_deg))
        count = int(round((theta[-1] - theta[0]) / (dth / n))) + 1
        new_theta = np.linspace(theta[0], theta[-1], count)
        power = np.vstack([np.interp(new_theta, theta, col)
                           for col in power.T]).T
        theta = new_theta
    with np.errstate(divide="ignore"):
        out = 10.0 * np.log10(power)
    return theta, phi, np.clip(out, GAIN_FLOOR_DBI, None)


class FarFieldResult:
    """Gain pattern G(theta, phi) in dBi at one frequency."""

    def __init__(self, freq_hz, theta_deg, phi_deg, gain_dbi, meta=None):
        self.freq = float(freq_hz)
        self.theta = np.asarray(theta_deg, dtype=float)  # (Nt,)
        self.phi = np.asarray(phi_deg, dtype=float)      # (Np,)
        gain = np.asarray(gain_dbi, dtype=float)         # (Nt, Np)
        if gain.shape != (self.theta.size, self.phi.size):
            raise ValueError(
                "gain shape {0} != (theta {1}, phi {2})".format(
                    gain.shape, self.theta.size, self.phi.size
                )
            )
        self.gain = np.clip(gain, GAIN_FLOOR_DBI, None)
        self.meta = dict(meta or {})
        #: Complex field components over the same grid, or None when the
        #: backend gave none (see :meth:`set_polarization`).
        self.e_theta = None
        self.e_phi = None

    # -- polarisation -----------------------------------------------------------
    # The total pattern above cannot tell a circular antenna from a linear one,
    # or a clean linear one from one radiating a third of its power crossed.
    # Everything below is derived from the two complex transverse components,
    # so a backend only has to hand those over.
    #
    # CONVENTIONS, all three checked against a live solve by
    # tests/validation/polarization_openems.py (a single-feed crossed dipole
    # whose hand follows from which arm is the longer one):
    #   * phasors are e^{+jwt};
    #   * theta-hat x phi-hat = r-hat, the outward direction of travel;
    #   * RIGHT-hand circular is the IEEE sense — the field turns from theta-hat
    #     toward phi-hat for a wave leaving the antenna — which with the two
    #     lines above is E_rh = (E_theta + j E_phi) / sqrt(2).
    def set_polarization(self, e_theta, e_phi):
        """Attach the complex E_theta / E_phi over this pattern's own grid.

        Scaled so that ``|E_theta|^2 + |E_phi|^2`` is the LINEAR gain the
        pattern already holds: a component's squared magnitude is then its
        partial gain, with no second normalisation to drift from the first.
        Raises on a wrong shape; a component file that does not match its
        pattern must never be drawn as if it did.
        """
        e_theta = np.asarray(e_theta, dtype=complex)
        e_phi = np.asarray(e_phi, dtype=complex)
        want = (self.theta.size, self.phi.size)
        if e_theta.shape != want or e_phi.shape != want:
            raise ValueError("field shape {0}/{1} != pattern grid {2}".format(
                e_theta.shape, e_phi.shape, want))
        if not (np.all(np.isfinite(e_theta)) and np.all(np.isfinite(e_phi))):
            raise ValueError("field components are not finite")
        self.e_theta, self.e_phi = e_theta, e_phi

    @property
    def has_polarization(self):
        return self.e_theta is not None and self.e_phi is not None

    def _need_pol(self):
        if not self.has_polarization:
            raise ValueError("this pattern carries no field components")

    def circular(self):
        """Complex (E_rh, E_lh) — right- and left-hand circular components."""
        self._need_pol()
        rh = (self.e_theta + 1j * self.e_phi) / np.sqrt(2.0)
        lh = (self.e_theta - 1j * self.e_phi) / np.sqrt(2.0)
        return rh, lh

    @staticmethod
    def _db(amplitude):
        # 10 log10 |E|^2, floored like the total pattern so a null plots as a
        # null instead of as -inf.
        p = np.abs(amplitude) ** 2
        return np.clip(10.0 * np.log10(np.maximum(p, 1e-30)), GAIN_FLOOR_DBI, None)

    def component_gain(self, kind):
        """Partial gain in dB over the grid: ``theta``/``phi`` (dBi) or
        ``rhcp``/``lhcp`` (dBic)."""
        self._need_pol()
        if kind == "theta":
            return self._db(self.e_theta)
        if kind == "phi":
            return self._db(self.e_phi)
        rh, lh = self.circular()
        if kind == "rhcp":
            return self._db(rh)
        if kind == "lhcp":
            return self._db(lh)
        raise ValueError("unknown component {0!r}".format(kind))

    def axial_ratio_db(self):
        """Axial ratio in dB over the grid: 0 = circular, large = linear.

        (|E_rh| + |E_lh|) / ||E_rh| - |E_lh|| is the major-to-minor axis ratio
        of the polarisation ellipse. Capped at AXIAL_RATIO_CAP_DB: a perfectly
        linear field divides by zero, and 40 dB against 60 dB is not a
        difference anyone can measure.
        """
        rh, lh = self.circular()
        a, b = np.abs(rh), np.abs(lh)
        num, den = a + b, np.abs(a - b)
        cap = 10.0 ** (AXIAL_RATIO_CAP_DB / 20.0)
        # ``den * cap > num`` is False for no field at all (0 > 0), so an exact
        # null reports the cap too: there is no ellipse to measure there.
        ratio = np.where(den * cap > num, num / np.maximum(den, 1e-300), cap)
        return 20.0 * np.log10(ratio)

    def sense(self, i, j):
        """``"right-hand"`` or ``"left-hand"`` at grid point (i, j)."""
        rh, lh = self.circular()
        return "right-hand" if abs(rh[i, j]) >= abs(lh[i, j]) else "left-hand"

    def co_cross(self):
        """(co_db, cross_db, label): the pattern split into the polarisation
        the antenna is FOR and the one orthogonal to it.

        The reference is taken from the field at the pattern PEAK, so nothing
        has to be asked of the user, and the label says which rule fired:

        * nearly circular there (axial ratio <= CIRCULAR_AR_DB): co-polar is
          the dominant hand, cross-polar the other;
        * a beam along +/-Z (within 60 deg): Ludwig's third definition about
          that axis (+Z, or -Z for a beam facing down), the reference
          direction turned to the field's own tilt at the peak — what a range
          measures with a linear probe;
        * anything else (a dipole-like pattern peaking near the horizon):
          E_theta against E_phi, whichever dominates at the peak. Ludwig-3
          about +Z is meaningless there.
        """
        self._need_pol()
        i, j = np.unravel_index(int(np.argmax(self.gain)), self.gain.shape)
        rh, lh = self.circular()
        if float(self.axial_ratio_db()[i, j]) <= CIRCULAR_AR_DB:
            if abs(rh[i, j]) >= abs(lh[i, j]):
                return self._db(rh), self._db(lh), "co-polar = RHCP"
            return self._db(lh), self._db(rh), "co-polar = LHCP"
        th_pk = float(self.theta[i])
        if 60.0 < th_pk < 120.0:
            if abs(self.e_theta[i, j]) >= abs(self.e_phi[i, j]):
                return (self._db(self.e_theta), self._db(self.e_phi),
                        "co-polar = E-theta")
            return (self._db(self.e_phi), self._db(self.e_theta),
                    "co-polar = E-phi")
        phi = np.deg2rad(self.phi)[None, :]
        # The tilt that puts the most of the PEAK's field into the co-polar
        # channel. Half-degree scan: a closed form exists, but it has a branch
        # per quadrant and this is 360 evaluations of one complex number.
        taus = np.deg2rad(np.arange(0.0, 180.0, 0.5))
        # ⚠ A BEAM TOWARD -Z NEEDS THE DEFINITION ABOUT -Z. At theta = 180
        # theta-hat points the other way round the axis (an X-polarised field
        # is E_theta = -cos(phi), E_phi = -sin(phi) there, against +cos / -sin
        # at theta = 0), so the +Z formula's "co-polar" depends on phi: a clean
        # linear antenna facing down drew as cross-polarised (review,
        # 2026-12-27). The sign on E_theta is the whole difference; the overall
        # sign of a channel is irrelevant to its magnitude.
        down = -1.0 if th_pk >= 120.0 else 1.0
        at_peak = np.abs(down * self.e_theta[i, j] * np.cos(phi[0, j] - taus)
                         - self.e_phi[i, j] * np.sin(phi[0, j] - taus))
        tau = float(taus[int(np.argmax(at_peak))])
        co = down * self.e_theta * np.cos(phi - tau) - self.e_phi * np.sin(phi - tau)
        cross = down * self.e_theta * np.sin(phi - tau) + self.e_phi * np.cos(phi - tau)
        return (self._db(co), self._db(cross),
                "co-polar = linear, Ludwig-3{0}, {1:.0f} deg from +X".format(
                    " about -Z" if down < 0 else "", np.rad2deg(tau)))

    POL_CSV_HEADER = ("freq_hz,theta_deg,phi_deg,re_e_theta,im_e_theta,"
                      "re_e_phi,im_e_phi")

    def save_polarization_csv(self, path):
        """Write the components in the layout :meth:`load_polarization_csv`
        reads — the same file an openEMS deck writes beside its pattern."""
        self._need_pol()
        rows = []
        for i, th in enumerate(self.theta):
            for j, ph in enumerate(self.phi):
                rows.append((self.freq, th, ph,
                             self.e_theta[i, j].real, self.e_theta[i, j].imag,
                             self.e_phi[i, j].real, self.e_phi[i, j].imag))
        np.savetxt(path, np.asarray(rows), delimiter=",",
                   header=self.POL_CSV_HEADER, comments="")

    def load_polarization_csv(self, path):
        """Attach the components an openEMS deck wrote beside this pattern.

        Rows are matched to the grid by their own theta/phi values, never by
        position: a file in a different order, or for a different grid, must
        fail rather than land on the wrong directions.
        """
        data = np.atleast_2d(np.loadtxt(path, delimiter=",", skiprows=1))
        if data.shape[1] != 7:
            raise ValueError("{0}: {1} columns, expected 7".format(
                path, data.shape[1]))
        if abs(float(data[0, 0]) - self.freq) > 1e-6 * max(self.freq, 1.0):
            raise ValueError("{0}: frequency {1:g} Hz is not this pattern's "
                             "{2:g} Hz".format(path, data[0, 0], self.freq))
        t_idx = {v: i for i, v in enumerate(self.theta)}
        p_idx = {v: i for i, v in enumerate(self.phi)}
        e_th = np.full((self.theta.size, self.phi.size), np.nan, dtype=complex)
        e_ph = np.full((self.theta.size, self.phi.size), np.nan, dtype=complex)
        for _f, th, ph, a, b, c, d in data:
            if th not in t_idx or ph not in p_idx:
                raise ValueError(
                    "{0}: direction theta {1:g} / phi {2:g} deg is not on this "
                    "pattern's grid".format(path, th, ph))
            i, j = t_idx[th], p_idx[ph]
            e_th[i, j] = complex(a, b)
            e_ph[i, j] = complex(c, d)
        missing = int(np.count_nonzero(np.isnan(e_th.real)))
        if missing:
            raise ValueError("{0}: {1} of the pattern's {2} directions are "
                             "missing".format(path, missing, e_th.size))
        self.set_polarization(e_th, e_ph)

    def peak(self):
        """(gain_dbi, theta_deg, phi_deg) of the pattern maximum."""
        i, j = np.unravel_index(int(np.argmax(self.gain)), self.gain.shape)
        return float(self.gain[i, j]), float(self.theta[i]), float(self.phi[j])

    def cut(self, phi_deg):
        """(theta, gain) cut at the phi column nearest to ``phi_deg``."""
        j = int(np.argmin(np.abs(self.phi - phi_deg)))
        return self.theta, self.gain[:, j]

    # -- persistence (long format CSV) ----------------------------------------
    CSV_HEADER = "freq_hz,theta_deg,phi_deg,gain_dbi"

    def save_csv(self, path):
        rows = []
        for i, th in enumerate(self.theta):
            for j, ph in enumerate(self.phi):
                rows.append((self.freq, th, ph, self.gain[i, j]))
        np.savetxt(path, np.asarray(rows), delimiter=",", header=self.CSV_HEADER, comments="")

    @classmethod
    def load_csv(cls, path, meta=None):
        data = np.atleast_2d(np.loadtxt(path, delimiter=",", skiprows=1))
        freq = data[0, 0]
        theta = np.unique(data[:, 1])
        phi = np.unique(data[:, 2])
        gain = np.full((theta.size, phi.size), GAIN_FLOOR_DBI)
        t_idx = {v: i for i, v in enumerate(theta)}
        p_idx = {v: i for i, v in enumerate(phi)}
        for f, th, ph, g in data:
            gain[t_idx[th], p_idx[ph]] = g
        return cls(freq, theta, phi, gain, meta=meta)
