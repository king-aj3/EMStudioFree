# SPDX-License-Identifier: LGPL-2.1-or-later
"""Parse nec2c output files into a SweepResult.

Format (verified against nec2c 1.3.1 output on 2026-07-05):

    FREQUENCY : 2.5000E+02 MHz
    ...
    --------- ANTENNA INPUT PARAMETERS ---------
    TAG   SEG    VOLTAGE (VOLTS)   CURRENT (AMPS)   IMPEDANCE (OHMS)   ADMITTANCE  POWER
    No:   No:    REAL  IMAGINARY   REAL  IMAGINARY  REAL  IMAGINARY    ...
      1    11  1.0E+00 0.0E+00  2.6E-03 7.3E-03  4.3188E+01 -1.2203E+02  ...

We take the impedance (columns 7 and 8 of the data row) of the FIRST input-parameters
row after each frequency line. A data row is one that STARTS with the integer TAG
and SEG columns, and its values must be finite — see :func:`_input_row`.
"""

from __future__ import annotations

import math
import os
import re

from emstudio.post.sparams import SweepResult

# NEC-2 implementations disagree on ONE character here, and it is the only thing
# that stopped EMStudio reading nec2++ output:
#     nec2c   FREQUENCY : 3.0000E+02 MHz
#     nec2++  FREQUENCY=  3.0000E+02 MHZ
# `nec2++` has been in the nec2 backend's `executables` tuple all along, so a
# user with it installed got a solver that DETECTED fine and then died at
# "impedance row before any FREQUENCY line" — a detected-but-unusable engine.
# The separator stays mandatory ([:=], not optional): a banner line like
# "--------- FREQUENCY --------" must not match, and neither must prose.
# IGNORECASE already covers MHz/MHZ.
_FREQ_RE = re.compile(r"FREQUENCY\s*[:=]\s*([0-9.Ee+-]+)\s*MHz", re.IGNORECASE)
_FLOAT_RE = re.compile(r"[-+]?[0-9]*\.?[0-9]+(?:[Ee][-+]?[0-9]+)?")

# ⚠ WHY A ROW IS RECOGNISED BY ITS START, NOT BY "A LINE WITH >= 11 NUMBERS"
# (measured 2026-10-18, nec2c 1.3.1 AND nec2++ 2.3.4). When NEC cannot solve a
# model it prints the impedance row as NaN — nec2c "-NAN", nec2++ "NAN":
#       1    11  1.0000E+00  0.0000E+00        -NAN        -NAN   ...
# That row holds only four numbers, so the old rule skipped it and kept
# looking, and the next line with 11 numbers in the whole file is the deck's
# EN card ECHO at the very end:
#       DATA CARD No:   5 EN   0     0     0     0  0.00000E+00  ...  (nec2c)
#  *****  DATA CARD N0.   5 EN   0     0     0     0  0.00000E+00  ...  (nec2++)
# It was read as Zin = 0 + j0 — a dead short, |S11| = 0 dB — at the LAST
# frequency, while every earlier frequency was silently dropped: a 3-point
# sweep came back as one plausible point and no error. The multi-port reader
# did the same and invented a port tagged with the EN card's NUMBER. Produced
# by a parallel load with R = L = C = 0 (EMStudio refuses that one at write
# time), but any model NEC cannot solve prints the same row.
# Every real data row starts with the integer TAG and SEG columns; a heading,
# a blank line or a card echo never does. Header lines start "TAG", "No:"
# (nec2c) or "NO." (nec2++).
_ROW_RE = re.compile(r"^\s*(\d+)\s+(\d+)(\s.*)?$")
# NaN / infinity in a data row. A real data row holds nothing but numbers, so
# any of these is the solver saying it has no answer — never a value to skip
# past. Two families, both matched case-insensitively:
#  * C99 printf, as glibc and the Windows UCRT print it: NAN, -NAN, -nan,
#    -nan(ind), INF, -inf, Infinity — nec2c prints "-NAN", the shipped
#    nec2++ "NAN" (both measured, 2026-10-18).
#  * the LEGACY Microsoft C runtime (msvcrt.dll — older MinGW builds without
#    ANSI stdio, MSVC before 2015): 1.#QNAN0E+000, -1.#IND00E+000,
#    1.#SNAN0E+000, 1.#INF00E+000. Added 2026-10-21 (review round): the first
#    pattern misses all but the INF one, because a letter ("Q", "S") or no
#    "nan" at all ("IND") sits where it looks, and _FLOAT_RE then splits
#    "1.#QNAN0E+000" into "1" and "0E+000" — so the row read as a FINITE
#    Zin = 1 + j0 (-1 + j0 for #IND): the silent wrong number this rule
#    exists to stop. Not measured from a real binary: the one-click nec2++
#    prints "NAN", but 'nec2c' and 'nec2' come first in the backend's
#    executables on every OS, so a user's own older Windows build would be
#    read. The exact value count below (_ROW_VALUES) is the second guard.
_NONFINITE_RE = re.compile(
    r"(?<![A-Za-z])[-+]?(?:nan|inf(?:inity)?)(?![A-Za-z])"
    r"|[-+]?\d\.#(?:qnan|snan|ind|inf)",
    re.IGNORECASE)
#: Values after TAG and SEG: V, I, Z, Y (re, im each) and power. EXACTLY
#: this many — measured over every NEC output on disk (5,909 unique files,
#: 1,738 of them nec2++, 2026-10-21): 194,316 impedance rows hold 9 values,
#: and the only other width is the 27 NaN rows' 2. A row with MORE values
#: is not NEC's format; reading the first nine of it is how a split
#: "1.#QNAN" got through.
_ROW_VALUES = 9
#: Values after SEG and TAG in a CURRENTS AND LOCATION row: X Y Z (in
#: wavelengths), segment length, current re/im, magnitude, phase. Same
#: corpus: 22,764,000 rows hold exactly 8; the other 588 are NaN rows (4).
_CURRENT_VALUES = 8


