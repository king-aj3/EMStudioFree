Fixtures for tests/validation/load_power_parse.py — REAL solver output, not
hand-written. Captured 2026-10-25 (fix load-current-power).

  nec2c 1.3.1   Linux (the system package, 1.3.1-2)
  nec2++ 2.3.4  Windows 10 VM, EMStudio's one-click build
                (%LOCALAPPDATA%\EMStudio\solvers\nec2\nec2++.exe, SHA256
                dbac0e6814871a6c8dddcd3ceddbfa71421663b1bb5b809f5a7f44d2cd3de1c4,
                "nec2++ 2.3.4 [2026-08-03]"); its files keep the CRLF line
                endings it writes there (.gitattributes marks them -text,
                and is exported with them since 2026-10-21, so EMStudioFree
                keeps them CRLF too). The gate reads them in text mode and
                pins them newline-normalised, so a copy that did turn them
                LF would still pass.

Each .out file came from the deck beside it, run UNCHANGED (the VM got the
same deck bytes — their SHA-256 was checked there with certutil; record
build-logs/load-current-power-2026-10-20/build/vm/):

  whip3.nec       the PRODUCT's deck (written by the NEC-2 writer, run by
                  nec2.run): the lumped-load gate's 2.4 m whip over perfect
                  ground, three GW cards, 6.5-7.7 MHz in 13 points, a series
                  2 ohm + 20 uH base load on the feed segment (tag 1 seg 1),
                  a series 5 ohm + 39 uH coil (tag 2 seg 1 — global SEG 14)
                  and a parallel 20 kohm || 30 uH || 15 pF trap (tag 3 seg 7)
                  -> whip3_nec2c.out, whip3_nec2pp.out (multi-wire nec2++)
  whip3_cu.nec    the same, material Conductor 5.8e7 S/m (three LD 5
                  cards): the wire loss is below the print resolution
                  -> whip3_cu_nec2c.out
  cu_coil.nec     a copper whip with a LOW-loss coil (39 uH, 0.5 ohm): the
                  wire loss is 9-11 % of STRUCTURE LOSS, well above it
                  -> cu_coil_nec2c.out, cu_coil_nec2pp.out
  two_port_load.nec  two 1 m dipoles, both fed (1 V and j0.5 V), a series
                  20 ohm load on the second — INPUT POWER is the TOTAL
                  -> two_port_load_nec2c.out, two_port_load_nec2pp.out
  tl_load.nec     a dipole feeding a second one through a TL card with a
                  shunt conductance, a 20 ohm load on the second: NETWORK
                  LOSS apart from STRUCTURE LOSS -> tl_load_nec2c.out
  tl_end_load.nec the same two dipoles and line, the load (20 ohm + 50 nH)
                  ON the line's far end (tag 2 seg 11): a load on a
                  transmission-line END with PEC wires, so the run-time check
                  is two-sided there -> tl_end_load_nec2c.out (nec2c only;
                  the nec2++ line-end case is the lumped-load gate's LPDA
                  pair, data/lumped_load_nec2/lpda_order_nec2pp.out, which
                  load_power_parse reads too). ⚠ nec2c 1.3.1 ABORTS ("A
                  memory allocation request has failed", exit 252) on this
                  deck when its CM card is ~120 characters long; the 74-
                  character card here runs.
  whip_gn2.nec    the whip over a FINITE (Sommerfeld, GN 2) ground with the
                  coil -> whip_gn2_nec2c.out
  whip_1v.nec / whip_10v.nec   the whip with base load + coil, driven at
                  1 V and at 10 V -> whip_1v_nec2c.out, whip_10v_nec2c.out
  trap_q200.nec   the design review's trap: a 10.2 m dipole with a
                  parallel 1 uH || 129.2 pF trap (resonant at 14 MHz), Q 200
                  (R 17.59 kohm), swept from 13.9915 MHz in 1 kHz steps —
                  every printed label is ~36 ppm off the FR card's frequency
                  -> trap_q200_nec2c.out, trap_q200_nec2pp.out
  mix_absent.nec  every element-absent case of the stress read-out: a
                  series coil with C = 0, a LOSSLESS L || C trap (R = 0)
                  and a fixed 10 - j40 ohm -> mix_absent_nec2c.out

Added by the review round (2026-10-25), each run on BOTH engines (nec2++ on
the VM, session of 12:39, record build-logs/load-current-power-2026-10-20/
review-fixup/vm/):

  vlf_mast.nec    a 15 m mast over perfect ground at 22-26 kHz with an
                  8 ohm + 30 mH coil at the feed: RADIATED POWER is ~6e-5 of
                  INPUT. The budget's remainder must be NEC-2's own figure —
                  delivered minus the loads was 9-47 % off it here
                  -> vlf_mast_nec2c.out, vlf_mast_nec2pp.out
  cu_lossless.nec cu_coil with the coil LOSSLESS (R = 0): Conductor wires
                  and nothing for the one-sided check to compare (0 <=
                  STRUCTURE LOSS) -> cu_lossless_nec2c.out, _nec2pp.out
  label_whip3.nec whip3 whose comment cards say "analysis: 40m whip,
                  Frequency: 7.1 MHz" and "CURRENTS AND LOCATION of the
                  trap" — NEC echoes them in the output header, where an
                  unanchored reader took the first for a 14th frequency
                  block and the second for a currents table
                  -> label_whip3_nec2c.out, label_whip3_nec2pp.out
  negrad.nec      a 1.5 m whip, a 25 ohm + 560 uH coil on a one-segment
                  wire between 21-segment wires, 1 mm radius, 1.8 MHz: NEC-2's
                  OWN budget is unphysical (RADIATED POWER -1.1e-8 of INPUT
                  2.57e-7, -4.3 %; both engines). It must be REFUSED, so it
                  is pinned in load_power_parse.py's REFUSED, not FIXTURES
                  -> negrad_nec2c.out, negrad_nec2pp.out

Deck sources: whip3 / whip3_cu from the product run
(build-logs/load-current-power-2026-10-20/build/scripts/product_probe.py);
two_port_load, tl_load, whip_gn2, whip_1v, whip_10v from the design's probe
kit (build-logs/load-current-power-2026-10-20/probe/: two_port, tl,
whip_gn2, whip2, whip2_10v); trap_q200 from the design review's q200.nec;
cu_coil and mix_absent written by build/scripts/fixture/make_decks.py;
tl_end_load written by hand from tl_load (2026-10-25, Linux nec2c only);
vlf_mast, cu_lossless, label_whip3 and negrad by hand (review round,
2026-10-25; vlf_mast and negrad are the engine reviewer's probe decks).

Regenerate a file only by re-running its deck, then re-pin its SHA-256 in
load_power_parse.py's FIXTURES (or REFUSED).
