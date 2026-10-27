# SPDX-License-Identifier: LGPL-2.1-or-later
"""Per-load current, voltage and power read-out for lumped loads.

GUI-free and FreeCAD-free: the NEC-2 runner calls it, the results dialog's
Loads tab and the run notes read its object, and its FAST gate
(``tests/validation/load_power_parse.py``) runs it under plain python3 on
REAL solver output. (fix load-current-power, approved by AJ 2026-10-20.)

WHAT IT ANSWERS: for every lumped load (NEC-2 LD 0 / 1 / 4), at every swept
frequency, the current through it, the voltage across it and the power it
burns — absolute, per watt DELIVERED to the feed, and as a share of that
power — plus, inside the load, each element's own stress (the voltage across
each part of a series R-L-C, the current in each branch of a parallel one).
A coil's or trap's power rating, current rating and voltage breakdown are
the numbers a user needs to choose parts, and none of them was shown.

THE SHARED CONTRACT (NEC-2 here; the openEMS probes produce the same object
elsewhere) — ``result.load_power``::

    {"solver": "nec2" | "openems",
     "freq_hz": [the frequencies the solver ACTUALLY used],
     "ref_power_w": 1.0,                 # what every per-load number is per
     "pin_w": [power delivered to the feed(s) per frequency, as solved],
     "loads": [{"name", "label", "edge": "<Label>:EdgeN",
                "load_type": "series" | "parallel" | "fixed",
                "z_ohm": [complex], "i_rms_a": [..], "v_pk_v": [..],
                "p_w": [..], "share": [..] (p / pin),
                "stress": {"series": {"v_r", "v_l", "v_c"}
                           | "parallel": {"i_r", "i_l", "i_c"}}}],
     "budget": {"wire_loss_w": [..] | None, "network_loss_w": [..] | None,
                "remainder_label": str},
     "check": {"ok_per_freq": [bool], "worst": float, "reason": str}}

Every per-load number is per ``ref_power_w`` DELIVERED: currents and
voltages scale with sqrt(P / ref), powers with P / ref (:func:`scale_factors`).
Currents are A RMS (a part's current rating is RMS); voltages are V PEAK
(breakdown is peak). NEC-2's phasors are PEAK (EX is 1 V peak), so
I_rms = |I| / sqrt 2 and P = 0.5 |I|^2 Re Z — measured against NEC's own
STRUCTURE LOSS to 2e-5 .. 7.5e-5 (design probes P1-P3). In ``stress`` an
element that is ABSENT (NEC-2's zero rule) is ``None``; a series element's
voltage is V peak, a parallel branch's current A RMS. A frequency whose
check fails carries NaN in its per-load I / V / P / share / stress values
and ``ok_per_freq`` False — never a silently wrong number. ``z_ohm`` is the
load's own circuit impedance and is kept at every frequency.

Extra keys (a reader must not need them) — ``s11_abs`` on a single-port
run of either solver (|S11| at each frequency, for forward power; openEMS
since 2026-10-26), and NEC-2 only: ``engine``,
``omega_scale``, ``label_hz`` (what NEC printed), ``n_ports``,
per load ``i_raw_a`` (NEC's complex peak current at the deck's own drive),
``tag``/``seg``/``type``, budget ``radiated_w`` / ``structure_loss_w`` /
``wire_below_resolution``, check ``reasons`` / ``checked_per_freq``.

WHERE THE NEC-2 NUMBERS COME FROM: the SWEEP run's own ``case.out``. With no
PT card (the writer writes none) NEC prints a CURRENTS AND LOCATION table
and a POWER BUDGET at EVERY swept frequency, so no deck changes (measured:
13 tables in a 13-point run). The current at a load's (tag, LOCAL segment)
is the current THROUGH it: NEC lumps an LD 0/1/4 impedance at the segment
centre.

THE RUN-TIME CHECK, always on: the loads' total 0.5|I|^2 Re Z must equal
NEC-2's STRUCTURE LOSS within :data:`REL_TOL` with PEC wires, and must not
exceed it with Conductor wires (LD 5: STRUCTURE LOSS then also holds the
wire loss, shown as such). It refuses PER FREQUENCY. ⚠ It checks the SUM,
not each load: a ~1 % load read one segment off moved it only 1e-3, and
lossless loads (R = 0) give 0 = 0 — nothing to check. Where the read-out
looks for each load is pinned by the gates' network-theory anchors (on
their test models), not by this check.

A SECOND refusal, on NEC-2's own budget (review 2026-10-25): a frequency
where NEC-2 loses more than it is given — RADIATED POWER or NETWORK LOSS
below zero by more than :data:`REL_TOL` of INPUT POWER — is refused too.
The loads then agree with STRUCTURE LOSS perfectly well, so the sum check
passes, and the tab showed a coil at "104 %" of the delivered power with
"radiated -4.31 W" (measured: a 1.5 m whip, a 25 ohm + 560 uH coil on a
one-segment wire between 21-segment wires, nec2c 1.3.1). That is NEC-2's
segmentation failing, not a number to choose a part by.

THE BUDGET'S REMAINDER (:func:`budget_parts`) is NEC-2's own RADIATED POWER
when the read-out carries it — never delivered minus the loads. The loads'
total is built from 5-figure currents and may differ from STRUCTURE LOSS by
up to the check's 5e-4; as a difference, all of that landed in "radiated",
and on a low-efficiency antenna that is most of the figure: a 15 m VLF mast
with an 8 ohm + 30 mH base coil showed radiated 9-47 % off NEC-2's own
(which rises smoothly as f^2), at 22-26 kHz, with the check passing at every
frequency (measured, review 2026-10-25).
"""

