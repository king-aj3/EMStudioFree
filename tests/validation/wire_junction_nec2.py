# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: a wire END drawn onto the INTERIOR of another wire's
segment is NOT a junction to NEC-2 — and the run notes must say so.

WHY IT EXISTS. NEC-2 joins wires only where segment ENDS meet. EMStudio puts
a feed (and a lumped load) on the centre of a segment, so a wire drawn to
start "at the feed point" is a free end, silently. Measured with nec2c at
146 MHz on 2026-10-18: the shield wire's first segment shows I- = 0 in the
SEGMENTATION DATA table, a horizontal shield carried 3e-11 A, and a choke on
it changed Zin by nothing — while the same disconnected wire run down a mast
picks up current by COUPLING, so the model looks plausible and is wrong. That
trap reached a FreeCAD-forum user as advice and was corrected publicly.
``writer.wire_ends`` / ``junction_report`` find such ends in the BUILT wire
model and the NEC-2 runner puts one note per pair of edges in the results.

THE ANCHOR is nec2c's own SEGMENTATION DATA, read by THIS file: for each wire
the I- of its first segment and the I+ of its last are 0 for a free end, the
segment's own number for an end on the ground plane, anything else for a
junction. Every end the product classifies is compared with those columns.

1. **nec2c's junction rule, on decks written HERE** (no FreeCAD): an end in a
   segment's interior is free; on a segment boundary it is joined (a real
   T-junction); a far tip is free. The tolerance is pinned from both sides on
   nec2c itself — 0.9e-3 of a segment along one axis joins, 1.1e-3 does not;
   0.6e-3 along TWO axes (straight-line 0.85e-3, taxicab 1.2e-3) does not,
   so it is the taxicab distance; and the END'S OWN segment sets the scale (a
   short-segment wire's end 0.5e-3 of the mast's segment away stays free in
   nec2c although the mast's tolerance would reach it). The deck's six
   significant figures are what NEC-2 joins: an end 4e-4 m off a wire 100 m
   from the origin is ON it in the deck (seven figures would keep it off). A
   wire end standing on the ground plane is "ground". A top-hat wire drawn
   from a thick mast's RIM at its top is free, and noted as off the centre
   line. Two booms from one point on a mast's axis join each other and pass
   the mast by — each boom's I- points at the other and the mast segment
   keeps only its neighbours; at a segment boundary nec2c's MULTIPLE WIRE
   JUNCTIONS table holds the mast too.
