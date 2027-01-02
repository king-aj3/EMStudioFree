# SPDX-License-Identifier: LGPL-2.1-or-later
"""The FreeCAD backend of ``emstudio.geometry.kernel``.

Each function is the exact ``Part`` read or call the solver code made before
it moved here — same attribute, same arguments, same result object — so the
floats a deck is written from cannot change. ⚠ Keep it that way: a
"tidier" version that, say, rebuilds the bounding box or normalises an axis
would move numbers in the last digit and turn the byte-identical proof red for
a reason that is not a bug. Any computation belongs in the caller.

``FreeCAD``/``Part`` are imported only where a question needs FreeCAD's
types (the cylinder test, a vector, a polygon face); the plain attribute
reads work on the stand-in shapes the plain-python gates use. See the
kernel's docstring.
"""
from __future__ import annotations

from emstudio.geometry.kernel import XYZ, Cylinder


def bbox(shape):
    # getattr with a default, as palace/model.py read it before the move: an
    # object that is not a shape has no box (the declared-ports fallback).
    return getattr(shape, "BoundBox", None)


def solids(shape):
    # Same forgiving read as bbox ("has no solid" is how a non-shape reads).
    return getattr(shape, "Solids", None) or []


def faces(shape):
    # Forgiving, as the openEMS writer read it (getattr(shape, "Faces", [])).
    return getattr(shape, "Faces", None) or []


def edges(shape):
    # Forgiving, as the openEMS writer read it (getattr(sec, "Edges", None)).
    return getattr(shape, "Edges", None) or []


def vertex_points(shape):
    return [v.Point for v in shape.Vertexes]


def volume(shape):
    return shape.Volume


def area(shape):
    return shape.Area


def length(shape):
    return shape.Length


def center_of_mass(shape):
    c = shape.CenterOfMass
    return XYZ(c.x, c.y, c.z)


def normal_at(face, u, v):
    # Only .x/.y/.z are read, so open_coil_elmer's stand-in faces (whose
    # normalAt returns a bare object with those three) keep working.
    n = face.normalAt(u, v)
    return XYZ(n.x, n.y, n.z)


def cylinder(face):
    import Part

    surf = face.Surface
    if not isinstance(surf, Part.Cylinder):
        return None
    c, a = surf.Center, surf.Axis
    return Cylinder(surf.Radius, XYZ(c.x, c.y, c.z), XYZ(a.x, a.y, a.z))


def curvature_radius(face):
    # Face.curvatureAt answers the two principal curvatures (1/mm, signed);
    # the larger magnitude is the tighter bend. A degenerate point (a cone's
    # apex, a pole) raises in OpenCASCADE: "cannot be read" is inf here, so
    # the caller's verdict never rests on a point that has no curvature.
    u1, u2, v1, v2 = face.ParameterRange
    try:
        k = max(abs(float(c)) for c in
                face.curvatureAt(0.5 * (u1 + u2), 0.5 * (v1 + v2)))
    except Exception:                                        # noqa: BLE001
        return float("inf")
    return 1.0 / k if k > 0.0 else float("inf")


#: FreeCAD surface TypeId -> (kernel kind, the attribute holding its
#: direction). This is openems/geometry.py's own pre-move table
#: (_FRAME_DIR_ATTR + _FRAME_FREE), so the kinds and directions it reads
#: are the ones it always read.
_SURFACE = {
    "Part::GeomPlane": ("plane", "Axis"),
    "Part::GeomCylinder": ("cylinder", "Axis"),
    "Part::GeomCone": ("cone", "Axis"),
    "Part::GeomToroid": ("torus", "Axis"),
    "Part::GeomSurfaceOfRevolution": ("revolution", "Direction"),
    "Part::GeomSurfaceOfExtrusion": ("extrusion", "Direction"),
    "Part::GeomSphere": ("sphere", None),
}


def surface_axis(face):
    surf = face.Surface
    kind, attr = _SURFACE.get(getattr(surf, "TypeId", ""), ("other", None))
    return kind, (getattr(surf, attr) if attr else None)


