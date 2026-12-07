# SPDX-License-Identifier: LGPL-2.1-or-later
"""Enter never presses the button that merely holds the focus.

Every EMStudio dialog is built on one rule (the Cable Designer's
``update_btn`` comment has its history, 2026-11-21): Enter, typed to finish
a number, goes to the dialog's DEFAULT button or to nothing — never to a
solve, an export or a "+ level" the user clicked a moment ago. The dialogs
get that from Qt: a push button that is not auto-default ignores Return and
Enter, the key travels on to the dialog, and the dialog presses its default.

⚠ That holds only where the desktop's theme leaves Return out of its
"keys that press a button". Qt 6 asks the platform theme for that list, and
the GNOME family's (GNOME, Cinnamon, MATE, Unity, …) answers Space, Return,
Enter and Select. Measured 2026-12-07 on a Cinnamon desktop under FreeCAD
26.3 and 1.1.4 (Qt 6): Return and keypad Enter on a focused, not-auto-default
button PRESSED it — Solve…, Verify with NEC2, Sweep & ingest, Export →
FreeCAD, "+ level", Current Sharing… — in every dialog tried. (Each solve
still stopped at its estimate box; the edits and the export did not.)
FreeCAD 0.21.2 (Qt 5) has no such list, which is why the offscreen GUI check
never saw it.

:func:`guard` gives a dialog the rule back on every desktop: a button that
is neither the default nor auto-default has its Return / Enter handed on to
the dialog unpressed, exactly as Qt does where the theme does not claim the
key. Space and a click press it as before; a default or auto-default button
(OK, Close, Update, …) answers Enter as before. Check boxes and radio
buttons are held too: under the same theme Enter toggled one.

Three more places where a platform kept Enter from the default button, all
measured the same day and all handed on the same way:

* a plain (not editable) drop-down box — under the GNOME family's theme
  Return OPENED its list, in every dialog (Space, F4 and Alt+Down still do;
  once the list is open its keys are the list's own);
* on macOS, a table that holds cell widgets — the Cable Designer's litz
  levels and bundle members. Qt's Mac table swallows Return whenever it has
  editors open, and a cell's spin box counts as one: Enter typed to finish a
  number in a cell reached nothing, so the read-outs stayed stale, which is
  the very thing Update-on-Enter exists to stop. A cell the table would
  itself open for editing on Return (the Mac's own edit key) is left to it,
  and so is the Return that ENDS such an edit: the table is "editing" then,
  and handing that key on would press the default button on a cell whose
  new text has not been committed yet (review, 2026-12-07);
* a group box, under the GNOME family's theme on Qt 6.8 (FreeCAD 1.1.4's):
  there it takes every "button" key as a press of its own check box and
  swallows it, WITHOUT asking whether it has a check box — so Return typed
  in any spin box or line inside a group box went no further (measured:
  KeyPress reached the group box, was accepted there, and never reached the
  dialog; 130 + 54 presses failed in the GUI check's two "Enter keeps…"
  cases alone). Qt 6.11 (FreeCAD 26.3) no longer does it.
"""

from __future__ import annotations

import sys

_FILTER_CLASS = None