def _nonfinite_word(text):
    """'NaN (not a number)' or 'infinite' for the first non-finite token in
    ``text``, else None. One function, so the impedance and the currents
    readers cannot disagree about what NaN looks like."""
    m = _NONFINITE_RE.search(text)
    if not m:
        return None
    # "inf" appears in every infinity spelling (INF, Infinity, 1.#INF) and in
    # no NaN spelling (NAN, -nan(ind), 1.#QNAN, 1.#SNAN, 1.#IND).
    return "infinite" if "inf" in m.group(0).lower() else "NaN (not a number)"


def _values(rest, want):
    """``want`` floats from a data row's text after its two integer columns,
    or a _BadRow reason string. Non-finite first, then the exact count."""
    word = _nonfinite_word(rest)
    if word:
        return word
    nums = _FLOAT_RE.findall(rest)
    if len(nums) < want:
        return "incomplete ({0} of the {1} values NEC prints)".format(
            len(nums), want)
    if len(nums) > want:
        return "malformed ({0} values where NEC prints {1})".format(
            len(nums), want)
    return [float(x) for x in nums]


class NecParseError(RuntimeError):
    pass


class _BadRow(ValueError):
    """A TAG/SEG data row whose values are not all finite, or not exactly as
    many as NEC prints. Internal: the caller re-raises it as a NecParseError
    saying WHERE (frequency, file line), which only the caller knows."""

    def __init__(self, tag, seg, what):
        ValueError.__init__(self, what)
        self.tag, self.seg, self.what = tag, seg, what


def _input_row(line):
    """``(tag, seg, [9 floats])`` for an ANTENNA INPUT PARAMETERS data row,
    ``None`` for any other line (headings, blanks, card echoes).

    Raises :class:`_BadRow` for a row that starts with TAG and SEG but whose
    values are NaN, infinite, incomplete or more than nine. That row IS the
    answer for its frequency; looking past it is how the EN card echo came
    to be read as an impedance (see ``_ROW_RE``)."""
    m = _ROW_RE.match(line)
    if not m:
        return None
    tag, seg = int(m.group(1)), int(m.group(2))
    vals = _values(m.group(3) or "", _ROW_VALUES)
    if isinstance(vals, str):
        raise _BadRow(tag, seg, vals)
    return tag, seg, vals


def _current_row(line):
    """``(seg, tag, [8 floats])`` for a CURRENTS AND LOCATION data row,
    ``None`` for any other line. Raises :class:`_BadRow` the way
    :func:`_input_row` does.

    ⚠ The columns run SEG then TAG here — the reverse of the impedance
    table — so the _BadRow is built with them swapped back."""
    m = _ROW_RE.match(line)
    if not m:
        return None
    seg, tag = int(m.group(1)), int(m.group(2))
    vals = _values(m.group(3) or "", _CURRENT_VALUES)
    if isinstance(vals, str):
        raise _BadRow(tag, seg, vals)
    return seg, tag, vals


def _where(freq_hz, path, lineno):
    """'at 150 MHz (case.out, line 91)' — for an error the user reads."""
    at = ("at {0:g} MHz".format(freq_hz / 1e6) if freq_hz is not None
          else "before any frequency line")
    return "{0} ({1}, line {2})".format(at, os.path.basename(str(path)), lineno)


def _bad_row_error(exc, freq_hz, path, lineno, quantity="the input impedance"):
    # Plain English, because Run Solver shows this text as it is, in the
    # "EMStudio — failed" box. It says what NEC returned, that nothing from
    # the run was used, and where to look.
    #
    # ⚠ THE SEGMENT IS NEC'S, NOT THE WIRE'S (review round, 2026-10-21). Both
    # tables print NEC's segment number counted over every wire in the
    # model, while a wire's own segments start at 1 (an EX card says "tag 2,
    # segment 11"). The old text, "wire (tag) 2, segment 32", named a
    # segment a 21-segment wire does not have: measured on nec2c, a NaN load
    # on the second of two 21-segment wires prints "2 32". The number is now
    # labelled as NEC's own and the wire is named by its tag. (Translating
    # it to the wire's own count would need the GW cards; the label is
    # exact without them.)
    #
    # ⚠ 0 Hz (same round). NEC-2 has no solution at DC: a sweep starting at
    # 0 Hz prints NaN there and finite numbers above it (measured, nec2c
    # 1.3.1 on Linux; nec2c and nec2++ on macOS). The writer refuses such a
    # sweep before NEC runs (writer.sweep_refusal), but a deck from anywhere
    # else can still reach this text, and "check its loads and wire
    # geometry" would send the user to the wrong place for it.
    if freq_hz is not None and freq_hz <= 0:
        advice = ("NEC-2 has no solution at 0 Hz (DC) or below; start the "
                  "sweep above 0 Hz.")
    else:
        advice = ("The model has no defined solution there; check its loads "
                  "and wire geometry.")
    return NecParseError(
        "NEC-2 could not solve the model {0}: {1} of wire (tag) {2}, NEC "
        "segment {3} (numbered over the whole model, not along the wire), "
        "is {4}. No results were taken from this run. {5}".format(
            _where(freq_hz, path, lineno), quantity, exc.tag, exc.seg,
            exc.what, advice))


def _empty_block_error(freq_hz, path, lineno):
    return NecParseError(
        "NEC-2 printed an input-impedance table {0} with no rows in it. No "
        "results were taken from this run; a frequency is never dropped "
        "from a sweep without saying so.".format(
            _where(freq_hz, path, lineno)))


