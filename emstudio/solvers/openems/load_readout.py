# SPDX-License-Identifier: LGPL-2.1-or-later
"""The per-load current and power read-out of an openEMS run (GUI-free).

Builds ``result.load_power`` from the two probes the deck puts on every
lumped load (lumped._ld_build: a voltage line along the element and a
current loop through its mid-plane, built like openEMS's own lumped-port
probes) and the power the excited port delivered. The shape is the shared
``result.load_power`` contract, which the NEC-2 load read-out
(emstudio/post/load_power.py) is built to as well, so one pane reads both
alike: Results > Loads (emstudio/ui/results_dialog.py) shows it, and its
Export CSV writes it with load_power.write_csv; a failed check's warning
is in the run notes, and — as the NEC-2 runner does — the openEMS runner
adds the one "Loads at ..." note line (load_power.note_line) and writes
loads.csv in the run folder (load_power.write_csv; since 2026-10-25,
runner._load_readout_outputs). (The two halves were built in separate trees and
joined at the v1.15.0 integration, 2026-10-25; gui_smoke renders this
module's dict in that tab.)::

    {"solver": "openems", "freq_hz": [...], "ref_power_w": 1.0,
     "pin_w": [...],                    # delivered to the feed, as solved
     "loads": [{"name", "label", "edge", "load_type",
                "z_ohm", "i_rms_a", "v_pk_v", "p_w", "share",   # lists
                "stress": {"series": {"v_r", "v_l", "v_c"}}      # or
                       # {"parallel": {"i_r", "i_l", "i_c"}}
                }],
     "budget": {"wire_loss_w": None, "network_loss_w": None,
                "remainder_label": "..."},
     "check": {"ok_per_freq": [...], "worst": float, "reason": str,
               "reasons": [str per frequency, "" where it passed]}}

Every list holds one value per frequency of ``freq_hz``. A stress entry is
such a list too (peak volts across a series element, rms amps in a parallel
branch), or None for an element typed 0 (absent). Every per-load number is
PER ``ref_power_w`` DELIVERED: a voltage or a current scales with
sqrt(ref / pin), a power with ref / pin — so a 100 W transmitter's coil
voltage is the 1 W figure times 10.

⚠⚠ SILENT NaN IS THE ENEMY, so nothing here is reported unchecked. At each
frequency the element's measured V/I must agree with the circuit it was
written as (in parallel with the capacitance openEMS keeps across it) within
lumped.READOUT_Z_TOL, the feed must have accepted power, and the loads
together may not take more than all of it (within lumped.READOUT_P_SLACK).
A frequency that fails ANY of these carries NaN in every per-load value and
``ok_per_freq`` False — never a plausible wrong number. ``check.reason``
names the first failure in plain words, and ``check.reasons`` each
frequency's own (the Loads tab, the run note and loads.csv show THAT
frequency's — see build()).

⚠⚠ THE POWER IS THE ELEMENT'S, from the measured VOLTAGE — never the
probes' -0.5 Re(V I*). A lossless or high-Q load carries reactive
volt-amperes thousands of times the power it takes (a parallel 100 nH on the
gate's dipole: 1370 V pk and 2.26 A rms per 1 W delivered at 600 MHz, about
2.2 kVA per W), so a phase error of a few thousandths of a degree between
the two probes becomes a large REAL power. MEASURED (review, 2026-10-21, on
the gate's saved runs): computed from Re(V I*), that lossless coil "took"
11.4 % of the delivered power at 600 MHz with its V/I check passing (V/I
only 0.4-0.75 % off) — a wrong number reported as checked. The element's
own power is well conditioned: 0.5 |V|^2 / R for a parallel element, 0.5
|V / Z_element|^2 R for a series one (the element as WRITTEN — what openEMS
was handed), so a typed lossless load reads exactly 0 and a resistor's
power carries only twice the voltage probe's relative error. The V/I check
is what ties that voltage to the element: a load openEMS does not hold as
written fails it and reads NaN.

Phasors are openEMS's (peak amplitude, its DFT convention). The current
probe's weight follows the port convention, under which a passive element
reads V/I = -Z (the design probe's non-driven port read -50.00 ohm), so the
element's impedance is -V/I.
"""

