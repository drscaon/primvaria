# Trial: PhysX on CPU, from its open source

PRV-90, 29 December 2026. PhysX is the physics engine of Isaac Sim, and of one
of Isaac Lab's two backends. Isaac Sim needs an NVIDIA RTX GPU. The PhysX SDK
does not: its [source](https://github.com/NVIDIA-Omniverse/PhysX) is open
(Apache-2.0), builds on Linux with a C++ compiler, and runs rigid bodies,
joints and articulations on a CPU. So every preset of the suite was run in
PhysX 5.13.0, built from that source, from its PhysX layer
(`<file>_physx.usda`, [contract](../contract.md), section 9).

PhysX itself reads no OpenUSD. `scripts/physx_sdk/scene.py` reads each file and
hands it to the SDK by the rules of NVIDIA's own OpenUSD importer, whose source
is in the same repository.

**What this is not.** Isaac Sim was not run: not its importer, not its GPU
solver, not its rendering. Cloth and soft grains, which PhysX runs on a GPU
only, were left out.

## Answers

| Question | Answer |
|---|---|
| Did the files of 28 December work in PhysX? | The simple ones did. But 23 of 30 cables flew apart at 1/120 s, no dowel pin entered its hole, 5 of 27 plugs entered their sockets, nuts caught on their screws, and the finest sand became cubes of 1 mm. |
| Do they now? | Yes, at the steps of the next table. |
| What was wrong? | PhysX was not told what it needs. That is now in the PhysX layers. Three things were better changed in the files, for every engine: the ends of the thread pieces, the round pieces of a screw, and the thickness of the ground. |

## Which step each thing needs

| Checked | 1/60 s | 1/120 s | 1/240 s | 1/1000 s |
|---|---|---|---|---|
| Every preset at rest on the ground (157 files, a scene of the four generators among them) | 148 | 157 | 157 | |
| Fasteners, pins, pegs, cells and holders, dropped or in place (306 scenes) | 297 | 306 | 306 | 303 |
| A nut turned on its screw, both ways: one pitch per turn, to 5 % (8 sizes) | | 0: they turn, 5 to 11 % too far | 8 | 8 |
| A plug pushed into its socket, straight and turned (27 connectors) | 27 | 27 | 27 | 27 |
| A latched plug pushed in, then pulled: RJ45 with 89 N, SATA 20 N, DisplayPort 49 N, LC 20 N | 3 | 4 | 4 | 4 |
| All of these held up to 0.2 mm and 1 degree off their line, six pushes each (186) | 185 | 186 | 186 | 185 |

So: 1/120 s for scenes, for parts that stay put, for pegs and pins and for plugs,
1/240 s to turn a nut. Isaac Sim starts at 1/60 s, which is not enough for the
thinnest cables: four of 30 fly apart.

A plug is pushed by a hand of 0.5 kg on springs (2 N/mm, 10 N m/rad), as a robot
arm under impedance control holds it: at 2 cm/s, with at most 5 N, 15 N for a
plug with a latch. Each push is made three times, a micrometre apart, and the
middle one counts: a push held exactly in line can hang on the last bit of a
coordinate.

*Corrected on the evening of 29 December.* The first version of this page said
that plugs need steps of 1/1000 s and that the LC latch does not catch. Both came
from the test: it imposed a speed on a plug of 1 g, which PhysX pushed with a few
tenths of a newton, and put to sleep half way (point 8).

Cables also bend as they should. A USB-C sample of 13.8 cm, held flat at one
end, drops by 13.92, 13.95 and 13.95 mm at 1/60, 1/120 and 1/240 s; the statics
of its own joints say 13.94 mm. Eight cables compared this way, from a jumper
wire to a power cord, agree to 0.6 %.

One CPU core runs a cable of 167 segments at 7 times real time at 1/120 s, one
of 60 segments at 17 times, one of 20 (`--max-segments 20`) at 92 times.

## What PhysX does to small parts

### 1. It deforms a hull given in metres

PhysX computes a convex hull from a mesh's own points and applies the mesh's
scale afterwards. It drops the points that stand out of the hull by less than
0.0007 of their unit, 0.7 mm in metres: more than an M8 thread is deep. NVIDIA's
importer also replaces a hull whose three extents are at most half a millimetre
by a cube of 1 mm. That caught 24 shapes of dune sand in 24, 20 of lunar
regolith, 16 of Martian regolith, 12 of beach sand and 2 of volcanic sand.

The PhysX layers now give every hull its points in millimetres, under a scale of
0.001: the same shape in the world. A hull is then right to 0.03 mm, and exact
when it has 64 vertices or fewer.

### 2. It keeps 64 vertices

A hull of more gets a shape around it, larger than the part: a round peg no
longer enters its hole. The layers keep 64 of the part's own vertices, so a peg
is a little smaller between two of them, never larger. On a GPU PhysX also
allows 64 faces and 32 vertices in a face; a round 8 mm peg then loses up to
0.3 mm.

### 3. It knows a cylinder to 1 % of its length

The contacts of a `UsdGeom.Cylinder` with a hull come from a search that stops
at 1 % of the largest extent (`GuRefGjkEpa.h`): 0.16 mm on the core of an
M4 × 16 screw. Nuts of M4 to M6 caught on it, 1 pair of 12 turned. The round
pieces of a screw are now hulls of 32 sides, in the file itself. A battery cell
stays a cylinder, since it has to roll.

### 4. It starts an articulation from its joint angles

A cable is an articulation, which PhysX places by the angles of its joints, not
by the poses of its links. Without them a coiled USB-C cable started straight,
0.54 m from where its file puts it. The layer gives each joint its starting
angles (`PhysicsJointStateAPI`): every link now starts within 0.004 mm.

It then opened, since its joints were at rest with the cable straight: 1 m cables
of six kinds by 21 to 60 cm. Since 31 December (Filaire after 0.12.0b4) a coiled
cable is at rest in its coil. Of 78 coils, of 27 presets and 0.4 to 10 m long, 77
move by 5 mm at most, and a 10 m microphone cable by 7 cm.

### 5. A light link on a stiff spring needs an armature

A cable's segment weighs a tenth of a gram and its joints are stiff. At robot
time steps the spring's frequency is out of reach, and the cable flies apart.
An armature on each joint, `k (dt / 0.3)²` for dt = 1/120 s, brings it back
within reach. It slows the fastest vibrations and leaves the shape at rest
unchanged, as the drops above show. The same goes for the latch of an RJ45 plug
and the spring of a battery holder, whose moving part weighs a gram.

### 6. It looks for contacts ahead

Two parts closer than their contact offset already have contacts. The pieces of
a thread each ended in a small wall across the path of the nut, and a turning
nut stopped there. Each piece now runs on into the next one, just under its
surface. A smaller offset is not the answer: at 0.01 mm nuts turned but slipped
off when dropped, and at 0.02 mm plugs left their sockets sideways.

### 7. A body can pass a thin ground between two steps

PhysX, like most engines, moves a body by its speed times the step. A lump of
coal that fell 0.8 m moves 33 mm in 1/120 s, and the shared ground was a box
2 cm thick. It is now 25 cm thick, its top still at z = 0.

### 8. It puts what moves slowly to sleep

A body whose energy is low for 0.4 s stops being simulated, and 2 cm/s is low
enough. A plug pushed at that speed on its own stopped 6 mm in, with nothing in
its way. In the hand of a robot, which is awake, it goes on. To push a free part
with a force or a speed, set its `physxRigidBody:sleepThreshold` to 0 (or its
`physxArticulation:sleepThreshold`).

### 9. A hard contact shows a latch without room

Pressed down, a latch's lug reaches further back than at rest: the plug must go a
little past its latched place before the latch can spring up. The SATA plug had
0.01 mm for that before it was stopped, and an LC plug with the strongest spring
of its range as little. MuJoCo's contacts give enough to hide it. In PhysX the
SATA latch caught in some runs and not in others. Both plugs now have 0.2 mm and
more, and a test in Filaire asks it of every latch.

### 10. It keeps a contact after the parts have moved on

Plugs and sockets had square edges, so a plug 0.05 mm off its line stopped on the
socket's face: 20 pushes of 186 went in at 0.2 mm and 1 degree. Their front edges
are now bevelled, as on real connectors. At 45 degrees the 3.5 mm plug still
stopped, where the bevel ends. PhysX's usual contact generation (PCM, Isaac Sim's
too) keeps a contact, its place and its direction, until the parts have moved by a
share of the smaller one's size, here a tenth of a millimetre, and that contact
held the plug from both sides. A bevel twice as deep as it is wide has no such stop.

