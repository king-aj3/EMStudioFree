# EMStudio Tutorials — start here

Every tutorial below ends in **a number you can check**, and names the
automated test that pins it. That is the point of the series: you should not
have to take anyone's word for what this tool does, least of all mine.

They are ordered by **what you need installed**, not by topic. The first one
needs nothing but the workbench. Nothing here is a video — each is a document
that ships with EMStudio, a button, and a number.

> **New here?** Do #1 and #2 in that order. Together they take about ten
> minutes and they answer "does this thing work" honestly.

---

## How to read a tutorial

Each has the same four parts:

| part | what it is |
|---|---|
| **Needs** | what must be installed. "Nothing" means the workbench alone. |
| **Do** | the clicks, in order. |
| **You should see** | the number, with the range the automated test allows. |
| **Prove it** | the validation gate that asserts the same thing, so you can re-run the check yourself rather than trusting the screenshot. |

⚠ **Ranges, not point values.** A solver on your machine, your mesh and your
version will not reproduce a reference run to the last digit, and a tutorial
that implies it would be lying. Each "you should see" quotes the **gate window**
— the range the project guarantees — and the reference measurement inside it.

⚠ **Run the gates yourself.** Everything in the free workbench is checked by
tests that ship with it:

```bash
git clone https://github.com/king-aj3/EMStudioFree
python3 tests/validation/run_battery.py        # the FAST tier, no solver needed
```

The heavier benchmarks (TEAM Problem 7, the NBS Yagis, the full-wave runs) are
in the **SOLVER tier** and need the backends installed:
`python3 tests/validation/run_battery.py --all`.

---

# The tutorials

## 1. A Yagi from requirements, with no solver at all

**Needs:** nothing. The Element Designer is analytic — no backend, no install.

**Do**
1. **EMStudio ▸ Tools ▸ Element Designer**.
2. Family **Yagi-Uda**, design frequency **400 MHz**, boom **0.8 λ**.
3. Read the table it prints, then **Create** to drop the real geometry into
   your document.

**You should see** a forward gain near **9.2 dBd**. That figure is not ours: it
is the measured gain for a 0.8 λ boom in **NBS Technical Note 688**, the
standard reference for Yagi design, and the synthesiser is built from its
tables. The gate allows **8.3–9.9 dBd** and requires front-to-back **> 10 dB**.

**Prove it** — `tests/validation/yagi_nec2.py`. It solves the synthesised
geometry in NEC2 and checks it against TN-688 across **four boom classes**
(measured 7.1 / 9.2 / 10.2 / 12.25 dBd), agreeing to **±0.25 dB**.

⛳ **Why this is first.** It is the shortest path from "I installed a thing" to
"that is a real number from a real reference", and it needs no solver. If this
does not convince you, stop here and you have lost five minutes.

---

## 2. Your first solve: a half-wave dipole

**Needs:** **NEC2**. On Windows: **EMStudio ▸ Setup ▸ Detect / Install
Solvers** has a one-click install. It is a small download.

**Do**
1. Open `examples/dipole_300MHz.FCStd` (it ships with the addon).
2. Switch to the **EMStudio** workbench.
3. Press **Run Solver**. It takes seconds.

**You should see**, in the results window:

| quantity | gate window | reference run |
|---|---|---|
| resonance | 290–303 MHz | 296.3 MHz |
| feed-point R | 64–79 Ω | 71.9 Ω |
| S11 vs 50 Ω | better than −12 dB | — |
| peak gain | 1.9–2.4 dBi | 2.13 dBi |
| pattern | peak broadside, deep null off the wire ends | — |

The textbook half-wave dipole is **73 Ω** and **2.15 dBi**. You are looking at
a solver reproducing a result you already know, which is the only useful way to
start trusting one.

**Prove it** — `tests/validation/dipole_nec2.py`, which asserts every row above
plus the axial null (< −20 dBi) and that the current peaks at the centre of the
wire, not the ends.

---

## 3. A PCB patch antenna, full-wave