from __future__ import annotations

import math

try:
    from . import lumped
except ImportError:
    # Loaded BY PATH (a FAST gate does): there is no package to import the
    # sibling from, so it is loaded the same way (estimate.openems_preflight's
    # route for preflight.py). Until 2026-11-02 the package import also failed
    # without FreeCAD (openems/__init__ -> runner -> writer -> FreeCAD).
    import importlib.util as _ilu
    import os as _os
    _spec = _ilu.spec_from_file_location(
        "_emstudio_openems_lumped",
        _os.path.join(_os.path.dirname(_os.path.abspath(__file__)),
                      "lumped.py"))
    lumped = _ilu.module_from_spec(_spec)
    _spec.loader.exec_module(lumped)

#: openEMS solves the fields; the wire and network losses NEC-2 reports have
#: no separate openEMS figure (a conductor's loss is part of the field
#: solution, and there is no transmission-line card), so the remainder is
#: everything the loads did not take.
_REMAINDER = ("radiated, plus any conductor and dielectric loss "
              "(delivered power minus the loads')")
#: ...and with more than one port it also holds what the OTHER ports'
#: terminations absorb: in the gate's own microstrip fixture most of the
#: delivered power leaves through port 2 (S21 near 1), and calling that
#: "radiated" would be wrong (review, 2026-10-21).
_REMAINDER_PORTS = ("radiated, plus any conductor and dielectric loss, plus "
                    "what the other ports' terminations absorb (delivered "
                    "power minus the loads')")

_TYPE = {"Series R-L-C": "series", "Parallel R-L-C": "parallel",
         "Fixed R + jX": "fixed"}


def _nan_list(n):
    return [float("nan")] * n


#: Below this fraction of the sum of its branches' magnitudes, an element's
#: own impedance (series) or admittance (parallel) counts as CANCELLED — a
#: lossless resonance, where it runs to zero — and the mismatch is measured
#: against that floor instead, so float noise cannot blow up a good element.
#: Anywhere else the mismatch is relative to the element itself: a 10 %
#: current error at a lossy parallel LC's resonance is a 10 % error in what
#: the read-out would report, and must fail (normalised by the branch sum it
#: read 1.4 % — measured in openems_lumped_guard while building it).
_CANCEL_FLOOR = 0.1


def _mismatch(rec, f_hz, y_meas):
    """How far the element the probes measure is from the element AS WRITTEN
    (form, values, the C the deck passed), relative to the element itself —
    floored at _CANCEL_FLOOR of its branches' size, so a lossless
    resonance, where its impedance runs to zero or to infinity, cannot blow
    a good element's error up.

    The probes see the element in parallel with the capacitance openEMS
    keeps across its own grid edges after it (``shunt_own_f``; for a parallel
    element with a C that IS the C). A parallel element is compared as an
    admittance against the sum of its branches' magnitudes; a series one has
    that shunt taken off and is compared as an impedance against the sum of
    its elements' magnitudes. (openEMS's Z_FACT rule keeps a series cell's
    reactance at least 20 x the element's at fmax, so the subtraction is
    well conditioned.)"""
    w = 2.0 * math.pi * f_hz
    R, L, C = rec.get("R"), rec.get("L"), rec.get("C")
    y_sh = 1j * w * float(rec["shunt_own_f"])
    if rec["form"] == "series":
        z_el = complex(R or 0.0, w * (L or 0.0))
        scale = (R or 0.0) + w * (L or 0.0)
        if C:
            z_el += 1.0 / (1j * w * C)
            scale += 1.0 / (w * C)
        y_el = y_meas - y_sh
        if y_el == 0 or scale <= 0:
            return float("inf")
        return abs(1.0 / y_el - z_el) / max(abs(z_el),
                                            _CANCEL_FLOOR * scale)
    y_mod = y_sh + (1.0 / R if R else 0.0) + (1.0 / (1j * w * L) if L else 0.0)
    scale = abs(y_sh) + (1.0 / R if R else 0.0) + (1.0 / (w * L) if L else 0.0)
    if scale <= 0:
        return float("inf")
    return abs(y_meas - y_mod) / max(abs(y_mod), _CANCEL_FLOOR * scale)


