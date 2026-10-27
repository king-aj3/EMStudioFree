# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: the per-load current / voltage / power read-out (NEC-2).

WHY IT EXISTS (fix load-current-power, approved by AJ 2026-10-20). A lumped
load — a loading coil, a trap, a resistor — has a current rating, a power
rating and a voltage it breaks down at, and until v1.15.0 EMStudio showed
none of it: the run notes said where each load landed and its impedance,
nothing about what it carries. NEC-2 had printed the answer all along: with
no PT card it writes a CURRENTS AND LOCATION table and a POWER BUDGET at
EVERY swept frequency. ``emstudio.post.load_power`` reads them into
``result.load_power``: per load, per frequency, I (A rms), V (V peak), P,
the share of the power DELIVERED to the feed, and each element's own stress.

THE ANCHORS are outside the read-out's code: NEC-2's own printout of every
row and of its power budget, read by THIS file's own reader (whitespace
tokens, not the product's column-position reader); this file's own circuit
formulas; and segments this file LOCATES from the deck's GW-card coordinates
(the product looks a load up by tag and LOCAL segment count — the table's
SEG column is GLOBAL, and a lookup keyed by it lost the whip's coil).

Fixtures (``data/load_power/``, README.txt there): REAL output of nec2c
1.3.1 (Linux) and nec2++ 2.3.4 (EMStudio's one-click build, on the Windows
VM; CRLF kept), each pinned by SHA-256 and by the engine its banner names —
plus the lumped-load gate's LPDA pair (``data/lumped_load_nec2/
lpda_order*``: a load on a transmission-line END, Conductor wires) and a
PEC load on a line end (``tl_end_load``, nec2c). The review round
(2026-10-25) added, on both engines: a VLF mast (efficiency ~6e-5), a
Conductor whip with only a LOSSLESS coil, a whip whose comment cards name a
frequency and the currents banner, and — pinned apart, in REFUSED — a deck
whose OWN NEC-2 budget is unphysical (RADIATED POWER below zero).
No FreeCAD and no solver, so CI runs it on every push.

⚠ NO SILENT NaN IN THIS FILE (review 2026-10-25): Python's max(0.0, nan)
is 0.0, so an error accumulated with max() DROPPED a product value that was
NaN at a frequency the check passed, and the check printed "worst 0" — a
wire-loss term that was never a number passed every check here. Every error
below goes through :func:`_acc`, which turns a non-finite error into +inf
(a FAIL with its name), and the CSV checks count the rows they compared.

1. **A correct model is not refused**, on every fixture: every frequency
   passes the run-time check (the loads' 0.5|I|^2 Re Z against NEC's
   STRUCTURE LOSS, 5e-4); the read-out's frequencies are the FR card's
   (start + i x step), counted against this file's reading of the deck and
   of the output, and non-zero.
2. **Per load, the current is NEC's** at the segment this file locates by
   coordinates — the complex phasor exactly (the same printed digits) and
   |I| = i_rms x sqrt 2 x sqrt(P_in / ref) — and P = I_rms^2 Re Z, share =
   P / P_in, V = |I Z|, with Z from this file's own formulas.
3. **This file's own sum** (its reader, its formulas) equals STRUCTURE LOSS
   — the physics, not the product, is what the tolerance is set on.
4. **Delivered = NEC's INPUT POWER, the TOTAL over every port**: on the
   two-port fixture the first port row alone is off by more than 10 %.
5. **Per watt delivered is drive-independent**: 1 V and 10 V decks agree
   to 1e-12 while their P_in differ 100x.
6. **Element stress** against hand formulas (series V_R, V_L, V_C;
   parallel I_R, I_L, I_C), and the ABSENT elements are None, never a
   ZeroDivisionError: a series coil's C = 0, a lossless trap's R = 0, a
   fixed R - jX's "L".
7. **The design review's traps are not refused**: a Q-200 trap on a
   NON-ROUND sweep (13.9915 MHz + 1 kHz steps, every printed label ~36 ppm
   off), on nec2c AND nec2++ — and the instrument proves it can see the two
   mistakes it guards against: Z evaluated at NEC's printed label would be
   refused (nec2c), and nec2++'s output read without its 14.55 ppm L/C
   offset would be refused. ANY binary that calls itself nec2++ gets that
   offset (it is in necpp's source), so an unmeasured build reads the real
   nec2++ trap output without a refusal too.
8. **Conductor wires**: the check is one-sided; the wire loss (STRUCTURE
   LOSS - loads) is this file's difference, reported above the print
   resolution (a low-loss coil: 9-11 % of STRUCTURE LOSS) and flagged BELOW
   it on the product's whip (loads ~99 %), and absent (None) with no LD 5;
   the 5e-4 boundary itself, from both sides (a STRUCTURE LOSS edited to
   1e-4 and to 2e-3 above the loads); a lossless coil on Conductor wires is
   "nothing to compare", not "checked".
9. **The remainder** is labelled "radiated" in free space and over perfect
   ground and "radiated + absorbed by the ground" over GN 2, and it is
   NEC-2's OWN RADIATED POWER (``budget_parts``, what the tab shows) at
   every fixture frequency — on the VLF mast, where it is ~6e-5 of the
   delivered power and delivered minus the loads would be > 1 % off it;
   the budget closes: loads + wire + network + remainder = delivered. The
   deck's ground is read right for every ground card the writer emits —
   GN 0 (the radial screen's ground) is finite too.
10. **Network loss** (a TL card) is reported apart from the loads.
11. **Refusals, with a named reason** — synthetic edits of a real good
   file, one at a time: a NaN in a load's row, a missing STRUCTURE LOSS, a
   missing currents table, a header whose REAL and MAGN columns are
   swapped, a dropped row, a MAGN that disagrees — each at that frequency
   only; a truncated file and an FR card that does not match the output —
   EVERY frequency (alignment is by order); a sweep frequency that is not
   its block's; and the RUN-TIME GUARD fed a load one segment off (the
   trap, and the ~1 % base load — 2x margin, the measured limit of a SUM
   check), on PEC AND on Conductor wires (the one-sided side refuses too).
   A refused frequency carries NaN, never a number.
12. **loads.csv** round-trips: per the reference it states, RMS and peak
   both, P = I_rms^2 Re Z, every element-stress column, |S11| on one port
   (empty on two), a refused frequency's cells EMPTY with a reason — and
   the rows compared are counted.
13. **The note line**: one line, every load, the frequency and its reason
   word ("best match" / "band centre: S11 flat"), the highest share — with
   the worked example's own figures pinned as LITERALS (a formatter that
   printed them wrong would pass a comparison built with the product's own
   formatter); when no frequency passed it does not point at "every
   frequency the check passed".
14. **The circuit rules import without FreeCAD**, and ``objects/load.py``
   re-exports the very same objects.
15. **NEC-2's own budget unphysical** (RADIATED POWER < 0 beyond 5e-4 of
   INPUT — a coil "at 104 %"): refused by name on both engines' real
   output; a NETWORK LOSS edited below zero likewise; a RADIATED POWER
   edited to -1e-4 of INPUT is NOT refused and shows "below resolution".
