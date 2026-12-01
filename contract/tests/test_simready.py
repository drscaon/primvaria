import json

import pytest
from pxr import Gf, Usd, UsdGeom, UsdPhysics

from primvaria_contract import simready

FIELDS = ["name", "file", "prim", "generator", "version", "preset", "seed", "classes", "variation:size"]


def _pack(tmp_path, mass=0.1):
    stage = Usd.Stage.CreateNew(str(tmp_path / "pack.usda"))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1.0)
    rows = []
    for i in range(2):
        body = UsdGeom.Xform.Define(stage, f"/World/b_{i}")
        body.AddTranslateOp().Set(Gf.Vec3d(i * 3.0, 0, 0))
        UsdPhysics.RigidBodyAPI.Apply(body.GetPrim())
        if mass:
            UsdPhysics.MassAPI.Apply(body.GetPrim()).CreateMassAttr(mass)
        cube = UsdGeom.Mesh.Define(stage, f"/World/b_{i}/mesh")
        cube.CreatePointsAttr(
            [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
        )
        cube.CreateFaceVertexCountsAttr([4] * 6)
        cube.CreateFaceVertexIndicesAttr(
            [0, 3, 2, 1, 4, 5, 6, 7, 0, 1, 5, 4, 1, 2, 6, 5, 2, 3, 7, 6, 3, 0, 4, 7]
        )
        cube.CreateSubdivisionSchemeAttr("none")
        UsdPhysics.CollisionAPI.Apply(cube.GetPrim())
        rows.append([f"b_{i}", "pack.usda", f"/World/b_{i}", "gen", "1.0", "box", "1", "box", "1"])
    rows.append(["b_copy", "pack.usda", "/World/b_1", "gen", "1.0", "box", "1", "box", "1"])
    rows.append(["socket", "pack.usda", "/World/b_0", "gen", "1.0", "box", "1", "socket", ""])
    stage.GetRootLayer().Save()
    (tmp_path / "instances.csv").write_text("\n".join(",".join(r) for r in [FIELDS, *rows]) + "\n")
    return tmp_path


DESCRIBE = simready.by_class({"box": ("box", "Q188447", (1.0, 0.0, 0.0))})


def test_export_writes_one_folder_per_distinct_asset(tmp_path):
    files = simready.export_pack(_pack(tmp_path), author="me", license="CC-BY-4.0", describe=DESCRIBE)
    # b_1 and b_copy share their variations: one asset; the socket is not described: left out
    assert [f.parent.name for f in files] == ["b_0"]
    folder = files[0].parent
    assert (folder / ".thumbs" / "256x256" / "b_0.usda.png").read_bytes()[:4] == b"\x89PNG"
    meta = json.loads((folder / "b_0.json").read_text())
    assert meta["author"] == "me" and meta["qcode"] == "Q188447" and meta["rigid_body_count"] == 1
    assert meta["mass"] == pytest.approx(0.1)
    assert meta["asset_extents"] == pytest.approx([1, 1, 1])


def test_exported_asset_stands_alone_at_the_origin(tmp_path):
    (path,) = simready.export_pack(_pack(tmp_path), author="me", license="MIT", describe=DESCRIBE)
    stage = Usd.Stage.Open(str(path))
    prim = stage.GetDefaultPrim()
    assert prim.GetName() == "b_0" and not stage.GetRootLayer().subLayerPaths
    assert not prim.GetAttribute("xformOp:translate").IsValid()
    forward = prim.GetAttribute(simready.FORWARD)
    assert forward.IsCustom() and str(forward.GetTypeName()) == "vector3f"
    assert prim.GetAssetInfo()["identifier"].path == "./b_0.usda"
    mesh = UsdGeom.Mesh(stage.GetPrimAtPath("/b_0/mesh"))
    assert len(mesh.GetNormalsAttr().Get()) == 24


def test_export_refuses_what_it_would_have_to_invent(tmp_path):
    with pytest.raises(ValueError, match="author"):
        simready.export_pack(_pack(tmp_path), author="", license="MIT", describe=DESCRIBE)
    with pytest.raises(ValueError, match="mass"):
        simready.export_pack(_pack(tmp_path, mass=0), author="me", license="MIT", describe=DESCRIBE)


def test_by_class_prefers_the_preset():
    describe = simready.by_class({"grain": ("grain", "Q1", (1, 0, 0))}, {"rice": ("rice", "Q2", (1, 0, 0))})
    assert describe({"classes": "grain rice", "preset": "rice"})[1] == "Q2"
    assert describe({"classes": "grain x", "preset": "coal"})[1] == "Q1"
    assert describe({"classes": "socket", "preset": "rice"}) is None
