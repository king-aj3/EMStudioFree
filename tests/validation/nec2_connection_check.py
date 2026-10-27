# SPDX-License-Identifier: LGPL-2.1-or-later
"""Validation gate: a wire connection NEC-2 cannot solve is refused BEFORE
nec2c starts, and a wire end drawn a hair off the ground plane is written ON
it.

WHY IT EXISTS. NEC-2 joins a segment end to the FIRST other segment end it
finds — in deck order, from the next segment on — within 1/1000 of its OWN
segment length, and a junction works only if those pointers close into a
ring. Two ends that nearly meet, one on a long segment and one on a short
one, are joined from one side only, and nec2c then exits 255 ("SEGMENT
CONNECTION ERROR", written only into its .out file, so the user read "nec2c
exited with code 255" over an EMPTY output tail) or never finishes, growing
memory without limit — which the runner's timeout could not stop. Over a
ground plane the same tolerance decides what is grounded, while EMStudio fed
any base within 1 mm of the ground as a base-fed monopole: a quarter-wave
whip drawn 0.15 mm up FLOATED in NEC-2, Zin 56.9 - j3614 ohm instead of
40.5 + j23.7, silently; and a 40 m vertical drawn 2 mm up is grounded by
NEC-2 but was fed at its centre (66.7 - j29.5 ohm instead of 34.6 - j15.6).
Measured 2026-10-18; record ``build-logs/nec2-connection-2026-10-18/``.

THE ANCHOR is nec2c itself, run by THIS file under a timeout and a memory
cap: its SEGMENTATION DATA I- / I+ columns for EVERY segment (not only the
wire ends) and, for a deck the product refuses, the proof that nec2c cannot
run it — exit 255 with its own error text in the .out file, or never
finishing.

1. **nec2c's connection table, on decks written here**: on every deck nec2c
   runs, ``writer.nec_connections`` equals its I- / I+ columns segment for
   segment and ``connection_problems`` finds nothing — snapped ends, a gap
   outside both tolerances, a near-miss inside both, a T onto a segment
   boundary, three ends at one point, booms at a mast boundary, grounded
   whips, a strap at a whip's base with the whip FIRST in the deck (the
   ground-order case), a 40 m vertical 2 mm up; and the junction note's
   joined / free / ground state of every wire end equals nec2c's (it was
   "joined" for that strap, where nec2c leaves it free). On every deck the
   product refuses, nec2c really fails, the way the product says: two ends
   joined from one side (both deck orders: exit 255), an end joined one-sidedly
   onto an interior segment boundary (both orders: never finishes) and the
   reverse (exit 255), the strap with the strap FIRST (never finishes), three
   ends with mixed tolerances (exit 255), a wire under the ground plane and
   one lying in it (exit 255, GEOMETRY DATA ERROR) — with the right kind, the
   right two wires, and a message naming both by name with the fix. A fixed-
   seed sweep of random decks agrees with nec2c on "refuse / run" every time
   and on the whole table wherever nec2c ran, and must contain enough of each
   outcome to mean something; a 300-wire deck checks the candidate grid at
   scale.
2. **The product end to end** (FreeCAD documents -> writer / runner /
   isolation): a near-miss document is refused by ``write_nec`` with a
   ConnectionModelError (a WireModelError) naming both edges by Label, the
   points in mm and the gap, and no deck is written; ``runner.run`` raises it
   without starting any solver process; the deck the writer WOULD have
   written (the check switched off) makes nec2c fail; the Isolation Matrix
   / Array Designer builder refuses it too (IsolationModelError). A whip
   under the ground plane and a wire lying in it are refused by name.
3. **The ground snap**: a fed whip drawn 0.3 mm up, or 0.3 mm under, is
   written at z = 0 and fed at its base — its deck is byte for byte the
   deck of the same whip drawn at 0, nec2c grounds it, and the deck written
   before this feature floats it (Zin far off) or exits 255; a 40 m vertical
   drawn 2 mm up is written at 0 and fed at its BASE, where the old deck fed
   its centre; coincident ends move together; the Isolation Matrix builder
   snaps and feeds the same way; each snap gives one run note through
   ``runner.run`` with its numbers. NOT moved, byte for byte the pre-feature
   deck: a base at exactly 0, one inside NEC-2's own tolerance, one 1.5 mm
   up (outside both rules, centre-fed and floating — consistent), an unfed
   long vertical 2 mm up (NEC-2 grounds it anyway), a wire lying 0.5 mm up,
   and any of it in free space.

4. **nec2++'s intersection refusal** (the engine EMStudio installs on
   Windows; record ``build-logs/nec2pp-tjoin-preempt-2026-10-20/``). nec2++
   2.3.4 stops on any wire that ENDS on another wire's interior, crosses it or
   runs inside it ("GEOMETRY DATA ERROR ... INTERSECTS WIRE ..."), where
   nec2c runs the deck — a T exactly onto a segment boundary, which nec2c
   joins, included. The product refuses those models BEFORE the run when the
   resolved engine is that MEASURED nec2++ build, in the user's names
   (``writer.nec2pp_card_intersections``, a transcription of nec2++'s own
   test). (a) THE ANCHOR is nec2++ itself: its verdicts, recorded on the
   Windows VM and frozen in ``data/nec2pp_intersections/`` (sha256-pinned) —
   726 decks of the connection-check record, then 437 near-case decks and
   the review round's 33, those two sets predicted BEFORE their run — must
   each be
   reproduced exactly: every refusal with nec2++'s own message (the same
   test, wire and tag numbers), every other deck passed; the tolerance
   edges are named (most from both sides: the clearances, the end-to-end
   skip's radius, the first and last midpoints, the radii added exactly,
   the pruning pad's oblique corner), and so are 12 searched decks on which
   a re-arrangement of the arithmetic would flip the verdict. Pure rule
   checks: the box pruning agrees with ALL pairs on every corpus deck and
   400 oblique near-misses, and the T message's clearance hint is enough at
   every angle.
   (b) The product, with the engine named from a binary
   (``base.nec2_engine``: by the executable's SHA-256 — a stand-in
   ``nec2++`` that hands the deck to nec2c is registered as the measured
   build; a byte-different one is an unmeasured nec2++, held to nec2c's
   rule; a ``nec2c`` that fails; one that sleeps past the time limit):
   ``write_nec`` / ``write_nec_farfield`` / ``build_wire_model`` refuse a T
   for nec2++ by Label with the point in mm and the vertex fix, write the
   deck byte for byte as before for nec2c (which joins that T),
   ``runner.run`` refuses before any process (and does not for an unmeasured
   nec2++), Run Solver's preflight shows it, the fix the message gives runs;
   the shipped Windows build's exe hash is a measured one; a crossing, an
   overlap and the forum shield (the FEED advice) get their own words, a T
   onto a fed edge anywhere is told to keep the feed (three edges) and the
   three-edge fix runs with the feed where it was; a zero-length deck wire
   is named as the cause; an edge running into itself gets no clearance
   hint; the Isolation Matrix and the Pro Array Designer refuse before any
   drive run (an array_system that fails to import is a FAIL, not a skip);
   and a run the engine FAILS or the time limit stops carries the junction
   notes beside its own words (not an aborted one).
   Measured on the VM (not run by this file — it needs nec2++ and Windows):
   the same product path through FreeCAD 1.1.3 with EMStudio's nec2++, on
   18 documents: refused on all 11 nec2++ refuses and ran all 7 it runs,
   the message equal to nec2++'s each time; an unmeasured copy of the same
   nec2++ was not pre-empted and its own refusal came with the notes.

5. **Wires drawn in the same place** (every engine; record
   ``build-logs/nec2-duplicate-wire-refusal-2026-10-20/``). A wire drawn
   twice — one edge in two materials, a copy left on top of the original,
   a line drawn twice — exits 0 in nec2c AND nec2++ with a meaningless
   answer (140 MHz, 21 segments): a 1 m dipole (66.7 - j24.8 ohm alone)
   reads 6.1e-11 - j0.00019, a Yagi with its reflector drawn twice a
   PLAUSIBLE 17.0 - j37.8 (20.0 - j6.0). The product refuses it before the
   run (``writer.duplicate_wires``, through ``check_connections``). (a) THE
   ANCHOR is nec2c, run here at 146 MHz: the copies (reversed, another
   segment count, another radius, three) exit 0 under 0.01 ohm; the
   duplicated reflector and a copy shifted along JUMP with the segmentation
   (11 / 21 / 41 segments) where the Yagi alone and the wire extended end
   to end settle — and each is refused; a parallel wire INSIDE the other's
   conductor, cut differently, jumps (refused) where the same wire touching
   it settles (not refused); cut ALIKE it settles too — into a near-short —
   and is refused all the same (settling is not what makes geometry
   legitimate); a 2-degree V settles and is not refused, a 0.1-degree one
   is neither refused nor settled (the band the docs name); two ARCS
   leaving a vertex at 1-5 degrees are not refused (the points where a
   curve is cut into chords are not wire ends), and nec2c settles on them.
   (b) The rule's limits by name, from both sides: inside the LARGER
   radius, strictly; an overlap longer than that radius; a copy whatever
   its length; wires that meet and PART (a V, a crossing, a T) not refused
   — until one ENDS still inside the other; a curve followed chord to chord
   (copied with other chords, a piece of it copied, a hairpin, a coil at a
   pitch under, at and over the radius); the deck's six figures, both ways.
   (c) The words for each kind, by Label — one line per pair of edges, a
   coil's length never more than the coil, the limit of six lines and the
   count of the rest. (d) The product: write_nec / write_nec_farfield /
   build_wire_model / runner.run (no process; nec2c AND nec2++ — nec2++
   runs exact copies itself) / Run Solver's preflight (no solid repair,
   with a solid in the analysis) / the Isolation Matrix / the Array
   Designer refuse; the deck written without the check exits 0 in nec2c
   near zero; two ports get the same words (not the old raw-key refusal);
   part 4's overlap is refused for every engine, this refusal first; an arc
   copied in another material is ONE line; legitimate documents (touching
   wires, a V, a curved fan) are written byte for byte as with the check
   off. Measured on the VM (not run by this file): the same 863 decks on
   nec2++ 2.3.4 — exact copies exit 0 there too, most overlaps nec2++
   refuses itself — and the product path under FreeCAD 1.1.3 refused the
   five duplicate documents with no process started and ran the two
   legitimate ones.

BOTH ENGINES (2026-10-20). ``find_backend("nec2")`` hands this gate nec2++
2.3.4 on Windows (EMStudio's one-click install), and until 2026-10-20 it
could not pass there. Measured on the Windows VM under FreeCAD 1.1.3: nec2++
exits 1, not 255, for every error, so each failure came back "other 1"; it
refuses the T and boom decks part 1 expects to run; the helix's frozen deck
differed in the last bits of seven near-zero numbers; and part 3 stopped
with a traceback when runner.run refused a T (exit 1, after 120 ok lines
and 23 FAIL).
The engine is now named by its OWN output banner (a probe run), and the
product's naming of the same binary (``base.nec2_engine``) is read beside it:

* ``_Nec.run`` tells each engine's failure by its own words (nec2c: exit 255
  and the .out file; nec2++: exit 1 and stderr), and names two outcomes of
  nec2++'s own: "intersects" (its refusal of intersecting wires, the message
  kept) and "crash" (an access violation — on SOME decks where nec2c loops;
  on others nec2++ loops too and the timeout stops it, see
  WIN_ACCESS_VIOLATION); nec2++'s own "Out of Memory" (a host that cannot
  give it what those decks grow to) is "never", as nec2c's memory cap is;
* a deck nec2++ refuses as intersecting is CHECKED as that refusal, with the
  message the product's nec2++ rule predicts for that very deck; what reads
  nec2c's tables off it is skipped, the line saying why (one check: the
  300-wire deck's table); a deck the product refuses must fail on nec2++ as
  well — refused with the predicted message, or one of its own failures
  where nothing is predicted; the sweeps judge the product against the rule
  of the engine that ran (nec2c's connection rule plus nec2++'s
  intersections), with floors measured on that engine;
* runner.run on a T is checked per engine: refused before any solver
  process for EMStudio's measured nec2++ build, and — no nec2c exists
  there — the nec2c half through a failing stand-in named nec2c (Windows
  stand-ins are .cmd files): not refused, a process started. For a nec2++
  the product does NOT know as its measured build the check is that it is
  not pre-empted and nec2++'s own refusal comes back with the junction
  notes — a branch run only with the measured binary under an unregistered
  hash (so it gates the PRODUCT's no-pre-emption path; the review round's
  mutant that drops the notes fails it). A genuinely different nec2++ — a
  necpp build from source, which EMStudio's macOS hint offers — has never
  run this gate: its refusal text is held to 2.3.4's, and a POSIX nec2++'s
  crash (exit 11) or allocation failure (exit 1, "Unknown exception") —
  both read from necpp's source, never run here — would read as "other",
  so expect it red there, not green;
* the frozen pre-feature decks are compared byte for byte except a number
  under 1e-12 m on BOTH sides (float noise on an axis: DECK_NOISE_M), which
  the check line counts — and the one EX card the 2026-10-26 ruling ("Feed
  it at its foot") moved in the fed helix drawn from z = 0 (FEED_MOVED:
  exactly that line, exactly to the foot chord).
The run's size is pinned per engine (EXPECTED_EXECUTED, EXPECTED_SKIPPED,
EXPECTED_NEC_RUNS; PRO_ONLY for the free tree), so a part that stops early
or a check that turns into a skip fails. Measured: green on both engines,
the same NUMBER of checks — 23 of them nec2++'s own claim in place of
nec2c's (listed at EXPECTED_EXECUTED); record
``build-logs/nec2-gates-on-nec2pp-2026-10-20/``.
Mutation-tested there: 5 mutations on Linux (the banner unread, a run count
off, a part stopped, and two in the PRODUCT — nec2++'s refusal applied to an
engine named nec2c, and every chord point taken for a drawn vertex, which
let the ground snap pull a curve's vertex onto the plane: the frozen-deck
comparison, float-noise allowance and all, caught it), 1 in a free-like tree
(PRO_ONLY off) and 11 on the Windows VM (nec2++: its failures read with
nec2c's exit code; its crash not recognised; no float-noise allowance; its
refusal read as a run; a skip count off; and in the PRODUCT: the refusal for
an engine named nec2c, nec2++'s message naming the wires the other way
round, the midpoint named at the wrong end, Run Solver judging the deck for
no engine, the shipped build unregistered, a nec2++ known only by its name
pre-empted). One more, the random sweep with every end exactly at the hub,
SURVIVED — rightly: ends of mixed segment lengths at one point are the
one-sided case itself, so the sweep still refuses and loops (its nec2++
floor is failed by the unrecognised crash instead).
REVIEW ROUND (same day, three reviewers), on the VM: a second, nec2++-only
copy of the geometry rule in _Nec.run hid a mutation — nec2++'s failures
read with nec2c's exit code left every "(geometry)" line green — and was
removed; that mutation now fails them. Also caught by name: I- / I+ read
swapped (20 checks on nec2++), a run the timeout stopped read as a
finished one, and the unmeasured branch with the product's junction notes
dropped (the shipped build unregistered) — a branch until then only seen
green. Measured there too: nec2++'s memory on this gate's decks (each deck
it crashes on commits 16.8 GiB first; each it never finishes 4.9 GiB by the
timeout) and, under a per-process cap, its "Out of Memory" exit — now read
as "never", like nec2c's memory cap: the whole gate GREEN under a 3 GiB
per-process cap (a smaller host, simulated with a Job Object) and RED with
that rule removed. Record ``review/`` in that build-log.

Run:  freecadcmd tests/run_gate.py tests/validation/nec2_connection_check.py
Pass: exit 0 and 'NEC2 CONNECTION GATE PASSED' (with the engine and counts).
Under 1.1.x use ``tests/run_pro_freecad.sh`` (its header says how to run a
gate through run_gate.py there); on Windows (nec2++) ``python
tests/run_pro_freecad.py tests/run_gate.py
tests/validation/nec2_connection_check.py``.
"""

import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

try:
    import resource
except ImportError:                     # Windows: the timeout alone limits it
    resource = None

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
#: "nec2c", "nec2++" for the nec2++ build EMStudio measured, whose
#: intersection refusal it gives before the run, or base.NEC2PP_UNMEASURED).
ENGINE = None
PRODUCT_ENGINE = None
#: The engine's version line as find_backend probed it ("nec2c 1.3.1",
#: "nec2++ 2.3.4 [...]"): what a resolved SolverInfo carries, so a check
#: that hands the product "the engine on this machine" hands it as found.
ENGINE_VERSION = ""

#: What one run of this gate does, per engine (its banner): checks EXECUTED
#: (ok or FAIL), checks SKIPPED with a printed reason, and engine processes
#: started by THIS file's _Nec (the product's own runs are not counted). The
#: figures are the PRO tree's; in the free tree the Array Designer is absent
#: and PRO_ONLY[engine] of the executed checks are the same sites, skipped.
#: nec2++ refuses a deck with a wire ENDING on another's interior or
#: crossing it, where nec2c runs it: on nec2++ such a deck is checked as a
#: refusal with the message the product's nec2++ rule predicts, and what
#: reads nec2c's tables off it is skipped (each line says why). A check that
#: needs nec2c ITSELF (no nec2c exists where nec2++ is the engine) checks
#: the product's half instead, through a stand-in named nec2c. Measured
#: 2026-10-20 (nec2c 1.3.1 on Linux, nec2++ 2.3.4 on the Windows VM):
#: the same NUMBER of checks, 327, runs on both — but not the same checks.
#: On nec2++ 23 of them make nec2++'s own claim in place of nec2c's
#: (compared by name, engine names and numbers masked — review round,
#: build-logs/nec2-gates-on-nec2pp-2026-10-20/review/): 12 refused hand
#: decks accept any nec2++ failure, or its predicted refusal, where nec2c
#: must fail its own way; the T, the two booms and the 300-wire deck are
#: checked as nec2++'s refusal where nec2c runs them and reads its table;
#: three runner.run checks are the pre-emption and the nec2c stand-in in
#: place of real nec2c runs; the random sweeps judge against nec2++'s rule
#: with floors measured on it (three checks); and two physics checks —
#: the 250 mm overlap's answer "jumps with the segmentation", two arcs
#: "settle" — become nec2++'s own refusal of those decks with the
#: predicted message (the arcs still NOT refused by the product). (Three
#: more differ only in wording: the helix decks' float-noise count.)
#: nec2++ adds ONE skip (the 300-wire deck's segmentation table, which it
#: never prints — it refuses the deck) and makes TWO fewer runs (it refuses
#: the 250 mm overlap's first segmentation, so the spread test stops
#: there). Change only together with a check or a run added or removed —
#: the docs quote these numbers, and capability_counts holds the doc to
#: them.
EXPECTED_EXECUTED = {"nec2c": 327, "nec2++": 327}
EXPECTED_SKIPPED = {"nec2c": 0, "nec2++": 1}
EXPECTED_NEC_RUNS = {"nec2c": 265, "nec2++": 263}
PRO_ONLY = {"nec2c": 3, "nec2++": 3}

#: The exit status Windows gives a process that died of an access violation
#: (0xC0000005 — unsigned, as Python reports it there; the signed form too).
#: nec2++ dies that way after ~18 s on SOME decks where nec2c loops forever
#: (10 decks measured on the VM 2026-10-18, build-logs/nec2-connection-
#: 2026-10-18/nec2pp/; in this gate's own run on 2026-10-20, one hand deck
#: and the 4 over-ground sweep decks that crash). On others it loops as
#: nec2c does (that day: one hand deck — the strap 0.15 mm from a chord
#: vertex — and one deck of the 120-deck random sweep), and on Windows
#: only the timeout stops it: there is no memory cap to set there (see
#: _Nec.run). Measured
#: on nec2++ 2.3.4 for Windows only — a POSIX nec2++ turns SIGSEGV into
#: exit(11) (necpp's own handler), which this file has never seen.
WIN_ACCESS_VIOLATION = (0xC0000005, 0xC0000005 - 2 ** 32)

#: A deck this file expects nec2c NOT to finish loops forever growing memory
#: (measured ~30 MB/s): the cap ends it in seconds ("A memory allocation
#: request has failed"), the timeout where a cap is not enforced.
NEC_TIMEOUT_S = 30
NEC_MEM_BYTES = 512 * 1024 * 1024

#: Set by the capture run that froze the decks below; not for normal use.
CAPTURE = os.environ.get("NEC2CONN_CAPTURE")

