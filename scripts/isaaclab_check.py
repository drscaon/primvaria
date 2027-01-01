"""Isaac Lab on CPU: every cable, every grain and a selection of the parts, a different one in each
environment.

    python scripts/isaaclab_check.py generate packs/            # with primvaria and the generators
    .isaaclab/bin/python scripts/isaaclab_check.py run packs/   # writes packs/isaaclab.json and .md

Two environments, because Isaac Lab pins its own usd-core and MuJoCo (docs/isaaclab.md).

`generate` writes a batch per preset, one file per asset (`primvaria split`): two cables of each preset,
laid straight and, for those that can be, in a coil; eight grains of each; eight of each part in PARTS.
packs/isaaclab.json lists them.

`run` drops each batch with examples/isaaclab/batch.py, the script of the page, as it is: Newton's MuJoCo
Warp solver, steps of 1/120 s, from 5 cm. After 2 s every asset must be at rest, slower than 5 cm/s over
the last half second, and its centre of mass above the ground. The three finest grains may lie up to
0.06 mm under it: a contact gives way by about 0.05 mm, more than they measure.

CI runs all of it before a new major version only, the tag vX.0.0, or by hand on a branch whose name ends
so (docs/releases.md). On a commit it runs the two examples of docs/isaaclab.md. Exits 1 if a batch fails.
See docs/trials/isaaclab-cpu.md.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BATCH = Path(__file__).resolve().parent.parent / "examples" / "isaaclab" / "batch.py"
AT_REST = 0.05  # m/s, as in batch.py
FINEST, SINK = ("dune_sand", "lunar_regolith", "martian_regolith"), -0.06  # mm
CABLES, OTHERS = 2, 8  # how many different ones share a batch
STRAIGHT, COILED = ("0.4", "20"), ("1", "60")  # length (m) and segments
# different plugs with a latch exceed the contact masks MuJoCo compiles: there Newton finds the contacts
OWN_CONTACTS = "fiber_"
PARTS = [
    ("nut", "M4"), ("nut", "M8"), ("screw", "M5"), ("bolt", "M8"), ("cap_screw", "M6"), ("washer", "M8"),
    ("pin", "8"), ("pin_block", "8"), ("peg", "round_8"), ("peg_hole", "round_8"), ("peg", "rect_8"),
    ("peg_hole", "rect_8"), ("cell", "AA"), ("holder", "AA"), ("holder", "CR2032"),
]  # fmt: skip
# a line of batch.py: environment, mass, lowest centre, fastest, asset
LINE = re.compile(r"^\s*\d+\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+_newton)\b", re.M)
TOO_LONG = 900  # s


def batches() -> list[dict]:
    """What to generate: the generator, the preset, the options of its pack and what to split of it."""
    import filaire
    import granulaire.presets
    from filaire.generator import coils

    found = []

    def add(generator: str, preset: str, options: list[str], pack: str = ".", contacts: str = "mujoco"):
        batch = {"generator": generator, "preset": preset, "options": options, "pack": pack}
        found.append(batch | {"contacts": contacts})

    for preset in sorted(filaire.PRESETS):
        layouts = {"straight": STRAIGHT}
        if coils(filaire.PRESETS[preset]["profile"]):  # not the wide flat ones
            layouts["coil"] = COILED
        for layout, (length, segments) in layouts.items():
            options = ["--preset", preset, "--count", str(CABLES), "--length", length, "--layout", layout]
            options += ["--max-segments", segments, "--no-vary", "ends,length"]
            contacts = "newton" if preset.startswith(OWN_CONTACTS) else "mujoco"
            # the cables' own file: the pack has the sockets in another
            add("filaire", f"{preset} {layout}", options, f"{preset}/filaire_{preset}.usdc", contacts)
    for preset in sorted(granulaire.presets.PRESETS):
        options = ["--preset", preset, "--count", str(OTHERS), "--copies", "1", "--no-deformable"]
        add("granulaire", preset, options)
    for kind, key in PARTS:
        options = [kind, key, "--count", str(OTHERS), "--detail", "low", "--no-scene"]
        # a dented can has more colliders than a sound one
        add("quincaillerie", f"{kind} {key}", options + ["--no-vary", "defect"] * (kind == "cell"))
    return found


def write(batch: dict, folder: Path) -> dict:
    """A batch's pack, and one file per asset beside it, for Newton."""
    out = folder / "isaaclab" / f"{batch['generator']}_{batch['preset']}".replace(" ", "_")
    pack, assets = out / "pack", out / "assets"
    for command in (
        [batch["generator"], "generate", *batch["options"], "--out", str(pack)],
        ["primvaria", "split", str(pack / batch["pack"]), "--out", str(assets), "--engines", "newton"],
    ):
        done = subprocess.run([sys.executable, "-m", *command], capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f"{' '.join(command)}\n{done.stderr.strip()}")
    files = sorted(str(f.relative_to(folder)) for f in assets.glob("*_newton.usda"))
    return {k: batch[k] for k in ("generator", "preset", "contacts")} | {"files": files}