def parse_output(path, z0=50.0):
    """Read a nec2c / nec2++ output file; return a SweepResult (Zin per
    frequency).

    Raises NecParseError — never a shorter or invented sweep — when a
    frequency's input-impedance row is NaN, infinite or incomplete, or when its
    table has no row at all. Both used to pass silently (see ``_ROW_RE``)."""
    freqs = []
    zins = []
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        lines = fh.readlines()

    current_freq = None
    in_input_params = False
    got_row_for_freq = False
    block_line = 0           # where the open table's heading was, for errors
    for lineno, line in enumerate(lines, 1):
        m = _FREQ_RE.search(line)
        if m:
            if in_input_params and not got_row_for_freq:
                raise _empty_block_error(current_freq, path, block_line)
            current_freq = float(m.group(1)) * 1e6
            in_input_params = False
            got_row_for_freq = False
            continue
        if "ANTENNA INPUT PARAMETERS" in line:
            in_input_params = True
            block_line = lineno
            continue
        if in_input_params and not got_row_for_freq:
            if not line.strip():
                # The table ENDS at its first blank line: neither engine puts
                # one between the heading and the rows (measured, nec2c 1.3.1
                # and nec2++ 2.3.4). Reading on would reach the CURRENTS
                # table, whose rows ALSO start with two integers (SEG TAG) —
                # the gate's deleted-row case did exactly that.
                raise _empty_block_error(current_freq, path, block_line)
            # data row: TAG SEG + 9 values (V_re V_im I_re I_im Z_re Z_im Y_re Y_im P)
            try:
                row = _input_row(line)
            except _BadRow as exc:
                raise _bad_row_error(exc, current_freq, path, lineno)
            if row is not None:
                if current_freq is None:
                    raise NecParseError("impedance row before any FREQUENCY line")
                vals = row[2]
                freqs.append(current_freq)
                zins.append(complex(vals[4], vals[5]))
                got_row_for_freq = True

    if in_input_params and not got_row_for_freq:
        raise _empty_block_error(current_freq, path, block_line)
    if not freqs:
        raise NecParseError("no input-impedance data found in {0}".format(path))
    return SweepResult(freqs, zins, z0=z0, meta={"backend": "nec2c"})


def parse_port_impedances(path):
    """Parse EVERY row of each ANTENNA INPUT PARAMETERS block (multi-excitation).

    A multi-EX deck prints one row per excited port, in EX-card order.
    ``parse_output`` deliberately keeps only the first row (the historic
    single-port contract and six shipped gates depend on it); an array is
    N-port, so this parser returns them all.

    KEY ROWS BY TAG, never by the printed SEG: the table's SEG column is the
    GLOBAL segment index while EX cards address tag + LOCAL segment (verified
    on nec2c 1.3.1 — tag 2 fed at local segment 14 of a 2x27-segment deck
    prints as ``2 41``).

    Returns a list with one entry per frequency:
    ``{"freq_hz", "rows": [{"tag", "seg", "v", "i", "z", "y", "power_w"}, ...]}``
    (complex v/i/z/y; rows in printed = EX-card order). ``power_w`` can be
    NEGATIVE — an element absorbing power from its neighbours is physical in a
    coupled array; callers decide whether to warn.

    Raises NecParseError for a NaN / infinite / incomplete port row, and for a
    table with no rows — the same rule as :func:`parse_output`, because this
    reader used to turn a NaN solve into ONE frequency holding ONE phantom
    port (the EN card echo, keyed by the card's number) with Z = 0.
    """
    out = []
    current = None          # the dict being filled for the current frequency
    in_block = False
    rows_started = False
    block_line = 0          # where the open table's heading was, for errors
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, 1):
            m = _FREQ_RE.search(line)
            if m:
                if in_block and not rows_started:
                    raise _empty_block_error(current["freq_hz"], path,
                                             block_line)
                current = {"freq_hz": float(m.group(1)) * 1e6, "rows": []}
                out.append(current)
                in_block = False
                rows_started = False
                continue
            if "ANTENNA INPUT PARAMETERS" in line:
                if current is None:
                    raise NecParseError(
                        "input-parameters block before any FREQUENCY line")
                in_block = True
                rows_started = False
                block_line = lineno
                continue
            if not in_block:
                continue
            if not rows_started and not line.strip():
                # a blank before any row ends an EMPTY table — see parse_output
                raise _empty_block_error(current["freq_hz"], path, block_line)
            # data row: TAG SEG + 9 values (V I Z Y each re/im, then power)
            try:
                row = _input_row(line)
            except _BadRow as exc:
                raise _bad_row_error(exc, current["freq_hz"], path, lineno)
            if row is not None:
                tag, seg, v = row
                current["rows"].append({
                    "tag": tag,
                    "seg": seg,
                    "v": complex(v[0], v[1]),
                    "i": complex(v[2], v[3]),
                    "z": complex(v[4], v[5]),
                    "y": complex(v[6], v[7]),
                    "power_w": v[8],
                })
                rows_started = True
            elif rows_started:
                # first non-data line after the data rows ends the block
                # (the POWER BUDGET section follows)
                in_block = False

    if in_block and not rows_started:
        raise _empty_block_error(current["freq_hz"], path, block_line)
    out = [entry for entry in out if entry["rows"]]
    if not out:
        raise NecParseError("no input-parameters data found in {0}".format(path))
    return out


