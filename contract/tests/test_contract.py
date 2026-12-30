"""The checks of the contract, on stages written here (the generators test their own files).

Moved from the generators' shared tests/test_contract.py, which keeps the tests of each
generator's files.
"""

import json

import pytest
from pxr import Sdf, Usd, UsdGeom, UsdPhysics, UsdShade

from primvaria_contract import conformance as cli
from primvaria_contract import contract, ground, pack


def _one_asset(generator="granulaire"):
    """A stage that conforms, with one asset /World/Part, written with the contract's own helpers
    and said to be of ``generator``: the one a variant set of the test belongs to (section 7)."""
    from pxr import UsdGeom, UsdPhysics

    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1.0)
    world = UsdGeom.Xform.Define(stage, "/World").GetPrim()
    stage.SetDefaultPrim(world)
    contract.set_group(world, assembly=True)
    prim = UsdGeom.Xform.Define(stage, "/World/Part").GetPrim()
    contract.write_identity(
        prim, name="Part", preset="test", seed=1, identifier="./part.usda", generator=generator, version="1.0"
    )
    contract.write_variation(prim, (), {})
    contract.write_labels(prim, ("part", "test"))
    assert contract.conformance(stage) == []
    return stage, prim


def _variant_set(prim, name, variants, selection=None):
    vset = prim.GetVariantSets().AddVariantSet(name)
    for v in variants:
        vset.AddVariant(v)
    if selection:
        vset.SetVariantSelection(selection)
    return vset


@pytest.mark.parametrize(
    "name, variants, selection, problem",
    [
        ("Moisture", ["dry", "wet"], "dry", "not lowercase snake_case"),
        ("moisture", ["dry", "Wet"], "dry", "variant 'Wet' is not lowercase snake_case"),
        ("moisture", ["dry", "wet"], None, "no default selection"),
    ],
)
def test_a_variant_set_against_section_7_is_reported(name, variants, selection, problem):
    stage, prim = _one_asset("granulaire")
    _variant_set(prim, name, variants, selection)
    assert any(problem in p for p in contract.conformance(stage))


CHANGED = "/World/Part: variant brass of finish changes the asset's identity"


def test_a_variant_that_changes_the_identity_is_reported():
    """A variant changes the asset's state, never what it is (section 5): its preset, its labels."""
    stage, prim = _one_asset("quincaillerie")
    prim.RemoveProperty("primvaria:preset")  # a local opinion is stronger than a variant's
    vset = _variant_set(prim, "finish", ["as_generated", "brass"])
    for variant, preset in (("as_generated", "test"), ("brass", "another")):
        vset.SetVariantSelection(variant)
        with vset.GetVariantEditContext():
            prim.CreateAttribute("primvaria:preset", Sdf.ValueTypeNames.String).Set(preset)
    vset.SetVariantSelection("as_generated")
    assert contract.conformance(stage) == [CHANGED]

    stage, prim = _one_asset("quincaillerie")
    prim.RemoveProperty("semantics:labels:class")
    vset = _variant_set(prim, "finish", ["as_generated", "brass"])
    for variant, classes in (("as_generated", ["part", "test"]), ("brass", ["part", "brass"])):
        vset.SetVariantSelection(variant)
        with vset.GetVariantEditContext():
            prim.CreateAttribute("semantics:labels:class", Sdf.ValueTypeNames.TokenArray).Set(classes)
            prim.CreateAttribute("test:roughness", Sdf.ValueTypeNames.Float).Set(0.3)  # a state: allowed
    vset.SetVariantSelection("as_generated")
    assert contract.conformance(stage) == [CHANGED]


def test_the_variant_check_leaves_the_stage_as_it_was():
    stage, prim = _one_asset("granulaire")
    vset = _variant_set(prim, "moisture", ["dry", "wet"], "dry")
    with vset.GetVariantEditContext():
        prim.CreateAttribute("test:water", Sdf.ValueTypeNames.Float).Set(0.0)
    vset.SetVariantSelection("wet")
    with vset.GetVariantEditContext():
        prim.CreateAttribute("test:water", Sdf.ValueTypeNames.Float).Set(0.2)
    stage.SetEditTarget(stage.GetSessionLayer())
    vset.SetVariantSelection("dry")  # the selection of the session layer is kept as it is
    session = stage.GetSessionLayer().ExportToString()
    assert contract.conformance(stage) == []
    assert stage.GetSessionLayer().ExportToString() == session
    assert vset.GetVariantSelection() == "dry" and prim.GetAttribute("test:water").Get() == 0.0