from __future__ import annotations

import csv
import math
import re

#: The ONE tolerance of the run-time check, relative to NEC-2's STRUCTURE
#: LOSS. NEC prints currents and the budget to 5 significant figures, which
#: bounds the residual at ~1.5e-4 (|I|^2 doubles a current's 5e-5); measured
#: 2.2e-5 .. 7.5e-5 on nec2c 1.3.1 and 1.9e-5 on nec2++ 2.3.4 over every
#: probe deck (design, 2026-10-20). 5e-4 is 3x that bound — and a third of
#: the smallest mutant effect measured (a ~1 % load one segment off, 1.0e-3).
REL_TOL = 5e-4

#: Absolute floor of the check, as a fraction of the delivered power: when a
#: model's loads are lossless NEC prints STRUCTURE LOSS 0.0000E+00 and the
#: loads' total is exactly 0 (Re Z = 0), and float residue far below any
#: printed figure must not refuse it.
ABS_FLOOR = 1e-12

#: How far NEC's printed frequency label may sit from the FR card's
#: frequency: 5 significant figures round by at most half a unit in the
#: fifth, 5e-5 relative (at a mantissa of 1.0000). 5.5e-5 allows float
#: residue; anything beyond it means the output is not this deck's.
LABEL_TOL = 5.5e-5

#: nec2++ evaluates every load's L and C at omega x 299.8e6 / 299,795,638 =
#: 1 + 14.55 ppm: necpp takes the wavelength from c = 1/sqrt(mu0 *
#: 8.854e-12) (electromag.cpp) but keeps NEC-2's reactance constant
#: tpcj = j * 1.883698955e9 = j * 2*pi*299.8e6 (nec_context.cpp, load()) —
#: 14.55 ppm is that ratio of necpp's constants; measured 14.6 ppm on the VM
#: build (2026-10-18) and fitted +14.81 ppm from lumped_load_nec2's
#: residuals there (2026-10-25). Invisible on almost every load — beside a
#: high-Q trap's resonance it is not: read at omega x 1, the repo's REAL
#: nec2++ Q-200 trap output (trap_q200_nec2pp.out) is refused at 16 of 19
#: points, worst 3.0e-3 — a FALSE refusal of a correct model. So Z_load is
#: evaluated at THAT engine's omega.
NEC2PP_OMEGA_SCALE = 299.8e6 / 299795638.0

#: The power budget's remainder, as NEC-2 computes it: RADIATED POWER is
#: INPUT - STRUCTURE - NETWORK (measured to 3.3e-5 under GN 2). Over a
#: FINITE ground it therefore holds the ground loss too, and NEC-2 cannot
#: separate the two — so the label says so, and claims no radiation
#: efficiency there.
REMAINDER_RADIATED = "radiated"
REMAINDER_WITH_GROUND = "radiated + absorbed by the ground"

#: The UI's LoadType -> the contract's load_type.
_KIND = {"Series R-L-C": "series", "Parallel R-L-C": "parallel",
         "Fixed R + jX": "fixed"}

_NAN = float("nan")


class LoadPowerError(RuntimeError):
    """The read-out could not be built at all (no FR card, an unreadable
    output). The runner turns it into a run WARNING — never a failed run."""


