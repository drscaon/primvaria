# MuJoCo export (MJCF)

`primvaria mjcf` writes the MuJoCo model of a generated OpenUSD file, as one self-contained MJCF
file: the meshes are in the file, nothing else is needed. It reads only the OpenUSD file, as an
engine would, so it works the same on the assets of the four generators and on a stage made by
`primvaria compose`.

```bash
pip install "primvaria[sim]"
primvaria granulaire generate --preset river_pebbles
primvaria mjcf output/river_pebbles            # writes output/river_pebbles/granulaire_river_pebbles.xml
primvaria mjcf scene.usda -o scene.xml         # a composed stage
primvaria mjcf output/beach_sand --scale 50    # sand: scaled units, see below
```

```python
import mujoco

model = mujoco.MjModel.from_xml_path("output/river_pebbles/granulaire_river_pebbles.xml")
```

A folder is searched for its generated files; the engine layers (`_newton`, `_physx`,
`_omniphysics`) and material libraries are left out, since the base file holds everything the
export reads. Before writing, the model is compiled in MuJoCo when MuJoCo is installed, so a file
MuJoCo would refuse is reported instead of written (`--no-check` writes it anyway).

From Python: `primvaria.mjcf.to_mjcf(stage)` returns the MJCF text, `primvaria.mjcf.export(path)`
writes it.

## What the model holds