#: The frozen decks: what the writer wrote for this file's documents BEFORE
#: the connection check and the ground snap existed — captured 2026-10-18 by
#: running the writer of the tree as it stood just before them (the
#: wire-junction note in place) on these same documents, under freecadcmd.
#: The "_old" decks are the before-state of the documents the snap now
#: changes, run through nec2c to show what the snap fixes.
FROZEN = {
    "arc_u_0p3": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,1,0.5,0,0.5003,0.499013,0,0.468905,0.001
GW 2,1,0.499013,0,0.468905,0.496057,0,0.437633,0.001
GW 3,1,0.496057,0,0.437633,0.491144,0,0.406609,0.001
GW 4,1,0.491144,0,0.406609,0.484292,0,0.375955,0.001
GW 5,1,0.484292,0,0.375955,0.475528,0,0.345792,0.001
GW 6,1,0.475528,0,0.345792,0.464888,0,0.316238,0.001
GW 7,1,0.464888,0,0.316238,0.452414,0,0.28741,0.001
GW 8,1,0.452414,0,0.28741,0.438153,0,0.259423,0.001
GW 9,1,0.438153,0,0.259423,0.422164,0,0.232387,0.001
GW 10,1,0.422164,0,0.232387,0.404508,0,0.206407,0.001
GW 11,1,0.404508,0,0.206407,0.385257,0,0.181588,0.001
GW 12,1,0.385257,0,0.181588,0.364484,0,0.158026,0.001
GW 13,1,0.364484,0,0.158026,0.342274,0,0.135816,0.001
GW 14,1,0.342274,0,0.135816,0.318712,0,0.115043,0.001
GW 15,1,0.318712,0,0.115043,0.293893,0,0.0957915,0.001
GW 16,1,0.293893,0,0.0957915,0.267913,0,0.078136,0.001
GW 17,1,0.267913,0,0.078136,0.240877,0,0.0621467,0.001
GW 18,1,0.240877,0,0.0621467,0.21289,0,0.0478865,0.001
GW 19,1,0.21289,0,0.0478865,0.184062,0,0.0354118,0.001
GW 20,1,0.184062,0,0.0354118,0.154508,0,0.0247717,0.001
GW 21,1,0.154508,0,0.0247717,0.124345,0,0.0160084,0.001
GW 22,1,0.124345,0,0.0160084,0.0936907,0,0.00915637,0.001
GW 23,1,0.0936907,0,0.00915637,0.0626666,0,0.00424265,0.001
GW 24,1,0.0626666,0,0.00424265,0.0313953,0,0.00128664,0.001
GW 25,1,0.0313953,0,0.00128664,-3.02451e-16,0,0.0003,0.001
GW 26,1,-3.02451e-16,0,0.0003,-0.0313953,0,0.00128664,0.001
GW 27,1,-0.0313953,0,0.00128664,-0.0626666,0,0.00424265,0.001
GW 28,1,-0.0626666,0,0.00424265,-0.0936907,0,0.00915637,0.001
GW 29,1,-0.0936907,0,0.00915637,-0.124345,0,0.0160084,0.001
GW 30,1,-0.124345,0,0.0160084,-0.154508,0,0.0247717,0.001
GW 31,1,-0.154508,0,0.0247717,-0.184062,0,0.0354118,0.001
GW 32,1,-0.184062,0,0.0354118,-0.21289,0,0.0478865,0.001
GW 33,1,-0.21289,0,0.0478865,-0.240877,0,0.0621467,0.001
GW 34,1,-0.240877,0,0.0621467,-0.267913,0,0.078136,0.001
GW 35,1,-0.267913,0,0.078136,-0.293893,0,0.0957915,0.001
GW 36,1,-0.293893,0,0.0957915,-0.318712,0,0.115043,0.001
GW 37,1,-0.318712,0,0.115043,-0.342274,0,0.135816,0.001
GW 38,1,-0.342274,0,0.135816,-0.364484,0,0.158026,0.001
GW 39,1,-0.364484,0,0.158026,-0.385257,0,0.181588,0.001
GW 40,1,-0.385257,0,0.181588,-0.404508,0,0.206407,0.001
GW 41,1,-0.404508,0,0.206407,-0.422164,0,0.232387,0.001
GW 42,1,-0.422164,0,0.232387,-0.438153,0,0.259423,0.001
GW 43,1,-0.438153,0,0.259423,-0.452414,0,0.28741,0.001
GW 44,1,-0.452414,0,0.28741,-0.464888,0,0.316238,0.001
GW 45,1,-0.464888,0,0.316238,-0.475528,0,0.345792,0.001
GW 46,1,-0.475528,0,0.345792,-0.484292,0,0.375955,0.001
GW 47,1,-0.484292,0,0.375955,-0.491144,0,0.406609,0.001
GW 48,1,-0.491144,0,0.406609,-0.496057,0,0.437633,0.001
GW 49,1,-0.496057,0,0.437633,-0.499013,0,0.468905,0.001
GW 50,1,-0.499013,0,0.468905,-0.5,0,0.5003,0.001
GE 1
GN 1
EX 0,25,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "helix_0": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,1,0.05,1.42109e-17,-2.22045e-19,0.0490937,0.00947698,0.000151749,0.001
GW 2,1,0.0490937,0.00947698,0.000151749,0.0464075,0.0186103,0.000303497,0.001
GW 3,1,0.0464075,0.0186103,0.000303497,0.0420389,0.027069,0.000455245,0.001
GW 4,1,0.0420389,0.027069,0.000455245,0.0361462,0.0345464,0.000606994,0.001
GW 5,1,0.0361462,0.0345464,0.000606994,0.0289431,0.0407713,0.000758742,0.001
GW 6,1,0.0289431,0.0407713,0.000758742,0.0206907,0.0455181,0.00091049,0.001
GW 7,1,0.0206907,0.0455181,0.00091049,0.0116882,0.0486147,0.00106224,0.001
GW 8,1,0.0116882,0.0486147,0.00106224,0.002262,0.0499488,0.00121399,0.001
GW 9,1,0.002262,0.0499488,0.00121399,-0.00724624,0.0494721,0.00136574,0.001
GW 10,1,-0.00724624,0.0494721,0.00136574,-0.0164918,0.0472019,0.00151748,0.001
GW 11,1,-0.0164918,0.0472019,0.00151748,-0.0251394,0.0432205,0.00166923,0.001
GW 12,1,-0.0251394,0.0432205,0.00166923,-0.0328757,0.0376721,0.00182098,0.001
GW 13,1,-0.0328757,0.0376721,0.00182098,-0.0394201,0.030758,0.00197273,0.001
GW 14,1,-0.0394201,0.030758,0.00197273,-0.0445354,0.0227288,0.00212448,0.001
GW 15,1,-0.0445354,0.0227288,0.00212448,-0.0480361,0.0138756,0.00227622,0.001
GW 16,1,-0.0480361,0.0138756,0.00227622,-0.0497953,0.00451941,0.00242797,0.001
GW 17,1,-0.0497953,0.00451941,0.00242797,-0.0497493,-0.00500066,0.00257972,0.001
GW 18,1,-0.0497493,-0.00500066,0.00257972,-0.0478997,-0.0143394,0.00273147,0.001
GW 19,1,-0.0478997,-0.0143394,0.00273147,-0.0443135,-0.0231584,0.00288322,0.001
GW 20,1,-0.0443135,-0.0231584,0.00288322,-0.0391209,-0.0311377,0.00303497,0.001
GW 21,1,-0.0391209,-0.0311377,0.00303497,-0.0325099,-0.0379882,0.00318671,0.001
GW 22,1,-0.0325099,-0.0379882,0.00318671,-0.0247204,-0.0434615,0.00333846,0.001
GW 23,1,-0.0247204,-0.0434615,0.00333846,-0.0160346,-0.0473592,0.00349021,0.001
GW 24,1,-0.0160346,-0.0473592,0.00349021,-0.00676756,-0.0495399,0.00364196,0.001
GW 25,1,-0.00676756,-0.0495399,0.00364196,1.10134e-16,-0.05,0.00375,0.001
GW 26,1,1.10134e-16,-0.05,0.00375,0.00947698,-0.0490937,0.00390175,0.001
GW 27,1,0.00947698,-0.0490937,0.00390175,0.0186103,-0.0464075,0.0040535,0.001
GW 28,1,0.0186103,-0.0464075,0.0040535,0.027069,-0.0420389,0.00420525,0.001
GW 29,1,0.027069,-0.0420389,0.00420525,0.0345464,-0.0361462,0.00435699,0.001
GW 30,1,0.0345464,-0.0361462,0.00435699,0.0407713,-0.0289431,0.00450874,0.001
GW 31,1,0.0407713,-0.0289431,0.00450874,0.0455181,-0.0206907,0.00466049,0.001
GW 32,1,0.0455181,-0.0206907,0.00466049,0.0486147,-0.0116882,0.00481224,0.001
GW 33,1,0.0486147,-0.0116882,0.00481224,0.0499488,-0.002262,0.00496399,0.001
GW 34,1,0.0499488,-0.002262,0.00496399,0.0494721,0.00724624,0.00511574,0.001
GW 35,1,0.0494721,0.00724624,0.00511574,0.0472019,0.0164918,0.00526748,0.001
GW 36,1,0.0472019,0.0164918,0.00526748,0.0432205,0.0251394,0.00541923,0.001
GW 37,1,0.0432205,0.0251394,0.00541923,0.0376721,0.0328757,0.00557098,0.001
GW 38,1,0.0376721,0.0328757,0.00557098,0.030758,0.0394201,0.00572273,0.001
GW 39,1,0.030758,0.0394201,0.00572273,0.0227288,0.0445354,0.00587448,0.001
GW 40,1,0.0227288,0.0445354,0.00587448,0.0138756,0.0480361,0.00602622,0.001
GW 41,1,0.0138756,0.0480361,0.00602622,0.00451941,0.0497953,0.00617797,0.001
GW 42,1,0.00451941,0.0497953,0.00617797,-0.00500066,0.0497493,0.00632972,0.001
GW 43,1,-0.00500066,0.0497493,0.00632972,-0.0143394,0.0478997,0.00648147,0.001
GW 44,1,-0.0143394,0.0478997,0.00648147,-0.0231584,0.0443135,0.00663322,0.001
GW 45,1,-0.0231584,0.0443135,0.00663322,-0.0311377,0.0391209,0.00678497,0.001
GW 46,1,-0.0311377,0.0391209,0.00678497,-0.0379882,0.0325099,0.00693671,0.001
GW 47,1,-0.0379882,0.0325099,0.00693671,-0.0434615,0.0247204,0.00708846,0.001
GW 48,1,-0.0434615,0.0247204,0.00708846,-0.0473592,0.0160346,0.00724021,0.001
GW 49,1,-0.0473592,0.0160346,0.00724021,-0.0495399,0.00676756,0.00739196,0.001
GW 50,1,-0.0495399,0.00676756,0.00739196,-0.05,3.73035e-16,0.0075,0.001
GW 51,1,-0.05,3.73035e-16,0.0075,-0.0490937,-0.00947698,0.00765175,0.001
GW 52,1,-0.0490937,-0.00947698,0.00765175,-0.0464075,-0.0186103,0.0078035,0.001
GW 53,1,-0.0464075,-0.0186103,0.0078035,-0.0420389,-0.027069,0.00795525,0.001
GW 54,1,-0.0420389,-0.027069,0.00795525,-0.0361462,-0.0345464,0.00810699,0.001
GW 55,1,-0.0361462,-0.0345464,0.00810699,-0.0289431,-0.0407713,0.00825874,0.001
GW 56,1,-0.0289431,-0.0407713,0.00825874,-0.0206907,-0.0455181,0.00841049,0.001
GW 57,1,-0.0206907,-0.0455181,0.00841049,-0.0116882,-0.0486147,0.00856224,0.001
GW 58,1,-0.0116882,-0.0486147,0.00856224,-0.002262,-0.0499488,0.00871399,0.001
GW 59,1,-0.002262,-0.0499488,0.00871399,0.00724624,-0.0494721,0.00886574,0.001
GW 60,1,0.00724624,-0.0494721,0.00886574,0.0164918,-0.0472019,0.00901748,0.001
GW 61,1,0.0164918,-0.0472019,0.00901748,0.0251394,-0.0432205,0.00916923,0.001
GW 62,1,0.0251394,-0.0432205,0.00916923,0.0328757,-0.0376721,0.00932098,0.001
GW 63,1,0.0328757,-0.0376721,0.00932098,0.0394201,-0.030758,0.00947273,0.001
GW 64,1,0.0394201,-0.030758,0.00947273,0.0445354,-0.0227288,0.00962448,0.001
GW 65,1,0.0445354,-0.0227288,0.00962448,0.0480361,-0.0138756,0.00977622,0.001
GW 66,1,0.0480361,-0.0138756,0.00977622,0.0497953,-0.00451941,0.00992797,0.001
GW 67,1,0.0497953,-0.00451941,0.00992797,0.0497493,0.00500066,0.0100797,0.001
GW 68,1,0.0497493,0.00500066,0.0100797,0.0478997,0.0143394,0.0102315,0.001
GW 69,1,0.0478997,0.0143394,0.0102315,0.0443135,0.0231584,0.0103832,0.001
GW 70,1,0.0443135,0.0231584,0.0103832,0.0391209,0.0311377,0.010535,0.001
GW 71,1,0.0391209,0.0311377,0.010535,0.0325099,0.0379882,0.0106867,0.001
GW 72,1,0.0325099,0.0379882,0.0106867,0.0247204,0.0434615,0.0108385,0.001
GW 73,1,0.0247204,0.0434615,0.0108385,0.0160346,0.0473592,0.0109902,0.001
GW 74,1,0.0160346,0.0473592,0.0109902,0.00676756,0.0495399,0.011142,0.001
GW 75,1,0.00676756,0.0495399,0.011142,3.51719e-16,0.05,0.01125,0.001
GW 76,1,3.51719e-16,0.05,0.01125,-0.00947698,0.0490937,0.0114017,0.001
GW 77,1,-0.00947698,0.0490937,0.0114017,-0.0186103,0.0464075,0.0115535,0.001
GW 78,1,-0.0186103,0.0464075,0.0115535,-0.027069,0.0420389,0.0117052,0.001
GW 79,1,-0.027069,0.0420389,0.0117052,-0.0345464,0.0361462,0.011857,0.001
GW 80,1,-0.0345464,0.0361462,0.011857,-0.0407713,0.0289431,0.0120087,0.001
GW 81,1,-0.0407713,0.0289431,0.0120087,-0.0455181,0.0206907,0.0121605,0.001
GW 82,1,-0.0455181,0.0206907,0.0121605,-0.0486147,0.0116882,0.0123122,0.001
GW 83,1,-0.0486147,0.0116882,0.0123122,-0.0499488,0.002262,0.012464,0.001
GW 84,1,-0.0499488,0.002262,0.012464,-0.0494721,-0.00724624,0.0126157,0.001
GW 85,1,-0.0494721,-0.00724624,0.0126157,-0.0472019,-0.0164918,0.0127675,0.001
GW 86,1,-0.0472019,-0.0164918,0.0127675,-0.0432205,-0.0251394,0.0129192,0.001
GW 87,1,-0.0432205,-0.0251394,0.0129192,-0.0376721,-0.0328757,0.013071,0.001
GW 88,1,-0.0376721,-0.0328757,0.013071,-0.030758,-0.0394201,0.0132227,0.001
GW 89,1,-0.030758,-0.0394201,0.0132227,-0.0227288,-0.0445354,0.0133745,0.001
GW 90,1,-0.0227288,-0.0445354,0.0133745,-0.0138756,-0.0480361,0.0135262,0.001
GW 91,1,-0.0138756,-0.0480361,0.0135262,-0.00451941,-0.0497953,0.013678,0.001
GW 92,1,-0.00451941,-0.0497953,0.013678,0.00500066,-0.0497493,0.0138297,0.001
GW 93,1,0.00500066,-0.0497493,0.0138297,0.0143394,-0.0478997,0.0139815,0.001
GW 94,1,0.0143394,-0.0478997,0.0139815,0.0231584,-0.0443135,0.0141332,0.001
GW 95,1,0.0231584,-0.0443135,0.0141332,0.0311377,-0.0391209,0.014285,0.001
GW 96,1,0.0311377,-0.0391209,0.014285,0.0379882,-0.0325099,0.0144367,0.001
GW 97,1,0.0379882,-0.0325099,0.0144367,0.0434615,-0.0247204,0.0145885,0.001
GW 98,1,0.0434615,-0.0247204,0.0145885,0.0473592,-0.0160346,0.0147402,0.001
GW 99,1,0.0473592,-0.0160346,0.0147402,0.0495399,-0.00676756,0.014892,0.001
GW 100,1,0.0495399,-0.00676756,0.014892,0.05,-2.0961e-16,0.015,0.001
GE 1
GN 1
EX 0,50,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "helix_up_0p3": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,1,0.05,1.42109e-17,0.0003,0.0490937,0.00947698,0.000451749,0.001
GW 2,1,0.0490937,0.00947698,0.000451749,0.0464075,0.0186103,0.000603497,0.001
GW 3,1,0.0464075,0.0186103,0.000603497,0.0420389,0.027069,0.000755245,0.001
GW 4,1,0.0420389,0.027069,0.000755245,0.0361462,0.0345464,0.000906994,0.001
GW 5,1,0.0361462,0.0345464,0.000906994,0.0289431,0.0407713,0.00105874,0.001
GW 6,1,0.0289431,0.0407713,0.00105874,0.0206907,0.0455181,0.00121049,0.001
GW 7,1,0.0206907,0.0455181,0.00121049,0.0116882,0.0486147,0.00136224,0.001
GW 8,1,0.0116882,0.0486147,0.00136224,0.002262,0.0499488,0.00151399,0.001
GW 9,1,0.002262,0.0499488,0.00151399,-0.00724624,0.0494721,0.00166574,0.001
GW 10,1,-0.00724624,0.0494721,0.00166574,-0.0164918,0.0472019,0.00181748,0.001
GW 11,1,-0.0164918,0.0472019,0.00181748,-0.0251394,0.0432205,0.00196923,0.001
GW 12,1,-0.0251394,0.0432205,0.00196923,-0.0328757,0.0376721,0.00212098,0.001
GW 13,1,-0.0328757,0.0376721,0.00212098,-0.0394201,0.030758,0.00227273,0.001
GW 14,1,-0.0394201,0.030758,0.00227273,-0.0445354,0.0227288,0.00242448,0.001
GW 15,1,-0.0445354,0.0227288,0.00242448,-0.0480361,0.0138756,0.00257622,0.001
GW 16,1,-0.0480361,0.0138756,0.00257622,-0.0497953,0.00451941,0.00272797,0.001
GW 17,1,-0.0497953,0.00451941,0.00272797,-0.0497493,-0.00500066,0.00287972,0.001
GW 18,1,-0.0497493,-0.00500066,0.00287972,-0.0478997,-0.0143394,0.00303147,0.001
GW 19,1,-0.0478997,-0.0143394,0.00303147,-0.0443135,-0.0231584,0.00318322,0.001
GW 20,1,-0.0443135,-0.0231584,0.00318322,-0.0391209,-0.0311377,0.00333497,0.001
GW 21,1,-0.0391209,-0.0311377,0.00333497,-0.0325099,-0.0379882,0.00348671,0.001
GW 22,1,-0.0325099,-0.0379882,0.00348671,-0.0247204,-0.0434615,0.00363846,0.001
GW 23,1,-0.0247204,-0.0434615,0.00363846,-0.0160346,-0.0473592,0.00379021,0.001
GW 24,1,-0.0160346,-0.0473592,0.00379021,-0.00676756,-0.0495399,0.00394196,0.001
GW 25,1,-0.00676756,-0.0495399,0.00394196,1.10134e-16,-0.05,0.00405,0.001
GW 26,1,1.10134e-16,-0.05,0.00405,0.00947698,-0.0490937,0.00420175,0.001
GW 27,1,0.00947698,-0.0490937,0.00420175,0.0186103,-0.0464075,0.0043535,0.001
GW 28,1,0.0186103,-0.0464075,0.0043535,0.027069,-0.0420389,0.00450525,0.001
GW 29,1,0.027069,-0.0420389,0.00450525,0.0345464,-0.0361462,0.00465699,0.001
GW 30,1,0.0345464,-0.0361462,0.00465699,0.0407713,-0.0289431,0.00480874,0.001
GW 31,1,0.0407713,-0.0289431,0.00480874,0.0455181,-0.0206907,0.00496049,0.001
GW 32,1,0.0455181,-0.0206907,0.00496049,0.0486147,-0.0116882,0.00511224,0.001
GW 33,1,0.0486147,-0.0116882,0.00511224,0.0499488,-0.002262,0.00526399,0.001
GW 34,1,0.0499488,-0.002262,0.00526399,0.0494721,0.00724624,0.00541574,0.001
GW 35,1,0.0494721,0.00724624,0.00541574,0.0472019,0.0164918,0.00556748,0.001
GW 36,1,0.0472019,0.0164918,0.00556748,0.0432205,0.0251394,0.00571923,0.001
GW 37,1,0.0432205,0.0251394,0.00571923,0.0376721,0.0328757,0.00587098,0.001
GW 38,1,0.0376721,0.0328757,0.00587098,0.030758,0.0394201,0.00602273,0.001
GW 39,1,0.030758,0.0394201,0.00602273,0.0227288,0.0445354,0.00617448,0.001
GW 40,1,0.0227288,0.0445354,0.00617448,0.0138756,0.0480361,0.00632622,0.001
GW 41,1,0.0138756,0.0480361,0.00632622,0.00451941,0.0497953,0.00647797,0.001
GW 42,1,0.00451941,0.0497953,0.00647797,-0.00500066,0.0497493,0.00662972,0.001
GW 43,1,-0.00500066,0.0497493,0.00662972,-0.0143394,0.0478997,0.00678147,0.001
GW 44,1,-0.0143394,0.0478997,0.00678147,-0.0231584,0.0443135,0.00693322,0.001
GW 45,1,-0.0231584,0.0443135,0.00693322,-0.0311377,0.0391209,0.00708497,0.001
GW 46,1,-0.0311377,0.0391209,0.00708497,-0.0379882,0.0325099,0.00723671,0.001
GW 47,1,-0.0379882,0.0325099,0.00723671,-0.0434615,0.0247204,0.00738846,0.001
GW 48,1,-0.0434615,0.0247204,0.00738846,-0.0473592,0.0160346,0.00754021,0.001
GW 49,1,-0.0473592,0.0160346,0.00754021,-0.0495399,0.00676756,0.00769196,0.001
GW 50,1,-0.0495399,0.00676756,0.00769196,-0.05,3.73035e-16,0.0078,0.001
GW 51,1,-0.05,3.73035e-16,0.0078,-0.0490937,-0.00947698,0.00795175,0.001
GW 52,1,-0.0490937,-0.00947698,0.00795175,-0.0464075,-0.0186103,0.0081035,0.001
GW 53,1,-0.0464075,-0.0186103,0.0081035,-0.0420389,-0.027069,0.00825525,0.001
GW 54,1,-0.0420389,-0.027069,0.00825525,-0.0361462,-0.0345464,0.00840699,0.001
GW 55,1,-0.0361462,-0.0345464,0.00840699,-0.0289431,-0.0407713,0.00855874,0.001
GW 56,1,-0.0289431,-0.0407713,0.00855874,-0.0206907,-0.0455181,0.00871049,0.001
GW 57,1,-0.0206907,-0.0455181,0.00871049,-0.0116882,-0.0486147,0.00886224,0.001
GW 58,1,-0.0116882,-0.0486147,0.00886224,-0.002262,-0.0499488,0.00901399,0.001
GW 59,1,-0.002262,-0.0499488,0.00901399,0.00724624,-0.0494721,0.00916574,0.001
GW 60,1,0.00724624,-0.0494721,0.00916574,0.0164918,-0.0472019,0.00931748,0.001
GW 61,1,0.0164918,-0.0472019,0.00931748,0.0251394,-0.0432205,0.00946923,0.001
GW 62,1,0.0251394,-0.0432205,0.00946923,0.0328757,-0.0376721,0.00962098,0.001
GW 63,1,0.0328757,-0.0376721,0.00962098,0.0394201,-0.030758,0.00977273,0.001
GW 64,1,0.0394201,-0.030758,0.00977273,0.0445354,-0.0227288,0.00992448,0.001
GW 65,1,0.0445354,-0.0227288,0.00992448,0.0480361,-0.0138756,0.0100762,0.001
GW 66,1,0.0480361,-0.0138756,0.0100762,0.0497953,-0.00451941,0.010228,0.001
GW 67,1,0.0497953,-0.00451941,0.010228,0.0497493,0.00500066,0.0103797,0.001
GW 68,1,0.0497493,0.00500066,0.0103797,0.0478997,0.0143394,0.0105315,0.001
GW 69,1,0.0478997,0.0143394,0.0105315,0.0443135,0.0231584,0.0106832,0.001
GW 70,1,0.0443135,0.0231584,0.0106832,0.0391209,0.0311377,0.010835,0.001
GW 71,1,0.0391209,0.0311377,0.010835,0.0325099,0.0379882,0.0109867,0.001
GW 72,1,0.0325099,0.0379882,0.0109867,0.0247204,0.0434615,0.0111385,0.001
GW 73,1,0.0247204,0.0434615,0.0111385,0.0160346,0.0473592,0.0112902,0.001
GW 74,1,0.0160346,0.0473592,0.0112902,0.00676756,0.0495399,0.011442,0.001
GW 75,1,0.00676756,0.0495399,0.011442,3.51719e-16,0.05,0.01155,0.001
GW 76,1,3.51719e-16,0.05,0.01155,-0.00947698,0.0490937,0.0117017,0.001
GW 77,1,-0.00947698,0.0490937,0.0117017,-0.0186103,0.0464075,0.0118535,0.001
GW 78,1,-0.0186103,0.0464075,0.0118535,-0.027069,0.0420389,0.0120052,0.001
GW 79,1,-0.027069,0.0420389,0.0120052,-0.0345464,0.0361462,0.012157,0.001
GW 80,1,-0.0345464,0.0361462,0.012157,-0.0407713,0.0289431,0.0123087,0.001
GW 81,1,-0.0407713,0.0289431,0.0123087,-0.0455181,0.0206907,0.0124605,0.001
GW 82,1,-0.0455181,0.0206907,0.0124605,-0.0486147,0.0116882,0.0126122,0.001
GW 83,1,-0.0486147,0.0116882,0.0126122,-0.0499488,0.002262,0.012764,0.001
GW 84,1,-0.0499488,0.002262,0.012764,-0.0494721,-0.00724624,0.0129157,0.001
GW 85,1,-0.0494721,-0.00724624,0.0129157,-0.0472019,-0.0164918,0.0130675,0.001
GW 86,1,-0.0472019,-0.0164918,0.0130675,-0.0432205,-0.0251394,0.0132192,0.001
GW 87,1,-0.0432205,-0.0251394,0.0132192,-0.0376721,-0.0328757,0.013371,0.001
GW 88,1,-0.0376721,-0.0328757,0.013371,-0.030758,-0.0394201,0.0135227,0.001
GW 89,1,-0.030758,-0.0394201,0.0135227,-0.0227288,-0.0445354,0.0136745,0.001
GW 90,1,-0.0227288,-0.0445354,0.0136745,-0.0138756,-0.0480361,0.0138262,0.001
GW 91,1,-0.0138756,-0.0480361,0.0138262,-0.00451941,-0.0497953,0.013978,0.001
GW 92,1,-0.00451941,-0.0497953,0.013978,0.00500066,-0.0497493,0.0141297,0.001
GW 93,1,0.00500066,-0.0497493,0.0141297,0.0143394,-0.0478997,0.0142815,0.001
GW 94,1,0.0143394,-0.0478997,0.0142815,0.0231584,-0.0443135,0.0144332,0.001
GW 95,1,0.0231584,-0.0443135,0.0144332,0.0311377,-0.0391209,0.014585,0.001
GW 96,1,0.0311377,-0.0391209,0.014585,0.0379882,-0.0325099,0.0147367,0.001
GW 97,1,0.0379882,-0.0325099,0.0147367,0.0434615,-0.0247204,0.0148885,0.001
GW 98,1,0.0434615,-0.0247204,0.0148885,0.0473592,-0.0160346,0.0150402,0.001
GW 99,1,0.0473592,-0.0160346,0.0150402,0.0495399,-0.00676756,0.015192,0.001
GW 100,1,0.0495399,-0.00676756,0.015192,0.05,-2.0961e-16,0.0153,0.001
GE 1
GN 1
EX 0,50,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "parasitic_0": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0,0,0,1,0.001
GW 2,6,0.5,0,0,0.5,0,1,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "parasitic_up_0p3": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0,0,0,1,0.001
GW 2,6,0.5,0,0.0003,0.5,0,1,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "polyline_0": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,2,0,0,0,0.3,0,0.0004,0.001
GW 2,2,0.3,0,0.0004,0.6,0,0.0008,0.001
GW 3,7,0.6,0,0.0008,0.6,0,1,0.001
GE 1
GN 1
EX 0,3,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "tall_0": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0,0,0,40,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,1.700000,0.100000
XQ
EN
""",
    "tall_unfed_up_2": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,6,0,0,0.002,0,0,40,0.001
GW 2,3,30,0,0,30,0,10,0.001
GE 1
GN 1
EX 0,2,1,0,1.,0.
FR 0,3,0,0,1.700000,0.100000
XQ
EN
""",
    "tall_up_2": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0.002,0,0,40,0.001
GE 1
GN 1
EX 0,1,4,0,1.,0.
FR 0,3,0,0,1.700000,0.100000
XQ
EN
""",
    "tall_up_2_load": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0.002,0,0,40,0.001
GE 1
GN 1
LD 0,1,4,4,0,1e-05,0
EX 0,1,4,0,1.,0.
FR 0,3,0,0,1.700000,0.100000
XQ
EN
""",
    "tall_up_2_radial": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0.002,0,0,40,0.001
GW 2,3,0,0,0.002,1,0,0.002,0.001
GE 1
GN 1
EX 0,1,4,0,1.,0.
FR 0,3,0,0,1.700000,0.100000
XQ
EN
""",
    "whip_0": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0,0,0,1,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_and_lying": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0,0,0,1,0.001
GW 2,4,0.3,0,0.0005,0.9,0,0.0005,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_and_slope": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0.0003,0,0,1,0.001
GW 2,6,0,0,0.0003,0.6,0,0.8,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_down_0p3": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,-0.0003,0,0,1,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_free_0p3": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0.0003,0,0,1,0.001
GE 0
EX 0,1,4,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_lying_0p3": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0.0003,0,0,1,0.001
GW 2,4,0,0,0.0003,0.7,0,0.0003,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_lying_1um": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0.0003,0,0,1,0.001
GW 2,4,1e-06,0,0.0003,0.7,0,0.0003,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_topdown_0": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,1,0,0,0,0.001
GE 1
GN 1
EX 0,1,7,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_topdown_0p3": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,1,0,0,0.0003,0.001
GE 1
GN 1
EX 0,1,7,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_up_0p05": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,5e-05,0,0,1,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_up_0p3": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0.0003,0,0,1,0.001
GE 1
GN 1
EX 0,1,1,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
XQ
EN
""",
    "whip_up_1p5": """\
CM EMStudio generated NEC2 deck
CM analysis: EM Analysis
CE
GW 1,7,0,0,0.0015,0,0,1,0.001
GE 1
GN 1
EX 0,1,4,0,1.,0.
FR 0,3,0,0,70.000000,5.000000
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
    """A check NOT run here, said so with its reason — never silently. Not a
    check line (run_battery counts "ok" / "FAIL"); the number of these is
    pinned per engine (EXPECTED_SKIPPED)."""
    print("  skip  {0} — {1}".format(name, why))
    SKIPPED.append(name)


#: Why a check that reads nec2c's tables is not run on a deck nec2++
#: refused for intersecting wires.
NO_TABLE = ("nec2++ refuses this deck (its own INTERSECTS check, checked "
            "above), so it prints no {0} — nec2c's is what this checks, "
            "where nec2c is the engine (Linux; macOS when nec2c is the one "
            "found)")


def _array_system(what):
    """The Pro Array Designer's module, or None in the FREE tree — told by
    whether its FILE is there, never by an ImportError alone: an
    array_system that exists and fails to import used to print "not in this
    tree (Pro)" and let the gate PASS without its checks (gate review,
    2026-10-20, measured: a bad import added to array_system.py, gate
    green). Now that is a FAIL naming the error."""
    import emstudio

    # The package actually imported (the tree under test, printed first).
    path = os.path.join(os.path.dirname(os.path.abspath(emstudio.__file__)),
                        "system", "array_system.py")
    if not os.path.exists(path):
        # Each caller guards ONE check with this, so the check is said as
        # skipped under its caller's ``what`` — counted, never silent.
        skip(what, "the Array Designer is Pro (emstudio/system) — not in "
             "this tree")
        return None
    try:
        from emstudio.system import array_system
    except Exception as exc:                                 # noqa: BLE001
        check("{0}: emstudio/system/array_system.py is in this tree and "
              "imports".format(what), False, repr(exc)[:200])
        return None
    return array_system


def _verdict():
    if FAILURES:
        print("NEC2 CONNECTION GATE FAILED: {0}".format(FAILURES))
        return 1
    print("NEC2 CONNECTION GATE PASSED ({0} checks, {1} skipped with their "
          "reasons, engine {2})".format(len(EXECUTED), len(SKIPPED), ENGINE))
    return 0


# ---------------------------------------------------------------------------
# nec2c, run and read by THIS file
# ---------------------------------------------------------------------------
def _limit_memory():
    if resource is not None:
        resource.setrlimit(resource.RLIMIT_AS, (NEC_MEM_BYTES, NEC_MEM_BYTES))


#: The engine's name as its own output banner prints it (nec2c 1.3.1,
#: nec2++ 2.3.4, both measured): read from the OUTPUT, not taken from the
#: product's naming of the binary.
_BANNER = re.compile(r"NUMERICAL ELECTROMAGNETICS CODE \((nec2c|nec2\+\+)\)")

#: nec2++'s own error line: exit 1, "NEC++ Runtime Error:" then the reason
#: on stderr AND in the .out file (measured on the VM).
_PP_ERROR = re.compile(r"NEC\+\+ Runtime Error:\s*([^\n]+)")


class _Nec:
    def __init__(self, exe, workdir):
        self.exe = exe
        self.wd = workdir
        self.n = 0
        #: nec2++'s refusal message for the last run that came back
        #: "intersects" (whitespace collapsed, as the product's rule words it)
        self.msg = ""

    def run(self, lines):
        """Run a deck (list of card strings). Returns (outcome, .out text):
        "ran" (exit 0), "error" (a SEGMENT CONNECTION ERROR — nec2c 1.3.1
        spells trio()'s CONNENTION, and nec2++ copies it), "geometry" (a
        GEOMETRY DATA ERROR: below or in the ground plane), "intersects"
        (nec2++ only: its refusal of wires that intersect, the message in
        ``self.msg``), "crash" (nec2++ on Windows only: an access violation,
        on some decks where nec2c loops), "never" (killed by the memory cap
        or the timeout, or — nec2++ — out of memory) or "other <rc>". nec2c
        exits 255 for its errors with the
        reason only in the .out file; nec2++ exits 1 with it on stderr too —
        each is told by its own words, never by an exit code alone."""
        self.n += 1
        self.msg = ""
        name = "c{0:03d}".format(self.n)
        with open(os.path.join(self.wd, name + ".nec"), "w") as fh:
            fh.write("\n".join(lines) + "\n")
        try:
            # basenames + cwd: nec2c aborts on a long input path
            p = subprocess.run(
                [self.exe, "-i" + name + ".nec", "-o" + name + ".out"],
                cwd=self.wd, capture_output=True, text=True,
                timeout=NEC_TIMEOUT_S,
                # The memory cap needs POSIX (resource); on Windows, where
                # the engine is nec2++, there is none to set, and a deck
                # nec2++ never finishes is stopped by the timeout instead
                # (or it crashes first — see WIN_ACCESS_VIOLATION). ⚠ So on
                # Windows this gate needs the MEMORY those decks take,
                # measured on the VM 2026-10-21 (review round; review/vm/mem/
                # in the build-log): the 5 decks nec2++ crashes on commit
                # 16.8 GiB (13.4 GiB resident) in ~19 s before they die; the
                # 2 it never finishes reach 4.9 GiB at the 30 s timeout;
                # every other run stays under 2 MiB. A host that cannot
                # commit that much ends those runs with nec2++'s own "Out of
                # Memory" instead (read as "never", below).
                preexec_fn=_limit_memory if resource is not None else None)
        except subprocess.TimeoutExpired:
            return "never", ""
        try:
            with open(os.path.join(self.wd, name + ".out")) as fh:
                txt = fh.read()
        except OSError:
            txt = ""
        if p.returncode == 0:
            m = _BANNER.search(txt)
            if ENGINE is not None and (m.group(1) if m else None) != ENGINE:
                raise RuntimeError("run {0} printed engine {1!r}, not {2!r}"
                                   .format(self.n, m.group(1) if m else None,
                                           ENGINE))
            return "ran", txt
        if "memory allocation" in (p.stdout + p.stderr):
            return "never", txt
        # nec2++ that cannot get the memory a looping deck grows to: exit 1,
        # "NEC++ Runtime Error:" / "Error: Out of Memory" on stderr, in ~3 s
        # under a 512 MiB per-process cap (a Windows Job Object; measured on
        # the VM 2026-10-21 on both decks it never finishes — review/vm/mem/
        # jobcap.json). That is nec2c's "memory allocation" case — the deck
        # is one the engine never finishes — so it is "never", not "other
        # 1": on a Windows host with less memory than the VM's 32 GiB the
        # sweep and the refused hand decks then read as they do here.
        # (Exercised on the VM with the whole gate under a per-process cap,
        # green; and with this rule removed, red — review round.)
        if ENGINE == "nec2++" and p.returncode == 1 and re.search(
                r"NEC\+\+ Runtime Error:\s*Error: Out of Memory",
                p.stderr or ""):
            return "never", txt
        # nec2c: exit 255. nec2++: exit 1, its reason on stderr and in the
        # .out file — so the same words are looked for in both.
        failed = 255 if ENGINE != "nec2++" else 1
        said = txt + (p.stderr or "") + (p.stdout or "")
        if p.returncode == failed and re.search(r"SEGMENT CONNE[CN]TION "
                                                r"ERROR", said):
            return "error", txt
        if ENGINE == "nec2++" and p.returncode == 1:
            m = _PP_ERROR.search(p.stderr or "")
            line = " ".join(m.group(1).split()) if m else ""
            if "INTERSECTS" in line:
                self.msg = line
                return "intersects", txt
        # ONE geometry rule for both engines, by the engine's own exit code
        # (``failed``) and words. A second, nec2++-only copy of it stood
        # above until the review round (2026-10-20): redundant, and it hid a
        # mutant — nec2++'s failures read with nec2c's exit code left every
        # "(geometry)" line green, because that copy did not look at the
        # exit code the mutant broke.
        if p.returncode == failed and "GEOMETRY DATA ERROR" in said:
            return "geometry", txt
        if ENGINE == "nec2++" and p.returncode in WIN_ACCESS_VIOLATION:
            return "crash", txt
        return "other {0}".format(p.returncode), txt


def seg_table(txt):
    """[(I-, I+)] for segments 1..N from nec2c's SEGMENTATION DATA.

    Columns (nec2c 1.3.1): SEG, X, Y, Z, LENGTH, ALPHA, BETA, RADIUS, I-, I,
    I+, TAG — 12 numbers; the row's own number is printed twice (SEG and I),
    which this reader requires, so a shifted column cannot pass as data.

    None when the output has no SEGMENTATION DATA at all — a run that
    stopped before it, or an engine's refusal taken for a run: the caller's
    comparison then FAILS BY NAME, where a bare next() here used to kill the
    gate with a StopIteration (found by mutation, 2026-10-20: nec2++'s
    intersection refusal read as a run)."""
    lines = txt.splitlines()
    k = next((i for i, l in enumerate(lines) if "SEGMENTATION DATA" in l),
             None)
    if k is None:
        return None
    out = {}
    for l in lines[k + 1:]:
        t = l.split()
        if len(t) == 12 and t[0].isdigit():
            if int(t[0]) != int(t[9]):
                raise RuntimeError("SEGMENTATION DATA row misread: " + l)
            out[int(t[0])] = (int(t[8]), int(t[10]))
        elif out and not l.strip():
            break
    if sorted(out) != list(range(1, len(out) + 1)):
        raise RuntimeError("SEGMENTATION DATA rows missing")
    return [out[s] for s in sorted(out)]


def zin(txt):
    """The first ANTENNA INPUT PARAMETERS impedance, complex ohm."""
    k = txt.index("ANTENNA INPUT PARAMETERS")
    for l in txt[k:].splitlines():
        t = l.split()
        if len(t) >= 8 and t[0].isdigit() and t[1].isdigit():
            return complex(float(t[6]), float(t[7]))
    raise RuntimeError("no input impedance")


def gw_wires(deck_lines):
    """[(tag, nseg, p1, p2, radius)] — this file's own reading of GW cards."""
    out = []
    for line in deck_lines:
        if line.startswith("GW "):
            v = [float(x) for x in line[3:].split(",")]
            out.append((int(v[0]), int(v[1]), tuple(v[2:5]), tuple(v[5:8]), v[8]))
    return out


#: A deck coordinate that is FLOAT NOISE on an axis — a curve's chord point
#: that is exactly 0 in the drawing, computed through sin / cos. Its last
#: bits differ between builds: the helix's frozen decks (captured on Linux,
#: and written byte for byte the same there under FreeCAD 1.1.4) say
#: 1.10134e-16 where FreeCAD 1.1.3 on Windows writes 5.32907e-17 for the
#: same point (measured on the VM, 2026-10-20: SEVEN such numbers in each
#: helix deck, all under 5.3e-16 m, and nothing else different but the
#: snapped first point helix_up_0p3 is meant to change —
#: build-logs/nec2-gates-on-nec2pp-2026-10-20/vm/baseline/probe_helix.json).
#: Which layer makes the difference — the platform's maths library, the OCC
#: build, the compiler — was NOT isolated (only Linux 1.1.4 and Windows
#: 1.1.3 were compared). 1e-12 m is about 2,000 times the largest noise
#: measured, and 300 million times under the ground snap's 0.3 mm; at the
#: deck's six significant figures no drawn coordinate means anything there.
#: Both numbers must be under it: noise against a real value is a
#: difference.
DECK_NOISE_M = 1e-12