def omega_scale(engine):
    """The factor on omega at which ``engine`` evaluates a load's L and C:
    :data:`NEC2PP_OMEGA_SCALE` for ANY binary that calls itself nec2++ —
    ``"nec2++"`` (the measured one-click build, named by
    :func:`emstudio.solvers.base.nec2_engine` from its SHA-256) and
    :data:`~emstudio.solvers.base.NEC2PP_UNMEASURED` (any other nec2++, e.g.
    the macOS build EMStudio's install hint compiles from necpp master, or a
    distribution's package) — and 1 for nec2c and anything else.

    WHY ANY nec2++ (review 2026-10-25): the 14.55 ppm is in necpp's SOURCE
    (its two constants, see :data:`NEC2PP_OMEGA_SCALE`), not in one build —
    necpp master read the same day still carries both. Until then only the
    measured build got it, and every other nec2++ was read at nec2c's omega:
    on the real nec2++ Q-200 trap output that refused 16 of 19 correct
    points, and at the 3 it passed P was 4.6e-4 and V 2.3e-4 off. A build
    PATCHED to NEC-2's constants would be read 14.55 ppm off instead: a
    lossy high-Q trap near resonance is then refused there, and a lossless
    one's (R = 0) voltage and branch currents near resonance can be off by
    percent with nothing to refuse them (the sum check sees 0 = 0). No such
    build is known; the one-click build is the measured one."""
    return NEC2PP_OMEGA_SCALE if str(engine or "").startswith("nec2++") \
        else 1.0


# ---------------------------------------------------------------------------
# the deck NEC-2 actually ran
# ---------------------------------------------------------------------------
def _cards(path):
    """[(name, [fields])] for every card of a NEC-2 deck (comma or space
    separated, as NEC reads them)."""
    out = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            s = line.strip()
            if len(s) < 2:
                continue
            name = s[:2].upper()
            out.append((name, [t for t in re.split(r"[,\s]+", s[2:].strip())
                               if t]))
    return out


def read_deck(path):
    """What the read-out needs from the deck NEC-2 ran::

        {"freq_hz": [f_i], "lossy_wires": bool, "network": bool,
         "ground": "free" | "perfect" | "finite", "n_ports": int}

    ``freq_hz`` is what the FR card ENCODES — start + i x step, at the
    precision the card was written with — NOT NEC's printed labels, which
    are rounded to 5 significant figures. Evaluating a load at the label
    was the design's first plan; on a sweep from 13.9915 MHz in 1 kHz steps
    every label is 35.7 ppm off, and a Q-200 trap's sum check then missed
    by up to 7.1e-3 at 18 of 19 points (design review, measured on nec2c):
    a correct model refused. Raises LoadPowerError unless there is exactly
    one FR card, linear (IFRQ 0) — the only kind the writer emits."""
    cards = _cards(path)
    frs = [f for n, f in cards if n == "FR"]
    if len(frs) != 1:
        raise LoadPowerError("the deck has {0} FR cards, not one".format(
            len(frs)))
    fr = frs[0]
    try:
        ifrq, nfrq = int(fr[0]), int(fr[1])
        fmhz = float(fr[4])
        dmhz = float(fr[5]) if len(fr) > 5 else 0.0
    except (ValueError, IndexError):
        raise LoadPowerError("the deck's FR card is unreadable: {0!r}".format(
            ",".join(fr)))
    if ifrq != 0 or nfrq < 1:
        raise LoadPowerError("the deck's FR card is not a linear sweep "
                             "(IFRQ {0}, NFRQ {1})".format(ifrq, nfrq))
    ld_types = set()
    for n, f in cards:
        if n == "LD" and f:
            try:
                ld_types.add(int(f[0]))
            except ValueError:
                pass
    gn = [f for n, f in cards if n == "GN"]
    ge = [f for n, f in cards if n == "GE"]
    ground = "free"
    if ge and ge[-1] and ge[-1][0] not in ("0",) and gn:
        try:
            g = int(gn[-1][0])
        except ValueError:
            g = -1
        ground = {1: "perfect", 0: "finite", 2: "finite"}.get(g, "free")
    return {
        "freq_hz": [(fmhz + i * dmhz) * 1e6 for i in range(nfrq)],
        # LD 5 = wire conductivity: STRUCTURE LOSS then holds wire loss too
        "lossy_wires": 5 in ld_types,
        "network": any(n in ("TL", "NT") for n, _f in cards),
        "ground": ground,
        "n_ports": sum(1 for n, f in cards if n == "EX" and f[:1] == ["0"]),
    }


# ---------------------------------------------------------------------------
# the read-out
# ---------------------------------------------------------------------------
def _stress_keys(kind):
    return (("series", ("v_r", "v_l", "v_c")) if kind != "parallel"
            else ("parallel", ("i_r", "i_l", "i_c")))


