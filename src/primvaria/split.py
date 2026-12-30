"""``primvaria split``: one small file per asset, for tools that load assets one by one (PRV-89).

A pack holds its assets side by side in one file (all the cables of a Filaire pack, all the grains of
a Granulaire one). A batch simulator wants the opposite: Isaac Lab gives each environment its own
file (``MultiUsdFileCfg``). So each asset gets a file of its own, which holds no geometry::

    <out>/usb_c_000.usda            its default prim /usb_c_000 is a reference to the asset in the pack
    <out>/usb_c_000_newton.usda     the engine's layer over it, as beside every file (contract, section 9):
    <out>/usb_c_000_physx.usda      its only sublayer is the file, and it references the asset in the
                                    pack's layer for that engine

The asset stands at the origin, in its own frame: the place the pack gave it is dropped, as in the
SimReady export. References are relative, so a folder moves with the packs it refers to.

``batches`` groups the files that can share one batch: Newton, and Isaac Lab with it, gives each
environment a different asset only if they all have as many bodies, joints and shapes, and the same
primitives among their colliders.
"""

from __future__ import annotations

import os
from collections import Counter
from pathlib import Path

from pxr import Sdf, Usd, UsdGeom, UsdPhysics, UsdSemantics

from .compose import ENGINES, Asset, find_assets, layer_path


def _reference(prim, target: Path, path: str, folder: Path) -> None:
    ref = os.path.relpath(target, folder).replace(os.sep, "/")
    prim.GetReferences().AddReference(ref if ref.startswith(".") else f"./{ref}", Sdf.Path(path))


def _stage(path: Path, sublayer: str | None = None):
    layer = Sdf.Layer.Find(str(path))  # still open in this process, from an earlier call
    if layer:
        layer.Clear()
    else:
        path.unlink(missing_ok=True)
        layer = Sdf.Layer.CreateNew(str(path))
    if sublayer:
        layer.subLayerPaths.append(sublayer)
    stage = Usd.Stage.Open(layer)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1.0)
    return stage


def write_asset(out: Path, asset: Asset, engines=ENGINES) -> Path:
    """One asset as ``<out>/<name>.usda``, and beside it the layers its file has for ``engines``."""
    path = out / f"{asset.name}.usda"
    stage = _stage(path)
    root = stage.DefinePrim(f"/{asset.name}")
    _reference(root, asset.file, asset.prim, out)
    UsdGeom.Xformable(root).SetXformOpOrder([])  # at the origin, wherever the pack put it
    if asset.name != Path(asset.prim).name:  # renamed: its instance label is its new name (contract)
        UsdSemantics.LabelsAPI.Apply(root, "instance").CreateLabelsAttr([asset.name])
    stage.SetDefaultPrim(root)
    stage.GetRootLayer().Save()
    for engine in ENGINES:
        layer_path(path, engine).unlink(missing_ok=True)
        if engine in engines and layer_path(asset.file, engine).exists():
            over = _stage(layer_path(path, engine), f"./{path.name}")
            prim = over.OverridePrim(f"/{asset.name}")
            _reference(prim, layer_path(asset.file, engine), asset.prim, out)
            over.SetDefaultPrim(prim)
            over.GetRootLayer().Save()
    return path


def split(out, inputs, engines=ENGINES, limit: int | None = None) -> list[Path]:
    """Write one file per asset of ``inputs`` (files, or generator output folders) in the folder
    ``out``, with its engine layers. Returns the files, in the order of the inputs; the layer of an
    engine is beside each (``primvaria.compose.layer_path``)."""
    unknown = set(engines) - set(ENGINES)
    if unknown:
        raise ValueError(f"unknown engine {sorted(unknown)[0]!r}; expected some of {', '.join(ENGINES)}")
    if isinstance(inputs, (str, Path)):
        inputs = [inputs]
    out = Path(out)
    assets = find_assets(inputs, limit)
    if not assets:
        raise ValueError("no asset found in " + ", ".join(map(str, inputs)))
    out = out.resolve()
    if {out / a.name for a in assets} & {a.file.with_suffix("") for a in assets}:  # or their engine layers
        raise ValueError(f"{out} holds the files to split, which would be overwritten: name another folder")
    out.mkdir(parents=True, exist_ok=True)
    return [write_asset(out, a, engines) for a in assets]


def _joint(prim) -> str:
    """A joint's type and the axes its springs act on: a coiled cord also stretches where it is coiled."""
    drives = (s.partition(":")[2] for s in prim.GetAppliedSchemas() if s.startswith("PhysicsDriveAPI:"))
    return " ".join([str(prim.GetTypeName()), *sorted(drives)])


def make_up(file) -> tuple:
    """What assets must have in common to share a batch: their numbers of bodies, of joints of each
    type, of colliders of each type, and of visible shapes."""
    stage = Usd.Stage.Open(str(file))
    prims = list(Usd.PrimRange(stage.GetDefaultPrim() or stage.GetPseudoRoot()))
    joints = Counter(_joint(p) for p in prims if p.IsA(UsdPhysics.Joint))
    colliders = Counter(p.GetTypeName() for p in prims if p.HasAPI(UsdPhysics.CollisionAPI))
    return (
        sum(p.HasAPI(UsdPhysics.RigidBodyAPI) for p in prims),
        tuple(sorted(joints.items())),
        tuple(sorted(colliders.items())),
        sum(p.IsA(UsdGeom.Gprim) for p in prims) - colliders.total(),
    )


def batches(files) -> list[list[Path]]:
    """The files in groups that can share a batch of environments, the largest group first."""
    groups: dict[tuple, list[Path]] = {}
    for file in files:
        groups.setdefault(make_up(file), []).append(Path(file))
    return sorted(groups.values(), key=len, reverse=True)
