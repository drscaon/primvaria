# Primvaria OpenUSD contract

**Version 1, candidate.** This document says what every file written by a
Primvaria generator has in common, so that an asset from one generator
composes with an asset from any other and behaves the same in every engine.

Version 1 is version 0 with every rule in force and frozen: all four
generators follow every rule below. Their CI checks most of them; section 11
lists the few that no shared test checks yet. It
stays a candidate until the suite's 1.0 release, at which point the files
write `primvaria:contract = "1"` instead of `"0"`; that is the only change
between the candidate and version 1. What has to hold before then is in
[docs/stability.md](stability.md); how the contract changes after that is in
section 12.

Each rule is marked:

- **in place**: all four generators do it, and their tests check it;
- **not in v1**: named here so the direction is fixed, but not part of
  version 1; it enters a later version through section 12.

A change to the file format changes this document first, in a pull request to
this repository. See [MISSION.md](../MISSION.md).

## 1. Terms

| Term | Meaning |
|---|---|
| Asset | One generated instance or prototype: a grain, a cloth piece, a cable, a socket, a fastener, a cell, a holder. |
| Asset root | The prim that holds one asset (table in section 4). |
| Scene | A stage that places assets on the shared ground. |
| Pack | The folder a generator writes for one preset or set: the OpenUSD files and their tables. |

## 2. Stage

| Rule | Status |
|---|---|
| `metersPerUnit = 1` | in place |
| `upAxis = Z` | in place |
| `kilogramsPerUnit = 1` | in place |
| `defaultPrim` is set | in place |
| Angular drives, where an asset has them, use UsdPhysics units (per degree) | in place |

## 3. Shared ground and physics scene

In place in all four generators, written and checked by `primvaria_contract.ground`
(package `primvaria-contract`, which each generator gives as `<generator>.ground`).

| Prim | Content |
|---|---|
| `/World/PhysicsScene` | gravity 9.81 m/s² along −Z |
| `/World/Ground` | a collision box whose top face is z = 0, 25 cm thick so that nothing falls through it between two steps (2 cm in files written before primvaria-contract 0.8), class label `ground` |
| `/World/GroundMaterial` | physics material: static friction 0.6, dynamic friction 0.5, restitution 0.1; a grey UsdPreviewSurface for rendering; material label `concrete` |

An asset rests on z = 0. A standalone asset file (Quincaillerie's
`assets/*.usdc`) carries no ground: its underside is at z = 0 of the asset.

## 4. Model hierarchy and asset identity

**In place.** Every asset root is a model, so that tools can find, list and
instance assets without knowing the generator.

| Prim | `kind` |
|---|---|
| Asset root | `component` |
| `/World` in a scene | `assembly` |
| Scopes between `/World` and an asset root (`/World/Cables`, `/World/Cloths`, `/World/Grains`, …) | `group` |

Asset roots by generator:

| Generator | Asset root | Note |
|---|---|---|
| Granulaire | `/World/Prototypes/Grain_NNN` | each `/World/Grains/g_NNNN` references a prototype and inherits its kind and metadata |
| Maillage | `/World/Cloths/<piece>` | |
| Filaire | `/World/Cables/<cable>`, `/World/Sockets/<socket>` | |
| Quincaillerie | the root prim of each `assets/*` file | already sets `kind` |

