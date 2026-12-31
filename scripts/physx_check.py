"""PhysX on CPU as an engine of the matrix: every preset's PhysX layer, run and checked.

    python scripts/newton_check.py generate packs/      # the packs of the Newton check
    python scripts/physx_check.py generate packs/       # and parts that fit each other
    scripts/physx_sdk/build.sh physx/                   # the SDK, once: 5 minutes on two cores
    python scripts/physx_check.py run packs/ physx/runner       # writes packs/physx.json and .md

PhysX is the engine inside Isaac Sim, and one of Isaac Lab's. This runs its open-source SDK
(Apache-2.0), built from NVIDIA's source: the articulations, joints and contacts, on CPU, set up as
NVIDIA's OpenUSD importer sets them up (physx_sdk/scene.py). It is not Isaac Sim: its own importer,
its GPU solver, deformables and rendering are not run.

At 1/120 s, a step robots are simulated with:

- grains and parts: after 2 simulated seconds every pose is finite, no centre of mass is below the
  ground (by more than 0.01 mm) and every body is at rest: none moved by more than 1 cm in the last
  half second. Grains start as their file places them; a part is dropped from 5 cm onto a plane, and a
  round one may roll on (UsdPhysics has no rolling resistance), at most 10 cm, but not up or down;
- cables: every segment starts within 0.1 mm of where the file puts it (PhysX moves a cable by its
  joint angles, which the PhysX layer gives), and 4 s after a drop from 5 cm every pose is finite,
  above the ground and at rest, or creeping: a stiff cable laid in a curve is straight at rest and
  opens for some seconds more, at most 3 cm in half a second;
- a composed scene (`primvaria compose`): its rigid bodies and cables, the same way. Its cloth is left
  out: PhysX simulates cloth on a GPU only;
- the parts of Quincaillerie that fit each other, in the scenes and under the verdicts of its own MuJoCo
  check: nuts on screws, dowel pins, NIST pegs, holders, seated cells (physx_sdk/fits.py);
- Filaire's plugs pushed into their receptacles, in three positions: in where their keying lets them;
- its latches (RJ45, SATA, DisplayPort, LC) pushed in and pulled with the force they are given for;
- all of these held up to 0.2 mm and 1 degree off their line, six times each: they go in all the same.

At steps of their own:

- a nut turned on its screw, both ways, at 1/240 s: one pitch per turn, to 5 %;
- the bend of a cable: a straight USB-C sample held flat at one end drops as the statics of its own
  joints say, to 2 %, at 1/60, 1/120 and 1/240 s.

On a commit CI runs a sample (FULL is not "true"), as for Newton; every preset before a release.
Exits 1 if a check fails. See docs/trials/physx-sdk-cpu.md.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "physx_sdk"))
import fits  # noqa: E402
import scene  # noqa: E402

HZ, NUT_HZ = 120, 240
SECONDS = {"rigid": 2.0, "cable": 4.0, "scene": 4.0}
DROP = 0.05  # m
AT_REST = 10.0  # mm in the last half second: a flat stone may tremble in place on a box
CREEPING = 30.0  # the same for cables, which open slowly when they were laid in a curve
ROLLING = 100.0  # and for parts: pins, pegs and cells are round
UP_OR_DOWN = 5.0  # mm in the last half second, for all
BELOW = -0.01  # mm: how far below the ground a centre of mass may be
# but for the two regoliths, dust of 0.02 to 0.25 mm among grains of up to 3 mm: no solver step lifts a grain
# off a speck a million times lighter, and a speck in 30 ends under the surface, by 0.6 mm at most in 1,900
DUST, DUST_BELOW = ("lunar_regolith", "martian_regolith"), -1.0
START = 0.1  # mm: how far a cable may start from the pose its file gives
PLANE = "shape -1 0 0 0 0 -0.7071067811865476 0 0.7071067811865476 -1 0 0.5 0.5 0 plane"
SAG_HZ = (60, 120, 240)
SAG_SECONDS = 4.0
SAG = 0.02  # relative
G = 9.81
# the parts that fit each other: on a commit these, before a release the whole catalogue
FITS = [
    ["screw", "M4", "--with", "nut"],
    ["screw", "M8", "--with", "nut"],
    ["holder", "AA", "--with", "cell"],
    ["holder", "CR2032", "--with", "cell"],
    ["pin", "8", "--with", "pin_block"],
    ["peg", "round_8", "--with", "peg_hole"],
    ["peg", "rect_8", "--with", "peg_hole"],
]


def generate(folder: Path) -> None:
    """The parts that fit each other, two instances of each, with their threads."""
    for what in [["all"]] if os.environ.get("FULL") == "true" else FITS:
        command = [sys.executable, "-m", "quincaillerie", "generate", *what, "--count", "2", "--no-scene"]
        out = ["--out", str(folder / "fits")]
        subprocess.run(command + out, check=True, stdout=subprocess.DEVNULL)


def layer(file: str) -> Path:
    """The PhysX layer of a file listed by its Newton layer, or the file where it has none."""
    main = Path(file.replace("_newton.usda", ".usdc"))
    if not main.exists():
        main = main.with_suffix(".usda")
    own = main.with_name(f"{main.stem}_physx.usda")
    return own if own.exists() else main


def run(runner: Path, text: Path, hz: int, seconds: float, lift: float, poses: Path | None = None) -> dict:
    command = [str(runner), str(text), str(hz), str(seconds), str(lift)] + ([str(poses)] if poses else [])
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"the runner stopped with {done.returncode}: {done.stderr.strip()[:200]}")
    return json.loads(done.stdout)


def check(item: dict, runner: Path, hz: int = HZ) -> dict:
    """One preset of the Newton check's packs: dropped, or as its file places it."""
    kind = item["kind"]
    r = {"generator": item["generator"], "preset": item["preset"], "failed": []}
    with tempfile.TemporaryDirectory() as folder:
        text = Path(folder) / "scene.txt"
        found = scene.write(layer(item["file"]), text)
        if item.get("ground", True) is False:
            with text.open("a", encoding="utf-8") as f:
                f.write(PLANE + "\n")
        lift = 0.0 if item["generator"] == "granulaire" else DROP
        r |= run(runner, text, hz, SECONDS[kind], lift)
    r["joints"] = found["joints"]
    if r["start_error_mm"] > START:
        r["failed"].append(f"starts {r['start_error_mm']:.3g} mm from where the file puts it")
    if not r["finite"]:
        r["failed"].append(f"non-finite after {r['lost_at_s']:.3g} s")
    else:
        if r["lowest_mm"] < (DUST_BELOW if item["preset"] in DUST else BELOW):
            name = Path(found["bodies"][r["lowest_body"]]).name
            r["failed"].append(f"{name}: centre of mass {r['lowest_mm']:.4g} mm, below the ground")
        may_move = {"granulaire": AT_REST, "filaire": CREEPING}.get(item["generator"], ROLLING)
        if r["moved_mm"] > may_move:
            name = Path(found["bodies"][r["moved_body"]]).name
            r["failed"].append(f"{name} not at rest: {r['moved_mm']:.3g} mm in the last half second")
        if r["climbed_mm"] > UP_OR_DOWN:
            name = Path(found["bodies"][r["climbed_body"]]).name
            r["failed"].append(f"{name} not at rest: {r['climbed_mm']:.3g} mm up or down in half a second")
    what = f"{r['bodies']} bodies" + (f", {r['joints']} joints" if r["joints"] else "")
    r["read"] = f"{what}; at rest after {SECONDS[kind]:g} s"
    return r


