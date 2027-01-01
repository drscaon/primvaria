"""The MuJoCo export (`primvaria mjcf`, src/primvaria/mjcf.py): one MJCF from a generated file.

A file of each generator, and the four composed in one stage, become MuJoCo models that load, keep
the masses of the file and run; a cable's springs rest where its joint frames coincide; grains too
small for MuJoCo are refused at real scale and load in scaled units.
"""

import inspect
import sys
from pathlib import Path

import numpy as np
import pytest
from pxr import Usd, UsdGeom, UsdPhysics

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
    f = filaire.write_outputs(filaire.generate_scene("usb_c", count=1, seed=1, layout="slack"), out / "f")
    c = filaire.write_outputs(filaire.generate_scene("usb_c", count=1, seed=1, layout="coil"), out / "c")
    q = quincaillerie.generate(
        quincaillerie.resolve("screw", "M6", 12, ["nut"]), str(out / "q"), "q", count=1, seed=1, detail="low"
    )
    assets = Path(q.out_dir) / "assets"
    return {
        "grains": next(g.glob("granulaire_*.usdc")),
        "sand": next(s.glob("granulaire_*.usdc")),
        "cloth": next(m.glob("maillage_*.usdc")),
        "cable": next(f.glob("filaire_*.usdc")),
        "coiled": next(c.glob("filaire_*.usdc")),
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


@pytest.mark.parametrize("kind", ["cable", "coiled"])
def test_a_cable_springs_rest_where_its_joint_frames_coincide(files, kind):
    """UsdPhysics: not at the authored pose. Filaire's frames make the shape the file names: straight for
    a slack cable, and the coil itself for a coiled one, since that one is at rest in it."""
    stage = Usd.Stage.Open(str(files[kind]))
    (shape,) = {p.GetAttribute("filaire:restShape").Get() for p in stage.Traverse()} - {None}
    m = model(files[kind])
    d = mujoco.MjData(m)
    segs = [i for i in range(m.nbody) if m.body(i).name.startswith("seg_")]

    def largest_bend():
        mujoco.mj_kinematics(m, d)
        x = np.array([d.xmat[i].reshape(3, 3)[:, 0] for i in segs])
        return np.degrees(np.arccos(np.clip((x[:-1] * x[1:]).sum(1), -1, 1))).max()

    authored = largest_bend()
    assert authored > 1  # degrees
    for j in range(m.njnt):
        if m.jnt_type[j] in (int(mujoco.mjtJoint.mjJNT_HINGE), int(mujoco.mjtJoint.mjJNT_SLIDE)):
            d.qpos[m.jnt_qposadr[j]] = m.qpos_spring[m.jnt_qposadr[j]]
    assert largest_bend() == pytest.approx(0 if shape == "straight" else authored, abs=1e-3)


def test_a_cable_is_written_without_recursion(files):
    """Each segment is inside the one before, up to 400 deep: with one call in another for each, Python 3.11
    stopped near 300."""
    stage = Usd.Stage.Open(str(files["cable"]))
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(len(inspect.stack()) + 150)
    try:
        xml = to_mjcf(stage)
    finally:
        sys.setrecursionlimit(limit)
    assert xml.count("<body ") > 100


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


# ---------------------------------------------------------------- articulated parts


@pytest.fixture(scope="module")
def connectors(tmp_path_factory):
    out = tmp_path_factory.mktemp("connectors")
    return {
        key: filaire.write_outputs(filaire.generate_scene(preset, count=1, seed=1), out / key)
        for key, preset in (("rj45", "ethernet"), ("bnc", "bnc_coax"))
    }


def exported_settings(folder):
    """Solver settings and joints as the export writes them, for a cable file and its sockets."""
    cable = mujoco.MjModel.from_xml_string(to_mjcf(Usd.Stage.Open(str(next(folder.glob("filaire_*.usdc"))))))
    joints = {}
    for j in range(cable.njnt):
        if cable.jnt_type[j] in (int(mujoco.mjtJoint.mjJNT_HINGE), int(mujoco.mjtJoint.mjJNT_SLIDE)):
            joints.setdefault(cable.joint(j).name, j)
    return cable, joints


def test_a_joints_dry_friction_is_exported(connectors):
    """The BNC sleeve's friction (filaire:jointFriction) holds it where it is turned."""
    m, joints = exported_settings(connectors["bnc"])
    j = joints["SleeveJoint"]
    assert m.dof_frictionloss[m.jnt_dofadr[j]] == pytest.approx(1e-3)


def test_connectors_get_the_settings_of_filaires_fit_checks(connectors):
    from primvaria.mjcf import FINE_IMPRATIO, FINE_TIMESTEP

    m, _ = exported_settings(connectors["rj45"])
    assert m.opt.timestep == pytest.approx(FINE_TIMESTEP) and m.opt.impratio == FINE_IMPRATIO
    assert m.geom_solref[0][0] == pytest.approx(5e-4)


def test_an_exported_rj45_latches_holds_89_n_and_releases_by_filaires_check(connectors):
    """Filaire's own latch check (push in, let go, pull 89 N, press the latch and pull), run with the
    time step, contacts, armature and limits the exported MJCF holds."""
    from dataclasses import replace

    import filaire.sim.checks as ck
    from filaire import rj45
    from filaire.sim.usd_reader import cable_paths, read_cable, read_sockets

    folder = connectors["rj45"]
    m, joints = exported_settings(folder)
    latch = joints["LatchJoint"]
    stage = Usd.Stage.Open(str(next(folder.glob("filaire_*.usdc"))))
    body = read_cable(stage, cable_paths(stage)[0], {"a": "rj45_plug"}).ends["a"][0]
    plug = replace(body, hulls=body.mate_hulls)
    plug.moving = body.moving
    original = mujoco.MjSpec.compile

    def compile_(spec):
        spec.option.timestep, spec.option.impratio = m.opt.timestep, m.opt.impratio
        for g in spec.geoms:
            g.solref, g.solimp = list(m.geom_solref[0]), list(m.geom_solimp[0])
        for j in spec.joints:
            if j.name != "slide":
                j.armature = float(m.dof_armature[m.jnt_dofadr[latch]])
                j.solref_limit, j.solimp_limit = list(m.jnt_solref[latch]), list(m.jnt_solimp[latch])
        return original(spec)

    mujoco.MjSpec.compile = compile_
    try:
        r = ck.latch_check(
            plug, read_sockets(folder / "sockets.usdc")["rj45"]["hulls"], pull=rj45.LATCHED_MIN
        )
    finally:
        mujoco.MjSpec.compile = original
    assert r["passed"], r


def test_a_receptacle_without_moving_parts_gets_the_same_contacts_as_its_plug(connectors):
    """Both sides of a mating need the same contacts: MuJoCo mixes the two geoms' settings."""
    from primvaria.mjcf import FINE_TIMESTEP

    jack = mujoco.MjModel.from_xml_string(to_mjcf(Usd.Stage.Open(str(connectors["rj45"] / "sockets.usdc"))))
    assert jack.njnt == 0
    assert jack.opt.timestep == pytest.approx(FINE_TIMESTEP) and jack.geom_solref[0][0] == pytest.approx(5e-4)


def _holder(cell, out):
    q = quincaillerie.generate(
        quincaillerie.resolve("cell", cell, None, ["holder"]), str(out), "c", count=1, seed=1, detail="low"
    )
    return model(next((Path(q.out_dir) / "assets").glob(f"Holder_{cell}_000.usd*")))


def test_holders_get_the_settings_of_quincaillerie_insertion_check(tmp_path):
    from primvaria.mjcf import FINE_TIMESTEP, HOLDER_SOLREF

    m = _holder("AA", tmp_path)
    assert m.opt.timestep == pytest.approx(FINE_TIMESTEP)
    assert m.geom_solref[0][0] == pytest.approx(float(HOLDER_SOLREF.split()[0])) and m.geom_condim[0] == 4


def test_the_clip_of_an_empty_coin_holder_stays_on_its_stop(tmp_path):
    """Its spring would rest 7 degrees below the stop, which is what presses the clip on a cell. The
    limits were exported from the spring's rest: the clip hung there, in the way of the cell."""
    m = _holder("CR2032", tmp_path)
    m.opt.gravity[:] = 0
    clip = next(j for j in range(m.njnt) if m.jnt_type[j] == mujoco.mjtJoint.mjJNT_HINGE)
    q = m.jnt_qposadr[clip]
    assert np.degrees(m.qpos_spring[q]) < -5
    d = mujoco.MjData(m)
    while d.time < 0.1:
        mujoco.mj_step(m, d)
    assert abs(np.degrees(d.qpos[q])) < 0.2


def _pushed(pin, block, thickness, force):
    """How deep (m) a dowel pin, held upright 0.5 mm above its block's hole, goes under a push."""
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    for name, file, z in (("block", block, 0.0), ("pin", pin, thickness + 5e-4)):
        UsdGeom.Xform.Define(stage, f"/{name}").AddTranslateOp().Set((0, 0, z))
        stage.DefinePrim(f"/{name}/{name}_part").GetReferences().AddReference(str(file))
    UsdPhysics.RigidBodyAPI(stage.GetPrimAtPath("/block/block_part")).CreateKinematicEnabledAttr(True)
    spec = mujoco.MjSpec.from_string(to_mjcf(stage))
    body = spec.body("pin_part")
    for joint in list(body.joints):
        spec.delete(joint)
    body.add_joint(name="down", type=mujoco.mjtJoint.mjJNT_SLIDE, axis=[0, 0, -1])
    m = spec.compile()
    d = mujoco.MjData(m)
    while d.time < 0.6:
        # at most 50 mm/s, as a robot approaches: the pin does not strike the block
        d.qfrc_applied[0] = np.clip(force * (1 - d.qvel[0] / 0.05), -force, force)
        mujoco.mj_step(m, d)
    return d.qpos[0] - 5e-4


def test_a_dowel_pin_too_wide_for_its_hole_stops_at_the_entry(tmp_path):
    """The micrometres of a fit hold under a push: with MuJoCo's default contacts both pins went in."""
    q = quincaillerie.generate(
        quincaillerie.resolve("pin", "8", 24, ["pin_block"], hole_class="H7"),
        str(tmp_path),
        "p",
        count=6,
        seed=1,
        detail="low",
    )
    assets = Path(q.out_dir) / "assets"

    def read(pattern, attr):
        out = []
        for f in sorted(assets.glob(pattern)):
            if not f.stem.endswith(("_physx", "_newton", "_omniphysics")):
                root = Usd.Stage.Open(str(f))
                out.append((root.GetDefaultPrim().GetAttribute(f"quincaillerie:{attr}").Get(), f))
        return sorted(out)

    pins, holes = read("ISO8734_*", "diameter"), read("PinBlock_*", "holeDiameter")
    thickness = 0.012
    for (pin, pin_file), (hole, hole_file) in ((pins[0], holes[-1]), (pins[-1], holes[0])):
        assert abs(hole - pin) > 2e-6
        depth = _pushed(pin_file, hole_file, thickness, 5.0)
        if hole > pin:
            assert depth > thickness, f"{(hole - pin) * 1e6:.1f} um of clearance: {depth * 1e3:.2f} mm deep"
        else:
            assert depth < 0.25 * thickness, (
                f"{(pin - hole) * 1e6:.1f} um too wide: {depth * 1e3:.2f} mm deep"
            )


def test_cells_and_threads_get_the_same_contacts_on_both_sides(files, tmp_path):
    """MuJoCo mixes the two geoms' settings: a cell needs its holder's, a nut its screw's."""
    from primvaria.mjcf import FINE_SOLREF, FINE_TIMESTEP, HOLDER_SOLREF

    for kind in ("screw", "nut"):
        m = model(files[kind])
        assert m.opt.timestep == pytest.approx(FINE_TIMESTEP)
        assert m.geom_solref[-1][0] == pytest.approx(float(FINE_SOLREF.split()[0]))
    q = quincaillerie.generate(
        quincaillerie.resolve("cell", "AA"), str(tmp_path), "c", count=1, seed=1, detail="low"
    )
    m = model(next((Path(q.out_dir) / "assets").glob("Cell_AA_000.usd*")))
    assert m.geom_solref[0][0] == pytest.approx(float(HOLDER_SOLREF.split()[0])) and m.geom_condim[0] == 4