def nec2_load_power(deck_path, out_path, loads, engine="", result_freq=None,
                    s11_abs=None, ref_power_w=1.0):
    """``result.load_power`` for a NEC-2 sweep (see the module docstring).

    ``loads``: the writer's load report (``result.meta["loads"]``) — each
    with ``label``, ``type``, ``r``/``l``/``c``/``x`` (SI) and the deck
    ``tag``/``seg`` it landed on (LOCAL segment). ``engine``: the name
    :func:`emstudio.solvers.base.nec2_engine` gave the binary that ran.
    ``result_freq``: the SweepResult's frequencies, used ONLY to line the
    two up by ORDER (they are NEC's printed labels). Returns None for no
    loads. Raises LoadPowerError / NecParseError when nothing can be read —
    the runner catches both; a frequency that cannot be used is refused in
    the returned object instead."""
    from emstudio.solvers.nec2 import parser

    if not loads:
        return None
    deck = read_deck(deck_path)
    freqs = deck["freq_hz"]
    nf = len(freqs)
    blocks = parser.parse_load_currents(
        out_path, [(int(ld["tag"]), int(ld["seg"])) for ld in loads])
    scale = omega_scale(engine)
    ref = float(ref_power_w)

    reasons = [""] * nf
    if len(blocks) != nf:
        # By ORDER is the only safe alignment (two points closer than 5
        # figures print identically), so a count mismatch refuses them all.
        why = ("NEC-2 printed {0} frequency blocks for an FR card of {1}"
               .format(len(blocks), nf))
        reasons = [why] * nf
    if result_freq is not None and len(result_freq) != nf:
        why = ("the sweep has {0} frequencies and the FR card {1}".format(
            len(result_freq), nf))
        reasons = [why] * nf

    out_loads = []
    for ld in loads:
        kind = _KIND.get(str(ld.get("type")), "")
        side, keys = _stress_keys(kind)
        out_loads.append({
            "name": str(ld.get("name") or ld.get("label") or ""),
            "label": str(ld.get("label") or ""),
            "edge": str(ld.get("edge") or ""),
            "load_type": kind,
            "type": str(ld.get("type")),
            "tag": int(ld["tag"]), "seg": int(ld["seg"]),
            "z_ohm": [], "i_rms_a": [], "v_pk_v": [], "p_w": [], "share": [],
            "i_raw_a": [],
            "stress": {side: {k: [] for k in keys}},
        })

    pin_w, label_hz = [], []
    wire, below, network, radiated, struct = [], [], [], [], []
    ok_per, checked, worst = [], [], _NAN
    for k in range(nf):
        f = freqs[k]
        blk = blocks[k] if k < len(blocks) else None
        label_hz.append(blk["label_hz"] if blk else _NAN)
        why = reasons[k]
        if not why and blk["error"]:
            why = blk["error"]
        if not why and abs(blk["label_hz"] - f) > LABEL_TOL * f:
            why = ("NEC-2 printed {0:.6g} MHz where the FR card encodes "
                   "{1:.9g} MHz".format(blk["label_hz"] / 1e6, f / 1e6))
        if (not why and result_freq is not None
                and abs(float(result_freq[k]) - blk["label_hz"])
                > 1e-9 * max(f, 1.0)):
            why = ("the sweep's frequency {0:.6g} MHz is not this block's "
                   "{1:.6g} MHz".format(float(result_freq[k]) / 1e6,
                                        blk["label_hz"] / 1e6))
        bud = blk["budget"] if blk else {}
        if not why:
            missing = [key for key in parser.BUDGET_KEYS if key not in bud]
            if missing:
                why = "NEC-2 printed no {0}".format(" or ".join(missing))
        pin = bud.get("INPUT POWER", _NAN)
        if not why and not pin > 0.0:
            why = "NEC-2's INPUT POWER is {0:g} W, not positive".format(pin)
        rows = []
        for ld, o in zip(loads, out_loads):
            z = _circuit(ld, f, scale)
            o["z_ohm"].append(z)
            i = blk["i"].get((o["tag"], o["seg"])) if blk else None
            if not why and i is None:
                why = ("no current for '{0}' at wire {1} segment {2}".format(
                    o["label"], o["tag"], o["seg"]))
            if not why and not (math.isfinite(z.real)
                                and math.isfinite(z.imag)):
                why = "'{0}' has no finite impedance here".format(o["label"])
            rows.append((ld, o, i, z))
        s_loss = bud.get("STRUCTURE LOSS", _NAN)
        sum_p = _NAN
        if not why:
            sum_p = sum(0.5 * abs(i) ** 2 * z.real for _ld, _o, i, z in rows)
            floor = ABS_FLOOR * pin
            if deck["lossy_wires"]:
                # LD 5: STRUCTURE LOSS = loads + wire loss, so ONE-SIDED.
                excess = sum_p - s_loss
                res = max(0.0, excess) / max(s_loss, floor)
                bad = excess > REL_TOL * s_loss + floor
            else:
                res = abs(sum_p - s_loss) / max(s_loss, floor)
                bad = abs(sum_p - s_loss) > REL_TOL * s_loss + floor
            worst = res if not worst == worst else max(worst, res)
            if bad:
                why = ("the loads' total 0.5|I|^2 Re Z, {0:.5g} W, {1} "
                       "NEC-2's STRUCTURE LOSS, {2:.5g} W, by {3:.2g} "
                       "(limit {4:g})".format(
                           sum_p, "exceeds" if deck["lossy_wires"]
                           else "differs from", s_loss, res, REL_TOL))
        if not why:
            # NEC-2's OWN budget, which the sum check cannot see (the loads
            # agree with STRUCTURE LOSS; STRUCTURE LOSS is what is wrong):
            # INPUT = RADIATED + STRUCTURE + NETWORK, so a negative RADIATED
            # or NETWORK term means more is lost than delivered — a load's
            # share above 100 %. REL_TOL of INPUT POWER is the margin: a
            # term that small is within NEC-2's rounding of a near-zero
            # figure (VLF radiation is ~6e-5 of INPUT, positive), while the
            # case that prompted this was -4.3 % (see the module docstring).
            for key in ("RADIATED POWER", "NETWORK LOSS"):
                if bud[key] < -REL_TOL * pin:
                    why = ("NEC-2's own power budget is unphysical here: its "
                           "{0} is {1:.5g} W of an INPUT POWER of {2:.5g} W "
                           "(more lost than delivered) — check the "
                           "segmentation around the loads".format(
                               key, bud[key], pin))
                    break
        ok = not why
        reasons[k] = why
        ok_per.append(ok)
        # Nothing to compare: every load lossless (Re Z = 0, so the loads'
        # total is exactly 0). On PEC wires the check is then 0 = 0; on
        # Conductor wires it is 0 <= STRUCTURE LOSS — true whatever the
        # currents are, so it compared nothing either (review 2026-10-25:
        # it was counted as checked there, and the budget line left out its
        # "nothing to compare" remark).
        checked.append(ok and sum_p != 0.0)
        pin_w.append(pin if pin == pin else _NAN)
        kp = ref / pin if ok else _NAN
        kiv = math.sqrt(kp) if ok else _NAN
        for ld, o, i, z in rows:
            if not ok:
                for key in ("i_rms_a", "v_pk_v", "p_w", "share"):
                    o[key].append(_NAN)
                o["i_raw_a"].append(complex(_NAN, _NAN))
                for side, d in o["stress"].items():
                    for key in d:
                        d[key].append(_NAN)
                continue
            v = i * z
            p = 0.5 * abs(i) ** 2 * z.real
            o["i_rms_a"].append(abs(i) / math.sqrt(2.0) * kiv)
            o["v_pk_v"].append(abs(v) * kiv)
            o["p_w"].append(p * kp)
            o["share"].append(p / pin)
            o["i_raw_a"].append(i)
            el = _elements(ld, f, scale)
            for side, d in o["stress"].items():
                for key in d:
                    ze = el[key[-1]]
                    if ze is None:
                        d[key].append(None)
                    elif side == "series":
                        d[key].append(abs(i * ze) * kiv)          # V peak
                    else:
                        d[key].append(abs(v / ze) / math.sqrt(2.0) * kiv)
        sl = s_loss if ok else _NAN
        struct.append(sl * kp if ok else _NAN)
        radiated.append(bud.get("RADIATED POWER", _NAN) * kp if ok else _NAN)
        network.append(bud.get("NETWORK LOSS", _NAN) * kp if ok else _NAN)
        w = (sl - sum_p) if ok else _NAN
        wire.append(w * kp if ok else _NAN)
        # Wire loss is a DIFFERENCE of two 5-figure numbers: under 5e-4 of
        # STRUCTURE LOSS it is print noise (the prototype printed "wire
        # -0.001 %" on PEC; with loads at 99.44 % the print error was ~70 %
        # of a 0.015 % wire figure — design review), so it is not a number.
        below.append(ok and w < REL_TOL * sl + ABS_FLOOR * pin)

    # A stress element that is absent is None for the WHOLE sweep (the zero
    # rule does not depend on frequency): collapse its list to None.
    for o in out_loads:
        for side, d in o["stress"].items():
            for key in list(d):
                if any(v is None for v in d[key]):
                    d[key] = None

    bad = [k for k in range(nf) if not ok_per[k]]
    if bad:
        shown = "; ".join("{0:.6g} MHz: {1}".format(freqs[k] / 1e6,
                                                    reasons[k])
                          for k in bad[:3])
        reason = "not shown at {0} of {1} frequencies — {2}{3}".format(
            len(bad), nf, shown, "; ..." if len(bad) > 3 else "")
    else:
        reason = ""
    return {
        "solver": "nec2",
        "freq_hz": list(freqs),
        "ref_power_w": ref,
        "pin_w": pin_w,
        "loads": out_loads,
        "budget": {
            "wire_loss_w": wire if deck["lossy_wires"] else None,
            "network_loss_w": network if deck["network"] else None,
            "remainder_label": (REMAINDER_WITH_GROUND
                                if deck["ground"] == "finite"
                                else REMAINDER_RADIATED),
            "wire_below_resolution": below if deck["lossy_wires"] else None,
            "radiated_w": radiated,
            "structure_loss_w": struct,
        },
        "check": {"ok_per_freq": ok_per, "worst": worst, "reason": reason,
                  "reasons": reasons, "checked_per_freq": checked},
        "engine": engine,
        "omega_scale": scale,
        "label_hz": label_hz,
        "n_ports": deck["n_ports"],
        "ground": deck["ground"],
        # |S11| only for ONE excited port: with several, the sweep's s11 is
        # port 1's active reflection (parse_output keeps the first row) while
        # the reference above is the power into ALL ports together, so the
        # forward-power formula the CSV header gives would be wrong (review
        # 2026-10-25). None, rather than a number that misleads.
        "s11_abs": ([float(v) for v in s11_abs]
                    if s11_abs is not None and deck["n_ports"] <= 1
                    else None),
    }


