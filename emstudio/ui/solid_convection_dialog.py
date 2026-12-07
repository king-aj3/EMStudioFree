# SPDX-License-Identifier: LGPL-2.1-or-later
"""Solid Convection dialog — CFD on the solid the user SELECTED (§8a).

The door carries the problem (AJ, 2026-08-17): this dialog receives the
tessellated geometry of the user's own selection and solves ITS natural
convection in open air. There is no built-in geometry anywhere on this
path — `write_solid` refuses to invent one.

Open air means a far-wall box at ambient (see `solvers/openfoam/solid.py`
for the honest scope and the conduction sandwich that anchors it). When
the document contains no enclosure, open air is the right assumption; a
designated enclosure solid is a planned extension, not silently ignored
geometry — the dialog says so.

Qt is imported lazily; `describe_solid` is importable headless so the gate
can check the prose against the geometry it claims to describe.
"""

from __future__ import annotations
from emstudio.solvers.openfoam.solid import SolidCase
from emstudio.ui import enter_keys

#: FreeCAD tessellation tolerance, DOCUMENT millimetres. 0.5 mm keeps a
#: 100 mm coil smooth without exploding the STL; the dialog reports the
#: triangle count so a pathological tessellation is visible, not silent.
TESS_TOL_MM = 0.5

#: Default fidelity — matched to the recorded full-fidelity PROBE
#: (cells_bg 32, 2026-08-17); the SOLVER gate runs its own smaller/longer
#: configurations and self-pins those separately.
DEFAULT_ITERATIONS = 6000
DEFAULT_WRITE_INTERVAL = 2000


def describe_solid(triangles, label=""):
    """What is about to be solved, in prose, before any time is spent."""
    case = SolidCase(triangles=triangles)      # geometry probe only
    lo, hi = case.bbox
    ext = tuple(1000.0 * (b - a) for a, b in zip(lo, hi))
    return ("%s: %d surface triangles, wetted area %.1f cm%s, extent "
            "%.0f x %.0f x %.0f mm. Open-air box %.0f mm across — walls at "
            "ambient stand in for the far field; no enclosure geometry is "
            "read (yet). Gravity is -z, the document's down. Laminar (the "
            "kOmegaSST turbulence model instead when the Rayleigh number "
            "estimated from the power entered exceeds 1e8 — the result "
            "says so when it did), "
            "convection only — NO radiation (a high-emissivity surface "
            "sheds a comparable power by radiation, so the solved rise is "
            "an over-estimate) — constant-property air at a film "
            "temperature." % (label or "Selected solid", len(triangles),
                              1.0e4 * case.area_m2, "²",
                              ext[0], ext[1], ext[2], 2000.0 * case.box_half))


def film_note(t_mean, t_amb, t_film_k=315.0):
    """A property-honesty note when the solved film temperature strays.

    The air table is evaluated at a FIXED film temperature before the solve
    (the surface temperature is the answer, so it cannot inform the input).
    When the solved film lands far from that guess the properties carry an
    error worth saying out loud rather than hiding in a constant.
    """
    film = 0.5 * (t_mean + t_amb)
    if abs(film - t_film_k) <= 25.0:
        return ""
    return ("air properties were evaluated at a %.0f K film; the solved "
            "film is %.0f K, so h carries roughly %.0f %% of property "
            "drift (~0.3 %%/K). The API takes t_film_k for a re-run at "
            "the solved film" % (t_film_k, film,
                                 0.3 * abs(film - t_film_k)))