16. **A Label echoed in the header** ("Frequency: 7.1 MHz", "CURRENTS AND
   LOCATION"): no extra block, nothing refused, on both engines — and an
   unanchored reader WOULD count 14 blocks there.

Run:  python3 tests/validation/load_power_parse.py   (FAST; no FreeCAD,
      no solver)
Pass: exit 0 and 'LOAD POWER PARSE GATE PASSED'.
"""

import cmath
import csv
import hashlib
import math
import os
import re
import shutil
import sys
import tempfile
import types

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

_DATA = os.path.join(_HERE, "data", "load_power")

FAILURES = []
EXECUTED = []

#: Every check below runs on every interpreter (no skips), so the count is
#: fixed: a loop that silently ran zero times would print PASSED over fewer
#: checks — this makes it fail instead. Change only with a check added or
#: removed. (91 -> 124 in the review round, 2026-10-25: 6 fixtures x 3
#: per-fixture checks, and 15 new checks.)
EXPECTED_CHECKS = 124

#: file -> (engine its banner must name, SHA-256 with CRLF read as LF). The
#: nec2++ files keep their CRLF (.gitattributes, which the free export
#: carries too since 2026-10-21); newline-normalised, a copy that turned
#: them LF matches as well. Regenerate a file only by re-running its deck
#: (README.txt), then re-pin it here.
FIXTURES = {
    "whip3_nec2c.out": ("nec2c", "55ff9091377e479bef19186289bf2c83538a677b06e4e96511da601ab4009689"),
    "whip3_nec2pp.out": ("nec2++", "eb61a0f21368eda3180e2f90561f5cc49f5bd3ffd4c1bf47c51208be2c6629a9"),
    "whip3_cu_nec2c.out": ("nec2c", "80a41dc5b59b21892d608d1114cc515a66ec33dfa502c115c950cdb44ab9afb8"),
    "cu_coil_nec2c.out": ("nec2c", "bec250428fab50bcf51ef5005e857fa1f38c3e03bb772bd7a55eba66a2c4feab"),
    "cu_coil_nec2pp.out": ("nec2++", "e7c435261b3b7893ce5519a7d36e32cd06be012feaac7162102e1653ac3cc67a"),
    "two_port_load_nec2c.out": ("nec2c", "c27e283ad1d55f6730a7ed17a8699e1cc3ce20ee97ecf7406662f65e8c287e41"),
    "two_port_load_nec2pp.out": ("nec2++", "bb65706dee068128015a9091cb02158ae3f977224c7a7e2d3cc3d8bf11ee0879"),
    "tl_load_nec2c.out": ("nec2c", "3235fd26b5f920b76dc5bf1ab63dfd5a25de22eafd861c5cf478b3b896842f2b"),
    # the load ON the line's end segment (PEC: the two-sided check)
    "tl_end_load_nec2c.out": ("nec2c", "fa9cdc9ca900bb66a536231209a1fd165c058b32b25cbe121858c4b833f49147"),
    "whip_gn2_nec2c.out": ("nec2c", "bce41c46d3b9c1542360f221d69e54df4868208206b675ce59eae8bd46351a21"),
    "whip_1v_nec2c.out": ("nec2c", "233f9f9f916770dcb7a53c302502d899f81ab9cfc0ab9b994f4f2c6f339745ab"),
    "whip_10v_nec2c.out": ("nec2c", "f8177bab0dbe3236acb8acf6bab8f13fa38e775e6fb06207f2e615362dc96347"),
    "trap_q200_nec2c.out": ("nec2c", "3d490738e105f76ae030dbd57966c024cb3f912397b633c897a6d71a8693e4d0"),
    "trap_q200_nec2pp.out": ("nec2++", "4ece70ac892acaf46e007dadb0f8595e43d0b233fd7e9c55d667ebf33e80f65b"),
    "mix_absent_nec2c.out": ("nec2c", "02631ea7e2b306c866812a144a0694920bffe2e773a29937241ba14b994a9189"),
    # The lumped-load gate's own LPDA fixture (data/lumped_load_nec2/, pinned
    # there too, same hashes): the PRODUCT's deck of a Conductor LPDA with a
    # load on the middle element, where two crossed lines meet — a load on a
    # transmission-line END (allowed since tl-end-loads), on both engines,
    # nec2++ multi-wire with CRLF. One frequency.
    "../lumped_load_nec2/lpda_order_nec2c.out": ("nec2c", "dc3e6bb7e20eaf11cf32fd64651196181e2f2d4e2a7c05513b97331f874eb23d"),
    "../lumped_load_nec2/lpda_order_nec2pp.out": ("nec2++", "4e27714dd8f3424ed8aab54fc311d469d42ee416b24fa0e82ee2b21fda09eb7c"),
    # --- the review round (2026-10-25), both engines each ---
    # a VLF mast, RADIATED POWER ~6e-5 of INPUT: the remainder's own case
    "vlf_mast_nec2c.out": ("nec2c", "5be7e70ed7b934443141349ad7a6b84d189bb07086a5a816efbe27fcb63b737d"),
    "vlf_mast_nec2pp.out": ("nec2++", "95d4f6c09cde9da647f0580d404237afd1a9df533f421f55f34b2671d778c9bf"),
    # Conductor wires, the coil lossless: nothing for the check to compare
    "cu_lossless_nec2c.out": ("nec2c", "0cd7038daa33b5a3b4ab95cce89ccfa3e82d459318e15cf1bb8278c6f2f021e1"),
    "cu_lossless_nec2pp.out": ("nec2++", "c6b8f4c259c17c3735a01a2fafa11319ff3b1bd702993e2390f21824d86aa376"),
    # comment cards naming a frequency and the currents banner, echoed
    "label_whip3_nec2c.out": ("nec2c", "8fb642e019dee67d0faa4b8d8820897f672600da497680f4de9c84e262c8c2a2"),
    "label_whip3_nec2pp.out": ("nec2++", "8dc021123d7f825cdb671230ae7c32e0ce334bae2356b0da9e543605af373651"),
}

#: Real output the read-out must REFUSE — pinned like FIXTURES, kept apart
#: because every FIXTURES file must pass. NEC-2's own budget there is
#: unphysical: RADIATED POWER -1.1e-8 W of an INPUT POWER of 2.57e-7 W
#: (-4.3 %) on both engines, and the reviewed read-out showed the coil at
#: "104 %" of the delivered power with the sum check passing.
REFUSED = {
    "negrad_nec2c.out": ("nec2c", "a0dfd49c748aa933845646ccdaaf6215dabd74d717b8b5d99a47a1457c002495"),
    "negrad_nec2pp.out": ("nec2++", "d533759557f77446f15429da8a7dee971f15455730045d2ac29e72585c316616"),
}

#: The engine name base.nec2_engine gives a nec2++ build EMStudio has not
#: measured (by its SHA-256) — written out here, not imported, so the pin
#: below holds the product's naming and its omega rule to one string.
NEC2PP_UNMEASURED = "nec2++ (a build EMStudio has not measured)"

#: The factor on omega at which each engine evaluates a load's L and C —
#: THIS file's figures (lumped_load_nec2 measures them): nec2c NEC-2's own,
#: nec2++ 2.3.4 299.8e6 / 299,795,638 (necpp's wavelength constant against
#: NEC-2's reactance constant; 14.55 ppm).
OMEGA = {"nec2c": 1.0, "nec2++": 299.8e6 / 299795638.0}

#: The run-time check's tolerance, as the design approved it (5e-4 of
#: STRUCTURE LOSS) — stated here, not imported, so a product that widened
#: its own constant cannot widen this gate's.
TOL = 5e-4

#: THIS file's frequency line and currents banner, anchored to the whole
#: line: the deck's comment cards are echoed in the output header, and a
#: comment that names a frequency ("Frequency: 7.1 MHz") is not a block
#: (the review round's label_whip3 fixture). ``_FREQ_LOOSE`` is the
#: unanchored form the product used to have — kept ONLY to show, on that
#: fixture, that the mistake is visible there.
_FREQ = re.compile(r"^\s*FREQUENCY\s*[:=]\s*([0-9.Ee+-]+)\s*MHz\s*$",
                   re.IGNORECASE)
_FREQ_LOOSE = re.compile(r"FREQUENCY\s*[:=]\s*([0-9.Ee+-]+)\s*MHz",
                         re.IGNORECASE)
_CUR_BANNER = re.compile(r"^\s*-+\s*CURRENTS AND LOCATION\s*-+\s*$")
_BUDGET = re.compile(r"(INPUT POWER|RADIATED POWER|STRUCTURE LOSS|"
                     r"NETWORK LOSS)\s*=\s*([-+0-9.Ee]+)")
_BANNER = re.compile(r"NUMERICAL ELECTROMAGNETICS CODE \((nec2c|nec2\+\+)\)")


def check(name, ok, detail=""):
    EXECUTED.append(name)
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " - " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


def _acc(worst, *errors):
    """The larger of ``worst`` and every error — +inf if ANY is not a
    finite number. WHY: max(0.0, nan) is 0.0 and max(nan, 0.0) is nan, so a
    plain max() dropped a product value that was NaN (or swallowed it,
    depending on argument order) and a check printed "worst 0" over it
    (review 2026-10-25: a wire-loss term that was never a number, series
    element stress all NaN and a voltage NaN at every passing frequency
    each passed here). A non-finite error is the worst error there is."""
    for e in errors:
        if not isinstance(e, (int, float)) or not math.isfinite(e):
            return math.inf
        worst = max(worst, e)
    return worst


def _p(name):
    return os.path.join(_DATA, name)


# ---------------------------------------------------------------------------
# THIS file's own readers and circuit formulas (never the product's)
# ---------------------------------------------------------------------------
def z_load(kind, r, l, c, x, f, scale):
    """NEC-2's circuit rule: a zero element is ABSENT (series C = 0 is a
    short; a parallel zero is an open branch). L and C at omega x scale."""
    w = 2.0 * math.pi * f * scale
    if kind == 4:
        return complex(r, x)
    if kind == 0:
        z = complex(r, w * l)
        if c:
            z += 1.0 / (1j * w * c)
        return z
    y = 0j
    if r:
        y += 1.0 / r
    if l:
        y += 1.0 / (1j * w * l)
    if c:
        y += 1j * w * c
    return 1.0 / y


def deck(name):
    """{'fr': [f_hz], 'gw': [(tag, local, global, centre_m)], 'ld': [...]}
    read from the deck by THIS file."""
    out = {"fr": [], "gw": [], "ld": []}
    glob = 0
    with open(_p(name)) as fh:
        for line in fh:
            t = line.strip()
            v = [s for s in re.split(r"[,\s]+", t[2:].strip()) if s]
            if t.startswith("FR"):
                n, f0, df = int(v[1]), float(v[4]), float(v[5])
                out["fr"] = [(f0 + i * df) * 1e6 for i in range(n)]
            elif t.startswith("GW"):
                tag, ns = int(v[0]), int(v[1])
                p1 = [float(s) for s in v[2:5]]
                p2 = [float(s) for s in v[5:8]]
                for s in range(1, ns + 1):
                    glob += 1
                    u = (s - 0.5) / ns
                    out["gw"].append((tag, s, glob, tuple(
                        p1[q] + (p2[q] - p1[q]) * u for q in range(3))))
            elif t.startswith("LD") and int(v[0]) in (0, 1, 4):
                kind, tag, seg = int(v[0]), int(v[1]), int(v[2])
                vals = [float(s) for s in v[4:]] + [0.0, 0.0, 0.0]
                if kind == 4:
                    r, x, l, c = vals[0], vals[1], 0.0, 0.0
                else:
                    r, l, c, x = vals[0], vals[1], vals[2], 0.0
                out["ld"].append({"kind": kind, "tag": tag, "seg": seg,
                                  "r": r, "l": l, "c": c, "x": x})
    return out


def output(name):
    """[{'f', 'budget', 'rows': {global seg: (tag, (x, y, z) wavelengths,
    complex I)}, 'ports': [port power]}] — whitespace tokens, by THIS file."""
    blocks, cur, mode = [], None, None
    with open(_p(name), encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = _FREQ.match(line)
            if m:
                cur = {"f": float(m.group(1)) * 1e6, "budget": {},
                       "rows": {}, "ports": []}
                blocks.append(cur)
                mode = None
                continue
            if cur is None:
                continue
            if _CUR_BANNER.match(line):
                mode = "cur"
                continue
            if "ANTENNA INPUT PARAMETERS" in line:
                mode = "inp"
                continue
            b = _BUDGET.search(line)
            if b:
                cur["budget"][b.group(1)] = float(b.group(2))
                mode = None
                continue
            t = line.split()
            if mode == "cur" and len(t) >= 10 and t[0].isdigit() \
                    and t[1].isdigit():
                cur["rows"][int(t[0])] = (
                    int(t[1]), tuple(float(s) for s in t[2:5]),
                    complex(float(t[6]), float(t[7])))
            elif mode == "inp" and len(t) >= 11 and t[0].isdigit() \
                    and t[1].isdigit():
                cur["ports"].append(float(t[10]))
    return blocks


def locate(dk, tag, seg, row_map, f, c_wave):
    """The current at the segment THIS file finds: the GW-card centre of
    (tag, local seg), matched by COORDINATES (the table prints them in
    wavelengths) among the rows of that tag. Returns (I, global SEG)."""
    centre = [g for g in dk["gw"] if g[0] == tag and g[1] == seg][0][3]
    lam = c_wave / f
    want = tuple(v / lam for v in centre)
    best = min(((s, r) for s, r in row_map.items() if r[0] == tag),
               key=lambda sr: math.dist(sr[1][1], want))
    if math.dist(best[1][1], want) > 2e-4:
        raise RuntimeError("no row at ({0}, {1})".format(tag, seg))
    return best[1][2], best[0]


#: The wavelength constant each engine prints its coordinates with (nec2c:
#: NEC-2's 299.8e6; nec2++: 299,795,638) — only to MATCH coordinates, where
#: 15 ppm of a quarter wavelength is far below the table's 4 decimals.
C_WAVE = {"nec2c": 299.8e6, "nec2++": 299795638.0}


def product_loads(dk):
    """The writer's load report as the runner hands it to the read-out —
    built here from the deck's LD cards."""
    kinds = {0: "Series R-L-C", 1: "Parallel R-L-C", 4: "Fixed R + jX"}
    return [{"label": "L{0}_{1}".format(d["tag"], d["seg"]),
             "name": "EMLoad{0:03d}".format(k), "edge": "Wire:Edge{0}"
             .format(k + 1), "type": kinds[d["kind"]], "r": d["r"],
             "l": d["l"], "c": d["c"], "x": d["x"], "tag": d["tag"],
             "seg": d["seg"]} for k, d in enumerate(dk["ld"])]


