# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: a coax probe in WR90, and what a badly drawn port does.

**Why it exists.** Two things stand on this gate.

1. *Tutorial 43* (docs/TUTORIALS.md). Its blocks are read out of the file and
   executed as the reader's console would execute them, then held to every
   row of its two tables.
2. *The wording of a WARNING.* ``writer._port_inside_metal_notes`` tells the
   user that a port line drawn a little way INTO metal gives a wrong result.
   That was first written as a NOTE calling it harmless; the measurement
   below is why it is a WARNING. If a later openEMS stops doing this, check
   2b fails, and that is the moment to soften the message — not before.

⛳ **MEASURED while this was written (2026-12-31, FreeCAD 26.3, openEMS
0.0.36, the tutorial's model, best |S11| in 8-12 GHz):**

| port line | MeshResolution 30 |
|---|---|
| pin top to wall, exact | -27.1 dB at 10.82 GHz |
| 0.6 mm too long, into the wall | -15.0 dB |
| 3 mm too long, into the pin | -1.4 dB |
| attached to a side face of the pin | -0.15 to -0.24 dB at every frequency |

The same thing on a second model (PML walls, a flange, grids 20 and 30):
exact -23.8 / -31.3 dB; 0.6 mm into the wall -15.9 / -14.2; 1 mm into the pin
-13.4 / -11.2; both -8.7 / -8.1; 3 mm into the pin -1.5 / -1.3.

⚠ **The exact model is NOT converged to a percent, and the tutorial says so.**
MeshResolution 20 / 30 / 40 / 50 / 60 put the dip at 11.30 / 10.82 / 11.36 /
10.88 / 11.24 GHz, -22 to -28 dB deep: a 1 mm gap and a 1.27 mm pin are a few
cells each. The windows below are set to hold that whole spread, and against
what a WRONG port does (15 dB, 1.4 dB, 0 dB), not against the last decibel.

⚠ **Not proved here:** WHY openEMS gives a wrong answer for a line that runs
into metal (the source acting on the buried edges is the suspect); a round
pin; a real connector's dielectric.

SOLVER tier: four short product runs, about two minutes.

Run:  freecadcmd tests/run_gate.py tests/validation/coax_probe_waveguide_openems.py
"""

import os
import re
import shutil
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []

#: Tutorial 43's first table. The dip window holds the five-grid spread
#: (10.82-11.36 GHz) with a quarter gigahertz either side; -18 dB is 4 dB
#: shallower than the shallowest grid's dip and 3 dB deeper than the best a
#: line 0.6 mm too long reached.
DIP_GHZ = (10.6, 11.6)
DIP_MAX_DB = -18.0
S11_9GHZ_DB = (-11.0, -7.0)
#: Second table. A too-long line cost 12 dB on this model and 8-17 dB on the
#: other; 6 dB is half the smallest. 3 mm into the pin never beat -1.3 dB.
#: A port on a face of the pin read -0.15 to -0.24 dB across the band (a line
#: drawn through the pin's inside, 0.00 dB): half a decibel holds both and is
#: nowhere near the next case up (-1.4 dB).
LONG_MIN_LOSS_DB = 6.0
PIN_BEST_DB = -3.0
SHORT_TOL_DB = 0.5
_DOC = os.path.join(_ROOT, "docs", "TUTORIALS.md")


def check(name, ok, detail=""):
    print("  %s %s%s" % ("ok  " if ok else "FAIL", name,
                         (" — " + str(detail)) if detail else ""))
    if not ok:
        FAILURES.append(name)


def _block(tag):
    """One python block of tutorial 43, as written."""
    with open(_DOC, encoding="utf-8") as fh:
        text = fh.read()
    m = re.search(r"<!-- {0} -->\s*```python\n(.*?)```\s*<!-- /{0} -->"
                  .format(re.escape(tag)), text, re.S)
    return m.group(1) if m else None


def _solve(ns, workdir):
    """(freq GHz, |S11| dB, the deck's port WARNINGS) for the model in ns."""
    import numpy as np

    from emstudio.solvers.openems import runner
    from emstudio.solvers.openems import writer as wr

    res = runner.run(ns["ana"], ns["solver"], workdir=workdir)
    deck = [os.path.join(workdir, x) for x in os.listdir(workdir)
            if x.endswith(".py")][0]
    warns = [t for lvl, t in wr.deck_model_notes(deck)
             if lvl == "warning" and "port 1" in t]
    return (np.asarray(res.freq) / 1e9,
            20.0 * np.log10(np.abs(np.asarray(res.s11))), warns)


def main():
    print("== a coax probe in WR90: tutorial 43 and the port-in-metal warnings ==")
    from emstudio.setup.solvers import find_openems_python
    if not find_openems_python():
        print("  skip — openEMS python modules not installed")
        return 0
    try:
        import FreeCAD
    except Exception:
        print("  skip — needs freecadcmd to build the model")
        return 0
    import numpy as np

    tags = ("tutorial-43-coax-probe", "tutorial-43-too-long",
            "tutorial-43-into-the-pin", "tutorial-43-on-the-pin")
    blocks = [_block(t) for t in tags]
    check("1. docs/TUTORIALS.md carries tutorial 43's four blocks, and the "
          "model's port is on the feed LINE, pin top to wall",
          all(blocks) and "port.References = [(feed, \"\")]" in (blocks[0] or "")
          and "V(0, TOP - GAP, PIN_Z), V(0, TOP, PIN_Z)" in (blocks[0] or ""))
    if not all(blocks):
        return _done()

    work = tempfile.mkdtemp(prefix="emstudio_coaxprobe_")
    try:
        FreeCAD.setActiveDocument(FreeCAD.newDocument("coax_probe").Name)
        ns = {}
        exec(compile(blocks[0], tags[0], "exec"), ns)
        print("  .... solving the launcher as drawn")
        f, s, warns = _solve(ns, os.path.join(work, "exact"))
        k = int(np.argmin(s))
        check("2a. the line drawn pin top to wall: no port WARNING, and a "
              "match dip where the tutorial's table puts it",
              warns == [] and np.all(np.isfinite(s))
              and DIP_GHZ[0] <= f[k] <= DIP_GHZ[1] and s[k] <= DIP_MAX_DB,
              "best %.2f dB at %.3f GHz; warnings %r" % (s[k], f[k], warns[:1]))
        s9 = float(s[int(np.argmin(np.abs(f - 9.0)))])
        check("2a2. |S11| at 9 GHz, away from the dip",
              S11_9GHZ_DB[0] <= s9 <= S11_9GHZ_DB[1], "%.2f dB" % s9)
        exact_best = float(s[k])

        exec(compile(blocks[1], tags[1], "exec"), ns)
        print("  .... the line 0.6 mm too long, into the wall")
        f, s, warns = _solve(ns, os.path.join(work, "long"))
        check("2b. MEASURED, and the reason the message is a WARNING: the "
              "line 0.6 mm into the wall is reported with its depth and what "
              "is left in air, and the match really is spoiled",
              len(warns) == 1 and "0.6 mm into 'Guide'" in warns[0]
              and "only 1 mm of the 1.6 mm drawn is in air" in warns[0]
              and float(s.min()) - exact_best >= LONG_MIN_LOSS_DB,
              "best %.2f dB against %.2f dB exact; %r" % (
                  s.min(), exact_best, [w[:70] for w in warns]))

        exec(compile(blocks[2], tags[2], "exec"), ns)
        print("  .... the line 3 mm too long, into the pin")
        f, s, warns = _solve(ns, os.path.join(work, "pin"))
        check("2c. 3 mm into the pin: the same WARNING naming the pin, and "
              "almost everything comes back",
              len(warns) == 1 and "3 mm into 'Pin'" in warns[0]
              and "only 1 mm of the 4 mm drawn is in air" in warns[0]
              and float(s.min()) >= PIN_BEST_DB,
              "best %.2f dB; %r" % (s.min(), [w[:70] for w in warns]))

        exec(compile(blocks[3], tags[3], "exec"), ns)
        print("  .... the port on a side face of the pin")
        f, s, warns = _solve(ns, os.path.join(work, "inside"))
        check("2d. the port attached to a flat side FACE of the pin (its "
              "box has no thickness, its centre line lies on the pin's "
              "surface): the 'shorted' WARNING, and all but total reflection "
              "at every frequency",
              "port.References = [(pin, \"Face1\")]" in blocks[3]
              and len(warns) == 1 and "lies ON the metal of 'Pin'" in warns[0]
              and "it is shorted" in warns[0]
              and float(np.max(np.abs(s))) <= SHORT_TOL_DB,
              "|S11| %.3f to %.3f dB; %r" % (s.min(), s.max(),
                                              [w[:70] for w in warns]))
        FreeCAD.closeDocument(FreeCAD.ActiveDocument.Name)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return _done()


def _done():
    if FAILURES:
        print("COAX PROBE GATE FAILED (%d)" % len(FAILURES))
        return 1
    print("COAX PROBE GATE PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