def _circuit(ld, f, scale):
    from emstudio.objects.load_circuit import circuit_impedance

    return circuit_impedance(str(ld.get("type")), float(ld.get("r", 0.0)),
                             float(ld.get("l", 0.0)), float(ld.get("c", 0.0)),
                             float(ld.get("x", 0.0)), f, scale)


def _elements(ld, f, scale):
    from emstudio.objects.load_circuit import element_impedances

    return element_impedances(str(ld.get("type")), float(ld.get("r", 0.0)),
                              float(ld.get("l", 0.0)),
                              float(ld.get("c", 0.0)),
                              float(ld.get("x", 0.0)), f, scale)


# ---------------------------------------------------------------------------
# reading it: scale, words, CSV
# ---------------------------------------------------------------------------
def scale_factors(lp, delivered_w):
    """(factor on powers, factor on currents and voltages) that turn the
    object's per-``ref_power_w`` numbers into per-``delivered_w``: P scales
    with the power, I and V with its square root (exactly: NEC-2 is linear —
    a 10 V and a 1 V drive gave per-watt numbers equal to 5.6e-16)."""
    kp = float(delivered_w) / float(lp.get("ref_power_w") or 1.0)
    return kp, math.sqrt(kp)


def _num(v):
    """3 significant figures, never fewer than the integer digits, no
    exponent between 1e-3 and 1e6 — '0.0736', '95.4', '1976', '10312'."""
    if v is None or not math.isfinite(v):
        return "—"
    a = abs(v)
    if a == 0.0:
        return "0"
    if a < 1e-3 or a >= 1e6:
        return "{0:.3g}".format(v)

    def places(x):
        return max(0, 3 - (int(math.floor(math.log10(x))) + 1))

    text = "{0:.{1}f}".format(v, places(a))
    # Rounding can carry into a new integer digit (99.952 at 1 place is
    # "100.0", 4 figures — review 2026-10-25): count the digits again on
    # the ROUNDED value and re-format, so it reads "100".
    r = abs(float(text))
    if r and places(r) != places(a):
        text = "{0:.{1}f}".format(v, places(r))
    return text