def _same_deck(a, b):
    """(equal, n) — the two deck texts are the same line for line, a
    number in a GW card allowed to differ only when BOTH are float noise
    (|x| < DECK_NOISE_M); ``n`` counts those. Anything else — another line,
    another digit, a noise value against a real one — is not equal."""
    la, lb = (a or "").splitlines(), (b or "").splitlines()
    if len(la) != len(lb) or not la:
        return False, 0
    n = 0
    for x, y in zip(la, lb):
        if x == y:
            continue
        if not (x.startswith("GW ") and y.startswith("GW ")):
            return False, n
        fx, fy = x[3:].split(","), y[3:].split(",")
        if len(fx) != len(fy):
            return False, n
        for u, v in zip(fx, fy):
            if u == v:
                continue
            try:
                if abs(float(u)) < DECK_NOISE_M and \
                        abs(float(v)) < DECK_NOISE_M:
                    n += 1
                    continue
            except ValueError:
                pass
            return False, n
    return True, n


def _same_deck_words(n):
    """How a deck comparison that passed is described: byte for byte, or
    byte for byte but ``n`` coordinates of float noise."""
    return ("byte for byte" if not n else "byte for byte but {0} "
            "coordinate(s) of float noise under 1e-12 m".format(n))


def ex_card(deck_lines):
    """(tag, segment) of the deck's first EX card."""
    for line in deck_lines:
        if line.startswith("EX "):
            v = line[3:].split(",")
            return int(v[1]), int(v[2])
    return None


# ---------------------------------------------------------------------------
# 1. hand decks — wire lists AND their GW cards written here
# ---------------------------------------------------------------------------
def _w(p1, p2, n, r=0.001, key="Hand"):
    return {"p1": p1, "p2": p2, "nseg": n, "radius": r, "key": (key, "Edge1")}


def _hand_deck(wires, ground=False, ex=(1, 1)):
    # .6g: the precision EMStudio's writer gives a GW card, so nec2c reads
    # what the product judges.
    lines = ["CM nec2 connection gate hand deck", "CE"]
    for i, w in enumerate(wires):
        lines.append("GW {0:d},{1:d},{2},{3:.6g}".format(
            i + 1, w["nseg"], ",".join("{0:.6g}".format(v)
                                       for v in w["p1"] + w["p2"]),
            w["radius"]))
    lines += ["GE 1", "GN 1"] if ground else ["GE 0"]
    lines += ["EX 0,{0:d},{1:d},0,1.,0.".format(*ex),
              "FR 0,1,0,0,146.,0.", "XQ", "EN"]
    return lines


def pp_predict(deck_lines):
    """The message nec2++ would stop on for a deck, by the PRODUCT's
    transcription of its rule, read off the deck's GW card text ("" =
    none)."""
    return _pp_first(*_pp_cards([l for l in deck_lines
                                 if l.startswith("GW ")]))[0]


def pp_refused(nec, label, deck, outcome):
    """One check, nec2++ only: it refused ``deck`` for intersecting wires —
    a deck nec2c runs — with the very message the product's nec2++ rule
    predicts (so EMStudio's refusal before the run, for the measured
    build, is right on this deck too)."""
    want = pp_predict(deck)
    check("{0}: nec2++ refuses it as intersecting — '{1}' — the message the "
          "product's nec2++ rule predicts".format(label, nec.msg),
          outcome == "intersects" and bool(want) and nec.msg == want,
          "{0}; predicted {1!r}".format(outcome, want))


def _runs_and_agrees(nec, label, wires, ground=False, ex=(1, 1), quiet=False):
    """The engine runs the deck, the product's table equals its I- / I+ for
    every segment (nec2++ connects exactly as nec2c where both run, measured
    on 459 decks), and the product finds nothing to refuse. On nec2++ a deck
    with a wire ending on another's interior (or crossing it) is refused
    instead — then the check is that refusal, with the product's predicted
    message, and that nec2c's rule still refuses nothing. Returns (ok, the
    engine's text — None where nec2++ refused it)."""
    from emstudio.solvers.nec2 import writer as W

    deck = _hand_deck(wires, ground, ex)
    outcome, txt = nec.run(deck)
    probs = W.connection_problems(wires, ground)
    if ENGINE == "nec2++" and outcome == "intersects":
        want = pp_predict(deck)
        ok = bool(want) and nec.msg == want and not probs
        if not quiet:
            check("{0}: nec2++ refuses it as intersecting — '{1}' — the "
                  "message the product's nec2++ rule predicts; nec2c's rule "
                  "refuses nothing (nec2c runs it)".format(label, nec.msg),
                  ok, "predicted {0!r}; refused {1}".format(
                      want, [p["kind"] for p in probs]))
        return ok, None
    conn = W.nec_connections(wires, ground)
    got = list(zip(conn["icon1"], conn["icon2"]))
    ref = seg_table(txt) if outcome == "ran" else None
    # ...and on nec2++, a deck it RAN must be one its rule lets through.
    ok = (outcome == "ran" and ref == got and not probs
          and (ENGINE != "nec2++" or not pp_predict(deck)))
    if not quiet:
        check("{0}: {1} runs it, the product's connection table equals its "
              "I- / I+ for all {2} segments, and nothing is refused".format(
                  label, ENGINE, len(got)), ok,
              "{0} {1}; diff {2}; refused {3}".format(
                  ENGINE, outcome,
                  [(s + 1, ref[s], got[s]) for s in range(len(got))
                   if ref and s < len(ref) and ref[s] != got[s]][:4],
                  [p["kind"] for p in probs]))
    return ok, txt


def _kind_of(probs):
    return sorted({p["kind"] for p in probs})


def _pair(p):
    """(deck wire of a, deck wire of b) of a one-sided / ground problem."""
    return (p["a"]["wire"] + 1, p["b"]["wire"] + 1)


def _refused(nec, label, wires, ground, want_nec, want_kind, want_pair=None,
             phrases=(), ex=(1, 1)):
    """nec2c fails on the deck as ``want_nec`` says, the product refuses it
    with ``want_kind`` between ``want_pair`` (deck wires), and its message
    contains every phrase."""
    from emstudio.solvers.nec2 import writer as W

    deck = _hand_deck(wires, ground, ex)
    outcome, _txt = nec.run(deck)
    if ENGINE == "nec2++":
        # nec2c's mode of failure is not nec2++'s (measured on these very
        # decks, the record behind data/nec2pp_intersections/: where nec2c
        # stops with a connection error nec2++ mostly does too, but some it
        # refuses as intersecting first; where nec2c loops nec2++ also
        # crashes or is refused). The claim is that it CANNOT run it either
        # — a refusal as intersecting with the product's predicted message,
        # or one of its known failures; never a run, never an unknown code.
        want = pp_predict(deck)
        check("{0}: nec2++ cannot run it either ({1}{2})".format(
            label, outcome, ": '{0}', the message the product's nec2++ rule "
            "predicts".format(nec.msg) if outcome == "intersects" else ""),
            (outcome == "intersects" and bool(want) and nec.msg == want)
            or (outcome in ("error", "geometry", "crash", "never")
                and not want), "{0}; predicted {1!r}".format(outcome, want))
    else:
        check("{0}: nec2c cannot run it ({1})".format(label, want_nec),
              outcome == want_nec, outcome)
    probs = W.connection_problems(wires, ground)
    pairs = sorted({_pair(p) for p in probs if "a" in p})
    ok = _kind_of(probs) == [want_kind] and (
        want_pair is None or pairs == [want_pair])
    if want_nec in ("error", "never"):
        # The product's own account of HOW nec2c fails, against nec2c.
        want_v = {"error": "error", "never": "loop"}[want_nec]
        check("  ...and says how nec2c fails: '{0}'".format(want_v),
              {p.get("verdict") for p in probs} == {want_v},
              repr(sorted({str(p.get("verdict")) for p in probs})))
    check("  ...the product refuses it: {0}{1}".format(
        want_kind, "" if want_pair is None else
        ", deck wire {0} joined one-sidedly to deck wire {1}".format(*want_pair)),
        ok, "{0} {1}".format(_kind_of(probs), pairs))
    labels = {w["key"][0]: w["key"][0] for w in wires}
    msg = W.connection_message(probs, wires, labels) if probs else ""
    missing = [ph for ph in phrases if ph not in msg]
    check("  ...and its message says so in words ({0} phrases)".format(
        len(phrases)), bool(msg) and not missing,
        "missing {0} in {1!r}".format(missing, msg[:300]))
    return probs, msg