def parse_currents(path, freq_hz):
    """Parse the CURRENTS AND LOCATION table nearest ``freq_hz``.

    nec2c format (verified 2026-07-05):
        SEG TAG   X Y Z (wavelengths)   LENGTH   REAL IMAG MAGN PHASE

    THE COORDINATES ARE IN WAVELENGTHS — NEC-2's convention for this table —
    so parsing needs a frequency to scale them back to metres, and it must be
    the frequency OF THE TABLE IT PARSED. This function used to read the FIRST
    table in the file and scale it with the CALLER'S frequency. On the
    single-frequency decks it was written for, those are the same thing. On a
    multi-frequency pattern deck (the DEFAULT path since the v0.92 pre-run
    dialog) they are not: the first table belongs to the band-start frequency,
    so a 10–100 MHz sweep of a 300 mm helix drew a "Wire currents" overlay
    scaled by lam(67.6 MHz)/lam(10 MHz) — a 44 mm miniature of a 300 mm coil —
    carrying the 10 MHz current VALUES under a best-match label. Both halves
    wrong, neither visibly an error (2026-08-07, AJ's screenshot).

    Now: every currents table is collected with the frequency header that
    precedes it (same ``_FREQ_RE`` discriminator the pattern splitter uses),
    the block NEAREST ``freq_hz`` is chosen, and its coordinates are scaled by
    THAT BLOCK'S OWN wavelength — so the geometry is exact even when the
    nearest solved frequency is not the requested one. A single-frequency file
    has one block and behaves exactly as before. The returned ``freq`` is the
    block's actual frequency, so labels downstream state what the data IS.

    Raises NecParseError when ANY currents table in the file holds a NaN,
    infinite or malformed row — even one at another frequency: NEC had no
    answer somewhere in this run, and a reader that picked around it would
    hand back a partial run as a whole one (see ``_currents_blocks``). Over
    every NEC output on disk (5,909 unique files, 2026-10-21) the reader
    before and after this rule returns the same tables on every file but
    the 10 that print NaN: on 9 of them the old one returned the EN echo as
    a one-row table, on the 10th (a sweep from 0 Hz) it left 0 Hz out.

    Returns dict: {seg, tag, pos_m (N,3), i_complex, i_mag, freq}.
    """
    import numpy as np

    blocks = _currents_blocks(path)
    if not blocks:
        raise NecParseError("no current data found in {0}".format(path))
    # A block with no frequency header (never seen from nec2c/nec2++, but the
    # format is not ours) can only be scaled by the caller's frequency.
    f_blk, rows = min(blocks,
                      key=lambda fr: abs((fr[0] or freq_hz) - freq_hz))
    return _currents_dict(f_blk or freq_hz, rows)


def parse_currents_all(path):
    """EVERY currents table in the file, one dict per solved frequency.

    The multi-frequency pattern deck carries a CURRENTS AND LOCATION table per
    FR step — the same one-run economics as the patterns — so the current
    distribution can be scrubbed across the band exactly like the balloon
    (AJ's ask, 2026-08-07). Each block is scaled by its own wavelength; the
    list comes back sorted by frequency, matching ``parse_radiation_patterns_
    all``'s ordering so the two index identically in the results dialog.

    Blocks without a frequency header cannot be scaled and are skipped —
    unlike :func:`parse_currents`, there is no caller's frequency to fall
    back on. Returns [] for a file with no currents at all. Raises
    NecParseError for a NaN / infinite / malformed row, as
    :func:`parse_currents` does — a frequency's table is never left out of
    the list because NEC had no answer there.
    """
    out = [_currents_dict(f, rows) for f, rows in _currents_blocks(path) if f]
    out.sort(key=lambda c: c["freq"])
    return out


def _currents_blocks(path):
    """[(freq_hz_or_None, rows)] for every CURRENTS AND LOCATION table.

    ⚠ THE RULE OF :func:`_input_row`, SINCE 2026-10-21 (review round). This
    reader used to take any line with >= 10 numbers inside an open table and
    close the table only at a blank line AFTER a row had been read. On a NaN
    solve every row holds four numbers and NaN, so all were skipped, the
    table never closed, and the deck's EN card echo at the end of the file
    became its one row: segment 5, tag 0 (nec2c; nec2++ "seg 0, tag 5"),
    current 0 at the origin, labelled with the LAST frequency — measured on
    all four NaN fixtures. Nothing showed it as a number: Run Solver fails
    on the impedance first. But the Antenna Isolation Matrix and the Pro
    array chain read CURRENTS first, and turned a NaN solve into "wire tag 1
    has 0 segments, need feed segment 11", a geometry-style error that
    hid the real one. A sweep that is NaN at one frequency only (one that
    starts at 0 Hz) lost that table without a word.
    Now a row is a line that STARTS with the integer SEG and TAG columns and
    holds exactly eight finite values; a NaN, infinite or malformed row
    raises NecParseError naming the frequency, the wire, the segment and the
    file line; and the first line after the rows that is not a row ends the
    table (measured: always a blank line, on every currents table on disk).
    Before the first row, the heading's own lines (DISTANCES IN WAVELENGTHS,
    a blank, the two column headers) are skipped; none starts with two
    integers. Unchanged for every file without a NaN: see parse_currents.
    """
    blocks = []
    cur_f = None
    rows = None            # the open table's rows; None = no table open
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for lineno, line in enumerate(fh, 1):
            m = _FREQ_RE.search(line)
            if m:
                # the frequency datum precedes its own tables in the output
                cur_f = float(m.group(1)) * 1e6
                rows = None
                continue
            if "CURRENTS AND LOCATION" in line:
                rows = []
                blocks.append((cur_f, rows))
                continue
            if rows is None:
                continue
            try:
                row = _current_row(line)
            except _BadRow as exc:
                raise _bad_row_error(exc, cur_f, path, lineno,
                                     quantity="the current")
            if row is not None:
                seg, tag, v = row
                x, y, z, _l, re_i, im_i, mag, _ph = v
                rows.append((seg, tag, x, y, z, re_i, im_i, mag))
            elif rows:
                rows = None          # the first non-row after the rows ends it
    # A heading with no row at all is left out, as it always was: no real
    # output has one (every table on disk holds rows), and nothing past it
    # can be read as a row any more.
    return [(f, r) for f, r in blocks if r]


#: The POWER BUDGET lines the per-load read-out uses, as nec2c 1.3.1 and
#: nec2++ 2.3.4 both print them (measured on the repo's real fixtures):
#:     INPUT POWER   =  5.2492E-03 Watts
#:     RADIATED POWER=  4.5652E-03 Watts
#:     STRUCTURE LOSS=  6.8408E-04 Watts
#:     NETWORK LOSS  =  0.0000E+00 Watts
#: Anchored to the whole line, so prose that merely mentions a label (a
#: comment card echoed in the header, say) cannot be read as a value.
_BUDGET_RE = re.compile(
    r"^\s*(INPUT POWER|RADIATED POWER|STRUCTURE LOSS|NETWORK LOSS)\s*=\s*"
    r"(\S+)\s+WATTS\s*$", re.IGNORECASE)

