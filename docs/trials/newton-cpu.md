# Trial: Newton on CPU as a second engine

PRV-30, 14 November 2026. One preset per generator, written by the releases of
13 November, opened in [Newton](https://github.com/newton-physics/newton) 1.8.0
on CPU (2 cores, no GPU) from the file alone, with the XPBD solver. The MuJoCo
Warp solver was left out on purpose: it is the algorithm the generators are
already checked with. The script is `scripts/newton_trial.py`.

This was a trial. Option 1 below was then taken (23 November 2026): Newton is
now a column of the engine matrix, checked in CI on every preset; see
[Outcome](#outcome-newton-in-ci) at the end.

## Answers

| Question | Answer |
|---|---|
| Do the files open unchanged? | Grains and fasteners: yes, with exact masses; they simulate correctly once the contact gap is set, which the PhysX layer already does. Cables: the file opens, but Newton locks every cable joint, so the cable is a rigid bar (finding 2). Cloth: not read (finding 3). |
| How long on CPU? | Seconds to about a minute per scene (table below), slower than MuJoCo but usable in CI. |
| How far from MuJoCo? | Grains and fasteners: same masses and same outcome (at rest on the ground, nothing through it), with higher residual speeds in XPBD. Cables and cloth: no comparison is possible yet. No preset was compared value by value. |

## What was run

| Generator | File | Newton sees | Mass, Newton / pack | Simulated | Wall time | Result |
|---|---|---|---|---|---|---|
| Granulaire | `granulaire_crushed_gravel.usdc`, 60 grains | 60 bodies, 121 shapes | 0.073164 / 0.073164 kg | 6 s | 24 s | at rest, none below the ground |
| Filaire | `filaire_usb_c_physx.usda` | 1014 bodies, 1014 joints with **0 degrees of freedom**, 2453 shapes | 0.266560 / 0.266561 kg | 2 s | 65 s | rests on the ground, but as rigid bars: not a cable test |
| Quincaillerie | `scene_physx.usda`, M10 screw, nut, washer and their assembly | 6 bodies, 2075 shapes | 0.081724 / 0.081724 kg | 1 s | 40 s | at rest, assembly in place |
| Maillage | `maillage_tea_towel_omniphysics.usda`, 12 pieces | no cloth (see below) | not read | not run | | import only |

Import takes 1 to 7 seconds. The first run also compiles Newton's kernels
(about a minute, cached afterwards). The MuJoCo pile test of the same gravel
takes 9 seconds for 6.2 simulated seconds.

Residual linear speed at the end: 3 to 9 mm/s in XPBD. The MuJoCo pile test
ends below 0.2 % of its reference speed, so XPBD is noisier at rest; a check
in Newton needs its own tolerance, not MuJoCo's.

## Findings

### 1. Newton's default contact gap is 0.1 m

A shape with no authored gap gets 0.1 m, a robot-scale default. For parts a
few millimetres across, every shape is then "near" every other one: the
fastener scene starts with 103 450 candidate contacts, which is exactly the
size of the contact buffer. Contacts are dropped, and the nut falls through
the ground; cable segments do the same, and one grain of the gravel got a
non-finite angular velocity.

With a gap suited to the parts, all three scenes are stable. Two ways, both
tested:

- open the PhysX engine layer with Newton's PhysX resolver
  (`--physx`): the layer's `physxCollision:contactOffset` becomes the gap.
  No change to the files. Contacts at start: 6 188 for the fasteners.
- set the gap in the script (`--gap 0.0005`), for files that have no PhysX
  layer (Granulaire).

The files are not at fault: OpenUSD has no standard attribute for a contact
gap. But it means "opens in Newton" is true and "simulates in Newton as it
is" is not, unless the gap is given.

### 2. Newton locks Filaire's cable joints

A Filaire cable is a chain of rigid segments. Each joint is a generic
`PhysicsJoint` whose three translations are locked (`LimitAPI`, low above
high) and whose three rotations are free and carry the bending and torsion
stiffness in a `DriveAPI`. In UsdPhysics an axis of a generic joint with no
limit is free.

Newton's importer builds the degrees of freedom of such a joint from its
limits only: an axis with no `LimitAPI` gets none. The 996 cable joints of the
USB-C file come out with 0 degrees of freedom, and the stiffness is not read.
The cable is then a set of rigid bars. It rests on the ground, which says
nothing about a cable.

Checked by adding, in memory, a wide rotation limit (±170°) to every cable
joint and nothing else: Newton then gives each joint 3 rotational degrees of
freedom and reads the stiffness exactly (0.0583 and 0.0835 N·m/rad for
0.0010176 and 0.0014567 N·m/deg in the file), and the cables stay stable for
1 s. So the limit is in Newton's reading of free axes, not in the values the
file holds. No sag, coil or insertion was run.

Separately, Isaac Sim's own Newton backend did not support cables or
deformables as of Isaac Sim 6.0.1 (NVIDIA's answer on its forum); that is
about Newton's rod model, which Filaire does not use.

### 3. The cloth layer uses names Newton does not read

Maillage's layer applies `OmniPhysicsDeformableBodyAPI` and
`OmniPhysicsSurfaceDeformableSimAPI`, with `omniphysics:` attributes. Newton
reads the names of the AOUSD proposal: `PhysicsDeformableBodyAPI`,
`PhysicsSurfaceDeformableSimAPI`, `physics:` attributes. With the layer as it
is, Newton sees no cloth.

A copy of the layer with only those names changed imports as 12 cloths,
18 728 particles, 0.799525 kg: the pack's mass exactly. Newton then warns
about three details: `restBendAnglesDefault` is `flatDefault` in the layer
(`flat` expected), thickness is expected on the geometry and not on the
material, and the shear stiffness is not used. No drape was simulated: on two
cores, 18 728 particles were out of this trial's budget.

### 4. Newton needs its own environment

`newton[sim]` installs MuJoCo 3.x, which replaces the MuJoCo 4.0.1 the
generators are checked with. `newton[importers]` alone is enough for this
trial, but it pins `usd-core` 26.8, below the 26.11 used here. A Newton check
therefore runs in a separate job with its own environment.

### 5. What matched without any work

Bodies, colliders, the ground, friction and the masses were all read from
plain `UsdPhysics`. The masses agree with `instances.csv` to the last digit in
the three rigid generators, which is an independent confirmation that the
files say what the pack says. Joints are the exception (finding 2).

## Not done

- No drape, sag, coil, plug or threading test: only settling at rest.
- Nothing about cable behaviour: with the joints locked there is no cable.
- Friction and thread contact were not examined: settling shows stability,
  not that contact behaves as in MuJoCo.
- No value-by-value comparison with MuJoCo.
- One preset per generator, one seed.
- The VBD solver was not tried.

## Options

1. **Add Newton as a third engine**, in its own CI job, for what it reads
   today: import and mass agreement for every preset of the four generators,
   settling for grains and fasteners. The matrix says, per generator, what
   Newton reads and what it does not, and that the two gaps (free joint axes,
   cloth schema names) are on Newton's side of the file.
2. **Add a Newton engine layer** to the contract (`<file>_newton.usda`) that
   authors the contact gap, wide limits on the cables' rotation axes, and for
   Maillage the proposal's schema names, so that the files simulate in Newton
   with no option. This is a feature and a contract change.
3. **Stop here**: the matrix says "Newton 1.8.0: tried on CPU, see the trial".

## Outcome: Newton in CI

23 November 2026, option 1. `scripts/newton_check.py` runs in Primvaria's CI
(job "Newton on CPU, every preset"): it writes a small pack of every preset of
the four generators, then opens each file in Newton 1.8.0 with XPBD on CPU, in
its own environment (finding 4). About 3 minutes to write the packs and 6 to
check them on two cores. What it checks:

| Generator | Files | Checked |
|---|---|---|
| Granulaire | 25 presets, 24 grains each, deformables off | mass equals the pack's; after 2 s every pose finite, no centre of mass below the ground, every grain below 5 cm/s. Contact gap: a quarter of the smallest grain, at most 0.5 mm (finding 1) |
| Quincaillerie | the 31 parts of the catalogue, each from its own PhysX layer | the same, after a 5 cm drop onto Newton's ground plane (an asset file has no ground) |
| Filaire | 20 presets, one cable each | mass equals the pack's; joints and degrees of freedom recorded, no settling (finding 2) |
| Maillage | 12 presets | what Newton reads, recorded (finding 3) |

All pass. The run found one more gap on Newton's side:

### 6. Newton refuses joints outside an articulation

The 10 battery holders carry a clip or a spring joint between two of their
bodies, with no `PhysicsArticulationRootAPI`: in UsdPhysics such a joint is
simulated as a constraint. Newton 1.8.0 refuses it when the model is
finalized ("joints not belonging to any articulation"). The check records the
refusal for these files instead of failing.

A check that passes says what is in the table above and no more: settling at
rest is stability, not contact behaving as in MuJoCo, and nothing here is a
cable or cloth test.

## Newton layers (24 November 2026)

The gaps above were on Newton's side, but every one of them can be met by the
file without breaking it. Each generator now writes a Newton layer beside each
file with physics, `<file>_newton.usda` (contract section 9, a new engine layer:
no new contract version, the files and the other layers unchanged), and
`generate --engines` chooses which layers are written:

| Finding | What the Newton layer adds |
|---|---|
| 1. contact gap | `newton:contactGap` on every collider: the asset's contact offset (Quincaillerie, Filaire), a quarter of the grain (Granulaire) |
| 2. free joint axes locked | a ±170° limit on each rotation between two cable segments, never reached |
| 3. OmniPhysics deformables not read | Maillage's cloth in the AOUSD proposal's schemas (`PhysicsSurfaceDeformableSimAPI` and the rest), the same values |
| 6. joints outside an articulation refused | `PhysicsArticulationRootAPI` on each battery holder |

`scripts/newton_check.py` now opens the Newton layers with Newton's own schema
resolver and sets nothing itself. 98 of 98 pass on CPU:

| Generator | Checked |
|---|---|
| Granulaire, 25 presets | mass as the pack; at rest on the ground after 2 s |
| Quincaillerie, 41 assets, holders included | mass as the pack; at rest after a 5 cm drop |
| Filaire, 20 presets | mass as the pack; hung from its first segment, the cable bends under its weight (a rigid one would not move) |
| Maillage, 12 presets | read as cloth, mass as the pack; raised 5 cm, at rest on the ground after 1 s |

What it does not say: a hung cable keeps swinging, because under XPBD the
drives' damping has almost no effect (100 times the damping changed the swing
speed by under 10 %).

### Compared (24 November 2026)

The check now measures two things against a reference, and reports them in its
summary without failing on them:

| What | Newton | Reference | Ratio |
|---|---|---|---|
| USB-C sample, 13.8 cm, cut ends, held flat at one end: tip drop | 108.9 mm (XPBD) | 13.8 mm, beam theory w L⁴ / (8 E I), E I and w read from the file as Filaire's MuJoCo sag check reads them (MuJoCo: within 5 %) | 7.9 |
| Napkin, 300 vertices, Maillage's Cusick drape test: drape coefficient | 0.27 (VBD) | 0.44, Maillage's MuJoCo drape test on the same file | 0.61 |

Newton reads the cable's drive stiffness as written (converted from per degree
to per radian), and 5 or 100 XPBD iterations give the same drop: under XPBD a
Filaire cable is far softer than its own stiffness. Whether that is how XPBD
treats a drive's stiffness (its compliance) or something the file could say
differently is not settled. For cloth, XPBD is no measure at all: on the
pedestal the napkin stretches until it reaches the floor; VBD, Newton's cloth
solver, holds it, and it drapes more than in MuJoCo. Which of the two drapes
like the real fabric is not known: neither is calibrated against a measured
drape coefficient. The VBD figure turned out not to be a measurement at all:
see "Why the cloth drapes differently" below.

### Why the cable was soft (24 November 2026)

Under XPBD the drives had no effect at all: the same sag with their stiffness
times 0 or times 1000. A chain built in Newton itself with the same masses
does the same, and holds once the segments' inertia is a thousand times larger:
XPBD cannot hold a drive against a segment of about 1e-10 kg m². Filaire's
MuJoCo model already meets this with a joint armature; the Newton layer now
adds the same armature to each segment's inertia (XPBD has no joint armature),
mass unchanged (filaire#46). The cable then holds its shape and comes to rest,
but its bend depends on the iteration count, because Newton's XPBD starts each
iteration's multipliers from zero (`lambda_in = 0` in its joint kernel):

| XPBD iterations | 5 | 20 | 50 | beam theory |
|---|---|---|---|---|
| tip drop | 13.4 mm | 5.1 mm | 3.4 mm | 13.8 mm |

A file cannot set the iteration count, so a cable's stiffness in Newton's XPBD
is the solver's choice as much as the file's.

### Why the cloth drapes differently (25 November 2026)

The napkin of the comparison (300 vertices, MuJoCo 0.44) was opened from its
Newton layer and the VBD drape run again, changing only the solver.

What Newton reads from the file is what the file says: the mass, Young's
modulus, Poisson's ratio and thickness exactly; the membrane stiffness as
E t / (1 − ν²) and the bending stiffness as E t³ / (12 (1 − ν²)), which is the
fabric's bending rigidity B exactly (1.5e-5 N m for the napkin). VBD then uses
that value as the stiffness of each edge's hinge per unit of edge length
(energy ½ k L (θ − θ₀)²), so the plate it simulates is softer than the one the
file describes, and softer the finer the mesh. Measured on a strip clamped at
one end (10 cm × 4 cm, 0.2 kg/m², B = 4.9e-3 N m, VBD with 500 iterations, 2 s),
whose tip drop is 5.0 mm by plate theory:

| Mesh | edge_ke = B (as imported) | edge_ke = 100 B |
|---|---|---|
| 2 cm cells | 61 mm | 8 mm |
| 1 cm cells | 91 mm | 49 mm |

With edge_ke = B the strip is still creeping after 2 s, so those drops are lower
bounds. That is how Newton's importer converts the AOUSD proposal's stiffness,
not something the file could say differently without writing a value that is
wrong for every other reader. Reported to Newton:
[newton#5638](https://github.com/newton-physics/newton/issues/5638).

It is not what makes the drape differ, though. The result depends mostly on how
far VBD is let converge:

| VBD iterations | time step | drape coefficient |
|---|---|---|
| 10 (Newton's default, the check's) | 1 ms | 0.27 |
| 20 | 1 ms | 0.29 |
| 50 | 1 ms | 0.43 |
| 100 | 1 ms | 0.56 |
| 50 | 0.5 ms | 0.63 |

Bending 1000 times stiffer, at 10 iterations, gives 0.37. In every run the
cloth stretches by under 2.5 % and still moves at about 0.1 m/s after the
test's 5 s, so none of these is a draped state at rest. The 0.43 at 50
iterations is close to MuJoCo by chance.

So Newton's VBD drape coefficient is not a measure of the file, and the engine
matrix no longer gives it as one. The check still reports it, at Newton's
default settings, to show if a Newton release changes it. A layer could set
the iteration count (`newton:maxSolverIterations` on the physics scene, which
`SolverVBD` applies when its custom attributes are registered before the
import), but no count gives a stable answer here, so the Newton layer does not
set one. What would: Newton converging the drape to rest on CPU in a time CI
can afford, or a bending stiffness that does not depend on the mesh.

### 7. Newton raises the inertia of small bodies (14 December 2026)

Newton 1.8 checks every body's inertia when it builds a model. Below a floor,
`1e-10` kg m² by default (meant for robot links), it adds `1e-6` kg m² to the
body's principal moments and warns "Inertia validation corrected N bodies".
Many of the suite's bodies are lighter than that floor, and their inertia, as
written or as Newton computes it from their colliders, is right:

| Bodies | Inertia (kg m²) | Raised by |
|---|---|---|
| Granulaire grains of most presets, from regolith dust to the smaller gravel | 1e-22 to 1e-11 | 1e5 to 1e16 times |
| Filaire's latch arms and ferrules (RJ45, DisplayPort, LC) | 1e-11 to 1e-10 | 1e4 to 1e5 times |
| Quincaillerie's 2 mm dowel pin (ISO 8734 2x6) | 7e-11 | 1e4 times |

Raised, a grain turns like lead: the check passed, but on a body that was not
the file's. The check now keeps the files' inertia
(`builder.inertia_absolute_tolerance`, set to `1e-20`). All 169 checks pass
with it, except the two regoliths: their finest dust, under about `1e-16`
kg m², goes non-finite in XPBD at a 1 ms step. For them the check falls back
to Newton's default floor and says so in its line ("inertia of 24 raised by
Newton (too small for XPBD at 1 ms)"). This is a limit of the solver at that
step, not of the file: in Newton, set `inertia_absolute_tolerance` on the
`ModelBuilder` to keep the files' inertia, and use a smaller step for
sub-millimetre grains.
