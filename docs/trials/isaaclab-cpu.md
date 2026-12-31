# Trial: Isaac Lab on CPU

PRV-89, 29 December 2026. [Isaac Lab](https://github.com/isaac-sim/IsaacLab)
3.1.0 (BSD-3-Clause) installs from PyPI without Isaac Sim, and simulates with
[Newton](https://github.com/newton-physics/newton) 1.9.0 (Apache-2.0), by
default through its MuJoCo Warp solver. It also runs on a CPU. So Primvaria's
assets were run in it, on two CPU cores and no GPU, from the Newton layer of each
file (`<file>_newton.usda`, [contract](../contract.md), section 9).

How to do the same: [Primvaria in Isaac Lab](../isaaclab.md).

## In Isaac Lab: a different asset in each environment

`examples/isaaclab/batch.py`, steps of 1/120 s, each asset dropped from 5 cm and
judged after 2 s: at rest, its centre of mass above the ground.

| Assets | Batches | At rest |
|---|---|---|
| Cables: each of the 30 presets, 40 cm, 20 segments | two different cables each; eight for USB-C, four for the coiled cord | 30 of 30; the four fibre cables with `--contacts newton` |
| Grains: each of the 25 presets | eight different grains each | 22 of 25. In dune sand, lunar and Martian regolith the grains rest, but up to 0.05 mm under the surface, more than their own size |
| Nuts M4 and M8, screws M5, bolts M8, cap screws M6, washers M8, pins, pegs and their blocks, AA cells, AA and CR2032 holders | eight different parts each | all |

A batch takes 9 to 40 seconds, start included, once Newton's kernels are
compiled (a minute or two, the first time).

## Again on 31 December, with the latest cables

Plugs and sockets got bevelled front edges on 30 December, and a coiled cable is
at rest in its coil since 31 December. So the cables were run again with that
code (Filaire after 0.12.0b4), the same script and the same settings.

| Checked | Result |
|---|---|
| Each of the 30 presets, straight, 40 cm, 20 segments: two different cables each, four for the coiled cord | 30 of 30 at rest |
| Each of the 27 presets that can be coiled, 1 m, 60 segments, `--layout coil` | 27 of 27 at rest, and still coiled: every segment within 4.5 mm of its place in the coil |
| 27 plugs pushed into their sockets on the solver directly, at 1/1000 s: the right way round, turned by 90 and by 180 degrees | 81 of 81 as their keying says: in to the end, or refused |

As before, the four fibre cables need `--contacts newton`.

## In the same solver: how exact

Isaac Lab hands the scene to Newton. The checks below ask more than a drop, so
they were run on Newton's MuJoCo Warp solver directly, with the settings of
`batch.py`.

| Checked | 1/120 s | 1/240 s | 1/1000 s |
|---|---|---|---|
| Parts at rest: how far they sink into the ground (31 parts, median) | 0.056 mm | 0.028 mm | |
| Grains of 1 mm and more at rest (2 of each of 20 presets) | 36 of 40 | 40 of 40 | |
| Cables at rest, full resolution (30 presets) | 30 | 30 | |
| NIST pegs into their holes, a turned one refused (9) | | 8 | 9 |
| Dowel pins into their blocks (4) | | 4 | 4 |
| Cells seated against the spring of their holder (8) | | 3 | 8 |
| Nuts turned on their screws, both ways: M3, M4, M5, M6, M8, M20 | | | all, one pitch per turn to 0.6 % |
| Plugs into their sockets, straight and turned (27) | | | 27 |

A cable bends as the statics of its joints say, to 0.01 mm.

## What was found

1. **Contacts were soft.** MuJoCo's contacts give way with a time constant of
   20 ms unless told otherwise, and Isaac Lab leaves it so: everything sank 0.1 to
   0.3 mm, at any time step. The Newton layers now give each collider 2 ms
   (`mjc:solref`, which the solver raises to two of its steps), as the generators'
   own MuJoCo checks do.
2. **One contact per pair.** By default the solver keeps a single contact between
   two convex pieces. A block then stands on one point and sinks 3 mm into a box.
   `enable_multiccd=True` finds several.
3. **Thin cables flew apart.** 11 of 30 rested at 1/120 s. The joints now carry an
   armature, `k (dt / 0.3)²` for dt = 1/120 s, and start from the angles their
   file has. All rest, and hang as before.
4. **Screws of one size could not share a batch.** Newton asks for as many
   colliders in every environment, and a thread's number of convex pieces changed
   with the drawn length and with a defect. Every instance of a size now has the
   same number.
5. **The latches of the fibre connectors exhaust MuJoCo's contact masks** when the
   cables of a batch differ. Newton's own contacts do not have that limit, but a
   grain can sink through a plane with them, so they are not the default of
   `batch.py`.
6. **The finest dust is out of reach.** MuJoCo refuses inertias under
   1e-15 kg m², those of grains smaller than about 0.2 mm; Isaac Lab leaves
   Newton's floor on, which raises them. Such grains need scaled units, as
   Granulaire's own MuJoCo check uses.
7. **Large angular grains can tremble at 1/120 s.** Of 112 lumps of coal and iron
   ore, 9 keep going at 1 to 4 cm/s without getting anywhere: 2 mm in a second at
   most. At 1/240 s those tried again moved by 0.04 mm at most. `batch.py` judges
   by how far an asset goes in the last half second, not by its speed at an
   instant.

## What was not run

- A GPU, and Isaac Lab's PhysX backend: see [PhysX on CPU](physx-sdk-cpu.md) for
  the engine.
- A policy, a robot, or a reward: these are drops and fits.
- Cloth: Isaac Lab's Newton backend has deformable objects, and Maillage's files
  were not tried in them.
- The latches, nuts and sleeves of RJ45, SATA, DisplayPort, LC, SC, FC, ST and
  BNC plugs. The plug checks above leave these eight out.

## Run it

The drops of the first two tables, as CI runs them before a new major version.
From a clone of the repository, with Python 3.12 and, in `.isaaclab`, an
environment with Isaac Lab ([how](../isaaclab.md)):

<!-- not run: the Isaac Lab job of CI runs these before a new major version -->
```bash
pip install -e contract -e .
python scripts/isaaclab_check.py generate packs/
.isaaclab/bin/python scripts/isaaclab_check.py run packs/   # writes packs/isaaclab.md
```
