# SPDX-License-Identifier: LGPL-2.1-or-later
"""The geometry kernel: every question a solver asks of a shape, in one place.

The solver modules used to ask FreeCAD's ``Part`` API directly — about 125
places in nine modules (counted 2026-11-01). A module that has moved asks
this one instead, and ``tests/smoke.py`` holds it to that: a moved module that
imports FreeCAD, Part or MeshPart again fails the smoke test.

ONE BACKEND PER PROCESS. Every function here hands its question to the
backend chosen for the process. FreeCAD's (``kernel_freecad``) is the default
and the only one shipped. Two OpenCASCADE builds in one process are not an
option — FreeCAD already carries its own — so there is no per-shape dispatch.
Another backend is named once, with ``_use``, before the first question;
private, so the question list below stays closed.

WHAT "MOVED" MAY CHANGE: nothing. Each FreeCAD backend function is the very
``Part`` call it replaced, so a deck is written from the same floats and comes
out as the same bytes. Each move is proved that way — every deck the shipped
examples and templates write, compared byte for byte before and after, under
FreeCAD 0.21.2 and 1.1.4 — and ``tests/smoke.py`` checks each function against
the ``Part`` call it stands for on real shapes.

SHAPES ARE NOT WRAPPED. A shape is the backend's own object (FreeCAD: a
``Part.Shape``) and passes through untouched, so code that has not moved yet
can still be handed a shape the kernel returned. What the kernel returns that
is not a shape is plain Python (floats, ``XYZ``, ``Cylinder``) — except
``bbox``, which returns the backend's own bounding box; callers use only the
attributes its docstring lists.

⚠ THE FORGIVING READS ARE DELIBERATE. ``bbox`` answers None, and ``solids``,
``faces`` and ``edges`` answer [], for an object that is not a shape, because
the code they replaced read ``getattr(shape, "BoundBox", None)`` (and the
openEMS writer ``getattr(shape, "Faces", [])``). The plain-python gates depend on it:
``declared_ports`` hands the Palace model stand-in shapes that carry only a
``BoundBox``, and runs without FreeCAD. Nothing here imports FreeCAD until a
question needs it (``cylinder`` tests the surface's type; ``vector`` and
``polygon_face`` build FreeCAD objects).

VECTORS ARE THE BACKEND'S. Arithmetic whose result feeds a deck or a check
(the half-plane sections the Elmer 3-D path cuts) is done in ``vector()``s,
which in FreeCAD are ``FreeCAD.Vector`` — the same C++ arithmetic as before.
Re-doing it in plain Python would agree only to the last bit, and not even
that everywhere: clang on Apple Silicon fuses multiply-adds, plain Python
never does.

``API`` lists every question. The smoke test fails if this module, or a
backend, has a public function the list does not name — so adding one is a
deliberate act that the equivalence check then has to cover.
"""
from __future__ import annotations

from collections import namedtuple

#: A point or direction, in mm. A plain tuple with names, so a deck can format
#: it and a gate can build one without any CAD kernel.
XYZ = namedtuple("XYZ", "x y z")

#: A cylindrical surface: ``radius`` in mm; ``center`` a point on its axis;
#: ``axis`` the axis direction (unit length, as the kernel reports it).
Cylinder = namedtuple("Cylinder", "radius center axis")

API = ("bbox", "solids", "faces", "edges", "vertex_points", "volume",
       "area", "length", "center_of_mass", "normal_at", "cylinder",
       "curvature_radius",
       "surface_axis", "line_direction", "is_plane", "is_line", "is_closed",
       "is_null", "is_valid", "is_inside", "point_distance", "distance",
       "parameter_range", "value_at", "discretize", "vector", "vertex",
       "segment", "line_edge", "polygon", "polygon_face", "box", "rotated_copy",
       "common", "section", "fuse", "remove_splitter", "export_brep",
       "tessellate", "write_stl", "is_mesh", "facet_count",
       "shape_from_mesh", "save_shape", "load_shape", "read_stl")

#: ``surface_axis`` kinds. The FreeCAD backend maps its surface types onto
#: these; a face of any other type is "other".
SURFACE_KINDS = ("plane", "cylinder", "cone", "torus", "sphere",
                 "revolution", "extrusion", "other")

_impl = None


def _backend():
    global _impl
    if _impl is None:
        from emstudio.geometry import kernel_freecad

        _impl = kernel_freecad
    return _impl


def _use(backend):
    """Make ``backend`` (a module defining every name in ``API``) this
    process's backend. Naming the one already in use is a no-op.

    ⚠ Anything else raises once a backend is in use — including the FreeCAD
    default, which the first question chooses. Shapes from two kernels can
    never meet in one question, and a switch after the first answer would
    leave earlier shapes belonging to the other kernel: the error is the
    only safe answer.
    """
    global _impl
    if _impl is not None and _impl is not backend:
        raise RuntimeError(
            "geometry kernel: {0} is already this process's backend; "
            "{1} cannot replace it".format(_impl.__name__,
                                           getattr(backend, "__name__", backend)))
    _impl = backend