@pytest.mark.parametrize(
    "generator, name",
    [("maillage", "state"), ("quincaillerie", "moisture"), ("granulaire", "wetness")],
)
def test_a_variant_set_the_contract_does_not_give_its_generator_is_reported(generator, name):
    """Section 7 says what each variant set means and who uses it: a new one, or one used by another
    generator, is written into the contract first, so that a name means the same everywhere."""
    stage, prim = _one_asset(generator)
    _variant_set(prim, name, ["a", "b"], "a")
    problems = contract.conformance(stage)
    assert problems == [f"/World/Part: variant set {name}: not in the contract's section 7 for {generator}"]


@pytest.mark.parametrize(
    "path, type_name, problem",
    [
        ("/World/Part/MateFrameThread", "Xform", "not named MateFrame or MateFrame_<feature>"),
        ("/World/Part/MateFrame_Thread", "Xform", "not named MateFrame or MateFrame_<feature>"),
        ("/World/Part/MateFrame_thread", "Scope", "a MateFrame is an Xform, not Scope"),
        ("/World/MateFrame", "Xform", "a MateFrame outside an asset root"),
    ],
)
def test_a_mate_frame_against_section_8_is_reported(path, type_name, problem):
    stage, _ = _one_asset()
    stage.DefinePrim(path, type_name)
    assert any(problem in p for p in contract.conformance(stage))


def test_mate_frames_are_checked_in_every_variant():
    """A MateFrame often comes with a variant (a connector on a cable end): each one is checked."""
    stage, prim = _one_asset("filaire")
    vset = _variant_set(prim, "end_a", ["cut", "plug"], "cut")
    vset.SetVariantSelection("plug")
    with vset.GetVariantEditContext():
        stage.DefinePrim("/World/Part/Plug/MateFrame_Pins", "Xform")
    vset.SetVariantSelection("cut")
    problems = contract.conformance(stage)
    assert any("MateFrame_Pins: not named" in p and "(variant plug of end_a)" in p for p in problems)


def test_common_mate_attributes_are_not_written_yet():
    """Section 8: mate attributes stay in the generator's namespace; primvaria:mate:* is not in v1."""
    stage, prim = _one_asset()
    frame = stage.DefinePrim("/World/Part/MateFrame", "Xform")
    frame.CreateAttribute("test:role", Sdf.ValueTypeNames.Token).Set("plug")
    assert contract.conformance(stage) == []
    prim.CreateAttribute("primvaria:mate:role", Sdf.ValueTypeNames.Token).Set("plug")
    problems = contract.conformance(stage)
    assert any("primvaria:mate:* attributes are not in the contract" in p for p in problems)


def test_an_asset_that_points_outside_itself_is_reported():
    """Section 4: an asset is whole on its own, so that referenced alone it keeps its materials."""
    from pxr import UsdShade

    stage, prim = _one_asset()
    outside = UsdShade.Material.Define(stage, "/World/Looks/paint")
    UsdShade.MaterialBindingAPI.Apply(prim).Bind(outside)
    problems = contract.conformance(stage)
    assert problems == ["/World/Part: material:binding points outside its asset, to /World/Looks/paint"]
    inside = UsdShade.Material.Define(stage, "/World/Part/Looks/paint")
    UsdShade.MaterialBindingAPI(prim).Bind(inside)
    assert contract.conformance(stage) == []