def run(lp_mod, stem, engine, **kw):
    """The product's read-out of fixture ``stem`` on ``engine``."""
    dk = deck(stem + ".nec")
    out = "{0}_{1}.out".format(stem, "nec2pp" if engine == "nec2++"
                               else "nec2c")
    return lp_mod.nec2_load_power(
        _p(stem + ".nec"), _p(out), kw.pop("loads", product_loads(dk)),
        engine=engine, **kw), dk, out


def _rel(a, b):
    return abs(a - b) / max(abs(b), 1e-300)


# ---------------------------------------------------------------------------
# the checks
# ---------------------------------------------------------------------------
def _fixtures():
    print("-- 0. fixtures: real output, unchanged, of the engine they claim")
    bad = []
    pinned = dict(FIXTURES, **REFUSED)
    for name, (engine, sha) in sorted(pinned.items()):
        with open(_p(name), "rb") as fh:
            raw = fh.read()
        m = _BANNER.search(raw.decode("utf-8", "replace"))
        got = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
        if not m or m.group(1) != engine or got != sha:
            bad.append(name)
    check("every fixture is pinned by SHA-256 and names its engine in its "
          "banner (23 that must pass, 2 that must be refused)",
          not bad and len(FIXTURES) == 23 and len(REFUSED) == 2,
          "{0} + {1} files; differing: {2}".format(len(FIXTURES),
                                                   len(REFUSED), bad))


def _per_fixture(lp_mod):
    print("-- 1-3. every fixture: not refused; per-load = NEC's row at the "
          "segment this file locates; this file's own sum = STRUCTURE LOSS")
    for name, (engine, _sha) in sorted(FIXTURES.items()):
        stem = name.rsplit("_", 1)[0]
        try:
            lp, dk, out = run(lp_mod, stem, engine)
        except Exception as exc:                             # noqa: BLE001
            # A read-out that RAISES on a real, correct file is a named
            # failure of this fixture's three checks — never a crash that
            # hides the rest (a currents banner echoed from a comment card
            # used to raise NecParseError here).
            for what in ("frequencies", "per-load values", "own sum"):
                check("{0}: the read-out ran ({1})".format(name, what),
                      False, "{0}: {1}".format(type(exc).__name__,
                                               str(exc)[:120]))
            continue
        blocks = output(out)
        nf = len(dk["fr"])
        ok = lp["check"]["ok_per_freq"]
        check("{0}: {1} frequencies = the FR card's = NEC's blocks, none "
              "refused (worst {2:.2g})".format(name, nf, lp["check"]["worst"]),
              nf > 0 and len(blocks) == nf == len(lp["freq_hz"]) == len(ok)
              and all(ok) and lp["freq_hz"] == dk["fr"]
              and lp["check"]["worst"] <= TOL, lp["check"]["reason"][:200])
        scale = OMEGA[engine]
        worst_i = worst_p = worst_sum = 0.0
        n_cmp = 0
        for k, blk in enumerate(blocks):
            f = dk["fr"][k]
            pin = blk["budget"]["INPUT POWER"]
            s = 0.0
            for d, o in zip(dk["ld"], lp["loads"]):
                i, _g = locate(dk, d["tag"], d["seg"], blk["rows"], f,
                               C_WAVE[engine])
                z = z_load(d["kind"], d["r"], d["l"], d["c"], d["x"], f,
                           scale)
                p = 0.5 * abs(i) ** 2 * z.real
                s += p
                kiv = math.sqrt(pin / lp["ref_power_w"])
                errs = [abs(o["i_raw_a"][k] - i) / abs(i),
                        _rel(o["i_rms_a"][k] * math.sqrt(2.0) * kiv, abs(i)),
                        _rel(o["v_pk_v"][k] * kiv, abs(i * z)),
                        _rel(o["z_ohm"][k], z)]
                if p > 0:
                    errs += [_rel(o["p_w"][k] * pin / lp["ref_power_w"], p),
                             _rel(o["share"][k], p / pin)]
                else:
                    errs += [abs(o["p_w"][k]), abs(o["share"][k])]
                worst_i = _acc(worst_i, *errs)
                n_cmp += 1
            st = blk["budget"]["STRUCTURE LOSS"]
            if "LD 5" not in open(_p(stem + ".nec")).read():
                worst_sum = max(worst_sum, abs(s - st) / max(st, 1e-300)
                                if st else abs(s))
            else:
                worst_sum = max(worst_sum, max(0.0, s - st) / st)
            worst_p = _acc(worst_p, _rel(lp["pin_w"][k], pin))
        check("{0}: every load's I, V, P, share and Z = NEC's row at the "
              "GW-located segment and this file's formulas ({1} load-"
              "frequencies)".format(name, n_cmp),
              n_cmp == nf * len(dk["ld"]) > 0 and worst_i <= 1e-12
              and worst_p <= 1e-12,
              "worst relative difference {0:.2g}".format(max(worst_i,
                                                             worst_p)))
        check("{0}: THIS file's sum 0.5|I|^2 Re Z = STRUCTURE LOSS within "
              "{1:g} (one-sided on LD 5)".format(name, TOL),
              worst_sum <= TOL, "worst {0:.2g}".format(worst_sum))


def _two_port(lp_mod):
    print("-- 4. delivered = INPUT POWER, the total over every port")
    for engine in ("nec2c", "nec2++"):
        lp, dk, out = run(lp_mod, "two_port_load", engine)
        blocks = output(out)
        first_off = max(abs(b["ports"][0] / b["budget"]["INPUT POWER"] - 1.0)
                        for b in blocks)
        sums = max(abs(sum(b["ports"]) / b["budget"]["INPUT POWER"] - 1.0)
                   for b in blocks)
        same = all(_rel(lp["pin_w"][k], b["budget"]["INPUT POWER"]) < 1e-12
                   for k, b in enumerate(blocks))
        check("two ports ({0}): P_in is INPUT POWER (= the sum of the port "
              "rows, {1:.2g}); the FIRST row alone is off by {2:.1%}"
              .format(engine, sums, first_off),
              lp["n_ports"] == 2 and same and sums < 2e-4
              and first_off > 0.10, "")


def _drive(lp_mod):
    print("-- 5. per watt delivered: a 10 V and a 1 V drive agree")
    a, _d, oa = run(lp_mod, "whip_1v", "nec2c")
    b, _d, ob = run(lp_mod, "whip_10v", "nec2c")
    worst = 0.0
    for oa_, ob_ in zip(a["loads"], b["loads"]):
        for key in ("i_rms_a", "v_pk_v", "p_w", "share"):
            for u, v in zip(oa_[key], ob_[key]):
                worst = _acc(worst, _rel(u, v))
    ratio = b["pin_w"][0] / a["pin_w"][0]
    check("1 V and 10 V decks: per-watt I, V, P and share agree (P_in "
          "ratio {0:.4g})".format(ratio),
          worst <= 1e-12 and abs(ratio - 100.0) < 1e-3,
          "worst {0:.2g}".format(worst))


