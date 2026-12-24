"""The exported MuJoCo model says what the OpenUSD file says, once MuJoCo has compiled it.

Every body, collider, joint and cloth of a few files of each generator, read again from the file by
code that shares nothing with the exporter: pose, mass, centre of mass, inertia, the extent and the
friction of the colliders; for each joint, its anchor, its axis, its spring, its rest, its limits;
for a cloth, its stiffnesses, mass and friction. No reference value is kept here: a preset that
changes passes, a value lost or altered on the way to MuJoCo fails.
"""

import math
import re
from pathlib import Path

import numpy as np
import pytest
from pxr import Usd, UsdGeom, UsdPhysics, UsdShade

granulaire = pytest.importorskip("granulaire")
maillage = pytest.importorskip("maillage")
filaire = pytest.importorskip("filaire")
quincaillerie = pytest.importorskip("quincaillerie")
mujoco = pytest.importorskip("mujoco")

from primvaria.mjcf import to_mjcf  # noqa: E402

DEG = math.pi / 180
ROTATIONS = ("rotX", "rotY", "rotZ")
CASES = {
    "grains": lambda out: granulaire.write_outputs(
        granulaire.generate_scene("crushed_gravel", shapes=2, copies=1), out
    ),
    "cloth": lambda out: maillage.write_outputs(
        maillage.generate_scene("tea_towel", count=1, vertices=200), out
    ),
    # a latch on a revolute joint and a ferrule on a sprung slide; a sleeve held by dry friction; a coil
    "fiber_lc": lambda out: _cable("fiber_lc", out),
    "bnc_coax": lambda out: _cable("bnc_coax", out),
    "coiled_handset": lambda out: _cable("coiled_handset", out),
    "nut": lambda out: _part("ISO4032_*", out, "nut", "M6"),
    "holder_aa": lambda out: _part("Holder_*", out, "cell", "AA", with_=["holder"]),
    # its clip's spring rests below the stop that holds the clip
    "holder_cr2032": lambda out: _part("Holder_*", out, "cell", "CR2032", with_=["holder"]),
    "cell_cr2032": lambda out: _part("Cell_*", out, "cell", "CR2032"),
}


def _cable(preset, out):
    return filaire.write_outputs(filaire.generate_scene(preset, count=1, seed=1, length=0.4), out)


def _part(pattern, out, *what, **more):
    parts = quincaillerie.resolve(*what, **more)
    made = quincaillerie.generate(parts, str(out), "part", count=1, seed=1, detail="low", defect_rate=0)
    return next(
        f
        for f in sorted((Path(made.out_dir) / "assets").glob(pattern))
        if not f.stem.endswith(("_physx", "_newton"))
    )


def _file(made) -> Path:
    if made.is_file():
        return made
    engine = ("_physx", "_newton", "_omniphysics")
    return next(f for f in sorted(made.glob("*_*.usdc")) if not f.stem.endswith(engine))


# ------------------------------------------------------------------ reading the file


def _rotation(q) -> np.ndarray:
    w, (x, y, z) = q.GetReal(), q.GetImaginary()
    if not any((w, x, y, z)):
        return np.eye(3)  # the schema's fallback: no rotation written
    out = np.zeros(9)
    mujoco.mju_quat2Mat(out, np.array([w, x, y, z], float))
    return out.reshape(3, 3)


