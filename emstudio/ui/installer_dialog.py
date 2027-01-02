# SPDX-License-Identifier: LGPL-2.1-or-later
"""Guided solver installer — the first-run / Detect Solvers wizard.

Shows every backend with its detection status, the ONE sudo apt line that
covers all missing packages and build prerequisites (copy button — EMStudio
never runs sudo itself), and a Build button per missing source-built backend
that runs the no-sudo build recipe (``emstudio.setup.solvers.run_build``) in
a background thread with the compiler output streamed into the dialog.
Prerequisites are preflighted BEFORE any compile starts.

On native Windows the from-source build buttons are replaced by the per-backend
guidance from ``WINDOWS_HINTS`` — except backends whose upstream publishes real
prebuilt Windows binaries, which get an Install button instead
(``solvers.run_win_install``: stdlib download + extract, per-user, no admin).

Every row also says WHERE its path came from ("found via" your saved path /
the EMSTUDIO_<KEY> variable / PATH / a standard folder) and carries a
Browse… / Clear pair: the path field a user asked for (GitHub issue,
2026-10-21). A pick is CHECKED before anything is saved
(``solvers.check_path``, off the GUI thread) and only a passing check is
written; detection never writes a preference.
"""

from __future__ import annotations

import os
import threading
import time

try:
    from FreeCAD import Console
except ImportError:
    from emstudio.ui.run_gui import Console     # the run code's own fallback
try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    # ``PySide`` is FreeCAD's own wrapper module; outside FreeCAD the same
    # names come from PySide6. Inside FreeCAD the try always succeeds.
    from PySide6 import QtCore, QtGui, QtWidgets

from emstudio.ui import enter_keys
from emstudio.setup import solvers

#: preference flag so the first-run popup fires only once
_FIRST_RUN_FLAG = "InstallerFirstRunShown"

#: Room kept free around the dialog, (width, height) in pixels: resize()
#: sets the CLIENT area, and the window manager adds a title bar (~30 px)
#: and borders outside it, so a client exactly as tall as the usable screen
#: would still push the frame's bottom edge — the Close button — off it.
_FRAME_ALLOWANCE = (40, 60)


def fit_into(avail_w, avail_h, width, height):
    """``(width, height)`` shrunk, never grown, to fit a usable screen area
    of ``avail_w`` x ``avail_h`` less the frame allowance. Pure, so a gate
    can test it for screens the offscreen platform does not have."""
    return (max(1, min(width, avail_w - _FRAME_ALLOWANCE[0])),
            max(1, min(height, avail_h - _FRAME_ALLOWANCE[1])))


def fit_size(widget, width, height):
    """``(width, height)`` clamped to the screen ``widget`` will open on —
    its parent's screen (FreeCAD's main window), else the primary one. The
    USABLE area (``availableGeometry``: the taskbar/dock excluded), as
    results_dialog measures it."""
    screen = None
    ref = widget.parentWidget() or widget
    getter = getattr(ref, "screen", None)       # Qt 5.14+
    if getter is not None:
        try:
            screen = getter()
        except Exception:                      # noqa: BLE001 — older binding
            screen = None
    if screen is None:
        screen = QtGui.QGuiApplication.primaryScreen()
    if screen is None:                         # no screen at all: unclamped
        return width, height
    avail = screen.availableGeometry()
    return fit_into(avail.width(), avail.height(), width, height)


