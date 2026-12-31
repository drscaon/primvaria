"""A different Primvaria asset in each environment of Isaac Lab, dropped on the ground.

No Isaac Sim and no GPU needed: Isaac Lab 3.1 with its Newton backend, on CPU.

    pip install primvaria              # generates the assets
    pip install isaaclab==3.1.0        # simulates them: Python 3.12, an environment of its own

    primvaria quincaillerie generate nut M8 --count 8 --detail low --out output
    primvaria split output/ISO4032_M8 --out assets/m8 --engines newton
    python batch.py assets/m8/*_newton.usda

    primvaria filaire generate --preset usb_c --count 8 --length 0.5 --layout straight \\
        --max-segments 20 --no-vary ends --out output
    primvaria split output/usb_c/filaire_usb_c.usdc --out assets/usb_c --engines newton
    python batch.py assets/usb_c/*_newton.usda

Prints each environment's mass, where its asset came to rest and how fast it went over the last half
second; exits with 1 if one did not rest.
What each setting is for: https://primvaria.com/isaaclab/
"""

import argparse
import glob
import sys
import tempfile
from collections import deque
from pathlib import Path

from isaaclab.app import add_launcher_args, launch_simulation

parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], conflict_handler="resolve")
parser.add_argument(
    "files", nargs="+", help="one file per asset, from primvaria split: the *_newton.usda ones"
)
parser.add_argument("--num_envs", type=int, help="environments (default: one per file)")
parser.add_argument("--height", type=float, default=0.05, help="drop height, m")
parser.add_argument("--seconds", type=float, default=2.0)
parser.add_argument("--hz", type=int, default=120, help="physics steps per second")
parser.add_argument(
    "--contacts",
    choices=("mujoco", "newton"),
    default="mujoco",
    help="who finds the contacts: MuJoCo's own, or Newton's where Isaac Lab says that the collision graph "
    "of different assets exceeds MuJoCo's masks (connectors with a latch)",
)
add_launcher_args(parser)
parser.set_defaults(device="cpu")
args = parser.parse_args()
FILES = []
for name in args.files:  # Windows' shells leave the * to the program
    found = sorted(glob.glob(name))
    if not found:
        parser.error(f"{name}: no such file; primvaria split writes them")
    FILES += [str(Path(f).resolve()) for f in found]

import isaaclab.sim as sim_utils  # noqa: E402
import torch  # noqa: E402
from isaaclab.assets import ArticulationCfg, AssetBaseCfg, RigidObjectCfg  # noqa: E402
from isaaclab.scene import InteractiveSceneCfg  # noqa: E402
from isaaclab.utils import configclass, instantiate  # noqa: E402
from isaaclab_newton.physics import MJWarpSolverCfg, NewtonCfg  # noqa: E402
from pxr import Usd, UsdPhysics  # noqa: E402

NUM_ENVS = args.num_envs or len(FILES)
STAGE = Usd.Stage.Open(FILES[0])
JOINTED = any(p.HasAPI(UsdPhysics.ArticulationRootAPI) for p in STAGE.Traverse())


def make_up(stage: Usd.Stage) -> tuple[int, int, int]:
    """Bodies, joints and colliders: different assets share a batch only if they have as many."""
    prims = list(stage.Traverse())
    return (
        sum(p.HasAPI(UsdPhysics.RigidBodyAPI) for p in prims),
        sum(p.IsA(UsdPhysics.Joint) for p in prims),
        sum(p.HasAPI(UsdPhysics.CollisionAPI) for p in prims),
    )


BODIES, JOINTS, COLLIDERS = make_up(STAGE)
for file in FILES[1:]:
    other = make_up(Usd.Stage.Open(file))
    if other != (BODIES, JOINTS, COLLIDERS):
        what = "{} has {} bodies, {} joints and {} colliders"
        parser.error(
            f"{what.format(Path(FILES[0]).name, BODIES, JOINTS, COLLIDERS)}, "
            f"{what.format(Path(file).name, *other)}: a batch takes assets that have as many. "
            "primvaria split says which do; a cable pack's folder also holds the sockets"
        )