def line_direction(edge):
    # getattr with a default, as axis_profile read it: an edge whose curve
    # cannot be read is simply not a line.
    curve = getattr(edge, "Curve", None)
    if getattr(curve, "TypeId", "") == "Part::GeomLine":
        return curve.Direction
    return None


def is_plane(face):
    # By type NAME, exactly as wire_extract tested it before the move.
    return type(face.Surface).__name__ == "Plane"


def is_line(edge):
    # By type NAME, exactly as the NEC-2 writer tested it before the move.
    return type(edge.Curve).__name__ == "Line"


def is_closed(shape):
    return shape.isClosed()


def is_null(shape):
    return shape.isNull()


def is_valid(shape):
    return shape.isValid()


def is_inside(shape, point, tol, on_boundary):
    return shape.isInside(point, tol, on_boundary)


def point_distance(shape, point):
    import Part

    return shape.distToShape(Part.Vertex(point))[0]


def distance(shape_a, shape_b):
    d, pairs, _info = shape_a.distToShape(shape_b)
    return d, pairs


def parameter_range(edge):
    return edge.FirstParameter, edge.LastParameter


def value_at(edge, t):
    return edge.valueAt(t)


def discretize(edge, **how):
    return edge.discretize(**how)


def vector(x, y, z):
    import FreeCAD

    return FreeCAD.Vector(x, y, z)


def vertex(point):
    import Part

    return Part.Vertex(point)


def segment(a, b):
    import Part

    return Part.LineSegment(a, b).toShape()


def line_edge(a, b):
    import Part

    return Part.makeLine(a, b)


def polygon(points):
    import Part

    return Part.makePolygon(points)


def polygon_face(points):
    import Part

    return Part.Face(Part.makePolygon(points))


def box(dx, dy, dz, origin):
    import Part

    return Part.makeBox(dx, dy, dz, origin)


def rotated_copy(shape, rows):
    # openems/geometry.py's _frame_matrix + _in_frame, moved verbatim.
    import FreeCAD

    (a, b, c) = rows
    out = shape.copy()
    out.transformShape(FreeCAD.Matrix(a[0], a[1], a[2], 0.0,
                                      b[0], b[1], b[2], 0.0,
                                      c[0], c[1], c[2], 0.0,
                                      0.0, 0.0, 0.0, 1.0))
    return out


def common(shape, tool):
    return shape.common(tool)


def section(shape, tool):
    return shape.section(tool)


def fuse(first, others):
    return first.multiFuse(others)


def remove_splitter(shape):
    return shape.removeSplitter()


def export_brep(shape, path):
    return shape.exportBrep(path)


def save_shape(shape, path):
    return shape.exportBinary(str(path))


def load_shape(path):
    import Part

    s = Part.Shape()
    s.importBinary(str(path))
    return _typed(s)


def _typed(s):
    # A shape read from a file is a plain Part.Shape, while a document's is
    # typed (Part.Solid, Part.Face …) and the face and edge questions read
    # the typed object's attributes (.Surface, .Curve, CenterOfMass). The
    # one sub-shape of its own type IS the shape: same TShape, location and
    # orientation.
    if s.isNull():
        return s
    attr = {"Solid": "Solids", "Shell": "Shells", "Face": "Faces",
            "Wire": "Wires", "Edge": "Edges", "Vertex": "Vertexes",
            "CompSolid": "CompSolids"}.get(s.ShapeType)
    return getattr(s, attr)[0] if attr else s


def tessellate(shape, linear, angular):
    import Mesh  # noqa: F401  (registers the STL writer on some builds)
    import MeshPart

    return MeshPart.meshFromShape(Shape=shape, LinearDeflection=linear,
                                  AngularDeflection=angular, Relative=False)


def write_stl(mesh, path):
    return mesh.write(path)


def read_stl(path):
    import Mesh

    return Mesh.Mesh(str(path))


def is_mesh(obj):
    # The duck test bore_occupant used: a FreeCAD Mesh carries both.
    return hasattr(obj, "Topology") and hasattr(obj, "CountFacets")


def facet_count(mesh):
    return mesh.CountFacets


def shape_from_mesh(mesh, tol):
    import Part

    shp = Part.Shape()
    shp.makeShapeFromMesh(mesh.Topology, tol)
    return shp