**In place.** An asset is whole on its own: everything it binds or points to
(its render and physics materials, its joints' bodies) lies inside its root,
so that an asset referenced alone into another stage keeps its looks and its
friction. A file's `/World/Looks` holds nothing an asset needs.

Every asset root also carries `assetInfo`:

| Key | Value |
|---|---|
| `name` | the asset's name, as in the pack's table |
| `identifier` | the path of the file that defines the asset |
| `version` | the generator's version |

## 5. Ground truth: the `primvaria:` namespace

**In place.** Every asset root carries these attributes, with the same names and
types in every generator, and no other prim carries a `primvaria:*`
attribute:

| Attribute | Type | Value |
|---|---|---|
| `primvaria:contract` | string | version of this document the file follows (`"0"`) |
| `primvaria:generator` | token | `granulaire`, `maillage`, `filaire` or `quincaillerie` |
| `primvaria:version` | string | version of the generator that wrote the file |
| `primvaria:preset` | string | key of the preset or catalogue entry the asset was drawn from (`beach_sand`, `ISO4017_M8x30`) |
| `primvaria:seed` | int | seed of the run that drew the asset: with the asset's name and the same generator version, it reproduces it. `0` for an asset that is not drawn (Filaire's sockets, a Quincaillerie part written on its own) |

Generator-specific attributes keep their own namespace (`granulaire:*`,
`maillage:*`, `filaire:*`, `quincaillerie:*`) and never repeat the attributes
above or the drawn values of section 6: a generator's own preset, seed,
version or variation metadata is not written.

`primvaria:variation:*` holds what was drawn for the asset (section 6).

`primvaria:measured:<name>` holds what was measured on the asset once
generated, with the value types and the naming of the drawn values
(`snake_case`, the unit as a suffix):

| Generator | Measured |
|---|---|
| Granulaire | `mass_kg`, `mass_<state>_kg`, `volume_m3`, `area_m2`, the three axes, `elongation`, `flatness`, `sphericity`, `convexity`, `angularity_deg` |
| Maillage | `mass_kg`, `area_m2`, `perimeter_m`, `vertices`, `faces`, `edge_mean_mm`, `edge_cv`, `min_angle_deg`, `min_angle_p05_deg` |
| Filaire | `cable_mass_kg`, `end_a_mass_kg`, `end_b_mass_kg`, bending, torsional and axial stiffness, `segments`, `segment_length_m` |
| Quincaillerie | `mass_kg`, `colliders` |

### Semantic labels

Every asset root also says what it is with OpenUSD's own semantic labels,
the multiple-apply schema `UsdSemantics.LabelsAPI`, which renderers turn
into segmentation masks. They are not in the `primvaria:` namespace: any tool
that knows OpenUSD reads them.

| Attribute | Type | Value |
|---|---|---|
| `semantics:labels:class` | token[] | the classes of the asset, from the kind of object to the preset; at least one, each a single word |
| `semantics:labels:instance` | token[] | one label, the name of the asset's prim |

| Generator | Classes |
|---|---|
| Granulaire | `grain`, the preset (`crushed_gravel`) |
| Maillage | `cloth`, the preset (`tea_towel`) |
| Filaire | `cable`, the preset (`usb_c`); a socket: `socket`, its connector family (`rj45`) |
| Quincaillerie | `screw`, `nut`, `washer`, `cell` or `holder`, then the catalogue entry (`ISO4017_M8x30`) |

An asset that references another (a Granulaire grain and its prototype, a
part placed in a Quincaillerie scene) takes its classes from it and states
its own instance label. Labels are inherited down the hierarchy, so every
mesh of an asset carries them.