def _rule(nec):
    from emstudio.solvers.nec2 import writer as W

    print("-- 1. nec2c's connection table, on decks written here")
    long3 = lambda tag="Long": _w((0.0, 0.0, 0.0), (3.0, 0.0, 0.0), 3, key=tag)
    d = 5e-4

    # (a) decks nec2c runs: the product's table equals nec2c's, all segments.
    _runs_and_agrees(nec, "two wires snapped together (1 m and 1 cm segments)",
                     [long3(), _w((3.0, 0, 0), (3.1, 0, 0), 10)], ex=(1, 2))
    _runs_and_agrees(nec, "a gap outside BOTH tolerances (10 mm)",
                     [long3(), _w((3.01, 0, 0), (3.11, 0, 0), 10)], ex=(1, 2))
    _runs_and_agrees(nec, "a 0.5 mm gap inside BOTH tolerances (1 m segments)",
                     [long3(), _w((3.0 + d, 0, 0), (6.0 + d, 0, 0), 3)],
                     ex=(1, 2))
    # The deck's six figures are what nec2c joins: 0.4 mm past a wire's end
    # 100 m out is written AT it (100.0004 -> "100"), so both sides join.
    _runs_and_agrees(nec, "a 0.4 mm gap 100 m from the origin, which the "
                     "deck's six figures close",
                     [_w((99.0, 0, 0), (100.0, 0, 0), 1),
                      _w((100.0004, 0, 0), (100.1004, 0, 0), 10)])
    # BOTH ends of a 0.5 mm segment lie inside the 1 m segment's 1 mm: nec2c
    # takes end 1 (it tries end 1 of each segment before end 2), so I+ = +2.
    _runs_and_agrees(nec, "a 0.5 mm segment at the end of a 1 m one (both "
                     "its ends inside the 1 m segment's tolerance)",
                     [_w((0.0, 0, 0), (1.0, 0, 0), 1),
                      _w((1.0, 0, 0), (1.0005, 0, 0), 1, r=1e-5),
                      _w((1.0005, 0, 0), (1.1005, 0, 0), 10, r=1e-5)])
    mast = lambda: _w((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10, key="Mast")
    _runs_and_agrees(nec, "a T exactly onto the mast's segment boundary",
                     [mast(), _w((0, 0, 0.5), (-1, 0, 0.5), 5, key="Strap")],
                     ex=(1, 3))
    _runs_and_agrees(nec, "two booms from one boundary of a mast",
                     [mast(), _w((0, 0, 0.5), (-1, 0, 0.5), 5, key="BoomA"),
                      _w((0, 0, 0.5), (1, 0, 0.5), 5, key="BoomB")], ex=(1, 3))
    o = (0.0, 0.0, 0.0)
    _runs_and_agrees(nec, "three ends within each other's tolerances",
                     [_w((-1.0, 0, 0), o, 1), _w((5e-5, 0, 0), (1.0, 0, 0), 2),
                      _w((0, 4e-5, 0), (0, 1.0, 0), 2)])
    whip = lambda z0, n=11, key="Whip": _w((0.0, 0.0, z0), (0.0, 0.0, 1.0), n,
                                           key=key)
    _runs_and_agrees(nec, "a whip on the ground plane", [whip(0.0)], True)
    _runs_and_agrees(nec, "a whip 0.05 mm up (inside its 0.091 mm)",
                     [whip(5e-5)], True)
    _runs_and_agrees(nec, "a whip 0.15 mm up (outside it: a FREE base)",
                     [whip(1.5e-4)], True)
    _runs_and_agrees(nec, "a 40 m vertical 2 mm up (inside its 3.6 mm)",
                     [_w((0, 0, 2e-3), (0, 0, 40.0), 11)], True, ex=(1, 6))
    # The ground-ORDER case, whip FIRST: the whip's base is grounded and
    # moved to z = 0 before the strap (1 mm segments, tolerance 1 um) looks
    # for it, so the strap's end stays free.
    z0 = 5e-5
    strap = lambda: _w((0.0, 0.0, z0), (0.01, 0.0, z0), 10, r=1e-4, key="Strap")
    ok, txt = _runs_and_agrees(nec, "a strap at a grounded whip's base, the "
                               "whip FIRST in the deck", [whip(z0), strap()],
                               True)
    if ok:
        tab = seg_table(txt)
        ends = W.wire_ends([whip(z0), strap()], True)
        st = {(e["wire"] + 1, e["end"]): e["state"] for e in ends}
        ref = {}
        for tag, first, last in ((1, 1, 11), (2, 12, 21)):
            for end, s, col in ((1, first, 0), (2, last, 1)):
                v = tab[s - 1][col]
                ref[(tag, end)] = ("free" if v == 0 else
                                   "ground" if v == s else "joined")
        # The table read is the ENGINE's that ran (nec2++ runs this deck
        # too: nothing ends on another's interior) — so the label names it
        # (review, 2026-10-20: it said nec2c on the VM's nec2++ run).
        check("  ...the junction note's state of all 4 wire ends is {1}'s "
              "(the strap's end 'free', I- = {0} — not 'joined' to the base "
              "it was drawn at)".format(tab[11][0], ENGINE),
              st == ref and st[(2, 1)] == "free", "{0} vs {1}".format(st, ref))

    # (b) decks the product refuses: nec2c really fails, the way it says.
    # 1e-17 m of y: the float noise FreeCAD leaves on an axis, which the
    # message must print as 0 (review: "1.22465e-14 mm").
    short = lambda x0, tag="Short": _w((x0, 1e-17, 0), (x0 + 0.1, 0, 0), 10,
                                       key=tag)
    _refused(nec, "two ends 0.5 mm apart, 1 m against 1 cm segments",
             [long3(), short(3.0 + d)], False, "error", "one_sided", (1, 2),
             ("'Long' Edge1", "'Short' Edge1", "0.5 mm apart",
              "at (3000, 0, 0) mm and (3000.5, 0, 0) mm",
              "reaches across from 'Long' Edge1", "not back from 'Short' Edge1",
              "Snap the two ends together", "1 mm, 1000 mm segments",
              "0.01 mm, 10 mm segments", "more than 1 mm apart"), ex=(1, 2))
    _refused(nec, "the same two, short wire FIRST in the deck",
             [short(3.0 + d), long3()], False, "error", "one_sided", (2, 1),
             ("The end of 'Long' Edge1 and the end of 'Short' Edge1",
              "reaches across from 'Long' Edge1"), ex=(2, 2))
    dz = 1.5e-4
    tee = lambda: _w((0, 0, 0.5 + dz), (-1, 0, 0.5 + dz), 5, key="Strap")
    _refused(nec, "an end 0.15 mm from a mast's segment boundary, its own "
             "tolerance 0.2 mm, the mast's 0.1 mm", [mast(), tee()], False,
             "never", "one_sided", (2, 1),
             ("the end of 'Strap' Edge1", "a point part-way along 'Mast' "
              "Edge1", "not a vertex you drew", "Make that point a vertex of "
              "'Mast' Edge1", "draw the end of 'Strap' Edge1 to it"), ex=(1, 3))
    _refused(nec, "the same, the T FIRST in the deck",
             [tee(), _w((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10, key="Mast")],
             False, "never", "one_sided", (1, 2),
             ("The end of 'Strap' Edge1 and a point part-way along 'Mast' "
              "Edge1", "0.15 mm apart"), ex=(2, 3))
    _refused(nec, "the reverse: a T of 0.02 m segments 0.05 mm from the "
             "boundary, joined from the MAST's side",
             [mast(), _w((0, 0, 0.5 + 5e-5), (-1, 0, 0.5 + 5e-5), 50,
                         key="Strap")], False, "error", "one_sided", (1, 2),
             ("point part-way along 'Mast' Edge1", "the end of 'Strap' Edge1",
              "but not back from 'Strap' Edge1"), ex=(1, 3))
    _refused(nec, "a strap at a grounded whip's base, the strap FIRST",
             [strap(), _w((0.0, 0.0, z0), (0.0, 0.0, 1.0), 11, key="Whip")],
             True, "never", "ground", (1, 2),
             ("The end of 'Strap' Edge1", "which NEC-2 puts ON the ground",
              "0.0909 mm for 'Whip' Edge1", "only 0.001 mm for 'Strap' Edge1",
              "stays 0.05 mm up"), ex=(2, 1))
    _refused(nec, "three ends at one point, one of them 1 m-segment",
             [_w((-1.0, 0, 0), o, 1, key="A"), _w((5e-4, 0, 0), (0.1, 0, 0), 10,
                                                  key="B"),
              _w((0, 2e-4, 0), (0, 1.0, 0), 2, key="C")], False, "error",
             "one_sided", (1, 2), ("The end of 'A' Edge1 and the end of 'B' "
                                   "Edge1", "0.5 mm apart",
                                   "not back from 'B' Edge1"))
    # Several ends where the far one's tolerance DOES reach back, but nec2c
    # takes another end first in its order, and the ring never closes.
    _refused(nec, "three ends whose tolerances reach each other but whose "
             "first matches do not close", [
                 _w((0.0, 9e-5, 0.0), (1.0, 9e-5, 0.0), 10, r=1e-5, key="X"),
                 _w((0.0, 0.0, 0.0), (0.0, 3.0, 0.0), 1, r=1e-5, key="Y"),
                 _w((0.0, 0.0, -4.5e-5), (0.0, 0.0, 0.099955), 2, r=1e-5,
                    key="Z")], False, "never", "one_sided", (1, 2),
             ("several ends meet there", "joins 'X' Edge1 to 'Y' Edge1"))
    # A curve's CHORD vertex is not a vertex the user drew: a strap 0.15 mm
    # from one, joined from the strap's side, is told to make it a vertex.
    arc1 = _w((0.0, 0.0, 0.0), (0.1, 0.0, 0.0), 1, key="Arc")
    arc2 = _w((0.1, 0.0, 0.0), (0.2, 0.01, 0.0), 1, key="Arc")
    arc1["edge_ends"], arc2["edge_ends"] = (True, False), (False, True)
    _refused(nec, "a strap 0.15 mm from a vertex where a curve was cut into "
             "chords", [arc1, arc2, _w((0.1, 1.5e-4, 0.0), (0.1, 0.3, 0.0), 1,
                                       key="Strap")], False, "never",
             "one_sided", (3, 1),
             ("The end of 'Strap' Edge1 and a point part-way along 'Arc' "
              "Edge1", "Make that point a vertex of 'Arc' Edge1"), ex=(3, 1))
    _refused(nec, "a whip 5 mm under the ground plane", [whip(-5e-3)], True,
             "geometry", "below", None,
             ("'Whip' Edge1 goes below the ground plane", "5 mm under it",
              "0.0914 mm below (1/1000 of that segment's length)"))
    # Just past the line: 0.15 mm under is 1.6 of the whip's 0.091 mm, and
    # nec2c's test is z <= -tolerance (the product snaps this one in a
    # document; a deck written by hand is refused).
    _refused(nec, "a whip 0.15 mm under the ground plane (1.6 of its "
             "tolerance)", [whip(-1.5e-4)], True, "geometry", "below", None,
             ("'Whip' Edge1 goes below the ground plane", "0.15 mm under it"))
    _refused(nec, "a radial lying ON the ground plane, after the whip in the "
             "deck", [whip(0.0), _w((0, 0, 0), (1, 0, 0), 5, key="Radial")],
             True, "geometry", "in_plane", None,
             ("'Radial' Edge1 lies in the ground plane",
              "its segment 1, (0, 0, 0) mm and (200, 0, 0) mm",
              "(4 more of its segments too.)"))


def _random_decks(rnd, k):
    """One random deck: 2-4 wires whose ends scatter round a shared point at
    offsets straddling each wire's own tolerance, sometimes a T onto a
    segment boundary of the first, sometimes over ground with the shared
    point a hair up."""
    ground = rnd.random() < 0.35
    hub = (0.0, 0.0, rnd.choice([0.0, 2e-5, 6e-5, 2e-4]) if ground else 0.0)
    wires = []
    for t in range(rnd.randint(2, 4)):
        length = rnd.choice([0.05, 0.2, 1.0, 3.0])
        ns = rnd.choice([1, 2, 3, 5, 10])
        tol = length / ns * 1e-3
        off = [rnd.choice([0.0, 0.3, 0.8, 1.5, 3.0]) * tol * rnd.choice([-1, 1])
               for _ in range(3)]
        a = tuple(hub[i] + off[i] for i in range(3))
        if ground:
            a = (a[0], a[1], max(a[2], hub[2]))
        dx, dy = rnd.uniform(-1, 1), rnd.uniform(-1, 1)
        dzz = rnd.uniform(0.2, 1.0) if ground else rnd.uniform(-1, 1)
        nrm = math.sqrt(dx * dx + dy * dy + dzz * dzz)
        b = (a[0] + length * dx / nrm, a[1] + length * dy / nrm,
             a[2] + length * dzz / nrm)
        if rnd.random() < 0.5 and not ground:
            a, b = b, a
        wires.append(_w(a, b, ns, r=2e-5, key="R{0}".format(t)))
    if rnd.random() < 0.3 and wires[0]["nseg"] >= 2:
        w0 = wires[0]
        kb = rnd.randint(1, w0["nseg"] - 1)
        pt = tuple(w0["p1"][i] + (w0["p2"][i] - w0["p1"][i]) * kb / w0["nseg"]
                   for i in range(3))
        length = rnd.choice([0.05, 0.2, 1.0])
        ns = rnd.choice([1, 2, 5, 10])
        f = rnd.choice([0.0, 0.5, 1.5, 4.0])
        a = (pt[0] + f * length / ns * 1e-3, pt[1], pt[2])
        b = (a[0] + 0.01, a[1] + length, a[2] + 0.02 + (0.5 if ground else 0))
        wires.append(_w(a, b, ns, r=2e-5, key="T"))
    return wires, ground


def _ground_decks(rnd):
    """One random deck over a ground plane: 2-3 rising or level wires from a
    point a hair up (straddling each wire's own ground tolerance), half the
    time with a short strap starting exactly at a rising wire's base — the
    ground-ORDER case — in a random deck order."""
    hub = (0.0, 0.0, rnd.choice([2e-5, 6e-5, 1.5e-4, 4e-4]))
    wires = []
    for t in range(rnd.randint(2, 3)):
        rising = rnd.random() < 0.6
        length = (rnd.choice([0.2, 1.0, 3.0]) if rising
                  else rnd.choice([0.01, 0.05, 0.2]))
        ns = rnd.choice([1, 2, 5, 10])
        off = [rnd.choice([0.0, 0.5, 1.5]) * length / ns * 1e-3
               * rnd.choice([-1, 1]) for _ in range(2)]
        a = (hub[0] + off[0], hub[1] + off[1],
             hub[2] if rnd.random() < 0.7 else hub[2] * rnd.choice([0.5, 2.0]))
        if rising:
            b = (a[0] + rnd.uniform(-0.3, 0.3) * length,
                 a[1] + rnd.uniform(-0.3, 0.3) * length, a[2] + length)
        else:
            b = (a[0] + length, a[1] + rnd.uniform(-0.2, 0.2) * length,
                 a[2] + rnd.choice([0.0, 0.0, length * 0.2]))
        wires.append(_w(a, b, ns, r=2e-5, key="G{0}".format(t)))
    if rnd.random() < 0.5:
        base = next((w["p1"] for w in wires
                     if w["p2"][2] > w["p1"][2] + 0.1), None)
        if base is not None:
            length = rnd.choice([0.01, 0.05])
            wires.append(_w(base, (base[0] + length, base[1],
                                   base[2] + rnd.choice([0.0, length])),
                            rnd.choice([5, 10]), r=2e-5, key="S"))
    rnd.shuffle(wires)
    return wires


def _engine_refuses(nec, deck, wires, ground):
    """(the product refuses the deck for THIS engine, the engine's verdict
    agrees, the outcome) for one sweep deck. nec2c: the product refuses
    exactly what nec2c cannot run (nec2c's connection rule). nec2++: the
    product refuses what nec2c's rule refuses OR nec2++'s intersection rule
    predicts — and nec2++ must fail on the first (every one, measured) and
    refuse the second with the predicted message; a deck neither refuses
    must run."""
    from emstudio.solvers.nec2 import writer as W

    outcome, txt = nec.run(deck)
    probs = W.connection_problems(wires, ground)
    if ENGINE != "nec2++":
        refuses = bool(probs)
        agree = refuses == (outcome != "ran") and outcome in (
            "ran", "error", "never", "geometry")
        return refuses, agree, outcome, txt, probs
    want = pp_predict(deck)
    refuses = bool(probs) or bool(want)
    if outcome == "intersects":
        agree = bool(want) and nec.msg == want
    elif outcome == "ran":
        agree = not refuses
    else:
        agree = (outcome in ("error", "geometry", "crash", "never")
                 and bool(probs) and not want)
    return refuses, agree, outcome, txt, probs


def _sweep(nec):
    from emstudio.solvers.nec2 import writer as W

    print("-- 1c. a fixed-seed sweep of random decks, and one at scale")
    rnd = random.Random(20261018)
    n, agree, tables, ran, refused, never = 120, 0, 0, 0, 0, 0
    outs = {}
    bad = []
    for k in range(n):
        wires, ground = _random_decks(rnd, k)
        refuses, ok, outcome, txt, probs = _engine_refuses(
            nec, _hand_deck(wires, ground), wires, ground)
        outs[outcome] = outs.get(outcome, 0) + 1
        if outcome == "ran":
            ran += 1
            conn = W.nec_connections(wires, ground)
            if seg_table(txt) == list(zip(conn["icon1"], conn["icon2"])):
                tables += 1
        refused += refuses
        never += outcome == "never"
        if ok:
            agree += 1
        else:
            bad.append((k, outcome, _kind_of(probs), nec.msg[:40]))
    check("random decks: the product refuses exactly the decks {0} cannot "
          "run ({1} of {2} agree{3})".format(
              ENGINE, agree, n, "; nec2++'s intersection refusals with the "
              "product's predicted message" if ENGINE == "nec2++" else ""),
          agree == n, repr(bad[:6]))
    check("  ...and its table equals {0}'s, every segment, on all {1} that "
          "ran".format(ENGINE, ran), tables == ran, "{0} equal".format(tables))
    if ENGINE == "nec2++":
        # The fixed seed gives nec2++ 77 runs, 24 intersection refusals, 18
        # connection errors and 1 deck it never finishes (measured on the
        # VM, 2026-10-20, build-logs/nec2-gates-on-nec2pp-2026-10-20/vm/);
        # about half of each is the floor.
        check("  ...the sweep means something on nec2++: {0} refused as "
              "intersecting (>= 12), {1} other failures (>= 9), {2} run "
              "(>= 38)".format(outs.get("intersects", 0),
                               n - ran - outs.get("intersects", 0), ran),
              outs.get("intersects", 0) >= 12
              and n - ran - outs.get("intersects", 0) >= 9 and ran >= 38,
              repr(outs))
    else:
        check("  ...the sweep means something: {0} refused (>= 10), {1} of "
              "them never finishing (>= 2), {2} run (>= 60)".format(
                  refused, never, ran),
              refused >= 10 and never >= 2 and ran >= 60)

    # Over a ground plane: what NEC-2 grounds, in what order, and what it
    # refuses for it.
    rnd = random.Random(4242)
    n, agree, tables, ran, kinds, never = 60, 0, 0, 0, {}, 0
    outs = {}
    bad = []
    for k in range(n):
        wires = _ground_decks(rnd)
        refuses, ok, outcome, txt, probs = _engine_refuses(
            nec, _hand_deck(wires, True), wires, True)
        outs[outcome] = outs.get(outcome, 0) + 1
        for kind in _kind_of(probs):
            kinds[kind] = kinds.get(kind, 0) + 1
        if outcome == "ran":
            ran += 1
            conn = W.nec_connections(wires, True)
            if seg_table(txt) == list(zip(conn["icon1"], conn["icon2"])):
                tables += 1
        never += outcome == "never"
        if ok:
            agree += 1
        else:
            bad.append((k, outcome, _kind_of(probs), nec.msg[:40]))
    check("random decks over a ground plane: the product refuses exactly the "
          "decks {0} cannot run ({1} of {2} agree)".format(ENGINE, agree, n),
          agree == n, repr(bad[:6]))
    check("  ...and its table equals {0}'s on all {1} that ran".format(
        ENGINE, ran), tables == ran, "{0} equal".format(tables))
    if ENGINE == "nec2++":
        # Measured on the VM (the same run): 28 runs, 15 intersection
        # refusals, 13 connection / ground errors (8 + 5) and 4 crashes
        # (access violations) where nec2c loops. The product-side kinds
        # enter only through the agreement above, so the floor is on
        # nec2++'s outcomes, about half of each.
        check("  ...the sweep means something on nec2++: {0} refused as "
              "intersecting (>= 7), {1} other failures (>= 8), of them {2} "
              "crashing or never finishing (>= 1), {3} run (>= 14)".format(
                  outs.get("intersects", 0),
                  n - ran - outs.get("intersects", 0),
                  outs.get("crash", 0) + never, ran),
              outs.get("intersects", 0) >= 7
              and n - ran - outs.get("intersects", 0) >= 8
              and outs.get("crash", 0) + never >= 1 and ran >= 14,
              repr(outs))
    else:
        check("  ...the sweep means something: {0} grounded-end refusals (>= "
              "3), {1} geometry (>= 3), {2} never finishing (>= 1), {3} run "
              "(>= 30)".format(kinds.get("ground", 0),
                               kinds.get("in_plane", 0)
                               + kinds.get("below", 0), never, ran),
              kinds.get("ground", 0) >= 3 and never >= 1 and ran >= 30
              and kinds.get("in_plane", 0) + kinds.get("below", 0) >= 3,
              repr(kinds))

    # 300 wires over metres: the candidate grid has thousands of cells, so
    # the product reads neighbouring cells, not the whole model. Exact
    # T-junctions onto boundaries and near-misses inside both tolerances,
    # ends spread across cell edges. nec2++ refuses the whole deck (the
    # T's) — there the check is that refusal at scale, by the product's
    # nec2++ rule over 300 wires, and nec2c's table is not read.
    wires = []
    for i in range(10):
        for j in range(10):
            x, y = 0.5 * i, 0.5 * j
            wires.append(_w((x, y, 0.0), (x, y, 0.4), 4, key="M"))   # 0.1 m segs
            wires.append(_w((x, y, 0.2 + 3e-5 * (i % 3)), (x + 0.3, y, 0.2), 3,
                            key="T"))                                 # onto 0.2
            wires.append(_w((x + 4e-5 * (j % 2), y, 0.4 + 2e-5), (x, y + 0.2, 0.6),
                            2, key="B"))                              # near top
    ok, txt = _runs_and_agrees(nec, "a 300-wire deck", wires, quiet=True)
    if txt is None:
        check("a 300-wire deck: nec2++ refuses it as intersecting — '{0}' — "
              "the message the product's nec2++ rule predicts over all 300 "
              "wires".format(nec.msg), ok,
              "predicted {0!r}".format(pp_predict(_hand_deck(wires))))
        skip("  ...the product's table equals nec2c's I- / I+ for all 900 "
             "segments (candidate grid at scale)",
             NO_TABLE.format("segmentation table"))
        return
    conn = W.nec_connections(wires)
    got = list(zip(conn["icon1"], conn["icon2"]))
    ref = seg_table(txt) if "SEGMENTATION DATA" in txt else []
    check("a 300-wire deck: {0} runs it and the product's table equals its "
          "I- / I+ for all {1} segments (candidate grid at scale)".format(
              ENGINE, len(got)), ok and len(got) == 900,
          "diff {0}".format([(s + 1, ref[s], got[s]) for s in range(
              min(len(ref), len(got))) if ref[s] != got[s]][:4]))


# ---------------------------------------------------------------------------
# documents (parts 2 and 3)
# ---------------------------------------------------------------------------
def _line(doc, name, label, *pts):
    """A Part::Feature: one straight edge between two points (mm)."""
    import FreeCAD
    import Part

    obj = doc.addObject("Part::Feature", name)
    obj.Shape = Part.makeLine(FreeCAD.Vector(*pts[0]), FreeCAD.Vector(*pts[1]))
    obj.Label = label
    return obj


def _analysis(doc, objs, feeds, f1, f2, npts=3, spw=20, ground=False,
              feed_edges=()):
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
    for f in feeds:
        port = P.makeLumpedPort(doc, ana)
        port.References = [(f, "Edge1")]
    for ref in feed_edges:
        port = P.makeLumpedPort(doc, ana)
        port.References = [ref]
    sol = SO.makeSolverNEC2(doc, ana)
    sol.SegmentsPerWavelength = spw
    if ground:
        sol.GroundType = "Perfect (PEC image)"
    doc.recompute()
    return ana, sol


def _whip_doc(doc, z0_mm, ground=True, extra=()):
    """A 1 m whip at 70-80 MHz (7 segments of 143 mm: NEC-2's tolerance
    0.143 mm), fed, its base drawn at z0_mm."""
    w = _line(doc, "Whip", "Whip", (0, 0, z0_mm), (0, 0, 1000))
    objs = [w] + [mk(doc) for mk in extra]
    return _analysis(doc, objs, [w], 70e6, 80e6, ground=ground)


def _whip_topdown_doc(doc, z0_mm):
    """The same whip drawn TOP-DOWN: its base is the edge's SECOND end."""
    w = _line(doc, "Whip", "Whip", (0, 0, 1000), (0, 0, z0_mm))
    return _analysis(doc, [w], [w], 70e6, 80e6, ground=True)


def _parasitic_doc(doc, z0_mm):
    """A fed whip on the ground and an UNFED parasitic whip 0.5 m away, its
    base at z0_mm."""
    w = _line(doc, "Whip", "Whip", (0, 0, 0), (0, 0, 1000))
    p = _line(doc, "Parasite", "Parasitic", (500, 0, z0_mm), (500, 0, 1000))
    return _analysis(doc, [w, p], [w], 70e6, 80e6, ground=True)


def _helix_doc(doc, z0_mm):
    """A fed helix (radius 50 mm, pitch 5 mm, 3 turns) standing on the
    ground plane from z0_mm: a CURVE, cut into chords, whose chord vertices
    near the bottom lie within 1 mm of the plane."""
    import FreeCAD
    import Part

    obj = doc.addObject("Part::Feature", "Helix")
    h = Part.makeHelix(5.0, 15.0, 50.0)
    h.translate(FreeCAD.Vector(0, 0, z0_mm))
    obj.Shape = h
    obj.Label = "Helix"
    doc.recompute()
    return _analysis(doc, [obj], [obj], 70e6, 80e6, ground=True)


def _tall_load_doc(doc):
    """The fed 40 m vertical 2 mm up with a 10 uH base coil on its edge: the
    load must land on the segment the feed moves to."""
    from emstudio.objects import load as LD

    ana, sol = _tall_doc(doc, 2.0)
    mast = doc.getObject("Mast")
    ld = LD.makeLumpedLoad(doc, ana, references=[(mast, "Edge1")],
                           load_type="Series R-L-C")
    ld.Inductance = "1e-05 H"
    doc.recompute()
    return ana, sol


def _arc_u_doc(doc):
    """A fed half-circle (radius 500 mm) hanging below its centre, its lowest
    point 0.3 mm above the ground plane: a CURVE whose lowest chord vertex
    has both chords rising from it — a point EMStudio made, not a vertex the
    user drew, so it is not a base and must not move."""
    import FreeCAD
    import Part

    obj = doc.addObject("Part::Feature", "Sling")
    obj.Shape = Part.makeCircle(500.0, FreeCAD.Vector(0, 0, 500.3),
                                FreeCAD.Vector(0, 1, 0), 0.0, 180.0)
    obj.Label = "Sling"
    doc.recompute()
    return _analysis(doc, [obj], [obj], 70e6, 80e6, ground=True)


def _polyline_doc(doc):
    """A fed polyline of three straight EDGES rising slowly from z = 0 (its
    vertices 0.4 and 0.8 mm up — each a vertex the user drew, with the link
    below coming UP to it): not a base, nothing to move or note."""
    import FreeCAD
    import Part

    obj = doc.addObject("Part::Feature", "Climb")
    obj.Shape = Part.makePolygon([FreeCAD.Vector(*p) for p in (
        (0, 0, 0), (300, 0, 0.4), (600, 0, 0.8), (600, 0, 1000))])
    obj.Label = "Climb"
    doc.recompute()
    return _analysis(doc, [obj], [], 70e6, 80e6, ground=True,
                     feed_edges=[(obj, "Edge3")])


def _tall_radial_doc(doc):
    """The fed 40 m vertical 2 mm up with a 1 m radial (3 segments: NEC-2
    grounds within 0.33 mm, so never at 2 mm) leaving its base LEVEL."""
    v = _line(doc, "Mast", "Mast", (0, 0, 2.0), (0, 0, 40000))
    r = _line(doc, "Radial", "Level radial", (0, 0, 2.0), (1000, 0, 2.0))
    return _analysis(doc, [v, r], [v], 1.7e6, 1.9e6, ground=True)


def _tall_doc(doc, z0_mm, fed=True):
    """A 40 m vertical at 1.7-1.9 MHz (7 segments of 5.7 m: NEC-2's
    tolerance 5.7 mm), its base at z0_mm; unfed, a 10 m whip on the ground
    beside it carries the feed."""
    v = _line(doc, "Mast", "Mast", (0, 0, z0_mm), (0, 0, 40000))
    if fed:
        return _analysis(doc, [v], [v], 1.7e6, 1.9e6, ground=True)
    f = _line(doc, "Feeder", "Feeder whip", (30000, 0, 0), (30000, 0, 10000))
    return _analysis(doc, [v, f], [f], 1.7e6, 1.9e6, ground=True)


def _nearmiss_doc(doc, second_port=False):
    """A dipole (11 segments of 91 mm: tolerance 0.091 mm) and a 30 mm stub
    (3 segments of 10 mm: 0.01 mm) drawn 0.05 mm past its top: joined from
    the dipole's side only."""
    dip = _line(doc, "Radiator", "Long arm", (0, 0, -500), (0, 0, 500))
    stub = _line(doc, "Tip", "Stub", (0, 0, 500.05), (0, 0, 530))
    objs, feeds = [dip, stub], [dip]
    if second_port:
        far = _line(doc, "Other", "Other dipole", (2000, 0, -500), (2000, 0, 500))
        objs.append(far)
        feeds.append(far)
    return _analysis(doc, objs, feeds, 140e6, 150e6)


#: name -> builder(doc) -> (ana, sol). Every one is written by the capture
#: run, so each has a frozen pre-feature deck.
DOCS = {
    "whip_0": lambda d: _whip_doc(d, 0.0),
    "whip_up_0p3": lambda d: _whip_doc(d, 0.3),
    "whip_down_0p3": lambda d: _whip_doc(d, -0.3),
    "whip_up_0p05": lambda d: _whip_doc(d, 0.05),
    "whip_up_1p5": lambda d: _whip_doc(d, 1.5),
    "whip_free_0p3": lambda d: _whip_doc(d, 0.3, ground=False),
    "whip_and_slope": lambda d: _whip_doc(d, 0.3, extra=[
        lambda dd: _line(dd, "Slope", "Sloper", (0, 0, 0.3), (600, 0, 800))]),
    "whip_and_lying": lambda d: _whip_doc(d, 0.0, extra=[
        lambda dd: _line(dd, "Lying", "Lying wire", (300, 0, 0.5),
                         (900, 0, 0.5))]),
    "whip_topdown_0": lambda d: _whip_topdown_doc(d, 0.0),
    "whip_topdown_0p3": lambda d: _whip_topdown_doc(d, 0.3),
    "parasitic_0": lambda d: _parasitic_doc(d, 0.0),
    "parasitic_up_0p3": lambda d: _parasitic_doc(d, 0.3),
    "helix_0": lambda d: _helix_doc(d, 0.0),
    "helix_up_0p3": lambda d: _helix_doc(d, 0.3),
    "tall_up_2_load": _tall_load_doc,
    # HELD: a wire leaves the base LEVEL, so moving the base would lay it in
    # the plane (review: a deck nec2c ran was turned into a refusal).
    "whip_lying_0p3": lambda d: _whip_doc(d, 0.3, extra=[
        lambda dd: _line(dd, "Radial", "Lying radial", (0, 0, 0.3),
                         (700, 0, 0.3))]),
    # ...and one whose end is 1 um off the base: a different deck point,
    # but inside NEC-2's join tolerance — in the junction, so held too.
    "whip_lying_1um": lambda d: _whip_doc(d, 0.3, extra=[
        lambda dd: _line(dd, "Radial", "Lying radial", (0.001, 0, 0.3),
                         (700, 0, 0.3))]),
    "tall_up_2_radial": lambda d: _tall_radial_doc(d),
    "polyline_0": _polyline_doc,
    "arc_u_0p3": _arc_u_doc,
    "tall_0": lambda d: _tall_doc(d, 0.0),
    "tall_up_2": lambda d: _tall_doc(d, 2.0),
    "tall_unfed_up_2": lambda d: _tall_doc(d, 2.0, fed=False),
}

#: The ONE line a later ruling moved in a frozen deck: AJ's of 2026-10-26,
#: "Feed it at its foot" — a CURVE standing on the ground is fed on the base
#: segment of its FOOT chord (writer._feed_curves_at_foot), where until then
#: every curve was fed on the chord nearest its middle, a gap in mid-air.
#: helix_0 is a fed helix drawn from z = 0, so its EX card moved from the
#: chord at its middle (wire 50) to its foot (wire 1, segment 1); the 100
#: chords, the chord vertices within 1 mm of the plane this section is
#: about, and the ground cards must still be the pre-feature deck byte for
#: byte. This line, and only this line, may differ — and only exactly so:
#: a frozen deck without the old line exactly once is no frozen deck
#: (_frozen_now returns None and the check fails, "frozen deck missing").
FEED_MOVED = {"helix_0": ("EX 0,50,1,0,1.,0.", "EX 0,1,1,0,1.,0.")}


def _frozen_now(name):
    """The frozen pre-feature deck of ``name`` with FEED_MOVED's one line
    (if any) replaced — what the writer must write today."""
    txt = FROZEN.get(name)
    if txt is None or name not in FEED_MOVED:
        return txt
    old, new = FEED_MOVED[name]
    if txt.count(old + "\n") != 1:
        return None
    return txt.replace(old + "\n", new + "\n")


#: Decks this feature must leave alone (byte for byte the pre-feature deck;
#: FEED_MOVED's one line aside).
UNCHANGED = ("whip_0", "whip_up_0p05", "whip_up_1p5", "whip_free_0p3",
             "whip_and_lying", "tall_0", "tall_unfed_up_2", "whip_topdown_0",
             "parasitic_0", "helix_0", "whip_lying_0p3", "whip_lying_1um",
             "tall_up_2_radial", "polyline_0", "arc_u_0p3")

COMPARED = set()


def _deck(ana, sol, path, report=None):
    from emstudio.solvers.nec2 import writer as W

    W.write_nec(ana, sol, path, report=report)
    with open(path) as fh:
        return fh.read()


def _write(wd, name, report=None):
    """(deck text, report) for one DOCS document, with the identity check
    that a report requested changes nothing."""
    import FreeCAD

    doc = FreeCAD.newDocument("cngate_" + name)
    try:
        ana, sol = DOCS[name](doc)
        rep = {}
        try:
            with_rep = _deck(ana, sol, os.path.join(wd, name + "_r.nec"),
                             report=rep)
            without = _deck(ana, sol, os.path.join(wd, name + ".nec"))
        except Exception as exc:                             # noqa: BLE001
            # Every one of these documents is one nec2c can run: a refusal
            # here is a failure of its own, not a crash of the gate.
            check("{0}: the writer writes it".format(name), False,
                  "{0}: {1}".format(type(exc).__name__, str(exc)[:200]))
            return "", {}
        check("{0}: the deck is the same with the report requested as without"
              .format(name), with_rep == without)
        return with_rep, rep
    finally:
        FreeCAD.closeDocument(doc.Name)


def _capture(wd):
    """The capture run (NEC2CONN_CAPTURE=<json path>): every DOCS deck as
    the tree under test writes it, for FROZEN. No checks."""
    import FreeCAD

    from emstudio.solvers.nec2 import writer as W

    out = {}
    for name in DOCS:
        doc = FreeCAD.newDocument("cngate_" + name)
        try:
            ana, sol = DOCS[name](doc)
            path = os.path.join(wd, name + ".nec")
            W.write_nec(ana, sol, path)
            with open(path) as fh:
                out[name] = fh.read()
        finally:
            FreeCAD.closeDocument(doc.Name)
    with open(CAPTURE, "w") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    print("captured {0} decks to {1}".format(len(out), CAPTURE))


def _refusals(nec, wd):
    import FreeCAD

    from emstudio.cosite import isolation
    from emstudio.solvers.nec2 import runner
    from emstudio.solvers.nec2 import writer as W

    print("-- 2. the product end to end: refused before the engine starts")
    doc = FreeCAD.newDocument("cngate_nearmiss")
    ana, sol = _nearmiss_doc(doc)
    path = os.path.join(wd, "nearmiss.nec")
    err = None
    try:
        W.write_nec(ana, sol, path)
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    msg = str(err or "")
    check("write_nec refuses the near-miss with a ConnectionModelError (a "
          "WireModelError)", isinstance(err, W.ConnectionModelError)
          and isinstance(err, W.WireModelError), repr(err)[:200])
    for phrase in ("NEC-2 cannot solve this model as drawn",
                   "The end of 'Long arm' Edge1 and the end of 'Stub' Edge1",
                   "(0, 0, 500) mm and (0, 0, 500.05) mm", "0.05 mm apart",
                   "Snap the two ends together"):
        check("  ...its message says: " + phrase, phrase in msg, msg[:300])
    check("  ...and no deck was written", not os.path.exists(path))

    # The deck it WOULD have written — the check switched off — is one nec2c
    # cannot run: the refusal is what stands between the user and exit 255.
    real = W.check_connections
    W.check_connections = lambda *a, **k: None
    try:
        W.write_nec(ana, sol, path)
    finally:
        W.check_connections = real
    with open(path) as fh:
        outcome, _txt = nec.run(fh.read().splitlines())
    check("  ...the deck it would have written makes {0} fail (a SEGMENT "
          "CONNECTION ERROR: nec2c exit 255, nec2++ exit 1)".format(ENGINE),
          outcome == "error", outcome)

    # Through runner.run, the path Run Solver takes: refused before ANY
    # solver process is constructed.
    started = []
    real_job = runner.SolverJob

    class _NoJob(object):
        def __init__(self, *a, **k):
            started.append(a)
            raise RuntimeError("a solver process was started")

    runner.SolverJob = _NoJob
    err = None
    try:
        runner.run(ana, sol, workdir=wd)
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    finally:
        runner.SolverJob = real_job
    check("runner.run raises the same refusal and starts no solver process",
          isinstance(err, W.ConnectionModelError) and not started
          and "'Stub' Edge1" in str(err), "{0!r}; started {1}".format(
              err, len(started)))
    FreeCAD.closeDocument(doc.Name)

    # The Isolation Matrix / Array Designer builder writes its own decks.
    doc = FreeCAD.newDocument("cngate_nearmiss2")
    ana, sol = _nearmiss_doc(doc, second_port=True)
    err = None
    try:
        isolation.build_multiport_model(ana, sol)
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    check("the Isolation Matrix / Array Designer builder refuses it too "
          "(IsolationModelError, same words)",
          isinstance(err, isolation.IsolationModelError)
          and "'Long arm' Edge1" in str(err) and "'Stub' Edge1" in str(err)
          and "Snap the two ends together" in str(err), repr(err)[:200])
    FreeCAD.closeDocument(doc.Name)

    # Ground-plane geometry nec2c refuses, by name.
    doc = FreeCAD.newDocument("cngate_below")
    ana, sol = _whip_doc(doc, -5.0)
    err = None
    try:
        W.build_wire_model_multi(ana, sol)
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    check("a whip 5 mm under the ground plane (beyond the 1 mm snap): refused "
          "by name ('Whip' Edge1 goes below the ground plane)",
          isinstance(err, W.ConnectionModelError)
          and "'Whip' Edge1 goes below the ground plane" in str(err),
          repr(err)[:200])
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.newDocument("cngate_inplane")
    ana, sol = _whip_doc(doc, 0.0, extra=[
        lambda dd: _line(dd, "Radial", "Radial", (0, 0, 0), (1000, 0, 0))])
    err = None
    try:
        W.build_wire_model_multi(ana, sol)
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    check("a radial drawn ON the ground plane: refused by name ('Radial' "
          "Edge1 lies in the ground plane)",
          isinstance(err, W.ConnectionModelError)
          and "'Radial' Edge1 lies in the ground plane" in str(err),
          repr(err)[:200])
    FreeCAD.closeDocument(doc.Name)


def _runner_counted(ana, sol, wd):
    """(result, error, solver processes started) of runner.run — the path
    Run Solver takes — every SolverJob it constructs counted, so "refused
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
        return runner.run(ana, sol, workdir=wd), None, len(started)
    except Exception as exc:                                 # noqa: BLE001
        return None, exc, len(started)
    finally:
        runner.SolverJob = real


def _t_run_check(label, ana, sol, wd, err, started, edges):
    """One check, nec2++ only: runner.run on a model with a wire ENDING on
    another's interior, which nec2++ refuses. EMStudio's measured build (the
    product names it "nec2++" by its exe hash): refused BEFORE any solver
    process, naming ``edges``, the line ending in nec2++'s own message for
    the deck. Any other nec2++: not pre-empted — nec2++ refuses the run
    itself and the error carries EMStudio's junction notes."""
    from emstudio.solvers import base
    from emstudio.solvers.nec2 import writer as W

    rep = {}
    path = os.path.join(wd, "t_run_ref.nec")
    W.write_nec(ana, sol, path, report=rep)          # nec2c's rule: written
    with open(path) as fh:
        pp = pp_predict(fh.read().splitlines())
    notes = W.junction_notes(rep.get("junctions") or [])
    msg = str(err or "")
    if PRODUCT_ENGINE == "nec2++":
        check("{0}: refused BEFORE any solver process for EMStudio's measured "
              "nec2++, naming {1}, ending in nec2++'s own message for this "
              "deck".format(label, " and ".join(edges)),
              isinstance(err, W.ConnectionModelError) and started == 0
              and bool(pp) and "(nec2++: {0}.)".format(pp) in msg
              and all(e in msg for e in edges),
              "{0!r}; {1} started".format(msg[:300], started))
    else:
        check("{0}: on a nec2++ EMStudio has NOT measured, not refused before "
              "the run — nec2++ refuses it itself ('{1}') and the error "
              "carries the junction note".format(label, pp),
              isinstance(err, base.SolverError)
              and not isinstance(err, W.ConnectionModelError)
              and started >= 1 and bool(pp)
              and pp in " ".join(msg.split()) and bool(notes)
              and "EMStudio's notes on the model it was given" in msg
              and all(n in msg for n in notes),
              "{0!r}; {1} started".format(msg[-300:], started))


def _snaps(nec, wd):
    import FreeCAD

    from emstudio.cosite import isolation
    from emstudio.solvers.nec2 import runner
    from emstudio.solvers.nec2 import writer as W

    print("-- 3. the ground snap")
    decks, reps = {}, {}
    for name in DOCS:
        decks[name], reps[name] = _write(wd, name)
        if name in UNCHANGED:
            COMPARED.add(name)
            same, noise = _same_deck(decks[name], _frozen_now(name))
            check("{0}: {1} the pre-feature deck{2}".format(
                name, _same_deck_words(noise),
                " (its EX card on the foot chord, the 2026-10-26 ruling)"
                if name in FEED_MOVED else ""), same,
                  "frozen deck missing" if _frozen_now(name) is None
                  else "")
    lines = {k: v.splitlines() for k, v in decks.items()}

    def base_z(name):
        gw = gw_wires(lines[name])
        return gw[0][2][2] if gw else None

    def snaps(name):
        return reps[name].get("ground_snaps") or []

    # (a) floating whip, 0.3 mm up (tolerance 0.143 mm).
    old = FROZEN.get("whip_up_0p3", "").splitlines()
    out0, txt0 = nec.run(lines["whip_0"])
    outo, txto = nec.run(old) if old else ("missing", "")
    outn, txtn = nec.run(lines["whip_up_0p3"])
    check("a fed whip drawn 0.3 mm up is written at z = 0 and fed on segment "
          "1: its deck is byte for byte the whip drawn at 0",
          decks["whip_up_0p3"].replace("whip_up_0p3", "") ==
          decks["whip_0"].replace("whip_0", "") and base_z("whip_up_0p3") == 0.0
          and ex_card(lines["whip_up_0p3"]) == (1, 1))
    check("  ...{0} grounds its base (I- of segment 1 = 1)".format(ENGINE),
          outn == "ran" and seg_table(txtn)[0][0] == 1, outn)
    z_old = zin(txto) if outo == "ran" else None
    z_new = zin(txtn) if outn == "ran" else None
    check("  ...where the pre-feature deck left it FLOATING (I- = 0) and "
          "fed beside the ground: Zin {0} vs {1} ohm".format(
              "{0:.4g}".format(z_old) if z_old is not None else "?",
              "{0:.4g}".format(z_new) if z_new is not None else "?"),
          outo == "ran" and seg_table(txto)[0][0] == 0
          and ex_card(old) == (1, 1) and z_new is not None
          and abs(z_old - z_new) > 10 * abs(z_new), outo)
    s = snaps("whip_up_0p3")
    check("  ...one snap recorded: the Whip's base, 'float', NEC-2's 0.143 mm",
          len(s) == 1 and s[0]["kind"] == "float"
          and s[0]["edges"] == ["'Whip' Edge1"]
          and abs(s[0]["nec_tol_m"] - 0.9997 / 7 * 1e-3) < 1e-12, repr(s))

    # (b) 0.3 mm UNDER: nec2c refused the old deck.
    old = FROZEN.get("whip_down_0p3", "").splitlines()
    outo, _t = nec.run(old) if old else ("missing", "")
    check("a whip drawn 0.3 mm UNDER the ground: written at 0 (the deck of "
          "the whip at 0), where the pre-feature deck made {0} stop "
          "(SEGMENT EXTENDS BELOW GROUND)".format(ENGINE),
          decks["whip_down_0p3"].replace("whip_down_0p3", "") ==
          decks["whip_0"].replace("whip_0", "") and outo == "geometry", outo)
    s = snaps("whip_down_0p3")
    check("  ...recorded as 'below'", len(s) == 1 and s[0]["kind"] == "below",
          repr(s))

    # (c) the reverse, on long segments: 2 mm up, NEC-2's tolerance 5.7 mm.
    old = FROZEN.get("tall_up_2", "").splitlines()
    outo, txto = nec.run(old) if old else ("missing", "")
    outb, txtb = nec.run(lines["tall_0"])
    check("a fed 40 m vertical drawn 2 mm up is written at 0 and fed at its "
          "BASE: byte for byte the vertical drawn at 0",
          decks["tall_up_2"].replace("tall_up_2", "") ==
          decks["tall_0"].replace("tall_0", "") and ex_card(lines["tall_up_2"])
          == (1, 1))
    nseg = gw_wires(old)[0][1] if old else 0
    check("  ...where the pre-feature deck fed its CENTRE (segment {0} of {1}) "
          "while {2} grounded it anyway (I- = 1), and Zin differed".format(
              ex_card(old)[1] if old else "?", nseg, ENGINE),
          outo == "ran" and outb == "ran" and ex_card(old) == (1, (nseg + 1) // 2)
          and seg_table(txto)[0][0] == 1
          and abs(zin(txto) - zin(txtb)) > 0.2 * abs(zin(txtb)), outo)
    s = snaps("tall_up_2")
    check("  ...recorded as 'nec_grounds', NEC-2's 5.71 mm",
          len(s) == 1 and s[0]["kind"] == "nec_grounds"
          and abs(s[0]["nec_tol_m"] - 39.998 / 7 * 1e-3) < 1e-12, repr(s))

    # (d) coincident ends move together.
    gw = gw_wires(lines["whip_and_slope"])
    out, txt = nec.run(lines["whip_and_slope"])
    check("a whip and a sloper drawn from one point 0.3 mm up: BOTH ends are "
          "written at z = 0, and {0} grounds both (I- = own segment)".format(
              ENGINE),
          len(gw) == 2 and gw[0][2][2] == 0.0 and gw[1][2][2] == 0.0
          and out == "ran" and seg_table(txt)[0][0] == 1
          and seg_table(txt)[gw[0][1]][0] == gw[0][1] + 1, repr(gw))
    s = snaps("whip_and_slope")
    check("  ...one snap, naming both edges", len(s) == 1 and sorted(
        s[0]["edges"]) == ["'Sloper' Edge1", "'Whip' Edge1"], repr(s))

    # (d2) a whip drawn TOP-DOWN: its base is the edge's second end.
    gw = gw_wires(lines["whip_topdown_0p3"])
    out, txt = nec.run(lines["whip_topdown_0p3"])
    check("a fed whip drawn top-down, base 0.3 mm up: written at 0 (the deck "
          "of the same whip drawn at 0) and fed on its LAST segment, which "
          "{0} grounds (I+ = own segment)".format(ENGINE),
          decks["whip_topdown_0p3"] == decks["whip_topdown_0"]
          and len(gw) == 1 and ex_card(lines["whip_topdown_0p3"]) == (1, gw[0][1])
          and out == "ran" and seg_table(txt)[-1][1] == gw[0][1], out)

    # (d3) an UNFED parasitic's base: snapped too, said so without a feed.
    out, txt = nec.run(lines["parasitic_up_0p3"])
    outo, txto = nec.run(FROZEN.get("parasitic_up_0p3", "").splitlines())
    gw = gw_wires(lines["parasitic_up_0p3"])
    s = snaps("parasitic_up_0p3")
    notes = W.ground_snap_notes(s)
    check("an UNFED parasitic whip 0.3 mm up: written at 0 (the deck with it "
          "drawn at 0), {0} grounds it, where the pre-feature deck left it "
          "floating".format(ENGINE), decks["parasitic_up_0p3"] == decks["parasitic_0"]
          and out == "ran" and outo == "ran" and len(gw) == 2
          and seg_table(txt)[gw[0][1]][0] == gw[0][1] + 1
          and seg_table(txto)[gw[0][1]][0] == 0, "{0} {1}".format(out, outo))
    check("  ...its note names it and says it floated, and does NOT say it "
          "is fed", len(notes) == 1 and "'Parasitic' Edge1" in notes[0]
          and "floated" in notes[0] and "fed there" not in notes[0],
          repr(notes)[:300])

    # (d4) a curve: only the vertex the user drew may move, never a chord's.
    hz, hu = gw_wires(lines["helix_0"]), gw_wires(lines["helix_up_0p3"])
    near = sum(1 for g in hz[1:] if 0.0 < g[2][2] <= 1e-3)
    same, noise = _same_deck(decks["helix_0"], _frozen_now("helix_0"))
    check("a helix drawn from z = 0: {0} the pre-feature deck (its EX card "
          "on the foot chord since the 2026-10-26 ruling), although {1} "
          "of its chord vertices lie within 1 mm of the ground (review: they "
          "were pulled onto it)".format(_same_deck_words(noise), near),
          near >= 2 and same)
    old_txt = FROZEN.get("helix_up_0p3", "").splitlines()
    old = gw_wires(old_txt)
    # every chord after the first, compared as the cards are WRITTEN (the
    # platform's float noise on an axis aside — see _same_deck)
    rest = lambda ls: "\n".join([l for l in ls if l.startswith("GW ")][1:])
    same, noise = _same_deck(rest(lines["helix_up_0p3"]), rest(old_txt))
    check("a helix drawn from 0.3 mm up: only its first point (the edge's "
          "own end) is written at 0; every chord vertex is where it was "
          "({0})".format(_same_deck_words(noise)),
          len(hu) == len(old) > 2 and hu[0][2][2] == 0.0
          and old[0][2][2] == 3e-4 and hu[0][3] == old[0][3] and same,
          "{0} chords".format(len(hu)))

    # (d4b) the U-shaped curve: its lowest chord vertices lie within 1 mm.
    gu = gw_wires(lines["arc_u_0p3"])
    low = min(min(g[2][2], g[3][2]) for g in gu) if gu else 1.0
    same, noise = _same_deck(decks["arc_u_0p3"], FROZEN.get("arc_u_0p3"))
    check("a curve hanging to {0:.3g} mm above the ground (its lowest point a "
          "chord vertex, both chords rising from it): {1} the pre-feature "
          "deck".format(low * 1e3, _same_deck_words(noise)), len(gu) > 10
          and 0.0 < low <= 1e-3 and same, "{0} chords".format(len(gu)))

    # (d5) a load on the fed edge follows the feed to the base.
    ld = [l for l in lines["tall_up_2_load"] if l.startswith("LD 0,")]
    check("a base coil on the fed 40 m vertical 2 mm up lands on the "
          "segment the feed moved to (segment 1)", len(ld) == 1
          and ex_card(lines["tall_up_2_load"]) == (1, 1)
          and ld[0].split(",")[2] == ld[0].split(",")[3] == "1", repr(ld))

    # (d6) HELD: a wire leaving the base level keeps the base where drawn.
    for name, kind, level in (
            ("whip_lying_0p3", "float", "'Lying radial' Edge1"),
            ("whip_lying_1um", "float", "'Lying radial' Edge1"),
            ("tall_up_2_radial", "nec_grounds", "'Level radial' Edge1")):
        out, _t = nec.run(lines[name])
        s = snaps(name)
        notes = W.ground_snap_notes(s)
        check("{0}: a wire leaves the base level, so the base is NOT moved "
              "(the deck is the pre-feature one, {1} runs it) and one note "
              "says why".format(name, ENGINE), out == "ran" and len(s) == 1
              and s[0]["moved"] is False and s[0]["kind"] == kind
              and s[0]["level_edges"] == [level] and len(notes) == 1
              and "was NOT written on the plane" in notes[0]
              and level in notes[0], "{0} {1}".format(out, repr(s)[:200]))

    # (e) nothing MOVED where nothing should move.
    held = ("whip_lying_0p3", "whip_lying_1um", "tall_up_2_radial")
    check("no snap recorded for any of the {0} decks left alone (bar the {1} "
          "held ones' notes)".format(len(UNCHANGED), len(held)),
          all(not snaps(n) for n in UNCHANGED if n not in held)
          and all(all(not x["moved"] for x in snaps(n)) for n in held),
          repr({n: snaps(n) for n in UNCHANGED if snaps(n)})[:300])
    check("every frozen deck that must not change was compared ({0} of {1})"
          .format(len(COMPARED), len(UNCHANGED)),
          COMPARED == set(UNCHANGED) and set(UNCHANGED) <= set(FROZEN))

    # (f) the run note, through runner.run (two nec2c runs: sweep + pattern).
    doc = FreeCAD.newDocument("cngate_note")
    ana, sol = _whip_doc(doc, 0.3)
    res = runner.run(ana, sol, workdir=wd)
    notes = [n for n in (res.meta.get("notes") or []) if "ground plane" in n]
    want = ("'Whip' Edge1: the base at (0, 0, 0.3) mm", "drawn 0.3 mm above",
            "is written ON it (z = 0)", "'Whip' Edge1 is fed there as a "
            "monopole", "0.143 mm for this 143 mm segment", "floated")
    check("runner.run: one ground note, with the edge, the point, the 0.143 mm "
          "and why", len(notes) == 1 and all(w in notes[0] for w in want),
          repr(notes)[:400])
    check("  ...and the meta record beside it", len(
        res.meta.get("ground_snaps") or []) == 1)
    FreeCAD.closeDocument(doc.Name)
    for name, want in (
            ("whip_down_0p3", ("drawn 0.3 mm BELOW the ground plane",
                               "would have stopped with an error",
                               "'Whip' Edge1 is fed there")),
            ("tall_up_2", ("2 mm above the ground plane",
                           "'Mast' Edge1 is fed at its base", "5.71 mm",
                           "otherwise have fed it at its centre"))):
        doc = FreeCAD.newDocument("cngate_note_" + name)
        ana, sol = DOCS[name](doc)
        res = runner.run(ana, sol, workdir=wd)
        notes = [n for n in (res.meta.get("notes") or [])
                 if "ground plane" in n]
        check("runner.run, {0}: one ground note saying {1}".format(
            name, " / ".join(want)), len(notes) == 1
            and all(w in notes[0] for w in want), repr(notes)[:300])
        FreeCAD.closeDocument(doc.Name)
    # A junction note and a ground note in ONE run: both reach the results.
    # (nec2++ cannot run this model — the strap ENDS on the whip's interior:
    # there the run is refused, before it for EMStudio's measured build.)
    doc = FreeCAD.newDocument("cngate_note_both")
    ana, sol = _whip_doc(doc, 0.3, extra=[
        lambda dd: _line(dd, "Strap", "Strap", (0, 0, 500), (300, 0, 500))])
    res, err, started = _runner_counted(ana, sol, wd)
    if ENGINE == "nec2++":
        _t_run_check("runner.run with a junction AND a snapped base", ana,
                     sol, wd, err, started, ("'Strap' Edge1", "'Whip' Edge1"))
    else:
        notes = (res.meta.get("notes") or []) if res is not None else []
        check("runner.run with a junction AND a snapped base: both notes, the "
              "junction note first", len(notes) == 2
              and "is NOT connected to" in notes[0]
              and "ground plane" in notes[1],
              repr(notes if res is not None else err)[:300])
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.newDocument("cngate_note2")
    ana, sol = _tall_doc(doc, 2.0)
    wires = W.build_wire_model_multi(ana, sol)[0]
    notes = W.ground_snap_notes(W.ground_snap_report(wires, W._edge_labels(ana)))
    check("the long-segment note says NEC-2 grounds it and it is fed at its "
          "base", len(notes) == 1 and "fed at its base" in notes[0]
          and "5.71 mm" in notes[0] and "(0, 0, 2) mm" in notes[0],
          repr(notes)[:300])
    FreeCAD.closeDocument(doc.Name)

    # (g) the Isolation Matrix / Array Designer builder snaps the same way.
    doc = FreeCAD.newDocument("cngate_iso")
    a = _line(doc, "WhipA", "Whip A", (0, 0, 0.3), (0, 0, 1000))
    b = _line(doc, "WhipB", "Whip B", (2000, 0, 0.3), (2000, 0, 1000))
    ana, sol = _analysis(doc, [a, b], [a, b], 70e6, 80e6, ground=True)
    wires, ports, _x = isolation.build_multiport_model(ana, sol)
    notes = isolation.ground_snap_notes(ana, wires)
    check("isolation builder: both whips' bases written at z = 0, both fed "
          "on segment 1, and one note each",
          [w["p1"][2] for w in wires] == [0.0, 0.0]
          and [p["feed_seg"] for p in ports] == [1, 1] and len(notes) == 2
          and "'Whip A' Edge1" in notes[0]
          and all("fed there as a monopole" in n for n in notes),
          repr(notes)[:200])
    res = isolation.isolation_matrix(ana, sol, workdir=wd)
    text = isolation.summary_text(res)
    check("isolation_matrix: its result carries the two notes, and its "
          "summary prints them", res.get("notes") == notes
          and text.count("NOTE: ") == 2, repr(res.get("notes"))[:200])
    array_system = _array_system("Array Designer warnings")
    if array_system is not None:
        arr = array_system.drive_array(ana, sol, [1.0, 1.0], 75e6,
                                       workdir=wd, pattern=False)
        got = [w for w in arr["warnings"] if "ground plane" in w]
        check("Array Designer: the two notes are among its warnings, once "
              "each", got == notes, repr(got)[:200])
    FreeCAD.closeDocument(doc.Name)
    # Long segments: the Isolation Matrix feeds at the BASE after the snap.
    doc = FreeCAD.newDocument("cngate_iso_tall")
    a = _line(doc, "MastA", "Mast A", (0, 0, 2), (0, 0, 40000))
    b = _line(doc, "MastB", "Mast B", (60000, 0, 2), (60000, 0, 40000))
    ana, sol = _analysis(doc, [a, b], [a, b], 1.7e6, 1.9e6, ground=True)
    wires, ports, _x = isolation.build_multiport_model(ana, sol)
    check("isolation builder, two fed 40 m verticals 2 mm up: bases at 0 and "
          "both fed on segment 1 (the centre before the snap)",
          [w["p1"][2] for w in wires] == [0.0, 0.0]
          and [p["feed_seg"] for p in ports] == [1, 1]
          and all(w["nseg"] > 3 for w in wires), repr(
              [(p["feed_seg"], w["nseg"]) for p, w in zip(ports, wires)]))
    FreeCAD.closeDocument(doc.Name)


# ---------------------------------------------------------------------------
# 4. nec2++'s intersection refusal — the Windows engine
# ---------------------------------------------------------------------------
_PP_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data",
                        "nec2pp_intersections")

#: nec2++'s OWN verdicts, frozen (data/nec2pp_intersections/README.txt):
#: file -> (sha256, decks). A changed file fails here before it can make the
#: model "agree" with it; a re-measurement is a new file and a new line.
PP_CORPORA = {
    "record_2026-10-19.json": (
        "daedfdf84ff769b9cbda86b25390386c726e09ea3638bb6127813201f733d762",
        726),
    "vm_2026-10-20.json": (
        "c61226e119b5a2a54c5c6dfa443a342e1379865f3a247e4b93ab9496c87ba423",
        437),
    # The review round's decks (gate review, 2026-10-20): the tolerances the
    # first two left without an edge pair — the end-to-end skip's radius, the
    # FIRST midpoint's place, the pruning pad's oblique corner — and decks
    # where only the arithmetic decides (exact boundaries; searched decks
    # where a re-arranged sum, hypot, x1 for parametrize(1.0) or a plain
    # |x1-x0|^2 would flip the verdict). Predicted before the run.
    "review_2026-10-20.json": (
        "4f5f632af0d54d6e0f1adc06331b6748c73143a8f8bde617c561eeb02956df65",
        33),
}


def _pp_cards(gw_lines):
    """(cards, tags) from GW card text, read as nec2++ reads it: the fields
    after the mnemonic, split on commas and blanks — two integers (tag,
    segments) and the reals."""
    cards, tags = [], []
    for line in gw_lines:
        f = [x for x in re.split(r"[ ,]+", line[2:].strip()) if x]
        v = [float(x) for x in f[2:9]]
        tags.append(int(f[0]))
        cards.append((tuple(v[0:3]), tuple(v[3:6]), v[6], int(f[1])))
    return cards, tags


def _pp_first(cards, tags=None):
    """The message nec2++ would stop on, per the product's model ("" none)."""
    from emstudio.solvers.nec2 import writer as W

    found = W.nec2pp_card_intersections(cards, tags)
    return (found[0]["nec2pp"] if found else ""), found


def _pp_corpus():
    import hashlib

    print("-- 4a. nec2++'s intersection rule against nec2++'s OWN verdicts "
          "(Windows VM, every file frozen)")
    kinds, outcomes, by_name = {}, {}, {}
    for fname, (sha, n_want) in sorted(PP_CORPORA.items()):
        path = os.path.join(_PP_DATA, fname)
        with open(path, "rb") as fh:
            raw = fh.read()
        decks = json.loads(raw.decode("utf-8"))["decks"]
        check("{0}: the frozen verdicts as recorded (sha256 {1}..., {2} "
              "decks)".format(fname, sha[:12], n_want),
              hashlib.sha256(raw).hexdigest() == sha and len(decks) == n_want,
              "{0}, {1} decks".format(hashlib.sha256(raw).hexdigest()[:12],
                                      len(decks)))
        refused_ok = refused_n = clean_ok = clean_n = 0
        wrong = []
        for name, d in sorted(decks.items()):
            got, found = _pp_first(*_pp_cards(d["gw"]))
            by_name[name] = got
            outcomes[d["outcome"]] = outcomes.get(d["outcome"], 0) + 1
            if d["outcome"] == "intersects":
                refused_n += 1
                refused_ok += got == d["nec2pp"]
                for f in found[:1]:
                    key = f["kind"] if f["kind"] != "overlap" else (
                        "overlap_first" if f["end"] == 1 else "overlap_last")
                    kinds[key] = kinds.get(key, 0) + 1
            else:
                clean_n += 1
                clean_ok += got == ""
            if got != d["nec2pp"]:
                wrong.append((name, d["outcome"], d["nec2pp"], got))
        check("{0}: every deck nec2++ refused as intersecting ({1}) is "
              "refused by the model, with nec2++'s exact message — the same "
              "test, the same wire and tag numbers".format(fname, refused_n),
              refused_ok == refused_n and refused_n > 0,
              "{0}/{1}; e.g. {2}".format(refused_ok, refused_n, wrong[:2]))
        check("{0}: every deck nec2++ did NOT refuse that way ({1}: it ran, "
              "or failed AFTER its intersection checks) is passed by the "
              "model".format(fname, clean_n),
              clean_ok == clean_n and clean_n > 0,
              "{0}/{1}; e.g. {2}".format(clean_ok, clean_n, wrong[:2]))
    # Enough of every shape that a rule which misses one cannot pass by the
    # corpus lacking it. The outcomes are nec2++'s; the shape of each refusal
    # is the model's reading of it (measured: 166 ends on interiors, 155
    # crossings, 32 first- and 4 last-segment midpoints, 697 decks that ran)
    # — so a model that reclassified, say, every T as a crossing fails here
    # even if its first message still matched.
    check("the verdicts cover every shape of the rule: ends on interiors "
          "(>= 150), crossings (>= 150), first-segment midpoints (>= 25), "
          "last-segment midpoints (>= 4), and decks that RAN (>= 650)",
          kinds.get("tee", 0) >= 150 and kinds.get("cross", 0) >= 150
          and kinds.get("overlap_first", 0) >= 25
          and kinds.get("overlap_last", 0) >= 4
          and outcomes.get("ran", 0) >= 650,
          "{0}; outcomes {1}".format(kinds, outcomes))
    # The tolerance edges, by name: the near-case set's (each from both
    # sides) and the review round's. Every deck already had to match nec2++
    # above; naming them makes the coverage readable and a lost deck loud.
    edges = [
        ("an end 0.9 mm short of a 1 mm wire's axis (its own direction)",
         "h04_T_short_0.9mm", True),
        ("...1.1 mm short", "h05_T_short_1.1mm", False),
        ("an end 1.9 mm BESIDE the axis (radii added: 2 mm)",
         "h08_T_beside_1.9mm", True),
        ("...2.1 mm beside", "h09_T_beside_2.1mm", False),
        ("unequal radii: 4 mm short of a 5 mm mast (the OTHER wire's "
         "radius widens the span)", "h12_T_thickmast_short_4.0mm", True),
        ("...6 mm short", "h13_T_thickmast_short_6.0mm", False),
        ("an end on the axis 0.9 mm below a mast's TOP end",
         "h15_T_below_top_0.9mm", False),
        ("...1.1 mm below", "h16_T_below_top_1.1mm", True),
        ("a crossing 1.9 mm off the axis", "h21_X_offset_1.9mm", True),
        ("...2.1 mm off", "h22_X_offset_2.1mm", False),
        ("parallel wires 0.9 mm apart (a midpoint inside the radius)",
         "h27_O_parallel_0.9mm", True),
        ("...1.1 mm apart", "h28_O_parallel_1.1mm", False),
        ("a 3.8 mm stub off a 2 mm wire's END (LAST midpoint 1.9 mm out)",
         "h31_O_stub_3.8mm", True),
        ("...4.2 mm (2.1 mm out)", "h32_O_stub_4.2mm", False),
        ("a ZERO-length wire: nec2++ compares a NaN and refuses the next",
         "h34_Z_zero_length", True),
        ("the fix: the mast split at the T, three ends meeting",
         "h37_T_boom_vertex_split", False),
        # -- review round: the end-to-end SKIP (an end within the EARLIER
        # wire's radius of its end turns that midpoint test off) ...
        ("a fold-back starting 0.9 mm from a 1 mm wire's END, its first "
         "midpoint inside it: skipped, two ends meet", "k01_skip_first_0.9r",
         False),
        ("...starting 1.1 mm from it", "k02_skip_first_1.1r", True),
        ("the LAST end 0.9 mm from that wire's START", "k03_skip_last_0.9r",
         False),
        ("...1.1 mm", "k04_skip_last_1.1r", True),
        ("the skip is the EARLIER wire's radius (2 mm; the new one 0.5): "
         "1.8 mm from its end", "k05_skip_thick_1.8mm", False),
        ("...2.2 mm", "k06_skip_thick_2.2mm", True),
        ("the same pair in the other deck order: 0.45 mm (r 0.5 mm)",
         "k07_skip_order_0.45mm", False),
        ("...0.55 mm", "k08_skip_order_0.55mm", True),
        ("an end EXACTLY the earlier wire's radius from its end (strict <: "
         "not skipped)", "x03_skip_exactly_r", True),
        ("...0.999 mm from it (skipped)", "x04_skip_just_inside_r", False),
        # ... where the FIRST-segment midpoint sits (h31/h32: the LAST one).
        ("a stub drawn TO a 2 mm wire's end, its FIRST midpoint 1.95 mm out",
         "m01_first_mid_3.9mm", True),
        ("...its FIRST midpoint 2.05 mm out", "m02_first_mid_4.1mm", False),
        ("a stub drawn FROM that end, its LAST midpoint 1.95 mm out",
         "m03_last_mid_3.9mm", True),
        ("...its LAST midpoint 2.05 mm out", "m04_last_mid_4.1mm", False),
        # ... the pair test at EXACTLY the radii added (d > ra + rb).
        ("a crossing with the centre lines EXACTLY 2 mm apart (radii 1 mm)",
         "x01_cross_exactly_2mm", True),
        ("...0.1 um further", "x02_cross_2mm_plus", False),
        # ... the oblique corner the pruning pad must keep.
        ("an oblique end 0.9 r short and 1.9 r beside a wire's axis (boxes "
         "2.1 r apart on x)", "p01_pad_oblique_0.9_1.9", True),
        ("...0.9 r short, 2.1 r beside", "p02_pad_oblique_0.9_2.1", False),
        ("...1.1 r short, 1.9 r beside", "p03_pad_oblique_1.1_1.9", False),
    ]
    for words, name, refused in edges:
        check("  edge: {0} — {1}, as nec2++".format(
            words, "refused" if refused else "passed"),
            name in by_name and bool(by_name[name]) == refused,
            repr(by_name.get(name)))
    # The searched decks: on each, a plausible re-arrangement of the
    # arithmetic gives the OTHER verdict (recorded with the deck); nec2++
    # sided with the transcription on every one (checked above, per file).
    # Named here so a corpus that lost them cannot pass: R05 '>=' for '>'
    # is x01 above; no deck was found for R28 (int_solve's sum order, 100,000
    # tries) — that one rests on reading the source.
    searched = sorted(n for n in by_name if n.startswith("u_"))
    per = {v: sum(1 for n in searched if n.startswith("u_" + v + "_"))
           for v in ("R29", "R30", "R31")}
    check("  the arithmetic decides: decks where parametrize(1.0) taken as "
          "x1 (R29), hypot for Eigen's norm (R30) or |x1-x0|^2 for the point "
          "test's expanded denominator (R31) would flip nec2++'s verdict — "
          "at least 4 each, each matched above", all(
              n >= 4 for n in per.values()), repr(per))
    _pp_pruning(PP_CORPORA)
    _pp_hint_bound()


def _pp_brute(cards, pad):
    """Every pair (j, i), j < i — what nec2++ itself tests (no pruning)."""
    return [(j, i) for i in range(len(cards)) for j in range(i)]


def _pp_pruning(corpora):
    """The candidate pruning in front of the rule (``_pp_candidates``, boxes
    widened by 2 x the largest radius) must never drop a pair either test
    can refuse. Nothing checked that (gate review, 2026-10-20: the pad
    HALVED passed the gate — no corpus refusal lay in the band beyond
    r_max, though oblique ones can): every corpus deck, the constructed
    oblique cases and 400 seeded oblique near-misses are judged with the
    pruning and with ALL pairs, and must agree exactly; and the set must
    hold refusals whose boxes are more than 2 x r_max apart — the band a
    halved pad (1 x r_max on each box) would drop — or it proves nothing
    about the pad."""
    from emstudio.solvers.nec2 import writer as W

    decks = []
    for fname in sorted(corpora):
        with open(os.path.join(_PP_DATA, fname), "rb") as fh:
            for d in json.loads(fh.read().decode("utf-8"))["decks"].values():
                decks.append(_pp_cards(d["gw"]))
    rnd = random.Random(20261020)
    for _k in range(400):
        # An end in the oblique CORNER of the rule, the reviewer's
        # construction: the through wire along a coordinate axis, the T in
        # the plane of the other two, its end short of the axis along its
        # own direction by s x that wire's radius and beside it by b x the
        # radii added, the T's direction turned so that displacement lies
        # along ONE coordinate axis — the boxes then sit sqrt((s rt)^2 +
        # (b (rt + rb))^2) apart on it: up to 2.24 r for equal radii, past
        # the 2 r a halved pad keeps.
        rt = rnd.choice((0.0005, 0.001, 0.002))
        rb = rt if rnd.random() < 0.7 else rnd.choice((0.0005, 0.001, 0.002))
        sh, be = rnd.uniform(0.5, 1.1), rnd.uniform(0.5, 1.1)
        th = math.atan2(be * (rt + rb), sh * rt)
        # Local frame: axis along Y, displacement along +X, T in X-Z.
        u = (math.cos(th), 0.0, -math.sin(th))     # the T's direction
        w = (math.sin(th), 0.0, math.cos(th))      # beside: the lines' normal
        perm = rnd.choice(((0, 1, 2), (1, 2, 0), (2, 0, 1), (1, 0, 2),
                           (0, 2, 1), (2, 1, 0)))
        sgn = [rnd.choice((-1.0, 1.0)) for _i in range(3)]
        off = (rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0, 1))

        def place(p, perm=perm, sgn=sgn, off=off):
            q = [0.0, 0.0, 0.0]
            for i in range(3):
                q[perm[i]] = sgn[i] * p[i]
            return tuple(float("{0:.6g}".format(off[k] + q[k]))
                         for k in range(3))
        disp = tuple(sh * rt * u[k] + be * (rt + rb) * w[k] for k in range(3))
        L = rnd.uniform(0.2, 0.8)
        thr = (place((disp[0], -0.4, disp[2])), place((disp[0], 0.4, disp[2])),
               rt, rnd.randint(3, 11))
        tee = (place(tuple(-L * u[k] for k in range(3))),
               place((0.0, 0.0, 0.0)), rb, rnd.randint(1, 7))
        decks.append(([thr, tee] if rnd.random() < 0.5 else [tee, thr], None))
    real = W._pp_candidates
    differ, margin = [], 0
    for cards, tags in decks:
        pruned = W.nec2pp_card_intersections(cards, tags)
        W._pp_candidates = _pp_brute
        try:
            every = W.nec2pp_card_intersections(cards, tags)
        finally:
            W._pp_candidates = real
        if pruned != every:
            differ.append(cards[:2])
        if every and len(cards) == 2:
            r_max = max(c[2] for c in cards)
            gap = max(max(min(c[0][k], c[1][k]) for c in cards)
                      - min(max(c[0][k], c[1][k]) for c in cards)
                      for k in range(3))
            margin += gap > 2.0 * r_max
    check("the pruning drops no refusal: {0} decks (every corpus deck, the "
          "oblique cases, 400 seeded oblique near-misses) judged with it and "
          "with ALL pairs give the same list".format(len(decks)),
          not differ, "{0} differ, e.g. {1}".format(len(differ), differ[:1]))
    check("  ...and the set holds refusals whose boxes are more than 2 x "
          "r_max apart on an axis (the band a halved pad would drop): >= 20",
          margin >= 20, "{0}".format(margin))


def _unit(v):
    m = math.sqrt(sum(c * c for c in v))
    return tuple(c / m for c in v)


def _pp_hint_bound():
    """The T message's clearance hint — "keep that end more than 2 x (the
    two radii added) from it" — must be ENOUGH: an end oblique to the other
    wire's axis is refused from up to sqrt(r_through^2 + (ra + rb)^2) away
    (short of it by up to that wire's radius along its own direction, beside
    it by up to the radii added). Nothing checked the number (gate review:
    halved, it passed — and 2 mm for two 1 mm wires is wrong advice). For
    three radius pairs: ends at the hint's distance, at every angle on the
    near side, pass; an end at 0.98 of that oblique bound is refused (so
    half the hint would not be enough)."""
    from emstudio.solvers.nec2 import writer as W

    bad, tight = [], 0
    for rt, rb in ((0.001, 0.001), (0.005, 0.0005), (0.0005, 0.005)):
        thr = ((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), rt, 10)
        hint = 2.0 * (rt + rb)
        for deg in range(0, 91, 5):
            a = math.radians(deg)
            # Short of the axis along the T's own direction (x) by
            # hint*cos, beside it (y) by hint*sin — the near side only (an
            # end pushed PAST the axis is a crossing, not a clearance).
            e = (hint * 1.001 * math.cos(a), hint * 1.001 * math.sin(a), 0.55)
            tee = (e, (e[0] + 0.5, e[1], e[2]), rb, 5)
            if W.nec2pp_card_intersections([thr, tee]):
                bad.append((rt, rb, deg))
        far = math.sqrt(rt * rt + (rt + rb) ** 2) * 0.98
        a = math.atan2(rt + rb, rt)
        e = (far * math.cos(a), far * math.sin(a), 0.55)
        tight += bool(W.nec2pp_card_intersections(
            [thr, (e, (e[0] + 0.5, e[1], e[2]), rb, 5)]))
    check("the T message's clearance (twice the two radii added) is enough at "
          "every angle, for three radius pairs, and the oblique bound it "
          "covers is real (an end at 0.98 of it refused, each pair)",
          not bad and tight == 3, "too close: {0}; tight {1}/3".format(
              bad[:3], tight))


def _pp_doc(doc, case):
    """Documents for part 4, 140-145 MHz (a 1 m wire is 10 segments of
    100 mm, so 500 mm is a segment END). Every wire radius 1 mm. Object
    NAMES differ from their Labels ("PpL1" vs "Mast"), so a message that
    printed the internal name instead of the Label would fail here."""
    n = [0]

    def line(label, p1, p2):
        n[0] += 1
        return _line(doc, "PpL{0}".format(n[0]), label, p1, p2)

    mast = lambda: line("Mast", (0, 0, 0), (0, 0, 1000))
    boom = lambda p, label="Boom": line(label, p, (p[0] + 500, p[1], p[2]))
    if case == "tee":            # the gate's T exactly onto a mast boundary
        b = boom((0, 0, 500))
        return _analysis(doc, [mast(), b], [b], 140e6, 145e6)
    if case == "tee_short":      # 1.5 mm short of the axis: nec2++ runs it
        b = boom((1.5, 0, 550))
        return _analysis(doc, [mast(), b], [b], 140e6, 145e6)
    if case == "fixed":          # the fix: the mast drawn as two edges
        lo = line("Mast lower", (0, 0, 0), (0, 0, 500))
        hi = line("Mast upper", (0, 0, 500), (0, 0, 1000))
        b = boom((0, 0, 500))
        return _analysis(doc, [lo, hi, b], [b], 140e6, 145e6)
    if case == "cross":
        bar = line("Bar", (-250, 0, 550), (250, 0, 550))
        return _analysis(doc, [mast(), bar], [bar], 140e6, 145e6)
    if case == "overlap":
        a = line("Wire A", (0, 0, 0), (0, 0, 1000))
        b = line("Wire B", (0, 0, 500), (0, 0, 1500))
        return _analysis(doc, [a, b], [a], 140e6, 145e6)
    if case == "forum":          # a shield drawn from a dipole's feed point
        d = line("Dipole", (0, 0, -500), (0, 0, 500))
        s = line("Shield", (0, 0, 0), (-500, 0, 0))
        return _analysis(doc, [d, s], [d], 140e6, 145e6)
    if case == "iso_tee":        # two ports, the second boom T'd on
        m = line("Mast", (0, 0, -500), (0, 0, 500))
        b = boom((0, 0, 0))
        return _analysis(doc, [m, b], [m, b], 140e6, 145e6)
    if case == "iso_short":      # two ports, an end 1.5 mm short (noted)
        m = line("Mast", (0, 0, -500), (0, 0, 500))
        b = boom((1.5, 0, 200))
        return _analysis(doc, [m, b], [m, b], 140e6, 145e6)
    if case == "dipole":
        d = line("Dipole", (0, 0, -500), (0, 0, 500))
        return _analysis(doc, [d], [d], 140e6, 145e6)
    # A T onto a centre-fed dipole (11 segments of 90.9 mm; the feed's is
    # segment 6, -45.45..+45.45 mm) OFF the feed's segment: splitting the
    # dipole there would move its feed (engine review, 2026-10-20: the
    # message used to say "draw it as two edges").
    if case == "fed_t_off":
        d = line("Dipole", (0, 0, -500), (0, 0, 500))
        s = line("Shield", (0, 0, 250), (-500, 0, 250))
        return _analysis(doc, [d, s], [d], 140e6, 145e6)
    if case == "fed_t_boundary":     # ON the feed segment's upper END
        z = 1000.0 / 22.0
        d = line("Dipole", (0, 0, -500), (0, 0, 500))
        s = line("Shield", (0, 0, z), (-500, 0, z))
        return _analysis(doc, [d, s], [d], 140e6, 145e6)
    if case == "fed_t_fix":          # the fix those words give: THREE edges
        lo = line("Dipole lower", (0, 0, -500), (0, 0, -250))
        mid = line("Dipole", (0, 0, -250), (0, 0, 250))
        hi = line("Dipole upper", (0, 0, 250), (0, 0, 500))
        s = line("Shield", (0, 0, 250), (-500, 0, 250))
        return _analysis(doc, [lo, mid, hi, s], [mid], 140e6, 145e6)
    if case == "whip_t":             # a grounded whip, fed at its base
        w = line("Whip", (0, 0, 0), (0, 0, 1000))
        s = line("Strap", (0, 0, 500), (500, 0, 500))
        return _analysis(doc, [w, s], [w], 70e6, 80e6, ground=True)
    raise KeyError(case)


class _Backend(object):
    """find_backend("nec2") answering a chosen executable — the engine is
    named from it exactly as on a user's machine (base.nec2_engine), and a
    FreeCAD preference on this box cannot override it."""

    def __init__(self, exe, version=""):
        from emstudio.setup import solvers as solver_setup
        self.mod = solver_setup
        self.real = solver_setup.find_backend
        self.info = solver_setup.SolverInfo(solver_setup.BACKENDS["nec2"],
                                            exe, version, "gate")

    def __enter__(self):
        self.mod.find_backend = lambda key: (
            self.info if key == "nec2" else self.real(key))
        return self

    def __exit__(self, *exc):
        self.mod.find_backend = self.real


#: Windows cannot run a "#!/bin/sh" script; it runs a .cmd file through
#: cmd.exe when it is the program a process is started with (as the
#: product's SolverJob starts a solver). So on Windows each stand-in is
#: "<name>.cmd" with a body of its own — the name still starts "nec2++" or
#: "nec2c", which is what base.nec2_engine reads when a hash is not
#: registered. POSIX vs Windows is the only distinction that matters here:
#: Linux and macOS both run the sh script.
_WIN = sys.platform == "win32"


def _stand_in(wd, name, body, sub="", win=None):
    """An executable script ``wd/standin_<name><sub>/<name>`` (the NAME is
    what tells an engine that only calls itself one) running ``body``
    (POSIX sh) — or, on Windows, ``<name>.cmd`` running ``win`` (cmd.exe)."""
    d = os.path.join(wd, "standin_" + name.replace("+", "p") + sub)
    os.makedirs(d, exist_ok=True)
    if _WIN:
        if win is None:
            raise RuntimeError("stand-in {0!r}: no Windows body".format(name))
        path = os.path.join(d, name + ".cmd")
        with open(path, "w") as fh:
            fh.write("@echo off\r\n" + win + "\r\n")
        return path
    path = os.path.join(d, name)
    with open(path, "w") as fh:
        fh.write("#!/bin/sh\n" + body + "\n")
    os.chmod(path, 0o755)
    return path


def _pass_on(exe):
    """A stand-in body (sh, cmd) that hands its arguments to ``exe``."""
    return ('exec "{0}" "$@"'.format(exe), '"{0}" %*'.format(exe))


def _copy_as(path, name):
    """A byte-identical copy of ``path`` under another file name."""
    d = os.path.join(os.path.dirname(os.path.dirname(path)),
                     "copy_" + name.replace("+", "p"))
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, name)
    shutil.copyfile(path, out)
    os.chmod(out, 0o755)
    return out