def _filter_class():
    """The event-filter class, made on first use: Qt is imported lazily so
    this module loads with no GUI, like the dialogs that build theirs inside
    a function."""
    global _FILTER_CLASS
    if _FILTER_CLASS is not None:
        return _FILTER_CLASS
    try:
        from PySide import QtCore, QtWidgets
    except ImportError:
        # ``PySide`` is FreeCAD's own wrapper module; outside FreeCAD the same
        # names come from PySide6. Inside FreeCAD the try always succeeds.
        from PySide6 import QtCore, QtWidgets

    enters = (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter)
    keys = (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease)
    # A dialog's widgets are not all there when it is built (table rows,
    # pages filled on a choice), so the dialog is read again whenever it is
    # shown and whenever its layout is asked to settle — which a widget
    # added to one of its layouts causes.
    # ⚠ NOT every late widget does: one put into a shown table's cell
    # (setCellWidget) or under a scroll area raises no LayoutRequest at the
    # dialog (review, 2026-12-07). Code that adds such a widget calls
    # ``guard(self)`` again after it — the Cable Designer's two tables and
    # Solver Setup's rows do.
    # ⚠ WHY not the application's focusChanged signal, which would need no
    # re-reading at all (tried 2026-12-07, twice — one connection per
    # dialog, then one for the process to a plain function): FreeCAD 1.1.4
    # (PySide 6.8.3) then SEGFAULTED in the GUI check, 4 runs of 4 on Linux
    # and on macOS, under QTimerInfoList::activateTimers a few dialogs after
    # one had been destroyed; 26.3, 0.21.2 and Windows ran clean. The cause
    # was not pinned down (the signal hands Python the widget LOSING the
    # focus, which can be one in its destructor). This form touches only the
    # dialog's own children and ran clean on all seven legs.
    # (Cost of a re-read, measured 2026-12-07 under 0.21.2: 0.15 ms on the
    # Element Designer's 287 widgets, 0.32 ms on the Cable Designer's 522.)
    rescans = (QtCore.QEvent.Show, QtCore.QEvent.LayoutRequest)

    watched = [QtWidgets.QAbstractButton, QtWidgets.QComboBox,
               QtWidgets.QGroupBox]
    if sys.platform == "darwin":
        # Only there: everywhere else a table hands Return on by itself
        # (after its own "activated" signal, which stopping the key here
        # would silence).
        watched.append(QtWidgets.QAbstractItemView)

    def _opens_on_return(view):
        """True when the Mac's table would open its current cell for typing
        on Return — its edit key there — rather than swallow it."""
        index = view.currentIndex()
        return bool(index.isValid()
                    and (view.editTriggers()
                         & QtWidgets.QAbstractItemView.EditKeyPressed)
                    and (index.flags() & QtCore.Qt.ItemIsEditable)
                    and view.indexWidget(index) is None)

    watched = tuple(watched)

    class _EnterGoesToTheDialog(QtCore.QObject):
        def __init__(self, dialog):
            super().__init__(dialog)       # dies with the dialog
            self._dialog = dialog

        def watch(self):
            for kind in watched:
                for w in self._dialog.findChildren(kind):
                    # (installing a filter a second time only moves it to
                    # the front: no widget ends up with two)
                    w.installEventFilter(self)

        def eventFilter(self, obj, event):
            dialog = getattr(self, "_dialog", None)
            if dialog is None:
                # The dialog is being torn down: its children's last events
                # still come through here after PySide has emptied this
                # object — measured on macOS, 2026-12-07, as "no attribute
                # '_dialog'" raised into whatever closed the Element
                # Designer. Nothing is left to guard.
                return False
            kind = event.type()
            if obj is dialog:
                if kind in rescans:
                    self.watch()
                return False
            if kind in keys and event.key() in enters:
                if obj.window() is not dialog:
                    # A drop-down's open list is a window of its own, found
                    # under the dialog all the same: there Enter picks.
                    return False
                if isinstance(obj, QtWidgets.QPushButton) and (
                        obj.isDefault() or obj.autoDefault()):
                    return False            # Enter is this button's to take
                if isinstance(obj, QtWidgets.QComboBox) and obj.isEditable():
                    return False            # ...or this box's line of text
                if isinstance(obj, QtWidgets.QAbstractItemView) and (
                        obj.state() == QtWidgets.QAbstractItemView.EditingState
                        or _opens_on_return(obj)):
                    return False            # ...or a cell's, opening or ending
                # Stopped here AND left ignored: Qt then offers the key to
                # the parents in turn, the dialog last, which presses its
                # default — the path a not-auto-default button's own
                # handler takes where the theme does not claim Return.
                event.ignore()
                return True
            return False

    _FILTER_CLASS = _EnterGoesToTheDialog
    return _FILTER_CLASS


def guard(dialog):
    """Hand Return / Enter on to ``dialog`` from every button that is neither
    its default nor auto-default, and from the other places the module
    docstring lists. Call it as the dialog is built — before its widgets
    exist is fine, they are picked up as the dialog is shown and laid out.
    Call it AGAIN after putting a widget into a shown table's cell or under
    a scroll area: that reaches the dialog as no event (see ``rescans``),
    and a second call reads the dialog's widgets again at once."""
    flt = getattr(dialog, "_emstudio_enter_guard", None)
    if flt is None:
        flt = _filter_class()(dialog)
        # A Python reference too: PySide may otherwise drop the wrapper and
        # with it the filter's Python half.
        dialog._emstudio_enter_guard = flt
        dialog.installEventFilter(flt)
    flt.watch()
    return flt