Every `Material` also says what it is made of, in a third taxonomy:
`semantics:labels:material`, one single word (`steel`, `cotton`, `pvc`, the
grains' preset). Optional in version 0 of the contract, so a file without it
still conforms; the four generators write it on every material, and their
tests require it. What each writes:

| Generator | Material labels |
|---|---|
| Granulaire | the preset (`rice`) |
| Maillage | the fabric (`linen`) |
| Filaire | the jacket's compound (`pvc`) for its physics material, `plastic`, `clear_plastic` or `metal` for the looks of plugs and sockets |
| Quincaillerie | the library material's substance (`steel`, `stainless_steel`, `brass`, `nickel`, `abs`, `pet`) |

## 6. Variation model

**In place.** The reference implementation is Quincaillerie's `variation.py`; the
four generators follow the same rules.

**Aspects.** A generator varies its assets along a fixed list of aspects,
each of which can be switched off:

| Generator | Aspects |
|---|---|
| Granulaire | `size`, `shape`, `roundness`, `mineralogy`, `orientation`, `moisture` |
| Maillage | `size`, `cut`, `corners`, `fabric`, `color` |
| Filaire | `length`, `layout`, `ends`, `color`, `stiffness`, `density` |
| Quincaillerie | `tolerance`, `defect`, `wear`, `physics` |

**Rules.**

1. *Reproducible.* The same generator version, preset, seed and options give
   the same assets.
2. *Independent aspects.* Switching an aspect off leaves every value drawn
   for the other aspects unchanged, so two runs with the same seed differ by
   that aspect alone. A generator gets there with one random stream per
   aspect, or by always drawing and then overriding.
3. *Nominal when off.* An aspect that is switched off takes its nominal value
   (the middle of its range, the first of its list), and that value is still
   recorded.
4. *Recorded.* Every drawn value is written on the asset root and in the
   pack's table, under the same name.

**Recording.**

| Attribute | Type | Value |
|---|---|---|
| `primvaria:variation:aspects` | string[] | the aspects that were switched on for the run; empty for an asset that is not drawn |
| `primvaria:variation:<name>` | bool, int, double, string, double[] or string[] | one drawn value |

Names are lowercase `snake_case` with the unit as a suffix when the value has
one (`diameter_m`, `clearance_mm`, `cut_skew_deg`, `youngs_modulus_pa`). The
pack's table has the same values in columns named `variation:<name>`. In
Granulaire the values are written on the prototype and inherited by the
grains; a grain adds its own drawn `moisture` state.

Each generator tests rules 1 to 3; the conformance check requires
`primvaria:variation:aspects` on every asset root and checks the names.

## 7. Variant sets

In place, with the names used today:

| Variant set | Generator | Variants |
|---|---|---|
| `moisture` | Granulaire | `dry`, `damp`, `wet`, `saturated` |
| `finish` | Quincaillerie | one per library finish, plus `as_generated`, the instance's worn look; on a holder, one per plastic colour |
| `end_a`, `end_b` | Filaire | one variant per end the cable can carry |

**In place**, rules for any new variant set:

- names are lowercase `snake_case`, the set's and its variants';
- a name means the same thing in every generator: `finish` is always a
  surface state, `moisture` always a water content. The table above is the
  list: a generator writes only the sets it gives that generator, so a new
  set, or one a second generator takes up, is added here first;
- a default selection is always authored;
- a variant never changes the asset's identity (section 5): its
  `assetInfo`, its `primvaria:*` identity attributes and its semantic labels
  are the same whichever variant is selected; only its state changes.

**Not in v1:** `state` for Maillage (`flat`, `draped`, `crumpled`, `folded`).

## 8. MateFrame

In place in Filaire and Quincaillerie: anything that connects (plug and
socket, screw and nut, cell and holder) carries an `Xform` named `MateFrame`,
or `MateFrame_<feature>` when a part has several (`MateFrame_thread`,
`MateFrame_drive`).

- Its origin is on the mating plane, where the two parts meet: a
  receptacle's front face, a nut's face against the screw head, the mouth
  of a socket over a hex, the face a terminal presses on, a holder's bed.
- **+Z is the insertion or screwing direction**: the part that goes in
  moves along +Z, and when mated reaches its insertion depth past the plane
  (none for a part that rests or presses on a face).
- Two parts mate when their MateFrames coincide, within the clearance.

The attributes that describe the mate (role, gender, insertion depth,
clearance, keying) are generator-specific today (`filaire:role`,
`filaire:insertionDepth`, …). **Not in v1:** common `primvaria:mate:*`
attributes.

## 9. Engines

Every file is plain OpenUSD: `UsdGeom`, `UsdShade` with `UsdPreviewSurface`,
and the standard `UsdPhysics` schemas. It is what the OpenUSD validators,
Blender and the MuJoCo checks read, and it is complete on its own.

What only one engine reads is not in the file. It is an **engine layer**
beside it:

- named `<file stem>_<engine>.usda` (or `.usdc` when it holds large meshes);
- its only sublayer is the file, so opening the layer gives the file plus the
  engine's data, and the file alone never depends on it;
- it adds opinions to what the file defines. It defines prims of its own only
  where the engine needs geometry the file does not have (a simulation mesh,
  an engine material);
- an opinion on something that exists in one variant only is written inside
  that variant.

| Layer | Holds | Written by |
|---|---|---|
| `*_physx` | what PhysX cannot guess from the file: convex hulls with their points in millimetres, under a scale of 0.001 (in metres PhysX deforms them), and at most 64; solver iterations and contact offsets (`PhysxRigidBodyAPI`, `PhysxArticulationAPI`, `PhysxCollisionAPI`); an armature on joints with a spring (`PhysxJointAxisAPI`), the angles a cable starts from (`PhysicsJointStateAPI`), an articulation root over a battery holder | Filaire and Quincaillerie, for every file with physics; Granulaire, the hulls; a scene's layer references the layers of its parts |
| `*_omniphysics` | OmniPhysics deformable bodies: schemas, simulation mesh, deformable material | Maillage (surface deformables, every piece) and Granulaire (volume deformables, packing peanuts and cherry tomatoes: rigid bodies in the file) |
| `*_newton` | what Newton cannot guess from the file: `newton:contactGap` on colliders, and how hard contacts are to its MuJoCo solver (`mjc:solref`, `mjc:solimp`); limits on joint axes the file leaves free, armature and damping on joints with a spring, the angles a cable starts from, an articulation root over joints outside one; cloth in the AOUSD proposal's deformable schemas (`Physics*Deformable*`) | all four generators, for every file with physics; a scene's layer references the layers of its parts |

MaterialX is not an engine layer: Quincaillerie's material library offers it
beside `UsdPreviewSurface`, in the same file.

**In place**, rules:

- a file holds no schema or attribute of an engine (`Physx*`, `OmniPhysics*`,
  `Newton*`, `physx*:`, `omniphysics:`, `newton:`, `mjc:`), nor what one engine's layer
  adds for it;
- a file is valid and passes its generator's checks without its layers;
- a generator says in its own namespace what an engine must know and cannot
  guess (for example `quincaillerie:contactOffset`, the distance from which a
  threaded part needs contacts), and the engine layer copies it.

A composed stage (`primvaria compose`) follows the same rule: it is plain
UsdPhysics, and beside it one layer per engine its assets have layers for,
`<stage>_<engine>.usda`, whose only sublayer is the stage and which references,
on each placed asset, the asset's root in its own engine layer.

Each generator checks the structure of its layers (`python -m
<generator>.physx`, `python -m <generator>.omniphysics`, `python -m
<generator>.newton`), and `generate --engines` chooses which it writes
(`physx`, `omniphysics`, `newton`, comma-separated, or `none`; by default all).
In Primvaria's CI, on CPU, the Newton layers are opened in Newton
(`scripts/newton_check.py`) and in Isaac Lab, and the PhysX layers run in the
open-source PhysX SDK (`scripts/physx_check.py`). The OmniPhysics layers have
not been simulated: PhysX runs deformable bodies on a GPU only.

**Packages.** On request (`generate --usdz`), a generator also writes each file
at the top of its pack as one `.usdz` (`primvaria_contract.usdz`): the file as
the package's root layer, what it references inside, and its engine layers at
the same place, each still holding the file as its only sublayer
(`<file>.usdz[<file>_newton.usda]`). A package is a copy of what is already
in the pack: the pack's tables (section 10) list the OpenUSD files, not their
packages.

## 10. Pack files

**In place.** Every pack has the same two files, written by the same module
(`primvaria_contract.pack`, as `<generator>.pack`) in the four generators.

`instances.csv` has one row per asset, read back from the OpenUSD files, so
the table and the files cannot disagree. An asset is listed from the file
that defines it; a scene or a layer that only references it does not list it
again. Columns, in this order:

| Columns | Content |
|---|---|
| `name`, `file`, `prim` | the asset root's name, its file (relative to the pack) and its path |
| `generator`, `version`, `preset`, `seed` | the identity of section 5 |
| `aspects` | the aspects that were switched on, separated by spaces |
| `classes` | the asset's semantic classes (section 5), separated by spaces |
| `variation:<name>` | every drawn value (section 6) |
| `measured:<name>` | every measured value (section 5) |
| the generator's own | Granulaire: `prototype`, `x_m`, `y_m`, `z_m`; Filaire: `jacket`; Quincaillerie: `kind`, `size`, `format`, `length_mm`, `family` |

Lists are separated by spaces, booleans are `true` and `false`, and a cell is
empty where an asset has no such value.

`manifest.json` says what the pack is: `contract`, `generator`, `version`,
`pack` (the preset or the set), `seed`, `aspects`, `assets` (the number of
rows), `classes` (the semantic classes of its assets, sorted), `table`,
`files` (the pack's OpenUSD files) and `summary`, the generator's own
statistics.

A generator may write other files beside them (Granulaire's
`prototype_metrics.csv`, textures, previews, engine exports), and four folders
that are not a part of the pack: `simready/`, its assets in NVIDIA's layout,
and `sim_test/`, `blender_test/` and `drop_test/`, what its tests wrote. The
table, the manifest and the check leave them out.

## 11. Conformance

| Check | Status |
|---|---|
| Every OpenUSD `UsdValidation` validator, on every file and every variant, in each generator's CI | in place |
| The shared ground and physics scene (section 3), by `primvaria_contract.ground` | in place |
| Sections 2, 4 (an asset whole on its own included), 5, 9 and the recording of section 6, by `python -m <generator>.conformance` in each generator's CI (on every preset before a release, on a sample on each commit), by `tests/test_contract.py` on each generator's files, and by primvaria-contract's own tests on stages written by hand | in place |
| Section 10: the same command checks every pack it finds, the table must say what the files say; `tests/test_pack.py` | in place |
| The code of the contract is written once, in the package `primvaria-contract` (folder `contract/` of this repository), on which the four generators depend; their `contract.py`, `pack.py`, `ground.py`, `conformance.py` and `validate.py` only bind it to the generator's name and version, and are byte-identical in the four: `scripts/check_shared_files.py` in this repository fails when one differs, in CI and weekly. The tests of each generator's files are written once too, in `primvaria_contract.testing`: the generators' `tests/test_contract.py`, `tests/test_pack.py` and `tests/test_golden.py` import them | in place |
| Section 6, rule 1 (same version, preset, seed and options, same values) on every Python and platform of the CI, by `tests/test_golden.py` against stored references | in place |
| Section 6, rules 2 and 3, by each generator's own variation tests | in place |
| Composition: a grain, a cloth piece, a cable and a screw with its nut, each referenced alone from its generator's file onto one shared ground, conform, pass the validators, keep their materials and labels, rest on the ground without starting in it (section 3; Quincaillerie's own `tests/test_usd.py` for every part), and the rigid ones settle in MuJoCo with their own friction; by `tests/test_composition.py` in this repository, against the generators' main branches. The cable and the cloth are not given to MuJoCo there: no converter reads both from one stage yet | in place |
| Section 7 (names, the list of sets per generator, a default selection, no variant changing the identity, each variant selected in turn) and section 8's naming (an `Xform` named `MateFrame` or `MateFrame_<feature>`, inside an asset, in every variant; no `primvaria:mate:*`), by the same command and `tests/test_contract.py` | in place |
| Section 8's placement (origin on the mating plane, +Z the insertion direction, parts mated when their frames coincide), measured on the parts' own geometry by `tests/test_mate_frames.py` in Filaire (every connector) and Quincaillerie (thread, drive, terminals, seat) | in place |

## 12. Versioning

The contract has one integer version, written in `primvaria:contract`. A file
states the version it follows; a generator release states it in its
changelog.

**What raises the version** (a breaking change): anything that can make a
file that conformed stop conforming, or make a reader that worked stop
working:

- renaming or removing an attribute, a variant set, a variant, a prim name
  that this document fixes, or a pack column;
- changing an attribute's type, unit or meaning;
- making an optional rule required, or a rule stricter;
- moving data between the file and an engine layer (section 9).

**What does not raise it** (recorded here and in the changelogs):

- a new optional attribute, variant set or engine layer;
- a new variant in an existing set, when the default selection stays the same;
- a new pack column after the existing ones;
- a clarification that changes no file.

**Deprecation.** A renamed attribute or column is written under both names
for at least one release of each generator, marked *deprecated* in this
document and in the changelogs, and the old name is removed only with the
next version of the contract. A removed rule is marked *deprecated* the same
way before it goes.

**Values.** The contract fixes what a file holds, not the values a generator
draws. Those follow the generator's own version (section 6, rule 1): the
same generator version, preset, seed and options give the same file. Before
1.0, a release that changes the drawn or measured values of an existing
preset and seed lists them in its changelog under *Changed values*. From 1.0
on, such a change is a breaking change of that generator and raises its major
version; see [docs/stability.md](stability.md).

## 13. OpenUSD Core Specification

The Alliance for OpenUSD ratified the OpenUSD Core Specification 1.0 in
December 2025 ([official page](https://aousd.org/usd-core-specification)).
It fixes the base that every OpenUSD reader must handle the same way: the
text grammar and data types, how layers, specs, paths and metadata are
organised, composition, how a stage is populated and its values resolved,
the `.usda`, `.usdc` and `.usdz` formats, and a rubric for checking an
implementation. It is written for tools that read and write OpenUSD, not for
files: no file is certified against it. This section says what a Primvaria
file asks of a reader at that level, and what it asks beyond it.

**From the core, the files use:**

| Feature | Where |
|---|---|
| `.usdc` for the main files and the OmniPhysics layers, `.usda` for the other engine layers and Quincaillerie's standalone assets | every pack |
| Layer metadata: `metersPerUnit`, `upAxis`, `kilogramsPerUnit`, `defaultPrim` | section 2 |
| Sublayers: an engine layer has the file it extends as its only sublayer | section 9 |
| References: assemblies and scenes that place parts written once | Filaire, Quincaillerie, `primvaria compose` |
| Variant sets, with a default selection | section 7 |
| Prim metadata: `kind`, `assetInfo`, `customData`, and the list of applied API schemas | section 4 |
| Attributes and relationships with a single default value | everywhere |

**They do not use** payloads, inherits, specializes, value clips, time
samples, animation splines, relocates or variable expressions. A reader that
implements the core with sublayers, references and variant sets reads every
file. A future rule that needs one of these is a contract change (section 12).

**Beyond the core.** Core Spec 1.0 says how a stage is built, not what its
prims mean: that is left to domain specifications, of which physics and
materials are still being written by the Alliance. Until they are, the
meaning comes from the schemas that ship with OpenUSD itself:

- in every file: `UsdGeom` (meshes, simple shapes, transforms, subsets),
  `UsdShade` with `UsdPreviewSurface`, `UsdPhysics` (scene, rigid bodies,
  colliders, masses, materials, joints, drives, limits, articulations) and
  `UsdSemantics` (`LabelsAPI`, section 5);
- the `primvaria:` attributes and each generator's own are plain attributes
  that need no schema (section 5);
- engine-specific schemas and attributes (PhysX, Newton, OmniPhysics) only in
  the engine layers beside a file, never in the file (section 9).

Every file and variant passes OpenUSD's own validators (section 11). The
Alliance's sample implementations and compliance tests check tools, so they
are not run here.