class _File:
    def __init__(self, stage):
        self.stage, self.cache = stage, UsdGeom.XformCache()
        self.prims = list(stage.Traverse())
        self.bodies = [p for p in self.prims if p.HasAPI(UsdPhysics.RigidBodyAPI)]

    def world(self, prim):
        """Rotation and origin of a prim in the world (a static world for no prim)."""
        if prim is None:
            return np.eye(3), np.zeros(3)
        M = self.cache.GetLocalToWorldTransform(prim)
        return np.array(M.RemoveScaleShear())[:3, :3].T, np.array(M.ExtractTranslation())

    def points(self, prim) -> np.ndarray:
        """Points on the surface of a collider, in the world: enough for its extent."""
        circle = np.linspace(0, 2 * np.pi, 65)[:-1]
        if prim.IsA(UsdGeom.Mesh):
            P = np.array(UsdGeom.Mesh(prim).GetPointsAttr().Get(), float)
        elif prim.IsA(UsdGeom.Cube):
            h = UsdGeom.Cube(prim).GetSizeAttr().Get() / 2
            P = np.array([[x, y, z] for x in (-h, h) for y in (-h, h) for z in (-h, h)], float)
        else:
            round_ = UsdGeom.Capsule(prim) if prim.IsA(UsdGeom.Capsule) else UsdGeom.Cylinder(prim)
            r, h = round_.GetRadiusAttr().Get(), round_.GetHeightAttr().Get() / 2
            ring = np.c_[r * np.cos(circle), r * np.sin(circle)]
            P = np.concatenate([np.c_[ring, np.full(len(circle), z)] for z in (-h, h)])
            if prim.IsA(UsdGeom.Capsule):
                P = np.r_[P, [[0, 0, h + r], [0, 0, -h - r]]]
            P = np.roll(P, "XYZ".index(round_.GetAxisAttr().Get()) + 1, axis=1)
        M = np.array(self.cache.GetLocalToWorldTransform(prim))
        return (np.c_[P, np.ones(len(P))] @ M)[:, :3]

    def colliders(self, body) -> list:
        """A body's own colliders, without those of a body under it."""
        found, walk = [], iter(Usd.PrimRange(body))
        for p in walk:
            if p != body and p.HasAPI(UsdPhysics.RigidBodyAPI):
                walk.PruneChildren()
            elif p.HasAPI(UsdPhysics.CollisionAPI):
                found.append(p)
        return found

    def friction(self, prim) -> float:
        material = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")[0]
        return UsdPhysics.MaterialAPI(material.GetPrim()).GetDynamicFrictionAttr().Get()

    def degrees_of_freedom(self, joint) -> list:
        """(axis, rotation or not, stiffness, damping, target, low, high) of each, in SI units."""
        if joint.IsA(UsdPhysics.RevoluteJoint) or joint.IsA(UsdPhysics.PrismaticJoint):
            turns = joint.IsA(UsdPhysics.RevoluteJoint)
            j = UsdPhysics.RevoluteJoint(joint) if turns else UsdPhysics.PrismaticJoint(joint)
            drive = UsdPhysics.DriveAPI(joint, "angular" if turns else "linear")
            found = [
                (
                    j.GetAxisAttr().Get(),
                    turns,
                    drive,
                    j.GetLowerLimitAttr().Get(),
                    j.GetUpperLimitAttr().Get(),
                )
            ]
        else:
            found = []
            for dof in ("transX", "transY", "transZ", *ROTATIONS):
                limit, low, high = UsdPhysics.LimitAPI.Get(joint, dof), None, None
                if limit and limit.GetLowAttr().HasAuthoredValue():
                    low, high = limit.GetLowAttr().Get(), limit.GetHighAttr().Get()
                    if low > high:
                        continue  # locked
                found.append((dof[-1], dof in ROTATIONS, UsdPhysics.DriveAPI.Get(joint, dof), low, high))
        out = []
        for axis, turns, drive, low, high in found:
            u = DEG if turns else 1.0  # angular drives are per degree, revolute limits in degrees
            k, c, target = (
                (a.Get() or 0.0) if drive else 0.0
                for a in (drive.GetStiffnessAttr(), drive.GetDampingAttr(), drive.GetTargetPositionAttr())
            )
            limits = None if low is None or not math.isfinite(low + high) else (low * u, high * u)
            out.append(("XYZ".index(axis), turns, k / u, c / u, target * u, limits))
        return out


