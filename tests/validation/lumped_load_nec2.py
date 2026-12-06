# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: a lumped load at a point on a wire (NEC-2 LD 0 / 1 / 4).

WHY IT EXISTS. ``EMStudio::LumpedLoad`` (emstudio/objects/load.py) puts a
series R-L-C, parallel R-L-C or fixed R + jX load on the centre segment of one
wire edge — a loading coil, a trap, a resistor, a ferrite choke on a coax
shield drawn as a wire down a mast (the FreeCAD-forum J-pole question that
asked for it, 2026-10-18). Every number below is checked against something
OUTSIDE EMStudio's writer: circuit theory computed here, nec2c decks written
BY HAND here, and nec2c's own printout of what it loaded.

THE ANCHORS, and what each one pins:

1. **Series identity at the feed (dipole, free space).** A load on the fed edge
   sits in series with the source, so Zin(loaded) - Zin(bare) = Z_load(f)
   EXACTLY, at every swept frequency, for all three types. Z_load is the
   circuit formula evaluated in this file (not load.circuit_impedance), so the
   check pins the type code, the units (H and F, not uH and pF) and the
   zero-means-absent rules end to end. Measured residual on nec2c 1.3.1:
   relative 2e-6 .. 5e-5, i.e. nec2c's five printed figures.
2. **Base loading on a grounded whip, drawn either way up.** The same identity
   where the feed is the BASE segment, not the centre — a load on the fed edge
   must follow the feed; on a whip drawn tip-down the base is the LAST
   segment, and the load card's (tag, seg) must equal the EX card's.
3. **Compensation identity off the feed (exact, network theory).** A coil at
   mid-height of a 2.4 m whip over perfect ground at 7.1 MHz. Two BARE decks
   written here — 1 V at the base, then 1 V at the segment this file locates at
   z = 1.2 m from the GW cards — give the two-port admittances, and the loaded
   input impedance follows with no LD card anywhere:
       1/Zin = Y11 - Y12*Y21*Z_L / (1 + Y22*Z_L).
   Measured residual 0.003 - 0.09 ohm (error/tolerance <= 0.24); the same load
   ONE segment off moves it by >= 8.6 ohm, so a wrong tag or segment cannot
   pass. Then TWO loads at once (base + coil): Zin(both) - Zin(coil) = Z_base,
   and nec2c's loading table holds both — a writer that kept only the first
   load passed every single-load check (review, 2026-10-18).
4. **Resonance against an independent hand-written deck.** The coil that
   resonates the whip at 7.1 MHz is found by bisection on a deck written here
   with its OWN geometry (one wire, 49 equal segments, LD on segment 25). Typed
   into the EMStudio model, that coil must resonate it within 1 % of 7.1 MHz
   (measured +0.36 %: the two segmentations differ). The check can tell
   placement apart, and proves it on itself: the same coil at the BASE lands
   -26 % (5.25 MHz, checked below); one segment low -2.6 %, one segment high
   +4.2 % (measured by hand decks while building this gate).
   ⚠ The Hall (QST, 1974) centre-loading formula was the first choice of
   anchor, but its primary text could not be verified from an open source, so
   it is NOT used; the brief allowed the hand-deck route instead.
5. **Joule loss.** With R in the coil, nec2c's STRUCTURE LOSS must equal
   0.5*|I|^2*R at the segment THIS file locates (peak-amplitude convention) —
   R landed where the current is.
6. **nec2c's own loading table read back** — tag, from, thru, values and type.
   ⚠ nec2c SILENTLY IGNORES a segment past the wire's end (exit 0, no load);
   this check is the one that would see it.
7. **Placement is re-derived on every write**: a re-segmented straight edge
   keeps the load on its midpoint (the CARD read here, against this file's own
   location); a curved edge puts it on the chord nearest the midpoint and the
   note says how far off; a whole single-edge object is accepted as Edge1; the
   far-field deck carries the same (non-empty) card; values reach the card to
   9 significant figures; a load changes the deck by exactly its LD line; with
   no load (before one is added, and after it is removed) the deck is byte for
   byte what the v1.14.0 writer wrote — frozen in this file.
8. **Conductor + load on one segment**: the identity holds, and nec2c's own
   table shows the WIRE row and the lumped row with "LOADED TWICE -
   IMPEDANCES ADDED". (The identity alone cannot tell added from replaced:
   one segment's conductor loss is ~0.005 ohm, under its tolerance.)
9. **The results note** (what the manual tells users to check the placement
   by) is parsed and compared with this file's own segment, position and
   circuit Z at mid-band; the Fixed-on-a-sweep caveat and the unit-slip note
   (a "1 Omega" assigned in a script is 1e-6 ohm to FreeCAD; the property
   editor refuses the symbol) are checked to appear.
9b. **The unit-slip note is judged FIELD by field** (2026-10-20), on a copy
   of the shipped 100 kHz mast: the tutorial's coil loss assigned as
   "2.85 Ω" (FreeCAD's reading, 2.85e-06 ohm, read back off the card) beside
   a real 0.9073 mH coil gets ONE note naming the load and Resistance — the
   whole-load rule it replaced said nothing there — and the product run
   carries it; with two loads the note names the slipped one; typed right
   (an R-L coil, a series L-C resonant AT mid-band, which the old rule told
   to check its units, a parallel choke, a Fixed load, a measured Fixed
   termination with a small POSITIVE X) there is no unit note; a slipped C,
   C given with the Greek mu, L, X, Fixed R, parallel-branch R, L and C and
   lone parallel C each get one note naming the field, with the element's
   own reactance at mid-band computed here; a load with TWO slipped fields
   gets two notes, in field order, quoting the given number at nine
   figures; the three thresholds (1 mohm in series, R, C and X of either
   sign; 0.1 ohm for a series L; 1 ohm for a parallel branch beside
   another) are pinned at 0.9x / 1.1x for every formula and role, a lone
   parallel branch's R, L and C included, with a 24 kHz loading coil
   slipped to nH; the internal units the note quotes, and the unit string
   it says the editor shows them in, are read back from FreeCAD itself;
   and the unit systems behind the manual's property-editor advice are
   pinned (Standard/MKS show nH/pF/Ohm for an empty field, every other one
   FreeCAD's internal unit).
10. **Refusals**, each matched on its message AND its type (a LoadModelError,
   which keeps Run Solver's preflight away from the solid repair) so a
   different error cannot pass for it: a vertex, a multi-edge object, two
   references, two loads on one edge, all-zero series and parallel (the
   parallel one returns NO impedance from nec2c, exit 0), negative R/L/C, stale
   fields on the other type, a 0 + j0 Fixed load, an edge with no material
   (named by its Label) — and openEMS (which models loads across a GAP
   since v1.15.0, and has no bare-wire metal for a load on a NEC-2 wire
   edge), Palace and the multi-port co-site / array builder, which would
   otherwise solve the structure WITHOUT the load, looking complete.
   (openEMS's own loads: lumped_load_openems. A transmission-line-end edge
   was refused here too until 2026-10-21; it is anchor 11 now.)
11. **A load on a transmission-line END** (2026-10-21; refused until then,
   "not yet measured", which refused every element-centre load on an LPDA —
   every LPDA element is a line end). NEC-2 puts it in series with the WIRE,
   the line(s) connecting across the segment's gap — measured on nec2c 1.3.1
   and nec2++ 2.3.4 with the same decks (build-logs/tl-end-loads-2026-10-20/
   build/). On the FED segment (source, line and load on one segment: an
   LPDA's fed element) the source drives the line and the loaded wire in
   parallel, and the load is NOT in series with the source (the owner's
   ruling, 2026-10-20: allowed, solved by NEC-2's rule, and said so in the
   run notes). Where two lines meet (a middle LPDA element) they are in
   PARALLEL across the gap: no note may say "in series with the line".
   * **11a, the INDEPENDENT anchor** (circuit theory, no matrix): two
     orthogonal dipoles (they do not couple — a reference self-check
     measures it) joined by one ideal line. The prediction is the dipoles'
     own Zin, from one-dipole decks written here, and the textbook lossless
     line from the TransmissionLine OBJECT's Z0 and LineLength: far end
     Z1 || Zt(Z2 + Z_L), fed end (Z1 + Z_L) || Zt(Z2), for a series R-L, a
     series C and a fixed R + jX; the line alone (calibration) too. The rules
     a writer could wrongly follow — the load across the line, ignored, in
     series with the source, in the line's branch — must miss by more than
     LINE_RULE_MISS tolerances at EVERY frequency (measured: 45 or more).
     Since the review round (2026-10-25): the creation warning's OWN recipe
     for a termination ACROSS the line — the one Y1/Y2 property it names,
     set to 1/50 S — solved through the product at each dipole against the
     same textbook circuit (Z1 || Zt(Z2 || R) at D2, Z1 || R || Zt(Z2) at
     D1), the same R at the other dipole missing by LINE_RULE_MISS (no gate
     had solved a non-zero Y1/Y2 before, so a TL card writing them swapped
     passed); and a run with both dipoles excited, whose fed note and
     warning must call adding a series part's impedance to Zin only an
     approximation, never "exact".
   * **11b, the PRODUCT path**: the LPDA template (7 elements, 6 crossed
     lines). Its Zin is predicted by N-port theory from 7 bare decks written
     here, with the lines' Y-parameters from the TransmissionLine OBJECTS
     (Z0, Crossed, LineLength or the distance between the element midpoints
     this file reads off FreeCAD's edges, Y1/Y2) — never from the TL cards:
     the no-load calibration; the middle element where two lines meet; the
     rear element (a coil, and a 50 ohm resistor — the likeliest mistake for
     a termination); the fed element (a 10 pF series part, and 25 - j40).
     The wrong rules must miss there too (measured: 24 or more). The LD card
     sits on THIS file's element centre, which the TL cards also name (Zin
     alone resolves one segment off by only 3-8 tolerances near an element
     centre), and the deck is the no-load deck plus that card. A 50 ohm
     termination set as the rear line's own Y at Element 1 (0.02 S) matches
     N-port theory through the line's Y AND as a shunt across Element 1's
     port, and misses the same Y at the line's other element (beside it, the
     gap to the 50 ohm LOAD there: 16 to 73 ohm). The run notes name EXACTLY
     the line(s) and the Y1/Y2 of this file's end of each (the review round
     found them checked as a superset), "in parallel" if and only if two
     lines meet, with the resistor-only caveat; through Run (runner.run) the
     fed element's Zin is the wire rule and its note says the load is NOT in
     series with the source, with the remedy (delete the load FIRST, for
     both routes; "exact" only with one port excited). The far-field deck
     carries the same LD and TL cards. The creation warning (Analysis >
     Lumped Load) is checked here as a function — exact sets, and on the fed
     element the VERDICT 'NOT in series with the source' (a CONDITION naming
     a base-fed exception until 2026-10-25, when line ends began to follow
     the feed) — and in gui_smoke through the command. A line on an edge no material covers reaches Run
     Solver's preflight the same with a load as without (the build passes,
     the deck write refuses it by name). And the CARD ORDER: a
     Conductor LPDA's 7 LD 5 cards, the lumped card and the 6 TL cards are
     one block each, and the engine's own loading and NETWORK DATA tables
     show every group — beside a hand-reordered deck proving this engine
     really drops a group a TL card splits (the trap the order avoids).
   * **11c**: a CURVED line end clear of the ground (the load and the line
     on one chord's centre segment, the chord at the arc's midpoint; the
     engine's tables agree), and a grounded whip fed at its BASE with a
     line on its fed edge
     (2026-10-25: the owner's ruling, "Move it now"). A line end on a FED
     edge connects on the FEED segment, the one the EX card names — until
     then it took the edge's centre segment, mid-height, and this section
     pinned that. Against an INDEPENDENT anchor with no matrix, as 11a: the
     whip joined by an ideal line to a horizontal dipole that does not
     couple to it (a reference self-check measures that), the prediction
     from the two elements' own Zin and the textbook line from the
     TransmissionLine OBJECT: Zin = (Z_W + Z_L) || Zt(Z_D), no load and
     three loads on the base — the base load NOT in series with the source.
     The wrong rules must miss by LINE_RULE_MISS: the line at MID-HEIGHT
     (the old writer's card, run by the engine), the line ignored, the load
     in series with the source, the load ignored. Then the placement on the
     cards (EX, TL and LD on the segment on the ground this file locates;
     the far-field deck the same; drawn tip-down, the LAST segment; two
     base-fed whips both excited, both EX segments), the run notes and the
     creation warning (now a verdict, with no base-fed exception), an
     UN-EXCITED port on a line end's edge changing nothing (on a vertical
     standing on the ground the deck is the deck with no port, in either
     order of the line's references, and ticking Excited moves nothing;
     over the ground on an edge not standing on it, and in free space, the
     same), and a line end on an edge fed at its CENTRE where it was: the
     reader fixture's LPDA deck, written now, byte for byte. And (the
     owner's second ruling, 2026-10-25) a line end on an edge STANDING ON
     THE GROUND with NO excited port — the PASSIVE vertical of a phased
     pair, driven only through the line — connects at its BASE (NEC-2's own
     grounding test, 1/1000 of a segment); a load on that edge shares the
     base with it. The same independent anchor with the roles swapped: the
     dipole driven, the whip with no port, Zin = Z_D || Zt(Z_W + Z_L), no
     load and three base loads, a self-check that the dipole's Zin is its
     own with the whip beside it; the wrong rules (the line at mid-height,
     the line ignored, the load at mid-height with the line at the base,
     the line and the load at mid-height, the load ignored, the load across
     the line) each miss by LINE_RULE_MISS. Then the cards (drawn tip-down,
     over a Finite ground, the 500 mm pair with no port on its second
     whip), the run notes and the warning, NEC-2's grounding band (a 40 m
     vertical's base 2 mm up, inside NEC-2's 3.6 mm: the base, with no
     port, an idle one or an excited one; 5 mm up, outside NEC-2's band,
     the centre), and a curve standing on the ground (the line and a load
     at its foot; an arch with two feet refused by name). And (AJ's ruling
     of 2026-10-26, "Feed it at its foot") a curve standing on the ground
     is FED at its foot: ticking Excited on the gate's quarter arc (which
     holds a line and a load) adds one EX card on the foot and moves no
     line end; the arc alone, excited, is this file's hand deck (chords
     from the arc's equation, 1 V on the foot chord's first segment) card
     for card, with the same Zin, and fed mid-curve (the old rule) it
     misses by more than LINE_RULE_MISS; in free space and lifted clear of
     the ground it is still fed mid-curve; an excited arch is refused at
     the build; a foot in NEC-2's band is written on the plane and fed.
     And (AJ's rulings of 2026-10-26, second batch) a foot the ground snap
     HOLDS is fed as a straight wire standing there is ("Match the
     straight wire": at its foot within 1 mm, mid-curve over 1 mm, line
     ends and loads with it — the curve against the straight wire, 10
     rows), and a closed loop resting on its seam is fed and line-ended as
     in v1.14.0 ("As v1.14.0"). Then (the second review round,
     2026-10-26) a line end on an element CLEAR of the ground — a vertical
     1.0-1.9 m up, a sloper — at its centre, with or without an un-excited
     port; two lines sharing a passive base both named in its notes; and
     the per-edge run note on a vertical drawn as stacked edges.

12. **The per-load read-out** (2026-10-25, fix load-current-power:
   ``result.load_power`` — current, voltage, power and share of the
   delivered power for every load at every swept frequency; its parser,
   arithmetic, refusals and CSV are gated on REAL nec2c and nec2++ output
   by the FAST ``load_power_parse``). Here, through the product on this
   engine, against references outside the read-out's code:
   * **12a, at the feed** (dipole, three load types and a 2 kohm
     terminator, Run): the share is R_L / (Re Zin_bare + R_L) — Zin_bare
     from THIS file's bare run, R_L from this file's formula at the FR
     card's frequencies — and the current is the source current NEC prints
     (1e-3; measured 3e-5 .. 7e-5 on nec2c, the currents identical); the
     note names the frequency in pattern_frequency()'s words, and the
     terminator (S11 flat) is required to reach "band centre: S11 flat".
   * **12b, off the feed**: the whip's coil current from network theory,
     I = Y21 / (1 + Y22 Z_L), Y from two BARE decks, at five coils — two of
     them LOSSLESS, the loads the run-time sum check cannot see (0 W =
     0 W). The tolerance scales with the conditioning the design review
     named: RO_COND_K x 1e-5 x |Y22 Z_L| / |1 + Y22 Z_L| + RO_COND_FLOOR,
     each coil's factor printed (measured on nec2c: 205 near the coil's
     resonance with the whip, error 8.6e-4 of 0.041; 0.15, 4.6e-6 of
     3.3e-4).
   * **12c, Run with two and three loads**: every load's current equals
     the engine's row at the segment THIS file locates from the deck's GW
     cards (base: the segment on the ground; coil and trap: their edge
     midpoints), matched by Label, at every frequency; this file's own
     sum equals STRUCTURE LOSS within 5e-4; ONE note line in
     pattern_frequency()'s words; loads.csv with 39 rows.
   * **12d, Conductor wires**: a copper whip with a 0.25 ohm coil (wire
     loss >= 10 % of STRUCTURE LOSS — with dominant loads it is print
     noise): the read-out's wire loss equals this file's thick-wire sum
     over every segment, 0.5|I_k|^2 len_k sqrt(w mu0 / 2 sigma) / (2 pi
     a), within 1e-3 (the model) + 3x the print error of a difference;
     the one-sided check passes.
   * **12e, finite ground (GN 2)**: the remainder is "radiated + absorbed
     by the ground", and RADIATED POWER is NEC's remainder (this file).
   * **12f, the run-time guard and non-fatality** through the runner's
     own ``read_load_power``: the trap one segment off is refused (NaN,
     the amber warning naming STRUCTURE LOSS, a note with no numbers); a
     deck it cannot read is one warning and no read-out, never an
     exception out of the run (the Pro System Matching Designer runs
     ``nec2.run`` on loaded analyses too).
   * **12g, the design review's trap through Run**: a Q-200 parallel trap
     on a sweep from 13.9915 MHz in 1 kHz steps is NOT refused, at the FR
     card's frequencies — and on this engine's own output a read-out at
     NEC's printed labels, or at the OTHER engine's omega, would have been
     refused at >= 5 of the 19 (measured on nec2c: 18 and 16).

Every identity requires its row count to equal the analysis' FrequencyPoints
and be non-zero: two empty parses would otherwise agree "at all 0
frequencies" (review, 2026-10-18).

BOTH ENGINES (2026-10-20). ``find_backend("nec2")`` hands this gate nec2c on
Linux (and on macOS when nec2c is the engine it finds) but nec2++ 2.3.4 on
Windows (EMStudio's one-click install), and until 2026-10-20 the gate could
not pass there — measured on the Windows VM: its loading-table reader
stopped with ``ValueError: int('ITAG')`` on the first loaded deck, and the
lossless L || C feed case missed by 24.4 ohm, 6.26 times its tolerance. The
engine is now named by its OWN output banner ("NUMERICAL ELECTROMAGNETICS
CODE (nec2c)" / "(nec2++)", read by this file from a probe run, not taken
from the product — whose own naming, ``base.nec2_engine``, must agree with
it), and three things follow it:

* the loading-table reader finds the header and the first row by their
  CONTENT (nec2++ prints a blank line after the banner and another after the
  headers) and cuts nec2++'s "LOADED TWICE - IMPEDANCES ADDED" off the end of
  the row it is appended to (nec2c prints it on a line of its own), recording
  it either way — so check 8 sees the note where each engine prints it (and
  so does 11b's card-order check). The NETWORK DATA table section 11 reads
  (``network_rows``) has the same layout on both engines (measured
  2026-10-21) and is checked on both engines' real output too (the
  ``lpda_order`` fixtures);
* nec2++ solves the WHOLE model as nec2c does at a frequency 14.55 ppm
  higher: necpp takes the wavelength from c = 1/sqrt(mu0 * 8.854e-12) =
  299,795,638 m/s where nec2c uses NEC-2's 299.8e6, and both keep NEC-2's
  reactance constant 2*pi*299.8e6 (``tpcj``). So nec2++ at f is nec2c at
  f x 299.8e6 / 299,795,638 = f x (1 + 14.55 ppm) — structure and loads
  alike (measured 2026-10-20: nec2c run at that scaled frequency reproduces
  nec2++ 2.3.4's printed Zin to every printed figure on all 25 decks of the
  10-18 probe kit with a finite row, bare dipoles included; at f itself
  they differ by up to 2.8e-3 relative — build-logs/nec2-gates-on-nec2pp-
  2026-10-20/review/). Every resonance, the antenna's and a trap's, sits
  ~15 ppm lower on nec2++ and nothing moves relative to anything else. THIS
  gate sees it only in the load term: its identity subtracts the bare run
  of the same engine, which removes the structure, and leaves Z_load at the
  engine's own omega (jwL and 1/(jwC) 14.55 ppm high on nec2++; measured on
  the VM 2026-10-18: 13.7 / 14.6 / 14.6 ppm at 140 / 150 / 160 MHz; nec2c
  under 1 ppm). The circuit formula here is evaluated at THAT engine's omega
  — the tolerance is NOT widened — and a check fits the offset from the
  lossless trap's own residuals on every run (it must come out at the
  engine's figure) and shows the OTHER engine's figure misses there;
* the gate's own readers are checked on BOTH engines' real output (fixtures
  in ``data/lumped_load_nec2/`` and ``data/nec2_parser_nonfinite/``), so the
  layout the machine's engine does not print is read on every run too —
  and each fixture is first proved to BE that engine's output, unchanged
  (its banner names the engine its file name claims, its layout marks are
  that engine's, and its newline-normalised SHA-256 is pinned in
  READER_FIXTURES): the values the reader checks pin are the same on both
  engines, so without that, nec2c's file copied over nec2++'s let a reader
  that could not read nec2++'s appended note pass (review, 2026-10-20).

``zin_rows`` refuses a non-finite row: a row must start with integer TAG and
SEG, the table ends at its first blank line, and a NaN or infinite value is
a RuntimeError naming the frequency — it used to skip a NaN row and read the
deck's EN card echo at the end of the file as Zin = 0 + j0 (the product's
parser was fixed for that on 2026-10-18; this reader stays independent of it).
Both rules are checked in section 0 on both engines' real files: their NaN
rows, and a table whose row was cut out (it must not read on into the
CURRENTS AND LOCATION table, whose rows also start with two integers).

The run's size is pinned: ``EXPECTED_EXECUTED`` checks and
``EXPECTED_NEC_RUNS`` engine runs per engine, so a part that stops early or
a check added without its count goes red (the counts the docs quote).

MUTATION-TESTED (2026-10-18, after the review round): 44 mutations, all caught
by named checks (none by a crash), and each of the 54 checks failed by at
least one — 42 in the product and 2 in this file's own REFERENCE (Y12 read on
the wrong wire; the hand "centre" coil put at the base), which is how the two
reference self-checks are known to be able to fail. The harness, the full
per-mutation record and the per-check coverage are in
``build-logs/lumped-load-2026-10-18/`` (mutate.py, new_mutations.py,
mutation-rows.json, coverage.txt). Run in a scratch copy of the tree under an
empty FREECAD_USER_HOME, so the copy — not the dev symlink — was what
imported; the "tree under test" line says which. The GUI half (preflight,
openEMS before its dialogs, the owning analysis) is gui_smoke's, with 3 GUI
mutations in the same folder (gui_mutate.py). Not gated: the Report-view echo
of the notes (a FreeCAD.Console print).

The per-field unit-slip checks (9b, 2026-10-20: 11 check sites, 20 executed,
after its two review rounds) were mutation-tested the same way, each new
check failed by at least one mutant; record in
``build-logs/lumped-unit-slip-per-field-2026-10-20/`` (review/ and
fixup-r2/ for the two review rounds').

The both-engines work (2026-10-20) was mutation-tested the same way: 13
mutations on Linux (nec2c, and both engines' fixtures — each reader rule
broken in turn, the omega table wrong either way, the banner unread, a part
stopped early, a count off by one) and 3 on the Windows VM (nec2++: the
identity at plain omega, nec2++ given nec2c's omega, a run count off) — all
caught by named checks, and every new check failed by at least one. Record
``build-logs/nec2-gates-on-nec2pp-2026-10-20/mutations/``.
REVIEW ROUND (same day, three reviewers): the reader fixtures were not
pinned — with nec2c's files copied over nec2++'s AND a reader that could
not read nec2++'s appended note, the gate stayed GREEN (re-run on the
pre-round tree: green). Now READER_FIXTURES pins each file; that mutation,
the copy alone and one unread digit edited in a fixture each fail the new
fixture check by name, and the product naming nec2c an unmeasured nec2++
fails the engine check (which now requires the product's naming to agree;
it only printed it). Record ``review/`` in that build-log.

The line-end section (11, written 2026-10-25 for the product change of
2026-10-21) and its NETWORK DATA reader check were mutation-tested the same
way on 2026-10-25: 28 mutations, 18 in the product (the
edge-keyed refusal restored; the fed notes given the plain wording; lines
matched to a load by edge instead of segment; a line-end load one segment
off, or its card dropped; the TL block written between the LD 5 cards and
the lumped card; a load on an arc's last chord; the notes' line names or ends
wrong; the creation warning lost, or its ends swapped, or never shown by the
command — gui_smoke; Crossed ignored; the resistor-only caveat cut; the
far-field deck's LD cards dropped; "in parallel" dropped; a fed load put
where the line lands) and 10 in this file's own reference (each prediction,
reader and self-check broken in turn, and the nec2++ fixture's banner
edited) — all caught by named checks, none by a crash, and each new check
failed by at least one. The retired check's mutation ("TL-end refusal
removed", M19 of 2026-10-18) is the product's behaviour now; its opposite is
the first of the 18. Record ``build-logs/tl-end-loads-2026-10-20/build/
mutations/`` (mutate.py, mutants.json, rows.json, coverage.txt).
REVIEW ROUND (2026-10-25, three reviewers): eight of a reviewer's ten
mutants PASSED this gate as it stood — re-run here before any fix, all
eight green: a note or warning that also named the line's OTHER end, or
every line in the analysis, or called one line "in parallel"; the fed
remedy reverted to the wording that counts the part twice; the fed
warning's remedy dropped; the placement note's ", where ... connect"
dropped; the TL card writing Y1 and Y2 swapped; this file's own Y1/Y2
terms swapped (dead code: no line here had a non-zero Y). Since: exact
sets of lines and Y ends, the remedy's words, a termination set as a
line's own Y solved on the engine (11a through the warning's own recipe,
11b against N-port theory), the two-port wording and the preflight's view
of a line on an uncovered edge. 51 mutations on the final bytes: the
build's 28 (three re-anchored where the round moved their line), the
reviewer's 10 (four re-anchored) and 13 new (9 product, one of them
through gui_smoke; 4 in this file's instrument) — all 51 caught by named
checks, none by a crash; each check of section 11 failed by at least one.
Record ``build-logs/tl-end-loads-2026-10-20/review-fix/``.
LINE ENDS ON A FED EDGE (2026-10-25, fix tl-line-on-fed-edge): 11c's
base-fed whip was rewritten for the move — 19 mutations, 12 in the product
(the line end back on the centre; a centre-FED edge's line end moved off
its EX segment; a non-fed line end one segment off; a load no longer
following the feed; the warning's old condition restored; the ambiguity
refusal removed, raised at the build, widened to free space, or naming no
edge; the far-field deck, or the loads' notes, left on the old placement;
a fed edge over ground taken to be fed at segment 1) and 7 in this file's
instrument (the base load's prediction in series with the source; the
ground locator one segment up; the mid-height deck not moved; the
reference decks without the ground; the dipole put where it couples; the
textbook line at half its length; the whip part stopping early) — all
caught by named checks, none by a crash, each new or changed check failed
by at least one. Record ``build-logs/tl-line-on-fed-edge-2026-10-20/
mutations/``.
ITS FIX-UP (2026-10-25, the owner's rulings: a line end on ANY edge standing
on the ground at its base): 23 mutations on the fix-up's bytes, 15 in the
product (the base rule dropped; "on the ground" judged by 1 mm instead of
NEC-2's 1/1000 of a segment, in the line rule or in the shared
_nec_grounds; the "rising" test dropped; a curve's foot never found, or a
chord cut taken for one, or put on the centre chord's tag; two feet taken
as one; a load no longer following its line end, or its "BASE" wording
dropped; the ground rule before the feed rule; an un-excited port taken as
fed; the model build refusing two feet; the base taken as segment 1 drawn
tip-down; the rule applied to a line's first reference only) and 8 in this
file's instrument (the passive prediction ignoring the load; the dipole
over the whip; the mid-height deck not moved; the textbook line at half
length; the band built on the plane; the curve's foot located at its top;
the un-excited check's document without its port; the dipole turned into
the whip's mirror plane). 22 caught by named checks, none by a crash. The
23rd — the "rising" test dropped — is EQUIVALENT at the deck, measured: a
wire rising under 1/1000 of its length lies inside NEC-2's grounding
tolerance along its first segment, so the connection check refuses it
("lies in the ground plane") before any line end is placed. Record
``build-logs/tl-line-on-fed-edge-2026-10-20/fixup-2026-10-25/mutations/``.
FIX 2 (2026-10-26: AJ's ruling "Feed it at its foot", and the second
review round, whose gate review found seven mutants that PASSED this gate
— the height test of "standing on the ground" dropped, NEC-2's tolerance
taken from the whole wire or fixed at 10 mm, the BASE note naming only the
first of two lines — and three in other gates): the curve-feed, clear-of-
the-ground and stacked-edge checks, the 5 mm grounding-band row and the
two-line notes row were added, and the reviewer's mutants and new ones
(the mid-curve feed restored; free-space curves moved to a foot; an arch
fed at its first foot; the foot's centre mark left on the middle chord;
the snap not told a curve's end chords may be fed; a held foot fed
anyway; the per-edge note dropped, widened or naming the wrong edge; this
file's hand deck fed mid-curve) were run on the final bytes — every one
caught by a named check (record ``build-logs/tl-line-on-fed-edge-
2026-10-20/fix2-2026-10-26/mutations/``, which lists each).
FIX 3 (2026-10-26: AJ's rulings "Match the straight wire" — a foot the
ground snap holds is fed as a straight wire there is — and "As v1.14.0" — a
closed loop never stands on the ground; and the third review round, whose
gate review found nine product mutants and one of this gate's own that
PASSED it: a curve drawn top-down kept mid-curve, an arch refused at any
height, the moved "fed" flag left on the middle chord, the snap's feed
permission or the foot feed given to curves with no excited port, the
per-edge note's walk through a branch or from the first drawn end, the
isolation refusal narrowed to ported lines, the note's sweep reversed):
the loop and held-foot checks were added; the curve check gained the
idle-port arch and arc rows, the FED-at-its-foot check the top-down, lifted
arch, foot-segment stub and port-less 40 m arc rows, the per-edge note
check the branch, top-down and three-way rows, the read-out checks the
note's frequency; every one of those mutants, and the record's own, was
run on the final bytes and caught by a named check (record ``build-logs/
tl-line-on-fed-edge-2026-10-20/fix3-2026-10-26/mutations/``).

Run:  freecadcmd tests/run_gate.py tests/validation/lumped_load_nec2.py
Pass: exit 0 and 'LUMPED LOAD GATE PASSED' (it prints the engine and the
counts: EXPECTED_EXECUTED below, the same under every FreeCAD).
Under 1.1.x (output visible):
``tests/run_pro_freecad.sh tests/run_gate.py tests/validation/lumped_load_nec2.py``
On Windows (nec2++): ``python tests/run_pro_freecad.py tests/run_gate.py
tests/validation/lumped_load_nec2.py``.
(Until the runner fix of 2026-10-18 that form exited 1 having run nothing:
run_gate.py took the AppImage's own ``--console`` for the gate's name.)
"""

import cmath
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

FAILURES = []
#: Every check that RAN (ok or FAIL), by name, in order — counted against
#: EXPECTED_EXECUTED at the end, so a part that stops early cannot pass.
EXECUTED = []

C0 = 299792458.0

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

#: The real solver output the gate's own readers are checked on (section 0),
#: pinned: file under data/ -> (the engine its banner must name, SHA-256 of
#: the file with every CRLF turned into LF). WHY: the values section 0 reads
#: are the SAME on both engines (a loading table holds the deck's numbers),
#: so the values cannot tell which layout was read — with nec2c's files
#: copied over nec2++'s, a reader that could not read nec2++'s appended
#: "LOADED TWICE" note passed every reader check (gate review 2026-10-20,
#: measured). Newline-normalised because the nec2++ files keep the CRLF it
#: wrote (.gitattributes, exported with them since 2026-10-21), while a
#: clone that converts line endings — or any copy made before that rule
#: reached it — holds them as LF: the same bytes otherwise. Regenerate a
#: file only by re-running its deck (README.txt beside each), then re-pin
#: it here.
READER_FIXTURES = {
    "nec2_parser_nonfinite/good_ld0_rlc_nec2c.out": (
        "nec2c",
        "867ccd29934e343cd640bbe8565e4cb028d39b8f881681023e96e2189643d0ec"),
    "nec2_parser_nonfinite/good_ld0_rlc_nec2pp.out": (
        "nec2++",
        "55cb2ea55b540d1a94bafb360acb53451954783d4434fd7fa40be8082d30415c"),
    "nec2_parser_nonfinite/nan_ld1_zero_nec2c.out": (
        "nec2c",
        "5dc693ec873b0fdc0cfce8bf648c5f9ad56160ce90a8be98ac01f7b5b320495b"),
    "nec2_parser_nonfinite/nan_ld1_zero_nec2pp.out": (
        "nec2++",
        "02613693979b050b3d1c7fc37f3c32b1c241957c95a127bb2f84b7db4e033367"),
    "lumped_load_nec2/twice_nec2c.out": (
        "nec2c",
        "232e77f851aaecbb70a2ab505ae91edeb24583f1fdabc1c9df09fe51f4372cf8"),
    "lumped_load_nec2/twice_nec2pp.out": (
        "nec2++",
        "80812a0145005d80e4ecdaf33e64f1f844eb6307e280792b11b404ff6f3f455d"),
    "lumped_load_nec2/ld5_ld0_nec2c.out": (
        "nec2c",
        "0caf95c2badece054e414232ac118ecb1d4497bdaed3003f32d380637f5abc5b"),
    "lumped_load_nec2/ld5_ld0_nec2pp.out": (
        "nec2++",
        "ec040376a8f92f083d453c913699e5b42b942e68fc99c9d5846f363656ccd47a"),
    # 2026-10-25 (tl-end-loads): the product's Conductor LPDA with a load on
    # a line end — the NETWORK DATA table (network_rows) and a seven-WIRE
    # loading table ending in the twice-loaded note, on both engines.
    "lumped_load_nec2/lpda_order_nec2c.out": (
        "nec2c",
        "dc3e6bb7e20eaf11cf32fd64651196181e2f2d4e2a7c05513b97331f874eb23d"),
    "lumped_load_nec2/lpda_order_nec2pp.out": (
        "nec2++",
        "4e27714dd8f3424ed8aab54fc311d469d42ee416b24fa0e82ee2b21fda09eb7c"),
}

#: The engine under test, named by its OWN output banner (see _Nec.engine);
#: set once in main() before any check that depends on it.
ENGINE = None

#: What the PRODUCT calls the same binary (``base.nec2_engine``: "nec2++" only
#: for the measured build) — handed to the per-load read-out where section 12
#: calls it directly, exactly as the runner hands it; set in main().
PRODUCT_ENGINE = None

#: The factor on omega at which each engine's load L and C come out. nec2c
#: uses NEC-2's 299.8e6 for both the wavelength and the reactance constant,
#: so they cancel (measured: under 1 ppm). nec2++ (necpp 2.3.4,
#: nec_context.cpp / electromag.cpp) takes the wavelength from its own
#: c = 1/sqrt(mu0 * 8.854e-12) = 299,795,638 m/s but keeps NEC-2's
#: tpcj = j * 2*pi * 299.8e6 — which makes its WHOLE solution nec2c's at a
#: frequency 299.8e6 / 299,795,638 = 1 + 14.55 ppm higher (structure and
#: loads alike, measured 2026-10-20 on 25 decks; see the module docstring).
#: The structure's share cancels in this gate's identity (the bare run is the
#: same engine's), leaving jwL and 1/(jwC) 14.55 ppm high. Invisible on
#: almost every load; beside a LOSSLESS trap's resonance it is 24 ohm of a
#: 19 kohm swing (6 x the identity's tolerance, measured on the VM
#: 2026-10-20) — so the reference is evaluated at the engine's own omega,
#: never by widening the tolerance (a wider tolerance would also pass a
#: WRONG L or C). ⚠ The nec2++ figure is MEASURED for EMStudio's one-click
#: build only (nec2++ 2.3.4, SHA-256 dbac0e68...de1c4); this table keys on
#: the banner, so any other nec2++ is held to it too — and the omega-fit
#: check below fails, by name, on a build whose offset differs.
OMEGA_SCALE = {"nec2c": 1.0, "nec2++": 299.8e6 / 299795638.0}

#: How far the omega offset FITTED from the lossless trap's residuals may sit
#: from the engine's figure above, in ppm. The fit is limited by the five
#: figures NEC prints; measured 2026-10-20: -0.01 ppm on nec2c 1.3.1 (Linux)
#: and +14.81 ppm on nec2++ 2.3.4 (the Windows VM), 0.26 ppm off its
#: +14.55. 1 ppm leaves both engines' windows 12.5 ppm apart, so a table
#: that gave either engine the other's figure fails here.
OMEGA_FIT_TOL_PPM = 1.0

#: Section 12 (the per-load read-out, 2026-10-25). The run-time check's
#: tolerance as the design approved it — stated HERE, not imported, so a
#: product that widened its own constant cannot widen this gate's.
RO_SUM_TOL = 5e-4

#: 12b's tolerance on the off-feed coil current, |I - I_pred| / |I_pred|
#: <= RO_COND_K x 1e-5 x cond + RO_COND_FLOOR, cond = |Y22 Z_L| / |1 + Y22
#: Z_L| (design review: the prediction Y21 / (1 + Y22 Z_L) carries Y22's
#: 5-figure print error, amplified by cond — near the coil's resonance with
#: the whip, ~100x the current of a small coil). Y21, Y22 and the read-out's
#: own current are each printed to 5 significant figures: <= 5e-5 per real
#: component, ~7e-5 per complex value, so the bound is ~1.4e-4 + 7e-5 x cond.
#: K = 20 and the floor 3e-4 are ~3x that; both are printed beside the
#: measured error.
RO_COND_K = 20.0
RO_COND_FLOOR = 3e-4

#: 12a: share at the feed against R_L / (Re Zin_bare + R_L) — every term is a
#: 5-figure print (Re Zin, P_in, |I|^2 twice): ~2e-4 relative at worst
#: (design measurement: 7.1e-5). 1e-3 is 5x the bound.
RO_FEED_TOL = 1e-3

#: 12d: the wire loss the read-out derives (STRUCTURE LOSS minus the loads)
#: against this file's thick-wire sum. The MODEL term: NEC-2's own conductor
#: loss matched R' = 1/(2 pi a sigma delta) to -3.5e-4 on this copper whip
#: (design probe P6b; the exact Bessel form is +3.9e-3 away, so NEC uses the
#: asymptotic form here, a/delta ~ 120): 1e-3. The PRINT term is added per
#: frequency: the derived loss is a DIFFERENCE of two 5-figure numbers, so
#: its error is ~5e-5 x (STRUCTURE LOSS + loads) / wire — x3.
RO_WIRE_MODEL_TOL = 1e-3

#: What one run of this gate does, per engine: checks EXECUTED (ok or FAIL;
#: this gate skips none) and NEC-2 engine processes started by THIS file
#: (the product's own runner.run calls are not counted here). Both engines
#: run the same decks and checks, so the two rows are equal; they are kept
#: per engine so a future engine-specific branch has to say what it adds.
#: Measured 2026-10-20: nec2c 1.3.1 on Linux, nec2++ 2.3.4 on the Windows
#: VM (83; 84 since the review round's fixture-identity check). 2026-10-25
#: (tl-end-loads): +23 executed and +29 runs for section 11 (11a: 10 runs,
#: 6 checks; 11b: 16 runs, 14 checks; 11c: 3 runs, 3 checks) and +1 for the
#: NETWORK DATA reader check in section 0, -1 for the retired "refuses: a
#: TL-end edge"; then its review round, +4 executed and +3 runs (11a: the
#: warning's termination recipe, 2 runs, and the two-port wording, 0; 11b:
#: a termination set as a line's own Y, 1 run, and the preflight's view of
#: a line on an uncovered edge, 0). 2026-10-25 (load-current-power): +16
#: executed and +8 runs for section 12, the per-load read-out (12a: 4
#: checks, 1 run; 12b: 2 checks, 7 runs; 12c-12g: 10 checks, 0 runs of
#: this file's — their 8 solves are the product's own nec2.run, not
#: counted here). 2026-10-25 (tl-line-on-fed-edge: a line end on a fed
#: edge follows the feed): 11c's base-fed whip, 2 checks and 2 runs, became
#: 8 checks and 11 runs (the reference self-check, 3 runs; the no-load
#: anchor with the mid-height deck, 2; three base loads and their
#: mid-height decks, 6, in 2 checks; placement, notes and warning, the
#: ambiguous-end refusal, the centre-fed fixture deck, 0) — +6 executed,
#: +9 runs. Then its fix-up (2026-10-25, the owner's rulings: a line end on
#: an edge standing on the ground connects at its base, port or no port):
#: the ambiguous-end refusal became the un-excited-port check (0), and
#: _line_passive adds 8 checks and 12 runs (the passive self-check, 1 run;
#: no load against the anchor with the mid-height deck, 2; three loads on
#: the passive base, each with its two mid-height decks, 9, in 2 checks;
#: the cards, the notes and warning, NEC-2's grounding band, a curve
#: standing on the ground, 0) — +8 executed, +12 runs. Then fix 2
#: (2026-10-26: AJ's ruling "Feed it at its foot", and the second review
#: round): +3 executed and +3 runs — a curve standing on the ground FED at
#: its foot (the product's deck, this file's hand deck and the old rule's
#: mid-curve deck, 3 runs), a line end on an edge CLEAR of the ground (0)
#: and the per-edge note on a stacked vertical (0; its one Run Solver
#: solve is the product's, not counted here); the curve, grounding-band
#: and notes checks grew rows, not checks. Then fix 3 (2026-10-26: AJ's
#: rulings "Match the straight wire" and "As v1.14.0", and the third review
#: round): +2 executed, +0 runs — a closed loop resting on its seam (fed
#: and line-ended as v1.14.0) and a held foot against the straight wire
#: (deck writes only); the curve, FED-at-its-foot, per-edge-note and
#: read-out-note checks grew rows and conditions, not checks or runs.
#: Change only together with a check or a run added or removed — the docs
#: quote these numbers, and capability_counts holds the doc to them.
EXPECTED_EXECUTED = {"nec2c": 146, "nec2++": 146}
EXPECTED_NEC_RUNS = {"nec2c": 237, "nec2++": 237}

#: The whip: 2.4 m over perfect ground at 7.1 MHz (an 8-ft mobile whip on
#: 40 m), radius 3 mm, drawn as THREE edges with a 90 mm coil edge centred at
#: 1.2 m. At SegmentsPerWavelength 400 the coil edge is one segment.
WHIP_H_MM = 2400.0
WHIP_COIL_MM = 1200.0
WHIP_COIL_LEN_MM = 90.0
WHIP_A_MM = 3.0
WHIP_F0 = 7.1e6

#: The independent hand deck: one wire, 49 equal segments, so segment 25's
#: centre is exactly at mid-height.
HAND_NSEG = 49

#: The resonating coil's loss resistance: Q = wL/R ~ 350 at 7.1 MHz, a real
#: air-wound coil. It must be non-zero — with a lossless coil no resistance
#: bug could move the radiation-resistance check, and a mutation that read R
#: in milliohms passed it (2026-10-18).
COIL_R = 5.0

#: What the v1.14.0 writer — the last one WITHOUT lumped loads — wrote for the
#: bare whip from :func:`_whip`, captured by running that release's
#: ``writer.py`` (git ``HEAD`` at the time) on the same document. With no load
#: object the deck must stay exactly this; it is the frozen-deck promise every
#: existing document relies on, pinned for the geometry THIS gate builds.
WHIP_V1140_DECK = """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,13,0,0,0,0,0,1.155,0.003
GW 2,1,0,0,1.155,0,0,1.245,0.003
GW 3,12,0,0,1.245,0,0,2.4,0.003
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,13,0,0,6.500000,0.100000
XQ
EN
"""

_FREQ = re.compile(r"FREQUENCY\s*[:=]\s*([0-9.Ee+-]+)\s*MHz", re.IGNORECASE)


def check(name, ok, detail=""):
    # Printed FIRST, then counted: smoke's line-format check lifts this
    # function into a namespace of its own, and a line printed before an
    # error there still counts as read.
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    EXECUTED.append(name)
    if not ok:
        FAILURES.append(name)


def _verdict():
    if FAILURES:
        print("LUMPED LOAD GATE FAILED: {0}".format(FAILURES))
        return 1
    print("LUMPED LOAD GATE PASSED ({0} checks, engine {1})".format(
        len(EXECUTED), ENGINE))
    return 0


# ---------------------------------------------------------------------------
# circuit theory — written HERE, deliberately not imported from the product
# ---------------------------------------------------------------------------
def z_series(r, l, c, f, scale=1.0):
    """NEC-2 series R-L-C: a zero C is NO capacitor (a short). ``scale``
    multiplies omega for L and C — the engine's own (OMEGA_SCALE)."""
    w = 2.0 * math.pi * f * scale
    z = complex(r, w * l)
    if c:
        z += 1.0 / (1j * w * c)
    return z


def z_parallel(r, l, c, f, scale=1.0):
    """NEC-2 parallel R-L-C: a zero entry is an ABSENT (open) branch.
    ``scale`` as for :func:`z_series`."""
    w = 2.0 * math.pi * f * scale
    y = 0j
    if r:
        y += 1.0 / r
    if l:
        y += 1.0 / (1j * w * l)
    if c:
        y += 1j * w * c
    return 1.0 / y


# ---------------------------------------------------------------------------
# the NEC-2 engine (nec2c or nec2++), run and read by THIS file
# ---------------------------------------------------------------------------
#: The engine's name as its own output banner prints it: nec2c 1.3.1
#: "NUMERICAL ELECTROMAGNETICS CODE (nec2c)", nec2++ 2.3.4 "... (nec2++)"
#: (both measured). Read from the OUTPUT, not from the product's naming of
#: the binary, so the gate's expectations rest on what actually ran.
_BANNER = re.compile(r"NUMERICAL ELECTROMAGNETICS CODE \((nec2c|nec2\+\+)\)")


def engine_of(txt):
    """'nec2c' / 'nec2++' from an output file's banner, None if neither."""
    m = _BANNER.search(txt or "")
    return m.group(1) if m else None


class _Nec:
    def __init__(self, exe, workdir):
        self.exe = exe
        self.wd = workdir
        self.n = 0
        #: Named by the first output's banner; every later output must
        #: carry the same one (a mix would make every per-engine expectation
        #: below meaningless, so it raises rather than being judged).
        self.engine = None

    def run(self, lines):
        """Run a deck (list of card strings); return the output text."""
        self.n += 1
        name = "g{0:03d}".format(self.n)
        with open(os.path.join(self.wd, name + ".nec"), "w") as fh:
            fh.write("\n".join(lines) + "\n")
        # basenames + cwd: nec2c aborts on a long input path (base.nec2_argv)
        p = subprocess.run([self.exe, "-i" + name + ".nec", "-o" + name + ".out"],
                           cwd=self.wd, capture_output=True, text=True,
                           timeout=120)
        if p.returncode != 0:
            # nec2c exits 255 with its reason only in the .out file; nec2++
            # exits 1 with it on stderr too (both measured) — show both.
            raise RuntimeError("{0} exit {1}: {2}".format(
                self.engine or "the NEC-2 engine", p.returncode,
                (p.stderr or p.stdout)[-300:]))
        with open(os.path.join(self.wd, name + ".out")) as fh:
            txt = fh.read()
        eng = engine_of(txt)
        if self.engine is None:
            self.engine = eng
        elif eng != self.engine:
            raise RuntimeError("run {0} printed engine {1!r}, the first run "
                               "{2!r}".format(self.n, eng, self.engine))
        return txt

    def run_file(self, path):
        with open(path) as fh:
            return self.run(fh.read().splitlines())


def _finite(tokens, what):
    """The tokens as floats, every one finite — a RuntimeError naming
    ``what`` otherwise. NEC prints a model it could not solve as NaN rows
    ("-NAN" from nec2c, "NAN" from nec2++, exit 0, both measured), and a
    reader that skipped such a row went on to read the wrong line."""
    try:
        vals = [float(t) for t in tokens]
    except ValueError:
        raise RuntimeError("{0}: not a number in {1!r}".format(what, tokens))
    if not all(math.isfinite(v) for v in vals):
        raise RuntimeError("{0}: a non-finite (NaN / infinite) value — NEC "
                           "could not solve the model: {1!r}".format(
                               what, " ".join(tokens)))
    return vals


def zin_rows(txt):
    """[(f_hz, Zin, I_feed)] — the first row of each ANTENNA INPUT PARAMETERS
    table, one per frequency, from either engine's layout.

    A data row STARTS with the integer TAG and SEG columns (the two header
    lines start with "TAG" and "No:" / "NO."), the table ends at its first
    blank line, and the row's nine values must all be finite. The old reader
    took "the first line with at least 11 numbers" after the heading, so it
    stepped over a NaN row (its NaN tokens are not numbers to a regex) and
    could read the deck's EN card echo at the end of the file — eleven
    numbers — as Zin = 0 + j0, silently. Raises RuntimeError naming the
    frequency for a NaN or infinite row, a table with no row, or a table
    before any FREQUENCY line. Written HERE, independent of the product's
    parser (which got the same rule on 2026-10-18), on purpose."""
    out, f = [], None
    lines = txt.splitlines()
    for i, line in enumerate(lines):
        m = _FREQ.search(line)
        if m:
            f = float(m.group(1)) * 1e6
            continue
        if "ANTENNA INPUT PARAMETERS" not in line:
            continue
        if f is None:
            raise RuntimeError("an input-impedance table before any "
                               "FREQUENCY line (line {0})".format(i + 1))
        row = None
        for l in lines[i + 1:]:
            t = l.split()
            if not t:
                break                   # the table's end: never read past it
            if len(t) >= 2 and t[0].isdigit() and t[1].isdigit():
                row = t
                break                   # the first row: the gate's one EX
        if row is None:
            raise RuntimeError("no input-impedance row at {0:.6g} MHz (line "
                               "{1})".format(f / 1e6, i + 1))
        v = _finite(row[2:11], "input-impedance row at {0:.6g} MHz, tag {1} "
                    "segment {2}".format(f / 1e6, row[0], row[1]))
        if len(v) != 9:
            raise RuntimeError("input-impedance row at {0:.6g} MHz has {1} "
                               "values, not 9: {2!r}".format(
                                   f / 1e6, len(v), " ".join(row)))
        out.append((f, complex(v[4], v[5]), complex(v[2], v[3])))
    return out


def zin_at(txt, f_hz):
    rows = zin_rows(txt)
    if not rows:
        raise RuntimeError("no input impedance in the engine's output")
    return min(rows, key=lambda r: abs(r[0] - f_hz))


def current_at(txt, tag, seg):
    """Complex current of the seg-th (LOCAL) segment of ``tag``, from the
    first CURRENTS AND LOCATION table."""
    lines = txt.splitlines()
    k = next(i for i, l in enumerate(lines) if "CURRENTS AND LOCATION" in l)
    rows = []
    for l in lines[k + 1:]:
        t = l.split()
        if len(t) >= 10 and t[0].isdigit() and t[1].isdigit():
            rows.append(t)
        elif rows and not l.strip():
            break
    mine = [t for t in rows if int(t[1]) == tag]
    return complex(float(mine[seg - 1][6]), float(mine[seg - 1][7]))


def structure_loss(txt):
    m = re.search(r"STRUCTURE LOSS\s*=\s*([-+0-9.Ee]+)", txt)
    return float(m.group(1))


#: The STRUCTURE IMPEDANCE LOADING columns, by the END column of each printed
#: number — the same on nec2c 1.3.1 and nec2++ 2.3.4 (measured): a zero value
#: is printed as BLANKS, so the column, not the token order, says which
#: quantity a number is.
_LD_COLS = (("r", 16, 28), ("l", 28, 40), ("c", 40, 52), ("zr", 52, 64),
            ("zi", 64, 76), ("sigma", 76, 92))

#: A loading-table row: up to three integers (ITAG, FROM, THRU; an LD 5
#: whole-wire row prints only ITAG) in the first 16 columns.
_LD_ROW = re.compile(r"^\s*\d+(?:\s+\d+){0,2}\s*$")


def _ld_note(text):
    """(text before the note, the note) — the note being the engine's
    "NOTE, SOME OF THE ABOVE SEGMENTS HAVE BEEN LOADED TWICE - IMPEDANCES
    ADDED", wherever on the line it starts (nec2++ appends it to a row)."""
    k = text.find("NOTE")
    return (text, "") if k < 0 else (text[:k], text[k:].strip())


def loading_table(txt):
    """[{tag, frm, thru, r, l, c, zr, zi, sigma, type, note}] — the FIRST
    STRUCTURE IMPEDANCE LOADING table as the engine printed it, from either
    layout; [] when there is no table (a deck without loads).

    nec2c 1.3.1: banner, two header lines, rows, then a NOTE line of its own
    if a segment was loaded twice. nec2++ 2.3.4: banner, BLANK, two header
    lines, BLANK, rows — and that NOTE appended to the LAST ROW's own line,
    after its type word (both measured, data/lumped_load_nec2/README.txt).
    So the header is found by its content ("ITAG"), blank lines are skipped
    only BEFORE the first row, and the table ends at the first line that is
    not a row (a blank, nec2c's NOTE line, anything else) once a row was
    read. A note is cut off the row before its type is read and kept in the
    row's "note" — on nec2c's layout it goes on the last row read, so the
    caller sees "LOADED TWICE" the same way from both engines.
    Raises RuntimeError for a banner with no header, a header with no row, a
    stray line before the first row (it cannot wander into the next table,
    whose rows also start with integers) and a number in no known column (a
    shifted layout must fail loudly, not drop a value)."""
    lines = txt.splitlines()
    try:
        k = next(i for i, l in enumerate(lines)
                 if "STRUCTURE IMPEDANCE LOADING" in l)
    except StopIteration:
        return []
    # The header: "ITAG FROM THRU ..." within the next few lines (nec2c: the
    # second line after the banner; nec2++: the third, after a blank).
    h = next((i for i in range(k + 1, min(k + 6, len(lines)))
              if lines[i].split()[:1] == ["ITAG"]), None)
    if h is None:
        raise RuntimeError("loading table at line {0}: no ITAG header "
                           "within 5 lines".format(k + 1))
    out = []
    for l in lines[h + 1:]:
        head, note = _ld_note(l)
        if not out and not l.strip():
            continue                    # nec2++'s blank before the rows
        if not _LD_ROW.match(head[:16]) or not head[16:].strip():
            if not out:
                raise RuntimeError("loading table at line {0}: {1!r} where "
                                   "its first row should be".format(k + 1, l))
            if note:
                out[-1]["note"] = note  # nec2c: the note on a line of its own
            break
        ints = head[:16].split()
        kind = re.search(r"([A-Z][A-Z ]*[A-Z])\s*$", head)
        row = {"tag": int(ints[0]),
               "frm": int(ints[1]) if len(ints) > 1 else 0,
               "thru": int(ints[2]) if len(ints) > 2 else 0,
               "type": kind.group(1) if kind else "", "note": note}
        for name, _a, _b in _LD_COLS:
            row[name] = 0.0
        for m in re.finditer(r"[-+]?\d\.\d+E[-+]\d+", head):
            col = [name for name, a, b in _LD_COLS if a < m.end() <= b]
            if len(col) != 1:
                raise RuntimeError("loading table at line {0}: the number "
                                   "{1} ends at column {2}, in no known "
                                   "column: {3!r}".format(
                                       k + 1, m.group(), m.end(), l))
            row[col[0]] = float(m.group())
        out.append(row)
        if note:
            break                       # nec2++: the note ends the table
    if not out:
        raise RuntimeError("loading table at line {0}: a header and no "
                           "row".format(k + 1))
    return out


def gw_segments(deck_lines):
    """[(tag, local_seg, centre_xyz_m)] from GW cards — this file's own reading
    of the geometry, used to locate a point independently of the writer."""
    segs = []
    for line in deck_lines:
        if not line.startswith("GW "):
            continue
        v = [float(x) for x in line[3:].split(",")]
        tag, n = int(v[0]), int(v[1])
        p1, p2 = v[2:5], v[5:8]
        for s in range(1, n + 1):
            t = (s - 0.5) / n
            segs.append((tag, s, tuple(p1[k] + (p2[k] - p1[k]) * t
                                       for k in range(3))))
    return segs


def lumped_cards(deck_lines):
    """[(ldtyp, tag, from, thru, [values])] for every LD card but LD 5, read
    by THIS file. Empty when there is none — callers check that as a failure
    rather than indexing into it (an IndexError used to stand in for a
    named check, review mutation M3)."""
    out = []
    for line in deck_lines:
        if line.startswith("LD ") and not line.startswith("LD 5,"):
            f = line[3:].split(",")
            out.append((int(f[0]), int(f[1]), int(f[2]), int(f[3]),
                        [float(x) for x in f[4:]]))
    return out


# ---------------------------------------------------------------------------
# documents
# ---------------------------------------------------------------------------
def _solver_of(ana):
    return [o for o in ana.Group
            if getattr(o, "EMStudioType", "") == "EMStudio::SolverNEC2"][0]


def _whip(doc, spw=400, f1=6.5e6, f2=7.7e6, npts=13, category="Metal (PEC)",
          top_down=False):
    """(analysis, solver, wire) — the three-edge whip, fed at its base.

    ``top_down`` draws it from the TIP to the ground, so the base is the LAST
    segment of the last edge (Edge3) — where a rule that assumed "the feed is
    segment 1" would put a base-loading coil at the tip (review, 2026-10-18).
    """
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO

    lo = WHIP_COIL_MM - WHIP_COIL_LEN_MM / 2.0
    hi = WHIP_COIL_MM + WHIP_COIL_LEN_MM / 2.0
    wire = doc.addObject("Part::Feature", "Whip")
    zs = (0.0, lo, hi, WHIP_H_MM)
    wire.Shape = Part.makePolygon([FreeCAD.Vector(0, 0, z)
                                   for z in (zs[::-1] if top_down else zs)])
    ana = A.makeAnalysis(doc)
    ana.FrequencyStart = "{0!r} Hz".format(f1)
    ana.FrequencyStop = "{0!r} Hz".format(f2)
    ana.FrequencyPoints = npts
    mat = M.makeMaterial(doc, ana, category=category)
    mat.References = [(wire, "")]
    mat.WireRadius = "{0} mm".format(WHIP_A_MM)
    if category.startswith("Conductor"):
        mat.Conductivity = 5.8e7
    port = P.makeLumpedPort(doc, ana)
    port.References = [(wire, "Edge3" if top_down else "Edge1")]
    sol = SO.makeSolverNEC2(doc, ana)
    sol.GroundType = "Perfect (PEC image)"
    sol.SegmentsPerWavelength = spw
    doc.recompute()
    return ana, sol, wire


def _load(doc, ana, ref, kind="Series R-L-C", r=0.0, l=0.0, c=0.0, x=0.0):
    from emstudio.objects import load as LD

    obj = LD.makeLumpedLoad(doc, ana, references=[ref], load_type=kind)
    _set(obj, kind, r, l, c, x)
    return obj


def _set(obj, kind, r=0.0, l=0.0, c=0.0, x=0.0):
    # Typed as unit STRINGS, the way a user types them in the property editor.
    obj.LoadType = kind
    obj.Resistance = "{0!r} Ohm".format(float(r))
    obj.Inductance = "{0!r} H".format(float(l))
    obj.Capacitance = "{0!r} F".format(float(c))
    obj.Reactance = "{0!r} Ohm".format(float(x))


def _deck(ana, sol, path, report=None):
    from emstudio.solvers.nec2 import writer as W

    W.write_nec(ana, sol, path, report=report)
    with open(path) as fh:
        return fh.read().splitlines()


def _worst(pairs, zfun, scale):
    """(worst |error| ohm, worst error/tolerance) of the identity
    Zin(loaded) - Zin(bare) = Z_load over ``pairs`` [(f, z0, z1)], with the
    load's L and C evaluated at omega x ``scale``."""
    worst_abs, worst_ratio = 0.0, 0.0
    for f, z0, z1 in pairs:
        err = abs((z1 - z0) - zfun(f, scale))
        # NEC prints five significant figures; both Zin carry that.
        tol = 2e-4 * (abs(z0) + abs(z1)) + 0.01
        worst_abs = max(worst_abs, err)
        worst_ratio = max(worst_ratio, err / tol)
    return worst_abs, worst_ratio


def _identity(nec, label, bare_txt, ana, sol, deck_path, zfun, keep=None):
    """|dZ - Z_L| against its tolerance at EVERY swept frequency; one check.

    ``zfun(f, scale)`` is the circuit formula with omega x ``scale`` for L and
    C; it is evaluated at THIS engine's scale (OMEGA_SCALE — nec2++ evaluates
    loads 14.55 ppm high), so the tolerance is the same on both engines.
    ``keep`` (a list) receives the [(f, z0, z1)] the check judged, for a
    caller that tests the same data under another scale.

    Reports the worst ABSOLUTE error and, separately, the worst error-to-
    tolerance ratio (the review found the old line printed the error at the
    worst RATIO and called it the worst error — 0.033 ohm quoted where the
    absolute worst was 0.424 ohm, at a 19 kohm parallel resonance).
    ⚠ The row count must equal the analysis' FrequencyPoints and be > 0:
    two empty parses would otherwise agree, vacuously, "at all 0
    frequencies".
    """
    lines = _deck(ana, sol, deck_path)
    loaded = zin_rows(nec.run(lines))
    bare = zin_rows(bare_txt)
    npts = int(ana.FrequencyPoints)
    pairs = [(f, z0, z1) for (f, z0, _i0), (f_l, z1, _i1) in zip(bare, loaded)
             if abs(f - f_l) < 1.0]
    worst_abs, worst_ratio = _worst(pairs, zfun, OMEGA_SCALE[ENGINE])
    if keep is not None:
        keep.extend(pairs)
    check("{0}: Zin(loaded) - Zin(bare) = Z_load at all {1} frequencies"
          .format(label, npts),
          npts > 0 and len(pairs) == len(bare) == len(loaded) == npts
          and worst_ratio <= 1.0,
          "worst |error| {0:.3g} ohm; worst error/tolerance {1:.2f}{2}"
          .format(worst_abs, worst_ratio,
                  "; L and C at omega x (1 + {0:.2f} ppm), {1}'s own".format(
                      (OMEGA_SCALE[ENGINE] - 1.0) * 1e6, ENGINE)
                  if OMEGA_SCALE[ENGINE] != 1.0 else ""))
    return lines


_NOTE = re.compile(
    r"Load '(?P<label>[^']*)' \((?P<type>[^)]*)\) on (?P<where>.*?): at "
    r"\((?P<x>[-0-9.e+]+), (?P<y>[-0-9.e+]+), (?P<z>[-0-9.e+]+)\) mm, .*? — "
    r"deck wire (?P<tag>\d+), segment (?P<seg>\d+), .*?; "
    r"(?P<zr>[-0-9.e+]+) (?P<sign>[+-]) j(?P<zi>[0-9.e+]+) ohm at "
    r"(?P<f>[0-9.e+]+) MHz")


def _note_of(notes, label):
    """The parsed placement note for ``label``, or None."""
    for n in notes:
        m = _NOTE.search(n)
        if m and m.group("label") == label:
            return m
    return None


# ---------------------------------------------------------------------------
# the gate
# ---------------------------------------------------------------------------
def main():
    import FreeCAD

    import emstudio
    from emstudio.setup import solvers as solver_setup

    global ENGINE
    print("tree under test: {0}".format(os.path.dirname(emstudio.__file__)))
    # The gate's own readers first: no solver, both engines' layouts, so a
    # reader that cannot read one of them fails here on EVERY machine.
    _readers()
    info = solver_setup.find_backend("nec2")
    if not info.found:
        # Asked for by hand, a missing solver is a FAILURE, not a skip.
        check("a NEC-2 engine is installed (nec2c or nec2++)", False,
              "not found")
        return _verdict()
    wd = tempfile.mkdtemp(prefix="emstudio_ldgate_")
    nec = _Nec(info.path, wd)
    try:
        # Name the engine by what it PRINTS (a bare hand whip, one run), and
        # say what the product calls the same binary — the two are
        # independent readings (the product's goes by the file's hash and
        # name, base.nec2_engine).
        from emstudio.solvers import base
        nec.run(_hand_whip([]))
        ENGINE = nec.engine
        product = base.nec2_engine(info.path, info.version)
        global PRODUCT_ENGINE
        PRODUCT_ENGINE = product
        print("engine under test: {0} — {1} (version {2!r}); the product "
              "names it {3!r}".format(ENGINE, info.path, info.version,
                                      product))
        # The product's naming must agree with the banner on WHICH engine
        # this is (nec2c, or a nec2++ — measured build or not): the product
        # decides per engine what it refuses before a run, so a binary it
        # takes for the other engine is judged by the wrong rules (review,
        # 2026-10-20: the other two NEC-2 gates checked this; this one only
        # printed it).
        check("the engine is one this gate knows, named by its own output "
              "banner (nec2c or nec2++), and the product's naming agrees "
              "with it", ENGINE in OMEGA_SCALE
              and (ENGINE == "nec2c") == (product == "nec2c"),
              "banner {0!r}, product {1!r}".format(ENGINE, product))
        if ENGINE not in OMEGA_SCALE:
            return _verdict()
        _feed_identity(nec, wd)
        _unit_slips(nec, wd)
        _whip_anchors(nec, wd)
        _readout(nec, wd)
        _placement(nec, wd)
        _line_ends_gate(nec, wd)
        _refusals(wd)
    finally:
        for d in list(FreeCAD.listDocuments()):
            if d.startswith("ldgate"):
                FreeCAD.closeDocument(d)
        shutil.rmtree(wd, ignore_errors=True)
    print("{0} runs: {1}".format(ENGINE or "engine", nec.n))
    # A stable NAME (the numbers go in the detail), so a mutation record can
    # say which run failed it. +1: this check counts itself.
    want_x, want_n = EXPECTED_EXECUTED[ENGINE], EXPECTED_NEC_RUNS[ENGINE]
    check("every check executed and every engine run made "
          "(EXPECTED_EXECUTED / EXPECTED_NEC_RUNS)",
          len(EXECUTED) + 1 == want_x and nec.n == want_n,
          "{0}: executed {1} of {2}, engine runs {3} of {4}".format(
              ENGINE, len(EXECUTED) + 1, want_x, nec.n, want_n))
    return _verdict()


def _fixture(name):
    with open(os.path.join(_DATA, name), encoding="utf-8",
              errors="replace") as fh:
        return fh.read()


def _readers():
    """0. The gate's OWN readers on both engines' real output (fixtures: no
    solver). The engine on this machine prints one layout; these files are
    the other's too, so a reader that read only one layout cannot pass on
    either machine. Values are pinned as literals copied from the rows —
    and, first, every file is proved to be what its name says: the values
    are the same on both engines, so they alone cannot show WHICH layout
    was read (READER_FIXTURES)."""
    import hashlib

    print("-- 0. the gate's own readers, on nec2c's AND nec2++'s output")
    # (0) the fixtures ARE each engine's unchanged output: banner, the
    # layout marks the reader checks below are about, and a pinned hash.
    # nec2c: the line after the STRUCTURE IMPEDANCE LOADING banner is a
    # header and the twice-loaded NOTE stands on a line of its own; nec2++:
    # a BLANK line after that banner, and the NOTE on the end of a row
    # (both measured, data/lumped_load_nec2/README.txt).
    bad = []
    for name, (eng, sha) in sorted(READER_FIXTURES.items()):
        try:
            with open(os.path.join(_DATA, name), "rb") as fh:
                raw = fh.read().replace(b"\r\n", b"\n")
        except OSError as exc:
            bad.append((name, repr(exc)))
            continue
        got = hashlib.sha256(raw).hexdigest()
        lines = raw.decode("utf-8", errors="replace").splitlines()
        k = next((i for i, l in enumerate(lines)
                  if "STRUCTURE IMPEDANCE LOADING" in l), None)
        notes = [l.strip() for l in lines if "LOADED TWICE" in l]
        marks = []
        if engine_of(raw.decode("utf-8", errors="replace")) != eng:
            marks.append("banner not {0}".format(eng))
        if k is None or len(lines) <= k + 1:
            marks.append("no loading table")
        elif (not lines[k + 1].strip()) != (eng == "nec2++"):
            marks.append("{0} line after the loading banner".format(
                "a blank" if not lines[k + 1].strip() else "a non-blank"))
        if any(n.startswith("NOTE") != (eng == "nec2c") for n in notes):
            marks.append("the LOADED TWICE note not where {0} prints "
                         "it".format(eng))
        if marks or got != sha:
            bad.append((name, marks, got[:12]))
    check("the reader fixtures are each engine's real output, unchanged: "
          "{0} files, each with its engine's banner and layout and its "
          "pinned SHA-256 (CRLF read as LF)".format(len(READER_FIXTURES)),
          len(READER_FIXTURES) == 10 and not bad, repr(bad)[:300])
    # (a) Zin: the good files (deck data/nec2_parser_nonfinite/ld0_rlc.nec,
    # 140/150/160 MHz) read exactly the printed values.
    want = {"nec2_parser_nonfinite/good_ld0_rlc_nec2c.out":
            (76.734 - 37.695j, 92.742 + 41.579j, 112.61 + 120.76j),
            "nec2_parser_nonfinite/good_ld0_rlc_nec2pp.out":
            (76.737 - 37.679j, 92.746 + 41.596j, 112.62 + 120.77j)}
    bad = []
    for name, zs in sorted(want.items()):
        try:
            rows = zin_rows(_fixture(name))
            got = [(round(f / 1e6, 6), z) for f, z, _i in rows]
        except Exception as exc:                             # noqa: BLE001
            got = repr(exc)
        if got != [(140.0, zs[0]), (150.0, zs[1]), (160.0, zs[2])]:
            bad.append((name, got))
    check("zin_rows reads both engines' layouts: Zin at 140 / 150 / 160 MHz "
          "exactly as printed (nec2c 'FREQUENCY :', nec2++ 'FREQUENCY=')",
          not bad, repr(bad)[:300])
    # (b) a NaN row is an ERROR naming the FIRST frequency, both engines
    # (nec2c "-NAN", nec2++ "NAN") — the old reader skipped it and read the
    # EN card echo as 0 + j0 at the LAST frequency.
    bad = []
    for name in ("nec2_parser_nonfinite/nan_ld1_zero_nec2c.out",
                 "nec2_parser_nonfinite/nan_ld1_zero_nec2pp.out"):
        try:
            got = "no error: {0!r}".format(zin_rows(_fixture(name))[:2])
        except RuntimeError as exc:
            got = str(exc)
        if not ("at 140 MHz" in got and "non-finite" in got):
            bad.append((name, got[:160]))
    check("zin_rows refuses a NaN input-impedance row (both engines' real "
          "NaN files): a RuntimeError naming 140 MHz, never a value",
          not bad, repr(bad)[:300])
    # (b2) the table ENDS at its first blank line: with the 140 MHz row cut
    # out of each engine's real file, the reader must say there is no row
    # at 140 MHz — not read on into the CURRENTS AND LOCATION table below
    # it, whose rows ALSO start with two integers (SEG, TAG). A reader that
    # walked past the blank took a current row there instead (and, with a
    # NaN row skipped, the old reader went on to the EN card echo).
    bad = []
    for name in ("nec2_parser_nonfinite/good_ld0_rlc_nec2c.out",
                 "nec2_parser_nonfinite/good_ld0_rlc_nec2pp.out"):
        lines = _fixture(name).splitlines()
        k = next((i for i, l in enumerate(lines)
                  if "ANTENNA INPUT PARAMETERS" in l), None)
        # banner, two header lines, then the row (both layouts, measured) —
        # and it must BE a row, or the fixture is not what this assumes
        cut_ok = (k is not None and len(lines) > k + 4
                  and lines[k + 3].split()[:2] == ["1", "11"]
                  and not lines[k + 4].strip())
        try:
            got = "no error: {0!r}".format(zin_rows("\n".join(
                lines[:k + 3] + lines[k + 4:]))[:1]) if cut_ok else \
                "the fixture's 140 MHz table is not banner/headers/row/blank"
        except RuntimeError as exc:
            got = str(exc)
        if not (cut_ok and "no input-impedance row at 140 MHz" in got):
            bad.append((name, got[:160]))
    check("zin_rows ends a table at its first blank line: the 140 MHz row cut "
          "out of both engines' real files is 'no input-impedance row at 140 "
          "MHz', never a row of the CURRENTS table below it",
          not bad, repr(bad)[:300])
    # (c) the loading table, one row, both layouts (nec2++: blank lines
    # around the headers).
    bad = []
    for name in ("nec2_parser_nonfinite/good_ld0_rlc_nec2c.out",
                 "nec2_parser_nonfinite/good_ld0_rlc_nec2pp.out"):
        try:
            rows = loading_table(_fixture(name))
            got = [(r["tag"], r["frm"], r["thru"], r["type"], r["r"], r["l"],
                    r["c"], r["note"]) for r in rows]
        except Exception as exc:                             # noqa: BLE001
            got = repr(exc)
        if got != [(1, 11, 11, "SERIES", 10.0, 5e-08, 2e-11, "")]:
            bad.append((name, got))
    check("loading_table reads both layouts: one SERIES row, tag 1 segment "
          "11, 10 ohm + 50 nH + 20 pF, no note", not bad, repr(bad)[:300])
    # (d) two loads on one segment: nec2c prints the NOTE on its own line,
    # nec2++ on the end of the last row — the old reader read that row's
    # type as "IMPEDANCES ADDED". The reader must give the same rows AND the
    # note from both.
    twice = "NOTE, SOME OF THE ABOVE SEGMENTS HAVE BEEN LOADED TWICE - " \
            "IMPEDANCES ADDED"
    for stem, rows_want in (
            ("twice", [(1, 11, 11, "SERIES", 10.0, 5e-08, 0.0, 0.0),
                       (1, 11, 11, "FIXED IMPEDANCE", 0.0, 0.0, 25.0,
                        -40.0)]),
            ("ld5_ld0", [(1, 0, 0, "WIRE", 0.0, 0.0, 0.0, 5.8e7),
                         (1, 11, 11, "SERIES", 10.0, 5e-08, 2e-11, 0.0)])):
        bad = []
        for eng in ("nec2c", "nec2pp"):
            name = "lumped_load_nec2/{0}_{1}.out".format(stem, eng)
            try:
                rows = loading_table(_fixture(name))
                if stem == "twice":
                    got = [(r["tag"], r["frm"], r["thru"], r["type"], r["r"],
                            r["l"], r["zr"], r["zi"]) for r in rows]
                else:
                    got = [(r["tag"], r["frm"], r["thru"], r["type"], r["r"],
                            r["l"], r["c"], r["sigma"]) for r in rows]
                notes = [r["note"] for r in rows]
            except Exception as exc:                         # noqa: BLE001
                got, notes = repr(exc), []
            if got != rows_want or notes != ["", twice]:
                bad.append((name, got, notes))
        check("loading_table, {0}: both layouts give {1} and the 'LOADED "
              "TWICE - IMPEDANCES ADDED' note on the last row (nec2c: a line "
              "of its own; nec2++: the row's own line)".format(
                  "two loads on segment 11" if stem == "twice"
                  else "LD 5 then LD 0",
                  " + ".join(w[3] for w in rows_want)),
              not bad, repr(bad)[:300])
    # (e) the NETWORK DATA table (2026-10-25, section 11's card-order and
    # curved-end checks read it): the product's Conductor LPDA deck with a
    # load on a line end (data/lumped_load_nec2/lpda_order.nec), on both
    # engines. Six CROSSED lines at ABSOLUTE segment numbers, which this
    # file's _abs_to_local must turn back into the TL cards' (tag, segment)
    # — and the same files' loading table: seven WIRE rows (one LD 5 per
    # element) and the line-end load, with the twice-loaded note.
    net_want = [(7, 59, 6, 53, "CROSSED"), (6, 53, 5, 46, "CROSSED"),
                (5, 46, 4, 38, "CROSSED"), (4, 38, 3, 29, "CROSSED"),
                (3, 29, 2, 19, "CROSSED"), (2, 19, 1, 7, "CROSSED")]
    deck = _fixture("lumped_load_nec2/lpda_order.nec").splitlines()
    amap = _abs_to_local(deck)
    bad = []
    for eng in ("nec2c", "nec2pp"):
        name = "lumped_load_nec2/lpda_order_{0}.out".format(eng)
        try:
            txt = _fixture(name)
            net = network_rows(txt)
            rows = [(r["tag"], r["frm"], r["type"], r["sigma"], r["r"],
                     r["l"]) for r in loading_table(txt)]
            notes = [r["note"] for r in loading_table(txt)]
        except Exception as exc:                             # noqa: BLE001
            net, rows, notes = repr(exc), [], []
        if (net != net_want
                or [(amap.get(r[1]), amap.get(r[3])) for r in net]
                != _tl_card_ends(deck)
                or rows != [(t, 0, "WIRE", 5.8e7, 0.0, 0.0)
                            for t in range(1, 8)]
                + [(4, 5, "SERIES", 0.0, 5.0, 1e-7)]
                or notes != [""] * 7 + [twice]):
            bad.append((name, net, rows))
    check("network_rows reads both engines' NETWORK DATA: the six CROSSED "
          "lines at absolute segments, mapped back onto the deck's TL "
          "cards; and their loading table: seven WIRE rows, the line-end "
          "SERIES load, 'LOADED TWICE'", not bad, repr(bad)[:300])


def _feed_identity(nec, wd):
    """Anchor 1 + the product path's run notes."""
    import FreeCAD

    from emstudio.solvers import nec2
    from emstudio.templates import dipole

    print("-- 1. series identity at the feed (dipole, 200-400 MHz)")
    doc = FreeCAD.newDocument("ldgate_dipole")
    ana = dipole.makeDipole(doc, f0_hz=300e6, wire_radius_mm=2.0)
    ana.FrequencyPoints = 11
    sol = _solver_of(ana)
    wire = doc.getObject("DipoleWire")
    bare = nec.run(_deck(ana, sol, os.path.join(wd, "dip_bare.nec")))
    ld = _load(doc, ana, (wire, "Edge1"))
    cases = [
        ("Series R-L-C", dict(r=12.0, l=47e-9, c=10e-12),
         lambda f, s: z_series(12.0, 47e-9, 10e-12, f, s)),
        # resonant at 356 MHz, inside the band: Z swings through 800 ohm
        ("Parallel R-L-C", dict(r=800.0, l=100e-9, c=2e-12),
         lambda f, s: z_parallel(800.0, 100e-9, 2e-12, f, s)),
        ("Fixed R + jX", dict(r=25.0, x=-40.0), lambda f, s: complex(25.0, -40.0)),
        # zero-means-absent, both ways round: series C = 0 is a SHORT ...
        ("Series R-L-C", dict(r=5.0, l=30e-9), lambda f, s: z_series(5.0, 30e-9, 0, f, s)),
        # ... and a parallel R = 0 is an OPEN branch (pure L || C)
        ("Parallel R-L-C", dict(l=200e-9, c=1e-12),
         lambda f, s: z_parallel(0.0, 200e-9, 1e-12, f, s)),
    ]
    trap = []
    for i, (kind, vals, zf) in enumerate(cases):
        _set(ld, kind, **vals)
        _identity(nec, "{0} {1}".format(kind, sorted(vals.items())), bare,
                  ana, sol, os.path.join(wd, "dip_{0}.nec".format(i)), zf,
                  keep=trap if i == len(cases) - 1 else None)

    # The lossless trap (the last case: 200 nH || 1 pF, resonant at 356 MHz
    # in the band) is the one load where nec2++'s 14.55 ppm shows: measured
    # on the VM with omega taken as 2*pi*f, it missed by 24.4 ohm, 6.26 x
    # its tolerance. So the identity above uses each engine's own omega —
    # and this check proves that is a MEASURED property of the engine, not
    # an assumption: the offset FITTED from the trap's own residuals must
    # land on this engine's figure, and the other engine's figure must miss.
    # (Without it, an OMEGA_SCALE table with both engines at 1.0 — or both at
    # nec2++'s — would leave the L || C case as the only witness.)
    lc = cases[-1][2]
    own = (OMEGA_SCALE[ENGINE] - 1.0) * 1e6
    other_eng = [e for e in OMEGA_SCALE if e != ENGINE][0]
    fit = min((_worst(trap, lc, 1.0 + k * 1e-8)[1], k / 100.0)
              for k in range(-6000, 6001))[1]       # -60 .. +60 ppm, 0.01 ppm
    alt = _worst(trap, lc, OMEGA_SCALE[other_eng])[1]
    check("the lossless L || C trap measures the engine's omega offset: "
          "fitted from its residuals {0:+.2f} ppm, {1}'s figure {2:+.2f} ppm "
          "(within {3} ppm), and {4}'s figure ({5:+.2f} ppm) puts the "
          "identity {6:.1f} x outside its tolerance (> 2)".format(
              fit, ENGINE, own, OMEGA_FIT_TOL_PPM, other_eng,
              (OMEGA_SCALE[other_eng] - 1.0) * 1e6, alt),
          len(trap) == int(ana.FrequencyPoints) > 0
          and abs(fit - own) <= OMEGA_FIT_TOL_PPM and alt > 2.0,
          "{0} frequencies".format(len(trap)))

    # The PRODUCT path (runner.run) must say where the load went, beside the
    # numbers it changed: the results pane shows meta["notes"]. Checked for
    # its CONTENT against this file's own numbers, not its presence — the
    # manual tells users to check the placement from this line (review).
    _set(ld, "Series R-L-C", r=12.0, l=47e-9, c=10e-12)
    res = nec2.run(ana, sol, workdir=os.path.join(wd, "run_dip"))
    notes = res.meta.get("notes") or []
    m = _note_of(notes, ld.Label)
    bare_lines = _deck(ana, sol, os.path.join(wd, "dip_n.nec"))
    own = min(gw_segments(bare_lines), key=lambda t: math.dist(t[2], (0, 0, 0)))
    ok = m is not None
    if ok:
        f_n = float(m.group("f")) * 1e6
        z_n = complex(float(m.group("zr")), (-1 if m.group("sign") == "-"
                                             else 1) * float(m.group("zi")))
        z_w = z_series(12.0, 47e-9, 10e-12, f_n)
        at = tuple(float(m.group(k)) / 1e3 for k in "xyz")
        ok = ("FEED segment" in m.group(0)
              and (int(m.group("tag")), int(m.group("seg"))) == own[:2]
              and math.dist(at, own[2]) < 1e-6
              and abs(f_n - 300e6) < 1.0
              and abs(z_n - z_w) <= 1e-3 * abs(z_w)
              and m.group("where") == "'Dipole Wire' Edge1")
    check("runner.run's note: the feed segment THIS file locates, its "
          "position in mm, and Z_load at mid-band from the circuit formula",
          ok, repr(notes)[:240])
    from emstudio.solvers.nec2 import writer as W
    rep = {}
    _set(ld, "Fixed R + jX", r=25.0, x=-40.0)
    _deck(ana, sol, os.path.join(wd, "dip_fx.nec"), report=rep)
    fx = W.load_notes(rep["loads"], (200e6, 400e6, 11))
    check("a Fixed R + jX load on an 11-point sweep is noted as the SAME "
          "impedance at every frequency",
          any("SAME impedance at every one of the 11" in n for n in fx),
          repr(fx)[:200])
    # FreeCAD reads "1 \u03a9" ASSIGNED in a script (obj.Resistance =
    # "1 \u03a9") as a plain number in INTERNAL units (1e-6 ohm) without
    # complaint; the note must catch what that produces. (The property
    # editor refuses the symbol instead — measured 2026-10-20.)
    _set(ld, "Series R-L-C", r=1e-6)
    rep = {}
    _deck(ana, sol, os.path.join(wd, "dip_tiny.nec"), report=rep)
    tiny = W.load_notes(rep["loads"], (200e6, 400e6, 11))
    probe = FreeCAD.Units.Quantity("1 \u03a9")
    print("  (FreeCAD reads '1 \\u03a9' as unit type {0!r} — the trap the note "
          "guards)".format(probe.Unit.Type))
    check("a load of 1e-6 ohm (what '1 Omega' assigned in a script "
          "becomes) is noted as a probable unit slip",
          any("check its units" in n for n in tiny), repr(tiny)[:200])
    check("the product run's Zin carries the load (identity at 300 MHz)",
          abs((complex(res.zin[5]) - zin_rows(bare)[5][1])
              - z_series(12.0, 47e-9, 10e-12, res.freq[5],
                         OMEGA_SCALE[ENGINE])) < 0.05,
          "f {0:.6g} MHz".format(res.freq[5] / 1e6))
    FreeCAD.closeDocument(doc.Name)


#: The 100 kHz mast tutorial's coil (0.9073 mH resonates the shipped
#: monopole_vlf_100kHz example) and its loss, 570.1 / 200 ohm (Q = 200).
VLF_L = 0.9073e-3
VLF_R = 2.85
VLF_F0 = 100e3


def _slip_notes(notes):
    """The unit-slip notes among ``notes`` (the per-field ones end in the
    phrase the manual tells users to look for)."""
    return [n for n in notes if "check its units" in n]


def _unit_slips(nec, wd):
    """9b. The unit-slip note, FIELD by field (2026-10-20).

    The note used to judge the load's WHOLE impedance at mid-band, so a coil
    loss given as 2.85 with no unit (2.85e-06 ohm) beside a real 0.9073 mH
    coil — the 100 kHz mast's own numbers — said nothing, and a correctly
    typed series L-C resonant at mid-band was told to check its units. The
    values are set HERE the way a script sets them (property assignment of
    a string or a plain number: what FreeCAD really does with "2.85 Ω"
    is part of what is checked), on a COPY of the shipped example.
    """
    import FreeCAD

    from emstudio.objects import load as LD
    from emstudio.solvers import nec2
    from emstudio.solvers.nec2 import writer as W

    print("-- 9b. the unit-slip note, field by field (the 100 kHz mast)")
    src = os.path.join(_ROOT, "examples", "monopole_vlf_100kHz.FCStd")
    cp = os.path.join(wd, "ldgate_vlf.FCStd")     # 'ldgate*': closed by main
    shutil.copy(src, cp)
    doc = FreeCAD.openDocument(cp)
    ana = [o for o in doc.Objects
           if getattr(o, "EMStudioType", "") == "EMStudio::Analysis"][0]
    sol = _solver_of(ana)
    load = LD.makeLumpedLoad(doc, ana,
                             references=[(doc.getObject("MonopoleWire"),
                                          "Edge1")])
    zero = {"Resistance": "0 Ohm", "Inductance": "0 H",
            "Capacitance": "0 F", "Reactance": "0 Ohm"}

    def notes_for(kind, tag, **vals):
        """(LD card, every note, the unit-slip notes, the load's report dict,
        the sweep) with ``vals`` ASSIGNED to the load's properties as given
        (strings or plain numbers)."""
        load.LoadType = kind
        # Every field back to 0 first: the writer REFUSES a value left on a
        # field the new type does not use (X on an R-L-C, L on a Fixed), so
        # a case would otherwise fail on the previous case's leftovers.
        for p, v in zero.items():
            setattr(load, p, v)
        for p, v in vals.items():
            setattr(load, p, v)
        doc.recompute()
        rep = {}
        _p, sweep, _z0 = W.write_nec(ana, sol, os.path.join(
            wd, "vlf_{0}.nec".format(tag)), report=rep)
        notes = W.load_notes(rep["loads"], sweep)
        return (rep["loads"][0]["card"], notes, _slip_notes(notes),
                rep["loads"][0], sweep)

    # (a) THE finding: the coil-loss R given with the Omega symbol, beside
    # the real coil. The card must show FreeCAD's own reading of it — that is
    # the premise the note rests on — and the note must name the field.
    card, notes, slips, _ld, _sw = notes_for("Series R-L-C", "omega",
                                   Resistance="2.85 Ω",
                                   Inductance="0.9073 mH")
    # Pinned on purpose: if a FreeCAD release ever reads the symbol, this
    # fails and says the note's explanation (and the manual's) went stale —
    # rather than the note quietly describing a slip that no longer happens.
    r_card = float(card.split(",")[4]) if card.startswith("LD 0,") else None
    check("FreeCAD still reads '2.85 Ω' as 2.85e-06 ohm (the slip the "
          "note exists for)", r_card is not None
          and abs(r_card / 2.85e-6 - 1.0) < 1e-6, card)
    # The note must also name THIS load by its label (review round: with one
    # load in every case, a note carrying the load's type instead, or every
    # load's slips taken from the first load, read perfectly — (b2) has two).
    # Second review round: the note also names the property EDITOR's route
    # to the same number (a bare 2.85 typed while the field shows FreeCAD's
    # internal unit, under any unit system but Standard and MKS), with the
    # unit string the user sees — (f3) checks that string against FreeCAD.
    check("an R of 2.85e-06 ohm beside a real 0.9073 mH coil gets ONE unit "
          "note, naming the load and Resistance, the 2.85 that was given, "
          "the editor's internal-unit route and the fix '2.85 Ohm' — and "
          "not the coil",
          len(slips) == 1
          and slips[0].startswith("Load '{0}': its Resistance is only "
                                  "2.85e-06 ohm".format(load.Label))
          and "2.85 of FreeCAD's internal unit (1e-06 ohm)" in slips[0]
          and ("or of 2.85 typed into the property editor while the field "
               "shows the internal unit, mm^2*kg/(s^3*A^2)") in slips[0]
          and "Type the unit: '2.85 Ohm'." in slips[0]
          and "Inductance" not in slips[0],
          repr(slips)[:300])

    # (b) the PRODUCT path carries it to the results pane (meta["notes"]).
    # Checked word for word and by POSITION (right after its own placement
    # note): a runner that filtered or reordered notes would leave
    # load_notes' own output looking perfect.
    res = nec2.run(ana, sol, workdir=os.path.join(wd, "run_vlf"))
    rn = res.meta.get("notes") or []
    check("runner.run: meta['notes'] holds the placement note, then the "
          "Resistance note, word for word load_notes'",
          len(slips) == 1 and slips[0] in rn
          and rn.index(slips[0]) == rn.index(notes[0]) + 1, repr(rn)[:300])

    # (b2) WHICH load a note names (review round). Two loads' REAL reports —
    # the same load written twice under two labels, once slipped and once
    # typed right — through load_notes together, the sound one FIRST: a note
    # labelled with something else (the load's type), or every load judged
    # by the first load's values, gives no note or the wrong name here,
    # while every one-load case above still reads perfectly. A user with two
    # loads would otherwise go and fix the wrong one.
    label0 = load.Label
    load.Label = "Ldgate slipped"
    _c, _n, _s, ld_bad, sweep2 = notes_for(
        "Series R-L-C", "two_bad", Resistance=VLF_R, Inductance="0.9073 mH")
    load.Label = "Ldgate sound"
    _c, _n, _s, ld_ok, _sw = notes_for(
        "Series R-L-C", "two_ok", Resistance="2.85 Ohm",
        Inductance="0.9073 mH")
    load.Label = label0
    two = _slip_notes(W.load_notes([ld_ok, ld_bad], sweep2))
    check("two loads, the sound one first: ONE unit note, and it names the "
          "slipped load ('Ldgate slipped'), not the sound one",
          len(two) == 1 and two[0].startswith(
              "Load 'Ldgate slipped': its Resistance is only 2.85e-06 ohm"),
          repr(two)[:300])

    # (c) nothing to say when it is typed right — including the series L-C
    # resonant exactly at mid-band (0 + j0 ohm), which the whole-load rule
    # told to "check its units". A false alarm is not free: a note that cries
    # wolf on sound loads teaches users to skip it. The placement note must
    # still be there, or "no unit note" could pass on an empty list.
    c_res = 1.0 / ((2.0 * math.pi * VLF_F0) ** 2 * VLF_L)
    quiet = []
    for kind, tag, vals in (
            ("Series R-L-C", "ok_rl",
             dict(Resistance="2.85 Ohm", Inductance="0.9073 mH")),
            ("Series R-L-C", "ok_lc",
             dict(Inductance="0.9073 mH",
                  Capacitance="{0!r} F".format(c_res))),
            ("Parallel R-L-C", "ok_par",
             dict(Resistance="5000 Ohm", Inductance="0.9073 mH",
                  Capacitance="2790 pF")),
            ("Fixed R + jX", "ok_fx",
             dict(Resistance="50 Ohm", Reactance="-40 Ohm")),
            # A measured, near-resistive termination (a VNA reading): its
            # small POSITIVE X is sound. The first review round judged a
            # positive X at the series-coil line (0.1 ohm), so this got a
            # note whose fix was '50000 Ohm' — a millionfold-wrong value
            # (second review round; an X is judged at 1 mohm now).
            ("Fixed R + jX", "ok_fx_vna",
             dict(Resistance="50.2 Ohm", Reactance="0.05 Ohm"))):
        _c, n_all, s, _ld, _sw = notes_for(kind, tag, **vals)
        quiet.append((tag, len(s), _note_of(n_all, load.Label) is not None))
    check("typed with units (R-L, a series L-C resonant AT mid-band, a "
          "parallel choke, Fixed R + jX, a measured 50.2 + j0.05 ohm "
          "termination): a placement note and no unit note",
          all(n == 0 and placed for _t, n, placed in quiet), repr(quiet))

    # (d) every kind, and the parallel-branch role, each named in its note.
    # The plain floats (3000.0, VLF_L, 5000.0...) are what a script assigns
    # without a unit; FreeCAD takes them in its internal unit, which IS the
    # slip. Each phrase is the part of the note a user acts on; the second
    # tuple is what must NOT be said. The reactance and frequency an L or C
    # note prints are computed HERE from the mast's mid-band and the slipped
    # value (review round: printing the threshold instead, kHz labelled MHz,
    # or judging at the sweep's start all passed while the note quoted a
    # number that was not the element's).
    w0 = 2.0 * math.pi * VLF_F0
    at = " at {0:.6g} MHz".format(VLF_F0 / 1e6)
    cases = (
        ("C", "Series R-L-C", dict(Inductance="0.9073 mH", Capacitance=3000.0),
         ("its Capacitance is 3e+09 F",
          "only {0:.3g} ohm of reactance{1}".format(1.0 / (w0 * 3e9), at),
          "a short, the same as none (C = 0)",
          "3000 of FreeCAD's internal unit (1e+06 F)"), ()),
        ("L", "Series R-L-C", dict(Resistance="2.85 Ohm",
                                   Inductance=VLF_L),
         ("its Inductance is 9.073e-10 H",
          "only {0:.3g} ohm{1}".format(w0 * VLF_L * 1e-6, at),
          "adds next to nothing in series",
          "0.0009073 of FreeCAD's internal unit (1e-06 H)",
          "0.9073 typed into the property editor while the field shows nH "
          "(0.0009073 while it shows the internal unit, mm^2*kg/(s^2*A^2))"),
         ()),
        # The Greek small letter mu (U+03BC, written as an escape so it
        # cannot be mistaken for the micro sign) before F: FreeCAD drops it
        # in a script, so '47 μF' is 47 internal units, 4.7e+07 F — and the
        # note must name that route (second review round). If a FreeCAD
        # release starts reading it, this case gets NO note and fails,
        # saying the note's explanation went stale.
        ("C as '47 \u03bcF' (Greek mu)", "Series R-L-C",
         dict(Inductance="0.9073 mH", Capacitance="47 \u03bcF"),
         ("its Capacitance is 4.7e+07 F",
          "obj.Capacitance = 47 or = '47 \u03bcF' (the Greek letter mu, "
          "which FreeCAD does not read before F)",
          "a short, the same as none (C = 0)"), ()),
        ("X", "Fixed R + jX", dict(Resistance="50 Ohm",
                                   Reactance="-40 Ω"),
         ("its Reactance is -4e-05 ohm",
          "obj.Reactance = -40 or = '-40 Ω'",
          "Type the unit: '-40 Ohm'."), ("kOhm",)),
        # Fixed R: the slip the per-field rule exists for, on the other type
        # (review round: a Fixed load's R was never judged by any check).
        ("Fixed R", "Fixed R + jX", dict(Resistance=50.0,
                                         Reactance="-40 Ohm"),
         ("its Resistance is only 5e-05 ohm",
          "which adds next to nothing in series",
          "Type the unit: '50 Ohm'."), ("its Reactance", "kOhm")),
        ("parallel R", "Parallel R-L-C",
         dict(Resistance=5000.0, Inductance="0.9073 mH",
              Capacitance="2790 pF"),
         ("its Resistance is only 0.005 ohm",
          "a parallel branch that small shunts the rest of the load",
          "'5000 Ohm' (or '5 kOhm')"), ()),
        # A slipped L or C BRANCH beside a sound R (second review round: the
        # branch wording was checked on an R only, so a slipped choke L could
        # be told it "adds next to nothing in series" — the opposite of what
        # a branch that small does — with every check green).
        ("parallel L", "Parallel R-L-C",
         dict(Resistance="5000 Ohm", Inductance=VLF_L),
         ("its Inductance is 9.073e-10 H",
          "only {0:.3g} ohm{1}".format(w0 * VLF_L * 1e-6, at),
          "a parallel branch that small shunts the rest of the load"),
         ("adds next to nothing", "a short")),
        ("parallel C", "Parallel R-L-C",
         dict(Resistance="5000 Ohm", Capacitance=100.0),
         ("its Capacitance is 1e+08 F",
          "a parallel branch that small shunts the rest of the load",
          "100 of FreeCAD's internal unit (1e+06 F)"),
         ("adds next to nothing", "(C = 0)", "the load adds nothing")),
        # A Parallel load whose ONLY branch is C: judged as series, but its
        # "C = 0" is an open (an absent branch), so the series wording
        # "(C = 0)" would be false there (review round).
        ("lone parallel C", "Parallel R-L-C", dict(Capacitance=100.0),
         ("its Capacitance is 1e+08 F",
          "a capacitor that large is a short, so the load adds nothing",
          "100 of FreeCAD's internal unit (1e+06 F)"),
         ("(C = 0)", "shunts")),
    )
    for tag, kind, vals, phrases, never in cases:
        _c, _n, s, _ld, _sw = notes_for(
            kind, "slip_" + tag.replace(" ", "_"), **vals)
        check("{0} slipped ({1}): ONE unit note, naming the field".format(
            tag, kind), len(s) == 1 and all(p in s[0] for p in phrases)
            and not any(p in s[0] for p in never), repr(s)[:300])

    # (d2) TWO slipped fields of one load: two notes, in field order (second
    # review round). Every case above slips ONE field, so a writer that
    # reported only a load's first slip passed the whole gate — yet a script
    # that assigns bare numbers slips them ALL (so does the property editor
    # under any unit system but Standard and MKS). The series case also pins
    # the number the note quotes at the LD card's nine figures: at six, a
    # script's 2.85432109 came back as '2.85432' (in its quoted line and in
    # the fix), matching neither what was written nor what was meant.
    for tag, kind, vals, firsts in (
            ("series R + L", "Series R-L-C",
             dict(Resistance=2.85432109, Inductance=VLF_L),
             (("its Resistance is only",
               "obj.Resistance = 2.85432109 or",
               "Type the unit: '2.85432109 Ohm'."),
              ("its Inductance is 9.073e-10 H",))),
            ("Fixed R + X", "Fixed R + jX",
             dict(Resistance=50.0, Reactance=-40.0),
             (("its Resistance is only 5e-05 ohm",
               "Type the unit: '50 Ohm'."),
              ("its Reactance is -4e-05 ohm",
               "Type the unit: '-40 Ohm'.")))):
        _c, _n, s, _ld, _sw = notes_for(kind, "two_" + tag.split()[0], **vals)
        check("{0} both slipped ({1}): TWO unit notes, one per field, in "
              "field order".format(tag, kind),
              len(s) == 2 and all(
                  n.startswith("Load '{0}': ".format(load.Label))
                  and all(p in n for p in want)
                  for n, want in zip(s, firsts)), repr(s)[:400])
    FreeCAD.closeDocument(doc.Name)

    # (e) the thresholds and roles, at their edges, on load_unit_slips
    # itself: 0.9 / 1.1 of each threshold, for each formula and each role
    # (|R|, |X| of either sign, wL, 1/wC; series, a series L, branch, lone
    # branch). A pair either side of each edge is what tells "wL" from "L"
    # or "f*L" (both still put a value under the line, but not 1.1 of it),
    # and abs(X) from -X; the constants are also pinned by value, because
    # the docs quote 1 mOhm, 0.1 Ohm and 1 Ohm. First review round: the
    # branch threshold was pinned for R only, |X| only below its line, a
    # Fixed R not at all, and the inductive threshold did not exist (a 24 kHz
    # loading coil slipped to nH, the motivating case, is pinned here).
    # Second review round: a POSITIVE X left the 0.1 ohm line (an Ohm field;
    # a measured termination's +j0.05 was told to type '50000 Ohm'), so it is
    # pinned either side of 1 mohm and as quiet at 0.09 ohm; and the LONE
    # parallel branch had no case above its line (judging a lone L or C
    # against 1 ohm, or a lone C against 1e-12 ohm, passed every check) —
    # each lone field now sits either side of its line, and a lone L and C
    # at 0.5 ohm, where a 1 ohm branch line would call them slips.

    def fields(kind, r=0.0, l=0.0, c=0.0, x=0.0, f=VLF_F0):
        ld = {"type": kind, "r": r, "l": l, "c": c, "x": x}
        return [(s["field"], s["branch"])
                for s in W.load_unit_slips(ld, f)]

    lim, ilim, blim = (W.LOAD_TINY_OHM, W.LOAD_TINY_INDUCTIVE_OHM,
                       W.LOAD_TINY_BRANCH_OHM)
    # A VLF loading coil: 15.75 mH, the coil that would tune the 100 kHz
    # mast at 24 kHz IF its antenna were the pure C that resonates with
    # 0.9073 mH at 100 kHz. (It is not: run at 24 kHz the bare mast is
    # about -j2816 ohm, which takes about 18.7 mH — second review round; the
    # case only needs a coil above 1 kohm.) 15.75 mH is 2.4 kohm at 24 kHz,
    # so its millionfold slip (15.75 nH, 2.4 mohm) passed the 1 mohm line.
    f24 = 24e3
    l24 = 1.0 / ((2.0 * math.pi * f24) ** 2
                 * (1.0 / ((2.0 * math.pi * VLF_F0) ** 2 * VLF_L)))
    edge = [
        ("series R 0.9 mohm", fields("Series R-L-C", r=0.9 * lim),
         [("Resistance", False)]),
        ("series R 1.1 mohm", fields("Series R-L-C", r=1.1 * lim), []),
        ("series wL 0.09 ohm", fields("Series R-L-C", l=0.9 * ilim / w0),
         [("Inductance", False)]),
        ("series wL 0.11 ohm", fields("Series R-L-C", l=1.1 * ilim / w0), []),
        ("24 kHz loading coil 15.75 mH slipped to nH (2.4 mohm)",
         fields("Series R-L-C", r=11.88, l=l24 * 1e-6, f=f24),
         [("Inductance", False)]),
        ("24 kHz loading coil 15.75 mH typed right",
         fields("Series R-L-C", r=11.88, l=l24, f=f24), []),
        ("series 1/wC 0.9 mohm",
         fields("Series R-L-C", c=1.0 / (0.9 * lim * w0)),
         [("Capacitance", False)]),
        ("series 1/wC 1.1 mohm",
         fields("Series R-L-C", c=1.0 / (1.1 * lim * w0)), []),
        ("Fixed R 0.9 mohm", fields("Fixed R + jX", r=0.9 * lim, x=-40.0),
         [("Resistance", False)]),
        ("Fixed R 1.1 mohm", fields("Fixed R + jX", r=1.1 * lim, x=-40.0),
         []),
        ("Fixed X -0.9 mohm (capacitive)",
         fields("Fixed R + jX", r=50.0, x=-0.9 * lim),
         [("Reactance", False)]),
        ("Fixed X -1.1 mohm (capacitive)",
         fields("Fixed R + jX", r=50.0, x=-1.1 * lim), []),
        ("Fixed X +0.9 mohm (inductive)",
         fields("Fixed R + jX", r=50.0, x=0.9 * lim),
         [("Reactance", False)]),
        ("Fixed X +1.1 mohm (inductive)",
         fields("Fixed R + jX", r=50.0, x=1.1 * lim), []),
        ("Fixed X +0.09 ohm (a measured termination's, not the L line)",
         fields("Fixed R + jX", r=50.0, x=0.9 * ilim), []),
        ("parallel branch R 0.9 ohm beside L",
         fields("Parallel R-L-C", r=0.9 * blim, l=VLF_L),
         [("Resistance", True)]),
        ("parallel branch R 1.1 ohm beside L",
         fields("Parallel R-L-C", r=1.1 * blim, l=VLF_L), []),
        ("parallel branch wL 0.9 ohm beside R",
         fields("Parallel R-L-C", r=5000.0, l=0.9 * blim / w0),
         [("Inductance", True)]),
        ("parallel branch wL 1.1 ohm beside R",
         fields("Parallel R-L-C", r=5000.0, l=1.1 * blim / w0), []),
        ("parallel branch 1/wC 0.9 ohm beside R",
         fields("Parallel R-L-C", r=5000.0, c=1.0 / (0.9 * blim * w0)),
         [("Capacitance", True)]),
        ("parallel branch 1/wC 1.1 ohm beside R",
         fields("Parallel R-L-C", r=5000.0, c=1.0 / (1.1 * blim * w0)), []),
        ("parallel R ALONE at 0.5 ohm (it adds in series)",
         fields("Parallel R-L-C", r=0.5), []),
        ("parallel R ALONE at 0.9 mohm",
         fields("Parallel R-L-C", r=0.9 * lim), [("Resistance", False)]),
        ("parallel R ALONE at 1.1 mohm",
         fields("Parallel R-L-C", r=1.1 * lim), []),
        ("parallel L ALONE at wL 0.09 ohm (a series L)",
         fields("Parallel R-L-C", l=0.9 * ilim / w0),
         [("Inductance", False)]),
        ("parallel L ALONE at wL 0.11 ohm",
         fields("Parallel R-L-C", l=1.1 * ilim / w0), []),
        ("parallel L ALONE at wL 0.5 ohm (under a branch's 1 ohm)",
         fields("Parallel R-L-C", l=0.5 / w0), []),
        ("parallel C ALONE at 1/wC 0.9 mohm",
         fields("Parallel R-L-C", c=1.0 / (0.9 * lim * w0)),
         [("Capacitance", False)]),
        ("parallel C ALONE at 1/wC 1.1 mohm",
         fields("Parallel R-L-C", c=1.0 / (1.1 * lim * w0)), []),
        ("parallel C ALONE at 1/wC 0.5 ohm (under a branch's 1 ohm)",
         fields("Parallel R-L-C", c=1.0 / (0.5 * w0)), []),
    ]
    bad = [(name, got, want) for name, got, want in edge if got != want]
    check("thresholds at 0.9x / 1.1x: {0} mohm in series (|R|, 1/wC, a "
          "Fixed R, |X| of either sign), {1} ohm for a series L (wL; a "
          "24 kHz loading coil slipped to nH), {2} ohm for a parallel branch "
          "beside another (R, wL, 1/wC), a lone parallel branch's R, wL and "
          "1/wC judged as series ({3} cases)".format(
              lim * 1e3, ilim, blim, len(edge)),
          lim == 1e-3 and ilim == 0.1 and blim == 1.0 and not bad,
          repr(bad)[:300])

    # (f) the internal units the note quotes ARE FreeCAD's: a plain 1.0
    # assigned to each field, read back in SI. The note tells the user which
    # number they gave by dividing by this table; a wrong entry would send
    # them hunting for a number they never typed.
    doc = FreeCAD.newDocument("ldgate_units")
    probe = LD.makeLumpedLoad(doc, None)
    si = {"Resistance": "Ohm", "Inductance": "H", "Capacitance": "F",
          "Reactance": "Ohm"}
    got = {}
    for p, u in si.items():
        setattr(probe, p, 1.0)
        got[p] = float(getattr(probe, p).getValueAs(u))
    table = W._LOAD_FC_INTERNAL_SI
    check("the note's internal units match FreeCAD's own reading of a plain "
          "1.0 in each field (R, X, L 1e-6; C 1e+6)",
          set(table) == set(si) and all(
              abs(got[p] / table[p] - 1.0) < 1e-9 for p in si), repr(got))
    FreeCAD.closeDocument(doc.Name)

    # (f2) the unit SYSTEMS behind the docs' property-editor advice (review
    # round), pinned the way (a) pins the script premise: the editor shows a
    # field in FreeCAD's preferred unit for its value, and a bare number
    # takes that unit. Under the default unit system (Standard; MKS alike
    # for an empty field) an empty Inductance shows nH, Capacitance pF and
    # Resistance Ohm — the manual's "0.9073 meant as mH becomes 0.9073 nH"
    # and the note's "while the field shows nH" rest on it; under every
    # OTHER unit system the fields show FreeCAD's internal unit, so a bare
    # number there is what a script makes of it (the millionfold slip for R,
    # X and C; for L the internal unit is uH). What a bare number typed
    # there BECOMES is not read here — it was measured in the real Property
    # view (0.21.2, US customary, second review round; build-log fixup-r2/);
    # this pins only the display it rests on. A FreeCAD release that
    # changes either fails here and says the advice went stale. The unit
    # system is process-global: set by index and restored, whatever it was.
    U = FreeCAD.Units
    # By DESCRIPTION, what Preferences lists ("Standard (mm, kg, s, ...)"):
    # 1.1's bare listSchemas() gives internal names ("Internal" for index 0).
    names = [U.listSchemas(i) for i in range(len(U.listSchemas()))]
    was = U.getSchema()
    shown = []
    try:
        for i in range(len(names)):
            U.setSchema(i)
            shown.append(tuple(U.Quantity(q).getUserPreferred()[2]
                               for q in ("0 H", "0 F", "0 Ohm")))
    finally:
        U.setSchema(was)
    internal = ("mm^2*kg/(s^2*A^2)", "s^4*A^2/(mm^2*kg)", "mm^2*kg/(s^3*A^2)")
    # FreeCAD 26.3 gave ONE unit system electrical units of its own: FEM
    # (mm, N, s) shows an empty Inductance in mH, Capacitance in C/mV and
    # Resistance in Ohm (measured 2026-12-06 on 26.3; 0.21.2 and 1.1.4 show
    # the internal unit there, and the other systems are unchanged on 26.3).
    # Accepted as exactly that triple on exactly the FEM row — any other
    # system, or any other unit on FEM, still fails and says the advice went
    # stale. The check's NAME carries which FEM display this FreeCAD has, so
    # the log shows which sentence of the manual it stands behind.
    fem_own = ("mH", "C/mV", "Ohm")
    fem = [i for i, n in enumerate(names) if n.startswith("FEM")]
    own = [i for i in fem if shown[i] == fem_own]
    others = [t for i, t in enumerate(shown) if i >= 2 and i not in own]
    check("unit systems: Standard and MKS show an empty Inductance in nH, "
          "Capacitance in pF, Resistance in Ohm; {0} others show "
          "FreeCAD's internal unit{1}".format(
              len(others),
              "; FEM shows mH, C/mV, Ohm (FreeCAD 26.3 on)" if own
              else ", FEM among them (before FreeCAD 26.3)"),
          len(names) > 2 and names[0].startswith("Standard")
          and names[1].startswith("MKS") and len(fem) == 1
          and shown[0] == shown[1] == ("nH", "pF", "Ohm")
          and all(t == internal for t in others),
          repr(list(zip(names, shown)))[:400])

    # (f3) the unit string each note quotes for the editor's route ("typed
    # into the property editor while the field shows the internal unit,
    # mm^2*kg/(s^3*A^2)") is what FreeCAD shows that FIELD in under every
    # unit system but Standard and MKS (second review round). Read off
    # FreeCAD's display above, not this file's own `internal` tuple, so a
    # wrong entry in the writer's table — a user told to look for a unit
    # their field does not show — fails here even while (f2) passes.
    shown_tab = W._LOAD_FC_INTERNAL_SHOWN
    want = {"Inductance": 0, "Capacitance": 1, "Resistance": 2,
            "Reactance": 2}
    # `others`, not shown[2:]: 26.3's FEM row shows no internal unit at
    # all (f2), and the notes say "WHILE the field shows the internal unit".
    check("the internal unit each note says the editor shows a field in is "
          "FreeCAD's own, for R, X, L and C under the {0} unit systems "
          "that show it".format(len(others)),
          len(others) >= 7 and set(shown_tab) == set(want) and all(
              shown_tab[f] == t[i] for t in others
              for f, i in want.items()),
          repr(shown_tab)[:300])


def _hand_whip(cards, f=WHIP_F0):
    return (["CM lumped-load gate hand deck", "CE",
             "GW 1,{0:d},0,0,0,0,0,{1:.9g},{2:.9g}".format(
                 HAND_NSEG, WHIP_H_MM / 1e3, WHIP_A_MM / 1e3),
             "GE 1", "GN 1"] + cards
            + ["EX 0,1,1,0,1.,0.", "FR 0,1,0,0,{0:.9g},0.".format(f / 1e6),
               "XQ", "EN"])


def _resonating_l(nec, tag, seg, r=COIL_R):
    """The series L that resonates the HAND whip at f0 with the coil (loss
    ``r``) on (tag, seg): scan for the first X sign change from below (an
    infinite coil is an open circuit and makes the whip capacitive again, so
    there is a pole beyond it), then bisect."""
    def x_of(l):
        card = "LD 0,{0:d},{1:d},{1:d},{2:.12g},{3:.12g},0".format(
            tag, seg, r, l)
        return zin_at(nec.run(_hand_whip([card])), WHIP_F0)[1]

    grid = [1e-6 * (1e3 ** (i / 30.0)) for i in range(31)]     # 1 uH .. 1 mH
    xs = [x_of(l).imag for l in grid]
    lo = hi = None
    for i in range(30):
        if xs[i] < 0.0 <= xs[i + 1]:
            lo, hi = grid[i], grid[i + 1]
            break
    if lo is None:
        raise RuntimeError("hand whip never resonates in 1 uH .. 1 mH")
    for _ in range(40):
        mid = math.sqrt(lo * hi)
        if x_of(mid).imag < 0.0:
            lo = mid
        else:
            hi = mid
    l_res = math.sqrt(lo * hi)
    return l_res, x_of(l_res)


def _resonance(res):
    """Frequency of the first X zero crossing (- to +) in a SweepResult."""
    f = [float(v) for v in res.freq]
    x = [complex(v).imag for v in res.zin]
    for i in range(len(f) - 1):
        if x[i] < 0.0 <= x[i + 1]:
            return f[i] + (f[i + 1] - f[i]) * (-x[i]) / (x[i + 1] - x[i])
    return None


def _whip_anchors(nec, wd):
    """Anchors 2-6 on the centre-loaded whip."""
    import FreeCAD

    from emstudio.solvers import nec2

    print("-- 2. base loading: a load on the fed edge follows the BASE feed")
    doc = FreeCAD.newDocument("ldgate_whip")
    ana, sol, wire = _whip(doc)
    bare_lines = _deck(ana, sol, os.path.join(wd, "whip_bare.nec"))
    bare = nec.run(bare_lines)
    base = _load(doc, ana, (wire, "Edge1"), r=2.0, l=20e-6)
    rep = {}
    _deck(ana, sol, os.path.join(wd, "whip_base.nec"), report=rep)
    lr = (rep.get("loads") or [{}])[0]
    check("a load on the fed edge of a grounded whip goes on the feed (base) "
          "segment", lr.get("at_feed") is True and lr.get("tag") == 1
          and lr.get("seg") == 1, "tag {0} seg {1}".format(lr.get("tag"),
                                                           lr.get("seg")))
    _identity(nec, "base loading (series 2 ohm + 20 uH)", bare, ana, sol,
              os.path.join(wd, "whip_base2.nec"),
              lambda f, s: z_series(2.0, 20e-6, 0.0, f, s))
    doc.removeObject(base.Name)

    # The same rule on a whip drawn TIP-DOWN: the feed (and so the load) is
    # the last segment of the last edge. The (tag, seg) of the load card must
    # equal the EX card's AND the segment this file finds touching ground.
    doc_d = FreeCAD.newDocument("ldgate_whip_down")
    ana_d, sol_d, wire_d = _whip(doc_d, top_down=True)
    bare_d = nec.run(_deck(ana_d, sol_d, os.path.join(wd, "down_bare.nec")))
    _load(doc_d, ana_d, (wire_d, "Edge3"), r=2.0, l=20e-6)
    lines = _identity(nec, "tip-down whip, base loading", bare_d, ana_d,
                      sol_d, os.path.join(wd, "down_l.nec"),
                      lambda f, s: z_series(2.0, 20e-6, 0.0, f, s))
    ex = [int(v) for v in [l for l in lines if l.startswith("EX ")][0][3:]
          .split(",")[1:3]]
    cards = lumped_cards(lines)
    ldc = cards[0][1:3] if len(cards) == 1 else None
    ground = min(gw_segments(lines), key=lambda t: abs(t[2][2]))
    check("tip-down whip: the load card's (tag, seg) is the EX card's and "
          "the segment this file finds touching ground",
          ldc is not None and tuple(ldc) == tuple(ex) == ground[:2],
          "LD {0}, EX {1}, ground {2}".format(ldc, ex, ground[:2]))
    FreeCAD.closeDocument(doc_d.Name)

    print("-- 3. compensation identity: the coil at mid-height, from BARE decks")
    # This file's OWN location of the segment at z = 1.2 m, from the GW cards.
    segs = gw_segments(bare_lines)
    target = (0.0, 0.0, WHIP_COIL_MM / 1e3)
    tag2, seg2, at2 = min(segs, key=lambda s: math.dist(s[2], target))
    head = [l for l in bare_lines if l.startswith(("GW ", "GE", "GN"))]
    fr = "FR 0,1,0,0,{0:.9g},0.".format(WHIP_F0 / 1e6)
    t_a = nec.run(["CE"] + head + ["EX 0,1,1,0,1.,0.", fr, "XQ", "EN"])
    t_b = nec.run(["CE"] + head + ["EX 0,{0:d},{1:d},0,1.,0.".format(tag2, seg2),
                                   fr, "XQ", "EN"])
    y11 = zin_at(t_a, WHIP_F0)[2]
    y21 = current_at(t_a, tag2, seg2)
    y22 = zin_at(t_b, WHIP_F0)[2]
    y12 = current_at(t_b, 1, 1)
    # A self-check of the REFERENCE, not of the product: it proves the two
    # hand decks drive and read the segments this file meant.
    check("reference self-check: the two bare decks are reciprocal "
          "(|Y12 - Y21| / |Y12| < 1e-2)",
          abs(y12 - y21) / abs(y12) < 1e-2,
          "{0:.2e}".format(abs(y12 - y21) / abs(y12)))
    coil = _load(doc, ana, (wire, "Edge2"))
    worst_abs, worst_ratio = 0.0, 0.0
    for l, r in ((5e-6, 0.0), (15e-6, 3.0), (39e-6, 0.0), (39e-6, 3.0),
                 (60e-6, 3.0)):
        _set(coil, "Series R-L-C", r=r, l=l)
        # the engine's own omega for the coil (nec2++: 14.55 ppm high —
        # 0.04 ohm on 60 uH here, a tenth of the tolerance, but the model
        # the identity compares with is the engine's)
        zl = z_series(r, l, 0.0, WHIP_F0, OMEGA_SCALE[ENGINE])
        pred = 1.0 / (y11 - y12 * y21 * zl / (1.0 + y22 * zl))
        got = zin_at(nec.run(_deck(ana, sol, os.path.join(wd, "whip_c.nec"))),
                     WHIP_F0)[1]
        tol = 2e-4 * abs(pred) + 0.05
        worst_abs = max(worst_abs, abs(got - pred))
        worst_ratio = max(worst_ratio, abs(got - pred) / tol)
    check("loaded Zin = 1/(Y11 - Y12 Y21 Z_L/(1 + Y22 Z_L)) at 5 coils "
          "(the load sits on wire {0} segment {1}, z = {2:.4g} m)".format(
              tag2, seg2, at2[2]), worst_ratio <= 1.0,
          "worst |error| {0:.3g} ohm; worst error/tolerance {1:.2f}".format(
              worst_abs, worst_ratio))

    # TWO loads in one analysis (a trap dipole has two): the base load is in
    # series with the source, so it adds exactly to whatever the coil makes
    # of the rest. A writer that kept only the first load would pass every
    # single-load check above (review mutation, 2026-10-18).
    _set(coil, "Series R-L-C", r=3.0, l=39e-6)
    coil_only = nec.run(_deck(ana, sol, os.path.join(wd, "whip_c1.nec")))
    base2 = _load(doc, ana, (wire, "Edge1"), r=2.0, l=20e-6)
    lines = _identity(nec, "two loads: Zin(base + coil) - Zin(coil) = Z_base",
                      coil_only, ana, sol, os.path.join(wd, "whip_c2.nec"),
                      lambda f, s: z_series(2.0, 20e-6, 0.0, f, s))
    both = sorted((r["tag"], r["frm"], r["thru"])
                  for r in loading_table(nec.run(lines)))
    check("two loads: the engine's loading table holds both — the base and "
          "the segment this file locates at 1.2 m",
          both == sorted([(1, 1, 1), (tag2, seg2, seg2)]), repr(both))
    doc.removeObject(base2.Name)

    print("-- 4. resonance vs an independent hand-written deck")
    l_c, z_c = _resonating_l(nec, 1, (HAND_NSEG + 1) // 2)
    l_b, _z_b = _resonating_l(nec, 1, 1)
    print("  hand deck: centre coil {0:.5g} uH + {1:g} ohm -> Zin {2:.4g} "
          "ohm; base coil {3:.5g} uH".format(l_c * 1e6, COIL_R, z_c.real,
                                             l_b * 1e6))
    ana.FrequencyStart = "6.95 MHz"
    ana.FrequencyStop = "7.25 MHz"
    ana.FrequencyPoints = 31
    _set(coil, "Series R-L-C", r=COIL_R, l=l_c)
    coil.Inductance = "{0:.9g} uH".format(l_c * 1e6)      # typed as a user would
    res = nec2.run(ana, sol, workdir=os.path.join(wd, "run_whip"))
    f_res = _resonance(res)
    check("the hand deck's coil resonates the EMStudio whip within 1 % of "
          "7.1 MHz (measured +0.36 %)",
          f_res is not None and abs(f_res / WHIP_F0 - 1.0) <= 0.01,
          "{0}".format("no resonance" if f_res is None else
                       "{0:.5f} MHz ({1:+.3f} %)".format(
                           f_res / 1e6, 100.0 * (f_res / WHIP_F0 - 1.0))))
    if f_res is not None:
        r_res = min(zip(res.freq, res.zin),
                    key=lambda t: abs(t[0] - f_res))[1].real
        # The coil's 5 ohm reaches the base scaled by |I_coil / I_base|^2,
        # so this also says the loss sits where the current is.
        check("input resistance at resonance (radiation + coil loss) within "
              "3 % of the hand deck",
              abs(r_res / z_c.real - 1.0) <= 0.03,
              "{0:.4g} vs {1:.4g} ohm".format(r_res, z_c.real))
    # The check above can tell centre from base — proved here, not assumed:
    # the SAME coil moved onto the fed edge must land far outside 1 %.
    coil.References = [(wire, "Edge1")]
    ana.FrequencyStart = "4 MHz"
    ana.FrequencyPoints = 131
    f_wrong = _resonance(nec2.run(ana, sol, workdir=os.path.join(wd, "run_wb")))
    # A real crossing is REQUIRED: "no resonance found" would also be "outside
    # 1 %", and a check that passes on a sweep that found nothing is the
    # vacuous shape this battery hunts.
    check("...and the same coil at the BASE resonates far outside it (the "
          "check is discriminating)",
          f_wrong is not None and abs(f_wrong / WHIP_F0 - 1.0) > 0.05,
          "{0}".format("no resonance in 4-7.25 MHz" if f_wrong is None else
                       "{0:.4f} MHz ({1:+.1f} %)".format(
                           f_wrong / 1e6, 100.0 * (f_wrong / WHIP_F0 - 1.0))))
    check("reference self-check, physics: a centre coil needs more "
          "inductance than a base coil (hand deck, ratio 1.5-2.5)",
          1.5 <= l_c / l_b <= 2.5,
          "{0:.3f}".format(l_c / l_b))
    coil.References = [(wire, "Edge2")]

    print("-- 5. Joule loss and 6. the engine's own loading table")
    ana.FrequencyStart = "7.1 MHz"
    ana.FrequencyStop = "7.1 MHz"
    ana.FrequencyPoints = 1
    _set(coil, "Series R-L-C", r=3.0, l=l_c, c=0.0)
    txt = nec.run(_deck(ana, sol, os.path.join(wd, "whip_j.nec")))
    # The current at the segment THIS file located at 1.2 m — not at the
    # product's reported one, which would make the placement half of this
    # check true by construction (review, 2026-10-18).
    i_k = current_at(txt, tag2, seg2)
    p_j = 0.5 * abs(i_k) ** 2 * 3.0
    check("STRUCTURE LOSS = 0.5 |I|^2 R at the segment this file locates",
          abs(structure_loss(txt) / p_j - 1.0) < 2e-3,
          "{0:.5g} vs {1:.5g} W".format(structure_loss(txt), p_j))
    for kind, vals, want in (
            ("Series R-L-C", dict(r=3.0, l=l_c, c=150e-12), "SERIES"),
            ("Parallel R-L-C", dict(r=1500.0, l=8e-6, c=60e-12), "PARALLEL"),
            ("Fixed R + jX", dict(r=40.0, x=-1200.0), "FIXED")):
        _set(coil, kind, **vals)
        rows = loading_table(nec.run(_deck(ana, sol,
                                           os.path.join(wd, "whip_t.nec"))))
        row = rows[0] if len(rows) == 1 else {}
        ok = (row.get("tag") == tag2 and row.get("frm") == seg2
              and row.get("thru") == seg2
              and row.get("type", "").startswith(want))
        if kind == "Fixed R + jX":
            pairs = ((row.get("zr"), vals["r"]), (row.get("zi"), vals["x"]))
        else:
            pairs = ((row.get("r"), vals["r"]), (row.get("l"), vals["l"]),
                     (row.get("c"), vals["c"]))
        ok = ok and all(a is not None and abs(a - b) <= 1e-4 * abs(b)
                        for a, b in pairs)
        check("the engine's loading table: {0} on wire {1} segment {2}, "
              "values as typed".format(want, tag2, seg2), ok,
              repr(rows)[:220])
    FreeCAD.closeDocument(doc.Name)

    print("-- 8. Conductor + load on one segment: the engine adds them")
    # ⚠ The identity below cannot tell "added" from "replaced": one segment's
    # conductor loss is ~0.005 ohm, under its tolerance (review, 2026-10-18).
    # What says "added" is the engine's own printout, read here: a WIRE row
    # for the tag, the lumped row on the segment, and its "LOADED TWICE"
    # note — taken from the TABLE by the reader (nec2c prints it on a line of
    # its own, nec2++ on the end of the last row), not found anywhere in the
    # file.
    doc = FreeCAD.newDocument("ldgate_cu")
    ana, sol, wire = _whip(doc, category="Conductor")
    lossy_lines = _deck(ana, sol, os.path.join(wd, "cu_bare.nec"))
    lossy = nec.run(lossy_lines)
    _load(doc, ana, (wire, "Edge1"), r=1.0, l=20e-6)
    lines = _identity(nec, "Conductor whip + base load", lossy, ana, sol,
                      os.path.join(wd, "cu_l.nec"),
                      lambda f, s: z_series(1.0, 20e-6, 0.0, f, s))
    out = nec.run(lines)
    rows = loading_table(out)
    check("Conductor + load: three LD 5 cards and the lumped card, and the "
          "engine reports the base segment LOADED TWICE with the impedances "
          "ADDED",
          sum(l.startswith("LD 5,") for l in lines) == 3
          and sum(l.startswith("LD 0,") for l in lines) == 1
          and any(r["type"] == "WIRE" and r["tag"] == 1 for r in rows)
          and any(r["type"] == "SERIES" and (r["tag"], r["frm"], r["thru"])
                  == (1, 1, 1) for r in rows)
          and any("LOADED TWICE - IMPEDANCES ADDED" in r["note"]
                  for r in rows),
          repr([(r["tag"], r["frm"], r["type"], r["note"][:12])
                for r in rows]))
    FreeCAD.closeDocument(doc.Name)


# ---------------------------------------------------------------------------
# 12. the per-load read-out (fix load-current-power, 2026-10-25)
# ---------------------------------------------------------------------------
def fr_card(deck_lines):
    """[f_hz] the deck's FR card ENCODES (start + k x step) — this file's own
    reading. NEC's printed labels are rounded to 5 figures (on a sweep from
    13.9915 MHz in 1 kHz steps every label is ~36 ppm off), so a reference
    evaluated there would disagree with the engine by itself."""
    fr = [l for l in deck_lines if l.startswith("FR ")]
    if len(fr) != 1:
        raise RuntimeError("{0} FR cards".format(len(fr)))
    v = fr[0][3:].split(",")
    n, f0 = int(v[1]), float(v[4])
    df = float(v[5]) if len(v) > 5 else 0.0
    return [(f0 + k * df) * 1e6 for k in range(n)]


def budget_rows(txt):
    """[{INPUT POWER, RADIATED POWER, STRUCTURE LOSS, NETWORK LOSS}] — one per
    FREQUENCY block, in file order, read by THIS file."""
    out = []
    for _f, blk in freq_blocks(txt):
        row = {}
        for m in re.finditer(r"(INPUT POWER|RADIATED POWER|STRUCTURE LOSS|"
                             r"NETWORK LOSS)\s*=\s*([-+0-9.Ee]+)", blk):
            row[m.group(1)] = float(m.group(2))
        out.append(row)
    return out


def _acc(worst, *errors):
    """The larger of ``worst`` and every error, +inf if ANY is not a finite
    number. WHY (review 2026-10-25): max(0.0, nan) is 0.0, so section 12's
    accumulators dropped a product value that was NaN at a frequency the
    read-out passed — a wire-loss term that was never a number passed 12d
    as "worst 0". A non-finite error is the worst error there is."""
    for e in errors:
        if not isinstance(e, (int, float)) or not math.isfinite(e):
            return math.inf
        worst = max(worst, e)
    return worst


def seg_rows(blk):
    """[(tag, complex I)] — every row of the block's first CURRENTS AND
    LOCATION table, in table order (this file's own whitespace reading)."""
    lines = blk.splitlines()
    k = next(i for i, l in enumerate(lines) if "CURRENTS AND LOCATION" in l)
    rows = []
    for l in lines[k + 1:]:
        t = l.split()
        if len(t) >= 10 and t[0].isdigit() and t[1].isdigit():
            rows.append((int(t[1]), complex(float(t[6]), float(t[7]))))
        elif rows and not l.strip():
            break
    return rows


def _note_head(res, lp):
    """The start every "Loads at ..." note line of run ``res`` must have:
    "Loads at <f> MHz (<word>)", <f> the read-out's own sweep point nearest
    ``res.pattern_frequency()`` — located HERE from the read-out's list —
    and <word> that call's own (best match / band centre: S11 flat). Review
    round 3 (2026-10-26): the word alone was checked, so a runner handing
    the note its sweep REVERSED (its frequency and numbers mirrored, the
    word right) passed; the openEMS gate's _note_words reads the frequency
    too. None when there is no read-out to locate it in."""
    if not lp or not lp.get("freq_hz"):
        return None
    f_pf, flat = res.pattern_frequency()
    fk = min(lp["freq_hz"], key=lambda f: abs(float(f) - float(f_pf)))
    return "Loads at {0:.6g} MHz ({1})".format(
        fk / 1e6, "band centre: S11 flat" if flat else "best match")


def _run_files(res):
    """(deck lines, output text) of a product run (runner.run's own files)."""
    wd = res.meta["workdir"]
    with open(os.path.join(wd, "case.nec")) as fh:
        lines = fh.read().splitlines()
    with open(os.path.join(wd, "case.out")) as fh:
        return lines, fh.read()


def _readout(nec, wd):
    """Anchor 12: the per-load current / power read-out (result.load_power),
    every number against something outside its code: network theory from
    BARE runs, the engine's own printout read by THIS file at the segment
    THIS file locates, the closed-form skin effect, and NEC-2's budget."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO
    from emstudio.post import load_power as lpm
    from emstudio.solvers import nec2
    from emstudio.solvers.nec2 import runner
    from emstudio.templates import dipole

    scale = OMEGA_SCALE[ENGINE]

    print("-- 12a. read-out at the feed: share = R_L / (Re Zin_bare + R_L), "
          "current = the source's")
    # A load in series with the source carries the source current, and the
    # power split is the resistances': P_L / P_in = Re Z_L / Re Zin(loaded),
    # Re Zin(loaded) = Re Zin(bare) + Re Z_L. Zin(bare) from THIS file's own
    # bare run; Z_L from this file's formula at the FR card's frequencies.
    doc = FreeCAD.newDocument("ldgate_ro_feed")
    ana = dipole.makeDipole(doc, f0_hz=300e6, wire_radius_mm=2.0)
    ana.FrequencyPoints = 11
    sol = _solver_of(ana)
    wire = doc.getObject("DipoleWire")
    bare_lines = _deck(ana, sol, os.path.join(wd, "ro_feed_bare.nec"))
    bare = zin_rows(nec.run(bare_lines))
    fk = fr_card(bare_lines)
    ld = _load(doc, ana, (wire, "Edge1"))
    # The fourth case, a 2 kohm terminator, makes S11 FLAT (< 3 dB across
    # the band): the note must then name the band centre in
    # pattern_frequency()'s words, not call it the best match (design
    # review) — the only case here that reaches that branch, and it is
    # required to.
    for i, (kind, vals, zf, flat_want) in enumerate((
            ("Series R-L-C", dict(r=12.0, l=47e-9, c=10e-12),
             lambda f: z_series(12.0, 47e-9, 10e-12, f, scale), False),
            ("Parallel R-L-C", dict(r=800.0, l=100e-9, c=2e-12),
             lambda f: z_parallel(800.0, 100e-9, 2e-12, f, scale), False),
            ("Fixed R + jX", dict(r=25.0, x=-40.0),
             lambda f: complex(25.0, -40.0), False),
            ("Fixed R + jX", dict(r=2000.0, x=0.0),
             lambda f: complex(2000.0, 0.0), True))):
        _set(ld, kind, **vals)
        res = nec2.run(ana, sol, workdir=os.path.join(wd, "ro_feed{0}"
                                                      .format(i)))
        lp = getattr(res, "load_power", None)
        _lines, out = _run_files(res)
        src = zin_rows(out)
        npts = int(ana.FrequencyPoints)
        worst_s = worst_i = 0.0
        n = 0
        ok = (lp is not None and len(lp["loads"]) == 1
              and len(lp["freq_hz"]) == len(bare) == len(src) == npts > 0
              and all(lp["check"]["ok_per_freq"]))
        if ok:
            o = lp["loads"][0]
            for k in range(npts):
                zl = zf(fk[k])
                pred = zl.real / (bare[k][1].real + zl.real)
                worst_s = _acc(worst_s, abs(o["share"][k] - pred) / pred)
                worst_i = _acc(worst_i, abs(o["i_raw_a"][k] - src[k][2])
                               / abs(src[k][2]))
                n += 1
        _f, flat = res.pattern_frequency()
        word = "(band centre: S11 flat)" if flat else "(best match)"
        notes = [n_ for n_ in res.meta.get("notes") or []
                 if n_.startswith("Loads at")]
        head = _note_head(res, lp)
        check("read-out, {0} {1} at the feed: share = R_L / (Re Zin_bare + "
              "R_L) and I = the source current at all {2} frequencies; the "
              "note says '{3}' at the sweep point pattern_frequency() names"
              .format(kind, sorted(vals.items()), npts, word.strip("()")),
              ok and n == npts and worst_s <= RO_FEED_TOL
              and worst_i <= RO_FEED_TOL and bool(flat) == flat_want
              and len(notes) == 1 and word in notes[0]
              and head is not None and notes[0].startswith(head),
              "worst share {0:.2g}, current {1:.2g} (limit {2:g}); note "
              "{3!r} (want {4!r})".format(
                  worst_s, worst_i, RO_FEED_TOL,
                  notes[0][:40] if notes else None, head))
    FreeCAD.closeDocument(doc.Name)

    print("-- 12b. read-out off the feed: I = Y21 / (1 + Y22 Z_L) from two "
          "BARE runs (lossless coils too)")
    # The check that covers LOSSLESS loads, which the run-time sum check
    # cannot see (0 W = 0 W): the coil's current from network theory alone.
    doc = FreeCAD.newDocument("ldgate_ro_twoport")
    ana, sol, wire = _whip(doc, f1=WHIP_F0, f2=WHIP_F0, npts=1)
    lines0 = _deck(ana, sol, os.path.join(wd, "ro_tp_bare.nec"))
    tag2, seg2, _at = min(gw_segments(lines0), key=lambda t: math.dist(
        t[2], (0.0, 0.0, WHIP_COIL_MM / 1e3)))
    head = [l for l in lines0 if l.startswith(("GW ", "GE", "GN"))]
    frc = "FR 0,1,0,0,{0:.9g},0.".format(WHIP_F0 / 1e6)
    t_a = nec.run(["CE"] + head + ["EX 0,1,1,0,1.,0.", frc, "XQ", "EN"])
    t_b = nec.run(["CE"] + head + ["EX 0,{0:d},{1:d},0,1.,0.".format(
        tag2, seg2), frc, "XQ", "EN"])
    y11 = zin_at(t_a, WHIP_F0)[2]
    y21 = current_at(t_a, tag2, seg2)
    y22 = zin_at(t_b, WHIP_F0)[2]
    y12 = current_at(t_b, 1, 1)
    coil = _load(doc, ana, (wire, "Edge2"))
    worst_i = worst_ratio = worst_s = 0.0
    worst_cond = 0.0
    lossless = []
    per_coil = []
    n = 0
    for l, r in ((5e-6, 0.0), (15e-6, 3.0), (39e-6, 0.0), (39e-6, 3.0),
                 (60e-6, 3.0)):
        _set(coil, "Series R-L-C", r=r, l=l)
        rep = {}
        lines = _deck(ana, sol, os.path.join(wd, "ro_tp.nec"), report=rep)
        nec.run(lines)
        # the very files the engine ran and wrote (_Nec.run's names)
        stem = os.path.join(nec.wd, "g{0:03d}".format(nec.n))
        lp = lpm.nec2_load_power(stem + ".nec", stem + ".out",
                                 rep.get("loads") or [],
                                 engine=PRODUCT_ENGINE)
        zl = z_series(r, l, 0.0, WHIP_F0, scale)
        i_pred = y21 / (1.0 + y22 * zl)
        cond = abs(y22 * zl) / abs(1.0 + y22 * zl)
        tol = RO_COND_K * 1e-5 * cond + RO_COND_FLOOR
        if not (lp and lp["check"]["ok_per_freq"] == [True]):
            worst_ratio = float("inf")
            continue
        o = lp["loads"][0]
        err = abs(o["i_raw_a"][0] - i_pred) / abs(i_pred)
        per_coil.append("{0:g} uH {1:g} ohm: cond {2:.3g}, error {3:.2g} "
                        "of {4:.2g}".format(l * 1e6, r, cond, err, tol))
        worst_i = _acc(worst_i, err)
        worst_ratio = _acc(worst_ratio, err / tol)
        worst_cond = max(worst_cond, cond)
        y_in = y11 - y12 * y21 * zl / (1.0 + y22 * zl)
        if r > 0.0:
            # 0.5|I|^2 R over 0.5 Re(V conj I_in), V = 1 V
            pred_s = abs(i_pred) ** 2 * zl.real / y_in.real
            worst_s = _acc(worst_s, abs(o["share"][0] - pred_s) / pred_s
                           / (2.0 * tol + RO_FEED_TOL))
        else:
            # ...and "nothing to compare" (0 W = 0 W on PEC wires): never
            # counted as checked (review 2026-10-25: no gate asserted it).
            lossless.append((o["p_w"][0], o["share"][0], o["i_rms_a"][0],
                             lp["check"]["checked_per_freq"]))
        n += 1
    check("read-out, a coil at 1.2 m (wire {0} segment {1}): I = Y21 / (1 + "
          "Y22 Z_L) at 5 coils within {2:g} x 1e-5 x cond + {3:g} (cond up "
          "to {4:.3g}); share to the same and the feed-test limit".format(
              tag2, seg2, RO_COND_K, RO_COND_FLOOR, worst_cond),
          n == 5 and worst_ratio <= 1.0 and worst_s <= 1.0,
          "worst |I| error {0:.2g} ({1:.2f} of its tolerance); share "
          "{2:.2f} of its; {3}".format(worst_i, worst_ratio, worst_s,
                                       "; ".join(per_coil)))
    check("read-out, LOSSLESS coils (R = 0): 0 W and a 0 share, but a "
          "current (the number a part is chosen by) — and 'nothing to "
          "compare' for the run-time check, never 'checked'",
          len(lossless) == 2 and all(p == 0.0 and s == 0.0 and i > 0.0
                                     and chk == [False]
                                     for p, s, i, chk in lossless),
          repr(lossless))
    FreeCAD.closeDocument(doc.Name)

    print("-- 12c. through Run (runner.run): two and three loads, every "
          "frequency, at the segments this file locates")
    doc = FreeCAD.newDocument("ldgate_ro_whip")
    ana, sol, wire = _whip(doc)
    # Labelled, so each read-out row is matched to its load by NAME — not
    # by the read-out's own order, which is what is under test.
    _load(doc, ana, (wire, "Edge1"), r=2.0, l=20e-6).Label = "Base"
    _load(doc, ana, (wire, "Edge2"), r=5.0, l=39e-6).Label = "Coil"
    worst_eq = worst_sum = 0.0
    counted = []
    res3 = None
    for nl in (2, 3):
        if nl == 3:
            _load(doc, ana, (wire, "Edge3"), kind="Parallel R-L-C",
                  r=20000.0, l=30e-6, c=15e-12).Label = "Trap"
        res = nec2.run(ana, sol, workdir=os.path.join(wd, "ro_w{0}"
                                                      .format(nl)))
        lp = getattr(res, "load_power", None)
        lines, out = _run_files(res)
        segs = gw_segments(lines)
        # THIS file's location of each load: the segment touching ground
        # (the feed), and the segments nearest the coil's and the trap's
        # edge midpoints — from the deck's own GW cards.
        targets = [(0.0, 0.0, 0.0), (0.0, 0.0, WHIP_COIL_MM / 1e3),
                   (0.0, 0.0, (WHIP_COIL_MM + WHIP_COIL_LEN_MM / 2.0
                               + WHIP_H_MM) / 2e3)][:nl]
        own = [min(segs, key=lambda t: math.dist(t[2], p))[:2]
               for p in targets]
        blocks = freq_blocks(out)
        buds = budget_rows(out)
        fk = fr_card(lines)
        if not (lp and len(lp["loads"]) == nl
                and len(blocks) == len(fk) == int(ana.FrequencyPoints) > 0
                and all(lp["check"]["ok_per_freq"])):
            counted.append(-1)
            continue
        by_label = {o["label"]: o for o in lp["loads"]}
        if sorted(by_label) != sorted(["Base", "Coil", "Trap"][:nl]):
            counted.append(-2)
            continue
        n = 0
        for k, (_f, blk) in enumerate(blocks):
            s = 0.0
            for (tag, seg), name, z_k in zip(own, ("Base", "Coil", "Trap"), (
                    z_series(2.0, 20e-6, 0.0, fk[k], scale),
                    z_series(5.0, 39e-6, 0.0, fk[k], scale),
                    z_parallel(20000.0, 30e-6, 15e-12, fk[k], scale))):
                o = by_label[name]
                i = current_at(blk, tag, seg)
                worst_eq = _acc(worst_eq, abs(o["i_raw_a"][k] - i)
                                / abs(i))
                s += 0.5 * abs(i) ** 2 * z_k.real
                n += 1
            st = buds[k]["STRUCTURE LOSS"]
            worst_sum = max(worst_sum, abs(s - st) / st)
        counted.append(n)
        if nl == 3:
            res3 = res
    check("Run, 2 and 3 loads on the whip: every load's current is NEC's at "
          "the segment THIS file locates, at every frequency, and none is "
          "refused",
          counted == [26, 39] and worst_eq <= 1e-9,
          "load-frequencies {0}; worst relative difference {1:.2g}".format(
              counted, worst_eq))
    check("Run, 2 and 3 loads: THIS file's 0.5|I|^2 Re Z over the loads = "
          "NEC's STRUCTURE LOSS within {0:g} at every frequency".format(
              RO_SUM_TOL),
          counted == [26, 39] and worst_sum <= RO_SUM_TOL,
          "worst {0:.2g}".format(worst_sum))
    # what the user gets from the run: one note line, in pattern_frequency's
    # words, and loads.csv beside port_1.csv with a row per load per freq
    ok = res3 is not None
    if ok:
        notes = [n_ for n_ in res3.meta.get("notes") or []
                 if n_.startswith("Loads at")]
        _f, flat = res3.pattern_frequency()
        word = "(band centre: S11 flat)" if flat else "(best match)"
        csv_path = os.path.join(res3.meta["workdir"], "loads.csv")
        rows = []
        if os.path.exists(csv_path):
            import csv as _csv
            with open(csv_path) as fh:
                rows = list(_csv.DictReader(
                    l for l in fh.read().splitlines()
                    if l and not l.startswith("#")))
        # The VALUES, not only the row count (review 2026-10-25: a CSV
        # with every value cell empty passed "39 rows"): at the 7.3 MHz
        # point each load's i_rms_a and p_w (per 1 W, the file's default)
        # equal the run's own result.load_power, matched by label.
        lp3 = res3.load_power
        k73 = min(range(len(lp3["freq_hz"])),
                  key=lambda j: abs(lp3["freq_hz"][j] - 7.3e6))
        by3 = {o["label"]: o for o in lp3["loads"]}
        worst_csv, n_csv = 0.0, 0
        for r in rows:
            if abs(float(r["freq_hz"]) - lp3["freq_hz"][k73]) > 1.0:
                continue
            o = by3.get(r["load_label"])
            try:
                worst_csv = _acc(
                    worst_csv,
                    abs(float(r["i_rms_a"]) / o["i_rms_a"][k73] - 1.0),
                    abs(float(r["p_w"]) / o["p_w"][k73] - 1.0))
            except (TypeError, ValueError, ZeroDivisionError):
                worst_csv = math.inf
            n_csv += 1
        head3 = _note_head(res3, res3.load_power)
        ok = (len(notes) == 1 and word in notes[0]
              and head3 is not None and notes[0].startswith(head3)
              and "per 1 W delivered" in notes[0] and len(rows) == 39
              and n_csv == 3 and worst_csv <= 1e-8
              and not res3.meta.get("warnings"))
    check("Run: ONE read-out note line in pattern_frequency()'s words, at "
          "the sweep point it names, "
          "loads.csv with a row per load per frequency — its 7.3 MHz "
          "currents and powers = result.load_power's — no warning",
          ok, "{0} note(s), {1} CSV rows, {2} compared at 7.3 MHz (worst "
          "{3:.2g})".format(len(notes) if res3 else "-",
                            len(rows) if res3 else "-",
                            n_csv if res3 else "-",
                            worst_csv if res3 else float("nan")))
    FreeCAD.closeDocument(doc.Name)

    print("-- 12d. Conductor wires: the wire loss against the closed-form "
          "skin effect")
    # A copper whip with a LOW-loss coil (39 uH, 0.25 ohm: Q ~ 7000), so the
    # wire loss is a sizeable part of STRUCTURE LOSS (the design review: with
    # dominant loads the difference is print noise; at 0.5 ohm it was 9 %,
    # at 0.25 ohm it is more) — then the read-out's wire term must be
    # this file's sum over every segment of 0.5|I_k|^2 R' len_k, R' =
    # sqrt(w mu0 / (2 sigma)) / (2 pi a), the thick-wire skin resistance.
    doc = FreeCAD.newDocument("ldgate_ro_cu")
    ana, sol, wire = _whip(doc, category="Conductor")
    _load(doc, ana, (wire, "Edge2"), r=0.25, l=39e-6)
    res = nec2.run(ana, sol, workdir=os.path.join(wd, "ro_cu"))
    lp = getattr(res, "load_power", None)
    lines, out = _run_files(res)
    fk = fr_card(lines)
    seglen = []
    for l in lines:
        if l.startswith("GW "):
            v = [float(x) for x in l[3:].split(",")]
            seglen += [math.dist(v[2:5], v[5:8]) / int(v[1])] * int(v[1])
    a = WHIP_A_MM / 1e3
    sigma = 5.8e7
    worst = worst_lim = 0.0
    frac = 1.0
    n = n_rows = 0
    ok = (lp is not None and lp["budget"]["wire_loss_w"] is not None
          and all(lp["check"]["ok_per_freq"])
          and len(fk) == len(freq_blocks(out)) == int(ana.FrequencyPoints)
          > 0)
    if ok:
        buds = budget_rows(out)
        for k, (_f, blk) in enumerate(freq_blocks(out)):
            rows = seg_rows(blk)
            n_rows = len(rows)
            w = 2.0 * math.pi * fk[k]
            r_per_m = math.sqrt(w * 4e-7 * math.pi / (2.0 * sigma)) / (
                2.0 * math.pi * a)
            p_skin = sum(0.5 * abs(i) ** 2 * r_per_m * d
                         for (_t, i), d in zip(rows, seglen))
            pin = lp["pin_w"][k]
            p_wire = lp["budget"]["wire_loss_w"][k] * pin   # per 1 W -> W
            st = buds[k]["STRUCTURE LOSS"]
            p_load = st - p_wire
            lim = RO_WIRE_MODEL_TOL + 3.0 * 5e-5 * (st + p_load) / p_wire
            err = abs(p_wire / p_skin - 1.0)
            worst = _acc(worst, err)
            worst_lim = _acc(worst_lim, err / lim)
            # From the FIRST compared row, and a wire loss that is not a
            # number fails it (min(1.0, nan) is 1.0 — review 2026-10-25).
            share = p_wire / st
            if not math.isfinite(share):
                share = -math.inf
            frac = share if n == 0 else min(frac, share)
            n += 1
    check("Conductor whip + a 0.25 ohm coil: the read-out's wire loss = the "
          "skin-effect sum over every segment ({0:g} model + 3x the print "
          "error), at {1:.0%} or more of STRUCTURE LOSS, not 'below "
          "resolution'".format(RO_WIRE_MODEL_TOL, frac),
          ok and n == len(fk) and len(seglen) == n_rows > 0
          and worst_lim <= 1.0 and frac >= 0.10
          and not any(lp["budget"]["wire_below_resolution"]),
          "worst {0:.2g} ({1:.2f} of its limit)".format(worst, worst_lim))
    check("Conductor whip: the check is ONE-SIDED and passes (the loads are "
          "below STRUCTURE LOSS by the wire loss, never above it)",
          ok and lp["check"]["worst"] <= RO_SUM_TOL,
          "worst excess {0:.2g}".format(lp["check"]["worst"] if lp else
                                        float("nan")))
    FreeCAD.closeDocument(doc.Name)

    print("-- 12e. finite ground (GN 2): the remainder holds the ground loss")
    doc = FreeCAD.newDocument("ldgate_ro_gn2")
    ana, sol, wire = _whip(doc)
    sol.GroundType = "Finite (Sommerfeld)"
    _load(doc, ana, (wire, "Edge2"), r=5.0, l=39e-6)
    res = nec2.run(ana, sol, workdir=os.path.join(wd, "ro_gn2"))
    lp = getattr(res, "load_power", None)
    lines, out = _run_files(res)
    buds = budget_rows(out)
    rem = max(abs(b["INPUT POWER"] - b["STRUCTURE LOSS"] - b["NETWORK LOSS"]
                  - b["RADIATED POWER"]) / b["INPUT POWER"] for b in buds)
    check("finite ground: the remainder is labelled 'radiated + absorbed by "
          "the ground', the check passes, and NEC's RADIATED POWER is "
          "INPUT - STRUCTURE - NETWORK (a remainder, this file: {0:.2g})"
          .format(rem),
          any(l.startswith("GN 2") for l in lines) and lp is not None
          and lp["budget"]["remainder_label"]
          == "radiated + absorbed by the ground"
          and all(lp["check"]["ok_per_freq"]) and len(buds) == 13
          and rem < 2e-4, "label {0!r}".format(
              lp["budget"]["remainder_label"] if lp else None))
    FreeCAD.closeDocument(doc.Name)

    print("-- 12f. the run-time guard refuses, and the read-out never fails "
          "a run")
    # The product's own runner function, fed what a misplaced load would
    # hand it: the trap one segment off (on the 3-load run above), and then
    # an output it cannot read at all.
    import copy

    gd = os.path.join(wd, "ro_guard")
    os.makedirs(gd, exist_ok=True)
    warns, warns2, note, note2, raised, bad = [], [], None, None, None, []
    rr = rr2 = None
    if res3 is not None:
        lines3, _o = _run_files(res3)
        wd3 = res3.meta["workdir"]
        wrong = [dict(x) for x in res3.meta["loads"]]
        trap_i = [x["label"] for x in wrong].index("Trap")
        wrong[trap_i]["seg"] = int(wrong[trap_i]["seg"]) - 1
        rr = copy.copy(res3)
        rr.load_power = None
        note = runner.read_load_power(
            rr, os.path.join(wd3, "case.nec"), os.path.join(wd3, "case.out"),
            wrong, PRODUCT_ENGINE, gd, warns)
        lpw = rr.load_power
        bad = [k for k, okk in enumerate(lpw["check"]["ok_per_freq"])
               if not okk] if lpw else []
        # NON-FATAL: an output it cannot read (a deck with no FR card) is a
        # warning and no read-out — never an exception out of nec2.run (the
        # Pro System Matching Designer runs nec2.run on loaded analyses).
        nofr = os.path.join(wd, "ro_nofr.nec")
        with open(nofr, "w") as fh:
            fh.write("\n".join(l for l in lines3 if not l.startswith("FR "))
                     + "\n")
        rr2 = copy.copy(res3)
        rr2.load_power = None
        try:
            note2 = runner.read_load_power(
                rr2, nofr, os.path.join(wd3, "case.out"), res3.meta["loads"],
                PRODUCT_ENGINE, gd, warns2)
        except Exception as exc:                             # noqa: BLE001
            raised = exc
    check("run-time guard: the trap read one segment off is refused at {0} "
          "of 13 frequencies — NaN there, an amber warning naming STRUCTURE "
          "LOSS, and a note without numbers where it was refused".format(
              len(bad)),
          len(bad) >= 1 and all(math.isnan(o["p_w"][k]) for o in
                                rr.load_power["loads"] for k in bad)
          and any("STRUCTURE LOSS" in w_ and "Load read-out" in w_
                  for w_ in warns) and note is not None and len(note) == 1
          # the note's own sweep point is among the refused (13 of 13
          # here), so it must carry no number (review 2026-10-25: the name
          # promised this and nothing asserted it)
          and len(bad) == 13 and "A rms" not in note[0]
          and "not shown" in note[0],
          (warns[0] if warns else "no warning")[:160])
    check("non-fatal: an unreadable read-out (a deck with no FR card) is ONE "
          "warning and no read-out, never an exception out of the run",
          rr2 is not None and raised is None and note2 == []
          and rr2.load_power is None and len(warns2) == 1
          and "could not be built" in warns2[0],
          repr(raised or warns2)[:160])

    print("-- 12g. a Q-200 trap on a NON-ROUND sweep, through Run: no false "
          "refusal on this engine")
    # The design review's trap: 1 uH || 129.2 pF (14 MHz), Q 200, swept from
    # 13.9915 MHz in 1 kHz steps, where NEC's labels sit ~36 ppm off the FR
    # card and nec2++'s L/C sit 14.55 ppm high — either mistake refuses a
    # CORRECT model at most frequencies.
    doc = FreeCAD.newDocument("ldgate_ro_q200")
    w = doc.addObject("Part::Feature", "TrapDipole")
    w.Shape = Part.makePolygon([FreeCAD.Vector(0, 0, z) for z in (
        -5100.0, -2800.0, -2675.0, -50.0, 50.0, 5100.0)])
    ana = A.makeAnalysis(doc)
    ana.FrequencyStart = "13.9915 MHz"
    ana.FrequencyStop = "14.0095 MHz"
    ana.FrequencyPoints = 19
    mat = M.makeMaterial(doc, ana, category="Metal (PEC)")
    mat.References = [(w, "")]
    mat.WireRadius = "1 mm"
    P.makeLumpedPort(doc, ana).References = [(w, "Edge4")]
    sol = SO.makeSolverNEC2(doc, ana)
    l_t, c_t = 1e-6, 1.29236204e-10
    r_t = 200.0 * 2.0 * math.pi * 14e6 * l_t
    _load(doc, ana, (w, "Edge2"), kind="Parallel R-L-C", r=r_t, l=l_t,
          c=c_t)
    doc.recompute()
    res = nec2.run(ana, sol, workdir=os.path.join(wd, "ro_q200"))
    lp = getattr(res, "load_power", None)
    lines, out = _run_files(res)
    fk = fr_card(lines)
    blocks = freq_blocks(out)
    buds = budget_rows(out)
    label_off = max(abs(b[0] / f - 1.0) for b, f in zip(blocks, fk))
    check("Q-200 trap, 13.9915 MHz + 1 kHz steps, through Run: all 19 "
          "frequencies shown, at the FR card's frequencies (NEC's labels "
          "{0:.0f} ppm off them)".format(label_off * 1e6),
          lp is not None and len(fk) == len(blocks) == 19
          and all(lp["check"]["ok_per_freq"])
          and all(abs(a_ - b_) < 1e-3 for a_, b_ in zip(lp["freq_hz"], fk))
          and label_off > 20e-6,
          (lp["check"]["reason"] if lp else "no read-out")[:200])
    # The instrument can see both mistakes on THIS engine's output, or the
    # check above proves nothing: Z at NEC's printed labels, and Z at the
    # OTHER engine's omega, each refuse >= 5 of the 19 (this file's own sum).
    other = [e for e in OMEGA_SCALE if e != ENGINE][0]
    tag_t, seg_t = int(res.meta["loads"][0]["tag"]), int(
        res.meta["loads"][0]["seg"])

    def refusals(f_of, sc):
        n_ = 0
        for k, (f_lab, blk) in enumerate(blocks):
            i = current_at(blk, tag_t, seg_t)
            p = 0.5 * abs(i) ** 2 * z_parallel(r_t, l_t, c_t, f_of(k, f_lab),
                                               sc).real
            st = buds[k]["STRUCTURE LOSS"]
            n_ += abs(p - st) > RO_SUM_TOL * st
        return n_

    n_label = refusals(lambda k, f_lab: f_lab, scale)
    n_other = refusals(lambda k, f_lab: fk[k], OMEGA_SCALE[other])
    n_right = refusals(lambda k, f_lab: fk[k], scale)
    check("...and on this engine's output Z at NEC's printed labels would be "
          "refused at {0}/19, Z at {1}'s omega at {2}/19 — at the FR card "
          "and {3}'s own omega, {4}".format(n_label, other, n_other, ENGINE,
                                            n_right),
          n_label >= 5 and n_other >= 5 and n_right == 0, "")
    FreeCAD.closeDocument(doc.Name)



def _placement(nec, wd):
    """Anchor 7: placement re-derived on every write."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO
    from emstudio.solvers.nec2 import writer as W

    print("-- 7. placement survives re-segmentation; decks change by one line")
    doc = FreeCAD.newDocument("ldgate_place")
    ana, sol, wire = _whip(doc)
    p0 = os.path.join(wd, "pl0.nec")
    before = _deck(ana, sol, p0)
    coil = _load(doc, ana, (wire, "Edge2"), l=39e-6)
    with_load = _deck(ana, sol, os.path.join(wd, "pl1.nec"))
    extra = [l for l in with_load if l not in before]
    gone = [l for l in before if l not in with_load]
    check("a load on an edge that is already odd adds exactly its LD card",
          len(extra) == 1 and extra[0].startswith("LD 0,2,1,1,") and not gone,
          "added {0}, removed {1}".format(extra, gone))
    ff = os.path.join(wd, "pl_ff.nec")
    W.write_nec_farfield(ana, sol, ff, WHIP_F0)
    with open(ff) as fh:
        ff_ld = [l for l in fh.read().splitlines() if l.startswith("LD ")]
    check("the far-field (pattern) deck carries the same load card",
          bool(ff_ld) and ff_ld == [l for l in with_load
                                    if l.startswith("LD ")], repr(ff_ld))

    # Values reach the card as typed, to 9 significant figures: nec2c's own
    # printout keeps only five, so only the deck text can show this.
    # (Nine figures typed, so a 9-figure card is exact up to float noise; a
    # 6-figure card is ~1e-7 out and fails the 1e-8 bound.)
    coil.Inductance = "38.9987123 uH"
    coil.Resistance = "4.87654321 Ohm"
    typed = _deck(ana, sol, os.path.join(wd, "pl_9.nec"))
    cards = lumped_cards(typed)
    v = cards[0][4] if len(cards) == 1 and len(cards[0][4]) == 3 else None
    check("the card carries the typed values to 9 significant figures",
          v is not None and abs(v[0] / 4.87654321 - 1.0) < 1e-8
          and abs(v[1] / 38.9987123e-6 - 1.0) < 1e-8 and v[2] == 0.0,
          repr(cards))
    _set(coil, "Series R-L-C", l=39e-6)

    # SegmentsPerWavelength 600 makes the 90 mm coil edge's natural count 2:
    # the odd-forcing is what keeps the load on the midpoint.
    for spw in (600, 1300, 400):
        sol.SegmentsPerWavelength = spw
        rep = {}
        lines = _deck(ana, sol, os.path.join(wd, "pl_s.nec"), report=rep)
        lr = rep["loads"][0]
        gw2 = [l for l in lines if l.startswith("GW 2,")][0]
        n2 = int(gw2.split(",")[1])
        off = math.dist(lr["at_m"], lr["edge_mid_m"])
        # The CARD, read here, against this file's own location of the
        # segment at 1.2 m — not only the product's report of itself.
        cards = lumped_cards(lines)
        ldc = list(cards[0][1:4]) if len(cards) == 1 else [None] * 3
        own = min(gw_segments(lines),
                  key=lambda t: math.dist(t[2], (0, 0, WHIP_COIL_MM / 1e3)))
        check("SegmentsPerWavelength {0}: coil edge {1} segment(s), the card "
              "loads segment {2} — the one this file finds at 1.2 m".format(
                  spw, n2, ldc[1]),
              n2 % 2 == 1 and tuple(ldc) == (own[0], own[1], own[1])
              and math.dist(own[2], (0, 0, WHIP_COIL_MM / 1e3)) < 1e-9
              and off < 1e-9,
              "card {0}, own {1}, report offset {2:.3g} m".format(
                  ldc, own[:2], off))

    doc.removeObject(coil.Name)
    after = _deck(ana, sol, os.path.join(wd, "pl2.nec"))
    frozen = WHIP_V1140_DECK.splitlines()

    def _ndiff(lines):
        return (sum(x != y for x, y in zip(lines, frozen))
                + abs(len(lines) - len(frozen)))

    check("no load: the deck is the v1.14.0 writer's, byte for byte — before "
          "a load was added AND after it was removed",
          before == frozen and after == frozen,
          "{0} / {1} line(s) differ".format(_ndiff(before), _ndiff(after)))
    FreeCAD.closeDocument(doc.Name)

    # A CURVED edge: the load rides the chord nearest the edge midpoint.
    doc = FreeCAD.newDocument("ldgate_arc")
    feed = doc.addObject("Part::Feature", "Feed")
    feed.Shape = Part.makeLine(FreeCAD.Vector(0, 0, -250), FreeCAD.Vector(0, 0, 250))
    arc = doc.addObject("Part::Feature", "Arc")
    arc.Shape = Part.makeCircle(300.0, FreeCAD.Vector(0, 600, 0),
                                FreeCAD.Vector(0, 0, 1), 0.0, 180.0)
    ana = A.makeAnalysis(doc)
    ana.FrequencyStart = "250 MHz"
    ana.FrequencyStop = "350 MHz"
    ana.FrequencyPoints = 3
    mat = M.makeMaterial(doc, ana, category="Metal (PEC)")
    mat.References = [(feed, "Edge1"), (arc, "Edge1")]
    mat.WireRadius = "2 mm"
    port = P.makeLumpedPort(doc, ana)
    port.References = [(feed, "Edge1")]
    sol = SO.makeSolverNEC2(doc, ana)
    # Referenced as the WHOLE object (one edge): the accept path of the
    # "whole object" rule; the per-edge form is the whip's.
    _load(doc, ana, (arc, ""), r=50.0)
    doc.recompute()
    rep = {}
    try:
        lines = _deck(ana, sol, os.path.join(wd, "arc.nec"), report=rep)
    except W.LoadModelError as exc:
        lines = None
        why = str(exc)[:160]
    check("a load on a whole single-edge object is accepted (as Edge1)",
          lines is not None, "" if lines is not None else why)
    if lines is None:
        FreeCAD.closeDocument(doc.Name)
        return
    lr = rep["loads"][0]
    gw = [l for l in lines if l.startswith("GW {0:d},".format(lr["tag"]))][0]
    v = [float(x) for x in gw[3:].split(",")]
    chord = math.dist(v[2:5], v[5:8])
    off = math.dist(lr["at_m"], lr["edge_mid_m"])
    n_arc = sum(1 for l in lines if l.startswith("GW ")) - 1
    check("curved edge ({0} chords): the load sits within half a chord of the "
          "arc midpoint, on an odd-count chord".format(n_arc),
          n_arc > 3 and int(v[1]) % 2 == 1 and off <= 0.5 * chord + 0.002,
          "offset {0:.3g} m, chord {1:.3g} m".format(off, chord))
    arc_note = W.load_notes(rep["loads"], (250e6, 350e6, 3))
    check("the arc's note says how far off the midpoint the load sits",
          any("{0:.3g} mm from the edge's midpoint".format(off * 1e3) in n
              for n in arc_note), repr(arc_note)[:200])
    rows = loading_table(nec.run(lines))
    check("the engine loads exactly that chord's centre segment",
          len(rows) == 1 and rows[0]["tag"] == lr["tag"]
          and rows[0]["frm"] == rows[0]["thru"] == (int(v[1]) + 1) // 2,
          repr(rows))
    FreeCAD.closeDocument(doc.Name)


# ---------------------------------------------------------------------------
# 11. a load on a transmission-line END (2026-10-21)
# ---------------------------------------------------------------------------
#: How many tolerances a WRONG placement rule must miss the engine by, at
#: EVERY swept frequency, for the right rule's agreement to mean anything.
#: The rules a writer could wrongly follow: the load ACROSS the line's
#: terminals (a termination), the load IGNORED, and — on a fed segment — the
#: load in series with the SOURCE, or in the line's branch. Measured
#: 2026-10-21 on both engines with these very geometries: the closest wrong
#: rule missed by 24 tolerances (the LPDA's fed element, its load ignored, a
#: 25 - j40 ohm part at 150 MHz) and every other by 45 to 7,650; the right
#: rule sat at 0.35 or under. 10 leaves the closest case 2.4x of headroom
#: while still failing a geometry where the rules cannot be told apart — a
#: near-open line end carries almost no current, and a load there separates
#: the rules by as little as 1.3 tolerances (design probe, 2026-10-20).
LINE_RULE_MISS = 10.0

#: NEC-2's speed of light, for a line's electrical length. nec2c takes the
#: line's wavelength from CVEL = 299.8e6 m/s (it PRINTS lambda = 1.9987 m at
#: 150 MHz — the only evidence for it), and nec2++ from its own
#: c = 299,795,638 m/s, which is the same thing at OMEGA_SCALE (its whole
#: solution is nec2c's 14.55 ppm higher in frequency; see the docstring). So
#: the phase here is 2*pi*f*OMEGA_SCALE*length/NEC_CVEL on both engines.
#: ⚠ Not MEASURED by this gate: on these lines the exact c fits the
#: calibration as well (0.26 vs 0.12 of the tolerance, design review), so no
#: check — and no mutation — claims to tell the two apart.
NEC_CVEL = 299.8e6

#: The LPDA every 11b check uses: the template at 130-170 MHz (7 elements,
#: 6 crossed 76.1 ohm lines, the source on the shortest element, which is
#: also a line end), swept at three points inside the band.
LPDA_BAND = (130e6, 170e6)
LINE_SWEEP = ("140 MHz", "160 MHz", 3)


def _tol1(z):
    """The gate's tolerance on ONE printed Zin (five figures): the same
    2e-4 relative + 0.01 ohm the identity uses per Zin."""
    return 2e-4 * abs(z) + 0.01


def _par(a, b):
    return a * b / (a + b)


def _line_in(z_load, z0, beta_l):
    """Input impedance of a lossless line of characteristic impedance ``z0``
    and electrical length ``beta_l`` (rad) terminated in ``z_load`` — the
    textbook formula, no NEC-2 in it."""
    t = math.tan(beta_l)
    return z0 * (z_load + 1j * z0 * t) / (z0 + 1j * z_load * t)


def _solve(a, b):
    """x with a x = b: complex Gauss elimination with partial pivoting
    (pure Python: the gate takes no numpy dependency for a 7 x 7)."""
    n = len(b)
    m = [list(a[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if m[p][c] == 0:
            raise ZeroDivisionError("singular matrix at column {0}".format(c))
        m[c], m[p] = m[p], m[c]
        for r in range(c + 1, n):
            f = m[r][c] / m[c][c]
            for k in range(c, n + 1):
                m[r][k] -= f * m[c][k]
    x = [0j] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][k] * x[k]
                              for k in range(r + 1, n))) / m[r][r]
    return x


def _inverse(a):
    n = len(a)
    cols = [_solve(a, [1.0 if i == j else 0.0 for i in range(n)])
            for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def freq_blocks(txt):
    """[(f_hz, the output text for that frequency)] — split at each FREQUENCY
    line (both engines' spellings, _FREQ), so a per-frequency table (the
    currents) is read from its own frequency."""
    ms = list(_FREQ.finditer(txt))
    return [(float(m.group(1)) * 1e6,
             txt[m.start():(ms[i + 1].start() if i + 1 < len(ms)
                            else len(txt))])
            for i, m in enumerate(ms)]


def network_rows(txt):
    """[(tag1, abs seg1, tag2, abs seg2, type)] from the FIRST NETWORK DATA
    table, [] when there is none. A row is four integers (FROM tag and
    segment, TO tag and segment — ABSOLUTE segment numbers, counted over
    every wire), the line's numbers, then its type word (STRAIGHT /
    CROSSED); the table ends at the first line that is not a row once a row
    was read. nec2c 1.3.1 and nec2++ 2.3.4 print the same layout (measured
    2026-10-21; both are pinned by the 'order' fixtures in section 0)."""
    lines = txt.splitlines()
    k = next((i for i, l in enumerate(lines) if "NETWORK DATA" in l), None)
    if k is None:
        return []
    out = []
    for l in lines[k + 1:]:
        t = l.split()
        if len(t) >= 6 and all(x.isdigit() for x in t[:4]) \
                and t[-1].isalpha():
            out.append(tuple(int(x) for x in t[:4]) + (t[-1],))
        elif out:
            break
    return out


def _abs_to_local(deck_lines):
    """{absolute segment: (tag, local segment)} from the GW cards — NEC-2
    numbers segments over all wires in card order, the NETWORK DATA table
    prints those, the TL and LD cards use (tag, local)."""
    out, n = {}, 0
    for line in deck_lines:
        if line.startswith("GW "):
            tag, nseg = (int(v) for v in line[3:].split(",")[:2])
            for s in range(1, nseg + 1):
                n += 1
                out[n] = (tag, s)
    return out


def _tl_card_ends(deck_lines):
    """[((tag1, seg1), (tag2, seg2))] of every TL card, as written."""
    out = []
    for line in deck_lines:
        if line.startswith("TL "):
            v = [int(float(x)) for x in line[3:].split(",")[:4]]
            out.append(((v[0], v[1]), (v[2], v[3])))
    return out


def _edge_mid_m(obj):
    """The midpoint of ``obj``'s single edge, in metres — from FreeCAD's own
    geometry, never from the writer."""
    e = obj.Shape.Edges[0]
    p = e.valueAt(0.5 * (e.FirstParameter + e.LastParameter))
    return (p.x / 1e3, p.y / 1e3, p.z / 1e3)


#: How close a segment centre must be to an edge midpoint to BE it. The deck
#: prints coordinates to six significant figures (``{:.6g}``: up to 5 um at
#: the LPDA's 1.58 m), so an exact match cannot be asked for; 0.1 mm is that
#: rounding x20 and still under 1/400 of the shortest segment _own_port is
#: used on (42.9 mm: 11a's D1, 900 mm in 21 segments; the LPDA's are 69 mm
#: and longer), so a neighbouring segment cannot pass. (Corrected in the
#: review round, 2026-10-25: this said 1/600 of 69 mm, forgetting 11a.)
_AT_M = 1e-4

#: "Y2Real / Y2Imag on 'Feeder 2-1'" in a run note or a creation warning:
#: the END (1 or 2) and the LINE a termination across it is to be set on.
_YPROP = re.compile(r"Y([12])Real / Y\1Imag on '([^']*)'")

#: "transmission line 'A'" / "transmission lines 'A', 'B' and 'C'" — the
#: product's way of naming the line(s) a load shares its segment with.
_LINE_LIST = re.compile(r"transmission lines? ((?:'[^']*'(?:, | and )?)+)")


def _yprops(text):
    """Sorted [(line Label, end)] of every Y1/Y2 property ``text`` names."""
    return sorted((label, int(end)) for end, label in _YPROP.findall(text))


def _line_lists(text):
    """Every "transmission line(s) '...'" list in ``text``, each as a sorted
    list of the names in it — so a check can require the EXACT set: the
    review round (2026-10-25) found the notes checked as a SUPERSET, and a
    note that ALSO named the wrong end, or every line in the analysis,
    passed."""
    return [sorted(re.findall(r"'([^']*)'", m.group(1)))
            for m in _LINE_LIST.finditer(text)]


def _own_port(deck_lines, obj):
    """(tag, seg) of the deck segment whose centre IS ``obj``'s edge midpoint
    — this file's own location (a straight edge with an odd segment count
    has a segment centre exactly there), or None when no segment centre is
    within _AT_M of it."""
    mid = _edge_mid_m(obj)
    tag, seg, at = min(gw_segments(deck_lines),
                       key=lambda s: math.dist(s[2], mid))
    return (tag, seg) if math.dist(at, mid) < _AT_M else None


def _try_deck(ana, sol, path):
    """(deck lines, notes, report loads, None) — or (None, [], [], 'why') when
    the product refuses: a refusal must fail a NAMED check, never crash the
    gate (a restored line-end refusal is a mutation this section exists to
    catch)."""
    from emstudio.solvers.nec2 import writer as W

    rep = {}
    try:
        _p, sweep, _z0 = W.write_nec(ana, sol, path, report=rep)
    except Exception as exc:                                 # noqa: BLE001
        return None, [], [], "{0}: {1}".format(type(exc).__name__, exc)[:200]
    with open(path) as fh:
        lines = fh.read().splitlines()
    return lines, W.load_notes(rep["loads"], sweep), rep["loads"], None


def _set_sweep(ana, sweep=LINE_SWEEP):
    ana.FrequencyStart, ana.FrequencyStop, ana.FrequencyPoints = sweep


#: The three loads every line-end case is solved with: a lossy coil, a
#: capacitor (the series matching part the fed-element note is about) and a
#: frequency-independent R + jX — each through its own NEC-2 card type.
_LINE_LOADS = (
    ("series 5 ohm + 100 nH", dict(kind="Series R-L-C", r=5.0, l=100e-9),
     lambda f, s: z_series(5.0, 100e-9, 0.0, f, s)),
    ("series 10 pF", dict(kind="Series R-L-C", c=10e-12),
     lambda f, s: z_series(0.0, 0.0, 10e-12, f, s)),
    ("fixed 25 - j40 ohm", dict(kind="Fixed R + jX", r=25.0, x=-40.0),
     lambda f, s: complex(25.0, -40.0)),
)


def _ortho_doc(doc):
    """(analysis, solver, D1, D2, line) — the INDEPENDENT anchor's geometry:
    D1 along y at the origin (fed at its centre), D2 along z at x = 2 m,
    joined by an ideal 300 ohm line 0.7 m long. Orthogonal and on each
    other's axis of symmetry, so neither has a tangential field on the other
    and the two do not couple (the reference self-check measures that)."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO
    from emstudio.objects import transmission_line as TL

    d1 = doc.addObject("Part::Feature", "D1")
    d1.Shape = Part.makeLine(FreeCAD.Vector(0, -450, 0),
                             FreeCAD.Vector(0, 450, 0))
    d2 = doc.addObject("Part::Feature", "D2")
    d2.Shape = Part.makeLine(FreeCAD.Vector(2000, 0, -300),
                             FreeCAD.Vector(2000, 0, 300))
    ana = A.makeAnalysis(doc)
    _set_sweep(ana)
    mat = M.makeMaterial(doc, ana, category="Metal (PEC)")
    mat.References = [(d1, "Edge1"), (d2, "Edge1")]
    mat.WireRadius = "1 mm"
    port = P.makeLumpedPort(doc, ana)
    port.References = [(d1, "Edge1")]
    line = TL.makeTransmissionLine(doc, ana, references=[(d1, "Edge1"),
                                                         (d2, "Edge1")],
                                   z0_ohm=300.0)
    line.LineLength = "700 mm"
    line.Label = "Phasing line"
    sol = SO.makeSolverNEC2(doc, ana)
    doc.recompute()
    return ana, sol, d1, d2, line


def _line_ends_gate(nec, wd):
    """11. A load on a transmission-line END: the INDEPENDENT anchor (11a),
    the PRODUCT path on the LPDA template (11b), a curved line end and a
    base-fed whip with a line on its fed edge (11c)."""
    _line_ortho(nec, wd)
    _line_lpda(nec, wd)
    _line_shapes(nec, wd)


def _line_ortho(nec, wd):
    """11a. Two orthogonal dipoles and one line: circuit theory, no matrix.

    The prediction is the two dipoles' OWN input impedances Z1 and Z2 (decks
    written here from the product's GW cards, one dipole each) and the
    textbook lossless line Zt(Z) from the TransmissionLine OBJECT's Z0 and
    LineLength — never from the TL card:
        far end (the load on D2):  Zin = Z1 || Zt(Z2 + Z_L)
        fed end (the load on D1):  Zin = (Z1 + Z_L) || Zt(Z2)
    i.e. the load in series with its WIRE, the line across the segment's
    gap — at the fed end the source drives the line and the loaded wire in
    parallel, so the load is NOT in series with the source. A writer that
    put the load anywhere else (across the line, in series with the source,
    in the line's branch) or dropped it must miss by LINE_RULE_MISS.

    Since the review round (2026-10-25) also: the creation warning's own
    recipe for a termination ACROSS the line (the Y1/Y2 it names) solved
    through the product at each dipole, against the same textbook circuit;
    and a run with BOTH dipoles excited, where the fed note's "add the
    part's impedance to Zin" must not be called exact."""
    import FreeCAD

    from emstudio.objects import ports as P
    from emstudio.solvers.nec2 import writer as W

    print("-- 11a. a load on a line end: two orthogonal dipoles (no matrix)")
    scale = OMEGA_SCALE[ENGINE]
    doc = FreeCAD.newDocument("ldgate_ortho")
    ana, sol, d1, d2, line = _ortho_doc(doc)
    calib, _n, _l, why = _try_deck(ana, sol, os.path.join(wd, "or_0.nec"))
    if calib is None:
        check("orthogonal pair: the product writes the line deck", False, why)
        FreeCAD.closeDocument(doc.Name)
        return
    p1, p2 = _own_port(calib, d1), _own_port(calib, d2)
    if p1 is None or p2 is None:
        check("orthogonal pair: each dipole's centre is a segment centre",
              False, "D1 {0}, D2 {1}".format(p1, p2))
        FreeCAD.closeDocument(doc.Name)
        return
    gw = {int(l[3:].split(",")[0]): l for l in calib if l.startswith("GW ")}
    fr = [l for l in calib if l.startswith("FR ")][0]

    def ref(tags, port):
        # this file's own deck: the product's wires, no line, no load, 1 V
        # on the segment THIS file located
        return zin_rows(nec.run(
            ["CE"] + [gw[t] for t in tags] + ["GE 0",
             "EX 0,{0:d},{1:d},0,1.,0.".format(*port), fr, "XQ", "EN"]))

    z1 = [z for _f, z, _i in ref([p1[0]], p1)]
    z2 = [z for _f, z, _i in ref([p2[0]], p2)]
    z1b = [z for _f, z, _i in ref([p1[0], p2[0]], p1)]
    coupling = max((abs(a - b) / _tol1(a) for a, b in zip(z1, z1b)),
                   default=float("inf"))
    check("reference self-check: the orthogonal dipoles do not couple — D1's "
          "Zin with D2 beside it is D1's alone (error/tolerance <= 0.1)",
          len(z1) == len(z1b) == 3 and coupling <= 0.1,
          "worst {0:.3g} of the tolerance; ports {1} {2}".format(
              coupling, p1, p2))
    z0 = float(line.Z0.getValueAs("Ohm"))
    length = float(line.LineLength.getValueAs("m"))

    def zt(z, f):
        return _line_in(z, z0, 2.0 * math.pi * f * scale * length / NEC_CVEL)

    rows0 = zin_rows(nec.run(calib))
    err = [abs(z - _par(z1[i], zt(z2[i], f))) / _tol1(z)
           for i, (f, z, _c) in enumerate(rows0)]
    check("orthogonal pair, line and no load: Zin = Z1 || Zt(Z2), the "
          "textbook line from the object's Z0 and LineLength (calibration)",
          len(err) == len(z1) == len(z2) == 3 and max(err) <= 1.0,
          "worst error/tolerance {0:.3f}".format(max(err, default=-1.0)))

    # The two ends, each with the three loads. hyps: name -> prediction;
    # "wire" is the rule NEC-2 follows, every other one must miss.
    one_port_note = ""
    for end, wire in (("far", d2), ("fed", d1)):
        worst, wrong, why = 0.0, {}, ""
        n_rows = 0
        for _name, vals, zf in _LINE_LOADS:
            ld = _load(doc, ana, (wire, "Edge1"), **vals)
            lines, notes, _l, why_l = _try_deck(
                ana, sol, os.path.join(wd, "or_{0}.nec".format(end)))
            if end == "fed" and vals is _LINE_LOADS[1][1]:
                # kept for the two-port check below: the SAME load's fed
                # note with one port excited
                one_port_note = next((t for t in notes if t.startswith(
                    "Load '{0}' is on the FEED".format(ld.Label))), "")
            doc.removeObject(ld.Name)
            if lines is None:
                why = why or why_l
                continue
            for i, (f, z, _c) in enumerate(zin_rows(nec.run(lines))):
                zl = zf(f, scale)
                if end == "far":
                    hyp = {"wire": _par(z1[i], zt(z2[i] + zl, f)),
                           "across the line": _par(z1[i],
                                                   zt(_par(z2[i], zl), f)),
                           "ignored": _par(z1[i], zt(z2[i], f))}
                else:
                    hyp = {"wire": _par(z1[i] + zl, zt(z2[i], f)),
                           "in series with the source":
                               zl + _par(z1[i], zt(z2[i], f)),
                           "in the line's branch":
                               _par(z1[i], zt(z2[i], f) + zl),
                           "ignored": _par(z1[i], zt(z2[i], f))}
                n_rows += 1
                worst = max(worst, abs(z - hyp["wire"]) / _tol1(z))
                for h, p in hyp.items():
                    if h != "wire":
                        e = abs(z - p) / _tol1(z)
                        wrong[h] = min(wrong.get(h, e), e)
        check("orthogonal pair, the load on the {0} end: Zin = {1} at all 3 "
              "frequencies, for {2} loads (series R-L, series C, fixed R + jX)"
              .format(end, "Z1 || Zt(Z2 + Z_L)" if end == "far"
                      else "(Z1 + Z_L) || Zt(Z2)", len(_LINE_LOADS)),
              n_rows == 3 * len(_LINE_LOADS) and worst <= 1.0,
              "{0} rows; worst error/tolerance {1:.3f}{2}".format(
                  n_rows, worst, "; " + why if why else ""))
        check("orthogonal pair, the {0} end: every wrong rule ({1}) misses "
              "the engine by more than {2:g} tolerances at every frequency"
              .format(end, ", ".join(sorted(wrong)) or "none", LINE_RULE_MISS),
              n_rows == 3 * len(_LINE_LOADS) and len(wrong) == (
                  2 if end == "far" else 3)
              and min(wrong.values()) > LINE_RULE_MISS,
              ", ".join("{0} {1:.1f}".format(h, v)
                        for h, v in sorted(wrong.items())))

    # The creation warning's OWN recipe for a termination ACROSS the line,
    # through the product and the engine (review round, 2026-10-25). Before
    # it, every line in every gate had Y1 = Y2 = 0: a TL card that wrote Y1
    # and Y2 swapped — sending the user's termination to the OTHER dipole —
    # passed them all, and the warning's "Y2 at this end" was held only to
    # this file's reading of the References order, never to an engine. So
    # at each dipole: take the ONE property the warning names, set it to
    # 1/R_T on the line it names, solve, and require the textbook circuit
    # with R_T ACROSS the line at THAT dipole — and the same R_T at the other
    # dipole to miss by LINE_RULE_MISS (measured by review: 1,650 or more).
    r_t = 50.0
    worst_t, miss_t, named, n_t = 0.0, float("inf"), [], 0
    for wire in (d2, d1):
        props = _yprops(W.line_end_load_warning(ana, wire, "Edge1") or "")
        named.append(props)
        if len(props) != 1 or props[0][0] != line.Label:
            continue
        prop = "Y{0}Real".format(props[0][1])
        setattr(line, prop, 1.0 / r_t)
        doc.recompute()
        lines, _n, _l, why_t = _try_deck(
            ana, sol, os.path.join(wd, "or_y{0}.nec".format(props[0][1])))
        setattr(line, prop, 0.0)
        doc.recompute()
        if lines is None:
            named.append(why_t)
            continue
        for i, (f, z, _c) in enumerate(zin_rows(nec.run(lines))):
            at_d2 = _par(z1[i], zt(_par(z2[i], r_t), f))
            at_d1 = _par(_par(z1[i], r_t), zt(z2[i], f))
            right, other = (at_d2, at_d1) if wire is d2 else (at_d1, at_d2)
            worst_t = max(worst_t, abs(z - right) / _tol1(z))
            miss_t = min(miss_t, abs(z - other) / _tol1(z))
            n_t += 1
    check("the creation warning's recipe for a {0:g} ohm termination ACROSS "
          "the line, applied through the product at each dipole (the one "
          "Y1/Y2 property it names set to {1:g} S): D2, Zin = Z1 || Zt(Z2 || "
          "R); D1, Zin = Z1 || R || Zt(Z2); the same R at the other dipole "
          "misses by more than {2:g} tolerances".format(
              r_t, 1.0 / r_t, LINE_RULE_MISS),
          n_t == 6 and worst_t <= 1.0 and miss_t > LINE_RULE_MISS,
          "named {0}; {1} rows; worst error/tolerance {2:.3f}; the other "
          "end {3:.1f} tolerances off".format(named, n_t, worst_t, miss_t))

    # TWO excited ports (review round, 2026-10-25): with one, a series part
    # at an ideal source adds its impedance to Zin exactly; with two it also
    # changes the other port's current through the coupling (measured with
    # nec2c, two coupled dipoles: 65 and 134 ohm off) — so the fed note and
    # the warning must drop "exact" and say why. No engine run: the words.
    port2 = P.makeLumpedPort(doc, ana)
    port2.References = [(d2, "Edge1")]
    port2.Excited = True
    ld = _load(doc, ana, (d1, "Edge1"), **_LINE_LOADS[1][1])
    doc.recompute()
    deck2, notes2, _l, why2 = _try_deck(ana, sol,
                                        os.path.join(wd, "or_2ex.nec"))
    two_note = next((t for t in notes2 if t.startswith(
        "Load '{0}' is on the FEED".format(ld.Label))), "")
    two_warn = W.line_end_load_warning(ana, d1, "Edge1") or ""
    n_ex = len([c for c in deck2 or [] if c.startswith("EX ")])
    approx = "with 2 ports excited either is only an approximation"
    check("two excited ports: the fed line-end note and the creation warning "
          "say adding the part's impedance to Zin is only an approximation "
          "(the part changes the other port's current) and never 'exact'; "
          "with one port the same load's note says exact, while it is the "
          "only port excited",
          n_ex == 2 and approx in two_note and approx in two_warn
          and "exact" not in two_note + two_warn
          and "NOT in series with the source" in two_note
          and "exact for a part in series with the source while it is the "
          "only port excited" in one_port_note,
          "{0} EX cards{1}; notes {2!r}; one port {3!r}".format(
              n_ex, "; " + why2 if why2 else "", two_note[-260:],
              one_port_note[-160:]))
    doc.removeObject(ld.Name)
    doc.removeObject(port2.Name)
    FreeCAD.closeDocument(doc.Name)


def _lpda_ports(doc, ana, deck_lines):
    """This file's own reading of the LPDA's N-port: (ports [(tag, seg)] in
    tag order, {element object name: port index}, the fed port index, the
    lines [(i, j, Z0, crossed, length_m, Y1, Y2)]) — every number from the
    FreeCAD OBJECTS (edge midpoints, the TransmissionLine properties), the
    deck only for which segment centre sits at each midpoint."""
    from emstudio.objects import query

    els = [o for o in doc.Objects if o.TypeId == "Part::Feature"
           and o.Name.startswith("Element")]
    own = {o.Name: _own_port(deck_lines, o) for o in els}
    if None in own.values():
        raise RuntimeError("an element centre is no segment centre: "
                           "{0}".format(own))
    ports = sorted(set(own.values()))
    index = {name: ports.index(p) for name, p in own.items()}
    fed_obj = query.get_ports(ana)[0].References[0][0]
    lines = []
    for tl in query.get_transmission_lines(ana):
        (o1, _s1), (o2, _s2) = tl.References
        length = float(tl.LineLength.getValueAs("m"))
        if length == 0.0:
            # NEC-2's rule for LineLength 0: the straight distance between
            # the two connection segments — measured here between the
            # element midpoints THIS file located
            length = math.dist(_edge_mid_m(o1), _edge_mid_m(o2))
        lines.append((index[o1.Name], index[o2.Name],
                      float(tl.Z0.getValueAs("Ohm")), bool(tl.Crossed),
                      length, complex(tl.Y1Real, tl.Y1Imag),
                      complex(tl.Y2Real, tl.Y2Imag)))
    return ports, index, index[fed_obj.Name], lines


def _nport_zin(y_bare, lines, f, scale, ex, z_wire=None, y_across=None,
               z_source=0j):
    """Zin at port ``ex`` (1 V) of the bare structure's N-port (short-circuit
    admittances ``y_bare``, AS MEASURED — never symmetrised: a one-segment
    wire makes NEC-2's matrix non-reciprocal, design probe) joined by the
    ideal lines. ``z_wire`` {port: Z} is added in series with that port's
    WIRE (inside the structure: its open-circuit impedance matrix gains Z on
    the diagonal — the rule NEC-2 follows); ``y_across`` {port: Y} sits
    across that port's terminals (a termination — the rule it does not);
    ``z_source`` is added in series with the source. Lines: Y11 = Y22 =
    -j Y0 cot(bl) (+ the end's shunt Y1 / Y2), Y12 = Y21 = j Y0 / sin(bl),
    its sign flipped when Crossed (NEC-2's crossed line: a 180-degree
    transposition), bl = 2 pi f x scale x length / NEC_CVEL."""
    n = len(y_bare)
    zs = _inverse(y_bare)
    for p, z in (z_wire or {}).items():
        zs[p][p] += z
    yt = _inverse(zs)
    for i, j, z0, crossed, length, y1, y2 in lines:
        bl = 2.0 * math.pi * f * scale * length / NEC_CVEL
        y0 = 1.0 / z0
        yt[i][i] += -1j * y0 / math.tan(bl) + y1
        yt[j][j] += -1j * y0 / math.tan(bl) + y2
        t = (-1.0 if crossed else 1.0) * 1j * y0 / math.sin(bl)
        yt[i][j] += t
        yt[j][i] += t
    for p, y in (y_across or {}).items():
        yt[p][p] += y
    # Port ex held at 1 V; every other port's wire current flows into its
    # lines (KCL at the gap: the row of yt times V is zero there).
    m = [list(r) for r in yt]
    m[ex] = [0j] * n
    m[ex][ex] = 1.0
    v = _solve(m, [1.0 if k == ex else 0j for k in range(n)])
    return 1.0 / sum(yt[ex][k] * v[k] for k in range(n)) + z_source


def _line_lpda(nec, wd):
    """11b. The PRODUCT path: the LPDA template, loads on its line ends."""
    import FreeCAD

    from emstudio.objects import query
    from emstudio.solvers import nec2
    from emstudio.solvers.nec2 import writer as W
    from emstudio.templates import lpda

    print("-- 11b. a load on a line end: the LPDA template (N-port theory)")
    scale = OMEGA_SCALE[ENGINE]
    doc = FreeCAD.newDocument("ldgate_lpda")
    ana = lpda.makeLPDA(doc, f_lo_hz=LPDA_BAND[0], f_hi_hz=LPDA_BAND[1])
    _set_sweep(ana)
    sol = _solver_of(ana)
    doc.recompute()
    base, _n, _l, why = _try_deck(ana, sol, os.path.join(wd, "lp_0.nec"))
    if base is None:
        check("LPDA: the product writes the template's deck", False, why)
        FreeCAD.closeDocument(doc.Name)
        return
    try:
        ports, index, ex, lines = _lpda_ports(doc, ana, base)
    except RuntimeError as exc:
        # every element centre must be a segment centre (odd counts): a
        # writer that stopped forcing them fails here, by name
        check("LPDA: every element centre is a segment centre of the deck",
              False, str(exc)[:200])
        FreeCAD.closeDocument(doc.Name)
        return
    n = len(ports)
    head = [l for l in base if l.startswith(("GW ", "GE", "GN"))]
    fr = [l for l in base if l.startswith("FR ")][0]
    # The bare structure, one deck per port (1 V there, no line, no load):
    # column k of the short-circuit admittance matrix is every port's
    # current, at each frequency.
    y = {}
    for k, (tag, seg) in enumerate(ports):
        txt = nec.run(["CE"] + head + ["EX 0,{0:d},{1:d},0,1.,0.".format(
            tag, seg), fr, "XQ", "EN"])
        for f, part in freq_blocks(txt):
            col = y.setdefault(round(f), [[0j] * n for _ in range(n)])
            for j, (t2, s2) in enumerate(ports):
                col[j][k] = current_at(part, t2, s2)
    fs = sorted(y)
    rows0 = zin_rows(nec.run(base))
    err = [abs(z - _nport_zin(y[round(f)], lines, f, scale, ex)) / _tol1(z)
           for f, z, _c in rows0]
    check("LPDA, no load: Zin = N-port theory from {0} bare decks and the "
          "{1} TransmissionLine objects (calibration of the model, the "
          "readers and Crossed)".format(n, len(lines)),
          n == 7 and len(lines) == 6 and len(err) == len(fs) == 3
          and max(err) <= 1.0,
          "worst error/tolerance {0:.3f}".format(max(err, default=-1.0)))

    els = {o.Label: o for o in doc.Objects if o.TypeId == "Part::Feature"}
    fed_label = [l for l, o in els.items() if index.get(o.Name) == ex][0]

    def lines_at(label):
        """[(line Label, end)] of the TransmissionLine objects whose
        References name ``label``'s element — this file's own reading."""
        out = []
        for tl in query.get_transmission_lines(ana):
            for end, (o, _s) in enumerate(tl.References, 1):
                if o.Label == label:
                    out.append((tl.Label, end))
        return out

    cases = (
        ("the middle element, where two lines meet", "Element 4",
         _LINE_LOADS[0]),
        ("the rear element", "Element 1",
         ("series 220 nH", dict(kind="Series R-L-C", l=220e-9),
          lambda f, s: z_series(0.0, 220e-9, 0.0, f, s))),
        ("the rear element", "Element 1",
         ("fixed 50 ohm", dict(kind="Fixed R + jX", r=50.0),
          lambda f, s: complex(50.0, 0.0))),
        ("the FED element (source, line and load on one segment)", fed_label,
         _LINE_LOADS[1]),
        ("the FED element (source, line and load on one segment)", fed_label,
         _LINE_LOADS[2]),
    )
    wrong, pins, all_notes, case_rows = {}, [], {}, {}
    tl_ends = _tl_card_ends(base)
    for where, label, (lname, vals, zf) in cases:
        obj = els[label]
        p = index[obj.Name]
        ld = _load(doc, ana, (obj, "Edge1"), **vals)
        deck, notes, _rep, why = _try_deck(
            ana, sol, os.path.join(wd, "lp_{0}.nec".format(p)))
        if deck is None:
            doc.removeObject(ld.Name)
            check("LPDA, {0} '{1}', {2}: Zin = the wire rule at all 3 "
                  "frequencies".format(where, label, lname), False, why)
            pins.append((label, "refused"))
            continue
        all_notes[(label, lname)] = (ld.Label, notes)
        worst = 0.0
        rows = zin_rows(nec.run(deck))
        case_rows[(label, lname)] = rows
        for f, z, _c in rows:
            zl = zf(f, scale)
            yb = y[round(f)]
            worst = max(worst, abs(z - _nport_zin(
                yb, lines, f, scale, ex, z_wire={p: zl})) / _tol1(z))
            hyp = {"across the line": _nport_zin(yb, lines, f, scale, ex,
                                                 y_across={p: 1.0 / zl}),
                   "ignored": _nport_zin(yb, lines, f, scale, ex)}
            if p == ex:
                hyp["in series with the source"] = _nport_zin(
                    yb, lines, f, scale, ex, z_source=zl)
            for h, pred in hyp.items():
                e = abs(z - pred) / _tol1(z)
                key = (h, "fed" if p == ex else "not fed")
                wrong[key] = min(wrong.get(key, e), e)
        check("LPDA, {0} '{1}', {2}: Zin = the wire rule (the load in series "
              "with the element's wire, the lines across the gap) at all 3 "
              "frequencies".format(where, label, lname),
              len(rows) == 3 and worst <= 1.0,
              "worst error/tolerance {0:.3f}".format(worst))
        # Placement, read off the CARDS (Zin resolves one segment off by only
        # 3-8 tolerances near an element centre — design probe): the LD card
        # on this file's own element centre, which the TL cards also name —
        # and, on the fed element, the EX card's — and the deck otherwise
        # the no-load deck, line for line (the TL cards did not move).
        cards = lumped_cards(deck)
        ldts = tuple(cards[0][1:3]) if len(cards) == 1 else None
        named = sorted({e for ends in _tl_card_ends(deck) for e in ends})
        exc = [tuple(int(v) for v in l[3:].split(",")[1:3])
               for l in deck if l.startswith("EX ")]
        extra = [l for l in deck if l not in base]
        pins.append((label, ldts, ports[p], ldts in named,
                     (exc == [ports[p]]) == (p == ex),
                     len(extra) == 1 and extra[0].startswith("LD ")
                     and len(deck) == len(base) + 1
                     and _tl_card_ends(deck) == tl_ends))
        doc.removeObject(ld.Name)
    check("LPDA: the wrong rules (across the line, ignored; on the fed "
          "element, in series with the source) miss the engine by more "
          "than {0:g} tolerances at every frequency of every case".format(
              LINE_RULE_MISS),
          len(wrong) == 5 and min(wrong.values()) > LINE_RULE_MISS,
          ", ".join("{0} ({1}) {2:.1f}".format(h, w, v)
                    for (h, w), v in sorted(wrong.items())))
    check("LPDA: each load's LD card is on THIS file's element centre, a "
          "segment the TL cards name (on the fed element, the EX card's), "
          "and the deck is the no-load deck plus that one card",
          len(pins) == len(cases) and all(
              len(t) == 6 and t[1] == t[2] and all(t[3:]) for t in pins),
          repr(pins)[:300])

    # A termination ACROSS a line, set the way the warning and the run notes
    # tell the user to (review round, 2026-10-25): the line at the rear
    # element, ITS end there given Y = 1/50 S, the LPDA otherwise without a
    # load. No gate solved a line with a non-zero Y1/Y2 before: this file's
    # own Y terms in _nport_zin were dead code, and a TL card writing Y1 and
    # Y2 swapped (the termination at the OTHER element) passed everything.
    # Required: the engine matches N-port theory through the line's own Y
    # (_nport_zin's y1/y2 terms, the Y read back off the object), AND the
    # same shunt ACROSS Element 1's port (y_across at this file's location —
    # another code path, so a wrong y1/y2 term here cannot pass), and the
    # same 0.02 S at the line's other element misses by LINE_RULE_MISS.
    # Beside it, the gap to the 50 ohm LOAD on Element 1 (the case above):
    # the 16 to 73 ohm the creation warning's comment quotes, on THIS engine.
    at_rear = lines_at("Element 1")
    tline = next((t for t in query.get_transmission_lines(ana)
                  if at_rear and t.Label == at_rear[0][0]), None)
    y_t = 1.0 / 50.0
    ok_y, detail_y = False, "Element 1's lines {0}".format(at_rear)
    if len(at_rear) == 1 and tline is not None:
        e_t = at_rear[0][1]
        other = tline.References[2 - e_t][0]        # the line's other end
        setattr(tline, "Y{0}Real".format(e_t), y_t)
        doc.recompute()
        deck_y, _n, _r, why_y = _try_deck(ana, sol,
                                          os.path.join(wd, "lp_y.nec"))
        try:
            lines_y = _lpda_ports(doc, ana, base)[3]
        except RuntimeError as exc:
            lines_y, why_y = None, str(exc)
        setattr(tline, "Y{0}Real".format(e_t), 0.0)
        doc.recompute()
        detail_y = why_y or ""
        if deck_y is not None and lines_y is not None:
            rows_y = zin_rows(nec.run(deck_y))
            here, there = index[els["Element 1"].Name], index[other.Name]
            r50 = {round(f): z for f, z, _c in
                   case_rows.get(("Element 1", "fixed 50 ohm"), [])}
            w_own = w_across = 0.0
            m_other, gaps = float("inf"), []
            for f, z, _c in rows_y:
                yb = y[round(f)]
                w_own = max(w_own, abs(z - _nport_zin(
                    yb, lines_y, f, scale, ex)) / _tol1(z))
                w_across = max(w_across, abs(z - _nport_zin(
                    yb, lines, f, scale, ex, y_across={here: y_t})) / _tol1(z))
                m_other = min(m_other, abs(z - _nport_zin(
                    yb, lines, f, scale, ex, y_across={there: y_t}))
                    / _tol1(z))
                if round(f) in r50:
                    gaps.append(abs(z - r50[round(f)]))
            ok_y = (len(rows_y) == 3 and w_own <= 1.0 and w_across <= 1.0
                    and m_other > LINE_RULE_MISS and len(gaps) == 3)
            detail_y = ("Y{0}Real on '{1}' = {2:g} S: worst error/tolerance "
                        "{3:.3f} (the line's own Y), {4:.3f} (across Element "
                        "1's port); at '{5}' {6:.1f} tolerances off; |Zin - "
                        "Zin with a 50 ohm LOAD on Element 1| = {7} ohm"
                        .format(e_t, tline.Label, y_t, w_own, w_across,
                                other.Label, m_other,
                                " / ".join("{0:.1f}".format(g)
                                           for g in gaps)))
    check("LPDA, a 50 ohm termination ACROSS the rear element's line, set "
          "as that line's own Y1/Y2 at Element 1 (0.02 S): Zin = N-port "
          "theory with the line's Y = the same shunt across Element 1's port; "
          "the same 0.02 S at the line's other element misses by more than "
          "{0:g} tolerances".format(LINE_RULE_MISS), ok_y, detail_y[:300])

    # The run notes (what the results pane and the Report view show). The
    # line names and the Y1/Y2 ends are required as the EXACT set — the
    # review round (2026-10-25) found them checked as a superset, so a note
    # that ALSO sent the user to the line's other end, or named every line
    # in the analysis, passed; and "in parallel" if and only if two lines
    # meet there; and the placement note's own ", where ... connect(s)".
    bad = []
    for (label, lname), (ld_label, notes) in sorted(all_notes.items()):
        placed = _note_of(notes, ld_label)
        text = " ".join(notes)
        if "in series with the line" in text.lower():
            bad.append((label, "says 'in series with the line'"))
        if label == fed_label:
            continue                      # the fed notes: the run check below
        mine = lines_at(label)
        names = sorted(t for t, _e in mine)
        end_note = next((t for t in notes if t.startswith(
            "Load '{0}' shares its deck segment".format(ld_label))), "")
        want = ["in series with the WIRE", "across the segment's gap",
                "in siemens", "right for a resistor, right at only one "
                "frequency for a coil or a capacitor"]
        miss = [w for w in want if w not in end_note]
        if placed is None or ", where transmission line" not in \
                placed.group(0) or _line_lists(placed.group(0)) != [names]:
            miss.append("placement note: ', where <exactly {0}> "
                        "connect'".format(names))
        if _line_lists(end_note) != [names]:
            miss.append("line names {0} != {1}".format(
                _line_lists(end_note), names))
        if _yprops(end_note) != sorted(mine):
            miss.append("Y ends {0} != {1}".format(_yprops(end_note),
                                                   sorted(mine)))
        if ("in parallel" in end_note) != (len(mine) > 1):
            miss.append("'in parallel' with {0} line(s)".format(len(mine)))
        if miss or "NOT in series with the source" in text:
            bad.append((label, lname, miss))
    check("LPDA run notes, not fed: EXACTLY the line(s) at the element named "
          "(placement note and line-end note) with EXACTLY the Y1/Y2 of "
          "THIS file's end of each, 'in series with the WIRE', 'in "
          "parallel' if and only if two lines meet, the resistor-only "
          "caveat — and nowhere 'in series with the line'",
          len(all_notes) == len(cases) and not bad, repr(bad)[:300])

    # T7: the FED element through Run Solver's own path (runner.run): the
    # wire rule in the product's Zin, and meta['notes'] saying plainly that
    # the load is NOT in series with the source and what a series matching
    # part needs instead — the owner's ruling (2026-10-20).
    fed = els[fed_label]
    ld = _load(doc, ana, (fed, "Edge1"), **_LINE_LOADS[1][1])
    try:
        res = nec2.run(ana, sol, workdir=os.path.join(wd, "run_lp"))
        zres = list(zip(res.freq, res.zin))
        rn = res.meta.get("notes") or []
    except Exception as exc:                                 # noqa: BLE001
        zres, rn = [], ["Run refused: {0}".format(exc)[:200]]
    worst = max((abs(complex(z) - _nport_zin(
        y[round(f)], lines, f, scale, ex,
        z_wire={ex: _LINE_LOADS[1][2](f, scale)})) / _tol1(complex(z))
        for f, z in zres), default=float("inf"))
    k = next((i for i, t in enumerate(rn)
              if t.startswith("Load '{0}' (".format(ld.Label))), None)
    place = rn[k] if k is not None else ""
    note = rn[k + 1] if k is not None and k + 1 < len(rn) else ""
    m = _NOTE.search(place)
    names = sorted(t for t, _e in lines_at(fed_label))
    # The remedy as the review round (2026-10-25) pinned it: "Delete the
    # load" FIRST and for BOTH routes (the Zin of this run already holds the
    # load; the Matching Designer's live sweep runs this analysis), and
    # "exact" only with the one-port qualifier.
    remedy = ["Delete the load; then either add the part's impedance to the "
              "Zin of a run without the load",
              "exact for a part in series with the source while it is the "
              "only port excited",
              "or design the match on that run with the System Matching "
              "Designer"]
    check("Run (runner.run) on the FED element: Zin = the wire rule at all 3 "
          "frequencies; the placement note (this file's segment, no 'in "
          "series with the source') is followed by one saying the load is "
          "NOT in series with the source, naming EXACTLY the line, with the "
          "remedy (delete the load first; then add the part's impedance to "
          "the Zin of a run without it — exact with one port excited — or "
          "design the match on that run with the Matching Designer)",
          len(zres) == 3 and worst <= 1.0 and m is not None
          and (int(m.group("tag")), int(m.group("seg"))) == ports[ex]
          and "in series with the source" not in place
          and _line_lists(place) == [names] and _line_lists(note) == [names]
          and "NOT in series with the source" in note
          and "in series with the WIRE" in note
          and all(r in note for r in remedy),
          "worst error/tolerance {0:.3f}; notes {1!r}".format(
              worst, rn[k:k + 2] if k is not None else rn)[:300])

    # The far-field (pattern) deck: the same LD card, the same TL cards.
    ff = os.path.join(wd, "lp_ff.nec")
    try:
        W.write_nec_farfield(ana, sol, ff, 150e6)
        with open(ff) as fh:
            ffl = fh.read().splitlines()
    except Exception as exc:                                 # noqa: BLE001
        ffl = ["error: {0}".format(exc)]
    deck, _n, _r, _w = _try_deck(ana, sol, os.path.join(wd, "lp_fed.nec"))
    deck = deck or []
    check("the far-field deck carries the fed element's LD card and the "
          "same TL cards as the sweep deck",
          bool([l for l in ffl if l.startswith("LD ")])
          and [l for l in ffl if l.startswith(("LD ", "TL "))]
          == [l for l in deck if l.startswith(("LD ", "TL "))],
          repr([l for l in ffl if l.startswith("LD ")]))
    doc.removeObject(ld.Name)

    # The creation warning (Analysis > Lumped Load shows it, keyed on the
    # EDGE): names the line(s) and THIS file's end's Y property, with the
    # resistor-only caveat; adds the source caveat on the fed element; says
    # nothing on a wire that is no line end.
    import Part
    stray = doc.addObject("Part::Feature", "Stray")
    stray.Shape = Part.makeLine(FreeCAD.Vector(0, 0, 500),
                                FreeCAD.Vector(0, 0, 900))
    warn = {lab: W.line_end_load_warning(ana, els[lab], "Edge1")
            for lab in ("Element 1", "Element 4", fed_label)}
    warn["Stray"] = W.line_end_load_warning(ana, stray, "Edge1")
    # EXACT sets of lines and Y ends, as for the run notes; and on the fed
    # element the remedy itself — "delete this load" first, for both routes.
    # Since 2026-10-25 a VERDICT: a line end on a fed edge follows the feed,
    # so source, line and load share the feed segment on a base-fed monopole
    # too, and the condition naming a base-fed exception (review round,
    # 2026-10-25) must be gone — 11c checks the whip's own warning.
    fed_want = ["NOT in series with the source",
                "This edge also carries the excited port, and a line end on "
                "a fed edge connects on the FEED segment, with the source",
                "delete this load; then either add the part's impedance to "
                "the Zin of a run without the load",
                "or design the match on that run with the System Matching "
                "Designer"]
    fed_gone = ["Where the line connects on the FEED segment",
                "in series with the source as usual",
                "The run notes say which"]
    bad = []
    for lab in ("Element 1", "Element 4", fed_label):
        w = warn[lab] or ""
        mine = lines_at(lab)
        want = ["in series with the WIRE, not across the line", "siemens",
                "right for a resistor"]
        want += fed_want if lab == fed_label else []
        miss = [x for x in want if x not in w]
        miss += ["still says {0!r}".format(x) for x in fed_gone if x in w]
        if _line_lists(w) != [sorted(t for t, _e in mine)]:
            miss.append("line names {0}".format(_line_lists(w)))
        if _yprops(w) != sorted(mine):
            miss.append("Y ends {0} != {1}".format(_yprops(w), sorted(mine)))
        if lab != fed_label and "excited port" in w:
            miss.append("the fed-edge sentence on an element with no port")
        if miss:
            bad.append((lab, miss))
    check("the creation warning names EXACTLY the line(s) and the Y1/Y2 of "
          "THIS file's end, with the resistor-only caveat; the fed element's "
          "adds the verdict 'NOT in series with the source' (the line end on "
          "the feed segment) with the remedy (delete this load first), and "
          "no base-fed exception; a wire that is no line end gets none",
          warn["Stray"] is None and not bad, repr(bad)[:300])
    doc.removeObject(stray.Name)

    # T6 — the CARD ORDER. A Conductor LPDA (an LD 5 card per element) with a
    # load on the middle element: NEC-2 starts a new loading set at an LD
    # card that follows another card, dropping the earlier set — silently
    # (measured on both engines). The product writes ONE LD block, then ONE
    # TL block; the engine's own tables must show every group survived.
    mat = query.get_materials(ana)[0]
    mat.Category = "Conductor"
    mat.Conductivity = 5.8e7
    mid = els["Element 4"]
    ld = _load(doc, ana, (mid, "Edge1"), **_LINE_LOADS[0][1])
    deck, _n, _r, why = _try_deck(ana, sol, os.path.join(wd, "lp_cu.nec"))
    deck = deck or []
    kinds = ["LD 5" if l.startswith("LD 5,") else l[:2]
             for l in deck if l.startswith(("LD ", "TL "))]
    first = next((i for i, l in enumerate(deck)
                  if l.startswith(("LD ", "TL "))), 0)
    block = deck[first:first + len(kinds)]
    out = nec.run(deck) if deck else ""
    rows = loading_table(out) if deck else []
    amap = _abs_to_local(deck)
    net = [(amap.get(r[1]), amap.get(r[3])) for r in network_rows(out)]
    check("card order, a Conductor LPDA with a load on the middle element: "
          "the {0} LD 5 cards, then the lumped card, then the {1} TL cards, "
          "as one block each; the engine's tables hold all {0} WIRE rows, the "
          "SERIES row with 'LOADED TWICE', and all {1} lines on the TL "
          "cards' segments".format(n, len(lines)),
          len(kinds) == 2 * n and block == [l for l in deck if l.startswith(
              ("LD ", "TL "))]
          and kinds == ["LD 5"] * n + ["LD"] + ["TL"] * (n - 1)
          and sorted(r["tag"] for r in rows if r["type"] == "WIRE")
          == list(range(1, n + 1))
          and [(r["tag"], r["frm"]) for r in rows if r["type"] == "SERIES"]
          == [ports[index[mid.Name]]]
          and any("LOADED TWICE" in r["note"] for r in rows)
          and net == _tl_card_ends(deck),
          (why or "") + repr([(r["tag"], r["type"]) for r in rows])[:200]
          + " net " + repr(net)[:120])
    # ...and the trap that order avoids is REAL on this engine (a reference
    # self-check: without it, the check above could pass on an engine that
    # never drops a group, and say nothing about the order).
    lds = [l for l in deck if l.startswith("LD ")]
    tls = [l for l in deck if l.startswith("TL ")]
    rest = [l for l in deck if not l.startswith(("LD ", "TL "))]
    k = rest.index(next(l for l in rest if l.startswith("EX "))) \
        if deck else 0
    split_ld = loading_table(nec.run(rest[:k] + lds[:-1] + tls + lds[-1:]
                                     + rest[k:])) if deck else []
    split_tl = network_rows(nec.run(rest[:k] + lds[:-1] + tls[:3]
                                    + lds[-1:] + tls[3:] + rest[k:])) \
        if deck else []
    check("reference self-check: the order trap is real on this engine — "
          "LD 5 / TL / LD 0 loads only the LD 0 (no WIRE row), and TL / LD / "
          "TL keeps only the lines after the LD card",
          [r["type"] for r in split_ld] == ["SERIES"]
          and len(split_tl) == len(tls) - 3 > 0,
          "{0} / {1}".format([r["type"] for r in split_ld], split_tl))
    doc.removeObject(ld.Name)

    # Run Solver's preflight builds the wire model (build_wire_model) before
    # it starts a run, and sends a build error it does not recognise to the
    # solid repair when the analysis also references a solid. A line on an
    # edge no material covers must reach it the SAME with a load in the
    # analysis as without one: the build passes, and the deck write refuses
    # the line by name. With a load the line ends are worked out during the
    # build (_attach_loads), and refusing it THERE sent it to the repair
    # (review round, 2026-10-25). No engine run.
    from emstudio.objects import transmission_line as TL

    lost = doc.addObject("Part::Feature", "Lost")
    lost.Shape = Part.makeLine(FreeCAD.Vector(0, 0, 500),
                               FreeCAD.Vector(0, 0, 900))
    bad_tl = TL.makeTransmissionLine(doc, ana, references=[
        (els["Element 2"], "Edge1"), (lost, "Edge1")])
    bad_tl.Label = "Bad line"
    doc.recompute()

    def attempt(fn):
        try:
            fn()
            return "passed"
        except Exception as exc:                             # noqa: BLE001
            return "{0}: {1}".format(type(exc).__name__, exc)

    pf = [attempt(lambda: W.build_wire_model(ana, sol)),
          attempt(lambda: W.write_nec(ana, sol,
                                      os.path.join(wd, "lp_bad0.nec")))]
    ld = _load(doc, ana, (els["Element 1"], "Edge1"), l=220e-9)
    doc.recompute()
    pf += [attempt(lambda: W.build_wire_model(ana, sol)),
           attempt(lambda: W.write_nec(ana, sol,
                                       os.path.join(wd, "lp_bad1.nec")))]
    check("a line on an edge no material covers, in an analysis with a load "
          "on a line end: the wire-model build (Run Solver's preflight) "
          "passes, as without the load, and the deck write refuses the line "
          "by name, word for word as without the load",
          pf[0] == pf[2] == "passed" and pf[1] == pf[3]
          and pf[1].startswith("WireModelError: transmission line 'Bad "
                               "line'"),
          " | ".join(pf)[:300])
    doc.removeObject(ld.Name)
    FreeCAD.closeDocument(doc.Name)


def _line_shapes(nec, wd):
    """11c. A curved line end, and a base-fed whip with a line on its fed
    edge."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO
    from emstudio.objects import transmission_line as TL

    print("-- 11c. a curved line end; a base-fed whip with a line on its "
          "fed edge")
    # A CURVED edge that is a line end: a discretised arc is many chords
    # under one edge key, and the load must sit on the chord the TL card
    # attaches to — the one carrying the arc's centre (one shared lookup in
    # the writer; a copy of it that took the LAST chord would split them).
    doc = FreeCAD.newDocument("ldgate_tlarc")
    feed = doc.addObject("Part::Feature", "Feed")
    feed.Shape = Part.makeLine(FreeCAD.Vector(0, 0, -250),
                               FreeCAD.Vector(0, 0, 250))
    arc = doc.addObject("Part::Feature", "Arc")
    arc.Shape = Part.makeCircle(300.0, FreeCAD.Vector(0, 600, 0),
                                FreeCAD.Vector(0, 0, 1), 0.0, 180.0)
    ana = A.makeAnalysis(doc)
    ana.FrequencyStart, ana.FrequencyStop, ana.FrequencyPoints = (
        "250 MHz", "350 MHz", 3)
    mat = M.makeMaterial(doc, ana, category="Metal (PEC)")
    mat.References = [(feed, "Edge1"), (arc, "Edge1")]
    mat.WireRadius = "2 mm"
    port = P.makeLumpedPort(doc, ana)
    port.References = [(feed, "Edge1")]
    TL.makeTransmissionLine(doc, ana, references=[(feed, "Edge1"),
                                                  (arc, "Edge1")],
                            z0_ohm=300.0)
    sol = SO.makeSolverNEC2(doc, ana)
    _load(doc, ana, (arc, "Edge1"), r=50.0)
    doc.recompute()
    lines, _n, _r, why = _try_deck(ana, sol, os.path.join(wd, "tlarc.nec"))
    ok, detail = False, why
    if lines is not None:
        mid = _edge_mid_m(arc)
        cards = lumped_cards(lines)
        ld_ts = tuple(cards[0][1:3]) if len(cards) == 1 else None
        arc_end = [e for ends in _tl_card_ends(lines) for e in ends
                   if e[0] != 1]
        gw = {int(l[3:].split(",")[0]): [float(v) for v in l[3:].split(",")]
              for l in lines if l.startswith("GW ")}
        own = None
        if ld_ts and ld_ts[0] in gw:
            v = gw[ld_ts[0]]
            chord = math.dist(v[2:5], v[5:8])
            centre = [s[2] for s in gw_segments(lines)
                      if s[:2] == (ld_ts[0], (int(v[1]) + 1) // 2)][0]
            own = (ld_ts[1] == (int(v[1]) + 1) // 2
                   and math.dist(centre, mid) <= 0.5 * chord + 0.002)
        out = nec.run(lines)
        rows = loading_table(out)
        amap = _abs_to_local(lines)
        net = [amap.get(r[3]) for r in network_rows(out)]
        ok = (len(gw) > 4 and ld_ts is not None and arc_end == [ld_ts]
              and own is True and len(rows) == 1
              and (rows[0]["tag"], rows[0]["frm"]) == ld_ts
              and net == [ld_ts])
        detail = "LD {0}, TL arc end {1}, engine load {2}, line {3}".format(
            ld_ts, arc_end, [(r["tag"], r["frm"]) for r in rows], net)
    check("a curved line end: the LD card and the TL card's end are one "
          "chord's centre segment, the chord at the arc's midpoint, and the "
          "engine loads it and connects the line there", ok, detail)
    FreeCAD.closeDocument(doc.Name)

    # A grounded whip FED AT ITS BASE with a line on its fed edge (a phasing
    # line between base-fed verticals): since 2026-10-25 the line end
    # connects on the FEED segment, with the source — _line_whip. And a
    # PASSIVE vertical, driven only through the line (the owner's ruling of
    # the same day): its line end connects at its BASE — _line_passive, on
    # the references _line_whip measured.
    _line_passive(nec, wd, _line_whip(nec, wd))


#: 11c's base-fed whip and the dipole it is joined to. The whip W stands on
#: perfect ground at the origin, 500 mm (about lambda/4 at 150 MHz), radius
#: 3 mm, fed at its base. D is a horizontal dipole along y, 900 mm long, its
#: centre at x = 2 m, z = 1 m. Why D does not couple to W: W and its image
#: are a z-directed source symmetric about the plane y = 0, and D's current
#: driven at its centre is EVEN in y — antisymmetric under that mirror — so
#: D's field on W, and W's field on D's driven mode, cancel; only D's odd
#: (un-driven) mode is excited by W, and it acts back on W at second order.
#: MEASURED by the reference self-check below, as the gate's own logs print
#: it: W's Zin moves 0.040 of the tolerance with D beside it on nec2c and
#: 0.071 on nec2++ (build-logs/tl-line-on-fed-edge-2026-10-20/linux/, vm/).
#: (That record's measure/geom_probe.log, a probe on hand decks of its own
#: — a 15-segment whip, a 1 mm dipole — that chose this geometry before the
#: check existed, gives 0.056.) The same symmetry keeps W's field off D's
#: driven mode, so D's Zin with a passive W beside it is D's alone too (the
#: passive self-check, _line_passive). A second vertical beside W would
#: couple at first order, and no formula without a matrix could predict the
#: pair.
WHIP_LINE_W = ((0.0, 0.0, 0.0), (0.0, 0.0, 500.0))
WHIP_LINE_D = ((2000.0, -450.0, 1000.0), (2000.0, 450.0, 1000.0))


def _whip_line_doc(doc, top_down=False, port_on="W", ground="Perfect"):
    """(analysis, solver, W, D, line) — 11c's anchor geometry
    (WHIP_LINE_W / WHIP_LINE_D), joined by an ideal 300 ohm line 0.7 m long
    named 'Phasing line', the port on W — or, ``port_on="D"``, on D, so W is
    a PASSIVE vertical fed only through the line (since 2026-10-25).
    ``top_down`` draws W from its tip to the ground, so the base is its LAST
    segment. ``ground``: "Perfect", or "Finite" (Sommerfeld, the solver's
    default soil) — a card check only: no engine runs a Finite deck here."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO
    from emstudio.objects import transmission_line as TL

    a, b = (FreeCAD.Vector(*p) for p in WHIP_LINE_W)
    w = doc.addObject("Part::Feature", "W")
    w.Shape = Part.makeLine(b, a) if top_down else Part.makeLine(a, b)
    d = doc.addObject("Part::Feature", "D")
    d.Shape = Part.makeLine(*(FreeCAD.Vector(*p) for p in WHIP_LINE_D))
    ana = A.makeAnalysis(doc)
    _set_sweep(ana)
    mat = M.makeMaterial(doc, ana, category="Metal (PEC)")
    mat.References = [(w, "Edge1"), (d, "Edge1")]
    mat.WireRadius = "3 mm"
    port = P.makeLumpedPort(doc, ana)
    port.References = [(w if port_on == "W" else d, "Edge1")]
    line = TL.makeTransmissionLine(doc, ana, references=[(w, "Edge1"),
                                                         (d, "Edge1")],
                                   z0_ohm=300.0)
    line.LineLength = "700 mm"
    line.Label = "Phasing line"
    sol = SO.makeSolverNEC2(doc, ana)
    sol.GroundType = [g for g in sol.getEnumerationsOfProperty("GroundType")
                      if g.startswith(ground)][0]
    doc.recompute()
    return ana, sol, w, d, line


def _on_ground(deck_lines, obj):
    """(tag, seg) of ``obj``'s deck segment standing on the ground — the
    one whose centre is nearest ``obj``'s ground-level vertex, located by
    THIS file from the GW cards (never from the EX card it is compared
    with). None when that is not the segment nearest the ground point at
    all (a writer that put ``obj``'s wire somewhere else)."""
    v = [p for p in (obj.Shape.Vertexes[0].Point, obj.Shape.Vertexes[-1].Point)
         if abs(p.z) < 1e-9][0]
    at = (v.x / 1e3, v.y / 1e3, 0.0)
    tag, seg, c = min(gw_segments(deck_lines), key=lambda s: math.dist(s[2],
                                                                      at))
    return (tag, seg) if c[2] > 0.0 and abs(c[0] - at[0]) < _AT_M \
        and abs(c[1] - at[1]) < _AT_M else None


def _line_whip(nec, wd):
    """11c (since 2026-10-25). A grounded whip fed at its BASE with a line
    on its fed edge: the line end connects on the FEED segment — the
    segment the EX card names — where until 2026-10-25 it took the edge's
    centre segment, mid-height (the owner's ruling on the open question,
    2026-10-25: "Move it now").

    The INDEPENDENT anchor, no matrix (11a's approach): the whip's own Zin
    Z_W and the dipole's Z_D, from one-element decks written here from the
    product's GW cards with 1 V on the segment THIS file locates (W: the
    one on the ground; D: its centre), and the textbook lossless line from
    the TransmissionLine OBJECT's Z0 and LineLength. With the line at the
    feed the source drives the line and the (loaded) whip in parallel:
        Zin = (Z_W + Z_L) || Zt(Z_D)      (Z_L = 0 with no load)
    so a base load is NOT in series with the source. The wrong rules must
    miss by LINE_RULE_MISS at every frequency: the line at MID-HEIGHT (the
    old writer — a two-port on one wire no formula here models, so its
    number is the engine's own, on this deck with the TL card's whip end
    moved to the whip's centre segment), the line ignored, and with a load,
    the load in series with the source and the load ignored. As this file
    prints them, on nec2c and nec2++ alike (build-logs/tl-line-on-fed-edge-
    2026-10-20/linux/, vm/): the right rule at 0.13 of the tolerance or
    under (0.15 on nec2++), every wrong one 51 or more, the line at
    mid-height 2,833 or more. (That record's probe also ran a load at the
    dipole's end, which this file does not; its mid-height floor, 1,863, is
    that row's.)

    Also: the placement read off the cards (EX, TL, LD on the base, drawn
    either way up; both EX segments when two whips are fed), the far-field
    deck, the run notes and the creation warning — now a verdict, no longer
    a condition naming a base-fed exception —, an UN-EXCITED port on a line
    end's edge changing nothing (standing on the ground, in either order of
    the line's references, over the ground but not on it, in free space;
    until the owner's second ruling of 2026-10-25 the first was refused as
    ambiguous), and a line end on an edge fed at its CENTRE where it was:
    the reader fixture's LPDA deck byte for byte.

    Returns what :func:`_line_passive` re-uses — the elements' own Zin, the
    segments this file located, the reference-deck writer — or None when
    the product refused the first deck (every check that needs them then
    fails by name there)."""
    import FreeCAD

    from emstudio.objects import ports as P
    from emstudio.solvers.nec2 import writer as W

    scale = OMEGA_SCALE[ENGINE]
    doc = FreeCAD.newDocument("ldgate_tlwhip")
    ana, sol, w, d, line = _whip_line_doc(doc)
    calib, _n, _l, why = _try_deck(ana, sol, os.path.join(wd, "tlw_0.nec"))
    base = _on_ground(calib, w) if calib else None
    dctr = _own_port(calib, d) if calib else None
    if calib is None or base is None or dctr is None:
        check("base-fed whip and dipole: the product writes the line deck, "
              "with a segment on the ground and one at the dipole's centre",
              False, "{0}; base {1}, D {2}".format(why, base, dctr))
        FreeCAD.closeDocument(doc.Name)
        return None
    gw = {int(l[3:].split(",")[0]): l for l in calib if l.startswith("GW ")}
    fr = [l for l in calib if l.startswith("FR ")][0]
    # W's centre segment: where the writer before 2026-10-25 put the line
    # end (the wrong rule's hand deck below), located here as the segment of
    # W's tag whose centre is nearest W's midpoint.
    mid = min((s for s in gw_segments(calib) if s[0] == base[0]),
              key=lambda s: math.dist(s[2], _edge_mid_m(w)))[:2]

    def ref(tags, port):
        # this file's own deck: the product's wires, the ground, no line, no
        # load, 1 V on the segment THIS file located
        return zin_rows(nec.run(
            ["CE"] + [gw[t] for t in tags] + ["GE 1", "GN 1",
             "EX 0,{0:d},{1:d},0,1.,0.".format(*port), fr, "XQ", "EN"]))

    zw = [z for _f, z, _i in ref([base[0]], base)]
    zd = [z for _f, z, _i in ref([dctr[0]], dctr)]
    zwb = [z for _f, z, _i in ref([base[0], dctr[0]], base)]
    coupling = max((abs(a - b) / _tol1(a) for a, b in zip(zw, zwb)),
                   default=float("inf"))
    check("reference self-check: the horizontal dipole does not couple to "
          "the base-fed whip — the whip's Zin with the dipole beside it is "
          "the whip's alone (error/tolerance <= 0.1)",
          len(zw) == len(zwb) == len(zd) == 3 and coupling <= 0.1,
          "worst {0:.3g} of the tolerance; whip base {1}, dipole {2}".format(
              coupling, base, dctr))
    z0 = float(line.Z0.getValueAs("Ohm"))
    length = float(line.LineLength.getValueAs("m"))

    def zt(z, f):
        return _line_in(z, z0, 2.0 * math.pi * f * scale * length / NEC_CVEL)

    def moved(lines):
        """The deck with the TL card's whip end on W's CENTRE segment — the
        card the writer before 2026-10-25 wrote; everything else as is."""
        out = []
        for l in lines:
            if l.startswith("TL "):
                v = l[3:].split(",")
                if (int(v[0]), int(v[1])) == base:
                    v[1] = str(mid[1])
                l = "TL " + ",".join(v)
            out.append(l)
        return out

    rows0 = zin_rows(nec.run(calib))
    mid0 = zin_rows(nec.run(moved(calib)))
    err = [abs(z - _par(zw[i], zt(zd[i], f))) / _tol1(z)
           for i, (f, z, _c) in enumerate(rows0)]
    wrong0 = {}
    for i, (f, z, _c) in enumerate(rows0):
        for h, p in (("the line at mid-height", mid0[i][1]),
                     ("the line ignored", zw[i])):
            wrong0[h] = min(wrong0.get(h, float("inf")),
                            abs(z - p) / _tol1(z))
    check("base-fed whip with a line on its fed edge, no load: Zin = Z_W || "
          "Zt(Z_D), the line at the FEED (textbook line from the object's "
          "Z0 and LineLength); the line at mid-height (the old writer's TL "
          "card, run by the engine) and the line ignored miss by more than "
          "{0:g} tolerances at every frequency".format(LINE_RULE_MISS),
          len(err) == len(mid0) == 3 and max(err) <= 1.0
          and len(wrong0) == 2 and min(wrong0.values()) > LINE_RULE_MISS,
          "worst error/tolerance {0:.3f}; {1}".format(
              max(err, default=-1.0), ", ".join(
                  "{0} {1:.1f}".format(h, v)
                  for h, v in sorted(wrong0.items()))))

    # The three loads on the whip's BASE: source, line and load on one
    # segment — the load is in series with the WIRE branch, NOT with the
    # source (the fed-element rule 11a measured, now on a base feed).
    worst, wrong, n_rows, why_l = 0.0, {}, 0, ""
    deck_rl, notes_rl, lbl_rl = None, [], ""
    for k, (_name, vals, zf) in enumerate(_LINE_LOADS):
        ld = _load(doc, ana, (w, "Edge1"), **vals)
        lines, notes, _l, why = _try_deck(
            ana, sol, os.path.join(wd, "tlw_{0}.nec".format(k)))
        if k == 0:
            deck_rl, notes_rl, lbl_rl = lines, notes, ld.Label
        doc.removeObject(ld.Name)
        if lines is None:
            why_l = why_l or why
            continue
        rows = zin_rows(nec.run(lines))
        mids = zin_rows(nec.run(moved(lines)))
        for i, (f, z, _c) in enumerate(rows):
            zl = zf(f, scale)
            hyp = {"wire": _par(zw[i] + zl, zt(zd[i], f)),
                   "in series with the source":
                       zl + _par(zw[i], zt(zd[i], f)),
                   "ignored": _par(zw[i], zt(zd[i], f)),
                   "the line ignored": zw[i] + zl,
                   "the line at mid-height": mids[i][1]}
            n_rows += 1
            worst = max(worst, abs(z - hyp["wire"]) / _tol1(z))
            for h, p in hyp.items():
                if h != "wire":
                    e = abs(z - p) / _tol1(z)
                    wrong[h] = min(wrong.get(h, e), e)
    check("base-fed whip, the load on its BASE where the line now connects: "
          "Zin = (Z_W + Z_L) || Zt(Z_D) at all 3 frequencies, for {0} loads "
          "(series R-L, series C, fixed R + jX) — NOT in series with the "
          "source".format(len(_LINE_LOADS)),
          n_rows == 3 * len(_LINE_LOADS) and worst <= 1.0,
          "{0} rows; worst error/tolerance {1:.3f}{2}".format(
              n_rows, worst, "; " + why_l if why_l else ""))
    check("base-fed whip, the base load: every wrong rule ({0}) misses the "
          "engine by more than {1:g} tolerances at every frequency".format(
              ", ".join(sorted(wrong)) or "none", LINE_RULE_MISS),
          n_rows == 3 * len(_LINE_LOADS) and len(wrong) == 4
          and min(wrong.values()) > LINE_RULE_MISS,
          ", ".join("{0} {1:.1f}".format(h, v)
                    for h, v in sorted(wrong.items())))

    # Placement, read off the cards: the EX card, the TL card's whip end and
    # the base load's LD card on the segment on the ground THIS file
    # located; the dipole's end on its centre; the far-field deck the same.
    ex = [tuple(int(v) for v in l[3:].split(",")[1:3])
          for l in calib if l.startswith("EX ")]
    ends = _tl_card_ends(calib)
    cards = lumped_cards(deck_rl or [])
    ff = os.path.join(wd, "tlw_ff.nec")
    ld = _load(doc, ana, (w, "Edge1"), **_LINE_LOADS[0][1])
    try:
        W.write_nec_farfield(ana, sol, ff, 150e6)
        with open(ff) as fh:
            ffl = fh.read().splitlines()
    except Exception as exc:                                 # noqa: BLE001
        ffl = ["error: {0}".format(exc)]
    wtxt = W.line_end_load_warning(ana, w, "Edge1") or ""
    dtxt = W.line_end_load_warning(ana, d, "Edge1") or ""
    doc.removeObject(ld.Name)
    FreeCAD.closeDocument(doc.Name)
    picks = ("EX ", "TL ", "LD ")
    # Drawn tip-down: the base is the whip's LAST segment, and the line end
    # must follow the EX card there too (a rule that assumed "the feed is
    # segment 1" would put it at the tip).
    doc = FreeCAD.newDocument("ldgate_tlwhip_td")
    ana_t, sol_t, w_t, _d, _line = _whip_line_doc(doc, top_down=True)
    _load(doc, ana_t, (w_t, "Edge1"), **_LINE_LOADS[0][1])
    doc.recompute()
    td, _n, _l, why_t = _try_deck(ana_t, sol_t, os.path.join(wd, "tlw_t.nec"))
    td = td or []
    td_base = _on_ground(td, w_t) if td else None
    # the whip's segment count, from THIS deck's own GW card
    td_n = next((int(l[3:].split(",")[1]) for l in td if l.startswith("GW ")
                 and td_base and int(l[3:].split(",")[0]) == td_base[0]), -1)
    td_ex = [tuple(int(v) for v in l[3:].split(",")[1:3])
             for l in td if l.startswith("EX ")]
    td_ld = [tuple(c[1:3]) for c in lumped_cards(td)]
    td_tl = [e for es in _tl_card_ends(td) for e in es if e[0] == base[0]]
    FreeCAD.closeDocument(doc.Name)
    # Two base-fed verticals 400 mm apart joined by a line, BOTH excited
    # (the phasing pair the ruling is about): both line ends on the EX
    # segments, the two bases.
    doc = FreeCAD.newDocument("ldgate_tlpair")
    pair = _pair_doc(doc)
    p2 = P.makeLumpedPort(doc, pair[0])
    p2.References = [(pair[3], "Edge1")]
    p2.PhaseDeg = 90.0
    doc.recompute()
    two, _n, _l, why_2 = _try_deck(pair[0], pair[1],
                                   os.path.join(wd, "tlw_2.nec"))
    two = two or []
    two_ex = [tuple(int(v) for v in l[3:].split(",")[1:3])
              for l in two if l.startswith("EX ")]
    two_bases = [_on_ground(two, o) for o in pair[2:4]] if two else []
    two_tl = _tl_card_ends(two)
    FreeCAD.closeDocument(doc.Name)
    check("a line end on a FED edge connects on the FEED segment: the EX "
          "card, the TL card's whip end and the base load's LD card all name "
          "the segment on the ground (located by this file), the dipole's "
          "end its centre, and the far-field deck carries the same EX, TL "
          "and LD cards; drawn tip-down, all three are the whip's LAST "
          "segment; two base-fed whips both excited: the TL card names both "
          "EX segments, the two bases",
          ex == [base] and ends == [(base, dctr)] and base != mid
          and len(cards) == 1 and tuple(cards[0][1:3]) == base
          and [l for l in ffl if l.startswith(picks)]
          == [l for l in deck_rl or [] if l.startswith(picks)]
          and td_base == (base[0], td_n) and td_ex == [td_base]
          and td_ld == [td_base] and td_tl == [td_base]
          and len(two_ex) == 2 and None not in two_bases
          and sorted(two_ex) == sorted(two_bases)
          and len(two_tl) == 1 and sorted(two_tl[0]) == sorted(two_bases),
          "EX {0}, TL {1}, LD {2} (base {3}, mid {4}); ff {5}; tip-down EX "
          "{6} TL {7} LD {8} (base {9}){10}; pair EX {11} TL {12} (bases "
          "{13}){14}".format(ex, ends, cards[:1], base, mid,
                             [l for l in ffl if l.startswith(picks)],
                             td_ex, td_tl, td_ld, td_base,
                             "; " + why_t if why_t else "", two_ex, two_tl,
                             two_bases, "; " + why_2 if why_2 else "")[:400])

    # The run notes of the base load, and the creation warning — now a
    # VERDICT on a fed edge: the line end and the load share the feed
    # segment wherever the feed is, so the condition that named a base-fed
    # exception (review round, 2026-10-25) is gone, and must stay gone.
    m = _note_of(notes_rl, lbl_rl)
    place = m.group(0) if m else ""
    fed_note = next((t for t in notes_rl if t.startswith(
        "Load '{0}' is on the FEED".format(lbl_rl))), "")
    remedy = ("Delete the load; then either add the part's impedance to the "
              "Zin of a run without the load (exact for a part in series "
              "with the source while it is the only port excited",
              "or design the match on that run with the System Matching "
              "Designer")
    verdict = ("This edge also carries the excited port, and a line end on a "
               "fed edge connects on the FEED segment, with the source")
    gone = ("Where the line connects on the FEED segment",
            "On a grounded monopole fed at its base the line connects at",
            "in series with the source as usual", "The run notes say which")
    check("the base load's notes: placement 'on the FEED segment, where "
          "transmission line 'Phasing line' also connects' (never 'in series "
          "with the source'), and the fed note 'NOT in series with the "
          "source' with the remedy word for word; the creation warning on "
          "the whip is the VERDICT (the line connects on the FEED segment, "
          "the load NOT in series with the source, the same remedy) with no "
          "condition and no base-fed exception; on the dipole, no fed "
          "sentence",
          m is not None and "on the FEED segment, where transmission line "
          "'Phasing line' also connects" in place
          and "in series with the source" not in place
          and _line_lists(fed_note) == [["Phasing line"]]
          and "NOT in series with the source" in fed_note
          and all(r in fed_note for r in remedy)
          and verdict in wtxt and "NOT in series with the source" in wtxt
          and "delete this load; then either add the part's impedance to "
          "the Zin of a run without the load" in wtxt
          and not any(g in wtxt for g in gone)
          and _yprops(wtxt) == [("Phasing line", 1)]
          and _yprops(dtxt) == [("Phasing line", 2)]
          and "excited port" not in dtxt,
          "notes {0!r}; warning {1!r}".format(notes_rl, wtxt[-260:])[:400])

    # AN UN-EXCITED PORT CHANGES NOTHING (the owner's ruling, 2026-10-25,
    # which replaced the refusal this check pinned until then): a line end
    # on an edge standing on the ground connects at its BASE with no port,
    # an un-excited one or an excited one alike — so W2's port un-ticked
    # leaves the deck byte for byte the deck with NO port, in either order
    # of the line's references (the gate review found only the second
    # reference tried), Run Solver's model build passes it with a load on
    # that edge, and ticking Excited moves nothing: the TL card stays as it
    # is, and W2's EX card names the very segment the line already does.
    # Over the ground on an edge NOT standing on it — the whip document's
    # elevated dipole (the gate review found only free space tried, and a
    # rule widened to every un-excited port over ground would have passed)
    # — and in free space, an un-excited port changes nothing either.
    def _w2_pair(reverse, port2):
        doc = FreeCAD.newDocument("ldgate_tlidle")
        pair = _pair_doc(doc, reverse=reverse)
        _load(doc, pair[0], (pair[3], "Edge1"), **_LINE_LOADS[0][1])
        if port2 is not None:
            p = P.makeLumpedPort(doc, pair[0])
            p.References = [(pair[3], "Edge1")]
            p.Excited = port2
            p.PhaseDeg = 90.0
            p.Label = "Port W2"
        doc.recompute()
        built = "ok"
        try:
            W.build_wire_model_multi(pair[0], pair[1])
        except Exception as exc:                             # noqa: BLE001
            built = "{0}: {1}".format(type(exc).__name__, exc)[:120]
        lines, _n, _l, why_w = _try_deck(pair[0], pair[1],
                                         os.path.join(wd, "tlw_idle.nec"))
        b2 = _on_ground(lines, pair[3]) if lines else None
        # the ports the analysis REALLY holds, Excited or not — so "the
        # same deck as with no port" cannot pass on a document that never
        # got its second port
        n_ports = len(query.get_ports(pair[0]))
        FreeCAD.closeDocument(doc.Name)
        return lines, built, b2, why_w, n_ports

    from emstudio.objects import query

    idle_rows, idle_why = [], ""
    for reverse in (False, True):
        bare, _b, b2, w0, np0 = _w2_pair(reverse, None)
        idle, built_i, _b2, w1, np1 = _w2_pair(reverse, False)
        exc, _b3, _b4, w2_, np2 = _w2_pair(reverse, True)
        idle_why = idle_why or w0 or w1 or w2_ or ""
        tl_w2 = [e for es in _tl_card_ends(idle or []) for e in es
                 if b2 and e[0] == b2[0]]
        exc_ex = [tuple(int(v) for v in l[3:].split(",")[1:3])
                  for l in exc or [] if l.startswith("EX ")]
        idle_rows.append((
            (np0, np1, np2) == (1, 2, 2)
            and bare is not None and idle == bare and built_i == "ok"
            and b2 is not None and tl_w2 == [b2]
            and _tl_card_ends(exc or []) == _tl_card_ends(idle or [])
            and b2 in exc_ex,
            "{0}: ports {7}, idle {1}, build {2!r}, W2 end {3} (base {4}), "
            "excited TL {5} EX {6}".format(
                "reversed" if reverse else "W1 first",
                "same as no port" if idle == bare and bare else "DIFFERS",
                built_i, tl_w2, b2, _tl_card_ends(exc or []), exc_ex,
                (np0, np1, np2))))
    doc = FreeCAD.newDocument("ldgate_tlidle_elev")
    ana_e, sol_e, _w, d_e, _l = _whip_line_doc(doc)
    elev, _n, _l2, why_e = _try_deck(ana_e, sol_e,
                                     os.path.join(wd, "tlw_e0.nec"))
    idle_e = P.makeLumpedPort(doc, ana_e)
    idle_e.References = [(d_e, "Edge1")]
    idle_e.Excited = False
    doc.recompute()
    with_e, _n, _l2, why_e2 = _try_deck(ana_e, sol_e,
                                        os.path.join(wd, "tlw_e1.nec"))
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.newDocument("ldgate_tlidle_free")
    ana_o, sol_o, _d1, d2, _l = _ortho_doc(doc)
    plain, _n, _l2, why_p = _try_deck(ana_o, sol_o,
                                      os.path.join(wd, "tlw_o0.nec"))
    idle_o = P.makeLumpedPort(doc, ana_o)
    idle_o.References = [(d2, "Edge1")]
    idle_o.Excited = False
    doc.recompute()
    with_idle, _n, _l2, why_i = _try_deck(ana_o, sol_o,
                                          os.path.join(wd, "tlw_o1.nec"))
    FreeCAD.closeDocument(doc.Name)
    why_x = idle_why or why_e or why_e2 or why_p or why_i
    check("an UN-EXCITED port on a line end's edge changes nothing: on a "
          "vertical standing on the ground (W2) the deck is byte for byte the "
          "deck with no port, with the line at W2's base, in either order of "
          "the line's references, Run Solver's model build passing it with a "
          "load there, and ticking Excited leaves the TL card as it is (W2's "
          "EX card on the segment the line names); over the ground on an "
          "edge not standing on it (the elevated dipole) and in free space, "
          "the deck is the deck without the port",
          len(idle_rows) == 2 and all(r[0] for r in idle_rows)
          and elev is not None and with_e == elev
          and plain is not None and with_idle == plain,
          "{0}; elevated {1}; free space {2}{3}".format(
              "; ".join(r[1] for r in idle_rows),
              "same" if with_e == elev and elev else "DIFFERS",
              "same" if with_idle == plain and plain else "DIFFERS",
              "; " + why_x if why_x else "")[:400])

    # A line end on an edge fed at its CENTRE is where it always was: there
    # the feed segment IS the centre segment. The reader fixture
    # data/lumped_load_nec2/lpda_order.nec is the product's deck for the
    # LPDA template (130-170 MHz, Conductor 5.8e7 S/m, a series 5 ohm +
    # 100 nH load on Element 4, 150 MHz), written 2026-10-25 by the writer
    # BEFORE line ends followed the feed — its fed element's TL card on the
    # EX segment because that is the element's centre. Written again now,
    # it must be that file byte for byte (CRLF read as LF).
    from emstudio.objects import query
    from emstudio.templates import lpda

    doc = FreeCAD.newDocument("ldgate_tlfixture")
    ana_l = lpda.makeLPDA(doc, f_lo_hz=LPDA_BAND[0], f_hi_hz=LPDA_BAND[1])
    _set_sweep(ana_l, ("150 MHz", "150 MHz", 1))
    mat = query.get_materials(ana_l)[0]
    mat.Category = "Conductor"
    mat.Conductivity = 5.8e7
    el4 = [o for o in doc.Objects if o.Label == "Element 4"][0]
    _load(doc, ana_l, (el4, "Edge1"), **_LINE_LOADS[0][1])
    doc.recompute()
    now, _n, _l, why_f = _try_deck(ana_l, _solver_of(ana_l),
                                   os.path.join(wd, "tlw_fix.nec"))
    FreeCAD.closeDocument(doc.Name)
    frozen = _fixture("lumped_load_nec2/lpda_order.nec").splitlines()
    fx_ex = [tuple(int(v) for v in l[3:].split(",")[1:3])
             for l in frozen if l.startswith("EX ")]
    check("a line end on an edge fed at its CENTRE is where it was: the "
          "reader fixture's LPDA document, written by the product now, is "
          "data/lumped_load_nec2/lpda_order.nec byte for byte — its fed "
          "element's TL end the EX segment, the element's centre",
          now == frozen and len(fx_ex) == 1
          and any(fx_ex[0] in e for e in _tl_card_ends(frozen)),
          "{0}; diff {1}".format(
              why_f or "{0} lines".format(len(now or [])),
              [(a, b) for a, b in zip(now or [], frozen) if a != b][:3]))
    return {"zw": zw, "zd": zd, "base": base, "dctr": dctr, "mid": mid,
            "gw": gw, "ref": ref, "zt": zt, "scale": scale}



#: 11c's passive-vertical checks, by name — run as named FAILURES when the
#: fed whip's reference deck could not be written (_line_whip returned
#: None), so the executed count still matches and nothing is skipped
#: silently.
_PASSIVE_CHECKS = (
    "passive vertical: reference self-check — the dipole's Zin with the "
    "un-driven whip beside it is the dipole's alone (error/tolerance <= "
    "0.1)",
    "passive vertical, no load: Zin = Z_D || Zt(Z_W)",
    "passive vertical, a load on it: Zin = Z_D || Zt(Z_W + Z_L)",
    "passive vertical, the base load: every wrong rule misses",
    "passive vertical: placement on the cards",
    "passive vertical: the base load's run notes and the creation warning",
    "NEC-2's grounding band: a base 2 mm up on 3.64 m segments",
    "a curve standing on the ground: one foot, two feet",
    "a curve standing on the ground is FED at its foot",
    "a line end on an edge CLEAR of the ground stays at its centre",
    "a line end at the centre of an edge stacked on one standing on the "
    "ground: a run note",
    "a closed loop resting on the ground at its seam: fed and line-ended as "
    "in v1.14.0",
    "a foot the ground snap HOLDS: the curve does what a straight wire "
    "standing there does",
)


def _band_doc(doc, z2_mm, port2):
    """(analysis, solver, W1, W2, line) — two 40 m verticals 20 m apart on
    perfect ground, 1.8-2.0 MHz, 40 segments per wavelength: 11 segments of
    3.64 m each, so NEC-2 grounds an end within 3.6 mm (1/1000 of one) while
    EMStudio's own rule is 1 mm. W1 fed at its base; W2's base drawn
    ``z2_mm`` up, with ``port2`` None (no port), False (an un-excited port)
    or True (excited at j1 V); a 50 ohm line 25 m long joins them (the
    engine review's geometry, 2026-10-25). No engine runs it."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO
    from emstudio.objects import transmission_line as TL

    w1 = doc.addObject("Part::Feature", "W1")
    w1.Shape = Part.makeLine(FreeCAD.Vector(0, 0, 0),
                             FreeCAD.Vector(0, 0, 40000))
    w2 = doc.addObject("Part::Feature", "W2")
    w2.Shape = Part.makeLine(FreeCAD.Vector(20000, 0, z2_mm),
                             FreeCAD.Vector(20000, 0, 40000))
    ana = A.makeAnalysis(doc)
    _set_sweep(ana, ("1.8 MHz", "2.0 MHz", 3))
    mat = M.makeMaterial(doc, ana, category="Metal (PEC)")
    mat.References = [(w1, "Edge1"), (w2, "Edge1")]
    mat.WireRadius = "3 mm"
    P.makeLumpedPort(doc, ana).References = [(w1, "Edge1")]
    if port2 is not None:
        p2 = P.makeLumpedPort(doc, ana)
        p2.References = [(w2, "Edge1")]
        p2.Excited = port2
        p2.PhaseDeg = 90.0
        p2.Label = "Port W2"
    line = TL.makeTransmissionLine(doc, ana, references=[(w1, "Edge1"),
                                                         (w2, "Edge1")],
                                   z0_ohm=50.0)
    line.LineLength = "25 m"
    line.Label = "Band line"
    sol = SO.makeSolverNEC2(doc, ana)
    sol.GroundType = "Perfect (PEC image)"
    sol.SegmentsPerWavelength = 40
    doc.recompute()
    return ana, sol, w1, w2, line


def _seg_nearest(deck_lines, p_m, tag=None):
    """(tag, seg) of the deck segment whose centre is nearest the point
    ``p_m`` (metres) — of wire ``tag`` only, when given. THIS file's own
    reading of the GW cards."""
    segs = [s for s in gw_segments(deck_lines) if tag is None or s[0] == tag]
    if not segs:
        return None
    return min(segs, key=lambda s: math.dist(s[2], p_m))[:2]


def _line_passive(nec, wd, ref):
    """11c (since 2026-10-25, the owner's ruling): a line end on an edge
    STANDING ON THE GROUND with NO excited port — the passive vertical of a
    phased pair, driven only through the line, the commonest layout —
    connects at that edge's BASE segment, whether the edge carries no port,
    an un-excited one or an excited one; "on the ground" by NEC-2's own
    grounding test (1/1000 of a segment). Until then that end took the
    edge's centre, halfway up the passive vertical, solved, exit 0, with
    nothing said (the engine and gate reviews of 2026-10-25: measured, a
    40 m phased pair read 4.6 ohm, 23 % of R, away at 7.1 MHz). A load on
    that edge shares the line end's segment — the base — so the line drives
    the vertical THROUGH it, as through a base-loading coil.

    The INDEPENDENT anchor, no matrix (11a's approach), with the roles of
    _line_whip's geometry swapped: the dipole D driven at its centre, the
    whip W with NO port, joined by the line. D's driven current does not
    couple to W (the same mirror symmetry; a reference self-check measures
    D's Zin with W beside it). The line's W end sees W's own base impedance
    plus the load, so with the line at the base:
        Zin = Z_D || Zt(Z_W + Z_L)        (Z_L = 0 with no load)
    from the two elements' own Zin (_line_whip's one-element decks, the same
    GW cards — required equal here) and the textbook line from THIS
    document's TransmissionLine object. The wrong rules must miss by
    LINE_RULE_MISS at every frequency: the line at MID-HEIGHT (the writer
    before, its card run by the engine), the line ignored, and with a load:
    the load at mid-height with the line at the base, the line and the load
    at mid-height (the writer before), the load ignored, the load ACROSS the
    line (a termination). Then the cards (the base on the segment THIS file
    locates, drawn either way up; the far-field deck; the 500 mm pair with
    no port on W2; a Finite ground), the run notes and the creation warning,
    NEC-2's grounding band, and a curve standing on the ground."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO
    from emstudio.objects import transmission_line as TL
    from emstudio.solvers.nec2 import writer as W

    if ref is None:
        for name in _PASSIVE_CHECKS:
            check(name, False, "no reference: the fed whip's deck was not "
                  "written (above)")
        return
    zw, zd, base, dctr, mid = (ref[k] for k in ("zw", "zd", "base", "dctr",
                                                "mid"))
    scale = ref["scale"]
    doc = FreeCAD.newDocument("ldgate_tlpassive")
    ana, sol, w, d, line = _whip_line_doc(doc, port_on="D")
    pdeck, _n, _l, why_p = _try_deck(ana, sol, os.path.join(wd, "tlp_0.nec"))
    pdeck = pdeck or []
    same_gw = ([l for l in pdeck if l.startswith("GW ")]
               == [ref["gw"][t] for t in sorted(ref["gw"])])
    pbase = _on_ground(pdeck, w) if pdeck else None
    z0 = float(line.Z0.getValueAs("Ohm"))
    length = float(line.LineLength.getValueAs("m"))

    def zt(z, f):
        return _line_in(z, z0, 2.0 * math.pi * f * scale * length / NEC_CVEL)

    def moved(lines, tl=True, ld=False):
        """The deck with W's line end (``tl``) and/or W's load card (``ld``)
        moved from W's base to W's CENTRE segment — the cards the writer
        before 2026-10-25 wrote; everything else as is."""
        out = []
        for l in lines:
            v = l[3:].split(",")
            if tl and l.startswith("TL "):
                for k in (0, 2):
                    if (int(v[k]), int(v[k + 1])) == base:
                        v[k + 1] = str(mid[1])
                l = "TL " + ",".join(v)
            elif ld and l.startswith("LD ") and not l.startswith("LD 5,") \
                    and (int(v[1]), int(v[2])) == base:
                v[2] = v[3] = str(mid[1])
                l = "LD " + ",".join(v)
            out.append(l)
        return out

    # The self-check: D driven, W beside it, NO line — D's Zin is D's own.
    zdw = [z for _f, z, _i in ref["ref"]([base[0], dctr[0]], dctr)]
    coupling = max((abs(a - b) / _tol1(a) for a, b in zip(zd, zdw)),
                   default=float("inf"))
    check(_PASSIVE_CHECKS[0],
          len(zdw) == len(zd) == 3 and coupling <= 0.1,
          "worst {0:.3g} of the tolerance".format(coupling))

    ok_deck = bool(pdeck) and same_gw and pbase == base
    rows0 = zin_rows(nec.run(pdeck)) if ok_deck else []
    mid0 = zin_rows(nec.run(moved(pdeck))) if ok_deck else []
    err, wrong0 = [], {}
    for i, (f, z, _c) in enumerate(rows0):
        err.append(abs(z - _par(zd[i], zt(zw[i], f))) / _tol1(z))
        for h, p in (("the line at mid-height", mid0[i][1]),
                     ("the line ignored", zd[i])):
            wrong0[h] = min(wrong0.get(h, float("inf")),
                            abs(z - p) / _tol1(z))
    check(_PASSIVE_CHECKS[1] + " — the whip has NO port, the line at its "
          "BASE (textbook line from the object's Z0 and LineLength); the line "
          "at mid-height (the old writer's card, run by the engine) and the "
          "line ignored miss by more than {0:g} tolerances at every "
          "frequency".format(LINE_RULE_MISS),
          ok_deck and len(err) == len(mid0) == 3 and max(err) <= 1.0
          and len(wrong0) == 2 and min(wrong0.values()) > LINE_RULE_MISS,
          "worst error/tolerance {0:.3f}; {1}; deck {2}{3}".format(
              max(err, default=-1.0), ", ".join(
                  "{0} {1:.1f}".format(h, v) for h, v in sorted(
                      wrong0.items())),
              "ok" if ok_deck else "GW same {0}, W base {1} (want {2})"
              .format(same_gw, pbase, base),
              "; " + why_p if why_p else ""))

    # The three loads on the passive whip: the load and the line end share
    # the BASE segment — the line sees the whip PLUS the load.
    worst, wrong, n_rows, why_l = 0.0, {}, 0, ""
    deck_rl, notes_rl, lbl_rl = None, [], ""
    for k, (_name, vals, zf) in enumerate(_LINE_LOADS):
        ld = _load(doc, ana, (w, "Edge1"), **vals)
        lines, notes, _l, why = _try_deck(
            ana, sol, os.path.join(wd, "tlp_{0}.nec".format(k + 1)))
        if k == 0:
            deck_rl, notes_rl, lbl_rl = lines, notes, ld.Label
        doc.removeObject(ld.Name)
        if lines is None or not ok_deck:
            why_l = why_l or why or "the passive deck failed above"
            continue
        rows = zin_rows(nec.run(lines))
        ld_mid = zin_rows(nec.run(moved(lines, tl=False, ld=True)))
        both_mid = zin_rows(nec.run(moved(lines, tl=True, ld=True)))
        for i, (f, z, _c) in enumerate(rows):
            zl = zf(f, scale)
            hyp = {"base": _par(zd[i], zt(zw[i] + zl, f)),
                   "the load at mid-height, the line at the base":
                       ld_mid[i][1],
                   "the line and the load at mid-height": both_mid[i][1],
                   "the load ignored": _par(zd[i], zt(zw[i], f)),
                   "the load across the line": _par(zd[i],
                                                    zt(_par(zw[i], zl), f)),
                   "the line ignored": zd[i]}
            n_rows += 1
            worst = max(worst, abs(z - hyp["base"]) / _tol1(z))
            for h, p in hyp.items():
                if h != "base":
                    e = abs(z - p) / _tol1(z)
                    wrong[h] = min(wrong.get(h, e), e)
    check(_PASSIVE_CHECKS[2] + ", the load on its BASE with the line end, at "
          "all 3 frequencies, for {0} loads (series R-L, series C, fixed R + "
          "jX)".format(len(_LINE_LOADS)),
          n_rows == 3 * len(_LINE_LOADS) and worst <= 1.0,
          "{0} rows; worst error/tolerance {1:.3f}{2}".format(
              n_rows, worst, "; " + why_l if why_l else ""))
    check(_PASSIVE_CHECKS[3] + " ({0}) by more than {1:g} tolerances at "
          "every frequency".format(", ".join(sorted(wrong)) or "none",
                                   LINE_RULE_MISS),
          n_rows == 3 * len(_LINE_LOADS) and len(wrong) == 5
          and min(wrong.values()) > LINE_RULE_MISS,
          ", ".join("{0} {1:.1f}".format(h, v)
                    for h, v in sorted(wrong.items())))

    # Placement, read off the cards: one EX card, on D's centre; the TL card
    # (W's base, D's centre); the base load's LD card on W's base; the
    # far-field deck the same. Drawn tip-down: W's LAST segment. Over a
    # Finite (Sommerfeld) ground: the base too. The 500 mm pair with NO port
    # on W2 and a load on it: the line at both bases, the load on W2's.
    ex = [tuple(int(v) for v in l[3:].split(",")[1:3])
          for l in pdeck if l.startswith("EX ")]
    cards = lumped_cards(deck_rl or [])
    ld = _load(doc, ana, (w, "Edge1"), **_LINE_LOADS[0][1])
    ff = os.path.join(wd, "tlp_ff.nec")
    try:
        W.write_nec_farfield(ana, sol, ff, 150e6)
        with open(ff) as fh:
            ffl = fh.read().splitlines()
    except Exception as exc:                                 # noqa: BLE001
        ffl = ["error: {0}".format(exc)]
    wtxt = W.line_end_load_warning(ana, w, "Edge1") or ""
    doc.removeObject(ld.Name)
    FreeCAD.closeDocument(doc.Name)
    picks = ("EX ", "TL ", "LD ")
    td = {}
    for tag, kw in (("td", dict(top_down=True)), ("fin", dict(
            ground="Finite"))):
        doc = FreeCAD.newDocument("ldgate_tlpassive_" + tag)
        ana_t, sol_t, w_t, _d, _line = _whip_line_doc(doc, port_on="D", **kw)
        _load(doc, ana_t, (w_t, "Edge1"), **_LINE_LOADS[0][1])
        doc.recompute()
        lines, _n, _l, why_t = _try_deck(
            ana_t, sol_t, os.path.join(wd, "tlp_{0}.nec".format(tag)))
        lines = lines or []
        b_t = _on_ground(lines, w_t) if lines else None
        n_t = next((int(l[3:].split(",")[1]) for l in lines
                    if l.startswith("GW ") and b_t
                    and int(l[3:].split(",")[0]) == b_t[0]), -1)
        td[tag] = (b_t, n_t, [e for es in _tl_card_ends(lines) for e in es
                              if b_t and e[0] == b_t[0]],
                   [tuple(c[1:3]) for c in lumped_cards(lines)],
                   [l for l in lines if l.startswith("GN ")], why_t)
        FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.newDocument("ldgate_tlpair_np")
    pair = _pair_doc(doc)
    _load(doc, pair[0], (pair[3], "Edge1"), **_LINE_LOADS[0][1])
    doc.recompute()
    np_d, _n, _l, why_np = _try_deck(pair[0], pair[1],
                                     os.path.join(wd, "tlp_pair.nec"))
    np_d = np_d or []
    np_b = [_on_ground(np_d, o) for o in pair[2:4]] if np_d else []
    np_ctr = _own_port(np_d, pair[3]) if np_d else None
    FreeCAD.closeDocument(doc.Name)
    why_x = why_np or td["td"][5] or td["fin"][5]
    check(_PASSIVE_CHECKS[4] + ": the one EX card on D's centre; the TL card "
          "names W's BASE (the segment on the ground this file locates) and "
          "D's centre; the base load's LD card on W's base; the far-field "
          "deck the same EX, TL and LD cards; drawn tip-down, W's LAST "
          "segment for the line and the load; over a Finite (Sommerfeld) "
          "ground, W's base too; the 500 mm pair with NO port on W2 and a "
          "load on it: the line at both bases, the load on W2's base, not "
          "its centre",
          ex == [dctr] and _tl_card_ends(pdeck) == [(base, dctr)]
          and base != mid and len(cards) == 1
          and tuple(cards[0][1:3]) == base
          and [l for l in ffl if l.startswith(picks)]
          == [l for l in deck_rl or [] if l.startswith(picks)]
          and td["td"][0] == (base[0], td["td"][1])
          and td["td"][2] == [td["td"][0]] and td["td"][3] == [td["td"][0]]
          and td["fin"][0] == base and td["fin"][2] == [base]
          and td["fin"][3] == [base] and len(td["fin"][4]) == 1
          and td["fin"][4][0].startswith("GN 2,")
          and len(np_b) == 2 and None not in np_b
          and _tl_card_ends(np_d) == [tuple(np_b)]
          and [tuple(c[1:3]) for c in lumped_cards(np_d)] == [np_b[1]]
          and np_ctr is not None and np_ctr != np_b[1],
          "EX {0}, TL {1}, LD {2} (base {3}, mid {4}); ff {5}; tip-down {6}; "
          "finite {7}; pair TL {8} LD {9} (bases {10}, W2 centre {11}){12}"
          .format(ex, _tl_card_ends(pdeck), cards[:1], base, mid,
                  "same" if [l for l in ffl if l.startswith(picks)]
                  == [l for l in deck_rl or [] if l.startswith(picks)]
                  else "DIFFERS", td["td"][:4], td["fin"][:5],
                  _tl_card_ends(np_d),
                  [tuple(c[1:3]) for c in lumped_cards(np_d)], np_b, np_ctr,
                  "; " + why_x if why_x else "")[:400])

    # The base load's run notes and the creation warning: "on the BASE
    # segment", sharing it with the line's end — never "FEED", never "in
    # series with the source" (there is no source on W), never an offset
    # from the midpoint "(a curved edge ...)"; the line-end note names the
    # line and its Y1 (W is the line's first reference); no fed sentence
    # in the warning (W carries no excited port).
    m = _note_of(notes_rl, lbl_rl)
    place = m.group(0) if m else ""
    end_note = next((t for t in notes_rl if t.startswith(
        "Load '{0}' shares its deck segment".format(lbl_rl))), "")
    # TWO lines sharing a passive base (the gate review, 2026-10-25: the
    # BASE note naming only the FIRST line passed every check here — no
    # document had two). The 500 mm pair with a second line between W1 and
    # W2: both end at W2's base, and the base note and the line-end note
    # must name EXACTLY the two, "in parallel".
    doc = FreeCAD.newDocument("ldgate_tlpair_2l")
    pair2 = _pair_doc(doc)
    TL.makeTransmissionLine(doc, pair2[0], references=[
        (pair2[2], "Edge1"), (pair2[3], "Edge1")],
        z0_ohm=300.0).Label = "Pair line B"
    ld2 = _load(doc, pair2[0], (pair2[3], "Edge1"), **_LINE_LOADS[0][1])
    doc.recompute()
    lbl2 = ld2.Label
    d2l, notes2, _l2, why_2l = _try_deck(pair2[0], pair2[1],
                                         os.path.join(wd, "tlp_2l.nec"))
    b2l = _on_ground(d2l, pair2[3]) if d2l else None
    FreeCAD.closeDocument(doc.Name)
    m2 = _note_of(notes2, lbl2)
    end2 = next((t for t in notes2 if t.startswith(
        "Load '{0}' shares its deck segment".format(lbl2))), "")
    check(_PASSIVE_CHECKS[5] + ": placement 'on the BASE segment, on the "
          "ground, where transmission line 'Phasing line' also connects', "
          "the deck segment the base; the line-end note naming the line and "
          "its Y1; neither says FEED or 'in series with the source'; the "
          "creation warning names Y1 and has no fed sentence; with TWO lines "
          "ending at the base (the 500 mm pair, 'Pair line' and 'Pair line "
          "B'), both notes name exactly the two, in parallel",
          m is not None and "on the BASE segment, on the ground, where "
          "transmission line 'Phasing line' also connects" in place
          and (int(m.group("tag")), int(m.group("seg"))) == base
          and _line_lists(end_note) == [["Phasing line"]]
          and _yprops(end_note) == [("Phasing line", 1)]
          and not any(x in t for t in (place, end_note)
                      for x in ("FEED", "in series with the source",
                                "a curved edge"))
          and _yprops(wtxt) == [("Phasing line", 1)]
          and "excited port" not in wtxt and "FEED" not in wtxt
          and m2 is not None and b2l is not None
          and (int(m2.group("tag")), int(m2.group("seg"))) == b2l
          and "on the BASE segment, on the ground, where transmission "
          "lines" in m2.group(0)
          and _line_lists(m2.group(0)) == [["Pair line", "Pair line B"]]
          and _line_lists(end2) == [["Pair line", "Pair line B"]]
          and "in parallel" in end2,
          "notes {0!r}; warning {1!r}; two lines: {2!r} / {3!r}{4}".format(
              notes_rl, wtxt[-160:], m2.group(0) if m2 else None,
              end2[:160], "; " + why_2l if why_2l else "")[:500])

    # NEC-2's grounding band (the engine review, 2026-10-25): W2's base
    # drawn 2 mm up on 3.64 m segments — NEC-2 grounds it (its 3.6 mm),
    # EMStudio's 1 mm rule does not. With no port, an un-excited port or an
    # excited one, the line end is W2's segment nearest the ground point
    # (the ground snap writes the base on the plane only for the excited
    # one, whose EX card names the same segment); and 0.5 mm up (inside
    # 1 mm, written on the plane for any wire), the base too. Guards: the
    # no-port deck keeps W2 2 mm up, and 1/1000 of its segment is over
    # 2 mm — the band really is built (a W2 on the plane would pass the
    # rest). And 5 mm up with no port — OUTSIDE NEC-2's 3.6 mm, so NEC-2
    # leaves it floating and the line takes W2's CENTRE (the segment THIS
    # file locates at the edge's midpoint): the gate review of 2026-10-25
    # found no point outside the band, and a rule judging "on the ground"
    # by 1/1000 of the WHOLE wire (40 mm), by a fixed 10 mm, or by the
    # wire rising at all, passed every other row (measured there: nec2c,
    # 1.8 MHz, 50.99 + j87.71 ohm at the centre, 47.62 + j79.90 at the
    # base). Guard: 5 mm is over 1/1000 of W2's segment, so the row is
    # really outside the band.
    band = {}
    for z2, port2 in ((2.0, None), (2.0, False), (2.0, True), (0.5, False),
                      (5.0, None)):
        doc = FreeCAD.newDocument("ldgate_tlband")
        b_ana, b_sol, _w1, b_w2, _line = _band_doc(doc, z2, port2)
        lines, _n, _l, why_b = _try_deck(b_ana, b_sol,
                                         os.path.join(wd, "tlp_band.nec"))
        lines = lines or []
        gw2 = [[float(x) for x in l[3:].split(",")] for l in lines
               if l.startswith("GW ") and abs(float(l[3:].split(",")[2])
                                              - 20.0) < 1e-9]
        near = (_seg_nearest(lines, (20.0, 0.0, 0.0), int(gw2[0][0]))
                if gw2 else None)
        band[(z2, port2)] = (
            near, [e for es in _tl_card_ends(lines) for e in es
                   if near and e[0] == near[0]],
            gw2[0] if gw2 else None,
            [tuple(int(v) for v in l[3:].split(",")[1:3]) for l in lines
             if l.startswith("EX ")], why_b,
            _own_port(lines, b_w2) if lines else None)
        FreeCAD.closeDocument(doc.Name)
    g0 = band[(2.0, None)][2]
    g5 = band[(5.0, None)]
    why_b = "; ".join(r[4] for r in band.values() if r[4])
    check(_PASSIVE_CHECKS[6] + " (NEC-2 grounds it within 3.6 mm, "
          "EMStudio's own rule is 1 mm): with no port, an un-excited port "
          "and an excited one, the line end is W2's segment nearest the "
          "ground — the excited one's EX segment — and 0.5 mm up the same; "
          "the no-port deck keeps W2 2 mm up, inside NEC-2's tolerance; "
          "5 mm up (outside it) the line end is W2's CENTRE segment",
          all(r[0] is not None and r[1] == [r[0]]
              for k, r in band.items() if k != (5.0, None))
          and band[(2.0, True)][0] in band[(2.0, True)][3]
          and g0 is not None and g0[4] == 0.002
          and (g0[7] - g0[4]) / g0[1] / 1000.0 > 0.002
          and g5[5] is not None and g5[1] == [g5[5]] and g5[5] != g5[0]
          and g5[2] is not None and g5[2][4] == 0.005
          and (g5[2][7] - g5[2][4]) / g5[2][1] / 1000.0 < 0.005,
          "{0}{1}".format(", ".join(
              "{0} mm {1}: TL end {2} (base {3}{4})".format(
                  z, {None: "no port", False: "idle", True: "excited"}[p],
                  r[1], r[0], ", centre {0}".format(r[5]) if z == 5.0
                  else "") for (z, p), r in band.items()),
              "; " + why_b if why_b else "")[:500])

    # A CURVE standing on the ground: the line end — and a load on that
    # edge — on the chord at its drawn FOOT, the segment on the ground
    # (located here: nearest the arc's ground vertex), not the chord at its
    # midpoint; a curve standing on the ground at BOTH ends (an arch) has no
    # one base: refused when the deck is written, by name, while Run
    # Solver's model build passes it. And (AJ's ruling of 2026-10-26, "Feed
    # it at its foot") the same document with a port on the arc: un-ticked
    # it is the deck with no port, byte for byte; TICKED, it is that deck
    # plus ONE EX card, on the foot — the TL and LD cards where they were.
    # Until then EMStudio fed a curve at the chord at its midpoint, so
    # ticking Excited moved the line end and the load from the foot to the
    # middle (the engine review, 2026-10-25: TL 1,1 -> 7,1 on its arc), and
    # this check pinned that. And a BOWL whose bottom touches the plane
    # where the curve was cut into chords: no drawn foot, so not standing
    # on the ground — written, the line at the chord carrying its centre (a
    # cut point counted as a foot would make two "feet" there and refuse
    # it; the ground snap never counts a cut point as a base either). (A
    # wire RISING from the ground at under 1/1000 of its length needs no
    # case: its first segment lies inside NEC-2's grounding tolerance at
    # both ends, and the connection check refuses it before any line is
    # placed — measured, build-logs/tl-line-on-fed-edge-2026-10-20/
    # fixup-2026-10-25/measure/edge_probe.json.) And (review round 3,
    # 2026-10-26: curves on the ground with NO excited port were never
    # built, so a curve list that dropped the Excited filter — "fed" at the
    # foot with an idle port — passed every check) the arch with an
    # UN-excited port and the line: the LINE refused by name at the write,
    # the build passing; and the quarter arc with an un-excited port and a
    # load, NO line, beside the fed whip: the load on the chord carrying the
    # arc's centre (a load on an edge with no excited port and no line end
    # sits at its centre, straight or curved), not on its foot.
    def ex_of(deck):
        return [tuple(int(v) for v in l[3:].split(",")[1:3])
                for l in deck or [] if l.startswith("EX ")]

    def near_mid(deck, p):
        """Every (tag, seg) whose centre is as near ``p`` as the nearest,
        to 1e-6 m. Where an EVEN-chord curve's midpoint is a chord END, the
        two chords meeting there are equally near — to the deck's six
        figures — and which one the product's "nearest" picks is float
        noise: measured, chord 16 on Linux (FreeCAD 0.21.2) and 17 on the
        Windows VM (FreeCAD 1.1.3) for the 32-chord arc of the FED-at-its-foot check below. Either is
        the chord nearest the midpoint; the foot is neither."""
        segs = gw_segments(deck or [])
        if not segs:
            return []
        d0 = min(math.dist(c[2], p) for c in segs)
        return [(c[0], c[1]) for c in segs if math.dist(c[2], p) <= d0 + 1e-6]

    out = {}
    quarter = ((1000, 0, 0), (1087.868, 0, 212.132), (1300, 0, 300))
    for tag, pts, arc_port in (
            ("foot", quarter, None), ("idle", quarter, False),
            ("ticked", quarter, True),
            ("arch", ((1000, 0, 0), (1300, 0, 300), (1600, 0, 0)), None),
            ("arch_idle", ((1000, 0, 0), (1300, 0, 300), (1600, 0, 0)),
             False),
            ("bowl", ((1000, 0, 300), (1300, 0, 0), (1600, 0, 300)), None)):
        doc = FreeCAD.newDocument("ldgate_tlcurve")
        wh = doc.addObject("Part::Feature", "Whip")
        wh.Shape = Part.makeLine(FreeCAD.Vector(0, 0, 0),
                                 FreeCAD.Vector(0, 0, 500))
        arc = doc.addObject("Part::Feature", "Arc")
        arc.Shape = Part.Arc(*(FreeCAD.Vector(*p) for p in pts)).toShape()
        c_ana = A.makeAnalysis(doc)
        _set_sweep(c_ana)
        mat = M.makeMaterial(doc, c_ana, category="Metal (PEC)")
        mat.References = [(wh, "Edge1"), (arc, "Edge1")]
        mat.WireRadius = "2 mm"
        P.makeLumpedPort(doc, c_ana).References = [(wh, "Edge1")]
        if arc_port is not None:
            pa = P.makeLumpedPort(doc, c_ana)
            pa.References = [(arc, "Edge1")]
            pa.Excited = arc_port
            pa.Label = "Port Arc"
        TL.makeTransmissionLine(doc, c_ana, references=[(wh, "Edge1"),
                                                        (arc, "Edge1")],
                                z0_ohm=300.0).Label = "Arc line"
        c_sol = SO.makeSolverNEC2(doc, c_ana)
        c_sol.GroundType = "Perfect (PEC image)"
        _load(doc, c_ana, (arc, "Edge1"), **_LINE_LOADS[0][1])
        doc.recompute()
        built = "ok"
        try:
            W.build_wire_model_multi(c_ana, c_sol)
        except Exception as exc:                             # noqa: BLE001
            built = "{0}: {1}".format(type(exc).__name__, exc)[:120]
        lines, _n, _l, why_c = _try_deck(
            c_ana, c_sol, os.path.join(wd, "tlp_{0}.nec".format(tag)))
        try:
            ffp = os.path.join(wd, "tlp_{0}_ff.nec".format(tag))
            W.write_nec_farfield(c_ana, c_sol, ffp, 150e6)
            with open(ffp) as fh:
                ffl = fh.read().splitlines()
        except Exception as exc:                             # noqa: BLE001
            ffl = ["error: {0}".format(exc)]
        foot = (_seg_nearest(lines, (1.0, 0.0, 0.0)) if lines else None)
        out[tag] = (lines, built, why_c, foot, ffl)
        FreeCAD.closeDocument(doc.Name)
    fl, _fb, _fw, foot, f_ff = out["foot"]
    arc_end = [e for es in _tl_card_ends(fl or []) for e in es
               if e[0] != 1]
    al, a_built, a_why, _af, _aff = out["arch"]
    il, _ib, i_why, _if, i_ff = out["idle"]
    tl_, _tb, t_why, _tf, t_ff = out["ticked"]
    bl, _bb, b_why, _bf, _bff = out["bowl"]
    ail, ai_built, ai_why, _aif, _aiff = out["arch_idle"]
    # the quarter arc with an UN-excited port and a load, NO line, beside
    # the fed whip: the load on the chord carrying its centre
    doc = FreeCAD.newDocument("ldgate_tlcurve_il")
    wh = doc.addObject("Part::Feature", "Whip")
    wh.Shape = Part.makeLine(FreeCAD.Vector(0, 0, 0),
                             FreeCAD.Vector(0, 0, 500))
    arc = doc.addObject("Part::Feature", "Arc")
    arc.Shape = Part.Arc(*(FreeCAD.Vector(*p) for p in quarter)).toShape()
    c_ana = A.makeAnalysis(doc)
    _set_sweep(c_ana)
    mat = M.makeMaterial(doc, c_ana, category="Metal (PEC)")
    mat.References = [(wh, "Edge1"), (arc, "Edge1")]
    mat.WireRadius = "2 mm"
    P.makeLumpedPort(doc, c_ana).References = [(wh, "Edge1")]
    pa = P.makeLumpedPort(doc, c_ana)
    pa.References = [(arc, "Edge1")]
    pa.Excited = False
    c_sol = SO.makeSolverNEC2(doc, c_ana)
    c_sol.GroundType = "Perfect (PEC image)"
    _load(doc, c_ana, (arc, "Edge1"), **_LINE_LOADS[0][1])
    doc.recompute()
    idl, _n, _l, why_il = _try_deck(c_ana, c_sol,
                                    os.path.join(wd, "tlp_idle_load.nec"))
    il_mid = near_mid(idl, _edge_mid_m(arc)) if idl else []
    il_ld = [tuple(c[1:3]) for c in lumped_cards(idl or [])]
    FreeCAD.closeDocument(doc.Name)
    b_ctr = []
    if bl:
        # the chord carrying the bowl's centre, located HERE: the arc's
        # midpoint is its lowest point, (1.3, 0, 0) m — a chord END on an
        # even-chord curve, where the two chords meeting there are equally
        # near (to the deck's six figures): either is the centre chord
        chords = [[float(x) for x in l[3:].split(",")] for l in bl
                  if l.startswith("GW ") and not l.startswith("GW 1,")]

        def gap(v):
            return math.dist([(v[2 + k] + v[5 + k]) / 2.0 for k in range(3)],
                             (1.3, 0.0, 0.0))
        g0 = min(gap(v) for v in chords) if chords else 0.0
        b_ctr = [(int(v[0]), (int(v[1]) + 1) // 2) for v in chords
                 if gap(v) <= g0 + 1e-6]
    b_end = [e for es in _tl_card_ends(bl or []) for e in es if e[0] != 1]

    def arc_ex(deck):
        """The arc's EX cards (not the whip's, tag 1) as (tag, seg)."""
        return [tuple(int(v) for v in l[3:].split(",")[1:3])
                for l in deck or [] if l.startswith("EX ")
                and int(l[3:].split(",")[1]) != 1]

    def minus_arc_ex(deck):
        return [l for l in deck or [] if not (
            l.startswith("EX ") and int(l[3:].split(",")[1]) != 1)]
    t_ex = arc_ex(tl_)
    check(_PASSIVE_CHECKS[7] + ": the line end and the load on the chord at "
          "the curve's FOOT, its segment on the ground (located here), not "
          "the chord at its midpoint; a port on the arc un-ticked: the deck "
          "with no port, byte for byte (sweep and far field); TICKED: that "
          "deck plus ONE EX card, on the foot — TL and LD where they were; "
          "a bowl touching the ground only where it was cut into chords: no "
          "foot, the line at its centre chord; an arch standing on the "
          "ground at both ends refused at the deck write, naming the line "
          "and the edge, while the model build passes it — with no port and "
          "with an un-excited one; the arc with an un-excited port and a "
          "load, no line: the load on the chord carrying its centre, not "
          "its foot",
          fl is not None and foot is not None and foot[0] != 1
          and arc_end == [foot]
          and [tuple(c[1:3]) for c in lumped_cards(fl)] == [foot]
          and il is not None and il == fl and i_ff == f_ff
          and tl_ is not None and t_ex == [foot]
          and minus_arc_ex(tl_) == il and minus_arc_ex(t_ff) == i_ff
          and len(arc_ex(t_ff)) == 1 and arc_ex(t_ff) == t_ex
          and bl is not None and 1 <= len(b_ctr) <= 2 and len(b_end) == 1
          and b_end[0] in b_ctr
          and al is None and a_built == "ok"
          and "transmission line 'Arc line' ends on 'Arc' Edge1" in a_why
          and "BOTH ends" in a_why
          and ail is None and ai_built == "ok"
          and "transmission line 'Arc line' ends on 'Arc' Edge1" in ai_why
          and "BOTH ends" in ai_why
          and idl is not None and len(il_ld) == 1 and il_ld[0] in il_mid
          and _seg_nearest(idl, (1.0, 0.0, 0.0)) not in il_ld,
          "foot: TL arc end {0}, LD {1} (foot {2}); un-ticked {3}; ticked: "
          "EX {4}, rest {5}{6}; bowl: TL end {9} (centre chord {10}){11}; "
          "arch: build {7!r}, write {8!r}; idle arch: build {12!r}, write "
          "{13!r}; idle arc + load: LD {14} (centre chord {15}){16}".format(
              arc_end, [tuple(c[1:3]) for c in lumped_cards(fl or [])], foot,
              "= no port" if il == fl and il and i_ff == f_ff else "DIFFERS",
              t_ex, "= un-ticked" if minus_arc_ex(tl_) == il and tl_
              and minus_arc_ex(t_ff) == i_ff else "DIFFERS",
              "; " + (i_why or t_why) if (i_why or t_why) else "", a_built,
              a_why, b_end, b_ctr, "; " + b_why if b_why else "",
              ai_built[:60], str(ai_why)[:60], il_ld, il_mid,
              "; " + why_il if why_il else "")[:700])

    # FED AT ITS FOOT (AJ's ruling of 2026-10-26). The gate's own quarter
    # arc ALONE, its port excited, over perfect ground: the product's deck
    # must be THIS file's — the chords worked out here from the arc's own
    # equation (centre (1.3, 0, 0) m, radius 0.3 m, equal angles; only the
    # chord count and each chord's segment count read from the product's
    # deck, which are its discretisation's to choose) with 1 V on the FIRST
    # segment of the chord standing on the ground — card for card, the
    # coordinates within one unit of the sixth figure, and the engine's Zin of the
    # two decks the same within the tolerance. The OLD rule — this file's
    # deck fed on the chord nearest the arc's midpoint (located here from
    # FreeCAD's own geometry) — must miss by more than LINE_RULE_MISS
    # tolerances at EVERY frequency (measured on a 3 mm wire, the record's
    # anchor: 1,699 to 2,317). And the rule moves nothing it should not: the
    # same arc in FREE SPACE, and lifted 500 mm clear of the ground, is
    # still fed on the chord nearest its midpoint (the mutant that "moves
    # free-space curves" fails here); an ARCH with both feet down and an
    # excited port is refused at the build (FeedModelError — kept out of
    # Run Solver's solid repair by gui_smoke), naming the edge and port.
    # Review round 3 (2026-10-26) found four ways to break the rule that no
    # case here could see, now built: the quarter arc drawn TOP-DOWN (its
    # foot its LAST chord: a rule reading only the first chord kept the
    # mid-curve feed); the arch LIFTED 500 mm (a rule refusing any ∩ curve
    # over a ground plane passed); a stub ending inside the foot-fed
    # segment (the junction words read the moved "fed" flag: left on the
    # middle chord, the note told the user to split the fed edge — the
    # advice the FEED sentence exists to prevent); and a 40 m-radius arc
    # with NO excited port, its foot 1.5 mm up, beside a fed mast (a snap
    # told that EVERY curve's end chords may be fed wrote that foot on the
    # plane and said it was fed there).
    def arc_only(ground, lift_mm=0.0, shape_pts=quarter, label="ldgate_arcf",
                 level=False, with_load=False, stub_end=None, dup=False):
        doc = FreeCAD.newDocument(label)
        arc = doc.addObject("Part::Feature", "Arc")
        arc.Shape = Part.Arc(*(FreeCAD.Vector(p[0], p[1], p[2] + lift_mm)
                               for p in shape_pts)).toShape()
        f_ana = A.makeAnalysis(doc)
        _set_sweep(f_ana)
        mat = M.makeMaterial(doc, f_ana, category="Metal (PEC)")
        mat.References = [(arc, "Edge1")]
        if dup:
            # the arc listed in a SECOND material too (a stray copy)
            mat.Label = "Copper A"
            m2 = M.makeMaterial(doc, f_ana, category="Metal (PEC)")
            m2.References = [(arc, "Edge1")]
            m2.WireRadius = "2 mm"
            m2.Label = "Copper B"
        if stub_end is not None:
            # a 200 mm stub ending at ``stub_end`` (mm), along -x
            sb = doc.addObject("Part::Feature", "Stub")
            sb.Shape = Part.makeLine(
                FreeCAD.Vector(stub_end[0] - 200.0, 0, stub_end[2]),
                FreeCAD.Vector(*stub_end))
            mat.References = [(arc, "Edge1"), (sb, "Edge1")]
        if level:
            # a wire leaving the foot LEVEL, 300 mm along -x
            lv = doc.addObject("Part::Feature", "Level")
            p0 = shape_pts[0]
            lv.Shape = Part.makeLine(
                FreeCAD.Vector(p0[0] - 300.0, p0[1], p0[2] + lift_mm),
                FreeCAD.Vector(p0[0], p0[1], p0[2] + lift_mm))
            mat.References = [(arc, "Edge1"), (lv, "Edge1")]
        mat.WireRadius = "2 mm"
        pf = P.makeLumpedPort(doc, f_ana)
        pf.References = [(arc, "Edge1")]
        pf.Label = "Port Arc"
        if with_load:
            _load(doc, f_ana, (arc, "Edge1"), **_LINE_LOADS[0][1])
        f_sol = SO.makeSolverNEC2(doc, f_ana)
        f_sol.GroundType = ground
        doc.recompute()
        built = "ok"
        try:
            W.build_wire_model_multi(f_ana, f_sol)
        except Exception as exc:                             # noqa: BLE001
            # 800: the duplicate refusal names the materials ~370 in
            built = "{0}: {1}".format(type(exc).__name__, exc)[:800]
        rep_ = {}
        try:
            W.write_nec(f_ana, f_sol, os.path.join(wd, label + ".nec"),
                        report=rep_)
            with open(os.path.join(wd, label + ".nec")) as fh:
                lines = fh.read().splitlines()
            why = None
        except Exception as exc:                             # noqa: BLE001
            lines, why = None, "{0}: {1}".format(type(exc).__name__,
                                                  exc)[:200]
        mid = _edge_mid_m(arc)
        FreeCAD.closeDocument(doc.Name)
        if stub_end is not None:
            return lines, W.junction_notes(rep_.get("junctions") or []), \
                why, mid
        if level:
            return lines, W.ground_snap_notes(rep_.get("ground_snaps")
                                              or []), why, mid
        if with_load:
            return lines, W.load_notes(rep_.get("loads") or [], (
                140e6, 160e6, 3)) if lines else [], why, mid
        return lines, built, why, mid

    pd, _pb, why_f, mid_f = arc_only("Perfect (PEC image)")
    gws = [l for l in pd or [] if l.startswith("GW ")]
    n_ch = len(gws)
    hand, hand_mid, same, zp, zh, zm = None, None, False, [], [], []
    if pd and n_ch > 3:
        pts = []
        for k in range(n_ch + 1):
            phi = math.pi - 0.5 * math.pi * k / n_ch
            pts.append((1.3 + 0.3 * math.cos(phi), 0.0, 0.3 * math.sin(phi)))

        def gwl(k, n):
            a, b = pts[k], pts[k + 1]
            # six significant figures, as a deck written by hand would be
            return "GW {0},{1},{2}".format(k + 1, n, ",".join(
                "{0:.6g}".format(0.0 if abs(v) < 1e-12 else v)
                for v in a + b + (0.002,)))
        nsegs = [int(l[3:].split(",")[1]) for l in gws]
        body = [gwl(k, nsegs[k]) for k in range(n_ch)]
        tail = [l for l in pd if l.startswith(("GE ", "GN ", "FR "))]
        head = ["CM lumped_load_nec2 11c: the quarter arc by hand", "CE"]
        hand = head + body + tail[:-1] + ["EX 0,1,1,0,1.,0."] + tail[-1:] \
            + ["XQ", "EN"]
        mseg = _seg_nearest(pd, mid_f)
        hand_mid = head + body + tail[:-1] + ["EX 0,{0},{1},0,1.,0.".format(
            *mseg)] + tail[-1:] + ["XQ", "EN"]
        prod = [l for l in pd if not l.startswith(("CM", "CE"))]

        def num_eq(x, y):
            if x[:3] != y[:3] or not x.startswith("GW "):
                return x == y
            fx, fy = x[3:].split(","), y[3:].split(",")
            # within one unit of the deck's sixth figure (1e-5 m at 1.3 m):
            # the arc drawn through three points given to 1 um, and
            # FreeCAD's float noise on an axis, are under it
            return fx[:2] == fy[:2] and len(fx) == len(fy) and all(
                abs(float(u) - float(v)) <= 1e-5
                for u, v in zip(fx[2:], fy[2:]))
        same = len(prod) == len(hand) - 2 and all(
            num_eq(x, y) for x, y in zip(prod, hand[2:]))
        zp = zin_rows(nec.run(pd))
        zh = zin_rows(nec.run(hand))
        zm = zin_rows(nec.run(hand_mid))
    err = [abs(a[1] - b[1]) / _tol1(a[1]) for a, b in zip(zp, zh)]
    miss = [abs(a[1] - b[1]) / _tol1(a[1]) for a, b in zip(zp, zm)]
    free, _b1, why_fr, mid_fr = arc_only("None (free space)",
                                         label="ldgate_arcfree")
    lift, _b2, why_lf, mid_lf = arc_only("Perfect (PEC image)", 500.0,
                                         label="ldgate_arclift")
    arch_pts = ((1000, 0, 0), (1300, 0, 300), (1600, 0, 0))
    _al, a2_built, _aw, _am = arc_only(
        "Perfect (PEC image)", shape_pts=arch_pts, label="ldgate_archf")
    # the same excited arch listed in TWO materials: the refusal naming both
    # materials comes first (review round 3, 2026-10-26: the arch words came
    # first, and a user following their remedy met the duplicate refusal
    # next); and an arch whose left foot is drawn 0.5 mm up and HELD by a
    # level wire (NEC-2 leaves it floating; EMStudio's 1 mm feed rule puts
    # it on the plane), the right foot on the ground: two feet by the two
    # rules together, so refused too (the implementer's default of fix 3: a
    # curve's feet are the drawn ends EITHER rule puts on the ground)
    _ald, ad_built, _awd, _amd = arc_only(
        "Perfect (PEC image)", shape_pts=arch_pts, label="ldgate_archdup",
        dup=True)
    ah_d, _ah_notes, ah_why, _ahm = arc_only(
        "Perfect (PEC image)", shape_pts=((1000, 0, 0.5), (1300, 0, 300),
                                          (1600, 0, 0)),
        label="ldgate_archheld", level=True)
    # the arch LIFTED 500 mm: clear of the ground, fed on the chord nearest
    # its midpoint, not refused
    la_d, la_built, why_la, mid_la = arc_only(
        "Perfect (PEC image)", 500.0, shape_pts=arch_pts,
        label="ldgate_archlift")
    # the quarter arc drawn TOP-DOWN: its foot is its LAST chord, fed on
    # that chord's LAST segment (the one on the ground, located here)
    td_d, _btd, why_td, _mtd = arc_only(
        "Perfect (PEC image)", shape_pts=quarter[::-1], label="ldgate_arctd")
    td_foot = _seg_nearest(td_d, (1.0, 0.0, 0.0)) if td_d else None
    td_gw = [[int(v) for v in l[3:].split(",")[:2]] for l in td_d or []
             if l.startswith("GW ")]
    # a stub ending at the MIDDLE of the foot chord — inside the FEED
    # segment, the chord worked out here from the arc's equation (n_ch
    # chords, as the arc-alone deck has them): the junction note must say
    # that segment carries the FEED
    if n_ch > 3:
        phi = math.radians(90.0 / n_ch)
        c1 = (1300.0 - 300.0 * math.cos(phi), 0.0, 300.0 * math.sin(phi))
        stub_at = ((1000.0 + c1[0]) / 2.0, 0.0, c1[2] / 2.0)
    else:
        stub_at = (1000.5, 0.0, 10.0)
    jd, j_notes, why_j, _mj = arc_only(
        "Perfect (PEC image)", label="ldgate_arcstub", stub_end=stub_at)

    # A foot in NEC-2's grounding band: a 40 m-radius quarter arc of 50 mm
    # wire at 1.8-2.0 MHz is cut into ~1.96 m chords, so NEC-2 grounds an
    # end within 1.96 mm — and its foot is drawn 1.5 mm up, over EMStudio's
    # 1 mm. Fed there, as a straight monopole drawn so is: its base WRITTEN
    # on the plane by the ground snap (which must treat the curve's end
    # chords as fed, or the 1 mm feed rule never sees the base), the EX
    # card on that foot, the snap's note saying it is fed at its base. (The
    # same foot with a wire leaving it LEVEL — HELD by the snap — is the
    # held-foot check below, against a straight wire standing there.)
    def big_arc(level, port=True, mast=False):
        doc = FreeCAD.newDocument("ldgate_bigarc")
        r_ = 40000.0
        q = [FreeCAD.Vector(0, 0, 1.5),
             FreeCAD.Vector(r_ - r_ * math.cos(math.radians(45)), 0,
                            1.5 + r_ * math.sin(math.radians(45))),
             FreeCAD.Vector(r_, 0, 1.5 + r_)]
        arc = doc.addObject("Part::Feature", "Arc")
        arc.Shape = Part.Arc(*q).toShape()
        refs = [(arc, "Edge1")]
        if level:
            lv = doc.addObject("Part::Feature", "Level")
            lv.Shape = Part.makeLine(FreeCAD.Vector(-3000, 0, 1.5), q[0])
            refs.append((lv, "Edge1"))
        if mast:
            # a fed 40 m mast standing on the ground 20 m away
            ms = doc.addObject("Part::Feature", "Mast")
            ms.Shape = Part.makeLine(FreeCAD.Vector(-20000, 0, 0),
                                     FreeCAD.Vector(-20000, 0, 40000))
            refs.append((ms, "Edge1"))
        b_ana = A.makeAnalysis(doc)
        _set_sweep(b_ana, ("1.8 MHz", "2.0 MHz", 3))
        mat = M.makeMaterial(doc, b_ana, category="Metal (PEC)")
        mat.References = refs
        mat.WireRadius = "50 mm"
        if mast:
            P.makeLumpedPort(doc, b_ana).References = [(ms, "Edge1")]
        if port is not None:
            pb = P.makeLumpedPort(doc, b_ana)
            pb.References = [(arc, "Edge1")]
            pb.Excited = port
        b_sol = SO.makeSolverNEC2(doc, b_ana)
        b_sol.GroundType = "Perfect (PEC image)"
        doc.recompute()
        rep_ = {}
        try:
            W.write_nec(b_ana, b_sol, os.path.join(wd, "bigarc.nec"),
                        report=rep_)
            with open(os.path.join(wd, "bigarc.nec")) as fh:
                dl = fh.read().splitlines()
            why = ""
        except Exception as exc:                             # noqa: BLE001
            dl, why = [], "{0}: {1}".format(type(exc).__name__, exc)[:200]
        mid = _edge_mid_m(arc)
        FreeCAD.closeDocument(doc.Name)
        notes = W.ground_snap_notes(rep_.get("ground_snaps") or [])
        gw1 = [[float(x) for x in l[3:].split(",")] for l in dl
               if l.startswith("GW 1,")]
        return (ex_of(dl), _seg_nearest(dl, (0.0, 0.0, 0.0)) if dl else
                None, near_mid(dl, mid) if dl else [],
                gw1[0][4] if gw1 else None,
                (gw1[0][7] - gw1[0][4]) / gw1[0][1] / 1000.0 if gw1
                else None, notes, why)

    bg = big_arc(False)
    # the same arc with NO excited port — none, and an un-excited one —
    # beside a fed mast: nothing feeds it, so the snap leaves its foot where
    # it was drawn (NEC-2 grounds it there anyway) and says nothing of it
    bn = big_arc(False, port=None, mast=True)
    bi = big_arc(False, port=False, mast=True)
    # (A foot the snap HOLDS — a wire leaving it level — is the check after
    # the per-edge note's: the curve against a straight wire standing there.)
    # and a LOAD on the excited arc with NO line on it: the FEED segment, at
    # the foot, in series with the source (with a line the load follows the
    # line end, which hid a centre mark left on the middle chord — mutant F4
    # of fix 2 passed every other check)
    fl_d, fl_notes, why_fl, _mfl = arc_only(
        "Perfect (PEC image)", label="ldgate_arcfl", with_load=True)
    fl_foot = _seg_nearest(fl_d, (1.0, 0.0, 0.0)) if fl_d else None
    why_x = (why_f or why_fr or why_lf or bg[6] or bn[6] or bi[6] or why_fl
             or why_la or why_td or why_j)
    check(_PASSIVE_CHECKS[8] + " (AJ, 2026-10-26: 'Feed it at its foot'): "
          "the arc alone, excited — the product's deck is this file's deck "
          "(chords from the arc's equation, 1 V on the foot chord's first "
          "segment) card for card, and their Zin agree within 0.1 of the "
          "tolerance at all 3 frequencies; fed on the chord nearest the "
          "midpoint (the old rule) it misses by more than {0:g} tolerances "
          "at every one; drawn top-down, fed on its LAST chord's last "
          "segment, on the ground; in free space and lifted clear of the "
          "ground the arc is still fed on the chord nearest its midpoint, "
          "and so is the arch lifted 500 mm; an arch with both feet down, "
          "excited, refused at the build (FeedModelError) naming the edge "
          "and the port — listed in two materials, the refusal naming both "
          "first; one foot held 0.5 mm up, refused too; a foot drawn 1.5 mm "
          "up inside NEC-2's 1.96 mm: "
          "written on the plane and fed there, the note saying so — with no "
          "excited port (none, or an un-excited one) beside a fed mast: "
          "left 1.5 mm up, no note; a stub ending inside the foot-fed "
          "segment: the junction note says that segment carries the FEED; "
          "a load on the excited arc with no line: on the FEED segment at "
          "the foot".format(LINE_RULE_MISS),
          same and len(zp) == len(zh) == len(zm) == 3 and max(err) <= 0.1
          and min(miss) > LINE_RULE_MISS
          and free is not None and len(ex_of(free)) == 1
          and ex_of(free)[0] in near_mid(free, mid_fr)
          and lift is not None and len(ex_of(lift)) == 1
          and ex_of(lift)[0] in near_mid(lift, mid_lf)
          and a2_built.startswith("FeedModelError: 'Arc' Edge1 carries the "
                                  "excited port 'Port Arc'")
          and "stands on the ground at BOTH ends" in a2_built
          and ad_built.startswith("ConnectionModelError: ")
          and "materials 'Copper A' and 'Copper B' both list it" in ad_built
          and ah_d is None and (ah_why or "").startswith(
              "FeedModelError: 'Arc' Edge1 carries the excited port")
          and bg[1] is not None and bg[0] == [bg[1]] and bg[3] == 0.0
          and bg[4] is not None and 0.0015 < bg[4]
          and any("is written ON it (z = 0) and 'Arc' Edge1 is fed at its "
                  "base" in n for n in bg[5])
          and all(b[3] == 0.0015 and b[5] == [] and len(b[0]) == 1
                  and b[4] is not None and 0.0015 < b[4] for b in (bn, bi))
          and td_d is not None and td_foot is not None and len(td_gw) > 3
          and ex_of(td_d) == [td_foot] and list(td_foot) == td_gw[-1]
          and la_d is not None and la_built == "ok"
          and len(ex_of(la_d)) == 1 and ex_of(la_d)[0] in near_mid(la_d,
                                                                   mid_la)
          and jd is not None and any(
              n.startswith("'Stub' Edge1 is NOT connected to 'Arc' Edge1")
              and "That segment carries the FEED" in n for n in j_notes)
          and fl_d is not None and fl_foot is not None
          and ex_of(fl_d) == [fl_foot]
          and [tuple(c[1:3]) for c in lumped_cards(fl_d)] == [fl_foot]
          and any("on the FEED segment, in series with the source" in n
                  for n in fl_notes),
          "deck {0} ({1} chords); Zin err/tol {2}; mid-curve miss {3} tol; "
          "free EX {4} (mid {5}); lifted EX {6} (mid {7}); arch {8!r}; "
          "1.5 mm foot EX {10} (foot {11}, z {12}, tol {13}){9}"
          .format("= this file's" if same else "DIFFERS", n_ch,
                  ["{0:.3g}".format(e) for e in err],
                  ["{0:.0f}".format(e) for e in miss], ex_of(free),
                  near_mid(free, mid_fr), ex_of(lift),
                  near_mid(lift, mid_lf), a2_built[:90],
                  "; " + why_x if why_x else "", bg[0], bg[1], bg[3],
                  bg[4])[:500] + "; no excited port beside a mast: z {0} / "
          "{1}, notes {2} / {3}; top-down EX {4} (foot {5}, last GW {6}); "
          "lifted arch {7!r} EX {8} (mid {9}); stub notes {10!r}; arc + "
          "load: EX {11} LD {12} (foot {13}); arch twice {14!r}; arch, one "
          "foot held {15!r}".format(
              bn[3], bi[3], len(bn[5]), len(bi[5]), ex_of(td_d), td_foot,
              td_gw[-1:], la_built[:40], ex_of(la_d), near_mid(la_d, mid_la)
              if la_d else [], [n[:90] for n in j_notes], ex_of(fl_d),
              [tuple(c[1:3]) for c in lumped_cards(fl_d or [])],
              fl_foot, ad_built[:70], str(ah_why)[:70])[:800])

    # CLEAR OF THE GROUND (the gate review, 2026-10-25: the only elevated
    # control was a horizontal dipole, which the "rising" test alone
    # excludes, so a rule that took ANY wire rising from a drawn end as
    # standing on the ground passed — measured there, an elevated
    # vertical's line end at its BOTTOM segment: TL 1,11,2,1, Zin 140 MHz
    # 63.92 - j2.22 -> 92.64 - j37.66 ohm). A fed whip W1 on the ground,
    # joined by lines to a VERTICAL element E1 from 1.0 to 1.9 m and a
    # SLOPING one E2 from (0.8, 0, 0.5) to (1.1, 0, 0.9) m — both rising,
    # neither standing on the ground: each line's far end on its element's
    # CENTRE segment (located here at the edge's midpoint), with no port and
    # with an un-excited port on each — the two decks byte for byte the
    # same.
    from emstudio.objects import query

    clear = {}
    for tag, idle in (("noport", False), ("idle", True)):
        doc = FreeCAD.newDocument("ldgate_tlclear")
        w1 = doc.addObject("Part::Feature", "W1")
        w1.Shape = Part.makeLine(FreeCAD.Vector(0, 0, 0),
                                 FreeCAD.Vector(0, 0, 500))
        e1 = doc.addObject("Part::Feature", "E1")
        e1.Shape = Part.makeLine(FreeCAD.Vector(400, 0, 1000),
                                 FreeCAD.Vector(400, 0, 1900))
        e2 = doc.addObject("Part::Feature", "E2")
        e2.Shape = Part.makeLine(FreeCAD.Vector(800, 0, 500),
                                 FreeCAD.Vector(1100, 0, 900))
        k_ana = A.makeAnalysis(doc)
        _set_sweep(k_ana)
        mat = M.makeMaterial(doc, k_ana, category="Metal (PEC)")
        mat.References = [(o, "Edge1") for o in (w1, e1, e2)]
        mat.WireRadius = "3 mm"
        P.makeLumpedPort(doc, k_ana).References = [(w1, "Edge1")]
        if idle:
            for o in (e1, e2):
                pi_ = P.makeLumpedPort(doc, k_ana)
                pi_.References = [(o, "Edge1")]
                pi_.Excited = False
        for o, nm in ((e1, "Line E1"), (e2, "Line E2")):
            TL.makeTransmissionLine(doc, k_ana, references=[
                (w1, "Edge1"), (o, "Edge1")], z0_ohm=300.0).Label = nm
        k_sol = SO.makeSolverNEC2(doc, k_ana)
        k_sol.GroundType = "Perfect (PEC image)"
        doc.recompute()
        lines, _n, _l, why_k = _try_deck(
            k_ana, k_sol, os.path.join(wd, "tlclear_{0}.nec".format(tag)))
        ctr = ((_own_port(lines, e1), _own_port(lines, e2)) if lines
               else (None, None))
        n_ports = len(query.get_ports(k_ana))
        clear[tag] = (lines, ctr, why_k, n_ports)
        FreeCAD.closeDocument(doc.Name)
    cl, cctr, cwhy, cnp = clear["noport"]
    il2, _ictr, iwhy, inp = clear["idle"]
    far = [e[1] for e in _tl_card_ends(cl or [])]
    check(_PASSIVE_CHECKS[9] + ": a vertical element 1.0-1.9 m up and a "
          "sloping one clear of the ground, each joined to a grounded whip "
          "by a line — each line's far end on its element's CENTRE segment "
          "(located here), not its bottom; with an un-excited port on each, "
          "the deck byte for byte the same",
          cl is not None and None not in cctr and far == list(cctr)
          and (cnp, inp) == (1, 3) and il2 == cl,
          "TL far ends {0} (centres {1}); ports {2}; idle {3}{4}".format(
              far, cctr, (cnp, inp), "= no port" if il2 == cl and cl
              else "DIFFERS", "; " + (cwhy or iwhy) if (cwhy or iwhy)
              else "")[:400])

    # THE RULE IS PER EDGE (the engine review of 2026-10-25, finding 2): a
    # vertical drawn as TWO edges — a 100 mm foot edge and 400 mm above it
    # — with the line on the UPPER edge connects at that edge's centre,
    # 300 mm up, silently (measured there: Zin 150 MHz 42.28 + j11.52 ohm
    # against 40.00 + j16.21 with the line on the foot edge). Not changed —
    # said: ONE run note, only where it is exact (writer.line_end_notes:
    # down from the edge's lower end through single joins to an edge
    # standing on the ground), naming the line, the edge, the height THIS
    # file reads off the TL card's segment, the edge it stands on and the
    # edge to end the line on — through Run Solver's runner too. No note:
    # the line on the foot edge (it connects at the base), the same stack
    # in free space, or lifted 200 mm clear of the ground, or an L whose
    # upper edge is level. Review round 3 (2026-10-26) found the walk never
    # tried through a BRANCH or from a stack drawn TOP-DOWN (a walk through
    # a three-way join, naming one leg, and one starting at the first drawn
    # end instead of the lower, passed every row), and a three-way join
    # NEC-2 makes within its tolerance but not at one deck point (an arch's
    # two arcs, one ending 2.1e-17 m off the other's point, under a
    # vertical) walked as a single join: a note naming one of the arch's
    # feet. Now: the two-edge stack with a LEVEL wire at its 100 mm joint
    # (a branch) — no note; the stack drawn top-down — the note; a vertical
    # on that arch's top — no note.
    from emstudio.solvers.nec2 import runner as NR

    def stack(tag, pts, edge, ground="Perfect (PEC image)", run=False,
              extra=(), arcs=(), w1_x=0.0):
        doc = FreeCAD.newDocument("ldgate_stack")
        w1 = doc.addObject("Part::Feature", "W1")
        w1.Shape = Part.makeLine(FreeCAD.Vector(w1_x, 0, 0),
                                 FreeCAD.Vector(w1_x, 0, 500))
        w2 = doc.addObject("Part::Feature", "W2")
        w2.Shape = Part.makePolygon([FreeCAD.Vector(*q) for q in pts])
        s_ana = A.makeAnalysis(doc)
        _set_sweep(s_ana)
        mat = M.makeMaterial(doc, s_ana, category="Metal (PEC)")
        mat.References = [(w1, "Edge1")] + [
            (w2, "Edge{0}".format(k + 1)) for k in range(len(pts) - 1)]
        for k, (a_, b_) in enumerate(extra):
            # extra straight wires (a level wire at a joint)
            xo = doc.addObject("Part::Feature", "X{0}".format(k + 1))
            xo.Shape = Part.makeLine(FreeCAD.Vector(*a_), FreeCAD.Vector(*b_))
            mat.References = list(mat.References) + [(xo, "Edge1")]
        for k, (a_, m_, b_) in enumerate(arcs):
            # arcs through three points (an arch drawn as two arcs)
            ao = doc.addObject("Part::Feature", "A{0}".format(k + 1))
            ao.Shape = Part.Arc(*(FreeCAD.Vector(*q)
                                  for q in (a_, m_, b_))).toShape()
            mat.References = list(mat.References) + [(ao, "Edge1")]
        mat.WireRadius = "3 mm"
        P.makeLumpedPort(doc, s_ana).References = [(w1, "Edge1")]
        TL.makeTransmissionLine(doc, s_ana, references=[
            (w1, "Edge1"), (w2, edge)], z0_ohm=300.0).Label = "Stack line"
        s_sol = SO.makeSolverNEC2(doc, s_ana)
        s_sol.GroundType = ground
        doc.recompute()
        rep_ = {}
        try:
            W.write_nec(s_ana, s_sol, os.path.join(wd, "stack_" + tag
                                                   + ".nec"), report=rep_)
            with open(os.path.join(wd, "stack_" + tag + ".nec")) as fh:
                dl = fh.read().splitlines()
            why = ""
        except Exception as exc:                             # noqa: BLE001
            dl, why = [], "{0}: {1}".format(type(exc).__name__, exc)[:200]
        run_notes = None
        if run and not why:
            try:
                rr = NR.run(s_ana, s_sol)
                run_notes = [t for t in (rr.meta.get("notes") or [])
                             if t.startswith("Transmission line ")]
            except Exception as exc:                         # noqa: BLE001
                why = "run: {0}: {1}".format(type(exc).__name__, exc)[:200]
        FreeCAD.closeDocument(doc.Name)
        far = [e[1] for e in _tl_card_ends(dl)]
        seg_z = None
        if far:
            hit = [c for c in gw_segments(dl) if (c[0], c[1]) == far[0]]
            seg_z = hit[0][2][2] * 1e3 if hit else None
        return rep_.get("line_notes"), run_notes, seg_z, why

    two = ((400, 0, 0), (400, 0, 100), (400, 0, 500))
    three = ((400, 0, 0), (400, 0, 100), (400, 0, 250), (400, 0, 500))
    up = stack("up", two, "Edge2", run=True)
    top = stack("top", three, "Edge3")
    # drawn top-down: W2's Edge1 is now the UPPER edge, Edge2 the foot
    tdn = stack("topdown", two[::-1], "Edge1")
    # the arch's two arcs meeting at its top, (0, 0, 150) mm, with a
    # vertical W2 standing there — the first arc drawn to end 1 um off that
    # point, so the three ends are two DECK points that NEC-2 joins (its
    # tolerance here is tens of um): the review's case, where FreeCAD's own
    # float noise put an arc's end 2.1e-17 m off, made deterministic here
    # (noise depends on the FreeCAD build). On the axis x = 0, where a deck
    # prints such an offset; the fed whip W1 moved 2 m away.
    x_ = math.sqrt(300.0 ** 2 - 150.0 ** 2)
    zm_ = -150.0 + math.sqrt(300.0 ** 2 - 150.0 ** 2)
    rest = [stack("foot", two, "Edge1"),
            stack("free", two, "Edge2", ground="None (free space)"),
            stack("lift", ((400, 0, 200), (400, 0, 300), (400, 0, 700)),
                  "Edge2"),
            stack("ell", ((400, 0, 0), (400, 0, 400), (700, 0, 400)),
                  "Edge2"),
            stack("branch", two, "Edge2", extra=(((400, 0, 100),
                                                   (100, 0, 100)),)),
            stack("archtop", ((0, 0, 150), (0, 0, 450)), "Edge1",
                  arcs=(((-x_, 0, 0), (-150, 0, zm_), (0.001, 0, 150)),
                        ((0, 0, 150), (150, 0, zm_), (x_, 0, 0))),
                  w1_x=2000.0)]
    want_up = ("Transmission line 'Stack line' connects at the CENTRE of "
               "'W2' Edge2, {0:.4g} mm above the ground: a line end on an "
               "edge standing on the ground connects at its base, but 'W2' "
               "Edge2 stands on 'W2' Edge1, not on the ground — the rule is "
               "per edge. To connect the line at the base, end it on 'W2' "
               "Edge1, the edge standing on the ground.".format(
                   up[2] if up[2] is not None else -1.0))
    why_s = "; ".join(r[3] for r in [up, top, tdn] + rest if r[3])
    want_td = want_up.replace("'W2' Edge2", "'W2' Edge@").replace(
        "'W2' Edge1", "'W2' Edge2").replace("'W2' Edge@", "'W2' Edge1")
    check(_PASSIVE_CHECKS[10] + ": a vertical drawn as two edges, the line "
          "on the upper one — ONE note naming the line, the edge, its height "
          "(300 mm, read here off the TL card's segment), the edge it stands "
          "on and the one to end the line on, in the deck report and in Run "
          "Solver's notes; the same stack drawn top-down — the same note, "
          "the edges named as drawn; three edges, the line on the top one — "
          "the edge below it and the foot edge named; no note with the line "
          "on the foot edge, in free space, lifted clear of the ground, on a "
          "level top edge, at a BRANCH (a level wire at the joint), or on a "
          "vertical standing on an arch's top (NEC-2 joins three ends there, "
          "within its tolerance)",
          up[2] is not None and abs(up[2] - 300.0) < 1e-6
          and up[0] == [want_up] and up[1] == [want_up]
          and tdn[2] is not None and abs(tdn[2] - 300.0) < 1e-6
          and tdn[0] == [want_td]
          and top[0] is not None and len(top[0]) == 1
          and "'W2' Edge3 stands on 'W2' Edge2, not on the ground" in
          top[0][0] and "end it on 'W2' Edge1, the edge" in top[0][0]
          and len(rest) == 6 and all(r[0] == [] for r in rest),
          "two edges: {0!r} (run {1!r}); top-down: {5!r}; three: {2!r}; "
          "others {3}{4}"
          .format((up[0] or ["-"])[0][:120], (up[1] or ["-"])[0][:40],
                  (top[0] or ["-"])[0][:160], [r[0] for r in rest],
                  "; " + why_s if why_s else "",
                  (tdn[0] or ["-"])[0][:160])[:600])

    # A CLOSED LOOP RESTING ON ITS SEAM (AJ's ruling of 2026-10-26, "As
    # v1.14.0": a closed loop never counts as standing on the ground; it is
    # fed and line-ended exactly as in v1.14.0, whatever its seam). Review
    # round 3 found fix 2 counting the one seam vertex as TWO feet (the
    # loop's first and last chords both rise from it) and refusing the loop
    # as an arch — excited, or with a line — while the same loop with its
    # seam at the side built: the user cannot see a seam. v1.14.0's rule,
    # located here from FreeCAD's own geometry: the excited loop fed on the
    # chord nearest its midpoint (its TOP for a seam at the bottom), the
    # line on that chord's centre segment, port or no port, ticked or not.
    # Rows (a vertical circle, radius 150 mm, 2 mm wire, beside the fed
    # whip, joined to it by a 300 ohm line): the seam at the bottom, its
    # port excited / un-excited / absent; the loop alone, excited, over the
    # ground and in free space (the same EX card: the ground moves nothing
    # on a loop); the seam at the side, excited. No refusal anywhere, no
    # ground-snap note (the seam is drawn at z = 0).
    def loop_doc(tag, seam_down=True, lport=True, line=True, ground=True):
        doc = FreeCAD.newDocument("ldgate_loop_" + tag)
        lp_ = doc.addObject("Part::Feature", "Loop")
        cshape = Part.makeCircle(150.0, FreeCAD.Vector(1300, 0, 150),
                                 FreeCAD.Vector(0, 1, 0))
        if seam_down:
            cshape.rotate(FreeCAD.Vector(1300, 0, 150),
                          FreeCAD.Vector(0, 1, 0), 90)
        lp_.Shape = cshape
        refs = [(lp_, "Edge1")]
        wh_ = None
        if line or lport is not True:
            wh_ = doc.addObject("Part::Feature", "Whip")
            wh_.Shape = Part.makeLine(FreeCAD.Vector(0, 0, 0),
                                      FreeCAD.Vector(0, 0, 500))
            refs.insert(0, (wh_, "Edge1"))
        l_ana = A.makeAnalysis(doc)
        _set_sweep(l_ana)
        mat_ = M.makeMaterial(doc, l_ana, category="Metal (PEC)")
        mat_.References = refs
        mat_.WireRadius = "2 mm"
        if wh_ is not None:
            P.makeLumpedPort(doc, l_ana).References = [(wh_, "Edge1")]
        if lport is not None:
            pl_ = P.makeLumpedPort(doc, l_ana)
            pl_.References = [(lp_, "Edge1")]
            pl_.Excited = lport
            pl_.Label = "Port Loop"
        if line:
            TL.makeTransmissionLine(doc, l_ana, references=[
                (wh_, "Edge1"), (lp_, "Edge1")],
                z0_ohm=300.0).Label = "Loop line"
        l_sol = SO.makeSolverNEC2(doc, l_ana)
        l_sol.GroundType = ("Perfect (PEC image)" if ground
                            else "None (free space)")
        doc.recompute()
        e_ = lp_.Shape.Edges[0]
        seam = e_.Vertexes[0].Point
        rep_ = {}
        try:
            W.write_nec(l_ana, l_sol, os.path.join(wd, "loop_{0}.nec"
                                                   .format(tag)), report=rep_)
            with open(os.path.join(wd, "loop_{0}.nec".format(tag))) as fh:
                dl = fh.read().splitlines()
            why = ""
        except Exception as exc:                             # noqa: BLE001
            dl, why = [], "{0}: {1}".format(type(exc).__name__, exc)[:200]
        mid = _edge_mid_m(lp_)
        FreeCAD.closeDocument(doc.Name)
        lt = [t for t in range(1, len(dl) + 1) if any(
            l.startswith("GW {0},".format(t)) for l in dl)]
        # the loop's own tags: every GW but the whip's (listed first)
        own = lt[1:] if wh_ is not None else lt
        return {"deck": dl, "why": why, "mid": near_mid(dl, mid),
                "ex": [e for e in ex_of(dl) if e[0] in own],
                "tl": [e for es in _tl_card_ends(dl) for e in es
                       if e[0] in own],
                "snaps": W.ground_snap_notes(rep_.get("ground_snaps") or []),
                "seam_z": seam.z, "own": own}

    lx = loop_doc("exc")
    li = loop_doc("idle", lport=False)
    ln = loop_doc("noport", lport=None)
    la_ = loop_doc("alone", line=False)
    lf_ = loop_doc("free", line=False, ground=False)
    ls_ = loop_doc("side", seam_down=False)
    why_lp = "; ".join(r["why"] for r in (lx, li, ln, la_, lf_, ls_)
                       if r["why"])

    def minus_loop_ex(r):
        return [l for l in r["deck"] if not (
            l.startswith("EX ") and int(l[3:].split(",")[1]) in r["own"])]
    check(_PASSIVE_CHECKS[11] + " (AJ, 2026-10-26: 'As v1.14.0'): the seam "
          "drawn at the bottom, on the ground — excited: fed on the chord "
          "nearest the loop's midpoint (its top), the line on that EX "
          "segment; un-excited and with no port: the excited deck less its "
          "EX card (the line where it was); alone, over the ground and in "
          "free space: the same EX card; the seam at the side: fed and "
          "line-ended at its midpoint too; no refusal, no ground-snap note",
          all(r["deck"] and not r["snaps"] for r in (lx, li, ln, la_, lf_,
                                                     ls_))
          and abs(lx["seam_z"]) < 1e-9 and abs(ls_["seam_z"] - 150.0) < 1e-6
          and len(lx["ex"]) == 1 and lx["ex"][0] in lx["mid"]
          and lx["tl"] == lx["ex"]
          and minus_loop_ex(lx) == li["deck"] == ln["deck"]
          and len(la_["ex"]) == 1 and la_["ex"][0] in la_["mid"]
          and la_["ex"] == lf_["ex"]
          and len(ls_["ex"]) == 1 and ls_["ex"][0] in ls_["mid"]
          and ls_["tl"] == ls_["ex"],
          "seam-down: EX {0} TL {1} (midpoint chord {2}); un-ticked {3}; "
          "alone EX {4} / free {5}; side: EX {6} TL {7} (mid {8}); seam z "
          "{9} / {10}; snap notes {11}{12}".format(
              lx["ex"], lx["tl"], lx["mid"],
              "= excited less EX" if minus_loop_ex(lx) == li["deck"]
              == ln["deck"] and li["deck"] else "DIFFERS",
              la_["ex"], lf_["ex"], ls_["ex"], ls_["tl"], ls_["mid"],
              lx["seam_z"], ls_["seam_z"],
              sum(len(r["snaps"]) for r in (lx, li, ln, la_, lf_, ls_)),
              "; " + why_lp if why_lp else "")[:600])

    # A FOOT THE GROUND SNAP HOLDS (AJ's ruling of 2026-10-26, "Match the
    # straight wire": where a wire leaves a curve's foot level, so the snap
    # leaves it where it was drawn, the curve does exactly what a straight
    # vertical standing there does — within 1 mm, fed at its foot, as
    # EMStudio's 1 mm rule feeds the straight wire at its base though NEC-2
    # leaves that foot floating; over 1 mm, fed mid-curve, as the straight
    # wire is fed at its centre though NEC-2 grounds it; and line ends and
    # loads then follow the straight wire's rules too). Review round 3
    # found fix 2 feeding the 0.5 mm foot mid-curve where the straight wire
    # beside it was fed at its base. Each document: the whip — the gate's
    # quarter arc, or a straight vertical from the SAME foot — with a level
    # wire leaving the foot, a fed partner (a whip, or a 40 m mast), and per
    # row an excited / un-excited port, a 300 ohm line to the partner, a
    # load. Small: foot 0.5 mm up, 2 mm wire, 140-160 MHz (NEC-2's
    # tolerance ~0.03 mm: it floats). Big: the 40 m-radius arc of check 8
    # (or a 40 m vertical), 50 mm wire, 1.8-2.0 MHz, foot 1.5 mm up (NEC-2
    # grounds it within ~2 mm). Located here: the foot segment (nearest the
    # foot point, of the whip's own GW cards, which precede the level
    # wire's), the curve's centre chord (near_mid) and the straight wire's
    # centre segment (_own_port).
    def held_doc(tag, curve, big, wport, line=False, load_=False):
        doc = FreeCAD.newDocument("ldgate_held_" + tag)
        if big:
            z0_, r_ = 1.5, 40000.0
            foot = (0.0, 0.0, z0_)
            if curve:
                shp = Part.Arc(FreeCAD.Vector(*foot), FreeCAD.Vector(
                    r_ - r_ * math.cos(math.radians(45)), 0,
                    z0_ + r_ * math.sin(math.radians(45))),
                    FreeCAD.Vector(r_, 0, z0_ + r_)).toShape()
            else:
                shp = Part.makeLine(FreeCAD.Vector(*foot),
                                    FreeCAD.Vector(0, 0, z0_ + r_))
            lv_ = Part.makeLine(FreeCAD.Vector(-3000, 0, z0_),
                                FreeCAD.Vector(*foot))
            pa_ = Part.makeLine(FreeCAD.Vector(-20000, 0, 0),
                                FreeCAD.Vector(-20000, 0, 40000))
            sweep, rad = ("1.8 MHz", "2.0 MHz", 3), "50 mm"
        else:
            z0_ = 0.5
            foot = (1000.0, 0.0, z0_)
            if curve:
                shp = Part.Arc(*(FreeCAD.Vector(p_[0], p_[1], p_[2] + z0_)
                                 for p_ in quarter)).toShape()
            else:
                shp = Part.makeLine(FreeCAD.Vector(*foot),
                                    FreeCAD.Vector(1000, 0, 300 + z0_))
            lv_ = Part.makeLine(FreeCAD.Vector(700, 0, z0_),
                                FreeCAD.Vector(*foot))
            pa_ = Part.makeLine(FreeCAD.Vector(0, 0, 0),
                                FreeCAD.Vector(0, 0, 500))
            sweep, rad = LINE_SWEEP, "2 mm"
        wo = doc.addObject("Part::Feature", "C")
        wo.Shape = shp
        lo = doc.addObject("Part::Feature", "Level")
        lo.Shape = lv_
        po = doc.addObject("Part::Feature", "Partner")
        po.Shape = pa_
        h_ana = A.makeAnalysis(doc)
        _set_sweep(h_ana, sweep)
        mat_ = M.makeMaterial(doc, h_ana, category="Metal (PEC)")
        mat_.References = [(wo, "Edge1"), (lo, "Edge1"), (po, "Edge1")]
        mat_.WireRadius = rad
        P.makeLumpedPort(doc, h_ana).References = [(po, "Edge1")]
        pw = P.makeLumpedPort(doc, h_ana)
        pw.References = [(wo, "Edge1")]
        pw.Excited = wport
        pw.Label = "Port C"
        if line:
            TL.makeTransmissionLine(doc, h_ana, references=[
                (wo, "Edge1"), (po, "Edge1")], z0_ohm=300.0).Label = \
                "Held line"
        if load_:
            _load(doc, h_ana, (wo, "Edge1"), **_LINE_LOADS[0][1])
        h_sol = SO.makeSolverNEC2(doc, h_ana)
        h_sol.GroundType = "Perfect (PEC image)"
        doc.recompute()
        rep_ = {}
        try:
            W.write_nec(h_ana, h_sol, os.path.join(wd, "held_{0}.nec"
                                                   .format(tag)), report=rep_)
            with open(os.path.join(wd, "held_{0}.nec".format(tag))) as fh:
                dl = fh.read().splitlines()
            why = ""
        except Exception as exc:                             # noqa: BLE001
            dl, why = [], "{0}: {1}".format(type(exc).__name__, exc)[:200]
        mid = _edge_mid_m(wo)
        ctr = (near_mid(dl, mid) if curve else
               ([_own_port(dl, wo)] if dl else []))
        FreeCAD.closeDocument(doc.Name)
        gws = [[float(x) for x in l[3:].split(",")] for l in dl
               if l.startswith("GW ")]
        # the whip's GW cards precede the level wire's (the first level
        # card at the foot's height)
        lvl = next((int(g[0]) for g in gws if g[4] == g[7]
                    and abs(g[4] - z0_ / 1e3) < 1e-9), None)
        own = list(range(1, lvl)) if lvl else []
        foot_m = tuple(v / 1e3 for v in foot)
        segs_ = [g_ for g_ in gw_segments(dl) if g_[0] in own]
        fs = (min(segs_, key=lambda g_: math.dist(g_[2], foot_m))[:2]
              if segs_ else None)
        return {"why": why, "foot": fs, "ctr": ctr,
                "ex": [e for e in ex_of(dl) if e[0] in own],
                "tl": [e for es in _tl_card_ends(dl) for e in es
                       if e[0] in own],
                "ld": [tuple(c[1:3]) for c in lumped_cards(dl)
                       if c[1] in own],
                "snaps": W.ground_snap_notes(rep_.get("ground_snaps") or []),
                "gw1_z": gws[0][4] if gws else None}

    held = {}
    for big in (False, True):
        for curve in (True, False):
            for row, kw in (("exc", dict(wport=True)),
                            ("idle_line", dict(wport=False, line=True)),
                            ("exc_line", dict(wport=True, line=True)),
                            ("exc_load", dict(wport=True, load_=True)),
                            ("idle_load", dict(wport=False, load_=True))):
                key = ("big" if big else "small", "curve" if curve
                       else "straight", row)
                held[key] = held_doc("_".join(key), curve, big, **kw)
    why_h = "; ".join(r["why"] for r in held.values() if r["why"])

    def place(r, row):
        """Where the row's card lands, in the straight wire's terms: 'foot'
        (the segment on the ground) or 'centre' (the chord or segment
        carrying the edge's centre) — or what it is."""
        got = {"exc": r["ex"], "exc_line": r["tl"], "idle_line": r["tl"],
               "exc_load": r["ld"], "idle_load": r["ld"]}[row]
        if len(got) != 1:
            return "{0} cards".format(len(got))
        if got[0] == r["foot"]:
            return "foot"
        if got[0] in r["ctr"]:
            return "centre"
        return "elsewhere {0}".format(got[0])
    want = {("small", "exc"): "foot", ("small", "exc_line"): "foot",
            ("small", "idle_line"): "centre", ("small", "exc_load"): "foot",
            ("small", "idle_load"): "centre",
            ("big", "exc"): "centre", ("big", "exc_line"): "centre",
            ("big", "idle_line"): "foot", ("big", "exc_load"): "centre",
            ("big", "idle_load"): "centre"}
    got_p = {k: place(r, k[2]) for k, r in held.items()}
    same = all(got_p[(b, "curve", row)] == got_p[(b, "straight", row)]
               == want[(b, row)] for (b, row) in want)
    # the run notes say what EMStudio does at that foot, the same words for
    # the curve and the straight wire: held, and (small) fed THERE as a
    # monopole on the ground though NEC-2 floats it, (big) fed at its
    # centre though NEC-2 grounds it; the foot left as drawn
    notes_ok = all(
        r["gw1_z"] is not None and abs(r["gw1_z"] - (0.0005 if b == "small"
                                                     else 0.0015)) < 1e-12
        and any("'C' Edge1 and 'Level' Edge1: the base at" in n
                and "was NOT written on the plane" in n
                and (("FLOATING" in n and "while EMStudio feeds 'C' Edge1 "
                      "there as a monopole on the ground" in n)
                     if b == "small" else
                     ("NEC-2 grounds it" in n and "EMStudio feeds 'C' Edge1 "
                      "at its centre" in n)) for n in r["snaps"])
        for (b, _c, row), r in held.items() if row == "exc")
    check(_PASSIVE_CHECKS[12] + " (AJ, 2026-10-26: 'Match the straight "
          "wire'): a level wire at the foot, the quarter arc against a "
          "straight vertical from the same foot — 0.5 mm up (NEC-2 floats "
          "it): fed at the FOOT, a line or a load on the excited whip at the "
          "foot, on the un-excited one at its centre; 1.5 mm up on 40 m "
          "chords (NEC-2 grounds it): fed at its CENTRE, the line and load "
          "on the excited whip there, the un-excited whip's line at its "
          "foot, its load at its centre — the curve and the straight wire "
          "alike in all 10 rows, and their held notes the same words",
          same and notes_ok and not why_h,
          "{0}{1}".format(", ".join(
              "{0} {1}: {2}/{3}".format(b, row, got_p[(b, "curve", row)],
                                        got_p[(b, "straight", row)])
              for (b, row) in want), "; notes ok" if notes_ok else
              "; NOTES DIFFER: " + repr([n[:100] for (b, c, row), r in
                                          held.items() if row == "exc"
                                          for n in r["snaps"]])[:300])[:700]
          + ("; " + why_h if why_h else ""))

def _pair_doc(doc, reverse=False):
    """(analysis, solver, W1, W2, line) — two 500 mm whips 400 mm apart on
    perfect ground (radius 3 mm, 140-160 MHz), W1 fed at its base, joined
    by an ideal 300 ohm line 0.3 m long named 'Pair line' — W2 with NO port,
    the passive vertical of a phased pair. ``reverse``: the line references
    W2 first. No engine runs it: 11c reads its cards only."""
    import FreeCAD
    import Part

    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO
    from emstudio.objects import transmission_line as TL

    w1 = doc.addObject("Part::Feature", "W1")
    w1.Shape = Part.makeLine(FreeCAD.Vector(0, 0, 0),
                             FreeCAD.Vector(0, 0, 500))
    w2 = doc.addObject("Part::Feature", "W2")
    w2.Shape = Part.makeLine(FreeCAD.Vector(400, 0, 0),
                             FreeCAD.Vector(400, 0, 500))
    ana = A.makeAnalysis(doc)
    _set_sweep(ana)
    mat = M.makeMaterial(doc, ana, category="Metal (PEC)")
    mat.References = [(w1, "Edge1"), (w2, "Edge1")]
    mat.WireRadius = "3 mm"
    port = P.makeLumpedPort(doc, ana)
    port.References = [(w1, "Edge1")]
    refs = [(w1, "Edge1"), (w2, "Edge1")]
    line = TL.makeTransmissionLine(doc, ana, references=refs[::-1] if reverse
                                   else refs, z0_ohm=300.0)
    line.LineLength = "300 mm"
    line.Label = "Pair line"
    sol = SO.makeSolverNEC2(doc, ana)
    sol.GroundType = "Perfect (PEC image)"
    doc.recompute()
    return ana, sol, w1, w2, line


def _refuses(label, fn, phrase, exc_type=Exception):
    """One check: ``fn`` raises ``exc_type`` with ``phrase`` in its text.

    The TYPE matters for the load refusals: Run Solver's preflight sends any
    other NEC-2 failure in a solid-referencing analysis to the destructive
    solid repair, and only a LoadModelError is kept out of it (review,
    2026-10-18)."""
    try:
        fn()
    except Exception as exc:                                 # noqa: BLE001
        msg = str(exc)
        check("refuses: " + label, isinstance(exc, exc_type)
              and phrase.lower() in msg.lower(),
              "{0}: {1}".format(type(exc).__name__, msg[:120]))
        return
    check("refuses: " + label, False, "no error raised")


def _refusals(wd):
    """Anchor 9."""
    import FreeCAD
    import Part

    from emstudio.cosite import isolation
    from emstudio.objects import solver_objs as SO
    from emstudio.solvers.nec2 import writer as W
    from emstudio.solvers.openems import writer as OW
    from emstudio.solvers.palace import runner as PR

    print("-- 9. refusals")
    doc = FreeCAD.newDocument("ldgate_refuse")
    ana, sol, wire = _whip(doc)
    build = lambda: W.build_wire_model_multi(ana, sol)        # noqa: E731

    lme = W.LoadModelError

    def with_load(ref, phrase, label, **vals):
        obj = _load(doc, ana, ref, **vals)
        try:
            _refuses(label, build, phrase, lme)
        finally:
            doc.removeObject(obj.Name)

    # Matched on the vertex-only GUIDANCE: the generic message also names
    # "Vertex2", so matching "vertex" passed with this branch deleted
    # (mutation M15, 2026-10-18).
    with_load((wire, "Vertex2"), "junction between two",
              "a vertex, with the vertex-specific advice", l=1e-6)
    with_load((wire, ""), "ONE wire EDGE", "a whole multi-edge object", l=1e-6)
    obj = _load(doc, ana, (wire, "Edge2"), l=1e-6)
    obj.References = [(wire, ("Edge2", "Edge3"))]
    _refuses("two sub-elements", build, "exactly one wire edge", lme)
    doc.removeObject(obj.Name)
    a = _load(doc, ana, (wire, "Edge2"), l=1e-6)
    b = _load(doc, ana, (wire, "Edge2"), r=5.0)
    _refuses("two loads on one edge", build, "same edge", lme)
    doc.removeObject(a.Name)
    doc.removeObject(b.Name)
    with_load((wire, "Edge2"), "changes nothing", "an all-zero series load")
    # Both engines print a NaN input impedance for that deck and exit 0
    # (nec2c "-NAN", nec2++ "NAN": the 10-18 probe kit's a09) — so the label
    # names no one engine (review, 2026-10-20: it said nec2c on every OS).
    with_load((wire, "Edge2"), "NO impedance", "an all-zero parallel load "
              "(NEC-2 returns no impedance — NaN, exit 0, on nec2c and "
              "nec2++ alike)", kind="Parallel R-L-C")
    with_load((wire, "Edge2"), "NEGATIVE", "a negative R", r=-5.0)
    with_load((wire, "Edge2"), "NEGATIVE", "a negative C", c=-1e-12)
    with_load((wire, "Edge2"), "IGNORED", "a Fixed load with L set",
              kind="Fixed R + jX", r=10.0, l=1e-6)
    with_load((wire, "Edge2"), "IGNORED", "an R-L-C load with X set",
              l=1e-6, x=50.0)
    with_load((wire, "Edge2"), "changes nothing", "a Fixed 0 + j0 load",
              kind="Fixed R + jX")
    stray = doc.addObject("Part::Feature", "Stray")
    stray.Shape = Part.makeLine(FreeCAD.Vector(500, 0, 0), FreeCAD.Vector(500, 0, 900))
    # The user's names in the message, not the internal key tuple.
    stray.Label = "Stray Wire"
    with_load((stray, "Edge1"), "'Stray Wire' Edge1, which is not part of "
              "any PEC or Conductor", "an edge no material covers", l=1e-6)
    # (A load on a transmission-line END was refused here until 2026-10-21
    # — "not yet measured". It is allowed now and measured: section 11. The
    # retired check's mutation, "TL-end refusal removed", is the product's
    # behaviour today; its opposite — the refusal restored — fails every
    # line-end identity in section 11 by name.)

    # The paths that cannot model a load on a WIRE edge must refuse rather
    # than drop it. openEMS models loads across a gap since v1.15.0, but has
    # no bare-wire metal, so a load on a NEC-2 wire edge is refused there,
    # with the advice to split a two-solver analysis.
    obj = _load(doc, ana, (wire, "Edge2"), l=39e-6)
    oe = SO.makeSolverOpenEMS(doc, ana)
    _refuses("openEMS, a load on a NEC-2 WIRE edge (no bare-wire metal "
             "there)", lambda: OW.write_deck(ana, oe, os.path.join(wd, "oe")),
             "a WIRE of material", OW.OpenEMSModelError)
    pa = SO.makeSolverPalace(doc, ana)
    from emstudio.solvers.base import SolverError
    _refuses("Palace", lambda: PR.run(ana, pa, workdir=os.path.join(wd, "pa")),
             "only the NEC-2", SolverError)
    _refuses("the multi-port isolation / array builder, with a remedy that "
             "fits it", lambda: isolation.build_multiport_model(ana, sol,
                                                                WHIP_F0),
             "run this on a copy of the analysis without them",
             isolation.IsolationModelError)
    doc.removeObject(obj.Name)
    FreeCAD.closeDocument(doc.Name)


_UNDER_PYTEST = "pytest" in sys.modules
_UNDER_FREECAD = "FreeCAD" in sys.modules
if (__name__ == "__main__") or (_UNDER_FREECAD and not _UNDER_PYTEST):
    # freecadcmd exits 0 on uncaught exceptions — convert EVERY failure into
    # SystemExit, which does propagate a non-zero exit code.
    try:
        rc = main()
    except SystemExit:
        raise
    except BaseException as exc:
        import traceback
        traceback.print_exc()
        raise SystemExit("validation failed: {0}".format(exc))
    if rc != 0:
        raise SystemExit("lumped load validation failed")
    sys.exit(0)
