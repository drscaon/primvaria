# Changelog

All notable changes to this project are documented in this file. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
project uses [Semantic Versioning](https://semver.org/) with PEP 440
pre-release versions.

## [Unreleased]

## [1.0.0] - 2027-01-08

First stable version of the suite. The same version, preset, seed and options give the same drawn and measured values on every platform, and primvaria 1.x keeps them: it requires the four generators from 1.0.0 on and below 2 ([what 1.0 promises](https://github.com/drscaon/primvaria/blob/main/docs/stability.md)).

### Highlights of the betas

- Isaac Lab on a CPU: a different cable, nut or grain in each environment.
- PhysX joins MuJoCo, Newton and Blender in the engine matrix.
- `primvaria mjcf`: the MuJoCo model of generated files and scenes.
- Connectors that latch, turn and let go, and accept a plug a little off its line.
- The same seed gives the same grain on every processor.

### Changed

- Files follow version 1 of the OpenUSD contract, no longer a candidate, and state it (`primvaria:contract = "1"`); its rules are the same. `primvaria compose` reports an asset written by a beta and says to generate it again.
- Requires primvaria-contract and the four generators at 1.0.0 or later, below 2.
- The ground of a composed scene is 25 cm thick instead of 2 cm, its top still at z = 0 (primvaria-contract 1.0.0): a falling part no longer passes through it in engines without continuous collision.
- The notebook panel no longer fills in the licence of a SimReady export: it asks for one, as for the author.
- The Colab notebooks install the last stable release from PyPI, as `pip install primvaria` does, and their menus list what it holds.

### Documentation

- README and primvaria.com: the licence covers the code, and what you generate is yours, for any use.
- docs/stability.md says what 1.0 promises, what it does not (the same bytes everywhere, the same result in an engine) and what had to be true first. docs/releases.md gives the channels from 1.0 on and how a new major version is made: the nightly train never releases changed values or removals.
- README: its links and pictures also open from PyPI.

## [0.12.0b1] - 2027-01-01 (beta)

### Added

- **Primvaria in Isaac Lab**, on a CPU and without Isaac Sim. `primvaria split INPUT... --out DIR` writes one small file per asset of a pack, with its engine layers, and says which can share a batch; `examples/isaaclab/batch.py` drops a different cable, nut or grain in each environment. docs/isaaclab.md, with the settings small parts need. Checked with Isaac Lab 3.1.0: all 30 cable presets and 22 of 25 grain presets, fasteners, pins, pegs, cells and holders rest; CI runs a batch of nuts and one of cables on each commit (docs/trials/isaaclab-cpu.md).
- **PhysX is an engine of the matrix.** The physics engine of Isaac Sim is open source and runs rigid bodies on a CPU: `scripts/physx_sdk/build.sh` builds it, and `scripts/physx_check.py` runs every preset in it from its PhysX layer, with the rules of NVIDIA's own importer. All rest at 1/120 s, cables bend as their statics say, nuts turn on their screws, pins, pegs and 27 plugs go in, also 0.2 mm and 1 degree off their line, the latches of RJ45, SATA, DisplayPort and LC hold their rated pull, batteries stay seated. CI does it on a sample on each commit and on everything before a release. What it found, and what was fixed for it in the generators: docs/trials/physx-sdk-cpu.md. Isaac Sim itself is not run.
- `primvaria compose INPUT... --out FILE` names the stage to write, as the other commands do. The order `primvaria compose OUT INPUT...` keeps working, but no longer over a generated file, which it replaced: the command stops and asks for `--out`.
- **A panel instead of a form in the Colab notebooks.** Choose a group, then a family, then an asset: each menu lists only what goes with the one above it, and the options are those of the asset (a finish for a screw, a fabric for a towel, no coil for a wide flat cable). One button generates, another draws again with the next seed, a third downloads. The 3D view looks at a plug or a part from close; the table has one column per asset, what differs first; under it, the same request in Python and as a command. One notebook, opened on its group from each generator's page. In Jupyter: `from primvaria.notebook import panel`, with `pip install "primvaria[notebook]"`.
- `primvaria.describe` gives the presets by family with a name to read (`families`) and what varies (`aspects`).

### Changed

- The SimReady check in CI also requires what the profile asks for PhysX, optional in it, of every exported asset that has a `PhysX` variant.

- Generators released: quincaillerie 0.10.0b5; primvaria requires them.
- Generators released: filaire 0.12.0b2; primvaria requires them.
- Generators released: granulaire 0.11.0b1, quincaillerie 0.11.0b1; primvaria requires them.
- Generators released: filaire 0.12.0b3; primvaria requires them.
- Generators released: granulaire 0.11.0b2; primvaria requires them.
- Generators released: maillage 0.8.0b3; primvaria requires them.
- Generators released: filaire 0.12.0b4; primvaria requires them.
- New logo, shared by the five projects: a graduated ring that holds what each project makes, in 3D in the READMEs and on the website, flat for small sizes. `docs/images/logo.svg` and `logo-dark.svg` keep their names, so the pages already on PyPI show it too.
- Generators released: granulaire 0.11.0b3; primvaria requires them.
- Generators released: maillage 0.8.0b4; primvaria requires them.
- Generators released: quincaillerie 0.11.0b2; primvaria requires them.
- Generators released: filaire 0.12.0b5; primvaria requires them.

### Fixed

- `primvaria.generate` takes every option of the generators' commands. `no_physics=True`, which its documentation gave as an example, was refused, as were `no_vary`, `no_scene` and the `length` of a cable; `with` needed a dictionary, and is now `with_`.
- `primvaria mjcf` writes long cables on Python 3.11. It wrote each segment from inside the one before, and stopped with "maximum recursion depth exceeded" near 300 segments: a USB-C cable of 2 m. The files are the same as before.
- `primvaria compose` does not take the assets of a pack's SimReady export (`simready/`) for assets of the pack.
- `examples/isaaclab/batch.py` is one file: it needed `ground.usda` beside it, which the link on docs/isaaclab.md did not give. It also reads `*` itself, for Windows' shells, and names a file that does not exist.

### Documentation

- The home page, the description search engines show, and the README's introduction and table name every engine the assets are tested in. Isaac Lab and PhysX joined the matrix on 29 December and were missing there: the cables' line said MuJoCo. The home page also said that every preset runs in Isaac Lab and in PhysX: the cloth runs in neither, and Isaac Lab has run a selection of the hardware. A test compares these texts with the matrix.
- docs/trials/isaaclab-cpu.md: the cables run again in Isaac Lab with the latest connectors and coils. All 30 presets rest when laid straight, all 27 that coil rest in their coil, and 27 plugs go in where their keying lets them, and nowhere else. docs/isaaclab.md: `--layout coil` works there too, after Filaire 0.12.0b4. docs/trials/physx-sdk-cpu.md: a coiled cable no longer opens.
- README and docs/usage.md show `primvaria split` with the cables' file. Given the pack's folder, as they showed it, it also writes the sockets, which cannot share a batch with the cables: Isaac Lab stopped with an error that did not say so. `examples/isaaclab/batch.py` now says it.
- CI runs every cable, every grain and a selection of the parts in Isaac Lab before a new major version (`scripts/isaaclab_check.py`); on each commit, still the two examples of docs/isaaclab.md.
- docs/isaaclab.md: how to take what the page needs from GitHub until it is released.
- README, docs/usage.md and the home page say that `primvaria split` comes with 0.12, and what to install with uv until 1.0.0: `uv pip install primvaria` takes primvaria 0.9.0b2 with Maillage 0.7.0.
- The examples of the pages run as they are, in the order of the page, from an empty folder. `primvaria compose` was shown with a folder that nothing writes (README, docs/usage.md and the home page), the SimReady page did not install `usd-core`, docs/mjcf.md used a scene and a pack it had not made, and the home page ran `batch.py`, which pip does not install. `scripts/run_examples.py` runs them, for the four generators too, in CI.
- docs/releases.md: the beta and nightly channels install with `"primvaria>=0b0"` instead of `--pre`, which also takes the betas of SciPy and NumPy.
- The README opens on the connectors that latch, turn and let go, no longer on a 3 MB animation.
- The engine matrix has a column for Isaac Lab and one for PhysX, in place of the one that said that Isaac Sim was not run, and shorter notes. docs/contract.md, section 9: what the PhysX and Newton layers hold now, and that they are run. docs/simready.md: the PhysX variant of an exported asset, to select in Isaac Sim and Isaac Lab.

## [0.11.0b1] - 2026-12-25 (beta)

### Changed

- Generators released: quincaillerie 0.10.0b2; primvaria requires them.
- Generators released: quincaillerie 0.10.0b3; primvaria requires them.
- Generators released: granulaire 0.10.0b2; primvaria requires them.
- Generators released: maillage 0.8.0b2; primvaria requires them.
- Generators released: filaire 0.12.0b1; primvaria requires them.
- Generators released: quincaillerie 0.10.0b4; primvaria requires them.

### Documentation

- The website has a Documentation page, linked from the header of every page, that lists every page of the suite and of the four generators; and a Usage page (docs/usage.md): install, the commands, compose's options, the Python entry point. The README keeps the examples and links it. The site is rebuilt when any page of docs/ changes, and daily for the generators' pages.
- The help of `primvaria`, `primvaria compose` and `primvaria mjcf` gives defaults, units and examples, says where each generator's options are explained (`primvaria <generator> generate --help`), names the Python API and links the documentation.
- Engine matrix: a napkin's drape coefficient in MuJoCo is 0.49 with 4.2, whose cloth bending model changed; the 0.44 given until now is 4.1's.

### Added

- `primvaria mjcf`, articulated parts: a joint's dry friction (`filaire:jointFriction`) is exported, and a file with articulated parts gets the settings its generator checks them with (Filaire's connectors and receptacles, moving parts or not, since both sides of a mating need the same contacts: a 0.1 ms step and stiff contacts; Quincaillerie's holders: its insertion check's 0.1 ms step and contacts). Filaire's fit checks pass for all eight articulated connectors with the exported settings, and failed with the former ones; Quincaillerie's insertion check passes on the exported models of all ten battery formats, both ways round.
- `primvaria mjcf`: a joint's limits count from where its two frames coincide, not from its spring's rest. The clip of an empty coin holder hung 6.9° below its stop, and a CR2032 did not go in. A new test compares the compiled model with the file, body by body and joint by joint.
- `primvaria mjcf`, parts that fit: Quincaillerie's pins, pegs, their holes and its threads get the connectors' time step and contacts, and a battery cell gets its holder's. A dowel pin 13 µm too wide for its hole now stops at the hole's entry under 0.2 to 29 N; with MuJoCo's default contacts it went in. These files run at a 0.1 ms step, so they take five times longer to compute than before.
- `primvaria mjcf`: the MuJoCo model (MJCF) of a generated file or a composed stage, read from the file only: rigid bodies, colliders, revolute, prismatic, fixed and generic joints with their springs (resting where the joint frames coincide, so a coiled cable rests straight), Maillage's cloth as a flex shell, visual meshes in their colours. `--scale` writes fine grains in scaled units. docs/mjcf.md.

## [0.10.0b1] - 2026-12-18 (beta)

### Documentation

- Engine matrix: Granulaire's Blender and MuJoCo pile tests run in scaled units (grains at least 10 cm and 2 cm big), as its physics notes say; the SimReady check validates three assets of each preset.
- Engine matrix: per engine, what was not run and whose limit it is (Granulaire's inertia in Newton, Quincaillerie's screwing not run in Newton, Isaac Sim needing an RTX GPU); dated 15 December.

### Changed

- `primvaria.generate` and the checks pass Granulaire's count as `--count`, its only name since `--shapes` was removed before 1.0.
- Supported Pythons are the tested ones, 3.11 to 3.14: the release checks run on 3.14 on Linux, Windows and macOS, and the classifiers list 3.11 to 3.14. Python 3.15 waits for `usd-core` wheels.
- The Newton check keeps the files' inertia: Newton's default floor (1e-10 kg m², for robot links) raised the inertia of grains, latch arms and small pins 1e4 to 1e16 times. Only the two regoliths, whose finest dust XPBD cannot hold at 1 ms, keep Newton's floor, and their line says so (docs/trials/newton-cpu.md, section 7).
- Generators released: maillage 0.8.0b1; primvaria requires them.
- Generators released: granulaire 0.10.0b1; primvaria requires them.
- Generators released: quincaillerie 0.10.0b1; primvaria requires them.
- Generators released: filaire 0.11.0b1; primvaria requires them.

## [0.9.0b2] - 2026-12-11 (beta)

0.9.0b1 was tagged but never published: its release checks failed on the two points below.

### Fixed

- Windows: the `dev` extra installs `tzdata`, as the release train's tests read the time zone Europe/Paris, which Windows does not have.
- The Newton check of a hung cable measures its bend at the lowest point reached during the run, not at the last step: a cable swings, and the DisplayPort cable is above its support at 1 s.

### Changed

- Quincaillerie: the pegs and holes of the NIST task board (drscaon/quincaillerie#66); `primvaria.generate` and `describe` take `NIST_<round|rect>_peg_<size>` and `NIST_<round|rect>_hole_<size>`; the Colab notebooks list them; the home page says M3–M20, dowel pins, NIST pegs, 101 catalogue assets.
- Generators released: granulaire 0.9.0b1; primvaria requires them.
- Generators released: maillage 0.7.0; primvaria requires them.
- Generators released: filaire 0.9.0b1; primvaria requires them.
- Generators released: quincaillerie 0.9.0b1; primvaria requires them.
- Generators released: filaire 0.10.0b1; primvaria requires them.

### Documentation

- Website: each home page video has its own watch page (/videos/demo/, /videos/bench/), which alone declares it to search engines (VideoObject, video sitemap), as Google indexes a video only where it is the main content; the home page links to them.
- Home page, Filaire: the articulated connectors first (latches, nuts and sleeves on jointed bodies, in the OpenUSD file), with a new image of the eight latched in MuJoCo; cables drawn different within published ranges; the counts say they keep growing; the engine matrix names the articulated connectors' checks.
- Home page: "Not another asset library", a comparison of Primvaria with typical asset libraries (instances, dimensions, physics, objects, checks, datasets, cost); on phones each row stacks.

## [0.8.0b1] - 2026-12-04 (beta)

### Changed

- Quincaillerie 0.8.0b1 (requires quincaillerie>=0.8.0b1): M16 and M20, and dowel pins with their blocks; `primvaria.generate` and `describe` take `ISO8734_<d>x<l>` and `PinBlock_<d><class>` (a block passes its hole class to Quincaillerie); the Colab notebooks list them; the home page says M3–M20, dowel pins, 85 catalogue assets.
- The site leads with Filaire (PRV-53): a "Start with a cable" section under the hero (four plugs before their receptacles, what Filaire covers, how its clearances are sourced, what is checked in which engine, "Try Filaire in Colab"); the generators listed Filaire, Quincaillerie, Granulaire, Maillage, here and in the README.

### Added

- Try it without installing (PRV-54): `notebooks/try_primvaria.ipynb` and one per generator, for Google Colab's free CPU: pick an asset in a form (every preset of the four generators), generate variations, see each one drawn and the pack in 3D, the table of what was drawn and measured, download the pack; `.usdz` and SimReady on request. "Try it in Colab" on the site's home page, beside each generator, and as a README badge. Written by `scripts/build_notebooks.py` from `describe`; CI checks they are current.
- The site renders a README block between `<!-- carousel: start -->` and `<!-- carousel: end -->` (a table of images on GitHub) as a slider: one image at a time, its alt text as caption, arrows, dots and arrow keys. Quincaillerie's page uses it for its variations.
- `primvaria.preview`: `to_glb(files, out)` (the rendered meshes as one GLB, Y up, in metres) and `to_png(file, prim, out)` (one asset drawn alone, on CPU).

## [0.7.0b1] - 2026-12-01 (beta)

### Added

- `primvaria.describe(generator)`: what a generator offers, for a form or an agent (the Hugging Face Space, PRV-64): its presets (Quincaillerie: its 55-name catalogue, and the standard lengths a threaded part also takes by name), the number of assets it draws with a bound for shared machines (`primvaria.generate.LIMITS`: 50 grain shapes, 4 cloths, 6 cables, 10 parts; not enforced by `generate`), and each option with its type (bool, int, float, str, choice), default and choices.
- The Hugging Face Space's app (`space/`, PRV-64): the same in a Gradio page and as MCP tools; not published yet: Hugging Face refuses its free CPU to the new account.
- `primvaria.generate(generator, preset, seed, out, count, **options)`: one Python entry point for the four generators. It calls the generator's own command line and returns a `Result` with the pack folder, the OpenUSD files written, the manifest and one row per asset (drawn and measured values), read back with primvaria-contract. `preset` is a preset, or for Quincaillerie an asset name of its catalogue (`ISO4762_M8x30`); `count` is the number of distinct assets (Granulaire's `--shapes`); other options go by their command-line name and an unknown one is refused with the known ones (`primvaria.options(generator)`). Type hints and a docstring per argument, as a tool interface (Gradio, MCP) needs. The command line is unchanged.
- SimReady: `simready=True, author=..., license=...` in `primvaria.generate`, as `generate --simready` in Granulaire, Filaire and Quincaillerie (PRV-66). The engine matrix's SimReady column moves from "packaging not met" to tested for those three.

### Changed

- CI: the SimReady job exports a sample of every preset as `--simready` does and runs NVIDIA's validator on each asset; any failure fails the run (`scripts/simready_check.py --export`). It was a report before.
- Requires primvaria-contract 0.6.0b1, Granulaire 0.8.0b1, Maillage 0.7.0b1, Filaire 0.8.0b1, Quincaillerie 0.7.0b1.

## [0.6.0b1] - 2026-11-27 (beta)

Requires the generators' new releases: Granulaire 0.7.0b1, Maillage 0.6.0b1,
Filaire 0.7.0b1 and Quincaillerie 0.6.0b2, and primvaria-contract 0.5.0b1. No
breaking change: material labels and `.usdz` packages are additions, optional
in contract 0.

### Documentation

- `docs/standards.md` (site page `/standards/`): how the suite uses published standards. The repositories hold their numbers only, each with a public source, written about in our own words; never a standard's text, printed tables or figures, nor a copy or a link to one.
- The pull request checklist of the five repositories gains a line for it.
- Contract, section 13: what the files use of the OpenUSD Core Specification 1.0 (sublayers, references, variant sets, metadata; no payloads, inherits, specializes, clips, time samples, splines, relocates or expressions) and which schemas give them their meaning beyond it. A clarification: no file changes.

### Added

- Contract, section 9: `.usdz` packages written on request (`generate --usdz`, primvaria-contract 0.5.0b1), copies of a pack's files with their dependencies and engine layers inside.

- `docs/simready.md` and `scripts/simready_check.py`: the files against NVIDIA's SimReady profile for props (Robotics-Prop 5.0.0), checked on CPU with `simready-validate`; what is met, what is not and why. A CI job writes the report on each commit without blocking it. The engine matrix gains a SimReady column.
- Contract, section 5: material labels (`semantics:labels:material`), optional in version 0 and written by the four generators; section 3: the ground's class label and render material.

- primvaria-contract 0.3.0b1: `primvaria_contract.testing`, the tests of each generator's files, packs and reproducibility, which the four generators kept as copies; their test files now import them.

- primvaria-contract, a second package published from this repository (folder `contract/`,
  workflow `release-contract.yml`, tags `contract-vX.Y.Z`): the code of the contract that the
  four generators copied (`contract.py`, `pack.py`, `ground.py`, `conformance.py`), written
  once. The generators depend on it and keep their modules as thin layers that fill in their
  name and version, so nothing changes for their users. Its tests are the contract tests on
  stages written by hand, moved from the generators' shared `tests/test_contract.py`.
- primvaria-contract 0.2.0b1: `validate`, the OpenUSD validators the generators ran from
  their own `validate.py` (nearly the same in the four: Filaire's only reported missing
  paths, which the shared one now does for all).

### Changed

- `scripts/check_shared_files.py` watches the five modules that bind primvaria-contract to each generator (`validate.py` added) and no longer the three test files, which are now one import each.

- `primvaria compose` and `--engines` use primvaria-contract directly instead of Granulaire's
  copy of the contract; primvaria requires primvaria-contract.

- CI runs at two levels. On a commit (push to main, pull request): the tests on Ubuntu
  and Python 3.12 only, and Newton on a sample of the presets (`scripts/newton_check.py`:
  of each generator, the preset of the composed scene and one picked from the commit's
  hash). Before a release (`release.yml` now runs `ci.yml` with `full: true` and
  publishes nothing unless it passes) and with the "Run workflow" button: every
  platform, Python and preset, as before. The generators' shared checks
  (`generator-checks.yml`) take the same `full` input: without it, the tests not marked
  `slow` on Ubuntu and Python 3.12, and no oldest-OpenUSD run.
- The website is rebuilt after a Primvaria release (`release.yml` starts the Website
  workflow on main), so that the line under the header names the new release. Not on
  primvaria-contract releases, whose tags GitHub Pages refuses to deploy.
- Engine matrix, Maillage in Newton: the drape is now given as not converged instead of
  "drapes more than in MuJoCo". Newton's VBD drape coefficient of the napkin goes from 0.27
  to 0.63 with the iteration count and the time step alone; Newton reads the cloth's
  stiffness as written (docs/trials/newton-cpu.md, "Why the cloth drapes differently").

## [0.5.0b1] - 2026-11-24 (beta)

Requires the generators' new releases: Granulaire 0.6.0b1, Maillage 0.5.0b1,
Filaire 0.6.0b1 and Quincaillerie 0.5.0b1. No breaking change: what is new adds
files (engine layers, the Newton layer of every generator) and changes none.

### Added

- `primvaria compose` writes engine layers beside the composed stage (`scene_newton.usda`,
  `scene_physx.usda`, `scene_omniphysics.usda`, for the engines its assets have layers for):
  each placed asset references its own engine layer, so a composed scene opens in Newton or
  Isaac Sim with every asset's settings. `--engines` chooses them, as in the generators. The
  stage itself is unchanged. The Newton check opens a composed scene too.
- Site and README: a second video on the home page, the four generators on one workbench
  (`#bench`), with its own schema.org VideoObject and sitemap entry.
- Newton on CPU in the engine matrix (PRV-30): `scripts/newton_check.py` and a CI job open
  every preset of the four generators in Newton 1.8.0 (XPBD) and check mass against the pack,
  then settling for grains and parts. What Newton does not read is recorded as on Newton's side:
  free joint axes, joints outside an articulation, OmniPhysics deformable schemas.

### Changed

- Newton check: the cable bend is measured at 5, 20 and 50 XPBD iterations; with Filaire's
  armature (filaire#46) the cable holds its shape, its bend set by the iteration count (13.4,
  5.1 and 3.4 mm; beam theory 13.8 mm). Engine matrix and trial report say so.
- Newton check: two comparisons, reported in its summary and not failed on. A USB-C sample
  held flat at one end drops 7.9 times more under XPBD than beam theory says; a napkin's
  drape coefficient with Newton's VBD solver is 0.61 times MuJoCo's. Engine matrix: Filaire
  and Maillage *differ* in Newton (a new status), with the numbers.
- Newton check (PRV-30): every file is opened from its Newton layer, `<file>_newton.usda`,
  which the four generators now write (contract section 9, a new engine layer), with Newton's
  own schema resolver; the script sets no contact gap of its own. Filaire's cables (hung from
  one end, they bend), Maillage's cloth (raised 5 cm, at rest) and Quincaillerie's battery
  holders are now checked too: 98 of 98 pass. Engine matrix: Newton *tested* for all four.
- Contract section 9: the `*_newton` layer, `Newton*` and `newton:` as engine data, and
  `generate --engines` to choose the layers. No new contract version: a new engine layer is
  an addition.
- Site: the Quincaillerie page no longer shows the plate under its header; it repeated the
  fasteners image that opens the README just after it.

### Fixed

- Site and README: the bench video's caption says the scene was made with Blender scripts
  outside Primvaria, and that `primvaria compose` only sets the assets side by side; the README
  says how compose places them (in rows, in input order, shifted along x and y only).
- Site: the engine matrix's header row is written from `docs/engines.json` with the rows; it
  was hand-written, so the Newton column had shifted every title after MuJoCo and left the
  last column without one.

## [0.4.0b1] - 2026-11-20 (beta)

Requires the generators' new releases: Granulaire 0.5.0b1, Maillage 0.4.0b1,
Filaire 0.5.0b1 and Quincaillerie 0.4.0b1.

### Breaking changes

- Minimum generator versions raised to `granulaire>=0.5.0b1`,
  `maillage>=0.4.0b1`, `filaire>=0.5.0b1` and `quincaillerie>=0.4.0b1`: each
  has breaking changes of its own, listed first in its changelog.

### Added

- Website indexing of images and video (PRV-41): `sitemap.xml` lists each page's
  images (Google's image extension) and the home page's demo video (video
  extension: thumbnail, title, description, file, duration, publication date);
  the home page carries a schema.org `VideoObject` with the same facts, its
  duration read from the MP4 file and its upload date from the file's last
  commit; the picture at the top of each generator page has alt text (it had
  none). Tests check all three.
- `primvaria compose OUT INPUT...` (PRV-14): one command builds a scene from
  the generators' outputs on the shared ground and physics scene, each asset
  referenced from its own file with a relative path, in a scope per
  generator; names made unique (instance labels follow); engine layers left
  out; the scene checked against the contract. `tests/test_composition.py`
  now runs on the stage this command writes.
- `tests/test_composition.py` (PRV-40): assets of the four generators, each
  referenced alone from the file its generator wrote, in one stage on the
  shared ground. It found that a Granulaire grain, a Maillage piece and a
  Filaire cable lost their materials when referenced alone (they lay in the
  file's `/World/Looks`): contract section 4 now says an asset is whole on
  its own, the generators' shared check enforces it, and the three
  generators moved their materials inside their assets.
  It also found Quincaillerie's screws and cells 1.6 to 17 mm below z = 0,
  against section 3; that generator now puts every part's underside at z = 0.
- Every rule of the contract is now checked by a test (PRV-35, exit
  criterion 4 of `docs/stability.md`). Sections 7 and 8, the last two, by
  the generators' shared conformance check and by a new
  `tests/test_mate_frames.py` in Filaire and Quincaillerie. Section 7 now
  says that its table is the list of variant sets per generator, and what
  identifies an asset across its variants; section 8, where the mating plane
  is and how deep the part that goes in reaches past it. Quincaillerie's
  drive, terminal and seat frames moved to follow it (a breaking change of
  that generator).
- `scripts/check_consistency.py` (in CI, on the generators' main branches) and
  `tests/test_consistency.py`: the four generators must have the same
  documentation pages, README documentation table, example scripts and
  changelog section, the same subcommands and `generate` options
  (`--seed`, `--out`, `--no-vary`, `--nominal`, `--count`, `--preset`), exit
  with 2 on an error, and write packs whose tables start with the same
  columns and whose manifests have the same keys. A difference fails unless
  it is listed as intended, with its reason (PRV-35).
- `docs/stability.md`, a page of the website: what the suite promises in beta,
  what 1.0 will promise, and the exit criteria for 1.0 (PRV-31).
- `docs/trials/newton-cpu.md` and `scripts/newton_trial.py`: a trial of Newton 1.8.0 on CPU as a
  second engine, one preset per generator (PRV-30). A report, not a check.

### Changed

- Website: each generator's picture on the home page links to its page, as its title
  does; hovering the picture highlights the title.
- The sitemap dates each page by the last commit of the file its content
  comes from, instead of the day of the build, which told search engines
  that every page changed on every deploy. A page whose history cannot be
  read gets no date. The website workflow clones the four generators with
  their history and builds from them.
- The consistency guard requires `docs/sources.md` in every generator, linked
  from its README's documentation table, now that the four have it (PRV-33).
- The stability page marks exit criteria 2 (distributions) and 3 (the
  generators agree) as met.
- The drift guard checks `tests/test_golden.py`, the reproducibility test the
  four generators share (PRV-32); the contract's section 11 and the stability
  page say so.
- The contract is version 1, candidate: every version 0 rule is in force and
  frozen; files keep writing `primvaria:contract = "0"` until 1.0. Section 12
  now says what is and is not a breaking change, how a name is deprecated,
  and how changed values are declared. Section 11 lists the two rules no
  shared test checks yet (PRV-31).

### Fixed

- `scripts/check_consistency.py` authenticates its GitHub API calls with the
  CI's token: anonymous calls hit the rate limit shared by the runners and
  failed the job on main.

## [0.3.0b1] - 2026-11-13 (beta)

### Added

- The website has one page per subject: a short home, the engine matrix, the
  contract and the mission, and for each generator its README and every page
  of its `docs/` folder, rendered from the repositories' Markdown files
  (`site/build.py`, `site/layout.html`, `site/style.css`, `site/pages/`). The
  build fails on a broken internal link and writes the sitemap.
- `.github/workflows/generator-checks.yml`, a reusable workflow with the checks
  every generator runs the same way (lint and format, tests on every Python
  and platform with a smoke test, oldest OpenUSD, package build): the four
  generators call it, so the ruff version and the test matrix are written
  once.
- `docs/engines.json`, the one source of the engine matrix, and
  `scripts/sync_engines.py`, which renders it into the README and the website
  and fills the generators' counts on the site from the installed packages; a
  test fails when either is out of date.
- `CONTRIBUTING.md`, issue templates (bug report, links to the generators for preset requests),
  `SECURITY.md` and `CITATION.cff`.
- `MISSION.md`: the mission, the three verbs (vary, measure, prove), the
  audience, the entry gate every change passes and the non-goals.
- `docs/contract.md`: version 0 of the OpenUSD contract shared by the four
  generators (stage, ground and physics scene, asset identity and the
  `primvaria:` namespace, variant sets, MateFrame, engine extras, pack files).
- Pull request template with the mission checklist, the same in the five
  repositories.
- `scripts/check_shared_files.py` and its CI job (on every change and weekly):
  fails when a file the four generators share (`ground.py`, `contract.py`,
  `conformance.py`, `tests/test_contract.py`) differs between them.
- Website footer: links to the mission and the OpenUSD contract.

### Changed

- Requires the releases of 13 November: Granulaire 0.4.0b1, Maillage 0.3.0b1,
  Filaire 0.4.0b1 and Quincaillerie 0.3.0b1 (engine layers, semantic labels,
  thread fit classes, example scripts).
- README and website home: the summary of the contract names the semantic
  labels, the engine layers and the pack files.
- `docs/contract.md`, section 5: every asset carries OpenUSD semantic labels
  (`semantics:labels:class`, `semantics:labels:instance`); `instances.csv`
  gains a `classes` column and `manifest.json` lists the classes of the pack.
- `docs/contract.md`, section 9: engine data is no longer in the files. It is
  an engine layer beside each file (`<file>_physx`, `<file>_omniphysics`),
  in the four generators; a file holds no schema or attribute of an engine
  and is complete without its layers.

- `docs/contract.md`: the measured values (`primvaria:measured:*`, section 5)
  and the pack files (`instances.csv` and `manifest.json`, section 10) are part
  of version 0; the shared-files guard also covers `pack.py` and
  `tests/test_pack.py`.
- `docs/contract.md`, new section 6, the variation model: aspects per
  generator, the rules (reproducible, independent aspects, nominal when off,
  recorded) and the `primvaria:variation:*` attributes.
- `docs/contract.md`: a generator's own namespace never repeats the identity
  or the drawn values (the duplicates were removed from the four generators).
- `docs/contract.md`: `primvaria:seed` is the seed of the run (`0` for an asset
  that is not drawn), `primvaria:preset` the preset's key; conformance is
  checked by `python -m <generator>.conformance`.

## [0.2.0b1] - 2026-11-11 (beta)

Requires the generators' new releases (Granulaire 0.3.0b1, Maillage 0.2.0b1,
Filaire 0.3.0b1, Quincaillerie 0.2.0b1), which share one ground and physics scene.

### Breaking changes

- Python 3.11 or later (was 3.10): MuJoCo 4 requires it, and Python 3.10 reached
  its end of life in October 2026.
- Minimum generator versions raised to the releases that share the ground and
  physics scene and require Python 3.11, usd-core 26.5 and MuJoCo 4.

### Added

- One-minute demo video on the website (`site/demo.mp4`, section "See it in
  one minute") and a GIF of the terrain test at the top of the README: the
  generators' variations and their tests, simulated in MuJoCo and rendered in
  Blender.
- Website, [primvaria.com](https://primvaria.com): the four generators and the
  engine matrix, built from `site/` and deployed to GitHub Pages by the
  `pages.yml` workflow.
- README: engine matrix, PyPI and website badges.
- Logo: the mark (nine primitives, no two alike) and the wordmark, light and
  dark, the website's favicon and the GitHub social preview, drawn by
  `scripts/make_logo.py`.
- Social preview built from the four generators' renders (one tile each,
  named), by `scripts/make_social_preview.py`; also the website's link
  preview.

### Changed

- README: the ground and physics scene the four generators now share.
- `sim` extra: the MuJoCo checks of all four generators (Granulaire and Maillage have
  theirs now); new `blender` extra (Blender as a Python module, Python 3.13 only).
- Engine matrix: Filaire's bayonet-lock test in MuJoCo.
- Filaire: 20 presets and 24 connector families, with the BNC coaxial lead and its
  bayonet lock.
- Filaire on the website and in the README: 19 presets and 23 connector families,
  with the robot and drone leads (servo, battery, balance, jumper) and CAN bus.
- The project's homepage on PyPI is primvaria.com.
- Website search metadata: a title and description naming what the project is
  (OpenUSD asset generators for robot simulation), canonical URL, structured
  data (schema.org) for the suite and the four generators, `robots.txt` and
  `sitemap.xml`.

## [0.1.0b1] - 2026-10-29

### Added

- First beta of the suite package: `pip install primvaria` installs
  Granulaire, Maillage, Filaire and Quincaillerie.
- Extras `render`, `sim`, `materialx` and `all`, mapped to the generators'
  own extras.
- `primvaria` command line: `primvaria list` shows the generators and their
  installed versions; `primvaria <generator> ...` runs that generator's
  command line.
- CI on Python 3.10–3.13, and a release workflow publishing to PyPI through
  Trusted Publishing.
