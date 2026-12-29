"""Parts that fit each other, in the open-source PhysX SDK: the generators' own checks, run there.

What MuJoCo checks in Quincaillerie (`quincaillerie sim-test`) and Filaire (`filaire sim-test`), with
the same scenes and the same verdicts, from each file's PhysX layer:

- parts: every part of a Quincaillerie set dropped, nuts on screws, dowel pins over their blocks, NIST
  pegs over their holes, holders, and cells seated in them against the spring;
- nuts: a sound nut on its fixed screw, turned a few turns one way, then the other: it advances one
  pitch per turn, to 5 %;
- plugs: a plug pushed into its receptacle at 2 cm/s by at most 5 N, as it is, turned by 90 and by 180
  degrees: it goes in where the connector's keying lets it, and nowhere else;
- latches: a plug with a latch pushed in by at most 15 N, then pulled with the force its latch is given
  for: it stays. The sleeves and nuts of the other connectors with moving parts are not run.

What holds a plug is a hand that yields, as a robot arm under impedance control does (runner.cpp).

Each function returns a list of {"what", "failed", "read"}. Used by scripts/physx_check.py.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import scene

PITCH = 0.05  # relative: how far from its pitch a nut may advance per turn
PLUG_SPEED, PLUG_FORCE, PLUG_FRICTION = 0.02, 5.0, 0.3  # m/s, N
FINEST = 1e-6  # m: an interference smaller than this is not resolved, the pin may go in or not
APPROACH = 0.002  # m before the receptacle's mouth
IN = 0.95  # of the insertion depth
LATCH_FORCE, LATCH_FRICTION = 15.0, 0.2  # N
SLACK = 0.5  # mm: how far from its latched place a pull may take a latched plug
# m: each push is made three times, a micrometre apart, and the middle result counts. Held exactly in line,
# the 3.5 mm jack stops at the mouth once in 250 pushes, on the last bit of a coordinate
NUDGES = ((0.0, 0.0), (1e-6, 0.0), (0.0, 1e-6))


def simulate(runner: Path, lines: str | Path, hz: int, seconds: float, poses: bool = False):
    """A scene run for some seconds: the runner's report, and the table of poses when asked for."""
    with tempfile.TemporaryDirectory() as folder:
        text, table = Path(folder) / "scene.txt", Path(folder) / "poses.txt"
        text.write_text(lines, encoding="utf-8")
        command = [str(runner), str(text), str(hz), str(seconds), "0"] + ([str(table)] if poses else [])
        done = subprocess.run(command, capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f"the runner stopped with {done.returncode}: {done.stderr.strip()[:200]}")
        return json.loads(done.stdout), (np.loadtxt(table) if poses else None)


def _text(path: Path) -> tuple[str, list[str]]:
    """A file as the runner reads it, and the names of its bodies."""
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "scene.txt"
        found = scene.write(path, target)
        return target.read_text(encoding="utf-8"), [Path(b).name for b in found["bodies"]]


def _all(work: Callable, items: list) -> list[dict]:
    def one(item):
        try:
            return work(item)
        except (Exception, SystemExit) as e:  # a scene that cannot be read or run is a result too
            return {"what": str(item[0]), "read": "", "failed": [f"{type(e).__name__}: {e}"]}

    with ThreadPoolExecutor(os.cpu_count()) as pool:
        return list(pool.map(one, items))


def parts(folder: Path, runner: Path, hz: int) -> list[dict]:
    """Quincaillerie's scenes of a set, with PhysX in the place of MuJoCo under its own verdicts."""
    from quincaillerie import physx
    from quincaillerie.sim import checks

    def run(path, seconds, dt):  # the step is ours
        lines, names = _text(physx.write_overlay(path))
        report, _ = simulate(runner, lines, hz, seconds)
        if not report["finite"]:
            return {"final": {}, "vel": {}, "wall": 0.0, "finite": False}
        states = dict(zip(names, np.array(report["final"]), strict=True))
        return {
            "final": {n: (s[:3], s[[6, 3, 4, 5]]) for n, s in states.items()},
            "vel": {n: s[7:] for n, s in states.items()},
            "wall": 0.0,
            "finite": True,
        }

    checks.run_mujoco = run

    def one(item):
        name, kind, _, info = item
        ok, message, _ = checks.check_scene(*item)
        ok = ok or (kind == "pin_in_block" and -FINEST < info["clearance"] < 0)
        return {"what": name, "kind": kind, "read": message, "failed": [] if ok else [message]}

    return _all(one, checks.build_test_scenes(str(folder)))