def bbox(shape):
    """The shape's axis-aligned bounding box, or None if it is not a shape.

    Attributes a caller may use: ``XMin YMin ZMin XMax YMax ZMax``,
    ``XLength YLength ZLength`` and ``DiagonalLength`` (mm), and ``Center``
    (a kernel ``vector``), and ``intersect(other_box)`` -> bool. A kernel
    MESH answers too (``tessellate``, a document's mesh). ⚠ On a CURVED
    solid FreeCAD's box can be
    the tessellation's, slightly inside the true surface (the coil-ring
    lesson) — read a radius with ``cylinder`` instead.
    """
    return _backend().bbox(shape)


def solids(shape):
    """The solids of a shape, in the kernel's order; [] if it has none or is
    not a shape."""
    return _backend().solids(shape)


def faces(shape):
    """The faces of a shape, in the kernel's order; [] if not a shape."""
    return _backend().faces(shape)


def edges(shape):
    """The edges of a shape, in the kernel's order; [] if not a shape."""
    return _backend().edges(shape)


def vertex_points(shape):
    """The shape's vertices as kernel vectors, in the kernel's order (an
    edge: its start first, its end last)."""
    return _backend().vertex_points(shape)


def volume(shape):
    """The shape's volume, mm³, as the kernel computes it. A kernel mesh
    answers too, with the mesh's own reading (``measure.min_feature_mm`` takes
    its magnitude, as it did before the move)."""
    return _backend().volume(shape)


def area(shape):
    """The shape's surface area, mm². A kernel mesh answers too."""
    return _backend().area(shape)


def length(shape):
    """An edge's (or a wire's) length, mm."""
    return _backend().length(shape)


def center_of_mass(shape):
    """The shape's centre of mass, an ``XYZ`` in mm."""
    return _backend().center_of_mass(shape)


def normal_at(face, u, v):
    """The face's normal at surface parameters (u, v), an ``XYZ``."""
    return _backend().normal_at(face, u, v)


def cylinder(face):
    """A ``Cylinder`` if the face lies on a cylindrical surface, else None."""
    return _backend().cylinder(face)


def curvature_radius(face):
    """The face's TIGHTEST radius of curvature at the middle of its parameter
    range, mm; ``inf`` on a flat face or where the curvature cannot be read.

    Asked by the openEMS mesher to tell a WIRE from a WALL (v1.18.0,
    geometry.off_axis_wall): both are thin by 2V/A, but a wire's surface
    curls round its own thickness (radius about 2V/A) and a tube's, a
    cone's or a dish's does not. ⚠ The middle of the parameter range can lie
    in a hole of the face; the SURFACE's curvature there is still the right
    answer, which is why no point-on-face test is made."""
    return _backend().curvature_radius(face)


def surface_axis(face):
    """``(kind, direction)`` of the face's surface: kind one of
    ``SURFACE_KINDS``; direction a kernel vector — the normal of a plane,
    the axis of a cylinder, cone or torus, the direction of a surface of
    revolution or extrusion — or None (a sphere, or "other")."""
    return _backend().surface_axis(face)


def line_direction(edge):
    """The direction (a kernel vector) of an edge that is a straight line,
    else None — including an edge whose curve cannot be read."""
    return _backend().line_direction(edge)


def is_plane(face):
    """True if the face lies on a plane."""
    return _backend().is_plane(face)


def is_line(edge):
    """True if the edge is a straight line segment."""
    return _backend().is_line(edge)


def is_closed(shape):
    """True if the edge (or wire) closes on itself — a circle, a closed
    spline."""
    return _backend().is_closed(shape)


def is_null(shape):
    """True for an empty shape (an empty boolean result)."""
    return _backend().is_null(shape)


def is_valid(shape):
    """True if the kernel's own checker accepts the shape."""
    return _backend().is_valid(shape)


def is_inside(shape, point, tol, on_boundary):
    """True if ``point`` (a kernel vector) is inside the solid; a point
    within ``tol`` of its surface counts as inside when ``on_boundary``."""
    return _backend().is_inside(shape, point, tol, on_boundary)


def point_distance(shape, point):
    """The shortest distance from ``point`` (a kernel vector) to the shape,
    mm."""
    return _backend().point_distance(shape, point)


def distance(shape_a, shape_b):
    """``(d, pairs)``: the shortest distance between two shapes (mm), and
    the point pairs ``(on_a, on_b)`` (kernel vectors) where it is reached."""
    return _backend().distance(shape_a, shape_b)


def parameter_range(edge):
    """The edge's curve parameters at its two ends, ``(first, last)``."""
    return _backend().parameter_range(edge)


def value_at(edge, t):
    """The point on the edge at curve parameter ``t``, a kernel vector."""
    return _backend().value_at(edge, t)


