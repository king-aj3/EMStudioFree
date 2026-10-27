# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: antenna-to-antenna isolation matrix via NEC2 (co-site §5-A).

Two parallel side-by-side half-wave dipoles separated by 0.5 lambda. The extracted
mutual impedance and isolation are checked against the Balanis parallel-dipole
mutual-impedance table (Z21 ~= -12.5 - j29.9 ohm at d = 0.5 lambda) and the
reference nec2c 1.3.1 run.

Since v1.15.0 (AJ's ruling of 2026-10-25): an analysis holding a
TransmissionLine is REFUSED, in words naming the line, before any drive deck
is written. The drive decks carry no TL card, and until then the line was
simply absent from the matrix — the same Z matrix, to the last digit, as
with the line deleted (measured on two CROSSED dipoles, which do not couple
on their own, joined by a 300 ohm line: Z12 = 1e-17 ohm). Checked on the
same pair with a line added: the matrix call and the builder the Pro array
drive shares both refuse, with the one helper's words
(``isolation.lines_refusal``), naming the line; nothing is written; and with
the line deleted again the matrix is the one above, to 1e-9 — the refusal is
the line's alone. And a line from one of the pair to a THIRD dipole with no
port (an LPDA's feeder, a phasing line to a passive element: the gate review
of 2026-10-25 found only a line between two ported antennas tried, and a
refusal narrowed to those passed) is refused in the same words; and so is a
line between two elements that BOTH have no port, alone in the analysis
(review round 3, 2026-10-26: a refusal narrowed to lines with at least one
end on a ported antenna passed every check). The two GUI buttons that call
it are checked in gui_smoke (the co-site dialog's check). The run's size is
pinned (``EXPECTED_EXECUTED``): a check that is never reached fails the
gate (review round 3: with the port-less line's check skipped altogether
the gate still printed PASSED). Mutation-tested: records
``build-logs/tl-line-on-fed-edge-2026-10-20/fixup-2026-10-25/mutations/``,
``fix2-2026-10-26/mutations/`` and ``fix3-2026-10-26/mutations/``.

Run:  freecadcmd tests/validation/isolation_nec2.py
Pass: exit 0 and 'ISOLATION GATE PASSED'.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

#: Every bound below prints one "  ok"/"  FAIL" line, so the battery can COUNT
#: what this gate checked. Until 2026-09-25 they were bare asserts: the gate
#: passed with ZERO countable lines, and a run that checked nothing looked the
#: same as one that checked everything. (The v1.13.0 proof log names this gate
#: in its "ZERO per-check lines" warning.)
FAILURES = []
#: Every check that RAN (ok or FAIL), by name — counted against
#: EXPECTED_EXECUTED at the end, so a check that is never reached (a branch
#: returning early, a call commented out) cannot leave the gate green.
EXECUTED = []

#: The checks one run executes: 8 on the pair's matrix, 5 on the line
#: refusal (a line between the two antennas: matrix and builder, 2; with it
#: deleted, the pair's own matrix, 1; a line to a port-less element, 1; a
#: line between two port-less elements, 1) and this count itself. 2026-10-26
#: (tl-line-on-fed-edge fix 3): 12 -> 14 (the port-less pair's line, and the
#: count). The docs quote it; capability_counts holds them to it.
EXPECTED_EXECUTED = 14


def check(name, ok, detail=""):
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    EXECUTED.append(name)
    if not ok:
        FAILURES.append(name)


def main():
    import FreeCAD

    import numpy as np

    from emstudio.cosite import isolation
    from emstudio.objects import query
    from emstudio.templates import cosite_pair

    doc = FreeCAD.newDocument("isolation_gate")
    ana = cosite_pair.makeCositePair(doc, f0_hz=300e6, spacing_frac=0.5)
    solver = query.get_solvers(ana)[0]

    res = isolation.isolation_matrix(ana, solver)
    z = res["z"]
    s = res["s"]
    z21 = z[1, 0]
    s21_db = 20.0 * np.log10(abs(s[1, 0]))
    iso_db = res["isolation_db"][0, 1]

    print("isolation: Z11 = {0:.3f}{1:+.3f}j, Z21 = {2:.3f}{3:+.3f}j ohm".format(
        z[0, 0].real, z[0, 0].imag, z21.real, z21.imag))
    print("isolation: |S21| = {0:.3f} dB (isolation {1:.3f} dB), reciprocity err {2:.2e}".format(
        s21_db, iso_db, res["reciprocity_err"]))

    # --- gates (reference nec2c 1.3.1: |S21| -13.78 dB, Z21 -15.1 - j28.0) ---
    # primary: |S21| is the most stable quantity (0.06 dB spread over seg/radius)
    check("|S21| within -14.8 to -12.8 dB (ref -13.78)", -14.8 <= s21_db <= -12.8,
          "{0:.2f} dB".format(s21_db))
    check("isolation is -|S21| dB", abs(iso_db - (-s21_db)) < 1e-9,
          "{0:.3f} vs {1:.3f} dB".format(iso_db, -s21_db))
    # Z-matrix sanity vs Balanis (-12.5 - j29.9), +/-15% on |Z21|
    mag21 = abs(z21)
    check("|Z21| within 27-37 ohm (Balanis 32.4)", 27.0 <= mag21 <= 37.0,
          "{0:.2f} ohm".format(mag21))
    check("Z21 has both parts negative at 0.5 lambda (Balanis -12.5 - j29.9)",
          z21.real < 0 and z21.imag < 0,
          "{0:.2f}{1:+.2f}j ohm".format(z21.real, z21.imag))
    # driven dipole is resonant: Z11 ~ 72 ohm, near-zero reactance
    check("Re(Z11) within 66-80 ohm (resonant dipole ~72)",
          66.0 <= z[0, 0].real <= 80.0, "{0:.1f} ohm".format(z[0, 0].real))
    check("|Im(Z11)| below 8 ohm", abs(z[0, 0].imag) < 8.0,
          "{0:+.1f} ohm".format(z[0, 0].imag))
    # reciprocity is a structural self-check (Z12 == Z21)
    check("reciprocity holds (Z12 == Z21 to 1e-6)",
          res["reciprocity_err"] < 1e-6,
          "{0:.2e}".format(res["reciprocity_err"]))

    # isolation feeds the interference calculator as a per-pair dict
    pairs = isolation.isolation_pairs_db(res)
    check("isolation_pairs_db carries the same isolation both ways",
          abs(pairs[(0, 1)] - iso_db) < 1e-9 and abs(pairs[(1, 0)] - iso_db) < 1e-9,
          "{0:.3f} / {1:.3f} dB".format(pairs[(0, 1)], pairs[(1, 0)]))

    _refuses_lines(ana, solver, z)

    # +1: this check counts itself.
    check("every check executed (EXPECTED_EXECUTED)",
          len(EXECUTED) + 1 == EXPECTED_EXECUTED,
          "executed {0} of {1}".format(len(EXECUTED) + 1, EXPECTED_EXECUTED))
    if FAILURES:
        print("ISOLATION GATE FAILED: {0}".format(FAILURES))
        return 1
    print("ISOLATION GATE PASSED")
    return 0


def _refuses_lines(ana, solver, z_ref):
    """A TransmissionLine joining the pair's two dipoles: REFUSED in words
    naming it, by the matrix and by the builder, before anything is written
    or run; and with it deleted the matrix is ``z_ref`` again. A refusal
    must FAIL a named check here, never crash the gate — so every call is
    caught and its type and words recorded."""
    import tempfile

    import numpy as np

    from emstudio.cosite import isolation
    from emstudio.objects import query
    from emstudio.objects import transmission_line as TL

    doc = ana.Document
    dips = [m for m in query.get_materials(ana)][0].References
    line = TL.makeTransmissionLine(doc, ana, references=[
        (dips[0][0], "Edge1"), (dips[1][0], "Edge1")], z0_ohm=300.0)
    line.LineLength = "700 mm"
    line.Label = "Iso line"
    doc.recompute()
    wd = tempfile.mkdtemp(prefix="emstudio_isogate_")
    words = isolation.lines_refusal(ana) or ""

    def attempt(fn):
        try:
            fn()
        except Exception as exc:                             # noqa: BLE001
            return type(exc).__name__, str(exc)
        return None, ""

    got_m = attempt(lambda: isolation.isolation_matrix(ana, solver,
                                                       workdir=wd))
    got_b = attempt(lambda: isolation.build_multiport_model(ana, solver))
    left = sorted(os.listdir(wd))
    want = ("this analysis holds transmission line(s) 'Iso line'",
            "carry no TL card", "WITHOUT the line",
            "Run Solver's NEC-2 sweep models the line")
    check("a TransmissionLine joining the two antennas: the isolation matrix "
          "REFUSES it (IsolationModelError) in words naming the line and "
          "why, before any drive deck is written",
          got_m[0] == "IsolationModelError" and got_m[1] == words
          and all(w in words for w in want) and not left,
          "{0}: {1!r}; files left {2}".format(got_m[0], got_m[1][:160],
                                               left))
    check("...and the builder the Pro array drive shares refuses it in the "
          "same words (one helper: isolation.lines_refusal)",
          got_b[0] == "IsolationModelError" and got_b[1] == words
          and bool(words), "{0}: {1!r}".format(got_b[0], got_b[1][:120]))
    doc.removeObject(line.Name)
    doc.recompute()
    try:
        res = isolation.isolation_matrix(ana, solver)
        err = float(np.max(np.abs(res["z"] - z_ref)))
        why = ""
    except Exception as exc:                                 # noqa: BLE001
        err, why = float("inf"), "{0}: {1}".format(type(exc).__name__, exc)
    check("with the line deleted the matrix solves again and is the pair's "
          "own (max |dZ| < 1e-9 ohm): the refusal is the line's alone",
          err < 1e-9 and isolation.lines_refusal(ana) is None,
          "max |dZ| {0:.2e} ohm{1}".format(err, "; " + why if why else ""))

    # A line to an element with NO port: a third dipole C beside the pair,
    # in the pair's material, joined to the first antenna by a line. The
    # matrix and the builder refuse it in the helper's words, naming it —
    # the line's other end on a ported antenna or not.
    import FreeCAD
    import Part

    mat = [m for m in query.get_materials(ana)][0]
    c = doc.addObject("Part::Feature", "PassiveC")
    c.Shape = Part.makeLine(FreeCAD.Vector(0, 3000, -240),
                            FreeCAD.Vector(0, 3000, 240))
    refs = list(mat.References)
    mat.References = refs + [(c, "Edge1")]
    line_c = TL.makeTransmissionLine(doc, ana, references=[
        (dips[0][0], "Edge1"), (c, "Edge1")], z0_ohm=300.0)
    line_c.LineLength = "700 mm"
    line_c.Label = "Feed line A-C"
    doc.recompute()
    words_c = isolation.lines_refusal(ana) or ""
    wd2 = tempfile.mkdtemp(prefix="emstudio_isogate_")
    got_mc = attempt(lambda: isolation.isolation_matrix(ana, solver,
                                                        workdir=wd2))
    got_bc = attempt(lambda: isolation.build_multiport_model(ana, solver))
    left_c = sorted(os.listdir(wd2))
    check("a line from one antenna to an element with NO port (an LPDA's "
          "feeder, a phasing line to a passive dipole): the matrix and the "
          "builder refuse it too, in the same helper's words naming it, "
          "before any drive deck is written",
          got_mc[0] == got_bc[0] == "IsolationModelError"
          and got_mc[1] == got_bc[1] == words_c
          and "this analysis holds transmission line(s) 'Feed line A-C'"
          in words_c and all(w in words_c for w in want[1:])
          and not left_c,
          "{0}: {1!r} / {2}; files left {3}".format(
              got_mc[0], got_mc[1][:120], got_bc[0], left_c))
    doc.removeObject(line_c.Name)

    # A line between TWO elements with no port at all — C and a fourth
    # dipole D, both passive, alone the only line in the analysis: still a
    # coupling path the drive decks would drop, so refused in the same words
    # (review round 3, 2026-10-26: a refusal narrowed to lines with at least
    # one end on a ported antenna passed the check above).
    d4 = doc.addObject("Part::Feature", "PassiveD")
    d4.Shape = Part.makeLine(FreeCAD.Vector(0, -3000, -240),
                             FreeCAD.Vector(0, -3000, 240))
    mat.References = refs + [(c, "Edge1"), (d4, "Edge1")]
    line_cd = TL.makeTransmissionLine(doc, ana, references=[
        (c, "Edge1"), (d4, "Edge1")], z0_ohm=300.0)
    line_cd.LineLength = "700 mm"
    line_cd.Label = "Line C-D"
    doc.recompute()
    words_cd = isolation.lines_refusal(ana) or ""
    wd3 = tempfile.mkdtemp(prefix="emstudio_isogate_")
    got_md = attempt(lambda: isolation.isolation_matrix(ana, solver,
                                                        workdir=wd3))
    got_bd = attempt(lambda: isolation.build_multiport_model(ana, solver))
    left_d = sorted(os.listdir(wd3))
    n_lines = len(query.get_transmission_lines(ana))
    check("a line between two elements that BOTH have no port (the only "
          "line in the analysis): the matrix and the builder refuse it in "
          "the same helper's words naming it, before any drive deck is "
          "written",
          n_lines == 1 and got_md[0] == got_bd[0] == "IsolationModelError"
          and got_md[1] == got_bd[1] == words_cd
          and "this analysis holds transmission line(s) 'Line C-D'"
          in words_cd and all(w in words_cd for w in want[1:])
          and not left_d,
          "{0} line(s); {1}: {2!r} / {3}; files left {4}".format(
              n_lines, got_md[0], got_md[1][:120], got_bd[0], left_d))
    doc.removeObject(line_cd.Name)
    mat.References = refs
    doc.removeObject(c.Name)
    doc.removeObject(d4.Name)
    doc.recompute()


_UNDER_PYTEST = "pytest" in sys.modules
_UNDER_FREECAD = "FreeCAD" in sys.modules
if (__name__ == "__main__") or (_UNDER_FREECAD and not _UNDER_PYTEST):
    try:
        rc = main()
    except SystemExit:
        raise
    except BaseException as exc:
        import traceback
        traceback.print_exc()
        raise SystemExit("validation failed: {0}".format(exc))
    if rc != 0:
        raise SystemExit("isolation validation failed")
    sys.exit(0)
