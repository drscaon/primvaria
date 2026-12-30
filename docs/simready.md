# SimReady

[SimReady Foundation](https://nvidia.github.io/simready-foundation/) is NVIDIA's open
specification of what a simulation-ready OpenUSD asset holds, organised in profiles. Its
validator runs on CPU without Omniverse or Kit:

<!-- not run: path/to/file.usda is the reader's file; the block below checks one -->
```bash
pip install usd-core simready-validate simready-foundation-tier-core
simready-validate --profile Robotics-Prop --version 5.0.0 path/to/file.usda
```

The profile that fits the suite is **Robotics-Prop**, a rigid object a robot handles. The
same rules are behind Isaac Sim's own asset validation, so passing them says that Isaac Sim
will accept a file. They do not say that it simulates well: that is what
[PhysX on CPU](trials/physx-sdk-cpu.md) checks.

## The export: `generate --simready`

A pack is a scene: `/World` with a ground and many assets, its engine layers (`_physx`,
`_newton`, `_omniphysics`) beside the file (contract, section 9). The profile describes
something else, one prop per folder. So Granulaire, Filaire and Quincaillerie export, on
request, each distinct asset of the pack in the profile's layout, and leave the pack as it is:

```bash
pip install granulaire
granulaire generate --preset rice --count 5 --simready --author "Me" --license CC-BY-4.0
simready-validate --profile Robotics-Prop --version 5.0.0 output/rice/simready/g_0000/g_0000.usda
```

```
<out>/<preset>/simready/<asset>/
    <asset>.usda                         the asset alone, at the origin, UsdPhysics
    runnables/physics/physx.usda         its PhysX settings, brought in by the variant PhysX=Enabled
    <asset>.json                         author, licence, category, Wikidata code, mass, extents, date
    textures/                            the textures it uses
    .thumbs/256x256/<asset>.usda.png     a thumbnail, drawn on CPU
```

In Python: `primvaria.generate("granulaire", "rice", simready=True, author=..., license=...)`,
or `primvaria_contract.simready.export_pack(pack, ...)` on a pack already written.

- **Author and licence are yours to give**: the export refuses to run without them, and never
  writes the generator's name as the author. Primvaria's code is MIT; what you generate is yours.
- **The category** is one word for what the asset is and the matching Wikidata item, from each
  generator's table, checked by hand: granular material (`Q1155083`, sands `Q34679`),
  electrical cable (`Q188447`), screw (`Q11022`), threaded fastener for bolts (`Q7797167`),
  nut (`Q190977`), washer (`Q637321`), battery (`Q267298`), battery holder (`Q4869892`).
- **Measured, not invented**: mass and extents are read from the asset; an asset without an
  authored mass is refused.
- **Copies are one asset**: Granulaire's copies of a grain shape share every drawn value and
  are exported once. Filaire's sockets are fixtures of the scene, not props, and are left out.
- **PhysX settings are a variant.** What the pack's PhysX layer holds (solver iterations,
  contact offsets, armatures, the angles a cable starts from) comes with the asset, in the
  variant set `PhysX` that SimReady defines. The profile asks for `Disabled` by default, so
  **select `Enabled` in Isaac Sim and Isaac Lab** before simulating a cable or a battery holder:

  <!-- not run: one line or the other, for a script that has the asset -->
  ```python
  prim.GetVariantSet("PhysX").SetVariantSelection("Enabled")  # OpenUSD
  sim_utils.UsdFileCfg(usd_path="usb_c_000.usda", variants={"PhysX": "Enabled"})  # Isaac Lab
  ```

  Without it a thin cable flies apart in PhysX within a tenth of a second. The colliders need
  nothing: they are written in millimetres under a scale, the way PhysX keeps them
  ([why](trials/physx-sdk-cpu.md)).
- The Newton layer is not exported: SimReady's rules for Newton refuse the settings of its
  MuJoCo solver. For Isaac Lab with Newton, use [`primvaria split`](isaaclab.md).

Primvaria's CI exports a sample of every preset of the three generators this way and runs
NVIDIA's validator on each asset (`scripts/simready_check.py --export`); any asset that does
not pass, the profile's optional PhysX requirements included, fails the run.

## Maillage

Cloth is not a rigid prop, and SimReady has no profile for deformables yet: `maillage generate
--simready` is refused with that reason.

## The packs themselves

Checked on 1 December 2026 with simready-validate 2026.10.0 and Robotics-Prop 5.0.0, the
packs (not exported) meet the profile's content rules: every Material says what it is made of
(`semantics:labels:material`, contract, section 5), the shared ground is rendered with its own
material and labelled `ground`, assets carry their class and instance labels, the physics is
plain UsdPhysics. They do not meet its packaging rules (one file per folder, thumbnail,
metadata, forward direction, dependencies inside the folder), which is what the export is for.
`python scripts/simready_check.py packs` reports on them.