class SolverInstallerDialog(QtWidgets.QDialog):
    #: Every dialog made that may still have a build running behind it
    #: (Close only puts a dialog away) — see ``__new__``.
    _with_a_build = []

    def __new__(cls, *args, **kwargs):
        """The SAME dialog again while a build it started is still running.

        Until 2026-11-25 every opening of Solver Setup made a new dialog. A
        source build started in one and put away with Close ran on behind
        it, and the next Solver Setup knew nothing of it: no progress, no
        Abort for it, and Build… on the same solver started a second build
        into the same folder. Now ``SolverInstallerDialog(parent)`` hands
        back the dialog that holds the build — its log and its Abort with it
        — and ``__init__`` leaves it as it is. With no build running a new
        dialog is made, as before (it detects afresh).

        Here, in the class, and not in an opener function: every caller —
        the workbench's command, another program's menu — opens this
        dialog as ``SolverInstallerDialog(parent=…).exec()``, and each
        would have had to be changed, and kept changed."""
        live = []
        for d in cls._with_a_build:
            try:
                if type(d) is cls and d._busy_key:
                    live.append(d)
            except RuntimeError:        # its window is gone, and it with it
                pass
            except AttributeError:      # (never finished its __init__)
                pass
        cls._with_a_build[:] = [d for d in cls._with_a_build
                                if d in live or type(d) is not cls]
        if live:
            return live[0]
        return super().__new__(cls, *args, **kwargs)

    def __init__(self, parent=None):
        if getattr(self, "_built", False):
            return          # the dialog a running build lives in, come back
        super().__init__(parent)
        enter_keys.guard(self)      # Enter never presses a merely focused button
        self._built = True
        type(self)._with_a_build.append(self)
        self._is_win = os.name == "nt"
        self.setWindowTitle("EMStudio — Solver Setup")
        # 1400 x 760 since the path column (Browse… / Clear), the "found
        # via ..." status and the openEMS-python row joined the table: at
        # the old 760 x 620 the Details column — the path in use — was
        # squeezed to a sliver and the table showed six of its nine rows
        # (rendered offscreen and looked at, 2026-10-25). One row per
        # solver, nothing wrapped; below this the table scrolls instead.
        # ⚠ A TARGET, clamped to the screen (fit_size): Qt never shrinks a
        # dialog to fit (measured in review, 2026-10-25: offscreen, on an
        # 800 x 600 screen, an unclamped dialog kept 1400 x 760), so on a
        # 1366 x 768 laptop, or 1920 x 1080 at Windows' 150 % (1280 x 720
        # usable), it would open partly off-screen with the log and the
        # Re-detect / Close buttons out of reach. The old 760 x 620 fitted.
        self.resize(*fit_size(self, 1400, 760))
        self._job = None
        self._busy_key = None
        self._state = None  # {"done", "error", "lines"} while a build runs

        layout = QtWidgets.QVBoxLayout(self)
        if self._is_win:
            intro_text = (
                "EMStudio drives open-source solvers as separate programs. "
                "This window shows which are installed. Backends with an "
                "Install button download the official prebuilt Windows binaries "
                "for you (per-user, no admin rights). For the rest, see Details "
                "/ the Report view{0}.".format(
                    solvers.wsl2_clause(" — or ")
                    and solvers.wsl2_clause(" — or ") + " for the complete toolchain"))
        else:
            intro_text = (
                "EMStudio drives open-source solvers as separate programs. "
                "This wizard finds them, gives you ONE copy-paste command for the "
                "packages that need sudo, and builds the from-source backends for "
                "you (no sudo needed for the builds).")
        intro = QtWidgets.QLabel(intro_text, self)
        intro.setWordWrap(True)
        layout.addWidget(intro)

        # Column 3 stays the install/build ACTION (gui_smoke and the
        # simulated-Windows check read it there); the path pair is column 4.
        self.table = QtWidgets.QTableWidget(0, 5, self)
        self.table.setHorizontalHeaderLabels(
            ["Backend", "Status", "Details", "", "Your path"])
        self.table.horizontalHeader().setStretchLastSection(False)
        for col in (0, 1, 3, 4):
            self.table.horizontalHeader().setSectionResizeMode(
                col, QtWidgets.QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(
            2, QtWidgets.QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        # A path too long for its cell keeps BOTH ends — the folder it
        # starts in and the program + version it ends with — and loses the
        # middle; the full text is in the tooltip.
        self.table.setTextElideMode(QtCore.Qt.ElideMiddle)
        # The table outweighs the log: it is what the window is for, and
        # the log is empty until a build, an install or a path is checked.
        layout.addWidget(self.table, 3)

        # apt one-liner + guided builds are Linux-only; hidden entirely on Windows
        self.apt_row_widget = QtWidgets.QWidget(self)
        apt_row = QtWidgets.QHBoxLayout(self.apt_row_widget)
        apt_row.setContentsMargins(0, 0, 0, 0)
        self.apt_edit = QtWidgets.QLineEdit(self)
        self.apt_edit.setReadOnly(True)
        self.apt_edit.setPlaceholderText("(nothing missing that apt can provide)")
        self.pkg_label = QtWidgets.QLabel("sudo step:", self)
        apt_row.addWidget(self.pkg_label)
        apt_row.addWidget(self.apt_edit, 1)
        self.copy_btn = QtWidgets.QPushButton("Copy", self)
        self.copy_btn.setToolTip(
            "Copy the apt command — run it in a terminal, then Re-detect. "
            "EMStudio never runs sudo itself.")
        self.copy_btn.clicked.connect(self._copy_apt)
        apt_row.addWidget(self.copy_btn)
        layout.addWidget(self.apt_row_widget)

        # The solver time limit (1.18.0). Every solver used to be stopped at
        # a fixed figure nobody could see or change — 4 h for openEMS and
        # NEC-2, 1 h for Palace, Elmer and FastHenry — and a run stopped
        # there was lost (a legitimate 4.3 h openEMS run was, 2026-12-29).
        # One limit now, 24 h unless changed here; 0 = never. Saved as it is
        # changed: this window has no OK to wait for.
        from emstudio.solvers import base as _base

        limit_row = QtWidgets.QHBoxLayout()
        limit_row.addWidget(QtWidgets.QLabel("Stop a solver after", self))
        self.limit_spin = QtWidgets.QDoubleSpinBox(self)
        self.limit_spin.setDecimals(1)
        self.limit_spin.setRange(0.0, _base.SOLVE_LIMIT_MAX_H)
        self.limit_spin.setSingleStep(1.0)
        self.limit_spin.setSuffix(" hours")
        self.limit_spin.setSpecialValueText("never")       # shown at 0
        self.limit_spin.setToolTip(
            "How long one solver run may take before EMStudio stops it. "
            "A run stopped here is lost, so set it longer than your longest "
            "run: 24 hours unless you change it, 0 for no limit at all. "
            "Cancel stops a run at any time, whatever this says.")
        self.limit_spin.setValue(_base.solve_limit_hours())
        self.limit_spin.setKeyboardTracking(False)          # not per keystroke
        self.limit_spin.valueChanged.connect(self._save_limit)
        limit_row.addWidget(self.limit_spin)
        self.limit_note = QtWidgets.QLabel("", self)
        limit_row.addWidget(self.limit_note, 1)
        layout.addLayout(limit_row)
        self._show_limit_note()

        self.log = QtWidgets.QPlainTextEdit(self)
        self.log.setReadOnly(True)
        self.log.setFont(QtGui.QFont("Monospace"))
        self.log.setMaximumBlockCount(5000)
        self.log.setPlaceholderText("Build output appears here…")
        layout.addWidget(self.log, 2)

        if self._is_win:
            # No apt line on Windows. The log pane STAYS: guided installs
            # stream their download/extract progress into it.
            self.apt_row_widget.setVisible(False)

        buttons = QtWidgets.QHBoxLayout()
        self.redetect_btn = QtWidgets.QPushButton("Re-detect", self)
        self.redetect_btn.clicked.connect(self.refresh)
        buttons.addWidget(self.redetect_btn)
        self.abort_btn = QtWidgets.QPushButton("Abort build", self)
        self.abort_btn.setEnabled(False)
        self.abort_btn.clicked.connect(self._abort)
        self.abort_btn.setVisible(not self._is_win)  # no builds on Windows
        buttons.addWidget(self.abort_btn)
        buttons.addStretch(1)
        close_btn = QtWidgets.QPushButton("Close", self)
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        # ⚠ No button in Solver Setup is auto-default (found 11-21): nothing
        # here is typed and submitted, detection reruns by itself, and every
        # button is a deliberate action — so Enter presses nothing. Qt's own
        # pick was Copy (greyed once apt has nothing to provide, and a greyed
        # default presses nothing), and a click focuses a push button (Linux,
        # Windows), so Enter after Build… or Install… asked again — where a
        # second Enter answered Yes on the Windows/KDE button order (the
        # questions now default to No). The row buttons _populate makes set
        # this where they are made.
        for b in (self.copy_btn, self.redetect_btn, self.abort_btn, close_btn):
            b.setAutoDefault(False)
        layout.addLayout(buttons)

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._poll)
        # a build left running behind this dialog stops with the application
        app = QtWidgets.QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._stop_for_quit)
        # Detection runs OFF the GUI thread and reports back through this one.
        self._detect = None
        self._detect_timer = QtCore.QTimer(self)
        self._detect_timer.timeout.connect(self._poll_detect)
        # A sweep asked for while one is running (a save landing mid-sweep)
        # is not dropped: it runs when the current one lands, because that
        # one may have read the preferences BEFORE the save.
        self._again = False
        # The path field: a Browse… pick is CHECKED off the GUI thread (the
        # check runs the solver, or a python import, or OpenFOAM's probe —
        # up to a minute on a cold Windows disk) and reported back here.
        self._check = None
        self._check_timer = QtCore.QTimer(self)
        self._check_timer.timeout.connect(self._poll_check)
        self._last_plan = None   # the sweep shown, to restore after a refusal
        self._rows = []          # row -> key (a backend key or the python's)
        self._in_use = {}        # key -> path in use (start folder for Browse)
        self._path_buttons = {}  # key -> (Browse…, Clear)

        self.refresh()

    # -- table ---------------------------------------------------------------

    def refresh(self):
        """Start a detection sweep. Returns immediately; the table fills later.

        ⚠ THIS MUST NOT BLOCK. Detection is real work — every backend's
        version probe is a subprocess, WSL is queried, and OpenFOAM's
        discovery deliberately RUNS a solver to find out whether function
        objects work. Done inline it was seconds of frozen GUI, and because
        __init__ calls it the freeze happened BEFORE the window painted: the
        dialog appeared to take forever to open and FreeCAD went
        "Not Responding" (AJ, 2026-08-13).

        Callers may treat this as fire-and-forget: `_poll_detect` populates
        the table when the sweep lands. Tests must wait for a non-empty
        table rather than reading it straight after construction.
        """
        if self._detect is not None and not self._detect["done"]:
            self._again = True           # one sweep at a time; run it after
            return
        state = {"done": False, "error": None, "plan": None, "py": ("", ""),
                 "grid": None}
        self._detect = state
        self._set_detecting()

        def work():
            try:
                # OpenFOAM discovery caches its runtime probe (it RUNS a
                # solver); every refresh here is a moment the user expects a
                # fresh look — dialog open, Re-detect, and the tail of an
                # install. Clearing it is WHY this is slow, so it belongs on
                # the worker, not on the way in.
                solvers.openfoam_clear_cache()
                plan = solvers.install_plan()
                # openEMS's PYTHON, for its own row. Handed the openEMS
                # result this sweep already has, so the binary is not
                # probed twice.
                oems = [i for i in plan["found"]
                        + [m["info"] for m in plan["missing"]]
                        if i.backend.key == "openems"]
                state["py"] = solvers.openems_python_info(
                    openems=oems[0] if oems else None)
                # ElmerGrid's words for the Elmer row (where every Elmer run
                # takes its mesh converter from), found HERE: they search
                # PATH, which can stall on an unreachable network folder,
                # and the GUI thread must not (review, 2026-11-11).
                elm = [i for i in plan["found"] if i.backend.key == "elmer"]
                state["grid"] = solvers.elmergrid_note(elm[0]) if elm else None
                state["plan"] = plan
            except Exception as exc:      # noqa: BLE001 — surfaced in the table
                state["error"] = exc
            finally:
                state["done"] = True

        threading.Thread(target=work, daemon=True).start()
        self._detect_timer.start(100)

    def _set_detecting(self):
        """Placeholder while the sweep runs — never an empty-looking table."""
        self.redetect_btn.setEnabled(False)
        self.table.setRowCount(1)
        self._rows = []
        self._path_buttons = {}
        for col in range(self.table.columnCount()):
            self.table.setCellWidget(0, col, None)
            self.table.setItem(0, col, QtWidgets.QTableWidgetItem(""))
        self.table.setItem(0, 0, QtWidgets.QTableWidgetItem("Detecting…"))
        self.table.setItem(0, 2, QtWidgets.QTableWidgetItem(
            "Probing for installed solvers — this runs each one to check it "
            "actually works, so it takes a few seconds."))

    def _poll_detect(self):
        state = self._detect
        if state is None or not state["done"]:
            return
        self._detect_timer.stop()
        # A build/install owns the button while it runs; do not steal it back.
        self.redetect_btn.setEnabled(not self._busy_key)
        if self._again:
            # A save landed while this sweep ran; it may predate the save.
            self._again = False
            self.refresh()
            return
        if state["error"] is not None:
            self.table.setRowCount(1)
            self.table.setItem(0, 0, QtWidgets.QTableWidgetItem("detection failed"))
            self.table.setItem(0, 2, QtWidgets.QTableWidgetItem(str(state["error"])))
            Console.PrintError(
                "EMStudio: solver detection failed: {0}\n".format(state["error"]))
            return
        self._last_plan = (state["plan"], state["py"], state["grid"])
        self._populate(state["plan"], state["py"], state["grid"])

    def row_of(self, key):
        """The table row showing ``key`` (a backend key, or
        ``solvers.OPENEMS_PYTHON_KEY``), or -1."""
        return self._rows.index(key) if key in self._rows else -1

    def _populate(self, plan, py=("", ""), grid=None):
        """Fill the table from an already-computed plan. GUI thread only.

        ``py`` is ``solvers.openems_python_info()``'s answer, shown on its
        own row under openEMS. ``grid`` is ``solvers.elmergrid_note()``'s
        answer for the found ElmerSolver (where ElmerGrid comes from), shown
        on the Elmer row; None asks it here.
        """
        rows = [(info, None) for info in plan["found"]]
        rows += [(m["info"], m) for m in plan["missing"]]
        rows.sort(key=lambda r: list(solvers.BACKENDS).index(r[0].backend.key))
        self._rows = [info.backend.key for info, _m in rows]
        self._in_use = {info.backend.key: info.path for info, _m in rows}
        self._path_buttons = {}
        # macOS gets a brew line, Linux an apt line; install_plan() guarantees
        # at most one is non-empty, so a Mac never sees a sudo apt command.
        pkg_line = plan.get("brew_line") or plan["apt_line"]
        self.pkg_label.setText("brew step:" if plan.get("brew_line")
                               else "sudo step:")
        self.apt_edit.setText(pkg_line)
        self.copy_btn.setEnabled(bool(pkg_line))

        self.table.setRowCount(len(rows))
        for i, (info, miss) in enumerate(rows):
            b = info.backend
            elmer_lead = ""
            self.table.setCellWidget(i, 4, self._path_cell(b.key))
            enter_keys.guard(self)    # a cell widget reaches the dialog as no event: read again
            self.table.setItem(i, 0, QtWidgets.QTableWidgetItem(b.label))
            # WHERE a found path came from, on the Status cell: the
            # question a user with two installs (or a saved path being
            # ignored) cannot answer from the path alone. Here, not in
            # Details, because a long path elides and this must not.
            status = QtWidgets.QTableWidgetItem(
                "found via " + solvers.source_words(b.key, info.source)
                if info.found else "MISSING")
            status.setForeground(QtGui.QBrush(
                QtGui.QColor("darkgreen" if info.found else "darkred")))
            self.table.setItem(i, 1, status)
            if info.found:
                # ⚠ Show the NORMALISED version, not the backend's raw chatter.
                # ElmerSolver's --version line carries a RUN TIMESTAMP, so this
                # column used to change every time the user pressed Re-detect;
                # openEMS prefixed a table pipe and FastHenry ran on into its
                # own help text. Palace prints no version at all and gets a
                # blank rather than an invented one.
                ver = solvers.version_number(info.version)
                detail = info.path + ((" — v" + ver) if ver else "")
                if solvers.is_ephemeral_path(info.path):
                    detail += "  (bundled/ephemeral — re-detected each session)"
                if b.key == "elmer":
                    # Where ElmerGrid (Elmer's mesh converter, run before
                    # every ElmerSolver) comes from — by the run's own
                    # lookup. It has no row: a saved ElmerSolver with no
                    # ElmerGrid in its folder read plain "found" while every
                    # run took the PATH's, maybe another Elmer's (AJ's call,
                    # 2026-11-11). A warning goes first, a confirmation last.
                    # ``grid`` is the sweep's answer (found off the GUI
                    # thread); a caller handing a plan of its own gets it
                    # asked here.
                    elmer_lead, tail = (grid if grid is not None
                                        else solvers.elmergrid_note(info))
                    detail += tail
            elif os.name == "nt":
                detail = solvers.WINDOWS_HINTS.get(b.key, b.homepage)
            elif miss and not miss["prereqs_ok"]:
                _mac = solvers._is_mac()
                # On a Mac a missing prerequisite with no formula (the Xcode
                # command-line tools) is shown by NAME; it used to vanish and
                # leave "needs packages first: " with nothing after it.
                detail = "needs packages first: " + ", ".join(
                    ((p.brew or p.name) if _mac else p.apt)
                    for p in miss["missing_prereqs"]
                    if ((p.brew or p.name) if _mac else p.apt))
            elif solvers._is_mac():
                detail = solvers.MACOS_HINTS.get(b.key, b.homepage)
            elif b.apt_package and not b.source_build:
                detail = "in the sudo step below (apt: {0})".format(b.apt_package)
            else:
                detail = b.manual_hint.splitlines()[0] if b.manual_hint else b.homepage
            if not info.found and b.key == "fasthenry":
                # An installed FastHenry2 reading "MISSING" looks like a
                # detection bug. It is not — say WHY instead.
                note = solvers.fasthenry_status_note()
                if note:
                    detail = note
            if not info.found and b.key == "openfoam":
                # "MISSING" can hide the real story here: an install may
                # exist that is the wrong fork, incomplete, or the distro
                # build whose function objects abort. Say THAT instead.
                note = solvers.openfoam_status_note()
                if note:
                    detail = note
            # A saved path the resolver SKIPPED (deleted, not executable…)
            # is said first — otherwise the row shows another path, or a
            # MISSING, with no word about the one the user chose.
            saved_note = solvers.saved_path_note(b.key, info.source)
            if saved_note:
                detail = saved_note + "  " + detail
            if elmer_lead:
                # Before even a saved path's note: the cell drops the MIDDLE
                # of a long text, and "Elmer runs stop at the mesh" must not
                # be what it drops (review, 2026-11-11).
                detail = elmer_lead + "  " + detail
            item = QtWidgets.QTableWidgetItem(detail)
            item.setToolTip(detail if info.found else (miss or {}).get("steps", detail))
            status.setToolTip(detail if info.found else "")
            self.table.setItem(i, 2, item)

            self.table.setCellWidget(i, 3, None)
            bplan = solvers.build_plan(b.key)
            if not info.found and bplan is not None:
                btn = QtWidgets.QPushButton("Build…", self.table)
                btn.setAutoDefault(False)   # Enter never presses it (see __init__)
                btn.setToolTip("Runs the no-sudo source build ({0}); output "
                               "streams below.".format(bplan["estimate"]))
                if miss and not miss["prereqs_ok"]:
                    btn.setEnabled(False)
                    btn.setToolTip(
                        ("Install what this row names first, then Re-detect"
                         if solvers._is_mac() else
                         "Install the sudo-step packages first, then Re-detect")
                        + " — the build is preflighted so it will not fail "
                          "mid-compile.")
                btn.clicked.connect(lambda _=False, key=b.key: self._build(key))
                self.table.setCellWidget(i, 3, btn)
                enter_keys.guard(self)    # a cell widget reaches the dialog as no event: read again
            elif not info.found and solvers.win_install_plan(b.key) is not None:
                wplan = solvers.win_install_plan(b.key)
                btn = QtWidgets.QPushButton("Install…", self.table)
                btn.setAutoDefault(False)   # Enter never presses it (see __init__)
                btn.setToolTip(
                    "Downloads the Windows build ({0}); progress streams "
                    "below. Per-user, no admin rights needed.".format(
                        wplan["estimate"]))
                btn.clicked.connect(
                    lambda _=False, key=b.key: self._win_install(key))
                self.table.setCellWidget(i, 3, btn)
                enter_keys.guard(self)    # a cell widget reaches the dialog as no event: read again
            elif not info.found and solvers.win_source_build_plan(b.key) is not None:
                # A backend with a Windows SOURCE-build recipe but no download
                # plan. (FastHenry lived here until v1.13.0 — the vendor's own
                # executable is Automation-only, and EMStudio's CLI build was
                # not yet published; it now takes the Install… branch above, so
                # this branch is reached for it only if its plan is ever
                # removed again.) win_source_build_plan() already returned None
                # if no compiler exists, so this button can always actually run.
                splan = solvers.win_source_build_plan(b.key)
                btn = QtWidgets.QPushButton("Build…", self.table)
                btn.setAutoDefault(False)   # Enter never presses it (see __init__)
                btn.setToolTip(
                    "Compiles {0} from source with the toolchain found on this "
                    "machine ({1}); progress streams below. Per-user, no admin "
                    "rights needed.".format(b.label, splan["estimate"]))
                btn.clicked.connect(
                    lambda _=False, key=b.key: self._win_source_build(key))
                self.table.setCellWidget(i, 3, btn)
                enter_keys.guard(self)    # a cell widget reaches the dialog as no event: read again
            elif not info.found and b.key == "openfoam" and self._is_win:
                # Not a WIN_INSTALL_PLANS zip: OpenFOAM's guided Windows
                # path builds EMStudio's own WSL2 distro. The button stays
                # honest when WSL2 itself is missing — it explains the one
                # admin step instead of failing at the first command.
                btn = QtWidgets.QPushButton("Install…", self.table)
                btn.setAutoDefault(False)   # Enter never presses it (see __init__)
                btn.setToolTip(
                    "Creates EMStudio's own WSL2 distro and installs the "
                    "official ESI OpenFOAM inside it (per-user, no Store). "
                    "If WSL2 is not enabled yet, explains the one-time "
                    "Administrator step instead of failing.")
                btn.clicked.connect(
                    lambda _=False: self._openfoam_install())
                self.table.setCellWidget(i, 3, btn)
                enter_keys.guard(self)    # a cell widget reaches the dialog as no event: read again

        if "openems" in self._rows:
            self._python_row(self._rows.index("openems") + 1, py)

    def _python_row(self, row, py):
        """openEMS's PYTHON, on its own row right under openEMS.

        openEMS is the one backend driven through a python module, not a
        program: a run needs the interpreter that can import CSXCAD and
        openEMS, which the binary's row cannot show. Its field saves
        ``solvers.OPENEMS_PYTHON_KEY``.
        """
        key = solvers.OPENEMS_PYTHON_KEY
        path, source = py
        self.table.insertRow(row)
        self._rows.insert(row, key)
        self._in_use[key] = path
        self.table.setItem(row, 0, QtWidgets.QTableWidgetItem(
            "openEMS Python (CSXCAD + openEMS modules)"))
        status = QtWidgets.QTableWidgetItem(
            "found via " + solvers.source_words(key, source) if path
            else "MISSING")
        status.setForeground(QtGui.QBrush(
            QtGui.QColor("darkgreen" if path else "darkred")))
        self.table.setItem(row, 1, status)
        if path:
            detail = path
        else:
            detail = ("No python with the openEMS modules found (looked for "
                      "a venv beside openEMS). Browse… to the one that has "
                      "them.")
        saved_note = solvers.saved_path_note(key, source)
        if saved_note:
            detail = saved_note + "  " + detail
        item = QtWidgets.QTableWidgetItem(detail)
        item.setToolTip(detail)
        self.table.setItem(row, 2, item)
        self.table.setCellWidget(row, 3, None)
        self.table.setCellWidget(row, 4, self._path_cell(key))
        enter_keys.guard(self)    # a cell widget reaches the dialog as no event: read again

    # -- the path field --------------------------------------------------------

    def _path_cell(self, key):
        """Browse… + Clear for one row — or, where the resolver reads no
        path (OpenFOAM on Windows), a label that says so instead."""
        why_not = solvers.path_field_note(key)
        if why_not:
            lab = QtWidgets.QLabel("set by its installer", self.table)
            lab.setToolTip(why_not)
            lab.setContentsMargins(6, 0, 6, 0)
            return lab
        cell = QtWidgets.QWidget(self.table)
        lay = QtWidgets.QHBoxLayout(cell)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.setSpacing(6)
        saved = solvers.saved_path(key)
        browse = QtWidgets.QPushButton("Browse…", cell)
        browse.setAutoDefault(False)   # Enter never presses it (see __init__)
        browse.setToolTip(
            "Choose the file EMStudio should use. It is checked first — "
            "run the way Detect runs it — and saved only if it passes.")
        clear = QtWidgets.QPushButton("Clear", cell)
        clear.setAutoDefault(False)
        clear.setEnabled(bool(saved))
        clear.setToolTip(
            "Forget your saved path ({0}) and search again.".format(saved)
            if saved else "No saved path — this row was found by searching.")
        browse.clicked.connect(lambda _=False, k=key: self._browse(k))
        clear.clicked.connect(lambda _=False, k=key: self._clear(k))
        lay.addWidget(browse)
        lay.addWidget(clear)
        self._path_buttons[key] = (browse, clear)
        return cell

    def _field_label(self, key):
        if key == solvers.OPENEMS_PYTHON_KEY:
            return "openEMS's Python"
        return solvers.BACKENDS[key].label

    def _file_dialog(self, key):
        """The Browse… dialog for ``key``, configured but NOT shown, so a
        gate can read what it was given.

        ⚠ Qt's own dialog, never the platform's: on AJ's Linux window
        manager the NATIVE file dialog opens BEHIND the main window, so the
        app looks frozen behind a modal nobody can see (a "hang" chased for
        a whole session in another of AJ's PySide apps, 2026-07-10). Qt's
        dialog is a real modal child of this one and stacks on it;
        ``_pick_file`` also raises it.
        """
        is_win = os.name == "nt"     # read now: the gate simulates Windows
        if key == solvers.OPENEMS_PYTHON_KEY:
            filters = (["Python (python.exe)", "Programs (*.exe)"] if is_win
                       else ["Python (python python3 python3.*)"])
        elif key == "openfoam":
            filters = ["OpenFOAM environment (bashrc)"]
        else:
            b = solvers.BACKENDS[key]
            # Windows: a program filter (.exe/.bat/.cmd, the suffixes the
            # resolver tries there). Linux/macOS programs carry no suffix,
            # so the filter is the names detection looks for — the bin
            # folder then shows the right file and nothing else.
            filters = (["Programs (*.exe *.bat *.cmd)"] if is_win else
                       ["{0} ({1})".format(b.executables[0],
                                           " ".join(b.executables))])
        filters.append("All files (*)")
        # Start where the user's own file is, else where the one in use
        # is — but never inside an AppImage mount (FreeCAD 1.x's bundled
        # gmsh): the dialog opened THERE, filtered to "gmsh", showed one
        # file, and one click saved a path that is gone next launch
        # (review, 2026-10-25). check_path refuses such a pick anyway; not
        # starting there keeps the user from being steered into it.
        start = next((p for p in (solvers.saved_path(key),
                                  self._in_use.get(key, ""))
                      if p and not solvers.is_ephemeral_path(p)),
                     os.path.expanduser("~"))
        if not os.path.isdir(start):
            start = os.path.dirname(start)
        fd = QtWidgets.QFileDialog(
            self, "EMStudio — choose {0}".format(self._field_label(key)),
            start if os.path.isdir(start) else os.path.expanduser("~"))
        fd.setOption(QtWidgets.QFileDialog.DontUseNativeDialog, True)
        fd.setFileMode(QtWidgets.QFileDialog.ExistingFile)
        fd.setNameFilters(filters)
        return fd

    def _pick_file(self, key):
        """Ask for a file. ``""`` on Cancel. (Stubbed by gui_smoke.)"""
        fd = self._file_dialog(key)
        # Raised AFTER exec() has shown it: raising a dialog that is not
        # shown yet does nothing.
        QtCore.QTimer.singleShot(0, fd.raise_)
        QtCore.QTimer.singleShot(0, fd.activateWindow)
        if fd.exec() != QtWidgets.QDialog.Accepted:
            return ""
        files = fd.selectedFiles()
        return files[0] if files else ""

    def _browse(self, key):
        """Browse…: pick, CHECK off the GUI thread, save only on a pass."""
        if self._check is not None and not self._check["done"]:
            return                       # one check at a time
        path = self._pick_file(key)
        if not path:
            return
        state = {"done": False, "key": key, "path": path, "check": None}
        self._check = state
        row = self.row_of(key)
        if row >= 0:
            self.table.setItem(row, 2, QtWidgets.QTableWidgetItem(
                "Checking {0} — running it the way Detect does…".format(path)))
        for b, c in self._path_buttons.values():
            b.setEnabled(False)
            c.setEnabled(False)
        self.redetect_btn.setEnabled(False)

        def work():
            try:
                state["check"] = solvers.check_path(key, path)
            except Exception as exc:      # noqa: BLE001 — check_path never
                state["check"] = solvers.PathCheck(  # raises; belt + braces
                    key, path, False, "The check itself failed: {0}".format(exc))
            finally:
                state["done"] = True

        threading.Thread(target=work, daemon=True).start()
        self._check_timer.start(100)

    def _poll_check(self):
        state = self._check
        if state is None or not state["done"]:
            return
        self._check_timer.stop()
        chk = state["check"]
        label = self._field_label(state["key"])
        if chk.ok:
            solvers.save_path(chk)
            self.log.appendPlainText(
                "Saved the path for {0}: {1}".format(label, chk.reason))
            Console.PrintMessage(
                "EMStudio: saved the path for {0}: {1}\n".format(label, chk.path))
            self.refresh()
            return
        self.log.appendPlainText(
            "NOT saved — {0}: {1}".format(label, chk.reason))
        # What the row showed BEFORE the pick, read before _populate below
        # rebuilds _in_use from the same sweep: a MISSING row (the issue
        # reporter's case — openEMS not detected, then a wrong pick) must
        # not be told its solver "is still found" (review, 2026-10-25).
        was_found = bool(self._in_use.get(state["key"]))
        if self._last_plan is not None:
            self._populate(*self._last_plan)    # the rows as they were
        self.redetect_btn.setEnabled(not self._busy_key)
        QtWidgets.QMessageBox.warning(
            self, "EMStudio — path not saved",
            "{0}\n\nNothing was saved; {1} {2}.".format(
                chk.reason, label, "is still found as before" if was_found
                else "is still not found"))

    def _clear(self, key):
        """Clear: forget the saved path, then search again."""
        old = solvers.saved_path(key)
        solvers.clear_saved_path(key)
        self.log.appendPlainText(
            "Cleared the saved path for {0} ({1}); searching again.".format(
                self._field_label(key), old or "none was saved"))
        self.refresh()

    def _save_limit(self, hours):
        """Save the solver time limit as the box is changed."""
        from emstudio.solvers import base as _base

        try:
            _base.set_solve_limit_hours(hours)
        except Exception as exc:                             # noqa: BLE001
            self.limit_note.setText("not saved: {0}".format(exc))
            return
        self._show_limit_note()

    def _show_limit_note(self):
        """Beside the box: what it means now, and when it is not in force."""
        import os

        from emstudio.solvers import base as _base

        env = os.environ.get(_base.SOLVE_LIMIT_ENV, "").strip()
        if env:
            # the environment outranks the box: say so, or the box would
            # show one figure while runs obey another
            self.limit_note.setText(
                "(not in force: {0}={1} is set in the environment and "
                "outranks this)".format(_base.SOLVE_LIMIT_ENV, env))
        elif self.limit_spin.value() <= 0:
            self.limit_note.setText("(a run goes on until it ends or you cancel it)")
        else:
            self.limit_note.setText("(0 = never; Cancel always stops a run)")

    def _copy_apt(self):
        QtWidgets.QApplication.clipboard().setText(self.apt_edit.text())
        Console.PrintMessage("EMStudio: apt command copied to clipboard.\n")

    # -- builds ----------------------------------------------------------------

    def _build(self, key):
        if self._busy_key:
            return
        bplan = solvers.build_plan(key)
        label = solvers.BACKENDS[key].label
        # Default No (found 11-21): with no default named, Qt makes the FIRST
        # button in the box's order the default — Yes on Windows and KDE —
        # so a stray Enter started a build or an install (measured). Yes
        # takes a click. The same for every yes/no question in this dialog —
        # but not for Windows' OpenFOAM route box (_openfoam_install): a
        # choice of route, not a yes/no question, it names "Install native
        # (recommended)" as its default, so Enter there still starts that
        # install. It opens only on a click (or Space) on Install…, which no
        # longer answers Enter.
        answer = QtWidgets.QMessageBox.question(
            self, "EMStudio — build {0}?".format(label),
            "Build {0} from source now?\n\nEstimated time: {1}\nInstalls to: {2}\n\n"
            "No sudo is used; you can keep working while it runs.".format(
                label, bplan["estimate"], bplan["prefix"]),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No)
        if answer != QtWidgets.QMessageBox.Yes:
            return

        self._busy_key = key
        self._state = {"done": False, "error": None, "lines": []}
        state = self._state
        lock = threading.Lock()

        def line_cb(line):
            with lock:
                state["lines"].append(line)

        def job_slot(job):
            self._job = job

        def work():
            try:
                solvers.run_build(key, line_callback=line_cb, job_slot=job_slot)
            except Exception as exc:  # noqa: BLE001 — surfaced in the dialog
                state["error"] = exc
            finally:
                state["done"] = True

        self.log.appendPlainText("=== building {0} ===".format(label))
        self.abort_btn.setEnabled(True)
        self.redetect_btn.setEnabled(False)
        self._lock = lock
        threading.Thread(target=work, daemon=True).start()
        self._timer.start(300)

    def _win_install(self, key):
        """Guided Windows install — official prebuilt download, in a thread."""
        if self._busy_key:
            return
        wplan = solvers.win_install_plan(key)
        label = solvers.BACKENDS[key].label
        answer = QtWidgets.QMessageBox.question(
            self, "EMStudio — install {0}?".format(label),
            "Download and install {0} now?\n\nEstimated time: {1}\n"
            "Installs to: {2}\n\nOfficial upstream binaries, per-user, no "
            "admin rights needed.".format(
                label, wplan["estimate"],
                os.path.join(solvers.win_install_root(), key)),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No)
        if answer != QtWidgets.QMessageBox.Yes:
            return

        self._busy_key = key
        self._state = {"done": False, "error": None, "lines": []}
        state = self._state
        lock = threading.Lock()

        def line_cb(line):
            with lock:
                state["lines"].append(line)

        def work():
            try:
                solvers.run_win_install(key, line_callback=line_cb)
            except Exception as exc:  # noqa: BLE001 — surfaced in the dialog
                state["error"] = exc
            finally:
                state["done"] = True

        self.log.appendPlainText("=== installing {0} ===".format(label))
        self.redetect_btn.setEnabled(False)
        self._lock = lock
        threading.Thread(target=work, daemon=True).start()
        self._timer.start(300)

    def _win_source_build(self, key):
        """Guided native-Windows source build (FastHenry), in a thread."""
        if self._busy_key:
            return
        splan = solvers.win_source_build_plan(key)
        if splan is None:
            # The toolchain went away between refresh and click. Say WHY
            # rather than failing at the first command.
            QtWidgets.QMessageBox.warning(
                self, "EMStudio — cannot build",
                solvers.win_build_toolchain_note()
                or "No source build is available for this backend here.")
            return
        label = solvers.BACKENDS[key].label
        cc, _make = solvers.win_build_toolchain()
        answer = QtWidgets.QMessageBox.question(
            self, "EMStudio — build {0}?".format(label),
            "Compile {0} from source now?\n\nEstimated time: {1}\n"
            "Compiler: {2}\nInstalls to: {3}\n\nSource is downloaded from the "
            "upstream repository and built on this machine — nothing is "
            "shipped to you, and no admin rights are needed.".format(
                label, splan["estimate"], cc,
                os.path.join(solvers.win_install_root(), key, "bin")),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No)
        if answer != QtWidgets.QMessageBox.Yes:
            return

        self._busy_key = key
        self._state = {"done": False, "error": None, "lines": []}
        state = self._state
        lock = threading.Lock()

        def line_cb(line):
            with lock:
                state["lines"].append(line)

        def work():
            try:
                solvers.run_fasthenry_win_build(line_callback=line_cb)
            except Exception as exc:  # noqa: BLE001 — surfaced in the dialog
                state["error"] = exc
            finally:
                state["done"] = True

        self.log.appendPlainText("=== building {0} from source ===".format(label))
        self.redetect_btn.setEnabled(False)
        self._lock = lock
        threading.Thread(target=work, daemon=True).start()
        self._timer.start(300)

    def _openfoam_install(self):
        """Guided OpenFOAM install: EMStudio's own WSL2 distro, in a thread.

        The WSL2-readiness check happens HERE, before any confirmation
        dialog: when the one-time Administrator step is still needed there
        is nothing to confirm — the honest move is to show the exact
        commands and stop.
        """
        if self._busy_key:
            return
        from emstudio.setup import openfoam as of_setup

        # NATIVE FIRST (2026-08-08): ESI's own cross-compiled build installs
        # per-user with NO elevation at all and starts instantly, so it is
        # offered first; WSL2 stays available for what it cannot do —
        # parallel runs and runtime-compiled code.
        box = QtWidgets.QMessageBox(self)
        box.setIcon(QtWidgets.QMessageBox.Question)
        box.setWindowTitle("EMStudio — install OpenFOAM")
        box.setText(
            "Two routes, both official ESI builds:\n\n"
            "• NATIVE (recommended) — ~200 MB, 2-5 min, no admin rights at "
            "all. Runs single-process; it also cannot compile code at "
            "run time (no coded boundary conditions), which EMStudio's own "
            "cases do not use.\n\n"
            "• WSL2 — 10-40 min and about 4 GB, and enabling WSL2 itself "
            "needs Administrator once. This is the fuller route: parallel "
            "runs and runtime-compiled code.")
        native_btn = box.addButton("Install native  (recommended)",
                                   QtWidgets.QMessageBox.AcceptRole)
        wsl_btn = box.addButton("Install via WSL2",
                                QtWidgets.QMessageBox.AcceptRole)
        # Cancel is the DEFAULT (2026-11-25; "recommended" stays in the
        # native button's words, as the maps installer does it): with the
        # native route the default, a click or a Space on Install… followed
        # by one stray Enter started a ~200 MB download and an installer.
        box.setDefaultButton(box.addButton(QtWidgets.QMessageBox.Cancel))
        box.exec_()
        clicked = box.clickedButton()
        if clicked is native_btn:
            self._start_openfoam_job(of_setup.run_windows_native_install,
                                     "OpenFOAM (native)")
            return
        if clicked is not wsl_btn:
            return

        state, detail = of_setup.windows_wsl_state()
        if state != "ready":
            guidance = of_setup.windows_guidance(detail)
            self.log.appendPlainText(guidance)
            QtWidgets.QMessageBox.information(
                self, "EMStudio — one-time WSL2 setup needed", guidance)
            return
        answer = QtWidgets.QMessageBox.question(
            self, "EMStudio — install OpenFOAM?",
            "Create the '{0}' WSL distro and install the official ESI "
            "OpenFOAM packages inside it now?\n\nEstimated time: 10-40 min "
            "(a ~340 MB rootfs download plus package installs; needs about "
            "4 GB of disk). Per-user — no admin rights needed for this "
            "part.\n\nRemove it later with:  wsl --unregister {0}".format(
                of_setup.WSL_DISTRO),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
            QtWidgets.QMessageBox.No)
        if answer != QtWidgets.QMessageBox.Yes:
            return

        self._start_openfoam_job(of_setup.run_windows_install,
                                 "OpenFOAM (WSL2)")

    def _start_openfoam_job(self, run_fn, label):
        """Run one OpenFOAM install route in a thread, streaming its log."""
        self._busy_key = "openfoam"
        self._state = {"done": False, "error": None, "lines": []}
        state_d = self._state
        lock = threading.Lock()

        def line_cb(line):
            with lock:
                state_d["lines"].append(line)

        def work():
            try:
                run_fn(line_callback=line_cb)
            except Exception as exc:  # noqa: BLE001 — surfaced in the dialog
                state_d["error"] = exc
            finally:
                state_d["done"] = True

        self.log.appendPlainText("=== installing {0} ===".format(label))
        self.redetect_btn.setEnabled(False)
        self._lock = lock
        threading.Thread(target=work, daemon=True).start()
        self._timer.start(300)

    def _poll(self):
        state = self._state
        if state is None:
            return
        with self._lock:
            lines, state["lines"] = state["lines"], []
        for line in lines:
            self.log.appendPlainText(line)
        if not state["done"]:
            return
        self._timer.stop()
        self.abort_btn.setEnabled(False)
        self.redetect_btn.setEnabled(True)
        key, self._busy_key = self._busy_key, None
        self._job = None
        if state["error"] is not None:
            self.log.appendPlainText("=== FAILED: {0} ===".format(state["error"]))
            QtWidgets.QMessageBox.critical(
                self, "EMStudio — build failed", str(state["error"]))
        else:
            self.log.appendPlainText("=== done ===")
        self._state = None
        self.refresh()
        if key:
            Console.PrintMessage(
                "EMStudio: build of '{0}' finished.\n".format(key))

    def _abort(self):
        if self._job is not None:
            self._job.abort()
            self.log.appendPlainText("=== abort requested ===")

    def closeEvent(self, event):
        # The detection worker is a daemon that only writes to its own state
        # dict, so it is safe to abandon — but the timer must stop, or it
        # fires _poll_detect against a dialog whose widgets are being torn
        # down. Nothing to confirm with the user: detection has no side effect.
        self._detect_timer.stop()
        # The same for a path check: its worker writes only its own dict,
        # and nothing is saved unless _poll_check runs.
        self._check_timer.stop()
        if self._busy_key and not self.isVisible():
            # Closed while HIDDEN: FreeCAD is quitting (it closes its child
            # dialogs as its main window closes). FreeCAD then exits
            # whatever is answered here, so a question could only choose
            # between stopping the build cleanly and leaving the running
            # step's processes behind — and since 2026-11-21 its default
            # (No, so that Enter never aborts a build from the visible
            # dialog) chose the second. No question: stop it.
            self._stop_for_quit()
        elif self._busy_key:
            answer = QtWidgets.QMessageBox.question(
                self, "EMStudio", "A build is still running — abort it?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.No)
            if answer != QtWidgets.QMessageBox.Yes:
                event.ignore()
                return
            self._abort()
            self._wait_for_stop()
        super().closeEvent(event)

    def _stop_for_quit(self):
        """The application is going: stop a build that runs on behind this
        dialog, and wait until it has stopped — what answering Yes to the
        close question always did.

        ⚠ Close (and Esc) only hide this dialog, and a build runs on behind
        it. Called from two places, because neither alone is enough
        (measured 2026-11-25 with a real quit): the close event of a HIDDEN
        dialog — FreeCAD 0.21.2 (Qt 5) delivers one to a dialog put away
        with Close; FreeCAD 1.1.4 (Qt 6) delivers none, and the build was
        simply left running as FreeCAD went — and the application's
        aboutToQuit, which both send. Where there is no job to stop there
        is nothing to wait for: the Windows guided installs run their own
        way, and a build's first step has not started while its
        prerequisites are still being checked. The build's poll stops too:
        its next tick would open "build failed" for the stop just asked
        for, on a dialog that is going. Safe to call twice: a build that
        has stopped is left alone."""
        state = self._state
        if (self._busy_key and self._job is not None
                and state is not None and not state["done"]):
            self._abort()
            self._wait_for_stop()
        self._timer.stop()

    def _wait_for_stop(self):
        """Hold the close until the aborted build has really stopped.

        ⚠ Since 2026-10-19 ``abort()`` only ASKS: the build's worker thread
        stops the step's whole process tree within 0.25 s, then gives it up
        to ``base._KILL_GRACE_S`` to exit. This dialog is also closed when
        FreeCAD QUITS, and the worker is a daemon thread that dies with
        FreeCAD — so returning at once could quit before the stop was ever
        sent, leaving the build running (reproduced by the review round:
        a quit within 0.2 s of the abort, 5/5). Bounded: the grace plus 2 s.
        """
        state = self._state
        if state is None:
            return
        from emstudio.solvers import base
        deadline = time.monotonic() + base._KILL_GRACE_S + 2.0
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            while not state["done"] and time.monotonic() < deadline:
                time.sleep(0.05)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()


def maybe_show_first_run(parent=None):
    """Show the wizard once, on first activation, if backends are missing.

    Never raises (called from the workbench Activated hook, where exceptions
    would be swallowed and could destabilize activation).
    """
    try:
        params = solvers.params()
        if params.GetBool(_FIRST_RUN_FLAG, False):
            return None
        params.SetBool(_FIRST_RUN_FLAG, True)
        if not solvers.install_plan()["missing"]:
            return None
        dlg = SolverInstallerDialog(parent=parent)
        dlg.show()  # non-modal: don't block workbench activation
        return dlg
    except Exception as exc:  # noqa: BLE001 — first-run popup is best-effort
        try:
            Console.PrintWarning(
                "EMStudio: first-run installer skipped: {0}\n".format(exc))
        except Exception:
            pass
        return None
