# EMStudio — Quick Help

New here? **[docs/TUTORIALS](docs/TUTORIALS.md)** — tutorials that each end
in a number you can check, ordered by what you need installed.
Full reference: [docs/USER_MANUAL](docs/USER_MANUAL.md)

> 🎓 **For educational, hobbyist and experimental use — and under active
> development.** More to come; features, defaults and results may change
> between versions.

> ⚠️ **All results are engineering estimates — independently verify everything
> before any reliance.** No warranty and no liability; use at your own risk;
> you are solely responsible for verification, regulatory/RF-safety compliance,
> and anything built from these outputs. See [DISCLAIMER](DISCLAIMER.md) —
> or read it in the app under **EMStudio → Help → Legal notice & disclaimer**.

> **EMStudio Pro ($149, available now)** adds the System Designer — matching,
> filters/diplexers, phased arrays with tapers, and RF direction finding — plus
> the AI assistant. The assistant talks to *your* model server: its
> **Settings…** button carries presets for local Ollama / LM Studio /
> CentralBrain and hosted OpenAI / Anthropic (any OpenAI-compatible endpoint
> works), with Fetch-models and a Test probe so a wrong model name is caught
> before you ask a question. Buy at
> [ajj3us.gumroad.com](https://ajj3us.gumroad.com) — or **try everything free
> for 14 days**: grab the $0 trial download at the same store, install it from
> **EMStudio → Help → EMStudio Pro — install / activate** and press *Start
> free trial* (no key, no account; buying later just replaces the trial).
> See [docs/PRO](docs/PRO.md).

## Toolbar commands

EMStudio's commands are presented in six grouped toolbars/menus — **Analysis**,
**Templates**, **Tools**, **System**, **Setup**, **Help**. **Tools** designs ONE
thing; **System** designs a system of them. Every command has its own icon.

### Analysis
| Command | What it does |
|---|---|
| **Antenna from Selection** | **Start here for an antenna.** Select the conductor you drew — a **solid** or a **curve** — and this builds the whole runnable NEC2 analysis: wire model, PEC material, centre feed, a sweep around the conductor's own half-wave resonance, and the solver. A solid has its equivalent radius measured from its cross-section; a curve has no thickness, so you are asked for it. It tells you what it assumed **and why** before creating anything. The analysis it makes is in free space; give its solver a ground plane and Run Solver (and the System Matching Designer's antenna sweep, and the Antenna Isolation Matrix) moves the port it placed to the wire's **foot** (the edge standing on the ground) — for a solid and for a wire of several edges you drew — as a curve is fed, saying why in the Report view; a port you moved stays put (once a run has seen it moved), and one with a load or a transmission line you attached on its edge is left where it is |
| **New EM Analysis** | Container for one simulation (sweep, boundaries, mesh settings live on it) |
| **EM Material** | Assign PEC/dielectric to the selected geometry (works on solids, faces, wires, imported STL meshes) |
| **Lumped Port** | Feed point on the selected edge/face; set Direction + Impedance. NEC-2 feeds the edge's centre segment — over a ground plane, an edge standing on the ground at its base, a curve standing on it (a bent or helical whip) at its foot, a closed loop at its middle as in v1.14.0 wherever its seam; an excited port on an arch (both feet down) is refused. **openEMS waveguide ports:** set `PortType` to `RectWaveguide` (TE10) or `CircWaveguide` (TE11 of a round guide, on a round face; `Direction` across the guide sets the polarisation) — manual §6c-3 |
| **Lumped Load** | NEC-2: a lumped load **in series with one wire**, at the centre of the ONE edge you select — a loading coil, a trap, a resistor, a ferrite choke on a coax shield. `LoadType` = **Series R-L-C**, **Parallel R-L-C** or **Fixed R + jX** (the same value at every swept frequency). **0 means "element absent"** (NEC-2's convention) — so a series C of 0 is a SHORT, not an open. **Type the unit** ("50 Ohm", "2.5 uH", "10 pF"). Never use the Ω symbol, or a Greek μ before F: the property editor refuses them, and a script misreads them. Never type a bare number either: in a script it is FreeCAD's internal unit (a millionth of an ohm or henry, a million farads); in the property editor it takes the unit the field shows (with the default unit system, Standard, or MKS: Ohm in a Resistance under 1 kΩ, nH in an empty Inductance and pF in an empty Capacitance; with the other unit systems: the internal unit). The run notes name each value small enough to be such a slip; §6k² of the manual lists what they cannot see. On the edge that carries the feed it sits in series with the source (base loading) — except where a transmission line also ends on that edge (an LPDA's fed element, or a base-fed vertical's phasing line — a line end on a fed edge connects on the feed segment): there NEC-2 puts it in series with the element's WIRE only, NOT with the source, and the run notes say so (for a part in series with the feed, delete the load first, then add its impedance to the input impedance of a run without it — exact while that is the only excited port). On any other transmission-line end — every other element of an LPDA from the Element Designer or the shipped example, or a passive vertical a phasing line feeds at its base (the load then sits at the base with the line end) — it is in series with the wire, not across the line: a termination across a line is the line's own `Y1` / `Y2` shunt admittance, in siemens, one value at every frequency (right for a resistor, right at one frequency only for a coil or a capacitor); the command warns when you put a load on a line end. To place it part-way along a wire, draw the wire with a short edge there. It goes into the analysis whose material covers the wire (or the one you select with the edge). The results pane and Report view say where it landed. **Results ▸ Loads** shows what each load carries at every swept frequency — current (A rms), voltage across it (V peak), power, share of the power delivered to the feed, and the voltage on each element of a series load or the current in each branch of a parallel one — per 1 W delivered, or at the power you type; `loads.csv` in the run folder holds the same. NEC-2's answer depends on the segments around each load: before choosing parts, raise `SegmentsPerWavelength` until `case.nec` gives the wires either side of the load segments about as long as its own, and check the numbers settle (on a 2.4 m whip at 1.8 MHz the default left a coil at 68 % of the delivered power against 98.8 %, and doubling `SegmentsPerWavelength` changed nothing — every edge was one segment). For a choke on a coax shield, start the shield wire at the END of a short feed edge, never at the feed point (§6k² of the manual). NEC-2 loads measured on nec2c and nec2++ (the Windows one-click engine). **openEMS**: select a straight line drawn across a GAP in the conductor or from a conductor to a ground plate (along X, Y or Z, end to end on the metal) — or a box over the conductor's whole cross-section, picked WHOLE, with **Axis** set (prefer the box on a conductor two or more grid cells wide); single elements are written as a parallel element, a high-impedance series load gets a smaller time step (the notes say so, and what it costs), Fixed R + jX is refused (the note gives the equal L or C); each load's current and power are in the Results ▸ Loads tab, the run's `result.load_power`, one note line and `loads.csv` in the run folder, as on NEC-2; openEMS loads measured on openEMS v0.37.0-rc1, Linux only. Palace refuses an analysis holding one rather than solve without it. Tutorial 38 walks through it (base-loading the VLF mast, then the Loads tab). |
| **Wave Ports from Selection** | One wave port per selected FACE, numbered in the order you picked them (port 1 first) — select two or more faces of ONE solid, e.g. the three mouths of a T-junction. The pick order IS the port numbering, so pick deliberately |
| **Coil Excitation** | Mark the selected solid as an N-turn current-driven winding (magnetics). **Set `Axis` to the real winding axis** (+X/+Y/+Z — the direction the current circulates *around*); a wrong axis silently corrupts the drive. 3-D runs report the stored energy, the coil **inductance**, and the ampere-turns actually delivered — a delivery far from 100 % means the current is not circulating as asked |
| **Leave Out of Simulation** | Leave the selected parts out of the simulation, or put them back (the same click again). Select one or more bodies — or a material, for every part it holds — and click it. The drawing and the materials are not changed: every solver passes over a left-out part as if no material referenced it. In the 3-D view a left-out part is drawn grey, see-through and with dashed edges, and gets its own look back when it is put back in (one Undo takes back both); openEMS names it first among the run's notes, the other solvers say it in the Report view as the run starts. An ingredient of a fused solid (an arm of a Fusion, the tool of a Cut) cannot be left out on its own — the run warns that it is still solved; leave out the whole solid. The analysis keeps the list (its `LeftOut` property). Use it to tune one part of a model quickly, e.g. a probe without the patch and reflector around it. **Hiding a part does NOT leave it out** (EMStudio solves whatever has a material, visible or not), and setting a part to air is not the way either (since v1.17.0 air that takes no space from another part costs no cells, but it still sets the size of the model). FreeCAD's own **Suppress** is honoured: a Body whose every feature is suppressed is left out and named in the notes (before v1.17.0 FreeCAD's stale solid of it was simulated without a word). A port or a load drawn on a left-out part stays where it is. |
| **Left-Out Parts' Look…** | Set how see-through a part that is left out of the simulation is drawn in the 3-D view: 20 to 90 per cent, 60 unless you change it. It applies at once to every left-out part in every open document and is remembered. Only the drawing changes: the model, the left-out lists and the solver input are untouched. |
| **Add NEC2 / openEMS / Elmer / Palace Solver** | Attach a solver: NEC2 wire MoM · openEMS full-wave FDTD · Elmer FEM magnetics · Palace FEM full-wave |
| **Add Convection (OpenFOAM) Solver** | Attach the CFD solver that measures what BUNDLING and CONFINEMENT cost a cable's cooling. Unlike the others it **caches its result**, because the number it produces is consumed inside the ampacity bisection (~80 evaluations per answer) — so it also records the geometry it was solved for and reports the factor as **stale** the moment the design moves |
| **Solve Convection (reference trefoil)…** | Run it on the BUILT-IN reference trefoil (three 20 mm cables at 30 mm pitch — it does **not** read your document; solve your own bundle from Cable Designer ▸ Bundle). Ampacity uses Churchill-Chu, which assumes ONE cable in unbounded still air; measured here, that **over-predicts a trefoil's film coefficient by ~25 %, in the unsafe direction**. ⚠ Takes **minutes**, runs on a worker thread with a real **Cancel solve** button (closing the dialog cancels too). A **mixed-diameter** bundle returns one factor **per size** (Nu is built on a diameter, so a mixed bundle genuinely has several); rate each size with its own |
| **Solve Convection on Selected Solid (open air)…** | CFD on the thing you SELECT — a coil, a PCB, any solid in the document. Tessellates the selection, immerses it in open air (a far-wall box at ambient; no enclosure geometry is read yet), prescribes your entered dissipated power as a surface flux, and returns the **surface temperature rise and mean film coefficient**, with the solved field loadable into the 3-D view. Gravity is the document's −z. Anchored on a sphere: exact two-sided conduction bounds plus the Churchill correlation. ⚠ 3-D and takes **minutes**; same worker thread + real Cancel |
| **Solve Conjugate Heat Transfer (slab + air gap)…** | Solid layer against a vertical air gap, the two regions solved COUPLED — the **interface temperature comes out of the solve** instead of being assumed. Parametric stack typed in the dialog (it does **not** read the document — it says so). Buoyancy off = closed-form conduction reproduced to 5 decimals; buoyancy on = the gap Nusselt number, through-flux and interface-referenced Ra, solved with real air near 300 K (constant properties; it warns when your film temperature strays and refuses temperatures the Boussinesq model cannot represent). Anchored live: Nu 6.853 at Ra 8.49e5, A = 4 on the gate's 40×60 mesh — a three-grid refinement study puts the mesh-independent value at about 6.5, between the two in-range correlations (Berkovsky-Polevikov 6.64, ElSherbiny-class 6.41); the dialog warns when your case leaves the validated envelope (Ra, aspect, film temperature, or an unmeasurably conductive solid). ⚠ The buoyant solve can take **tens of minutes**; Cancel is real |
| **Solve Wind Loading (cross-flow drag)…** | Steady-wind drag on a square or circular member: type the section width, wind speed and member length and OpenFOAM solves the cross-flow. **The method is chosen from the physics, not from a menu** — steady below the shedding onset, transient laminar to Re 200, and the **kOmegaSST URANS** configuration validated against the Lyn (1995) experiment / Tian (2013) study at Re 21,400, carried to **Re 1.5×10⁵** on the square's flat measured drag plateau. Reports Cd (plus St / Cl / cycles on the transient rungs), drag per metre and the total over the length. ⚠ **A circular mast above the shedding regime is REFUSED, not estimated** — its drag crisis is transition-location physics no single-Re anchor covers, and the engine says so instead of returning a plausible number. The chosen method and its honest runtime are shown before you press Solve; Cancel really stops it |
| **Show Convection Field in 3-D View** | Convert the solved OpenFOAM case to VTK and load the temperature field into FreeCAD's own 3-D view, beside your geometry. Needs a convection solve to have been run first. The conversion runs behind a progress dialog whose Cancel stops it (in 1.14.0 and older FreeCAD froze until it finished: about 36 s on a 2.9-million-cell case). Loading a large field into the view afterwards still pauses FreeCAD briefly |
| **Solver Setup ▸ parallel & GPU** | Palace and OpenFOAM run in **parallel** — Palace measured **18.9×** on 16 ranks (every solve before v1.4.0 used one core). Set `MPIRanks` (0 = auto), `OMPThreads` and `Device` on the solver. **GPU**: EMStudio detects a CUDA or HIP card and offers `Device = GPU` **only when the installed solver binary can actually honour it** — otherwise it says why, naming your card, rather than silently running on the CPU. Palace's default build is CPU-only; EMStudio now tells you on your machine exactly what a GPU build needs, which prerequisites are missing and how to get each one, **before** a 30-60 minute compile. ⚠ Linux does CUDA or HIP; **macOS cannot do GPU at all** (Palace offers only CUDA and HIP back ends and Apple silicon has neither — a limit of the solver, not a gap); Windows is WSL2-only. Recipe: `docs/PALACE_GPU_BUILD.md` |
| **Pattern Frequencies…** | *(NEC2 and openEMS)* Compute a radiation pattern at several frequencies so the results dialog can **scrub the band**: sliders on both pattern tabs, frequency cursors with live readouts on the S11/VSWR/impedance plots (since v1.14.0 **click or drag on a plot to move the cursor** — it snaps to the nearest solved pattern frequency; with the plot toolbar's Pan or Zoom on, a drag pans or zooms instead), and (after *Show in 3D View*) a floating scrubber over the viewport that keeps working even after the results dialog closes. Opens on the analysis sweep with a recommended step — both editable. On NEC2, N patterns cost **one** extra solver run, not N, and ~0.33 MB of output each. On openEMS they cost **neither** — the near-field box is recorded across the whole band in one run, so each extra frequency is another transform of data already held (the dialog says which applies). **The same dialog pops up automatically when you press Run Solver** (pre-filled; a checkbox mutes it — re-tick here to bring it back) |
| **Run Solver** | Solve + open results (**S-Parameters / VSWR / Impedance / Smith / Pattern** tabs, Touchstone export; magnetics: powers, L/M/k, fields in 3-D). Since v1.14.0 an openEMS run's own **warnings** (amber ⚠ — the numbers may be wrong) and **notes** are listed under the summary line, not only in the Report view |
| **Show Results** | Reopen the LAST solve's results for this analysis — plots, Touchstone export, PDF report, Show in 3-D View — **without running the solver again**. The results are stored on the analysis, so this is free and instant. **This is where the Smith chart lives.** Four tabs are ALWAYS present — **S-Parameters · VSWR · Impedance · Smith** — and the rest appear only when the solve actually produced that data: **Pattern** and **Pattern 3D** with a far field (3-D needs full-sphere data), **Currents** with wire currents (NEC2), **Loads** with lumped loads (each load's current, voltage, power and share of the delivered power at every swept frequency, with a Delivered power box and Export CSV…), **Near Field** with a near-field box. ⚠ Greyed out until that analysis has been solved at least once — there is nothing stored to reopen. ⚠⚠ **If Smith is absent, your INSTALLED copy is older than 1.11.0** — the workbench you run is the Add-on Manager's copy, not this source tree. Add-on Manager ▸ EMStudio ▸ Update, then restart FreeCAD. The `installed_copy` gate exists to catch exactly that drift |
| **Results ▸ Smith tab** | *(a tab in the results dialog, not a menu command — reached by **Run Solver** or **Show Results** above)* The impedance locus on the unit disc: constant-R/X grid, **VSWR 2 / 1.5 / 1.2** rings, a circle at the sweep start and a square at its end so the direction of increasing frequency is readable, and a star on the best match. The title states Z, VSWR, return loss and whether the load is inductive or capacitive. **Normalised to the PORT, and the z0 is printed on it** — on a 75 Ω or 100 Ω port an unlabelled Smith chart is actively misleading. ⚠ **Run a sweep, not a single frequency**: the locus is drawn across the swept points, so at one frequency the start, end and best-match markers all land on the same dot — not an error, just nothing to read. **Tutorial 37** teaches reading it, including the distinction an S11 dip cannot show: *resonant* is crossing the real axis, *matched* is crossing it AT THE CENTRE |
| **Results ▸ Polarisation tab** | *(a tab in the results dialog, shown when a **NEC-2**, **openEMS** or **Palace** run has a far field)* Three panels in the two principal cuts: **co / cross-polar** gain, **RHCP / LHCP** gain, and **axial ratio** against θ (0 dB = circular, dotted line at 3 dB). The co-polar reference is taken from the field at the pattern peak and named in the title: RHCP or LHCP for a nearly circular peak, Ludwig-3 at the antenna's own tilt for a beam along ±Z, E-theta or E-phi for a pattern that peaks near the horizon. The title also gives the cross-polar level, both circular gains, the axial ratio and the hand at the peak. Follows the frequency picker. NEC-2 and openEMS runs leave the numbers in `farfield_pol_port_<n>.csv` in the run folder. Palace's values are directivity, as on its Pattern tab. Tutorial 41 reads the tab on a turnstile. |
| **Results ▸ Dish Feed tab** | *(a tab in the results dialog, shown on the same runs as Polarisation)* Since v1.18.0 the feed's own match (1 − |S11|² from the run's sweep) is shown beside the pattern's figures as a fourth curve and a sentence, never folded into them. How well this pattern would feed a parabolic dish: **spillover**, **illumination** and **aperture efficiency** against f/D, with a marker at the f/D you set, the edge taper at the rim, the f/D the feed suits best, and where to put the dish's focus (the feed's phase centre). Choose the feed axis, or leave it on the pattern's peak. Not included, and the tab says so: blockage, surface error, the feed's loss and mismatch. Manual §6c-3 |
| **WPT: Sweep Coil Gap** | Parametric study: coupling k across a range of coil gaps, plotted k(gap) |

### Templates (ready-to-run)
| Command | What it does |
|---|---|
| **Template: Wire Dipole** | 300 MHz dipole (NEC2) |
| **Template: Monopole over Ground (VLF/LF)** | Short λ/10 base-fed monopole over ground at 100 kHz (NEC2 + GN card; perfect or finite earth) |
| **Template: Patch Antenna** | 2.4 GHz microstrip patch (openEMS reference design) |
| **Template: Co-site Antenna Pair** | Two λ/2 dipoles at 0.5λ (NEC2, two ports) — feed the Isolation Matrix |
| **Template: Resonant / Cylindrical Cavity** | Rectangular (~4.5 GHz) and cylindrical (BREP, TM010 ~3.8 GHz) eigenmodes (Palace) |
| **Template: WR-90 / Circular Waveguide** | Waveguide S-parameters (Palace wave ports; rectangular X-band + circular via BREP) |
| **Template: Coaxial Line** | ~50 Ω coax S-parameters (Palace radial lumped ports) |
| **Template: Microstrip Notch Filter** | Two-port S-params with a quarter-wave open stub (openEMS trace-aware meshing; notch ~3.7 GHz) |
| **Template: Induction Heating** | Coil + aluminum billet (Elmer, ~10 s) |
| **Template: WPT Coil Pair** | Coupled-coil pair: L1/L2/M + coupling k (Elmer) |
| **Template: 3-D Solenoid (Magnetostatic)** | GENERAL 3-D magnetostatics: any coil solid — closed OR open (untick the coil's `Closed` for free ends) — B-field map + inductance (Elmer WhitneyAV, ~30 s; TEAM-7-validated chain) |

### Tools (calculators & designers)
| Command | What it does |
|---|---|
| **Cable Designer** | Litz \| Coax \| Single Wire \| Twisted Pair \| Bundle. Litz Types 1–9: cross-section, Rac/Rdc curves, spec/BOM, FreeCAD profile export. Coax: analytic TEM Z0/VF/C′/L′/TE11-cutoff/attenuation with RG-58/RG-142 datasheet presets + a Palace full-wave verify. Single wire: exact Kelvin skin effect, Rdc, ampacity, insulation. Twisted pair: differential/odd-mode Z0 + VF (UTP/STP) with Cat5e/Cat6 presets. Bundle: pack any member mix — exact tangency packing, OD/fill/jacket, member-to-member crosstalk (insulated members via a validated method-of-moments capacitance solve) and differential pair-to-pair coupling (k_diff, CUPP pF/100 m, Zdd, differential NE/FE with the RADC twist model — terminations in differential Ω). **Thermal tab**: steady conductor/surface temperature, ampacity per insulation class, transient heating and adiabatic short-circuit — with a temperature-colored cross-section, a 2-D film + rising-plume dissipation view, rise-vs-current and heating-curve plots; coax pages get the matched RF average-power rating P_max(f). Enter presses **Update** (recompute) on every page — on the Bundle page that clears the crosstalk estimate and its plot, as a click on Update does; + / − level, + / − member, Add last construction, Export → FreeCAD and the solver runs (Current Sharing…, Estimate crosstalk, the Palace verify, Solve convection…) answer a click or Space, never Enter |
| **Element Designer** | Design one radiating element from requirements: **20 verified service presets** (FM/AM broadcast, airband, marine, NOAA WX, eight ham bands, CB, 433 ISM, LoRa 868/915, Wi-Fi 2.4/5, GPS L1, ADS-B) that auto-fill the band/polarization/pattern schema (a preset's note — its source, caveat and region — stays above the ranking through **Recommend family** and every Enter, until the frequency, the band, the polarization or the pattern is changed), a rule-based family recommender with printed rationale (wire · **Yagi-Uda** · **microstrip patch** · **LPDA** · small antenna · **pyramidal horn** · **printed inverted-F** · **PIFA** — eight families), wire synthesis (dipole / monopole / folded / λ-fraction verticals), **NBS TN-688 Yagi synthesis** (gain or boom length → reflector/driven/N-director dimensions), **transmission-line patch synthesis** (f0 + substrate εr/h → W, L, feed offset — laminate presets), and **Carrel LPDA synthesis** (Frequency = f_lo + Band top = f_hi, gain target on the corrected Butson-Thompson contours or explicit τ/σ → elements, boom, crossed-feeder Z0 for a target R0; the feeder is real NEC2 TL cards), editable dimensions, predicted feed Z + gain (dBi **and** dBd), an off-thread **Verify** (NEC2 for wire/Yagi/LPDA — band VSWR stats + mid-band pattern for the LPDA — openEMS FDTD for the patch) predicted-vs-achieved read-out (a click or Space runs it; Enter never does, even with the focus on it), **Accept & Generate** → a runnable analysis (a click or Space; Enter presses Recommend family, so it cannot build a second copy), **PDF Report…** → a build-house deliverable (design summary + dimensioned sketch + element schedule, disclaimer on every page), and **Show pattern in 3-D view** → the verified far field as a gain balloon in FreeCAD's own 3-D viewport beside your geometry (spacebar toggles it, one camera drives both; greyed out until a Verify has actually produced a pattern). A Verify belongs to the design it solved: any real change after it — f0, an input the family's design reads, a typed Length or its Reset, another family, a service preset that moves f0 — lets go of it at once (the Verify tab says why and Show greys out until you Verify again), while Enter in an input, nothing changed, keeps it. Reports the element only — matching/combining is the §7 System Designer. *Everything shipped here is part of the free core and stays free. EMStudio Pro ($149) does not change this dialog — it adds the §7 System Designer and the AI assistant. A solver-in-the-loop optimizer, exotic families and AI-guided intent are roadmap ideas, promised to nobody and NOT part of Pro today* |
| **System Matching Designer** | Take an element's feed impedance and design the matching network to a target system Z0 (§7 System Designer). **Element (load) source**: typed R + jX, **or** a live NEC2 sweep of a wire antenna already in the document (uses its swept Z(f)). **Topology picker**: L-match (lowpass / highpass), **pi**, **T**, **quarter-wave transformer**, **binomial (maximally-flat) multisection**, **single-stub** (open/short), **hairpin** — plus a **Recommend** button that ranks the applicable topologies with a printed rationale. Predicted **VSWR / return-loss / insertion-loss** curves vs frequency and a component/section schedule; an optional **E-series** (E6/E12/E24/E96) standard-value snap on lumped parts that shows the real-world post-rounding match. **Verify** applies the network to the element's live NEC2 sweep (the one Sweep & ingest holds — Verify runs no new sweep) and plots the ACHIEVED match against its real Z(f). **PDF Report…** → a two-page matching-network deliverable (summary + predicted curves + schematic + component/section schedule, disclaimer on every page). Honest behaviour: the real-load-only topologies (pi / T / quarter-wave / binomial / hairpin) refuse a reactive element — pre-resonate it first — while the L-match and single-stub absorb reactance directly (with the element's R equal to Z0, one L-match form is a single series part that cancels the reactance, and the schedule says why; with the element equal to Z0, R = Z0 and X = 0, the quarter-wave and binomial are lines of Z0 and the schedule says there is nothing to transform); and **Sweep & ingest** sweeps the analysis's own band (its FrequencyStart to FrequencyStop) and refuses a design frequency outside it, or a sweep run downward, rather than hand on the band-edge value as Z(f0). The sweep is then held: change f0 or its unit and R + jX is read from it again at the new f0; with f0 outside it there is no design (the banner says why) until f0 is back inside or you Sweep & ingest an analysis that covers it, and Verify's achieved VSWR is read at f0 itself and names the analysis it came from. While a sweep is held the design and Recommend read the sweep's own Z(f0) — the greyed R + jX only show it, to six figures — taking a Z(f0) within 1 part in 10,000 of real or of Z0 as exactly that (the schedule says so, with the cost), and an R(f0) at or below zero is refused; typed, R + jX are held to 0.000001 ohm, R down to 0.000001 ohm, and designed exactly as typed. With **Document antenna** chosen and no sweep held — before any Sweep & ingest, after a first one is refused or cancelled, or after choosing Typed, which drops the sweep — there is no design either (the greyed R + jX is not used): Verify and PDF Report… are greyed and Recommend declines, and switching the source either way empties the Verify tab and a failed Recommend's line (as every new design does that line). With typed R + jX, Verify's reading (analytic: nothing is solved) lasts until the next design — every new design empties the Verify tab, a refused one too: changing any input, pressing Design (or Enter), or Use top when it picks another topology — so press Verify again for the design on screen. Enter typed in an input presses **Design** — so, as Design does, it empties a Verify reading — and never Sweep & ingest or Verify; a button that has the focus (tabbed to, or just clicked) answers its own Enter, all but Sweep & ingest, where Enter is still Design (Space or a click sweeps). ***EMStudio Pro** — §7 is the paid tier; the free workbench does not include this dialog* |
| **Array Designer** | Design a phased array driven the honest way (§7 System Designer, S4) — **linear** (row along +X), **planar** (rectangular Nx×Ny grid) or **circular** (N equispaced on a ring), the 2-D geometries steered in both θ₀ and φ₀ and tapered per axis / around the ring (v1.10.0; ⚠ Verify, the 3-D overlay and CSV export build a LINEAR row, so all three are disabled and refuse for the 2-D geometries). Pick **N parallel dipoles**, spacing and a **named drive distribution** — broadside · end-fire (either direction) · **Hansen-Woodyard** enhanced end-fire · scanned (progressive phase) · **cardioid pair** — and the dialog derives the per-element **target CURRENTS** (the §7 design rule: currents steer; voltages are just what NEC2 takes), with predicted **exact directivity, half-power beamwidth, first-sidelobe** and a **grating-lobe guard** from the gated analytic engine. **Verify (live NEC2)** builds a transient N-dipole model, extracts the **mutual-impedance matrix** (N solves), solves **V = Z·I** for the port voltages, runs ONE multi-excitation deck, and overlays the ACHIEVED azimuth cut on the predicted one — plus the **drive table**: EX voltages, per-element **active impedance** and power, achieved-vs-target current error, and warnings when a drive is not passively realizable (negative driving-point resistance) or an element absorbs power. **Amplitude tapers** (S5): binomial · exact Dolph-Chebyshev (sidelobe-level spin; d_max guard) · Taylor n̄ (SLL + n̄ spins; realized level is NEAR design by construction) multiply onto the distribution, with taper-efficiency and dynamic-range read-outs; **Export pattern CSV** hands the achieved far field to the §6 coverage tools as an antenna pattern. TL/corporate feeds are a different feed model and are refused here. **Show pattern in 3-D view** loads the ACHIEVED far field into FreeCAD's own 3-D viewport as a gain balloon (spacebar to toggle, native rotate/pan/zoom); it stays greyed out until Verify has produced a real pattern, and is centred on the document origin because the verified array lives in a scratch document. Any edit after a Verify — the array, its frequency, the elements or the drive — clears it: the drive table empties, the Verify log says why, and Export and Show grey out until you Verify again. ***EMStudio Pro** — §7 is the paid tier; the free workbench does not include this dialog* |
| **Filter & Diplexer Designer** | Synthesise a filter ladder or a diplexer (§7.2): Butterworth or Chebyshev, low-pass / high-pass / band-pass / band-stop, with the component schedule in **real part values** rather than normalised g. Both diplexer families — the contiguous constant-R design (composite input impedance held under 1e-6 Ω at every order n = 1…7) and the non-contiguous UVSJ. **Since v1.10.0 it prices the BUILD, not the ideal**: give it a component Q and it rebuilds the ladder from physical parts carrying series `R = |X|/Q_u`, reporting the loss burnt in the components apart from the loss merely reflected — an even-order Chebyshev priced on the load it is designed for (R0·g(n+1) or R0/g(n+1)), which the read-out names. A non-contiguous diplexer reports its common-port match (Zc, return loss, VSWR) at each arm's corner, the passband edge where it is worst, and greys the crossover field it does not use. Give either diplexer its two **operating bands** (optional, 0 = not read) and the read-out adds, at each, the insertion loss through that band's arm, the common-port VSWR and the isolation to the other port — a 144 / 439 MHz pair on 200 / 320 MHz corners at n = 5 reads 0.112 dB / 1.38 / 34.8 dB and 0.120 dB / 1.39 / 34.3 dB. The component schedule is a read-out (its cells take no typing), and Enter typed in an input synthesises the tab on screen. ⚠ The Q in the textbook estimate is the RESONATOR Q, not the component Q — every band-pass arm holds both an L and a C, so equal component Qs halve it and double the loss. ***EMStudio Pro** — §7 is the paid tier; the free workbench does not include this dialog* |
| **RF Direction Finding** | Watson-Watt/Adcock aperture + octantal error, multi-baseline interferometer ambiguity/accuracy/CRLB, pseudo-Doppler ring sizing, and the correlative manifold built live from NEC2 element patterns. ***EMStudio Pro** — §7 is the paid tier; the free workbench does not include this dialog* |
| **Small-Antenna Designer (VLF/LF)** | Electrically-small analytics: Rr, effective height, efficiency, Chu Q/bandwidth, loading + a band→method picker. The **Top loading & ground** tab designs the classic VLF vertical: hat capacitance (flat-top n-wires / T / inverted-L / plate — measured-model-verified constants), trapezoid effective height, a radial-ground-screen loss estimator (N radials, screen radius, four earth presets) with the honest grid-vs-earth crossover, the η efficiency ladder, and voltage-limited radiated power / bandwidth at your insulation limit |
| **Antenna Isolation Matrix** | *(System menu)* NEC2 Y-matrix isolation/coupling between 2+ wire antennas (the co-site coupling input). Refuses an analysis holding a transmission line or a lumped load, naming it: its drive decks are wires and feeds only, so it would solve without them |
| **Co-site Interference Calculator** | IMD products, receiver desensitization, broadband noise, frequency-plan clashes + a frequency-plan optimizer. **From NEC2 matrix…** takes per-pair isolation from the active document's first EM Analysis (two or more ports and a NEC2 solver); any notes on that NEC-2 model open the Report tab. Enter presses **Analyze**, as a click does — in the dialog, with no Cancel: instant at the default IMD order, but seconds with tens of radios at order 5–7; after the optimizer it replaces the optimizer's note, which lists the TX frequencies it changed from. + radio, − radio, From NEC2 matrix… and the optimizer answer a click or Space, never Enter |
| **Point-to-Point Link Budget** | Path loss (free-space + two-ray plane-earth), received power, fade margin, field strength |
| **Area Coverage Map** | Received-power / field-strength footprint over a lat/lon grid with optional DEM terrain shadowing (single- or multi-edge Deygout / Epstein–Peterson diffraction), antenna-pattern modulation, LF/MF ground-wave (P.368 flat earth or the P.368-10 spherical-earth LFMF port, 0.01–30 MHz to 10000 km), Okumura-Hata / COST-231 clutter environments, and KML export |
| **Multi-Station Service / Interference** | Compose ≥2 transmitters onto one grid; per-cell wanted/unwanted D/U vs an FCC/ITU protection ratio → served / interference-limited / no-service, best-server view, and KML |

### System
| Command | What it does |
|---|---|
| **Antenna Isolation Matrix** | NEC2 multi-port |S21| between every antenna pair — the coupling number every other system tool needs (an analysis holding a transmission line or a lumped load is refused, by name) |
| **Co-site Interference** | Intermodulation products, receiver desensitization, broadband noise, and a frequency-plan optimizer — per-pair isolation from the NEC2 matrix (**From NEC2 matrix…**), its model notes at the head of the Report tab |

*EMStudio Pro adds impedance matching, phased arrays and RF direction finding
to this same group — see [docs/PRO](docs/PRO.md).*

### Setup
| Command | What it does |
|---|---|
| **Detect / Install Solvers** | Setup wizard: backend status — each found solver says where it was found (**found via** your saved path, the `EMSTUDIO_<KEY>` variable, PATH or a standard folder) — one-line install command (apt on Linux, brew on macOS), guided no-sudo source builds with live output — and on Windows, one-click Install buttons that download prebuilt binaries (NEC2, Elmer, gmsh, openEMS since v1.8.0 and — since v1.13.0 — FastHenry, EMStudio's own CLI build; per-user, no admin rights). Since v1.15.0 every row except OpenFOAM on Windows has **Browse… / Clear**: point EMStudio at a solver installed where it does not search — the program itself, e.g. `/usr/local/openEMS-custom/bin/openEMS` — and it is run the way Detect runs it and saved only if it is that solver (its file name must be one Detect looks for — `openEMS`, `nec2c`, `ElmerSolver`…; a renamed copy can still be set with `EMSTUDIO_<KEY>`); a refusal says why, and nothing is saved. Clear forgets it. openEMS's Python has its own row and field. Elmer's row also says where **ElmerGrid** (the mesh converter every Elmer run starts first) comes from — beside the ElmerSolver in use, the one on PATH it will use, or a ⚠ warning when there is none. OpenFOAM's field takes its `etc/bashrc` (Linux/macOS); on Windows OpenFOAM is found where its installer put it |

### Help
| Command | What it does |
|---|---|
| **Assistant** | Grounded answers about this workbench and step-by-step guidance for the task you are on — it reads YOUR model and reports measured quantities from your run rather than generating prose about antennas. Every answer is checked against the model before you see it. **Off by default**, and it needs a local OpenAI-compatible endpoint: nothing leaves your machine unless you point it somewhere that does. ***EMStudio Pro** — §3 is the paid tier; the free workbench does not include this dialog* |
| **EMStudio Pro — install / activate** | Install the EMStudio Pro module from the zip you downloaded after purchase and enter your licence key; also shows whether Pro is currently active, and removes it again. The free workbench is unaffected either way |
| **About EMStudio** | Version, development status, what the workbench is, how results are validated, the solver backends and their licences, credits, and the brand notice — plus a **Questions (Q&A)** button that opens GitHub Discussions ▸ Q&A (see *Getting help* below) |
| **Legal notice & disclaimer** | Intended use (educational / hobbyist / experimental), no warranty and no liability, your duty to verify every result, the no-safety-critical exclusion, and the EMStudio / AJJ³ brand terms. Opens the Disclaimer / Trademark notice / Licence |

Both are always available — no document and no solver needed. A summary of the
same terms is shown once per installed version when you first activate the
workbench.

## Typical workflow

Geometry → select metal → **EM Material** (PEC) → select dielectric → **EM Material**
(εr) → line across the feed gap → **Lumped Port** → sweep on the Analysis →
**Add … Solver** → **Run Solver**.

## Solver quick notes

- **NEC2**: straight wire edges only; feed = the port's edge; second pass computes the
  radiation pattern automatically.
- **openEMS**: automatic domain + mesh (thirds-rule metal edges, substrate
  discretization, and — since v1.14.0 — **each part refined locally**: metal to
  one cell across its thickness, dielectrics to three, so `MeshResolution`
  sets the cell in open space and typical values stay 20–60); runs in a
  separate process — cancel anytime; artifacts stay in the working dir printed
  in the Report view. Every run prints its grid first
  (`EMStudio: FDTD grid nx x ny x nz = N cells, needs about X GB`), and a grid
  openEMS cannot index or this machine cannot hold is refused with those
  numbers instead of crashing. Parts picked inside a group (tree or 3-D view)
  are in the model; touching parts of one material are written as one closed
  STL. `NumThreads` on the solver (0 = all cores) is honoured since v1.14.0.
- **FastHenry**: used by the wire toolkit for bundle impedance cross-checks.
- **Elmer (magnetics)** results include a **Save PDF Report** button (cross-section, |B| field map, powers/L/M/k + BOM).
- **Elmer (magnetics)**: axisymmetric — coaxial cylinders/tubes/rings centered on the
  Z axis; coil currents are PEAK amplitudes, powers time-averaged watts; needs `gmsh`
  + the CSC `elmerfem-csc` package (Detect Solvers shows the install line).
- **OpenFOAM (CFD, add-on)**: needs the **ESI** (openfoam.com) build — Solver Setup
  shows the two install commands on Linux, the Homebrew tap on macOS, and an
  **Install…** button on Windows — native ESI build first (no admin at all;
  serial until Microsoft MPI is installed), WSL2 as the fallback (its one-time
  enable needs Administrator once, which the button explains). A found install is health-checked by actually running it: Ubuntu's own
  archive package aborts on any function object, and the dialog says so instead of
  showing MISSING. EMStudio works fully without it — nothing regresses if declined.

## Cable Designer in 30 seconds

Pick the top-level **Construction** first — **Litz / stranded**, **Coax**, or
**Single wire**:

- **Coax**: pick an RG-58/RG-142 preset (primary-datasheet geometry; stranded
  centres use the effective electrical diameter) or enter 2a/2b + dielectric →
  **Update** → Z0, VF, C′/L′, TE11 cutoff, conductor+dielectric attenuation
  curves and a spec table. **Run full-wave verify** re-solves the same line with
  the Palace lumped-port backend (matched |S11| + full-wave VF vs 1/√εr).
  Attenuation is the smooth-solid-conductor model — real braided cables run
  ~10–45 % higher (stated on the plot and in the spec).
- **Single wire**: conductor size (AWG/mm/mil) + insulation → exact Kelvin
  Rac/Rdc, Rdc, ampacity estimate, spec + PDF.
- **Twisted pair**: bare conductor Ø + insulated OD (= wire spacing) + twist
  lay → differential/odd-mode Z0, VF, C′/L′ and attenuation. Pick a
  **Cat5e/Cat6 preset** (primary-datasheet geometry; εeff honestly from the
  datasheet NVP) or uncheck NVP for the Lefferson twist/insulation model
  (hard-film vs soft insulation classes; the pitch angle is computed for you —
  optimum 20–45°). Check **Shielded (STP)** and give the shield Ø for the
  shielded form (best for d/s ≤ 0.4 — the dialog flags the limit).
- **Bundle**: a member table (label, envelope OD, qty, kind, conductor Ø)
  packs any mix — coax + twisted pairs + wires — largest-first at exact
  tangency positions around the bundle axis (7 equal members give the classic
  OD = 3× hex, fill 7/9). **Add last construction** grabs the envelope of
  whatever you just computed on another page. Reports core/finished OD, fill
  factor and a spec. **Estimate crosstalk**: pick generator/receptor/reference
  members + terminations → near/far-end weak-coupling curves with the
  common-impedance floor and inductive/capacitive dominance (analytic L/C
  when separations/conductor-radius ≥ 4, or the FastHenry option at any
  spacing). Bare/single-ended conductors in this slice — shielded coax and
  differential pairs are excluded by design.
  **Solve convection…**: the ampacity shown elsewhere in this dialog assumes
  ONE cable in unbounded still air, so for a bundle it reads optimistic. This
  runs a real CFD solve on the packing shown on this page — the same geometry,
  never a restated one — and returns the correction. Measured for a trefoil of
  three 20 mm cables in a 200 mm enclosure: **factor 0.80**, i.e. the
  correlation over-predicts cooling by about 25 %.
  ⚠ **Minutes, not milliseconds**, and it needs OpenFOAM installed (Setup ▸
  Solver Setup). ⚠ A **mixed-diameter** bundle gets one factor **per size**,
  all solved together in the same enclosure because the sizes cool each other.
  Measured for 1 × 20 mm with 2 × 10 mm: **0.9479 and 0.8438 — 12.3 % apart**,
  which is why there is no single number. Rate each size with its own; if you
  must use one, use the smallest (the most pessimistic).
  ⚠ **Same size, different current, different factor too.** Two 20 mm cables at
  a 4:1 load difference measure **0.9876 and 0.8346 — 18.3 % apart**, and the
  *lightly* loaded one is the worse cooled: small temperature rise of its own,
  sitting in its neighbour's warm air. Fill the **Current (A)** column to get
  this — each member's own I²R drives its own flux. It is all-or-nothing: a
  part-filled column falls back to one typed gradient rather than inventing a
  load for the blanks, and a current with no conductor Ø is refused.
  ⚠ Do **not** apply a solved factor *and* the NEC 310.15(C)(1) adjustment —
  both derate the same physics and using both derates twice.
- **Litz / stranded** (below):

Type (1–9, New England Wire taxonomy) → strand size (AWG/mm/mil) → operations table:
one row per bunching/cabling operation, innermost first — members, lay length, S/Z
direction, **fiber core Ø** (`auto` = snug ring; Type 6 = cores at the last TWO
levels), and **member wrap** (tape/serve + thickness) — plus the **overall jacket**
(Type-6 default: PVC 1/8″ wall). `auto` everywhere follows industry practice.
**Update** → tabs: Cross-Section (strands, cores, tape rings, jacket — visual
check), AC Resistance (isolated + in-winding curves, W/m at your current),
Spec/BOM (build-house cabling schedule with conductor + finished ODs). Export:
Markdown spec; FreeCAD profile compound for Part Sweep/Loft along a helix.
Per-bundle current sharing: the **Current Sharing…** button runs FastHenry
once at f max and shows the imbalance, the relative spread and a bar per bundle
of the final cabling level — seconds for 4-6 members, minutes for 20, and a
40-member level stops at FastHenry's one-hour limit. Its model is a symmetric
ring, so it shows 1.000 plus FastHenry's numerical error and does not grade the
twist; per-strand sharing (twist quality as a number) is the
`emstudio.wire.current_sharing` API (`analyze_paths`) +
`tests/validation/wire_current_sharing.py`.

## Before a solve starts: "how long will this take?"

Every solve asks first, showing what it is expected to cost and letting you
back out. Three things about that number are worth knowing:

* **It comes from YOUR machine's measured history, not a formula.** A cost
  model can give the shape of a problem but never a duration — the constant is
  the machine. So the first run of a given size on a new machine says it has
  **no estimate yet** rather than inventing one, and gets more useful as you
  run more. An estimate borrowed from a neighbouring problem size is labelled
  EXTRAPOLATED.
* **A full S-matrix costs one solve per port.** Both full-wave backends excite
  a single port per run, so `FullSMatrix` on a 4-port is four solves, and the
  estimate says so.
* **openEMS is priced on the grid it will actually build** (local refinement
  included) since v1.14.0. The history from earlier versions was keyed
  differently, so the first openEMS solve of each size after the upgrade says
  **no estimate yet** once.

Tick *Don't ask again* in the dialog to silence it (preference
`MuteSolveEstimate`). It can never block a solve: if the estimate itself
fails, the run proceeds.

**Enter typed in an input does not press a sweep or solve button** in the
System Matching Designer, the Array Designer, RF Direction Finding, or the
Conjugate Heat Transfer, Wind Loading and Convection dialogs (the Convection
Designer — opened from the Cable Designer's Bundle page or for the reference
trefoil — and the selected solid's). Enter, typed to finish a number or a
choice, presses a dialog's *default* button: in the System Matching Designer
that is **Design**, which changes nothing outside the dialog, while a button
that has the focus there — one you tabbed to, or just clicked — answers its
own Enter, all but Sweep & ingest: with the focus on it Enter is still
Design (the matching designer's Verify, which solves nothing, does answer
its own Enter). The other six have no default, so Enter presses nothing
there, and a button that has the focus answers **Space**. The Element
Designer's **Verify** (*Verify with NEC2*, or *Verify with openEMS* on the
patch, IFA and PIFA pages) is not pressed by Enter either, even just
clicked. In these dialogs a sweep or a solve starts only when you press its
button — a click, or Space when it has the focus.

**Enter typed in a box does not edit your design or document, open a box or a
web page, or start a build, either.** In the Cable and Litz Designers Enter
presses **Update** (it recomputes, on every construction page), in Co-site
**Analyze**, in the Element Designer **Recommend family**; in Multi-station,
Coverage, the results windows and Solver Setup it presses nothing — no button
there answers Enter, not even one you just clicked — and the Pro teaser's Enter
closes it. Buttons that add or remove a row, a level or a member, build into the
document or start a solver run answer a click, or Space when they have the focus
— never Enter, not even right after you clicked them. A button that only opens
a box — *PDF Report…*, *Save spec / BOM…*, *Open Small-Antenna Designer…* —
still answers Enter while it has the focus, so right after a click Enter opens
its box again (Escape closes it). Solver Setup's *Build…* and *Install…*
questions, and *A build is still running — abort it?*, default to **No**
(quitting FreeCAD with Solver Setup closed and a build running behind it asks
nothing: the build is stopped); on
Windows, OpenFOAM's route box — reached by a click on its *Install…* — has **Cancel** as its default (*Install native (recommended)* takes a click), so a stray Enter there starts no download. And in the Element Designer
an Enter in f0, Conductor Ø or K keeps a Length you typed — after you stepped
the box with the arrow keys, Page Up/Down, its own arrow buttons or the mouse
wheel too — and an Enter in an untouched Length leaves it *synthesized*. A
real change of f0, its unit, Conductor Ø, the wire type, the K mode or K still
re-synthesizes the Length — a step is one — and retyping a number key by key
can be one: each keystroke that leaves the box at a different valid number is
a change (300 typed over 300 MHz passes through 3 and 30 MHz). The one change
of f0 that keeps a typed Length is **Length → f₀**'s own: f0 moves to that
length's frequency and the length stays the one you typed. In Co-site an
Enter in **Isolation** that leaves its figure as it was — an emptied box
included, which Enter puts back — keeps a per-pair matrix adopted with *From
NEC2 matrix…*, and the Analyze that Enter presses uses it. A real change of
the figure, even one you undo (Up, then
Down), goes back to one value for all pairs: the line under the box says
*scalar (all pairs)* and the matrix's notes leave the Report tab. Retyping
can be one too: 30 typed over 30 dB passes through 3 dB. Click *From NEC2
matrix…* again to re-run and re-adopt the matrix.

## Where results live

Every run's working directory (deck, raw solver output, `port_1.csv`,
`port_1.s1p` — or `.s2p`/`.s3p` when the full S-matrix was solved —
`farfield_port_1.csv`, and `loads.csv` when the analysis holds lumped
loads, NEC-2 or openEMS) is printed in the Report view.

## Troubleshooting

- Workbench missing → check the Mod symlink; FreeCAD 1.1 reads
  `~/.local/share/FreeCAD/v1-1/Mod/`, FreeCAD 26.3 `…/v26-3/Mod/`.
- Solver missing → **Detect / Install Solvers** prints exact install commands. Installed where
  EMStudio does not search? Use that row's **Browse…** and pick the program itself (v1.15.0).
- Wrong resonance → raise `MeshResolution` / `DomainPaddingWavelengths` on the
  Analysis object — but watch the grid line each openEMS run prints: away from
  locally refined parts the cell count grows as MeshResolution³, and EMStudio
  refuses a grid openEMS cannot index (1,431,655,765 cells) or this machine
  cannot hold (~125 bytes per cell, over 80 % of RAM; set
  `EMSTUDIO_OPENEMS_ALLOW_LARGE=1` in the environment FreeCAD starts from to
  lift the RAM limit only).
- **openEMS: thin parts no longer need a huge MeshResolution.** Since v1.14.0
  each part is refined locally (metal to one cell across, dielectrics to
  three), so keep MeshResolution 20–60. A part refused as thinner than one
  FDTD cell (now only where even local refinement cannot fit — a foil, say) is
  named, with the price of the fix. Thin-walled tubes can be modelled as solid
  rods (the message says when) — a coax shield never: the message says so when
  something is inside the tube — and wire antennas belong in NEC2.
- **openEMS "WARNING - … reaches no geometry"** → that reference is NOT in the
  model (a face that no longer exists after an edit, a sketch or an edge in a
  metal or dielectric material). Parts picked inside a group are in the model.
  Two materials over the same volume at the same Priority are warned too:
  give the one that should win the higher Priority.
- **NEC-2 "could not solve the model at X MHz … is NaN (not a number)"** →
  NEC-2 found no solution there, so nothing from that run is used. Check the
  model's loads and wire geometry. The segment it names is NEC's own number,
  counted over every wire in the model (a wire's own segments start at 1).
  (EMStudio 1.14.0 and older showed this as a one-point sweep with Zin =
  0 + j0 — a dead short — and no error; the Antenna Isolation Matrix said
  "wire tag 1 has 0 segments".)
- **NEC-2 "The analysis sweep cannot be run by NEC-2: FrequencyStart is
  0 MHz …"** → NEC-2 has no solution at 0 Hz (DC) or below. Set the
  analysis's `FrequencyStart` and `FrequencyStop` above 0 Hz. (EMStudio
  1.14.0 ran a sweep from 0 Hz and left the 0 Hz point out without a word;
  from a negative start NEC-2 ran on, and in 1.14.0 neither a time limit
  nor Cancel could stop it.)
- **A solve that never finishes** → press Cancel: it stops the solver
  and every process it started, such as Palace's MPI ranks, and it reaches
  the meshing steps too (in 1.14.0 and older it only closed the dialog, and
  the solver ran on). Every run also stops itself at the solver time limit:
  24 hours unless you change it under **Setup ▸ Solver Setup** ("Stop a
  solver after"; 0 means never). Until v1.18.0 the limit was fixed and
  hidden: 4 h for openEMS and NEC-2, 1 h for Palace, Elmer and FastHenry.
  A failed NEC-2 run's error ends with the last lines
  of its output file, where nec2c writes the reason (for example
  "SEGMENT CONNECTION ERROR").
- **openEMS STL warnings** → "shared by more than two triangles" means two
  faces of that part touch along a line or at a point (open a small gap, or
  make the parts overlap); "NOT in the model at all" means the surface is open
  (close the mesh, or draw a flat sheet axis-aligned).
- **openEMS "could not place port N"** → the port's edge must run across the
  feed gap with both ends on metal, inside the domain. openEMS had dropped the
  port, which before v1.14.0 gave an all-NaN result reported as finished.
- **openEMS "port N touches no metal"** → the port's edge is in air. Draw it
  from conductor to conductor with both ends ON metal.
- **openEMS "port N lies INSIDE the metal" / "lies ON the metal" / "passes THROUGH the metal"** →
  the port is shorted (|S11| = 1 everywhere). A port is a short LINE across a
  GAP between two conductors, not a face of one of them: leave a gap, draw a
  line across it, attach the port to the line.
- **openEMS "port N's line runs … mm into"** → the port line was drawn too
  long and ends inside the metal; the result is then wrong (measured, tutorial
  43: 0.6 mm too far turned a −27 dB match into −15 dB). End the line ON the metal's
  surface at both ends and run again.
- **A plastic part inside a metal one** (a lens in a pipe) → the higher
  `Priority` wins the shared volume; new metals start at 10 and new
  dielectrics at 5, so metal wins by default.
- **openEMS waveguide "below its cut-off"** → samples below the mode's cut-off
  (TE10: c/2a) have no answer and are left out. Start the sweep above the
  cut-off.
- **openEMS "stopped at its timestep limit" / "had to CUT its excitation
  pulse"** → the run ended at `MaxTimesteps` before the fields decayed, so the
  S-parameters may be wrong: raise the solver's `MaxTimesteps` and re-run (a
  VHF antenna meshed down to millimetre hardware can need 100,000+ steps; the
  default is 30000). A NOTE instead means openEMS never measured the decay (it
  measures every ~4 s, so short runs are unmeasured).
- **A pattern titled "Directivity" instead of "Gain"** (openEMS) → at that
  frequency the port accepts too little of the incident power for the run to
  measure the radiation efficiency (a badly matched band edge), so EMStudio
  reports directivity — an upper bound on gain — and a note under the summary
  says how much power the port accepted. The floor is 20 % at the default
  `EndCriteriaDB` −40 dB, 2 % at −60 dB: set a deeper `EndCriteriaDB` for a
  measured gain further out of band.
- **The same openEMS model gives slightly different numbers each run** → that
  is openEMS: it checks its end criterion every few seconds of wall-clock time,
  so the run stops at a different timestep on a busier or faster machine. At
  the default −40 dB expect S11 to move by up to ~0.02 and the gain by ~0.2 dB;
  directivity hardly moves. `EndCriteriaDB` −60 dB cuts it about tenfold.
- **Amber ⚠ lines under the Results summary** are the run's own warnings: the
  numbers above may be wrong — for example openEMS stopped at MaxTimesteps
  before EndCriteriaDB, so raise MaxTimesteps and re-run. Plain "Note:" lines
  say what a number is worth or what was left out of the model. Hover over
  "… and N more" to see them all; every one is also in the Report view.
- **VSWR tab looks empty** → it is not. Read the summary line under the tabs:
  if the minimum VSWR is above 10 the plot switches to a log scale, because
  nothing in the band is close to a match. An electrically small antenna with a
  fraction of an ohm of feed resistance really does sit at VSWR 400+; it needs a
  matching network, not a re-run.
- **No frequency picker/slider on the Pattern tab** → the run produced one
  pattern. Accept the Pattern Frequencies pop-up when you press Run Solver
  (or run **Analysis ▸ Pattern Frequencies…**), then solve again.
- **"Thin-wire check" warning under the results** → NEC-2's kernel assumes a
  segment is ≳ 8 wire radii long and says nothing when it is not. Use a thinner
  conductor, a coarser wire path, or a volume solver (Elmer 3-D / Palace).
- **"… is NOT connected to …" note under the results** (or in the Antenna
  Isolation Matrix summary, or at the head of the co-site calculator's Report
  tab after **From NEC2 matrix…**) → a wire END was drawn
  onto another wire, and NEC-2 joins wires only where segment ENDS meet on the
  centre line, so it solved them apart. Make that point a vertex of the other
  wire (draw it as two edges meeting there, both kept in its material); if the
  note says the segment carries the feed or a lumped load, give that its own
  short edge and join the wire at one END of it; if it says the end is off the
  centre line, draw it ON the centre line. User Manual: *Wires that touch in
  the drawing but not in NEC-2*; **tutorial 39** walks through it on the
  shipped dipole.
- **"NEC-2 cannot solve this model as drawn — nec2c would stop with an error
  or never finish" when you press Run Solver** → two
  wire ends nearly meet but are joined from one side only (or a wire goes
  under the ground plane, or lies in it), and nec2c would stop with "SEGMENT
  CONNECTION ERROR" or never finish. The message names both edges and the
  point: snap the two ends together (draw both edges to one shared vertex);
  for a point part-way along an edge, make it a vertex of that edge first;
  keep every point at z >= 0. User Manual: *Connections NEC-2 cannot solve*.
- **"NEC-2 cannot solve this model as drawn: wires lie along each other in
  the same place" when you press Run Solver** → a wire is in the model
  twice, or two wires overlap along a line, and NEC-2 would solve that
  WITHOUT an error into a meaningless answer (a dipole drawn twice reads
  about 0 - j0.0002 ohm). The message names both edges: an edge listed by
  two materials (or twice in one) — remove it from one; a copy left on top
  of the original, or a line drawn twice (a copied arc too) — delete one;
  two wires overlapping — trim one so they meet END to END at a shared
  vertex; a wire inside another — delete it, or move it the two radii
  added away; a coil whose turns are closer together, centre to centre,
  than its wire radius — more pitch or a thinner radius; two wires the
  deck's six figures write in one place far from the origin — move the
  model nearer the origin. Wires that touch, or meet at a point and part
  (a V, a T, a crossing, two arcs from one vertex), are not refused —
  unless one ends still inside the other. User Manual: *A wire drawn
  twice*.
- **"The direction-finding manifold cannot be built from these element
  positions" when you press Verify in RF Direction Finding (Pro)** → two of
  the ring's elements are closer together than their wire radius, which is
  a fixed 0.5 mm whatever the frequency. NEC-2 would solve that without an
  error, and the manifold would be built from a meaningless solve. It
  happens with a small ring at a high frequency (16 elements at
  R = 0.05 lambda from about 11.7 GHz; 5 elements from about 35 GHz): use a
  larger ring radius or fewer elements. The message comes after Verify's
  prompt to approve its solves; it names the closest two (E1 is the element
  at bearing 0), and the lines after its first paragraph speak of edges and
  materials — the first paragraph's fix is the one that applies.
- **"nec2++, the NEC-2 engine this run would use, cannot run this model as
  drawn" when you press Run Solver (EMStudio's Windows nec2++)** → nec2++
  2.3.4 refuses any wire that ENDS part-way along another wire, crosses it
  or runs inside it (nec2c joins an end at a segment boundary instead), so
  EMStudio stops before the run and names both edges and the point. Make
  that point a vertex of the other wire — draw it as two edges meeting
  there, both kept in its material — so the wires meet END to END; if that
  wire carries the feed, draw it as THREE edges instead (the middle one
  carrying the port, centred where the feed is now, ending at the
  junction), or the feed moves; for a crossing, a vertex of both, or
  re-route them more than the two radii apart. The same refusal comes from
  the Antenna Isolation Matrix and the Array Designer. A nec2++ you built
  yourself is not checked first: it refuses on its own — "GEOMETRY DATA
  ERROR -- WIRE #m … INTERSECTS WIRE #n", or from necpp's current master
  "SEGMENT #n … MIDPOINT LIES WITHIN SEGMENT #m" — with EMStudio's junction
  notes after it; the numbers are deck wires (`case.nec` in the run
  folder). User Manual: *Wires nec2++ refuses*.
- **"… is written ON it (z = 0)" note under the results** (or in the Antenna
  Isolation Matrix summary, or at the head of the co-site calculator's Report
  tab after **From NEC2 matrix…**) → a base drawn a
  hair off the ground plane (within 1 mm, above or below it) was written on
  it, because NEC-2 would otherwise have left it floating beside the ground,
  or refused it — or, on very long segments, NEC-2 grounds it anyway (a few
  mm up) and it is now fed at its base, not its centre. Nothing to fix; draw
  the base at z = 0 to make the note go away. If it says the base was NOT
  written on the plane, a wire leaves it level (it would then lie in the
  plane): draw the base at z = 0 with every wire rising from it, or lift the
  junction clear of the ground. User Manual: *A base drawn a hair off the
  ground plane*.

## Getting help

- **Questions** → GitHub Discussions, Q&A:
  https://github.com/king-aj3/EMStudioFree/discussions/categories/q-a (also **Help ▸ About EMStudio ▸ Questions**).
- **Bugs** — a crash, a failed install, a wrong number → an issue at
  https://github.com/king-aj3/EMStudioFree/issues with the error text and
  FreeCAD's version block (Help ▸ About FreeCAD ▸ Copy to clipboard).
- **EMStudio Pro** licence or install trouble → support@ajj3.us.
