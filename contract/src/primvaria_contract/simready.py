"""Generated assets in the layout of NVIDIA's SimReady profile for props (Robotics-Prop).

A pack holds scenes: assets placed on a shared ground, their engine layers beside the file
(contract, section 9). SimReady asks for one asset per folder, alone in its one OpenUSD file,
with everything it needs inside the folder, a thumbnail and provenance metadata. ``export_pack``
writes that for every rigid asset of a pack, from the pack's own table, without touching the
pack::

    <pack>/simready/<asset>/
        <asset>.usda                          the asset alone, at the origin, UsdPhysics
        runnables/physics/physx.usda          what PhysX needs besides, from the pack's PhysX layer
        <asset>.json                          SimReady metadata (author, licence, mass...)
        textures/                             the textures it uses
        .thumbs/256x256/<asset>.usda.png      a thumbnail rendered here, on CPU

What the export adds to the asset, beyond the pack's file: normals on the meshes that had
none (colliders, which are never rendered), the forward direction the profile asks for
(``simready:assetFrame:forwardDirection``), the asset's own identifier in ``assetInfo``.

The pack's PhysX layer (``<file>_physx.usda``, contract, section 9) is what makes a thin cable
stable and a small nut fit in Isaac Sim. The asset gets it in two parts, as SimReady lays it
out (capability CAP000_Core.PhysX). The colliders come from the layer, in millimetres under a
scale of 0.001: plain OpenUSD, the same shapes. The rest, which only PhysX reads, is a payload
that the variant set ``PhysX`` of the asset brings in when ``Enabled`` is selected; the
profile asks for ``Disabled`` by default. The Newton layer is not exported: SimReady's rules
for Newton refuse the settings of its MuJoCo solver.

Author and licence are the user's to give; the generators refuse to export without them rather
than invent them.

Checked with NVIDIA's validator in Primvaria's CI (``scripts/simready_check.py``); this module
does not depend on it. Needs numpy (the thumbnail), which every generator already has.
"""

from __future__ import annotations

import csv
import datetime
import json
import shutil
import struct
import zlib
from collections.abc import Callable
from pathlib import Path

from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics, UsdShade

from .contract import SIMREADY_FOLDER

__all__ = [
    "export_pack",
    "export_asset",
    "thumbnail",
    "by_class",
    "add_arguments",
    "check_arguments",
    "Describe",
    "FORWARD",
    "PHYSX",
    "PHYSX_PAYLOAD",
    "THUMB",
]

FORWARD = "simready:assetFrame:forwardDirection"
THUMB = 256
# SimReady's variant set for PhysX, the payload it brings in, and the pack's layer they come from
PHYSX = "PhysX"
PHYSX_PAYLOAD = "runnables/physics/physx.usda"
PHYSX_LAYER = "_physx"
# the schemas and attributes that only PhysX reads (the state of a joint is a PhysX schema too)
PHYSX_ONLY = ("Physx", "physx", "PhysicsJointStateAPI", "state:")
# placement the asset had in its scene, dropped so that it sits at the origin
PLACEMENT = ("xformOp:translate", "xformOp:orient", "xformOp:rotateXYZ", "xformOp:transform", "xformOpOrder")

# describe(row) -> (category, Wikidata Q-code, forward direction) or None to leave the row out
Describe = Callable[[dict], "tuple[str, str, tuple[float, float, float]] | None"]


def by_class(table: dict, presets: dict | None = None) -> Describe:
    """A ``describe`` from the pack's ``classes`` column: its first word (the kind: grain,
    cable, nut...) looked up in ``table``, or the row's preset in ``presets`` first. Rows of
    a kind absent from both (sockets, the ground) are left out."""

    def describe(row: dict):
        kind = (row.get("classes") or "").split(" ")[0]
        if kind not in table:
            return None
        return (presets or {}).get(row.get("preset"), table[kind])

    return describe


def add_arguments(parser) -> None:
    """The SimReady options of a generator's ``generate`` command."""
    parser.add_argument(
        "--simready",
        action="store_true",
        help="also export each asset alone in NVIDIA's SimReady layout (Robotics-Prop), in <out>/simready; "
        "needs --author and --license",
    )
    parser.add_argument("--author", help="author written in the SimReady metadata (you, not the generator)")
    parser.add_argument("--license", help="licence written in the SimReady metadata, e.g. CC-BY-4.0")


def check_arguments(args) -> None:
    """Refuse --simready without an author and a licence, before anything is generated."""
    if getattr(args, "simready", False) and not (args.author and args.license):
        raise SystemExit("--simready needs --author and --license: the export does not invent them")


