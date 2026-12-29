"""A Primvaria file, with its PhysX layer, as the plain text that runner.cpp reads.

PhysX reads no OpenUSD by itself. NVIDIA's importer does (ovphysx, open source, in the same
repository as the PhysX SDK), but it runs with NVIDIA's own packages. This reads the file with
usd-core instead and applies that importer's rules, so that the SDK gets what it would get from it:

- bodies: pose, mass, centre of mass and inertia as the file gives them, or the last two from the
  colliders where it gives the mass alone (an inertia of 0), `PhysxRigidBodyAPI`'s iterations and
  depenetration speed;
- colliders: capsule, box, sphere, cylinder, plane, convex hull, with `PhysxCollisionAPI`'s offsets;
  an offset the file does not give is written as -1, for the runner to size from the shape and the
  step. A hull is cooked from the mesh's own points, its scale put on it afterwards: in the units of
  those points PhysX drops what stands out of the hull by less than 0.0007, and a hull whose three
  extents are at most half `physxConvexHullCollision:minThickness` (0.001) becomes a cube of that
  side;
- an articulation: rooted at the centre of its chain, the joints turned so that each goes from a
  parent to its child (and their angles and limits with them), a joint free about three axes as a
  spherical one with a drive and an armature per axis, the starting angles as a rotation vector.

One line per thing, lengths in metres, angles in radians, poses as x y z qx qy qz qw:

    body INDEX ARTICULATION(-1: free) POSE MASS(0: held in place) COM(3) INERTIA(3) AXES(4)
         DEPENETRATION(0: none) ITERATIONS(2)
    articulation INDEX ROOT ITERATIONS(2) HELD(0 or 1)
    joint ARTICULATION(-1: of two free bodies) PARENT CHILD KIND POSE POSE AXIS...
          KIND: fixed, revolute, prismatic or spherical
          an AXIS: STIFFNESS DAMPING ARMATURE POSITION LIMITED(0 or 1) LOWER UPPER TARGET
    shape BODY(-1: fixed in the world) POSE CONTACT REST STATIC DYNAMIC RESTITUTION KIND SIZE...
          KIND SIZE: capsule RADIUS HALF, cylinder RADIUS HALF, sphere RADIUS, box HALF(3), plane,
          hull SCALE(3) VERTICES(at most) COUNT POINTS...

A test may add lines of its own (fits.py does):

    turn BODY AXIS(3) SPEED TORQUE            turn a body about an axis of the world, free otherwise
    push BODY AXIS(3) SPEED FORCE [T PULL]    push it along the axis and nowhere else; from T s on, back
    gpu                                       cook hulls with the limits PhysX has on a GPU

    python scripts/physx_sdk/scene.py file_physx.usda scene.txt [--hold seg_000]
"""

from __future__ import annotations

import argparse
import math
from collections import defaultdict
from itertools import product
from pathlib import Path

from pxr import Gf, Usd, UsdGeom, UsdPhysics, UsdShade

DEGREE = math.pi / 180
FRICTION = 0.5, 0.5, 0.0  # static, dynamic, restitution of a collider with no material: PhysX's importer
TO_X = {  # turns x onto the axis a capsule, a cylinder, a plane or a joint is given about
    "X": Gf.Quatd(1, 0, 0, 0),
    "Y": Gf.Rotation(Gf.Vec3d(1, 0, 0), Gf.Vec3d(0, 1, 0)).GetQuat(),
    "Z": Gf.Rotation(Gf.Vec3d(1, 0, 0), Gf.Vec3d(0, 0, 1)).GetQuat(),
}


def _text(*values) -> str:
    return " ".join(repr(float(v)) for v in values)


def _quaternion(q) -> list[float]:
    q = Gf.Quatd(q)
    return [*q.GetImaginary(), q.GetReal()]


def _pose(matrix: Gf.Matrix4d, axis: str = "X") -> list[float]:
    m = matrix.RemoveScaleShear()
    return [*m.ExtractTranslation(), *_quaternion(m.ExtractRotationQuat() * TO_X[axis])]


