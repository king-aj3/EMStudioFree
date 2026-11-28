# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: a NaN impedance from NEC-2 is an ERROR, never a result.

WHY IT EXISTS (measured 2026-10-18, nec2c 1.3.1 AND nec2++ 2.3.4). When NEC
cannot solve a model it prints the input-impedance row as NaN (nec2c "-NAN",
nec2++ "NAN") and exits 0. ``parser.parse_output`` took "the first line with at
least 11 numbers" after each ANTENNA INPUT PARAMETERS heading, so it skipped
the NaN row and kept looking — and the next such line in the whole file is the
deck's EN card ECHO at the very end ("DATA CARD No:   5 EN   0  0  0  0
0.00000E+00 ..."). A 3-point sweep came back as ONE point at the LAST
frequency with Zin = 0 + j0 (a dead short, |S11| = 0 dB), the other two
silently dropped, no error. ``parse_port_impedances`` (the Pro array chain's
reader) did the same and invented a port keyed by the EN card's number; on
nec2++ it read the echo's "N0." as tag 0. Found by the nec2++ lumped-load
probe (build-logs/nec2pp-lumped-load-2026-10-18/), where a parallel load with
R = L = C = 0 produced it — EMStudio refuses that load at write time, but any
model NEC cannot solve prints the same row.

The fix (parser._input_row): a data row is one that STARTS with the integer
TAG and SEG columns, and its nine values must be finite. A NaN, infinite or
incomplete row, or a table with no row at all, raises NecParseError naming the
frequency, the wire and NEC's segment number and the file line — the text Run
Solver shows in its "EMStudio — failed" box.

THE REVIEW ROUND (one round, three reviewers, 2026-10-21) found four product
gaps in the readers and the writer, five gate gaps, and one in the exporter
(nothing refused a .gitattributes line naming an unpublished file); all are
fixed and checked here:

* the CURRENTS reader had the old shape (any line with >= 10 numbers, a
  table closed only by a blank after a row), so on a NaN solve it read the EN
  card echo as a one-row current table at the last frequency, and the Antenna
  Isolation Matrix and the Pro array chain then said "wire tag 1 has 0
  segments" — section 7;
* the legacy Microsoft C runtime spells NaN "1.#QNAN0E+000" / "-1.#IND00E+000";
  the NaN pattern missed both and the row read as a FINITE Zin of 1 + j0 or
  -1 + j0, because a row with MORE than nine numbers was accepted — section 2;
* a sweep starting at 0 Hz (NaN at 0 Hz only) was refused with "check its
  loads and wire geometry"; the writer now refuses such a sweep before NEC
  runs, and the parser's advice names 0 Hz — sections 1 and 8;
* the error named NEC's segment number (counted over the whole model) as if
  it were the wire's own — section 1 (a NaN on the SECOND wire, NEC segment
  32 of a 21-segment wire);
* the gate fed NaN only to the first row of the first frequency, read only
  the ROOT .gitattributes, hand-typed the fixture folder's path, did not see
  a [rename] of .gitattributes, and crashed (StopIteration) on an empty
  fixture — sections 2, 6 and the helpers below.

THE CHECKS — every fixture is REAL solver output (both engines, CRLF as
nec2++ writes it on Windows), so no solver is needed and this runs in CI:

1. **Real NaN files are refused** by BOTH impedance readers: nec2c and nec2++,
   one port and two ports, a NaN on the second wire, and a sweep NaN at its
   0 Hz start only. The message must name the FIRST bad frequency (140 MHz —
   the old reader reported the LAST, 160), the wire's tag, NEC's segment
   number labelled as NEC's, "NaN", the file and the NaN row's line (which
   THIS file finds for itself), and the advice that fits: 0 Hz, or the
   model's loads and geometry.
2. **A bad row anywhere is refused, saying which**: infinite, incomplete
   and over-wide rows; a NaN at the MIDDLE frequency and on the SECOND port
   (synthetic edits of real good files, one row changed); every NaN and
   infinity spelling of glibc, the Windows UCRT and the legacy msvcrt.
3. **A table with no row is refused**, both readers, by each of the three
   guards: its own blank line (row deleted at the first and the last
   frequency), the next FREQUENCY line, and the end of the file — the old
   readers dropped that frequency from the sweep without a word.
4. **No regression**: the good files read exactly the values printed in them —
   pinned here as literals from the rows (nec2c and nec2++ one-port, nec2c
   and nec2++ two-port with both ports keyed by tag). A literal cannot be
   satisfied by construction. Measured beside it: old and new parsers agree
   over every NEC output on disk except the NaN files (record in
   build-logs/nec2-nan-parser-review-2026-10-20/review-round/fixup/).
5. **Card echoes and headings are not rows**: ``_input_row`` returns None for
   both engines' EN echo and both header styles.
6. **The nec2++ fixtures stay CRLF wherever this gate runs** (2026-10-21).
   The gate reads in text mode, so it passed on LF copies, and the public
   repo would have held exactly that: the export left ``.gitattributes``
   behind, and EMStudioFree stores files under ``core.autocrlf=input``. A
   scratch export stored that way checked out all three nec2++ files as LF,
   with this gate still green (no public release carried the fixtures yet).
   Now: the fixtures' BYTES are CRLF on every line; the root
   ``.gitattributes`` keeps them out of conversion (``-text``), read by a
   small reader that must first get its pinned controls right, and — in a
   git work tree — by ``git check-attr`` itself; no other ``.gitattributes``
   exists to override it; and the exporter publishes that file as itself:
   in the Pro tree its audit must refuse a manifest without it, a rename of
   it, a nested one and a rule naming an unpublished file, and in the free
   tree, which has no exporter, the file must have arrived. The nec2c
   fixtures are NOT pinned. A Windows clone with ``core.autocrlf=true``
   checks them out CRLF, and that is fine: the line endings of every
   fixture are printed so a run's record shows which variant it read
   (measured on the Windows VM: all CRLF, gate green).
7. **The currents reader follows the same rule** (review round): on every
   NaN fixture both currents readers raise, naming the frequency, the wire,
   NEC's segment and the line — even when the frequency asked for is one NEC
   solved; on the good files every table is read, seg/tag the right way
   round, and the feed segment's current equals the one the impedance table
   prints; and a currents table ends at its first non-row line.
8. **The writer refuses a sweep NEC-2 cannot solve** (review round):
   ``sweep_refusal`` names a start or stop at or below 0 Hz (or not a
   number), and ``build_wire_model_multi`` raises it as a SweepModelError
   BEFORE it reads anything else of the model.

MUTATION-TESTED (2026-10-18): 26 mutations — 23 of parser.py, 2 of the
fixtures, 1 of this file — each caught by a named check and none by a crash,
and each of the 38 checks of that version failed by at least one. Run in a
scratch copy of the tree, never the live one; record in
``build-logs/nec2pp-lumped-load-2026-10-18/``. Section 6 was mutation-tested
on its own (2026-10-21, 33 mutants), and every check the review round added
on the same day; see ``build-logs/nec2-nan-parser-review-2026-10-20/``.

Run:  python3 tests/validation/nec2_parser_nonfinite.py   (FAST; no FreeCAD,
      no solver)
