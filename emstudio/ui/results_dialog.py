# SPDX-License-Identifier: LGPL-2.1-or-later
"""Sweep-results dialog: S11 / VSWR / impedance plots + Touchstone export.

Matplotlib embedded in a Qt dialog via the Agg-Qt canvas that ships with FreeCAD's
bundled matplotlib. Only imported from GUI code paths.
"""

from __future__ import annotations

import os
import time

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    # ``PySide`` is FreeCAD's own wrapper module; outside FreeCAD the same
    # names come from PySide6. Inside FreeCAD the try always succeeds (0.21's
    # wrapper over PySide2, 1.x's over PySide6), so nothing there changes.
    from PySide6 import QtCore, QtGui, QtWidgets

import matplotlib

matplotlib.use("QtAgg", force=False)
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas  # noqa: E402
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.patches import Circle  # noqa: E402  (Smith-chart grid)

import numpy as np  # noqa: E402

from emstudio.post.farfield import DRAW_STEP_DEG  # noqa: E402
from emstudio.ui import enter_keys
from emstudio.post.farfield import (  # noqa: E402
    AXIAL_RATIO_CAP_DB, pattern_quantity, polar_spokes)

#: Top of the familiar linear VSWR view. A curve that fits under this is drawn
#: exactly as it always was; one that does not gets a log axis instead of being
#: silently clipped off the top of the axes.
#:
#: That silent clip was a real defect, found on a real model: a 300 mm helix
#: swept 10-100 MHz has a minimum VSWR of 411, so every one of its 51 points sat
#: ~40x above the ceiling and the tab drew an empty grid. The data was present
#: and correct the whole time and the plot said "no data".
VSWR_VIEW_TOP = 10.0

#: The usual acceptance line. Drawn only when it is inside the view — a 2:1
#: marker three decades below the data teaches nothing.
VSWR_ACCEPT = 2.0

#: How many of a run's WARNINGs — and, separately, of its NOTEs — the dialog
#: lists before it says "… and N more". One FullSMatrix openEMS run can carry a
#: truncation warning PER EXCITATION plus the model's own notes, and every line
#: is two or three wrapped lines long; uncapped, a messy model would push the
#: plots the warnings qualify off a 600 px dialog. Four covers a 4-port
#: FullSMatrix truncation in full. The rest are in the label's tooltip and in
#: the solver log in FreeCAD's Report view, where every one was printed.
RUN_NOTES_SHOWN = 4

#: The tags the openEMS runner and deck writer put at the front of every line
#: they emit. In the Report view the tag is what makes a line findable among
#: everything else printed there; in this dialog the ⚠ / "Note:" lead-in
#: already says which it is, so the tag is dropped rather than shown twice.
_RUN_NOTE_TAGS = ("EMStudio: WARNING - ", "EMStudio: NOTE - ")


def _run_note_lines(value):
    """A result.meta ``"warnings"`` / ``"notes"`` entry as distinct strings.

    The runner's contract is a list of strings (a list because a FullSMatrix
    run appends one per excitation). Anything else is tolerated rather than
    trusted — a lone string is one line, not a list of characters, and a
    non-list is one item — because this runs inside the results dialog's
    constructor, and an exception there loses the WHOLE result, plots and all,
    to save one line of text. Exact repeats are dropped: every excitation deck
    of a FullSMatrix run carries the same model notes.
    """
    if not value:
        return []
    items = value if isinstance(value, (list, tuple)) else [value]
    out = []
    for item in items:
        text = str(item).strip()
        for tag in _RUN_NOTE_TAGS:
            if text.startswith(tag):
                text = text[len(tag):]
                break
        if text and text not in out:
            out.append(text)
    return out


#: Results > Loads table columns. Units in the HEADER, because NEC's phasors
#: are peak and a part's current rating is RMS: a column that said only "A"
#: would be read either way.
_LOADS_COLUMNS = ("Load", "Z (Ω)", "Current (A rms)", "Voltage (V pk)",
                  "Power (W)", "Share of delivered", "Highest share",
                  "Element stress")

#: Height the results dialog adds ABOVE the Loads tab's floors when it opens
#: with a Loads tab, so the plot opens at ~300 px rather than at its 180 px
#: floor. See ``_grow_for_loads`` for why the dialog must grow at all.
_LOADS_HEADROOM_PX = 120

#: Where the Loads tab's "Delivered power" box is remembered: a USER
#: preference (AJ's option 2a, 2026-10-20) — never a document property, so
#: no saved .FCStd changes because someone looked at 100 W.
_LOADS_PREF_GROUP = "User parameter:BaseApp/Preferences/Mod/EMStudio"
_LOADS_PREF_KEY = "LoadsDeliveredPowerW"


def _loads_power_pref(value=None):
    """Read (or, given ``value``, write) the remembered delivered power in
    watts; 1 W when there is none or FreeCAD's parameters are out of reach.
    A non-positive or non-finite stored value is ignored, not trusted."""
    try:
        import FreeCAD

        grp = FreeCAD.ParamGet(_LOADS_PREF_GROUP)
        if value is not None:
            grp.SetFloat(_LOADS_PREF_KEY, float(value))
            return float(value)
        v = float(grp.GetFloat(_LOADS_PREF_KEY, 1.0))
        return v if np.isfinite(v) and v > 0.0 else 1.0
    except Exception:                                        # noqa: BLE001
        return 1.0 if value is None else float(value)


def _highest_share(lp, o):
    """(share, frequency) of load ``o``'s highest share over every frequency
    the run-time check passed, or None."""
    ok = lp["check"]["ok_per_freq"]
    best = None
    for k, s in enumerate(o["share"]):
        if ok[k] and np.isfinite(s) and (best is None or s > best[0]):
            best = (float(s), float(lp["freq_hz"][k]))
    return best


def _stress_text(o, k, kiv):
    """The element-stress cell: the voltage across each element of a series
    (or fixed) load, V peak; the current in each branch of a parallel one,
    A rms. An ABSENT element (NEC-2: 0 = absent) is "—", never 0 or a
    division by zero."""
    from emstudio.post import load_power as lpm

    def val(vals):
        return "—" if vals is None else lpm.fmt(vals[k] * kiv)

    st = o.get("stress") or {}
    if "parallel" in st:
        d = st["parallel"]
        return "I_R {0}, I_L {1}, I_C {2} A rms".format(
            val(d.get("i_r")), val(d.get("i_l")), val(d.get("i_c")))
    d = st.get("series") or {}
    if o.get("load_type") == "fixed":
        x = d.get("v_l") if d.get("v_l") is not None else d.get("v_c")
        return "V_R {0}, V_X {1} V pk".format(val(d.get("v_r")), val(x))
    return "V_R {0}, V_L {1}, V_C {2} V pk".format(
        val(d.get("v_r")), val(d.get("v_l")), val(d.get("v_c")))


def _budget_text(lp, k, power, kp):
    """'delivered = loads + wire loss + network loss + remainder' at sweep
    point k, per ``power`` W (``kp`` is kept for the callers; the scale is
    worked out in ``budget_parts``). The terms come from
    :func:`emstudio.post.load_power.budget_parts`, GUI-free so the FAST gate
    holds them against NEC-2's own figures: the remainder is the SOLVER's
    own figure where the read-out carries one (NEC-2's RADIATED POWER) — not
    delivered minus the loads, which on a low-efficiency antenna was mostly
    rounding noise (review 2026-10-25) — labelled as the solver can know it
    ("radiated", or "radiated + absorbed by the ground" over a finite
    ground, where NEC-2 cannot tell them apart). The wire term appears only
    when some wire has a finite conductivity, and says "below resolution"
    under the print noise; so does a remainder NEC-2 printed below zero by
    less than the refusal margin."""
    from emstudio.post import load_power as lpm

    bp = lpm.budget_parts(lp, k, power)
    parts = ["loads {0} W ({1})".format(lpm.fmt(bp["loads_w"]),
                                        lpm.pct(bp["loads_w"] / power))]
    if bp["wire_w"] is not None:
        parts.append("wire loss below resolution" if bp["wire_below"] else
                     "wire loss {0} W ({1})".format(
                         lpm.fmt(bp["wire_w"]),
                         lpm.pct(bp["wire_w"] / power)))
    if bp["network_w"] is not None:
        parts.append("network (line) loss {0} W ({1})".format(
            lpm.fmt(bp["network_w"]), lpm.pct(bp["network_w"] / power)))
    rem = bp["remainder_w"]
    parts.append("{0} below resolution".format(bp["remainder_label"])
                 if bp["remainder_below"] else
                 "{0} {1} W ({2})".format(bp["remainder_label"], lpm.fmt(rem),
                                          lpm.pct(rem / power)))
    text = "At {0:.6g} MHz, of {1:g} W delivered: {2}.".format(
        lp["freq_hz"][k] / 1e6, power, " + ".join(parts))
    checked = lp["check"].get("checked_per_freq")
    if checked is not None and not checked[k]:
        # Every load lossless: the sum check is 0 = 0 on perfect wires and
        # 0 <= STRUCTURE LOSS on Conductor ones — it compared nothing.
        text += (" (The run-time check had nothing to compare here: every "
                 "load is lossless.)")
    return text


#: Open non-modal results dialogs. WA_DeleteOnClose destroys the C++ side on
#: close, and with a None parent nothing else would keep the PYTHON wrapper
#: alive while shown — this list does. Entries remove themselves on destroy.
_open_results = []

#: Where "Show in 3D View" (and the magnetics dialog's "Show Fields in 3D",
#: which needs only ``clear``, ``show`` and ``fit``) draws when FreeCAD is NOT
#: in the process: a program
#: that shows these dialogs without FreeCAD may hand them its own 3-D view
#: here, as it hands ``run_gui.Console`` a ``sink`` for the log. None inside
#: FreeCAD — nothing there sets it, and the results go into FreeCAD's document
#: exactly as before. The dialog still WRITES every file (the same ``vtk_out``
#: calls, the same framing rule); the view only draws them. It answers:
#: ``framing()`` -> ``(centre_mm, extent_mm)``, measured as
#: ``vtk_out.geometry_extent_mm`` measures the analysis' geometry;
#: ``clear()``; ``show(path, label, transparency=0)`` -> a handle;
#: ``reload(handle, path, label)`` -> False once that overlay is gone;
#: ``scrub(farfields, index, on_change, retarget)`` — a frequency slider that
#: calls ``on_change(i)`` while this dialog lives and ``retarget(i)`` after;
#: ``follow(index)``; ``fit()``.
viewer = None


def _in_freecad():
    """True when FreeCAD is importable — always, inside FreeCAD."""
    try:
        import FreeCAD  # noqa: F401
    except ImportError:
        return False
    return True


def show_sweep_results(result, parent=None, analysis=None):
    """Show the sweep-results dialog NON-MODAL, deleted for real on close.

    Every caller used ``.exec()`` (application-modal) — which an adversarial
    review (2026-08-06) showed broke the scrubbing feature twice over: the
    modal dialog input-blocked the floating viewport scrubber (unusable
    until close), and ``close()`` on a parented dialog only HID it, so
    post-close scrubs drove a hidden dialog that lazily built matplotlib
    figures forever and the scrubber's dead-dialog detection could never
    fire. Non-modal + WA_DeleteOnClose fixes all of it at once — and lets
    the user rotate the 3-D view while the plots are up, which is the whole
    point of putting results in the viewport.
    """
    dlg = SweepResultsDialog(result, parent=parent, analysis=analysis)
    dlg.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
    _open_results.append(dlg)

    def _gone(*_a):
        try:
            _open_results.remove(dlg)
        except ValueError:
            pass

    dlg.destroyed.connect(_gone)
    dlg.show()
    return dlg


def _retarget_balloon(balloon, ctx, ff):
    """Rewrite a 3-D pattern balloon's VTU in place for a new far field.

    Returns False when the balloon is gone (deleted from the tree, or its
    document closed) — callers drop their reference. Shared by the dialog's
    live-follow and the floating viewport scrubber, so the two can never
    disagree about what an update does. Same path, same centre and radius:
    only the pattern changes, never the framing.
    """
    try:
        doc = balloon.Document
        if doc.getObject(balloon.Name) is None:
            return False
    except Exception:                          # noqa: BLE001 — deleted object
        return False
    if ff is None or not (ff.phi.size > 4 and ff.theta.size > 1):
        return True                            # nothing drawable; keep the ref
    from emstudio.post import vtk_out

    path, centre, extent = ctx
    try:
        p = vtk_out.write_pattern_vtu(
            ff, path,
            radius_mm=(vtk_out.auto_radius_mm(extent) if extent else 100.0),
            center_mm=centre,
                    step_deg=DRAW_STEP_DEG)
        balloon.read(p)
        balloon.Label = "Pattern balloon @ {0:.3f} GHz".format(ff.freq / 1e9)
        doc.recompute()
    except Exception as exc:                   # noqa: BLE001 — non-fatal
        import FreeCAD
        FreeCAD.Console.PrintWarning(
            "EMStudio: balloon update failed: {0}\n".format(exc))
    return True


def _viewer_balloon(handle, ctx, ff):
    """``_retarget_balloon`` for a balloon drawn in ``viewer``: the same
    rewrite (same path, centre and radius — only the pattern changes), then
    the view re-reads the file. False when the overlay is gone."""
    if viewer is None:
        return False
    if ff is None or not (ff.phi.size > 4 and ff.theta.size > 1):
        return True                            # nothing drawable; keep the ref
    from emstudio.post import vtk_out

    path, centre, extent = ctx
    try:
        p = vtk_out.write_pattern_vtu(
            ff, path,
            radius_mm=(vtk_out.auto_radius_mm(extent) if extent else 100.0),
            center_mm=centre,
                    step_deg=DRAW_STEP_DEG)
    except Exception as exc:                   # noqa: BLE001 — non-fatal
        from emstudio.ui import run_gui
        run_gui.Console.PrintWarning(
            "EMStudio: balloon update failed: {0}\n".format(exc))
        return True
    return viewer.reload(handle, p, "Pattern balloon @ {0:.3f} GHz".format(ff.freq / 1e9))


def _viewer_currents(handle, path, cur):
    """The wire-currents overlay in ``viewer`` re-pointed at ``cur``."""
    if viewer is None:
        return False
    from emstudio.post import vtk_out

    return viewer.reload(handle, vtk_out.write_currents_vtu(cur, path),
                         "Wire currents @ {0:.3f} GHz".format(float(cur.get("freq", 0.0)) / 1e9))


def _viewer_retarget(balloon, ctx, farfields, currents_ctx):
    """What the view's slider does once the dialog has closed: what
    ``BalloonScrubber`` does solo — the balloon, and the wire colours when
    there are per-frequency currents. Holds no reference to the dialog."""
    ffs = list(farfields)

    def retarget(idx):
        ff = ffs[idx]
        _viewer_balloon(balloon, ctx, ff)
        if currents_ctx:
            alls, obj, path = currents_ctx
            _viewer_currents(obj, path, min(alls, key=lambda c: abs(c["freq"] - ff.freq)))
    return retarget


def _screen_geometry_for(widget, point):
    """Available geometry of the screen a reference widget is really on.

    ``QWidget.screen()`` is the direct answer (Qt 5.14+) and is preferred
    because it follows the widget's own window, straddling or not.
    ``screenAt`` covers a widget with no window handle yet, and the primary
    screen is the last resort. What this must never do is ASSUME the primary
    screen — see ``_clamp_into``.
    """
    screen = None
    getter = getattr(widget, "screen", None)
    if getter is not None:
        try:
            screen = getter()
        except Exception:                      # noqa: BLE001 — older binding
            screen = None
    if screen is None:
        screen = QtGui.QGuiApplication.screenAt(point)
    if screen is None:
        screen = QtGui.QGuiApplication.primaryScreen()
    return screen.availableGeometry()


