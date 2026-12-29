import json

import pytest
from pxr import Gf, Sdf, Usd, UsdGeom, UsdPhysics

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


def _physx_layer(pack):
    """What a generator writes beside a pack's file for PhysX: iterations, an offset, a hull in mm."""
    layer = Sdf.Layer.CreateNew(str(pack / "pack_physx.usda"))
    layer.subLayerPaths.append("./pack.usda")
    stage = Usd.Stage.Open(layer)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1.0)
    for i in range(2):
        body = stage.GetPrimAtPath(f"/World/b_{i}")
        body.AddAppliedSchema("PhysxRigidBodyAPI")
        name = "physxRigidBody:solverPositionIterationCount"
        body.CreateAttribute(name, Sdf.ValueTypeNames.Int).Set(32)
        mesh = UsdGeom.Mesh(stage.GetPrimAtPath(f"/World/b_{i}/mesh"))
        mesh.GetPrim().AddAppliedSchema("PhysxCollisionAPI")
        mesh.GetPrim().CreateAttribute("physxCollision:contactOffset", Sdf.ValueTypeNames.Float).Set(1e-4)
        mesh.GetPointsAttr().Set([Gf.Vec3f(p) * 1000 for p in mesh.GetPointsAttr().Get()])
        mesh.AddScaleOp().Set(Gf.Vec3f(0.001))
    layer.Save()


def test_what_only_physx_reads_is_a_variant_of_the_asset(tmp_path):
    _physx_layer(_pack(tmp_path))
    (path,) = simready.export_pack(tmp_path, author="me", license="MIT", describe=DESCRIBE)
    stage = Usd.Stage.Open(str(path))
    prim, mesh = stage.GetDefaultPrim(), stage.GetPrimAtPath("/b_0/mesh")

    def engine_data():
        attributes = [a.GetName() for p in stage.Traverse() for a in p.GetAttributes()]
        schemas = [s for p in stage.Traverse() for s in p.GetPrimTypeInfo().GetAppliedAPISchemas()]
        return sorted(x for x in attributes + schemas if x.lower().startswith("physx"))

    variants = prim.GetVariantSets().GetVariantSet("PhysX")
    assert variants.GetVariantNames() == ["Disabled", "Enabled"]
    assert variants.GetVariantSelection() == "Disabled" and engine_data() == []
    # the hull comes with the asset itself: millimetres under a scale, the same box in the world
    assert mesh.GetAttribute("points").Get()[1][0] == 1000
    box = UsdGeom.BBoxCache(0, ["default"]).ComputeWorldBound(prim).ComputeAlignedRange()
    assert list(box.GetSize()) == pytest.approx([1, 1, 1])
    entry = stage.GetRootLayer().customLayerData["SimReady_Metadata"]["Variants"]["Physics"]["PhysX"]
    assert entry == {"prim": "/b_0", "variantSetName": "PhysX", "activateOption": "Enabled"}
    variants.SetVariantSelection("Enabled")
    assert prim.GetAttribute("physxRigidBody:solverPositionIterationCount").Get() == 32
    assert mesh.GetAttribute("physxCollision:contactOffset").Get() == pytest.approx(1e-4)
    assert engine_data()[0] == "PhysxCollisionAPI" and prim.HasAPI(UsdPhysics.RigidBodyAPI)
    payload = Usd.Stage.Open(str(path.parent / simready.PHYSX_PAYLOAD))
    assert (UsdGeom.GetStageMetersPerUnit(payload), UsdGeom.GetStageUpAxis(payload)) == (1.0, "Z")
    assert payload.GetRootLayer().pseudoRoot.HasInfo("kilogramsPerUnit")


def test_a_pack_without_a_physx_layer_gives_a_plain_asset(tmp_path):
    (path,) = simready.export_pack(_pack(tmp_path), author="me", license="MIT", describe=DESCRIBE)
    assert not Usd.Stage.Open(str(path)).GetDefaultPrim().HasVariantSets()
    assert not (path.parent / "runnables").exists()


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
