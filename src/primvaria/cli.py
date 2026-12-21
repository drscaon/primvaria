"""Command line of the suite.

``primvaria list`` shows the generators and their installed versions;
``primvaria compose`` writes one stage that references assets from the generators' outputs;
``primvaria mjcf`` writes the MuJoCo model (MJCF) of generated files;
``primvaria <generator> ...`` runs that generator's own command line, so
``primvaria granulaire generate --preset beach_sand`` is the same as
``granulaire generate --preset beach_sand``.
"""

from __future__ import annotations

import sys

from . import __version__
from .suite import MEMBERS, get_member

USAGE = f"""\
usage: primvaria [--version] <command> [args...]

Physics-ready variability for Physical AI, in OpenUSD.

commands:
  list                 the generators of the suite and their installed versions
  compose OUT INPUT... one stage with the assets of generator outputs (folders or files)
                       on the shared ground (primvaria compose --help)
  mjcf INPUT...        the MuJoCo model (MJCF) of generated files, beside them
                       (primvaria mjcf --help)
  <generator> [args]   run a generator's command line ({", ".join(m.name for m in MEMBERS)});
                       'primvaria <generator> generate --help' explains every option

examples:
  primvaria list
  primvaria compose scene.usda output/crushed_gravel output/tea_towel output/usb_c
  primvaria granulaire generate --preset beach_sand
  primvaria mjcf output/usb_c
  primvaria filaire generate --help

from Python: primvaria.generate(generator, preset, ...) writes a pack, primvaria.describe(generator)
lists a generator's presets and options.

documentation: https://primvaria.com, https://github.com/drscaon/primvaria
"""


def _list() -> int:
    width = max(len(m.name) for m in MEMBERS)
    for m in MEMBERS:
        installed = m.installed_version or "not installed"
        print(f"{m.name:<{width}}  {installed:<14}  {m.summary}")
    return 0


