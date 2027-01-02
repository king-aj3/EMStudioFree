# SPDX-License-Identifier: LGPL-2.1-or-later
"""FAST gate: Auto-Fine Mesh plans the lines it promises, and only those.

The analysis's ``AutoFineMesh`` switch (v1.18.0) adds three rules to the
openEMS refinement plan. Each exists because a real model gave a WRONG,
plausible answer without it (measured 2026-12-31; the numbers are beside the
constants in ``emstudio/solvers/openems/writer.py``):

* two cells across the wall of a thin metal part whose thinness lies along no
  grid axis (a tube, a cone) — at one cell a curved wall is a staircase with
  holes, and a 0.9 mm pipe wall put a null on a lens feed's axis;
* two cells across a small metal part — a probe pin's best match sat 3 % low;
* MeshResolution cells per wavelength INSIDE a dielectric, and grid lines on
  the faces of a box-shaped part — an eps_r 9.8 slab's resonances were 1.3 to
  3.1 % low at 6.7 cells per wavelength, and an unanchored slab did not
  converge with MeshResolution at all.

This gate pins the PLAN (no solver, no FreeCAD): what each rule adds, what it
must leave alone, and that with the switch off the plan is the one every
earlier release built, entry for entry. ``auto_fine_openems`` (SOLVER tier)
is the physics: the leaking wall reproduced and closed.

⚠ What this gate does NOT prove: that the deck carries the plan (the SOLVER
gate reads the deck), or that two cells is ENOUGH for any wall — it is what
was measured on one pipe.
"""
from __future__ import annotations

import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))

from emstudio.solvers.openems import writer as W             # noqa: E402

FAILURES = []
COUNT = [0]


def check(msg, ok, detail=""):
    COUNT[0] += 1
    print(("  ok   " if ok else "  FAIL ") + msg + ((" — " + detail) if detail and not ok else ""))
    if not ok:
        FAILURES.append(msg)


RES = 1.4       # mm: the global cell of a 10.7 GHz model at MeshResolution 20


def _stl(label, lo, hi, feature):
    src = {"label": label, "min_feature": feature, "start": list(lo), "stop": list(hi)}
    return {"kind": "stl", "label": label, "start": list(lo), "stop": list(hi),
            "min_feature": feature, "sources": [src], "sheet_axis": None}


def _box(label, lo, hi):
    return {"kind": "box", "label": label, "start": list(lo), "stop": list(hi),
            "sheet_axis": None}


def _mat(name, kind, prims, **kw):
    m = {"name": name, "kind": kind, "prims": prims, "priority": 10}
    m.update(kw)
    return m


def _model():
    tube = _stl("Pipe", (-11, -11, 0), (11, 11, 80), 0.9)       # 0.9 mm wall
    plate = _stl("Plate", (-50, -50, 70), (50, 50, 71), 1.0)    # flat, in a grid plane
    pin = _stl("Pin", (5, -0.64, 11.37), (9, 0.64, 12.63), 0.55)
    slab = _box("Slab", (-10, -5, 30), (10, 5, 55))
    lens = _stl("Lens", (-11, -11, 80), (11, 11, 91), 14.0)
    air = _box("AirBlock", (-20, -20, 0), (20, 20, 10))
    return [
        _mat("metal", "metal", [tube, plate, pin]),
        _mat("ceramic", "dielectric", [slab], epsR=9.8, mu=1.0, tanD=0.0, kappa=0.0),
        _mat("plastic", "dielectric", [lens], epsR=2.7, mu=1.0, tanD=0.0, kappa=0.0),
        _mat("air", "dielectric", [air], epsR=1.0, mu=1.0, tanD=0.0, kappa=0.0),
    ]


def _by(plan, label, kind=None):
    return [e for e in plan if e["src"].get("label") == label
            and (kind is None or e.get("auto_fine") == kind)]


def _strip(e):
    """An entry without the object identities, for comparing two plans."""
    return (e["src"].get("label"), round(e["step"], 12), e["blanket"],
            repr(e["zones"]), e.get("auto_fine"), repr(e.get("face_lines")),
            repr(e.get("gap")))


