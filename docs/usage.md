# Usage

What the `primvaria` command and Python package do, beyond the generators' own options. Each
generator's options are on its own Usage page: [Granulaire](https://github.com/drscaon/granulaire/blob/main/docs/usage.md),
[Maillage](https://github.com/drscaon/maillage/blob/main/docs/usage.md),
[Filaire](https://github.com/drscaon/filaire/blob/main/docs/usage.md),
[Quincaillerie](https://github.com/drscaon/quincaillerie/blob/main/docs/usage.md), and in
`primvaria <generator> generate --help`.

## Install

```bash
pip install primvaria             # the four generators
pip install "primvaria[all]"      # + renders, MuJoCo checks, MaterialX
pip install "primvaria[blender]"  # + Blender as a Python module (Python 3.13 only)
```

Python 3.11 to 3.14. Only one generator? Install it alone: `pip install granulaire`.

With uv, name Maillage too until 1.0.0: `uv pip install primvaria "maillage>=0b0"`. It is the
only one with a stable release, and uv, unlike pip, would keep to it and take an older primvaria.

| Extra | Adds |
|---|---|
| `render` | previews and renders (matplotlib, Pillow) |
| `sim` | the MuJoCo checks of all four generators, and the model check of `primvaria mjcf` |
| `materialx` | MaterialX materials of Quincaillerie |
| `all` | all of the above |
| `blender` | Blender as a Python module, for the Blender checks of all four (Python 3.13 only; not part of `all`) |

## Commands

| Command | What it does |
|---|---|
| `primvaria list` | the generators of the suite and their installed versions |
| `primvaria <generator> ...` | that generator's own command line: `primvaria granulaire generate --preset beach_sand` is `granulaire generate --preset beach_sand` |
| `primvaria compose OUT INPUT...` | one OpenUSD stage with the assets of generator outputs, on the shared ground (below); from 0.12 also `primvaria compose INPUT... --out OUT` |
| `primvaria split INPUT... --out DIR` | one small file per asset of generator outputs, for a batch of environments ([Isaac Lab](isaaclab.md)); from 0.12 |
| `primvaria mjcf INPUT...` | the MuJoCo model (MJCF) of generated files ([MuJoCo export](mjcf.md)) |

```bash
primvaria list
primvaria granulaire generate --preset river_pebbles
primvaria maillage generate --preset tea_towel
primvaria filaire generate --preset usb_c --length 2
primvaria quincaillerie generate screw M10 --with nut,washer --count 10
primvaria compose scene.usda output/             # everything under output/, in one scene
primvaria split output/usb_c/filaire_usb_c.usdc --out assets  # from 0.12
primvaria mjcf scene.usda --out scene.xml
```

Pebbles, not sand: MuJoCo refuses a grain of sand at real scale
([MuJoCo export](mjcf.md#scaled-units-for-fine-grains)).

## Compose a scene

`primvaria compose OUT INPUT...` builds one scene from what the generators wrote: each input is
an asset file or a folder searched for them. Every asset is referenced from its own file (paths
relative to the scene, so the scene moves with the outputs), set on its own spot of the shared
ground (in rows, in the order of the inputs, only shifted along x and y), under one physics
scene, in a scope per generator (`/World/Grains`, `Cloths`, `Cables`, `Parts`). Assets named
alike take their preset's name, and their instance label follows.

The scene itself is plain UsdPhysics. Beside it, compose writes one engine layer per engine the
assets have layers for (`scene_newton.usda`, `scene_physx.usda`, `scene_omniphysics.usda`), which
brings each asset's own engine settings to its place in the scene: open the one of your engine
instead of the scene.

| Option | Default | Effect |
|---|---|---|
| `--out OUT` | the first path given | from 0.12: the scene to write, named as in the other commands. The order `OUT INPUT...` keeps working |
| `--limit N` | every asset | at most N assets from each file |
| `--gap M` | 0.05 | space between assets, m |
| `--width M` | 2 | width of a row of assets, m |
| `--engines LIST` | `physx,omniphysics,newton` | the engine layers written beside the stage, from the assets' own, comma-separated, or `none` |
| `--no-check` | | skip the check against the contract; by default a stage that does not conform exits with 1 |

## One file per asset

`primvaria split INPUT... --out DIR` does the opposite: for each asset it writes a small file,
`DIR/<asset>.usda`, that references the asset in its pack and puts it at the origin, with the
asset's engine layers beside it (`<asset>_newton.usda`, `<asset>_physx.usda`). It copies no
geometry, so keep the packs. It also says which assets have as many bodies, joints and
colliders: those can share a batch of environments in [Isaac Lab](isaaclab.md).

| Option | Default | Effect |
|---|---|---|
| `--out DIR` | needed | the folder to write the files in |
| `--limit N` | every asset | at most N assets from each file |
| `--engines LIST` | `physx,omniphysics,newton` | the engine layers written beside each file, from the asset's own, comma-separated, or `none` |

## From Python

`primvaria.generate` reaches the four generators with one signature and returns what they
wrote, read back from the pack:

```python
import primvaria

result = primvaria.generate("filaire", "usb_c", seed=3, count=2, engines="newton")
result.files  # the OpenUSD files written, in out/usb_c/
result.instances  # one row per asset: what was drawn and what was measured

primvaria.generate("quincaillerie", "ISO4762_M8x30", count=10, usdz=True)
primvaria.generate("filaire", "ethernet", count=2, length=0.5, no_vary="color")
primvaria.generate("granulaire", "rice", count=5, simready=True, author="Me", license="CC-BY-4.0")
primvaria.options("granulaire")  # the options a generator takes
primvaria.describe("quincaillerie")  # presets by family, count, aspects, options with their choices
```

`preset` is the generator's preset (`rice`, `napkin`, `usb_c`), or for Quincaillerie the asset's
name as its catalogue gives it (`ISO4762_M8x30`, `ISO4032_M8`, `Cell_AA`). `count` is the number
of distinct assets drawn (Granulaire's grain shapes). The other options are the generator's own,
by their command-line name (`engines="newton"`, `usdz=True`, `simready=True`,
`no_physics=True`, `no_vary="color,ends"`; `with_="nut,washer"` for `--with`, a word Python keeps
for itself); one it does not take is refused with the ones it does. The function calls
the generator's own command line, so it behaves exactly as the command does. Each generator can
also be imported directly (`from granulaire import generate_scene, write_outputs`).

The MuJoCo export from Python: `primvaria.mjcf.to_mjcf(stage)` returns the MJCF text,
`primvaria.mjcf.export(path)` writes it ([MuJoCo export](mjcf.md)).

## Try without installing

The [Colab notebook](https://colab.research.google.com/github/drscaon/primvaria/blob/main/notebooks/try_primvaria.ipynb)
opens a panel on a free machine: choose a group, a family and an asset, and it generates the
variations, shows them in 3D with their values, and gives the pack to download, MuJoCo model included.
The same panel in your own Jupyter, with `pip install "primvaria[notebook]"`:

```python
from primvaria.notebook import panel

app = panel()  # or panel("granulaire"); app.result is the last pack
```