**Needs:** **openEMS**. It installs separately — **Setup ▸ Detect / Install
Solvers** tells you whether one is present and gives you the instructions if
not. **On Windows there is a one-click Install… button since v1.8.0** — it
downloads a prebuilt openEMS plus a local Python venv into
`%LOCALAPPDATA%\EMStudio\solvers\`, per-user, no admin rights. On Linux it is
still a source build, and on macOS a Homebrew formula; those are said out loud
rather than discovered by you.

**Do**
1. Open `examples/patch_2p4GHz.FCStd` — an inset-fed patch on 1.524 mm
   RO4003-class substrate (εr 3.38).
2. **Run Solver**. This is a real FDTD run: minutes, not seconds.

**You should see** an S11 dip **below −10 dB**, landing in **2.30–2.50 GHz**
against a 2.4 GHz design, and a broadside pattern with peak gain in
**4.5–9.5 dBi**.

⚠ **Expect it to be a little off 2.4 GHz, and know why.** The patch is *sized*
by a transmission-line model that is only good to about **±5 %** on resonance.
That is not a bug in the solver — it is the difference between a synthesis
formula and a full-wave answer, and seeing the gap is the lesson. The full-wave
solve is what settles it.

**Prove it** — `tests/validation/patch_openems.py` (and `patch_stl_openems.py`,
which runs the same patch through the STL import path and must land in the same
window).

**Design your own:** **EMStudio ▸ Tools ▸ Element Designer**, family
**Patch** — it asks for frequency, dielectric constant, substrate height and a
target feed impedance, works the dimensions out from the same model, and sets
the analysis up so **Run Solver** works immediately. ⚠ **Templates ▸ Template:
Patch Antenna** is a different thing: it drops this fixed 2.4 GHz tutorial
geometry in with no questions asked. It is the right button for reproducing
*this* tutorial and the wrong one for designing your own — tutorial 34 takes
the Element Designer route to 3.5 GHz.

---

## 4. S-parameters, and a `.s2p` for your VNA

**Needs:** **openEMS** (as #3).

**Do**
1. Open `examples/notch_filter_msl.FCStd` — a 50 mm, 0.6 mm-wide microstrip
   line on 0.254 mm RO4350B (εr 3.66) with a quarter-wave stub.
2. On the solver object, tick **`FullSMatrix`**. *(Leave it off and you get a
   correct `.s1p`; see below.)*
3. **Run Solver**, then **Export Touchstone** in the results window.

**You should see** an S21 notch near **3.66 GHz**. The analytic quarter-wave
prediction is **3.683 GHz**; the reference run measured **3.662 GHz**, i.e.
**−0.6 %**. The gate allows **±8 %** against the analytic value and **±3 %**
against the stored reference, and separately requires the result to be
**passive** (max |S| ≤ +0.2 dB) — a full-wave run that quietly produces gain is
the classic silent failure.

⚠ **Read the export button.** It is labelled with the order it can actually
write — `Export Touchstone (.s2p)…` once all four terms exist, `.s1p` when they
do not. Both backends excite **one port per run**, so one excitation gives one
*column* of the S-matrix: S11 and S21, and nothing about S12 or S22.
`FullSMatrix` runs the second excitation. Ask for an order the solve cannot
support and it **refuses and names the missing terms**, rather than mirroring
S21 and zeroing S22 into a file you would then compare against a measurement.

⛳ **It costs one solve per port**, and the run tells you roughly what that will
be before it starts.

**Prove it** — `tests/validation/msl_notch_openems.py` for the notch and
passivity, `touchstone_export.py` and `n_port_smatrix.py` for the export rules
(including that an incomplete matrix is refused).

---

## 5. RG-58, checked against its own datasheet

**Needs:** nothing. The Cable Designer is analytic.

**Do**
1. **EMStudio ▸ Tools ▸ Cable Designer**, **Coax** page.
2. In the preset dropdown (it opens on *Custom geometry*), choose
   **`RG-58C/U (50 ohm, solid PE)`**.

**You should see** numbers you can check against any Belden datasheet without
leaving your chair:

| quantity | what EMStudio reports | the datasheet |
|---|---|---|
| Z0 | **50.0 Ω** (stranded-centre effective diameter) | 50 Ω |
| velocity factor | **66.7 %** | 66 % (solid PE, εr 2.25) |
| capacitance | **≈ 101 pF/m** | Belden 30.8 pF/ft |

⚠ **The physical envelope gives 47.5 Ω, and that is not an error.** RG-58's
centre conductor is *stranded*; using the outer envelope of the strands instead
of the effective diameter is what moves 50.0 to 47.5. The tool reports both,
because the discrepancy is the useful part.

**Prove it** — `tests/validation/cable.py`, which pins all three rows above,
the TEM identity Z0 = √(L′/C′), attenuation scaling exactly as √f, and the same
treatment for RG-142 against its MIL window.

⛳ **Why this one comes early.** EMStudio is not only an antenna tool. The
Cable Designer does litz (Types 1–9), coax, twisted pair and multi-conductor
bundles with crosstalk, ampacity and thermal rise — and it needs no solver
installed at all.

---

## 6. Millimetre wave: a WR-22 waveguide at 40 GHz

**Needs:** **Palace**. **EMStudio ▸ Setup ▸ Detect / Install Solvers** reports
whether one is present.

⚠ **Read this before the numbers, because it is the part people get wrong.**
EMStudio is validated to **57 GHz for CLOSED STRUCTURES** — waveguides and
cavities. For *antennas* the gated ladder stops far lower: the highest-frequency
radiating structure with a gate behind it is the **30 GHz standard-gain horn**
of tutorial 33, and below that the **3.5 GHz n78 patch** of tutorial 34, the
**2.45 GHz printed inverted-F** of tutorial 35, the **2.435 GHz patch** of
tutorial 3 and the **1.892 GHz PIFA** of tutorial 36 — the last of these being
the only one anchored to a MEASUREMENT rather than to a computation. Full-wave Maxwell has no physics break at mmWave — the only real
cost is a finer mesh — but "no reason it should fail" is not the same as
"checked", and this project only claims the second. If you are here for a 28 GHz
patch, this tutorial shows you the solver is sound at that frequency; it does
not show you that we have validated an antenna there.

**Do**
1. Open `examples/waveguide_wr22_40GHz.FCStd`. It is the same waveguide template
   as the WR-90 example, at Ka-band dimensions: **a = 5.69 mm, b = 2.845 mm**,
   10 mm long, swept **38–42 GHz**.
2. **Run Solver**. Palace order 2; expect **under a couple of minutes** on a
   desktop core. ⚠ A single wall-clock figure is wrong on somebody's machine,
   so this series quotes a band rather than a stopwatch reading.

**You should see** a section that behaves like a matched TE10 line:

| quantity | gate window | reference run |
|---|---|---|
| \|S21\| deviation from 0 dB | < 0.05 dB | **5.4e-6 dB** |
| \|S11\| across the band | < −30 dB | **−106 dB** |

**Why those are the right numbers.** WR-22's TE10 cutoff is *c*/2*a* =
**26.34 GHz**, so at 38–42 GHz you are well into propagation: a uniform,
correctly-terminated guide should pass essentially everything and reflect
essentially nothing. \|S21\| ≈ 0 dB and \|S11\| far down is not an impressive
result — it is the *only* correct one, which is exactly what makes it a good
check. A solver that is meshing badly at 5 mm wavelengths cannot fake it.

⛳ **Try breaking it, because that is where the learning is.** Drop the
frequency sweep below 26.34 GHz and re-run: \|S21\| should collapse, because the
guide is now evanescent. The cutoff is a hard physical edge and the solver
should find it without being told.

**Prove it** — `tests/validation/mmwave_palace.py`. It runs this exact geometry
and asserts both rows above, and alongside it solves **two PEC cavities** whose
TE101 must match the closed form to better than 0.1 %: measured
**39.0255 GHz (+0.003 %)** and **56.9092 GHz (+0.002 %)**. The 57 GHz point is
there specifically to prove headroom past 40 GHz.

⛳ **What is still missing, said plainly.** The gated radiating points are
**1.892 GHz**, **2.435 GHz**, **2.45 GHz**, **3.5 GHz** and **30 GHz** — five
rungs, not a continuum, and everything between them is *feasible* rather than
*checked*. ⚠ They are also not equally strong, and the ranking matters more
than the frequency: tutorial 36's **PIFA is checked against a published
anechoic-chamber MEASUREMENT** (+0.22 %), which is the strongest form of
anchor here and the only one of that kind; tutorial 3 reproduces an external
published geometry, tutorial 33 an external published gain curve, tutorial 35
an external published example that prints no numbers, and tutorial 34's n78
patch is checked only against our own synthesis. So **handset antennas now
have their measured anchor** — but mmWave *antenna* work at 28 GHz (patches,
arrays on substrate) still rests on one gated Ka-band horn, and one gated
point is not a validated band.

## 7. Induction heating, against measured laboratory data

**Needs:** **Elmer** and **gmsh**. **EMStudio ▸ Setup ▸ Detect / Install
Solvers** reports whether both are present.

⛳ **This is the strongest number in the project, and it is worth saying why.**
Every other anchor in this series compares a solver against a *formula*. This
one compares it against a **bench measurement** — TEAM Problem 7,
*"Asymmetrical Conductor with a Hole"* (Fujiwara & Nakata, COMPEL 9(3) 1990),
a standard the computational-electromagnetics community published precisely so
that codes could be checked against reality rather than against each other.

**Do**
1. **Templates ▸ Template: Induction Heating**, or open
   `examples/induction_billet.FCStd`.
2. **Run Solver.** The TEAM 7 geometry is an aluminium plate 294 × 294 × 19 mm
   (σ = 3.526e7 S/m) with an off-centre 108 × 108 mm through-hole, driven by a
   racetrack coil of **2742 ampere-turns at 50 Hz** sitting 30 mm above it.
   Expect **a few minutes** — it meshes to roughly 123 000 tetrahedra and runs
   two full periods as a transient.

**You should see** the vertical flux density along the measured **A1-B1 line**
(y = 72 mm, z = 34 mm) tracking the published points:

| quantity | gate window | reference run |
|---|---|---|
| RMS(Bz − Bz_measured), normalised by max\|Bz_measured\| = 7.811 mT | ≤ **10 %** | **2.83 %** |

⚠ **Read that metric carefully, because the obvious one is wrong here.** It is
an RMS error normalised by the *peak* of the measured curve — **not** a
point-by-point percentage. The A1-B1 line **crosses zero at x ≈ 0.09 m**
(the measured value there is 0.036 mT), so a relative error at that point
divides by almost nothing and explodes to a meaningless number. Any tool that
quotes you a point-wise percentage on a curve that changes sign is telling you
about its arithmetic, not its physics.

**What the curve should look like**, so you can sanity-check the shape before
you trust the number: Bz is negative under the solid part of the plate, crosses
zero once near x ≈ 0.09 m, and peaks near the **hole edge** at x ≈ 0.126 m
(measured 7.811 mT). Eddy currents cannot flow through the hole, so they crowd
around it — that peak is the whole point of the benchmark.

⛳ **The companion gate is the analytic tier.** `induction_elmer.py` puts the
same solver against the exact Bessel-function solution for a billet in a
uniform field: **+0.03 % at 1 kHz** and **+1.26 % at 10 kHz**. Sub-percent
against a formula, ~3 % against a laboratory — that ordering is what you should
expect from any honest FEM chain, and if you ever see it reversed, be
suspicious.

**Prove it** — `tests/validation/team7_elmer.py` (SOLVER tier). It runs the
full production pipeline (gmsh → ElmerGrid → writer → ElmerSolver) and asserts
the window above against all 17 published points. ⚠ Its self-pinned solver
norms are **gmsh-version-locked**: gmsh 4.12.1 reproduces them bit-for-bit,
4.15.2 moves them ~0.1 %. Same deck, same code, different mesher — which is
itself worth knowing before you blame a solver for a number that moved.

---

## 8. Wireless power: two coils, and the coupling between them

**Needs:** **Elmer** and **gmsh**.

**Do**
1. **Templates ▸ Template: WPT Coil Pair**, or open
   `examples/wpt_coil_pair.FCStd`. Two identical coaxial coils: **10 turns,
   mean radius 50 mm, 2 × 2 mm square cross-section**.
2. **Run Solver** for a single gap, or **Analysis ▸ WPT: Sweep Coil Gap** to
   get the curve that actually matters to a designer.

**You should see**, at a **20 mm** gap:

| quantity | gate window | reference run | compared against |
|---|---|---|---|
| L₁ (self-inductance) | 1.5 % | **25.6827 µH** (−0.39 %) | Maxwell/Grover GMD, 25.782448 µH |
| M (mutual) | 1.5 % | **6.7392 µH** (−0.21 %) | Maxwell's coaxial-filament formula |
| k = M/√(L₁L₂) | 2 % | **0.26243** (+0.18 %) | 0.26195 |

And from the sweep, k falling monotonically as the coils separate:

| gap | 8 mm | 18 mm | 35 mm | 55 mm |
|---|---|---|---|---|
| k | **0.4712** | **0.2851** | **0.1525** | **0.0832** |

**Why this is the useful check.** Coupling coefficient is the number a wireless
power link lives or dies on, and it is brutally sensitive to geometry — which
makes it a much sharper test than inductance alone. Note the two analytics are
independent: the self-inductance comes from Grover's GMD formula, the mutual
from Maxwell's elliptic-integral filament formula. Agreeing with both to a few
tenths of a percent is not one lucky calibration.

⛳ **A third check runs for free**: L₂ must equal L₁, because the coils are
identical. The gate asserts they match to **0.02 %**. A mesh that treated the
two solids differently would show up here first, and it is the cheapest
sanity check in the file.

**Prove it** — `tests/validation/wpt_elmer.py` (SOLVER tier). Gate A does the
analytics above at 10, 20 and 50 mm; Gate C re-runs the sweep through the same
parametric command the menu uses, so the number you get from the GUI is the
number that was gated.

---

## 9. A 3-D solenoid on your own geometry

**Needs:** **Elmer**, **gmsh**, and FreeCAD (this one goes through the solid
modeller, not a wire model).

⛳ **What makes this different from #7 and #8.** Those run a prepared template.
This one is the **general 3-D path**: you hand EMStudio *solids*, it exports
them as BREPs, meshes them conformally, and solves the WhitneyAV chain. It is
the route by which any coil you can draw becomes a magnetostatic model.

**Do**
1. **Templates ▸ Template: 3-D Solenoid (Magnetostatic)**, or open
   `examples/solenoid_3d.FCStd`.
2. **Run Solver**. About **30 seconds** on the template's default mesh.

**You should see** the on-axis centre flux density matching the exact
thick-solenoid closed form:

| quantity | gate window | reference run |
|---|---|---|
| centre Bz, template default mesh | **4 %** | **8.27277 mT** vs exact 8.37806 mT (**−1.26 %**) |

⚠ **Two things about that window, because they are easy to misread.**

1. **4 % is the *template* tier, not the engine's accuracy.** The template
   meshes fast so the tutorial finishes in half a minute. The same physics on a
   fine mesh is gated at **−0.55 % at the centre** and −1.21 % at the worst
   end point (`whitney3d_elmer.py`). If you refine, you should move toward the
   tighter figure — and if you do not, your mesh is the problem, not the solver.
2. **The sign of Bz is mesh-arbitrary and the gate ignores it.** A closed coil
   has no intrinsic "up": the circulation sense falls out of how the mesh
   happens to orient the conductor loop. If your result comes back negative,
   nothing is wrong. The gate compares magnitudes on purpose, and that is
   recorded rather than silently absorbed.

**The drive is worth checking too** — the template sets **+500 ampere-turns**
(25 turns × 20 A). Ampere-turns, not amps, is what a magnetostatic solve
actually consumes, and getting that distinction wrong is the single most common
way a coil model comes out by an exact integer factor.

**Prove it** — `tests/validation/solenoid3d_elmer.py` (SOLVER tier, runs under
`freecadcmd` because it needs the BREP export) for the template path, and
`tests/validation/whitney3d_elmer.py` for the engine tier: a thick finite
solenoid, a Helmholtz pair whose on-axis flatness is asserted at
Bz(±10 mm)/Bz(0) − 1 ≈ −1.15e-4, and an off-axis loop against the
elliptic-integral field.

## 12. A resonant cavity, and the mode you can compute by hand

**Needs:** **Palace**.

⛳ **Why a cavity is the fairest test a full-wave solver ever faces.** A closed
rectangular box has an *exact* analytic answer — no approximation, no fitted
constant, no measurement uncertainty:

> f(m,n,p) = (c/2)·√[ (m/a)² + (n/b)² + (p/d)² ]

There is nowhere for a solver to hide. If it cannot land on that, nothing it
tells you about a geometry you *cannot* solve by hand is worth much.

**Do**
1. **Templates ▸ Template: Resonant Cavity**, or open
   `examples/cavity_rect.FCStd`. It is a PEC box **40 × 20 × 60 mm**.
2. **Run Solver**. Around a minute and a half for ten modes.

**You should see** the fundamental land on TE101, and every mode agree with its
closed form:

| quantity | gate window | reference run |
|---|---|---|
| fundamental (TE101) | < 1 % | **4.50386 GHz** vs analytic 4.50382 GHz (**+0.001 %**) |
| all ten modes vs nearest analytic | < 1 % | worst **0.020 %** |

**Read the ordering, not just the first number.** With a = 40, b = 20, d = 60 mm
the lowest mode uses the two LONGEST dimensions and puts no variation across the
short one — that is TE101, and it should come out first. If your fundamental
arrives somewhere else, suspect the geometry or the units before the solver:
a cavity mis-scaled by 10× is still a perfectly self-consistent cavity, and it
will report beautifully converged nonsense.

⛳ **Try breaking it.** Double `a` and the fundamental must fall — not by half,
because the mode depends on the *sum of squares* of the reciprocals. Predict the
new value with the formula above before you re-run, then check. Getting that
prediction right is worth more than the solve.

⛳ **A cylindrical companion ships too** (`examples/cavity_cyl.FCStd`,
**Templates ▸ Template: Cylindrical Cavity**), whose modes fall out of Bessel
zeros rather than a sum of squares — the same exactness on a geometry with
curvature, which is where a mesher's quality actually shows.

**Prove it** — `tests/validation/cavity_palace.py` (SOLVER tier). Gate A solves
this exact box and asserts both rows above against the closed form; a second
gate runs the same geometry through the FreeCAD template path under
`freecadcmd`. ⛳ The 39 GHz and 57 GHz cavities in tutorial 6 are the same check
carried up to mmWave — same physics, same window, two decades higher.

## 15. An antenna far too small for its wavelength (VLF/LF)

**Needs:** nothing. This one is closed-form physics, and it runs instantly.

⛳ **Why this tutorial exists.** Below about 500 kHz nobody has a half-wave
antenna — a half wave at 30 kHz is 5 km. Everything you build is *electrically
small*, and electrically small antennas obey rules that feel wrong if your
intuition was formed at VHF: the radiation resistance collapses, the reactance
is enormous, and efficiency becomes an accounting problem rather than a design
flourish.

**Do**
1. **Tools ▸ Small-Antenna Designer (VLF/LF)**.
2. Enter a **100 m** vertical at **30 kHz** — a real, large VLF mast.

**You should see** numbers that look alarming and are correct:

| quantity | value | why |
|---|---|---|
| h / λ | **0.0100** | the mast is one hundredth of a wavelength |
| Radiation resistance | **0.03953 Ω** | R_r = 40π²(h/λ)² — tens of milliohms |
| Q | **4.04e3** | which is why VLF bandwidth is measured in tens of hertz |
| Loading inductance to resonate | **0.0485 H** | 48.5 mH, a physically large coil |

**The lesson is the ratio, not any one figure.** With R_r at 0.0395 Ω, a ground
system of even 1 Ω throws away **96 %** of your transmitter power as heat.
That is why VLF stations spend their money on radials and loading coils rather
than on the mast: efficiency is R_r/(R_r + R_loss), and you cannot raise R_r
much, so the entire engineering effort goes into driving R_loss down.

⛳ **Check it against the textbook** — the designer uses the standard forms and
the gate pins them: a short dipole at **R_r = 20π²(L/λ)² = 1.9739 Ω**, a short
monopole at exactly **twice** that for the same L/λ, and the Chu limit
**Q_min = 1/(ka)³ + 1/(ka) = 10.0000 at ka = 0.5**. A small loop follows
**R_r = 31171(A/λ²)²** and scales as **N²** — ten turns is a hundred times the
radiation resistance.

⛳ **Then put the coil on a solved mast.** Tutorial 38 does it on the shipped
λ/10 mast at 100 kHz: **Analysis ▸ Lumped Load** places the loading coil, the
run notes say where it landed, and the results' **Loads** tab splits the
transmitter's power between the coil and the radiation — this tutorial's
efficiency, read off a solve.

**Prove it** — `tests/validation/small_antenna.py` (FAST tier, no solver). It
asserts every closed form above against Balanis, plus the band picker that
routes a VLF problem to the analytic path rather than to a field solver.
⛳ **Why it refuses to route VLF to FDTD:** meshing a 10 km wavelength in
λ/20 cells is not a slow calculation, it is an impossible one. The tool says so
instead of letting you start it.

---

## 16. A point-to-point link, and the hill in the way

**Needs:** nothing.

**Do**
1. **Tools ▸ Point-to-Point Link Budget**.
2. Start with the textbook case: **1 km at 300 MHz**, then add a ridge between
   the ends.

**You should see** the standard results, each matching its closed form:

| quantity | value |
|---|---|
| Free-space path loss, 1 km @ 300 MHz | **81.99 dB** |
| Doubling the distance | **+6.02 dB** |
| Knife-edge diffraction at grazing (ν = 0) | **6.03 dB** |
| Knife-edge at ν = 1 / ν = 2.4 | **13.93 dB** / **20.54 dB** |
| Plane-earth, 1 km, 10 m / 10 m antennas | **80.00 dB** |
| Doubling distance, plane-earth region | **+12.04 dB** (the d⁴ law) |
| Field strength, 1 kW EIRP at 1 km | **104.77 dBµV/m** |

**The two numbers worth internalising** are +6.02 and +12.04. In free space,
doubling the range costs 6 dB; once you are far enough out that the ground
reflection dominates, doubling it costs **12** dB, because the field falls as
1/d² rather than 1/d. Everything surprising about real coverage — why the last
few kilometres are so expensive, why raising an antenna helps more than raising
power — falls out of that transition.

⛳ **The 6 dB at ν = 0 is the one people misremember.** An obstruction that
*just* grazes the line of sight does not cost you nothing; it costs about
**6 dB**, because the knife edge blocks half the first Fresnel zone. If your
link budget assumed line-of-sight meant free-space, that 6 dB is already
missing from it.

**Prove it** — `tests/validation/propagation.py` (FAST tier, no solver): Friis,
the ITU-R P.526 knife-edge curve, the two-ray plane-earth d⁴ law, the ITU
field-strength relation and single-edge Deygout terrain diffraction, each
against its closed form.

---

## 20. Two radios on one mast: co-site interference

**Needs:** nothing for the arithmetic. (Pair it with tutorial 19's isolation
matrix, which needs NEC2, when you want the isolation figure to come from your
own geometry rather than from a number you typed.)

⛳ **What this answers.** Two transmitters near each other do not simply
coexist. They mix in each other's front ends and produce products at
frequencies neither of them is using — and the third-order ones land
*inside* your receive band, where no filter can help you.

**Do**
1. **Tools ▸ Co-site Interference Calculator**.
2. Enter two transmitters at **150 MHz** and **151 MHz**, an IP3 of **+30 dBm**
   and a per-tone level of **−10 dBm**.

**You should see** the products and what they cost you:

| product | frequency | why it matters |
|---|---|---|
| 2f₁ − f₂ | **149 MHz** | third order, and only 1 MHz away — in band |
| 2f₂ − f₁ | **152 MHz** | the other third-order product |
| f₁ + f₂ | **301 MHz** | second order, usually filterable |
| \|f₁ − f₂\| | **1 MHz** | second order, far out of band |

| level | value |
|---|---|
| IMD3 at −10 dBm/tone, IP3 +30 dBm | **−90.00 dBm** |
| with unequal tones (0 and −20 dBm) | **−80.00 dBm** |
| Received power, +43 dBm through 60 dB isolation | **−17 dBm** |
| Broadband transmitter noise into a 25 kHz receiver | **−96.02 dBm** |

**Read the slope, because it is the whole design rule.** IMD3 = 2·P₁ + P₂ −
2·IP3. Third-order products fall **3 dB for every 1 dB** you back the tones off
— so 10 dB more isolation buys you 30 dB less interference. That is why
co-site engineering is mostly about antenna separation and filtering rather
than about better receivers.

⛳ **Do not stop at the IMD products.** The **−96.02 dBm** broadband noise figure
above is often the real limit: a transmitter's wideband noise floor lands in
your receive band continuously, not just when two carriers happen to mix. It is
the quiet one that ruins a site.

**Prove it** — `tests/validation/cosite.py` (FAST tier). It asserts every
product frequency, the IMD3 level for equal and unequal tones, the
isolation arithmetic, D/U, and the broadband-noise integration into a stated
receiver bandwidth.

---

## 17. Coverage over real terrain, against ITU's own reference data

**Needs:** nothing. Terrain tiles are optional — the ITU profiles ship with the
gate.

⛳ **This is the strongest kind of validation a propagation tool can have, and
it is worth understanding why.** ITU-R publishes not just the *methods*
P.1546 and P.1812 but **official reference datasets**: named profiles with the
answer their own implementation produces. A tool either reproduces them or it
does not. There is no window to argue about and no reference run to calibrate
against — it is a spelling test with a published answer key.

**Do**
1. **Tools ▸ Area Coverage Map**.
2. Pick a transmitter site, a power and a frequency, and choose **P.1546**
   (broadcast-style, statistical) or **P.1812** (point-to-area with terrain).

**You should see** contours that agree with ITU's implementation exactly:

| method | official coverage | agreement |
|---|---|---|
| **P.1546** | **52 datasets**, all **24** official profiles | worst **0.000000 dB** |
| **P.1812** | **63 datasets**, all **19** official profiles | worst **0.000000 dB** |

Those are not typos and not rounded-to-zero claims made loosely: the gate
asserts every dataset to **≤ 0.01 dB** and the measured worst case is
**exactly zero to six decimals**, including the delta-Bullington intermediate
values that P.1812 logs step by step.

**What the map is actually telling you.** Both methods are *statistical* — they
predict a field strength exceeded at some percentage of locations and time, not
the field at your friend's house. A P.1546 contour labelled 50 % / 50 % means
half the locations, half the time. Reading it as a fence around guaranteed
service is the single most common way coverage maps mislead people.

⛳ **It refuses to extrapolate, and that is a feature.** Ask either method for a
frequency outside its published validity and it declines rather than returning a
confident number. A propagation model used outside its range does not degrade
gracefully; it just becomes wrong quietly.

**Prove it** — `tests/validation/p1546.py` and `tests/validation/p1812.py`
(FAST tier), which replay every official dataset; plus
`tests/validation/coverage.py` for the geodesy underneath (a degree of longitude
at the equator as **111.195 km**, London–Paris as **343.557 km**, and the `.hgt`
terrain tile read north-up rather than upside down).

---

## 22. Every frequency's pattern, from one solver run

**Needs:** **NEC2**.

⛳ **The thing worth knowing before you start.** A swept NEC2 run already
computes the far field at every frequency it visits — the patterns are sitting
in the output file whether you ask for them or not. Most workflows throw them
away and re-run the solver once per frequency. EMStudio keeps them, so **N
patterns cost ONE run**, and you scrub through them with a slider.

**Do**
1. Open a swept analysis — the dipole from tutorial 2 will do.
2. **Analysis ▸ Pattern Frequencies…**, set a band and a step. The dialog
   recommends a step that lands on the sweep's own sample points, so you are
   not asking the solver to interpolate.
3. **Run Solver**, then drag the slider on either pattern tab — or click and
   drag on the S-Parameters plot: the red cursor snaps to the nearest solved
   frequency and the pattern follows (since v1.14.0; with the plot toolbar's
   Pan or Zoom on, a drag pans or zooms instead).

**You should see** one pattern per requested frequency, each carrying its *own*
gains — and the 3-D balloon following the slider (or the plot cursor) live,
including after the results dialog is closed.

| quantity | gate window | reference run |
|---|---|---|
| patterns returned | one per solved frequency | **11 of 11** |
| current distributions | one per solved pattern frequency | **11** |
| each pattern's frequency | its own, never the band start | asserted per entry |

**The failure this defends against is invisible, which is why it is gated so
hard.** A parser that merges frequency blocks returns *one* pattern wearing
whichever label it was handed — and it looks completely normal. The gate proves
the blocks stay separate, that the results come back sorted by frequency, and
that each block keeps its own gains through that sort. Two of those checks were
added on 2026-08-20 after the sort check was found to be untestable against an
already-ascending fixture.

⛳ **Watch the pattern change shape as you scrub.** On a dipole it stays
recognisable; on anything electrically long it will not, and seeing that happen
is worth more than reading about it.

**Prove it** — `tests/validation/pattern_sweep.py`. Its live tier runs a real
NEC2 sweep and asserts the per-frequency patterns and currents; the FAST tier
pins the band arithmetic and the parser, including a **descending** fixture that
proves the sort is real rather than an accident of file order.

---

## 23. Getting the solvers installed

**Needs:** nothing to read it.

⛳ **This one used to have no number, and saying so out loud is what produced
one.** The series' rule is that a capability with no gated figure is a FINDING,
not a licence for vaguer prose — and looking for the finding turned up four
real defects in the column you are about to read.

**Do**
1. **Setup ▸ Detect / Install Solvers**.
2. Read the table. Each backend is **probed**, not guessed from a version
   string: EMStudio runs the binary and checks it actually works.
3. Installed one somewhere EMStudio does not search (say
   `/usr/local/openEMS-custom`)? Press that row's **Browse…** and pick the
   program itself (`…/bin/openEMS`, not the folder). It is run the way Detect
   runs it and saved only if it is that solver. Try picking openEMS's own
   `sar_calc` instead and watch it refused before it is even run: its file name
   is not one Detect looks for — and its banner says "openEMS" too, which is why
   the name is checked at all. **Clear** forgets the saved path and searches
   again.
4. Look at the row under openEMS, **openEMS Python**: the python whose modules
   (CSXCAD, openEMS) a run imports, with its own Browse… and Clear. It is
   checked by running the deck's own first lines under the environment a run
   gets. The order is the same as every row's: **your saved python wins**, then
   the `EMSTUDIO_OPENEMS_PYTHON` variable, then a venv beside openEMS.

**You should see** a probed table. **The number to check is the version** —
each one is parsed out of that backend's own `--version` output:

| backend | version shown |
|---|---|
| Elmer | **26.2** |
| Gmsh | **4.12.1** |
| NEC2 (nec2c) | **1.3.1** |
| openEMS | **0.37.0-rc1** |
| FastHenry | **3.0.1** |
| OpenFOAM | **2512** |
| Palace | *(blank — it prints no version, and none is invented)* |

⚠⚠ **Elmer's is the one worth understanding.** `ElmerSolver --version` prints
`ELMER SOLVER (v 26.2) STARTED AT: 2026/08/20 19:15:27` — a **run timestamp**.
Until 2026-08-20 this column showed that string whole, so **the version changed
every time you pressed Re-detect**. A version that is different each time you
look at it is worse than no version: it makes the whole table look untrustworthy.
openEMS prefixed a table pipe, FastHenry ran on into its own help text, and
Palace showed nothing at all.

⛳ **Palace's blank is deliberate.** It genuinely prints no version, so the
column is empty rather than filled with a plausible guess — a wrong version
would be reported back to us as fact.

**And here is what each column means:**

| column | what it tells you |
|---|---|
| where | the resolved path and *how* it was found — **found via** your saved path, an `EMSTUDIO_<KEY>` variable, PATH or a standard folder (for openEMS's Python also *venv beside openEMS*) — so you know *which* copy was found and why |
| your path | **Browse…** / **Clear**: choose the program yourself (checked before it is saved) or forget your choice; OpenFOAM on Windows shows "set by its installer" instead |
| which fork | ESI vs Foundation for OpenFOAM — they are not interchangeable |
| tools present | the helpers a backend needs, not just the solver itself |
| do function objects work | a ~1 s runtime probe |

⛳ **The probe exists because a version number lies.** Ubuntu's own OpenFOAM
v1912 package *installs perfectly* and then aborts with a `sha1` IOstream error
the moment a function object runs. No version floor would catch that — only
running it does. The dialog reports the failure and says what to install
instead.

⛳ **Since v1.15.0 `/opt/openEMS` is searched** (Linux and macOS), after the
per-user `~/opt/openEMS`: an openEMS built there with upstream's
`update_openEMS.sh /opt/openEMS --python` is found without a pick, and its
venv's python with it. A saved path that has gone away is not used, and its row
says so ("Your saved path … is not being used: it no longer exists").

⛳ **On Windows, Elmer, gmsh, NEC2, OpenFOAM, openEMS (since v1.8.0) and
FastHenry (since v1.13.0, EMStudio's own CLI build) have guided install
buttons.** The single step that needs Administrator is
explained rather than automated — EMStudio will not silently ask your machine
for privileges. The openEMS button also builds the Python environment its
pipeline needs from the zip's own wheels, and needs a system Python 3.13/3.14
— it says so before downloading anything, not after.

⚠ **What is still NOT gated**, said plainly: nothing asserts "the install
worked", because that depends on your machine. What IS gated is the readout —
the version table above, the fork detection and the probe logic.

**Prove it** — `tests/validation/solver_versions.py` (FAST tier). It holds the
**verbatim** `--version` output of all seven backends, captured from the real
binaries, and asserts each normalises to the version in the table — plus that a
timestamp is never read as a version, that an absent version stays absent, and
that a version never runs on into help text. **5/5 mutations caught.**
⛳ **And it re-measures.** A fixture nobody re-runs is just a claim with a date
on it, so the gate also probes every backend **actually installed on your box**
and fails if one no longer reports the version this table quotes. That is not
hypothetical: the Elmer PPA ships dated devel snapshots and drops the previous
one from its pool, so an ordinary `apt upgrade` can move the solver underneath
you without touching a line of EMStudio. A backend you have not installed is
skipped **and said out loud** — the run prints how many of the seven it
actually reached, so "covered 0 of 7" can never read like a clean sweep.
⛳ One of its checks had to be *earned*: the rule "prefer a version marked with
`v`/`version` over a bare dotted number" turned out to give the same answer on
all six real strings, so it was decoration rather than a tested property. It is
now pinned by a tool printing a **dotted** date (`built 2026.08.20, version
1.2.3`), which is the case that separates the two.
⛳ **Since v1.15.0 the same gate pins the path field** (49 more checks, 71 in
all on Linux; seven are Linux/macOS only and three Windows only):
`/opt/openEMS/bin` is searched and brings its venv's python with it; a saved
path outranks the variable, PATH and the search, and one that has gone away
falls through AND is said on the row; the openEMS python's order (saved, then
the variable, then the venv); a pick is saved only when the solver's own probe
runs and answers like that solver — a sibling tool whose banner names openEMS,
a program inside FreeCAD's AppImage, one that cannot load, crashes or never
answers, a bare number from anything but gmsh, and one that names the solver
only by echoing its own path are all refused; and detection writes nothing,
even with a solver planted where it must be found. Mutation-tested: every new
check is failed by at least one mutant, all caught by named checks.
`openfoam_setup.py` gates the bashrc field the same way (12 more checks, 78 in
all), and `gui_smoke` presses Browse… and Clear in the real dialog.
Also: `openfoam_setup.py` and `cht_setup.py` pin the fork detection and probe
logic, and `gui_smoke` asserts the guided-install buttons appear on Windows.

---

## 13. Litz wire: why stranding it changes anything

**Needs:** nothing for the construction and thermal work. **FastHenry** if you
want the current-sharing solve at the end.

⛳ **The question this answers.** Litz wire is expensive and fiddly, and at DC
it is electrically identical to a solid conductor of the same copper area. So
why use it? Because at frequency the current stops using the middle of a
conductor — and *which* strands carry the current is something you can compute
rather than assume.

**Do**
1. **Tools ▸ Cable Designer**, Litz page. Build a construction: EMStudio
   supports the standard **Types 1–9**.
2. Compare a **6-strand ring** against a **7-strand** bundle — the same wire,
   except the 7-strand has one strand in the *centre*.

**You should see** the centre strand behave completely differently:

| construction | current imbalance (max/min) | reading |
|---|---|---|
| 6-strand ring, 10 kHz | **1.0000** | perfect sharing — every strand equivalent |
| 6-strand ring, 100 kHz & 1 MHz | **1.0003** | still essentially perfect |
| **7-strand with a centre strand, HF** | **9.6272** | one strand carrying ~10× another |

And when the strands are grouped rather than individual:

| group | normalised current |
|---|---|
| centre group | **0.119** — barely conducting |
| ring group | **1.149** — carrying the difference |

**That 9.63 is the whole argument for litz.** A centre strand is surrounded by
the magnetic field of every strand around it, so proximity effect pushes current
out of it. It still costs you copper, weight and money, and it carries almost
nothing. Real litz constructions **transpose** the strands so each one spends
equal time in the middle — which is exactly why the ring stays at 1.0000 and the
naive bundle does not.

⛳ **The symmetric case is the control, and it matters as much as the
interesting one.** A 6-ring must come back at 1.0000 because every strand is
geometrically equivalent; if it did not, the solver would be wrong and the
9.6272 would mean nothing.

**Then check the thermal side**, on the same page — because current sharing
decides where the heat goes:

| quantity | value | reference |
|---|---|---|
| AWG-10 PVC, 105 °C class, free air | **66.6 A** | inside the Multicable 58 A ±25 % band |
| Joule loss at that operating point | **6.3175 W/m** | I²R(T), the same R the electrical model uses |

⚠ **Ampacity is a temperature answer, not a current answer.** It is the current
at which the conductor reaches its insulation's class limit — so the same wire
is rated differently in PVC (70/80/105 °C), XLPE (90 °C) and PTFE (200 °C).
The tool uses the IEC 60287-2-1 Table 1 thermal resistivities and the
IEC 60287-1-1 conductor constants rather than a lookup table, so a construction
nobody has tabulated still gets an answer.

**Prove it** — `tests/validation/wire_current_sharing.py` for the sharing
figures (FastHenry), `tests/validation/thermal.py` for the ampacity and every
IEC constant it rests on, and `tests/validation/cable.py` for the coax geometry
underneath (FAST tier).

---

## 14. Cable bundles: skin, proximity, and what FastHenry adds

**Needs:** **FastHenry** for the solved numbers; the closed forms need nothing.

⛳ **Two effects, and only one of them has a formula.** *Skin* effect — current
crowding to a conductor's own surface — has an exact Bessel solution for an
isolated round wire. *Proximity* effect — one conductor pushing current around
inside its neighbour — does not, for a real bundle. That is the boundary this
tutorial is about, and it is why a field solver earns its place here.

**Do**
1. **Tools ▸ Cable Designer**, Bundle page. Lay out two or more conductors.
2. Read the analytic skin/proximity factors, then run the **FastHenry** solve
   and compare.

**You should see** the analytics exact where they should be, and FastHenry
tracking them with a mesh-driven error that *grows with frequency*:

| check | value |
|---|---|
| skin low-frequency expansion | exact **1.00130** vs series **1.00130** |
| skin asymptote at a/δ = 4 | exact **2.2738** vs asymptotic **2.2734** |
| skin asymptote at a/δ = 10.5 | exact **5.5089** vs **5.5089** |
| proximity seam continuity | **2.439e-04** vs **2.442e-04** |

| FastHenry vs the exact Bessel R_ac/R_dc | FH | exact | error |
|---|---|---|---|
| 1 kHz | 1.001 | 1.001 | **0.0 %** |
| 10 kHz | 1.109 | 1.101 | **0.8 %** |
| 100 kHz | 2.818 | 2.662 | **5.9 %** |
| 1 MHz | 8.369 | 7.822 | **7.0 %** |

⚠ **Read that error column as a mesh statement, not a solver indictment.**
FastHenry discretises each conductor into filaments; as frequency rises the
skin depth shrinks until the outermost filament is thicker than the layer the
current actually flows in, and the solver reports slightly too much conductor.
The fix is more filaments (`nhinc`), which costs time — so the honest workflow
is: **trust the closed form where one exists, and use FastHenry for the
geometries where none does.**

⛳ **The proximity series is checked for seam continuity on purpose.** It is a
piecewise fit, and a discontinuity at the join would be invisible in any single
evaluation while producing a step in a swept plot. It matches to four digits
across the seam, and the gate asserts monotonicity across six decades besides.

**Prove it** — `tests/validation/wire_fasthenry.py` (SOLVER tier for the
FastHenry rows, analytic rows FAST), and `tests/validation/cable.py` for the
geometry underneath.

---

## 18. Two transmitters, one service area: where does each one win?

**Needs:** nothing.

⛳ **What "coverage" leaves out.** Tutorial 17 draws where a transmitter is
strong enough. It does not ask whether *another* transmitter is also strong
there — and a receiver in that overlap may hear neither cleanly. Service is a
**ratio**, not a level.

**Do**
1. **Tools ▸ Multi-Station Service / Interference**.
2. Place a wanted station and one or more interferers, set a service threshold
   and a protection ratio.

**You should see** each cell classified rather than merely shaded:

| case | result |
|---|---|
| desired 50, threshold 41, undesired 38 dBµV/m | **interference-limited** (D/U 12 dB) |
| desired 50, undesired 34 → D/U 16 dB vs a 15.27 dB ratio | **served** |
| below the service threshold | **no service** — no interferer needed |
| in coverage, no interferer | **served**, D/U = +∞ |
| a real two-station map | wanted **+28.3 dB**, toward the interferer **−27.9 dB** |

**How interferers combine**, which is the part people get wrong:

| combination | result |
|---|---|
| two equal 60 dBµV/m signals | **63.0103 dBµV/m** — a **power** sum, +3.01 dB |
| N equal signals | **+10·log₁₀(N)** (three → +4.771 dB) |
| 34 and 33 dBµV/m | **36.539 dBµV/m** — matches **ITU-R BT.2265** |

⚠ **Interferers add in power, not in voltage, and never as "the worst one".**
The tool reports both the power sum and the worst-case single interferer, and
the power sum is always the larger — planning against the strongest interferer
alone quietly under-counts a site with several moderate ones.

⛳ **The protection ratios are source-tagged, not invented**: FM co-channel
**20 dB**, AM/MF co-channel **26 dB** (a 20:1 voltage ratio). The gate asserts
the tag as well as the number, so a figure cannot lose its provenance.

⛳ **Do not go looking for a `multistation` gate file — there isn't one.** Gate
files here are named after the physics, not the capability, and this one's
checks live inside the coverage gate. *"No gate exists"* has to be established
by reading gate bodies, because under the rules of this series it changes what a
tutorial is allowed to claim.

**Prove it** — `tests/validation/coverage.py` (FAST tier), which covers the D/U
combination arithmetic, the classification rules, the protection-ratio table and
a real two-station service map.

---

## 19. How much does one antenna hear of another?

**Needs:** **NEC2**.

**Do**
1. **Templates ▸ Template: Co-site Antenna Pair**, or place two antennas in one
   analysis.
2. **System ▸ Antenna Isolation Matrix**. It runs one NEC2 solve per element
   and assembles the mutual-impedance matrix.

**You should see**, for the shipped pair:

| quantity | value |
|---|---|
| Z₁₁ | **72.210 − 0.496j Ω** |
| Z₂₁ | **−15.014 − 27.996j Ω** |
| \|S₂₁\| | **−13.780 dB** → **13.78 dB of isolation** |
| reciprocity error | **1.07e-14** |

**That reciprocity figure is the one to look at first.** Z₂₁ must equal Z₁₂ for
any passive structure — it is physics, not a modelling choice — so the residual
is a direct read on whether the solve is trustworthy. At **1e-14** it is at
floating-point noise. If it were 1e-3 you would stop and find out why before
believing anything else in the matrix.

⚠ **13.78 dB is not much isolation**, and that is the lesson rather than a
disappointment. Feed tutorial 20 with it: a +43 dBm transmitter through 13.78 dB
lands **+29 dBm** in the neighbouring receiver, which is well past where any
front end stays linear. Isolation is the number co-site design lives on, and
close-spaced antennas do not give you much of it for free.

⚠ **What the matrix will not take.** Its drive decks are its own, written one
antenna at a time, and they carry no transmission line and no lumped load — so
an analysis holding either is **refused by name before any solve**, rather
than answered as if the line or the load were not there (until v1.15.0 a line
was silently left out). An antenna fed through a line (an LPDA, a phased pair)
therefore cannot be one of its antennas yet. A wire end drawn onto another
wire gets the same junction note as Run Solver (tutorial 39), in the
summary.

**Prove it** — `tests/validation/isolation_nec2.py` (SOLVER tier). ⚠ It needs
FreeCAD, so run it through the gate runner — `freecadcmd tests/run_gate.py
tests/validation/isolation_nec2.py`. Run directly under plain `python3` it dies
on a missing `FreeCAD` module, which looks like a defect and is not one. The
same gate refuses an analysis holding a transmission line; the refusal of a
lumped load is pinned in `tests/validation/lumped_load_nec2.py`.

---

## 21. Turning a shape you drew into a wire antenna

**Needs:** **NEC2**.

⛳ **What this bridges.** NEC2 models *thin wires*: segments with a radius. A
FreeCAD sketch is a curve or a solid with no such notion. **Analysis ▸ Antenna
from Selection** does that translation, and it is stricter than you might
expect — deliberately.

**Do**
1. Draw a curve or a solid rod. Select it.
2. **Analysis ▸ Antenna from Selection**.

**You should see** it either build a wire model or **refuse with a reason**:

| selection | result |
|---|---|
| a solid | classified **solid** — its radius is *measured*, never asked for |
| a curve with a radius | classified **wire**, segmented for NEC2 |
| a curve with **no** radius | **refused** — it has no cross-section, so there is no d/a to check |
| an empty selection | **refused** |

⚠ **The refusals are the feature.** NEC2's thin-wire kernel is only valid while
the segment length / radius ratio stays sane; feed it a curve with no radius and
it would happily return numbers that mean nothing. The tool declines instead,
and reports the **d/a ratio** it achieved so you can judge the model yourself.

⛳ **The bug this path once had is worth knowing, because the symptom was
silence.** `Part.makePolygon` delivers a curve as N *straight* edges, so every
chord took a 3-segment floor meant for a lone radiator — segmenting a curve far
past NEC-2's thin-wire limit (**240 segments at d/a 2.63**, where **80 at
d/a 7.90** is correct). The guard written to protect d/a could never fire on the
path that needed it. Nothing looked wrong; the numbers were simply outside the
kernel's validity.

⛳ **Where the feed goes.** In free space, on the wire's middle edge — a centre
feed. A solid standing on the ground (a whip drawn from z = 0), or a wire of
several edges you drew standing on it, is fed at its **foot** once its solver
has a ground plane — the edge standing on the ground, at its base — exactly as
the same whip drawn as one curve is; fed on its middle edge instead it would
be a gap in mid-air (43.0 + j189.9 Ω at 100 MHz on a 6-turn helical whip,
against 32.7 + j128.8 Ω at its foot).

**Prove it** — `tests/validation/antenna_from_selection.py` (SOLVER tier, runs
under `freecadcmd`). It asserts the classification of solids and curves, every
refusal above, that a solid's radius is measured from geometry rather than
requested from the user, and where the port goes: the middle edge in free
space, the foot over a ground plane — for a solid and for a wire you drew.

---

## 38. Base-loading a VLF mast: the coil that makes it resonate, and where the power goes

**Needs:** **NEC2** — `nec2c` on Linux and macOS; on Windows the one-click
install in Solver Setup (nec2++, see *On Windows* below). EMStudio v1.15.0 or
newer: **Analysis ▸ Lumped Load** is not in v1.14.0.

⛳ **Where this picks up.** Tutorial 15 worked a 100 m mast at 30 kHz on paper:
0.04 Ω of radiation resistance, a 48.5 mH coil to resonate it, and efficiency
turned into an accounting problem. Here you put the coil on a SOLVED antenna,
a λ/10 mast at 100 kHz — short enough to behave like a VLF antenna, long
enough that the closed forms start to drift — and check every step against the
solver: where the coil sits, what you type, what resonance does and does not
buy, and where the power goes.

**Do**
1. Open `examples/monopole_vlf_100kHz.FCStd`: a **299.79 m** PEC mast (λ/10 at
   100 kHz), **0.1 m** radius, fed at its base over a perfect (PEC image)
   ground, swept **90–110 kHz** in 5 points.
2. **Run Solver.** The Pattern Frequencies pop-up comes up first with one
   pattern at every sweep point; press its **Run Solver**. It takes seconds.
3. Open **Impedance** and click near 0.1 MHz. The cursor snaps to the 100 kHz
   point and prints R and X.
4. Work out the coil that cancels X: L = −X / (2πf) = 570.06 / (2π × 100 kHz)
   = **0.9073 mH**.
5. Click the mast in the 3-D view so its edge highlights, then **Analysis ▸
   Lumped Load**. It creates **EMLoad** in *Monopole Analysis*. That edge
   carries the feed, so the load goes on the feed segment, in series with the
   source: base loading.
6. In the property editor leave **LoadType** at *Series R-L-C*, type
   **`0.9073 mH`** into **Inductance** (it is shown back as 907.30 µH, the same
   value) and leave **Resistance** and **Capacitance** at 0.
7. **Run Solver** again. Read the Impedance tab at 0.1 MHz, the summary line
   under the plots, and the notes beneath it.
8. Give the coil a loss: type **`2.85 Ohm`** into **Resistance** and run again.
   That is ωL/Q for Q = 200 (570.1 / 200): an illustrative coil, chosen to make
   the loss easy to see, not a measured one. Then open the **Loads** tab.

**You should see**

| step | quantity | gate window | reference run |
|---|---|---|---|
| 3, bare | Zin at 100 kHz | R **3.75–4.30 Ω**, X below **−400 Ω** | **4.021 − j570.06 Ω** |
| 7, coil | Zin at 100 kHz | the bare Zin plus jωL, within 2e-4 of the two impedances' sizes + 0.01 Ω, at every swept frequency | **4.021 + j0.017 Ω** |
| 7 | the placement note | the FEED segment, in series with the source | deck wire 1, segment 1; `0 + j570.1 ohm at 0.1 MHz` |
| 8, lossy coil | Rin at 100 kHz | the bare R + 2.85 Ω (the same identity) | **6.871 Ω** |
| 8 | Loads tab: the coil's share of the delivered power | 2.85 / (bare R + 2.85), within 1e-3 | **41.5 %** |
| 8 | Loads tab: per 1 W delivered | the current is the source current | **0.381 A rms**, **308 V pk** across the coil |

The step 7 note reads in full: `Load 'EMLoad' (Series R-L-C) on 'Monopole Wire'
Edge1: at (0, 0, 1033.77) mm, on the FEED segment, in series with the source —
deck wire 1, segment 1, 2068 mm long; 0 + j570.1 ohm at 0.1 MHz`. Read it before
you believe the plots: it says where the coil went (the middle of the bottom
2.07 m segment, the one standing on the ground plane) and what impedance NEC-2
was actually handed.

⛳ **Why the loaded R is exactly the bare R plus the coil's R.** NEC-2's source
is a voltage across one segment, and Zin is that voltage over the segment's
current. A load on the same segment is a second series drop, Z_L·I, on the same
current, so

```
Zin(loaded) = Zin(bare) + Z_L        at every frequency, not only at resonance
```

That is why R stays at 4.021 Ω under a lossless coil, why X moves by exactly ωL
at every swept point, and why the 2.85 Ω adds straight on. ⚠ It holds on the
feed segment only. A coil part-way up the mast is not in series with the
source, the current shape changes, and Zin stops being a sum (the manual's
centre-loaded whip, §6k², needs about twice the base coil's inductance for the
same resonance).

⚠⚠ **Resonant is not matched.** 4.02 Ω on a 50 Ω port is Γ = (4.02 − 50) /
(4.02 + 50) = −0.851: −1.40 dB, VSWR 12.4, and the summary line says *never
matched in this band*. It is right. The coil cancels X and does nothing to R;
on the Smith tab (tutorial 37) the locus crosses the real axis — resonance — far
to the left of the centre. Getting 4 Ω up to 50 Ω is a separate network with
losses of its own. And step 8's loss **"improves" the match**: 6.87 Ω gives
−2.40 dB and VSWR 7.28, under the dialog's threshold of 10, so *never matched*
goes away. Nothing got better: 41.5 % of the transmitter's power now heats the
coil. A VSWR plot rewards loss, which is why a small antenna's efficiency is
worked out from its resistances and never read off S11.

⛳ **The Loads tab is the accounting tutorial 15 asked for.** The mast is PEC
and the ground a perfect image, so the bare 4.021 Ω is all radiation
resistance (closed form 40π²(h/λ)² = 3.948 Ω; NEC-2's figure carries the real
current shape). The tab's budget line splits the delivered watt into the coil's
41.5 % and **radiated 58.5 %** — R_r / (R_r + R_coil) = 4.021 / 6.871 — and the
plot shows the coil's share across the sweep: it peaks at 90 kHz (47.0 % in the
run note), where R_r is smallest. Type the transmitter's power into
**Delivered power** and the table scales: at 1 kW the coil carries **12.1 A
rms** with **9.7 kV peak** across it (the current with √1000, the power with
1000). Those two are the numbers you buy the coil by — its current rating and
its voltage breakdown — and the *Element stress* column splits the voltage
between the coil's L and its R. The same figures are in `loads.csv` in the run
folder, and the note under the summary gives them at one frequency:
`Loads at 0.1 MHz (band centre: S11 flat), per 1 W delivered to the feed:
'EMLoad' 41.5 % (0.381 A rms, 308 V pk).`

⛳ **Tutorial 15's designer, on this mast.** **Tools ▸ Small-Antenna Designer
(VLF/LF)** sizes the coil from the mast's static capacitance,
C = 2πε₀h / (ln(2h/a) − 1): 2.17 nF for this 299.79 m mast of 0.1 m radius, so
−735 Ω at 100 kHz and a **1.17 mH** coil — about 1.3 times what NEC-2 needs.
The static model is right while h ≪ λ; at λ/10 the mast's own series
inductance already cancels part of that reactance (NEC-2's −570 Ω), so the
estimate overshoots and its coil would leave this antenna inductive at
100 kHz. Use the designer to size the coil former; take the value from the
solve.

⚠⚠ **Type the unit, then let the notes check that you did.** Two slips the
notes are built to catch, and what each looks like:

* **The Ω symbol, from a script.** The property editor refuses `Ω`, but in the
  Python console `load.Resistance = '2.85 Ω'` is accepted — as 2.85 µΩ:
  FreeCAD does not read the symbol, and takes the 2.85 in its internal unit, a
  millionth of an ohm. Rin stays at the
  bare 4.021 Ω, and the run notes say so by name: `Load 'EMLoad': its
  Resistance is only 2.85e-06 ohm, which adds next to nothing in series — check
  its units.` (The property editor shows that Resistance as 0.00 Ohm.)
* **A prefix slip.** `0.9073 uH` where you meant mH is a coil a thousand times
  too small. X at 100 kHz moves from −570.06 to −569.49 Ω instead of to zero,
  and the placement note says `0 + j0.5701 ohm` where it should say
  `0 + j570.1 ohm`. There is no unit note this time: 0.57 Ω is a plausible
  small coil, above the 0.1 Ω under which a series inductance is called a
  probable slip. Read the impedance in the placement note; it is there for
  exactly this.

⚠ **0 means "element absent", NEC-2's convention.** In a series load a C of 0
is *no capacitor*, a short, not a 0 F capacitor (which would be an open
circuit). So a pure coil is L with R and C left at 0, which is what step 6
does. In a parallel load a 0 removes that branch instead. A load with every
value at 0 is refused rather than run, and so is a negative R, L or C.

⛳ **Then put the real ground back.** Set Resistance back to 0, change
*SolverNEC2*'s **GroundType** to *Finite (Sommerfeld)* (its defaults, εr 13 and
σ 5 mS/m, are average ground) and run again. Rin at 100 kHz jumps to
**79.62 Ω**, and the efficiency R_r / Rin, with R_r the perfect-ground 4.021 Ω,
falls to **5.05 %**. The Loads tab now names the rest *radiated + absorbed by
the ground*: NEC-2 cannot tell those two apart, so neither can the tab, and the
efficiency is still yours to work out from the resistances. Next to that
ground loss the coil's 2.85 Ω, which cost 41.5 % of the power over a perfect
ground, is the smaller problem. That is tutorial 15's point, measured: at VLF
the money goes into the ground system, not the mast.

**What does not work yet, and what to watch**

* **The segments around a load.** NEC-2's answer depends on them: the read-out
  is only as good as segments either side of the load about as long as its
  own. On this mast every segment is 2.07 m, the coil's included. On a
  shorter, higher-frequency whip, raise `SegmentsPerWavelength` until
  `case.nec` gives the wires either side of the load segments about as long as
  its own, and check the numbers settle (User Manual §6k²).
* **Changing the sweep changes the model.** The mast's segment count follows
  the highest swept frequency, so keep 110 kHz as the top of the sweep or you
  are solving a slightly different mast from the one above.
* **openEMS takes loads differently.** There a load is a line drawn across a
  GAP in the conductor (or a box over its whole cross-section); a load on a
  NEC-2 wire edge in an openEMS analysis is refused rather than solved without
  it. User Manual §6k², *Loads on openEMS*; gate `lumped_load_openems.py`.
  Palace, the Antenna Isolation Matrix and the Pro Array Designer refuse an
  analysis holding a load, for the same reason.
* **A document with a load, opened in v1.14.0 or older, solves without it.**
  The older workbench does not know the object.
* **On Windows the NEC engine is nec2++ 2.3.4.** It handles loads by the same
  rules (the same card, the same zero-means-absent convention, loads on one
  segment adding) and solves the whole model as nec2c does at a frequency
  14.55 ppm higher, so every resonance, the coil's included, sits about
  15 ppm lower. The gate below passes on it (measured on the Windows VM).

**Prove it** — `tests/validation/lumped_load_nec2.py` (SOLVER tier; run it
through the gate runner: `freecadcmd tests/run_gate.py tests/validation/lumped_load_nec2.py`).
Its anchors 1 and 2 pin the series identity at the feed, a whip fed at its base
included, at every swept frequency and for all three load types, to the
tolerance in the table; anchor 9 pins the placement note's segment, position
and impedance against the gate's own arithmetic; section 9b opens a copy of
this very example, puts this coil on it with its loss written `'2.85 Ω'` from a
script, and requires the Resistance note quoted above, through Run as well;
section 12a holds the Loads tab's share at the feed to R_L / (Re Zin_bare +
R_L) within 1e-3 and its current to the source current NEC prints; 12e pins
the finite-ground budget's *radiated + absorbed by the ground*.
`tests/validation/monopole_nec2.py` solves this λ/10 mast from the template the
example is generated from, and holds the bare window above and the finite
ground's (R more than 5 Ω above the perfect-ground R, efficiency 0.5–40 %).
`tests/validation/load_power_parse.py` (FAST) pins the read-out's arithmetic on
real nec2c and nec2++ output. The match figures, the designer's coil and the
1 kW scaling are arithmetic on those gated numbers, not separate checks.

---

## 39. A wire drawn onto another wire: the join NEC-2 cannot see

**Needs:** **NEC2** (`nec2c`; Linux and macOS). On Windows EMStudio's nec2++
refuses this drawing before it runs — see *On Windows* below.

⛳ **Why this one matters.** Model a feed line in NEC-2 and you draw it the
obvious way: a wire from the feed point. NEC-2 joins two wires only where
segment ENDS meet, and a feed sits in the MIDDLE of its segment by
construction, so the feed point is the one place on a dipole where nothing can
ever be joined. NEC-2 does not say so. It solves the two wires as if they did
not touch and hands back an answer that looks complete. EMStudio reads the deck
it wrote and says so in the results. This tutorial is about recognising that
note, and about why the numbers around it will not tell you on their own.

**Do**
1. Open `examples/dipole_300MHz.FCStd` (tutorial 2's dipole) and **File ▸ Save
   As…** a copy, so the shipped file stays as it is.
2. Draw the coax. In the **Part** workbench, **Part ▸ Primitives ▸ Create
   primitives…**, type **Line**, start point **0, 0, 0** mm, end point
   **−250, 0, 0** mm, **Create**. The dipole stands along Z with its feed at the
   origin, so a coax leaving the feed at right angles runs along −X. 250 mm is a
   quarter-wave at 300 MHz: the length at which an unbalanced feed does the
   most, so the length that shows whether the join is there.
3. Select the new **Line** in the tree, press **F2** and rename it **Coax
   shield**. The note uses your names, not FreeCAD's.
4. Switch to **EMStudio**, click the line in the 3-D view so its edge
   highlights, then **Analysis ▸ EM Material**. That makes it a PEC wire in the
   dipole's analysis; leave the default 1 mm radius. Skip this step and the
   wire is not in the model at all: an edge in no material is left out of the
   NEC-2 deck, and no note is given.
5. **Run Solver**, and press **Run Solver** again in the Pattern Frequencies
   pop-up. It recommends 11 patterns, every 20 MHz from 200 to 400 MHz.
6. Read the note under the summary. Then open the **Currents** tab and drag its
   slider across the band.

**You should see** exactly one note, first under the summary:

> 'Coax shield' Edge1 is NOT connected to 'Dipole Wire' Edge1: its end at
> (0, 0, 0) mm lies part-way along a segment of 'Dipole Wire' Edge1, 8.79 mm
> from that segment's nearest end, and NEC-2 joins wires only where segment
> ENDS meet. NEC-2 solves the two as if they did not touch, so the results can
> look plausible for a structure you did not draw. That segment carries the
> FEED, and a feed sits in the middle of a segment, where nothing can join it:
> give the feed its own short edge and join 'Coax shield' Edge1 at one END of
> that edge. (Deck wire 2, end 1; inside wire 1, segment 14.)

and, around it, tutorial 2's results, unchanged:

| quantity | gate window | reference run |
|---|---|---|
| junction notes | exactly one, naming both edges, the point and the FEED fix | as quoted |
| resonance | 290–303 MHz (tutorial 2's) | 296.3 MHz, as without the wire |
| feed-point R | 64–79 Ω (tutorial 2's) | 71.9 Ω, as without the wire |
| current on Coax shield | none: NEC-2 leaves its end free | flat on zero along its 14 segments, at every frequency the slider reaches |

⛳ **Read the note's numbers: they say why.** EMStudio cut the 474.67 mm dipole
into 27 segments of 17.58 mm and put the feed on the middle one, segment 14,
which runs from z = −8.79 to +8.79 mm. The line's end at the origin sits inside
that segment, 8.79 mm from either end, and NEC-2 joins only ends that meet
within a thousandth of a segment. To NEC-2 the shield is a loose wire lying
against the feed. The only trace of that in NEC-2's own output is a 0 in the
I− column of the shield's first segment in its segmentation table; nothing
warns.

⚠ **Why the results look fine, and why that is the tell.** A braid bonded to
one side of a dipole's feed is the textbook unbalanced feed: current returns
down the outside of the shield, the feed-point impedance moves and the pattern
skews. That is what baluns and chokes are for. Here nothing moved. Do not take
the flat Currents trace as the diagnosis, though: this shield lies in the
dipole's plane of symmetry, where even a loose wire picks up nothing. Run a
loose coax parallel to an element, or down a mast, and it DOES pick up current
by coupling — the plots look plausible, and the conducted common-mode current,
the one a choke is there to stop, is simply missing. The note is the only
warning you get.

⛳ **The fix, and the choke recipe that needs it.** The note's numbers also say
where a join can go: the feed segment ends at ±8.79 mm, so make those points
vertices.

* Redraw the dipole as one wire through (0, 0, −237.34), (0, 0, −8.79),
  (0, 0, 8.79) and (0, 0, 237.34) mm — a Draft Wire through four points.
* Give it the dipole's material on the **whole** wire: select it in the tree,
  not in the 3-D view. A click there picks one edge, and edges picked one by
  one each keep a lone edge's floor of three segments, which on the 17.58 mm
  feed edge trips the thin-wire warning. (One way: delete **Wire (PEC)**,
  select the new wire in the tree, **Analysis ▸ EM Material**, and set
  WireRadius back to **2 mm**.)
* Put the feed on its middle edge (Edge2): delete **Feed Port**, click that
  edge in the 3-D view, **Analysis ▸ Lumped Port**. Its defaults, 50 Ω and
  excited, are the example's.
* Start the coax at **(0, 0, 8.79)** mm, the end of the feed edge on the side
  the braid is soldered to.

Run again: **no note**, and on the Currents tab the shield now carries current
— the unbalanced feed you drew, in the model at last, with a common-mode
current for a choke to stop — and Zin moves with it. The feed edge is exactly
one segment long on purpose: a shorter one leaves a source segment shorter
than its neighbours, which moves the answer by itself. The rest of the recipe —
the shield's own material at the coax's outer radius, and a short edge in it
carrying a **Parallel R-L-C** choke (tutorial 38 shows how a load is placed and
read) — is in the User Manual, §6k² *Example: a choke on the coax*; §6d *Wires
that touch in the drawing but not in NEC-2* covers the other cases the note
handles. A choke on a shield NEC-2 has not joined changes nothing, because
there is no conducted current for it to stop.

**On Windows, and what does not work yet**

* **Windows.** nec2++, the one-click engine there, refuses any wire that ENDS
  part-way along another, so for EMStudio's own nec2++ build **Run Solver**
  stops before the run — "nec2++, the NEC-2 engine this run would use, cannot
  run this model as drawn" — naming both edges and the point (HELP.md,
  troubleshooting; User Manual *Wires nec2++ refuses*). The fix above, where
  ends meet ends, is the form nec2++ accepts.
* **The multi-port tools say it too.** The Antenna Isolation Matrix (and the
  co-site dialog's *From NEC2 matrix…*) and the Pro Array Designer put the same
  note in their summaries.
* **No command splits an edge or gives a feed its own edge.** The fix is a
  redraw, and the material and port have to be moved to the new wire by hand.
* **Not noted:** two wires that cross with neither ending there (an insulated
  crossing is a real thing; nec2++ refuses one), and conductors that only touch
  side by side, as a close-wound coil's turns do. Two wires drawn in the SAME
  place — an edge listed twice, a copy, an overlap — are refused before the run
  on every engine.

**Prove it** — `tests/validation/wire_junction_nec2.py` (SOLVER tier; run it
through the gate runner: `freecadcmd tests/run_gate.py tests/validation/wire_junction_nec2.py`).
Its part 3 builds this case end to end — a shield drawn from a dipole's feed
point — and requires ONE note naming both edges by Label, the point in mm and
the FEED fix, with the note's distance and deck wire / end / segment equal to
the gate's own arithmetic on the GW cards; nec2c's own segmentation table
leaving that end free and the shield carrying ~0 A, through Run as well;
and the corrected recipe (the feed on its own short edge, the shield at one END
of it) giving no note, nec2c joining it and the shield carrying current. On
nec2++ it requires the refusal before any solver process, naming the edges;
part 5 the same note in the Antenna Isolation Matrix and the Array Designer.
`tests/validation/dipole_nec2.py` holds tutorial 2's windows on the shipped
dipole, and `tests/validation/nec2_connection_check.py` the refusal of wires
drawn in the same place.

---

## 40. An 868 MHz LoRa ground-plane antenna, drawn and tuned

**Needs:** **NEC2** (`nec2c`; on Debian-family Linux `sudo apt install nec2c`,
on Windows the one-click install in **Setup ▸ Detect / Install Solvers**).

⛳ **Why this one.** The quarter-wave ground plane is the antenna most people
build first for a LoRa gateway or node: one upright wire and four radials on a
panel connector, no matching network, a pattern aimed at the horizon. It is
also the shortest complete lesson in this file — draw wires, tell EMStudio
which are metal and where the feed is, solve, read the resonance, trim — and
the steps are the same for any wire antenna. The dimensions below are for
the European 863–870 MHz band; *Moving it* says what changes elsewhere.

**Do**
1. **File ▸ New**, and switch to the **EMStudio** workbench.
2. Draw the five wires. Open **View ▸ Panels ▸ Python console** and paste:

<!-- tutorial-40-geometry -->
```python
import FreeCAD as App, Part
doc = App.ActiveDocument or App.newDocument("GroundPlane868")
V = App.Vector
L = 78.5            # radiator and radial length, mm
FEED = L / int(L / 8)   # the feed edge: one NEC-2 segment long (see below)
D = L * 0.70711     # a radial runs this far out AND this far down: 45 degrees
Part.show(Part.makePolygon([V(0, 0, 0), V(0, 0, FEED), V(0, 0, L)]), "Radiator")
Part.show(Part.makeLine(V(0, 0, 0), V(D, 0, -D)), "Radial1")
Part.show(Part.makeLine(V(0, 0, 0), V(0, D, -D)), "Radial2")
Part.show(Part.makeLine(V(0, 0, 0), V(-D, 0, -D)), "Radial3")
Part.show(Part.makeLine(V(0, 0, 0), V(0, -D, -D)), "Radial4")
doc.recompute()
```
<!-- /tutorial-40-geometry -->

   Then **View ▸ Standard views ▸ Fit all**. You should see an upright wire on four legs. (By hand instead:
   a Draft **Polyline** through (0, 0, 0), (0, 0, 8.722) and (0, 0, 78.5) mm
   for the radiator, and four Part **Lines** from (0, 0, 0) to
   (±55.508, 0, −55.508) and (0, ±55.508, −55.508) mm.)
3. Make them metal. Select all five objects **in the tree** (click
   **Radiator**, Shift-click **Radial4**), then **Analysis ▸ EM Material**.
   That creates the analysis as well, and a PEC wire material on all five
   with the default **1 mm** wire radius — a 2 mm rod, which is about what a
   panel-connector ground plane is made of. Select in the tree, not the 3-D
   view: a click in the view picks one edge, and the radiator has two.
4. Place the feed. Click the **short bottom edge of the radiator** in the 3-D
   view — the 8.7 mm piece between the radials and the rest of the upright,
   zoom in to pick it — then **Analysis ▸ Lumped Port**. Its defaults, 50 Ω
   and excited, are what a LoRa radio expects.
5. Set the sweep. Select the analysis object in the tree (the one the
   material and port now sit under) and, in the
   property editor, set `FrequencyStart` **780 MHz**, `FrequencyStop`
   **960 MHz**, `FrequencyPoints` **181** — one point per MHz.
6. **Analysis ▸ Add NEC2 Solver**, then **Run Solver** (and **Run Solver**
   again in the Pattern Frequencies pop-up). It takes a few seconds.

**You should see**, in the results window:

| quantity | gate window | reference run |
|---|---|---|
| resonance (reactance crosses zero) | 858–878 MHz | 868.73 MHz |
| feed-point R at resonance | 44–54 Ω | 48.46 Ω |
| S11 at 868 MHz, against 50 Ω | better than −20 dB | −35.2 dB |
| S11 across the whole 863–870 MHz band | better than −20 dB | −28.3 dB at the worst edge |
| peak gain | 1.9–2.6 dBi, at the horizon | 2.27 dBi |
| round the horizon | the same in every direction, within 0.2 dB | 0.01 dB |
| notes under the summary | none | none |

−20 dB means 99 % of the power goes into the antenna, so this one needs no
matching network at all: a 50 Ω cable straight onto the feed.

⛳ **Why the radials point down.** Start a new document (**File ▸ New**),
paste the block with each radial ending `L` out and `0` down — `V(L, 0, 0)`,
`V(0, L, 0)` and so on — and repeat steps 3 to 6. (Pasting into the same
document would draw a second antenna on top of the first, outside the
material and the port.) The same wires with flat radials give **24.8 Ω** at
resonance (gate: 20–29 Ω), a best match of only **−9.8 dB** (gate: no better
than −12 dB), and a resonance **7.7 %** higher (gate: 5–11 %). A quarter-wave
upright over a perfect, endless ground is 36.5 Ω, half a dipole's 73 Ω; four
flat radials are a poorer ground than that and leave it lower still. Bend
them down and the antenna moves toward a vertical half-wave dipole, 73 Ω with
the radials hanging straight down. Near 45° it passes through 50 Ω, which is
the whole reason the classic ground plane is built with drooping radials:
here the bend multiplies the resistance by **1.95** (gate: 1.7–2.3).

⛳ **Where 78.5 mm came from — the tuning rule.** A quarter wavelength at
868 MHz is **86.3 mm**. Draw the antenna at that length (a new document
again, `L = 86.3`) and it resonates at **792.08 MHz** (gate: 782–802 MHz) —
low, as a first cut always is, because a real wire with real thickness and a
junction at its foot is electrically longer than its length. Resonance moves
in inverse proportion to length, so multiply the length by *measured ÷
wanted*: 86.3 × 792.08 / 868 = **78.75 mm** (gate: within 2 % of 78.5), and
78.5 mm is that, rounded to what you can cut. One correction was enough. Do
the same with your own build: if the dip on the analyser sits 2 % low, take
2 % off the radiator and the radials.

⛳ **Why the radiator is drawn in two pieces.** NEC-2 puts a feed in the
middle of a segment and joins wires only where segment ends meet (tutorial
39). So the feed needs a segment of its own whose lower END is the point
where the radials meet — drawn here as the radiator's first edge. Its length
is chosen so that every segment in the model comes out the same, because a
source segment unlike its neighbours moves the answer by itself. EMStudio
does not cut a wire into segments shorter than **8 wire radii** — 8 mm at
the default 1 mm radius — and at these frequencies that floor, not the
solver's `SegmentsPerWavelength`, sets the count: a wire `L` long gets
`int(L / 8)` segments. A feed edge of `L / int(L / 8)` therefore leaves the
rest of the radiator one segment fewer, all the same length: 8.72 mm each at
78.5 mm, 8.63 mm at 86.3 mm.

⚠ **That rule is for this wire and this band.** It holds at 1 mm radius while
the sweep's top frequency is above about 940 MHz (a 40th of a wavelength
under 8 mm). With a thinner wire, or a lower band, `SegmentsPerWavelength`
sets the count instead, and a feed edge of the wrong length is cut into
three, which moves the source one short segment up from the junction with
nothing said. The check is the `GW` lines of `case.nec` in the run's working
folder (the Report view prints its path): each gives a wire's segment count,
and the first must say **1**.

**Moving it**

* **To the US 915 MHz band:** every length scales with wavelength, so
  `L = 74.5` (78.5 × 868 / 915). With the same sweep that resonates at
  **913.98 MHz** (gate: 905–925 MHz) and holds **−23.5 dB** or better across
  the whole 902–928 MHz band (gate: better than −15 dB).
* **In thinner wire:** 78.5 mm is for a 2 mm rod. The same drawing in 1 mm
  wire (set the material's `WireRadius` to **0.5 mm**, and `FEED = L / 11` in
  the block: at that radius eleven segments is what the solver settings give)
  resonates **1.66 %** higher, at 883.15 MHz (gate: 1–2.5 % higher), which is
  enough to lose the −20 dB match at the 863 MHz band edge (**−17.8 dB**
  there). Lengthen it by the tuning rule.
* **To a lower band** (433 MHz, 2 m): the lengths scale the same way, but the
  feed edge has to be chosen again by the check above. Not pinned here.
* **Tools ▸ Element Designer** has service presets for LoRa 868 and 915, the
  433 MHz ISM band and the amateur bands if you want the band edges filled in
  for you.

**What does not work yet, and what this model leaves out**

* **No template or shipped example builds this antenna.** The pasted block is
  the drawing; there is no **Templates ▸ Ground plane** entry.
* **Nothing picks the feed edge's length for you**, and nothing warns when a
  feed edge has been cut into three.
* **The connector, the cable and the mast are not in the model.** A real
  ground plane sits on a coaxial connector with a cable hanging from it, and
  current on the outside of that cable shifts the match and tilts the pattern.
  Tutorial 39 shows how a feed line is drawn so that NEC-2 really joins it,
  and the User Manual's §6k² how a choke on it is modelled.
* **The wires are perfect conductors in free space.** Brass or copper loses
  very little at this size; a wall, a mast or a metal enclosure within a
  wavelength (35 cm) changes more than that.
* **Windows.** The numbers above are from nec2c on Linux (the same on
  macOS). On Windows EMStudio's one-click engine is nec2++, and it agrees:
  868.72 MHz and 48.46 Ω for this antenna, 792.07 MHz for the first cut,
  913.96 MHz for the 915 MHz length. The gate passes there unchanged.

**Prove it** — `tests/validation/groundplane_868_nec2.py` (SOLVER tier; run
it through the gate runner:
`freecadcmd tests/run_gate.py tests/validation/groundplane_868_nec2.py`).
Part 1 executes **the block above, read out of this file**, makes the material
and port the way steps 3 and 4 do, leaves the solver at its defaults and
asserts every row of the table, plus the deck facts the last ⛳ states: the
feed edge is one segment standing on the junction, the source is on it, every
segment is 8.72 mm, and the run carries no junction note. Part 2 is the
flat-radial run and the ratio; part 3 the 86.3 mm first cut and the tuning
rule's arithmetic; part 4 the 915 MHz scaling and the 1 mm wire. Every
comparison run is held to the same deck facts as the first.

---

## 41. Circular or linear? A turnstile, read on the Polarisation tab

**Needs:** **NEC2** (`nec2c` or `nec2++`; **Setup ▸ Detect / Install Solvers**
tells you whether one is present).

⛳ **Why this one.** The Pattern tab draws total gain, and total gain cannot
tell a circular antenna from a linear one. A satellite link cares about little
else: send right-hand circular to a left-hand antenna and most of the signal is
gone. The **Polarisation** tab splits the pattern into right-hand and
left-hand circular gain, co-polar and cross-polar gain, and axial ratio. This
tutorial uses the one antenna whose answer you can work out in your head — a
turnstile — so that you learn to read the tab on a case where you already know
what it must say.

Two identical half-wave dipoles at right angles, each with its own feed. Drive
the one along Y a quarter cycle *late*. Identical dipoles at right angles do
not couple, so their currents stand in the same quadrature as their voltages,
and the field toward +Z turns from +X round to +Y: a right-hand screw along
+Z. **Right-hand circular upward, left-hand circular downward.**

**Do**
1. **File ▸ New**, and switch to the **EMStudio** workbench.
2. Build it. Open **View ▸ Panels ▸ Python console** and paste:

<!-- tutorial-41-turnstile -->
```python
import FreeCAD as App, Part
from emstudio.objects import analysis, material, ports, solver_objs
doc = App.ActiveDocument or App.newDocument("Turnstile300")
V = App.Vector
H = 238.7           # half the length of each dipole, mm: resonant at 300 MHz
Z = 2.5             # the dipoles sit this far either side of z = 0, mm
PHASE_Y = -90.0     # the Y dipole's drive, degrees: -90 is a quarter cycle late
wx = doc.addObject("Part::Feature", "DipoleX")
wx.Shape = Part.makeLine(V(-H, 0, Z), V(H, 0, Z))
wy = doc.addObject("Part::Feature", "DipoleY")
wy.Shape = Part.makeLine(V(0, -H, -Z), V(0, H, -Z))
ana = analysis.makeAnalysis(doc)
ana.FrequencyStart = "300 MHz"
ana.FrequencyStop = "300 MHz"
ana.FrequencyPoints = 1
metal = material.makeMaterial(doc, ana, name="Wires", category="Metal (PEC)")
metal.References = [(wx, "Edge1"), (wy, "Edge1")]
metal.WireRadius = "0.5 mm"
px = ports.makeLumpedPort(doc, ana, name="FeedX", direction="+X")
px.References = [(wx, "Edge1")]
py = ports.makeLumpedPort(doc, ana, name="FeedY", direction="+Y")
py.References = [(wy, "Edge1")]
py.PhaseDeg = PHASE_Y
solver = solver_objs.makeSolverNEC2(doc, ana)
doc.recompute()
```
<!-- /tutorial-41-turnstile -->

   The two wires cannot share a point (their feeds would become one junction),
   so they sit 5 mm apart in Z: a two-hundredth of a wavelength. The last
   note below shows what that costs.
3. **Run Solver**. It takes a second or two. (No Pattern Frequencies pop-up
   here: the analysis has a single frequency.)
4. Open the **Polarisation** tab of the results window.
5. Now reverse it. Select **FeedY** in the tree, set `PhaseDeg` to **90** in
   the property editor, and **Run Solver** again.

**You should see**

| quantity | gate window | reference run |
|---|---|---|
| toward +Z (θ = 0), Y a quarter cycle late | right-hand; RHCP more than 20 dB above LHCP | RHCP 2.13 dBic, LHCP −33.95 dBic |
| toward −Z (θ = 180), the same run | left-hand; LHCP more than 20 dB above RHCP | LHCP 2.13 dBic, RHCP −33.95 dBic |
| axial ratio on both axes | at most 1 dB | 0.27 dB |
| RHCP gain toward +Z | 1.88–2.38 dBic | 2.13 dBic |
| axial ratio in the plane of the wires | at least 20 dB (linear) | 40 dB, the top of the scale |
| step 5, phase reversed, toward +Z | left-hand, the mirror image | LHCP 2.13 dBic, axial ratio 0.27 dB |

**Reading the three panels.**
- **Circular (dBic).** The blue RHCP trace fills the upper half and the red
  LHCP trace the lower half: the antenna is right-hand upward and left-hand
  downward, as worked out above. After step 5 the two colours change places.
- **Axial ratio.** Near 0 dB along the axis, climbing to the top of the scale
  at θ = ±90°. Edge-on you see the wires as one line, and a line radiates
  linear polarisation. A circular antenna is circular only near its axis; the
  3 dB dotted line shows how far off axis this one stays usable.
- **Co / cross-polar.** The title says *co-polar = LHCP* or *RHCP*: the tab
  takes the stronger hand at the pattern's peak as the wanted polarisation,
  and here the two axes are equal peaks. Read this panel on an antenna that
  has one main beam (the patch of tutorial 3 says *co-polar = linear,
  Ludwig-3*, along its feed axis X, with the cross-polar trace far below).

⚠ **The peak gain is a dipole's, not twice it.** Two dipoles radiate twice the
power of one for twice the input, so the gain is unchanged at 2.13 dB; what
changed is that all of it is in one hand. The X dipole on its own (the gate
solves that case as well) gives the same 2.13 dBi in total, but RHCP and LHCP
are equal at −0.88 dBic each, 3.01 dB under the total, and the axial ratio
sits at the top of the scale. That is what *linear* looks like on this tab.

⚠ **Which way each wire is drawn matters.** A feed drives its wire in the
direction the wire was drawn, so the block draws both dipoles from their
negative end to their positive end. Draw one of them the other way round and
that dipole is inverted: the hands swap, exactly as they do in step 5.

⚠ **The 0.27 dB is the 5 mm gap, and you can watch it go.** One dipole is
5 mm nearer to you than the other, 1.8° of path at this wavelength, so the two
fields arrive that far from a true quarter cycle. Measured: at 0.5 mm apart
(`Z = 0.25`) the axial ratio is 0.03 dB; at 20 mm (`Z = 10`) it is 1.09 dB.
That is the general rule for any circular antenna built from two linear
parts: the axial ratio is set by how exactly the two are equal and 90° apart.

**Where else the tab appears.** After an **openEMS** run with a far field
(tutorials 3, 33, 34, 35, 36) and after a **Palace** run that has one. NEC-2
and openEMS report gain there; Palace reports directivity, as its Pattern tab
does. The hand is checked against a live solve on NEC-2 (this tutorial) and on
openEMS (a single-feed crossed dipole). ⚠ On Palace it rests on Palace's
documented phasor convention and closed-form files written to it: there is no
live circularly polarised Palace solve behind it yet.

**Prove it** — `tests/validation/polarization_nec2.py` executes the block
above, read out of this file, and holds it to the first four rows of the
table. The last two rows and the single dipole are asserted on the same
antenna drawn by the gate itself, which it first shows to be the block's
antenna (RHCP within 0.02 dB). `polarization_openems.py` is the same proof for
openEMS, `palace_farfield.py` holds Palace's, and `polarization_math.py`
checks the arithmetic with no solver at all.

---


## 42. A dish feed from a piece of pipe: the round waveguide port and the Dish Feed tab

**Needs:** **openEMS** with its Python interface (**Setup ▸ Detect / Install
Solvers** tells you whether it is present).

⛳ **Why this one.** The simplest feed for a small dish is an open-ended round
pipe: a "coffee-can" feed. Two questions decide whether it is any good, and
neither is on the Pattern tab: *how much of the dish does it use*, and *where
does the dish's focus go*. The **Dish Feed** tab answers both from the far
field. The pipe is driven the way a real one is, by the wave inside it, using
the **round waveguide port**: no probe to design first.

A copper pipe with a 20 mm bore, closed at the back, open at the front. Its
dominant TE11 mode starts to travel at 175.7 / 20 = 8.78 GHz, and the next
mode a symmetric feed can excite is well above the band, so 10 to 11 GHz is
single-mode.

**Do**
1. **File ▸ New**, and switch to the **EMStudio** workbench.
2. Build it. Open **View ▸ Panels ▸ Python console** and paste:

<!-- tutorial-42-pipe-feed -->
```python
import FreeCAD as App, Part
from emstudio.objects import analysis, material, ports, solver_objs
doc = App.ActiveDocument or App.newDocument("PipeFeed")
V = App.Vector
BORE, WALL, LENGTH = 20.0, 2.5, 60.0    # mm; the mouth is at z = 60
BACK = 2.0          # thickness of the closed end, mm
PORT_Z = 15.0       # the port face: about a quarter guide wavelength in front of the closed end
r = BORE / 2.0
pipe = doc.addObject("Part::Feature", "Pipe")
pipe.Shape = Part.makeCylinder(r + WALL, LENGTH).cut(
    Part.makeCylinder(r, LENGTH - BACK, V(0, 0, BACK)))
