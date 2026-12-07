# SPDX-License-Identifier: LGPL-2.1-or-later
"""Results dialog for Elmer magnetics runs (induction heating / WPT).

Shows the engineering summary (powers, L/M/k, reflected R) and offers to
load the field VTU (B field, Joule heating) into the 3-D viewport as a
FemPostPipeline — the same display path the antenna results use.
"""

from __future__ import annotations

import os

try:
    from PySide import QtCore, QtGui, QtWidgets
except ImportError:
    # ``PySide`` is FreeCAD's own wrapper module; outside FreeCAD the same
    # names come from PySide6. Inside FreeCAD the try always succeeds.
    from PySide6 import QtCore, QtGui, QtWidgets
from emstudio.ui import enter_keys


class MagneticsResultsDialog(QtWidgets.QDialog):
    def __init__(self, result, parent=None):
        super().__init__(parent)
        enter_keys.guard(self)      # Enter never presses a merely focused button
        self.result = result
        self.setWindowTitle("EMStudio — Magnetics Results")
        self.resize(640, 480)

        layout = QtWidgets.QVBoxLayout(self)
        # Quasi-static frequency-validity warning (if the guard fired): a
        # prominent banner so the user sees when the magnetics solve was set up
        # outside its electrically-small regime (see emstudio.solvers.validity).
        warning = result.meta.get("frequency_warning") if hasattr(result, "meta") else None
        if warning:
            banner = QtWidgets.QLabel("⚠ " + warning, self)
            banner.setWordWrap(True)
            banner.setStyleSheet(
                "QLabel { background: #7a5900; color: #fff; padding: 8px; "
                "border-radius: 4px; }")
            layout.addWidget(banner)
        text = QtWidgets.QPlainTextEdit(self)
        text.setReadOnly(True)
        text.setFont(QtGui.QFont("Monospace"))
        text.setPlainText(result.summary_text())
        layout.addWidget(text)

        buttons = QtWidgets.QHBoxLayout()
        show_btn = QtWidgets.QPushButton("Show Fields in 3D", self)
        show_btn.setToolTip(
            "Load the solved B field / Joule heating into the 3-D viewport "
            "(colored surface, rotate/zoom with the geometry)")
        show_btn.clicked.connect(self._show_fields)
        buttons.addWidget(show_btn)
        report_btn = QtWidgets.QPushButton("Save PDF Report…", self)
        report_btn.setToolTip("A build-house-ready document: summary, r–z "
                              "cross-section, |B| field map, and results/BOM.")
        report_btn.clicked.connect(self._save_report)
        buttons.addWidget(report_btn)
        open_btn = QtWidgets.QPushButton("Open Work Folder", self)
        open_btn.clicked.connect(self._open_workdir)
        buttons.addWidget(open_btn)
        buttons.addStretch(1)
        close_btn = QtWidgets.QPushButton("Close", self)
        close_btn.clicked.connect(self.accept)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)
        # ⚠ Enter presses NO button here (found 11-21): Qt's own pick, with no
        # default set, was Show Fields in 3D, so a stray Enter loaded the field into the document.
        # A results box has nothing to type that Enter could finish; a button
        # holding the focus answers Space. Every push button, as the antenna
        # results; one made after this line must set this itself.
        for b in self.findChildren(QtWidgets.QPushButton):
            b.setAutoDefault(False)

    def _fields_case(self):
        """The case Show Fields in 3D draws — the lowest-frequency all-coils
        case — and its label; ``(None, None)`` when the run has none."""
        sweeps = self.result.sweep_cases()
        if not sweeps:
            return None, None
        case = sweeps[0]
        return case, "Magnetics fields ({0:.4g} Hz)".format(case["freq_hz"])

    def _show_fields(self):
        try:
            import FreeCAD
        except ImportError:
            # No FreeCAD in the process: a program that shows this dialog
            # without it may hand ``results_dialog.viewer`` its own 3-D view,
            # as for the antenna results' Show in 3D View. With none, this
            # fails as it always did. Inside FreeCAD the import succeeds.
            from emstudio.ui import results_dialog

            if results_dialog.viewer is None:
                raise
            return self._show_in_viewer(results_dialog.viewer)

        from emstudio.post import vtk_out

        case, label = self._fields_case()
        if case is None:
            return
        try:
            vtk_out.show_in_freecad(case["vtu"], label)
            if FreeCAD.GuiUp:
                import FreeCADGui

                FreeCADGui.SendMsgToActiveView("ViewFit")
        except Exception as exc:  # noqa: BLE001 — display is best-effort
            QtWidgets.QMessageBox.warning(
                self, "EMStudio", "Could not load the VTU:\n{0}".format(exc))

    def _show_in_viewer(self, v):
        """``_show_fields`` with no FreeCAD, into the handed-over view (see
        ``results_dialog.viewer``): the same file and label, drawn as
        ``vtk_out.show_in_freecad`` has FreeCAD draw it (opaque; the view
        colours by the file's first field, as FreeCAD picks it), then
        fitted, as ViewFit. One set at a time: a second press REPLACES the
        first, as Show in 3D View does there — that view has no tree to
        delete an old overlay from. A missing or unreadable file is said as
        FreeCAD 1.1.4 says it (its pipeline's read raises — it asks the same
        two things; measured 2026-11-10). VTK's own reader would say nothing."""
        case, label = self._fields_case()
        if case is None:
            return
        try:
            vtu = case["vtu"] or ""
            if not (os.path.isfile(vtu) and os.access(vtu, os.R_OK)):
                raise OSError("File to load not existing or not readable")
            v.clear()
            v.show(case["vtu"], label)
            v.fit()
        except Exception as exc:  # noqa: BLE001 — display is best-effort, as there
            QtWidgets.QMessageBox.warning(
                self, "EMStudio", "Could not load the VTU:\n{0}".format(exc))

    def _save_report(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Save PDF report", os.path.expanduser("~/magnetics_report.pdf"),
            "PDF (*.pdf)")
        if not path:
            return
        try:
            from emstudio.report import magnetics_report

            title = self.result.meta.get("analysis", "Magnetics Analysis")
            magnetics_report(self.result, path, title=title)
            QtWidgets.QMessageBox.information(self, "EMStudio", "Saved report:\n" + path)
        except Exception as exc:  # noqa: BLE001 — surfaced to the user
            QtWidgets.QMessageBox.critical(self, "EMStudio",
                                           "Report failed: {0}".format(exc))

    def _open_workdir(self):
        workdir = self.result.meta.get("workdir", "")
        if workdir:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(workdir))
