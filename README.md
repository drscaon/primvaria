<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/drscaon/primvaria/main/docs/images/logo-3d-dark.png">
    <img alt="Primvaria" src="https://raw.githubusercontent.com/drscaon/primvaria/main/docs/images/logo-3d.png" width="542">
  </picture>
</h1>

<p align="center"><strong>Physics-ready variability for Physical AI, in OpenUSD.</strong></p>

<p align="center">
  <a href="https://primvaria.com/#filaire"><img alt="Eight cable connectors latched in their receptacles in MuJoCo, with the pull each holds: RJ45 89 N, DisplayPort 49 N, SATA, LC, SC, ST and BNC 20 N, FC seated" src="https://raw.githubusercontent.com/drscaon/primvaria/main/site/filaire_articulated.jpg" width="640"></a><br>
  <sub>Connectors that latch, turn and let go as the real ones do, and no two cables alike. <a href="https://primvaria.com/#demo">Watch the one-minute video</a>: one robot, one walking policy, different grains.</sub>
</p>

<p align="center">
  <a href="https://github.com/drscaon/primvaria/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/drscaon/primvaria/actions/workflows/ci.yml/badge.svg"></a>
  <a href="https://pypi.org/project/primvaria/"><img alt="PyPI" src="https://img.shields.io/pypi/v/primvaria"></a>
  <img alt="Python 3.11 to 3.14" src="https://img.shields.io/badge/python-3.11%20to%203.14-3776AB">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green">
  <a href="https://colab.research.google.com/github/drscaon/primvaria/blob/main/notebooks/try_primvaria.ipynb"><img alt="Open in Colab" src="https://colab.research.google.com/assets/colab-badge.svg"></a>
  <a href="https://pysimhub.io/projects/primvaria"><img alt="PySimHub" src="https://pysimhub.io/badge.svg"></a>
  <a href="https://primvaria.com"><img alt="Website" src="https://img.shields.io/badge/web-primvaria.com-0f6e74"></a>
</p>

Primvaria is a suite of procedural asset generators for the objects robots
struggle with most: cables, small mechanical parts, grains and cloth. Every
generator follows the same approach: **distributions instead of one shape**
(no two generated instances are the same, and what was drawn is written down
as ground truth), **measured outputs** (mass, shape, stiffness are measured on
what was generated, not trusted from the inputs) and **honest limits** (each
asset is checked in real engines, and what was not tested is said).

Every output is **OpenUSD** with standard `UsdPhysics` schemas and nothing
specific to an engine; what only **NVIDIA Omniverse and Isaac Sim** read
(PhysX settings, OmniPhysics deformables) is a layer over each file: one file format for
Blender, usdview, Omniverse and the other OpenUSD-aware tools, read back into
MuJoCo, Isaac Lab, PhysX and Blender for the checks. Each generator's README
says in which engines its assets have been tested so far. Everything can run on
CPU.

