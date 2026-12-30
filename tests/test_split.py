"""`primvaria split` (PRV-89): one file per asset of a pack, for Isaac Lab, which gives each environment of
a batch a file of its own."""

import shutil

import numpy as np
import pytest
from pxr import Gf, Usd, UsdGeom, UsdPhysics

granulaire = pytest.importorskip("granulaire")
filaire = pytest.importorskip("filaire")
quincaillerie = pytest.importorskip("quincaillerie")

from primvaria.cli import main  # noqa: E402
from primvaria.compose import layer_path  # noqa: E402
from primvaria.split import batches, make_up, split  # noqa: E402
from primvaria_contract import contract  # noqa: E402
from primvaria_contract.validate import validate  # noqa: E402


@pytest.fixture(scope="module")
def outputs(tmp_path_factory):
    out = tmp_path_factory.mktemp("outputs")
    gravel = granulaire.write_outputs(granulaire.generate_scene("crushed_gravel", shapes=3, copies=2), out)
    scene = filaire.generate_scene("usb_c", count=2, seed=1, max_segments=12)
    cables = filaire.write_outputs(scene, out)
    screws = quincaillerie.resolve("screw", "M5", 16, [])
    parts = quincaillerie.generate(
        screws, str(out / "q"), "q", count=4, seed=3, detail="low", defect_rate=0.8
    )
    return {"gravel": gravel, "cables": cables, "parts": parts.out_dir}


def _size(stage, path):
    cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render", "guide"])
    return np.array(
        cache.ComputeUntransformedBound(stage.GetPrimAtPath(path)).ComputeAlignedRange().GetSize()
    )


def test_every_asset_stands_alone_at_the_origin(outputs, tmp_path):
    files = split(tmp_path, outputs["cables"])
    assert [f.stem for f in files] == ["usb_c_000", "usb_c_001", "usb_c"]  # two cables and their socket
    pack = Usd.Stage.Open(str(outputs["cables"] / "filaire_usb_c.usdc"))
    for file in files[:2]:
        stage = Usd.Stage.Open(str(file))
        root = stage.GetDefaultPrim()
        assert root.GetName() == file.stem and contract.asset_roots(stage) == [root]
        assert UsdGeom.Xformable(root).GetLocalTransformation() == Gf.Matrix4d(1)
        assert contract.engine_data(stage) == [] and validate(file) == []
        source = next(p.GetPath() for p in pack.Traverse() if p.GetName() == file.stem)
        np.testing.assert_allclose(_size(stage, root.GetPath()), _size(pack, source), rtol=1e-6)


def test_the_engine_layers_come_with_it(outputs, tmp_path):
    (first, *_) = split(tmp_path, outputs["cables"], engines=("newton", "physx"))
    for engine, attribute in (("newton", "newton:contactGap"), ("physx", "physxCollision:contactOffset")):
        stage = Usd.Stage.Open(str(layer_path(first, engine)))
        assert list(stage.GetRootLayer().subLayerPaths) == [f"./{first.name}"]
        colliders = [p for p in stage.Traverse() if p.HasAPI(UsdPhysics.CollisionAPI)]
        assert colliders and all(p.HasAttribute(attribute) for p in colliders)
    assert not layer_path(first, "omniphysics").exists()
    split(tmp_path, outputs["cables"], engines=())
    assert not list(tmp_path.glob("*_newton.usda"))  # what an earlier call wrote is not left behind


def test_the_folder_moves_with_its_packs(outputs, tmp_path):
    here, there = tmp_path / "here", tmp_path / "there"
    shutil.copytree(outputs["gravel"], here / "packs" / "gravel")
    split(here / "assets", here / "packs" / "gravel")
    here.rename(there)
    files = sorted((there / "assets").glob("*_physx.usda"))
    assert len(files) == 6  # every grain, copies too
    for file in files:
        stage = Usd.Stage.Open(str(file))
        meshes = [p for p in stage.Traverse() if p.IsA(UsdGeom.Mesh)]
        assert meshes and all(p.GetAttribute("points").Get() for p in meshes)


def test_it_says_which_assets_can_share_a_batch(outputs, tmp_path):
    screws = split(tmp_path / "s", outputs["parts"])
    (group,) = batches(screws)  # whatever their lengths and defects
    assert sorted(group) == sorted(screws)
    grains = split(tmp_path / "g", outputs["gravel"])
    assert [len(g) for g in batches([*screws, *grains])] == [6, 4]
    bodies, joints, colliders, _ = make_up(grains[0])
    assert (bodies, joints, colliders) == (1, (), (("Mesh", 1),))


def test_the_command_line(outputs, tmp_path, capsys):
    assert main(["split", str(outputs["parts"]), "--out", str(tmp_path / "a"), "--engines", "newton"]) == 0
    said = capsys.readouterr().out
    assert "4 assets, one file each" in said and "and 3 more can share a batch" in said
    assert len(list((tmp_path / "a").glob("*.usda"))) == 8
    assert main(["split", str(outputs["gravel"]), "--out", str(tmp_path / "b"), "--limit", "2"]) == 0
    assert len(list((tmp_path / "b").glob("*_physx.usda"))) == 2
    assert main(["split", str(tmp_path / "nothing"), "--out", str(tmp_path / "c")]) == 2
    with pytest.raises(SystemExit):
        main(["split", str(outputs["gravel"]), "--out", str(tmp_path / "d"), "--engines", "bullet"])
    capsys.readouterr()
    with pytest.raises(SystemExit):
        main(["split", str(outputs["gravel"])])
    assert "--out" in capsys.readouterr().err


def test_a_pack_is_not_overwritten(outputs, tmp_path, capsys):
    """Quincaillerie names each part's file as the part: written there, an engine layer would replace the
    pack's own and refer to itself."""
    pack = tmp_path / "pack"
    shutil.copytree(outputs["parts"], pack)
    before = {f: f.read_bytes() for f in pack.rglob("*.usd*")}
    assert main(["split", str(pack), "--out", str(pack / "assets")]) == 2
    assert "name another folder" in capsys.readouterr().err
    assert {f: f.read_bytes() for f in pack.rglob("*.usd*")} == before
