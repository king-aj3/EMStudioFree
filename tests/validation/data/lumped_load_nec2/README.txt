Fixtures for tests/validation/lumped_load_nec2.py — REAL solver output, not
hand-written: the gate's OWN readers (loading_table, zin_rows) are checked on
BOTH engines' layouts here, whichever engine the machine running the gate has.
Measured 2026-10-18 (build-logs/nec2pp-lumped-load-2026-10-18/, decks a12 and
a14 of its probe kit), copied unchanged on 2026-10-20.

  nec2c 1.3.1   Linux (the system package)
  nec2++ 2.3.4  Windows 10, EMStudio's one-click build
                (%LOCALAPPDATA%\EMStudio\solvers\nec2\nec2++.exe, SHA256
                dbac0e6814871a6c8dddcd3ceddbfa71421663b1bb5b809f5a7f44d2cd3de1c4);
                its files keep the CRLF line endings it writes there
                (.gitattributes marks them -text, and is exported with them
                since 2026-10-21, so EMStudioFree keeps them CRLF too). The
                gate reads them in text mode and pins them
                newline-normalised, so a copy that did turn them LF would
                still pass.

Each .out file came from the deck beside it, run unchanged:

  twice.nec    -> twice_nec2c.out, twice_nec2pp.out
                  (1 m dipole; LD 0 series 10 ohm + 50 nH and LD 4 fixed
                  25 - j40 ohm on the SAME segment, tag 1 segment 11)
  ld5_ld0.nec  -> ld5_ld0_nec2c.out, ld5_ld0_nec2pp.out
                  (the same dipole; LD 5 wire conductivity 5.8e7 S/m, then
                  LD 0 series 10 ohm + 50 nH + 20 pF on segment 11)
  lpda_order.nec -> lpda_order_nec2c.out, lpda_order_nec2pp.out
                  (added 2026-10-25, fix tl-end-loads: the PRODUCT's deck —
                  the LPDA template at 130-170 MHz, its material Conductor
                  5.8e7 S/m, a series 5 ohm + 100 nH load on Element 4,
                  which is the end of two crossed lines, at 150 MHz only;
                  written by the NEC-2 writer, then run unchanged. Seven
                  LD 5 cards, the lumped LD 0, six TL cards: the NETWORK
                  DATA table that section 11 reads, and a seven-WIRE
                  loading table ending in the twice-loaded note. nec2++'s
                  file was made on the Windows VM, 2026-10-25 (session 2,
                  build-logs/tl-end-loads-2026-10-20/build/vm/
                  vm_lifecycle.txt); the deck's maker is build-logs/
                  tl-end-loads-2026-10-20/build/scripts/fixture/
                  make_order_deck.py. Dates corrected in the review
                  round, 2026-10-25: they read 10-21, the day of the
                  product change)

What the two layouts differ in (why the reader is checked on both):
  * nec2++ prints a BLANK line after the STRUCTURE IMPEDANCE LOADING banner
    and another after the two header lines; nec2c prints neither. A reader
    that took "the third line after the banner" read nec2++'s ITAG header as
    a data row (ValueError: int('ITAG')).
  * nec2c prints "NOTE, SOME OF THE ABOVE SEGMENTS HAVE BEEN LOADED TWICE -
    IMPEDANCES ADDED" on a line of its own after the rows; nec2++ appends it
    to the LAST ROW's own line, after the type word — an end-anchored type
    pattern then read that row's type as "IMPEDANCES ADDED".
  * The data columns (end column of each number) are the same.
  * The NETWORK DATA table (lpda_order) is laid out the same by both:
    three header lines, then one row per line — FROM tag and ABSOLUTE
    segment, TO tag and segment, the line's numbers, its type (CROSSED).

Regenerate only by re-running those decks. The gate pins values read from
these files AND the files themselves (READER_FIXTURES in the gate: each
file's banner must name the engine its name claims, its layout marks must
be that engine's, and its SHA-256 with CRLF read as LF is pinned) — the
values are the same on both engines, so they alone could not show that a
file is nec2++'s and not nec2c's (review, 2026-10-20). Re-pin there after a
re-run.