#: The frequency line and the currents-table banner, ANCHORED to the whole
#: line, as both engines print them (measured on the repo's fixtures):
#:     nec2c   "                                FREQUENCY : 6.5000E+00 MHz"
#:     nec2++  "                               FREQUENCY=  6.5000E+00 MHZ"
#:     nec2c   "                           -------- CURRENTS AND LOCATION --------"
#:     nec2++  "                        ----- CURRENTS AND LOCATION -----"
#: WHY NOT ``_FREQ_RE.search`` (review 2026-10-25): the deck's comment card
#: echoes the analysis Label ("CM analysis: <Label>") and NEC prints it in
#: the output's header. A Label like "40m whip, Frequency: 7.1 MHz" matched
#: the unanchored pattern as one more frequency block, and the read-out
#: refused ALL 13 frequencies of a correct run with a false reason ("NEC-2
#: printed 14 frequency blocks for an FR card of 13"); a Label containing
#: "CURRENTS AND LOCATION" raised NecParseError and dropped the read-out.
#: The echo sits after "analysis:" on its line, so an anchored pattern can
#: never take it. (Only this reader is changed here; the older readers keep
#: ``_FREQ_RE`` — see the fix's record for what the same Label does there.)
_FREQ_LINE_RE = re.compile(r"^\s*FREQUENCY\s*[:=]\s*([0-9.Ee+-]+)\s*MHZ\s*$",
                           re.IGNORECASE)
_CUR_BANNER_RE = re.compile(r"^\s*-+\s*CURRENTS AND LOCATION\s*-+\s*$")

#: The four budget values every frequency must carry before the read-out
#: may use it. INPUT POWER is the TOTAL over every excited port (measured:
#: the sum of a two-port deck's port rows to 6.5e-5; the first row alone was
#: up to 45.9 % short).
BUDGET_KEYS = ("INPUT POWER", "RADIATED POWER", "STRUCTURE LOSS",
               "NETWORK LOSS")

#: The CURRENTS AND LOCATION columns the read-out takes, by the header word
#: over each (both engines print the same two header lines, measured):
#:     SEG  TAG    COORDINATES OF SEGM CENTER     SEGM    --- CURRENT (AMPS) ---
#:     No:  No:       X         Y         Z      LENGTH     REAL   IMAGINARY   MAGN   PHASE
_CUR_HEAD = ("REAL", "IMAGINARY", "MAGN", "PHASE")


def _token_spans(line):
    """[(text, end column)] of every whitespace-separated token."""
    return [(m.group(), m.end()) for m in re.finditer(r"\S+", line)]


def parse_load_currents(path, wanted):
    """The per-frequency POWER BUDGET and the segment-centre current at each
    ``wanted`` (tag, LOCAL segment), for the per-load read-out.

    Returns one dict per FREQUENCY block, in file order::

        {"label_hz": the frequency NEC printed (5 significant figures),
         "budget": {"INPUT POWER": W, ...} (whichever of BUDGET_KEYS came),
         "i": {(tag, local seg): complex peak current (A)},
         "error": "" or why THIS frequency cannot be used}

    WHY NOT ``_currents_blocks``: that reader skips a row it cannot parse
    and carries on, which is right for a plot and wrong here — every later
    row's LOCAL segment number would shift by one and a load would be read
    off the wrong segment, silently. And it keys nothing by LOCAL segment:
    the table's SEG column is the GLOBAL index (the gate's whip prints its
    mid coil, tag 2 local 1, as SEG 14; keyed by global SEG 13 of 26 lookups
    missed, and global 14 read as tag 1 gave a sum error of 0.81 — design
    probe P3, 2026-10-20).

    A frequency is refused (``error`` set, never a partial value) when its
    table holds a NaN / infinite or incomplete row, a row whose numbers do
    not sit under the header's columns (checked by column POSITION — a
    shifted layout must not read IMAGINARY as REAL), a SEG out of sequence
    (a dropped row), a MAGN that disagrees with REAL and IMAGINARY (a
    misread column), two tables, or no table. Per FREQUENCY, so one bad
    block does not hide a sweep's other answers. Raises NecParseError only
    when the file has no FREQUENCY block at all, or a table before one.
    """
    wanted = set(wanted)
    blocks = []
    cur = None
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    n = len(lines)
    k = 0

    def fail(why):
        # The FIRST reason a block is unusable is the one reported.
        if cur is not None and not cur["error"]:
            cur["error"] = why

    while k < n:
        line = lines[k]
        m = _FREQ_LINE_RE.match(line)
        if m:
            cur = {"label_hz": float(m.group(1)) * 1e6, "budget": {},
                   "i": {}, "error": "", "_tables": 0}
            blocks.append(cur)
            k += 1
            continue
        b = _BUDGET_RE.match(line)
        if b and cur is not None:
            try:
                val = float(b.group(2))
            except ValueError:
                val = float("nan")
            if not (val == val and abs(val) != float("inf")):
                fail("NEC-2's {0} is not a number ({1!r})".format(
                    b.group(1).upper(), b.group(2)))
            cur["budget"][b.group(1).upper()] = val
            k += 1
            continue
        if not _CUR_BANNER_RE.match(line):
            k += 1
            continue
        if cur is None:
            raise NecParseError(
                "a currents table before any FREQUENCY line ({0}, line {1})"
                .format(os.path.basename(str(path)), k + 1))
        cur["_tables"] += 1
        if cur["_tables"] > 1:
            fail("two currents tables at one frequency")
        k = _read_load_table(lines, k + 1, cur, wanted, fail)

    if not blocks:
        raise NecParseError("no FREQUENCY block in {0}".format(path))
    for blk in blocks:
        if blk.pop("_tables") == 0:
            if not blk["error"]:
                blk["error"] = "no CURRENTS AND LOCATION table"
    return blocks


