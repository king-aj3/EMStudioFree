# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: the 3-D viewport overlays (``emstudio/post/vtk_out.py``).

The pattern balloon, the wire-current polyline and the near-field plane are what
the Results dialog loads into FreeCAD's own 3-D view. They shipped UNGATED —
this closes that. The writers are plain XML + numpy, so everything here runs
headlessly under python3; only ``show_in_freecad`` needs FreeCAD and is covered
by gui_smoke instead.

Two things are worth more than the shapes: the geometry must be REGISTERED (a
balloon centred on the origin when the antenna is elsewhere is a picture that
looks right and is wrong), and the radius must actually follow the gain (a
balloon that ignores its scalar field would still render as a plausible blob).

Run:  python3 tests/validation/pattern_vtu.py
"""

import os
import sys
import tempfile
import xml.etree.ElementTree as ET

import numpy as np

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []


def check(name, ok, detail=""):
    print("  {0} - {1}  {2}".format("ok  " if ok else "FAIL", name, detail))
    if not ok:
        FAILURES.append(name)


def _cells(path):
    """(types, offsets, connectivity) straight out of the VTU XML."""
    piece = ET.parse(path).getroot().find(".//Piece")
    out = {}
    for da in piece.find("Cells").iter("DataArray"):
        out[da.get("Name")] = np.array((da.text or "").split(), dtype=int)
    types = np.array(
        [int(v) for v in (piece.find("Cells").find(
            "DataArray[@Name='types']").text or "").split()])
    return types, out["offsets"], out["connectivity"]


def _points(path):
    piece = ET.parse(path).getroot().find(".//Piece")
    da = piece.find("Points").find("DataArray")
    return np.array((da.text or "").split(), dtype=float).reshape(-1, 3)


def _point_data(path):
    piece = ET.parse(path).getroot().find(".//Piece")
    out = {}
    pd = piece.find("PointData")
    for da in pd.iter("DataArray"):
        out[da.get("Name")] = np.array((da.text or "").split(), dtype=float)
    return out


def _pattern(peak_theta=0.0, peak_phi=0.0, step=5.0, peak_dbi=10.0, floor=-40.0):
    """A synthetic single-lobe pattern on a full-sphere grid."""
    from emstudio.post.farfield import FarFieldResult

    theta = np.arange(0.0, 180.0 + 1e-9, step)
    phi = np.arange(0.0, 360.0, step)
    t = np.radians(theta)[:, None]
    p = np.radians(phi)[None, :]
    tp, pp = np.radians(peak_theta), np.radians(peak_phi)
    # angle from the intended peak direction
    cosang = (np.sin(t) * np.cos(p) * np.sin(tp) * np.cos(pp)
              + np.sin(t) * np.sin(p) * np.sin(tp) * np.sin(pp)
              + np.cos(t) * np.cos(tp))
    gain = peak_dbi + floor * (1.0 - np.clip(cosang, 0.0, 1.0)) ** 2
    return FarFieldResult(2.4e9, theta, phi, gain)


def main():
    from emstudio.post import vtk_out
    from emstudio.solvers.elmer import parser

    print("EMStudio 3-D overlay (VTU) validation")
    print("-------------------------------------")
    tmp = tempfile.mkdtemp(prefix="emstudio_vtu_")

    # ---------------------------------------------------------- pattern balloon
    ff = _pattern()
    nt, npn = ff.theta.size, ff.phi.size
    p = vtk_out.write_pattern_vtu(ff, os.path.join(tmp, "pattern.vtu"),
                                  radius_mm=100.0, floor_db=-30.0)
    pts = _points(p)
    types, offsets, conn = _cells(p)
    check("balloon point count is the (theta, phi) grid",
          pts.shape == (nt * npn, 3), str(pts.shape))
    check("balloon cells are all VTK triangles (type 5)",
          types.size > 0 and set(types.tolist()) == {5}, str(set(types.tolist())))
    # phi spans the full 360 with a wrap, so the surface CLOSES: every theta band
    # contributes npn quads, not npn-1. An unclosed balloon has a visible seam.
    check("balloon closes in phi (2 triangles per full band)",
          types.size == 2 * (nt - 1) * npn,
          "{0} vs {1}".format(types.size, 2 * (nt - 1) * npn))
    check("balloon connectivity indexes only real points",
          conn.max() == nt * npn - 1 and conn.min() == 0,
          "max {0}".format(conn.max()))

    pd = _point_data(p)
    check("balloon carries Gain_dBi point data", "Gain_dBi" in pd, str(list(pd)))
    check("balloon scalars ARE the input gain (not the radius)",
          np.allclose(pd["Gain_dBi"], ff.gain.reshape(-1), atol=1e-3))

    # radius must follow gain: peak at full radius, floor collapsed to zero
    r = np.linalg.norm(pts, axis=1)
    g = pd["Gain_dBi"]
    check("peak gain sits at the full balloon radius",
          abs(r[int(np.argmax(g))] - 100.0) < 1e-6, "{0:.6f} mm".format(r.max()))
    below = g <= (g.max() - 30.0)
    check("everything at or below the -30 dB floor collapses to r = 0",
          below.any() and np.all(r[below] < 1e-9), "{0} points".format(int(below.sum())))
    check("no negative radii (the floor clamps, it does not reflect)",
          np.all(r >= 0.0), "min {0:.6g}".format(r.min()))
    # The exact radius law, point by point — the property a blob that ignored
    # its own scalar field would fail. Checked directly rather than as
    # monotonicity, which the writer's %.6g output can invert between two
    # nearly-equal gains without anything being wrong.
    want = 100.0 * np.clip((g - (g.max() - 30.0)) / 30.0, 0.0, 1.0)
    check("radius follows the gain law exactly at every point",
          np.allclose(r, want, atol=2e-3),
          "max error {0:.2e} mm".format(float(np.max(np.abs(r - want)))))

    # our own reader must accept our own writer's output
    mesh = parser.parse_vtu(p)
    check("the project's VTU parser reads the balloon back",
          mesh["points"].shape == (nt * npn, 3)
          and mesh["triangles"].shape[0] == 2 * (nt - 1) * npn
          and "Gain_dBi" in mesh["point_data"],
          "{0} pts, {1} tris".format(mesh["points"].shape[0],
                                     mesh["triangles"].shape[0]))

    # a coarse 2-column pattern must NOT be treated as closed
    from emstudio.post.farfield import FarFieldResult

    two = FarFieldResult(2.4e9, ff.theta, np.array([0.0, 90.0]),
                         np.zeros((nt, 2)))
    p2 = vtk_out.write_pattern_vtu(two, os.path.join(tmp, "two.vtu"))
    t2, _, _ = _cells(p2)
    check("a pattern that does not span 360 in phi is left OPEN",
          t2.size == 2 * (nt - 1) * 1, str(t2.size))

    # ------------------------------------------------- registration (center_mm)
    ctr = (12.0, -34.0, 56.0)
    pc = vtk_out.write_pattern_vtu(ff, os.path.join(tmp, "pattern_c.vtu"),
                                   radius_mm=100.0, floor_db=-30.0,
                                   center_mm=ctr)
    ptsc = _points(pc)
    check("center_mm translates the whole balloon, shape unchanged",
          np.allclose(ptsc - np.asarray(ctr), pts, atol=1e-4))
    rc = np.linalg.norm(ptsc - np.asarray(ctr), axis=1)
    check("radii are measured from the given centre, not the origin",
          abs(rc.max() - 100.0) < 1e-6, "{0:.6f} mm".format(rc.max()))
    check("default centre is still the origin (unchanged behaviour)",
          np.allclose(_points(p), pts))

    # ------------------------------------------- the fine DRAWING grid (1.18.0)
    # A 3-D view shows a 5-degree solver grid as facets. Callers that draw
    # pass step_deg; the file then holds interpolated points, and these are
    # the properties that keep an interpolated picture honest.
    from emstudio.post import farfield as FF

    step = FF.DRAW_STEP_DEG
    pf = vtk_out.write_pattern_vtu(ff, os.path.join(tmp, "pattern_fine.vtu"),
                                   radius_mm=100.0, floor_db=-30.0, step_deg=step)
    ptsf = _points(pf)
    gf = _point_data(pf)["Gain_dBi"]
    fth, fph, fg = FF.fine_pattern(ff, step)
    check("fine grid: the drawn balloon has more points than the solver's grid, on a grid "
          "no coarser than DRAW_STEP_DEG in both angles",
          ptsf.shape[0] == fth.size * fph.size > nt * npn
          and np.max(np.diff(fth)) <= step + 1e-9 and np.max(np.diff(fph)) <= step + 1e-9,
          "{0} x {1} against {2} x {3}".format(fth.size, fph.size, nt, npn))
    check("fine grid: the solver's own samples are IN it, unchanged (interpolation adds "
          "points between them and moves none)",
          all(np.any(np.abs(fth - t) < 1e-9) for t in ff.theta)
          and np.allclose(fg[np.ix_([int(np.argmin(np.abs(fth - t))) for t in ff.theta],
                                    [int(np.argmin(np.abs(fph - q))) for q in ff.phi])],
                          np.clip(ff.gain, FF.GAIN_FLOOR_DBI, None), atol=1e-9))
    check("fine grid: nothing drawn is above the solver's peak or below its lowest sample "
          "(no overshoot: a picture must not show gain that was never computed)",
          gf.max() <= ff.gain.max() + 1e-3 and gf.min() >= max(ff.gain.min(), FF.GAIN_FLOOR_DBI) - 1e-3,
          "{0:.4f}..{1:.4f} against {2:.4f}..{3:.4f}".format(gf.min(), gf.max(),
                                                           ff.gain.min(), ff.gain.max()))
    rf = np.linalg.norm(ptsf, axis=1)
    check("fine grid: the radius law holds on the fine gains, point by point",
          np.allclose(rf, 100.0 * np.clip((gf - (gf.max() - 30.0)) / 30.0, 0.0, 1.0), atol=2e-3))
    check("fine grid: the balloon closes in phi — the added last column (phi0 + 360) lies "
          "on the first, so there is no slit",
          abs(fph[-1] - fph[0] - 360.0) < 1e-9
          and np.allclose(ptsf.reshape(fth.size, fph.size, 3)[:, 0],
                          ptsf.reshape(fth.size, fph.size, 3)[:, -1], atol=1e-3))
    # power, not dB: halfway between 0 dBi and a -40 dBi null is -3 dBi
    # (along theta; eight phi columns, the fewest that are refined at all)
    ph8 = np.arange(0.0, 360.0, 45.0)
    half = FF.fine_grid([0.0, 10.0], ph8, np.vstack([np.zeros(8), np.full(8, -40.0)]), 5.0)
    mid = float(half[2][1, 0])
    check("fine grid: interpolated in POWER — halfway between 0 and -40 dBi is -3.01 dBi, "
          "not the -20 the mean of the dB values would draw",
          half[0].size == 3 and abs(mid - 10.0 * np.log10(0.5 * (1.0 + 1e-4))) < 1e-9,
          "{0:.3f} dBi".format(mid))

    # -- a pattern that VARIES IN PHI (the lobe above peaks on the axis, so it
    # has no phi variation at all: a mutant review, 2027-01-01, dropped the
    # wrap, took the nearest sample, and repaired NaNs after interpolating,
    # and the checks above passed every one)
    side = _pattern(peak_theta=90.0, peak_phi=357.5 - 2.5)       # peak AT the seam's last column
    sth, sph, sg = FF.fine_pattern(side, step)
    exact = _pattern(peak_theta=90.0, peak_phi=355.0, step=step)  # the same lobe, sampled finely
    err = np.abs(10.0 ** (sg[:, :-1] / 10.0) - 10.0 ** (exact.gain / 10.0))
    k = int(np.argmin(np.abs(sth - 90.0)))
    check("fine grid, a lobe on the phi seam: the interpolated surface follows the true lobe "
          "(worst error under 3 % of the peak power — a nearest-sample 'interpolation' is "
          "about 7 % out) and is CONTINUOUS through the seam (the wrap is used)",
          err.max() < 0.03 * 10.0 and abs(sg[k, -1] - sg[k, 0]) < 1e-9
          and abs(sg[k, -2] - 0.5 * (10 * np.log10(0.5 * (10 ** (side.gain[18, -1] / 10)
                                                          + 10 ** (side.gain[18, 0] / 10))))
                  - 0.5 * sg[k, -2]) < 1e-6,
          "worst power error {0:.3f} of 10".format(float(err.max())))
    between = 0.5 * (10.0 ** (side.gain[18, -1] / 10.0) + 10.0 ** (side.gain[18, 0] / 10.0))
    check("fine grid: the point halfway across the seam (357.5 deg) is the mean of the LAST "
          "and the FIRST column's powers — not the last column held flat",
          abs(10.0 ** (sg[k, -2] / 10.0) - between) < 1e-9 * between,
          "{0:.6f} against {1:.6f}".format(10.0 ** (sg[k, -2] / 10.0), between))
    holed = np.array(side.gain)
    holed[18, 10] = np.nan
    ph_nan = vtk_out.write_pattern_vtu(
        type("F", (), {"theta": side.theta, "phi": side.phi, "gain": holed,
                       "freq": side.freq})(), os.path.join(tmp, "nan.vtu"), step_deg=step)
    g_nan = _point_data(ph_nan)["Gain_dBi"]
    check("fine grid: ONE NaN in the solver's pattern costs one sample, not every point "
          "interpolated from it (repaired BEFORE the fine grid is made)",
          np.all(np.isfinite(g_nan)) and np.all(np.isfinite(_points(ph_nan))))
    deep = np.array(side.gain)
    deep[:, :] = np.where(deep < -20.0, -300.0, deep)
    check("fine grid: the drawn gain never falls below the pattern's own floor "
          "(GAIN_FLOOR_DBI), however deep a null is between two samples",
          FF.fine_grid(side.theta, side.phi, deep, step)[2].min() >= FF.GAIN_FLOOR_DBI)
    # an OPEN cut stays open, and few or uneven cuts are left as they came
    quarter = FF.fine_grid(side.theta, np.arange(0.0, 90.1, 5.0), side.gain[:, :19], step)
    check("fine grid: a cut that spans 0..90 deg is refined but NOT closed into a circle",
          abs(quarter[1][0]) < 1e-9 and abs(quarter[1][-1] - 90.0) < 1e-9
          and quarter[1].size == 37)
    four = FF.fine_grid(side.theta, [0.0, 90.0, 180.0, 270.0], side.gain[:, ::18], step)
    uneven_phi = np.array([0.0, 5.0, 10.0, 20.0, 40.0, 80.0, 160.0, 320.0, 355.0])
    uneven = FF.fine_grid(side.theta, uneven_phi, side.gain[:, :9], step)
    check("fine grid: four principal cuts, and an uneven phi list, keep their phi columns "
          "exactly (nothing is invented between cuts; the writer's own closing test still "
          "sees the list it always saw)",
          four[1].size == 4 and np.allclose(four[1], [0.0, 90.0, 180.0, 270.0])
          and uneven[1].size == uneven_phi.size and np.allclose(uneven[1], uneven_phi),
          "{0} and {1} columns".format(four[1].size, uneven[1].size))
    tf, _, _ = _cells(pf)
    check("fine grid: exactly two triangles per drawn patch — no doubled cells on the seam",
          tf.size == 2 * (fth.size - 1) * (fph.size - 1),
          "{0} vs {1}".format(tf.size, 2 * (fth.size - 1) * (fph.size - 1)))

    # -- the frame's geometry (plain numbers; the FreeCAD object is gui_smoke's)
    wires = vtk_out.pattern_frame_wires((10.0, -20.0, 30.0), 50.0)
    cen = np.array([10.0, -20.0, 30.0])
    rings = [np.asarray(w) for kind, _n, w in wires if kind == "ring"]
    axes = [np.asarray(w) for kind, _n, w in wires if kind == "axis"]
    check("the frame: three closed rings AT the balloon's radius about its centre, each in "
          "one principal plane, and three axes from the centre to FRAME_AXIS_REACH radii",
          len(rings) == 3 and len(axes) == 3
          and all(np.allclose(np.linalg.norm(r - cen, axis=1), 50.0) and np.allclose(r[0], r[-1])
                  for r in rings)
          and [int(np.argmin(np.ptp(r, axis=0))) for r in rings] == [1, 0, 2]
          and all(np.allclose(a[0], cen)
                  and abs(np.linalg.norm(a[1] - cen) - vtk_out.FRAME_AXIS_REACH * 50.0) < 1e-9
                  for a in axes))

    # -- the results window's picture is drawn from the FINE grid (matplotlib
    # without a display; skipped, and SAID, where matplotlib is not installed)
    try:
        import matplotlib
        matplotlib.use("Agg")
        from matplotlib.figure import Figure

        from emstudio.post import pattern_plot
    except ImportError:
        print("  skip - the 3-D picture checks: no matplotlib in this Python")
    else:
        fig = Figure()
        ax3 = pattern_plot.draw_balloon(fig, side, outline=[np.zeros((2, 3))])
        surf = [c for c in ax3.collections if type(c).__name__ == "Poly3DCollection"]
        want_t, want_p, _ = FF.fine_pattern(side, pattern_plot.PLOT_STEP_DEG)
        npoly = len(surf[0].get_facecolors()) if surf else 0
        check("the 3-D picture: its surface is the fine grid's ({0} x {1} patches, not the "
              "solver's {2} x {3}), three rings and three axes are drawn, and the model's "
              "outline is one artist".format(want_t.size - 1, want_p.size - 1,
                                             side.theta.size - 1, side.phi.size),
              len(surf) == 1 and npoly == (want_t.size - 1) * (want_p.size - 1)
              and len(ax3.lines) == 6
              and sum(type(c).__name__ == "Line3DCollection" for c in ax3.collections) == 1,
              "{0} patches, {1} lines".format(npoly, len(ax3.lines)))
        one_row = FF.FarFieldResult(2.4e9, [90.0], side.phi, side.gain[18:19])
        try:
            pattern_plot.draw_balloon(Figure(), one_row)
            said = "drew it"
        except ValueError as exc:
            said = str(exc)
        check("the 3-D picture: a single theta row (an azimuth cut) is REFUSED in words the "
              "window can show ('a single cut'), not by an error from inside the lighting",
              "single cut" in said and "1 x" in said, said)

    same = FF.fine_grid(fth, fph, fg, step)
    check("fine grid: a grid already as fine as asked is returned as it is",
          same[0].size == fth.size and same[1].size == fph.size and np.allclose(same[2], fg))
    check("the default (no step_deg) still writes the solver's own samples, point for point",
          _points(vtk_out.write_pattern_vtu(ff, os.path.join(tmp, "again.vtu"))).shape
          == (nt * npn, 3))

    # -------------------------------------------- geometry centre and extent
    # The balloon must sit ON the antenna. A far field is referenced to the
    # SOLVER's origin, and a template built from x=0 puts that origin at one END
    # of the structure, so an origin-drawn balloon hangs off the reflector of
    # its own Yagi. Pure helper, so it is gated HERE rather than only through
    # the GUI.
    class _BB(object):
        def __init__(self, lo, hi):
            (self.XMin, self.YMin, self.ZMin) = lo
            (self.XMax, self.YMax, self.ZMax) = hi
            # XLength/YLength/ZLength are what geometry_extent_mm reads to
            # reject infinite datum shapes; a fake without them hides the
            # very check it is meant to exercise.
            self.XLength = self.XMax - self.XMin
            self.YLength = self.YMax - self.YMin
            self.ZLength = self.ZMax - self.ZMin

        def isValid(self):
            return True

    class _Obj(object):
        def __init__(self, bb):
            self.Shape = type("S", (), {"BoundBox": bb})()

    # a boom running 0..600 in x, elements +/-180 in z — the Yagi case
    boom = [_Obj(_BB((0.0, 0.0, -180.0), (600.0, 0.0, 180.0)))]
    ctr, ext = vtk_out.geometry_extent_mm(boom)
    check("geometry centre is the bbox centre, NOT the origin",
          ctr == (300.0, 0.0, 0.0), str(ctr))
    check("geometry extent is the largest span", ext == 600.0, str(ext))
    # several objects must be UNIONED, not just the first one taken
    two = [_Obj(_BB((0.0, 0.0, 0.0), (10.0, 10.0, 10.0))),
           _Obj(_BB((90.0, 0.0, 0.0), (100.0, 10.0, 10.0)))]
    ctr2, ext2 = vtk_out.geometry_extent_mm(two)
    check("multiple objects are unioned into one box",
          ctr2 == (50.0, 5.0, 5.0) and ext2 == 100.0, "{0} {1}".format(ctr2, ext2))
    # objects with no shape are skipped, not crashed on
    class _Bare(object):
        pass

    ctr3, _e3 = vtk_out.geometry_extent_mm([_Bare()] + boom)
    check("objects without a shape are skipped", ctr3 == (300.0, 0.0, 0.0))
    # ...and nothing usable must yield None so the caller falls back rather than
    # centring the balloon on a point it invented
    check("no usable geometry returns (None, None) rather than a guess",
          vtk_out.geometry_extent_mm([]) == (None, None)
          and vtk_out.geometry_extent_mm([_Bare()]) == (None, None))

    # ------------------------------------------------------------- auto radius
    check("auto_radius_mm scales with the geometry it must sit beside",
          vtk_out.auto_radius_mm(450.0) > vtk_out.auto_radius_mm(40.0))
    check("auto_radius_mm on a 450 mm array is array-sized, not 100 mm",
          vtk_out.auto_radius_mm(450.0) >= 225.0,
          "{0:.1f} mm".format(vtk_out.auto_radius_mm(450.0)))
    # THE BALLOON MUST ENCLOSE THE ANTENNA, NOT SHARE ITS VOLUME.
    # At the old fraction of 0.5 the radius was HALF the extent, so the
    # balloon's DIAMETER exactly equalled the model's own size: on a solid
    # helix the coil wrapped around it and hid it completely, reported
    # 2026-08-05 as "I add the 3D pattern and it is not shown". A radius of at
    # least one full extent puts the surface outside the geometry's bounding
    # sphere, which is the only way it is legible.
    for extent in (40.0, 300.0, 450.0, 2000.0):
        check("a {0:.0f} mm model's balloon encloses it (radius >= extent)"
              .format(extent),
              vtk_out.auto_radius_mm(extent) >= extent,
              "radius {0:.0f} mm vs extent {1:.0f} mm".format(
                  vtk_out.auto_radius_mm(extent), extent))
    # DATUM GEOMETRY MUST NOT BE MEASURED AS A MODEL.
    # A PartDesign Body brings an Origin whose X/Y/Z axes and XY/XZ/YZ planes
    # are INFINITE: FreeCAD reports bounding boxes of ~2e100 mm and they pass
    # isValid(). Measuring the document therefore measured 2e100, and the
    # balloon was written at 1.99e+100 mm — outside Float32, read back as
    # infinity, so the overlay sat in the tree drawing NOTHING. This is the
    # ACTUAL cause of the 2026-08-05 report; every earlier reproduction used a
    # plain Part::Feature, which has no Origin, and so never reproduced it.
    # Rejected PER OBJECT: discarding the whole measurement merely falls back
    # to the fixed default and draws an undersized balloon instead.
    class _BB2:
        def __init__(s2, x, y, z):
            s2.XLength, s2.YLength, s2.ZLength = x, y, z
            s2.XMin = s2.YMin = s2.ZMin = 0.0
            s2.XMax, s2.YMax, s2.ZMax = x, y, z

        def isValid(s2):
            return True

    class _Ob:
        def __init__(s2, tid, x, y, z):
            s2.TypeId = tid
            s2.Shape = type("S", (), {"BoundBox": _BB2(x, y, z)})()

    _D = 2.0e100
    _doc = [_Ob("Part::Feature", 325.0, 225.0, 325.0),
            _Ob("App::Line", _D, 0.0, 0.0),
            _Ob("App::Plane", _D, _D, 0.0),
            _Ob("Fem::FemPostPipeline", 200.0, 142.0, 199.0)]
    _c, _e = vtk_out.geometry_extent_mm(_doc)
    check("a PartDesign Origin's infinite datums are not measured as geometry",
          _e is not None and abs(_e - 325.0) < 1e-6,
          "extent {0}".format(_e))
    check("and the model is still measured (not discarded wholesale)",
          _e is not None and vtk_out.auto_radius_mm(_e) == 325.0,
          "radius {0}".format(vtk_out.auto_radius_mm(_e) if _e else None))

    # THE OVERLAY MUST NOT SIZE ITSELF FROM ITS OWN PREVIOUS OVERLAY.
    # geometry_extent_mm walked EVERY object in the document, including the
    # pattern balloons it had itself created -- and a balloon is deliberately
    # bigger than the geometry. So each "Show in 3D View" sized the new balloon
    # from the last one and compounded on every click. A user testing
    # repeatedly reached 1.99e+100 mm, far outside the Float32 the VTU is
    # written in, so VTK read the coordinates as infinity: the overlay loaded
    # with no field and the FLT_MAX sentinel bbox, appeared in the tree and
    # drew NOTHING. It works the FIRST time and degrades after, which is what
    # made it look intermittent and unrelated. Diagnosed 2026-08-05 from the
    # 1.99e+100 coordinates in the user's own pattern3d.vtu.
    class _FakeBB:
        def __init__(s2, n):
            s2.XMin = s2.YMin = s2.ZMin = -n
            s2.XMax = s2.YMax = s2.ZMax = n
            s2.XLength = s2.YLength = s2.ZLength = 2.0 * n

        def isValid(s2):
            return True

    class _FakeObj:
        def __init__(s2, type_id, n):
            s2.TypeId = type_id
            s2.Shape = type("S", (), {"BoundBox": _FakeBB(n)})()

    real = _FakeObj("Part::Feature", 150.0)            # the user's model
    overlay = _FakeObj("Fem::FemPostPipeline", 5.0e9)  # a previous balloon
    _c, _e = vtk_out.geometry_extent_mm([real, overlay])
    check("a previous result overlay never sizes the next one",
          _e is not None and abs(_e - 300.0) < 1e-6,
          "extent {0}".format(_e))
    _c2, _e2 = vtk_out.geometry_extent_mm([_FakeObj("Part::Feature", 1e120)])
    check("an absurd extent is refused rather than written as infinity",
          _e2 is None, "extent {0}".format(_e2))
    check("auto_radius_mm floors a non-finite extent",
          vtk_out.auto_radius_mm(float("inf")) == 50.0)
    check("auto_radius_mm floors an astronomically large extent",
          vtk_out.auto_radius_mm(1.99e100) == 50.0,
          "{0}".format(vtk_out.auto_radius_mm(1.99e100)))

    # AN EMPTY OVERLAY MUST NEVER BE WRITTEN.
    # A single theta row gave 72 points and ZERO cells: a VTU that VTK loads
    # without error, exposes no field ('choices [None]') and reports the
    # uninitialised FLT_MAX bbox -- so the object appeared in the tree and drew
    # nothing. Reported live 2026-08-05; the diagnostic that found it was the
    # user's own console output, not any gate.
    import numpy as _np
    from emstudio.post.farfield import FarFieldResult as _FF
    for nt, npn, why in ((1, 72, "one theta row"), (37, 1, "one phi column")):
        try:
            vtk_out.write_pattern_vtu(
                _FF(24e6, [i * 5.0 for i in range(nt)],
                    [j * 5.0 for j in range(npn)],
                    [[3.0] * npn for _ in range(nt)]),
                os.path.join(tmp, "degenerate.vtu"))
            check("a {0} far field is refused, not written empty".format(why),
                  False)
        except vtk_out.PatternGridError as exc:
            check("a {0} far field is refused, not written empty".format(why),
                  True, str(exc).splitlines()[0][:60])
    # and a NaN must not become a NaN COORDINATE in the file
    _g = [[3.0] * 72 for _ in range(37)]
    _g[0][0] = float("nan")
    _p = vtk_out.write_pattern_vtu(
        _FF(24e6, [i * 5.0 for i in range(37)], [j * 5.0 for j in range(72)], _g),
        os.path.join(tmp, "nan.vtu"))
    _txt = open(_p).read()
    check("a NaN gain never reaches the file as a NaN coordinate",
          "nan" not in _txt.lower(), "{0} bytes".format(len(_txt)))

    check("the balloon diameter is at least twice the model",
          2.0 * vtk_out.auto_radius_mm(300.0) >= 2.0 * 300.0,
          "{0:.0f} mm across".format(2.0 * vtk_out.auto_radius_mm(300.0)))
    check("auto_radius_mm refuses a degenerate extent rather than returning 0",
          vtk_out.auto_radius_mm(0.0) > 0.0,
          "{0:.1f} mm".format(vtk_out.auto_radius_mm(0.0)))

    # --------------------------------------------------------- wire currents
    pos = np.column_stack([np.zeros(21), np.zeros(21), np.linspace(-0.24, 0.24, 21)])
    cur = {"pos_m": pos, "i_mag": np.abs(np.cos(np.linspace(-1.5, 1.5, 21)))}
    p3 = vtk_out.write_currents_vtu(cur, os.path.join(tmp, "currents.vtu"))
    t3, off3, conn3 = _cells(p3)
    check("currents are ONE VTK polyline (type 4)",
          t3.tolist() == [4], str(t3.tolist()))
    check("the polyline walks every sample once",
          conn3.tolist() == list(range(21)) and off3.tolist() == [21])
    pts3 = _points(p3)
    check("current positions convert m -> mm for the FreeCAD view",
          abs(pts3[:, 2].max() - 240.0) < 1e-6, "{0:.3f} mm".format(pts3[:, 2].max()))
    pd3 = _point_data(p3)
    check("current magnitude is in mA",
          abs(pd3["Current_mA"].max() - 1000.0) < 1e-3,
          "{0:.3f} mA".format(pd3["Current_mA"].max()))

    # ------------------------------------------------------- near-field plane
    x = np.linspace(-0.05, 0.05, 11)
    y = np.linspace(-0.04, 0.04, 9)
    e = np.outer(np.cos(x * 20.0) ** 2 + 0.01, np.ones_like(y))
    nf = {"plane": "XY", "x": x, "y": y, "z": np.array([0.003]), "e_mag": e}
    p4 = vtk_out.write_field_plane_vtu(nf, os.path.join(tmp, "nf.vtu"))
    t4, _, _ = _cells(p4)
    check("near-field plane is VTK quads (type 9)",
          set(t4.tolist()) == {9}, str(set(t4.tolist())))
    check("one quad per grid cell",
          t4.size == (x.size - 1) * (y.size - 1), str(t4.size))
    pts4 = _points(p4)
    check("the fixed axis really is fixed, at the plane's own offset",
          np.allclose(pts4[:, 2], 3.0), "z {0}".format(np.unique(pts4[:, 2])))
    pd4 = _point_data(p4)
    check("plane carries both linear and dB fields",
          {"E_mag", "E_dB_rel_max"} <= set(pd4), str(sorted(pd4)))
    check("dB field is relative to its own max (peak = 0 dB, nothing above)",
          abs(pd4["E_dB_rel_max"].max()) < 1e-6 and pd4["E_dB_rel_max"].min() < -1.0,
          "max {0:.6g}".format(pd4["E_dB_rel_max"].max()))

    print("-------------------------------------")
    if FAILURES:
        print("PATTERN-VTU GATE FAILED: {0}".format(FAILURES))
        return 1
    print("PATTERN-VTU GATE PASSED")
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
        raise SystemExit("pattern-vtu validation failed: {0}".format(exc))
    if rc != 0:
        raise SystemExit("pattern-vtu validation failed")
    sys.exit(0)