# A plane to stand on. Isaac Lab loads its ground from a file, and downloads its own (GroundPlaneCfg)
# from NVIDIA's servers: this one is written here.
GROUND = Path(tempfile.mkdtemp()) / "ground.usda"
GROUND.write_text("""#usda 1.0
(
    defaultPrim = "Ground"
    metersPerUnit = 1
    upAxis = "Z"
)

def Xform "Ground"
{
    def Plane "plane" (
        prepend apiSchemas = ["PhysicsCollisionAPI"]
    )
    {
        uniform token axis = "Z"
        double length = 100
        double width = 100
    }
}
""")

# every environment gets the next file of the list
spawn = sim_utils.MultiUsdFileCfg(usd_path=FILES, random_choice=False)
path, start = "{ENV_REGEX_NS}/Asset", (0.0, 0.0, args.height)
if JOINTED:  # a cable: its joints are springs, set in the file, and no motor drives them
    asset = ArticulationCfg(
        prim_path=path, spawn=spawn, init_state=ArticulationCfg.InitialStateCfg(pos=start), actuators={}
    )
else:  # a grain, a nut, a cell
    asset = RigidObjectCfg(prim_path=path, spawn=spawn, init_state=RigidObjectCfg.InitialStateCfg(pos=start))


@configclass
class SceneCfg(InteractiveSceneCfg):
    ground = AssetBaseCfg(prim_path="/World/ground", spawn=sim_utils.UsdFileCfg(usd_path=str(GROUND)))
    asset = asset


# Room for contacts, eight per collider: where it lacks, contacts are dropped and parts fall through the
# ground. Several contacts per pair of colliders (enable_multiccd), or a part made of convex pieces stands
# on one point and sinks. And the solver that holds light parts with many contacts in single precision.
contacts = max(200, 8 * COLLIDERS)
own = args.contacts == "mujoco"
solver = MJWarpSolverCfg(
    solver="cg",
    integrator="implicitfast",
    cone="elliptic",
    impratio=10.0,
    use_mujoco_contacts=own,
    enable_multiccd=own,
    nconmax=contacts,
    njmax=3 * contacts,
)
sim_cfg = sim_utils.SimulationCfg(dt=1 / args.hz, device=args.device, physics=NewtonCfg(solver_cfg=solver))


def main() -> int:
    with launch_simulation(sim_cfg, args):
        sim = sim_utils.SimulationContext(sim_cfg)
        scene = instantiate(SceneCfg(num_envs=NUM_ENVS, env_spacing=1.0))
        sim.reset()
        data = scene["asset"].data
        track = deque(maxlen=args.hz // 2 + 1)  # the last half second: a stone may tremble in place
        for _ in range(round(args.seconds * args.hz)):
            sim.step(render=False)
            scene.update(sim_cfg.dt)
            track.append(data.body_com_pos_w.torch.clone())
        mass = data.body_mass.torch.sum(dim=1) * 1e3
        height = data.body_com_pos_w.torch[..., 2].min(dim=1).values * 1e3
        moved = (track[-1] - track[0]).norm(dim=-1).max(dim=1).values
        speed = moved * args.hz / max(1, len(track) - 1)
        ok = torch.isfinite(height) & (height > 0) & (speed < 0.05)
        print(f"\n{'env':>3}  {'mass g':>9}  {'lowest centre mm':>16}  {'fastest m/s':>11}  asset")
        for i in range(NUM_ENVS):
            name = Path(FILES[i % len(FILES)]).stem + ("" if ok[i] else "  NOT AT REST")
            print(f"{i:>3}  {mass[i]:>9.3f}  {height[i]:>16.2f}  {speed[i]:>11.4f}  {name}")
    return 0 if bool(ok.all()) else 1


if __name__ == "__main__":
    sys.exit(main())
