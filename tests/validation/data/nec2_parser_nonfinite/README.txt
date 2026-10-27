Fixtures for tests/validation/nec2_parser_nonfinite.py — REAL solver output,
not hand-written. Measured 2026-10-18; five added 2026-10-21 (three outputs
and two decks, marked *).

  nec2c 1.3.1   Linux (the system package)
  nec2++ 2.3.4  Windows 10, EMStudio's one-click build
                (%LOCALAPPDATA%\EMStudio\solvers\nec2\nec2++.exe, SHA256
                dbac0e6814871a6c8dddcd3ceddbfa71421663b1bb5b809f5a7f44d2cd3de1c4);
                its files keep the CRLF line endings it writes there
                (.gitattributes marks them -text, and is exported with
                them; the gate's section 6 checks the bytes and that rule).

Each .out file came from the deck beside it, run unchanged:

  ld1_zero.nec           -> nan_ld1_zero_nec2c.out, nan_ld1_zero_nec2pp.out
                            (1 m dipole, parallel load R = L = C = 0: NaN)
  two_port_ld1_zero.nec  -> nan_two_port_nec2c.out, nan_two_port_nec2pp.out
                            (the same load, two fed wires: NaN on both ports)
  ld0_rlc.nec            -> good_ld0_rlc_nec2c.out, good_ld0_rlc_nec2pp.out
  two_port.nec           -> good_two_port_nec2c.out,
                            good_two_port_nec2pp.out *
                            (captured on the Windows VM on 2026-10-21; its
                            "FILL=" timing lines vary from run to run)
  f0_start.nec *         -> nan_f0_start_nec2c.out *
                            (a sweep starting at 0 Hz: NaN at 0 Hz only,
                            finite at 70 and 140 MHz)
  tag2_ld1_zero.nec *    -> nan_tag2_nec2c.out *
                            (the all-zero load on the SECOND wire, the fed
                            one: NEC prints it as segment 32, its number
                            counted over the whole model)

Regenerate only by re-running those decks; the gate pins values read from
these exact files.