def _extent(m, d, geoms) -> np.ndarray:
    circle = np.linspace(0, 2 * np.pi, 65)[:-1]
    points = []
    for g in geoms:
        size, kind = m.geom_size[g], m.geom_type[g]
        if kind == mujoco.mjtGeom.mjGEOM_MESH:
            i = m.geom_dataid[g]
            P = m.mesh_vert[m.mesh_vertadr[i] : m.mesh_vertadr[i] + m.mesh_vertnum[i]]
        elif kind == mujoco.mjtGeom.mjGEOM_BOX:
            P = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]) * size
        else:
            r, h = size[0], size[1]
            ring = np.c_[r * np.cos(circle), r * np.sin(circle)]
            P = np.concatenate([np.c_[ring, np.full(len(circle), z)] for z in (-h, h)])
            if kind == mujoco.mjtGeom.mjGEOM_CAPSULE:
                P = np.r_[P, [[0, 0, h + r], [0, 0, -h - r]]]
        points.append(P @ d.geom_xmat[g].reshape(3, 3).T + d.geom_xpos[g])
    P = np.concatenate(points)
    return np.r_[P.min(0), P.max(0)]


def _tensor(moments, R) -> np.ndarray:
    return R @ np.diag(moments) @ R.T


# ------------------------------------------------------------------ comparing


@pytest.fixture(scope="module", params=list(CASES))
def pair(request, tmp_path_factory):
    """(the file, the compiled model at the pose of the file, {body prim path: body id}, the MJCF)"""
    stage = Usd.Stage.Open(str(_file(CASES[request.param](tmp_path_factory.mktemp(request.param)))))
    xml = to_mjcf(stage)
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    mujoco.mj_kinematics(m, d)
    mujoco.mj_comPos(m, d)
    file, ids, free = _File(stage), {}, set(range(1, m.nbody))
    for b in file.bodies:  # names may be numbered: the nearest body of that name
        at = file.world(b)[1]
        named = [i for i in free if m.body(i).name.startswith(b.GetName())]
        ids[b.GetPath()] = min(named, key=lambda i: np.linalg.norm(d.xpos[i] - at))
        free.discard(ids[b.GetPath()])
    return file, m, d, ids, xml


def test_bodies(pair):
    file, m, d, ids, _ = pair
    for b in file.bodies:
        i, (R, at), mass = ids[b.GetPath()], file.world(b), UsdPhysics.MassAPI(b)
        assert d.xpos[i] == pytest.approx(at, abs=1e-8), b.GetPath()
        assert d.xmat[i].reshape(3, 3) == pytest.approx(R, abs=1e-6), b.GetPath()
        assert m.body_mass[i] == pytest.approx(mass.GetMassAttr().Get(), rel=1e-6), b.GetPath()
        if mass.GetDiagonalInertiaAttr().HasAuthoredValue():  # else MuJoCo takes it from the colliders
            com = at + R @ np.array(mass.GetCenterOfMassAttr().Get(), float)
            assert d.xipos[i] == pytest.approx(com, abs=1e-8), b.GetPath()
            moments = np.array(mass.GetDiagonalInertiaAttr().Get(), float)
            said = _tensor(moments, R @ _rotation(mass.GetPrincipalAxesAttr().Get()))
            has = _tensor(m.body_inertia[i], d.ximat[i].reshape(3, 3))
            assert has == pytest.approx(said, abs=1e-4 * moments.max()), b.GetPath()


def test_colliders(pair):
    file, m, d, ids, _ = pair
    for b in file.bodies:
        said = file.colliders(b)
        has = [g for g in range(m.ngeom) if m.geom_bodyid[g] == ids[b.GetPath()] and m.geom_contype[g]]
        assert len(has) == len(said), b.GetPath()
        if said:
            P = np.concatenate([file.points(p) for p in said])
            extent = np.r_[P.min(0), P.max(0)]
            size = (extent[3:] - extent[:3]).max()
            assert _extent(m, d, has) == pytest.approx(extent, abs=1e-3 * size), b.GetPath()
            friction = sorted(file.friction(p) for p in said)
            assert sorted(m.geom_friction[has, 0]) == pytest.approx(friction, rel=1e-6), b.GetPath()


