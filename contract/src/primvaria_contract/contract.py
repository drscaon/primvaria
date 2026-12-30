"""The Primvaria OpenUSD contract, version 1: what every generator of the suite writes alike.

Shared by the four generators (Granulaire, Maillage, Filaire, Quincaillerie), each of which
binds it to its own name and version in its ``<generator>.contract`` module; the contract
itself is https://github.com/drscaon/primvaria/blob/main/docs/contract.md.

Writing. Every asset root (one generated instance or prototype) is a model of kind
``component`` with ``assetInfo`` (name, identifier, version) and the ``primvaria:*``
attributes: contract, generator, version, preset, seed. The prims above it are group
models (``/World`` an assembly), so tools find, list and instance assets without knowing
the generator::

    set_group(world, assembly=True)
    set_group(scope)
    write_identity(prim, name="Grain_000", preset="beach_sand", seed=1, identifier="./file.usdc",
                   generator="granulaire", version="1.0.0")

It also carries what was drawn for it, the ground truth of the variation: the aspects that
were switched on and every drawn value, under ``primvaria:variation:*``::

    write_variation(prim, aspects=("size", "shape"), values={"diameter_m": 0.0041, "facets": 14})

and what was measured on it once generated, under ``primvaria:measured:*``::

    write_measured(prim, {"mass_kg": 9.1e-5, "sphericity": 0.82})

It says what it is with OpenUSD's own semantic labels (``UsdSemantics.LabelsAPI``), which
renderers turn into segmentation masks: its classes, from the kind of object to the preset,
and its instance, the asset's name::

    write_labels(prim, classes=("grain", "beach_sand"))

Checking. ``conformance(stage)`` lists how a stage departs from sections 2, 4, 5, 7 and 8 of
the contract (empty: it conforms); given a generator and its version, it also checks that the
assets name them (the generator's own files). ``python -m <generator>.conformance`` runs it
on files.
"""

from __future__ import annotations

import re
from pathlib import Path

from pxr import Kind, Sdf, Usd, UsdGeom, UsdPhysics, UsdSemantics, UsdShade

__all__ = [  # what <generator>.contract gives, as before
    "CONTRACT",
    "GENERATORS",
    "NAMESPACE",
    "ENGINE_LAYERS",
    "ENGINE_SCHEMAS",
    "ENGINES",
    "SUFFIXES",
    "SIMREADY_FOLDER",
    "TEST_FOLDERS",
    "IDENTITY",
    "ASSET_INFO",
    "LABELS",
    "LABEL",
    "VARIATION",
    "ASPECTS",
    "MEASURED",
    "VALUE_NAME",
    "MATE_FRAME",
    "MATE",
    "VARIANT_SETS",
    "set_group",
    "write_identity",
    "write_labels",
    "write_material_label",
    "label_materials",
    "unlabelled_materials",
    "MATERIAL_LABEL",
    "labels",
    "write_variation",
    "write_measured",
    "variation",
    "measured",
    "asset_roots",
    "conformance",
    "engine_list",
    "is_engine_layer",
    "engine_data",
    "check",
    "in_pack",
    "usd_files",
]


CONTRACT = "1"
GENERATORS = ("granulaire", "maillage", "filaire", "quincaillerie")
NAMESPACE = "primvaria"
# Engine layers (contract, section 9): what only one engine reads lies in <file stem><suffix>,
# a layer over the file, never in the file.
ENGINE_LAYERS = ("_physx", "_omniphysics", "_newton")
ENGINE_SCHEMAS = ("Physx", "OmniPhysics", "Newton", "Mjc")
ENGINES = tuple(s.removeprefix("_") for s in ENGINE_LAYERS)  # the values of generate --engines
SUFFIXES = (".usd", ".usda", ".usdc")
# Folders beside a pack's files that are not a part of it: where --simready copies its assets in
# NVIDIA's layout, whose rules they follow, which its own validator checks; and where the generators'
# tests write what they simulated (scenes, draped copies, reports).
SIMREADY_FOLDER = "simready"
TEST_FOLDERS = ("sim_test", "blender_test", "drop_test")