Pass: exit 0 and 'NEC2 PARSER NONFINITE GATE PASSED'.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import types

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(_HERE))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

_DATA = os.path.join(_HERE, "data", "nec2_parser_nonfinite")

FAILURES = []
EXECUTED = []

#: Every check below runs on every interpreter (no skips exist), so the count
#: is fixed. A loop that silently ran zero times would print PASSED over
#: fewer checks — this makes it fail instead (the green-but-checks-nothing
#: trap). Change it only together with a check added or removed.
#: 38 -> 42 on 2026-10-21: section 6's four checks. 42 -> 82 the same day,
#: the review round: section 1 +4 (the 0 Hz and second-wire files), section
#: 2 +9, section 4 +3 (nec2++ two-port), section 6 +1 (no nested file),
#: section 7 +21 (currents), section 8 +2 (the writer). The exporter check
#: is ONE check in both trees (its free-tree form asserts the file arrived),
#: and 6.2's git cross-check is part of 6.2, never a check of its own that
#: could be skipped, so the count stays fixed.
EXPECTED_CHECKS = 82

#: The NaN fixtures: (file, engine, ports, first bad MHz, tag, NEC segment)
#: of the first NaN impedance row. Decks beside them in _DATA.
NAN_FILES = (("nan_ld1_zero_nec2c.out", "nec2c", 1, 140, 1, 11),
             ("nan_ld1_zero_nec2pp.out", "nec2++", 1, 140, 1, 11),
             ("nan_two_port_nec2c.out", "nec2c", 2, 140, 1, 11),
             ("nan_two_port_nec2pp.out", "nec2++", 2, 140, 1, 11),
             # a sweep 0, 70, 140 MHz: NaN at 0 Hz ONLY (no DC solution);
             # the old reader returned 70 and 140 MHz and dropped 0 Hz
             ("nan_f0_start_nec2c.out", "nec2c", 1, 0, 1, 11),
             # ONE port, on the second of two 21-segment wires (tag 2): NEC
             # prints that wire's segment 11 as 32, the number counted over
             # both wires
             ("nan_tag2_nec2c.out", "nec2c", 1, 140, 2, 32))

#: Zin printed in the good one-port files (deck ld0_rlc.nec: the 1 m dipole
#: with a series R-L-C on its feed segment), copied from the data rows.
GOOD_ONE_PORT = {
    "good_ld0_rlc_nec2c.out": ((140e6, 76.734, -37.695),
                               (150e6, 92.742, 41.579),
                               (160e6, 112.61, 120.76)),
    "good_ld0_rlc_nec2pp.out": ((140e6, 76.737, -37.679),
                                (150e6, 92.746, 41.596),
                                (160e6, 112.62, 120.77)),
}

#: The good two-port files (deck two_port.nec): per frequency, ports (tag,
#: printed GLOBAL seg, Z re, Z im, Y re, Y im, power) — both elements are
#: identical by symmetry, which is why both rows match. The nec2++ file
#: (review round) pins the tag-keyed reader on the engine whose EN echo
#: once read as "tag 0"; the engines differ in the 4th-5th digit, as usual.
GOOD_TWO_PORT = {
    "good_two_port_nec2c.out": (
        (140e6, (122.76, -37.389, 0.0074547, 0.0022705, 0.0037273)),
        (150e6, (149.53, 29.96, 0.0064297, -0.0012883, 0.0032149)),
        (160e6, (181.35, 94.488, 0.0043368, -0.0022595, 0.0021684))),
    "good_two_port_nec2pp.out": (
        (140e6, (122.76, -37.375, 0.0074549, 0.0022697, 0.0037275)),
        (150e6, (149.53, 29.974, 0.0064292, -0.0012888, 0.0032146)),
        (160e6, (181.36, 94.503, 0.0043364, -0.0022596, 0.0021682))),
}

#: The nec2++ fixtures this gate reads, taken from the tables above so that
#: adding one there puts it under section 6 too. nec2++ wrote them on
#: Windows with CRLF on every line.
NEC2PP_FILES = tuple(sorted(
    {n for n, engine, _p, _f, _t, _s in NAN_FILES if engine == "nec2++"}
    | {n for n in list(GOOD_ONE_PORT) + list(GOOD_TWO_PORT)
       if n.endswith("_nec2pp.out")}))

#: The fixture folder as GIT names it (forward slashes, from the repo root):
#: the form .gitattributes patterns are matched against, on every OS.
#: DERIVED from _DATA (review round): a hand-typed copy let a renamed folder
#: keep "passing" against the old path while git no longer protected the
#: moved files (a reviewer's mutant, 42/42).
_DATA_REL = os.path.relpath(_DATA, _ROOT).replace(os.sep, "/")

_IMPEDANCE = "ANTENNA INPUT PARAMETERS"
_CURRENTS = "CURRENTS AND LOCATION"
_FREQ_LINE = re.compile(r"FREQUENCY\s*[:=]\s*([0-9.Ee+-]+)\s*MHz", re.I)
#: THIS file's own reading of a data row (both tables start with two
#: integers) — deliberately not the parser's _ROW_RE.
_TWO_INTS = re.compile(r"\s*(\d+)\s+(\d+)\s")


def check(name, ok, detail=""):
    EXECUTED.append(name)
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " - " + detail if detail else ""))
    if not ok:
        FAILURES.append(name)


def _path(name):
    return os.path.join(_DATA, name)


def _lines(name):
    with open(_path(name), encoding="utf-8", errors="replace") as fh:
        return fh.read().splitlines()


def _tables(lines, heading):
    """[(heading index, [row indices])] for every table under ``heading``,
    0-based — this file's own reading: rows are the lines that start with
    two integers, from the heading to the first other line after them (a
    FREQUENCY line or another heading also ends it). Never raises: a
    truncated file gives fewer or emptier tables, which the checks then
    report by name (an empty fixture used to crash the gate with
    StopIteration and no FAIL line, review round)."""
    out = []
    for i, line in enumerate(lines):
        if heading not in line:
            continue
        rows = []
        for j in range(i + 1, len(lines)):
            if _FREQ_LINE.search(lines[j]) or heading in lines[j]:
                break
            if _TWO_INTS.match(lines[j]):
                rows.append(j)
            elif rows:
                break
        out.append((i, rows))
    return out


def _freq_before(lines, index):
    """MHz of the last FREQUENCY line above ``index``, or None."""
    for k in range(index, -1, -1):
        m = _FREQ_LINE.search(lines[k])
        if m:
            return float(m.group(1))
    return None


def _first_nan(name, heading):
    """(1-based line, first int, second int, MHz) of the first NaN row under
    ``heading`` in the fixture, found HERE by reading the file — or None
    when the fixture holds no such row (named by the caller's check)."""
    lines = _lines(name)
    for _h, rows in _tables(lines, heading):
        for j in rows:
            if re.search(r"nan", lines[j], re.IGNORECASE):
                m = _TWO_INTS.match(lines[j])
                return (j + 1, int(m.group(1)), int(m.group(2)),
                        _freq_before(lines, j))
    return None


def _raises(fn, *args):
    """(exception or None, result) — a reader call that must not crash the
    gate whatever it does."""
    try:
        return None, fn(*args)
    except Exception as exc:                                 # noqa: BLE001
        return exc, None