def pct(share):
    """A share of delivered power as '97.6 %' (3 significant figures)."""
    return "—" if share is None or not math.isfinite(share) else \
        "{0} %".format(_num(100.0 * share))


def fmt(v):
    """The read-out's number format (see :func:`_num`), for the dialog."""
    return _num(v)


def delivered_words(lp):
    """'the feed' / 'the 2 feeds together' — where the delivered power
    goes in."""
    n = int(lp.get("n_ports") or 1)
    return "the feed" if n <= 1 else "the {0} feeds together".format(n)


def budget_parts(lp, k, delivered_w):
    """The power budget at sweep point ``k``, per ``delivered_w`` W — what
    the Loads tab's budget line says, worked out here (GUI-free) so the
    FAST gate can hold it against NEC-2's own figures::

        {"loads_w", "wire_w" (None: no wire term), "wire_below" (bool),
         "network_w" (None: no network term), "remainder_w",
         "remainder_label", "remainder_from": "solver" | "difference",
         "remainder_below" (bool)}

    THE REMAINDER is the solver's own figure when the object carries one
    (``budget["radiated_w"]``: NEC-2's RADIATED POWER, computed by NEC in
    double precision and printed to 5 figures of ITSELF), and delivered
    minus the other terms only for a read-out without it (the shared
    contract does not require it). WHY (review 2026-10-25): the loads' total
    comes from 5-figure currents and may differ from STRUCTURE LOSS by up
    to the check's 5e-4 of it; as a difference all of that lands in the
    remainder, and when the antenna's efficiency is low — the VLF and
    small-loaded-antenna case, where efficiency is THE number — that is
    most of it: a 15 m VLF mast's "radiated" was 9-47 % off NEC-2's own,
    up and down with frequency, while NEC's figure rose smoothly as f^2.
    ``remainder_below``: a NEGATIVE solver remainder small enough not to be
    refused (within :data:`REL_TOL` of the delivered power, see
    nec2_load_power) is shown as "below resolution", never as a negative
    power. Only meaningful where the check passed (``ok_per_freq[k]``)."""
    b = lp["budget"]
    kp = float(delivered_w) / float(lp.get("ref_power_w") or 1.0)
    loads = sum(o["p_w"][k] for o in lp["loads"]) * kp
    out = {"loads_w": loads, "wire_w": None, "wire_below": False,
           "network_w": None,
           "remainder_label": b.get("remainder_label") or "remainder",
           "remainder_below": False}
    rest = loads
    if b.get("wire_loss_w") is not None:
        out["wire_w"] = b["wire_loss_w"][k] * kp
        out["wire_below"] = bool((b.get("wire_below_resolution")
                                  or [False] * (k + 1))[k])
        rest += out["wire_w"]
    if b.get("network_loss_w") is not None:
        out["network_w"] = b["network_loss_w"][k] * kp
        rest += out["network_w"]
    rad = b.get("radiated_w")
    if rad is not None and k < len(rad) and math.isfinite(rad[k]):
        out["remainder_w"] = rad[k] * kp
        out["remainder_from"] = "solver"
        out["remainder_below"] = out["remainder_w"] < 0.0
    else:
        out["remainder_w"] = float(delivered_w) - rest
        out["remainder_from"] = "difference"
    return out