def _value(prim, name: str, otherwise):
    attribute = prim.GetAttribute(name)
    value = attribute.Get() if attribute else None
    return otherwise if value is None else value


def _friction(prim) -> tuple[float, float, float]:
    material, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")
    if not material or not material.GetPrim().HasAPI(UsdPhysics.MaterialAPI):
        return FRICTION
    m = UsdPhysics.MaterialAPI(material.GetPrim())
    return (m.GetStaticFrictionAttr().Get() or 0.0, m.GetDynamicFrictionAttr().Get() or 0.0,
            m.GetRestitutionAttr().Get() or 0.0)  # fmt: skip


def _hull(prim, scale) -> str:
    """A mesh's points and scale, as the importer hands them to PhysX."""
    points = [tuple(map(float, p)) for p in UsdGeom.Mesh(prim).GetPointsAttr().Get()]
    low, high = ([f(p[i] for p in points) for i in range(3)] for f in (min, max))
    extents = [h - g for g, h in zip(low, high, strict=True)]
    thickness = max(_value(prim, "physxConvexHullCollision:minThickness", 0.001), 0.011 * max(extents))
    if max(extents) <= thickness / 2:  # too small for the importer: a cube
        centre = [(g + h) / 2 for g, h in zip(low, high, strict=True)]
        points = [tuple(c + s * thickness / 2 for c, s in zip(centre, corner, strict=True))
                  for corner in product((-1, 1), repeat=3)]  # fmt: skip
    limit = min(64, max(8, _value(prim, "physxConvexHullCollision:hullVertexLimit", 64)))
    return f"hull {_text(*scale)} {limit} {len(points)} {_text(*(x for p in points for x in p))}"


def _shape(prim, matrix: Gf.Matrix4d) -> str:
    """A collider in the frame of its body: pose, offsets, friction and size."""
    contact = _value(prim, "physxCollision:contactOffset", -1.0)
    rest = _value(prim, "physxCollision:restOffset", 0.0)
    settings = _text(contact if math.isfinite(contact) else -1, rest if math.isfinite(rest) else 0,
                     *_friction(prim))  # fmt: skip
    scale = [matrix.GetRow3(i).GetLength() for i in range(3)]
    axis = _value(prim, "axis", "Z")
    along = scale["XYZ".index(axis)]
    across = max(s for s, a in zip(scale, "XYZ", strict=True) if a != axis)
    pose = _text(*_pose(matrix, axis if prim.IsA(UsdGeom.Plane) or prim.HasAttribute("axis") else "X"))
    if prim.IsA(UsdGeom.Capsule):
        c = UsdGeom.Capsule(prim)
        size = c.GetRadiusAttr().Get() * across, c.GetHeightAttr().Get() * along / 2
        return f"{pose} {settings} capsule {_text(*size)}"
    if prim.IsA(UsdGeom.Cylinder):
        c = UsdGeom.Cylinder(prim)
        size = c.GetRadiusAttr().Get() * across, c.GetHeightAttr().Get() * along / 2
        return f"{pose} {settings} cylinder {_text(*size)}"
    if prim.IsA(UsdGeom.Plane):
        return f"{pose} {settings} plane"
    if prim.IsA(UsdGeom.Sphere):
        return f"{pose} {settings} sphere {_text(UsdGeom.Sphere(prim).GetRadiusAttr().Get() * max(scale))}"
    if prim.IsA(UsdGeom.Cube):
        half = UsdGeom.Cube(prim).GetSizeAttr().Get() / 2
        return f"{pose} {settings} box {_text(*(half * s for s in scale))}"
    approximation = UsdPhysics.MeshCollisionAPI(prim).GetApproximationAttr().Get()
    if prim.IsA(UsdGeom.Mesh) and approximation == "convexHull":
        return f"{pose} {settings} {_hull(prim, scale)}"
    raise SystemExit(f"{prim.GetPath()}: a {prim.GetTypeName()} ({approximation}) collider is not handled")