def _detail(exc, res):
    return ((type(exc).__name__ + ": " + str(exc)[:170]) if exc
            else "RETURNED {0!r}".format(res)[:170])


def _write(lines, tag):
    """A synthetic variant of a real file, written to a temp path."""
    fd, path = tempfile.mkstemp(prefix="nec2_nonfinite_" + tag + "_",
                                suffix=".out")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path


def _row_indices(lines):
    """0-based index of the FIRST impedance row of each frequency."""
    return [rows[0] for _h, rows in _tables(lines, _IMPEDANCE) if rows]


def _poison(row, word):
    """``row`` with its Z columns (re, im) replaced by ``word``, the other
    columns kept: TAG SEG Vr Vi Ir Ii Zr Zi Yr Yi P."""
    toks = row.split()
    return row.replace(toks[6], word, 1).replace(toks[7], word, 1)


def _nec_error(parser, exc, f_mhz, quantity, tag, seg, name, line, what):
    """Why ``exc`` is not the error the product owes the user, or ''."""
    msg = str(exc) if exc else ""
    want = [
        "at {0:g} MHz".format(f_mhz),
        "{0} of wire (tag) {1}, NEC segment {2} (numbered over the whole "
        "model".format(quantity, tag, seg),
        what,
        "{0}, line {1})".format(name, line),
        # the advice that fits the cause (review round): 0 Hz is DC
        ("no solution at 0 Hz" if f_mhz == 0
         else "check its loads and wire geometry"),
    ]
    if not isinstance(exc, parser.NecParseError):
        return "not a NecParseError"
    missing = [w for w in want if w not in msg]
    if f_mhz == 0 and "check its loads" in msg:
        missing.append("(names loads/geometry for a 0 Hz cause)")
    return "missing {0}".format(missing) if missing else ""


def _nan_files(parser):
    print("-- 1. real NaN output is refused, by both impedance readers")
    for name, engine, ports, f_mhz, tag, seg in NAN_FILES:
        found = _first_nan(name, _IMPEDANCE)
        for fn_name in ("parse_output", "parse_port_impedances"):
            label = ("{0} {1}-port {2}, {3}: NecParseError naming {4:g} MHz, "
                     "tag {5} NEC segment {6}, NaN, the line, the advice"
                     .format(engine, ports, name, fn_name, f_mhz, tag, seg))
            if found is None:
                check(label, False, "the fixture holds no NaN impedance row "
                      "(empty or truncated?)")
                continue
            line, f_tag, f_seg, f_at = found
            if (f_tag, f_seg, f_at) != (tag, seg, f_mhz):
                check(label, False, "the fixture's first NaN row is tag {0} "
                      "seg {1} at {2} MHz, not as tabled".format(
                          f_tag, f_seg, f_at))
                continue
            exc, res = _raises(getattr(parser, fn_name), _path(name))
            why = _nec_error(parser, exc, f_mhz, "the input impedance", tag,
                             seg, name, line, "NaN (not a number)")
            # the passing text in full: the record shows what a user reads
            check(label, not why, why + " | " + _detail(exc, res) if why
                  else str(exc))


def _bad_values(parser):
    print("-- 2. a bad row anywhere is refused, saying which")
    base = _lines("good_ld0_rlc_nec2c.out")
    firsts = _row_indices(base)
    first = firsts[0]
    row = base[first]
    toks = row.split()
    # 2a. the first row: infinite, incomplete, over-wide (the exact count is
    # what stops a split "1.#QNAN" from reading as nine finite numbers)
    inf = list(base)
    inf[first] = row.replace(toks[6], "INF", 1).replace(toks[7], "-INF", 1)
    short = list(base)
    short[first] = "    {0}    {1}  {2}  {3}  {4}".format(*toks[:5])
    wide = list(base)
    wide[first] = row + "  1.0000E+00  2.0000E+00"
    for tag, lines, word in (("inf", inf, "infinite"),
                             ("short", short, "incomplete (3 of the 9"),
                             ("wide", wide,
                              "malformed (11 values where NEC prints 9)")):
        path = _write(lines, tag)
        try:
            for fn_name in ("parse_output", "parse_port_impedances"):
                exc, res = _raises(getattr(parser, fn_name), path)
                msg = str(exc) if exc else ""
                check("{0} row, {1}: NecParseError saying '{2}' at line {3}"
                      .format(tag, fn_name, word, first + 1),
                      isinstance(exc, parser.NecParseError) and word in msg
                      and "at 140 MHz" in msg
                      and ", line {0})".format(first + 1) in msg,
                      _detail(exc, res))
        finally:
            os.remove(path)

    # 2b. the MIDDLE frequency (review round): every NaN the gate fed sat at
    # the first frequency, so a reader that skipped a bad row once one
    # frequency had been read passed 42/42 — returning a shorter sweep with
    # no error, the original bug's symptom.
    mid = list(base)
    mid[firsts[1]] = _poison(base[firsts[1]], "-NAN")
    path = _write(mid, "mid")
    try:
        for fn_name in ("parse_output", "parse_port_impedances"):
            exc, res = _raises(getattr(parser, fn_name), path)
            msg = str(exc) if exc else ""
            check("NaN at the MIDDLE frequency, {0}: NecParseError at 150 "
                  "MHz, line {1}".format(fn_name, firsts[1] + 1),
                  isinstance(exc, parser.NecParseError) and "NaN" in msg
                  and "at 150 MHz" in msg
                  and ", line {0})".format(firsts[1] + 1) in msg,
                  _detail(exc, res))
    finally:
        os.remove(path)

    # 2c. the multi-port reader past its first row and first frequency
    two = _lines("good_two_port_nec2c.out")
    tables = [rows for _h, rows in _tables(two, _IMPEDANCE)]
    cases = (
        # port 2 at 140 MHz: both NaN two-port fixtures are NaN on BOTH
        # rows, so row 1 raised before row 2 was ever read, and a reader
        # that skipped bad rows once one was read returned port 1 alone
        ("second port", tables[0][1], 140, 2, 32),
        # port 1 at 150 MHz: the same skip, one frequency later
        ("middle frequency", tables[1][0], 150, 1, 11),
    )
    for where, j, f_mhz, tag, seg in cases:
        lines = list(two)
        lines[j] = _poison(two[j], "-NAN")
        path = _write(lines, "two_" + where.replace(" ", "_"))
        try:
            exc, res = _raises(parser.parse_port_impedances, path)
            why = _nec_error(parser, exc, f_mhz, "the input impedance", tag,
                             seg, os.path.basename(path), j + 1,
                             "NaN (not a number)")
            check("two-port, NaN on the {0} (tag {1}), parse_port_impedances"
                  ": NecParseError at {2} MHz naming tag {1} NEC segment {3}"
                  ", line {4}".format(where, tag, f_mhz, seg, j + 1),
                  not why, why + " | " + _detail(exc, res) if why else "")
            if where == "second port":
                # parse_output keeps the FIRST port only (the historic
                # single-port contract the six NEC gates depend on), so it
                # never reads port 2's row: pinned so that a reader of this
                # file can see it is deliberate, not missed.
                exc, res = _raises(parser.parse_output, path)
                want = [complex(v[0], v[1]) for _f, v in
                        GOOD_TWO_PORT["good_two_port_nec2c.out"]]
                check("two-port, NaN on the second port, parse_output: the "
                      "FIRST port's printed Zin (by contract it reads row 1 "
                      "only)",
                      exc is None and res.zin.tolist() == want,
                      _detail(exc, None if res is None
                              else res.zin.tolist()))
        finally:
            os.remove(path)

    # 2d. every spelling of NaN and infinity a C library prints, in a real
    # row's Z columns. The legacy msvcrt ones (older MinGW, MSVC before
    # 2015) used to read as FINITE: "1.#QNAN0E+000" split into "1" and
    # "0E+000" (review round, measured on the parser of 2026-10-19).
    families = (
        ("glibc / UCRT (C99)",
         (("NAN", "NaN"), ("-NAN", "NaN"), ("nan", "NaN"), ("-nan", "NaN"),
          ("-nan(ind)", "NaN"), ("nan(snan)", "NaN"), ("INF", "infinite"),
          ("-INF", "infinite"), ("inf", "infinite"), ("-inf", "infinite"),
          ("Infinity", "infinite"), ("-Infinity", "infinite"))),
        ("legacy msvcrt",
         (("1.#QNAN0E+000", "NaN"), ("-1.#QNAN0E+000", "NaN"),
          ("-1.#IND00E+000", "NaN"), ("1.#SNAN0E+000", "NaN"),
          ("-1.#QNAN", "NaN"), ("1.#INF00E+000", "infinite"),
          ("-1.#INF00E+000", "infinite"))),
    )
    for family, spellings in families:
        off = []
        for token, word in spellings:
            try:
                got = parser._input_row(_poison(row, token))
                off.append("{0}: READ AS {1}".format(token, got[2][4:6]))
            except parser._BadRow as exc:
                if not exc.what.startswith(word):
                    off.append("{0}: '{1}'".format(token, exc.what))
            except Exception as exc:                         # noqa: BLE001
                off.append("{0}: {1!r}".format(token, exc))
        check("{0} NaN / infinity spellings: every one refused as NaN or "
              "infinite ({1})".format(family, len(spellings)), not off,
              "; ".join(off) if off else
              ", ".join(t for t, _w in spellings))


