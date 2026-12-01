"""An OpenUSD pack as one GLB for the browser: the rendered meshes, in their colours, in metres, Y up.

The Space shows what was generated with Gradio's 3D viewer, which reads glTF. Only what a renderer
would draw goes in (purpose default or render: colliders are left out), instances included.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh
from pxr import Usd, UsdGeom, UsdShade

RENDERED = (UsdGeom.Tokens.default_, UsdGeom.Tokens.render)


def _color(prim) -> tuple[float, float, float]:
    """The mesh's colour: its material's diffuse colour, else its display colour, else grey."""
    material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
    if material:
        for shader in Usd.PrimRange(material.GetPrim()):
            if shader.IsA(UsdShade.Shader):
                value = shader.GetAttribute("inputs:diffuseColor").Get()
                if value is not None:
                    return tuple(float(v) for v in value)
    shown = UsdGeom.Gprim(prim).GetDisplayColorAttr().Get()
    return tuple(float(v) for v in shown[0]) if shown else (0.6, 0.6, 0.6)


def to_glb(usd_files: list[Path], out: Path, max_triangles: int = 3_000_000) -> Path | None:
    """Every rendered mesh of the files as one GLB at ``out``; None when there is nothing to show."""
    scene = trimesh.Scene()
    triangles = 0
    for path in usd_files:
        stage = Usd.Stage.Open(str(path))
        mpu = UsdGeom.GetStageMetersPerUnit(stage) or 1.0
        z_up = UsdGeom.GetStageUpAxis(stage) == UsdGeom.Tokens.z
        cache = UsdGeom.XformCache()
        for prim in Usd.PrimRange(stage.GetPseudoRoot(), Usd.TraverseInstanceProxies()):
            if not prim.IsA(UsdGeom.Mesh):
                continue
            if UsdGeom.Imageable(prim).ComputeVisibility() == UsdGeom.Tokens.invisible:
                continue
            if UsdGeom.Imageable(prim).ComputePurpose() not in RENDERED:
                continue
            mesh = UsdGeom.Mesh(prim)
            points = np.asarray(mesh.GetPointsAttr().Get() or [], float)
            counts = mesh.GetFaceVertexCountsAttr().Get() or []
            if not len(points) or not len(counts):
                continue
            indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
            faces, k = [], 0
            for n in counts:
                faces += [(indices[k], indices[k + i], indices[k + i + 1]) for i in range(1, n - 1)]
                k += n
            triangles += len(faces)
            if triangles > max_triangles:
                break
            m = np.asarray(cache.GetLocalToWorldTransform(prim), float)
            world = (points @ m[:3, :3] + m[3, :3]) * mpu
            if z_up:  # glTF is Y up
                world = world[:, [0, 2, 1]] * np.array([1.0, 1.0, -1.0])
            rgba = (np.array([*_color(prim), 1.0]) * 255).astype(np.uint8)
            part = trimesh.Trimesh(world, np.asarray(faces), process=False)
            part.visual = trimesh.visual.ColorVisuals(part, face_colors=np.tile(rgba, (len(faces), 1)))
            scene.add_geometry(part, node_name=str(prim.GetPath()))
    if not scene.geometry:
        return None
    out.write_bytes(scene.export(file_type="glb"))
    return out
