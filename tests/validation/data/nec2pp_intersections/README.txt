nec2++ 2.3.4's OWN verdicts on GW geometry, for nec2_connection_check part 4
=============================================================================

nec2++ (the NEC-2 engine EMStudio's one-click Windows install puts there)
refuses a deck whose wires INTERSECT -- an end on another wire's interior, a
crossing, a wire running inside another -- with "GEOMETRY DATA ERROR ...
INTERSECTS WIRE ...", where nec2c runs it. EMStudio refuses those models
before the run when the resolved engine is this measured nec2++ build (by its
executable's SHA-256, emstudio/solvers/base.py NEC2PP_MEASURED_BUILDS;
emstudio/solvers/nec2/writer.py: nec2pp_card_intersections, a line-by-line
transcription of nec2++ 2.3.4's c_geometry.cpp wire() / geometry_complete()
and nec_wire.h). These files are what that transcription is held to.

All three were measured on the Windows VM with the same binary -- EMStudio's
nec2++.exe, SHA-256
dbac0e6814871a6c8dddcd3ceddbfa71421663b1bb5b809f5a7f44d2cd3de1c4, built from
upstream tag v2.3.4 (tmolteno/necpp commit 46f7fbd; the VM's build tree is at
that commit and its c_geometry.cpp is the tag's, line endings aside) -- with
EMStudio's argv ([exe, -i, deck, -o, out], basenames) and CRLF decks.

record_2026-10-19.json  726 decks: the NEC-2 connection-check record
                        (build-logs/nec2-connection-2026-10-18/nec2pp/).
                        158 refused as intersecting, 459 ran, 92 other
                        errors, 10 crashes, 7 timeouts (20 s).
vm_2026-10-20.json      437 near-case decks, written and PREDICTED before the
                        run (build-logs/nec2pp-tjoin-preempt-2026-10-20/vm/):
                        37 hand cases, including each clearance edge from
                        both sides (+-10 %), and 400 random ones drawn across
                        the edges. 199 refused, 238 ran (10 s timeout).
review_2026-10-20.json  33 decks from the fix's review round, written and
                        PREDICTED before the run (build-logs/nec2pp-tjoin-
                        preempt-2026-10-20/review-round/): edges the first two
                        files left without a pair (the end-to-end skip's
                        radius, the FIRST midpoint's place, the pruning pad's
                        oblique corner), exact boundaries, and 12 decks found
                        by search on which a re-arrangement of the arithmetic
                        would flip the verdict ("flips" names it). 15
                        refused, 18 ran.

One line per deck: its GW cards as the deck wrote them, nec2++'s outcome
(intersects / ran / error / crash / timeout) and, for "intersects", nec2++'s
message after "NEC++ Runtime Error:", whitespace collapsed. Only the GW cards
matter to the rule (nec2++ checks before it reads anything after GE).

FROZEN: the gate pins each file's SHA-256. Re-measure rather than edit; a new
measurement is a new file, added to the gate's PP_CORPORA with its hash.