def element_power(rec, f_hz, v):
    """The power (W, peak-phasor convention) the element AS WRITTEN takes
    with the measured voltage ``v`` across it: 0.5 |V|^2 / R for a parallel
    element (its L and C branches are lossless), 0.5 |V / Z_element|^2 R for
    a series one, 0 for an element with no R. Never from the probes' Re(V I*)
    — see the module docstring for the measurement that ruled that out."""
    R = rec.get("R")
    if not R:
        return 0.0
    if rec["form"] == "series":
        w = 2.0 * math.pi * f_hz
        z = complex(R, w * (rec.get("L") or 0.0))
        if rec.get("C"):
            z += 1.0 / (1j * w * rec["C"])
        return 0.5 * abs(v / z) ** 2 * R if z != 0 else float("nan")
    return 0.5 * abs(v) ** 2 / R


def _stress_layout(rec):
    """(form, [(key, present)]) of a load's stress entry, from the load AS
    TYPED (the user sizes parts by the circuit they typed, whatever form
    openEMS was handed): a series R-L-C shares one current, so the stress is
    the peak VOLTAGE across each element (v_r, v_l, v_c); a parallel one
    shares one voltage, so it is the rms CURRENT in each branch (i_r, i_l,
    i_c). An element typed 0 is ABSENT (NEC-2's convention) and its entry is
    None — never a 0, which would read as "no stress on a part that is
    there"."""
    t = rec["typed"]
    have = [float(t.get(k) or 0.0) > 0.0 for k in ("R", "L", "C")]
    if rec["load_type"] == "Series R-L-C":
        return "series", list(zip(("v_r", "v_l", "v_c"), have))
    return "parallel", list(zip(("i_r", "i_l", "i_c"), have))


def _stress(rec, f_hz, v, scale):
    """The per-element stress at one frequency, ``{key: value}`` for every
    PRESENT element (see _stress_layout), from the measured voltage across
    the load, per ref power. The ELEMENT's current, V / Z_element — not the
    probe's, which also carries the cell's own capacitive current."""
    w = 2.0 * math.pi * f_hz
    t = rec["typed"]
    r, l, c = float(t.get("R") or 0.0), float(t.get("L") or 0.0), \
        float(t.get("C") or 0.0)
    av = abs(v) * math.sqrt(scale)
    if rec["load_type"] == "Series R-L-C":
        z = complex(r, w * l) + (1.0 / (1j * w * c) if c else 0.0)
        i_pk = av / abs(z) if abs(z) > 0 else float("nan")
        return {"v_r": i_pk * r, "v_l": i_pk * w * l,
                "v_c": i_pk / (w * c) if c else float("nan")}
    v_rms = av / math.sqrt(2.0)
    return {"i_r": v_rms / r if r else float("nan"),
            "i_l": v_rms / (w * l) if l else float("nan"),
            "i_c": v_rms * w * c}