def _empty_tables(parser):
    print("-- 3. a table with no row is refused (blank, next frequency, end "
          "of file)")
    base = _lines("good_ld0_rlc_nec2c.out")
    rows = _row_indices(base)
    heads = [i for i, l in enumerate(base) if _IMPEDANCE in l]
    freq2 = [i for i, l in enumerate(base) if _FREQ_LINE.search(l)][1]
    cases = (
        # the row deleted: the table's own blank line ends it
        ("first", [l for i, l in enumerate(base) if i != rows[0]], 140, 0),
        ("last", [l for i, l in enumerate(base) if i != rows[-1]], 160, -1),
        # no blank at all — a file cut off after the heading (END-OF-FILE
        # path), and the next FREQUENCY line straight after the heading
        # (NEXT-FREQUENCY path). Real output always has the blank, so only
        # these reach the other two guards; without them a mutation deleting
        # either guard survived (2026-10-18).
        ("cut-off", base[:rows[0]], 140, 0),
        ("next-frequency", base[:rows[0]] + base[freq2:], 140, 0),
    )
    for where, lines, f_mhz, k in cases:
        path = _write(lines, "empty_" + where.replace("-", "_"))
        try:
            for fn_name in ("parse_output", "parse_port_impedances"):
                exc, res = _raises(getattr(parser, fn_name), path)
                msg = str(exc) if exc else ""
                check("empty table ({0}), {1}: NecParseError 'no rows' "
                      "at {2} MHz, heading line {3}".format(
                          where, fn_name, f_mhz, heads[k] + 1),
                      isinstance(exc, parser.NecParseError)
                      and "no rows" in msg
                      and "at {0} MHz".format(f_mhz) in msg
                      and ", line {0})".format(heads[k] + 1) in msg,
                      _detail(exc, res))
        finally:
            os.remove(path)


def _no_regression(parser):
    print("-- 4. good files read exactly the printed values")
    for name, want in sorted(GOOD_ONE_PORT.items()):
        exc, res = _raises(parser.parse_output, _path(name))
        got = [] if exc else list(zip(res.freq.tolist(), res.zin.tolist()))
        check("{0}: parse_output reads all 3 frequencies".format(name),
              exc is None and [f for f, _z in got] == [w[0] for w in want],
              repr(exc) if exc else "{0} rows".format(len(got)))
        check("{0}: parse_output Zin == the printed rows".format(name),
              exc is None and len(got) == len(want) and all(
                  abs(z - complex(r, x)) < 1e-9
                  for (_f, z), (_g, r, x) in zip(got, want)),
              repr(exc) if exc else str([z for _f, z in got]))
        exc, res = _raises(parser.parse_port_impedances, _path(name))
        rows = [] if exc else [(e["freq_hz"], [r["z"] for r in e["rows"]])
                               for e in res]
        check("{0}: parse_port_impedances agrees, one row per frequency"
              .format(name),
              exc is None and [(f, zs) for f, zs in rows]
              == [(w[0], [complex(w[1], w[2])]) for w in want],
              repr(exc) if exc else str(rows))
    for name, want in sorted(GOOD_TWO_PORT.items()):
        exc, res = _raises(parser.parse_port_impedances, _path(name))
        shape = None if exc else [(e["freq_hz"], [(r["tag"], r["seg"])
                                                  for r in e["rows"]])
                                  for e in res]
        check("{0}: 3 frequencies x ports tag 1 seg 11 and tag 2 seg 32 "
              "(global), in EX order".format(name),
              exc is None and shape == [(f, [(1, 11), (2, 32)])
                                        for f, _v in want],
              repr(exc) if exc else str(shape))
        ok = exc is None and len(res) == len(want) and all(
            abs(r["z"] - complex(v[0], v[1])) < 1e-9
            and abs(r["y"] - complex(v[2], v[3])) < 1e-12
            and abs(r["power_w"] - v[4]) < 1e-12
            and r["v"] == complex(1.0, 0.0)
            for e, (_f, v) in zip(res or [], want) for r in e["rows"])
        check("{0}: every port's V, Z, Y and power == the printed row"
              .format(name), ok, repr(exc) if exc else "")
        exc, res = _raises(parser.parse_output, _path(name))
        check("{0}: parse_output keeps the FIRST port (the historic "
              "single-port contract)".format(name),
              exc is None and res.zin.tolist() == [complex(v[0], v[1])
                                                   for _f, v in want],
              repr(exc) if exc else str(res.zin.tolist()))


