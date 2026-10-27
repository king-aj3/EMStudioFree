# Changelog

All notable changes to EMStudio are recorded here.
Format loosely follows [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

> ⚠ Rename this heading on release — the step that was missed through the whole
> of 1.0.0 once already.
> ⚠ Before tagging, grep `docs/CAPABILITIES.md` for **UNRELEASED** and replace
> every marker with the real version — 1.10.0 carried six of them. ⚠ And grep
> case-INSENSITIVELY: 1.10.0 also found a lower-case `(unreleased)` that had
> been public since v1.1.0.
> ⚠ This reminder block was deleted once (between 1.10.0 and 1.10.1, when the
> next entry was written straight under the heading). It is the release safety
> net; put it back rather than letting it go.

## [1.15.0] — 2026-10-26

> **Lumped loads, and what each one carries.** A loading coil, a trap, a
> resistor or a ferrite choke can now sit at a point on a wire (NEC-2), on any
> LPDA element through its transmission-line end, or across a gap or to ground
> in an openEMS model. Results ▸ Loads gives every load's current, voltage,
> power and share of the delivered power at every swept frequency, with
> `loads.csv` and one note line, on both solvers. On the shipped 100 kHz mast
> a 0.9073 mH base coil with 2.85 Ω of loss takes 41.5 % of the delivered
> power and, at 1 kW, carries 12.1 A rms with 9.7 kV peak across it
> (tutorial 38).
>
> **Models NEC-2 cannot solve are refused before the run, in your names.** A
> connection nec2c cannot make, a wire drawn twice or two wires overlapping,
> a wire ending on another or crossing it on the Windows nec2++: none of
> these runs to a meaningless answer any more, and a model NEC prints NaN for
> is no longer read as a dead short. A wire drawn onto the middle of another, which NEC-2 silently leaves
> unconnected, gets a note naming both parts and the fix (tutorial 39).
>
> **Feeds and line ends on wires standing on the ground.** A whip standing on
> the ground is fed at its foot whether it is drawn straight, as a curve, as
> a solid or as several edges, and a transmission line ending on it connects
> at its base. The Antenna Isolation Matrix refuses an analysis holding a
> transmission line instead of solving without it.
>
> **Solver Setup and stopping.** Every solver row has a path field with
> Browse and Clear, and openEMS in `/opt/openEMS` is found (asked for in a
> GitHub issue). A solver's time limit fires when it prints nothing, and
> Cancel stops the whole solver process tree, OpenFOAM's and Palace's MPI
> ranks included.
>
> **What can change for an existing document:** each entry below says, against
> v1.14.0. Every shipped example and template writes v1.14.0's NEC-2 decks
> byte for byte. The owner's rulings for this release are recorded in the
> entries they shaped and in `docs/PROJECT_MEMORY.md`.
>
> **Proof before the tag (2026-10-26/27, the home Linux box, the Windows build
> VM and the M1 build host):**
> * FAST tier, Linux, on the stamped release commit: **59 ok / 0 failed /
>   0 skipped, 3,009 executed checks** (v1.14.0's was 55/0/0, 2,366). Before
>   the stamp the only red was `doc_counts`, on two home paths in the site's
>   validation page; `gen_validation.py` and the release tool's site-zip
>   rebuild removed them.
> * `gui_smoke` 51/51 on the stamped tree, FreeCAD 0.21.2 offscreen.
> * `smoke`: green on python3 and on `freecadcmd` 0.21.2.
> * Windows (the build VM), a pull of the work commits before the stamp:
>   `smoke` passed; FAST 53 ok / 3 failed / 3 skipped, 2,889 executed checks.
>   The three reds: `doc_counts`, on the same site-page home paths the stamp
>   removed; `solver_versions`, whose reference table names other solver
>   versions than the VM has installed; and `openfoam_runner_cancel`, a
>   POSIX-only gate whose skip the battery counts as a failure on Windows.
>   The last two are as on v1.14.0. `antenna_from_selection` (106 checks) and
>   `wire_from_solid` (28) passed on FreeCAD 1.1.3 with nec2++ 2.3.4.
> * macOS FAST, under FreeCAD 1.1.4's Python: 55 ok / 1 failed / 3 skipped,
>   2,960 executed checks. The failure is `solver_versions`, as on v1.14.0.
> * Free tree: audit clean, 619 public files, `--check` 0 drift; free FAST
>   45 ok, 2,280 executed checks; free `smoke` green on python3 and
>   `freecadcmd` 0.21.2.
> * **Pre-tag proof: the FULL `--all` battery ran complete on the release
>   commit itself — 125 ok / 0 failed / 0 skipped in 20,997.5 s (5.8 h),
>   5,100 executed checks across 125 gates**, launched 2026-10-26 19:28 by
>   `tools/battery_proof.py`. The toolchain was stamped at launch and was
>   unchanged at exit (kernel 7.0.0-38, Elmer PPA 202610231434, FreeCAD
>   0.21.2 `freecadcmd`), the tree was clean at exit, and all 11 Elmer gates
>   were green. The release was committed first and the battery started on
>   that commit, so the only delta between the proved tree and the tag is
>   this proof paragraph and the handoff notes (`docs/NEXT_SESSION.md`,
>   `docs/PROJECT_MEMORY.md`).

### Added — lumped loads at a point on a wire (NEC-2)

> Asked for on the FreeCAD forum: a ham isolating a J-pole from its mast with a
> ferrite common-mode choke on the coax wanted to model the choke, and EMStudio
> could not put an impedance at one point on a wire (it wrote only `LD 5`, the
> wire-conductivity card).

* **Analysis ▸ Lumped Load** — select ONE wire edge and the load sits on that
  edge's centre segment (on a fed edge, the feed segment; on a line end, the
  line end's segment: *Where it lands*): a loading coil, a trap, a resistor, a series
  capacitor, a choke on a coax shield drawn as a wire. `LoadType` is
  **Series R-L-C** (NEC-2 `LD 0`), **Parallel R-L-C** (`LD 1`) or **Fixed
  R + jX** (`LD 4`, the same value at every swept frequency — the results pane
  says so on a sweep). ⚠ **Type the unit** ("50 Ohm", "2.5 uH", "10 pF"). In a
  script, FreeCAD reads the Ω symbol, or a bare number, as its INTERNAL unit
  (`obj.Resistance = "50 Ω"` becomes 5e-5 Ω, silently). In the property editor
  the Ω symbol is refused, and a bare number takes the unit the field shows:
  with the default unit system (Standard) or MKS, Ohm in a Resistance under
  1 kΩ, nH in an empty Inductance and pF in an empty Capacitance; with the
  other unit systems, FreeCAD's internal unit. A value small enough at
  mid-band to be such a slip is noted, field by field (see *the unit-slip
  note* below). ⚠ **0 means "element absent"**, NEC-2's
  own convention: a series C of 0 is a SHORT (no capacitor), a parallel branch
  of 0 is open.
* **Where it lands.** The edge is forced to an odd segment count, so on a
  straight edge the centre segment sits on the midpoint at ANY segment count —
  a new sweep or a different `SegmentsPerWavelength` cannot move it. A curved
  edge is chords: the load rides the chord nearest the midpoint, up to half a
  chord (≤ λ/20) off it, and that can change with the sweep. On the edge that
  carries the excited port it goes on the FEED segment, in series with the
  source (base loading; on a grounded monopole that is the base segment, drawn
  either way up; on a curve standing on the ground, the base segment of its
  foot chord) — except where a transmission line also ends on that edge (an
  LPDA's fed element, or a base-fed monopole's line: a line end on a fed
  edge connects on the feed segment): see the line-end entries below. On an
  edge with no excited port where a line ends, the load goes where the line
  end does: on an edge standing on the ground, its BASE segment (the
  passive vertical of a phased pair). To place a load
  part-way along a long wire, draw the wire
  with a short edge there. The results pane — and the Report view — note each
  load's edge, position in mm (and its offset from the midpoint on a curved
  edge), deck wire and segment, and impedance at mid-band.
* **The analysis it goes into** is the one whose material covers the picked
  wire, not the document's first; select the analysis with the edge to choose
  explicitly.
* **Refused, each with a message saying what to do:** a vertex (NEC-2 loads a
  segment, not a junction), a whole multi-edge object, two references, two
  loads on one edge, an edge no material covers, negative R/L/C (an active
  element nec2c accepts silently), an
  all-zero load (a parallel one makes nec2c return NO impedance with exit code
  0), and values set on fields the chosen type does not use. These refusals
  have their own error type, so **Run Solver's preflight shows them instead of
  offering to rebuild a solid as a wire** (which it did for any NEC-2 failure
  in an analysis that also referenced a solid — and that repair re-points
  every material and port).
* **Palace and the multi-port NEC-2 decks (the co-site isolation matrix; the
  Pro array chain's `drive_array`) REFUSE an analysis that holds a load**,
  naming it — Palace before its pattern and cost dialogs: none of them carries
  a lumped element yet, and a run that silently left the choke out would look
  exactly like one that modelled it. openEMS models loads across a gap or to
  ground (next entry), and refuses a load on a NEC-2 wire edge before its
  dialogs.

### What can change for an existing document

* **Nothing.** No existing document holds a load, and with none the NEC-2 deck
  is byte for byte what v1.14.0 wrote (frozen in the new gate; every existing
  frozen-deck gate unchanged). The only visible change is one more button in
  the Analysis toolbar (51 commands).
* ⚠ **Going the other way:** a document saved WITH a load and opened in
  EMStudio 1.14.0 or older solves WITHOUT it — the older writer does not know
  the object. FreeCAD prints an import error to the Report view when the file
  opens; the solve itself says nothing. Mention it when sharing a file.

### Validation

* New SOLVER gate **`lumped_load_nec2`** (FreeCAD + nec2c, ~1 s, 172 nec2c
  runs, 54 checks as of this entry — the unit-slip, nec2++, line-end and
  load read-out entries below grow it):
  * the series identity Zin(loaded) − Zin(bare) = Z_load at every frequency
    for all three types and both zero-means-absent rules (worst absolute error
    0.42 Ω, at a 19 kΩ parallel resonance; worst error/tolerance 0.11), on a
    dipole feed and on a grounded whip's base drawn either way up;
  * a coil at mid-height of a 2.4 m whip at 7.1 MHz predicted by two-port
    theory from two BARE decks written by hand in the gate (worst 0.086 Ω,
    error/tolerance ≤ 0.24 — one segment off moves it ≥ 8.6 Ω), and two loads
    at once;
  * the coil an independent hand-written deck needs to resonate the whip
    (39.0 µH + 5 Ω) resonating EMStudio's model at **+0.36 %** of 7.1 MHz,
    input resistance within 0.6 %, and the same coil at the base at −26 % (the
    check proves it can tell them apart);
  * Joule loss ½|I|²R equal to nec2c's structure loss to 5 figures, at the
    segment the gate locates itself;
  * nec2c's own loading table read back (it silently ignores a segment past a
    wire's end), including "LOADED TWICE - IMPEDANCES ADDED" for a load on a
    Conductor wire;
  * placement across three segmentations and on a curved edge, the far-field
    deck, values to 9 significant figures, the results note's content against
    the gate's own numbers, the Fixed-on-a-sweep and unit-slip notes, and
    every refusal matched on its message and type.

  **44 mutations, all caught by named checks (none by a crash), and each of
  the 54 checks failed by at least one**; record in
  `build-logs/lumped-load-2026-10-18/`. ⚠ The Hall (QST, 1974) centre-loading
  formula was the first choice of anchor; its primary text could not be
  verified from an open source, so the gate uses the independent hand-written
  deck instead.
* `gui_smoke` +1 (44): the command refuses no selection and a vertex, an edge
  pick reaches the deck on the feed segment, an all-zero load is not sent to
  the solid repair, openEMS refuses a wire load before its dialogs, and the
  owning analysis is chosen. 3 GUI mutations caught (each fix broken in turn).
* **One adversarial review round, three reviewers** (engine, gate honesty,
  docs and other paths): every finding upheld and fixed — the preflight's solid
  repair, the first-analysis pick, the late openEMS/Palace refusal, the
  run-note content and Report view, the unit trap, the curved-edge wording, and
  eight gate gaps (two loads at once, a tip-down whip, the note's numbers, the
  "added" claim, two latent vacuous shapes, reported residuals, a crash-only
  catch). It also found that the choke recipe first written here (and given
  on the forum) started the shield wire at the feed point, which NEC-2 leaves
  as a silent free end; the manual now gives the right one and the forum
  answer was corrected publicly.
* **Measured on both NEC engines** (2026-10-18): nec2c 1.3.1 (on Linux; the
  engine on macOS too when it is the one found) and nec2++ 2.3.4 (the
  Windows one-click engine, on the Windows VM) treat `LD 0/1/4` the same
  way — card format, zero-means-absent, two loads on one segment adding, tag
  and segment numbering, a segment past a wire's end ignored. nec2++ solves
  the whole model — antenna and loads alike — as nec2c does at a frequency
  14.55 ppm higher (it takes the wavelength from c = 299,795,638 m/s where
  nec2c uses 299.8e6), so every resonance, a trap's included, sits about
  15 ppm lower there (about 100 Hz at 7 MHz) and nothing moves relative to
  anything else; the impedance differs noticeably only near a high-Q
  trap's resonance. The gate runs and passes on both engines (see *the
  three NEC-2 solver gates run, and pass, on nec2++* below).

### Added — lumped loads on openEMS (a line or a box across a gap, or to ground)

> The NEC-2 lumped load (above) answered the forum's ferrite-choke question on
> wires. An openEMS model refused any analysis holding a load; it now models
> one, with the same object and the same command.

* **Analysis ▸ Lumped Load on openEMS.** openEMS has no bare-wire metal, so its
  load sits where a feed port sits:
  * a **LINE**: one straight edge along X, Y or Z drawn from one conductor's
    face to the other's — across a gap cut in a conductor, or from a
    conductor to a plate (a ground plane, a patch, a PIFA's top plate); its
    direction is the element's. Select its edge, or the line object;
  * a **BOX**: an axis-aligned box or flat rectangle over a conductor's WHOLE
    cross-section, gap cut or not (openEMS's element replaces the metal inside
    it), with the load's new **Axis** property set to the direction along the
    conductor. Select the box WHOLE — a face picked in the 3-D view is turned
    into the whole box by the command (a face of a solid is never the load;
    one set any other way is refused).
  A line and a strip-wide box are different models: a line is a point
  element and the rest of its gap stays an air capacitor beside it. Measured
  apart in reflection coefficient: 0.006 (gate, ~2.5 mm cells) to 0.012
  (1 mm cells) for 50 Ω on a 10 mm strip, and on a 2 mm strip two cells wide
  up to 0.033 for a parallel LC, 0.023 for a series 1 kΩ, 0.011 for 20 nH.
  The run notes advise a box once a line's gap is two or more cells wide; the
  line keeps more stability headroom (below). Same `LoadType` and values as
  NEC-2 (0 = "element absent").
* **What openEMS gets.** A single element (R, L or C alone) is always written
  as a **PARALLEL** element — the one openEMS never destabilises (written
  series, a 1 kΩ resistor or an 80 nH coil in a 1 mm cell went NaN); an
  inductor alone is given its grid edge's own capacitance (dielectric
  included) as its C, so openEMS keeps the cell (parallel 100 nH: NaN →
  stable). Two or more elements are written as typed. An absent element is
  LEFT OUT of the openEMS call, never passed as 0: openEMS turns a parallel
  R = 0 into a short (within 0.11 % of a gap filled with metal) while its own
  warning says "treating as absent (open)". The run notes say which form was
  written and why.
* **The stability guard runs IN THE DECK, on the final grid.** openEMS cuts a
  cell's capacitance under a high-impedance series element (its Z_FACT rule),
  and below a limit the run goes NaN — exit code 0, no warning, "Energy: ~
  -nan" from the first progress line. The deck computes openEMS's own time
  step (a copy of its default formula: equal to openEMS's printed step to all
  six digits on five grids), each grid edge's capacitance (substrate included,
  by openEMS's own quarter-cell averaging) and the cut. It then applies the
  stability law measured on four grid families, with a 1.5× margin: stable
  while C_cut / C_vacuum ≥ 0.64 (c dt)² (1/da² + 1/db²), where da and db are
  the smaller cell on either side of the load's edge (for a box, its worst
  edge). A load that needs it gets a smaller time step: **TimeStepFactor t,
  with NrTS raised by 1/t** so the simulated time is kept. The note says what
  it costs (e.g. "t = 0.414 … the run takes about 2.4 × as long"). The deck's
  "starting openEMS run (NrTS=…)" line states the raised number, and the
  progress bar and the truncation note read it there; the truncation note
  now says "MaxTimesteps 60000 raised by 1/t" rather than "from
  MaxTimesteps". Below t = 0.25 the load is
  **refused** with geometry advice: a LONGER gap (its length is what counts,
  not how many cells it spans — one cell also keeps the part lumped), a line
  instead of a box, or a lower impedance. ⚠ The pre-run "how long?" estimate
  cannot know t (it needs the final grid): for an openEMS analysis with a
  load it now says a load can lengthen the run up to 4 ×, and a run the guard
  slowed is recorded in the estimate's history at its real work. ⚠ A
  dielectric under the smallest cells makes openEMS's own step larger than
  the deck's air copy (2.10× measured with εr 4.4 filling them): the runner
  compares the step openEMS prints with the one the guard assumed BEFORE the
  first timestep, and if a load would go NaN it stops the run and sets it up
  once more with openEMS's measured step (measured on a microstrip: t 0.845 →
  0.797).
* **The capacitance across a load is reported.** For a line across a cut
  conductor, the whole gap's ("283 fF across the load in all: 85.2 fF on its
  own grid edge(s) and 198 fF on the rest of the gap it bridges"): the gap is
  where the cross-sections of the two conductors the line's ends sit on face
  each other. For a load from a conductor to a plate it is the line's own
  grid edge — the capacitance between the plates is the structure's own (on
  the shipped patch template a first version reported the whole patch's
  26.3 pF "across" a shunt resistor; found and fixed in review). A parallel C
  **replaces** the gap's capacitance for a box and **adds** to the rest of
  the gap for a line. A parallel C smaller than the capacitance of the
  element's own grid edge(s) (dielectric included) is refused: openEMS would
  skip it with one warning line and keep the edge's own.
* **Per-load current and power read-out (`result.load_power`)**, in the shape
  shared with the NEC-2 load read-out, on the run's result object (the manual
  gives the Python console line) and in **Results ▸ Loads** (see *the current,
  voltage and power of every lumped load* below), with its warnings in the
  run notes. Two
  probes on every load (built like openEMS's own lumped-port probes) give its
  voltage, current, power and share of the delivered power, per 1 W delivered,
  with the stress per element (peak volts across each series element, rms amps
  in each parallel branch). The **power is the element's**, from the measured
  voltage and the element as written (0.5 |V|²/R parallel, 0.5 |V/Z|² R
  series) — a lossless part reads exactly 0. (A first version took it from the
  probes' Re(V I*), and a lossless 100 nH coil "took" 11 % of the power at 600
  MHz with its check passing — a high-Q part's reactive volt-amperes turn a
  few thousandths of a degree of probe phase into real power; found and fixed
  in review.) Never an unchecked number: at each frequency the element's
  measured V/I must match the element as written (within 5 %), the feed must
  have taken power, and the loads together no more than all of it — a
  frequency that fails carries NaN, and the run's warnings say so. Measured:
  the share equals exact network theory within 0.005 (worst 0.0031) on every
  line and box load of the network-theory anchor, at −80 dB; at the default
  −40 dB within 0.012-0.017 for a parallel RLC (those runs stopped between
  −42.6 and −57.7 dB — openEMS tests the criterion every ~4 s of wall clock),
  with NaN at the band's bottom edge (300-380 MHz), where a truncated signal
  shows first — a deeper `EndCriteriaDB` (−60 or −80 dB) clears it, as it does
  at a sharp resonance of a high-Q load. ⚠ A high-impedance part spread over
  SEVERAL grid cells along its gap is not lumped any more (its interior grid
  nodes couple to whatever is near — measured, a 3 kΩ + 30 nH box over three
  cells on a microstrip read 9-27 % off as typed across the build's runs): the
  read-out shows NaN there, and the run notes say a gap one cell long keeps
  the part lumped. With more than one port, the budget's remainder names the
  other ports' terminations, not just radiation.
* **Every openEMS run now stops at its first NaN energy** — loaded or not.
  Until now the runner read "-nan (- 0.00dB)" as a 0 dB decay, let the run
  burn every remaining timestep (390 s for one 200,000-step probe) and then
  blamed a port "never in the simulation". The error now says the simulation
  went unstable, names any load in the model, and (for a model without one)
  where else to look.
* **openEMS warnings about a load stop the run** before its first timestep
  ("capacity is too small for its size! skipping", a snapping failure, a zero
  value, an unused load primitive), naming the load: the element in the run
  would not be the one typed.
* **Refused, each with what to do:** Fixed R + jX (with the Series R-L-C that
  equals it at band centre: L = X/(2π f0) or C = −1/(2π f0 X)); an all-zero
  or negative load; Reactance set on an R-L-C load; a line not along X, Y or
  Z; a curved edge; a vertex; a FACE of a solid; a box with no Axis; a line
  whose Axis says otherwise; a load on a NEC-2 **wire** edge (with the advice
  to split an analysis that holds both a NEC-2 and an openEMS solver); a load
  on an edge of the conductor itself; a line drawn ON or reaching INTO metal
  — drawn metal and the strips the MSL ports make (measured: the metal beside
  it shorts it, |ΔΓ| 0.0017 from a shorted gap, and openEMS says nothing); a
  line across a conductor cut only PART-way, with metal left within half a
  grid cell beside it; a load inside an MSL port's box (the port makes its
  own strip there); a box that touches no conductor, or does not cover the
  whole cross-section of the conductor it sits on (metal crossing the same
  plane elsewhere — a twin line's other wire — is not a reason); two loads
  drawn over each other; a load on a port; a parallel C below its own grid
  edge(s)' capacitance; a series load beyond t = 0.25; and **any load on
  openEMS older than v0.37.0-rc1** (the deck reads `openEMS.__version__`;
  older builds have no series element and ignore an inductor without a word,
  and source builds before May 2026 carry element bugs fixed then; a Python
  package that reports no version, '0.0.0', is refused too, naming its
  missing metadata). A load end touching no metal is a WARNING, as for a
  port.
* **openEMS refuses a TransmissionLine object.** It used to walk past one in
  silence (nothing in the openEMS writer reads that type), so an LPDA lost its
  whole feeder and reported the elements as fed — reproduced on the tree
  before this change.
* **The Lumped Load command** puts a gap line — which no material covers —
  into the analysis whose conductors its ends touch (the strips MSL ports
  make count); until now it fell back to the document's FIRST analysis, so
  in a document with a NEC-2 and an openEMS analysis the load could land in
  the NEC-2 one (refused there) while the openEMS one ran without it, saying
  nothing. A box goes to the analysis whose conductor it covers (probed
  whole: probed at its corners, a box over an uncut strip was refused as
  touching no analysis — found and fixed while this was being built). A line
  or box touching no analysis's conductors in a several-analysis document is
  refused with the advice to select the analysis (and to split a two-solver
  one). Run Solver's openEMS preflight now refuses only what openEMS cannot
  model, before its dialogs.
* A box load's sides are fitted onto the grid lines INSIDE it — the lines the
  conductor's own metal covers — instead of adding lines at the conductor's
  edges: on a microstrip those sat a hair from the thirds-rule lines and
  measured a 0.0105 mm cell, a 0.047 ps time step and 200,000 steps still
  ringing at −20 dB.
* What the deck prints about a load is ASCII (a label such as "Choke 2kΩ"
  would otherwise crash it on a Windows console's code page); the results
  pane keeps the full label.
* Palace still refuses a load; the message now says why (Palace's own lumped
  element would be a parallel R-L-C on a mesh face, which EMStudio does not
  build yet).

### What can change for an existing document (openEMS loads)

* No released document holds a load (the LumpedLoad object is new in this
  release), and without a load the openEMS deck is byte for byte what
  v1.14.0 wrote — measured on seven decks (two dipoles and the shipped patch,
  notch filter, horn, IFA and PIFA templates), hashed with the pre-change
  tree and after; two of them are frozen in the new gate. **Two changes do
  reach released documents:**
  * **Any openEMS run whose field energy goes NaN (or infinite) now stops at
    its first progress line** with a NaN message, where it used to run to
    MaxTimesteps and fail as "port never in the simulation". Eight existing
    openEMS gates were re-run on the changed runner and pass — none trips
    it: `preflight_live_openems` (the runner's fault paths, fed fake decks),
    the shipped patch, notch-filter, IFA and PIFA templates' gates
    (`patch_openems`, `msl_notch_openems`, `ifa_openems`, `pifa_openems`),
    `patch_auto_openems`, `two_port_openems` and `waveguide_port_openems`
    (FreeCAD 0.21.2, 2026-10-25). The horn template's gate (about 20 minutes)
    was not re-run.
  * **An openEMS analysis holding a TransmissionLine object is now refused**;
    it used to solve without the line.
* The Lumped Load command now also accepts a whole line or box object (a face
  picked on a box becomes the box), and a gap line or box in a
  several-analysis document goes to (or asks for) the right analysis.

### Validation (openEMS loads)

* New SOLVER gate **`lumped_load_openems`** (FreeCAD + openEMS v0.37.0-rc1 +
  nec2c; 226 checks executed, 37 openEMS runs, about 15 minutes of
  openEMS on 8 threads (869-895 s); passed under FreeCAD 0.21.2 and 1.1.4;
  it prints its check count, and any test knob left set makes it PARTIAL —
  a non-zero exit — never PASSED), every run through the product's
  document → writer → deck → runner path; anchors at −80 dB (dipole) and
  −50 dB (microstrip) unless said:
  * **network theory, exact**: a lumped PORT in the load gap gives the two-port
    Z matrix, and ten loads (R, L and C alone; a lone 1 kΩ, where the gap's
    own capacitance decides the answer; series RLC; parallel LC and RLC;
    parallel 100 nH; and two guarded series loads, 1 kΩ + 20 nH at
    t = 0.414 and 300 Ω + 100 nH at t = 0.42) match Zin = Z11 − Z12 Z21 /
    (Z22 + ZL) within |ΔΓ| ≤ 0.0013 over 0.4-1.4 GHz (tolerance 0.005), ZL the typed
    circuit with the capacitance the GATE computes from openEMS's own grid.
    Each element of each load carries its own self-check — a 10 % slip must
    fail the anchor — except three this grid cannot resolve, which the gate
    says rather than claims: the 10 Ω of the series RLC (line and box) and
    the 20 nH of the 1 kΩ + 20 nH (0.0013); the guarded series path's
    inductor is anchored by the 300 Ω + 100 nH load instead (a 10 % L slip
    moves it 0.0168; the 20 nH alone: 0.18). ⚠ The Z matrix is taken from
    the ports' voltages and currents with each port's own cell capacitance on
    the termination side: the textbook S → Z conversion folds it into the
    network and was 0.016 off for a 20 nH coil on this grid;
  * **the read-out against the same theory**: the share of the delivered power
    each load takes equals |Z21|² Re(ZL) / (|Z22 + ZL|² Re(Zin)) within 0.005
    on all ten line loads and three box loads (worst 0.0031; 0 for every
    lossless load); at the product's default −40 dB (runs that stopped at
    −42.6 to −57.7 dB, each check saying where), the network-theory match
    within 0.0043 (tolerance 0.01) and the read-out within 0.017 (tolerance
    0.03);
  * **the same against a box port** for three box loads, and a box over an
    UNCUT strip equal to the box across a gap (Zin within 0.53 %);
  * **two openEMS code paths**: 50 Ω through the series extension and through
    the base operator agree within 1.2e-5 (tolerance 2e-3);
  * **nec2c**: the share of the delivered power the load takes at 900 MHz,
    from the element's own probes, against nec2c with the same gap
    capacitance on its LD card — 0.2895 against 0.2922 (50 Ω), 0.6272
    against 0.6228 (parallel RLC), tolerance 0.01 (was 0.02, which a 10 % R
    slip on the card met; the gate now proves that slip fails it). Left off
    the card, the rest of the gap (0.198 pF beside the RLC's own edge) put
    nec2c 0.030 from openEMS (0.5972 against 0.6272; the gate prints this
    comparison every run, 0.0055 for the 50 Ω);
  * **a microstrip cut by the load** (antenna-independent): a THRU run
    calibrates the line (Zc 46.2 Ω; Hammerstad & Jensen 47.7) and S21 =
    2Zc / (ZL + 2Zc) × S21_thru with ZL including the gap capacitance ON the
    substrate — within 0.023 for 50 Ω, 3 nH and 1 pF (tolerance 0.03;
    each case proves it can fail: the element removed misses by 0.66-0.94),
    a 10 % slip in the coil moves it 0.068; seen from port 1 the same
    fixture reflects 1 − T at the load plane (Γ = ZL / (ZL + 2Zc)), within
    0.0083 (tolerance 0.02) — the same relation read at the other port,
    not a second anchor. The 3 kΩ + 30 nH part is not checked in S21 (its
    |S21| is itself under 0.03, so an open gap passed the closed form); it
    stays for the dielectric re-run and for its read-out, which flags it;
  * **a load to ground through the substrate** — a line from the strip down
    to the ground plane (the shunt form), and the first load inside a
    dielectric volume:
    on a THRU over a drawn ground, S21 = 2 / (2 + Zc ΔY) × S21_thru and the
    port-1 reflection Γ = −Zc ΔY / (2 + Zc ΔY): 50 Ω within 0.0197 / 0.0123 (bounds
    0.025 / 0.02, between the residual and a 10 % R slip either way), 3 nH
    within 0.0357 / 0.0244 (bounds 0.05 / 0.04 — the element's own path through the
    substrate adds about 0.1-0.16 nH, so a 10 % slip DOWN fails and one UP is
    not resolved; said in the check); the lone coil's passed C equals its
    grid edges' natural capacitance inside the substrate (εr × vacuum);
  * **placement** (no FDTD run): a load from a conductor to ground on the
    shipped PIFA and patch templates and on solid plates is written with its
    own grid edge as its gap (the PIFA's was refused, the patch's reported
    the whole patch's 26.3 pF, before the review round); a capacitor across
    the gap of a loop drawn as ONE object is written with the bar's
    cross-section as its gap (was refused); a microstrip made by its MSL
    ports: a load between the port strips gets no false "touches no metal"
    warning, one on a strip is refused; a face of a solid box, a rectangle
    beside the strip and a part-way cut are refused; a whole line object is
    named "<Label>:Edge1";
  * **stability**: with the guard switched off by a test hook, a load at ratio
    0.06 is stopped by the runner at the first progress line (timestep ~2000
    of 60,000, under 5 s) naming the load; with it on, the same load runs
    finite at t = 0.414, NrTS 144,928 = ⌈60,000/t⌉ is the cap openEMS runs to,
    openEMS's printed step is t × the deck's copy, and the note's numbers
    (t, both steps, 60,000 → 144,928, 2.4 ×) are the run's. On a grid where
    the LOAD cell sets openEMS's step (a 2 × 2 mm bar with a 0.2 mm load gap —
    EMStudio's own meshes otherwise put 0.33-0.67 mm thirds-rule slivers
    beside every conductor end, and those set it), the law is tested from
    both sides: NaN at half of it, finite at 1.6×, and finite with the guard
    on at half of it (t = 0.577). The dielectric re-run is exercised on the
    microstrip;
  * the read-out's contract, arithmetic, and NaN-not-a-number behaviour on a
    real run; every refusal on its message and type; the version refusal
    (version patched to 0.0.36 by a test hook); the decks without a load
    byte-identical to v1.14.0's; every comparison treats a NaN as a failure
    (an all-NaN S11 used to read as a perfect network-theory match, a
    pass).
* New FAST gate **`openems_lumped_guard`** (59 checks, under a second, no
  solver): the deck block on its own — its time step against openEMS's printed
  one on three frozen grids and a linspace grid, snapping and each edge's
  capacitance against brute force and the closed forms, the guard's
  arithmetic and every call it makes to (fake) openEMS objects (on a ragged
  grid: the smaller cell beside each edge, the worst edge of a box, against
  brute force; on a substrate: the parallel-C floor and a lone coil's C count
  the dielectric), a line's whole-gap capacitance against brute force, the
  time-step note's numbers, an ASCII-only console, the version table, the
  runner's patterns on openEMS's own lines, the written-form rules, and the
  read-out on synthetic probe data (its contract shape, per-1 W scaling, the
  element's power — a lossless trap whose probes read ±3 % conductance shows
  exactly 0 — stress, and NaN for a 10 % V/I miss, a feed that took no power
  and loads taking more than all of it).
* `lumped_load_nec2`: its openEMS check now pins the refusal of a load on a
  NEC-2 WIRE edge (still 54 checks). `gui_smoke`: the Lumped Load check also
  proves a gap line goes to the analysis its ends touch, a box over an uncut
  conductor to the analysis whose conductor it covers, a face picked on a box
  makes the load on the whole box, a load between two MSL ports' strips goes
  to their analysis, a valid gap load passes the openEMS preflight to its
  dialogs, a line touching nothing in a several-analysis document is refused
  with the split advice, and the estimate names the load guard's cost and
  records a guarded run at its real work. `capability_counts` re-derives the
  two new gates' quoted check counts.
* **78 mutations, all caught by named checks** (every source restored and
  hash-checked): the build's 45 (27 by the FAST gate, 37 by the SOLVER gate,
  3 by gui_smoke — most by more than one) and the review round's 33 (23 by
  the SOLVER gate, 10 by the FAST gate, 4 by gui_smoke, 1 by the gate's own
  PARTIAL rule — some by more than one), one per check it added or tightened (the read-out's power
  from Re(V I*) again, the bypass test reaching the whole model, a plate's
  face taken as a gap, the MSL strips dropped, a face of a solid accepted, a
  box in air accepted, the
  guard's larger-cell and best-edge choices, the vacuum C on a substrate, the
  whole-gap capacitance doubled, the note's numbers, a series inductance
  10 % high that only the new 300 Ω + 100 nH case sees, a parallel R 10 %
  high that the shunt-to-ground fixture sees, the deck stopping 20 dB early
  (the default-setting checks), and the gate's own instruments: NaN
  ignored, PARTIAL printed as PASSED, the nec2c comparison's tolerance back
  at 0.02, the shunt prediction uncalibrated, the 3 kΩ + 30 nH microstrip
  case's S21 counted, the per-element slip ignoring R). Tables in
  `build-logs/openems-lumped-element-2026-10-20/build/mutations.md` and
  `build-logs/openems-lumped-element-2026-10-20/build/review_fixup/mutations_r3.md`.
* ⚠ **Measured on Linux only**, openEMS v0.37.0-rc1, nec2c 1.3.1. Not
  measured: Windows (including what the one-click install's openEMS Python
  package reports as its version — a package with no version metadata is
  refused) and macOS (the Mac's openEMS version is unknown — the version
  refusal is what protects it), a large or HF model, a load INSIDE a
  dielectric other than across a substrate from ground to a strip, and
  Palace (not built).

### Fixed — the unit-slip note judges each value of a lumped load, not the whole load (NEC-2)

> Found while drafting the base-loading tutorial. The note that catches a
> value FreeCAD has read in the wrong unit looked only at the load's WHOLE
> impedance at mid-band (under 1 mΩ). On the shipped 100 kHz mast, a coil
> loss of 2.85 Ω assigned in a script as `obj.Resistance = "2.85 Ω"` (or a
> plain 2.85) is 2.85e-06 Ω to FreeCAD; beside the real 0.9073 mH coil the
> load was 2.85e-06 + j570.1 Ω and nothing was said — the model silently lost
> its loss. Measured on FreeCAD 0.21.2 and 1.1.4 over eight slipped cases (R,
> L, C and X; series, parallel and fixed), the old rule noted two. It also
> told a correctly typed series L-C, resonant exactly at mid-band (0 + j0 Ω),
> to "check its units". The old rule never shipped in a release: lumped loads
> are new in this one.

* **Each value of a load is judged on its own impedance at mid-band** —
  |R|, |X|, ωL, 1/(ωC) — and every value that looks like a slip gets its own
  note, naming the load and the field (a script that assigns bare numbers
  slips them all, and gets one note per field). A number FreeCAD takes in its
  internal unit instead of the SI unit is off by exactly a million (the
  internal unit is 1e-6 Ω, 1e-6 H and 1e+6 F, so a slipped C goes up a
  millionfold and its reactance down by the same), so each threshold is an
  impedance, and a threshold T catches the slip of anything meant to be
  under T × 1,000,000. There are three:
  * **1 mΩ** for an R, a C or an X of either sign in series — every field
    of a Series R-L-C or Fixed R + jX load except an L, and a Parallel
    load's only branch. It catches anything meant under 1 kΩ. Deliberate
    values do go that low: a VLF mast's radiation and loss resistances are
    milliohms to ohms, and a DC block at HF is about 10 mΩ (1 µF at 14 MHz);
  * **0.1 Ω** for an inductance in series. A loading coil is where the slip
    is likeliest, and its reactance is often above 1 kΩ: a 15.75 mH VLF
    loading coil is 2.4 kΩ at 24 kHz, and slipped to 15.75 nH it is 2.4 mΩ,
    which 1 mΩ let through — on the 100 kHz mast run at 24 kHz, nec2c gave
    12.1 − j2816 Ω instead of 12.1 − j440 Ω, with no note (found in the
    first review round). 0.1 Ω catches any coil meant under 100 kΩ (1.6 H at
    10 kHz). A deliberate series L under 0.1 Ω is under about 1.1 nH at
    14 MHz. A Fixed load's X is NOT judged at 0.1 Ω, whatever its sign: it
    is an ohm field, where a bare number in the property editor is ohms, and
    a measured near-resistive termination such as 50.2 + j0.05 Ω is an
    ordinary Fixed load (found in the second review round — see below);
  * **1 Ω** for a branch of a Parallel R-L-C that sits beside another
    branch. A parallel branch matters by being large: a ferrite choke's or a
    trap's loss resistance is kilohms, and a choke's R given as 5000 with no
    unit is 0.005 Ω, which shunts the whole choke and which 1 mΩ would pass.
    It catches anything meant under 1 MΩ.
* **The note says what to do.** It gives the value, its own reactance at
  mid-band for an L or C, why it matters ("adds next to nothing in series";
  for a series capacitor, "a short, the same as none (C = 0)"; for a
  Parallel load's lone capacitor, "a short, so the load adds nothing"; for a
  parallel branch, "shunts the rest of the load"), the number FreeCAD was
  most likely given (to nine figures, as the LD card is written), how it got
  there, and the unit to type. For the mast's coil loss: *"its Resistance is
  only 2.85e-06 ohm … That is 2.85 of FreeCAD's internal unit (1e-06 ohm),
  what it makes of a script's obj.Resistance = 2.85 or = '2.85 Ω' (FreeCAD
  does not read the Omega symbol), or of 2.85 typed into the property editor
  while the field shows the internal unit, mm^2*kg/(s^3*A^2). Type the unit:
  '2.85 Ohm'."* The editor route quotes the unit string FreeCAD shows that
  field in under every unit system but Standard and MKS. A capacitance note
  also names `'47 μF'` written with the Greek letter mu, which FreeCAD drops
  before F in a script (47 internal units, 4.7e+07 F; the micro sign µ and
  'uF' are read). A kilohm value is offered both ways ("'5000 Ohm' (or
  '5 kOhm')"). It is still a note, never a refusal, and still contains "check
  its units".
* **The Resistance tooltip is corrected.** It said "a bare number is NOT
  ohms", which is false in the property editor's commonest case: under the
  default unit system a Resistance under 1 kΩ shows Ohm, empty or filled,
  and a bare number typed there is ohms. It now says the editor refuses the
  Ω symbol, a bare number takes the unit the field shows, and in a script it
  is not ohms. FreeCAD saves a property's tooltip in the document, so only
  NEW loads show the new text.
* **Measured while building it: the property editor is not a script.** In
  FreeCAD's property editor a bare number takes the unit the field is
  *showing*, and that depends on FreeCAD's unit system (Preferences ▸
  General ▸ Units):
  * With the default, **Standard** (measured in the real Property view on
    FreeCAD 0.21.2 on Linux and 1.1.3 on Windows, which behave alike), a
    Resistance under 1 kΩ shows Ohm, so a bare 2.85 is 2.85 Ω, which is
    right. An empty Inductance shows **nH**, so 0.9073 meant as millihenries
    becomes 0.9073 nH — the same millionfold slip, which the note catches.
    But 39 meant as microhenries becomes 39 nH, a thousandfold slip, which
    it does not (1.7 Ω at 7.1 MHz). An empty Capacitance shows **pF**, so a
    value meant in µF or nF lands too SMALL and its impedance too large; no
    small-value note can see that. MKS shows the same for an empty field.
  * With any other unit system (US customary, Imperial, Building, CNC,
    FEM…: 7 of 9 on 0.21.2, 8 of 10 on 1.1.4) the fields show FreeCAD's
    internal unit (read through FreeCAD's unit API on 0.21.2 and 1.1.4), and
    a bare number typed there is what a script makes of it (measured in the
    real Property view on 0.21.2 under US customary: 2.85 in a Resistance
    became 2.85e-06 Ω, 100 in a Capacitance 1e+08 F, 0.05 in a Reactance
    5e-08 Ω). For R, X and C that is the millionfold slip, and the note
    catches it. For L it is not: the internal unit is a microhenry (0.9073
    became 0.9073 µH), so a coil typed bare in µH is right, and one typed
    bare in mH is a thousandfold slip, noted only if it lands under 0.1 Ω.
  * "2.85 Ω" is **refused** and the field keeps its old value; so is
    "47 μF" with the Greek mu.
  The 1e-6 Ω reading of the symbol happens in scripts and the Python
  console. The manual, HELP and the lumped-load entry above now say so;
  until now they said the symbol was read as 1e-6 Ω everywhere.
* **Not caught, by design** (the placement note's impedance, printed on every
  run, shows each of them):
  * a millionfold slip of a value meant above the threshold's reach — an R,
    C or X of either sign meant above 1 kΩ in series (a 10 pF series
    capacitor assigned as `10e-12` is 10 µF: 2.2 mΩ at 7.1 MHz; a coil
    modelled as a Fixed X of +2400 Ω assigned as 2400 is 2.4 mΩ), an L meant
    above 100 kΩ, a parallel branch meant above 1 MΩ;
  * a capacitance typed in the property editor in nF or µF while the field
    shows pF (too large an impedance, not too small);
  * a thousandfold slip, unless it lands under a threshold: it is caught for
    a series L meant under 100 Ω and a parallel branch meant under 1 kΩ (a
    choke's 0.9073 mH typed as 0.9073 while the field shows µH, 0.57 Ω), and
    not otherwise — 0.9073 mH read as 0.9073 µH in series is 0.57 Ω at
    100 kHz. That is what a bare 0.9073 becomes in a script, in a field
    showing µH, and in ANY Inductance under a unit system other than
    Standard or MKS, where the field shows mm^2*kg/(s^2*A^2) (nec2c, the
    100 kHz mast: 6.87 − j569.5 Ω instead of 6.87 + j0.02 Ω, no note);
  * a refused Ω or Greek-μ entry (the field keeps its old value, often 0, an
    absent element).
* **False alarms.** A sound load can be told to check its units in four
  cases, where the note is wrong about the units and right about what the
  element does:
  * a deliberate series R, C or X under 1 mΩ beside a sound element — new
    with this rule, since the whole-load rule was silent while the load as a
    whole was large: a 10 µF DC block beside a resistor above about 16 MHz
    (0.53 mΩ at 30 MHz), a 1 µF one above about 160 MHz;
  * a series L under 0.1 Ω (under about 1.1 nH at 14 MHz);
  * a trap resonant far below the band (its C branch a fraction of an ohm);
  * a big capacitor with a resistor across it — a DC block with its static
    bleeder, 100 kΩ across 47 nF at 7.1 MHz, whose C branch is 0.48 Ω.

### What can change for an existing document (the per-field unit-slip note)

* **No deck changes by a byte** — it is a note. Every LD card in the eleven
  measured before/after cases is identical, and the gate's frozen decks are
  unchanged.
* The results pane and Report view can show different notes for a load: one
  note per slipped field, where there was one whole-load note ("Load 'X' is
  only N ohm at mid-band, which changes nothing — …", which no longer
  appears). Every load that got the old note still gets one, now naming the
  field, except a series L-C resonant at mid-band, which no longer gets one
  (of 380,818 random loads of all three types, every one the old rule noted
  the final rule notes too; the resonant L-C is a gate case of its own). New
  notes: a slipped value beside a sound one; a series R, C or X under 1 mΩ
  beside another element (including the DC-block false alarm above); a
  series L under 0.1 Ω; and a Parallel R-L-C with a branch under 1 Ω beside
  another. A script that looked for "check its units" still finds it.
* With one note per slipped field a run can carry more notes than before, and
  the results pane shows the first four: the rest sit behind its "… and N
  more" line (all of them are in its tooltip and in the Report view).
* The Resistance tooltip's new text appears on loads created from now on;
  existing loads keep the text they were saved with.

### Validation (the per-field unit-slip note)

* Gate **`lumped_load_nec2`** grows a part 9b: 11 check sites, 20 executed.
  It then had 40 checks, 74 executed (the entries below grow it further),
  the same count on FreeCAD 0.21.2 and 1.1.4, with 172 nec2c runs plus four product runs (one of them new in 9b).
  Part 9b works on a copy of the shipped 100 kHz mast, with values ASSIGNED
  the way a script assigns them, and checks:
  * FreeCAD's reading of "2.85 Ω", read back off the card: 2.85e-06;
  * that coil loss beside the real coil gets ONE note, naming the load and
    Resistance, with the 2.85 that was given, the property editor's
    internal-unit route and '2.85 Ohm';
  * the product run carries that note into `meta["notes"]`, straight after
    the placement note;
  * with two loads, the slipped one second, the one note names the slipped
    load;
  * typed right, there is no unit note: an R-L coil, a series L-C resonant AT
    mid-band, a parallel choke, a Fixed load and a measured 50.2 + j0.05 Ω
    termination;
  * a slipped C, a C given as '47 μF' with the Greek mu, L, X, Fixed R,
    parallel-branch R, L and C, and a lone parallel C each get one note
    naming the field, with the element's own reactance and the mid-band
    frequency computed in the gate, and without the wording that belongs to
    another case;
  * a load with TWO slipped fields (a series R and L; a Fixed R and X) gets
    two notes, in field order, quoting a 9-figure value (2.85432109) whole;
  * all three thresholds at 0.9× and 1.1× for every formula and role — |R|
    in series and on a Fixed load, 1/(ωC), X of each sign at 1 mΩ (and a
    positive X at 0.09 Ω quiet), ωL in series, an R, L and C branch, a lone
    branch's R, L and C (and a lone L and C at 0.5 Ω quiet), and a 24 kHz
    loading coil slipped to nH (30 cases);
  * the internal units the note quotes, read back from FreeCAD itself, and
    the unit string it says the editor shows each field in, read from
    FreeCAD's own display under every unit system but Standard and MKS;
  * the unit systems behind the property-editor advice: Standard and MKS
    show an empty Inductance in nH, Capacitance in pF and Resistance in Ohm,
    and every other one shows FreeCAD's internal unit. (What a bare number
    typed there becomes is not read by the gate; it was measured in the
    real Property view, above.)
* **51 mutations on the final code, all caught by named checks (none by a
  crash), and every new or tightened check failed by at least one.** They
  are the first round's 18 and the first review round's 20, re-run (among
  them the old whole-load rule put back, ωL judged as L, 2π dropped, the
  runner dropping the notes, the note naming the load's type, every load
  judged by the first load's values, the inductive threshold back at 1 mΩ);
  the seven the second round's gate reviewer wrote, which ALL passed the
  gate before that round (only a load's first slipped field reported, two
  ways; a lone parallel branch judged against 0.1 Ω, against 1 Ω for its L
  or C, or against 1e-12 Ω for its C; the branch wording used for an R
  branch only); and six new ones (the number back at six figures; the
  editor route dropped; the wrong unit string for C or L; the Greek-mu
  route dropped; the editor-unit check reading the wrong unit systems). The
  record is in `build-logs/lumped-unit-slip-per-field-2026-10-20/`.
* Measured end to end through the product runner (nec2c), on the 100 kHz
  mast at 100 kHz: the 50.2 + j0.05 Ω termination gives 54.221 − j570.01 Ω
  and, since the second round, no note; doing what the first round's note
  said (X = '50000 Ohm') gives 54.221 + j49,430 Ω. A series C assigned in a
  script as '47 μF' (Greek mu) beside the coil gives 6.871 + j0.017 Ω and a
  note naming that route; '47 µF' (micro sign) gives 6.871 − j0.017 Ω and no
  note. A 0.1 µF series C assigned as '0.1 pF' gives 6.87 − j15,915,000 Ω
  and no note, as documented. Swept at 24 kHz, the 15.75 mH coil slipped to
  nH or assigned in SI gives 12.106 − j2815.5 Ω against 12.106 − j440.44 Ω
  typed right, and a note naming Inductance.
* The property-editor behaviour above was measured in the real Property
  view, offscreen, one FreeCAD process per entry: with the default unit
  system on FreeCAD 0.21.2 (Linux) and 1.1.3 (the Windows VM); under US
  customary on 0.21.2 only. The unit systems' display was read through
  FreeCAD's unit API on 0.21.2 and 1.1.4. 1.1.4's editor itself was not
  measured, because its AppImage cannot run offscreen here.
* FAST tier as before this change (`capability_counts` holds CAPABILITIES'
  quoted count of this gate, updated with this entry); smoke under python3
  and freecadcmd 0.21.2 the same as before this change (run outside a git
  checkout, where its release-tool check cannot run).
* `wire_junction_nec2` and `nec2_connection_check` both build loads, and both
  pass unchanged; `gui_smoke` (0.21.2, offscreen) passes.
* **Two adversarial review rounds, three reviewers each** (engine, gate
  honesty, docs).
  * The first upheld and fixed: the VLF loading coil the 1 mΩ line missed
    (the 0.1 Ω threshold above); four gate gaps (a Fixed R never judged; the
    branch threshold pinned for R only; |X| pinned on one side only; the
    note's load label never checked) and the note's printed reactance and
    frequency never checked; the docs' overclaims (the editor advice holds
    only with the default unit system; the editor's capacitance slip goes
    the other way; the 39 µH-as-nH case; "every slip is a millionfold"; the
    blind spot above 1 kΩ; the branch threshold's false alarms); a wrong
    "(C = 0)" for a Parallel load's lone capacitor; an ambiguous
    "(or 'kOhm')"; and "typed Ω" wording in the gate.
  * The second upheld and fixed: a sound Fixed load with a small positive X
    told to type a millionfold-wrong value (X now judged at 1 mΩ); three
    gate gaps (no load with two slipped fields; the lone parallel branch
    not pinned above its line; the wording for a slipped L or C branch never
    checked); the Resistance tooltip, and the comment that kept it, false
    for the editor's commonest case; "a bare number under the other unit
    systems is the millionfold slip", false for an inductance; the
    other-unit-system editor claim presented as measured when it had only
    been read from the unit API (now measured, on 0.21.2 under US
    customary, and said so); the DC-block false alarm missing from the
    docs; "the mast retuned to 24 kHz" (15.75 mH does not tune it — about
    18.7 mH would); and nits (the Greek mu before F, the six-figure number,
    the R/X/C notes naming only a script, the product-run count,
    the results pane's four-note limit). Nothing was refuted in either round.

### Added — a lumped load on a transmission-line end (NEC-2): every LPDA element can carry one

> Until now a lumped load on an edge where a transmission line connects was
> refused at Run ("not supported yet"), because what NEC-2 does there had not
> been measured. Every element of an LPDA that EMStudio generates (the
> Element Designer's LPDA family, or the shipped `lpda_54_216MHz` example)
> is such an edge — the crossed feeder's lines connect at the element
> centres — so no LPDA element could carry a coil, a trap or a resistor.
> (Lumped loads first ship in this release, so no released document was
> refused.)

* **Allowed now, and measured.** NEC-2 puts the load in series with the
  element's WIRE. The line connects across the segment's gap and sees the
  wire's impedance plus the load; where two lines meet (a middle LPDA
  element) they are in parallel across the gap, and the load is in series
  with neither of them. Measured on nec2c 1.3.1 (Linux) and nec2++ 2.3.4
  (EMStudio's Windows engine, on the Windows VM) with the same decks: on two
  orthogonal dipoles joined by one line, against the textbook line formula,
  and on a generated LPDA against network theory. Every other rule a writer
  could follow — the load across the line, the load ignored, the load in
  series with the source — misses both engines by 24 tolerances or more.
* **On the fed element (source, line and load on one segment) the load is
  NOT in series with the source.** The source drives the line and the loaded
  wire in parallel. A 10 pF series capacitor there moves the LPDA's input
  impedance at 140 MHz by 2.6 Ω (56.715 − j2.237 → 58.261 − j0.162 Ω, nec2c),
  where in series with the source it would add −j114 Ω. AJ's call: solve it
  by NEC-2's own rule and say so. The run notes (the results pane and the
  Report view) now say that this load is NOT in series with the source, and
  what a part meant in series with the feed (a matching capacitor) needs
  instead: **delete the load first**, then either add the part's impedance to
  the input impedance of a run without it, or design the match on that run
  with the System Matching Designer (EMStudio Pro). Adding the impedance is
  exact while that is the only excited port (measured with nec2c: 0.0003 Ω
  off); with more ports excited the part also changes the other ports'
  currents through the coupling (65 and 134 Ω off on two coupled dipoles),
  and the note then calls either route an approximation instead of exact.
* **A part ACROSS a line is not a load.** The likeliest reason to put a
  resistor on an LPDA's rear element is a termination across the feeder, and
  as a load it solves, with no error, as something else: a 50 Ω load on the
  rear element of a 130–170 MHz LPDA gives an input impedance 16 to 73 Ω
  away from the same resistor across the line (140–160 MHz; measured on
  nec2c and nec2++, through EMStudio, with the line's Y2 set to 0.02 S). So
  **Analysis ▸ Lumped Load now warns as soon as a load is created on a
  line-end edge**, naming the line(s) and the property that does that job:
  the line's `Y1Real` / `Y1Imag` (at its first reference) or `Y2Real` /
  `Y2Imag` (at its second), in siemens (100 Ω is 0.01 S). That admittance is
  one value at every swept frequency — exact for a resistor, right at only
  one frequency for a coil or a capacitor — and the warning, the run note
  and the TransmissionLine's own Y1/Y2 tooltips say so. The load is kept: a
  series part on an element is legitimate. On an edge that also carries the
  excited port the warning adds the fed-element advice: a line end on a fed
  edge connects on the feed segment (on a grounded monopole fed at its base
  too, since the fix below), so a load there is NOT in series with the
  source.
* **Where a line end lands is now worked out once**, by one helper the TL
  cards and the loads both use, so a load is said to share a segment with a
  line only when the TL card really names that segment.
* **The card order NEC-2 depends on is now held by the gate.** Measured on
  both engines: NEC-2 silently drops a group of LD cards that a TL card
  splits (LD 5 / TL / LD 0 loads only the LD 0 — a Conductor's loss is gone,
  exit 0), and a group of TL cards that an LD card splits (a Conductor LPDA
  with a load on its middle element: the input impedance at 150 MHz becomes
  16.4 − j377.6 Ω instead of 41.2 − j30.9 Ω). EMStudio writes one block of
  LD cards and then one block of TL cards, as it always has.
* Not changed:
  * There is no GUI command that creates a transmission line, so line-end
    loads reach the lines of a generated LPDA and lines made from the Python
    console. A command is a follow-up, with its own validation.

### What can change for an existing document (line-end loads)

* **No deck changes from this entry for an analysis without a load on a
  line end** (where a line end on an edge standing on the ground connects
  changed in the fix below). A
  generated LPDA with no load, the orthogonal-dipole pair with no load, and
  a load on an element whose line was removed write byte-identical decks
  before and after this change (measured). The frozen-deck checks pass
  unchanged: `lpda_nec2`, `array_nec2`, `wire_junction_nec2`,
  `nec2_connection_check`, and `lumped_load_nec2`'s own no-load decks. The
  FAST tier passes as before this change (`capability_counts` holds
  CAPABILITIES' quoted count of the gate, updated with this entry).
* **The placement note of a load that is not on a line end is word for word
  what it was.**
* A document with a load on a line-end edge (development builds only —
  loads are unreleased) was refused at Run; it now solves, with the notes
  above.
* **A transmission line on an edge no material covers is refused exactly
  where it was** — when the deck is written, naming the line — also in an
  analysis that holds a load (checked by the gate). Run Solver's check
  before a run still lets it through, so it is never offered the "rebuild
  a solid as a wire" repair, which cannot mend a line.
* TransmissionLine objects created from now on show the new Y1/Y2 tooltips;
  existing ones keep the old text (FreeCAD saves a tooltip with the
  document). **That includes the shipped example
  `examples/lpda_54_216MHz.FCStd`** until it is regenerated (release step:
  `QT_QPA_PLATFORM=offscreen freecad tools/gen_examples.py` under FreeCAD
  0.21.2, never the 1.1.4 AppImage). Nothing else about the lines changes.

### Validation (line-end loads)

* `lumped_load_nec2` (SOLVER) gains a section for line ends — 27 checks run
  and 32 engine runs — and loses its "refuses: a TL-end edge" check:
  * **an independent anchor, no matrix:** two orthogonal dipoles (they do
    not couple: measured 0 Ω) joined by a 300 Ω line 0.7 m long. The
    prediction is the two dipoles' own input impedances and the textbook
    lossless line from the TransmissionLine object's Z0 and LineLength —
    far end Z1 ∥ Zt(Z2 + Z_L), fed end (Z1 + Z_L) ∥ Zt(Z2) — for a series
    R-L, a series C and a fixed R + jX at 140/150/160 MHz. Worst
    error/tolerance 0.17 on nec2c and 0.20 on nec2++; every wrong rule
    misses by 45 tolerances or more on both. On the same pair, **the
    creation warning's own recipe for a 50 Ω termination across the line**
    (the one Y1/Y2 property it names, set to 0.02 S) is solved at each
    dipole and matches the textbook circuit with the resistor across the
    line there (worst 0.03 of the tolerance on nec2c, 0.16 on nec2++), while
    the same resistor at the other dipole misses by 1,650 tolerances or more
    on both; and a
    run with both dipoles excited must call the fed note's remedy an
    approximation, never exact;
  * **a generated LPDA** (7 elements, 6 crossed lines, 130–170 MHz) against
    network theory from 7 bare decks the gate writes itself, with the lines
    taken from the TransmissionLine objects, not from the TL cards: no
    load, 0.10 (nec2c) / 0.16 (nec2++) of the tolerance; a load on the
    middle element, the rear element (a coil; a 50 Ω resistor) and the fed
    element (10 pF; 25 − j40 Ω), at most 0.33 / 0.17; the wrong rules 24
    tolerances off or more. **A 50 Ω termination set as the rear line's own
    Y2 (0.02 S)** matches network theory through the line's Y and as a shunt
    across the rear element's port (0.08 of the tolerance on both engines),
    misses the same Y at the line's other element by 670 tolerances, and
    lies 16.1 / 16.0 / 73.4 Ω (nec2c) and 16.1 / 16.0 / 73.5 Ω (nec2++)
    from the 50 Ω load on that element;
  * each LD card on the element centre the gate locates itself, on a segment
    the TL cards name (on the fed element, the EX card's), the deck
    otherwise unchanged (an input impedance alone resolves one segment off
    by only 3–8 tolerances near an element centre); the run notes name
    EXACTLY the line(s) at the element and the Y1/Y2 of the right end of
    each, say "in parallel" only where two lines meet, carry the
    resistor-only caveat, and never say "in series with the line"; through
    Run, the fed element's input impedance follows NEC-2's rule and its note
    says NOT in series with the source, with the remedy word for word
    (delete the load first; exact only with one port excited); the
    far-field deck carries the same cards; the creation warning, with the
    same exact sets and, on the fed element, the fed-element advice; a line
    on an uncovered edge reaching Run Solver's
    check the same with a load as without;
  * the card order on a Conductor LPDA read back from the engine's own
    loading and NETWORK DATA tables, beside hand-reordered decks that prove
    the engine drops a split group;
  * a curved line end (the load and the line on one chord); line ends on
    edges standing on the ground are the fix below;
  * the gate's new NETWORK DATA reader on both engines' real output (two new
    fixture files; the nec2++ one made on the Windows VM and pinned like the
    others).

  The gate was then **77 check sites, 111 checks run and 205 engine runs,
  the same on both engines** (the load read-out below adds its section 12,
  and the line-end and curve-feed fixes below grow section 11c — the
  gate's final size is in their entries):
  green on nec2c 1.3.1 under FreeCAD 0.21.2 and 1.1.4, and on nec2++ 2.3.4
  under FreeCAD 1.1.3 on the Windows VM.
* `gui_smoke`: the Lumped Load check also puts a load on an LPDA's rear
  element and requires the warning to name exactly 'Feeder 2-1' and its Y2
  — no other line, no other end (no new check).
* **One adversarial review round, three reviewers.** It found the gate
  checking the notes' line names and Y ends as a superset, the fed remedy's
  corrected wording unpinned, and no gate solving a line with a non-zero Y1
  or Y2 (so a TL card writing Y1 and Y2 swapped passed): eight of a
  reviewer's mutants passed the gate as it stood, re-run before any fix.
  All are fixed and gated. **51 mutations on the final bytes, all caught by
  named checks** (none by a crash): the build's 28, the reviewer's 10 and
  13 new; each new check failed by at least one; the TL-card swap and the
  gate's own Y1/Y2 swap also re-run on nec2++ on the VM, caught there too.
  The 44 mutations of 10-18 were not re-run: their checks are unchanged
  except the retired one, whose mutation — the refusal removed — is now the
  product's behaviour.

### Fixed — NEC-2: a transmission line ending on a vertical that stands on the ground connects at its base, not halfway up

> A `TransmissionLine` connected at the CENTRE segment of each edge it
> names. On a dipole, or any LPDA element, that is where it belongs. On a
> vertical standing on the ground it is MID-HEIGHT: a phasing line between
> two verticals joined them halfway up — the driven one and the passive one
> alike — and solved, exit 0, with nothing said. Measured with nec2c on the
> commonest layout, one vertical driven at its base and the second fed only
> through the line (two 500 mm whips 400 mm apart over perfect ground, a
> 300 Ω line 0.3 m long): the input impedance at 150 MHz was 505.2 − j411.1 Ω
> with both ends at mid-height, against 40.1 + j16.3 Ω with both at the
> bases. AJ's rulings: move it — on ANY edge standing on the ground.

* **A line end on an edge carrying an EXCITED port connects on that port's
  feed segment**, the one its EX card names: the base of a monopole fed at
  its base, drawn either way up; the foot of a curve standing on the ground
  (fed there since the curve-feed fix below); the centre of an edge fed at
  its centre, where nothing moves.
* **A line end on any other edge that STANDS ON THE GROUND connects on its
  BASE segment** — with no port on it or an un-excited one: the passive
  vertical of a phased pair, driven only through the line, is fed at its
  base. "Stands on the ground" is NEC-2's own grounding test, the one the
  writer already uses to write a base a hair off the ground onto it: an end
  within 1/1000 of the wire's own segment length of the plane, the wire
  rising from it. So a base drawn slightly up that NEC-2 grounds anyway
  counts (a 40 m vertical drawn 2 mm up on 3.6 m segments), and one 5 mm up
  there does not (it is clear of NEC-2's tolerance: the centre). A curve
  standing on the ground connects at the chord at its drawn foot; a curve
  standing on the ground at BOTH ends (an arch with two feet) is refused at
  Run, naming the line and the edge — there is no one base — with the fix
  (redraw the arch with the foot the line belongs on as a short straight
  edge of its own, in place of that end of the curve, and end the line on
  it). A closed loop never counts as standing on the ground, whatever its
  seam: a line end on one connects as in v1.14.0.
* **So ticking a port's Excited box moves no line end on an edge standing
  on the ground**, straight or curved: the feed is that same base. The one
  exception is a base the ground snap HELD (a wire leaves it level; its run
  note says so), where NEC-2's tolerance and EMStudio's 1 mm feed rule
  disagree: a straight vertical's base drawn within 1 mm but outside
  NEC-2's tolerance floats in NEC-2, so a line end there takes the centre
  while an excited port is still fed at the base (measured: TL 1,1,2,6
  un-ticked, 1,1,2,1 ticked); one drawn over 1 mm up inside NEC-2's
  tolerance is the reverse. A curve's foot held there does exactly what
  the straight wire does (the curve-feed entry below).
* **The rule is per EDGE.** A vertical drawn as two edges, with the line on
  the upper one, connects at that upper edge's centre — it does not itself
  stand on the ground (measured, 100 mm + 400 mm: 300 mm up; 42.3 + j11.5 Ω
  at 150 MHz, against 40.0 + j16.2 Ω with the line on the foot edge). The
  run notes now say so where it applies — a line end at the centre of an
  edge stacked, through single joins, on one standing on the ground —
  naming the line, the edge, its height, and the edge to end it on.
* **Every other edge** — elevated wires, dipoles, LPDA elements, anything in
  free space — is unchanged: its centre.
* **A lumped load on a line-end edge shares the line end's segment.** On a
  fed edge that is the feed segment, so a base load on a base-fed vertical
  with a line is NOT in series with the source: the source drives the line
  and the loaded vertical in parallel (the rule already measured for an
  LPDA's fed element; the run notes and Analysis ▸ Lumped Load's warning
  say so). On a passive vertical it is the base: the line drives the
  vertical through the load, as through a base-loading coil, and the
  placement note says "on the BASE segment, on the ground, where
  transmission line … also connects" (two lines there: both named, "in
  parallel"). A load on an edge with no line keeps its rule (the feed
  segment of a fed edge, else the centre).
* **One rule for every deck that carries lines**: Run Solver's sweep, the
  pattern (far-field) deck, and the Element Designer's and the Pro Matching
  Designer's runs, which use the same writer.
* **Over finite ground** the rule is the same — NEC-2 grounds the end over a
  Sommerfeld ground (GN 2) and over the radial-screen ground (GN 0 with
  radials) as over a perfect one, and the line connects at the base
  segment. Measured with nec2c on the passive-vertical anchor below: within
  0.048 of the gate's tolerance over Sommerfeld average ground and 0.028
  with 8 radials, the old mid-height placement 33 and 96 tolerances off or
  more; with nec2++ on the Windows VM, the same with radials. ⚠ nec2++
  2.3.4 (the Windows engine) over Sommerfeld ground gives a deck a
  different input impedance at one frequency depending on which other
  frequencies are swept — measured here on these decks, one-wire and
  two-wire, with no line and with one (nec2c does not); not caused by this
  change: see Validation.
* Not changed: there is still no GUI command that creates a transmission
  line. The Antenna Isolation Matrix now refuses an analysis holding one
  (its own entry below).

### What can change for an existing document (line ends on edges standing on the ground)

Measured against the SHIPPED v1.14.0 writer (`git archive v1.14.0`) on the
record's documents, sweep and far-field decks (`compare_v114.py` in
`fix2-2026-10-26/`): 43 documents a v1.14.0 user could have, each holding a
transmission line (v1.14.0 has no lumped load).

* **A line that ends on an edge standing on the ground** moves its TL card
  end from the edge's centre segment to its base segment — 24 documents
  differ in the TL card and nothing else: base-fed whips with a line on
  the fed edge and passive ones with none, drawn either way up, with an
  un-excited port, over Sommerfeld ground and 8 radials, a 40 m phased
  pair, NEC-2's 2 mm band, a curve's foot when its port is not excited, a
  two-edge vertical (its fed whip's end). Measured with nec2c: the phased
  pair above **505.2 − j411.1 → 40.1 + j16.3 Ω** at 150 MHz (140 MHz:
  447.4 + j474.2 → 32.3 − j7.1 Ω; 160 MHz: 196.2 − j285.1 → 50.5 +
  j35.9 Ω; nec2++ 2.3.4 within 0.25 Ω of every figure — 505.1 − j411.1 →
  40.1 + j16.3 Ω at 150 MHz); a realistic 40 m phased pair (two 10.3 m
  verticals 10.55 m apart, a 75 Ω line 10.55 m long, the second with no
  port) 123.8 + j37.6 → 20.1 − j5.6 Ω at 7.1 MHz; a whip fed at its base
  with a line on its fed edge to a dipole 49.2 − j128.4 → 45.2 + j21.5 Ω.
* **2 more** also move their EX card — a curve standing on the ground with
  an excited port, fed at its foot since the curve-feed fix below — and 2
  more also have a base the ground snap writes on the plane (the
  connection-check entry below).
* **Refused now, solved before**: a line end on a curve standing on the
  ground at both ends — 2 documents here (no port on the arch, or an
  un-excited one), and 1 more with an excited port on it (the curve-feed
  fix). v1.14.0 put the line at the curve's middle.
* **12 are byte for byte the same**: every line end on an edge fed at its
  centre or clear of the ground — the LPDA template and the shipped
  `lpda_54_216MHz` example (sweep and far field), the Element Designer's
  crossed pair, two orthogonal dipoles in free space, arcs in free space
  and 500 mm up, a half circle, a bowl, a vertical loop 1 m up.
  24 + 2 + 2 + 3 + 12 = 43.
* With `LineLength` 0, NEC-2 takes the line's length as the straight
  distance between its connection points, so moving an end also changes
  that length.
* TransmissionLine objects created from now on carry the new References
  tooltip; existing ones keep "the line connects their center segments"
  (FreeCAD saves a tooltip with the document) — still true of every line
  whose ends are fed at their centre or stand clear of the ground.

### Validation (line ends on edges standing on the ground)

* `lumped_load_nec2` (SOLVER), section 11c, against **independent anchors
  with no matrix** (11a's approach): a 500 mm whip on perfect ground joined
  by the 300 Ω, 0.7 m line to a 900 mm horizontal dipole 2 m away and 1 m
  up, placed where the two do not couple (each reference self-check
  measures it). The predictions use the two elements' own Zin from
  one-element decks and the textbook line from the TransmissionLine
  object's Z0 and LineLength:
  * **the whip fed at its base** (the dipole un-driven): Zin = (Z_W + Z_L)
    ∥ Zt(Z_D), no load and a series R-L, a series C and a fixed R + jX on
    the base. Worst error 0.13 of the tolerance on nec2c, 0.15 on
    nec2++; the line left at mid-height 2,833 tolerances off or more, the
    line ignored 51, the base load in series with the source 141, the load
    ignored 1,818;
  * **the whip with NO port** (the passive vertical; the dipole driven):
    Zin = Z_D ∥ Zt(Z_W + Z_L), no load and the same three loads on the
    base. Worst error 0.054 of the tolerance on nec2c, 0.038 on nec2++;
    every wrong rule misses by 66 tolerances or more on nec2c — the line
    (and load) left at mid-height 99.5, the load at mid-height with the
    line at the base 66.8, the load ignored 147, the load across the line
    107, the line ignored 189.8 (nec2++ the same to within 0.1);
  * the cards, read off the decks: EX, TL and LD on the segment the gate
    locates on the ground, drawn either way up, over a Finite ground too,
    the far-field deck the same; the 500 mm pair with no port on its second
    whip and a load there (the line at both bases, the load on the second
    whip's base); both whips fed (both EX segments);
  * the run notes ("on the BASE segment, on the ground", never "FEED" or "in
    series with the source" there; with two lines sharing the base, both
    named, "in parallel") and the creation warning (on a fed edge the
    fed-element verdict; on a passive vertical, no fed sentence);
  * an **un-excited port** on a vertical standing on the ground changes
    nothing — the deck is byte for byte the deck with no port, in either
    order of the line's references, and ticking Excited leaves the TL card
    where it is — and neither does one on an elevated dipole over the
    ground, in free space, or on a vertical element 1.0–1.9 m up and a
    sloping one clear of the ground (each line's far end on its element's
    centre, located by the gate);
  * **NEC-2's grounding band**: a 40 m vertical's base drawn 2 mm up on
    3.64 m segments (NEC-2 grounds it within 3.6 mm; EMStudio's own rule is
    1 mm) — the line at the base with no port, an un-excited port and an
    excited one, and 0.5 mm up the same; 5 mm up (outside the band) the
    line at the vertical's centre;
  * **a curve standing on the ground**: the line and a load on the chord at
    its foot; with a port on the arc, un-ticked the deck with no port,
    ticked that deck plus one EX card on the foot; a bowl touching the
    ground only where it was cut into chords, the line at its centre chord;
    an arch with two feet refused by name, with no port and with an
    un-excited one, the model build passing it (the curve's FEED, a held
    foot and a closed loop: the curve-feed fix below);
  * **the per-edge note**: a vertical drawn as two edges with the line on
    the upper one — one note naming the line, the edge, its height (300 mm,
    read off the TL card's segment) and the edge to end the line on, in the
    deck report and in Run Solver's notes; the same stack drawn top-down,
    the same note; three edges, the line on the top one; no note with the
    line on the foot edge, in free space, lifted clear of the ground, on a
    level top edge, at a branch (a level wire at the joint), or on a
    vertical standing on an arch's top — three ends NEC-2 joins within its
    tolerance, not at one deck point (fix 3: the walk groups ends as NEC-2
    joins them, the ground snap's own grouping);
  * a line end on an edge fed at its CENTRE where it was: the reader
    fixture's LPDA deck, written now, byte for byte.
  The gate is now **110 check sites, 146 checks run and 237 engine runs,
  the same on both engines** (with the curve-feed fix's checks): green on
  nec2c 1.3.1 under FreeCAD 0.21.2, and on nec2++ 2.3.4 under FreeCAD 1.1.3
  on the Windows VM.
* **Outside the gate, the same anchors through the product's decks** (the
  record's `analyse.py`, the same decks on both engines): over Sommerfeld
  average ground (GN 2) and with 8 radials (GN 0) the passive anchor holds
  within 0.048 and 0.028 of the tolerance on nec2c, the writer before
  missing by 33 and 96 or more. On nec2++ (the VM, the same decks) 8
  radials hold within 0.027 of the tolerance; over Sommerfeld ground the
  anchor holds within 0.064 when each frequency is solved on its own, but
  in the three-point sweep nec2++ misses it at 150 MHz by 4.7 to 8.4
  tolerances — because nec2++ itself moves that deck's Zin by 6.6 to 11.8
  tolerances, and the one-element reference decks' by up to 72, between
  the two FR layouts (nec2c: 0.00). An engine caveat for nec2++ over
  Sommerfeld ground (the engine review found it first), not the line rule.
* **Mutations.** The fix-up's: 23 on its final code, 22 caught by named
  checks, none by a crash — 15 in the product and 8 in the gate's own
  reference; the 23rd, the "rising" test dropped, is equivalent at the
  deck (a wire rising from the ground at under 1/1000 of its length lies
  inside NEC-2's grounding tolerance along its first segment, and the
  connection check refuses it before any line end is placed; measured).
  The second review round found seven mutants that passed (the height
  test of "standing on the ground" dropped; NEC-2's tolerance taken from
  the whole wire, or fixed at 10 mm; the base note naming only the first
  of two lines; and three in the isolation and openEMS gates); the checks
  above were added and all seven now fail
  named checks, with fix 2's own (the curve feed's, in its entry; the
  per-edge note dropped, given for any line end over the ground, or naming
  the wrong edge; the gate's clear-of-the-ground element drawn on the
  ground; its 5 mm row built at 2 mm): 27 mutations for fix 2, every one
  caught by a named check on the final bytes, none by a crash, each new or
  changed check failed by at least one (record `fix2-2026-10-26/
  mutations/`). The third review round found ten more that passed — the
  per-edge note's walk through a branch, or starting at the first drawn
  end; the isolation refusal narrowed to lines with a ported end; the
  NEC-2 note handed its sweep reversed (its frequency was never read);
  the isolation gate's new check skipped, its count unpinned; and five in
  the curve feed (its entry) — and all ten now fail named checks, with
  fix 3's own (a closed loop counted again, a held foot fed by the wrong
  rule, the arch judged by one rule, the note's walk by deck point, the
  arch refusal before the duplicate one, the gate's loop check skipped):
  22 mutations for fix 3, every one caught by a named check on the final
  bytes, none by a crash, each new or changed check failed by at least
  one (record `fix3-2026-10-26/mutations/`).
* Unchanged and green: `lpda_nec2`, `array_nec2`, `wire_junction_nec2`,
  `nec2_connection_check`, `curved_wire_nec2`, `yagi_nec2`,
  `antenna_from_selection`, `dipole_nec2`, `monopole_nec2`,
  `system_match_nec2`, `wire_from_solid`, `array_taper_nec2`, `rfdf_nec2`,
  `load_power_parse`, `cosite`, `gui_smoke` and the FAST tier.

### Fixed — the Antenna Isolation Matrix refuses an analysis holding a transmission line, instead of solving without it

> The isolation matrix drives each antenna in turn with decks of wires and
> feeds only — no TL card — and nothing in it read a `TransmissionLine`
> object, so a line between the antennas was simply left out, and the
> coupling came back as if it were complete: the same matrix, to the last
> digit, as with the line deleted. Measured with nec2c on two CROSSED
> dipoles with a port each — orthogonal, so they do not couple on their
> own, and every bit of their coupling would have been the line's — joined
> by a 300 Ω line: Z12 = −2.0 × 10⁻¹⁸ − j1.0 × 10⁻¹⁷ Ω, isolation 393.7 dB
> one way and 400.4 dB the other, with and without the line. A line joining
> two antennas couples them directly; this model cannot say by how much.
> (Found while checking which decks carry lines, in the line-end work
> above.) AJ's ruling: refuse it, in words.

* **Refused, in words naming every line**: "this analysis holds
  transmission line(s) 'Pair line': … The isolation matrix's drive decks
  carry no TL card, so it would solve the antennas WITHOUT the line and
  report their coupling as complete — the same matrix, to the last digit,
  as with the line deleted …" — with the way on: Run Solver's NEC-2 sweep
  models the line; for the coupling between antennas meant without it, run
  the matrix on a copy of the analysis with the line removed. ANY line
  counts — between two antennas with a port, or to an element with none
  (an LPDA's feeder, a phasing line to a passive vertical): an antenna fed
  through a line cannot be one of its antennas yet.
* **Before anything runs**: **System ▸ Antenna Isolation Matrix** and the
  co-site calculator's **From NEC2 matrix…** button refuse before asking to
  confirm the solves; a scripted `isolation.isolation_matrix` refuses before
  any drive deck is written. One helper words all three, the way the Pro
  Array Designer and openEMS already refuse a line. The command's tooltip
  says so.
* The Pro Array Designer, which shares this model, refused lines already
  and still does, in its own words, first.

### What can change for an existing document (the isolation matrix and lines)

* **An analysis whose antennas include a TransmissionLine** — v1.14.0
  solved it without the line; it is now refused. Nothing to undo: every
  such matrix described the antennas without their line.
* **Every other analysis**: unchanged — the same drive decks and the same
  matrix (the gate's reference pair, with the line deleted again, gives the
  same Z to 10⁻⁹ Ω).

### Validation (the isolation matrix and lines)

* `isolation_nec2` (SOLVER), on the gate's own pair of parallel half-wave
  dipoles (which DO couple: Z21 about −15 − j28 Ω) with a 300 Ω line added
  between them: `isolation_matrix` raises `IsolationModelError` in exactly
  the shared helper's words, naming the line, with nothing written to its
  work folder; the builder the Pro array drive shares raises the same words;
  with the line deleted again the matrix is the pair's own (max |ΔZ| 0 Ω,
  under 10⁻⁹); a line from one of the pair to a third dipole with NO port
  is refused the same way, naming it; and so is a line between two dipoles
  that BOTH have no port, the only line in the analysis. The gate counts
  its own checks against `EXPECTED_EXECUTED`, so a check that is never
  reached fails it. 8 → 14 checks. Green on nec2c 1.3.1 under FreeCAD
  0.21.2, and on nec2++ 2.3.4 under FreeCAD 1.1.3 on the Windows VM.
* `gui_smoke` (no new check; Linux, FreeCAD 0.21.2 offscreen only): the
  co-site dialog's check presses **From NEC2 matrix…** on a two-whip
  document with a line between them — one warning, starting "Isolation
  matrix: this analysis holds transmission line(s) 'Iso line'", no confirm
  box, no solve, the matrix already adopted kept — and runs the **Antenna
  Isolation Matrix** command on it: one warning, no confirm box, no solve;
  each judged on its own share of the recorded confirm boxes.
* **Mutations, all caught by named checks**, none by a crash: the
  fix-up's 7 (the builder's refusal removed; the helper never refusing;
  the refusal naming no line; the refusal made only after the drive runs;
  the dialog's and the command's early refusals removed, both through
  gui_smoke; the gate's control compared against a wrong matrix), then the
  second review round's: the refusal narrowed to lines between two ported
  antennas (it had passed every check), and the command asking to confirm
  before refusing (it had failed under the button's message) — both caught
  (`isolation_nec2` and gui_smoke); then the third round's two: the
  refusal narrowed to lines with at least one ported end, and the gate's
  port-less-line check never run (it had still printed PASSED) — both
  caught (`isolation_nec2`: the port-less pair's line, and the gate's own
  count).

### Fixed — NEC-2: a curve standing on the ground (a bent or helical whip) is fed at its foot, not in mid-air

> EMStudio fed a curved edge on the chord nearest its middle. In free space
> that is the centre feed it should be; on a curve STANDING on the ground —
> a bent whip, a helical whip drawn from z = 0 — it is a gap in mid-air,
> not the base feed a straight monopole gets. Measured with nec2c on a
> quarter-arc whip (300 mm radius, 3 mm wire radius, perfect ground):
> 48.57 − j7.00 Ω at 150 MHz fed mid-curve, against 23.72 − j3.23 Ω fed at
> its foot. AJ's ruling: feed it at its foot.

* **A curve standing on the ground, with an excited port on it, is fed on
  the base segment of its FOOT chord** — the chord at the vertex it stands
  on — drawn either way up, over a perfect, a Sommerfeld or a radial
  ground. "Standing on the ground" is NEC-2's own test, the one the
  transmission-line rule uses: an end within 1/1000 of its own segment
  length of the plane, the curve rising from it, at a vertex you drew (a
  bowl touching the plane only where it was cut into chords does not
  stand on it). A foot drawn over 1 mm up but inside NEC-2's tolerance is
  written on the plane once it is fed, as a straight monopole's base is.
* **A line end on that edge sits on the feed**, as on every fed edge, so
  ticking Excited on a curve standing on the ground adds the EX card and
  moves no line end. A load on it with no line end goes to the feed
  segment, which is base loading, as on a straight monopole.
* **Where the ground snap HOLDS a curve's foot** (a wire leaving it level;
  its run note says so), the curve does exactly what a straight vertical
  standing there does (AJ's ruling: "Match the straight wire"). Drawn
  within 1 mm of the plane it is fed at its foot, by EMStudio's 1 mm feed
  rule, though NEC-2 leaves that foot floating; drawn over 1 mm up it
  keeps the mid-curve feed, as the straight wire is fed at its centre,
  though NEC-2 grounds it. A line end and a load on it follow the straight
  wire's rules too — so at such a foot, on a straight edge and a curve
  alike, the Excited box can still move a line end, and the note says
  where EMStudio feeds it.
* **A closed loop never counts as standing on the ground** (AJ's ruling:
  "As v1.14.0"). A circle or closed spline resting on the ground — its
  seam there or anywhere else — is fed and line-ended exactly as in
  v1.14.0, on the chord nearest its middle; nothing about it is refused.
  A loop drawn as SEVERAL open edges is open edges: each one meeting the
  ground at a vertex you drew stands on it there, and is fed at that foot.
* **A curve standing on the ground at BOTH ends (an arch) with the EXCITED
  port on it is refused**, naming the edge and the port: it has two feet
  and EMStudio will not guess which. To feed it at one foot, redraw the
  arch with that foot as a short straight edge of its own, in place of
  that end of the curve, and put the port on it; to feed it at its top,
  redraw it with a short straight edge in place of the top of the curve,
  and put the port on that. A foot either rule puts on the ground counts
  (one held within 1 mm too). Run Solver says so before the run and never
  offers the "rebuild a solid as a wire" repair for it; an arch also
  listed in a second material is refused for that first, naming both. A
  line end on such an arch is refused too (the line-end entry above); an
  arch with an un-excited port and no line builds.
* A curve that leaves the ground almost LEVEL still stands on it — "rising"
  is the same 1/1000 of the chord as for a straight wire — and is fed on
  its foot chord. NEC-2's thin-wire model is poor that close to the plane
  whichever chord is fed: a known limit of the engine, the same as for a
  straight wire.
* **Unchanged:** every curve not standing on the ground — in free space,
  lifted clear of the ground, a bowl — is fed on the chord nearest its
  middle as before; a curve with no excited port is untouched (a line end
  on one standing on the ground connects at its foot: the line-end entry
  above); every straight edge.

### What can change for an existing document (a curve standing on the ground)

Measured against the SHIPPED v1.14.0 writer (`git archive v1.14.0`), on the
record's documents (sweep and far-field decks, `compare_v114.py` in the
record):

* **A curve standing on the ground with an EXCITED port**: its EX card
  moves from the chord nearest its middle to the base segment of its foot
  chord — and a line end on that edge with it. Measured with nec2c at
  150 MHz, the curve's own port: the quarter-arc whip 48.57 − j7.00 →
  23.72 − j3.23 Ω (drawn top down: 38.87 − j5.07 → 23.72 − j3.23 Ω; its
  foot drawn 0.5 mm up, now written on the plane: 14.50 − j394.26 →
  23.84 − j2.79 Ω); a 400 mm helical whip (15 mm radius, 40 mm pitch)
  42.74 − j110.11 → 23.25 − j61.49 Ω; the arc over Sommerfeld average
  ground 51.05 − j201.97 → 43.35 − j158.74 Ω, over 8 radials 54.06 −
  j8.86 → 26.36 − j4.17 Ω; a 60° arc (400 mm radius) whose foot is drawn
  0.5 mm up and held by a level wire, now fed at that foot as a straight
  wire there is, 34.55 − j143.88 → 24.46 − j105.12 Ω; a loop drawn as two open semicircles meeting
  on the ground, one of them excited, 168.92 − j298.18 → 29.78 − j103.35 Ω.
* **An arch with an excited port**: refused now (it was fed mid-arch).
* **Nothing else.** The record's first 78 documents: v1.14.0 can write 72
  of them (6 hold a lumped load, new in v1.15.0). Against v1.14.0, this
  entry changes the EX card of 8 — every one a curve standing on the
  ground with an excited port: the quarter-arc whip drawn either way up,
  drawn 0.5 mm up, over perfect, Sommerfeld and radial ground, and with a
  line; and the helical whip alone and with a line — and refuses 2 that
  v1.14.0 solved: an excited arch, with and without a line. Every other
  change against v1.14.0 there is the line-end entry's. A closed loop
  resting on the ground at its seam — excited, with a line, with an
  un-excited port or none, over perfect or Sommerfeld ground — and one
  with its seam at the side are byte for byte v1.14.0's (a seam drawn a
  hair above the plane is written on it by the ground snap: the
  connection-check entry below), and so is a curve whose foot is held over
  1 mm up. Every shipped example and template with a NEC-2 solver
  (`lpda_54_216MHz`, `dipole_300MHz`, `monopole_vlf_100kHz`, `yagi_400MHz`,
  `cosite_pair_300MHz`; the dipole, monopole, Yagi, LPDA and co-site
  templates) is byte for byte v1.14.0's. **No shipped example or template
  changes.**

### Validation (a curve standing on the ground)

* **An independent anchor, no product matrix** (the record's
  `analyse_curve.py`, nec2c 1.3.1): the quarter-arc whip (3 mm wire radius)
  written BY HAND — 12 chords at 7.5°, worked out from the arc's own
  equation, 1 V on the first segment — is the product's deck card for card,
  and its Zin the product's at 140 / 150 / 160 MHz (19.291 − j31.321,
  23.722 − j3.2294, 29.163 + j24.695 Ω; the difference 0). Fed on the chord
  nearest its middle — the old rule, and v1.14.0's deck — it misses by
  1,699 to 2,317 of the gate's tolerances (38.807 − j63.901, 48.568 −
  j7.0026, 60.862 + j50.511 Ω). On nec2++ 2.3.4 (the Windows VM, the same
  decks) the hand deck and the product's agree too (23.723 − j3.2233 Ω at
  150 MHz, difference 0), and the mid-curve deck misses by the same 1,699
  to 2,317 tolerances. nec2c against nec2++ on every curve deck of this
  entry over perfect ground or radials: within 0.013 Ω on decks without a
  load; 0.2 Ω on the arc with a line and a load (a 463 Ω port at 160 MHz)
  and 0.24 Ω on a 40 m-radius arc at 2 MHz; relative ≤ 4.2e-4 throughout
  (nec2++'s 14.55 ppm offset); the held and free feet of the new rulings
  within 0.1 Ω (relative ≤ 2.9e-4), the closed loops and the two-arc loop
  — kilohm impedances near their anti-resonance — within relative 1.6e-3.
  Over Sommerfeld ground the two engines are 3.4–4.8 Ω apart (3.4–4.5 on
  the old deck, 4.1–4.8 on the new) — nec2++'s own Sommerfeld behaviour
  (the line-end entry), not this change; a loop resting on Sommerfeld
  ground at its seam far more (up to 83 %, near its anti-resonance), on a
  deck byte for byte v1.14.0's: the engines' difference, not this change.
* **Physically**: a whip of the same length (471 mm) bent through less and
  less, fed at its foot, converges on the straight base-fed monopole
  (36.07 + j0.41 Ω at 150 MHz): |ΔZ| 12.9, 6.0, 3.5, 1.56, 0.71, 0.19,
  0.049, 0.027 Ω at 90, 60, 45, 30, 20, 10, 5 and 2°. Fed mid-curve (the
  old rule) it does not: 13.3 to 63.3 Ω off at every bend.
* `lumped_load_nec2` (SOLVER), section 11c, on the gate's own quarter arc
  (2 mm wire radius): ticking Excited on the arc (which holds a line and a
  load) adds ONE EX card, on the foot, and leaves the rest of the deck —
  sweep and far field — the un-ticked one's; the arc alone, excited, is
  this file's hand deck (chords from the arc's equation, EX on the foot
  chord's first segment) card for card with the same Zin, and the
  mid-curve rule misses by 1,688 to 2,304 tolerances; drawn top-down it is
  fed on its LAST chord's last segment, on the ground; the same arc in free
  space and lifted 500 mm, and an arch lifted 500 mm, are fed mid-curve; a
  load on the excited arc with no line sits on the feed segment, and one
  on an arc with an un-excited port and no line at its middle; a stub
  ending inside the foot-fed segment gets the junction note's "carries the
  FEED"; an excited arch is refused at the build (`FeedModelError`),
  naming the edge and the port — listed in two materials, the duplicate
  refusal first; one foot held 0.5 mm up, refused too; with an un-excited
  port and a line, the line refused; a foot drawn 1.5 mm up inside NEC-2's
  1.96 mm (a 40 m-radius arc of 50 mm wire radius at 1.8–2.0 MHz) is
  written on the plane and fed there, the note saying so — and with no
  excited port, beside a fed mast, left where it was drawn, no note.
  **The held foot** (AJ, "Match the straight wire"): the quarter arc and
  a straight vertical from the SAME foot, a level wire there — 0.5 mm up
  (NEC-2 floats it): fed at the foot, a line or a load on the excited whip
  at the foot, on the un-excited whip at its middle; 1.5 mm up on 40 m
  chords (NEC-2 grounds it): fed at the middle, the un-excited whip's line
  at its foot — the curve and the straight wire alike in all 10 rows, their
  held notes the same words. **The closed loop** (AJ, "As v1.14.0"): a
  vertical circle resting on its seam, excited — fed on the chord nearest
  its middle (its top), the line on that segment; un-excited or with no
  port, that deck less its EX card; alone over the ground and in free
  space, the same EX card; the seam at the side, the same rule; nothing
  refused. The gate is now **110 check sites, 146 checks run and 237
  engine runs, the same on both engines**: green on nec2c 1.3.1 under
  FreeCAD 0.21.2, and on nec2++ 2.3.4 under FreeCAD 1.1.3 on the Windows
  VM.
* `nec2_connection_check`: its frozen fed helix drawn from z = 0 is the
  pre-feature deck byte for byte but for ONE line, its EX card, now on the
  foot chord — exactly that line, exactly so (`FEED_MOVED`); green on both
  engines. `gui_smoke`: Run Solver's preflight shows an excited arch's
  refusal in words and never offers the solid repair, each failure named
  for itself (Linux, FreeCAD 0.21.2 offscreen). `curved_wire_nec2`
  unchanged and green.
* **Mutations** (records `fix2-2026-10-26/mutations/` and
  `fix3-2026-10-26/mutations/`): the mid-curve feed restored; free-space
  curves moved to a foot; an arch fed at its first foot; the foot made fed
  with the centre mark left on the middle chord; the snap not told a
  curve's end chords may be fed; the snap's notes left saying a curve is
  fed where it is not; the refusal let into the solid repair; the gate's
  own hand deck fed mid-curve — then the third review round's survivors,
  each re-run on fix 3's final bytes: a curve drawn top-down left
  mid-curve, an arch refused at any height, the moved "fed" flag left on
  the middle chord, the snap's feed permission and the foot feed given to
  curves with no excited port — and fix 3's own: a closed loop counted as
  an arch again, its seam counted by the line rule alone, its seam taken
  as one foot; a held foot within 1 mm fed mid-curve (fix 2's rule), one
  over 1 mm fed at the foot, its note silent about the feed; the arch
  judged by NEC-2's test alone; the arch refusal before the duplicate one;
  the gate's loop check skipped — 22 mutations in fix 3 (with the
  line-end and isolation ones), every one caught by a named check on the
  final bytes, none by a crash, each new or changed check failed by at
  least one.

### Fixed — NEC-2: a whip drawn as a SOLID, or as a wire of several edges, is fed at its foot too (Run Solver's "Build the wire model and run", Antenna from Selection)

> NEC-2 cannot solve a solid, so Run Solver offers to build the wire model
> from it ("Build the wire model and run"), and Antenna from Selection does
> the same. That wire model is the conductor's centre line as a chain of
> short straight edges, and the port went on the MIDDLE edge — as it did
> on a wire of several edges you drew yourself and picked for Antenna from
> Selection. In free space that is the centre feed it should be; on a whip
> standing on the ground it is a gap in mid-air, while the same whip drawn
> as one curve is fed at its foot (the entry above). Measured with nec2c on
> a helical whip (radius 30 mm, pitch 80 mm, 6 turns, 2 mm wire, from
> z = 0, perfect ground) at 100 MHz: 43.02 + j189.92 Ω fed on its middle
> edge, 240 mm up, against 32.71 + j128.78 Ω fed at its foot. AJ's
> rulings: "Feed it at its foot"; for a rod or an inverted L too, "Yes, feed
> at the base"; for Antenna from Selection's port, "Accept it"; for a wire
> you drew yourself, "Same treatment".

* **Over a ground plane, a wire with exactly one end standing on the
  ground gets its port on that END edge**, fed at its base against the
  ground, and the message says where and why: "port 'EMPort' moved to
  Edge1 — the edge standing on the ground, so the wire is fed at its foot,
  as a curve standing on the ground is". Drawn either way up (the foot is
  the first edge or the last), over a perfect, a Sommerfeld or a radial
  ground.
* **A straight solid gets the same rule.** A rod or an inverted L drawn as
  a solid and standing on the ground was fed on its middle edge — a 600 mm
  rod half-way up, an inverted L at its bend. Each is now fed at its base,
  as the same conductor drawn as edges is.
* **Antenna from Selection** builds a new analysis in free space, so it
  still feeds the middle edge. When you then give its NEC-2 solver a
  ground plane, Run Solver (and the System Matching Designer's antenna
  sweep, and the Antenna Isolation Matrix) moves that port to the wire's
  foot before the run, and back to the middle edge in free space, and says
  so in the Report view, with why ("the port EMStudio placed follows this
  run's ground plane") — for a wire model built from a solid and for a
  wire of several edges you drew yourself (an inverted L drawn as two
  edges was fed at the centre of its level top). It moves only the port
  EMStudio placed, while it is still where EMStudio put it (recorded on the
  port as `EMStudioFeedEdge`); a port you moved stays where you put it
  (once a run has seen it moved; moved away and back to that same edge
  between two runs, it is still taken for EMStudio's), and the wire you
  drew is never edited. A port with a load or a transmission line you
  attached on its edge is left where it is, and the Report view says why:
  moving it would leave them behind.
* **"Standing on the ground" is the writer's own test of a curve's foot**,
  asked of the deck the run will write: the edge rises from the wire's
  end, either grounding rule (NEC-2's 1/1000 of a segment, EMStudio's
  1 mm) puts that end on the ground, and EMStudio's 1 mm feed rule feeds
  it there. So a foot drawn a hair up that the ground snap writes on the
  plane counts; a foot held 0.5 mm up by a level wire is fed there, as a
  straight vertical held there is; a foot NEC-2 alone grounds, held 2 mm
  up on long edges, is not (the writer would feed that edge at its
  centre), and the middle edge stays.
* **Unchanged — the middle edge and v1.14.0's words, byte for byte:** free
  space; a wire lifted clear of the ground, or whose foot both rules leave
  floating (1.5 mm up); both ends on the ground (an arch: its middle edge
  is its top); an end edge lying along the ground; a wire touching the
  ground only at an inner bend; a closed wire; edges that do not run end
  to end; one curve (a single edge), which the writer already feeds at its
  foot.

### What can change for an existing document (a solid, or a wire of several edges, standing on the ground)

Measured against the SHIPPED v1.14.0 (`git archive v1.14.0`) and this
release's build before the change, on the same documents (the record's
probes: 18 solids through Run Solver's repair, 2 through Antenna from
Selection, and 5 wires drawn as Draft wires of several edges through
Antenna from Selection and Run Solver's own pre-run check; sweep decks run
on nec2c 1.3.1, first frequency of each sweep):

* **A solid standing on the ground with one foot, repaired over a ground
  plane**: its EX card moves from the middle edge to the foot edge's base
  segment — nothing else in the deck — and the repair's message says "at
  its foot": the helical whip above 43.02 + j189.92 → 32.71 + j128.78 Ω
  (the same whip as one curve: 34.68 + j138.29 — the rest is
  discretization: the analytic helix as 77 straight chords fed at its foot
  reads 32.76 + j129.16, as 104 chords 34.54 + j137.14); drawn top-down
  43.04 + j190.01 → 32.71 + j128.80 Ω; over Sommerfeld average ground 29.07
  − j169.93 → 79.74 − j470.44 Ω; over 8 radials 210.13 + j82.65 → 125.26 +
  j122.95 Ω; its foot 0.5 mm up 13.81 − j217.46 (v1.14.0 floated that
  base) → 32.62 + j128.85 Ω; a 600 mm rod (4 mm radius) at 110 MHz 54.12 −
  j46.88 → 29.37 − j26.21 Ω (drawn as a line: 29.57 − j26.52); an inverted
  L (450 mm up, a 50 mm bend, 450 mm level, 3 mm wire) at 60 MHz 19.48 −
  j188.28 → 10.84 − j100.70 Ω (drawn as edges, port on its upright: 11.50 −
  j104.44).
* **A wire of several edges you drew, picked for Antenna from Selection,
  then given a ground plane and run**: its EX card moves from the middle
  edge to the foot edge's base segment, and the segment counts of those
  two edges change with it (a fed edge takes an odd count). The helical
  whip above drawn as a Draft wire of 96 edges at 100 MHz: 44.76 + j200.09
  → 34.12 + j135.34 Ω (as one curve: 34.68 + j138.29); drawn top-down 42.78
  + j192.82 → 34.12 + j135.34 Ω; an inverted L drawn as two edges (500 mm
  up, 500 mm level, 3 mm wire) at 60 MHz 33.64 − j414.37 (fed at the
  centre of its level top) → 11.42 − j99.20 Ω — the same deck as with the
  port you put on its upright yourself.
* **A one-edge stub standing on the ground** (a solid so short its wire
  model is one edge): the same deck (Edge1, fed at its base, as before) —
  only the message, which said "centre feed", now says "at its foot".
* **Nothing else.** Of the 18 repaired solids, 8 decks change (each the EX
  card alone; the 0.5 mm foot also carries the ground snap's earlier
  change), 1 more is reworded, and 9 are byte for byte v1.14.0's, words and
  all: the helix, the rod, the inverted L and the arch in free space, the
  helix drawn top-down in free space, the helix and the rod lifted 50 mm,
  the helix 1.5 mm up, and the arch on the ground. Antenna from
  Selection's own decks (free space) are v1.14.0's — from a solid and from
  a wire you drew (the whip and the L in free space: byte for byte); once
  its solver is given a ground plane, Run Solver re-places the port at the
  foot (from a solid: the helix 42.40 + j185.50 → 32.09 + j125.58 Ω at
  100 MHz, a point of its own sweep), and so do the System Matching
  Designer's antenna sweep and the Antenna Isolation Matrix — unless a load
  or a transmission line you attached sits on the port's edge, where the
  port stays and the deck keeps it there. One curve picked (a helix, a single
  edge) keeps its port on Edge1, which the writer feeds at its foot (the
  entry above). Every shipped example and template with a NEC-2 solver
  writes v1.14.0's sweep and far-field decks byte for byte (20 decks); none
  references a solid, and Run Solver's re-placement moves nothing in any.

### Validation (a solid, or a wire of several edges, standing on the ground)

* `antenna_from_selection` (SOLVER), new section: a solid helical whip
  repaired over a perfect ground — port on the end edge standing on the
  ground, the deck's EX on that edge's base segment ON the plane, the
  message's words exactly, the sweep the repair set still reported last,
  the choice recorded on the PORT and nothing on the wire model, and the
  same point on the ground as the same whip drawn as one curve (within
  0.1 mm); lifted 50 mm — the middle edge in v1.14.0's words; a one-edge
  stub — Edge1, fed at its base, now said to be at its foot. Through
  Antenna from Selection on a wire model from a solid: the middle edge in
  free space, recorded on its port; with a perfect ground Run Solver's
  re-placement moves it to Edge1 (EX on its base, the words), again moves
  nothing, returns it to the middle edge in free space, and never touches
  a port the user moved; drawn top-down — the last edge; over Sommerfeld
  ground; a straight rod of six edges; an arch, lifted, 1.5 mm up, an end
  edge lying along the ground and an inner-bend dip — the middle edge; a
  0.5 mm foot, free and held — the foot; a 40 m mast of 10 m edges with its
  foot 2 mm up — the foot, and held by a level wire the middle edge; an
  inverted V with one foot on the plane and the other held 2 mm up — two
  feet, the middle edge; and Run Solver's pre-run check itself moving the
  port to the foot before it builds the model. On wires the user drew: a
  whip of 32 edges — its port marked, moved to Edge1 with a ground plane
  (EX on its base, the words), back in free space, the user's wire never
  edited (no property added, no vertex moved), a port moved to another
  wire's edge of the same number left alone; an inverted L of two edges —
  built on its level top, moved to its upright by Run Solver's pre-run
  check, which then runs; a foot edge that is an ARC — fed on the arc's
  foot chord; one curve picked — left on Edge1, fed at its foot; a closed
  wire and edges not end to end — the middle edge; a port the user placed
  themselves — left alone. Review 4's fixes: a port the user moved, once a
  run has seen it, stays theirs when put back on the marked edge (its mark
  cleared); a load, then a transmission line, on the fed middle edge — over
  a ground plane the port stays, and the words name the part and why; two
  NEC-2 solvers and none named — the foot only when both have a ground
  plane; Run Solver's Report-view line word for word, with why; the System
  Matching Designer's antenna sweep (Pro; it stands down in the free tree,
  saying so) and the co-site dialog's From NEC2 matrix… button each move
  the port to the foot before their confirm box, said once. **106 checks
  run (was 59).** Green on FreeCAD 0.21.2 (Linux, nec2c) and FreeCAD 1.1.3
  (the Windows VM, nec2++).
* `gui_smoke` (offscreen, FreeCAD 0.21.2): the Antenna Isolation Matrix
  COMMAND moves the port EMStudio placed to the whip's foot before its
  confirm box (it reads FreeCAD's selection and main window, which
  `freecadcmd` lacks) — inside the existing isolation-matrix check, so
  still 51 checks.
* `wire_from_solid` (SOLVER): a rod and a helix standing on z = 0 have one
  end of their centre line ON the plane, at the end cap's centre — the foot
  the repair feeds. **28 checks (was 26).**
* nec2++ 2.3.4 (EMStudio's one-click build, the Windows VM), the same decks:
  every product deck of this entry runs there as
  on nec2c (51 decks in the final session, every one with a table; the
  record's 308-chord convergence deck, segments two wire radii long, is
  the one nec2++ stops on, exit 1): the helical whip fed at its foot 32.72
  + j128.79 Ω at 100 MHz (nec2c 32.71 + j128.78), the rod 29.37 − j26.21 Ω,
  the solid inverted L 10.84 − j100.69 Ω, the whip drawn as 96 edges 34.12 +
  j135.36 Ω (nec2c 34.12 + j135.34), the inverted L drawn as two edges
  11.42 − j99.20 Ω; over a perfect ground, radials and free space within
  0.07 Ω of nec2c (within 2.6 Ω through an anti-resonance of 2 to 5 kΩ, 5e-4
  of |Z|); over Sommerfeld ground 2.2 Ω apart on the old deck and 8.7 Ω (4 %
  of |Z|) on the new — nec2++'s own Sommerfeld behaviour (the line-end
  entry), not this change.
* **Mutations** (record `sw2/mutations/`): 31 run, 28 of the product — the
  foot always the first or the last edge; the ground ignored; fix 2's
  agreement rule restored; NEC-2's test alone; the wrong words; an arch fed
  at a foot; the inner-bend and the rising tests dropped; feet counted by
  the 1 mm rule only; Run Solver's re-placement moving a port the user
  moved, never moving back, moving every run, moving a port with no mark,
  or reading the mark by edge number alone; Antenna from Selection marking
  no port, or only a wire model's (a wire you drew never re-placed), or
  writing the mark onto your wire; a closed wire, or edges not end to end,
  judged as a chain; the repair keeping the middle edge; the feed chosen
  before the sweep is set; the sweep reported first; a one-edge model never
  judged; Run Solver's pre-run check without its call; the centre line
  stopping short of, or starting inside, an end cap — and 3 of the gate's
  own fixtures: all 31 caught by named checks, none by a crash, and each of
  the 42 new checks (40 in antenna_from_selection, 2 in wire_from_solid)
  failed by at least one. Review 4's fixes (record
  `fix4-final-2026-10-26/mutations/`), one mutant per new check: loads
  ignored, lines ignored, the mark never cleared, the Report-view line
  without why, and each of the three paths without its call (the Isolation
  Matrix command's caught in gui_smoke) — each caught by its named check;
  "a ground plane on ANY solver" (the reviewer's own mutant) changes
  nothing, because the trial build also refuses a foot for a solver
  without a ground plane — the default is guarded twice — so the mutant
  breaking both guards was run instead, and the two-solver check caught
  it.

### Added — the current, voltage and power of every lumped load (NEC-2): Results ▸ Loads

> A coil, a trap or a resistor is chosen by its current rating, its power
> rating and the voltage it must stand off, and EMStudio showed none of them:
> the run notes said where each load landed and its impedance, nothing about
> what it carries. NEC-2 had printed the answer all along — with no PT card it
> writes the current on every segment and a power budget at every swept
> frequency — and nothing read it. (Lumped loads first ship in this release.)

* **Results ▸ Loads** (NEC-2 and openEMS runs with a lumped load; every other
  result's tab list is unchanged):
  * a plot of each load's **share of the power delivered to the feed** (and
    all loads together) against frequency, with the red frequency cursor —
    click or drag on the plot, or use the tab's own slider, to pick a sweep
    point;
  * a table at that point: each load's impedance, **current (A rms)**,
    **voltage across it (V peak)**, power, share of the delivered power, its
    highest share over the sweep and where, and the **stress inside it** —
    the voltage across each element of a series R-L-C, the current in each
    branch of a parallel one (an element that is absent under NEC-2's
    "0 means absent" rule shows "—");
  * one budget line: delivered = loads + wire (conductor) loss + transmission-
    line network loss + the rest. The rest is **NEC-2's own RADIATED POWER**
    (not delivered minus the loads, which on a low-efficiency antenna is
    mostly rounding noise — see "What it is worth"), labelled **"radiated"**
    in free space and over perfect ground and **"radiated + absorbed by the
    ground"** over a finite ground (NEC-2 computes it as a remainder and
    cannot tell the two apart there). The wire term appears only when a wire
    has a finite conductivity, and says "below resolution" when it is under
    the 5-figure print noise;
  * a **Delivered power** box (1 W by default): powers scale with it,
    currents and voltages with its square root. It is remembered as a user
    preference, never saved in the document. **Export CSV…** writes every
    load at every frequency at that power.
* **An openEMS run with a load fills the same tab** from its own probes (see
  *lumped loads on openEMS* above), and writes the same note line and
  `loads.csv` (see *the "Loads at …" note line and `loads.csv`* below): the
  same table, plot, power box and
  Export CSV…, with openEMS's own caveat (each frequency checked against the
  element as written; a frequency that fails shows no number) and a budget
  whose remainder is the delivered power less the loads — no wire or line
  term, and none of the NEC-2 segmentation advice below. A `gui_smoke`
  check drives the tab with an openEMS read-out (a line and a box load).
* Every number is **per watt DELIVERED to the feed** — NEC-2's input power,
  every excited port together. Mismatch loss is excluded: with a matching
  network at the feed that is what the antenna gets. Currents are RMS (a
  part's current rating), voltages peak (breakdown); `loads.csv` carries both.
* **One note line** in the results pane and the Report view, at the same
  sweep point the pattern is taken at, in that choice's own words ("best
  match", or "band centre: S11 flat" on a flat sweep — a heavily loaded
  antenna's case). **`loads.csv`** beside `port_1.csv` in the run folder: one
  row per load per frequency, per 1 W delivered.
* **A run-time check, always on.** At every frequency the loads' total
  ½|I|² Re Z must equal NEC-2's own STRUCTURE LOSS within 5 × 10⁻⁴ (with
  Conductor wires: must not exceed it), and NEC-2's own budget must be
  physical — a frequency where its RADIATED POWER (or NETWORK LOSS) is below
  zero by more than 5 × 10⁻⁴ of the input power, i.e. where NEC-2 loses more
  than it is given, is refused too (measured: a coil on a one-segment wire
  between 21-segment wires showed "104 %" of the delivered power before this
  rule). A frequency that fails shows **no load numbers at all**, with an
  amber warning naming the frequency and the reason — never a partly wrong
  number. It is a SUM check: it cannot tell which load is wrong, a small load
  read one segment off moves it only ~2× past its limit, and a lossless load
  (R = 0) is not checked at all (0 W = 0 W). Where the read-out looks for
  each load is pinned by EMStudio's validation gates, on their test models —
  the run-time check itself cannot see a lossless load, or a small one read
  in the wrong place.
* **What it is worth.** The read-out reproduces NEC-2 to ~10⁻⁴ — but NEC-2's
  own answer depends on the **segments around each load**, and EMStudio
  segments each edge at the HIGHEST swept frequency with a one-segment floor.
  On the gate's 2.4 m whip with a 25 Ω + 300 µH coil at mid-height, at
  1.8 MHz, the default `SegmentsPerWavelength` (40) put the 90 mm coil
  between two 1155 mm segments, and the coil came out at **68 %** of the
  delivered power with its current 17 % low; with the segments either side
  about as long as the coil's own (89 / 90 / 96 mm), **98.8 %**. Doubling
  `SegmentsPerWavelength` to 80 changed nothing there — every edge was
  already one segment. At 7.1 MHz on the same whip (a 39 µH + 3 Ω coil,
  segments already matched) the coil's share still moved from 52.1 % to
  53.5 % from 26 to 255 segments, and to 53.9 % at 509 (about 3.5 % of
  itself; its current 4.17 → 4.24 A rms at 100 W). **Before choosing parts,
  raise `SegmentsPerWavelength` until the GW cards in `case.nec` give the
  wires either side of each load segments about as long as the load's own,
  and check the numbers settle.** A load is NEC-2's ideal element at one
  point — no self-resonance, no parasitics; type a real coil's loss as its R.
* **Worked example** (one run: the gate's 2.4 m whip over perfect ground with
  a 2 Ω + 20 µH base load, a 5 Ω + 39 µH coil at mid-height and a
  20 kΩ ∥ 30 µH ∥ 15 pF trap near the top, at its best-match 7.3 MHz, 100 W
  delivered): the trap carries 0.088 A rms of line current with 1976 V peak
  across it, but **1.02 A rms circulates in its coil and 0.96 A rms in its
  capacitor — 11.5 and 10.9 times the line current** — and it burns 97.6 W;
  the coil carries 0.38 A rms with 972 V peak across it. Whole-load numbers
  alone would under-rate that trap's capacitor by an order of magnitude.
* **Never fails a run.** A read-out that cannot be built (an output it cannot
  read) is a warning in the results and no Loads tab; the impedance, S11 and
  patterns are as solved. This matters beyond Run Solver: the Pro System
  Matching Designer's live sweep solves the document's own analysis, loads
  included.
* **nec2++** evaluates every load's L and C 14.55 ppm high (the ratio of
  necpp's two constants: its wavelength from c = 1/√(μ₀ε₀), its reactance
  from NEC-2's 299.8 × 10⁶; measured 14.6–14.8 ppm on the Windows build). The
  read-out uses that figure for **any** binary that calls itself nec2++ (AJ's
  call, 2026-10-25) —
  the constants are in necpp's source, so EMStudio's one-click Windows build,
  a macOS build compiled from necpp master and a distribution's package all
  carry them — and NEC-2's own for nec2c. Without it a correct high-Q trap
  was refused at 16 of 19 frequencies on nec2++. A nec2++ build patched to
  NEC-2's constants (none is known) would be read 14.55 ppm off: a lossy
  high-Q trap near resonance would be refused there, and a lossless trap's
  (R = 0) voltage and branch currents near resonance could be off by
  percent with nothing to refuse them.
* Not done: the PDF report has no loads table; forward power (from a
  mismatched source) is not offered, though `loads.csv` carries |S11| on a
  single-port run (NEC-2, and openEMS on a one-port analysis) so it can be
  derived; NEC-2 runs without loads get no power
  budget; the AI assistant does not read the loads; nothing warns when the
  segments either side of a load are much longer than its own (the case
  above — the check reproduces NEC-2 and cannot see it; a follow-up by AJ's
  call, 2026-10-25). On a screen about
  768 px tall a 3-load run's Loads tab is squeezed below its own floors
  (drag the splitter, or maximise the dialog). The tab's GUI was exercised
  on FreeCAD 0.21.2 (Qt 5) offscreen on Linux only — not on FreeCAD 1.1 (Qt 6)
  or on Windows; with an openEMS read-out, only through the `gui_smoke`
  check above.

### What can change for an existing document (load read-out)

* **Nothing for a document without a load**: the deck is byte for byte the
  same (the feature adds no card), no read-out is built, no note, no warning,
  no `loads.csv`, and the results dialog has exactly the tabs it had (frozen
  in `gui_smoke`).
* **A document with loads** (development builds only — loads are
  unreleased): the deck, Zin, S11, VSWR, Smith, the patterns and the Currents
  tab are unchanged. Added: one note line, the Loads tab, `loads.csv`, and — if
  the run-time check refuses a frequency — an amber warning. The pane shows
  the first four notes and counts the rest ("… and N more"), and the read-out
  line comes LAST (after each load's placement note, any Fixed R + jX caveat,
  junction or ground-snap note) — so with four loads, or fewer loads plus any
  of those notes, it is the read-out line that moves into "… and N more"; it
  stays in the tooltip, the Report view and Results ▸ Loads. The results
  dialog opens TALLER when it has a Loads tab (up to the screen's height),
  because a plot over a table over the run notes did not fit 820 × 600: in
  the first layout the plot came out 0 px tall. On a screen about 768 px
  tall a 3-load run's Loads tab is still squeezed below its floors (drag the
  splitter, or maximise). Every other result opens at 820 × 600 as before.
* **Nothing is saved in the .FCStd**: no new property; the Delivered power box
  is a user preference (`LoadsDeliveredPowerW`).
* `circuit_impedance` moved to `emstudio/objects/load_circuit.py`;
  `emstudio.objects.load` re-exports the same objects, so scripts using
  `load.circuit_impedance` are unaffected (its new `omega_scale` argument
  defaults to 1).

### Validation (load read-out)

* New FAST gate **`load_power_parse`** (python3 only — no FreeCAD, no solver;
  CI runs it; 124 checks executed, 51 in the source): REAL output of nec2c
  1.3.1 and of nec2++ 2.3.4 run on the Windows VM (21 files from 14 decks,
  plus the lumped-load gate's LPDA pair: 23 that must pass, and 2 — one deck
  on both engines — that must be refused; each pinned by SHA-256 and by its
  banner). On every passing file no frequency is refused (sum-check residual
  worst 6.2 × 10⁻⁵ on nec2c, 4.7 × 10⁻⁵ on nec2++); each load's current is
  NEC's row at the segment the gate locates from the deck's GW coordinates
  (the table's SEG column is the GLOBAL index — read as local, the whip's
  coil was lost); delivered power is the total over both ports of a two-port
  deck (the first port's row alone is 45.9 % short); per-watt numbers agree
  between a 1 V and a 10 V drive to 6 × 10⁻¹⁶; element stress against hand
  formulas, absent elements "—"; a Q-200 trap on a sweep from 13.9915 MHz in
  1 kHz steps is NOT refused on either engine, nor when its nec2++ output is
  read as an unmeasured nec2++ build — the gate shows that evaluating at
  NEC's printed labels (36 ppm off) would refuse 18 of 19, and nec2++ read
  without its offset 16 of 19; the budget's remainder equals NEC-2's own
  RADIATED POWER to 10⁻⁹ of ITSELF at all 239 fixture frequencies, including
  a VLF mast whose efficiency is 6–9 × 10⁻⁵, where delivered minus the loads
  would be 47 % (nec2c) and 70 % (nec2++) off it; NEC-2's own budget
  unphysical (RADIATED POWER −4.3 % of input, both engines) refused by name,
  a NETWORK LOSS edited below zero refused, a RADIATED POWER edited to
  −10⁻⁴ of input shown as "below resolution"; comment cards that say
  "Frequency: 7.1 MHz" and "CURRENTS AND LOCATION" echoed in the output
  header — 13 blocks, nothing refused, on both engines (an unanchored reader
  counts 14); Conductor wires (one-sided check, wire loss above and below
  the print resolution and at the 5 × 10⁻⁴ boundary from both sides; a
  lossless coil on copper wires "nothing to compare"); a load on a
  transmission-line end, PEC and Conductor; refused by name at that
  frequency only: a NaN row, a missing budget, a missing table, a currents
  header whose REAL and MAGN columns are swapped, a dropped row, a MAGN that
  disagrees, a sweep frequency 1 kHz off its block; refused at EVERY
  frequency (the alignment is by order): a truncated file and an FR card that
  does not match the output; the run-time guard fed a load one segment off,
  on PEC and on Conductor wires; `loads.csv` (every row counted, every column
  — the element-stress columns and |S11| too — at 100 W, |S11| empty on a
  two-port run); the note line, its figures pinned as literals. Every error
  the gate accumulates turns a NaN into a failure (a NaN used to vanish in
  `max()` and print "worst 0").
* `lumped_load_nec2` section 12, through the product on the machine's
  engine: at the feed, share = R_L / (Re Zin_bare + R_L) for three load types
  and a 2 kΩ terminator (worst 6.7 × 10⁻⁵ nec2c, 7.7 × 10⁻⁵ nec2++, limit
  10⁻³), the current the source's, and the terminator's flat S11 named "band
  centre"; off the feed, the coil current from two-port theory on two BARE
  decks, I = Y21 / (1 + Y22 Z_L), at five coils including two LOSSLESS ones
  (the loads the run-time check cannot see — counted as "nothing to
  compare", never "checked"), with a tolerance that scales with
  |Y22 Z_L| / |1 + Y22 Z_L| (up to 205 near the coil's resonance; worst error
  8.6 × 10⁻⁴, 2 % of its tolerance); two and three loads through Run, every
  current equal to NEC's row at the segment the gate locates, and
  `loads.csv`'s currents and powers equal to the run's own read-out; a
  copper whip's wire loss against the closed-form skin effect summed over
  every segment (worst 4.8 × 10⁻⁴ nec2c, 5.8 × 10⁻⁴ nec2++); the
  finite-ground label; the run-time guard refusing a trap read one segment
  off, with no number in the note; a read-out it cannot build is a warning,
  not an exception; and the Q-200 trap on the non-round sweep through Run,
  not refused. **Green on nec2c (FreeCAD 0.21.2 and 1.1.4, Linux) and on
  nec2++ (FreeCAD 1.1.3, the Windows VM): 127 checks executed, 213 engine
  runs on each.**
* `gui_smoke` +1 (FreeCAD 0.21.2, offscreen, the dialog opened as on a
  1920 × 1080 screen): every number cell and the element-stress cell parsed
  back and equal (to 3 significant figures) to the read-out through the
  test's OWN scale at 1 W and 100 W; the box remembered in the preference;
  the plot's curves 100 × each share; the budget line's remainder equal to
  NEC-2's RADIATED POWER read from `case.out` by the test, and the tab's
  wording for a finite ground, a wire term below resolution and "nothing to
  compare"; the plot and the table visible at the size the dialog opens at;
  a click on the plot moving the table and the cursor, and a drag moving the
  slider during the move; a refused frequency showing "—" in every number
  cell and no budget, and the reason, even when the object still carries
  numbers; the tab following the shared pattern selection one way over five
  patterns; its own slider with no pattern at all; and a load-free run's
  tabs unchanged, with no read-out, no read-out note or warning and no
  `loads.csv`.
* **Mutation testing.** The build: 49 mutations, all caught by named checks,
  none by a crash — 48 on Linux (41 in the product — the global-SEG key, the
  local count off by one, the ½ dropped, |Z| for Re Z, mid-band Z, the first
  table for every frequency, one port's power for the total, RMS and peak
  swapped, I scaled with P, the guard off or 100× wider, the ground label,
  the printed label for the FR card's frequency, nec2++'s offset ignored or
  applied to any nec2++, the absent-element rule, the parser's column /
  sequence / MAGN / NaN rules, the read-out made fatal, the note's words, and
  eight in the dialog — and 7 in the gates' own references) and 1 on the
  Windows VM (nec2++'s offset ignored: only nec2++ can show it through Run).
  **The review round** (three reviewers, one round) found 14 of the gate
  reviewer's own 17 mutants passing every gate — NaN values dropped by
  `max()`, the Conductor guard never shown refusing, `loads.csv` checked
  without its numbers, the budget line, the stress at 100 W and the plotted
  data never read by the GUI check, the product's own formatter used as the
  reference; the gates were tightened and those mutants, with one for every
  new check, were run again: **31 mutations, all caught by named checks, none by a crash** — the gate reviewer's 16 (11 product mutants and 5 in the dialog), 12 for the checks this round added (the remainder taken as a difference, the unphysical-budget refusal off or 10× wider or blind to NETWORK LOSS, nec2++'s offset for the measured build only, the parser's frequency line and currents banner unanchored, |S11| kept on two ports, the note's "every frequency the check passed" at none, "below resolution" never set or never shown, a drag that does not move the slider) 1 in the FAST gate's own reader, and 2 against the new `capability_counts` claim (the doc's number wrong; a check added without the doc). Record
  `build-logs/load-current-power-2026-10-20/build/mutations/` and
  `build-logs/load-current-power-2026-10-20/review-fixup/mutations/`.
* **What the review round changed in the product**, each measured first:
  the budget's remainder is NEC-2's own RADIATED POWER (a 15 m VLF mast's
  "radiated" was 9–47 % off it as delivered minus the loads, up and down
  with frequency); a frequency where NEC-2's own budget is unphysical is
  refused (a coil "at 104 %"); an analysis Label that names a frequency
  ("40m whip, Frequency: 7.1 MHz") no longer makes the read-out refuse every
  frequency of a correct run (it counted the echoed comment as a 14th
  block), nor a Label containing "CURRENTS AND LOCATION" drop it; nec2++'s
  offset applies to every nec2++, not only the measured build; `loads.csv`
  leaves |S11| empty on a multi-port run (it was port 1's, against the total
  delivered); a figure that rounds up a digit reads "100", not "100.0"; the
  Loads tab's caveat gives the segmentation advice above instead of
  "re-run at 2× SegmentsPerWavelength", which can change nothing.
* Cost: on a 600-segment, 201-frequency sweep (12.2 MB of output) the
  read-out takes 1.6 s against a 31.7 s nec2c solve, both measured in one
  run (`build-logs/load-current-power-2026-10-20/review-fixup/logs/timing.log`).

### Added — openEMS runs with lumped loads: the "Loads at …" note line and `loads.csv`, as NEC-2 runs have

> An openEMS run with a lumped load filled Results ▸ Loads and
> `result.load_power` from its own probes, but wrote neither of the two
> things a NEC-2 run writes from its read-out: the one "Loads at …" line
> under the results summary, and `loads.csv` in the run folder. AJ's ruling
> (2026-10-25): the same on both solvers.

* **One note line** under the results summary (and in the Report view): the
  same line, from the same code, as a NEC-2 run's — every load's share of
  the delivered power, its current (A rms) and its voltage (V peak) at the
  sweep point the pattern is taken at, named in the same words ("best
  match", or "band centre: S11 flat" on a flat S11 — one helper,
  `load_power.pattern_note`, makes that choice for both solvers), the
  highest share over the sweep, and how many frequencies the read-out's own
  check refused.
* **`loads.csv`** in the run folder: the NEC-2 file's columns and header,
  one row per load per frequency, per 1 W delivered — byte for byte what
  Results ▸ Loads ▸ **Export CSV…** writes at 1 W. On an analysis with ONE
  port, `s11_abs` carries the port's |S11| at each frequency, so forward
  power can be derived (delivered / (1 − |S11|²) from a source matched to
  the port's z0), as on a single-port NEC-2 run; with more ports, or where
  the port's sweep is not the read-out's own frequency list, it is empty
  and the header says "not available for this run".
* **A frequency the read-out's check refused carries no load reading**, as
  on NEC-2: its CSV row has every measured cell empty (the load's own
  impedance stays) and the reason under `refused`; when the note's own
  sweep point is refused, the line says "not shown" and why.
* **Writing them never fails a run.** A line or a file that cannot be made
  is a warning in the run's warnings (the amber channel); the S-parameters,
  the pattern and the Loads tab are as solved. So is a probe file the run
  left EMPTY (a run stopped before its probes were written): the read-out
  is missing, with a warning naming the file — until now that one failed
  the whole run, though its S-parameters were good.

### What can change for an existing document (openEMS read-out outputs)

* **An openEMS run with a lumped load** (development builds only — openEMS
  loads are unreleased; v1.14.0 has none) gains the note line and
  `loads.csv`. Nothing in the deck, the S-parameters, the far field or the
  Loads tab's table changes; the notes it already had come first, the new
  line last. On a one-port analysis the Loads tab's Export CSV… carries
  `s11_abs` too (the same file as `loads.csv`).
* **A run with no load**: nothing changes (no line, no file).
* **NEC-2 runs**: nothing changes — the note line's code moved into the
  shared helper unchanged (its words and sweep point, measured on the
  NEC-2 gates' own runs; the NEC-2 gate now checks the line's frequency
  as well as its words).

### Validation (openEMS read-out outputs)

* `lumped_load_openems` (SOLVER), section 4, seven new checks, no new run:
  * on the section's real run (a 50 Ω load in a strip dipole's gap,
    0.3–1.5 GHz, 121 points): ONE "Loads at …" line, at the sweep point of
    the deepest |S11| (the gate's own pick on a resonant sweep), "best
    match", the read-out's own share, A rms and V pk there (to the line's 3
    significant figures), the highest share over the sweep, and exactly
    the shared `note_line`'s words (measured: "Loads at 910 MHz (best
    match), per 1 W delivered to the feed: 'Load' 28.6 % (0.0757 A rms,
    5.35 V pk). Highest over the sweep: 'Load' … at 300 MHz. …", the
    highest share about 74 %: 73.6 to 74.0 % between runs, as openEMS's
    stop varies — 73.9 % in fix 2's final run);
  * that run's `loads.csv`, read with the csv module: the openEMS header,
    1 W delivered, the columns written out in the gate, 121 rows with the
    read-out's own current, voltage, power and share to 1e-8, nothing
    refused, `s11_abs` the port's |S11| at each row's frequency — and byte
    for byte the Export CSV… file;
  * `s11_abs`: the read-out's list equals the run's |S11| to 1e-12; on a
    fixture whose port sweep is scaled 1 % off the read-out's frequencies,
    and on a two-port analysis, it is empty and the header says "not
    available for this run";
  * the runner's read-out step itself (`runner._attach_loads`) on a fixture
    built from that run's probe files, one frequency's delivered power set
    to −1 W: that frequency, and only it, refused — its CSV row with no
    load reading and "accepted no power" under `refused`, the note counting
    it ("Not shown at 1 frequency") — and, refused at the note's own
    frequency, a line saying "not shown" and why, with no number;
  * a run folder where `loads.csv` cannot be written: one warning naming
    `loads.csv`, no exception, the read-out and its line kept;
  * a result whose `pattern_frequency()` raises (the note line cannot be
    made): one warning saying so, no exception, no line, `loads.csv` still
    written, every row;
  * an EMPTY probe file: one warning that the read-out could not be built,
    naming the file, no exception, no read-out, no line, no `loads.csv`.
* Sections 9 and 11 (the microstrips — matched lines, their S11 flat):
  every loaded run's ONE "Loads at …" line says "(band centre: S11 flat)"
  exactly when the run's own `pattern_frequency()` says its S11 is flat,
  and "(best match)" otherwise, at that frequency; at least one run in
  each section is flat.
  The gate is now **113 checks (235 executed)** (890 s, 881 s of it
  openEMS): green on openEMS v0.37.0-rc1 under FreeCAD 0.21.2 on Linux.
* **Mutations, all caught by named checks**, none by a crash (run on the
  sections they touch): the fix-up's 7 (the line not added, the file not
  written, the line taken at the first frequency, a file that cannot be
  written failing the run, a refused frequency written with numbers, the
  step never called, the gate's own CSV reader dropping a row), then the
  second review round's two that had passed — the word always "best
  match" (in the shared helper: caught by both microstrip sections and the
  NEC-2 gate; in the openEMS runner alone: caught by both sections) and a
  note line that cannot be made failing the run — and fix 2's own:
  `s11_abs` never filled, filled whatever the port sweep's frequencies,
  filled on two ports, and an empty probe file back to failing the run —
  every one caught;
  each new check failed by at least one.

### Added — a run note when a wire end is drawn onto another wire (NEC-2)

> Found by the lumped-load review: the choke recipe first written (and given on
> the FreeCAD forum) started a coax-shield wire "at the feed point". NEC-2 joins
> wires only where segment ENDS meet, and EMStudio puts the feed in the middle
> of a segment, so that shield was a free end — measured with nec2c at
> 146 MHz: its first segment shows I- = 0, it carried under 1e-10 A, and a
> choke on it changed Zin by nothing. Run down a mast it still picks up current
> by coupling, so the model looked plausible. The forum answer was corrected
> publicly; now EMStudio says so itself.

* **Every NEC2 solve through the runner** (Run Solver, and the Element and
  Matching Designers' verify runs) **checks every wire END** of the deck it
  writes. Where one lies on another wire — closer to its centre line than the
  two radii added, anywhere along it including its ends — without being
  joined, it adds a **note**, first in the results pane and in the Report
  view, naming both edges by their Label, the point in mm, and the fix: on a
  feed or lumped-load segment (a feed or load sits in the middle of a segment,
  where nothing can join it), give the feed or load its own short edge and
  join at one END of that edge; otherwise make the point a vertex, keeping
  both new edges in the wire's material. An end drawn on a thick conductor's
  SURFACE (a top hat from a mast's rim) is told how far it is off the centre
  line, which is where NEC-2's wire is. One note per pair of edges; deck wire
  and segment numbers last, to match the `.nec` file. Two booms drawn from one
  point on a mast's axis are noted too: they join each other and pass the mast
  by.
* **The rule is NEC-2's own, measured on nec2c 1.3.1:** an end is joined when
  another segment end lies within 1e-3 of the end's OWN segment length,
  measured as the taxicab distance (|dx| + |dy| + |dz|), at the six
  significant figures the GW card carries; an end that close to a ground plane
  is grounded. Nothing else joins wires.
* Not noted: two wires that CROSS with neither ending there (an insulated
  crossing is real); conductors that only TOUCH, such as a close-wound coil's
  turns (insulated wires do touch; only overlapping conductors are noted); an
  end drawn a hair PAST another wire's end — closer than the radius but
  further than NEC-2's tolerance, also a free end (snap the vertices
  together); and an end that lands on a segment boundary by chance — joined
  at that segmentation, so the note appears only if a later one moves the
  boundary (a vertex is joined at every segment count). The Antenna
  Isolation Matrix and the Pro Array Designer, which write their own
  multi-port decks, run the same check on those decks — see *the
  multi-port junction note* below.

### What can change for an existing document (the junction note)

* **No deck changes by a byte** — it is a note, not a geometry change (eight
  product decks frozen in the new gate against the writer before it; the deck
  written with the report requested equals the one without). A model with a
  wire drawn onto another now shows a note it did not before; its numbers are
  unchanged, and were always those of the unjoined wires. All shipped
  examples and templates give no note.

### Validation (the junction note)

* New SOLVER gate **`wire_junction_nec2`** (FreeCAD + nec2c, 21 nec2c runs,
  68 checks): every wire end's joined / free / ground state equals nec2c's own
  SEGMENTATION DATA I- / I+ columns on decks written by the gate — a segment
  interior, a segment boundary (a real T), a free tip, the tolerance from both
  sides (0.9e-3 of a segment joins, 1.1e-3 does not), taxicab not
  straight-line (0.6e-3 along two axes stays free), the end's own segment
  setting the scale, the deck's rounding (an end 4e-4 m off a wire 100 m from
  the origin is written ON it), ground, a top hat drawn from a 0.1 m mast's
  rim, and two booms passing a mast (each boom's I- points at the other; the
  mast segment keeps only its neighbours); "inside" checked against hand
  arithmetic (segment, distance to its nearest end, overlap but not touching,
  a collinear gap not counted, an edge never against itself, a duplicated
  object one point); and end to end through FreeCAD documents: the forum case
  (one note by Label with the FEED fix; nec2c on the product's deck leaves
  the shield free, 7.4e-11 A on it against 0.014 A on the dipole; through
  `runner.run` too), the corrected recipe (joined, carrying current, no
  note), a parasitic element (no note), a T top hat whose note appears at 3
  top-wire segments and vanishes at 4 exactly as nec2c's join does, a strap
  from a choke's centre (the note names the LOAD), a strap on a ground-fed
  whip's base segment (the FEED fix) and straps on a non-feed and a non-load
  segment (the vertex fix, neither named), every note's distance and deck
  numbers against the gate's own arithmetic, and `runner.run` putting the
  junction note before the load's. **50 mutations (41 in the product, 9 in
  the gate's own reference reading), all caught by named checks (none by a
  crash), and each of the 68 checks failed by at least one**; record in
  `build-logs/wire-junction-2026-10-18/`.
* **One adversarial review round, three reviewers** (engine against nec2c,
  gate honesty, docs). Upheld and fixed: an end drawn off the centre line at
  another wire's end or vertex was never noted (and the vertex advice could
  hide it); touching conductors were noted (386 notes on a close-wound coil);
  "the centre of its edge" was wrong for a ground-fed monopole's base feed; a
  wire noted against itself; a duplicated object's copies counted as extra
  points; the candidate search went quadratic on one plane; seven gate gaps
  (the forum case never through the runner, the feed and load advice never
  tested where it must NOT appear, the product's ground flag, the note's
  numbers, a rounding probe too coarse to tell six figures from seven, an
  overclaimed check label, an unchecked frozen-deck count); and the docs'
  claims to match.
* ⚠ **Found while measuring** (two of them since fixed — the near-miss deck
  is refused and the floating base written on the ground BEFORE nec2c runs,
  see *the connection check* below; the runner's timeout is its own fix):
  nec2c 1.3.1 **hangs**, growing without limit, on a deck where a wire end is
  within its own segment's join tolerance of another segment end but outside
  that segment's (a near-miss between a long segment and a short one); the
  reverse near-miss exits 255 with "SEGMENT CONNECTION ERROR" and an empty
  message. The runner's 600 s timeout cannot stop the hang, because it is
  checked only when nec2c prints a line, and nec2c prints none. Separately, a
  monopole whose base is drawn up to 1 mm above a ground plane is fed as a
  base-fed monopole while nec2c leaves that base floating, with no note.
* ⚠ **Measured on nec2c 1.3.1** (Linux); nec2++ 2.3.4 (the Windows
  engine), measured since on the VM, joins wires the same way — but it
  refuses outright any wire that ENDS on another wire's interior, even at a
  segment boundary nec2c joins ("WIRE #m INTERSECTS WIRE #n") — EMStudio now
  stops such a model before the run when the engine is that nec2++ build,
  see *nec2++'s intersection refusal* below.
  The gate runs on both engines since 2026-10-20: on nec2++ it checks those
  decks as nec2++'s refusal (see *the three NEC-2 solver gates run, and
  pass, on nec2++* below).

### Added — NEC-2: a connection nec2c cannot solve is refused before it runs, and a base a hair off the ground is written ON it

> Found while measuring the junction note: NEC-2 joins a segment end to the
> FIRST other segment end it finds — in deck order, from the next segment on
> — within 1/1000 of its OWN segment length, and a junction works only if
> those pointers close into a ring. Two ends that nearly meet, one on a long
> segment and one on a short one, are joined from one side only: nec2c then
> exits 255 with "SEGMENT CONNECTION ERROR" — written only into its output
> file, so EMStudio showed "nec2c exited with code 255" over an EMPTY output
> tail — or never finishes, growing memory without limit. And EMStudio fed
> any monopole base within 1 mm of a ground plane at its base while NEC-2
> grounds an end only within 1/1000 of its segment: a quarter-wave whip drawn
> 0.15 mm up FLOATED, Zin 56.9 - j3614 ohm instead of 40.5 + j23.7, with no
> word of it.

* **Refused before nec2c starts, in words** (a new `ConnectionModelError`):
  the writer works out nec2c's own connection table — read from nec2c
  1.3.1's source (nec2++ 2.3.4, the Windows engine, has the same code), on
  the deck's own six-figure coordinates, with a grounded end moved to z = 0
  in deck order as nec2c moves it — and walks every junction the way nec2c's
  basis functions do. A deck nec2c cannot run is not written: two ends joined
  from one side only, an end joined one-sidedly onto a point part-way along
  another edge (a segment boundary EMStudio made, not a vertex you drew), a
  wire joined to an end that NEC-2 puts on the ground while its own end stays
  up, a wire that goes below the ground plane, and one lying in it (both exit
  255 in nec2c, with no message EMStudio showed). The message names both
  edges by Label, gives the points in mm, the gap and each side's tolerance,
  and the fix: snap the two ends together (draw both edges to one shared
  vertex); for a point part-way along an edge, make it a vertex of that edge
  first; keep every point at z >= 0; lift a wire lying along the ground.
  Every NEC-2 deck the product writes from a document refuses — Run Solver
  (whose preflight shows the message before any dialog, and never offers to
  rebuild a solid for it), the pattern pass, the Element and Matching
  Designers' verify runs, the **Antenna Isolation Matrix** (and the co-site
  dialog's isolation button) and the Pro **Array Designer** — and, since
  *the direction-finding manifold* fix below, the decks Pro RF Direction
  Finding's live manifold writes for itself.
* **A base drawn a hair off the ground plane is written ON it.** With a
  ground plane, a BASE — a vertex you drew (never a point where a curve is
  cut into straight pieces), with a wire rising from it and none coming
  down to it — within 1 mm of z = 0 that NEC-2 would leave floating (or
  refuse, when it is under the plane) is written at z = 0, fed or not, so
  the base feed EMStudio puts on a fed one is a base feed in NEC-2 too; and
  the reverse, on long segments — a FED wire whose base NEC-2 grounds by its
  own rule but is more than 1 mm up (a 40 m vertical of 11 segments drawn
  2 mm up, which NEC-2 grounds within 3.6 mm) is written at z = 0 and fed at
  its BASE, where it was fed at its centre (measured at 1.8 MHz: 66.7 -
  j29.5 ohm instead of the base-fed 34.6 - j15.6). Every end of that
  junction — every end nec2c joins there — moves with it, so a sloper drawn
  from the whip's base stays joined, and a lumped load at the feed moves
  with the feed. A base that a wire leaves LEVEL (a radial drawn along the
  ground) is NOT moved — that wire would then lie in the plane, which NEC-2
  refuses — and the note says so instead. One run note per point — the
  edges, the point drawn, NEC-2's tolerance and why — in the results pane
  and the Report view; for the Antenna Isolation Matrix in its summary (the
  co-site dialog's isolation button: at the head of its Report tab — see
  *the multi-port junction note* below), for the Pro Array Designer in its
  verify warnings.

### What can change for an existing document (the connection check)

* A deck changes only where this entry says: one nec2c could NOT run now
  stops with a message instead of exit 255 or a hang, and a base the snap
  moves is written on the ground, with a note. Everything else is **byte for
  byte as before** — every shipped NEC-2 example and template (13
  documents, 19 decks with the Isolation Matrix models; nothing snapped) and
  fifteen documents frozen in the new gate: a base at 0, one inside NEC-2's
  tolerance, one 1.5 mm up, one in free space, a whip drawn top-down at 0, a
  parasitic at 0, a wire lying 0.5 mm up, an unfed long vertical 2 mm up
  (NEC-2 grounds it anyway), a helix drawn from z = 0 with six chord
  vertices within 1 mm of the ground (byte for byte but its EX card, on its
  foot chord since the curve-feed fix), a curve hanging to 0.3 mm above it, a
  polyline climbing from 0, and three bases a wire leaves level (held, with
  a note). Two drafts of the snap changed models that were right — it
  pulled the helix's chord vertices onto the ground, and dragged a level
  radial into the plane, turning a deck nec2c ran into a refusal; both
  found in review and gated.
  Forcing a perfect ground under the shipped dipole, Yagi, LPDA or co-site
  pair (centred on z = 0, so partly under the ground or lying in it) is
  refused by name — nec2c exits 255 on every one of those decks.
* A model with a base drawn 0 < |z| <= 1 mm off a ground plane, where
  NEC-2 would not have grounded it, or a fed long-segment base NEC-2 grounds
  beyond 1 mm, now solves with that base ON the ground (and, for the latter,
  fed at its base) — a different, and the intended, answer — with a note.

### Validation (the connection check)

* New SOLVER gate **`nec2_connection_check`** (FreeCAD + nec2c, every run
  under a 30 s timeout and a 512 MB memory cap; 220 nec2c runs, 149 checks,
  ~35 s as of this entry — *nec2++'s intersection refusal* below adds its
  part 4): on every hand deck nec2c runs, the product's connection table
  equals nec2c's own SEGMENTATION DATA I- / I+ for EVERY segment and nothing
  is refused (snapped ends, gaps outside and inside both tolerances, a T
  onto a boundary, three ends, booms at a boundary, a 0.5 mm segment whose
  ends both lie inside a 1 m segment's tolerance, a gap 100 m out that the
  deck's six figures close, grounded whips, the ground-order case whip
  first, a 40 m vertical 2 mm up), and the junction note's state of every
  wire end equals nec2c's; on every deck the product refuses, nec2c really
  fails the way the product says — exit 255 with its CONNECTION ERROR text,
  or never finishing (killed by the cap), or a GEOMETRY DATA ERROR — with
  the right kind, the right two wires, and a message that names both and
  gives the fix (including the "several ends" case, a curve's chord vertex,
  and an in-plane wire's own segment number); fixed-seed sweeps of 120
  random decks and of 60 more over a ground plane (straps at grounded
  bases in random deck order) agree with nec2c on "refuse / run" every
  time and on the whole table wherever nec2c ran, each required to contain
  enough of every outcome to mean something; a 300-wire, 900-segment deck
  checks the candidate grids at scale. End to end: `write_nec` refuses a
  near-miss document by Label and writes no deck, `runner.run` refuses it
  starting no solver process, the deck it would have written makes nec2c
  exit 255, and the Isolation Matrix builder refuses it; a whip 0.3 mm up
  or under, drawn either way round, and an unfed parasitic are written at 0
  (byte for byte the deck drawn at 0) and nec2c grounds them where the
  pre-feature decks floated (Zin 46.4 - j2892 ohm at 70 MHz against
  33.6 - j17.4) or exited 255; the 40 m vertical moves from its centre feed
  to its base, a base coil with it, and the Isolation Matrix feeds it at
  its base too; coincident ends move together; three bases a wire leaves
  level are held, with a note; every note through `runner.run` (next to a
  junction note), the Isolation Matrix result and summary and the Array
  Designer's warnings, once each; fifteen decks the snap must not touch
  are byte for byte the pre-feature writer's. A new gui_smoke check: Run
  Solver's preflight shows the refusal and never offers the solid repair.
  **68 mutations (58 in the product, 10 in the gate's own reference
  reading), plus the preflight one in gui_smoke, all caught by named checks
  (none by a crash), and each of the 149 checks failed by at least one.**
  The first run missed three: the end order and the below-ground line
  became probes, the third was equivalent (dead code, deleted). Record in
  `build-logs/nec2-connection-2026-10-18/` (probes, scan, mutate.py,
  mutation-rows.json, coverage.txt, gate-clean.log).
* **One review round, three reviewers** (the engine against nec2c's source
  and nec2c itself, gate honesty, docs and behaviour). Upheld and fixed:
  two drafts of the snap that changed models that were RIGHT — one pulled a
  helix's chord vertices 0.8-0.9 mm up onto the ground (the helix drawn
  from z = 0; Zin 0.25 + j0.48 -> 0.25 - j4.03 ohm), the other dragged a
  radial leaving a whip's base level into the plane, turning a deck nec2c
  ran into a refusal; the grounded-end advice wrong where the base is
  beyond 1 mm; a chord vertex called an edge's "end"; the Array Designer
  printing each note twice; one candidate grid scanned whole for long
  segments (12 s on 18k chords beside 200 long elements, now 0.35 s); 14
  gate gaps; and docs quoting 11-segment numbers beside 7-segment
  tolerances and overclaiming "no byte changes" and "every deck path". The
  engine reviewer's differential — 15,000 random decks, tolerances from
  5e-8 to 4e-2 m — found the table equal to a literal transcription of
  nec2c's code every time, and confirmed that "every junction closes" is
  exactly the condition nec2c needs: the check cannot refuse a deck nec2c
  would run.
* **nec2++ 2.3.4** (the Windows engine), **measured on the VM** (726
  decks: every hand deck of the gate, the probe decks, the product's and
  the pre-feature document decks; EMStudio's own argv, CRLF decks, a 20 s
  timeout each): it connects wires exactly as nec2c — the full I- / I+
  table equal on all 459 decks both engines run, the snap decks included
  (the old floating whip floats there too, the snapped one is grounded) —
  and every deck the check refuses fails in nec2++ as well (78 SEGMENT
  CONNECTION ERROR, 19 + 40 GEOMETRY DATA ERROR, 10 access-violation crashes
  after ~18 s where nec2c loops, 7 loops), so no refusal is wrong on Windows
  either. nec2++ exits 1 with its reason on stderr (nec2c: 255, the text
  only in the .out file). ⚠ Found doing it: nec2++ 2.3.4 refuses outright
  any wire that ENDS on another wire's interior or crosses it ("GEOMETRY
  DATA ERROR -- WIRE #m INTERSECTS WIRE #n"; on by default, no switch) —
  113 of the decks nec2c runs, a T onto a segment boundary among them; now
  refused before the run, in words, when the engine is EMStudio's nec2++
  build (see *nec2++'s intersection refusal* below). Record
  `build-logs/nec2-connection-2026-10-18/nec2pp/FINDINGS.md`.
  The gate runs on both engines since 2026-10-20 (see *the three NEC-2
  solver gates run, and pass, on nec2++* below).

### Added — the wire-junction note in the Antenna Isolation Matrix, the co-site dialog and the Pro Array Designer (NEC-2)

> The junction note (above) ran only on Run Solver's path. The Antenna
> Isolation Matrix — and the co-site dialog's **From NEC2 matrix…** button,
> which runs it — and the Pro Array Designer write their OWN multi-port decks,
> and said nothing. Measured before this change, on the forum case drawn
> beside a second dipole (two ports, 150 MHz): the Isolation Matrix gave NO
> note while Run Solver's writer gave one for the same drawing; nec2c left the
> shield's end free in both drive decks (I- = 0), and the shield carried
> 7.5e-11 A against the driven dipole's 0.011 A — a loose wire inside an
> isolation figure the co-site calculator then used. Separately, the co-site
> dialog's button dropped the isolation run's notes altogether: they reached
> only FreeCAD's Report view (measured: two ground-snap notes in the result,
> none in the dialog).

* **The Antenna Isolation Matrix runs the same check, with the same
  wording, on its own decks** — the wires its drive decks write, after the
  ground snap, with the solver's ground flag and your Labels. Every port's
  edge counts as fed, so a wire end drawn onto a port's feed segment gets the
  feed advice ("give the feed its own short edge and join … at one END of
  that edge"; for a monopole fed on a ground plane the feed is its base
  segment). On the forum case the note is word for word Run Solver's. The
  two models are not always segmented alike, though: here every port's edge
  gets an odd segment count and counts as fed whether or not it is Excited,
  and there is no thin-wire cap. So a note's segment numbers and distances
  can differ from Run Solver's for the same drawing, and occasionally one
  tool notes an end the other's deck joins. Measured: with port 2 un-Excited
  and a strap drawn from its centre, Run Solver's deck gives that edge 10
  segments, puts the strap on a segment end and joins it (no note); the
  matrix's decks give it 11, leave the strap free and say so. Each note
  describes the deck it is printed beside. The junction notes come first,
  then the ground-snap notes — Run Solver's order. They are in the matrix's
  summary (the NOTE lines that end it), in the Report view once per run, and
  in the result (`notes`, plus the records in a new `junctions` key for
  scripts).
* **The co-site dialog shows them.** After **From NEC2 matrix…**, the Report
  tab opens with "Isolation from the NEC2 matrix — notes on the model it
  solved:" and a NOTE line per note, for as long as that matrix is in use:
  on every Analyze, above the optimizer's plan summary after Optimize, and
  above "No transmitters to optimize." or a failure message. The status line
  under the Isolation field says "— N NEC-2 model notes, see the Report tab".
  Pressing the button again replaces them (none, if the new model has
  none). Typing an isolation figure goes back to one value for all pairs and
  takes the notes off the Report tab at once. This also brings the
  ground-snap notes into the dialog, which until now reached only the Report
  view.
* **The Pro Array Designer** carries the same notes among its verify
  warnings, once each and in the same order, after any element-direction
  warning (taken from the Z-extraction's own result, not re-derived). Its
  dialog's Verify builds separate side-by-side dipoles in a scratch
  document, so from the dialog a junction note appears only when the
  elements overlap — spacing under two wire radii, which the dialog's ranges
  allow at the extremes (measured: 0.05 λ at 10 GHz is 1.5 mm, and with
  1 mm wire each element's end lies inside its neighbour; four junction
  records, two notes). Otherwise the note matters for `drive_array`
  run from a script on your own document.
* On Windows, nec2++ refuses outright any wire that ENDS part-way along
  another wire's centre line ("WIRE #m INTERSECTS WIRE #n"), so a model like
  the forum case never reaches the note there: EMStudio stops it before the
  run, in words, in the Isolation Matrix exactly as in Run Solver (see
  *nec2++'s intersection refusal* below). Measured on the VM: an end drawn
  1.5 mm off a 1 mm wire's centre line — inside its drawn conductor, so
  noted — solves there; 0.5 mm off is refused like an end on the line. The
  Pro direction-finding manifold shows no junction note: its own decks are
  judged by the connection check (since *the direction-finding manifold*
  fix below), but Verify does not show the notes.

### What can change for an existing document (the multi-port junction note)

* **No deck changes by a byte** — it is a note. Nineteen multi-port decks
  (16 Isolation Matrix and Array Designer drive decks and 3 array verify
  decks, five documents) are frozen in the gate from the tree before this
  change; the verify decks match to every byte but their EX voltages, which
  come from the solve (they matched to every byte on the Linux measuring machine too). The
  shipped co-site pair example and template give the same drive decks and
  no note. The isolation numbers are unchanged, and were always those of the
  unjoined wires.
* A two-port model with a wire end drawn onto another wire now shows a note
  in the Isolation Matrix summary, the co-site dialog's Report tab and the
  Array Designer's warnings. A scripted caller of `isolation_matrix` gets a
  new `junctions` key, and `notes` may now start with junction notes.
* A co-site document whose isolation model has a base written onto the
  ground plane — no junction at all — now shows those notes in the co-site
  dialog too (the head of the Report tab and the status line); before, they
  reached only the Report view.

### Validation (the multi-port junction note)

* Gate **`wire_junction_nec2`** grows a part 5 (14 new checks: 55 check
  sites, 82 executed; 22 nec2c runs of its own plus 19 by the product):
  the forum case beside a second dipole gets ONE note, word for word Run
  Solver's for that document, with the FEED fix and the gate's own numbers
  on the drive deck, the first of the summary's NOTE lines, and nec2c on
  BOTH drive decks leaves the shield free carrying under 1e-6 of the driven
  dipole's current (7.5e-11 and 1.3e-11 A against 0.011 A); over ground, a
  strap from 40 mm up a whip gets the FEED fix and comes before the two
  snapped bases' notes; a strap from an UNFED reflector's centre gets the
  vertex fix with no feed named; with port 2 un-Excited, a strap from its
  centre gets ONE note with the drive deck's own numbers and the FEED fix,
  nec2c leaves it free in both drive decks, while Run Solver's writer gives
  none and nec2c joins the strap in ITS deck; two clean dipoles get nothing;
  each note reaches the Report view exactly once per run (counted: 6 from
  the matrix over five documents, 4 from the Array Designer); the Array
  Designer's warnings carry each note once, in order; 16 drive decks byte
  for byte and 3 verify decks but for their solved voltages (which must be
  the solve's own, written to nine figures). In the free tree the three
  Array Designer checks do not run and a "...." line says so (measured on a
  copy with `emstudio/system` removed: green, 79 executed).
* **gui_smoke**'s co-site check now presses the dialog's own **From NEC2
  matrix…** on a real two-port document — two whips 0.3 mm up a perfect
  ground and a strap whose end sits 1.5 mm off whip A's centre line, inside
  its drawn conductor, in its feed segment — and reads the three notes back
  out of the dialog: the Report tab must OPEN with the header and the notes,
  in order, after the import, a re-Analyze, an Optimize (above the plan),
  an Optimize with no transmitter, and a failed Analyze and Optimize; a
  second press on a clean document must leave none; a typed isolation
  figure must take them off the tab at once. The slot's refusal boxes raise
  inside the check, so a broken lookup FAILS by name instead of hanging
  offscreen. No new check, so the gui_smoke count did not change.
* **41 mutations** (the first round's 27 — 9 in the Isolation Matrix, 3 in
  the Array Designer's warnings, 4 in the decks, 7 in the dialog, 4 in the
  gate's own instruments — then the review round's 14 below): 39 caught by
  named checks, none by a crash, and each new check failed by at least one.
  The two that pass are explained: the dialog printing notes with no matrix
  in use is masked by the scalar edit clearing them (the two together are
  caught), and the gate's deck compare made blind lets a changed deck
  through, which is what that probe shows. Record in
  `build-logs/nec2-isolation-junction-note-2026-10-20/`.
* **One adversarial review round, three reviewers** (engine and gate, gate
  honesty, docs). Upheld and fixed: the new gui_smoke assertion solved a
  strap ending ON whip A's centre line, a deck nec2++ refuses, so the co-site
  check went red on native Windows (measured on the VM: "WIRE #1 INTERSECTS
  WIRE #3"); the strap now ends 1.5 mm off the axis, which both engines
  solve and which is still noted. Six gate gaps, each shown by a mutant that
  passed or hung (and did so again on the tree as it was before the review): notes judged on Run
  Solver's model instead of the drive decks; only port 1's edge counted as
  fed (a seventh, written here: only Excited ports' edges); every note echoed
  twice; the notes at the TAIL of the Report tab; a clean re-import keeping
  the old notes; and a refusal box that hung gui_smoke offscreen. Three
  dialog paths that dropped or misplaced the notes (after Optimize, with no
  transmitter, after a failure) and one that kept them on the tab after a
  typed isolation figure. And the docs' claims: "word for word Run
  Solver's", "first" in the summary and the Array Designer's warnings, a
  junction "cannot occur" from the Array Designer's dialog, a missing
  What-can-change bullet for snap-only documents, the button's analysis
  lookup, and "over a ground plane the feed is the base segment".
* Run on Linux: the gate under FreeCAD 0.21.2 and 1.1.4 (82 checks each);
  `nec2_connection_check`, `isolation_nec2`, `array_nec2`,
  `lumped_load_nec2` unchanged and green; gui_smoke 46/46 under 0.21.2
  offscreen. **On the Windows VM** (FreeCAD 1.1.3, EMStudio's nec2++ 2.3.4):
  gui_smoke 46/46 through `tests/run_pro_freecad.py`, the co-site check
  included, and `isolation_nec2` green; the pre-review tree's gui_smoke
  fails there on the co-site check alone, with nec2++'s INTERSECTS refusal,
  as the review measured. The check writes its header's em dash as an
  escape: a runner that read gui_smoke.py with a plain `open()` — cp1252
  inside FreeCAD on Windows, measured — turned a literal one into three
  characters and failed a correct dialog. The wire-junction gate itself
  runs nec2c and is not run on Windows.

### Added — nec2++ (EMStudio's Windows engine): a wire ending on another, or crossing it, is refused before the run, in your names

> nec2++ 2.3.4, the NEC-2 engine EMStudio's one-click install puts on
> Windows, refuses any model in which a wire ENDS part-way along another
> wire, crosses it or runs inside it — "GEOMETRY DATA ERROR -- WIRE #m (TAG
> ID #m) INTERSECTS WIRE #n" in deck wire numbers, after the run had
> started — even where nec2c runs the model: measured on the VM, 113 of the
> connection-check decks nec2c runs, among them a T exactly onto a segment
> boundary, which nec2c joins as a real junction. Until now this was only
> documented. And a run the engine stopped lost its junction notes: they
> were built only after a successful run.

* **Refused before the run when the engine is EMStudio's nec2++** — the
  same `ConnectionModelError` as the connection check, on every NEC-2 deck
  path that check covers: Run Solver (its preflight shows it before any
  dialog), the pattern pass, the Element and Matching Designers' verify
  runs, the Antenna Isolation Matrix (and the co-site dialog's **From NEC2
  matrix…**) and the Pro Array Designer — before any solver process starts.
  The message names both edges by Label and the point in mm, says what
  nec2++ objects to, and gives the fix: for an end on another wire, make
  that point a vertex of the other wire (draw it as two edges meeting there,
  both kept in its material) so the wires meet END to END, which nec2++ and
  nec2c both join; for a crossing, a vertex of BOTH, or re-route so the
  centre lines pass more than the two radii apart; for wires running inside
  each other, meet only end to end. Where the other wire carries a feed or
  a lumped load — anywhere along it, not only at the feed — splitting it in
  two would MOVE the feed (a port feeds the middle of the edge it names), so
  the message says to draw it as THREE edges instead, the middle one
  carrying the port, centred where the feed is now and ending at the
  junction (inside the feed's own segment: give the feed its own short
  edge — the forum shield-wire case); on a whip fed at its base, keep the
  port on the piece on the ground. An edge running into itself (coil turns
  drawn touching) is told to re-route or take a thinner radius; an edge too
  short for the deck's six figures — zero long in the deck, which makes
  nec2++ refuse wires far from it — is named as the cause. Each line ends
  with the message nec2++ gives for that pair in this deck (the first line's
  is the one it stops on). A model with connection problems as well gets
  both lists in one message.
* **nec2++ 2.3.4's own rule, transcribed — and held to its verdicts.** Read
  from nec2++ 2.3.4's source (upstream tag v2.3.4, the commit EMStudio's
  Windows build is made from — the VM's build tree is at it) and
  transcribed operation for operation: as each wire is read, the midpoint
  of its first and last segment must not lie within an EARLIER wire's radius
  of that wire (unless its end is within that radius of one of the earlier
  wire's ends); then every pair, by the closest approach of the two centre
  LINES — within the two radii added, at a point inside both wires (each
  widened at its ends by the other's radius), an end of one on the interior
  of the other, or two interiors, is refused. Two ends meeting pass. It
  reproduces every one of 1,196 verdicts measured on nec2++ (below) — a
  match on every deck tried, not a proof. So the clearances are not one
  number: measured with 1 mm wires, an end stopping short of another's axis
  along its own direction is refused within 1 mm (that wire's radius) and
  passes at 1.1 mm; one beside the axis is refused within 2 mm (the radii
  added) and passes at 2.1 mm; a crossing likewise at 1.9 / 2.1 mm; an end
  oblique to the axis can be refused from further — up to 2.24 mm by the
  rule, 2.17 mm measured (the message's "more than 4 mm", twice the radii
  added, clears every case). It even reproduces nec2++ refusing a
  wire 0.4 m from a zero-length one (nec2++ divides 0 by 0 there and
  compares the NaN).
* **Which engine: the nec2++ build EMStudio measured — by its executable's
  SHA-256, not its name.** necpp's current master replaced 2.3.4's test on
  2026-08-06 with a segment-level one (read from its source; not built or
  run here) and still calls itself 2.3.4 — and EMStudio's own manual-build
  hints for macOS and Windows clone master — so judging anything called
  nec2++ by 2.3.4's rule would refuse models such a build runs. Any other
  nec2++ (built from source, a distro package, a later release) and nec2c
  keep nec2c's rules: if that engine refuses the model, its own message
  arrives with the junction notes. A re-published Windows build gets the
  refusal only once its verdicts are measured and its hash added
  (`base.NEC2PP_MEASURED_BUILDS`); the gate goes red until then.
* **A failed run now carries the junction notes** — "EMStudio's notes on
  the model it was given (from the deck, before the run):" and each note,
  after the engine's own words — when Run Solver's sweep or an Isolation
  Matrix drive run (the Array Designer's Z-extraction is one) stops with an
  engine error or at the time limit, for any engine. Not after Cancel. Not
  added (each follows a run of the same model that succeeded): the pattern
  pass, the Element Designer's LPDA / Yagi far-field runs and the Array
  Designer's verify run.
* Not changed: nec2c's verdicts. (The Pro direction-finding manifold's
  generated decks get this check too, since *the direction-finding
  manifold* fix below.)

### What can change for an existing document (nec2++'s intersection refusal)

* **With EMStudio's Windows nec2++ (the one-click install):** a model
  nec2++ refused as intersecting now stops before the run with the message
  above instead of nec2++'s GEOMETRY DATA ERROR in deck numbers. On nec2++'s
  own verdicts for 1,196 decks the check refused all 372 it refused and
  passed all 824 others (715 that ran, and 109 that failed for other
  reasons: connection errors, crashes, loops). None of the 19 shipped
  example and template decks is refused (checked: the 17 Run Solver decks
  and the 2 Isolation Matrix models).
* **With any other nec2++** (one built from source — EMStudio's macOS hint
  suggests it — a distro package, a Windows manual build): nothing new is
  refused; when that engine refuses a model itself, its error now ends with
  the junction notes.
* **With nec2c** (Linux; macOS where nec2c is installed): no deck changes by
  a byte and nothing new is refused (the gate writes a T document for nec2c
  and for no engine: the same bytes, and nec2c joins the T).
* **Any engine:** a failed Run Solver sweep or Isolation Matrix drive run
  gains the junction notes in its error text when the model had any.
* Cost, only with EMStudio's nec2++: the check runs each time a deck is
  built (Run Solver builds up to three: the preflight, the sweep, the
  pattern pass). Measured on a coil of 100 chords per turn: 5,000 chords
  0.14 s (10 mm pitch) to 0.66 s (turns touching, refused) on the Linux
  box, 0.20 to 1.02 s on the Windows VM; 18,000 chords 0.50 to 2.18 s and
  0.74 to 3.36 s — so up to about 10 s before the run on Windows for the
  largest close-wound coil (`perf_coils.py` in the build-log).

### Validation (nec2++'s intersection refusal)

* **Against nec2++ itself, on the Windows VM** (EMStudio's one-click
  nec2++.exe, SHA-256 `dbac0e68…de1c4`, checked on the VM): (1) the 726
  decks of the connection-check record — the check predicts nec2++'s verdict
  on every one, and for each of the 158 it refused as intersecting, nec2++'s
  exact message (the same test, wire and tag numbers); (2) 437 NEW
  near-case decks, written and PREDICTED before they were run (37 hand
  cases, including each clearance edge from both sides, and 400 random ones
  drawn across the edges, fixed seed): 437 of 437, 199 refusals with
  nec2++'s exact message — first and last segment midpoints, unequal radii,
  an end near another's END, the zero-length NaN case — and 238 runs; (3)
  the review round's 33 decks, predicted before the run: the end-to-end
  skip's radius from both sides (by the EARLIER wire's radius, in both deck
  orders, and an end EXACTLY one radius away), the first and last segment
  midpoints at 1.95 / 2.05 mm, the oblique corner the pruning must keep,
  centre lines EXACTLY the two radii apart, and 12 decks found by search on
  which a re-arrangement of the arithmetic (x1 for `parametrize(1.0)`,
  `hypot` for Eigen's norm, |x1−x0|² for the point test's expanded
  denominator) would flip the verdict: 33 of 33 — nec2++ sided with the
  transcription on all 14 decks where only the arithmetic decides. For
  int_solve's sum order no such deck was found in 100,000 tries; that one
  rests on reading the source. (4) The PRODUCT path through FreeCAD 1.1.3
  on the VM, the engine resolved as on a user's machine (named "nec2++" by
  its hash): on 18 documents (a T on a segment end and mid-segment, ends
  0.5 / 1.5 mm short of the axis and 1.5 / 2.1 mm beside it, a crossing on
  and 2.1 mm off the axis, the fix, a collinear overlap, close-wound and
  2.5 mm-pitch coils, a T on a ground-fed whip, T's onto a fed dipole off
  its feed segment and on that segment's end, the three-edge fix, a
  zero-length deck wire, a clean dipole) Run Solver's runner refused the 11
  nec2++ refuses — its message ending in nec2++'s own, word for word — and
  ran the 7 nec2++ runs; the Isolation Matrix and the Array Designer refused
  a two-port T with no solver process started, and ran a clean pair; an
  UNMEASURED copy of the same nec2++ (one byte appended) was not pre-empted
  — nec2++ refused the 0.5 mm-short T itself and the error carried the
  junction note. Smoke and gui_smoke there too (below).
* Gate **`nec2_connection_check`** grows a part 4 (41 new check sites: 96
  in all, 239 executed, 221 nec2c runs, ~32 s): (a) all three verdict sets
  above, frozen in `tests/validation/data/nec2pp_intersections/`
  (sha256-pinned), each reproduced exactly, with coverage floors per shape,
  the tolerance edges by name and the 12 searched decks; the box pruning
  in front of the rule agrees with ALL pairs on 1,596 decks (every corpus
  deck and 400 seeded oblique near-misses, 35 of them refused with their
  boxes more than 2 x the largest radius apart); the T message's clearance
  is enough at every angle for three radius pairs; (b) the product with the
  engine named from a binary (stand-ins: a `nec2++` that hands the deck to
  nec2c, registered as a measured build; a byte-different one, unmeasured;
  a `nec2c` that fails; one that sleeps past the time limit): `write_nec`,
  `write_nec_farfield` and `build_wire_model` refuse a T by Label for
  nec2++ (Labels that differ from the object names), no deck written; the
  deck for nec2c and for no engine byte for byte the same, and nec2c joins
  that T; `runner.run` refuses with no process started, runs it for nec2c
  and for an unmeasured nec2++; Run Solver's preflight shows the refusal for
  nec2++ and lets it through for nec2c; the fix runs; the shipped Windows
  build's exe hash is a measured one; a crossing, an overlap, the forum
  shield, a T onto a fed dipole off and on the feed segment's end (three
  edges, never "two edges"), the three-edge fix (runs, the feed still at the
  dipole's centre), a base-fed whip, a zero-length deck wire and an edge
  running into itself in their own words; the Isolation Matrix and Array
  Designer refuse before any drive run (an array_system that fails to import
  is now a FAIL, not a skip); a failed run and one stopped by the time limit
  (runner and Isolation Matrix) carry the junction note, a clean one does
  not, an aborted one does not; `nec2_engine` on seven binaries plus the
  stand-ins; the model judges the DECK's six figures, coordinates and radius
  (an end drawn 2.055 mm beside a mast 10 m out, radii added 2.06 mm, is
  written 2.1 mm beside it and passes — nec2++ on the VM runs that deck and
  refuses the same geometry written to nine figures; wires drawn
  0.99999996 mm crossing exactly 2 mm apart are refused, as written); a
  model with both kinds of problem gets one message, the intersections
  first.
* **77 mutations: 75 caught by named checks, one by a crash (and by name
  with parts 1-3 skipped), one explained survivor.** The implementation's 42
  (35 in the product, 7 in the gate's own instruments; 40 by name, one by a
  crash in part 3 and by name with parts 1-3 skipped, one explained
  survivor — the pattern pass's far-field deck written for no engine, the
  same model the sweep deck was refused for) and the review round's 35 (32
  in the product — the fed-edge words, the zero-length and same-edge words,
  the hint's number, notes after the time limit, the pruning pad, the
  end-to-end skip's radius, rule and comparison, both midpoints, `>=` for
  `>`, the three arithmetic re-arrangements, the radius at six figures, the
  engine by name instead of hash, the shipped hash missing, the head naming
  platforms, looser and tighter tolerances, an off-centre feed, an
  array_system that fails to import — and 3 in the gate's own instruments:
  the review corpus edited, the oblique sampler moved off the corner, the
  stand-in not registered), all by named checks, none by a crash. Every one of the review round's 40 new or re-worded
  executed checks fails under at least one (and every one of the
  implementation's 51 did). Record in
  `build-logs/nec2pp-tjoin-preempt-2026-10-20/`.
* Run on Linux: the gate under FreeCAD 0.21.2 and 1.1.4 (239 checks each);
  the rest of the FAST tier as before this change (`capability_counts`
  holds CAPABILITIES' quoted count of this gate, updated with this entry);
  smoke under python3 and 0.21.2 the same as before this change (run
  outside a git checkout, where its release-tool check cannot run);
  `wire_junction_nec2`, `isolation_nec2`, `array_nec2`, `array_taper_nec2`,
  `lumped_load_nec2`, `dipole_nec2`, `monopole_nec2`, `pattern_sweep`
  (89/89; its runner stand-in now carries the writer's `engine` argument
  and SolverInfo's `version`), `curved_wire_nec2`, `system_match_nec2`,
  `lpda_nec2`, `yagi_nec2` and `antenna_from_selection` green; gui_smoke
  46/46 under 0.21.2 offscreen, and 46/46 on the VM through
  `tests/run_pro_freecad.py` (FreeCAD 1.1.3, nec2++) — its co-site check's
  **From NEC2 matrix…** document (an end 1.5 mm off a whip's axis) passes
  the new check, as nec2++ runs it. The 19 shipped example and template
  decks (the connection-check scan's 17 Run Solver decks and 2 Isolation
  Matrix models) all pass it. On the VM, smoke the same as on Linux (outside
  a git checkout).

### Fixed — NEC-2: a wire drawn twice, or two wires overlapping, is refused before the run (it solved to a meaningless answer, often a near-short)

> Found measuring nec2++'s load cards (2026-10-18): a deck with a wire in it
> twice exits 0 in both NEC-2 engines with a finite, meaningless input
> impedance — at 140 MHz, 21 segments, 6.1e-11 - j0.00019 ohm for a 1 m
> dipole that reads 66.7 - j24.8 alone, with a 5,200 A feed current from
> 1 V — and EMStudio plotted it as a near-short, with no word. One object
> listed by two materials, a copy left on top of the original, or a line
> drawn twice in a sketch all do it. Not covered by the NaN fix below: the
> answer is finite.

* **Refused before the run, in your names** — the same `ConnectionModelError`
  as the connection check, for EVERY engine (nec2c and nec2++ both run these
  decks; nec2++ never refuses an exact copy itself), on every NEC-2 deck path
  that check covers: Run Solver (its preflight shows it before any dialog
  and never offers to rebuild a solid for it), the pattern pass, the Element
  and Matching Designers' verify runs, the Antenna Isolation Matrix (and the
  co-site dialog's **From NEC2 matrix…**) and the Pro Array Designer — before
  any solver process starts. One line per pair of edges, both by Label,
  where and how long in mm, and the fix:
  * an edge listed twice — "'Dipole' Edge1 is in the model twice:
    materials 'PEC A' and 'PEC B' both list it" (or "material 'PEC A' lists
    it twice": the whole object and its Edge1) — remove it from one;
  * a copy left in place, or a line drawn twice — delete one, or remove it
    from its material. A copied CURVE is one line ("942 mm along the
    curve"), also when the copy is in another material with another radius
    and so cut into other chords;
  * two wires overlapping along a line — trim one so they meet END to END at
    a shared vertex; a wire lying inside another (a copied piece of an arc
    among them) — delete it, or move it so the centre lines are at least the
    two radii ADDED apart (the conductors then touch; better, several
    radii) — one radius, the refusal's limit, would leave them overlapping;
  * one curved edge running along itself (a coil whose turns are closer
    together, centre to centre, than the wire's radius — measured square to
    the wire, so a pitch of exactly the radius is too close) — more pitch,
    or a thinner radius; how much of it runs along itself, never more than
    the coil;
  * two wires drawn apart that the deck's six significant figures write in
    one place (far from the origin — 1,234.567 m out a coordinate steps in
    10 mm) — said as that, not as a copy to delete: move the model nearer
    the origin.
  When the model has connection problems or nec2++ intersections too, all
  go in one message, this list first; more than six such places show six
  and say how many more.
* **More than one port and an edge listed twice:** refused before as well,
  but in the raw key's words ("wire edge ('Line', 'Edge1') is referenced
  more than once …") and as a plain wire-model error, so Run Solver's
  preflight offered to rebuild a solid (when the analysis also referenced
  one). Now the same refusal as one port. (With one port it was never
  refused: the edge was written twice and solved.) The Isolation Matrix's
  own builder writes an edge listed twice ONCE, as it always has, so there
  only copies and overlaps are refused.
* **What counts — measured, then a judgement** (nec2c 1.3.1 on Linux; the
  same 863 decks on nec2++ 2.3.4, EMStudio's Windows engine, on the VM): one
  wire's CENTRE LINE runs INSIDE the other's conductor — nearer than the
  larger of the two radii to its centre line, inside its span — along a
  stretch that ENDS AT WIRE ENDS on both sides (an end of either wire — a
  vertex you drew — not a point where the two part), longer than that
  radius; or the two are copies of each other, however short. A CURVE is
  followed from chord to chord — the points where EMStudio cuts it are not
  wire ends — and judged once per pair of edges; a polyline's links
  (Antenna from Selection's, a Draft Wire's) are edges of their own, judged
  link by link. Judged on the deck's six figures.
  * Copies are meaningless on both engines whatever the copy's segment
    count (1 to 63), radius (0.1 to 5 mm) or direction: |Zin| from 0.00014
    to 1.2 ohm instead of 71.
  * Not always near zero: a 2-element Yagi with its REFLECTOR drawn twice
    reads a plausible 17.0 - j37.8 ohm instead of 20.0 - j6.0 (140 MHz, 21
    segments). At 146 MHz it jumps with the segmentation — 37.4 + j47.0 /
    20.8 + j35.4 / 50.9 - j10.4 at 11 / 21 / 41 segments, where the Yagi
    alone reads 42.4 + j48.2 / 43.2 + j49.5 / 43.8 + j50.5 (within 2.4 %) —
    and it can also SETTLE to a wrong answer: with the copy cut into two
    more segments it settles near 63 - j14 (140 MHz), three times the right
    resistance. No impedance check, and no settling test, could catch that;
    the refusal is geometric.
  * Overlaps give an answer that depends on where the segments fall, not on
    the drawing: a 1 m copy shifted 250 mm along the dipole reads -32.0 -
    j64.7, 0.034 - j3.29 and 0.0035 - j0.86 ohm at 11 / 21 / 41 segments
    (146 MHz; the same wire extended end to end settles within 3.4 %). An
    overlap of a fixed length moves with its fraction of a segment — within
    3 % of the unconnected answer at a twentieth, within 7 % at a tenth,
    18-52 % at a quarter, and beyond that it swings, by up to 137 % (six
    segment counts, 11-121) — so it gets WORSE as the segments shrink and
    never settles.
  * Sideways the radius limit is a JUDGEMENT on a smooth curve, not a
    settling point: a copy offset sideways and cut into two more segments
    than the original spreads 1.78 / 0.58 / 0.28 at a tenth / 0.3 / half
    the radius, 0.072 just inside one radius AND on it, 0.033 at 1.5 radii
    and 0.025 at two (11 / 21 / 41 segments, 146 MHz). The limit sits at one
    radius — where the centre line leaves the other conductor — not where
    the solve is first measured to settle (nearer 1.5 radii; the conductors
    overlap until two). With unequal radii the LARGER sets that scale (a
    0.25 mm wire beside a 1 mm one: 0.27 at 0.25 mm, 0.06 at 0.5, 0.03 at
    1 mm; a 4 mm one beside a 1 mm one: 0.18 at 1 mm, 0.08 at 2, 0.02 at
    4 mm). Cut ALIKE the pair settles at every offset — into a line shorted
    almost to nothing when fed (0.1 mm beside: -j0.047 ohm), or the single
    wire's answer as a parasite: NEC-2 does not solve it as two conductors.
* **Not refused**, and what was measured for each:
  * wires that TOUCH — centre lines two radii apart, a close-wound coil's
    turns: a parallel wire touching the dipole, cut into two more segments,
    settles (spread 0.025);
  * a centre line exactly on the other's surface (one radius) — the
    judgement above: spread 0.072 there, as just inside it;
  * wires that meet at a point and PART before either ends — a V, a fan, a
    T, a crossing. V's settle from about 2 degrees (spread 0.047 at 2, 0.16
    at 1, 0.67 at 0.1 degree); crossings were not measured for convergence.
    Two ARCS leaving one vertex 1 to 5 degrees apart are not refused either
    (they were, judged chord by chord, until the review): at 2 degrees they
    settle as straight arms do (0.011 against 0.014);
  * an end drawn up to one radius INTO another wire, overlapping its end
    along its line — the junction note's case (NEC-2 leaves them
    unconnected, and the run says so); it moves with the overlap's fraction
    of a segment, by up to about 4 % at the thin-wire floor (0.83 mm at
    8.26 mm segments: 3.6 %);
  * a wire no longer than the radius lying inside another.
* ⚠ **Refused although NEC-2 gives a steady answer:** a coil whose turns
  are closer together, centre to centre, than the wire's radius (0.5 and
  0.8 mm pitch, 1 mm wire: its turns are inside each other, and NEC-2 reads
  them nearly shorted, -j7.5 ohm against -j295 for the same coil with its
  turns touching; every coil measured drifts steadily with the chord count —
  0.5 / 0.8 / 2 mm pitch 0.014 / 0.044 / 0.096 — so "steady" is by trend);
  a short wire lying inside a long one, along its axis (2-20 mm inside a
  dipole changed nothing, under 0.07 %; 100 mm swung it by 84 %); a copy
  nudged sideways by less than the larger radius and cut alike (the
  near-short or single-wire answer above).
* ⚠ **Not caught:** two wires that lie inside each other for a long way and
  then PART are not refused, however long the stretch — a V or a crossing
  under about 2 degrees (refused only when it is so narrow that one wire
  ENDS still inside the other: under radius / length, 0.057 degree for a
  1 m arm of 1 mm wire), a curve that leaves along another wire and bends
  away, and a NEAR-COPY that never meets the other wire: one end inside its
  conductor, the other drifting out (0.5 mm off at one end and 1.2 mm at
  the other, beside a 1 m dipole of 1 mm wire: -j0.72 to -j0.94 ohm, a
  near-short like a copy's, spread 0.16 cut alike and 1.34 cut
  differently). Only the junction note flags the near-copy, and its advice
  is to join the end — if it is a stray copy, delete it instead. Refusing
  all of these would refuse the fans and V's people draw. Two POLYLINES
  leaving one vertex are judged link by link, so at up to about 2 degrees
  (20 links of 23.6 mm, 1 mm wire) they are refused where the same arcs are
  not; a polyline coil whose turns are inside each other gets one line per
  pair of links ("…and 138 more such places" for 3 turns). The Pro
  direction-finding manifold's generated decks are checked too, since *the
  direction-finding manifold* fix below.

### What can change for an existing document (a wire drawn twice)

* A model with a wire in it twice, a copy on top of another, or wires
  overlapping along a line, is now refused where it solved to a meaningless
  answer — a near-short, or a plausible wrong impedance — on any engine.
  With EMStudio's Windows nec2++ most overlaps were already refused (as
  intersections, the entry above), the copies were not: of the 417
  measurement decks this refuses, nec2++ ran 275 (62 of them reading under
  0.01 ohm) and refused 142 itself; nec2c ran all 417.
* Also refused, although NEC-2 gave a steady answer for it: a coil whose
  turns are closer together than the wire's radius; a wire longer than the
  radius lying inside another; a copy moved sideways by less than the
  larger radius (cut alike — and EMStudio cuts equal unfed edges alike —
  NEC-2 reads it nearly shorted when fed, or as the single wire when
  parasitic).
* A model with more than one port and an edge listed twice: the new words (a
  `ConnectionModelError`) instead of "wire edge (…) is referenced more than
  once" — still refused, and no longer offered the solid repair (it was,
  when the analysis also referenced a solid).
* Every other deck byte for byte: the 17 shipped Run Solver decks and the 2
  Isolation Matrix models (every shipped example and template, written by
  the tree before and after this change: all 28 scan entries the same), the
  connection gate's frozen pre-feature decks, and the documents of the 16
  NEC-2 gates that build decks through these paths (their check counts
  unchanged).
* Cost — the check runs on every NEC-2 deck build, for every engine: a coil
  of 5,000 chords 0.06 s (10 mm pitch) and 0.18 s (turns touching), 18,000
  chords 0.23 and 0.46 s on the Linux box; 0.09 / 0.27 s and 0.31 / 0.68 s
  on the Windows VM. A coil it refuses (turns 0.5 mm apart) takes longer to
  say so: 0.76 / 4.1 s on Linux for a curved edge, 1.0 / 4.8-5.5 s for the
  same coil as a polyline (0.94 / 5.2 s and 0.96 / 5.3 s on the VM). Before the
  review round's rewrite a refused coil took 0.65 / 3.3 s on Linux (4.5 s on
  the VM): following the chords costs nothing on a coil it passes and up to
  about 70 % more on one it refuses (the 18,000-link polyline: 3.2 s before,
  4.8-5.5 s now).

### Validation (a wire drawn twice)

* **Measured first**, on both engines: 863 decks — copies (segment counts,
  radii, reversed, three), a duplicated reflector, copies shifted along the
  wire (a thousandth of a segment to 21.5 segments), short wires inside,
  copies offset sideways (1 nm to 50 mm), copies turned about a shared end
  and about the centre (1e-5 to 90 degrees), coils at 0.25-5 mm pitch, most
  geometries at five segment counts with the copy cut alike and
  differently. Where both ran (673 decks) nec2c and nec2++ agree to 0.18 %;
  nec2++ refused 190 itself as intersections — every one with the earlier
  entry's transcription's exact message (190 of 190; its verdict agrees on
  all 863 — computed after the run, not predicted). The rule refuses 417 and
  passes 446 (the same 417 after the review round's rewrite); nec2c runs
  all 863. Record: `build-logs/nec2-duplicate-wire-refusal-2026-10-20/`
  (`measure/`, `vm/`, `review-round/`).
* Gate **`nec2_connection_check`** grows a part 5 (30 new check sites: 126
  in all; 325 executed, 264 nec2c runs, ~40 s). (a) nec2c itself: a dipole
  drawn twice, reversed, with a copy of 13 segments or of 2 mm radius, and
  three times, each exit 0 under 0.01 ohm and refused; the duplicated
  reflector's plausible answer jumping with the segmentation (spread 0.93,
  the Yagi alone 0.024) and the 250 mm overlap's (21, the extension 0.034),
  both refused; a parallel wire INSIDE the conductor, cut into two more
  segments, jumping (1.78 at 0.1 mm, 0.58 at 0.3 mm — refused) where the
  same wire touching settles (0.025 — not refused); cut alike, 0.1 mm
  beside settling into a near-short and refused all the same; a 2-degree V
  settling (0.026) and a 0.1-degree V neither refused nor settled (0.42);
  two arcs leaving a feed's end 2 degrees apart, cut into other chord
  counts, settling (0.011) and not refused, nor at 1 or 5 degrees (5 mm
  wire). (b) The limits by name, from both sides: 0.999 / 1.0 / 1.001 mm
  beside a 1 mm wire; unequal radii by the larger (0.25 and 4 mm); an
  overlap of 1.001 / 0.999 mm and end to end; a copy shorter than the
  radius; wires 0.5 and 1 mm long inside (not refused) and 20 mm (refused);
  a wire leaving another's end at 0.1 / 0.01 degree and crossing it at 1 /
  0.1 degree; a T; a 1.8 mm stub across a wire inside its conductor, and
  beyond its end; a helix at 0.5 / 2 mm pitch, and at exactly 1 mm (refused:
  0.99999 mm square to the wire) against 1.01 mm; a half arc copied with
  other chords, a quarter of it copied, a hairpin doubling back from where
  it was cut, two arcs 0.05 degree apart (never part: refused) and 0.5
  degree (part: not); a curve whose last chord the six figures make
  zero-long (it ends where its deck wires end); the deck's six figures
  (drawn 0.97 mm beside a wire 10 m out, written 1 mm beside it: not
  refused); a zero-length deck wire. (c) The words for every kind, by Label,
  whole sentences, with the number of lines: one line for an arc copied
  with other chords and for a piece of an arc; a coil's length its own
  (565 mm of 565; 1,884 of 1,884 for ten turns at 0.25 mm pitch, the
  nearest turn's 0.25 mm separation); two masts the six figures write in
  one place 1,234.567 m out — "apart as drawn", no exponent, no "delete
  one"; three copies three lines; seven, six lines and "...and 1 more such
  place." (d) The product end to end: an edge listed by two materials and
  by one material twice, a copy, a copied arc, an arc copied in another
  material with a 2 mm radius — `write_nec` refuses each, one line each,
  with no deck written; for the first, the deck it would have written runs
  in nec2c, exit 0, at 6.9e-10 - j0.00049 ohm, and `write_nec_farfield`,
  `build_wire_model`, `runner.run` (no solver process started) and Run
  Solver's preflight — with a solid also in the analysis, so that the
  solid repair COULD be offered — refuse it, no repair offered; the edge
  listed twice and the copy for nec2++ too (`build_wire_model_multi` and
  `runner.run` with a nec2++ the product takes for EMStudio's measured
  build: these words, no intersection line, no process); two ports — the
  new words, not the raw key; the earlier entry's overlap refused for no
  engine, nec2c and nec2++, this list first; the Isolation Matrix builder,
  `isolation_matrix` and the Array Designer refuse a copied antenna before
  any process and build the clean pair; a touching pair, a V and a curved
  fan written byte for byte as with the check switched off, and run.
* **Mutation testing.** First record: 32 mutations, all caught (in the full
  gate run, 29 of the 30 run there by named checks and one by a crash; the
  other two, and re-runs of three, with gate parts 1-4 skipped, all by
  name). Review round, on the rewritten product and the final gate: 51
  mutations — 41 in the product (the first record's, re-aimed, and one for
  each change the round made: chord cuts followed, runs joined, an edge's
  first and last live wire, a coil's union and its nearest separation, the
  drawn re-scan and its limit, no exponent, the six-line limit, the
  two-radii fix, "along the curve", nec2++ copies, the preflight's solid
  path, the limit moved to 2.5 radii) and 10 in the gate's instruments
  (among them the inside-the-conductor anchor and the V cut alike — so their
  physics half could not fail — a curve built without the chord-cut flags,
  and an unmeasured nec2++ stand-in) — ALL caught: 48 of the 49 run in the
  full gate by named checks, one by a crash there (and by name with parts
  1-4 skipped, as were two more and an "every model refused" probe). Every
  one of part 5's 86 executed checks fails under at least one. A negative
  control — the preflight check without its solid stub, the product sending
  connection refusals to the solid repair — passes, as the reviewer found
  before this round: the stub is what gives that check its teeth. A first
  run of the round had one survivor: a rule calling the point where one edge
  meets itself at a chord cut an end changed no verdict (the two mirror
  stretches are joined there anyway), so the rule was removed. Each mutation
  was made on a copy of the final tree. Record:
  `build-logs/nec2-duplicate-wire-refusal-2026-10-20/mutation/` and
  `review-round/mutation/`.
* **On the Windows VM** (FreeCAD 1.1.3, the final tree, the engine resolved
  as on a user's machine — "nec2++", EMStudio's measured build, SHA-256
  `dbac0e68…de1c4`): Run Solver refused the six duplicate documents (an edge
  in two materials and in one material twice, a copy, an overlap, a copied
  arc, an arc copied in another material — for that one, this refusal's
  single line first, nec2++'s own intersection lines after it) with no
  solver process started; the deck written without the check exits 0 in
  nec2++ at 6.9e-10 - j0.00049 ohm (an edge in two materials, and in one
  material twice), -0.0041 + j0.47 (a copy, cut differently) and 7.9e-13 -
  j0.00008 (a copied arc), and nec2++ refuses the overlap and the arc cut
  into other chords itself; it ran the touching pair, the V and the curved
  fan (two arcs 2 degrees apart); the Isolation Matrix and the Array
  Designer refused a copied antenna with no process started and ran the
  clean pair. smoke the same as on Linux (outside a git checkout);
  gui_smoke 46/46 on its second run — the first, on a
  VM booted four minutes earlier, timed out waiting for the Cancel check's
  stand-in solver to start beating (a 20 s wait; this change does not touch
  that path, and the earlier record's VM run passed it).
* Linux: the gate under FreeCAD 0.21.2 and 1.1.4 (325 checks each, 0 FAIL);
  the rest of the FAST tier as before this change (`capability_counts`
  holds CAPABILITIES' quoted count of this gate, updated with this entry);
  smoke under python3 and 0.21.2 the same as before this change (run
  outside a git checkout, where its release-tool check cannot run);
  `wire_junction_nec2`,
  `isolation_nec2`, `array_nec2`, `array_taper_nec2`, `lumped_load_nec2`,
  `dipole_nec2`, `monopole_nec2`, `pattern_sweep`, `curved_wire_nec2`,
  `system_match_nec2`, `lpda_nec2`, `yagi_nec2`, `antenna_from_selection`,
  `nec2_parser_nonfinite`, `element_designer` (all 11 tiers, 224 checks) and
  `material_loss` (its deck halves) green under FreeCAD 0.21.2 with their
  counts unchanged; gui_smoke 46/46 under FreeCAD 0.21.2 offscreen.

### Fixed — NEC-2: a model NEC cannot solve no longer reads as a dead short

* When NEC-2 cannot solve a model it prints the input impedance as NaN ("not
  a number") and exits normally. EMStudio's reader skipped that row and kept
  looking, and the next line it accepted was the deck's `EN` card echo at the
  end of the file — all zeros. **A sweep came back as ONE point, at the top
  frequency, with Zin = 0 + j0** (a dead short, |S11| = 0 dB), the other
  frequencies silently gone, no error. The multi-port reader the Pro array
  chain uses read such a file the same way and invented a port numbered after
  the `EN` card (no array-chain run ever got that far: the chain refuses
  lumped loads before it writes a deck, and its currents read, below, came
  first). Measured on nec2c 1.3.1 and nec2++ 2.3.4 alike (2026-10-18), from a
  parallel load with R = L = C = 0 — refused at write time since the
  lumped-load change — but any model NEC cannot solve prints the same row.
  (A model with a wire in it TWICE prints a finite near-zero impedance
  instead, which this does not catch; it is refused before the run — see
  the entry above.)
* Now Run Solver fails with *"NEC-2 could not solve the model at 140 MHz
  (case.out, line 91): the input impedance of wire (tag) 1, NEC segment 11
  (numbered over the whole model, not along the wire), is NaN (not a
  number). No results were taken from this run …"*. An infinite, incomplete
  or over-wide row, and an impedance table with no row at all, are refused
  the same way: a frequency is never dropped from a sweep without saying so.
  The rule (`parser._input_row`): a data row starts with the integer TAG and
  SEG columns, the table ends at its first blank line, and the row holds
  exactly nine values, all finite.
* **The current-distribution reader had the same flaw, and now has the same
  rule.** On a NaN solve it skipped every row and returned the `EN` echo as
  a one-row current table (segment 5, tag 0, current 0, labelled with the
  last frequency). Run Solver never showed it — the impedance read fails
  first — but the Antenna Isolation Matrix and the Pro array chain read
  currents first and stopped with *"wire tag 1 has 0 segments, need feed
  segment 11"*, a geometry-style message that hid the real one. The reader
  now raises the NaN error (naming the current's frequency, wire, NEC
  segment and line), and a currents table ends at its first line that is
  not a row.
* **A sweep that starts (or stops) at or below 0 Hz is refused before NEC
  runs**, naming `FrequencyStart` / `FrequencyStop`: NEC-2 has no solution
  at DC. Such a sweep prints NaN at 0 Hz and finite numbers above it
  (nec2c 1.3.1 on Linux; nec2c and nec2++ on macOS and Windows), so the NaN
  fix above turned it into a whole-run failure that blamed the loads and
  geometry; v1.14.0 showed the other points with the 0 Hz one silently
  missing. A negative start is worse: nec2c 1.3.1 ran on with no output
  until it was killed after 124 s, and nec2++ 2.3.4 was still running when
  stopped at 30 s. In v1.14.0 nothing in EMStudio could stop it (no NEC-2
  time limit ever fired, and Cancel did not stop the solver); without this
  refusal, only the 4-hour limit or Cancel would end it now.
  A NaN at 0 Hz in output from elsewhere gets 0 Hz advice, not loads and
  geometry.
* **Older Windows builds spell NaN differently; those spellings now count
  as NaN.** The legacy Microsoft C
  runtime (older MinGW builds, MSVC before 2015) prints `1.#QNAN0E+000`,
  `-1.#IND00E+000` and `1.#INF00E+000`. The reader split the first two into
  two numbers each and read the row as a FINITE Zin of 1 + j0 or −1 + j0 —
  the same silent wrong number — because a row with MORE than nine values
  was accepted. Both are fixed: those spellings are refused as NaN /
  infinite, and a row must hold exactly as many values as NEC prints. Not
  measured from a real binary: the one-click nec2++ prints `NAN`, but
  EMStudio also runs a `nec2c` or `nec2` found on PATH, so a user's own
  older Windows build would have been read.
* **The segment in the message is NEC's own number**, counted over every
  wire in the model, and the message now says so. It used to read "wire
  (tag) 2, segment 32" for a NaN on the second of two 21-segment wires, a
  segment that wire does not have.

### What can change for an existing document (the NaN fix)

* A run that used to show the wrong one-point sweep now stops with the
  error above.
* A sweep that starts or stops at or below 0 Hz is now refused before NEC-2
  runs. v1.14.0 ran a sweep from 0 Hz and showed every point but 0 Hz,
  without a word; from a negative start it ran on with nothing to stop it. No
  shipped example or template sweeps from 0 Hz (all 19 examples checked;
  the Analysis default is 100 MHz).
* The Antenna Isolation Matrix and the Pro array chain, on a model NEC
  cannot solve, stop with the NaN error instead of "wire tag 1 has 0
  segments, need feed segment 11".
* Unchanged for every model NEC can solve, measured: v1.14.0's reader and
  this one were both run over every NEC output file on disk — 5,909
  distinct files, 1,738 of them from nec2++ — through all four readers
  (impedance, multi-port, currents at one frequency, currents at every
  frequency). They agree on every file except the ten that hold a NaN.
  Every impedance row in those files holds exactly nine values and every
  currents row eight, so the exact-count rule refuses nothing real.

### Validation (the NaN fix)

* New FAST gate **`nec2_parser_nonfinite`** — real nec2c and nec2++ output as
  fixtures (`tests/validation/data/nec2_parser_nonfinite/`, the decks beside
  them), so it needs no solver and runs in CI. **82 checks.** Both impedance
  readers refuse the six NaN files (one and two ports, both engines, a NaN
  on the second wire, a sweep NaN at its 0 Hz start only) naming the first
  bad frequency, the wire, NEC's segment, the line and the advice that fits;
  a bad row is refused anywhere — at the middle frequency, on the second
  port, infinite, short or over-wide, and in every NaN / infinity spelling of
  glibc, the Windows UCRT and the legacy msvcrt (19); an empty table is
  caught by each of its three guards; good files read exactly the printed
  values (one port on both engines, two ports tag-keyed on both); card
  echoes and headings are never rows; both currents readers refuse every NaN
  file, read the good files the right way round, and give the feed
  segment's current equal to the one the impedance table prints; and the
  writer refuses a 0 Hz sweep first, before it reads anything else of the
  model. The line-ending checks are in their own entry below.
* **Mutation-tested twice.** 2026-10-18: 26 mutations (23 in the parser, 2 in
  the fixtures, 1 in the gate), all caught by named checks (none by a
  crash), and each of the 38 checks of that version failed by at least one.
  That run found two holes in the first version, both fixed: a deleted row
  let the reader run on into the currents table, whose rows also start with
  two integers; and the next-frequency / end-of-file guards were unreachable
  from real output until cut-off cases were added. Record in
  `build-logs/nec2pp-lumped-load-2026-10-18/`. 2026-10-25, on the final
  tree: 58 mutations (the parser, the writer, the exporter, the manifest,
  `.gitattributes`, the gate's own reader and wiring, the fixtures, and
  every break a reviewer had shown to pass the earlier gate) plus one in
  gui_smoke — all 59 caught by named checks, none by a crash, and every
  check this round added failed by at least one. Record in
  `build-logs/nec2-nan-parser-review-2026-10-20/review-round/`.
* **One adversarial review round, three reviewers** (the engine against
  nec2c and nec2++ on Linux and macOS, gate honesty, docs). Upheld and fixed:
  the currents reader's old shape, the 0 Hz sweep and its wrong advice, the
  legacy-msvcrt NaN read as a finite number, and the segment named as the
  wire's own (above); five gate gaps — every NaN the gate fed sat in the
  first row of the first frequency, so readers that skipped a bad row after
  the first port or the first frequency passed 42/42, a `.gitattributes`
  deeper in the tree or a renamed fixture folder let git store the fixtures
  as LF with the gate green, a `[rename]` of `.gitattributes` passed, and an
  emptied fixture crashed the gate instead of failing a named check; the
  exporter publishing `.gitattributes` without refusing a rule that names an
  unpublished file; and overclaims in these notes (the array chain, the
  "What can change" scope, the reader's controls). A reviewer's sweep of
  7,118 NEC output files on disk found no file NEC solved that the readers
  refuse.
* FAST battery green (56 gates); all 12 NEC-2 solver gates green on nec2c
  1.3.1 (224 checks, none skipped); smoke green under python3 and FreeCAD
  0.21.2 (2026-10-18). The final check across the four NEC-2 / solver
  changes (2026-10-19) then ran smoke under 1.1.4, and gui_smoke 46/46 on
  0.21.2 and 1.1.4.
* **After the review round** (2026-10-25, on the final tree):
  * **Linux:** the gate 82/82 under python3, FreeCAD 0.21.2 and the 1.1.4
    AppImage; the rest of the FAST battery as before this change; smoke
    green under python3 and 0.21.2;
    gui_smoke 48/48 on 0.21.2 (offscreen). The 14 SOLVER-tier NEC gates
    on nec2c 1.3.1: 447 checks, 0 failures, identical gate by gate to the
    same gates before the review round.
  * **Windows** (the VM; Python 3.14, FreeCAD 1.1.3, nec2++ 2.3.4 from the
    one-click install, its hash matching the pin), on a checkout made the
    way the VM's clones are, so the nec2c files arrive with CRLF line
    endings: the gate 82/82 under Python and under FreeCAD; smoke green.
    nec2++ re-run live through EMStudio's own command line and readers: the
    0 Hz deck prints NaN at 0 Hz only and is refused at 0 Hz by all three
    readers; the second-wire deck is refused naming tag 2, NEC segment 32;
    the two-port deck reads byte-identical to its fixture; the
    negative-start deck was still running at 30 s. The 14 SOLVER-tier NEC
    gates on nec2++, before and after the review round: identical gate by
    gate. Eight pass (145 checks); six do not, the same way on both sides
    and for reasons outside this change — three need `nec2c` by name, one
    stops at nec2++'s refusal of a wire ending on another's interior,
    `nec2_connection_check` expects nec2c's exit codes (23 of 143), and
    `lumped_load_nec2`'s parallel 200 nH || 1 pF case is 24.4 ohm off,
    6.26 times the gate's own tolerance for that case (a check tolerance,
    not a component's): nec2++'s 14.55 ppm frequency offset, as predicted
    on 2026-10-18 and now measured. Three of the six — `lumped_load_nec2`,
    `wire_junction_nec2` and `nec2_connection_check` — pass on nec2++ since
    *the three NEC-2 solver gates run, and pass, on nec2++* below.
  * **Not run:** gui_smoke under 1.1.4 (it draws on the live display); the
    FAST battery on the VM; the SOLVER tier beyond the NEC gates.
  * **macOS** (the build host): the gate 82/82 under FreeCAD 1.1.4, in a
    plain copy and in a git work tree (where check 6.2 asks git too).

### Fixed — the public repository now stores the nec2++ test files as nec2++ wrote them

* The NaN fix's gate (`nec2_parser_nonfinite`) reads real nec2++ output
  captured on Windows (four files since its review round), and says they
  are kept "CRLF as nec2++ writes it". `.gitattributes` marks them `-text`,
  so git stores them byte for byte. But `.gitattributes` was not in the
  free export's manifest. Measured on a scratch export stored the way the
  public repo stores files (`core.autocrlf=input`): the export copied the
  bytes exactly, then git turned the three files that existed then into LF on
  `git add`, a checkout held the LF copies, and **the gate still passed,
  38/38**, because it reads in text mode. The files are new since v1.14.0,
  so no release carried them; v1.15.0 would have been the first.
* `.gitattributes` is now exported. Measured the same way after the change,
  the nec2++ files are stored with their CRLF and a checkout holds them byte
  for byte. `.gitattributes` names only those public test files.
* The export now refuses, and writes nothing, when `.gitattributes` is
  tracked but would not be published, when the manifest renames it, when
  another `.gitattributes` sits deeper in the tree (git lets it override
  the root file for the files under it), or when one of its rules matches a
  file the export does not publish, or no file at all (every line of it is
  public).
* The gate checks this itself, in five checks:
  * the nec2++ files' bytes are CRLF on every line;
  * `.gitattributes` keeps them out of line-ending conversion. A small
    reader answers that, after first getting its 22 controls right: 16
    answered as git does (`git check-attr` agrees on all 16), and 6 pattern
    forms it does not parse, which it must refuse rather than guess. In a
    git work tree — every clone, and the free repo's CI — `git check-attr`
    is asked as well and must agree;
  * no `.gitattributes` exists below the root;
  * the export carries the file, as itself. In the private source tree,
    the exporter's own check must refuse each of the problems above. In the
    free tree the file must be there.

### What can change for an existing document (the test files' line endings)

Nothing. This entry changes how the free repository stores test files, the
exporter's checks and the gate; no product code.

### Validation (the test files' line endings)

* **Before and after, on a scratch export** stored the way the public repo
  stores files. Before: no `.gitattributes`, three "CRLF will be replaced
  by LF" warnings, and an LF checkout on which the gate passed 38/38. After
  (the final tree, 557 files exported): no warnings, the four nec2++ files
  stored `-text` with CRLF, and the gate 82/82 inside that repo (asking git)
  and in a plain checkout of it. The same result came from staging the
  files before `.gitattributes`. Given the old manifest, the exporter now
  refuses and writes nothing.
* **Windows (the VM).** The repository was stored and checked out the way
  the VM's clones are (`core.autocrlf=true`, from git's system config
  there). The four nec2++ files arrived byte-identical; the nec2c files and
  the decks were checked out with CRLF, a variant Linux never reads; `git
  check-attr` said `unset` for all four. The gate passed 82/82 there under
  Windows Python 3.14 and under FreeCAD 1.1.3. (Before the review round the
  gate as it stood then passed 38/38 and 42/42 on the same kind of
  checkout, 2026-10-21.)
* **macOS** (the build host): 82/82 under FreeCAD 1.1.4, in a plain copy
  and in a git work tree. (2026-10-21, before the review round: the four
  line-ending checks also passed under the system Python 3.9.6, which has
  no `tomllib`, so the exporter's fallback manifest reader was used.)
* **Linux:** see the NaN fix's Validation above.
* **Mutations:** the 33 of 2026-10-21 on these checks (7 in the product, 17
  in the gate's reader and byte counter, 3 in its wiring, 3 in the files'
  bytes, 3 inside free-tree checkouts), all caught by named checks; turning
  one nec2++ file into LF failed only the byte check — the 38 checks that
  existed before cannot see it. The review round's 58 on the final tree
  re-ran 14 of them and added the reviewers' breaks (a nested
  `.gitattributes`, a renamed fixture folder, a `[rename]`, a deleted
  manifest, an emptied fixture), all caught.

### Fixed — the three NEC-2 solver gates run, and pass, on nec2++ (the Windows engine)

> On Windows `find_backend("nec2")` gives the NEC-2 gates nec2++ 2.3.4,
> EMStudio's one-click engine, and none of the three gates written for this
> release could pass there. Measured on the Windows VM under FreeCAD 1.1.3,
> before this fix: `lumped_load_nec2` stopped with `ValueError:
> int('ITAG')` after 30 checks (its loading-table reader could not read
> nec2++'s layout), one of them already failed (the lossless L ‖ C load,
> 24.4 Ω off, 6.26 times its tolerance); `wire_junction_nec2` stopped on its
> first deck (nec2++ refuses a wire that ends on another wire's interior,
> which is what that gate is about) with no check run; and
> `nec2_connection_check` failed 23 checks and then stopped with a
> traceback. None of this showed, because the Windows release check runs
> smoke and the FAST tier, and these are SOLVER gates. Nothing in the
> product changed: the gates were wrong about the engine, not the product.

* **nec2++ solves the same model 14.55 ppm higher in frequency.** It takes
  the wavelength from c = 299,795,638 m/s where nec2c uses NEC-2's
  299.8e6, and both keep NEC-2's 2π × 299.8e6 for the load reactance — so
  nec2++'s whole result at f is nec2c's at f × 1.00001455, structure and
  loads alike. Measured: nec2c run at that scaled frequency reproduces
  nec2++'s printed input impedance exactly on all 25 decks of the 10-18
  load probe kit that give a finite answer, bare dipoles included (at f
  itself the two differ by up to 0.28 %). Every resonance — the antenna's
  and a trap's — sits about 15 ppm lower on nec2++ (about 100 Hz at
  7 MHz), and nothing moves relative to anything else. The 2026-10-18
  record called it an offset in the LOADS; that was the only place the
  lumped gate could see it.
* **`lumped_load_nec2`** reads both engines and allows for that shift
  without widening any tolerance:
  * the loading-table reader finds the header and the first row by their
    content (nec2++ prints a blank line after the banner and another after
    the headers), and cuts nec2++'s "LOADED TWICE - IMPEDANCES ADDED" off
    the end of the row it appends it to (nec2c prints it on a line of its
    own), keeping the note either way;
  * its identity subtracts the same engine's bare run, which removes the
    structure's share of the shift and leaves the load's: on nec2++ jωL and
    1/(jωC) come out 14.55 ppm high. The gate evaluates the circuit formula
    at the engine's own ω (×1.00001455 on nec2++), and a check FITS the
    offset from the lossless trap's own residuals on every run: −0.01 ppm
    on nec2c, +14.81 ppm on nec2++ (within 1 ppm of each engine's figure);
    with the other engine's figure the identity misses by 6.2–6.3 times its
    tolerance. A wider tolerance would have passed a wrong L or C too. The
    nec2++ figure is measured for EMStudio's build only; any other nec2++ is
    held to it, and the fit check says so by name if it differs;
  * its own Zin reader (`zin_rows`) takes the rule the product's parser got
    on 2026-10-18, written separately on purpose: a row starts with the
    integer tag and segment, the table ends at its first blank line, and a
    NaN or infinite value is an error naming the frequency. It used to skip
    a NaN row and read the deck's `EN` card echo as Zin = 0 + j0;
  * seven checks read both engines' REAL output files (fixtures, no solver),
    so the layout the machine's engine does not print is read on every run
    too: Zin at three frequencies exactly as printed, a NaN row refused, a
    table with its row cut out NOT read on into the currents table below
    it, and the loading table — one load, two loads on one segment, wire
    conductivity plus a load — with the note where each engine prints it.
    The first of them proves each file IS that engine's output, unchanged:
    its banner names the engine its file name claims, its layout marks are
    that engine's, and its SHA-256 (CRLF read as LF) is pinned. Added in the
    review round: the values those checks pin are the same on both engines,
    so with nec2c's files copied over nec2++'s, a reader that could not read
    nec2++'s appended note passed every one of them (measured);
  * the engine check now also requires the product's own naming of the
    binary (`base.nec2_engine`) to agree with the banner, as the other two
    gates did.
* **`wire_junction_nec2`** and **`nec2_connection_check`** decide per check
  what it means on nec2++, and say so:
  * a deck nec2++ refuses as intersecting (any wire that ends on another's
    interior or crosses it — a T onto a segment boundary included, which
    nec2c joins) is CHECKED as that refusal, against the message the
    product's own nec2++ rule predicts for that very deck;
  * what reads nec2c's tables off such a deck is SKIPPED, each line saying
    why — 17 checks in the junction gate, 1 in the connection check (the
    300-wire deck's table) — and the number of skips is pinned, so a check
    that quietly turns into a skip fails the gate;
  * so the two engines run DIFFERENT checks, not only different counts.
    Compared by name (engine names and numbers masked): the connection
    check runs 327 on both, but on nec2++ 23 of them make nec2++'s own
    claim in place of nec2c's — 12 refused hand decks accept any nec2++
    failure (or its predicted refusal) where nec2c must fail its own way;
    the T, the two booms and the 300-wire deck are nec2++'s refusal where
    nec2c runs them; three Run Solver checks are the refusal before any
    process and the nec2c stand-in; the random sweeps use nec2++'s rule
    and floors; the 250 mm overlap's "answer jumps with the segmentation"
    and the two arcs' "settle" are nec2++'s refusals. The junction gate
    shares 56 checks between the engines; 37 of nec2c's have no
    counterpart on nec2++ — 17 said as skips, the other 20 replaced by 26
    of nec2++'s own;
  * the product path on such a model is checked per engine: for EMStudio's
    measured nec2++ build, Run Solver, the Isolation Matrix and the Pro
    Array Designer refuse it before any solver process, ending in nec2++'s
    own message. In the review round the Array Designer check was found
    blind to the Array Designer's OWN solver job — it imports the job class
    inside the function, so the counter never saw it — and checked less
    than the Isolation Matrix's (no nec2++ message). Both fixed: a product
    mutation that sets up a job before the refusal now fails it (the old
    check stayed green — measured), and so does one that drops nec2++'s
    message;
  * on nec2++ the deck comparisons cover only the decks it can run: 4 of
    the 16 drive decks and 1 of the 3 array verify decks. That verify
    deck's EX voltages are held to the frozen (nec2c) ones at 1e-3, not
    nec2c's 1e-4 — WIDER, because nec2++ solves the model 14.55 ppm away
    (measured 2.3e-4) — and to nec2++'s own solve exactly;
  * the connection check tells each engine's failures by their own words
    (nec2c exits 255 with its reason only in the .out file; nec2++ exits 1
    with it on stderr), and knows two outcomes of nec2++'s own: its
    intersection refusal, and an access-violation crash (0xC0000005) on
    some decks where nec2c loops — 10 decks measured on 10-18; in this
    gate, one hand deck and 4 over-ground sweep decks. On others nec2++
    loops as nec2c does (one hand deck and one random-sweep deck here)
    and only the 30 s timeout stops it: Windows has no memory cap to set.
    Measured on the VM in the review round: each deck nec2++ crashes on
    commits 16.8 GiB (13.4 GiB resident) in about 19 s first, each it never
    finishes 4.9 GiB by the timeout, and every other run stays under 2 MiB —
    so as written the gate needs about 17 GiB of commit (RAM plus page file)
    on Windows. With less, nec2++ stops with its own "Out of Memory" (exit
    1; under a 512 MiB per-process cap, in about 3 s), which the gate now
    reads as "never", as it reads nec2c's memory cap on Linux: under a 3 GiB
    per-process cap (a smaller host, simulated with a Windows Job Object)
    the whole gate stays green, in 57 s instead of about 170 s, and with
    that rule removed it fails by name.
    Its random-deck sweeps judge the product against the engine that ran
    (on nec2++: of the 120 random decks, some of them over ground, 77 run,
    24 refused as intersecting, 18 connection errors, 1 never finishing; of
    the 60 over-ground decks, 28 run, 15 intersecting, 8 connection errors,
    5 geometry errors (below or in the ground), 4 crashes), each with
    floors measured on that engine.
    A second, nec2++-only copy of the geometry-error rule was removed in
    the review round: redundant, and it hid a mutation (nec2++'s failures
    read with nec2c's exit code left every "(geometry)" line green);
  * where a check needs nec2c ITSELF and none exists (Windows), the
    product's half is checked through a stand-in named nec2c instead of
    being skipped: Run Solver does not refuse the T for an engine named
    nec2c (a process starts). Windows stand-ins are `.cmd` files;
  * the frozen pre-feature decks are compared byte for byte except a number
    under 1e-12 m on BOTH sides: the helix decks frozen on Linux differ
    under FreeCAD 1.1.3 on Windows in seven near-zero coordinates
    (1.10134e-16 m against 5.32907e-17 m), nothing else but the first
    point the ground snap is meant to move, and the check line says how many
    such numbers it allowed. Which layer makes the difference (the maths
    library, the OCC build, the compiler) was not isolated; Linux under
    FreeCAD 1.1.4 writes the frozen bytes. A chord vertex really moved is
    still caught (a mutation that let the ground snap pull a curve's chord
    vertex onto the plane failed two deck checks).
* **Each gate pins the size of its own run**, per engine (`EXPECTED_EXECUTED`
  and `EXPECTED_NEC_RUNS` in all three; `EXPECTED_SKIPPED`, and for the free
  tree the Pro checks that become skips, in the junction and connection
  gates), and checks it at the end: a part that stops early, a check added
  without its count or a check turned into a skip goes red. The counts
  then (the line-end loads and the load read-out, above, grow
  `lumped_load_nec2` to 127 executed and 213 runs on both engines):

  | gate | nec2c (Linux) | nec2++ (Windows) |
  |---|---|---|
  | `lumped_load_nec2` | 84 executed, 173 runs | the same |
  | `wire_junction_nec2` | 93 executed, 23 runs | 82 executed + 17 skipped, 23 runs |
  | `nec2_connection_check` | 327 executed, 265 runs | 327 executed + 1 skipped, 263 runs |

  (In the free tree three Array Designer checks of each of the last two are
  skipped, with that reason: 90 + 3 and 324 + 3 on nec2c, 79 + 20 and
  324 + 4 on nec2++.)
* **`capability_counts` now holds CAPABILITIES to those numbers**: for the
  three gates it reads the executed / skipped / run counts the doc quotes
  and compares them with the constants in each gate file (as text, no
  FreeCAD needed) — the run proves the constant, this proves the doc. A
  claim not in the parsed shape, or a constant it cannot read, fails it.
  The handoff docs' counts and the mutation counts stay dated records, not
  gated.
* **Not done:**
  * no product code changed. The 14.55 ppm shift is nec2++'s and stays
    (documented). It is not a load bug: reproducing nec2c on nec2++ would
    mean scaling the FR frequency, not L and C — compensating L and C alone
    would put the loads out of step with the antenna;
  * the junction gate's Report-view echo check and the checks that read
    nec2c's tables are not run on nec2++ — nec2++ runs none of those models
    — and say so;
  * a nec2++ build EMStudio has NOT measured goes down a branch of each
    check of its own (no refusal before the run; nec2++'s own refusal must
    carry the junction notes). It has run only with the measured binary
    under an unregistered hash — which gates the PRODUCT's no-pre-emption
    path (the review round's mutation that drops the notes fails it) — and
    never with a genuinely different nec2++. EMStudio's macOS hint offers a
    necpp build from source: these gates hold its refusal text to 2.3.4's,
    and a POSIX nec2++'s crash (exit 11) or allocation failure (exit 1)
    would read as "other" — expect them red there, not green (not
    measured; no Mac was used);
  * only these three NEC-2 SOLVER gates have been run on nec2++. The others
    that resolve `find_backend("nec2")` — `array_nec2`, `array_taper_nec2`,
    `curved_wire_nec2`, `lpda_nec2`, `pattern_sweep`, `solver_progress`,
    `yagi_nec2` (and the older `dipole_nec2`, `isolation_nec2`,
    `monopole_nec2`) — have not, and nothing here says how they fare on
    Windows, where Run Solver now refuses a T for nec2++ (`rfdf_nec2` has
    since: see *the direction-finding manifold*);
  * on the VM the gates ran by hand through `tests/run_pro_freecad.py`
    with `tests/run_gate.py`, NOT through `run_battery.py --all` (which
    runs them with `freecadcmd` from PATH in the user's own FreeCAD
    home).

### What can change for an existing document (the NEC-2 gates on nec2++)

* **Nothing.** Only test files changed: `tests/validation/lumped_load_nec2.py`,
  `wire_junction_nec2.py`, `nec2_connection_check.py`,
  `capability_counts.py`, comments in `run_battery.py`, a `.gitattributes`
  line keeping the nec2++ fixtures' CRLF (that file is exported, so the
  public repository keeps them byte for byte too), and seven new files in `tests/validation/data/lumped_load_nec2/` (a README and three
  decks' worth of real nec2c and nec2++ output). No deck, result or message
  of the product changed.
* A Windows user who runs these three gates by hand (`python
  tests/run_pro_freecad.py tests/run_gate.py tests/validation/<gate>.py`)
  now gets them green on nec2++ where they crashed or failed before. The
  SOLVER tier through `run_battery.py --all` was not run on Windows.
* `capability_counts` (FAST, Pro-only) now also holds CAPABILITIES' quoted
  run counts for these three gates (updated with this entry).

### Validation (the NEC-2 gates on nec2++)

* **Green on both engines, the same tree.** Linux, nec2c 1.3.1: FreeCAD
  0.21.2 (freecadcmd) and 1.1.4 (the AppImage, console), the counts above,
  identical under both. Windows VM, nec2++ 2.3.4 (EMStudio's one-click
  build, SHA-256 dbac0e68…de1c4) under FreeCAD 1.1.3: the counts above. Both
  engines also in a free-like tree (`emstudio/system` removed; FreeCAD 0.21.2
  on Linux, 1.1.3 on the VM). Every run in an empty, isolated FreeCAD user
  directory, each gate printing the tree it imported.
* **The 14.55 ppm, measured whole-model**: nec2c 1.3.1 on the 27 decks of
  the 10-18 probe kit at f × 299.8e6 / 299,795,638 gives nec2++'s printed
  Zin exactly on all 25 with a finite row (relative difference 0; at f
  itself up to 2.8e-3), bare dipoles included.
* **Mutation-tested: 61 mutations, 60 caught by named checks.**
  First pass 49 (30 on Linux — nec2c, both engines' fixtures,
  `capability_counts`, two in a free-like tree — and 19 on the Windows VM),
  48 caught, 10 of them in the PRODUCT: nec2++'s refusal applied to an
  engine named nec2c; its message naming the wires the other way round, or
  the wrong end's midpoint; Run Solver, the Isolation Matrix (and so the
  Array Designer) judging the model for no engine; the shipped build
  unregistered; a nec2++ known only by its name pre-empted; every chord
  point taken for a drawn vertex (the frozen-deck comparison catches it,
  float-noise allowance and all). The one survivor is explained: the random
  sweep with every end exactly at its hub still refuses and loops (ends of
  mixed segment lengths meeting at one point are the one-sided case
  itself). That pass found two weaknesses in the gates, both fixed:
  `capability_counts` read a skip count it could not parse as zero, and the
  connection check died on a StopIteration, before any named check, when a
  refusal was read as a run.
  The review round added 12, all caught by named checks: on Linux,
  nec2c's fixtures copied over nec2++'s, the same with a reader that
  cannot read nec2++'s note
  (green before this round — re-run on the old tree to show it), one
  unread digit edited in a fixture, and the product naming nec2c an
  unmeasured nec2++; on the VM, the Array Designer setting up a job before
  its refusal (green on the old tree — re-run to show it) or dropping
  nec2++'s message, both gates' I- / I+ columns swapped, nec2++'s failures
  read with nec2c's exit code (now failing the "(geometry)" lines too), a
  timeout read as a finished run, the unmeasured branch with its junction
  notes dropped (both gates), and — the whole connection check under a
  3 GiB per-process cap — the "Out of Memory" rule removed. Every new
  check, and the engine-specific checks named in the record's coverage
  table, failed
  under at least one mutation; checks not in that table were not each
  shown to fail. The branch for a nec2++ EMStudio has NOT measured was also
  run green with the shipped build's hash unregistered (the connection
  check then fails only the one check that must fail: the shipped build is
  a measured one). Record: `build-logs/nec2-gates-on-nec2pp-2026-10-20/`
  (`mutations/mutation-table.md`, `review/`).
* FAST tier as before this change, but for `capability_counts`' 3 new
  checks (the run-count claims), which pass with this entry's CAPABILITIES
  counts (10 of 10 claims, 3 of 3 run-count claims); smoke under python3
  and freecadcmd 0.21.2 the same as before this change (run outside a git
  checkout, where its release-tool check cannot run).
* gui_smoke was not run: no GUI code changed.
* One adversarial review round, three reviewers (engine, gate, docs): every
  finding and what was done with it is in the record's README.

### Fixed — Pro RF Direction Finding: the live manifold's decks get the NEC-2 pre-run checks

* The correlative manifold — **RF Direction Finding ▸ Verify**, and
  `rfdf.manifold_from_nec2` from a script — writes its own NEC-2 decks, one
  per element, and nothing judged them. Two elements in the same place, or
  closer together than the wire radius, ran without an error on nec2c 1.3.1
  and on nec2++ 2.3.4 alike (exit 0), and the manifold was built from the
  result. Element 1's input impedance read **7.2e-11 - j0.00016 ohm** with two
  elements at one point and **0.017 - j2.5 ohm** with two 0.3 mm apart,
  where the same 300 MHz 5-element ring, well spaced, reads 59.2 + j58.4
  (measured on both engines, 2026-10-20).
* **The dialog could do it too.** Its wire radius is a fixed 0.5 mm whatever
  the frequency, so a ring sized in wavelengths closes in on it as the
  frequency rises. Its 16 elements at R = 0.05 lambda are less than one radius
  apart from **11.70 GHz** up (5 elements from 35.2 GHz, 3 from 51.9 GHz;
  larger rings proportionally higher). At 15 GHz element 1 read
  1.2e-05 + j0.23 ohm, and the manifold came back with a "well-conditioned"
  verdict and nothing to warn. Its numbers did not give it away: it decoded
  the ideal steering vector to within 0.16 degrees at the four bearings
  probed, where a valid 16-element ring at 300 MHz is within 0.08. What was
  wrong is the solve under it, which is outside NEC-2's thin-wire model.
  Measured through the call Verify makes, with Verify's arguments; the
  dialog itself was not clicked.
* Now the manifold goes through the checks every other NEC-2 deck the
  product writes gets (`writer.check_connections`): wires in the same place,
  nec2c's connection rule and — when the engine is EMStudio's Windows nec2++
  — its intersection rule. A ring they refuse stops **before any run** with a
  `ConnectionModelError` (a ValueError). Its first paragraph says what an
  element is (E1 to En, in the order the positions are given; in the dialog
  E1 is the element at bearing 0), names the closest two and their spacing,
  and gives the fix that applies: for elements inside the wire radius, the
  radius in wavelengths and a larger ring radius, fewer elements or, from a
  script, a thinner `wire_radius_m`; for elements NEC-2 would join (below),
  its join tolerance; for a ring whose deck figures put elements on top of
  each other far from the origin, move it nearer the origin. The detail
  follows, naming the elements. Nothing is written, and a `workdir` handed in
  is no longer wiped by a refused call (the directory is now made after the
  checks).
* **Elements NEC-2 joins into one conductor are refused too** (found in
  review; scripts only). NEC-2 connects two segment ends that lie within
  1/1000 of a segment's length of each other (|dx| + |dy| + |dz|). Two
  elements closer than that, but further apart than the wire radius, are
  joined at every segment boundary. Every one of those junctions closes, so
  the shared checks pass them: in a document that can mean two wires bonded
  along their length. Both engines ran them, exit 0, as one shorted
  conductor. At 3 MHz, with the second of five elements 2 mm from the first
  (the tolerance is 2.27 mm with 21 segments), element 1 read
  **9.1e-09 - j0.0016 ohm** on nec2c 1.3.1 and on nec2++ 2.3.4; 3 mm apart
  it read 3.58 - j28.8 on both. The manifold now refuses any join between two
  of its elements, whatever the engine. The dialog cannot reach it: its
  closest spacing, 0.0195 lambda, is far outside the tolerance
  (2.3e-5 lambda).
* **On nec2++ only:** two elements exactly one wire radius apart run on
  nec2c, but nec2++ stops on them part-way: "GEOMETRY DATA ERROR -- FIRST
  SEGMENT MIDPOINT OF WIRE #2 (TAG ID #2) INTERSECTS WIRE #1", exit 1 (measured
  on the VM). That is now refused before the run, in the elements' names.
* Inputs the checks and the deck depend on are now refused in words (a
  ValueError) before the engine is looked up: a NaN or infinite position (the
  check would otherwise die inside its own arithmetic: "cannot convert float
  NaN to integer", or "OverflowError: cannot convert float infinity to
  integer"); a zero, negative, NaN or infinite wire radius (with no radius
  there is no conductor to be inside, so two elements at one point passed the
  same-place rule — measured); a NaN or infinite frequency or half-length (an
  infinite half-length used to leave nec2c spinning on "inf" GW cards; an
  infinite frequency wrote "FR … inf" on every deck); and a segment count
  that is not a whole number of at least 1. A count of 0 or -3 wrote GW
  cards with no segments, which nec2c failed on after the workdir was made
  (exit 8 or 252) and which the new checks could not judge — two elements
  at one point passed them; 2.7 was quietly cut to 2.
* The ground snap is called too, as the Isolation Matrix calls it, but it
  changes nothing: the manifold is always in free space (GE 0, no GN card).
* Not changed, and open (see NEXT_SESSION):
  * Elements between one and two wire radii apart are not refused. Their
    conductors overlap, but neither centre line is inside the other
    conductor. At 0.8 mm apart element 1 reads 0.28 - j10.5 ohm on both
    engines. In the dialog this covers the 16-ring at 0.05 lambda from 5.85
    to 11.70 GHz. The shared junction report does detect this band
    (measured: 0.8 and 0.99 mm apart give a note, 1.2 mm none), but its
    words are about wire ends that should join, and Verify does not show
    junction notes.
  * With its 21 segments, the dialog's fixed 0.5 mm radius leaves NEC-2's
    thin-wire guideline (segments at least 8 radii long) above about
    **1.71 GHz**, for every ring. That is computed from the deck, not
    measured against a reference.
  * Verify asks you to approve its N solves first; the refusal comes after
    that prompt, in the "EMStudio — failed" message box (about 3,200
    characters for the dialog's 15 GHz ring).

### What can change for an existing document (the direction-finding manifold)

No document is involved: the manifold is built from the dialog's (or a
script's) numbers. What changes:

* New refusals, before any run: two elements in one place or within one wire
  radius (the dialog reaches it, above); elements NEC-2 would join (scripts);
  elements the deck's six figures write on top of each other far from the
  origin (scripts; seen from 1.1 km out in a review fuzz of 1,500 random
  element sets); and, on EMStudio's measured nec2++, elements exactly one
  radius apart.
* A different exception for a script that catches one: a NaN position and
  a zero, negative or NaN wire radius used to fail as a `SolverError`
  (nec2c exit 255, measured), an infinite half-length left nec2c spinning,
  and a segment count of 0 or -3 failed as a `SolverError` once the run
  started (exit 8 or 252, measured with two elements at one point); each is
  now a `ValueError` raised before the engine is looked up. On nec2++ the
  one-radius ring used to fail as a
  `SolverError` after the run started; it is now a `ConnectionModelError`
  before it, so `except SolverError` no longer catches it. A segment count
  of 2.7 used to run as 2; it is now refused.
* A refused call leaves the caller's `workdir` alone.

Nothing else changes. The decks the checks pass are byte for byte the
pre-change ones. The FAST gate holds that for 47 frozen rings under nec2c's
rules and nec2++'s (94 comparisons, every run). A one-off probe compared them
on real engines as well: every ring both trees built — the live gate's three,
the dialog's N 3-16 at R = 0.05 / 0.25 / 3.0 lambda at 300 MHz, and two edge
cases (0.5 and 0.8 mm apart) — 47 on nec2c (Linux) and 46 on nec2++ (the
VM, where the one-radius ring is refused before and after). The live gate's
twelve existing checks print the same numbers they printed before.

### Validation (the direction-finding manifold)

* `system_rfdf` (FAST, runs in CI): **11 new checks, 40 → 51**, with no
  solver. The backend lookup, the engine's name and the solver are stubbed,
  so CI can gate the refusal. The checks:
  * **47 frozen rings** (the live gate's three; the dialog's N 3-16 at three
    radii; a 0.25-degree grid at 1 GHz; the 16-ring at 10 GHz, 0.585 mm
    apart) write the pre-change decks, under nec2c's rules AND nec2++'s — 94
    of 94 compared. The frozen digests come from the pre-change tree, through
    an independent harness that agrees on all 47. They are taken over the
    deck TEXT: on Windows the decks are written CRLF, so every raw digest
    differed from Linux's on the VM while the text did not.
  * the dialog's 15 GHz ring is refused on both engines' rules, with the
    real `make_workdir` in place and no workdir made, no solver job started;
  * the message's words AND numbers (9.55 mm elements; 0.025 wavelengths at
    15000 MHz);
  * the message's fix follows what is wrong: a ring 654 km out is told to
    move nearer the origin, a 3 MHz pair 2 mm apart to spread beyond the
    2.27 mm join tolerance — neither to thin the wire;
  * the threshold is the caller's wire radius: the 16-ring at 0.05 lambda
    passes at 11.6 GHz (0.504 mm apart) and is refused at 11.8 GHz
    (0.496 mm) — measured first refusal 11.6973 GHz, where the chord equals
    the radius; the 15 GHz ring passes with a 0.1 mm wire, and a well-spaced
    300 MHz ring is refused with a 0.5 m one;
  * a coincident pair is refused, and a workdir holding a file survives the
    refusal;
  * joined elements: 2 mm apart at 3 MHz and 20 mm at 300 kHz are refused,
    3 and 30 mm are built, on both engines' rules — and the shared checks
    alone pass the 2 mm ring;
  * a bad pair anywhere in the list (E5 on E2, E5 on E4, E5 2 mm from E3) is
    found and named;
  * one radius apart: passes on nec2c's rules, refused on nec2++'s, so the
    engine's name provably reaches the check;
  * NaN and infinite positions, and zero, negative, NaN and infinite wire
    radii, refused in words;
  * infinite or NaN frequency and half-length, and segment counts 0, -3,
    2.7 and NaN, refused in words; `nseg = 21.0` still writes the frozen
    decks.
* `rfdf_nec2` (SOLVER, live): **new tier C, 5 new checks, 12 → 17**, green
  on nec2c 1.3.1 (Linux) and on nec2++ 2.3.4 (the VM):
  * the decks the gate's three manifolds RAN match the frozen digests;
  * the dialog's 15 GHz ring, written by the shipped deck writer, runs on
    this engine (exit 0) into a near-short element 1 (|Zin| < 1 ohm), and
    `manifold_from_nec2` refuses it with no workdir made;
  * two elements 2 mm apart at 3 MHz run on this engine (exit 0) into a
    near-short element 1 (9.14e-09 - j0.0016 ohm on nec2c, 9.15e-09 -
    j0.0016 on nec2++), 3 mm apart do not (3.58 - j28.8 on both), and
    `manifold_from_nec2` refuses the 2 mm ring as joined;
  * one radius apart, the product does what this engine's rule says, with
    three outcomes on each side (ran / refused / failed; built / refused
    first / stopped by the engine): on nec2c the deck runs and the manifold
    is built; on EMStudio's measured nec2++ the engine refuses (INTERSECTS)
    and the check refuses first; on an unmeasured nec2++ the product is not
    pre-empted, by design, and is stopped in the engine's own words. A nec2c
    that fails the deck for another reason is a named FAIL (shown with a
    stand-in engine; before the review round it printed "ok").
* **This is also the first run of `rfdf_nec2` on nec2++.** Unchanged, it
  passed **12/12** on the VM (reciprocity worst 0.0007 deg, coupling cost
  1.784 deg worst); with this fix it passes 17/17.
* **Mutations: 39.** The first 18 (13 in the product, 5 in the gates'
  instruments), run on Linux and on the VM: **17 caught by named checks**
  on both; the 18th — deleting the ground-snap call — cannot be caught,
  because the snap does nothing in free space; it is recorded, not hidden.
  The review round's 21 (19 in the product, 2 in the gates), all run on
  Linux (nec2c) and 7 of them again on the VM (nec2++): **21 caught**, each
  by the check aimed at it — among them the check run over only part of the
  element list, a check judged at a fixed 0.5 mm radius, guards weakened to
  NaN-only, wrong numbers in the message, and the element-join rule
  removed. Every new check fails under at least one mutant. The live
  engine-agreement check's measured-nec2++ branch can only fail on nec2++,
  and did on the VM (engine not passed to the check). Two stand-in engines
  (shell wrappers round the real nec2c, Linux) exercise its other
  branches: one that fails the deck for another reason now FAILS the check
  (it printed "ok" before), one named nec2++ that refuses it in nec2++'s
  words now PASSES (it failed before).
* FAST tier as before this change, but for `system_rfdf`'s 11 new checks;
  smoke under python3 and FreeCAD 0.21.2 the same as before this change
  (run outside a git checkout, where its release-tool check cannot run).
  gui_smoke under 0.21.2 (offscreen) passed; it builds the RFDF dialog, but
  does not press Verify.
* **Not run:** smoke or gui_smoke under 1.1.4, macOS, `run_battery --all`.
* ⚠ Reading the log: a grep of `rfdf_nec2`'s output for "FAIL" matches the
  passing check named "FAILURE MODE: …" (the degenerate 4-ring's failure
  mode, pinned). The verdict is the first column ("ok" / "FAIL") and the
  closing line; grep for `^  FAIL`. The gate now says so beside that check.
  Record in `build-logs/rfdf-connection-guard-2026-10-20/`.

### Fixed — a solver's time limit now fires when the solver prints nothing, and Cancel stops the solver

* **No NEC-2 time limit had ever fired.** A run's limit was checked only when
  the solver printed a line, and nec2c and nec2++ print nothing (their results
  go to the output file). So none of the NEC-2 limits — Run Solver's sweep and
  pattern runs, the Element Designer's, the Antenna Isolation Matrix's, RFDF's
  and the Pro Array Designer's — could stop a run. That mattered on
  2026-10-18, when a run that never ends turned up: nec2c 1.3.1 loops forever,
  its memory growing without limit (4 GB in 8.8 s, measured under a cap), on
  a wire end that misses a segment boundary part-way along another wire by
  less than its OWN segment's join tolerance but more than that segment's. Solvers that do print (Elmer,
  Palace, gmsh, FastHenry, openEMS, the source builds) stopped only at the
  first line they printed after the limit. Now the limit is checked on the
  clock: at the limit the solver is terminated, then killed if it is still
  running 5 s later (since the tree-stop entry below: the solver and every
  process below it, and on Windows all at once). The error says
  "nec2c timed out after N s and was stopped".
* **Every NEC-2 run's limit is now 4 hours** (one constant,
  `NEC2_TIMEOUT_S`), replacing figures of 300 to 1200 s that had never been
  enforced. Making those real would have stopped sweeps that finish today:
  measured with nec2c at one frequency, 1000 segments take 0.62 s and 2000
  take 6.0 s, so a 201-point sweep at 2000 segments takes about 20 minutes on
  the reference box and longer on a laptop. ⚠ No limit protects memory from
  the near-miss hang above, which fills RAM long before any limit. Refusing
  that geometry before nec2c starts is the NEC-2 connection check's job (its
  own entry); for anything else that hangs, Cancel (next item) is what stops
  it.
* **Cancel now stops the solver.** Since the first release, the Run Solver
  progress dialog's Cancel (and the one the designers' runs use) closed the
  dialog and printed "canceled by user" while the solver kept running —
  under the box before every solve that says "Cancel stops it". Cancel now
  stops the running solver process, and the run's next step never starts
  (NEC-2's pattern pass after its sweep, the next frequency of an Elmer or
  FastHenry sweep), and the dialog closes for good: it used to come back on
  the next progress tick and sit there until a second Cancel (and a tick
  reaching 100 % could even lose the Cancel). That includes the Elmer 3-D
  path's gmsh meshing step, which ran outside this machinery until its own
  entry below ("Cancel now reaches the Elmer 3-D meshing step"). (A stop
  now also reaches the processes below the solver, such as
  Palace's MPI ranks — see the next entry.)
* **nec2c's own error now reaches the message.** nec2c reports a fatal
  geometry error only in its output file and exits 255, so the user read
  "nec2c exited with code 255" above an empty output tail. A failed or
  timed-out NEC-2 run now quotes the last lines of its `.out` (for example
  "SBF - SEGMENT CONNECTION ERROR FOR SEGMENT 5"), and an empty output tail
  says "(the solver printed nothing)".

### What can change for an existing document (the time-limit fix)

* A NEC-2 run longer than 4 hours is now stopped. Before, nothing could stop
  one.
* A solver that prints is now stopped AT its limit, not at its first line
  after it (Elmer and Palace solves 1 h, FastHenry 1 h, openEMS and the
  source builds 4 h, ElmerGrid and gmsh meshing 10–15 min). A run that
  crossed its limit in a final silent stretch and then finished used to
  succeed; it is now stopped. (The Elmer 3-D path's gmsh call, 15 min, ran
  outside this machinery and always stopped on time; it now runs inside it,
  see its own entry below.)
* A solver that exits while a child it started still holds its output now
  returns its own exit code after a 2 s drain. It used to wait for the child.
* The limit counts monotonic time: a laptop's sleep or a clock change is not
  solver time.
* Cancel stops the run. A cancelled run's result was never shown, so nothing
  else changes.
* Failure messages gain "(the solver printed nothing)" and, for NEC-2, the
  last lines of the `.out`.

### Validation (the time-limit fix)

* New FAST gate **`solver_timeout`** (no solver needed, so it runs in CI).
  Stand-in python processes play the solver: one silent from the start, one
  that prints a line and then nothing, one that ignores SIGTERM, one that
  closes its output and runs on, and one that writes its reason only to a
  report file. Checked: the limit fires on time; the process is really gone
  afterwards; every line reaches the callback, in order, on the caller's
  thread; abort works from another thread and from inside the callback; a
  cancel stops the job in its own scope, refuses the next one, reaches a
  thread pool, and stops nothing outside its scope; and every NEC-2 run and
  every thread pool in the product is wired, read from the source (for the
  pools, until the "five gaps in the tests" fix below, only in modules that
  also named SolverJob). "Gone" is
  an absence test, so each stand-in writes a heartbeat file and the gate
  first requires that heartbeat to be SEEN. Also checked since the review
  round: a solver that exits while its child holds the output returns its
  own code, the output reader stops once the run returns, and a 5 h
  wall-clock jump is not solver time. **32 mutations (29 in the product, 3
  in the gate's own instruments), all caught by named checks on Linux, and
  each of the gate's 64 checks failed by at least one.** The first version
  missed three mutations and had one check that could not fail; all four
  were fixed. The first 29 mutations were also run on macOS (29 caught) and
  Windows (26: the other three need a stand-in that ignores terminate,
  which Windows cannot make, so the gate cannot exercise them there; one
  check is POSIX-only for the same reason).
* **Live, on nec2c 1.3.1:** the real near-miss hang, run through the job
  with a 3 s limit, was stopped at 3.16 s (nec2c exits 15 on SIGTERM) with
  the end of its `.out` in the message. The reverse near-miss's message ends
  with the "SEGMENT CONNECTION ERROR" line.
* `gui_smoke`: new check that presses Cancel in both progress dialogs over a
  silent stand-in. The process stops and the run's next step never starts.
  The stand-in reports progress as real backends do, and the dialog must
  stay closed. It fails with the old `run_gui.py` restored, with the old
  poll order (progress before Cancel), with the generic dialog's Cancel not
  calling it, and with the worker outside the scope.
* **One review round (three reviewers), every upheld finding fixed:** the
  dialog coming back after Cancel; an exited solver whose child held its
  output reported as "timed out"; the output reader queueing a surviving
  child's lines for nobody (6 million in 6 s); the deadline on the wall
  clock; no clean-up for a failure between launch and the read loop; a
  Python 3.8 race in abort; and five doc claims (the hang's geometry, which
  dialog called the hook, the Windows mutations, the gmsh 3-D step, the
  `.out` file's name). The Elmer 3-D gmsh step is fixed in this release:
  see its own entry below.
* `pattern_sweep`'s stand-in for `SolverJob` takes the new `report_file`
  argument (it mirrors the real signature, so the battery caught it).
* On this change's own content (a clean clone, nothing else in it): FAST
  battery 57/0/0, smoke green under python3 and FreeCAD 1.1.4. On the shared
  working tree: smoke green under FreeCAD 0.21.2 too, and gui_smoke green
  under 0.21.2 (offscreen). **Not run:** gui_smoke under 1.1.4 (it draws on
  the live display), the SOLVER tier. Record
  `build-logs/solver-timeout-2026-10-18/` and `-2026-10-19-tree/`.

### Fixed — a designer's Cancel no longer closes the verify document under the stopped run; NEC-2's pattern pass honours a Cancel

* **What was wrong (measured on FreeCAD 0.21.2, with the real designers
  and nec2c).** The Element Designer and the Pro Array Designer build
  their Verify model in a scratch document, and they closed that document
  the moment Cancel was pressed, while the stopped run could still be
  working on it.
  * In 1.14.0, Cancel did not stop the run at all. 10 Cancels on a
    15-element Yagi verify, on the 1.14.0 code: every run went on to its
    end (1.7 to 7.7 s after the click), read the closed document, and
    ended with `ReferenceError: Cannot access attribute 'Label' of deleted
    object`. Nothing showed, because a cancelled run's error is never
    reported.
  * With the time-limit fix above, the same 10 Cancels closed the document
    0.003 to 0.145 s after the click, and the run ended 0.29 to 0.46 s
    after it. In all 10 the stop ended the run before it read the document
    again (each ended "solver run aborted"), so none of them did harm.
  * A Cancel at the start of NEC-2's pattern pass still did. Holding the
    run at that point until the Cancel had been handled, then letting it
    go, the Yagi verify read the closed document twice. First NEC-2's own
    pattern deck: that read failed, and the NEC-2 runner filed the failure
    away as "no pattern" and returned the finished sweep as if nothing had
    happened. Then the Element Designer's own pattern deck, which it
    writes only because the runner returned. Both reads failed with
    `ReferenceError: Cannot access attribute 'FrequencyStart' of deleted
    object`. The Array Designer's verify read it once, re-reading the model
    after its impedance runs (`ReferenceError: … 'Group' of deleted
    object`).

  No crash was seen, because FreeCAD raised an error on each read of the
  closed document. A close that lands DURING a read, rather than before
  it, was not reproduced.
* **The verify document now closes only once the run has ended.**
  `run_gui.run_generic_gui` gains `on_cancel_done`, called once a cancelled
  run has actually returned. Both designers now close their document from
  it, instead of at the click. The wait does not depend on the designer
  window: it carries on if that window is destroyed. Measured the same
  way, 10 Cancels on the same Yagi: the document now closes 0.46 to 0.58 s
  after the click, each time after the run has ended (0.36 to 0.56 s).
* **While a cancelled run winds down, nothing you keep goes into its
  document.** The document now outlives the click, and for that half
  second the designer is usable again, so:
  * Pressing Verify again, or closing the Element Designer, leaves the
    stopped run's document for the run's end to close. Each run closes only
    its own document. It is found by FreeCAD's document id, not its name,
    because FreeCAD gives a closed document's name straight to the next
    new one.
  * The Array Designer now hands FreeCAD's active document back to yours
    as soon as its verify model is built, as the Element Designer always
    has. Before, it did so only when it closed the scratch.
  * *Show in 3-D* in both designers, and the Element Designer's *Accept &
    Generate*, never build into a verify document a run still holds. With
    no other document open, they make a new one, as they already did with
    no document open at all.

  Review measured why, on a first version of this fix that moved the
  close, and the Array Designer's hand-back with it, to the run's end:
  *Show pattern in 3-D view* pressed during the wind-down built the array
  and its pattern into `emstudio_array_verify`, said so, and lost them a
  moment later when the scratch closed. The Element Designer's *Show in
  3-D* did the same with no other document open, and its *Accept &
  Generate* could reach a stopped run's document once Verify had been
  pressed again (shown by the new gui_smoke check with the old test put
  back).
* **NEC-2's pattern pass honours a Cancel.** A Cancel that lands in the
  pattern pass before its solver has finished (at the pattern deck, or
  while the solver runs) now ends the run with "solver run aborted",
  whatever the pass failed with. The runner no longer returns the sweep
  with the abort as its far-field error. So a Yagi or LPDA verify
  cancelled there no longer goes on to the Element Designer's own pattern
  deck. A Cancel that lands after the pattern's solver has finished (while
  its output is read: about 60 ms on a 15-element Yagi, measured in review)
  still returns the whole result. The designer then writes its own deck,
  and that deck's run is refused. This is harmless now, because the
  document stays open until the run ends (measured on the Yagi; the LPDA
  branch has the same code and was not run). A time limit in the pattern
  pass does not end the run: the finished sweep is still returned without
  its pattern, as before.

### What can change for an existing document (designer Cancel)

* Nothing in any document, deck or result.
* After a Cancel in the Element or Array Designer, the scratch verify
  document (`ElementVerify`, `emstudio_array_verify`) stays open until the
  stopped run has ended, then closes. It used to close at once. For a NEC-2
  verify that is about half a second after the click or less: 0.46 to
  0.58 s on the Element Designer's 15-element Yagi (10 Cancels), 0.15 to
  0.37 s on the Array Designer's 4-element verify (4 Cancels; that whole
  verify takes 0.4 s, so a Cancel there mostly reaches a run that has
  already finished). A run whose solver ignores the polite stop
  takes up to the 5 s grace. One stuck in Python is never pulled out from
  under it, and its document stays open until it ends.
* During an Array Designer verify, FreeCAD's active document is now yours,
  not the scratch (with no document of yours open, the scratch is still
  the active one). When the scratch closes, your document is re-activated
  only if the scratch was still the active one.
* *Show in 3-D* (both designers) and *Accept & Generate* (Element Designer)
  make a new document rather than use a verify document a run still holds.
* A Run Solver NEC-2 run cancelled during its pattern pass is no longer
  added to the solve-time history behind the pre-solve estimate. Its sweep
  had finished, so that was one real data point; it is now dropped, like
  every other cancelled run's.
* A script that runs `nec2.run` inside its own `CancelScope` and cancels
  it during the pattern pass now gets `SolverError("solver run aborted")`
  instead of the sweep. A script with no scope is unchanged.
* `run_generic_gui`'s `on_cancel` still runs at the click. The assistant
  uses it to un-grey its input, because Cancel cannot stop an LLM call.

### Validation (designer Cancel)

* `solver_timeout` (FAST) gains 9 checks, on every platform: 146 on Linux,
  145 on macOS (the build host, under FreeCAD 1.1.4), and 130 on Windows
  (121 + 9, worked out, not run: none of the new checks is POSIX-only; the
  VM run under "five gaps in the tests" below measured it: 135 with that
  fix's 5).
  A new section runs the NEC-2 runner itself, with stand-ins only at its
  edges: the solver's command line, the deck writer and the sweep's
  parse. Checked:
  * a Cancel after the sweep, a Cancel while the pattern's solver runs,
    and a Cancel whose pass then fails another way (a read of a deleted
    document object) each end the run with "solver run aborted";
  * the pattern's solver is never started after a Cancel, and one stopped
    while running is gone afterwards;
  * without a Cancel, with no scope or with a scope not cancelled, a
    failing pattern pass still returns the sweep with its reason.

  One more check holds the section to its count of 6. A runner that checks
  the Cancel before the pattern pass even starts, the other honest design,
  passes too (shown with a mutant). ⚠ This section needs numpy (the NEC-2
  runner imports it), unlike the rest of the gate. A python without numpy
  now gets two plain FAILs ("numpy is importable here …" and the count),
  never a pass. The FAST battery's python has numpy (CI installs it), and
  so does FreeCAD. The macOS build host's system python3 has none, so the
  gate runs there through `tests/run_pro_freecad.sh tests/run_gate.py`. On
  the old runner, 3 of the 9 fail, on Linux and on macOS (the three Cancel
  cases).
* `gui_smoke` +1 (47). The real Element Designer (Yagi) and Array
  Designer run their real Verify with nec2c. Each run is held where it
  next reads its document and Cancel is pressed. In the three cases that
  test the wait, the run is let go only 6 s later: past the 5 s grace, so
  a close on a timer cannot pass for one that waits for the run. Every
  close is recorded with whether the run had returned by then. While the
  stopped run is held, the check does what a user could do:
  * Element Designer: *Show in 3-D* with the verify document active,
    Verify again (a second run, itself held), and *Accept & Generate* with
    the first run's document active;
  * Element Designer, a fresh one: you close the verify document, then
    press Verify again, so the new document gets the old one's name;
  * Element Designer, a fresh one: closed and destroyed;
  * Array Designer: *Show in 3-D* with your document active, and again
    with the scratch made active; the designer closed and destroyed; and
    the closed-document case above.

  Required:
  * every document a run reads is open when read (except the one closed
    by hand);
  * each closes exactly once, only after its own run has returned, and
    neither run's end closes the other's;
  * the first Yagi run writes no pattern deck of its own after the Cancel;
  * a stopped run ends "solver run aborted", and the second run succeeds;
  * no document is still held once every run has ended;
  * your document is the active one during the Array run, and closing the
    scratch does not pull it back from where you moved it;
  * nothing *Show in 3-D* or *Accept & Generate* builds lands in a verify
    document;
  * a Yagi verify that succeeds and one that fails each close their
    document (those callbacks changed too).

  The Array part stands down only where `array_dialog.py` is absent (the
  free export), never on an import error. It fails on the old code.
* **Mutation testing: 43 mutations, all caught on Linux** (40 in the
  product, 3 in the gates' own instruments): the 26 of this fix's first
  pass, re-run on the final gates, and 17 added in review. Only each
  mutant's first failure is recorded, so a requirement no mutant reaches
  first is not shown failing on its own: the reads-open check, the
  abort's message and the second run's success are among them. A runner that
  checks the Cancel before the pattern pass even starts, the other honest
  design, is accepted by both gates (146/146). Cutting the 6 s hold back to
  0.5 s lets a close 4.5 s after the Cancel through, so the hold length is
  what catches a timer. One mutation was caught
  by a crash rather than an assertion: the old `run_gui.py` under the new
  dialogs (`unexpected keyword argument 'on_cancel_done'`). The mutations
  include:
  * the runner raising under any scope, always, only for a `SolverError`,
    or with the pass's own error;
  * `on_cancel_done` called at the click, never, on every poll, or on the
    first poll after the Cancel without waiting for the run;
  * a close on a timer instead of the run's end: after 1.5 s or 4.5 s, or
    the run's end OR a 2 s watchdog;
  * the wait not surviving the designer's window;
  * each dialog's old `on_cancel` wiring;
  * the Element Designer forgetting a running verify's document, closing it
    when Verify is pressed again, closing the current document instead of
    its own when a run ends, keeping a finished run's document "held", and
    closing by name alone;
  * its success and error paths leaving the document open;
  * *Show in 3-D* and *Accept & Generate* allowed into a verify document;
  * the Array Designer not handing your document back, re-activating the
    old document whatever you moved to, closing by name alone, and failing
    to import.
* On this fix's final code and docs, the rest of the FAST battery gave the
  same results as before it; only `solver_timeout`'s count moved (137 →
  146).
  * smoke green under python3, FreeCAD 0.21.2 and 1.1.4;
  * `gui_smoke` under FreeCAD 0.21.2 (offscreen) 47/47. The new check
    takes about 36 s on its own, most of it the three 6 s holds;
  * under FreeCAD 0.21.2 with nec2c: `solver_timeout`, `dipole_nec2`,
    `yagi_nec2`, `lpda_nec2`, `monopole_nec2`, `element_designer` (224),
    `wire_junction_nec2`, `pattern_sweep` (89), `solver_progress`,
    `isolation_nec2`, `array_nec2` and `system_match_nec2` all green;
  * `solver_timeout` on macOS (the build host, FreeCAD 1.1.4) 145/145;
  * FreeCAD 1.1.4 on Linux and macOS gives every document a Uid and
    reuses a closed document's name, as 0.21.2 does (probed).

  **Not run:** gui_smoke under 1.1.4 (it draws on the live display);
  Windows; an exported free tree; the patch/IFA/PIFA verify (openEMS),
  which gets the same close-after-the-run wiring. Its runner was read, not
  run: it has no `except` around its solver runs, so it does not swallow an
  abort. Record `build-logs/designer-cancel-doc-close-2026-10-20/`.

### Fixed — a stop now ends the solver's whole process tree (Palace's MPI ranks included)

* **What was wrong (measured on Linux, macOS and Windows).** Cancel, a time
  limit and an abort stopped only the process EMStudio started. Palace's
  `palace -np N` is a bash script that does not `exec`: it starts mpirun,
  which starts the ranks. Stopping the script left mpirun and every rank
  computing after the stop: a tree printing nothing ran to the end of the
  solve; one that prints died at its next output after EMStudio had closed
  the pipe (3-6 s in a test with ranks printing every 50 ms). Measured with
  stand-in ranks, not a real Palace solve. The same was true of any launcher
  that starts the real program as a child — Solver Setup's source builds
  run every step as `bash -c`, so Abort left make, cmake or git running.
* **Now** the stop lists the solver and every process below it before
  sending anything — once a launcher dies, its children are re-parented and
  can no longer be found from it — asks them all to stop (SIGTERM), waits up
  to 5 s for the WHOLE tree to exit, and ends whatever is left (SIGKILL). The
  tree is read again every 0.1 s while it waits, so a child started during
  the stop by a process still running is caught too. Linux reads `/proc`;
  macOS asks `ps`; Windows runs `taskkill /F /T`, which ends the tree at
  once.
* **Why not a process group (the obvious design), measured:** Open MPI puts
  EVERY RANK IN A PROCESS GROUP OF ITS OWN (4.1.6 on Linux, 5.0.9 on macOS),
  so a group kill reaches the script and mpirun but no rank. The ranks then
  die only if mpirun lives long enough to stop them itself (about 1 s on
  Linux); a kill in that second leaves them running.
* **Why the solver is not moved into a session of its own** (which would
  catch them): FreeCAD dies outright on Ctrl-C, on `timeout`'s SIGTERM and
  when its terminal closes, running no clean-up at all (measured: freecadcmd
  0.21.2 and the 1.1.4 AppImage's `--console`). Today those signals reach
  the solver too on Linux and macOS, because it shares FreeCAD's process
  group; in a session of its own it would run on. The launch is unchanged
  (AJ's call).
* On Windows `taskkill /T` follows parent ids, which Windows recycles; it
  checks creation times and left an unrelated process alone in a test made
  to trap it (2 of 2).
* **Solver Setup:** closing the setup wizard during a source build (it also
  closes when FreeCAD quits) and answering "abort it?" with Yes now waits
  for the build to stop — up to 7 s — instead of returning at once. Abort
  only asks the build's worker thread to stop the tree, and a FreeCAD that
  quit within 0.2 s of the Yes took that thread with it before it had sent
  anything (found by the review round; 2 of 2 before the wait, 0 of 2
  after).
* What a stop still cannot reach: a process whose parent exits before the
  stop has read it — on Linux and macOS it is re-parented away; on Windows
  `taskkill /T` no longer finds it below the solver. That includes, narrowly,
  a child forked during the ~40 ms table read by a launcher that then dies
  of the SIGTERM (reproduced by timing a fork into the read; 0 of 28 real
  bash → mpirun trees). And a program that detaches itself (a double fork).
  The OpenFOAM runner stops its steps by its own route; its related gap is
  fixed in its own entry below.

### What can change for an existing document (the tree stop)

* A stopped Palace run's MPI ranks now stop with it, instead of running on
  after the stop (see above).
* A stopped Palace run returns a little later — mpirun finishes stopping
  its ranks first (a real `mpirun -n 2` with a 4 s limit returned at
  5.13 s) — and up to 5 s later when anything below the solver ignores
  SIGTERM (it used to wait only for the solver itself).
* Solver Setup's Abort build, and a build step's 4 h limit, stop the step's
  whole tree (make, cmake, git and the compilers below them).
* Cancel and abort send their first signal up to 0.25 s later: they now ask
  the run loop to stop the tree rather than signalling the solver from the
  button. Signalling it first is what made the children unreachable.
* Unchanged: how a solver starts; a run that finishes by itself (anything it
  leaves behind is not touched); and, on Linux and macOS, Ctrl-C in the
  terminal FreeCAD was started from, which still reaches the solver directly
  (not on Windows, where solvers run without a console, and not an OpenFOAM
  step, which runs in a session of its own).

### Validation (the tree stop)

* `solver_timeout` grows from 64 to **94 checks on Linux (93 macOS, 82
  Windows)**. A stand-in shaped like Palace's tree — a launcher that dies at
  once on SIGTERM; a "mpirun" that ignores it and starts a child when it
  arrives; three "ranks" in process groups of their own, one plain, one
  ignoring SIGTERM, one exiting cleanly 0.4 s after it — must be entirely
  gone after the time limit, abort and Cancel, within the grace + 1 s of
  the stop. The clean-exit rank must be given the time to exit; a process
  BESIDE every solver run in the gate must survive. The walk's parts are
  checked on made-up data (descendants at any depth, a zombie and a
  recycled pid never counted as ours, both table parsers including a
  command name holding ") "), and the REAL stop is run against scripted
  process tables (POSIX): a recycled pid, a reaped solver whose pid is
  recycled with a child, a zombie — none signalled — and a grace that ends
  as soon as the tree has gone.
* **Mutations: 30, all caught where they can run** — Linux 28 of 28 (the
  other two change only the Windows branch), macOS 27 of 28 (the one left
  changes only the Linux `/proc` branch), Windows 13 of 13 (the rest change
  only the POSIX stop), and each of the 30 new checks failed by at least one.
  Among them, the design first proposed — the solver in a session of its
  own, stopped by a process-group kill — passes every older check and fails
  exactly the tree checks: the ranks run on.
* **Gate green** on Linux (python3, FreeCAD 0.21.2 and 1.1.4: 94/94),
  macOS (python 3.9, FreeCAD 1.1.4, and 0.21.2 whose Python 3.8 ran the
  stop: 93/93) and the Windows VM (python 3.14, FreeCAD 1.1.3: 82/82). FAST
  battery 57/0/0, 2,527 checks; smoke green under python3, 0.21.2 and
  1.1.4. **Not run:** gui_smoke (it runs Elmer, held for an Elmer update).
  The VM found a gate bug first: an em-dash in the stand-in script, written
  in Windows' default encoding, made every stand-in a SyntaxError; the
  script is ASCII-only now, asserted, and written as UTF-8.
* **The one review round (three reviewers), every upheld finding fixed:**
  five single edits to the stop passed every live check (now caught by the
  scripted-table checks); no upper bound on a tree stop; the bystander
  started too late for its label; a possible Windows heartbeat race; the
  setup wizard's abort-then-quit; two comments; and doc claims (the
  OpenFOAM runner, Ctrl-C on Windows, the "before" for a tree that prints,
  missing "what can change" items, evidence the record did not hold). The
  first scripted-table version itself HUNG under one mutation instead of
  failing; it runs on a bounded helper thread now, like every other case.
  Not fixed, documented: the fork-during-the-table-read race above.
* **Live:** a real Open MPI 4.1.6 `mpirun -n 2` under a bash launcher, run
  through `SolverJob` and stopped by abort, by a time limit and by Cancel:
  both ranks gone every time. Record `build-logs/solver-tree-kill-2026-10-19/`.

### Fixed — OpenFOAM: Cancel and the time limit stop a parallel step's MPI ranks by design, and leave nothing behind

* **What was wrong (measured).** The OpenFOAM runner stopped a step by
  sending SIGTERM to its process group (the bash that sources OpenFOAM, and
  mpirun), waiting for bash, then SIGKILLing the group. Open MPI starts every
  rank in a process group of its own, so no rank was ever signalled, and
  bash dies at once, so the SIGKILL caught mpirun inside the second it
  spends stopping its ranks. A rank that was not printing then ran on
  (Linux, every trial). Real OpenFOAM ranks did stop, but by accident (Linux,
  8 cancels of a parallel cavity): rank 0 when its next line of output hit
  mpirun's closed pipe, rank 1 when Open MPI noticed mpirun had gone (about
  1 s) — the two causes read from the exit codes of 2 of those cancels. On
  Linux each cancel also left an Open MPI session directory in `/tmp` and
  two shared-memory files in `/dev/shm` (the second kind stay until deleted
  or the machine restarts). On macOS (Open MPI 5) a silent stand-in's ranks
  were stopped by mpirun before the SIGKILL arrived; real OpenFOAM ranks
  there died the same accidental way as on Linux.
* **Now** the stop sends SIGTERM once to every process in the step's
  session — bash, mpirun and each rank, which all keep the session the step
  was started in — waits up to 3 s for the session to empty, and then
  SIGKILLs whatever is left, together with the step's whole process group
  in one call (so a process born at the last moment is caught too).
  Measured on Linux: the ranks are gone within 0.2 s, the step returns once
  mpirun has finished its own clean-up (0.2 s, or about 1.1 s when mpirun
  lingers), and nothing is left in `/tmp` or `/dev/shm`. Linux reads
  `/proc`; macOS asks `ps`. If the process list cannot be read, or reads
  empty while the step is plainly still running, the old group stop is used
  — which still stops a serial solver, but not an MPI step's ranks.
* **One SIGTERM, on purpose.** Open MPI 4.1.6's mpirun, sent one, stopped
  ranks that ignore SIGTERM itself (2.2 s); sent a second, it quit within
  half a second and left them running.
* **Who could hit it:** no dialog runs OpenFOAM in parallel yet — every CFD
  case runs on one core — so this reached only a direct
  `run_chain(ranks=N)` call. It is ready for the day a dialog offers ranks.
* **Windows unchanged:** `taskkill /T` natively. On the WSL route the step
  is still also stopped with `pkill -f <first word of the step>` inside the
  distro — for a parallel step `mpirun`, which matches any command line
  there that mentions mpirun, the step's own bash included. It sends
  SIGTERM only, so mpirun's own clean-up should stop the ranks; not measured
  on WSL.

### What can change for an existing document (the OpenFOAM stop)

* Nothing a dialog does today. A parallel step's Cancel or time limit can
  return up to about 1 s later than before, because it now lets mpirun
  finish its own clean-up instead of killing it mid-way; ranks that ignore
  SIGTERM are stopped by mpirun at about 2 s, or by the SIGKILL at 3 s.
* A serial step's solver now gets up to 3 s to exit after SIGTERM, where it
  was SIGKILLed almost at once. OpenFOAM's solvers do not catch SIGTERM, so
  they exit at once, as before.

### Validation (the OpenFOAM stop)

* `openfoam_runner_cancel` grows from 8 to **34 checks on Linux (31 on
  macOS; three are about the Linux-only `/proc` reader)**, about 28 s. The
  Windows run still reports "not run" (exit 3), as before. The new legs
  drive the real parallel path (`decomposePar` → `mpirun -np 2 fakeFoam
  -parallel` → `reconstructPar`) against a stand-in shaped like Open MPI —
  every rank in a process group of its own inside the step's session, and a
  launcher that takes 0.5 s over its clean-up and starts a helper process
  when it is told to stop — so they run where no MPI is installed. They
  require: no rank left running after Cancel or the time limit; ranks
  abandoned by their launcher stopped by the stop's OWN SIGTERM, inside the
  grace; abandoned ranks that ignore SIGTERM SIGKILLed; exactly one SIGTERM
  to mpirun; the helper born during the stop stopped too; a step still
  forking at the deadline leaving nothing in its session; the group stop
  used when the process list cannot be read, or reads empty while the step
  runs (serial steps — the fallback cannot reach ranks); the last list
  SIGKILLed at once when the process list is lost half-way; no zombie
  counted as running; and the `/proc` and `ps` readers agreeing. Positive
  controls prove the stand-in really has Open MPI's layout, that its ranks
  were running when the stop came, and that the ignoring ranks and the
  forking step really outlived SIGTERM. Where a real `mpirun` is on the PATH
  it gets a leg of its own (Open MPI 4.1.6 here, 5.0.9 on the Mac); where
  none is, the gate says so, and ranks that started but were not seen
  running are a failure, not "not run".
* **27 mutations, all caught on Linux; each of the 26 new checks fails under
  at least one of them.** The `_kill_job` from before this fix, as a
  mutation, fails 10 checks on Linux. On macOS 24 of the 27 are caught; the
  other three cannot fail there: two break the `/proc` reader, which macOS
  does not have, and the third removes the zombie filter from the `ps`
  reader — on macOS `getsid` already refuses a zombie (on Linux it does
  not, and there that mutation is caught).
* **The one review round (three reviewers)** upheld, and this entry fixes:
  the final SIGKILL missed children forked after the last read of the
  process list (now the group too); an empty read was believed while the
  step's bash was still running, so nothing was signalled (now the group
  stop); no check proved the ranks get the stop's own SIGTERM (a mutant
  signalling only bash's group passed); the real-mpirun leg mistook
  MPICH-style ranks for "not run"; one check never confirmed its patched
  scan was used; and several claims in this entry and the code comments
  went further than the measurements.
* Green, on the final code: Linux python3, the FAST battery (57/0/0, 2,545
  checks on the shared tree), and FreeCAD 1.1.4 through `run_gate`
  (stand-ins under the system python with the AppImage's environment
  cleaned); macOS python 3.9 with real Open MPI 5.0.9 (twice). Smoke green
  under python3, FreeCAD 0.21.2 and 1.1.4. Not run: the gate under FreeCAD
  on the Mac, Windows (unchanged), gui_smoke (no dialog changed).
* **Live, real solver, shipped code:** a parallel ESI v2512 cavity
  cancelled 6 times — 4 through `run_chain(ranks=2)`, counted for `/tmp`
  session directories (none left), and 2 started through the runner's own
  command line with each rank wrapped to watch it, counted for `/dev/shm`
  files (none left; each stop 0.17 s). No rank was left running in any of
  the 6. Record `build-logs/openfoam-rank-kill-2026-10-19/`.

### Fixed — OpenFOAM: a solve no longer outlives the FreeCAD that started it

* **What was wrong (measured on Linux and macOS).** Each OpenFOAM step runs
  in a session of its own — that is what lets Cancel reach MPI ranks — so
  nothing that ended FreeCAD reached the step. Ctrl-C or `timeout` in the
  terminal FreeCAD was started from, closing that terminal, a `kill -9` or a
  crash: the step ran on in all 40 cases measured (FreeCAD 0.21.2 and 1.1.4,
  serial and MPI, both OSes), and a CFD solve would have run for hours with
  nobody left to read its answer. Ctrl-C under `freecadcmd` was a second
  gap: FreeCAD's Python raised KeyboardInterrupt inside the runner's wait,
  and the runner let it through without stopping the step.
* **Now**, two things. Any exception leaving the runner's wait — Ctrl-C's
  included — stops the step first and then carries on unchanged. And each
  step's shell watches FreeCAD through a pipe that only FreeCAD holds open:
  however FreeCAD ends, the system closes it, and the step's watcher stops
  the step at once (SIGTERM to its process group, which mpirun answers by
  stopping its own ranks; SIGKILL 10 s later for anything in that group
  that ignored it — MPI ranks sit in groups of their own, so for them it
  rests on mpirun).
  The watcher is one idle shell and one `cat` waiting on that pipe — no
  polling. (`cat`, not the shell's own `read`: hardened machines give every
  login shell a read timeout, `TMOUT`, which would have made the watcher
  kill a healthy solve at the timeout.)
  Measured with the shipped code, FreeCAD run as `freecadcmd`: the step was
  gone 4 s after FreeCAD died in 20 of 20 cases on Linux and 20 of 20 on
  macOS. In the GUI the solve runs on a background thread, where Ctrl-C
  raises nothing; there the watcher is what stops it when FreeCAD goes —
  the same pipe, not measured in the GUI.
* **Windows unchanged** (native and WSL): no watcher — the step's script is
  byte for byte what it was — and the exception clean-up is Linux and macOS
  only, so on Windows an exception leaving the wait behaves as before. Not
  measured there; the gate does not run on Windows.
* After a Ctrl-C mid-solve, `freecadcmd` itself was still running 15 s
  later, before this fix and after it (a script that simply raises the same
  interrupt exits at once); the solve is already stopped by then.
  FreeCAD's own behaviour — not investigated further.

### What can change for an existing document (FreeCAD stopping mid-solve)

* A CFD solve now stops when FreeCAD stops, however that happens; it used to
  run to its end with nothing to read its results. A solve cannot be left
  running on purpose after closing FreeCAD.
* Each step runs one more tiny shell process, idle until FreeCAD goes away.

### Validation (FreeCAD stopping mid-solve)

* `openfoam_runner_cancel` grows from 34 to **48 checks on Linux (45 on
  macOS)**, about 45 s. A plain-python parent runs the chain and is
  SIGKILLed mid-step — a serial step, an MPI step, and a step that ignores
  SIGTERM (its watcher's SIGKILL gap shortened to 2 s) — and the step must
  be gone within seconds; a Ctrl-C raised inside the wait must stop the
  step and its ranks (their launcher abandons them, so only the runner's
  own stop can reach them) and still reach the caller — for SystemExit as
  well as KeyboardInterrupt, and for an interrupt landing inside the launch
  itself; a finished step must leave nothing behind, its watcher included,
  and no file descriptor open; a failing step must still read as failed; a
  shell with `readonly TMOUT=1` must still run a step to its end; a process
  started with stdin, stdout and stderr closed must still run one; running
  out of file descriptors must come back as a failed step, not an
  exception; a watcher whose `cat` is killed by a signal must do nothing;
  and the shipped SIGTERM-to-SIGKILL gap must outlast mpirun's clean-up.
  The two fallback checks now use a child that ignores SIGTERM and require
  the stop to be prompt — without that, the watcher's later clean-up hid a
  fallback that did nothing.
* **The one review round (three reviewers)** upheld, and this entry fixes:
  the shell's read timeout (`TMOUT`) killing healthy solves; a process
  started with its standard streams closed having every step stopped at
  once (the pipe landed on fds 0-2); an interrupt inside the launch itself
  leaving the step running and the pipe open, and running out of file
  descriptors raising instead of failing the step; the clean-up reaching
  Windows, unmeasured, against this change's scope; and five gate gaps —
  the shipped SIGKILL gap never tested, the fallback's SIGKILL half never
  tested, no check that the pipe is closed, SystemExit never raised, and
  the CHANGELOG's own Windows and SIGKILL wording.
* **52 mutations of the runner and the gate, all caught on Linux; each new
  check fails under at least one of them.** On macOS 49 of the 52 are
  caught; the three left cannot fail there — two break the Linux-only
  `/proc` reader, and one removes a filter macOS makes redundant. Earlier
  runs let four through, each answered with a sharper check: the fallback
  stop disabled, an empty process list believed and the exception clean-up
  removed (all three hidden by the watcher's own later clean-up), and a
  fallback child that quietly stopped ignoring SIGTERM.
* Green on the final code: the FAST battery (57/0/0, 2,585 checks), smoke
  under python3, FreeCAD 0.21.2 and 1.1.4, the gate under FreeCAD 1.1.4
  through `run_gate`, and twice on macOS. Not run: Windows (unchanged).
* Live, real FreeCAD: `build-logs/openfoam-step-outlives-freecad-2026-10-19/`
  (before: 40 of 40 ran on; after, with the final code: 20 of 20 stopped on
  each OS).

### Fixed — Cancel now reaches the Elmer 3-D meshing step

* The Elmer 3-D path ran its gmsh meshing outside `SolverJob`, unlike
  ElmerGrid and ElmerSolver in the same run and the other gmsh meshers, so
  the Cancel fix above could not reach it: a Cancel during "Meshing (gmsh)"
  closed the dialog while gmsh ran on to its end (up to 15 minutes), and
  only then did the run stop. gmsh now runs through `SolverJob`: Cancel
  stops it, with anything below it, as it stops every other step. Its
  15-minute limit, which always fired, now stops it the same way and is
  reported like every other step's.
* gmsh's lines reach the Report view as gmsh prints them. They used to
  arrive all at once when it finished.

### What can change for an existing document (the meshing step)

* Nothing in the mesh, the `.geo` or the gmsh command, except that the
  paths in the command are now absolute (gmsh now runs in the run's folder,
  so a relative path to gmsh itself is made absolute too; an absolute one
  is used exactly as written).
* A gmsh failure reads as before: "gmsh failed (exit N):" and what gmsh
  wrote besides its Info lines: its Error and Warning lines and, if it
  crashed, the runtime's last words (such as "std::bad_alloc"). gmsh prints
  its Error line where it happens (near the top, for a model it rejects),
  meshes on, still writes the `.msh`, and exits 1; the message is picked
  out of the run's output so the Info lines after it cannot push it out,
  and a long one is cut in the middle, keeping its head (the Error line)
  and its tail (a crash's last words). On Windows, the colour codes gmsh
  adds when TERM is set are removed.
* A meshing step that reaches 15 minutes now says it "timed out after
  900 s and was stopped", with gmsh's last lines, as every other solver
  step does, instead of Python's "Command '[…]' timed out after 900
  seconds". A gmsh that cannot be started says "could not start <gmsh>: …"
  instead of a bare "No such file or directory".

### Validation (the meshing step)

* `solver_timeout` (FAST) gains 22 checks, on every platform: 116 on Linux,
  115 on macOS, 104 on Windows. A stand-in plays gmsh. Checked: a Cancel
  from another thread stops the meshing step promptly, as "solver run
  aborted", although the stopped stand-in exits 1 (as every stopped
  process does on Windows, and as a failed gmsh does; the run's abort flag
  tells them apart), and the stand-in is gone; gmsh's lines reach the
  caller while it runs; the limit fires on time on a silent gmsh; a
  failure shaped like real gmsh's (its Error line, 100 lines after it, the
  `.msh` written anyway, exit 1) is a `Mesh3DError` quoting the Error line
  alone; a crash (a coloured Error line, 40 warnings, then
  "std::bad_alloc") quotes both ends, colour codes removed; a gmsh that
  cannot start is "could not start"; a good run returns its `.msh` with
  gmsh's command unchanged but for absolute paths (gmsh found by a
  relative path included); the limit is still 15 min; and no module under
  `emstudio/meshing/` starts a process outside `SolverJob` (read from the
  source: the subprocess module in any spelling, the os and asyncio calls
  that start processes, multiprocessing, pty). **28 mutations (26 in the
  product, 2 in the gate's own stand-in), all caught on Linux on the final
  code (this change on top of the tree stop), and each of the 22 new checks
  failed by at least one.**
* Measured on gmsh 4.12.1 first: its stderr holds exactly its Error and
  Warning lines; a `.geo` `Error()` + `Abort` still writes the `.msh` and
  exits 1; the first line arrives 0.04 s after launch; gmsh stops on
  SIGTERM.
* **On Elmer 202610171348 (the build recorded 10-18), before AJ's Elmer
  update:** the five Elmer 3-D gates that mesh through this step, 5/0, 88
  checks, every count as recorded (`coil_inductance_elmer` 13,
  `open_coil_elmer` 48, `solenoid3d_elmer` 7, `team7_elmer` 10,
  `whitney3d_elmer` 10), and `gui_smoke` under FreeCAD 0.21.2 (offscreen)
  green, its Elmer 3-D solenoid solve included. These ran on the first
  version; the review round's fixes (below) change only failure messages
  and a relative gmsh path. **Re-run on the final code
  after AJ's Elmer update (202610182004):** the five gates 5/0, 88 checks,
  every count again as recorded. `gui_smoke` under FreeCAD 0.21.2
  (offscreen) 46/46 on the final code and the new Elmer, its 3-D solenoid
  solve included; then FAST 57/0/0 (2,555 checks) and smoke green under
  python3, FreeCAD 0.21.2 and 1.1.4.
* Before the review fixes: FAST 57/0/0 (2,545 checks); smoke had one red,
  from another change's work in progress (`openfoam/runner.py`), fixed
  there since (the final smoke above is green). The gate on the final code,
  on every platform:
  116/116 on Linux, 115/115 on macOS (the build host, python 3.9.6),
  104/104 on Windows (the VM, python 3.14.3, twice).
* **One review round (three reviewers), every upheld finding fixed:** on
  Windows with TERM set gmsh colours its Error line, which the first
  version's prefix test missed; a crash's own last words (not a gmsh
  message) were dropped; a long quote's cut could drop the top Error line;
  a relative path to gmsh broke once gmsh ran in the work folder; the
  cannot-start path, and a stop told by its exit code on Linux and macOS,
  were untested; the substitution passed other commands through; the
  source scan was narrower than its label; and doc claims (the time limit
  had always fired; "the one" process outside `SolverJob` was not; a line
  count). Record `build-logs/gmsh3d-solverjob-2026-10-19/`.

### Fixed — a solver found by a relative path could not start (Elmer, and every other solver EMStudio finds by path)

* **Solver Setup listed the solver as found, with its version, and every run
  then failed at once** with "could not start elmbin/ElmerGrid: [Errno 2] No
  such file or directory". It happened whenever the solver had been found by a
  RELATIVE path, one that does not start at the top of the disk: an
  `EMSTUDIO_ELMER` (or `EMSTUDIO_NEC2`, `EMSTUDIO_GMSH`, ...) such as
  `elmbin/ElmerSolver`; the solver's path preference written the same way (a
  FreeCAD parameter under `BaseApp/Preferences/Mod/EMStudio`, key `elmer`,
  `nec2`, ..., set in **Tools ▸ Edit parameters**; Solver Setup's new
  **Browse…**, *the path field* below, saves the path its file dialog
  returns, a full one); or a `PATH` entry such as `bin`. Every solver but
  OpenFOAM is started in its run's own folder, and on Linux and macOS a
  relative path is then looked up from that folder, where nothing is. The
  search's file check and Solver Setup's version check both look from the
  folder FreeCAD was started from (its working folder), which is why Solver
  Setup showed the solver as found. Measured on Linux:
  * with `EMSTUDIO_ELMER=elmbin/ElmerSolver` (a folder of links to the
    installed Elmer), the Elmer 3-D and axisymmetric pipelines both stopped
    at ElmerGrid;
  * the real nec2c, found through a relative `EMSTUDIO_NEC2`, a relative
    `PATH` entry or an empty one (a leading `:`, which means "here"), failed
    to start;
  * a stand-in program for each of the six solvers found this way (openEMS,
    NEC-2, FastHenry, Elmer, Palace, gmsh), ElmerGrid found through its own
    `PATH` fallback, and a relative `EMSTUDIO_OPENEMS_PYTHON` (a link to
    Python) each failed to start when started the way every runner starts it,
    from another folder.

  Until now only the Elmer 3-D meshing step made its path absolute (gmsh,
  the change above).
* **Every path the solver search finds is now made absolute**, once, where the
  search is done, so it names the same file from any folder: the preference,
  the `EMSTUDIO_<SOLVER>` variable, a `PATH` hit and the probed install
  folders, for every solver except OpenFOAM (its bashrc is found by its own
  module); and ElmerGrid's `PATH` fallback and `EMSTUDIO_OPENEMS_PYTHON`. On
  Linux and macOS the working folder is joined on as text, with nothing
  tidied, so a path that climbs out of a folder that is a symbolic link
  (`link/../bin/nec2c`) still names the file the search found. (A first
  draft of this fix tidied it, and Solver Setup then showed a file that does
  not exist as found; measured with nec2c.) On Windows the path is completed
  the way Windows itself completes it. With the same relative
  `EMSTUDIO_ELMER` both Elmer pipelines now run to the end, with the same
  numbers as the old code given the absolute path (a coarse 3-D solenoid,
  peak on-axis Bz 5.56864 mT, 5.1 s; an axisymmetric billet at 1 kHz,
  9.62644 mW, 2.4 s). Every nec2c case above now runs and writes the same
  8,132-byte output. The version Solver Setup shows is now read from the same
  absolute path the runs start.
* A bare name with no folder part (`EMSTUDIO_NEC2=nec2c`, the file in the
  folder FreeCAD was started from) is made absolute too. Left bare, a run
  searched `PATH` for that name instead, so it started whichever program of
  that name `PATH` held, or none.
* **The Elmer 3-D meshing step no longer rewrites an absolute gmsh path.**
  Since the change above it tidied gmsh's path with Python's `abspath`, an
  ABSOLUTE one included, so `EMSTUDIO_GMSH=/opt/x/link/../bin/gmsh` (with
  `link` a symbolic link) became a file that does not exist, and every Elmer
  3-D mesh failed with "could not start" (measured with the real gmsh 4.12.1;
  v1.14.0 ran it as given, and this was never in a release). It now uses the
  search's own rule, so the mesh is made (measured).

### What can change for an existing document (relative solver paths)

* Nothing in any document, deck, mesh or result. A solver found by an
  absolute path (every install that apt, brew, the guided installers and the
  Build… buttons make, and every `PATH` entry that starts at the top of the
  disk) is returned exactly as before, character for character, with no
  tidying of `.` or `..`. It starts the same program, and Solver Setup shows
  the same text. The Elmer 3-D meshing step again starts gmsh by exactly that
  path, as v1.14.0 did.
* A solver found by a relative path now starts on Linux and macOS instead of
  failing, and Solver Setup shows its full path: the working folder with the
  relative path joined on as typed, any `..` included.
* On Windows, Python's `PATH` search looks in the folder FreeCAD was started
  from FIRST, and answers with a relative `.\name.exe` even when every `PATH`
  entry is absolute. Python 3.11, the one FreeCAD 1.x bundles, always does
  this (read in its source, not run on Windows). A solver found that way,
  such as FreeCAD's own gmsh when FreeCAD is started from its bin folder, is
  now shown by its full path. The program started should be the same one,
  since Windows finds a relative program from FreeCAD's folder and not from
  the run's. That was not measured: Windows was not run for this fix, and
  whether a relative path started there before is unmeasured too.
* If the folder FreeCAD was started from has since been deleted, a relative
  path given from it is returned as given, as before, so its runs still fail
  with "could not start", and the other solvers are detected as usual. (A
  first draft of this fix raised an error there, which Solver Setup would
  have shown in place of every solver.)
* Not changed: OpenFOAM is found by its own module (`EMSTUDIO_OPENFOAM` and
  its preference name a bashrc). Its runs are not started in the case
  folder: the command reads the bashrc from FreeCAD's working folder and then
  changes into the case, so a relative bashrc is not exposed the same way.
  That is from reading the code, not from a run. Two Windows-only paths of
  the same kind are also unchanged and unmeasured: `EMSTUDIO_OPENEMS_DLL_DIR`,
  which the generated openEMS deck reads in the run's folder (a relative
  value is looked for there and silently skipped), and the FastHenry source
  build's compiler search (`gcc` and `make` from Python's `PATH` search, which
  can answer `.\gcc.exe`).

### Validation (relative solver paths)

* `solver_timeout` (FAST) gains 21 checks: 137 on Linux, 136 on macOS (the
  build host, python 3.9.6; both measured), 121 on Windows (worked out from
  the measured 104 before this fix, not run: four of the new checks are
  POSIX-only; the gate has since run on the VM, see "five gaps in the
  tests" below). A new section of 19 checks puts a stand-in solver at a
  RELATIVE path, from a folder of the gate's own:
  * the preference, `EMSTUDIO_<SOLVER>` for each of the six solvers the
    common search handles, a relative `PATH` entry, a relative probe folder
    and a bare name must each come back as exactly the working folder joined
    on, naming the same file, and each route's version check must be handed
    that path;
  * an absolute path must come back unchanged, character for character,
    through the variable, the preference, `PATH`, a probe folder and
    ElmerGrid's fallback. It is spelled with `.` and, on Linux and macOS,
    with `link/..` after a symbolic link, and the gate first checks that
    tidying it would name a different place;
  * Elmer's two resolvers (ElmerSolver, a symbolic link into a folder with no
    ElmerGrid on Linux and macOS, and ElmerGrid beside the link) must come
    back the same way. So must ElmerGrid's `PATH` fallback through a
    relative, an absolute and an empty entry, and `EMSTUDIO_OPENEMS_PYTHON`;
  * on Linux and macOS also: a relative path that climbs out of a symbolic
    link, a relative path given from a deleted working folder (it must raise
    nothing), and ElmerGrid and ElmerSolver started through `SolverJob` from
    another folder, which must run in it.

  One more check holds that section to its count of 19, so a section that is
  skipped or cut short goes red. Without it, a gate with the whole section
  removed had stayed green at 116. The Elmer 3-D meshing section gains one:
  an absolute gmsh path reaches its job exactly as given. On the old code 15
  of the 21 fail, on Linux and on macOS. The 6 that hold are the four
  absolute-path checks, the deleted-folder one and the count check. On this
  fix's first draft 3 fail: the symbolic-link climb, the deleted folder and
  the meshing step's gmsh path.
  **34 mutations on the final code, on Linux: 33 caught (25 in the product,
  8 in the gate's own instrument), and each of the 21 new checks failed under
  at least one.** The 33 include the six the review round found surviving on
  the first draft (canonicalising instead of completing, tidying an absolute
  `PATH` hit, ElmerGrid's fallback tidying or leaving a bare name bare, a
  version check handed the relative path, and the section not running at
  all). The 34th, which dropped the absolute-path guard, survives on Linux
  and macOS by construction: there the join hands an absolute path back
  unchanged anyway. The guard matters on Windows only, which was not run.
* Measured before the fix, on Linux, with real solvers: the two Elmer
  pipelines with a relative `EMSTUDIO_ELMER`, and nec2c with a relative
  variable, a relative `PATH` entry and an empty one, all gave "could not
  start". So did the Elmer 3-D meshing step with an absolute or a relative
  gmsh path through a symbolic link, and nec2c through a relative
  symbolic-link climb. After: all of them run. The two Elmer runs give the
  old code's absolute-path numbers to every printed digit.
* FAST tier on the final code: all 57 gates pass; only `solver_timeout`'s
  count moved (116 → 137). smoke was green under python3, FreeCAD 0.21.2
  and 1.1.4.
  `gui_smoke` under FreeCAD 0.21.2 (offscreen) 46/46, with its Elmer
  induction, 3-D solenoid and WPT solves. Elmer and NEC-2 gates, real
  solvers, FreeCAD 0.21.2: `induction_elmer` 19, `solenoid3d_elmer` 7,
  `heat_sigma_elmer` 19, `coil_inductance_elmer` 13, `dipole_nec2` 10, all
  green. Record `build-logs/elmer-abs-paths-2026-10-20/`.

### Fixed — openEMS in /opt/openEMS is found, and Solver Setup has a path field for each solver

> Reported in a GitHub issue on EMStudioFree (2026-10-21): openEMS installed
> in the default location `/opt/openEMS`, and "the setup does not detect
> that. Can you add a field, where you can add the path to the installation?"

* **`/opt/openEMS/bin` is searched** (Linux and macOS), after the per-user
  `~/opt/openEMS/bin`, so a box that has both keeps the one it found before.
  It was never searched. Measured with the Linux measuring machine's real openEMS v0.37.0-rc1
  install (built for `~/opt/openEMS`) mounted at `/opt/openEMS` in a private
  namespace, the per-user copy hidden: before, openEMS MISSING and no python;
  after, found at `/opt/openEMS/bin/openEMS` with its python at
  `/opt/openEMS/venv/bin/python`. That is the venv `update_openEMS.sh
  /opt/openEMS --python` makes when no other venv is active during the build;
  upstream's default (`--python-venv-mode auto`) otherwise installs the modules
  into the active venv, and then the openEMS Python row's Browse… (below) is
  the way to point EMStudio at it. No other system folder was added: none has
  been reported or measured.
* **Each Solver Setup row now says where its solver was found.** The Status
  column reads *found via* your saved path, the `EMSTUDIO_<KEY>` variable,
  PATH or a standard folder (the openEMS Python row can also read *venv beside
  openEMS*; an OpenFOAM row on Windows *WSL distro <name>* or *native install*).
  **Every row except OpenFOAM on Windows has Browse… and Clear.** Browse… opens
  Qt's own file dialog, raised in front (the native one can open behind
  FreeCAD's window on Linux), with a Programs (`*.exe *.bat *.cmd`) filter on
  Windows and the solver's own program names on Linux and macOS. It never
  starts inside FreeCAD's AppImage.
* **A pick is checked before anything is saved, and a refused pick saves
  nothing.** It must be a file that can run (execute bit; `.exe`/`.bat`/`.cmd`
  on Windows), not inside FreeCAD's AppImage (its bundled gmsh lives in a
  folder that changes every launch — until the review round such a pick was
  ACCEPTED, measured with the 1.1.4 AppImage's gmsh; saved, it would have been
  gone from the next launch on, the row saying so in every session until
  Clear), and carry a **name Detect itself looks for** (`openEMS`,
  `nec2c`, `ElmerSolver`, …). Then the solver's own version probe runs it — the
  same call Detect makes (`--help` for openEMS, never `--version`, which
  aborts): it must start, answer within 10 s, not crash, not fail to load, and
  its answer must name the solver once the file's own path is cut out of it —
  or, for gmsh only, whose answer never names itself, be a bare version number
  (until the review round any backend got that escape, so a script called
  `openEMS` that printed `1.0` was accepted as openEMS v1.0). The name rule is
  what refuses openEMS's own `sar_calc` (its `--help` prints "SAR calculation
  for openEMS"), `nf2ff` and `ElmerGrid`, before anything runs; its cost is
  that a renamed copy of a real solver (`openEMS-0.37`) is refused too — the
  `EMSTUDIO_<KEY>` variable still takes it. A refusal is said in a message box
  and in the log, in words ("EMStudio runs openEMS (FDTD) as openEMS or
  openEMS.sh or openems, and this file is called sar_calc. Choose the openEMS
  program itself.  Nothing was saved; openEMS (FDTD) is still not found." — or
  "is still found as before" when the row had found one). Checks run off the
  GUI thread.
* **Clear** removes the saved path and searches again.
* **openEMS's Python has its own row** under openEMS, with its own Browse… and
  Clear (saved as the preference `openems_python`). It is checked by running
  the deck's own first lines — the Windows DLL wiring, then numpy, CSXCAD and
  openEMS — under the environment a run gets (a host `PYTHONHOME` removed),
  within 60 s, and only a file named like a python is run at all: the openEMS
  program picked there aborted on `-c` with a core dump (measured). A Windows
  "DLL load failed" refusal now says where a run looks for openEMS's DLLs
  (three folders above that python, or `EMSTUDIO_OPENEMS_DLL_DIR`). Order: the saved
  python, then the `EMSTUDIO_OPENEMS_PYTHON` variable, then a venv beside
  openEMS — the same rule as every row (a saved path beats its variable;
  AJ's call, 2026-10-25).
* **A saved path that is not being used is said on its row** ("Your saved path
  … is not being used: it no longer exists. Clear it, or Browse… to another.").
  Every resolver skips such a path silently and searches on; the dialog used to
  show the other path with no word about the saved one. (On Windows a stray
  `openfoam` entry is named with the way to remove it by hand — Tools ▸ Edit
  parameters… — because that row has no buttons.)
* **OpenFOAM:** on Linux and macOS the field takes the install's `etc/bashrc`
  and saves it only if OpenFOAM's own discovery calls it usable (ESI fork,
  required tools present, a function object that runs) — because a saved
  bashrc replaces the search, a Foundation or defective one would hide a working
  install. **A saved bashrc now also outranks the `EMSTUDIO_OPENFOAM`
  variable**, the order every other solver already had (AJ's call,
  2026-10-25). Until the review round the two competed and the newer won,
  so a pick that passed its check and was
  saved could be ignored in favour of the variable's install while the row said
  "OpenFOAM's own check did not accept it" (measured with a v2412 pick and a
  v2512 variable). On Windows there is no field ("set by its installer"):
  OpenFOAM is found where EMStudio's native or WSL2 installer put it, and the
  resolver reads no bashrc path there; the probe-failed note there now says to
  reinstall with the row's Install… button instead of pointing at the
  `openfoam` preference, which Windows does not read.
* Fixed on the way: a macOS `OpenFOAM-vXXXX.app` bashrc named by the `openfoam`
  preference **or the `EMSTUDIO_OPENFOAM` variable** could never be used (its
  shim carries no version, so it was read as an unknown fork and never probed);
  it now takes the version from the app's name, as discovery's own app search
  always did. The OpenFOAM status note read "is the an unidentified fork"; it
  now reads "is an unidentified fork".
* Solver Setup opens at up to 1400 × 760 (was 760 × 620), the table taller than
  the log, **clamped to the usable area of the screen it opens on** (less
  40 × 60 px for the window frame) — at 1400 × 760 unclamped it would open
  partly off a 1366 × 768 laptop screen, or 1920 × 1080 at Windows' 150 %, with
  the Close button out of reach. A path too long for its cell keeps both ends,
  the full text in its tooltip.
* Detection still never saves a path (an AppImage's bundled tools live under a
  mount point that changes every launch); only a checked Browse… pick is saved.
  That is gated with a solver planted on PATH, so it holds on a box with no
  solvers installed (the CI runner) too.
* **The openEMS run's own "python environment not found" error names the
  field now**, before the variable: "(or choose it in Setup ▸ Detect /
  Install Solvers, row 'openEMS Python' ▸ Browse…, or set
  EMSTUDIO_OPENEMS_PYTHON to a python with the openEMS module)". It named
  only the variable.

### What can change for an existing document (the path field)

* **Nothing in any document.** Detection changes in three cases only:
  1. a box whose openEMS sits in `/opt/openEMS/bin` and is not found earlier
     (saved path, `EMSTUDIO_OPENEMS`, PATH, `~/opt/openEMS/bin`) now finds it,
     and its venv's python with it;
  2. a box with BOTH an `openfoam` preference naming a bashrc AND an
     `EMSTUDIO_OPENFOAM` variable now uses the preference (before: the newer,
     or more complete, of the two);
  3. a macOS `OpenFOAM-vXXXX.app` bashrc named by the `openfoam` preference or
     `EMSTUDIO_OPENFOAM` now resolves as that app's ESI version and is probed
     (before: no version, unknown fork, never usable).
  Nobody has an `openems_python` preference yet, so the openEMS python resolves
  as before until someone uses the field.
* The Status column reads "found via …" instead of "found". On Windows, an
  OpenFOAM install that fails its runtime probe is now told to reinstall with
  the row's Install… button.

### Validation (the path field)

* `solver_versions` (FAST): **49 new checks** (22 → 71 on Linux, under python3
  and under FreeCAD 0.21.2's freecadcmd; the review round's 47 also pass on
  macOS, and the 43 of them that apply on Windows pass there — seven are
  Linux/macOS only: the three `/opt/openEMS` checks, exit 127, the execute
  bit, a signal, an AppImage mount; three are Windows only: 0xC0000135,
  0xC0000005, a file without `.exe`/`.bat`/`.cmd`).
  They cover the `/opt/openEMS` install found with its venv (stand-in files, no
  root); the saved path outranking the variable, PATH and the search; every
  route named for what it is ("your saved path" only for a saved one); a stale
  saved path falling through AND being said; the python preference and its
  order; every refusal rule on stand-in programs that keep the real programs'
  argument contract (the openEMS stand-in answers `--help` and dies on anything
  else, gmsh's answers `--version`): a sibling tool, an impostor, a bare number
  from anything but gmsh, a program inside an AppImage mount, an answer naming
  the solver only by echoing its own path (also in another case on a case-blind
  file system), a loader failure, a crash, a timeout, no execute bit, a folder,
  a missing file; the python check (accepted in the runner's environment; the
  import's own error on a refusal; the DLL remedy on a Windows DLL failure; a
  "python" that exits 0 without the imports; one that never finishes importing;
  the openEMS program refused WITHOUT being run); its deck lines equal to
  writer.py's **in order and in full**; the Windows OpenFOAM row's note; and the
  preference writes (only a passing check is saved, under exactly the key
  find_backend reads; Clear removes it; detection writes nothing **with a
  planted solver found**).
* `openfoam_setup` (FAST): **12 new checks** (66 → 78 on Linux; all 12 pass
  on macOS, the 9 that apply on Windows pass there) — a healthy ESI bashrc
  accepted without touching discovery's cache; the sha1 build, missing tools, the Foundation fork and a non-bashrc refused in
  status_note's words; the macOS app bashrc, through the field's check and
  through `find_openfoam` itself; a saved bashrc outranking `EMSTUDIO_OPENFOAM`
  (and the variable still used when nothing is saved); the probe-failed advice
  per platform.
* **The openEMS python order, after AJ's ruling of 2026-10-25** (the saved
  python first): two checks — the variable first, and the row saying so —
  became four: the saved python outranks `EMSTUDIO_OPENEMS_PYTHON` and the
  row then has no "not being used" note; a saved python that is gone falls
  through to the variable, and the row says it is not used, and why. Three
  mutations aimed at the change (the variable first again, the variable
  never read, the note silenced) are each caught by a named check (Linux;
  the order checks were not run on macOS or Windows).
* **The gate under FreeCAD's own interpreters** (found at the final check):
  under freecadcmd 0.21.2 it failed 6 of the new checks and then stopped on
  an exception, and under the 1.1.4 AppImage it failed 9, because its
  stand-in programs ran on `sys.executable` — FreeCAD itself there — and
  under the AppImage a host Python inherited the AppImage's `PYTHONHOME`
  and died before its first line. The stand-ins now run on a real Python
  with `-E` (Python's own environment variables ignored): 71/71 under
  python3 and under freecadcmd 0.21.2. Under the 1.1.4 AppImage, before the
  python-order change, 68 passed and one failed: the live gmsh check, which
  fails there before this change too (the AppImage's own gmsh 4.15.0
  against the reference table's 4.12.1; the live table is one machine's by
  AJ's earlier ruling, and the battery runs this gate under python3).
  Record `build-logs/solver-path-field-2026-10-20/gate-interp-fix-2026-10-25/`.
* `gui_smoke` **+1** (`_solver_setup_path_field`, the real dialog on the real
  parameter store): it **presses the Browse… and Clear buttons**; a valid pick
  saved and shown, two bad picks refused with a message (found / not-found
  wording) and nothing saved, Clear, the python field, nothing saved by opening
  the dialog with a solver planted on PATH (and that row worded "found via
  PATH"), the opening size inside the screen, Browse… not starting in an
  AppImage mount, and the real Qt file dialog run once (offscreen) — raised,
  activated and returning the pick. 49/49 on FreeCAD 0.21.2 offscreen (Linux),
  and green again after the python-order change.
* **89 mutations, all caught by named checks**: the first round's 49 (39
  against the FAST gates, 10 against the dialog) — re-run against the revised
  gates in the review round, two re-targeted because the fixes rewrote their
  lines, all still caught — and 37 new in the review round (19 FAST + 13 dialog
  on Linux, 5 on the Windows VM — among them the NTSTATUS and program-suffix
  rules behind the three Windows-only checks, which no mutant had reached
  before), and the 3 for the python order (above). Each of the 49 + 3 + 12
  new FAST checks is failed by at least one mutant; the gui check by all 23 aimed at it.
* **Measured on real files (Linux)** — 27 picks as expected: 19 real files on
  the Linux measuring machine (openEMS, `openEMS.sh`, nec2c, ElmerSolver, gmsh, palace, FastHenry,
  the OpenFOAM v2512 bashrc and the openEMS venv python accepted; `sar_calc`,
  `nf2ff`, `ls`, `ElmerGrid`, `palace-x86_64.bin`, `python3` as gmsh,
  `/usr/bin/python3` without CSXCAD, `true` and the openEMS program as the
  python, `/etc/hostname` as a bashrc refused) and 8 synthetic picks (six
  stand-ins — impostor, loader 127, timeout, SIGTERM, no execute bit, a python
  that skips the imports — a folder and a missing path). And the real FreeCAD
  1.1.4 AppImage's bundled gmsh, mounted: refused.
* **Windows** (the VM, FreeCAD 1.1.3): the guided openEMS install copied to a
  folder with a space in its name — its `openEMS.exe` and venv python pass their
  checks for real; saved, they are what detection uses (source: saved path);
  `openEMS.exe` alone without its DLLs is refused (exit 0xC0000135); Clear goes
  back to the guided install; the two Solver Setup gui_smoke checks pass under
  1.1.3 offscreen with the `.exe` filter. That run found the one product bug the
  Linux runs could not: the path cut was case-sensitive (now case-blind on
  Windows and macOS). A reviewer also ran the real `nec2++.exe` 2.3.4 and
  `ElmerSolver.exe` 26.2 through the check there: accepted.
  In the review round (same VM, python 3.14 + FreeCAD 1.1.3): 43 of 43 new
  `solver_versions` checks pass (the one FAIL with the live cross-check
  enforced is the box's known nec2++ 2.3.4 drift), `openfoam_setup` passes,
  both Solver Setup gui checks pass offscreen (the planted `nec2c.bat` found
  via PATH), and five mutants — the NTSTATUS rule, the program-suffix rule,
  `--version` as the probe, detection saving paths, no python timeout — are
  each caught by a named check. That run also found a gate defect: one new
  check printed a "▸" that a default Windows console (cp1252) cannot encode,
  and the gate died there with every later check unrun; it now prints that
  text through `ascii()`, and both gates pass with a cp1252 console here too.
* **macOS** (the M1 host, python 3.9): all 47 new `solver_versions` checks and
  all 12 new `openfoam_setup` checks pass (with the live cross-check enforced,
  the only FAILs are the box's known gmsh / nec2 / OpenFOAM drifts); both
  Solver Setup gui checks pass under FreeCAD 1.1.4 offscreen. The REAL
  `/Applications/OpenFOAM-v2606.app` bashrc passes the field's check (v2606,
  function objects working), `find_openfoam` uses it when it is the saved
  preference, and it outranks an `EMSTUDIO_OPENFOAM` naming a newer (stand-in
  v9999) install — the app fix had been shown only on stand-in app trees.
* ⚠ **Not done:** the dialog was looked at only as an offscreen render (Linux
  0.21.2; the Windows offscreen render has no fonts); no run on a live display.
  A renamed solver binary (say `openEMS-0.37`) is refused — the
  `EMSTUDIO_<KEY>` variable still takes it. On Windows the OpenFOAM WSL distro
  preference (`openfoam_wsl_distro`) is not given a field. On Windows a python
  kept anywhere but a venv inside the openEMS folder needs
  `EMSTUDIO_OPENEMS_DLL_DIR` (the refusal now says so; a saved `openEMS.exe`
  folder is not used as the DLL folder).

### Fixed — converting a convection field for the 3-D view no longer freezes FreeCAD, and Cancel stops it

* **Show Convection Field in 3-D View**, and the *Show field* buttons of the
  Solid Convection and CHT dialogs, converted the solved case to VTK
  (`foamToVTK`) on FreeCAD's own thread: the window froze for the whole
  conversion, with no way to stop it — about 4 s on a 360k-cell case, about
  36 s on a 2.9-million-cell one (measured twice, OpenFOAM v2512). The
  conversion now runs behind the usual progress dialog (it takes the
  window's input until it closes, but FreeCAD keeps drawing), and Cancel
  stops the converter and the shell that started it. On Windows' WSL route
  the converter runs inside the distro, out of reach of a process-tree
  stop, so it is also stopped there by name, as every OpenFOAM step is —
  not measured. Loading the converted field into the 3-D view is document
  work and still runs on FreeCAD's thread afterwards (untimed; a large
  field still pauses FreeCAD briefly).

### What can change for an existing document (the field conversion)

* A progress dialog appears while the case converts; the converter's
  output now reaches the Report view (it was discarded).
* A conversion failure now shows a message box (as every background run's
  does); the menu command no longer adds a second box with the same text,
  and the dialogs still add their note. A failure to LOAD the converted
  field is reported as before.
* After a Cancel nothing is loaded, and the case's `VTK/` folder may hold a
  partial conversion; the next conversion writes over it.
* The time limit is still 15 minutes; reaching it now stops the converter's
  whole process tree (before, only the shell was killed and foamToVTK ran
  on). A converter that wrote `internal.vtu` and then exited non-zero still
  counts as a success (unless, on Linux or macOS, a stop signal ended it,
  or on WSL a stop by name went in while it ran: see the next entry), and
  output the Windows locale cannot decode (an accented user name in the
  case path) is read as UTF-8 with replacement, both as before.

### Validation (the field conversion)

* `foam_vtk_export` (FAST) gains 22 checks (21 → 43), with a stand-in
  playing foamToVTK — under a shell that stays its parent on Linux and
  macOS, the real command's shape, so a stop that ended only the process
  it started would be seen. Checked: a Cancel from another thread stops a
  RUNNING conversion within 2 s of it, as "solver run aborted", and the
  stand-in is gone; the converter's line reaches the caller while it runs;
  the time limit fires on a silent converter; a stop of a LAUNCHED
  converter calls the WSL stop, with the run's install, and a Cancel before
  the launch or an ordinary exit does not; written-then-exit-1 is a success
  (its exit code checked) and written-nothing a failure quoting its own
  output; undecodable output does not end the run; the WSL stop command is
  `pkill -f foamToVTK` inside the distro, on that route only; and every
  `vtk_export.convert` call under `emstudio/` (however imported) sits in a
  function handed to the progress runner and not also called directly
  (read from the source; the scan shown to find all three callers).
  **27 mutations (23 in the product, 4 in the gate's own stand-in and
  harness), all caught by named checks, and each new check failed by at
  least one.** Measured: 43/43 on Linux, on macOS (FreeCAD 1.1.4's python)
  and on Windows (the VM, python 3.14.3, twice).
* `solve_confirm_coverage` allowlists the three launches, with the reason:
  a conversion of an already-solved case is not a solve, and needs no
  pre-solve estimate.
* **Live, on OpenFOAM v2512** (`live_runs.log` in the record): the
  360k-cell case converts through the new path in 3.9 s, its first line
  0.31 s in; a Cancel sent from a script (`CancelScope.cancel()` from
  another thread, as the dialog's Cancel calls it — not the button itself)
  2 s into the 2.9-million-cell conversion returned in 0.39 s and left no
  foamToVTK running. The WSL stop is not measured (no OpenFOAM distro on
  the test VM).
* **One review round (three reviewers), every upheld finding fixed:** a
  strict, locale-dependent decode that would have stopped the conversion
  for an accented Windows user name; a second error box from the menu
  command; a WSL stop sent after a Cancel that came before the launch; the
  stand-in not shaped like the real command; a cleanup kill that could hit
  a reused pid; a source scan that matched by name only; checks that could
  pass with nothing launched; and doc claims (the time limit had always
  fired; "responsive"; the WSL stop stated as measured; unlogged numbers).
  Known then, fixed since within one FreeCAD (see the next entry): on WSL,
  a second conversion started within a second or two of a Cancel could be
  caught by the first one's stop by name.
* On the final code (shared working tree): FAST 57/0/0 (2,585 checks),
  smoke green under python3, FreeCAD 0.21.2 and 1.1.4, and `gui_smoke`
  46/46 under 0.21.2 offscreen (it did not drive these three paths then;
  the scan and the stand-in checks did. It does now: see "five gaps in the
  tests" below). Record `build-logs/foamtovtk-cancel-2026-10-19/`.

### Fixed — on Windows' WSL route, a conversion started just after a Cancel is no longer killed by that Cancel's stop, and a cut-short field is no longer shown

* On the WSL route, Cancel (or the time limit) stops foamToVTK BY NAME
  inside the distro (`pkill -f foamToVTK`), and that name matches every
  converter running there. The progress dialog closes at the Cancel, but
  the stop lands later. A conversion started in that gap (*Show Convection
  Field* clicked again) was killed by it. Because a converter that wrote
  `internal.vtu` and then exited non-zero counts as a success, its
  half-written `internal.vtu` then came back as the field.
  * Reproduced with the WSL route simulated on Linux. The real `convert()`
    ran; only the platform answer was faked, and the stop's `wsl.exe` call
    was replaced by a 1 s wait (a round trip the harness chose; the real
    one is not measured) and then a kill of every running converter.
  * In that simulation the stop went in 0.37–0.38 s after the Cancel
    reached the conversion. A re-click 0, 0.3, 0.6 or 1.2 s after it was
    killed and reported a success on a cut-short file, whether the killed
    converter exited 1 or 143 (8 of 8). At 2.0 s it was not (the stop had
    already landed).
  * Two conversions running at once failed the same way (2 of 2). The GUI
    cannot start two at once (every conversion runs behind a modal progress
    box), so that one takes a macro.
* Now, within one FreeCAD, a stop and the next launch on that route no
  longer overlap:
  * A conversion waits while another's stop is on its way. That runs from
    the moment the Cancel reaches the other conversion (the progress dialog
    passes it on at its next poll, within 200 ms of the click) or its time
    limit fires, until the stop by name has returned. The Report view says
    so ("waiting for an earlier conversion's stop to finish inside WSL");
    the progress dialog keeps its "Converting …" bar. Cancel ends the wait.
  * If the stop's own `wsl.exe` call times out (15 s), its pkill may still
    land later, so conversions are held 15 s more. That length is an
    assumption, not measured: a pkill landing later than that is not
    covered.
  * After 30 s of waiting, the new conversion refuses to start rather than
    start into the stop ("… did not finish within 30 s … Try again in a
    moment"). A stop that is slow but does finish can be refused too:
    before its 15 s call, ending the `wsl.exe` relay on Windows can take
    up to 35 s.
  * A conversion during whose run one of this FreeCAD's stops by name was
    sent is reported as failed ("foamToVTK may have been stopped before it
    finished … run the conversion again"), even if it finished first and
    whatever its exit code. Nothing tells which converters such a stop
    reached, and what `wsl.exe` reports for a killed Linux process is not
    measured. From the GUI this is a re-click inside the 200 ms before the
    dialog passes a Cancel on.
* On Linux and macOS, a converter ended by a stop signal from outside is now
  a failure that names the signal ("foamToVTK was stopped by SIGKILL (exit
  137) before it finished; …"). Before, it got a success on the
  `internal.vtu` it left. The signals are SIGHUP, SIGINT, SIGKILL and
  SIGTERM: the out-of-memory killer, a Ctrl-C in the terminal FreeCAD was
  started from, a `pkill`. They are read from the exit code (128 + the
  signal when the shell above it reports, minus the signal when the
  process itself is killed). Every other non-zero exit, a crash included,
  is still judged by what the converter wrote, as before.
  * Measured with real foamToVTK (OpenFOAM v2512, a 2.05-million-cell
    cavity whose whole `internal.vtu` is 223 MB), stopped from outside at
    about 40 MB. Before, SIGTERM, SIGKILL and SIGINT each returned a
    success on a 44.7–45.9 MB cut-short file. Now each fails naming the
    signal (exit -15, -9, -2: bash had exec'd the converter), and an
    unstopped run still succeeds with the whole file.
* Not covered:
  * A stop by name from outside this FreeCAD (a second FreeCAD converting
    in the same distro, or your own `pkill`) still reaches a conversion
    here, and nothing here counts it. If `wsl.exe` reports the killed
    converter's exit as a plain code, its cut-short file is still loaded.
  * On Windows' native route, a converter killed from outside exits with
    its killer's code (`taskkill /F` gives 1: Windows' documented
    behaviour, not measured here), not a signal, so it is still
    judged by what it wrote. On the WSL route the signal rule works only if
    `wsl.exe` passes the Linux code on, which is not measured.
* Not run on Windows or WSL: everything here was run on a simulated route,
  on Linux and macOS.

### What can change for an existing document (the WSL stop)

* Nothing in a case, its files or the converter's command.
* Windows' WSL route only:
  * A conversion started while another's stop is on its way now starts
    once that stop has returned. In the simulation (its 1 s round trip
    assumed) that was 1.37–1.38 s after the Cancel reached the other
    conversion. On Windows it is however long ending the relay and the
    `wsl.exe` call take (not measured), and at most 30 s before it refuses
    with a message.
  * After a stop whose `wsl.exe` call timed out, conversions wait up to
    15 s more.
  * A conversion during which one of this FreeCAD's stops went in (a
    re-click within 200 ms of a Cancel, or two at once from a macro) now
    fails with "may have been stopped", instead of showing a field that may
    be cut short. Run it again.
* Linux and macOS: a conversion ended from outside by one of those four
  signals now fails, naming the signal, instead of loading what it left.
* Kept: a converter that wrote `internal.vtu` and then exited 1, or
  crashed, still counts as a success. So a failed re-conversion can still
  return an older `internal.vtu`; that rule is not changed here.
* The WSL route is now decided the way the command builder decides it: a
  native Windows install first, then a distro. No install that Solver Setup
  finds names both, so nothing found there changes.

### Validation (the WSL stop)

* `foam_vtk_export` (FAST) gains 24 checks, 43 → 67 on Linux and macOS
  (Windows works out at 65, because the real-SIGKILL check and the exit-0
  variant below are Linux/macOS only; Windows was not run). One check is
  widened.
  * **The simulated WSL route.** Only the platform answer is faked. The real
    `convert()`, `SolverJob`, `CancelScope` and stop bookkeeping run. The
    stop's one `wsl.exe` call becomes 0.5 s, then a kill of every running
    stand-in converter, then 0.15 s; for the timeout case, a timeout after
    0.2 s with the kill landing 0.5 s later.
  * **Checked on that route:**
    * A re-click at the very instant a Cancel reaches the other conversion
      launches only after that stop has returned, and converts to its end
      with nothing of it killed. It says why it waited, on its line
      callback (FreeCAD's Report view), and a launch with nothing pending
      says nothing of the kind.
    * A Cancel that reaches a finished conversion leaves no stop pending.
    * A re-click cancelled while it waits returns within 0.3 s and never
      launches. Cancelled at 8 phases of its 0.1 s look-out for that
      Cancel, every one answered within 0.17 s (slowest 0.09 s on Linux,
      0.11 s on macOS).
    * Another conversion's stop cuts this one short (a half-written file,
      and a plain exit 1, so neither could tell), and it fails saying so.
      The same with the killed converter exiting 0 (Linux/macOS).
    * A converter whose exit says a stop signal ended it fails, naming it:
      exit 143, and a real SIGKILL (exit 137, Linux/macOS).
    * A stop that never finishes makes the launch refuse after its bound
      (0.5 s in the gate). The shipped bounds are checked: the 30 s wait is
      longer than the stop's own 15 s bound, which is what `stop_in_wsl`
      really hands its call, and the 15 s hold is at least that long.
    * The time limit's stop holds a launch back the same way.
    * A stop whose `wsl.exe` call times out, with its kill landing 0.5 s
      later: a re-click is held past that and converts to its end, and the
      late kill does land (a conversion already running is killed by it and
      fails).
  * **Checked on the native route (Linux and macOS):** a converter cut off
    mid-write with exit 143 fails naming SIGTERM, and one really killed
    with SIGKILL under a real shell (exit 137) fails naming SIGKILL. The
    signal rule reads both spellings of HUP, INT, KILL and TERM, and
    nothing else: ordinary exits, bare signal numbers, crashes in either
    spelling, and a Windows status are left alone. The route test answers
    WSL only for a distro on Windows with no native install; that
    native-install case is the widened check.
  * **44 mutations (36 in the product, 8 in the gate's own stand-ins and
    harness): 42 caught by named checks, and each new check failed by at
    least one.** Two survive by design:
    * A stop's end that does not wake a waiting launch. The wait looks for
      its own Cancel every 0.1 s anyway, so that launch starts at most
      0.1 s late.
    * Marking a Cancel just after, rather than just before, the job is told
      to stop. The count of stops sent still fails anything launched in
      between.
  * On the unfixed product the new gate fails 23 checks, on Linux and on
    macOS.
* **Gate runs.**
  * Linux, all on the final code: 67/67 under python3, then 5 runs in a
    row and 6 at once, all 67/67. Also 67/67 under FreeCAD 0.21.2 (with
    emstudio shown imported from the tree) and 1.1.4.
  * macOS (the build host, FreeCAD 1.1.4's python 3.11.14): 67/67, 3 runs.
  * The gate now takes about 16.5 s; it took 4.7 s before this change.
* **The reproduction** (12 timings): before, 10 of 12 reported a success
  on a cut-short `internal.vtu`; after, 0 of 12 (re-run on the final code).
  * Every re-click launched only once the simulated stop had returned, and
    converted to its end.
  * Both two-at-once runs failed with the new message.
* **One review round (three reviewers), every upheld finding fixed:**
  * A real bug: when the stop's `wsl.exe` call timed out, waiting
    conversions were let go at once, though its pkill could still land. In
    the simulation the next conversion was killed by it and came back as a
    success on a cut-short file. Fixed with the 15 s hold above.
  * Gate gaps: the fail-whatever-the-exit rule was checked only at exit 1;
    the stop-signal rule never ran on the WSL route; the shipped bounds
    were not read (a 2 s wait passed); the Cancel-while-waiting check
    passed a 2.5× slower look-out; and nothing checked that the waiting
    note is said ONLY when waiting.
  * Doc claims: the waiting note said to be shown in the progress dialog;
    "never" and "every system"; two conversions at once given as a GUI
    case; simulation timings stated as facts of the WSL route; "marked at
    the click" (it is the dialog's next poll); repeat runs of an earlier
    version presented as runs of the final code; a FAST count given in a
    form that could not be compared with the others.
* **FAST tier:** all 57 gates pass on the final code; this change adds 24
  checks (`foam_vtk_export` 43 → 67).
* **Smoke** green under python3, FreeCAD 0.21.2 and 1.1.4, each run shown
  importing emstudio from the changed code. `gui_smoke` not run (it drove
  none of the conversion paths then; it does since "five gaps in the
  tests" below). Record `build-logs/foamtovtk-wsl-lock-2026-10-20/`.

### Fixed — the test runner could report a pass having run nothing

* **`tests/run_pro_freecad.sh` given an ABSOLUTE script path ran nothing.** It
  put the tree in front of every path, so `/path/to/tests/smoke.py` became
  `<tree>//path/to/tests/smoke.py`, a file that does not exist, and FreeCAD
  does not fail on a missing script: measured, every `freecadcmd` (0.21.2 and
  1.1.4 on Linux and macOS, 1.1.3 on Windows) prints "Exception while
  processing file" and **exits 0**. Both runners (`.sh`, and the Windows
  `run_pro_freecad.py`, whose missing-script run also exited 0) now take a
  relative path from the tree under test, accept an absolute path inside it,
  and **refuse** a missing script or one from outside the tree before FreeCAD
  starts, with a message and a non-zero exit.
* **`tests/run_pro_freecad.sh tests/run_gate.py <gate>` exited 1 with no
  output** under the Linux AppImage. That FreeCAD puts its own `--console`
  into `sys.argv`, and `run_gate.py` took it for the gate's name; the refusal
  was silent because FreeCAD prints no message for a `SystemExit`. FreeCAD
  also runs every argument after the script as a file of its own. Now
  arguments never reach FreeCAD's command line: the runners hand them to
  `run_gate.py` in `EMSTUDIO_GATE_ARGS`, refuse them for any other script,
  and `run_gate.py` takes only what follows its own path and prints its own
  refusals. Under 1.1.4 a gate now runs through the runner **with its
  transcript** (run directly it prints nothing but an exit code): the dipole
  gate's 11 checks, the lumped-load gate's 54, the same counts as 0.21.2.
* New smoke check **"test runner runs the script it is given, or refuses out
  loud"**: both runners driven against a stand-in FreeCAD that reproduces
  the measured behaviours, 10 cases each, no FreeCAD needed (CI runs it).
  22 mutations, including the old runner and the old `run_gate.py` restored,
  all caught by named assertions on Linux and macOS, and all 14 that apply on
  Windows caught there.

### Fixed — five gaps in the tests (no change to what EMStudio does)

> An audit of this release's work found checks that could not fail, and
> paths no test ran. Each is closed below, and each new check was broken on
> purpose to show it fails. Two reviews of these fixes followed. The first
> found that two of the new checks still let some shapes through, and that
> one assertion in a third could not fail at all; the second found more
> shapes the same two checks let through. Those are closed too.

* **The thread-pool check now reads every module, and every use of every
  pool.** `solver_timeout` proves that every thread pool in the product
  hands its work over inside the GUI's Cancel scope (`carry_cancel_scope`),
  so a Cancel reaches a sweep's solvers. It used to read only modules that
  named BOTH `ThreadPoolExecutor` and `SolverJob`, and only `.map`/`.submit`
  on a variable named "pool". "Every pool is wired" was true only because
  the product had just two pools, the Elmer and FastHenry sweeps. Measured
  on 8 made-up pool shapes placed beside the two real ones: the old scan saw
  none of them. Now every module under `emstudio/` (system included) and
  `pro/` is parsed, and:
  * a pool is any `ThreadPoolExecutor`, `ProcessPoolExecutor`, or
    multiprocessing `Pool` or `ThreadPool`, found through the module's
    imports, under any alias. `multiprocessing.dummy`'s `Pool` runs threads
    and is treated as a thread pool; a class the module defines itself
    under one of those names is not a pool;
  * every dispatch must wrap its callable in `carry_cancel_scope` in the
    function that dispatches it. A wrap that is overwritten before the
    dispatch (in that function, or by a nested function through
    `nonlocal`), written after it, or made only in a nested helper does not
    count. A process pool is always refused, because a Cancel scope cannot
    reach another process;
  * every use of a pool must be one the check can read: a dispatch, or a
    shutdown. A pool handed to another function, bound to a second name,
    returned, or whose `submit` is taken without being called fails, even
    when the same pool is also used properly. So does the pool class itself
    passed along (`_Exec = ThreadPoolExecutor`), taken in as a parameter
    spelled like it, or named in a string (`getattr(cf,
    "ThreadPoolExecutor")`). A pool kept at module level (or through
    `global`) is read wherever it is used: in its own module, in every
    module that imports it by name, and through `module.POOL` anywhere.
  Every pool is held to this, not only those that start a solver, because
  whether a callable reaches a solver goes through runners the check cannot
  follow, and the wrap costs nothing. On the 8 shapes above it flags 7: five
  unwrapped, one process pool (wrapped, and refused all the same), and one
  pool handed to a helper (flagged even though that helper wraps its work,
  because the check cannot follow it there). It passes the one wrapped
  where it is dispatched. Of 35 shapes with a known answer (those 8 among
  them), the first version of this rewrite got 14 wrong: it missed 12 (a
  pool used properly once and then handed on, re-bound or dispatched again
  unwrapped; a wrap overwritten, misplaced or on one branch only; the class
  bound to a second name beside a real pool) and refused 2 harmless ones
  (`multiprocessing.dummy.Pool`, a class of the product's own named
  `Pool`). The second review measured 7 more passing the reviewed version:
  a pool kept at module level, used properly in its own module and
  dispatched unwrapped from another (imported by name, under an alias, or
  as `module.POOL`); a pool made through `global` in one function and
  dispatched unwrapped from another; a wrap undone by a nested function's
  `nonlocal`; and a pool class reached by `getattr` with its name written
  out, or taken in as a parameter. It now gets all of them right. The
  product today: 207 modules read (7 under `emstudio/system/`), 2 pools,
  both wrapped. A grep finds the same two.
  Three checks prove the check rather than the product: it read every
  module (counted again by `glob`); a token count of the pool-class
  references in each module's code (names, and strings spelling a class)
  equals what the parse classified (`base.py` names a pool class only in a
  docstring); and it is run on 26 made-up shapes with known answers (20 to
  flag, 6 to pass), so its detectors are seen working on every run, not
  only the product's clean result. Still not read: plain `threading.Thread`
  workers (a grep finds 13; the two in `run_gui.py`, behind Run Solver and
  the generic runner, set their own scope) and one `threading.Timer` (the
  OpenFOAM installer's step runner, which kills an install step at its time
  limit), asyncio's default executor (none in the product), a pool class
  reached through `getattr` with a name built at run time, and a pool built
  outside the product.
* **`run_gui.py`'s description of Cancel** said "Cancel terminates the
  solver process". Now: Cancel asks the run to stop; the run loop then ends
  the solver's whole process tree, MPI ranks included, and the scope
  refuses the pipeline's next launch. On Windows' WSL route the foamToVTK
  conversion runs inside the distro, outside that tree, and the OpenFOAM
  layer also stops it there by name; the docstring says so.
* **A test now runs the three foamToVTK callers** (*Show Convection Field
  in 3-D View* and the CHT and Solid Convection dialogs' *Show field*).
  The fix above that moved their conversion off the GUI thread was gated by
  a scan of the source only; `gui_smoke` did not run them. A new `gui_smoke`
  check (FreeCAD 0.21.2, offscreen) drives each one for real, with
  `vtk_export.convert` replaced by a stand-in that runs its own `SolverJob`
  (no foamToVTK starts), and the field load replaced too. The real
  `convert`'s own Cancel wiring, lock and WSL route are covered by
  `foam_vtk_export`, not by this check. It checks:
  * the conversion runs on a worker thread through `run_generic_gui`, once,
    on the right case (region `gap` for CHT), and the field loads once, on
    the GUI thread, into the caller's document under the caller's label.
    A second document is made active while the conversion runs, so a load
    into whichever document is active when the result arrives fails (in
    the first version the caller's document was also the active one
    throughout, and that mistake passed);
  * a failed conversion shows exactly one error box and loads nothing; the
    menu command says so in the Report view, and a dialog adds "could not
    show the field" to its results;
  * a failed load is one warning (the command) or one note (a dialog);
  * Cancel pressed on the conversion's progress dialog while the stand-in's
    process runs stops that process (its heartbeat stands still), and
    nothing loads or shows;
  * Cancel pressed as the conversion finishes, before the result is
    delivered, loads nothing.
  In both Cancel cases the dialog's poll is first seen handling the Cancel,
  exactly once, before "nothing loaded" is read, so that absence cannot
  pass just because the poll had not run yet.
* **Two Elmer 3-D gates no longer read a failure as a skip.**
  `team7_elmer` (the TEAM-7 measured benchmark) and `coil_inductance_elmer`
  caught every exception from the live solve and printed "skip". With
  Elmer and gmsh installed and the solve made to fail, both printed "skip
  live tier — 3-D Elmer run unavailable", then "GATE PASSED" with exit 0,
  on their deck checks alone (team7: 4 of 10 checks; coil_inductance: 8 of
  13). The exception cannot tell the two cases apart: a missing
  ElmerSolver and a failed solve both raise `SolverError`. So, as
  `solenoid3d_elmer` and `whitney3d_elmer` already do, the gates now ask up
  front whether Elmer and gmsh are installed. Only a missing one is a skip:
  "GATE SKIPPED", exit 2, never the PASS line. Any other failure fails
  with its traceback, exit 1.
* **`solve_confirm_coverage` is now counted, reads every way a solve can be
  launched, and checks the confirmation on the path to each launch.** It
  printed a one-line summary and no per-check lines, so the battery counted
  it as 0 checks. A clean FAST run on AJ's checkout reported "across 56
  gate(s)" for 57, and the battery listed it as an exception to its
  zero-check warning, so a run of it that checked nothing would never have
  been warned about. Its summary also miscounted: "21 launch site(s) in 21
  function(s)" printed the function count twice (Run Solver's command
  holds two launches; there are 22). Now there is one counted check per
  launching method: an acted-on confirmation before each launch, for each
  of the 12 methods that solve; and, for each of the 9 allowlisted ones
  (launches that are not solves), a check that it still launches, so a
  stale entry fails. Five more say what the scan reached and that it
  works: every module parses; it found launches at all; every reference to
  `run_generic_gui` in the product's code is a launch the scan read in a
  class method; Run Solver's two launches are each read after their own
  confirmation (a known answer); and 19 made-up launch shapes get their
  known verdict on every run (13 to flag, 6 to pass).
  The reference count is taken from the code's tokens, not with the scan's
  own matcher (in the first version it reused the matcher, which only knew
  `run_gui.run_generic_gui(…)`, so an unguarded launch through `from …
  import run_generic_gui`, under another name, through a name it was
  assigned to, or through `functools.partial` passed, measured), and it
  also counts a string spelling the launcher, so a launch through
  `getattr(run_gui, "run_generic_gui")` fails (the second review measured
  it passing). A name built at run time is still not seen.
  The second review also found that "confirmed" was judged by line order,
  by shape, and too generously for closures. Any confirmation on an
  earlier line counted: with Run Solver's Palace confirmation deleted, the
  Palace launch passed on the Elmer branch's, and so did the known answer
  that claimed each launch had its own. `if confirm_solve(…): return`
  (the answer inverted: a solve only when the user says No) passed, as did
  a `return` only in the `else`. And a launch in a closure counted as
  covered by its method's confirmation even when the closure was connected
  to a button, so the question was asked once and every later click
  solved. Each was measured passing. Now a confirmation counts only as
  `if not confirm_solve…(…):` with a `return` in its own body, and only
  when it runs before the launch on every path to it: an earlier statement
  of a block holding the launch, or the launch in its `else`. A launch in
  a closure is covered by the method's confirmation only when the method
  calls that closure directly, each call itself confirmed; a closure handed
  to anything else needs its own, and a launch in a lambda is never
  covered. All 13 real solve launches pass this; every confirmation in the
  product already has that shape. The battery's exception list is now
  empty.
* **`docs/VALIDATION.md`'s twelve pointers into `team7_elmer.py`** had
  drifted 1 to 4 lines since the 2026-08-30 sweep, and the text this fix
  adds to that file would have moved them 19 to 42 lines further, onto its
  imports. They now point at the lines that hold what they quote (refreshed
  in `docs/validation/anchors.json`, the page regenerated by
  `tools/gen_validation.py`). No value or verdict changes.

### What can change for an existing document (test gaps)

* Nothing. No document, deck, result or message changes. The only product
  file touched is a docstring.
* Gates only: on a machine without Elmer or gmsh, `run_battery --all` now
  lists `team7_elmer` and `coil_inductance_elmer` as failed (rc=2) with
  their SKIPPED line, as it already does `solenoid3d_elmer` and
  `whitney3d_elmer`. Before, it printed "ok" for runs in which no solver
  started.
* The battery's executed total gains `solve_confirm_coverage`'s 26 checks
  and `solver_timeout`'s 5, and its "across M gate(s)" counts one more gate.
* A string in the product's code that is exactly `run_generic_gui`, or
  exactly the name of a pool class, now fails `solve_confirm_coverage` or
  `solver_timeout` (that is how `getattr` reaches them). The product has
  none.

### Validation (test gaps)

* `solver_timeout` (FAST) +5, on every platform (its pool section goes
  from 2 checks to 7): **151 on Linux (python3, FreeCAD 0.21.2 and 1.1.4),
  150 on macOS (the build host, FreeCAD 1.1.4), 135 on Windows (the VM,
  python 3.14.3 and FreeCAD 1.1.3)**. It is the first Windows run since
  sections 13 and 14 were added earlier in this release: until now their
  Windows counts were worked out, not run (130 in all, before this fix).
  Section 13 recorded the 15 checks it expects there, section 14 its 6.
* `solve_confirm_coverage` (FAST): 0 counted checks → **26**, the same on
  Linux (python3, FreeCAD 0.21.2 and 1.1.4), macOS (FreeCAD 1.1.4) and
  Windows (python 3.14.3 and FreeCAD 1.1.3) (18 in the free export, which
  has fewer launches and allowlist entries).
* `gui_smoke` +1 (**48**), 48/48 under FreeCAD 0.21.2 offscreen.
* `team7_elmer` 10/10 and `coil_inductance_elmer` 13/13 with real solves:
  on Linux (Elmer 202610182004, gmsh 4.12.1; python3 and FreeCAD 0.21.2),
  on macOS (FreeCAD 1.1.4) and on Windows (FreeCAD 1.1.3, the one-click
  Elmer). With no Elmer or gmsh on the PATH, both print SKIPPED and exit 2
  under FreeCAD 0.21.2, through `run_gate.py`.
* **92 mutations, all as expected.** First pass, 34 (23 in the product, 11
  in the checks' own instruments), all caught; 15 of the 23 product
  mutations survived the gates that covered them before. They include:
  * pools a check had to see (six of the 8 shapes above, the
    multiprocessing `ThreadPool` one being covered by the probe set only,
    and each real pool's wrap dropped);
  * the menu command's second error box (the double-box shape the foamToVTK
    review found), a missing tuple unpack, a dropped `on_error`, the
    conversion back on the GUI thread, CHT's region dropped, a dialog's
    note dropped, and the load into no document;
  * the 3-D solve failing with Elmer installed (both gates);
  * a launch in a module-level function, and a confirm removed or its
    answer ignored;
  * the scans reading nothing, the token scan blind, a mistyped allowlist
    key, only one launch read per function, and a check line the battery
    cannot count (smoke's count-format audit refuses it now the gate is no
    longer exempt).
  Two of those 23 (`run_generic_gui` running the worker
  outside its Cancel scope, and its poll falling through to the result
  after a Cancel), are caught by the new check but were already caught by
  `gui_smoke`'s existing Cancel check; that is why 15 survived, not 17.
  First review round, 29: 14 in the product, 13 in the instruments, all
  caught, and 2 that must stay green (a guarded launch inside a closure,
  and one through an imported name), which did. Against the first version
  of these checks, 12 of the 14 product mutations survived: a real sweep's
  pool handed on, re-bound, or joined by a second pool through a class
  alias; a wrap overwritten or made only in a nested helper; a launch
  through an imported name, an alias or an assigned name; the field loaded
  into the active document (each of the three callers); and a Cancel
  handled again every 200 ms. The closure launch failed there, falsely.
  Second review round, 29: 11 in the product, 18 in the instruments, all
  caught; all 11 product mutations survived the version the second review
  read: a module-level sweep pool in the FastHenry runner dispatched
  unwrapped from `emstudio/system/` (imported by name, or as
  `runner.SWEEP_POOL`), a `global` pool dispatched unwrapped from a second
  function, the Elmer sweep's wrap undone through `nonlocal`, a pool class
  reached by `getattr` or taken in as a parameter; Run Solver's Palace
  confirmation deleted, its Elmer confirmation inverted, the RFDF verify's
  confirmation removed and its launch written through `getattr`, and a
  launch in a closure connected to a button or in a lambda handed to a
  timer after a confirmation asked once. Four of the 18 instrument
  mutations stand in for earlier ones whose target code this round
  replaced. The earlier rounds' 43 mutations of these two gates were run
  again on the final checks: the 37 whose target still exists all still
  do what they must (35 fail their gate, 2 controls stay green); the other
  6 edit code a review replaced, and have stand-ins.
* On the final code: the FAST battery counts one more gate
  (`solve_confirm_coverage`, now counted) and 31 more checks (its 26 and
  `solver_timeout`'s 5); every other gate's result was unchanged.
  Smoke green under python3, FreeCAD 0.21.2 and 1.1.4; `gui_smoke` 48/48
  under 0.21.2 offscreen; `solver_timeout` 151 and
  `solve_confirm_coverage` 26 under FreeCAD 0.21.2 and 1.1.4;
  `foam_vtk_export` 67/67. Every one of these ran on the final bytes
  (their hashes were recorded before and after the runs, and match).
* **Not run:** `gui_smoke` under 1.1.4 (it draws on the live display), on
  Windows and on macOS; the new check replaces foamToVTK with a stand-in,
  so no OpenFOAM ran. The FAST battery as a whole ran on Linux only.
  Record `build-logs/test-gaps-2026-10-20/`.

### Fixed — the published validation record quoted absolute file paths; it now quotes them relative to the repository

* `docs/VALIDATION.md` and `docs/validation/anchors.json` record every
  reference value the gates are checked against, traced to its source. They
  quoted the repository by its ABSOLUTE path on the machine where they were
  made: "DBD_OFFSET = 2.15 at /home/<user>/PycharmProjects/EMStudioPro/
  emstudio/antenna/wire_elements.py:54". That put a home-directory path on
  26 lines (29 paths) of `VALIDATION.md` and 27 lines (30 paths) of
  `anchors.json`, both of which the public EMStudioFree repo carries
  verbatim. The path was also on one line of the site's validation page
  and in the site's deploy zip. The tracing
  agents wrote the paths, `tools/gen_validation.py` copied them through, and
  nothing scanned what the export published.
* Each path now names the file relative to the repository: "DBD_OFFSET =
  2.15 at emstudio/antenna/wire_elements.py:54". That is the only change to
  either file. `anchors.json` loses exactly the 30 path prefixes. In
  `VALIDATION.md`, 26 lines change, and 12 of them show more of their text,
  because each line is cut at a fixed length. All 172 anchors keep their
  works and verdicts.
* **`tools/gen_validation.py` cleans the record on every run**, in
  `anchors.json` as well as in what it generates from it. It recognises a
  home path in the forms Linux, macOS, Windows, WSL, Cygwin, Git Bash, a
  file URL or a compiler flag writes it. A path through this repository,
  the free one or `build-logs` becomes the relative form.
  * It refuses anything it cannot place: it names the field, writes
    nothing, and exits 2. That covers a home path outside those three, a
    path behind an `ssh`/`scp` `user@host:`, a home directory encoded into a
    folder name the way agents name their scratch folders
    (`-home-<user>-…`), a home path in a JSON key, and a key repeated in one
    object. JSON keeps only the last of a repeated key, so the earlier value
    would be published without ever being read.
  * It writes nothing unless it can write all three files, and the console
    can no longer stop it part way. The first version printed a "⚠" that a
    Windows pipe cannot encode, after the record was written and before the
    rest.
  * It writes the same bytes on every OS. `--no-site` regenerates only the
    repo's two files on a box with no site checkout.
* **`tools/export_free.py` now refuses to publish** a file that carries an
  absolute home path or names one of the owner's login accounts. It does
  this in every mode, before writing anything, and lists each file. Run on
  the record as earlier releases shipped it, it refuses with 61 problems
  and writes nothing. On the tree it was built on it passed all 557 files
  (619 on the v1.15.0 tree).
* **Not done:**
  * The deployed site keeps its copy until the page is regenerated and the
    site is uploaded again.
  * Four of the 13 files the cleaned paths point to are not in the public
    repo: three notes kept in the private repository, and the project's
    local copy of the Watt book. Those references are unchanged and resolve
    only in the private repo.

### What can change for an existing document (the path fix)

Nothing. No code under `emstudio/` changed. The two record files change only
in the paths described above.

### Validation (the path fix)

* `doc_counts` (FAST, Pro-only) goes from 12 checks to 32. It runs 33 where
  an AJJ3-Site checkout sits beside the repo, and 34 when the site's deploy
  zip is there too; no other gate's count moves. It checks:
  * **Every file the free export publishes, as published.** That includes
    the 293 files inside the 19 example documents and the bodies of the two
    published `.csv.gz` data files. JSON is decoded and every key/value pair
    read, so neither an escaped path nor one in an earlier duplicate key can
    hide. No home path may appear except four declared ones that are not a
    person (OpenFOAM's `ofuser`, two made-up test users, and the `/home/bob's
    cases` example). The validation record gets no exception. No owner login
    account name may appear anywhere.
  * **Coverage.** Every literal include entry and every include pattern with
    a file on disk was scanned, and every zip and gzip container was
    opened.
  * **Freshness.** `VALIDATION.md` must be exactly what the generator
    produces from `anchors.json`.
  * **The generator, on made-up records.** 17 path shapes are rewritten to
    the exact text or refused, and 11 non-paths are left untouched. Four
    encoded folders, an ssh remote spec, a path in a key and a duplicate key
    are refused. The command line writes nothing when it cannot write
    everything, including under a Windows (cp1252) console.
  * **The Pro zip's contents:** 30 files, as `build_pro_zip` assembles them.
  * **The site, where its checkout is present:** all 47 files the site's
    deploy zip is built from, the validation page among them, and the deploy
    zip itself.
  * **The exporter's refusal.** `export_free.py` must refuse a planted home
    path, a planted account name and a detector that cannot load, writing
    nothing. It must also read the same bytes as the gate for every
    published file (557 when this was built; 619 on the v1.15.0 tree).

  The detector checks itself first. It must catch 17 path shapes, 4 encoded
  folders, a compressed zip member, a gzip body, JSON escapes, a duplicate
  key, an allowed user and a real one in the same text (each judged on its
  own) and the account names. It must pass 11 non-paths and the AJJ3 brand.
  Its tables are pinned to their sizes.
* **80 mutations, all caught by named checks, none by a crash.** 27 are in
  the generator, 8 in the record, 11 in other published files, 2 add
  account names, 3 are on the site, 2 in the Pro sources, 4 in the
  exporter's refusal, and 23 in the detector and the scan's own file
  listing. One of them is writing in text mode, which puts CR characters in
  the files on Windows. Only Windows can catch it, and the Windows VM did.
  Two controls held: the regenerated page with no zip, and with a clean zip.
  Record in `build-logs/validation-path-leak-2026-10-20/`.
* Green on Linux, macOS (Python 3.9.6) and Windows (Python 3.14.3).
  * On Windows the check ran in the VM's real layout, with a copy of its
    AJJ3-Site clone beside the repo. With the clone's page in place it
    fails, on that page only. After regenerating the page, it passes.
  * The generator, started from the record as shipped, writes
    `anchors.json` and `VALIDATION.md` byte for byte as on Linux, on macOS
    and Windows. On Windows the page matches byte for byte too.
  * The rest of the FAST battery gave the same results as before this
    change.
  * Smoke under python3 and under FreeCAD 0.21.2: the same result as
    before this change (run outside a git checkout, where its release-tool
    check cannot run).
  * **Not run:** smoke under 1.1.4, and gui_smoke (nothing GUI changed).
* **One adversarial review round, three reviewers** (the engine, gate
  honesty, and the docs and other paths). Every finding was upheld and
  fixed:
  * the doc text described an earlier version of the fix;
  * a run could still leave some files regenerated and others stale;
  * path shapes both the generator and the gate missed: agent scratch
    folders, `-IC:\Users\<user>\…`, a file URL naming its host, an ssh remote spec;
  * a wrong cut for CI checkouts and Windows' `\\?\` prefix;
  * a path in a JSON key, duplicate keys, and gzip bodies were not read;
  * the site's deploy zip was not checked;
  * coverage of the files the include patterns pick up was not asserted,
    and the gate's own tables were not pinned;
  * the one-verdict-per-hit rule had no control, and the generator had no
    negative cases;
  * account names outside a path went unchecked, and file URLs were
    rewritten wrongly;
  * the check did not run where files are published;
  * the site checks did not allow for the site checkout on the Windows
    test machine;
  * wording.

### Added — tutorials 38 and 39, and the solver path field in tutorial 23 (docs)

* **Tutorial 38, base-loading a VLF mast** (`docs/TUTORIALS.md`): the shipped
  100 kHz λ/10 mast, a 0.9073 mH coil placed with **Analysis ▸ Lumped Load**
  on the feed segment, the run's placement note, a 2.85 Ω coil loss read off
  the **Loads** tab (41.5 % of the delivered power; 12.1 A rms and 9.7 kV peak
  across the coil at 1 kW), the two unit slips the notes catch or do not, and
  the same mast over average ground (5.05 % efficient). Every number re-measured
  on the v1.15.0 tree with nec2c 1.3.1 under FreeCAD 0.21.2; each is pinned by
  an existing gate (`lumped_load_nec2` anchors 1, 2, 9, 9b, 12a and 12e,
  `monopole_nec2`, `load_power_parse`) or is arithmetic on those numbers, and
  the tutorial says which.
* **Tutorial 39, a wire drawn onto another wire**: a quarter-wave coax shield
  drawn from the shipped dipole's feed point, the junction note it gets, why
  the unchanged Zin is the tell, the redraw that joins it, and nec2++'s refusal
  on Windows. Pinned by `wire_junction_nec2` (parts 3 and 5), `dipole_nec2` and
  `nec2_connection_check`.
* **Tutorial 23** covers Solver Setup's path field (Browse… and Clear on each
  row, the openEMS Python row and its order — a saved python, then
  `EMSTUDIO_OPENEMS_PYTHON`, then a venv beside openEMS — and the
  `/opt/openEMS` search), and its version table now quotes OpenFOAM **2512**,
  the version `solver_versions` pins and Solver Setup shows (it said 2606).
* Smaller: tutorial 15 points at 38; tutorial 19 says what the Antenna
  Isolation Matrix refuses (a transmission line, a lumped load) and that it
  carries the junction note; tutorial 29 says how a load on an LPDA element
  sits (in series with the wire, not across the line; on the fed element not
  in series with the source); the coverage note says openEMS loads have no
  tutorial of their own yet (no shipped example has a gap to draw one across).
* `tutorials_doc` (FAST): 138 → 150 checks in this repository, 132 → 144 in
  the public one (its Pro stubs' gate checks are skipped there) — +12: the two
  new tutorials' shape, gate and gate-exists checks, and one more named gate
  each in 19 and 29.

## [1.14.0] — 2026-10-18

> **One FreeCAD-forum user's three reports, and his J-pole file, made this
> release.** *nett* (macOS arm64, FreeCAD 1.1.4) asked where to ask questions;
> found that the red frequency marker on the S-Parameters plot would not drag;
> saw the `lfmf` validation gate fail on his Mac; and had openEMS crash
> (exit -11) on his J-pole. The marker had never listened to the mouse on any
> platform. The `lfmf` failure is Apple silicon's fused complex multiply at a
> degenerate corner of P.368-10 that no dialog reaches. The crash was the
> visible end of seven openEMS problems his file exposed, each one something
> EMStudio should have caught: a grid openEMS cannot index; a refusal that sent
> him to MeshResolution 2700; part picks dropped without a word; touching parts
> written as one leaky STL; local refinement that reached none of his parts;
> port ends that could snap into air; and an all-NaN result reported as
> finished. All are fixed below, with what the review of those fixes found.
> With two changes on his side (the whole-'Feed' group reference removed from
> the metal, so his back plate is no longer PEC, and the plate given its own
> dielectric) and MaxTimesteps raised to fit, his model now meshes at
> MeshResolution 20 in **2,939,116 cells (~0.45 GB)** and solves in 20-26 min
> on 16 threads, within 0.02 of a hand-graded reference mesh's VSWR from 85 to
> 105 MHz and 0.11 at 110 MHz.
>
> **Owner rulings, 2026-10-17:** (1) P.368-10 keeps the NTIA reference's
> value at ground permittivity exactly 1 (Fix A), and the boundary is
> documented, not smoothed; (2) local refinement gives metal ONE cell across
> its thickness, dielectrics three; (3) MaxTimesteps stays a ceiling: a run
> cut short is warned, never silently extended; (4) questions go to GitHub
> Discussions ▸ Q&A, turned on the same day.
>
> **Who sees a difference.** openEMS users, most of all: read "What can change
> for an existing document" below before re-solving a saved model.
> Mac users of the P.368 engine, only at ground permittivity exactly 1 with
> horizontal polarization. Everyone: the grabbable cursor, the run notes under
> the Results summary, and the help signposts. NEC2, Elmer and Palace solves
> are unchanged.
>
> **Proof before the tag (2026-10-17, the home Linux box and the M1 build
> host):**
> * Every SOLVER gate this release touches, run one at a time through the
>   battery's own routing (freecadcmd 0.21.2, openEMS v0.37.0-rc1), is green:
>   `stl_mesh_openems` 140 checks, `preflight_live_openems` 61, `patch_openems`
>   18, `patch_auto_openems` 5, `patch_n78_openems` 10, `patch_stl_openems` 2,
>   `ifa_openems` 10, `pifa_openems` 19, `two_port_openems` 17,
>   `waveguide_port_openems` 13, `msl_notch_openems` 5, `isolation_openems` 4,
>   `isolation_patch_openems` 4 and `horn_openems` 13 (1,234 s; 19.29 dBi
>   against 19.70 published). No openEMS core dump was written in any of these
>   runs (see Detect Solvers, below).
> * FAST tier, Linux, after the docs sweep: **55 ok / 0 failed / 0 skipped,
>   2,366 executed checks** (`lfmf` 20, `openems_preflight` 51,
>   `solve_estimate` 32; v1.13.1's was 54/0/0, 2,304). Before the sweep the
>   only reds were `doc_counts` and `capability_counts`, on the counts it
>   updated.
> * `gui_smoke` 43/43: Linux FreeCAD 1.1.4 on the live display at
>   device-pixel ratio 2, twice; macOS arm64 FreeCAD 1.1.4 in the desktop
>   session at ratio 1 and at ratio 2 (`QT_SCALE_FACTOR=2`); FreeCAD 0.21.2
>   offscreen.
> * `smoke`: green but for the release tool's site-zip read-back, which
>   `release.py` rebuilds.
> * macOS FAST, under FreeCAD 1.1.4's Python: `lfmf` 20/20; 49 ok / 3 failed /
>   3 skipped. The failures are the same two doc-count gates plus
>   `solver_versions`, which fails identically on the Mac's own clean master
>   checkout (Known, below).
> * Free tree, exported from a scratch copy with the three new files
>   `git add -N`-ed: audit clean, 532 public files, `--check` 0 drift; free
>   FAST 41/0/0, 1,687 checks.
> * Windows (the build VM; Python 3.14.3, numpy 2.4.3, scipy 1.18.1), a fresh
>   clone of the release commit: `smoke` passed; FAST gate-by-gate verdicts
>   identical to v1.13.1's on the same VM, plus the new `openems_preflight`
>   50/50 (its RAM reader included) and `lfmf` 20/20. The VM's three
>   non-passing items are identical on v1.13.1 (Known, below).
> * **Pre-tag proof: the FULL `--all` battery ran complete on the release
>   commit itself — 117 ok / 0 failed / 0 skipped in 19,800.4 s (5.5 h),
>   3,596 executed checks across 116 gates** (one gate reports in its own
>   format), launched 2026-10-18 06:38 by `tools/battery_proof.py`. The
>   toolchain was stamped at launch and was unchanged at exit (kernel
>   7.0.0-38, Elmer PPA 202610171348, FreeCAD 0.21.2 `freecadcmd`), the tree
>   was clean at exit, and all 11 Elmer gates were green. The release was
>   committed first and the battery started on that commit, so the only
>   delta between the proved tree and the tag is this proof paragraph.

### Fixed — openEMS: the forum J-pole, and everything it exposed

* **A grid too big for openEMS crashed it. It is now counted first and
  refused with the numbers.** The forum J-pole was set to MeshResolution
  2700: a 0.925 mm cell across a 1.6 × 1.5 × 3.0 m domain, 1724 × 1666 ×
  3283 = **9,429,380,072 cells**. openEMS v0.37.0-rc1 indexes its operator in
  32 bits: its three-component arrays wrap at 2^32/3 ≈ 1.43e9 cells (fixed on
  openEMS master 2026-10-15) and its address operator at 2^32 (still 32-bit on
  master). The forum run died right after "Create FDTD operator". Every deck
  now prints `EMStudio: FDTD grid nx x ny x nz = N cells, needs about X GB
  (this machine has Y GB)`. A grid of **1,431,655,765 cells** ((2^32 − 1) // 3)
  or more is refused, with no override. A grid needing more than 80 % of this
  machine's RAM (80 MB + 125 bytes per cell) is refused unless
  `EMSTUDIO_OPENEMS_ALLOW_LARGE=1` is set in the environment FreeCAD starts
  from. A certain case is refused at deck-writing time, before any STL is
  written; a borderline one inside the deck, before openEMS starts, so
  FullSMatrix excitations and hand re-runs are covered too. `--preview` only
  warns, so an oversized grid can still be inspected. The deck-writing count
  reads the parts through the same call the model uses, so a wire-only
  reference (a sketch, a Part::Line), which the model leaves out with a
  WARNING, is not counted. (In review, a 2-3 GHz dipole of 16,758 cells with an
  8 m construction line in its PEC had been refused at "at least 4,093,427,212
  cells".) When a model really is over a limit, the warnings about references
  left out are shown first and carried in the refusal.
  ⚠ The same over-limit deck ends with -11, -6, -9 or exit 1 depending on the
  OS, the memory cap and the openEMS version, so no message is keyed on the
  signal. The 125 B/cell is measured on Linux openEMS v0.37.0-rc1 only
  (97-124 B, rounded up). An 8 GB machine therefore refuses grids above
  roughly 50-55 M cells without the override; the shipped horn (20.0 M cells,
  2.58 GB) still runs there.
* **The thin-body refusal pointed at the wrong fix.** It told the forum user
  to "raise MeshResolution until the cell is under 0.9475 mm" (the 2V/A of a
  whole GROUP, named by its deck id `mat1_EMMaterial001`, with no word of the
  cost), and he chose 2700. It now names the part and its material, judges
  every solid on its own (a 1 mm sheet inside a multi-solid object no longer
  hides behind the object's average), and prices the fix with the preflight's
  count: the MeshResolution that puts one cell across the part, the cell count
  and the GB. When that is more than openEMS can index or this machine can
  hold, it says so and does not tell you to raise MeshResolution.
  * A thin-walled hollow body gets "a PEC tube and a solid rod of the same OD
    are identical from outside — model it as a solid rod" (a closed shell: "a
    solid body"), priced too, but only when its bore is far below waveguide
    cut-off in the band.
  * A waveguide or horn feed is told NOT to fill. So is any tube with
    something inside its bore (an inner conductor, a dielectric or a port): it
    is a coax or feed structure, which carries a TEM wave with no cut-off. The
    refusal says so, and suggests thickening the wall outward or feeding with a
    lumped port where the line ends. (Found in review: the first version told a
    coax shield to fill itself around its own inner conductor.)
  * Each tube is measured along its own axis, so a sloped radial gets the
    right advice and price: MeshResolution 404 for a filled 10 mm, 520 mm rod
    at 150 MHz, where the old bounding-box measure gave 211, and where a 45°
    copy of the forum's 18 mm tube had read as a closed shell with a 1 m
    "bore" that must not be filled. A part whose axis cannot be read exactly
    (B-spline faces, faces at oblique angles to each other) or whose box is
    not its cross-section (a flanged tube) gets no fill advice rather than
    wrong advice.
  * Further thin parts are listed by name. With more than one refused, a
    whole-model sentence prices the thinnest part left once every fillable
    part is filled.
  * Since local refinement now resolves such parts itself (below), the
    refusal fires only where even local refinement cannot fit (a 0.01 mm
    foil, say), and it then says so first.
* **Parts picked through a group were silently left out of the model.** A
  material or port that referenced a part inside a group (what FreeCAD stores
  as `("Group", "Body004.")` when you pick it in the tree or the 3-D view)
  resolved to nothing (`Shape.getElement` only knows face and edge names) and
  was skipped without a word. On the forum J-pole all sixteen part picks
  (feed mount, shorting bar, mast parts, twelve screws and nuts) vanished; only
  the whole-group references reached the deck. That is how his back plate
  ended up in the metal: it came in with the whole 'Feed' group, and it
  bridges the feed. Picks are now resolved with `getSubObject`, placements
  included (App::Part, links). Whole groups are exported part by part, and
  every part ONCE even when a document references both a group and its
  children (without this they would be coincident duplicates); the forum model
  now reaches the deck as 19 parts. A reference that still reaches nothing (a
  stale face, an object with no shape, a sketch or edge in a volume material)
  is a WARNING naming it, in the Report view and in the solver log, never a
  silent skip. A model whose every reference fails is refused with the
  reasons. Hidden parts of a referenced group are left out, as FreeCAD's own
  group shape leaves them out, and said so. A group referenced whole beside
  picks of some of its parts gets a NOTE naming the parts it also brings in.
  Port edges picked through a group now give the port its span. (openEMS only:
  NEC2, Elmer and Palace resolve references as before; see Known.)
* **Touching parts were written as one leaky STL.** Each referenced object was
  one STL however many solids it held, so parts touching face to face left
  coincident, duplicated triangles. The forum J-pole's Feed group (two clamps
  and a back plate) had 240 edges shared by four triangles and 78 duplicated
  triangles; openEMS's reader refused 458 of them and filled the body by ray
  parity through the holes. Solids of one material that touch are now fused
  into closed solids, one STL each. A fuse that fails, runs past 30 s, or
  would leave more defects than its parts is undone (part by part, each still
  closed, with a NOTE). Every STL is checked as openEMS reads it, and open,
  non-manifold, pinched or duplicated triangles are a WARNING naming the parts.
  An open STL (an imported mesh with a hole, or a tilted sheet drawn as a face)
  is now a WARNING that it is not in the model at all: openEMS counts no grid
  point inside an open surface, so such a body used to vanish without a word
  (read from openEMS's and CSXCAD's source; the gate checks the warning, not a
  field). Tessellation is now finer where it matters: at most half a part's
  thinnest dimension and a quarter of the global cell. That binds only on
  large-radius curves (a 600 mm-radius disc at a 5 mm cell: 2.28 mm of facet
  sag before, 0.62 mm now). Small curves were already faceted finely by the
  angular limit, so the forum's 18 mm tube writes the same STL as before
  (0.034 mm of sag on its 1.2 mm wall), as does an M3 screw on its own.
* **Local refinement now reaches every thin part, and the forum J-pole meshes
  at MeshResolution 20.** Local refinement used to fill a body's whole
  bounding box at a third of its thickness, and gave up past 400 lines an axis
  or 200,000 cells. Every body of the forum J-pole crossed that, so none was
  refined at any MeshResolution, and the refusal's only remedy was a global
  MeshResolution in the thousands. Each part is now refined on its own, axis
  by axis: filled across a short axis; along a long one, only where its
  section changes (read exactly from its faces: end planes, shoulders, cones),
  graded back to the global cell at MeshSmoothRatio. There is no per-body cap.
  The whole refined grid is counted first (that count runs high; see Known).
  Past openEMS's index limit the finest parts are left at the global cell, and
  refused by name if it cannot hold them. Past this machine's RAM the model is
  refused, naming the parts that set the grid, except large dielectric parts,
  which fall back to the v1.13 mesh with a NOTE. Metal is refined to ONE cell
  across its thickness (fields inside metal are zero, and the thin-body
  refusal already used that threshold); dielectrics to three (owner ruling,
  below).
  * **The forum J-pole** (tubes as drawn; whole-'Feed' reference removed from
    the metal; back plate an εr 3 dielectric): MeshResolution 20 / 30 / 40
    gives 2,939,116 / 3,498,222 / 4,163,796 cells (0.45 / 0.52 / 0.60 GB by the
    deck's estimate), with 0.7-1.4 mm lines at the hardware. At MR 20 (with
    MaxTimesteps raised; see Changed) it ended on its −40 dB criterion after
    134,696 timesteps of 1.152 ps, in 1,208-1,573 s of solver time on 16
    threads over three runs (peak RSS 0.36 GB). VSWR at
    85/90/95/100/105/110 MHz was **1.18/1.61/1.75/1.51/1.88/3.62** in all three
    runs, against an independent hand-graded 1 mm mesh's
    1.20/1.62/1.76/1.52/1.86/3.51 (0.5 mm: 1.20/1.59/1.77/1.54/1.82/3.35). MR 40
    (4,207,320 cells with the far field off, 139,216 steps, 2,024 s, peak RSS
    0.49 GB): 1.17/1.61/1.74/1.52/1.93/3.69.
  * Local refinement moved no shipped template's grid. The horn's two wall
    STLs are now one fused STL on an identical grid, and its numbers are
    unchanged (19.29 / 18.95 dBi).
* **A lumped port could land off the metal it was drawn on, or vanish.**
  openEMS snaps each end of a lumped port to the NEAREST grid line, and nothing
  put a line there: the metal thirds rule sets lines a third of a cell inside
  and two thirds outside each face, never on it. Where an end landed therefore
  depended on MeshResolution. On a box-bar J-pole fed across a 38.7 mm gap,
  the feed end landed 4.16 mm into air at MR 100 and 2.78 mm at MR 150 (VSWR
  22.3 and 7.1 at 85 MHz, against 2.5 at MR 20-60). On the forum J-pole with
  the v1.13 writer (refusal bypassed to measure), both ends snapped to one line
  at MR 20, 60 and 120, and openEMS dropped the port. Each lumped-port end is
  now a grid line on its excitation axis at every MeshResolution; the same box
  J-pole reads VSWR 2.50 at MR 100 and 2.41 at MR 150. A thirds-rule line a
  hair from a port end is moved onto it, rather than leaving a hair-thin cell
  (which would shrink the timestep by hundreds). Geometry planes and MSL /
  waveguide ports are untouched. Every shipped template and gate keeps a
  byte-identical grid except the inverted-F family (the template, the Element
  Designer's synthesized IFA at its 2.45 GHz default, and the shipped
  `ifa_2p45GHz` example), whose feed gap now spans exactly the drawn 0.5 mm. The template's resonance moved 2.393
  → 2.423 GHz, from −2.60 % to −1.40 % against its 2.457 GHz quarter-wave
  reference; the other two moved by the same mechanism and were not solved
  separately. At EMStudio's default MeshResolution 20 (the template sets 60)
  the inverted-F used to solve as a short (0.05 + 9.52j Ω, S11 −0.02 dB);
  with the port spanning the drawn gap it now reads 46.1 − 0.4j Ω, −27.7 dB
  at 2.4966 GHz.
* **A run whose port openEMS had dropped "finished OK" with an all-NaN
  result.** openEMS reports "Lumped Element snapping failed! … skipping" (or,
  for a port outside the domain, only "Unused primitive … port_excite_1") as a
  warning and exits 0; the deck wrote `port_1.csv` full of NaN, and it loaded
  as a result. Such a run is now a failure that names the port and quotes
  openEMS, stopped as soon as timestepping starts instead of running to the end
  on a model with no source. A result file with any NaN or infinity (S11, Zin,
  the reference impedance or a transmission term, including each FullSMatrix
  excitation) is refused with the port and the first bad frequency. "Run:
  Setup failed", after which the deck used to carry on, also fails the run.
* **A lumped port drawn in air is now a WARNING.** Since its ends became grid
  lines, a port whose end touches no metal is no longer dropped by openEMS: it
  runs and returns finite S11 and impedance that describe nothing. Each end of
  every lumped port is now checked against the metal parts, and a WARNING names
  the port, the end, the nearest part and its distance (first among the model
  notes). An end within a tenth of its local cell of metal counts as touching.
  The forum model's port ends both sit on M3 screws (0.0 mm), so it gets none.
* **A waveguide sweep that started below cut-off carried NaN rows.**
  openEMS's waveguide port returns NaN below its mode's cut-off frequency, by
  design. v1.13 loaded those rows into the result without a word; this
  release's first NaN refusal (above) threw the whole run away instead and
  blamed a port "never in the simulation" (caught in review: a WR-28 run swept
  18-30 GHz, TE10 cut-off 21.08 GHz, had 7 NaN rows and 18 good samples from
  21.5 GHz up). The deck now leaves out the samples at or below the highest
  waveguide cut-off in the model, and a NOTE names the port, its mode, the cut-off and
  the samples left out. Radiation patterns asked for below cut-off move to the
  first kept sample. A band wholly below cut-off is refused before anything is
  written, naming the cut-off. A NaN below cut-off that still reaches the
  runner (a deck edited by hand) is reported as below cut-off, never as a
  missing port. The cut-off is openEMS's own, which treats the guide as air.
* **Two materials tied on Priority over the same volume are warned.** openEMS
  has no rule for that tie (CSXCAD orders primitives with an unstable sort), so
  which material filled the overlap was arbitrary: for example a dielectric
  back plate at the default Priority 10 against a PEC group that still
  contains it. The warning names both parts and both materials, with the exact
  overlap; give the one that should win the higher Priority.
* **A run cut off at MaxTimesteps is now reported.** openEMS stops at its
  timestep limit whether or not the fields have decayed, and its own "Max.
  number of timesteps was reached" line prints on every run shorter than about
  4 s of wall time, whatever the fields did. The runner now reads the evidence:
  a WARNING when openEMS measured a shortfall (quoting the dB), had to cut its
  excitation pulse, or was given fewer than three pulse lengths; a NOTE when
  nothing was measured. Both go to the Report view, `result.meta` and the
  Results dialog. One shipped gate runs truncated (`patch_stl_openems`: 30000
  steps = 2.27 pulse lengths, energy about −15 dB at the cap) and now carries
  that WARNING; see Known.
* **openEMS under the Linux FreeCAD 1.1.4 AppImage.** The openEMS venv python
  died with "No module named encodings": it inherited the AppImage's
  `PYTHONHOME`. The child environment is now scrubbed (PYTHONHOME dropped; only
  host entries removed from PYTHONPATH and only AppImage-mount entries from
  LD_LIBRARY_PATH). Measured under the AppImage's `--console`; the GUI
  AppImage runs the same AppRun but was not measured. FreeCAD 1.1.4 on macOS
  sets none of the three.
* **SolverOpenEMS.NumThreads was never read.** A value above 0 is now passed to
  openEMS (`FDTD.Run(…, numThreads=N)`; a live run printed "fixed number of
  threads: 2"). At 0, all cores as before, the deck line is byte-identical.
* **Solver errors lead with the deck's own refusal**, and a crash names the
  signal or the Windows status code, with the grid line added when it had
  scrolled out of the tail.
* **The pre-solve time estimate for openEMS now prices the grid openEMS will
  actually build**, local refinement included, with the timestep its finest
  lines set. It scored MeshResolution 20 and 2700 the same, and on the forum
  J-pole the plain bounding-box count was 13 × 13 × 25 against 2.9 M real
  cells. It is counted without writing anything (0.3 s on that model; without
  FreeCAD it falls back to the bounding-box measure). openEMS timing history is
  relearned once: the first solve of each size after the upgrade shows "no
  estimate yet".
* **Detect Solvers no longer crashes openEMS.** The version probe ran
  `openEMS --version`, which openEMS v0.37 does not accept: it printed its
  banner, then aborted on an uncaught exception. On a Linux box with
  systemd-coredump every Detect Solvers, and every validation run that probed
  it, left a core dump: 10,623 of them on the development box since July. The
  probe now runs `openEMS --help`, which prints the same banner and exits
  normally; the version shown is byte-identical. (Not yet run on the Windows MSVC build.)

### Fixed — P.368-10 ground wave on Apple silicon

* **The spherical-earth engine (the NTIA LFMF port) now replays the reference
  implementation on macOS arm64 as closely as on x86** (worst 3.18e-5 dB over
  all 2,497 oracle rows on both; the two platforms' outputs are not
  bit-identical, only the qi product the fix computes is). Every Python probed on
  Apple silicon (FreeCAD 0.21.2, 1.1.1, 1.1.3 and 1.1.4 bundles, Apple's 3.9.6,
  Homebrew 3.12.13) computes a complex multiply with a fused multiply-add. At
  ground permittivity exactly 1.0 with horizontal polarization, that tipped
  one product to the other side of a square-root branch cut: 21 of the gate's
  32 such rows came out up to 1.69 dB off (reported from the field on FreeCAD
  1.1.4, where the `lfmf` gate failed), and at other heights and frequencies
  on the same ground the Mac was up to 3.1 dB off. The product is now computed
  in real arithmetic. On x86 the results are bit-identical to v1.13.1 (9,697
  points compared on Linux; Windows x86 does the same arithmetic and was not
  run); the Mac now passes the gate under the 1.1.1, 1.1.3 and 1.1.4 bundles. The
  coverage and multistation dialogs never reached the case: they use vertical
  polarization and ground presets with εr 3-80, where Linux and the Mac agree
  to better than 1e-10 dB (worst 6.7e-11 dB, over sweeps of 4,200 and 11,200
  points of that domain).
* **The value at εr = 1.0 deliberately stays the reference's**, not the
  εr → 1+ limit (owner ruling). The reference model is two-valued there:
  εr = 1.0 and the next value up can differ by up to about 3 dB depending on
  the inputs (3.12 dB the largest measured), and an εr-just-above-1 sliver
  jumps the same way; both now identically on Linux and the Mac.
* The `lfmf` gate gains 4 checks (16 → 20), including a source check that
  catches a revert on x86, where no value check can, and a negative control
  that must fail exactly the 21 rows the Mac failed.

### Added

* **The red frequency cursor on the S-Parameters, VSWR and Impedance plots can
  be clicked, tapped and dragged.** A user on the FreeCAD forum (macOS) tried
  to drag it and nothing happened. It was not a Mac bug: on every platform the
  cursor only followed the Pattern / Pattern 3D / Currents sliders and the
  viewport scrubber, and nothing listened to the plot. Now a left click, a
  trackpad tap or a drag on any of the three plots moves the shared selection,
  so the pattern tabs, the 3-D balloon, the currents overlay and the floating
  scrubber follow. It snaps to the nearest SOLVED pattern frequency (five
  patterns, five positions), because the plots, the pattern tabs and the
  balloon must always name one frequency; for finer steps, solve with a smaller
  step in **Analysis ▸ Pattern Frequencies…**. With the plot toolbar's Pan or
  Zoom on, drags still pan and zoom. A result with one pattern, or none, has
  nothing to scrub: the cursor stays hidden and a click does nothing.
  `gui_smoke` drives the plots with real mouse events and reads the cursor back
  off the painted pixels: a drag to an interior pattern checked mid-drag, a
  press at one pattern released at another, a tap, a right click mid-drag,
  VSWR and Impedance, Pan and Zoom, a lost release and the stale release after
  it, and one- and no-pattern results. Fourteen deliberate breakages each fail
  it; the two pixel-ratio ones fail only when the check runs at a device-pixel
  ratio above 1. On a live desktop it moves the Results dialog off the mouse
  pointer, and if a real pointer still reaches the plot it re-runs that step
  once, then says "real pointer interfered — rerun with the mouse still"
  instead of reporting a wrong index.
* **The Results dialog shows a run's own warnings and notes.** An openEMS run
  records what its numbers are worth: a run that stopped at MaxTimesteps before
  the field energy reached EndCriteriaDB, an STL part openEMS will partly
  refuse, a part local refinement had to leave coarse, a reference that reached
  nothing, an equal-Priority overlap, a port in air, samples below a waveguide
  cut-off. That went only to FreeCAD's Report view, where it scrolls away under
  the solver log. It is now listed under the summary line, beside the plots it
  qualifies: warnings in amber with ⚠ (like NEC-2's thin-wire warning), notes
  in plain text, the "EMStudio: WARNING -" tag dropped. A repeated line is
  shown once (a FullSMatrix run's notes appear once, not per excitation). Past
  four of either kind the rest are counted, and hovering shows them all. A
  result with none looks exactly as before; the PDF report does not list them.
  `gui_smoke` builds the warnings with the openEMS runner's own code and checks
  the painted colours; eleven deliberate breakages each fail it.
* **A place to ask questions: GitHub Discussions ▸ Q&A** (turned on for
  EMStudioFree 2026-10-17). A user on the FreeCAD forum asked where to ask —
  the announcement thread "is not the best option" and an issue "is too much
  for asking help from the community" — and nothing anywhere answered him: the
  public README had no help section at all. Now signposted everywhere a user
  looks: first entry on GitHub's new-issue chooser
  (`.github/ISSUE_TEMPLATE/config.yml`), a **Getting help** section in the
  public README and in HELP.md (questions → Q&A; bugs → issues, with the error
  text and FreeCAD's version block; Pro licence trouble → support@ajj3.us; the
  README also points announcements at the forum thread), a **Questions (Q&A)**
  button in **Help ▸ About EMStudio**, and "Ask a question" in the product page
  footer. `gui_smoke` asserts the About box offers exactly one Questions button
  whose URL is the Q&A category (mutation: removing the button fails it).

### Changed

* **Local refinement gives metal one cell across its thickness, not three**
  (owner ruling, 2026-10-17; `writer.MIN_CELLS_ACROSS_METAL = 1.0`). For PEC,
  one line inside a wall is what makes it present, and three cells for every
  metal part made the forum J-pole a 14-hour run. Measured on it at MR 20:
  three cells for all metal is 21.8 M cells and a 0.457 ps timestep, about
  14 h on 32 threads; three for small parts and one for big ones, 8.6 M cells
  with the nuts still setting the timestep; one for all metal, 2.94 M cells
  and 25 min on 16 threads. 2V/A under-reads some walls (the nuts read 0.98 mm
  against ~1.5 mm, the mast junction 0.83 mm), so those parts get a finer cell
  than they need. A small curved metal STL part gets coarser: a 1 mm solid
  wire now has 2 cells across its diameter instead of 6. No shipped template or gated solve has refined metal, so
  nothing gated moved. One constant restores three.
* **MaxTimesteps stays a ceiling** (owner ruling). EMStudio does not raise it
  to fit the pulse; a run cut short is warned (Fixed, above). Know the number
  your model needs: the forum J-pole at MR 20 needs about 135,000 steps
  (134,696 at MR 20, 139,216 at MR 40; its pulse alone is 124,331 steps at
  1.15 ps), so the default and its saved 30000 truncate it, and the run says
  so.
* The **MeshResolution** tooltip now states the cube law (doubling it is about
  8× the cells), typical values 20-60, the 1,431,655,765-cell limit and
  ~125 bytes per cell; the **NumThreads** tooltip says it is passed to
  openEMS. FreeCAD stores a dynamic property's tooltip in each document, so
  files saved before v1.14.0 keep the old text.
* openEMS decks are longer: about 180 lines of the pasted preflight, about 25
  more when there is a lumped port, about 60 more when a part is zone-refined,
  and a print block of model notes when there are any. Nothing in the repo
  hashes deck text.
* `write_deck` is slower on detailed models (the fuse and the STL checks): 4-5
  s on the forum model on Linux, 2 s on the Mac; FullSMatrix repeats it per
  excitation. A model note appears twice in the Report view (orange at
  deck-writing time, then as a `[solver]` line when the deck prints it) and
  once in the Results dialog.

### What can change for an existing document

NEC2, Elmer and Palace solves are unaffected. For openEMS:

* **The model can hold more of what you drew.** Parts picked through a group,
  App::Part or link now reach it; before v1.14.0 they were silently missing,
  so such a document SIMULATES DIFFERENTLY. A group referenced whole is now
  exported part by part (one STL per visible child instead of one compound):
  the same union, but refinement is decided per part, so its grid and results
  can move. No template or gate uses group references, and no solve was
  compared on such a document.
* **Grids of documents with STL bodies change**: metal refined to one cell
  across 2V/A through zones (v1.13 blanketed small parts at three cells and
  skipped big ones), big dielectric parts refined at three cells axis by axis,
  multi-solid objects anchoring each solid's planes, touching solids fused,
  finer facets on large-radius curves. Results move toward the resolved
  geometry. Templates are unchanged, except the inverted-F family.
* **Some documents that ran in v1.13 now stop with a reason:** a port openEMS
  dropped, or any NaN in a result, is an error instead of a meaningless plot; a
  model whose only geometry was wires is refused (it used to run a port in
  empty space); a grid over this machine's RAM is refused unless the override
  is set; a multi-solid body with one solid too thin even for local refinement
  is refused (it used to pass on its averaged 2V/A, with the thin solid
  silently absent).
* **Some now warn where they were silent:** references that reach nothing,
  STL defects, open STLs, equal-Priority overlaps, a port end in air, a run cut
  at MaxTimesteps. A deliberately floating lumped port (a bare source used as
  an elementary dipole) now carries a WARNING; it is not refused.
* **A waveguide sweep that starts below cut-off** returns fewer points than
  FrequencyPoints, and its patterns move to the first kept sample.
* **A saved NumThreads above 0 now limits openEMS's threads.**
* **A big dielectric part on a small-RAM machine** may have its refinement
  shed (the v1.13 mesh, with a NOTE), so two machines can build different
  grids for that part. By design; metal never is.
* The first openEMS solve of each size shows "no estimate yet".

And in the Results dialog, for everyone: a stray click on a plot now moves the
shared selection, and with a 3-D balloon on screen that rewrites its VTU and
recomputes the document, which marks it modified. Clicks on the legend or the
readout box (both inside the axes) move it too. On macOS a click that only
activates the non-modal Results window may also move it; that is not measured
on real hardware.

### Known, and deliberately not fixed in this release

* **The refined-grid count runs high.** `writer._refined_floor`, which feeds
  the index budget, the RAM refusal and the time estimate, counts every cell
  stretched up to 5 % over the global cell as one openEMS will split, and
  openEMS does not: 54 × 54 × 30 against 37 × 39 × 31 on the patch template,
  3.85 M against 2.94 M (+31 %) on the forum J-pole. The bias is conservative:
  near either limit a model can be refused, or lose refinement, that would
  fit. The proposed fix counts no fill for a gap within that 5 % stretch.
* **The fill advice's "then MeshResolution N is enough" is a global-cell
  price.** Since local refinement, a filled tube is usually resolved at the
  current MeshResolution, so N is sufficient, not necessary.
* **NEC2, Elmer and Palace still drop a part picked through a group without a
  word** (the 2026-08-20 audit finding, still open for them). Porting the
  sub-object resolution needs the same de-duplication, or they would export
  parts twice.
* A direct reference to a body inside a PLACED App::Part is exported at its
  local position (pre-existing, every backend).
* The forum model keeps 3 WARNINGs: the two clamps of 'Feed > Mount' and the
  shorting bar each touch themselves along a line, and openEMS refuses those 16
  triangles. Splitting such a contact automatically was not done (warn only).
* Model notes reach the Results dialog as the deck's ASCII copy, so a part
  label with non-ASCII characters shows '?' there (the Report view shows the
  original).
* `patch_stl_openems` runs truncated (30000 steps, 2.27 pulse lengths) and its
  2 checks pass on that signal; under the MaxTimesteps ruling it is warned,
  not re-pinned. `patch_auto_openems`'s "S11 < −10 dB" passes at −10.4 to
  −10.7 dB against about 0.3 dB of openEMS's run-to-run wobble.
* **The shipped inverted-F at MeshResolution 30 runs truncated**, a second
  shipped case under the MaxTimesteps ruling (Changed). At the default
  MaxTimesteps 30000 openEMS stops with the field energy still at −0.0 dB,
  the new timestep WARNING says so, and the result is wrong: 98.8 + 50.5j Ω,
  −7.0 dB at 2.5556 GHz. With MaxTimesteps 200000 the same mesh gives
  49.1 − 0.8j Ω, −38.6 dB at 2.4524 GHz. The template's own MeshResolution
  60 does not truncate (tutorial 35 has the table).
* openEMS results are not run-to-run deterministic: the stop timestep follows
  openEMS's ~4 s wall-clock energy check (the same IFA deck: 10,434 vs 11,544
  timesteps, −26.51 vs −26.78 dB). "No result change" in this release was
  proved by hashing the decks' `--preview` grids, not by comparing two runs'
  digits.
* The dielectric thin-axis rule can still interleave with geometry planes: on
  the forum back plate a 0.4 mm cell sets the timestep (about 46 % slower than
  otherwise).
* Not run on Windows in this release: the openEMS SOLVER gates (the VM has
  no openEMS environment, so the `--help` probe on the MSVC v0.37 build is
  unverified, rc 0 expected) and `gui_smoke`. The Windows RAM reader DID run
  (`openems_preflight` 50/50 on the VM). The bytes per cell are unmeasured on
  the Windows and macOS openEMS builds.
* Three items fail on the Windows build VM on v1.13.1 and v1.14.0 alike, so
  they predate this release: `openfoam_runner_cancel` exits rc 3;
  `solver_versions` (the VM's NEC2 is nec2++ 2.3.4, the table says nec2c
  1.3.1); and `run_battery.py`'s own closing "⚠ gates that printed ZERO
  per-check lines" message raises UnicodeEncodeError when its output is
  redirected to a file on a cp1252 Windows console — the gates still ran
  and printed their verdicts; only the summary's last line is lost.
* `solver_versions` fails on the macOS build host (gmsh, nec2 and openfoam are
  newer there than the Linux-derived table); it fails identically on the Mac's
  clean master checkout, and is not touched by this release.
* EMStudio refuses at v0.37.0-rc1's limit (2^32/3 cells) whatever openEMS
  build is installed. openEMS master has since lifted that one, but its
  address operator still wraps at 2^32 cells, so the refusal stays
  conservative rather than build-aware.

### Validation

* **Gate files 115 → 117.** FAST 54 → 55: `openems_preflight` (51 checks,
  FreeCAD-free: the limit, the RAM branch on a simulated 8 GB machine, the
  pasted deck lines EXECUTED against fake grids, the PYTHONHOME scrub with a
  real-child negative control, the writer floor's reading of the model).
  SOLVER 61 → 62: `preflight_live_openems` (61 checks, FreeCAD plus the
  openEMS python: placement and name hygiene of the pasted block, the
  writer-side refusal with an empty workdir, a hand-edited 1.95e9-cell deck
  refusing itself before "Create FDTD operator" while the block-stripped
  control reaches it, dropped ports and NaN results through the real runner,
  the WR-28 band below cut-off, model notes in `result.meta`, the `--help`
  probe under a 1-byte core limit).
* `stl_mesh_openems` 18 → **140** checks: the refusal (section 4), references
  (5), overlaps and deck notes (6), port ends on the grid with the v1.13
  controls (7), watertight export (8), per-part refinement and the grid budget
  (9), coax and tilted-tube advice (10), tessellation measured on written STLs,
  ports in air and waveguide cut-off (11).
* `lfmf` 16 → 20, `solve_estimate` 25 → 32, `gui_smoke` 41 → 43 (the About
  box's Questions assertions sit inside an existing check).
* **The new checks were mutation-proven** in scratch copies of the tree, never
  the live repo, with `__pycache__` cleared and each restored file's sha256
  verified: stage by stage 33 (references and refusal), 15 (ports and NaN), 26
  (export and refinement), 16 (review fixes A) and 17 (review fixes B) for the
  openEMS writer and runner; 14 for the cursor and 11 for the run notes; and
  the preflight's and `lfmf`'s own sets. The two pixel-ratio cursor mutants are
  caught only at a device-pixel ratio above 1, so a release needs one
  `gui_smoke` leg there (this one had Linux at ratio 2 and the Mac at
  `QT_SCALE_FACTOR=2`).
* **No template moved but the inverted-F family**, proved by hashing every
  deck's own `--preview` grid, STLs and deck text before and after each stage:
  13 of 13 template and example decks and 14 of 14 gate decks byte-identical
  across the review fixes; the horn's grid identical through the fuse.

### Documentation

* The user docs describe all of the above: README and `docs/README.free.md`
  (the release summary; Getting help), HELP.md (Getting help, and a
  troubleshooting line for each new openEMS refusal, warning and note and for
  the amber lines under the Results summary), the User Manual (meshing and
  local refinement, which geometry reaches the model, port placement, the
  grabbable cursor, the run notes, troubleshooting rows), CAPABILITIES (a new
  "openEMS on your own CAD" section; `gui_smoke` 43 checks) and TUTORIALS
  (the cursor in tutorial 22; the inverted-F's measured numbers).
* **Two published claims corrected.** "The reference patch with an STL
  substrate resonates at the identical frequency" (README, User Manual): it
  resonates at 2.425 GHz against the parametric patch's 2.435 GHz, and that
  gate's run stops at its timestep cap. And the User Manual's "wire currents
  stay solved at the best-match frequency only": the Currents tab and overlay
  have scrubbed per frequency since 2026-08-07.
* `CLAUDE.md`: gate counts 117 (FAST 55 / SOLVER 62), free tree 99 public.
  Its `run_pro_freecad.sh tests/gui_smoke.py` line said "Linux: offscreen";
  under the 1.1.4 AppImage that is false (its AppRun forces xcb, so the run
  draws on the live display), and it now says so. It also records FreeCAD
  1.1.4's NotificationArea deadlock under true offscreen and the `user.cfg`
  setting that avoids it.
* `tests/validation/data/lfmf/PROVENANCE.md`: the oracle grid's 32 εr = 1 /
  horizontal-polarization rows sit on a branch cut; regenerate them only on
  plain x86-64 g++.

## [1.13.1] — 2026-10-08

> A maintenance release. The one change a Windows user sees is the Elmer
> build the Install button fetches (Changed, below): CSC's 2026-09-17
> snapshot, pinned by SHA-256, in place of `rel26.1`. The rest is test,
> tooling and record work. Published 2026-10-08 (GitHub release, site and
> Gumroad) before its full `--all` ran. That post-tag proof ran the same
> evening on the tag plus four record docs (this file, the handoff,
> `NEXT_SESSION`, `PROJECT_MEMORY`; nothing executable), on kernel 7.0.0-38
> and Elmer PPA build 202610072056: **115 ok, 0 failed, 0 skipped, 3,351
> checks, in 19,695 s**, every gate's count equal to the 2026-10-03 run's.
> The launcher's verdict is CLEAN, with the tree and the toolchain
> unchanged at exit. Before the tag:
> smoke green on the Pro and free trees, FAST 54/0/0 (2,304) and free
> FAST 40/0/0 (1,625), 0.21.2 offscreen gui_smoke 41 checks, and the 11
> Elmer gates 11/0, 193 on Linux and on Windows.

### Changed — Elmer on Windows

* **The guided Windows Elmer install now fetches CSC's 2026-09-17 build
  (upstream commit `11c118114`), pinned by SHA-256, instead of the `rel26.1`
  release zip.** The download is about 354 MB (it was about 210 MB) and is
  checked against the pinned hash before anything is extracted; the hash is
  also the one GitHub recorded for the same build in CSC's own CI. Out of
  the box, `rel26.1`'s Fortran wrapper (`elmerf90`) calls a compiler path
  that exists only on CSC's build machine, so it cannot compile an Elmer
  user function anywhere else; the new build's finds the compiler it ships
  (measured on our Windows test machine). EMStudio itself ships no user
  functions. On Windows the 11 Elmer validation gates pass on both builds
  with the same 193 checks. An existing `rel26.1` install keeps working; the
  Install button now fetches the new build.

### Tooling

* **The tooling's default FreeCAD 1.1.x is now 1.1.4** (it was 1.1.1), the
  build customers download today. `tests/run_pro_freecad.sh` runs 1.1.4
  unless `FREECAD_VER` names another build, and `tools/check_installed.py
  --run-smoke` (Pro repo) runs the installed copy's own smoke under the 1.1.4
  AppImage. Both now read the default from the runner's one `FCVER` line. On
  1.1.4: the Pro tree's smoke and offscreen GUI smoke passed on Linux, and
  its smoke passed on macOS; the installed free copy's own smoke passed; and
  its workbench registered with every command, Pro's included.
  `FREECAD_VER=1.1.1 tests/run_pro_freecad.sh …` still selects the old build.
* **On macOS, `tests/run_pro_freecad.sh` runs GUI tests in the logged-in
  desktop session instead of Qt's offscreen mode.** Offscreen on macOS has no
  OpenGL, so `gui_smoke` segfaulted the moment FreeCAD painted a 3-D view
  (in Coin3D, exit 139), on FreeCAD 1.1.1, 1.1.3 and 1.1.4 alike. The
  runner now loads the run into the user's launchd GUI domain as a one-shot
  job, which needs no administrator rights over SSH, only that the same user
  is logged in at the Mac. It passes FreeCAD's own exit code back. If the
  runner is stopped (Ctrl-C, SIGTERM, even SIGKILL) or times out, FreeCAD is
  stopped too; a job left by a killed runner is cleared on the next run. `gui_smoke` now
  passes on the macOS build host on all three builds. Forcing the old path
  (`EMSTUDIO_MAC_GUI=offscreen`) still segfaults, so the session is what
  fixed it. A Mac with no desktop session falls back to offscreen with a
  warning; `EMSTUDIO_MAC_GUI=aqua` refuses that fallback. Linux, Windows
  and console runs are unchanged.
* `tools/release.py --check` no longer fails on a box that builds no
  release artefacts just because the site deploy zip is missing. That zip is
  built on the release box and gitignored, so the Windows VM's clone of the
  site never has one, and `smoke`'s release-tool check had been red on every
  VM run since 2026-08-24. With no `dist/` zip on the box (the same test the
  Pro-zip check already uses), a missing site zip is now a loud skip. On the
  release box it is still a failure, and `--strict` refuses it anywhere.
  Reproduced in a three-clone copy of the VM's layout, then fixed.
* `tools/release.py` is now denied by the free manifest. It had only been
  left out of the include list, while `smoke` told every free-tree run it was
  "manifest-denied". `smoke` now proves the deny through the exporter's own
  `plan()`, and goes red if it is ever only omitted again.
* The FastHenry distribution builder (`tools/build_fasthenry_dist.py`, Pro
  repo) now fetches upstream **by pinned commit** `363e43e` instead of the
  moving `master` ref, **refuses** an archive that records a different commit,
  and names that commit in `PROVENANCE.txt` and in the binary zip's README.
  Nothing published changes: the pin was a no-op on the day (upstream master
  is still that commit, and the two archives carry byte-identical content
  across all 154 files). It stops a future rebuild from compiling a different
  tree while the shipped plan keeps offering the old source zip.
  ⚠ A rebuild still must go to a NEW release tag, with the plan's url, sha256
  and `source_offer` bumped together: neither zip is byte-reproducible, and
  every shipped EMStudio pins the binary's sha256.
* The builder now **refuses to build for any tag that has already shipped**
  (`refuse_live_tag()`, right after argument parsing, before anything is
  built). It used to finish by telling you to upload to the live tag, which
  would have made Install… refuse with a sha mismatch on every existing
  install. It covers every tag in `PUBLISHED_TAGS` — older installs keep
  pinning the tag they shipped with — and it **fails closed** when the shipped
  plan's tag cannot be read. The rebuild recipe is in its docstring: the new
  tag starts as an uncommitted edit on the build box, and one commit then
  moves `RELEASE_TAG`, `PUBLISHED_TAGS` and the plan's url + sha256 +
  `source_offer` together.
* An upstream archive that records **no** commit id is now refused, the same
  as one recording the wrong id. It used to be given the pinned id, which put
  an id nobody had read into `PROVENANCE.txt` and the source zip's name. The
  `"master"` / `"(unrecorded)"` naming fallbacks are gone, and the naming step
  refuses anything but the pin itself.
* `tools/free_manifest.toml` now explicitly **denies** the builder. It was only
  ever left out of the include list, which a future `tools/**` include would
  have silently undone.
* The product page's **sample battery output** (the four-line
  `$ python3 tests/validation/run_battery.py` block on ajj3.us) is now
  **generated**, not hand-typed. `tools/release.py` runs the free FAST battery
  once and rewrites the block when a *count* differs or the block is not the
  three lines it renders — the time alone is never
  compared, so an unchanged tree never forces a site upload — and it will not
  quote a run that failed or skipped anything (a loud skip; a failure under
  `--strict`). A per-gate record (each free gate's check count and a
  fingerprint of its file) sits beside the page in the site repo and is never
  deployed. New `release.py --site-only` re-measures and re-stamps between
  releases, rebuilding only the site zip. The site repo's
  `check_site_claims.py` now also compares the sample the LIVE site serves
  with the repo's. Why: the block sat at 1624 checks through v1.13.0 —
  `fasthenry_guidance` went 39 → 40 inside that release's own export, and the
  tool stamped the badge and the gate count without knowing the sample
  existed (measured on archives of both release trees: 1624, then 1625).
  The helper, `tools/site_sample.py`, is manifest-denied (`release.py` itself
  is manifest-denied too, since 2026-09-25; before that it was kept out only
  by omission from the include list).
  Every write mode now refuses BEFORE writing anything when a sibling clone
  (EMStudioFree, AJJ3-Site) is behind its upstream, on another branch, or of
  unknown freshness (a failed fetch is allowed offline — judged against the
  last fetch and named on the final line), and on any preflight failure;
  `--site-only` also refuses
  unless the free tree AND the site repo are committed and pushed (the page may
  only quote what the public repo holds, and the deploy zip is built from the
  site's working tree), and fails when it stamped nothing. `release.py`
  checks the CHANGELOG section before bumping any version surface. The fetches
  are bounded and cannot orphan a process on a timeout or Ctrl+C, and a cp1252
  console cannot crash the tool.
* New `tools/battery_proof.py` (Pro repo, manifest-denied) launches, watches
  and reads the detached `--all` **proof run** a release's CHANGELOG line
  cites: `preflight`, `launch --label …`, and `report LOG`. It replaces the
  one-off launcher the v1.13.0 proof used, which was retired because running
  it again would have RENAMED that proof's log and DELETED its verdict. The
  new tool refuses an existing log, verdict or pid file rather than rotating
  it and creates all three exclusively, so it cannot overwrite them. Each
  run's verdict is written beside its own log by a detached watcher (a
  finished-but-unreaped battery counts as exited), and the watcher re-reads
  the tree and toolchain at exit: a commit, an edit or a package upgrade
  during the run is named in the verdict as a PROOF CAVEAT. That is the
  2026-09-23 morning's defect: an apt upgrade landed mid-run. Nothing in the header is
  hand-typed any more: the gate count comes from `run_battery`, the version
  from `package.xml`, and the kernel, glibc, Python, Elmer and FreeCAD builds
  from the box. The run's relation to its tag is measured from git ("N
  commits AFTER tag v1.13.0"), where the old header said "pre-tag proof" by
  hand about a post-tag run. Preflight refuses a dirty tree, red artefacts,
  and a second battery beside a running one. "Running" includes a gate
  orphaned by killing only the runner's pid. The launch prints the
  process-group kill that stops a run cleanly, and the check recognises
  EMStudio's own layout, so other projects' test runners on the box do not
  block it. It also warns when `artefact_versions` passes having checked
  nothing. The report's verdict
  reads completeness, not just failures: CLEAN, RED, NOT CLEAN (skips, or two
  runs sharing one log), or INCOMPLETE (cut short, or no summary line). A
  CLEAN verdict carries any zero-coverage warning with it. On real history it
  reads the v1.13.0, v1.12.0 and v1.11.1 proofs as CLEAN and refuses the
  2026-09-23 morning log, where two runs shared one file. `smoke` gains a
  contract that the tool cannot rename, delete, copy over, truncate, shell out
  or run a git write verb, and that its verdict tells clean, failed, skipped,
  cut-short, summary-less, gate-missing and doubled-up logs apart. Twelve
  mutations each turned it red, among them the old launcher's real
  rotate-the-log behaviour. One review round found two bugs, both fixed: the
  contract never fed it a skipped gate, and an orphaned gate was invisible
  to the running-battery check.

### Validation

* **Six Elmer gates now run on Windows.** `bh_elmer`, `heat_ktemp_elmer`, `heat_radiation_elmer`, `heat_sigma_elmer`, `team7_elmer`, `whitney3d_elmer` wrote their
  scratch solver deck to `$TMPDIR`, or `/tmp` when it is unset. Windows sets
  no `TMPDIR` and has no `/tmp`, so all six crashed before checking
  anything. They now use the platform's temp folder (`tempfile.gettempdir()`,
  which still prefers `TMPDIR`). Measured on the Windows test machine with
  `TMPDIR` unset, in the same environment before and after: before the fix
  0 of the 6 ran; after it, the 11 Elmer gates are 11/0 with 193 checks, the
  same count as on Linux. On Linux the counts are unchanged, and the deck
  still goes to `TMPDIR` when it is set and to `/tmp` when none of `TMPDIR`,
  `TEMP` or `TMP` is.
* **The first `--all` since the double-count fix is clean, on a new
  toolchain.** Master as of 2026-09-25 (unreleased work since v1.13.0) ran
  115 gates: 115 ok, 0 failed, 0 skipped, in 21,073 s, on kernel 7.0.0-34 and
  Elmer PPA build 202609251017, both new since the v1.13.0 proof. The
  launcher's verdict is CLEAN, with the tree and the toolchain unchanged at
  exit. It executed **3,351** checks, which reconciles gate by gate with
  v1.13.0's corrected 3,232: the nine SOLVER gates that now print check lines
  add 89, `artefact_versions` adds 16 and `fasthenry_guidance` 14, and every
  other gate's count is unchanged. That includes the 23 other
  freecadcmd-routed gates, each equal to its re-measured true count, so the
  one-copy runner holds in a full run.
* **A second `--all`, on kernel 7.0.0-38 and Elmer PPA build 202609302011,
  is clean too.** Master as of 2026-10-03 (still unreleased work since
  v1.13.0; `emstudio/` is unchanged since the tag) ran 115 gates: 115 ok,
  0 failed, 0 skipped, in 19,760 s. The kernel and the Elmer build are both
  new since the run above. The launcher's verdict is CLEAN, with the tree
  and the toolchain unchanged at exit. It executed **3,351** checks, and
  every gate's count equals its count in the run above.
* `openfoam_runner_cancel` no longer fails when two batteries run at once.
  Its orphan probe and its clean-up used fixed markers (`sleep 987.653`, …),
  so one run saw the other's live child as an orphan, and one run's clean-up
  `pkill` could kill the other's test process. Every marker now carries the
  process id. Measured with two copies started 1.1, 1.3 and 1.5 s apart: the
  old gate failed the second copy every time; the new one is green at every
  offset and leaves no stray processes.
* A gate run through `tests/run_gate.py` now imports the `emstudio` of its own
  tree. FreeCAD imports the package at start-up from its Mod folder, which on
  the home box links to EMStudioPro, so a FREE-tree battery's FreeCAD-routed
  gates had been testing the Pro package. The shim now drops a start-up copy
  that is not its own tree's and puts its tree first on the path, noting the
  switch on stderr; the Pro battery is unaffected. Measured with a free-tree
  clone: the old shim imported Pro's package, the new one the free tree's. A
  new `smoke` check plants a decoy package in an isolated FreeCAD Mod folder
  and confirms a gate through the shim still imports the repo's own. It is
  red with the old shim and runs on all three smoke hosts.
* `smoke` now binds nec2++'s GPL-2 source offer to the commit its Windows
  binary was built from, as far as that can be done without a builder.
  FastHenry's builder fetches its pinned commit; nec2++ was compiled by hand,
  so its provenance is now a table with one row per published build, keyed
  by the zip's SHA-256. Each row carries the release tag and the full
  upstream `tmolteno/necpp` commit (`46f7fbd…`), taken from the release
  notes and confirmed upstream; the hashes are GitHub's own asset digests.
  The shipped zip must have a row whose tag matches, and the offer must be
  `nec2pp-source-<that commit>.zip`, so a rebuild cannot pass until someone
  writes the commit it came from. It cannot prove that commit is true:
  copying the previous row's commit would pass, and the comment says so.
  Measured against the previous `smoke.py`, which passed a new binary shipped
  beside the old source zip: the new check refuses it, accepts an honest
  rebuild, refuses each half-update, and tells you to retire the table if
  nec2++ ever moves to an upstream-hosted binary.
* **A failed check now counts as an executed check in every gate.** The
  battery's coverage count needed two spaces after `FAIL`, and 21 gates print
  their failures with one (`  FAIL - x` or `  FAIL x`): antenna_from_selection,
  assistant, coil_inductance_elmer, curved_wire_nec2, horn, n_port_smatrix,
  open_coil_elmer, pattern_sweep, pattern_vtu, pro_licence, report_pdf,
  solve_estimate, solver_progress, stl_mesh_openems, touchstone_export,
  two_port_excitation, two_port_openems, two_port_palace,
  wire_current_sharing, wire_fasthenry and wire_from_solid. So a red run's
  count dropped each check that failed, and read as less coverage than the
  gate had run. The FAIL half of the pattern now takes any whitespace; `ok` and
  `PASS` keep the two-space rule. No green-run figure moves: all 54 FAST gates'
  real output counts the same under the old and new pattern (2,304 either
  way), as do 96 saved transcripts of the 32 freecadcmd-routed SOLVER gates.
  The only lines newly counted are failure lines. A new `smoke` audit keeps
  the gates and the pattern in step. It reads every gate three ways:
  - it runs each `check()`, at any depth, in isolation for a pass and a
    failure;
  - it renders every `"ok…" if … else "FAIL…"` printer;
  - it tests every printed string that starts a line with ok, PASS or FAIL.
  Both outcomes of every gate must be read, or the audit fails; nothing is
  skipped. It went red on the old pattern (naming exactly those 21), and on
  each of ten realistic breakages: `FAIL:` in a `check()`, in a nested one,
  in an inline printer and in a second failure message; a renamed failure
  list; and new gates using another function name, a `check()` under the
  main guard, a shared helper, or logging. One review round found the
  audit's first version blind to four gates and to second printers. Fixed.
* **`run_battery --all` no longer counts the freecadcmd-routed gates twice.**
  The 32 SOLVER gates that need FreeCAD run as `freecadcmd tests/run_gate.py
  <gate>`, and that shim TEED each printed line both to Python's stdout and to
  FreeCAD's Console. Both copies reached the captured output, and the battery
  counted both. A bare `freecadcmd` run loses `print()` when the script ends in
  `sys.exit` / `SystemExit`, because Python's buffer is never flushed on that
  path; the shim's own final flush revived that copy while the Console copy
  was also there. Measured on FreeCAD 0.21.2 (Linux and macOS), 1.1.1 /
  1.1.3 (macOS) and 1.1.3 (Windows). It was not even a clean doubling. `two_port_openems` writes
  its checks to the Console itself and was counted once. Once the output
  passed the 4 KiB C stdio buffer (seen from about 9 KiB), the two writers'
  flushes landed inside each other's lines, splicing two check lines into one.
  `run_gate.py` now routes printed output to the Console only, so there is one
  writer and exactly one copy, in order and without splices. It also flushes
  the C runtime after every line, so the transcript now survives a hard exit.
  A gate that calls `os._exit` with nothing flushed, segfaults or aborts keeps
  every line on all five builds; the old tee lost everything on `os._exit`
  (Linux and macOS), and on a segfault on macOS. The Console is used only when the process is FreeCAD itself; FreeCAD
  imported as a library into plain Python keeps the ordinary stream. A failing
  gate's message still arrives once, and exit codes are unchanged. `smoke` now
  RUNS a fixture gate through the real shim under freecadcmd and counts with
  the battery's own regex, in six cases: a pass; a `SystemExit("msg")` failure
  (message once); an uncaught exception (traceback present); an integer exit
  code (kept); an `os._exit` with nothing flushed (every line present); and
  about 77 KiB of interleaved `print()` and Console lines. It used to grep the
  shim's source for the word `Console.PrintMessage`, which the doubling shim
  satisfied. Each case was negative-controlled:
  - the real old shim reads DOUBLED (22 lines for 11);
  - disabling the per-line flush loses the `os._exit` transcript (0 of 11);
  - removing the exception branch loses the traceback;
  - zeroing integer exit codes turns exit 2 into 0;
  - a stream-only variant reads LOSSY (790 for 800, spliced);
  - the fix is exact.
  FAST counts are untouched, since no FAST gate runs through freecadcmd.
  Corrected figures for the three published proofs are under Documentation.
* `smoke` now requires every self-hosted Windows install's licence source
  offer (nec2++ and FastHenry today) to sit in the **same release folder** as
  the binary: same host, same repo, same tag. It must also name a source file
  that is not the binary itself. The check it replaces compared only the tag
  NAME, so an offer on another host, in another repo's release reusing that
  tag, or simply equal to the binary's own URL all passed; measured against
  the previous `smoke.py`, all four passed, and now each is refused by name.
  Both shipped plans pass unchanged. No gate count moves (`smoke` is not a
  battery gate), so the site sample is untouched.
* Nine SOLVER gates that run under freecadcmd now print one `ok`/`FAIL` line
  per bound, so `run_battery --all` can count what they check: `dipole_nec2`,
  `isolation_nec2`, `monopole_nec2`, `patch_openems`, `patch_auto_openems`,
  `patch_n78_openems`, `patch_stl_openems`, `ifa_openems` and `pifa_openems`
  went from **0 to 89** check lines per run (11 / 8 / 6 / 18 / 5 / 10 / 2 /
  10 / 19). They used bare `assert`s, so a gate that checked nothing looked
  exactly like one that checked everything; the `--all` runs on record since
  the battery began counting (2026-08-29) name all nine in its "ZERO
  per-check lines" warning. **What they check did not
  change:** an AST comparison against the previous version finds every old
  assert condition, character for character, as exactly one check (that
  comparison was itself controlled — a moved bound, a dropped check and a
  flipped operator each read as different), and all nine were re-run on the
  real solvers and passed. A failing gate now reports every failing bound
  instead of stopping at the first, except where later checks read the failed
  one (no far field, no near-field map, nothing below −10 dB), and the three
  gates whose solve-free checks were written to fail in milliseconds still
  stop before the solve. Forced failures, one per gate plus three stops: each
  turned the gate red naming the bound, with no traceback; the `pifa_openems`
  ground-plane ladder reported all three failing rungs; the n78 and IFA
  pre-solve stops returned in under a second. FAST tiers unchanged (these are
  SOLVER gates). The battery printed them doubled (178) until the entry
  above; it now reads 89.
* `fasthenry_guidance` now proves the FastHenry release binary is COMPILED from
  the pinned download, not just that the builder fetches it: `build_binary()`
  is driven for real under a simulated Windows, with the compiler lookup
  stubbed and the download swapped for a tripwire, and must hand its archive
  to the shipping build path (`run_fasthenry_win_build(src_zip=…)`) without
  fetching anything; and `main()` itself is driven on a never-shipped tag, with
  the network swapped for a recorder, and must make exactly ONE download (the
  pinned one) and compile that archive. A positive control runs the same build
  with no archive, and it must reach the download. Negative-controlled:
  `main()` passing no archive to `build_binary()` turns the `main()` check red;
  restoring the real
  pre-2026-08-19 build code (which always downloaded) turns the check red, as
  does dropping `src_zip` from `build_binary`'s call (no earlier version of
  that call existed, so that regression is invented), and a build path that
  never downloads turns the positive control red. Builder-only, like the
  other builder checks: they skip in the free tree, whose count is unchanged.
* `artefact_versions` now checks that sample inside the site zip before every
  Pro commit: the block is a clean full-tier run, the stamped record agrees
  with it, and every free FAST gate whose file changed since the stamp is
  re-run and must still print its recorded count — so the
  v1.13.0 drift would have gone red at the first Pro FAST run on the home box
  (the record's platform) after the release, naming `fasthenry_guidance
  recorded 39, now 40`; on the Windows release box itself the watch says it
  did not re-measure. Seven controls, all on real history (each skips out loud,
  counted in the coverage line, when its history, record or platform is absent):
  the page v1.13.0 shipped with (1624) is refused against v1.13.0's measured
  run on the executed count alone; the hand-fixed page is accepted although
  its time differs; the same stale page is accepted against v1.12.0's
  measured run (the tree moved, not the page); a real CI run with two skips
  is refused, naming them; the record-vs-block verdict refuses the stale page
  naming both sums; and the re-measure re-runs `fasthenry_guidance` from its
  v1.12.0 fingerprint and reproduces its stamped count exactly; and the real
  hand-fixed block is canonical while an extra line, five malformed times
  (including a leading zero and full-width digits), a `</PRE>` closing tag and
  a second sample block on the page are each refused. Without the
  sibling clones (CI, the Mac) it skips out loud; a record stamped on another
  platform is not re-measured (counts are box-dependent), and neither are the
  gates with a FAST requirement (`p2001`, `p452`, `litz_noscipy`). A count moved by a
  non-gate file (`docs/TUTORIALS.md` drives `tutorials_doc`) or a toolchain is
  NOT seen by this watch — the gate says so every run; `release.py --check
  --strict` re-measures it. The block must be exactly the three lines
  `release.py` renders (a hand edit with the right counts is still caught, and
  `--site-only` re-renders it). Pro FAST 54/0/0, **2,301** executed checks (+16);
  the free tree is unchanged, since the gate is Pro-only.
  ⚠ Repeated rounds of sandboxed adversarial verification (mutations, real-event
  replays, refusal and crash tests, fresh reviews) found and fixed, among
  others: a refusal that fired AFTER the page and zip were written, "unknown
  freshness" read as fresh, controls that never exercised the verdict
  functions, a Windows cp1252 crash in the new warning lines, a page and zip
  written under a later FAIL, and a hand-edited block with the right counts
  left in place.

* `fasthenry_guidance` gains three checks binding the builder to the
  published source offer: the pin matches the `source_offer` filename; the
  builder **fetches** the pinned commit (the gate drives `download_source()`
  with the network swapped for a recorder and reads the URL actually
  requested); and an archive recording a different commit is refused. Eight
  more guard the rules above: a no-commit archive is refused; the naming step
  refuses every commit but the pin (empty, a wrong sha, the bare short id);
  the builder refuses a shipped tag (`main()` driven for real, the download
  swapped for a tripwire); it does NOT refuse a genuinely new tag (a positive
  control, so a refuse-everything stub cannot pass); it fails closed on an
  unreadable plan; a retired tag stays refused after the plan moves on;
  `PUBLISHED_TAGS` records the live tag; and the manifest denies the builder,
  asked of the exporter's own `plan()`. Every rule was negative-controlled —
  wherever an earlier version existed, by restoring that real code rather
  than an invented mutation — and each went red. Pro FAST 54/0/0, 2,285
  executed checks; in the free tree the builder is absent and the gate says
  `skip`, so its count is unchanged.
  ⚠ Two adversarial reviews ran before commit, and both found real gaps. The
  first draft of the fetch check read the URL *constant* and stayed green with
  the old moving-ref download line restored. Later, the naming check tried
  only an empty commit, so a guard that rejected only empty values passed.
  Also, the live-tag refusal failed open and had no positive control.

### Documentation

* The comment on nec2's source offer in `emstudio/setup/solvers.py` no
  longer claims more than `smoke` proves. `smoke` requires the source zip to
  sit in the binary's release folder; it cannot prove the zip is the
  binary's actual source, and the comment now says so.
* **Correction to the `--all` coverage figures in the `[1.13.0]`, `[1.12.0]`
  and `[1.11.1]` entries below.** Those proof runs printed **3,536**, **3,535**
  and **3,524** executed checks. The true figures are **3,232**, **3,231** and
  **3,220**. The gate verdicts (115 ok / 0 failed / 0 skipped) and the FAST
  figures are unaffected. Of the 32 gates the battery runs through freecadcmd,
  31 were counted twice (see Validation). `two_port_openems`, which writes its
  checks to FreeCAD's Console itself, was counted once: 321 routed checks were
  reported as 625, so each total was 304 high.
  These are re-measured, not halved. Every routed gate was re-run on each
  proof's own tree with the fixed runner, and all of them passed. Each count
  came back at exactly half the logged one, except `two_port_openems` at
  17 = 17. The re-runs used an isolated FreeCAD user directory, so each tree's
  own `emstudio` was imported, and today's toolchain (kernel 7.0, Elmer PPA
  202609241055).
  The same error sits in the `[1.11.1]` entry's "a 118-check gate from a
  0-check one": `antenna_from_selection` runs 59 checks.
  And `[1.13.0]`'s "Correction to the reason given in those two entries" was
  itself only half right. A bare `freecadcmd` run DOES drop `print()`, because
  Python's buffer is never flushed on its `sys.exit` path, so the earlier entries'
  "freecadcmd drops stdout" was true of bare runs. `run_gate.py`'s final flush
  revived that copy, and until now also delivered a second one. (It drops
  only when the script ends in `sys.exit` / `SystemExit`, which every gate's
  wrapper does.) The nine gates were uncountable because they asserted
  silently, which is fixed above.
* The README's v1.10.0 summary no longer says the pre-tag proof is
  "⚠ PENDING": that run finished 114 ok / 0 failed / 0 skipped in 6.05 h.
  Correction to the `[1.10.0]` entry below, which calls that run "the first
  with nothing skipped": v1.9.0's run (109 ok / 0 failed / 0 skipped) already
  was. It was the first complete run at 114 gates.

## [1.13.0] — 2026-09-19

> Pre-tag proof on the Windows work box, on the release tree before commit:
> FAST tier **49 ok / 3 failed / 2 skipped** of 54 — the three reds are the
> box's known environmental ones (`installed_copy`: the Pro overlay is one
> release stale until this ships; `solver_versions`: this box's gmsh 4.15.2 and
> nec2++ 2.3.4 are newer than the table; `openfoam_runner_cancel`: POSIX-only,
> skipped as designed) — plus `python3 smoke`, freecadcmd smoke and offscreen
> gui_smoke green on both the Pro tree and the exported free tree (the
> guided-install button set now lists fasthenry on simulated Windows). The
> `fasthenry_guidance` gate's new membership check was mutation-proven (entry
> removed → 8 FAILs; restored → PASSED). The FULL `--all` SOLVER-tier run is
> home-only; it was owed on the home box and ran after the tag — below. This
> release touches a dictionary key and text surfaces, no solver physics.
>
> Post-tag proof on the home box: the FULL `--all` battery ran complete —
> **115 ok / 0 failed / 0 skipped in 19,947.5 s** (5.54 h), **3,536 executed
> checks across 105 gates** — from a clean tree, with the toolchain written into
> the run log (kernel 6.14.0-37, glibc 2.39-0ubuntu8.9, Python
> 3.12.3-1ubuntu0.17, Elmer 9.0 PPA build 202609231028). FastHenry, the subject
> of this release, is green on both of its gates: `wire_fasthenry` 21 checks,
> `wire_current_sharing` 10. The proved tree differs from the tag in four files,
> measured with `git diff --name-only`: three handoff/decision docs and
> `tests/validation/run_battery.py`, whose only change is one
> `SLOW_GATES_TIMEOUT_S` entry. No product code moved — `emstudio/`, `pro/` and
> `package.xml` are identical to the tag. The commit carrying this paragraph
> adds only docs.
> That one entry is the whole story of the earlier attempt.
> `palace_dipole_farfield` had measured 1,622 s against the 1,800 s default —
> 11 % of margin. A first home run on 2026-09-23 was discarded rather than
> reported: two copies of the battery ran into one log, and an apt upgrade
> (glibc, Python, Elmer) landed mid-run, so it proved no single toolchain.
> Contention killed that gate at exactly 1,800.1 s in both copies; its only
> other red was `artefact_versions` in the copy launched before the 1.13.0 zips
> were rebuilt. At 3,600 s the gate passed here in 1,621.3 s.
> ⚠ The same nine freecadcmd-routed gates as v1.11.1 and v1.12.0 (three NEC2,
> six openEMS antenna gates) print no per-check line the runner can count. Their
> pass is real; their counts are the uncounted remainder. **Correction to the
> reason given in those two entries:** it is not that freecadcmd drops stdout —
> `tests/run_gate.py` tees it, and a `dipole_nec2` run under freecadcmd delivers
> every narrative line to the runner (measured 2026-09-24). These nine assert
> their bounds silently (5–21 `assert`/`raise` statements each, no `ok` lines),
> so there is nothing per-check to count.

### Added — FastHenry one-click Install on Windows

* ⭐ **Solver Setup ▸ FastHenry ▸ Install…** is live on Windows. The button
  downloads EMStudio's own command-line FastHenry build (`fasthenry-win64.zip`,
  ~0.24 MB, per-user into `%LOCALAPPDATA%\EMStudio\solvers\fasthenry`, no admin
  rights, no compiler), sha256-pinned so a silently replaced release asset
  refuses to install rather than executing. The binary and the exact patched
  source it was compiled from (upstream `ediloren/FastHenry2` at `363e43e` plus
  the LLP64 and modern-compiler fixes) sit on the same EMStudioFree release
  tag, `fasthenry-3.0.1-win64`, with both licence texts inside each zip.
* **Why now.** The assets have been published and verified since 2026-08-19;
  the button stayed deliberately STAGED outside `WIN_INSTALL_PLANS` until the
  copyright owner spoke. On 2026-09-15 M.I.T.'s licensing office confirmed, on
  Prof. White's word, that the 2003 licence text for the M.I.T. material —
  "use, copy, modify, sell and/or distribute … for any purpose" — is accurate
  and that its intent was to make FastHenry "as freely available as possible";
  FastFieldSolvers had already stated (2026-08-13) that their own 64-bit
  modifications are LGPL. Both licence texts ship inside each zip on the
  release tag; the full record lives in the EMStudioPro repo
  (`docs/launch/fasthenry-2003-licence-resolution.md`, not exported).
* On Windows the Install button **replaces** the **Build…** button for
  FastHenry (Solver Setup offers one action per backend; a download beats a
  compile). A source build by hand still works with a MinGW toolchain — Solver
  Setup prints the flags — and **Build…** remains the route on Linux and macOS,
  where no CLI is published.

### Changed

* `WINDOWS_HINTS["fasthenry"]` now leads with the Install button (the smoke
  gate requires that wording for every live plan) and keeps the warning that
  FastFieldSolvers' own Windows bundle cannot be driven as a subprocess.
* The `fasthenry_guidance` gate's "staged means NOT live" check is now the
  inverse — membership in `WIN_INSTALL_PLANS` plus the Windows-hint wording —
  and the `FASTHENRY_WIN_INSTALL_STAGED` constant is gone; the plan lives in the
  table like every other guided install.
* README, `docs/README.free.md` and the User Manual's Windows table no longer
  describe the button as pending.

## [1.12.0] — 2026-08-30

> Pre-tag proof: the FULL `--all` battery ran complete on the release commit
> itself — **115 ok / 0 failed / 0 skipped in 21,409.8 s** (5.95 h), **3,535
> executed checks across 105 gates**, per-gate counts recorded. The release was
> committed FIRST and the battery started on that commit; nothing moved during
> the run (0 modified files, 0 later commits), so the only delta between the
> proved tree and the tag is THIS proof paragraph.
> ⚠ Known and stated: nine freecadcmd-routed gates print no per-check lines the
> runner can count (freecadcmd drops stdout on exit) — their pass is real, their
> counts are the uncounted remainder. Same nine as v1.11.1; named in the log.

### Added — validated against published works

* ⭐⭐ **The external-validation record, and its public page.** Every reference
  value the validation gates anchor on was traced back to its source on the
  open web under strict rules of evidence — primary sources only for a
  CONFIRMED verdict, secondary sources merely corroborate, an agent's memory
  of a table counts for nothing, and every claimed mismatch re-verified by a
  second pass that fetched the source itself. **172 anchors: 144 CONFIRMED
  digit-by-digit against primary sources** (the official NIST scan of NBS
  TN-688, the compumag TEAM Problem 7 specification, Lyn's J. Fluid Mech. 304
  experiment, Betts & Bokhari via ERCOFTAC case 079, the Huynh thesis chamber
  column, Belden datasheets, Pozar, Balanis — read from the PDF's embedded
  vector geometry where the source is a chart — the ITU-R Recommendation
  texts, NIST CODATA), 13 corroborated-only, 8 honestly unverifiable, and
  **7 real mismatches in our own numbers — every one corrected in this
  release and published beside its correction.**
  * The machine-readable record ships PUBLIC as `docs/validation/anchors.json`;
    `tools/gen_validation.py` is the only renderer (→ `docs/VALIDATION.md` and
    the site's validation page), so the public claim cannot drift from the
    data. The page is live at ajj3.us/apps/emstudio/validation.
* ⭐ **A second horn design mode — the true Balanis optimum.**
  `design_pyramidal_optimum` solves the ch.13 chain (χ iteration on the
  realizability residual p_e − p_h itself, feed-guide dimensions included)
  for the SHORTEST horn at a target gain; the Element Designer gains a wired
  **Design mode** combo beside the existing symmetric-beam design. Verified
  on identities from fetched sources, never memory: p_e/p_h = 1 to 1e-9 with
  and without a WR-90 throat, gain round-trip within 0.015 dB, apex-limit
  aspect → √1.5.

### Fixed

* **The symmetric-beam horn synthesis now prints ONE buildable horn.** The old
  read-out quoted both per-plane optimum flares beside a1 = 1.5·b1 — a pair
  whose flares meet the axis 1.5× apart, which no single pyramidal horn can
  have; a builder taking both numbers literally could not assemble the parts.
  ρ_e now derives from the SHARED APEX (E-plane phase error lands below the
  optimum 1/4, so realized gain sits at or above the estimate); a degenerate
  sub-wavelength regime says so instead of crashing; and the "gain
  cross-check" that claimed independence is relabelled the same-model
  consistency figure it is (constant +0.163 dB by construction). Horn gate
  51 → 58 checks including a negative control proving the old ρ_e fails the
  apex condition.
* **The NEC2 pattern parsers select the requested frequency's block.** All
  three now share one `_pattern_blocks` walker: a data row must LEAD with a
  number — so nec2c's `DATA CARD No: 4 EN` trailer, which follows the last
  data row with NO blank line and sank the first fix attempt with a measured
  39.4 dB injected-row error, can never be ingested — and the single-block
  parsers pick the block NEAREST the requested frequency instead of returning
  the FIRST block of a swept file under the caller's label. Proven on real
  nec2c output: before, requesting 300 MHz returned the 280 MHz pattern
  labelled "300 MHz". The gate that had pinned the FALSE description of the
  bug now pins the true behaviour (`pattern_sweep` 88 → 89 checks).
* **The seven validation-sweep corrections**, each with its source: the LPDA
  σ = 0.06 table re-measured from Balanis Fig 11.13's embedded vector paths
  (hand-read values off by up to 0.010 in τ; the 8.5 dB contour never reaches
  σ = 0.06 — that row is now labelled the extrapolation it is); the 0.469
  sphere constant's citation corrected (the constant was always right — it is
  Churchill's SPHERE correlation; AHTT eq. 8.33 prints the 0.492 PLATE
  function); the vendored ITU engine relabelled **P.1812-8** on 15 surfaces
  (the revision actually vendored, and the one in force); "64 per-dataset
  logs" → 63 (ITU's 64th file is a combined-results CSV); the horn phase-error
  docstring s = 1/8 → 1/4; the horn aspect derivation claim; and NBS TN-688's
  own 2.16 dB dBd rounding documented beside the exact 2.15 the code keeps.

## [1.11.1] — 2026-08-30

> Pre-tag proof: the FULL `--all` battery ran complete on EXACTLY this tree —
> **115 ok / 0 failed / 0 skipped in 21,557.2 s** (5.99 h), and for the first
> time with per-gate coverage recorded: **3,524 executed checks across 105
> gates**. The battery was started AFTER the last code commit and the tag point
> IS the proved tree — zero drift, no argument needed.
> ⚠ Nine freecadcmd-routed gates print no per-check lines the runner can count
> (freecadcmd drops stdout on exit); their pass is real but their coverage is
> not independently countable yet. Named in the run log rather than hidden.

### Fixed — an audit of every gate, every function and every published claim

A three-round multi-agent audit (94 + 63 + 52 agents, every finding
adversarially refuted before acceptance, every fix carrying a before/after
control with real numbers) found and fixed:

* **38 product defects across 26 files.** The ones a user's numbers depended on:
  * **The reference impedance is per frequency end to end.** `load_csv` read
    ONE CELL (`data[0,5]`) of a per-row column, so an openEMS waveguide port's
    modal impedance was truncated to its first value and a re-save overwrote
    the deck's own column. Verified against Pozar eq. (3.22): the column now
    matches the analytic TE10 impedance to 0 Ω across WR-28; the normalising
    error at 40 GHz falls from **+40.2 % to +9.9 %**. Scalar-reference ports
    are byte-identical (sha256-verified) — no lumped/coax/microstrip number
    moves.
  * **Every Palace solve started from the GUI ran on ONE core.** `MPIRanks`
    was attached to the Elmer solver's property block and never to Palace's,
    while the Palace runner read it with a default of 1. The 18.9× released in
    v1.5.0 never reached the GUI path.
  * **Reported wind drag was 4–5 orders of magnitude low** (rendered as
    0.000 N/m): the dynamic-pressure scale already contained the area and the
    width was multiplied in a second time; the same value was labelled Pa when
    it is newtons.
  * **Licence:** a Gumroad HTTP 5xx locked out a paying customer (only network
    unreachability was forgiven); a hand-written cache record granted Pro with
    no verification at all.
  * **The Smith caption now uses the solver's own S11** instead of rebuilding
    Γ from Zin — the title's VSWR/return loss could disagree with the VSWR tab
    for any port whose reference is not the naive formula's.
  * **Nine Element Designer inputs (horn/IFA/PIFA) were connected to nothing**:
    the predicted panel and PDF described the pre-edit design while Accept &
    Generate built the edited one.
  * Also: IMD levels above third order wrong by tens of dB; a material change
    silently coarsening the FDTD mesh at metal edges; a waveguide excitation
    imposable across the wrong aperture; open-conductor inductance tens of
    times too large; a Reversed coil reported with negative L; assistant
    answers fabricated beyond the sweep edge; P.1546 optional corrections
    returning NaN; runtime-vs-dev library detection; stale material presets
    reaching the solver; and the convection estimate's provenance claim.
* **32 validation gates that could pass while checking nothing** — a skip path
  that returned success, a bare `except Exception` used as a skip, checks whose
  passing condition was a constant, and one gate asserting against its own
  stub. Each repair proven by sabotage (RED) then revert (GREEN), each
  re-verified independently. Net `check()` lines +39 across both rounds.
* **The battery itself now prints what each gate executed** — per-gate check
  counts and a total, because until now a green run discarded the only evidence
  separating a 118-check gate from a 0-check one.
* **Six published claims corrected** (site, Gumroad trial listing, the launch
  forum post, a second live forum post, README/USER_MANUAL): a false "131
  checks", a 10× overstated GPU tolerance, a licence claim the code
  contradicts, a Yagi gain range wrong at both ends, a "published −29 dB
  reference" that does not exist, and "ships in the public repo's CI" said of
  two Pro-only gates.

### Known and deliberately NOT fixed in this release

* `nec2/parser.py` multi-block selection (latent; no shipped caller reaches
  it): the attempted fix injected a spurious pattern row at θ = the EN card
  number — a measured 39.40 dB error on the NORMAL path — and was reverted. A
  correct fix needs a terminator that also breaks on the data-card echo.
* `antenna/horn.py` circular gain cross-check and flare geometry: real, but
  the candidate fix changed the SHIPPED horn's aspect ratio and beam symmetry —
  a validated, published anchor. Held for an explicit design decision.

## [1.11.0] — 2026-08-27

> Pre-tag proof: the FULL `--all` battery ran complete on this release's code
> — **115 ok / 0 failed / 0 skipped in 22,007.2 s** (6.11 h), the first
> complete run at 115 gates and again with nothing skipped. Slowest rungs:
> `openfoam_bundle` 4,120 s, `openfoam_ras_solid` 3,416 s, `openfoam_wind_ras`
> 2,982 s, `openfoam_cht_convection` 2,570 s, `openfoam_solid` 2,494 s,
> `palace_dipole_farfield` 1,640 s, `horn_openems` 1,346 s.
>
> ⭐ **And for the first time the proved tree needs no AST argument.** The run
> started on `4fb6771` and exactly one commit landed during it, 63 s in:
> `b00b648`, whose ENTIRE diff is `docs/NEXT_SESSION.md` — one file, 12
> insertions, 2 deletions, a handoff note saying the battery was running. No
> gate reads that file: grep across `tests/`, `tools/` and `emstudio/` finds
> only two prose mentions of the NAME, inside `wind_dialog.py` and
> `wire_extract.py`, and neither opens it. Nothing in the battery could
> observe the change, so every executable byte the run touched is a byte that
> is tagged.
> ⚠ v1.10.0 had to strip docstrings and blank string constants from both ASTs
> to say something *weaker* than this. A one-file docs diff you can print in
> full is the stronger evidence and the cheaper one — the difference is that
> this run was started on the final tree instead of alongside the work.
>
> ⛳ **Cut as 1.10.1 and renumbered to 1.11.0 when the Smith chart went in**,
> because that is a new tab a user opens — a feature, not a patch. The rest of
> the release would genuinely have been a patch: validation depth (a measured
> ground-plane TREND where there had been one measured point), documentation
> that should always have existed, and two gates watching less than they
> claimed.

### Fixed
* **The installed-copy gate (C14) could not see a Windows or macOS install —
  the one platform-blind spot in a gate written to watch installs.** Its
  `INSTALL_DIR`/`OVERLAY_DIR` and its battery requirement both hard-coded
  `~/.local/share/FreeCAD/v1-1/Mod/...`, so on any non-Linux box the
  `path:` prerequisite never matched and the gate SKIPPED — silently, and
  exit 0. Measured on the Windows work box 2026-08-27: the Add-on-Manager
  copy was at **v1.0.0, ten releases behind**, and the Pro overlay at
  **0.99.0**, with every gate on that box green. C14 exists precisely
  because an install rotted unwatched; it was still rotting, one platform
  over.
  Fixed by resolving the Mod directory PER PLATFORM in
  `run_battery.freecad_v11_mod_dir()` — three branches, because `os.name`
  is `"posix"` on macOS AND Linux — with a new `freecad_mod:` requirement
  kind. The gate, the requirement and `tools/check_installed.py` all call
  that ONE function, so the layout lives in a single line and the
  requirement cannot disagree with the gate about where the install is.
  ⛳ The Windows root is ground truth (FreeCAD 1.1's own
  `getUserAppDataDir()` on the work box); the macOS root is the documented
  bundle layout and is **unverified from here**, so the resolver returns the
  first candidate that EXISTS — a wrong guess makes the gate skip honestly
  rather than read the wrong tree. The gate now prints the layout it matched.
  3/3 mutations caught, including a faithful revert to the hard-coded Linux
  path (which reproduces the original silent skip) and removal of the
  Windows branch alone.
* **`tools/check_installed.py --run-smoke` returned a hard FAIL on Windows
  and macOS** for the non-reason that they do not use AppImages — it globbed
  `~/Downloads/*.AppImage` on every platform. A false red claiming the
  customer copy is broken when nothing was looked for. `find_appimage()` is
  now `find_customer_runtime()` with all three platforms, and an absent
  runtime is a SKIP, not a failure. Verified live: the deep run now executes
  the installed tree's own smoke under Windows FreeCAD 1.1 and passes.

> ⚠ Rename this heading on release — the step that was missed through the whole
> of 1.0.0 once already.
> ⚠ Before tagging, grep `docs/CAPABILITIES.md` for **UNRELEASED** and replace
> every marker with the real version — 1.10.0 carried six of them. ⚠ And grep
> case-INSENSITIVELY: 1.10.0 also found a lower-case `(unreleased)` that had
> been public since v1.1.0.

### Added

* ⭐ **A Smith chart — Results ▸ the new "Smith" tab.** The impedance locus on
  the unit disc with the constant-R/X grid, VSWR 2 / 1.5 / 1.2 rings, markers
  for the sweep's start and end so the direction of increasing frequency is
  readable, and a star on the best match. The title states Z, VSWR, return loss
  and whether the load is inductive or capacitive. **Tutorial 37** teaches
  reading it — including the distinction the chart exists to make and the S11
  dip cannot: *resonant* (crosses the real axis) is not *matched* (crosses it
  at the centre).
  * **Hand-rolled, and deliberately no new dependency.** All three Smith
    packages on PyPI (`pysmithchart`, `scikit-rf`, `mpl-smithchart`) are
    **absent from FreeCAD's bundled Python**, so any of them becomes an
    install-time dependency on three platforms whose bundles differ — the risk
    `requirements.txt` already argues about for scipy — and scikit-rf pulls
    **pandas** in to draw a chart. Against that, the mathematics is a Möbius
    transform and two circle formulas. `docs/PLAN.md` named scikit-rf for
    "S-params/Smith" at the start of this project and it was never adopted;
    `emstudio/post/smith.py` now records why.
  * ⚠ **The chart is normalised to the PORT and says so.** The centre means
    "matched to this port's reference impedance", not "50 Ω" — on a 75 Ω or
    100 Ω port an unlabelled chart is actively misleading, so z0 is printed in
    the title and carried in every read-out.
  * ⚠⚠ **The gate is built around the fact that almost every true statement
    about a Smith chart is an identity**, and an identity satisfied by
    construction cannot be the only check. So the load-bearing tests are cross
    ones: the circle geometry is verified by sampling thousands of real
    impedances, mapping each through Γ and confirming the images land on the
    circle the closed form independently predicts (1e-12); VSWR is checked
    against `SweepResult.vswr()`, the number the VSWR tab has shown since
    v0.8.0; and return loss must be the exact negation of `s11_db()`, because
    both sign conventions are in circulation. Mutation-proven four ways — and
    the wrong-circle-radius mutation is caught by *only* the cross-check.
  * ⚠ **A `gui_smoke` check that counts what was actually drawn**, because a
    tab that constructs is not a tab that drew anything. Its first version was
    itself vacuous: it read `ax.lines[0]`, which is the real-axis rule, and
    reported "2 locus points, max |Γ| 1.000" for a 41-point sweep — green while
    asserting nothing. It now finds the locus by label and asserts the point
    count matches the sweep. **Caught only because the check prints its
    coverage instead of just PASS.**

* **Every GUI command is now documented, and a gate keeps it that way.** Seven
  of the fifty registered commands had no row in `HELP.md`'s command table —
  the file a user opens to find out what a command does — and none was
  described anywhere else in it either. Two were recent headline features:
  **`Solve Wind Loading`, which v1.9.0 was NAMED for** (the file's five "wind"
  hits were every one coil *winding*), and the **`Filter & Diplexer Designer`**
  from v1.3.0, extended by A4 in this very release, which had only the word
  "diplexers" in a Pro blurb and no `USER_MANUAL` section either. Also
  `Show Convection Field in 3-D View`, `Wave Ports from Selection`,
  `Show Results`, `Assistant` and `EMStudio Pro — install / activate`.
  All seven now have rows.
  * The class is closed by a check in `doc_counts`: every `"MenuText"` in
    `commands.py` must be a HELP.md row or be named in `MERGED_HELP_ROWS`, the
    declared allow-list for rows that deliberately cover several commands
    (three rows cover eight commands between them — a merged row is good
    documentation, not a gap). Mutation-proven three ways; renaming a merged
    row fires TWO failures, the stale allow-list AND the commands it silently
    stopped covering.
  * ⭐ **Why two sweeps missed this.** v1.10.0 ran 157 subagents over the docs
    and confirmed 97 findings, and none was this one. Both rounds hunted claims
    that were **wrong** — stale versions, stale counts, tier errors, superseded
    measurements. **A missing row makes no false claim**, so a staleness sweep
    is structurally blind to it: absence is visible only against an INVENTORY,
    never against a diff with reality.
  * ⚠ It lives in `doc_counts` rather than a new gate file deliberately — a new
    free-side gate would have moved the public gate count 96 → 97 and forced a
    site redeploy to keep `artefact_versions` green. Gate count is unchanged.

* ⭐⭐ **The measured radiating anchor is now a measured TREND** (bucket B, item
  B-i, rung 1 — the epic's anchor, not the epic). `pifa_openems` solves the
  published anchor PIFA on **four** ground-plane sizes and checks each against
  the chamber column of Huynh's Table 5-1, plus the shift against our own 80 mm
  solve:

  | ground | ours | measured | error | shift ours | published | delta |
  |---|---|---|---|---|---|---|
  | 20 mm | 2458.3 MHz | 2440 | **+0.75 %** | +29.64 % | +28.96 % | +0.68 pp |
  | 40 mm | 2023.6 MHz | 1987 | **+1.84 %** | +6.72 % | +5.02 % | +1.70 pp |
  | 80 mm | 1896.2 MHz | 1892 | **+0.22 %** | — | — | — |
  | 100 mm | 1873.7 MHz | 1886 | **−0.65 %** | −1.19 % | −0.32 % | −0.87 pp |

  ⚠ The closed form returns **1873.7 MHz for every one of them** — it has no
  ground-size term at all. "On a handset the chassis is part of the antenna"
  stops being a warning printed beside a number and becomes a checked fact.
  `makePIFA` gained a `ground_m` parameter; the engine gained
  `GROUND_LADDER_MEAS_HZ`.

* ⚠⚠ **Two corrections that only came from reading the source, and both would
  have produced a WRONG gate.**
  * The **+18.3 %** ground-plane shift this project has quoted since A2 is
    Table 5-1's **COMPUTED (IE3D)** column, not its measured one — 2343 MHz at
    L = 20 against 1980 MHz at infinite ground. `pifa-anchors.md` said "Table
    5-1 MEASURES it" and then quoted three numbers, of which **none** came from
    the measured column (the 2.4 : 1 bandwidth spread is computed too, and the
    table publishes **no measured gain at all**). Gating against it would have
    been a solver-vs-solver consistency check — exactly what tutorial 34 warns
    about for the n78 patch. The measured pair is both stronger and larger:
    **+29.0 %**.
  * **The trend is NOT MONOTONIC.** Measured resonance falls as the ground
    grows only to a minimum at **L = 100 mm**, then rises again (1899 MHz at
    120, 1942 at 140). "Bigger ground, lower resonance" is the assertion a
    reasonable person writes from the summary, and it is false. The gate pins
    the honest form: the minimum has not been passed at 80 mm.

* ⚠ **And the obvious cheap gate would have measured noise.** The 80 mm and
  100 mm rows differ by **6 MHz** while this gate's own mesh spread across
  MeshResolution 20–90 is about **30 MHz** — five times larger. The 20 mm rung
  moves 548 MHz, roughly 18× the spread, which is why the ladder is anchored
  there and why the gate carries an explicit floor.

* ⚠ The ladder asserts **resonance only, never match depth**. The published rows
  re-match the probe at every ground size (px 1.7 → 3.5 mm) and `makePIFA` holds
  the feed fixed, so the 20 mm rung reaches only −9.55 dB. Comparing S11 across
  the ladder would be comparing two different experiments. Mutation-proven four
  ways.

## [1.10.0] — 2026-08-26

> Pre-tag proof: the FULL `--all` battery ran complete on this release's code —
> **114 ok / 0 failed / 0 skipped in 21,789.9 s** (6.05 h) — the first complete
> run at 114 gates, and the first with **nothing skipped**. Slowest rungs:
> `openfoam_bundle` 4,148 s, `openfoam_ras_solid` 3,412 s, `openfoam_wind_ras`
> 2,945 s, `openfoam_cht_convection` 2,564 s, `openfoam_solid` 2,450 s,
> `palace_dipole_farfield` 1,645 s, `horn_openems` 1,297 s.
>
> ⚠ Work continued while it ran, so that tree is not byte-identical to the tag.
> The difference was measured rather than asserted: an AST comparison with
> docstrings stripped and string constants blanked shows **no executable logic
> changed in any solver path**. What moved is documentation, docstrings,
> comments and UI/guidance string literals, plus two test/tooling files
> (`tests/validation/pro_teaser.py`, `tools/release.py`). The only two
> executable deltas anywhere in `emstudio/` are one extra `.format()` argument
> in a Windows install hint and one teaser bullet split into two — neither on a
> path any SOLVER gate walks, and both re-covered by the FAST battery and
> `gui_smoke`, re-run green afterwards.

### Added

* **A 5G sub-6 worked example: band n78 at 3.5 GHz** (bucket A, item A1) —
  the same patch template on the same 1.524 mm RO4003-class board as the
  2.4 GHz example, moved to the centre of 5G NR band **n78 (3300–3800 MHz)**,
  so frequency is the only variable between the two documents. New example
  `examples/patch_n78_3p5GHz.FCStd` (W 28.94 mm, L 22.78 mm, inset feed
  3.16 mm) and **tutorial 34**. No template code changed — this is
  configuration on machinery that already shipped, which is what the triage
  scoped it as.
* **New SOLVER gate `patch_n78_openems`** — 110 gate files now (FAST 52 /
  SOLVER 58), free tree 92. It pins three things, each mutation-proven
  individually: the FDTD resonance lands inside the synthesiser's stated
  ±5 % window (measured **3.3950 GHz** against a 3.5 GHz design, −10.7 dB,
  6.85 dBi boresight); the ±5 % window itself lies **inside n78**, so the
  analytic designer cannot put an n78 patch out of band even at its own worst
  case; and the −10 dB bandwidth stays **below n78's 500 MHz**, which is the
  gated form of the tutorial's central limitation.

* **A2 complete: the handset elements, and the project's FIRST radiating
  anchor against MEASURED hardware.** Two engines (`emstudio/antenna/ifa.py`,
  `emstudio/antenna/pifa.py`), two templates, two solver gates
  (`ifa_openems`, `pifa_openems`, both mutation-proven), 13 analytic checks in
  `element_designer`, two examples and tutorials 35-36. 112 gate files
  (FAST 52 / SOLVER 60), free tree 94.
  * **PIFA: 1.8962 GHz against a published anechoic-chamber measurement of
    1.892 GHz — +0.22 %.** Every other radiating gate here compares against
    something computed; this one is checked against a real antenna somebody
    measured. Every grid from lambda/20 to lambda/90 lands within 1.3 %.
  * **Inverted-F: rebuilt from openEMS's own published example**, resonance
    2.3934 GHz against a quarter-wave rule's 2.4573 (-2.60 %), -26.5 dB,
    Zin 54.76 +1.40j, and 211 MHz of -10 dB bandwidth covering the whole
    2.4 GHz ISM band -- ten times the n78 patch's 21 MHz.
  * ⚠⚠ **The finding: the shorting plate's POSITION is worth 7.6 %, and no
    closed form can see it.** The standard PIFA equations have no term for
    where along the edge the short sits. Centred solves at 2.0370 GHz, at the
    edge at 1.8930 GHz, and the formula returns 1873.7 MHz for both. A PIFA
    built to exactly the right dimensions with the short in the wrong place is
    wrong by more than the formula's own stated accuracy, with nothing
    analytic to warn you. Found by chasing a 7.7 % discrepancy instead of
    tuning it away.
  * ⚠ **The two antennas fail differently.** The inverted-F has a 0.5 mm port
    gap, so at the default grid it solves as a dead SHORT while still
    reporting a dip at the right frequency -- its gate asserts feed-point
    IMPEDANCE, because a resonance-only check passes a shorted antenna. The
    PIFA has no such trap. Do not copy the warning across.
  * **Both now have an Element Designer page** -- Tools ▸ Element Designer,
    families **Inverted-F, printed** and **PIFA**: frequency and board (or
    plate) in, a dimensioned element and a ready-to-run analysis out, with the
    fine mesh already set. The PIFA page shows both limiting branches of the
    interpolation alongside the answer, and both pages state their limits on
    screen -- the IFA's mesh trap, the PIFA's short-position sensitivity, and
    the element-is-not-a-phone caveat on both.
  * ⚠⚠ **Four family dispatchers in `element_dialog.py` fell THROUGH to the
    wire branch on an unknown family key** -- `_recalc`, `_build_verify_analysis`
    and `_generate` would have synthesised, solved and BUILT a dipole under
    whatever family heading was on screen, and `_family_changed` indexed a
    literal dict so it raised KeyError inside a Qt slot. All four now refuse
    and name the family. gui_smoke drives a deliberately bogus family key to
    prove they refuse.
  * ⚠ **A check written here was vacuous and a mutation caught it.** The first
    version asserted `pages.currentIndex() == _PAGE_INDEX[fam]`, which compares
    the map against itself and passes for any value in it -- pointing the IFA
    family at the LPDA page still passed. It now asserts the title of the page
    actually on screen. Negative-control every new check.

* **A3: Palace's far field is read back at last.** `palace/parser.py` gains
  `parse_farfield` (Palace's `farfield-rE.csv` -> the shared `FarFieldResult`)
  and `farfield_directivity_scattered`; the writer gains `farfield_grid`, which
  requests explicit angles instead of an `NSample` spiral; the runner reads the
  pattern back after every driven excitation. New FAST gate `palace_farfield`.
  113 gate files (FAST 53 / SOLVER 60), free tree 95.
  * Checked against TEXTBOOK physics rather than a golden file: broadside
    **+2.222 dBi against the half-wave dipole's analytic 2.151** (+0.07 dB), a
    **36 dB** axial null, and a broadside phi-ripple of 0.42 dB which is mesh
    asymmetry rather than antenna behaviour.
  * ⚠⚠ **It is DIRECTIVITY, not gain.** Gain needs the power accepted at the
    port; directivity needs only the pattern. They coincide for a lossless
    radiator and not otherwise, so `meta["quantity"]` records it and the gate
    asserts the label is still there.
  * ⚠⚠ **A peak of samples UNDER-READS, and the naive comparison blames the
    solver.** On Palace's own 100-point spiral reference the ANALYTIC pattern
    reads 1.489 dBi against its true 2.151 -- the sampling alone costs 0.66 dB.
    Palace's data reads 1.691, i.e. +0.20 dB against the sampling-matched value
    but -0.46 dB against the textbook one. That is why EMStudio asks for a grid.
  * ⚠ **Palace deduplicates the poles and is right to**: 456 requested angles
    return 410 rows (456 - 2*23), because at theta 0 and 180 every phi is the
    same direction. A parser demanding `rows == Nt*Np` rejects valid output --
    the first version of ours did.
  * ⚠ **The two directivity estimators are not interchangeable**, and the gate
    pins it: the spiral estimator assumes equal solid angle per sample, so on a
    lat/long grid it overstates by 1.15 dB. Written the other way round first.
  * 🔴 Still open: no shipped template produces a radiating Palace domain, so
    there is no click-path yet. The plumbing is complete; the geometry is not.

* **A4 (Pro): the Filter & Diplexer Designer costs the BUILD, not just the
  ideal.** `filters.response` takes `q_ind` / `q_cap`, rebuilds the ladder from
  physical elements carrying series `R = |X|/Q_u`, and returns
  `dissipation_loss_db` and `reflective_loss_db` beside the total. The Pro
  dialog gained both Q inputs and reports how much of the insertion loss is
  actually burnt in the parts — a different failure, with a different fix, from
  mismatch. 43 checks in `system_filters`, mutation-proven.
  * Anchored to the standard midband estimate `IL ≈ 4.343·Σg/(Q_res·FBW)`:
    **0.7 % at Q 100, 0.08 % at Q 1000, 0.02 % at Q 5000**. The gate asserts the
    agreement IMPROVES with Q — the convergence signature of a first-order
    formula, which a fitted constant would not have.
  * ⚠⚠ **The Q in that formula is the RESONATOR Q, not the component Q**, and
    the difference is exactly a factor of two. Every band-pass arm holds both an
    inductor and a capacitor, so equal component Qs give
    `1/Q_res = 1/Q_L + 1/Q_C`. Our loss came out at precisely 2.000x the
    estimate until that was understood; both halves are now gated.
  * ⚠⚠ **Finite Q abolishes infinite rejection.** A lossless parallel-LC is an
    ideal open at its own resonance, which is why an ideal bandstop reports ∞ dB
    at the notch centre. Any real part makes it finite, so a real notch has a
    DEPTH. Gated both ways.
  * ⛳ Opt-in and byte-identical: with no Q given the response is exactly the
    lossless ladder it always was, without the extra arrays, and the dialog
    says so out loud rather than implying a build number it cannot know.

* **A5 (Pro): the Array Designer is no longer linear-only.** A Geometry
  selector adds **Planar** (rectangular Nx x Ny grid) and **Circular** (N on a
  ring), driving the `planar_array_factor` / `circular_array_factor` that have
  been shipped and gated since S5 — UI over a gated engine, no new physics, as
  scoped. Both take 2-D steering (theta0, phi0); the grid tapers per axis and
  the ring around itself; a ring whose arc spacing exceeds lambda/2 says so.
  * ⚠⚠ **The live NEC2 Verify, the 3-D overlay and the pattern export all build
    a LINEAR row of dipoles.** All three are disabled for the 2-D geometries
    AND refuse if called anyway, because a slot is still reachable from a
    script or a shortcut. Verifying a linear array and reporting it as the
    planar one on screen is exactly the wrong-answer-that-looks-right class
    found in the Element Designer's family dispatchers. gui_smoke calls the
    refused paths directly; mutation-proven — dropping the refusal makes the
    smoke run launch a real solve and hang, which is the defect made visible.
  * The read-out states its own limits: analytic array factor, isotropic
    elements, no mutual coupling, no element pattern.

* **A6 — the polish day: all seven items.**
  * **GitHub issue templates** (`.github/ISSUE_TEMPLATE/`) — the bug form asks
    for the validation-gate output, because every documented number names a
    gate and that output is the fastest possible bug report; the feature form
    asks whether a published reference exists, because that is usually the
    difference between "planned" and "shipped".
  * **The shipped Ka-band horn is FINDABLE.** `horn.py` had a gate, a template
    and tutorial 33 since v1.5.0, yet `element_picker` and the Element Designer
    contained zero horn references — a validated capability nobody could reach
    from the designer. It is now a family: frequency + target gain in, the
    optimum-flare aperture out, with the two independent gain routes
    cross-checked on screen. ⚠ Create and Verify are OFF for it and say why —
    the shipped builder makes the VALIDATED reference horn, not an arbitrary
    one.
  * **Four stale or over-promising doc claims fixed.** ROADMAP §4's "Work to
    add" described work that had SHIPPED, in the future tense, contradicting
    its own header 40 lines above. The ROADMAP no longer sells Pro on "the
    optimizer (the real value)" — that is deferred and unbuilt, and selling a
    shipped tier on an unbuilt feature is the one marketing error this project
    cannot afford. The USER_MANUAL no longer calls deferred Palace work "the
    next Palace slices". CAPABILITIES' gap roadmap is synced.
  * **The B-H "small future slice" promise is SIZED** rather than left floating:
    a day's work, deferred not scheduled, because nothing gates transient B-H
    against a measured waveform — with an explicit re-open trigger.

* **A3 is fully closed: Palace radiates, end to end, from our own geometry.**
  `gmsh_box.write_geo_dipole_open` builds an open radiating domain — two
  cylinder arms on the Z axis, a flat rectangle filling the feed gap as the
  lumped-port surface, and an absorbing sphere as the single far-field group.
  New SOLVER gate `palace_dipole_farfield` runs the entire chain (our mesh, our
  config, Palace, our parser) and checks it against the closed form for a
  half-wave dipole: broadside **+1.821 dBi against 2.151 analytic (−0.33 dB)**,
  a **19.4 dB** null on the dipole axis, and **0.083 dB** of phi ripple.
  114 gate files (FAST 53 / SOLVER 61), free tree 96.
  * ⚠ **Three mesh constructions failed before one worked**, and all three are
    recorded in the source so they are not re-attempted: embedding the port
    face with `Surface{} In Volume{}` fails to recover the boundary mesh;
    fragmenting arms, port and sphere together gives overlapping facets; only
    cutting the conductors out FIRST and then fragmenting the port into the
    resulting air volume meshes.
  * ⚠⚠ **The first surface tagging produced a zero-element `radiation`
    group.** An empty physical group is silently legal in gmsh, and Palace
    would have run happily with NO absorbing boundary — a closed metal box that
    cannot radiate, reported as a successful solve. The gate counts elements in
    every group rather than trusting that the groups exist.
  * ⚠ A graded mesh field over the whole antenna was tried and ran past ten
    minutes without finishing; the two scales (a gap ~1/400 of a wavelength in
    a domain three wavelengths across) are handled by a plain min/max instead.

### Fixed

* **Tutorial 3 named a button that does not do what it said.** Its "design
  your own" step pointed at **Templates ▸ Template: Patch Antenna**, claiming
  it "asks for frequency, dielectric constant and substrate height" — that
  command calls `makePatch()`, the fixed 2.4 GHz tutorial geometry, with no
  dialog at all (`emstudio/commands.py:1442-1461`). The parameterised route is
  **Tools ▸ Element Designer**, family Patch, and both tutorials now say so.
* **Tutorial 6 still called 2.435 GHz "the real ceiling"** for gated radiating
  structures — true until v1.5.0 and retired by `horn_openems` at 30 GHz;
  `docs/CAPABILITIES.md` had already been corrected and the tutorial had not.
  Both of its ceiling passages now name the actual ladder — which A2 has since
  grown to **five** rungs (1.892 / 2.435 / 2.45 / 3.5 / 30 GHz) — and, more
  importantly, say that the rungs are **not equally strong**: the PIFA is
  against a MEASUREMENT, two reach outside this project for their reference,
  and the n78 one does not.

* ⭐⭐ **TWO TIER ERRORS in the manual the free tier ships.**
  `docs/USER_MANUAL.md` is exported to the public repo, and it described the
  **System Matching Designer** and the **Array Designer** as "part of the
  **free** EMStudio core". Both are Pro — `tools/free_manifest.toml` denies
  `matching_dialog.py` and `array_dialog.py`, neither file exists in the free
  checkout, and `HELP.md` marked both Pro three rows apart. `docs/ROADMAP.md`
  carried a third copy ("FREE-CORE tier like the rest of §7 so far"). A free
  user reading their own manual would have concluded a documented dialog was
  missing from their install. All three now carry the house Pro marker.
* **A sentence in `docs/CAPABILITIES.md` was cut in half.** A4's finite-Q block
  had been spliced into the middle of "the free build shows a teaser in its …
  place", leaving ten lines of orphaned text in both repos. No gate could see
  it: every gate here checks numbers, not prose continuity.
* **The public issue template's second link 404'd.** A6's
  `.github/ISSUE_TEMPLATE/config.yml` pointed "what is deliberately not
  planned" at `docs/ROADMAP.md`, which is Pro-side and not exported — dead for
  every user who clicked it, in the repo it was written for. Repointed at
  `docs/CAPABILITIES.md`, which is exported and carries the not-planned rows.
* **A ninth `UNRELEASED` marker, missed because it was lower-case.** The §8a
  solved-convection row in a PUBLIC capability matrix had read
  "✅ validated (unreleased)" since v1.1.0. Stamped `v1.1.0`.
* **"openEMS has no one-click install on any platform" — false since v1.8.0**,
  and repeated in four places, one of them written last session and one of them
  a `TUTORIALS.md` editorial note holding the claim up as good practice.
  Windows has had the one-click Install button for three releases; Linux is a
  source build and macOS is Homebrew, and the docs now say exactly that.
* ⭐⭐ **A FALSE NUMBER IN THE PAID PITCH.** `emstudio/ui/pro_teaser.py` told
  buyers "the plausibility gate is **131 checks**", in a box headed *"Measured,
  not claimed"*. The gate produces **164**. `tests/validation/pro_teaser.py`
  asserts the `proof` key EXISTS and never reads the number inside it, so a
  gate that checks the claim's shape did not check the claim.
* **The About box carried the tier error too**, in a file that ships
  byte-identical to the free tree: "a free, open-source workbench … carries
  array design, impedance matching, filters". Now names those as the §7 System
  Designer, in Pro.
* **The second public issue form 404'd as well.** `feature_request.yml` also
  pointed readers at `docs/ROADMAP.md`; fixing `config.yml` did not fix it.
* **Windows OpenFOAM guidance was a superseded measurement.** Four strings
  still said native Windows had "no install at all" and routed users to WSL2
  and its Administrator step — the native build has been the RECOMMENDED,
  no-admin, per-user route since 2026-08-08.
* **Stale UI strings**: the Element Designer's window title and the Element
  Designer / Array Designer / Solver Setup tooltips, plus six package
  docstrings (Palace's "eigenmode only", `templates` as "placeholder",
  `system` as "slice S1, GUI in later slices") and the addon-publishing guide,
  which told a reader to paste the **private** repo's URL into the Add-on
  Manager and still said EMStudio was "not submitted".
* **Counts that had drifted and were checked by nothing**: the Element
  Designer's family list said **five** in six places (it is **eight**); the
  site said **fifteen** example documents (**nineteen**); the site's quoted
  battery transcript was a **v1.2.0** run; the site deploy artifact was called
  **51 entries** in four files (it is **46**, and has been since the release
  tool started deriving it from `git ls-files`); `package.xml` carried a
  `<date>` of 2026-08-10 that nothing bumps; and four `OUTSTANDING_SWEEP`
  items and four `ROADMAP` items still described A5/A6 work as future.

### Gated, so it cannot rot again

Three surfaces quoted numbers that a gate DERIVES while nothing bumped or
checked them. That class produced the false 131 above, so all three are closed
rather than merely corrected (AJ's call, 2026-08-26).

* **`tests/validation/pro_teaser.py` now checks the NUMBERS, not just the
  keys.** Any `"N checks"` in a `proof` string must equal
  `capability_counts._check_sites()` on the gate file that produces it — the
  same derivation `doc_counts` uses, so the pitch and CLAUDE.md cannot drift
  apart while agreeing with neither. It carries an **anti-vacuity half**: a
  counted claim on a feature that is NOT in `COUNTED_CLAIMS` fails and names
  the key to add, and a stale key in `COUNTED_CLAIMS` fails the coverage
  check — because a table that silently stops matching is how a check passes
  while testing nothing. Mutation-proven three ways: restoring the 131 fails;
  adding `"the direction-finding gate is 99 checks"` to another feature fails;
  a stale key fails.
* **`tools/release.py` stamps SEVEN surfaces, not five.** `package.xml`'s
  `<date>` (which read 2026-08-10 while 1.10.0 shipped on the 26th) and
  **CLAUDE.md's Status line** (gated by `doc_counts`, written by nothing, so
  every release opened red until somebody remembered) are now stamped with the
  version and date together. ⚠ **The date is not a flag** — it is read from the
  `## [X.Y.Z] — YYYY-MM-DD` heading the tool already refuses to proceed
  without, so a release cannot be stamped with a date its own notes disagree
  with, and a missing CHANGELOG section skips the stamps rather than guessing
  one. Mutation-proven four ways, including moving the CHANGELOG's own date
  and watching both stamps follow it.
* ⚠ The teaser's array claim **"Scanning and 2-D arrays, with pattern CSV
  export"** was split in two. CSV export builds a LINEAR row and refuses for
  planar/circular, so the single sentence read as though the export covered
  the 2-D geometries it explicitly declines.

### Measured, and worth recording

* **The synthesiser's feed-placement error is a constant, not a frequency
  problem.** The synthesized n78 patch matches to **−10.71 dB**; the identical
  synthesis at 2.4 GHz (`patch_auto_openems`) matches to **−10.71 dB** — same
  depth to two decimals, same ≈ −3 % resonance offset — because the two-slot
  edge resistance the inset is derived from barely moves between them
  (282.25 Ω vs 280.79 Ω, 0.5 % apart). The control that settles it:
  `patch_openems`, solving openEMS's own **hand-dimensioned** geometry, reaches
  **−29.95 dB** on the same box in the same ~9 s. So the ≈19 dB shortfall is
  the price of the analytic feed estimate — which `patch_tl` already warns is
  "only order-of-magnitude accurate" — and not a solver fault. Match depth is
  therefore deliberately **not** gated tightly; both synthesis gates pass on
  0.71 dB of margin, and have since the 2.4 GHz one shipped.

## [1.9.0] — 2026-08-25

> Pre-tag proof: the FULL `--all` battery ran complete on this release's
> code — **109 ok / 0 failed / 0 skipped in 19,776 s** — the first complete
> run at 109 gates (the diffs between that run's tree and the tag are the
> release tool's CI-shape fixes and docs; no solver or engine code moved).

### Added

* **The wind engine has its door: Analysis ▸ Solve Wind Loading… (§8b)** —
  built on AJ's order 2026-08-24, the day after its forced-convection
  anchor went green, honouring the triage's anchor-first ordering. The
  dialog chooses the solve method from the physics (the T4 pattern):
  steady below shedding onset, transient laminar to Re 200, and the
  validated kOmegaSST square-section benchmark configuration to
  Re 1.5×10⁵ — with the choice and its honest runtime shown BEFORE the
  button. Configurations no anchor covers are REFUSED with the engine's
  own validity note, dead before the button: a circular mast in real wind
  gets the drag-crisis explanation, never a number. Reports Cd (+St, lift
  amplitude, measured cycles on the transient rungs), drag per metre and
  the total over the member length. `run_wind` grew the same cancel
  contract as the thermal chains, so closing the dialog actually stops a
  multi-hour URANS solve. gui_smoke drives all four regime outcomes and
  both refusals (engine-worded, mutation-proven).
* **The installed copies finally have a reader (C14)**: the new
  `installed_copy` FAST gate reads the Add-on-Manager install and the Pro
  overlay against the sibling repos' release-tag ladders — one release
  behind is a warning said out loud (index-bot + human-click lag), two or
  more is a failure. **It fired on its first run: both copies were at
  1.3.0, SIX releases stale** — the 2026-08-21 incident shape, recurred and
  grown exactly as PROJECT_MEMORY predicted; both are refreshed and the
  activation survived (it lives outside the Mod dir by design). The deep
  half, `tools/check_installed.py --run-smoke`, runs the installed tree's
  OWN smoke under the bare 1.1.1 AppImage — the customer configuration —
  and it runs clean. New generic `path:` battery requirement kind, declared
  and handled in the same commit (the f95129d rule).
* **The release ritual's mechanical half is a tool (C13)**:
  `tools/release.py` bumps the five gated version surfaces, asserts the
  CHANGELOG section exists (prose stays authorial), rebuilds and
  READS BACK all three artefacts, updates the site page's release-coupled
  digits from the derived gate count, and orchestrates the verification
  matrix — refusing loudly at the first surface that disagrees. It
  structurally cannot commit, tag, push, or touch a storefront (smoke
  greps its source for those verbs), and it ends by printing the manual
  remainder so "the tool ran clean" can never read as "the release is
  done".
* **The roadmap triage was ACCEPTED as written** (all 40 rows, AJ
  2026-08-24): bucket A is the queue for the next releases, bucket B stays
  deferred behind named triggers, and bucket C's seven items are FORMALLY
  NOT PLANNED with their closure lines placed in the docs that promised
  them (conformal lattices, valley-span layouts, the §1
  mechanical/environmental taxonomy — wind/survival fields may ride a
  future §1 schema session now that §8b shipped — hand/head loading,
  mmWave arrays on substrate, the parked "Pro is available" forum reply,
  and the Payhip/Lemon-Squeezy placeholder blocks; B20 split: feeder
  tuning-coil sizing stays alive, insulator sizing and sag/tension join C).

### Fixed
* **The licence dialog's Remove button heals instead of dying silently when
  Pro vanishes mid-session** (Add-on Manager uninstall in another window,
  AV quarantine, manual delete — reachable because the dialog re-imports
  from disk on every call): it now says Pro is no longer importable and
  re-probes, which shows "not installed" and disables the button. And the
  free tier's one-line Pro teaser is now asserted as a rendered WIDGET in
  gui_smoke, tier-aware — the `pro_installed = True` mutant that would
  have silently hidden it from every customer is caught.
* **The free tier's convection advice now matches Pro's, rule for rule — and
  a gate holds them together.** `advice_for`'s fallback is the free tier's
  PRODUCTION advice path, and the 2026-08-24 audit confirmed it litz-class:
  `nec_adjustment_applied` was accepted and forwarded but ignored, so the
  NEC double-derating warning (Pro rule 4) never reached a free user; and
  `check_factor`'s plausible-band check had no counterpart, so a factor of
  0.2 — or NaN — sized ampacities in silence. Both are mirrored now: rule 4
  with the same bare-factor guard, and the band check as a SHORT-CIRCUITING
  note in `check_factor`'s position. On the Pro side, `AdviceProblem` is
  converted to a note instead of escaping `_poll` mid-solve uncaught (the
  audit's companion defect). The new `convection_advice_parity` gate (FAST,
  Pro-only) runs the fallback in a child interpreter whose
  `emstudio.assistant` import is BLOCKED and compares fired warning
  CONDITIONS, rule by rule, against the real `thermal_advice` in the parent
  — never strings, since the tiers word the same warning differently on
  purpose. 6/6 mutations caught, including the child blocker being disabled
  (gate vacuity) and the mirrored band bounds drifting from Pro's
  `PLAUSIBLE_FACTOR`.
* **The mixed-bundle coupling check can now actually reject the uncoupled
  hypothesis its own label names.** Its bound was `1.2 < ratio < 3.8` while
  the label claims the ratio is "neither 1 nor the ~3.0 of two UNCOUPLED
  cables" — a bound that admits the named failure mode. Now `< 2.95`,
  derived: below the 3.0 uncoupled limit, with +4.5 % headroom over the
  layered measurement (2.8218) equal to the largest observed mesh-driven
  move. First live run owed on the next home-box `--all`.

### Audited
* **Every `except ImportError` in the product (11 sites) is now audited for
  the litz class** — a fallback branch no gate ever runs — by a 7-agent
  sweep with adversarial verification, two sites re-verified by hand after
  a verifier outage. Ten are safe and now carry AUDITED comments recording
  what the fallback does, when it runs in the field, and why no wrong
  answer can hide there; corrections adopted along the way: matplotlib's
  `colormaps` boundary is 3.6 (not 3.5), and `filter_dialog`'s dead
  `QtCore` import is dropped from both branches. **The eleventh —
  `convection_dialog.advice_for`'s free-tier fallback — is CONFIRMED
  litz-class**: it is the free tier's production advice path, no gate
  executes either half, and two parity breaks vs Pro's `thermal_advice`
  are real (`nec_adjustment_applied` ignored; no plausible-band check).
  The fix and its comparison gate landed the same day on AJ's go — see
  the Fixed entry above.

* **A RAS-square wind case on the wrong domain no longer claims validity.**
  `radius_ratio 20` is part of the benchmark definition — the r40 control
  COMPLETED cleanly and still read **Cd 1.847**, below the published 1.95
  floor, because the literature band carries the experiments' own confinement
  — but nothing enforced it: a square kOmegaSST case built on the DEFAULT
  domain (40) reported `method_is_valid=True` and the runner stamped it into
  the report as though it were the validated configuration. The validity
  check now requires `RAS_SQUARE_RADIUS_RATIO` (a writer constant the
  `openfoam_wind_ras` gate consumes, so the two cannot drift), the
  validity note names the domain, and a FAST pin in `wind_transient` holds
  the literal 20 — and pins the laminar default at 40, which is what the
  CIRCLE anchors validated at, so it cannot be "helpfully" aligned either.
  A `wind.py` comment claiming the anchor ran on r40 is corrected. 3/3
  mutations caught.
* **NEC2 now applies the flat-band pattern-frequency guard openEMS has had
  since v1.5.0.** Its runner took a bare `argmin |S11|` — on a matched
  device that is mesh noise, and the reported frequency moves with the grid
  (the Ka-band horn measured 28.45 GHz at one mesh, 39.55 at another). The
  rule now lives ONCE, in `SweepResult.pattern_frequency()` with the
  constant in `emstudio.post.sparams`; the openEMS deck writer imports that
  same constant, and `pattern_sweep` pins both the rule and the
  unification (88 checks, up from 79; live identity under freecadcmd, AST
  under python3 — a comment cannot defeat it). 2/2 mutations caught.
* **The `potentialFlow` dict and `Phi` solver entry are gone from the RAS
  wind `fvSolution`.** They existed only to support a potentialFoam init
  the product never runs, and that init is MEASURED HARMFUL under these
  freestream BCs (no Dirichlet pressure anchor → stagnant interior, max|U|
  0.41 m/s against the writer's uniform 16.05 — root cause #1 of the six
  2026-08-23 startup SIGFPEs). The emission site now carries the warning
  the trap deserved; WIND_TURBULENCE_ANCHOR.md records the decision taken.
* **`solver_versions` no longer dies on a stock Windows console.** Its
  advisory line opened with U+26A0, which cp1252 cannot encode — so run
  standalone the gate crashed BEFORE printing the advisory text, the drift
  list and the PASS banner: the exact safety net that branch exists to
  provide. The battery had masked it by forcing utf-8 for child gates.
  Printed output is now ASCII-safe. Reproduced and mutation-proved on a
  real cp1252 console.
* **`litz_noscipy` can no longer pass vacuously on a SciPy-less box.** Its
  own skip branch returned 0 — the same self-skip shape already catalogued
  and fixed for eight other gates, on the very gate that exists to catch a
  check passing on both branches of a scipy fork. The battery now declares
  the dependency (new FAST requirement kind `pymod:`) and reports an honest
  skip; standalone the gate fails loudly. Verified in a genuinely
  SciPy-less interpreter, both directions.

## [1.8.0] — 2026-08-24

### Added

* **Turbulent wind loading is VALIDATED: transient kOmegaSST on the
  sharp-edged square section, to Re 1.5×10⁵.** The `openfoam_wind_ras`
  SOLVER gate solves the published anchor — the square cylinder at
  **Re 21,400** (Lyn 1995 LDV experiment; Tian 2013, the same case in
  OpenFOAM 2-D URANS SST) — through the product's own writer + runner, and
  every tolerance is the published spread, not this box's numbers: St in
  [0.125, 0.150] (asymmetric over the known 2-D URANS high bias), Cd in
  [1.95, 2.25] (experiments + DNS + every published URANS), shedding proven
  by lift amplitude. `method_is_valid` now accepts square-section kOmegaSST
  to **Re 1.5e5** — the top of the flat measured Cd plateau (Fage & Johansen
  1927) — in the SAME commit as the green gate (the v1.5.0 rule: a validity
  claim may not precede its evidence). Circular sections above Re 200 still
  refuse: the drag crisis is transition-location physics no single-Re anchor
  transfers across, and the validity note says so.
* **openEMS on native Windows: one-click guided install, and the pipeline is
  PROVEN, not promised.** Solver Setup's Install button downloads the
  official upstream MSVC build (sha256-pinned; the only build whose bundled
  wheels — cp313/cp314 — match any obtainable python), builds the venv the
  python-driven pipeline needs from the zip's own wheels + numpy + h5py,
  heals the measured DLL-closure failure (the wheels bundle no DLLs and
  Python ≥3.8 ignores PATH for extension-module deps — a `.pth`
  `add_dll_directory` line, proven with PATH stripped to C:\Windows), and
  refuses BEFORE the download when no wheel-compatible python exists rather
  than leaving a "found" solver that cannot run. Verified end to end on
  native Windows through the unmodified runner first: `patch_openems`
  −28.34 dB at 2.4350 GHz and `msl_notch_openems` 3.6623 GHz — equal to the
  stored cross-platform reference to the digit.

### Fixed

* **The wind RAS anchor's six recorded startup crashes were never the
  turbulence model.** Measured with `FOAM_SIGFPE=false` + 10-step field
  dumps: (1) the dev harness's **potentialFoam init** has no Dirichlet
  anchor under freestream BCs and hands pimpleFoam a STAGNANT interior
  against a 16 m/s boundary (max|U| 0.41 m/s at t=0; the product chain never
  ran potentialFoam — only the dev harness did); (2) at radius_ratio 10 the
  outlet sits 4.5 diameters downstream and the fully-developed vortex street
  reaches it at ~1.3× freestream carrying k two orders above ambient — the
  freestream patch's inletOutlet switching then diverges after ~17 healthy
  cycles. The anchor case pins **radius_ratio 20** as part of the benchmark
  definition — lateral ±10 d reproduces Tian's own 5 % tunnel blockage
  (the published Cd values live at ~5–7 % confinement: a 2.5 %-blockage
  domain completed with St 0.1330 and Cl on the published values but Cd
  legitimately a few % under the band, exactly as the de-risk doc
  predicted), and outlet 10 d is far enough for the street to decay before
  the boundary. Full forensics: `docs/WIND_TURBULENCE_ANCHOR.md` ADDENDUM 2.
* **The openEMS determinate progress bar never matched a single live line.**
  The step pattern required whitespace after "Timestep"; the real console
  prints `Timestep:` with a colon (captured live on v0.37.0-rc1) — precisely
  the silent nothing-reported failure the pattern's own comment predicted.
  Fixed (`Timestep:?`), and the deck's NrTS total line now flushes so the
  bar learns its total before the FDTD output floods the pipe.
* Every generated openEMS deck now carries an nt-guarded
  `os.add_dll_directory` before the CSXCAD import, so a hand-built venv
  following the documented venv-beside-binary convention works without the
  installer's `.pth` (negative-controlled live: `.pth` deleted, gate green).

### Docs

* CAPABILITIES' "turbulence position" paragraph REWRITTEN — it still said
  "every case EMStudio writes today is laminar", which v1.6.0 falsified and
  two releases shipped past; it now states per-writer facts. USER_MANUAL and
  README Windows tables: openEMS moves from "not wired" to one-click (with
  the honest system-python requirement stated up front).

## [1.7.0] — 2026-08-23

### Added

* **T4 of the turbulence plan is COMPLETE: the thermal dialogs choose
  kOmegaSST above Ra 1e8 and NAME the model in every result** (AJ's rulings
  2026-08-23: correlation anchor + opt-in-by-Ra). Both writers take
  `turbulence="kOmegaSST"` — the CHT writer with the v2512 tree's own
  COMPRESSIBLE wall functions — byte-identical laminar cases when off
  (sha256-proven). §8a chooses on `SolidCase.ra_estimate()`, a
  flux/Churchill fixed point, because Ra is an OUTPUT of the flux BC; §8c on
  its nominal Ra. Below 1e8 nothing changes.
* **`openfoam_ras_solid` (SOLVER): the turbulent-regime anchor.** A
  kOmegaSST sphere at resulting Ra 2.08e9 through the product's own
  writer+runner lands at Nu 107.65 vs Churchill 99.03 (**+8.7 %**) and
  SETTLES (drift 3.4e-4); the laminar mutation reads −10.9 % and NEVER
  settles (6.1e-3) — both deltas fit the correlation's ±15 % scatter, so
  the settle requirement is the stated discriminator. The gate also ties
  itself to the dialog's switch and reads the written case back to prove
  RAS ran. Proved end to end twice; the two runs agreed to every printed
  digit.
* **`capability_counts` (FAST, Pro-only)**: every check-count
  CAPABILITIES.md quotes, re-derived on ONE stated basis (static `check(`
  sites). Two counts were stale the same day they were written.
* **`--all` now exercises the FreeCAD halves**: `WANTS_FREECAD` routes 11
  Gate-B/C gates through freecadcmd (python3 Gate-A fallback), and 8
  whole-gate self-skippers moved into `NEEDS_FREECAD` — they had printed
  vacuous "ok"s under python3 for as long as the tier existed.
* **Wind turbulence machinery** (square-cylinder geometry on the rotated
  O-ring, transient kOmegaSST, wall-function configuration, fixed-dt*
  stepping) — **BUILT BUT REFUSED**: its Re-21 400 anchor solve diverges at
  startup (six recorded attempts, `docs/WIND_TURBULENCE_ANCHOR.md`), and
  `method_is_valid` keeps refusing the path until a green gate exists. A
  validity claim may not precede its evidence.

### Fixed

* **The Array Designer pattern overlay now sits ON the array.** "Show in
  3-D view" rebuilds the verified wires into the document (grouped, via the
  SAME constructor the solve used, so display cannot drift from solved) and
  centres the balloon on the array's own frame; the extent is
  max(aperture, element length) so a short fat array cannot hide the
  balloon inside its own dipoles. The origin-centred behaviour and its
  three disclosure texts are gone.
* `find_openems_python` now probes the exe's OWN directory for the venv
  (the flat Windows-zip layout) as well as the POSIX `<prefix>/bin` shape —
  W1 of `docs/OPENEMS_WINDOWS_PLAN.md`, smoke-gated with the flat tree.

### Docs / decisions recorded

* "Pro Cloud" formally **NOT PLANNED** (TIER_SPLIT, BUSINESS_MODEL banner,
  PLAN, PRO_IMPLEMENTATION); §8 expiry (perpetual — it is what is sold) and
  refunds (Gumroad's own window; live pages verified to promise nothing)
  RECORDED as verified truth. The OpenCFD report was ALREADY POSTED
  2026-08-08 as openfoam/core/openfoam#3593 — two sweeps were fooled by a
  stale DRAFT heading, now fixed. eeveetza SPDX ask filed (Py1812#13) and
  recorded in all four PROVENANCE files. Roadmap triage proposal for AJ's
  mark-up in `docs/ROADMAP_TRIAGE_PROPOSAL.md`.

## [1.6.0] — 2026-08-23

### Added

* **CPU-vs-GPU agreement is now ENFORCED, not remembered** — the gap that let
  v1.5.0 publish numbers the product could not produce. New SOLVER gate
  `palace_gpu_agreement`: both legs run through `run_cavity(solver=<stub>)` on
  the SAME GPU-linked binary (found via `accel.find_gpu_palace()` — linkage,
  never names; on the reference box that is the side build at
  `~/opt/palace-hip`, not the resolved default), the meshes are asserted
  byte-identical, Palace's own device banner proves which device actually ran
  each leg (a silent CPU fallback would otherwise let the gate compare CPU
  against CPU forever), the emitted config is read back (`Backend` only from
  the measured-safe list, never `/gen`), and every eigenmode must agree to
  1e-6 relative. Measured margins: `/gpu/hip/shared` agrees to 2.2e-9; the
  broken `/gpu/hip/gen` forced in as a mutation is 4.0e-2 wrong — three orders
  outside the window on BOTH sides. Skips honestly (battery `palace_gpu`
  requirement) when no GPU-linked Palace or no matching GPU exists.
* **The version is now read back OUT of every built artefact** — new FAST gate
  `artefact_versions` (Pro-repo only, excluded from the free export). The
  v1.5.1 Pro zip went to Gumroad carrying 1.5.0 and a person caught it, not a
  check. The gate opens `dist/EMStudioPro-v*.zip` and reads the
  `__version__` INSIDE it, opens the AJJ3-Site deploy zip and reads the
  version badge and gate count INSIDE its `index.html`, compares all of it to
  `package.xml` and the PUBLIC repo's actual gate count, and enforces ONE zip
  per artefact directory (a folder of six is how an upload got mis-picked).
  A pass prints its coverage — a green run that verified 0 artefacts says so.
* **kOmegaSST natural convection, VALIDATED against a measured experiment**
  (T2+T3 of `docs/OPENFOAM_TURBULENCE_PLAN.md`). The cavity writer takes
  `turbulence="kOmegaSST"` (plus `width`/`height`/`cells_y` for non-square
  cavities) and emits the full RAS plumbing — k/omega/nut with the v2512
  tree's own wall-function types, `alphatJayatillekeWallFunction`, `wallDist`
  — behind an opt-in that leaves every laminar case BYTE-IDENTICAL when off.
  New SOLVER gate `openfoam_ras_cavity`: the Betts & Bokhari tall cavity
  (Ra 8.6e5) solved through the product's own writer+runner against the
  digitised measured profiles that ship inside the ESI v2512 tree — worst
  temperature profile 4.8 % of span, worst velocity profile 8.7 %, converged
  at iteration 8071. The laminar mutation at the same Ra never converges and
  lands at 17.2 % / 50.6 % — the measured gap between "laminar-only" and
  "validated RAS". ⚠ The §8a/§8c dialogs still run laminar (T4 is a release
  decision, deliberately not taken here).
* **Prism boundary layers on both snappyHexMesh paths** (T1): `SolidCase` and
  `BundleCase` grow `wall_layers` (default 3, expansion 1.2) prism layers on
  the heated patches; `wall_layers=0` reproduces the pre-T1 case byte-for-byte
  (proven by sha256 over every written file against the previous release's
  writer). Layer addition measured at 100 % coverage, 3 full layers, 0 illegal
  faces on the sphere anchor. **The stated anchor moves, unlayered → layered
  (gate fidelity):** sphere conduction Nu 2.5511 → 2.5548 (+0.15 %); sphere
  convection 18.3508 → 17.8471 (−2.74 %), taking its Churchill agreement from
  +4.9 % to **+2.0 %** — toward the correlation, as wall resolution should;
  the bundle ladder moved < 0.11 % on every rung (3.9787 / 3.8651 / 3.1563,
  Churchill-Chu bundle error −19.72 % → −19.66 %). The de Vahl Davis cavity
  (blockMesh, no layers) re-ran green and unchanged as the control. Gate
  self-pins re-recorded with the move stated in place.
  **Full-fidelity companions re-measured on the layered mesh:** sphere at
  cells_bg 32 — conduction 2.5575 → 2.5613 (+0.15 %), convection 18.17 →
  17.9709, Churchill agreement +4.3 % → **+2.9 %**, 24→32 mesh sensitivity
  1.0 % → 0.7 % (two independent runs of each rung agreed to four decimals);
  mixed bundle at cells_x 100 / 8000 it — 20 mm 3.6097 → 3.6119 (+0.06 %),
  10 mm 1.9997 → 2.0033 (+0.18 %). ⚠ The cheap mixed GATE rung's bias
  against full fidelity GREW with the layers (+0.34 %/+0.90 % → +1.03 %/
  +3.38 % — layers occupy the largest share of the mesh exactly where the
  base resolution is thinnest), so its band is re-derived at 5 % with the
  measured biases stated beside it; the same-size load rung re-measured at
  its recorded configuration reads Nu 3.8112 / 2.6886, factors 1.0134 /
  0.9018, dT ratio 2.82.

### Fixed

* **`run_battery.py --all` died mid-run on `unknown requirement kind: palace`**
  — the `n_port_live_palace` gate declared a requirement kind the runner never
  handled (declared in f95129d, handled never), so the SOLVER tier could not
  complete at all. Both `palace` and the new `palace_gpu` kinds are handled.
  **And the first complete `--all` run that fix enabled found three more
  things that crash had been masking:** (1) TEN SOLVER gates `import FreeCAD`
  and the python3 runner can never execute them — they died in 0.2 s with
  ModuleNotFoundError on every `--all` that ever got that far; they are now
  routed through `freecadcmd` + `tests/run_gate.py` (`NEEDS_FREECAD`), with
  an honest SKIP when no freecadcmd is on PATH. (2) Three CFD gates have
  outgrown the 1800 s solver timeout (`openfoam_solid` ~75 min unloaded) —
  per-gate `SLOW_GATES_TIMEOUT_S` now carries their measured runtimes,
  because a timeout below a gate's honest runtime is a scheduled failure.
  (3) `openfoam_wind` was a REAL red: commit 435834f reworded the Re-1e5
  validity note (correctly — the gap is the missing turbulence model, not
  unsteadiness) and the gate still grepped for the old literal "UNSTEADY";
  it now asserts the load-bearing content instead of a word.
* **snappyHexMesh layer addition aborted on `minMedialAxisAngle`** — both
  writers' layer scaffolding shipped the misspelled `minMedianAxisAngle`,
  unread (and therefore unnoticed) for as long as `addLayers false` kept the
  medial-axis mover away from it. v2512 wants `minMedial…`; the first real
  layer pass found it in seconds.
* **`run_cavity` computed Nu with the module's metre constant** rather than
  the case's own width — harmless while every cavity was the 1 m square, and
  silently wrong by `width/L` the moment `CavityCase.width` exists. It now
  uses `case.width` (non-square cases still fail loudly in the cell-count
  check).
* `CavityCase` property derivation now tracks the case's OWN `dt` and `width`
  (it held Ra for a 1 m / 1 K cavity whatever the case said — latent until
  the tall Betts & Bokhari case set `t_hot - t_cold = 19.6`).

### Docs

* `CAPABILITIES.md`: a single stated turbulence position for all OpenFOAM
  cases (laminar-only, unvalidated above Ra ≈ 1e8 / Re ≈ 47, where the
  warnings live, pointer to the plan); §8a row carries the Ra ceiling in its
  own words; the wind row now says plainly that `run_wind` is ENGINE ONLY
  with no UI caller and its `report["validity"]` read by nothing.
* Sweep quick wins folded in: the README `Status:` line is now GATED by
  `smoke.py` alongside the three source version strings (it had drifted three
  releases twice); `PLAN.md`'s Phase-4-vs-§6 GPU contradiction resolved (the
  v1 non-goal lapsed — GPU shipped in v1.5.1); the CAPABILITIES "Roadmap for
  the gaps" GPU epic marked shipped; and a new §3 section records the three
  assistant engine pieces (`facts_block`, `_interpret_results`, `intent.py`)
  that have NO shipped caller, so the matrix no longer omits it.

## [1.5.1] — 2026-08-22

### Fixed

* **v1.5.0 CLAIMED GPU SOLVING THAT ITS OWN CODE COULD NOT PERFORM, on the very
  hardware the published numbers were measured on.** The measurements were real
  but they were taken through a config file edited BY HAND. EMStudio never
  emitted `Solver.Backend`, and Palace defaults to `/gpu/hip/magma` on HIP —
  a backend that cannot exist on RDNA3, because MAGMA's `VALID_GFXS` list stops
  at gfx1033 and a working gfx1100 build must be made without it. So the product
  path aborted with `Backend not currently compiled: /gpu/hip/magma` while the
  site quoted a speed-up. That is precisely the defect class v1.4.0 and v1.5.0
  were released to remove, reintroduced by the release that removed it.
  ⛳ `accel.ceed_backend_override()` now probes the INSTALLED binary and emits a
  backend **only when the one Palace would choose is provably absent**. A
  literal would abort on a CPU-only or NVIDIA machine and would discard the
  tuned backend on a CDNA card where MAGMA works, so it stays a probe.
  ⚠ The probe reads **linkage, not strings**: libceed's string table names every
  backend it knows about, including ones it did not compile, and a first attempt
  cheerfully reported `/gpu/hip/magma` present on an install that aborts on it.
  Measured — HIP build links `libamdhip64` with 42 HIP symbols and ZERO magma;
  the CPU-only build has none of the three.
  ⚠ `/gpu/hip/gen` is deliberately excluded from the fallbacks despite being the
  fastest: measured 83-939 ppm wrong on gfx1100, backward error 1e-5 against the
  CPU's 1e-10, and it splits a degenerate pair the CPU resolves to nine figures.
  ⛳ VERIFIED END TO END through the product, not a hand-written config:
  EMStudio's own generated config reports `Detected 1 HIP device`,
  `Device configuration: hip,cpu`, `libCEED backend: /gpu/hip/shared`, exit 0,
  and returns the same eigenfrequency as the CPU to seven significant figures.
  A CPU run is byte-unchanged — no `Backend` key is emitted at all.

## [1.5.0] — 2026-08-22

### Added

* **Parallel solving.** Palace was invoked with a hard-coded `-np 1` in two
  places, so every Palace solve in this project's history used ONE core.
  Measured on the same 40x20x60 mm cavity: **346.4 s at 1 rank, 18.3 s at 16 —
  18.9x**. `SolverPalace` gains `MPIRanks` (0 = auto), `OMPThreads` and
  `Device`. OpenFOAM gains its first parallel path at all —
  `decomposePar` → `mpirun -parallel` → `reconstructPar`, scotch partitioning.
  Elmer's sweep concurrency was capped (it was `os.cpu_count()`, 128 here).
  ⚠ More ranks is not monotonically better: measured 5.9x for 64x the cores on
  a 4.096M-cell case, knee at 8-16, and ~103 s of serial decompose/reconstruct
  overhead makes 64 ranks SLOWER than 32 on a short run.
* **GPU detection that adapts to the machine it lands on.** Probes the hardware
  (`rocminfo`/`rocm-smi`, `nvidia-smi`, reporting the real `gfx`/`sm_` arch) AND
  whether the installed solver binary is linked against a GPU runtime. GPU is
  offered only when both agree; every other combination gets a specific reason
  instead of a silent fallback to CPU.
* **openEMS rectangular waveguide ports.** Anchored two ways. The cheap one: a
  WR-90 port reproduces the published TE10 cutoff to **0.0021 %** (6.557140 vs
  6.557 GHz). ⚠ That number is computed analytically from `a` and `b` BEFORE
  any field exists, so it proves the plumbing and nothing about the port's
  behaviour — two defects lived underneath it. The real one is now
  `tests/validation/waveguide_port_openems.py`: a straight PEC-walled WR-28
  section terminated in PML is a perfectly matched line, so `|S11|` must
  vanish and `P_acc/P_inc` must be 1. Measured: **−43 dB and 1.0000**, with
  both historical mis-configurations kept as RUN negative controls.
* **GPU solving is now REACHABLE, not just offered.** `Device = GPU` has existed
  on a Palace solver since v1.4.0 and `accel.py` has always refused it unless
  the resolved binary is linked against a GPU runtime — but EMStudio's own
  guided Palace build had **no GPU flags at all**, so no customer following our
  instructions could ever get a binary that satisfied the check. The option was
  reachable in theory and unreachable in practice.
  `emstudio.setup.solvers.palace_gpu_plan()` closes it: for the machine in
  front of you it reports whether a GPU build is possible, **the exact cmake
  flags**, the one source patch that cannot be expressed as a flag, and **which
  prerequisites are missing with how to get each one** — checked BEFORE a
  30-60 minute compile rather than discovered halfway through it.
  ⚠ **The three platforms genuinely differ and are stated separately** (`os.name`
  is `"posix"` on macOS and Linux, so treating them alike would ship a
  falsehood): **Linux** CUDA or HIP; **macOS never** — Palace declares only
  `PALACE_WITH_CUDA`/`PALACE_WITH_HIP` and Apple silicon has neither, which is a
  limit of the solver rather than a gap; **Windows** inside WSL2 only, where
  NVIDIA's CUDA route applies and AMD's ROCm route is untested and therefore not
  claimed. Full recipe with the reasoning in `docs/PALACE_GPU_BUILD.md`, gated
  by `palace_gpu_plan` (FAST) so the code and the document cannot drift.
  ⛳ **MEASURED on an RX 7900 XTX (gfx1100, ROCm 6.4.2) against the same case on
  16 CPU ranks of a Threadripper 3990X**, 353 208 unknowns, solve only:
  **GPU 165.1 s vs CPU 199.6 s (1.21x faster), preconditioner 67.4 s vs 158.9 s
  (2.4x), peak memory 2.3 GB vs 36.7 GB (16x less)**, and eigenfrequencies
  agreeing to **12 significant figures**. ⚠ With ParaView field output on, the
  GPU LOSES overall (292 s vs 208 s) to a 127 s field write that costs the CPU
  9 s — device-to-host transfer, not solver speed. ⚠ Beating 16 ranks of a
  64-core CPU is a stronger result than it looks and a smaller CPU would widen
  the margin, but never quote a speed-up without naming the CPU.
  ⚠ Four defects in Palace's own superbuild had to be fixed to get there, all
  documented; the worst **succeeds and silently yields a CPU-only libCEED**, so
  the recipe gates on the artefact (`nm -D libceed.so | grep -ci hip`) and never
  on the build log.
* **`PatternFrequencies` on openEMS.** N radiation patterns across a chosen
  band, in the results dialog's existing picker. ⚠ The cost is NOT NEC2's: the
  NF2FF box is recorded broadband in the time domain, so extra frequencies are
  extra transforms of one recording — no extra solve and no extra solver
  output. The dialog's cost sentence is per backend for exactly that reason.
* **Palace open/radiating domains.** `Boundaries.Absorbing` plus
  `Boundaries.Postprocessing.FarField`, validated by `palace -dry-run` against
  the real schema. Palace supported both all along; EMStudio's mesher tagged
  every outer face `pec_walls`, which is correct for a cavity and makes
  radiation impossible by construction.
* **NEC2 ground radials** (`GN` field I2, with screen radius and wire radius).
  Measured on a 20 m monopole at 3.5 MHz: 16 radials are worth **6.85 dB** and
  move the feed reactance from j153 to j33. ⚠ Radials force the
  reflection-coefficient ground: asking for them with the Sommerfeld/Norton
  method produces no impedance, no pattern and NO ERROR, so the ground type is
  switched deliberately rather than left to fail silently.

### Fixed

* **A radiation efficiency above 1 is a failed power budget, not a number.**
  `P_rad/P_acc` is right for a lumped port and wrong for a waveguide port, where
  CalcPort normalises differently — measured at **1642 %**, which would have
  inflated reported gain by 12 dB. Out-of-range efficiency now falls back to
  reporting DIRECTIVITY (an upper bound on gain) and says so.

* **THE HORN'S MISSING 3 dB WAS THE NEAR-TO-FAR-FIELD TRANSFORM, NOT THE
  APERTURE.** The previous entry's hypothesis — aperture illumination from the
  waveguide port — is REFUTED by measurement: dumping the field on the aperture
  plane gives a textbook H-plane cosine, matching `cos(pi*x/a1)` to **2.35 %
  RMS**, and integrating that simulated aperture field gives **19.42 dBi**
  against the vendor's 19.7. Three separate causes, each measured:
  * **The NF2FF box was counting the port's BACKWARD radiation: −2.14 dB.**
    openEMS's waveguide port is a soft source on a plane, so it launches the
    mode in both directions; `CreateNF2FFBox` wraps all six faces, so the half
    that leaves the guide's open end was being counted as radiated power, and
    directivity is `4*pi*U_max/P_rad`. One run, two recording boxes over
    identical fields: all six faces **16.113 dBi with 40.7 % of P_rad going
    backwards**, the −z face off **18.252 dBi with 4.1 %**. Upstream's own
    `Horn_Antenna.m` passes `'Directions',[1 1 1 1 0 1]` for exactly this. The
    writer now builds the box by hand when an excited waveguide port is
    present, drops the face behind it and clamps that face to the port's
    excitation plane. Every other analysis keeps `CreateNF2FFBox()` byte for
    byte.
  * **Mesh, once the transform was clean: +0.94 dB from lambda/20 to
    lambda/30.** The earlier "refining WIDENED it" reading was taken through
    the contaminated box.
  * **The modelled aperture was not the drawing's: −0.14 dB.** The flare's
    inner loft was built from the FINAL cross-sections at the overshoot planes,
    stretching the taper over L + 2t. Measured by parsing the BINARY STL the
    writer exports: mouth **39.282 x 27.495 mm** against 39.88 x 27.94, and a
    step at the throat, 7.112 -> 7.710 mm. Both now land exactly on the
    drawing. ⚠ The gate could not see this: it checks the module CONSTANTS, not
    the solid that gets built.
  ⛳ Ruled out by measurement and worth not re-testing: box placement (five
  positions, 0.19 dB), domain padding (1 lambda vs 3 lambda, 22.3 M cells,
  0.19 dB), feed length (15 mm vs 40 mm, 0.03 dB), and the far-field angular
  grid and phase centre (identical to six figures — openEMS computes Dmax and
  Prad from the recording surface, not from the sampled pattern).
* **A waveguide port was being handed a 50-ohm reference impedance, and its
  probes sat half a cell from its own source.** Both are proved on a new
  benchmark with no unknowns — a straight PEC-walled WR-28 section terminated
  in PML, i.e. a perfectly matched line, where the only physical answer is
  `|S11| ~ 0` and `P_acc/P_inc = 1`:

  | what the writer emitted | \|S11\| | P_acc/P_inc |
  |---|---|---|
  | `ref_impedance=50` | **−1.6 dB** | **0.31** |
  | port span `min(a,b)/20` = **0.48 cells** | **0.00 dB** | **0.0004** |
  | modal reference, span >= 1 cell | −45 to −53 dB | **1.0000** |

  `WaveguidePort.CalcPort` computes the analytic modal impedance (529 ohm for
  WR-28 at 30 GHz) and the deck was overwriting it with 50. The span formula
  was a fraction of the guide's narrow wall with no relation to the grid,
  described in a comment as "exactly ONE mesh cell"; upstream's *excited* port
  spans four (the one-cell port in that tutorial is the UNEXCITED one). On the
  shipped horn this moves `|S11|` from **0.00 dB across the whole band** to
  −19…−27 dB, and `P_rad/P_acc` from **1642 % to 122 %**. The CSV's `z0` column
  now carries the modal impedance per frequency instead of a nominal 50 that
  contradicted the `zin` beside it.
* **`PatternFrequencies` was never declared on the openEMS solver**, so the
  horn template's attempt to pin its far-field frequency to ~30 GHz sat behind
  `if "PatternFrequencies" in solver.PropertiesList:` — a condition that is
  False on every openEMS solver, measured. It has never executed once, and the
  previous handoff's claim that "the horn template now pins ~30 GHz" was
  describing something that did not happen.
* **`argmin|S11|` is meaningless on a flat band.** The same horn chose
  28.45 GHz at one mesh density and 39.55 GHz at another. The deck now falls
  back to the sweep CENTRE — already the Gaussian excitation centre, so the
  best-conditioned bin — whenever `|S11|` varies by less than 3 dB across the
  sweep, and says so. Resonant documents (patch, dipole, notch) have tens of dB
  of range and are untouched.
* **PML_8 occupies the outer eight cells — nine, counting the NF2FF surface —
  and the padding is measured in wavelengths.** With the 0.25-wavelength
  default those are not the same thing: measured on the horn at Ka band, the
  absorber's inner face lands **0.372 mm inside the geometry** on all six
  sides. The writer now computes each face's absorber depth from the boundary
  it was actually given and ENLARGES the domain where the absorber would start
  inside the structure, saying so in the deck and on stdout; where the
  clearance is merely thin it says that and moves nothing. It fires on no
  shipped template — the patch and microstrip decks are unchanged and the horn
  at its own 1.0 lambda is unchanged. ⚠ The microstrip path is exempt by
  design: it hugs the geometry so the line runs INTO the absorber, which is
  what makes that termination matched.
* **OpenFOAM discovery was returning a release candidate.** `find_openfoam()`
  answered **v2606** on this box — the ESI repo's `2606.0~rc2-1`, a tree with
  neither `src/` nor `tutorials/` — while `APT_PACKAGE` pins
  `openfoam2512-default` and the install doc says the same. Two causes:
  Debian's `openfoam-selector` symlink was matched as a second candidate, and
  "newest wins" cannot tell an rc from a final because `WM_PROJECT_VERSION`
  reads `v2606` for both. Candidates are now de-duplicated by resolved path,
  and a COMPLETE tree outranks a newer one. Measured after the change:
  v2512, the pinned release. Negative-controlled four ways.
* **MEASURED, and it changes how every openEMS gain figure should be read:
  openEMS is NOT run-to-run reproducible in RADIATED POWER.** Ten runs of a
  byte-identical deck on the shipped 2.435 GHz patch:

  | quantity | spread over 10 identical runs |
  |---|---|
  | directivity | **0.0016 dB** — reproducible |
  | radiation efficiency | **0.932 to 0.965, 3.33 %** |
  | reported GAIN | **0.152 dB** |

  The mechanism is truncation, and it is monotone: the run stops on an energy
  criterion that openEMS evaluates on a WALL-CLOCK cadence, so the stopping
  timestep varies with machine load — 12 987 to 19 227 across those ten runs —
  and eta rises with it in lock step (12 987 -> 0.95006, 14 196 -> 0.95680,
  19 227 -> 0.96527). Sweeping `EndCriteria` from −40 to −70 dB on an idle box
  converges at **eta = 0.966, G = 6.483 dBi**, so every shorter run
  UNDER-reports efficiency. ⚠ Directivity is a ratio and cancels it; the
  absolute radiated power does not.
  ⛳ Consequences, and they are the point: **do not quote an openEMS gain to
  better than ~0.1 dB, or an efficiency to better than ~1 %.** v1.4.0's
  directivity-as-gain correction (0.166 dB) is real and still worth having, but
  it is only marginally larger than this noise floor and the two must not be
  quoted to the same precision. It also means the horn reporting DIRECTIVITY is
  the *stable* choice, not merely the conservative one.

* **Five SOLVER-tier gates declared no backend**, so on a box without the
  solver they returned 0 from their own skip branch and the battery printed
  "ok" — a pass they had not earned. `horn_openems`, `isolation_openems`,
  `isolation_patch_openems`, `stl_mesh_openems` and `openfoam_solid` are now in
  `SOLVER_REQS` and report "skip".

### Changed

* **The Ka-band horn template now meshes at lambda/30**, not the lambda/20
  default: 6.08 M cells becomes 19.97 M and the SOLVER-tier gate goes from
  ~2 min to ~9 min. Measured directivity at 30.000 GHz against the vendor's
  19.7 dBi — 18.13 dBi at lambda/20, **19.29 at lambda/30**, 18.95 at
  lambda/40. ⚠ It is not monotone, and run-to-run directivity is reproducible
  to 0.0016 dB, so that 0.34 dB is real: it is the staircasing of a
  13.7-degree slanted PEC flare on a Cartesian grid. Read the lambda/30 figure
  as "19.3 dBi with about 0.3 dB of mesh uncertainty".

* **`horn_openems` now gates its own MESH SENSITIVITY.** The gain check passes
  at the template's lambda/30 and would fail at lambda/40 (18.95 dBi, −0.75),
  so leaving it there would mean the gate was green at a mesh chosen partly
  because it is green. The gate now solves a SECOND time at lambda/40 and
  asserts the two meshes agree to within **0.50 dB** (measured: 0.34), that the
  fine mesh is still within 1.0 dB of the vendor curve, and that it also points
  forward. ⚠ AJ's call, in preference to widening the +/-0.5 dB window — that
  window is aperture theory's OWN uncertainty (IEEE Std 149-1979, Bodnar) and
  must not be made to absorb ours. ⚠ The gate is now the most expensive in the
  project: two Ka-band FDTD runs, ~25 minutes.

## [1.4.0] — 2026-08-22

### Fixed — results correctness (read this section first)

Four defects found together, all of which made numbers **optimistic**. If you
have quoted an EMStudio figure anywhere, this is the section to check it
against.

* **openEMS reported DIRECTIVITY as GAIN.** The deck wrote openEMS's `Dmax`
  into a column headed `gain_dbi`, and the results layer documented that column
  as gain. They are equal only for a lossless antenna, and EMStudio emits lossy
  dielectrics, so the reported figure overstated gain by the radiation
  efficiency. **Measured on the shipped 2.4 GHz patch template: directivity
  6.6350 dBi, radiation efficiency 96.24 %, true gain 6.4686 dBi — the
  published number was 0.166 dB high.** Gain is now computed as D x eta with
  eta = P_radiated / P_accepted, both of which openEMS already produced and
  nothing read. Directivity, efficiency and the power budget are written
  alongside the pattern.
* **NEC2 silently DISCARDED "Conductor" geometry.** The wire builder skipped
  every material category that did not begin with "Metal", so choosing the
  Conductor category and entering a conductivity produced a deck containing no
  wires from that material at all — not a lossless answer, an absent structure,
  reported as a result.
* **NEC2 reported 100.00 % efficiency for every antenna**, because no `LD`
  card was ever emitted. Finite-conductivity materials now emit `LD 5`, so
  ohmic loss is real. This matters most where it is largest: small loops and
  short verticals can sit tens of dB below their lossless directivity.
* **openEMS DISCARDED the conductivity you typed**, folding Conductor into
  `AddMetal` (PEC). It now emits `AddConductingSheet` with your sigma and a
  modelled thickness.

⛳ **PEC-only models are unaffected and their decks are byte-identical.** A
perfect conductor emits no `LD` card and no conducting sheet, so every result
produced before this release with PEC materials stands unchanged.

⛳ All four are now pinned by `tests/validation/material_loss.py`, which runs in
the fast battery with no solver and no FreeCAD required.

### Added

* **Named material library (31 materials), in the spirit of CST/HFSS/FEKO.**
  Pick a material by name and its properties and category come with it —
  copper, silver, gold, aluminium 1350 and 6061-T6, brass, bronze, zinc, tin,
  solder, tungsten, titanium, nickel, mild steel, stainless 304, graphite,
  seawater; PTFE, PE, PS, RT/duroid 5880, RO4003C, FR-4, polycarbonate, ABS,
  nylon, borosilicate glass, alumina. Conductors carry sigma, the temperature
  coefficient and mu_r (ferromagnetics are flagged, because a mu_r of several
  hundred collapses skin depth). `Custom` leaves your own numbers alone.
  **Perfect conductor (PEC) leads the list and remains the default** — an
  idealised lossless metal is a legitimate and often correct choice, not a
  placeholder. ⚠ Library values are NOMINAL at 20 C; for anything you will
  build, use the vendor's number.
* **ITU-R P.452-18 and P.2001-6 are reachable from the GUI for the first time.**
  Both engines shipped validated — 595 and 4,430 official ITU cases replayed,
  worst deviation 5.0e-09 dB and 1.2e-12 dB — but nothing in the product could
  call them. Point-to-Point Link Budget now offers both, with time percentage,
  terminal coordinates and a radio-zone picker that maps to each
  Recommendation's own (different) zone numbering.
* **Four new tutorials**: LPDA over NEC2, LF/MF ground-wave coverage, P.452 and
  P.2001. Every shipped capability now has one.

### Fixed — macOS

* **A keg-only Homebrew library read as "provably missing"**, blocking guided
  source builds behind prerequisites the user had already installed.
  `_lib_present()` globbed only `<prefix>/lib`; Homebrew keeps `openblas` and
  `lapack` keg-only under `<prefix>/opt/<name>/lib` because they collide with
  Accelerate. Verified on an arm64 host: `_lib_present("openblas")` returned
  False with openblas installed, and now returns True.

### Changed

* `tests/smoke.py`'s GUI-registration contract compares unique toolbar NAMES
  rather than `appendToolbar` call count. FreeCAD merges a same-named toolbar
  and the Pro overlay relies on that, so the contract could not pass whenever
  Pro was installed — every paying customer's configuration.

## [1.3.0] — 2026-08-21

> ⛳ Renamed from `[Unreleased]` on release, which is the step that was
> missed through the whole of 1.0.0 once already.

### Fixed
* **The SciPy-less litz proximity fallback used the wrong asymptote — 33 % high
  where it should have been exact.** `_proximity_h`'s `except ImportError`
  branch returned `0.166 * x`, and the docstring stated that as the function's
  large-x limit. It is not: measured against this function's own SciPy branch,
  the slope converges to **0.12500** (1/8, not ~1/6) and H(x) → **(x−1)/8** to
  better than 1e-4 at x = 64…512. The old coefficient read **1.33× high at
  x = 512**, 1.80× at x = 4 and 5.92× just above the x = 2 join. Corrected to
  `(x - 1.0) / 8.0`, which brings x ≥ 4 inside **1.6 %** (+1.541 % at x = 4,
  the worst point in that range) and cuts the worst case anywhere from 5.92× to
  **2.23×**.
  ⚠ This only ever affected a FreeCAD build **without SciPy** — where it
  mattered most, because proximity loss is the number litz wire exists to
  control. The reachable range is real: `x = d_strand/δ`, so an AWG-38 strand
  at 10 MHz sits near x ≈ 5.
  ⛳ **Nothing caught it because no gate had ever run that branch.** The battery
  requires SciPy, so `wire_fasthenry`'s three proximity checks (series limit,
  seam continuity, monotonicity) only ever exercised the exact path — and all
  three pass under the fallback too, because a monotone wrong curve is still
  monotone. **A check that passes on both branches cannot tell you which one
  ran.**
  ⛳ The join at x = 2 is still deliberately **discontinuous** and was NOT moved
  to where the branches now cross (~x = 2.7, which would make it nearly
  smooth): a smooth curve through approximate values looks right and is just as
  approximate. The once-per-session warning stays the primary signal.

### Added
* **`tests/validation/litz_noscipy.py` (FAST tier) — the first gate that runs
  the SciPy-less path.** It spawns a child interpreter with a `sys.meta_path`
  finder that raises ImportError for `scipy`, then compares the fallback
  against the exact kernel computed in-process. Asserts the child genuinely has
  no SciPy (so the gate cannot pass vacuously), that the warning fires
  **exactly once** across 512 calls and on **stderr**, that x ≥ 4 tracks the
  exact kernel within 2 %, that the x = 2 step survives, and that the worst
  over-estimate stays ≤ 2.5×. **5/5 mutations caught**, including reverting the
  coefficient to `0.166 x`, smoothing the join away, suppressing the warning,
  un-latching it — and one that disables the child's own scipy blocker, which
  proves the gate detects its own vacuity.

* **A gate that ENFORCES "every solve asks first", instead of re-auditing it by
  eye.** `tests/validation/solve_confirm_coverage.py` (FAST tier) AST-walks
  every `run_generic_gui` call site and fails unless a `confirm_solve_work` /
  `confirm_solve` guard **precedes** it in the same function **and its answer is
  acted on** — the guard call must sit in the test of an `if` whose body
  returns, so asking the question and discarding the bool cannot pass. Callers
  that launch no solver are allowlisted by `(file, class, function)` with a
  written reason, never by line number; and an allowlist entry whose function
  has stopped calling the launcher is itself a failure, so an exemption cannot
  outlive the code it exempted. **5/5 mutations caught**, including a guard
  moved to AFTER the launch and a brand-new unguarded caller.
  ⛳ It exists because eye-auditing this failed three times running: 2026-08-19
  swept the solver-object paths and missed the three OpenFOAM dialogs, which
  launch directly; 2026-08-20 swept those and found four more; the audit OF
  that sweep still missed a fifth (below). Every sweep was careful and every
  one was incomplete, because reading has no way to fail loudly when a NEW
  caller appears.

* **Three more tutorials, and the anchors were re-measured rather than copied.**
  **#7 induction heating** against TEAM Problem 7 — the only anchor in the
  series compared to a *bench measurement* rather than a formula: RMS error
  **2.83 %** of the 7.811 mT measured peak, window ≤ 10 %. **#8 wireless power**
  — L, M and k against Grover's GMD and Maxwell's elliptic-integral formulas
  independently (k = **0.26243** vs 0.26195 at a 20 mm gap), plus the k-vs-gap
  sweep. **#9 the 3-D solenoid** — the general solids path, centre Bz **−1.26 %**
  against the exact closed form on the template's fast mesh.
  ⚠ Each tutorial states the trap that would otherwise mislead: TEAM 7's metric
  is an RMS normalised by the measured PEAK, never point-wise, because the
  A1-B1 line crosses zero at x ≈ 0.09 m; #9's "< 1 %" belongs to the ENGINE
  tier and the template tier is gated at 4 %; and a closed coil's field SIGN is
  mesh-arbitrary, so the gate compares magnitudes on purpose.
* **Tutorial #12 — a resonant cavity, the fairest test a full-wave solver
  faces.** A closed PEC box has an exact analytic answer with no fitted
  constant and no measurement uncertainty: fundamental TE101 **4.50386 GHz**
  vs 4.50382 GHz analytic (**+0.001 %**), and all ten modes within **0.020 %**
  of their nearest closed form, against a 1 % window. Measured live on this
  box. The tutorial spends as much space on the mode ORDERING as on the
  number — a cavity mis-scaled by 10x is still self-consistent and will report
  beautifully converged nonsense.
* **N-port is user-reachable — the document can now say which face is port 3.**
  The engine has been N-port end to end since v1.2.0 (mesh attributes, config,
  excitation loop, merge, `.sNp`), but the driven Palace path inferred **two**
  ports from the longest bounding-box axis, so every GUI-driven solve was a
  2-port. It turned out nothing was missing but the reading: an
  `EMStudio::LumpedPort` has always carried `References` and a 1-based
  `PortNumber`. `declared_port_boxes()` now orders them by `PortNumber`,
  resolves each face to its bounding box, inflates it into a slab and hands
  back the 6-tuples `normalise_port_faces` already accepted. The runner needed
  **no change** — its own comment had predicted exactly this.
  ⚠ Deliberately conservative: fewer than two usable port FACES, an `Edge`
  reference, or an incomplete declaration all fall back to inferring, so no
  document that worked before behaves differently. Declared ports force the
  BREP path even for a plain box, because the fast box mesher takes no `ports`
  argument and would drop the declaration silently.
  **Gate `declared_ports` (FAST), 11 checks, 5/5 mutations** on an asymmetric
  3-port fixture.
* **A LIVE 3-port solve — the claim is now earned, not projected.**
  `n_port_live_palace` (SOLVER) builds a real **WR-90 T-junction**, declares its
  three mouths as ports and has Palace solve one excitation each. Measured:
  passivity **0.9996** on the worst column, the full 3×3 totalling **2.9985** of
  an ideal 3.0 (air-filled, PEC walls), and an **`.s3p` with 6 data lines** —
  3 matrix ROWS × 2 frequencies, which proves the row-per-line Touchstone fix
  against a genuine file rather than a fixture.
  ⚠ It does NOT claim a validated T-junction S-matrix — no published reference
  exists for these dimensions, and inventing a window would be the
  cherry-picked-headline defect this project keeps catching.
* **One-click N-port: Analysis ▸ Wave Ports from Selection.** Creates one wave
  port per selected FACE, numbered in **selection order** — port 1 is the first
  face you clicked, because only the user knows which physical connector that
  should be. A single face is refused with a pointer to Lumped Port, and
  non-face selections are ignored rather than meshed as a mouth.
* **Seven more tutorials, every anchor measured on the box that wrote them.**
  **#13 litz** — why stranding changes anything: a 6-strand ring shares current
  at an imbalance of **1.0000**, while a 7-strand bundle with a CENTRE strand
  reaches **9.6272**, one strand carrying ~10x another, which is the whole
  argument for transposition. **#15 small antennas** — a 100 m VLF mast at
  30 kHz is h/λ = **0.0100** with R_r = **0.03953 Ω** and Q = **4.04e3**, so
  1 Ω of ground loss throws away 96 % of the power. **#16 link budget** — FSPL
  **81.99 dB** at 1 km / 300 MHz, and the **+6.02 → +12.04 dB** transition that
  explains why the last few kilometres cost what they do. **#17 coverage** —
  the strongest anchor in the series: ITU's own official reference datasets,
  **52 for P.1546 and 63 for P.1812, worst deviation 0.000000 dB** against a
  0.01 dB window. **#20 co-site** — the third-order products that land in band
  and the 3-dB-per-1-dB slope that makes isolation worth more than a better
  receiver. **#22 pattern-per-frequency** — N patterns from ONE solver run.
  **#23 solver setup** — ⚠ deliberately the only entry with NO number: it says
  so out loud rather than inventing an anchor, and names what IS gated instead.
* **The four Pro capabilities get public stubs, and the paywall is now
  machine-checked.** Per AJ's ruling, #24 Matching, #25 Array Designer, #26
  RFDF and #27 the Assistant each get a public stub giving the WHAT and the
  MEASURED NUMBER, with the steps Pro-side — VSWR **1.010** on the shipped
  71.9 Ω dipole; cardioid **29.6 dB F/B against 3.4 dB** on the same wires;
  a Dolph floor of **−26.02 dB held to 0.04 dB**; a manifold decoding an
  independent receive run at **0.00° bearing error**. Every figure was already
  public in `PRO.md` and on the product page, so the stubs leak nothing.
  ⛳ **The ruling is enforced rather than trusted:** `tutorials_doc` now applies
  a separate contract to any 🔒 section — it must carry *What it does*, *What it
  measured*, the free alternative (stating the tier plainly, never coyly) and
  its gate, and it must **NOT** contain a *Do* or *You should see* section.
  A leaked walkthrough now fails the battery. **3/3 mutations.**
  ⛳ #27 is the split AJ called for: the sentence that matters — **the Assistant
  does not validate anything, the gates do** — is public, because it is what
  makes every other number in the file mean something.
* ⭐ **THE TUTORIAL STANDING ORDER IS MET — all 27 capabilities covered.**
  Every solver and every capability EMStudio ships now has at least one
  tutorial ending in a checkable number and naming the gate that pins it, and
  the four Pro capabilities carry public stubs. *"There is nothing showing how
  to use EMStudio"* is factually unavailable.
  Final additions: **#10 thermal CFD on your own solid** — anchored on an
  **exact** bound rather than a correlation (Nu_D **2.5511** inside the
  conduction sandwich **[2.3374, 2.6667]**, measured live), which also fails
  informatively in both directions: an unconverged solve reads HIGH, a
  lost-flux coupling reads LOW. Its convection rung is measured too —
  **Nu 18.3508** at Ra **1.317e6** vs Churchill **17.3838** (**+5.6 %**), with
  a buoyancy signature of **25.92 K** surface spread against the conduction
  rung's **0.147 K**, so *"did the flow actually start?"* is a question the
  gate answers rather than assumes. And **#11 conjugate heat transfer** — gap Nu
  **~6.5** (bracket **6.47–6.56**), ⚠ deliberately NOT the gate mesh's 6.85,
  which reads roughly 5 % high; the tutorial explains why the answer is a
  bracket (the scheme is formally first-order yet the three grids show
  p = 1.90, so the standard safety factor is not trusted) and records that an
  earlier "asymptotic-range check ≈ 1.0" was **withdrawn** because it was
  algebraically identical to f₃/f₂ and could not fail.
* ⭐ **Solver Setup has a gated user-visible number now — and finding it fixed
  four defects.** It was the last capability with no anchor: installing a
  backend has no measurable output. The fix was to gate the **readout** rather
  than the install — the version each backend reports. `solver_versions` (FAST,
  **5/5 mutations**) holds the VERBATIM `--version` output of all seven
  backends and asserts the table: Elmer **26.2**, gmsh **4.12.1**, nec2c
  **1.3.1**, openEMS **0.37.0-rc1**, FastHenry **3.0.1**, OpenFOAM **2606**,
  Palace **blank**.
  ⛳ **It re-measures rather than trusting the snapshot.** The fixtures pin the
  parser; a second pass probes every backend actually present and fails if one
  drifts off the table. The Elmer PPA ships dated devel snapshots and drops the
  previous one from its pool, so `apt upgrade` can move the installed solver
  with no EMStudio change at all — and seven surfaces quote **26.2**. An absent
  backend is skipped and counted out loud, never silently banked as coverage.
  ⚠ The apt package version (`9.0-0ppa0-<date>`) and the banner version
  (`26.2`) are different numbers; only the banner is user-visible, so only the
  banner is gated.
  ⚠⚠ **`ElmerSolver --version` carries a RUN TIMESTAMP**, so that column
  changed every time the user pressed Re-detect — a version that differs each
  time you look at it makes the whole table look untrustworthy. openEMS
  prefixed a table pipe, FastHenry ran on into its own help text, and Palace
  showed nothing. All four are user-visible and **none was failing any test,
  because nothing read that column** — the same shape as `band_picker`'s
  doubled unit.
  ⛳ Palace's blank is deliberate: it prints no version, so none is invented. A
  plausible-looking wrong version would be reported back to us as fact.
  ⛳ One of the gate's own rules had to be earned — "prefer a marked version
  over a bare dotted number" gave the same answer on all six real strings, so
  it was decoration until a **dotted-date** fixture made it load-bearing.
* **A duplicate `[1.0.0]` heading in this file.** Renaming a mis-titled
  "Unreleased" section on 2026-08-19 produced a SECOND `## [1.0.0]`, out of
  order between 0.99.1 and 0.99.0. It now reads as what it is — a dated slice
  of 1.0.0's content, not a release entry. ⛳ A version heading is a claim like
  any other, and two for one version is a claim that cannot be true.
* ⭐ **The filter / diplexer engine is REACHABLE — System ▸ Filter & Diplexer
  Designer (Pro).** `emstudio/system/filters.py` and its 35-check gate shipped
  in **v0.66.0** and **nothing reached them for four months**: no dialog, no
  menu command. A fully validated capability that no user could run is, from
  the user's side, indistinguishable from one that was never built.
  The dialog drives both pages — Butterworth/Chebyshev ladders in low-pass,
  high-pass, band-pass and band-stop, plus contiguous and non-contiguous
  diplexers — and reports the **component schedule in real part values**, not
  normalised prototype g. It recomputes nothing: every number comes from the
  same engine functions the gate pins, so screen and gate cannot disagree.
  ⛳ It also states two things a designer would otherwise discover the hard way:
  an **even-order Chebyshev does not terminate in R₀** (the real value is shown
  and named), and a contiguous diplexer's **composite input impedance** is
  reported at the crossover, because that is the number the whole topology
  exists to hold.
  ⚠ Pro-tier, so the same commit denies it in the free manifest, maps it to a
  `_ProTeaser("filters")` entry, adds it to the Pro zip and gives it a
  `_filter_designer_dialog` gui_smoke check — which asserts the schedule
  actually populates, because a designer rendering an empty table looks
  identical to one that works until you read it.
  ⛳ `docs/CAPABILITIES.md` had recorded "Engine only — Qt-free, no UI"
  accurately the whole time. **An "engine only" note is a FINDING, not a
  status**, and nothing re-read it.
* 🔴 **CRITICAL — openEMS silently accepted more than one excited port, and
  answered wrongly.** Every port created through the GUI carries
  `Excited=True`, but the guard tested `any(...)` while its own message and the
  entire S-parameter contract say **exactly one**. Adding a second port the
  obvious way produced a deck driving BOTH — openEMS accepts that — and the
  post-processing then computed `s11 = uf_ref / uf_inc` as though port 1 were
  the only source, so port 1's incident wave was contaminated by port 2's drive
  and **the S-parameters were silently wrong**: no exception, no warning, a
  plausible-looking answer. Found by an adversarial audit and **reproduced
  live** before being believed.
  Fixed by COUNTING excited ports and refusing more than one, naming the
  offending ports and pointing at `FullSMatrix` for the N-port case.
  ⚠ Shipped templates were never affected — `msl_filter` sets
  `port2.Excited = False` explicitly — and `FullSMatrix` is unaffected, because
  its runner drives one port per excitation and clears the rest. The new **Wave
  Ports from Selection** command now excites only port 1, since it would
  otherwise have built a model the new guard refuses.
* **A gate for the tutorials themselves.** `tests/validation/tutorials_doc.py`
  (FAST) asserts every numbered tutorial keeps the four-part shape, that each
  "Prove it" names a gate file **that exists**, that no number is used twice
  between the written and the planned lists, and that **no tutorial COUNT
  appears in the prose**. **5/5 mutations caught.** The near-term table had
  carried two `#7` rows and numbered induction heating as 12 while the master
  list called it 7.

### Fixed
* **The four remaining HIGH findings from the 2026-08-20 audit are closed.**
  All four had already survived an adversarial refutation pass; these are the
  fixes.
  - **`_lib_present()` reported every "lib" prerequisite as permanently missing
    on macOS and Windows.** It shelled out to `ldconfig` — glibc, i.e. Linux
    only — and turned the resulting `FileNotFoundError` into a bare
    `return False`, so a Mac with `hdf5`, `vtk`, `boost`, `cgal` and `gmp`
    already installed by Homebrew still refused to start the guided openEMS
    build, and no GUI action could clear it. Now platform-branched: Darwin
    probes Homebrew's own prefix for `lib<stem>*.dylib`, Windows returns True
    (DLLs resolve per-process; there is no loader registry to consult).
    ⛳ **The load-bearing change is that a probe which CANNOT RUN returns True,
    not False** — an unprovable prerequisite must never masquerade as a
    proven-missing one, and a genuinely absent library still fails the compile
    with its own accurate error. ⚠ `os.name` is `"posix"` on macOS **and**
    Linux — the trap this project has hit before — so the branch tests
    `sys.platform == "darwin"` explicitly.
  - **The SciPy-less proximity fallback was silently 5.9× high.** Measured:
    `x = 1.999 -> 0.062375` against `x = 2.001 -> 0.332166`, a **5.33× step**
    at the join, and the asymptote reads **5.9× above the exact Kelvin value**
    there (0.056103). Proximity loss is the one number litz wire exists to
    control, so that was a wrong answer about the reason the user opened the
    dialog. It now warns **once per session** rather than per frequency, so a
    thousand-point sweep produces one line.
    ⛳ **Deliberately NOT smoothed.** A continuous curve through the wrong
    values would look right and be just as wrong; the step is the honest
    signal that this path is in use at all.
  - **Shell injection / silent quoting failure in the OpenFOAM command
    builder.** The text goes to `bash -lc`, so the case directory and the
    bashrc path are shell **syntax**, not data. Hand-rolled `'%s'` quoting
    ended the quote on the first apostrophe (`/home/bob's cases/run` executed
    its remainder as commands), and the bashrc was not quoted at all, so a
    space truncated the source line and the step failed with a misleading
    "OpenFOAM environment not found". Both interpolations now go through
    `shlex.quote`. Neither path is exotic — FreeCAD documents live wherever
    the user keeps them.
  - **The ~200 MB Windows OpenFOAM installer was executed unverified.** Every
    other guided install verifies its download; this was the only one that
    runs an **arbitrary executable** (an NSIS installer) rather than unpacking
    an archive, so it was the single place a corrupted or tampered download
    did the most damage. It is hashed now.
    ⛳ **`WIN_NATIVE_SHA256` is left EMPTY on purpose and says so out loud.** A
    guessed pin would refuse every legitimate install, and inventing one is
    exactly the fabrication this project refuses elsewhere; the recipe for
    arming it is in the comment.
  ⚠⚠ **Two of these could not be verified on-platform.** `_lib_present()` and
  the litz fallback are the macOS and SciPy-less paths; the macOS build host
  was unreachable (no route to host) when they were written, so both are
  reasoned-and-reviewed rather than run. **They need exercising on the build
  host before anyone treats them as proven.**
* **A reply went out with a stale count, and the counts are now gone.** A
  drafted r/rfelectronics reply said *"Five of them"* on the day the sixth
  tutorial shipped — in a post whose whole argument was that this project's
  claims are checkable. Counts removed from `HELP.md`, the public README and
  `TUTORIALS.md`; the new gate above stops them coming back.
* **mmWave was overstated in two reader-facing documents.** `CAPABILITIES.md`
  and `ROADMAP.md` both said the full-wave engines "work from HF through
  millimetre-wave" as one span, citing only Palace's validation. The honest
  form is per engine and per structure class, and it is now written that way:
  **Palace sub-0.01 % at 39 and 57 GHz on CLOSED structures**; **openEMS gated
  to 3.68 GHz** (microstrip notch) and **2.45 GHz radiating** (patch); **NEC2
  at 296 MHz**. ⚠ **Nothing radiating is gated above 2.45 GHz** — tutorial 6
  said "above 6 GHz", which was true but generous, and is corrected to the real
  ceiling. The ROADMAP already applied exactly this standard to VLF
  ("unproven until gated") two paragraphs earlier.
* **`band_picker` printed a doubled unit at mmWave** — *"10.71 mm m
  wavelength"*, because `_fmt_wavelength` already carries its unit and the
  format string appended another. User-visible, and present for as long as the
  mmWave branch has existed, because the gate checked the ROUTING and never the
  prose. Now swept across seven decades in `small_antenna.py`, mutation-proven.
* **The v1.2.0 tutorial-6 runtime is a band, not a stopwatch reading.** "About
  45 seconds" was measured on one machine and is roughly half what this one
  takes. Wall-clock is machine-dependent and was deleted rather than re-stated
  once already this month; the same rule now applies here.
* **A fifth solve path started FastHenry without asking.** The Cable Designer's
  **current sharing** (`_current_sharing`) called `run_generic_gui` with no
  pre-solve estimate anywhere in the method, while its four siblings in the
  same dialog were all gated. It is a real external solve —
  `analyze_construction` -> `analyze_paths` -> `run_parallel_sweep`, one
  FastHenry process per frequency fanned across every core. Its measure is
  `conductors x nhinc` with **no** factor of two, because this path passes
  `fmin == fmax` with `ndec=1`, so `sweep_frequencies` yields a single
  frequency — ONE run, where the bundle-coupling siblings genuinely make two.
  Keyed under `fasthenry` so all three paths feed one measured history rather
  than each starting cold.
* **A far-field check that could not fail.** `pattern_sweep`'s *"results come
  back sorted by frequency"* asserted `== sorted(...)` against a fixture that
  was **already ascending**, so it held whether or not the parser sorted:
  deleting `out.sort(...)` from `parse_radiation_patterns_all` left the entire
  gate green. The identical lesson had already been learned for the CURRENT
  parser on 2026-08-07 — `gate_currents_blocks` builds its fixture descending
  for exactly this reason — and was never carried across to the far-field one.
  The sort is now proven on a DESCENDING file, plus a second check that each
  block keeps its OWN gains through the sort: sorting the frequencies while
  leaving the gain arrays where they were would satisfy a frequency-only check
  and silently pair every pattern with the wrong frequency. **3/3 mutations
  caught** — and that third mutation is caught ONLY by the gains check.
* **`CLAUDE.md` documented an `export_free.py` invocation that does not run.**
  `--check DIR` exits 2 with *unrecognized arguments* (`--check` is
  `store_true`); the working form is `--out DIR --check`. The next session
  would have copied the broken line straight out of the file — and the correct
  form immediately earned itself by catching that the new gate above was
  untracked and would have been silently missing from the free export.
* **Gate counts re-derived, not trusted.** 88 gate files -> **89**, FAST 38 ->
  **39** (`CLAUDE.md`, `README.md`), and the public `CAPABILITIES.md` claim for
  `pattern_sweep.py` corrected from *54 checks* to **79** — it had gone stale
  across two rewrites while nothing measured it.

## [1.2.0] — 2026-08-20 — a real `.sNp`: every port solved, and every solve priced first

### Added
* **A pre-solve time estimate, measured or absent — never guessed.** A solve
  asks first, showing what it is expected to cost and letting you back out; the dialog also states that progress is a live percentage with an
  ETA and that Cancel works, because "how long" and "can I stop it" are the
  same question asked twice. Muteable per-user with *Don't ask again*.
  `solvers/progress.py` already answered "is it hung?" once a run was under
  way, but its live ETA needs 3 s and 5 % done before it will speak — by which
  time the decision is made. The tempting fix is a cost model (NEC2 is O(N³)
  in segments, openEMS is timesteps × cells); that gives a shape, never a
  duration, because the constant is the machine. So estimates come from **this
  machine's own measured history**, bucketed logarithmically per backend by a
  scalar work measure, taken as the **median** so one run on a machine that
  slept cannot move it, and borrowed from a neighbouring size only one bucket
  away, only scaled by the work ratio, and only labelled EXTRAPOLATED. With no
  history it says so. Wired into all four solver paths — NEC2 and openEMS via
  `run_solver_gui`, Elmer and Palace at their own call sites (not inside
  `run_generic_gui`, which also serves non-solve work like fetching a model
  list). ⚠ It can never block a solve: every error path returns "proceed",
  because a broken estimate stopping real work would be the worse bug. New
  FAST gate `solve_estimate`, 8 mutations caught.
* **The full 2-port solve — two excitations (Palace AND openEMS).** Both
  backends solve ONE excitation per run by construction, so the complete 2x2
  S-matrix is two solves. Both solver objects gain **`FullSMatrix`**, off by
  default. (It was called `Full2Port` while two ports were the only order the
  solvers could do; see the N-port entry below for the rename.)
  * **Palace** takes it as a config parameter: `set_excitation()` drives
    exactly one port and clears any other (its contract is `Excitation ==
    Index`, and a port without the key is a matched termination). Every
    excitation runs against the **same mesh** — the property that makes the
    merged matrix mean anything — and writes to its own `postpro_eN`.
  * **openEMS** takes its excitation from the port object's `Excited` flag, so
    `_collect_ports()` gained an override that drives the requested port
    regardless of the document. The second FDTD run lives in `exc2/` and only
    its two NEW terms are taken (S22 from its driven-port file, S12 from
    `sparam_1_2.csv`); run 1 still writes exactly what it always did, in
    exactly the same place. ⚠ Fixed on the way past: the runner hardcoded a
    `.s1p` filename, which would have written a genuine 2-port matrix into a
    file named `.s1p`.
  `merge_excitations()` joins the columns and **refuses** rather than guessing:
  a frequency-grid mismatch is refused instead of resampled (two sweeps on
  different grids are two different experiments, and interpolating one onto
  the other manufactures a `.s2p` that looks measured), and two runs claiming
  the same term are refused because that means the excitations were not
  distinct. ⚠ **Costs a second solve**, and the pre-solve estimate counts it.
  New FAST gate `two_port_excitation` (5 mutations) plus live SOLVER gates
  `two_port_palace` (|S11| −28.0 dB, |S21| within 0.334 dB of 0, S12−S21
  4.2e−08) and `two_port_openems` (worst |S| 1.0053, S12−S21 7.0e−07,
  S11−S22 4.2e−07) — **both measured on real solves, not asserted**.

  ⚠ **Both live gates are built around a trap worth knowing.** A uniform coax
  and a symmetric filter both give S11 == S22 and S12 == S21 *by physics*, so
  a swapped-column mislabelling is INVISIBLE in the values. The proof is
  structural instead — each excitation's own output must carry its own column
  and the sets must be disjoint. Palace names the terms in its CSV header;
  openEMS names them in its filenames.
* **Touchstone export follows what was actually solved.** `write_touchstone`
  now writes `.sNp` for whatever order the solve COMPLETED and refuses
  otherwise, naming the missing terms. Both full-wave backends excite exactly
  one port by construction — openEMS refuses anything else, Palace marks port
  1 excited with the rest passive — so a run yields one **column** of the
  S-matrix. S11 and S21 are real; S12 and S22 do not exist anywhere, and
  reciprocity does not close the gap (it gives S12 = S21 and leaves S22
  unknown). A `.s2p` written today would have a fabricated half, and a VNA
  comparison would read it as measurement. ⚠ The default order is the largest
  **complete** matrix, not the largest port index mentioned — without that,
  today's S11+S21 result would have stopped writing the `.s1p` it always has.
  New FAST gate `touchstone_export`, 5 mutations caught including a transposed
  S11/S21/S12/S22 column order, which is the format's own trap.
* **N ports, not two.** The S-matrix chain was written 2-port-first and had
  four places where "two" was a literal rather than a count. All four now
  derive it, so a 3-port junction or a 4-port coupler runs the same path a
  2-port does:
  * **Mesh attributes are derived** (`gmsh_box.wg_port_attr` /
    `wg_wall_attr`): interior 1, ports 2..N+1, walls N+2. For N = 2 that is
    exactly the historical `interior=1, port1=2, port2=3, walls=4`, so every
    existing mesh and config is byte-identical. ⚠ **The wall attribute moves
    with the port count**, and the old constant `WG_WALL_ATTR` is 4 — which is
    PORT 3's attribute on a 3-port mesh. Tagging walls with it would hand
    Palace a face that is both a port and PEC, which it does not report as the
    error it is. The gate pins that collision so the constant cannot creep
    back.
  * **The BREP mesher takes N port faces** (`gmsh_brep.normalise_port_faces`),
    either as `(axis, at_max)` — the same slab query the 2-port path always
    used, which covers T and Y junctions and crosses — or as an explicit
    bounding box for what that shorthand cannot say. `ports=None` still means
    the two ends of `axis`, so nothing existing moves.
  * **`build_driven_config` takes `n_ports`** and builds that many wave ports.
  * **The excitation list follows the mesh** instead of being `[1, 2]`, and
    `set_excitation` now **refuses** an unknown port rather than clearing every
    excitation and driving none — a config Palace solves happily, returning a
    column of numbers with nothing behind them. Only reachable once the list
    stopped being a literal, which is precisely when an off-by-one becomes
    possible.
  * **openEMS loops** over the remaining ports (`exc<N>/` each) instead of
    hardcoding port 2, driving the document's own port NUMBERS — a user who
    deletes a port leaves 1 and 3 behind, and `range(1, n+1)` would ask for a
    port 2 that does not exist.
  * **The estimate prices N solves**, not two. It multiplied by 2 for a full
    matrix, which is right only for a 2-port and would have been the largest
    under-estimate in the product on a 4-port. ⚠ It falls back to **1**, not to
    a port count invented here, when an analysis cannot be counted.
  `Full2Port` is renamed **`FullSMatrix`** to match. Renamed outright rather
  than deprecated because it never reached a customer — the 2-port work is
  still unreleased — but documents saved while it was being proven are
  migrated on restore, since silently resetting the switch would turn a
  full-matrix solve back into a single column with nothing to show for it.
  New FAST gate `n_port_smatrix` (49 checks, **10 mutations caught**) built on
  a deliberately ASYMMETRIC 3-port fixture, plus a migration check in the
  FreeCAD smoke (1 mutation). ⚠ **Three is the smallest order that can catch
  any of this**: a uniform 2-port is symmetric, so a transpose is invisible in
  the values; the 2-port file is one line, so the layout rule never fires; and
  4 is the correct wall attribute for a 2-port, so the constant looks right
  forever.
  ⚠ **Scope, stated rather than implied:** the engine is N-port end to end
  (mesh → config → excitation loop → merge → `.sNp`), but the DOCUMENT still
  has no way to say which face is port 3 — `build_waveguide_model` infers two
  ports from the longest bounding-box axis, so every solve driven from the GUI
  is still a 2-port. The seam is wired; the face picker is not built.

### Fixed
* **Four more solve paths now ask before they start.** The v1.2.0 pre-solve
  estimate was wired into the four solver paths and the parametric CFD
  dialogs; a deliberate audit found four more that launch real solvers
  **directly** through `run_generic_gui`, which is why the earlier sweep — it
  looked at solver-object paths — could not see them. `confirm_solve` appeared
  nowhere in either file:
  * the **RFDF correlative manifold**, which is *N* NEC2 far-field solves, one
    per array element, sized from a ring count the user just typed;
  * the Cable Designer's **full-wave verify**, a real Palace FEM solve — the
    longest thing that dialog can start;
  * the Cable Designer's **FastHenry bundle coupling**, two runs, on both the
    coupling and the diff pages.
  ⚠ Each states its own work measure, matched to the backend it uses, so the
  new paths share that backend's measured history instead of each starting a
  private bucket. The cable dialog's OpenFOAM path was already covered — it
  delegates to `convection_dialog`, which confirms.
* **A validation gate that could not fail, and is now proven to fail.**
  `pattern_sweep`'s `gate_wiring` and `gate_writer` (18 checks) asserted that
  `runner.py` and `writer.py` **CONTAINED literal lines** — they tested what
  the files SAY, not what they DO. Measured: **three behaviour-destroying
  mutations all stayed green**, including turning `if multi:` into
  `if False:`, which makes the entire multi-frequency branch — the feature the
  gate exists to defend — unreachable while every asserted substring survives.
  Both are rewritten to drive the real code: `gate_writer` writes REAL DECKS
  and reads the FR/RP cards back (the artefact nec2c consumes, the same
  standard the Elmer gates apply to their `.sif`), and `gate_wiring` runs the
  REAL runner with only the binary and the deck writer stubbed, asserting on
  the `SweepResult` it returns. The same three mutations are now caught 3/3.
* **`export_free.py --check` was blind to renamed files.** `drift()` compared
  every file at its SOURCE path and never applied the manifest's rename map,
  so `docs/README.free.md` was reported *missing* for ever, its published copy
  `README.md` was reported *extra* for ever, and — the part that bites — the
  public README **was never compared against its source at all**. Real drift in
  the first file any visitor reads would not have shown up. Two permanent false
  positives also train the reader to skim the checker.
* **`SweepResult` declares its optional extras.** `farfield`, `farfields`,
  `currents`, `currents_all` and `nearfield` were bolted on after construction
  by the NEC2 and openEMS runners and declared by no `__init__`, so every
  reader had to guess whether the attribute existed. `s_others` was given a
  real field for exactly this reason and its four siblings were left behind.
  `None` / `[]` now says "this run produced none", which a reader can act on,
  where a missing attribute is only a question.
* **A `.s3p` was written as one long line, and that is not the format.**
  Touchstone puts a whole frequency entry on one line for 1 and 2 ports, but
  from **3 ports up it is one matrix ROW per line**, wrapped at four pairs per
  line from 5 ports up. The writer emitted every order as a single line, so
  any `.s3p` it produced was non-compliant — other tools reject it or, worse,
  misparse it. Nothing consumed a `.s3p` yet, which is exactly why no gate
  caught it. 1- and 2-port files are unchanged, quirk column order included.
* **`s_others` is a real field now.** The transmission terms were an
  undeclared attribute bolted on after construction by the openEMS and Palace
  runners, so every reader had to guess whether it existed —
  `results_dialog` guarded with `getattr`, `cable_dialog` did not, and a NEC2
  or Elmer result reaching that path was an AttributeError waiting for a user
  to find.

## [1.1.0] — 2026-08-19 — CFD on what you select, and FastHenry's licence resolved

### Added
* **FastHenry redistribution — unblocked, built, and STAGED.** The licence
  question that kept Windows users compiling their own FastHenry is resolved
  in writing: the M.I.T.-copyrighted material is governed by the 2003
  re-release (distribution permitted, notice must travel), and
  FastFieldSolvers' own modifications are LGPL per their General Manager's
  statement of 2026-08-13 ("you can redistribute the binaries"). The release
  assets exist and are verified — `tools/build_fasthenry_dist.py` compiles
  fasthenry.exe through the shipping build path, packages it with both
  licence texts and the complete corresponding source (exact patched tree,
  upstream commit 363e43e), and then proves the SHIPPED zip solves a
  closed-form copper bar on a bare PATH before it may ship. The guided
  Install plan is staged (`FASTHENRY_WIN_INSTALL_STAGED`), deliberately not
  live until the M.I.T. TLO answers the confirmation request; the activation
  checklist rides with the constant. Downloads verify a pinned **sha256**
  now: `run_win_install` gained optional per-plan hash pinning (verify
  before extraction, refuse loudly on mismatch) — pinned for self-hosted
  assets, deliberately absent for upstream URLs whose bytes legitimately
  refresh — and **self-hosted now IMPLIES pinned**: the smoke gate requires
  a sha256 on every self-hosted plan, and the existing nec2++ asset is
  pinned from the live zip. Gate: `fasthenry_guidance` grew 16 checks
  (staged-plan shape + the pinning behaviour end to end through the real
  installer, with the hash expectation computed independently of the code
  under test); 6 mutations caught, two of them found by adversarial review
  (a hashlib-algorithm swap and a log-wording drift that silently disarmed
  the ordering check). Stale user-facing licence text repeating the
  superseded "noncommercial, no redistribution" reading is corrected in
  Solver Setup hints, README, the free README and the user manual.
* **Conjugate natural convection — measured, anchored, gated (ROADMAP §8c,
  first rung).** `cht.gap_nusselt()` turns a solved buoyant CHT case into
  (q, T_interface, Nu, Ra) via the validated solid-mean recovery — an
  engine function, so the coming dialog and the gates measure through one
  door. New SOLVER gate `openfoam_cht_convection`: the 40x60 gap at
  interface Ra ~8.5e5 must land Nu in **[5.5, 8.6]** — a window deliberately
  wider than every in-range reference (Berkovsky-Polevikov 6.64 at A=4,
  ElSherbiny-class 6.41), because its job is to keep a geometry artifact
  near the conduction limit dead rather than to certify a correlation; the
  gate's 40×60 mesh measures 6.85, and the
  interface-referenced Ra in [5e5, 9e5] (independently kills both the
  conduction limit and a nominal-drop referencing slip), and the interface
  temperature must drop below the conduction answer. FAST identity checks
  in `cht_setup` (conduction mean → exactly Nu 1, q, T_int; Ra linearity);
  4 mutations caught. ⚠ A citation correction that outlived three session
  notes: the "Berkovsky-Polevikov 8.549" reference was MacGregor & Emery —
  B-P with its aspect factor gives 6.6-6.9 here.
  **And the mesh is no longer suspect.** A refinement pass on the FIXED
  mesh gives 40×60 → 60×90 = Nu **6.8529 → 6.6957 (−2.3 %)**, both proven
  converged from the solver log (max-T drift ~0 over the last 1000
  iterations, residuals ~1e-8). That kills the 08-17 data point which had
  refinement collapsing Nu 1.8768 → 1.2001 *toward* the conduction limit —
  that was the swapped-face-set geometry artifact, not resolution, and the
  signature is now gone. 6.6957 lands inside Berkovsky-Polevikov's own
  6.6-6.9 band.
* **Analysis ▸ Solve Conjugate Heat Transfer (slab + air gap)… — the §8c
  dialog.** A solid layer against a vertical air gap, the two regions
  COUPLED, so the interface temperature is solved rather than assumed.
  Parametric and honest about it (the dialog states it does NOT read the
  document — the reference-trefoil lesson). Buoyancy off reproduces the
  closed form to 5 decimals live; buoyancy on reports the gap Nu,
  through-flux, solved interface temperature and interface-referenced Ra —
  solved with **real air near 300 K** (`make_case` pins `target_ra = 0`; a
  tuned viscosity is for gates, not users — gate-enforced), with regime
  warnings when the case leaves the validated envelope: Ra beyond laminar,
  aspect outside 2–10, a film temperature far off the 300 K property
  constants, or a solid too conductive for the Nu recovery to measure —
  and an outright REFUSAL of hot faces the Boussinesq air model cannot
  represent (its linearised density reaches zero at ~603 K). Worker thread + REAL Cancel (`run_cht` grew the same
  `cancel` contract as `run_solid`), and *Show gap field in 3-D view* via
  new multi-region VTK support (`vtk_export` `region=` — `foamToVTK
  -region` layout MEASURED on v2512, verified end to end on a live case).
  10 new FAST checks in `cht_setup` (the dialog's headless contract);
  3 more mutations caught (derived-mu, dead regime warning, dropped
  honesty phrase).
* **CFD on the solid you SELECT — Analysis ▸ Solve Convection on Selected
  Solid (open air)… (ROADMAP §8a).** Select any solid in the document — a
  coil, a PCB, a housing — enter its dissipated power, and OpenFOAM solves
  its natural convection: the solid is tessellated AS-IS (document
  orientation, gravity −z), immersed in an open-air box (far walls at
  ambient — the honest reading of "no enclosure in the model"), the power
  becomes a surface heat flux, and the result is the surface temperature
  rise, the mean film coefficient, and the solved field loadable into the
  3-D view. Long solves run on a worker thread with a real Cancel.
  **Anchored on a sphere, both ways, measured live (cells_bg 32):**
  * conduction (g = 0): Nu_D **2.5575** inside the EXACT two-sided
    sandwich **[2.3374, 2.6667]** (concentric-shell closed forms bracket
    the box domain by Dirichlet monotonicity — citation-free);
  * free convection: Nu_D **18.17** at the resulting Ra_D 1.33e6 vs
    Churchill's sphere correlation 17.42 — **+4.3 %**, inside the
    correlation's own scatter, beside the bundle ladder's cylinder rungs.
  New gates: `solid_setup` (FAST, offline — 6 mutations caught) and
  `openfoam_solid` (SOLVER, the live sphere rungs). Scope stated in the
  dialog: laminar, constant properties at a film temperature (the dialog
  warns when the solved film strays), no enclosure geometry read yet, no
  radiation. Wind on structures remains ROADMAP §8b, blocked on a
  turbulence anchor.

### Fixed
* **The convection solve can now actually be cancelled — and no longer
  freezes FreeCAD.** The Convection Designer ran its multi-minute CFD
  synchronously on the GUI thread, so the whole window went Not Responding
  and the Close button, while visibly present, could not be serviced until
  the very solve it was meant to stop had finished. The solve now runs on a
  worker thread (the installer dialog's proven idiom) with a **Cancel
  solve** button that kills the running OpenFOAM chain — the whole process
  group, not just the wrapping shell, so no orphaned solver keeps burning
  CPU behind a cancelled dialog. Closing the dialog mid-solve cancels too.
  New FAST gate `openfoam_runner_cancel` (prompt return, `cancelled=True`
  report, child-process-dead), 3 mutations caught.
* **The OpenFOAM menu command now says it solves the built-in REFERENCE
  trefoil.** "Solve Convection" read as "solve my document": a user with a
  helical coil in the viewport was told a CFD was running "on three cables"
  with no way to know those cables were a built-in reference geometry
  (three 20 mm at 30 mm pitch) and that nothing in the 3-D view is ever
  read by that path. The menu entry, tooltip and dialog now say so in as
  many words, and point at the Cable Designer's Bundle tab — the door that
  solves YOUR bundle. (The wider principle this surfaced — CFD should
  attach to the thing you select, thermal on a coil or PCB, wind on a
  structure — is now a designed roadmap item; see ROADMAP §8.)

## [1.0.0] — 2026-08-16 — one-point-oh, and a free 14-day trial

The roadmap that started this project is complete — every planned section
shipped and gated (§1 Element Designer, §3 AI assistant, §4 Watt breadth,
§5 co-site, §6 coverage, §7 System Designer, the OpenFOAM thermal arc), the
first user bug reports have been fixed and verified on all three OSes, and
the free/Pro split has been public since v0.77.0. This release marks it.

### Added
* **A free 14-day trial of EMStudio Pro.** The blind leap was the last wall
  in the funnel: $149 on faith from an unknown brand. The trial is the SAME
  Pro zip, offered as a $0 download at the same store: install it and press
  **Start free trial** in Help ▸ EMStudio Pro — no key, no account. After 14
  days the Pro commands stand down and the free workbench continues
  untouched; entering a purchased key at any time simply replaces the trial.
  * Serverless like everything else in the licence path:
    `licence.start_trial()` / `trial_status()` keep a dated record beside the
    activation cache. It is HMAC-stamped so a casual text edit reads as
    expired rather than fresh — and deliberately no stronger (deleting the
    file re-trials; the person determined enough was never a lost sale, and
    clock-tamper paranoia costs more goodwill than it protects revenue).
  * Precedence is absolute: a licence key always outranks trial state, so a
    refunded purchase can never keep working behind a leftover trial record.
  * The licence dialog gains **Start free trial**; the Pro teaser dialogs
    gain **Try free for 14 days…**; About/Help/PRO.md copy carries the offer.
  * Gate `pro_licence` grew 12 trial checks (fresh start = 14 days, expiry,
    tamper-reads-as-expired, no restart, key-over-trial precedence — including
    the decisive case: an ACTIVE trial must not mask a key Gumroad REFUSES).
    Mutation-proven: dropping the MAC check, inverting key/trial precedence
    and stretching the window were each caught.

### Notes
* Versions 0.99.0/0.99.1 are included; see their entries below. The teaser
  entries in the free build (v0.99.1) now offer the trial as their soft CTA.

## [0.99.1] — 2026-08-16 — the free build points at Pro instead of hiding it

### Fixed
* **gui_smoke's two reds from the v0.99.0 session are green again.** Both
  pre-dated the teaser work (verified by stashing it and re-running HEAD):
  * **The viewport scrubber could still land on the wrong monitor.** The
    v0.99.0 `_clamp_into` fix computed the right target, but the window
    system delivers a moveEvent AT the requested point and only THEN the
    adjustment that yanks a freshly shown tool window to the primary screen
    — so the first placement onto a negative-coordinate monitor ended at
    (0, 0) anyway, and neither a synchronous check nor a zero-delay timer
    could see it (pos() reports the requested point until the adjustment
    lands). The scrubber now records its intended position and re-asserts
    it ONCE from `moveEvent`, synchronously, inside a half-second watch
    window — long enough to outlive placement churn, far shorter than a
    human reaching for the title bar, so a drag is never fought.
  * **The Solver Setup gate still asserted "no Build button on Windows",**
    which was the truth until v0.99.0 made it false deliberately: FastHenry
    has no usable Windows binary, so `win_source_build_plan()` compiles it
    with the machine's own toolchain (and returns None without one). The
    gate now asserts the real contract — a Build button only where a
    Windows source-build plan exists, and `build_plan()` (the POSIX bash
    recipe) still None everywhere under nt.

### Added
* **The free workbench now SHOWS the paid features it does not have.** Until
  now `export_free.py` deleted the Pro commands outright, so a free user's
  System menu simply had a hole in it and the only mentions of Pro were an
  About section and a Help entry that reads like an install chore. Measured
  the day this shipped: **145 estimated installs, 111 page views, 1 star and
  0 sales** — nobody buys a room they never learn exists.

  The four entries (Matching Designer, Array Designer, RF Direction Finding,
  AI Assistant) now stay in their menus marked "(Pro)" with a badge icon, and
  clicking one opens a single explainer — what the feature does, what it was
  MEASURED against, and the price. New `emstudio/ui/pro_teaser.py` (public;
  strings and a dialog, no paid logic) plus a new `emstudio_pro.svg` badge.
  The four real Pro icons stay denied, so browsing the public repo still does
  not enumerate the paid surface.

  Deliberately not nagware: nothing ever pops up on its own, every dialog is
  opened by a click the user chose, and every claim is a measured number from
  a validation gate with its comparison (29.6 dB vs 3.4 dB front-to-back;
  −26.02 dB Chebyshev floor to 0.04 dB; 0.00° manifold decode).
* **A matching pointer at the one moment it is useful** — the sweep-results
  dialog shows `legal.PRO_TEASER_MATCHING` as one quiet grey line **only**
  when the run says the element is not matched (`VSWR_min > VSWR_ACCEPT`) and
  **never** to someone who already has Pro installed. That string and
  `PRO_TEASER_ARRAY` had existed since v0.77.0, written for exactly this
  ("shown WHERE THE NEED APPEARS rather than as a nag"), and had never been
  displayed anywhere. The rule lives in `legal.pro_hint_applies()` — policy,
  GUI-free, so the gate can test it without PySide.
* Gate `pro_teaser` (FAST, Pro-side only — it imports the exporter, which is
  denied to the public tree). Mutation-proven four ways: inverting the rule,
  a manifest key with no FEATURES entry, a menu entry that loses its "(Pro)"
  marker, and a feature that loses its evidence were each caught.

### Changed
* `strip_commands_src` → **`teaser_commands_src`**, and the manifest's
  `strip_commands` list → a `[teaser_commands]` id→key table. Only two of the
  five places a command id lives now change on export: the paid class is
  deleted and its `addCommand` is re-pointed at `_ProTeaser("<key>")`. The
  constant, the id list and the menu row stay. The exporter refuses a key
  with no `FEATURES` entry — that would ship a menu item which RAISES when a
  buyer clicks it — and the audit now checks the teaser module and its icon
  actually reach the public tree.
* Fixed in passing: the old strip left a **stray leading separator** at the
  top of the free build's System menu (it removed trailing ones only). With
  the entries restored the separator is doing its job again.

## 1.0.0 — engine work, added 2026-08-14 and shipped in the 1.0.0 tag

> ⚠ **This is NOT a second 1.0.0 release.** The 1.0.0 release notes are the
> `## [1.0.0]` section above; this one records engine work added on 2026-08-14,
> between 0.99.0 and the 1.0.0 tag, which is why it sits here chronologically.
>
> Its heading has been wrong twice. It was titled **"Unreleased"** until
> 2026-08-19 even though its content had shipped; correcting it to
> `## [1.0.0]` then produced a **DUPLICATE version heading** — two sections
> claiming to be the same release, out of order. The brackets are dropped now
> so it reads as what it is: a dated slice of 1.0.0's content, not a release
> entry. ⛳ **A version heading is a claim like any other**; two of them for one
> version is a claim that cannot be true.

### Added
* **Conjugate heat transfer** (`solvers/openfoam/cht.py`, `run_cht`). Every
  thermal case before this imposed a condition on the cable surface — a wall
  temperature or a wall flux — which is an assumption about the answer. CHT
  solves solid and fluid together and lets the interface temperature come out
  of the solve. Anchored where the answer is EXACT: with `g = 0` the stack is
  conduction in series, and a linear profile's cell-average equals its analytic
  mean on uniform cells, so both region means are exact AND mesh-insensitive —
  **solved 337.29278 / 312.29278 K against closed-form 337.29278 / 312.29278,
  +0.00000 K**. Gates `cht_setup` (FAST) + `openfoam_cht` (SOLVER).
* **Buoyancy for CHT** — 2-D mesh, `Boussinesq` equation of state and a derived
  Rayleigh number. ⚠ `rhoConst` makes buoyancy IMPOSSIBLE (constant density
  cannot answer temperature, so gravity is inert and the case silently returns
  the conduction answer), and one cell up the cavity leaves a convection cell
  nowhere to turn over — `buoyant` therefore requires BOTH. Proven at the
  conduction limit: gravity ON at Ra 100 returns the closed form to
  **+0.00007 K**. Convection itself is NOT yet validated — see below.
* **Unsteady wind loading** (`WindCase(transient=True)` → `pimpleFoam`), which
  reaches the Reynolds numbers where the flow actually sheds. Anchored on three
  independent quantities: **Re 100 → Cd 1.3411, St 0.1647, Cl amp 0.3275** and
  **Re 150 → Cd 1.3283, St 0.1835, Cl amp 0.5202**, against Williamson's
  laminar correlation (0.2 % and 0.04 %). ⚠ A transient solve does not
  legitimise a high Reynolds number: above ~190 the wake goes 3-D and
  `TURBULENT_RE` refuses it. Real antenna loading still needs a turbulence
  model, which is not built.
* **The solved OpenFOAM field in the 3-D view** — Analysis ▸ Show Convection
  Field in 3-D View. The bundle factor is one number distilled from a whole
  field; the case directory is now carried out of the solve so the field can be
  opened. Volume opaque, boundary patches at 78 % transparency (the enclosure
  encloses the volume, so an opaque patch hides what the view exists to show).
* **A Build button for FastHenry on native Windows**, compiling from source —
  it is the one backend with no usable Windows binary. Appears only when a
  compiler is actually present; EMStudio never bootstraps a toolchain.

### Fixed
* **Run Solver rejected the OpenFOAM solver** with "Unknown solver type",
  which reads like a corrupt document. It now delegates to the convection
  command (delegates, not duplicates — mixed bundles store per-group factors
  through a different door).
* **Solver Setup froze FreeCAD.** Detection ran on the GUI thread from
  `__init__`, so the freeze happened BEFORE the window painted. Now a worker
  thread plus a polling timer, with a "Detecting…" placeholder.
* **FastHenry guidance was a dead end.** The FastFieldSolvers bundle ships no
  `fasthenry.exe`, and its `FastHenry2.exe` is Automation-only — their own
  release notes record that command-line arguments were REMOVED in 2004, and it
  hangs when given any. Detection is deliberately NOT taught that binary
  (reporting it found would hang every solve); the hint and a new status note
  explain the situation instead.
* **`CMD_CONVECTION_FIELD` was registered but missing from `ALL_COMMANDS`**, so
  smoke's GUI registration contract failed under FreeCAD. It shipped CI-green
  because CI runs `python3 smoke`, which skips that contract.
* **Conjugate buoyant runs took the better part of an hour.**
  `momentumPredictor no` on a buoyancy-driven flow leaves velocity to be
  updated only through the pressure correction, so GAMG hit its 1000-iteration
  cap every step while the energy residual was already ~1e-8. With the
  predictor on, tuned GAMG and `residualControl`, **4000 iterations run in
  155 s, ~25x faster** — and the exact conduction case is unchanged.
* **The Rayleigh length scale was the cavity height.** A side-heated vertical
  gap is governed by the GAP WIDTH, with H/L entering separately. A case asking
  for Ra 1e6 really had a width-based Ra of 1.56e4 and returned Nu 1.014 — not
  a wrong solve so much as an answer to a different question.

### Fixed (was a Known limitation)
* **Conjugate natural convection now reproduces the references** — the deficit
  (Nu 1.9 where correlations say ~7-8.5) was `write_cht`'s blockMeshDict with
  the `topBottom`/`frontAndBack` face sets SWAPPED: the empty faces sat on
  gravity's own Y-planes and the Z-planes became no-slip walls one cell apart,
  a scale-invariant Hele-Shaw drag. Found when a 200x scale-up left Nu
  identical to four figures. Fixed and verified: the coupled two-region 5 mm
  gap gives **Nu 6.85** vs the incompressible single-region reference 6.99
  (2 %) and the vertical-slot correlations' 6-8.5 band; T_int and q respond
  to convection exactly as they should. Along the way the shipped cavity was
  validated against de Vahl Davis at Ra 1e4/1e5/1e6 (+0.3/+0.9/+3.0 %) in BOTH
  solver paths — a convective-regime validation the cavity gate never claimed.
  The setup gate now verifies mesh GEOMETRY from vertex coordinates rather
  than patch labels, and fails on the exact shipped bug (mutation-proven).

### Fixed
* **The floating pattern scrubber landed on the wrong MONITOR.**
  `BalloonScrubber._position_over_view` computed its position from the active
  3-D view correctly and then ended in `move(max(x, 0), max(y, 0))`. A Windows
  monitor placed left of or above the primary has NEGATIVE global coordinates,
  so with FreeCAD on such a screen that clamp threw the scrubber onto the
  PRIMARY monitor — a different screen from the viewport it drives. Reported as
  "missing" (AJ, 2026-08-13); it was on the other screen. It is now contained by
  the geometry of the screen the 3-D view is actually on
  (`ref.screen().availableGeometry()`, then `screenAt`, then the primary), in
  BOTH directions — the old line had no far-edge containment either, so a view
  near a screen's bottom-right pushed it off just as invisibly. Positioning
  stays cosmetic and still fails silently by design. Gated in `gui_smoke` with
  the second monitor injected through the reference widget (the offscreen
  platform reports one screen at (0, 0)); 7/7 mutations caught, 7 distinct
  signatures.

## [0.99.0] — 2026-08-12 — a current per member, and FastHenry's licence resolved

### Added
* **A per-member Current (A) column in the Cable Designer's bundle table**, so
  mixed LOADING is reachable without the API. Each member's stated current
  becomes its own I²R loss, its own wall flux, its own snappy patch and its own
  convection factor — the v0.98.0 capability, now usable.
  ⚠ **Two different diameters are in play and conflating them is the trap:**
  the resistance uses `conductor_d_m` (the metal that dissipates), the flux is
  spread over the ENVELOPE `od_m` (the surface the air touches). Gated as one
  pinned expression, and both directions of the swap are caught.
  ⚠ Current is **per copy**, matching what `qty` already means everywhere else.
  ⚠ **All-or-nothing.** A part-filled column is an incomplete answer, not a
  mixed one; the bundle falls back to a single typed gradient rather than
  defaulting the blanks, because an invented heat load standing beside measured
  ones is indistinguishable in the result. Forcing the loaded path on a
  part-filled bundle raises, as does a current with no conductor diameter.
  ⚠ `t_cond_c` for R(T) is an ASSUMPTION and a circular one taken too
  seriously; the dialog takes the Thermal tab's own insulation-class limit so
  the two pages at least assume the same thing.
* **Fixed while building it:** `build_dialog` decided "mixed" from the SIZE
  count, so a one-diameter bundle whose cables carried different currents would
  have gone down the single-diameter path and collapsed both loads into one
  answer. Keyed on GROUP count now. `describe_plan` likewise unpacked 3-tuples
  and would have raised on the loaded path — the one it most needs to describe.

### Fixed
* **FastHenry's licence position, corrected from PRIMARY SOURCE.** Enrico Di
  Lorenzo (FastFieldSolvers) answered, and the 2003 M.I.T. re-release is
  reproduced verbatim in his own `WinMSVS` `license_for_sources_4.0.txt`: it
  grants "use, copy, modify, **sell and/or distribute** … for any purpose".
  The 1994 "distribution strictly prohibited" header still on 18 `master`
  files is **superseded** — backporting dropped the newer notice, which he
  confirmed. ⚠ **The letter to the M.I.T. TLO is moot; do not send it.**
* ⚠ **Downloading FastHenry was never restricted for a USER.** Every
  restriction discussed was about EMStudio hosting the binary. README's
  footnote now leads with that instead of implying otherwise.
* **The Windows hint linked a page that lists no files.**
  `fastfieldsolvers.com/download.htm` is a registration form; the real file
  list is `dwnld02.htm`, and it is not gated — probed: HTTP 200,
  `application/octet-stream`, 27,202,233 bytes for
  `fastfieldsolvers_bundle_5.2.0_setup_x64.exe` (FastHenry2 + FastCap2 +
  FasterCap + FastModel). The hint now names the bundle and links that page,
  and the source comment claiming the site gates downloads behind a form is
  corrected. FastHenry stays out of the guided installs on the LICENCE
  question alone, not on availability.
  ⚠ Still open, and the only thing blocking an Install button: the licence on
  FastFieldSolvers' OWN 64-bit modifications — his email says LGPL, their
  licence file's §2 grants only a right to use.
* **Mutation harness, third fault of one family.** A mutation that made the
  gate raise `KeyError` scored as a SURVIVOR, because the harness read an empty
  accumulator without asking whether the gate finished. It now treats a raised
  exception as a failure, on top of running both gates, reading either
  accumulator name, and refusing a gate that produced no check output.
  **32/32 caught.** The one duplicate failure signature was investigated, not
  waved through: the two "which diameter goes where" mutations are two
  spellings of one conflation, and a check broken by one but not the other is
  not constructible — both diameters appear multiplicatively in one expression.

## [0.98.0] — 2026-08-12 — same size, different current, different factor

The v0.97.0 per-size result was keyed by DIAMETER, so two cables of one size on
different losses collided and the solve had to be refused. The key was simply
wrong — a group is *(diameter, wall flux)* — and fixing it turned out to expose
the bigger of the two effects: **18.3 % between two identical cables**, against
12.3 % for a 20/10 mm diameter mix.

### Added
* **MIXED LOADING within one diameter — two same-size cables on different
  losses now get their own factors instead of being refused.** v0.97.0 keyed
  the per-size result by DIAMETER, so a same-size pair collided and one was
  silently dropped; it had to refuse the arrangement rather than lose a group.
  A group is really **(diameter, wall flux)** — that is what one snappy patch
  can carry — so the result is now keyed by **patch**. Nothing about the mesh
  changed: the case writer had always split those cables onto separate patches
  correctly. It was bookkeeping, and the bug it caused was the dangerous kind,
  because a lost group is a cable rated on somebody else's number.
* **MEASURED — and it is a bigger effect than the diameter mix.** Two 20 mm
  cables, same size, same 0.20 m enclosure, only the flux differs:

      20 mm @ 400 K/m   dT 2.14349   Nu 3.7322 @ Ra 5359   factor 0.9876
      20 mm @ 100 K/m   dT 0.79277   Nu 2.5228 @ Ra 1982   factor 0.8346

  **18.3 % apart for two cables of the SAME SIZE** — against 12.3 % for the
  20/10 mm diameter mix. The LIGHTLY loaded cable is the worse cooled: its own
  driving dT is small and it sits in its neighbour's warm field, so the
  correlation flatters it most. Quoting "the 20 mm factor" for that bundle is
  wrong by 18 % for one of them.
  ⚠ The dT ratio is **2.70 for a 4:1 flux ratio** — neither the 1.0 a shared
  boundary condition would give nor the ~3.0 of two uncoupled cables. That is
  what two cables genuinely heating each other in one enclosure looks like,
  and it is the gate's proof that this is ONE coupled solve.
* `factor_for(d)` still answers directly whenever a diameter is unambiguous, so
  the common case did not get harder; it refuses, **naming the fluxes**, only
  when one diameter really does carry several groups. `by_size` likewise
  refuses rather than dropping a group. `SizeFactors` keys ambiguous sizes as
  `<mm>@<K/m>` and leaves unambiguous ones bare, so documents written by
  v0.97.0 read back identically.
* ⚠ **The staleness key now sees the loading.** Which cable carries which loss
  changes every group's answer, and the provenance's "100..400 K/m" range
  summary cannot tell an arrangement from its mirror. A staleness check that
  cannot see a change is not a staleness check.
* **The assistant gained the rule that would otherwise have gone silent.** A
  bundle of ONE diameter has `sizes == 1`, so the mixed-diameter note never
  fires — and yet its cables have different factors. `thermal_advice` rule 6b
  fires on GROUPS, before any CFD, and the free tier carries the same warning
  in plainer words.
* ⚠ **API-level for now.** The Cable Designer's bundle table has no per-member
  current column, so the UI cannot yet build a mixed-loading case; the dialog
  and the advice already handle it for the day it can.
* **Gated**: `openfoam_bundle` grows a live `load` rung — two 20 mm cables,
  identical geometry, only the flux differing, which makes it the sharpest
  attribution test here (the mixed-DIAMETER rung cannot say this, because
  there D and the flux both change at once). 12 488 cells, **175 s**.
  Equal face counts are an EQUALITY, not a band. `thermal` covers the per-group
  arithmetic and every refusal in the FAST tier; `assistant` covers rule 6b;
  `smoke` covers the `@`-keyed document round-trip.
  **Mutations: 25/25 caught with 25 DISTINCT failure signatures.**
  ⚠ Two harness faults found and fixed on the way, both of which had scored
  real mutations as survivors: the harness ran only ONE of the two gates, and
  it read `_FAILED` when the thermal gate accumulates into `FAILURES`. It now
  runs both and **refuses to score a gate that produced no check output** —
  a green from a gate that never ran is not a green.

## [0.97.0] — 2026-08-12 — a CFD number for the bundle you actually have

Three OpenFOAM slices land together: the **mixed-diameter bundle** (the one
that makes the convection button useful on the shipped default cable mix), the
**Joule coupling** that drives the wall flux from the conductor's own I²R, and
**wind loading** — the first mechanical axis this workbench has ever had. Plus
a retraction: the `fvOptions` blocker was mine, not OpenFOAM's.

### Added
* **MIXED-DIAMETER BUNDLES — the convection button no longer refuses on first
  click.** The shipped default cable mix is mixed, so the feature that landed
  with phases A+B was honest and useless: `Nu_D` is built on a diameter, a mean
  of unlike cables has no defensible definition, so it raised. What makes it
  answerable is that the question was the wrong shape — **a mixed bundle does
  not need ONE Nusselt number, it needs one per size.**
  Each size group is written as its own STL solid, becomes its own snappy
  geometry entry and therefore its own **patch**; the solve reports a separate
  mean surface temperature per size, and each size gets
  `Nu_D = D_i (dT/dn)_i / (T_i - T_inf)` against **its own** diameter and its
  own solved dT. Verified live on v2512: snappy emitted `cables_g0_d20p0` and
  `cables_g1_d10p0` as two `wall` patches, checkMesh **Mesh OK**.
  Nothing is averaged across unlike cables at any point.
* **MEASURED — and the measurement is the argument for the feature.** Fourth
  rung of the same ladder: same three centres, same 0.20 m enclosure, same
  400 K/m, two of the three cables shrunk 20 mm -> 10 mm, nothing else moved.

      1 x 20 mm   Nu 3.6097 @ Ra 5541   Churchill-Chu  -5.21 %   factor 0.9479
      2 x 10 mm   Nu 1.9997 @ Ra  625   Churchill-Chu -15.62 %   factor 0.8438

  **The two sizes' factors are 12.3 % apart** — one factor for this bundle is
  wrong by 12 % for one of its sizes. Both still sit BELOW their own
  correlation, so the bundle penalty is per size, not a property of one
  diameter. And the 20 mm cable recovers most of the penalty when its
  neighbours shrink: **Nu 3.1542 -> 3.6097 (+14.4 %)**, Churchill-Chu error
  **-19.72 % -> -5.21 %**, because smaller neighbours dump less heat into the
  same air. ⚠ `converged` is False on both (residualControl never fires on
  this domain, as on the cylinder); Nu drift between the last two snapshots is
  **4.1e-5 and 2.6e-4**, which is the honest test.
* **`BundleCase(cables=[(x, y, d)])`** beside the original
  `centres=`/`d_cable=`; **`MixedBundleNusselt`** (per-patch readings, and it
  REFUSES a single `nu_d`); **`solve_mixed_bundle_factor()` ->
  `MixedBundleFactor`** with `factor_for(d)`, `worst` and `spread_pct`;
  `SolverOpenFOAM.SizeFactors` caches the per-size answers on the document.
* ⚠ **The uniform case is byte-for-byte UNCHANGED, and that is asserted, not
  assumed.** One size means one group named `cables`, exactly as before. The
  gate writes the same bundle through both the old `centres`/`d_cable` contract
  and the new per-cable list and compares **sha256 over all 14 files** — the
  measured ladder (Nu 3.9826 / 3.8621 / 3.1542) is this gate's only anchor, and
  a change that quietly re-meshed it would have invalidated every number in the
  docstring while every other check still passed.
* ⚠ **Smaller cables are refined HARDER, deliberately.** snappy's levels are
  relative to the background cell, so at one level a 10 mm cable gets half the
  faces of a 20 mm one and its boundary layer is resolved half as well — its Nu
  would carry a discretisation bias the large one does not.
  `refine_match_perimeter` adds `ceil(log2(d_max/d_i))` levels to the smaller
  groups. It is on by default; off is a fidelity choice, not a free saving.
  ⚠ It is not free in cells either: the 20/10/10 case meshes to **52 174 cells
  against the uniform trefoil's ~15 000**, so a mixed solve costs several times
  a uniform one.
* ⚠ **Per-size GRADIENTS, because cables of different sizes rarely carry the
  same loss.** A scalar gradient is equal flux DENSITY (the fat cable then
  dissipates proportionally more W/m) and the provenance says so;
  `joule_w_per_m` accepts one loss per cable so each size is driven by its own
  I²R. A per-cable list of the wrong length is refused rather than recycled.
* ⚠ **One fluid, one (nu, alpha)** — fixed from the LARGEST cable's nominal dT.
  Per-group properties would be a different fluid around each cable, which is
  not a physical case. Every group's `Ra_D` is then formed from those shared
  properties with its own D and its own solved dT, and the gate pins that as an
  exact identity (`Ra_i/Ra_j == dT_i D_i^3 / dT_j D_j^3`) — a shared D would
  read 8x out on a 2:1 size ratio.
* ⚠ **No single number is invented.** `MixedBundleFactor.factor` raises and
  names the sizes; `factor_for()` refuses a diameter that was never in the
  enclosure rather than nearest-matching (an interpolated factor looks exactly
  like a solved one). `worst` exists for a caller who must have one number and
  is the most pessimistic size on purpose — over-rating the size the
  correlation flatters least is the unsafe direction. `SolverOpenFOAM` stores
  `worst` in the scalar `BundleFactor` and says in the provenance that it is a
  floor.
* **Gated.** `openfoam_bundle` grows ~70 offline checks and a live MIXED rung;
  `thermal` grows the per-size factor arithmetic and its refusals in the FAST
  tier, so CI covers them; `smoke` pins the document round-trip (including
  that re-solving as uniform CLEARS the stale per-size map); and `gui_smoke`
  now **presses the convection button on a mixed bundle** — a gap that had let
  this button ship broken once already behind a lazy import.
  ⚠ The live rung is a MECHANISM check by design and says so: full fidelity
  costs ~50 min, so the gate runs **cells_x=60 / 3000 it in 542 s** and is
  PINNED against the recorded full-fidelity Nu at 3 % (measured deviation
  +0.34 % / +0.90 %; the band comes from the known error mechanism, since
  coarsening and under-iteration both read high). It is deliberately
  under-iterated — drift 4.9e-3 and 1.6e-2 — and the gate asserts it does NOT
  claim convergence it has not earned.
  ⚠ It is NOT compared against the uniform `bundle` rung: different mesh, and
  a study that moves two things at once measures neither. The +14.4 % ladder
  figure is printed with that caveat, not gated.
  **Mutations: 16/16 caught with 16 DISTINCT failure signatures** (fresh
  subprocess per mutation and a control after every restore — a leaking
  harness once scored itself 8/8 here on one mutation caught eight times, and
  the tell was that every mutation broke the identical checks), plus two
  targeted ones proving the smoke and gui_smoke additions can fail.
* **The assistant fires on the SHAPE of the design again** (`thermal_advice`
  rules 6 and 7): a mixed bundle is warned about before any CFD is run, and
  after a solve the spread between the sizes is reported — wide means one
  factor cannot describe the bundle, narrow says so too rather than staying
  silent. The free tier gets the same warning in plainer words, as always.
* **`emstudio/solvers/openfoam/wind.py` — wind loading, the MECHANICAL axis.**
  Every other OpenFOAM case here is thermal. This one asks what force the wind
  puts on a structure so it can be sized to survive: `simpleFoam` + the
  `forces` function object on an open O-grid, reusing geometry the document
  already holds and producing loads FreeCAD's FEM workbench can consume.
* **Anchored at Re 20–40, deliberately NOT at the familiar Cd ~1.2.** Above
  Re ~47 a cylinder sheds vortices and a STEADY solve produces a symmetric
  wake that under-reads drag — gating on Cd ~1.2 at Re 1e5 would gate on a
  number this method cannot produce. Measured, live: **Cd 2.0646 at Re 20 and
  1.5448 at Re 40**, with |Cl|/|Cd| ~2e-7 (zero lift by symmetry — exact,
  citation-free, and the sharpest check that force integration is oriented
  right), pressure + viscous == total, and the viscous SHARE of drag falling
  40.3 % → 34.9 % because skin friction matters more at low Re.
  The classical benchmark values (~2.05 / ~1.54) are printed as CONTEXT and
  **not gated on** — they are quoted from memory, not verified from a primary
  source, and hard-coding a remembered reference is the mistake the cavity
  gate exists to avoid.
* **The case refuses to be misread.** `validity_note()` fires above the
  shedding onset and `run_wind` surfaces it whether or not the caller asks.
  ⚠ Real antenna loading is Re 1e5–1e6, well above this: what is built is the
  pipeline, its anchor and the guard. Structural loads at real wind speeds
  need an unsteady solve (`pimpleFoam`) or a validated turbulence model.
* ⚠ **First result path in this package to use a FUNCTION OBJECT.** The
  thermal cases avoid them (`wallHeatFlux` aborts on Ubuntu's 1912 build);
  forces would otherwise mean reconstructing face areas and normals from
  polyMesh. Defensible because discovery's probe already REQUIRES a function
  object to pass — but it makes this case depend on that probe.
  ⚠ And measured: on v2512 `forces` reports to the **log** and writes no
  `postProcessing` files under this configuration, so `forces_from_log()`
  matches the Total/Pressure/Viscous block STRUCTURALLY and raises rather than
  returning zeros — a zero force is a physical claim, "could not read it" is not.
  ⚠ `simpleFoam`'s pressure is KINEMATIC, so without `rhoInf` the forces come
  back short by a factor of rho — plausible-looking and simply wrong. Gated.

### Fixed
* **RETRACTED: "`buoyantBoussinesqSimpleFoam` silently ignores `fvOptions`".**
  That finding was wrong and it was load-bearing — it was written up as the
  reason the Joule coupling was blocked and needed a fourth case writer. The
  probe wrote `system/fvOptions` with **no `FoamFile` header**; OpenFOAM warns
  on a headerless dictionary, treats it as empty ("No finite volume options
  present"), and said so in the log. The "decisive" garbage-type test proved
  only that an EMPTY dict contains no bad types, and the warning was missed by
  grepping for `FATAL`/`error` — which does not match a **FOAM Warning**.
  Measured with a header: the garbage type aborts, and a real source moves
  max T **300.4854 → 315.7984** (Boussinesq) and **316.4405 → 347.1201**
  (`buoyantSimpleFoam`). No fourth writer is needed for a volumetric source.

### Added
* **`emstudio/wire/bundle_convection.py` — the bundle factor now has a SOURCE.**
  The seam existed with nothing producing a factor. This solves the user's own
  arrangement and returns `factor = Nu_solved / Churchill-Chu(Ra_resulting)` —
  **0.8028** for the measured trefoil. It consumes `Bundle.pack()`, so the
  Cable Designer's own packing feeds the case rather than the user restating
  geometry. It **refuses** mixed diameters instead of averaging them (Nu_D is
  defined against one diameter), **refuses** to invent a factor when the solve
  fails, and flags a factor above 1 as needing forced flow to be physical.
  ⚠ The factor is measured at ONE operating point and the provenance records
  the Ra it was solved at — the flux BC makes Ra an output.
* **`SolverOpenFOAM` document object + Analysis-group commands.** Unlike every
  other solver object this one CACHES a result, because the factor is consumed
  inside `solve_steady`'s ~80-evaluation bisection — re-solving there would be
  thousands of CFD runs. So it stores the factor, its provenance, its
  convergence state, and the geometry it was solved for. `factor_stale()`
  returns **True when no geometry is recorded**: "cannot be shown to match"
  must never read as "matches".
* **`emstudio/ui/convection_dialog.py` — question-shaped, not a CFD panel.**
  FreeCAD already has general CFD front ends and a generic panel only helps
  someone who already decided to run CFD; the user who needs this never opens
  it and just reads an optimistic ampacity. So the dialog states what the
  ampacity uses today, quotes the measured magnitude BEFORE the user spends
  minutes, warns that a real solve is starting, and reports the factor with
  provenance plus the assistant's advice. `advice_for()` falls back to the same
  warnings in plainer words without Pro — a tier boundary must never become a
  correctness difference.
* **Wired into the Cable Designer's bundle page.** The moment a user builds a
  bundle there, the thermal answer elsewhere in that same dialog is optimistic;
  that is where they can be told. Geometry comes from `_bundle_model()`, the
  SAME packing the page already reports, so the factor is solved for the bundle
  on screen. ⚠ The shipped default mix is MIXED-diameter, so the button refuses
  on first use and names the options (uniform members, per-size solves, or the
  NEC table). Mixed bundles are the common case and need per-cable patches in
  snappy — real work, not a tweak, and not done.
* **`emstudio/solvers/openfoam/bundle.py` — the cable BUNDLE in an enclosure,
  and the first OpenFOAM result that changes a number the product prints.**
  A fourth case writer (snappyHexMesh, an STL written from parameters, a
  prescribed-flux boundary condition). Measured ladder, each rung changing ONE
  variable so confinement and bundling are separated rather than blended:

  | case | cables | box | Nu_D | Ra_D | vs Churchill-Chu |
  |---|---|---|---|---|---|
  | anchor | 1 | 0.40 m | 3.9830 | 5021 | +6.99 % |
  | solo | 1 | 0.20 m | 3.8621 | 5179 | +3.01 % |
  | bundle | 3 | 0.20 m | 3.1542 | 6341 | **−19.72 %** |

  The single-cable rungs land INSIDE the Churchill-Chu/Morgan envelope, which
  is what validates the pipeline — snappy mesh, flux BC and patch reader, none
  of which the structured rungs used. The bundle lands decisively BELOW it:
  **Churchill-Chu over-predicts a trefoil's film coefficient by ~25 %, in the
  unsafe direction** (over-predicted cooling → over-predicted ampacity).
  Confinement alone costs 3 %; the bundle a further 18 %.
* **A result path that needs no cell indexing and no function objects.**
  snappy destroys the predictable cell ordering rungs 1–2 relied on, so the
  boundary condition is inverted: prescribe the wall FLUX (what Joule heating
  physically gives a cable) and read the surface temperature OpenFOAM writes
  into the `boundaryField`. `Nu_D = D·(dT/dn)/(T_s − T_amb)` — conductivity
  cancels. ⚠ Ra becomes an OUTPUT, so correlation comparisons are made at the
  Ra the solve produced.
* **The ampacity seam: `bundle_factor` through `surface_h()` /
  `surface_loss_w_m()` / `solve_steady()`.** A dimensionless correction on
  Churchill-Chu rather than an absolute `h`, because `solve_steady` bisects and
  calls `surface_h` ~80 times per answer (an absolute h would discard the
  correlation's dT behaviour; a callback would mean 80 CFD runs), and because
  it is the same shape as the `NEC_ADJUSTMENT` table already here — measured
  for the actual geometry instead of read off conductor counts. Default 1.0 is
  bit-identical to previous behaviour. Measured effect: a 40 A cable moves
  **56.55 → 59.75 °C**. ⚠ Ra is not scaled (it describes the flow), and
  radiation is not scaled (it does not care how air moves), so the temperature
  shift is smaller than 25 % on `h` alone implies.
* **`emstudio/assistant/thermal_advice.py` (Pro) — the assistant as the
  guardrail.** Exposing CFD in a GUI only helps someone who already decided to
  run it; the user who needs the warning is the one who never opens that dialog
  and just reads an optimistic ampacity. So the rules fire on the SHAPE OF THE
  DESIGN, cost nothing, and work before any CFD exists: a bundle sized on the
  bare correlation, a factor with no provenance, a factor solved for a
  different arrangement, a factor from an unconverged solve, and — the one most
  likely to bite — **double-counting a solved factor against NEC 310.15(C)(1)**,
  since both derate the same physics. A lone cable in free air draws no advice
  at all; advice that fires when it should not is advice users learn to ignore.
* **`emstudio/solvers/openfoam/cylinder.py` — natural convection from a
  horizontal cylinder, the ampacity ANCHOR case.** `wire/thermal.py` takes its
  film coefficient from Churchill-Chu, which is right for an isolated cylinder
  and wrong for a bundle in an enclosure; the plan is to replace it with a
  solved `h`. This is the rung that makes that meaningful — if the CFD cannot
  reproduce the correlation for a lone cylinder, nothing it later says about a
  bundle is interpretable. Two modes: `annulus` (closed, and the mode that
  carries the exact conduction anchor) and `farfield` (open, comparable to the
  correlations). A THIRD case writer beside the cavity, deliberately not a
  generalisation of it.
* **No snappyHexMesh — the decision's cost note is corrected.** A cylinder in
  a concentric far field is an O-grid and `blockMesh` does arc edges: 3200
  cells, `checkMesh` "Mesh OK", max non-orthogonality 1.5e-6, skewness 0.095,
  about a second, volume within 0.1 % of the analytic annulus. snappy is
  deferred to the bundle, which genuinely needs it.
* **`run_chain` now records CONVERGENCE separately from exit code**, and
  `run_cylinder` reports `nu_drift` between snapshots. Both exist because
  `rc == 0` is not convergence — see Fixed.

### Testing
* **`tests/validation/openfoam_cylinder.py`** (SOLVER tier, requires
  OpenFOAM) — 60 offline checks plus the live physics. Anchors, weakest last:
  the exact annulus conduction limit **Nu_D = 2/ln(r_o/r_i)** (live: 2.888547
  vs 2.885390 exact, **+0.11 %**, and Ra-independent across four decades,
  which is what proves it is a conduction limit and not a coincidence); a
  closed-form prediction of what the ESTIMATOR must return on an exact
  logarithmic field, matched to ~1e-14, which is what proves the O-grid cell
  indexing; first-order convergence of that estimator onto a value it does not
  know; radius-weighted energy conservation between the two walls.
* **Gated on the ENVELOPE of both published correlations, not on one.**
  Churchill-Chu and Morgan disagree by 4–17 % over the cable regime (measured:
  17.4 % at Ra 1e2, 8.9 % at 1e4, 4.2 % at 1e6), and `thermal.py` already
  records that Churchill-Chu reads low. A solve cannot be validated to better
  than the literature disagrees with itself. Measured at RR 20: Ra 1e2 → 1.9197,
  1e3 → 3.0000, 1e4 → 4.8207, 1e5 → 7.9788 — inside the envelope at three of
  four and 0.43 % over Morgan at the fourth. Tightened by a distance-from-
  envelope-midpoint check (measured +4.05 / +4.78 / +5.10 / −2.18 %, gated at
  8 %), because the envelope alone is 4–17 % wide.
  ⚠ A "sits nearer Morgan at every Ra" check was written first and was **wrong**
  — true at Ra 1e2/1e3/1e4, false at 1e5 (2.59 % from Churchill-Chu vs 6.52 %
  from Morgan). The CFD's position inside the envelope MOVES with Ra, so there
  is no directional invariant to gate on. The gate caught the overclaim.
* **Mutations: 8/8 caught**, each breaking a different and relevant check —
  the conduction closed form, the grading/wall distance, the O-grid cell index
  (caught by the machine-precision estimator check written for exactly that),
  `pRefCell`, `inletOutlet`, the arc edges, the radius-weighted balance (live)
  and the convergence detector itself (live).
  ⚠ The FIRST harness reported 8/8 and was worthless — one mutation caught
  eight times, because monkeypatches leaked through `sys.modules` across gate
  reloads. Every mutation failing the IDENTICAL checks was the tell. See
  PROJECT_MEMORY: controls must run after EVERY mutation, and `from x import y`
  means patching `x.y` reaches nothing.
* **The domain is PINNED at RR 20**, with a measured sensitivity under 1 % —
  after a method error worth remembering. Growing the radius ratio at fixed
  `n_r` also coarsens the wall cell 4x, which read **+4.04 %** at RR 80 and
  attributed to the domain what was mostly resolution. With the wall spacing
  held constant (n_r 126 / 254): **+0.41 % at RR 40, +0.87 % at RR 80**.
  *A convergence study that moves two things at once measures neither.*

### Fixed
* **`run_cavity` now reports convergence, and the cavity gate had NEVER
  converged.** The flag existed in `run_chain` and was wired into
  `run_cylinder` — because under-iteration had already produced a 34 %-wrong
  Nusselt number there — but was never wired through the cavity path. Adding
  it showed the gate's shipped 1200 iterations converged **nothing**, at any
  Rayleigh number, while its docstring attributed the residual to
  discretisation error. Raised to **4000**, chosen from measurement: every Ra
  fires `residualControl` there and 8000 returns byte-identical Nu, so it has
  margin rather than sitting on an edge. The gate now asserts convergence per
  case.
  The answers barely moved (all under 0.5 %) and every band still held, so
  nothing shipped wrong — but the quoted v0.96.0 figures were unconverged and
  are corrected throughout: Ra 1e2 1.0022 → **1.00146**, 1e4 2.2459 →
  **2.25648**, 1e5 4.6053 → **4.60562**.
  ⚠ `docs/results/cavity_fields_v0.96.0.json` and the recorded cavity page
  still carry the unconverged numbers — a dated v0.96.0 record, left alone
  deliberately rather than silently rewritten.
* **`imbalance` is necessary for convergence, not sufficient — PROJECT_MEMORY
  claimed otherwise.** It called the hot/cold wall balance "a convergence check
  worth more than the residual print". A symmetric half-converged field
  balances perfectly well, and measurably did: **imbalance 9.7e-5 at Ra 1e4 on
  a run that had not converged**. Corrected, with the counterexample recorded.
* **Ra 1e3 is now exercised, and it is the best agreement of the set.** It was
  tabulated in `DE_VAHL_DAVIS` and never checked. On unconverged runs it looked
  like a 4.5 % disagreement that *widened* with mesh refinement — which was
  refinement without a matching iteration budget, not a mesh effect. Converged:
  **+0.14 %** at 40 cells, +0.08 % at 80.
* **Ra 1e6 stays ungated, but with a measurement instead of silence.** At the
  gate's 40x40 it converges and still reads **+6.31 %**; at 80 cells, +1.64 %.
  The mesh is the binding error there, so a real check needs ≥80 cells and its
  own budget. Widening the band to ~7 % would gate the coarseness, not the
  physics.
* **`rc == 0` is not convergence, and it cost a 34 %-wrong answer.** An
  800-iteration annulus run exited cleanly and returned Nu 34 % high; the
  energy-balance check caught it, nothing else would have. `run_chain` now
  records whether `residualControl` actually fired, and the gate contains a
  check that deliberately under-iterates and asserts the detector notices —
  a check that must FAIL to converge, so the detector cannot rot silently.
* **`residualControl` is the wrong test for the open domain.** Measured: Nu
  held at 4.821 ±0.01 % from iteration 2500 to 30000 while residuals sat near
  1e-3 and the control (1e-6/1e-7) never fired — the floor comes from the open
  boundary. Convergence is now judged on the quantity of interest via
  `nu_drift`, which also cut the gate's far-field cost from 40000 iterations
  to 6000.
* `radial_centres` renamed **`radial_layer_centres`**: it returns layer
  mid-heights, never centroid radii. The mesh is faceted, so the wall-normal
  distance is to the CHORD — the trapezoid centroid predicts 1.0023948e-2
  against a measured 1.002395e-2, while the layer mid-height is 1.0031658e-2.
  Reading it as a radius is what made a correct `first_cell_height` look broken.

## [0.96.0] — 2026-08-10 — EMStudio can finally SOLVE something with OpenFOAM

### Added
* **`emstudio/solvers/openfoam/` — the first OpenFOAM solve path.** Until now
  EMStudio could find OpenFOAM, install it and health-check it, but there was
  no `emstudio/solvers/openfoam` at all: the README's "conjugate heat /
  enclosure airflow" described the *installer*, not a capability. The first
  slice is the **differentially-heated square cavity** — buoyancy-driven flow
  in a closed box, which is the reduced form of the question an RF enclosure
  actually poses. `writer.py` emits the case, `runner.py` drives
  blockMesh → checkMesh → buoyantBoussinesqSimpleFoam through whichever
  install discovery resolved (native Windows / WSL2 / POSIX), `parser.py`
  reads the field back and returns a wall-averaged Nusselt number.
* **Physical properties are DERIVED from (Ra, Pr), not typed.** Ra and Pr fix
  the flow; `nu` and `alpha` are solved for exactly, and `ra_written`
  recomputes Ra from the numbers actually emitted so the round trip is
  assertable. Hand-tuning is how a case ends up quietly at Ra 9.4e4 while the
  report says 1e5.
* **The result path uses no function objects.** A `wallHeatFlux` function
  object would be the obvious route and is the one that aborts on Ubuntu's
  1912 build with `error in IOstream "sha1"` — the failure the capability
  probe exists to catch. Reading the written `T` field needs none of that
  machinery, so the result cannot inherit the fault.

### Testing
New `openfoam_cavity` gate (SOLVER tier, requirement declared in
`SOLVER_REQS` so a box without OpenFOAM **skips honestly** instead of
self-passing). 36 checks: the Ra round trip, rejection of Ra/Pr ≤ 0, a
truncated field caught by its own count, an unsolved `uniform` field treated
as an error rather than a reading, and the ESI-flavour dictionaries.

Its anchors are deliberately **not** literature values. The obvious reference
is de Vahl Davis (1983), and those numbers could not be verified from a
primary or open source while this was written — only that the benchmark
exists. This repo already carries the scar of the alternative: `foam_run.py`
once hard-coded "v2212+ restores function objects" as a release boundary, and
the note beside it now reads *"the number was plausible and invented."* So the
gate anchors on things needing no citation — **the conduction limit is exact**
(Nu is normalised by the pure-conduction solution, so Ra → 0 gives 1 by
construction), **energy conservation** (hot-wall and cold-wall Nusselt numbers
are the same number measured at opposite ends), and **monotonicity in Ra**.
⚠ OWED: add the published Nu comparison once someone has the paper.

Live on a native Windows v2512 install: Ra 100 → Nu 1.0022 (conduction limit
recovered), Ra 1e4 → 2.2459, Ra 1e5 → 4.6053, wall-to-wall imbalance below
2e-4 throughout.

## [0.95.1] — 2026-08-10 — the MS-MPI backup is finally read back

### Fixed
* **`pstream_repair()` wrote a backup that nothing ever restored**, so
  installing MS-MPI after EMStudio installed OpenFOAM left the machine
  silently serial while the UI said parallel had been restored. Found on a
  work machine while verifying the native tier: `emstudio-backup-msmpi`
  appeared in exactly two places in the whole tree — the line that creates it
  and a gate asserting it exists. Three faults compounded:
  the function had no reverse swap at all (with MS-MPI present it returned
  `msmpi-present` and did nothing); its only production caller was
  `run_windows_native_install`, so **Re-detect never reached it**; and both
  the user-facing note and the docstring promised the opposite. The only
  route back to parallel was a 200 MB reinstall.

  `pstream_repair()` now restores the parallel build when MS-MPI is present
  and the serial dummy is active (`restored-msmpi`), and `find_openfoam()`
  calls it for native installs *before* probing — the same ordering rule the
  installer follows — so Re-detect is now the documented, working route.
  `OpenFoamInfo.pstream` carries the outcome.

### Testing
The old gate could not see this: it overwrote the active DLL with the msmpi
bytes and *then* asserted nothing changed, setting up the already-correct
state. It now tests MS-MPI-present-with-the-dummy-active — what a machine
actually looks like after the user installs MS-MPI. **4/4 mutations caught**
(restore deleted, restore copies the dummy, restore silent, restore not
idempotent). Verified live on a company-controlled Windows box: dummy →
parallel build via `clear_cache()` + `find_openfoam()`, then a real
`mpiexec -n 2 simpleFoam -parallel` run — `nProcs : 2`, 20 timesteps, exit 0.

Also verified there, closing the native tier's open question: AppLocker
allows the unsigned ESI installer, `%LOCALAPPDATA%` execution is permitted,
and the download needs no TLS workaround on that network. Note for any future
parallel driving: `mpiexec` is **not** on the shipped MSYS2 shell's PATH and
`MSMPI_BIN`/`MSMPI_ROOT` are empty there, so it must be resolved absolutely.
EMStudio drives OpenFOAM serially today, so nothing in the product depends on
this yet.

## [0.95.0] — 2026-08-08 — the native Windows tier: the installer that existed all along

### Added
* **OpenFOAM on Windows now installs natively — no elevation at all.** ESI
  publishes a cross-compiled Windows build after all; we had concluded it did
  not exist because their wiki advertises an **unversioned** filename that has
  404'd for years (reported upstream four times before ours,
  openfoam/core/openfoam#3593). The real artifacts are versioned:
  `/source/v2512/OpenFOAM-v2512-windows-mingw.exe`. Measured end-to-end on a
  Windows box: `/S /D=` installs silently, per-user, exit 0, no UAC (the
  manifest is `asInvoker`), it ships all five required tools **and its own
  MSYS2 bash**, and the capability probe passes (blockMesh 0, function
  objects 0). It is now the **preferred** Windows route; WSL2 remains the
  fallback for what it cannot do — parallel runs and runtime-compiled code
  (EMStudio's own cases use neither).
* **`pstream_repair()` — the fix for a trap that makes every solver die
  silently.** ESI's installer ships `libPstream.dll` in MPI and dummy
  flavours and is meant to choose between them by whether it can also
  install MS-MPI (which needs admin). A **silent** install skips that choice
  and leaves the MPI build active with no `msmpi.dll` on the machine, so
  every solver exits `0xC0000135` (STATUS_DLL_NOT_FOUND) with no message —
  and `ldd` calls the closure fully resolved, because it never inspects
  libPstream's own imports. EMStudio now detects this and swaps in the
  serial build, keeping the MPI one as a backup. *(That backup was never
  read back — "installing MS-MPI later restores parallel" was not true
  until 0.95.1; see below.)* Proven by negative control, then gated (13 checks,
  4 mutations caught).

## [0.94.0] — 2026-08-07 — the Currents tab scrubs too, and no more console flashes

### Added
* **The Current Distribution scrubs with everything else.** AJ's follow-up to
  the v0.93.1 fix: four tabs moved with the frequency slider and one silently
  stayed put — quietly showing a *different* frequency than the scrubbed
  plots. The per-frequency currents were already in the same one-run output
  as the per-frequency patterns; `parse_currents_all()` now returns them all
  (each block scaled by its own wavelength, sorted by frequency), the runner
  carries `result.currents_all`, and the Currents tab registers as a third
  scrub view — combo + slider, synced through the shared selection. Watching
  the helix's distribution morph from a uniform loop current at 10 MHz to
  three counter-phased lobes through resonance is the physics lesson the
  static tab was hiding.
* **The 3-D wire-currents overlay live-follows the scrub** exactly like the
  balloon (same VTU-rewrite mechanism, same trailing-edge coalescing), and
  the floating viewport scrubber carries BOTH after the dialog closes.

### Fixed
* **No more black console windows flashing over the viewport.** FreeCAD.exe
  is a GUI-subsystem process, so every console-subsystem child it spawned —
  nec2++, ElmerSolver, gmsh, `wsl`, every version probe — opened its own
  console window. One NEC2 solve flashed three. All **17 spawn sites** now
  pass `creationflags=procutil.CREATE_NO_WINDOW` (a constant that is 0 off
  Windows, so nothing branches); a smoke check statically sweeps every
  `subprocess.*` call in the package so a future spawn cannot regress it.

### Testing
Gate: parse_currents_all checks including a **descending-block fixture**
(a sort-dropping mutation survived the ascending one — a check that cannot
fail is not a check) and live: 11 entries, same wire to 0.2 mm, peak |I|
sweeping 3.7 → 13.7 → 3.5 mA/V through resonance. **5/5 parser mutations
caught**; the no-console smoke check mutation-verified; gui_smoke asserts
three synced scrub views and the currents/farfield selection coupling.

## [0.93.1] — 2026-08-07 — the Wire currents overlay is coil-sized again

### Fixed
* **"Wire currents" drew a miniature of the antenna on multi-frequency
  pattern runs** — found from a user screenshot: a 300 mm helix with a 44 mm
  currents overlay. NEC-2's CURRENTS AND LOCATION table lists coordinates
  **in wavelengths**; `parse_currents` read the FIRST table in the file (the
  band-START frequency) and scaled it with the CALLER'S wavelength (the best
  match). On the single-frequency decks it was written for those coincide; on
  the multi-frequency deck the v0.92 pre-run dialog made the default, they do
  not — a 10–100 MHz sweep drew the coil at λ(67.6 MHz)/λ(10 MHz) = **1/6.8
  scale**, and — the worse half — the |I| values shown were the **10 MHz
  distribution under a best-match label**. `parse_currents` now collects every
  currents table with the frequency header that precedes it (the same
  discriminator the pattern splitter uses), picks the block **nearest the
  requested frequency**, and scales with **that block's own wavelength**; the
  returned `freq` is the block's actual frequency, so the tab title, the
  viewport label and the data finally agree. Single-frequency files have one
  block — behaviour identical, frozen gates untouched.
* **gui_smoke's Solver Setup check was platform-blind**: it asserted "no
  Install… button" on the real platform path, which is only the correct claim
  OFF Windows. On a real Windows box with a missing installable backend (this
  one: OpenFOAM absent, WSL2 blocked) the dialog *correctly* offers Install…
  and the check called that a failure. Green on Linux, macOS and a
  fully-provisioned VM never covered it. Now conditional on `os.name`; the
  Windows behaviours stay pinned by the simulated-Windows branch.

### Testing
`pattern_sweep.py` +9 checks (a two-block currents fixture in each block's own
wavelengths — same trap-pinning shape as the pattern `_TWO_BLOCK` — plus live
checks that the multi-run currents match the single-run geometry to 0.1 mm and
carry the best-match block's frequency); **4/4 mutations caught** (first-block
regression, caller's-lambda regression, wrong label, unterminated table).
Verified against real output both ways: the v0.90 single-frequency file parses
byte-identically, and yesterday's 91-block file returns the full-size helix at
every requested frequency.

## [0.93.0] — 2026-08-06 — scrub the band: sliders, frequency cursors, and a scrubber on the viewport

### Added
* **A scrub slider on both pattern tabs.** Drag through the solved
  frequencies and the 2-D cut, the 3-D matplotlib balloon and the FreeCAD
  viewport balloon all change in real time. Balloon rewrites are coalesced
  (~16 fps, trailing edge guaranteed) so dragging stays smooth.
* **Frequency cursors on the sweep plots.** S-Parameters, VSWR and
  Impedance each carry a vertical cursor with intersection markers and a
  live readout (S11 dB / VSWR:1 / R + X Ω), interpolated at the exact
  selected frequency — the whole dialog moves as one as you slide.
* **A floating scrubber on the 3-D viewport.** "Show in 3D View" now spawns
  a small slider window over the view itself. While the results dialog is
  open it drives everything (tabs, cursors, balloon); after the dialog
  closes it keeps scrubbing the balloon on its own, and it closes itself if
  the balloon is deleted. One at a time — a new Show in 3D View replaces it.
### Changed
* **Sweep-results dialogs are now NON-MODAL and really close.** The
  three-lens adversarial review of this feature found the modal `exec()`
  callers broke it structurally: the floating scrubber was input-blocked
  while the dialog was open, and closing a parented dialog only HID it —
  post-close scrubs drove the hidden dialog, lazily building up to two
  matplotlib figures per visited frequency in a window the user believed
  gone, and the scrubber's dead-dialog/solo path was unreachable.
  `show_sweep_results()` (non-modal + WA_DeleteOnClose) fixes all of it,
  and you can now rotate the 3-D view while the plots are up.
* **Scrub costs are trailing-edge only.** Dragging across 201 frequencies
  used to build (and cache forever) a polar + 3-D figure pair for every
  index the thumb crossed — multi-second freezes. Figure builds now ride
  the same 60 ms coalescing as the balloon; only dwelled-on indices build.
* **The frequency cursor refuses to lie out of band.** A pattern band may
  exceed the S11 sweep; `np.interp` would clamp and print the band-edge
  value under the wrong frequency on three plots at once. Outside the sweep
  (or on a one-point sweep) the readout now says so instead.

  Verified: gui_smoke drives sliders, combos, cursors, balloon and scrubber
  end-to-end — including the real non-modal close path (the review showed
  the old test exercised a wiring production never creates) — green 3×
  consecutively on 0.21.2 (a fixed-budget event spin was ~50% flaky there;
  waits are now condition-based with deferred-delete pumping) and on 1.1.1;
  8 mutations caught; 9 review findings confirmed, all fixed.

## [0.92.0] — 2026-08-06 — OpenFOAM on three OSes, and the pattern choice that rides the Run click

### Fixed
* **"I click OK and nothing happens" in Pattern Frequencies.** On a solver
  object predating v0.91.0's properties (possible in mixed-install sessions,
  e.g. an Add-on-Manager copy updating underneath an open document), storing
  the choice raised `AttributeError` *after* the dialog closed and *before*
  any confirmation — invisible outside the Report view. Both entrances now
  re-run the proxy's idempotent property migration on the live object first,
  and any failure past OK is SHOWN, never swallowed. Reproduced against a
  stripped solver before fixing; gui_smoke pins the heal and both call
  sites (2 mutations caught).

### Added
* **OpenFOAM joins Solver Setup — discovery that answers the right questions,
  and a guided install on all three platforms.** OpenFOAM is a suite behind a
  sourced environment, two forks share its name, and one widely-installed
  distro build is broken at runtime — so `emstudio/setup/openfoam.py` reports
  WHERE an install is (its `etc/bashrc`), WHICH fork/version it is (ESI
  required; a Foundation install is reported, never offered), whether the
  five required tools are present, and whether its **function objects
  actually work** — a ~1 s runtime probe (1-cell blockMesh + one function
  object), not a version floor. Ubuntu's own `openfoam` 1912 package fails
  that probe with `error in IOstream "sha1"` (a packaging defect, measured);
  Solver Setup now says exactly that instead of a bare MISSING.
  Guided routes, each verified against the live source on 2026-08-06:
  Linux = OpenCFD's repo script + `openfoam2512-default` (the newest FINAL
  release in their repo; v2606 is still rc2 there); macOS = the community
  OpenFOAM.app via `brew install gerlero/openfoam/openfoam` (ESI fork only,
  Apple-silicon, verified usable end-to-end on the M1 host); Windows = an
  Install button that creates **EMStudio's own WSL2 distro**
  (`EMStudio-OpenFOAM`, SHA256-pinned Ubuntu rootfs, no Microsoft Store) and
  installs the ESI packages inside it — per-user except the one honest
  Administrator step (enabling WSL2), which the button explains instead of
  failing. Gate: `openfoam_setup` (FAST), 8 engine + 3 GUI mutations caught.
* **The Pattern Frequencies choice now rides the Run Solver click.** Pressing
  Run on a NEC2 solver with a real sweep pops the dialog pre-filled — on a
  fresh solver the recommendation arrives LIVE (band, step, count) and OK
  reads **Run Solver** — so the scrollable per-frequency patterns are one
  keypress away instead of parked in a menu nobody finds. A checkbox mutes
  the pop-up; Analysis ▸ Pattern Frequencies… re-enables it.
* **The 3-D pattern balloon follows the frequency picker live.** Once "Show
  in 3D View" has placed a balloon, scrolling the picker rewrites and
  re-reads it in place — same object, new pattern and label — instead of
  needing another button press per frequency.

### Changed
* **Elmer's Windows Install button now downloads the release-pinned
  `rel26.1` zip** instead of the rolling "current build" name. CSC abandoned
  the funet nightly on 2026-08-05 (their `NIGTLY_BUILD_IS_BROKEN.txt`, citing
  our #858: the nightlies had again shipped without the MinGW runtime DLLs);
  the pinned zip was downloaded and inspected before switching — 296 DLLs in
  `bin/`, every runtime DLL present. The MSYS2 completion fallback stays.

## [0.91.0] — 2026-08-06 — the picker you can find, and a plot that draws its data

Everything here came from one user session on a real model — a 300 mm solid
helix swept 10–100 MHz. Two of the four defects were **invisible failures**:
correct data that the UI declined to show.

### Fixed
* **The VSWR tab drew nothing when nothing matched.** `_plot_vswr` clamped the
  axes to `ylim(1, 10)` unconditionally. The helix's minimum VSWR is **411**, so
  all 51 points sat ~40× above the ceiling and the tab rendered an empty grid on
  a run whose data was present and correct throughout. It now keeps the familiar
  linear 1–10 view (with the 2:1 acceptance line) when the curve fits, and
  switches to a **log axis with the minimum annotated** when it does not. A
  one-point sweep now gets a marker — with a bare line style it drew nothing at
  all, for want of a second vertex.
* **"Show in 3D View" ignored the frequency picker.** It read
  `result.farfield`, which is pinned to the best match, so scrolling to another
  frequency and pressing the button added a balloon for a *different* frequency
  — carrying the right frequency in its own label, so nothing looked wrong. Both
  pattern tabs and the 3-D export now share **one** selection. The wire-currents
  overlay is labelled with its own frequency, since currents are still solved
  only at resonance.
* **Polyline wires were segmented past NEC-2's thin-wire limit.** `Antenna from
  Selection` builds its wire with `Part.makePolygon`, so a curve arrives as N
  *straight* edges and every one of them took the 3-segment floor meant for a
  lone straight radiator — the `min_seg = 1` branch written to protect the
  segment-length-to-radius ratio only ever fired for genuinely curved edges.
  Measured on the helix: 240 segments of 25 mm on a 9.49 mm radius, **d/a =
  2.63** against Burke & Poggio's ≳ 8. A polyline link is now treated as the
  chord it is, and segment counts are capped at `THIN_WIRE_MIN_SEG_RADII`. The
  same model is now 80 segments at **d/a = 7.90**.
* **A single-pattern result now says why there is no picker**, and names the
  command that turns it on.

### Added
* **Pattern Frequencies… (Analysis group)** — the dialog this needed from the
  start. `PatternFrequencies` shipped in 0.90.0 as a solver property with no UI,
  and a user who wanted a swept pattern could not find it. The dialog offers the
  analysis sweep as the band, lets both ends be edited, **recommends a step**,
  and lets that be edited too.
* **`SolverNEC2.PatternFreqStart` / `PatternFreqStop`** — the pattern band. Both
  default to 0 = *follow the analysis sweep*, so every pre-0.91 document is
  unchanged. Inverted or half-entered pairs fall back to the sweep rather than
  erroring; two numbers in a property editor are half-finished most of the time
  they are read.
* **`emstudio/solvers/nec2/pattern_band.py`** — Qt-free and FreeCAD-free, shared
  by the runner, the dialog and the gate.
* **`writer.thin_wire_report()`** and a thin-wire warning under the results
  plots. NEC-2 returns a number whether or not its kernel applies, and says
  nothing either way; the run now tells you which side of the line it is on.

### Measured
The recommender prefers a step that is an **integer multiple of the sweep step**
so every pattern frequency coincides with a point the S11 curve was actually
sampled at — otherwise the picker shows a pattern at 63.4 MHz while the nearest
S11 datum is 62.2, a mismatch nothing on screen reveals. On 10–100 MHz / 51
points that gives **11 patterns, 9 MHz apart, landing exactly on 100 MHz**.

The helix's ~0.12 Ω feed resistance was checked for numerical origin and is
**converged physics, not an artifact**: across d/a = 7.9 / 2.6 / 1.6 / 0.9 it
moved 0.1246 → 0.1239 Ω, and the extended thin-wire kernel (`EK`) shifted it by
0.1 %. The current distribution shows two phase reversals along a 1.35 λ wire —
three counter-phased lobes on a 0.045 λ-tall helix, which is why the radiation
resistance collapses.

### Testing
`tests/validation/pattern_sweep.py` grew from 21 to 54 checks, including a live
72-chord polyline deck that asserts the thin-wire guideline is met and that the
`EX` card still names a segment that exists — lowering a fed wire's count can
otherwise point the source past the end of it, and nec2++ then writes an output
file with zero frequency blocks and exits 0. **11/11 FAST-tier and 5/5 GUI-tier
mutations caught**; gui_smoke gained three checks (picker/3-D coupling, the VSWR
autoscale, and the new dialog's round-trip). One GUI mutation survived the first
round, and the reason was a real bug, not a weak check: `recommend()` derived
its grid from the band it was handed, so narrowing the pattern band silently
broke the lands-on-sweep-points guarantee. It now takes the sweep step as an
explicit argument.

## [0.90.0] — 2026-08-06 — a pattern at every frequency you swept

A solve produced exactly ONE radiation pattern, at the best-match frequency,
so there was nothing to scroll through. The cost of changing that was
mis-estimated at first as "one extra deck run per frequency" — wrong, and the
measurement is what made this worth building.

### Added
* **`SolverNEC2.PatternFrequencies`** — how many patterns to compute across the
  sweep. **0 (default) = one at the best match**, exactly as before, so every
  existing document is unchanged. Set 11 and the results dialog grows a
  **frequency picker** on both the Pattern and Pattern 3D tabs.
* **`result.farfields`** — the per-frequency set. `result.farfield` still holds
  the single best-match pattern, so the 2-D cuts, the 3-D balloon, the PDF
  report and gui_smoke are all untouched.
* `parse_radiation_patterns_all()` — splits a multi-frequency output on the
  frequency marker.

### Measured
NEC2 runs the `RP` card at **every step of the `FR` card**, so N patterns cost
**one run, not N**: 201 points produced 201 pattern blocks in **7.18 s**. On the
shipped dipole, `PatternFrequencies = 11` took 1.01 s against 0.52 s for the
default and gave 11 patterns from 200–400 MHz with peak gain rising
1.92 → 2.50 dBi — a fixed-length dipole growing more directive with frequency,
which is physics rather than an artifact.

The real cost is **output**: ~0.33 MB per frequency, 65.4 MB at 201 points.
That is why this is a count the user chooses rather than "always all of them".

### The trap this had to avoid
`parse_radiation_patterns()` pours every sample it finds into ONE theta/phi
grid. Run it on a multi-frequency file and each frequency silently overwrites
the last, returning a perfectly plausible pattern that belongs to no frequency
at all — no error, no warning. The gate pins that difference explicitly.

### Testing
`tests/validation/pattern_sweep.py` — 21 checks, **7/7 mutations caught**, plus
a gui_smoke check that builds the picker under a real Qt and asserts it opens
on the best-match frequency. One mutation exposed a substring check in the gate
that a commented-out constructor still satisfied.

## [0.89.0] — 2026-08-06 — the progress bar tells you where you are

The determinate bar with ETA has existed since v0.88.0. It was wired to exactly
ONE caller and **none of the four solver runners**, so every real solve still
showed the indeterminate bar that says nothing except "not hung". Nothing
failed; the feature was simply never connected, and no test could tell.

### Added
* **Every solver now reports real progress**, and the dialog states all four
  things: **percent done, percent to go, elapsed time, and an ETA** —
  `42% done · 58% to go · elapsed 30 s · about 40 s left`. The ETA is withheld
  until there is evidence for it (3 s and 5 % done) because an extrapolation
  from 1 % swings wildly and teaches users to ignore the field; elapsed is a
  measured fact and is always shown.
* `emstudio/solvers/progress.py` — one shared reporter. Everything is callable
  and forwards lines unchanged, so it drops into any `line_callback` slot
  invisibly, and every path is best-effort: a callback without `.progress`, an
  unrecognised dialect, or a missing denominator leaves the bar exactly as it
  was. **Progress reporting can never fail a solve.**

### How each backend is driven, and why they differ
* **NEC2 — polled from its OUTPUT FILE.** Measured: nec2++ writes **0 bytes to
  stdout and stderr**; everything goes to the `-o` file, so a line callback can
  never see progress. That file IS written incrementally (marker counts climbed
  9, 19, 30, 41 … during a 4.9 s run), so it is polled instead. NEC2 needs it —
  cost is ~cubic in segment count: a dipole takes 0.25 s, 6 wires × 151
  segments took **104.75 s**. A real Yagi reported 18.8 → 39.4 → 59.1 → 78.4 →
  90 (pattern) → 100 %.
* **Elmer sweep — counts the cases WE orchestrate**, under a lock, because the
  thread pool completes them out of order. No parsing, so no upstream wording
  can break it. Measured on 4 concurrent cases: 5 → 28.75 → 52.5 → 76.25 →
  100 %, with all 2 461 log lines still forwarded.
* **Elmer 3-D — phase weights, MEASURED not guessed.** On the analytic ring:
  gmsh 7.1 s (13 %), ElmerGrid 1.2 s (2 %), ElmerSolver 46.7 s (**85 %**). A
  first cut gave meshing 43 % of the bar for 13 % of the time, which raced to
  45 % then crawled — a worse ETA than none.
* **openEMS — its own timestep counter**, with the total LEARNED from a line
  our generated deck already prints (`NrTS=`), so the runner never duplicates
  the writer's `max(1000, int(solver.MaxTimesteps))`. Not verifiable on the box
  this was written on; if the wording does not match, nothing is reported and
  behaviour is exactly as today.
* **Palace — phase boundaries only.** Not installed here, so any regex against
  its output would be a guess.

### Fixed
* **A gate's verdict could depend on which SHELL launched the battery.** Gates
  print arrows and `±`; a child inheriting a cp1252 console dies with
  `'charmap' codec can't encode character '→'`, which reads exactly like a
  physics failure. Measured: `element_designer` PASSED from PowerShell and
  FAILED from Git Bash **at the same commit**. `run_battery` now forces UTF-8
  on the child, and smoke pins it.
* The file watcher lost the final marker at EOF (a 201-point sweep stopped
  reporting at 200) — the carry-over held back to survive a split read was
  never flushed. Caught by the gate asserting the fraction reaches exactly 1.0.

### Testing
`tests/validation/solver_progress.py` — 30 checks, **7/7 mutations caught**.
Two mutations exposed real weaknesses in the gate itself: a wiring check that
grepped for `progress.report` anywhere still passed with the in-loop call
deleted, and a NEC2 marker mutated to count the `--------- FREQUENCY --------`
banner survived because doubling the count merely clamps the bar at 1.0 early —
still monotonic, still "reaches 100 %". The marker is now a named constant the
gate tests behaviourally rather than a copy that could drift.

## [0.88.1] — 2026-08-05 — the real cause: a PartDesign Origin is 2e100 mm across

v0.88.0 blamed a feedback loop between successive overlays. **That was wrong.**
The user's own object list showed it:

    MODEL X-axis     2.0e100 x 0.0 x 0.0
    MODEL XY-plane   2.0e100 x 2.0e100 x 0.0

A **PartDesign Body brings an Origin** whose X/Y/Z axes and XY/XZ/YZ planes are
INFINITE shapes; FreeCAD reports bounding boxes of ~2e100 mm and they pass
`isValid()`. `geometry_extent_mm` measured them as geometry, so the balloon was
written with coordinates of 1.99e+100 — outside the Float32 the VTU uses, read
back as infinity, overlay in the tree drawing nothing.

**Every earlier reproduction used a plain `Part::Feature`, which has no
Origin** — which is precisely why none of them reproduced it, and why three
diagnoses in a row were wrong.

### Fixed
- Datum/construction shapes are rejected **per object** (any bbox dimension
  over 1 km is not a model). v0.88.0 rejected the whole *measurement* when it
  looked absurd, which fell back to the fixed 100 mm default and drew a
  **200 mm balloon around a 325 mm coil** — undersized, and still wrong.
  With the real object list the extent is now 325 mm and the balloon 650 mm.
- **The balloon centres on the antenna that produced the result**, via the
  analysis' own material/port references, instead of the bounding box of every
  object in the document. A second analysis or a leftover body previously moved
  the pattern off its own radiator. The result meta carries the analysis
  *label*, not the object, so it is resolved through the document — reading it
  directly would have silently fallen back to whole-document behaviour and
  looked like it worked.

### Note on what the balloon means
Gain is dimensionless: a far-field pattern has **no size in mm**, and every EM
tool draws it at an arbitrary scale. The SHAPE is the true normalized pattern
(radius linear in dB above a −30 dB floor, peak at full radius) and the
**colour scalar is real `Gain_dBi`**. The overall diameter is a drawing
convention — now one that clears the geometry instead of hiding inside it.


## [0.88.0] — 2026-08-05 — the 3-D pattern sized itself from its own last overlay

*"When I add the 3D pattern to the model it is not shown, even if I change what
to show."* It worked at the office and not at home, which made it look like a
FreeCAD or driver problem. It was neither.

### Fixed
- **The pattern balloon compounded on every click until it left Float32.**
  `geometry_extent_mm` walked EVERY object in the document — including the
  pattern balloons it had itself created — and a balloon is deliberately
  *bigger* than the geometry. So each "Show in 3D View" sized the new balloon
  from the previous one. The user's own `pattern3d.vtu` on disk had every
  coordinate at **1.99e+100 mm**: VTK reads that as infinity, so the overlay
  loaded with **no field (`choices ['None']`) and the FLT_MAX sentinel bounding
  box** — present in the tree, drawing nothing. **It works the FIRST time and
  degrades on every click after**, which is exactly what made it look
  intermittent and version-dependent. Result overlays are now excluded from the
  measurement, and both `geometry_extent_mm` and `auto_radius_mm` refuse a
  non-finite or absurd extent rather than writing coordinates that read back as
  infinity. Verified by clicking five times: radius identical each time.
- **A degenerate far field silently produced an empty overlay.** A single theta
  row yields points and ZERO cells, which loads without error and draws
  nothing. `write_pattern_vtu` now refuses a grid below 2×2 and the results
  dialog explains it instead of leaving a dead object; the gate only ever
  checked `phi`, never `theta`.
- **A single NaN gain wrote NaN COORDINATES into the file** — the same silent
  nothing. Non-finite samples now drop to the floor.
- The balloon is sized to **enclose** the model (radius = one full extent, was
  half) and drawn at 55% transparency, so it no longer shares the model's own
  volume.

### Added
- **Show Results** — reopen the last solve's results without re-solving. The
  dialog was previously reachable only from the run that produced it, so
  closing it meant paying for the whole solve again to reach the plots,
  Touchstone export, PDF report or Show in 3D View.

### Method note
Three wrong diagnoses preceded the right one (balloon size, FreeCAD version,
degenerate grid), each argued from code and object properties. The answer came
from the user's own console output and then from **reading the actual bytes of
the file on disk**. Object properties describe intent; the artefact is evidence.


## [0.87.0] — 2026-08-05 — "ERROR, ERROR, ERROR" is not an answer

A user drew a **solid helix coil**, attached a material, a lumped port on a
face and a NEC2 solver, pressed Run Solver, and got:

    port 'EMPort' must reference a wire edge for the NEC2 backend

Every step they took was reasonable. NEC2 simply cannot solve a body — it is a
thin-wire method: centre line plus radius. The workbench **already knew how to
derive exactly that from a solid**, so refusing was a choice, not a limitation.
Nothing on screen mentioned "Antenna from Selection", so from the outside the
tool just looked broken. Their words: *"If I was a new user I would quit and
de-install this crap."* Fair.

### Fixed
- **Run Solver now offers to fix it instead of refusing.** Before a NEC2 run
  it builds the wire model (cheap — the run does it first anyway). If that
  fails *and* the analysis references a solid, it explains the problem in
  plain language and offers **"Build the wire model and run (recommended)"**
  as the default button. Accepting derives the centreline and radius from the
  body, re-points the material and the feed at the derived wire, **keeps the
  user's solver, sweep and port impedance**, reports every change, and runs.
  Nothing they set up is discarded.
- **The error message itself now prescribes a cure.** It names the offending
  object, says *why* a solid cannot be used, and gives the concrete next
  action. It also detects the solid through a **face** reference by checking
  the parent shape — a port on `Face1` resolves to a Face, which has no
  `.Solids`, so testing only the resolved sub-shape missed the exact case the
  message exists for.
- The wrong-solver assist runs on this path too: if the repaired conductor is
  electrically thick, the openEMS recommendation appears here as well.

### Fixed (continued)
- **"Show in 3D View" drew the pattern balloon INSIDE the antenna.**
  `auto_radius_mm` used `fraction=0.5`, so the balloon's RADIUS was half the
  model's largest dimension — its **diameter exactly equalled the model's own
  size**. Drawn centred on the geometry, it therefore shared the same volume,
  and on a solid helix the coil wraps around it and hides it. Reported as
  *"when I add the 3D pattern to the model it is not shown, even if I change
  what to show"* — the object was there, visible, correctly coloured by
  `Gain_dBi`, and buried. The docstring had even recorded that the older fixed
  100 mm balloon "disappears inside its own antenna"; the fix only got halfway.
  The radius is now one full extent, so the balloon sits outside the geometry's
  bounding sphere, and the results dialog draws it at 55% transparency so it
  does not hide the model it describes. Gated at four model sizes.

### Gated
`antenna_from_selection` gains 12 checks reproducing that exact document —
solid helix, material, port on `Face1`, NEC2 — asserting the message is
actionable (names the object, says why, prescribes an action, is not a
one-liner) and that the repair produces a runnable model with a centre feed
(62 wires, feed index 31 of 62) whose radius came from the solid (6 mm), with
the user's own solver kept.


## [0.86.0] — 2026-08-05 — the workbench now tells you when you picked the wrong solver, and offers to fix it

### Added
- **Wrong-solver assist.** "Antenna from Selection" now checks whether the
  conductor is electrically thin enough for NEC2 **at the frequency it will
  actually be swept at**, and when it is not, says so in plain language and
  offers the fix as the **default button**: *Use openEMS (recommended)* /
  *Keep NEC2 anyway* / *Cancel*. Accepting builds the full-wave analysis on
  the **solid**, not on the derived centreline — modelling a filament in a
  full-wave solver would discard the very thickness that made NEC2 invalid.
  Mutation-tested 4/4, including a "cries wolf on every conductor" mutation:
  an assist that always fires is one users learn to click past.
- **Progress bars that carry information.** The dialogs were
  `QProgressDialog(…, 0, 0, …)` — indeterminate, so they said only "not hung".
  The worker's log callback is now a reporter that is *still callable* (all 24
  existing call sites unchanged) with a `.progress(done, total, note)` method.
  The centreline march reports against a real denominator — `volume /
  section_area` **is** the centreline length of a swept conductor, known
  before the march begins — so you get a true percentage plus a coarse ETA.
  The estimate is withheld until it would be meaningful rather than printing a
  jittering guess.

### Fixed
- **The thin-wire guard was dead.** It was evaluated inside
  `wire_extract.extract()` against `plan()`'s *optional* `freq_hz`, which the
  GUI command never passes — so it saw `None` and returned `None` every time,
  while the real sweep frequency (`f_res`, derived from the conductor length)
  was not computed until afterwards. A conductor of **any** thickness passed
  silently at its own half-wave resonance. Now evaluated after `f_res` is known.
- **`antenna_from_selection` had never passed.** It unpacked
  `build_wire_model()` (single-excitation: `wires, feed_INDEX, sweep`) using
  `build_wire_model_multi`'s signature and called `len()` on an int, raising
  `TypeError` before its first assertion. It is SOLVER tier and the work box
  runs FAST, so nobody had run it. The gate for v0.84.0's headline feature.
- **Four openEMS gates reported PASSED when they SKIPPED.** They printed the
  pass banner and returned 0 on the no-openEMS path, so on a box without
  openEMS they reported success while testing nothing — and because
  `freecadcmd` drops `print()` on exit, the exit code was the only signal a
  caller ever saw. Skipping is now the battery's job (`SOLVER_REQS` declares
  `openems_python`); running one by hand fails loudly, because you asked for it.
- **Elmer's guided Windows install fired an unnecessary MSYS2 download.** CSC
  refreshed the funet build on 2026-08-05 (~160 MB → 219 MB) and it now ships
  its runtime DLLs, closing
  [#858](https://github.com/ElmerCSC/elmerfem/issues/858). Our `runtime_dlls`
  VERIFY list still named `libgomp-1.dll` — correct only for MSYS2's OpenMP
  OpenBLAS, not CSC's — so it was permanently "missing" and triggered the
  completion step on every install of an already-complete tree, which would
  hard-fail on any box whose `tar.exe` cannot read zstd. **A VERIFY list must
  describe what the binary actually imports, or it stops being a check and
  becomes a trigger.** Verified end to end on a Windows VM.

### Changed
- `team7_elmer` `NORM_TOL` 2e-4 → **2e-3**, with the mesher named in any
  failure. The pins are **gmsh-version-locked**: measured on two boxes
  2026-08-05, gmsh 4.12.1 reproduces them bit-for-bit while 4.15.2 drifts
  +0.082 % / +0.112 %, so the old tolerance reported RED on a healthy tree.
  2e-3 is ~1.8× the observed drift and still ~50× tighter than the measured
  physics gate beside it. The same sensitivity appears in `open_coil_elmer`
  (split ring −0.79 % vs −1.49 % across the same two boxes), so **a sub-1 %
  FEM number is not portable across gmsh minor versions**.

## [0.85.0] — 2026-08-05 — a conductor may now have two ends

Until now every coil in the Elmer 3-D path was declared closed, because the
writer hard-coded `Coil Closed = Logical True`. Elmer trusts that declaration —
it prints "Assuming that all coils are closed!" and believes it — so a
conductor with free ends was solved against a false premise. There was no way
to express one at all.

### Added
* **True open-coil support.** `EMCoil` gains **`Closed`** (default True, so
  every existing document and frozen deck is byte-identical) plus optional
  `StartFace`/`EndFace`. Untick it and the two terminal faces are found
  automatically, tagged through gmsh as named boundaries, and driven with
  Elmer's `Coil Start` / `Coil End` Dirichlet conditions.
  **Validated against an exact closed form**: a 324° split ring (R = 100 mm,
  4×4 mm section, 1000 A) lands **−0.79 %** from Biot-Savart's
  `B = µ0·I·φ/(4πR)`, and delivers **99.98 %** of the requested current.
  On the real user helix the field lands **−0.72 %** from the
  finite-solenoid closed form.
  The chosen faces are always REPORTED, never picked silently.
* **`gmsh_3d` partial tubes** — `angle_deg` on a `tube` gives a split ring, the
  canonical open conductor. The geo now ASSERTS that each terminal bounding box
  selects exactly one surface and aborts if not: selecting none would emit an
  empty group and selecting two would drive the wrong face, and either way the
  solve would run and return a plausible wrong number.
* **A geometric-turns measurement, and a double-count warning.** The two Elmer
  branches mean different things by `Desired Coil Current` — the closed one
  normalizes over a half-plane (which counts the turns itself), the open one
  over ONE conductor cross-section (so the solid's own winding multiplies in).
  Measured: 100 A requested on the open branch through a 6.44-turn helix
  delivers ~644 ampere-turns, **6.39× above** what the same request means
  closed. EMStudio now measures that winding count and says so, and warns when
  `Turns > 1` would multiply it a second time.

### Fixed
* **`MeshSizeBodies` defaulted from the bounding box** — ~22 mm on the user's
  helix, COARSER than the 20 mm conductor it was meshing. It now sizes from the
  body's own smallest feature (2V/A = 9.22 mm there), putting ~2 elements
  across the conductor. It can only refine the old default, never coarsen it.
* **Four openEMS gates FAILED where they should have skipped.** Absence of an
  optional backend is not a defect. They now skip, the same correction the
  nec2c gates got in v0.83.0.
* **`find_openems_python` only knew the POSIX venv layout** (`venv/bin/python`),
  so a working Windows openEMS install could never be detected. It now probes
  `venv\Scripts\python.exe` too, and lives in the FreeCAD-free resolver so a
  gate can ask "is openEMS available?" without importing FreeCAD.
* **CoilSolver's own warnings were being discarded** — only "did not converge"
  was scanned for, so "Crappy potentials in coil 1" and "No negative current
  sources on coil 1 end!" (exactly what a mis-declared topology produces) never
  reached the user.
* **`elmer_env()` now sets `ELMER_Fortran_COMPILER`** on a Windows zip layout
  that ships its own compiler. This changes nothing that currently runs —
  EMStudio ships no Elmer user function — but it disarms a landmine before we
  can step on it: `elmerf90` has the BUILD HOST's compiler path baked in, so on
  any other machine it compiles nothing (measured: exit 127, no output). With
  the variable pointed at the `stripped_gfortran` the zip already ships, it
  builds a real `USE DefUtils` UDF (95 812-byte DLL, exit 0). A user's own
  setting always wins. Found via Juha Ruokolainen on
  [ElmerCSC/elmerfem#858](https://github.com/ElmerCSC/elmerfem/issues/858),
  who flagged the override as untested; we tested it.

### Measured, and deliberately NOT done
* **`Coil Cross Section` is not emitted.** It is a legal keyword and the
  obvious thing to reach for, and it is a silent-wrong-number generator: on the
  split ring, the correct area gave −0.77 %, **4× the area gave −75.19 %** —
  exactly a quarter, with no warning — and omitting it gave the same right
  answer, because Elmer derives the section correctly from the mesh. It also
  suppresses the average-current-density report the delivery guard runs on.
* **Testing.** `tests/validation/open_coil_elmer.py` — 38 checks, **10/10
  mutations caught**. Two of those mutations found real weaknesses in the gate
  itself (a substring `Abort;` check that a commented-out line still satisfied,
  and an unfalsifiable branch in the venv-layout probe).

### Also
* **`tests/run_pro_freecad.py`** — the Windows leg of the test harness. There
  was none, which is why `gui_smoke` went unrun from v0.80.0 to v0.84.0 while
  `commands.py` and `installer_dialog.py` changed underneath it. A PowerShell
  version was written first and is not viable: Cylance Script Control blocks
  `.ps1` execution outright on the work box. gui_smoke now passes on native
  Windows (32 checks, FreeCAD 1.0 and 1.1).

## [0.84.0] — 2026-08-05 — "Antenna from Selection", and openEMS says when it cannot

Driven by a real session: a user drew a coil, tried to simulate it, and hit a
different refusal at every step — "port must reference a wire edge" on a solid,
then "edge is not straight" on a curve. Each message named a symptom and not a
cure. The audience for this workbench is a hobbyist before it is an RF
engineer, so a tool that is correct but unusable is not correct enough.

### Added
- **"Antenna from Selection"** (Analysis group). Select the conductor — a
  SOLID or a curve — and get a runnable NEC2 analysis: wire model, PEC
  material, centre feed on the middle edge, a sweep centred on the conductor's
  own half-wave resonance, and the solver. It replaces four objects created in
  a specific order under a selection rule that was not discoverable (material
  wants the whole object; port wants a named EdgeN picked in the 3-D VIEW).
  A solid has its radius MEASURED from its cross-section; a curve is only a
  centre line and carries no thickness, so the radius is asked for.
- **It explains itself.** The confirmation states what was derived AND why:
  that NEC2 models a conductor by centre line plus radius because RF current
  is a surface effect and the far field cannot distinguish a polygonal bar
  from a round wire of equal section; how thin the conductor is against the
  wavelength (and a warning when it stops being thin); why the sweep sits
  where it does; and what S11, impedance and pattern each mean when the run
  finishes. Teaching the *why* is the point, not decoration.
- Gate `tests/validation/antenna_from_selection.py`: both source kinds end to
  end, the measured-vs-asked radius rule, the half-wave sweep, the centre-feed
  edge, that the NEC2 writer accepts what was built, and that the explanation
  actually contains its teaching.

### Fixed
- **`discretize(Deflection=...)` cannot be trusted, and v0.83.0 trusted it.**
  On a B-spline built by interpolation OCC ignores the request outright.
  MEASURED, budget 2.372 mm on a spline through a 150 mm helix:

      Deflection       108 pts   achieved 124.481 mm   (52x over; one 296 mm chord)
      QuasiDeflection  129 pts   achieved   1.868 mm
      Number=640       640 pts   achieved   0.076 mm

  while the same path as an ANALYTIC helix honours it (2.151 mm). 124 mm on a
  9.5 mm conductor puts the modelled wire thirteen radii outside the metal,
  silently. The writer now MEASURES the achieved deflection, retries by a
  method that holds, and raises rather than returning a path it cannot verify.
  Found by an adversarial design review, then reproduced independently before
  being believed.
- **openEMS: an STL body could be absent from the grid and still "simulate".**
  A non-box body got six grid lines (its bounding-box planes) and never
  reached `AddEdges2Grid` at all, because `has_solid` was set only in the box
  branch. Cells inside it were whatever the global wavelength rule gave. Now:
  the body's smallest feature is measured (`2*V/A` — a plate's thickness
  exactly, a rod's radius; a bounding box cannot see it, since a 6-turn helix
  bounds 320 mm and conducts 20 mm), affordable bodies get a local grid, and a
  body the grid cannot represent is REFUSED with its numbers and pointed at
  the NEC2 wire backend. The refusal is scoped to metal STL bodies —
  dielectrics already get explicit lines across a thin substrate, and thin
  metal is a zero-thickness sheet by design. An earlier, broader draft refused
  EMStudio's own validated 2.4 GHz patch template, which is why the scope is
  written down.
- The refinement budget counts CELLS (the product of per-axis line counts),
  not lines per axis: 121 lines/axis looks modest until it is multiplied into
  927k cells for one body.
- Gate `tests/validation/stl_mesh_openems.py`.

## [0.83.0] — 2026-08-05 — NEC2 solves CURVED wires

### Added
- **Automatic discretization of curved wire edges** — the "Phase-2 item" the
  writer had carried since it was written. A helix, loop or spiral drawn as a
  real curve was previously refused outright ("edge is not straight"), so the
  only route was hand-building a polyline. NEC2 has no curved primitive (a GW
  card *is* a straight wire), so a curve becomes chords.

  Chord density is set by a **deflection bound expressed in wire radii**, and
  the default was MEASURED rather than chosen. Against a loop whose radiation
  resistance is analytic (300 mm loop, 3 mm wire, 20 MHz):

      deflection    chords    R [ohm]    vs converged
        1.00 r        23       0.05713      -4.3 %
        0.25 r        45       0.05870      -1.7 %   <- shipped default
        0.02 r       158       0.05966       ref

  `CHORD_DEFLECTION_FRAC = 0.25` sits at the knee. Refinement moves
  monotonically away from the leading-order small-loop formula and then stops
  ~21 % above it — that gap is the formula's own idealization (uniform
  current, infinitely thin wire), not a discretization error, which is why
  the gate pins CONVERGENCE and uses the analytic value only as a sanity
  bound. Any chord still longer than lambda/10 is split.

  Cross-checked three independent ways on a 6 m helix: a hand-built 103-chord
  polyline resonated at 18.65 / 25.78 MHz, the solid extractor's 80-chord
  model at 18.89 / 25.4 MHz, and the same helix as a SMOOTH curve now at
  18.4 / 24.49 MHz — agreement to a few percent across three segmentation
  strategies.

- **The straight-wire path is untouched, deliberately.** A straight edge takes
  the original code path and emits the identical card, because the frozen
  dipole/monopole/yagi/lpda decks depend on it. Chords do NOT inherit the
  3-segment floor that gives a lone straight wire its centre segment: each
  chord already IS a straight wire, and thirding every chord would drive the
  segment-length-to-radius ratio under NEC2's thin-wire limit.

- The feed (and any transmission-line end) lands on the chord nearest the
  EDGE midpoint — where the excitation sat when a curved edge was one wire.
  A curve now contributes many wires under one key, so `_tl_cards` was
  indexing whichever chord came last; it now picks the centre chord.

- Gate `tests/validation/curved_wire_nec2.py` (SOLVER tier): the straight path
  is unchanged, chords carry no 3-segment floor, every chord midpoint lies
  within the deflection bound of the true curve, the feed placement rule, the
  chord count responds to the deflection setting, and the live loop solve.

### Fixed
- **Three Pro validation gates could not run on Windows at all**
  (`array_nec2`, `array_taper_nec2`, `rfdf_nec2`): each looked up the solver
  with a bare `shutil.which("nec2c")`, hard-coding one engine by name, while
  the supported Windows engine is nec2++ (since v0.77.8) and no nec2c build
  exists there. They now use EMStudio's own `find_backend("nec2")`, which
  honours the preference/env/PATH/managed-dir chain the product uses. All
  three pass on Windows for the first time.

## [0.82.0] — 2026-08-05 — draw a SOLID conductor, simulate it as an antenna

### Added
- **`emstudio/geometry/wire_extract.py` — thin-wire model from a 3-D solid.**
  Until now nothing converted a solid conductor into something NEC2 could
  solve: a user with a swept helix had to measure the centreline and pick an
  equivalent radius BY HAND (and the first hand attempt used the wrong
  cross-section, which is the argument for automating it).

  The centreline is recovered by **marching cross-sections** — step along the
  local tangent, cut with a plane normal to it, take the section centroid,
  update the tangent. The one rule that makes it work on a coil: a cutting
  plane crosses a multi-turn conductor MANY times, so the section returns
  several disjoint pieces, and only the piece NEAREST the previous station is
  correct. Taking the largest or the first walks onto a neighbouring turn and
  yields a confidently wrong path; a jump beyond a few steps terminates the
  march instead of guessing.

  Measured on a real 6.44-turn octagonal helix: centreline **6067 mm against
  the parametric truth of 6030 mm (+0.61 %)**, section area 282.78 vs
  282.843 mm^2 (**-0.02 %**), equivalent radius **9.487 vs 9.488 mm**. Driven
  straight into NEC2 the extracted model resonates at **18.89 / 25.4 MHz**
  against **18.65 / 25.78 MHz** for a hand-built 103-chord model.

- **Provenance, not a silent substitution.** `describe()` reports the method,
  the chord count, both independent reads of the cross-section (end caps and
  volume/length), and which equivalent-radius convention was used. When the
  two section reads disagree by >10 % the sweep is not uniform and one
  equivalent radius cannot represent it — the extractor says so.

- **The validity boundary is enforced, not assumed.** Thin-wire modelling of a
  solid is the ACCURATE method while the conductor is electrically thin (the
  helix is lambda/600 across at its resonance); it stops being true when the
  section approaches a fraction of a wavelength. `thin_wire_warning()` flags
  that case rather than returning a number that no longer means anything.

- **Refusals.** A CLOSED loop has no end caps to march from and is refused
  with that explanation, not approximated. A collapsed or non-terminating
  march raises rather than returning a partial path.

- Gate `tests/validation/wire_from_solid.py` (SOLVER tier): a straight rod and
  a swept helix against closed-form answers, the closed-loop refusal, the
  electrically-thick warning, resampling invariants, and that the provenance
  block is actually emitted.

## [0.81.0] — 2026-08-05 — 3-D coils: the winding axis, inductance, and a delivery guard

Found by a user driving a real 6.44-turn octagonal-conductor helix through the
3-D magnetostatic path and getting an axial field **160x below theory**, with
no warning of any kind.

### Fixed
- **The 3-D magnetostatic path hard-coded a +Z coil normal** (`model3d.py`),
  so any coil wound about X or Y handed Elmer's CoilSolver an axis
  perpendicular to the real one. The solver picks its current-fixing nodes
  from that vector, so the drive was wrong and nothing said so. **This was the
  dominant cause of the 160x error** — not the coil's open topology, which was
  the first hypothesis. `EMCoil` now carries an **`Axis`** property (+X/+Y/+Z,
  default +Z so every existing document and frozen deck is byte-identical).
  Measured on the user's helix: axial B went from 1.28e-5 T to **3.18e-4 T**,
  against **3.485e-4 T** from the finite-solenoid closed form — within 9 %,
  the residual being the mesh coarseness the writer already warns about.

### Added
- **Coil inductance for general 3-D coils** — the "planned slice" that
  `model3d.py` used to fill with a hard-coded `energy_j = 0.0`. The deck now
  asks `MagnetoDynamicsCalcFields` for `Calculate Field Energy` and the result
  carries `energy_j` plus `inductance_h` (L = 2W/I^2), reported in the
  magnetics summary. **Validated against the analytic circular-loop formula
  L = mu0*R*[ln(8R/a_gmd) - 2] at -1.75 %** (ring R = 100 mm, 4 x 4 mm
  section). The keyword matters: `Calculate Magnetic Field Energy` does NOT
  exist in Elmer and would have silently done nothing — the real name was
  taken from `share/elmersolver/lib/SOLVER.KEYWORDS` before emitting, per the
  never-name-a-keyword-from-memory rule.
- **Delivered-ampere-turns guard.** `Coil Closed = Logical True` is an
  assertion the deck makes on the user's behalf ("CoilSolver: Assuming that
  all coils are closed!"), so a mis-driven coil solves cleanly and lies. The
  deck now asks for `Calculate Coil Current`, and the result compares
  delivered against requested ampere-turns, warning outside 0.5-2.0x.
  Delivered is exact because it is measured across a half-plane through the
  winding axis, which every turn crosses exactly once. Measured separation:
  a healthy closed ring 99.98 %, the mis-driven helix 5.2 % — 19x apart.
  **A topological (Euler/genus) test was tried first and rejected**: it reports
  EMStudio's own closed template tube as genus-0, because OCC's seam edges
  break the naive V-E+F count. The gate pins that it is not reintroduced.
- Gate `tests/validation/coil_inductance_elmer.py` (SOLVER tier): the analytic
  loop inductance, both guard directions from measured data, and the three
  deck keywords — including that the non-existent one is never emitted.

## [0.80.0] — 2026-08-05 — the assistant gets a Settings dialog (Pro)

### Added
- **Assistant Settings dialog** (Pro): endpoint, model and API key get a real
  UI — previously they were environment variables or the raw parameter
  editor, and a wrong model name surfaced only as a bare HTTP 404 at question
  time (measured on a real machine, 2026-08-05). Provider **presets**: local
  Ollama / LM Studio / **CentralBrain** (AJJ³'s own private AI server,
  default `http://127.0.0.1:8765/v1` per its documented port) and hosted
  **OpenAI** / **Anthropic (Claude)** — the latter through Anthropic's
  OpenAI-compatible layer; both endpoints verified live (401-not-404 without
  a key). **Fetch models** fills the model list from the server's own
  `GET /models` answer — no more guessed names — and **Test** runs the full
  capability preflight (reachable / model served / tool calling / constrained
  JSON) against the values **as typed**, before Save.
- `llm.api_key()`: the key now also resolves from the `AssistantApiKey`
  preference (env still wins; the dialog warns per-field when an env var
  overrides it, and states plainly that the preference is stored in plain
  text — prefer the env var on shared machines). An explicit key parameter
  threads through every network call so Test probes exactly what was typed;
  gate-covered with the parameter-beats-env and empty-key-sends-no-header
  cases, mutation-proven (reverting the plumbing fails 2 checks).
- gui_smoke: the settings dialog is constructed for real — prefill from
  preferences, preset application (which must never clobber a typed model),
  password echo on the key field, empty-field probe semantics, and save-back
  are all asserted.

### Fixed — an adversarial review fleet (9 agents, per-finding refutation)
confirmed 5 distinct findings in the first cut; all fixed before shipping:
- **Test/Fetch probed the wrong configuration when env vars were in play**:
  empty fields fell back to compile-time defaults instead of the effective
  env→pref→default resolution, and an empty key field meant "send no key" —
  so Test reported 401 in the dialog's own recommended setup (key in the env
  var). Empty fields now probe exactly what the assistant will use.
- **The Bearer key was forwarded on HTTP redirects to whatever host the
  Location header named** (reproduced live with two loopback servers). The
  key now rides an *unredirected* header, which urllib never copies; a
  redirecting endpoint fails with an honest 401 instead of leaking the key.
- **A key containing a stray CR/LF leaked verbatim into message boxes** via
  http.client's "Invalid header value" repr. Keys are stripped and control
  characters refused with a message that never echoes the key.
- **Cancelling a Fetch/Test/preflight progress dialog stranded the UI**
  (button or dock permanently disabled — the worker's completion is never
  delivered after a cancel). Every run_generic_gui call in the dock now
  passes on_cancel.
- **The gui_smoke self-skip was over-broad**: a from-import of three names
  would report a renamed Pro attribute as a false "free tree" skip. Module
  import + attribute access now, matching the _assistant_dock precedent.
- Bonus, from AJ updating Pro live: **the licence dialog told updaters to
  enter their key while the status line said "active"**. An update install
  with an empty key now says the activation is kept (it always was — the
  activation file survives module updates by design) and reminds about the
  restart. The intro states it too.

## [0.79.0] — 2026-08-04 — Windows gets a NEC engine by one click, and a licence claim that was wrong from day one

### Added
- **Guided Windows install for NEC2.** Solver Setup now shows **Install…** for
  the NEC2 backend on Windows, alongside Elmer and gmsh. Windows previously had
  no NEC engine at all short of WSL2, because *nobody* publishes a Windows build
  of any NEC engine (checked upstream: nec2c, necpp, opennec, xnec2c). So this
  is the first **self-hosted** entry in `WIN_INSTALL_PLANS`: EMStudio builds
  nec2++ 2.3.4 from **unmodified** upstream source and publishes it as a release
  asset on the public repo, with the GPL-2 §3 complete-corresponding-source zip
  in the same release.
  [`nec2pp-2.3.4-win64`](https://github.com/king-aj3/EMStudioFree/releases/tag/nec2pp-2.3.4-win64)
- **The gate now enforces the licence obligation, not just the plan shape.**
  Any self-hosted plan must carry a `source_offer`, and its release tag must
  MATCH the binary's — so a rebuild cannot ship new binaries against a stale
  source zip. Being the distributor is what creates the duty, so
  `is_self_hosted()` is what triggers the check. Mutation-tested 2/2 (offer
  deleted; offer left at an older tag).
- **`gui_smoke` finally covers `installer_dialog.py`.** It never had a check for
  it — v0.78.0 and v0.78.1 both rewrote that file and the suite could not see
  either change, so a green run was reported as verification it did not perform.
  Worse, every changed line sits behind `self._is_win`, so the Windows branch is
  untested on any machine that is not Windows unless it is simulated. The new
  check forces `os.name = "nt"` with all backends missing and asserts the table
  the user would see: Install buttons for **exactly** the `WIN_INSTALL_PLANS`
  keys, no Build buttons, log pane visible, sudo row hidden. Mutation-tested
  3/3, including re-hiding the log pane (the v0.78.0 regression) and adding a
  plan that never reaches a button.

### Fixed
- **FastHenry was documented as LGPL. It is not, and never was.** FastHenry2
  ships **no licence file**; the only licence text in the tree is an M.I.T.
  1992/1994 header on **18 source files**: *"Permission to use, copy and modify
  for internal, noncommercial purposes is hereby granted. Any distribution of
  this program or any part thereof is strictly prohibited without prior written
  consent of M.I.T."* `grep -rn -iE "LGPL|GNU Lesser|General Public"` over the
  whole tree returns zero hits. The `manual_hint` had said "Build from source
  (LGPL)" since the backend was written — shipped in the **public** repo and
  shown to users in Solver Setup. Now states the real terms, including the
  noncommercial restriction, so a commercial user can make an informed choice.
  **Consequence: FastHenry can never have an Install button on these terms** —
  we may not ship the binary, and "any part thereof" covers the source too. The
  guided *source build* is unaffected: the user compiles their own copy, which
  is the use-and-modify grant, not distribution.
- **The nec2++ Windows DLL list was incomplete, in the text AND in reality.**
  It named the three MinGW runtime DLLs and omitted **`libnecpp.dll`** —
  necpp's own shared library, which no amount of MinGW-runtime hunting would
  have supplied. A user following those instructions hits `0xC0000135`
  (STATUS_DLL_NOT_FOUND) with no message and no output file, exactly the trap
  the text was written to prevent. Found by measuring the full `objdump -p`
  import closure instead of trusting the note; negative-controlled by deleting
  `libnecpp.dll` and confirming exit `-1073741515` with nothing written.
- **`FASTHENRY_CFLAGS` gained `-std=gnu17`, and it is not a suppression.**
  **GCC 15 defaults to C23**, where an empty parameter list `()` means "takes no
  parameters" rather than "unspecified". Every K&R call in FastHenry then fails
  with `too many arguments to function` — a *semantic* error that no `-Wno-`
  flag can reach, so the four existing suppressions were necessary but not
  sufficient. This affects Linux and macOS guided builds on GCC 15 too, not just
  Windows. The ratchet in the gate moved 4 → 5 with it; leaving it at 4 would
  have let a flag be dropped in silence, which is the exact failure this check
  exists for. Mutation-tested.

### Verified
- `nec2++.exe` (SHA256 `dbac0e68…cd3de1c4`) built from necpp `46f7fbde` with
  MinGW-W64 GCC 15.2.0 / CMake 4.4.2. Output on the shipped 300 MHz dipole is
  **byte-identical to the Linux build** — `7.4897E+01 + 9.8011E+00j` ohm.
  Extracted into an empty directory and run with `PATH` stripped to
  `C:\Windows`, from an unrelated working directory: it needs nothing else
  installed.
- The published asset was re-downloaded **anonymously** (no token) and re-hashed
  before the plan URL was committed, because the URL a customer hits is the only
  one that matters.

## [0.78.1] — 2026-08-04 — a Gumroad 404 is a verdict, not a network failure

### Fixed
- **Pro licence activation misreported an invalid key as "Could not reach
  Gumroad (HTTP Error 404: Not Found)".** Gumroad's verify API answers HTTP
  404 *by design* when a key does not exist for the product; urllib raises
  that as an exception and the blanket handler labelled it connectivity
  trouble (found live during AJ's own 0.78.0 re-activation). Two harms, both
  fixed: the buyer never saw Gumroad's actual message ("That license does
  not exist for the provided product."), and `check()` — which deliberately
  keeps a cached activation alive when Gumroad is unreachable — treated the
  refusal as unreachable, so an invalid key could stay active forever. HTTP
  error bodies are now parsed as verdicts; only genuine transport failures
  read "could not reach". The licence gate grew six mocked-network checks
  covering both directions (a refused key stops working; a no-network buyer
  keeps working), mutation-proven against the old behaviour (4 checks fail).

## [0.78.0] — 2026-08-04 — guided solver install arrives on native Windows

### Added
- **One-click guided solver installs on native Windows** (Elmer and gmsh
  first). The Linux/macOS wizard compiles from source through bash; Windows
  has no bash, often no compiler and no admin rights, so its guided path
  **downloads the official prebuilt binaries** instead — stdlib urllib +
  zipfile into `%LOCALAPPDATA%\EMStudio\solvers\<backend>`, no shell, no NSIS
  installer, no UAC prompt. Solver Setup shows an **Install** button for these
  backends and streams download/extract progress into the log pane (which was
  previously hidden on Windows). Detection probes the managed directory
  automatically, PATH-independent — a FreeCAD launched from a bare-environment
  shortcut still finds the result.
  - **Elmer**: CSC's own `gui/nompi` Windows build (~122 MB) — the entire
    magnetics arc now installs on Windows with one button. nompi is
    deliberate (EMStudio drives a headless serial ElmerSolver, and MS-MPI
    would need its own admin installer); gui — NOT nogui — is a measured
    call: the nogui zip ships **no MinGW runtime DLLs at all** (only static
    `.a` archives in its stripped toolchain), so its ElmerSolver.exe exits
    0xC0000135 before printing a byte. The gui zip is 11 MB larger and
    self-contained.
  - **gmsh**: the official `gmsh-stable-Windows64.zip` (~37 MB), for FreeCAD
    builds that do not bundle gmsh.
  - Only backends whose upstream publishes real Windows binaries get the
    button. The rest keep honest guidance: nec2++ still builds from source,
    FastFieldSolvers gates its downloads behind a form, openEMS full runs
    still want WSL2, and Palace has no Windows support at all.
- Smoke gate: the plan table must be https + well-formed on every platform
  (Linux CI guards a bad URL from shipping); on Windows a fake archive served
  over `file://` runs the REAL download → extract → nested-topdir discovery →
  move-into-place pipeline, and `find_backend` must then locate the result
  through the managed-dir probe with PATH stripped.

### Fixed
- Three Windows defects the live install run caught, each invisible from
  Linux (all three then gated):
  - **`find_elmergrid` missed `ElmerGrid.exe`** sitting in the same bin
    directory as the detected ElmerSolver — the sibling lookup built the
    bare name with no suffix. The smoke gate now requires ElmerGrid to
    resolve beside the managed ElmerSolver.
  - **A zip-layout Elmer needs its documented environment** (`ELMER_HOME`,
    `ELMER_LIB`, PATH additions per CSC's Readme1st.txt) or ElmerSolver
    dies 0xC0000135 with no output. Every Elmer/ElmerGrid spawn (2-D, 3-D,
    sweep) now derives that environment from the executable's own location
    (`elmer_env`), so a hand-unzipped tree works identically.
  - **Corporate TLS interception broke urllib downloads**
    (CERTIFICATE_VERIFY_FAILED: OpenSSL cannot chase a private CA's
    intermediates). The downloader now falls back to Windows' built-in
    curl.exe, whose schannel backend trusts the Windows certificate store —
    verification is never disabled. Measured live: funet was intercepted
    and fell back; gmsh.info streamed straight through urllib.
- `tests/smoke.py`'s version-probe check faked its solver with a `#!/bin/sh`
  script, which cannot execute on native Windows — the check failed on every
  Windows box. The fake is now platform-aware (a `.cmd` that types a sidecar
  file, because cmd.exe would eat the help text's `<angle brackets>` if
  echoed). Mutation-tested on Windows: the pre-0.77.7 any-digit-line probe
  mutation is still caught.

## [0.77.9] — 2026-08-03 — Windows has a native NEC engine, verified

v0.77.8 shipped saying nec2++ on Windows was "promising rather than proven".
It is now proven, so that text is replaced rather than left to age.

### Verified
- **nec2++ builds and runs natively on Windows** (MinGW-w64 GCC 15.2.0 +
  CMake 4.4.2) and its output on the shipped dipole deck is **byte-identical**
  to the Linux build's — same `7.4897E+01 / 9.8011E+00` impedance row. Windows
  goes from "no NEC engine exists, use WSL2" to a working native one. All three
  platforms now agree.

### Changed
- The Windows hint now carries the two traps, because neither prints anything
  useful and both cost real time:
  - a MinGW-built `nec2++.exe` needs `libstdc++-6.dll`, `libgcc_s_seh-1.dll` and
    `libwinpthread-1.dll` on `PATH`, or it exits **0xC0000135**
    (STATUS_DLL_NOT_FOUND) with **no message and no output file**;
  - `cmake --build` with no target fails at 100% linking `nec2++_tests.exe`
    (`__imp__set_abort_behavior` is MSVC-only CRT). **The engine is already
    built at that point** — use `--target nec2++`. A user seeing that error
    would reasonably conclude the build failed. It did not.

## [0.77.8] — 2026-08-03 — a second NEC engine that already half-worked, and a guided Elmer build for macOS

### Fixed
- **EMStudio could detect `nec2++` and then fail to read it.** `nec2++` has been
  in the NEC2 backend's `executables` tuple since the backend was written, so the
  workbench has always advertised support — but the frequency regex demanded a
  colon and nec2++ writes an equals sign:

      nec2c   FREQUENCY : 3.0000E+02 MHz
      nec2++  FREQUENCY=  3.0000E+02 MHZ

  A user with nec2++ installed therefore got a solver that detected fine and then
  died at *"impedance row before any FREQUENCY line"*. One character.

### Added
- **A guided Elmer build for macOS.** Elmer has no Homebrew formula, so macOS
  users must build it — and there was no recipe. `build_plan()` is now decided
  per platform rather than by the `source_build` flag alone, because Elmer is
  `apt install elmerfem-csc` on Linux and source-only on macOS; flipping the flag
  would have dropped `elmerfem-csc` out of the **Linux** apt line. Verified by
  running the plan from scratch through `run_build()` on the M1 host: 3.5 min
  (warm ccache; ~18 cold), ending at a detected `~/opt/elmer/bin/ElmerSolver`.
  **`-DWITH_OpenMP=ON` fails** — Apple clang ships no OpenMP and CMake dies at
  `Could NOT find OpenMP_C` before writing a Makefile. The recipe pins it OFF.
- `nec2` now declares `~/opt/necpp-build/src` and `~/opt/necpp/build/src` so a
  CMake-built nec2++ is found.

### Evaluated — three NEC engines on Apple Silicon, measured not assumed
No NEC engine is in homebrew-core at all (checked `nec2c`, `necpp`, `opennec`,
`xnec2c` — all 404), so the "no formula" guidance was correct for every one.

| Engine | Verdict |
|---|---|
| **nec2c** (KJ7LNW) | Baseline. Reproduces the shipped reference exactly. GPL-3.0, 13 stars, last push 2024-12-17. |
| **nec2++** (necpp) | **Works, and now supported.** Builds clean on macOS arm64 under Apple clang 21. Matches nec2c to 4 s.f. on the dipole gate — 296.283 vs 296.287 MHz, both 71.92 ohm, both 2.13 dBi, both −15.18 dB. GPL-2.0, 303 stars, actively maintained. |
| **OpenNEC** | **Not viable today.** It is MIT (GitHub reports `NOASSERTION` only because the LICENSE is markdown with a badge — the licence is not ambiguous). But it does not compute: it echoes the deck and cards, reports `TOTAL RUN TIME: 0 msec`, and emits no `ANTENNA INPUT PARAMETERS` — **including for its own bundled example deck**, with `-f nec2c` and `-l lf` set. Its deck parsing and format conversion are genuinely strong; the solver is not usable as a backend. Worth re-checking later. |

Both working engines drive the *same* subprocess contract, so this costs nothing
in coupling — which is the point of the isolated-backend design.

**Windows may benefit most, and is NOT yet verified.** nec2c has no Windows
build at all, so Windows has always been the weakest platform for this backend
(the guidance was "use WSL2 or MSYS2"). nec2++ builds with CMake, carries an
explicit MSVC branch, and its upstream CI covers `windows-latest` — so it is
plausibly a *native* Windows engine. EMStudio has **not** tested that, and the
hint says so in those words rather than implying support.

### Changed
- **`results dialogs construct` no longer requires ElmerSolver.** It is a UI
  check, but it ran a full Elmer solve and a two-point gap sweep purely to obtain
  something to hand the dialogs — so on any machine without Elmer it failed with
  "ElmerSolver not found", which says nothing about whether the dialogs construct
  and reports a missing optional dependency as a product defect. Whether Elmer
  solves is already covered by the dedicated solve-loop checks, which fail
  honestly when it is absent.
  Elmer is still used **when present** (a real result is better coverage than a
  synthesized one) and the detail string now says which path ran, so a green tick
  is never ambiguous about what was exercised. The fallback builds a **real**
  `MagneticsResult` through its own constructor with the dict keys the runner
  produces — not a mock — so `summary_text()` and `coil_impedance()` still run
  for real and key drift still breaks it.
  Construction alone was also a weak assertion (a dialog that rendered nothing
  would have passed), so the check now requires the summary to have real content
  and the plot to keep every point it was given. Mutation-tested 2/2.
  Measured on the M1 host: with Elmer hidden, gui_smoke goes from 4 failures to
  3, and all 3 remaining are the genuine Elmer solve loops.

## [0.77.7] — 2026-08-03 — two backends were undiscoverable, and one reported its help text as a version

Both found by the macOS build host that landed in 0.77.6, and both fixed against
it rather than reasoned about.

### Fixed
- **Elmer and NEC2 declared no search paths at all**, so a correctly source-built
  copy was invisible to Detect Solvers. Neither has a Homebrew formula, which
  means macOS users *always* build them from source — and every other
  formula-less backend already declared its `~/opt` prefix. These two were the
  holdouts, hidden on Linux because `apt` puts both on `PATH`. Elmer built
  cleanly into `~/opt/elmer` and detection still said MISSING. `elmer` now
  declares `~/opt/elmer/bin` and `~/opt/elmerfem/bin`; `nec2` declares
  `~/opt/nec2c/bin` and `~/opt/nec2c` (a plain `make` leaves the binary in the
  source root — measured, not guessed).
- **NEC2 reported `-v: print nec2c version number and exit.` as its version.**
  `version_args` was `-h`, carrying a comment asserting nec2c had no version
  flag. It has one: `nec2c -v` prints `nec2c 1.3`. The help output's third line
  contains a digit (in "nec2c") and says neither "usage" nor "option", so the
  probe returned the whole sentence and Solver Setup displayed it.
- **`_probe_version` now refuses any line beginning with `-`.** A documented flag
  is never a version, so pointing a backend at the wrong argument degrades to "no
  version" instead of to a plausible-looking lie.

### Changed
- The gate states the **invariant**, not the instances: every backend whose macOS
  hint says "No Homebrew formula" must declare `extra_dirs`. Written that way so
  the *next* formula-less backend cannot repeat this. Mutation-tested 3/3,
  including a mutation that makes `_probe_version` always return `""` — the lazy
  pass that a one-sided assertion would have missed.

### Tooling
- `tests/run_pro_freecad.sh` now resolves `EMSTUDIO_TREE` to an absolute path and
  refuses a non-directory. The tree is reached through a symlink planted in a
  throwaway user home under `$TMPDIR`, so a relative value dangled, FreeCAD
  loaded no workbench, and gui_smoke failed on **"workbench + command
  registration"** — which reads exactly like a registration regression and is
  not one. It cost a real false alarm during this release.

### Known
- `ElmerSolver --version` starts the solver and emits a timestamped banner, so
  the reported version string varies between probes. Cosmetic; it does contain
  `(v 26.2)`.

## [0.77.6] — 2026-08-03 — FastHenry still would not build; found on real hardware

**The first release verified on a Mac.** Everything from 0.77.1 to 0.77.5 rested
on gates and simulation. A headless M1 build host now carries FreeCAD 0.21.2,
1.1.1 and 1.1.3, and the whole macOS path was run there.

### Fixed
- **The guided FastHenry build still failed on current macOS**, one compiler
  generation past the bug it was supposed to fix. v0.77.2 added
  `-Wno-implicit-int` and `-Wno-implicit-function-declaration` for Apple clang
  15; **Apple clang 21 promotes `-Wreturn-mismatch` to a hard error as well**,
  so `induct.c` still died — `131 warnings and 2 errors generated`. Adding
  `-Wno-return-mismatch` builds it clean (verified: a 417 KB binary, on the
  build host, not in a simulation).
- **The flags now have exactly one definition**, `solvers.FASTHENRY_CFLAGS`,
  interpolated into the build plan, the manual hint and the macOS hint. They had
  been spelled out in three places, and a constant repeated in three places
  cannot be gated — moving one copy changes nothing and the gate stays green.

### Changed
- The FastHenry gate **no longer enumerates the flags it knows about**, which is
  precisely why the second wave got through: it tested the list that was already
  correct. It now reads `solvers.FASTHENRY_REQUIRED_FLAGS` and checks all
  **three** user-facing surfaces — the macOS hint was absent from the old check
  and could have drifted silently. Mutation-tested 2/2.
- Maintainer metadata in `package.xml` is now the brand (`ajj3.us` /
  `support@ajj3.us`).

### Verified on macOS hardware (previously simulation only)
- Solver Setup reports **(macOS)**, leads with `xcode-select --install`, offers a
  `brew install` line, and contains **no `apt` anywhere**.
- The 0.77.4 Homebrew probe **works**: with `/opt/homebrew/bin` off `PATH`,
  `shutil.which("nec2c")` returns `None` while `find_backend` still resolves
  `/opt/homebrew/bin/nec2c` with `source='probe'`.
- The 0.77.5 basename fix **works**: all three NEC2 solve loops complete through
  real `/var/folders/…` temp paths — dipole `f_res 294.0 MHz`, monopole
  `Zin 4.02−570.1j Ω`, isolation `|S21| −13.78 dB`.
- Palace's `$(nproc 2>/dev/null || sysctl -n hw.ncpu)` resolves (`nproc` is
  genuinely absent on a stock Mac).
- Pro installs and activates its namespace injection on 1.1.1 and 1.1.3.

### Known — upstream, not EMStudio
- **FreeCAD 0.21.2 on macOS arm64 cannot import numpy at all.** Its bundled
  `libgfortran.5.dylib` carries duplicate `LC_RPATH` entries, which modern dyld
  rejects, so `libopenblas` fails to load. It fails identically through the real
  `.app`, and no `DYLD_*` variable can repair a malformed load command. On that
  version smoke drops to 13 ok / 3 fail. **1.1.1 and 1.1.3 are unaffected** —
  use those on macOS.

## [0.77.5] — 2026-08-02 — nec2c aborted on macOS: input filename too long

### Fixed
- **Every NEC2 run failed on macOS with `nec2c: Input file name too long -
  aborting` (exit 255).** nec2c has a fixed-size input-filename buffer, and
  EMStudio passed it absolute paths. Those fit on Linux
  (`/tmp/emstudio_nec2_xxxx/case.nec`, ~36 chars) and do not on macOS, where
  `tempfile` yields `/var/folders/<hash>/T/…` and the same deck runs ~80.
  Reported by *ap_engineering* on macOS 26.5 after he built nec2c from source
  himself — so the run reached the solver and died there, which is why the
  earlier fixes did not surface it.
- Every caller already passed `cwd=<deck's directory>`, so the basename was
  always sufficient — and is what the Elmer, FastHenry and Palace runners were
  already doing. NEC2 was the lone holdout. All **seven** invocations now go
  through one helper, `emstudio.solvers.base.nec2_argv()`, which also refuses a
  deck and output in different directories rather than silently truncating.
- **This affected Pro as well as Free** — `system/array_system.py` (Array
  Designer) and `system/rfdf.py` (RF direction finding) each build NEC2 decks,
  so both were broken on macOS. **Pro needs a rebuild and re-upload**, unlike
  0.77.1-0.77.4 which touched only free-tier files.
- Gated: the helper's behaviour plus a static scan that refuses any hand-built
  `[exe, "-i", …]` argv anywhere under `emstudio/`. Mutation-tested 4/4,
  including a deliberate regression in the Pro call site.

## [0.77.4] — 2026-08-02 — look where Homebrew puts things

### Fixed
- **A solver installed with Homebrew could still report MISSING on macOS.**
  Detection probed PATH plus a few source-build directories, and **FreeCAD
  launched from Finder does not inherit your shell PATH** — so `brew install
  gmsh` could succeed while Solver Setup insisted gmsh was absent. 0.77.1
  shipped this as *advice* ("put Homebrew's bin on PATH before starting
  FreeCAD"); telling the user to work around it was the wrong answer when the
  fix is to look in the right place. `MACOS_PROBE_DIRS` now adds
  `/opt/homebrew/bin` (Apple Silicon), `/usr/local/bin` (Intel) and
  `/opt/local/bin` (MacPorts — nec2c has a port there and no Homebrew formula)
  to the probe for every backend, on macOS only.
- New gate, found by auditing rather than by a report. Note the first version
  of the gate asserted the *constant* existed, and a mutation that deleted
  `_platform_dirs()` from the actual search loop **survived it** — asserting a
  value is not the same as asserting the behaviour. It now plants a real binary
  in a fake Homebrew directory and requires `find_backend` to locate it.
  Mutation-tested 4/4.

## [0.77.3] — 2026-08-02 — `brew install tinyxml` does not exist

### Fixed
- **The macOS guidance named a Homebrew formula that is not real.** `tinyxml`
  was added to the openEMS prerequisites from memory; homebrew-core carries only
  `tinyxml2`, which is a **different API** — openEMS needs v1, so substituting it
  would produce a build that fails later and deeper. The prerequisite now
  declares no formula and says why, and the openEMS macOS hint tells you to
  build TinyXML v1 from source or use a tap.
  This is the *exact* failure the 0.77.1 fix existed to prevent — a confident
  command that cannot run — reintroduced two versions later by trusting memory
  over a lookup. Every other formula named in the file was checked against
  `formulae.brew.sh/api/formula/<name>.json`: gmsh, cmake, git, hdf5, vtk,
  boost, cgal, gmp, open-mpi, openblas and gcc all exist; nec2c, openems,
  fasthenry, elmerfem and palace do not, and were already documented as having
  none.
- New gate: `VERIFIED_BREW_FORMULAE` is an explicit allow-list, and the smoke
  test refuses any `brew=` / `brew_package` outside it, plus any attempt to
  smuggle `tinyxml`/`tinyxml2` back through the prose hints. Adding a formula
  now requires curling the API and updating the set in the same commit.
  Mutation-tested 2/2.
- README's macOS column no longer lists `tinyxml` in the brew line, and the
  status line said v0.77.0 three releases after it stopped being true.

## [0.77.2] — 2026-08-02 — the FastHenry build works on a modern compiler

### Fixed
- **The guided FastHenry build failed on macOS with ~20 errors in `induct.c`** —
  the second half of the same forum report, which 0.77.1 missed. FastHenry is
  K&R-era C (`main(argc, argv)` with no return type, calls before declaration).
  **Apple clang 15+ and GCC 14+ promoted `-Wimplicit-int` and
  `-Wimplicit-function-declaration` from warnings to hard errors**, so a build
  that had worked for years now dies at the first file. The CFLAGS everywhere
  they are quoted — the build plan, the manual hint and the macOS hint — are now
  `-O -DFOUR -m64 -fcommon -Wno-implicit-int -Wno-implicit-function-declaration`.
  Verified by reproducing the failure with `-Werror=implicit-int
  -Werror=implicit-function-declaration` and confirming the added flags clear it.
  This is not macOS-specific: it lands on Linux too as soon as GCC 14 arrives,
  which is why the build machine's GCC 13 never saw it.
- New gate: every place that quotes the FastHenry CFLAGS must carry all three
  flags. Mutation-tested 2/2.

## [0.77.1] — 2026-08-01 — Solver Setup works on macOS

### Fixed
- **Solver Setup gave macOS users Debian `apt` commands, so it could not be
  followed at all.** Reported on the FreeCAD forum by *ap_engineering* on
  macOS 26.x — the first bug report EMStudio has received, and a fair one.
  `emstudio/setup/solvers.py` branched on `os.name == "nt"` and treated
  everything else as Debian; macOS is `posix`, so a Mac fell into the Linux
  path and was told to run `sudo apt install -y cmake libhdf5-dev …`. There is
  now a third branch:
  - `install_hint()`, `install_plan()` and `install_report_text()` each have a
    macOS path. The report is headed "(macOS)", leads with
    `xcode-select --install`, and explains that Homebrew's bin directory must
    be on `PATH` before FreeCAD starts or detection cannot see the solvers.
  - `install_plan()` returns a **`brew_line`** — one `brew install …` covering
    every missing prerequisite — and `apt_line` is now empty on macOS as well
    as on Windows. Exactly one of the two is ever non-empty.
  - `Prereq` gained a `brew` field and `Backend` a `brew_package`. These are
    filled in **only where a homebrew-core formula genuinely exists**; where
    none does (openEMS, NEC2, FastHenry, Elmer, Palace) the guidance says so
    and points at the source build instead of inventing a formula name.
  - The Solver Setup dialog relabels its command row "brew step:" and copies
    the brew command; the per-backend detail column shows macOS guidance.
  - The Palace build step used `$(nproc)`, which does not exist on a stock
    macOS, so even a correctly-prepared Mac would have failed mid-build. It is
    now `$(nproc 2>/dev/null || sysctl -n hw.ncpu)`.
- The platform-segregation gate in `tests/smoke.py` covered Windows and Linux
  only — which is exactly why this shipped. It now covers macOS too, forces a
  known-missing prerequisite so the assertion cannot pass by accident of what
  the build machine has installed, and asserts no build step depends on
  `nproc`. Mutation-tested: 4/4 deliberate regressions caught, including
  deletion of the whole macOS branch.

### Changed
- README's backend table gained an **Install (macOS)** column.

## [0.77.0] — 2026-07-31 — EMStudio Pro is on sale

### Added
- **EMStudio Pro is purchasable — $149 one-time, perpetual, no subscription and
  no account.** The paid tier adds the §7 System Designer (impedance matching,
  filter and diplexer synthesis, phased arrays with amplitude tapers, RF
  direction finding) and the §3 AI assistant. This workbench stays free, LGPL,
  and keeps every solver, template, designer and validation gate it has today.
- **New command: EMStudio → Help → EMStudio Pro — install / activate.** Installs
  the purchased zip and activates it, with no terminal and no pip. It unpacks
  into `Mod/EMStudioPro`, a *sibling* of `Mod/EMStudio` — the Add-on Manager
  owns the latter and overwrites it on every update, which would silently delete
  a paid module installed inside it. Archive members are validated before
  extraction (absolute paths, `..` traversal and symlinks are all refused), and
  the dialog reports install/activation state rather than making you guess.

### Changed
- Every surface that said EMStudio Pro was "in development" now states the
  price and how to buy it: `docs/PRO.md`, the free README, `HELP.md`,
  `emstudio/legal.py` (the single source the dialogs and report footers read),
  and the About dialog.
- The Element Designer's tier note used to point at "a future Pro tier
  (solver-in-the-loop optimizer, exotic families, AI intent)". With Pro now on
  sale that read as a promise about what a buyer had just paid for. It now says
  plainly that Pro does not change that dialog, and that those ideas are
  roadmap only and part of nothing that is sold today.

### Note
- The Pro module itself is not in this repository, by design. Nothing here
  verifies a licence: a check shipped in LGPL code is deleted in thirty seconds,
  entirely within the user's rights, so all verification lives in the paid
  module where it means something.

## [0.76.0] — 2026-07-31 — the balloon sits on the antenna, and the examples are visible

### Changed
- **Pattern overlays are centred on the geometry, not the origin** (AJ's call).
  A far field is referenced to the SOLVER's origin, and a template built from
  x=0 puts that origin at one END of the structure — the shipped 400 MHz Yagi
  hung its balloon off the reflector instead of covering the array. Only where
  the plot is DRAWN moves; the directions it shows are unchanged, which is why
  this is presentation rather than physics. New `vtk_out.geometry_extent_mm()`
  returns the bounding-box centre and span, and both the Element Designer and
  the Results dialog now pass them. It is explicitly NOT the phase centre — the
  solvers do not report one — and it returns `(None, None)` when there is no
  geometry, so a caller falls back rather than centring on an invented point.
  The Array Designer still draws at the origin, because its Verify builds the
  array in a scratch document that is closed before the overlay exists.

### Fixed
- **Every shipped example opened with its geometry HIDDEN.** `gen_examples.py`
  ran under `freecadcmd`, which creates no ViewObjects, so the saved documents
  carried no visibility state and all 15 examples opened to an **empty 3-D
  view** — the first thing a new user double-clicks, looking like a broken
  workbench. This shipped in v0.74.0 and v0.75.0. The generator now runs under
  GUI FreeCAD, sets visibility explicitly, refuses to write a document with no
  visible shape, and exits cleanly instead of leaving FreeCAD open forever.

### Added
- Headless gate for `geometry_extent_mm` (bbox centre not origin, multiple
  objects unioned, shapeless objects skipped, `(None, None)` rather than a
  guess) — mutation-tested three ways.
- gui_smoke check that every shipped example opens with visible geometry.
  Mutation-tested by hiding one: "opens with ALL 1 shapes hidden — an empty
  viewport". `smoke.py` cannot catch this; without a GUI there is no ViewObject
  to ask.

### Known
- v0.74.0 and v0.75.0 are public with the hidden-geometry examples.

## [0.75.0] — 2026-07-31 — the 3-D overlays were never actually coloured

### Fixed
- **Every 3-D result overlay rendered flat grey with a colour legend beside it
  that explained nothing.** `show_in_freecad` read the `Field` property into a
  local variable and threw it away — a dead line inside a swallowing
  `try/except`, under a comment claiming it coloured by the default field.
  Compounding it: `Field` is an **enumeration**, so reading it returns the
  CURRENT value (a string), and `list()` on that yields the string's
  *characters*; the choices only come from `getEnumerationsOfProperty`. Gain
  balloons, wire-current paths and near-field planes were all monochrome.
  **This shipped in v0.74.0** — found while taking a screenshot for the launch
  post, which is the first time anyone had looked at the output.
- `show_pattern` / `show_in_freecad` gained a `transparency` argument, so a
  balloon can be seen through to the geometry it belongs to.

### Added
- A gui_smoke check asserting an overlay arrives coloured by its own field and
  with transparency honoured. Mutation-tested: restoring the dead line fails it
  with `got 'None'`. Colouring is GUI-side, so the headless `pattern_vtu` gate
  structurally could not have caught this — the VTU it writes was always correct.

### Known
- v0.74.0 was public for about a day with the grey overlays. **Fixed and
  re-released as EMStudioFree v0.75.0 the same day**, verified as a product
  before the push: the built tree's own battery 16 ok, FreeCAD smoke and
  gui_smoke exit 0, and the new overlay check proven to discriminate INSIDE the
  exported tree (mutating it there turns gui_smoke red).
- The overlay is still centred on the **origin**, which for a NEC2 wire antenna
  built from x=0 puts a Yagi's pattern at the reflector end rather than over the
  array. Physically the far field IS referenced to that origin, so this is a
  presentation question, not a correctness one — left as an open decision rather
  than changed silently.

## [0.74.0] — 2026-07-30 — LAUNCH: accepted into the FreeCAD Addon Index, examples ship, the export is one command

### The submission was ACCEPTED
[FreeCAD/Addons#101](https://github.com/FreeCAD/Addons/issues/101) closed as
completed on 2026-07-30: *"We don't prohibit Open Core addons, so there's no
problem in that regard. This addon looks like a clean, well-considered addition,
I have no requested changes."* **EMStudioFree is in the DEFAULT Add-on Manager
listing** — users install it without adding a custom repository, and a bot
refreshes addons.freecad.org roughly every 6 hours.

### Added — `examples/`, generated rather than hand-made
- **`tools/gen_examples.py` builds 15 ready-to-open `.FCStd` documents**, one
  per shipped template, by calling the SAME public `makeX()` the Templates menu
  calls. Nothing is solved: they are inputs, so they stay small (4.5-13 KB) and
  the numbers a user gets are their own.
- **This repairs an inverted export direction.** Four hand-made examples had
  been committed straight into the PUBLIC EMStudioFree repo, where the tier
  split says content must never originate — the next export would have deleted
  them. `examples` appeared nowhere in the manifest. The four published names
  are regenerated byte-for-byte in size from source, and `examples/**` is now
  exported.
- **A smoke check opens every one of them** and asserts it carries a real
  `EMStudio::Analysis`. These are the first thing a new user double-clicks and
  were the one shipped artifact with no regression net; a document that opens
  empty reads as "this workbench is broken" before anything has been run.

### Changed — the export is one command again
The three post-export hand edits are gone. They had grown to 12 gate names, 4
command ids and 3 dialog checks, and every export left the free tree's tier
audit RED until someone remembered all of it.
- **`commands.py` is stripped on the way out.** A command id lives in five
  places, and leaving any behind puts a menu entry in the free workbench for a
  feature it does not have — the built tree was logging `Cannot find icon:
  emstudio_matching.svg` for exactly that reason. Now zero such warnings. A
  renamed id fails the export rather than shipping a half-stripped file.
- **`run_battery.py`'s tiers are stripped from `exclude_tests`**, not from a
  second hand-maintained list — the two must agree, so one is computed from the
  other. Both the FAST dict and the SOLVER list forms are handled; missing the
  list form is what left four names behind on the first attempt.
- **The three Pro `gui_smoke` checks now self-skip** on ImportError, the pattern
  already proven by the §3 check. A denied module must never need code surgery
  in the free repo to keep its tests green.
- **`tests/run_pro_freecad.sh` takes `EMSTUDIO_TREE`**, so "verify every export
  under FreeCAD, not just python3" is one command against a built tree.

### Validation
- The BUILT free tree, verified as a product rather than as a file list: its own
  battery **16 ok / 0 failed**, `smoke.py` under FreeCAD PASSED including the GUI
  registration contract, `gui_smoke.py` exit 0 with **zero missing-icon
  warnings**. Pro side unchanged: assistant 131/131, FAST battery 23/23.

## [0.73.0] — 2026-07-30 — §3 A6: the adversarial review, and §3 is CLOSED

The four-dimension review with per-finding refutation (29 agents: correctness,
safety/tier, honesty of claims, test quality). 24 findings went to refutation,
**17 survived, 7 were refuted, 10 distinct after dedup** — the Yagi unit error
was found independently three times. Zero high-severity findings survived: every
"high" was revised down because §3 is Pro-only, off by default, and behind an
explicit modal confirmation.

### Fixed — the assistant was measuring over unordered sets
- **Front-to-back was not a front-to-back ratio.** It searched
  `(theta + 180) % 360` inside the peak's own phi cut, but the true antipode is
  `(180 - theta, phi + 180)` — a different phi COLUMN. Every grid the workbench
  emits stops at theta 180, so the search clamped to the last theta sample: a
  real over-ground dipole run through nec2c reported **68.2 dB against a
  −60 dBi null**. It now measures the true antipode, and where that direction is
  not sampled — which is every over-ground run — it reports **nothing** rather
  than quoting the grid edge.
- **HPBW measured lobe SEPARATION, not lobe width.** `max(half) - min(half)`
  over a non-contiguous set: a horizontal dipole one wavelength up read **50°
  for a 10° lobe**. Now the contiguous run containing the peak. This inverts the
  handoff's "coarse-grid lower bound" framing — it was an unbounded
  *over*statement on any multi-lobe cut.
- **10 dB bandwidth merged disjoint bands.** First-to-last sub-threshold sample
  with no contiguity test: the shipped LPDA template's own default sweep
  reported **"200–600 MHz (100 %)" with a −8.61 dB point inside the claim**. Now
  the contiguous run containing the best match. The acceptance line is one
  constant (`interpret.BW_ACCEPT_DB`) because it lived in three places and
  moving one changed nothing.

### Fixed — the assistant built the wrong antenna
- **A silent dBi→dBd relabel.** `gain_dbi` was mapped straight onto
  `makeYagi(gain_dbd=…)`: "12 dBi at 435 MHz" built a **2.2 λ boom / 12 elements
  / 14.40 dBi** where 12 dBi = 9.85 dBd means 1.2 λ / 6 elements — 0.83 m became
  1.52 m. Worse, `recommend_element` converted the identical argument correctly,
  and the dock re-offers tools so the model chains recommend→build: **the
  assistant could state one boom length and build another in one conversation.**
  The registry gained a converter slot so adding a parameter forces the units
  question at the point of declaration.
- **An LPDA's band could not be expressed.** Both `f_lo_hz` and `f_hi_hz` were
  mapped from the single `frequency_hz` key, making `f_lo == f_hi` and turning
  every supplied frequency into a guaranteed failure; the only LPDA that worked
  was one where the model named no frequency at all. `f_lo_hz`/`f_hi_hz` are now
  in the schema and `gain_dbi` is forwarded instead of silently dropped. A lone
  `frequency_hz` still does NOT pick a band — that would replace a loud refusal
  with a quiet wrong answer.

### Fixed — honesty and robustness
- `llm.available()` and `preflight()` promise they never raise, and both raised
  on a scheme-less endpoint (`localhost/v1`) because `Request()` was built
  outside the try. Guarded before the request, with its own error rather than
  the misleading "unparseable JSON".
- `plausibility.RANGES` was missing `f_lo_hz`/`f_hi_hz` — the band twin of the
  gemma4 unit error passed cleanly and reached the picker as 108 Hz / band SLF.
- The dock discarded `notes` on an empty model answer, so a **confirmed document
  mutation was reported as nothing** — an invitation to build it twice.
- `interpret_results` told users to "run a solver first" **after a successful
  solve**, because nothing attaches results to the document object. It now says
  results are not persisted and points at the Results dialog.
- Docstrings corrected where they overstated: `facts_block` is not what the model
  receives (it has no shipped caller), `summarise()` is not a no-model fallback,
  the tool surface does contain a `getattr` (the property is that no
  MODEL-supplied string becomes code), and "the same makeX() the toolbar uses"
  is not literally true — there is no toolbar button for yagi or lpda.

### Fixed — three gate checks that could not fail
- Bandwidth was asserted as `is not None` plus a re-derivation using the
  implementation's own formula: moving the acceptance line −10 → −6 dB kept the
  gate green while the number shown to the user went 5.57 % → 9.76 %. Now pinned
  to the closed form (5.657 % ± one sample spacing) plus a dual-band fixture.
- `db_at_target` was asserted by key presence: replacing it with the dip value —
  the exact bug the code comment warns about — survived. Now pinned by value AND
  by being ≥20 dB above the dip, which is the clause that distinguishes them.
- The confirmed-mutation path had **no test anywhere**. Deleting
  `doc.openTransaction()` means one Ctrl+Z destroys the user's own pre-existing
  object while leaving the assistant's behind — real data loss — and the battery
  still reported 23 ok. Now gated in gui_smoke, which is the only tier that can
  reach it (the FAST tier is python3-only and importing FreeCAD raises there).

### Added — gate checks
Assistant gate **111 → 131 checks**, plus four new FreeCAD-tier checks in
gui_smoke: the transaction/undo contract, a DECLINED action changing nothing
(dropping the confirmation branch had left both the battery and gui_smoke
green), actions still reported on an empty answer, and the honest
`interpret_results` message. Retrieval floors were tightened from bounds that
could not fail (`len(corpus) > 20` survived losing 89 % of the corpus; the
budget check asserted an EMPTY block was under 900 chars). Ranking quality is
now pinned against a synthetic corpus rather than a shipped doc heading, so
documentation edits do not break the gate. **16 mutations applied across the
slice, all caught.**

### Validation
- Assistant gate 131/131, FAST battery 23/23, smoke ×3, offscreen gui_smoke ×2.
- Verified counts, measured not quoted: corpus **189 chunks** from 5 files (the
  docs said 188), 57 gate files + the runner, 38 GUI commands, FAST tier 23.

### Known / deliberately not done
- **`_interpret_results` is dead in the shipped app** — nothing sets
  `obj.Proxy.result`, so the tool cannot read a solve. AJ's call was to make the
  message honest now and treat persistence as its own decision. The three
  measurement fixes above had to land first regardless.
- **`facts_block` is not wired** into what the model receives (it gets
  `json.dumps(result)[:4000]`). Wiring it changes what every model sees and
  needs its own gate on the shipped content.
- 20 lower-ranked findings were never refutation-tested (per-dimension cap of
  6): the retrieval tokenizer degrading recall, a stale agentic tooltip after a
  capability refresh, and `context_block` citing more sources than it sends.

## [0.72.0] — 2026-07-30 — 3-D result overlays: gated, registered, and reachable from the designers

The VTU overlay path (results as objects in FreeCAD's own 3-D view) shipped in an
earlier release **with no validation gate at all** and was reachable only from
the Results and Magnetics dialogs. This closes both gaps and fixes a resonance
read-out that could put fabricated numbers in a shipped PDF.

### Added
- **`tests/validation/pattern_vtu.py` — 27 checks, the first gate for
  `emstudio/post/vtk_out.py`.** The balloon, the wire-current polyline and the
  near-field plane were user-facing and ungated. The two checks that matter most
  are not the shapes: the radius must follow the gain law at **every** point (a
  balloon that ignored its own scalar field would still render as a plausible
  blob), and the geometry must be **registered** — an overlay centred on the
  origin when the antenna is elsewhere is a picture that looks right and is
  wrong. Our own VTU parser reads our own writer's output back as a
  cross-check. Mutation-tested seven ways, all caught.
- **`vtk_out.auto_radius_mm(extent_mm)`** — sizes a balloon against the geometry
  it sits beside. The fixed 100 mm is right for a patch and invisible inside a
  450 mm eight-element array.
- **`vtk_out.write_pattern_vtu(..., center_mm=...)`** — phase-centre
  registration. Defaults to the origin, which is where NEC2 patterns belong.
- **`vtk_out.show_pattern(...)`** — write-and-show in one call, so a dialog
  needs no overlay logic of its own. This is what keeps the tier split clean:
  the builder is free-side, only the wiring is Pro.
- **"Show pattern in 3-D view" in the Element Designer (free) and the Array
  Designer (Pro).** Enabled only once a Verify has actually produced a far
  field; the predicted array factor is not a pattern, and offering to draw it
  would show a balloon the solver never computed. Both are gated in gui_smoke,
  including that pressing the button early adds no object.

### Fixed
- **`SweepResult.resonances()` on a purely resistive load reported one
  "resonance" per sample** — 400 of them on a 401-point sweep, because every
  `Im(Z)` is exactly 0. `pdf_report` printed the first three into the report
  summary table, so a flat load produced **three fabricated resonances in a
  document the user hands to someone else**. A flat sweep now returns `[]`, and
  a run of consecutive exact zeros collapses to ONE crossing at its midpoint.
  The flat test is relative to the resistance, so a 1e-12 Ω residue on a 70 Ω
  feed still reads as flat. Five checks in `report_pdf.py`, mutation-tested
  three ways. `interpret.py` keeps its own guard as belt-and-braces.
- The Element Designer **discarded its verify result** — it built a text message
  and dropped the object. Retained now, which is what let the 3-D button exist.

### Decisions
- **`resonances()` fixed at the source, not per caller** (AJ, 2026-07-30). Two
  copies of the same guard would have let the next caller reintroduce the bug.
- **Caller-supplied function calling in CentralBrain's `/v1` stays UNGATED**
  (AJ, 2026-07-30). It relays a schema and returns `tool_calls` verbatim — the
  server executes nothing, so it is protocol compatibility, not a capability.
  Server-side MCP execution remains gated by `_mcp_licensed()`. Gating it would
  have coupled EMStudio Pro's agentic mode to CentralBrain's licence.
- **Overlay tier: builder free, array wiring Pro** (AJ, 2026-07-30). `vtk_out`
  already shipped free and single-element patterns are §1.
- **`rfdf_dialog` deliberately gets NO 3-D button** — it has no far field at
  all. Bearing curves and manifolds are not a radiation solid.

### Validation
- FAST battery **23 ok / 0 failed** in 44.3 s. smoke green ×3 (python3,
  freecadcmd 0.21.2, the Pro tree under 1.1.1); offscreen gui_smoke green on
  0.21.2 and on the Pro tree under 1.1.1. Free tree BUILT and grepped — the new
  gate exports and runs there, no new leak.
- 58 files under `tests/validation/` (57 gates + the runner), 38 GUI commands.

### Known
- The export post-steps are **still manual**, and the strip list has grown to 11
  Pro gate names in `run_battery.py` plus the matching/array/rfdf/assistant
  checks in `gui_smoke.py` and four command ids in `commands.py`. Every export
  leaves the free battery's tier audit failing until that is done by hand.
  Automating it in `export_free.py` is overdue.
- The openEMS runner does not record the NF2FF phase centre — the writer
  computes it and discards it — so dialogs pass a geometry-derived centre
  instead of the number the far field is actually referenced to. Persisting it
  is the correct fix and is not done here.

## [0.71.0] — 2026-07-27 — §7 System Designer S7: the System group, and the cumulative system report

Completes §7. Slices S1-S7 are done; the epic is closed.

### Added
- **A `System` command group.** Commands are now grouped by the question being
  asked: **Tools** designs ONE thing (element, cable, small antenna, link,
  coverage), **System** designs a system of them. The group spans the tier
  boundary deliberately — the free workbench gets the isolation matrix and
  co-site calculator, and EMStudio Pro adds matching, arrays and RFDF to the
  SAME group through the extension point, so a Pro user sees one coherent
  System menu rather than two disconnected ones.
- **`pdf_report.system_report()`** — the cumulative system deliverable. It
  **does not recompute anything**: each caller hands in a finished section, and
  the report renders it. That is deliberate — a system report that re-derived
  its own numbers could disagree with the dialog the user just read them from,
  and the user would have no way to tell which was right. Partial systems still
  produce a document (unknown keys are skipped, empty sections are labelled),
  but an EMPTY section list is refused: a system report with nothing in it
  looks like a complete design.
- Two gate checks for it, including the empty-list refusal and a section whose
  field key is absent.

### Validation
- Report gate green including the two new checks; smoke green on python3 and
  0.21.2; gui_smoke 37 commands green.

## [0.70.0] — 2026-07-27 — §7 System Designer S6 COMPLETE: RF direction finding

The RFDF dialog lands, completing slice S6 (its engine, digit gate and live
manifold gate shipped in 0.69.0). §7 is now S1-S6 done, S7 remaining.

### Added
- **RF Direction Finding dialog** (`emstudio/ui/rfdf_dialog.py`, command 37,
  Tools group) — four technique pages on one pinned bearing convention
  (compass azimuth, 0° = +Y, clockwise):
  - **Watson-Watt / Adcock** — the honest aperture ladder (ideal ≤ λ/8,
    small-aperture class < 0.2, hard ceiling λ/2) with the octantal spacing
    error **computed** from the exact crossed-pair response, and plotted
    against true bearing;
  - **Phase interferometer** — the λ/2 unambiguous limit, ambiguity count and
    lobe spacing per baseline, the **3.3σ patent criterion** on the long/short
    ratio (refused when too large), the σ_θ = λσ_Δφ/(2πd·cosθ) mapping plotted
    across scan angle, and the CRLB;
  - **Pseudo-Doppler** — ring sizing against spatial Nyquist, with the
    **"λ/3" rule stated where it actually belongs** (the ring's element
    spacing, not a Watson-Watt aperture — a common conflation), plus the
    modulation index and the demodulated tone;
  - **Correlative interferometer** — manifold conditioning and the degeneracy
    verdict, with **Verify** building the manifold LIVE from one NEC2
    far-field run per element and reporting what assuming ideal isotropic
    elements actually costs in bearing.
- **`rfdf.manifold_from_nec2()`** and **`rfdf.ring_positions()`** — the live
  manifold chain is now **engine code**, not gate code.

### Changed
- `tests/validation/rfdf_nec2.py` now calls the shipped
  `manifold_from_nec2()` for the shorted-neighbour case instead of its own
  copy of the chain. A gate that reimplements what it tests proves only that
  it agrees with itself. Same 12 checks, identical measured numbers.
- **CLAUDE.md documents a SPLIT INSTALL** (AJ's call): the 0.21.2 user dir
  keeps the dev symlink (live edits, gui_smoke), while the 1.1 user dir is
  left **empty on purpose** so its Add-on Manager can install EMStudio from a
  custom repository — the two FreeCADs use separate user directories, so
  development and the real distribution flow run side by side.

### Added — docs
- **`docs/ADDON_PUBLISHING.md`** — how EMStudio reaches the Add-on Manager,
  and a correction: the roadmap's "PR to FreeCAD/Addons" was **stale on two
  counts**. `FreeCAD/FreeCAD-addons` is legacy (FreeCAD < 1.0 only), and the
  current index at `FreeCAD/Addons` takes an **issue** ("Addon - Addition"),
  not a pull request. Includes the pre-submission checklist — the repo still
  needs the `freecad` and `addon` GitHub topics and a release tag, both
  outward-facing and left for AJ — and a draft submission.

### Validation
- gui_smoke **28 checks / 37 commands** green on FreeCAD 0.21.2 **and** the
  1.1.1 AppImage. The new RFDF check asserts behaviour, not just construction:
  λ/8 reads "ideal" and λ/2 reads "UNUSABLE"; a 4-ring at R = λ/2 flags
  DEGENERATE while a 5-ring does not; an 80:1 baseline ratio at σ = 20° is
  refused; Verify is enabled only on the page that has a live chain.
- smoke green on python3 + 0.21.2; FAST battery 20/20; `rfdf_nec2` 12/12 live.

## [0.69.0] — 2026-07-27 — Deployable build: About & Legal in-app, brand protection, a real icon set

The release that makes EMStudio fit to hand to someone. Three user-facing
changes — an in-app identity and legal notice, honest "under development"
signalling, and 38 purpose-drawn toolbar icons replacing five generic ones —
plus the §7 S6 correlative-DF manifold proven live on NEC2.

**Note on numbering:** §7 S6 was scheduled to ship as 0.69.0. Its engine, both
gates and the live manifold proof are here; the **RFDF dialog is not**, so S6
completes at 0.70.0 and this number went to the deploy work instead.

### Added
- **In-app About and Legal notice** — `EMStudio → Help → About EMStudio` and
  `→ Legal notice & disclaimer` (`emstudio/ui/about_dialog.py`, commands 35
  and 36). Both are always enabled, with no document open and no solver
  installed: a user must be able to reach the disclaimer from a cold start.
  About carries the version, development status, what the workbench is, how
  results are checked, the solver backends **with their own licences**, credits
  and the brand notice.
- **Once-per-installed-version first-run notice** on workbench activation —
  intended use, development status, the duty to verify, no-liability and the
  safety exclusion. Keyed on the version string, so it reappears after an
  upgrade and the terms travel with whatever was just installed. Non-modal, so
  it can never block activation.
- **Console banner on every activation** naming the version, the
  educational/hobbyist/experimental scope and the under-development status.
- **[TRADEMARK](TRADEMARK.md)** — full brand reservation. The code is
  LGPL; **EMStudio**, **AJJ³**, the logo/icon set and ajj3.us are not. Says
  plainly what needs no permission (use, nominative reference, unmodified
  redistribution) and what requires renaming (any modified redistribution),
  plus no-endorsement and third-party-marks sections. Flagged as a to-do in
  `docs/BUSINESS_MODEL.md` since the business-model pass; now written.
- **38 purpose-drawn SVG icons** — one per command, replacing a set of five
  generic glyphs shared across 34 commands. Drawn to a measured spec:
  content spans ≥54 of the 64-unit canvas (was ~44), primary strokes 5 units,
  and **no shape depends on the near-black ink** — rendered through FreeCAD's
  own Qt at 16/24/32 px on both themes, the old `#1a1a2e` structure
  *disappeared* on the dark theme (the port icon lost both pads, the workbench
  icon lost its mast).
- **§7 S6 live manifold gate** (`tests/validation/rfdf_nec2.py`, 12 checks) —
  the empty registered placeholder is now a real gate. Headline: a manifold
  built from five single-excitation NEC2 transmit runs **decodes a genuine
  receive simulation** (incident plane wave, short-circuit feed currents) with
  **0.00° bearing error and correlation 1.000000** — the chain is proven
  against physics, not against itself. Also pins, live: the exp(+j k p·û)
  phase convention (the conjugate hypothesis refuted 0.74 vs 0.19); NEC's
  `EX 1` angles as the **arrival** direction (the propagation reading is
  exactly 180° wrong); mutual coupling costing the ideal-isotropic assumption
  **1.78° worst / 1.24° rms**; the parabolic peak fit recovering off-grid
  bearings to 0.005° where the raw grid pick is out by 2.50°; and that a
  manifold belongs to the array **and its terminations** (shorted vs
  50 Ω-loaded columns correlate 0.946).
- **Four `parse_radiation_complex` checks in the FAST tier**
  (`system_rfdf.py`, now 37 checks) on a synthetic nec2c fixture — the
  function shipped in the S6 WIP commit with **zero** coverage.

### Fixed
- **`parse_radiation_complex` never terminated the pattern table.** nec2c's
  trailer line `DATA CARD No: 4 EN 0 0 0 0 0.00000E+00 …` yields 11 numeric
  tokens whose first two (4.0, 0.0) sit inside the theta/phi windows, so a
  spurious **all-zero row at theta = <card number>** was appended. On a
  single-theta azimuth cut that row sorted *first*, every manifold column came
  out all-zero, and `manifold_from_patterns` refused the lot. The sibling
  `parse_radiation_patterns` already carried the blank-line guard; the S6
  addition had dropped it. Found by writing the live gate.

### Changed
- Intended use is now stated first, everywhere: `DISCLAIMER.md` gains a §0
  (educational / hobbyist / experimental, and under active development) and a
  §10 (names and branding); `README.md`, `ABOUT.md` and every generated PDF /
  spec / BOM footer carry the same wording. All of it is composed from
  `emstudio/legal.py`, which is the single source of truth — the dialogs,
  report footers and markdown cannot drift apart.
- The degeneracy gate now pins the **failure mode** rather than an error rate.
  A noiseless decode does *not* expose a degenerate manifold (an exact
  measurement still picks the true one of a tied pair). Under a small 0.2 rad
  phase perturbation the degenerate 4-element ring **reverses — 180° worst
  error** — while the 5-element ring degrades gracefully at 3.7°. Measured
  across a noise sweep; the first version of this check compared gross-error
  *rates* and separated them by only 5 points.

### Validation
- smoke green on python3 and FreeCAD 0.21.2; gui_smoke **26 checks / 36
  commands** green, including a new About/Legal check that asserts the
  *rendered widget text* carries the intended-use, liability and brand
  wording — a silent regression there is a legal problem, not a cosmetic one.
- FAST battery 20/20; `rfdf_nec2` 12/12 live; `system_rfdf` 37/37.
- The new parser checks were mutation-tested: removing the table-termination
  guard fails 4 checks.

## [0.68.0] — 2026-07-26 — §7 System Designer S5: tapers, scan read-outs, 2-D arrays

The fifth §7 slice: amplitude tapers on the S4 drive chain, scan-behavior
read-outs, and 2-D array factors. Live-proven on NEC2: an 8-element
Dolph-Chebyshev ULA steered 20° off broadside lands its beam at exactly the
commanded angle and reproduces the **−26.02 dB Chebyshev floor to 0.04 dB**
(measured −26.06/−26.28/−26.21/−26.06) against the uniform control's
−12.7 dB — **13.4 dB of live suppression for 0.58 dB of peak gain.**

### Added
- **Taper synthesis** (`emstudio/system/tapers.py`):
  - **binomial** (Pascal rows) — zero INTERIOR sidelobes at every spacing
    (the classic "for d ≤ λ/2" caveat is imprecise: what grows above λ/2 is
    an end-fire shoulder, −40.8 dB at 0.6λ → 0 dB at 1.0λ), with the
    dynamic-range impracticality flagged (70:1 at N=9);
  - **Dolph-Chebyshev** by exact Schelkunoff root placement — N=10 R0=20
    reproduces the two-method-verified set 1 : 1.357047 : 1.970907 :
    2.482990 : 2.774537 with a flat −26.0206 dB floor, plus
    `d_max_over_lambda` (the design floor survives to d = 0.873 λ and is
    violated at the visible-region edge above). The API takes **either**
    `r0` (voltage ratio) or `sll_db` — they are DIFFERENT designs in the
    last digits, and both conventions are gated;
  - **Taylor n̄** by pattern-ZERO placement (Orfanidis `taylornb`) — chosen
    over aperture sampling, which lands 4–7 dB below design; zero-placed
    tracks the line source (N=33: −20.59/−20.26/−20.09 vs line-source
    −20.63/−20.29/−20.12 for n̄ = 3/5/8). Realized SLL ≠ design BY DESIGN —
    property-gated, per the de-risk's refutation of digit-gating;
  - `taper_metrics` — exact directivity/HPBW, realized SLL of the actual
    drive, aperture efficiency, dynamic range.
- **Scan read-outs**: 1/cos beam broadening (refuses end-fire), the exact
  two-arccos scanned HPBW (cross-checked against the S4 numeric-exact
  machinery to 0.006°), and `scan_loss_db` with the cos^q element exponent
  **exposed** — q is a modeling convention, not physics.
- **2-D array factors**: planar rectangular (direct double sum; separability
  onto two linear AFs gated to machine precision against an independent
  recompute) and the exact circular-ring sum with cophasal steering (the
  steered value equals Σ|I| exactly — gated to 1e-9).
- **Array Designer taper picker**: Uniform / Binomial / Dolph (SLL spin) /
  Taylor (SLL + n̄ spins) composing multiplicatively with the S4 named
  distributions; taper-efficiency and dynamic-range read-outs; a Dolph
  beyond-d_max warning; the cardioid locks the taper (its amplitudes ARE the
  distribution). **Export pattern CSV** saves the achieved far field in the
  format the §6 coverage tools load as an antenna pattern.
- **Validation gates**: `tests/validation/system_tapers.py` (FAST, 30
  checks, mutation-tested 12/12 — the wrong forms are kept as traps:
  binomial's exact 3.6571 vs the printed 3.958, Dolph's exact 2.7745 center
  vs Balanis's rounded 2.798, and a pin that FAILS any implementation faking
  "Taylor SLL == design") and `tests/validation/array_taper_nec2.py`
  (SOLVER: the live Dolph-vs-uniform steered ULA, with sidelobes measured at
  actual lobe maxima in γ-space — a φ-space search finds the beam's own ±φ
  mirror at 0 dB, and an angular exclusion window around the beam clips its
  own skirt and reports that as the floor).

### Fixed (adversarial review — 24 findings raised, 24 confirmed, all fixed)
- **Taper efficiency was computed on the STEERED currents** with the
  coherent-sum numerator |ΣI|², so any scanned or end-fire drive with a taper
  displayed nonsense in the Array Designer — a Dolph-tapered end-fire array
  read **"−120.00 dB gain cost"**. Taper efficiency is a property of the
  amplitude distribution: the numerator is now (Σ|I|)², verified against the
  ground truth D_tapered/D_uniform (0.8925 at every steering).
- **`taper_metrics` raised out of the dialog's read-out path.** It guarded the
  sidelobe lookup but not the beamwidth, and `hpbw_exact_deg` raises for the
  same too-flat patterns (47 reachable N/spacing/taper combinations, including
  the default 4-element binomial at 0.1 λ). Both metrics now degrade to
  ``None``, and the dialog's metrics block is guarded — an unavailable number
  can no longer abort the Qt slot and strand the pane on the *previous*
  array's figures.
- **The live gate measured the main-beam skirt, not the sidelobe floor.** A
  ±25° exclusion window around the steered beam clipped its own skirt and
  reported −24.3 dB, which the gate then explained with a fabricated "real
  elements and coupling cost ~1.7 dB". Measuring at actual lobe maxima shows
  the truth is better: **−26.06/−26.28/−26.21/−26.06 dB against the analytic
  −26.02** — the taper does on coupled dipoles what it does on paper.
- **Export pattern CSV stayed armed after the design changed**, so editing N,
  spacing or the taper and exporting silently handed the §6 coverage tools the
  *previous* array's far field. Any design edit now clears the Verify result
  and disarms the button.
- **Dolph/Taylor root synthesis returned garbage past ~55 elements** —
  `np.poly` loses precision on many unit-circle roots and the final `abs()`
  actively masked the sign-flipped result. Both now verify symmetry and
  positivity and refuse. Also: `binomial_taper` overflowed silently past
  n ≈ 1030 (now capped at 64), `circular_array_factor` silently ignored
  `steer_phi_deg` without `steer_theta_deg` (now refused), the SLL/n̄ spins
  were editable while the taper was Uniform, and the scanned-HPBW guard blamed
  "near end-fire" for an array that was merely too short.
- **Gate gaps closed** (`system_tapers` 30 → 38 checks): the efficiency
  numerator, `sll_db`, planar `alpha_x`/`alpha_y` steering, the circular
  `currents` argument, the Taylor revert-boundary (a `k < n̄−1` off-by-one
  moved the currents 4.3 % while the realized-level pins moved 0.04 dB — now
  pinned by NULL PLACEMENT), and the np.poly conditioning guard all had zero
  failing coverage. `gui_smoke` never touched the SLL/n̄ spinboxes, so a
  hardcoded value would have passed. Re-mutation-tested: 10/10 caught.

## [0.67.0] — 2026-07-26 — §7 System Designer S4: multi-excitation + array drive

The fourth §7 slice: NEC2 multi-excitation and the phased-array drive chain.
The pinned §7 design rule is now enforced end-to-end — arrays specify element
CURRENTS, NEC2 EX cards drive VOLTAGES, so the chain is mutual-impedance
matrix (the shipped §5 isolation machinery) → V = Z·I → ONE multi-EX verify
run. Measured on the shipped pair geometry: cardioid front-to-back **29.6 dB**
via the current solve vs **3.4 dB** for the naive equal-voltage drive — the
26 dB that justifies the slice. De-risked by a 6-agent recon + 3-agent
independent anchor recompute (12 Phase-C corrections banked in the anchors
doc §5), then hardened by a 4-dimension adversarial review.

### Added
- **NEC2 multi-excitation** (`solvers/nec2/writer.py`): one EX card per
  excited port in PortNumber order via `build_wire_model_multi()`. A
  single-port unity-drive analysis produces a **byte-identical** historic deck
  (the frozen-deck gate compares text). Refused outright: a 0 V excited port
  (nec2c silently rewrites a zero-volt EX card to 1 V — verified live), two
  ports on one wire edge, and duplicate edge references under multi-excitation
  (the Z-extraction path dedupes; the decks must agree on GW numbering).
- **`Amplitude` / `PhaseDeg` on `EMLumpedPort`** — drive voltage per port,
  added in `_ensure_properties` so documents saved before v0.67.0 upgrade on
  load; defaults reproduce the historic unity drive. Exact 90° phases snap
  the cosine float noise to a clean 0 in the deck.
- **`parser.parse_port_impedances()`** — every port row of every ANTENNA
  INPUT PARAMETERS block (a multi-EX run prints one per excited port), keyed
  by TAG because the printed SEG column is GLOBAL while EX cards address
  tag + local segment. `parse_output()` is untouched: six shipped gates
  depend on its first-row-only contract.
- **The array drive engine** (`emstudio/system/array_system.py`):
  - analytic tier — ULA array factor, steering (broadside / end-fire both
    ways / Hansen-Woodyard `−(kd + 2.94/N)` / scanned), **EXACT directivity**
    (visible-region numeric peak over the closed double-sum average — the
    `|Σaₙ|²` shortcut is 81× wrong for a 45°-scanned array), exact numeric
    HPBW, grating-lobe guard, first-sidelobe level, the induced-EMF mutual
    impedance of parallel λ/2 dipoles, and pattern multiplication onto a
    measured element pattern;
  - live tier — `drive_array()`: mutual-Z at the design frequency (passed
    explicitly; the isolation default is the sweep stop), wire-direction
    sign normalization (an element drawn upside-down otherwise radiates
    ENDFIRE with every isolation metric looking fine), `V = Z·(s∘I)`, one
    multi-EX deck built from the SAME wire model as the Z-extraction decks
    (mismatched segmentation caps a broadside null at −47 dB) with a GW-line
    tripwire, achieved-vs-target currents, per-port active impedance and
    power split with negative-power warnings, and the far field PINNED at
    the design frequency (an array is unmatched by definition — min-S11
    frequency selection is meaningless).
  - `solve_drive()` warns on a NEGATIVE driving-point resistance
    (superdirective drive — no passive splitter/phaser can realise it).
- **Array Designer dialog** (`emstudio/ui/array_dialog.py`, command
  `EMStudio_ArrayDesigner`, 33→34): linear array of parallel dipoles with
  NAMED drive distributions (broadside · end-fire · Hansen-Woodyard · scanned
  · cardioid pair), the derived per-element target-current table, predicted
  exact-directivity / HPBW / sidelobe / grating-lobe read-outs, and a live
  **Verify** — transient N-dipole document, N+1 NEC2 runs off-thread,
  achieved-vs-predicted azimuth cut overlay plus the drive table (EX
  voltages, active impedances, per-element power). Per-element tapers
  (binomial / Dolph-Chebyshev / Taylor n̄) are the S5 slice.
- **Validation gates** (both wired into the battery tiers):
  `tests/validation/system_arrays.py` (FAST) pins the S4 de-risk's CORRECTED
  Phase-C anchors — HW directivity 17.9565 (not the printed 17.89), end-fire
  HPBW 69.419° exact / 69.249° closed-form (the flawed small-angle form's
  48.22° is gated as a trap — off by exactly √2), first SLL −12.966 dB at
  N=10, mutual-Z at six spacings with the d→0 j42.139-not-j42.211 trap —
  plus the drive-solve identities and 12 input guards. Mutation-tested: 10
  deliberate engine breakages, 10 caught. `tests/validation/array_nec2.py`
  (SOLVER) runs the live chain: Z pinned to the digit, currents at the 1e-4
  print floor, NEC-vs-analytic AF to 0.03 dB, the λ/2 axis null at
  −82.05 dBi RAW (88 dB contrast, read from the .out because FarFieldResult
  clips at −60), the wire-direction trap, cardioid 29.57 vs 3.35 dB, and
  reciprocity as a RELATIVE bound (an absolute 1e-6 only ever passes by
  mirror symmetry).

### Fixed
- **`system/network.py` silently truncated N-port matrices**: every 2-port
  conversion read only the top-left 2×2 of whatever it was given, so a 3-port
  Z produced plausible, wrong S-parameters. `_unpack` now refuses non-2×2
  input (N-port conversions live in `cosite.isolation.z_to_s`).

### Fixed (adversarial review — 25 findings raised, 24 confirmed, all fixed)
- **The Array Designer's cardioid read-outs were wrong away from λ/4.** The
  quadrature pair is only a cardioid at d = λ/4, but the dialog printed "beam
  toward the lagging element, null behind" and a broadside grating limit of
  1.0 λ at *every* spacing — including its own 0.5 λ default, where the
  front-to-back ratio is actually 0 dB and the beam sits 60° off the axis.
  The note is now spacing-aware (it states the true beam angle and the lost
  null), and the cardioid's grating limit is its real 0.75 λ.
- **The first-sidelobe read-out ignored the steering**, reporting the
  broadside table for every distribution — flattering a Hansen-Woodyard array
  by 3.4 dB (−12.97 shown vs −9.61 dB real). New `first_sidelobe_of()`
  computes it from the actual currents; `first_sidelobe_db()` keeps the
  broadside-table contract.
- **The Array Designer's wire-radius control was silently ignored** — every
  Verify ran on 1 mm wires regardless of the value shown, so the mutual-Z,
  drive voltages, active impedances and powers were all for the wrong
  conductor.
- **A grating lobe exactly at the visible-region edge read as "lobe-free"**
  (end-fire at the default 0.5 λ, broadside at 1.0 λ) — now reported as its
  own case rather than by an inequality that excluded the boundary.
- **A very short array blanked the whole predicted panel.** With no 3 dB
  crossing the HPBW raises, which discarded the directivity, sidelobe and
  grating read-outs too; each line is now computed independently.
- **`_port_drive` accepted a non-finite drive** — NaN slips past the
  zero-volt guard, and nec2c parses `nan` as 0 V and then silently rewrites
  it to 1 V, which is exactly what that guard exists to prevent. Its
  quadrature float-noise snap also used the signed amplitude, so it never
  fired for a negative (180°-equivalent) amplitude.
- **`drive_array` validated its arguments after the N solver runs** and
  accepted `f_hz <= 0`, on which nec2c spins forever — a bad call could burn
  every run's 1200 s timeout. All argument checks are now front-loaded, per
  the `matching.py` refuse-early contract.
- **The GW-consistency tripwire silently disabled itself** when the
  Z-extraction deck was missing, instead of refusing — the module documents
  that tripwire as its defense against a segmentation mismatch.
- **Gate gaps closed** (`system_arrays` 41→50 checks): the back half of the
  visible region (90–180°) was completely unpinned, so truncating the peak
  search to [0,90] passed the entire gate while breaking both dialog-reachable
  back-half beams; `endfire_back` had zero coverage anywhere (its sign is
  invisible to directivity and beamwidth, which are mirror-symmetric);
  `cond_z`, the anti-resonant voltage warning, `drive_summary_text` and the
  pre-v0.67 legacy-port fallback were all unfalsifiable. `gui_smoke` also
  carried a literally-tautological `assert … or True`. Every new check was
  mutation-tested — 10 deliberate breakages, 10 caught.

### Changed
- The drive table is plain ASCII (`|I| (A)  ph (deg)`) — it is echoed to the
  FreeCAD console, where the previous `∠`/`°` were the repo's only occurrence.

## [0.66.1] — 2026-07-26 — validation battery runner + CI + NumPy 2.0 fix

### Added
- **`tests/validation/run_battery.py`** — one command for the regression net
  that previously required typing 17 paths by hand. Default = the FAST tier
  (17 solver-free gates, ~40 s, pure python3 + numpy/scipy/matplotlib);
  `--all` adds the 31-gate SOLVER tier (nec2c/openEMS/Elmer/Palace/FastHenry,
  the pre-release battery); `--list` shows the tiers. A tier audit refuses to
  start if any `tests/validation/*.py` file is missing from both tiers, so a
  new gate cannot be silently left out. Gates whose local data is absent
  (the ITU digital maps are integral products, never bundled) SKIP with a
  printed reason instead of failing.
- **GitHub Actions CI** (`.github/workflows/ci.yml`): python3 smoke + the FAST
  battery on every push/PR, Linux runners only (free for the public repo; no
  macOS jobs by design). p452/p2001 skip in CI (no ITU maps there); they still
  run in the local battery.

### Fixed
- **The vendored ITU-R P.1546 reference implementation failed on NumPy ≥ 2.0**
  (`np.mat` was removed in the 2.0 release), breaking the P.1546 engine and
  its gate on any modern NumPy — invisible on the dev machine's 1.26.4 and
  caught by running the new battery in a clean NumPy 2.5.1 venv. The two call
  sites now use `np.asmatrix`, NumPy's documented drop-in alias; change notice
  in `emstudio/vendor/py1546/PROVENANCE.md`. Verified by replaying the
  official WP3K validation set at 0.000000 dB worst error under BOTH NumPy
  1.26.4 and 2.5.1. No other NumPy-2.0-removed API is used anywhere in the
  repo (audited).

## [0.66.0] — 2026-07-26 — §7 System Designer S3: filter + diplexer synthesis

The third §7 slice: closed-form lumped filter and diplexer synthesis on the
frozen S1 network core. Engine + digit gate only — no new GUI command (the
count stays 33), the same shape as S1. Anchors were re-verified anchors-first
by a 5-agent independent recompute before the build, then the slice was
hardened by a 4-dimension adversarial review (27 findings, 21 confirmed after
independent refutation, all fixed).

### Added
- **Filter/diplexer engine** (`emstudio/system/filters.py`): Butterworth
  g-coefficients (closed form) and Chebyshev g (recursive closed form,
  including the even-order `coth²(β/4)` termination); attenuation and minimum
  order for both; the lowpass→bandpass and lowpass→bandstop frequency
  transforms on the geometric-mean centre, so every transformed arm resonates
  exactly at the band centre; lowpass/highpass ladders; `response` through the
  S1 ABCD core; the contiguous constant-resistance diplexer (a
  singly-terminated Butterworth exact-dual pair whose composite common-port
  impedance is R0 at every frequency); the non-contiguous UVSJ band-splitting
  diplexer; and a 3-port nodal `diplexer_sparams` solver.
- **`prototype_load_ohms`** — the load an even-order Chebyshev ladder actually
  requires (`R0·g[n+1]` series-first, `R0/g[n+1]` shunt-first), and
  **`response(..., z_load=)`** to evaluate against it.
- **`chebyshev_3db_hz`** — the 3.01 dB frequency of a Chebyshev whose ripple
  band edge is `fc`, because passing a "3 dB cutoff" spec straight in as `fc`
  is the classic convention error (1.167× for n=3 at 0.5 dB ripple).
- **Validation gate** `tests/validation/system_filters.py` (35 checks, pure
  python3, seconds). Reproduces every Phase-B anchor with the §5 audit
  corrections applied: bandpass 55.5 nH / 0.0800 pF at ω0 = 2.388 GHz;
  Chebyshev T_n(2) = 196.51 → N = 5; the contiguous N6RK LP shunt C = 424.4 pF;
  the bandstop anchor digits 795.8 nH / 3.183 pF / 15.92 nH / 159.2 pF; and
  constant-R |Zin − 50| < 1e-6 Ω at every prototype order n = 1..7. Every new
  check was mutation-tested — eight deliberate breakages of the engine, eight
  caught.

### Fixed (all found by the adversarial review, before any of this shipped in a UI)
- **The singly-terminated Butterworth prototype rows n=4, 6 and 7 carried
  transcription errors** from the 5th significant figure. Regenerated as the
  exact Cauer expansion of Bₙ(s) at 50 digits; the corrected n=7 row now
  reproduces the HA8ET printed values to all five printed decimals. The wrong
  digits had degraded the documented constant-resistance property to 3.3e-3 /
  1.4e-3 / 1.6e-2 Ω — all past the gate's own 1e-3 tolerance, invisible because
  only n=3 was ever built.
- **Even-order Chebyshev ladders were built for one load and evaluated against
  another.** `chebyshev_g` returned the `coth²(β/4)` term correctly, but every
  consumer discarded it and `response` terminated both ends in Z0, misreporting
  a 0.5 dB-ripple n=4 design as **1.81 dB** (1.312 dB error).
- **Evaluating a bandstop filter at its own notch centre raised
  `ZeroDivisionError`** — the single most natural query of a notch, and an
  exact degeneracy because the transforms set L·C = 1/ω0² to the last bit.
  Ideal open/short arms are now handled in the limit: infinite rejection with
  total reflection.
- **The non-contiguous diplexer synthesized the wrong branch prototype.** Two
  independently-designed doubly-terminated ladders paralleled at a common node
  load each other (each presents |Z| ≈ R0 out of band, not an open), giving
  1.67 dB assembled loss at VSWR 3.6 — with a structural floor of ~1.69 dB
  across every cutoff pair, so it could never reach the measured builds the
  anchors cite. Branches are now synthesized from the **singly-terminated**
  prototype by default: **0.112 dB assembled at VSWR 1.38** with 34.8 dB
  isolation. `prototype="doubly"` is retained for comparison. The docstring's
  claim that per-branch loss equals the branch's own passband loss was false
  and is corrected.
- **`filters.py` validated no input at all**, against the sibling `matching.py`
  contract of refusing an impossible request. It now raises on a non-positive
  or non-integer order, non-positive ripple, an unmeetable order spec (As ≤ Ap,
  or a stopband below the ripple), swapped band edges (which silently produced
  negative L and C whose response curve is numerically identical to the correct
  filter), `bw_frac ≥ 2`, non-positive frequencies or resistances, an
  unrecognised `first` string (which silently built the dual ladder — a
  different BOM), an unknown arm topology, overlapping diplexer passbands, and
  an unknown prototype name.

### Changed
- Three anchor corrections recorded in
  `docs/upstream/system-designer-anchors.md` §5 (non-contiguous branch
  prototype; the singly-terminated table digits; the even-order Chebyshev load
  mapping). These supersede the Phase-B wording.
- `response` now documents that elements are ideal — the reported insertion
  loss is a lossless ladder's reflective loss, not a build's dissipative loss.
  A finite-Q path (the S1/S2 honesty feature) is a future addition.

## [0.65.1] — 2026-07-21 — fix: dialog crash from a Qt method-name collision

### Fixed
- **The Coverage and Multi-station dialogs crashed FreeCAD** when browsing for a
  terrain (DEM) file. Root cause was a Qt method-name collision, NOT the file
  dialog: `self.metric = QComboBox()` shadowed the inherited
  `QPaintDevice.metric()` that Qt calls on every repaint, so opening the
  file-browse dialog (which forces a repaint) tried to call the combo as a
  function → `TypeError: 'QComboBox' object is not callable` → SIGSEGV (crash in
  `QWidget::initPainter` → `QFont(QPaintDevice)` → `metric()`). Renamed the
  attribute to `self.metric_combo` in both dialogs.
- Added `tests/validation/ui_attr_collisions.py`, a static gate that fails if
  any `emstudio/ui/` widget attribute shadows an inherited Qt method name —
  gui_smoke misses this class of bug because it constructs dialogs but never
  paints them.

## [0.65.0] — 2026-07-21 — §7 System Designer S2: Matching Designer dialog + live verify

The second §7 slice puts a GUI on the S1 matching engine: the **System
Matching Designer** dialog (32→33 commands). Consumes an element as an
impedance, synthesizes a matching network, shows predicted vs achieved
performance, and exports a report. De-risked by a 5-agent reconnaissance of
the dialog/command/NEC2/PDF/gate patterns, then hardened by a 3-dimension
adversarial review whose 9 confirmed findings were all fixed.

### Added
- **System Matching Designer dialog** (`emstudio/ui/matching_dialog.py`,
  command `EMStudio_SystemMatching`): element source (typed R+jX or a live
  NEC2 sweep of a document antenna), a topology picker with a deterministic
  recommender, predicted VSWR / return-loss / insertion-loss curves, a
  component schedule with E-series (E6/E12/E24/E96) standard-value snap, a
  PDF report, and a Verify that re-sweeps the element live and plots the
  ACHIEVED match against its real Z(f).
- **Matching engine additions** (`emstudio/system/matching.py`): a
  `synthesize()` dispatcher over every topology; element-based designs for the
  distributed transformers/stub (`quarter_wave_design` / `binomial_design` /
  `single_stub_design`); `evaluate_swept` (frequency-dependent element load);
  the topology recommender (`recommend_matching` + `matching_summary_text`);
  and E-series snapping (`nearest_e_series` / `snap_to_e_series`).
- **`matching_report`** (`emstudio/report/pdf_report.py`): a two-page design
  report (summary + predicted curves + schematic + component/section schedule).
- **Gates**: the digit gate grows to 77 checks (recommender, E-series,
  dispatcher, distributed designs, swept eval); a `_system_matching_dialog`
  gui_smoke check (offscreen, both FreeCADs); a matching-report block in the
  report gate (one PDF per topology + snapped + through); and a live
  `tests/validation/system_match_nec2.py` — ingest the shipped 300 MHz dipole
  (71.9 Ω), match it to 50 Ω, and confirm the achieved VSWR (1.010 vs the bare
  antenna's 1.434).

### Fixed (from the S2 adversarial review)
- **`synthesize()` no longer discards load reactance** for the real-load-only
  topologies (pi / T / quarter-wave / binomial / hairpin) — it now RAISES on a
  reactive element instead of silently reporting a false perfect match; the
  dialog surfaces the refusal and L-match / single-stub (which absorb reactance)
  are recommended instead.
- E-series snapping now rolls over the top of a decade (9.7 → 10, not 9.1) and
  keeps the schedule's reactance consistent with the snapped component value;
  editing any primary dialog input now recomputes live; a failed synthesis
  clears the plots; and `evaluate`/`evaluate_swept` handle generators and reject
  a frequency/load length mismatch.

## [0.64.0] — 2026-07-21 — §7 System Designer S1: network core + matching engines

The first build slice of the §7 System / Sub-system Designer epic — the
linear two-port network core and the impedance-matching synthesis engine.
Engine + digit gate only (the dialog is S2); no new GUI command yet.
De-risked anchors-first (a 7-agent independent re-verification of the
Phase-A anchor set) and hardened by a 4-dimension adversarial review whose
19 confirmed findings were all fixed — including a real physics correction
to the pi/T insertion-loss model.

### Added
- **Two-port network core** (`emstudio/system/network.py`): the cascadable
  ABCD primitive with S / Z / Y conversions (real-Z0 traveling-wave S),
  series/shunt/transmission-line builders (lossless and lossy), finite-Q
  lumped elements (series-R model), input impedance, VSWR / return loss /
  mismatch loss, and both transducer and dissipation insertion loss. Every
  identity holds to machine precision (det = 1, S↔ABCD round-trip, lossless
  ⇒ unitary S, cascade associativity).
- **Impedance-matching synthesis** (`emstudio/system/matching.py`):
  - **L-match** — both lossless forms via a direct conjugate-match solve
    that handles complex terminations exactly (presents `conj(Z_source)` by
    construction); the L-network Q is fixed by the resistance ratio.
  - **pi / T-match** — chosen-loaded-Q designs decomposed through a virtual
    resistance (pi below, T above both terminations).
  - **Quarter-wave** and **binomial** (maximally-flat, ln-recursion)
    multisection transformers with honest bandwidth.
  - **Single-stub** shunt tuner (open/short, both solutions), **hairpin**
    (exact L-match) and **gamma** match (flagged empirical starting point),
    a rule-based **balun type picker** (plus the half-wave 4:1 and Guanella
    section-impedance identities), and a topology-correct finite-Q
    **insertion-loss** estimator.
- **Validation gate** `tests/validation/system_matching.py` (59 checks,
  python3): the re-verified Phase-A anchors to the digit, with the §5 audit
  corrections applied (quarter-wave `gamma_m` 8.17 % vs 9.0 %; binomial N=5
  gated against the ln-recursion row, not the doc's exact-synthesis row),
  conjugate-match-by-construction for complex terminations, and an
  end-to-end cross-check that the network dissipation equals the closed-form
  insertion loss.

### Fixed
- **pi/T insertion loss** now uses the correct sum-of-section-Q dissipation
  (`estimate_insertion_loss_db`, exact via the rebuilt lossy network); the
  single-loaded-Q closed form under-predicted pi/T loss by 20–35 % and is
  now documented as exact only for a 2-element L-section. Correction
  recorded in `docs/upstream/system-designer-anchors.md` §5.
- Edge-case hardening from the adversarial review: pi/T reject complex
  (non-pre-resonated) terminations and the `Q == Q_min` degeneracy (was a
  0 F-capacitor crash); L-match returns a single "through" for already-
  matched ports and labels form from both element kinds; single-stub emits
  both solutions when `Re(Z_L) = Z0`; and the core conversions raise clear
  `ValueError`s instead of leaking `ZeroDivisionError` on degenerate inputs.

## [0.63.0] — 2026-07-20 — §4 Watt breadth UNBLOCKED: top-loading, radial grounds, voltage-limited design

The long-blocked §4 breadth shipped the day the reference PDF arrived —
every constant verified from the PAGE IMAGES (the OCR text layer is bad)
with exact-identity cross-checks, and the whole 728-page book scanned and
triaged for everything else applicable
(`docs/upstream/watt-topload-anchors.md` + `watt-scan-map.md`).

### Added
- **Top-loading capacitance engine** (`emstudio/antenna/topload.py`): the
  classic verified set — plate hat + fringe (8.85·A_eff/h, reproduced the
  five internally-consistent Brown scale models within 0.5 % and exposed
  TWO typos in the book's own table), single horizontal/vertical wires
  with the end-effect k/k′ tables (24.16 = 2πε₀/ln10 exactly), flat-top
  of n wires with the k_n proximity table + validity flag (the n = 2
  special form matches at machine precision), inverted-L and T composites
  with the bilinear X mutual table, vertical-plane curtains, wire-to-wire
  C, an air-coax identity that cross-gates against the §2 TEM engine, the
  umbrella landmarks (max h_e at guy-insulator ratio ≈ 0.35; ratio 0.7 →
  ×8 power / ×3 bandwidth), and the Laport-trapezoid effective height
  h_e = h(1+r)/2, r = C_hat/(C_hat+C_mast).
- **Radial-ground-system estimator**
  (`emstudio/antenna/ground_system.py`): H-field zone integrals over a
  radial screen (regions ρ<h and h<ρ<λ/2π; grid surface resistance
  ∝ ρ²N⁻²f^{3/2}σ^{1/2}, bare earth √(πfµ₀/σ); 0.366 = ln10/2π and
  3.66×10⁻⁷ constants exact), with the grid-vs-earth CROSSOVER radius so
  screens are only credited where they beat earth (monotone in N, screen
  radius and σ — including the honest sea-water result), plus a
  wire-economy `optimize_radials` that reproduces the classic
  N ≈ 100-150 optimum flavor. E-field/base losses documented as not
  included (the follow-up map has the verified formulas).
- **Voltage-limited design set** (`small_antenna.voltage_limited`): the
  VLF power-capability physics — P_r = 640π⁴/c₀²·V²C²h_e²f⁴ (printed
  6.95×10⁻¹³), 3-dB bandwidth 320π³/c₀²·h_e²f⁴C/η (printed 1.11×10⁻¹³),
  P·b product, shunt-ΔC effects (h_e and antenna-only bandwidth shrink
  by C/(C+ΔC); resonated P_r unchanged), f<f_r/2 honesty warning — all
  coefficients derived exactly and pinned against the printed
  conventions.
- **Efficiency ladder** (`small_antenna.efficiency_ladder`): the
  canonical η_a / η_as / η_ts chain over R_r + R_sd + R_c + R_g (+ coil
  + transmitter), the Q(η=1)/bandwidth floor pair, and a plausibility
  warning (real VLF systems run ~10-70 %); gated against two anonymized
  measured (h_e, f) → R_r pairs. **Experimental h_e utility**
  (`effective_height_from_field`): the standard field-measurement
  determination, exact inverse of the 300·√P/d field identity.
- **Small-Antenna Designer "Top loading & ground" tab**: hat type
  (flat-top/T/inverted-L/plate), radial screen (N, radius, four earth
  presets), voltage limit → C, trapezoid h_e, R_r, R_g (vs bare earth),
  efficiency, voltage-limited P_r/bandwidth, with every validity warning
  surfaced.

### Validation
- `tests/validation/small_antenna.py` grows ~45 checks across four §4
  tiers: the five Brown-model reproductions, exact-constant identities,
  table continuity, the two-wire special form, T-vs-L ordering, ground
  monotonicity + the 0.1436 Ω regression pin + the scope guard, exact
  voltage-limited coefficients + the machine-precision P_r identity, the
  measured R_r pairs, ladder identities and both honesty warnings.
  gui_smoke exercises the new tab (both FreeCADs green).
- The full-book scan (15 readers over all 728 pages + synthesis, one
  46-page gap noted) produced the triaged follow-up map with verified
  formulas + anchors for the next §4 items (E-field ground term, corona
  checker, umbrella curve families, sizing advisor, Austin-Cohen) — see
  `docs/upstream/watt-scan-map.md`.

## [0.62.0] — 2026-07-19 — Element Designer E6: service presets + PDF build reports (§1 EPIC COMPLETE)

### Added
- **20 verified service presets** (`emstudio/antenna/service_presets.py`):
  FM/AM broadcast, NOAA weather, airband, marine VHF, the ham bands
  80 m/40 m/20 m/10 m/6 m/2 m/70 cm, CB, 433 ISM/SRD, LoRa 868 (EU) /
  915 (US), Wi-Fi 2.4/5 GHz, GPS L1 (RHCP), ADS-B 1090. A **Service
  preset** combo in the Element Designer auto-fills the requirements
  schema (frequency/band-top/polarization/pattern) and surfaces the
  design note + regional variants. Narrow services fill a spot frequency
  (geometric band centre); wide ones fill the band. Every band edge was
  verified from authoritative sources (FCC eCFR, ITU RR, ETSI, ARRL) by
  a three-agent verification pass + an adversarial full-table audit —
  provenance in `docs/upstream/service-presets-anchors.md`.
- **Element Designer PDF build reports** (`element_report` in
  `emstudio/report/pdf_report.py` + a **PDF Report…** button): a
  two-page build-house deliverable for any of the four design families —
  design-summary table, every warning/caveat spelled out, a dimensioned
  build sketch, and the element schedule (per-element positions/lengths;
  Yagi carries both bare-wire and metal-boom cut lengths). The standard
  engineering disclaimer travels on every page.
- **Loading flag up front** for reactive λ-fraction verticals: the
  predicted-performance read-out now leads with ">>> LOADING REQUIRED"
  when the selected fraction is not resonant (matching is §7).
- **Honest tier note** (HELP/USER_MANUAL): everything shipped in the
  Element Designer is part of the free core and stays free; a future Pro
  tier (optimizer, exotic families, AI intent) comes via the AJJ³
  project.

### Validation
- `element_designer.py` grows a **preset tier** (~70 checks): row
  integrity, unique keys, spot-vs-band routing (geometric-centre f0 in
  band), every preset normalizes + recommends an AVAILABLE family,
  AM-broadcast→small-antenna routing pin, GPS CP/RHCP pin, KeyError +
  determinism. `report_pdf.py` renders element reports for all four
  families + the monopole sketch branch. `gui_smoke.py` exercises the
  preset combo (band fill, spot fill, region note) and the headless
  report path. Still 23 checks / 32 commands, green on 0.21.2 + 1.1.1.

## [0.61.0] — 2026-07-19 — Element Designer E5: LPDA (Carrel) — all five core families shipped

### Added
- **LPDA synthesis engine** (`emstudio/antenna/lpda.py`, ELEMENT_DESIGNER_PLAN
  slice E5 — the LAST core family): the Carrel (1961) design equation set —
  τ/σ geometry, the optimum-spacing line σ_opt = 0.243τ − 0.051,
  cot α = 4σ/(1−τ), active-region bandwidth B_ar = 1.1 + 7.7(1−τ)²cot α,
  structure bandwidth, element count with the documented ARRL rounding rule,
  element lengths/positions (l₁ = λ_max/2, τ-scaled), boom length, and the
  feeder design Za/σ′/Z0 chain for a target mean input resistance. Gain uses
  the **Butson-Thompson CORRECTED contour calibration** (Carrel's original
  labels read 1 dB high) with the documented h/a thickness sensitivity
  (−0.2 dB per doubling vs the charts' h/a = 125). Every equation verified
  from primary/open sources (the original Carrel paper scan, ARRL,
  Stroobandt, SDSMT + the official Balanis companion materials) — full
  provenance in `docs/upstream/lpda-carrel-anchors.md`.
- **`EMStudio::TransmissionLine` document object**
  (`emstudio/objects/transmission_line.py`): an ideal non-radiating line
  between two wire edges (Z0, Crossed, auto/explicit length, optional shunt
  admittances). The NEC2 writer emits it as a **`TL` card** between the
  wires' center segments — `Crossed = True` uses NEC2's negative-Z0
  crossed-line convention (primary-source-confirmed from the official NEC-2
  User's Guide + the nec2c source; nec2c labels the lines `CROSSED`).
  Analyses without TL objects produce **byte-identical decks**. The §7
  System Designer will reuse this object for general feed networks.
- **`makeLPDA` template** (`emstudio/templates/lpda.py`): N dipoles along
  the boom + the crossed-feeder TL chain + feed on the shortest element +
  a band-spanning sweep. No resistive rear termination (live-measured: it
  flattens the low edge but absorbs ~1.7 dB of low-edge gain).
- **LPDA family in the Element Designer dialog**: a shared **Band top
  (f_hi)** requirements input (also unlocks the recommender's wide-band
  rule), design by gain target (corrected contours) or explicit τ/σ, target
  R0, predicted read-out + schematic, **Verify with NEC2** (band VSWR
  statistics vs R0 + far field pinned at the geometric band centre), and
  Accept → Generate. The recommender's LPDA family is now **available** —
  all five §1 core families are shipped.

### Validation
- `tests/validation/element_designer.py` grows an **LPDA digit tier** (35
  checks): BOTH official worked-example chains for the classic 54-216 MHz
  design (printed σ 0.157: α 12.13°, B_ar 1.753, B_s 7.01, N 14.43, boom
  5.541 m; companion-code σ 0.158: 4.681/1.757/7.03/14.45/5.573-5.577 m),
  the Balanis feeder chain to the digit (Za 327.88 Ω, exact Z0 55.96 Ω),
  the corrected gain contours (8 dBi ↔ τ 0.865; the σ = 0.06 crossings;
  the +1.0 dB original-calibration identity), machine-precision structural
  identities (τ-scaling, d_n = 2σl_n, the boom-span Σd identity), the
  N-rounding rule both ways, and error honesty.
- **New live gate `tests/validation/lpda_nec2.py`** (freecadcmd + nec2c,
  ~1-2 min) through the PRODUCTION writer: 41-point band sweep — median
  VSWR(65) < 1.5 (ref 1.215), ≥80 % of points under 2.0 (ref 92.7 %; three
  narrow documented low-end "weak spot" spikes, worst 6.0), band mean R
  65 ± 10 Ω (ref 60.7 — the Za-convention anchor); spot far fields at
  60/120/200 MHz (ref 8.29/8.84/8.54 dBi ± 0.7, F/B > 15); and the
  **uncrossed control** — flipping the TL objects to uncrossed must
  collapse F/B below 10 dB (ref 5.7), regression-guarding the sign
  convention end to end.
- `tests/smoke.py` adds the TransmissionLine object round-trip;
  `tests/gui_smoke.py`'s element-designer check grows the LPDA section
  (band inputs, synthesis, verify formatter, crossed-TL generate) — still
  23 checks / 32 commands, green on 0.21.2 + 1.1.1.

## [0.60.0] — 2026-07-18 — Element Designer E4: microstrip patch (TL synthesis)

### Added
- **Microstrip-patch synthesis engine** (`emstudio/antenna/patch_tl.py`,
  ELEMENT_DESIGNER_PLAN slice E4): the standard public transmission-line
  design — radiating width W, Hammerstad effective permittivity, the
  fringing length extension ΔL, resonant length L, the two-slot
  radiating-edge resistance, and the cos² probe-feed placement.
  `design_patch(f0, er, h, target_z)` → the full geometry + a directivity
  estimate + warnings. Verified from first principles (docs/upstream/
  patch-tl-anchors.md) against the widely-published 10 GHz / εr 2.2 example
  (W 11.85 vs 11.86, εr_eff 1.9715 vs 1.972, ΔL 0.811 vs 0.81, L 9.053 vs
  9.06 mm) and cross-checked against independent open academic sources.
- **`makePatchDesign` template** (`emstudio/templates/patch.py`): builds a
  synthesized patch (substrate/patch/ground/probe feed) + openEMS solver.
  The openEMS tutorial reference `makePatch` is unchanged.
- **Patch family in the Element Designer dialog**: an f0 / substrate (εr, h
  with common-laminate presets) / feed-impedance page, a top-view
  schematic, the predicted read-out (W, L, εr_eff, edge R, feed offset,
  gain estimate), and **Verify with openEMS** (FDTD, ~seconds). The
  recommender's patch family is now **available**; a GHz request with a
  substrate routes there.

### Validation
- `tests/validation/element_designer.py` grows a **patch digit tier**: the
  10 GHz example (W/εr_eff/ΔL/L), the 2.4 GHz tutorial-substrate synthesis
  (W 42.2, L 33.5 mm), the cos² feed self-consistency, the ±5 % caveat, and
  the ValueError paths.
- New live gate `tests/validation/patch_auto_openems.py` (openEMS FDTD,
  ~seconds, non-smoke): the 2.4 GHz synthesis resonates at **2.333 GHz
  (−2.8 %, inside the model's ±5 %)** with **6.88 dBi** boresight gain — the
  analytic gain estimate (6.3 dBi) landed within 0.6 dB.
- `tests/gui_smoke.py` exercises the patch family (synthesis, predicted
  read-out, the openEMS verify formatter on a synthetic FDTD result,
  Accept→Generate) — 23 checks / 32 commands green on 0.21.2 and 1.1.1.

### Honest limits
- The TL model is accurate to ~±5 % on the resonant frequency (openEMS
  Verify refines it); the two-slot edge-resistance / feed offset is a
  rougher order-of-magnitude estimate (cos² is the probe-feed law; etched
  inset notches trend toward cos⁴) — a seed for full-wave tuning, stated in
  the UI and the source note.

### Hardened (adversarial review pass before commit)
- The Verify button, its tooltip, the Accept & Generate tooltip and its
  confirmation now name the **actual per-family solver** (openEMS for the
  patch, NEC2 for wire/Yagi) — they previously all said "NEC2" even on the
  openEMS-backed patch. The window title and dialog docstring list the patch
  family; the recommender rationale no longer says patch "ships in slice E4".
- The patch feed gate now **pins** the two-slot edge resistance (≈282 Ω)
  and the derived offset (≈4.64 mm) in tight bands plus an independent
  closed-form inset check (R 200→50 Ω ⇒ y0 = L/3), replacing a tautological
  self-consistency check that a wrong edge-R model would have passed.

## [0.59.0] — 2026-07-18 — Element Designer E3: Yagi-Uda (NBS TN-688)

### Added
- **Yagi-Uda synthesis engine** (`emstudio/antenna/yagi.py`,
  ELEMENT_DESIGNER_PLAN slice E3): NBS Technical Note 688 (Viezbicke 1976,
  public domain) Table 1 encoded VERBATIM (six boom classes 0.4–4.2 λ,
  every per-director length), plus the Fig 9 diameter-compensation and
  Fig 10 boom-correction models. `design_yagi(f0, gain_dbd | boom_lambda,
  wire_d_m, boom_d_m)` selects the smallest boom meeting a gain target (or
  a boom length directly) and returns the fully dimensioned element set —
  reflector, driven, N directors — with both the **bare-wire** length (for
  the NEC2 model) and the physical **cut** length (with the metal-boom
  correction), positions along the boom, gain in dBd **and** dBi, and a
  cited source note. The driven element reuses the E1 dipole synthesis.
  De-risked from the scan **page images** (docs/upstream/tn688-yagi-anchors.md);
  caught (and did not import) the Balanis Table 10.6 typo at the 0.4 λ
  director (0.442 vs the true 0.424).
- **`makeYagi` template** (`emstudio/templates/yagi.py`): one call builds
  the boom + N parallel wires + PEC material + driven feed + NEC2 solver.
- **Yagi family in the Element Designer dialog**: a third family page
  (design by gain target or boom length; metal-boom-diameter input), a
  top-view schematic, the predicted element table (bare-wire + cut
  lengths, gain, boom length), and **Verify with NEC2** — the far-field is
  pinned at the design frequency (the de-risk lesson: the runner's default
  best-match frequency wanders when the driven isn't matched). The
  recommender's Yagi family is now **available** (flipped from the E3
  placeholder); "state 12 dBd → get a dimensioned Yagi" works end to end.

### Validation
- `tests/validation/element_designer.py` grows a **Yagi digit tier** (28
  checks): Table 1 reproduced verbatim, both TN-688 worked examples
  (0.8 λ / 50.1 MHz to <0.0015 λ; 4.2 λ / 827 MHz full set to <0.005 λ —
  the graphical arc-transpose tail), the 0.424 (not the Balanis 0.442)
  cell, boom-class selection, and the ValueError paths.
- New live gate `tests/validation/yagi_nec2.py` (freecadcmd + nec2c): the
  0.8 λ design reads **9.09 dBd** (window [8.3, 9.9]), F/B 12.7 dB at the
  design frequency, sane driven R; plus a four-boom regression
  (0.4/0.8/1.2/2.2 λ) each within **±0.25 dB** of the measured
  7.1/9.2/10.2/12.25 dBd.
- `tests/gui_smoke.py` exercises the Yagi family (synthesis, predicted
  read-out, the verify formatter on a synthetic far-field, Accept→Generate
  building all 6 wires) — 23 checks / 32 commands green on 0.21.2 and 1.1.1.

### Hardened (adversarial review pass before commit)
- A Yagi gain target above the TN-688 table max (14.2 dBd) now cleanly
  disables **Verify** and **Accept & Generate** (they previously stayed
  enabled and dereferenced a null design → a cryptic error and a leaked
  empty document); the verify/generate paths also guard the null design,
  and Accept closes a freshly-created scratch document if generation fails.
- The Yagi "Boom length" combo starts correctly disabled in the default
  "by gain target" mode.
- The **digit gate now pins every boom's element values** against
  independent verified literals (previously the 3.2 λ boom — covered by no
  worked example — had no value-level check, so a transcription regression
  there would have passed); the live regression window tightened from
  ±1.0 dB to ±0.5 dB (the de-risk demonstrated ±0.25 dB).
- Recommender rationale and docstrings updated now that the Yagi family
  ships (no more "ships in slice E3").

## [0.58.0] — 2026-07-18 — Element Designer E2: designer dialog + family recommender

### Added
- **Element Designer dialog** (`emstudio/ui/element_dialog.py`, command
  `EMStudio_ElementDesigner` → **32 GUI commands**; ELEMENT_DESIGNER_PLAN
  slice E2 — the designer-shell is now proven end-to-end on the cheapest
  family; every later slice adds a family page): top-level Element-family
  selector (Wire · Small antenna; Yagi/patch/LPDA pages appear as E3-E5
  ship) over shared Schematic / Predicted-Performance / Verify tabs, with
  the band→method banner. The wire page drives the gated E1 synthesis
  (dipole / monopole / folded / 5/8- 3/4- full-wave verticals) with the
  K-factor choice (0.95 default · the NEC2-measured curve · custom), an
  **editable synthesized length** (synthesized/edited badge + Reset) and
  the cheap **Length → f₀ inverse**. The Small-antenna family routes to
  the shipped VLF/LF/MF designer.
- **Element-family recommender** (`emstudio/antenna/element_picker.py` —
  the requirements schema + deterministic weighted rules, every rule with
  a one-line printable rationale; the stable API the §3 AI assistant will
  target): omni+V+single-freq → wire; gain ≥ 5 dBd → Yagi with the NBS
  TN-688 boom-class hint (honestly flagged "ships in slice E3", demoted
  with the reason when the boom exceeds the size envelope); band ratio
  > 1.5 → LPDA (E5); GHz + substrate → patch (E4); < 3 MHz or a
  sub-λ/10 envelope → the shipped small-antenna family with the **Chu
  bandwidth guardrail** (reused verbatim from `small_antenna`).
- **Verify with NEC2** (off-thread, production writer): solves the ACTUAL
  design — including user-edited lengths — and reports predicted vs
  achieved (f_res by the R-window rule, feed R, peak gain dBi+dBd);
  disabled with a hint when nec2c is missing. **Accept & Generate**
  creates the runnable analysis via the templates.
- `templates.makeDipole(length_m=…)` / `makeMonopole(height_m=…)` —
  optional dimension overrides for the designer; **defaults are
  byte-identical** (re-proven this release: dipole_nec2 / monopole_nec2
  green, plus new frozen-geometry checks in the gate).
- `run_gui.run_generic_gui` gains optional `on_error` / `on_cancel`
  callbacks (existing callers unaffected) so the designer releases its
  transient verify document on **every** exit path.

### Hardened (adversarial review pass before commit)
- **Verify lifecycle**: the transient `ElementVerify` document is now
  cleaned up on success, error, cancel AND dialog dismissal (the finished
  signal — Esc/reject never fires `closeEvent`); the verify build restores
  the previously-active document, and Accept & Generate never targets the
  verify doc — closing a data-loss path where a failed verify then a
  generate then a second verify silently destroyed the user's analysis.
- **Recommender honesty**: the wire family is demoted (and small-antenna
  surfaced) when even a quarter-wave will not fit the size envelope; a
  wide-band + gain request now prefers the LPDA over a narrow-band Yagi;
  an omni + directional-gain request flags the pattern conflict and demotes
  the Yagi; substrate (er/h) surfaces the patch family below 1 GHz too; the
  Chu required-bandwidth is computed about the geometric centre (df/f0, not
  the overstated df/f_lo); and the Yagi envelope test uses the element span
  (boom or the 0.482-λ reflector). All pinned by new gate checks.

### Validation
- `tests/validation/element_designer.py` grows the **picker scenario
  tier** (16 checks: rule outcomes, TN-688 boom row selection, envelope
  demotion, beyond-table honesty → §7, dBi/dBd normalization, geometric
  band centre, determinism, rendering) and the **template-override tier**
  (freecadcmd: frozen default geometry/sweeps/segment counts; overrides
  land exactly). Live folded tier re-run green (291.0 MHz / 282.7 Ω).
- `tests/gui_smoke.py` **23 checks / 32 commands**: the new element-
  designer check exercises synthesis, the recommender honesty flags, the
  288 Ω folded read-out, the verify formatter on a synthetic sweep
  (R-window resonance selection) and Accept→Generate — green on 0.21.2
  and 1.1.1. `tests/smoke.py` gains the Qt-free recommender check.

## [0.57.0] — 2026-07-17 — Element Designer E1: wire-element synthesis engine (§1 epic opens)

### Added
- **Wire-element synthesis engine** (`emstudio/antenna/wire_elements.py`,
  ELEMENT_DESIGNER_PLAN slice E1 — the §1 Element Designer epic opens,
  engine-first per the house pattern; the designer dialog is slice E2):
  dipole / monopole / folded-dipole design plus the λ-fraction vertical
  table, all computed from first principles (L = K·c/2f) with the famous
  ham constants (468/f, 234/f, ~143/f) exposed as DERIVED display
  conventions — printed 468 embeds K = 0.9516 vs the 0.95 thin-wire
  default, a pinned 0.17 % convention gap, not a phantom disagreement.
- **The K (end-effect) curve MEASURED on our own solver**: published charts
  disagree by ±0.01 across 13 curves (Stearns/K6OIK survey), so
  `k_from_ratio()` interpolates the six-point curve measured live on this
  repo's NEC2 writer (ratio λ/2d 21 → 4892, K 0.905 → 0.970; method
  cross-checked two ways to 0.03 %), honestly documented as reading below
  the printed charts at thick ratios (the NEC2 delta-gap effect). Feed-Z
  anchors (72 / 36 / 4× → 288 Ω), gain_dbd = gain_dbi − 2.15 carried both
  ways, §7 report-only flags on 5/8-wave (capacitive X, series-L network)
  and the anti-resonant fractions, < λ/10 routing to the shipped
  small-antenna engine.

### Validation
- New gate `tests/validation/element_designer.py` (python3 + freecadcmd):
  25 digit anchors — the shipped-template inversion is **bit-exact**
  (0.475 = 0.95·0.5 in float64), the measured K curve hits the template
  deck's NEC2-implied K (0.93822 vs 0.938252), derived-constant/metric
  round-trips bit-exact, dBd pins, fraction-table flags, router guards —
  plus a **live folded-dipole tier** through the production NEC2 writer
  (resonance selected by R-window — the fold has kΩ anti-resonances at
  204/381 MHz around the real one): **291.0 MHz / 282.7 Ω** vs the
  de-risked 291.14 / 283.0 (Balanis 4× step-up window hit; zero nec2c
  warnings). De-risked first (3 probes + adversarial verification):
  seven anchor families multiply-sourced, six-point live K-curve, and a
  27-check scratch prototype — pitfalls pinned in PROJECT_MEMORY (nec2c
  path-length abort, EK-kernel honesty, R-window resonance selection,
  like-for-like monopole bookkeeping). dipole_nec2/monopole_nec2 re-run
  green as cross-checks. Green on 0.21.2 + 1.1.1 + python3.

## [0.56.0] — 2026-07-17 — 3-D magnetics in the GUI: any FreeCAD solid, one click (MAGNETICS_DEPTH_PLAN §5 wiring)

### Added
- **The 3-D engine is now a user-facing feature**: set
  `SolverElmer.AnalysisType = "3-D Magnetostatic (DC)"` and every
  referenced solid is exported as a BREP and meshed CONFORMALLY as-is
  (`gmsh_3d` gains Merge + Dilate import with TAG-STABLE re-identification
  — OCC bounding boxes of curved imports are loose (B-spline control
  points reach ~2R), so fragments-preserve-uncut-tool-tags is the
  mechanism, probe-verified). New `solvers/elmer/model3d.py` extracts
  Coil (signed N·I ampere-turns via `Reversed`) and Material solids into
  the model; decks run in mm with `Coordinate Scaling` + VTU Revert so
  the B-field overlays the geometry (equivalence to the validated meters
  decks probed at 0.05 %). `elmer.run()` dispatches on AnalysisType; the
  magnetics dialog, 3-D viewport ("Show Fields in 3D") and PDF report
  work unchanged (mode-honest headers; 3-D L/λ extraction is a planned
  slice).
- **Template: 3-D Solenoid (Magnetostatic)** (31st GUI command) — an
  air-core tube coil at 500 At that solves in ~30 s; swap in any closed
  coil solid (racetrack, bent, non-coaxial). Older documents' AnalysisType
  enum is upgraded in place on restore.

### Validation
- New freecadcmd gate `tests/validation/solenoid3d_elmer.py`: the FULL
  FreeCAD path (template solids → BREP export → conformal mm mesh →
  WhitneyAV) lands **−1.26 %** vs the exact thick-solenoid closed form on
  the fast template mesh (engine gates pin −0.55 % on fine meshes), plus
  the extraction (+500 At, padded air) and the dialog-facing
  MagneticsResult wrapper. `smoke.py` covers the new mode/enum-upgrade
  and 3-D headless writers; `gui_smoke.py` gains the **real 3-D solve
  loop** (22 checks / 31 commands) — green offscreen on BOTH FreeCADs.
  Green on 0.21.2 + 1.1.1 + python3.

## [0.55.0] — 2026-07-16 — General 3-D magnetodynamics engine + TEAM-7 measured benchmark (MAGNETICS_DEPTH_PLAN §5)

### Added
- **General 3-D magnetodynamics engine** — the WhitneyAV chain
  (**CoilSolver → WhitneyAVSolver → MagnetoDynamicsCalcFields**), breaking
  the axisymmetric-only limit of the magnetics backend. New modules
  (engine slice, per the coax/ITU precedent — GUI wiring is the next
  slice): `emstudio/meshing/gmsh_3d.py` (multi-body CONFORMAL tet meshing
  via OpenCASCADE `BooleanFragments`; box/tube/racetrack primitives +
  hole subtraction; per-body size fields — Box and Distance/Threshold
  styles — with the load-bearing `MeshSizeExtendFromBoundary = 0`;
  non-physical embedded evaluation curves; post-fragment body
  re-identification by bounding box), `emstudio/solvers/elmer/writer3d.py`
  (magnetostatic + transient-sinusoidal decks; one `Component` per coil
  with SIGNED ampere-turns; ungauged A-V — BiCGStabl(6), **no
  preconditioning**, a direct solver fails on the curl-curl null space;
  `Fix Input Current Density` + the Jfix namespace; MATC cosine drive on
  the elemental coil field; meters, no `Coordinate Scaling`),
  `emstudio/solvers/elmer/runner3d.py` (pipeline + SaveLine/norm parsing,
  `ERROR::`/non-convergence scanning).

### Validation
- **TEAM Problem 7 — EMStudio's first MEASURED benchmark gate**
  (`tests/validation/team7_elmer.py`): the full production pipeline builds
  the official "Asymmetrical Conductor with a Hole" (294×294×19 mm Al
  plate, σ = 3.526e7, eccentric 108×108 hole, racetrack coil 2742 At,
  50 Hz transient) from its own license-clean deck and lands **2.83 %
  normalized RMS** against the 17 published measured Bz points on the
  A1-B1 line (gate ≤ 10 % — a measured-data tier, deliberately separate
  from the sub-percent analytic brand). CoilSolver/WhitneyAV norms
  self-pinned as regression numbers.
- **Analytic tier** (`tests/validation/whitney3d_elmer.py`): thick finite
  solenoid on-axis Bz vs the exact closed form (**−0.55 %** center,
  −0.10/−0.03 % at the ends), Helmholtz pair center vs
  (4/5)^{3/2}µ0NI/R (**−0.62 %**) plus the field-FLATNESS shape check
  (−1.8e-4 vs analytic −1.1e-4), and off-axis loop Bz vs the exact
  elliptic-integral field (**−0.78 %**). Both are SLOW release-tier gates
  (~5-15 min each, live Elmer).
- De-risked first on live ElmerSolver v26.2 (both probes adversarially
  verified with full re-runs): pitfalls pinned in PROJECT_MEMORY — the
  coil circulation SENSE is mesh-arbitrary (verify + flip per coil),
  `A {e} = 0` truncation UNDERESTIMATES (−0.22·(R_coil/R_box)²; use ≥10×
  boxes), CoilSolver normalization under-delivers NI on coarse coil
  meshes, gate on NODAL fields (elemental/DG is pointwise noisy), embedded
  evaluation curves must NEVER cross (degenerate slivers at the
  intersection — found by the gate itself), `Narrow Interface` absent
  from this CoilSolver build. `smoke.py` gains a headless 3-D
  writer/mesher check. Green on 0.21.2 + 1.1.1 + python3.

### Added
- **Nonlinear B-H materials** in the Elmer magnetics chain: new
  `Material.BHCurveB` / `BHCurveH` float-list properties (columns **B [T]
  then H [A/m]**, ~40 points sampled uniformly in B) replace
  `RelPermeability` when set. Works in BOTH analysis modes: **exact** in
  the new Static (DC) mode; in the Harmonic (AC) chain it is Elmer's
  amplitude-adaptive secant reluctivity ν = H(|B|)/|B| at the local PEAK
  phasor |B| — an honestly-labeled **effective-permeability
  approximation** (no waveform distortion/harmonics; source- and
  behaviorally-verified: at σ = 0 it equals the static nonlinear solve
  bit-exactly). When a B-H body is present the writer emits a REAL
  nonlinear block — the old hard-coded single nonlinear iteration (also
  Elmer's default) **silently disables the curve** (exit 0, linear
  initial-µ result, +93 % flux-linkage error at deep saturation).
- **Static (DC) analysis mode**: `SolverElmer.AnalysisType`
  (Harmonic (AC) default | Static (DC)) — DC magnetostatics via
  `MagnetoDynamics2D` (scalar Potential): inductance at the operating
  current (L(I) saturation droop), B-field maps; frequency sweep ignored,
  no eddy/Joule/thermal quantities (clear errors), coupling extraction
  skipped (no superposition with nonlinear iron).
- **B-H table guards** (a malformed table runs SILENTLY wrong at exit 0):
  strict monotonicity, (0,0) start, B ≤ 5 T, units-ratio check (a
  column-swapped table converges FASTER and passes a naive B-max check at
  knee drive: +18.5 % λ with B < B_sat — guarded at the table level), and
  B-sampling density (a uniform-in-H table under-resolves the knee — 42 %
  λ error measured).
- Banked for the next slice: [docs/TEAM7_BUILD_SHEET](docs/TEAM7_BUILD_SHEET.md)
  — the complete, cited TEAM problem 7 (3-D WhitneyAV) build sheet
  (geometry, three-solver chain, mesh guidance, 17 measured A1-B1 Bz
  points, ≤10 % RMS gate, license-clean strategy); Elmer's own `mgdyn_bh`
  Reference Norm was investigated and **deferred** (mesh-locked, 3-D
  Cartesian — not portable to our writer), so §4 self-pins its FEM values.

### Fixed
- `emstudio/version.py` was left at 0.52.0 by the v0.53.0 release
  (package.xml-only bump; the smoke battery ran before the bump). Both now
  read 0.54.0.

### Validation
- New gate `tests/validation/bh_elmer.py` (28 checks): deck-emission tier
  (H-B table + nonlinear block; static solver/BC/source keywords; all
  guards; no-B-H decks unchanged) plus live tiers on the de-risked gapped
  pot-core (Fröhlich iron, 2 mm gap, N=200): static λ at 1/6/15 A vs an
  **independent nonlinear ladder-MEC** (+2.0…+3.8 %, fringing-limited —
  the plain series reluctance loop is ~2× wrong: window leakage ≈ gap
  reluctance) + frozen FEM regression pins (−0.001 %); L(I) droop
  15.3→14.0→8.0 mH; linear-µ control 1.93× above saturated λ;
  **harmonic B-H == static B-H at σ = 0 bit-exactly (0.0e+00)** at all
  three drives; harmonic saturation droop 0.520; and the
  linear-as-table == RelPermeability exactness pin (2e-9). De-risked
  first on live ElmerSolver v26.2 (static probe +2–5 % vs MEC with
  column-trap demonstration; the 30-minute harmonic probe settled
  SHIP-EFFECTIVE-MU with source citations; transient B-H BDF2 verified
  working — banked). `smoke.py` asserts the new properties/enum; the
  σ(T)/ktemp/radiation/induction/WPT gates re-run green. Green on
  0.21.2 + 1.1.1 + python3.

## [0.53.0] — 2026-07-16 — Magnetics σ(T) coupled Joule heating (MAGNETICS_DEPTH_PLAN §3)

### Added
- **Temperature-dependent electrical conductivity σ(T) = σ0/(1 + α·(T −
  ambient))** in the Elmer magnetics→heat chain — *the architectural slice*:
  a new `Material.ConductivityTempCoeff` (α, per K) turns the one-way
  Joule→heat chain into a genuine **two-way coupled** solve. Steady decks
  gain an outer `Steady State Max Iterations = 30` loop (the solvers already
  `Exec Always`; the loop exits early on the per-solver steady-state
  tolerances — 5 iterations at the gate's coupling strength, **no
  relaxation**: the de-risk probes proved it slows this monotone iteration).
  Transient decks drop the single-shot `"Before Simulation"` field solve and
  re-solve the field every timestep (one-step-lagged coupling). α = 0 (the
  default) is byte-identical to the v0.52 decks.
- Two silent-catastrophe traps found by the de-risk and encoded in the
  writer: (1) the **ambient Initial Condition is MANDATORY** with σ(T) —
  without it iteration 1 evaluates T = 0 and the conductivity goes
  **negative** for any metal (α·T_ref > 1), silently at exit 0; (2) coupled
  decks must write the VTU **`After Simulation`** — with the outer loop,
  `After Timestep` makes `case_t0001.vtu` the *first* (uncoupled, constant-σ)
  iterate. The runner also now collects ComputeChange **"did not converge"
  warnings** (`solver_warnings` per case) — Elmer's only signal of a stalled
  coupling loop or genuine thermal runaway (it exits 0).

### Validation
- New gate `tests/validation/heat_sigma_elmer.py`: a deck-emission tier
  (byte-identical α=0 guard; the `Variable Temperature` MATC; the coupled
  loop + mandatory IC + `After Simulation` VTU; transient exec-model switch;
  the non-thermal-body error path) plus live Elmer tiers — the coupled
  billet vs an **independent 1-D RK4-shooting reference** (eddy power
  −0.015 %, centerline/surface temperatures <0.01 K) with the **−5.57 %
  self-limiting delta** vs constant-σ landing exactly on the reference
  (feedback provably took effect, with the right sign — an inverted σ table
  lands hotter), and a transient tier (σ(T) heating curve below constant-σ,
  monotone approach). De-risked first on live ElmerSolver v26.2: closed-form
  runaway-cylinder (Bessel-J0, +0.017 %, runaway limit mR→2.4048
  characterized), Kohlrausch rod two-way loop (+0.001 %, feedback +22 % on
  resistance), and the production harmonic chain (−0.0008 % vs reference) —
  every probe adversarially re-verified. `smoke.py` asserts the property
  exists and defaults off; the ktemp/radiation/induction/WPT gates re-run
  green. Green on 0.21.2 + 1.1.1 + python3.

## [0.52.0] — 2026-07-12 — Magnetics temperature-dependent k(T) (MAGNETICS_DEPTH_PLAN §2)

### Added
- **Temperature-dependent heat conductivity** k(T) = k0·(1 + β·(T − ambient))
  in the Elmer magnetics→heat chain: a new `Material.ThermalConductivity`
  `TempCoeff` (β, per K) makes the writer emit
  `Heat Conductivity = Variable Temperature` with the MATC expression
  instead of a constant. β = 0 (the default) is byte-identical to the
  constant-k decks. The nonlinear conduction reuses the Newton block +
  ambient IC added for radiation (generalized `heat_nonlinear` = radiating
  or k(T)); the writer's old hard-coded single heat iteration is now lifted
  for both.

### Validation
- New gate `tests/validation/heat_ktemp_elmer.py`: a deck-emission tier
  (byte-identical constant-k guard; the `Variable Temperature` MATC; the
  shared Newton block + IC; no stray radiation keywords) plus a live Elmer
  tier using the **Kirchhoff transform** — a Joule billet with k(T) where
  the interior heat integral `∫k(T)dT` is source-set and k-independent, so
  it must equal `σω²μ0²H0²a⁴/128` (FEM +0.10 %); the raw drop demonstrably
  collapses (k rising ~20× at the hot interior) proving k(T) took effect;
  and the surface temperature stays k-independent (convection balance).
  `smoke.py` asserts the property exists and defaults off; the radiation /
  induction / WPT gates re-run green. Green on 0.21.2 + 1.1.1 + python3.

## [0.51.0] — 2026-07-12 — Magnetics surface radiation BC (MAGNETICS_DEPTH_PLAN §1)

### Added
- **Grey-body surface radiation** in the Elmer magnetics→heat chain
  (`solvers/elmer/writer.py`): a new `SolverElmer.SurfaceEmissivity`
  (+ optional `RadiationTemperature`) adds `Radiation = Idealized` /
  `Radiation External Temperature` / `Emissivity` on the body-surface BC,
  **stacking additively** with the existing convection pair. Emissivity 0
  (the default) is byte-identical to the pre-v0.51 convection-only decks.
  The T⁴ term makes the heat solve nonlinear, so when radiating the writer
  also emits the mandatory `Stefan Boltzmann` constant, a Newton-after-
  Picard nonlinear block, and an ambient initial condition — the two
  silent-catastrophe traps the de-risk probe found (missing Stefan-
  Boltzmann is a hard STOP; the old hard-coded single heat iteration
  returned T ≈ −1e14 K at exit 0 under T⁴).

### Validation
- New gate `tests/validation/heat_radiation_elmer.py`: a deck-emission tier
  (pure `write_sif` — the byte-identical convection-only guard, the
  Stefan-Boltzmann constant, the three radiation BC lines, the Newton block
  and the ambient IC) plus a live Elmer tier (a radiating+convecting billet:
  surface temperature vs an independent bisection root-find of
  `h(Ts−Tamb) + εσ(Ts⁴−Trad⁴) = P/A` at −0.00 %, interior dT unchanged at
  +0.07 %, and radiation demonstrably cooling the surface 315.6 K vs
  332.1 K). `smoke.py` asserts the new properties exist and default off;
  the induction/WPT convection-only gates are unchanged. Green on 0.21.2 +
  1.1.1 + python3.

## [0.50.0] — 2026-07-12 — Cable thermal / temperature-rise analysis + visuals

### Added
- **Cable thermal engine** (`emstudio/wire/thermal.py`, Qt-free): steady
  conductor temperature of a horizontal cable in free air — I²R(T) loss
  (IEC 60287-1-1 ρ(T), thermal-runaway detection, never clamped), the
  IEC 60287-2-1 radial ladder `T = (ρ/2π)ln(1+2t/D)` over any layer stack,
  and Churchill-Chu free convection + radiation on the AHTT dry-air table
  (250-600 K printed rows); **ampacity** inverse solve per insulation
  temperature class (IEC 60502-1 / UL 758 / MIL-DTL-16878 / IEC 60085
  classes — "S 240" is UL/NEMA, not IEC, per the adversarial correction);
  NEC 310.15(C)(1) bundle adjustment; first-order **transient** rise
  (τ = C_th/G_th, IEC 60853-2 heat capacities); **IEC 60949 adiabatic
  short-circuit** (Cu K=226/β=234.5, Al 148/228); and a **coax RF
  average-power rating** with the exact `p' = (ln10/10)·A·P` dissipation
  identity, Rs/a-vs-Rs/b conductor split (per-conductor σ) and the exact
  ½-dielectric-heat factor for the TEM 1/r² profile.
- **Exterior 2-D temperature field** (`thermal.exterior_field`): the
  "how heat rises and dissipates" view — exact interior radial ladder →
  conduction film `δ = k_f/h = D/Nu` (the engine's own correlation) with
  the flux-preserving Eckert-Soehngen asymmetry → **laminar plane-plume
  similarity solution rising above the cable** (Gebhart-Pera-Schorr /
  Liñán-Kurdyumov; pinned Pr = 0.7 constants f′(0) = 0.661832,
  I = 1.211742, G0 = 0.430523, η_½ = 1.17454; Gebhart-form centreline so
  enthalpy closure is exact by construction; plume fed by the convective
  heat share only; virtual origin matched to the film). Honestly labeled:
  similarity model, still air — illustrative outside the film.
- **Thermal tab in the Cable Designer** (wire/litz pages): load / ambient /
  temperature-class / emissivity controls; four visuals — temperature-
  colored construction cross-section with colorbar, the film + rising-plume
  exterior field with isotherms, conductor-rise-vs-current with the class
  limit and ampacity intercept, and the transient heating curve with
  time-to-limit; read-out with margin, ampacity, τ, adiabatic 1-s rating
  and honest validity warnings (fine-wire Churchill-Chu conservatism,
  Ra range, runaway). Coax page: matched average-power P_max(f) curve.
  Bundle page: NEC derating read-out. The deliberately conservative
  `litz.ampacity` sizing estimate is untouched (gate-frozen).

### Changed (pre-ship adversarial review pass, 8 finder angles + a physics
adversary that recomputed the engine to machine precision)
- **Overload heating honesty**: the small-signal exponential undercut even
  the zero-loss adiabatic bound above ~1.5× rating — the tab now plots an
  ODE-integrated `heating_curve` (quasi-static ladder + the engine's own
  surface model; gated to settle on `solve_steady`'s fixed point and to
  respect the adiabatic lower bound at 2× rating); `transient` is
  re-labeled small-signal. Litz C_th no longer counts packing filler as
  solid copper (metal-area override, ~30 % τ correction).
- **Cold-surroundings bracket**: `solve_steady` with `tsur_c < tamb_c`
  silently pinned the surface at ambient and broke its own energy balance —
  the bracket now extends below ambient (gated with the adversary's probe).
- **Material names**: engine-side `normalize_material`/
  `layers_from_construction` replace the dialog's incomplete map (enamel
  and silicone were silently rated as PVC; unknown names now warn).
- Guards instead of garbage: class limit ≤ ambient (friendly message, and
  `coax_power_w` raises rather than returning negative watts), ampacity
  raises when the limit is unreachable (Rdc ≈ 0), transient raises at zero
  load; the wire path always re-analyzes LIVE page inputs and echoes the
  construction name; AC loads use the page's own Rac/Rdc via a new
  frequency control (was DC-only with a footnote); bare-conductor
  emissivity warning; the cross-section pane now colors from the gated
  field sampler (no UI copy of the ladder formula); the coax headline
  reads the plotted curve (1 GHz is a grid point); named coax-build
  defaults (`SHIELD_OD_FACTOR`, `k_thermal_from_eps_r`) shared by curve,
  read-out and future callers.

### Validation
- New gate `tests/validation/thermal.py` (51 checks, python3 + freecadcmd),
  every anchor from the adversarially recomputed de-risk (60/61, both
  corrections baked in): IEC T1 worked examples to 1e-9 (QuickField
  0.8166061945 — round() gives 0.817, the printed 0.816 is a truncation;
  E3S 0.4325954273/KA 0.116); Cengel Ex 9-1 (Ra 1.869e6 / Nu 17.40 /
  h 5.869 / 443 W / 553 W) and AHTT Ex 8.4 (fine-wire, h 13.84) with each
  book's own printed film properties injected; AHTT air rows exact;
  Churchill-Chu within ±25 % of the Morgan bands; ampacity BANDS — NEC
  310.17 ±25 %, Multicable AWG-10 105 °C 58 A ±25 % (model 66.6 A), MIL-W-
  5088L §6.7 text points ±15 % (15.2/71.2 A vs 16.2/68), NASA 1-atm point
  within the documented Churchill-Chu fine-wire conservatism (+25 % hot,
  warned by the engine); adiabatic J0 143.08/94.48, the 630 mm² datasheet
  rows to 0.15 %, BS 7671 k table ±0.5; the dissipation and ½-factor
  identities to 1e-12/1e-4; **Times LMR-240 catalog table within 90-125 %
  (worst 1.092) with the datasheet attenuation split**; Belden 8262 /
  RG-142 one-sided soft bands; and the exterior field — an **independent
  RK4 shooting solve re-derives the plume constants** (Pr = 2 closed form
  √5/4 and I = (16/15)(125/576)^¼ to the digit; Pr = 0.7 pins + the
  G0 = (64Pr²I⁴)^(−1/5) identity), power-law exponents exact, enthalpy
  flux recovered to 0.23 % worst, surface continuity/flux preservation
  exact, bitwise mirror symmetry, monotone bounded decay. `smoke.py` adds
  the Qt-free T1 + adiabatic pins; `gui_smoke.py`'s cable check exercises
  the Thermal tab (wire steady/ampacity/transient + coax P_max curve)
  headlessly — still 21 checks / 30 commands. Green on 0.21.2 + 1.1.1 +
  python3.

## [0.49.0] — 2026-07-12 — Differential pair-to-pair coupling (mixed-mode)

### Added
- **Mixed-mode diff-pair engine** (`emstudio/wire/mixed_mode.py`): reduces a
  4-conductor (+ reference) bundle to differential modes by the
  Bockelman-Eisenstadt congruence (`T_I = (T_V⁻¹)ᵀ` — pinned; a similarity
  transform is 43 % wrong) and reports `Ldd`, `Mdd`, the general
  `k_diff = Mdd/√(Ldd_A·Ldd_B)`, `Cdd_AB` and the **ASTM D4566 pair-to-pair
  capacitance unbalance CUPP = −4·Cdd_AB**, plus Zdd estimates and
  differential NE/FE weak-coupling crosstalk (terminations are DIFFERENTIAL
  ohms; the balanced circuit has no common-impedance floor). Wide-separation
  closed forms: the reference conductor cancels exactly out of both `Ldd`
  and `Mdd = (µ0/2π)·ln(d14·d23/(d13·d24))`.
- **RADC-TR-76-101 Vol V twist model** (McKnight & Paul, DTIC ADA053559 —
  equations 4-1…4-10/4-26/4-27/4-42/4-43 verified on page images, see
  `docs/upstream/radc-vol5-twist-anchors.md`): eq 4-3 alternating loop sum
  (even-N inductive cancellation, conservative **odd-N envelope 1/N**
  quoted), the twist-independent capacitive floor for unbalanced receptors
  (4-8/4-10), the balance null (4-43), and a documented ground-loop warning
  (twist buys ~1 dB when the receptor is grounded at both ends).
  Page-image correction to the old plan: the printed 10.25 dB benefit is at
  **50 Ω** loads, not 1 Ω.
- **Bundle-page differential mode** (`ui/cable_dialog.py`): a "Differential
  pair-to-pair (mixed-mode)" toggle swaps the member pickers to
  A1/A2/B1/B2 + reference, adds receptor twist (half-twist count) and
  termination-topology controls, plots untwisted + twisted differential
  NE/FE curves, and reads out k_diff / CUPP (pF/100 m) / Zdd with the twist
  improvement and honest validity warnings. Insulated members route C
  through the v0.48 MoM solve; the FastHenry L option works in diff mode.

### Changed (pre-ship adversarial review pass, 8 finder angles)
- Signed twist read-out (a worsening twist case rendered "−-2.9 dB"; the
  change is now printed as "{:+.1f} dB vs untwisted" — it CAN be positive:
  with opposite-sign lm/cm the untwisted terms partially cancel), the Mdd
  read-out shows the SIGNED value plus a "(pair B relabeled)" note when the
  polarity was normalized, engine warnings are HTML-escaped, and the
  terminations row is relabeled "differential Ω" in diff mode.
- FastHenry + bare tight bundles now keep an explicit C-side caveat (the
  bare-identity C deliberately derives from the analytic wide-separation L
  on BOTH routes — a uniform-current L corrupts C; the MoM insulated C is
  spacing-exact and carries no caveat). Member pickers are labeled
  "packed #" (qty-expanded indices) and the empty-bundle path warns instead
  of raising. Shared helpers replace four copies of the validity warning,
  two of the C-source block and two member pickers; `diff_crosstalk` always
  returns a distinct twisted dict (no n=0 aliasing); the transform ships a
  `pair_transform(n_pairs)` builder pinning the congruence pattern for §7.

### Validation
- `tests/validation/cable.py` +24 checks: congruence/endpoint identities and
  the homogeneous `L_mm·C_mm = µ0ε0·I` at machine precision; reference
  cancellation and the `Mdd` closed form; **12-digit anchors from an
  independent full-MTL 8×8 chain-matrix oracle** (diff NE −100.891 dB / FE
  −108.858 dB at 100 kHz — the weak engine lands within 0.011 %/0.026 %);
  mode invariants `Zdd = 2·Zodd`, `Ldd·Cdd = Lodd·Codd = µ0ε0` **plus the
  2×/0.5× mixed-definition traps**; the mirror-symmetry null (`Mdd = Cdd = 0`
  identically) and its 0.5 mm un-null; eq 4-3 parity algebra at the report's
  own N = 225/226; balanced twist improvement exactly 20·log10(N); the
  unbalanced low-Z benefit **9.54 dB inside the report's printed
  10.25 ± 3 dB soft band** and the high-Z ≤ 3 dB band (report: "no effect");
  the MoM-insulated C preserving the symmetry null. `smoke.py` adds the
  Qt-free oracle + parity check; `gui_smoke.py`'s cable check now exercises
  the diff route (MoM C + exact 20·log10(N)) — still 21 checks / 30
  commands. Green on 0.21.2 + 1.1.1 + python3.

## [0.48.0] — 2026-07-10 — Insulated-bundle C (MoM) + openEMS isolation gates

### Added
- **Insulated-bundle capacitance by method-of-moments**
  (`emstudio/wire/electrostatics.py`): Clayton Paul's RIBBON.FOR / GETCAP
  method (MTL 2e §5.2.2 bare + §5.2.2.1 dielectric) — an entire-domain
  Fourier surface-charge expansion per conductor plus a bound-charge layer at
  each insulation surface, point-matched (potential rows on conductors,
  normal-D-continuity rows on dielectric interfaces; the singular-avoiding
  A.4 match-point rotation), solved for the generalized capacitance matrix.
  This **replaces the "bare value only" caveat** the coupling module carried
  for insulated bundles: `bundle_c_mom(positions, radii, er, wall, ref)`
  returns the generalized and transmission-line C for a real inhomogeneous
  (insulated) cable. Pure numpy, Qt-free.
- **Bundle-page crosstalk now uses the MoM C when members are insulated**
  (`ui/cable_dialog.py`): when the picked generator/receptor/reference
  members have insulation (envelope OD > conductor Ø), the mutual capacitance
  for the weak-coupling crosstalk comes from the MoM insulated solve instead
  of the bare identity — a new "Insulation εr" control drives it, and the
  read-out states which C source was used. Bare members keep the bare-identity
  path byte-identical.

### Validation
- `tests/validation/cable.py` adds 9 MoM checks: the insulated ribbon TL C
  reproduces **Paul problem 5.15 (24.98 / -6.266 pF/m)** to the printed digit;
  the computed generalized matrix matches the de-risk literals
  (26.2148 / -18.0249 / -5.0333); the bare-ribbon C + the mu0·eps0·inv(C)
  identity recovers **Paul's exact L (0.7485 / 0.2408 µH/m)**; the center-wire
  effective-permittivity shift lands in Paul's printed 50-66 % band (1.6465);
  Fourier convergence (nf=7 within 1e-4 of nf=16); a bare two-wire pair equals
  the exact acosh line capacitance to machine precision; the εr→1 insulated
  solve degenerates to the bare solve; and reciprocity holds on an asymmetric
  insulated triangle. `smoke.py` adds a Qt-free anchor; `gui_smoke.py`
  exercises both the MoM-insulated and bare crosstalk routes (still 21 checks
  / 30 commands). Green on 0.21.2 + 1.1.1 + python3. Additionally anchored to
  the INDEPENDENT US-government printing (RADC-TR-76-101 Vol II "GETCAP",
  DTIC ADA025029, public domain — tables banked in
  `docs/upstream/radc-getcap-anchors.md`): the five-wire bare TL matrix
  (Table 9, ten 16-digit entries) replays at **3.8e-8 relative** and the NF=5
  truncation reproduces the printed near-touching convergence entry (Table 8)
  — the replay even confirms the scan's smudged digit.
- **openEMS co-site isolation gates** (§5, a second solver alongside the
  shipped NEC2 isolation): `tests/validation/isolation_openems.py` — two
  parallel strip dipoles at 0.5 λ → **|S21| −13.82 dB, matching Balanis
  eq. 8-71 exactly and the shipped NEC2 gate (−13.78 dB) to 0.04 dB** (the
  cross-solver agreement is the validation); and
  `tests/validation/isolation_patch_openems.py` (release tier) — the
  **Jedlicka-Poe-Carver coupled microstrip patches** (IEEE AP-29 1981, via
  the Kwan & Newman build sheet): E-plane |S21| −23.6 dB (published −24.0),
  H-plane −30.9 dB (published −33.5), reproducing the measured trend
  (H-plane coupling ~7 dB weaker than E-plane). Both are FreeCAD-free,
  on-demand gates (need the openEMS venv), NOT in the fast smoke suite.

## [0.47.0] — 2026-07-10 — ITU-R P.452-18 + P.2001-6 adoption (§6-D complete)

### Added
- **P.452-18 interference prediction** and **P.2001-6 wide-range propagation**
  via the vendored **ITU-R reference implementations**
  (`emstudio/vendor/py452`, `emstudio/vendor/py2001` — Py452/Py2001 by
  I. Stevanovic/OFCOM, permissive licenses + PROVENANCE.md; vendoring
  changes per package, all noticed there: the module-level ITU-map load made
  lazy, and ``__init__.py`` replaced by the EMStudio re-export shim). EMStudio faces
  `emstudio/coverage/p452.py` (`path_loss_db` — LoS + diffraction +
  troposcatter + ducting interference loss, validity-enforced 0.1–50 GHz /
  0.001–50 %) and `emstudio/coverage/p2001.py` (`path_loss_db` — the
  general-purpose 0–100 %-of-year model, validity-enforced 30 MHz–50 GHz /
  3–1000 km).
- **ITU digital-map installer** `emstudio/coverage/itu_maps.py`: the maps
  (DN50/N050 for P.452; the 14 radio-climatic files for P.2001) are
  *integral ITU products* that may not be redistributed — EMStudio never
  bundles them. `install_p452_maps()` / `install_p2001_maps()` download the
  OFFICIAL Recommendation zips from itu.int (or take a user-supplied
  zip/directory as the offline fallback), extract the map files (nested
  zips handled) and build the npz archives into a per-user maps dir
  (`EMSTUDIO_ITU_MAPS_DIR` overridable); the vendored engines find them
  lazily — the workbench imports and runs fine without them, and only an
  actual P.452/P.2001 computation asks for them (with install instructions
  in the error).

### Validation
- New gate `tests/validation/p452.py`: replays the **official CG-3M
  P.452-18 validation examples** (17 profiles / 595 cases, mirrored with
  provenance) — the 21 path-geometry intermediates, the final Lb AND eight
  sub-model losses (Lbfsg/Lb0p/Lb0b/Ldsph/Ld50/Ldp/Lbs/Lba) all match the
  reference ≤ 1e-6 (live worst: losses 5.0e-9 dB, geometry 5.0e-7); the
  wrapper reproduces an official case and rejects out-of-validity input.
- New gate `tests/validation/p2001.py`: replays the **official ITU-R P.2001
  validation examples** (2 profiles / 4430 cases, results mirrored gzipped)
  — every Lb ≤ 1e-6 dB (live worst **1.2e-12 dB**); wrapper + validity
  checks. ~20 s.
- `smoke.py` adds a Qt-free block: both vendored engines import WITHOUT the
  ITU maps, both wrappers enforce validity, and the installer knows its
  maps dir. Green on 0.21.2 + 1.1.1 + python3; gui_smoke still 21 checks /
  30 commands (engine slice — no new GUI).

## [0.46.0] — 2026-07-10 — ITU-R P.368-10 spherical-earth ground wave (§6-D)

### Added
- **Spherical-earth LF/MF ground wave — the beyond-100-km extension**
  (`emstudio/coverage/lfmf.py`): a line-for-line Python port of the **NTIA/ITS
  LFMF v1.1 C++ reference implementation** — the software ITU-R P.368-10
  declares an *integral part of the Recommendation* (US-gov public domain +
  worldwide derivative-works grant; acknowledgment + change notes in the
  module docstring and `tests/validation/data/lfmf/PROVENANCE.md`). Flat-earth
  Sommerfeld with curvature correction (DeMinco 99-368, `scipy.special.wofz`
  Faddeeva) auto-switching at d = 80/∛f to the **Wait/Hufford residue series**
  (Hufford's bespoke Airy evaluator replaced by `scipy.special.airy` through
  the derived Wait-scaling identity `w1 = √π·(Bi − j·Ai)`; Newton root search
  from the DLMF 9.9 Airy zeros). Validity enforced 0.01–30 MHz / 0.001–10000
  km / heights 0–50 m; **below 10 kHz it HARD-STOPS** (ionospheric — ITU-R
  P.684 territory, no extrapolation).
- `groundwave.spherical_field_strength_dbuv_m` (same CMF reference convention
  as the shipped flat-earth model) and `millington_field_dbuv_m(...,
  spherical=True)` — Millington mixed paths on the spherical engine
  (P.368-10 Annex 2).
- **Opt-in coverage wiring** (defaults byte-identical): `heatmap.coverage_grid
  (..., gw_engine="p368")`, threaded through `multistation.station_fields` /
  `service_contour` / `best_server`; the Area Coverage Map dialog gains a
  **Ground-wave spherical (ITU-R P.368-10)** propagation-model entry and the
  Multi-Station dialog gains the same engine choice (the honest engine for
  hundreds-of-km LF/MF interference distances).

### Validation
- New gate `tests/validation/lfmf.py` (python3 + freecadcmd): replays a
  **2497-point full-double-precision oracle grid** generated from the
  unmodified upstream binary (0.01–30 MHz × 0.001–10000 km × sea/average/
  very-dry ground × heights × both polarizations × N_s 250–400, bracketing
  the method switch) — **worst |Δ| 3.2e-5 dB** across A_btl/E/P_rx with the
  flat/residue method flag matching on every row; the official
  `LFMF_Examples.csv` (5 worked rows to their printed digit + all 90
  validation rows rejected for the coded reason); the spherical wrapper
  physics (flat≈spherical at 50 km, −52 dB spherical correction at 1000 km /
  1 MHz, monotonic decay, sea>average>dry ordering, exact 1-km CMF reference,
  spherical-Millington reciprocity, the <10 kHz hard-stop) and the heatmap
  opt-in (default byte-identical, meta records the engine, far-cell check).
  `smoke.py` adds a Qt-free P.368-10 block; `gui_smoke.py` exercises both new
  dialog paths (**still 21 checks / 30 commands**). Green on 0.21.2 + 1.1.1 +
  python3.
- **Adversarially hardened before ship** (17-agent refutation-verified
  review): fixed a **1.7 dB silent branch-cut divergence at ε = 1 +
  horizontal polarization** (CPython `cmath.sqrt` 1-ulp asymmetry on
  pure-imaginary arguments vs glibc `csqrt` — `_csqrt_glibc` mirrors the
  glibc special case; a 128-row ε = 1 oracle block added, red→green proven);
  made the gate loop NaN-proof; matched `std::cbrt` exactly on Python 3.11+
  (a method-switch ulp); and kept scipy-less FreeCAD bundles green
  (HAVE_SCIPY-guarded smoke checks; requirements.txt now states scipy is
  required for the spherical engine only — the workbench and the flat model
  run without it).

## [0.45.0] — 2026-07-09 — ITU-R P.1812-6 + delta-Bullington diffraction (§6-D)

### Added
- **P.1812-6 path-specific propagation** via the vendored **ITU-R reference
  implementation** (`emstudio/vendor/py1812/`, permissive license +
  PROVENANCE.md; one vendoring change: the ITU digital-maps load made lazy —
  the maps are NOT redistributed; pass DN/N0 or generate `P1812.npz` with the
  vendored initializer). EMStudio face `emstudio/coverage/p1812.py`:
  `path_loss_db` (full model: LoS + diffraction + troposcatter + ducting,
  validity-enforced 30-6000 MHz / 0.25-3000 km / 1-50 %) and
  **`delta_bullington_intermediates`** — the §4.3.4 delta-Bullington
  diffraction sub-model over a terrain profile with the exact reference input
  construction (median ld50 + the Eq-21/27 intermediates at the β0 radius,
  polarization-aware).

### Validation
- `tests/validation/p1812.py` replays the **official ITU-R SG3 P.1812-6
  validation examples** — 19 profiles / **63 datasets** (vendored with
  provenance): final **Lb and field strength Ep match every official log to
  0.000000 dB**, and the **delta-Bullington intermediates
  (Lbulla/Lbulls/Ldsph) match the official per-equation logs to
  0.000000 dB** on the sampled cases. Debugging the gate surfaced two
  reference-implementation subtleties now documented in the wrapper: the
  official logs record the β0-radius (Eq 7b) diffraction intermediates
  (dl_p's last call) and the log's Eq-70 Ep is 1-kW-normalized. `smoke.py`
  Qt-free map-free-import + spot + validity checks. Green on python3; smoke
  green on 0.21.2 + 1.1.1.

## [0.44.0] — 2026-07-09 — ITU-R P.1546-6 point-to-area prediction (§6-D)

### Added
- **P.1546-6 field-strength prediction** via the vendored **ITU-R WP3K
  reference implementation** (`emstudio/vendor/py1546/` — Py1546 by
  I. Stevanovic/OFCOM, permissive license + PROVENANCE.md; one vendoring
  change: matplotlib made lazy). EMStudio face:
  `emstudio/coverage/p1546.py::field_strength_dbuv_m` (scalar-friendly args,
  mixed land/sea paths, ERP scaling, the Recommendation's optional correction
  chain) with **hard validity enforcement** — 30-4000 MHz / 1-50 % / 1-1000 km
  / heff ≤ 3000 m raise instead of extrapolating (the upstream engine only
  warns). Engine slice (house pattern); coverage-dialog wiring is a follow-up.

### Validation
- `tests/validation/p1546.py` replays the **official ITU-R WP3K P.1546-6
  validation examples** — all 24 SG3 profiles / **52 datasets** (data vendored
  with provenance from the official set, file-verified during the de-risk) —
  through the vendored engine with the harness preprocessing faithfully
  ported: **every predicted field strength matches the official reference to
  0.000000 dB**. Plus wrapper monotonicity + no-extrapolation checks and a
  Qt-free smoke spot check. Green on python3; smoke green on 0.21.2 + 1.1.1.

## [0.43.0] — 2026-07-09 — Causebrook-corrected Deygout diffraction (§6-D)

### Added
- **`deygout_causebrook_loss_db`** (`emstudio/coverage/propagation.py`) — the
  Deygout multiple-edge construction with the **Causebrook & Davis interaction
  correction** (BBC Research Department Report 1971/43 eqs. 13-15, extracted
  from the primary source during the §6-D de-risk): per sub-edge side at the
  top-level split only (recursive application is the classic
  mis-implementation), Ci = max(0, (6 − A1 + Ai)·cos aᵢ) with the eq. 14/15
  distance cosines — countering Deygout's documented over-prediction on
  close/many edges (measured comparisons: Lee & Park IJAP 2018). New
  `method="deygout_causebrook"` in `terrain_profile_loss` /
  `coverage_grid(diffraction=…)` and a 5th Diffraction option in the Area
  Coverage dialog. All other methods byte-identical.

### Validation
- `coverage.py` +6 checks: an exact **by-construction 3-edge fixture**
  (symmetric a=b=c=e geometry → cos a = √⅓; formula reproduced to 1e-9);
  degenerate single edge == uncorrected Deygout exactly; corrections bounded
  (≤ 6 dB/side, Causebrook ≤ Deygout — NTIA 6-edge 34.15 vs 39.42 dB, 4-edge
  98.65 vs 99.88); reversal symmetry; dispatcher wiring. Green on 0.21.2 +
  1.1.1 + python3; still 21 GUI-smoke checks / 30 commands.

## [0.42.1] — 2026-07-09 — Legal disclaimers on every surface and artifact

### Added
- **DISCLAIMER.md**: comprehensive plain-language notice — no warranty (AS IS,
  supplementing LGPL-2.1 §15–16); all outputs are engineering ESTIMATES;
  mandatory independent verification before any reliance; no safety-critical
  use; regulatory/RF-safety compliance is the user's sole responsibility;
  limitation of liability (injury, equipment/property damage, interference,
  fines, all damage classes) for the authors/contributors/AJJ³; assumption of
  risk + hold-harmless; third-party solver disclaimers; "validated" defined
  honestly as specific-test-case reproduction only.
- `emstudio/legal.py` — shared notice strings, embedded where they matter
  most: **every page of every generated PDF report** (the documents that
  travel to build houses) and **every spec/BOM export** (litz, coax, twisted
  pair, bundle), plus a console notice on workbench activation and prominent
  disclaimer blocks in README/HELP/USER_MANUAL/ABOUT.

### Validation
- `smoke.py` guards the layer: DISCLAIMER.md ships, the PDF footer and spec
  exports carry the notice. All gates green on 0.21.2 + 1.1.1 + python3.

## [0.42.0] — 2026-07-09 — Co-site dialog: per-pair NEC2 isolation import (§5 polish)

### Added
- **"From NEC2 matrix…"** in the co-site calculator: runs the shipped
  antenna-isolation-matrix solve on the active document's EM Analysis and
  applies the computed **per-pair** isolation (`isolation_pairs_db` →
  `analyze_site(isolation_db={(i,j): dB})`) to the interference report AND
  the frequency-plan optimizer, replacing the all-pairs scalar; a status line
  shows which source is active and editing the scalar clears the matrix.
  Antenna order maps to the radio-table row order (documented in-dialog).

### Validation
- `cosite.py` +2 checks: the per-pair dict reproduces the scalar report
  exactly for a matching value, and a 60-dB pair drops the interferer by
  exactly 20 dB. `gui_smoke.py` exercises apply → per-pair report → scalar-
  edit clears. Still 21 checks / 30 commands; green 0.21.2 + 1.1.1 + python3.

## [0.41.0] — 2026-07-09 — §2 optimization helpers: solve-for-Z0 (Cable Designer complete)

### Added
- **Coax target-Z0 solver**: `coax.b_for_z0` / `a_for_z0` (exact closed-form
  inversion b = a·exp(2π·Z0·√εr/η0)) + a **"Solve 2b"** row on the coax page.
  Gate: round-trips the RG-58 geometry exactly; b_for_z0(50 Ω) lands on the
  datasheet 1.4605 mm within 2 µm.
- **Twisted-pair target-Z0 solver**: `twisted_pair.lay_for_z0` — bisection on
  the gated monotonic Lefferson Z0(θ) curve, rejecting unreachable targets
  (twist only lowers Z0; 50° manufacturing limit) + a **"Solve lay"** row on
  the pair page (switches εeff off NVP mode, since the solve is a twist-model
  result). Gate: recovers the 30° Lefferson worked example to 0.01°, round-
  trips through `analyze()`, rejects impossible targets.
- The third ROADMAP helper (auto-pack min-OD) shipped with the v0.39 packer.
  With this, **§2 Cable Designer is complete** including its optimization
  helpers; the remaining §2 extras (insulated-bundle C, differential pair
  coupling) are queued behind their own de-risk (research in flight).

### Validation
- `cable.py` +6 checks; `gui_smoke.py` exercises both solve buttons in-dialog
  (coax → exactly 50.00 Ω; pair → 80.00 Ω, NVP mode off) — still 21 checks /
  30 commands. Green on 0.21.2 + 1.1.1 + python3.

## [0.40.0] — 2026-07-09 — Bundle coupling & crosstalk (§2 phase C, electrical slice)

### Added
- **Coupling engine** (`emstudio/wire/coupling.py`): per-unit-length
  multiconductor **L/R/C matrices + weak-coupling crosstalk** for bundle
  conductors, on two validated routes with an explicit validity split:
  the **analytic wide-separation** loop L (Paul MTL 2e eq. 5.23, reference-
  conductor form) + the homogeneous TEM identity **C = μ0ε0·inv(L)** — valid
  when every pairwise separation/conductor-radius ≥ 4 (the printed 5.3 %-at-4
  boundary is gated and flagged) — and **FastHenry loop matrices at any
  spacing**: the existing `per_path` partial N×N matrix with a per-path-radii
  writer extension, the equal-area-square **GMD diagonal correction**
  (+3.458 nH/m per self term), the **partial→loop transform**
  (Zl = Zp[i][j] − Zp[i][ref] − Zp[ref][j] + Zp[ref][ref]) and two-length
  end-effect subtraction. **Crosstalk**: Paul's inductive-capacitive
  weak-coupling model (eqs. 10.29/10.30/10.34) with near/far-end transfer,
  common-impedance floor, the lm/cm dominance rule and the electrically-short
  validity limit. C-matrix honesty documented: identity-C needs the
  electrostatic-consistent L (never DC L, ~20 % error) and holds for bare/
  homogeneous only (insulation shifts entries 50–66 % with per-entry εeff —
  a future dielectric-solve slice).
- **Bundle page crosstalk UI**: a Cond. Ø member column, generator/receptor/
  reference pickers, terminations, run length, report frequency, an
  **analytic instant estimate** (with the s/rw ≥ 4 validity warning) or the
  **FastHenry option** off the GUI thread; NE/FE curves + common-impedance
  floor on the RF tab, lm/cm + dB + dominance in the summary. "Add last
  construction" now carries the conductor Ø (litz = equivalent solid,
  documented; coax/pairs excluded by design in this single-ended slice).

### Validation
- **De-risked first**: a 4-agent workflow fetched Paul's MTL 2e pages
  (Tables 5.4-5.6 verified on page images + an independent 1977 RADC
  printing), the C=μεL⁻¹ identity + conventions, printed crosstalk examples,
  and ran **live FastHenry experiments** (loop-vs-partial equivalence 0.01 %,
  GMD bias curve, Zc.mat format contract); the adversarial cross-check
  recomputed ~40 values, fixed two convention slips, and quantified the
  wide-separation blow-up at touching spacings (+14 % → +136 %) that fixed
  the analytic/FastHenry split. Scratch prototypes reproduced every anchor.
- `cable.py` +19 checks (wide-sep L == printed closed forms and within the
  printed 1.38-2.04 % of Paul's exact MoM; identity-C within 2.5 %; the
  reference-change 0.2408 µH/m; Table 5.4→5.5 reduction to 0.001 pF/m;
  validity curve; **MNE 5.5449 ns / −49.16 dB / 46.2-23.1 mV peaks / 1.94 mV
  CI floor / ×10.85 dominance** vs Paul's printed example; LearnEMC −23 /
  −39.5 dB). `wire_fasthenry.py` gains **gate D** (7 checks): the FastHenry
  loop route lands on the round-wire DC analytics to ±0.02-0.3 % incl. a
  mixed-radius pair (the new per-path radii plumbing). `smoke.py` Qt-free
  anchors; `gui_smoke.py` exercises the in-dialog analytic crosstalk path —
  still **21 checks / 30 commands**. Green on 0.21.2 + 1.1.1 + python3.

## [0.39.0] — 2026-07-09 — Multi-design bundle composer, geometric slice (§2 phase C)

### Added
- **Bundle engine** (`emstudio/wire/bundle.py`, pure math, Qt-free): packs an
  ordered list of member constructions (any mix — coax, twisted pair, single
  wire, litz; each a circular envelope) into a compact bundle cross-section:
  deterministic largest-first **tangency packing** (every candidate position is
  a closed-form tangency point — no scanning) + **minimal-enclosing-circle
  recentering**. Exact on the classic constructions (2 side-by-side → OD 2×,
  3 triangle → 2.1547×, 1+6 hex → OD 3× with fill 7/9); the worst small-n case
  (n = 4 rhombus vs the optimal square) is a documented +13 %. `Bundle` dataclass
  with qty expansion, overall jacket, core/finished OD, fill factor, weight
  roll-up and a spec table. Envelope rules per member kind (twisted pair = 2s,
  its rotating circle). Member-to-member **RLGC/crosstalk is explicitly
  deferred** to its own FastHenry + electrostatic-C de-risk session — this
  slice ships the validated geometry.
- **Bundle page in the Cable Designer** (5th Construction entry): a member
  table (label / envelope OD / qty / kind), an **"Add last construction"**
  button that grabs the envelope of whatever was last computed on the other
  pages (litz/wire finished OD, coax 2b with a no-jacket note, twisted pair
  2s), jacket controls, the packed cross-section (colored by member kind),
  core/finished OD + fill summary and the spec tab.

### Validation
- Packing **de-risked in scratch first**: the naive first-member-at-origin +
  angular-scan approach measured n = 2 at R = 3 (lopsided) and took 5 s for 40
  members; the shipped tangency + MEC algorithm is exact for n = 1/2/3/7 and
  packs 40 members in 0.06 s. `cable.py` grows 15 checks: exact equal-circle
  anchors (R = 1/2/2.1547/3), the n = 4 +15 % compactness bound, 7-hex fill
  = 7/9, no-overlap + containment invariants on three unequal mixes,
  determinism + input-order mapping, the 7×2.5 mm Bundle roll-up (core 7.5 /
  finished 9.5 mm), the twisted-pair 2s envelope rule and the spec's honest
  coupling note. `smoke.py` Qt-free 7-hex check; `gui_smoke.py` cable check
  extended to the bundle page (7-hex OD in-dialog + the grab-last-construction
  flow) — still **21 GUI-smoke checks / 30 commands**. Green on 0.21.2 +
  1.1.1 + python3.

## [0.38.0] — 2026-07-09 — Twisted-pair analytics — Cat5e/Cat6-anchored (§2 phase B)

### Added
- **Twisted-pair engine** (`emstudio/wire/twisted_pair.py`, pure math, Qt-free):
  differential/odd-mode Z0 from the **exact two-wire acosh line** (valid at all
  spacings — the familiar ln(2s/d)/276·log10 forms are +5.3 % at s/d = 2 and are
  not used) + **Lefferson (1971) twist/insulation effective permittivity**
  (εeff = 1 + q(εr−1), q = 0.25 + k·θ², k = 4e-4 film / 1e-3 soft, **θ in
  DEGREES** — the model's dominant failure mode; two public implementations
  evaluate radians and erase the measured ~30 % Z0 reduction at 45°, and the
  gate pins the degrees value AND rejects the radians one), θ = atan(T·π·s),
  VF/C′/L′, wire-length factor 1/cos θ, proximity-exact two-wire conductor loss
  (R′ = (2Rs/πd)·x/√(x²−1)) + dielectric loss, the **RDRE shielded-pair form**
  (thin-wire, d/s ≤ 0.4 flagged) and the datasheet identity `z0_from_c_vf`.
  `analyze()` report dict with an honest `eps_eff_source` (datasheet **NVP**
  mode vs the Lefferson model). **Cat5e/Cat6 U/UTP presets** from primary
  datasheets (24/23 AWG, insulated ODs 0.993/1.029 mm, NVP 0.70).
- **Twisted Pair page in the Cable Designer** (4th Construction entry):
  geometry + insulation class + twist lay + NVP/Lefferson εeff switch +
  optional shield (STP), Z0-vs-lay and attenuation-vs-f plots, two-wire
  cross-section, spec table, and explicit warnings (q > 1 fit regime,
  thin-wire limit, > 50° breakage).

### Validation
- **De-risked first** (per methodology): a 4-agent research workflow pulled the
  Lefferson model (IEEE Trans. PHP-7(4) 1971 via convergent reproductions: the
  Qucs technote eqs. 13.7-13.11, Keller/Springer 2023, a paper-in-hand Usenet
  thread that settled the DEGREES convention against measurement), Cat5e/Cat6
  primary datasheets/patents, printed test vectors, and the RDRE shielded-pair
  form anchored to **Miller's exact BSTJ capacitance tables**; an adversarial
  cross-check recomputed ~40 anchors, found the radians bug in two public
  implementations (gated against), and confirmed the Cat5e geometry lands in
  the 100 ± 15 Ω band only with NVP-derived εeff. A scratch prototype
  reproduced every anchor before repo code.
- `tests/validation/cable.py` grows 30 checks: two-wire kernel 157.926 Ω;
  TEM identities exact; the Lefferson worked example (59.4 Ω / 9.42 tpi /
  VF 0.385, 35° → 53.4 Ω); the degrees control (**89.03 Ω, NOT 94.90**);
  45°-film 30.7 % reduction; q>1 boundary flags; magnet-wire pin 32.64 Ω +
  monotonicity in Lefferson's 10-85 Ω range; **Cat5e 107.7 Ω / Cat6 99.9 Ω in
  the 100 ± 15 Ω fitted band**, C′ 44.2 pF/m vs Belden 49.2 ± 15 %, VF 0.70,
  attenuation one-sided ≤ 22.0/19.8 dB/100 m; shielded form vs **Miller exact**
  at d/s = 0.1/0.2/0.4/0.6 (+0.08/+0.41/+2.1/+5.1 %), 1/√ε scaling exact,
  D→∞ limit, mode identity Z_odd = Z_diff/2, thin-wire flag; the 120/78-Ω
  data-cable C·VF identities (120.3/118.5/78.2 Ω). `smoke.py` Qt-free Cat6 +
  degrees checks; `gui_smoke.py` cable check extended to the twisted-pair page
  (Cat6 preset in-dialog + degrees-correct custom geometry) — still **21
  GUI-smoke checks / 30 commands**. Green on 0.21.2 + 1.1.1 + python3.

## [0.37.0] — 2026-07-09 — Cable Designer UI: Litz | Coax | Single Wire (§2 phase A)

### Added
- **Cable Designer dialog** (`emstudio/ui/cable_dialog.py`) — the Litz / Wire
  Designer shell generalized with a top-level **Construction selector**
  (Litz / stranded Types 1–9 · Coax · Single wire) over the shared
  Cross-Section / RF-AC / Spec tabs. The litz page is the existing designer,
  unchanged. Command id stays `EMStudio_LitzDesigner` (saved toolbars keep
  working); menu text is now **Cable Designer**; `emstudio/ui/litz_dialog.py`
  remains as a back-compat shim. Still **30 commands**.
- **Coax page** — drives the v0.36 analytic TEM engine (`wire/coax.py`):
  Z0/VF/C′/L′/TE11-cutoff + conductor/dielectric attenuation at a report
  frequency, an annulus cross-section, log-log attenuation curves (1 MHz–10 GHz,
  cutoff marked) and a datasheet-style spec table. **RG-58C/U and RG-142B/U
  geometry presets** (`coax.PRESETS`, primary-datasheet values incl. the 0.94×
  stranded-centre effective diameter) and dielectric presets. **Run full-wave
  verify** submits the same (2a, 2b, L) line to the shipped Palace coax
  lumped-port backend (`run_coax`) off the GUI thread and reports the
  matched-line |S11| + the S21-phase velocity factor vs 1/√εr. RG-58 reference
  run: **worst |S11| −31.2 dB, full-wave VF 0.6660 vs analytic 0.6667 (−0.09 %)**.
- **Single-wire page** — solid conductor (AWG/mm/mil) + insulation
  (PVC/PE/PTFE/enamel + wall), reusing the litz analytics with **`ops=[]`**:
  Rdc, exact-Kelvin Rac/Rdc, ampacity, cross-section, spec and the PDF report.

### Fixed
- **Single-conductor Rac/Rdc** (`wire/litz.py`): the internal-proximity term now
  correctly **vanishes for n_strands == 1** — a lone conductor has no other
  strands to bathe it in a transverse field, and its own current redistribution
  IS the Kelvin skin term (the old formula over-reported a solid wire's Rac by
  ~47 % at 1 MHz). The external winding-field term still applies. No shipped
  construction could reach n = 1, and multi-strand results are byte-identical
  (frozen v0.36 regression anchors in the gate).
- Honest spec sheet for `ops=[]`: titled "Wire construction spec" with a
  "solid wire" type row (no litz-type claim). HELP's stale "(dialog button
  coming)" for current sharing removed — the button shipped long ago.

### Validation
- `tests/validation/cable.py` grows 11 checks: PRESETS reproduce the gated
  RG-58 50.0 Ω / 101 pF/m and RG-142 48.0 Ω / VF 70 % numbers; single-wire
  Rdc == 1/(σA) exactly + the **AWG-10 handbook 3.277 mΩ/m** anchor;
  Rac/Rdc == `round_wire_ac_factor` to 1e-12 across 1 kHz–10 MHz; the external
  proximity term still applies at n=1; **frozen Type-2 20×5 AWG-38 anchors**
  prove n≥2 byte-identical; finished OD identity; 20–60 A AWG-10 ampacity
  window; honest wire spec. `report_pdf.py` renders an `ops=[]` wire PDF.
  `smoke.py` adds Qt-free preset + single-wire checks. `gui_smoke.py` adds the
  **cable-designer dialog check** (litz summary → RG-58 preset in-dialog →
  full-wave kwargs marshaling → the verify read-out formatter on a synthetic
  matched line → AWG-10 wire): **21 GUI-smoke checks / 30 commands**, green on
  0.21.2 + 1.1.1 + python3. The end-to-end Palace verify path was additionally
  exercised for real with the RG-58 preset (the −31 dB / −0.09 % numbers above);
  `coax_palace.py` re-run green.

## [0.36.0] — 2026-07-09 — Cable Designer coax analytics engine (§2 phase A start)

### Added
- **Coax TEM analytics engine** (`emstudio/wire/coax.py`) — the Qt-free engine
  slice of the §2 Cable Designer (engine-then-dialog, the §4 small-antenna
  precedent): Z0, velocity factor, C′/L′ per length, TE11 cutoff, and skin-effect
  conductor + dielectric attenuation (dB/100 m) from the geometry
  (a, b, ε_r, tanδ), plus an `analyze()` report dict and a dielectric preset table
  (solid PE / PTFE / foam PE / air). `coax_z0_ohm` matches the shipped,
  Palace-gated `writer.coax_z0` to <1e-6 Ω.

### Validation
- New gate `tests/validation/cable.py` (python3 + freecadcmd) anchored on the
  **primary datasheets** pulled in a de-risk research pass (Belden 8262 RG-58C/U;
  Belden UK / Pasternack RG-142B/U; MIL-DTL-17 cross-checks): RG-58 Z0 = 50.0 Ω
  via the classic **0.94× stranded-centre effective diameter** (physical envelope
  = the documented 47.5 Ω — both gated), VF 66.7 %, C = 100.1 vs 101 pF/m, TE11
  cutoff ~34 GHz; RG-142 geometry = **48.0 Ω** (honestly at the bottom of the MIL
  50 ± 2 window — the canonical 0.037″/0.116″ dimensions do not give exactly 50);
  smooth-conductor attenuation in **55–100 %** of the braided datasheet values at
  10/100/400 MHz (the smooth model under-estimates braid/tinning — documented,
  one-sided gate) with exact √f conductor-loss scaling; TEM identity
  Z0 = √(L′/C′). `smoke.py` adds a Qt-free RG-58 check. Green on 0.21.2 + 1.1.1 +
  python3 (30 commands / 20 GUI-smoke checks — engine slice, no new command).

### Notes
- §2 phase A continues next: the Construction-selector UI (Litz | Coax | Single
  Wire …), single-wire construction (near-free reuse of the litz analytics), the
  "Full-wave verify" hook into the shipped Palace `run_coax`, and the RG-58/RG-142
  presets in the dialog. tanδ values are standard-reference (no datasheet
  publishes them) — documented in the module.

## [0.35.0] — 2026-07-08 — Okumura-Hata / COST-231 empirical models (§6 phase D cont.)

### Added
- **Empirical land-mobile path-loss models** (`emstudio/coverage/empirical.py`) —
  the classic macro-cell clutter models, formulas confirmed against the primary
  sources during a de-risk research pass (Hata 1980; **COST 231 Final Report ch. 4
  eqs 4.4.1–4.4.4**; Rappaport 2e): **Okumura-Hata** (150–1500 MHz; urban
  small/medium + large-city a(hm) variants, suburban −2(log f/28)²−5.4 and open
  −4.78(log f)²+18.33 log f−40.94 corrections) and **COST-231-Hata** (1500–2000 MHz;
  a(hm) always the small/medium form per the Final Report, metropolitan via
  Cm = 3 dB). `empirical_loss_db` dispatches by frequency; validity ranges stated,
  not enforced (warn-don't-block philosophy).
- **`coverage_grid(model="hata", environment=…)`** — a third coverage mode (urban /
  urban_large / suburban / open; the environment category IS the clutter model; DEM
  ignored). The **Area Coverage Map dialog** gains the "Hata / COST-231
  (150 MHz–2 GHz)" model + an **Environment** picker.

### Validation
- `tests/validation/coverage.py` adds: a(hm) small/medium = 1.291 dB @ 900 MHz/2 m;
  the large-city a(hm) ≈ 0 at the 1.5 m reference height; the **externally verified
  worked example** 900 MHz/100 m/2 m/4 km urban → **137.05 dB** (arithmetic
  re-verified against the published calculator example); the distance slope
  (44.9−6.55 log hb)·log 2 (the Patwari 35.2249 coefficient); the environment
  vector 151.02/141.08/122.52 dB + the urban > suburban > open ordering; three
  COST-231 primary-formula regression vectors (139.20/149.45/158.28 dB); the
  frequency dispatch; and the heatmap wiring (probe cell == Ptx − L(d) **exactly**;
  suburban stronger than urban everywhere). `smoke.py` Qt-free check; `gui_smoke.py`
  exercises the Hata model + environment path. Green on 0.21.2 + 1.1.1 + python3
  (30 commands / 20 GUI-smoke checks).

### Notes
- Honest scope: median (50%) loss, macro-cells (hb above rooftops), d 1–20 km;
  outside the fitted ranges the formulas extrapolate but are unvalidated; the
  1500 MHz Hata↔COST-231 hand-over has a small documented step. No land-use raster
  — the environment category is the clutter model. Remaining phase D: Causebrook /
  delta-Bullington, P.1546/P.452/P.2001, spherical-earth ground-wave (GRWAVE
  oracle). Site-name-free.

## [0.34.0] — 2026-07-08 — Bullington diffraction + two-ray on clear terrain paths (§6 phase D cont.)

### Added
- **Bullington equivalent-knife-edge diffraction** (`propagation.bullington_loss_db`)
  — the classic construction: extend the horizon ray from each terminal (to its
  worst-slope obstruction), and their intersection forms ONE equivalent edge whose
  `J(v)` is the path's loss. Deliberately optimistic on multi-obstacle paths
  (documented). `terrain_profile_loss(method="bullington")` +
  `coverage_grid(diffraction="bullington")` + a 4th dialog Diffraction option.
- **Two-ray plane-earth on clear terrain paths** —
  `coverage_grid(ground_reflection=True)` (+ a dialog checkbox): on geometrically
  CLEAR paths (no terrain above the direct ray) the two-ray plane-earth switch
  **replaces** the near-grazing knife-edge term (which would double-count the
  ground), exactly mirroring the smooth-earth branch — closing the documented
  phase-B inconsistency ("terrain and smooth-earth modes disagree over flat
  ground"). Obstructed paths keep free-space + diffraction untouched. Default off
  (byte-identical).

### Validation
- `tests/validation/coverage.py` adds: Bullington vs **NTIA TR-26-580** (Case 23
  2-edge 43.17 dB, Case 13 4-edge 46.22 dB, single-obstacle → J(v)=39.91,
  under-predicts vs EP, reversal symmetry, clear-path → 0); the **NTIA 6-edge
  near-grazing fixture for all three methods** (Bullington 9.767 / EP 38.04 /
  Deygout 39.42 dB); and the two-ray checks — **flat DEM + ground_reflection ==
  smooth-earth footprint EXACTLY (0.00 dB delta, plane-earth governing)** and
  shadowed (diffracted) cells unchanged. `smoke.py` adds a Qt-free Bullington
  anchor. Green on 0.21.2 + 1.1.1 + python3 (30 commands / 20 GUI-smoke checks).

### Notes
- Remaining phase D: Causebrook/delta-Bullington corrections, P.1546/P.452/P.2001 +
  clutter model breadth, and the deferred spherical-earth ground-wave (GRWAVE
  oracle). Site-name-free.

## [0.33.0] — 2026-07-08 — Multi-edge terrain diffraction (§6 phase D)

### Added
- **Multi-edge terrain diffraction** (`emstudio/coverage/propagation.py`) — the
  phase-B terrain mode used only the single dominant (Deygout) knife edge; a real
  profile has several. Adds the **recursive Deygout** method
  (`deygout_multiedge_loss_db` — pick the edge of largest diffraction parameter over
  the tx–rx chord, add its `J(v)`, then recurse on the two sub-paths, each
  re-referenced to its own chord) and the **Epstein–Peterson** method
  (`epstein_peterson_loss_db` — each interior edge diffracts over the chord joining
  its two neighbours). Both **reuse the shipped, already-validated single-edge kernel
  `knife_edge_loss_db` (ITU-R P.526 J(v)) byte-for-byte** — no new special functions.
- **`terrain_profile_loss(..., method=)`** dispatches `"single"` (default — the
  dominant single edge, byte-identical to earlier releases), `"deygout"` (recursive
  multi-edge) or `"epstein_peterson"`.
- **`heatmap.coverage_grid(..., diffraction="single")`** threads the method into the
  DEM terrain footprint; default `"single"` is byte-identical to v0.32.0 (existing
  coverage gate unchanged). The **Area Coverage Map dialog** gains a **Diffraction**
  selector (Single-edge / Multi-edge Deygout / Epstein–Peterson) in the Terrain group.

### Validation
- `tests/validation/coverage.py` adds the multi-edge chain gated against the **NTIA
  TR-26-580** worked cases (λ=0.2 m): the J(v) kernel (J(0)=6.0, J(1)=13.9,
  J(2.4)=20.5, J(−0.78)=0); a degenerate single obstacle → J(22.45)=39.91 dB (Deygout
  **and** EP), and equal to the shipped single-edge loss; **Case 23** (2-edge) Deygout
  73.29 dB / EP 70.52 dB; **Case 13** (4-edge) Deygout 99.88 dB / EP 95.71 dB; the
  Deygout≥EP ordering; **reversal symmetry** (tx↔rx); a cleared path → 0 dB; and the
  DEM wiring (multi-edge loss ≥ single-edge everywhere, strictly more behind two
  ridges). `tests/smoke.py` adds a Qt-free multi-edge check. Green on FreeCAD 0.21.2 +
  1.1.1 + python3 (still 30 commands / 20 GUI-smoke checks).
- **De-risked first** (per methodology): a research pass compared this slice against
  the spherical-earth ground-wave extension; multi-edge was chosen because it is
  cleanly gate-able against published worked examples and reuses the shipped J(v),
  whereas the spherical-earth-over-sea residue solver has no printed test vector
  (needs a bundled GRWAVE oracle — deferred). A scratch prototype reproduced every
  NTIA anchor before repo code.

### Notes
- Deygout here is **uncorrected** (no Causebrook term) — it over-estimates deep
  multi-edge shadows, Epstein–Peterson under-estimates; each method is gated against
  its own tabulated value, not a single "true" number. The default terrain mode stays
  single-edge. Deferred phase-D work: the spherical-earth ground-wave beyond ~100 km
  (needs a GRWAVE oracle to gate), two-ray ground reflection, and the P.1546/P.452/
  P.2001 + clutter model breadth. Bullington / Causebrook / delta-Bullington are a
  follow-up.

## [0.32.0] — 2026-07-08 — Multi-station service & interference (D/U) contours (§6 phase C cont.)

### Added
- **Multi-station D/U contours** (`emstudio/coverage/multistation.py`) — composes two
  or more single-station coverage footprints (the shipped `heatmap.coverage_grid`)
  onto **one shared lat/lon grid** and, per cell, thresholds the wanted-to-unwanted
  field-strength ratio (D/U) against an FCC/ITU protection ratio, classifying each
  cell **NO_SERVICE / INTERFERENCE_LIMITED / SERVED** by the standard **two gates**:
  Gate A (wanted field ≥ a protected/service threshold) and Gate B (D/U ≥ protection
  ratio). Adjacent-channel ratios may be negative (receiver selectivity) — D/U is not
  clamped.
- **Interferer aggregation** — `combine_fields_dbuv_m` offers **incoherent power sum**
  (`E = 10·log10(Σ 10^(Eᵢ/10))` dBµV/m; two equal fields add exactly `10·log10(2) =
  +3.0103 dB` — ITU-R BT.2265 / NTIA) and **worst-case** (the single strongest
  interferer — FCC OET-69 DTV policy).
- **Reference protection-ratio & service-threshold libraries** — source-tagged
  `PROTECTION_RATIOS` (FM co-channel 20 dB FCC 73.215; ITU-R BS.412 stereo 45 dB;
  AM/MF co-channel 26 dB FCC/Region 2; GE75 30 dB; DTV 15 dB; analog-TV 30 dB; …) and
  `SERVICE_THRESHOLDS_DBUV_M` (FM 60/57/54 dBµV/m; AM 66/54 dBµV/m). Region/method-
  dependent — presets, not hard-coded universals.
- **`service_contour`** (a wanted station vs its co-channel interferers) and
  **`best_server`** (a network view: each cell served by its strongest station, D/U vs
  the power-sum of the rest). Co-channel selection reuses the **§5 co-site** logic
  (`interference.in_band` / `du_ratio_db`). KML export of any D/U layer via the shipped
  `coverage.kml` primitives (`export_service_kml`).
- **Multi-Station Service / Interference dialog + command** (`EMStudio_MultiCoverage`,
  Tools group → **30 GUI commands**): an editable transmitter table, wanted-station +
  protection/service presets, power-sum/worst-case combine, ground-wave/auto model,
  and a map with Service-classified / D/U-ratio / field / best-server layers + KML.
- **`heatmap.coverage_grid`** gains an opt-in explicit-grid mode (`lats=`/`lons=`) so
  several stations can be evaluated on one common grid. Omitting them is **byte-
  identical** to the tx-centred box (existing gate unchanged).

### Validation
- `tests/validation/coverage.py` adds the multi-station chain: the power-sum combine
  anchors (two equal → +3.0103 dB, N → 10·log10(N), ITU-R BT.2265 34,33 → 36.539), the
  two-gate classify (an FCC OET-69 served/interfered worked cell), the source-tagged
  protection-ratio library (FM 20 dB, AM 26 dB = 20:1), an end-to-end two-station D/U
  map (high toward wanted / negative toward interferer; served + interference-limited
  cells), **D/U reciprocity** (swap wanted↔interferer → sign flip), power-sum ≤
  worst-case ordering, co-channel `channel_bw_hz` filtering, the best-server split, and
  KML export.
- `tests/smoke.py` adds a Qt-free multi-station check (power-sum combine + two-gate
  classify + protection-ratio library). `tests/gui_smoke.py` exercises the new dialog
  end to end (**20 checks**). Green on FreeCAD 0.21.2 + 1.1.1 + python3.
- **De-risked first** (per methodology): five parallel research agents pulled the exact
  FCC/ITU protection ratios + the field power-sum method from primary sources
  (47 CFR 73.182/73.215/73.509/73.620, ITU-R BS.412/BS.560/BT.655/BT.2265, NTIA), and a
  scratch prototype reproduced the composition math before any repo code.

### Notes
- Honest scope: the D/U composition inherits its per-station physics from the shipped
  footprints (auto = free-space/plane-earth ± DEM diffraction; ground-wave = P.368
  flat-earth, ~100 km). Protection ratios are regulatory/planning reference values,
  region- and method-dependent (documented per preset). Station locations/frequencies/
  ground are user-supplied; no specific sites are referenced.

## [0.31.0] — 2026-07-07 — LF/MF ground-wave propagation (ITU-R P.368) (§6 phase C)

### Added
- **LF/MF ground-wave (surface-wave) model** (`emstudio/coverage/groundwave.py`) — the
  band below ~30 MHz AJ called out, where a vertically-polarised wave clings to the
  earth and the ground's conductivity/permittivity set the decay rate. Implements the
  **ITU-R P.368 / Norton flat-earth** theory exactly as in the ITU *Handbook on Ground
  Wave Propagation* (R-HDB-59, 2014): complex permittivity `ε_c = ε_r − j·60λσ`, the
  complex **numerical distance** `ρ = −j(πR/λ)(ε_c−1)/ε_c²`, the attenuation function
  `|A| = (2+0.3ρ)/(2+ρ+0.6ρ²)`, and the P.368 field reference (a short vertical
  monopole over perfect ground radiating 1 kW → **300 mV/m at 1 km**, CMF 300 V).
  Ground presets are **ITU-R P.368 Table 2** (sea water … very dry ground).
- **Millington mixed-path method** (`groundwave.millington_field_dbuv_m`) — combines
  homogeneous-path fields over segments of different conductivity (e.g. land/sea) by
  the forward+reverse (reciprocity) average, so a land↔sea swap gives the same field
  and a better-conducting far segment "recovers" the field.
- **Ground-wave coverage mode** — `heatmap.coverage_grid(model="ground_wave",
  ground=(ε_r, σ))` produces an LF/MF field-strength footprint over homogeneous
  ground (a smooth-earth model — the DEM/heights are not used). Default `model="auto"`
  is byte-identical to v0.30.0 (existing gate unchanged).
- **Coverage dialog** gains a **Propagation model** selector (Auto vs Ground-wave
  LF/MF) and a **Ground type** picker (P.368 Table 2), with the map title/stats noting
  the model.

### Validation
- `tests/validation/coverage.py` now also gates the ground-wave model against the ITU
  Handbook's own worked chain: worked example 1 (σ=5e-5, ε_r=15, 2 MHz, 20 km → |ρ|≈26,
  |A|≈0.0226) and example 2 (1 MHz, medium ground, 100 km → |ρ|≈43.5, field ≈31.6
  dBµV/m); the `|A|→1` (ρ→0) and `|A|→1/(2ρ)` (ρ→∞) asymptotes; the P.368 300 mV/m /
  300 V normalization; the sea > wet > dry and lower-frequency-goes-farther orderings;
  and Millington single-segment degeneracy + reciprocity + bracketing. `tests/smoke.py`
  gains a Qt-free ground-wave check; `tests/gui_smoke.py` exercises the ground-wave
  dialog path. Green on FreeCAD 0.21.2 + 1.1.1 (headless + offscreen GUI) and python3.
  *(De-risked first: five parallel research agents nailed the ITU-R/Norton formulas +
  worked examples from primary sources; a scratch prototype reproduced them before any
  repo code was written.)*

### Scope / honesty
- Flat-earth surface wave, valid to ~100 km; beyond that curved-earth diffraction
  dominates and this model over-attenuates (a spherical-earth residue series is a later
  slice). Ground-wave mode is smooth-homogeneous-earth; it does not use terrain.

## [0.30.0] — 2026-07-07 — Area coverage maps: DEM import, terrain shadowing & KML (§6 phase B)

### Added
- **DEM import with no heavy geo dependency** (`emstudio/coverage/terrain.py`).
  Reads SRTM/NASADEM **`.hgt`** tiles directly (big-endian int16, north-up, 1° tile
  corner from the filename; SRTM3 1201² / SRTM1 3601²) and a **minimal pure-python
  GeoTIFF** reader for the common single-strip uncompressed/DEFLATE case
  (`ModelPixelScale` + `ModelTiepoint` georeferencing; stdlib `zlib`). A `DEM`
  mosaics one or more tiles and answers `elevation(lat, lon)` by bilinear
  interpolation. LZW/tiled/multi-band GeoTIFFs raise a clear "use .hgt or
  `gdal_translate`" message — no GDAL/rasterio needed (they're absent from FreeCAD's
  bundled Python).
- **Great-circle geodesy** (`emstudio/coverage/geodesy.py`): haversine distance,
  initial bearing, destination, slerp interpolation, path sampling, and the
  effective-earth-radius (4/3) **bulge**.
- **Terrain path-profile extraction** (`terrain.path_profile`): samples the great
  circle from the transmitter to a point, looks up the DEM under each sample, and
  adds the earth bulge, feeding the shipped `propagation.terrain_profile_loss`
  (single-edge Deygout) so hills shadow the result.
- **Antenna-pattern modulation** (`emstudio/coverage/pattern.py`): `AzimuthPattern`
  takes the horizontal cut from a NEC2/openEMS `FarFieldResult` (at a take-off
  elevation + a compass orientation), or omni at the peak gain.
- **Area coverage heatmap for one station** (`emstudio/coverage/heatmap.py`):
  `coverage_grid` computes received power (dBm) and field strength (dBµV/m) over a
  lat/lon grid. Two modes on one path — **smooth earth** (no DEM: free-space
  switching to two-ray plane-earth d⁴ beyond the breakpoint; degenerates *exactly*
  to a link budget over free-space loss) and **terrain-aware** (with a DEM). Reports
  coverage-fraction above a threshold.
- **KML export** (`emstudio/coverage/kml.py`): a Google-Earth `GroundOverlay` — a
  colour-mapped PNG (matplotlib, lazy-imported) draped over the grid's lat/lon box
  with a transmitter placemark. The KML document is a pure-string build (gate-checked
  without any image library).
- **Area Coverage Map dialog + command** (`EMStudio_Coverage`, in the Tools group →
  **29 GUI commands**): transmitter placement, grid/metric/threshold/k-factor,
  optional DEM browse, optional far-field-pattern CSV, a heatmap map view with
  colour bar + stats, and Export-KML. Transmitter location is user-supplied; no
  specific sites referenced.

### Validation
- New gate `tests/validation/coverage.py` (python3): synthesizes DEM fixtures (a
  Gaussian hill in `.hgt` and in uncompressed **and** DEFLATE GeoTIFF), then checks
  geodesy vs known values (incl. London–Paris 343.5 km), `.hgt`/GeoTIFF round-trip +
  bilinear-vs-analytic (<1.5 m), the hill as the controlling Deygout edge, earth
  bulge increasing loss, the **exact EIRP−FSPL degeneracy** of a cleared omni link,
  plane-earth governing beyond the breakpoint, a **DEM ridge shadowing** cells behind
  it, directional-pattern lobing, and a well-formed KML GroundOverlay + PNG.
- `tests/smoke.py` gains a Qt-free coverage-engine check (geodesy + `.hgt` round-trip
  + heatmap degeneracy + KML XML); `tests/gui_smoke.py` gains the coverage-dialog
  path → **19 checks**. Green on FreeCAD 0.21.2 + 1.1.1 (headless smoke + offscreen
  GUI) and python3.

## [0.29.0] — 2026-07-07 — Grouped toolbars/menus + expanded antenna-builder scope

### Changed
- **Toolbar & menu reorganised into logical groups.** The 28 commands are no longer
  one long strip: `commands.COMMAND_GROUPS` drives one toolbar + one EMStudio submenu
  per group — **Analysis** (analysis/material/port/coil, solvers, run/sweep),
  **Templates** (antennas · waveguide & RF · magnetics, separated), **Tools** (Litz,
  Small-Antenna, Isolation, Co-site, Link Budget), **Setup** (Detect/Install). InitGui
  builds them from that single source of truth; a smoke guard asserts the groups cover
  exactly the registered commands (no orphans, no command in two groups). Green on
  FreeCAD 0.21.2 + 1.1.1.

### Roadmap (spec only — no code)
- **Expanded the §1 AI-Antenna-Builder type library** at AJ's request: **phased &
  steered arrays** (geometry/spacing/taper/scan-angle, mutual-coupling via the shipped
  isolation matrix); a first-class **RFDF** subsystem (Adcock/Watson-Watt amplitude
  comparison; **linear / circular / correlative interferometry**; pseudo-Doppler /
  **commutated CDAA**; ambiguity & accuracy); **multi-band / multi-frequency** antennas
  and — as AJ asked — a **combiner / diplexer matching-network recommender** for
  feeding several band-specific antennas (e.g. VHF+UHF HDTV) on one line, reporting
  per-branch insertion loss / isolation / combined VSWR; plus **fractal**, **slot**,
  **cone/biconical/discone**, spiral/Vivaldi/DRA/leaky-wave/Luneburg families. Recorded
  in ROADMAP §1 (phasing C/D/E). *(One term, "lebaric", is read tentatively as Luneburg
  lens — flagged for confirmation.)* The antenna builder remains the LAST epic per AJ's
  build order (so it wraps the finished feature set); these are captured now.

## [0.28.0] — 2026-07-07 — Point-to-point propagation / link budget (§6, phase A)

### Added (validated)
- **Propagation models** (`emstudio/coverage/propagation.py`, new `coverage`
  package): the analytic point-to-point path-loss library, each with its stated
  valid regime — **free-space** (Friis), **single knife-edge diffraction** (ITU-R
  P.526 J(v) + the Fresnel diffraction parameter), **two-ray plane-earth** (d⁴ law +
  breakpoint), the **ITU field-strength** relation from EIRP (dBµV/m, for broadcast
  contours), a **terrain-profile** loss via the first-order (Deygout) dominant knife
  edge, and a **link budget** (received power + fade margin). Pure-python, Qt-free.
- **Point-to-Point Link Budget** dialog + toolbar command
  (`emstudio/ui/link_dialog.py`, `EMStudio_LinkBudget`): link inputs → path loss
  (free-space vs plane-earth, breakpoint-aware), received power, fade margin and
  field strength, with a path-loss-vs-distance plot. **28 GUI commands.**

### Validated / gated
- **New gate `tests/validation/propagation.py`** (python3): FSPL 81.98 dB @ 1 km/
  300 MHz; knife-edge J(0)=6.0 / J(1)=13.9 / J(2.4)=20.6 dB and clear-path 0;
  plane-earth d⁴ (+12 dB per doubling, 80 dB @ 1 km/10 m/10 m); field strength
  104.8 dBµV/m @ 1 kW EIRP/1 km (matches P_EIRP(dBW)+74.8−20log10(d_km)); terrain
  single-edge diffraction over a synthetic hill; link budget. `tests/smoke.py` adds
  a Qt-free engine check; `tests/gui_smoke.py` (now **18 checks**) adds the dialog.
  Green on FreeCAD 0.21.2 + 1.1.1.

### Notes
- Starts **ROADMAP §6 (geographic coverage / propagation)** with the analytic
  point-to-point core. Next: phase B — DEM import (SRTM/ASTER), path-profile
  extraction over real terrain, and area coverage heatmaps + KML; then LF/MF
  ground-wave (ITU-R P.368) and the model library. Transmitter locations are
  user-supplied; no specific sites are referenced.

## [0.27.0] — 2026-07-07 — Frequency-plan optimizer (§5, phase C — §5 complete)

### Added (validated)
- **Frequency-plan optimizer** (`emstudio/cosite/interference.py`): searches
  transmit-channel assignments that minimise co-site interference. `plan_cost()`
  scores a plan (weighted IMD hits + desensitization + co-channel clashes, plus a
  severity term); `optimize_frequency_plan()` retunes the tunable transmitters over
  candidate channel lists — exhaustive when the space is small, greedy
  coordinate-descent otherwise — and returns the best plan with before/after cost.
- **"Optimize TX frequencies"** button in the Co-site Interference Calculator: grids
  each transmitter ±8 channels around its current frequency, applies the best plan
  to the table and re-analyses, showing the retune and the cost drop.

### Validated / gated
- `tests/validation/cosite.py` extended: a dirty plan (2f1−f2 landing on a robust
  victim) is driven to **cost 0** by the exhaustive optimizer (16 plans evaluated),
  which reassigns a carrier off the collision. `tests/smoke.py` adds an optimizer
  check; `tests/gui_smoke.py` exercises the dialog's Optimize button. Green on
  FreeCAD 0.21.2 + 1.1.1.

### Notes
- Completes **ROADMAP §5 (co-site interference)** — phase A isolation matrix
  (v0.26.0) + phase B interference calculator (v0.25.0) + phase C frequency-plan
  optimizer (this). Next epic: §6 geographic coverage / propagation (a large new
  subsystem — de-risk a propagation model vs an ITU worked example first). Radio
  sets stay generic / user-supplied.

## [0.26.0] — 2026-07-07 — Antenna isolation matrix from NEC2 (§5, phase A)

### Added (validated)
- **Antenna-to-antenna isolation/coupling matrix** (`emstudio/cosite/isolation.py`):
  the device-level input to the co-site calculator, extracted from NEC2 with the
  **Y-matrix method** — drive each of N wire antennas in turn with a 1 V source and
  leave the others as continuous (shorted) wires, read each feed-segment current →
  a column of the admittance matrix Y; invert Y → Z, convert Z → S, isolation
  `= -20log10|S_ij|`. Reciprocity (`Z_ij == Z_ji`) is a built-in self-check.
  Honours the solver's GroundType. `isolation_pairs_db()` feeds the result straight
  into `interference.analyze_site(isolation_db=...)`.
- **Co-site Antenna Pair template** + **Antenna Isolation Matrix** command
  (`emstudio/templates/cosite_pair.py`, `EMStudio_TemplateCositePair` /
  `EMStudio_IsolationMatrix`): two parallel λ/2 dipoles at 0.5 λ, with a one-click
  isolation extraction that pops the matrix + mutual impedances. **27 GUI commands.**

### Validated / gated
- **New gate `tests/validation/isolation_nec2.py`** (freecadcmd): two λ/2 dipoles at
  0.5 λ → **|S21| −13.78 dB** (isolation 13.8 dB), **Z21 −15.0 − j28.0 Ω** vs the
  Balanis parallel-dipole table (−12.5 − j29.9 Ω, ~10%), driven-element Z11 ≈ 72 Ω,
  and **reciprocity error 1e-14**. `tests/gui_smoke.py` (now **17 checks**) adds the
  isolation solve loop. All green on FreeCAD 0.21.2 + 1.1.1.

### Notes
- Completes ROADMAP §5 phases A + B: the isolation matrix (this) now supplies the
  per-pair coupling the interference calculator (v0.25.0) consumes. Next: §5 phase C
  (frequency-plan optimizer) or §6 coverage/propagation. Radio lists / antenna sets
  are generic / user-supplied.

## [0.25.0] — 2026-07-07 — Co-site interference calculator (§5, phase B)

### Added (validated)
- **Co-site interference engine** (`emstudio/cosite/interference.py`): the
  deterministic system-level EMC calculator. Over a list of co-located radios
  (each a transmitter and/or receiver) plus the antenna-to-antenna isolation it
  computes the four classic co-site mechanisms — **intermodulation** (product
  frequencies at integer combinations of the carriers + levels via the
  intercept-point relation `P = Σ|aᵢ|Pᵢ − (N−1)·IPₙ`), **receiver
  desensitization** (strong off-channel carrier past the front-end blocking
  level), **broadband transmitter noise** into a victim's passband, and
  **frequency-plan clashes** (co-channel carriers with a D/U ratio). Pure-python,
  Qt-free.
- **Co-site Interference Calculator** dialog + toolbar command
  (`emstudio/ui/cosite_dialog.py`, `EMStudio_Cosite`): an editable radio table +
  isolation/junction-IP3/order inputs → a text report and a **frequency-map** plot
  (transmit carriers, receiver passbands, and intermod products at a glance).
  **25 GUI commands.**

### Validated / gated
- **New gate `tests/validation/cosite.py`** (python3): IMD product frequencies
  (two-tone 2f1−f2/2f2−f1, sum/difference, three-tone f1+f2−f3); the
  intercept-point IMD level (two equal −10 dBm tones, OIP3 +30 → IMD3 −90 dBm;
  unequal tones); received power = tx − isolation; broadband-noise integration;
  and the whole-site analysis (a 2f1−f2 product landing on a victim receiver,
  desensitization margin, co-channel D/U).
- `tests/smoke.py` adds a Qt-free co-site engine check; `tests/gui_smoke.py`
  (now **16 checks**) adds the calculator dialog construct/analyze. All green on
  FreeCAD 0.21.2 + 1.1.1.

### Notes
- ROADMAP §5 phase B (the deterministic interference calculator). Phase A — the
  antenna-to-antenna **isolation matrix** from the multi-port field solvers — is
  de-risked (nec2c Y-matrix method: two λ/2 dipoles at 0.5λ → |S21| −13.78 dB vs
  the Balanis mutual-impedance table) and is the next slice; its output feeds this
  calculator's per-pair isolation. Radio lists are generic / user-supplied.

## [0.24.0] — 2026-07-07 — NEC2 monopole over ground: VLF/LF characterization (§4)

### Added (validated)
- **NEC2 ground modeling** (`emstudio/solvers/nec2/writer.py`): the NEC2 backend
  can now drive a **monopole/antenna over a ground plane** at LF/VLF. New
  `SolverNEC2.GroundType` — *None (free space)* (default, unchanged), *Perfect
  (PEC image)* (`GE 1`/`GN 1`), or *Finite (Sommerfeld)* (`GN 2` with
  `GroundEpsilonR`/`GroundConductivity` — real earth loss). A wire whose base sits
  on z=0 is **fed at its base segment** when a ground is present (monopole
  convention); free-space analyses keep the center feed and are **byte-identical**
  to before.
- **Monopole-over-ground template** + toolbar command (`Template: Monopole over
  Ground (VLF/LF)`, `emstudio/templates/monopole.py`): a base-fed short λ/10
  vertical mast at 100 kHz, perfect ground by default (switch the solver's
  `GroundType` to *Finite* for earth loss). **24 GUI commands.**

### Validated / gated
- **New gate `tests/validation/monopole_nec2.py`** (freecadcmd) — the first
  **VLF/LF** NEC2 validation (the prior NEC2 point was 296 MHz free-space):
  - short λ/10 monopole, **perfect ground → Re(Zin) 4.02 Ω** (analytic radiation
    resistance Rr = 40π²(h/λ)² = 3.95 Ω), strongly capacitive (−570 Ω);
  - λ/4 monopole, perfect ground → **39.5 + j22.6 Ω** (textbook 36.5 + j21);
  - short λ/10 monopole, **finite average ground (εr 13, σ 0.005 S/m) → Re 79.6 Ω,
    radiation efficiency ≈ 5 %** — the defining VLF ground-loss reality.
- `tests/smoke.py` adds a Qt-free ground-card unit check (proves free space stays
  `GE 0`/center-feed byte-identical; ground opt-in emits `GE 1`/`GN` + base feed).
- `tests/gui_smoke.py` (now **14 checks**) adds the monopole-over-ground solve loop
  under a real (offscreen) FreeCAD. Dipole gate re-run green (no regression). All
  green on FreeCAD 0.21.2 + 1.1.1.

### Notes
- Completes the core of ROADMAP §4 (VLF/LF → mmWave honest multi-method span):
  analytic small-antenna models + dialog + band→method picker (v0.22–0.23) **and**
  NEC2-with-ground for the wire/monopole structure (v0.24). De-risked against nec2c
  1.3.1. Buried radials need NEC-4/`GD` (nec2c lacks it) — model counterpoises as
  slightly-elevated wires. Next: §5 co-site interference.

## [0.23.0] — 2026-07-07 — Small-Antenna Designer dialog + band→method picker (§4)

### Added (validated)
- **Small-Antenna Designer** dialog + toolbar command (`Small-Antenna Designer
  (VLF/LF)`, `emstudio/ui/small_antenna_dialog.py`): the analytic analogue of the
  Litz designer for the electrically-small regime. Left column — antenna type
  (short monopole / dipole / small loop), frequency (with representative VLF/LF/MF
  band presets, e.g. VLF 24 kHz / LF 40 kHz), geometry, and the loss
  budget. Right tabs — Predicted Performance (Rr, effective height, efficiency,
  Chu Q/bandwidth, monopole loading), a dimension-annotated **2-D sketch** with the
  triangular current distribution, and the **Chu Q-limit** plot with the design
  point marked. Wraps the Qt-free `small_antenna.py` analytics (23 GUI commands).
- **Band → recommended-method picker** (`emstudio/antenna/band_picker.py`): the
  honest multi-method router. Maps a frequency (and optional antenna size) to the
  EMStudio method that is actually valid there — VLF/LF/MF → analytic small-antenna
  + NEC2-with-ground; HF→low-µW → NEC2 (wire) / openEMS / Palace; µW→mmWave →
  Palace / openEMS — each with a one-line rationale and the validity caveat stated
  up front. Full ITU band table (ELF…EHF). Deterministic core the dialog shows in a
  banner and the future §3 AI assistant will call.

### Validated / gated
- `tests/validation/small_antenna.py` extended: band classification (VLF/LF/UHF/EHF
  edges, 10 kHz floor), VLF→small-antenna+ground routing, 300 MHz→NEC2, 40 GHz→Palace,
  electrically-small size note, summary rendering.
- `tests/gui_smoke.py` (now 13 checks): the Small-Antenna Designer constructs and
  computes under a real (offscreen) FreeCAD on both 0.21.2 and 1.1.1 — a 24 kHz
  VLF-band monopole is confirmed electrically small with the band→method banner.

### Notes
- Continues ROADMAP §4 (VLF/LF → mmWave). Still pure analytic. The NEC2-driven LF
  monopole-over-ground capability (de-risked this session against nec2c: perfect
  ground `GE 1`/`GN 1` short-monopole Re(Zin) 4.03 Ω vs analytic Rr 3.95 Ω;
  finite-ground `GN 2` efficiency 100%→17%→4% for sea/avg/poor soil) is the next slice.

## [0.22.1] — 2026-07-07 — Small loop antenna (completes the small-antenna trio)

### Added (validated)
- **Electrically-small loop** in `small_antenna.short_loop` (the VLF/LF receive /
  direction-finding antenna; dual of the short dipole): Rr = 31171·N²·(A/λ²)²,
  effective height 2πNA/λ, Chu Q/efficiency. Gate checks the Balanis constant, the
  N² turns scaling, and he — completing the dipole/monopole/loop set.

## [0.22.0] — 2026-07-07 — VLF/LF electrically-small antenna analytics (§4 MVP)

### Added (validated)
- **Electrically-small antenna module** (`emstudio/antenna/small_antenna.py`) for
  **VLF/LF/MF characterization**, where antennas are a tiny fraction of a wavelength
  and the full-wave field solvers are impractical (the Chu-Harrington regime). Closed
  forms (Balanis/Kraus/Watt): short **dipole** and **monopole** radiation resistance
  (Rr = 20π²(L/λ)² / 40π²(h/λ)²), effective length/height, radiation efficiency from
  the loss budget, the **Chu minimum-Q / bandwidth** small-antenna guardrail, and the
  **series loading inductance** needed to resonate the capacitive reactance.
- **Gate** (`tests/validation/small_antenna.py`): matches the textbook results
  (short-dipole Rr 1.9739 Ω and monopole 3.9478 Ω at L=λ/10; monopole Rr = 2× dipole;
  Chu Q = 10 at ka=0.5; bandwidth (S−1)/(Q√S)). Honest VLF case: a 100 m monopole at
  30 kHz is electrically tiny (Rr 0.04 Ω, Chu Q ≈ 4040, needs a 48.5 mH loading coil).

### Notes
- First slice of ROADMAP §4 (VLF/LF → mmWave). Pure analytic, no solver. Follow-ons:
  NEC2 driven at LF with a ground/counterpoise model, a small-antenna dialog, and a
  band→recommended-method picker.

## [0.21.0] — 2026-07-07 — Palace general-BREP DRIVEN ports (circular waveguide)

### Added (validated)
- **General 3-D geometry for DRIVEN S-parameter analyses** — wave ports on
  **arbitrary closed solids**, not just axis-aligned boxes (the driven analogue of
  the v0.18.0 eigenmode BREP path). Any solid is exported to a BREP; its two end
  faces (perpendicular to the longest axis) are slab-tagged as wave ports and the
  rest is PEC. A non-box solid on a "Driven S-parameters" analysis now routes to
  this path automatically. **New Circular Waveguide template** on the toolbar
  (**22 GUI commands**).
- **Gate** (`tests/validation/circwaveguide_palace.py`): (1) a **WR-90 box exported
  as a BREP reproduces the validated box waveguide** — |S11| −68.9 dB, |S21|
  deviation 1.3e-4 dB across X-band (the control proving the mechanism); (2) a
  **circular waveguide** (R=30 mm, TE11 cutoff 2.928 GHz) is **evanescent below
  cutoff** (|S21| −50.8 dB at 2.5 GHz) and **propagates lossless above**
  (−0.0005 dB at 3.0/3.5 GHz) — the analytic proof that arbitrary CURVED port
  faces work. Palace's Mode-1 wave port finds the TE11 mode on the circular face
  automatically.

### Notes
- Additive / non-regression: `build_waveguide_model` falls back to the BREP path
  only for non-box solids (mirrors `build_cavity_model`); `run()` dispatches on
  `model["kind"]`, so the box waveguide and coax lumped-port paths run identical
  code. The BREP-driven mesher emits the SAME physical-group attributes (interior=1,
  port1=2, port2=3, walls=4) as the box mesher, so `build_driven_config` and
  `parse_sparams` are unchanged. Default FEM order for the BREP driven path is 2
  (order 3 is very slow per point on a curved guide, worst at below-cutoff points).
  All existing Palace gates re-ran green.

## [0.20.2] — 2026-07-07 — Quasi-static frequency-validity guard (auto-warn)

### Added
- **Auto-warn guard** (`emstudio/solvers/validity.py`): the magneto-quasistatic
  Elmer path now warns — via a report-view message, the solver log, and a banner in
  the Magnetics Results dialog — when a magnetics analysis is set up **outside the
  electrically-small regime** (largest dimension ≥ λ/10 at the operating frequency),
  where the quasi-static approximation (displacement current dropped) is no longer
  physical. The warning names the highest valid frequency for that geometry and
  points to the full-wave path (Palace/openEMS). It **never blocks** the run.
- **Gate** (`tests/validation/freq_guard.py`): the guard is silent for a 10 cm coil
  at 100 kHz–1 MHz, warns at 40 GHz, and the λ/10 boundary is physically correct
  (~300 MHz ceiling for a 0.10 m object). gui_smoke exercises it through the real
  GUI magnetics geometry path.

### Notes
- Honest scoping (see CAPABILITIES "Frequency range"): "DC → 40 GHz+" applies to the
  **full-wave** analyses (Palace gated to 57 GHz; openEMS/NEC2 broadband). The
  magnetics (Elmer) and cable-R/L (FastHenry) tools are quasi-static **by design** and
  low-frequency only — this guard makes that limit visible to the user rather than
  silently returning non-physical numbers.

## [0.20.1] — 2026-07-07 — Frequency-range validation (mmWave) + limitations documented

### Added (validated)
- **mmWave gate** (`tests/validation/mmwave_palace.py`): backs the "DC to 40 GHz and
  beyond" claim for the full-wave path. Palace reproduces closed-form cavity TE101 at
  **39.03 GHz (+0.003 %)** and **56.91 GHz (+0.002 %)**, and a WR-22 waveguide driven
  over **38–42 GHz** looks like a matched TE10 line (|S21| dev 5.4e-6 dB, |S11|
  −106 dB). The upper bound on full-wave analyses is mesh/memory, not a physics break.

### Documentation
- **`docs/CAPABILITIES.md` → "Frequency range & validity (DC → mmWave)"**: an honest
  per-engine table. Full-wave engines (openEMS FDTD, NEC2 MoM, Palace FEM) span HF→
  mmWave; the **quasi-static** engines (Elmer magnetics ~DC–few MHz, FastHenry R/L
  ~DC–low-GHz) are low-frequency **by design** and must not be used for radiating /
  electrically-large problems — the one hard limitation to know.
- **`docs/ROADMAP.md` → AI antenna builder "LLM backend"**: decision + recommended
  open-weight models for ajj3-brain (Free/Standard/Pro tiers), the "reliability comes
  from grammar-constrained decoding, not model size" note, and why we do **not** train
  a bespoke model (the LLM only maps text↔fields + writes explanations; all physics is
  deterministic).

## [0.20.0] — 2026-07-07 — Palace adaptive mesh refinement (AMR)

### Added (validated)
- **Adaptive mesh refinement (AMR)** for the Palace backend. Palace estimates a
  per-element error indicator, refines the elements carrying the largest share of
  the error, and re-solves — more accuracy per degree of freedom. Model-level, so
  it works for **eigenmode AND driven** analyses. Opt-in via two new `SolverPalace`
  properties: **`MeshRefinement`** (iterations, default **0 = off**) and
  **`RefinementTol`** (target error, default 0.01). Non-conformal refinement is
  used (mandatory for gmsh tetrahedra). The final adapted result lands in the same
  top-level `postpro/eig.csv` / `port-S.csv`, so the parsers are unchanged. Still
  21 GUI commands.
- **Gate** (`tests/validation/amr_palace.py`): on an Order-1 rectangular cavity
  (exact geometry → the coarse error is pure field discretization, the honest thing
  AMR reduces), turning AMR on moves the fundamental from **4.48927 GHz (0.32% vs
  the closed-form TE101 4.5038 GHz) to 4.50047 GHz (0.074% — 4.3× closer)** while
  the mesh grows from **2039 to 30151 elements** (element growth scraped from
  Palace's refinement log), ~58 s. Gate B runs the full FreeCAD cavity-template
  path with AMR enabled. (Cross-checked on the curved-wall cylindrical BREP cavity:
  coarse 0.36% → AMR 0.10%, unknowns 3931 → 37690 — AMR helps on curved geometry
  too.)

### Notes
- Opt-in and **byte-identical when off** (proven): all three config writers route
  through one `_apply_refinement` helper that injects `Model.Refinement` **only**
  when `MeshRefinement > 0`; with it 0 (the default) the config is unchanged, and
  all five existing Palace gates (`cavity`, `cylcavity`, `waveguide`, `coax`,
  `fastsweep`) re-ran green. `gui_smoke.py` gains an AMR opt-in round-trip check
  (11 checks).

## [0.19.0] — 2026-07-07 — Palace adaptive fast frequency sweep (driven S-parameters)

### Added (validated)
- **Adaptive fast frequency sweep** for the Palace driven analyses (waveguide
  wave ports + coax lumped ports). Palace builds a reduced-order model from a few
  full solves and interpolates a **dense** S-parameter grid — much faster over
  wide bands. Opt-in via two new `SolverPalace` properties: **`FastSweep`**
  (default off) and **`AdaptiveTol`** (default 1e-3). Still 21 GUI commands.
- **Gate** (`tests/validation/fastsweep_palace.py`): a WR-90 waveguide swept over
  a dense **41-point** grid (8–12 GHz) with FastSweep on reproduces the TE10
  S-parameters at **every** point — |S11| −94.7 dB, |S21| deviation 5.5e-6 dB,
  S21 phase slope vs −βL 0.0002° — from just **6 full solves** (scraped from
  Palace's "converged with N frequency samples" log), in ~60 s. The solve count
  is essentially independent of grid density, so the speedup grows with denser
  sweeps (~6× at 41 points).

### Notes
- Opt-in and **byte-identical when off**: both driven config writers route their
  `Solver.Driven` block through one `_driven_block` helper that returns the exact
  flat `{MinFreq,MaxFreq,FreqStep,SaveStep}` block by default; only `FastSweep=on`
  emits the `{Samples:[…], Save:[…], AdaptiveTol}` block. The adaptive form
  **replaces** the flat keys (mixing them makes Palace abort). `parse_sparams`,
  `SweepResult`, and the runners need no change — the dense curve lands in the
  same `port-S.csv` schema. `waveguide_palace.py` + `coax_palace.py` re-ran green.

## [0.18.0] — 2026-07-07 — Palace general 3-D geometry (BREP): cylindrical-cavity eigenmodes

### Added (validated)
- **General 3-D geometry** on the Palace eigenmode path via **BREP export** —
  cavities are no longer limited to rectangular boxes. Any closed solid whose
  boundary is the PEC wall (cylinder, sphere, chamfered box, …) is exported to a
  BREP, meshed by gmsh, and solved. A **Cylindrical Cavity** template and a
  `gmsh_brep` mesher. **21 GUI commands.**
- Pipeline: `build_cavity_model` routes a box to the fast box mesher (unchanged)
  and any non-box solid to `shape.exportBrep()` → `gmsh_brep` (`Merge` the BREP,
  tag the interior volume=1 and its whole boundary `Abs(Boundary{Volume{:}})` as
  PEC=2) → the **existing** `build_eigenmode_config` (same attributes) → Palace.
  The eigenmode result container, parser, and dialog are reused unchanged.
- **Gate** (`tests/validation/cylcavity_palace.py`): a cylindrical air cavity
  (R=30 mm) vs the exact Bessel-zero modes — fundamental **TM010 = 3.834 GHz vs
  analytic 3.8248 (+0.25%)**, and the first modes (TE111, TM011, TM110/TE211
  degenerate pairs) match nearest-analytic to **<0.3%**, in ~60 s. Gate A
  (FreeCAD-free, gmsh-generated BREP) and Gate B (template) both green.

### Notes
- Coax radii and cylinder modes come from real geometry (surfaces/mesh), not the
  tessellation-shrunk bbox; the bbox is used only to SEED the shift-invert target
  (which just needs to sit below the fundamental) — `gui_smoke` checks the BREP
  export under a real GUI and only loosely bounds the seed.
- Recipe (verified vs the analytic cylindrical modes): `Merge` the BREP under the
  OpenCASCADE kernel; `Physical Volume("interior",1)={Volume{:}}`; `Physical
  Surface("pec_walls",2)={Abs(Boundary{Volume{:}})}` (the `Abs()` strips the
  boundary orientation sign); cap the mesh size so curved faces are resolved.
- The **box cavity path is byte-identical** — `run_cavity(size_mm)` and the box
  mesher are untouched; the shared solve tail was factored into `_solve_eigenmodes`
  and `cavity_palace.py` re-ran green (TE101 +0.001%, unchanged) before the BREP
  branch was added.

## [0.17.0] — 2026-07-07 — Palace lumped ports: validated coaxial-line S-parameters

### Added (validated)
- **Coaxial-line S-parameters** on the Palace backend via **radial lumped ports**
  (`Direction "+R"`) — the second driven-analysis path (after wave ports). A new
  `Driven S-parameters (coax)` value on the Palace solver's `AnalysisType`, a
  **Coaxial Line** template (a ~50 Ω air line), and the coax meshing +
  lumped-port config. **20 GUI commands.**
- Pipeline: `gmsh_coax` writes an annular-tube `.geo` (outer disk − inner disk,
  extruded along z) with deterministic physical groups (dielectric=1, PEC
  walls=2, port1=3, port2=4) → Palace Driven solve with two `LumpedPort`s
  referenced to the analytic coax Z0 → S11/S21. Reuses the existing S-parameter
  parser, `SweepResult`, and results dialog unchanged.
- **Gate** (`tests/validation/coax_palace.py`): a matched air coax (inner 0.5 mm,
  outer 1.15 mm) vs TEM theory — **Z0 = 49.94 Ω** (analytic 49.94), **|S11| <
  −29 dB** (matched), **|S21| = +0.34 dB** (lossless; the small offset is
  lumped-port normalization, not gain), and the **S21 phase slope matches −βL to
  0.043°** (β = 2πf√ε/c; the slope check is reference-plane-independent). Gate A
  (FreeCAD-free) and Gate B (template path) both green in ~35 s.

### Notes
- The coax radii are read from the **cylindrical-face radii**, never
  `Shape.BoundBox` — a coax is curved, so the GUI bbox is tessellation-shrunk
  (the coil-ring lesson); `gui_smoke` guards this under a real offscreen GUI.
- Meshing recipe (verified vs the AWS Palace `coaxial` example): the two conductor
  walls fall out as `Abs(Boundary{Volume}) − ports` (the `Abs()` strips the
  orientation sign or the subtraction silently fails and Palace aborts); ports are
  the flat annular end faces picked by z-slab bounding boxes; `Direction "+R"`
  (radial) needs no `VoltagePath`; use `LossTan` not `Conductivity` for Driven.
- The validated **waveguide (wave-port) path is byte-identical** — dispatch keys
  on the new `AnalysisType` string, and `build_driven_config` / `run_waveguide` /
  `write_geo_waveguide` are untouched (re-ran `waveguide_palace.py` green).

## [0.16.0] — 2026-07-07 — Trace-aware meshing: validated microstrip/PCB S-parameters

### Added (validated)
- **Trace-aware meshing** for microstrip (MSL) ports on the openEMS backend, so
  automatic PCB/microstrip S-parameter runs are physical. New
  `SolverOpenEMS.MicrostripMeshMode` (Auto | Off). In **Auto** (default), when an
  MSL port is present the writer resolves the grid at **λ/50 in the dielectric**
  (not the antenna-scale air wavelength), grades a thirds-rule mesh across the
  strip (~6 cells), and **hugs the board** — the substrate/line run to the PML,
  the domain bottom sits on the PEC-Zmin ground (no pad below z=0). This lets the
  MSL port self-extract its characteristic impedance; without it the sub-mm trace
  got <1 cell and S-parameters came out non-physical (|S| > 1).
- **Template: Microstrip Notch Filter** is now on the toolbar (was off, kept as
  an experimental scaffold). A 50 mm, 0.6 mm-wide microstrip line on 0.254 mm
  RO4350B with a 12 mm open quarter-wave stub → two-port S11/S21. **19 GUI
  commands.**
- **Gate** (`tests/validation/msl_notch_openems.py`): the S21 notch lands at
  **3.662 GHz** vs the analytic open-quarter-wave prediction **3.683 GHz**
  (Hammerstad-Jensen ε_eff 2.876; −0.6%) and the openEMS `MSL_NotchFilter`
  tutorial **3.671 GHz** (−0.24%); the result is **passive to −0.03 dB**
  (max |S| ≤ +0.2 dB), the notch is −42 dB deep, and the passband S21 is
  −0.41 dB — in **~40 s**.

### Notes
- The trace-aware path is gated on `PortType == 'MSL'` (+ `MicrostripMeshMode ==
  'Auto'`); the validated patch (lumped port) and dipole (NEC2) paths are
  **byte-for-byte unchanged** (proven by diffing the generated deck and re-running
  patch_openems / patch_stl_openems). Antenna analyses keep the air-wavelength
  grid.
- Lesson: antenna-style 0.25-wavelength domain padding is wrong for a *guided*
  structure — it strands the line end in open air short of the PML (breaking the
  matched termination, |S| >> 1) and inflated runtime ~40×. Microstrip domains
  must hug the geometry.

## [0.15.0] — 2026-07-06 — Palace driven S-parameters (wave ports, WR-90)

### Added (validated)
- **Driven S-parameter analysis** on the Palace backend, with **wave ports** —
  Palace solves the port cross-section's modal field (no analytic mode assumed).
  Pipeline: gmsh 3-D mesh with the two end faces as separate port groups →
  Palace Driven solve over the frequency sweep → S11/S21. A **WR-90 Waveguide**
  template (straight X-band section) and an `AnalysisType` switch on the Palace
  solver (Eigenmode | Driven); results reuse the S-parameter plots dialog.
- **Gate**: a matched WR-90 section vs TE10 waveguide theory — **|S11| < −94 dB**
  (no reflection), **|S21| = 0.000 dB** (lossless), and the **S21 phase slope
  matches −β·L to 0.002°** (β from the TE10 dispersion; the slope check is
  immune to the wave-port reference plane). Full FreeCAD template path gated too.

### Notes
- Wave-port recipe encoded: the two port faces MUST be separate physical
  surface groups (attrs 2, 3) with the walls a third group (attr 4) — a face in
  two groups makes Palace abort ("non-periodic face … multiple boundary
  elements"); select each face explicitly by bounding box (no list
  subtraction). Driven port sets `Excitation` = its `Index`; the passive port
  omits it; the ports self-impose an absorbing Robin BC (no separate absorbing
  boundary). Frequencies in GHz. Next: general 3-D geometry, lumped ports,
  adaptive mesh / fast frequency sweep.

## [0.14.0] — 2026-07-06 — Phase 4: Palace FEM eigenmodes (resonant cavities)

### Added (validated)
- **AWS Palace backend** (`emstudio/solvers/palace/`) — the full-wave FEM path,
  first slice: **resonant-cavity eigenmodes**. Pipeline: gmsh 3-D tetrahedral
  mesh (msh2.2) → Palace eigenmode solve (JSON config) → resonant frequencies +
  Q. A **Resonant Cavity** template (air box, PEC walls, Palace solver) and an
  "Add Palace Solver" command; results in a modes table (frequency + Q, CSV
  export). New `SolverPalace` object (NumModes, Order, MeshSize).
- **Gate**: the 40×20×60 mm air cavity's FEM eigenfrequencies match the exact
  closed-form modes f_mnp = (c₀/2)·√((m/a)²+(n/b)²+(p/d)²) — fundamental TE101
  within **0.001 %**, all 10 computed modes within **0.02 %** (nearest-analytic
  pairing; Palace correctly returns the degenerate doublets). Full FreeCAD
  template path gated too. Runs at FEM order 2 (~55 s); raise Order for
  spectral accuracy.

### Notes
- Recipe pitfalls encoded: Palace's `Model.L0` must be 1e-3 for a mm mesh (its
  default is µm → 1000× off); the mesh must be gmsh **msh2.2** (msh4 passes
  `--dry-run` but aborts at runtime); gmsh physical tags become MFEM attributes
  (volume 1, walls 2). Driven / wave-port S-parameters are the next Palace slice.

## [0.13.2] — 2026-07-06 — Platform-pure install instructions

### Fixed
- The **Detect / Install Solvers** wizard mixed Linux and Windows instructions
  on Windows (a `sudo apt install` line and source-build commands shown next to
  the Windows guidance — confusing, reported by a Windows user). Install text is
  now strictly platform-segregated: on Windows the apt one-liner, the build log,
  the abort button, and all `sudo`/source-build commands are gone — only native
  installer / WSL2 guidance shows; on Linux, unchanged (apt + guided builds, no
  Windows/WSL2 text). `install_plan` (no apt line on Windows), `install_hint`
  (Windows hints on Windows), and the wizard UI all respect the platform.
  Regression-guarded in the smoke test (renders both platforms via os.name).

## [0.13.1] — 2026-07-06 — Real-GUI smoke hardening

### Added
- **`tests/gui_smoke.py`** — a real-GUI test (`QT_QPA_PLATFORM=offscreen freecad
  tests/gui_smoke.py`) that runs the actual user-facing solve loops end to end:
  NEC2 dipole, Elmer induction + WPT, the WPT gap sweep, the openEMS
  geometry-classification path, and construction of every results dialog. This
  closes the blind spot that hid the v0.13.0 bbox bug — the freecadcmd gates use
  FreeCAD's EXACT `Shape.BoundBox`, but the real GUI returns a tessellation-shrunk
  box, so GUI-only failures never reached a gate. Green on 0.21.2 and 1.1.1.
- Confirmed the openEMS geometry path is NOT affected by the tessellation issue:
  antenna geometry is flat (boxes/sheets), which tessellate exactly, so the
  patch's PEC/substrate classify as native boxes (3 boxes / 0 STL) under the GUI.

## [0.13.0] — 2026-07-06 — WPT gap-sweep parametric study + GUI magnetics fix

### Added (validated)
- **Parametric gap sweep** (`WPT: Sweep Coil Gap` command): solve the coupling
  coefficient across a range of coil-pair gaps and plot **k(gap)** with the
  mutual M on a twin axis — EMStudio's "native parametric CAD" differentiator
  made concrete. Pure engine `sweep_wpt_gap(model, gaps)` moves one coil and
  re-solves each point; CSV export from the plot dialog. **Gate**: swept k(gap)
  vs the Maxwell analytic at every gap — **within 0.24 %, monotonic** across
  8–55 mm.

### Fixed
- **Magnetics analyses failed from the FreeCAD GUI** (latent since v0.8): the
  coil/billet "full solid of revolution" check compared `Shape.BoundBox` to the
  outer radius with a µm-tight tolerance, but `Shape.BoundBox` is
  tessellation-dependent — under the GUI it sits ~0.1 mm inside the true radius,
  so every coil ring was wrongly rejected with "not a full solid of revolution".
  The freecadcmd/python3 gates use the exact box, which hid it. The tolerance is
  now a generous 5 % of the radius (still rejects partial revolutions/arcs);
  headless smoke guard added, and a real-GUI induction run verified
  (102.9 W / 408.8 K, matching the gate).

## [0.12.0] — 2026-07-06 — Transient induction heating curves

### Added (validated)
- **Transient heating**: the workpiece temperature RISE over time, not just the
  steady state. The harmonic field is solved ONCE (constant in time) and the
  Elmer HeatSolver is time-stepped (BDF2) with the Joule heating as source and
  convection at the surface. Enable with `TransientHeating` on the Elmer solver
  (`HeatingTime` seconds, `HeatingSteps`); the workpiece material needs
  `Density` (kg/m³) and `SpecificHeat` (J/kg·K). The induction template ships
  aluminum values so it's one checkbox away.
- Results carry the T(t) curve (`heating_curve()`), shown as a dedicated
  **heating-curve page** in the magnetics PDF report and summarized in the
  results dialog. The final-state field/temperature VTU still loads in the 3-D
  viewport.
- **Gate E** (pure python3): thermally-thin billet (Biot ≈ 0.01) heating curve
  vs the exact lumped-capacitance exponential T(t) = T_ss − (T_ss−T0)·e^(−t/τ) —
  **worst 0.91 % of local rise after BDF startup, final within 0.45 %**, eddy
  power constant; plus the full FreeCAD-path transient (data model → sif → curve).

### Known limitations (honest)
- Constant material properties (no σ(T)/k(T)); linear magnetics; the coil/air
  are not heated (workpiece-only heat domain). Radiation is not modeled.

## [0.11.0] — 2026-07-06 — Magnetics PDF report (build-house deliverable)

### Added
- **Magnetics report** (`magnetics_report`, "Save PDF Report…" in the magnetics
  results dialog): a professional document for induction-heating and WPT runs —
  summary, an r–z **cross-section drawing** (coil vs conductor, mirrored about
  the axis), the solved **|B| field map** in the r–z plane (from the VTU, body
  outlines overlaid), and results/BOM tables (per-body σ/µr/k/power/temperature,
  coil turns/current/L/reflected-R, and the L1/L2/M/k coupling matrix for WPT).
  A frequency-sweep page (P(f), L(f)) is added when the run has ≥3 points.
- Completes the EMStudio-wide PDF report pillar (litz + antenna + magnetics).

### Fixed / consistency
- Per-body power in the report is the nodal decomposition **rescaled to the
  field-integrated total**, so a lone conductor's power equals the headline
  total instead of reading a few % low (nodal skin-peak bias).
- Coil "L" in the report is the true **self-inductance** from the coupling
  extraction when available (WPT), not the in-phase apparent L+M from the
  all-coils sweep — it now matches the coupling matrix's L1/L2.
- Result carries body geometry (r0/r1/z0/z1, role, turns, k) so the report is
  self-describing.
- **Undriven coil (0 A) no longer crashes** the report/summary (was a
  `ZeroDivisionError`, found in adversarial review): coupling extraction now
  drives each coil at a nonzero reference current (identical results for driven
  coils; L/M/k stay correct for an undriven WPT pickup), and the operating-point
  coil impedance reports "—" when a coil carries no current. Regression-tested.

## [0.10.0] — 2026-07-06 — Thermal chain: induction heating temperatures

### Added (validated)
- **Steady-state temperature solve** on top of the magnetics solution
  (Elmer HeatSolver in the same case): Joule heating as the source via
  Elmer's built-in `Joule Heat` coupling (energy-consistent — do NOT swap it
  for a nodal `Heat Source = Equals`, which loses 3–8% of the power),
  convection h·(T−T_amb) on the body surfaces, adiabatic where a body meets
  the domain boundary. Enable with `SolveThermal` on the Elmer solver;
  per-body `ThermalConductivity` on the material; `AmbientTemperature` +
  `ConvectionCoefficient` on the solver.
- Results: per-body T_max/T_mean and convected power in the summary/CSV;
  temperature field in the viewport VTU. Induction template now solves
  temperature by default (forced cooling h=100 → billet ≈ 409 K at the
  2 kHz/200 A defaults).
- Mesher: per-region `surf_<name>` boundary groups (body/air interfaces) for
  the convection BCs; skin-depth mesh rule tightened to δ/4.
- **Gate D** (pure python3): full-height billet (adiabatic ends) in a uniform
  100 Hz field — the steady radial profile is exact analytically:
  **energy balance −0.00%, ΔT(center−surface) +0.07%, surface rise −0.02%**;
  template gate adds the FreeCAD-path thermal balance (+0.00%, T_max 408.8 K).

### Known limitations (honest)
- Steady state only (equilibrium temperature) — transient heating curves,
  temperature-dependent σ(T)/k(T), and radiation are roadmap items; free-air
  steady state of a real IH load can legitimately reach unphysical-looking
  equilibria (that's why the template defaults to forced cooling).

## [0.9.0] — 2026-07-06 — Guided solver installer (first-run wizard)

### Added
- **Solver Setup wizard** (`Detect / Install Solvers`, also auto-offered ONCE on
  first workbench activation when backends are missing): per-backend status
  table, ONE copy-button `sudo apt` line covering every missing package and
  build prerequisite (EMStudio never runs sudo itself), and **guided no-sudo
  source builds** for openEMS / FastHenry / Palace with compiler output
  streamed into the dialog and an Abort button.
- Build recipes are the exact commands that produced the working installs on
  the reference machine (openEMS umbrella clone + PEP-668 venv +
  `update_openEMS.sh --python`; FastHenry `-fcommon`; Palace CMake superbuild)
  — idempotent, so a retry resumes instead of failing on an existing clone.
- Prerequisites are preflighted BEFORE any compile starts (the Palace/OpenBLAS
  lesson): the Build button is disabled with the needed apt packages until the
  sudo step is done.
- Windows: build buttons are replaced by the per-backend native-installer /
  WSL2 guidance.
- Smoke check: build recipes must be well-formed and sudo-free.

## [0.8.0] — 2026-07-05 — Phase 3: Elmer magnetics (induction heating + WPT)

### Added (validated)
- **Elmer FEM backend** (`emstudio/solvers/elmer/`): 2-D axisymmetric **harmonic
  magnetodynamics** for coaxial geometries (cylinders/tubes/rings on the Z axis)
  — the CENOS induction-heating / wireless-charging problem class. Pipeline:
  gmsh (OpenCASCADE rz-plane mesh, distance-graded sizing, skin-depth-aware) →
  `ElmerGrid 14 2` → `ElmerSolver` (`MagnetoDynamics2DHarmonic` +
  `MagnetoDynamicsCalcFields`), frequency sweeps parallelized across processes.
- **Coil Excitation object**: turns × peak current × phase on a ring solid,
  written as a stranded-coil harmonic current density.
- **Induction heating**: billet Joule power, per-body loss decomposition, coil
  effective inductance and **reflected resistance** (R = 2P/I², verified to
  +0.01% by energy conservation), B/J/Joule-heating fields as VTU in the 3-D
  viewport. **Gate:** billet in a uniform axial field matches the exact Bessel
  (Davies) solution to **+0.03% at 1 kHz / +1.3% at 10 kHz** (power) and the
  center B-field to 0.1–1.8%; air-core solenoid center B matches the
  current-sheet formula to **−0.04%**.
- **Wireless power transfer**: inductance matrix (L1, L2, M) and coupling
  coefficient k from per-coil excitations (flux-linkage extraction). **Gate:**
  vs Grover/Maxwell analytic coil formulas — **L within 0.5%, M within 0.4%,
  k within 0.3%** across 10/20/50 mm gaps.
- **Templates**: *Induction Heating* (aluminum billet + 20-turn coil) and
  *WPT Coil Pair* (two 10-turn coils, editable gap) — both ready-to-run.
- **Magnetics results dialog**: engineering summary + one-click field display
  in the 3-D viewport (`Fem::FemPostPipeline`).
- New gates `tests/validation/{induction_elmer,wpt_elmer}.py` run under BOTH
  plain python3 (physics, no FreeCAD) and freecadcmd (template path); smoke
  suite extended (Elmer solver/coil round-trip, headless-import guard).

### Known limitations (honest)
- Axisymmetric only (coaxial solids of revolution about Z); general 3-D
  magnetodynamics (WhitneyAV + CoilSolver) is a roadmap item.
- Linear materials only (constant µr — no B-H curves / saturation yet); no
  thermal chain yet (Joule power is reported, not temperature).

## [0.7.1] — 2026-07-05 — Install-knowledge engine + Windows awareness

### Added
- **Install-plan engine** (`emstudio.setup.solvers`): every backend now declares
  machine-checkable build prerequisites (`Prereq`: binary/library/python probes,
  each with its apt package and the pitfall it prevents — OpenBLAS for Palace,
  `-fcommon` for FastHenry, PEP-668 venv for openEMS, Elmer's CSC PPA).
  `install_plan()` preflights them and emits ONE combined `sudo apt install` line
  for everything missing; `install_report_text()` renders the full guided report.
  Detect Solvers now shows the one-liner + per-backend source-build steps.
- **Windows awareness**: platform-aware Detect Solvers report (native installer
  URLs for Elmer/Gmsh, honest WSL2 pointers for NEC2/FastHenry/Palace),
  `.exe`/`.bat` probing in install-location scans, `requirements.txt` so the
  FreeCAD Addon Manager auto-installs matplotlib/scipy on platforms whose FreeCAD
  bundles lack them, and a frank "Windows users" section in the manual.
- Guided installer GUI promoted to roadmap item 0 (adoption-critical).

## [0.7.0] — 2026-07-05 — Interactive 3-D visualization

### Added
- **Full-sphere far-field sampling** (both solvers: theta 0–180° × phi 0–355°, 5°)
  — validated peaks unchanged (dipole 2.13 dBi, patch 6.64 dBi).
- **"Pattern 3D" tab**: rotatable/zoomable 3-D gain balloon (drag to rotate,
  right-drag/scroll to zoom) colored by dBi.
- **Matplotlib navigation toolbar on every results tab** (pan/zoom/save).
- **"Show in 3D View"**: loads results into FreeCAD's own 3-D viewport as colored
  `Fem::FemPostPipeline` surfaces — full native rotate/zoom/pan/tilt alongside your
  geometry: the **gain balloon**, the **wire path colored by |I|**, and the
  **near-field |E| plane**. Backed by a dependency-free VTU writer
  (`emstudio/post/vtk_out.py`), verified headlessly end-to-end.

## [0.6.0] — 2026-07-05 — Near field, current distribution, multi-port S-params

### Added (validated)
- **Near-field |E| maps**: frequency-domain field dump on an XY/XZ/YZ cut plane
  (`NearFieldPlane` on the openEMS solver), rendered as a heatmap "Near Field" tab.
- **Current distribution** (NEC2): per-segment |I| along wires, "Currents" tab.
  Gate: half-wave dipole shows the textbook half-sine (peak at center feed, ~0.10x
  at the ends).
- **Multi-port S-parameters**: S21/transmission for multi-port openEMS analyses
  (per-port CalcPort, `sparam_<to>_<from>.csv`), plotted alongside S11 in the
  renamed "S-Parameters" tab. Adds an **MSL (microstrip) port type** and a
  propagation-direction property.

### Experimental (NOT validated — off the toolbar)
- **Microstrip notch-filter PCB template** (`templates/msl_filter.py`): the S21/PCB
  scaffold. openEMS MSL ports need per-design calibration and a trace-fine mesh that
  the automatic antenna-scale gridder does not yet provide, so its S-parameters are
  currently non-physical. Kept as the basis for a trace-aware-meshing follow-up; the
  multi-port S-parameter infrastructure itself is correct for hand-tuned setups.

## [0.5.0] — 2026-07-05 — Aggregated current sharing, ampacity, PDF reports

### Added
- **Aggregated current sharing** (EMStudio-wide, per AJ's rescope): `grouped_metrics`
  reports per-bundle / per-cable current share vs proportional expectation (no
  per-strand detail); `analyze_construction` gives per-bundle sharing of a litz
  construction's final cabling level (each member = equivalent conductor on its
  helix). Gate: 7-strand grouped [center]/[ring] @1 MHz → 0.119 / 1.149.
- **Ampacity estimate** (`LitzConstruction.ampacity`): free-air surface heat balance
  (I_max = sqrt(h·π·OD·ΔT / Rac)); shown in the Litz Designer summary and spec/BOM.
  AJ's 18,200-strand Type 6: 609 A DC → 99 A @ 1 MHz.
- **Current Sharing command** — EMStudio-wide: analyzes paralleled conductors in the
  active analysis (or a selected litz construction), aggregated per bundle/cable.
- **Professional PDF report generator** (EMStudio-wide report pillar): one
  build-house-ready document per analysis — title/summary, geometry or litz
  cross-section drawing, result curves (S11/VSWR/impedance/pattern, or Rac/Rdc),
  and a BOM/construction schedule. **Generate Report** command + Litz Designer button.

## [0.4.1] — 2026-07-05 — 18,200-strand stress test: geometry fixes + performance

Stress-tested with AJ's real cable (Type 6: 70×13×20 = 18,200 strands, tape wraps,
1/8" PVC jacket).

### Fixed
- **Cross-section geometry single-source bug**: the layout computed its own cluster
  radii while cores were sized from the construction's radii — at deep hierarchies
  the ring-capacity check spilled a member ("out-of-place Type-4") and the central
  core drew under-scale. Cored operations now place exactly N members on the snug
  ring from the construction's own level radii; verified: 20 Type-4s at radius
  spread 3e-18, central core 31.46 mm (exact snug value).
- **Nested outline replication**: inner-level bundle/wrap outlines now replicate
  into every higher-level member (previously drew once near the origin — the
  mystery cluster in the middle of exported profiles).

### Performance ("use all the cores")
- Layout vectorized (numpy): 18,200 strands in 0.05 s.
- Rendering via matplotlib EllipseCollection: 18k strands 0.09 s, 109k 0.33 s.
- **FastHenry parallelized across frequencies** (one process per sweep point, up
  to all CPU cores) for both Rac sweeps and current-sharing.
- openEMS already saturates all cores (multi-threaded SIMD engine). GPU: no current
  backend supports it; planned via Palace (Phase 4).

### Added
- **Profile simplification for the FreeCAD export** (and dialog selector):
  full strands / bundle outlines / envelope (OD+jacket) / auto. AJ's cable:
  envelope = 2 edges, bundles = 583, vs 18,483 for full.
- Flexible-depth ops guidance (a real Type 6 like 70×13×20 is 3 rows; presets are
  examples only).

### Plan rescope (AJ)
- Current sharing is EMStudio-wide, presented aggregated (per-bundle/per-cable,
  no per-strand bars), feeding the ampacity/thermal estimate.
- The PDF report pillar is EMStudio-wide (drawing + curves + BOM per analysis);
  the litz cross-section is the Litz Designer's contribution.

## [0.4.0] — 2026-07-05 — Buildable litz constructions + current sharing

Driven by AJ's manufacturing-accuracy review of the Litz Designer.

### Added
- **Per-strand current-sharing analysis** (`emstudio.wire.current_sharing`):
  multi-port FastHenry (one port per strand) → N×N impedance matrix → strand-current
  imbalance/spread = a twist-quality number. Symmetry-based validation gate
  (5/5): a 6-strand ring shares to 1.0000–1.0003 across 10 kHz–1 MHz; a 7-strand
  bundle at 1 MHz shows imbalance 9.63 — the center strand carries 0.12× mean, the
  quantitative demonstration of why multi-level Type 2/3 constructions exist.
- **Multi-level fiber cores**: cores per cabling operation (not just outermost) —
  Type 6 correctly builds as Y Type-4s (each around its OWN core) around a larger
  final core. `auto` = exact snug single-ring core, rc = R(1/sin(π/N) − 1)
  ("tightly packed around the circumference"). Cross-section shows every core;
  spec sheet lists core Ø and OD after each level; dialog gains a Core Ø column
  with type-aware seeding.
- **Member wraps + overall jacket**: insulation build-up per operation
  (polyester/PTFE/kapton tape, nylon serve; default tape 0.05 mm ≈ 2 mil) and a
  finished-cable jacket (PVC/PE/silicone/PTFE; Type-6 default **1/8" PVC wall**,
  industry range 1/8"–1/4"). Wrapped-member radius feeds the packing geometry;
  proximity model keeps the conductor region; spec/BOM quotes conductor OD and
  finished OD (mm + inches); cross-section draws tape rings + jacket.

### Changed
- Level-geometry recursion is the single source of truth for ODs, lays, twist
  factor, layout and exports. Uncored/unwrapped constructions are numerically
  identical to 0.3.0 (FastHenry anchors re-verified).

## [0.3.0] — 2026-07-05 — Phase 2: far fields + Wire & Cable toolkit

### Added
- **Far-field radiation patterns**, both backends: openEMS NF2FF (recording box in the
  deck, pattern at the best-match frequency, gain in dBi) and NEC2 RP second-pass
  decks; polar "Pattern" tab in the results dialog; shared `FarFieldResult` container.
  Validated: dipole 2.13 dBi peak at theta=90 with clean axial null (literature:
  2.15 dBi); patch 6.64 dBi boresight, ~16 dB front-to-back.
- **Wire & Cable toolkit**: full industry **Type 1-9** litz taxonomy (New England
  Wire classification — bunched/cabled/insulated-member/fiber-cored/served round
  constructions, braided + compressed rectangular, coax-style), per-level **lay
  length and S/Z direction** (auto = 12x level OD, alternating), strand sizing in
  **AWG / mm / mil**; exact Kelvin-function strand skin effect; internal proximity
  with first-principles n^2 scaling and exact complex-Bessel kernel; **external
  (winding) proximity** via He/I context (solenoid ~ turns/length); Rdc with
  compounded helical lay correction; copper weight + equivalent-AWG; **Litz / Wire
  Designer** dialog with live **cross-section visualization**, isolated/in-winding
  Rac curves, W/m at operating current, **supplier-ready spec/BOM export
  (Markdown)** and **profile export to FreeCAD** (strand-circle compound for
  Part Sweep/Loft coil modeling).
- **FastHenry backend** (magneto-quasistatic PEEC): source build support (-fcommon fix
  for modern GCC, detection + install hint), .inp writer for parallel 3-D wire paths,
  Zc.mat parser, twisted hex-packed bundle path generator.
- **Wire validation gate** (13 checks, plain python3): analytics self-consistency,
  FastHenry vs exact Bessel round wire (<=7% incl. known square-section bias), and
  7-strand twisted litz bundle — Rdc within 1.1%, Rac/Rdc **0.0% at the litz design
  point** (10 kHz, x=0.76), 15% conservative in the deep transition region.

### Fixed
- openEMS NF2FF `center` argument is in meters, not drawing units — mm values put the
  phase center outside the recording box and produced all-NaN patterns.
- **Validation-integrity**: freecadcmd exits 0 on uncaught exceptions (verified) — all
  validation scripts now convert failures to SystemExit so CI exit codes are honest.
  One prior gate "pass" was invalidated and re-verified for real.

## [0.2.0] — 2026-07-05 — Phase 1 core: first validated simulations

EMStudio now runs real, validated electromagnetic simulations end-to-end inside
FreeCAD: geometry → materials → port → auto-mesh → solve → S11/VSWR/impedance plots →
Touchstone export.

### Added
- **EM data model**: `EMMaterial` (PEC/dielectric/conductor, geometry references,
  priorities, wire radius), `EMLumpedPort` (direction, impedance, auto-numbering),
  solver settings objects, frequency-sweep/boundary/mesh settings on the analysis.
- **NEC2 backend** (wire MoM): straight-edge wire extraction, `.nec` deck writer,
  output parser, feed placement on the port's edge.
- **openEMS backend** (EC-FDTD): Python deck generation run under the openEMS venv
  interpreter as a subprocess; axis-aligned solids/sheets become native CSXCAD boxes,
  everything else exports to STL (`AddPolyhedronReader`) — including direct
  `Mesh::Feature` (imported STL) support; automatic domain sizing, metal-edge
  thirds-rule gridding, substrate discretization, grid smoothing.
- **Grid ULP snap fix**: works around openEMS `SmoothMeshLines` returning fixed lines
  perturbed by ~1 ULP (which silently drops zero-thickness metal); the deck snaps the
  smoothed grid back onto all critical geometry planes. (Upstream-reportable bug.)
- **Shared results model** (`SweepResult`): Zin/S11 per frequency, VSWR, resonance
  search, CSV persistence, Touchstone `.s1p` export.
- **GUI**: Run Solver command with background thread + progress dialog + Report-view
  streaming; tabbed results dialog (S11/VSWR/impedance, matplotlib) with Touchstone
  export; Material/Port-from-selection commands; solver-object commands.
- **Templates**: wire dipole (NEC2) and 2.4 GHz microstrip patch (openEMS, mirrors the
  official openEMS tutorial).
- **Validation gates** (all passing): dipole f_res 296.3 MHz / R 71.9 Ω (textbook
  ~73 Ω); patch S11 −29.5 dB at 2.435 GHz (tutorial reference ~2.4 GHz); STL-substrate
  patch −34.0 dB at 2.435 GHz (identical resonance through the STL path).

## [0.1.0] — 2026-07-05 — Phase 0: skeleton

Initial workbench scaffold. Not yet capable of simulation; this release establishes the
structure every later phase builds on.

### Added
- FreeCAD workbench registration (`Init.py`, `InitGui.py`, `package.xml`) — pure-Python
  workbench (`GetClassName` → `Gui::PythonWorkbench`), loads under FreeCAD 0.21.2 and 1.1.1.
- `emstudio` package: version, resources/icon helper, three SVG icons.
- **EM Analysis** document object — a scripted `App::DocumentObjectGroupPython` container
  (Proxy pattern), GUI-safe, with save/reload round-trip support across 0.21/1.x.
- **Detect Solvers** command + `emstudio.setup.solvers` — Qt-free discovery of openEMS,
  NEC2, Elmer, Palace, Gmsh via preferences → env → PATH → common dirs, with per-platform
  install hints. Never raises on a missing solver.
- Headless smoke test (`tests/smoke.py`) — 6 checks (package import, version/manifest
  agreement, solver detection, icon XML validity, analysis round-trip, and a GUI
  registration contract that execs `InitGui.py` against a recorder). Runs under
  `freecadcmd` and plain CPython; propagates non-zero exit for CI.
- Research report and phased plan under `docs/`.

### Notes
- No backend solvers are required at this stage; `Detect Solvers` will report them all
  missing on a fresh machine — that is expected.