def _stress(lp_mod):
    print("-- 6. element stress against hand formulas; absent = None")
    lp, dk, out = run(lp_mod, "mix_absent", "nec2c")
    blocks = output(out)
    worst = 0.0
    errors = []
    for k, blk in enumerate(blocks):
        f = dk["fr"][k]
        w = 2.0 * math.pi * f
        kiv = math.sqrt(lp["ref_power_w"] / blk["budget"]["INPUT POWER"])
        for d, o in zip(dk["ld"], lp["loads"]):
            i, _g = locate(dk, d["tag"], d["seg"], blk["rows"], f, 299.8e6)
            v = i * z_load(d["kind"], d["r"], d["l"], d["c"], d["x"], f, 1.0)
            if d["kind"] == 0:
                want = {"v_r": abs(i) * d["r"], "v_l": abs(i) * w * d["l"],
                        "v_c": None}
                got = o["stress"].get("series", {})
            elif d["kind"] == 1:
                want = {"i_r": None,
                        "i_l": abs(v) / (w * d["l"]) / math.sqrt(2.0),
                        "i_c": abs(v) * w * d["c"] / math.sqrt(2.0)}
                got = o["stress"].get("parallel", {})
            else:
                want = {"v_r": abs(i) * d["r"], "v_l": None,
                        "v_c": abs(i) * abs(d["x"])}
                got = o["stress"].get("series", {})
            for key, val in want.items():
                g = got.get(key, "missing")
                if val is None:
                    if g is not None:
                        errors.append((o["label"], key, "not None"))
                elif g is None or g == "missing":
                    errors.append((o["label"], key, g))
                else:
                    worst = _acc(worst, _rel(g[k], val * kiv))
    check("series coil (C = 0), lossless trap (R = 0), fixed 10 - j40: "
          "every element's stress = the hand formula, the absent ones None",
          not errors and worst <= 1e-12 and len(lp["loads"]) == 3,
          "worst {0:.2g}; {1}".format(worst, errors[:3]))
    # The product trap's circulating current: I_L and I_C of the parallel
    # 20 kohm || 30 uH || 15 pF trap from V, by hand.
    lp, dk, out = run(lp_mod, "whip3", "nec2c")
    blk = output(out)[8]
    f = dk["fr"][8]
    d = dk["ld"][2]
    i, _g = locate(dk, d["tag"], d["seg"], blk["rows"], f, 299.8e6)
    v = i * z_load(1, d["r"], d["l"], d["c"], 0.0, f, 1.0)
    kiv = math.sqrt(1.0 / blk["budget"]["INPUT POWER"])
    w = 2.0 * math.pi * f
    il = abs(v) / (w * d["l"]) / math.sqrt(2.0) * kiv
    ic = abs(v) * w * d["c"] / math.sqrt(2.0) * kiv
    st = lp["loads"][2]["stress"]["parallel"]
    check("the whip's trap at {0:.4g} MHz: I_L and I_C (A rms per W) = "
          "|V| / wL and |V| wC, {1:.1f}x the line current".format(
              f / 1e6, il / (abs(i) / math.sqrt(2.0) * kiv)),
          _rel(st["i_l"][8], il) < 1e-12 and _rel(st["i_c"][8], ic) < 1e-12
          and il / (abs(i) / math.sqrt(2.0) * kiv) > 5.0,
          "I_L {0:.4g} / {1:.4g}, I_C {2:.4g} / {3:.4g}".format(
              st["i_l"][8], il, st["i_c"][8], ic))


def _traps(lp_mod):
    print("-- 7. the design review's traps: a Q-200 trap on a non-round "
          "sweep, both engines")
    for engine in ("nec2c", "nec2++"):
        lp, dk, out = run(lp_mod, "trap_q200", engine)
        blocks = output(out)
        label_off = max(abs(b["f"] / f - 1.0) for b, f in zip(blocks,
                                                               dk["fr"]))
        check("Q-200 trap, {0}: all {1} frequencies shown (worst {2:.2g}); "
              "NEC's labels sit up to {3:.0f} ppm off the FR card".format(
                  engine, len(blocks), lp["check"]["worst"], label_off * 1e6),
              all(lp["check"]["ok_per_freq"]) and len(blocks) == 19
              and label_off > 20e-6, lp["check"]["reason"][:200])

    def refused_if(engine, at_label, scale):
        """How many frequencies a read-out evaluating Z at NEC's PRINTED
        label (``at_label``) or at ``scale`` would refuse — computed HERE."""
        dk = deck("trap_q200.nec")
        blocks = output("trap_q200_{0}.out".format(
            "nec2pp" if engine == "nec2++" else "nec2c"))
        n = 0
        for k, blk in enumerate(blocks):
            f = blk["f"] if at_label else dk["fr"][k]
            d = dk["ld"][0]
            i, _g = locate(dk, d["tag"], d["seg"], blk["rows"], dk["fr"][k],
                           C_WAVE[engine])
            p = 0.5 * abs(i) ** 2 * z_load(1, d["r"], d["l"], d["c"], 0.0,
                                           f, scale).real
            st = blk["budget"]["STRUCTURE LOSS"]
            n += abs(p - st) > TOL * st
        return n

    n_label = refused_if("nec2c", True, 1.0)
    n_scale = refused_if("nec2++", False, 1.0)
    check("the instrument can see the mistakes: Z at the PRINTED label "
          "would refuse {0}/19 on nec2c; nec2++ read without its 14.55 ppm "
          "would refuse {1}/19".format(n_label, n_scale),
          n_label >= 5 and n_scale >= 5, "")
    # ANY nec2++ (review 2026-10-25): the 14.55 ppm is necpp's SOURCE
    # constants, so the macOS build EMStudio's hint compiles from necpp
    # master and a distribution's package carry it as much as the measured
    # one-click build does. Until then an unmeasured nec2++ was read at
    # nec2c's omega and the real trap output below was refused at 16/19.
    lp_u = lp_mod.nec2_load_power(_p("trap_q200.nec"),
                                  _p("trap_q200_nec2pp.out"),
                                  product_loads(deck("trap_q200.nec")),
                                  engine=NEC2PP_UNMEASURED)
    check("the product's omega factor: 299.8e6 / 299,795,638 for ANY nec2++ "
          "(the measured build and '{0}'), 1 for nec2c and an unresolved "
          "engine — and the real nec2++ Q-200 trap read as the unmeasured "
          "build: {1}/19 refused".format(
              NEC2PP_UNMEASURED, lp_u["check"]["ok_per_freq"].count(False)),
          lp_mod.omega_scale("nec2++") == OMEGA["nec2++"]
          and lp_mod.omega_scale(NEC2PP_UNMEASURED) == OMEGA["nec2++"]
          and lp_mod.omega_scale("nec2c") == 1.0
          and lp_mod.omega_scale("") == 1.0
          and all(lp_u["check"]["ok_per_freq"])
          and len(lp_u["check"]["ok_per_freq"]) == 19,
          "{0!r} / {1!r}; {2}".format(
              lp_mod.omega_scale("nec2++"),
              lp_mod.omega_scale(NEC2PP_UNMEASURED),
              lp_u["check"]["reason"][:120]))