@pytest.mark.parametrize("name", ["physxCollision:contactOffset", "newton:contactGap", "mjc:solref"])
def test_what_only_one_engine_reads_is_reported_in_a_file(tmp_path, name):
    """Section 9: it belongs in an engine layer over the file, MuJoCo's own data in the Newton one."""
    stage, prim = _one_asset()
    stage.GetRootLayer().Export(str(tmp_path / "part.usda"))
    assert contract.check(tmp_path / "part.usda") == []
    prim.CreateAttribute(name, Sdf.ValueTypeNames.Float).Set(0.001)
    assert contract.engine_data(stage) == [f"/World/Part: {name}"]
    stage.GetRootLayer().Export(str(tmp_path / "other.usda"))
    assert any("engine data in the file" in p for p in contract.check(tmp_path / "other.usda"))


def test_the_generator_that_wrote_a_stage_is_checked_when_given():
    stage, prim = _one_asset("granulaire")
    assert contract.conformance(stage, "granulaire", "1.0") == []
    assert contract.conformance(stage, "maillage", "1.0") == [
        "/World/Part: primvaria:generator is 'granulaire', not 'maillage'"
    ]
    assert contract.conformance(stage, "granulaire", "2.0") == [
        "/World/Part: primvaria:version is '1.0', not '2.0'"
    ]
    prim.GetAttribute("primvaria:generator").Set("someone")
    assert contract.conformance(stage) == ["/World/Part: unknown primvaria:generator 'someone'"]


def test_an_asset_of_another_contract_is_reported():
    """Section 12: a file states the version it follows. A beta's file states 0, the candidate."""
    stage, prim = _one_asset()
    stated = prim.GetAttribute("primvaria:contract")
    assert stated.Get() == contract.CONTRACT == "1"
    stated.Set("0")
    assert contract.conformance(stage) == [
        "/World/Part: primvaria:contract is '0', not '1' (from a beta of its generator: generate it again)"
    ]
    stated.Set("2")
    assert contract.conformance(stage) == ["/World/Part: primvaria:contract is '2', not '1'"]


def test_write_identity_needs_the_generator_and_its_version():
    stage, prim = _one_asset()
    with pytest.raises(TypeError):
        contract.write_identity(prim, name="Part", preset="test", seed=1, identifier="./part.usda")


def _folder_with_a_file(tmp_path, generator="filaire"):
    stage, prim = _one_asset(generator)
    ground.physics_scene(stage)
    ground.ground(stage)
    UsdGeom.Cube.Define(stage, "/World/Part/Box")
    stage.GetRootLayer().Export(str(tmp_path / "part.usda"))
    return tmp_path


def test_a_pack_names_its_generator_and_agrees_with_its_files(tmp_path):
    folder = _folder_with_a_file(tmp_path)
    pack.write_pack(folder, pack="test", seed=1, summary={"n": 1}, generator="filaire", version="1.0")
    manifest = json.loads((folder / pack.MANIFEST).read_text())
    assert (manifest["generator"], manifest["version"], manifest["assets"]) == ("filaire", "1.0", 1)
    assert pack.check_pack(folder) == []
    with pytest.raises(TypeError):
        pack.write_pack(folder, pack="test", seed=1)


def test_a_pack_leaves_out_the_copies_of_its_assets_in_nvidia_s_layout(tmp_path, capsys):
    """--simready writes them beside the pack: a second run in the same folder used to list them as
    assets, then fail on the files it had just deleted, and the check judged them by this contract."""
    from primvaria_contract import simready

    folder = _folder_with_a_file(tmp_path)
    physx = Sdf.Layer.CreateNew(str(folder / "part_physx.usda"))
    physx.subLayerPaths.append("./part.usda")
    layer = Usd.Stage.Open(physx)
    UsdPhysics.MassAPI.Apply(layer.GetPrimAtPath("/World/Part")).CreateMassAttr(0.1)
    layer.GetPrimAtPath("/World/Part/Box").AddAppliedSchema("PhysxCollisionAPI")
    physx.defaultPrim = "World"
    physx.pseudoRoot.SetInfo("metersPerUnit", 1.0)
    physx.pseudoRoot.SetInfo("upAxis", "Z")
    physx.pseudoRoot.SetInfo("kilogramsPerUnit", 1.0)
    physx.Save()
    tables = []
    for _ in range(2):
        pack.write_pack(folder, pack="test", seed=1, generator="filaire", version="1.0")
        tables.append((folder / pack.TABLE).read_text(encoding="utf-8"))
        describe = simready.by_class({"part": ("part", "Q1", (1.0, 0.0, 0.0))})
        (copy,) = simready.export_pack(folder, author="me", license="MIT", describe=describe)
    assert tables[0] == tables[1] and len(pack.read_table(folder)) == 1
    assert pack.read_manifest(folder)["files"] == ["part.usda", "part_physx.usda"]
    assert copy.exists() and (copy.parent / simready.PHYSX_PAYLOAD).exists()
    assert copy not in contract.usd_files([folder]) and contract.usd_files([copy]) == [copy]
    assert cli.main([str(folder)]) == 0
    assert "2 OpenUSD files and 1 packs checked" in capsys.readouterr().out