def _axes(joint, forward: bool) -> tuple[str, list[float]]:
    """The PhysX type of a joint, and of each axis it may turn or slide along: the drive, the armature,
    the starting position and the limits, all from the parent's side."""
    prim, sign = joint.GetPrim(), 1 if forward else -1

    def one(name: str, unit: float, limits) -> list[float]:
        stiffness = _value(prim, f"drive:{name}:physics:stiffness", 0.0) / unit
        damping = _value(prim, f"drive:{name}:physics:damping", 0.0) / unit
        armature = _value(prim, f"physxJointAxis:{name}:armature", 0.0)
        start = sign * _value(prim, f"state:{name}:physics:position", 0.0) * unit
        target = sign * _value(prim, f"drive:{name}:physics:targetPosition", 0.0) * unit
        low, high = ((x if x is not None and math.isfinite(x) else None) for x in limits)
        if low is None or high is None:
            return [stiffness, damping, armature, start, 0, 0, 0, target]
        low, high = sorted((sign * low * unit, sign * high * unit))
        return [stiffness, damping, armature, start, 1, low, high, target]

    if prim.IsA(UsdPhysics.FixedJoint):
        return "fixed", []
    if prim.IsA(UsdPhysics.RevoluteJoint):
        j = UsdPhysics.RevoluteJoint(prim)
        return "revolute", one("angular", DEGREE, (j.GetLowerLimitAttr().Get(), j.GetUpperLimitAttr().Get()))
    if prim.IsA(UsdPhysics.PrismaticJoint):
        j = UsdPhysics.PrismaticJoint(prim)
        return "prismatic", one("linear", 1.0, (j.GetLowerLimitAttr().Get(), j.GetUpperLimitAttr().Get()))
    axes = []
    for name in ("rotX", "rotY", "rotZ"):
        limits = [_value(prim, f"limit:{name}:physics:{end}", None) for end in ("low", "high")]
        axes += one(name, DEGREE, limits)
    return "spherical", axes


def _hinge(joint, end: int) -> list[float]:
    """A joint's frame on one of its two bodies, with its axis along x."""
    where = (joint.GetLocalPos0Attr, joint.GetLocalPos1Attr)[end]().Get()
    turn = Gf.Quatd((joint.GetLocalRot0Attr, joint.GetLocalRot1Attr)[end]().Get())
    hinged = joint.GetPrim().IsA(UsdPhysics.RevoluteJoint) or joint.GetPrim().IsA(UsdPhysics.PrismaticJoint)
    axis = joint.GetPrim().GetAttribute("physics:axis").Get() if hinged else "X"
    return [*where, *_quaternion(turn * TO_X[axis])]