def _not_rows(parser):
    print("-- 5. card echoes and headings are not rows")
    samples = {
        "nec2c EN echo": "  DATA CARD No:   5 EN   0     0     0     0  "
                         "0.00000E+00  0.00000E+00  0.00000E+00  0.00000E+00"
                         "  0.00000E+00  0.00000E+00",
        "nec2++ EN echo": "*****  DATA CARD N0.   5 EN   0     0     0     0"
                          "  0.00000E+00  0.00000E+00  0.00000E+00  "
                          "0.00000E+00  0.00000E+00  0.00000E+00",
        "TAG/SEG heading": "  TAG   SEG       VOLTAGE (VOLTS)         "
                           "CURRENT (AMPS)         IMPEDANCE (OHMS)",
        "nec2c units line": "  No:   No:     REAL      IMAGINARY     REAL",
        "nec2++ units line": "  NO.   NO.     REAL      IMAGINARY     REAL",
        "blank line": "",
    }
    # Taken from the fixtures themselves, so a fixture that stopped holding
    # the echo would fail here rather than test a string nothing prints.
    for name, eng in (("good_ld0_rlc_nec2c.out", "nec2c EN echo"),
                      ("good_ld0_rlc_nec2pp.out", "nec2++ EN echo")):
        echo = [l for l in _lines(name) if re.search(r"DATA CARD N[o0][.:]\s+"
                                                     r"\d+ EN", l)]
        check("{0} is in {1} as written above".format(eng, name),
              len(echo) == 1 and echo[0].rstrip() == samples[eng].rstrip(),
              repr(echo)[:160])
    for label, line in sorted(samples.items()):
        try:
            got = parser._input_row(line)
        except Exception as exc:                             # noqa: BLE001
            got = exc
        check("_input_row({0}) is None".format(label), got is None,
              repr(got)[:120])


def _endings(name):
    """(lines ending LF, of which CRLF, bare CR) in the fixture's BYTES — a
    text-mode read turns CRLF into LF and cannot tell them apart."""
    with open(_path(name), "rb") as fh:
        data = fh.read()
    lf, crlf = data.count(b"\n"), data.count(b"\r\n")
    return lf, crlf, data.count(b"\r") - crlf


def _attr_regex(pattern):
    """A .gitattributes path pattern as a regex over the repo-relative path,
    or None for syntax this reader does not handle.

    Git's rules (gitattributes(5), which uses the .gitignore pattern syntax):
    a pattern with a slash is anchored at the repo root; one without matches
    the basename at any depth; ``*`` and ``?`` never cross a ``/``. Only
    that much is read — all the one rule here needs. ``**``, character
    classes, quoted or escaped patterns, ``!`` (forbidden in attribute
    files) and a trailing ``/`` (it matches only a directory, never a file
    under it) are NOT: the check then FAILS and names the pattern, rather
    than guess whether it covers the fixtures. ``ATTR_CONTROLS`` pins every
    branch, so a reader that drifted from git fails before it judges.
    """
    if (not pattern or pattern[0] in '"!' or "\\" in pattern
            or "[" in pattern or "**" in pattern or pattern.endswith("/")):
        return None
    anchored = "/" in pattern
    out = []
    for ch in pattern.lstrip("/"):
        out.append("[^/]*" if ch == "*" else "[^/]" if ch == "?"
                   else re.escape(ch))
    return re.compile(("" if anchored else "(?:.*/)?") + "".join(out) + r"\Z")


#: The .gitattributes reader's controls: (pattern, path, should match), one
#: per rule it implements, answered by git's own documented semantics (and
#: cross-checked against ``git check-attr`` when this was written, record in
#: build-logs/nec2-nan-parser-review-2026-10-20/). None = must refuse to read.
ATTR_CONTROLS = (
    ("tests/x/*_nec2pp.out", "tests/x/good_nec2pp.out", True),
    # * stops at /
    ("tests/x/*_nec2pp.out", "tests/x/sub/a_nec2pp.out", False),
    ("tests/x/*_nec2pp.out", "y/tests/x/a_nec2pp.out", False),    # anchored
    ("tests/x/*_nec2pp.out", "tests/x/a_nec2pp.out.bak", False),  # whole path
    ("*_nec2pp.out", "tests/x/a_nec2pp.out", True),     # no slash: any depth
    ("/README.txt", "README.txt", True),                # leading / anchors
    ("/README.txt", "docs/README.txt", False),
    ("a_nec2p?.out", "deep/a_nec2pp.out", True),        # ? is one character
    ("tests/a?b", "tests/a/b", False),                  # ...never a /
    ("tests/a.b", "tests/aXb", False),                  # . is literal
    ("**/x.out", "x.out", None),                        # not read: refused
    ("[ab].out", "a.out", None),
    ("dir/", "dir/x", None),
    ('"q.out"', "q.out", None),
    ("!x.out", "x.out", None),
)

#: ...and the attribute logic: (.gitattributes text, path, state).
TEXT_CONTROLS = (
    ("*.out -text\n", "a.out", "unset"),
    ("*.out binary\n", "a.out", "unset"),               # binary = -text …
    ("*.out -text\n*.out text\n", "a.out", "set"),      # the LAST line wins
    ("*.out text=auto\n", "a.out", "text=auto"),
    ("*.out -text\n*.out !text\n", "a.out", None),      # back to unspecified
    ("[attr]raw -text\n# x.out -text\n*.txt -text\n", "a.out", None),
    ("*.out -text\n[ab].txt -text\n", "a.out", "unread: [ab].txt"),
)


def _text_attr(rel, text):
    """The ``text`` attribute .gitattributes ``text`` gives the path ``rel``:
    'unset' (``-text`` or ``binary``: stored byte for byte), 'set', 'text=…',
    None (unspecified, so core.autocrlf decides), or 'unread: <pattern>'.

    The LAST matching line wins, as in git. One pattern this reader cannot
    parse makes the answer 'unread' even when it would not match: it could,
    and a guess is how a check comes to pass on a file it never read."""
    state = None
    for raw in text.splitlines():
        line = raw.strip()
        # comments, blanks and macro DEFINITIONS (which name no path)
        if not line or line.startswith("#") or line.startswith("[attr]"):
            continue
        pattern, attrs = line.split()[0], line.split()[1:]
        rx = _attr_regex(pattern)
        if rx is None:
            return "unread: " + pattern
        if not rx.match(rel):
            continue
        for a in attrs:
            if a in ("-text", "binary"):
                state = "unset"
            elif a == "text":
                state = "set"
            elif a.startswith("text="):
                state = a
            elif a == "!text":
                state = None
    return state


def _git_work_tree():
    """git's path when _ROOT is the top of a git work tree and git runs,
    else None. Only then is git asked anything: a tree without ``.git`` (a
    scratch copy, the export before it is committed) has no git answer to
    give, and on macOS a bare ``git`` with no developer tools installed
    opens an install prompt instead of answering."""
    if not os.path.exists(os.path.join(_ROOT, ".git")):
        return None
    return shutil.which("git")


def _git(git, *args):
    """(returncode, stdout, stderr) of ``git -C _ROOT args``."""
    try:
        p = subprocess.run([git, "-C", _ROOT] + list(args),
                           capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.SubprocessError) as exc:
        return -1, "", str(exc)


def _git_text_states(git, rels):
    """{rel: state} as ``git check-attr text`` answers it (states spelled
    as _text_attr spells them), or an error string."""
    rc, out, err = _git(git, "check-attr", "text", "--", *rels)
    if rc != 0:
        return "git check-attr failed (rc {0}): {1}".format(rc, err.strip())
    got = {}
    for line in out.splitlines():
        path, _attr, value = line.rsplit(": ", 2)
        got[path] = {"unset": "unset", "set": "set",
                     "unspecified": None}.get(value, "text=" + value)
    return got


