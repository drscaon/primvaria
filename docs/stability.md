# Stability: what 1.0 promises

Primvaria is for evaluation: someone runs a robot against these assets and
draws a conclusion. That only holds if the asset is the same each time, says
what it really is, and says where it stops being credible. This page says
what the suite promises since 1.0 (January 2027), what it does not, and what
had to be true first.

## What 1.0 promises

For the generators, from their 1.0.0 on:

- **Same input, same asset.** The same generator version, preset, seed and
  options give the same drawn and measured values on Linux, macOS and Windows,
  whatever the processor and on every supported Python, to 1 part in 10
  million, the precision of the pack's tables. Before every release, each asset
  the generator can make is compared with its stored values on Linux and
  Windows, and on macOS too before a new major version.
- **Changed values are a major change.** A release that changes the drawn or
  measured values of an existing preset and seed raises the generator's major
  version.
- **The format changes only through the contract.** Every file follows version
  1 of the [contract](contract.md) and says so (`primvaria:contract`). A
  breaking change to what a file holds raises the contract's version first
  (section 12), with a deprecation period.

For the whole suite:

- **primvaria 1.x keeps the same assets.** It requires each generator below its
  next major version: whichever of them pip installs beside primvaria 1.x, an
  existing preset and seed give the same values.
- **What is documented keeps working.** The commands and options of the usage
  pages, the Python entry points shown there (`primvaria.generate`, `describe`,
  `options`, `primvaria.mjcf`) and the columns of the tables are removed or
  changed in meaning only by a new major version. Modules and functions the
  pages do not mention may change in any release.

To compare results over time, note the version of the generator (it is in
every file and in the pack's `manifest.json`), or install it with
`pip install "granulaire>=1,<2"`.

## What it does not promise

- **The same bytes everywhere.** On one machine, with the same Python packages,
  two runs write identical files. With other versions of those packages (NumPy,
  SciPy, Shapely, OpenUSD), the points, masses, inertias and every drawn and
  measured value agree, but a flat face can be cut into other triangles, a
  collision shape into another number of convex pieces with the same volume,
  and the last digits of a number can differ.
- **The same result in an engine.** MuJoCo, Newton, Blender and the others
  change their solvers between versions: note the engine's version as well.
- **That nothing is ever corrected.** An error in a file that touches no drawn
  or measured value (a missing material, an inertia, an engine setting) is
  corrected in a fix release, whose changelog says what changed in the files.
- **Real materials.** Values come from published ranges or are marked as
  estimates; they are not calibrated against measured samples. Each generator's
  Limits page says what was not verified.

## What had to be true first

The suite left beta when all of these held, in all four generators. The first
five are checked in CI; the last two were read by a person.

| # | Criterion | Met |
|---|---|---|
| 1 | Reproducibility tests: stored reference values of every asset are compared on Linux and Windows and on every supported Python before every release, and on macOS before a new major version (`tests/test_golden.py`). Python 3.15 waits for `usd-core` wheels | 16 November 2026, Python 3.14 on 14 December |
| 2 | What is drawn follows what the preset declares, by a statistical test per generator (`tests/test_distributions.py` and `docs/variation.md` in each generator) | 17 November |
| 3 | The four generators agree on their shared behaviour: command line, pack columns, documentation pages (`scripts/check_consistency.py`, `tests/test_consistency.py`) | 17 November |
| 4 | Every contract rule is checked by a test (contract, section 11) | 17 November |
| 5 | Every physical value of a preset names its source, or is marked as an estimate (`tests/test_sources.py` in each generator) | 15 December |
| 6 | The engine matrix and every Limits section say, per engine, what was tested and what was not, and whose limit it is (the asset's or the engine's) | 15 December |
| 7 | One week with no breaking change to the contract or to the values of any generator, after the MuJoCo export. The last checks before 1.0 found four things that changed values, and the week was counted again from the betas that correct them. About 3 % of Granulaire's grains could come out differently on another processor. Running Quincaillerie's parts in Isaac Lab and PhysX changed the number of collision pieces of a thread (`measured:colliders`), now the same in every instance; its drawn values, sizes and masses did not change. Filaire's connectors got the lead-ins real ones have and weigh up to 1.7 % less; their drawn values did not change. A cable too short to coil could still draw that layout, and came out straight: it now lies slack | 1 to 8 January, from the last of these betas; the others from 30 and 31 December |

## Not done at 1.0

These would add evidence. 1.0 did not wait for them, and the documentation
says so where it matters:

- a run in Isaac Sim itself, or of the OmniPhysics deformables (they need an RTX GPU);
- calibration against measurements of real materials;
- use by people outside the project.