def _read_load_table(lines, k, cur, wanted, fail):
    """Read one CURRENTS AND LOCATION table from line index ``k`` (just
    after its banner) into ``cur``; return the index after the table."""
    n = len(lines)
    # The two header lines, within a few lines of the banner (nec2c: blank
    # after "DISTANCES IN WAVELENGTHS"; nec2++ the same, with a trailing
    # space — measured). Found by their CONTENT, never by a line count.
    head1 = head2 = None
    j = k
    while j < min(k + 8, n):
        toks = lines[j].split()
        if toks[:2] == ["SEG", "TAG"]:
            head1 = j
        elif head1 is not None and all(w in toks for w in _CUR_HEAD):
            head2 = j
            break
        j += 1
    if head1 is None or head2 is None:
        fail("a currents table without its column header")
        return k
    h1 = dict(_token_spans(lines[head1])[:2])        # {"SEG": end, "TAG": end}
    h2 = {w: e for w, e in _token_spans(lines[head2]) if w in _CUR_HEAD}
    ends = [h2[w] for w in _CUR_HEAD]
    per_tag = {}
    rows = 0
    j = head2 + 1
    while j < n:
        line = lines[j]
        if not line.strip():
            if rows:
                break                                 # the table's end
            j += 1                                    # a blank before row 1
            continue
        spans = _token_spans(line)
        try:
            seg, tag = int(spans[0][0]), int(spans[1][0])
        except (ValueError, IndexError):
            if not rows:
                fail("{0!r} where the currents table's first row should be"
                     .format(line.strip()[:60]))
            break
        rows += 1
        j += 1
        if cur["error"]:
            continue                   # already refused: just find the end
        # The word comes from _nonfinite_word, the ONE namer the other
        # readers share (v1.15.0 integration, 2026-10-25). This reader was
        # written against the older _NONFINITE_RE and named the word itself
        # (`== "nan"` on the match): once the regex also matched the legacy
        # Microsoft spellings, 1.#QNAN, 1.#SNAN and -1.#IND were refused as
        # "infinite" (measured on a real fixture, build-logs/
        # integration-2026-10-25/). The refusal itself was always right.
        word = _nonfinite_word(line)
        if word:
            fail("the current on wire (tag) {0}, segment {1} is {2}".format(
                tag, seg, word))
            continue
        if len(spans) != 10:
            fail("the currents row for SEG {0} has {1} values, not 10".format(
                seg, len(spans)))
            continue
        # Column POSITIONS against the header: SEG and TAG are right-aligned
        # under their header words; each current number's end is nearest
        # its own header word's end (REAL +3, IMAGINARY 0, MAGN +4, PHASE 0
        # on both engines, measured) — a layout shifted by a column moves a
        # number under its neighbour's word and is refused here.
        if (abs(spans[0][1] - h1.get("SEG", -99)) > 1
                or abs(spans[1][1] - h1.get("TAG", -99)) > 1
                or [min(range(4), key=lambda q: abs(ends[q] - e))
                    for _t, e in spans[6:10]] != [0, 1, 2, 3]):
            fail("the currents row for SEG {0} does not line up with the "
                 "table's column header".format(seg))
            continue
        if seg != rows:
            # SEG is the GLOBAL index, 1, 2, 3... in table order: a gap is a
            # row that is not there, and every local count after it is off.
            fail("currents rows out of sequence (row {0} says SEG {1})"
                 .format(rows, seg))
            continue
        per_tag[tag] = per_tag.get(tag, 0) + 1
        key = (tag, per_tag[tag])
        if key not in wanted:
            continue
        try:
            re_i, im_i, mag = (float(spans[q][0]) for q in (6, 7, 8))
        except ValueError:
            fail("a currents value on wire {0} segment {1} is not a number"
                 .format(tag, per_tag[tag]))
            continue
        # MAGN is printed beside REAL and IMAGINARY, each to 5 significant
        # figures (rounding <= 5e-5 relative each): if they disagree by more
        # than 2e-4, the numbers were not read from the columns they claim.
        if abs(math.hypot(re_i, im_i) - mag) > 2e-4 * mag + 1e-300:
            fail("on wire {0} segment {1} the printed MAGN {2:g} is not "
                 "|REAL + j IMAGINARY| ({3:g})".format(
                     tag, per_tag[tag], mag, math.hypot(re_i, im_i)))
            continue
        cur["i"][key] = complex(re_i, im_i)
    if rows == 0:
        fail("a currents table with no rows")
    return j


def _currents_dict(freq_hz, rows):
    """One parsed currents table, wavelength-relative rows -> metres."""
    import numpy as np

    lam = 299792458.0 / freq_hz
    arr = np.asarray(rows, dtype=float)
    return {
        "seg": arr[:, 0].astype(int),
        "tag": arr[:, 1].astype(int),
        "pos_m": arr[:, 2:5] * lam,
        "i_complex": arr[:, 5] + 1j * arr[:, 6],
        "i_mag": arr[:, 7],
        "freq": freq_hz,
    }