| In the OpenUSD file | In the MJCF |
|---|---|
| rigid body, mass, centre of mass, inertia | body with its inertial; a free joint unless jointed or kinematic |
| a mass without inertia (Granulaire's grains) | MuJoCo works the inertia out from the collider, as engines do |
| collider `Cube`, `Cylinder`, `Capsule` | box, cylinder, capsule |
| collider `Mesh` (convex hull approximation) | mesh, which MuJoCo collides through its convex hull |
| physics material | sliding friction of each geom |
| revolute and prismatic joint, drive, limits | hinge or slide with stiffness, damping, spring reference, range |
| a joint's dry friction (`filaire:jointFriction`: a bayonet's sleeve, a coupling nut) | the joint's `frictionloss` |
| generic joint (Filaire's cable links) | one slide per free translation, one hinge per free rotation (X, Y, Z) |
| fixed joint (Filaire's connector on its cable) | the body nested without a joint |
| Maillage cloth (`maillage:*` stiffness, mass, friction, `pin` primvar) | flex shell with the Young's modulus and thickness that give exactly its tensile stiffness and bending rigidity; pinned vertices pinned |
| visual mesh and its material | mesh geom that does not collide and has no mass, in the material's diffuse colour |

Identical meshes (the copies of a grain, the parts of a scene) are written once.

**Spring rest.** UsdPhysics defines a drive's rest as the pose where the two joint frames
coincide, not the pose authored in the file. A coiled or slack cable is not at rest, its links
are bent. The export keeps both: the model loads in the authored pose, and each joint's spring
reference is the joint value where the frames coincide (plus the drive's target). For Filaire's
cables that rest is the straight cable; the tests check it to a millionth of a degree.

## Numerical additions

These are not in the file, and the exported file says so in a comment. None changes a static
equilibrium.

- **Parts that fit or latch get the settings their generator checks them with.** MuJoCo's default
  contacts (a 20 ms time constant) let parts go through each other under a push: with them, a plug
  pushed with 15 N went tens of millimetres through its receptacle, none of Filaire's eight
  articulated connectors latched, and a dowel pin 13 µm too wide for its hole went in. Both sides
  of a mating need the same contacts, so the settings follow the file's mate frames, whether it has
  moving parts or not.
  - A Filaire file, cables with their connectors or the receptacles (it holds a `MateFrame`):
    Filaire's fit checks' settings, a 0.1 ms time step, stiff contacts and limits (solref 0.5 ms,
    solimp 0.95 0.99 0.0001), `impratio` 10, and an armature of 1e-8 kg m² on a sprung latch arm.
    Its time step is five times smaller than that of a file without them, so its cables take five
    times longer to compute than the times below.
  - Quincaillerie's pins, pegs and their holes, screws, nuts and washers (the `quincaillerie:role`
    of their mate frames is `pin`, `peg`, `bore`, `male_thread` or `female_thread`): the same
    settings; their time step and contact stiffness are those of its screwing check.
  - Quincaillerie's battery cells and holders: its insertion check's settings, a 0.5 ms
    time step, 2 ms contacts with torsional friction, an armature (added inertia) of 2e-6 kg m² on
    hinges and 0.01 kg on slides, and stiff hinge limits.
- The axes of generic joints (Filaire's links, very stiff and very light) get the armature that
  keeps their highest frequency under 0.3 / time step and at least critical damping for it, as
  Filaire's own MuJoCo model does.
- Time step 0.5 ms and the implicit-fast integrator; with cloth, Maillage's settings (the
  `discrete` integrator, the only one that integrates flex elasticity implicitly, the CG solver,
  and a step small enough for the stiffest piece).

## Scaled units for fine grains

MuJoCo refuses a moving body whose inertia is below 1e-15 kg m², and its contact tolerances are
coarser than a sand grain. The finest of Granulaire's grains (beach sand did, on 21 December) are
therefore refused at real scale, with a message that points to `--scale`; slightly larger ones load
but meet the coarse contacts. Use `--scale` for every preset Granulaire's physics notes list as not
usable as rigid bodies at real scale (sands, regoliths, glass beads). With `--scale K` every length and the gravity
are multiplied by K and every mass by K³. With gravity and frictional contact as the only forces,
the motion is the same in time as at real scale (same Froude number, same mass ratios, same
friction coefficients); only the numbers MuJoCo sees change. Granulaire's own MuJoCo pile test runs
the same way, with grains of at least 2 cm. A file with joints or cloth is not scaled, since its
springs would not follow.

## Limits

- **Cables are slow.** Every link keeps its three rotations, as the file says. On a two-core CPU,
  at the former 0.5 ms step, 2 s of a 1 m Ethernet cord took 61 s to compute, a 1 m USB-C cord
  159 s, a coiled handset cord 23 s; at the 0.1 ms step of connectors (above), about five times
  longer. Filaire's own drop test drops the twist and merges links to run faster; the export does
  not, since it would no longer be the file's cable.
- **The moving parts are checked by their generators' tests, not in a whole scene.** Filaire's
  fit checks and Quincaillerie's insertion check run with the time step, contacts, armatures and
  limits the exported file holds (below); a cable with its connector in a scene is not checked
  against them as a whole.
- **Cloth:** air drag cannot be written in MJCF (Maillage's drape test applies it as a force), so an
  exported cloth swings longer than in Maillage's test.
- **Looks:** one diffuse colour per mesh; textures and other material inputs are not exported.
- Tested with MuJoCo 4.1.0.

## What was checked

Fits, on 23 December, each part from its own exported file, pushed along its axis:

- an 8 mm dowel pin with 7.7 µm of clearance goes through its 12 mm thick block, and a pin 13 µm too
  wide stops at the entry, 2.0 mm deep (its chamfer), pushed with 0.2, 5 or 29 N; with MuJoCo's
  default contacts, the export's former ones, both pins went in at every push;
- an M8 nut kept from turning on its screw moves by its thread's play, 0.14 mm, up to 20 N (0.46 mm
  at 20 N with the default contacts); turned, it advances by one pitch per turn with both.

Articulated parts, on 21 December:

- the joints the export writes for Filaire's eight articulated connectors (RJ45, DisplayPort and
  SATA latches, LC and SC fibre, the FC nut, the ST and BNC bayonets) equal what Filaire's checks
  read from the file: stiffness, damping, dry friction, limits, rest;
- Filaire's own fit checks (latch, bayonet, screw, push-pull), run with the time step, contacts,
  armatures and limits read from the exported files (cable and sockets), pass for all eight, with
  the same numbers as with Filaire's settings; with the export's former settings all eight failed;
- Quincaillerie's battery insertion check, run on the exported model (sound AA, AAA, C, D and 9V
  cells in their holders, normal and reversed), passes all ten, with the same results to the
  hundredth of a millimetre and newton as with Quincaillerie's own converter. A cell with a defect
  in its colliders (a dent, a corroded terminal) behaves the same on both too: it does not seat,
  as it should not.

`tests/test_mjcf.py`, on a file of each generator and on the four composed in one stage: the model
loads and runs, the masses equal those of the file, a cable's springs rest at the straight cable,
sand is refused at real scale and loads in scaled units, a file with joints is not scaled. Outside
the tests, on 21 December, with MuJoCo 4.1.0:

- every preset of the four generators exports, loads and runs without a non-finite value: the 306
  files of Quincaillerie's catalogue (scenes included) for 1 s; two instances of each of
  Granulaire's 25, Maillage's 12 and Filaire's 30 presets for 0.1 s (a load and stability check,
  not a settling test);
- Granulaire: beach and dune sand and the two regoliths need `--scale` (50 was enough); volcanic
  sand and glass beads load at real scale;
- Filaire: in all 60 cables the springs rest at the straight cable, to 5e-6 degree;
- settling, run longer: after 3 s the fastest river pebble moves at 0.2 mm/s and the fastest beach
  sand grain (scale 50) at 9 mm/s, in real units; after 2 s the largest joint speed of three cables
  (Ethernet, USB-C, coiled handset) is 0.005 to 0.023 (m/s or rad/s).