def _conductor(lp_mod):
    print("-- 8. Conductor wires: one-sided check, wire loss, resolution")
    for engine in ("nec2c", "nec2++"):
        lp, dk, out = run(lp_mod, "cu_coil", engine)
        blocks = output(out)
        bud = lp["budget"]
        worst, frac = 0.0, 1.0
        for k, blk in enumerate(blocks):
            d = dk["ld"][0]
            i, _g = locate(dk, d["tag"], d["seg"], blk["rows"], dk["fr"][k],
                           C_WAVE[engine])
            p = 0.5 * abs(i) ** 2 * d["r"]
            pin, st = blk["budget"]["INPUT POWER"], blk["budget"][
                "STRUCTURE LOSS"]
            wire = (st - p) / pin
            frac = min(frac, (st - p) / st)
            worst = _acc(worst, abs(bud["wire_loss_w"][k] - wire)
                         / max(abs(wire), 1e-300))
        check("copper whip + 0.5 ohm coil ({0}): wire loss = STRUCTURE LOSS "
              "- the coil, >= {1:.1%} of it, reported (not 'below "
              "resolution')".format(engine, frac),
              bud["wire_loss_w"] is not None and worst < 1e-9
              and frac > 0.05 and not any(bud["wire_below_resolution"]),
              "worst {0:.2g}".format(worst))
    lp, _dk, _o = run(lp_mod, "whip3_cu", "nec2c")
    below = lp["budget"]["wire_below_resolution"]
    check("the product's Conductor whip (loads ~99 %): its wire loss is "
          "flagged BELOW the print resolution at every frequency",
          below is not None and len(below) == 13 and all(below)
          and all(lp["check"]["ok_per_freq"]), repr(below)[:80])
    lp, _dk, _o = run(lp_mod, "whip3", "nec2c")
    check("PEC wires (no LD 5): no wire-loss term at all (None)",
          lp["budget"]["wire_loss_w"] is None
          and lp["budget"].get("wire_below_resolution") is None, "")

    # The 5e-4 boundary itself, from BOTH sides (review 2026-10-25: the
    # fixtures' wire loss is 9-17 % or ~0, so a threshold 100x wider passed
    # every check). cu_coil's STRUCTURE LOSS at one frequency is rewritten,
    # in NEC's own 5-figure format, to the coil's power (THIS file's
    # 0.5|I|^2 R) times 1 + 1e-4 — print noise, must be "below resolution"
    # — and times 1 + 2e-3 — a real wire loss, must be shown. (5-figure
    # rounding moves either by at most 5e-5, far from 5e-4.)
    dk = deck("cu_coil.nec")
    blocks = output("cu_coil_nec2c.out")
    K = 4
    d = dk["ld"][0]
    i, _g = locate(dk, d["tag"], d["seg"], blocks[K]["rows"], dk["fr"][K],
                   C_WAVE["nec2c"])
    p_coil = 0.5 * abs(i) ** 2 * d["r"]
    wd = tempfile.mkdtemp(prefix="emstudio_lpres_")
    below = {}
    try:
        for eps in (1e-4, 2e-3):
            def loss(lines, eps=eps):
                a, b = _block_spans(lines)[K]
                for j in range(a, b):
                    if "STRUCTURE LOSS=" in lines[j]:
                        lines[j] = re.sub(r"=\s*\S+", "=  {0:.4E}".format(
                            p_coil * (1.0 + eps)), lines[j])
                return lines
            out = os.path.join(wd, "res.out")
            _edit("cu_coil_nec2c.out", out, loss)
            lpe = lp_mod.nec2_load_power(_p("cu_coil.nec"), out,
                                         product_loads(dk), engine="nec2c")
            below[eps] = (lpe["check"]["ok_per_freq"][K],
                          lpe["budget"]["wire_below_resolution"][K])
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    check("the 'below resolution' boundary: a wire loss 1e-4 of STRUCTURE "
          "LOSS is below it, 2e-3 is shown (both frequencies passing)",
          below == {1e-4: (True, True), 2e-3: (True, False)}, repr(below))

    # Conductor wires with ONLY a lossless coil: the one-sided check is
    # 0 <= STRUCTURE LOSS, true whatever the currents — "nothing to
    # compare", never counted as checked (review 2026-10-25); and all of
    # STRUCTURE LOSS is then the wires'.
    for engine in ("nec2c", "nec2++"):
        lp, dk, out = run(lp_mod, "cu_lossless", engine)
        blocks = output(out)
        worst = 0.0
        for k, blk in enumerate(blocks):
            b = blk["budget"]
            worst = _acc(worst, _rel(lp["budget"]["wire_loss_w"][k],
                                     b["STRUCTURE LOSS"] / b["INPUT POWER"]))
        check("Conductor wires + a LOSSLESS coil ({0}): shown at all {1} "
              "frequencies, 'nothing to compare' at every one, the wire "
              "loss = all of STRUCTURE LOSS".format(engine, len(blocks)),
              len(blocks) == 13 and all(lp["check"]["ok_per_freq"])
              and lp["check"]["checked_per_freq"] == [False] * 13
              and worst < 1e-12, "worst {0:.2g}; checked {1}".format(
                  worst, lp["check"]["checked_per_freq"][:3]))


def _remainder(lp_mod):
    print("-- 9-10. remainder label, network loss, the budget closes")
    want = {"whip_gn2": ("nec2c", "radiated + absorbed by the ground"),
            "whip3": ("nec2c", "radiated"),
            "two_port_load": ("nec2c", "radiated")}
    got = {s: run(lp_mod, s, e)[0]["budget"]["remainder_label"]
           for s, (e, _w) in want.items()}
    check("remainder: 'radiated + absorbed by the ground' over GN 2, "
          "'radiated' over perfect ground and in free space",
          all(got[s] == w for s, (_e, w) in want.items()), repr(got))
    lp, dk, out = run(lp_mod, "tl_load", "nec2c")
    blocks = output(out)
    net = lp["budget"]["network_loss_w"]
    # None (no network term at all) must FAIL this check by name — not
    # raise in it (mutation run 2026-10-25: a dropped term crashed here).
    worst = _acc(0.0, *(_rel(net[k], b["budget"]["NETWORK LOSS"]
                             / b["budget"]["INPUT POWER"])
                        for k, b in enumerate(blocks))) \
        if net is not None and len(net) == len(blocks) else float("inf")
    big = max(net) if net else 0.0
    check("TL card: network loss = NETWORK LOSS / INPUT POWER, apart from "
          "the loads (up to {0:.1%} of delivered)".format(big),
          worst < 1e-12 and big > 0.03 and all(lp["check"]["ok_per_freq"]),
          "worst {0:.2g}".format(worst))
    check("no TL card: no network term (None)",
          run(lp_mod, "whip3", "nec2c")[0]["budget"]["network_loss_w"]
          is None, "")
    # THE REMAINDER THE TAB SHOWS (budget_parts — the dialog's budget line
    # is built from it) against NEC-2's own RADIATED POWER read by THIS
    # file, RELATIVE TO ITSELF (review 2026-10-25): the old check summed the
    # object's radiated_w — NEC's figure, not what the tab showed — and
    # judged the closing error against 6e-4 of the DELIVERED power, so a
    # remainder 47 % wrong in itself passed. At 100 W, every frequency of
    # every fixture; then the budget still closes.
    worst_rem = worst_close = 0.0
    n = 0
    sources = set()
    for name, (engine, _s) in sorted(FIXTURES.items()):
        stem = name.rsplit("_", 1)[0]
        lp, _dk, out = run(lp_mod, stem, engine)
        blocks = output(out)
        for k, blk in enumerate(blocks):
            bud = blk["budget"]
            nec_rad = bud["RADIATED POWER"] / bud["INPUT POWER"] * 100.0
            bp = lp_mod.budget_parts(lp, k, 100.0)
            sources.add(bp["remainder_from"])
            worst_rem = _acc(worst_rem, _rel(bp["remainder_w"], nec_rad))
            tot = (bp["loads_w"] + (bp["wire_w"] or 0.0)
                   + (bp["network_w"] or 0.0) + bp["remainder_w"])
            worst_close = _acc(worst_close, abs(tot - 100.0) / 100.0)
            n += 1
    check("the remainder shown (budget_parts, 100 W) = NEC-2's own RADIATED "
          "POWER / INPUT POWER x 100 W within 1e-9 OF ITSELF, at all {0} "
          "fixture frequencies".format(n),
          n > 150 and worst_rem <= 1e-9 and sources == {"solver"},
          "worst {0:.2g}; from {1}".format(worst_rem, sorted(sources)))
    check("the budget closes on every fixture: loads + wire + network + "
          "remainder = delivered (within 6e-4 of it)", worst_close <= 6e-4,
          "worst {0:.2g}".format(worst_close))
    # The case that needs it: a VLF mast, efficiency ~6e-5. There the
    # loads' total (5-figure currents) and STRUCTURE LOSS differ by more
    # than the whole radiated power's resolution, so delivered minus the
    # rest — this file's arithmetic on the object — is > 1 % off NEC's
    # figure at some frequency on each engine: the instrument can see the
    # mistake the remainder rule guards against.
    for engine in ("nec2c", "nec2++"):
        lp, _dk, out = run(lp_mod, "vlf_mast", engine)
        blocks = output(out)
        eff = max(b["budget"]["RADIATED POWER"] / b["budget"]["INPUT POWER"]
                  for b in blocks)
        diff_off = rem_off = 0.0
        for k, blk in enumerate(blocks):
            bud = blk["budget"]
            nec_rad = bud["RADIATED POWER"] / bud["INPUT POWER"] * 100.0
            diff = 100.0 - sum(o["p_w"][k] for o in lp["loads"]) * 100.0
            diff_off = _acc(diff_off, _rel(diff, nec_rad))
            rem_off = _acc(rem_off, _rel(
                lp_mod.budget_parts(lp, k, 100.0)["remainder_w"], nec_rad))
        check("VLF mast ({0}): efficiency {1:.2g}; the remainder shown is "
              "NEC-2's RADIATED POWER ({2:.2g} off it), where delivered "
              "minus the loads would be {3:.1%} off".format(
                  engine, eff, rem_off, diff_off),
              len(blocks) == 5 and eff < 1e-3 and all(
                  lp["check"]["ok_per_freq"]) and rem_off <= 1e-9
              and diff_off > 0.01, lp["check"]["reason"][:120])


def _ground_kinds(lp_mod):
    print("-- 9b. which ground the deck has, as the remainder label reads it")
    # Every ground card the writer emits (writer._ground_cards): none (GE 0),
    # perfect (GE 1 + GN 1), Sommerfeld (GN 2), and — with radials — the
    # reflection-coefficient ground GN 0, which is FINITE too: its remainder
    # holds the ground loss as much as GN 2's does.
    wd = tempfile.mkdtemp(prefix="emstudio_lpgn_")
    got = {}
    try:
        for name, cards in (
                ("free", ["GE 0"]),
                ("perfect", ["GE 1", "GN 1"]),
                ("sommerfeld", ["GE 1", "GN 2,0,0,0,13,0.005"]),
                ("radials", ["GE 1", "GN 0,16,0,0,13,0.005,10,0.001"])):
            path = os.path.join(wd, name + ".nec")
            with open(path, "w") as fh:
                fh.write("\n".join(["CE", "GW 1,9,0,0,0,0,0,2.4,0.003"]
                                   + cards + ["EX 0,1,1,0,1.,0.",
                                              "FR 0,3,0,0,7.,0.1", "XQ",
                                              "EN"]) + "\n")
            got[name] = lp_mod.read_deck(path)["ground"]
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    check("the deck's ground: GE 0 free, GN 1 perfect, GN 2 AND GN 0 (the "
          "radial screen's ground) finite",
          got == {"free": "free", "perfect": "perfect",
                  "sommerfeld": "finite", "radials": "finite"}, repr(got))


