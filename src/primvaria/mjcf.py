"""MuJoCo export: one MJCF file from a generated OpenUSD file, using only what the file says.

Read from the file (UsdPhysics and the contract):

* rigid bodies (``RigidBodyAPI``, ``MassAPI``, ``kinematicEnabled``): a body jointed to another
  rigid body is nested under it, a kinematic body is fixed, any other body gets a free joint;
* colliders: ``Cube`` as a box, ``Cylinder`` and ``Capsule`` as themselves, ``Mesh`` as a mesh,
  which MuJoCo collides through its convex hull (the ``convexHull`` approximation of the files);
* friction from the bound physics material (``physics`` purpose);
* joints: revolute, prismatic, fixed, and generic (D6) joints, whose rotational axes become
  hinges and whose translational axes slides, unless a limit locks them (low above high); drives
  (stiffness, damping, target) become joint springs, limits joint ranges;
* cloth (Maillage): a mesh with ``maillage:tensileStiffness`` becomes a MuJoCo flex shell, with
  the Young's modulus and thickness that give exactly its tensile stiffness and bending rigidity,
  its mass spread over the vertices and its pinned vertices (``pin`` primvar) pinned;
* visual meshes, triangulated, as geoms that do not collide and have no mass, coloured with the
  diffuse colour of their bound material.

Joint frames. A spring's rest is where the two joint frames (``localPos``/``localRot`` in each
body) coincide, as UsdPhysics defines it, not the pose authored in the file: a coiled or slack
cable is not at rest. Bodies are placed in the authored pose (the model loads as the file shows
it) and each spring's reference (``springref``) is the joint value at which the frames coincide,
plus the drive's target. The limits count from where the frames coincide, whatever the target: a
clip's spring may rest below the stop that holds the clip up. For a joint with several rotational
axes the values are the intrinsic X, Y, Z angles of the rotation between the frames, the order in
which MuJoCo applies the hinges.

Units: UsdPhysics angular drives are per degree and revolute limits in degrees; MJCF works in
radians, so angular values are converted.

Numerical additions, not in the file, written in a comment of the exported file:

* revolute and prismatic joints get an armature (added inertia) of ``HINGE_ARMATURE`` kg m² or
  ``SLIDE_ARMATURE`` kg and stiff limits, which keep the springs of the smallest parts (battery
  contacts, latches) stable at the exported time step;
* the axes of generic joints (Filaire's cable links, very stiff and very light) get the armature
  that keeps their highest frequency under 0.3 / time step, and at least critical damping for that
  armature (as Filaire's own MuJoCo model).

None changes a static equilibrium.

Origin: Quincaillerie's, Filaire's and Maillage's MuJoCo checks, which build the same models for
their own tests.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from xml.sax.saxutils import quoteattr

import numpy as np
from pxr import Gf, Usd, UsdGeom, UsdPhysics, UsdShade
from scipy.spatial.transform import Rotation

TIMESTEP = 5e-4  # s: the step of the suite's MuJoCo checks of rigid parts and cables
# Files with articulated parts get the settings the generator that made them checks them with.
# A connector or a receptacle (Filaire: a MateFrame, or joints with filaire: attributes): Filaire's
# fit checks' settings, on both sides of a mating. Their
# contacts are millimetres apart and must hold a latch to 0.2 mm, which MuJoCo's default contacts
# (a 20 ms time constant) do not: a plug pushed with 15 N
# goes tens of millimetres through its receptacle.
# So do Quincaillerie's parts that fit into each other, named by the roles of their mate frames: a
# dowel pin 13 micrometres too wide for its hole stops at the hole's entry with these settings, and
# goes in under 5 N with the default contacts.
FIT_ROLES = frozenset({"pin", "peg", "bore", "male_thread", "female_thread"})
FINE_TIMESTEP = 1e-4
FINE_IMPRATIO = 10
FINE_SOLREF = "0.0005 1"
FINE_SOLIMP = "0.95 0.99 0.0001 0.5 2"
FINE_HINGE_ARMATURE = 1e-8  # a sprung latch arm weighs tens of milligrams: keeps it from chattering
# A holder's spring or clip (Quincaillerie): its insertion check's settings, the fine time step (at
# 0.5 ms a coin cell now and then caught on the corner of its clip) and 2 ms contacts with torsional
# friction, with the rigid parts' armatures. Its cell gets the same.
CELL_ROLES = frozenset({"terminal", "cell_seat"})
HOLDER_SOLREF = "0.002 1"
HOLDER_SOLIMP = "0.95 0.99 0.0002"
SLIDE_ARMATURE = 0.01
HINGE_ARMATURE = 2e-6
DEFAULT_FRICTION = 0.5
MIN_INERTIA = 1e-15  # MuJoCo's mjMINVAL: a moving body below this is refused when the model loads
DEG = math.pi / 180

# cloth (Maillage's MuJoCo model, maillage.sim.mujoco_model)
CLOTH_RADIUS = 0.002  # m, collision radius of the flex
CLOTH_DAMPING = 0.002  # s, Rayleigh damping of the shell elasticity
CLOTH_CONDITION = 3.0  # largest K dt² / vertex mass: above it, MuJoCo's flex solve is ill-conditioned

AXIS_FIX = {
    "X": np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]], float),  # Ry(+90): z -> x
    "Y": np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float),  # Rx(-90): z -> y
    "Z": np.eye(3),
}
AXES = {"X": 0, "Y": 1, "Z": 2}
UNIT = np.eye(3)


class ExportError(ValueError):
    """The file cannot be written as MJCF faithfully."""


def _num(v) -> str:
    """Numbers for MJCF; values below 1e-15 written as 0 (MuJoCo's parser rejects some tiny exponents)."""
    v = np.ravel(np.asarray(v, float))
    v = np.where(np.abs(v) < 1e-15, 0.0, v)
    return " ".join(f"{x:.9g}" for x in v)


def _quat(R: np.ndarray) -> np.ndarray:
    """Rotation matrix (column convention) -> unit quaternion w x y z."""
    x, y, z, w = Rotation.from_matrix(R).as_quat()
    return np.array([w, x, y, z])


def _rot(q) -> np.ndarray:
    """Gf quaternion (or None, or the schema's zero fallback) -> rotation matrix (column convention)."""
    if q is None:
        return np.eye(3)
    w, (x, y, z) = q.GetReal(), q.GetImaginary()
    if not any((w, x, y, z)):
        return np.eye(3)
    return Rotation.from_quat([x, y, z, w]).as_matrix()


def _split(M: Gf.Matrix4d) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Gf.Matrix4d (row-vector convention) -> rotation (column convention), translation, scale."""
    tr = Gf.Transform()
    tr.SetMatrix(M)
    return _rot(tr.GetRotation().GetQuat()), np.array(tr.GetTranslation()), np.array(tr.GetScale())


def _friction(prim: Usd.Prim, default: float) -> float:
    mat, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial("physics")
    if mat:
        api = UsdPhysics.MaterialAPI(mat.GetPrim())
        if api:
            v = api.GetDynamicFrictionAttr().Get()
            if v is not None:
                return float(v)
    return default


def _rgba(prim: Usd.Prim) -> tuple[float, float, float, float]:
    """The diffuse colour of the bound look material, else the mesh's displayColor, else grey."""
    mat, _ = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()
    if mat:
        shader = mat.ComputeSurfaceSource()[0]
        if shader:
            inp = shader.GetInput("diffuseColor")
            if inp and inp.Get() is not None:
                o = shader.GetInput("opacity")
                a = o.Get() if o and o.Get() is not None else 1.0
                return (*map(float, inp.Get()), float(a))
    dc = UsdGeom.Gprim(prim).GetDisplayColorAttr().Get()
    if dc:
        return (*map(float, dc[0]), 1.0)
    return (0.6, 0.6, 0.6, 1.0)


def _triangles(mesh: UsdGeom.Mesh) -> np.ndarray:
    counts = mesh.GetFaceVertexCountsAttr().Get() or []
    idx = np.asarray(mesh.GetFaceVertexIndicesAttr().Get() or [], int)
    tris, k = [], 0
    for n in counts:
        face = idx[k : k + n]
        tris.extend((face[0], face[i], face[i + 1]) for i in range(1, n - 1))
        k += n
    return np.asarray(tris, int).reshape(-1, 3)


def _world_points(prim: Usd.Prim, M: Gf.Matrix4d) -> np.ndarray:
    pts = np.array(UsdGeom.Mesh(prim).GetPointsAttr().Get(), float)
    return (np.c_[pts, np.ones(len(pts))] @ np.array(M))[:, :3]


def _joint_friction(prim: Usd.Prim) -> float:
    """A joint's dry friction (N m or N), which UsdPhysics has no attribute for: Filaire writes it
    as ``filaire:jointFriction`` (a bayonet's sleeve, a coupling nut). PhysX's
    ``physxJoint:jointFriction`` is a coefficient, not a torque, so it is not read."""
    a = prim.GetAttribute("filaire:jointFriction")
    return float(a.Get()) if a and a.HasAuthoredValue() and a.Get() else 0.0


def _check_stage(stage: Usd.Stage) -> None:
    up = UsdGeom.GetStageUpAxis(stage)
    mpu = UsdGeom.GetStageMetersPerUnit(stage)
    kpu = UsdPhysics.GetStageKilogramsPerUnit(stage)
    if up != UsdGeom.Tokens.z or not math.isclose(mpu, 1.0) or not math.isclose(kpu, 1.0):
        raise ExportError(
            f"expected a Z-up stage in metres and kilograms (contract), got {up}, {mpu} m, {kpu} kg"
        )


def _is_cloth(prim: Usd.Prim) -> bool:
    return prim.IsA(UsdGeom.Mesh) and prim.HasAttribute("maillage:tensileStiffness")


class _Names:
    def __init__(self) -> None:
        self.used: set[str] = set()

    def __call__(self, n: str) -> str:
        k, i = n, 1
        while k in self.used:
            i += 1
            k = f"{n}_{i}"
        self.used.add(k)
        return k


def _cloth_xml(prim: Usd.Prim, M: Gf.Matrix4d, name: str, ground_top: float | None) -> tuple[str, float]:
    """(flexcomp, the largest well-conditioned time step) of a Maillage cloth piece."""

    def get(n: str) -> float:
        return float(prim.GetAttribute(f"maillage:{n}").Get())

    K, B, nu, mass = get("tensileStiffness"), get("bendingRigidity"), get("poissonsRatio"), get("mass")
    mu = get("friction") if prim.HasAttribute("maillage:friction") else 0.5
    t = math.sqrt(12 * (1 - nu * nu) * B / K)
    pts = _world_points(prim, M)
    if ground_top is not None and pts[:, 2].min() < ground_top + CLOTH_RADIUS:  # lying on the ground
        pts[:, 2] += ground_top + CLOTH_RADIUS + 1e-3 - pts[:, 2].min()
    tris = _triangles(UsdGeom.Mesh(prim))
    pv = UsdGeom.PrimvarsAPI(prim).GetPrimvar("pin")
    pin = np.flatnonzero(np.asarray(pv.Get(), float) > 0.5) if pv and pv.Get() is not None else []
    pinned = f'<pin id="{" ".join(map(str, pin))}"/>' if len(pin) else ""
    dt = math.sqrt(CLOTH_CONDITION * mass / len(pts) / K)
    xml = (
        f'<flexcomp name={quoteattr(name)} type="direct" dim="2" point="{_num(pts)}" '
        f'element="{" ".join(map(str, tris.ravel()))}" mass="{mass:.9g}" radius="{CLOTH_RADIUS}" '
        f'rgba="{_num(_rgba(prim))}">'
        f'<elasticity young="{K / t:.9g}" poisson="{nu:.6g}" thickness="{t:.9g}" damping="{CLOTH_DAMPING}" '
        f'elastic2d="both"/><contact condim="3" friction="{mu:.6g}" selfcollide="none"/>'
        f'<edge equality="false"/>{pinned}</flexcomp>'
    )
    return xml, dt


def to_mjcf(stage: Usd.Stage, *, model: str = "primvaria", scale: float = 1.0) -> str:
    """MJCF text of every rigid body, collider, joint, cloth and visual mesh of the stage.

    ``scale`` > 1 writes the model in scaled units, for grains too small for MuJoCo's absolute
    tolerances (Granulaire's sands and regoliths): every length and the gravity are multiplied by
    ``scale``, every mass by ``scale**3`` (the same density). With gravity and frictional contact as
    the only forces, the motion is the same in time as at real scale (same Froude number, same mass
    ratios, same friction coefficients). Files with joints or cloth are not scaled: their springs
    would not follow.
    """
    _check_stage(stage)
    if scale <= 0:
        raise ExportError("scale must be positive")
    k, km = float(scale), float(scale) ** 3
    cache = UsdGeom.XformCache()
    prims = [
        p
        for p in stage.Traverse()
        if not p.IsA(UsdGeom.Imageable) or UsdGeom.Imageable(p).ComputeVisibility() != "invisible"
    ]
    bodies = [p for p in prims if p.HasAPI(UsdPhysics.RigidBodyAPI)]
    body_set = {p.GetPath() for p in bodies}
    cloths = [p for p in prims if _is_cloth(p)]

    # body tree: a body jointed to another rigid body (body0) is nested under it
    joint_of, parent = {}, {}
    for p in prims:
        if not p.IsA(UsdPhysics.Joint) or UsdPhysics.Joint(p).GetExcludeFromArticulationAttr().Get():
            continue
        J = UsdPhysics.Joint(p)
        b0, b1 = J.GetBody0Rel().GetTargets(), J.GetBody1Rel().GetTargets()
        if not b1 or b1[0] not in body_set:
            continue
        if b1[0] in joint_of:
            raise ExportError(f"{b1[0]} has two joints: MJCF cannot nest a closed loop")
        joint_of[b1[0]] = p
        if b0 and b0[0] in body_set:
            parent[b1[0]] = b0[0]
    articulated = [
        jp
        for jp in joint_of.values()
        if jp.IsA(UsdPhysics.RevoluteJoint) or jp.IsA(UsdPhysics.PrismaticJoint)
    ]
    # Filaire's connectors and receptacles mate where their MateFrame says, Quincaillerie's parts by
    # the role of theirs: both sides must meet with the same contacts, moving parts or not
    roles = {
        p.GetAttribute("quincaillerie:role").Get() for p in prims if p.HasAttribute("quincaillerie:role")
    }
    mating = any(p.GetName() == "MateFrame" for p in prims) or bool(roles & FIT_ROLES)
    fine = mating or any(
        any(a.GetName().startswith("filaire:") for a in jp.GetAttributes()) for jp in articulated
    )
    holder = not fine and (bool(articulated) or bool(roles & CELL_ROLES))
    step = FINE_TIMESTEP if fine or holder else TIMESTEP
    if k != 1 and (joint_of or cloths):
        raise ExportError(
            "a file with joints or cloth cannot be exported in scaled units: its springs would not follow"
        )
    if not bodies and not cloths and not any(p.HasAPI(UsdPhysics.CollisionAPI) for p in prims):
        raise ExportError("no rigid body, cloth or collider in this file")

    def owner(p: Usd.Prim):
        q = p
        while q and not q.IsPseudoRoot():
            if q.GetPath() in body_set:
                return q
            q = q.GetParent()
        return None

    uniq = _Names()
    geoms: dict = {b.GetPath(): [] for b in bodies}
    geoms[None] = []
    assets: list[str] = []
    meshes: dict[bytes, str] = {}  # identical meshes (copies, instances) are written once

    def mesh_asset(P: np.ndarray, tris, hint: str) -> str:
        P = np.round(P, 12)
        key = hashlib.sha1(P.tobytes() + (tris.tobytes() if tris is not None else b"hull")).digest()
        if key not in meshes:
            meshes[key] = uniq(f"m_{hint}")
            face = f' face="{" ".join(map(str, tris.ravel()))}"' if tris is not None else ""
            assets.append(f'<mesh name="{meshes[key]}" vertex="{_num(P)}"{face}/>')
        return meshes[key]

    ground_top = None
    for p in prims:
        collider = p.HasAPI(UsdPhysics.CollisionAPI)
        if _is_cloth(p) or (not collider and not p.IsA(UsdGeom.Mesh)):
            continue
        if not collider and UsdGeom.Imageable(p).ComputePurpose() not in ("default", "render"):
            continue
        b = owner(p)
        Mg = cache.GetLocalToWorldTransform(p)
        Mrel = Mg * cache.GetLocalToWorldTransform(b).GetInverse() if b is not None else Mg
        nm = uniq(f"g_{p.GetName()}")
        R, t, s = _split(Mrel)
        t = t * k
        if p.IsA(UsdGeom.Mesh):  # the mesh in its own frame, scaled; the geom placed in the body
            local = np.array(UsdGeom.Mesh(p).GetPointsAttr().Get() or [], float).reshape(-1, 3) * s * k
            place = f'pos="{_num(t)}" quat="{_num(_quat(R))}"'
        if collider:
            contact = f'friction="{_friction(p, DEFAULT_FRICTION):.9g} 0.005 0.0001"'
            if p.IsA(UsdGeom.Cube):
                half = s * UsdGeom.Cube(p).GetSizeAttr().Get() / 2 * k
                g = (
                    f'<geom name="{nm}" type="box" size="{_num(half)}" pos="{_num(t)}" '
                    f'quat="{_num(_quat(R))}" {contact}/>'
                )
                if b is None and p.GetName().lower() == "ground":
                    ground_top = float(t[2] + half[2]) / k
            elif p.IsA(UsdGeom.Cylinder) or p.IsA(UsdGeom.Capsule):
                cyl = p.IsA(UsdGeom.Cylinder)
                shape = UsdGeom.Cylinder(p) if cyl else UsdGeom.Capsule(p)
                Rt = R @ AXIS_FIX[shape.GetAxisAttr().Get()]
                r, h = shape.GetRadiusAttr().Get() * k, shape.GetHeightAttr().Get() / 2 * k
                g = (
                    f'<geom name="{nm}" type="{"cylinder" if cyl else "capsule"}" size="{r:.9g} {h:.9g}" '
                    f'pos="{_num(t)}" quat="{_num(_quat(Rt))}" {contact}/>'
                )
            elif p.IsA(UsdGeom.Mesh):
                if len(local) < 4:
                    continue
                hull = mesh_asset(local, None, p.GetName())
                g = f'<geom name="{nm}" type="mesh" mesh="{hull}" {place} {contact}/>'
            else:
                continue
        else:
            tris = _triangles(UsdGeom.Mesh(p))
            if not len(tris) or len(local) < 4:
                continue
            g = (
                f'<geom name="{nm}" type="mesh" mesh="{mesh_asset(local, tris, p.GetName())}" {place} '
                f'contype="0" conaffinity="0" group="1" '
                f'mass="0" rgba="{_num(_rgba(p))}"/>'
            )
        geoms[b.GetPath() if b is not None else None].append(g)

    def joints_xml(jp: Usd.Prim, b1: Usd.Prim) -> str:
        if jp.IsA(UsdPhysics.FixedJoint):
            return ""
        J = UsdPhysics.Joint(jp)
        b0 = J.GetBody0Rel().GetTargets()
        M0 = cache.GetLocalToWorldTransform(stage.GetPrimAtPath(b0[0])) if b0 else Gf.Matrix4d(1)
        R0, t0, _ = _split(M0)
        R1, t1, _ = _split(cache.GetLocalToWorldTransform(b1))
        lp0 = np.array(J.GetLocalPos0Attr().Get() or (0, 0, 0), float)
        lp1 = np.array(J.GetLocalPos1Attr().Get() or (0, 0, 0), float)
        lr0, lr1 = _rot(J.GetLocalRot0Attr().Get()), _rot(J.GetLocalRot1Attr().Get())
        F0, F1 = R0 @ lr0, R1 @ lr1  # the joint frames in the world
        E = F1.T @ F0  # the rotation that brings frame 1 onto frame 0, in frame 1
        gap = F1.T @ ((t0 + R0 @ lp0) - (t1 + R1 @ lp1))  # anchor 1 -> anchor 0, in frame 1
        out = []

        def add(kind, i, ks, cs, zero, target, lo, hi, extra, suffix=""):
            # zero: the joint value where the frames coincide; UsdPhysics counts the drive's target
            # and the limits from it, each on its own
            if extra is None:  # a generic joint's axis: armature for 0.3 / time step, critical damping
                arm = ks * (step / 0.3) ** 2
                cs = max(cs, 2 * math.sqrt(ks * arm))
                extra = f'armature="{arm:.9g}"' if arm else ""
            limits = ""
            if lo is not None and hi is not None and math.isfinite(lo) and math.isfinite(hi):
                limits = f' range="{zero + lo:.9g} {zero + hi:.9g}" limited="true"'
            friction = _joint_friction(jp)
            if friction:
                limits += f' frictionloss="{friction:.9g}"'
            out.append(
                f'<joint name={quoteattr(uniq(jp.GetName() + suffix))} type="{kind}" pos="{_num(lp1 * k)}" '
                f'axis="{_num(lr1 @ UNIT[i])}" stiffness="{ks:.9g}" damping="{cs:.9g}" '
                f'springref="{zero + target:.9g}"{limits} {extra}/>'
            )

        if jp.IsA(UsdPhysics.RevoluteJoint) or jp.IsA(UsdPhysics.PrismaticJoint):
            revolute = jp.IsA(UsdPhysics.RevoluteJoint)
            Jt = UsdPhysics.RevoluteJoint(jp) if revolute else UsdPhysics.PrismaticJoint(jp)
            i = AXES[Jt.GetAxisAttr().Get()]
            d = UsdPhysics.DriveAPI(jp, "angular" if revolute else "linear")
            ks, cs = d.GetStiffnessAttr().Get() or 0.0, d.GetDampingAttr().Get() or 0.0
            tg = d.GetTargetPositionAttr().Get() or 0.0
            lo, hi = Jt.GetLowerLimitAttr().Get(), Jt.GetUpperLimitAttr().Get()
            if revolute:
                zero = float(Rotation.from_matrix(E).as_rotvec() @ UNIT[i])
                ks, cs, tg = ks / DEG, cs / DEG, tg * DEG
                lo, hi = (lo * DEG if lo is not None else None), (hi * DEG if hi is not None else None)
                add(
                    "hinge",
                    i,
                    ks,
                    cs,
                    zero,
                    tg,
                    lo,
                    hi,
                    (
                        f'armature="{FINE_HINGE_ARMATURE if ks > 0 else 0}"'
                        if fine
                        else f'solreflimit="0.001 1" armature="{HINGE_ARMATURE}"'
                    ),
                )
            else:
                add(
                    "slide",
                    i,
                    ks,
                    cs,
                    float(gap[i]),
                    tg,
                    lo,
                    hi,
                    "" if fine else f'armature="{SLIDE_ARMATURE}"',
                )
            return "".join(out)

        # generic (D6) joint: the translational axes, then the rotational ones in X, Y, Z order
        angles = Rotation.from_matrix(E).as_euler("XYZ")
        for dof in ("transX", "transY", "transZ", "rotX", "rotY", "rotZ"):
            i = "XYZ".index(dof[-1])
            lim = UsdPhysics.LimitAPI.Get(jp, dof)
            lo = hi = None
            if lim and lim.GetLowAttr().HasAuthoredValue():
                lo, hi = float(lim.GetLowAttr().Get()), float(lim.GetHighAttr().Get())
                if lo > hi:
                    continue  # locked
            d = UsdPhysics.DriveAPI.Get(jp, dof)
            ks = float(d.GetStiffnessAttr().Get() or 0.0) if d else 0.0
            cs = float(d.GetDampingAttr().Get() or 0.0) if d else 0.0
            tg = float(d.GetTargetPositionAttr().Get() or 0.0) if d else 0.0
            if dof.startswith("rot"):
                lo, hi = (lo * DEG if lo is not None else None), (hi * DEG if hi is not None else None)
                add(
                    "hinge",
                    i,
                    ks / DEG,
                    cs / DEG,
                    float(angles[i]),
                    tg * DEG,
                    lo,
                    hi,
                    None,
                    f"_r{dof[-1].lower()}",
                )
            else:
                add("slide", i, ks, cs, float(gap[i]), tg, lo, hi, None, f"_t{dof[-1].lower()}")
        return "".join(out)

    children: dict = {}
    for b in bodies:
        children.setdefault(parent.get(b.GetPath()), []).append(b)

    def opened(b: Usd.Prim, parent_M):
        """A body without its name and its children: its frame, its attributes and what it holds."""
        M = cache.GetLocalToWorldTransform(b)
        R, t, _ = _split(M * parent_M.GetInverse() if parent_M is not None else M)
        t = t * k
        ma = UsdPhysics.MassAPI(b)
        mass = (ma.GetMassAttr().Get() or 0.0) * km
        own = geoms[b.GetPath()]
        colliders = [g for g in own if 'contype="0"' not in g]
        kin = bool(UsdPhysics.RigidBodyAPI(b).GetKinematicEnabledAttr().Get())
        if ma.GetDiagonalInertiaAttr().HasAuthoredValue():
            di = np.array(ma.GetDiagonalInertiaAttr().Get(), float) * km * k * k
            com = np.array(ma.GetCenterOfMassAttr().Get() or (0, 0, 0), float) * k
            pq = _quat(_rot(ma.GetPrincipalAxesAttr().Get()))
            if not kin and di.min() < MIN_INERTIA:
                raise ExportError(
                    f"{b.GetPath()}: inertia {di.min():.3g} kg m² is below MuJoCo's floor ({MIN_INERTIA:g}): "
                    "too small to load in MuJoCo at this scale"
                )
            inertial = (
                f'<inertial pos="{_num(com)}" mass="{mass:.9g}" diaginertia="{_num(di)}" quat="{_num(pq)}"/>'
            )
        elif colliders:  # a mass only (a Granulaire grain): MuJoCo works the inertia out from the colliders
            inertial = ""
            share = mass / len(colliders)
            own = [
                g if 'contype="0"' in g else g.replace("<geom ", f'<geom mass="{share:.9g}" ', 1) for g in own
            ]
        else:
            inertial = f'<inertial pos="0 0 0" mass="{max(mass, 1e-9):.9g}" diaginertia="1e-9 1e-9 1e-9"/>'
        if b.GetPath() in joint_of:
            jx = joints_xml(joint_of[b.GetPath()], b)
        elif not kin:
            jx = "<freejoint/>"
        else:
            jx = ""
        place = f'pos="{_num(t)}" quat="{_num(_quat(R))}"'
        return b, M, place, [jx, inertial, *own], iter(children.get(b.GetPath(), []))

    def emit(root: Usd.Prim) -> str:
        """A body and all it carries. Not recursive: in a cable each segment is inside the one before,
        hundreds deep, and Python 3.11 stopped near 300."""
        chain = [opened(root, None)]
        while True:
            b, M, place, inside, kids = chain[-1]
            kid = next(kids, None)
            if kid is not None:
                chain.append(opened(kid, M))
                continue
            chain.pop()
            xml = f"<body name={quoteattr(uniq(b.GetName()))} {place}>{''.join(inside)}</body>"
            if not chain:
                return xml
            chain[-1][3].append(xml)

    out = "".join(emit(b) for b in children.get(None, []))
    flexes, dt = [], step
    for p in cloths:
        xml, dt_p = _cloth_xml(p, cache.GetLocalToWorldTransform(p), uniq(p.GetName()), ground_top)
        flexes.append(xml)
        dt = min(dt, dt_p)
    imp = f' impratio="{FINE_IMPRATIO}"' if fine else ""
    if cloths:  # Maillage's settings: flex elasticity is integrated implicitly only by "discrete"
        options = (
            f'<option timestep="{dt:.6g}" integrator="discrete" solver="CG" tolerance="1e-10" '
            f'iterations="100" cone="elliptic"{imp}/>'
        )
    else:
        options = (
            f'<option timestep="{dt:.6g}" gravity="0 0 {-9.81 * k:.9g}" integrator="implicitfast" '
            f'cone="elliptic"{imp}/>'
        )
    if fine:
        options += (
            f'<default><geom solref="{FINE_SOLREF}" solimp="{FINE_SOLIMP}"/>'
            f'<joint solreflimit="{FINE_SOLREF}" solimplimit="{FINE_SOLIMP}"/></default>'
        )
    elif holder:
        options += f'<default><geom solref="{HOLDER_SOLREF}" solimp="{HOLDER_SOLIMP}" condim="4"/></default>'
    scaled = (
        f" Scaled units: lengths and gravity x {k:g}, masses x {km:g}; the motion is the same in time."
        if k != 1
        else ""
    )
    if fine:
        joints_note = (
            f"connectors, fits and threads: time step {FINE_TIMESTEP} s, stiff contacts and limits "
            f"(solref {FINE_SOLREF}, solimp {FINE_SOLIMP}, impratio {FINE_IMPRATIO}), "
            f"sprung hinges an armature of {FINE_HINGE_ARMATURE} kg m2"
        )
    else:
        joints_note = (
            f"revolute armature {HINGE_ARMATURE} kg m2 and stiff limits, "
            f"prismatic armature {SLIDE_ARMATURE} kg"
        )
        if holder:
            joints_note += (
                f", time step {FINE_TIMESTEP} s, contacts solref {HOLDER_SOLREF}, solimp {HOLDER_SOLIMP}, "
                "torsional friction"
            )
    note = (
        f"<!-- Exported by primvaria from {Path(stage.GetRootLayer().identifier).name}, using only the file. "
        f"Numerical additions, not in the file: {joints_note}; generic joints an armature for 0.3 / time "
        f"step and critical damping; none changes a static equilibrium.{scaled} -->"
    )
    return (
        f'<mujoco model={quoteattr(model)}>{note}<compiler angle="radian" autolimits="true"/>{options}'
        f"<asset>{''.join(assets)}</asset><worldbody>{''.join(geoms[None])}{out}{''.join(flexes)}</worldbody>"
        "</mujoco>\n"
    )


def export(
    path: str | Path, out: str | Path | None = None, *, scale: float = 1.0, check: bool = True
) -> Path:
    """Write the MJCF of a generated OpenUSD file beside it (``name.xml``) or to ``out``.

    With ``check`` and MuJoCo installed, the model is compiled first, so a file MuJoCo would refuse
    is not written.
    """
    path = Path(path)
    stage = Usd.Stage.Open(str(path))
    if stage is None:
        raise ExportError(f"cannot open {path}")
    out = Path(out) if out is not None else path.with_suffix(".xml")
    xml = to_mjcf(stage, model=path.stem, scale=scale)
    if check:
        try:
            import mujoco
        except ImportError:
            mujoco = None
        if mujoco is not None:
            try:
                mujoco.MjModel.from_xml_string(xml)
            except ValueError as e:
                hint = ""
                if "mjMINVAL" in str(e):
                    hint = " (grains too small for MuJoCo at real scale: try --scale, see docs/mjcf.md)"
                raise ExportError(f"MuJoCo refuses the model: {str(e).splitlines()[0]}{hint}") from None
    out.write_text(xml, encoding="utf-8")
    return out