def discretize(edge, **how):
    """Points along the edge as kernel vectors. ``how`` is ONE of
    ``Number=n``, ``Deflection=mm`` or ``QuasiDeflection=mm``. ⚠ On an
    interpolated B-spline OpenCASCADE ignores ``Deflection`` (the NEC-2
    writer measures what it got rather than trusting it)."""
    return _backend().discretize(edge, **how)


def vector(x, y, z):
    """A backend vector. A caller may use ``x y z Length``, ``+``/``-`` with
    another vector, ``*`` by a number (vector on the LEFT — in FreeCAD,
    vector * vector is the dot product), ``dot``, ``cross`` and
    ``normalize()``, which normalises IN PLACE and returns the vector."""
    return _backend().vector(x, y, z)


def vertex(point):
    """A vertex shape at ``point`` (a kernel vector)."""
    return _backend().vertex(point)


def segment(a, b):
    """A straight edge from ``a`` to ``b`` (kernel vectors).

    ⚠ ``segment`` and ``line_edge`` build the SAME line two ways and they
    are NOT bit-identical: measured 2026-11-01 on FreeCAD 0.21.2 and 1.1.4
    over 200 random pairs, 6 BREPs and 3 ``distance`` results differed. The
    openEMS geometry's rays used one and its writer the other; each keeps
    its own, so no number moves."""
    return _backend().segment(a, b)


def line_edge(a, b):
    """A straight edge from ``a`` to ``b`` — the openEMS writer's way of
    building one (see ``segment`` for why there are two)."""
    return _backend().line_edge(a, b)


def polygon(points):
    """The open polygon (a wire of straight edges) through ``points`` (kernel
    vectors), as ``Part.makePolygon`` builds it — a point equal to the one
    before it adds no edge; repeat the first point last to close it. Antenna
    from Selection's wire model."""
    return _backend().polygon(points)


def polygon_face(points):
    """A planar face bounded by the closed polygon through ``points``
    (kernel vectors; repeat the first point last to close it)."""
    return _backend().polygon_face(points)


def box(dx, dy, dz, origin):
    """An axis-aligned box of size dx x dy x dz (mm) with its low corner at
    ``origin`` (a kernel vector)."""
    return _backend().box(dx, dy, dz, origin)


def rotated_copy(shape, rows):
    """A COPY of ``shape`` in the frame whose axes are the three ``rows``
    (unit vectors, as tuples; right-handed): a pure rotation taking global
    coordinates into that frame. The original is untouched."""
    return _backend().rotated_copy(shape, rows)


def common(shape, tool):
    """The part of ``shape`` that is also in ``tool`` (a boolean common)."""
    return _backend().common(shape, tool)


def section(shape, tool):
    """The intersection of ``shape``'s boundary with ``tool``: edges and
    vertices (a cut through a solid by a face gives the outline)."""
    return _backend().section(shape, tool)


def fuse(first, others):
    """``first`` fused with every shape in ``others`` (a boolean union).
    ⚠ OpenCASCADE's fuse is not total — check ``is_valid`` on the result."""
    return _backend().fuse(first, others)


def remove_splitter(shape):
    """The shape with coplanar faces a boolean left at seams merged."""
    return _backend().remove_splitter(shape)


def export_brep(shape, path):
    """Write the shape to ``path`` as an OpenCASCADE BREP file (gmsh merges
    these directly)."""
    return _backend().export_brep(shape, path)


def save_shape(shape, path):
    """Write the shape to ``path`` as OpenCASCADE's binary BREP: every number
    as the double it is, where ``export_brep``'s text keeps 15 significant
    digits (so a shape read back from text can differ in its last bits, and
    so can every number computed from it). ⚠ Not quite a bit-exact round
    trip: OpenCASCADE normalises a unit direction AGAIN when it reads one, so
    a direction can move by one unit in its last place (measured 2026-11-02:
    8 of 357 shapes)."""
    return _backend().save_shape(shape, path)


def load_shape(path):
    """The shape ``save_shape`` wrote to ``path``, as it was."""
    return _backend().load_shape(path)


def tessellate(shape, linear, angular):
    """A kernel MESH of the shape's surface: chords within ``linear`` mm of
    it (absolute) and ``angular`` radians between facet normals."""
    return _backend().tessellate(shape, linear, angular)


def write_stl(mesh, path):
    """Write a kernel mesh (or a document's own mesh) to ``path`` as STL."""
    return _backend().write_stl(mesh, path)


def read_stl(path):
    """A kernel mesh of the binary STL at ``path`` (``write_stl``'s inverse:
    the same triangles; points that coincide exactly are one point)."""
    return _backend().read_stl(path)


def is_mesh(obj):
    """True if ``obj`` is a triangle mesh (a document's imported mesh) rather
    than a shape."""
    return _backend().is_mesh(obj)


def facet_count(mesh):
    """How many triangles a mesh has."""
    return _backend().facet_count(mesh)


def shape_from_mesh(mesh, tol):
    """A shape made of the mesh's triangles (sewn within ``tol`` mm), so the
    shape questions — ``distance`` — can be asked of it."""
    return _backend().shape_from_mesh(mesh, tol)