# attribute -> (value type, Python type of the value read back)
IDENTITY = {
    "contract": (Sdf.ValueTypeNames.String, str),
    "generator": (Sdf.ValueTypeNames.Token, str),
    "version": (Sdf.ValueTypeNames.String, str),
    "preset": (Sdf.ValueTypeNames.String, str),
    "seed": (Sdf.ValueTypeNames.Int, int),
}
ASSET_INFO = ("name", "identifier", "version")
LABELS = ("class", "instance")  # taxonomies of the semantic labels (semantics:labels:<taxonomy>)
MATERIAL_LABEL = "material"  # taxonomy of the label every Material carries: what it is made of
LABEL = re.compile(r"[A-Za-z0-9_.-]+")  # one word: a table lists the labels of an asset in one cell
VARIATION = f"{NAMESPACE}:variation"
ASPECTS = f"{VARIATION}:aspects"
MEASURED = f"{NAMESPACE}:measured"
VALUE_NAME = re.compile(r"[a-z][a-z0-9_]*")  # snake_case, the unit as a suffix: clearance_mm
# section 8: what connects carries an Xform MateFrame, or MateFrame_<feature> when it has several
MATE_FRAME = re.compile(r"MateFrame(_[a-z][a-z0-9_]*)?")
MATE = f"{NAMESPACE}:mate:"  # common mate attributes: not in the contract yet
# section 7: each variant set, what it means and who uses it; a name means the same in every generator
VARIANT_SETS = {
    "moisture": ("granulaire",),  # a water content: dry, damp, wet, saturated
    "finish": ("quincaillerie",),  # a surface state: a library finish, or the instance's worn look
    "end_a": ("filaire",),  # what one end of a cable carries
    "end_b": ("filaire",),
}


def set_group(prim, assembly: bool = False) -> None:
    """Make ``prim`` a group model, so the assets under it form a valid model hierarchy."""
    Usd.ModelAPI(prim).SetKind(Kind.Tokens.assembly if assembly else Kind.Tokens.group)


def write_identity(
    prim, name: str, preset: str, seed: int, identifier: str, *, generator: str, version: str
) -> None:
    """Mark ``prim`` as an asset root: kind, assetInfo and the primvaria:* attributes.

    identifier: path of the file that defines the asset, relative to the file being written
    (``./granulaire_beach_sand.usdc``). generator, version: the generator writing it."""
    model = Usd.ModelAPI(prim)
    model.SetKind(Kind.Tokens.component)
    model.SetAssetName(name)
    model.SetAssetIdentifier(Sdf.AssetPath(identifier))
    model.SetAssetVersion(version)
    values = {
        "contract": CONTRACT,
        "generator": generator,
        "version": version,
        "preset": str(preset),
        "seed": int(seed),
    }
    for key, (type_name, _) in IDENTITY.items():
        prim.CreateAttribute(f"{NAMESPACE}:{key}", type_name).Set(values[key])


def write_labels(prim, classes, instance: str | None = None) -> None:
    """Write the semantic labels of the asset in ``prim``: ``semantics:labels:class``, from the
    kind of object to the preset (("grain", "beach_sand")), and ``semantics:labels:instance``,
    the asset's name unless given."""
    classes = [str(c) for c in classes]
    if not classes or not all(LABEL.fullmatch(c) for c in classes):
        raise ValueError(f"class labels must be names without spaces, at least one: {classes!r}")
    UsdSemantics.LabelsAPI.Apply(prim, "class").CreateLabelsAttr(classes)
    UsdSemantics.LabelsAPI.Apply(prim, "instance").CreateLabelsAttr([instance or prim.GetName()])


def labels(prim, taxonomy: str = "class") -> list[str]:
    """The semantic labels of ``prim`` in a taxonomy ("class" or "instance"), as written on it or
    on what it references."""
    attr = prim.GetAttribute(f"semantics:labels:{taxonomy}")
    return [str(v) for v in (attr.Get() or [])] if attr else []


def write_material_label(material, label: str) -> None:
    """Write ``semantics:labels:material`` on a Material prim (UsdShade.Material or its prim):
    one word for what it is made of ("steel", "cotton", "pvc", "basmati_rice")."""
    prim = material.GetPrim() if hasattr(material, "GetPrim") else material
    if not LABEL.fullmatch(str(label)):
        raise ValueError(f"a material label must be one name without spaces: {label!r}")
    UsdSemantics.LabelsAPI.Apply(prim, MATERIAL_LABEL).CreateLabelsAttr([str(label)])