def _edit(src, dst, fn):
    with open(_p(src), encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    lines = fn(lines)
    with open(dst, "w") as fh:
        fh.write("\n".join(lines) + "\n")


def _block_spans(lines):
    """[(start, end)] line ranges of each FREQUENCY block."""
    starts = [i for i, l in enumerate(lines) if _FREQ.match(l)]
    return list(zip(starts, starts[1:] + [len(lines)]))


def _refusals(lp_mod):
    print("-- 11. refusals: per frequency, named, NaN — never a number")
    wd = tempfile.mkdtemp(prefix="emstudio_lpgate_")
    try:
        shutil.copyfile(_p("whip3.nec"), os.path.join(wd, "whip3.nec"))
        dk = deck("whip3.nec")
        loads = product_loads(dk)
        K = 4                                    # the edited frequency

        def coil_row(lines, k):
            """Line index of the coil's row (global SEG 14) in block k."""
            a, b = _block_spans(lines)[k]
            c = next(i for i in range(a, b) if "CURRENTS AND LOCATION"
                     in lines[i])
            return next(i for i in range(c, b)
                        if lines[i].split()[:2] == ["14", "2"])

        def readout(fn, deck_name="whip3.nec"):
            out = os.path.join(wd, "edit.out")
            _edit("whip3_nec2c.out", out, fn)
            return lp_mod.nec2_load_power(os.path.join(wd, deck_name), out,
                                          loads, engine="nec2c")

        def only_k(lp, words, k=K):
            ok = lp["check"]["ok_per_freq"]
            vals = [o["i_rms_a"][k] for o in lp["loads"]] + \
                   [o["p_w"][k] for o in lp["loads"]]
            return (ok.count(False) == 1 and not ok[k]
                    and all(math.isnan(v) for v in vals)
                    and all(not math.isnan(o["i_rms_a"][j])
                            for o in lp["loads"] for j in range(13) if j != k)
                    and all(w in lp["check"]["reasons"][k] for w in words))

        def nan_row(spelling):
            # the coil's REAL current (columns 54-63) as an engine prints a
            # model it could not solve: nec2c's "-NAN", and — since the
            # v1.15.0 integration (2026-10-25) — the legacy Microsoft C
            # runtime's 1.#QNAN / -1.#IND, which the NaN-parser review taught
            # the shared parser to refuse. This reader named those two
            # "infinite" until it used that review's _nonfinite_word
            # (measured on this fixture), so each must be named NaN here.
            def edit(lines):
                i = coil_row(lines, K)
                lines[i] = lines[i][:53] + spelling.rjust(10) + lines[i][63:]
                return lines
            return edit

        lps = {sp: readout(nan_row(sp))
               for sp in ("-NAN", "1.#QNAN0", "-1.#IND0")}
        lp = lps["-NAN"]
        check("a NaN in the coil's row at one frequency (nec2c's -NAN, and "
              "the legacy Microsoft runtime's 1.#QNAN and -1.#IND): that "
              "frequency only, 'NaN (not a number)' named with its wire and "
              "segment", all(only_k(x, ["NaN (not a number)", "segment 14"])
                             for x in lps.values()),
              "; ".join("{0}: {1}".format(sp, x["check"]["reasons"][K][:70])
                        for sp, x in lps.items()))

        def drop_loss(lines):
            a, b = _block_spans(lines)[K]
            return [l for i, l in enumerate(lines)
                    if not (a <= i < b and "STRUCTURE LOSS" in l)]

        lp = readout(drop_loss)
        check("no STRUCTURE LOSS at one frequency: refused there, named",
              only_k(lp, ["STRUCTURE LOSS"]),
              lp["check"]["reasons"][K][:120])

        def drop_table(lines):
            a, b = _block_spans(lines)[K]
            return [l for i, l in enumerate(lines)
                    if not (a <= i < b and "CURRENTS AND LOCATION" in l)]

        lp = readout(drop_table)
        check("no currents table at one frequency: refused there, named",
              only_k(lp, ["CURRENTS AND LOCATION"]),
              lp["check"]["reasons"][K][:120])

        def truncate(lines):
            return lines[:_block_spans(lines)[12][0]]

        lp = readout(truncate)
        check("a truncated output (12 blocks for an FR card of 13): EVERY "
              "frequency refused, the counts named",
              not any(lp["check"]["ok_per_freq"])
              and len(lp["check"]["ok_per_freq"]) == 13
              and "12 frequency blocks" in lp["check"]["reason"]
              and all(math.isnan(v) for o in lp["loads"]
                      for v in o["p_w"]), lp["check"]["reason"][:120])

        def swap_head(lines):
            # The header names a DIFFERENT column order (REAL and MAGN
            # swapped): the same ten numbers per row — a reader that takes
            # tokens 7 and 8 as the current, as this file's own does, cannot
            # tell; one that reads the header must refuse.
            a, b = _block_spans(lines)[K]
            i = next(j for j in range(a, b) if "IMAGINARY" in lines[j]
                     and "MAGN" in lines[j] and "LENGTH" in lines[j])
            t = lines[i]
            r, m = t.index("REAL"), t.index("MAGN")
            lines[i] = t[:r] + "MAGN" + t[r + 4:m] + "REAL" + t[m + 4:]
            return lines

        lp = readout(swap_head)
        check("a currents header whose REAL and MAGN columns are swapped: "
              "refused there ('line up') — the header is read, not assumed",
              only_k(lp, ["line up"]), lp["check"]["reasons"][K][:120])

        def drop_row(lines):
            i = coil_row(lines, K)
            del lines[i - 2]                     # SEG 12 of tag 1
            return lines

        lp = readout(drop_row)
        check("a dropped row before the coil: refused there ('out of "
              "sequence') — the local counts would have shifted",
              only_k(lp, ["out of sequence"]),
              lp["check"]["reasons"][K][:120])

        def bad_magn(lines):
            i = coil_row(lines, K)
            t = lines[i]
            # MAGN's first decimal (".1495" of "1.1495E-03") changed: >= 5 %
            j = t.index("E", 78) - 4
            lines[i] = t[:j] + ("1" if t[j] != "1" else "2") + t[j + 1:]
            return lines

        lp = readout(bad_magn)
        check("a MAGN that disagrees with REAL and IMAGINARY: refused there",
              only_k(lp, ["MAGN"]), lp["check"]["reasons"][K][:120])

        with open(_p("whip3.nec")) as fh:
            txt = fh.read()
        with open(os.path.join(wd, "other.nec"), "w") as fh:
            fh.write(txt.replace("FR 0,13,0,0,6.500000,0.100000",
                                 "FR 0,13,0,0,6.600000,0.100000"))
        lp = readout(lambda l: l, deck_name="other.nec")
        check("an FR card that does not match the output: every frequency "
              "refused, the printed and the encoded frequency named",
              not any(lp["check"]["ok_per_freq"][:12])
              and "where the FR card encodes" in lp["check"]["reasons"][0],
              lp["check"]["reasons"][0][:120])

        # THE RUN-TIME GUARD, fed a load one segment off (a product that
        # placed it wrong would hand it exactly this).
        for idx, seg, what in ((2, 6, "the trap"), (0, 2, "the ~1 % base "
                                                           "load")):
            wrong = [dict(ld) for ld in loads]
            wrong[idx]["seg"] = seg
            lp = lp_mod.nec2_load_power(_p("whip3.nec"), _p(
                "whip3_nec2c.out"), wrong, engine="nec2c")
            bad = [k for k, ok in enumerate(lp["check"]["ok_per_freq"])
                   if not ok]
            check("run-time guard: {0} read one segment off is refused "
                  "({1}/13 frequencies; worst {2:.2g}), NaN there, the "
                  "reason naming STRUCTURE LOSS".format(
                      what, len(bad), lp["check"]["worst"]),
                  len(bad) >= 1 and all(
                      math.isnan(o["p_w"][k]) for o in lp["loads"]
                      for k in bad)
                  and "STRUCTURE LOSS" in lp["check"]["reason"],
                  lp["check"]["reason"][:120])
        # ...and on CONDUCTOR wires, the one-sided side (review 2026-10-25:
        # every guard control was on PEC, so a one-sided branch that never
        # refused passed every gate). The same trap one segment off on the
        # copper whip puts more power in the loads than STRUCTURE LOSS holds.
        wrong = [dict(ld) for ld in product_loads(deck("whip3_cu.nec"))]
        wrong[2]["seg"] = 6
        lp = lp_mod.nec2_load_power(_p("whip3_cu.nec"),
                                    _p("whip3_cu_nec2c.out"), wrong,
                                    engine="nec2c")
        bad = [k for k, ok in enumerate(lp["check"]["ok_per_freq"])
               if not ok]
        check("run-time guard, CONDUCTOR wires (one-sided): the trap read one "
              "segment off is refused ({0}/13; worst {1:.2g}), NaN there, the "
              "reason saying the loads EXCEED STRUCTURE LOSS".format(
                  len(bad), lp["check"]["worst"]),
              len(bad) >= 1 and all(math.isnan(o["p_w"][k])
                                    for o in lp["loads"] for k in bad)
              and all("exceeds" in lp["check"]["reasons"][k] for k in bad),
              lp["check"]["reason"][:120])
        # The sweep's own frequencies against the blocks, by ORDER: a
        # result_freq that is not its block's printed label is refused
        # there (review 2026-10-25: no gate passed result_freq, so the
        # refusal could be removed unseen).
        labels = [b["f"] for b in output("whip3_nec2c.out")]
        shifted = list(labels)
        shifted[K] += 1e3
        lp = lp_mod.nec2_load_power(_p("whip3.nec"), _p("whip3_nec2c.out"),
                                    loads, engine="nec2c",
                                    result_freq=shifted)
        lp_ok = lp_mod.nec2_load_power(_p("whip3.nec"), _p("whip3_nec2c.out"),
                                       loads, engine="nec2c",
                                       result_freq=labels)
        check("a sweep frequency 1 kHz off its block's label: refused there "
              "only, named; the sweep's own labels: nothing refused",
              only_k(lp, ["is not this block's"])
              and all(lp_ok["check"]["ok_per_freq"]),
              lp["check"]["reasons"][K][:120])

        lp = lp_mod.nec2_load_power(_p("whip3.nec"), _p("whip3_nec2c.out"),
                                    [], engine="nec2c")
        check("no loads: no read-out at all (None)", lp is None, "")
    finally:
        shutil.rmtree(wd, ignore_errors=True)


def _unphysical(lp_mod):
    print("-- 15. NEC-2's own budget unphysical: refused, by name")
    # Real output on both engines: a coil on a one-segment wire between
    # 21-segment wires at 1.8 MHz, where NEC-2 prints RADIATED POWER -4.3 %
    # of INPUT. The loads agree with STRUCTURE LOSS, so the SUM check
    # passes; the reviewed read-out showed the coil at "104 %".
    for name, (engine, _s) in sorted(REFUSED.items()):
        stem = name.rsplit("_", 1)[0]
        lp, dk, out = run(lp_mod, stem, engine)
        blk = output(out)[0]
        bud = blk["budget"]
        d = dk["ld"][0]
        i, _g = locate(dk, d["tag"], d["seg"], blk["rows"], dk["fr"][0],
                       C_WAVE[engine])
        own_share = 0.5 * abs(i) ** 2 * d["r"] / bud["INPUT POWER"]
        check("{0}: NEC-2's RADIATED POWER {1:.3g} of INPUT (this file's "
              "coil share {2:.1%}) — refused, NaN, the reason naming the "
              "unphysical budget".format(name, bud["RADIATED POWER"]
                                         / bud["INPUT POWER"], own_share),
              bud["RADIATED POWER"] < 0.0 and own_share > 1.0
              and lp["check"]["ok_per_freq"] == [False]
              and math.isnan(lp["loads"][0]["share"][0])
              and math.isnan(lp["loads"][0]["i_rms_a"][0])
              and "unphysical" in lp["check"]["reasons"][0]
              and "RADIATED POWER" in lp["check"]["reasons"][0],
              lp["check"]["reasons"][0][:160])
    # The margin, from both sides, and the NETWORK term: synthetic edits of
    # a good file at one frequency (K), in NEC's own 5-figure format.
    wd = tempfile.mkdtemp(prefix="emstudio_lpneg_")
    K = 2
    got = {}
    try:
        for stem, key, frac in (("whip3", "RADIATED POWER", -1e-4),
                                ("whip3", "RADIATED POWER", -1e-3),
                                ("tl_load", "NETWORK LOSS", -1e-3)):
            def edit(lines, key=key, frac=frac):
                a, b = _block_spans(lines)[K]
                pin = [float(_BUDGET.search(lines[j]).group(2))
                       for j in range(a, b) if "INPUT POWER" in lines[j]][0]
                for j in range(a, b):
                    if re.match(r"\s*" + key + r"\s*=", lines[j]):
                        lines[j] = re.sub(r"=\s*\S+", "= {0:.4E}".format(
                            frac * pin), lines[j])
                return lines
            out = os.path.join(wd, "neg.out")
            _edit(stem + "_nec2c.out", out, edit)
            lpe = lp_mod.nec2_load_power(
                _p(stem + ".nec"), out, product_loads(deck(stem + ".nec")),
                engine="nec2c")
            ok = lpe["check"]["ok_per_freq"]
            got[(key, frac)] = (
                ok.count(False), ok[K], lpe["check"]["reasons"][K][:40],
                lp_mod.budget_parts(lpe, K, 100.0)["remainder_below"]
                if ok[K] else None)
    finally:
        shutil.rmtree(wd, ignore_errors=True)
    r1 = got[("RADIATED POWER", -1e-4)]
    r2 = got[("RADIATED POWER", -1e-3)]
    n2 = got[("NETWORK LOSS", -1e-3)]
    check("RADIATED POWER at -1e-4 of INPUT: within the margin, shown, the "
          "remainder 'below resolution'; at -1e-3: refused there only; a "
          "NETWORK LOSS at -1e-3: refused there only",
          r1[:2] == (0, True) and r1[3] is True
          and r2[:2] == (1, False) and "unphysical" in r2[2]
          and n2[:2] == (1, False) and "unphysical" in n2[2], repr(got))


def _label(lp_mod):
    print("-- 16. a Label echoed in the output header is not a block")
    # The writer's comment card is "CM analysis: <Label>", and NEC prints it
    # in the header. This fixture's say "Frequency: 7.1 MHz" and "CURRENTS
    # AND LOCATION": the reviewed product refused all 13 frequencies of a
    # correct run (a 14th "block") or raised on the banner.
    for engine in ("nec2c", "nec2++"):
        out = "label_whip3_{0}.out".format("nec2pp" if engine == "nec2++"
                                           else "nec2c")
        try:
            lp = run(lp_mod, "label_whip3", engine)[0]
        except Exception as exc:                             # noqa: BLE001
            lp = {"freq_hz": [], "check": {"ok_per_freq": [False],
                                           "reason": "RAISED {0}: {1}".format(
                                               type(exc).__name__, exc)}}
        with open(_p(out), encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        loose = sum(1 for l in text.splitlines() if _FREQ_LOOSE.search(l))
        anchored = len(output(out))
        check("comment cards naming a frequency and the currents banner "
              "({0}): 13 blocks read, none refused — an unanchored reader "
              "counts {1}".format(engine, loose),
              anchored == 13 == len(lp["freq_hz"]) and loose == 14
              and all(lp["check"]["ok_per_freq"])
              and "Frequency: 7.1 MHz" in text
              and "CURRENTS AND LOCATION of the trap" in text,
              lp["check"]["reason"][:120])


def _csv(lp_mod):
    print("-- 12. loads.csv round-trip")
    wd = tempfile.mkdtemp(prefix="emstudio_lpcsv_")
    try:
        lp, dk, _o = run(lp_mod, "whip3", "nec2c", s11_abs=[0.5] * 13)
        # refuse one frequency, as the guard would, to see its row
        lp["check"]["ok_per_freq"][3] = False
        lp["check"]["reasons"][3] = "refused for the test"
        for o in lp["loads"]:
            for key in ("i_rms_a", "v_pk_v", "p_w", "share"):
                o[key][3] = float("nan")
        path = lp_mod.write_csv(lp, os.path.join(wd, "loads.csv"),
                                delivered_w=100.0)
        with open(path) as fh:
            text = fh.read()
        head = [l for l in text.splitlines() if l.startswith("#")]
        rows = list(csv.DictReader(l for l in text.splitlines()
                                   if not l.startswith("#")))
        check("the header states the reference (100 W DELIVERED, mismatch "
              "excluded) and the conventions (A RMS, V peak, both kept)",
              any("100 W DELIVERED" in h and "mismatch" in h for h in head)
              and any("A RMS" in h and "A peak" in h and "V peak" in h
                      and "V RMS" in h for h in head), "\n".join(head)[:200])
        # Every row is accounted for (review 2026-10-25: rows whose cells
        # were empty were SKIPPED, so a CSV with no numbers in it passed as
        # "worst 0"). Not refused -> every value cell a finite number, each
        # equal to the object at 100 W (10x I and V, 100x P), every
        # element-stress column too (an absent element, or the other side's
        # columns, EMPTY), and |S11| as handed in.
        stress_cols = {"v_r": "v_r_pk_v", "v_l": "v_l_pk_v",
                       "v_c": "v_c_pk_v", "i_r": "i_r_rms_a",
                       "i_l": "i_l_rms_a", "i_c": "i_c_rms_a"}
        value_cols = ("z_re_ohm", "z_im_ohm", "i_rms_a", "i_pk_a", "v_pk_v",
                      "v_rms_v", "p_w", "share")
        worst = 0.0
        compared = 0
        problems = []
        for r in rows:
            k = min(range(13), key=lambda j: abs(dk["fr"][j]
                                                 - float(r["freq_hz"])))
            if r["s11_abs"] != "0.5":
                problems.append(("s11_abs", r["freq_hz"], r["s11_abs"]))
            if k == 3:
                continue
            o = [x for x in lp["loads"] if x["name"] == r["load_name"]][0]
            try:
                vals = {c: float(r[c]) for c in value_cols}
            except ValueError:
                problems.append(("empty or not a number", r["freq_hz"],
                                 r["load_name"]))
                continue
            ir, ip, vp, vr = (vals["i_rms_a"], vals["i_pk_a"],
                              vals["v_pk_v"], vals["v_rms_v"])
            p, zr = vals["p_w"], vals["z_re_ohm"]
            worst = _acc(worst, _rel(ip, ir * math.sqrt(2.0)),
                         _rel(vr, vp / math.sqrt(2.0)),
                         _rel(p, ir ** 2 * zr) if p else abs(zr),
                         _rel(ir, o["i_rms_a"][k] * 10.0),
                         _rel(vp, o["v_pk_v"][k] * 10.0),
                         _rel(p, o["p_w"][k] * 100.0) if p
                         else abs(o["p_w"][k]),
                         _rel(vals["share"], o["share"][k]) if p
                         else abs(o["share"][k]))
            side = next(iter(o["stress"]))
            for key, col in stress_cols.items():
                v = o["stress"][side].get(key) if key in o["stress"][side] \
                    else None
                want = None if v is None else v[k] * 10.0
                if want is None:
                    if r[col] != "":
                        problems.append((col, r["load_name"], r[col]))
                elif not r[col]:
                    problems.append((col, r["load_name"], "empty"))
                else:
                    worst = _acc(worst, _rel(float(r[col]), want))
            compared += 1
        refused = [r for r in rows
                   if abs(float(r["freq_hz"]) - dk["fr"][3]) < 1.0]
        check("{0} rows = loads x frequencies; {1} compared (every row not "
              "refused): i_pk = i_rms sqrt 2, v_rms = v_pk / sqrt 2, P = "
              "I_rms^2 Re Z, I/V/P/share and every element-stress column = "
              "the object at 100 W (10x I and V, 100x P), |S11| 0.5".format(
                  len(rows), compared),
              len(rows) == 39 and compared == 36 and not problems
              and worst < 2e-8 and rows[0]["edge"]
              and rows[0]["load_type"] == "series",
              "worst {0:.2g}; {1}".format(worst, problems[:3]))
        check("a refused frequency's value cells are EMPTY and its reason is "
              "given", len(refused) == 3 and all(
                  not r["i_rms_a"] and not r["p_w"] and not r["v_pk_v"]
                  and not any(r[c] for c in stress_cols.values())
                  and r["refused"] == "refused for the test"
                  for r in refused), "")
        # TWO excited ports: "delivered" is their total and the sweep's S11
        # is port 1's active reflection, so |S11| would make the header's
        # forward-power formula wrong — the column is EMPTY and the header
        # says why (review 2026-10-25).
        lp2, _dk, _o = run(lp_mod, "two_port_load", "nec2c",
                           s11_abs=[0.5] * 9)
        path2 = lp_mod.write_csv(lp2, os.path.join(wd, "loads2.csv"))
        with open(path2) as fh:
            text2 = fh.read()
        rows2 = list(csv.DictReader(l for l in text2.splitlines()
                                    if not l.startswith("#")))
        check("two excited ports: s11_abs EMPTY on all {0} rows, the header "
              "saying so; the object carries no |S11|".format(len(rows2)),
              len(rows2) == 9 and all(r["s11_abs"] == "" for r in rows2)
              and lp2["s11_abs"] is None
              and any("single-port" in h and "EMPTY" in h
                      for h in text2.splitlines() if h.startswith("#")),
              "")
    finally:
        shutil.rmtree(wd, ignore_errors=True)


def _note(lp_mod):
    print("-- 13. the run-note line")
    lp, _dk, _o = run(lp_mod, "whip3", "nec2c")
    text = lp_mod.note_line(lp, 8, "best match")
    parts = all("'{0}' {1}".format(o["label"], lp_mod.pct(o["share"][8]))
                in text and "({0} A rms, {1} V pk)".format(
                    lp_mod.fmt(o["i_rms_a"][8]), lp_mod.fmt(o["v_pk_v"][8]))
                in text for o in lp["loads"])
    top = max(((o["share"][k], o["label"], lp["freq_hz"][k])
               for o in lp["loads"] for k in range(13)))
    check("one line: every load's share, A rms and V pk at the 7.3 MHz "
          "point, '(best match)', per 1 W delivered to the feed, and the "
          "highest share over the sweep ('{0}' at {1:.6g} MHz)".format(
              top[1], top[2] / 1e6),
          "\n" not in text and parts and "7.3 MHz (best match)" in text
          and "per 1 W delivered to the feed" in text
          and "Highest over the sweep: '{0}' {1} at {2:.6g} MHz".format(
              top[1], lp_mod.pct(top[0]), top[2] / 1e6) in text, text[:240])
    # The same line held to LITERALS — NEC-2's own numbers for this fixture
    # at 7.3 MHz, per 1 W (100 W: the worked example's 0.736 A rms / 954 V
    # pk base, 0.0884 A rms / 1976 V pk trap). The check above builds its
    # expectation with the product's own formatter, so a formatter that
    # printed 0.0736 A as "0" and 97.6 % as "98 %" passed it (review
    # 2026-10-25); these strings cannot move with it.
    literals = ["'L1_1' 1.08 % (0.0736 A rms, 95.4 V pk)",
                "'L2_1' 0.739 % (0.0384 A rms, 97.2 V pk)",
                "'L3_7' 97.6 % (0.00884 A rms, 198 V pk)",
                "Highest over the sweep: 'L3_7' 99.6 % at 6.6 MHz"]
    missing = [w for w in literals if w not in text]
    check("the note's figures as literals (3 significant figures): "
          "'0.0736 A rms, 95.4 V pk', '97.6 %', '0.00884 A rms, 198 V pk'; "
          "99.952 shows as '100', 0.0736 as '0.0736', 1976.4 as '1976'",
          not missing and lp_mod.fmt(99.952) == "100"
          and lp_mod.pct(0.99952) == "100 %"
          and lp_mod.fmt(0.0736) == "0.0736" and lp_mod.fmt(1976.4) == "1976",
          "missing {0}; fmt(99.952) {1!r}".format(missing,
                                                   lp_mod.fmt(99.952)))
    flat = lp_mod.note_line(lp, 6, "band centre: S11 flat")
    lp["check"]["ok_per_freq"][8] = False
    lp["check"]["reasons"][8] = "a stated reason"
    refused = lp_mod.note_line(lp, 8, "best match")
    lp["check"]["ok_per_freq"] = [False] * 13
    lp["check"]["reasons"] = ["a stated reason"] * 13
    none_passed = lp_mod.note_line(lp, 8, "best match")
    check("the note on a flat S11 says 'band centre: S11 flat'; at a "
          "refused frequency it shows NO numbers and gives the reason; with "
          "NO frequency passed it does not point at 'every frequency the "
          "check passed'",
          "(band centre: S11 flat)" in flat
          and "not shown — a stated reason" in refused
          and "Every frequency the check passed" in refused
          and "A rms" not in refused
          and "The check refused every frequency" in none_passed
          and "the check passed" not in none_passed
          and "A rms" not in none_passed, none_passed[:200])
    lp2, _dk, _o = run(lp_mod, "two_port_load", "nec2c")
    check("two feeds: 'delivered to the 2 feeds together'",
          "delivered to the 2 feeds together" in lp_mod.note_line(
              lp2, 0, "best match"), "")


def _imports():
    print("-- 14. the circuit rules import without FreeCAD; load.py "
          "re-exports them")
    had = "FreeCAD" in sys.modules
    from emstudio.objects import load_circuit
    check("emstudio.objects.load_circuit imports under plain python "
          "(FreeCAD {0}loaded)".format("" if had else "not "),
          not had and "FreeCAD" not in sys.modules
          and callable(load_circuit.circuit_impedance), "")
    # load.py needs FreeCAD at import: give it a stand-in for the import
    # only, then take it away (this gate's process ends after main()).
    stub = types.ModuleType("FreeCAD")
    stub.GuiUp = False
    sys.modules["FreeCAD"] = stub
    try:
        import importlib
        load = importlib.import_module("emstudio.objects.load")
        same = (load.circuit_impedance is load_circuit.circuit_impedance
                and load.NEC_LD_TYPE is load_circuit.NEC_LD_TYPE
                and load.LOAD_TYPES is load_circuit.LOAD_TYPES)
    finally:
        del sys.modules["FreeCAD"]
        sys.modules.pop("emstudio.objects.load", None)
    check("objects/load.py re-exports the SAME circuit_impedance, "
          "NEC_LD_TYPE and LOAD_TYPES objects", same, "")
    z = load_circuit.circuit_impedance("Series R-L-C", 3.0, 39e-6, 0.0, 0.0,
                                       7.1e6)
    want = complex(3.0, 2 * math.pi * 7.1e6 * 39e-6)
    zp = load_circuit.circuit_impedance("Parallel R-L-C", 0.0, 1e-6, 1e-11,
                                        0.0, 40e6)
    wp = 1.0 / (1.0 / (1j * 2 * math.pi * 40e6 * 1e-6)
                + 1j * 2 * math.pi * 40e6 * 1e-11)
    check("circuit_impedance keeps NEC-2's zero rule (series C = 0 a "
          "short; parallel R = 0 an open branch)",
          abs(z - want) < 1e-9 and cmath.isclose(zp, wp, rel_tol=1e-12),
          "{0} / {1}".format(z, zp))


def main():
    from emstudio.post import load_power as lp_mod

    _fixtures()
    _per_fixture(lp_mod)
    _two_port(lp_mod)
    _drive(lp_mod)
    _stress(lp_mod)
    _traps(lp_mod)
    _conductor(lp_mod)
    _remainder(lp_mod)
    _ground_kinds(lp_mod)
    _refusals(lp_mod)
    _unphysical(lp_mod)
    _label(lp_mod)
    _csv(lp_mod)
    _note(lp_mod)
    _imports()
    # a stable NAME (the numbers go in the detail), so a mutation record can
    # say which run failed it
    check("every check executed (EXPECTED_CHECKS)",
          len(EXECUTED) + 1 == EXPECTED_CHECKS,
          "executed {0}, expected {1}".format(len(EXECUTED) + 1,
                                              EXPECTED_CHECKS))
    if FAILURES:
        print("LOAD POWER PARSE GATE FAILED: {0}".format(FAILURES))
        return 1
    print("LOAD POWER PARSE GATE PASSED ({0}/{0} checks)".format(
        len(EXECUTED)))
    return 0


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
        raise SystemExit("load power parse validation failed")
    sys.exit(0)
