# EMStudio User Manual

**Version 0.3 — 2026-07-05**

> ⚠️ **Disclaimer:** every number, plot, report, and spec EMStudio produces is an
> engineering **estimate** that can be wrong. Independently verify all results
> (measurement, prototyping, qualified engineering review) before manufacture,
> purchase, deployment, or any other reliance. Provided AS IS with no warranty;
> the authors and the AJJ³ project accept no liability for damage, injury,
> interference, or loss of any kind. Regulatory and RF-safety compliance is the
> user's sole responsibility. Full text: [DISCLAIMER](../DISCLAIMER.md).

EMStudio is a FreeCAD workbench for RF / electromagnetic analysis and simulation. Its
goal: make antenna, RF, and wire/cable engineering **as simple as possible** — real-world
calculations, professional tools and visualization, with minimal effort and minimal
prerequisite theory — and produce results you can hand to a build house: specs, BOMs,
plots, and exportable data.

Everything in this manual has an automated validation test behind it; the numbers shown
are real results from those tests, not illustrations.

---

## 1. Installation

1. Install FreeCAD 0.21 or newer (1.1 or 26.3 recommended; 26.3 is the
   release after 1.1 — FreeCAD now numbers releases by year and month).
2. Install EMStudio through the FreeCAD **Add-on Manager** (Tools → Addon Manager →
   search "EMStudio" → Install). To install manually instead:
   ```bash
   git clone https://github.com/king-aj3/EMStudioFree.git \
     ~/.local/share/FreeCAD/Mod/EMStudio        # FreeCAD <= 1.0
   git clone https://github.com/king-aj3/EMStudioFree.git \
     ~/.local/share/FreeCAD/v1-1/Mod/EMStudio   # FreeCAD 1.1
   git clone https://github.com/king-aj3/EMStudioFree.git \
     ~/.local/share/FreeCAD/v26-3/Mod/EMStudio  # FreeCAD 26.3
   ```
   (FreeCAD ≥ 1.1 uses version-suffixed directories — install into the one for
   each FreeCAD you use. On Windows the folders are under `%APPDATA%\FreeCAD\`,
   and FreeCAD 26.3 keeps using `v1-1` there until a `v26-3` folder exists.
   Install into **one** Mod directory per FreeCAD version: two copies both put a
   package named `emstudio` on `sys.path`, and which one loads is not the order
   you would guess.)
3. Restart FreeCAD and pick **EMStudio** from the workbench dropdown.
4. Click **Detect / Install Solvers** (the wizard also offers itself automatically
   the first time you activate the workbench with solvers missing). It shows what
   was found, gives you **one copy-paste `sudo apt` line** for everything apt can
   provide (EMStudio never runs sudo itself), and **builds the from-source
   backends for you** — openEMS, FastHenry, Palace — with the compiler output
   streaming live in the dialog and no sudo needed. Build prerequisites are
   checked *before* compiling, so a missing library stops you up front with the
   exact package name, not 40 minutes into a build.

   | Solver | Used for | Install |
   |---|---|---|
   | NEC2 (`nec2c`) | wire antennas (instant) | in the apt one-liner |
   | Gmsh + Elmer | induction heating, WPT coupling (FEM) | apt one-liner (Elmer via CSC PPA) |
   | openEMS | 3-D antennas, S-parameters, patterns | wizard **Build…** button (~15–60 min) |
   | FastHenry | wire/litz bundle impedance | wizard **Build…** button (~1 min) |
   | Palace | Phase-4 full-wave FEM | wizard **Build…** button (~30–90 min) |
   | OpenFOAM (ESI) | CFD conjugate heat / enclosure airflow (add-on) | two shown commands (OpenCFD's repo + `openfoam2512-default`); macOS: `brew install gerlero/openfoam/openfoam`; Windows: **Install…** button — native ESI build (no admin), WSL2 fallback |

   OpenFOAM is the one backend where *which build* matters: EMStudio needs the
   **ESI (openfoam.com)** flavour, and it health-checks a found install by
   actually running it — Ubuntu's own `openfoam` archive package looks fine
   and then aborts on any function object, and Solver Setup will tell you
   exactly that rather than showing a bare MISSING.

   **Installed somewhere EMStudio does not look?** (v1.15.0) Each row says
   where its solver was found — *found via* your saved path, an
   `EMSTUDIO_<KEY>` environment variable, `PATH`, or a standard folder (for
   openEMS: `~/opt/openEMS/bin`, then `/opt/openEMS/bin` on Linux and macOS) —
   and every row except OpenFOAM on Windows has **Browse…** and **Clear**.
   Browse… to the program itself (for example
   `/usr/local/openEMS-custom/bin/openEMS`, not the folder): EMStudio runs it the
   way Detect does and saves it only if it is that solver; anything else is
   refused with the reason, and nothing is saved. Its file name must be one
   Detect looks for (`openEMS`, `nec2c`, `ElmerSolver`, …) — a renamed copy can
   still be set with the `EMSTUDIO_<KEY>` variable — and a copy inside FreeCAD's
   AppImage is refused (that folder changes every launch). A saved path is used
   before the variable and PATH, for every solver including OpenFOAM.
   **Clear** forgets it and searches again; a saved path that has moved or been
   deleted is named on its row. Elmer's row also says where **ElmerGrid** comes
   from — Elmer's mesh converter, which every Elmer run starts before
   ElmerSolver. It has no row of its own: a run takes the one beside the
   ElmerSolver in use, else the first on `PATH`, and the row says which ("·
   ElmerGrid beside it", or "runs use …/ElmerGrid (on PATH)"), or warns first
   when there is none. So if you Browse… to an ElmerSolver, pick one with
   ElmerGrid in the same folder. openEMS also needs the **Python that has its
   modules**: it has its own row under openEMS, is found in a `venv` beside the
   program (`update_openEMS.sh <prefix> --python` makes `<prefix>/venv` when no
   other venv is active during the build; with one active, the modules go into
   that venv instead), and can be set with its own Browse… — checked by
   importing numpy, CSXCAD and openEMS the way a run does. On Windows a python
   kept anywhere but a venv inside the openEMS folder also needs
   `EMSTUDIO_OPENEMS_DLL_DIR` set to the folder holding `CSXCAD.dll`.
   A saved python beats `EMSTUDIO_OPENEMS_PYTHON`, as on every row. For OpenFOAM, Browse…
   takes the install's `etc/bashrc` on Linux and macOS and saves it only if
   OpenFOAM's own check passes (ESI fork, the required tools, a working function
   object), because a saved bashrc replaces the search; on Windows OpenFOAM has
   no path field — it is found where its installer put it.

You can start with only NEC2 installed — the dipole tutorial needs nothing else.

---

### openEMS on macOS

There is no Homebrew formula for openEMS, so it is a source build — a short
one. **Setup ▸ Detect / Install Solvers ▸ Build…** on the openEMS row runs it
for you: no `sudo`, everything under `~/opt/openEMS`, which is where EMStudio
looks. Measured on an Apple-silicon Mac (macOS 26, openEMS v0.37.0-137,
2026-12-27; an Intel Mac is untested): **110 seconds** from nothing to a
detected openEMS.

Before pressing Build…, the row must show its prerequisites present:

```bash
xcode-select --install          # once, if the command-line tools are missing
brew install cmake git hdf5 boost python@3.12
```

Build… then runs the five steps below. They are also the commands to type if
you would rather do it by hand:

```bash
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
P=$HOME/opt/openEMS; mkdir -p $P/lib $P/include ~/opt/src-dl/tinyxml
cd ~/opt/src-dl/tinyxml

# 1. TinyXML v1 is not in homebrew-core (only version 2, a different API)
curl -fsSL -o tinyxml_2_6_2.tar.gz \
  https://downloads.sourceforge.net/project/tinyxml/tinyxml/2.6.2/tinyxml_2_6_2.tar.gz
echo '15bdfdcec58a7da30adc87ac2b078e4417dbe5392f3afb719f9ba6d062645593  tinyxml_2_6_2.tar.gz' \
  | shasum -a 256 -c -
tar -xzf tinyxml_2_6_2.tar.gz && cd tinyxml
clang++ -O2 -fPIC -DTIXML_USE_STL -dynamiclib \
  -install_name $P/lib/libtinyxml.dylib \
  -current_version 2.6.2 -compatibility_version 2.6.0 \
  -o $P/lib/libtinyxml.dylib tinyxml.cpp tinyxmlparser.cpp tinyxmlerror.cpp
(echo '#ifndef TIXML_USE_STL'; echo '#define TIXML_USE_STL'; echo '#endif'; \
  cat tinyxml.h) > $P/include/tinyxml.h

# 2. the Python that will hold openEMS's modules, beside the program
python3.12 -m venv $P/venv
$P/venv/bin/pip install --upgrade pip
$P/venv/bin/pip install cython numpy h5py setuptools matplotlib

# 3-5. clone, build with the viewer off, build the Python modules
git clone --recursive https://github.com/thliebig/openEMS-Project.git ~/opt/openEMS-Project
source $P/venv/bin/activate
mkdir -p ~/opt/openEMS-build && cd ~/opt/openEMS-build
cmake ~/opt/openEMS-Project -DBUILD_APPCSXCAD=NO -DCMAKE_INSTALL_PREFIX=$P
make -j $(sysctl -n hw.ncpu)
cd ~/opt/openEMS-Project && ./scripts/build_python.sh --cpp-install-dir $P
```

- **No VTK and no CGAL.** `-DBUILD_APPCSXCAD=NO` leaves out the geometry
  viewer, which needs Qt. The finished libraries and programs link only HDF5,
  Boost, TinyXML and fparser (read off them with `otool -L`). This was proved
  on a Mac with both removed and no earlier openEMS on it. VTK alone brings
  about 3.5 GB of dependencies.
- **The download is checked.** The step stops if the TinyXML tarball's
  SHA-256 is not the one above.
- **If it fails part-way, or an install gets damaged, press Build… again.**
  It keeps a finished TinyXML, rebuilds a half-made venv, downloads the
  tarball afresh, brings an existing clone up to date (an old clone still
  required VTK and CGAL), and rebuilds from clean when the program itself is
  missing. Each of those was tried on the Mac. By hand, the equivalents are
  `git -C ~/opt/openEMS-Project pull --ff-only`,
  `git -C ~/opt/openEMS-Project submodule update --init --recursive`, and
  `rm -rf ~/opt/openEMS-build` before the `cmake` line.
- **Started from the Finder, FreeCAD does not see Homebrew.** Its `PATH` has
  neither `/opt/homebrew/bin` nor `/usr/local/bin`. Solver Setup looks in both
  for the prerequisites and puts both on the build's `PATH`; the Build… run
  above was made from exactly such a bare environment.
- The project's own `update_openEMS.sh` is not used: on macOS it builds
  TinyXML itself from patches it downloads from other sites.
- ⚠ This TinyXML is the unpatched 2.6.2 release. EMStudio only gives it files
  EMStudio wrote itself.
- Checked there with `tests/validation/polarization_openems.py` and
  `patch_openems.py`, which pass on the build Build… made. The rest of the
  openEMS gates have not been run on a Mac.
- ⚠ Before 2026-12-27 a Mac was offered the Linux recipe instead (VTK, CGAL,
  `update_openEMS.sh`), and its Boost row could never be satisfied, because
  current Boost has no `libboost_system`. If your openEMS row still asks for
  VTK, update the workbench.

## 2. Tutorial: your first antenna in 2 minutes (wire dipole)

1. **EMStudio → Template: Wire Dipole.** A complete, ready-to-run analysis appears:
   a 475 mm wire, a PEC wire material, a center feed port, a 200–400 MHz sweep, and a
   NEC2 solver.
2. **Click Run Solver.** The solve takes well under a second.
3. A results window opens with four tabs:
   - **S11** — the match vs frequency; expect the dip near **296 MHz**.
   - **VSWR** — the same information the way transmitter specs quote it.
   - **Impedance** — R and X vs frequency. At resonance (X = 0) you should read
     **R ≈ 72 Ω** — the textbook half-wave dipole feedpoint resistance.
   - **Pattern** — polar gain plot: the classic dipole donut, **2.13 dBi** peak
     broadside, deep nulls off the wire ends.
4. **Export Touchstone** saves an industry-standard Touchstone file for any
   RF tool — `.s1p` from a one-port solve, `.s2p` and beyond once every port
   has been excited (see **`FullSMatrix`** below).

*What just happened:* EMStudio extracted the wire from your document, wrote a NEC2
(Method-of-Moments) deck, ran it, computed a second radiation-pattern pass at the
resonant frequency, and normalized everything into one results view.

---

## 3. Tutorial: microstrip patch antenna (full-wave FDTD)

Requires openEMS (see README for the one-time build).

1. **EMStudio → Template: Patch Antenna.** You get a 32×40 mm patch on a
   60×60×1.524 mm εr = 3.38 substrate with ground plane and feed — the openEMS
   reference antenna.
2. **Run Solver.** A progress dialog appears; the full-wave FDTD solve takes seconds
   to a few minutes depending on your CPU (solver output streams into FreeCAD's
   Report view).
3. Expected results: S11 dip of about **−29 dB at 2.435 GHz**, input impedance
   ≈ 47 Ω at the dip, and a **6.6 dBi** boresight pattern in the Pattern tab.

---

## 4. Tutorial: simulate your own geometry

1. Model or import your structure (Part workbench, or any FreeCAD geometry).
2. **New EM Analysis** — creates the container that holds everything.
3. Select the metal parts (solids or faces) → **EM Material** → in the property
   editor set Category = `Metal (PEC)`.
   Where a plastic part reaches into a metal one (a lens pushed into a pipe,
   a substrate drawn through its ground plane), the material with the higher
   `Priority` wins that volume. A new metal starts at 10 and a new dielectric
   at 5, so metal wins unless you say otherwise.
4. Select dielectric solids → **EM Material** → Category = `Dielectric`, set
   `RelPermittivity` (and `LossTangent` if you know it).
5. Draw a short line (Part → Line) across the feed gap — from ground to the driven
   conductor. Select it → **Lumped Port**. Set `Direction` to the axis the line runs
   along (e.g. `+Z` for a vertical feed).

   ⚠ **A port is a LINE across a GAP, not a face of the conductor.** Think of
   the real connector: the signal is the voltage between two pieces of metal
   (a coax's pin and the wall it passes through, the two halves of a dipole),
   so the port must have one end on each, with air between. Leave a small gap
   in the metal where the feed is (1 mm is typical), draw a straight line
   across it, and attach the port to that line. Attached to a face or an edge
   of the driven part itself, the port lies inside the metal and is shorted:
   every frequency reads |S11| = 1. EMStudio checks this when it writes the
   run (the three port messages in the troubleshooting table): an end in air,
   a port inside metal, and a line that runs a little way into metal. That
   last one is not harmless: measured on tutorial 43's coax probe in WR90, a
   line 0.6 mm too long turned a −27 dB match into −15 dB, and 3 mm too long
   into −1.4 dB.
   End the line ON the metal's surface at both ends.
   Since v1.17.0 **Run Solver asks before it solves** when a port is shorted
   by metal or its line runs into metal: the message, then **Fix it**, **Run
   anyway** or **Cancel**. Fix it is offered for a line dug in at an end; it
   turns on that port's `TrimToAir` switch, and the run then uses only the
   part of the line that is in air. Your drawing is not changed, and turning
   the switch off (the port's Data tab) gives the drawn line back.
   **To leave a part out of a run** — to tune a probe without the patch and
   reflector around it, say — select it and use **Leave Out of Simulation**
   (the same click again puts it back). The run's notes name what was left
   out, and **the 3-D view shows it: a left-out part is drawn grey,
   see-through and with dashed edges** (v1.18.0), and gets its own colour
   back when you put it back in; one Undo takes back both. How see-through
   it is drawn is yours to set: **Analysis ▸ Left-Out Parts' Look…** (20 to
   90 per cent, 60 unless you change it). Hiding a part does
   not leave it out: EMStudio solves whatever has a
   material, visible or not. FreeCAD's own Suppress is honoured (a Body with
   every feature suppressed is left out and named). Do not set a part to air
   to switch it off: it still sets the size of the model.
6. Set the frequency sweep on the Analysis object (`FrequencyStart` / `FrequencyStop`).
7. **Add openEMS Solver** (3-D structures) or **Add NEC2 Solver** (wire-only
   structures) → **Run Solver**.

Meshing is automatic: EMStudio sizes the simulation domain, grids metal edges with
the thirds rule, and discretizes thin substrates. Override density via the analysis'
`MeshResolution` (lines per wavelength, default 20).

**What `MeshResolution` costs (openEMS).** It sets the cell in open space, and
the cost grows fast: away from locally refined parts the FDTD cell count goes
as the **cube** of MeshResolution, so doubling it is about 8× the cells and
~16× the run time (the timestep halves too). Typical values are **20–60**;
small parts no longer need more, because they are refined locally (below).
Every run prints its grid first —
`EMStudio: FDTD grid nx x ny x nz = N cells, needs about X GB (this machine has Y GB)`
— and EMStudio **refuses**, with those numbers, a grid of **1,431,655,765 cells
or more** (openEMS sizes its arrays in 32 bits and cannot index it: past it,
openEMS crashes or corrupts memory, so there is no override) or one needing
more than **80 % of this machine's RAM** (about 125 bytes per cell — 1.25 GB
per 10 million cells; set `EMSTUDIO_OPENEMS_ALLOW_LARGE=1` in the environment
FreeCAD is started from to run such a grid anyway). A certain case is refused
within a second, before any STL is written; a borderline one by the deck just
before openEMS starts. ⚠ The 125 B/cell figure was measured on Linux openEMS
v0.37; Windows and macOS builds are unmeasured. The openEMS solver's
`NumThreads` (0 = all cores) is passed to openEMS since v1.14.0 — before, it
was ignored.

**Thin parts are refined locally (openEMS, v1.14.0).** Each part is refined on
its own: a **metal** part to at least **one cell across its thickness**, a
**dielectric** to **three**, but only where its cross-section changes — a long
tube gets fine lines across it and at its two ends, not all along it — and the
spacing grades back to the global cell at `MeshSmoothRatio`. (Axis-aligned
boxes and flat axis-aligned sheets are modelled natively and already get grid
lines on their faces; this is for every other part — tubes, screws, curved
and imported bodies.) So MeshResolution
sets the cell in open space and the parts set the cell where they are: raising
MeshResolution changes the grid of a detailed model far less than it used to.
Measured on a forum user's 85–110 MHz J-pole with M3 hardware and 1.2 mm tube
walls: MeshResolution 20 / 30 / 40 gives 2.9 / 3.5 / 4.2 million cells, not the
cube law — but its finest lines (0.7–1.4 mm at the hardware) set a ~1.15 ps
timestep, so it needs about 135,000 timesteps, far more than the default
`MaxTimesteps` of 30000 (see the timestep warning in §8). If refining every
part cannot fit (openEMS's index limit, or this machine's RAM), you are told
which parts set the grid; a large dielectric part whose refinement does not fit
in RAM falls back to the pre-v1.14.0 mesh with a NOTE. ⚠ One cell across a
metal wall is a deliberate choice (fields inside metal are zero; it is what
makes the wall present): a small curved metal STL part is meshed coarser than
before v1.14.0 (a 1 mm solid wire: 2 cells across, was 6).

**Auto-Fine Mesh (openEMS, v1.18.0).** The analysis has an `AutoFineMesh`
switch, **on for every new analysis**. It adds grid lines in the three places
where one cell, or a cell sized for air, was measured to give a wrong answer
that still looked plausible:

- **A thin metal wall that is curved or slanted** (a tube, a cone, a tilted
  sheet) gets **two cells across the wall**. At one cell such a wall is drawn
  as a staircase one point thick, and the staircase has holes: the wall leaks.
  Measured on a forum user's lens feed (a 22 mm pipe with a 0.9 mm wall, at
  10.5 GHz, MeshResolution 20): without it the pattern had a null on its own
  axis (-10.6 dBi, dish efficiency 14 %); with it 8.28 dBi and 74.6 %, against
  8.30 dBi and 74.5 % at MeshResolution 40 - and the run was shorter (164 s
  against 333 s), because the leaking model rings for longer. A flat plate
  lying in a grid plane, and a solid rod along a grid axis, keep one cell:
  they cannot leak. Nor can three other shapes that are thin by the same
  measure, and they keep one cell too: a rod lying off the grid axes and a
  wire wound into a helix (solid metal, whichever way it points), and a
  bracket or a waveguide body whose flat faces lie in grid planes (the next
  rule puts those faces on the grid). The mesher tells them apart by the
  part's own faces: a wall's are wide and gently curved or tilted, a wire's
  curl round its own thickness. A part with no faces to read (an imported
  STL mesh) is judged by its bounding box alone, which errs toward refining.
- **The flat walls inside an irregular metal solid go on the grid.** openEMS
  lays grid lines round a box by itself, but a part cut from one block (a
  waveguide body, a cavity, a bracket) is written as a polyhedron and gets
  lines on its bounding box only. Its INNER walls then fall wherever the grid
  happens to be, up to half a cell off, and the answer does not settle as
  MeshResolution rises. Measured on a coax probe in a WR-90 guide cut from one
  block, frequency of best match: 10.88 GHz at MeshResolution 20 and still
  10.98 GHz at 80 without these lines; 11.40 GHz at 20 with them, and 11.26,
  11.44 and 11.30 GHz at 30, 40 and 60. Lines only: no cell is made finer.
- **A small metal part** (a post, a tab, a stub: under about eight cells in
  its longest direction) gets **two cells across its smallest width**, the
  sampling floor for a feature. A long thin part (a rod, a whip) is refined at
  its two ends only; a flat strip keeps one cell through its thickness; and a
  conductor that a lumped port or load sits on keeps its grid, because the
  element's read-out was measured there. (No separate measurement stands
  behind this rule: on the probe above its effect is inside the scatter.)
- **Inside a dielectric** the cell shrinks by the square root of its
  permittivity (times its permeability), so MeshResolution is cells per
  wavelength **in the material**, not only in air; and a box-shaped part it
  refines gets a grid line on each face. Measured against transmission-line
  theory on a slab in WR-90, drawn as a plain box: at permittivity 9.8 its
  three resonances were +0.61, -0.24 and -1.33 % off without it and within
  0.15-0.34 % with it; at 2.7, +1.47 and +1.22 % without, 0.12-0.22 % with.
  Two errors are being removed there. Under 7 cells per wavelength in the
  ceramic puts the resonances 1.3-3.1 % low; and a box dielectric had no grid
  line on its faces, so it was solved a fraction of a cell too long or short,
  an error that did not shrink as MeshResolution rose (still +0.5 % at 60).
  A face in the plane of a metal box's face, or a hair from another part's,
  gets no line of its own.

**What it costs.** More cells and a shorter timestep wherever a rule applies:
the 2.4 GHz patch template goes from 44,733 to 54,653 cells, and a dielectric that fills the
domain's cross-section at permittivity 9.8 costs about 40 times the work (the
same as reaching that accuracy by MeshResolution alone). The run prints its
grid before it starts, as always. With the switch on, a rectangular
waveguide port's two planes are put on the grid (the round port's always
were), and a port plane a hair from a metal edge is refused in words rather
than run with a sliver of a cell.

**Two kinds of model keep the earlier mesher whatever the switch says.** A
model in microstrip mode (an MSL port, `MicrostripMeshMode` Auto) has its own
trace-aware grid, and a model holding a lumped load has a stability guard and
a read-out that were measured on the earlier grid; on both, the new rules
were measured to make calibrated results worse, so they are not applied.

**A model saved before v1.18.0 starts with the switch off**, so it keeps the
grid its results were computed on. If the rules would change its grid, the
run prints one NOTE naming the parts (the pipe, the pin, the dielectric) and
how to turn the switch on: select the analysis and set `AutoFineMesh` to
true. Turning it off on a new analysis gives the pre-v1.18.0 grid.

**Air gaps between facing metal faces (openEMS, v1.16.3).** Where two flat
metal faces look at each other across air — an air-spaced patch over its
reflector, two plates, the two faces of a slot — the gap gets at least
**three cells** across it, and the faces of an irregular solid get a grid
plane each. This is automatic. Left alone: a gap a dielectric fills (it has
its own three-cell rule), a gap the global cell already resolves, curved gaps
(the inside of a coax), and the small cut in a bar or strip that a lumped
port or load is drawn across, which stays one cell long. Measured on a forum
user's air-spaced 2.4 GHz patch: three cells and six cells across its 3 mm gap
place the best match at 2.372 and 2.368 GHz.

**The edges of such a plate (openEMS, after v1.16.3).** openEMS puts grid
lines round the edges of a box by itself but none for an irregular solid, so a
plate cut from one fused body (a patch joined to its reflector by a post) had
no line at its rim. The flat rim faces of the plates either side of an air gap
now get openEMS's own thirds rule: a line a third of a cell inside the metal
and one two thirds outside. It adds no cells. On the same forum patch the
default grid now gives 2.420 GHz and a 4.5 dB axial ratio at 2.400 GHz, where
MeshResolution 200 and 300 both give 2.416 GHz and 4.6 dB (it read 2.372 GHz
and 7.9 dB before). A round or slanted edge has no flat face to put a line by
and is still drawn in steps of the cell: such a model prints a note saying so,
and one more run at a higher MeshResolution is the check when the frequency
matters to better than about 1 %.

**Irregular metal is seated one micron outward (openEMS, v1.16.3).** openEMS
counts a grid edge as metal when its midpoint is inside the solid, and a face
lying exactly on a grid plane is a tie it used to lose: the underside of an
irregular plate (anything that is not a plain box or sheet) could be left
without its metal, which moved a patch's resonance from about 2.37 GHz to
about 2.0 GHz on the same forum model. Every exported solid and imported mesh
is now written one micron outside its drawn surface, so the face is always
counted. Nothing to set.

**Which geometry reaches the model (openEMS).** Pick whole objects, faces, or
parts inside a group or App::Part, in the tree or the 3-D view; each part is
exported once, where it sits, even if you also reference the group that holds
it. (Before v1.14.0 a part picked through a group was silently left out.) A
group referenced whole brings in all its VISIBLE parts — hidden parts are left
out, as FreeCAD's own group shape leaves them out, and a NOTE says so — and if
you referenced the group AND picked some of its parts, a NOTE names the parts
the group also brings in. If a reference reaches nothing (a face that no
longer exists after an edit, a sketch or an edge in a metal or dielectric
material) the Report view says
"EMStudio: WARNING - material …: the reference … reaches no geometry" and the
solver log repeats it: that part is NOT in the model. If two materials fill
the same volume at the same `Priority` you are warned too, because openEMS has
no rule for the tie — give the one that should win the higher Priority. Parts
of one material that touch are merged into one closed solid for openEMS; if a
part touches itself along a line or at a point (a clamp closed on itself), a
WARNING names it, because openEMS's reader drops a few triangles there.
⚠ This is openEMS only: NEC2, Elmer and Palace still leave out a part picked
through a group — pick the object itself for those.

**Ports (openEMS).** Each end of a lumped port is placed exactly on the FDTD
grid, at every MeshResolution, so a port drawn from one conductor to the other
touches both. The port must actually touch metal: EMStudio places it where you
drew it, and a port drawn in air between two parts is simulated as drawn.
EMStudio checks this: an end touching no metal is a WARNING naming the end, the
nearest part and how far away it is. A port openEMS cannot place at all fails
the run, naming the port. A waveguide port carries its mode only above the
mode's cut-off; openEMS returns no number below it, so sweep samples below
cut-off are left out of the result, with a NOTE (a sweep wholly below cut-off
is refused). A **lumped load** on openEMS is drawn the same way as a lumped
port — a line across a gap or from a conductor to a plate, both ends ON
metal — see §6k².

## 5. Tutorial: analyzing an STL file

Imported STL meshes work directly — no conversion to solids needed:

1. **File → Import** your `.stl` (it arrives as a Mesh object).
2. Select it → **EM Material** → set its category (metal or dielectric) as usual.
3. Proceed exactly as in Tutorial 4 (port, sweep, solver, run).

EMStudio passes the triangles straight to the solver's native STL reader. The
validation suite proves this path: the reference patch antenna with an STL
substrate resonates at 2.425 GHz, against 2.435 GHz for the parametric version
(the STL substrate is stair-cased onto the grid). ⚠ That gate's run stops at
its 30,000-step limit with the field energy at about −15 dB, so its match depth
(about −14 dB) comes from a truncated signal; since v1.14.0 the run says so
with a timestep WARNING.

⚠ **The mesh must be closed.** openEMS counts no grid point as inside an open
surface, so an imported mesh with a hole is simply not in the model. Before
v1.14.0 that happened in silence; now every STL is read back as openEMS reads
it, and an open one is a WARNING that says the body "is NOT in the model at
all" (close the holes in the Mesh workbench — Analyze ▸ Evaluate and repair — or
export the mesh from a solid). Non-manifold, pinched or duplicated triangles —
which openEMS's reader partly refuses — are warned by part name too.

---

## 6. Tutorial: designing a Litz cable (Types 1–9)

Open the **Cable Designer** (called the Litz / Wire Designer before v0.37) and keep
the top-level **Construction** selector on **Litz / stranded**. The taxonomy is the
industry-standard New England Wire
classification — all nine types, from simple bunched (Type 1) through cored and served
constructions to rectangular (7/8) and coax-style (9).

**Enter presses Update**: typed to finish a number, on any construction page,
Enter recomputes. The buttons that add or remove a level or a member, export
to FreeCAD or start a solver run (Current Sharing…, Estimate crosstalk, the
Palace verify, Solve convection…) answer a click (or Space), never Enter. On
the Bundle page Enter, like a click on Update, clears the crosstalk estimate
and its plot; Estimate crosstalk makes them again.

Worked example — a 100-strand Type 2 for a 100 kHz application:

1. **Litz type**: `Type 2 — round; Type-1 bunches cabled together`.
2. **Strand size**: `38` with unit `AWG` (you can also work in mm or mil).
3. **Operations table** (innermost first): level 1 = `20` members, level 2 = `5`
   members. Leave Lay = `auto` (12× level diameter) and Dir = `auto` (alternating
   S/Z, per industry practice) — or set exact lay lengths and directions your wire
   house quotes. The **Core Ø** column marks which operations wrap a fiber core
   (`none`, `auto` = snug single-ring core sized to the member count, or an exact
   mm value).

   **Hierarchical example — Type 6** (n × m × X × Y): a Type 6 is Y Type-4 cables
   tightly packed around a larger fiber core, where each Type 4 is X Type-2 cables
   around its own core, each Type 2 is m Type-1 bunches, each of n strands. Enter
   one row per operation, innermost first:

   | Row | Members | Core Ø | Produces |
   |---|---|---|---|
   | 1 | n = 20 | none | Type-1 bunch |
   | 2 | m = 4 | none | Type 2 |
   | 3 | X = 5 | **auto** | Type 4 (its own fiber core) |
   | 4 | Y = 6 | **auto** | Type 6 (the larger core) |

   Selecting the litz type pre-fills this layout with the cores marked. The
   cross-section view then shows all Y + 1 fiber cores in place, and the spec sheet
   lists core size and OD after every level.

   **Wraps and jacket.** Real composite constructions carry insulation build-up, and
   EMStudio models it: the **Member wrap** column sets the insulation wrapped on each
   member *before* that operation cables them (Type 6 default: 2-mil polyester tape
   on the Type-2s and again on the Type-4s; choose PTFE/kapton tape or nylon serve,
   and append a thickness in mm to override — e.g. `PTFE tape 0.1`). The **Overall
   jacket** box sets the finished cable's jacket — Type 6 defaults to **PVC with a
   1/8″ (3.175 mm) wall**, industry-typical range 1/8″–1/4″; set the exact wall in
   mm. Wraps grow the packing geometry (cores and ODs resize correctly), the
   cross-section draws the tape rings and jacket, and the spec sheet quotes both
   the conductor OD and the finished OD over the jacket (with inches).
4. **Update.** Now read the three tabs:
   - **Cross-Section** — the construction drawn to scale: copper strands, dashed
     bundle outlines, overall OD. Visually verify it's the cable you meant.
   - **AC Resistance** — Rac/Rdc and Rac (mΩ/m) vs frequency, from the exact
     skin-effect solution plus the FastHenry-anchored internal proximity model.
   - **Spec / BOM** — the build sheet: strand gauge, operations with lay
     length/direction per level, OD, copper weight, Rdc, equivalent solid AWG.
5. **Winding context**: if the cable will live in a coil, enter the winding field
   per ampere `He/I` (for a long solenoid ≈ turns ÷ length). The dashed curve shows
   the *in-winding* Rac including external proximity — usually the dominant loss.
6. **Current**: enter your RMS current to read dissipation in W/m in the summary.
7. **Save spec / BOM…** writes a Markdown build sheet any litz supplier can quote.
8. **Export → FreeCAD** creates the cross-section as a compound at the XY origin —
   select it plus a path (e.g. Part → Helix) and use **Part → Sweep** to grow real
   3-D cable/coil geometry. Choose the **profile simplification** first: a fully
   detailed profile causes computational and visual problems in downstream sweeps,
   so pick *full strands* (small cables), *bundle outlines* (one circle per
   sub-cable + cores — right for most sweeps), or *envelope* (conductor OD +
   jacket only — ideal for long coil sweeps). *Auto* picks full up to 5,000
   strands, bundle outlines beyond.

---

## 6b. Current sharing and ampacity (Cable Designer, litz page)

- **Current Sharing…** runs one FastHenry analysis of the final cabling level at the
  Operating context's **f max**: each outer member (e.g. each Type-4) is modeled as an
  equivalent conductor on its helix, and FastHenry computes how the current divides
  between them. It asks first (the estimate box). The run time grows steeply with the
  number of members in the final operation: seconds for 4-6 (Types 2-6 and 9 as
  seeded), about nine minutes for 20 (Type 1) on a fast desktop, and a 40-member level
  (Types 7 and 8 as seeded) does not finish — FastHenry is stopped at its one-hour
  limit and the run ends with a time-out message. The result shows the *imbalance*
  (largest member current over the smallest; 1.000 = every bundle carries its
  proportional share), the relative spread, and a value and bar per bundle (its
  current over the mean). It analyses the construction as of the last successful
  **Update**, so press Update after editing the table. The model places every outer
  member on one ring at equal angles, so an exact solve gives 1.000 for every bundle
  whatever the lay: the number does not grade the twist, and small departures from
  1.000 are FastHenry's numerical error, which grows at very short lays and high
  frequencies.
- The summary shows an **ampacity estimate** — the continuous current for a chosen
  temperature rise, from a free-air surface heat balance. Defaults are conservative
  (30 K rise, still air); a cable buried in a winding cools far worse, so treat it
  as a sizing figure and derate.

## 6b². Coax, single-wire and twisted-pair constructions (Cable Designer, v0.37/0.38)

Flip the top-level **Construction** selector:

- **Coax** — analytic TEM electricals from the geometry: pick an **RG-58C/U or
  RG-142B/U preset** (primary-datasheet geometry — Belden 8262, Belden-UK /
  MIL-DTL-17; a stranded centre is entered as its *effective* electrical
  diameter, ~0.94× the physical envelope) or type your own 2a / 2b / dielectric.
  **Update** computes Z0, velocity factor, C′/L′, the TE11 single-mode cutoff and
  the conductor + dielectric attenuation split at your report frequency; the
  RF-Attenuation tab plots all three curves from 1 MHz to 10 GHz with the cutoff
  marked, and the Spec tab writes a datasheet-style table. Honesty note (also
  printed on the plot): the smooth-solid-conductor loss model under-estimates
  real braided/tinned cables by ~10–45 %; Z0/VF/C′ are geometry-exact.
  **Run full-wave verify** meshes the same (2a, 2b, length) line and solves it
  with the validated Palace lumped-port backend: a matched line must show tiny
  |S11|, and the S21 phase gives the full-wave velocity factor to compare with
  1/√εr (RG-58 reference run: worst |S11| −31 dB, VF −0.09 % from analytic).
  Keep the line under λ/2 at the start frequency so the phase is unambiguous.
- **Single wire** — a solid conductor (AWG/mm/mil) with optional insulation
  (PVC/PE/PTFE/enamel + wall). This reuses the litz analytics with zero bunching
  operations, so Rac/Rdc is the *exact* Kelvin skin-effect solution, and you get
  Rdc, ampacity, the cross-section, spec and the PDF report for free. The
  winding-field (He/I) proximity term still applies if you set it.
- **Twisted pair** (v0.38) — differential transmission-line properties of two
  insulated round wires: bare conductor Ø *d*, insulated OD (= centre spacing
  *s* for a tight twist) and twist lay give the differential and odd-mode Z0,
  velocity factor, C′/L′, wire-length factor and attenuation. Two honest ways
  to get the effective permittivity: **datasheet NVP** (εeff = 1/NVP² — what
  the Cat5e/Cat6 presets use, since real-cable insulation is a mixed air/
  polymer problem) or the **Lefferson twist model** (εeff = 1 + q(εr−1),
  q = 0.25 + k·θ², θ = pitch angle in *degrees*, k for hard-film vs soft
  insulation; optimum twist 20–45°, and the dialog warns above the fit's
  q > 1 boundary and the ~50° breakage angle). **Shielded (STP)** switches to
  the classic shielded-pair form (thin-wire; the dialog flags d/s > 0.4). The
  Z0-vs-lay plot shows how twist rate pulls the impedance down; validated
  against the Cat5e/Cat6 100 Ω primary datasheets, Lefferson's worked
  examples, and the exact shielded-pair solution (see the validation suite).
- **Bundle** (v0.39) — compose a multi-design cable: a member table where each
  row is one design (label, envelope OD, quantity, kind) placed into a compact
  packing around the bundle axis. Envelope rules: wire/litz use the finished
  OD, coax the OD over its shield/jacket build, a twisted pair 2× its spacing
  (the circle the rotating pair sweeps). The packing is deterministic
  largest-first tangency placement re-centered on the minimal enclosing
  circle — the industry classics come out exact (two members side-by-side =
  2× OD, seven equal members = the 3× hex with fill 7/9). **Add last
  construction** imports the envelope of whatever you last computed on the
  other pages. You get the packed cross-section (colored by member kind),
  core and finished OD (with jacket), fill factor and a spec table with every
  member's position. **Estimate crosstalk** (v0.40): give members a
  conductor Ø, pick a generator, receptor and reference (return) member and
  the terminations, and you get near/far-end weak-coupling crosstalk curves
  (Paul's inductive-capacitive model, validated against his printed
  ribbon-cable benchmark), the common-impedance floor, and whether inductive
  or capacitive coupling dominates. The instant estimate uses analytic
  wide-separation L/C matrices — valid while every separation is at least
  4× the conductor radius (the dialog warns otherwise); the **FastHenry**
  option extracts the loop L/R matrix at any spacing (proximity included).
  Honest limits, stated in the dialog: shielded coax members are excluded
  from coupling (their return is their own shield). Insulated members
  (envelope OD > conductor Ø) route the capacitance through a validated
  **method-of-moments dielectric solve** (v0.48 — Paul's RIBBON.FOR method;
  the "Insulation εr" box drives it); bare members keep the exact
  bare-identity C. **Differential pair-to-pair (mixed-mode)** (v0.49): tick
  the checkbox, pick the four pair conductors (A1/A2, B1/B2) plus the
  reference member, and the estimate switches to differential quantities —
  the coupling coefficient k_diff, the ASTM D4566 pair-to-pair capacitance
  unbalance (CUPP, pF/100 m), differential-mode impedances Zdd, and
  differential near/far-end crosstalk curves. Terminations are entered as
  DIFFERENTIAL ohms (50 Ω per wire to reference at an end = 100 Ω). The
  receptor **twist** control applies the RADC-TR-76-101 twisted-pair model:
  improvement is quoted as the conservative odd-N envelope (1/N per
  half-twist count), the capacitive floor survives twisting when the
  receptor is unbalanced, balancing the terminations nulls it, and a
  receptor grounded at both ends gets a warning — that ground loop defeats
  the twist entirely.

## 6b³. Thermal analysis (Thermal tab)

Every Cable Designer page carries a **Thermal** tab (v0.50). Set the load
current, ambient temperature, insulation temperature class and surface
emissivity, press **Analyze thermal**, and for wire/litz constructions you
get four linked views:

- the **construction cross-section colored by temperature** — the conductor
  at its computed temperature, each insulation layer graded through its
  exact conduction drop (IEC 60287-2-1 ladder), with a colorbar;
- the **dissipation field around the cable**: the thin conduction film
  hugging the surface (its thickness is the model's own k/h — thicker than
  intuition suggests) and the **buoyant plume rising above the cable**
  (laminar similarity solution, honestly labeled — quantitative inside the
  film, illustrative in the plume, which in reality sways and turns
  turbulent some ten diameters up);
- **conductor temperature vs current** with the class limit and the
  computed free-air **ampacity** marked;
- the **transient heating curve** with the thermal time constant and, when
  the load exceeds the rating, the time-to-limit.

The read-out adds the margin to the class limit, the IEC 60949 adiabatic
1-second short-circuit current, and honest warnings (fine-wire regimes run
conservative/hot; thermal runaway is detected, not clamped). Coax pages
show the **matched RF average-power rating vs frequency** (validated
against the published LMR-240 table; the smooth-conductor default loss
makes it optimistic for braided cables — feed datasheet attenuation for
tight numbers). Bundle pages report the NEC 310.15(C)(1) derating for the
member count. All numbers are gated in `tests/validation/thermal.py`;
the model is a single horizontal cable in still air at sea level — trays,
conduit, bundling and solar load need derating on top.

## 6b⁴. Solving the cooling instead of assuming it (OpenFOAM, v0.97)

The paragraph above ends with a caveat: *"a single horizontal cable in still
air"*. That is Churchill-Chu, and it is exactly right for one cable in
unbounded quiescent air — and wrong for a bundle in an enclosure, which is the
case people actually build. The **Convection Designer** replaces the assumption
with a solve of your own arrangement.

**Where it is.** Cable Designer ▸ **Bundle** page ▸ *Solve convection…* — on the
page where the bundle exists, because that is where the ampacity elsewhere in
the dialog starts being optimistic. There is also a document-object route
(Analysis ▸ *Add Convection (OpenFOAM) Solver*, then *Solve Convection
(reference trefoil)*), which caches a factor for the BUILT-IN reference
trefoil on the document — it does **not** read your geometry; the dialog
says so. Long solves run on a worker thread and the **Cancel solve** button
genuinely stops the OpenFOAM chain (closing the dialog mid-solve cancels
too). On Linux and macOS a solve also stops by itself if FreeCAD closes or
crashes mid-solve; before the release after v1.14.0 it ran on to its end
with nothing left to read the answer.

**What it gives you.** A dimensionless **bundle factor** on Churchill-Chu —
1.0 means the bare correlation, below 1 means the correlation over-predicts
cooling. It is a factor rather than an absolute film coefficient on purpose:
the correlation gets the temperature dependence right, and the ampacity solver
evaluates it ~80 times per answer, so only the confinement/bundling offset is
taken from CFD.

Measured on this project's own gated ladder (20 mm cables, 400 K/m wall flux):

| arrangement | Nu_D | vs Churchill-Chu |
|---|---|---|
| 1 cable, 0.40 m enclosure | 3.9826 | +6.99 % |
| 1 cable, 0.20 m enclosure | 3.8621 | +3.01 % |
| 3 cables (trefoil), 0.20 m | 3.1542 | **−19.72 %** |

Confinement alone costs 3 %; the bundle a further 18 %. **The error is in the
unsafe direction** — over-predicted cooling means over-predicted ampacity.
A 40 A cable moves 56.55 → 59.75 °C once the factor is applied.

**Mixed diameters get one factor per size.** A Nusselt number is built on a
diameter, so a bundle of unlike cables genuinely has several and EMStudio will
not average them. Each size is meshed as its own surface and solved in the
*same* enclosure, because the sizes cool each other. Measured for one 20 mm
cable beside two 10 mm ones:

| size | Nu_D | factor | vs Churchill-Chu |
|---|---|---|---|
| 1 × 20 mm | 3.6097 | **0.9479** | −5.21 % |
| 2 × 10 mm | 1.9997 | **0.8438** | −15.62 % |

**12.3 % apart** — which is why one number will not do. Rate each size with its
own factor. If your workflow forces a single value, use the smallest; anything
less conservative over-rates the size the correlation flatters least.

**Same size, different current, different factor.** A "group" is one diameter
at one heat load, because that is what the solver can give its own surface to.
Two identical cables carrying different currents run at different temperatures
and do not share a factor. Measured, two 20 mm cables in one enclosure with a
4:1 difference in load:

| cable | Nu_D | factor | vs Churchill-Chu |
|---|---|---|---|
| 20 mm, heavily loaded | 3.7322 | **0.9876** | −1.24 % |
| 20 mm, lightly loaded | 2.5228 | **0.8346** | −16.54 % |

**18.3 % apart — a bigger spread than the diameter mix above.** And note which
way it goes: the **lightly loaded cable is the worse cooled**. Its own
temperature rise is small, and it sits in its neighbour's warm air, so the
correlation flatters it most. The cable you would worry about least is the one
the textbook answer is most wrong about.

**How to get it:** fill the bundle table's **Current (A)** column — one current
per member (per copy, so a Qty 3 row is three cables each carrying it). Each
member's own I²R then drives its own wall flux, its own surface and its own
factor. The member also needs its conductor Ø, since that is where the
resistance comes from; the flux is spread over the ENVELOPE diameter, because
that is the surface the air touches.

⚠ **All-or-nothing.** Leave the column blank on every row and the bundle is
solved at one typed gradient, as before. Fill it on every row and each cable
gets its own. A PART-filled column falls back to the typed gradient rather
than inventing a load for the blanks — an invented heat load standing beside
measured ones is indistinguishable in the result. A current with no conductor
Ø is refused outright.

⚠ The resistance needs a conductor temperature and that is an **assumption** —
R rises with temperature and the temperature is what you are solving for. The
dialog uses the Thermal tab's insulation-class limit so both pages assume the
same thing. The error is second-order, because the factor is a ratio in which
most of it cancels, but it is an assumption and not a measurement.

**A separate command for a separate question — convection on YOUR solid.**
Analysis ▸ *Solve Convection on Selected Solid (open air)…* solves the
natural convection of whatever single solid you have selected — a coil, a
PCB, a housing. Enter the dissipated power; the solid is tessellated as-is
(document orientation, gravity along −z) and immersed in open air, meaning
a far-wall box at ambient sized generously around it — when your document
contains no enclosure, open air is the assumption. You get the surface
temperature rise, the mean film coefficient h, and a *Show field in 3-D
view* button for the solved temperature field (its conversion runs behind a
progress dialog with a Cancel; loading a large field into the 3-D view
afterwards still pauses FreeCAD, untimed). Scope, stated in the dialog
too: **convection only — no radiation** (a high-emissivity surface sheds a
comparable power radiatively, so the solved rise is an over-estimate),
constant-property air at a film temperature (the dialog warns when the
solved film strays), and no enclosure geometry read yet. **The turbulence
model is chosen for you and NAMED in the results** (since v1.7.0): laminar
below an estimated Ra of 1e8 — where the case is byte-identical to the
pre-turbulence writer — and kOmegaSST above it, validated on its own
turbulent anchor (a sphere at resulting Ra 2.1e9, Nu within 8.7 % of the
Churchill correlation, with the laminar mutation demonstrably unable to
settle there). The laminar path is anchored on a sphere: an exact two-sided
conduction sandwich (Nu 2.5575 inside [2.3374, 2.6667]) and the Churchill
free-convection correlation (+2.9 % at Ra_D 1.33e6 on the layered mesh).

**Conjugate heat transfer — the interface temperature comes out of the
solve.** Analysis ▸ *Solve Conjugate Heat Transfer (slab + air gap)…*
solves a solid layer against a vertical air gap with the two regions
COUPLED: every other thermal case imposes a wall temperature or a wall flux
(an assumption about the answer); here the solid conducts, the gap
convects, and the interface temperature is solved, not assumed. The stack
is **parametric — typed into the dialog, not read from the document** (the
dialog says so; CHT on a selected assembly is the planned extension). With
buoyancy off the answer is closed form and the solve reproduces it to five
decimals — a live check of the machinery. With buoyancy on you get the gap
Nusselt number, the through-flux, the solved interface temperature and the
interface-referenced Rayleigh number, solved with **real air near 300 K**
(constant properties, never a tuned viscosity — the dialog warns when your
temperatures pull the film far from 300 K, and refuses a hot face the
Boussinesq air model cannot represent at all), plus *Show gap field in 3-D
view*. Anchored live: the gate's 40×60 mesh reads Nu 6.853 at Ra 8.49e5,
aspect 4; a three-grid refinement study puts the **mesh-independent value
at about 6.5**, between the two in-range correlations (Berkovsky-Polevikov
6.64, ElSherbiny-class at A = 5 6.41). **Above Ra 1e8 the gap switches to
kOmegaSST and the results name the model** (since v1.7.0; the turbulent
path is validated against the measured Betts & Bokhari tall-cavity
experiment — worst temperature profile 4.8 % of span). The dialog still
names it when your case leaves the remaining envelope: aspect outside
2–10, film temperature far off the property table, or a solid layer too
conductive to carry a measurable share of the drop. ⚠ The buoyant solve can take tens of minutes; Cancel
is real, and closing the dialog mid-solve cancels.

**Wind loading — cross-flow drag on a mast or member section (§8b).**
**Analysis ▸ Solve Wind Loading…** takes a square or circular section width,
a wind speed and a member length, and solves the 2-D cross-flow in OpenFOAM.
You never pick the method: the dialog chooses it from the Reynolds number —
steady below the shedding onset (validated Re 20–40), transient laminar to
Re 200 (validated at Re 100/150 against Williamson's correlation and the
published Cd band), and above that the **kOmegaSST URANS square-section
configuration validated against the Lyn (1995) experiment / Tian (2013)
study at Re 21,400** (gate `openfoam_wind_ras`; Cd 2.14 vs the measured
2.1), carried to Re 1.5×10⁵ on the square's flat measured drag plateau. The
choice, and its runtime, are shown BEFORE you press Solve — the turbulent
rung is the validated benchmark configuration and takes **hours** (~3 h
serial on the reference box); Cancel is real. ⚠ **A circular mast above the
shedding regime refuses to run**: the circular cylinder's drag crisis is
transition-location physics no single-Re anchor covers, and the dialog
shows the engine's own explanation instead of a number. Results: Cd (plus
Strouhal, lift amplitude and measured cycles on the transient rungs), drag
in newtons per metre, and the total over your member length. 2-D
cross-flow only — end effects and gusting are not modelled.

Ask for a result by size *and* load — `factor_for(d, gradient=...)` in the API.
Asking by size alone is refused when that size has two answers, rather than
being given one of them.

**Things to know before you press it**

- ⚠ **It takes minutes, not milliseconds**, and needs OpenFOAM installed
  (Setup ▸ Solver Setup; Windows has a one-click Install). It is never
  triggered by editing a property.
- ⚠ **The factor belongs to the geometry it was solved for.** Confinement and
  spacing are precisely what it measures, so the cached factor reports itself
  **stale** as soon as the arrangement changes — and an unrecorded geometry
  counts as stale, because "cannot be shown to match" must not read as
  "matches".
- ⚠ **Do not apply a solved factor and the NEC 310.15(C)(1) adjustment
  together.** Both are legitimate and both derate the same physics; using both
  derates twice, for a reason nobody can reconstruct later. Pick the solved
  factor if the geometry is real, the NEC table if the install must be
  code-compliant.
- ⚠ **Scope.** 2-D, laminar, no radiation, one operating point. Radiation is
  *not* scaled by the factor — it does not care how the air moves — so a 25 %
  error in the film coefficient is less than 25 % in total dissipation.
  A solve that does not converge is reported as provisional rather than
  quietly returned.
- ⚠ **Mixed diameters, not mixed loading.** Cables of one size carrying
  different losses are refused by the per-size result rather than silently
  merged.

Gated in `tests/validation/openfoam_bundle.py` (SOLVER tier — it skips
honestly without OpenFOAM) and `tests/validation/thermal.py`.

## 6c. Professional PDF reports

The Cable Designer (**PDF Report…**, litz + single-wire pages), every antenna result window, and the
magnetics results window (**Save PDF Report…**) each produce a single
build-house-ready document: title and summary, the construction/geometry drawing,
the result curves or field map (Rac/Rdc for cable; S11 / impedance / radiation
pattern for antennas; r–z cross-section, |B| field map, and powers/L/M/k for
magnetics), and a BOM / construction schedule. Hand it to a wire manufacturer or
fab shop to have your design built.

The antenna report has three pages for every run — summary with S11 and
impedance; VSWR and the Smith chart (normalised to the port's own z0); the
radiation pattern and BOM — plus a **Polarisation** page (co- and cross-polar,
right- and left-hand circular gain, axial ratio) when the run has field
components, and a last page repeating the run's own **warnings and notes** word
for word, so the numbers travel with the sentence that says how far to trust
them. Polar plots, here and in the results window, have a line every 15°.

## 6c-2. Polarisation: co/cross-polar, RHCP/LHCP and axial ratio

The **Pattern** tab draws the total gain, which cannot tell a circular antenna
from a linear one, or a clean linear one from one radiating a third of its
power cross-polarised. When a run has a far field — **NEC-2**, **openEMS** or
**Palace** — the results window therefore also has a **Polarisation** tab. It shows three panels, each
in the two principal cuts (φ = 0° solid, φ = 90° dashed), and follows the
frequency picker and slider like the pattern tabs do:

- **Co / cross-polar (dBi).** The pattern split into the polarisation the
  antenna is *for* and the one orthogonal to it. The reference is taken from
  the field at the pattern peak, and the title says which rule fired:
  - *co-polar = RHCP* or *LHCP* when the peak is nearly circular (axial ratio
    6 dB or better);
  - *co-polar = linear, Ludwig-3, N deg from +X* for a beam within 60° of ±Z
    (*Ludwig-3 about -Z* for one facing down). This is what a range measures
    with a linear probe turned to the antenna's own tilt;
  - *co-polar = E-theta* or *E-phi* for a pattern that peaks near the horizon
    (a vertical dipole), where a Ludwig-3 reference about Z means nothing.
- **Circular (dBic).** Right-hand and left-hand circular gain. A linear
  antenna shows the two equal, each 3.01 dB under its total gain.
- **Axial ratio (dB)** against θ. 0 dB is perfectly circular, the dotted line
  is the usual 3 dB limit, and the scale stops at 40 dB (a linear field).

The title line gives the numbers at the peak: cross-polar level, RHCP and LHCP
gain, axial ratio and the hand. **Right-hand** is the IEEE sense: the field
turns clockwise for an observer looking along the direction of travel.

Where the numbers come from, per engine:

| engine | source of the two field components | the dB values are |
|---|---|---|
| **NEC-2** | the E(THETA) and E(PHI) columns of the radiation-pattern block, put on one scale for the whole pattern | gain |
| **openEMS** | the far-field transform's own E_theta and E_phi | gain (directivity where the Pattern tab says so) |
| **Palace** | `farfield-rE.csv`: the r·E vector resolved onto θ-hat and φ-hat | directivity, as on its Pattern tab |

NEC-2 and openEMS runs also leave `farfield_pol_port_<n>.csv` in the run
folder (openEMS adds a `_<k>` suffix per frequency on a swept pattern): the
complex E_theta and E_phi over the same θ/φ grid, scaled so that
|E_theta|² + |E_phi|² is the linear gain in `farfield_port_<n>.csv`. A
component's squared magnitude is its partial gain.

⚠ A run folder solved before this version opens without the tab on openEMS
(it has no component file); solve again to get it.

**Validated.** The hand is pinned by a live solve whose answer is known in
advance, on two engines:

- **NEC-2**, `polarization_nec2.py`: a turnstile with the Y dipole driven a
  quarter cycle late is right-hand toward +Z and left-hand toward −Z
  (36.1 dB between the hands, axial ratio 0.27 dB); reversing the phase swaps
  them; one dipole alone reads linear. Tutorial 41 walks through it.
- **openEMS**, `polarization_openems.py`: a single-feed crossed dipole whose
  hand follows from which arm is the longer one (26 dB between the hands,
  axial ratio 0.85 dB), and the tutorial patch (linear, cross-polar 37 dB
  down within 30° of boresight).
- **Palace**, `palace_farfield.py`: a real Palace run of a Z dipole reads
  E-theta with E-phi 34 dB down, and closed-form files written in Palace's
  format read the hand they were written with. ⚠ There is no live circularly
  polarised Palace solve behind the hand: it rests on Palace's documented
  phasor convention.

The arithmetic and the file format are held by `polarization_math.py`, which
needs no solver.

## 6c-3. Dish feeds: the round waveguide port and the Dish Feed tab

**A round waveguide port (openEMS).** A feed horn or a pipe feed is driven by
the wave inside its guide, not by a probe. Set a port's `PortType` to
**CircWaveguide** to launch and absorb the **TE11** mode of a round guide:

1. Draw the guide as metal (a pipe, closed at the back or simply long enough).
2. Draw a flat **round face** across the bore where the port should sit, a
   quarter of a guide wavelength or more in front of a closed back wall.
   Select it → **Lumped Port** → `PortType` = `CircWaveguide`.
3. `PropagationDirection` is the way the wave travels (along the guide, toward
   the mouth). `Direction` is the way the electric field points on the axis,
   and must lie ACROSS the guide: it sets the feed's polarisation.
4. Sweep above the mode's cut-off. For a bore of diameter D the TE11 cut-off
   is 175.7 / D GHz with D in millimetres (8.70 GHz for a 20.2 mm bore). As
   with the rectangular port, samples below cut-off are left out with a NOTE.

The port's reference impedance is the mode's own, so |S11| reads the mismatch
of whatever the guide feeds (a horn, a lens, an open end) and nothing else. A
face that is not round within 1 % is refused, naming the rectangular port; so
is any mode but TE11, which is the one this port is checked for.

What `circ_waveguide_port_openems.py` holds, and what the reference run
measured inside those limits:

| check | the gate requires | reference run |
|---|---|---|
| openEMS's own round port on a matched pipe (run directly, not through EMStudio's deck) | \|S11\| below −15 dB, power carried through within 3 % | −26.5 dB, 99.8 % |
| a closed pipe, through EMStudio | \|S11\| within 5 % of 1; the cut-off read back within 6 % | within 2 %; 3.1 % low |
| `Direction` turned by 90°, through EMStudio | the far field's polarisation turns with it, the other component over 30 dB down | 69 dB down |
| tutorial 42's open pipe, through EMStudio | every row of that tutorial's table | see the tutorial |

**The Dish Feed tab.** When a run has a far field with its field components
(the same runs that show **Polarisation**), the results window has a **Dish
Feed** tab. It answers what a feed pattern is *for*: how well it would
illuminate a parabolic dish.

- Set the dish's **f/D** (focal length over diameter) and the **feed axis**
  (the pattern's peak by default, or a named axis).
- The plot shows three curves against f/D, with a marker at yours:
  **spillover** (the share of the feed's power that lands on the dish),
  **illumination** (how evenly and how in-phase that power fills the
  aperture, in the wanted polarisation) and their product, the **aperture
  efficiency**.
- The line under the plot gives the rim angle, the three figures, the **edge
  taper** (how far down the feed is at the rim), the polarisation it used
  (linear, or the circular hand found at the peak), the f/D this feed suits
  best, and **where to put the dish's focus**: the feed's phase centre, as a
  distance along the feed axis and, for an openEMS run on a named axis, as a
  point in the model's own coordinates.
- **The feed's match is shown as a figure of its own** (v1.18.0): a fourth
  curve, *aperture × the feed's match*, and a sentence giving the share of
  the offered power the feed reflects and takes in at this frequency
  (1 − |S11|², from the run's own sweep; with other ports in the model some
  of what it takes in leaves by them, and the sentence says so). ⚠ The three figures above describe the **pattern** and do
  not include the match: a pattern does not change when the match does, and
  "aperture efficiency" has no mismatch in it in any textbook. Read the tab
  at the frequency the feed is matched at, or read the fourth curve. If the
  sweep does not reach the pattern's frequency, no match is shown rather
  than a guessed one.

The pattern must cover the whole sphere: a NEC-2 run over a ground plane has
no lower half, and the tab says so instead of guessing one. If the feed's
phase centre cannot be found (the feed axis is usually wrong), the tab says
that too.

The focus position depends on the sense of the solver's far-field phase. It
is checked against a source of known position on **openEMS** (tutorial 42's
pipe) and on **NEC-2** (a dipole drawn off the origin). Palace has no such
live check yet, and the tab says so on a Palace run.

What the figures leave out, and the tab says so: blockage by the feed and its
supports, surface error, and the feed's own loss and mismatch. A dish's real
efficiency is this figure times those. ⚠ A waveguide-fed openEMS run records
no field behind the port plane, so its back lobe is not in the spillover
figure; the tab notes it when almost no power was found behind the feed.

The arithmetic is held by `dishfeed.py`, against the closed forms for cosⁿ
feeds (spillover and aperture efficiency to 0.2 % at three f/D for n = 2, 4
and 8, the textbook 75 % check case, both circular hands, and feeds moved
from 12 mm to 8 wavelengths off the origin, each found there with unchanged
figures).

## 6d. Interactive 3-D visualization

Every results window offers two levels of 3-D:

- **Pattern 3D tab** — the classic gain balloon, colored by dBi. Drag to rotate,
  right-drag or scroll to zoom; every tab also has the matplotlib toolbar for
  pan/zoom/save. Since v1.18.0 it is drawn smooth and lit, with the three
  principal planes as rings (phi = 0 red, phi = 90 green, theta = 90 blue), the
  axes, and the peak named on the colour bar. ⚠ The smoothness is drawing
  only: the surface is interpolated (in power) between the solver's pattern
  samples, every one of which is on it unchanged, and every number the
  window prints is read from the solver's samples, never from the picture.
  The analysed model's edges are drawn over the balloon, like an X-ray, at
  the size they have inside the balloon in the 3-D view; a model of more
  than 600 edges is left out of the picture.
- **Show in 3D View** — puts the results into FreeCAD's own 3-D viewport *next to
  your geometry*, with full native rotate/zoom/pan/tilt navigation: the gain
  balloon (since v1.18.0 with a **Pattern frame** object beside it — the
  three principal rings at the peak's radius and the axes; hide or delete it
  like any other object), the wire path colored by current magnitude, and the near-field |E|
  plane. Each arrives as a colored surface object in the model tree; select it to
  adjust the color scale in its view properties, toggle visibility with the
  spacebar, or delete it. Because they are ordinary document objects, one camera
  drives geometry and overlay together — there is no separate pattern viewer to
  keep in sync.

### Scrolling the pattern across the band

By default a solve computes **one** radiation pattern, at the best-match
frequency. To get a pattern you can scroll, run **EMStudio ▸ Analysis ▸ Pattern
Frequencies…** *before* solving (NEC2 and openEMS; the same dialog also pops up
when you press **Run Solver**).

The dialog opens on the analysis sweep band and a recommended step. Both are
editable:

- **Band** — untick *Use the analysis sweep band* to compute patterns over only
  part of the swept range. The interesting patterns usually cluster around
  resonance, and each one costs output.
- **Step** — the recommendation is a whole number of analysis sweep steps, so
  every pattern lands on a frequency the S11 curve was actually sampled at. Type
  your own and the dialog shows the resulting count, the output size, and where
  the last pattern actually falls if your step does not divide the band evenly.

On NEC2, N patterns cost **one** extra solver run, not N — NEC2 evaluates the
pattern at every step of its frequency card (measured: 201 patterns in
7.18 s). What they cost is disk: about 0.33 MB each. On openEMS they cost
neither: the near-field box is recorded across the whole band in one run, so
each extra pattern is another transform of data already held.

After a multi-pattern solve, the whole results dialog scrubs as one: a
**slider** at the bottom of both pattern tabs (and a combo box at the top)
slides through the solved frequencies, the 2-D cut and 3-D balloon redraw
live, and the S-Parameters, VSWR and Impedance plots each show a **frequency
cursor** — a vertical line with intersection markers and a readout of the
values at the selected frequency. **Click or drag on any of those three plots
to move the cursor** (a trackpad tap works too; since v1.14.0 — before, the
cursor only followed the sliders). It snaps to the nearest **solved** pattern
frequency — five patterns, five positions — because the plots, the pattern
tabs and the balloon must always name one frequency; for finer steps, solve
with a smaller step in Pattern Frequencies…. Everything else follows the
cursor: the pattern tabs, the Currents tab, the 3-D balloon and the viewport
scrubber. The **Loads** tab (a run with lumped loads) is the exception: it
can show every SWEPT frequency, not only the solved patterns, so it has its
own slider and its own red cursor — a pattern change moves it to the
nearest sweep point (it says so), while moving it, or clicking its plot,
does not move the patterns. Its cursor and the S-parameter plots' can
therefore name different frequencies; each says which. If the plot toolbar's **Pan** or **Zoom** button is on, a drag pans
or zooms instead; click the button again to turn it off. With only one solved
pattern there is nothing to scrub, so the cursor stays hidden and a click
does nothing. ⚠ A click on a plot now also re-points a balloon you have shown
in the 3-D view, which rewrites it and marks the FreeCAD document modified.
**Show in 3D View** additionally floats a small **scrubber slider over the 3-D
viewport**: it drives the same shared selection while the dialog is open,
keeps scrubbing the viewport balloon after you close it, and disappears if you
delete the balloon. NEC2's wire currents are solved at every pattern
frequency in the same run, so the **Currents** tab scrubs with the rest and
the 3-D wire-currents overlay follows the selection too, labelled with its
frequency.

Both the **Pattern** and **Pattern 3D** tabs then grow a **Frequency** picker,
and **Show in 3D View** exports whichever frequency the picker is on — the two
tabs and the viewport always agree.

### Gain or directivity — and why a re-run differs a little (openEMS)

An openEMS pattern is **gain**: directivity times the radiation efficiency,
the efficiency being the radiated power over the power the port accepts. At a
frequency where the port accepts almost none of the incident power — a badly
matched band edge — the run cannot measure that efficiency: the accepted power
is then the small difference of two near-equal numbers. On the shipped 2.4 GHz
patch's lowest frequency (the port accepts 0.1 %) it came out anywhere from
0.24 to negative from one run to the next, and the "gain" with it, 13.7 dB
apart. **Since the next release** such a pattern is reported as
**directivity** — a real quantity, steady there to 0.5 dB, and an upper bound
on gain. The Pattern tabs and the PDF report then say *Directivity*, not
*Gain*, and a note under the summary lists those frequencies and how much of
the incident power the port accepts at each. (The 3-D view's balloon still
names its colour scale *Gain_dBi*; the tab titles are the ones to read. Palace
patterns are always directivity and are titled so.)

The threshold follows the solver's `EndCriteriaDB`: the port must accept at
least **20 %** of the incident power at the default −40 dB, **2 %** at −60 dB,
**0.2 %** at −80 dB. A deeper end criterion therefore gives more of a band a
measured gain, for a longer run. Inside any usable band (VSWR below about 18)
nothing changes. A run whose power budget does not close (more power radiated
than accepted — a port whose numbers are not the accepted power) also falls
back to directivity, and that one is an amber **warning**; so is a frequency
where the radiated power itself came out not positive — no valid pattern at all,
usually where the excitation pulse has almost no energy.

**Re-running the same model gives slightly different numbers.** openEMS checks
its end criterion only every few seconds of wall-clock time, so where a run
stops depends on how busy the machine is at that moment; the fields themselves
are computed identically (a run forced to stop at the same timestep repeats bit
for bit). On the shipped 2.4 GHz patch at the default −40 dB, from one run to
the next: S11 moves by up to about 0.02, the best-match depth by a few tenths of
a dB (−10.1 to −10.7 dB, always at the same frequency), the gain at resonance by
about 0.2 dB, the directivity by 0.001 dB. `EndCriteriaDB` −60 dB cuts that
about tenfold. Compare two models by their directivity and resonance, not by
the last digit of a gain. (openEMS's development version already checks on a
fixed timestep schedule; once that is released, runs will repeat.)

### Warnings and notes about the run

Under the summary line the dialog lists what the solver said about **this**
run (openEMS, since v1.14.0 — before, these went only to FreeCAD's Report view,
where they scrolled away under the solver log). **Warnings** are amber with ⚠
and mean the numbers above may be wrong — for example, openEMS stopped at
`MaxTimesteps` before the field energy fell to `EndCriteriaDB`. **Notes** are
plain text and say what a number is worth or what was left out of the model —
parts left coarse, samples below a waveguide cut-off, a reference that reached
nothing, an STL defect. A repeated line is shown once; past four of either
kind the rest are counted, and hovering over that line shows them all. They
are also in the Report view (a part label with non-ASCII characters shows `?`
in the dialog; the Report view has the original). A run with nothing to say
shows nothing here, so NEC2, Elmer and Palace results look exactly as before —
except that a NEC2 run with a **lumped load** notes where each load landed
(wire, segment, impedance at mid-band; see §6k²) and, in one more line, what
each load carries — and gets an amber **warning** when the load read-out's
run-time check refuses a frequency, or the read-out cannot be built at all
(see *What each load carries*, §6k²) — and one where a wire END
is drawn onto the middle of another wire notes that NEC-2 has left the two
**unconnected** (see *Wires that touch in the drawing but not in NEC-2*,
below) — that note comes first — and one whose wire end was drawn a hair off
a ground plane notes that it was written ON it (*A base drawn a hair off the
ground plane*, below).
⚠ The PDF report does not list them.

### When the VSWR plot looks empty

It is not empty — read the line under the tabs. The VSWR tab uses the familiar
linear 1–10 scale while the curve fits in it, and switches to a **log scale**
when nothing in the band comes close to a match, annotating the minimum. An
electrically small antenna with a fraction of an ohm of feed resistance can sit
at a VSWR of several hundred across the whole sweep; that is a real answer, and
it means the antenna needs a matching network (see the **System Matching
Designer**), not that the solve failed.

### The thin-wire warning

NEC-2 models a conductor as a centre line plus a radius, and its kernel is
derived assuming a segment is long against that radius — roughly 8 radii or
more. It returns a number either way and never mentions the limit. If a deck
falls under it, EMStudio says so beneath the result plots. Fixes, in order of
preference: a thinner conductor, a coarser wire path (fewer, longer chords), or
a solver that meshes the volume (Elmer 3-D, Palace).

### Wires that touch in the drawing but not in NEC-2

*Tutorial 39 (`docs/TUTORIALS.md`) walks through this on the shipped dipole.*

NEC-2 joins two wires only where segment **ends** meet, on the wires' centre
lines. EMStudio divides every edge into segments for you, and an edge's own
ends are always segment ends — but a point part-way along an edge usually is
not. So a wire whose end is drawn onto the middle of another edge is, to
NEC-2, a loose end lying against that wire: **not connected**. NEC-2 gives no
warning (only a 0 in its segmentation table shows it). The run still solves,
and a loose wire beside a driven one still picks up current by coupling, so
the result can look plausible for a structure you did not draw.

When you press **Run Solver** on a NEC2 analysis (and on the Element and
Matching Designers' verify runs), EMStudio checks every wire end for this and
adds a note to the results — first, above any other note — and to the Report
view, naming both edges, the point in mm, and the fix. The **Antenna
Isolation Matrix** runs the same check on its own decks: the note is the
first of the NOTE lines that end its summary (and, run from the co-site
calculator's **From NEC2 matrix…** button, at the head of that dialog's
Report tab). The Pro **Array Designer** lists it among its verify warnings,
after any element-direction warning; its own Verify builds clean
side-by-side dipoles, so there it appears only for elements drawn
overlapping, or when `drive_array` is run from a script on your own
document. In both, every port's edge counts as fed, Excited or not, so an
end on a port's feed segment gets the feed advice below. Their decks can be
segmented differently from Run Solver's (every port's edge an odd segment
count, no thin-wire cap), so the segment numbers in their note can differ
from Run Solver's for the same drawing — and occasionally one notes an end
the other's deck happens to join. Each note describes the deck it is
printed beside:

* **Make the junction a vertex.** Draw the wire that is landed on as two edges
  meeting at that point (a Draft Wire with a point there, or two lines), and
  keep **both** edges in its material — a material that names the old single
  edge does not reach the new ones. Both edges then END there, and NEC-2 joins
  all three.
* **A feed or a lumped load** sits in the middle of a segment (the centre of
  its edge, or the base segment of a monopole fed on a ground plane — of a
  curve standing on it, the base segment of its foot chord), where no
  wire can join it. Give the feed (or the load) its own short edge and join the
  other wire at one END of that edge. This is the coax-shield trap in §6k².
* **On the centre line, not the surface.** An end drawn on the surface of a
  thick conductor — a top-hat wire from the rim of a 200 mm mast — is beside
  the wire NEC-2 models, not on it, and the note says how far off it is. Draw
  the end on the centre line, at a vertex.

What counts: an end whose distance from the other wire's centre line is less
than the two wires' radii added (the conductors drawn **overlap**), anywhere
along that wire including its ends. Conductors that only **touch**, like the
turns of a close-wound coil, are not noted — insulated wires do touch (but
nec2++ refuses turns that touch: see *Wires nec2++ refuses*, below).

Two wires that run ALONG each other — one drawn on top of another, or
overlapping along a line by more than the wire's radius — are not noted:
NEC-2 solves that, without an error, into a meaningless answer, so Run
Solver stops instead (see *A wire drawn twice, or two wires in the same
place*, below). An end drawn up to one radius INTO another wire,
overlapping its end along its line, is still this note's case.

Cases the note does not cover:

* Two wires that **cross** (neither ending at the crossing) are not joined
  either, and EMStudio says nothing, because an insulated crossing is a real
  thing — in nec2c. nec2++ 2.3.4 (EMStudio's Windows engine) refuses a
  crossing outright, and Run Solver then stops before the run; see *Wires
  nec2++ refuses*, below.
* An end drawn a hair **past** another wire's end, along or beyond its line
  — closer than the radius but further than NEC-2's tolerance (a thousandth
  of a segment) — is also a free end and is not noted. Snap the vertices
  together. (If it is within ONE of the two ends' tolerances but not the
  other's, NEC-2 cannot solve it at all, and Run Solver stops with a message
  instead — see *Connections NEC-2 cannot solve*, below.)
* An end that lands on a segment boundary by chance is joined at that segment
  count (by nec2c; nec2++ on Windows refuses it, and Run Solver stops it
  before the run — see *Wires nec2++ refuses*, below). The note then stays
  silent, and appears if another sweep or
  `SegmentsPerWavelength` moves the boundary. A vertex is joined at every
  segment count.

(Measured on nec2c 1.3.1, and on nec2++ 2.3.4, the Windows one-click engine,
which joins wires the same way. ⚠ nec2++ goes further: it refuses outright
a model in which any wire ENDS part-way along another or crosses it, even
where nec2c joins the end at a segment boundary — and for EMStudio's
Windows build EMStudio stops such a model before the run; see *Wires
nec2++ refuses*, below. Making the point a vertex of the other wire, as
above, satisfies both engines.)

### Connections NEC-2 cannot solve — stopped before the run

Each segment end joins the FIRST other segment end NEC-2 finds within a
thousandth of the end's OWN segment length, and a junction works only if the
ends point at each other all the way round. Two ends that nearly meet, one on
a long segment and one on a short one, can be close enough for one and not
for the other: NEC-2 then joins them from one side only, and it cannot solve
that — nec2c stops with "SEGMENT CONNECTION ERROR" (in its output file only;
EMStudio used to show "nec2c exited with code 255" and nothing else) or never
finishes. The same goes for a wire that goes below the ground plane and one
lying in it.

EMStudio works this out from the deck before it starts nec2c, and **Run
Solver** stops with a message naming both edges, the points in mm, how far
apart they are and each side's tolerance — and the fix:

* **Snap the two ends together** — draw both edges to one shared vertex.
* If one of the points is part-way along an edge (a point where EMStudio
  divides it into segments, not a vertex you drew), **make it a vertex** of
  that edge — two edges meeting there, both kept in its material — and draw
  the other end to it.
* If they are not meant to touch, move them further apart than the larger
  tolerance (the message gives it).
* Keep every point at **z >= 0** over a ground plane, and lift a wire lying
  along it — NEC-2 cannot model a wire lying in the ground.

The Antenna Isolation Matrix and the Pro Array Designer stop the same way.
(The rule is read from nec2c's own source and checked against nec2c run by
run; nec2++, the Windows engine, was measured to connect wires the same way,
and fails on every model this check stops.)

### Wires nec2++ refuses: an end on another wire, a crossing

nec2++ 2.3.4, the NEC-2 engine EMStudio installs on Windows, checks the
wires for INTERSECTION before it solves anything, and refuses the model
where nec2c would run it:

* a wire that **ends part-way along another** — even exactly on a segment
  boundary, which nec2c joins as a junction;
* two wires that **cross** — the turns of a coil drawn touching or closer
  (pitch at or under the two radii added) among them;
* a wire that **runs inside another** (overlapping, or so short beside a
  thick wire's end that the middle of its end segment is inside it).

When the engine Run Solver would start is that build — EMStudio tells it by
the executable's SHA-256, not its name — EMStudio checks this first and
stops with a message naming both edges by Label, the point in mm and the
fix; the Antenna Isolation Matrix and the Pro Array Designer the same way.
The check is nec2++ 2.3.4's own, read from its source and held to nec2++'s
verdicts on 1,196 models: it refused all 372 nec2++ refused and none of the
824 it did not — a match on every one tried, not a proof.

* **An end on another wire** — make that point a vertex of the other wire
  (draw it as two edges meeting there, both kept in its material), so the
  wires meet END to END, which both engines join. An end that is not on the
  centre line must be drawn onto it.
* **…on a wire that carries the feed (or a lumped load)** — anywhere along
  it: a port feeds the middle of the edge it names, so splitting that edge
  in two would move the feed. Draw it as THREE edges instead: a middle one
  carrying the port, centred where the feed is now and ending at the
  junction, and one each side. Inside the feed's own segment, give the feed
  its own short edge and join at one END of it (the forum shield-wire
  case). A whip fed at its base can be split as usual — keep the port on
  the piece that stands on the ground (a curved whip standing on the
  ground is fed at its foot, so the same holds for it).
* **A crossing** — if they should join there, make the point a vertex of
  BOTH; if not, re-route one so the centre lines pass more than the two
  radii apart. A coil whose turns touch: more pitch, or a thinner radius.
* **Wires inside each other** — draw them so they meet only end to end and
  part at an angle.
* **An edge too short for the deck** — shorter than six significant figures
  can write where it is (1 µm at 1 m out, 1 mm at a few hundred metres): it
  is zero long in the deck, and nec2++ then refuses wires far from it. The
  message names it; lengthen it or remove it.

How close counts is nec2++'s rule, not a single distance. With 1 mm
wires, measured: an end stopping short of another wire's centre line along
its own direction is refused within 1 mm (the other wire's radius) and
runs at 1.1 mm; an end beside the centre line is refused within 2 mm (the
two radii added) and runs at 2.1 mm; an end oblique to it can be refused
from further (up to 2.24 mm by the rule; 2.17 mm measured); a wire ending
on the centre line within 1 mm of the other wire's END is two ends
meeting, and runs. The message gives a clearance that is always enough:
twice the two radii added. An end that nec2++ accepts but that lies inside
the other conductor still gets the junction note above.

Another nec2++ — one built from source (EMStudio's macOS hint suggests
building it; necpp's current master tests intersections differently, by its
source, though it still calls itself 2.3.4), a distro package — is not
checked first: if it refuses the model, its own message arrives as the
run's error, with the junction notes after it.

If a Run Solver or Isolation Matrix run fails — the engine stops with an
error, or reaches the time limit — and the model has junction notes, the
error now ends with them, after the engine's own words.

### A wire drawn twice, or two wires in the same place

A wire that is in the model twice — one edge listed by two materials (or
by one material twice: the whole object and its Edge1), a copy left on top
of the original, a line drawn twice in a sketch — is written as two wires
in the same place, and NEC-2 solves that WITHOUT any error into a
meaningless answer: a 1 m dipole that reads 66.7 - j24.8 ohm alone reads
about 0 - j0.0002 ohm drawn twice (140 MHz), on nec2c and nec2++ alike. It
is not always near zero: a 2-element Yagi whose reflector is drawn twice
reads a plausible 17.0 - j37.8 ohm instead of 20.0 - j6.0. Two wires
overlapping along a line do the same — their answer depends on where
EMStudio's segments happen to fall, not on what you drew.

So **Run Solver** stops before the run (as do the Antenna Isolation Matrix
and the Pro Array Designer — the Isolation Matrix writes an edge listed
twice once, and refuses only copies and overlaps — and Pro RF Direction
Finding's Verify, for two ring elements in one place), naming both edges,
where and how long, and the fix:

* **An edge listed twice** — remove it from one of the materials (a wire
  belongs to ONE material), or remove one of the two references to it.
* **A copy, or a line drawn twice** — delete one of them, or remove it from
  its material. A copied arc is one line, however it was cut.
* **Two wires overlapping** — if they are meant to join, trim one so they
  meet END to END at a shared vertex (NEC-2 joins wires only where their
  ends meet); if one is a stray copy, delete it.
* **A wire lying inside another** — delete it, or move it so the two centre
  lines are at least the two radii added apart (the conductors then touch;
  better, several radii).
* **A curved edge running along itself** — a coil whose turns are closer
  together, centre to centre, than the wire's radius (measured square to
  the wire, so a pitch of exactly the radius is too close): give it more
  pitch, or a thinner radius.
* **Two wires apart in the drawing but in one place in the deck** — far
  from the origin the deck's six significant figures step in whole
  millimetres (10 mm at 1,234 m): move the model nearer the origin.

What counts: one wire's centre line runs INSIDE the other's conductor —
nearer than the larger of the two radii to its centre line — along a
stretch that ends at a wire end on BOTH sides (a vertex you drew, not a
point where the two part), longer than that radius; or the two are copies
of each other, however short. A curve is followed from chord to chord
(the points where EMStudio cuts it are not wire ends); a polyline's links
are judged one by one. Judged on the deck's six figures, like every check
here.

Not refused: wires that touch (centre lines two radii apart — a
close-wound coil's turns); wires that meet at a point and part before
either ends — a V, a fan, a T, a crossing, two arcs from one vertex; an end
drawn up to one radius into another wire's end (the junction note above
says it is not connected). ⚠ A coil whose turns are closer together than
the wire's radius IS refused, although NEC-2 returns a steady answer for
it: its turns are inside each other, and NEC-2 solves them as nearly
shorted turns. ⚠ Wires that meet or cross at a very small angle (under
about 2 degrees), a curve that leaves along another wire and bends away,
and a copy nudged so that it never meets the original (one end inside its
conductor, the other drifting out) are not refused, but their answer
depends on the segmentation — a near-copy reads a near-short, like a copy.
Only the junction note flags the near-copy: if it is a stray, delete it.
Keep wires that should be separate at least a few degrees, or the two
radii added, apart. Two polylines leaving one vertex at a small angle are
judged link by link and can be refused where the same arcs are not.

(Measured on nec2c 1.3.1 and nec2++ 2.3.4: 863 models, most at five
segment counts.)

**RF Direction Finding (Pro) — Verify.** The live manifold is built from
vertical dipoles of a fixed 0.5 mm wire radius, one NEC-2 run per element,
and its decks get these checks. On a small ring at a high frequency — 16
elements at R = 0.05 lambda from about 11.7 GHz, 5 elements from about
35 GHz — two elements end up closer together than that radius. NEC-2 used
to solve that without an error, and the manifold was built from the result
with nothing to warn (element 1 a near-short, 1.2e-05 + j0.23 ohm at
15 GHz). Now Verify stops before any run, after its prompt to approve the
solves, and names the closest two (E1 is the element at bearing 0). Use a
larger ring radius or fewer elements. From a script, `manifold_from_nec2`
also refuses elements NEC-2 would join into one conductor (closer than
1/1000 of a segment: 2.27 mm at 3 MHz with 21 segments) and elements the
deck's six figures put on top of each other far from the origin. Below one
radius apart is refused; between one and two radii the conductors still
overlap and nothing refuses it. Above about 1.7 GHz the 0.5 mm wire is
also thick for its segments (shorter than 8 radii), so read a
high-frequency manifold as a rough guide.

A Verify's manifold belongs to the ring it was solved for. Change N, R, the
bearing grid or the frequency (on any page — the box is shared) afterwards
and its dashed NEC-2 curve leaves the plot, the Verify log saying why;
switching pages, or the other pages' own inputs, keeps it. Verify again for
the ring now set.

### A base drawn a hair off the ground plane

With a ground plane, EMStudio feeds a monopole whose base is within **1 mm**
of z = 0 at its base, as standing on the ground — and, since v1.15.0, a
**curve** standing on the ground (a bent whip, a helical whip drawn from
z = 0) at its **foot**: the base segment of the chord at the vertex it
stands on. Until then a curve was fed on the chord nearest its middle, a
gap in mid-air (a quarter-arc whip read 48.6 − j7.0 Ω at 150 MHz instead
of 23.7 − j3.2 Ω). Where a wire leaves a curve's foot level, the ground
snap below HOLDS it (its note says so) and the curve is fed as a straight
wire standing there is: at its foot within 1 mm of the plane, at its
middle over 1 mm. A closed loop (a circle) never counts as standing on
the ground, wherever its seam: it is fed at its middle, as in v1.14.0. A
curve standing on the ground at BOTH ends (an arch) with the EXCITED port
on it is refused: redraw the arch with the foot you mean to feed as a
short straight edge of its own, in place of that end of the curve — or
with a short straight edge in place of its top — and put the port on
that. NEC-2 grounds an end only
within a thousandth of its own segment length — 0.091 mm on a 1 m whip of 11
segments — so a base drawn 0.15 mm up used to FLOAT in NEC-2, fed beside the
ground: measured on that quarter-wave whip, Zin 56.9 - j3614 ohm instead of
40.5 + j23.7, with no warning. Drawn 0.15 mm under, nec2c refused it.

Now such a base is **written ON the plane** (z = 0) — fed or not, so a
parasitic element's base too — every wire end at that point moves with it,
so a sloper drawn from the whip's base stays joined, and the results say
so, with the point as drawn and NEC-2's tolerance. Only a base moves: a
vertex you drew, with a wire rising from it and none coming down to it —
never a point where a curve (a helix starting on the ground) is cut into
straight pieces. If a wire leaves the base LEVEL (a radial drawn along the
ground), the base is not moved — that wire would then lie in the plane,
which NEC-2 refuses — and the note says it was NOT written on the plane:
draw the base at z = 0 with every wire rising from it, or lift the whole
junction clear of the ground. The
reverse happens on very long segments: a 40 m vertical of 5.7 m segments
drawn 2 mm up is grounded by NEC-2 anyway (it allows 5.7 mm), so it is
written at z = 0 and fed at its **base**, not at its centre. Nothing to fix;
draw the base at z = 0 and the note goes away. A wire lying along the ground
is not moved (if NEC-2 cannot model it, Run Solver says so). The Antenna
Isolation Matrix and the Pro Array Designer write bases on the ground the
same way (the Isolation Matrix lists the notes in its summary — and the
co-site calculator's **From NEC2 matrix…** button at the head of its Report
tab — the Array Designer among its verify warnings).

### A conductor drawn as a SOLID, or as a wire of several edges, standing on the ground

NEC-2 cannot solve a solid. When an analysis points at one, Run Solver
offers **Build the wire model and run**: it traces the conductor's centre
line as a chain of short straight edges, takes the radius from the
cross-section, and points your material and port at the result (Antenna
from Selection does the same for a new analysis, and uses a wire or curve
you drew as it is). Where the port EMStudio places goes:

* **in free space**, on the MIDDLE edge — a centre feed;
* **over a ground plane, with one end of the wire standing on the ground**,
  on the END edge standing there, fed at its base: a whip is fed at its
  **foot**, as the same whip drawn as one curve is, and a rod or an
  inverted L at its base. The message says so: "port 'EMPort' moved to
  Edge1 — the edge standing on the ground, so the wire is fed at its
  foot, as a curve standing on the ground is". Until v1.15.0 it went on
  the middle edge here too — a helical whip
  fed 240 mm up read 43.0 + j189.9 Ω at 100 MHz instead of 32.7 + j128.8 Ω;
* **both ends on the ground** (an arch), **lifted**, a foot floating above
  the plane, a **closed** wire, or edges that do not run end to end: the
  middle edge, as before.

"Standing on the ground" is judged exactly as for a curve's foot (above):
draw the solid's end cap, or the wire's end, on z = 0. Antenna from
Selection makes a free-space analysis, so it feeds the middle edge; give
its solver a ground plane and Run Solver (and the System Matching
Designer's antenna sweep, and the Antenna Isolation Matrix) moves the port
to the foot before the run (and back in free space), saying so in the
Report view, with why: the port EMStudio placed follows this run's ground
plane — for a wire model built from a solid and for a wire of several
edges you drew yourself (an inverted L drawn as two edges is then fed at
its upright's base, not at the centre of its top). It moves only the port
EMStudio placed, while it is still where EMStudio put it — move it
yourself and it stays (once a run has seen it moved; moved away and back
to that same edge between two runs, it is still taken for EMStudio's) —
and never edits the wire you drew. A port with a load or a transmission
line you attached on its edge is left where it is, and the Report view
says why: moving it would leave them behind — move them with the port
yourself to feed the wire at its foot.
### Show pattern in 3-D view from the designers

The **Element Designer** and the **Array Designer** (Pro) carry the same button,
labelled **Show pattern in 3-D view**. It stays greyed out until a **Verify** has
actually produced a far field: a predicted array factor is not a measured
pattern, and EMStudio will not draw a balloon the solver never computed. The
balloon is sized to the geometry it sits beside, so an eight-element array gets
an array-sized pattern rather than the fixed 100 mm one that suits a single
patch.

A Verify belongs to the design it solved. In both designers any real change
after it greys the button out again and the Verify tab (the Array Designer's
Verify log) says why — in the Element Designer: f0, an input the family's
design reads, a typed Length or its Reset, another family, a service preset
that moves f0. Verify again to solve the design on
screen. Pressing Enter in an input with nothing changed keeps the Verify.

**What the balloon's SIZE means — and does not.** Gain is dimensionless: a
far-field pattern has no size in millimetres, and every EM tool draws it at an
arbitrary scale. What is real is the **shape** and the **colour**:

- the **radius** is the gain in dB above a 30 dB floor, normalised so the peak
  sits at the balloon's full radius and a null collapses to the centre — so the
  lobes, nulls and beamwidth you see are the true pattern;
- the **colour** is genuine `Gain_dBi`, so the legend is the actual measured
  gain;
- the **overall diameter** is a drawing convention. EMStudio scales it to the
  antenna's own size so the balloon surrounds the model instead of hiding
  inside it.

Read the colours for numbers and the shape for directivity. Do not read the
diameter as a distance.

**If the balloon appears in the tree but nothing is drawn**, the far field
could not form a surface. EMStudio now refuses to write an empty overlay and
tells you why instead, but two causes are worth knowing: a **single-cut**
pattern (one theta or one phi row) cannot make a 3-D balloon — use the Pattern
tab's 2-D polar plot; and a run that produced no finite gain values has nothing
to draw. Overlays are ordinary objects, so old ones from earlier runs stay in
the tree until you delete them.

The Array Designer's "Show pattern in 3-D view" rebuilds the verified array's
wire geometry into your active document (grouped, so you can delete it as one
thing) and centres the balloon **on the array itself** — the same constructor
that built the solved geometry draws the displayed one, so the two cannot
drift. Element Designer patterns and the Results-dialog overlays are likewise
placed relative to the geometry they came from.

## 6e. Tutorial: induction heating & wireless power (Elmer magnetics)

Phase 3 adds low-frequency magnetics: eddy currents, induction heating, and
coil-to-coil coupling, solved by **Elmer FEM** (detected via Detect Solvers;
needs `gmsh` + the CSC `elmerfem-csc` package). The geometry class is
**axisymmetric**: coaxial cylinders, tubes and rings centered on the Z axis —
exactly the round-billet/round-coil class commercial induction tools focus on.

**Induction heating in 60 seconds:**

1. **Template: Induction Heating** — an aluminum billet (r=15 mm) inside a
   20-turn work coil carrying 200 A peak at 2 kHz appears, with the material,
   the Coil Excitation, and the Elmer solver already configured.
2. **Run Solver** (~10 s). The results dialog reports the **billet Joule power
   [W]**, the coil's **effective inductance** and the **reflected resistance**
   (the series resistance the workpiece presents to your tank circuit —
   exactly `2·P/I²`).
3. **Show Fields in 3D** loads the solved B field / current density / Joule
   heating onto the geometry in the viewport (it's a `FemPostPipeline` —
   pick the field and color scale in its view properties).
4. **Save PDF Report** produces a build-house document: the r–z cross-section, the |B| field map, and the powers / coil L·R / temperature (WPT runs get the L1/L2/M/k coupling table).

Edit the billet `Conductivity` (S/m), the coil `Turns`/`Current`
(peak amps), or the sweep frequency and re-run. Set `FrequencyPoints` > 1 to
sweep P(f) and L(f) — points solve in parallel.

**Wireless power / coil coupling:**

1. **Template: WPT Coil Pair** — two 10-turn coils (mean radius 50 mm,
   2×2 mm cross-section) facing across a 20 mm gap.
2. **Run Solver**. With 2+ coils the backend automatically runs per-coil
   excitations and reports the full **inductance matrix (L1, L2, M)** and the
   **coupling coefficient k = M/√(L1·L2)** — the number that sets your
   resonant-link efficiency budget.
3. Move a coil (edit its Placement or re-create with a different gap) and
   re-run for k vs distance — or use **WPT: Sweep Coil Gap** to solve a whole
   range of gaps in one click and get the **k(gap) curve** (with CSV export).
   This is the parametric-study payoff: the physics rides on the geometry, so a
   sweep is just a loop of re-solves.

**Your own geometry:** model coaxial solids (Part Cylinder for billets; the cut
of two cylinders for a coil ring), assign a **Conductor** material (set
`Conductivity`; `RelPermeability` for magnetic parts) to workpieces, mark coil
rings with **Coil Excitation** (turns, peak current), add the **Elmer Magnetics
Solver**, Run. Currents are PEAK amplitudes; powers are time-averaged watts.

**Temperature (steady state):** the induction template also solves the billet
temperature — Joule heating in, convection h·(T−T_ambient) out on the body
surface. `SolveThermal` lives on the Elmer solver (with `AmbientTemperature`
and `ConvectionCoefficient`); the workpiece material needs
`ThermalConductivity` (W/m·K). The dialog reports T_max/T_mean per body and
the temperature field ships in the 3-D viewport VTU. It's the *equilibrium*
temperature: a free-air steady state of a real induction load can be
enormous — that is physics, not a bug; use a realistic cooling h (forced air
~50–300, water ~500–5000 W/m²K).

**Heating over time (transient):** flip `TransientHeating` on the Elmer solver
to get the temperature *rise* curve instead of only the equilibrium — set
`HeatingTime` (seconds) and `HeatingSteps`, and give the workpiece material a
`Density` (kg/m³) and `SpecificHeat` (J/kg·K) (the template ships aluminum
values). The field is solved once and the heat equation is stepped in time
(with σ(T), below, it is re-solved every step); the
report gains a heating-curve page and the results dialog notes the final
temperature and time. This answers "how hot, how fast" for a real IH cycle.

**Thermal depth (optional knobs):** `SurfaceEmissivity` on the Elmer solver
(with `RadiationTemperature`) adds grey-body **radiation** on top of
convection; `ThermalConductivityTempCoeff` (β) on the material makes
**k(T)** = k·(1 + β·(T − ambient)); and `ConductivityTempCoeff` (α) makes the
electrical conductivity temperature-dependent, **σ(T)** = σ/(1 + α·(T −
ambient)) — copper/aluminum α ≈ 0.004/K. σ(T) turns the solve into a genuine
two-way **coupled Joule** problem (the magnetic field and the temperature
iterate to a self-consistent state — a hot workpiece conducts less, so the
heating self-limits); it needs `SolveThermal` on and `ThermalConductivity`
set. All three default to off/0 and change nothing until you set them.

**Nonlinear iron (B-H saturation):** give the material a B-H curve via
`BHCurveB` (tesla) and `BHCurveH` (A/m) — paired lists, **B first**, starting
at 0, strictly increasing, ~40 points sampled roughly *uniformly in B* (the
workbench rejects malformed or column-swapped tables — a swapped table would
otherwise run silently wrong). The curve replaces `RelPermeability`. Two ways
to use it:

- **Static (DC)** — set the Elmer solver's `AnalysisType` to *Static (DC)*:
  exact nonlinear magnetostatics for gapped inductors, chokes and
  electromagnets. You get the B-field map and each coil's inductance **at its
  operating current** (drive it harder and watch L droop as the core
  saturates). The frequency sweep is ignored; there are no eddy currents,
  Joule heating or thermal results at DC (the solver says so if you ask).
- **Harmonic (AC)** — the default chain accepts B-H too, as an
  **effective-permeability approximation**: Elmer adapts the local
  permeability to the *peak* flux-density amplitude each iteration. Power
  and inductance reflect saturation, but the waveform stays sinusoidal — no
  harmonic distortion is modeled. For waveform-accurate saturation use the
  Static mode (or a future transient mode).

*Honest limits:* AC B-H is the peak-|B| effective-µ approximation above (no
waveform distortion, no hysteresis loss). Non-coaxial geometry needs the
3-D mode below (the axisymmetric analyses reject it with a clear message).

**General 3-D magnetostatics (any solid):** set the Elmer solver's
`AnalysisType` to *3-D Magnetostatic (DC)* and the axisymmetric limit is
gone — every referenced solid is meshed as-is (WhitneyAV chain, validated
against closed-form coil fields at −0.6 % and the measured TEAM Problem 7
benchmark at 2.8 % RMS). Mark any coil solid (racetrack, bent, off-axis —
not just rings) with **Coil Excitation**; it is driven by N·I ampere-turns.
Set the coil's `Axis` to the direction its current circulates AROUND — a
wrong axis silently corrupts the drive. Try **Template: 3-D Solenoid
(Magnetostatic)** — a tube coil that solves in ~30 s — then swap in your own
coil shape. Results: the **B-field map** in the 3-D viewport ("Show Fields
in 3D").

**Open conductors (free ends).** Elmer has to be TOLD whether the current
path closes on itself; it cannot see it, and declaring a closed path over a
conductor with free ends does not fail — it quietly under-delivers current
and every field is wrong by that factor. So if your conductor has two ends
— a C-shape, a hairpin, a split ring, a helix whose ends are not joined —
**untick the coil's `Closed`**. EMStudio then finds the two terminal faces,
tells you which ones it picked and where, and drives the current in through
one and out of the other. Name them yourself with `StartFace`/`EndFace` if
the automatic choice is wrong. Validated against the exact arc field
`B = µ0·I·φ/(4πR)` at −0.79 %.

One thing to watch, because the two cases genuinely differ: on an **open**
coil the current you ask for is the current in the CONDUCTOR, and the
solid's own winding multiplies it. A 6.4-turn helix asked for 100 A
therefore delivers ~644 ampere-turns. EMStudio measures how many times your
solid winds, reports it, and warns you if `Turns` would multiply it a
second time — for a single drawn conductor leave `Turns` at 1 and let the
geometry supply the turns.

Notes: coil bodies must not touch each other or the air boundary; a closed
coil's circulation sense is chosen by the solver, so if the field comes
out inverted simply toggle the Coil's `Reversed`; there are no
eddy/thermal quantities at DC. Coil **inductance** is reported from the
stored field energy (L = 2W/I², validated −1.75 % against the analytic
loop). `MeshSizeBodies` defaults from your conductor's own smallest
feature, not its bounding box, so the conductor gets ~2 elements across
it; set it explicitly to converge further.

## 6f. Tutorial: resonant-cavity modes (Palace FEM)

Phase 4 adds full-wave finite-element analysis via **AWS Palace** — the first
slice computes the **resonant modes** of a cavity (needs `palace` + `gmsh`; see
Detect / Install Solvers).

1. **Template: Resonant Cavity** — a 40×20×60 mm air-filled box with PEC walls
   and a Palace eigenmode solver appears.
2. **Run Solver** (~1 min at the default FEM order 2). The results table lists
   the resonant **frequencies (GHz)** and **Q** of the lowest modes; the
   fundamental (TE101) is ~4.504 GHz — matching the exact closed-form value to
   0.001 %.
3. Edit the box dimensions (or fill it with a dielectric: set the material's
   permittivity) and re-run — the modes scale as you'd expect.

Set `NumModes` for how many modes to compute and `Order` on the solver for
accuracy (2 is fast and already <1 %; 3–4 is spectral-quality but the
preconditioner setup dominates run time).

**Beyond boxes — general 3-D geometry.** The eigenmode solver is not limited to
rectangular boxes. **Template: Cylindrical Cavity** builds a circular cylinder
(R=30 mm) whose fundamental **TM010** mode is ~3.825 GHz (matching the exact
Bessel-function value to 0.25 %). Any closed solid works the same way — draw a
`Part` solid (cylinder, sphere, chamfered box, a revolved profile, …), assign it a
Dielectric material, add a Palace solver, and Run: EMStudio exports the solid to a
BREP, meshes its whole boundary as the PEC wall, and solves. *Honest limits:*
general geometry is wired for **eigenmodes**; driven S-parameter / wave-port
analyses are still box (waveguide) or coax.

## 6g. Tutorial: waveguide S-parameters (Palace wave ports)

The second Palace slice computes **S-parameters** of a waveguide using
**wave ports** — Palace solves the port cross-section's own modal field, so
there's no analytic mode to specify.

1. **Template: WR-90 Waveguide** — a straight air-filled WR-90 X-band section
   (22.86×10.16 mm, 30 mm long) with a wave port on each end and an X-band
   (8–12 GHz) sweep. The Palace solver's `AnalysisType` is set to
   "Driven S-parameters".
2. **Run Solver** (~1 min at FEM order 2). The S-Parameters tab shows |S11| and
   |S21| vs frequency; the matched uniform guide gives |S11| ≈ −90 dB (no
   reflection) and |S21| ≈ 0 dB (lossless), with the S21 phase tracking the
   TE10 propagation constant to a fraction of a degree.
3. Change the length, cross-section, or fill it with a dielectric and re-run.

The guide axis is auto-detected as the solid's longest dimension (the two faces
perpendicular to it become the wave ports).

**Non-box guides (general 3-D).** Driven S-parameter analyses are not limited to
rectangular boxes: draw **any** closed solid (a **cylinder** for a circular
waveguide, a stepped or tapered guide, …), assign it Air and a "Driven
S-parameters" solver, and EMStudio exports it to a BREP and tags its two end faces
as wave ports automatically. The **Template → Circular Waveguide** starts one for
you — a 30 mm-radius circular guide whose dominant TE11 mode cuts off at 2.93 GHz,
swept in its single-mode band (3.0–3.8 GHz); Palace finds the TE11 mode on the
round face with no extra setup.

**Fast wide-band sweeps.** For a dense S-parameter curve over a wide band, turn on
**`FastSweep`** on the Palace solver (works for both waveguide and coax driven
analyses). Instead of one full solve per frequency point, Palace builds a
reduced-order model from a handful of full solves and interpolates the rest — a
WR-90 41-point sweep needs only ~6 full solves and still matches theory at every
point. Raise `FrequencyPoints` for a smoother curve at almost no extra cost;
tighten `AdaptiveTol` (default 1e-3) for more accuracy at the price of more full
solves.

**Adaptive mesh refinement (AMR).** For more accuracy without hand-tuning the mesh,
set **`MeshRefinement`** on the Palace solver to the number of refinement passes
(default **0 = off**). Palace estimates where the solution error is largest,
refines the mesh only there, and re-solves — so degrees of freedom are spent where
they matter instead of uniformly. It works for **both** eigenmode and driven
analyses. `RefinementTol` (default 0.01) lets refinement stop early once the global
error falls below it. Each pass is a full re-solve, so **1–3 passes** is the useful
range (and pairs well with FEM order 2). Example: an Order-1 cavity's fundamental
goes from 0.32 % to 0.074 % of the exact value with 2 passes (the mesh grows from
~2,000 to ~30,000 elements automatically). Leave it at 0 for the fastest solve.

## 6h. Tutorial: microstrip notch filter (PCB S-parameters)

EMStudio simulates PCB microstrip circuits with **trace-aware meshing** so the
S-parameters are physical — the automatic antenna gridder is too coarse for a
sub-millimetre trace, so microstrip runs switch to a finer, dielectric-aware grid.

1. **Template: Microstrip Notch Filter** — a 50 mm, 0.6 mm-wide microstrip line on
   0.254 mm RO4350B (εr 3.66) with a 12 mm open quarter-wave stub, and two
   microstrip (**MSL**) ports for S11/S21 over 0.01–7 GHz.
2. **Run Solver** (~40 s FDTD). The S-Parameters tab shows a deep **S21 notch near
   3.66 GHz** — where the open stub is a quarter guided-wavelength long and shorts
   the line — with a flat passband either side.
3. Change the stub length to move the notch, or the line width to change the
   impedance, and re-run.

**How it works.** Set the openEMS solver's **`MicrostripMeshMode = Auto`** (the
default) on any analysis with an MSL port: the grid is resolved at λ/50 *in the
dielectric*, graded across the strip (~6 cells), and the simulation box hugs the
board so the line terminates cleanly in the absorbing boundary; the ground is the
PEC bottom boundary. Set it to `Off` to force the antenna-scale grid (for
comparison/debugging). MSL ports carry a `PropagationDirection` (along the line)
in addition to the field `Direction` (down to ground).

*Honest limits:* validated for the single-stub notch filter; general microstrip
circuits (bends, couplers, multi-stub filters) and characteristic-impedance
renormalization are follow-ons.

## 6i. Tutorial: coaxial-line S-parameters (Palace lumped ports)

Palace can also drive a **coaxial line** through a **radial lumped port** at each
end — a second S-parameter method alongside the waveguide wave ports.

1. **Template: Coaxial Line** — an air-filled coax (inner radius 0.5 mm, outer
   1.15 mm → ~50 Ω, 20 mm long) with a lumped port on each annular end face,
   swept 2–6 GHz. The Palace solver's `AnalysisType` is "Driven S-parameters
   (coax)".
2. **Run Solver** (~35 s at FEM order 2). The S-Parameters tab shows |S11| and
   |S21|: a uniform line referenced to its own characteristic impedance is
   matched — |S11| well below −20 dB, |S21| ≈ 0 dB — with the S21 phase advancing
   as −βL (β = 2πf√εr/c, no cutoff).
3. Change the radii (to set the impedance, Z0 = (η0/2π)/√εr·ln(b/a)), the length,
   or fill it with a dielectric and re-run.

The coax must be a true annulus (a tube: an outer cylinder with an inner cylinder
cut out), coaxial with the Z axis; the inner/outer **radii are read from the
cylindrical surfaces**, so they stay exact under the GUI. *Honest limits:*
straight coax for now. Microstrip/CPW lumped ports and general 3-D geometry are
**deferred, not next** — they sit in the deferred tier of the roadmap with no
scheduled release. (This manual said "the next Palace slices" until 2026-08-26;
"next" should not stand in a shipped manual for work that is not scheduled.)

## 6i². Tool: Element Designer (requirements → a dimensioned element)

The Element Designer turns stated requirements into **one dimensioned radiating
element** — it reports the element's feed impedance, gain and geometry, and
stops there. Impedance **matching** now ships as its own step: the §7 **System
Matching Designer** (§6i³ below) takes that feed Z and synthesizes the network,
and the rest of §7 has shipped alongside it — the **Array Designer** (§6i⁴),
the **Filter & Diplexer Designer** and **RF Direction Finding** (both Pro, on
the System toolbar). Open **Element Designer** from the toolbar.

1. Fill the **Requirements** — or pick a **Service preset** first: 20
   verified bands (FM/AM broadcast, airband, marine VHF, NOAA weather, the
   ham bands 80 m-70 cm, CB, 433 ISM, LoRa 868/915, Wi-Fi 2.4/5 GHz, GPS L1,
   ADS-B) auto-fill the frequency/band/polarization/pattern schema, with the
   regional variants noted (US values primary; provenance in
   docs/upstream/service-presets-anchors). Then: frequency (for a BAND
   design this is the low
   edge f_lo), an optional **Band top (f_hi)** (a band ratio above ~1.5 routes
   the recommender to the log-periodic), an optional target gain (dBd or dBi —
   both are always shown, since NBS Yagi tables are dBd while solvers report
   dBi), pattern, polarization, an optional **max dimension**, and the conductor
   diameter.
2. **Recommend family** ranks the element families with a printed one-line
   rationale per rule — e.g. "12 dBd → NBS TN-688 2.2-λ boom class (boom fits
   the 3 m envelope)". All eight families (wire, Yagi, patch, LPDA, small
   antenna, pyramidal horn, printed inverted-F and PIFA) are available;
   requests that are electrically small get the **Chu bandwidth guardrail** up
   front. **Use top family** switches to the best
   available page.
3. On the **Wire** page pick the type — half-wave dipole, quarter-wave monopole,
   folded dipole, or the 5/8- / 3/4- / full-wave verticals — and the **K
   factor** (thin-wire 0.95, the end-effect curve measured on this repo's own
   NEC2, or custom). The synthesized **length is editable** (a badge shows
   synthesized vs edited; Reset re-synthesizes; a real change of f₀, its
   unit, Conductor Ø, the type, the K mode or K re-synthesizes too — a step
   with the arrow keys, Page Up/Down, the box's arrow buttons or the wheel
   included, and retyping a number key by key whenever a keystroke on the
   way leaves the box at a different valid number, as 300 typed over 300 MHz
   passes through 3 and 30 MHz — but an Enter that leaves them as they were
   keeps a typed length, a length typed after a step included) and
   **Length → f₀** inverts a
   known length back to its design frequency — a length you typed stays the
   one you typed (f0 moves to it; the f0 box keeps four decimals, so the
   length synthesized at the f0 it shows differs a little — parts per
   million at VHF, 0.28 % for 10 km in MHz — and until 2026-11 that one
   replaced yours; a length whose frequency the box cannot hold in the unit
   shown is refused with a note to choose another unit). The custom **K** box moves by
   0.01 per arrow press. On the **Yagi-Uda** page choose
   "by gain target" (the smallest NBS TN-688 boom that meets it) or a boom
   length directly, and optionally a metal-boom diameter (adds the Fig 10 build
   correction to the physical cut lengths). The Predicted tab lists every
   element with its bare-wire length (what NEC2 models) and its cut length (what
   you build on a metal boom), the boom length, spacing and the measured NBS
   gain in dBd and dBi. Yagi element lengths come from TN-688 Table 1 with the
   diameter/boom corrections — validated on the scanned page images (see
   `docs/upstream/tn688-yagi-anchors.md`). On the **Microstrip patch** page set
   the substrate (εr and h, or pick a laminate preset — RT/duroid, Rogers, FR-4,
   alumina) and the feed impedance; the transmission-line synthesis gives the
   radiating width W, the resonant length L (with the fringing extension), the
   effective permittivity, the radiating-edge resistance and the probe-feed
   offset. The resonant-frequency model is accurate to ~±5 % (the feed offset is
   a rougher estimate); **Verify with openEMS** runs an FDTD solve (~seconds) and
   reports the achieved resonance and gain. Patch equations are standard antenna
   physics, verified against the published 10 GHz example and open sources
   (`docs/upstream/patch-tl-anchors.md`). On the **LPDA** page (a BAND design —
   set Frequency = f_lo and Band top = f_hi first) design by a gain target
   (6.5-11 dBi on the corrected Butson-Thompson contour calibration — Carrel's
   original charts read 1 dB optimistic) or by explicit τ/σ, and set the target
   mean input resistance R0; the Carrel synthesis reports every element length/
   position, the apex angle, boom length, and the **crossed-feeder Z0** that
   centres the input resistance on R0. Generated LPDAs model the transposed
   boom feeder with real NEC2 **TL cards** (`EMStudio::TransmissionLine`
   objects — ideal non-radiating lines, the standard LPDA modeling practice).
   Expect log-periodic ripple around R0, a gain droop at exactly f_lo (the
   active region truncates), and possible narrow VSWR spikes between low-end
   element resonances — documented "weak spots"; a tuned rear stub (§7) can
   move them. Equations verified from the original Carrel paper + open sources
   (`docs/upstream/lpda-carrel-anchors.md`).
4. The right tabs show the dimension-annotated **Schematic**, the **Predicted
   Performance** read-out (feed R ± jX, gain in dBi *and* dBd, honest per-type
   notes — e.g. the 5/8-wave's capacitive feed needs a series-L network, now
   synthesized by the §7 System Matching Designer below),
   and **Verify**.
5. **Verify with NEC2** solves your actual design (edited lengths included)
   through the production writer off-thread and reports **predicted vs
   achieved**: the resonance (picked inside a per-type resistance window —
   multi-wire structures have kΩ anti-resonances that a naive "first X = 0"
   search would hit), feed R, and the pattern peak. For the LPDA it sweeps
   the whole band (median/worst VSWR vs R0, band-mean R) and pins the far
   field at the geometric band centre. A click or Space runs it — *Verify
   with openEMS* on the patch, IFA and PIFA pages too; Enter never does,
   even with the focus on it.
6. **Accept & Generate** creates the runnable analysis (geometry, PEC wire
   material, feed port, NEC2 solver) in the active document — **Run Solver**
   from there as usual.
7. **PDF Report…** saves a two-page build deliverable for the current design:
   a design-summary table (with every caveat/warning spelled out), a
   dimensioned build sketch, and the element schedule (per-element positions
   and lengths — for a Yagi both the bare-wire and metal-boom cut lengths).
   The standard EMStudio engineering disclaimer travels on every page, so the
   document is safe to hand to a build house or supplier as-is.

Note on tiers: the Element Designer as shipped — all eight families, service
presets, Verify, PDF reports — is part of the **free** EMStudio core and
stays free. **EMStudio Pro ($149, available now) does not change this dialog**;
it adds the §7 System Designer and the AI assistant. Separately, ideas still
only on the roadmap and promised to nobody — solver-in-the-loop optimization,
exotic families, AI-guided intent — are NOT part of what Pro sells today.

The **Small antenna** family routes to the dedicated VLF/LF/MF designer below
(§6j) — under ~λ/10 the Chu regime rules and that dialog's loading/efficiency
budget is the honest tool.

## 6i³. Tool: System Matching Designer (§7 — element Z → a matching network)

Where the Element Designer stops at the element's feed impedance, the **System
Matching Designer** — the first user-facing slice of the §7 System / Sub-system
Designer — takes that Z and synthesizes the **matching network** that transforms
it to your system impedance. Open **System Matching Designer** from the toolbar.

1. **Element (load) source.** Either type the load directly — **R + jX** at a
   frequency — or ingest a **live NEC2 sweep** of a wire antenna already in the
   document, so the match rides on the element's real swept Z(f).
   **Sweep & ingest** sweeps the analysis's **own** band (its FrequencyStart to
   FrequencyStop) and reads R + jX there at the design frequency f0, so set f0
   **inside** that band. Outside it — or on a sweep run downward — the ingest
   refuses in a box and changes nothing, rather than hand on the band-edge
   value as Z(f0). Once ingested, the sweep is **held**: change f0 (or its
   unit) and R + jX is read from it again at the new f0 and the network
   re-designed. With f0 outside the sweep there is **no design** — the
   banner says why, Verify and PDF Report… are greyed and Recommend
   declines — until f0 is back inside, or you Sweep & ingest an analysis
   that covers it. (The
   antenna list only chooses what the **next** Sweep & ingest sweeps; the
   sweep held stays the element until then.) With **Document antenna**
   chosen and **no** sweep held — before the first Sweep & ingest, after a
   first one is refused, cancelled or fails, or after you choose **Typed
   R + jX** and come back — there is **no design** either: the greyed
   R + jX boxes are not used (they keep their values, but they are not the
   antenna's), the banner says why, Verify and PDF Report… are greyed and
   Recommend declines, until Sweep & ingest keeps a sweep. With no NEC2
   analysis in the list, the banner says so and points you to **Typed
   R + jX**. Choosing **Typed R + jX** drops the held sweep; its boxes start
   from the R + jX last read from it. While a sweep is held, the design (and
   Recommend) read the sweep's own Z(f0) — the value Verify reads — and the
   greyed boxes only show it, to six significant figures (six decimals where
   that is fewer), so an electrically small antenna's milliohms are designed
   for as swept. A held Z(f0) within **1 part in 10,000** of real, or of Z0,
   is designed as exactly that, and the schedule says so with the
   antenna's own Z and its cost there (at most about VSWR 1.0001) — so pi,
   T and the transformers design at a resonance read from a sweep, whose X
   is never exactly zero. An R(f0) at or below zero is refused in words: a
   passive antenna's R is positive, so it is the model's numerical error.
   Typed, R and X are held to **0.000001 Ω**, R down to 0.000001 Ω, shown
   without trailing zeros, and designed exactly as typed.
2. **Target system impedance Z0** (default **50 Ω**).
3. **Topology.** Pick one — **L-match** (lowpass or highpass), **pi**, **T**,
   **quarter-wave transformer**, **binomial** (maximally-flat multisection),
   **single-stub** tuner, or **hairpin** — or press **Recommend** to have
   EMStudio rank the applicable topologies with a printed one-line rationale per
   rule. When Recommend declines — f0 outside the held sweep, no sweep held
   under **Document antenna**, or the held R(f0) at or below zero — its
   pane says why and **Use top** is
   greyed; that line is cleared when you switch the source or Sweep & ingest
   keeps a sweep, while a ranking that succeeded stays until the next
   Recommend. Honest constraint, enforced in the dialog: the real-load-only
   topologies (pi / T / quarter-wave / binomial / hairpin) **refuse a reactive
   element** — pre-resonate it first — while the **L-match** and **single-stub**
   absorb the load reactance directly. With the element's **R equal to Z0**
   the L-match has nothing to transform, so one of its forms is a **single
   series part** that cancels the reactance — a series capacitor (L highpass)
   for +jX, a series inductor (L lowpass) for −jX — and the schedule says so;
   the other form keeps its two parts. With the element **equal to Z0**
   (R = Z0, X = 0) there is nothing to match: the L-match is a **through**,
   and the quarter-wave and binomial transformers are lines of Z0 (a matched
   delay line, VSWR 1.000 at every frequency), with a schedule line saying
   there is nothing to transform.
4. **Read the predicted curves.** The dialog plots predicted **VSWR**, **return
   loss** and **insertion loss** vs frequency, and prints a **component /
   section schedule** (L and C values, or the transformer/stub line impedances
   and lengths).
5. **Snap to E-series (optional).** Tick the standard-value snap
   (**E6 / E12 / E24 / E96**) to round the lumped components to real-world
   parts; the read-out then shows the **post-rounding** match, so you see what
   the buildable network actually achieves rather than the ideal one.
6. **Verify.** Press **Verify** to apply the network to the element's NEC2
   sweep — the one **Sweep & ingest** holds; Verify itself runs no new sweep —
   and plot the **achieved** match against the element's real Z(f) —
   predicted vs achieved, the same discipline as the Element Designer's Verify.
   Its **achieved VSWR at f0** is read at f0 itself (between swept points too,
   interpolated as R + jX is), names the analysis whose sweep it used, and,
   while the sweep is held, is cleared by any later change to the design, as
   the curve is. Switching the element source, either way, clears the Verify
   tab too. With **Typed R + jX** there is no sweep to read: Verify evaluates
   the network analytically at f0 (instantly, nothing is solved), and that
   reading too lasts only until the next design — every new design clears
   the Verify tab, a refused one too: changing any input, pressing
   **Design** (or Enter), or **Use top** when it picks another topology — so press
   **Verify** again for the design on screen.
   (Validation run: the shipped 300 MHz dipole ingests at ≈ **71.9 Ω**, matches
   to 50 Ω, and the achieved **VSWR ≈ 1.01** — down from the bare antenna's
   1.43.)
7. **PDF Report…** writes a two-page matching-network deliverable — summary, the
   predicted curves, the schematic, and the component / section schedule — with
   the standard EMStudio engineering disclaimer on every page.

**Enter presses Design.** Typed to finish a number or a choice anywhere in the
dialog, Enter redesigns — and, as Design does, empties a Verify reading on
screen — but never starts Sweep & ingest or Verify. A button that has the
focus — one you tabbed to, or just clicked — answers its own Enter, or
Space; all but Sweep & ingest, which only a click or Space runs: with the
focus on it, right after a sweep too, Enter is still Design.

Scope, stated honestly: this slice delivers impedance **matching** only.
***EMStudio Pro** — §7 is the paid tier; the free workbench does not include
this dialog*. The rest of §7 has shipped too: the **Filter & Diplexer
Designer** (S3 — and since v1.10.0 it prices the real build, with finite-Q
components; give a diplexer its two operating bands and it reads the
insertion loss, VSWR and isolation there), the **Array Designer** below (S4 — linear, planar and circular
since v1.10.0) and **RF Direction Finding** (S6).

## 6i⁴. Tool: Array Designer (§7 — a phased array driven by CURRENTS)

A phased array is specified by its element **currents** — but NEC2's EX cards
drive **voltages**, and with strong mutual coupling those are very different
things. Feeding a two-dipole cardioid equal-magnitude quadrature *voltages*
gives ~3 dB front-to-back; solving for the voltages that produce the target
*currents* gives ~30 dB on exactly the same wires. The **Array Designer** does
the second thing, live. Open it from the toolbar.

1. **Array.** Design frequency, **N** parallel dipole elements (2-16), spacing
   in wavelengths, element half-length (default 0.2389 λ — the resonant
   0.478 λ dipole) and wire radius.
2. **Drive distribution.** Pick a named distribution — **Broadside**,
   **End-fire** (either direction), **Hansen-Woodyard** enhanced end-fire,
   **Scanned** (enter the angle from broadside), or the **Cardioid pair**
   (N = 2, quadrature). The derived per-element target currents are shown as a
   read-only table; per-element amplitude **tapers** (binomial /
   Dolph-Chebyshev / Taylor n̄) shipped with the S5 slice and are step 5
   below.
3. **Predicted** read-outs come from the gated analytic engine: **exact**
   array-factor directivity (numeric visible-region peak — not the textbook
   shortcuts, which fail off-broadside), exact half-power beamwidth, the
   first-sidelobe level, and a **grating-lobe guard** that flags a spacing too
   coarse for the chosen steering.
4. **Verify (live NEC2)** builds a transient N-dipole model and runs the full
   drive chain: N mutual-impedance solves → **V = Z·I** → one multi-excitation
   run. The **Pattern** tab overlays the achieved azimuth cut on the predicted
   one; the **Drive table** tab lists, per element, the EX **voltage** to
   apply, the **active (driving-point) impedance** — what a feed network
   actually sees, NOT the isolated element's Z — the input power, and the
   achieved-vs-target current error (typically ~1e-4, the solver's print
   precision). Warnings appear when a drive is **not passively realizable**
   (negative driving-point resistance — an element absorbing power from its
   neighbours) or when the drive voltage is extreme (anti-resonant elements).
   Any edit after a Verify — the array, its frequency, the elements or the
   drive — clears it: the Drive table empties, the Verify log says why, and
   **Export** and **Show** grey out until you Verify again, so neither can
   hand on the previous array's pattern.

5. **Amplitude taper** (S5). Multiply a taper onto the distribution:
   **Binomial** (zero interior sidelobes, huge dynamic range — impractical
   past ~8-10 elements and the dialog says so), **Dolph-Chebyshev** (pick the
   sidelobe level; the equal-ripple floor is EXACT, and the dialog warns when
   the spacing exceeds the taper's d_max), or **Taylor n̄** (pick level and
   n̄; the realized first lobe is *near* — deliberately not equal to — the
   design level, with far lobes decaying, which is the point of n̄ over
   Chebyshev). Efficiency and dynamic-range read-outs quantify the trade.
   Verified live: the Dolph-tapered steered 8-element array reproduces its
   **−26.0 dB design floor to 0.04 dB on real coupled dipoles**, against
   −12.7 dB for the uniform drive — 13.4 dB bought for 0.58 dB of gain.
6. **Export pattern CSV** (after a Verify) saves the achieved far field in
   the format the §6 Coverage tools load as an antenna pattern — your array
   drives the coverage map (grounded arrays: pick a take-off elevation above
   the horizon).

Honest scope: named distributions and dipole elements, in **linear**,
**planar** (rectangular Nx × Ny grid) or **circular** (N equispaced on a ring)
geometry — the planar and circular array factors had shipped as gated engine
functions since S5, and v1.10.0 wires them into the dialog with 2-D steering
(θ₀, φ₀). ⚠ NEC2 Verify, the 3-D overlay and the pattern export each build a
LINEAR row of dipoles, so all three are disabled — and refuse if called anyway
— for the 2-D geometries. TL/corporate feeds are a **different feed model**
(one driven port plus transmission lines — the LPDA pattern) and are refused in
the array chain rather than silently mixed. ***EMStudio Pro** — §7 is the
paid tier; the free workbench does not include this dialog*.

## 6j. Tool: Small-Antenna Designer (VLF / LF / MF)

At VLF/LF a resonant antenna would be kilometres long, so real antennas are a tiny
fraction of a wavelength — the electrically-small (Chu–Harrington) regime, where the
full-wave field solvers are impractical and closed-form models are the right tool.
Open **Small-Antenna Designer (VLF/LF)** from the toolbar.

1. Pick a **Type**: short monopole (vertical, over ground), short dipole, or small
   loop (the classic VLF receive / direction-finding antenna).
2. Set the **Frequency** — or pick a **band preset** (VLF 20/24 kHz, LF 40 kHz, …)
   from the list.
3. Enter the **Geometry** (mast height / dipole length / loop diameter + turns and
   wire radius) and the **Loss budget** (total loss resistance — at VLF the ground
   system usually dominates and sets efficiency — plus the VSWR bandwidth threshold).
3a. For a serious VLF/LF vertical, open the **Top loading & ground** tab
   (monopole type): pick the hat (flat-top of n wires, T, inverted-L, or a
   solid/mesh plate with area+perimeter), the radial ground screen (N
   radials, screen radius, earth preset from sea water to rocky), and your
   insulation voltage limit. The read-out chains the verified classic
   design set: hat capacitance (the plate+fringe model reproduces the
   published scale-model measurements within ~0.5 %, real hats read
   0-10 % above it), the trapezoid effective height, radiation resistance,
   the ground-system resistance (with the honest note where the screen
   stops beating bare earth), the efficiency ladder, and the
   voltage-limited radiated power / 3-dB bandwidth — the classic
   "VLF antennas are voltage-limited devices" numbers. Umbrella guys:
   maximum effective height occurs near a guy-insulator ratio of 0.35,
   and a 0.7 ratio buys roughly ×8 power capability and ×3 bandwidth.
4. **Update**. The right panel shows:
   - **Predicted Performance** — radiation resistance, effective height/length,
     radiation efficiency, the ka electrical size, the **Chu minimum Q** and the
     resulting fractional bandwidth, and (for a monopole) the static capacitance and
     the **series loading inductance** needed to resonate the large capacitive
     reactance. It ends with the **band → recommended-method** read-out.
   - **Sketch** — a dimension-annotated 2-D drawing with the triangular
     short-antenna current distribution.
   - **Chu Q limit** — the minimum-Q-vs-size curve with your design point marked, the
     hard physics reason a VLF antenna is inherently narrow-band.

The banner at the top routes you to the EMStudio method that is actually valid at
your frequency (analytic + NEC2-with-ground at VLF/LF; the full-wave engines higher
up) — because no single solver honestly spans VLF to mmWave.

## 6k. Tutorial: monopole over ground (VLF/LF via NEC2)

For a wire/monopole structure at VLF/LF you want the actual method-of-moments
solve with a ground — the small-antenna calculator gives the closed-form estimate,
NEC2 gives the modelled impedance including ground loss.

1. **Template: Monopole over Ground (VLF/LF)** — a base-fed short λ/10 vertical
   mast at 100 kHz standing on a ground plane, with a NEC2 solver.
2. **Run Solver** (~1 s). Over the default **perfect ground** the feedpoint
   impedance is ≈ **4 Ω − j570 Ω**: the small real part is the radiation resistance
   (analytic Rr = 40π²(h/λ)² ≈ 3.95 Ω) and the large negative reactance is why a VLF
   monopole needs a base **loading coil** to resonate.
3. Select the **SolverNEC2** and set **GroundType → Finite (Sommerfeld)** in the
   property editor, with `GroundEpsilonR` / `GroundConductivity` for your soil
   (average earth 13 / 0.005 S/m; sea water 81 / 5; poor/dry 4 / 0.001). **Run**
   again: the real part jumps to tens of ohms — that extra resistance is **ground
   loss**, and the radiation efficiency (Rr / R) collapses to a few percent. This is
   the defining VLF reality: without a large radial ground system a short monopole
   over real earth is very inefficient.
4. Change the **height fraction** in the template call (0.25 = a quarter-wave
   monopole, ≈ 36 Ω over perfect ground — the classic matched vertical) or the
   frequency to explore other cases.

*Ground modelling note:* NEC's `GN` card gives the perfect-image or finite-earth
(Sommerfeld) ground; buried radials are beyond nec2c (they need NEC-4) — model a
counterpoise as slightly-elevated wires. See A.D. Watt, *VLF Radio Engineering*
(1967) for the antenna types and ground systems this regime uses.

## 6k². Lumped loads: coils, traps, resistors and chokes (NEC2 and openEMS)

A **lumped load** puts an impedance at one point of the model. On NEC2 it sits
in series with one wire; on openEMS it sits across a gap in a conductor, or
from a conductor to a plate (see *Loads on openEMS* below). Use it for a
loading coil, a trap, a resistor, a series capacitor — or a ferrite
common-mode choke on a coax shield. *Tutorial 38 (`docs/TUTORIALS.md`)
base-loads the shipped 100 kHz mast and reads what the coil carries in the
Loads tab.*

**Placing it (NEC2).** Select ONE wire **edge** in the 3-D view (not a vertex,
not the whole object) and press **Analysis ▸ Lumped Load**. The load goes into
the analysis whose material covers that wire (select the analysis too, with the
edge, to choose one yourself). It sits at the **centre of the edge**, the same
rule the feed port follows: EMStudio gives that edge an odd number of
segments, so on a straight edge the centre segment stays on the midpoint
whatever the sweep or `SegmentsPerWavelength`. A curved edge is modelled as
straight chords, and the load rides the chord nearest the midpoint — up to
half a chord (at most λ/20) off it; the run note says how far. Three special
cases:

* **On the feed edge** the load goes on the feed segment, in series with the
  source. That is base loading; on a grounded monopole it is the base segment,
  and on a curve standing on the ground the base segment of its foot chord.
  (Not where a transmission line also ends on that edge: a line end on a
  fed edge connects on the feed segment — see the third case.)
* **Part-way along a long wire:** draw the wire with a vertex there — a Draft
  Wire with a point at that spot, or separate line segments that meet there
  (a sketch point lying on a line does NOT split it). A real coil or choke has
  a length, and that short edge can be it.
* **On a transmission-line end.** Every element of a generated LPDA (the
  Element Designer's LPDA family, or the shipped `lpda_54_216MHz` example)
  is one: the crossed feeder's lines connect at the element centres. A load
  there is allowed, and NEC-2 puts it **in series with the element's WIRE**:
  the line connects across the segment's gap and sees the wire's impedance
  plus the load. (Where two lines meet, at a middle element, they are in
  parallel across that gap, and the load is in series with neither of
  them.) Two things follow.
  * **A part ACROSS the line is not a load.** An LPDA's rear termination
    resistor, say, is the line's own shunt admittance at that end:
    `Y1Real` / `Y1Imag` at the line's first reference, `Y2Real` / `Y2Imag`
    at its second, in siemens (100 Ω is 0.01 S). That is one value at every
    frequency of the sweep: exact for a resistor, right at only one
    frequency for a coil or a capacitor. A 50 Ω load on the rear element of
    a 130–170 MHz LPDA gives an input impedance 16 to 73 Ω away from the
    same resistor across the line (140–160 MHz, measured with nec2c and
    nec2++). **Analysis ▸ Lumped Load** warns when you put a load on a line
    end, naming the line and the property, and the run notes say it again.
  * **On the fed element** — source, line and load on one segment — the load
    is **NOT in series with the source**: the source drives the line and the
    loaded wire in parallel. A 10 pF series capacitor there moves the LPDA's
    input impedance by 2.6 Ω at 140 MHz, where in series with the source it
    would add −j114 Ω. For a matching part in series with the feed, **delete
    the load first**; then either add the part's impedance to the input
    impedance of a run without it (exact while that is the only excited
    port; the pattern and efficiency then leave out the part's loss), or
    design the match on that run with the System Matching Designer
    (EMStudio Pro). With more than one port excited, either route is an
    approximation: a part in series with one source changes the other
    ports' currents through the coupling, and the run note says so.

  There is no command that creates a transmission line yet: the lines are a
  generated LPDA's, or made from the Python console. **Where a line end
  connects:** on an edge carrying an EXCITED port, on that port's feed
  segment (a base-fed monopole's base, a curve standing on the ground at
  its foot); on any other edge that STANDS ON THE GROUND — no port, or a
  port not excited — on its BASE segment, so the passive vertical of a
  phased pair is fed at its base (until v1.15.0 every line end connected at
  the edge's centre: mid-height on a vertical); on any other edge, at its
  centre. So ticking Excited moves no line end on an edge standing on the
  ground, unless the base is one the ground snap held (its note says so;
  a curve's foot held there behaves as the straight wire's base does). A
  closed loop never counts as standing on the ground, whatever its seam.
  "Stands on the ground" is NEC-2's own test: an end within 1/1000 of its
  own segment length of the plane, the wire rising from it — so a base
  drawn a hair up that NEC-2 grounds counts. The rule is per EDGE: on a
  vertical drawn as two edges, end the line on the edge that stands on the
  ground (on the upper edge it connects at that edge's centre, and the run
  notes say so). A curve standing on the ground connects at its foot; one
  standing on the ground at both ends is refused (redraw the arch with the
  foot the line belongs on as a short straight edge of its own, in place of
  that end of the curve, and end the line on it). A load on a line-end edge goes
  where the line end does: on a fed edge NOT in series with the source; at
  a passive vertical's base, between the line and the vertical, like a
  base-loading coil. The same over a perfect, a Sommerfeld or a radial
  ground.

**Setting it.** In the property editor pick `LoadType` and type the values
**with their unit** ("50 Ohm", "1.5 kOhm", "2.5 uH", "10 pF"):

| `LoadType` | NEC-2 card | Impedance |
|---|---|---|
| **Series R-L-C** | `LD 0` | R + jωL + 1/(jωC) |
| **Parallel R-L-C** | `LD 1` | 1 / (1/R + 1/(jωL) + jωC) |
| **Fixed R + jX** | `LD 4` | R + jX at **every** frequency of the sweep |

⚠ **Type every value with its unit ("50 Ohm", "0.9073 mH", "100 pF"). Never
use the Ω symbol, never a Greek μ before F (type "uF" or the micro sign µ),
and never type a bare number.** What FreeCAD makes of anything else depends
on where you type it:

* In the **property editor** a bare number takes the unit the field is
  *showing*, and that depends on FreeCAD's unit system (Edit ▸ Preferences ▸
  General ▸ Units):
  * With the default, **Standard** (MKS is the same for an empty field;
    measured on FreeCAD 0.21.2 on Linux and 1.1.3 on Windows), a Resistance
    under 1 kΩ shows Ohm, empty or filled, so a bare 2.85 is 2.85 Ω. An
    empty Inductance shows **nH**, though: 0.9073 meant as millihenries
    becomes 0.9073 nH, and 39 meant as microhenries becomes 39 nH. An empty
    Capacitance shows **pF**, so 0.1 meant as microfarads becomes 0.1 pF. A
    field that already holds a value shows a unit to suit it (907.3 µH, say),
    and a bare number takes that.
  * With any other unit system (US customary, Imperial, Building, CNC,
    FEM…) the fields show FreeCAD's internal unit — a Resistance shows
    mm^2*kg/(s^3*A^2) — and a bare number is the same as in a script, below
    (measured on FreeCAD 0.21.2 under US customary). For an inductance that
    unit is a microhenry: a coil typed bare in µH is right, one typed bare in
    mH is 1000 times too small. From FreeCAD 26.3 the **FEM** unit system
    is the exception: there an empty Inductance shows mH, a Capacitance
    C/mV (1000 farads) and a Resistance Ohm (display read on 26.3).
  * The Ω symbol is **refused**: "2.85 Ω" leaves the field as it was, which
    is 0 (no resistor at all) if it was empty. So is "47 μF" with the Greek
    mu.
* In a **script** or the Python console, a number with no unit FreeCAD
  reads is taken in its *internal* unit. `obj.Resistance = 2.85`, or
  "2.85 Ω", is 2.85e-06 Ω. The internal unit is a millionth of an ohm, and a
  millionth of a henry for L; for C it is a million farads — and FreeCAD
  drops a Greek μ before F, so "47 μF" is 47 million farads ("47 µF" with
  the micro sign, and "47 uF", are read right).

The run notes name each value small enough to be such a slip, one note per
field, naming the load. A value is noted if its own impedance at mid-band
(|R|, |X|, ωL or 1/(ωC)) is under:

* **1 mΩ** for an R, a C or an X of either sign in series (a Series or
  Fixed load, or a Parallel load with one branch);
* **0.1 Ω** for an L in series — a VLF loading coil of 15.75 mH is 2.4 kΩ at
  24 kHz, and slipped to nH it is 2.4 mΩ;
* **1 Ω** for a branch of a Parallel R-L-C that sits beside another branch:
  a slipped kilohm choke resistance lands at milliohms, and that branch
  shunts the choke.

Each note gives the number you most likely gave, how FreeCAD got there, and
the unit to type. The notes cannot see:

* a millionfold slip of a value meant above 1 kΩ (R, C or X of either sign
  in series), 100 kΩ (L in series) or 1 MΩ (a parallel branch) — for
  example a 10 pF series capacitor assigned in a script as `10e-12`, which
  is 10 µF, or a coil modelled as a Fixed X of +2400 Ω assigned as 2400;
* a capacitance typed in µF or nF while the field shows pF: it comes out too
  SMALL, its impedance too large;
* a value wrong by a factor of 1000 — 39 typed for 39 µH while the field
  shows nH, or 0.9073 for 0.9073 mH while it shows µH or, under a unit
  system other than Standard or MKS, mm^2*kg/(s^2*A^2) — unless that lands
  under a limit above (a series coil meant under 100 Ω, a parallel branch
  meant under 1 kΩ);
* a refused Ω or Greek-μ entry.

For all of them, check the load's impedance in its placement note, which
every run prints. The notes can also be a false alarm, wrong about the units
and right about the element: a deliberate series R, C or X under 1 mΩ beside
another element (a 10 µF DC block beside a resistor above about 16 MHz, a
1 µF one above about 160 MHz), a series coil under 0.1 Ω, a trap resonant
far below the band, or a big capacitor with a resistor across it (a DC block
with its bleeder: 100 kΩ across 47 nF is a 0.48 Ω branch at 7.1 MHz).

⚠ **0 means "element absent"**, NEC-2's own convention. In a series load a C of
0 is a **short** (no capacitor), not an open. In a parallel load a 0 removes
that branch. A load with every value 0 is refused, and so is a negative R, L
or C: that would be an active element, which NEC-2 accepts without a word.

**Example: a centre-loaded mobile whip.** A 2.4 m whip (3 mm radius) over
perfect ground at 7.1 MHz, drawn as three edges with a 90 mm "coil" edge at
1.2 m. A coil of about **39 µH** (with 5 Ω of loss) on the middle edge
resonates it; the same whip needs only about **20.5 µH** at the base, and the
39 µH coil moved to the base resonates near 5.25 MHz instead. (These are the
numbers the `lumped_load_nec2` validation gate measures.)

**Example: a choke on the coax.** A J-pole or dipole on a mast, fed by coax.
The outside of the coax shield carries the common-mode current, so model it
as its own wire — and **join it to the antenna where NEC-2 can see the
join**:

1. Give the feed its **own short edge** across the feed gap (on a J-pole,
   between the two legs at the tap point) and put the Lumped Port on that
   edge.
2. Start the shield wire **exactly at the end vertex of that feed edge** on the
   side the braid is soldered to, and run it where the coax runs.
3. Give the shield its own material with the coax's outer radius, not the
   element's.
4. Draw a short edge in the shield where the choke sits and put the Lumped
   Load on it. A ferrite choke is usually described as **Parallel R-L-C** (its
   impedance peaks resistively at its own resonance); use **Fixed R + jX** only
   for a single measured value at a single frequency.

⚠ **Do not start the shield at the feed point itself.** NEC-2 joins wires only
where their ENDS meet, and the feed sits in the middle of a segment, so a
shield started there is a free end: measured with nec2c at 146 MHz, it carries
3e-11 A and the choke changes nothing. Running down a mast it still picks up
current by coupling, so that model looks plausible while the conducted
common-mode current — the thing the choke is there to stop — is missing.
EMStudio notes it in the results when it happens (see *Wires that touch
in the drawing but not in NEC-2*, §6d).

Then compare runs with and without the load: the input impedance, the
pattern, and **Results ▸ Currents**, where the current on the shield wire below
a working choke drops. **Results ▸ Loads** gives the choke's own current and
the power it absorbs — for a choke, the common-mode current it leaves.

**Where it landed.** The results pane notes each load — its edge in your
names, its position in mm, the deck wire and segment (to match the `.nec`
file), and its impedance at mid-band — and the same line goes to the Report
view.

**What each load carries.** Every NEC-2 run with a load reads the current
through each load, the voltage across it and the power it burns at every
swept frequency, from NEC-2's own output (no extra solve). Three places:

* **The results pane** (and the Report view): one line, at the frequency the
  pattern is taken at — the best match, or the band centre when S11 is flat,
  and the line says which — with each load's share of the delivered power,
  its current and its voltage, and the highest share over the sweep. It
  comes after the placement notes, so with four or more notes before it, it
  is the one counted in "… and N more" (hover there, or open the Loads tab).
* **Results ▸ Loads**: a plot of each load's share against frequency with
  the red cursor (click or drag on it, or use the tab's slider; with several
  patterns it also follows the pattern picker, to the nearest sweep point),
  a table at the chosen sweep point, and a budget line: delivered = loads +
  wire loss + line (network) loss + the rest. The rest is NEC-2's own
  RADIATED POWER — "radiated" in free space and over perfect ground, and
  "radiated + absorbed by the ground" over a finite ground, where NEC-2
  computes it as a remainder and cannot split it. The wire term appears only
  for wires with a finite conductivity.
* **`loads.csv`** in the run folder, and **Export CSV…** in the tab at the
  power in its box: one row per load per frequency, RMS and peak both, and —
  on a single-port run — |S11| (forward power from a source matched to the
  port's z0 is delivered / (1 − |S11|²); with several excited ports the
  column is empty, because "delivered" is then their total).

An openEMS run with a load fills the same **Loads** tab from its own probes
(see *Current and power in each load* under *Loads on openEMS*): no wire or
line term, its budget's remainder the delivered power less the loads, and
openEMS's own caveat in place of the NEC-2 segmentation advice below.

The conventions, which every label states:

* Numbers are **per 1 W DELIVERED to the feed** — NEC-2's input power, every
  excited port together; mismatch loss excluded. Type your power in the
  tab's **Delivered power** box (remembered as a preference, not saved in the
  document): powers scale with it, currents and voltages with its square
  root.
* **Current in A rms** (a part's current rating), **voltage in V peak**
  (breakdown). NEC-2's own phasors are peak.
* **Stress inside the load**: a series R-L-C shares one current, so the tab
  gives the voltage across R, L and C; a parallel R-L-C shares one voltage,
  so it gives the current in each branch. An element that is absent (0, by
  NEC-2's rule) shows "—".

Worked example — one run: the validation gate's 2.4 m whip over perfect
ground, with a 2 Ω + 20 µH base load, a 5 Ω + 39 µH coil at mid-height and a
20 kΩ ∥ 30 µH ∥ 15 pF trap near the top, at its best match, 7.3 MHz, with
100 W delivered:

| Load | Current | Across it | Power | Inside it |
|---|---|---|---|---|
| base 2 Ω + 20 µH | 0.736 A rms | 954 V pk | 1.08 W | V_L 954 V pk |
| coil 5 Ω + 39 µH | 0.384 A rms | 972 V pk | 0.74 W | V_L 972 V pk |
| trap 20 kΩ ∥ 30 µH ∥ 15 pF | 0.088 A rms | 1976 V pk | 97.6 W | I_L 1.02, I_C 0.96 A rms |

The trap's coil carries 11.5 times the line current and its capacitor 10.9
times — a part chosen from the line current alone would be under-rated
tenfold. (This deliberately lossy trap burns most of the power; 0.54 W is
radiated.)

⚠ **What the numbers are worth.** The read-out reproduces NEC-2 to about
10⁻⁴ — but NEC-2's own answer depends on the **segments around each load**.
EMStudio segments each edge at the highest swept frequency with a
one-segment floor, so a short coil between long wires can sit between two
segments many times its own length. On this whip with a 25 Ω + 300 µH coil,
at 1.8 MHz, the default put the 90 mm coil between two 1155 mm segments:
the coil came out at 68 % of the delivered power, its current 17 % low,
against 98.8 % with 89 / 90 / 96 mm segments — and doubling
`SegmentsPerWavelength` from 40 to 80 changed nothing, because every edge was
already one segment. At 7.1 MHz, with the segments already matched, a
39 µH + 3 Ω coil's share still moved from 52.1 % to 53.5 % from 26 to 255
segments (its current at 100 W 4.17 → 4.22 A rms) and to 53.9 % at 509.
**Before choosing parts, raise `SegmentsPerWavelength` until the GW cards in
`case.nec` give the wires either side of each load segments about as long
as the load's own, and check the numbers settle.** A load is NEC-2's ideal
element at one point: no self-resonance, no parasitics, no heating — type a
real coil's loss as its R.

**The run-time check.** At every frequency the loads' total ½|I|² Re Z must
match NEC-2's own STRUCTURE LOSS (within 5 × 10⁻⁴; with Conductor wires it may
only be lower, by the wire loss), and NEC-2's own budget must be physical: a
frequency where it loses more than it is given (RADIATED POWER or NETWORK
LOSS below zero) is refused too — that is NEC-2's segmentation failing, and
the cure is the one above. A refused frequency shows no load numbers at all
— an amber line in the tab and a warning in the results say which frequency
and why. It checks the SUM, not each load, and a lossless load (R = 0) not
at all; where the read-out looks for each load is pinned by EMStudio's
validation gates on their test models, and the check itself cannot see a
lossless load, or a small one read in the wrong place. If the read-out
cannot be built at all, the run still completes: a warning says so and there
is no Loads tab.

On nec2++ the loads are evaluated at that engine's own reactance constant
(14.55 ppm high — the ratio of necpp's constants; measured 14.6–14.8 ppm on
the Windows build), for any nec2++ — EMStudio's one-click Windows build, a
macOS build from necpp master or a distribution's package — so a correct
high-Q trap is not refused there.

**Limits.** Palace **refuses** an analysis that holds a load (before its
pattern and cost dialogs), and so does the co-site **Antenna Isolation
Matrix**; neither can model it yet, and a result without the load would look
like one with it. (The Pro Array Designer builds its own analysis, so your
loads never reach it.) openEMS models loads differently — see *Loads on
openEMS* below. Measured on both NEC engines EMStudio uses — nec2c (Linux,
and macOS when it is the engine found) and nec2++ (the Windows one-click
install): they handle loads the same way. nec2++ solves the whole model as
nec2c does about 15 ppm higher in frequency, so on nec2++ every resonance —
the antenna's and a trap's alike — sits about 15 ppm lower (about 100 Hz at
7 MHz), far inside any real component's tolerance.
⚠ A file with a load, opened in EMStudio 1.14.0 or older, solves **without**
it — the older version does not know the object.

### Loads on openEMS

openEMS has no bare-wire metal, so its load sits where a feed port sits:
**across a gap in a conductor, or from a conductor to a plate**. The
object, the command and the values are the same as on NEC2.

**Placing it (openEMS).** Use a line or a box.

A **line**:

1. Draw a straight line along X, Y or Z from one conductor's face to the
   other's: across a gap cut where the part sits (at least one grid cell
   long; a choke can have its real length), or from a conductor down to a
   ground plane or up to a patch or plate (a shunt part, a PIFA's tuning
   capacitor).
2. Snap its ends to the metal, exactly as for a lumped port.
3. Select it: its edge, or the line object.
4. Press **Analysis ▸ Lumped Load**. The element runs along the line.

A **box**:

1. Draw a box (or a flat rectangle) over the conductor's **whole
   cross-section**, across the gap or over an uncut conductor (openEMS's
   element replaces the metal inside the box).
2. Select it WHOLE, in the tree view (a face clicked in the 3-D view is
   taken as the whole box).
3. Press **Analysis ▸ Lumped Load**.
4. Set the load's **Axis** to the direction along the conductor.

**Line or box?** A line is a point element, and the rest of its gap stays an
air capacitor beside it. Measured apart in reflection coefficient:
0.006-0.012 for 50 Ω on a 10 mm strip (by cell size), and on a strip two
cells wide up to 0.033 for a parallel LC. Use a box on a conductor two or
more grid cells wide (the run notes advise it there). Use a line where the
time-step guard (below) slows the run too much or refuses the box: one grid
edge has more stability headroom than several side by side.

A box narrower than the conductor it sits on, or one that touches no conductor,
is refused — the metal beside it would carry the current around the part. A line
across a conductor cut only part-way, with metal left within half a grid cell
beside it, is refused for the same reason. On a microstrip whose strips the MSL
ports make, put the load between two port boxes (or between a port's box and a
drawn conductor): a load inside a port's box is refused, the port makes its own
strip there. The load goes into the analysis whose conductors the line's ends
touch (for a box, the conductor it covers); with several analyses and no such
contact, select the analysis together with the line or box. ⚠ An analysis
holding both a NEC2 and an openEMS solver cannot use one load for both — split
it, one analysis per solver, each with its own load.

**What openEMS is given.** A single element — R, L or C alone — is always
written as a **parallel** element, the form openEMS never destabilises (an
inductor alone also gets its grid edge's own capacitance as its C, so
openEMS keeps the cell as it is). Two or more elements are written as typed.
An element of 0 is left out, never handed to openEMS as 0. The run notes say
which form was written and why.

**The capacitance across it.** A gap always holds a capacitance, and openEMS
keeps it across the load; the notes give it — for a line across a cut
conductor, the whole gap's ("283 fF across the load in all: 85.2 fF on its
own grid edge(s) and 198 fF on the rest of the gap"), for a load to a plate
its own grid edge's. A parallel C **replaces** the gap's capacitance for a
box and **adds** to the rest of the gap for a line; a parallel C smaller than
its own grid edge(s)' capacitance is refused (openEMS would quietly keep the
edge's instead). It is not only a high-impedance matter: it shifts an
inductive load's self-resonance down (20 nH across a 283 fF gap resonates
near 2.1 GHz, so at 1.4 GHz it acts like about 36 nH) and dominates a load
of a few hundred ohms or more near the top of the band — include it when
you compare with another solver.

**High-impedance series loads and the time step.** openEMS reduces a cell's
own capacitance under a high-impedance series element, and below a limit
the run goes unstable (NaN). EMStudio computes that limit on the final grid
and, when a load needs it, runs with a smaller time step — `NrTS` raised so
the simulated time is kept — and the notes say by how much and what it costs
(a factor of 0.4 is about 2.5 × the run time; the "how long?" estimate
before the run cannot know this and says so). A load that would need less
than a quarter of openEMS's own step is refused. What helps: a **longer gap**
(its length counts, not the number of grid cells it spans — and one cell
keeps the part lumped), a **line** instead of a box (one grid edge has N ×
the headroom of N side by side, at the cost of the box's accuracy on a wide
conductor), or a lower impedance. With a substrate under the smallest cells
openEMS's real step is larger than EMStudio's first estimate; the run then
stops before its first timestep and is set up once more with openEMS's own
step (a line in the log says so).

**Current and power in each load.** Each load's voltage, current, the power
it dissipates and its share of the power the feed delivered — scaled to
**1 W delivered** (multiply volts and amps by √P and watts by P for P watts)
— with the stress per element (the peak voltage across each series element,
the rms current in each parallel branch) are in the run's
`result.load_power` (Python console, below), in the **Results ▸ Loads**
tab, in one note line under the results summary and in `loads.csv` in the
run folder — the NEC-2 runner's line and file, from the same code (on a
one-port analysis `s11_abs` carries the port's |S11|; with more ports it is
empty); the run notes carry its warnings, and a line or file that cannot
be written, or a probe file the run left empty, is a warning, never a
failed run. The power is the
element's own, from the voltage across it, so a lossless part reads 0. Each
frequency is checked first — the load's measured V/I against the element as
written, and the power against what the feed delivered — and a frequency
that fails shows no number, with a warning. Measured against exact network
theory: within 0.005 of the delivered power's share with `EndCriteriaDB`
at −80 dB; at the default −40 dB within about 0.02 on the
machine it was measured on, and no number at the band's bottom edge.
(openEMS tests its end criterion only every ~4 s of wall-clock time, so
a fast machine overshoots −40 dB and a slower one stops nearer it, with
more truncation.) For read-out work, set `EndCriteriaDB` to −60 or
−80 dB; that also clears a sharp resonance of a high-Q load. ⚠ A
high-impedance part spread over several grid cells along its gap is no
longer lumped (its interior grid nodes couple to whatever is near, e.g. a
microstrip's ground plane): the read-out then shows no number, and the notes
say a gap one cell long keeps the part lumped.

From FreeCAD's Python console, in the session that ran it, for an analysis
whose Name is `Analysis` (put in your analysis's Name):
`from emstudio.ui import run_gui; run_gui.last_result(App.ActiveDocument.getObject("Analysis")).load_power`.

**Not available on openEMS:** **Fixed R + jX** — a reactance that stays the
same at every frequency has no time-domain form; the refusal gives the Series
R-L-C that equals it at band centre (L = X/(2π f0), or C = −1/(2π f0 X)).
A load on a NEC2 wire edge is refused (there is no wire metal to load). Every
load needs **openEMS v0.37.0-rc1 or later** — the run says which version it
found (an openEMS whose Python package reports no version is refused too,
and the message says how to check it). Measured on Linux only.

## 6l. Tool: Co-site Interference Calculator

When several radios share one site their transmitters and receivers interfere. Open
**Co-site Interference Calculator** from the toolbar. Enter presses **Analyze**,
as a click does: it runs in the dialog with no Cancel — instant at the default
IMD order, but seconds with tens of radios at order 5–7 — and after the
optimizer it replaces the optimizer's note, which lists the TX frequencies it
changed from. The buttons *+ radio*, *− radio*, *From NEC2 matrix…* and the
optimizer answer a click (or Space), never Enter.

1. Fill the **radio table** — one row per radio, each a transmitter, a receiver, or
   both: label, TX frequency/power, and RX frequency/bandwidth/sensitivity/blocking.
   Use **+ radio / − radio** to size the list. (Labels are your own — the tool ships
   no site data.)
2. Set the **Isolation** (antenna-to-antenna, dB, applied to every pair — or
   press **From NEC2 matrix…** to compute it PER PAIR from the active
   document's first EM Analysis, which needs two or more ports and a NEC2
   solver (the first NEC2 solver is used), e.g. **Template: Co-site Antenna
   Pair**; antenna order is the radio-table row order. While that matrix is
   in use the line under the field says so, and the Report tab opens with any
   notes on the NEC-2 model it solved — a wire end NEC-2 left unconnected, a
   base written onto the ground; pressing the button again replaces them. An
   Enter in the box that leaves the figure as it was keeps the matrix (an
   emptied box too: Enter puts the figure back); changing the figure — even a
   change you undo, Up then Down — goes back to one value for all pairs and
   takes the notes off the Report tab, and so can retyping it, at the first
   keystroke that leaves the box at a different valid number: 30 typed over
   30 dB passes through 3 dB), the **Junction IP3** (the
   third-order intercept of the assumed mixing point — a passive "rusty-bolt"
   junction is far worse than a linear amplifier), and the **Max IMD order**.
3. **Analyze.** The **Report** tab lists:
   - **Intermodulation hits** — mixing products (2f1−f2, f1+f2−f3, …) that land in a
     receiver's passband, with their level from the intercept-point relation and how
     far above the receiver's sensitivity they sit.
   - **Receiver desensitization** — strong off-channel transmitters that exceed a
     victim's front-end blocking level.
   - **Co-channel clashes** — transmit carriers inside a receiver passband, with the
     desired-to-undesired (D/U) ratio.
   - **Broadband-noise** elevations.
   The **Frequency map** tab plots the transmit carriers, receiver passbands and
   intermod products on one frequency axis.
4. **Optimize TX frequencies** searches channel assignments (retuning each
   transmitter within a few channels) that minimise the interference, applies the
   best plan and re-analyses — clearing the frequency-fixable collisions
   (intermod / co-channel). Desensitization is *not* frequency-fixable (a strong
   off-channel signal blocks the front end at any frequency); reduce it with more
   antenna isolation or less transmit power.

This is the deterministic co-site analysis; the antenna-to-antenna isolation it uses
can be a single figure you type in, or computed from geometry (next).

## 6m. Tool: Antenna Isolation Matrix

The isolation the co-site calculator needs — how strongly two antennas couple — can
be extracted from the antennas themselves with NEC2.

1. **Template: Co-site Antenna Pair** — two parallel half-wave dipoles at 300 MHz,
   half a wavelength apart, each with its own feed port (a two-port analysis).
2. Select the analysis and run **Antenna Isolation Matrix**. EMStudio drives each
   antenna in turn (leaving the others as shorted wires), builds the admittance
   matrix, inverts it to the impedance/scattering matrix and reports the **isolation
   (dB)** between every pair plus the self/mutual impedances. For the default pair
   the isolation is ≈ 13.8 dB (mutual impedance Z ≈ −15 − j28 Ω, matching the
   Balanis parallel-dipole result). Isolation rises as you move the antennas apart.
3. Feed that isolation figure into the **Co-site Interference Calculator** above
   (its **From NEC2 matrix…** button runs this step for you, per pair). If a
   wire end is drawn onto another wire that NEC-2 leaves unconnected, or a base
   was written onto the ground plane, the summary ends with a NOTE line for
   each — see *Wires that touch in the drawing but not in NEC-2*.

Works for any set of wire antennas with a feed port each (add more dipoles/monopoles
to the analysis). ⚠ Its drive decks are wires and feeds only, so an analysis
holding a **transmission line** or a **lumped load** is refused, naming it,
before anything runs (until v1.15.0 a line was silently left out: the matrix
came out the same, to the last digit, as with the line deleted). An antenna
fed through a line — an LPDA's feeder, a phased pair's phasing line — cannot
be one of its antennas yet; for antennas meant without the line, run the
matrix on a copy of the analysis with the line deleted. Planar/3-D
port-to-port isolation via openEMS/Palace is a later slice.

## 6n. Tool: Point-to-Point Link Budget

Estimate how a signal propagates between two sites. Open **Point-to-Point Link
Budget** from the toolbar.

1. Enter the **link**: frequency, distance, transmit power, transmit/receive antenna
   gains and heights, and the receiver sensitivity (plus an EIRP for the field-
   strength readout).
2. **Analyze.** The **Link budget** tab shows the **free-space** and **two-ray
   plane-earth** path loss, the **breakpoint** distance (beyond which the d⁴
   plane-earth law governs), the **received power** and **fade margin** (whether the
   link closes), and the free-space **field strength** in dBµV/m. The **Path loss vs
   distance** tab plots both models against distance, marking the breakpoint and your
   link.

The models each state their regime — free-space for an unobstructed line of sight,
plane-earth for a link above a reflecting ground beyond the breakpoint. Terrain
shadowing over a real elevation model now has its own map — see **Area Coverage
Map** below; ground-wave (ITU-R P.368, flat or spherical earth) for LF/MF
broadcast follows.

## 6o. Tool: Area Coverage Map

Predict a transmitter's **coverage footprint** — received power or field strength
over a lat/lon grid — with optional terrain shadowing and antenna-pattern
modulation, then export it to Google Earth. Open **Area Coverage Map** from the
toolbar.

1. **Place the transmitter**: latitude / longitude (you supply the location —
   nothing is preset), height above ground, frequency, transmit power (dBm) and the
   antenna's peak gain (dBi).
2. **Set the grid**: coverage radius (km), grid points per side (finer = slower,
   especially with terrain), receiver height, the **propagation model** (see below),
   the metric (**received power dBm** or **field strength dBµV/m**), a coverage
   **threshold** (cells below it are drawn transparent and excluded from the
   covered-area %), and the earth **k-factor** (4/3 for a standard atmosphere; a
   large value = flat earth).
   - **Propagation model — Auto**: free-space, switching to the two-ray plane-earth
     d⁴ law beyond the breakpoint (terrain-aware when a DEM is loaded).
   - **Propagation model — Ground-wave flat earth (LF/MF, P.368, <100 km)**: the
     vertically-polarised surface wave over homogeneous **ground type** (sea
     water … very dry, ITU-R P.368 Table 2). Sea water carries farthest; dry
     ground least; lower frequencies reach farther. This is a smooth-earth model —
     the DEM and antenna heights are not used, and it is a flat-earth
     approximation valid to roughly **100 km**. Field strength is its natural
     output.
   - **Propagation model — Ground-wave spherical (ITU-R P.368-10)**: the
     **reference** ground-wave model — EMStudio's validated port of the NTIA
     LFMF implementation that is an integral part of Recommendation P.368-10
     (flat-earth Sommerfeld switching to the Wait/Hufford curved-earth residue
     series). Valid **0.01–30 MHz** out to **10000 km**; also a smooth-earth
     model (DEM/heights unused, ground-based reference terminals). Below
     **10 kHz** it refuses to compute — that band is ionospheric (ITU-R P.684),
     and extrapolating a ground-wave model there would be dishonest.
   - **Propagation model — Hata / COST-231 (150 MHz–2 GHz)**: the classic empirical
     land-mobile **clutter** model — pick the **Environment** (urban small/medium,
     urban large/metropolitan, suburban, open/rural; the category *is* the clutter
     model — no land-use raster needed). 150–1500 MHz uses Okumura-Hata, 1500–2000
     MHz COST-231-Hata (formulas validated against the COST 231 Final Report and a
     published worked example). Median loss for macro-cells: TX height 30–200 m
     above rooftops, RX 1–10 m, distances 1–20 km — outside those ranges it
     extrapolates but is unvalidated. The DEM is ignored.
3. **Terrain (optional)**: point **Browse** at an SRTM **.hgt** tile or a
   **GeoTIFF** (or a folder of tiles). With a DEM, each grid point gets a
   great-circle terrain profile through a knife-edge diffraction model with the
   earth-curvature bulge, so hills **shadow** the map. The **Diffraction** selector
   chooses the method: **Single-edge (Deygout)** — the one dominant obstacle, fastest
   (the default); **Multi-edge (Deygout)** — recursively adds the secondary ridges the
   single edge misses; **Multi-edge (Epstein–Peterson)** — the successive-edge sum
   (tends to under-estimate where Deygout over-estimates); **Bullington** — folds all
   edges into one equivalent edge (the classic quick estimate; optimistic on
   multi-obstacle paths). All are validated against the NTIA TR-26-580 worked cases.
   The **Two-ray plane-earth on clear paths** checkbox makes unobstructed terrain
   paths carry the same two-ray (d⁴) ground loss as the smooth-earth mode — a flat
   DEM then matches the no-DEM footprint exactly (on clear paths it replaces the
   near-grazing edge term; shadowed cells are untouched). Leave the DEM empty for a
   smooth-earth footprint (free-space, switching to the two-ray plane-earth d⁴ law
   beyond the breakpoint). *No GDAL/QGIS needed — .hgt is read directly; the GeoTIFF
   reader covers the common uncompressed/DEFLATE single-strip case (LZW/tiled
   GeoTIFFs: re-save with `gdal_translate -co COMPRESS=DEFLATE`, or use .hgt).*
4. **Antenna pattern (optional)**: leave on **Omni (peak gain)**, or choose **From
   pattern CSV** and browse to a far-field pattern exported from a NEC2/openEMS
   antenna solve — the horizontal cut at your take-off **elevation** and antenna
   **orientation** (compass bearing) then shapes the footprint into a real lobe.
5. **Compute coverage** draws the heatmap over the map (transmitter marked) with a
   colour bar and a stats read-out (peak level, covered-area %, ERP). **Export
   KML…** writes a `.kml` GroundOverlay plus its `.png` you can open directly in
   **Google Earth** or **QGIS**.

Honest scope: the terrain mode is free-space + knife-edge diffraction (single-edge,
multi-edge Deygout / Epstein–Peterson, or Bullington) + the effective-earth bulge,
plus — with the checkbox — the two-ray ground loss on clear paths. The multi-edge
Deygout is uncorrected (no Causebrook term), so it over-estimates deep
multi-obstacle shadows, Epstein–Peterson under-estimates, and Bullington is
optimistic. Clutter/land-use modelling is a later slice; the spherical-earth
ground-wave beyond ~100 km shipped as the **Ground-wave spherical (P.368-10)**
model above.

## 6p. Tool: Multi-Station Service / Interference (D/U)

Two or more transmitters on the same channel interfere with each other. This tool
composes their coverage footprints onto **one shared map** and, for a chosen **wanted**
station, shows where it is actually **served** — reachable *and* free of interference —
the way broadcast engineers draw service and interference contours. Open **Multi-Station
Service / Interference** from the toolbar.

1. **List the transmitters** in the table: label, latitude / longitude (you supply
   them), height, frequency (MHz), transmit power (dBm) and antenna peak gain (dBi).
   Use **+ station / − station** to size the list. The default example is a co-channel
   MF pair ~30 km apart.
2. **Pick the wanted station** and its protection: choose a **Protection preset** (or
   type a value) — the required **D/U** (wanted-minus-unwanted, dB): e.g. *FM
   co-channel 20 dB* (FCC 73.215), *AM/MF co-channel 26 dB* (FCC / ITU Region 2), *FM
   stereo 45 dB* (ITU-R BS.412). Adjacent-channel presets are legitimately **negative**
   (receiver selectivity lets the interferer be stronger). Choose a **Service preset**
   for the protected field threshold (e.g. FM 60 dBµV/m, AM 0.5 mV/m = 54 dBµV/m), and
   how interferers combine: **Power sum (RSS)** — the physical sum of interfering powers
   (ITU-R BT.2265) — or **Worst case** — the single strongest (FCC OET-69).
3. **Set propagation & grid**: model (**Ground-wave flat earth** for quick LF/MF
   looks under ~100 km, **Ground-wave spherical (P.368-10)** — the honest engine
   for real broadcast-interference distances — or **Auto** free-space/
   plane-earth), ground type, map radius, grid points, and the **Display** layer.
4. **Compute contours** classifies every cell as **served** (green — covered *and*
   D/U ≥ the protection ratio), **interference-limited** (red — covered but the ratio
   falls short) or **no service** (transparent — below the coverage threshold), and
   reports the served / interfered / covered fractions. Switch **Display** to:
   - **D/U ratio (dB)** — a diverging map with a white contour line at the protection
     ratio (inside it = protected);
   - **Wanted field** / **Interference field** — the raw field-strength layers;
   - **Best server (network)** — for a set of co-channel stations, which transmitter is
     strongest at each cell and whether that server is interference-free.
   **Export KML…** writes the chosen layer as a Google-Earth / QGIS overlay.

Honest scope: the D/U composition inherits each station's shipped physics (Auto =
free-space / plane-earth ± single-edge DEM diffraction; Ground-wave = P.368
flat earth to ~100 km, or the P.368-10 spherical earth to 10000 km). The protection ratios are regulatory/planning **reference values** that are
region- and method-dependent — each preset names its source and context; pick the one
matching your service and regulator rather than assuming one universal number. Station
locations, frequencies and ground are entirely user-supplied.

## 6q. Before the solve: what it will cost, and the full S-matrix

**Every solve asks first.** A short dialog states the expected cost and lets
you back out; it also says that progress is a live percentage with an ETA and
that Cancel works, because "how long is this?" and "can I stop it?" are the
same question asked twice.

**openEMS: what "time left" means (v1.18.0).** An openEMS run does not end at
a fixed number of steps: it ends when the field energy has decayed to the
solver's end criterion (−40 dB unless you changed it). While the excitation
pulse is still going in there is no decay to measure, so the figure is the
time to the step limit and reads **"at most … left"**, with the label ending
"stops earlier once the energy has decayed". Once the energy is falling, the
stop is projected from the measured decay rate and the figure reads
**"about … left"**; the label shows the decay itself ("energy -23 dB of
-40 dB"). A model that rings for a long time (a high-Q resonator) decays
slowly, and the figure is long because the run will be. Until v1.18.0 the
figure always counted down to the step limit, so a well-matched antenna read
"an hour left" and finished in minutes.

**The solver time limit (v1.18.0).** A run is stopped when it has gone on
longer than the limit in **Setup ▸ Solver Setup** ("Stop a solver after …
hours"): 24 hours unless you change it, and 0 ("never") for no limit. The
same limit applies to openEMS, NEC-2, Palace, Elmer and FastHenry; the CFD
runs keep their own. A run stopped at the limit is lost, so set it longer
than your longest run. Cancel stops a run at any time. (Until v1.18.0 the
limits were fixed and hidden: 4 hours for openEMS and NEC-2, 1 hour for the
others.)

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
its own Enter). The other six have **no** default, so Enter presses nothing
there, and a button that has the focus answers **Space**. The Element
Designer's **Verify** (*Verify with NEC2*, or *Verify with openEMS* on the
patch, IFA and PIFA pages) is not pressed by Enter either, even just
clicked. In these dialogs a sweep or a solve starts only when you press its
button — a click, or Space when it has the focus; with *Don't ask again*
ticked, at once, which is why Enter, pressed for something else, must not
start one.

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
Windows, OpenFOAM's route box — reached by a click on its *Install…* — has **Cancel** as its default (*Install native (recommended)* takes a click), so a stray Enter there starts no download. In Co-site an Enter in
**Isolation** that leaves its figure as it was keeps a per-pair matrix
adopted with *From NEC2 matrix…* (§6l, step 2).

⚠ **The number comes from your own machine's measured history, not a
formula.** A cost model gives the *shape* of a problem — NEC2 is O(N³) in
segments, openEMS is timesteps × cells — but never a duration, because the
constant is the machine: cores, clock, memory bandwidth, whether something
else is running. So:

- the **first** run of a given size on a machine says **no estimate yet**
  rather than inventing one, and the estimate gets better as you run more;
- an estimate taken from a neighbouring problem size is scaled by the size
  ratio and labelled **EXTRAPOLATED**; two sizes away it declines to guess;
- the estimate is the **median** of past runs at that size, so one run on a
  laptop that went to sleep cannot move it;
- for openEMS, "size" is the grid openEMS will actually build — local
  refinement included, with the timestep its finest lines set — counted
  without writing anything (0.3 s on a forum J-pole). Until v1.14.0 it was the
  number of frequency points, which priced MeshResolution 20 and 2700 the
  same. Because the key changed, the first openEMS solve of each size after
  upgrading says **no estimate yet** once. ⚠ The refined-grid count runs high
  (on that J-pole 3.85 million counted against 2.94 million built); the
  history is keyed on the same count every time, so the estimate stays
  consistent.

It can never block a solve — every error path in the estimator proceeds, since
a broken estimate stopping real work would be the worse bug. Tick *Don't ask
again* to silence it (preference `MuteSolveEstimate`).

**What Cancel does.** Cancel in the progress dialog stops the solver that is
running — the process EMStudio started AND every process below it, such as
Palace's MPI ranks under `palace -np N` — and the run's next step never
starts (NEC-2's pattern pass after its sweep, the next frequency of an Elmer
or FastHenry sweep). A time limit stops a run the same way. On Linux and
macOS each process is asked to stop first and is ended outright if it is
still running 5 seconds later; on Windows they are ended at once. A Cancel
that lands in NEC-2's pattern pass before its solver has finished ends the
run there (a time limit there does not end the run: the finished sweep is
kept, without its pattern). In the Element and Array Designers the verify's
scratch document stays open until the stopped run has ended, and then
closes: about half a second for a NEC-2 verify (measured on a 15-element
Yagi), up to the 5 seconds if the solver ignores the request to stop. Until
then *Show in 3-D* and *Accept & Generate* never use it. In 1.14.0 and
older it was closed at the click, while the run could still be reading it.
⚠ Until
the release after v1.14.0 Cancel did not stop the solver at all (the dialog
closed and it ran on in the background), and a stop reached only the
process EMStudio started, so Palace's ranks ran on. What a stop still cannot
reach: a process whose parent exits before the stop has found it (rare: a
launcher starting a new child in the same few hundredths of a second as the
stop), and a program that detaches itself to run in the background. On
macOS a process id is trusted for the few seconds of a stop (it cannot be
checked against the process's start time as on Linux; macOS hands ids out
in sequence, so one is not reused that fast). The meshing steps (gmsh,
ElmerGrid) are stopped the same way, and so is the conversion behind *Show
Convection Field in 3-D View* and the convection dialogs' *Show field*
buttons (foamToVTK, behind its own progress dialog; on Windows' WSL route
the converter runs inside the distro, out of reach of a process-tree stop,
so it is also stopped there by name — not yet measured), and so is a step of
Solver Setup's Build… when you press Abort build or close the wizard and
answer Yes — the wizard then waits (up to 7 seconds) until the build has
stopped. Close (or Esc) only puts the wizard away and the build runs on; if
you then quit FreeCAD, the build is stopped the same way, without a question
(until 2026-11-25 it was left running: FreeCAD 0.21 asked, exited whatever
the answer, and the default answer was No; FreeCAD 1.1 did not ask at all). On Linux
and macOS, Ctrl-C in a terminal FreeCAD was started from reaches the solver
directly, as it always has (the solver runs in FreeCAD's own process group);
on Windows solvers run without a console, so it does not. OpenFOAM's CFD
steps are the exception: each runs apart from FreeCAD's process group (that
is what lets a stop reach its MPI ranks), so Ctrl-C does not reach it
directly — instead, on Linux and macOS, a CFD step stops whenever FreeCAD
stops, however that happens (Ctrl-C, closing the terminal, a crash).

**A conversion stopped part-way is not shown.** On Windows' WSL route the
stop by name reaches every foamToVTK in the distro. So, within one FreeCAD,
a conversion started while an earlier one's stop is still on its way waits
until that stop has returned (the Report view says so; the progress dialog
keeps its bar). It waits at most 30 seconds, then refuses with a message;
after a stop whose call into WSL timed out, it waits up to 15 seconds more.
A conversion that one of this FreeCAD's stops may have cut short, such as
*Show Convection Field* clicked again within a fifth of a second of a
Cancel, is reported as failed rather than shown: run it again. Not covered:
a stop from a second FreeCAD using the same distro, or your own `pkill`,
can still cut a conversion short unnoticed. On Linux and macOS, a
conversion ended from outside by a stop signal (the out-of-memory killer, a
Ctrl-C, a `pkill`) is reported as failed too. On Windows' native route a
converter killed from outside cannot be told by its exit code from one that
failed after writing its output, so what it wrote is still loaded; on the
WSL route that depends on the exit code `wsl.exe` passes on, which is not
measured.

**Time limits.** Every solver run also has a wall-clock limit, after which it
is stopped and the error says so: the solver time limit for each NEC-2 run
(sweep, pattern pass, a designer's run), openEMS, Elmer, Palace and FastHenry
(24 hours unless you change it in Solver Setup; see "The solver time limit"
above — until v1.18.0 these were fixed at 4 hours and 1 hour), and 10–15
minutes for meshing. NEC-2 prints nothing while it
works, and until the release after v1.14.0 its limit could never fire. When a
NEC-2 run fails, the error ends with the last lines of its output file (for
Run Solver's sweep, `case.out`), because nec2c writes the reason there and
nowhere else.

### `FullSMatrix` — one solve per port

Both full-wave backends (openEMS and Palace) excite exactly **one port per
run** by construction. One excitation gives one **column** of the S-matrix:
S11, S21, S31 … and nothing at all about S12 or S22. Reciprocity does not
close that gap — it gives S12 = S21 for a passive structure and still leaves
S22 unknown.

So a complete N-port S-matrix is **N solves**. Set **`FullSMatrix`** on the
openEMS or Palace solver to run them: each excitation solves on the *same
mesh* (which is what makes the merged matrix mean anything) and writes to its
own output directory. The pre-solve estimate multiplies its cost by the port
count accordingly — a 4-port is four solves and roughly four times the time.

⚠ **Without it you get an honest `.s1p`, not a padded `.s2p`.** Asking for an
order the solve cannot support is refused with the missing terms named. That
refusal is deliberate: writing zeros, or mirroring S21 into S12 and guessing
S22, produces a file a VNA comparison would read as measured data.

## 7. Understanding the results

- **S11 (dB)**: reflection at the port; below −10 dB is a usable match.
- **S21 (dB)**: transmission to a second port; ~0 dB passband, deep dip at a notch.
- **VSWR**: the same match expressed as a ratio; 2:1 equals −9.5 dB S11.
- **Impedance**: R + jX at the feed. Resonance = X through zero.
- **Pattern (dBi)**: gain relative to isotropic at the pattern frequency; θ is
  measured from +Z, cuts at φ = 0°/90°.
- **Touchstone (`.sNp`)**: standard S-parameter exchange format (references your
  port impedance, default 50 Ω). The ORDER follows what was actually solved:
  a single excitation gives one column of the S-matrix, so it writes `.s1p`.
  Set **`FullSMatrix`** on the solver to excite every port in turn and get a
  complete `.s2p` (or `.s3p`, `.s4p` …). Asking for an order the solve cannot
  support is REFUSED with the missing terms named, rather than filled in — a
  mirrored S21 or a zeroed S22 would read as measurement in a VNA comparison.
- All solver artifacts (decks, raw outputs, CSVs) stay in the working directory
  printed in the Report view — nothing is hidden.

## 7b. Windows users — honest status

The **workbench itself and the entire Cable Designer (Litz | Coax | Single Wire) work on Windows FreeCAD**
with no solvers installed (analytics, cross-sections, spec/BOM, ampacity, PDF
reports, CAD profile export). The Addon Manager installs the Python dependencies
(matplotlib, scipy) from this addon's `requirements.txt` automatically.

Simulation backends on native Windows:

| Backend | Native Windows |
|---|---|
| **NEC2** | ✅ **one-click** — Solver Setup → **Install…**. Downloads nec2++ 2.3.4 (~1.5 MB, per-user, no admin rights), built from unmodified upstream source and published by the EMStudio project because no NEC engine has an official Windows build. Verified byte-identical to the Linux build on the shipped dipole deck. |
| **Elmer, Gmsh** | ✅ **one-click** — Solver Setup → **Install…** downloads the official upstream builds (~354 MB and ~37 MB, per-user, no admin). Manual installers at elmerfem.org / gmsh.info still work. |
| openEMS | ✅ **one-click** — Solver Setup → **Install…** downloads the official upstream build (~50 MB, per-user, no admin) and builds the Python environment the run pipeline needs from the zip's own wheels. Needs a system Python 3.13/3.14 from python.org (the wheels cannot run on FreeCAD's bundled interpreter — the button says so up front instead of failing after the download). Verified live on native Windows: the patch gate resonates at 2.435 GHz, reproducing the openEMS tutorial's published ~2.4 GHz reference. ⚠ The −29 dB depth we quote alongside it is our own measurement, not a published figure; the gate requires the dip to be below −10 dB. |
| FastHenry | ✅ **one-click** — Solver Setup → **Install…** downloads EMStudio's own command-line build (`fasthenry-win64.zip`, ~0.24 MB, per-user, no admin rights, no compiler), published on the EMStudioFree releases page together with the exact source it was compiled from; both licence texts travel inside the zip (the M.I.T. material under its 2003 licence, FastFieldSolvers' modifications under the LGPL as they stated in writing). On Windows the Install button replaces the **Build…** button for FastHenry; a source build by hand still works with a MinGW toolchain and Solver Setup prints the flags. (FastFieldSolvers' own Windows bundle cannot be driven: its FastHenry2 is a GUI/Automation application with command-line arguments removed in 2004.) |
| Palace | ❌ no upstream Windows support — WSL2 only |

**The guided installs put binaries in `%LOCALAPPDATA%\EMStudio\solvers\` and
EMStudio finds them without touching `PATH`.** Deleting that folder just means
clicking Install again. If you see *"TLS verification failed (corporate proxy
interception?) — retrying through Windows curl/schannel"*, that is expected on a
managed corporate network and is handled automatically; verification is never
disabled.

**For Palace, the route is still WSL2** (no upstream Windows support exists).
Install Ubuntu under WSL2, install FreeCAD and EMStudio inside it, and every
Linux recipe in this manual applies unchanged — including all six solvers.
WSL2 also remains a supported alternative for openEMS. Detect Solvers is
platform-aware and shows Windows-specific guidance when run on native Windows.

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| EMStudio missing from workbench list | Symlink in the wrong Mod dir — FreeCAD 1.1 uses `~/.local/share/FreeCAD/v1-1/Mod/`, FreeCAD 26.3 `~/.local/share/FreeCAD/v26-3/Mod/` (on Linux 26.3 copies the 1.1 add-ons there on its first start) |
| "solver not found", or a solver you installed shows MISSING | Run **Detect / Install Solvers** and follow its install hint. If the solver is installed where EMStudio does not search, use that row's **Browse…** and pick the program itself (v1.15.0); a refusal says why. If a row says "Your saved path … is not being used", the saved file moved or was deleted — **Clear** it or Browse… again |
| "could not start …: [Errno 2] No such file or directory" for a solver Solver Setup shows as found | The solver was found through a relative path: an `EMSTUDIO_…` variable, an EMStudio path preference (FreeCAD's **Tools ▸ Edit parameters**, `BaseApp/Preferences/Mod/EMStudio`), or a `PATH` entry that does not start at the top of the disk. Fixed in v1.15.0 (every solver path except OpenFOAM's is now made absolute); update EMStudio, or on an older one give the full path |
| Elmer stops with "ElmerGrid not found (needed to convert gmsh meshes)", or Solver Setup's Elmer row says "⚠ No ElmerGrid beside this ElmerSolver or on PATH" | ElmerGrid comes with Elmer and is looked for beside the ElmerSolver in use, then on `PATH`. If you saved an ElmerSolver with Browse…, Clear it or Browse… to one with ElmerGrid in the same folder; otherwise reinstall Elmer. A row saying "runs use …/ElmerGrid (on PATH)" names an ElmerGrid from another folder — make sure it is the same Elmer |
| "Unsupported distribution: devuan" (or another system name) in the openEMS **Build…** output, followed by "WARNING: the dependency check above did not pass" | Harmless. It comes from openEMS's own package check (`scripts/install_deps.sh`), which knows Debian, Ubuntu, Fedora, AlmaLinux, Rocky, Alpine, Arch and Manjaro by name and does not recognise systems derived from them (Devuan, Raspberry Pi OS and others). openEMS's build script treats that check as advice and builds anyway. The packages are the same as on the parent system, so the list EMStudio shows before the build is the one to install; the `./scripts/install_deps.sh --install` command the warning suggests stops with the same message on these systems. Reported to the openEMS project (December 2026) |
| openEMS runs but no plots | Check Report view; the working dir path is printed there |
| openEMS fails at once under the Linux FreeCAD AppImage with "No module named encodings" | Fixed in v1.14.0 — openEMS's Python inherited the AppImage's `PYTHONHOME`; update EMStudio. (Measured with the 1.1.4 AppImage's `--console`; the GUI AppImage starts through the same launcher) |
| NEC2: "not straight" error | NEC2 needs line segments; curved wires come in a later phase |
| Patch resonance shifted | Increase `MeshResolution`, widen `DomainPaddingWavelengths` — but check the grid line each openEMS run prints first: away from locally refined parts the cell count grows as MeshResolution³ (doubling it is about 8× the cells), and a grid over openEMS's 1,431,655,765-cell index limit or 80 % of this machine's RAM is refused (see "EMStudio: REFUSED — grid … cells" below) |
| Microstrip \|S\| > 1 (non-physical) | The MSL port needs trace-aware meshing — set the openEMS solver's `MicrostripMeshMode = Auto` (default); ensure the ground is the PEC Zmin boundary and a substrate dielectric sits under the strip |
| "EMStudio: REFUSED — grid … cells" | The grid is too big for openEMS (its 1,431,655,765-cell index limit) or for this machine's RAM (~125 bytes per cell, over 80 % of RAM). Lower `MeshResolution`. If the message names parts that set the grid ("Local refinement of the thin parts sets this grid"), a lower MeshResolution will not shrink it much: thicken, simplify or leave out those parts, or use NEC2 for wires. `EMSTUDIO_OPENEMS_ALLOW_LARGE=1` in the environment FreeCAD starts from lifts the RAM limit only |
| "… has a smallest feature of X mm, but the FDTD cell is Y mm" | A part is thinner than one FDTD cell and local refinement cannot hold it (a foil, say), so it would be absent from the grid. The message names the part, the MeshResolution that would resolve it and what that grid costs. If it says "more than openEMS can index", no MeshResolution will run it: fill thin-walled tubes (a PEC tube and a solid rod of the same OD are identical from outside — the message says when that is safe; never a tube with anything inside it, and only when its axis can be read from its faces), thicken or leave out thin plates, or model wire antennas in NEC2 |
| "… lies inside it, so it is a coax or feed structure … must NOT be filled" | The part refused for being thinner than one cell is a tube with something in its bore: an inner conductor, a dielectric or a port. Filling it would delete the feed. Thicken its wall OUTWARD to at least one cell (keeping the inside diameter keeps the line impedance), or feed the antenna with a lumped port where the line ends and leave the line out |
| "Local refinement could not resolve every thin part …" | Resolving every part locally needs more cells than openEMS can index; the finest parts were left at the global cell and are named. Thicken, simplify or leave them out, fill thin-walled tubes whose bore carries no field, or use NEC2 for wires |
| "WARNING - material …: the reference … reaches no geometry" | That reference is not in the model — re-pick the face or part, or remove the sketch or edge from the volume material |
| "NOTE - material …: '…' is referenced WHOLE … ALSO brings in …" | A group you referenced whole contains parts you did not pick, and they are in this material too. Remove the group reference if they should not be |
| "WARNING - '…' and '…' … at the same Priority" | Two materials fill the same volume and openEMS has no rule for the tie. Give the one that should win the higher `Priority` |
| "WARNING - … the STL openEMS reads for 'X' has N edge(s) shared by more than two triangles …" | Two faces of the part touch along a line or at a point (a clamp closed on itself). openEMS drops those triangles and can fill a few cells wrongly near there. Open a small gap, or make the parts overlap |
| "… is NOT in the model at all" | The STL is not closed (an imported mesh with a hole, or a tilted sheet drawn as a face). openEMS counts no point inside an open surface. Close the mesh or export it from a solid; draw flat sheets axis-aligned |
| "openEMS could not place port N on the FDTD grid and left it out of the simulation" | openEMS dropped that port: its ends collapsed onto one grid line, or it lies outside the simulation domain. Draw the port edge across the feed gap from one conductor to the other, with both ends ON metal, along the port's `Direction` |
| "openEMS finished, but the result for port N is not a number" | The run produced NaN — almost always a port that was not in the simulation. See the row above. With a lumped load in the model the message names the loads first: a load that made the run unstable gives exactly this (see the NaN row below) |
| "openEMS's field energy is not a number (NaN) … its first progress report" | The simulation became numerically unstable; EMStudio stopped it at once (it used to run to `MaxTimesteps`). With a lumped load: a high-impedance load in a small cell — give it a longer gap (its length, not its cell count), draw it as a line instead of a box, or lower its impedance. Without one: look for a material with an extreme value in a tiny cell |
| "REFUSED - load '…' is too high an impedance for the grid cell it sits in" | It would need less than a quarter of openEMS's time step to stay stable. Lengthen its gap (the length counts, not the number of cells — keep it one cell if you can), draw it as a line, or lower its impedance |
| "REFUSED - … lumped load(s), which need openEMS v0.37.0-rc1 or later" | Update openEMS (Setup ▸ Solver Setup), or solve the loads with NEC2. If it says the package reports NO usable version, reinstall openEMS so `import openEMS; print(openEMS.__version__)` in its Python prints the real one. Not checked on Windows: what version the one-click openEMS package reports — if it is refused there, solve the loads with NEC2 |
| "re-running with openEMS's own time step for this model" | Not an error: a substrate under the smallest cells made openEMS's step larger than EMStudio's estimate, and the load guard needed the real one |
| "the per-load read-out failed its own check at N of M frequencies" | Those frequencies show no number. At a band edge, or at a sharp resonance of a high-Q load, the run usually stopped too early: set `EndCriteriaDB` to −60 or −80 dB (at the default −40 dB the test dipole had no number at its band's bottom edge, 300–380 MHz). Across the band, usually a high-impedance part spread over several cells (the notes say so). The S-parameters do not depend on it |
| "NEC-2 could not solve the model at X MHz … the input impedance (or the current) of wire (tag) T, NEC segment S (numbered over the whole model, not along the wire), is NaN (not a number)" | NEC-2 found no solution at that frequency (it prints NaN and exits normally), so EMStudio takes nothing from the run. Check the model's loads and wire geometry — a load with no impedance at all is one known cause. S is NEC's segment number counted over every wire, so on a model of several wires it can exceed the named wire's own count. EMStudio 1.14.0 and older showed this as a sweep with ONE point, a dead short (Zin = 0 + j0) at the top frequency, with no error; the Antenna Isolation Matrix said "wire tag 1 has 0 segments" |
| "The analysis sweep cannot be run by NEC-2: FrequencyStart is 0 MHz …" (or FrequencyStop, or a negative value) | NEC-2 has no solution at 0 Hz (DC) or below: it prints NaN there, and a negative frequency can keep nec2c running until the time limit. Set the analysis's `FrequencyStart` and `FrequencyStop` above 0 Hz. Nothing was run. EMStudio 1.14.0 ran a sweep from 0 Hz and left the 0 Hz point out without a word; from a negative start NEC-2 ran on with nothing to stop it |
| "WARNING - port N lies INSIDE the metal of 'Part' along its whole length … so it is shorted" (or "lies ON the metal of", for a flat face) | The port was attached to a face or an edge of the conductor itself (or its line was drawn inside it). Metal takes every cell of it and the result is |S11| = 1 everywhere. Leave a small gap where the feed is, draw a line across it from one conductor to the other, and put the port on that line |
| "WARNING - port N passes THROUGH the metal of 'Part' between its ends" | There is metal standing in the gap the port crosses, so the port is shorted across it. Draw the line across ONE gap with air all the way between its ends |
| "WARNING - port N's line runs D mm into 'Part' at its … end: only G mm of the L mm drawn is in air" | The line was drawn a little way into the metal, and the result is then wrong, more so the deeper it runs in (measured on tutorial 43's coax probe in WR90: 0.6 mm too far turned a −27 dB match into −15 dB; 3 mm too far, −1.4 dB). End the line ON the metal's surface at both ends and run again — or answer **Fix it** when Run Solver asks (it turns on the port's `TrimToAir`, which uses only the in-air part of the line) |
| "NOTE - left out of this run: 'Part' (…)" | The part is on the analysis' Leave Out of Simulation list, or it is a Body whose every feature is suppressed in FreeCAD. The solver did not see it. Select it and click **Leave Out of Simulation** again (or un-suppress it) to put it back |
| "NOTE - material 'M' is air … and is given no finer cells of its own" | The material is exactly free space and takes no space from another part, so it alters nothing; it only sets the size of the model. To leave a part out altogether use **Leave Out of Simulation** |
| "NOTE - port N's line is drawn D mm into 'Part' … Its TrimToAir switch is on" | The run used only the part of the port line that is in air, as you asked with **Fix it** (or the port's `TrimToAir`). Nothing to do |
| "WARNING - port N touches no metal at one end / either end: … the nearest metal, 'Part', is D mm away" | The port is drawn in air. A lumped port is simulated exactly where it is drawn, so its S11 and impedance mean nothing. Draw the port edge from one conductor to the other with both ends ON metal (snap to the vertices or faces) |
| "NOTE - waveguide port N (TE10, …) only carries its mode above its cut-off of X GHz, so the K frequency sample(s) from A to B are left out" | The sweep starts below the port mode's cut-off, where openEMS's waveguide port gives no number. The result starts at the first sample above cut-off. Start the band above the cut-off (TE10: c / 2a; WR-28 21.08 GHz) to keep every sample. A band wholly below the cut-off is refused before anything is written: check the port face (a and b come from its size) and its `WaveguideMode` |
| "openEMS finished, but the result for port N has no number below X GHz … the TE10 cut-off of waveguide port M" | The deck kept samples below the waveguide cut-off (an edited or old deck). Re-run it from EMStudio, or start the band above X GHz |
| "WARNING - openEMS stopped at its timestep limit" / "had to CUT its excitation pulse" | The run ended at `MaxTimesteps` before the fields decayed, so the S-parameters come from a truncated signal. Raise the openEMS solver's `MaxTimesteps` and re-run — a VHF antenna meshed down to millimetre hardware can need 100,000+ steps; the default is 30000. A NOTE instead ("ran all N timesteps … without measuring the field energy") means openEMS never measured the decay (it measures every ~4 s, so short runs are unmeasured) |

**Still stuck?** Ask in GitHub Discussions ▸
[Q&A](https://github.com/king-aj3/EMStudioFree/discussions/categories/q-a) (also
**Help ▸ About EMStudio ▸ Questions**). Something EMStudio got wrong — a crash,
a failed install, a number that disagrees with a reference — is an
[issue](https://github.com/king-aj3/EMStudioFree/issues/new/choose): paste the
actual error text and FreeCAD's version block (**Help ▸ About FreeCAD ▸ Copy to
clipboard**). EMStudio Pro licence or install trouble → support@ajj3.us.

## 9. Validation

Every physics feature ships with an automated gate (`tests/validation/`):
half-wave dipole (feedpoint R and 2.13 dBi pattern vs literature), patch antenna
(resonance vs the published openEMS reference), STL import (2.425 GHz against the parametric 2.435 GHz),
wire analytics (exact-solution self-checks), FastHenry cross-validation of the
litz model (0.0% at the litz design point), **induction heating** (billet eddy
power vs the exact Bessel solution: +0.03% at 1 kHz; solenoid B vs the
current-sheet formula: −0.04%), **WPT coupling** (L/M/k vs Grover/Maxwell
coil formulas: all within 0.5%), the **microstrip notch filter** (S21 notch
3.662 GHz vs the analytic open quarter-wave 3.683 GHz and the openEMS tutorial
3.671 GHz; passive to −0.03 dB), and the **Palace** eigenmodes — rectangular
(TE101 within 0.001%) and **cylindrical via BREP** (TM010 +0.25% vs Bessel) — plus
WR-90 wave-port S-parameters (|S21| 0.00 dB, phase 0.002°) and coaxial-line
lumped-port S-parameters (Z0 49.94 Ω, phase slope 0.043°). For **VLF/LF** the
electrically-small analytics self-check against the textbook closed forms, and the
**monopole over ground** validates NEC2 driven at 100 kHz — a short λ/10 mast over
perfect ground gives Re(Zin) 4.02 Ω vs the analytic radiation resistance 3.95 Ω, a
λ/4 monopole ≈ 36.5 + j21 Ω, and a finite (Sommerfeld) ground drops the radiation
efficiency to a few percent. Run them yourself:

```bash
freecadcmd tests/validation/dipole_nec2.py
freecadcmd tests/validation/monopole_nec2.py        # VLF/LF monopole over ground (NEC2 + GN card)
freecadcmd tests/validation/isolation_nec2.py       # co-site antenna isolation matrix (NEC2 Y-matrix)
freecadcmd tests/validation/patch_openems.py
freecadcmd tests/validation/patch_stl_openems.py
freecadcmd tests/validation/msl_notch_openems.py   # microstrip notch (~40 s)
python3 tests/validation/openems_preflight.py       # openEMS grid count, index limit, RAM test (no solver needed)
freecadcmd tests/run_gate.py tests/validation/stl_mesh_openems.py       # openEMS geometry: references, refusals, local refinement, watertight STLs, port placement
freecadcmd tests/run_gate.py tests/validation/preflight_live_openems.py  # the same through real openEMS runs: refusals, dropped ports, NaN results, waveguide cut-off
freecadcmd tests/validation/cavity_palace.py        # Palace box eigenmodes
freecadcmd tests/validation/cylcavity_palace.py     # Palace cylindrical (BREP) eigenmodes
freecadcmd tests/validation/waveguide_palace.py     # Palace wave-port S-params
freecadcmd tests/validation/coax_palace.py          # Palace coax lumped-port S-params
freecadcmd tests/validation/fastsweep_palace.py     # Palace adaptive fast frequency sweep
freecadcmd tests/validation/amr_palace.py           # Palace adaptive mesh refinement (AMR)
freecadcmd tests/validation/circwaveguide_palace.py # Palace general-BREP driven wave ports
python3 tests/validation/mmwave_palace.py           # Palace full-wave at ~40 GHz and up
python3 tests/validation/freq_guard.py              # quasi-static frequency-validity guard
python3 tests/validation/small_antenna.py           # VLF/LF small-antenna analytics + band picker
python3 tests/validation/cosite.py                  # co-site interference (IMD/desense/D-U + optimizer)
python3 tests/validation/propagation.py             # point-to-point path loss (FSPL/knife-edge/plane-earth)
python3 tests/validation/coverage.py                # DEM import + terrain profiles + coverage heatmap + KML + LF/MF ground-wave (P.368) + multi-station D/U contours + multi-edge diffraction + Hata/COST-231
python3 tests/validation/lfmf.py                    # P.368-10 spherical-earth ground wave — 2497-point oracle grid + official NTIA examples (passes on Apple Silicon since v1.14.0)
python3 tests/validation/p452.py                    # ITU-R P.452-18 — official CG-3M examples (needs ITU maps: itu_maps.install_p452_maps())
python3 tests/validation/p2001.py                   # ITU-R P.2001-6 — official examples (needs ITU maps: itu_maps.install_p2001_maps())
python3 tests/validation/cable.py                   # §2 Cable Designer — coax/pair/bundle + insulated-bundle MoM C (Paul + GETCAP anchors)
python3 tests/validation/wire_fasthenry.py
python3 tests/validation/wire_current_sharing.py
python3 tests/validation/induction_elmer.py   # or freecadcmd (adds the template path)
python3 tests/validation/wpt_elmer.py         # or freecadcmd (adds the template path)
```