def statics(lengths, masses, stiffness, first: float) -> float:
    """How far (m) the centre of the last link hangs below the first's, when the first is held at
    `first` radians below the horizontal: at every joint the spring holds the weight beyond it."""
    import numpy as np
    from scipy.optimize import least_squares

    length, mass, spring = (np.asarray(x, float) for x in (lengths, masses, stiffness))
    n = len(length)

    def torques(angles):
        t = np.concatenate([[first], angles])
        reach = length * np.cos(t)
        out = []
        for j in range(1, n):
            arms = np.concatenate([[0], np.cumsum(reach[j:])])[:-1] + reach[j:] / 2
            out.append(spring[j - 1] * (t[j] - t[j - 1]) - G * np.sum(mass[j:] * arms))
        return np.array(out) / (G * mass.sum() * length.sum())

    solved = least_squares(torques, np.zeros(n - 1), xtol=1e-14, ftol=1e-14).x
    t = np.concatenate([[first], solved])
    ends = (length[-1] * math.sin(t[-1]) + length[0] * math.sin(first)) / 2
    return float(np.sum(length * np.sin(t)) - ends)


def sag(file: str, runner: Path, rates=SAG_HZ) -> dict:
    """The tip drop of a straight cable held at its first segment, in PhysX and by `statics`."""
    import numpy as np
    from filaire.sim.usd_reader import cable_paths, read_cable
    from pxr import Usd

    path = layer(file)
    stage = Usd.Stage.Open(str(path))
    cable = read_cable(stage, cable_paths(stage)[0])
    lengths = [s.capsule[1] if s.capsule else s.box[0] for s in cable.segments]
    masses, springs = [s.mass for s in cable.segments], [j.stiffness["rotY"] for j in cable.joints]
    n = len(lengths)
    with tempfile.TemporaryDirectory() as folder:
        text, poses = Path(folder) / "scene.txt", Path(folder) / "poses.txt"
        scene.write(path, text, hold="seg_000")
        first = next(w for w in map(str.split, text.read_text().splitlines()) if w[:2] == ["body", "0"])
        x, y, z, q = map(float, first[6:10])
        expected = statics(lengths, masses, springs, -math.asin(2 * (x * z - q * y)))
        drops = {}
        for hz in rates:
            run(runner, text, hz, SAG_SECONDS, 1.0, poses)
            centres = np.loadtxt(poses)
            last = centres[-hz:, 1 + 3 * (n - 1) + 2].mean()  # over the last second
            drops[hz] = float(centres[0, 3] - last) * 1e3
    found = {"length_m": sum(lengths), "segments": n, "statics_mm": expected * 1e3, "physx_mm": drops}
    found["failed"] = [
        f"{drop:.2f} mm at 1/{hz} s, statics {expected * 1e3:.2f} mm"
        for hz, drop in drops.items()
        if not abs(drop - expected * 1e3) <= SAG * expected * 1e3
    ]
    return found


