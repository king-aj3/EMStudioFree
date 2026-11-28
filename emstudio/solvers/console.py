# SPDX-License-Identifier: LGPL-2.1-or-later
"""Say something to the user from solver code: FreeCAD's Report view.

Solver modules moved behind the geometry kernel may not import FreeCAD (the
seam check in ``tests/smoke.py``), yet two of them still had one FreeCAD use
that is not geometry at all: printing a model note to the Report view. That
one use lives here, so they import no FreeCAD themselves.

Outside FreeCAD (the plain-python gates) it prints NOTHING, which is what the
code it replaced did: it imported FreeCAD inside a try and stayed silent when
that failed. A gate's output therefore does not change — unless a program
with no FreeCAD gives it somewhere to say it (``sink``): its own report
pane, showing what FreeCAD's Report view would.
"""
from __future__ import annotations

#: Where ``say`` sends its text in a process with NO FreeCAD: a callable
#: ``sink(kind, text)``, ``kind`` "message" or "warning" — set by a program
#: that shows a report pane of its own. None (every plain-python gate) says nothing,
#: as before. ⚠ Called from a solver's WORKER thread too: a sink must only
#: queue the text, never touch a widget.
sink = None


def say(text, warning=False):
    """Print ``text`` (end it with a newline) to FreeCAD's Report view, as a
    warning or a message — or, with no FreeCAD, hand it to ``sink``. Returns
    False, saying nothing, when there is neither."""
    try:
        import FreeCAD
    except Exception:                                        # noqa: BLE001
        if sink is None:
            return False
        sink("warning" if warning else "message", text)
        return True
    (FreeCAD.Console.PrintWarning if warning
     else FreeCAD.Console.PrintMessage)(text)
    return True