def highest(lp):
    """(load, share, frequency) of the highest share over every frequency
    the check passed, or None when none did."""
    best = None
    ok = lp["check"]["ok_per_freq"]
    for o in lp["loads"]:
        for k, s in enumerate(o["share"]):
            if ok[k] and math.isfinite(s) and (best is None or s > best[1]):
                best = (o, s, lp["freq_hz"][k])
    return best


def pattern_note(lp, result, freqs=None):
    """The "Loads at ..." line BOTH runners write (the NEC-2 runner's
    read_load_power, the openEMS runner's _load_readout_outputs): at the
    sweep point ``result.pattern_frequency()`` names — the best match on a
    resonant sweep, the band centre on a flat one, in its own words —
    taken as the nearest of ``freqs`` (default: the read-out's own list;
    the NEC-2 runner passes the sweep's, which it indexes by). ONE place
    for the choice of words, so "from the same code" holds for it too: the
    gate review of 2026-10-25 found the conditional copied into the openEMS
    runner, where no check read it — an always-"best match" there passed,
    and a flat S11 (a heavily loaded antenna) labelled "best match" is the
    bug the NEC-2 design review of 2026-10-20 fixed."""
    import numpy as np

    f_pf, flat_note = result.pattern_frequency()
    fs = lp["freq_hz"] if freqs is None else freqs
    k = int(np.argmin(np.abs(np.asarray(fs, dtype=float) - float(f_pf))))
    return note_line(lp, k,
                     "band centre: S11 flat" if flat_note else "best match")


def note_line(lp, k, how):
    """The ONE run-note line: every load at sweep point ``k`` (the best
    match, or the band centre on a flat S11 — ``how`` says which, in
    pattern_frequency()'s own words), the highest share over the sweep, and
    where every frequency is. ONE line for all loads: the results pane shows
    four notes before '... and N more', and a 3-load model already spends
    three of them on placement."""
    f = lp["freq_hz"][k]
    if not lp["check"]["ok_per_freq"][k]:
        # Point the reader where the numbers ARE — and when no frequency
        # passed there are none, which the line must not imply (review
        # 2026-10-25: it said "Every frequency the check passed" at 0 of 13).
        where = ("Every frequency the check passed: Results > Loads."
                 if any(lp["check"]["ok_per_freq"]) else
                 "The check refused every frequency; Results > Loads gives "
                 "each one's reason.")
        return ("Loads at {0:.6g} MHz ({1}): not shown — {2}. {3}".format(
                    f / 1e6, how, lp["check"]["reasons"][k]
                    if "reasons" in lp["check"] else lp["check"]["reason"],
                    where))
    parts = ["'{0}' {1} ({2} A rms, {3} V pk)".format(
        o["label"], pct(o["share"][k]), _num(o["i_rms_a"][k]),
        _num(o["v_pk_v"][k])) for o in lp["loads"]]
    text = ("Loads at {0:.6g} MHz ({1}), per {2:g} W delivered to {3}: {4}."
            .format(f / 1e6, how, lp["ref_power_w"], delivered_words(lp),
                    "; ".join(parts)))
    top = highest(lp)
    if top is not None and len(lp["freq_hz"]) > 1:
        text += " Highest over the sweep: '{0}' {1} at {2:.6g} MHz.".format(
            top[0]["label"], pct(top[1]), top[2] / 1e6)
    bad = lp["check"]["ok_per_freq"].count(False)
    if bad:
        text += " Not shown at {0} frequenc{1} (run-time check).".format(
            bad, "y" if bad == 1 else "ies")
    return text + " Every frequency: Results > Loads."