def _rows(pack: Path) -> list[dict]:
    with open(pack / "instances.csv", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _distinct(rows: list[dict]) -> list[dict]:
    """One row per distinct asset: copies of a grain shape share every drawn value."""
    seen, kept = set(), []
    for row in rows:
        key = (row.get("file"), tuple(v for k, v in sorted(row.items()) if k.startswith("variation:")))
        if key not in seen or not any(k.startswith("variation:") for k in row):
            seen.add(key)
            kept.append(row)
    return kept


def export_pack(
    pack: str | Path,
    *,
    author: str,
    license: str,
    describe: Describe,
    out: str | Path | None = None,
    command: str = "",
) -> list[Path]:
    """Export every distinct rigid asset of a pack (``describe`` says which, and what they are)
    into ``out`` (default ``<pack>/simready``). Returns the root files written."""
    if not author or not license:
        raise ValueError("a SimReady export needs an author and a licence (--author, --license)")
    pack = Path(pack)
    out = Path(out) if out else pack / SIMREADY_FOLDER
    written = []
    for row in _distinct(_rows(pack)):
        what = describe(row)
        if what is None:
            continue
        category, qcode, forward = what
        written.append(
            export_asset(
                pack,
                row,
                out,
                author=author,
                license=license,
                category=category,
                qcode=qcode,
                forward=forward,
                command=command,
            )
        )
    return written


def export_asset(
    pack: Path,
    row: dict,
    out: Path,
    *,
    author: str,
    license: str,
    category: str,
    qcode: str,
    forward: tuple[float, float, float],
    command: str = "",
) -> Path:
    """One asset of a pack (one row of its table) as a SimReady folder; returns its root file."""
    name = row["name"]
    source = (Path(pack) / row["file"]).resolve()
    folder = Path(out) / name
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)

    overlay = source.with_name(f"{source.stem}{PHYSX_LAYER}.usda")
    if overlay.exists():
        source = overlay  # the same asset, with what PhysX needs
    original = Usd.Stage.Open(str(source))
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, UsdGeom.GetStageMetersPerUnit(original))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.GetStageUpAxis(original))
    UsdPhysics.SetStageKilogramsPerUnit(stage, UsdPhysics.GetStageKilogramsPerUnit(original))
    root = stage.DefinePrim(f"/{name}")
    root.GetReferences().AddReference(str(source), Sdf.Path(row["prim"]))
    stage.SetDefaultPrim(root)
    layer = stage.Flatten()
    spec = layer.GetPrimAtPath(f"/{name}")
    for attr in PLACEMENT:
        if attr in spec.attributes:
            spec.RemoveProperty(spec.attributes[attr])
    path = folder / f"{name}.usda"
    engine = _take_physx(layer, folder / PHYSX_PAYLOAD)
    layer.Export(str(path))

    stage = Usd.Stage.Open(str(path))
    _copy_textures(stage, source.parent, folder)
    prim = stage.GetDefaultPrim()
    attr = prim.CreateAttribute(
        FORWARD, Sdf.ValueTypeNames.Vector3f, custom=True, variability=Sdf.VariabilityUniform
    )
    attr.Set(Gf.Vec3f(*forward))
    info = prim.GetAssetInfo() or {}
    info["identifier"] = Sdf.AssetPath(f"./{path.name}")
    prim.SetAssetInfo(info)
    _add_normals(stage)
    if engine:
        _add_physx_variant(stage)
    stage.GetRootLayer().Save()

    meta = _metadata(stage, row, author, license, category, qcode, command)
    (folder / f"{name}.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    thumbs = folder / ".thumbs" / f"{THUMB}x{THUMB}"
    thumbs.mkdir(parents=True)
    thumbnail(stage, thumbs / f"{path.name}.png")
    return path


def _take_physx(asset: Sdf.Layer, path: Path) -> bool:
    """Move what only PhysX reads out of an asset's layer into a layer of its own (``path``), as
    overs on the same prims; False, and no file, when there is nothing."""
    found = []

    def visit(at):
        spec = asset.GetObjectAtPath(at)
        if isinstance(spec, Sdf.PrimSpec):
            schemas = spec.GetInfo("apiSchemas").GetAddedOrExplicitItems()
            ours = [s for s in schemas if s.startswith(PHYSX_ONLY)]
            names = [n for n in spec.attributes.keys() if n.startswith(PHYSX_ONLY)]
            if ours or names:
                found.append((at, ours, [s for s in schemas if s not in ours], names))

    asset.Traverse(Sdf.Path.absoluteRootPath, visit)
    if not found:
        return False
    path.parent.mkdir(parents=True)
    engine = Sdf.Layer.CreateNew(str(path))
    engine.defaultPrim = asset.defaultPrim
    for key in ("metersPerUnit", "kilogramsPerUnit", "upAxis"):  # an OpenUSD file states its units
        engine.pseudoRoot.SetInfo(key, asset.pseudoRoot.GetInfo(key))
    for at, ours, others, names in found:
        spec, over = asset.GetPrimAtPath(at), Sdf.CreatePrimInLayer(engine, at)
        if ours:
            over.SetInfo("apiSchemas", Sdf.TokenListOp.Create(prependedItems=ours))
            spec.SetInfo("apiSchemas", Sdf.TokenListOp.Create(prependedItems=others))
        for name in names:
            Sdf.CopySpec(asset, at.AppendProperty(name), engine, at.AppendProperty(name))
            spec.RemoveProperty(spec.attributes[name])
    engine.Save()
    return True


def _add_physx_variant(stage) -> None:
    """The variant set ``PhysX`` on the asset, ``Disabled`` by default, and its entry in the
    layer's SimReady metadata, by which a tool finds it (requirements RV.001 to RV.003)."""
    prim = stage.GetDefaultPrim()
    variants = prim.GetVariantSets().AddVariantSet(PHYSX)
    for option in ("Disabled", "Enabled"):
        variants.AddVariant(option)
    variants.SetVariantSelection("Enabled")
    with variants.GetVariantEditContext():
        prim.GetPayloads().AddPayload(f"./{PHYSX_PAYLOAD}")
    variants.SetVariantSelection("Disabled")
    entry = {"prim": str(prim.GetPath()), "variantSetName": PHYSX, "activateOption": "Enabled"}
    data = stage.GetRootLayer().customLayerData
    data["SimReady_Metadata"] = {"Variants": {"Physics": {PHYSX: entry}}}
    stage.GetRootLayer().customLayerData = data


def _copy_textures(stage, source_dir: Path, folder: Path) -> None:
    """Every file an asset-valued attribute points at, copied to textures/ and pointed at there."""
    for prim in stage.Traverse():
        for attr in prim.GetAttributes():
            if attr.GetTypeName() != Sdf.ValueTypeNames.Asset or not attr.Get():
                continue
            value = attr.Get()
            found = Path(value.resolvedPath or value.path)
            if not found.is_absolute():
                found = (source_dir / found).resolve()
            if found.is_file():
                (folder / "textures").mkdir(exist_ok=True)
                shutil.copy2(found, folder / "textures" / found.name)
                attr.Set(Sdf.AssetPath(f"./textures/{found.name}"))


def _add_normals(stage) -> None:
    """Face normals on the meshes that have neither normals nor subdivision (the colliders)."""
    import numpy as np

    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        mesh = UsdGeom.Mesh(prim)
        if mesh.GetNormalsAttr().HasAuthoredValue() or mesh.GetSubdivisionSchemeAttr().Get() != "none":
            continue
        points = np.asarray(mesh.GetPointsAttr().Get(), float)
        indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
        normals, k = [], 0
        for count in mesh.GetFaceVertexCountsAttr().Get():
            face = points[indices[k : k + count]]
            n = np.cross(face[1] - face[0], face[2] - face[0])
            length = np.linalg.norm(n)
            normals += [Gf.Vec3f(*(n / length if length else (0.0, 0.0, 1.0)))] * count
            k += count
        mesh.CreateNormalsAttr(normals)
        mesh.SetNormalsInterpolation(UsdGeom.Tokens.faceVarying)


def _metadata(stage, row, author, license, category, qcode, command) -> dict:
    """The SimReady metadata: given, and measured on the asset itself (nothing invented)."""
    prim = stage.GetDefaultPrim()
    purposes = [UsdGeom.Tokens.default_, UsdGeom.Tokens.render, UsdGeom.Tokens.proxy, UsdGeom.Tokens.guide]
    box = UsdGeom.BBoxCache(Usd.TimeCode.Default(), purposes).ComputeWorldBound(prim).ComputeAlignedRange()
    mpu = UsdGeom.GetStageMetersPerUnit(stage)
    kgpu = UsdPhysics.GetStageKilogramsPerUnit(stage)
    bodies = [p for p in Usd.PrimRange(prim) if p.HasAPI(UsdPhysics.RigidBodyAPI)]
    mass = sum(
        float(p.GetAttribute("physics:mass").Get() or 0.0)
        for p in Usd.PrimRange(prim)
        if p.HasAPI(UsdPhysics.MassAPI)
    )
    if mass <= 0:
        raise ValueError(
            f"{row['name']}: no mass authored, which SimReady needs and the export will not guess"
        )
    source = command or f"{row['generator']} {row['version']}, preset {row['preset']}, seed {row['seed']}"
    return {
        "author": author,
        "asset_name": row["name"],
        "asset_type": "prop",
        "asset_license": license,
        "category": category,
        "source_file": source,
        "usd_date_generated": datetime.date.today().isoformat(),
        "qcode": qcode,
        "rigid_body_count": len(bodies),
        "asset_extents": [float(v * mpu) for v in box.GetSize()],
        "mass": mass * kgpu,
    }


def _color(prim) -> tuple[float, float, float]:
    """A mesh's colour for the thumbnail: its material's diffuse colour, else its display colour."""
    material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
    if material:
        for shader in Usd.PrimRange(material.GetPrim()):
            value = shader.GetAttribute("inputs:diffuseColor").Get() if shader.IsA(UsdShade.Shader) else None
            if value is not None:
                return tuple(value)
    shown = UsdGeom.Gprim(prim).GetDisplayColorAttr().Get()
    return tuple(shown[0]) if shown else (0.6, 0.6, 0.6)


def thumbnail(stage, path: str | Path, size: int = THUMB) -> None:
    """A size × size PNG of the asset's rendered meshes, three-quarter view, flat shading,
    drawn here with a z-buffer (no renderer, no GPU)."""
    import numpy as np

    xf = UsdGeom.XformCache()
    tris, cols = [], []
    for prim in Usd.PrimRange(stage.GetDefaultPrim()):
        if not prim.IsA(UsdGeom.Mesh):
            continue
        if UsdGeom.Imageable(prim).ComputePurpose() not in (UsdGeom.Tokens.default_, UsdGeom.Tokens.render):
            continue
        mesh = UsdGeom.Mesh(prim)
        points = np.asarray(mesh.GetPointsAttr().Get() or [], float)
        if not len(points):
            continue
        m = np.asarray(xf.GetLocalToWorldTransform(prim), float)
        points = points @ m[:3, :3] + m[3, :3]
        indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
        k, color = 0, _color(prim)
        for count in mesh.GetFaceVertexCountsAttr().Get():
            face = indices[k : k + count]
            for i in range(1, count - 1):
                tris.append(points[[face[0], face[i], face[i + 1]]])
                cols.append(color)
            k += count
    image = np.full((size, size, 3), 255, np.uint8)
    if tris:
        tris, cols = np.asarray(tris), np.asarray(cols)
        up = (
            np.array([0.0, 0.0, 1.0])
            if UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.z
            else np.array([0.0, 1.0, 0.0])
        )
        view = np.array([1.0, -1.2, 0.9]) if up[2] else np.array([1.0, 0.9, 1.2])
        view /= np.linalg.norm(view)
        right = np.cross(up, view)
        right /= np.linalg.norm(right)
        top = np.cross(view, right)
        flat = tris.reshape(-1, 3)
        xy = np.stack([flat @ right, flat @ top], 1)
        depth = (flat @ view).reshape(-1, 3)
        lo, hi = xy.min(0), xy.max(0)
        scale = 0.85 * size / max(float((hi - lo).max()), 1e-12)
        xy = ((xy - (lo + hi) / 2) * scale + size / 2).reshape(-1, 3, 2)
        xy[..., 1] = size - xy[..., 1]
        normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-20)
        light = np.abs(normals @ (view + 0.5 * top) / np.linalg.norm(view + 0.5 * top))
        shade = np.clip(cols * (0.35 + 0.65 * light[:, None]), 0, 1)
        zbuf = np.full((size, size), -np.inf)
        for (a, b, c), z, rgb in zip(xy, depth, shade, strict=True):
            x0, x1 = int(max(min(a[0], b[0], c[0]), 0)), int(min(max(a[0], b[0], c[0]) + 1, size))
            y0, y1 = int(max(min(a[1], b[1], c[1]), 0)), int(min(max(a[1], b[1], c[1]) + 1, size))
            if x0 >= x1 or y0 >= y1:
                continue
            px, py = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
            d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(d) < 1e-12:
                continue
            w0 = ((b[1] - c[1]) * (px - c[0]) + (c[0] - b[0]) * (py - c[1])) / d
            w1 = ((c[1] - a[1]) * (px - c[0]) + (a[0] - c[0]) * (py - c[1])) / d
            w2 = 1 - w0 - w1
            inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
            zz = w0 * z[0] + w1 * z[1] + w2 * z[2]
            sub = zbuf[y0:y1, x0:x1]
            nearer = inside & (zz > sub)
            sub[nearer] = zz[nearer]
            image[y0:y1, x0:x1][nearer] = (rgb * 255).astype(np.uint8)
    _write_png(Path(path), image)


def _write_png(path: Path, image) -> None:
    """An RGB image as PNG, with the standard library."""
    h, w, _ = image.shape
    raw = b"".join(b"\x00" + image[y].tobytes() for y in range(h))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    path.write_bytes(png)
