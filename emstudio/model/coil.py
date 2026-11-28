# SPDX-License-Identifier: LGPL-2.1-or-later
"""A coil's winding axis — plain data, read by the Elmer writer from a
run's copy and by the document object (``emstudio.objects.coil``) alike."""
from __future__ import annotations

AXIS_VECTORS = {"+X": (1.0, 0.0, 0.0),
                "+Y": (0.0, 1.0, 0.0),
                "+Z": (0.0, 0.0, 1.0)}


def axis_vector(obj):
    """The coil's winding axis as a unit vector; +Z for documents predating it."""
    return AXIS_VECTORS.get(getattr(obj, "Axis", "+Z"), (0.0, 0.0, 1.0))