face = doc.addObject("Part::Feature", "PortFace")
face.Shape = Part.Face(Part.Wire(Part.makeCircle(r, V(0, 0, PORT_Z))))
ana = analysis.makeAnalysis(doc)
ana.FrequencyStart = "10 GHz"
ana.FrequencyStop = "11 GHz"
ana.FrequencyPoints = 21
ana.MeshResolution = 30
metal = material.makeMaterial(doc, ana, name="Copper", category="Metal (PEC)")
metal.References = [(pipe, "")]
port = ports.makeLumpedPort(doc, ana, name="TE11", direction="+X")
port.PortType = "CircWaveguide"
port.PropagationDirection = "+Z"
port.References = [(face, "")]
solver = solver_objs.makeSolverOpenEMS(doc, ana)
solver.PatternFrequencies = 3
solver.PatternFreqStart = "10.25 GHz"
solver.PatternFreqStop = "10.75 GHz"
doc.recompute()
```
<!-- /tutorial-42-pipe-feed -->

   `PropagationDirection` is the way the wave travels (toward the mouth).
   `Direction` is the way the electric field points on the axis: `+X` here,
   so the feed is linearly polarised along X.
3. **Run Solver**. The Pattern Frequencies pop-up opens already filled in
   (three patterns, 10.25 to 10.75 GHz); press **OK**. It takes a minute or two.
4. On the **S-Parameters** tab, read |S11| at 10.5 GHz.
5. Open the **Dish Feed** tab. Set the frequency picker to **10.5 GHz**, the
   feed axis to **+Z**, and f/D to **0.40**.
6. Step f/D down to 0.25 and up to 0.60 and watch the three curves trade.

**You should see**

| quantity | gate window | reference run |
|---|---|---|
| \|S11\| at 10.5 GHz (the open end's own mismatch) | better than −11 dB | −13.5 dB |
| peak gain at 10.5 GHz | 7.5–8.5 dBi | 8.02 dBi |
| aperture efficiency at f/D 0.40 | 68–73 % | 70.6 % |
| spillover at f/D 0.40 (power landing on the dish) | 79–84 % | 80.8 % |
| edge taper at f/D 0.40 | 7.5–9.5 dB | 8.2 dB |
| the f/D this feed suits best | 0.35–0.45 | 0.40 |
| the dish's focus (the feed's phase centre) | z = 59–62 mm | z = 60.6 mm: just over half a millimetre in front of the mouth |

**Reading the curves.**
- **Spillover falls as f/D rises.** A deep dish (f/D 0.25) wraps round the
  feed and catches 93 % of its power; a shallow one (0.60) catches 60 %, and
  the rest goes past the rim.
- **Illumination rises as f/D rises.** The deep dish catches everything but
  its outer part is lit 13 dB down, so it works like a smaller dish (66 %);
  the shallow one is lit almost evenly (96 %).
- **Their product peaks between**, here at f/D 0.40 with 70.6 %, where the
  feed is 8.2 dB down at the rim. That is where the textbook rule of thumb,
  "about 10 dB of edge taper", comes from.
- **The focus line** tells you where to mount the feed: put the dish's focus
  at the model point it names, on the pipe's axis just outside the mouth.

⚠ **What 70.6 % leaves out**, and the tab says so: the feed and its supports
shadowing the dish, surface error, and the 4 % lost to the −13.5 dB mismatch.
A real dish's efficiency is this figure times those.

⚠ **Check the grid once.** This model was also run at `MeshResolution` 20 and
40: 70.4 % and 70.9 %. That agreement is what makes the number worth quoting.
A feed with a plastic lens or other fine detail needs the finer grid, and one
extra run is the way to know.

**Now try.** Change `Direction` to `+Y` and re-run: the feed is now polarised
along Y, and the Polarisation tab's co-polar reference turns with it.

**Prove it** — `tests/validation/circ_waveguide_port_openems.py` executes the
block above, read out of this file, solves it, and holds it to every row of
the table and to the figures quoted under "Reading the curves"; the same gate
checks the port itself on matched and closed pipes.
`tests/validation/dishfeed.py` (FAST, no solver) holds the Dish Feed
arithmetic to closed forms.

---

## 43. A coax probe into a waveguide: where the port line goes

**Needs:** **openEMS** with its Python interface (**Setup ▸ Detect / Install
Solvers** tells you whether it is present).

⛳ **Why this one.** The commonest way into a waveguide is a coax connector on
the broad wall with its centre pin standing in the guide. It is also the model
where the commonest port mistake is made: the port is put *on the pin*. A
lumped port is not a part of a conductor. It is a short **line across a gap**,
from one conductor to the other, with both ends on metal and air between.
This tutorial builds the launcher the right way, then breaks the port three
ways on purpose so you know each message when you meet it.

A WR90 guide (22.86 × 10.16 mm inside), closed at the back, open at the
front. The pin comes down from the broad wall 6 mm in front of the closed end
and stops 1 mm short of the wall it hangs from: that 1 mm is the feed gap,
standing in for the connector's own dielectric, and the port line crosses it.

**Do**
1. **File ▸ New**, and switch to the **EMStudio** workbench.
2. Build it. Open **View ▸ Panels ▸ Python console** and paste:

<!-- tutorial-43-coax-probe -->
```python
import FreeCAD as App, Part
from emstudio.objects import analysis, material, ports, solver_objs
doc = App.ActiveDocument or App.newDocument("WR90Probe")
V = App.Vector
A, B, WALL = 22.86, 10.16, 1.27     # WR90: inside width and height, wall thickness, mm
LENGTH, BACK = 29.0, 5.0            # the body; its closed end is 5 mm thick. The open mouth is at z = 0
PIN, REACH = 1.27, 6.4              # the pin: 1.27 mm square, its tip 6.4 mm below the broad wall
GAP = 1.0                           # the feed gap between the broad wall and the top of the pin
PIN_Z = LENGTH - BACK - 6.0         # 6 mm in front of the closed end
TOP = B / 2.0                       # the inside face of the broad wall, y = 5.08
guide = doc.addObject("Part::Feature", "Guide")
guide.Shape = Part.makeBox(A + 2 * WALL, B + 2 * WALL, LENGTH,
                           V(-A / 2 - WALL, -B / 2 - WALL, 0)).cut(
    Part.makeBox(A, B, LENGTH - BACK, V(-A / 2, -B / 2, 0)))