def build_dialog(triangles, label, doc=None, parent=None):  # pragma: no cover
    """The Qt dialog. Same worker + polling-timer + real-Cancel idiom as the
    bundle convection dialog — proven there the hard way (2026-08-17)."""
    try:
        from PySide import QtCore, QtWidgets
    except ImportError:
        # ``PySide`` is FreeCAD's own wrapper module; outside FreeCAD the same
        # names come from PySide6. Inside FreeCAD the try always succeeds.
        from PySide6 import QtCore, QtWidgets

    from emstudio.solvers.openfoam import runner

    class SolidConvectionDialog(QtWidgets.QDialog):
        def __init__(self):
            super(SolidConvectionDialog, self).__init__(parent)
            enter_keys.guard(self)      # Enter never presses a merely focused button
            self.setWindowTitle("Solid Convection — %s" % label)
            self.result_obj = None
            self.case_dir = ""
            lay = QtWidgets.QVBoxLayout(self)

            lay.addWidget(QtWidgets.QLabel("<b>What will be solved</b>"))
            plan = QtWidgets.QLabel(describe_solid(triangles, label))
            plan.setWordWrap(True)
            lay.addWidget(plan)

            form = QtWidgets.QFormLayout()
            self.power = QtWidgets.QDoubleSpinBox()
            self.power.setRange(0.001, 100000.0)
            self.power.setDecimals(3)
            self.power.setValue(1.0)
            self.power.setSuffix(" W")
            form.addRow("Dissipated power", self.power)
            self.ambient = QtWidgets.QDoubleSpinBox()
            self.ambient.setRange(250.0, 400.0)
            self.ambient.setDecimals(1)
            self.ambient.setValue(300.0)
            self.ambient.setSuffix(" K")
            form.addRow("Ambient temperature", self.ambient)
            lay.addLayout(form)

            warn = QtWidgets.QLabel(
                "<b>This runs a 3-D CFD solve and takes minutes.</b> The "
                "result is the surface temperature rise and mean film "
                "coefficient of YOUR solid, plus the solved field for the "
                "3-D view.")
            warn.setWordWrap(True)
            lay.addWidget(warn)

            self.bar = QtWidgets.QProgressBar()
            self.bar.setRange(0, 0)
            self.bar.hide()
            lay.addWidget(self.bar)
            self.out = QtWidgets.QLabel("")
            self.out.setWordWrap(True)
            lay.addWidget(self.out)

            box = QtWidgets.QDialogButtonBox()
            self.solve_btn = box.addButton(
                "Solve convection…", QtWidgets.QDialogButtonBox.ActionRole)
            self.cancel_btn = box.addButton(
                "Cancel solve", QtWidgets.QDialogButtonBox.ActionRole)
            self.cancel_btn.setEnabled(False)
            self.show_btn = box.addButton(
                "Show field in 3-D view", QtWidgets.QDialogButtonBox.ActionRole)
            self.show_btn.setEnabled(False)
            box.addButton(QtWidgets.QDialogButtonBox.Close)
            box.rejected.connect(self.reject)
            self.solve_btn.clicked.connect(self._solve)
            self.cancel_btn.clicked.connect(self._cancel_solve)
            self.show_btn.clicked.connect(self._show_field)
            lay.addWidget(box)

            self._timer = QtCore.QTimer(self)
            self._timer.timeout.connect(self._poll)
            self._run = None
            # ⚠ Enter presses NO button here (found 11-20). With no default
            # set, Qt makes the first auto-default push button the default
            # when the dialog is shown — Solve convection… — and Enter typed
            # in the power or ambient box, which pass it on to the dialog,
            # pressed it: the estimate box, then a 3-D CFD solve of minutes,
            # at once where that box is muted. Nothing here waits for Enter
            # (both values are read when Solve is pressed); a button holding
            # the focus answers Space. EVERY button, Close too: the role
            # would pass to the next auto-default one (Cancel solve, live
            # during a solve) — and a push button made after this line must
            # set this itself, or it takes the role.
            for b in self.findChildren(QtWidgets.QPushButton):
                b.setAutoDefault(False)

        def _solve(self):
            import tempfile
            import threading

            # ⚠ The film guess follows the chosen ambient (ambient + 15 K) —
            # a fixed 315 K film against a 250 K ambient would start 50 K
            # off before the solve even ran. `film_note` reports the drift
            # that remains after the solve.
            case = SolidCase(triangles=triangles,
                             power_w=float(self.power.value()),
                             t_amb=float(self.ambient.value()),
                             t_film_k=float(self.ambient.value()) + 15.0,
                             iterations=DEFAULT_ITERATIONS,
                             write_interval=DEFAULT_WRITE_INTERVAL)
            # T4 (AJ's ruling 2026-08-23): above the laminar ceiling the
            # dialog CHOOSES kOmegaSST rather than shipping a number it has
            # to disclaim. The estimate closes the flux/Churchill loop
            # pre-solve; the model used is NAMED in the result text, always.
            if case.ra_estimate() > 1.0e8:
                from dataclasses import replace
                case = replace(case, turbulence="kOmegaSST")
            # The longest solves in the product ask first — see
            # emstudio.solvers.estimate for why the number is measured or
            # absent rather than modelled.
            from emstudio.ui import run_gui
            work = float(DEFAULT_ITERATIONS) * max(1, len(triangles))
            if not run_gui.confirm_solve_work(
                    self, "openfoam", work,
                    label="Convection on the selected solid (OpenFOAM)"):
                return

            case_dir = tempfile.mkdtemp(prefix="emstudio-solidconv-")
            state = {"done": False, "result": None, "error": None,
                     "report": None, "case_dir": case_dir, "case": case,
                     "cancel": threading.Event()}
            self._run = state

            def work():
                # Only the captured state dict is written off the GUI thread.
                try:
                    report, res = runner.run_solid(
                        case_dir, case, cancel=state["cancel"])
                    state["report"] = report
                    if res is None:
                        raise ValueError(
                            "the solve did not complete (%s): %s"
                            % (report.get("failed_at"), report.get("error")))
                    state["result"] = res
                except Exception as exc:        # a failed solve is REPORTED
                    state["error"] = exc
                finally:
                    state["done"] = True

            self.solve_btn.setEnabled(False)
            self.cancel_btn.setEnabled(True)
            self.show_btn.setEnabled(False)
            self.bar.show()
            self.out.setText("")
            threading.Thread(target=work, daemon=True).start()
            self._timer.start(200)

        def _cancel_solve(self):
            if self._run is not None:
                self._run["cancel"].set()
            self.cancel_btn.setEnabled(False)
            self.out.setText("Cancelling — stopping the OpenFOAM chain…")

        def reject(self):
            # Closing mid-solve cancels — never a chain grinding on behind a
            # closed window.
            if self._run is not None and not self._run["done"]:
                self._run["cancel"].set()
            super(SolidConvectionDialog, self).reject()

        def _poll(self):
            state = self._run
            if state is None or not state["done"]:
                return
            self._timer.stop()
            self.bar.hide()
            self.solve_btn.setEnabled(True)
            self.cancel_btn.setEnabled(False)
            if state["error"] is not None:
                if state["cancel"].is_set():
                    self.out.setText("<b>Solve cancelled.</b>")
                else:
                    self.out.setText(
                        "<b>The solve did not complete.</b><br>%s"
                        % state["error"])
                return
            res = state["result"]
            self.result_obj = res
            self.case_dir = state["case_dir"]
            self.show_btn.setEnabled(True)
            case = state["case"]
            text = ("<b>Surface temperature: %.2f K mean (%.2f K max) — "
                    "%.2f K above the %.1f K ambient.<br>"
                    "Mean film coefficient h = %.3f W/m%sK at "
                    "%.3f W dissipated over %.1f cm%s.</b><br><br>%s"
                    % (res.t_mean, res.t_max, res.dt, res.t_amb,
                       res.h_w_m2k, "²", case.power_w,
                       1.0e4 * case.area_m2, "²", res.provenance))
            if not res.converged:
                drift = ("%.2g" % res.drift) if res.drift == res.drift else "?"
                text += ("<br><br>⚠ residualControl did not fire; "
                         "surface-dT drift between the last two snapshots: "
                         "%s. Treat the last digit with suspicion." % drift)
            note = film_note(res.t_mean, res.t_amb, case.t_film_k)
            if note:
                text += "<br><br>⚠ " + note
            # ⚠ The MODEL THAT RAN is named, always (T4). Above Ra ~1e8 the
            # dialog chose kOmegaSST before solving; if the pre-solve
            # estimate missed and a LAMINAR solve landed turbulent anyway,
            # the old honesty warning still fires.
            ra_d = res.ra_for(2.0 * case.bounding_radius)
            if case.turbulence:
                text += ("<br><br>Solved with the <b>kOmegaSST</b> "
                         "turbulence model (chosen because the estimated Ra "
                         "exceeds 1e8; solved Ra %.2g). The model is "
                         "validated against the measured Betts &amp; "
                         "Bokhari cavity (gate openfoam_ras_cavity) and "
                         "this free-convection regime against Churchill's "
                         "correlation (gate openfoam_ras_solid)." % ra_d)
            elif ra_d > 1.0e8:
                text += ("<br><br>⚠ Ra over the solid's size is %.2g — "
                         "beyond the laminar steady regime this case "
                         "models, and the pre-solve estimate did not "
                         "predict it, so this ran LAMINAR. Treat the "
                         "result as UNVALIDATED at this scale." % ra_d)
            for w in res.warnings:
                text += "<br><br>⚠ " + w
            self.out.setText(text)

        def _show_field(self):
            # The same chain "Show Convection Field in 3-D View" uses — the
            # field this dialog just solved, on the user's own document. The
            # conversion runs off the GUI thread with a Cancel (see
            # commands._ConvectionField); loading it stays here, in ``done``.
            import os

            from emstudio.post import vtk_out
            from emstudio.solvers.openfoam import vtk_export
            from emstudio.ui import run_gui

            case_dir = self.case_dir

            def work(_analysis, _solver, log):
                vtu = vtk_export.convert(case_dir, line_callback=log)
                return vtu, vtk_export.boundary_vtps(case_dir)

            def done(result):
                vtu, patches = result
                try:
                    vtk_out.show_foam_case(
                        vtu, patches, doc,
                        label_prefix="SolidConvection {0}".format(
                            os.path.basename(case_dir.rstrip("\\/"))))
                except Exception as exc:        # noqa: BLE001 — surfaced
                    failed(exc)

            def failed(exc):
                self.out.setText(self.out.text()
                                 + "<br><br>⚠ could not show the field: "
                                 + "%s" % exc)

            run_gui.run_generic_gui("Converting the case to VTK", work, done,
                                    parent=self, on_error=failed)

    return SolidConvectionDialog()