def _pattern_blocks(path):
    """Every RADIATION PATTERNS block in the file, with its frequency label.

    Returns ``[(freq_hz_or_None, [raw data-row lines]), ...]`` in file order.
    ONE walker feeds all three pattern parsers so they cannot disagree about
    where a block begins or ends — the disagreement is exactly how the
    2026-08-29 audit's finding 26 happened (three hand-rolled loops, three
    different terminator bugs).

    ⚠ Block-end discipline, measured on real nec2c 1.3.1 output 2026-08-30
    (/tmp fixture regenerated from a live run, 3-frequency dipole sweep):
    * a BLANK line separates the banner from the column header, so "blank
      ends the block" must not arm until a data row has been seen — the old
      per-function loops armed on file-global state and returned the FIRST
      block of a swept file under whatever label the caller asked for;
    * the ``DATA CARD No:  4 EN`` trailer follows the LAST data row with NO
      blank line in between, so a terminator must also break on a line whose
      first token is not a number — counting rows or waiting for a blank
      injects a spurious theta = <card number> row (a measured 39.4 dB peak
      error in the reverted first fix attempt).
    A line is a DATA ROW iff its first token parses as float, it yields >= 5
    floats, and theta/phi land in their windows. After the first data row of
    a block, the first non-data line CLOSES that block; before it, non-data
    lines (the blank + the column headers) are simply skipped.
    """
    blocks = []
    cur_f = None
    rows = None          # None = not in a block; [] = in block, pre-data
    armed = False        # True once the current block has >= 1 data row
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = _FREQ_RE.search(line)
            if m:
                cur_f = float(m.group(1)) * 1e6
                rows = None
                armed = False
                continue
            if "RADIATION PATTERNS" in line:
                rows = []
                blocks.append((cur_f, rows))
                armed = False
                continue
            if rows is None:
                continue
            toks = line.split()
            is_data = False
            if toks:
                try:
                    float(toks[0])
                except ValueError:
                    is_data = False      # banners, headers, "DATA CARD No:"
                else:
                    nums = _FLOAT_RE.findall(line)
                    if len(nums) >= 5:
                        try:
                            th, ph = float(nums[0]), float(nums[1])
                        except ValueError:
                            th = ph = None
                        if th is not None and -0.01 <= th <= 180.01 \
                                and -360.0 <= ph <= 360.0:
                            is_data = True
            if is_data:
                rows.append(line)
                armed = True
            elif armed:
                rows = None              # block closed by first non-data line
                armed = False
    return blocks


def _nearest_block(blocks, freq_hz):
    """The block whose frequency label is nearest ``freq_hz``.

    Labelled blocks win over unlabelled ones; with no labels at all the first
    block is returned (a single-block file with no FREQUENCY header — nec2++
    variants). Returns ``(freq_label_or_None, rows)``.
    """
    labelled = [b for b in blocks if b[0] is not None]
    if labelled:
        return min(labelled, key=lambda b: abs(b[0] - float(freq_hz)))
    return blocks[0]


def parse_radiation_complex(path, freq_hz):
    """The COMPLEX-field pattern block nearest ``freq_hz`` —
    E(theta) and E(phi) magnitude+phase, which :func:`parse_radiation_patterns`
    discards (it keeps total gain only).

    A DF manifold needs amplitude AND phase per element, so this is the parse
    the §7 S6 correlative-interferometer path uses. nec2c column order
    (verified 2026-07-27): THETA PHI | VERTC HORIZ TOTAL | AXIAL TILT SENSE |
    E(THETA) mag phase | E(PHI) mag phase. The SENSE column is a word
    (LINEAR/RIGHT/LEFT) — absent on null rows, so field offsets are taken from
    the END of the numeric list, never the start.

    ⚠ CORRECTED 2026-08-30 (audit finding 26): like
    :func:`parse_radiation_patterns` this used to return the FIRST block of a
    swept file while echoing the caller's ``freq_hz`` into the result. Block
    selection now goes through :func:`_pattern_blocks` / :func:`_nearest_block`.
    Rows with fewer than 11 numbers (no complex fields) are skipped, as before.

    Returns ``{"freq_hz", "theta", "phi", "e_theta", "e_phi"}`` with the two
    field arrays complex, shaped (n_theta, n_phi).
    """
    import numpy as np

    blocks = [(f, r) for f, r in _pattern_blocks(path) if r]
    if not blocks:
        raise NecParseError(
            "no complex radiation-pattern data found in {0}".format(path))
    _f_label, lines = _nearest_block(blocks, freq_hz)

    rows = []
    for line in lines:
        nums = _FLOAT_RE.findall(line)
        if len(nums) < 11:
            continue                     # a row without the four field numbers
        th, ph = float(nums[0]), float(nums[1])
        et_mag, et_ph, ep_mag, ep_ph = (float(x) for x in nums[-4:])
        rows.append((th, ph, et_mag, et_ph, ep_mag, ep_ph))
    if not rows:
        raise NecParseError(
            "no complex radiation-pattern data found in {0}".format(path))
    thetas = sorted(set(r[0] for r in rows))
    phis = sorted(set(r[1] for r in rows))
    t_idx = {v: i for i, v in enumerate(thetas)}
    p_idx = {v: i for i, v in enumerate(phis)}
    e_th = np.zeros((len(thetas), len(phis)), dtype=complex)
    e_ph = np.zeros((len(thetas), len(phis)), dtype=complex)
    for th, ph, etm, etp, epm, epp in rows:
        i, j = t_idx[th], p_idx[ph]
        e_th[i, j] = etm * np.exp(1j * np.radians(etp))
        e_ph[i, j] = epm * np.exp(1j * np.radians(epp))
    return {"freq_hz": float(freq_hz), "theta": np.asarray(thetas, dtype=float),
            "phi": np.asarray(phis, dtype=float), "e_theta": e_th,
            "e_phi": e_ph}