def label_materials(stage, label: str) -> int:
    """Give ``label`` to every Material that the stage's edit target defines and that has no
    material label yet (a generator whose materials are all of one kind, such as the grains of a
    preset): class prims included, the copies that reference them left alone. The count labelled."""
    layer = stage.GetEditTarget().GetLayer()
    found = []
    for prim in Usd.PrimRange.Stage(stage, Usd.PrimAllPrimsPredicate):
        spec = layer.GetPrimAtPath(prim.GetPath())
        defined = spec is not None and spec.specifier in (Sdf.SpecifierDef, Sdf.SpecifierClass)
        if defined and prim.IsA(UsdShade.Material) and not labels(prim, MATERIAL_LABEL):
            found.append(prim)
    for prim in found:
        write_material_label(prim, label)
    return len(found)


def unlabelled_materials(stage) -> list[str]:
    """Paths of the Materials with no material label (section 5). Optional in contract 1, so not
    a conformance problem: the generators' own tests require it of their files."""
    return [
        str(prim.GetPath())
        for prim in stage.Traverse()
        if prim.IsA(UsdShade.Material) and not labels(prim, MATERIAL_LABEL)
    ]


def _label_problems(prim) -> list[str]:
    where, problems = str(prim.GetPath()), []
    if not labels(prim, "class"):
        problems.append(f"{where}: no class label (semantics:labels:class)")
    if labels(prim, "instance") != [prim.GetName()]:
        problems.append(f"{where}: its instance label (semantics:labels:instance) is not its name")
    return problems


def _write_values(prim, namespace: str, values: dict) -> None:
    types = Sdf.ValueTypeNames
    for name, value in values.items():
        if value is None:
            continue
        if not VALUE_NAME.fullmatch(name):
            raise ValueError(f"{namespace} name {name!r} is not snake_case")
        if hasattr(value, "tolist"):  # numpy scalars and arrays
            value = value.tolist()
        if isinstance(value, bool):
            type_name = types.Bool
        elif isinstance(value, int):
            type_name = types.Int
        elif isinstance(value, float):
            type_name = types.Double
        elif isinstance(value, str):
            type_name = types.String
        elif all(isinstance(x, str) for x in value):
            type_name, value = types.StringArray, list(value)
        else:
            type_name, value = types.DoubleArray, [float(x) for x in value]
        prim.CreateAttribute(f"{namespace}:{name}", type_name).Set(value)


def _read_values(prim, namespace: str) -> dict:
    out = {}
    for attr in prim.GetAuthoredPropertiesInNamespace(namespace):
        value = attr.Get()
        if hasattr(value, "__len__") and not isinstance(value, str):
            value = list(value)
        out[attr.GetName()[len(namespace) + 1 :]] = value
    return out


def write_variation(prim, aspects, values: dict) -> None:
    """Write what was drawn for the asset in ``prim``: ``primvaria:variation:aspects``, the
    aspects that were switched on, and one ``primvaria:variation:<name>`` per drawn value.

    values: {name: bool, int, float, str, or a sequence of numbers or of strings}; names are
    snake_case with the unit as a suffix (``diameter_m``); a value of None is left out."""
    prim.CreateAttribute(ASPECTS, Sdf.ValueTypeNames.StringArray).Set([str(a) for a in aspects])
    _write_values(prim, VARIATION, values)


def write_measured(prim, values: dict) -> None:
    """Write what was measured on the generated asset in ``prim``, one
    ``primvaria:measured:<name>`` per value (same value types and names as ``write_variation``)."""
    _write_values(prim, MEASURED, values)


def variation(prim) -> dict:
    """What was drawn for the asset in ``prim``: {"aspects": [...], name: value, ...}."""
    return _read_values(prim, VARIATION)


def measured(prim) -> dict:
    """What was measured on the asset in ``prim``: {name: value, ...}."""
    return _read_values(prim, MEASURED)


def _variation_problems(prim) -> list[str]:
    where, problems = str(prim.GetPath()), []
    aspects = prim.GetAttribute(ASPECTS)
    if not aspects or not aspects.HasAuthoredValue():
        problems.append(f"{where}: no {ASPECTS}")
    elif aspects.GetTypeName() != Sdf.ValueTypeNames.StringArray:
        problems.append(f"{where}: {ASPECTS} is {aspects.GetTypeName()}, not string[]")
    for namespace in (VARIATION, MEASURED):
        for attr in prim.GetAuthoredPropertiesInNamespace(namespace):
            if not VALUE_NAME.fullmatch(attr.GetName()[len(namespace) + 1 :]):
                problems.append(f"{where}: {attr.GetName()} is not snake_case")
    return problems