def build(info, data, ref_power_w=1.0, n_ports=1):
    """The contract dict from the deck's loads_info.json (``info``) and the
    probe files (``data``: {load property name: rows}, each row (freq_hz,
    V complex, I complex, p_in_w)). Raises ValueError when the inputs cannot
    be paired at all (no loads, a missing file, frequency grids that differ);
    per-frequency trouble is NaN plus ``check``, never an exception.
    ``n_ports``: the analysis' port count, which names what the remainder
    holds (more than one port: the others' terminations too)."""
    recs = list(info.get("loads") or ())
    if not recs:
        raise ValueError("no loads in the run's loads_info.json")
    rows0 = data.get(recs[0]["name"])
    if not rows0:
        raise ValueError("no probe data for load '{0}'".format(
            recs[0]["label"]))
    freq = [float(r[0]) for r in rows0]
    pin = [float(r[3]) for r in rows0]
    nf = len(freq)
    ok = [True] * nf
    reason = ""
    # Each frequency's OWN reason, beside the run's first (``reason``). WHY
    # (v1.15.0 integration, 2026-10-25): the Loads tab, the run note and
    # loads.csv (emstudio.post.load_power, built in a separate tree to the
    # same contract) show ``reasons[k]`` at a refused frequency k and fall
    # back to ``reason`` without it — measured on a real saved box run (13
    # of 121 refused): every refused row then said "at 300 MHz: the feed
    # accepted no power", at 310, 320, ... MHz too. No frequency in it: the
    # reader names the frequency itself.
    reasons = [""] * nf
    worst = 0.0
    loads = []
    for rec in recs:
        rows = data.get(rec["name"])
        if rows is None or len(rows) != nf or any(
                abs(float(a[0]) - b) > 1e-6 * max(1.0, abs(b))
                for a, b in zip(rows, freq)):
            raise ValueError("load '{0}': its probe data does not match the "
                             "run's frequencies".format(rec["label"]))
        typed = rec["typed"]
        # stress: {"series": {"v_r", "v_l", "v_c"}} or {"parallel": {"i_r",
        # "i_l", "i_c"}} — each a list, one value per frequency like every
        # other per-load field, or None for an element that is absent.
        s_form, s_keys = _stress_layout(rec)
        entry = {"name": rec["obj"], "label": rec["label"],
                 "edge": rec["edge"],
                 "load_type": _TYPE.get(rec["load_type"], rec["load_type"]),
                 "z_ohm": [], "i_rms_a": [], "v_pk_v": [], "p_w": [],
                 "share": [],
                 "stress": {s_form: {k: ([] if have else None)
                                     for k, have in s_keys}},
                 "_raw": []}
        for k, (f, v, i, p_in) in enumerate(rows):
            f, v, i, p_in = float(f), complex(v), complex(i), float(p_in)
            entry["z_ohm"].append(lumped.circuit_z(
                rec["load_type"], float(typed.get("R") or 0.0),
                float(typed.get("L") or 0.0), float(typed.get("C") or 0.0),
                f))
            why = ""
            if not all(math.isfinite(x) for x in
                       (v.real, v.imag, i.real, i.imag, p_in)):
                why = "a probe or the feed is not a number"
            elif not p_in > 0.0:
                why = "the feed accepted no power ({0:.3g} W)".format(p_in)
            elif i == 0:
                why = "no current through the load"
            elif v == 0:
                why = "no voltage across the load"
            else:
                m = _mismatch(rec, f, -i / v)
                worst = max(worst, m)
                if m > lumped.READOUT_Z_TOL:
                    why = ("its measured V/I is {0:.1%} off the element as "
                           "written".format(m))
            entry["_raw"].append((f, v, i, p_in, why))
            if why:
                ok[k] = False
                if not reasons[k]:
                    reasons[k] = "load '{0}': {1}".format(rec["label"], why)
                if not reason:
                    reason = "load '{0}' at {1:.6g} MHz: {2}".format(
                        rec["label"], f / 1e6, why)
        loads.append(entry)
    # The power check needs every load at once: shares are of one delivery.
    # Each load's power is its ELEMENT's (element_power: from the measured
    # voltage and the element as written), so it is never negative — the
    # probes' -0.5 Re(V I*) could be (a lossless trap's few-0.01-degree phase
    # error), which is exactly why it is not used.
    for k in range(nf):
        if not ok[k]:
            continue
        p_in = pin[k]
        tot = 0.0
        for entry, rec in zip(loads, recs):
            f, v, i, _p, _w = entry["_raw"][k]
            p = element_power(rec, f, v)
            if not math.isfinite(p):
                ok[k] = False
                reasons[k] = reasons[k] or ("load '{0}': its element's power "
                                            "is not a number".format(
                                                entry["label"]))
                reason = reason or ("load '{0}' at {1:.6g} MHz: its element's "
                                    "power is not a number".format(
                                        entry["label"], f / 1e6))
                continue
            tot += p / p_in
        if ok[k] and tot > 1.0 + lumped.READOUT_P_SLACK:
            ok[k] = False
            reasons[k] = ("the loads take {0:.3g} of the power the feed "
                          "delivered — more than all of it".format(tot))
            reason = reason or ("at {0:.6g} MHz the loads take {1:.3g} of the "
                                "power the feed delivered — more than all of "
                                "it".format(freq[k] / 1e6, tot))
    for entry, rec in zip(loads, recs):
        # The one stress dict ({"series": {...}} or {"parallel": {...}}).
        st = next(iter(entry["stress"].values()))
        for k in range(nf):
            f, v, i, p_in, _w = entry["_raw"][k]
            if not ok[k]:
                # ⚠ NaN in EVERY per-load value at a failed frequency, the
                # stress included: a reader that skipped the check must
                # still see no number, never a plausible wrong one.
                for key in ("i_rms_a", "v_pk_v", "p_w", "share"):
                    entry[key].append(float("nan"))
                for vals in st.values():
                    if vals is not None:
                        vals.append(float("nan"))
                continue
            scale = ref_power_w / p_in
            p = element_power(rec, f, v)
            entry["v_pk_v"].append(abs(v) * math.sqrt(scale))
            entry["i_rms_a"].append(abs(i) / math.sqrt(2.0)
                                    * math.sqrt(scale))
            entry["p_w"].append(p * scale)
            entry["share"].append(p / p_in)
            now = _stress(rec, f, v, scale)
            for key, vals in st.items():
                if vals is not None:
                    vals.append(now[key])
        del entry["_raw"]
    return {"solver": "openems", "freq_hz": freq,
            "ref_power_w": float(ref_power_w), "pin_w": pin,
            "loads": loads,
            "budget": {"wire_loss_w": None, "network_loss_w": None,
                       "remainder_label": (_REMAINDER_PORTS if n_ports > 1
                                           else _REMAINDER)},
            "check": {"ok_per_freq": ok, "worst": float(worst),
                      "reason": reason, "reasons": reasons}}