## What remains

- A flat stone can stay on two contact points of a box and tremble in place:
  one grain of 24 in iron ore at 1/120 s. On a plane, the usual ground of
  Isaac Sim and Isaac Lab, all rest.
- At 1/1000 s two of the 8 mm square pegs, dropped straight with 75 µm of play,
  hang on the rim of their hole, and a coin is still spinning down. At 1/120 and
  1/240 s the pegs go in.
- The parts that turn or slide on the FC, ST, SC and BNC plugs were not run.
- Held up to 0.3 mm and 2 degrees off its line, one plug in four stops on the way,
  wedged by its tilt. A hand that gives more in its wrist, or a wiggle, helps.
- The dust of the two regoliths (0.02 to 0.25 mm) lies among grains of up to
  3 mm, a million times heavier: at 1/120 s one speck in 30 ends under the
  surface, by 0.6 mm at most in 1,900.
- A crushed thread that jams its nut was checked in MuJoCo only.
- The limits of the GPU (point 2) were read and measured, not run.

## Run it

On Linux (x86_64), with git, CMake, Ninja and a C++17 compiler, from a clone of
the repository:

<!-- not run: the PhysX job of CI runs these -->
```bash
git clone https://github.com/drscaon/primvaria && cd primvaria
pip install -e contract -e .
python scripts/newton_check.py generate packs/      # a pack of each preset of a sample
python scripts/physx_check.py generate packs/       # parts that fit each other
scripts/physx_sdk/build.sh physx/                   # PhysX, once: about 5 minutes on two cores
python scripts/physx_check.py run packs/ physx/runner
```

With `FULL=true` the two `generate` steps write every preset and the whole
catalogue; without it, a sample. CI runs the sample on each commit and
everything before a release (job *PhysX SDK on CPU*).
