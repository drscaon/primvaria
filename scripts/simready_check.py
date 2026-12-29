"""How the suite's files fare against NVIDIA's SimReady profile for props, on CPU.

SimReady Foundation (https://nvidia.github.io/simready-foundation/) is a set of profiles that
say what a simulation-ready OpenUSD asset holds. Its validator runs without Omniverse, Kit or
a GPU (``pip install simready-validate simready-foundation-tier-core``). This runs it on every
main file under the given folders (engine layers and material libraries left out, since the
validator opens a file with all it composes) and writes a report: which requirements each
generator meets and which it does not, with the validator's own reason.

The packs themselves are scenes (/World with a ground and many assets) with their engine layers
beside them, where the profile describes one prop per folder: on them the report is
information. With ``--export``, every pack found is first exported the way ``generate
--simready`` does (primvaria_contract.simready, each generator's own category table), and only
the exported assets are checked: then any asset that does not pass fails the run, and so does one
with a ``PhysX`` variant set that misses what the profile asks for PhysX, though that part is
optional (docs/simready.md)::

    python scripts/simready_check.py packs                    # report on packs/
    python scripts/simready_check.py packs --export --validator .simready/bin/simready-validate
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

from pxr import Usd

PROFILE = "Robotics-Prop"
VERSION = "5.0.0"
ENGINE_LAYERS = ("_physx", "_omniphysics", "_newton")


def main_files(folders: list[Path]) -> list[Path]:
    """Every OpenUSD file under the folders but engine layers and material libraries."""
    found = []
    for folder in folders:
        for f in sorted(folder.rglob("*.usd[ac]")):
            if f.stem.endswith(ENGINE_LAYERS) or "materials" in f.parts or "simready" in f.parts:
                continue
            found.append(f)
    return found


def describers() -> dict:
    """Each generator's SimReady description (the table its --simready uses); Maillage has none."""
    from filaire import cli as filaire
    from granulaire import cli as granulaire
    from quincaillerie import cli as quincaillerie

    from primvaria_contract import simready

    return {
        "granulaire": simready.by_class(granulaire.SIMREADY, granulaire.SIMREADY_PRESETS),
        "filaire": simready.by_class(filaire.SIMREADY),
        "quincaillerie": simready.by_class(quincaillerie.SIMREADY),
    }


def first(describe, n: int):
    """``describe`` for the first n assets it accepts, None after: a sample of each pack."""
    taken = []

    def sample(row):
        what = describe(row)
        if what is None or len(taken) >= n:
            return None
        taken.append(row)
        return what

    return sample


def export(folders: list[Path], per_pack: int = 3) -> list[Path]:
    """Export every pack under the folders (a folder with an instances.csv) as --simready does,
    its first ``per_pack`` assets; returns the exported assets' files."""
    import csv

    from primvaria_contract import simready

    describe = describers()
    files = []
    for folder in folders:
        for table in sorted(folder.rglob("instances.csv")):
            if "simready" in table.parts:
                continue
            with open(table, newline="", encoding="utf-8") as f:
                head = next(csv.DictReader(f), None)
            if not head or head.get("generator") not in describe:
                continue
            files += simready.export_pack(
                table.parent,
                author="Primvaria CI",
                license="CC-BY-4.0",
                describe=first(describe[head["generator"]], per_pack),
            )
    return files


def generator_of(path: Path) -> str:
    """The generator that wrote a file, from its assets (primvaria:generator), or '?'."""
    stage = Usd.Stage.Open(str(path))
    for prim in stage.Traverse():
        attr = prim.GetAttribute("primvaria:generator")
        if attr and attr.Get():
            return str(attr.Get())
    return "?"


def validate(path: Path, validator: str, profile: str, version: str) -> dict:
    """The validator's features summary for one file: {feature: {...}}; {} when it gave none."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "result.json"
        cmd = [validator, "--profile", profile, "--version", version, str(path), "--output", str(out)]
        subprocess.run(cmd, capture_output=True, text=True)  # exit 1 when the profile is not met
        if not out.exists():
            return {}
        data = json.loads(out.read_text(encoding="utf-8"))
    entry = next(iter(data.values()), {}) if data else {}
    return entry.get("features_summary", {})


def engines_of(path: Path) -> list[str]:
    """The engines an exported asset has a variant set for (SimReady's name of each)."""
    prim = Usd.Stage.Open(str(path)).GetDefaultPrim()
    return [
        name for name in ("PhysX", "Newton", "MuJoCo") if prim and prim.GetVariantSets().HasVariantSet(name)
    ]


def blocking(summary: dict, engines: list[str] = ()) -> dict[str, str]:
    """{requirement id: first message} of the requirements that make the profile fail, and of the
    optional ones about the engines the asset says it is ready for."""
    found = {}
    for name, feature in summary.items():
        ours = any(f".{engine}." in name for engine in engines) and not feature.get("passed")
        if not feature.get("blocking_failure") and not ours:
            continue
        ids = ast.literal_eval(feature.get("failing requirements", "[]") or "[]")
        ids += ast.literal_eval(feature.get("optional requirements", "[]") or "[]") if ours else []
        messages = json.loads(feature.get("requirement_messages", "{}") or "{}")
        for rid in ids:
            text = (messages.get(rid) or [""])[0]
            found.setdefault(rid, text.split(". ")[0][:160])
    return found


def report(results: dict[str, list[tuple[Path, dict[str, str]]]], profile: str, version: str) -> str:
    lines = [f"# SimReady {profile} {version}", ""]
    lines += ["See docs/simready.md in primvaria. One row per requirement not met", ""]
    for gen in sorted(results):
        files = results[gen]
        passed = sum(1 for _, b in files if not b)
        lines += [f"## {gen}: {passed} of {len(files)} files meet the profile", ""]
        count, text = defaultdict(int), {}
        for _, found in files:
            for rid, msg in found.items():
                count[rid] += 1
                text.setdefault(rid, msg)
        if count:
            lines += ["| Requirement | Files | Reason (the validator's words) |", "|---|---|---|"]
            for rid in sorted(count):
                lines.append(f"| `{rid}` | {count[rid]} | {text[rid].replace('|', '/')} |")
            lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folders", nargs="+", type=Path)
    parser.add_argument("--validator", default="simready-validate", help="the simready-validate command")
    parser.add_argument("--profile", default=PROFILE)
    parser.add_argument("--version", default=VERSION)
    parser.add_argument("--report", type=Path, help="markdown report (default: <first folder>/simready.md)")
    parser.add_argument(
        "--export",
        action="store_true",
        help="export the packs as --simready does, check only those, fail on any",
    )
    parser.add_argument("--per-pack", type=int, default=3, help="with --export: assets exported per pack")
    args = parser.parse_args(argv)
    results: dict[str, list] = defaultdict(list)
    files = export(args.folders, args.per_pack) if args.export else main_files(args.folders)
    for f in files:
        summary = validate(f, args.validator, args.profile, args.version)
        if not summary:
            print(f"{f}: no result from the validator", file=sys.stderr)
            continue
        results[generator_of(f)].append((f, blocking(summary, engines_of(f) if args.export else ())))
    text = report(results, args.profile, args.version)
    target = args.report or args.folders[0] / "simready.md"
    target.write_text(text, encoding="utf-8")
    print(text)
    if args.export:
        failed = [f for files in results.values() for f, found in files if found]
        checked = sum(len(files) for files in results.values())
        if failed or not checked:
            print(f"{len(failed)} of {checked} exported assets do not meet {args.profile}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
