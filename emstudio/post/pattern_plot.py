# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3-D gain balloon as a matplotlib picture (results window, reports).

WHY A MODULE (2027-01-01). A forum user set our 3-D pattern beside the same
antenna's from a commercial tool and ours looked crude — on the same data.
Nothing was wrong with the numbers; the drawing gave them away: one flat
colour per 5-degree patch, no light, no reference for where theta and phi
are, and a bare colour bar. What this draws instead:

* the pattern on a fine grid (``farfield.fine_pattern`` — drawing only);
* LIT: each patch darkened by how far it faces away from a lamp, so the
  lobes read as shapes and not as a flat stain of colour;
* the three principal great circles and the axes, so a lobe's direction
  can be read off the picture (a balloon with no frame has no "up");
* a colour bar that names the peak.

FreeCAD-free and Qt-free: it draws into a matplotlib Figure its caller owns,
so the results window and a gate can both call it.
"""
from __future__ import annotations

import numpy as np

from emstudio.post.farfield import fine_pattern, pattern_quantity

#: Decibels below the peak at which the balloon's radius reaches zero.
#: 30, as the balloon always had: what is 30 dB down is a thousandth of the
#: power, and a deeper floor flattens the main lobe to show nulls nobody
#: steers a dish by.
FLOOR_DB = -30.0

#: Where the lamp is, as a unit vector: above and to one side of the
#: viewer's default position, so the side lobes facing the viewer are not
#: in shadow. (The default view looks from -x, -y and above; see _VIEW.)
_LAMP = np.array([-0.35, -0.55, 0.76]) / np.linalg.norm([-0.35, -0.55, 0.76])

#: The opening view (elevation, azimuth, degrees): three-quarter from above,
#: so the z axis is up and all three rings are seen as ellipses, none edge-on.
_VIEW = (24.0, -58.0)

#: How much of the axes' box the unit sphere fills. matplotlib leaves a wide
#: margin round a 3-D box for tick labels we do not draw; without this the
#: balloon is a third of the picture.
_ZOOM = 1.45

#: How dark a patch facing straight away from the lamp gets (1 = unlit).
#: Colour carries the GAIN, so the light may only ever modulate it: at 0.68
#: the darkest red is still plainly red against the scale.
_SHADE_MIN = 0.68

#: The principal planes, each in its axis's colour (x red, y green, z blue:
#: FreeCAD's own axis cross, and the convention of every field tool).
_RINGS = (("#c62828", "phi = 0 (x-z)"), ("#2e7d32", "phi = 90 (y-z)"),
          ("#1565c0", "theta = 90 (x-y)"))


def _colormap():
    import matplotlib

    # matplotlib 3.11 removed cm.get_cmap; colormaps[] exists from 3.5
    # (results_dialog carried this shim first, for the same reason).
    try:
        from matplotlib import colormaps
        return colormaps["jet"]
    except ImportError:                                # matplotlib < 3.5
        return matplotlib.cm.get_cmap("jet")


def balloon_xyz(theta_deg, phi_deg, gain, floor_db=FLOOR_DB):
    """Unit-radius balloon points for a gain grid: ``(x, y, z, g_max)``."""
    g_max = float(np.max(gain))
    r = np.clip((gain - (g_max + floor_db)) / (-floor_db), 0.0, 1.0)
    th = np.deg2rad(theta_deg)[:, None]
    ph = np.deg2rad(phi_deg)[None, :]
    return (r * np.sin(th) * np.cos(ph), r * np.sin(th) * np.sin(ph),
            r * np.cos(th) * np.ones_like(ph), g_max)


def _lit(colors, x, y, z):
    """``colors`` (RGBA per point) darkened by each point's facing.

    The normal is the cross product of the surface's two grid tangents. At a
    pole or a null the tangents vanish and there is no normal: such a point
    takes the radial direction, which is what a sphere's would be.
    """
    du = np.stack([np.gradient(a, axis=0) for a in (x, y, z)], axis=-1)
    dv = np.stack([np.gradient(a, axis=1) for a in (x, y, z)], axis=-1)
    n = np.cross(du, dv)
    length = np.linalg.norm(n, axis=-1, keepdims=True)
    radial = np.stack([x, y, z], axis=-1)
    rl = np.linalg.norm(radial, axis=-1, keepdims=True)
    radial = np.where(rl > 1e-9, radial / np.maximum(rl, 1e-9), _LAMP)
    n = np.where(length > 1e-9, n / np.maximum(length, 1e-9), radial)
    # outward: a grid that runs the other way round must not light the inside
    n = np.where(np.sum(n * radial, axis=-1, keepdims=True) < 0.0, -n, n)
    facing = np.clip(np.sum(n * _LAMP, axis=-1), 0.0, 1.0)
    shade = _SHADE_MIN + (1.0 - _SHADE_MIN) * facing
    out = np.array(colors, dtype=float)
    out[..., :3] *= shade[..., None]
    return out


#: The model's outline, drawn OVER the balloon like an X-ray: near-black
#: hairlines. It is context — which way the antenna lies under its own
#: pattern — and must not compete with the pattern's colours.
#: ⚠ The balloon stays OPAQUE. Made part-clear (tried first, alpha 0.62),
#: matplotlib shows every patch edge where two see-through patches overlap:
#: a dark lattice over the whole surface, worse than the facets this module
#: exists to remove (review, 2027-01-01).
_OUTLINE = {"colors": "#1a1a1a", "linewidths": 0.7, "alpha": 0.9}

#: The step THIS picture is drawn on. Coarser than the 3-D view's
#: (farfield.DRAW_STEP_DEG): matplotlib redraws every patch in Python on
#: each frame of a drag, and at 2.5 degrees a rotation ran at 223 ms a frame
#: against 65 ms for the solver's own grid (review, 2027-01-01). At 3.75
#: the facets are still gone and a drag stays usable.
PLOT_STEP_DEG = 3.75


def draw_balloon(fig, ff, floor_db=FLOOR_DB, title=None, outline=None):
    """Draw ``ff``'s 3-D gain balloon into ``fig``; returns the 3-D axes.

    ``outline``: the model's edges as polylines — a list of (N, 3) arrays in
    BALLOON units (1.0 = the peak's radius, the origin the balloon's centre).
    Given, the model is drawn over the balloon as it sits inside it in the
    3-D view; the caller does the scaling (it knows where the model is:
    results_dialog._model_outline).

    Raises ``ValueError`` for a pattern that is not a theta x phi GRID of at
    least 2 x 2 (a single cut): there is no surface to draw, and the caller
    says so in place of the picture.
    """
    import matplotlib

    if np.asarray(ff.theta).size < 2 or np.asarray(ff.phi).size < 2:
        raise ValueError(
            "a 3-D pattern needs a theta x phi grid of at least 2 x 2; this "
            "one is {0} x {1} (a single cut)".format(
                np.asarray(ff.theta).size, np.asarray(ff.phi).size))
    ax = fig.add_subplot(111, projection="3d")
    theta, phi, gain = fine_pattern(ff, PLOT_STEP_DEG)
    x, y, z, g_max = balloon_xyz(theta, phi, gain, floor_db)
    norm = matplotlib.colors.Normalize(vmin=g_max + floor_db, vmax=g_max)
    cmap = _colormap()
    # ⚠ matplotlib sorts whole 3-D artists by ONE depth each, so a model
    # inside a closed surface is always "behind" it and vanishes. With the
    # sort off the order is ours: the surface, the model over it, the frame
    # over both.
    ax.computed_zorder = False
    ax.plot_surface(x, y, z, facecolors=_lit(cmap(norm(gain)), x, y, z),
                    rstride=1, cstride=1, linewidth=0, antialiased=False,
                    shade=False, zorder=1)
    segments = [np.asarray(line, dtype=float) for line in (outline or ())]
    segments = [s for s in segments
                if s.ndim == 2 and s.shape[0] >= 2 and s.shape[1] == 3]
    if segments:
        # ONE artist for the whole model, not one per edge: 1,500 separate
        # lines took half a second a frame to rotate.
        from mpl_toolkits.mplot3d.art3d import Line3DCollection

        ax.add_collection3d(Line3DCollection(segments, zorder=2, **_OUTLINE))

    # The frame: three great circles at the PEAK's radius and the axes just
    # past them. Drawn after the surface; matplotlib sorts whole artists, so
    # a ring is either all in front or all behind — thin and part-clear, it
    # reads correctly either way.
    t = np.linspace(0.0, 2.0 * np.pi, 181)
    c, s, o = np.cos(t), np.sin(t), np.zeros_like(t)
    for (colour, _name), (rx, ry, rz) in zip(_RINGS, ((s, o, c), (o, s, c), (c, s, o))):
        ax.plot(rx, ry, rz, color=colour, linewidth=1.1, alpha=0.8, zorder=3)
    for colour, vec, name in (("#c62828", (1, 0, 0), "x"), ("#2e7d32", (0, 1, 0), "y"),
                              ("#1565c0", (0, 0, 1), "z")):
        v = 1.22 * np.asarray(vec, dtype=float)
        ax.plot([0, v[0]], [0, v[1]], [0, v[2]], color=colour, linewidth=1.2,
                zorder=3)
        ax.text(*(1.30 * np.asarray(vec, dtype=float)), name, color=colour,
                fontsize=9, ha="center", va="center")

    # The scale, with the peak named on it (the top of a colour bar is
    # otherwise read off a tick that is rarely AT the top).
    m = matplotlib.cm.ScalarMappable(cmap=cmap, norm=norm)
    fig.colorbar(m, ax=ax, shrink=0.72, pad=0.02,
                 label="{0} (dBi), peak {1:.2f}".format(pattern_quantity(ff), g_max))

    ax.set_title(title if title is not None else
                 "3-D pattern @ {0:.3f} GHz — drag to rotate".format(ff.freq / 1e9),
                 fontsize=9)
    try:
        ax.set_box_aspect((1, 1, 1), zoom=_ZOOM)
    except TypeError:                       # matplotlib < 3.7: no zoom
        ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=_VIEW[0], azim=_VIEW[1])
    lim = 1.05
    ax.set_xlim(-lim, lim)
    ax.set_ylim(-lim, lim)
    ax.set_zlim(-lim, lim)
    # No box, no panes, no tick numbers: the radius is a drawing scale, not
    # a quantity, and the rings and axes are the frame.
    ax.set_axis_off()
    return ax