def _other_attribute_files(git):
    """(.gitattributes files below the root, how they were found). In a git
    work tree: the ones git tracks or would add (``git add -A``); elsewhere
    every one on disk, ``.git`` folders skipped."""
    if git:
        rc, out, err = _git(git, "ls-files", "--cached", "--others",
                            "--exclude-standard")
        if rc != 0:
            return (["(git ls-files failed: {0})".format(err.strip())],
                    "git ls-files")
        found = sorted({l.strip() for l in out.splitlines()
                        if l.strip().endswith("/.gitattributes")})
        return found, "git ls-files, tracked and addable"
    found = []
    for dirpath, dirnames, filenames in os.walk(_ROOT):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        if ".gitattributes" in filenames and dirpath != _ROOT:
            found.append(os.path.relpath(
                os.path.join(dirpath, ".gitattributes"), _ROOT)
                .replace(os.sep, "/"))
    return sorted(found), "the folder tree on disk"


def _line_endings(_parser):
    print("-- 6. the nec2++ fixtures stay CRLF (the bytes, the git rule, the "
          "export)")
    # Coverage first: every fixture's endings AS READ HERE, so a run's record
    # shows which variant it exercised (a Windows clone with autocrlf=true
    # checks the nec2c files out CRLF; Linux and macOS keep them LF).
    seen = []
    for name in sorted(os.listdir(_DATA)):
        if name.endswith(".out"):
            lf, crlf, _bare = _endings(name)
            seen.append("{0} {1}".format(
                name, "CRLF" if lf and crlf == lf else
                "LF" if not crlf else "MIXED {0}/{1}".format(crlf, lf)))
    print("  ....  fixture line endings here: " + "; ".join(seen))

    # 6.1 — the bytes. Every *_nec2pp.out on disk, and at least the ones the
    # tables above read (an empty listing must not pass).
    on_disk = sorted(n for n in os.listdir(_DATA) if n.endswith("_nec2pp.out"))
    bad = []
    for name in on_disk:
        lf, crlf, bare = _endings(name)
        if not lf or crlf != lf or bare:
            bad.append("{0}: {1} of {2} lines CRLF, {3} bare CR".format(
                name, crlf, lf, bare))
    missing = sorted(set(NEC2PP_FILES) - set(on_disk))
    check("every *_nec2pp.out fixture is CRLF on every line, as nec2++ "
          "wrote it (bytes; {0} files)".format(len(NEC2PP_FILES)),
          not bad and not missing,
          ("not CRLF: {0}; missing: {1} - a git checkout converted them "
           "(see .gitattributes), or they were re-captured on Linux"
           .format(bad, missing)) if bad or missing else
          ", ".join("{0} {1}/{1}".format(n, _endings(n)[0]) for n in on_disk))

    # 6.2a — the reader first, on its controls: a reader that drifted from
    # git would otherwise judge the real file wrongly in either direction.
    # The name says how many it ANSWERS and how many it must REFUSE (review
    # round: "22 answered as git does" overstated it by the 6 refusals).
    off = []
    for pattern, rel, want in ATTR_CONTROLS:
        rx = _attr_regex(pattern)
        got = None if rx is None else bool(rx.match(rel))
        if got is not want:
            off.append("{0!r} on {1!r}: {2} (want {3})".format(
                pattern, rel, got, want))
    for text, rel, want in TEXT_CONTROLS:
        got = _text_attr(rel, text)
        if got != want:
            off.append("{0!r} for {1!r}: {2!r} (want {3!r})".format(
                text, rel, got, want))
    refused = (sum(1 for _p, _r, w in ATTR_CONTROLS if w is None)
               + sum(1 for _t, _r, w in TEXT_CONTROLS
                     if isinstance(w, str) and w.startswith("unread")))
    total = len(ATTR_CONTROLS) + len(TEXT_CONTROLS)
    check("the .gitattributes reader gets its {0} controls right ({1} "
          "answered as git does, {2} refused)".format(
              total, total - refused, refused), not off,
          "; ".join(off)[:300] if off else
          "{0} patterns, {1} attribute cases".format(len(ATTR_CONTROLS),
                                                     len(TEXT_CONTROLS)))

    # 6.2 — the rule that keeps them so in every clone: the root file as the
    # reader reads it, and, in a git work tree, as GIT reads it (git also
    # knows macros, the legacy `crlf` attribute and the user's own
    # attributes file, none of which the reader parses). Where git cannot be
    # asked the detail says so; the reader's answer still has to be right.
    ga = os.path.join(_ROOT, ".gitattributes")
    text = open(ga, encoding="utf-8").read() if os.path.isfile(ga) else None
    rels = [_DATA_REL + "/" + n for n in NEC2PP_FILES]
    states = {r: (_text_attr(r, text) if text is not None
                  else "no .gitattributes") for r in rels}
    wrong = {r: s for r, s in states.items() if s != "unset"}
    git = _git_work_tree()
    if git:
        g = _git_text_states(git, rels)
        if isinstance(g, str):
            wrong["git"] = g
        else:
            wrong.update({"git: " + r: g.get(r, "not answered")
                          for r in rels if g.get(r, "?") != "unset"})
        basis = "the reader and git check-attr agree: unset"
    else:
        basis = ("the reader: unset; git not asked (no .git here, or no "
                 "git on PATH)")
    check(".gitattributes keeps every nec2++ fixture out of line-ending "
          "conversion (-text)", not wrong,
          ("{0} - without it a core.autocrlf=input repo stores them LF and "
           "its clones test edited copies (an export that dropped the file "
           "did exactly that, 2026-10-21)".format(wrong)) if wrong else
          "{0} for all {1}".format(basis, len(states)))

    # 6.2b — nothing deeper overrides it (review round). git applies the
    # DEEPEST .gitattributes last, so a nested "*.out text" beside the
    # fixtures turned them LF on `git add` while 6.2, reading the root
    # file only, stayed green (a reviewer's mutant, measured with git).
    # The reader does not walk nested files; it refuses that they exist.
    others, how = _other_attribute_files(git)
    check("no .gitattributes below the root (a deeper one overrides the root "
          "rule for the files under it, and this gate reads only the root)",
          not others, ("found {0} ({1})".format(others, how)) if others
          else "none ({0})".format(how))

    # 6.3 — the export carries that rule, as itself. Asked of the EXPORTER
    # where it exists. Keyed on the exporter SCRIPT (review round), as
    # fasthenry_guidance keys on it: keyed on the manifest, a Pro tree whose
    # manifest was deleted took the free-tree branch and passed.
    tools = os.path.join(_ROOT, "tools")
    if not os.path.isfile(os.path.join(tools, "export_free.py")):
        # THE FREE TREE. The exporter and its manifest are Pro-only (denied
        # by the manifest), and this tree is their OUTPUT: the one way to ask
        # "did the export carry the rule" here is whether the file arrived.
        # A real assertion, not a skip — a free tree without it fails.
        check("export carries .gitattributes (free tree: the exporter is "
              "Pro-only, so the file must have ARRIVED here)",
              os.path.isfile(ga),
              "present" if os.path.isfile(ga) else
              "MISSING - the export left it behind; every clone of this repo "
              "stores the nec2++ fixtures by its own defaults")
        return
    name = ("export carries .gitattributes as itself (Pro tree: the "
            "exporter publishes it unrenamed with the fixtures; its audit "
            "refuses a manifest without it, a rename of it, a nested one and "
            "a rule naming an unpublished file or none)")
    if not os.path.isfile(os.path.join(tools, "free_manifest.toml")):
        check(name, False, "tools/export_free.py is here but its manifest "
              "is not - nothing can be exported")
        return
    sys.path.insert(0, tools)
    try:
        import export_free as ef
    finally:
        sys.path.remove(tools)
    man = ef._load_manifest(ef.MANIFEST)
    # The files the audit is shown: this gate's fixtures PLUS every file
    # another root rule names, found on disk with this gate's own reader.
    # WHY (v1.15.0 integration, 2026-10-25): the root file gained rules for
    # the lumped_load_nec2 and load_power nec2++ fixtures (built in a
    # separate tree), and shown only this gate's fixtures the audit called
    # both rules "stale" — a FAIL on a correct file (measured). Found by the
    # rule, not listed by name, so a rule that names nothing on disk still
    # reaches the audit as stale, and every file a rule names must still be
    # PUBLISHED for `published == files` below. A pattern the reader cannot
    # read adds nothing (6.2's reader check names it).
    extra = set()
    rxs = [_attr_regex(ln.split()[0]) for ln in (text or "").splitlines()
           if ln.strip() and not ln.lstrip().startswith("#")]
    rxs = [rx for rx in rxs if rx is not None]
    for dirpath, dirnames, filenames in os.walk(_ROOT):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
        for fn in filenames:
            rel = os.path.relpath(os.path.join(dirpath, fn),
                                  _ROOT).replace(os.sep, "/")
            if rel not in rels and any(rx.match(rel) for rx in rxs):
                extra.add(rel)
    files = [".gitattributes"] + rels + sorted(extra)
    published = [f for f in files if ef._is_exported(man, f)]
    as_named = ef._renamed(man, [".gitattributes"]) == [".gitattributes"]

    def said(m, fl):
        return [p for p in ef.audit(m, fl) if ".gitattributes" in p]

    said_real = said(man, files)
    no_include = dict(man)
    no_include["include"] = [p for p in man.get("include", [])
                             if not ef._matches(".gitattributes", [p])]
    renamed = dict(man)
    renamed["rename"] = dict(man.get("rename", {}) or {})
    renamed["rename"][".gitattributes"] = "docs/gitattributes.txt"
    nested = files + [_DATA_REL + "/.gitattributes"]
    refusals = {
        "no include": said(no_include, files)
        if len(no_include["include"]) < len(man.get("include", [])) else [],
        "renamed": said(renamed, files),
        "nested": said(man, nested),
        # every line is public: a rule naming a Pro-only path, and one that
        # names nothing published, are both refused (planted through
        # _attributes_problems, so its wiring to the rule reader is tested)
        "Pro-only rule": ef._attributes_problems(
            man, files + ["emstudio/system/x.py"],
            text=(text or "") + "\nemstudio/system/*.py -text\n"),
        "stale rule": ef._attributes_problems(
            man, files, text=(text or "") + "\nno/such/*.zz -text\n"),
    }
    silent = sorted(k for k, v in refusals.items() if not v)
    # the exporter's own pattern reader must give this gate's reader's
    # answers on the same controls: the two are copies (the gate is public,
    # the exporter is not), and a drifted copy would judge rules wrongly
    drift = []
    for pattern, rel, want in ATTR_CONTROLS:
        rx = ef._attr_pattern_regex(pattern)
        if (None if rx is None else bool(rx.match(rel))) is not want:
            drift.append(pattern + " on " + rel)
    check(name,
          published == files and as_named and not said_real and not silent
          and not drift,
          "published {0}/{1}; unrenamed: {2}; audit on the real manifest: "
          "{3}; refused: {4}; NOT refused: {5}; exporter's pattern reader "
          "off on: {6}".format(
              len(published), len(files), as_named, said_real or "nothing",
              sorted(k for k, v in refusals.items() if v), silent or "none",
              drift or "none of {0}".format(len(ATTR_CONTROLS))))