@pytest.mark.parametrize("name", contract.TEST_FOLDERS)
def test_a_pack_leaves_out_what_the_generators_tests_write(tmp_path, capsys, name):
    """A cloth draped by Blender, a scene made for MuJoCo: neither is an asset. After a drop test the
    check refused a sound pack, and a second run listed the draped cloth among its files."""
    folder = _folder_with_a_file(tmp_path)
    left = folder / name / "scenes" / "after.usda"
    left.parent.mkdir(parents=True)
    stage = Usd.Stage.CreateNew(str(left))
    UsdGeom.Cube.Define(stage, "/root/cube")
    stage.GetRootLayer().Save()
    pack.write_pack(folder, pack="test", seed=1, generator="filaire", version="1.0")
    assert pack.read_manifest(folder)["files"] == ["part.usda"]
    assert cli.main([str(folder)]) == 0
    assert "1 OpenUSD files and 1 packs checked" in capsys.readouterr().out
    assert cli.main([str(left)]) == 1  # given by its name, it is checked


def test_the_command_line_names_a_path_that_does_not_exist(tmp_path, capsys):
    folder = _folder_with_a_file(tmp_path)
    assert cli.main([str(folder), str(tmp_path / "nothing")]) == 1
    printed = capsys.readouterr()
    assert f"{tmp_path / 'nothing'}: not found" in printed.err
    assert "1 OpenUSD files" in printed.out and "1 with issues" in printed.out


def test_the_command_line_checks_files_of_any_generator_or_of_one(tmp_path, capsys):
    folder = _folder_with_a_file(tmp_path, "quincaillerie")
    assert cli.main([str(folder)]) == 0
    assert cli.main([str(folder)], "quincaillerie", "1.0") == 0
    assert cli.main([str(folder)], "granulaire", "1.0") == 1
    assert "not 'granulaire'" in capsys.readouterr().out
    assert cli.main([]) == 2


def test_the_ground_follows_the_contract(tmp_path):
    folder = _folder_with_a_file(tmp_path)
    stage = Usd.Stage.Open(str(folder / "part.usda"))
    assert ground.conformance(stage) == []
    assert ground.read_ground(stage)["top"] == pytest.approx(0.0, abs=1e-6)
    g = stage.GetPrimAtPath(ground.GROUND_PATH)
    assert contract.labels(g) == [ground.GROUND_LABEL]
    look, _ = UsdShade.MaterialBindingAPI(g).ComputeBoundMaterial()
    assert str(look.GetPath()) == ground.GROUND_MATERIAL_PATH and look.GetSurfaceOutput().HasConnectedSource()
    assert contract.labels(look.GetPrim(), contract.MATERIAL_LABEL) == [ground.GROUND_MATERIAL_LABEL]


def test_every_material_says_what_it_is_made_of():
    """Section 5: a Material carries semantics:labels:material, one word."""
    from pxr import UsdShade

    stage, prim = _one_asset()
    mat = UsdShade.Material.Define(stage, "/World/Part/Looks/steel")
    assert contract.unlabelled_materials(stage) == ["/World/Part/Looks/steel"]
    assert contract.conformance(stage) == []  # optional in contract 1
    contract.write_material_label(mat, "steel")
    assert contract.unlabelled_materials(stage) == []
    assert contract.labels(mat.GetPrim(), contract.MATERIAL_LABEL) == ["steel"]
    with pytest.raises(ValueError, match="material label"):
        contract.write_material_label(mat, "zinc plated steel")