def nuts(folder: Path, runner: Path, hz: int, seconds: float = 2.0) -> list[dict]:
    """A nut per size, turned on its screw both ways."""
    from quincaillerie import physx
    from quincaillerie.catalog import METRIC
    from quincaillerie.sim.checks import inventory, plain_length, under_head

    found = {}
    for name, part in inventory(str(folder)).items():
        if part["kind"] in ("screw", "nut") and part["defect"] == "none" and part["threaded"]:
            found.setdefault(part["key"], {}).setdefault(part["kind"], (name, part["file"]))
    pairs = [(size, *kinds["screw"], *kinds["nut"]) for size, kinds in found.items() if len(kinds) == 2]

    def one(item):
        size, screw, screw_file, nut, nut_file = item
        pitch, diameter = METRIC[size]["P"], METRIC[size]["d"]
        # four turns above the start of the thread: past a bolt's plain shank, and in phase with it
        height = under_head(screw_file) + plain_length(screw_file) + 4 * pitch * 1e-3
        lines = []
        for k, (file, z) in enumerate(((screw_file, 0.0), (nut_file, height))):
            for line in _text(physx.overlay_path(file))[0].splitlines():
                words = line.split()
                if words[0] == "body":
                    words[1], words[3:10] = str(k), ["0", "0", repr(z), "0", "0", "0", "1"]
                    words[10] = words[10] if k else "0"  # no mass: the screw is held
                elif words[0] == "shape":
                    words[1] = str(k)
                lines.append(" ".join(words))
        torque = 0.02 * (diameter / 8) ** 3  # N m: a finger's on an M8, less on smaller threads
        advance = []
        for way in (-1, 1):
            turned = lines + [f"turn 1 0 0 1 {way * 2 * np.pi} {torque}"]
            report, table = simulate(runner, "\n".join(turned) + "\n", hz, seconds, poses=True)
            turns = np.cumsum(table[:, 7]) / hz / (2 * np.pi) if report["finite"] else np.zeros(1)
            moving = np.abs(turns) > 0.25  # past the play between the threads
            stuck = abs(turns[-1]) < 0.75 * seconds
            advance.append(0.0 if stuck else float(np.polyfit(turns[moving], 1e3 * table[moving, 6], 1)[0]))
        read = f"{advance[0]:.3f} and {advance[1]:.3f} mm per turn, pitch {pitch} mm"
        wrong = any(abs(a / pitch - 1) > PITCH for a in advance)
        return {
            "what": f"{nut} on {screw}",
            "kind": "nut turned",
            "read": read,
            "failed": [read] if wrong else [],
        }

    return _all(one, pairs)


def _text_of(*values) -> str:
    return " ".join(repr(float(v)) for v in values)


def _hull(body: int, points, offset: float, friction: float) -> str:
    """A hull of a plug or a receptacle as filaire.hulls writes it: millimetres under a scale."""
    points = np.round(np.asarray(points) * 1e3, 5)
    where = f"{body} 0 0 0 0 0 0 1 {_text_of(offset, 0, friction, friction, 0)}"
    return f"shape {where} hull 0.001 0.001 0.001 64 {len(points)} {_text_of(*points.ravel())}"


def _connectors(folder: Path) -> list[tuple]:
    """(key, plug, receptacle) of every connector of Filaire's packs under a folder, each once."""
    from filaire.sim.usd_reader import cable_paths, end_options, read_cable, read_sockets
    from pxr import Usd

    found = {}
    for sockets in sorted(folder.rglob("sockets.usdc")):
        stage = Usd.Stage.Open(str(next(sockets.parent.glob("filaire_*.usdc"))))
        path = cable_paths(stage)[0]
        for key, socket in read_sockets(sockets).items():
            side = next((s for s in "ab" if f"{key}_plug" in end_options(stage, path, s)), None)
            if key not in found and side is not None:
                found[key] = (key, read_cable(stage, path, {side: f"{key}_plug"}).ends[side][0], socket)
    return list(found.values())