pin = doc.addObject("Part::Feature", "Pin")
pin.Shape = Part.makeBox(PIN, REACH - GAP, PIN, V(-PIN / 2, TOP - REACH, PIN_Z - PIN / 2))
feed = doc.addObject("Part::Feature", "FeedLine")
feed.Shape = Part.makeLine(V(0, TOP - GAP, PIN_Z), V(0, TOP, PIN_Z))   # pin top to wall: ON the metal at both ends
ana = analysis.makeAnalysis(doc)
ana.FrequencyStart = "8 GHz"
ana.FrequencyStop = "12 GHz"
ana.FrequencyPoints = 201
ana.MeshResolution = 30
metal = material.makeMaterial(doc, ana, name="Copper", category="Metal (PEC)")
metal.References = [(guide, ""), (pin, "")]
port = ports.makeLumpedPort(doc, ana, name="Feed", direction="+Y")
port.References = [(feed, "")]
solver = solver_objs.makeSolverOpenEMS(doc, ana)
doc.recompute()
```
<!-- /tutorial-43-coax-probe -->

   The port is attached to `FeedLine`, not to the pin. `Direction` is the
   axis the line runs along.
3. **Run Solver** (accept the Pattern Frequencies pop-up as it stands). It
   takes about a minute.
4. On the **S-Parameters** tab, find the dip.

**You should see**

| quantity | gate window | reference run |
|---|---|---|
| the best match in 8 to 12 GHz | 10.6–11.6 GHz, better than −18 dB | −27.1 dB at 10.82 GHz |
| \|S11\| at 9 GHz (away from the dip) | −7 to −11 dB | −9.0 dB |

**Now break the port, three ways.** Each is one line in the console, then
**Run Solver** again. The message is in the Report view before the solve
starts, and beside the results after it.

<!-- tutorial-43-too-long -->
```python
feed.Shape = Part.makeLine(V(0, TOP - GAP, PIN_Z), V(0, TOP + 0.6, PIN_Z)); doc.recompute()
```
<!-- /tutorial-43-too-long -->

The line now runs 0.6 mm into the wall. *"WARNING - port 1's line runs 0.6 mm
into 'Guide' … only 1 mm of the 1.6 mm drawn is in air"*, and the match is
spoiled: −15 dB where it was −27 dB. Next:

<!-- tutorial-43-into-the-pin -->
```python
feed.Shape = Part.makeLine(V(0, TOP - GAP - 3.0, PIN_Z), V(0, TOP, PIN_Z)); doc.recompute()
```
<!-- /tutorial-43-into-the-pin -->

Three millimetres into the pin: the same warning, and almost everything comes
back.

<!-- tutorial-43-on-the-pin -->
```python
port.References = [(pin, "Face1")]; doc.recompute()
```
<!-- /tutorial-43-on-the-pin -->

The port attached to a side face of the pin itself, the commonest mistake of
all: *"WARNING - port 1 lies ON the metal of 'Pin' along its whole length … so
it is shorted"*. (On a round pin the message says INSIDE; it is the same
mistake.)

| port line | gate window | reference run |
|---|---|---|
| pin top to wall, exact | 10.6–11.6 GHz, better than −18 dB | −27.1 dB at 10.82 GHz |
| 0.6 mm too long, into the wall | the warning; best match at least 6 dB shallower | −15.0 dB |
| 3 mm too long, into the pin | the warning; nowhere better than −3 dB | −1.4 dB at best |
| on a face of the pin | the "shorted" warning; within 0.5 dB of 0 dB everywhere | −0.15 to −0.24 dB |

Put it back before going on:
`port.References = [(feed, "")]; feed.Shape = Part.makeLine(V(0, TOP - GAP, PIN_Z), V(0, TOP, PIN_Z)); doc.recompute()`

**Reading it.**
- **A line drawn too long is not a small error.** The run finishes and the
  curve looks plausible; only the warning says it is wrong. End the line ON
  the metal's surface at both ends: snap to a vertex or a face, or type the
  coordinates.
- **The gap belongs to the model.** With the pin touching the wall there is
  nothing for a port to cross. If your drawing has the pin running into the
  wall, shorten the pin by the gap.

⚠ **Check the grid, and believe what it tells you.** The exact model was also
run at other `MeshResolution` values:

| MeshResolution | best match |
|---|---|
| 20 | −25.4 dB at 11.30 GHz |
| 30 | −27.1 dB at 10.82 GHz |
| 40 | −23.7 dB at 11.36 GHz |
| 50 | −28.4 dB at 10.88 GHz |
| 60 | −22.0 dB at 11.24 GHz |

The dip is there on every grid, but its frequency wanders by about
half a gigahertz (10.8 to 11.4 GHz) and its depth by more: a 1 mm gap and a 1.27 mm pin are a few cells
each, and where the cell edges fall moves the answer. So this model tells you
the launcher works and roughly where; it does not tell you the dip to a
percent. Before cutting metal to a frequency, run two or three grids and
quote the spread.

**Now try.** Change `REACH` to 6.0 and to 6.8, rebuild, and watch the dip
move: the pin's length is the tuning.

**Prove it** — `tests/validation/coax_probe_waveguide_openems.py` executes
the blocks above, read out of this file, solves each, and holds every row of
the two port tables and the three messages. (The grid table is a record of
five runs; the gate runs `MeshResolution` 30 only.)

---

## 10. Thermal CFD on a shape you drew yourself

**Needs:** **OpenFOAM** (ESI). ⚠ This is the longest-running thing in EMStudio —
tens of minutes, not seconds. The pre-solve estimate will tell you before it
starts; that is precisely why that estimate exists.

⛳ **What is genuinely hard here, and what the gate does about it.** Free
convection has no exact solution for an arbitrary shape, so a CFD result has
nothing to be *right* against. Correlations like Churchill's exist for canonical
bodies and carry their own scatter. So the gate anchors on something stronger
first: a case where the answer is **bounded exactly**.

**Do**
1. Draw a solid — a sphere is the case the gate anchors on — and select it.
2. **Analysis ▸ Solve Convection on Selected Solid (open air)…**
3. Read the estimate, then let it run.

⚠ **There is no example document for this path**, deliberately: the whole point
is that it works on *your* geometry. The gate's own case is a UV sphere in open
air with a fixed heat flux on its surface.

**You should see**, on the conduction rung — the one with an exact answer:

| quantity | measured here | the exact bound |
|---|---|---|
| Nu_D | **2.5511** | inside **[2.3374, 2.6667]** |
| converged | **yes**, drift 0.0064 | |
| surface temperature spread | **0.147 K** | |

**Why that bracket is the best check in the file.** For a sphere in a still,
conducting medium the Nusselt number is trapped between two exact conduction
solutions — the inscribed and circumscribed limits, 2/(1 − r/r_ins) and
2/(1 − r/r_cir). No correlation, no fit, no measurement uncertainty: a correct
solve **must** land between them.

⚠ **And it fails informatively in both directions**, which is rare and worth
knowing: **an unconverged solve reads HIGH; a lost-flux coupling reads LOW.**
Seeing 2.83 at 8.7 % drift is not a mystery — it is an unconverged run, and the
gate's own comment records exactly that case.

**The second rung** turns the buoyancy on and compares against **Churchill's
sphere correlation**. Measured on this box:

| quantity | measured | reference |
|---|---|---|
| Nu_D | **18.3508** | Churchill **17.3838** → **+5.6 %** |
| at the resulting Ra_D | **1.317e6** | window ±15 % |
| surface temperature spread | **25.92 K** | vs the conduction rung's **0.147 K** |

⛳ **That last row is a check worth copying.** Free convection either happened
or it did not, and a solve where the flow never started would show the
conduction rung's near-uniform surface. Demanding the convective spread exceed
**5×** the conduction spread makes "did the buoyancy actually engage?" a
question the gate answers rather than assumes — a no-flow solve cannot fake it.

⚠ **Treat a correlation comparison as weaker evidence than the sandwich
above.** A few percent against a fitted curve is agreement; a few percent
outside an exact bound is a bug. The project's own full-fidelity run records
**+4.3 %** (Nu 18.1748 vs 17.42) — finer than this gate's mesh, which is why
the gate-fidelity number above is the larger of the two.

⛳ **Ra is an OUTPUT here, not an input.** The surface has a fixed *flux*, so
the temperature rise — and therefore the Rayleigh number — is whatever the
solve produces. Comparing against a correlation at "the same Ra" means reading
Ra back out of the result, not dialling it in.

⛳ **Above an estimated Ra of 1e8 the dialog switches to kOmegaSST and names
the model in the results** (since v1.7.0; validated on its own turbulent
anchor, a sphere at resulting Ra 2.1e9 — gate `openfoam_ras_solid`). Below
it — this tutorial included — the case is byte-identical to the laminar
writer, so nothing here changes.

**Prove it** — `tests/validation/openfoam_solid.py` (SOLVER tier, long), and
`tests/validation/solid_setup.py` (FAST) for the arithmetic, the refusals, the
written case and the gravity direction.

---

## 11. Conjugate heat transfer: solid and fluid solved together

**Needs:** **OpenFOAM** (ESI). Long — plan in tens of minutes.

⛳ **What "conjugate" buys you.** Every thermal case before this imposed a
condition *on* a surface: a temperature, or a flux, that you had to know in
advance. CHT solves the solid and the fluid **at once**, with the interface
temperature falling out of the coupling rather than being assumed. That matters
whenever the thing you want to know *is* the interface temperature.

**Do**
1. **Analysis ▸ Solve Conjugate Heat Transfer (slab + air gap)…**
2. The reference case is a tall air gap, aspect ratio **H/L = 4**, driven to a
   nominal **Ra ≈ 1e6**.

**You should see** a gap Nusselt number of about **6.5**:

| quantity | value |
|---|---|
| mesh-converged Nu — **the answer** | **~6.5** (bracket **6.47–6.56**) |
| the gate's accepted window | **[5.5, 8.6]** |
| the gate's own 40×60 mesh, measured here | **6.8529** at Ra 8.491e5 — **~5 % high** |
| interface temperature | **342.45 K**, below the conduction limit 348.74 K |

⚠⚠ **Quote "~6.5", never a four-digit value, and never the gate's 6.85.**
That is not fussiness. The 6.85 is what the *gate's* deliberately coarse mesh
produces; a three-grid refinement study (40×60 → 60×90 → 80×120, each run to
20 000 iterations and proven frozen) puts the mesh-independent answer at
**6.47–6.56**. Reporting the gate's number to a user would be quoting a
discretisation artefact as physics.

⛳ **Why a bracket and not a single extrapolated figure.** The scheme is
**first-order** in the convected quantities (`bounded Gauss upwind`, cell
Péclet ≈ 23), yet the three grids show an observed order of **p = 1.90** —
about twice the formal order. Per Roache / ASME V&V 20 that is a reason *not*
to trust the standard safety factor, so the result is reported as a range under
both conventions rather than as one confident number.

⛳ **The gate's window is deliberately wider than every reference** — its job
is to keep a known broken-mesh signature (Nu 1.86–1.88, collapsing toward pure
conduction) dead, **not** to certify a correlation. A window that merely
bracketed the references would pass a mesh that had quietly stopped convecting.

⛳ **T_int below the conduction limit is the second, independent read.** If the
gap were not convecting, the interface would sit at the conduction value of
**348.74 K**; it comes out at **342.45 K**. Convection moves heat, so the
interface must run cooler — a check that needs no correlation at all.

⛳ **The real evidence of convergence is the shrinking difference**, not any
single check: Nu goes 6.8529 → 6.6957 → 6.6387, steps of −0.157 then −0.057,
a ratio of 0.363 — monotone and shrinking. ⚠ An earlier version of that study
claimed an "asymptotic-range check ≈ 1.0" as proof; it was **withdrawn** after
an audit showed the quantity is algebraically identical to f₃/f₂ once *p* is
fitted from the same three points. It had zero degrees of freedom and **could
not fail**. That withdrawal is recorded in the study file itself.

⚠ **Do not cite MacGregor & Emery at A = 4, Pr = 0.7** as a reference for this
case — it does not apply here, and the project has recorded that trap.

⛳ **Above Ra 1e8 the gap switches to kOmegaSST and the results name the
model** (since v1.7.0; the turbulent path is validated against the measured
Betts & Bokhari tall-cavity experiment — gate `openfoam_ras_cavity`). This
tutorial's Ra ≈ 1e6 stays on the laminar path, byte-identical to before.

**Prove it** — `tests/validation/openfoam_cht_convection.py` (SOLVER tier),
which asserts the window above on a live coupled solve;
`tests/validation/openfoam_cht.py` for the zero-gravity two-region stack, where
both region means must agree to five decimals; and
`tests/validation/cht_setup.py` (FAST) for the case-writing arithmetic. The
refinement study is committed at `docs/results/cht_refinement_fixedmesh.txt` —
including what it got wrong and withdrew.

---

# 🔒 The Pro capabilities — what they measure

These five are **EMStudio Pro**. The stubs below say what each one does and the
number it measured, so you can judge whether it is worth anything to you; the
step-by-step walkthroughs ship with Pro.

**EMStudio Pro is $149, one-time, perpetual — no subscription and no account.**
That is the last you will hear about the price in this file.

⛳ **Every number below is already public** — it is in [PRO.md](PRO.md), on the
product page, and in the automated gates that run before each release. Nothing
here is a claim you are being asked to take on trust; they are all measured on
live solver runs, and each names the gate that pins it.

---

## 24. 🔒 System Matching Designer

**What it does.** Your dipole reads 71.9 Ω and your radio wants 50 Ω. It
synthesises the network — L, π, T, quarter-wave, binomial multisection,
single-stub, hairpin — recommends a topology, snaps the values to real E6–E96
parts, and then shows the VSWR you will get **after** that rounding rather than
before it.

**What it measured.** The shipped 71.9 Ω dipole, matched end to end and
verified on a live sweep: **VSWR 1.010**.

**Free alternative:** none for synthesis — but the free tier gives you the
dipole's impedance in the first place (tutorial 2), which is the input this
needs. **Gate:** `system_matching.py`.

---

## 25. 🔒 Array Designer

**What it does.** An array is specified in element *currents*; NEC2 drives
*voltages*. Pro solves **V = Z·I** through the real mutual-impedance matrix, so
the pattern you asked for is the pattern you get.

**What it measured.** The difference is not subtle, and it is the same wires and
the same solver both times: a cardioid pair reaches **29.6 dB front-to-back
through the current solve, against 3.4 dB** for the naive equal-voltage drive.
With amplitude tapers, a steered 8-element Dolph–Chebyshev array holds its
**−26.02 dB sidelobe floor to 0.04 dB on real coupled dipoles** — against
−12.7 dB for the uniform control, i.e. **13.4 dB of measured suppression for
0.58 dB of peak gain**.

**Free alternative:** the free tier models any array you can draw as wires and
gives you its pattern; what it will not do is solve the drive currents for you.
**Gate:** `system_arrays.py`, `system_tapers.py`.

---

## 26. 🔒 RF Direction Finding

**What it does.** Watson-Watt / Adcock with the octantal spacing error
*computed* from the exact crossed-pair response rather than assumed away;
multi-baseline interferometry with ambiguity resolution; pseudo-Doppler ring
sizing; and a correlative-interferometer manifold built from per-element NEC2
patterns — so mutual coupling and platform scattering are inside the manifold
instead of being wished away.

**What it measured.** That manifold decodes an independent receive simulation at
**0.00° bearing error, correlation 1.000000** — and it also prices the
alternative: assuming ideal elements costs you **1.78°**.

**Free alternative:** none. **Gate:** `system_rfdf.py`.

---

## 27. 🔒 The AI Assistant — and the one thing worth saying in public

⚠ **The Assistant does not validate anything. The gates do.**

That sentence belongs in the open, not behind a paywall, because it is what
makes every other number in this file mean something. Everything trustworthy in
EMStudio is trustworthy because a validation gate re-measures it before every
release — that is what the "Prove it" line on every tutorial above points at,
and the Assistant is **not** in that chain.

**What it does.** Helps you set a case up, explains what a control does, and
points you at the right template — inside the workbench, with the document in
front of it. It has **no** privileged access to the physics, it does not check
results, and nothing it says has been verified by anything. If it hands you a
number, that number is worth exactly what an unchecked number is worth: run the
gate.

**What it measured.** Nothing about the physics, and that is the honest answer.
What *is* measured is its plumbing: **167 checks, 16 mutations proven** — that
it refuses what it should refuse and cannot silently act on your document.

**Free alternative:** all of it, in the sense that matters — the gates, the
templates and the tutorials are free, and they are the part that is checked.
**Gate:** `assistant.py`.

---

## 28. 🔒 Filter & Diplexer Designer

**What it does.** Synthesises a filter *ladder* — Butterworth or Chebyshev,
low-pass / high-pass / band-pass / band-stop — and hands you the **component
schedule in real part values**, not normalised prototype numbers. It also
designs both diplexer families for splitting one feed into two bands without
either arm detuning the other.

⭐ **It now costs the build, not just the ideal.** Enter the unloaded **Q** of
your inductors and capacitors and the designer rebuilds the same ladder out of
physical parts — series `R = |X|/Q_u` — and tells you how much of the insertion
loss is actually **burnt in the components** and how much is still just
mismatch. Those are different failures with different fixes.

**What it measured.** The contiguous constant-R diplexer holds its composite
input impedance to **under 1e-6 Ω at every order n = 1…7**. The non-contiguous
design assembles to **0.112 dB insertion loss, VSWR 1.38 and 34.8 dB of port
isolation** (at 144 MHz, on a 144/439 MHz split whose arm corners are 200 and
320 MHz, n = 5). The finite-Q path is anchored to the standard midband estimate
`IL ≈ 4.343·Σg/(Q_res·FBW)`: **0.7 % agreement at Q 100, improving to 0.02 % at
Q 5000** — the convergence signature of a first-order formula rather than a
fitted constant.

⚠⚠ **Two things about Q that cost a factor of two and a null.** First, the Q in
that formula is the **resonator** Q, not the component Q: every band-pass arm
holds *both* an inductor and a capacitor, so equal component Qs give
`1/Q_res = 1/Q_L + 1/Q_C` — half — and double the predicted loss. Second,
**finite Q abolishes infinite rejection**: a lossless parallel-LC is an ideal
open at resonance, so an ideal notch reports ∞ dB, while any real part gives it
a finite *depth*. Both are gated.

⚠ **This capability was validated for months before anyone could run it.** The
engine and its gate shipped in v0.66.0; the dialog and menu command
did not exist until 2026-08-20, so none of it was reachable. A validated
capability with no way in is, from the user's side, indistinguishable from one
that was never built.

**Free alternative:** none for synthesis. **Gate:** `system_filters.py`.

---

## 29. A log-periodic that actually works across its band

**Needs:** **NEC2** (`nec2c`) and FreeCAD geometry.

⛳ **Why an LPDA is the honest test of a wire modeller.** A dipole has one
resonance and forgives a lot. An LPDA is a *dozen* coupled dipoles fed by a
crossed transmission line, and it only behaves if the mutual coupling AND the
feeder phase reversal are both right. Get either wrong and you still get a
plausible-looking antenna — just not a log-periodic one.

**Do**
1. **Templates ▸ LPDA**. It builds the classic **Carrel 54–216 MHz** design,
   τ = 0.865 / σ = 0.158.
2. **Run Solver**. About a minute; NEC2 sweeps the band and takes far fields at
   three spot frequencies.

**You should see** gain that holds up across a 4:1 band — which is the entire
point of the geometry:

| quantity | gate window | reference run |
|---|---|---|
| forward gain @ 60 / 120 / 200 MHz | ±0.7 dBi | **8.29 / 8.84 / 8.54 dBi** |
| front-to-back @ the same three | — | **20.2 / 20.8 / 20.0 dB** |
| median VSWR (65 Ω), 41-point sweep | — | **1.215**, 38 of 41 points under 2.0 |

⚠ **Three points in that sweep spike, worst 6.0.** They are documented weak
spots between the low-end element resonances, not a modelling failure — a real
Carrel array does this too. A sweep that came back flawless everywhere would be
the suspicious result.

⛳ **Try breaking it — and this one is worth doing.** Feed the array with an
*uncrossed* line instead of the crossed one. Front-to-back collapses from
20 dB to **5.7 dB**: the antenna still radiates, still looks converged, and is
no longer a log-periodic. The negative-Z0 crossed-line convention is
load-bearing, and the gate regression-guards exactly that control.

⛳ **A load on an element (v1.15.0).** Every LPDA element is a
transmission-line end, and **Analysis ▸ Lumped Load** works there too: NEC-2
puts the load in series with the element's WIRE, the line connecting across
that segment's gap — so a 50 Ω part on the rear element is a resistor in the
wire, not a termination across the line (that is the line's own `Y1` / `Y2`
shunt admittance; the command warns when you put a load on a line end). On the
fed element, where the source, the line and the load share one segment, the
load is NOT in series with the source, and the run notes say so with the
remedy. User Manual §6k².

**Prove it** — `tests/validation/lpda_nec2.py`, which pins the band impedance
and all three spot-frequency far fields against
`docs/upstream/lpda-carrel-anchors.md`. `tests/validation/lumped_load_nec2.py`
(its section 11b) builds a 7-element LPDA from the same template and predicts
its input impedance with a load on the rear, middle and fed elements by N-port
theory from bare decks, and requires
the wrong rules — the load across the line, ignored, or in series with the
source — to miss.

## 30. Ground-wave coverage at LF/MF, where the ground is the circuit

**Needs:** nothing — the ground-wave engines are pure Python (SciPy for the
spherical one).

⛳ **Why this band is different.** Above VHF you reason about line of sight and
obstacles. At LF/MF the wave is *attached to the ground* and the ground's
conductivity is a circuit element: the same transmitter over sea water and over
dry inland soil are two different antennas.

**Do**
1. **Analysis ▸ Area Coverage Map**.
2. Set the frequency into the **kHz** range, then pick a **Propagation model**:
   *Ground-wave flat earth (LF/MF, P.368, <100 km)* or *Ground-wave spherical
   (ITU-R P.368-10)*.
3. **Compute**.

**You should see** the mixed-path answer bracketed by the two homogeneous ones,
which is the physical sanity check that matters:

| quantity | reference run |
|---|---|
| homogeneous **land** | **20.9 dBµV/m** |
| **Millington mixed path** | **41.5 dBµV/m** |
| homogeneous **sea** | **57.6 dBµV/m** |

A mixed land/sea path must land *between* the two pure cases. If it does not,
the mixing is wrong, and no amount of agreement at the endpoints will tell you.

⛳ **The two engines disagree on purpose, and where they disagree is the
lesson.** Beyond about 212 km the flat-earth model reads **28.0 dBµV/m** while
the spherical P.368-10 reference reads **22.6 dBµV/m** — flat earth is
optimistic because it has no horizon. Inside ~100 km they agree; that is the
flat model's stated validity, and this is what leaving it silently is worth.

⚠ **Below 10 kHz the spherical model hard-stops** rather than extrapolating —
that is P.684's band, not P.368's. A model that answers outside its validity is
worse than one that refuses.

**Prove it** — `tests/validation/lfmf.py`.

## 31. Will my station interfere with theirs? (ITU-R P.452)

**Needs:** the **ITU P.452 digital maps** (`emstudio.coverage.itu_maps.install_p452_maps()`
— they are integral ITU products EMStudio may not redistribute, so you install
them once yourself).

⛳ **What P.452 is for.** It is the *coordination* model: basic transmission
loss between two terrestrial stations, evaluated at a **small percentage of
time**, because interference is a worst-case question. You are not asking "how
does this link usually behave" — you are asking "how good does the path get on
the rare occasions that hurt me".

**Do**
1. **Analysis ▸ Point-to-Point Link Budget**.
2. Set frequency, distance and antenna heights, then under **ITU-R terrestrial
   models** choose **ITU-R P.452-18**.
3. Set the **time percentage** and the **radio zone**, enter TX/RX latitude and
   longitude (they drive the digital-map lookups), and press **Analyze**.

**You should see** a basic transmission loss well above free space, and — this
is the part worth understanding — a loss that *falls* as the time percentage
falls:

| time % | inland | coastal | sea |
|---|---|---|---|
| 50 | 165.67 | 165.67 | 165.68 dB |
| 1 | 142.42 | 137.00 | **131.78 dB** |
| 0.01 | 128.07 | 127.05 | 126.30 dB |

*(2 GHz, 50 km, smooth earth — the run behind this table.)*

⛳ **Read the 50 % row before the others.** The radio zone changes nothing there
(0.01 dB), and changes it by **10.64 dB** at p = 1 %. That is not a bug: the
zone drives the ducting/anomalous term, which is simply not active half the
time. Ducting over **sea** is why a coastal interference path is the one that
bites — the rare hours are the ones that matter, and they are exactly the hours
the 50 % figure hides.

⚠ **Radio-zone codes are not shared between Recommendations** — P.452 numbers
them 1 coastal / 2 inland / 3 sea, P.2001 uses 1 sea / 3 coastal / 4 inland.
EMStudio gives you one human label and maps it. A wrong zone never raises; it
returns a believable loss for the wrong ground.

⚠ **The profile is smooth earth at 0 m AMSL, not your terrain**, and the
readout says so. It is a real member of the official validation set — but a
site answer needs a site profile.

**Prove it** — `tests/validation/p452.py`, which replays **595 official ITU
validation cases** (worst basic-transmission-loss deviation **5.0e-09 dB**) and
checks the wrapper reproduces the reference case to **194.249746 dB** vs the
official 194.24974628. It also confirms the engine refuses 60 GHz, outside
P.452's 0.1–50 GHz validity.

## 32. The whole distribution, not one number (ITU-R P.2001)

**Needs:** the **ITU P.2001 digital maps**
(`emstudio.coverage.itu_maps.install_p2001_maps()`).

⛳ **Why a second terrestrial model.** P.452 answers a worst-case coordination
question. **P.2001 answers a statistical one**: it is a general-purpose model,
30 MHz–50 GHz, valid at *any* time percentage from ~0.00001 % to 99.99999 %, so
it gives you the **distribution** of path loss — fades and enhancements both.
That is what a Monte-Carlo sharing study needs, and it is why the two models
exist side by side rather than one superseding the other.

**Do**
1. **Analysis ▸ Point-to-Point Link Budget**, then **ITU-R P.2001-6**.
2. Sweep the **time percentage** and watch the loss move. That sweep *is* the
   model's output.

**You should see** the same ordering as P.452 but a stronger zone effect, and —
the useful cross-check — near-identical agreement with P.452 at 50 %:

| quantity | reference run |
|---|---|
| P.2001 vs P.452 at p = 50 % | **165.67 dB both** — two independent engines |
| sea − inland at p = 1 % | **−23.06 dB** |
| sea − inland at p = 0.01 % | **−13.92 dB** |

⛳ **Two independently vendored implementations landing on the same 165.67 dB is
worth more than either number alone.** They share no code path.

⚠ **Validity is enforced, not assumed**: 0.03–50 GHz, path length 3–1000 km,
and 0 < Tpc < 100. Ask for Tpc = 0 and it refuses — "never exceeded" is not a
percentage, and a model that quietly returned a number there would be inventing
one.

**Prove it** — `tests/validation/p2001.py`, which replays **4,430 official ITU
validation cases** (worst deviation **1.17e-12 dB**) and reproduces the
reference case to **101.263441 dB** vs the official 101.2634406454913.

## 33. A horn at Ka band — and what "validated to mmWave" is allowed to mean

**Needs:** **openEMS** (binary + python modules). This is the most expensive
run in the book — see the warning at the end before you start it.

⛳ **Why this tutorial exists at all.** For most of this project's life the
highest GATED *radiating* structure was a **2.435 GHz patch**, while
`CAPABILITIES.md` opened by saying the full-wave engines "reach mmWave". Both
sentences were true: Palace really is validated to 57 GHz — on **closed**
structures, waveguide and cavity. Nothing that *radiated* had ever been checked
above 2.435 GHz, because openEMS had no waveguide port and a horn is
waveguide-fed. That port arrived in v1.5.0; this is the first thing built on it.

**Do**
1. **Templates ▸ Ka-band Horn**. It builds the **Mi-Wave 261A-20/599**, a real
   purchasable WR-28 standard gain horn, from the vendor's dimensioned outline
   drawing: aperture **39.88 × 27.94 mm**, axial flare **67.06 mm**, WR-28
   throat, 26.5–40 GHz.
2. **Run Solver.**

**You should see** a forward-pointing beam whose gain sits on the published
curve:

| quantity | gate window | published |
|---|---|---|
| peak gain vs vendor curve | **±0.5 dB** | 18.8 dBi @ 26.5 GHz rising to 21.6 @ 40 |
| main beam | θ < 20° (boresight) | a horn points forwards |
| radiation efficiency | > 90 % | PEC walls in air — nearly all accepted power must radiate |

⚠⚠ **Read what this proves, because it is narrower than "validated at 40 GHz".**
The vendor's curve is smooth and monotonic. A genuinely range-measured standard
gain horn shows **0.1–0.2 dB ripple** from mouth/throat reflections (Bodnar,
NSI-MI); a smooth curve is the fingerprint of the NRL closed-form
*calculation*. So this gate compares EMStudio against **analytic aperture
theory**, not against a measurement. It is not circular — it is not the
solver's own output — but it is weaker than a measured anchor, and you should
say so if you quote it.

⛳ **The analytic reference is itself measurement-anchored, one step removed.**
NIST measured a pyramidal standard gain horn at **118.75 GHz** by three-antenna
extrapolation: **15.47 ± 0.5 dB measured against 15.40 dB predicted** — they
agree to **0.07 dB**. So the prediction is known to track reality deep into
mmWave. What this gate tests is whether *our solver* reproduces the prediction.

⚠ **Why ±0.5 dB and not tighter.** IEEE Std 149-1979 puts the NRL closed form
at ±0.25–0.5 dB, and a seven-laboratory X-band intercomparison shows 0.2 dB
spread between labs *on real measurements*. Tightening the window would be
gating against aperture theory's own uncertainty and calling the result solver
accuracy.

⛳ **Try breaking it, and this one teaches something.** EMStudio's own
`gain_from_aperture` reports **18.54 dBi** at 30 GHz for this aperture, against
the vendor's **19.7**. That is not a bug: it uses the *optimum-horn* aperture
efficiency of 0.51, which is a **design rule for choosing a flare**, not a
predictor for a horn someone else already designed. The full Balanis
Fresnel-integral form gives 19.88 for these exact dimensions — 0.18 dB from the
vendor. **An efficiency factor that is right for synthesis can be wrong for
analysis**, and the difference here is 1.2 dB.

⚠ **Name the part, never "a 20 dB horn".** Two vendors' nominal 20 dB WR-28
standard gain horns have materially different apertures — Mi-Wave 39.9 × 27.9 mm
versus Pasternack 35.1 × 25.7 mm. And do **not** re-source this anchor from
Eravant or Anteral: their datasheets state outright that the gain and pattern
data are *simulated*, which would make the whole exercise circular.

⚠ **Cost.** λ is 7.5 mm at 40 GHz, so a λ/20 grid is 0.375 mm across a domain
holding the horn plus radiating padding. Expect a long run. This is a SOLVER-
tier gate and is deliberately **not** in the fast battery.

**Prove it** — `tests/validation/horn_openems.py`.

## 34. A 5G sub-6 patch, designed into band n78

**Needs:** **openEMS** — the same install as tutorial 3: one click on Windows
since v1.8.0, a source build on Linux, Homebrew on macOS.

⛳ **Why this one exists.** Tutorial 3 puts a patch at 2.4 GHz. This puts the
*same patch, on the same board* at **3.5 GHz**, the centre of **5G NR band n78
(3300–3800 MHz)** — the band people actually ask about. Holding the substrate
fixed is the whole design of the exercise: frequency is the only thing that
changes between the two documents, so anything different in the answer is
caused by frequency and nothing else.

**Do**
1. Open `examples/patch_n78_3p5GHz.FCStd`. It is synthesised at 3.5 GHz on the
   same 1.524 mm RO4003-class board (εr 3.38) as tutorial 3: **W 28.94 mm,
   L 22.78 mm**, inset feed **3.16 mm** off centre.
2. **Run Solver.** A real FDTD run — the reference box takes about **9 s**,
   but quote your own: this is a band, not a stopwatch reading.

**You should see** a patch that lands in band and matches only moderately:

| quantity | gate window | reference run |
|---|---|---|
| resonance | **3.325–3.675 GHz** (the TL model's ±5 %), and inside n78 | **3.4020 GHz** |
| best match | **< −10 dB** | **−10.6 dB** |
| peak gain | **4.5–9.5 dBi**, boresight | **6.84 dBi at θ = 0°** |
| −10 dB bandwidth | **narrower than n78's 500 MHz** | **14.0 MHz** (0.41 %), 3.395–3.409 GHz |

(The reference run is v1.18.0's, with Auto-Fine Mesh on as the shipped example
has it: 79,866 cells. On the v1.17.0 grid, 52,245 cells, the same model read
3.3950 GHz, −10.7 dB, 6.86 dBi and 21.0 MHz — the sweep steps 7 MHz, so the
bandwidth moves a whole step at a time.)

⛳ **The first row is the useful one, and it is a statement about the
*designer*, not the solver.** The synthesiser states its resonance accuracy as
±5 %. At a 3.5 GHz design that window is **3.325–3.675 GHz**, and n78 runs
**3.300–3.800 GHz** — so the model's *entire stated error* fits inside the
band. You can size an n78 patch analytically, with no solver installed at all,
and be in band even at the worst case of the model's own admitted uncertainty.
The gate asserts that relationship between the two windows rather than trusting
this sentence.

⚠ **But only near the middle of the band, and here is the edge.** That
containment holds for design frequencies between **3.4737 and 3.6190 GHz**
— outside those, part of the ±5 % window pokes out of n78 and the guarantee is
gone. Design at 3.4 GHz and the model's worst case is 3.23 GHz, below the band.
The gate prints this interval so you can re-derive it instead of believing it.

⚠⚠ **It matches to −10.6 dB, not −29 dB, and the reason is worth the
tutorial.** Tutorial 3's patch reaches **−29.95 dB**. This one reaches
**−10.6 dB** — same solver, same board, same mesh rules. The difference is the
**feed**. Tutorial 3 solves openEMS's *hand-dimensioned* tutorial geometry;
this one is placed by our transmission-line synthesiser, whose own warning list
says the two-slot edge resistance behind it is *"only order-of-magnitude
accurate — seed for openEMS/measurement, not fabrication-ready"*.

⛳ **And the error is a constant, not a frequency problem — which is the part
you can act on.** Run the identical synthesis at 2.4 GHz
(`patch_auto_openems`): it matches to **−10.70 dB** against **−10.57 dB**
here, the same depth to about a tenth of a dB, with the same ≈ −3 % resonance
offset (−2.4 % there, −2.8 % here). That is not coincidence: the
edge resistance the feed placement is derived from barely moves between the two
designs — **282.25 Ω at 2.4 GHz against 280.79 Ω at 3.5 GHz**, 0.5 % apart — so
the synthesiser commits the *same proportional* feed error at both. Read it as
a division of labour: the tool puts your patch on the right **frequency**, and
leaves the **feed** for you to tune. Nudging the inset and re-running is the
fastest way to see it move.

⚠ **One patch is a channel in n78, not the band. Say this out loud to
anyone who asks for "an n78 antenna".** 21 MHz of −10 dB bandwidth against the
band's 500 MHz is about **4 %** of it. That is not a meshing failure — it is
what 1.524 mm of substrate is worth at 3.5 GHz, where the board is only
**0.018 λ₀** thick, and a thin board makes a high-Q patch. Covering n78 needs a
thicker or lower-εr substrate, a stacked or slotted patch, or an array — **none
of which this template builds.** The gate asserts the bandwidth stays below
500 MHz precisely so that this paragraph cannot quietly become false.

⛳ **Try breaking it.** Re-run the Element Designer at 3.5 GHz with the
substrate height dropped to **0.8 mm**: the patch barely changes size, and the
bandwidth roughly halves. Thickness buys bandwidth, and almost nothing else
does on a single patch — which is why every real sub-6 element is more
complicated than this one.

**Prove it** — `tests/validation/patch_n78_openems.py`, with
`tests/validation/patch_auto_openems.py` as its companion: that is the 2.4 GHz
run the constant-feed-error comparison above rests on, and the two gates share
their windows deliberately so they can be read side by side.

⚠ **What this does NOT prove, stated as plainly as the rest.** There is no
published *measured* n78 patch behind these numbers. Tutorial 3 reproduces the
openEMS project's own published tutorial geometry, and tutorial 33 compares
against a vendor's published gain curve; both reach outside this project for
their reference. This one does not: it checks our full-wave solver against our
own analytic synthesis — a consistency check between two independent models,
which is real evidence and is *weaker* than a measured anchor. The published
n78 designs in the literature are slotted, L-shaped or stacked patches this
template cannot build, so anchoring to one would have meant comparing a
different antenna and calling it agreement.

**Design your own:** **EMStudio ▸ Tools ▸ Element Designer**, family
**Patch** — it asks for frequency, dielectric constant, substrate height and a
target feed impedance, works the dimensions out from the same model, and drops
a ready-to-run analysis into your document.


## 35. The antenna in everything: a printed inverted-F

**Needs:** **openEMS**. Same install as tutorials 3 and 34.

⛳ **Why this one matters more than it looks.** A printed inverted-F is the
antenna in your router, your laptop lid, your doorbell and your earbuds. It is a
trace in the corner of a PCB with the ground plane cut away underneath it — one
copper layer, no extra parts — which is exactly why it is everywhere. It is also
the only entry here whose geometry is **not ours**: it rebuilds openEMS's own
published example, so the reference comes from outside this project.

**Do**
1. Open `examples/ifa_2p45GHz.FCStd`. It is
   `openEMS/matlab/examples/antennas/inverted_f.m` — (C) 2013 Stefan Mahr,
   shipped with openEMS — rebuilt dimension for dimension: an 80 × 80 × 1.5 mm
   εr 4.3 board, a **22.5 mm** radiator held **8 mm** off the ground edge by a
   short-circuit stub, fed **4 mm** along from that short.
2. **Run Solver.** About **30 s** on the reference box — longer than the patch,
   for the reason in the warning below.

**You should see** a well-matched, genuinely wideband element:

| quantity | gate window | reference run |
|---|---|---|
| resonance | within **±5 %** of the quarter-wave rule's 2.4573 GHz | **2.4229 GHz** (−1.4 %) |
| feed-point impedance | **30–80 Ω** real, **\|X\| < 15 Ω** | **53.49 + 1.49j Ω** |
| best match | **< −10 dB** | **−28.7 dB** |
| −10 dB bandwidth | **covers all of 2.400–2.4835 GHz** | **216 MHz** (8.92 %), 2.320–2.536 GHz |
| peak gain | **0–6 dBi** | **3.70 dBi at θ = 90°** |

(Reference run on v1.14.0. Until v1.14.0 the same file read 2.3934 GHz
(−2.6 %), 54.76 + 1.40j Ω, −26.5 dB and 211 MHz: the grid lines nearest the
port's ends sat 0.016 mm off the edges of the gap, so the port did not span
exactly the drawn 0.5 mm. v1.14.0 puts each end of a lumped port exactly on
a grid line. openEMS also wobbles a little between identical runs — it
decides when to stop on a wall-clock cadence — so expect the best match to
move by a few tenths of a dB.)

⛳ **The number to compare with tutorial 34.** That n78 patch managed **21 MHz**
of −10 dB bandwidth. This managed **216 MHz** — ten times as much, from a
cheaper structure on a worse board. That single comparison is most of the reason
consumer hardware uses an inverted-F and not a patch: a patch is a high-Q
resonator over a ground plane, while an IFA is a bent quarter-wave monopole
working against one, and the monopole wins on bandwidth by a mile. The gate
asserts this one covers the **whole** 2.4 GHz ISM band, which is the property
the part is actually bought for.

⛳ **Where the frequency comes from, and you can do it in your head.** An IFA
resonates when the conductor path from the short to the open end is a quarter
wave. Here that path is the stub plus the radiator: **8 + 22.5 = 30.5 mm**, and
a free-space quarter wave at 2.45 GHz is **30.59 mm**. The published reference
sits **0.30 %** from that rule — and neither was fitted to the other. Full-wave
then puts the real resonance at 2.4229 GHz, **−1.4 %** below the rule, inside
its stated ±5 %.

⚠ Why *free-space* λ on an εr 4.3 board: the ground plane is **cut away**
beneath the element, so the trace is not a microstrip line and is very nearly
air-loaded. Run the ground the full length of the board instead and you do not
get a detuned antenna — you get no antenna, because the element is shorted flat
to the plane.

⚠⚠ **The trap, and it is the most instructive thing in this file.** Until
v1.14.0, at EMStudio's default mesh this antenna solved as a **short circuit**
— **Zin = 0.05 + 9.52j Ω**, S11 **−0.02 dB**, accepting essentially no power —
and it *still reported a dip at 2.4524 GHz*, which is the **right frequency**.
The conductor path sets the resonance whether or not the port is connected, so
a coarse run looked like a working antenna that merely matched badly. It was
not. It was not an antenna at all.

The features here are millimetres — a **0.5 mm** port gap, a **1 mm** feed trace
— against a default λ/20 grid of about 4 mm. Since v1.14.0 each end of a
lumped port is a grid line at every mesh, which puts lines on both edges of
that gap, and the default mesh now feeds it. The example still ships
`MeshResolution = 60`. Measured on v1.14.0, one run each, at the default
`MaxTimesteps` of 30000 unless the row says otherwise:

| mesh | Zin | S11 | dip | verdict |
|---|---|---|---|---|
| 20 | 46.1 − 0.4j | −27.7 dB | 2.4966 GHz (+1.6 %) | fed (a short before v1.14.0) |
| 30 | 98.8 + 50.5j | −7.0 dB | 2.5556 GHz (+4.0 %) | **wrong — cut off at its timestep limit** |
| 30, `MaxTimesteps` 200000 | 49.1 − 0.8j | −38.6 dB | 2.4524 GHz (−0.2 %) | the same mesh, run to the end (74 s) |
| 40 | 49.3 + 0.4j | −41.4 dB | 2.4573 GHz (0.0 %) | converged |
| **60** | **53.5 + 1.5j** | **−28.7 dB** | **2.4229 GHz (−1.4 %)** | **shipped** |
| **60, Auto-Fine Mesh on (v1.18.0)** | **52.7 + 0.5j** | **−31.3 dB** | **2.4377 GHz (−0.8 %)** | **what the shipped example and the template give since v1.18.0** (62 s against 26 s; 1.47 M cells against 0.66 M) |
| 100 | 53.4 + 2.1j | −28.3 dB | 2.4278 GHz (−1.2 %) | 156 s, no better |

⚠ **The trap moved; it did not go away.** At mesh 30 the dip sits **+4.0 %**
from the rule — *inside* the gate's ±5 % window — while Zin is 98.8 + 50.5j and
S11 only −7 dB. That run used all 30,000 of its timesteps before the fields
died away, so its S-parameters come from a truncated signal. Since v1.14.0 the
Results dialog says so, in amber under the summary line: *"openEMS stopped at
its timestep limit … Raise MaxTimesteps and re-run."* Do what it says and the
same mesh gives 49.1 − 0.8j at 2.4524 GHz.

⛳ **The lesson generalises past this antenna: a resonance check cannot tell a
working feed from a broken one.** That is why the gate asserts the
**feed-point impedance** and not only the dip — Zin is the quantity that tells
a working antenna from a shorted or truncated one, and it is the one that
catches both. If you take one habit from this file, take that one — and read
the amber lines.

⛳ **Try breaking it.** Set `MeshResolution` to 30 and re-run. The dip stays
within ±5 % of the rule while Zin goes to about 99 + 51j and the amber
timestep warning appears. Raise the openEMS solver's `MaxTimesteps` to 200000
and run again: the warning goes and Zin comes back to about 49 Ω. Then put both
back.

**Prove it** — `tests/validation/ifa_openems.py`, which rebuilds the published
geometry and asserts every row of the table above, and
`tests/validation/element_designer.py`, whose `gate_ifa` pins the quarter-wave
rule against the reference without needing a solver at all.

**Design your own:** **EMStudio ▸ Tools ▸ Element Designer**, family
**Inverted-F, printed** — give it a frequency, a board and (optionally) a stub
height fixed by your keep-out, and it sizes the quarter-wave path, scales the
widths and feed from the published reference, and drops a ready-to-run analysis
into your document with the fine mesh already set. Ask it for 2.45 GHz on a
1.5 mm εr 4.3 board and it hands you back the reference's own 8 mm stub and
22.5 mm radiator, which is the cheapest way to satisfy yourself the page is
driving the same engine this tutorial does.

⚠ **What this does NOT prove.** The geometry is external and published, which is
more than tutorial 34 can say — but the *numbers* are not: openEMS's example
publishes no expected resonance, S11 or gain, only its title. So this is our
chain solving somebody else's antenna, checked against a physical rule, and it
is **not** a comparison against a measurement. And it is an **element** on an
80 × 80 mm board: on a real handset the chassis radiates too, so board size is
part of the answer, not a container for it.


## 36. A PIFA, checked against hardware someone actually measured

**Needs:** **openEMS**. Same install as tutorials 3, 34 and 35.

⭐ **Why this entry is the most important one in the file.** Every other
radiating check here compares against something *computed*. Tutorial 3
reproduces openEMS's own tutorial geometry. Tutorial 33's horn compares against
a vendor's **analytic** gain curve, and says so. Tutorial 34's n78 patch checks
our solver against our own synthesis. Tutorial 35's inverted-F rebuilds a
published geometry whose author never published any numbers.

This one is checked against a **real antenna, measured in an anechoic chamber**,
and it is the first radiating anchor in this project that can say that.

**Do**
1. Open `examples/pifa_1p9GHz.FCStd`. It is the published geometry: a
   **20 × 20 mm** top plate, **10 mm** above an **80 × 80 mm** ground on air,
   shorted along **5 mm** of one edge — and the short sits **at the corner of
   that edge**, which turns out to matter enormously.
2. **Run Solver.** About **30 s**.

**You should see** a resonance that lands on the measured one:

| quantity | gate window | reference run |
|---|---|---|
| resonance | within **±3 %** of the **measured 1.892 GHz** | **1.8962 GHz** (**+0.22 %**) |
| feed-point impedance | **25–60 Ω** real, **\|X\| < 20 Ω** | **38.6 − 8.3j Ω** |
| best match | **< −10 dB** | **−16.0 dB** |
| peak gain | **0–5 dBi** | **2.31 dBi** |
| −10 dB bandwidth | reported | **82.4 MHz** (4.35 %) |

The published measurement is **1.892 GHz** on this 80 mm ground — and
**1.886 GHz** on a 100 mm one. Those two numbers, six megahertz apart from
nothing but a bigger ground plane, are the whole argument for the warning at the
end of this entry.

⚠⚠ **The 7.6 % that no equation could see, and this is the lesson.** The
standard closed-form PIFA design equations take the plate length, the plate
width, the height and the shorting-plate *width*. They contain **no term for
where along the edge the short sits**. So they cannot distinguish these two
antennas — and full-wave can:

| shorting plate | solved resonance | vs measured |
|---|---|---|
| **at the edge** (what ships) | **1.8930 GHz** | **+0.05 %** |
| centred on the same edge | 2.0370 GHz | **+7.66 %** |

The equation returns **1873.7 MHz for both**. Build the plate to exactly the
right dimensions, put the short in the middle instead of the corner, and you are
wrong by more than the formula's own stated accuracy — with nothing analytic to
warn you. ⛳ **Generalise it: a closed form is blind to the parameters it has no
symbol for, and those parameters do not stop mattering.** When an analytic model
and a full-wave solve disagree by more than the model admits to, suspect a
geometric degree of freedom the model does not contain before you suspect the
solver. That is how this one was found.

⛳ **The closed form is still worth having, and here is its honest score.** It
predicts **1873.7 MHz** against the measured 1892 — **−0.97 %** — and against
the same paper's method-of-moments simulation, **−5.4 %**. It is *closer to the
measured hardware than to the simulation*, which is the right way round for a
formula meant to design real antennas. **Prove it** below runs that check with
no solver at all.

⚠ **Not the inverted-F's mesh trap — these two antennas fail differently.**
Tutorial 35 warns that at a coarse grid its antenna solved as a dead short
(before v1.14.0) and can still come back truncated. This one does not: its
smallest features are 5 mm and 10 mm, so even the default grid gives a real
match. Every grid from λ/20 to λ/90 lands within **1.3 %** of the
measurement. Do not carry that warning across without checking which failure
you actually have.

⛳ **Try breaking it.** Move the shorting plate to the middle of its edge and
re-run. Watch 7.6 % appear out of a geometry the design equations call
identical.

**Prove it** — `tests/validation/pifa_openems.py` asserts every row above
against the measurement, and is mutation-proven: centring the short fires it and
the failure message names the cause. `tests/validation/element_designer.py`'s
`gate_pifa` checks the closed form against the published measurements and
simulation with no solver at all, and pins the fact that the simplified form
often quoted online is three times worse.

**Design your own:** **EMStudio ▸ Tools ▸ Element Designer**, family **PIFA** —
frequency, plate height, plate aspect L1/L2 and the shorting-plate width as a
fraction of L1. It shows you both limiting branches of the interpolation
alongside the answer, so you can see the design move between the quarter-wave
short-circuited patch at one end and the shorting-pin case at the other. It
places the short **at the plate edge**, for the reason above. Ask it for
1.892 GHz with the height pinned at 10 mm and it returns the published anchor's
own 20 × 20 mm plate.

⚠ **What this does NOT prove.** One measured geometry is one point, not a
validated envelope. And this is an **element** on an 80 mm ground: published
data for this very antenna shows **+18.3 %** resonance shift, a **2.4 : 1**
bandwidth spread and **3.7 dB** of gain spread as the ground shrinks toward
0.156 λ. On a handset the chassis *is* the ground plane, so a PIFA number
quoted without a ground-plane size attached is not a number about a phone.
Finite-chassis modelling is not something this project does yet.


## 37. Reading a Smith chart — the one plot that answers "what do I add?"

**Needs:** nothing extra. Any solved one-port already has everything the chart
draws; NEC2 is the quickest way to get one (tutorial 1).

⭐ **Why this tutorial exists.** The other plots tell you *whether* a match is
bad. The Smith chart tells you *what to do about it*, and it is the only plot
here that does. That is why it survived the slide rule, the calculator and the
network analyser: it is a nomogram for a calculation you would otherwise do by
hand every time.

### What the chart actually is

It is the impedance plane, folded onto a disc. Take your impedance, normalise it
by the port's reference impedance, and apply one map:

```
z = Z / Z0                         (e.g. 73 + j43 Ω on a 50 Ω port -> 1.46 + j0.85)
Γ = (z - 1) / (z + 1)              the reflection coefficient
```

Every point of the infinite right half-plane (every passive impedance) lands
somewhere inside the unit circle. The map is conformal, which is the whole
trick: the straight constant-R and constant-X lines of the impedance plane come
out as **circles**, and circles are drawable.

* **Centre** = Γ 0 = a perfect match. Not "50 Ω" — *matched to this port*.
* **Right edge** = Γ +1 = open circuit. **Left edge** = Γ −1 = short circuit.
* **The rim** = |Γ| 1 = a pure reactance, reflecting everything.
* **Upper half** = inductive (+jX). **Lower half** = capacitive (−jX).
* **Distance from the centre** = |Γ|, and therefore VSWR and return loss. The
  dotted rings are drawn at VSWR 2, 1.5 and 1.2 so you can see at a glance
  which one your locus fits inside.

**Do**

1. Solve any one-port — tutorial 1's dipole is fine — and open **Show Results**.
2. Open the **Smith** tab, next to S-Parameters, VSWR and Impedance.
3. Read the title bar first. It states the reference impedance the chart is
   normalised to, then the best-match frequency and its Z, VSWR and return loss.
4. Follow the locus from the ○ (sweep start) to the □ (sweep end). The ★ is the
   best match.

**You should see**

A curve that starts somewhere near the rim, sweeps in toward the centre, and
leaves again — the signature of a resonance. Where it comes closest to the
centre is the ★, and it is the same frequency the S-Parameters tab dips at, and
the same frequency the VSWR tab bottoms out at. Three tabs, one fact.

**How to read it for an ACTION — the part worth learning**

The chart's real use is that it converts "my antenna is 73 + j43 Ω" into "add
this component". Two rules cover most of it:

* **Which half tells you the sign of what to cancel.** Locus in the upper half
  means the load is inductive, so it wants series capacitance — or a shorter
  radiator. Lower half means capacitive, so it wants series inductance, or more
  length. This is why a dipole that is slightly long sits above the axis and one
  slightly short sits below.
* **Crossing the real axis is resonance, not a match.** A locus that crosses the
  horizontal line has zero reactance there — but it is only *matched* if it
  crosses **at the centre**. Crossing far to the left is a resonant antenna with
  a low resistance (a short monopole); crossing far to the right is a resonant
  antenna with a high one. The distance along the axis is what a transformer or
  a quarter-wave section fixes; the height above or below it is what a series or
  shunt reactance fixes. ⚠ Confusing "resonant" with "matched" is the single
  most common misreading of this chart, and every one of those cases plots
  differently while looking equally "on tune" on the S11 dip.

⚠⚠ **The chart is normalised, so a chart without its Z0 is half a number.** The
centre is *your port*, not 50 Ω. On a 75 Ω video port or a 100 Ω differential
pair, the identical locus means something completely different — which is why
this tab prints the reference impedance in its title instead of assuming.

⛳ **Return loss vs S11 — a sign, not a disagreement.** The Smith tab reports
return loss as a **positive** dB number (8.6 dB), and the S-Parameters tab plots
S11 as a **negative** one (−8.6 dB). Both conventions are standard and they are
the same measurement; the gate below pins them to be exact negations of each
other so the two tabs can never drift apart.

**Prove it**

`tests/validation/smith.py` — pure python3, no solver needed. It checks the map
against the three landmarks every RF engineer knows (matched → centre, short →
−1, open → +1), that a pure reactance lands exactly on the rim, and that the
read-outs agree with the tabs the product already had: the chart's VSWR equals
`SweepResult.vswr()` to 1e-12, and its return loss is the exact negation of
`s11_db()`.

⚠ The load-bearing checks in that gate are deliberately **not** identities. Most
statements about a Smith chart are true by construction, and a check that cannot
fail is worse than no check — so the circle geometry is verified by sampling
thousands of real impedances, mapping each one through Γ, and confirming the
images land on the circle the closed form independently predicts. Mutation-
proven four ways: a sign error in the map, a wrong circle radius, a flipped
return-loss convention and a drifted VSWR clip all turn it red, and the wrong
radius is caught by *only* that cross-check.


# Coverage — the standing order is met

> ✅ **Tutorials are available for every capability a user can reach.** Every
> solver and every capability EMStudio ships a click-path for is covered, and
> the five Pro ones carry public stubs giving what they do and the number they
> measured, with the walkthrough Pro-side. *"There is nothing showing how to
> use EMStudio"* is now factually unavailable — which was the entire point.
> ⚠ One v1.10.0 capability is deliberately uncovered: Palace's far field and
> the radiating domain that feeds it are reachable from the API and their
> gates, not from a menu, so there is nothing yet to walk a user through. It
> earns a tutorial the day it earns a Templates entry.
> ⚠ Lumped loads on **openEMS** (v1.15.0) are covered in words only: tutorial
> 38 says how they differ from NEC-2's and points at the manual and the gate
> (`lumped_load_openems`), but no shipped example has the gap a load is drawn
> across, so there is no gated number a user can reproduce yet. It earns its
> own tutorial the day such an example ships.

⚠ **Do not quote a tutorial COUNT in prose anywhere** — not in a post, not in a
README, not here. It goes stale the day the next one lands, and it already has:
a reply drafted on 2026-08-20 said "five" on the day the sixth shipped, in a
post whose whole argument was that this project's claims are checkable.
`tests/validation/tutorials_doc.py` fails the battery if one comes back.

**The numbering is stable and is the project's master list** — a tutorial keeps
its number everywhere it is referred to, so #12 is the cavity eigenmode one
wherever you see it cited.

🔒 marks a **Pro** capability. ⚠ Their stubs are held to a machine-checked
contract: what it does, what it measured, the free alternative with the tier
stated plainly, and its gate — and **no *Do* or *You should see* section**, so
a helpful edit cannot quietly turn a teaser into the paid walkthrough.

⛳ **Every entry now ends in a gated number — #23 was the last without one.**
Installing a backend has no measurable output, so the fix was to gate the
**readout** instead: the version each backend reports in the Solver Setup
table. ⚠ Looking for that anchor is what found the defects behind it, including
an Elmer "version" that carried a run timestamp and so changed every time the
user pressed Re-detect. **A capability with no anchor is a finding about the
capability** — and acting on the finding, rather than writing around it, is
what produced both a number and four fixes.

⛳ **What is still weaker than the rest, said plainly:** #10's Churchill rung is
a correlation rather than the exact conduction bound its first rung uses, and
#11's mesh-independent value is an extrapolation from three grids rather than a
single measurement — which no single run could be. Both say so in place.

## Notes for whoever writes the rest

⛳ **Do not write a tutorial without a number and a gate.** If a feature has no
gate that pins a user-visible figure, that is a finding about the feature, not
a reason to write vaguer prose.

⛳ **Quote the gate window, not the reference run alone.** A tutorial that says
"you will see 2.13 dBi" is wrong for everyone whose mesh differs. Say the
window and put the reference inside it.

⛳ **Name what does not work yet.** #3 names exactly which platforms have a
one-click openEMS install and which do not. A limitation the reader finds
themselves costs far more than one you volunteered — but so does a limitation
you volunteered and then never withdrew: that line claimed "no one-click path
on any platform" for three releases after Windows got one.

⛳ **Order by install burden.** Every tutorial that needs nothing installed
should come before every tutorial that needs a backend.

⛳ **Gate files are named after the PHYSICS, not the capability — search by
content before concluding one is missing.** There is no `link_budget.py`, and
it is easy to conclude the Link Budget tool is ungated; the anchors it needs
(Friis FSPL, ITU-R P.526 knife-edge, the two-ray d⁴ law, the ITU field-strength
relation) are all in `propagation.py`, measured and green. Likewise litz has no
`litz.py` — it lives in `cable.py` and `thermal.py`. ⚠ *"No gate exists"* is a
FINDING about a capability and it changes what a tutorial may claim, so it must
be established by grepping the gate bodies, not by looking for a filename.