#: The CSV's value columns, in order (see :func:`write_csv`).
CSV_COLUMNS = ("freq_hz", "load_name", "load_label", "edge", "load_type",
               "z_re_ohm", "z_im_ohm", "i_rms_a", "i_pk_a", "v_pk_v",
               "v_rms_v", "p_w", "share", "v_r_pk_v", "v_l_pk_v", "v_c_pk_v",
               "i_r_rms_a", "i_l_rms_a", "i_c_rms_a", "s11_abs", "refused")


def write_csv(lp, path, delivered_w=None):
    """``loads.csv``: one row per load per frequency, per ``delivered_w``
    (default: the object's ``ref_power_w``, 1 W). The header comment says
    the reference and the conventions; it carries BOTH peak and RMS so
    nobody has to guess which, and — on a single-port run — |S11| so forward
    power can be derived (delivered / (1 - |S11|^2) from a source matched to
    the port's z0). With several excited ports ``s11_abs`` is EMPTY: the
    sweep's S11 is then port 1's active reflection while "delivered" is the
    total into every port, and the formula would be wrong (review
    2026-10-25). A refused frequency's value cells are EMPTY and
    ``refused`` says why — an empty cell is not a number a spreadsheet can
    mistake for one."""
    ref = float(lp.get("ref_power_w") or 1.0)
    pw = ref if delivered_w is None else float(delivered_w)
    kp, kiv = scale_factors(lp, pw)
    ok = lp["check"]["ok_per_freq"]
    reasons = lp["check"].get("reasons") or [lp["check"]["reason"]] * len(ok)
    s11 = lp.get("s11_abs")

    def num(v):
        return "" if v is None or not math.isfinite(v) else "{0:.9g}".format(v)

    with open(path, "w", newline="", encoding="utf-8") as fh:
        fh.write("# EMStudio per-load current and power read-out ({0}{1})\n"
                 .format(lp.get("solver", "?"),
                         ", engine " + lp["engine"] if lp.get("engine")
                         else ""))
        fh.write("# reference: {0:g} W DELIVERED to {1} (the solver's input "
                 "power, all excited ports together; mismatch loss "
                 "EXCLUDED)\n".format(pw, delivered_words(lp)))
        fh.write("# currents A RMS (i_rms_a) and A peak (i_pk_a); voltages "
                 "V peak (v_pk_v) and V RMS (v_rms_v); power W; share = "
                 "p_w / delivered\n")
        fh.write("# element stress: series R-L-C voltage across each "
                 "element, V peak (v_r_pk_v, v_l_pk_v, v_c_pk_v; a Fixed "
                 "R + jX load's reactance under v_l if X > 0, v_c if X < 0); "
                 "parallel R-L-C current in each branch, A RMS; empty = "
                 "element absent (NEC-2: 0 means absent)\n")
        fh.write("# a frequency the run-time check refused has empty value "
                 "cells and its reason under 'refused'\n")
        fh.write("# s11_abs: |S11| at the port, for forward power = delivered "
                 "/ (1 - |S11|^2) from a source matched to its z0 — "
                 "single-port runs only; {0}\n".format(
                     "this run has one port" if s11 is not None else
                     "EMPTY here ({0} excited ports: delivered is their "
                     "total)".format(lp.get("n_ports")) if (lp.get("n_ports")
                                                            or 1) > 1
                     else "not available for this run"))
        w = csv.writer(fh)
        w.writerow(CSV_COLUMNS)
        for k, f in enumerate(lp["freq_hz"]):
            for o in lp["loads"]:
                z = o["z_ohm"][k]
                st = {}
                for side, d in o["stress"].items():
                    for key, vals in d.items():
                        st[key] = None if vals is None else vals[k]
                good = ok[k]
                i_rms = o["i_rms_a"][k] * kiv if good else None
                v_pk = o["v_pk_v"][k] * kiv if good else None
                row = [num(f), o["name"], o["label"], o["edge"],
                       o["load_type"], num(z.real), num(z.imag),
                       num(i_rms), num(i_rms * math.sqrt(2.0) if good
                                       else None),
                       num(v_pk), num(v_pk / math.sqrt(2.0) if good
                                      else None),
                       num(o["p_w"][k] * kp if good else None),
                       num(o["share"][k] if good else None)]
                for key in ("v_r", "v_l", "v_c", "i_r", "i_l", "i_c"):
                    v = st.get(key)
                    row.append(num(v * kiv if good and v is not None
                                   else None))
                row.append(num(s11[k]) if s11 is not None else "")
                row.append("" if good else reasons[k])
                w.writerow(row)
    return path