def asset_roots(stage) -> list:
    """The asset roots of a stage: its prims of kind component."""
    return [p for p in stage.Traverse() if Usd.ModelAPI(p).GetKind() == Kind.Tokens.component]


def _identity_problems(prim, generator: str | None, version: str | None) -> list[str]:
    where, problems = str(prim.GetPath()), []
    info = Usd.ModelAPI(prim).GetAssetInfo()
    for key in ASSET_INFO:
        value = info.get(key)
        if not (value.path if isinstance(value, Sdf.AssetPath) else value):
            problems.append(f"{where}: no assetInfo {key}")
    values = {}
    for key, (type_name, py_type) in IDENTITY.items():
        attr = prim.GetAttribute(f"{NAMESPACE}:{key}")
        value = attr.Get() if attr else None
        if value is None or (py_type is str and not value):
            problems.append(f"{where}: no {NAMESPACE}:{key}")
        elif attr.GetTypeName() != type_name:
            problems.append(f"{where}: {NAMESPACE}:{key} is {attr.GetTypeName()}, not {type_name}")
        else:
            values[key] = value
    if values.get("contract", CONTRACT) != CONTRACT:
        found = values["contract"]
        beta = " (from a beta of its generator: generate it again)" if found == "0" else ""
        problems.append(f"{where}: {NAMESPACE}:contract is {found!r}, not {CONTRACT!r}{beta}")
    written = values.get("generator")  # the asset's; generator: the one that wrote the stage
    if written is not None and written not in GENERATORS:
        problems.append(f"{where}: unknown {NAMESPACE}:generator {written!r}")
    if generator is not None and written in GENERATORS and written != generator:
        problems.append(f"{where}: {NAMESPACE}:generator is {written!r}, not {generator!r}")
    if generator is not None and written == generator and values.get("version", version) != version:
        problems.append(f"{where}: {NAMESPACE}:version is {values['version']!r}, not {version!r}")
    return problems


def _identities(stage) -> dict:
    """What identifies each asset of a stage (section 5): its kind, assetInfo, identity attributes
    and semantic labels, by path."""
    found = {}
    for prim in asset_roots(stage):
        info = Usd.ModelAPI(prim).GetAssetInfo()
        attrs = (prim.GetAttribute(f"{NAMESPACE}:{key}") for key in IDENTITY)
        found[str(prim.GetPath())] = (
            tuple(str(info.get(key)) for key in ASSET_INFO),
            tuple(a.Get() if a else None for a in attrs),
            tuple(tuple(labels(prim, taxonomy)) for taxonomy in LABELS),
        )
    return found


def _containment_problems(stage) -> list[str]:
    """Section 4: an asset is whole on its own. What it binds or points to (materials, physics
    materials, joint bodies) lies inside its root, so that an asset referenced alone into another
    stage keeps its looks and its friction."""
    problems = []
    for root in asset_roots(stage):
        inside = root.GetPath()
        for prim in Usd.PrimRange(root):
            targets = [(r.GetName(), t) for r in prim.GetRelationships() for t in r.GetTargets()]
            targets += [(a.GetName(), c) for a in prim.GetAttributes() for c in a.GetConnections()]
            for name, target in targets:
                if not target.HasPrefix(inside):
                    problems.append(f"{prim.GetPath()}: {name} points outside its asset, to {target}")
                    break
            else:
                continue
            break  # one problem per asset says enough
    return problems


def _mate_frame_problems(stage) -> list[str]:
    problems = []
    for prim in stage.Traverse():
        where, name = str(prim.GetPath()), prim.GetName()
        if any(a.GetName().startswith(MATE) for a in prim.GetAuthoredAttributes()):
            problems.append(f"{where}: {MATE}* attributes are not in the contract")
        if not name.startswith("MateFrame"):
            continue
        if not MATE_FRAME.fullmatch(name):
            problems.append(f"{where}: not named MateFrame or MateFrame_<feature>")
        elif prim.GetTypeName() != "Xform":
            problems.append(f"{where}: a MateFrame is an Xform, not {prim.GetTypeName() or 'typeless'}")
        elif not any(Usd.ModelAPI(p).GetKind() == Kind.Tokens.component for p in _ancestors(prim)):
            problems.append(f"{where}: a MateFrame outside an asset root (a prim of kind component)")
    return problems