def generate(folder: Path, jobs: int) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(jobs) as pool:
        found = list(pool.map(lambda b: write(b, folder), batches()))
    (folder / "isaaclab.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    print(f"{len(found)} batches, {sum(len(b['files']) for b in found)} assets")


def verdict(batch: dict, printed: str) -> dict:
    """What batch.py printed of a batch, and what is wrong in it."""
    rows = [tuple(map(float, line[:3])) for line in LINE.findall(printed)]
    failed = []
    if len(rows) != len(batch["files"]):
        last = (printed.strip().splitlines() or ["nothing printed"])[-1]
        failed.append(f"{len(rows)} of {len(batch['files'])} assets reported: {last[:200]}")
    floor = SINK if batch["preset"] in FINEST else 0.0
    for i, (_, lowest, fastest) in enumerate(rows):
        if not fastest < AT_REST:  # nan too
            failed.append(f"environment {i} not at rest: {fastest:.3g} m/s")
        if not lowest > floor:
            failed.append(f"environment {i}: centre of mass at {lowest:.3g} mm")
    found = {"environments": len(rows), "failed": failed}
    if rows:
        mass, lowest, fastest = zip(*rows, strict=True)
        found |= {"mass_g": [min(mass), max(mass)], "lowest_mm": min(lowest), "fastest": max(fastest)}
    return batch | found


def drop(batch: dict, folder: Path) -> dict:
    command = [sys.executable, str(BATCH), *(str(folder / f) for f in batch["files"])]
    try:
        done = subprocess.run(
            [*command, "--contacts", batch["contacts"]], capture_output=True, text=True, timeout=TOO_LONG
        )
        found = verdict(batch, done.stdout + done.stderr)
    except subprocess.TimeoutExpired:
        found = batch | {"environments": 0, "failed": [f"not done after {TOO_LONG} s"]}
    outcome = "FAIL " + "; ".join(found["failed"]) if found["failed"] else f"{found['environments']} at rest"
    print(f"{batch['generator']:14} {batch['preset']:28} {outcome}", flush=True)
    return found


def report(folder: Path, found: list[dict], seconds: float) -> None:
    """packs/isaaclab.md, for people, and isaaclab.json."""
    from importlib.metadata import version

    versions = {name: version(name) for name in ("isaaclab", "newton")}
    (folder / "isaaclab.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    lines = [
        f"Isaac Lab {versions['isaaclab']} with Newton {versions['newton']} on CPU, {len(found)} batches in"
        f" {seconds / 60:.0f} minutes: a different asset in each environment, dropped from 5 cm, at 1/120 s.",
        "",
        "| Generator | Batch | Environments | Mass, g | Result |",
        "|---|---|---|---|---|",
    ]
    for r in found:
        result = "FAIL: " + "; ".join(r["failed"]) if r["failed"] else "at rest"
        low, high = r.get("mass_g", (0, 0))
        mass = f"{low:.4g} to {high:.4g}" if high else "under 0.001"
        lines.append(f"| {r['generator']} | {r['preset']} | {r['environments']} | {mass} | {result} |")
    (folder / "isaaclab.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=" ".join(__doc__.split("\n\n")[0].split()))
    steps = parser.add_subparsers(dest="step", required=True)
    for name, what in (("generate", "write the batches"), ("run", "drop them in Isaac Lab")):
        step = steps.add_parser(name, help=what)
        step.add_argument("folder", type=Path)
        step.add_argument("--jobs", type=int, default=os.cpu_count(), help="at once (default: %(default)s)")
    args = parser.parse_args(argv)
    if args.step == "generate":
        generate(args.folder, args.jobs)
        return 0
    listed = json.loads((args.folder / "isaaclab.json").read_text(encoding="utf-8"))
    start = time.time()
    found = [drop(listed[0], args.folder)]  # alone: the first one compiles Newton's kernels for the others
    with ThreadPoolExecutor(args.jobs) as pool:
        found += pool.map(lambda b: drop(b, args.folder), listed[1:])
    report(args.folder, found, time.time() - start)
    failed = sum(bool(r["failed"]) for r in found)
    print(f"{len(found) - failed} of {len(found)} batches pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
