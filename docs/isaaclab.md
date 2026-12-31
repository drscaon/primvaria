# Primvaria in Isaac Lab

Isaac Lab trains a policy in many environments at once. Primvaria fills them:
a different cable, nut, cell or grain in each, with the values it was drawn with
written on it.

Everything on this page runs on a CPU, without Isaac Sim: Isaac Lab 3.1 installs
from PyPI and simulates with [Newton](https://github.com/newton-physics/newton).

## Eight different nuts

Two environments, because Isaac Lab pins its own versions (Python 3.12):

```bash
pip install primvaria              # in the first: generates the assets
pip install isaaclab==3.1.0        # in the second: simulates them
```

On Linux the second brings PyTorch with NVIDIA's CUDA libraries, 6.5 GB in all.
Without a GPU they are of no use: install PyTorch's CPU build first, as
Primvaria's CI does.

```bash
pip install torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cpu
```

`primvaria split` is not in the releases on PyPI yet (30 December 2026). Until the
next one, take primvaria from GitHub; the generators it needs come from PyPI:

```bash
pip install "primvaria @ git+https://github.com/drscaon/primvaria"
```

```bash
# in the first
primvaria quincaillerie generate nut M8 --count 8 --detail low --out output
primvaria split output/ISO4032_M8 --out assets/m8 --engines newton

# in the second
curl -O https://raw.githubusercontent.com/drscaon/primvaria/main/examples/isaaclab/batch.py
python batch.py assets/m8/*_newton.usda
```

```
env     mass g  lowest centre mm  fastest m/s  asset
  0      5.219              3.26       0.0000  ISO4032_M8_000_newton
  1      5.113              3.24       0.0000  ISO4032_M8_001_newton
  2      5.165              3.33       0.0000  ISO4032_M8_002_newton
  ...
```

Eight nuts, eight masses, eight heights, all at rest, in about 20 seconds. The
first run also compiles Newton's kernels, for a minute or two.

And eight USB-C cables, each with its own stiffness, mass and colour:

```bash
primvaria filaire generate --preset usb_c --count 8 --length 0.5 --layout straight \
    --max-segments 20 --no-vary ends --out output
primvaria split output/usb_c/filaire_usb_c.usdc --out assets/usb_c --engines newton
python batch.py assets/usb_c/*_newton.usda
```

[`batch.py`](https://github.com/drscaon/primvaria/blob/main/examples/isaaclab/batch.py)
is a script to start from, in one file: a scene, one asset per environment, a drop.

## One file per asset: `primvaria split`

A pack holds its assets side by side in one file. Isaac Lab wants one file per
asset (`MultiUsdFileCfg`). `primvaria split INPUT... --out DIR` writes them: small files
that reference the asset in its pack, at the origin, each with its engine layers
beside it. Spawn the `*_newton.usda` ones: they hold what Newton cannot guess.

```python
from glob import glob

import isaaclab.sim as sim_utils

files = sorted(glob("assets/m8/*_newton.usda"))
spawn = sim_utils.MultiUsdFileCfg(usd_path=files, random_choice=False)
```

Isaac Lab takes different assets in one batch only if they have as many bodies,
joints and colliders. `split` says which can go together. To keep them alike:

| Assets | Generate them with |
|---|---|
| nuts, screws, bolts, washers of one size | nothing special: every instance has as many colliders |
| cables of one preset | `--no-vary ends`, one `--length` and one `--max-segments`; a coiled cord also `--no-vary length`, which draws how much of it is coiled. Give `split` the cables' file (`usb_c/filaire_usb_c.usdc`): the pack's folder also holds their sockets |
| cells | `--no-vary defect`: a dented can has more colliders than a sound one |
| grains | nothing special: one hull each, and presets mix |

## Settings that matter

These parts are small and light, and Isaac Lab's defaults are made for robots.
`batch.py` sets all of these.

| Setting | Why |
|---|---|
| `NewtonCfg(MJWarpSolverCfg(solver="cg", cone="elliptic", impratio=10))` | holds light parts with many contacts, in single precision |
| `enable_multiccd=True` | several contacts per pair of colliders. Without it a part made of convex pieces stands on one point and sinks |
| `nconmax`, `njmax` | room for contacts: eight per collider. Where it lacks, contacts are dropped and parts fall through the ground |
| `SimulationCfg(dt=1/120)` | enough for scenes, though a lump of coal or ore can tremble in place, by a millimetre or two; at 1/240 s it is still. Threads and battery springs need steps of 1/1000 s: raise `num_substeps` |
| `actuators={}` on a cable | its joints are springs, written in the file, and no motor drives them |
| `--layout straight` for cables | Isaac Lab starts an articulation from its joint positions, zero by default: a slack cable would start straight. After Filaire 0.12.0b4, `coil` works too: a coiled cable's joints are at zero in its coil |
| a plane in a file of its own | `GroundPlaneCfg` downloads one from NVIDIA's servers |

If Isaac Lab says that *the heterogeneous geom collision graph exceeds the MuJoCo
mask compiler's capacity* (the fibre cables), let Newton find the contacts:
`use_mujoco_contacts=False`, or `batch.py --contacts newton`.

Grains finer than about 0.3 mm rest under the surface: contacts give way by up to
0.05 mm. Simulate those in scaled units.

## With a GPU, with Isaac Sim

Nothing here was run on a GPU. `batch.py --device cuda:0` is the same code.

Isaac Lab's other backend is PhysX, which comes with Isaac Sim. For it, spawn the
`*_physx.usda` files of `split`, or a [SimReady](simready.md) asset with its PhysX
settings switched on:

<!-- not run: needs the PhysX backend, so Isaac Sim -->
```python
import isaaclab.sim as sim_utils

file = "output/usb_c/simready/usb_c_000/usb_c_000.usda"  # from generate --simready
spawn = sim_utils.UsdFileCfg(usd_path=file, variants={"PhysX": "Enabled"})
```

That was not run in Isaac Lab either. The files were run in the same engine,
built from its open source, on a CPU: see [PhysX on CPU](trials/physx-sdk-cpu.md).

## What was checked

Every cable preset and every grain preset in a batch, nuts, screws and cells,
and how exact the contacts are: [Isaac Lab on CPU](trials/isaaclab-cpu.md). CI
runs the two examples above on each commit, and all these batches before a new
major version.