For Isaac Lab, `primvaria split` writes one file per asset: a different cable,
nut or grain in each environment, on a CPU and without Isaac Sim
([Isaac Lab](https://github.com/drscaon/primvaria/blob/main/docs/isaaclab.md)).

For MuJoCo users, `primvaria mjcf` writes the MJCF of any generated file or
composed stage, read from the file only: bodies, joints and their springs,
cloth, colours ([MuJoCo export](https://github.com/drscaon/primvaria/blob/main/docs/mjcf.md)).

The name comes from *primvar*, OpenUSD's primitive variable, and *varia*,
Latin for "diverse things".

> [!TIP]
> If Primvaria is useful to you, please ⭐ star this repository and the
> generators you use. Stars show me what people actually need, so I can
> decide which features to develop next.

## The generators

| | Generator | Assets | Physics |
|---|---|---|---|
| ![Filaire](https://raw.githubusercontent.com/drscaon/filaire/main/docs/images/hero.jpg) | [**Filaire**](https://github.com/drscaon/filaire) | standard cables, BNC coaxial leads, robot and drone leads (servo, battery, balance, jumper) with male and female connectors and the receptacles they plug into | rigid-segment chains with joints; connectors with latches, nuts and sleeves on their own joints; drop, sag, insertion, bayonet-lock, latching, screwing and coupling tests in MuJoCo; drop, sag, insertion and latching in PhysX; drops in Isaac Lab and Blender |
| ![Quincaillerie](https://raw.githubusercontent.com/drscaon/quincaillerie/main/docs/images/fasteners.jpg) | [**Quincaillerie**](https://github.com/drscaon/quincaillerie) | metric screws, nuts and washers with modelled threads; dowel pins and their blocks; battery cells and their holders | rigid bodies, springs and clips; drop, screwing and insertion tests in MuJoCo and PhysX, drops in Isaac Lab, drops and assemblies in Blender |
| ![Granulaire](https://raw.githubusercontent.com/drscaon/granulaire/main/docs/images/moisture_gallery.png) | [**Granulaire**](https://github.com/drscaon/granulaire) | sand, gravel, pebbles, seeds, fruit, pellets, packing peanuts; measured shapes, masses and moisture | rigid bodies; pile test in MuJoCo and Blender, settling in Isaac Lab and PhysX; deformables for OmniPhysics |
| ![Maillage](https://raw.githubusercontent.com/drscaon/maillage/main/docs/images/blender_drape.jpg) | [**Maillage**](https://github.com/drscaon/maillage) | towels, napkins, tablecloths, sheets, scarves, flags; real sizes, fabrics and masses | cloth meshes with engine-neutral stiffness; drape test in Blender and MuJoCo; OmniPhysics surface deformables |

Each generator is its own package, released on its own schedule. Primvaria
installs them together and gives them one command line.

## Engine matrix

Where each generator stands in each engine (also on
[primvaria.com](https://primvaria.com/#engines)). Tests run in each project's
CI on every preset before each release (on a sample of them on each commit), from the
OpenUSD file alone.

<!-- engines:start -->
| | OpenUSD validators | MuJoCo | Isaac Lab · Newton, CPU | PhysX SDK · CPU | Newton XPBD · CPU | Blender | OmniPhysics deformables | SimReady · Robotics-Prop |
|---|---|---|---|---|---|---|---|---|
| Granulaire | tested | tested: pile, scaled units | tested: a different grain in each environment | tested: settling | tested: mass, settling | tested: pile, scaled units | exported, not run | tested: --simready |
| Maillage | tested | tested: flex drape | not run yet | n/a (cloth) | read, mass, drop; drape not converged in Newton | tested: drape | exported, structure checked, not run | n/a (cloth) |
| Filaire | tested | tested: drop, sag, coil, insertion, bayonet lock, latching, screwing and coupling of the articulated connectors | tested: a different cable in each environment | tested: drop, sag, plugging, latches | read, mass; bend set by XPBD's iteration count | tested: drop (add-on) | n/a | tested: --simready |
| Quincaillerie | tested | tested: drop, screwing, jam, insertion | tested: a different part in each environment | tested: drop, nuts turned on screws, pins and pegs in their holes, seated cells | tested: mass, drop | tested: drop, assemblies (add-on) | n/a | tested: --simready |
<!-- engines:end -->

PhysX and Newton run in this repository's CI the same way. Isaac Lab runs there
on the two examples of its page, and on every cable and grain before a new major
version. All on CPU, from the layer each file has for its engine (`<file>_newton.usda`,
`<file>_physx.usda`): what that engine cannot guess from standard `UsdPhysics`.
What was run and what was found:
[Isaac Lab](https://github.com/drscaon/primvaria/blob/main/docs/trials/isaaclab-cpu.md),
[PhysX](https://github.com/drscaon/primvaria/blob/main/docs/trials/physx-sdk-cpu.md),
[Newton](https://github.com/drscaon/primvaria/blob/main/docs/trials/newton-cpu.md).

**Isaac Sim itself has not been run**: it needs an NVIDIA RTX GPU. PhysX is its
physics engine, built here from its open source.

All four write the same ground and physics scene, so their assets share one
scene: `/World/PhysicsScene` with gravity 9.81 m/s² along −Z, and
`/World/Ground`, a box whose top face is z = 0, with the physics material
`/World/GroundMaterial` (static friction 0.6, dynamic 0.5, restitution 0.1).
Each generator checks every file it writes against this convention.

## Installation

```bash
pip install primvaria             # the four generators
pip install "primvaria[all]"      # + renders, MuJoCo checks, MaterialX
pip install "primvaria[blender]"  # + Blender as a Python module (Python 3.13 only)
```

Requires Python 3.11 to 3.14 (3.15 waits for `usd-core` wheels).

| Extra | Adds |
|---|---|
| `render` | previews and renders (matplotlib, Pillow) |
| `sim` | the MuJoCo checks of all four generators, and the model check of `primvaria mjcf` |
| `materialx` | MaterialX materials of Quincaillerie |
| `all` | all of the above |
| `blender` | Blender as a Python module, for the Blender checks of all four (Python 3.13 only, as the `bpy` wheels exist for one Python version; not part of `all`) |

The OpenUSD validators need `usd-core` 26.5 or later, which the generators
require. Only one generator? Install it alone: `pip install granulaire`.

## Versions

From 1.0 on, the same version, preset, seed and options give the same drawn and measured
values on Linux, macOS and Windows and on every supported Python. A release that changes
them for an existing preset and seed raises the major version, and primvaria 1.x requires
the generators below 2, so `pip install "primvaria>=1,<2"` keeps an evaluation comparable.
What is promised and what is not: [Stability](https://github.com/drscaon/primvaria/blob/main/docs/stability.md).

## Usage

```bash
primvaria list                                   # generators and installed versions
primvaria granulaire generate --preset river_pebbles
primvaria maillage generate --preset tea_towel
primvaria filaire generate --preset usb_c --length 2
primvaria quincaillerie generate screw M10 --with nut,washer --count 10
primvaria compose output/ --out scene.usda       # one scene from their outputs
primvaria split output/usb_c/filaire_usb_c.usdc --out assets  # a file per cable, for Isaac Lab
```

[![Pebbles, screws, cells, cables, sockets and cloth from the four generators on one workbench](https://raw.githubusercontent.com/drscaon/primvaria/main/docs/images/bench.jpg)](https://primvaria.com/#bench)
<sub>Assets of the four generators, laid out on a bench by external Blender scripts made for this video, not part of Primvaria: `compose` only sets them side by side. [Watch the video](https://primvaria.com/#bench).</sub>

`primvaria compose` sets the assets of several outputs side by side on one
ground, `primvaria split` gives each a file of its own, `primvaria mjcf` writes
their MuJoCo model, and `primvaria.generate`
reaches the four generators from Python with one signature. Every command and
option, with examples: [Usage](https://github.com/drscaon/primvaria/blob/main/docs/usage.md). Each generator's own options:
`primvaria <generator> generate --help` and its Usage page.

## Logo

`docs/images/`: the logo in 3D, for the README (`logo-3d.png`, `logo-3d-dark.png`),
the flat logo, for small sizes and a single colour (`logo.svg`, `logo-dark.svg`),
its sign alone (`mark.svg`, `mark-dark.svg`, `mark.png`) and the social preview
(`social_preview.png`, 1280 × 640, to upload in Settings > General > Social
preview, also the website's link preview; `social_preview@2x.png`).
Each project's sign is what it makes, cut to one diameter and held in a graduated
ring: grains, a weave, a cable, a nut on its washer. Primvaria's holds one of each.
The wordmark is Archivo (SIL Open Font License), drawn as outlines.

## Website

[primvaria.com](https://primvaria.com) has one page per subject, built from
`site/` by the `pages.yml` workflow (GitHub Pages):

| Page | Source |
|---|---|
| home, engine matrix | written by hand: `site/pages/` |
| `/contract/`, `/mission/`, `/standards/` | `docs/contract.md`, `MISSION.md`, `docs/standards.md` |
| `/<generator>/` | the generator's `README.md` |
| `/<generator>/<page>/` | each page of the generator's `docs/` that its README links to |

The site is rebuilt on every change to those files here, and weekly to pick up
what changed in the four generators. The build fails if a link inside the
site leads nowhere. Preview it locally with sibling clones of the four
repositories:

<!-- not run: the Pages workflow builds the site, and a server does not end -->
```bash
pip install -e ".[dev]"
python site/build.py --local ..
python -m http.server -d _site
```

## Mission and contract

[MISSION.md](https://github.com/drscaon/primvaria/blob/main/MISSION.md) states
what the suite is for, the three verbs every change is checked against (vary,
measure, prove) and what it does not do.
[docs/standards.md](https://github.com/drscaon/primvaria/blob/main/docs/standards.md)
says how the generators use published standards (ISO, IEC, EN, JIS): numbers
with a public source, never a standard's text, printed tables or figures.
[docs/contract.md](https://github.com/drscaon/primvaria/blob/main/docs/contract.md)
is the OpenUSD contract the four generators share: stage conventions, the
ground and physics scene, asset identity, semantic labels (the classes
renderers turn into segmentation masks), variant sets, MateFrames, the engine
layers that keep PhysX and OmniPhysics data out of the files, and the pack
files. Its code is written once, in the package
[primvaria-contract](https://github.com/drscaon/primvaria/tree/main/contract)
(folder `contract/`), on which the four generators depend.

## Development

The project follows **GitHub Flow**, like the four generators: `main` is
protected, every change goes through a pull request from a short-lived branch
(`feat/<name>`, `fix/<name>`, …), and CI must be green before merging.
Enable the pre-push hook once per clone with
`git config core.hooksPath .githooks`.

The engine matrix is written once, in `docs/engines.json`. After changing it,
or after a generator gains a preset, run `python scripts/sync_engines.py`: it
rewrites the table above and the website's matrix and counts. A test fails
when they are out of date.

Releasing is done by the nightly release train, for primvaria and the four
generators alike: each pull request adds its line under *Unreleased* in
`CHANGELOG.md`, and every night after a working day a release, a development build or
nothing follows
from those lines and from the time since the last release (a new minor at most every
7 days, a fix at most every day, a beta stable after 7 quiet days; a new major version is
always made by hand). Stable, beta and
nightly channels, the rules and the setup: [docs/releases.md](https://github.com/drscaon/primvaria/blob/main/docs/releases.md).

primvaria-contract (`contract/`) is still released by hand, on its own, before the generators
that need its new version: bump `version` in `contract/pyproject.toml`, move
the `Unreleased` entries of `contract/CHANGELOG.md`, merge, bring the commit onto the branch
`contract`, then tag `contract-vX.Y.Z` there (workflow `release-contract.yml`).

## License

[MIT](https://github.com/drscaon/primvaria/blob/main/LICENSE) © 2026 Daniel Régis Sarmento Caon

The licence covers the code. What you generate with it is yours, for any use.