def _currents(parser):
    print("-- 7. the currents reader: a NaN is an error there too")
    # 7.1 — every NaN fixture, both currents readers. The first NaN CURRENT
    # row is found here; parse_currents is asked for a frequency NEC DID
    # solve where there is one (the 0 Hz file at 140 MHz): a NaN anywhere in
    # the run refuses the whole run, as the impedance readers do, rather than
    # hand back the solved part as if it were all of it.
    for name, engine, ports, _f, _t, _s in NAN_FILES:
        found = _first_nan(name, _CURRENTS)
        for fn_name, args in (("parse_currents", (_path(name), 140e6)),
                              ("parse_currents_all", (_path(name),))):
            label = ("{0} {1}-port {2}, {3}: NecParseError naming the first "
                     "NaN current's frequency, wire, NEC segment and line"
                     .format(engine, ports, name, fn_name))
            if found is None:
                check(label, False, "the fixture holds no NaN currents row "
                      "(empty or truncated?)")
                continue
            line, seg, tag, f_at = found        # columns: SEG then TAG
            exc, res = _raises(getattr(parser, fn_name), *args)
            why = _nec_error(parser, exc, f_at, "the current", tag, seg,
                             name, line, "NaN (not a number)")
            check(label, not why, why + " | " + _detail(exc, res) if why
                  else "{0:g} MHz, tag {1} seg {2}, line {3}".format(
                      f_at, tag, seg, line))

    # 7.2 — the good files: every table, read the right way round, and the
    # feed segment's current equal to the one the IMPEDANCE table prints (two
    # tables of the same file, two code paths; they agree only if both read
    # the right columns — measured identical to the printed digit).
    layouts = {"good_ld0_rlc_nec2c.out": 1, "good_ld0_rlc_nec2pp.out": 1,
               "good_two_port_nec2c.out": 2, "good_two_port_nec2pp.out": 2}
    for name, wires in sorted(layouts.items()):
        exc, res = _raises(parser.parse_currents_all, _path(name))
        want_seg = list(range(1, 21 * wires + 1))
        want_tag = [t for t in range(1, wires + 1) for _k in range(21)]
        got = None if exc else [
            (round(c["freq"] / 1e6, 6), c["seg"].tolist(), c["tag"].tolist())
            for c in res]
        check("{0}: parse_currents_all reads 3 tables (140/150/160 MHz) of "
              "{1} rows, SEG and TAG the right way round".format(
                  name, 21 * wires),
              got == [(f, want_seg, want_tag) for f in (140.0, 150.0, 160.0)],
              repr(exc) if exc else str([(f, len(s), t[:1] + t[-1:])
                                         for f, s, t in got or []]))
        exc2, ports = _raises(parser.parse_port_impedances, _path(name))
        off = []
        if exc or exc2:
            off.append(repr(exc or exc2))
        else:
            for c, e in zip(res, ports):
                pairs = list(zip(c["seg"].tolist(), c["tag"].tolist()))
                for r in e["rows"]:
                    # the ONE currents row with the port's SEG and TAG — a
                    # lookup that cannot raise (a swapped-column mutant
                    # crashed .index() here instead of failing by name)
                    ks = [k for k, st in enumerate(pairs)
                          if st == (r["seg"], r["tag"])]
                    if len(ks) != 1:
                        off.append("{0:g} MHz: {1} currents rows for tag {2} "
                                   "seg {3}".format(e["freq_hz"] / 1e6,
                                                    len(ks), r["tag"],
                                                    r["seg"]))
                    elif abs(c["i_complex"][ks[0]] - r["i"]) > 1e-12:
                        off.append("{0:g} MHz tag {1}: {2} vs {3}".format(
                            e["freq_hz"] / 1e6, r["tag"],
                            c["i_complex"][ks[0]], r["i"]))
        check("{0}: the feed segment's current == the impedance table's, at "
              "every frequency and port".format(name), not off,
              "; ".join(off)[:200] if off else
              "{0} port rows".format(sum(len(e["rows"]) for e in ports)))

    # 7.3 — a table ends at its first non-row line. Real output always
    # follows the rows with a blank (measured on every currents table on
    # disk), so this plants the case it guards: a two-integer line straight
    # after that blank (a copy of the impedance row, 9 values). Read into
    # the table it would be refused as malformed; the reader must not.
    base = _lines("good_ld0_rlc_nec2c.out")
    tables = _tables(base, _CURRENTS)
    end = tables[0][1][-1] + 1                   # the blank after the rows
    planted = base[:end + 1] + [base[_row_indices(base)[0]]] + base[end + 1:]
    path = _write(planted, "currents_end")
    try:
        exc, res = _raises(parser.parse_currents_all, path)
        exc0, ref = _raises(parser.parse_currents_all,
                            _path("good_ld0_rlc_nec2c.out"))
        same = (exc is None and exc0 is None and len(res) == len(ref)
                and all(a["seg"].tolist() == b["seg"].tolist()
                        and a["i_complex"].tolist() == b["i_complex"].tolist()
                        for a, b in zip(res, ref)))
        check("a currents table ends at its first non-row line (a two-integer "
              "line after its blank is not read into it)", same,
              _detail(exc, res and [len(c["seg"]) for c in res]))
    finally:
        os.remove(path)