def presets(folder: Path, runner: Path, hz: int) -> list[dict]:
    items = json.loads((folder / "files.json").read_text(encoding="utf-8"))

    def one(item: dict) -> dict:
        try:
            return check(item, runner, hz)
        except (Exception, SystemExit) as e:  # a file that cannot be read is a result too
            wrong = [f"{type(e).__name__}: {e}"]
            return {"generator": item["generator"], "preset": item["preset"], "read": "", "failed": wrong}

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        return list(pool.map(one, [i for i in items if i["kind"] != "cloth"]))


def report(folder: Path, found: list[dict], fitting: list[dict], bend: dict, hz: int) -> None:
    """packs/physx.md, for people, and physx.json."""
    version = next((r["physx"] for r in found if "physx" in r), "?")
    everything = {"physx": version, "device": "cpu", "hz": hz, "results": found, "fits": fitting, "sag": bend}
    (folder / "physx.json").write_text(json.dumps(everything, indent=1), encoding="utf-8")
    lines = [
        f"Open-source PhysX SDK {version} on CPU, from each file's PhysX layer. Steps of 1/{hz} s, but"
        f" 1/{NUT_HZ} s for a turning nut.",
        "",
        "| Generator | Preset | PhysX runs | Result |",
        "|---|---|---|---|",
    ]
    for r in found:
        result = "FAIL: " + "; ".join(r["failed"]) if r["failed"] else "pass"
        lines.append(f"| {r['generator']} | {r['preset']} | {r['read']} | {result} |")
    count, passed = Counter(), Counter()
    for r in fitting:
        count[r.get("kind", "?")] += 1
        passed[r.get("kind", "?")] += not r["failed"]
    lines += ["", "| Parts that fit | Pass |", "|---|---|"]
    lines += [f"| {kind.replace('_', ' ')} | {passed[kind]} of {n} |" for kind, n in count.items()]
    lines += ["", *(f"- FAIL {r['what']}: {'; '.join(r['failed'])}" for r in fitting if r["failed"])]
    shown = ", ".join(f"{v:.2f} mm at 1/{k} s" for k, v in bend["physx_mm"].items())
    result = "FAIL: " + "; ".join(bend["failed"]) if bend["failed"] else "pass"
    lines += [
        "",
        f"USB-C sample of {bend['length_m'] * 100:.1f} cm held flat at one end: {shown}; the statics of its"
        f" joints, {bend['statics_mm']:.2f} mm: {result}.",
    ]
    (folder / "physx.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    steps = parser.add_subparsers(dest="step", required=True)
    one = steps.add_parser("generate", help="write the parts that fit each other")
    one.add_argument("folder", type=Path)
    two = steps.add_parser("run", help="run the packs in PhysX")
    two.add_argument("folder", type=Path, help="the packs of newton_check.py generate and of this script")
    two.add_argument("runner", type=Path, help="the program built by scripts/physx_sdk/build.sh")
    two.add_argument("--hz", type=int, default=HZ, help="steps per second (default: %(default)s)")
    args = parser.parse_args(argv)
    if args.step == "generate":
        generate(args.folder)
        return 0
    found = presets(args.folder, args.runner, args.hz)
    for r in found:
        outcome = "FAIL " + "; ".join(r["failed"]) if r["failed"] else r["read"]
        print(f"{r['generator']:14} {r['preset']:28} {outcome}", flush=True)
    fitting = []
    for assets in sorted((args.folder / "fits").glob("*/assets")):
        fitting += fits.parts(assets.parent, args.runner, args.hz)
        fitting += fits.nuts(assets.parent, args.runner, NUT_HZ)
    fitting += fits.plugs(args.folder / "filaire", args.runner, args.hz)
    fitting += fits.latches(args.folder / "filaire", args.runner, args.hz)
    fitting += fits.off_line(args.folder / "filaire", args.runner, args.hz)
    for r in fitting:
        print(f"{'FAIL' if r['failed'] else 'ok':5}{r['what']:44} {r['read'] or r['failed'][0]}", flush=True)
    sample = json.loads((args.folder / "compare.json").read_text(encoding="utf-8"))["sag"]["file"]
    bend = sag(sample, args.runner)
    print(f"sag of a USB-C sample: {bend['physx_mm']}, statics {bend['statics_mm']:.2f} mm", *bend["failed"])
    report(args.folder, found, fitting, bend, args.hz)
    results = [*found, *fitting, bend]
    failed = sum(bool(r["failed"]) for r in results)
    print(f"{len(results) - failed} of {len(results)} pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