def main():
    mats = _model()
    off = W._refinement_plan(mats, RES)
    legacy = W._refinement_plan(mats, RES, (), 0.0)
    on = W._refinement_plan(mats, RES, auto_fine=True)

    # -- 1. OFF is the plan every earlier release built -----------------------
    # (Off = the v1.17.0 DECK, byte for byte, is lumped_load_openems's pin;
    # this only holds the default argument.)
    check("the switch is an ARGUMENT that defaults to off: a call that does not name it plans "
          "exactly what auto_fine=False plans",
          [_strip(e) for e in legacy]
          == [_strip(e) for e in W._refinement_plan(mats, RES, (), 0.0, auto_fine=False)]
          and [_strip(e) for e in off] != [_strip(e) for e in on])
    check("switch off: no entry is an Auto-Fine Mesh entry",
          not any(e.get("auto_fine") or e.get("face_lines") for e in off))
    check("switch off: the pipe's wall is refined at ONE cell (the v1.14.0 rule)",
          len(_by(off, "Pipe")) == 1 and abs(_by(off, "Pipe")[0]["step"] - 0.9) < 1e-12,
          repr([e["step"] for e in _by(off, "Pipe")]))

    # -- 2. the wall rule -----------------------------------------------------
    wall = _by(on, "Pipe", "wall")
    check("a thin curved wall gets AUTO_FINE_CELLS_ACROSS_WALL cells: 0.9 mm -> %.3g mm lines"
          % (0.9 / W.AUTO_FINE_CELLS_ACROSS_WALL),
          len(wall) == 1 and abs(wall[0]["step"] - 0.9 / W.AUTO_FINE_CELLS_ACROSS_WALL) < 1e-12,
          repr([e["step"] for e in _by(on, "Pipe")]))
    check("the wall rule is at least two cells (the sampling floor the owner set)",
          W.AUTO_FINE_CELLS_ACROSS_WALL >= 2.0)
    check("a FLAT plate in a grid plane keeps one cell and is not marked",
          [(e["step"], e.get("auto_fine")) for e in _by(on, "Plate")]
          == [(e["step"], e.get("auto_fine")) for e in _by(off, "Plate")]
          and not _by(on, "Plate", "wall"))
    R = W.AUTO_FINE_WALL_BOX_RATIO
    check("_thin_off_axis: a plate is on-axis, a tube is not; a plate tilted so its box is "
          "just under %g walls thick still reads as a plate, just over does not" % R,
          not W._thin_off_axis({"start": [0, 0, 0], "stop": [100, 100, 1]}, 1.0)
          and W._thin_off_axis({"start": [0, 0, 0], "stop": [22, 22, 80]}, 0.9)
          and not W._thin_off_axis({"start": [0, 0, 0], "stop": [100, 100, R - 0.1]}, 1.0)
          and W._thin_off_axis({"start": [0, 0, 0], "stop": [100, 100, R + 0.1]}, 1.0))
    # The faces narrow the box test and never widen it (geometry.off_axis_wall
    # is read from real shapes in auto_fine_openems; here, that the writer
    # OBEYS it and asks only when the box test has passed).
    asked = []
    real = W.geometry.off_axis_wall
    tube_src = {"start": [0, 0, 0], "stop": [22, 22, 80], "solid": "a solid"}
    plate_src = {"start": [0, 0, 0], "stop": [100, 100, 1], "solid": "a solid"}
    try:
        got = []
        for verdict in (False, True, None):
            W.geometry.off_axis_wall = lambda s, f, v=verdict: asked.append(s) or v
            got.append((W._thin_off_axis(tube_src, 0.9), W._thin_off_axis(plate_src, 1.0)))
    finally:
        W.geometry.off_axis_wall = real
    check("the part's faces settle a wall the box test passed (no -> not a wall, yes or "
          "unreadable -> a wall) and are never asked about a part the box test refused",
          got == [(False, False), (True, False), (True, False)] and len(asked) == 3,
          "%r, asked %d times" % (got, len(asked)))
    check("a SOLID part is not a wall: a round rod (box 2 x its 2V/A), a ball (3 x) and the "
          "solid pin keep one cell across 2V/A",
          not W._thin_off_axis({"start": [0, 0, 0], "stop": [3, 3, 100]}, 1.5)
          and not W._thin_off_axis({"start": [0, 0, 0], "stop": [30, 30, 30]}, 10.0)
          and not _by(on, "Pin", "wall")
          and [e["step"] for e in _by(on, "Pin") if not e.get("auto_fine")] == [0.55])

    # -- 3. the small-part rule -----------------------------------------------
    small = _by(on, "Pin", "small")
    check("a small metal part gets two cells across its smallest width (1.26 mm -> 0.63 mm "
          "lines) on ALL three axes of its box: the tip needs the same cell as the width",
          len(small) == 1 and abs(small[0]["step"] - 0.63) < 1e-9
          and all(len(small[0]["zones"][i]) == 1 and abs(small[0]["zones"][i][0][2] - 0.63) < 1e-9
                  for i in range(3))
          and abs(small[0]["zones"][0][0][0] - 5.0) < 1e-12
          and abs(small[0]["zones"][0][0][1] - 9.0) < 1e-12 and "face_lines" not in small[0],
          repr(small and small[0]["zones"]))
    strip = _mat("m", "metal", [_box("Strip", (0, 0, 0), (6, 1.0, 0.2))])
    st = _by(W._refinement_plan([strip], RES, auto_fine=True), "Strip", "small")
    check("a small STRIP (a sheet: its thickness under a quarter of its width) is refined at half "
          "its width; its thickness keeps one cell and a metal box gets no face lines",
          len(st) == 1 and st[0]["zones"][2] == []
          and all(len(st[0]["zones"][i]) == 1 and abs(st[0]["zones"][i][0][2] - 0.5) < 1e-12
                  for i in (0, 1))
          and "face_lines" not in st[0], repr(st and st[0]["zones"]))
    check("a part is small only when its LARGEST side is under %g cells: the plate and the "
          "pipe get no small-part entry" % W.AUTO_FINE_SMALL_MAX_CELLS,
          not _by(on, "Plate", "small") and not _by(on, "Pipe", "small"))
    edge = _mat("m", "metal", [_stl("Edge", (0, 0, 0), (W.AUTO_FINE_SMALL_MAX_CELLS * RES, 1, 1), 1.0)])
    under = _mat("m", "metal", [_stl("Under", (0, 0, 0), (W.AUTO_FINE_SMALL_MAX_CELLS * RES - 1e-6, 1, 1), 1.0)])
    check("...the bound itself: a part exactly %g cells long is not small, a hair shorter is"
          % W.AUTO_FINE_SMALL_MAX_CELLS,
          not _by(W._refinement_plan([edge], RES, auto_fine=True), "Edge", "small")
          and len(_by(W._refinement_plan([under], RES, auto_fine=True), "Under", "small")) == 1)
    span = [((8.9, -0.1, 11.9), (10.0, 0.1, 12.1))]      # a port or load on the pin's end face
    away = [((30.0, 0.0, 0.0), (31.0, 0.0, 0.0))]
    check("a small part a lumped PORT or LOAD sits on keeps its grid (the element's read-out "
          "was measured there); an element elsewhere changes nothing",
          not _by(W._refinement_plan(mats, RES, lumped_spans=span, auto_fine=True), "Pin", "small")
          and len(_by(W._refinement_plan(mats, RES, lumped_spans=away, auto_fine=True),
                      "Pin", "small")) == 1)
    fat = _mat("m", "metal", [_stl("Fat", (0, 0, 0), (4, 4, 4), 3.0)])
    check("a small part the global cell already gives two cells gets no entry",
          not _by(W._refinement_plan([fat], RES, auto_fine=True), "Fat", "small"))

    # -- 4. the dielectric rule -----------------------------------------------
    slab = _by(on, "Slab", "dielectric")
    check("inside eps_r 9.8 the cell shrinks by sqrt(9.8): MeshResolution cells per wavelength "
          "IN the material",
          len(slab) == 1 and abs(slab[0]["step"] - RES / math.sqrt(9.8)) < 1e-12, repr(slab))
    check("...and a BOX dielectric's six faces become grid lines",
          len(slab) == 1 and slab[0]["face_lines"] == {0: (-10.0, 10.0), 1: (-5.0, 5.0), 2: (30.0, 55.0)},
          repr(slab and slab[0].get("face_lines")))
    lens = _by(on, "Lens", "dielectric")
    check("an STL dielectric is refined too, and gets no face lines (its box is anchored already)",
          len(lens) == 1 and abs(lens[0]["step"] - RES / math.sqrt(2.7)) < 1e-12
          and lens[0]["face_lines"] == {})
    check("air (eps_r 1) gets nothing: it has no shorter wavelength",
          not _by(on, "AirBlock"))
    idle = _model()
    idle[1]["idle_air"] = True
    check("a material marked as idle air is passed over",
          not _by(W._refinement_plan(idle, RES, auto_fine=True), "Slab"))
    mag = [_mat("ferrite", "dielectric", [_box("Core", (0, 0, 0), (10, 10, 10))],
                epsR=4.0, mu=9.0, tanD=0.0, kappa=0.0)]
    core = _by(W._refinement_plan(mag, RES, auto_fine=True), "Core", "dielectric")
    check("permeability counts: eps_r 4, mu_r 9 is an index of 6",
          len(core) == 1 and abs(core[0]["step"] - RES / 6.0) < 1e-12)

    msl = W._refinement_plan(mats, RES, auto_fine=True, in_material=True)
    check("microstrip mode (the cell is already sized in the substrate): no dielectric entry, "
          "the wall and small-part entries stay",
          not any(e.get("auto_fine") == "dielectric" for e in msl)
          and len(_by(msl, "Pipe", "wall")) == 1 and len(_by(msl, "Pin", "small")) == 1)

    check("the dielectric zone covers the part's box on ALL three axes",
          len(slab) == 1 and [len(slab[0]["zones"][i]) for i in range(3)] == [1, 1, 1]
          and slab[0]["zones"][0][0][:2] == (-10.0, 10.0)
          and slab[0]["zones"][1][0][:2] == (-5.0, 5.0)
          and slab[0]["zones"][2][0][:2] == (30.0, 55.0))
    tiny = [_mat("ceramic", "dielectric", [_box("Chip", (0, 0, 0), (2, 1, 1))],
                 epsR=1.0, mu=1.0, tanD=0.0, kappa=0.0)]
    check("the small-part rule is for METAL: a small dielectric gets no small-part entry",
          not any(e.get("auto_fine") == "small"
                  for e in W._refinement_plan(tiny, RES, auto_fine=True))
          and not _by(on, "Slab", "small") and not _by(on, "Lens", "small"))
    # a face in a metal BOX's plane, and a face a hair from another part's plane
    gp = _model()
    gp[0]["prims"].append(_box("Ground", (-20, -8, 29.0), (20, 8, 30.0)))     # top face at the slab's z 30
    gp[0]["prims"].append(_stl("Post", (-10.02, -1, 40), (-9.5, 1, 45), 0.5))  # x plane 0.02 mm off the slab's -10
    fl = _by(W._refinement_plan(gp, RES, auto_fine=True), "Slab", "dielectric")[0]["face_lines"]
    check("no face line in the plane of a metal BOX's face (the thirds rule owns that edge), none "
          "within a tenth of a cell of another part's plane (a sliver); the rest stay",
          fl.get(2) == (55.0,) and fl.get(0) == (10.0,) and fl.get(1) == (-5.0, 5.0), repr(fl))
    rod = _mat("m", "metal", [_stl("Rod", (0, 0, 0), (0.6, 0.6, 9.0), 0.3)])
    rz = _by(W._refinement_plan([rod], RES, auto_fine=True), "Rod", "small")
    z_end = W.AUTO_FINE_END_LENGTHS * 0.6
    check("a LONG thin part is refined along its length at its two ENDS only (%g widths each)"
          % W.AUTO_FINE_END_LENGTHS,
          len(rz) == 1 and len(rz[0]["zones"][2]) == 2
          and abs(rz[0]["zones"][2][0][1] - z_end) < 1e-9
          and abs(rz[0]["zones"][2][1][0] - (9.0 - z_end)) < 1e-9
          and len(rz[0]["zones"][0]) == 1, repr(rz and rz[0]["zones"]))
    flat = _mat("m", "metal", [_box("Face", (0, 0, 0), (6, 1.0, 0.0))])
    fz = _by(W._refinement_plan([flat], RES, auto_fine=True), "Face", "small")
    check("a strip drawn with NO thickness is refined at half its width, like the 0.2 mm one",
          len(fz) == 1 and abs(fz[0]["step"] - 0.5) < 1e-12 and fz[0]["zones"][2] == [],
          repr(fz and fz[0]["zones"]))

    # -- 5. ON adds, it never removes or reorders what OFF had ---------------
    base = [_strip(e) for e in on if not e.get("auto_fine")]
    check("switch on: every entry the old plan had for a part the rules do not touch is still "
          "there, in the same order",
          base == [_strip(e) for e in off if e["src"].get("label") != "Pipe"])

    # -- 6. the note for a model saved before the switch ----------------------
    class A:
        pass
    a_off, a_on, a_none = A(), A(), A()
    a_off.AutoFineMesh, a_on.AutoFineMesh = False, True
    note = W._auto_fine_note(a_off, mats, RES, (), 0.0)
    check("switch off on a model the rules would change: ONE note that names the pipe, the pin "
          "and the dielectrics and says how to turn it on",
          isinstance(note, str) and note.startswith("EMStudio: NOTE - ")
          and "'Pipe'" in note and "'Pin'" in note and "'Slab'" in note and "'Lens'" in note
          and "'Plate'" not in note and "AutoFineMesh" in note, repr(note))
    check("switch on: no note", W._auto_fine_note(a_on, mats, RES, (), 0.0) is None)
    check("an analysis with NO such property (a gate's stand-in): no note",
          W._auto_fine_note(a_none, mats, RES, (), 0.0) is None)
    plain = [_mat("metal", "metal", [_stl("Plate", (-50, -50, 70), (50, 50, 71), 1.0)])]
    check("switch off on a model the rules would NOT change: no note",
          W._auto_fine_note(a_off, plain, RES, (), 0.0) is None)
    check("_auto_fine_on: off for a missing property, on only when it is true",
          W._auto_fine_on(a_on) and not W._auto_fine_on(a_off) and not W._auto_fine_on(a_none))

    # -- 7. the grid count sees the new lines ---------------------------------
    lo, hi = (-60.0, -60.0, -10.0), (60.0, 60.0, 100.0)
    f_off = W._refined_floor(mats, off, lo, hi, RES, 1.4)
    f_on = W._refined_floor(mats, on, lo, hi, RES, 1.4)
    check("the cell estimate grows on every axis with the switch on (%r -> %r)" % (f_off, f_on),
          all(b > a for a, b in zip(f_off, f_on)))

    # -- 7b. an irregular metal solid's flat walls go on the grid ------------
    guide = _stl("Guide", (-12.7, -6.35, 0), (12.7, 6.35, 29), 1.27)
    gm = [_mat("metal", "metal", [guide])]
    real_faces = W._metal_faces
    lo, hi = (-11.43, -5.08, 0.0), (11.43, 5.08, 24.0)
    W._metal_faces = lambda mats: [
        (0, 1, -11.43, lo, hi, "Guide", guide, gm[0], True),     # inner wall
        (0, -1, 11.43, lo, hi, "Guide", guide, gm[0], True),
        (2, -1, 24.0, lo, hi, "Guide", guide, gm[0], True),      # back short
        (0, 1, 12.7, lo, hi, "Guide", guide, gm[0], True),       # ON the bounding box: a line already
        (1, 1, 6.30, lo, hi, "Guide", guide, gm[0], True),       # 0.05 mm from the box's 6.35: a sliver
        (1, 1, 2.0, (0, 0, 0), (0.5, 0, 0.5), "Guide", guide, gm[0], True),   # a facet, not a wall
        (1, 1, 3.0, lo, hi, "Guide", guide, gm[0], False)]       # a BOX's face: openEMS's own rule
    try:
        fe = [e for e in W._refinement_plan(gm, RES, auto_fine=True) if e.get("auto_fine") == "faces"]
        fe_off = [e for e in W._refinement_plan(gm, RES) if e.get("face_lines")]
    finally:
        W._metal_faces = real_faces
    check("the flat inner walls READ from an irregular metal solid become grid lines (x -11.43, "
          "11.43; z 24) and nothing is refined; not a face on a line that exists, a hair from "
          "one, a facet under a cell wide, or a box's own face; none with the switch off",
          len(fe) == 1 and fe[0]["face_lines"] == {0: (-11.43, 11.43), 2: (24.0,)}
          and fe[0]["zones"] == {0: [], 1: [], 2: []} and fe[0]["step"] == RES and not fe_off,
          repr(fe and fe[0]["face_lines"]))

    # -- 8. open air is not filled twice ------------------------------------
    old_lines = [0.0, 100.0]
    raw = W._refine_lines(old_lines, [(40.0, 42.0, 0.5)], RES, 1.4)
    slim = W._slim_lines(old_lines, raw, RES)
    import itertools
    allp = sorted(set(old_lines) | set(slim))
    gaps = [b - a for a, b in zip(allp[:-1], allp[1:])]
    check("_slim_lines keeps the graded lines round a zone and drops the march through open air "
          "(%d of %d kept; nothing finer than the zone's 0.5 mm)" % (len(slim), len(raw)),
          0 < len(slim) < len(raw) / 3 and min(gaps) > 0.49
          and all(38.0 < x < 45.0 for x in slim), (len(slim), len(raw), min(gaps)))
    empty_axis = W._refined_floor([], [], (0.0, 0.0, 0.0), (140.0, 140.0, 140.0), RES, 1.4, slim=True)
    check("the cell estimate of a model with NO zone is the plain count (100 lines for 140 mm at "
          "1.4 mm, less the floor's slack), not twice it", all(90 <= n <= 101 for n in empty_axis),
          repr(empty_axis))
    f_face = W._refined_floor([], [{"src": {"start": [0, 0, 0], "stop": [1, 1, 1]}, "blanket": None,
                                    "zones": {0: [], 1: [], 2: []},
                                    "face_lines": {0: (3.3, 77.7)}}],
                              (0.0, 0.0, 0.0), (140.0, 140.0, 140.0), RES, 1.4, slim=True)
    f_pair = W._refined_floor([], [{"src": {"start": [0, 0, 0], "stop": [1, 1, 1]}, "blanket": None,
                                    "zones": {0: [], 1: [], 2: []},
                                    "face_lines": {0: (3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9)}}],
                              (0.0, 0.0, 0.0), (140.0, 140.0, 140.0), RES, 1.4, slim=True)
    check("...a face line never lowers it, and lines closer than a cell each count (six 0.1 mm "
          "cells are six cells)",
          f_face[0] >= empty_axis[0] and f_face[1:] == empty_axis[1:]
          and f_pair[0] >= empty_axis[0] + 4, repr((empty_axis, f_face, f_pair)))
    zone = [{"src": {"start": [0, 0, 0], "stop": [1, 1, 1]}, "blanket": None,
             "zones": {0: [(60.0, 62.0, 0.2)], 1: [], 2: []}}]
    fz0 = W._refined_floor([], zone, (0.0, 0.0, 0.0), (140.0, 140.0, 140.0), RES, 1.4, slim=True)
    # 10 cells in the zone; outside it the cell grows 0.4 mm per mm: ln(1.4/0.2)/0.4 = 4.9 cells a side
    check("...and a zone costs its own cells AND the grading either side of it (about 100 - 5 + "
          "10 + 2 x 4.9 = 115 lines on that axis, less the slack), not the zone alone",
          110 <= fz0[0] <= 118 and fz0[1:] == empty_axis[1:], repr(fz0))

    class B:
        AutoFineMesh = True
    check("_auto_fine_on: microstrip mode keeps its own mesher whatever the switch says",
          W._auto_fine_on(B()) and not W._auto_fine_on(B(), True))

    print("\n%d checks, %d failed" % (COUNT[0], len(FAILURES)))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