2. **"Inside" is the drawing's overlap**, checked against hand arithmetic:
   the segment the end sits in and its distance from that segment's nearest
   end; an end within the two radii of the axis is inside, one exactly two
   radii off (touching, as a close-wound coil's turns do) or beyond is not; a
   collinear gap (end past the other wire's end) is not; an edge is never
   reported against itself; an object written twice is one point.
3. **The product end to end** (FreeCAD documents -> writer -> nec2c): the
   forum case (a shield drawn from a dipole's feed point) gets ONE note that
   names both edges by Label, gives the point in mm and the FEED fix, and
   nec2c on the PRODUCT's deck shows that end free and the shield carrying
   ~0 A — through ``runner.run`` too; the corrected recipe (the feed on its
   own short edge, the shield at one END of it) gets no note, and nec2c joins
   it and the shield carries current; a parasitic element (a free tip) gets
   no note; a T top hat over ground flips with the segmentation — odd count,
   its centre is mid-segment and the vertical is loose (note); even, the
   centre is a boundary and NEC-2 joins it (no note) — the note following
   nec2c both ways; a strap from a choke's centre names the LOAD; a strap on
   a ground-fed whip's BASE segment gets the FEED fix (the product's ground
   flag); straps on a non-feed and a non-load segment get the vertex fix and
   name neither; every note's distance in mm and deck wire / end / segment
   equal this file's own arithmetic on the GW cards; runner.run puts the
   junction note FIRST, before the load's.
4. **A note, not a geometry change**: every product deck here is byte for
   byte what the writer wrote before this feature (frozen in this file, all
   eight compared), the deck written with a report requested equals the one
   without, and the junction check reads every GW coordinate exactly as the
   card writes it.
5. **The multi-port tools** (added 2026-10-20): the Antenna Isolation Matrix
   (which the co-site dialog's "From NEC2 matrix..." button runs) and the Pro
   Array Designer write their OWN decks, and until then their results carried
   no junction note. Now, on two-port documents: the forum case beside a
   second dipole gets ONE note — word for word Run Solver's on THIS
   document, where both models segment alike — with the FEED fix (the
   port's wire counts as fed) and this file's own numbers on the drive deck,
   printed once in the summary as the first of the NOTE lines that end it —
   and nec2c on BOTH drive decks leaves the shield free carrying under 1e-6
   of the driven dipole's current; over ground, a strap from 40 mm up a whip gets the FEED fix (the
   base segment is the feed there) and comes FIRST, before the two snapped
   bases' notes; a strap from an UNFED reflector's centre gets the vertex
   fix, the feed unnamed; with port 2 un-Excited and a strap from its centre
   (added in the review round: the multi-port model gives that edge 11
   segments, Run Solver 10) the note is judged on the DRIVE decks — one
   note, the drive deck's own numbers, the FEED fix on port 2's edge,
   nec2c leaving the strap free there — while Run Solver's writer gives
   none and nec2c joins the strap in ITS deck; two clean dipoles get
   nothing; each note reaches the Report view exactly once per run (counted
   by wrapping FreeCAD.Console.PrintMessage); the Array Designer's warnings
   carry each note once, in order. Every drive deck (16) is byte for byte
   the pre-note product's, and the three array verify decks too but for
   their EX voltages, which come from the solve (FROZEN_MP, _ex_split). The
   co-site dialog's display of the notes is gated in gui_smoke
   (_cosite_dialog_shows_isolation_notes).

BOTH ENGINES (2026-10-20). ``find_backend("nec2")`` gives this gate nec2++
2.3.4 on Windows (EMStudio's one-click install), and there it stopped at its
first deck — measured on the Windows VM: "nec2c exit 1: ... GEOMETRY DATA
ERROR -- WIRE #1 (TAG ID #1) INTERSECTS WIRE #2" — because nec2++ refuses
ANY wire that ENDS on another wire's interior, a T on a segment boundary
included, which is exactly the geometry this gate is about. The engine is
now named by its own output banner (a probe run), and the product's naming
of the same binary (``base.nec2_engine``: its exe hash) is read beside it:
* a deck nec2++ refuses that way is CHECKED as a refusal: nec2++'s message
  must be the one the product's transcription of its rule predicts
  (``writer.nec2pp_card_intersections`` on the deck's GW cards) — the hand
  decks and the product's own alike;
* what reads nec2c's tables off such a deck (I- / I+, currents, the
  junction table) is SKIPPED there, each line saying why — the count
  pinned per engine (EXPECTED_SKIPPED);
* the product path on a model nec2++ cannot run — runner.run, the Isolation
  Matrix, the Array Designer — is checked per engine: for EMStudio's
  measured nec2++ build it is refused BEFORE any solver process (every
  SolverJob the call constructs counted — the Array Designer's own verify
  job included, which it imports at call time), naming the edges and
  ending in nec2++'s own message; for a nec2++ the product does NOT know
  as its measured build it is not pre-empted, nec2++ refuses the run
  itself, and the error carries the junction note (judged on the drive
  deck with this file's numbers). That second branch has run only with the
  measured binary under an unregistered hash, so it gates the PRODUCT's
  no-pre-emption path; a genuinely different nec2++ (a necpp build from
  source, which EMStudio's macOS hint offers) has never run this gate, and
  its refusal text is held to 2.3.4's — expect it red there, not green;
* the checks of the product's own arithmetic (inside or not, the notes, the
  decks) run on both engines unchanged; decks nec2++ runs (no wire ending
  on another) are read the same way on both — nec2++ joins as nec2c does;
* on nec2++ the deck comparisons cover only the decks it can run (4 of the
  16 drive decks, 1 of the 3 array verify decks), and an array verify
  deck's EX voltages are held to the frozen (nec2c) ones at 1e-3, not
  1e-4: nec2++ solves the model at a frequency 14.55 ppm away (VERIFY_TOL;
  measured 2.3e-4), and to its OWN solve exactly.
So the two engines run different checks, not just different counts: on the
same names (engine and numbers masked) 56 are shared; 37 of nec2c's have no
counterpart on nec2++ — 17 said as skips, the other 20 replaced by 26 of
nec2++'s own (its refusal with the predicted message; the product's refusal
before any process; the decks written). Measured on the 2026-10-20 logs,
build-logs/nec2-gates-on-nec2pp-2026-10-20/review/.
The run's size is pinned per engine: EXPECTED_EXECUTED, EXPECTED_SKIPPED and
EXPECTED_NEC_RUNS (in the free tree the three Array Designer checks are the
same sites, skipped). Measured green on both engines (nec2c 1.3.1 on Linux
under FreeCAD 0.21.2 and 1.1.4; nec2++ 2.3.4 on the Windows VM under FreeCAD
1.1.3), Pro and free-like trees. Mutation-tested (2026-10-20): 5 mutations
on Linux (the banner unread, the product's naming forced, a table check
quietly skipped, a part stopped, a run count off), 1 in a free-like tree
(PRO_ONLY off) and 5 on the VM (the product's nec2++ prediction never
consulted; the array verify tolerance at nec2c's 1e-4, which nec2++'s
measured 2.3e-4 then fails; the Isolation Matrix, and Run Solver, judging
the model for no engine — two PRODUCT mutations; a skip count off) — all
caught by named checks. The branch for a nec2++ EMStudio has NOT measured
was exercised on the VM, with the shipped build's hash unregistered:
green, the same counts (each refusal nec2++'s own, the notes with it).
REVIEW ROUND (same day, three reviewers), on the VM: the Array Designer's
own solver job was never counted (array_system imports SolverJob inside
drive_array, and the instrument patched its module attribute only "if
present" — it never is), and its refusal check skipped nec2++'s message.
A product mutation that sets up a job before the refusal stayed GREEN on
the pre-round tree; it now fails both Array Designer checks, as does one
that drops nec2++'s message from the refusal. I- / I+ read swapped fails 6
checks on nec2++. The unmeasured branch's checks, until then only seen
green, fail when the product's notes are dropped (the shipped build
unregistered, runner.with_junction_notes a no-op). Record
``build-logs/nec2-gates-on-nec2pp-2026-10-20/`` (``review/``).

MUTATION-TESTED (2026-10-18): 50 mutations — 41 in the product, 9 in this
file's own reference reading (columns swapped, decks at full precision, each
nec2c-only probe moved, a document renamed past its frozen deck) — all caught
by named checks, none by a crash, and each of the 68 checks failed by at
least one. Two rounds of misses made the gate what it is: the first pass
MISSED the offset measured from a segment's FIRST end (the off-centre probe
sat nearer that end; moved), and the review round's gate reviewer wrote seven
plausible product mutations the gate then MISSED (the forum case never
through the runner, the advice never tested where it must NOT appear, the
ground flag, the note's numbers, a rounding probe too coarse to tell six
figures from seven) — all seven are in the harness now (M29-M35), with the
review's engine fixes (M36-M41). The harness, the per-mutation rows and the
per-check coverage are in ``build-logs/wire-junction-2026-10-18/``
(mutate.py, mutation-rows.json, coverage.txt, gate-clean.log); run on a
scratch copy of the tree under an empty FREECAD_USER_HOME, so the copy — not
the dev symlink — was what imported. Not gated: the Report-view echo of the
notes (a FreeCAD.Console print) and the results dialog's display of them (the
run-notes path every note shares, gated in gui_smoke).

Part 5 MUTATION-TESTED (2026-10-20): 27 mutants — 9 in the Isolation Matrix,
3 in the Array Designer's warnings, 4 in the decks, 7 in the co-site dialog
(run through gui_smoke's co-site check), 4 in this file's own instruments.
25 caught by named checks, none by a crash, and each of part 5's 11 checks
failed by at least one. The two that pass are expected and recorded: the
dialog's head printing notes with no matrix in use is masked by the scalar
edit clearing them (both together are caught), and the deck compare made
blind lets a changed drive deck through — which is what that probe exists to
show. Record build-logs/nec2-isolation-junction-note-2026-10-20/.

REVIEW ROUND (2026-10-20, three reviewers). Six mutants they wrote passed
the checks above or hung, and all six were re-run here on the pre-review
tree with the same result: notes judged on Run Solver's model instead of
the drive decks; only port 1's wire counted as fed; every note echoed
twice; and in the dialog, notes at the TAIL of the Report tab, a clean
re-import keeping the old notes, and a refusal box that hung gui_smoke
offscreen. A seventh, written here (only Excited ports' wires counted as
fed, Run Solver's rule), passed too. Closed by the un-Excited document and
the echo count here (3 more checks: 55 sites) and by gui_smoke's co-site
check pinning the head and raising on any box. Then all 41 mutants were
re-run on the final tree (the 27 above, those 7, five in the dialog's edge
paths, two in this file's new instruments): 39 caught by named checks,
none by a crash, the same two expected passes. Record: that build-log's
review-round/.

Run:  freecadcmd tests/run_gate.py tests/validation/wire_junction_nec2.py
Pass: exit 0 and 'WIRE JUNCTION GATE PASSED' (with the engine and counts).
Under 1.1.x use ``tests/run_pro_freecad.sh`` (its header says how to run a
gate through run_gate.py there); on Windows ``python
tests/run_pro_freecad.py tests/run_gate.py tests/validation/wire_junction_nec2.py``.
"""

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
#: Every check that RAN (ok or FAIL) and every check SKIPPED with its reason,
#: by name, in order — counted against EXPECTED_* at the end, so a part that
#: stops early, or a check that quietly turns into a skip, cannot pass.
EXECUTED = []
SKIPPED = []

#: The engine under test, named by its OWN output banner (a probe run in
#: main()); and what the PRODUCT calls the same binary (base.nec2_engine:
#: "nec2c", "nec2++" for the nec2++ build EMStudio measured — which it
#: refuses intersecting wires for BEFORE the run — or base.NEC2PP_UNMEASURED
#: for any other nec2++, held to nec2c's rule and left to its own refusal).
ENGINE = None
PRODUCT_ENGINE = None

#: What one run of this gate does, per engine (the engine's banner): checks
#: EXECUTED (ok or FAIL), checks SKIPPED with a printed reason, and engine
#: processes started by THIS file's _Nec (the product's runs are not
#: counted). The figures are the PRO tree's; in the free tree the Array
#: Designer is absent and PRO_ONLY[engine] of the executed checks become
#: skips (the same check sites, said as skipped). On nec2++ every deck with
#: a wire ending on another's interior is refused by nec2++ itself, so the
#: checks that read nec2c's segmentation table off such a deck are SKIPPED
#: there (each says why) and a check that nec2++ refused it with the message
#: the product's nec2++ rule predicts runs instead. Measured 2026-10-20
#: (nec2c 1.3.1 on Linux, nec2++ 2.3.4 on the Windows VM; the free-tree
#: figures on both, with emstudio/system removed). Change only together
#: with a check or a run added or removed — the docs quote these numbers,
#: and capability_counts holds the doc to them.
EXPECTED_EXECUTED = {"nec2c": 93, "nec2++": 82}
EXPECTED_SKIPPED = {"nec2c": 0, "nec2++": 17}
EXPECTED_NEC_RUNS = {"nec2c": 23, "nec2++": 23}
PRO_ONLY = {"nec2c": 3, "nec2++": 3}

#: How far an array verify deck's EX voltages may sit from the frozen deck's
#: (nec2c's solve), relative to the largest: nec2c re-solves the same
#: numbers (measured: 0 difference); nec2++ solves the same model at a
#: frequency 14.55 ppm away — its whole solution is nec2c's at
#: f x 299.8e6 / 299,795,638 (measured to every printed figure on 25 decks,
#: 2026-10-20; lumped_load_nec2's docstring) — so its Z, and the voltages
#: V = Z * I built from it, move by the slope of Z over 15 ppm (measured on
#: the VM, 2026-10-20, the clean pair: 2.3e-4; on 673 decks both engines
#: ran, |Zc - Zpp| / |Zc| up to 1.8e-3 — fix nec2-duplicate-wire-refusal).
#: Held to the frozen numbers at 1e-3 on nec2++ — WIDER than nec2c's 1e-4,
#: stated as such in the docs (4.3 x the 2.3e-4 measured on the one pair
#: nec2++ can run; not tightened on one measurement) — and to its OWN
#: solve exactly (the .9g text check beside it, which is what says the deck
#: carries the voltages the solve produced).
VERIFY_TOL = {"nec2c": 1e-4, "nec2++": 1e-3}

#: A deck that sends nec2c into an endless loop exists (an end joined from
#: one side only — measured 2026-10-18, it grows by ~30 MB/s); no scenario
#: here is one, and a run that takes this long is a failure, not a wait.
NEC_TIMEOUT_S = 60

#: The frozen decks: what the writer wrote for this file's documents BEFORE
#: the junction report existed — captured 2026-10-18 by running the writer at
#: git HEAD of that day ("feat: NEC-2 lumped loads at a point on a wire") on
#: the same documents, under freecadcmd 0.21.2. The report must change none of
#: them by a byte.
FROZEN = {
    "forum": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,0,0,0,-1,0,0,0.001
GE 0
EX 0,1,6,0,1.,0.
FR 0,3,0,0,140.000000,5.000000
XQ
EN
""",
    "fixed": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,5,0,0,-0.5,0,0,-0.005,0.001
GW 2,1,0,0,-0.005,0,0,0.005,0.001
GW 3,5,0,0,0.005,0,0,0.5,0.001
GW 4,11,0,0,0.005,-1,0,0.005,0.001
GE 0
EX 0,2,1,0,1.,0.
FR 0,3,0,0,140.000000,5.000000
XQ
EN
""",
    "parasitic": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,0.3,0,-0.52,0.3,0,0.52,0.001
GE 0
EX 0,1,6,0,1.,0.
FR 0,3,0,0,140.000000,5.000000
XQ
EN
""",
    "tophat_40": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0,0,0,5,0.001
GW 2,3,-1,0,5,1,0,5,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,9.500000,0.250000
XQ
EN
""",
    "tophat_50": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,9,0,0,0,0,0,5,0.001
GW 2,4,-1,0,5,1,0,5,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,9.500000,0.250000
XQ
EN
""",
    "choke": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,10,0.3,0,-1,0.3,0,-0.05,0.001
GW 3,3,0.3,0,-0.05,0.3,0,0.05,0.001
GW 4,10,0.3,0,0.05,0.3,0,1,0.001
GW 5,4,0.3,0,0,0.6,0,0,0.001
GE 0
LD 1,3,2,2,2000,5e-06,2e-12
EX 0,1,6,0,1.,0.
FR 0,3,0,0,140.000000,5.000000
XQ
EN
""",
    "groundstrap": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,11,0,0,0,0,0,1,0.001
GW 2,4,0,0,0.04,0.3,0,0.04,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,140.000000,5.000000
XQ
EN
""",
    "offcentre": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,3,0,0,0.3,0.123457,0,0.3,0.001
GW 3,10,0.3,0,-1,0.3,0,-0.05,0.001
GW 4,3,0.3,0,-0.05,0.3,0,0.05,0.001
GW 5,10,0.3,0,0.05,0.3,0,1,0.001
GW 6,4,0.3,0,-0.04,0.6,0,-0.04,0.001
GE 0
LD 1,4,2,2,2000,5e-06,2e-12
EX 0,1,6,0,1.,0.
FR 0,3,0,0,140.000000,5.000000
XQ
EN
""",
}


#: The multi-port decks (part 5): what the Isolation Matrix and the Pro Array
#: Designer wrote for this file's multi-port documents BEFORE their junction
#: note existed — captured 2026-10-20 by running _mp_run (this file's own
#: document builder and deck reader) against the tree as it stood just before
#: the note, under freecadcmd 0.21.2 and nec2c 1.3.1 (record
#: build-logs/nec2-isolation-junction-note-2026-10-20/). The note must change
#: none of them by a byte; the array verify decks' EX voltages come from the
#: solve and are compared as numbers (see _ex_split).
FROZEN_MP = {
    "mp_forum/drive_1.nec": """\
CM EMStudio isolation drive deck (port 1)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,0,0,0,-1,0,0,0.001
GW 3,11,1,0,-0.5,1,0,0.5,0.001
GE 0
EX 0,1,6,0,1.,0.
FR 0,1,0,0,150,0.
XQ
EN
""",
    "mp_forum/drive_2.nec": """\
CM EMStudio isolation drive deck (port 2)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,0,0,0,-1,0,0,0.001
GW 3,11,1,0,-0.5,1,0,0.5,0.001
GE 0
EX 0,3,6,0,1.,0.
FR 0,1,0,0,150,0.
XQ
EN
""",
    "mp_forum/array/array_verify.nec": """\
CM EMStudio array multi-EX verify deck
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,10,0,0,0,-1,0,0,0.001
GW 3,11,1,0,-0.5,1,0,0.5,0.001
GE 0
EX 0,1,6,0,61.6429777,-19.927669
EX 0,3,6,0,61.6429777,-19.927669
FR 0,1,0,0,145,0.
XQ
EN
""",
    "mp_forum/array/drive_1.nec": """\
CM EMStudio isolation drive deck (port 1)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,10,0,0,0,-1,0,0,0.001
GW 3,11,1,0,-0.5,1,0,0.5,0.001
GE 0
EX 0,1,6,0,1.,0.
FR 0,1,0,0,145,0.
XQ
EN
""",
    "mp_forum/array/drive_2.nec": """\
CM EMStudio isolation drive deck (port 2)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,10,0,0,0,-1,0,0,0.001
GW 3,11,1,0,-0.5,1,0,0.5,0.001
GE 0
EX 0,3,6,0,1.,0.
FR 0,1,0,0,145,0.
XQ
EN
""",
    "mp_ground/drive_1.nec": """\
CM EMStudio isolation drive deck (port 1)
CE
GW 1,7,0,0,0,0,0,1,0.001
GW 2,7,2,0,0,2,0,1,0.001
GW 3,3,0,0,0.04,0.3,0,0.04,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,1,0,0,80,0.
XQ
EN
""",
    "mp_ground/drive_2.nec": """\
CM EMStudio isolation drive deck (port 2)
CE
GW 1,7,0,0,0,0,0,1,0.001
GW 2,7,2,0,0,2,0,1,0.001
GW 3,3,0,0,0.04,0.3,0,0.04,0.001
GE 1
GN 1
EX 0,2,1,0,1.,0.
FR 0,1,0,0,80,0.
XQ
EN
""",
    "mp_ground/array/array_verify.nec": """\
CM EMStudio array multi-EX verify deck
CE
GW 1,7,0,0,0,0,0,1,0.001
GW 2,7,2,0,0,2,0,1,0.001
GW 3,3,0,0,0.04,0.3,0,0.04,0.001
GE 1
GN 1
EX 0,1,1,0,33.5782947,5.15603541
EX 0,2,1,0,32.5277486,7.94169721
FR 0,1,0,0,75,0.
XQ
EN
""",
    "mp_ground/array/drive_1.nec": """\
CM EMStudio isolation drive deck (port 1)
CE
GW 1,7,0,0,0,0,0,1,0.001
GW 2,7,2,0,0,2,0,1,0.001
GW 3,3,0,0,0.04,0.3,0,0.04,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,1,0,0,75,0.
XQ
EN
""",
    "mp_ground/array/drive_2.nec": """\
CM EMStudio isolation drive deck (port 2)
CE
GW 1,7,0,0,0,0,0,1,0.001
GW 2,7,2,0,0,2,0,1,0.001
GW 3,3,0,0,0.04,0.3,0,0.04,0.001
GE 1
GN 1
EX 0,2,1,0,1.,0.
FR 0,1,0,0,75,0.
XQ
EN
""",
    "mp_parasite/drive_1.nec": """\
CM EMStudio isolation drive deck (port 1)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,1,0,-0.5,1,0,0.5,0.001
GW 3,11,0,0.3,-0.52,0,0.3,0.52,0.001
GW 4,4,0,0.3,0,0,0.6,0,0.001
GE 0
EX 0,1,6,0,1.,0.
FR 0,1,0,0,150,0.
XQ
EN
""",
    "mp_parasite/drive_2.nec": """\
CM EMStudio isolation drive deck (port 2)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,1,0,-0.5,1,0,0.5,0.001
GW 3,11,0,0.3,-0.52,0,0.3,0.52,0.001
GW 4,4,0,0.3,0,0,0.6,0,0.001
GE 0
EX 0,2,6,0,1.,0.
FR 0,1,0,0,150,0.
XQ
EN
""",
    # mp_unexc added in the review round (2026-10-20), captured the same way
    # from the same pre-note tree (record: review-round/frozen_capture_prefix
    # .json, whose 17 earlier decks equal the ones above byte for byte).
    "mp_unexc/drive_1.nec": """\
CM EMStudio isolation drive deck (port 1)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,1,0,-0.5,1,0,0.5,0.001
GW 3,3,1,0,0,1,0.3,0,0.001
GE 0
EX 0,1,6,0,1.,0.
FR 0,1,0,0,140,0.
XQ
EN
""",
    "mp_unexc/drive_2.nec": """\
CM EMStudio isolation drive deck (port 2)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,1,0,-0.5,1,0,0.5,0.001
GW 3,3,1,0,0,1,0.3,0,0.001
GE 0
EX 0,2,6,0,1.,0.
FR 0,1,0,0,140,0.
XQ
EN
""",
    "mp_clean/drive_1.nec": """\
CM EMStudio isolation drive deck (port 1)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,1,0,-0.5,1,0,0.5,0.001
GE 0
EX 0,1,6,0,1.,0.
FR 0,1,0,0,150,0.
XQ
EN
""",
    "mp_clean/drive_2.nec": """\
CM EMStudio isolation drive deck (port 2)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,1,0,-0.5,1,0,0.5,0.001
GE 0
EX 0,2,6,0,1.,0.
FR 0,1,0,0,150,0.
XQ
EN
""",
    "mp_clean/array/array_verify.nec": """\
CM EMStudio array multi-EX verify deck
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,1,0,-0.5,1,0,0.5,0.001
GE 0
EX 0,1,6,0,61.6429777,-19.927669
EX 0,2,6,0,61.6429777,-19.927669
FR 0,1,0,0,145,0.
XQ
EN
""",
    "mp_clean/array/drive_1.nec": """\
CM EMStudio isolation drive deck (port 1)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,1,0,-0.5,1,0,0.5,0.001
GE 0
EX 0,1,6,0,1.,0.
FR 0,1,0,0,145,0.
XQ
EN
""",
    "mp_clean/array/drive_2.nec": """\
CM EMStudio isolation drive deck (port 2)
CE
GW 1,11,0,0,-0.5,0,0,0.5,0.001
GW 2,11,1,0,-0.5,1,0,0.5,0.001
GE 0
EX 0,2,6,0,1.,0.
FR 0,1,0,0,145,0.
XQ
EN
""",
}


def check(name, ok, detail=""):
    # Printed FIRST, then counted: smoke's line-format check lifts this
    # function into a namespace of its own, and a line printed before an
    # error there still counts as read.
    print("  {0}  {1}{2}".format("ok  " if ok else "FAIL", name,
                                 " — " + detail if detail else ""))
    EXECUTED.append(name)
    if not ok:
        FAILURES.append(name)


def skip(name, why):
    """A check NOT run here, said so with its reason — never silently. The
    line is not a check line (run_battery counts "ok" / "FAIL"); the count of
    these is pinned per engine (EXPECTED_SKIPPED), so a check that starts
    skipping where it ran before fails the gate."""
    print("  skip  {0} — {1}".format(name, why))
    SKIPPED.append(name)


def _verdict():
    if FAILURES:
        print("WIRE JUNCTION GATE FAILED: {0}".format(FAILURES))
        return 1
    print("WIRE JUNCTION GATE PASSED ({0} checks, {1} skipped with their "
          "reasons, engine {2})".format(len(EXECUTED), len(SKIPPED), ENGINE))
    return 0


# ---------------------------------------------------------------------------
# the NEC-2 engine (nec2c or nec2++), run and read by THIS file
# ---------------------------------------------------------------------------
#: The engine's name as its own output banner prints it (nec2c 1.3.1,
#: nec2++ 2.3.4, both measured): read from the OUTPUT, not taken from the
#: product's naming of the binary.
_BANNER = re.compile(r"NUMERICAL ELECTROMAGNETICS CODE \((nec2c|nec2\+\+)\)")

#: nec2++'s refusal of intersecting wires: exit 1, "NEC++ Runtime Error:"
#: then e.g. "GEOMETRY DATA ERROR -- WIRE #1 (TAG ID #1) INTERSECTS WIRE #2
#: (TAG ID #2)" on stderr (and in the .out file) — measured on the VM.
_PP_REFUSAL = re.compile(r"NEC\+\+ Runtime Error:\s*(GEOMETRY DATA ERROR\b"
                         r"[^\n]*?INTERSECTS WIRE #\d+ \(TAG ID #\d+\))")

#: Why a check that reads nec2c's tables is not run on a deck nec2++
#: refused (nec2++ prints no segmentation or current table for it).
NO_TABLE = ("nec2++ refuses this deck (its own INTERSECTS check, above), so "
            "it prints no {0} — nec2c's join is what this checks, where "
            "nec2c is the engine (Linux; macOS when nec2c is the one found)")


class _Nec:
    def __init__(self, exe, workdir):
        self.exe = exe
        self.wd = workdir
        self.n = 0

    def run(self, lines, ok_codes=(0,)):
        """Run a deck (list of card strings); return the output text."""
        txt, refusal = self.run2(lines, ok_codes)
        if refusal:
            raise RuntimeError("{0} refused the deck: {1}".format(
                ENGINE, refusal))
        return txt

    def run2(self, lines, ok_codes=(0,)):
        """(output text, None) — or (None, nec2++'s message) when nec2++
        refused the deck for intersecting wires, which it does where nec2c
        runs it (any wire ending on another's interior, a T on a segment
        boundary included). Any other failure raises, as before."""
        self.n += 1
        name = "j{0:03d}".format(self.n)
        with open(os.path.join(self.wd, name + ".nec"), "w") as fh:
            fh.write("\n".join(lines) + "\n")
        # basenames + cwd: nec2c aborts on a long input path (base.nec2_argv)
        p = subprocess.run([self.exe, "-i" + name + ".nec", "-o" + name + ".out"],
                           cwd=self.wd, capture_output=True, text=True,
                           timeout=NEC_TIMEOUT_S)
        if p.returncode not in ok_codes:
            m = _PP_REFUSAL.search((p.stderr or "") + (p.stdout or ""))
            if ENGINE == "nec2++" and p.returncode == 1 and m:
                return None, " ".join(m.group(1).split())
            raise RuntimeError("{0} exit {1}: {2}".format(
                ENGINE or "the NEC-2 engine", p.returncode,
                (p.stderr or p.stdout)[-300:]))
        with open(os.path.join(self.wd, name + ".out")) as fh:
            txt = fh.read()
        m = _BANNER.search(txt)
        if ENGINE is not None and (m.group(1) if m else None) != ENGINE:
            raise RuntimeError("run {0} printed engine {1!r}, not {2!r}".format(
                self.n, m.group(1) if m else None, ENGINE))
        return txt, None


def pp_predict(deck_lines):
    """The message nec2++ would stop on for a deck's GW cards, by the
    PRODUCT's transcription of its rule (writer.nec2pp_card_intersections;
    "" = none) — read off the card TEXT, as nec2++ reads it."""
    from emstudio.solvers.nec2 import writer as W

    cards, tags = [], []
    for line in deck_lines:
        if line.startswith("GW "):
            f = [x for x in re.split(r"[ ,]+", line[2:].strip()) if x]
            v = [float(x) for x in f[2:9]]
            tags.append(int(f[0]))
            cards.append((tuple(v[0:3]), tuple(v[3:6]), v[6], int(f[1])))
    found = W.nec2pp_card_intersections(cards, tags)
    return found[0]["nec2pp"] if found else ""


def pp_refused(label, deck_lines, refusal):
    """One check, nec2++ only: it refused ``deck_lines`` for intersecting
    wires — where nec2c runs the deck — and with the very message the
    product's transcription of its rule gives, so EMStudio's refusal before
    the run (for the measured build) is right on this deck too."""
    want = pp_predict(deck_lines)
    check("{0}: nec2++ refuses the deck — '{1}' — the message the product's "
          "nec2++ rule predicts".format(label, refusal),
          bool(want) and refusal == want, "predicted {0!r}".format(want))


def seg_table(txt):
    """{segment number: (I-, I+, tag)} from nec2c's SEGMENTATION DATA.

    Columns (nec2c 1.3.1): SEG, X, Y, Z, LENGTH, ALPHA, BETA, RADIUS, I-, I,
    I+, TAG — 12 numbers; the row's own number is printed twice (SEG and I),
    which this reader requires, so a shifted column cannot pass as data."""
    lines = txt.splitlines()
    k = next(i for i, l in enumerate(lines) if "SEGMENTATION DATA" in l)
    out = {}
    for l in lines[k + 1:]:
        t = l.split()
        if len(t) == 12 and t[0].isdigit():
            if int(t[0]) != int(t[9]):
                raise RuntimeError("SEGMENTATION DATA row misread: " + l)
            out[int(t[0])] = (int(t[8]), int(t[10]), int(t[11]))
        elif out and not l.strip():
            break
    return out


def nec_end_states(txt):
    """{(tag, end): 'free' | 'ground' | 'joined'} — the I- of each wire's FIRST
    segment (end 1) and the I+ of its LAST (end 2), as nec2c printed them."""
    tab = seg_table(txt)
    by_tag = {}
    for s, (_im, _ip, tag) in sorted(tab.items()):
        by_tag.setdefault(tag, []).append(s)
    out = {}
    for tag, segs in by_tag.items():
        for end, s, col in ((1, segs[0], 0), (2, segs[-1], 1)):
            v = tab[s][col]
            out[(tag, end)] = ("free" if v == 0 else
                               "ground" if v == s else "joined")
    return out


def junction_sets(txt):
    """[set of |segment numbers|] — nec2c's MULTIPLE WIRE JUNCTIONS table
    (printed only for junctions of three or more segment ends)."""
    lines = txt.splitlines()
    try:
        k = next(i for i, l in enumerate(lines) if "MULTIPLE WIRE JUNCTIONS" in l)
    except StopIteration:
        return []
    out = []
    for l in lines[k + 2:]:
        t = l.split()
        if not t or not all(re.fullmatch(r"-?\d+", x) for x in t):
            break
        out.append({abs(int(x)) for x in t[1:]})
    return out


def currents_by_tag(txt):
    """{tag: max |I| in A} from the first CURRENTS AND LOCATION table."""
    lines = txt.splitlines()
    k = next(i for i, l in enumerate(lines) if "CURRENTS AND LOCATION" in l)
    out, seen = {}, False
    for l in lines[k + 1:]:
        t = l.split()
        if len(t) >= 10 and t[0].isdigit() and t[1].isdigit():
            seen = True
            mag = math.hypot(float(t[6]), float(t[7]))
            out[int(t[1])] = max(out.get(int(t[1]), 0.0), mag)
        elif seen and not l.strip():
            break
    return out


def gw_wires(deck_lines):
    """[(tag, nseg, p1, p2, radius)] — this file's own reading of GW cards."""
    out = []
    for line in deck_lines:
        if line.startswith("GW "):
            v = [float(x) for x in line[3:].split(",")]
            out.append((int(v[0]), int(v[1]), tuple(v[2:5]), tuple(v[5:8]), v[8]))
    return out


def tag_ending_at(deck_lines, pt, tol=1e-9):
    """[(tag, end)] whose GW end point is ``pt`` (m), by this file's reading."""
    out = []
    for tag, _n, p1, p2, _r in gw_wires(deck_lines):
        for end, p in ((1, p1), (2, p2)):
            if math.dist(p, pt) <= tol:
                out.append((tag, end))
    return out


def global_seg(deck_lines, tag, local):
    """nec2c's absolute segment number of ``tag``'s ``local``-th segment."""
    n0 = 0
    for t, n, _p1, _p2, _r in gw_wires(deck_lines):
        if t == tag:
            return n0 + local
        n0 += n
    raise KeyError(tag)


# ---------------------------------------------------------------------------
# hand decks (part 1) — wire lists AND their GW cards written here
# ---------------------------------------------------------------------------
def _w(p1, p2, n, r=0.001):
    return {"p1": p1, "p2": p2, "nseg": n, "radius": r, "key": ("Hand", "Edge1")}


def _hand_deck(wires, ground=False, ex=(1, 1)):
    # .6g: the precision EMStudio's writer gives a GW card, so nec2c reads
    # what the product judges (the rounding case below depends on it).
    lines = ["CM wire-junction gate hand deck", "CE"]
    for i, w in enumerate(wires):
        lines.append("GW {0:d},{1:d},{2},{3:.6g}".format(
            i + 1, w["nseg"], ",".join("{0:.6g}".format(v)
                                       for v in w["p1"] + w["p2"]),
            w["radius"]))
    lines += ["GE 1", "GN 1"] if ground else ["GE 0"]
    lines += ["EX 0,{0:d},{1:d},0,1.,0.".format(*ex),
              "FR 0,1,0,0,146.,0.", "XQ", "EN"]
    return lines


def _states_agree(nec, label, wires, ground=False, ok_codes=(0,)):
    """One check: the product's state of EVERY end equals the engine's (on a
    deck nec2++ refuses for intersecting wires, the check is instead that it
    refused it with the message the product's nec2++ rule predicts, and the
    text returned is None — callers skip what reads its tables). Returns the
    product's ends for the caller's own checks."""
    from emstudio.solvers.nec2 import writer as W

    deck = _hand_deck(wires, ground)
    txt, refusal = nec.run2(deck, ok_codes=ok_codes)
    ends = W.wire_ends(wires, ground)
    if refusal:
        pp_refused(label, deck, refusal)
        return ends, None
    ref = nec_end_states(txt)
    got = {(e["wire"] + 1, e["end"]): e["state"] for e in ends}
    check("{0}: the product's state of all {1} wire ends equals {2}'s "
          "I- / I+ columns".format(label, len(ref), ENGINE),
          len(ref) == 2 * len(wires) and got == ref,
          "{0} {1}; product {2}".format(ENGINE, sorted(ref.items()),
                                        sorted(got.items())))
    return ends, txt


def table_check(txt, name, ok_fn, detail_fn=None, what="segmentation table"):
    """``check(name, ok_fn(txt))`` — or, when ``txt`` is None (nec2++ refused
    the deck), the same check SKIPPED with the reason. ``ok_fn`` and
    ``detail_fn`` take the engine's output text."""
    if txt is None:
        skip(name, NO_TABLE.format(what))
        return
    check(name, ok_fn(txt), detail_fn(txt) if detail_fn else "")


def _inside(ends, wire, end):
    """[(wire tag it is inside, segment, off in mm)] for one end."""
    for e in ends:
        if (e["wire"] + 1, e["end"]) == (wire, end):
            return [(h["wire"] + 1, h["seg"], h["off_m"] * 1e3)
                    for h in e["inside"]]
    return None


def _rule(nec):
    print("-- 1. the engine's junction rule, on decks written here")
    mast = lambda: _w((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10)   # 0.1 m segments

    # On nec2++ every deck below with a wire ENDING on another's interior —
    # (a)-(c), (e)-(g), (i), a T on a segment boundary included — is refused
    # by nec2++ itself ("... INTERSECTS WIRE ..."): _states_agree then checks
    # that refusal against the product's nec2++ rule, and the follow-ups that
    # read nec2c's tables off the deck are SKIPPED with that reason. The
    # follow-ups that judge only the PRODUCT's arithmetic (what it calls
    # inside, the notes) run on both engines.

    # (a) the forum case, abstracted: an 11-segment dipole fed on segment 6
    # and a wire drawn from its centre point. 0.0 m is the MIDDLE of segment 6
    # (-0.04545 .. +0.04545), so the end is 45.45 mm from either end of it.
    dip = [_w((0.0, 0.0, -0.5), (0.0, 0.0, 0.5), 11),
           _w((0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), 5)]
    ends, _ = _states_agree(nec, "a wire from the dipole's feed point", dip)
    ins = _inside(ends, 2, 1)
    check("  ...the product says that end is INSIDE dipole segment 6, 45.45 "
          "mm from that segment's nearest end",
          ins is not None and len(ins) == 1 and ins[0][:2] == (1, 6)
          and abs(ins[0][2] - 1000.0 / 22.0) < 1e-6, repr(ins))

    # (b) interior, off-centre: 0.57 m on a 0.1 m-segment mast is in segment
    # 6 (0.5 .. 0.6), 70 mm above its lower end and 30 mm below its upper —
    # the NEAREST end is the segment's second, so measuring from its first
    # cannot pass (a 0.53 m probe did, mutation M15).
    ends, _ = _states_agree(nec, "an end at 0.57 m on a mast (segment "
                            "interior)", [mast(), _w((0.0, 0.0, 0.57),
                                                     (-1.0, 0.0, 0.57), 5)])
    ins = _inside(ends, 2, 1)
    check("  ...inside mast segment 6, 30 mm from its NEAREST end (not 70)",
          ins is not None and len(ins) == 1 and ins[0][:2] == (1, 6)
          and abs(ins[0][2] - 30.0) < 1e-6, repr(ins))

    # (c) a segment boundary: 0.5 m IS a segment end -> a real T junction
    # (nec2c joins it; nec2++ refuses it — it refuses ANY wire ending on
    # another's interior, a boundary included).
    ends, _ = _states_agree(nec, "an end at 0.5 m (a segment boundary)",
                            [mast(), _w((0.0, 0.0, 0.5), (-1.0, 0.0, 0.5), 5)])
    check("  ...the product reports nothing inside (a segment boundary)",
          _inside(ends, 2, 1) == [], repr(_inside(ends, 2, 1)))

    # (d) a free tip: a parasitic element 0.3 m away touches nothing.
    ends, _ = _states_agree(nec, "a parasitic element (free tips)",
                            [mast(), _w((0.3, 0.0, 0.1), (0.3, 0.0, 0.9), 7)])
    check("  ...no end of either wire is reported inside the other",
          len(ends) == 4 and all(not e["inside"] for e in ends))

    # (e) the tolerance, from both sides, with EQUAL segment lengths so the
    # test is symmetric (a one-sided join hangs nec2c — measured): 1e-3 x
    # 0.1 m = 1e-4 m.
    for dz, want in ((0.9e-4, "joined"), (1.1e-4, "free")):
        ends, txt = _states_agree(
            nec, "an end {0:.2g} m along the mast's axis from a boundary"
            .format(dz), [mast(), _w((0.0, 0.0, 0.5 + dz),
                                     (-1.0, 0.0, 0.5 + dz), 10)])
        table_check(txt, "  ...nec2c says {0}, {1} the 1e-4 m tolerance"
                    .format(want, "inside" if want == "joined"
                            else "outside"),
                    lambda t: nec_end_states(t)[(2, 1)] == want,
                    lambda t: "{0:.2g} m".format(dz))
    # Two axes at 0.6e-4 each: straight-line 0.85e-4 (inside), taxicab
    # 1.2e-4 (outside). nec2c leaves it free: the TAXICAB distance.
    ends, txt = _states_agree(
        nec, "an end 0.6e-4 m off along two axes",
        [mast(), _w((0.6e-4, 0.0, 0.5 + 0.6e-4), (-1.0, 0.0, 0.5 + 0.6e-4), 10)])
    table_check(txt, "  ...nec2c leaves it free (taxicab 1.2e-4 > 1e-4 "
                "although the straight-line 0.85e-4 is inside)",
                lambda t: nec_end_states(t)[(2, 1)] == "free")
    check("  ...and the product reports it inside segment 6",
          [i[:2] for i in _inside(ends, 2, 1)] == [(1, 6)],
          repr(_inside(ends, 2, 1)))

    # (f) the END'S OWN segment sets the scale: a wire of 0.02 m segments
    # (tolerance 2e-5) ends 5e-5 above the mast's boundary at 0.5 (tolerance
    # 1e-4 for the mast's segments). nec2c leaves the end FREE — and then
    # stops with "SEGMENT CONNECTION ERROR" (exit 255, measured), because the
    # mast's side DID see it; the table is printed before that and is what is
    # read. Exit 0 is accepted too: the claim is the table's, not the code's.
    ends, txt = _states_agree(
        nec, "a short-segment wire ending 5e-5 m from a long segment's end",
        [mast(), _w((0.0, 0.0, 0.50005), (-1.0, 0.0, 0.50005), 50)],
        ok_codes=(0, 255))
    table_check(txt, "  ...free by nec2c's own table (its own 2e-5 "
                "tolerance, not the mast's 1e-4)",
                lambda t: nec_end_states(t)[(2, 1)] == "free")

    # (g) the DECK's six figures: 100 m from the origin a card holds 1e-3 m
    # (100.000), so an end drawn 4e-4 m off the axis is written ON it —
    # joined, whatever the unrounded geometry says (taxicab 4e-4 > the 1e-5
    # tolerance of a 0.01 m segment). Seven figures would keep the 4e-4; a
    # 4e-5 probe rounded away at seven too and could not tell (review).
    far = [_w((100.0, 0.0, 0.0), (100.0, 0.0, 1.0), 100),
           _w((100.0004, 0.0, 0.5), (101.0, 0.0, 0.5), 100)]
    ends, txt = _states_agree(nec, "an end 4e-4 m off a wire 100 m from the "
                              "origin (the deck rounds it on)", far)
    table_check(txt, "  ...joined, as written to the deck",
                lambda t: nec_end_states(t)[(2, 1)] == "joined")

    # (h) ground: a whip's base on a perfect ground plane is the engine's
    # 'ground' (nec2++ runs this one: no wire ends on another).
    ends, txt = _states_agree(nec, "a whip standing on perfect ground",
                              [_w((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 9)],
                              ground=True)
    table_check(txt, "  ...its base is 'ground' (I- = its own segment "
                "number)", lambda t: nec_end_states(t)[(1, 1)] == "ground")

    from emstudio.solvers.nec2 import writer as W

    # (h2) a top-hat wire drawn from a thick mast's RIM at its top: beside the
    # mast's END, 0.1 m off its axis — inside the drawn conductor (r 0.1 m),
    # and free to nec2c. A span that excluded its own ends hid this, and so
    # did the vertex advice (the top is a vertex already) — review.
    rim = [_w((0.0, 0.0, 0.0), (0.0, 0.0, 30.0), 9, r=0.1),
           _w((0.1, 0.0, 30.0), (20.0, 0.0, 30.0), 5)]
    rim[0]["key"], rim[1]["key"] = ("Mast", "Edge1"), ("Hat", "Edge1")
    ends, txt = _states_agree(nec, "a top-hat wire drawn from a 0.1 m mast's "
                              "rim at its top", rim)
    table_check(txt, "  ...the engine leaves the hat's end free",
                lambda t: nec_end_states(t)[(2, 1)] == "free")
    notes = W.junction_notes(W.junction_report(rim))
    m = re.search(r"([0-9.e+]+) mm off its centre line", notes[0]) \
        if len(notes) == 1 else None
    check("  ...ONE note says it is 100 mm off 'Mast' Edge1's centre line "
          "and to draw it ON the centre line",
          m is not None and abs(float(m.group(1)) - 100.0) < 0.5
          and "draw the end ON 'Mast' Edge1's centre line" in notes[0],
          repr(notes)[:300])

    # (i) two booms drawn from ONE point on the mast's axis join each other
    # and pass the mast by; at a segment boundary the mast joins in.

    for z, interior in ((0.55, True), (0.5, False)):
        booms = [mast(), _w((0.0, 0.0, z), (1.0, 0.0, z), 5),
                 _w((0.0, 0.0, z), (-1.0, 0.0, z), 5)]
        for i, w in enumerate(booms):
            w["key"] = (("Mast", "Edge1"), ("Boom", "Edge1"),
                        ("Boom", "Edge2"))[i]
        ends, txt = _states_agree(nec, "two booms from z = {0} m on the mast"
                                  .format(z), booms)
        lines = _hand_deck(booms)
        b2, b3 = global_seg(lines, 2, 1), global_seg(lines, 3, 1)
        if interior:
            # nec2c prints its junction TABLE only for three or more ends, so
            # an empty one proves nothing; its I- columns do: each boom's
            # first segment points at the OTHER's (a negative number), and
            # the mast segment they sit on keeps only its own neighbours.
            table_check(
                txt, "  ...nec2c joins the boom ends to EACH OTHER and mast "
                "segment 6 keeps only its neighbours 5 and 7",
                lambda t: (seg_table(t)[b2][0] == -b3
                           and seg_table(t)[b3][0] == -b2
                           and seg_table(t)[6][:2] == (5, 7)),
                lambda t: "boom I- {0} / {1}, mast 6 {2}".format(
                    seg_table(t)[b2][0], seg_table(t)[b3][0],
                    seg_table(t)[6][:2]))
            check("  ...and the product reports both boom ends inside mast "
                  "segment 6",
                  [i[:2] for i in _inside(ends, 2, 1)] == [(1, 6)]
                  and [i[:2] for i in _inside(ends, 3, 1)] == [(1, 6)],
                  repr([_inside(ends, 2, 1), _inside(ends, 3, 1)]))
            notes = W.junction_notes(W.junction_report(booms))
            check("  ...two notes, each saying the booms are joined to each "
                  "other but not to the mast", len(notes) == 2 and all(
                      "The wires that END at that point are joined to each "
                      "other, but not to 'Mast' Edge1" in n for n in notes),
                  repr(notes)[:240])
        else:
            table_check(
                txt, "  ...at the boundary nec2c's junction table holds mast "
                "segments 5 and 6 with both booms",
                lambda t: {5, 6, 11, 16} in junction_sets(t),
                lambda t: repr(junction_sets(t)), what="junction table")
            check("  ...and the product reports nothing inside",
                  all(not e["inside"] for e in ends),
                  repr([e["inside"] for e in ends])[:200])


def _geometry():
    from emstudio.solvers.nec2 import writer as W

    print("-- 2. 'inside' is the drawing's overlap (hand arithmetic)")
    # radii 1 mm + 1 mm: an end 1.5 mm off the axis overlaps the conductor
    # (inside); 2.5 mm off does not.
    for off, want in ((1.5e-3, True), (2.5e-3, False)):
        ends = W.wire_ends([_w((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10),
                            _w((off, 0.0, 0.53), (1.0, 0.0, 0.53), 5)])
        got = bool(_inside(ends, 2, 1))
        check("an end {0:g} mm off a wire's axis (radii 1 + 1 mm) is {1}"
              "inside it".format(off * 1e3, "" if want else "NOT "),
              got == want, repr(_inside(ends, 2, 1)))
    # A collinear GAP: an end 0.5 mm beyond another wire's end, on its axis,
    # is within the radii but past the wire — the end caps do not touch.
    ends = W.wire_ends([_w((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10),
                        _w((0.0, 0.0, 1.0005), (0.0, 0.0, 2.0), 10)])
    check("a collinear gap of 0.5 mm (radii 1 mm) is not 'inside'",
          len(ends) == 4 and all(not e["inside"] for e in ends))
    # TOUCHING is not overlapping: an end exactly two radii off the axis (a
    # close-wound coil's turns, pitch = 2 r) is not inside — insulated wires
    # touch (review: "<=" put 386 notes on such a coil).
    ends = W.wire_ends([_w((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10),
                        _w((2e-3, 0.0, 0.53), (1.0, 0.0, 0.53), 5)])
    check("an end exactly 2 mm off a wire's axis (radii 1 + 1 mm: touching) is "
          "NOT inside it", len(ends) == 4 and _inside(ends, 2, 1) == [],
          repr(_inside(ends, 2, 1)))
    # A short wire lying along the inside of a longer one: BOTH its ends are
    # inside the same wire — one note for the pair, the second point counted.
    pair = [_w((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10),
            _w((0.0, 0.0, 0.33), (0.0, 0.0, 0.47), 3)]
    pair[0]["key"], pair[1]["key"] = ("Long", "Edge1"), ("Short", "Edge1")
    rep = W.junction_report(pair)
    notes = W.junction_notes(rep)
    check("two points between one pair of edges: two records, ONE note that "
          "counts the second", len(rep) == 2 and len(notes) == 1
          and "(1 more such point between these two.)" in notes[0],
          repr(notes)[:200])
    # ...but the same pair as chords of ONE edge (a curve running into
    # itself) is not reported: "'X' is NOT connected to 'X'" helps nobody.
    for w in pair:
        w["key"] = ("Coil", "Edge1")
    check("an edge is never reported against itself (its own chords)",
          len(W.wire_ends(pair)[2]["inside"]) == 1
          and W.junction_report(pair) == [],
          repr(W.junction_report(pair))[:200])
    # An object referenced by two materials is written TWICE; the shield end
    # inside both copies is one point, not "1 more such point".
    dup = [_w((0.0, 0.0, -0.5), (0.0, 0.0, 0.5), 11),
           _w((0.0, 0.0, -0.5), (0.0, 0.0, 0.5), 11),
           _w((0.0, 0.0, 0.0), (-1.0, 0.0, 0.0), 5)]
    dup[0]["key"] = dup[1]["key"] = ("Dipole", "Edge1")
    dup[2]["key"] = ("Shield", "Edge1")
    rep = W.junction_report(dup)
    notes = W.junction_notes(rep)
    check("a wire written twice (one object, two materials): two records, ONE "
          "note, and no 'more such point'", len(rep) == 2 and len(notes) == 1
          and "more such point" not in notes[0], repr(notes)[:200])


# ---------------------------------------------------------------------------
# documents (part 3)
# ---------------------------------------------------------------------------
def _line(doc, name, label, *pts):
    """A Part::Feature: one edge for two points, a polyline for more."""
    import FreeCAD
    import Part

    obj = doc.addObject("Part::Feature", name)
    vs = [FreeCAD.Vector(*p) for p in pts]
    obj.Shape = (Part.makeLine(vs[0], vs[1]) if len(vs) == 2
                 else Part.makePolygon(vs))
    obj.Label = label
    return obj


def _analysis(doc, objs, feed, f1=140e6, f2=150e6, npts=3, spw=20,
              ground=False):
    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO

    ana = A.makeAnalysis(doc)
    ana.FrequencyStart = "{0!r} Hz".format(f1)
    ana.FrequencyStop = "{0!r} Hz".format(f2)
    ana.FrequencyPoints = npts
    mat = M.makeMaterial(doc, ana)
    mat.References = [(o, "") for o in objs]
    mat.WireRadius = "1 mm"
    port = P.makeLumpedPort(doc, ana)
    port.References = [feed]
    sol = SO.makeSolverNEC2(doc, ana)
    sol.SegmentsPerWavelength = spw
    if ground:
        sol.GroundType = "Perfect (PEC image)"
    doc.recompute()
    return ana, sol


def _deck(ana, sol, path, report=None):
    from emstudio.solvers.nec2 import writer as W

    W.write_nec(ana, sol, path, report=report)
    with open(path) as fh:
        return fh.read()


#: Names whose deck was compared with FROZEN — all of them must be, or a
#: renamed document would skip its comparison silently (review).
COMPARED = set()

#: Per product deck: (GW coordinates compared, all equal) — the junction
#: check's reading of each coordinate against the card's own text.
XYZ_READS = []


def _product(nec, wd, name, ana, sol):
    """(deck lines, report, nec2c output) for one document, with the two
    deck-identity checks: report requested == not, and == the frozen deck."""
    from emstudio.solvers.nec2 import writer as W

    rep = {}
    with_rep = _deck(ana, sol, os.path.join(wd, name + "_r.nec"), report=rep)
    without = _deck(ana, sol, os.path.join(wd, name + ".nec"))
    check("{0}: the deck is the same with the report requested as without"
          .format(name), with_rep == without)
    if name in FROZEN:
        COMPARED.add(name)
        check("{0}: the deck is byte for byte the pre-feature writer's".format(
            name), with_rep == FROZEN[name])
    lines = with_rep.splitlines()
    # The junction check judges the DECK's coordinates; it reads them through
    # its own _deck_xyz, which must equal what this file reads off the card.
    wires = W.build_wire_model_multi(ana, sol)[0]
    gw = gw_wires(lines)
    XYZ_READS.append((2 * len(gw), len(gw) == len(wires) and all(
        W._deck_xyz(w["p1"]) == g[2] and W._deck_xyz(w["p2"]) == g[3]
        for w, g in zip(wires, gw))))
    # The PRODUCT's deck through the engine. nec2++ refuses one with a wire
    # ending on another's interior; that refusal is checked against the
    # product's nec2++ rule here and the text returned is None (callers
    # skip what reads its tables).
    txt, refusal = nec.run2(lines)
    if refusal:
        pp_refused("{0}: the product's deck".format(name), lines, refusal)
    return lines, rep, txt


def _runner(ana, sol, workdir):
    """(result, error, solver processes started) of runner.run — the path Run
    Solver takes — with every SolverJob it constructs counted, so "refused
    BEFORE the run" is measured, not assumed."""
    from emstudio.solvers.nec2 import runner

    started = []
    real = runner.SolverJob

    class _Count(real):
        def __init__(self, *a, **k):
            started.append(a)
            super(_Count, self).__init__(*a, **k)

    runner.SolverJob = _Count
    try:
        return runner.run(ana, sol, workdir=workdir), None, len(started)
    except Exception as exc:                                 # noqa: BLE001
        return None, exc, len(started)
    finally:
        runner.SolverJob = real


def _t_run_check(label, err, started, lines, edges, notes):
    """nec2++ only: runner.run on a document with a wire ENDING on another's
    interior, which nec2++ refuses. EMStudio's measured build (the product
    names it "nec2++" by its exe hash) is refused BEFORE any solver process,
    in the user's names, the line ending in nec2++'s own message for this
    deck; any other nec2++ is not pre-empted — it refuses the run itself and
    the error carries EMStudio's junction notes (fix nec2pp-tjoin-preempt).
    ``lines`` is the product's deck for the model, ``edges`` the Labels the
    refusal must name, ``notes`` the junction notes the error must carry."""
    from emstudio.solvers import base
    from emstudio.solvers.nec2 import writer as W

    msg = str(err or "")
    pp = pp_predict(lines)
    if PRODUCT_ENGINE == "nec2++":
        check("{0}: runner.run refuses it BEFORE any solver process — "
              "EMStudio's measured nec2++ build — naming {1} and ending in "
              "nec2++'s own message for this deck".format(
                  label, " and ".join(edges)),
              isinstance(err, W.ConnectionModelError) and started == 0
              and bool(pp) and "(nec2++: {0}.)".format(pp) in msg
              and all(e in msg for e in edges),
              "{0!r}; {1} started".format(msg[:300], started))
    else:
        check("{0}: runner.run on a nec2++ EMStudio has NOT measured is not "
              "refused before the run: nec2++ refuses it itself ('{1}') and "
              "the error carries the junction note".format(label, pp),
              isinstance(err, base.SolverError)
              and not isinstance(err, W.ConnectionModelError)
              and started >= 1 and bool(pp) and pp in " ".join(msg.split())
              and "EMStudio's notes on the model it was given" in msg
              and bool(notes) and all(n in msg for n in notes),
              "{0!r}; {1} started".format(msg[-400:], started))


_NOTE = re.compile(
    r"^(?P<end>'[^']*' Edge\d+) is NOT connected to (?P<on>'[^']*' Edge\d+): "
    r"its end at \((?P<x>[-0-9.e+]+), (?P<y>[-0-9.e+]+), (?P<z>[-0-9.e+]+)\) mm"
    r" lies part-way along a segment of '[^']*' Edge\d+, (?P<off>[0-9.e+]+) mm "
    r"from that segment's nearest end.*? \(Deck wire (?P<etag>\d+), end "
    r"(?P<eend>\d+); inside wire (?P<otag>\d+), segment (?P<oseg>\d+)\.\)$")


def inside_by_hand(deck_lines, pt, tol=1e-9):
    """[(tag, local segment, distance to its nearer end in m)] for every GW
    wire with ``pt`` on its axis strictly inside one of its segments — this
    file's own arithmetic, segment by segment from each centre."""
    out = []
    for tag, n, p1, p2, _r in gw_wires(deck_lines):
        length = math.dist(p1, p2)
        half = length / n / 2.0
        u = [(p2[k] - p1[k]) / length for k in range(3)]
        for s in range(1, n + 1):
            c = [p1[k] + (p2[k] - p1[k]) * (s - 0.5) / n for k in range(3)]
            along = sum((pt[k] - c[k]) * u[k] for k in range(3))
            radial = math.sqrt(max(0.0, math.dist(pt, c) ** 2 - along ** 2))
            if abs(along) < half - tol and radial < tol:
                out.append((tag, s, half - abs(along)))
    return out


def _note_ok(note, end, on, at_mm, deck_lines):
    """The note names ``end`` and ``on``, gives the point ``at_mm``, and its
    numbers — the distance in mm and the deck wire / end / segment — are the
    ones this file works out from the GW cards (review: a note printing
    metres as mm, or a 0-based wire, passed the names-only form)."""
    m = _NOTE.search(note or "")
    if not m or m.group("end") != end or m.group("on") != on:
        return False
    at = tuple(float(m.group(k)) for k in "xyz")
    if math.dist(at, at_mm) >= 1e-3:
        return False
    pt = tuple(v / 1e3 for v in at_mm)
    ins = inside_by_hand(deck_lines, pt)
    off_mm = ins[0][2] * 1e3 if len(ins) == 1 else float("nan")
    return (len(ins) == 1
            and (int(m.group("etag")), int(m.group("eend")))
            in tag_ending_at(deck_lines, pt)
            and (int(m.group("otag")), int(m.group("oseg"))) == ins[0][:2]
            and abs(float(m.group("off")) - off_mm) <= 5e-3 * off_mm)


def _mp_analysis(doc, objs, feeds, f1, f2, ground=False, unexcited=()):
    """A multi-port analysis: one lumped port on Edge1 of each of ``feeds``
    (the Isolation Matrix needs two or more), 1 mm wires, 20 segments per
    wavelength — the single-port _analysis with N feeds. The ports whose
    index is in ``unexcited`` are left un-Excited (Run Solver does not drive
    them; the multi-port tools drive every port in turn regardless)."""
    from emstudio.objects import analysis as A
    from emstudio.objects import material as M
    from emstudio.objects import ports as P
    from emstudio.objects import solver_objs as SO

    ana = A.makeAnalysis(doc)
    ana.FrequencyStart = "{0!r} Hz".format(f1)
    ana.FrequencyStop = "{0!r} Hz".format(f2)
    ana.FrequencyPoints = 3
    mat = M.makeMaterial(doc, ana)
    mat.References = [(o, "") for o in objs]
    mat.WireRadius = "1 mm"
    for k, f in enumerate(feeds):
        port = P.makeLumpedPort(doc, ana)
        port.References = [(f, "Edge1")]
        if k in unexcited:
            port.Excited = False
    sol = SO.makeSolverNEC2(doc, ana)
    sol.SegmentsPerWavelength = 20
    if ground:
        sol.GroundType = "Perfect (PEC image)"
    doc.recompute()
    return ana, sol


def _mp_doc(doc, name):
    """(analysis, solver, array design frequency) for one multi-port
    document. Every one is two antennas with a port each; the Isolation
    Matrix writes them at the sweep's top frequency, the Array Designer at
    the design frequency given here (a different FR card, so other decks)."""
    if name == "mp_forum":
        # THE FORUM CASE beside a second antenna: the shield drawn from the
        # first dipole's feed point (the middle of its feed segment, 6 of 11).
        dip = _line(doc, "Dipole", "Dipole", (0, 0, -500), (0, 0, 500))
        sh = _line(doc, "Shield", "Coax shield", (0, 0, 0), (-1000, 0, 0))
        dib = _line(doc, "DipoleB", "Dipole B", (1000, 0, -500), (1000, 0, 500))
        return _mp_analysis(doc, [dip, sh, dib], [dip, dib], 140e6, 150e6) \
            + (145e6,)
    if name == "mp_ground":
        # Two whips drawn 0.3 mm up a perfect ground (both bases snapped,
        # with a note each) and a strap from 40 mm up whip A: over ground the
        # feed is the BASE segment (0 .. 143 mm of 7), so the strap lands on
        # the feed — only the solver's ground flag makes that so.
        wa = _line(doc, "WhipA", "Whip A", (0, 0, 0.3), (0, 0, 1000))
        wb = _line(doc, "WhipB", "Whip B", (2000, 0, 0.3), (2000, 0, 1000))
        st = _line(doc, "Strap", "Strap", (0, 0, 40), (300, 0, 40))
        return _mp_analysis(doc, [wa, wb, st], [wa, wb], 70e6, 80e6,
                            ground=True) + (75e6,)
    if name == "mp_parasite":
        # A strap from the centre of an UNFED reflector (11 segments, its
        # centre segment's middle): a junction, but no feed there — only the
        # ports' wires may be marked fed.
        dip = _line(doc, "Dipole", "Dipole", (0, 0, -500), (0, 0, 500))
        dib = _line(doc, "DipoleB", "Dipole B", (1000, 0, -500), (1000, 0, 500))
        ref = _line(doc, "Refl", "Reflector", (0, 300, -520), (0, 300, 520))
        st = _line(doc, "Strap", "Strap", (0, 300, 0), (0, 600, 0))
        return _mp_analysis(doc, [dip, dib, ref, st], [dip, dib], 140e6,
                            150e6) + (145e6,)
    if name == "mp_unexc":
        # THE TWO MODELS SEGMENTED DIFFERENTLY (review, 2026-10-20). Port 2
        # is left un-Excited and a strap is drawn from Dipole B's centre, at
        # 130-140 MHz: Run Solver gives Dipole B 10 segments (not driven, so
        # no odd count is forced) and the strap lands on the boundary of 5
        # and 6, where NEC-2 JOINS it — no note, rightly. The multi-port
        # builder forces 11 on every port's edge, Excited or not, so in its
        # drive decks the strap ends mid-segment 6 — Dipole B's feed segment
        # when port 2 is driven — and nec2c leaves it free. A note judged on
        # Run Solver's model instead of the drive decks (a plausible
        # shortcut) says nothing here; one where only port 1's edge counts
        # as fed, or only Excited ports do, gives the vertex fix — the one
        # that would MOVE port 2's feed if followed.
        dip = _line(doc, "Dipole", "Dipole", (0, 0, -500), (0, 0, 500))
        dib = _line(doc, "DipoleB", "Dipole B", (1000, 0, -500), (1000, 0, 500))
        st = _line(doc, "Strap", "Strap", (1000, 0, 0), (1000, 300, 0))
        return _mp_analysis(doc, [dip, dib, st], [dip, dib], 130e6, 140e6,
                            unexcited=(1,)) + (None,)
    if name == "mp_clean":
        # The control: two dipoles, nothing drawn onto anything.
        dip = _line(doc, "Dipole", "Dipole", (0, 0, -500), (0, 0, 500))
        dib = _line(doc, "DipoleB", "Dipole B", (1000, 0, -500), (1000, 0, 500))
        return _mp_analysis(doc, [dip, dib], [dip, dib], 140e6, 150e6) \
            + (145e6,)
    raise KeyError(name)


#: The multi-port documents, in run order.
MP_DOCS = ("mp_forum", "mp_ground", "mp_parasite", "mp_unexc", "mp_clean")

#: Which documents also go through the Pro Array Designer's chain (the
#: parasite case adds nothing there that the forum case does not).
MP_ARRAY = ("mp_forum", "mp_ground", "mp_clean")


def _array_system():
    """The Pro array chain, or None in the free tree (it has no
    emstudio/system) — the caller prints a '....' line, never a pass."""
    try:
        from emstudio.system import array_system
    except ImportError:
        # Absent is the free tree. PRESENT but not importable is a broken Pro
        # tree, and returning None there would skip every Array Designer check
        # below and still pass — so it raises (the gate fails on it).
        if os.path.exists(os.path.join(_ROOT, "emstudio", "system",
                                       "array_system.py")):
            raise
        return None
    return array_system


def _mp_run(wd, name):
    """One multi-port document through the product: the Isolation Matrix,
    Run Solver's writer on the same document (its junction report), and —
    in the Pro tree — the Array Designer's drive chain. Returns a dict with
    the results and every deck written, keyed "<doc>/<file>" (the array's
    "<doc>/array/<file>"). Used by the checks AND by the capture that froze
    FROZEN_MP, so both read the decks the same way.

    ``echo_iso`` / ``echo_arr``: every FreeCAD.Console.PrintMessage the
    Isolation Matrix run and the Array Designer run made, recorded by
    wrapping it for the duration of each call (the product's _echo_notes
    looks it up at call time) — so "each note to the Report view once" is
    counted, not assumed (review, 2026-10-20: echoing every note twice
    passed every check).

    A run that RAISES is kept, not lost: ``iso_err`` / ``arr_err`` hold the
    exception and ``iso_started`` / ``arr_started`` the solver processes
    constructed before it — every SolverJob the call can construct counted:
    isolation.py's module-level name, AND emstudio.solvers.base's, which
    array_system.drive_array imports INSIDE the function at call time (its
    own verify job). The old instrument patched array_system's module
    attribute only "if it had one" — it never has — so the Array Designer's
    own job was silently never counted (review round, 2026-10-20). On
    nec2++ the documents with a wire ending on another's interior are
    refused (EMStudio's measured build: before any drive run) or fail on
    nec2++'s own refusal (any other nec2++); the decks written before that
    are still collected."""
    import FreeCAD

    from emstudio.cosite import isolation
    from emstudio.solvers.nec2 import writer as W

    def recorded(fn, *a, **k):
        """(result, error, said, solver processes started)."""
        from emstudio.solvers import base as B_

        said, started = [], []
        real = FreeCAD.Console.PrintMessage
        # Each module whose SolverJob NAME a call can reach: isolation's
        # (bound at its import) and base's (what a function-local
        # ``from emstudio.solvers.base import SolverJob`` reads at call
        # time — array_system.drive_array's verify job). Read with plain
        # attribute access, never hasattr: a module that lost its SolverJob
        # raises here — a red gate — instead of being counted as
        # "nothing started" (the silent skip this replaced).
        mods = [isolation, B_]
        reals = [(m, m.SolverJob) for m in mods]

        def rec(msg):
            said.append(msg)
            real(msg)

        def counting(cls):
            class _Count(cls):
                def __init__(self, *a2, **k2):
                    started.append(a2)
                    super(_Count, self).__init__(*a2, **k2)
            return _Count
        FreeCAD.Console.PrintMessage = rec
        for m, cls in reals:
            m.SolverJob = counting(cls)
        try:
            return fn(*a, **k), None, said, len(started)
        except Exception as exc:                             # noqa: BLE001
            return None, exc, said, len(started)
        finally:
            FreeCAD.Console.PrintMessage = real
            for m, cls in reals:
                m.SolverJob = cls

    def collect(base, prefix):
        for fn in sorted(os.listdir(base)) if os.path.isdir(base) else ():
            path = os.path.join(base, fn)
            if fn.endswith(".nec"):
                with open(path) as fh:
                    out["decks"][prefix + fn] = fh.read()
            elif fn.endswith(".out") and prefix == name + "/":
                with open(path) as fh:
                    out.setdefault("outs", {})[fn] = fh.read()

    doc = FreeCAD.newDocument("jngate_" + name)
    try:
        ana, sol, f_arr = _mp_doc(doc, name)
        out = {"decks": {}}
        iso_wd = os.path.join(wd, name + "_iso")
        (out["res"], out["iso_err"], out["echo_iso"],
         out["iso_started"]) = recorded(isolation.isolation_matrix, ana, sol,
                                        workdir=iso_wd)
        collect(iso_wd, name + "/")
        rep = {}
        rs_deck = os.path.join(wd, name + "_runsolver.nec")
        W.write_nec(ana, sol, rs_deck, report=rep)
        out["runsolver_notes"] = W.junction_notes(rep.get("junctions") or [])
        with open(rs_deck) as fh:
            out["runsolver_deck"] = fh.read()
        A = _array_system()
        out["arr"] = out["arr_err"] = None
        if A is not None and name in MP_ARRAY:
            arr_wd = os.path.join(wd, name + "_arr")
            (out["arr"], out["arr_err"], out["echo_arr"],
             out["arr_started"]) = recorded(
                A.drive_array, ana, sol, [1.0, 1.0], f_arr,
                workdir=arr_wd, pattern=False)
            if out["arr"] is not None:
                out["arr_summary"] = A.drive_summary_text(out["arr"])
            collect(arr_wd, name + "/array/")
        return out
    finally:
        FreeCAD.closeDocument(doc.Name)


_EX_V = re.compile(r"^(EX \d+,\d+,\d+,\d+),([^,]+),([^,]+)$")


def _ex_split(deck_text):
    """(the deck with every EX card's two voltage numbers replaced by '*',
    [(re, im) of each EX card, as floats]). The verify deck's voltages come
    from the drive SOLVE (V = Z * I from the CURRENTS table nec2c prints to
    five figures), so a byte compare of them pins the solver build, not the
    product; every other byte of the deck is the product's alone."""
    masked, volts = [], []
    for line in deck_text.splitlines():
        m = _EX_V.match(line)
        if m:
            masked.append(m.group(1) + ",*,*")
            volts.append((float(m.group(2)), float(m.group(3))))
        else:
            masked.append(line)
    return "\n".join(masked), volts


#: Why a multi-port check is not run on nec2++ (the model has a wire ending
#: on another's interior, which nec2++ refuses: EMStudio's measured build
#: before the first drive run, any other nec2++ at it) — there is no result,
#: summary or drive output to carry the note.
NO_MP_RESULT = ("nec2++ cannot run this model (a wire ENDS on another's "
                "interior), so the Isolation Matrix gives no result{0} — the "
                "refusal is checked above; this is nec2c's, where nec2c is "
                "the engine (Linux; macOS when nec2c is the one found)")

#: Why an Array Designer check is not run in the free tree.
NO_ARRAY = "the Array Designer is Pro (emstudio/system) — not in this tree"


def _notes_in(msg):
    """The junction notes a failed run's error carries (the "  * " lines
    after runner.with_junction_notes' heading), [] if none."""
    head = "EMStudio's notes on the model it was given (from the deck, " \
           "before the run):\n"
    if head not in msg:
        return []
    return [l[4:] for l in msg.split(head, 1)[1].splitlines()
            if l.startswith("  * ")]


def _mp_refused(label, r, name, edges, note_args=None, feed=None):
    """One check, nec2++ only: the Isolation Matrix on a model nec2++ cannot
    run. EMStudio's measured build: refused BEFORE any drive run
    (IsolationModelError) naming ``edges``, ending in nec2++'s own message
    for the drive deck. Any other nec2++: not pre-empted — nec2++ refuses
    the first drive run itself, and the error carries the junction note,
    judged here on the drive deck as on nec2c (``note_args`` = _note_ok's
    end, on and point; ``feed`` = whether it must give the FEED fix)."""
    from emstudio.cosite import isolation
    from emstudio.solvers import base

    err = r.get("iso_err")
    msg = str(err or "")
    drive = FROZEN_MP[name + "/drive_1.nec"].splitlines()
    pp = pp_predict(drive)
    if PRODUCT_ENGINE == "nec2++":
        check("{0}: the Isolation Matrix refuses it BEFORE any drive run — "
              "EMStudio's measured nec2++ — naming {1}, ending in nec2++'s "
              "own message for the drive deck".format(label,
                                                      " and ".join(edges)),
              isinstance(err, isolation.IsolationModelError)
              and r.get("iso_started") == 0 and bool(pp)
              and "(nec2++: {0}.)".format(pp) in msg
              and all(e in msg for e in edges),
              "{0!r}; {1} started".format(msg[:300], r.get("iso_started")))
        return
    notes = _notes_in(msg)
    lines = (r.get("decks") or {}).get(name + "/drive_1.nec", "").splitlines()
    check("{0}: on a nec2++ EMStudio has NOT measured the Isolation Matrix "
          "is not refused before the run; nec2++ refuses the first drive run "
          "itself ('{1}') and the error carries ONE junction note, this "
          "file's own numbers on the drive deck{2}".format(
              label, pp, ", with the FEED fix" if feed else
              ", the vertex fix and no feed named" if feed is False else ""),
          isinstance(err, base.SolverError) and bool(pp)
          and pp in " ".join(msg.split()) and len(notes) == 1
          and lines == drive and note_args is not None
          and _note_ok(notes[0], *note_args, deck_lines=lines)
          and (feed is None or ("That segment carries the FEED" in notes[0])
               == feed), "{0!r}".format(msg[-400:]))


def _arr_refused(label, r, name, edges):
    """One check, nec2++ only: the Pro Array Designer on a model nec2++
    cannot run — never a result. EMStudio's measured build: refused before
    ANY solver run (its Z-extraction is the Isolation Matrix's; every
    SolverJob the call constructs is counted, its own verify job included —
    see _mp_run), naming ``edges`` and ending in nec2++'s own message for the
    array's drive deck, as _mp_refused holds the Isolation Matrix to. Any
    other nec2++: not pre-empted — nec2++ refuses the first drive run itself
    (its predicted message in the error) and the error carries ONE junction
    note. (Until the review round, 2026-10-20, this checked only the type
    and the edges on the measured build, and an "INTERSECTS" substring on
    any other — less than the Isolation Matrix's check beside it.)"""
    from emstudio.cosite import isolation
    from emstudio.solvers import base

    err = r.get("arr_err")
    msg = str(err or "")
    pp = pp_predict(FROZEN_MP[name + "/array/drive_1.nec"].splitlines())
    if PRODUCT_ENGINE == "nec2++":
        ok = (isinstance(err, isolation.IsolationModelError)
              and r.get("arr_started") == 0 and bool(pp)
              and "(nec2++: {0}.)".format(pp) in msg
              and all(e in msg for e in edges))
    else:
        ok = (isinstance(err, base.SolverError)
              and not isinstance(err, isolation.IsolationModelError)
              and bool(pp) and pp in " ".join(msg.split())
              and len(_notes_in(msg)) == 1 and r.get("arr") is None
              and (r.get("arr_started") or 0) >= 1)
    check("{0}: the Array Designer {1}".format(
        label, "refuses it before any solver run, naming " +
        " and ".join(edges) + " and ending in nec2++'s own message for its "
        "drive deck" if PRODUCT_ENGINE == "nec2++" else
        "fails on nec2++'s own refusal ('{0}'), carrying ONE junction note, "
        "with no result".format(pp)), ok,
        "{0!r}; {1} started".format(msg[:240], r.get("arr_started")))


def _multiport(nec, wd):
    """Part 5: the Isolation Matrix (and the co-site dialog's button, which
    calls it) and the Pro Array Designer write their OWN multi-port decks;
    their results must carry the junction note judged on THOSE decks, every
    port's wire counted as fed, each note echoed once, and their decks must
    not change by a byte.

    On nec2++ four of the five documents cannot run at all (a strap or a
    shield ENDS on another wire's interior — the forum case itself): the
    check there is the refusal (before the run for EMStudio's measured
    build; nec2++'s own, carrying the note, for any other), and what needs a
    result is skipped with its reason. The clean pair runs on both."""
    print("-- 5. the multi-port tools (Isolation Matrix, Array Designer)")
    from emstudio.cosite import isolation

    A = _array_system()
    if A is None:
        print("  ....  Array Designer: not in this tree (Pro) — its checks "
              "are skipped here, each with that reason")
    pp = ENGINE == "nec2++"
    runs = {name: _mp_run(wd, name) for name in MP_DOCS}

    # (a) THE FORUM CASE beside a second dipole.
    r = runs["mp_forum"]
    res = r["res"] or {}
    notes = res.get("notes") or []
    lines = r["decks"].get("mp_forum/drive_1.nec", "").splitlines()
    label = ("Isolation Matrix, the forum case beside a second dipole: ONE "
             "junction record and ONE note, naming 'Coax shield' Edge1 inside "
             "'Dipole' Edge1 at (0, 0, 0) mm with this file's own numbers on "
             "the drive deck, and the FEED fix (the port's wire counts as "
             "fed)")
    if pp:
        _mp_refused("Isolation Matrix, the forum case beside a second "
                    "dipole", r, "mp_forum",
                    ("'Coax shield' Edge1", "'Dipole' Edge1"),
                    ("'Coax shield' Edge1", "'Dipole' Edge1",
                     (0.0, 0.0, 0.0)), feed=True)
        for nm, what in (
                ("  ...word for word the note Run Solver's writer gives the "
                 "same document", ""),
                ("  ...and the matrix's summary prints it once, as its first "
                 "NOTE line", " or summary"),
                ("  ...and true of the decks it solved: in BOTH drive decks "
                 "nec2c leaves the shield's end free and the shield carries "
                 "under 1e-6 of the driven dipole's current",
                 " or drive output")):
            skip(nm, NO_MP_RESULT.format(what))
    else:
        check(label, len(res.get("junctions") or []) == 1 and len(notes) == 1
              and _note_ok(notes[0], "'Coax shield' Edge1", "'Dipole' Edge1",
                           (0.0, 0.0, 0.0), lines)
              and "That segment carries the FEED" in notes[0]
              and "make that point a vertex" not in notes[0],
              repr(notes or r.get("iso_err"))[:300])
        check("  ...word for word the note Run Solver's writer gives the same "
              "document", bool(notes) and r["runsolver_notes"] == notes[:1],
              repr(r["runsolver_notes"])[:200])
        nl = [x for x in isolation.summary_text(res).splitlines()
              if x.startswith("NOTE: ")] if r["res"] else []
        check("  ...and the matrix's summary prints it once, as its first "
              "NOTE line", bool(notes) and nl == ["NOTE: " + notes[0]],
              repr(nl)[:200])
        # The note is TRUE of the decks the matrix solved: in each drive deck
        # nec2c leaves the shield's end free and the shield carries ~nothing.
        sh_end = tag_ending_at(lines, (0.0, 0.0, 0.0))
        sh = [k for k in sh_end if k[0] in {
            t for t, _n, p1, p2, _r in gw_wires(lines)
            if -1.0 in (p1[0], p2[0])}]
        ok, detail = len(sh) == 1, []
        for fn in ("drive_1.out", "drive_2.out"):
            txt = (r.get("outs") or {}).get(fn, "")
            if not ok or not txt:
                ok = False
                continue
            st, cur = nec_end_states(txt), currents_by_tag(txt)
            detail.append("{0}: {1}, shield {2:.3g} A of {3:.3g} A".format(
                fn, st.get(sh[0]), cur.get(sh[0][0], float("nan")),
                max(cur.values())))
            ok = ok and st.get(sh[0]) == "free" and \
                cur.get(sh[0][0], 1.0) < 1e-6 * max(cur.values())
        check("  ...and true of the decks it solved: in BOTH drive decks "
              "nec2c leaves the shield's end free and the shield carries "
              "under 1e-6 of the driven dipole's current", ok,
              "; ".join(detail) or repr(sh))
    arr_name = ("Array Designer on the same document: the note is among its "
                "warnings exactly once, and printed once in its drive summary")
    if A is None:
        skip(arr_name, NO_ARRAY)
    elif pp:
        _arr_refused("Array Designer, the forum case", r, "mp_forum",
                     ("'Coax shield' Edge1", "'Dipole' Edge1"))
    else:
        arr = r["arr"] or {}
        got = [w for w in arr.get("warnings", []) if "is NOT connected to" in w]
        check(arr_name, bool(notes) and got == notes[:1]
              and r.get("arr_summary", "").count(notes[0]) == 1,
              repr(got or r.get("arr_err"))[:200])

    # (b) OVER GROUND: a junction AND two snapped bases in one model.
    r = runs["mp_ground"]
    notes = (r["res"] or {}).get("notes") or []
    lines = r["decks"].get("mp_ground/drive_1.nec", "").splitlines()
    if pp:
        _mp_refused("Isolation Matrix over ground, a strap from 40 mm up "
                    "whip A", r, "mp_ground", ("'Strap' Edge1", "'Whip A' Edge1"),
                    ("'Strap' Edge1", "'Whip A' Edge1", (0.0, 0.0, 40.0)),
                    feed=True)
    else:
        se = tag_ending_at(lines, (0.0, 0.0, 0.04))
        st = nec_end_states((r.get("outs") or {}).get("drive_1.out", "")) \
            if r.get("outs") else {}
        check("Isolation Matrix over ground, a strap from 40 mm up whip A and "
              "both bases snapped: the junction note FIRST (Run Solver's "
              "order), then one ground note per whip; the junction note gives "
              "the FEED fix (over ground the port feeds the BASE segment) "
              "with this file's numbers, and nec2c leaves the strap's end "
              "free",
              len(notes) == 3 and "is NOT connected to" in notes[0]
              and _note_ok(notes[0], "'Strap' Edge1", "'Whip A' Edge1",
                           (0.0, 0.0, 40.0), lines)
              and "That segment carries the FEED" in notes[0]
              and all("ground plane" in n and "is NOT connected" not in n
                      for n in notes[1:])
              and "'Whip A' Edge1" in notes[1] and "'Whip B' Edge1" in notes[2]
              and len(se) == 1 and st.get(se[0]) == "free",
              "{0} {1}".format([n[:70] for n in notes], st))
    arr_name = ("  ...Array Designer: all three among its warnings, once each, "
                "in that order")
    if A is None:
        skip(arr_name, NO_ARRAY)
    elif pp:
        _arr_refused("  ...Array Designer, the strap over ground", r,
                     "mp_ground", ("'Strap' Edge1", "'Whip A' Edge1"))
    else:
        got = [w for w in (r["arr"] or {}).get("warnings", []) if w in notes]
        check(arr_name, len(notes) == 3 and got == notes,
              repr([g[:60] for g in got]))

    # (c) a strap from an UNFED reflector's centre: a junction, no feed.
    r = runs["mp_parasite"]
    notes = (r["res"] or {}).get("notes") or []
    lines = r["decks"].get("mp_parasite/drive_1.nec", "").splitlines()
    if pp:
        _mp_refused("Isolation Matrix, a strap from an UNFED reflector's "
                    "centre segment", r, "mp_parasite",
                    ("'Strap' Edge1", "'Reflector' Edge1"),
                    ("'Strap' Edge1", "'Reflector' Edge1", (0.0, 300.0, 0.0)),
                    feed=False)
    else:
        check("Isolation Matrix, a strap from an UNFED reflector's centre "
              "segment: ONE note with the VERTEX fix — the FEED is not named, "
              "only the ports' wires count as fed",
              len(notes) == 1 and _note_ok(notes[0], "'Strap' Edge1",
                                           "'Reflector' Edge1",
                                           (0.0, 300.0, 0.0), lines)
              and "make that point a vertex of 'Reflector' Edge1" in notes[0]
              and "FEED" not in notes[0], repr(notes)[:300])

    # (c2) THE TWO MODELS SEGMENTED DIFFERENTLY (review, 2026-10-20): port 2
    # un-Excited, a strap from Dipole B's centre — see _mp_doc. Judged on
    # the drive decks, port 2's edge counted as fed although not Excited.
    r = runs["mp_unexc"]
    notes = (r["res"] or {}).get("notes") or []
    lines = r["decks"].get("mp_unexc/drive_1.nec", "").splitlines()
    if pp:
        _mp_refused("Isolation Matrix, port 2 un-Excited and a strap from "
                    "its centre", r, "mp_unexc",
                    ("'Strap' Edge1", "'Dipole B' Edge1"),
                    ("'Strap' Edge1", "'Dipole B' Edge1", (1000.0, 0.0, 0.0)),
                    feed=True)
    else:
        se = tag_ending_at(lines, (1.0, 0.0, 0.0))
        ok_free, detail = len(se) == 1, []
        for fn in ("drive_1.out", "drive_2.out"):
            txt = (r.get("outs") or {}).get(fn, "")
            st = nec_end_states(txt) if txt else {}
            detail.append("{0}: {1}".format(fn, st.get(se[0]) if se else se))
            ok_free = ok_free and bool(txt) and st.get(se[0]) == "free"
        check("Isolation Matrix, port 2 un-Excited and a strap from its "
              "centre (its edge 11 segments here, 10 in Run Solver's deck): "
              "ONE note judged on the DRIVE decks — 'Strap' Edge1 inside "
              "'Dipole B' Edge1 at (1000, 0, 0) mm with this file's own "
              "numbers on drive_1.nec — with the FEED fix (port 2's edge "
              "counts as fed, Excited or not), and nec2c leaves the strap's "
              "end free in BOTH drive decks",
              len((r["res"] or {}).get("junctions") or []) == 1
              and len(notes) == 1
              and _note_ok(notes[0], "'Strap' Edge1", "'Dipole B' Edge1",
                           (1000.0, 0.0, 0.0), lines)
              and "That segment carries the FEED" in notes[0]
              and "make that point a vertex" not in notes[0] and ok_free,
              "{0} | {1}".format(repr(notes)[:240], "; ".join(detail)))
    rs = r["runsolver_deck"].splitlines()
    rs_se = tag_ending_at(rs, (1.0, 0.0, 0.0))
    check("  ...while Run Solver's writer, on its OWN deck for the same "
          "drawing (Dipole B in 10 segments, the strap on a segment end), "
          "gives no note",
          r["runsolver_notes"] == [] and len(rs_se) == 1
          and any(x.startswith("GW 2,10,") for x in rs),
          "notes {0}; strap end {1}".format(
              [n[:60] for n in r["runsolver_notes"]], rs_se))
    # ...and the engine on that deck: nec2c JOINS the strap there (each
    # tool's note describes the deck it solves); nec2++ refuses it — a T on
    # a segment boundary is still an end on another wire's interior to it.
    rs_txt, rs_ref = nec.run2(rs) if len(rs_se) == 1 else (None, None)
    if rs_ref:
        pp_refused("  ...Run Solver's deck for it", rs, rs_ref)
    else:
        rs_st = nec_end_states(rs_txt) if rs_txt else {}
        check("  ...and nec2c JOINS the strap there — each tool's note "
              "describes the deck it solves",
              len(rs_se) == 1 and rs_st.get(rs_se[0]) == "joined",
              "strap end {0}".format(rs_st.get(rs_se[0]) if rs_se else rs_se))

    # (d) the control: a run with nothing to say says nothing (and both
    # engines run it: nothing touches anything).
    r = runs["mp_clean"]
    res = r["res"] or {}
    check("two clean dipoles: the Isolation Matrix runs, no junction record, "
          "no note, no NOTE line in the summary{0}".format(
              ", nothing in the Array Designer's warnings"
              if A is not None else ""),
          r["res"] is not None and res.get("junctions") == []
          and res.get("notes") == []
          and "NOTE: " not in isolation.summary_text(res)
          and (A is None or (r["arr"] is not None
                             and r["arr"]["warnings"] == [])),
          repr(res.get("notes") if r["res"] else r.get("iso_err"))[:200])

    # (d2) THE REPORT-VIEW ECHO, counted (review, 2026-10-20: every note
    # echoed twice passed every check). Each note exactly once per Isolation
    # Matrix run, in order; the Array Designer's run echoes them once too —
    # its Z-extraction's echo — and adds no second copy of its own.
    echo_name = ("each note reaches the Report view exactly ONCE per run, in "
                 "order")
    if pp:
        # Only the clean pair completes there, and it has no note: a count
        # of zero echoes would pass vacuously — so it is not claimed.
        skip(echo_name, NO_MP_RESULT.format(" with notes to echo (only the "
                                            "clean pair completes, and it "
                                            "has none)"))
    else:
        bad, n_iso, n_arr = [], 0, 0
        for name in MP_DOCS:
            r = runs[name]
            want_echo = ["EMStudio: " + n + "\n"
                         for n in ((r["res"] or {}).get("notes") or [])]
            for key in ("echo_iso", "echo_arr"):
                if key == "echo_arr" and r.get("arr") is None:
                    continue
                said = [m for m in (r.get(key) or []) if m in want_echo]
                if said != want_echo:
                    bad.append("{0} {1}: {2} echoed, {3} notes".format(
                        name, key, len(said), len(want_echo)))
                if key == "echo_iso":
                    n_iso += len(said)
                else:
                    n_arr += len(said)
        check("{0}: {1} from the Isolation Matrix over {2} documents{3}"
              .format(echo_name, n_iso, len(MP_DOCS),
                      ", {0} from the Array Designer (its Z-extraction's "
                      "echo, none added)".format(n_arr)
                      if A is not None else ""),
              not bad and n_iso >= 6 and (A is None or n_arr >= 4),
              "; ".join(bad))

    # (e) A NOTE, NOT A GEOMETRY CHANGE: every deck these tools wrote is the
    # pre-feature product's. The array's verify deck to every byte but its
    # EX voltages (the solve's — see _ex_split), which are checked as the
    # solve's own numbers written .9g and against the frozen ones. On nec2++
    # the documents it cannot run write no deck (EMStudio's measured build)
    # or stop after the first (any other nec2++): every deck WRITTEN is
    # compared, and the clean pair's must all be there.
    want = sorted(k for k in FROZEN_MP if A is not None or "/array/" not in k)
    decks = {}
    for r in runs.values():
        decks.update(r["decks"])
    exact = [k for k in want if not k.endswith("array_verify.nec")]
    bad = [k for k in exact if k in decks and decks[k] != FROZEN_MP[k]]
    clean = [k for k in exact if k.startswith("mp_clean/")]
    written = [k for k in exact if k in decks]
    check("every Isolation Matrix and Array Designer drive deck {0} is byte "
          "for byte the pre-feature product's ({1} decks, {2} documents)"
          .format("written" if pp else "", len(written), len(MP_DOCS)),
          not bad and set(decks) <= set(want)
          and all(k in decks for k in clean)
          and (pp or (len(exact) >= 8 and set(decks) == set(want))),
          "differ: {0}; written {1} vs frozen {2}".format(
              bad, len(decks), len(want)))
    verify = [k for k in want if k.endswith("array_verify.nec")]
    verify_name = ("  ...and the array verify decks: every card byte for byte "
                   "but the EX voltages, which are the drive solve's own "
                   "written .9g and within {0} of the frozen deck's")
    if A is None:
        skip(verify_name.format("1e-4"), NO_ARRAY)
    else:
        # nec2++'s solve differs from nec2c's (the frozen one) by up to
        # VERIFY_TOL[engine] relative (measured on the clean pair); the
        # deck's own .9g of THIS solve is checked exactly either way.
        tol = VERIFY_TOL[ENGINE]
        bad, worst = [], 0.0
        done = [k for k in verify if k in decks]
        for k in done:
            got_m, got_v = _ex_split(decks.get(k, ""))
            ref_m, ref_v = _ex_split(FROZEN_MP[k])
            name = k.split("/")[0]
            v = runs[name]["arr"]["v"]
            mine = ["{0:.9g},{1:.9g}".format(float(x.real), float(x.imag))
                    for x in v]
            text = [l.split(",", 4)[4] for l in decks.get(k, "").splitlines()
                    if l.startswith("EX ")]
            scale = max(abs(complex(*x)) for x in ref_v) if ref_v else 1.0
            worst = max([worst] + [abs(complex(*a) - complex(*b)) / scale
                                   for a, b in zip(got_v, ref_v)])
            if (got_m != ref_m or text != mine or len(got_v) != len(ref_v)
                    or any(abs(complex(*a) - complex(*b)) > tol * scale
                           for a, b in zip(got_v, ref_v))):
                bad.append(k)
        check(verify_name.format("{0:g}".format(tol)) + " ({0} of {1})".format(
            len(done), len(verify)),
            not bad and "mp_clean/array/array_verify.nec" in done
            and (pp or len(done) == len(MP_ARRAY)),
            "differ: {0}; worst |V - V_frozen| / max|V_frozen| {1:.2g}".format(
                bad, worst))


def _documents(nec, wd):
    import FreeCAD

    from emstudio.solvers.nec2 import writer as W

    from emstudio.solvers import nec2

    print("-- 3. the product end to end (documents -> writer -> the engine)")
    # (a) THE FORUM CASE: a 1 m dipole fed at its centre and a shield wire
    # drawn from that centre point, out sideways. Name and Label differ on
    # purpose: the note must use the Label.
    doc = FreeCAD.newDocument("jngate_forum")
    dip = _line(doc, "Dipole", "Dipole", (0, 0, -500), (0, 0, 500))
    sh = _line(doc, "Shield", "Coax shield", (0, 0, 0), (-1000, 0, 0))
    ana, sol = _analysis(doc, [dip, sh], (dip, "Edge1"))
    lines, rep, txt = _product(nec, wd, "forum", ana, sol)
    js = rep.get("junctions") or []
    notes = W.junction_notes(js)
    check("forum case: exactly one junction note", len(js) == 1
          and len(notes) == 1, repr(notes)[:200])
    check("  ...it names 'Coax shield' Edge1 and 'Dipole' Edge1 by Label and "
          "gives the point (0, 0, 0) mm",
          bool(notes) and _note_ok(notes[0], "'Coax shield' Edge1",
                                   "'Dipole' Edge1", (0.0, 0.0, 0.0), lines),
          repr(notes)[:240])
    check("  ...says the two are solved as if they did not touch, and gives "
          "the FEED fix (the end is on the feed segment)",
          bool(notes) and "NEC-2 solves the two as if they did not touch"
          in notes[0] and "That segment carries the FEED" in notes[0]
          and "make that point a vertex" not in notes[0])
    sh_end = tag_ending_at(lines, (0.0, 0.0, 0.0))
    table_check(txt, "  ...nec2c on the PRODUCT's deck leaves that shield end "
                "free", lambda t: len(sh_end) == 1
                and nec_end_states(t).get(sh_end[0]) == "free",
                lambda t: "{0} {1}".format(sh_end, nec_end_states(t)))
    dip_tag = [t for t, _n, p1, p2, _r in gw_wires(lines)
               if p1[2] == -0.5][0]
    table_check(txt, "  ...and the shield carries ~0 A: under 1e-6 of the "
                "dipole's current",
                lambda t: bool(sh_end) and currents_by_tag(t)[sh_end[0][0]]
                < 1e-6 * currents_by_tag(t)[dip_tag],
                lambda t: "shield {0:.3g} A, dipole {1:.3g} A".format(
                    currents_by_tag(t).get(sh_end[0][0] if sh_end else 0,
                                           float("nan")),
                    currents_by_tag(t)[dip_tag]), what="current table")
    # ...and through runner.run, the path Run Solver takes: with no load the
    # junction note must still reach the results (review: only the choke
    # document, which HAS a load, went through the runner). nec2++ cannot
    # run this model at all (the shield ENDS on the dipole's interior).
    res, err, started = _runner(ana, sol, os.path.join(wd, "run_forum"))
    if ENGINE == "nec2c":
        rn = (res.meta.get("notes") or []) if res is not None else []
        check("  ...runner.run (no load): meta['notes'] is exactly that one "
              "junction note, meta['junctions'] one record",
              res is not None and bool(notes) and rn == notes[:1]
              and len(res.meta.get("junctions") or []) == 1,
              repr(rn if res is not None else err)[:200])
    else:
        _t_run_check("  ...the forum case", err, started, lines,
                     ("'Coax shield' Edge1", "'Dipole' Edge1"), notes[:1])
    FreeCAD.closeDocument(doc.Name)

    # (b) THE CORRECTED RECIPE: the dipole drawn as arm / 10 mm feed edge /
    # arm, the port on the feed edge, the shield from that edge's upper END.
    doc = FreeCAD.newDocument("jngate_fixed")
    dip = _line(doc, "Dipole", "Dipole", (0, 0, -500), (0, 0, -5), (0, 0, 5),
                (0, 0, 500))
    sh = _line(doc, "Shield", "Coax shield", (0, 0, 5), (-1000, 0, 5))
    ana, sol = _analysis(doc, [dip, sh], (dip, "Edge2"))
    lines, rep, txt = _product(nec, wd, "fixed", ana, sol)
    st = nec_end_states(txt)
    # Three wires end at (0, 0, 5 mm) — the feed edge, the upper arm and the
    # shield; the shield is the one whose other end is at x = -1 m.
    sh_tags = {t for t, _n, p1, p2, _r in gw_wires(lines)
               if -1.0 in (p1[0], p2[0])}
    sh_end = [k for k in tag_ending_at(lines, (0.0, 0.0, 0.005))
              if k[0] in sh_tags]
    cur = currents_by_tag(txt)
    check("corrected recipe: no junction note, {0} JOINS the shield (ends "
          "meet ends: both engines run it), and it carries current (over "
          "1e-3 of the feed edge's)".format(ENGINE),
          not rep.get("junctions") and len(sh_end) == 1
          and st.get(sh_end[0]) == "joined"
          and cur[sh_end[0][0]] > 1e-3 * max(cur.values()),
          "{0} {1} {2}; shield {3:.3g} A of {4:.3g} A".format(
              rep.get("junctions"), sh_end, st,
              cur.get(sh_end[0][0] if sh_end else 0, float("nan")),
              max(cur.values())))
    FreeCAD.closeDocument(doc.Name)

    # (c) A FREE TIP: a parasitic element beside the dipole touches nothing.
    doc = FreeCAD.newDocument("jngate_parasitic")
    dip = _line(doc, "Dipole", "Dipole", (0, 0, -500), (0, 0, 500))
    par = _line(doc, "Parasite", "Reflector", (300, 0, -520), (300, 0, 520))
    ana, sol = _analysis(doc, [dip, par], (dip, "Edge1"))
    lines, rep, txt = _product(nec, wd, "parasitic", ana, sol)
    st = nec_end_states(txt)
    check("parasitic element: no note, and {0} has all four ends free"
          .format(ENGINE),
          not rep.get("junctions") and sorted(st.values()) == ["free"] * 4,
          repr(st))
    FreeCAD.closeDocument(doc.Name)

    # (d) A T TOP HAT over perfect ground at 10 MHz: a 5 m vertical fed at
    # its base, and a 2 m top wire drawn as ONE edge whose centre is the
    # vertical's top. The top wire gets ceil(2 / 29.979 x spw) segments:
    # spw 40 -> 3 (odd, centre mid-segment), spw 50 -> 4 (even, centre a
    # boundary). The parity is read back from the deck, not assumed.
    for spw, odd in ((40, True), (50, False)):
        doc = FreeCAD.newDocument("jngate_tophat")
        vert = _line(doc, "Vertical", "Vertical", (0, 0, 0), (0, 0, 5000))
        hat = _line(doc, "Hat", "Top hat", (-1000, 0, 5000), (1000, 0, 5000))
        ana, sol = _analysis(doc, [vert, hat], (vert, "Edge1"), f1=9.5e6,
                             f2=10e6, spw=spw, ground=True)
        name = "tophat_{0}".format(spw)
        lines, rep, txt = _product(nec, wd, name, ana, sol)
        hat_n = [n for _t, n, p1, _p2, _r in gw_wires(lines)
                 if p1[0] == -1.0][0]
        top = [k for k in tag_ending_at(lines, (0.0, 0.0, 5.0))]
        base = tag_ending_at(lines, (0.0, 0.0, 0.0))
        notes = W.junction_notes(rep.get("junctions") or [])
        if odd:
            check("T top hat, {0} top-wire segments (odd): ONE note names "
                  "'Vertical' Edge1 inside 'Top hat' Edge1 with the vertex "
                  "fix, and the base gets no note".format(hat_n),
                  hat_n % 2 == 1 and len(notes) == 1
                  and _note_ok(notes[0], "'Vertical' Edge1",
                               "'Top hat' Edge1", (0.0, 0.0, 5000.0), lines)
                  and "make that point a vertex of 'Top hat' Edge1" in notes[0],
                  repr(notes)[:300])
            table_check(txt, "  ...nec2c leaves the vertical's top free and "
                        "its base is 'ground'",
                        lambda t: len(top) == 1 and len(base) == 1
                        and nec_end_states(t)[top[0]] == "free"
                        and nec_end_states(t)[base[0]] == "ground",
                        lambda t: repr(nec_end_states(t)))
        else:
            check("T top hat, {0} top-wire segments (even): the vertical's "
                  "top is on the top wire's middle boundary, and there is no "
                  "note".format(hat_n), hat_n % 2 == 0 and not notes,
                  repr(notes)[:300])
            table_check(txt, "  ...nec2c JOINS the vertical's top to that "
                        "boundary",
                        lambda t: len(top) == 1
                        and nec_end_states(t)[top[0]] == "joined",
                        lambda t: repr(nec_end_states(t)))
        FreeCAD.closeDocument(doc.Name)

    # (e) A STRAP FROM A CHOKE'S CENTRE: a dipole, a separate mast drawn with
    # a 100 mm choke edge carrying a lumped load, and a strap drawn from the
    # choke edge's centre. The strap's end is inside the LOAD's segment.
    from emstudio.objects import load as LD

    doc = FreeCAD.newDocument("jngate_choke")
    dip = _line(doc, "Dipole", "Dipole", (0, 0, -500), (0, 0, 500))
    mst = _line(doc, "Mast", "Mast", (300, 0, -1000), (300, 0, -50),
                (300, 0, 50), (300, 0, 1000))
    strap = _line(doc, "Strap", "Strap", (300, 0, 0), (600, 0, 0))
    ana, sol = _analysis(doc, [dip, mst, strap], (dip, "Edge1"))
    load = LD.makeLumpedLoad(doc, ana, references=[(mst, "Edge2")],
                             load_type="Parallel R-L-C")
    load.Label = "Choke"
    load.Resistance = "2000 Ohm"
    load.Inductance = "5e-6 H"
    load.Capacitance = "2e-12 F"
    doc.recompute()
    lines, rep, txt = _product(nec, wd, "choke", ana, sol)
    notes = W.junction_notes(rep.get("junctions") or [])
    strap_end = tag_ending_at(lines, (0.3, 0.0, 0.0))
    check("strap from a choke's centre: one note naming the LOAD 'Choke' "
          "and its fix",
          len(notes) == 1 and _note_ok(notes[0], "'Strap' Edge1",
                                       "'Mast' Edge2", (300.0, 0.0, 0.0), lines)
          and "That segment carries the load 'Choke'" in notes[0],
          repr(notes)[:300])
    table_check(txt, "  ...nec2c leaves the strap's end free",
                lambda t: len(strap_end) == 1
                and nec_end_states(t)[strap_end[0]] == "free",
                lambda t: repr(nec_end_states(t)))

    # (f) runner.run, the product path: the junction note is in the results
    # notes, FIRST — before the load's placement note, which it qualifies.
    res, err, started = _runner(ana, sol, os.path.join(wd, "run_choke"))
    if ENGINE == "nec2c":
        rn = (res.meta.get("notes") or []) if res is not None else []
        check("runner.run: meta['notes'] holds the junction note FIRST, then "
              "the load's note; meta['junctions'] holds the record",
              res is not None and len(notes) == 1 and len(rn) >= 2
              and rn[0] == notes[0] and rn[1].startswith("Load 'Choke'")
              and len(res.meta.get("junctions") or []) == 1,
              repr(rn if res is not None else err)[:240])
    else:
        _t_run_check("runner.run, the strap from the choke", err, started,
                     lines, ("'Strap' Edge1", "'Mast' Edge2"), notes[:1])
    FreeCAD.closeDocument(doc.Name)

    # (g) and a run with nothing to say says nothing: the corrected recipe
    # through runner.run has no junction record and no junction note.
    doc = FreeCAD.newDocument("jngate_fixed_run")
    dip = _line(doc, "Dipole", "Dipole", (0, 0, -500), (0, 0, -5), (0, 0, 5),
                (0, 0, 500))
    sh = _line(doc, "Shield", "Coax shield", (0, 0, 5), (-1000, 0, 5))
    ana, sol = _analysis(doc, [dip, sh], (dip, "Edge2"))
    res = nec2.run(ana, sol, workdir=os.path.join(wd, "run_fixed"))
    check("runner.run on the corrected recipe: no junction record, no note",
          "junctions" not in res.meta and not any(
              "is NOT connected to" in n for n in res.meta.get("notes") or []),
          repr(res.meta.get("notes"))[:200])
    FreeCAD.closeDocument(doc.Name)

    # (h) A GROUND-FED WHIP with a strap drawn from 40 mm up it: over a ground
    # plane the feed is the BASE segment (0 .. 90.9 mm of 11), so the strap
    # lands on the FEED — the note must say so. With the ground flag lost the
    # feed would be the centre segment and the note would give the vertex fix
    # (review: nothing tested the product's own ground flag).
    doc = FreeCAD.newDocument("jngate_groundstrap")
    whip = _line(doc, "Whip", "Whip", (0, 0, 0), (0, 0, 1000))
    strap = _line(doc, "Strap", "Strap", (0, 0, 40), (300, 0, 40))
    ana, sol = _analysis(doc, [whip, strap], (whip, "Edge1"), ground=True)
    lines, rep, txt = _product(nec, wd, "groundstrap", ana, sol)
    notes = W.junction_notes(rep.get("junctions") or [])
    se = tag_ending_at(lines, (0.0, 0.0, 0.04))
    check("ground-fed whip, strap from 40 mm up: ONE note giving the FEED fix "
          "(the base segment is the feed over ground), its numbers this "
          "file's own",
          len(notes) == 1 and _note_ok(notes[0], "'Strap' Edge1",
                                       "'Whip' Edge1", (0.0, 0.0, 40.0), lines)
          and "That segment carries the FEED" in notes[0], repr(notes)[:300])
    table_check(txt, "  ...nec2c leaves the strap's end free",
                lambda t: len(se) == 1 and nec_end_states(t)[se[0]] == "free",
                lambda t: repr(nec_end_states(t)))
    FreeCAD.closeDocument(doc.Name)

    # (i) THE ADVICE MUST NOT APPEAR WHERE IT DOES NOT APPLY: a strap ending
    # at 0.3 m on a centre-fed dipole lands in segment 9 of 11, not the feed;
    # a second strap ends in segment 1 of a choke edge whose load is on
    # segment 2. Both need the vertex fix; neither may be told to move the
    # feed or the load (review: only the cases where they DO apply were
    # tested). Strap A's far end has nine significant figures on purpose:
    # the deck keeps six, and the junction check must read the same six.
    doc = FreeCAD.newDocument("jngate_offcentre")
    dip = _line(doc, "Dipole", "Dipole", (0, 0, -500), (0, 0, 500))
    sa = _line(doc, "StrapA", "Strap A", (0, 0, 300), (123.456789, 0, 300))
    mst = _line(doc, "Mast", "Mast", (300, 0, -1000), (300, 0, -50),
                (300, 0, 50), (300, 0, 1000))
    sb = _line(doc, "StrapB", "Strap B", (300, 0, -40), (600, 0, -40))
    ana, sol = _analysis(doc, [dip, sa, mst, sb], (dip, "Edge1"))
    load = LD.makeLumpedLoad(doc, ana, references=[(mst, "Edge2")],
                             load_type="Parallel R-L-C")
    load.Label = "Choke"
    load.Resistance = "2000 Ohm"
    load.Inductance = "5e-6 H"
    load.Capacitance = "2e-12 F"
    doc.recompute()
    lines, rep, txt = _product(nec, wd, "offcentre", ana, sol)
    notes = W.junction_notes(rep.get("junctions") or [])
    na = [n for n in notes if n.startswith("'Strap A' Edge1")]
    nb = [n for n in notes if n.startswith("'Strap B' Edge1")]
    check("a strap on segment 9 of a centre-fed dipole: the VERTEX fix, not "
          "the feed's, with this file's numbers",
          len(notes) == 2 and len(na) == 1
          and _note_ok(na[0], "'Strap A' Edge1", "'Dipole' Edge1",
                       (0.0, 0.0, 300.0), lines)
          and "make that point a vertex of 'Dipole' Edge1" in na[0]
          and "FEED" not in na[0], repr(notes)[:300])
    check("a strap on segment 1 of a loaded choke edge (load on segment 2): "
          "the VERTEX fix, and the load is not named",
          len(nb) == 1 and _note_ok(nb[0], "'Strap B' Edge1", "'Mast' Edge2",
                                    (300.0, 0.0, -40.0), lines)
          and "make that point a vertex of 'Mast' Edge2" in nb[0]
          and "Choke" not in nb[0], repr(nb)[:300])
    FreeCAD.closeDocument(doc.Name)

    n_xyz = sum(n for n, _ok in XYZ_READS)
    check("the junction check reads every GW coordinate exactly as the card "
          "writes it ({0} coordinates in {1} product decks)".format(
              n_xyz, len(XYZ_READS)),
          len(XYZ_READS) == 8 and all(ok for _n, ok in XYZ_READS))
    check("every frozen deck was compared ({0} of {1})".format(
        len(COMPARED), len(FROZEN)), COMPARED == set(FROZEN) and FROZEN,
        "missing: {0}".format(sorted(set(FROZEN) - COMPARED)))


# ---------------------------------------------------------------------------
# the gate
# ---------------------------------------------------------------------------
def main():
    import FreeCAD

    import emstudio
    from emstudio.setup import solvers as solver_setup

    global ENGINE, PRODUCT_ENGINE
    print("tree under test: {0}".format(os.path.dirname(emstudio.__file__)))
    info = solver_setup.find_backend("nec2")
    if not info.found:
        # Asked for by hand, a missing solver is a FAILURE, not a skip.
        check("a NEC-2 engine is installed (nec2c or nec2++)", False,
              "not found")
        return _verdict()
    wd = tempfile.mkdtemp(prefix="emstudio_jngate_")
    nec = _Nec(info.path, wd)
    try:
        # Name the engine by what it PRINTS (a clean dipole, one run), and
        # take the product's own naming of the binary — by its exe hash —
        # which decides whether EMStudio refuses nec2++'s intersections
        # before the run (the measured build) or leaves them to nec2++.
        from emstudio.solvers import base
        txt = nec.run(_hand_deck([_w((0.0, 0.0, -0.5), (0.0, 0.0, 0.5),
                                      11)]))
        m = _BANNER.search(txt)
        ENGINE = m.group(1) if m else None
        PRODUCT_ENGINE = base.nec2_engine(info.path, info.version)
        print("engine under test: {0} — {1} (version {2!r}); the product "
              "names it {3!r}".format(ENGINE, info.path, info.version,
                                      PRODUCT_ENGINE))
        check("the engine is one this gate knows, named by its own output "
              "banner (nec2c or nec2++), and the product's naming agrees "
              "with it", ENGINE in EXPECTED_EXECUTED and (
                  (ENGINE == "nec2c") == (PRODUCT_ENGINE == "nec2c")),
              "banner {0!r}, product {1!r}".format(ENGINE, PRODUCT_ENGINE))
        if ENGINE not in EXPECTED_EXECUTED:
            return _verdict()
        _rule(nec)
        _geometry()
        _documents(nec, wd)
        _multiport(nec, wd)
    finally:
        for d in list(FreeCAD.listDocuments()):
            if d.startswith("jngate"):
                FreeCAD.closeDocument(d)
        shutil.rmtree(wd, ignore_errors=True)
    print("{0} runs: {1}".format(ENGINE or "engine", nec.n))
    # The run's size, pinned (a stable NAME; the numbers in the detail). In
    # the free tree the Array Designer's checks are the same sites, skipped.
    pro = _array_system() is not None
    want_x = EXPECTED_EXECUTED[ENGINE] - (0 if pro else PRO_ONLY[ENGINE])
    want_s = EXPECTED_SKIPPED[ENGINE] + (0 if pro else PRO_ONLY[ENGINE])
    want_n = EXPECTED_NEC_RUNS[ENGINE]
    check("every check executed or skipped with its reason, and every engine "
          "run made (EXPECTED_EXECUTED / EXPECTED_SKIPPED / "
          "EXPECTED_NEC_RUNS)",
          len(EXECUTED) + 1 == want_x and len(SKIPPED) == want_s
          and nec.n == want_n,
          "{0}, {1} tree: executed {2} of {3}, skipped {4} of {5}, engine "
          "runs {6} of {7}".format(ENGINE, "Pro" if pro else "free",
                                   len(EXECUTED) + 1, want_x, len(SKIPPED),
                                   want_s, nec.n, want_n))
    return _verdict()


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
        raise SystemExit("wire junction validation failed")
    sys.exit(0)