def write(source: Path, target: Path, hold: str | None = None) -> dict:
    """Write `source` as text. `hold` keeps the link of that name in place: it becomes the root of its
    articulation, fixed. Returns the paths of the bodies, in the order of the runner's output."""
    stage = Usd.Stage.Open(str(source))
    if UsdGeom.GetStageMetersPerUnit(stage) != 1.0 or UsdGeom.GetStageUpAxis(stage) != "Z":
        raise SystemExit(f"{source}: metres and Z up are expected")
    place = UsdGeom.XformCache()
    prims = list(Usd.PrimRange.Stage(stage, Usd.TraverseInstanceProxies()))
    bodies = [p for p in prims if p.HasAPI(UsdPhysics.RigidBodyAPI)
              and UsdPhysics.RigidBodyAPI(p).GetRigidBodyEnabledAttr().Get() is not False
              and not UsdPhysics.RigidBodyAPI(p).GetKinematicEnabledAttr().Get()]  # fmt: skip
    index = {p.GetPath(): i for i, p in enumerate(bodies)}
    joints = [UsdPhysics.Joint(p) for p in prims if p.IsA(UsdPhysics.Joint)]
    near = defaultdict(list)
    for j in joints:
        a, b = (r().GetTargets() for r in (j.GetBody0Rel, j.GetBody1Rel))
        if not (a and b and a[0] in index and b[0] in index):
            raise SystemExit(f"{j.GetPath()}: a joint to the world is not handled here")
        near[index[a[0]]].append((index[b[0]], j, True))
        near[index[b[0]]].append((index[a[0]], j, False))

    def far(i: int) -> tuple[int, int]:  # the longest way from a link to the end of its chain
        steps, queue = {i: 0}, [i]
        for k in queue:
            for n, *_ in near[k]:
                if n not in steps:
                    steps[n] = steps[k] + 1
                    queue.append(n)
        return max(steps.values()), -len(near[i])

    lines, chain, turned = [], {}, []
    for top in (p for p in prims if p.HasAPI(UsdPhysics.ArticulationRootAPI)):
        links = [index[p.GetPath()] for p in Usd.PrimRange(top) if p.GetPath() in index]
        held = next((i for i in links if bodies[i].GetName() == hold), None)
        root = min(links, key=far) if held is None else held
        number = len({*chain.values()})
        counts = (_value(top, "physxArticulation:solverPositionIterationCount", 32),
                  _value(top, "physxArticulation:solverVelocityIterationCount", 1))  # fmt: skip
        lines.append(f"articulation {number} {root} {counts[0]} {counts[1]} {int(held is not None)}")
        chain[root], queue = number, [root]
        for k in queue:
            for n, j, forward in near[k]:
                if n in chain:
                    continue
                chain[n] = number
                queue.append(n)
                kind, axes = _axes(j, forward)
                ends = _hinge(j, 0 if forward else 1) + _hinge(j, 1 if forward else 0)
                turned.append(f"joint {number} {k} {n} {kind} {_text(*ends)} {_text(*axes)}".rstrip())
    for j in joints:
        a, b = (index[r().GetTargets()[0]] for r in (j.GetBody0Rel, j.GetBody1Rel))
        if a not in chain and b not in chain:
            kind, axes = _axes(j, True)
            turned.append(
                f"joint -1 {a} {b} {kind} {_text(*_hinge(j, 0), *_hinge(j, 1))} {_text(*axes)}".rstrip()
            )
    if len(turned) != len(joints):
        raise SystemExit(
            f"{source}: {len(joints) - len(turned)} joints close a loop, which is not handled here"
        )

    for i, prim in enumerate(bodies):
        m = UsdPhysics.MassAPI(prim)
        inertia, centre, axes = (a.Get() if a.HasAuthoredValue() else None for a in (
            m.GetDiagonalInertiaAttr(), m.GetCenterOfMassAttr(), m.GetPrincipalAxesAttr()))  # fmt: skip
        if inertia is None and centre is not None:
            raise SystemExit(f"{prim.GetPath()}: a centre of mass without an inertia is not handled here")
        lines.append(f"body {i} {chain.get(i, -1)} " + _text(
            *_pose(place.GetLocalToWorldTransform(prim)), m.GetMassAttr().Get(), *(centre or (0, 0, 0)),
            *(inertia or (0, 0, 0)), *_quaternion(axes or Gf.Quatf(1)),
            _value(prim, "physxRigidBody:maxDepenetrationVelocity", 0.0),
        ) + f" {_value(prim, 'physxRigidBody:solverPositionIterationCount', 16)}"
            f" {_value(prim, 'physxRigidBody:solverVelocityIterationCount', 1)}")  # fmt: skip
    for prim in prims:
        if not prim.HasAPI(UsdPhysics.CollisionAPI):
            continue
        if UsdPhysics.CollisionAPI(prim).GetCollisionEnabledAttr().Get() is False:
            continue
        body = prim
        while body and body.GetPath() not in index:
            body = body.GetParent()
        matrix = place.GetLocalToWorldTransform(prim)
        if body:
            matrix = matrix * place.GetLocalToWorldTransform(body).RemoveScaleShear().GetInverse()
        lines.append(f"shape {index[body.GetPath()] if body else -1} {_shape(prim, matrix)}")
    Path(target).write_text("\n".join(lines + turned) + "\n", encoding="utf-8")
    return {"bodies": [str(p.GetPath()) for p in bodies], "joints": len(joints)}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--hold", metavar="NAME", help="the body to hold in place (seg_000: a cable's end)")
    args = parser.parse_args(argv)
    found = write(args.source, args.target, args.hold)
    print(f"{args.target}: {len(found['bodies'])} bodies, {found['joints']} joints")


if __name__ == "__main__":
    main()