def _generator_of(prim):
    """The generator of the asset a prim is in, or None."""
    for p in (prim, *_ancestors(prim)):
        if Usd.ModelAPI(p).GetKind() == Kind.Tokens.component:
            attr = p.GetAttribute(f"{NAMESPACE}:generator")
            return attr.Get() if attr else None
    return None


def _ancestors(prim):
    prim = prim.GetParent()
    while prim and not prim.IsPseudoRoot():
        yield prim
        prim = prim.GetParent()


def _variant_problems(stage) -> list[str]:
    """Section 7 (names in snake_case, a default selection, the asset's identity kept by every
    variant), and sections 4 and 8 inside the variants that are not selected."""
    problems, variants = [], {}
    for prim in stage.Traverse():
        sets = prim.GetVariantSets()
        for name in sets.GetNames():
            where, vset = f"{prim.GetPath()}: variant set {name}", sets.GetVariantSet(name)
            names = vset.GetVariantNames()
            if not VALUE_NAME.fullmatch(name):
                problems.append(f"{where}: its name is not lowercase snake_case")
            odd = [v for v in names if not VALUE_NAME.fullmatch(v)]
            if odd:
                problems.append(f"{where}: variant {odd[0]!r} is not lowercase snake_case")
            if vset.GetVariantSelection() not in names:
                problems.append(f"{where}: no default selection among its variants")
            generator = _generator_of(prim)
            if generator in GENERATORS and generator not in VARIANT_SETS.get(name, ()):
                problems.append(f"{where}: not in the contract's section 7 for {generator}")
            for v in names:
                variants.setdefault((name, v), []).append(prim.GetPath())
    if not variants:
        return problems
    # every variant is selected in turn on a stage of its own, so the stage checked is left as it is
    session = Sdf.Layer.CreateAnonymous()
    session.TransferContent(stage.GetSessionLayer())
    probe = Usd.Stage.Open(stage.GetRootLayer(), session)
    expected, seen = _identities(probe), set(problems)
    for (name, variant), paths in variants.items():
        specs = [Sdf.CreatePrimInLayer(session, path) for path in paths]
        before = [dict(spec.variantSelections) for spec in specs]
        with Sdf.ChangeBlock():
            for spec in specs:
                spec.variantSelections[name] = variant
        found = _identities(probe)
        changed = sorted(p for p in expected.keys() | found.keys() if expected.get(p) != found.get(p))
        if changed:
            problems.append(f"{changed[0]}: variant {variant} of {name} changes the asset's identity")
        for problem in _mate_frame_problems(probe) + _containment_problems(probe):
            if problem not in seen:
                seen.add(problem)
                problems.append(f"{problem} (variant {variant} of {name})")
        with Sdf.ChangeBlock():
            for spec, selections in zip(specs, before, strict=True):
                if name in selections:
                    spec.variantSelections[name] = selections[name]
                else:
                    del spec.variantSelections[name]
    return problems


def conformance(stage, generator: str | None = None, version: str | None = None) -> list[str]:
    """How a stage departs from the contract's stage, model hierarchy, identity, variation,
    variant set and MateFrame rules (empty: it conforms).

    generator, version: the stage was written by this generator, so the assets of the suite's
    generators in it must name it and this version. None: any generator of the suite."""
    problems = []
    if UsdGeom.GetStageMetersPerUnit(stage) != 1.0 or UsdGeom.GetStageUpAxis(stage) != UsdGeom.Tokens.z:
        problems.append("stage not in metres with Z up")
    if UsdPhysics.GetStageKilogramsPerUnit(stage) != 1.0:
        problems.append("stage not in kilograms")
    default = stage.GetDefaultPrim()
    if not default or not default.IsValid():
        problems.append("no default prim")

    roots = asset_roots(stage)
    if not roots and any(p.IsA(UsdGeom.Gprim) for p in stage.Traverse()):
        problems.append("geometry but no asset root (a prim of kind component)")
    for prim in roots:
        if not prim.IsModel():
            problems.append(f"{prim.GetPath()}: a prim above it is not a group model")
        problems += _identity_problems(prim, generator, version)
        problems += _variation_problems(prim)
        problems += _label_problems(prim)
    world = stage.GetPrimAtPath("/World")
    if roots and world and Usd.ModelAPI(world).GetKind() != Kind.Tokens.assembly:
        problems.append("/World is not of kind assembly")
    root_paths = {p.GetPath() for p in roots}
    for prim in stage.Traverse():
        if prim.GetPath() not in root_paths and prim.GetAuthoredPropertiesInNamespace(NAMESPACE):
            problems.append(f"{prim.GetPath()}: {NAMESPACE}:* attributes on a prim that is not an asset root")
    problems += _containment_problems(stage)
    problems += _mate_frame_problems(stage)
    problems += _variant_problems(stage)
    return problems