def _compose(args: list[str]) -> int:
    import argparse

    from primvaria_contract.contract import engine_list

    from .compose import ENGINES, check, compose, layer_path

    ap = argparse.ArgumentParser(
        prog="primvaria compose",
        description="Write one OpenUSD stage that references the assets of generator outputs, side by "
        "side on the shared ground, and check it against the contract. Each asset keeps its own file, "
        "materials and pose; the stage only references them.",
        epilog="examples:\n"
        "  primvaria compose scene.usda output/crushed_gravel output/tea_towel output/usb_c\n"
        "      every asset of three packs, in rows on one ground\n"
        "  primvaria compose scene.usda output --limit 2 --width 1\n"
        "      two assets of every pack under output/, in rows 1 m wide\n\n"
        "documentation: https://github.com/drscaon/primvaria#usage",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("out", help="the stage to write (.usda, .usdc or .usd)")
    ap.add_argument(
        "inputs", nargs="+", help="generator output folders (searched for their packs) or OpenUSD files"
    )
    ap.add_argument(
        "--limit", type=int, metavar="N", help="at most N assets from each file (default: every asset)"
    )
    ap.add_argument(
        "--gap", type=float, default=0.05, metavar="M", help="space between assets, m (default: 0.05)"
    )
    ap.add_argument(
        "--width", type=float, default=2.0, metavar="M", help="width of a row of assets, m (default: 2)"
    )
    ap.add_argument(
        "--engines",
        default=",".join(ENGINES),
        metavar="LIST",
        help="engine layers written beside the stage, from the assets' own, comma-separated, or none "
        f"(default: {','.join(ENGINES)})",
    )
    ap.add_argument(
        "--no-check",
        action="store_true",
        help="do not check the stage against the contract (by default it is checked; problems exit with 1)",
    )
    a = ap.parse_args(args)
    try:
        engines = engine_list(a.engines)
    except ValueError as e:
        ap.error(str(e))
    if a.limit is not None and a.limit < 1:
        ap.error("--limit must be at least 1")
    try:
        stage, assets = compose(a.out, a.inputs, limit=a.limit, gap=a.gap, width=a.width, engines=engines)
    except (FileNotFoundError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    by_generator = {}
    for asset in assets:
        by_generator[asset.generator] = by_generator.get(asset.generator, 0) + 1
    counts = ", ".join(f"{n} {g}" for g, n in by_generator.items())
    print(f"{a.out}: {len(assets)} assets ({counts})")
    for engine in engines:
        if layer_path(a.out, engine).exists():
            print(f"  {layer_path(a.out, engine)}: the {engine} layer")
    if a.no_check:
        return 0
    problems = check(stage)
    for p in problems:
        print(f"  {p}", file=sys.stderr)
    print("conforms to the contract" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


ENGINE_LAYERS = ("_newton", "_physx", "_omniphysics")


def _usd_files(inputs: list[str]) -> list:
    """The generated files of the inputs: files as given, folders searched (engine layers left out)."""
    from pathlib import Path

    files = []
    for i in map(Path, inputs):
        if i.is_dir():
            found = sorted(
                p
                for p in i.rglob("*.usd*")
                if p.suffix in (".usd", ".usda", ".usdc")
                and not p.stem.endswith(ENGINE_LAYERS)
                and "materials" not in p.parts
            )
            files += found
        elif i.exists():
            files.append(i)
        else:
            raise FileNotFoundError(f"{i} does not exist")
    return files


def _mjcf(args: list[str]) -> int:
    import argparse

    from .mjcf import ExportError, export

    ap = argparse.ArgumentParser(
        prog="primvaria mjcf",
        description="Write the MuJoCo model (MJCF) of generated OpenUSD files, from the files only: "
        "rigid bodies, colliders, joints and their springs, cloth, visual meshes. One self-contained .xml "
        "per file, beside it.",
        epilog="examples:\n"
        "  primvaria mjcf output/usb_c\n"
        "      the model of each file of the pack, output/usb_c/*.xml\n"
        "  primvaria mjcf scene.usda -o scene.xml\n"
        "      a stage made by primvaria compose\n"
        "  primvaria mjcf output/beach_sand --scale 50\n"
        "      sand, too small for MuJoCo at real scale, in scaled units\n\n"
        "documentation: https://primvaria.com/mjcf/",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("inputs", nargs="+", help="generated OpenUSD files, or folders to search")
    ap.add_argument(
        "-o", "--out", help="the MJCF file to write, for a single input (default: beside it, .xml)"
    )
    ap.add_argument(
        "--scale",
        type=float,
        default=1.0,
        metavar="K",
        help="scaled units for grains too small for MuJoCo: lengths and gravity x K, masses x K³, the "
        "motion the same in time; not for files with joints or cloth (default: 1, real scale)",
    )
    ap.add_argument(
        "--no-check",
        action="store_true",
        help="write without compiling the model in MuJoCo first (the check needs MuJoCo, pip install "
        "'primvaria[sim]'; without it the file is written unchecked)",
    )
    a = ap.parse_args(args)
    try:
        files = _usd_files(a.inputs)
    except FileNotFoundError as e:
        ap.error(str(e))
    if a.out and len(files) != 1:
        ap.error(f"--out needs a single input file ({len(files)} found)")
    failed = 0
    for f in files:
        try:
            out = export(f, a.out, scale=a.scale, check=not a.no_check)
        except ExportError as e:
            print(f"{f}: {e}", file=sys.stderr)
            failed += 1
            continue
        print(f"{out}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(USAGE, end="")
        return 0
    command, rest = args[0], args[1:]
    if command in ("-V", "--version"):
        print(f"primvaria {__version__}")
        return 0
    if command == "list":
        return _list()
    if command == "compose":
        return _compose(rest)
    if command == "mjcf":
        return _mjcf(rest)
    try:
        member = get_member(command)
    except KeyError as e:
        print(f"error: {e.args[0]}", file=sys.stderr)
        return 2
    if member.installed_version is None:
        print(f"error: {member.name} is not installed (pip install {member.name})", file=sys.stderr)
        return 2
    return member.cli_main()(rest) or 0


if __name__ == "__main__":
    raise SystemExit(main())