def _sha256_file(path):
    """The file's SHA-256 — computed HERE, not by the product's own
    ``base._exe_sha256``, so a broken product hash cannot agree with itself."""
    import hashlib

    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


#: Stand-in hashes part 4 adds to base.NEC2PP_MEASURED_BUILDS; main()
#: removes them whatever happens, so nothing outlives the gate's process
#: state (a later part, or a gate run in the same interpreter).
_REGISTERED = []


def _pp_product(nec, wd):
    import FreeCAD

    from emstudio import commands as C
    from emstudio.cosite import isolation
    from emstudio.solvers import base
    from emstudio.solvers.nec2 import runner
    from emstudio.solvers.nec2 import writer as W

    print("-- 4b. the product: refused before nec2++ starts, in your names")
    PP = W.NEC2PP_ENGINE
    UN = base.NEC2PP_UNMEASURED

    # -- the engine, named from the binary (base.nec2_engine) -------------
    # Only a nec2++ BUILD EMStudio has measured gets nec2++'s rule — told by
    # the executable's SHA-256 (base.NEC2PP_MEASURED_BUILDS), because
    # necpp's master replaced the intersection test after v2.3.4 and still
    # calls itself 2.3.4 (docs review, 2026-10-20). Anything that merely
    # CALLS itself nec2++ is an unmeasured build: nec2c's rule alone.
    link_dir = os.path.join(wd, "enginelink")
    os.makedirs(link_dir, exist_ok=True)
    target = os.path.join(link_dir, "nec2++")
    with open(target, "w") as fh:
        fh.write("")
    link = os.path.join(link_dir, "nec2c")
    linked = ""
    try:
        if not os.path.lexists(link):
            os.symlink(target, link)
    except OSError as exc:
        # Windows without the symlink privilege (no admin, no Developer
        # Mode): the row is left out, and the check line says so.
        linked = " (no symlink row here: {0})".format(exc)
    vm_version = "nec2++ 2.3.4 [2026-08-03] compiler: 15.2.0"   # the VM's -v
    named = [
        ("/usr/bin/nec2c", "nec2c 1.3.1", "nec2c"),
        ("C:\\Users\\u\\AppData\\Local\\EMStudio\\solvers\\nec2\\nec2++.exe",
         "", UN),
        ("/home/u/opt/necpp-build/src/nec2++", "", UN),
        (link, "", UN),
        ("/usr/local/bin/nec2", vm_version, UN),
        ("/usr/local/bin/nec2", "", "nec2c"),
        ("", "", ""),
    ]
    if linked:
        named = [row for row in named if row[0] != link]
    got = [base.nec2_engine(p, v) for p, v, _w in named]
    check("nec2_engine: a binary that only CALLS itself nec2++ — the Windows "
          "path nec2++.exe{0}, a CMake nec2++, {1}a 'nec2' whose -v line is "
          "nec2++'s — is an UNMEASURED nec2++ (nec2c's rule alone); nec2c "
          "and a plain 'nec2' are nec2c; nothing resolved is ''{2}".format(
              "" if _WIN else " (not on this host)",
              "" if linked else "a 'nec2c' symlink to an empty 'nec2++', ",
              linked), got == [w for _p, _v, w in named], repr(got))
    # The build EMStudio ships IS one it measured: the exe hash in tests/
    # smoke.py's provenance row for the zip the Windows install plan pins
    # must be in NEC2PP_MEASURED_BUILDS — so a re-published binary goes red
    # here until its verdicts are measured, instead of losing the refusal on
    # every Windows machine without a word.
    import ast
    from emstudio.setup import solvers as solver_setup

    smoke = os.path.join(_ROOT, "tests", "smoke.py")
    rows = None
    with open(smoke) as fh:
        for node in ast.parse(fh.read()).body:
            if isinstance(node, ast.Assign) and any(
                    getattr(t, "id", "") == "_NEC2PP_BUILDS"
                    for t in node.targets):
                rows = ast.literal_eval(node.value)
    plan = solver_setup.WIN_INSTALL_PLANS.get("nec2") or {}
    row = (rows or {}).get(plan.get("sha256"))
    check("the nec2++ build the Windows install ships (its provenance row in "
          "tests/smoke.py, by the plan's zip sha256) is a MEASURED build: its "
          "exe SHA-256 is in base.NEC2PP_MEASURED_BUILDS",
          bool(row) and row.get("exe_sha256") in base.NEC2PP_MEASURED_BUILDS,
          "row {0}; measured {1}".format(
              (row or {}).get("exe_sha256", "")[:12],
              [h[:12] for h in base.NEC2PP_MEASURED_BUILDS]))

    # -- the writer: refused for nec2++, untouched for nec2c / no engine --
    doc = FreeCAD.newDocument("cngate_pp_tee")
    ana, sol = _pp_doc(doc, "tee")
    path = os.path.join(wd, "pp_tee.nec")
    err = None
    try:
        W.write_nec(ana, sol, path, engine=PP)
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    msg = str(err or "")
    check("write_nec for nec2++ refuses the T onto the mast's segment end "
          "with a ConnectionModelError (a WireModelError)",
          isinstance(err, W.ConnectionModelError), repr(err)[:200])
    for phrase in (
            "nec2++, the NEC-2 engine this run would use, cannot run this "
            "model as drawn",
            "— even where nec2c runs it:",
            "The end of 'Boom' Edge1, at (0, 0, 500) mm, lands part-way "
            "along 'Mast' Edge1, on its centre line, at one of its segment "
            "ends (nec2c joins it there as a junction)",
            "make that point a vertex of 'Mast' Edge1",
            # The clearance hint's NUMBER (two 1 mm wires): twice the radii
            # added, which part 4a shows is enough at every angle. Halved it
            # passed the gate (review); 2 mm is not enough (2.24 mm refused).
            "keep that end more than 4 mm — twice the two radii added — "
            "from 'Mast' Edge1",
            "(nec2++: GEOMETRY DATA ERROR -- WIRE #1 (TAG ID #1) INTERSECTS "
            "WIRE #2 (TAG ID #2).)"):
        check("  ...its message says: " + phrase[:90], phrase in msg,
              "" if phrase in msg else msg[:400])
    check("  ...and no deck was written", not os.path.exists(path))
    decks = {}
    for eng in (None, "nec2c"):
        p = os.path.join(wd, "pp_tee_{0}.nec".format(eng))
        try:
            W.write_nec(ana, sol, p, engine=eng)
            with open(p) as fh:
                decks[eng] = fh.read()
        except Exception as exc:                             # noqa: BLE001
            # A refusal here is a FAILURE of this check (nec2c runs this T),
            # never a crash of the gate.
            decks[eng] = "REFUSED: {0}".format(str(exc)[:120])
    check("for nec2c (and for no engine) the same document's deck is "
          "written, byte for byte the same", decks[None] == decks["nec2c"]
          and "GW 2," in decks[None], "" if decks[None] == decks["nec2c"]
          else "{0!r} / {1!r}".format(decks[None][:80], decks["nec2c"][:80]))
    outcome, txt = nec.run(decks[None].splitlines())
    if ENGINE == "nec2++":
        # ...the very deck the refusal above stands in front of: nec2++
        # refuses it itself, with the message the refusal ends in.
        pp_refused(nec, "  ...and nec2++ on that deck", decks[None]
                   .splitlines(), outcome)
    else:
        tab = seg_table(txt) if outcome == "ran" else []
        check("  ...and nec2c runs it and JOINS the boom to the mast there "
              "(the T nec2++ refuses is a real junction in nec2c)",
              outcome == "ran" and len(tab) == 15 and tab[10][0] != 0,
              "{0}; boom seg 1 {1}".format(outcome, tab[10] if tab else None))
    gw = [ln for ln in decks[None].splitlines() if ln.startswith("GW ")]
    from_deck, _f = _pp_first(*_pp_cards(gw))
    from_wires = W.nec2pp_intersections(
        W.build_wire_model_multi(ana, sol)[0])
    check("the model judges the wires exactly as their written GW cards "
          "(wire model and deck text give the same verdict)",
          bool(from_deck) and from_wires
          and from_wires[0]["nec2pp"] == from_deck, from_deck)
    for what, call in (
            ("write_nec_farfield (the pattern pass, the Element Designer's "
             "far field)", lambda: W.write_nec_farfield(
                 ana, sol, os.path.join(wd, "pp_ff.nec"), 142e6, engine=PP)),
            ("build_wire_model (Run Solver's preflight)",
             lambda: W.build_wire_model(ana, sol, engine=PP))):
        err = None
        try:
            call()
        except Exception as exc:                             # noqa: BLE001
            err = exc
        check("{0} refuses it too, same words".format(what),
              isinstance(err, W.ConnectionModelError)
              and "'Boom' Edge1" in str(err) and "nec2++" in str(err),
              repr(err)[:160])

    # -- Run Solver's runner, with the engine resolved from a binary -------
    fake_pp = _stand_in(wd, "nec2++", *_pass_on(nec.exe)[:1],
                        win=_pass_on(nec.exe)[1])
    fail_c = _stand_in(wd, "nec2c", 'echo "NEC++ Runtime Error: GATE STAND-'
                       'IN FAILURE" 1>&2\nexit 1',
                       win="echo NEC++ Runtime Error: GATE STAND-IN FAILURE "
                       "1>&2\r\nexit /b 1")
    # The stand-in plays the MEASURED build: its hash is registered for the
    # rest of part 4 (removed in main()'s cleanup path too), exactly as the
    # shipped exe's is. A second stand-in, byte-different, plays a nec2++
    # built from source (necpp master, a distro package): not registered.
    fake_pp_sha = _sha256_file(fake_pp)
    base.NEC2PP_MEASURED_BUILDS[fake_pp_sha] = "the gate's nec2++ stand-in"
    _REGISTERED.append(fake_pp_sha)
    other_pp = _stand_in(wd, "nec2++", '# a build EMStudio never measured\n'
                         + _pass_on(nec.exe)[0], sub="other",
                         win="rem a build EMStudio never measured\r\n"
                         + _pass_on(nec.exe)[1])
    check("nec2_engine: the stand-in registered as a measured build is "
          "'nec2++' — and is so under ANY name (a copy called 'nec2c'); the "
          "byte-different one is an unmeasured nec2++",
          base.nec2_engine(fake_pp) == PP
          and base.nec2_engine(_copy_as(fake_pp, "nec2c")) == PP
          and base.nec2_engine(other_pp) == UN,
          "{0!r} / {1!r}".format(base.nec2_engine(fake_pp),
                                 base.nec2_engine(other_pp)))
    started = []
    real_job = runner.SolverJob

    class _NoJob(object):
        def __init__(self, *a, **k):
            started.append(a)
            raise RuntimeError("a solver process was started")

    runner.SolverJob = _NoJob
    err = None
    try:
        with _Backend(fake_pp):
            runner.run(ana, sol, workdir=os.path.join(wd, "pp_run_tee"))
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    finally:
        runner.SolverJob = real_job
    check("runner.run, nec2++ resolved: refused before ANY solver process "
          "is constructed, in the user's names",
          isinstance(err, W.ConnectionModelError) and not started
          and "'Mast' Edge1" in str(err), "{0!r}; started {1}".format(
              err, len(started)))
    if ENGINE == "nec2++":
        # No nec2c exists where nec2++ is the engine, so the half checked
        # here is the PRODUCT's: with an engine named nec2c resolved (the
        # 'nec2c'-named stand-in, which fails on purpose), runner.run does
        # NOT refuse this T — it starts a solver process, and the
        # stand-in's own failure is what comes back. That nec2c then RUNS
        # the T is checked where nec2c is the engine (Linux, macOS). Every
        # SolverJob is counted, so "started" is measured, not assumed.
        started = []

        class _Count(real_job):
            def __init__(self, *a, **k):
                started.append(a)
                super(_Count, self).__init__(*a, **k)

        runner.SolverJob = _Count
        err = None
        try:
            with _Backend(fail_c, "nec2c 1.3.1"):
                runner.run(ana, sol, workdir=os.path.join(wd, "pp_c_tee"))
        except Exception as exc:                             # noqa: BLE001
            err = exc
        finally:
            runner.SolverJob = real_job
        check("runner.run, nec2c resolved (a stand-in named nec2c that fails "
              "on purpose — there is no nec2c beside nec2++): the same T is "
              "NOT refused before the run — a solver process starts and the "
              "stand-in's own failure comes back",
              isinstance(err, base.SolverError)
              and not isinstance(err, W.ConnectionModelError)
              and len(started) >= 1 and "GATE STAND-IN FAILURE" in str(err),
              "{0!r}; {1} started".format(str(err)[-200:], len(started)))
    else:
        try:
            with _Backend(nec.exe, "nec2c 1.3.1"):
                res = runner.run(ana, sol,
                                 workdir=os.path.join(wd, "pp_c_tee"))
            ok, why = len(res.freq) == 3, ""
        except Exception as exc:                             # noqa: BLE001
            ok, why = False, repr(exc)[:200]
        check("runner.run, nec2c resolved: the same T runs, as before", ok,
              why)
    un_label = ("runner.run, an UNMEASURED nec2++ resolved (named nec2++, -v "
                "line 'nec2++ 2.3.4', not the measured build): not refused "
                "before the run — necpp's master replaced 2.3.4's test (read "
                "from its source) and still says 2.3.4, so only that engine's "
                "own verdict counts")
    res, err = None, None
    try:
        with _Backend(other_pp, vm_version):
            res = runner.run(ana, sol, workdir=os.path.join(wd, "pp_un_tee"))
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    if ENGINE == "nec2++":
        # The stand-in hands the deck to nec2++ itself, which refuses this T
        # — so the run fails with nec2++'s own words, not EMStudio's.
        want = "(nec2++: " not in str(err) and isinstance(err, base.SolverError)
        check(un_label + " (the stand-in hands the deck to nec2++, which "
              "refuses it itself: its own message in the error, no "
              "EMStudio refusal)",
              want and not isinstance(err, W.ConnectionModelError)
              and "INTERSECTS" in str(err), repr(err)[-300:])
    else:
        check(un_label + " (the stand-in hands the deck to nec2c, which runs "
              "it)", res is not None and len(res.freq) == 3,
              repr(err)[:200])

    # The preflight Run Solver shows BEFORE the pattern dialog.
    warned = []
    real_warn = C._warn
    C._warn = lambda text: warned.append(text)
    # The preflight only NAMES the engine (it starts nothing), so where
    # nec2++ is the engine the nec2c half uses the 'nec2c'-named stand-in.
    c_exe = nec.exe if ENGINE != "nec2++" else fail_c
    try:
        with _Backend(fake_pp):
            go_pp = C._RunSolver._nec2_preflight(ana, sol)
        with _Backend(c_exe, "nec2c 1.3.1"):
            go_c = C._RunSolver._nec2_preflight(ana, sol)
    finally:
        C._warn = real_warn
    check("Run Solver's preflight refuses it when the resolved engine is "
          "nec2++ (the refusal shown, no run), and lets it through for nec2c",
          go_pp is False and go_c is True and len(warned) == 1
          and "'Boom' Edge1" in warned[0] and "nec2++" in warned[0],
          "{0} {1} {2!r}".format(go_pp, go_c, [w[:80] for w in warned]))
    FreeCAD.closeDocument(doc.Name)

    doc = FreeCAD.newDocument("cngate_pp_fixed")
    ana, sol = _pp_doc(doc, "fixed")
    try:
        with _Backend(fake_pp):
            res = runner.run(ana, sol, workdir=os.path.join(wd, "pp_fixed"))
        ok, why = len(res.freq) == 3, ""
    except Exception as exc:                                 # noqa: BLE001
        ok, why = False, repr(exc)[:200]
    check("the FIX the message gives (the mast drawn as two edges meeting at "
          "the T) passes for nec2++ and runs (the stand-in hands the deck "
          "to {0})".format(ENGINE), ok, why)
    FreeCAD.closeDocument(doc.Name)

    # -- judged on the DECK's six figures, not the drawing --------------------
    # nec2++ reads the GW card's text. 10 m out a coordinate has 0.1 mm steps
    # at six figures, so an end drawn 2.055 mm beside a mast's axis (radii
    # 1.03 mm each: 2.06 mm added — refused as drawn) is WRITTEN 2.1 mm beside
    # it ("10.0021"), which nec2++ runs (measured on the VM, 2026-10-20);
    # drawn 2.04 mm beside, it is written at 2.0 ("10.002") and refused.
    def _beside(y_end):
        return [_w((0.0, 10.0, 0.0), (0.0, 10.0, 1.0), 10, r=0.00103,
                   key="Mast"),
                _w((0.0, y_end, 0.55), (0.5, y_end, 0.55), 5, r=0.00103,
                   key="Boom")]
    got = [bool(W.nec2pp_intersections(_beside(y)))
           for y in (10.002055, 10.00204)]
    check("judged on the deck's six figures, as nec2++ reads them: an end "
          "drawn 2.055 mm beside a mast 10 m out (radii added 2.06 mm) is "
          "written 2.1 mm beside it and passes; drawn 2.04 mm, written 2.0, "
          "refused", got == [False, True], repr(got))
    # ...the RADIUS too (the review: only coordinates were covered). Drawn
    # 0.99999996 mm, a radius is written "0.001"; two such wires crossing
    # with their centre lines EXACTLY 2 mm apart are then refused, as
    # nec2++ refused that very deck on the VM (review corpus,
    # x01_cross_exactly_2mm) — judged on the drawn radius they would pass.
    r_drawn = 0.00099999996
    xw = [_w((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10, r=r_drawn, key="Mast"),
          _w((-0.25, 0.002, 0.55), (0.25, 0.002, 0.55), 5, r=r_drawn,
             key="Bar")]
    got = W.nec2pp_intersections(xw)
    check("judged on the deck's six-figure RADIUS: two wires drawn "
          "0.99999996 mm (written 0.001) crossing EXACTLY 2 mm apart are "
          "refused, as nec2++ refuses that deck",
          [g["kind"] for g in got] == ["cross"], repr(got)[:200])

    # -- both lists in ONE message ------------------------------------------
    # A model nec2++ refuses AND nec2c cannot solve: the user is told both at
    # once, the intersections first (nec2++ stops on them before it connects
    # anything), rather than meeting the second refusal after fixing the
    # first. Hand wires: a stub 0.05 mm past a long wire's end (joined from
    # one side only) and a boom T'd onto that wire's interior.
    hand = [_w((0.0, 0.0, 0.0), (3.0, 0.0, 0.0), 3, key="Long"),
            _w((3.0 + 5e-5, 0, 0), (3.03, 0, 0), 3, key="Stub"),
            _w((1.5, 0.0, 0.0), (1.5, 0.5, 0.0), 5, key="Boom")]
    labels = {"Long": "Long", "Stub": "Stub", "Boom": "Boom"}
    msgs = {}
    for eng in (PP, "nec2c"):
        try:
            W.check_connections(hand, False, labels, engine=eng)
            msgs[eng] = ""
        except W.ConnectionModelError as exc:
            msgs[eng] = str(exc)
    i_pp = msgs[PP].find("nec2++, the NEC-2 engine this run would use")
    i_c = msgs[PP].find("NEC-2 cannot solve this model as drawn")
    check("a model with BOTH problems, for nec2++: one message, the "
          "intersection first and the one-sided junction after it; for "
          "nec2c the junction alone",
          0 <= i_pp < i_c and "'Boom' Edge1" in msgs[PP]
          and "'Stub' Edge1" in msgs[PP] and "nec2++" not in msgs["nec2c"]
          and "'Stub' Edge1" in msgs["nec2c"],
          "{0} / {1}".format(i_pp, i_c) if not 0 <= i_pp < i_c else "")

    # -- the other words ----------------------------------------------------
    for case, phrases in (
            ("cross", ("'Bar' Edge1 and 'Mast' Edge1 cross near (0, 0, 550) "
                       "mm, their centre lines meet there",
                       "make that point a vertex of BOTH",
                       "pass more than 2 mm apart")),
            ("overlap", ("'Wire B' Edge1 runs inside 'Wire A' Edge1",
                         "the middle of its first segment",
                         "FIRST SEGMENT MIDPOINT OF WIRE #2 (TAG ID #2) "
                         "INTERSECTS WIRE #1 (TAG ID #1)")),
            ("forum", ("lands part-way along 'Dipole' Edge1",
                       "carries the FEED",
                       "give the feed its own short edge and join 'Shield' "
                       "Edge1 at one END of that edge"))):
        doc = FreeCAD.newDocument("cngate_pp_" + case)
        ana, sol = _pp_doc(doc, case)
        err = None
        try:
            W.build_wire_model_multi(ana, sol, engine=PP)
        except Exception as exc:                             # noqa: BLE001
            err = exc
        missing = [ph for ph in phrases if ph not in str(err or "")]
        check("{0}: refused for nec2++ in words — {1}".format(
            case, "; ".join(p[:40] for p in phrases)),
            isinstance(err, W.ConnectionModelError) and not missing,
            "missing {0} in {1!r}".format(missing, str(err)[:400])
            if missing or not isinstance(err, W.ConnectionModelError) else "")
        FreeCAD.closeDocument(doc.Name)

    # -- a T onto a FED edge: the fix must not move the feed ----------------
    # A port feeds the MIDDLE of the edge it names, so "draw it as two edges
    # meeting there" moves the feed to the middle of whichever piece the
    # port then names. The words must say so ANYWHERE on a fed edge, not
    # only on the feed's own segment (engine review, 2026-10-20).
    plain = "make that point a vertex of 'Dipole' Edge1"
    for case, want, never in (
            ("fed_t_off", (
                "inside its segment 9",
                "'Dipole' Edge1 carries the FEED, and a port feeds the middle "
                "of the edge it names, so splitting 'Dipole' Edge1 in two at "
                "that point would MOVE it",
                "draw 'Dipole' Edge1 as THREE edges instead — a middle one "
                "carrying the port, centred where it is now and ending at "
                "that point"), (plain, "where nothing can join it")),
            ("fed_t_boundary", (
                "at one of its segment ends (nec2c joins it there as a "
                "junction)",
                "draw 'Dipole' Edge1 as THREE edges instead"),
             (plain, "where nothing can join it")),
            ("whip_t", (
                "make that point a vertex of 'Whip' Edge1",
                "'Whip' Edge1 is fed at its base: keep the port on the piece "
                "that stands on the ground"), ("THREE edges",))):
        doc = FreeCAD.newDocument("cngate_pp_" + case)
        ana, sol = _pp_doc(doc, case)
        err = None
        try:
            W.build_wire_model_multi(ana, sol, engine=PP)
        except Exception as exc:                             # noqa: BLE001
            err = exc
        text = str(err or "")
        missing = [ph for ph in want if ph not in text]
        wrong = [ph for ph in never if ph in text]
        check("{0}: refused for nec2++, and the fix keeps the feed where it "
              "is — says: {1}; never: {2}".format(
                  case, "; ".join(p[:36] for p in want),
                  "; ".join(p[:30] for p in never)),
              isinstance(err, W.ConnectionModelError) and not missing
              and not wrong, "missing {0}, wrong {1} in {2!r}".format(
                  missing, wrong, text[:500]))
        FreeCAD.closeDocument(doc.Name)
    # ...and that fix, drawn: passes nec2++'s rule, runs, and is fed where
    # the single edge was (the middle edge's centre segment, at z = 0).
    doc = FreeCAD.newDocument("cngate_pp_fed_fix")
    ana, sol = _pp_doc(doc, "fed_t_fix")
    try:
        wires, feeds, _sw = W.build_wire_model_multi(ana, sol, engine=PP)
        fw_ = wires[feeds[0]["wire"]]
        seg = W._feed_segment(fw_, False)
        t = (seg - 0.5) / fw_["nseg"]
        z_feed = fw_["p1"][2] + (fw_["p2"][2] - fw_["p1"][2]) * t
        with _Backend(fake_pp):
            res = runner.run(ana, sol, workdir=os.path.join(wd, "pp_fed_fix"))
        ok = abs(z_feed) < 1e-9 and len(res.freq) == 3
        why = "feed at z = {0!r} m; {1} freqs".format(z_feed, len(res.freq))
    except Exception as exc:                                 # noqa: BLE001
        ok, why = False, repr(exc)[:300]
    check("the THREE-edge fix those words give passes for nec2++, runs, and "
          "keeps the feed at the dipole's centre (z = 0)", ok, why)
    FreeCAD.closeDocument(doc.Name)

    # -- words for the cases with no second edge to blame -------------------
    # A zero-length deck wire (an edge shorter than six figures can write):
    # nec2++'s point test then compares 0/0 and refuses a wire far away. The
    # verdict was right; the words blamed the far wire and printed "541 mm
    # from its centre line, within its radius" (engine review, 2026-10-20).
    tiny = [_w((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), 10, key="Mast"),
            _w((0.4, 0.0, 1.0000001), (0.4, 0.0, 1.0000004), 1, key="Tiny"),
            _w((0.4, 0.2, 0.5), (0.9, 0.2, 0.5), 5, key="Far")]
    try:
        W.check_connections(tiny, False, {}, engine=PP)
        text = ""
    except W.ConnectionModelError as exc:
        text = str(exc)
    check("a deck wire the six figures make ZERO long is named as the cause "
          "('Tiny' too short, its ends written as one point, lengthen or "
          "remove it) — not 'within its radius' of a wire 541 mm away",
          "'Tiny' Edge1 is too short for the deck's six significant "
          "figures: both its ends are written as (400, 0, 1000) mm" in text
          and "Lengthen 'Tiny' Edge1" in text
          and "FIRST SEGMENT MIDPOINT OF WIRE #3 (TAG ID #3) INTERSECTS "
              "WIRE #2" in text
          and "within its radius" not in text, text[:400])
    # One edge running into ITSELF (a coil's turns drawn touching): no
    # second edge to keep the end clear of, so no clearance hint.
    coil = [_w((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), 10, key="Coil"),
            _w((1.0, 0.0, 0.0), (0.5, 0.3, 0.0), 5, key="Coil"),
            _w((0.5, 0.3, 0.0), (0.5, 0.0, 0.0), 5, key="Coil")]
    try:
        W.check_connections(coil, False, {}, engine=PP)
        text = ""
    except W.ConnectionModelError as exc:
        text = str(exc)
    check("an edge running into itself: 'runs into itself', re-route or a "
          "thinner radius — and no 'keep that end more than ... from' itself",
          "Both are pieces of the same edge, so it runs into itself there"
          in text and "thinner radius" in text
          and "keep that end more than" not in text, text[:400])

    # -- a failed run carries the junction notes ----------------------------
    doc = FreeCAD.newDocument("cngate_pp_short")
    ana, sol = _pp_doc(doc, "tee_short")
    try:
        W.build_wire_model_multi(ana, sol, engine=PP)
        passes = True
    except Exception:                                        # noqa: BLE001
        passes = False
    err = None
    try:
        with _Backend(fail_c):
            runner.run(ana, sol, workdir=os.path.join(wd, "pp_fail"))
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    msg = str(err or "")
    check("an end 1.5 mm short of the mast's axis passes for nec2++ (it runs "
          "there, measured); when the engine then FAILS, the error carries "
          "the engine's own words AND the junction note in the user's names",
          passes and isinstance(err, base.SolverError)
          and "GATE STAND-IN FAILURE" in msg
          and "EMStudio's notes on the model it was given" in msg
          and "'Boom' Edge1 is NOT connected to 'Mast' Edge1" in msg,
          msg[-400:])

    class _Aborted(object):
        aborted = True
    plain = base.SolverError("solver run aborted")
    # The model's own junction records (the end 1.5 mm short is one), so
    # only the abort can be what keeps them out of the message.
    real_j = W.junction_report(W.build_wire_model_multi(ana, sol)[0], False,
                               W._edge_labels(ana))
    try:
        kept = runner.with_junction_notes(plain, _Aborted(), real_j) is plain
    except Exception as exc:                                 # noqa: BLE001
        kept = "raised {0!r}".format(exc)[:120]
    check("  ...but not on a run the user ABORTED (the notes would read as "
          "its cause)", kept is True and len(real_j) == 1, repr(kept))
    # The TIME LIMIT is a failure too (SolverJob raises without setting
    # aborted): the notes must come with it. Untested until the review
    # (2026-10-20: suppressing them after a time limit passed the gate). A
    # stand-in that sleeps past a 2 s limit, the runner's own limit patched.
    sleeper = _stand_in(wd, "nec2c", "exec sleep 60", sub="sleep",
                        win="ping -n 61 127.0.0.1 >nul")
    real_t = runner.NEC2_TIMEOUT_S
    runner.NEC2_TIMEOUT_S = 2
    err = None
    try:
        with _Backend(sleeper):
            runner.run(ana, sol, workdir=os.path.join(wd, "pp_slow"))
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    finally:
        runner.NEC2_TIMEOUT_S = real_t
    msg = str(err or "")
    check("  ...and on a run stopped by the TIME LIMIT: the time-limit words "
          "AND the junction note", isinstance(err, base.SolverError)
          and "timed out after 2 s" in msg
          and "EMStudio's notes on the model it was given" in msg
          and "'Boom' Edge1 is NOT connected to 'Mast' Edge1" in msg,
          msg[-400:])
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.newDocument("cngate_pp_dip")
    ana, sol = _pp_doc(doc, "dipole")
    err = None
    try:
        with _Backend(fail_c):
            runner.run(ana, sol, workdir=os.path.join(wd, "pp_fail_dip"))
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    check("  ...and a model with no junction fails with the engine's words "
          "alone", isinstance(err, base.SolverError)
          and "GATE STAND-IN FAILURE" in str(err)
          and "notes on the model" not in str(err), str(err)[-200:])
    FreeCAD.closeDocument(doc.Name)

    # -- the Isolation Matrix and the Pro Array Designer --------------------
    doc = FreeCAD.newDocument("cngate_pp_iso")
    ana, sol = _pp_doc(doc, "iso_tee")
    err = None
    try:
        isolation.build_multiport_model(ana, sol, engine=PP)
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    check("the Isolation Matrix / Array Designer builder refuses a two-port "
          "T for nec2++ (IsolationModelError, the same words)",
          isinstance(err, isolation.IsolationModelError)
          and "lands part-way along 'Mast' Edge1" in str(err)
          and "carries the FEED" in str(err), repr(err)[:300])
    iso_started = []
    real_iso_job = isolation.SolverJob

    class _Count(real_iso_job):
        def __init__(self, *a, **k):
            iso_started.append(a)
            super(_Count, self).__init__(*a, **k)

    isolation.SolverJob = _Count
    try:
        err = None
        try:
            with _Backend(fake_pp):
                isolation.isolation_matrix(
                    ana, sol, workdir=os.path.join(wd, "pp_iso"))
        except Exception as exc:                             # noqa: BLE001
            err = exc
        check("isolation_matrix, nec2++ resolved: refused before any of its "
              "drive runs starts", isinstance(err,
                                              isolation.IsolationModelError)
              and not iso_started, "{0!r}; {1} started".format(
                  err, len(iso_started))[:300])
        array_system = _array_system("Array Designer on a T for nec2++")
        if array_system is not None:
            err = None
            try:
                with _Backend(fake_pp):
                    array_system.drive_array(
                        ana, sol, [1.0, 1.0], 142e6,
                        workdir=os.path.join(wd, "pp_arr"), pattern=False)
            except Exception as exc:                         # noqa: BLE001
                err = exc
            check("Array Designer (drive_array), nec2++ resolved: refused "
                  "before any solver run, the same words",
                  isinstance(err, isolation.IsolationModelError)
                  and "'Mast' Edge1" in str(err) and not iso_started,
                  "{0!r}; {1} started".format(err, len(iso_started))[:300])
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.newDocument("cngate_pp_iso_fail")
        ana, sol = _pp_doc(doc, "iso_short")
        err = None
        try:
            with _Backend(fail_c):
                isolation.isolation_matrix(
                    ana, sol, workdir=os.path.join(wd, "pp_iso_fail"))
        except Exception as exc:                             # noqa: BLE001
            err = exc
        check("isolation_matrix: a failed drive run carries the junction "
              "note too", isinstance(err, base.SolverError)
              and "GATE STAND-IN FAILURE" in str(err)
              and "'Boom' Edge1 is NOT connected to 'Mast' Edge1" in str(err),
              str(err)[-300:])
        FreeCAD.closeDocument(doc.Name)
    finally:
        isolation.SolverJob = real_iso_job


# ---------------------------------------------------------------------------
# 5. wires drawn IN THE SAME PLACE — refused for every engine
# ---------------------------------------------------------------------------
def _median_z(zs):
    """The component-wise median of an odd number of impedances."""
    re_ = sorted(z.real for z in zs)
    im_ = sorted(z.imag for z in zs)
    return complex(re_[len(zs) // 2], im_[len(zs) // 2])


def _dup_spread(nec, make, ns=(11, 21, 41)):
    """(spread, [Zin]) of the hand deck ``make(n)`` — its first wire a 1 m
    dipole fed at its centre segment — at each segment count n: max
    |Z - Zmedian| / |Zmedian|. The convergence test the refusal's limits
    were MEASURED with (build-log measure/): physics settles as the
    segmentation changes (0.01-0.03 here); a meaningless solve jumps. None
    and the outcome when nec2c does not run one of them."""
    zs = []
    for n in ns:
        outcome, txt = nec.run(_hand_deck(make(n), ex=(1, (n + 1) // 2)))
        if outcome != "ran":
            return None, outcome
        zs.append(zin(txt))
    zm = _median_z(zs)
    return max(abs(z - zm) for z in zs) / abs(zm), zs


def _zs(zs):
    """The impedances for a check's detail — or, when a run did not give
    them (_dup_spread returns the engine's outcome instead), that outcome."""
    if isinstance(zs, str):
        return zs
    return ", ".join("{0:.4g}{1:+.4g}j".format(z.real, z.imag) for z in zs)


def engine_ran_or_refused(nec, outcome, deck):
    """True when the engine did what it does with ``deck``: nec2c runs it;
    nec2++ runs it unless its intersection rule refuses it — then the
    refusal must be the one the product's nec2++ rule predicts (and a deck
    that rule passes must run)."""
    if ENGINE != "nec2++":
        return outcome == "ran"
    want = pp_predict(deck)
    if want:
        return outcome == "intersects" and nec.msg == want
    return outcome == "ran"


def _dup_words(wires, labels=None, engine=None):
    """check_connections' refusal text for a hand wire list ("" if none)."""
    from emstudio.solvers.nec2 import writer as W

    try:
        W.check_connections(wires, False, labels or {}, engine=engine)
    except W.ConnectionModelError as exc:
        return str(exc)
    return ""


def _chords(pts, key, r=0.001):
    """One CURVED edge as the writer cuts it: its chords in order along it,
    one key, and the writer's ``edge_ends`` flags — only the edge's own two
    ends are vertices the user drew; every other chord end is a point where
    EMStudio cut it, which the duplicate check follows into the next chord
    rather than calling a wire end (build_wire_model_multi sets the same)."""
    m = len(pts) - 1
    out = []
    for k in range(m):
        w = _w(pts[k], pts[k + 1], 1, r=r, key=key)
        w["edge_ends"] = (k == 0, k == m - 1)
        out.append(w)
    return out


def _helix_chords(pitch, turns=3, cpt=48, rc=0.03, key="Coil"):
    """A helix as one curved edge's chords (one key and the chord-cut flags,
    as the writer cuts a curve): turns ``pitch`` apart, 1 mm wire."""
    pts = [(rc * math.cos(2 * math.pi * k / cpt),
            rc * math.sin(2 * math.pi * k / cpt), pitch * k / cpt)
           for k in range(turns * cpt + 1)]
    return _chords(pts, key)


def _arc_pts(nch, deg=0.0, R=0.3, sweep=90.0):
    """An arc of radius R in the x-z plane leaving the origin straight DOWN
    (-z), curving toward +x, ``sweep`` degrees, cut into ``nch`` chords —
    then turned ``deg`` about +y through the origin: two of these at
    different ``deg`` are a curved fan from one vertex."""
    th = math.radians(deg)
    pts = []
    for k in range(nch + 1):
        a = math.pi + math.radians(sweep) * k / nch
        x, z = R + R * math.cos(a), R * math.sin(a)
        pts.append((x * math.cos(th) + z * math.sin(th), 0.0,
                    -x * math.sin(th) + z * math.cos(th)))
    return pts


def _dup_doc(doc, case):
    """Documents for part 5, 140-145 MHz, every wire radius 1 mm. Object
    NAMES differ from their Labels ("DupL1" vs "Dipole"), so a message that
    printed an internal name would fail here."""
    import FreeCAD
    import Part

    from emstudio.objects import material as M
    from emstudio.objects import query

    n = [0]

    def line(label, p1, p2):
        n[0] += 1
        return _line(doc, "DupL{0}".format(n[0]), label, p1, p2)

    def second_material(ana, refs, label="PEC B"):
        first = query.get_materials(ana)[0]
        first.Label = "PEC A"
        mat = M.makeMaterial(doc, ana, references=refs)
        mat.WireRadius = "1 mm"
        mat.Label = label
        doc.recompute()
        return mat

    dip = lambda label="Dipole", x=0.0: line(label, (x, 0, -500),
                                             (x, 0, 500))
    if case == "two_materials":      # ONE object, listed by two materials
        d = dip()
        ana, sol = _analysis(doc, [d], [d], 140e6, 145e6)
        second_material(ana, [(d, "")])
        return ana, sol
    if case == "one_material_twice":  # the whole object AND its Edge1
        d = dip()
        ana, sol = _analysis(doc, [d], [d], 140e6, 145e6)
        mat = query.get_materials(ana)[0]
        mat.Label = "PEC A"
        mat.References = [(d, ""), (d, "Edge1")]
        doc.recompute()
        return ana, sol
    if case == "two_ports_twice":    # the old multi-port refusal's case
        d1, d2 = dip("Dipole"), dip("Far dipole", 2000.0)
        ana, sol = _analysis(doc, [d1, d2], [d1, d2], 140e6, 145e6)
        second_material(ana, [(d1, "")])
        return ana, sol
    if case == "copy":               # a copy left on top of the original
        d, c = dip(), dip("Dipole copy")
        return _analysis(doc, [d, c], [d], 140e6, 145e6)
    if case == "overlap":            # part 4's nec2++ overlap, now for all
        a = line("Wire A", (0, 0, 0), (0, 0, 1000))
        b = line("Wire B", (0, 0, 500), (0, 0, 1500))
        return _analysis(doc, [a, b], [a], 140e6, 145e6)
    if case == "arc_copy":           # a CURVE copied in place: chords
        arcs = []
        for label in ("Arc", "Arc copy"):
            n[0] += 1
            obj = doc.addObject("Part::Feature", "DupL{0}".format(n[0]))
            obj.Shape = Part.makeCircle(300.0, FreeCAD.Vector(0, 0, 0),
                                        FreeCAD.Vector(0, 1, 0), 0.0, 180.0)
            obj.Label = label
            arcs.append(obj)
        doc.recompute()
        return _analysis(doc, arcs, [arcs[0]], 140e6, 145e6)
    if case == "arc_copy_radii":     # the copy in ANOTHER material, 2 mm:
        # other chords (the deflection limit is the radius), so the copy is
        # cut differently from the arc — judged chord by chord this gave
        # two or three contradictory lines for one pair of edges (review).
        arcs = []
        for label in ("Arc", "Arc copy"):
            n[0] += 1
            obj = doc.addObject("Part::Feature", "DupL{0}".format(n[0]))
            obj.Shape = Part.makeCircle(300.0, FreeCAD.Vector(0, 0, 0),
                                        FreeCAD.Vector(0, 1, 0), 0.0, 180.0)
            obj.Label = label
            arcs.append(obj)
        doc.recompute()
        ana, sol = _analysis(doc, [arcs[0]], [arcs[0]], 140e6, 145e6)
        second_material(ana, [(arcs[1], "")], label="Thick PEC").WireRadius \
            = "2 mm"
        doc.recompute()
        return ana, sol
    if case == "curved_fan":         # a feed + two ARCS leaving its end at
        # 2 degrees to each other (the review's false refusal): curves cut
        # into chords, which the check must follow, not stop at.
        # The arcs leave the origin going UP (+z) and curve over; the feed
        # comes up to it from below, so nothing but the arcs runs along.
        feed = line("Feed", (0, 0, -100), (0, 0, 0))
        arcs = []
        for label, deg in (("Arc 1", 0.0), ("Arc 2", 2.0)):
            n[0] += 1
            obj = doc.addObject("Part::Feature", "DupL{0}".format(n[0]))
            shp = Part.makeCircle(300.0, FreeCAD.Vector(300, 0, 0),
                                  FreeCAD.Vector(0, 1, 0), 180.0, 270.0)
            shp.rotate(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(0, 1, 0), deg)
            obj.Shape = shp
            obj.Label = label
            arcs.append(obj)
        doc.recompute()
        return _analysis(doc, [feed] + arcs, [feed], 140e6, 145e6)
    if case == "iso_copy":           # two ported dipoles + a copy of one
        d1, d2 = dip("Dipole"), dip("Far dipole", 2000.0)
        c = dip("Far dipole copy", 2000.0)
        return _analysis(doc, [d1, d2, c], [d1, d2], 140e6, 145e6)
    if case == "iso_clean":
        d1, d2 = dip("Dipole"), dip("Far dipole", 2000.0)
        return _analysis(doc, [d1, d2], [d1, d2], 140e6, 145e6)
    if case == "touching":           # a parallel wire 2 mm (2 radii) beside
        d, t = dip(), dip("Beside", 2.0)
        return _analysis(doc, [d, t], [d], 140e6, 145e6)
    if case == "vee":                # a wire leaving the lower end at 2 deg
        d = dip()
        a = math.radians(2.0)
        v = line("Vee", (0, 0, -500), (1000 * math.sin(a), 0,
                                       -500 + 1000 * math.cos(a)))
        return _analysis(doc, [d, v], [d], 140e6, 145e6)
    raise KeyError(case)


def _dups(nec, wd):
    import FreeCAD

    from emstudio import commands as C
    from emstudio.cosite import isolation
    from emstudio.solvers.nec2 import runner
    from emstudio.solvers.nec2 import writer as W

    print("-- 5. wires drawn in the same place: refused for EVERY engine")
    # The measurement's dipole: 1 m, 1 mm radius, fed at its centre segment;
    # _hand_deck runs it at 146 MHz (near half-wave: ~76 + j19 ohm alone).
    # Every number below was measured with these decks (build-log measure/
    # and proto runs) before it became a threshold here.
    dip = lambda n=21, key="Dipole", r=0.001: _w((0.0, 0.0, -0.5),
                                                 (0.0, 0.0, 0.5), n, r=r,
                                                 key=key)

    # (a) THE ANCHOR: nec2c EXITS 0 on a wire drawn twice, with a
    # meaningless answer, and nothing in its output says so.
    # The reference first: if the dipole ALONE did not read a real
    # impedance (|Z| > 50 ohm), "under 0.01 ohm" below would prove nothing
    # about copies (instrument mutant G05 doubles it, and this fails).
    outcome, txt = nec.run(_hand_deck([dip()], ex=(1, 11)))
    zr = zin(txt) if outcome == "ran" else 0j
    check("the reference: a 1 m dipole alone (21 segments, 146 MHz) runs, "
          "Zin {0:.4g}{1:+.4g}j ohm".format(zr.real, zr.imag),
          outcome == "ran" and abs(zr) > 50, outcome)
    for label, wires in (
            ("drawn twice", [dip(), dip(key="Copy")]),
            ("with a REVERSED copy", [dip(), _w((0.0, 0.0, 0.5),
                                               (0.0, 0.0, -0.5), 21,
                                               key="Copy")]),
            ("with a copy cut into 13 segments", [dip(), dip(13, "Copy")]),
            ("with a copy of radius 2 mm", [dip(), dip(key="Copy",
                                                       r=0.002)]),
            ("drawn three times", [dip(), dip(key="Copy"),
                                   dip(key="Copy2")])):
        # 0.01 ohm: these five read 1.5e-4 to 3.6e-3 ohm here, against 78
        # ohm alone (the 140 MHz record's worst copy, cut into 22 segments,
        # 1.2 ohm — not one of these) — so no real answer meets the limit.
        outcome, txt = nec.run(_hand_deck(wires, ex=(1, 11)))
        z = zin(txt) if outcome == "ran" else None
        got = W.duplicate_wires(wires)
        check("a 1 m dipole {0}: {1} EXITS 0 with a meaningless Zin ({2}; "
              "|Z| under 0.01 ohm), and the product refuses it".format(
                  label, ENGINE, "-" if z is None else "{0:.3g}{1:+.3g}j"
                  .format(z.real, z.imag)),
              outcome == "ran" and z is not None and abs(z) < 0.01
              and len(got) >= 1, "{0}; refused {1}".format(outcome,
                                                           len(got)))
    # Not always near ZERO: a duplicated PARASITE gives a plausible answer
    # that moves with the segmentation, so no impedance test could catch it.
    yagi = lambda n: [dip(n), _w((0.25, 0.0, -0.525), (0.25, 0.0, 0.525), n,
                                 key="Reflector")]
    # Spread limits: the Yagi alone measured 0.024, the doubled reflector
    # 0.93; 0.05 and 0.3 leave a factor of two (or more) to either side,
    # and "every |Z| over 5 ohm" is what makes it PLAUSIBLE — the case an
    # impedance-range check would pass.
    sp_ref, zs_ref = _dup_spread(nec, yagi)
    sp_dup, zs_dup = _dup_spread(nec, lambda n: yagi(n) + [
        _w((0.25, 0.0, -0.525), (0.25, 0.0, 0.525), n, key="Reflector copy")])
    check("a 2-element Yagi settles as the segmentation changes (11/21/41 "
          "segments: spread {0} < 0.05)...".format(
              "-" if sp_ref is None else "{0:.3g}".format(sp_ref)),
          sp_ref is not None and sp_ref < 0.05, _zs(zs_ref or []))
    check("  ...with its REFLECTOR drawn twice it does not: a PLAUSIBLE "
          "answer (every |Z| over 5 ohm) that jumps with the segmentation "
          "(spread {0} > 0.3) — and the product refuses it".format(
              "-" if sp_dup is None else "{0:.3g}".format(sp_dup)),
          sp_dup is not None and sp_dup > 0.3
          and all(abs(z) > 5 for z in zs_dup)
          and bool(W.duplicate_wires(yagi(21) + [_w(
              (0.25, 0.0, -0.525), (0.25, 0.0, 0.525), 21,
              key="Reflector copy")])),
          "" if sp_dup is None else _zs(zs_dup))
    # An OVERLAP (a copy shifted 250 mm along) never settles; the wire it
    # means — the dipole extended end to end — does.
    ovl = lambda n: [dip(n), _w((0.0, 0.0, -0.25), (0.0, 0.0, 0.75), n,
                                key="Shifted")]
    uni = lambda n: [dip(n), _w((0.0, 0.0, 0.5), (0.0, 0.0, 0.75),
                                max(1, int(round(n * 0.25))), key="Ext")]
    # Measured: the overlap 21 (-32 - j65 / 0.03 - j3.3 / 0.004 - j0.86),
    # the extension 0.034 — limits 1 and 0.1, an order of margin each way.
    sp_o, zs_o = _dup_spread(nec, ovl)
    # nec2++'s message for the overlap, taken BEFORE the extension's runs
    # reset it (each run clears _Nec.msg; _dup_spread stops at the first
    # deck that does not run — the 11-segment one — so that is the deck).
    msg_o = nec.msg
    sp_u, zs_u = _dup_spread(nec, uni)
    if ENGINE == "nec2++":
        # nec2++ does not run the overlap at all (its own rule: the middle
        # of the shifted wire's first segment lies inside the dipole; on the
        # VM, 2026-10-20) — so the physics half is nec2c's; here the claim
        # is that refusal, with the message the product's nec2++ rule
        # predicts for that very deck, beside the same extension.
        want = pp_predict(_hand_deck(ovl(11), ex=(1, 6)))
        check("a copy shifted 250 mm ALONG the dipole (750 mm overlap): "
              "nec2++ refuses it itself — '{0}' — the message the product's "
              "nec2++ rule predicts, where the dipole extended END TO END "
              "settles ({1} < 0.1) — the product refuses the overlap and "
              "runs the extension".format(
                  msg_o if zs_o == "intersects" else zs_o,
                  "-" if sp_u is None else "{0:.3g}".format(sp_u)),
              sp_o is None and zs_o == "intersects" and bool(want)
              and msg_o == want and sp_u is not None and sp_u < 0.1
              and bool(W.duplicate_wires(ovl(21)))
              and not W.duplicate_wires(uni(21)),
              "predicted {0!r}; {1} / {2}".format(
                  want, _zs(zs_o or []), _zs(zs_u or [])))
    else:
        check("a copy shifted 250 mm ALONG the dipole (750 mm overlap): "
              "exit 0, an answer that jumps with the segmentation (spread "
              "{0} > 1), where the dipole extended END TO END settles ({1} < "
              "0.1) — the product refuses the overlap and runs the "
              "extension".format(
                  "-" if sp_o is None else "{0:.3g}".format(sp_o),
                  "-" if sp_u is None else "{0:.3g}".format(sp_u)),
              sp_o is not None and sp_o > 1 and sp_u is not None
              and sp_u < 0.1 and bool(W.duplicate_wires(ovl(21)))
              and not W.duplicate_wires(uni(21)),
              "{0} / {1}".format(_zs(zs_o or []), _zs(zs_u or [])))
    # SIDEWAYS, against the physics — DISCRIMINATING: the parallel wire is
    # cut into 2 MORE segments than the dipole. (Cut ALIKE, a pair settles
    # at every offset — 0.005 a tenth of the radius off — so an anchor cut
    # alike could not fail on its physics half; review.) Measured (11 / 21
    # / 41): 1.78 at 0.1 mm and 0.58 at 0.3 mm, both inside the 1 mm
    # conductor; 0.025 touching (2 mm). Limits 0.5 / 0.25 / 0.05: a factor
    # of two or more from each. The radius itself is a JUDGEMENT on a
    # smooth curve (0.072 just inside it AND on it, 0.033 at 1.5 mm) — the
    # rule's edge there is pinned product-side, in (b), not here.
    beside = lambda d, extra=0: (lambda n: [dip(n), _w(
        (d, 0.0, -0.5), (d, 0.0, 0.5), n + extra, key="Beside")])
    for label, make, lim in (
            ("0.1 mm beside it (a tenth of the radius)", beside(0.0001, 2),
             0.5),
            ("0.3 mm beside it", beside(0.0003, 2), 0.25)):
        sp, zs = _dup_spread(nec, make)
        got = W.duplicate_wires(make(21))
        check("a parallel wire INSIDE the dipole's conductor, {0}, cut into 2 "
              "more segments: exit 0, an answer that jumps with the "
              "segmentation (spread {1} > {2}) — and the product refuses it"
              .format(label, "-" if sp is None else "{0:.3g}".format(sp),
                      lim),
              sp is not None and sp > lim and bool(got),
              "{0}; refused {1}".format(_zs(zs or []), len(got)))
    sp, zs = _dup_spread(nec, beside(0.002, 2))
    got = W.duplicate_wires(beside(0.002, 2)(21))
    # The spread is the engine's that ran (_dup_spread runs ``nec``): nec2++
    # runs these decks too, so the label names the engine (review,
    # 2026-10-20: it said nec2c on the VM's nec2++ run).
    check("NOT refused: the same wire TOUCHING the dipole (centre lines 2 mm "
          "apart: the two radii added — a close-wound coil's turns), cut "
          "into 2 more segments — {1} settles on it (spread {0} < 0.05)"
          .format("-" if sp is None else "{0:.3g}".format(sp), ENGINE),
          sp is not None and sp < 0.05 and not got,
          "{0}; refused {1}".format(_zs(zs or []), len(got)))
    # ...and SETTLING IS NOT LEGITIMACY: cut alike, the wire 0.1 mm beside
    # settles (0.005) — into a near-short (-j0.047 ohm against 76 + j19
    # alone: NEC-2 solves two coincident conductors as a line shorted
    # almost to nothing). Refused all the same: that is why the rule is
    # geometric. 1 ohm: twenty times the measured |Z|, 1/76 of the dipole's.
    sp, zs = _dup_spread(nec, beside(0.0001))
    got = W.duplicate_wires(beside(0.0001)(21))
    check("  ...the wire 0.1 mm beside cut ALIKE settles (spread {0} < "
          "0.05) — into a near-short (every |Z| under 1 ohm) — and is "
          "refused all the same: settling is not what makes geometry "
          "legitimate".format("-" if sp is None else "{0:.3g}".format(sp)),
          sp is not None and sp < 0.05 and all(abs(z) < 1.0 for z in zs)
          and bool(got), "{0}; refused {1}".format(_zs(zs or []), len(got)))
    # A V from the dipole's lower end, its arm cut into 2 more segments (so
    # its physics half can fail): measured 0.026 at 2 degrees and 0.42 at
    # 0.1 degree. Neither is refused — they part long before either ends —
    # and the second pins the docs' "not caught, and not reliable" band
    # (under about 2 degrees): if this ever settles, or is refused, the
    # docs are wrong.
    vee = lambda deg: (lambda n: [dip(n), _w(
        (0.0, 0.0, -0.5), (math.sin(math.radians(deg)), 0.0,
                           -0.5 + math.cos(math.radians(deg))),
        n + 2, key="Vee")])
    sp, zs = _dup_spread(nec, vee(2.0))
    got = W.duplicate_wires(vee(2.0)(21))
    check("NOT refused: a wire leaving the dipole's lower end at 2 degrees "
          "(a narrow V: inside each other for the first 29 mm), cut into 2 "
          "more segments — {1} settles on it (spread {0} < 0.05)".format(
              "-" if sp is None else "{0:.3g}".format(sp), ENGINE),
          sp is not None and sp < 0.05 and not got,
          "{0}; refused {1}".format(_zs(zs or []), len(got)))
    sp, zs = _dup_spread(nec, vee(0.1))
    got = W.duplicate_wires(vee(0.1)(21))
    check("  ...at 0.1 degree: NOT refused (it parts 573 mm out, before "
          "either ends) and NOT reliable either (spread {0} > 0.25) — the "
          "band under about 2 degrees the docs name as not caught".format(
              "-" if sp is None else "{0:.3g}".format(sp)),
          sp is not None and sp > 0.25 and not got,
          "{0}; refused {1}".format(_zs(zs or []), len(got)))
    # CURVES (review): two ARCS leaving the end of a feed wire at a small
    # angle, cut into chords as the writer cuts them (the points where a
    # curve was cut are not wire ends). Judged chord by chord they were
    # refused as "the same wire twice — delete one" while straight wires at
    # the same angle were not. Measured (146 MHz, arcs of 20 / 30 / 40
    # chords against 27 / 37 / 47): 0.011 at 2 degrees (1 mm wire) — the
    # straight V of the same arms 0.014 — so 0.05, the Yagi's limit.
    fan = lambda n1, n2, deg, r=0.001: (
        [_w((0.0, 0.0, 0.5), (0.0, 0.0, 0.0), 11, r=r, key="Feed")]
        + _chords(_arc_pts(n1), "Arc1", r) + _chords(_arc_pts(n2, deg),
                                                     "Arc2", r))
    zs, pp_ok = [], []
    for n1 in (20, 30, 40):
        deck = _hand_deck(fan(n1, n1 + 7, 2.0), ex=(1, 6))
        outcome, txt = nec.run(deck)
        zs.append(zin(txt) if outcome == "ran" else None)
        pp_ok.append(engine_ran_or_refused(nec, outcome, deck)
                     and outcome == "intersects")
    ok_runs = None not in zs
    sp = None
    if ok_runs:
        zm = _median_z(zs)
        sp = max(abs(z - zm) for z in zs) / abs(zm)
    got = W.duplicate_wires(fan(20, 27, 2.0))
    if ENGINE == "nec2++":
        # nec2++ refuses these arcs itself (the middle of a chord's last
        # segment lies inside the other arc's chord — its own rule, which
        # EMStudio's measured build is refused by before the run). The
        # DUPLICATE rule still passes them: that half is the same.
        check("NOT refused as wires in the same place: two ARCS (R 300 mm, "
              "90 degrees) leaving a feed wire's end 2 degrees apart — nec2++ "
              "refuses all three segmentations itself, each with the "
              "message the product's nec2++ rule predicts ({0})".format(
                  nec.msg), all(pp_ok) and len(pp_ok) == 3 and not got,
              "refused by the duplicate rule {0}".format(len(got)))
    else:
        check("NOT refused: two ARCS (R 300 mm, 90 degrees) leaving a feed "
              "wire's end 2 degrees apart, cut into other chord counts — "
              "nec2c settles on them (spread {0} < 0.05), as on straight "
              "arms".format("-" if sp is None else "{0:.3g}".format(sp)),
              ok_runs and sp < 0.05 and not got,
              "{0}; refused {1}".format(
                  _zs([z for z in zs if z is not None]), len(got)))
    for label, model in (
            ("1 degree apart (1 mm wire: they part 57 mm out, two chords "
             "along)", fan(20, 20, 1.0)),
            ("5 degrees apart with 5 mm wire (part 57 mm out, past the "
             "first 52 mm chord)", fan(9, 9, 5.0, r=0.005))):
        got = W.duplicate_wires(model)
        check("  ...{0}: NOT refused".format(label), not got,
              "refused {0}".format(len(got)))

    # (b) THE LIMITS, by name, from both sides (pure: no run needed). Each
    # pair sits on one of the rule's edges — the radius (strictly inside,
    # the LARGER of two), the overlap length (more than one radius), a
    # copy (any length), parting (never) and the span (A's own ends) — so a
    # mutant that moves an edge fails a named line here, not a crash.
    r1 = 0.001
    z_ax = lambda z0, z1, n=10, key="B", r=r1, x=0.0: _w(
        (x, 0.0, z0), (x, 0.0, z1), n, r=r, key=key)
    a_ = lambda: z_ax(0.0, 1.0, key="A")
    deg = math.radians
    cases = (
        # sideways: inside the LARGER radius, strictly
        ("a parallel copy 0.999 mm beside a 1 mm wire (its centre line "
         "inside the conductor)", [a_(), z_ax(0.0, 1.0, x=0.000999)], True),
        ("  ...exactly 1 mm beside (on the surface: not inside)",
         [a_(), z_ax(0.0, 1.0, x=0.001)], False),
        ("  ...1.001 mm beside", [a_(), z_ax(0.0, 1.0, x=0.001001)], False),
        ("a 0.25 mm wire 0.9 mm beside a 1 mm wire (inside the LARGER "
         "radius)", [a_(), z_ax(0.0, 1.0, x=0.0009, r=0.00025)], True),
        ("  ...1.0 mm beside it", [a_(), z_ax(0.0, 1.0, x=0.001,
                                             r=0.00025)], False),
        ("a 4 mm wire 3.9 mm beside a 1 mm wire",
         [a_(), z_ax(0.0, 1.0, x=0.0039, r=0.004)], True),
        ("  ...4 mm beside it", [a_(), z_ax(0.0, 1.0, x=0.004, r=0.004)],
         False),
        # along: an overlap longer than the larger radius
        ("a collinear wire overlapping the end by 1.001 mm",
         [a_(), z_ax(1.0 - 0.001001, 2.0)], True),
        ("  ...by 0.999 mm (the junction note's case: an end part-way "
         "along a segment)", [a_(), z_ax(1.0 - 0.000999, 2.0)], False),
        ("  ...meeting it END TO END", [a_(), z_ax(1.0, 2.0)], False),
        ("a copy SHORTER than the radius (0.5 mm, drawn twice)",
         [z_ax(0.2, 0.2005, 1, key="A"), z_ax(0.2, 0.2005, 1)], True),
        ("a 0.5 mm wire lying inside a long one (not a copy: shorter than "
         "the radius)", [a_(), z_ax(0.2, 0.2005, 1)], False),
        ("  ...a 1 mm wire inside (exactly as long as the radius, not "
         "longer)", [a_(), z_ax(0.25, 0.251, 1)], False),
        ("a 20 mm wire lying inside a long one, on its axis",
         [a_(), z_ax(0.2, 0.22, 1)], True),
        # meeting and parting is NOT lying along — until the angle is so
        # small that one wire ENDS still inside the other (radius / length:
        # 0.057 degree for these 1 m wires), when it is the copy it looks
        # like
        ("a wire leaving A's end at 0.1 degree (parts from it 573 mm out)",
         [a_(), _w((0.0, 0.0, 0.0), (math.sin(deg(0.1)), 0.0,
                                     math.cos(deg(0.1))), 10, key="B")],
         False),
        ("  ...at 0.01 degree (its far end still inside A: it lies along A "
         "its whole length)", [a_(), _w((0.0, 0.0, 0.0), (
             math.sin(deg(0.01)), 0.0, math.cos(deg(0.01))), 10, key="B")],
         True),
        ("a wire CROSSING A's middle at 1 degree",
         [a_(), _w((-0.5 * math.sin(deg(1)), 0.0, 0.5 - 0.5 * math.cos(
             deg(1))), (0.5 * math.sin(deg(1)), 0.0, 0.5 + 0.5 * math.cos(
                 deg(1))), 10, key="B")], False),
        ("  ...at 0.1 degree (both its ends inside A: along A)",
         [a_(), _w((-0.5 * math.sin(deg(0.1)), 0.0, 0.5 - 0.5 * math.cos(
             deg(0.1))), (0.5 * math.sin(deg(0.1)), 0.0, 0.5 + 0.5 *
                          math.cos(deg(0.1))), 10, key="B")], True),
        ("a T onto A's middle", [a_(), _w((0.0, 0.0, 0.5), (0.5, 0.0, 0.5),
                                          5, key="B")], False),
        ("a 1.8 mm stub square across A's axis, all of it inside A's "
         "conductor", [a_(), _w((-0.0009, 0.0, 0.5), (0.0009, 0.0, 0.5), 1,
                                key="B")], True),
        ("  ...the same stub 0.5 mm beyond A's END (outside A's span)",
         [a_(), _w((-0.0009, 0.0, 1.0005), (0.0009, 0.0, 1.0005), 1,
                   key="B")], False),
        # one curved edge running along itself (coil turns)
        ("a helix (one edge) with turns 0.5 mm apart, 1 mm wire: inside "
         "each other", _helix_chords(0.0005), True),
        ("  ...turns 2 mm apart (touching)", _helix_chords(0.002), False),
        # The turns' spacing is measured SQUARE to the wire: the pitch times
        # the cosine of the helix's angle (0.99999 mm at a 1 mm pitch on
        # this 30 mm coil) — so a pitch of exactly the radius is inside it,
        # as the docs say; 1.01 mm is not.
        ("  ...a pitch of EXACTLY the radius (1 mm: 0.99999 mm square to "
         "the wire)", _helix_chords(0.001, turns=2), True),
        ("  ...a pitch of 1.01 mm", _helix_chords(0.00101, turns=2), False),
        # CURVES, followed chord to chord (review): a curve copied with
        # OTHER chords (another radius cuts it differently), a piece of a
        # curve copied, one curved edge doubling back on itself from where
        # it was cut — and two arcs leaving one vertex at an angle so small
        # they never part (their far ends 0.37 mm apart, inside the 1 mm
        # conductor: the copy they look like) against one where they do.
        ("a half arc copied with OTHER chords (39 and 28 — radii 1 and "
         "2 mm)", _chords(_arc_pts(39, sweep=180.0), "Arc", 0.001)
         + _chords(_arc_pts(28, sweep=180.0), "Copy", 0.002), True),
        ("a copy of the first QUARTER of a half arc (a piece of a curve)",
         _chords(_arc_pts(40, sweep=180.0), "Arc")
         + _chords(_arc_pts(20, sweep=90.0), "Piece"), True),
        ("a HAIRPIN: one curved edge doubling back 0.3 mm beside itself "
         "from a point where it was cut into chords",
         _chords([(0.0, 0.0, 0.0), (0.0, 0.0, 0.25), (0.0, 0.0, 0.5),
                  (0.0003, 0.0, 0.25), (0.0003, 0.0, 0.1)], "Pin"), True),
        ("two arcs leaving one vertex 0.05 degree apart (never part: their "
         "far ends 0.37 mm apart)", _chords(_arc_pts(20), "Arc1")
         + _chords(_arc_pts(20, 0.05), "Arc2"), True),
        ("  ...0.5 degree apart (part 115 mm out, on their fifth chord)",
         _chords(_arc_pts(20), "Arc1") + _chords(_arc_pts(20, 0.5), "Arc2"),
         False),
        # A curve whose LAST chord the deck's six figures make zero-long
        # (0.5 and 0.5000000001 are both written "0.5"): NEC-2 never sees
        # it, so the cut before it is where the edge ends — or the 300 mm
        # chord lying on A's axis would have nothing to continue into, and
        # would pass.
        ("a curve whose last chord the six figures make zero-long, its "
         "other chord 300 mm along A's axis: it ENDS where its deck wires "
         "end", [a_()] + _chords([(0.0, 0.0, 0.2), (0.0, 0.0, 0.5),
                                  (0.0, 0.0, 0.5000000001)], "Bent"), True),
    )
    for label, wires, want in cases:
        try:
            got, err = W.duplicate_wires(wires), ""
        except Exception as exc:                             # noqa: BLE001
            # A crash here is THIS check's failure, by name — not the
            # gate's (the zero-long chord case divides by zero with the
            # zero-length guards gone: mutant D25).
            got, err = None, repr(exc)[:200]
        check("{0}: {1}".format(label, "REFUSED" if want else "not refused"),
              got is not None and bool(got) == want, err or
              "{0} record(s){1}".format(
                  len(got), "; first {0:.4g} mm long, {1:.3g} mm apart"
                  .format(got[0]["len_m"] * 1e3, got[0]["sep_m"] * 1e3)
                  if got else ""))
    # Judged on the DECK's six figures: a copy drawn 0.97 mm beside a wire
    # 10 m out is WRITTEN 1 mm beside it ("10.001") — on its surface, not
    # inside — and judged as written (drawn, it would be refused).
    far = [_w((10.0, 0.0, 0.0), (10.0, 0.0, 1.0), 10, key="A"),
           _w((10.00097, 0.0, 0.0), (10.00097, 0.0, 1.0), 10, key="B")]
    check("judged on the deck's six figures: drawn 0.97 mm beside a wire "
          "10 m out, written 1 mm beside it — not refused, as written",
          not W.duplicate_wires(far), "")
    zl = [a_(), _w((0.0, 0.0, 0.5), (0.0, 0.0, 0.5), 1, key="Zero")]
    try:
        zl_got, zl_err = W.duplicate_wires(zl), ""
    except Exception as exc:                                 # noqa: BLE001
        # A crash here is THIS check's failure, by name — not the gate's.
        zl_got, zl_err = None, repr(exc)[:200]
    check("a zero-length deck wire on A's axis is not 'along' anything (and "
          "does not crash the check)", zl_got == [], zl_err)

    # (c) THE WORDS, both edges by Label, where, and the fix. Whole
    # sentences where a word matters (which materials, "lists it twice",
    # the separation, a curve's TOTAL): a phrase check of a fragment once
    # passed a garbled "remove it from remove one of ..." (fixed).
    # Each kind once: listed twice (two materials), a copy, an overlap, a
    # wire inside another, a coil running along itself, a copy turned by a
    # hair (the LARGER separation, from the far end), one edge doubling
    # back (one pair: "Two straight pieces"); and from the review: ONE line
    # per pair of edges (an arc copied with other chords, a piece of an arc
    # copied — judged chord by chord, two or three contradictory lines), a
    # coil's length never more than the coil (summed chord pair by chord
    # pair, a 1,884 mm coil said "5191 mm"), a pair the deck's six figures
    # put in one place called that and not a copy to delete, and the limit
    # of six lines with the count of the rest (untested before: a message
    # that silently dropped every place but the first passed).
    twice = [dip(), dip()]
    twice[0].update(ref=0, material="Copper")
    twice[1].update(ref=1, material="PEC")
    X = 1234.5671                  # written 1234.57, as is X + 3 mm
    seven = []
    for j in range(7):
        seven += [_w((0.1 * j, 0.0, -0.5), (0.1 * j, 0.0, 0.5), 21,
                     key="D{0}".format(j)),
                  _w((0.1 * j, 0.0, -0.5), (0.1 * j, 0.0, 0.5), 21,
                     key="C{0}".format(j))]
    # (label, wires, labels, phrases that must appear, phrases that must
    # NOT, the number of "  * " lines or None, the last line or None)
    words = (
        ("an edge listed by two materials",
         twice, {"Dipole": "Dipole"},
         ("NEC-2 cannot solve this model as drawn: wires lie along each "
          "other in the same place",
          "solves that WITHOUT an error into a meaningless result",
          "'Dipole' Edge1 is in the model twice: materials 'Copper' and "
          "'PEC' both list it, so it is written as two wires in the same "
          "place (1000 mm, from (0, 0, -500) mm to (0, 0, 500) mm). A wire "
          "belongs to ONE material: remove it from one of them.",
          "(Deck wires 1 and 2.)"), (), 1, None),
        ("a copy left in place", [dip(), dip(key="Copy")],
         {"Dipole": "Dipole", "Copy": "Dipole copy"},
         ("'Dipole' Edge1 and 'Dipole copy' Edge1 lie on top of each other "
          "along their whole length (1000 mm, from (0, 0, -500) mm to "
          "(0, 0, 500) mm): the same wire twice",
          "Delete one of them, or remove it from its material."), (), 1,
         None),
        ("an overlap", [z_ax(0.0, 1.0, key="A"), z_ax(0.5, 1.5)],
         {"A": "Wire A", "B": "Wire B"},
         ("'Wire A' Edge1 and 'Wire B' Edge1 overlap along 500 mm, from "
          "(0, 0, 500) mm to (0, 0, 1000) mm: one runs on inside the other",
          "trim one so they meet END to END at a shared vertex"), (), 1,
         None),
        # The fix for a separate conductor: the two radii ADDED apart (the
        # conductors touch) — one radius, the refusal's limit, would leave
        # them overlapping (review).
        ("a wire inside another", [a_(), z_ax(0.2, 0.4, x=0.0004)],
         {"A": "Mast", "B": "Stray"},
         ("'Stray' Edge1 lies inside 'Mast' Edge1 along its whole length "
          "(200 mm, from (0.4, 0, 200) mm to (0.4, 0, 400) mm), their centre "
          "lines 0.4 mm apart — inside the larger radius (1 mm): a wire "
          "within another's conductor",
          "move it so the centre lines are at least 2 mm apart (the two "
          "radii added: the conductors then touch) — better, several "
          "radii."), (), 1, None),
        ("a coil whose turns are inside each other", _helix_chords(0.0005),
         {"Coil": "Coil"},
         ("Straight pieces of 'Coil' Edge1 (where EMStudio cut it into "
          "straight pieces) lie along each other over 565 mm of its 565 mm "
          "length, their centre lines 0.5 mm apart — inside its radius "
          "(1 mm): the edge runs along itself — for a coil, its turns closer "
          "together, centre to centre, than the wire's radius (measured "
          "square to the wire, so a pitch of exactly the radius is too "
          "close). Re-route it: more pitch, or a thinner radius.",
          "(Deck wires 1-144.)"), (), 1, None),
        # Every turn inside the next AND the one after (0.25 mm pitch): the
        # length is the coil's, the separation the nearest turn's.
        ("a 10-turn coil at 0.25 mm pitch", _helix_chords(0.00025, turns=10),
         {"Coil": "Coil"},
         ("lie along each other over 1884 mm of its 1884 mm length, their "
          "centre lines 0.25 mm apart",), (), 1, None),
        # A copy turned by a hair about a shared end: the centre lines part
        # towards the far end, and the words give the LARGER separation (at
        # the far end, not 0 at the shared one).
        ("a copy turned 0.01 degree about a shared end",
         [a_(), _w((0.0, 0.0, 0.0), (math.sin(deg(0.01)), 0.0,
                                     math.cos(deg(0.01))), 10, key="B")],
         {"A": "Mast", "B": "Copy"},
         ("'Mast' Edge1 and 'Copy' Edge1 lie on top of each other along their "
          "whole length (1000 mm, from (0, 0, 0) mm to (0.174533, 0, 1000) "
          "mm), their centre lines 0.175 mm apart — inside the larger radius "
          "(1 mm)",), (), 1, None),
        # ONE pair of one edge's pieces: a curve doubling back along itself
        # from where it was cut (both pieces' 800 mm of its 900 mm lie
        # along the other).
        ("an edge doubling back along itself",
         _chords([(0.0, 0.0, 0.0), (0.0, 0.0, 0.5), (0.0003, 0.0, 0.1)],
                 "Hook"), {"Hook": "Hook"},
         ("Two straight pieces of 'Hook' Edge1 (where EMStudio cut it into "
          "straight pieces) lie along each other over 800 mm of its 900 mm "
          "length, their centre lines 0.3 mm apart — inside its radius "
          "(1 mm): the edge runs along itself",), (), 1, None),
        ("a half arc copied with other chords (radii 1 and 2 mm)",
         _chords(_arc_pts(39, sweep=180.0), "Arc", 0.001)
         + _chords(_arc_pts(28, sweep=180.0), "Copy", 0.002),
         {"Arc": "Arc", "Copy": "Arc copy"},
         ("'Arc' Edge1 and 'Arc copy' Edge1 lie on top of each other along "
          "their whole length (942 mm along the curve, from (0, 0, 0) mm to "
          "(600, 0, 0) mm), their centre lines 0.472 mm apart — inside the "
          "larger radius (2 mm): the same wire twice",
          "(Deck wires 1-39 and 40-67.)"),
         ("overlap", "lies inside"), 1, None),
        ("a copy of a quarter of a half arc",
         _chords(_arc_pts(40, sweep=180.0), "Arc")
         + _chords(_arc_pts(20, sweep=90.0), "Piece"),
         {"Arc": "Arc", "Piece": "Arc piece"},
         ("'Arc piece' Edge1 lies inside 'Arc' Edge1 along its whole length "
          "(471 mm along the curve, from (0, 0, 0) mm to (300, 0, -300) mm): "
          "a wire within another's conductor",),
         ("lie on top of each other", "overlap"), 1, None),
        # Drawn 3 mm apart, 1,234.567 m out: both written x = 1234.57.
        ("two masts 3 mm apart that the deck's six figures write in one "
         "place", [_w((X, 0.0, -0.5), (X, 0.0, 0.5), 21, key="A"),
                   _w((X + 0.003, 0.0, -0.5), (X + 0.003, 0.0, 0.5), 21,
                      key="B")],
         {"A": "Mast", "B": "Second mast"},
         ("'Mast' Edge1 and 'Second mast' Edge1 are apart as drawn, but "
          "1235 m from the origin the deck's six significant figures write "
          "them inside each other's conductor — a coordinate there steps in "
          "10 mm — along 1000 mm, from (1234570, 0, -500) mm to (1234570, 0, "
          "500) mm, and NEC-2 would solve them as one wire drawn twice. Move "
          "the model nearer the origin.",),
         ("Delete one", "a copy left in place", "e+0"), 1, None),
        ("a dipole drawn three times: three pairs, three lines, no 'more'",
         [dip(), dip(key="Copy"), dip(key="Copy2")], {},
         ("'Copy' Edge1 and 'Copy2' Edge1 lie on top of each other",
          "(Deck wires 2 and 3.)"), ("more such place",), 3, None),
        ("seven separate copies: six lines, then the count of the rest",
         seven, {},
         ("'D5' Edge1 and 'C5' Edge1 lie on top of each other",),
         ("'D6' Edge1",), 6, "...and 1 more such place."))
    for label, wires, labels, phrases, absent, n_lines, last in words:
        text = _dup_words(wires, labels)
        missing = [p for p in phrases if p not in text]
        wrong = [p for p in absent if p in text]
        rows = text.splitlines()
        got_n = sum(1 for r in rows if r.startswith("  * "))
        check("words — {0}: {1}{2}{3}".format(
            label, "; ".join(p[:44] for p in phrases),
            "" if not absent else "; never: " + "; ".join(absent),
            "" if n_lines is None else "; {0} line(s)".format(n_lines)),
            not missing and not wrong and got_n == n_lines
            and (last is None or (rows and rows[-1] == last)),
            "missing {0}, wrong {1}, {2} line(s) in {3!r}".format(
                missing, wrong, got_n, text[:500]))

    # (d) THE PRODUCT end to end: documents, every deck path, every engine.
    # FreeCAD documents with Labels unlike their object names (an internal
    # name in a message fails), through the writer, the runner (counting
    # solver processes: a refusal must start none) with nec2c AND with
    # nec2++ resolved (nec2++ runs an exact copy itself: its own rule skips
    # wires whose ends meet, and parallel lines — so it is the engine where
    # this refusal is the only one), Run Solver's preflight (must show it
    # and NOT offer the solid repair — a ConnectionModelError, not a plain
    # WireModelError — WITH a solid in the analysis, or the offer could not
    # be made and the check could not fail; review), the Isolation Matrix
    # and the Pro Array Designer; and three legitimate documents written
    # byte for byte as with the check switched off — it may only ever
    # refuse, never alter.
    PP = W.NEC2PP_ENGINE
    from emstudio.solvers import base

    # A nec2++ the product resolves as the MEASURED build, as part 4 does
    # (its hash registered, removed in main()'s cleanup); the stand-in hands
    # the deck to nec2c — but a refusal must come before any process.
    fake_pp = _stand_in(wd, "nec2++", _pass_on(nec.exe)[0],
                        win=_pass_on(nec.exe)[1],
                        sub="dup")
    fake_sha = _sha256_file(fake_pp)
    if fake_sha not in base.NEC2PP_MEASURED_BUILDS:
        base.NEC2PP_MEASURED_BUILDS[fake_sha] = "the gate's nec2++ stand-in"
        _REGISTERED.append(fake_sha)
    check("the part-5 nec2++ stand-in is 'nec2++' to the product (the "
          "measured build) — or the nec2++ checks below would test nec2c",
          base.nec2_engine(fake_pp) == PP, repr(base.nec2_engine(fake_pp)))

    def _no_process_run(ana, sol, exe, version, sub):
        """runner.run with ``exe`` resolved, SolverJob counting: (error,
        number of solver processes it tried to start)."""
        started = []
        real_job = runner.SolverJob

        class _NoJob(object):
            def __init__(self, *a, **k):
                started.append(a)
                raise RuntimeError("a solver process was started")

        runner.SolverJob = _NoJob
        err = None
        try:
            with _Backend(exe, version):
                runner.run(ana, sol, workdir=os.path.join(wd, sub))
        except Exception as exc:                             # noqa: BLE001
            err = exc
        finally:
            runner.SolverJob = real_job
        return err, len(started)

    dup_head = "wires lie along each other in the same place"
    pp_head = "nec2++, the NEC-2 engine this run would use"
    for case, phrases, n_lines in (
            ("two_materials", ("'Dipole' Edge1 is in the model twice: "
                               "materials 'PEC A' and 'PEC B' both list it",),
             1),
            ("one_material_twice", ("'Dipole' Edge1 is in the model twice: "
                                    "material 'PEC A' lists it twice, so it "
                                    "is written as two wires in the same "
                                    "place (1000 mm, from (0, 0, -500) mm to "
                                    "(0, 0, 500) mm). Remove one of the two "
                                    "references to it from 'PEC A'.",), 1),
            ("copy", ("'Dipole' Edge1 and 'Dipole copy' Edge1 lie on top of "
                      "each other",), 1),
            ("arc_copy", ("'Arc' Edge1 and 'Arc copy' Edge1 lie on top of "
                          "each other along their whole length (942 mm along "
                          "the curve, from (300, 0, 0) mm to (-300, 0, 0) "
                          "mm)",), 1),
            # Another material, 2 mm: cut into other chords — ONE line.
            ("arc_copy_radii", ("'Arc' Edge1 and 'Arc copy' Edge1 lie on top "
                                "of each other along their whole length (942 "
                                "mm along the curve, from (300, 0, 0) mm to "
                                "(-300, 0, 0) mm)", "larger radius (2 mm)"),
             1)):
        doc = FreeCAD.newDocument("cngate_dup_" + case)
        ana, sol = _dup_doc(doc, case)
        path = os.path.join(wd, "dup_{0}.nec".format(case))
        err = None
        try:
            W.write_nec(ana, sol, path)
        except Exception as exc:                             # noqa: BLE001
            err = exc
        msg = str(err or "")
        missing = [p for p in phrases if p not in msg]
        got_n = sum(1 for r in msg.splitlines() if r.startswith("  * "))
        check("{0}: write_nec refuses it (ConnectionModelError), in the "
              "user's names, {1} line, and writes no deck".format(
                  case, n_lines),
              isinstance(err, W.ConnectionModelError) and not missing
              and got_n == n_lines and not os.path.exists(path),
              "missing {0}, {1} line(s) in {2!r}".format(
                  missing, got_n, msg[:400]))
        if case in ("two_materials", "copy"):
            # nec2++ resolved (the engine on EMStudio's Windows install):
            # refused by THIS check alone — no nec2++ intersection line, as
            # nec2++ itself runs an exact copy — before any process.
            err = None
            try:
                W.build_wire_model_multi(ana, sol, engine=PP)
            except Exception as exc:                         # noqa: BLE001
                err = exc
            err_r, n_started = _no_process_run(ana, sol, fake_pp, "",
                                               "dup_pp_" + case)
            check("  ...for nec2++ too (nec2++ runs an exact copy itself): "
                  "build_wire_model_multi and runner.run refuse it with "
                  "these words, no nec2++ intersection line, no solver "
                  "process", all(
                      isinstance(e, W.ConnectionModelError)
                      and dup_head in str(e) and phrases[0] in str(e)
                      and pp_head not in str(e) for e in (err, err_r))
                  and n_started == 0, "{0!r} / {1!r}; started {2}".format(
                      err, err_r, n_started)[:400])
        if case == "two_materials":
            # The deck it WOULD have written (the check switched off) is the
            # meaningless one: exit 0, a near-zero Zin.
            real = W.duplicate_wires
            W.duplicate_wires = lambda wires: []
            lines, why = [], ""
            try:
                W.write_nec(ana, sol, path)
                with open(path) as fh:
                    lines = fh.read().splitlines()
            except Exception as exc:                         # noqa: BLE001
                # Still refused with the check switched off: this check's
                # failure, by name (the switch did not reach the product).
                why = repr(exc)[:200]
            finally:
                W.duplicate_wires = real
            outcome, txt = nec.run(lines) if lines else (why, "")
            z = zin(txt) if outcome == "ran" else None
            check("  ...the deck it would have written (the edge twice) runs "
                  "in {0}, exit 0, Zin {1} — the near-short this refusal "
                  "stands in front of".format(
                      ENGINE, "-" if z is None else "{0:.3g}{1:+.3g}j".format(
                          z.real, z.imag)),
                  sum(1 for ln in lines if ln.startswith("GW ")) == 2
                  and outcome == "ran" and z is not None and abs(z) < 0.01,
                  outcome)
            for what, call in (
                    ("write_nec_farfield (the pattern pass, the Element "
                     "Designer's far field)", lambda: W.write_nec_farfield(
                         ana, sol, os.path.join(wd, "dup_ff.nec"), 142e6)),
                    ("build_wire_model (Run Solver's preflight)",
                     lambda: W.build_wire_model(ana, sol))):
                err = None
                try:
                    call()
                except Exception as exc:                     # noqa: BLE001
                    err = exc
                check("  ...{0} refuses it too, same words".format(what),
                      isinstance(err, W.ConnectionModelError)
                      and phrases[0] in str(err), repr(err)[:200])
            err, n_started = _no_process_run(ana, sol, nec.exe,
                                             ENGINE_VERSION, "dup_run")
            check("  ...runner.run (Run Solver, {0} resolved) raises it and "
                  "starts no solver process".format(ENGINE),
                  isinstance(err, W.ConnectionModelError)
                  and n_started == 0 and phrases[0] in str(err),
                  "{0!r}; started {1}".format(err, n_started)[:300])
            # The preflight WITH A SOLID in the analysis (find_solid_reference
            # answering a Part::Box, the message box a recorder — as
            # gui_smoke's connection-refusal case does): without one, the
            # generic branch warns once and returns False too, so "no solid
            # repair offered" held by construction (review: putting a
            # ConnectionModelError back on the solid-repair path passed).
            from emstudio.antenna import from_selection as fs
            from PySide import QtWidgets as QW

            solid = doc.addObject("Part::Box", "DupSolidOnTheSide")
            doc.recompute()
            warned, boxes = [], []

            class _Box(object):
                Question = AcceptRole = Cancel = Warning = DestructiveRole = 0

                def __init__(self, *a, **k):
                    boxes.append(a)

                def __getattr__(self, name):
                    return lambda *a, **k: None

                def clickedButton(self):
                    return object()          # never the repair button

            real_warn, real_box = C._warn, QW.QMessageBox
            real_find = fs.find_solid_reference
            C._warn = lambda text: warned.append(text)
            QW.QMessageBox = _Box
            fs.find_solid_reference = lambda _a: solid
            go, why = None, ""
            try:
                with _Backend(nec.exe, ENGINE_VERSION):
                    go = C._RunSolver._nec2_preflight(ana, sol)
            except Exception as exc:                         # noqa: BLE001
                # Reaching the repair's dialog under freecadcmd can raise
                # (no main window): a failure of THIS check, by name.
                why = repr(exc)[:200]
            finally:
                C._warn, QW.QMessageBox = real_warn, real_box
                fs.find_solid_reference = real_find
            check("  ...Run Solver's preflight, with a SOLID also in the "
                  "analysis, shows it and does not start the run — and offers "
                  "no rebuild of the solid (no message box)",
                  go is False and len(warned) == 1 and not boxes
                  and phrases[0] in warned[0], "{0} {1!r} {2} box(es) {3}"
                  .format(go, [w[:80] for w in warned], len(boxes), why))
        FreeCAD.closeDocument(doc.Name)

    # Two ports: until 2026-10-20 the ONLY case refused, in the raw key's
    # words ("wire edge ('DupL1', 'Edge1') is referenced more than once")
    # and as a plain WireModelError (so the preflight offered the solid
    # repair). Now the same refusal as one port.
    doc = FreeCAD.newDocument("cngate_dup_two_ports")
    ana, sol = _dup_doc(doc, "two_ports_twice")
    err = None
    try:
        W.build_wire_model_multi(ana, sol)
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    check("two ports, one edge listed by two materials: the same refusal as "
          "one port (ConnectionModelError, by Label, both materials) — not "
          "the old raw-key 'referenced more than once'",
          isinstance(err, W.ConnectionModelError)
          and "'Dipole' Edge1 is in the model twice: materials 'PEC A' and "
              "'PEC B' both list it" in str(err)
          and "DupL" not in str(err), repr(err)[:300])
    FreeCAD.closeDocument(doc.Name)

    # The overlap part 4 refuses for nec2++ only: now refused for EVERY
    # engine, this refusal FIRST in the message (nec2++'s own after it).
    doc = FreeCAD.newDocument("cngate_dup_overlap")
    ana, sol = _dup_doc(doc, "overlap")
    msgs = {}
    for eng in (None, "nec2c", PP):
        try:
            W.build_wire_model_multi(ana, sol, engine=eng)
            msgs[eng] = ""
        except W.ConnectionModelError as exc:
            msgs[eng] = str(exc)
    phrase = "'Wire A' Edge1 and 'Wire B' Edge1 overlap along 500 mm"
    i_dup = msgs[PP].find("wires lie along each other in the same place")
    i_pp = msgs[PP].find("nec2++, the NEC-2 engine this run would use")
    check("an overlap (part 4's): refused for no engine, nec2c AND nec2++ "
          "alike; for nec2++ this refusal comes first, nec2++'s own words "
          "after it", all(phrase in msgs[e] for e in msgs)
          and "nec2++" not in msgs[None] and 0 <= i_dup < i_pp,
          "{0}".format({str(e): m[:60] for e, m in msgs.items()}))
    FreeCAD.closeDocument(doc.Name)

    # The Isolation Matrix / Array Designer builder (its own decks).
    doc = FreeCAD.newDocument("cngate_dup_iso")
    ana, sol = _dup_doc(doc, "iso_copy")
    err = None
    try:
        isolation.build_multiport_model(ana, sol)
    except Exception as exc:                                 # noqa: BLE001
        err = exc
    check("the Isolation Matrix / Array Designer builder refuses a copy left "
          "on one of its antennas (IsolationModelError, the same words)",
          isinstance(err, isolation.IsolationModelError)
          and "'Far dipole' Edge1 and 'Far dipole copy' Edge1 lie on top of "
              "each other" in str(err), repr(err)[:300])
    iso_started = []
    real_iso_job = isolation.SolverJob

    class _Count(real_iso_job):
        def __init__(self, *a, **k):
            iso_started.append(a)
            super(_Count, self).__init__(*a, **k)

    isolation.SolverJob = _Count
    try:
        err = None
        try:
            with _Backend(nec.exe, ENGINE_VERSION):
                isolation.isolation_matrix(
                    ana, sol, workdir=os.path.join(wd, "dup_iso"))
        except Exception as exc:                             # noqa: BLE001
            err = exc
        check("  ...isolation_matrix refuses it before any of its drive runs "
              "starts", isinstance(err, isolation.IsolationModelError)
              and not iso_started, "{0!r}; {1} started".format(
                  err, len(iso_started))[:300])
        array_system = _array_system("Array Designer on a copied antenna")
        if array_system is not None:
            err = None
            try:
                with _Backend(nec.exe, ENGINE_VERSION):
                    array_system.drive_array(
                        ana, sol, [1.0, 1.0], 142e6,
                        workdir=os.path.join(wd, "dup_arr"), pattern=False)
            except Exception as exc:                         # noqa: BLE001
                err = exc
            check("  ...and the Array Designer (drive_array) before any "
                  "solver run", isinstance(err, isolation.IsolationModelError)
                  and "'Far dipole copy' Edge1" in str(err)
                  and not iso_started, "{0!r}; {1} started".format(
                      err, len(iso_started))[:300])
    finally:
        isolation.SolverJob = real_iso_job
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.newDocument("cngate_dup_iso_clean")
    ana, sol = _dup_doc(doc, "iso_clean")
    try:
        wires, ports, _x = isolation.build_multiport_model(ana, sol)
        ok, why = len(wires) == 2 and len(ports) == 2, ""
    except Exception as exc:                                 # noqa: BLE001
        ok, why = False, repr(exc)[:200]
    check("  ...the same two antennas without the copy build", ok, why)
    FreeCAD.closeDocument(doc.Name)

    # Legitimate documents: built, and the deck byte for byte the one
    # written with the check switched off (it only ever refuses).
    # The curved fan: two arcs leaving the feed's end 2 degrees apart — the
    # review's false refusal, as a document (the arcs cut by the writer).
    for case, n_gw in (("touching", 2), ("vee", 2), ("curved_fan", None)):
        doc = FreeCAD.newDocument("cngate_dup_" + case)
        ana, sol = _dup_doc(doc, case)
        decks = {}
        real = W.duplicate_wires
        for on in (True, False):
            if not on:
                W.duplicate_wires = lambda wires: []
            p = os.path.join(wd, "dup_{0}_{1}.nec".format(case, on))
            try:
                W.write_nec(ana, sol, p)
                with open(p) as fh:
                    decks[on] = fh.read()
            except Exception as exc:                         # noqa: BLE001
                decks[on] = "REFUSED: {0}".format(str(exc)[:160])
            finally:
                W.duplicate_wires = real
        outcome, _txt = nec.run(decks[True].splitlines())
        gw = decks[True].count("GW ")
        # nec2++ runs all three (measured on the VM, 2026-10-20: the
        # writer's chords for the curved fan pass nec2++'s own rule, where
        # the hand-cut arcs of the spread check above do not). Whichever it
        # does, it must be what the product's nec2++ rule predicts for THIS
        # deck: run it, or refuse it with the predicted message.
        check("{0}: written, byte for byte the deck without the check, and "
              "{1} {2}".format(case, ENGINE, "refuses it itself, as the "
                               "product's nec2++ rule predicts"
                               if outcome == "intersects" else "runs it"),
              decks[True] == decks[False]
              and (gw == n_gw if n_gw else gw > 3)
              and engine_ran_or_refused(nec, outcome,
                                        decks[True].splitlines()),
              "{0} GW cards; {1} / {2} {3}".format(
                  gw, decks[True][:80], outcome, nec.msg))
        FreeCAD.closeDocument(doc.Name)


# ---------------------------------------------------------------------------
# the gate
# ---------------------------------------------------------------------------
def main():
    import FreeCAD

    import emstudio
    from emstudio.setup import solvers as solver_setup

    print("tree under test: {0}".format(os.path.dirname(emstudio.__file__)))
    wd = tempfile.mkdtemp(prefix="emstudio_cngate_")
    try:
        if CAPTURE:
            _capture(wd)
            return 0
        info = solver_setup.find_backend("nec2")
        if not info.found:
            # Asked for by hand, a missing solver is a FAILURE, not a skip.
            check("a NEC-2 engine is installed (nec2c or nec2++)", False,
                  "not found")
            return _verdict()
        nec = _Nec(info.path, wd)
        # Name the engine by what it PRINTS (a clean dipole, one run), and
        # take the product's own naming of the binary — by its exe hash —
        # which decides whether EMStudio refuses nec2++'s intersections
        # before the run (the measured build) or leaves them to nec2++.
        global ENGINE, PRODUCT_ENGINE, ENGINE_VERSION
        from emstudio.solvers import base
        ENGINE_VERSION = info.version
        _out, txt = nec.run(_hand_deck([_w((0.0, 0.0, -0.5),
                                           (0.0, 0.0, 0.5), 11)], ex=(1, 6)))
        m = _BANNER.search(txt or "")
        ENGINE = m.group(1) if m else None
        PRODUCT_ENGINE = base.nec2_engine(info.path, info.version)
        print("engine under test: {0} — {1} (version {2!r}); the product "
              "names it {3!r}".format(ENGINE, info.path, info.version,
                                      PRODUCT_ENGINE))
        check("the engine is one this gate knows, named by its own output "
              "banner (nec2c or nec2++), and the product's naming agrees "
              "with it", ENGINE in EXPECTED_EXECUTED and (
                  (ENGINE == "nec2c") == (PRODUCT_ENGINE == "nec2c")),
              "banner {0!r} (probe run: {1}), product {2!r}".format(
                  ENGINE, _out, PRODUCT_ENGINE))
        if ENGINE not in EXPECTED_EXECUTED:
            return _verdict()
        _rule(nec)
        _sweep(nec)
        _refusals(nec, wd)
        _snaps(nec, wd)
        _pp_corpus()
        _pp_product(nec, wd)
        _dups(nec, wd)
        print("{0} runs: {1}".format(ENGINE, nec.n))
        # The run's size, pinned (a stable NAME; the numbers in the detail).
        # In the free tree the Array Designer checks are the same sites,
        # skipped. Told by the FILE, as _array_system does (no import here).
        import emstudio
        pro = os.path.exists(os.path.join(os.path.dirname(os.path.abspath(
            emstudio.__file__)), "system", "array_system.py"))
        want_x = EXPECTED_EXECUTED[ENGINE] - (0 if pro else PRO_ONLY[ENGINE])
        want_s = EXPECTED_SKIPPED[ENGINE] + (0 if pro else PRO_ONLY[ENGINE])
        want_n = EXPECTED_NEC_RUNS[ENGINE]
        check("every check executed or skipped with its reason, and every "
              "engine run made (EXPECTED_EXECUTED / EXPECTED_SKIPPED / "
              "EXPECTED_NEC_RUNS)",
              len(EXECUTED) + 1 == want_x and len(SKIPPED) == want_s
              and nec.n == want_n,
              "{0}, {1} tree: executed {2} of {3}, skipped {4} of {5}, "
              "engine runs {6} of {7}".format(
                  ENGINE, "Pro" if pro else "free", len(EXECUTED) + 1, want_x,
                  len(SKIPPED), want_s, nec.n, want_n))
    finally:
        for d in list(FreeCAD.listDocuments()):
            if d.startswith("cngate"):
                FreeCAD.closeDocument(d)
        if _REGISTERED:
            from emstudio.solvers import base
            for sha in _REGISTERED:
                base.NEC2PP_MEASURED_BUILDS.pop(sha, None)
        shutil.rmtree(wd, ignore_errors=True)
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
        raise SystemExit("nec2 connection validation failed")
    sys.exit(0)