def read_run(workdir, ref_power_w=1.0, n_ports=1):
    """``build`` from a finished run's directory (loads_info.json and the
    load_<k>.csv files the deck wrote), or None when the run had no loads.

    Raises ValueError (as ``build`` does for inputs it cannot pair) on a
    probe file with NO header line — an empty file, which a run stopped
    before its probes were written leaves behind. WHY: it used to reach
    ``next(fh)`` and raise StopIteration, which the runner's read-out step
    (runner._attach_loads) does not catch — it turns OSError, ValueError,
    KeyError and IndexError into the warning that the loads' numbers are
    missing — so the whole RUN failed although its S-parameters were good
    (engine review, 2026-10-25, finding 6; a fixture in lumped_load_openems
    section 4 pins it)."""
    import json
    import os

    path = os.path.join(workdir, lumped.INFO_FILE)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as fh:
        info = json.load(fh)
    data = {}
    for rec in info.get("loads") or ():
        csv = os.path.join(workdir, "{0}.csv".format(rec["name"]))
        rows = []
        with open(csv, encoding="utf-8") as fh:
            if not fh.readline():
                raise ValueError(
                    "load '{0}': its probe file {1} is empty".format(
                        rec.get("label", rec["name"]),
                        os.path.basename(csv)))
            for ln in fh:
                c = [float(x) for x in ln.split(",")]
                rows.append((c[0], complex(c[1], c[2]), complex(c[3], c[4]),
                             c[5]))
        data[rec["name"]] = rows
    return build(info, data, ref_power_w, n_ports)