def test_joints(pair):
    file, m, d, ids, _ = pair
    joints = [p for p in file.prims if p.IsA(UsdPhysics.Joint) and not p.IsA(UsdPhysics.FixedJoint)]
    zeros = d.qpos.copy()  # every joint where UsdPhysics counts from: its two frames coincide
    for p in joints:
        joint = UsdPhysics.Joint(p)
        body = file.stage.GetPrimAtPath(joint.GetBody1Rel().GetTargets()[0])
        R, at = file.world(body)
        anchor = at + R @ np.array(joint.GetLocalPos1Attr().Get(), float)
        axes = R @ _rotation(joint.GetLocalRot1Attr().Get())
        has = [j for j in range(m.njnt) if m.jnt_bodyid[j] == ids[body.GetPath()]]
        said = file.degrees_of_freedom(p)
        assert len(has) == len(said), p.GetPath()
        first_turn = True
        for j, (axis, turns, stiffness, damping, target, limits) in zip(has, said, strict=True):
            q, v = m.jnt_qposadr[j], m.jnt_dofadr[j]
            assert d.xanchor[j] == pytest.approx(anchor, abs=1e-8), p.GetPath()
            if first_turn or not turns:  # the second and third hinges turn with the first
                assert d.xaxis[j] == pytest.approx(axes[:, axis], abs=1e-6), p.GetPath()
                first_turn = first_turn and not turns
            assert np.ravel(m.jnt_stiffness[j])[0] == pytest.approx(stiffness, rel=1e-6), p.GetPath()
            assert np.ravel(m.dof_damping[v])[0] >= damping * (1 - 1e-6), p.GetPath()
            zero = m.qpos_spring[q] - target
            assert bool(m.jnt_limited[j]) == (limits is not None), p.GetPath()
            if limits is not None:
                assert m.jnt_range[j] - zero == pytest.approx(limits, abs=1e-6), p.GetPath()
            zeros[q] = zero
    at_zero = mujoco.MjData(m)
    at_zero.qpos[:] = zeros
    mujoco.mj_kinematics(m, at_zero)
    for p in joints:
        joint, frames = UsdPhysics.Joint(p), []
        for body, pos, rot in (
            (joint.GetBody0Rel(), joint.GetLocalPos0Attr(), joint.GetLocalRot0Attr()),
            (joint.GetBody1Rel(), joint.GetLocalPos1Attr(), joint.GetLocalRot1Attr()),
        ):
            i = ids[body.GetTargets()[0]]
            R = at_zero.xmat[i].reshape(3, 3)
            frames.append((at_zero.xpos[i] + R @ np.array(pos.Get(), float), R @ _rotation(rot.Get())))
        assert frames[0][0] == pytest.approx(frames[1][0], abs=1e-6), p.GetPath()  # float32 along a chain
        assert frames[0][1] == pytest.approx(frames[1][1], abs=1e-6), p.GetPath()


def test_cloth(pair):
    file, _, _, _, xml = pair
    for p in file.prims:
        if not p.HasAttribute("maillage:tensileStiffness"):
            continue

        def said(name, prim=p):
            return prim.GetAttribute(f"maillage:{name}").Get()

        def has(tag, name):
            return float(re.search(rf'<{tag}[^>]*\b{name}="([^" ]+)"', xml).group(1))

        E, nu, t = (has("elasticity", n) for n in ("young", "poisson", "thickness"))
        assert E * t == pytest.approx(said("tensileStiffness"), rel=1e-4)
        assert E * t**3 / (12 * (1 - nu**2)) == pytest.approx(said("bendingRigidity"), rel=1e-4)
        assert nu == pytest.approx(said("poissonsRatio"), rel=1e-5)
        assert has("flexcomp", "mass") == pytest.approx(said("mass"), rel=1e-6)
        assert has("contact", "friction") == pytest.approx(said("friction"), rel=1e-5)