def engine_list(text: str) -> tuple[str, ...]:
    """The engines of a comma-separated list such as "physx,newton" ("none": no engine layer),
    as given to generate --engines; a generator writes the layers it has among them."""
    names = () if text.strip() == "none" else tuple(n.strip() for n in text.split(",") if n.strip())
    unknown = [n for n in names if n not in ENGINES]
    if unknown:
        raise ValueError(f"unknown engine {unknown[0]!r}: expected some of {', '.join(ENGINES)}, or none")
    return names


def is_engine_layer(path: str | Path) -> bool:
    """Whether a file is an engine layer, by its name: <file stem>_physx, _omniphysics, _newton."""
    return Path(path).stem.endswith(ENGINE_LAYERS)


def engine_data(stage) -> list[str]:
    """What a stage holds that only one engine reads, as 'path: name' lines: applied schemas
    (Physx*, OmniPhysics*, Newton*, Mjc*) and attributes (physx*:, omniphysics:, newton:, mjc:). Empty
    for a file."""
    found = []
    for prim in Usd.PrimRange.AllPrims(stage.GetPseudoRoot()):
        names = set()
        for spec in prim.GetPrimStack():  # as authored: these schemas are not registered here
            listed = spec.GetInfo("apiSchemas") if spec.HasInfo("apiSchemas") else None
            names.update(listed.GetAppliedItems() if listed else ())
        names = {n for n in names if n.startswith(ENGINE_SCHEMAS)}
        for attr in prim.GetAttributes():
            if attr.GetName().startswith(("physx", "newton:", "mjc:")) or "omniphysics:" in attr.GetName():
                names.add(attr.GetName())
        found += [f"{prim.GetPath()}: {name}" for name in sorted(names)]
    return found


def check(path: str | Path, generator: str | None = None, version: str | None = None) -> list[str]:
    """``conformance`` of a file, and the rule of engine layers: a file holds no engine data,
    and an engine layer lies over the file it is named after and over nothing else."""
    path = Path(path)
    stage = Usd.Stage.Open(str(path))
    problems = conformance(stage, generator, version)
    if not is_engine_layer(path):
        found = engine_data(stage)
        if found:
            problems.append(f"engine data in the file, where an engine layer belongs: {found[0]}")
        return problems
    stem = path.stem
    for suffix in ENGINE_LAYERS:
        stem = stem.removesuffix(suffix)
    below = [Path(p).name for p in stage.GetRootLayer().subLayerPaths]
    if len(below) != 1 or Path(below[0]).stem != stem or not (path.parent / below[0]).exists():
        problems.append(f"an engine layer must have the file it is named after as its only sublayer: {below}")
    return problems


def in_pack(path: Path) -> bool:
    """Whether a file, its path given from a pack's folder, or from a folder of packs, is a part of the
    pack: not in the folders of its SimReady copies and of its tests."""
    return not {SIMREADY_FOLDER, *TEST_FOLDERS} & set(path.parts)


def usd_files(paths) -> list[Path]:
    """The OpenUSD files among ``paths``, folders searched recursively, but for what lies beside a
    pack without being a part of it (``in_pack``)."""
    files = []
    for p in map(Path, paths):
        if not p.is_dir():
            files.append(p)
            continue
        files += sorted(f for f in p.rglob("*") if f.suffix in SUFFIXES and in_pack(f.relative_to(p)))
    return files