def _writer_refusal(_parser):
    print("-- 8. the writer refuses a sweep NEC-2 cannot solve")
    from emstudio.solvers.nec2 import writer
    nan = float("nan")
    cases = (((140e6, 160e6), None),
             ((0.0, 70e6), "FrequencyStart is 0 MHz"),
             ((-140e6, 140e6), "FrequencyStart is -140 MHz"),
             ((140e6, 0.0), "FrequencyStop is 0 MHz"),
             ((nan, 160e6), "FrequencyStart is not a number"),
             ((0.0, -1e6), "FrequencyStop is -1 MHz"))
    off = []
    for (f1, f2), want in cases:
        got = writer.sweep_refusal(f1, f2)
        if want is None:
            if got is not None:
                off.append("{0}..{1}: refused ({2})".format(f1, f2, got))
        elif not got or want not in got or "above 0 Hz" not in got:
            off.append("{0}..{1}: {2!r}".format(f1, f2, got))
    check("writer.sweep_refusal: silent on 140-160 MHz; names a start or "
          "stop at 0 Hz, below it, or not a number, and says 'above 0 Hz'",
          not off, "; ".join(off) if off else
          "{0} cases".format(len(cases)))

    # 8.2 — wired in FIRST. build_wire_model_multi reads the sweep with
    # emstudio.model.snapshot.freq_range_hz, which is FreeCAD-free (since
    # 2026-11-02; until then it went through emstudio.objects.analysis, which
    # imports FreeCAD, and this check stood a stand-in module in for it): a
    # bare analysis carrying the three properties it reads is all it takes.
    # The analysis and the solver are bare: a refusal anywhere later (after
    # the ports, or after lam_min = C0 / f2) would meet them first and fail
    # differently, which is also how the in-range control proves the bare
    # analysis reached the writer.
    class _Hz(object):
        def __init__(self, hz):
            self.hz = hz

        def getValueAs(self, unit):                          # noqa: N802
            assert unit == "Hz", unit
            return self.hz

    got = {}
    for label, sweep in (("0 Hz start", (0.0, 70e6, 3)),
                         ("in range", (140e6, 160e6, 3))):
        ana = types.SimpleNamespace(FrequencyStart=_Hz(sweep[0]),
                                    FrequencyStop=_Hz(sweep[1]),
                                    FrequencyPoints=sweep[2], Label="gate")
        try:
            writer.build_wire_model_multi(ana, None)
            got[label] = "RETURNED"
        except writer.SweepModelError as exc:
            got[label] = ("SweepModelError" if isinstance(
                exc, writer.WireModelError) else "not a WireModelError")
            got[label + " text"] = str(exc)
        except Exception as exc:                             # noqa: BLE001
            got[label] = type(exc).__name__
    check("build_wire_model_multi refuses a 0 Hz sweep FIRST, as a "
          "SweepModelError (a WireModelError), and an in-range sweep gets "
          "past it",
          got.get("0 Hz start") == "SweepModelError"
          and "FrequencyStart is 0 MHz" in got.get("0 Hz start text", "")
          and got.get("in range") not in ("SweepModelError", "RETURNED",
                                          None),
          "0 Hz start: {0}; in range: {1} (the bare solver, met after the "
          "refusal)".format(got.get("0 Hz start"), got.get("in range")))


def main():
    from emstudio.solvers.nec2 import parser

    print("EMStudio NEC-2 parser gate: a NaN impedance is an error, never a "
          "result")
    print("parser under test: {0}".format(parser.__file__))
    for section in (_nan_files, _bad_values, _empty_tables, _no_regression,
                    _not_rows, _line_endings, _currents, _writer_refusal):
        # A section that dies part-way is a named FAIL, never a traceback
        # with no verdict (review round: an emptied fixture crashed the gate
        # with StopIteration and printed no FAIL line). The checks it did
        # not reach are then missing from EXPECTED_CHECKS's count as well.
        try:
            section(parser)
        except Exception as exc:                             # noqa: BLE001
            check("{0} ran to its end".format(section.__name__), False,
                  "{0}: {1}".format(type(exc).__name__, exc))
    # a stable NAME (the numbers go in the detail), so a mutation record
    # can say which run failed it
    check("every check executed (EXPECTED_CHECKS)",
          len(EXECUTED) + 1 == EXPECTED_CHECKS,
          "executed {0}, expected {1}".format(len(EXECUTED) + 1,
                                              EXPECTED_CHECKS))
    if FAILURES:
        print("NEC2 PARSER NONFINITE GATE FAILED: {0}".format(FAILURES))
        return 1
    print("NEC2 PARSER NONFINITE GATE PASSED ({0}/{0} checks)".format(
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
        raise SystemExit("nec2 parser nonfinite validation failed")
    sys.exit(0)
