# SPDX-License-Identifier: LGPL-2.1-or-later
"""NEC-2's lumped-load circuit rules (LD 0 / 1 / 4), with NO FreeCAD import.

WHY A MODULE OF ITS OWN (2026-10-25, fix load-current-power). These rules
used to live in :mod:`emstudio.objects.load`, which imports FreeCAD at
module level. The per-load current / power read-out
(:mod:`emstudio.post.load_power`) evaluates every load's impedance at every
swept frequency, and its FAST gate (``tests/validation/load_power_parse.py``)
runs under plain python3 on CI, where ``import FreeCAD`` fails — so the
read-out could not have used them there (design review, measured:
``ModuleNotFoundError: No module named 'FreeCAD'``). They moved here
unchanged apart from an optional ``omega_scale`` argument (default 1, so
every existing call gives the same number; nec2++'s reactance constant is
14.55 ppm off NEC-2's, see :mod:`emstudio.post.load_power`), and
:mod:`emstudio.objects.load` re-exports them, so every
existing ``load_mod.circuit_impedance`` / ``load_mod.NEC_LD_TYPE`` caller is
untouched. The gates keep their OWN circuit formulas, on purpose: a gate
that imported these would agree with them by construction.

THE ZERO-MEANS-ABSENT RULE (NEC-2's, measured on nec2c 1.3.1 and nec2++
2.3.4, 2026-10-18 — see ``emstudio/objects/load.py``):

* Series R-L-C (LD 0): Z = R + jwL + 1/(jwC). A zero C is NO capacitor — a
  SHORT, the opposite of what "C = 0" means on a schematic.
* Parallel R-L-C (LD 1): 1/Z = 1/R + 1/(jwL) + jwC, a zero entry being an
  absent (open) branch.
* Fixed R + jX (LD 4): R + jX at every frequency.
"""

from __future__ import annotations

import math

LOAD_TYPES = ["Series R-L-C", "Parallel R-L-C", "Fixed R + jX"]

#: LoadType -> the NEC-2 LD card type number (LDTYP).
NEC_LD_TYPE = {"Series R-L-C": 0, "Parallel R-L-C": 1, "Fixed R + jX": 4}


def circuit_impedance(load_type, r, l, c, x, f_hz, omega_scale=1.0):
    """The load's impedance at ``f_hz`` (complex ohms) under NEC-2's rules:
    a zero R, L or C is an ABSENT element (see the module docstring).

    ``omega_scale`` multiplies omega for L and C only — the engine's own
    reactance constant (:data:`emstudio.post.load_power.NEC2PP_OMEGA_SCALE`
    for the measured nec2++ build, 1 for nec2c). The default, 1, is what
    every caller before 2026-10-25 got, so the run notes are unchanged.
    A parallel load with every branch absent returns complex infinity (the
    writer refuses that load; nec2c would print NaN for it)."""
    w = 2.0 * math.pi * float(f_hz) * float(omega_scale)
    if load_type == "Fixed R + jX":
        return complex(r, x)
    if load_type == "Series R-L-C":
        z = complex(r, w * l)
        if c > 0.0:
            z += 1.0 / (1j * w * c)
        return z
    y = 0j
    if r > 0.0:
        y += 1.0 / r
    if l > 0.0:
        y += 1.0 / (1j * w * l)
    if c > 0.0:
        y += 1j * w * c
    return 1.0 / y if y != 0 else complex("inf")


def element_impedances(load_type, r, l, c, x, f_hz, omega_scale=1.0):
    """Each element's OWN impedance: ``{"r": Z, "l": Z, "c": Z}``, with
    ``None`` for an element that is ABSENT under the zero rule.

    For the element-stress read-out (the voltage across each part of a
    series R-L-C, the current in each branch of a parallel one). The None is
    the point: dividing by an absent element is how a series coil (C = 0)
    or a lossless trap (R = 0) raised ``ZeroDivisionError`` in the first
    design (design review, 2026-10-20) — an absent element has no stress,
    and the read-out shows "—" for it, never a number.

    A Fixed R + jX load is a resistance in series with a FIXED reactance:
    its reactance is reported under ``"l"`` when X > 0 (inductive at this
    frequency) and under ``"c"`` when X < 0 (capacitive), so the voltage
    across it reaches the series V_L / V_C read-out with the right sign of
    reactance; X = 0 is absent."""
    w = 2.0 * math.pi * float(f_hz) * float(omega_scale)
    out = {"r": complex(r, 0.0) if r > 0.0 else None, "l": None, "c": None}
    if load_type == "Fixed R + jX":
        if x > 0.0:
            out["l"] = complex(0.0, x)
        elif x < 0.0:
            out["c"] = complex(0.0, x)
        return out
    if l > 0.0:
        out["l"] = 1j * w * l
    if c > 0.0:
        out["c"] = 1.0 / (1j * w * c)
    return out


def load_values(obj):
    """(LoadType, R_ohm, L_H, C_F, X_ohm) of a load, in SI units — of the
    document object or a run's copy of it alike (FreeCAD-free, so the deck
    writers can read a load without importing the document object's module)."""
    return (str(obj.LoadType),
            float(obj.Resistance.getValueAs("Ohm")),
            float(obj.Inductance.getValueAs("H")),
            float(obj.Capacitance.getValueAs("F")),
            float(obj.Reactance.getValueAs("Ohm")))
