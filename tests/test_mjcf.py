"""The MuJoCo export (`primvaria mjcf`, src/primvaria/mjcf.py): one MJCF from a generated file.

A file of each generator, and the four composed in one stage, become MuJoCo models that load, keep
the masses of the file and run; a cable's springs rest at the straight cable, where its joint frames
coincide; grains too small for MuJoCo are refused at real scale and load in scaled units.
"""

from pathlib import Path

import numpy as np
import pytest
from pxr import Usd, UsdPhysics

granulaire = pytest.importorskip("granulaire")
maillage = pytest.importorskip("maillage")
filaire = pytest.importorskip("filaire")
quincaillerie = pytest.importorskip("quincaillerie")
mujoco = pytest.importorskip("mujoco")

from primvaria.cli import main  # noqa: E402
from primvaria.compose import compose  # noqa: E402
from primvaria.mjcf import ExportError, export, to_mjcf  # noqa: E402


@pytest.fixture(scope="module")
def files(tmp_path_factory):
    out = tmp_path_factory.mktemp("mjcf")
    g = granulaire.write_outputs(granulaire.generate_scene("crushed_gravel", shapes=2, copies=2), out / "g")
    s = granulaire.write_outputs(granulaire.generate_scene("beach_sand", shapes=2, copies=1), out / "s")
    m = maillage.write_outputs(maillage.generate_scene("tea_towel", count=1, vertices=300), out / "m")
    f = filaire.write_outputs(filaire.generate_scene("usb_c", count=1, seed=1), out / "f")
    q = quincaillerie.generate(
        quincaillerie.resolve("screw", "M6", 12, ["nut"]), str(out / "q"), "q", count=1, seed=1, detail="low"
    )
    assets = Path(q.out_dir) / "assets"
    return {
        "grains": next(g.glob("granulaire_*.usdc")),
        "sand": next(s.glob("granulaire_*.usdc")),
        "cloth": next(m.glob("maillage_*.usdc")),
        "cable": next(f.glob("filaire_*.usdc")),
        "screw": next(assets.glob("ISO4017_*_000.usdc")),
        "nut": next(assets.glob("ISO4032_*_000.usdc")),
        "out": out,
    }


def model(path, **kw):
    return mujoco.MjModel.from_xml_string(to_mjcf(Usd.Stage.Open(str(path)), **kw))


def moving_mass(stage) -> float:
    return sum(
        UsdPhysics.MassAPI(p).GetMassAttr().Get() or 0.0
        for p in stage.Traverse()
        if p.HasAPI(UsdPhysics.RigidBodyAPI)
        and not UsdPhysics.RigidBodyAPI(p).GetKinematicEnabledAttr().Get()
    )


@pytest.mark.parametrize("kind", ["grains", "cloth", "cable", "screw", "nut"])
def test_each_generator_exports_a_model_that_loads_runs_and_keeps_the_masses(files, kind):
    path = files[kind]
    m = model(path)
    d = mujoco.MjData(m)
    for _ in range(200):
        mujoco.mj_step(m, d)
    assert np.isfinite(d.qpos).all() and np.isfinite(d.qvel).all()
    if kind == "cloth":
        stage = Usd.Stage.Open(str(path))
        piece = next(p for p in stage.Traverse() if p.HasAttribute("maillage:mass"))
        assert m.nflex == 1
        assert np.isclose(m.body_mass[1:].sum(), piece.GetAttribute("maillage:mass").Get(), rtol=1e-6)
    else:
        assert np.isclose(m.body_mass[1:].sum(), moving_mass(Usd.Stage.Open(str(path))), rtol=1e-6)


def test_a_cable_springs_rest_at_the_straight_cable_not_at_the_authored_pose(files):
    """UsdPhysics: a drive rests where the joint frames coincide; Filaire's frames make a straight cable."""
    m = model(files["cable"])
    d = mujoco.MjData(m)
    segs = [i for i in range(m.nbody) if m.body(i).name.startswith("seg_")]

    def largest_bend():
        mujoco.mj_kinematics(m, d)
        x = np.array([d.xmat[i].reshape(3, 3)[:, 0] for i in segs])
        return np.degrees(np.arccos(np.clip((x[:-1] * x[1:]).sum(1), -1, 1))).max()

    assert largest_bend() > 1  # authored slack
    for j in range(m.njnt):
        if m.jnt_type[j] in (int(mujoco.mjtJoint.mjJNT_HINGE), int(mujoco.mjtJoint.mjJNT_SLIDE)):
            d.qpos[m.jnt_qposadr[j]] = m.qpos_spring[m.jnt_qposadr[j]]
    assert largest_bend() < 1e-3


def test_the_four_generators_composed_in_one_stage_run_together(files, tmp_path):
    stage, _ = compose(
        tmp_path / "composed.usda", [files[k] for k in ("grains", "cloth", "cable", "screw", "nut")], limit=1
    )
    m = mujoco.MjModel.from_xml_string(to_mjcf(stage))
    d = mujoco.MjData(m)
    for _ in range(100):
        mujoco.mj_step(m, d)
    assert m.nflex == 1 and np.isfinite(d.qpos).all()


def test_sand_is_refused_at_real_scale_and_loads_in_scaled_units(files):
    with pytest.raises(ExportError, match="--scale"):
        export(files["sand"], files["out"] / "sand.xml")
    real = Usd.Stage.Open(str(files["sand"]))
    m = model(files["sand"], scale=50)
    assert np.isclose(m.opt.gravity[2], -9.81 * 50)
    assert np.isclose(m.body_mass[1:].sum(), moving_mass(real) * 50**3, rtol=1e-6)


def test_files_with_joints_are_not_scaled(files):
    with pytest.raises(ExportError, match="scaled units"):
        to_mjcf(Usd.Stage.Open(str(files["cable"])), scale=10)


def test_the_command_writes_the_model_beside_each_file_and_skips_engine_layers(files, capsys):
    folder = files["grains"].parent
    assert main(["mjcf", str(folder)]) == 0
    written = sorted(p.name for p in folder.glob("*.xml"))
    assert written == [files["grains"].with_suffix(".xml").name]
    assert main(["mjcf", str(files["sand"])]) == 1
    assert "--scale" in capsys.readouterr().err