def plugs(folder: Path, runner: Path, hz: int) -> list[dict]:
    """Every plug of Filaire's packs under a folder, pushed into its receptacle in three positions."""
    from filaire import physx
    from filaire.sim.checks import EXPECTED

    offset, iterations = physx.CONTACT_OFFSET, physx.POSITION_ITERATIONS
    items = []
    for key, plug, socket in _connectors(folder):
        keying = str(socket["attrs"].get("filaire:keying", ""))
        if keying in EXPECTED and not plug.moving:
            items.append((key, plug, socket, EXPECTED[keying]))

    def one(item):
        key, plug, socket, fits = item
        depth, reached = float(socket["attrs"]["filaire:insertionDepth"]), {}
        for angle in (0, 90, 180):
            half, start, ends = np.radians(angle) / 2, -(depth + APPROACH), []
            for x, y in NUDGES:
                body = _text_of(x, y, start, 0, 0, np.sin(half), np.cos(half), max(plug.mass, 1e-3), 0, 0, 0,
                                *np.maximum(plug.inertia, 1e-9), 0, 0, 0, 1, 1)  # fmt: skip
                lines = [f"body 0 -1 {body} {iterations} 4"]
                lines += [_hull(0, h, offset, PLUG_FRICTION) for h in plug.mate_hulls]
                lines += [_hull(-1, h, offset, PLUG_FRICTION) for h in socket["hulls"]]
                lines += [f"push 0 0 0 1 {PLUG_SPEED} {PLUG_FORCE}"]
                seconds = (depth + APPROACH) / PLUG_SPEED + 0.3
                report, table = simulate(runner, "\n".join(lines) + "\n", hz, seconds, poses=True)
                ends.append((table[-1, 3] + depth) / depth if report["finite"] else -1.0)
            reached[angle] = float(np.median(ends))
        read = ", ".join(f"{a} degrees: {100 * r:.0f} %" for a, r in reached.items())
        wrong = [a for a, r in reached.items() if (r >= IN) != (a in fits)]
        read = f"goes in by {read} of its {1e3 * depth:.1f} mm; its keying takes {sorted(fits)}"
        return {"what": key, "kind": "plug", "read": read, "failed": [read] if wrong else []}

    return _all(one, items)


def latches(folder: Path, runner: Path, hz: int, iterations: int | None = None) -> list[dict]:
    """Every plug with a latch, pushed in until its latch springs up, then pulled."""
    from filaire import articulation, dp, physx, rj45, sata

    pulls = {"rj45": rj45.LATCHED_MIN, "sata": sata.LATCH_STRENGTH, "dp": dp.LATCHED_MIN, "lc": 20.0}
    items = [c for c in _connectors(folder) if c[2]["attrs"].get("filaire:articulated") in pulls]
    counts = iterations or physx.POSITION_ITERATIONS

    def frame(part) -> tuple:  # of a joint: its x along the joint's axis
        axis = np.asarray(part.axis, float) / np.linalg.norm(part.axis)
        q = np.r_[np.cross([1.0, 0.0, 0.0], axis), 1.0 + axis[0]]
        return (*part.anchor, *(q / np.linalg.norm(q)))

    def one(item):
        key, plug, socket = item
        depth, pull = (
            float(socket["attrs"]["filaire:insertionDepth"]),
            pulls[socket["attrs"]["filaire:articulated"]],
        )
        start, offset = -(depth + APPROACH), physx.CONTACT_OFFSET
        pushed = (depth + APPROACH) / PLUG_SPEED + 0.6

        def pull_it(x: float, y: float) -> tuple[float, float]:
            def body(index: int, mass: float, centre, inertia) -> str:
                values = _text_of(x, y, start, 0, 0, 0, 1, mass, *centre, *inertia, 0, 0, 0, 1, 1)
                return f"body {index} 0 {values} {counts} 4"

            lines = [f"articulation 0 0 {counts} 4 0"]
            lines += [body(0, max(plug.mass, 1e-3), (0, 0, 0), np.maximum(plug.inertia, 1e-9))]
            lines += [_hull(0, h, offset, LATCH_FRICTION) for h in plug.mate_hulls]
            lines += [_hull(-1, h, offset, LATCH_FRICTION) for h in socket["hulls"]]
            for i, part in enumerate(plug.moving, 1):
                centre = np.vstack(part.body.mate_hulls).mean(0)
                lines += [body(i, max(part.body.mass, 1e-6), centre, np.maximum(part.body.inertia, 1e-13))]
                lines += [_hull(i, h, offset, LATCH_FRICTION) for h in part.body.mate_hulls]
                limits = (1, *part.limits) if part.limits else (0, 0, 0)
                drive = (part.stiffness, part.damping, articulation.armature(part.stiffness), 0, *limits, 0)
                lines += [f"joint 0 0 {i} {part.kind} {_text_of(*frame(part), *frame(part), *drive)}"]
            lines += [f"push 0 0 0 1 {PLUG_SPEED} {LATCH_FORCE} {pushed} {pull}"]
            report, table = simulate(runner, "\n".join(lines) + "\n", hz, pushed + 0.6, poses=True)
            if not report["finite"]:
                return -1e3, -1e3
            return 1e3 * table[int(pushed * hz) - 1, 3], 1e3 * table[-1, 3]

        inside, after = np.median([pull_it(x, y) for x, y in NUDGES], axis=0)
        read = f"goes {inside:.2f} mm past its latched place, and stays at {after:+.2f} mm under {pull:.0f} N"
        held = inside > 0 and abs(after) < SLACK
        return {"what": f"latch of {key}", "kind": "latch", "read": read, "failed": [] if held else [read]}

    return _all(one, items)
