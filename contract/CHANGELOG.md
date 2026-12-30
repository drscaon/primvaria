# Changelog

All notable changes to primvaria-contract are documented in this file. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/) with PEP 440 pre-release versions.

## [Unreleased]

## [1.0.0] - 2027-01-06

First stable version. The contract is version 1, no longer a candidate; its rules are the ones of 0.7.0b1, but for the thickness of the shared ground.

### Added

- `testing.golden` compares every asset a generator can make with stored values, before a release: `"every"` in the generator's `tests/golden/cases.json` gives the command line and the names, `tests/golden/every.json` holds the values. A change in any preset is then seen before it goes out, not only in the chosen cases.
- `simready`: an exported asset carries what the pack's PhysX layer holds (`<file>_physx.usda`: solver iterations, contact offsets, joint armature, the angles a coiled cable starts from), in the variant set `PhysX` that SimReady defines, `Disabled` by default as the profile asks, with the payload `runnables/physics/physx.usda` and its entry in the layer's metadata. Without it a cable flew apart in PhysX within a tenth of a second, 5 of 7 tried; with `PhysX` set to `Enabled` all rest. Passes NVIDIA's validator, the profile's optional PhysX part included. A pack without a PhysX layer gives the asset it gave before.

### Changed

- Files state `primvaria:contract = "1"` (`contract.CONTRACT`). `contract.check` and `contract.conformance` report an asset that states 0, written by a beta of its generator, and say to generate it again.
- The package's major version is the contract's version from here on: every 1.x writes and checks contract 1, so what depends on it requires `primvaria-contract>=1.0.0,<2`.
- The shared ground is 25 cm thick, its top still at z = 0 (2 cm before). Engines without continuous collision move a body by its speed times the step: grains that fell 0.6 to 0.9 m passed a 2 cm box at 1/120 s. `ground.conformance` asks for at least `GROUND_THICKNESS_MIN`, 2 cm.

### Fixed

- `contract.check` and `contract.engine_data` report MuJoCo's own data (`mjc:` attributes, `Mjc*` schemas) in a file, as they did PhysX's, Newton's and OmniPhysics's: it belongs in the Newton layer (contract, section 9).
- A pack leaves out the copies of its assets that `--simready` writes into `<pack>/simready`: they follow NVIDIA's layout and rules. A second run in the same folder listed them as assets, then failed on the files it had just deleted. `write_pack`, `usdz.package_pack` and the conformance command skip that folder.
- So does it leave out what the generators' tests write in it (`sim_test/`, `blender_test/`, `drop_test/`). After `maillage drop-test`, `python -m maillage.conformance` refused a sound pack for the draped copies Blender had made of it, and a second `generate` listed them among the pack's files.
- The conformance command names a path that does not exist (`not found`), as `validate` did, instead of an error of OpenUSD.
- `simready`: convex hulls come from the PhysX layer, in millimetres under a scale of 0.001. In metres PhysX drops up to 0.7 mm of a hull, more than the depth of an M8 thread.

## [0.7.0b1] - 2026-12-15 (beta)

### Changed

- Classifiers list Python 3.11 to 3.14, the Pythons the suite's release checks run on.

## [0.6.0b1]

### Added

- `simready`: each asset of a pack alone in NVIDIA's SimReady layout (profile Robotics-Prop 5.0.0), for Isaac Sim. `simready.export_pack(pack, author=..., license=..., describe=...)` writes `<pack>/simready/<asset>/` for every distinct rigid asset of the pack's table (copies with the same drawn values are one asset): `<asset>.usda` alone at the origin, its textures in `textures/`, the metadata sidecar `<asset>.json` (author, licence, category, Wikidata Q-code, mass, extents, rigid bodies, source), a 256 × 256 thumbnail in `.thumbs/` drawn on CPU, the forward direction `simready:assetFrame:forwardDirection`, `assetInfo` identifier, and normals on the colliders. It refuses to run without author and licence, or on an asset with no mass, rather than invent them. `simready.by_class(table, presets)` builds `describe` from the pack's `classes` column; `add_arguments`/`check_arguments` give the generators `--simready --author --license`. Passes NVIDIA's validator on Granulaire, Filaire and Quincaillerie packs; the validator is not a dependency.
- numpy is now a dependency (the SimReady export computes normals and draws the thumbnail with it); every generator already required it.

## [0.5.0b1]

### Added

- `usdz`: a generated file as one `.usdz` package. `usdz.package(file)` writes `<stem>.usdz` beside the file: the file as the package's root layer, what it depends on (textures, material libraries, referenced assets) copied in by OpenUSD's asset localization, and its engine layers (`_physx`, `_newton`, `_omniphysics`) at the same place, with the engine layers of the assets they point at; one opens as `<stem>.usdz[<stem>_physx.usda]`. `usdz.check(package)` runs every validator of the UsdValidation registry, the packaging rules included. Also `python -m primvaria_contract.usdz FILES...`. The generators call it on request (`--usdz`); a pack's tables do not list packages.

## [0.4.0b1]

### Added

- Material labels (contract, section 5): `contract.write_material_label(material, label)` writes `semantics:labels:material`, one word for what a Material is made of; `contract.label_materials(stage, label)` gives one label to every Material the edit target defines that has none (class prims included, not the copies that reference them); `contract.unlabelled_materials(stage)` lists those without one. Optional in contract 0, so not a conformance problem; `testing.contract` requires it of the generators' own files.
- The shared ground (`ground.ground`) is rendered with its own material: `/World/GroundMaterial` gains a grey UsdPreviewSurface (`GROUND_ROUGHNESS` 0.9) and is bound to the ground for every purpose as well as for physics; the material carries the material label `concrete` (`GROUND_MATERIAL_LABEL`) and the ground the class label `ground` (`GROUND_LABEL`). Its physics is unchanged.

## [0.3.0b1]

### Added

- `testing`: the tests the four generators kept as byte-identical copies, written once. `testing.contract` (the generated files follow the contract), `testing.pack` (the pack says what the files say) and `testing.golden` (the same values as the stored references, one test per case of the generator's `tests/golden/cases.json`). A generator's `tests/test_contract.py`, `test_pack.py` and `test_golden.py` are each one import of them; they take its files from its fixtures (`contract_files`, `pack_folder`) and find the generator as before, the package under `src/` with a `contract.py`. The tests are the same as before, one for one. They need pytest, which stays out of the package's dependencies.

## [0.2.0b1]

### Added

- `validate`: the OpenUSD validators shipped with OpenUSD (the UsdValidation registry), run on each file once per variant of every variant set, as the generators' `validate.py` did; also `python -m primvaria_contract.validate` for files of any generator. A path that does not exist is reported (`not found`) and fails the command, as Filaire's copy already did.

## [0.1.0b1]

### Added

- The code of the Primvaria OpenUSD contract, version 0, that the four generators copied
  until now: `contract` (identity, variation, measurements, semantic labels, variant sets,
  MateFrames, engine layers, `conformance` and `check`), `pack` (`instances.csv`,
  `manifest.json`), `ground` (the shared ground and physics scene) and `conformance` (the
  command line, also `python -m primvaria_contract.conformance` for files of any generator).
- The generator that writes or checks is given explicitly: `write_identity(...,
  generator=, version=)`, `write_pack(..., generator=, version=)`, and `conformance(stage,
  generator, version)` and `check(path, generator, version)`, where leaving them out checks
  assets of any generator of the suite (what `own=False` did in the generators' copies).
- Tests of the checks on stages written by hand, moved from the generators' shared
  `tests/test_contract.py`.