def _attach_polarization(ff, rows):
    """Give ``ff`` the complex E(theta) / E(phi) its own block printed.

    The RP block prints both field components (magnitude and phase) at the end
    of every row; the pattern parsers kept the TOTAL gain column only, so a
    turnstile and a dipole drew the same plot.

    ⛳ ONE scale for the whole pattern, taken where the pattern is strong (the
    median of gain / |E|^2 over directions within 20 dB of the peak). The
    printed fields are volts per metre at the engine's reference distance for
    the drive it was given; the gain column is already normalised. A
    per-direction scale would make "the components reproduce the gain" true
    by construction, and hide a block whose field columns were misread.

    ⚠ Attaches NOTHING unless every row that has a real gain also has its four
    field numbers. A null row prints no fields (and -999.99 dB): that is a
    zero. A row WITH gain and WITHOUT fields is a format this parser does not
    know, and half a pattern is worse than none.

    Phasors are e^{+jwt} in NEC-2, the convention FarFieldResult states; the
    hand is pinned against a live turnstile by
    tests/validation/polarization_nec2.py.
    """
    import numpy as np

    # ``rows`` are the callers' already-split number lists: a second regex
    # pass over a 201-frequency sweep cost as much as the parse itself
    # (review, 2026-12-27), and the Element Designer, the array chain and
    # direction finding all come through here without ever opening the tab.
    t_idx = {v: i for i, v in enumerate(ff.theta)}
    p_idx = {v: i for i, v in enumerate(ff.phi)}
    ii, jj, vals = [], [], []
    for nums in rows:
        if len(nums) < 11:
            if float(nums[4]) > -900.0:
                return False             # gain without fields: unknown format
            continue                     # a null row: no field, by definition
        ii.append(t_idx[float(nums[0])])
        jj.append(p_idx[float(nums[1])])
        vals.append(nums[-4:])
    if not vals:
        return False
    try:
        v = np.asarray(vals, dtype=float)
    except ValueError:
        return False                     # a field column that is not a number
    e_th = np.zeros((ff.theta.size, ff.phi.size), dtype=complex)
    e_ph = np.zeros((ff.theta.size, ff.phi.size), dtype=complex)
    e_th[ii, jj] = v[:, 0] * np.exp(1j * np.radians(v[:, 1]))
    e_ph[ii, jj] = v[:, 2] * np.exp(1j * np.radians(v[:, 3]))
    if not (np.all(np.isfinite(e_th)) and np.all(np.isfinite(e_ph))):
        return False
    power = np.abs(e_th) ** 2 + np.abs(e_ph) ** 2
    strong = (ff.gain > ff.gain.max() - 20.0) & (power > 0.0)
    if not strong.any():
        return False
    scale = float(np.median(10.0 ** (ff.gain[strong] / 10.0) / power[strong]))
    if not (scale > 0.0 and np.isfinite(scale)):
        return False
    ff.set_polarization(e_th * np.sqrt(scale), e_ph * np.sqrt(scale))
    return True


def parse_radiation_patterns_all(path):
    """EVERY radiation-pattern block in the file, one FarFieldResult each.

    A single NEC2 run with a multi-frequency ``FR`` card and an ``RP`` card
    emits one pattern PER FREQUENCY — measured 2026-08-06: 201 sweep points
    produced 201 pattern blocks in 7.18 s, one process. So per-frequency
    patterns cost one run, not N runs.

    Built on the same :func:`_pattern_blocks` walker as the single-block
    parsers since 2026-08-30, so all three agree about where a block begins
    and ends (they did not, and the disagreement was audit finding 26).
    ⚠ Known limit, stated rather than hidden: blocks are labelled by nec2c's
    PRINTED frequency (5 significant figures). Two sweep points closer than
    that print identically and merge under one label — do not drive a
    sub-100-kHz-at-GHz sweep through this path.

    Returns a list of ``FarFieldResult`` ordered by frequency (empty if the
    file holds no pattern blocks — an ``RP``-less deck is not an error here).
    """
    from emstudio.post.farfield import FarFieldResult

    import numpy as np

    out = []
    for freq_hz, lines in _pattern_blocks(path):
        if not lines:
            continue
        samples = []
        rows = []
        for line in lines:
            nums = _FLOAT_RE.findall(line)
            rows.append(nums)
            th, ph, _v, _h, tot = (float(n) for n in nums[:5])
            samples.append((th, ph, tot))
        thetas = sorted(set(s[0] for s in samples))
        phis = sorted(set(s[1] for s in samples))
        gain = np.full((len(thetas), len(phis)), -999.99)
        t_idx = {v: i for i, v in enumerate(thetas)}
        p_idx = {v: i for i, v in enumerate(phis)}
        for th, ph, tot in samples:
            gain[t_idx[th], p_idx[ph]] = tot
        ff = FarFieldResult(freq_hz or 0.0, thetas, phis, gain,
                            meta={"backend": "nec2c"})
        _attach_polarization(ff, rows)
        out.append(ff)
    out.sort(key=lambda f: f.freq)
    return out

def parse_radiation_patterns(path, freq_hz):
    """The pattern block NEAREST ``freq_hz`` as a FarFieldResult.

    nec2c row format (verified 2026-07-05, nec2c 1.3.1):
        THETA  PHI  VERTC(dB)  HORIZ(dB)  TOTAL(dB)  ...
    Nulls print as -999.99; FarFieldResult clips them to its gain floor.

    ⚠ CORRECTED 2026-08-30 (audit finding 26). On a multi-frequency file the
    old loop returned the FIRST block — nec2c's blank line between banner and
    column header killed its collector from block 2 on — while labelling the
    result with the caller's ``freq_hz``: measured on a real 3-block sweep,
    asking for 300 MHz returned the 280 MHz pattern under a confident
    "300 MHz" label. (The module's own docstrings mis-described the failure
    as a last-block merge, and the gate asserted THAT story — a check on the
    wrong claim.) It now selects the block whose FREQUENCY header is nearest
    the request, via the shared :func:`_pattern_blocks` walker.
    """
    from emstudio.post.farfield import FarFieldResult

    blocks = _pattern_blocks(path)
    if not blocks or not any(rows for _f, rows in blocks):
        raise NecParseError("no radiation-pattern data found in {0}".format(path))
    _f_label, lines = _nearest_block(
        [(f, r) for f, r in blocks if r], freq_hz)

    samples = []  # (theta, phi, total_gain_db)
    rows = []
    for line in lines:
        nums = _FLOAT_RE.findall(line)
        rows.append(nums)
        th, ph, _v, _h, tot = (float(n) for n in nums[:5])
        samples.append((th, ph, tot))

    import numpy as np

    thetas = sorted(set(s[0] for s in samples))
    phis = sorted(set(s[1] for s in samples))
    gain = np.full((len(thetas), len(phis)), -999.99)
    t_idx = {v: i for i, v in enumerate(thetas)}
    p_idx = {v: i for i, v in enumerate(phis)}
    for th, ph, tot in samples:
        gain[t_idx[th], p_idx[ph]] = tot
    ff = FarFieldResult(freq_hz, thetas, phis, gain, meta={"backend": "nec2c"})
    _attach_polarization(ff, rows)
    return ff