def _clamp_into(geo, x, y, w, h):
    """Keep a w x h rect at (x, y) wholly inside the screen rect ``geo``.

    The bound is the SCREEN's own, never ``(0, 0)``. This ended in
    ``move(max(x, 0), max(y, 0))``, which reads like a safety net and is one
    only on a single-monitor desktop: a Windows monitor placed LEFT of or
    ABOVE the primary has NEGATIVE global coordinates, so with FreeCAD's 3-D
    view on such a screen the clamp threw the scrubber onto the PRIMARY
    monitor — a different screen from the viewport it drives. AJ reported it
    missing on 2026-08-13; it was not missing, it was on the other screen.
    There was no containment against the far edges either, so a view near a
    screen's bottom-right could push it off just as invisibly.

    A rect too large for the screen in either axis pins to that screen's
    top-left rather than shoving its opposite edge out of reach.
    """
    x = min(max(x, geo.x()), geo.x() + max(0, geo.width() - w))
    y = min(max(y, geo.y()), geo.y() + max(0, geo.height() - h))
    return x, y


class BalloonScrubber(QtWidgets.QWidget):
    """Floating frequency slider that lives over the 3-D viewport.

    "Show in 3D View" spawns it beside the balloon it controls (AJ,
    2026-08-06: scrub the frequencies and watch the balloon change without
    the results dialog in the way). It OWNS its data — the far-field list,
    the balloon object and the write context — so it keeps working after
    the results dialog closes; while the dialog lives, ``on_change`` routes
    every scrub through the dialog's shared selection, so the 2-D tabs and
    the sweep-plot cursors move with it. One scrubber at a time: a new
    "Show in 3D View" replaces the old one (a stack of orphaned sliders,
    each bound to a dead balloon, is worse than none).
    """

    _instance = None

    @classmethod
    def show_for(cls, farfields, index, balloon, ctx, on_change=None,
                 currents_ctx=None):
        old, cls._instance = cls._instance, None
        if old is not None:
            try:
                old.close()
            except RuntimeError:
                pass                           # Qt C++ side already deleted
        sc = cls(farfields, index, balloon, ctx, on_change,
                 currents_ctx=currents_ctx)
        cls._instance = sc
        sc.show()
        return sc

    def __init__(self, farfields, index, balloon, ctx, on_change=None,
                 currents_ctx=None):
        import FreeCADGui
        mw = FreeCADGui.getMainWindow()
        super().__init__(mw, QtCore.Qt.Tool)
        self.setWindowTitle("EMStudio — pattern frequency")
        self._ffs = list(farfields)
        self._balloon = balloon
        self._ctx = ctx
        # (currents_all, overlay object, vtu path) — so the wire colours keep
        # scrubbing after the dialog closes, not just the balloon. Optional:
        # a run with no currents overlay scrubs the balloon alone as before.
        self._currents_ctx = currents_ctx
        self.on_change = on_change

        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(10, 6, 10, 6)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, self)
        self.slider.setRange(0, len(self._ffs) - 1)
        self.slider.setValue(index)
        self.slider.setTracking(True)
        self.slider.setMinimumWidth(280)
        row.addWidget(self.slider, 1)
        self.label = QtWidgets.QLabel(self)
        self.label.setMinimumWidth(90)
        row.addWidget(self.label)

        # Same coalescing the dialog uses: label instantly, balloon ~16 fps
        # with the trailing edge guaranteed.
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._apply)
        self.slider.valueChanged.connect(self._on_value)

        self._set_label(index)
        self._position_over_view(mw)

    # -- wiring ---------------------------------------------------------------
    def balloon_is(self, obj):
        return obj is not None and obj is self._balloon

    def set_index_silent(self, idx):
        """Follow an external selection without echoing it back."""
        if self.slider.value() != idx:
            self.slider.blockSignals(True)
            self.slider.setValue(idx)
            self.slider.blockSignals(False)
        self._set_label(idx)

    def _set_label(self, idx):
        self.label.setText("{0:.4g} MHz".format(self._ffs[idx].freq / 1e6))

    def _on_value(self, idx):
        self._set_label(idx)
        self._timer.start()

    def _apply(self):
        idx = self.slider.value()
        if self.on_change is not None:
            # The dialog drives everything (tabs, cursors, balloon) while it
            # lives; when it has been closed the bound method's C++ side is
            # gone and raises — drop the hook and scrub the balloon solo.
            try:
                self.on_change(idx)
                return
            except RuntimeError:
                self.on_change = None
        if not _retarget_balloon(self._balloon, self._ctx, self._ffs[idx]):
            self.close()
            return
        self._retarget_currents(self._ffs[idx].freq)

    def _retarget_currents(self, freq_hz):
        """Solo-scrub the wire-currents overlay (dialog-closed path)."""
        if not self._currents_ctx:
            return
        alls, obj, path = self._currents_ctx
        try:
            doc = obj.Document
            if doc.getObject(obj.Name) is None:
                self._currents_ctx = None      # user deleted it; let it rest
                return
            from emstudio.post import vtk_out

            cur = min(alls, key=lambda c: abs(c["freq"] - freq_hz))
            obj.read(vtk_out.write_currents_vtu(cur, path))
            obj.Label = "Wire currents @ {0:.3f} GHz".format(
                float(cur.get("freq", 0.0)) / 1e9)
            doc.recompute()
        except Exception:                      # noqa: BLE001 — deleted/closed
            self._currents_ctx = None

    def closeEvent(self, event):
        if BalloonScrubber._instance is self:
            BalloonScrubber._instance = None
        super().closeEvent(event)

    def _position_over_view(self, mw):
        """Bottom-centre of the active 3-D view; centre of the window else.

        Positioning is cosmetic, so every step is allowed to fail — a
        scrubber that appears at a default spot beats one that crashed
        trying to be pretty. It is a normal Tool window: the user can drag
        it wherever they like afterwards.

        Contained by the geometry of the screen the reference widget is on,
        NOT by (0, 0) — see ``_clamp_into``, and the multi-monitor bug it
        records.
        """
        try:
            mdi = mw.findChild(QtWidgets.QMdiArea)
            sub = mdi.activeSubWindow() if mdi is not None else None
            ref = sub if sub is not None else mw
            top_left = ref.mapToGlobal(QtCore.QPoint(0, 0))
            self.adjustSize()
            x = top_left.x() + (ref.width() - self.width()) // 2
            y = top_left.y() + ref.height() - self.height() - 48
            geo = _screen_geometry_for(ref, top_left)
            tx, ty = _clamp_into(geo, x, y, self.width(), self.height())
            # The window system may ADJUST a shown tool window's first
            # placement — measured: the first move() of this widget onto a
            # negative-coordinate screen landed at (0, 0), the primary
            # monitor, while an identical second call stuck. The adjustment
            # arrives through the event loop (pos() keeps reporting the
            # REQUESTED point until it does), so neither a synchronous check
            # nor a zero-delay timer reliably sees it. ``moveEvent`` does:
            # record the intent, and let the event handler re-assert ONCE if
            # the realised position differs. Cleared on success so a user
            # drag is never fought — they may park it wherever they like.
            self._intended_pos = QtCore.QPoint(tx, ty)
            self._reasserted = False
            # Watch WINDOW, not a single event: measured, the platform first
            # delivers a moveEvent AT the requested point and only then the
            # adjustment that yanks the window to the primary monitor —
            # disarming on the success event therefore disarms one event too
            # early. Half a second outlives any placement churn while being
            # far shorter than a human reaching for the title bar.
            self._intended_until = time.monotonic() + 0.5
            self.move(tx, ty)
        except Exception:                      # noqa: BLE001 — cosmetic only
            pass

    def moveEvent(self, event):
        want = getattr(self, "_intended_pos", None)
        if want is not None:
            if time.monotonic() > getattr(self, "_intended_until", 0):
                self._intended_pos = None      # window over: drags are the
            elif self.pos() == want:           # user's business from here on
                pass                           # placed — stay armed; the
            elif not getattr(self, "_reasserted", False):   # yank may follow
                # Synchronously, not via a timer: the adjustment arrives
                # inside one event-loop pass, and a deferred retry would
                # still read as misplaced to anything checking right after
                # it. Guarded to ONE nested call — a platform that refuses
                # twice has a reason, and is let be.
                self._reasserted = True
                self.move(want)
            else:
                self._intended_pos = None      # refused twice: let it be
        super(BalloonScrubber, self).moveEvent(event)


class SweepResultsDialog(QtWidgets.QDialog):
    """Tabbed plots for a one-port SweepResult."""

    def __init__(self, result, parent=None, analysis=None):
        super().__init__(parent)
        enter_keys.guard(self)      # Enter never presses a merely focused button
        self.result = result
        # WHERE the result came from, as two NAMES (never the object: this
        # window outlives documents). A result records only its analysis'
        # LABEL, and runners work from a copy, so without this the model
        # outline was looked up by label in whichever document was ACTIVE
        # when the 3-D tab was first drawn: a second open model with an
        # analysis of the same label lent its outline to the wrong pattern.
        self._origin = None
        try:
            if analysis is not None:
                # ...and the document's own id where FreeCAD has one: a NAME
                # is reused ("Unnamed" closed, a new "Unnamed" made from the
                # same template has an analysis of the same name too), and
                # the old window's balloon then landed on the new model (the
                # one review round).
                self._origin = (str(analysis.Document.Name), str(analysis.Name),
                                str(getattr(analysis.Document, "Uid", "") or ""))
        except Exception:                                    # noqa: BLE001
            self._origin = None
        backend = result.meta.get("backend", "solver")
        self.setWindowTitle("EMStudio Results — {0}".format(backend))
        self.resize(820, 600)

        layout = QtWidgets.QVBoxLayout(self)
        tabs = QtWidgets.QTabWidget(self)
        layout.addWidget(tabs)

        # The scrub state is decided BEFORE any plot is built: the sweep
        # plots (S11 / VSWR / impedance) each register a frequency CURSOR —
        # a vertical line with intersection markers and a live readout —
        # that follows the same shared selection the pattern tabs and the
        # 3-D balloon use, so sliding through the band moves everything at
        # once (AJ, 2026-08-06). Since v1.14.0 the cursor is also grabbable:
        # a click or drag on any of those plots drives the same selection
        # (``_wire_cursor_mouse``).
        farfield = getattr(result, "farfield", None)
        self._freq_cursors = []
        if farfield is not None:
            # A sweep can carry a pattern PER FREQUENCY (the solver's
            # PatternFrequencies). Wrap each pattern tab in a picker so the
            # user can scroll the band; with a single pattern the picker is
            # not built at all and the tab is exactly what it always was.
            self._farfields = list(getattr(result, "farfields", None)
                                   or [farfield])
            self._farfields.sort(key=lambda ff: ff.freq)
            # ONE selection shared by every pattern view and by "Show in 3D
            # View". Two tabs each owning their own combo would let the 2-D cut,
            # the balloon and the FreeCAD overlay disagree about which frequency
            # is on screen, and nothing on any of them says which is which.
            self._ff_index = min(
                range(len(self._farfields)),
                key=lambda i: abs(self._farfields[i].freq - farfield.freq))
            self._pattern_views = []

        tabs.addTab(self._plot_s11(), "S-Parameters")
        tabs.addTab(self._plot_vswr(), "VSWR")
        tabs.addTab(self._plot_z(), "Impedance")
        tabs.addTab(self._plot_smith(), "Smith")
        if farfield is not None:
            tabs.addTab(self._pattern_tab(self._plot_pattern), "Pattern")
            if farfield.phi.size > 4:  # full-sphere data -> 3-D balloon
                tabs.addTab(self._pattern_tab(self._plot_pattern3d),
                            "Pattern 3D")
            if any(getattr(ff, "has_polarization", False)
                   for ff in self._farfields):
                tabs.addTab(self._pattern_tab(self._plot_polarization),
                            "Polarisation")
                # Dish Feed: the same field components, read as a feed for a
                # parabolic dish. Offered wherever Polarisation is (it needs
                # exactly the same data), because whether an antenna is "a
                # feed" is the user's intent and nothing in a pattern says so.
                tabs.addTab(self._pattern_tab(self._plot_dishfeed),
                            "Dish Feed")
            if len(self._farfields) >= 2:
                # Land every cursor on the starting selection so the plots
                # open already annotated, not waiting for a first drag.
                self._fire_freq_cursors()
        currents = getattr(result, "currents", None)
        if currents is not None:
            tabs.addTab(self._currents_tab(currents), "Currents")
        # Results > Loads (v1.15.0): ONLY when the run carries a per-load
        # read-out — a NEC-2 run with lumped loads. Every other result's tab
        # list is exactly what it was (gui_smoke freezes it).
        self._loads_view = None
        load_power = getattr(result, "load_power", None)
        if load_power and load_power.get("loads"):
            tabs.addTab(self._loads_tab(load_power), "Loads")
        nearfield = getattr(result, "nearfield", None)
        if nearfield is not None:
            tabs.addTab(self._plot_nearfield(nearfield), "Near Field")

        # summary + export row
        f_min, s11_min = result.min_s11()
        text = "Best match: {0:.2f} dB at {1:.3f} MHz    |    VSWR min: {2:.2f}".format(
            s11_min, f_min / 1e6, float(result.vswr().min())
        )
        # Say it in words as well as on the axes. A user who reads "VSWR min
        # 411" understands an empty-looking 1..10 plot; one who does not read
        # the number concludes the run produced nothing.
        if float(result.vswr().min()) >= VSWR_VIEW_TOP:
            text += "  —  never matched in this band (VSWR tab is on a log scale)"
        summary = QtWidgets.QLabel(text)
        summary.setWordWrap(True)
        layout.addWidget(summary)

        # NEC2 has a validity limit its own output never mentions. If the deck
        # is under it, say so HERE — beside the numbers it qualifies — rather
        # than leaving the user to know that NEC has such a limit at all.
        thin = result.meta.get("thin_wire")
        if thin and not thin.get("ok", True):
            warn = QtWidgets.QLabel(
                "⚠ Thin-wire check: shortest segment is {0:.2g} wire radii "
                "(NEC-2's kernel is derived for ≳ {1:.0f}). The impedance "
                "above is outside the kernel's stated range — treat it as "
                "indicative and re-check with a thinner conductor or a coarser "
                "wire path.".format(thin["ratio"], thin["limit"]))
            warn.setWordWrap(True)
            warn.setStyleSheet("color: #b06000;")
            layout.addWidget(warn)

        # The solver's own WARNINGs and NOTEs about THIS run — openEMS puts
        # them in meta["warnings"] / meta["notes"]: a run stopped at
        # MaxTimesteps before EndCriteriaDB, an STL part with defects, a part
        # local refinement had to leave coarse. Left to FreeCAD's Report view
        # they scroll away under the solver's own log (and a user may never
        # open it), while the plots they qualify look as trustworthy as any
        # other. Shown HERE, beside the numbers, like the thin-wire warning.
        self._add_run_notes(layout, result)

        # The one place a matching network is unambiguously the next question:
        # the sweep just said this element is NOT matched. legal.PRO_TEASER_*
        # was written for exactly this moment ("shown WHERE THE NEED APPEARS
        # rather than as a nag") and had never been displayed anywhere.
        #
        # Deliberately: one quiet line, no colour, no button, no popup, and
        # ONLY when the run itself makes the point — a matched result never
        # sees it. In the Pro build it never appears at all, because the
        # feature is already installed.
        self._maybe_pro_hint(layout, result)

        buttons = QtWidgets.QHBoxLayout()
        export_btn = QtWidgets.QPushButton(
            "Export Touchstone (.s%dp)…" % self.result.max_complete_ports())
        export_btn.clicked.connect(self._export_touchstone)
        report_btn = QtWidgets.QPushButton("Save PDF Report…")
        report_btn.setToolTip("A build-house-ready document: summary, S11/Zin, "
                              "radiation pattern, and BOM.")
        report_btn.clicked.connect(self._save_report)
        if _in_freecad() or viewer is not None:
            # It adds the results to FreeCAD's document and 3-D view; with
            # no FreeCAD in the process there is nowhere to add them unless
            # a 3-D view was handed over (``viewer``), so without one the
            # button is not offered (Export and the PDF report need no
            # FreeCAD and stay).
            show3d_btn = QtWidgets.QPushButton("Show in 3D View")
            show3d_btn.setToolTip(
                "Add the results to FreeCAD's 3D viewport alongside your geometry:\n"
                "gain balloon (full-sphere pattern), current-colored wires, and the\n"
                "near-field plane — rotate/zoom/pan/tilt with normal navigation."
                if _in_freecad() else
                "Add the results to the 3D view alongside your geometry:\n"
                "gain balloon (full-sphere pattern), current-colored wires, and the\n"
                "near-field plane."
            )
            show3d_btn.clicked.connect(self._show_in_3d)
            buttons.addWidget(show3d_btn)
        close_btn = QtWidgets.QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(export_btn)
        buttons.addWidget(report_btn)
        buttons.addStretch(1)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)
        if self._loads_view is not None:
            # LAST, once the run notes and the buttons are in the layout:
            # the height the Loads tab needs depends on them too.
            self._grow_for_loads(parent)
        # ⚠ Enter presses NO button here (found 11-21). With no default set,
        # Qt made the first auto-default push button the default as the
        # dialog was shown — Show in 3D View — so Enter in the frequency
        # picker, or anywhere, added ANOTHER set of result overlays to the
        # document each time (only the newest follows the picker); on a run
        # with lumped loads it was the Loads tab's Export CSV… (a save box).
        # Everything here follows the picker live, so Enter has nothing to
        # do; a button holding the focus answers Space. Every push button —
        # the Loads tab's too — so none can take the role; one made after
        # this line must set this itself.
        for b in self.findChildren(QtWidgets.QPushButton):
            b.setAutoDefault(False)

    def _add_run_notes(self, layout, result):
        """One label for the run's WARNINGs, one for its NOTEs; none if empty.

        Warnings take the thin-wire warning's look (⚠, the same amber), because
        they say the numbers above may be WRONG. Notes are plain: they say what
        a number is worth or what was left out, not that it is broken. A result
        with neither — every NEC2 sweep without a lumped load (a load adds one
        note saying where it landed) or a wire end drawn onto another wire (a
        junction note), every Elmer and Palace sweep, and most openEMS runs —
        gets no label and no blank line, so its dialog is
        exactly what it was. Plain-text format on purpose: a message quoting a
        part label or an openEMS line may contain '<', which rich text would
        swallow as a tag.
        """
        meta = getattr(result, "meta", None) or {}
        for key, lead, style, name in (
                ("warnings", "⚠ ", "color: #b06000;", "runWarnings"),
                ("notes", "Note: ", "", "runNotes")):
            items = _run_note_lines(meta.get(key))
            if not items:
                continue
            shown = items[:RUN_NOTES_SHOWN]
            text = "\n".join(lead + t for t in shown)
            label = QtWidgets.QLabel()
            label.setObjectName(name)          # what gui_smoke finds it by
            label.setTextFormat(QtCore.Qt.PlainText)
            if len(items) > len(shown):
                from emstudio import legal as _legal

                text += ("\n… and {0} more — hover here for all of them, or "
                         "see the solver log in {1}".format(
                             len(items) - len(shown),
                             "FreeCAD's Report view" if _legal.in_freecad()
                             else "the Report panel"))
                # Qt guesses a tooltip's format from an HTML tag in its FIRST
                # line; solver messages carry none, so it shows as written.
                label.setToolTip("\n\n".join(lead + t for t in items))
            label.setText(text)
            label.setWordWrap(True)
            if style:
                label.setStyleSheet(style)
            layout.addWidget(label)

    # -- tabs -----------------------------------------------------------------
    def _canvas(self):
        """(figure, tab_widget) — every tab gets the matplotlib navigation toolbar
        (pan/zoom/save; 3-D axes additionally rotate with left-drag, zoom with
        right-drag/scroll)."""
        fig = Figure(figsize=(7, 5), tight_layout=True)
        canvas = FigureCanvas(fig)
        holder = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(holder)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(NavigationToolbar2QT(canvas, holder))
        lay.addWidget(canvas)
        holder._canvas = canvas  # keep a ref
        return fig, holder

    def _add_freq_cursor(self, ax, holder, series, unit):
        """A frequency cursor on a sweep plot: vline + markers + readout.

        ``series`` is ``[(label, y_array), ...]`` on ``self.result.freq``.
        Values at the selected frequency come from ``np.interp`` — pattern
        frequencies USUALLY land on sweep samples (the recommended step is
        built to), but a hand-typed step need not, and a cursor that snaps
        to the wrong sample would disagree with the pattern tab's title.
        Invisible until the first fire, so single-pattern results keep
        their plots exactly as they were.
        """
        f = self.result.freq
        vline = ax.axvline(float(f[0]) / 1e6, color="#c8553d",
                           linewidth=1.2, alpha=0.0)
        dots = [ax.plot([], [], "o", markersize=6, color="#c8553d",
                        zorder=5)[0] for _ in series]
        note = ax.annotate("", xy=(0.02, 0.02), xycoords="axes fraction",
                           va="bottom", fontsize=8, color="#c8553d",
                           bbox={"boxstyle": "round,pad=0.25",
                                 "fc": "#ffffff", "ec": "#c8553d",
                                 "alpha": 0.85})
        canvas = holder._canvas

        def update(freq_hz):
            x = freq_hz / 1e6
            # A pattern band is allowed to EXCEED the sweep (resolve_band
            # never clamps an override), and np.interp would then silently
            # report the band-edge sweep value under the wrong frequency —
            # a confident wrong number on three plots at once (adversarial
            # review, 2026-08-06). Outside the sweep (or on a single-point
            # sweep, where interpolation is fiction) the cursor SAYS SO
            # instead of guessing.
            in_band = (f.size > 1
                       and float(f[0]) <= freq_hz <= float(f[-1]))
            vline.set_xdata([x, x])
            vline.set_alpha(0.8 if in_band else 0.0)
            if not in_band:
                for dot in dots:
                    dot.set_data([], [])
                text = ("{0:.4g} MHz: outside the swept band — no "
                        "curve value here".format(x))
                note.set_text(text)
                canvas.draw_idle()
                return text
            vals = []
            for (label, y), dot in zip(series, dots):
                yv = float(np.interp(freq_hz, f, y))
                dot.set_data([x], [yv])
                vals.append("{0} {1:.4g}{2}".format(label, yv, unit))
            text = "{0:.4g} MHz:  {1}".format(x, ",  ".join(vals))
            note.set_text(text)
            canvas.draw_idle()
            return text

        self._freq_cursors.append(update)
        # ...and the cursor can be GRABBED: a click or a drag on this plot
        # moves the shared selection (v1.14.0). Wired per plot, here, so a
        # sweep plot cannot grow a cursor without also growing the handlers.
        self._wire_cursor_mouse(ax, canvas)

    def _wire_cursor_mouse(self, ax, canvas):
        """Click or drag on a sweep plot to move the shared frequency selection.

        Until v1.14.0 the cursor was DISPLAY-ONLY on every platform: it
        followed the pattern-tab sliders and combos and the viewport
        scrubber, and the plot it is drawn on ignored the mouse. A FreeCAD-
        forum user (2026-10, macOS) tried clicking and dragging all over the
        S-Parameters plot, found the red line would not move, and reported it
        as a Mac bug. It was never wired, on any OS; the follow path itself
        worked (measured on Linux and macOS at device-pixel ratio 1 and 2, and
        on Windows). A red line drawn ON a plot reads as something to grab.

        * It SNAPS to the nearest SOLVED pattern frequency — the scope AJ
          approved for v1.14.0 (2026-10-17); a free cursor was not asked for.
          The selection is an index into ``self._farfields``, and the cursor,
          the pattern tabs, the Currents tab and the 3-D balloon must all
          name ONE frequency — a free cursor would let the plots say 312 MHz
          while the balloon shows 300.
        * Everything moves through ``_select_frequency``, the same entry the
          sliders use, so the combos, sliders, balloon, currents overlay and
          viewport scrubber follow, and the expensive rebuilds stay coalesced
          (~16 fps). A second path here would be a second set of rules.
        * A press alone moves it. A trackpad tap-to-click delivers press and
          release with no motion between them; a cursor that only moved on a
          drag would ignore exactly the gesture a laptop user makes.
        * The toolbar wins. In Pan or Zoom mode a drag belongs to it, or one
          gesture would pan the axes AND retarget the balloon. ``mode`` is a
          str enum whose idle value is ``""`` (falsy), and ANY non-idle mode
          defers — testing for Pan alone would hijack every Zoom rectangle.
        * Coordinates are matplotlib's only: ``event.xdata``, or
          ``transData.inverted()`` applied to ``event.x``. Its Qt backend has
          already turned Qt's LOGICAL pixels into its PHYSICAL display pixels
          (``device_pixel_ratio``); mixing a raw Qt position with
          ``transData`` output is off by 2x on a Retina or 200 % screen and
          lands on the right answer at ratio 1, so it would pass any test
          run on an ordinary monitor (gui_smoke prints the ratio it ran at).
        * The handlers are CLOSURES on purpose. matplotlib's callback
          registry keeps a plain function alive as long as the canvas, but
          holds a bound method only WEAKLY — that would tie the handlers'
          life to the dialog's Python wrapper instead of to the plot they
          serve, and a dropped wrapper would disconnect them silently while
          the plot stayed on screen. Closures also keep each plot's drag
          state private, so three plots cannot share one half-finished drag.
        """
        drag = {"on": False}

        def scrubbable():
            # Single-pattern and pattern-less sweeps have nothing to scrub:
            # the cursor stays hidden (``_fire_freq_cursors`` never fires it)
            # and a click must stay a no-op. No ``_farfields`` at all is the
            # pattern-less case (e.g. an openEMS sweep without NF2FF) —
            # reading it there would raise inside a matplotlib callback, which
            # prints and carries on, so it would surface as a console
            # traceback per click, not a crash.
            ffs = getattr(self, "_farfields", None)
            return bool(ffs) and len(ffs) >= 2

        def toolbar_busy():
            tb = getattr(canvas, "toolbar", None)
            return tb is not None and bool(getattr(tb, "mode", ""))

        def x_of(event):
            # Physical display px -> data MHz. Used off the axes too (where
            # ``xdata`` is None), so a drag past an edge keeps tracking along
            # x and pins the cursor to that end of the band.
            return float(ax.transData.inverted().transform(
                (event.x, event.y))[0])

        def pick(x_mhz):
            if not np.isfinite(x_mhz):
                return                         # degenerate transform; ignore
            hz = x_mhz * 1e6
            ffs = self._farfields
            idx = min(range(len(ffs)), key=lambda i: abs(ffs[i].freq - hz))
            # Only on a CHANGE: a drag inside one snap cell emits a motion
            # per pixel, and each re-select would restart the coalescing
            # timer and redraw three canvases for nothing.
            if idx != self._ff_index:
                self._select_frequency(idx)

        def on_press(event):
            if (event.button != 1 or event.inaxes is not ax
                    or event.xdata is None or not scrubbable()
                    or toolbar_busy()):
                return
            drag["on"] = True
            pick(float(event.xdata))

        def on_motion(event):
            if not drag["on"]:
                return
            # A release that never arrived (focus stolen mid-drag, a modal
            # box popping up) must not turn plain HOVERING into scrubbing:
            # the canvas has mouse tracking on, so it sees every hover. Ask
            # whether the left button is still down. matplotlib >= 3.8 says
            # so on the motion event itself (``buttons``, a frozenset — the
            # Qt backend fills it; a backend that did not would read as
            # "nothing held" and end the drag, the safe direction). Older
            # builds have no ``buttons`` at all — FreeCAD 0.21.2's system
            # matplotlib 3.6.3, measured to scrub on hover without this — so
            # ask the Qt event behind it instead.
            held = getattr(event, "buttons", None)
            if held is None:
                gui = getattr(event, "guiEvent", None)
                if gui is not None:
                    held = ({1} if gui.buttons() & QtCore.Qt.LeftButton
                            else set())
            if held is not None and 1 not in held:
                drag["on"] = False
                return
            pick(x_of(event))

        def on_release(event):
            # Only the LEFT button's release ends a drag: a right or middle
            # click made mid-drag neither ends nor moves it.
            if event.button != 1:
                return
            if drag["on"]:
                # Land on where the button came UP. The last motion normally
                # already did, but a platform that coalesces motion events
                # may deliver the final position only with the release —
                # the same "trailing edge always lands" rule the slider's
                # coalescing keeps.
                pick(x_of(event))
            drag["on"] = False

        canvas.mpl_connect("button_press_event", on_press)
        canvas.mpl_connect("motion_notify_event", on_motion)
        canvas.mpl_connect("button_release_event", on_release)

    def _fire_freq_cursors(self):
        ffs = getattr(self, "_farfields", None)
        if not ffs or len(ffs) < 2:
            return
        freq = ffs[self._ff_index].freq
        for update in self._freq_cursors:
            update(freq)

    def _plot_s11(self):
        fig, canvas = self._canvas()
        ax = fig.add_subplot(111)
        ax.plot(self.result.freq / 1e6, self.result.s11_db(), "-", linewidth=2,
                label="S11")
        for (to_p, from_p), s in sorted(getattr(self.result, "s_others", {}).items()):
            db = 20.0 * np.log10(np.maximum(np.abs(s), 1e-30))
            ax.plot(self.result.freq / 1e6, db, "--", linewidth=2,
                    label="S{0}{1}".format(to_p, from_p))
        ax.set_xlabel("Frequency (MHz)")
        ax.set_ylabel("S-Parameters (dB)")
        ax.grid(True)
        ax.axhline(-10.0, linestyle="--", linewidth=1, color="#999999")
        ax.legend()
        self._add_freq_cursor(ax, canvas, [("S11", self.result.s11_db())],
                              " dB")
        return canvas

    def _plot_pattern3d(self, ff):
        """Rotatable 3-D gain balloon (drag to rotate, right-drag/scroll to zoom)."""
        # Drawn by emstudio.post.pattern_plot since v1.18.0: a fine grid, lit,
        # with the principal rings and axes (a forum user set our balloon
        # beside a commercial tool's, 2027-01-01; the reasons are there).
        from emstudio.post import pattern_plot

        # ⚠ Never let this picture cost the user the WINDOW. It is built
        # while the dialog is being constructed; a pattern it cannot draw (a
        # single theta row with a full phi sweep raised in the lighting, and
        # the results window did not open at all — review, 2027-01-01) gets
        # a sentence in its place.
        if np.asarray(ff.theta).size < 2 or np.asarray(ff.phi).size < 2:
            return self._no_balloon(ff, "it is a single cut, not a theta × phi grid")
        fig, holder = self._canvas()
        try:
            pattern_plot.draw_balloon(fig, ff, outline=self._model_outline())
        except Exception as exc:                            # noqa: BLE001
            return self._no_balloon(ff, str(exc))
        return holder

    def _no_balloon(self, ff, why):
        note = QtWidgets.QLabel(
            "No 3-D pattern at {0:.4g} MHz: {1}. The Pattern tab has the "
            "2-D cut.".format(ff.freq / 1e6, why))
        note.setWordWrap(True)
        note.setAlignment(QtCore.Qt.AlignCenter)
        return note

    #: The most model edges the 3-D tab will draw inside the balloon. A
    #: tessellated import can hold tens of thousands; past this the outline
    #: is left out (the picture is the pattern's, and a redraw per slider
    #: step must stay quick) rather than drawn in part, which would show a
    #: model with pieces missing.
    def _origin_analysis(self):
        """The analysis this window was told its result came from, if it is
        still there — else None (nothing was told, or its document has been
        closed, or the object is no longer an analysis). Resolved by NAME
        each time: documents close while a results window stays open."""
        if self._origin is None or not _in_freecad():
            return None
        try:
            import FreeCAD

            from emstudio.objects import query

            doc = FreeCAD.getDocument(self._origin[0])
            if self._origin[2] and str(getattr(doc, "Uid", "") or "") != self._origin[2]:
                return None             # another document under the old name
            cand = doc.getObject(self._origin[1])
            if cand is not None and cand in query.find_analyses(cand.Document):
                return cand
        except Exception:                                    # noqa: BLE001
            pass
        return None

    _OUTLINE_MAX_EDGES = 600

    def _model_outline(self):
        """The analysed model's edges, scaled to sit inside the 3-D tab's
        balloon exactly as they sit inside the 3-D view's: centred on the
        geometry's box, the balloon's radius the box's largest side
        (``vtk_out.auto_radius_mm``). ``None`` when there is no FreeCAD
        document behind this window, no analysis to find, or too much to
        draw — the balloon is then drawn alone, as it always was.
        Read once per window: the model does not change while it is open.
        """
        if hasattr(self, "_outline_cache"):
            return self._outline_cache
        self._outline_cache = None
        if not _in_freecad():
            return None
        try:
            import FreeCAD

            from emstudio.objects import query
            from emstudio.post import vtk_out

            ana = None
            if self._origin is not None:
                # The caller said which analysis this is. If its document has
                # been closed since, there is NO outline: the active document
                # is some other model, and a wrong outline is worse than none.
                ana = self._origin_analysis()
            else:
                # No caller told us (a window opened from a script or an
                # older path): the active document, by label, as before.
                doc = FreeCAD.ActiveDocument
                label = (self.result.meta or {}).get("analysis")
                if doc is not None and label:
                    for cand in query.find_analyses(doc):
                        if cand.Label == label:
                            ana = cand
                            break
            if ana is None:
                return None
            geo = vtk_out.analysis_geometry(ana)
            centre, extent = vtk_out.geometry_extent_mm(geo)
            if not geo or centre is None or not extent:
                return None
            radius = vtk_out.auto_radius_mm(extent)
            edges = [e for o in geo for e in getattr(o.Shape, "Edges", ())]
            if not edges or len(edges) > self._OUTLINE_MAX_EDGES:
                return None
            c = np.asarray(centre, dtype=float)
            lines = []
            for e in edges:
                straight = type(getattr(e, "Curve", None)).__name__ == "Line"
                pts = e.discretize(Number=2 if straight else 24)
                lines.append((np.array([[p.x, p.y, p.z] for p in pts]) - c) / radius)
            self._outline_cache = lines
        except Exception:                                    # noqa: BLE001
            # Context only: a model that cannot be read must never cost the
            # user the pattern.
            self._outline_cache = None
        return self._outline_cache

    def _pattern_tab(self, plot_fn):
        """One pattern plot, with a frequency picker when there is a choice.

        The picker rebuilds the plot rather than caching every figure: a
        full-sphere balloon at 201 frequencies is a lot of matplotlib to hold
        for a control the user may never touch, and redrawing one is fast.
        """
        current = self.result.farfield
        if len(self._farfields) < 2:
            # Nothing to choose — the plot is exactly what it always was. But
            # SAY WHY there is no picker: a user who asked for a swept pattern
            # and got one tab with no control cannot tell "the feature is off"
            # from "the feature is missing", and the switch is a solver
            # property they have no reason to have found.
            holder = QtWidgets.QWidget(self)
            box = QtWidgets.QVBoxLayout(holder)
            box.setContentsMargins(0, 0, 0, 0)
            box.addWidget(plot_fn(current))
            hint = QtWidgets.QLabel(
                "One pattern only, at the best-match frequency. For a pattern "
                "you can scroll across the band, run "
                "EMStudio ▸ Analysis ▸ Pattern Frequencies… before solving.")
            hint.setWordWrap(True)
            hint.setStyleSheet("color: #666666;")
            box.addWidget(hint)
            return holder

        holder = QtWidgets.QWidget(self)
        box = QtWidgets.QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)

        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Frequency:"))
        combo = QtWidgets.QComboBox(holder)
        for ff in self._farfields:
            combo.addItem("{0:.4g} MHz".format(ff.freq / 1e6))
        combo.setCurrentIndex(self._ff_index)
        row.addWidget(combo)
        # Names the button only where it exists (it is not offered without
        # FreeCAD — see __init__).
        row.addWidget(QtWidgets.QLabel(
            ("({0} solved frequencies — 'Show in 3D View' uses this one)"
             if _in_freecad() or viewer is not None else "({0} solved frequencies)").format(
                len(self._farfields))))
        row.addStretch(1)
        box.addLayout(row)

        stack = QtWidgets.QStackedWidget(holder)
        box.addWidget(stack)
        built = {}

        def show(idx):
            if idx not in built:
                w = plot_fn(self._farfields[idx])
                built[idx] = stack.addWidget(w)
            stack.setCurrentIndex(built[idx])

        # The scrub slider (AJ, 2026-08-06): drag through the solved
        # frequencies and watch the plot — and the 3-D balloon, when one is
        # up — change in real time. Bottom of the tab, full width, with
        # tracking ON; the balloon rewrite is throttled in
        # _select_frequency so dragging stays smooth.
        srow = QtWidgets.QHBoxLayout()
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, holder)
        slider.setRange(0, len(self._farfields) - 1)
        slider.setValue(self._ff_index)
        slider.setTracking(True)
        slider.setToolTip("Slide through the solved frequencies — plots and "
                          "the 3-D balloon follow live.")
        srow.addWidget(QtWidgets.QLabel(
            "{0:.4g}".format(self._farfields[0].freq / 1e6)))
        srow.addWidget(slider, 1)
        srow.addWidget(QtWidgets.QLabel(
            "{0:.4g} MHz".format(self._farfields[-1].freq / 1e6)))
        box.addLayout(srow)

        combo.currentIndexChanged.connect(self._select_frequency)
        slider.valueChanged.connect(self._select_frequency)
        self._pattern_views.append((combo, slider, show))
        show(self._ff_index)
        return holder

    def _select_frequency(self, idx):
        """Point every pattern view — and the 3-D export — at one frequency."""
        if not (0 <= idx < len(self._farfields)):
            return
        self._ff_index = idx
        for combo, slider, _show in self._pattern_views:
            for w in (combo, slider):
                if (w.currentIndex() if w is combo else w.value()) != idx:
                    # Without the block this re-enters through the signals.
                    w.blockSignals(True)
                    (w.setCurrentIndex if w is combo else w.setValue)(idx)
                    w.blockSignals(False)
        # The sweep plots' frequency cursors ride along (vline + markers +
        # readout). draw_idle coalesces repaints on the Qt loop, so these
        # stay direct — they are what makes the drag feel live.
        self._fire_freq_cursors()
        # The Loads tab follows ONE WAY, to the nearest SWEEP point (its
        # table can only show a frequency NEC solved; see _loads_tab).
        self._loads_follow(self._farfields[idx].freq)
        # EVERYTHING EXPENSIVE is coalesced (~16 fps, trailing edge
        # guaranteed): the pattern-figure builds AND the balloon rewrite. A
        # tracking slider emits a value per pixel; building a polar figure
        # plus a full-sphere plot_surface per pixel froze the drag for
        # seconds and cached every intermediate figure forever (adversarial
        # review, 2026-08-06 — a drag across 201 frequencies could construct
        # ~400 figures). Deferring the builds means only indices the user
        # dwells on get built; the release value always lands.
        if not hasattr(self, "_balloon_timer"):
            self._balloon_timer = QtCore.QTimer(self)
            self._balloon_timer.setSingleShot(True)
            self._balloon_timer.setInterval(60)
            self._balloon_timer.timeout.connect(self._apply_selection)
        self._balloon_timer.start()
        # Keep a floating viewport scrubber (if it points at OUR balloon)
        # on the same frequency.
        sc = BalloonScrubber._instance
        if sc is not None and sc.balloon_is(getattr(self, "_balloon", None)):
            sc.set_index_silent(idx)
        # ...and the handed-over view's slider, when OUR balloon is in it.
        if getattr(self, "_in_viewer", False) and viewer is not None and \
                getattr(self, "_balloon", None) is not None:
            viewer.follow(idx)

    def _apply_selection(self):
        """Trailing edge of a scrub: build the visible plots, move the overlays."""
        idx = self._ff_index
        for _combo, _slider, show in self._pattern_views:
            show(idx)
        self._update_balloon()
        self._update_currents_overlay()

    def _update_balloon(self):
        """Re-point an existing 3-D pattern balloon at the picked frequency.

        Live-follow: once "Show in 3D View" has created a balloon, scrolling
        the picker rewrites its VTU (same path, same centre and radius so
        only the pattern changes, never the framing) and re-reads it in
        place — no second button press, no second overlay. A balloon the
        user deleted from the tree is dropped silently; the next "Show in
        3D View" starts a fresh one.
        """
        obj = getattr(self, "_balloon", None)
        if obj is None:
            return
        ff = self._selected_farfield()
        retarget = _viewer_balloon if getattr(self, "_in_viewer", False) else _retarget_balloon
        if not retarget(obj, self._balloon_ctx, ff):
            self._balloon = None

    def _selected_farfield(self):
        """The far field the user is looking at, or the only one there is."""
        ffs = getattr(self, "_farfields", None)
        if not ffs:
            return getattr(self.result, "farfield", None)
        return ffs[min(max(self._ff_index, 0), len(ffs) - 1)]

    def _selected_currents(self):
        """The currents at the scrubbed frequency, or None without a choice.

        Selected by FREQUENCY, not index: the currents list and the far-field
        list come from the same file blocks so their indices normally agree,
        but nothing downstream should depend on that staying true.
        """
        alls = list(getattr(self.result, "currents_all", None) or [])
        if not alls:
            return None
        ff = self._selected_farfield()
        if ff is None:
            return alls[0]
        return min(alls, key=lambda c: abs(c["freq"] - ff.freq))

    def _update_currents_overlay(self):
        """Re-point the 3-D wire-currents overlay at the picked frequency."""
        obj = getattr(self, "_currents_obj", None)
        if obj is None:
            return
        cur = self._selected_currents()
        if cur is None:
            return
        if getattr(self, "_in_viewer", False):
            if not _viewer_currents(obj, self._currents_path, cur):
                self._currents_obj = None      # the view dropped it
            return
        try:
            doc = obj.Document
            if doc.getObject(obj.Name) is None:
                self._currents_obj = None      # user deleted it; let it rest
                return
            from emstudio.post import vtk_out

            p = vtk_out.write_currents_vtu(cur, self._currents_path)
            obj.read(p)
            obj.Label = "Wire currents @ {0:.3f} GHz".format(
                float(cur.get("freq", 0.0)) / 1e9)
            doc.recompute()
        except Exception:                      # noqa: BLE001 — deleted/closed
            self._currents_obj = None

    def _currents_tab(self, currents):
        """The Currents tab — scrubbing with the rest of the dialog.

        Per-frequency currents ship in the same one-run output as the
        per-frequency patterns, so when both are present the tab registers
        itself as one more scrub view: the combo/slider/cursor selection
        drives it exactly like the pattern tabs (AJ noticed the one tab that
        did NOT move with the slider, 2026-08-07 — a dialog where four tabs
        scrub and one silently stays put reads as broken, and the static tab
        was quietly showing a DIFFERENT frequency than the scrubbed plots).

        Falls back to the static single plot whenever there is nothing to
        scrub: a single-frequency run, an old result object, or a currents
        list that does not line up one-to-one with the far fields (they come
        from the same file blocks, so a mismatch means something upstream
        changed — showing best-match honestly beats indexing wrongly).
        """
        ffs = getattr(self, "_farfields", None) or []
        alls = list(getattr(self.result, "currents_all", None) or [])
        alls.sort(key=lambda c: c["freq"])
        scrubbable = (
            len(alls) >= 2 and len(alls) == len(ffs)
            and all(abs(c["freq"] - ff.freq) < 1.0
                    for c, ff in zip(alls, ffs)))
        if not scrubbable:
            return self._plot_currents(currents)

        holder = QtWidgets.QWidget(self)
        box = QtWidgets.QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)

        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Frequency:"))
        combo = QtWidgets.QComboBox(holder)
        for c in alls:
            combo.addItem("{0:.4g} MHz".format(c["freq"] / 1e6))
        combo.setCurrentIndex(self._ff_index)
        row.addWidget(combo)
        row.addWidget(QtWidgets.QLabel(
            "(currents at every solved frequency — scrubs with the pattern)"))
        row.addStretch(1)
        box.addLayout(row)

        stack = QtWidgets.QStackedWidget(holder)
        box.addWidget(stack)
        built = {}

        def show(idx):
            if idx not in built:
                built[idx] = stack.addWidget(self._plot_currents(alls[idx]))
            stack.setCurrentIndex(built[idx])

        srow = QtWidgets.QHBoxLayout()
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, holder)
        slider.setRange(0, len(alls) - 1)
        slider.setValue(self._ff_index)
        slider.setTracking(True)
        slider.setToolTip("Slide through the solved frequencies — every "
                          "scrubbing tab follows.")
        srow.addWidget(QtWidgets.QLabel(
            "{0:.4g}".format(alls[0]["freq"] / 1e6)))
        srow.addWidget(slider, 1)
        srow.addWidget(QtWidgets.QLabel(
            "{0:.4g} MHz".format(alls[-1]["freq"] / 1e6)))
        box.addLayout(srow)

        combo.currentIndexChanged.connect(self._select_frequency)
        slider.valueChanged.connect(self._select_frequency)
        # Registering here is the whole feature: _select_frequency syncs the
        # widgets and _apply_selection calls show(idx) on the trailing edge,
        # identically to the pattern tabs.
        self._pattern_views.append((combo, slider, show))
        show(self._ff_index)
        return holder

    def _plot_currents(self, cur):
        fig, canvas = self._canvas()
        ax = fig.add_subplot(111)
        pos = cur["pos_m"]
        # distance along the wire run (works for straight and modestly curved wires)
        d = np.zeros(len(pos))
        if len(pos) > 1:
            d[1:] = np.cumsum(np.linalg.norm(np.diff(pos, axis=0), axis=1))
        ax.plot(d * 1e3, cur["i_mag"] * 1e3, "-o", linewidth=2, markersize=3)
        ax.set_xlabel("Position along wire (mm)")
        ax.set_ylabel("|I| (mA per volt drive)")
        ax.set_title("Current distribution @ {0:.3f} MHz".format(cur["freq"] / 1e6))
        ax.grid(True)
        return canvas

    # -- Results > Loads ------------------------------------------------------
    def _loads_tab(self, lp):
        """Results > Loads: what each lumped load carries, at every swept
        frequency (fix load-current-power, v1.15.0).

        * The PLOT is each load's share of the delivered power (and all
          loads together) against frequency, with the red frequency cursor
          — grabbable, like the S11 plot's (a red line drawn on a plot reads
          as something to grab: v1.14.0's lesson).
        * The TABLE shows ONE sweep point: Z, current (A rms), voltage
          (V peak), power, share, the highest share over the sweep, and
          each element's stress. It ALWAYS has its own sweep-point SLIDER:
          the shared selection is an index into the PATTERN frequencies,
          and with five patterns over a 201-point sweep (or a narrowed
          pattern band, or one pattern, or a failed pattern pass) it could
          reach five points or none (design review, 2026-10-20). A shared
          selection change moves this slider ONE WAY to the nearest sweep
          point (``_loads_follow``); this slider never moves the patterns.
        * The DELIVERED POWER box rescales the table (P with the power, I
          and V with its square root). Remembered in user preferences, NEVER
          in the document — a saved file does not change.
        * A frequency the run-time check refused shows NO numbers and an
          amber line saying why — never a partially wrong number.
        """
        from emstudio.post import load_power as lpm

        freqs = [float(f) for f in lp["freq_hz"]]
        nf = len(freqs)
        ok = list(lp["check"]["ok_per_freq"])
        view = {"lp": lp, "freqs": freqs}
        self._loads_view = view

        holder = QtWidgets.QWidget(self)
        box = QtWidgets.QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)

        # -- the delivered-power box and Export CSV...
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Delivered power:"))
        spin = QtWidgets.QDoubleSpinBox(holder)
        spin.setObjectName("loadsPower")
        # 1 mW .. 10 MW: from a QRP coil to a broadcast trap; 3 decimals so
        # a fraction of a watt can be typed.
        spin.setRange(1e-3, 1e7)
        spin.setDecimals(3)
        spin.setSuffix(" W")
        spin.setValue(_loads_power_pref())
        spin.setToolTip(
            "The power DELIVERED to {0} — the solver's input power, every "
            "excited port together. Mismatch loss is excluded: with a "
            "matching network at the feed this is what the antenna gets. "
            "Powers scale with it, currents and voltages with its square "
            "root. Remembered for the next run (a preference, not part of "
            "the document).".format(lpm.delivered_words(lp)))
        row.addWidget(spin)
        what = QtWidgets.QLabel(
            "delivered to {0} (mismatch loss excluded)".format(
                lpm.delivered_words(lp)), holder)
        # May wrap rather than set the tab's minimum WIDTH: unwrapped, this
        # row alone was 862 px wide offscreen and pushed the dialog past its
        # 820 (measured, 0.21.2); where the dialog is wide enough it stays
        # one line.
        what.setWordWrap(True)
        row.addWidget(what, 1)
        export = QtWidgets.QPushButton("Export CSV…", holder)
        export.setObjectName("loadsExport")
        export.setToolTip("Every load at every frequency, at the delivered "
                          "power above (RMS and peak both).")
        row.addWidget(export)
        box.addLayout(row)

        # -- the plot: share vs frequency, with its own cursor
        fig, canvas_holder = self._canvas()
        ax = fig.add_subplot(111)
        f_mhz = np.asarray(freqs) / 1e6
        style = "-" if nf > 1 else "o"
        shares = []
        for o in lp["loads"]:
            y = np.asarray([100.0 * s if ok[k] else np.nan
                            for k, s in enumerate(o["share"])], dtype=float)
            shares.append(y)
            ax.plot(f_mhz, y, style, linewidth=2, label="'{0}'".format(
                o["label"]))
        total = np.sum(np.vstack(shares), axis=0) if shares else None
        if len(lp["loads"]) > 1:
            ax.plot(f_mhz, total, "--" if nf > 1 else "s", linewidth=1.5,
                    color="#555555", label="all loads")
        bad = [k for k in range(nf) if not ok[k]]
        if bad:
            # Refused frequencies are GAPS in the curves; mark them, or a gap
            # reads as "nothing happens there".
            ax.plot(f_mhz[bad], np.zeros(len(bad)), "x", color="#b06000",
                    markersize=8, label="not shown (run-time check)")
        ax.set_xlabel("Frequency (MHz)")
        ax.set_ylabel("Share of delivered power (%)")
        ax.grid(True)
        ax.legend(fontsize=8)
        vline = ax.axvline(f_mhz[0], color="#c8553d", linewidth=1.2,
                           alpha=0.8)
        dots = [ax.plot([], [], "o", markersize=6, color="#c8553d",
                        zorder=5)[0] for _ in shares]
        canvas = canvas_holder._canvas
        view.update(ax=ax, vline=vline, dots=dots, shares=shares,
                    canvas=canvas)
        # The plot and the table share the tab's height through a SPLITTER
        # with a floor under each. In one plain column at the dialog's
        # default 820 x 600 the table, the labels, the caveat and the run
        # notes under the tabs took the whole height and the plot came out
        # ZERO pixels tall — measured offscreen on 0.21.2 (gui_smoke's click
        # landed on a 862 x 0 canvas): a tab with a working slider and no
        # plot. A user can drag the handle; neither side can be dragged away
        # (not collapsible). The floors set the dialog's minimum height, so
        # it opens taller (_grow_for_loads). ⚠ NOT inside a QScrollArea: its
        # word-wrapped labels give the content a height-for-width, and a
        # scroll area then sizes the content to its PREFERRED height (the
        # figure's 500 px) and scrolls at every dialog size — measured, a
        # 1013 px tab in a 507 px window.
        top = QtWidgets.QWidget(holder)
        tbox = QtWidgets.QVBoxLayout(top)
        tbox.setContentsMargins(0, 0, 0, 0)
        # 180 px: a readable share-vs-frequency curve with its axis labels
        # and legend (tight_layout spends ~90 px on the labels alone); the
        # toolbar sits above it.
        canvas.setMinimumHeight(180)
        tbox.addWidget(canvas_holder, 1)

        # -- the sweep-point slider (always present), under the plot it moves
        srow = QtWidgets.QHBoxLayout()
        slider = QtWidgets.QSlider(QtCore.Qt.Horizontal, top)
        slider.setObjectName("loadsSlider")
        slider.setRange(0, max(nf - 1, 0))
        slider.setTracking(True)
        slider.setToolTip("Slide through the swept frequencies — the table "
                          "below shows the one under the red line.")
        srow.addWidget(QtWidgets.QLabel("{0:.6g}".format(f_mhz[0])))
        srow.addWidget(slider, 1)
        srow.addWidget(QtWidgets.QLabel("{0:.6g} MHz".format(f_mhz[-1])))
        tbox.addLayout(srow)
        flabel = QtWidgets.QLabel(top)
        flabel.setObjectName("loadsFreq")
        flabel.setWordWrap(True)
        tbox.addWidget(flabel)

        bottom = QtWidgets.QWidget(holder)
        bbox = QtWidgets.QVBoxLayout(bottom)
        bbox.setContentsMargins(0, 0, 0, 0)
        refused = QtWidgets.QLabel(bottom)
        refused.setObjectName("loadsRefused")
        refused.setTextFormat(QtCore.Qt.PlainText)
        refused.setWordWrap(True)
        refused.setStyleSheet("color: #b06000;")
        refused.hide()
        bbox.addWidget(refused)

        table = QtWidgets.QTableWidget(len(lp["loads"]), len(_LOADS_COLUMNS),
                                       bottom)
        table.setObjectName("loadsTable")
        table.setHorizontalHeaderLabels(list(_LOADS_COLUMNS))
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        # The header and every row up to THREE without scrolling inside the
        # table (a 3-load whip is the common case), plus the horizontal
        # scroll bar the eight columns usually need (measured offscreen:
        # 25 px header, 31 px rows, a 14 px bar — and with no allowance for
        # the bar a 2-load table showed ONE row). More rows scroll inside
        # it, or the splitter handle gives it more.
        table.setMinimumHeight(
            table.horizontalHeader().sizeHint().height()
            + min(len(lp["loads"]), 3)
            * table.verticalHeader().defaultSectionSize()
            + table.horizontalScrollBar().sizeHint().height()
            + 2 * table.frameWidth() + 2)
        bbox.addWidget(table, 1)

        budget = QtWidgets.QLabel(bottom)
        budget.setObjectName("loadsBudget")
        budget.setTextFormat(QtCore.Qt.PlainText)
        budget.setWordWrap(True)
        bbox.addWidget(budget)

        # The caveat the numbers need before anyone buys a part, in one
        # visible sentence (two lines at most, so the table keeps its
        # height); the rest of it in the tooltip and the manual. NEC-2's
        # words only for a NEC-2 read-out: the tab reads the shared
        # contract, and an openEMS read-out (built elsewhere) is neither
        # segmented nor checked against a STRUCTURE LOSS.
        # ⚠ The advice is NOT "re-run at 2x SegmentsPerWavelength" (the
        # first wording): the writer segments each edge at the HIGHEST
        # frequency with a one-segment floor, so on an electrically short
        # whip doubling it can change nothing at all — measured on the
        # gates' 2.4 m whip at 1.8 MHz: 40 and 80 both wrote 1 / 1 / 1
        # segments (a 90 mm coil between 1155 mm wires) and both showed the
        # coil at 68 % of the delivered power, against 98.8 % once the
        # segments either side matched the coil's (13 / 1 / 12) — review
        # 2026-10-25. What settles NEC-2 is the segments AROUND the load.
        if lp.get("solver") == "nec2":
            caveat = QtWidgets.QLabel(
                "Reproduces NEC-2 to ~1e-4; NEC-2 itself depends on the "
                "segments around each load — before choosing parts, make "
                "the segments beside it about as long as its own "
                "(SegmentsPerWavelength; check case.nec) and see the "
                "numbers settle (hover for more).", bottom)
            caveat.setToolTip(
                "Measured on EMStudio's test whip (2.4 m, a coil at "
                "mid-height): at 1.8 MHz the default segmentation put the "
                "90 mm coil between two 1155 mm segments, and the coil came "
                "out at 68 % of the delivered power with its current 17 % "
                "low; with 89 / 90 / 96 mm segments, 98.8 %. Doubling "
                "SegmentsPerWavelength from 40 to 80 changed NOTHING there "
                "— every edge was already one segment — so check the GW "
                "segment counts in case.nec really changed. At 7.1 MHz, "
                "with matched segments, the coil's share still moved 52.1 "
                "-> 53.9 % from 26 to 509 segments.\n\nA load is NEC-2's "
                "ideal element at one point: no self-resonance, no "
                "parasitics, no heating — type a real coil's loss as its "
                "R.\n\nThe run-time check compares the loads' TOTAL "
                "0.5|I|^2 Re Z with NEC-2's own STRUCTURE LOSS at every "
                "frequency, and refuses a frequency where NEC-2's own "
                "budget loses more than it is given. It is a sum check: it "
                "cannot see a lossless load (R = 0), or a small one read in "
                "the wrong place. Where the read-out looks for each load is "
                "pinned by EMStudio's validation gates, on their test "
                "models.")
        elif lp.get("solver") == "openems":
            # openEMS's own words (v1.15.0 integration, 2026-10-25: this tab
            # and the openEMS read-out, emstudio/solvers/openems/
            # load_readout.py, were built in separate trees to one contract).
            # The placeholder here printed the contract's KEY ("from the
            # openems run") and sent the reader to run notes "that say how
            # they were obtained and checked" — the openEMS notes say where
            # each load landed and what openEMS was handed, not how the
            # numbers were checked. So the method is said HERE. The
            # tolerances are read from the module that applies them, so the
            # words cannot drift from the check; "a few percent" only if it
            # cannot be imported (it always can where a run produced this).
            try:
                from emstudio.solvers.openems import lumped as _olp

                ztol = "{0:g} %".format(100.0 * _olp.READOUT_Z_TOL)
                pslack = " (beyond {0:g} %, the probes' accuracy)".format(
                    100.0 * _olp.READOUT_P_SLACK)
            except Exception:                                # noqa: BLE001
                ztol, pslack = "a few percent", ""
            caveat = QtWidgets.QLabel(
                "From openEMS's voltage and current probes on each load, "
                "checked at every frequency against the element as written "
                "— a frequency that fails shows no number. The run notes say "
                "where each load landed on the grid (hover for more).",
                bottom)
            caveat.setToolTip(
                "Each load carries two probes: the voltage along it and the "
                "current through its middle. A frequency is refused when "
                "the measured V/I is more than {0} off the circuit the load "
                "was written as (in parallel with the capacitance openEMS "
                "keeps across it), "
                "when the feed accepted no power, or when the loads take "
                "more than all of it{1}.\n\nThe power is the ELEMENT's, from "
                "the measured voltage and the element as written — never "
                "the probes' V x I, which a phase error of thousandths of a "
                "degree turns into a large false power on a high-Q "
                "part.\n\nA load is openEMS's ideal lumped element: no "
                "self-resonance, no parasitics, no heating — type a real "
                "coil's loss as its R. A part spread over several grid "
                "cells is not lumped; the run notes say when.".format(
                    ztol, pslack))
        else:
            caveat = QtWidgets.QLabel(
                "Per-load values from the {0} run — its run notes say how "
                "they were obtained and checked.".format(
                    lp.get("solver") or "solver"), bottom)
        caveat.setObjectName("loadsCaveat")
        caveat.setWordWrap(True)
        caveat.setStyleSheet("color: #666666;")
        bbox.addWidget(caveat)

        split = QtWidgets.QSplitter(QtCore.Qt.Vertical, holder)
        split.setObjectName("loadsSplit")
        split.addWidget(top)
        split.addWidget(bottom)
        split.setChildrenCollapsible(False)
        # The plot gets the larger share of any spare height (3 : 2).
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        box.addWidget(split, 1)

        view.update(spin=spin, slider=slider, flabel=flabel, refused=refused,
                    table=table, budget=budget, follow="")

        def on_power(value):
            _loads_power_pref(value)
            self._loads_show(slider.value())

        spin.valueChanged.connect(on_power)
        slider.valueChanged.connect(lambda k: self._loads_show(k))
        export.clicked.connect(self._loads_export)
        self._wire_loads_mouse(view)

        # Start where the run note does: the sweep point nearest the best
        # match (the band centre on a flat S11), in pattern_frequency()'s
        # words — so the note and the tab name the same frequency.
        try:
            f0, flat = self.result.pattern_frequency()
            view["start_how"] = "band centre: S11 flat" if flat else \
                "best match"
        except Exception:                                    # noqa: BLE001
            f0, view["start_how"] = freqs[0], ""
        k0 = int(np.argmin(np.abs(np.asarray(freqs) - float(f0))))
        view["start"] = k0
        slider.setValue(k0)
        self._loads_show(k0)       # setValue(0) emits nothing on a fresh 0
        return holder

    def _grow_for_loads(self, parent):
        """Open TALLER when the run has a Loads tab, within the screen.

        WHY: the tab stacks a plot over a table (floors 180 px and up to
        three rows), and the run notes under the tabs grow with every load
        (a placement note each, plus the read-out line). At the default
        820 x 600 the plot came out 0 px tall (measured offscreen, 0.21.2).
        Qt does not grow the dialog by itself: its minimum height counts a
        word-wrapped label as ONE line, while the layout then gives that
        label its full wrapped height — 221 px of notes for a 3-load run,
        measured — and takes it out of the tab widget, below the tab's own
        minimum. So the height is worked out here, the way the layout will
        hand it out: each word-wrapped item at its height for this width,
        the tabs at their minimum (the Loads floors), plus
        :data:`_LOADS_HEADROOM_PX`. Capped by the screen the dialog opens
        on. Only a run with loads gets here, so every other result opens
        at 820 x 600 as it always has."""
        lay = self.layout()
        try:
            m = lay.contentsMargins()
            w = self.width() - m.left() - m.right()
            # spacing() is -1 when the style supplies it; 6 px is the
            # Fusion/Breeze default and errs on the tall side elsewhere.
            gap = lay.spacing() if lay.spacing() >= 0 else 6
            need = (m.top() + m.bottom() + gap * max(lay.count() - 1, 0)
                    + _LOADS_HEADROOM_PX)
            for i in range(lay.count()):
                item = lay.itemAt(i)
                need += (item.heightForWidth(w) if item.hasHeightForWidth()
                         else item.minimumSize().height())
            geo = _screen_geometry_for(
                parent if parent is not None else self, self.pos())
            # 60 px: the window frame and title bar the available geometry
            # does not include, so the dialog's bottom edge stays on screen.
            want = min(need, geo.height() - 60)
        except Exception:                                    # noqa: BLE001
            return               # nothing to measure: keep 820 x 600
        if want > self.height():
            self.resize(self.width(), want)

    def _loads_follow(self, freq_hz):
        """Move the Loads tab to the sweep point nearest ``freq_hz`` (the
        shared pattern selection) — one way: the Loads slider never moves
        the patterns. Says which point it took, since the pattern frequency
        need not be a sweep point."""
        view = getattr(self, "_loads_view", None)
        if not view:
            return
        k = int(np.argmin(np.abs(np.asarray(view["freqs"]) - float(freq_hz))))
        view["follow"] = ("follows the pattern selection: the nearest sweep "
                          "point to {0:.6g} MHz".format(freq_hz / 1e6))
        if view["slider"].value() != k:
            view["slider"].setValue(k)          # -> _loads_show
        else:
            self._loads_show(k)

    def _loads_show(self, k):
        """Fill the Loads tab's cursor, table and budget for sweep point k."""
        from emstudio.post import load_power as lpm

        view = getattr(self, "_loads_view", None)
        if not view or not (0 <= k < len(view["freqs"])):
            return
        lp, f = view["lp"], view["freqs"][k]
        ok = bool(lp["check"]["ok_per_freq"][k])
        power = float(view["spin"].value())
        kp, kiv = lpm.scale_factors(lp, power)
        view["k"] = k
        # cursor
        x = f / 1e6
        view["vline"].set_xdata([x, x])
        for dot, y in zip(view["dots"], view["shares"]):
            v = float(y[k])
            dot.set_data(([x], [v]) if np.isfinite(v) else ([], []))
        view["canvas"].draw_idle()
        # where we are, and why
        why = view.get("follow") or (
            view.get("start_how") if k == view.get("start") else "")
        view["flabel"].setText("{0:.6g} MHz — sweep point {1} of {2}{3}"
                               .format(x, k + 1, len(view["freqs"]),
                                       " ({0})".format(why) if why else ""))
        view["follow"] = ""
        reasons = lp["check"].get("reasons") or []
        if ok:
            view["refused"].hide()
        else:
            view["refused"].setText(
                "⚠ Not shown at {0:.6g} MHz: {1}. No load number is shown at "
                "a frequency the run-time check refused.".format(
                    x, reasons[k] if k < len(reasons) and reasons[k]
                    else lp["check"]["reason"]))
            view["refused"].show()
        table = view["table"]
        for row, o in enumerate(lp["loads"]):
            z = o["z_ohm"][k]
            top = _highest_share(lp, o)
            cells = ["'{0}' ({1}{2})".format(
                         o["label"], o["edge"] + ", " if o.get("edge") else "",
                         o["load_type"]),
                     "{0} {1} j{2}".format(lpm.fmt(z.real),
                                           "-" if z.imag < 0 else "+",
                                           lpm.fmt(abs(z.imag)))
                     if np.isfinite(z.real) and np.isfinite(z.imag)
                     else "—"]
            if ok:
                cells += [lpm.fmt(o["i_rms_a"][k] * kiv),
                          lpm.fmt(o["v_pk_v"][k] * kiv),
                          lpm.fmt(o["p_w"][k] * kp),
                          lpm.pct(o["share"][k])]
            else:
                cells += ["—"] * 4
            cells.append("{0} at {1:.6g} MHz".format(lpm.pct(top[0]),
                                                     top[1] / 1e6)
                         if top else "—")
            cells.append(_stress_text(o, k, kiv) if ok else "—")
            for col, text in enumerate(cells):
                item = QtWidgets.QTableWidgetItem(text)
                table.setItem(row, col, item)
        table.resizeColumnsToContents()
        view["budget"].setText(_budget_text(lp, k, power, kp) if ok else
                               "Power budget at {0:.6g} MHz: not shown (see "
                               "above).".format(x))

    def _wire_loads_mouse(self, view):
        """A click or drag on the Loads plot moves the Loads SLIDER to the
        nearest sweep point — the same rules as ``_wire_cursor_mouse`` (the
        toolbar's Pan/Zoom wins; a press alone moves it; a drag ends when the
        button is no longer held, asked of the Qt event on matplotlib builds
        without ``buttons``), as closures for the same lifetime reason."""
        ax, canvas = view["ax"], view["canvas"]
        drag = {"on": False}

        def busy():
            tb = getattr(canvas, "toolbar", None)
            return tb is not None and bool(getattr(tb, "mode", ""))

        def pick(x_mhz):
            if not np.isfinite(x_mhz):
                return
            f = np.asarray(view["freqs"]) / 1e6
            k = int(np.argmin(np.abs(f - x_mhz)))
            if k != view["slider"].value():
                view["slider"].setValue(k)

        def x_of(event):
            return float(ax.transData.inverted().transform(
                (event.x, event.y))[0])

        def on_press(event):
            if (event.button != 1 or event.inaxes is not ax
                    or event.xdata is None or busy()):
                return
            drag["on"] = True
            pick(float(event.xdata))

        def on_motion(event):
            if not drag["on"]:
                return
            held = getattr(event, "buttons", None)
            if held is None:
                gui = getattr(event, "guiEvent", None)
                if gui is not None:
                    held = ({1} if gui.buttons() & QtCore.Qt.LeftButton
                            else set())
            if held is not None and 1 not in held:
                drag["on"] = False
                return
            pick(x_of(event))

        def on_release(event):
            if event.button != 1:
                return
            if drag["on"]:
                pick(x_of(event))
            drag["on"] = False

        canvas.mpl_connect("button_press_event", on_press)
        canvas.mpl_connect("motion_notify_event", on_motion)
        canvas.mpl_connect("button_release_event", on_release)

    def _loads_export(self):
        """Export CSV…: every load at every frequency, at the box's power."""
        from emstudio.post import load_power as lpm

        view = getattr(self, "_loads_view", None)
        if not view:
            return
        power = float(view["spin"].value())
        start = os.path.join(self.result.meta.get("workdir")
                             or os.path.expanduser("~"),
                             "loads_{0:g}W.csv".format(power))
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export load read-out", start, "CSV (*.csv)")
        if not path:
            return
        try:
            lpm.write_csv(view["lp"], path, delivered_w=power)
        except OSError as exc:
            QtWidgets.QMessageBox.warning(self, "EMStudio", str(exc))
            return
        QtWidgets.QMessageBox.information(
            self, "EMStudio", "Saved {0}\n(per {1:g} W delivered)".format(
                path, power))

    def _plot_nearfield(self, nf):
        fig, canvas = self._canvas()
        ax = fig.add_subplot(111)
        plane = str(nf.get("plane", "XY"))
        axes_mm = {"XY": ("x", "y"), "XZ": ("x", "z"), "YZ": ("y", "z")}[plane]
        a1 = np.asarray(nf[axes_mm[0]]) * 1e3
        a2 = np.asarray(nf[axes_mm[1]]) * 1e3
        e = np.asarray(nf["e_mag"])
        # h5 field arrays come (z, y, x); squeeze left a 2-D slice — orient to (a2, a1)
        if e.shape == (len(a1), len(a2)):
            e = e.T
        e_db = 20.0 * np.log10(np.maximum(e / max(e.max(), 1e-30), 1e-4))
        pcm = ax.pcolormesh(a1, a2, e_db, cmap="inferno", shading="nearest")
        fig.colorbar(pcm, ax=ax, label="|E| (dB rel. max)")
        ax.set_xlabel("{0} (mm)".format(axes_mm[0]))
        ax.set_ylabel("{0} (mm)".format(axes_mm[1]))
        ax.set_aspect("equal")
        ax.set_title("Near-field |E|, {0} plane @ {1:.3f} GHz".format(
            plane, float(nf.get("freq", 0.0)) / 1e9))
        return canvas

    def _plot_vswr(self):
        fig, canvas = self._canvas()
        ax = fig.add_subplot(111)
        f_mhz = self.result.freq / 1e6
        v = self.result.vswr()
        v_min = float(v.min())
        i_min = int(np.argmin(v))
        # A single-point sweep draws NOTHING with a bare line style — there is
        # no second vertex to draw a line to. Markers make one point visible.
        style = "-" if v.size > 1 else "o"

        if v_min < VSWR_VIEW_TOP:
            # The familiar view, unchanged: linear 1..10 with the acceptance
            # line. This is every matched antenna, which is nearly all of them.
            ax.plot(f_mhz, np.clip(v, 1, 20), style, linewidth=2)
            ax.set_ylim(1, VSWR_VIEW_TOP)
            ax.axhline(VSWR_ACCEPT, linestyle="--", linewidth=1, color="#999999")
            ax.annotate("{0:g}:1".format(VSWR_ACCEPT), (f_mhz[0], VSWR_ACCEPT),
                        textcoords="offset points", xytext=(2, 3),
                        fontsize=8, color="#777777")
        else:
            # Nothing in the band fits the linear view. Clipping to it is what
            # produced an empty plot on a run that had 51 perfectly good points,
            # so show the real numbers on a log axis and label the best one.
            ax.semilogy(f_mhz, v, style, linewidth=2)
            ax.plot([f_mhz[i_min]], [v_min], "o", color="#c8553d", markersize=6)
            ax.annotate(
                "min {0:.4g}:1 at {1:.4g} MHz".format(v_min, f_mhz[i_min]),
                (f_mhz[i_min], v_min), textcoords="offset points",
                xytext=(6, 8), fontsize=9, color="#c8553d")
            ax.set_title(
                "Never below {0:g}:1 in this band — log scale".format(
                    VSWR_VIEW_TOP), fontsize=9)
        ax.set_xlabel("Frequency (MHz)")
        ax.set_ylabel("VSWR (ref {0:g} Ω)".format(self.result.z0))
        ax.grid(True, which="both", alpha=0.4)
        self._add_freq_cursor(ax, canvas, [("VSWR", v)], ":1")
        return canvas

    def _plot_z(self):
        fig, canvas = self._canvas()
        ax = fig.add_subplot(111)
        ax.plot(self.result.freq / 1e6, np.real(self.result.zin), "-", linewidth=2, label="R")
        ax.plot(self.result.freq / 1e6, np.imag(self.result.zin), "--", linewidth=2, label="X")
        ax.set_xlabel("Frequency (MHz)")
        ax.set_ylabel("Input impedance (Ω)")
        ax.axhline(0.0, linewidth=0.8)
        ax.grid(True)
        ax.legend()
        self._add_freq_cursor(ax, canvas,
                              [("R", np.real(self.result.zin)),
                               ("X", np.imag(self.result.zin))], " Ω")
        return canvas

    def _plot_smith(self):
        """The impedance locus on a Smith chart.

        ⚠ Everything numeric here comes from ``emstudio.post.smith``, which is
        Qt-free and gated (``tests/validation/smith.py``). This method decides
        colours and nothing else — the same split every other tab uses, and the
        reason a chart the user reads can be checked without opening a dialog.

        ⚠⚠ THE CHART IS NORMALISED TO THE PORT, NOT TO 50 Ω. The centre means
        "matched to this port's reference impedance", so the axes state z0
        explicitly. A Smith chart without its z0 printed on it is half a number,
        and on a 75 Ω or a 100 Ω port the unlabelled chart is actively
        misleading.
        """
        from emstudio.post import smith as smith_mod

        fig, canvas = self._canvas()
        ax = fig.add_subplot(111)
        ax.set_aspect("equal")
        ax.axis("off")

        # --- the grid: constant-R circles and constant-X arcs ---------------
        # Clipped to the unit disc, because the parts of an X arc outside it
        # correspond to negative resistance and are not on the chart at all.
        disc = Circle((0.0, 0.0), 1.0, fill=False, linewidth=1.4, zorder=2)
        ax.add_patch(disc)
        for r in smith_mod.DEFAULT_R_GRID:
            (cx, cy), rad = smith_mod.r_circle(r)
            ax.add_patch(Circle((cx, cy), rad, fill=False, linewidth=0.6,
                                alpha=0.45, zorder=1))
        for x in smith_mod.DEFAULT_X_GRID:
            for sign in (1.0, -1.0):
                (cx, cy), rad = smith_mod.x_circle(sign * x)
                arc = Circle((cx, cy), rad, fill=False, linewidth=0.6,
                             alpha=0.45, zorder=1)
                arc.set_clip_path(disc)
                ax.add_patch(arc)
        ax.plot([-1.0, 1.0], [0.0, 0.0], linewidth=0.6, alpha=0.45, zorder=1)

        # --- VSWR rings: what the reader is usually looking for -------------
        for s in smith_mod.DEFAULT_VSWR_RINGS:
            rad = smith_mod.gamma_radius_for_vswr(s)
            ax.add_patch(Circle((0.0, 0.0), rad, fill=False, linewidth=0.8,
                                linestyle=":", alpha=0.8, zorder=3))
            # ⚠ Stacked up the vertical axis, each with an OPAQUE backing.
            # The rings are 0.33 / 0.20 / 0.09 from the centre, so vertically
            # the labels clear each other easily — what they did NOT clear was
            # the constant-X grid running underneath, which is what made the
            # first version unreadable. Putting them on the horizontal axis
            # instead was worse: there the same spacing is smaller than the
            # label WIDTH and all three ran together.
            ax.annotate("VSWR {0:g}".format(s), (0.0, rad), fontsize=6.5,
                        ha="center", va="bottom", zorder=4,
                        bbox=dict(boxstyle="round,pad=0.12", facecolor="white",
                                  edgecolor="none", alpha=0.9))

        # --- the locus ------------------------------------------------------
        g = self.result.s11
        ax.plot(np.real(g), np.imag(g), "-", linewidth=2, zorder=5,
                label="Zin over the sweep")

        # Mark the ends so the direction of increasing frequency is readable —
        # a locus without that is a shape, not a measurement.
        ax.plot(np.real(g[0]), np.imag(g[0]), "o", markersize=6, zorder=6,
                label="{0:.4g} MHz (start)".format(self.result.freq[0] / 1e6))
        ax.plot(np.real(g[-1]), np.imag(g[-1]), "s", markersize=6, zorder=6,
                label="{0:.4g} MHz (end)".format(self.result.freq[-1] / 1e6))

        i = int(np.argmin(self.result.s11_db()))
        # ⚠ Pass the solver's OWN reflection coefficient, do not let readout()
        # rebuild it from Zin. The locus, the start/end markers and the star
        # above are all drawn from `result.s11`; recomputing Gamma from
        # (Zin - z0)/(Zin + z0) here gave the caption a SECOND, slightly
        # different number, so the title's VSWR and return loss disagreed with
        # the VSWR tab and the star sat where the caption said it did not. They
        # diverge whenever s11 did not come from that formula in the first
        # place - a waveguide port with a per-frequency modal reference is the
        # case that made it visible. One solve must produce one number.
        r = smith_mod.readout(self.result.zin[i], self.result.z0,
                              gamma=self.result.s11[i])
        ax.plot(np.real(g[i]), np.imag(g[i]), "*", markersize=13, zorder=7,
                label="best match {0:.4g} MHz".format(self.result.freq[i] / 1e6))
        ax.plot([0.0], [0.0], "+", markersize=9, zorder=6)

        ax.set_xlim(-1.15, 1.15)
        ax.set_ylim(-1.15, 1.15)
        ax.set_title(
            "Smith chart, normalised to z0 = {0:g} Ω\n"
            "best match {1:.4g} MHz: {2:.1f} {3} j{4:.1f} Ω  ·  VSWR {5:.2f}  ·  "
            "return loss {6:.1f} dB  ·  {7}".format(
                self.result.z0, self.result.freq[i] / 1e6,
                r["z_ohm"].real, "+" if r["z_ohm"].imag >= 0 else "-",
                abs(r["z_ohm"].imag), r["vswr"], r["return_loss_db"],
                r["reactance"]),
            fontsize=9)
        ax.legend(loc="upper left", fontsize=7, framealpha=0.85)
        return canvas

    def _plot_pattern(self, ff):
        fig, canvas = self._canvas()
        ax = fig.add_subplot(111, projection="polar")
        for phi, style, label in ((0.0, "-", "xz-plane (phi=0°)"), (90.0, "--", "yz-plane (phi=90°)")):
            theta, gain = ff.cut(phi)
            ax.plot(np.deg2rad(theta), gain, style, linewidth=2, label=label)
            # mirror the cut for the full circle when theta covers only 0..180
            if theta.max() <= 180.0:
                ax.plot(-np.deg2rad(theta), gain, style, linewidth=1, alpha=0.6)
        g, th, phv = ff.peak()
        ax.set_theta_zero_location("N")
        polar_spokes(ax)                # a line every 15 degrees
        ax.set_title(
            "{4} (dBi) at {0:.3f} GHz — peak {1:.2f} dBi @ θ={2:.0f}° φ={3:.0f}°".format(
                ff.freq / 1e9, g, th, phv, pattern_quantity(ff)
            ),
            fontsize=10,
        )
        ax.set_rmin(max(ff.gain.min(), g - 40.0))
        ax.legend(loc="lower left", fontsize=8)
        return canvas

    def _plot_polarization(self, ff):
        """Co/cross-polar, RHCP/LHCP and axial ratio, in the two principal cuts.

        One figure, three panels, no mode switch: the three views answer one
        question between them (is this antenna radiating the polarisation it
        was built for, and how cleanly?), and a switch would hide two of the
        three answers behind a control.
        """
        if not getattr(ff, "has_polarization", False):
            # A swept run can have a frequency with no finite far field (the
            # deck says so in its log). Say it here too, where the user looks.
            note = QtWidgets.QLabel(
                "No polarisation data at {0:.4g} MHz: this run has no usable "
                "field components at this frequency.".format(ff.freq / 1e6))
            note.setWordWrap(True)
            note.setAlignment(QtCore.Qt.AlignCenter)
            return note
        fig, canvas = self._canvas()
        # _canvas turns tight_layout on; three panels with legends BELOW the
        # polar axes need the hand-set margins at the end of this method.
        fig.set_tight_layout(False)
        co, cross, ref = ff.co_cross()
        rh, lh = ff.component_gain("rhcp"), ff.component_gain("lhcp")
        ar = ff.axial_ratio_db()
        g_pk, th_pk, ph_pk = ff.peak()
        i, j = np.unravel_index(int(np.argmax(ff.gain)), ff.gain.shape)
        # 40 dB under the peak, NOT the total pattern's own minimum: a crossed
        # dipole's total never drops 3 dB, and a floor taken from it would
        # clip the cross-polar trace this tab exists to show.
        floor = g_pk - 40.0

        def cut(arr, phi_deg):
            # The full circle through the pole: theta 0..180 at phi, then back
            # up the far side at phi + 180, plotted at negative angles.
            jj = int(np.argmin(np.abs(ff.phi - phi_deg)))
            off = np.abs((ff.phi - (phi_deg + 180.0) + 180.0) % 360.0 - 180.0)
            jo = int(np.argmin(off))
            if off[jo] > 1.0:
                # A grid with no column opposite this one (a two-cut pattern):
                # draw the half that exists rather than borrow a neighbour.
                return ff.theta, arr[:, jj]
            ang = np.concatenate([-ff.theta[::-1], ff.theta])
            return ang, np.concatenate([arr[::-1, jo], arr[:, jj]])

        cuts = ((0.0, "-", "φ=0°"), (90.0, "--", "φ=90°"))
        for k, (a, b, la, lb, title) in enumerate((
                (co, cross, "co", "cross", "Co / cross-polar (dBi)"),
                (rh, lh, "RHCP", "LHCP", "Circular (dBic)"))):
            ax = fig.add_subplot(1, 3, k + 1, projection="polar")
            for phi_deg, style, tag in cuts:
                ang, va = cut(np.maximum(a, floor), phi_deg)
                _, vb = cut(np.maximum(b, floor), phi_deg)
                ax.plot(np.deg2rad(ang), va, style, color="C0", linewidth=2,
                        label="{0}, {1}".format(la, tag))
                ax.plot(np.deg2rad(ang), vb, style, color="C3", linewidth=1.5,
                        label="{0}, {1}".format(lb, tag))
            ax.set_theta_zero_location("N")
            polar_spokes(ax)            # a line every 15 degrees
            ax.set_rmin(floor)
            ax.set_title(title, fontsize=9)
            ax.tick_params(labelsize=7)
            ax.legend(loc="lower center", bbox_to_anchor=(0.5, -0.32),
                      ncol=2, fontsize=7)
        ax = fig.add_subplot(1, 3, 3)
        for phi_deg, style, tag in cuts:
            ang, va = cut(ar, phi_deg)
            ax.plot(ang, va, style, color="C2", linewidth=2, label=tag)
        ax.axhline(3.0, color="#888888", linewidth=0.8, linestyle=":")
        ax.set_xlim(-180.0, 180.0)
        ax.set_ylim(0.0, 40.0)
        ax.set_xlabel("θ (deg)", fontsize=8)
        ax.set_title("Axial ratio (dB) — 0 = circular", fontsize=9)
        ax.tick_params(labelsize=7)
        ax.grid(True, alpha=0.3)
        ax.legend(loc="upper center", ncol=2, fontsize=7)
        capped = ar[i, j] >= AXIAL_RATIO_CAP_DB
        fig.suptitle(
            "{0:.3f} GHz — at the peak (θ={1:.0f}° φ={2:.0f}°): {3}\n"
            "cross-polar {4:.1f} dB below  ·  RHCP {5:.2f} / LHCP {6:.2f} dBic"
            "  ·  axial ratio {7}{8:.1f} dB ({9})".format(
                ff.freq / 1e9, th_pk, ph_pk, ref, co[i, j] - cross[i, j],
                rh[i, j], lh[i, j], "≥ " if capped else "", ar[i, j],
                "linear" if capped else ff.sense(i, j)),
            fontsize=9)
        fig.subplots_adjust(left=0.04, right=0.98, top=0.8, bottom=0.2,
                            wspace=0.3)
        return canvas

    #: The feed-axis choices of the Dish Feed tab: label, dishfeed's ``axis``.
    _DISH_AXES = (("the pattern's peak", "peak"), ("+X", "+x"), ("−X", "-x"),
                  ("+Y", "+y"), ("−Y", "-y"), ("+Z", "+z"), ("−Z", "-z"))
    #: f/D values the curves are drawn over: a deep prime-focus dish (0.25,
    #: rim at 90 degrees) to a shallow offset one (0.8).
    _DISH_FD = tuple(round(0.25 + 0.05 * k, 2) for k in range(12))

    def _plot_dishfeed(self, ff):
        """Spillover, illumination and aperture efficiency against f/D, and
        where on the feed to put the dish's focus (emstudio/post/dishfeed).

        Two controls and no more: the dish's f/D (the one number a builder
        knows about their dish) and which way the feed points (the pattern's
        peak unless told otherwise — a feed's peak IS its axis in every
        ordinary case, and the drop-down is for the squinted ones).
        """
        if not getattr(ff, "has_polarization", False):
            note = QtWidgets.QLabel(
                "No dish-feed figures at {0:.4g} MHz: this run has no usable "
                "field components at this frequency.".format(ff.freq / 1e6))
            note.setWordWrap(True)
            note.setAlignment(QtCore.Qt.AlignCenter)
            return note
        from emstudio.post import dishfeed

        holder = QtWidgets.QWidget(self)
        box = QtWidgets.QVBoxLayout(holder)
        box.setContentsMargins(0, 0, 0, 0)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Dish f/D:"))
        fd = QtWidgets.QDoubleSpinBox(holder)
        fd.setRange(0.25, 1.50)
        fd.setDecimals(2)
        fd.setSingleStep(0.05)
        # ⚠ ONE f/D and ONE axis for the whole dialog, not per frequency. The
        # pattern tabs build a fresh widget for every frequency the picker
        # lands on; with the values held in the widget, f/D 0.60 along +Z at
        # 10.25 GHz went back to 0.40 and "peak" at 10.5 GHz and the model
        # point vanished from the focus line (review, 2026-12-30).
        state = getattr(self, "_dish_state", None)
        if state is None:
            state = self._dish_state = {"fd": 0.40,   # the common prime-focus dish
                                        "axis": 0}    # the pattern's peak
        fd.setValue(state["fd"])
        fd.setKeyboardTracking(False)  # redraw on Enter / focus-out, not per digit
        row.addWidget(fd)
        row.addWidget(QtWidgets.QLabel("Feed points along:"))
        axis = QtWidgets.QComboBox(holder)
        for label, _key in self._DISH_AXES:
            axis.addItem(label)
        axis.setCurrentIndex(state["axis"])
        row.addWidget(axis)
        row.addStretch(1)
        box.addLayout(row)
        summary = QtWidgets.QLabel(holder)
        summary.setWordWrap(True)
        summary.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        box.addWidget(summary)
        fig, canvas = self._canvas()
        box.addWidget(canvas, 1)
        ax = fig.add_subplot(1, 1, 1)
        holder._canvas = canvas._canvas     # the figure, for gui_smoke
        holder._summary = summary
        holder._fd, holder._axis = fd, axis
        swept = {}                          # axis key -> the curves, computed once

        def redraw(*_):
            state["fd"], state["axis"] = fd.value(), axis.currentIndex()
            key = self._DISH_AXES[axis.currentIndex()][1]
            try:
                if key not in swept:
                    swept[key] = dishfeed.sweep(ff, self._DISH_FD, axis=key)
                one = dishfeed.efficiencies(ff, fd.value(), axis=key)
            except Exception as exc:                            # noqa: BLE001
                # Never a blank plot with no reason: say what the engine said.
                ax.clear()
                canvas._canvas.draw_idle()
                summary.setText("No dish-feed figures: {0}".format(exc))
                return
            rows = swept[key]
            x = [r["f_over_d"] for r in rows]
            ax.clear()
            ax.plot(x, [100 * r["spillover"] for r in rows], "--", color="C0",
                    marker="D", markersize=4, label="spillover")
            ax.plot(x, [100 * r["illumination"] for r in rows], "--",
                    color="C3", marker="^", markersize=5, label="illumination")
            ax.plot(x, [100 * r["aperture"] for r in rows], "-", color="k",
                    marker="s", markersize=5, linewidth=2,
                    label="aperture = spillover × illumination")
            # The feed's own match at this pattern's frequency, from the
            # run's sweep — shown beside the pattern's figures, never folded
            # into them (dishfeed.mismatch_efficiency says why).
            res = getattr(self, "result", None)
            match = None
            # ⚠ Several ports driven at once (a NEC-2 array): the result's
            # S11 is the FIRST port's alone, with every other port driving
            # too. Called "the feed's match" it was a wrong figure under a
            # right-looking name, so it is not shown, and the words say why.
            try:
                driven = int(((getattr(res, "meta", None) or {})
                              .get("excited_ports", 1)) or 1)
            except (TypeError, ValueError):
                driven = 1
            holder._driven = driven              # for gui_smoke
            if (driven <= 1 and res is not None
                    and getattr(res, "s11", None) is not None):
                try:
                    match = dishfeed.mismatch_efficiency(ff.freq, res.freq, res.s11)
                except Exception:                               # noqa: BLE001
                    match = None
            holder._match = match                # for gui_smoke
            if match is not None:
                ax.plot(x, [100 * match * r["aperture"] for r in rows], "-.",
                        color="C1", marker="o", markersize=4, linewidth=1.5,
                        label="aperture × the feed's match")
            ax.axvline(one["f_over_d"], color="#888888", linewidth=1.0,
                       linestyle=":")
            ax.plot([one["f_over_d"]], [100 * one["aperture"]], "o",
                    color="C2", markersize=9, zorder=5)
            ax.set_xlim(0.2, max(0.85, one["f_over_d"] + 0.05))
            ax.set_ylim(0.0, 100.0)
            ax.set_xlabel("dish f/D")
            ax.set_ylabel("efficiency (%)")
            ax.set_title("{0:.4g} GHz — this pattern as the feed of a "
                         "prime-focus dish".format(ff.freq / 1e9), fontsize=10)
            ax.grid(True, alpha=0.3)
            ax.legend(loc="lower center", ncol=2 if match is not None else 3,
                      fontsize=8)
            canvas._canvas.draw_idle()
            best = max(rows, key=lambda r: r["aperture"])
            pol = {"linear": "linear", "rhcp": "right-hand circular",
                   "lhcp": "left-hand circular"}[one["polarization"]]
            pc = one["phase_centre_m"] * 1e3
            where = ("{0:.1f} mm {1} the pattern's phase origin, along the "
                     "feed's axis".format(abs(pc), "in front of" if pc >= 0
                                          else "behind"))
            origin = (ff.meta or {}).get("phase_origin_mm")
            if origin is not None and key != "peak":
                sign = -1.0 if key[0] == "-" else 1.0
                i = "xyz".index(key[1])
                pt = list(origin)
                pt[i] += sign * pc
                where += " — the model point ({0:.1f}, {1:.1f}, {2:.1f}) mm".format(*pt)
            text = (
                "At f/D {fd:.2f} the dish's rim is {rim:.1f}° off the feed's "
                "axis.  Aperture efficiency {ap:.1f} % = spillover {sp:.1f} % "
                "× illumination {il:.1f} %;  the feed is {tp:.1f} dB down at "
                "the rim ({pol}).\n"
                "Put the dish's focus {where}.  This feed suits f/D "
                "{bfd:.2f} best ({bap:.1f} %).\n"
                "{matchline}"
                "Not in these figures: blockage by the feed and its struts, "
                "surface error, and the feed's own {notin}."
                .format(matchline=(
                    "The feed's match at this frequency: it reflects {rf:.1f} % "
                    "of the power offered and takes in {m:.1f} % ({mdb}), so "
                    "aperture × match = {am:.1f} %. The three figures above "
                    "describe the PATTERN and do not include this.{others}\n"
                    .format(
                        rf=100 * (1.0 - match), m=100 * match,
                        # no "-inf dB", no "-0.00 dB"
                        # under a millionth taken in is a port that is not
                        # connected, not a match worth a decibel figure
                        mdb=("total reflection" if match <= 1e-6 else
                             "{0:.2f} dB".format(min(0.0, 10 * np.log10(match)) + 0.0)),
                        am=100 * match * one["aperture"],
                        # with other ports in the model, what is not reflected
                        # is not all radiated by THIS feed
                        others=(" With other ports in the model, some of "
                                "what it takes in leaves by them: see the S "
                                "parameters."
                                if getattr(res, "s_others", None) else ""))
                    if match is not None else
                    "The feed's match is not shown: {0} ports are driven at "
                    "once in this run, and its S11 is the first port's "
                    "alone.\n".format(driven) if driven > 1 else
                    "The feed's match is not shown: the run's sweep has no "
                    "usable S11 at this pattern's frequency.\n"),
                        notin=("ohmic loss" if match is not None
                               else "loss and mismatch"),
                        fd=one["f_over_d"], rim=one["rim_deg"],
                        ap=100 * one["aperture"], sp=100 * one["spillover"],
                        il=100 * one["illumination"], tp=one["taper_db"],
                        pol=pol, where=where, bfd=best["f_over_d"],
                        bap=100 * best["aperture"]))
            if one["behind"] < 0.002:
                # Either a feed with a perfect front-to-back ratio or — far
                # more often — a waveguide-fed openEMS run, whose far-field
                # box is cut at the port plane and records nothing behind it.
                text += ("\nAlmost no power was recorded behind the feed. If "
                         "this is a waveguide-fed openEMS model that is the "
                         "recording box, not the feed: its back lobe is "
                         "missing, and the spillover reads slightly high.")
            backend = str((getattr(getattr(self, "result", None), "meta", None)
                           or {}).get("backend", "")).lower()
            if backend == "palace":
                # The focus position stands on the sense of the solver's
                # far-field phase. openEMS's and NEC-2's are each pinned by a
                # source of known position; Palace's has no such live check.
                text += ("\nOn a Palace run the SIDE the focus lies on is not "
                         "yet checked against a known feed: confirm it on one "
                         "before building to it.")
            if not one.get("phase_centre_found", True):
                # The engine searched 64 wavelengths either side of the
                # pattern's origin and the best point was still the edge of
                # that window: what it returned is the edge, not the feed.
                text = ("⚠ The feed's phase centre was NOT found within 64 "
                        "wavelengths of the pattern's phase origin, so the "
                        "focus position and the efficiencies below are not "
                        "this feed's. Check the feed axis.\n" + text)
            summary.setText(text)

        fd.valueChanged.connect(redraw)
        axis.currentIndexChanged.connect(redraw)
        redraw()
        return holder

    # -- export ---------------------------------------------------------------
    def _maybe_pro_hint(self, layout, result):
        try:
            vswr_min = float(result.vswr().min())
        except Exception:                                       # noqa: BLE001
            return
        # AUDITED 2026-08-24 (except-ImportError sweep, litz-class). Presence
        # probe, not a computation: present == owned, absent == free tier,
        # and this boolean feeds ONLY legal.pro_hint_applies — no number
        # changes on either branch. The except branch is the NORMAL path
        # (every free install; every gui_smoke run, which constructs this
        # dialog without pro/ on sys.path), and the policy is FAST-gated for
        # BOTH values in tests/validation/pro_teaser.py. Worst case: a Pro
        # overlay broken enough to raise ImportError from its own __init__
        # is treated as free tier and sees the one-line teaser — cosmetic.
        # NOTE: this False assignment is executed-but-unasserted — no test
        # asserts the teaser QLabel actually appears; only pro_teaser's
        # direct legal.pro_hint_applies calls carry the policy, so a
        # pro_installed = True mutant here would pass every gate.
        try:                            # present == owned; absent == free tier
            import emstudio_pro                                 # noqa: F401
            pro_installed = True
        except ImportError:
            pro_installed = False
        from emstudio import legal

        # VSWR_ACCEPT is passed in: this dialog owns the threshold it draws.
        if not legal.pro_hint_applies(vswr_min, pro_installed, VSWR_ACCEPT):
            return

        hint = QtWidgets.QLabel(legal.PRO_TEASER_MATCHING)
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #6a6a6a;")   # quieter than the thin-wire warning
        layout.addWidget(hint)

    def _export_touchstone(self):
        """Export the highest-order Touchstone this solve actually completed.

        The order is decided by the DATA, not by the user: a single-excitation
        run gives one column of the S-matrix, so it exports .s1p even though it
        knows S21. Offering .s2p there would be offering a file we would then
        have to invent S12 and S22 for.
        """
        n = self.result.max_complete_ports()
        ext = "s%dp" % n
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export Touchstone",
            os.path.expanduser("~/port_1." + ext),
            "Touchstone %d-port (*.%s)" % (n, ext),
        )
        if not path:
            return
        try:
            written = self.result.write_touchstone(path)
        except ValueError as exc:                     # nothing can reach this
            QtWidgets.QMessageBox.warning(self, "EMStudio", str(exc))
            return

        msg = "Saved " + path
        # Say WHY it is 1-port while an S21 curve is plotted right there, or
        # the export looks like it dropped data the user can see.
        missing = self.result.missing_s_terms(written + 1)
        if written == 1 and self.result.s_others:
            msg += ("\n\nThis is a 1-port file. The solve excited one port, "
                    "which gives S11 and the transmission terms plotted here "
                    "but not %s — a full %d-port Touchstone needs an "
                    "excitation per port."
                    % (", ".join("S%d%d" % t for t in missing), written + 1))
        QtWidgets.QMessageBox.information(self, "EMStudio", msg)

    def _show_in_3d(self):
        """Write result VTUs into the workdir and load them into the 3D viewport."""
        import os

        if not _in_freecad() and viewer is not None:
            return self._show_in_viewer()
        import FreeCAD

        from emstudio.post import vtk_out

        workdir = self.result.meta.get("workdir", "")
        if not workdir or not os.path.isdir(workdir):
            import tempfile

            workdir = tempfile.mkdtemp(prefix="emstudio_vis_")
        # ⚠ The balloon goes on the model the result CAME FROM (1.18.0, the
        # owner's ruling), which is not always the active document: with two
        # models open, a balloon pressed from the first one's results landed
        # on the second, sized and centred on the wrong geometry. That
        # document is also made the active one, so the press shows what it
        # drew. Its document closed (or a window that was never told): the
        # active document, as before.
        origin = self._origin_analysis()
        doc = None
        if origin is not None:
            doc = origin.Document
            try:
                FreeCAD.setActiveDocument(doc.Name)
            except Exception:                                # noqa: BLE001
                pass
        doc = doc or FreeCAD.ActiveDocument or FreeCAD.newDocument()
        created = []
        ff = None          # the post-try check reads this; keep it bound
        want_scrubber = False
        try:
            # The pattern the user is LOOKING AT, not the best-match one. This
            # read self.result.farfield, which is pinned to the resonance, so
            # scrolling the picker to 40 MHz and pressing "Show in 3D View"
            # silently added a balloon for a different frequency — with the
            # right frequency in its own label, so nothing looked wrong.
            ff = self._selected_farfield()
            # theta MATTERS TOO. This gate only ever checked phi, so a
            # single-theta cut sailed through and write_pattern_vtu produced a
            # VTU with points and no cells: an overlay that appears in the tree
            # and draws nothing (2026-08-05). The writer now refuses such a
            # grid; catch that and SAY SO rather than leaving a dead object.
            if ff is not None and ff.phi.size > 4 and ff.theta.size > 1:
                # Sit the balloon ON the antenna and size it to the model. The
                # far field is referenced to the SOLVER's origin, which for a
                # structure built from x=0 is one END of it, so an origin-drawn
                # balloon hangs off the edge of its own geometry. Only the draw
                # position moves; the directions shown are unchanged.
                # Measure the ANTENNA THIS RESULT CAME FROM, not the whole
                # document. A second analysis or a leftover body would
                # otherwise move the balloon off its own radiator.
                # meta carries the analysis LABEL (a string), not the object —
                # resolve it, or this silently falls back to the whole document
                # and looks like it worked.
                geo = []
                label = self.result.meta.get("analysis")
                ana = origin
                if ana is None and label:
                    from emstudio.objects import query
                    for cand in query.find_analyses(doc):
                        if cand.Label == label:
                            ana = cand
                            break
                if ana is not None:
                    try:
                        geo = vtk_out.analysis_geometry(ana)
                    except Exception:                    # noqa: BLE001
                        geo = []
                centre, extent = vtk_out.geometry_extent_mm(geo or doc.Objects)
                p = vtk_out.write_pattern_vtu(
                    ff, os.path.join(workdir, "pattern3d.vtu"),
                    radius_mm=(vtk_out.auto_radius_mm(extent) if extent else 100.0),
                    center_mm=(centre or (0.0, 0.0, 0.0)),
                    step_deg=DRAW_STEP_DEG)
                # Semi-transparent: the balloon now ENCLOSES the antenna, so
                # an opaque one would hide the very geometry it describes.
                balloon = vtk_out.show_in_freecad(
                    p, "Pattern balloon @ {0:.3f} GHz".format(ff.freq / 1e9),
                    doc, transparency=55)
                created.append(balloon.Label)
                # ...with its frame: the theta / phi rings and the axes, at
                # the peak's radius (one per place, reused on a second press).
                frame = vtk_out.show_pattern_frame(
                    doc, centre or (0.0, 0.0, 0.0),
                    vtk_out.auto_radius_mm(extent) if extent else 100.0)
                if frame is not None and frame.Label not in created:
                    created.append(frame.Label)
                # Remember it: from here on the balloon FOLLOWS the picker
                # live (AJ, 2026-08-06 — scrolling the solved frequencies
                # should update the 3-D view, not need another button press).
                self._balloon = balloon
                self._balloon_ctx = (p, centre or (0.0, 0.0, 0.0),
                                     extent)
                # ...and with a band to scrub, a floating slider appears on
                # the viewport itself. It routes through _select_frequency
                # while this dialog lives (tabs + cursors + balloon all
                # move) and keeps driving the balloon alone after close.
                want_scrubber = len(getattr(self, "_farfields", [])) >= 2
            cur = self._selected_currents() or getattr(self.result, "currents", None)
            if cur is not None:
                # The SELECTED frequency's currents, and live-follow: like the
                # balloon, the overlay re-reads its VTU when the scrub moves,
                # so the wire colours and the balloon always show the same
                # point in the sweep.
                p = vtk_out.write_currents_vtu(cur, os.path.join(workdir, "currents.vtu"))
                obj = vtk_out.show_in_freecad(
                    p, "Wire currents @ {0:.3f} GHz".format(
                        float(cur.get("freq", 0.0)) / 1e9), doc)
                created.append(obj.Label)
                self._currents_obj = obj
                self._currents_path = p
            # The floating scrubber comes AFTER the currents overlay so it
            # can carry BOTH: while this dialog lives it routes through
            # _select_frequency (tabs + cursors + balloon + wire colours all
            # move); after close it keeps scrubbing balloon AND currents.
            if want_scrubber:
                alls = list(getattr(self.result, "currents_all", None) or [])
                cur_ctx = None
                if len(alls) >= 2 and getattr(self, "_currents_obj", None) is not None:
                    cur_ctx = (alls, self._currents_obj, self._currents_path)
                BalloonScrubber.show_for(
                    self._farfields, self._ff_index, balloon,
                    self._balloon_ctx, on_change=self._select_frequency,
                    currents_ctx=cur_ctx)
            nf = getattr(self.result, "nearfield", None)
            if nf is not None:
                p = vtk_out.write_field_plane_vtu(nf, os.path.join(workdir, "nearfield.vtu"))
                created.append(vtk_out.show_in_freecad(p, "Near-field |E| plane", doc).Label)
        except vtk_out.PatternGridError as exc:
            # Not a crash: the pattern genuinely cannot be drawn as a balloon.
            # Explain it and still show whatever else IS drawable.
            QtWidgets.QMessageBox.warning(
                self, "EMStudio — no 3-D pattern",
                "{0}\n\nAnything else the run produced (wire currents, "
                "near field) has still been added.".format(exc))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "EMStudio", "3D view failed: {0}".format(exc))
            return
        if ff is not None and (ff.phi.size <= 4 or ff.theta.size <= 1):
            QtWidgets.QMessageBox.warning(
                self, "EMStudio — no 3-D pattern",
                "This run's far field is a single cut ({0} theta x {1} phi), "
                "not a full-sphere grid, so a 3-D balloon cannot be built "
                "from it.\n\nUse the Pattern tab for the 2-D polar plot, or "
                "re-run with a full-sphere pattern.".format(
                    ff.theta.size, ff.phi.size))
        if created:
            try:
                import FreeCADGui

                FreeCADGui.SendMsgToActiveView("ViewFit")
            except Exception:
                pass
            QtWidgets.QMessageBox.information(
                self, "EMStudio",
                "Added to the 3D view:\n• " + "\n• ".join(created) +
                "\n\nRotate/zoom/pan with normal FreeCAD navigation. Color scale: "
                "select the object and adjust in its view properties.")
        else:
            QtWidgets.QMessageBox.information(
                self, "EMStudio",
                "No 3D-viewable results in this run (need a full-sphere pattern, "
                "currents, or a near-field plane).")

    def _show_in_viewer(self):
        """``_show_in_3d`` with no FreeCAD, into the handed-over ``viewer``:
        the same files, written by the same calls into the same folder with
        the same framing and labels, the balloon as transparent (55 %). One
        set at a time — a second press REPLACES the first: this view has no
        tree to delete an old overlay from, and a stack of balloons from
        earlier presses would hide the one being looked at."""
        import tempfile

        from emstudio.post import vtk_out

        v = viewer
        workdir = self.result.meta.get("workdir", "")
        if not workdir or not os.path.isdir(workdir):
            workdir = tempfile.mkdtemp(prefix="emstudio_vis_")
        v.clear()
        self._in_viewer = True
        self._balloon = self._currents_obj = None
        created = []
        ff = None
        want_scrubber = False
        try:
            ff = self._selected_farfield()          # the picked one, as _show_in_3d
            if ff is not None and ff.phi.size > 4 and ff.theta.size > 1:
                centre, extent = v.framing()
                p = vtk_out.write_pattern_vtu(
                    ff, os.path.join(workdir, "pattern3d.vtu"),
                    radius_mm=(vtk_out.auto_radius_mm(extent) if extent else 100.0),
                    center_mm=(centre or (0.0, 0.0, 0.0)),
                    step_deg=DRAW_STEP_DEG)
                label = "Pattern balloon @ {0:.3f} GHz".format(ff.freq / 1e9)
                self._balloon = v.show(p, label, transparency=55)
                created.append(label)
                # its frame (rings + axes), where the view can draw one
                if hasattr(v, "frame"):
                    v.frame(centre or (0.0, 0.0, 0.0),
                            vtk_out.auto_radius_mm(extent) if extent else 100.0)
                self._balloon_ctx = (p, centre or (0.0, 0.0, 0.0), extent)
                want_scrubber = len(getattr(self, "_farfields", [])) >= 2
            cur = self._selected_currents() or getattr(self.result, "currents", None)
            if cur is not None:
                p = vtk_out.write_currents_vtu(cur, os.path.join(workdir, "currents.vtu"))
                label = "Wire currents @ {0:.3f} GHz".format(float(cur.get("freq", 0.0)) / 1e9)
                self._currents_obj = v.show(p, label)
                self._currents_path = p
                created.append(label)
            if want_scrubber:
                alls = list(getattr(self.result, "currents_all", None) or [])
                cur_ctx = None
                if len(alls) >= 2 and self._currents_obj is not None:
                    cur_ctx = (alls, self._currents_obj, self._currents_path)
                v.scrub(self._farfields, self._ff_index, self._select_frequency,
                        _viewer_retarget(self._balloon, self._balloon_ctx,
                                         self._farfields, cur_ctx))
            nf = getattr(self.result, "nearfield", None)
            if nf is not None:
                p = vtk_out.write_field_plane_vtu(nf, os.path.join(workdir, "nearfield.vtu"))
                v.show(p, "Near-field |E| plane")
                created.append("Near-field |E| plane")
        except vtk_out.PatternGridError as exc:
            QtWidgets.QMessageBox.warning(
                self, "EMStudio — no 3-D pattern",
                "{0}\n\nAnything else the run produced (wire currents, "
                "near field) has still been added.".format(exc))
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "EMStudio", "3D view failed: {0}".format(exc))
            return
        if ff is not None and (ff.phi.size <= 4 or ff.theta.size <= 1):
            QtWidgets.QMessageBox.warning(
                self, "EMStudio — no 3-D pattern",
                "This run's far field is a single cut ({0} theta x {1} phi), "
                "not a full-sphere grid, so a 3-D balloon cannot be built "
                "from it.\n\nUse the Pattern tab for the 2-D polar plot, or "
                "re-run with a full-sphere pattern.".format(
                    ff.theta.size, ff.phi.size))
        if created:
            v.fit()
            QtWidgets.QMessageBox.information(
                self, "EMStudio",
                "Added to the 3D view:\n• " + "\n• ".join(created) +
                "\n\nRotate with the left mouse button dragged, zoom with the wheel; "
                "each overlay is coloured by its own scale.")
        else:
            QtWidgets.QMessageBox.information(
                self, "EMStudio",
                "No 3D-viewable results in this run (need a full-sphere pattern, "
                "currents, or a near-field plane).")

    def _save_report(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save PDF report", os.path.expanduser("~/antenna_report.pdf"),
            "PDF (*.pdf)",
        )
        if not path:
            return
        try:
            from emstudio.report import antenna_report

            antenna_report(self.result, path,
                           title=self.result.meta.get("analysis", "Antenna Analysis"))
            QtWidgets.QMessageBox.information(self, "EMStudio", "Saved report:\n" + path)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "EMStudio", "Report failed: {0}".format(exc))
