"""One Python entry point for the four generators: ``primvaria.generate``.

Each generator has its own command line, with names that differ (Granulaire's ``--count`` is a
number of grain shapes, each drawn ``--copies`` times; Quincaillerie takes a kind and a size where
the others take a preset). ``generate`` gives them one signature, calls the generator's own
command line, which is tested and checks its options, and reads the pack it wrote back with
primvaria-contract::

    import primvaria
    result = primvaria.generate("filaire", "usb_c", seed=3, count=2, engines="newton")
    result.files        # the OpenUSD files written
    result.instances    # one row per asset: what was drawn and what was measured

Options are the generator's own command-line options in Python form: ``engines="newton"`` for
``--engines newton``, ``usdz=True`` for ``--usdz``, ``no_physics=True`` for ``--no-physics``. An
option the generator does not take is refused with the ones it does.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

from primvaria_contract.pack import read_manifest, read_table

from .suite import get_member

__all__ = ["generate", "Result", "describe", "options", "quincaillerie_preset", "LIMITS"]

# what each generator calls the number of distinct assets drawn
COUNT_OPTION = {"granulaire": "count", "maillage": "count", "filaire": "count", "quincaillerie": "count"}
# the most distinct assets a request asks for, where a shared machine runs it (the Hugging Face
# Space): enough to see the variation, little enough for a minute of CPU. Not enforced here.
LIMITS = {"granulaire": 50, "maillage": 4, "filaire": 6, "quincaillerie": 10}
# options generate() sets itself, from its own arguments
OWN = {"preset", "seed", "out", "count", "shapes", "kind", "key", "help", "length"}
# Quincaillerie's asset names: their prefix gives the kind
QUINCAILLERIE_KINDS = {
    "ISO4017": "screw",
    "ISO4014": "bolt",
    "ISO4762": "cap_screw",
    "ISO4032": "nut",
    "ISO7089": "washer",
    "ISO8734": "pin",
    "PinBlock": "pin_block",
    "Cell": "cell",
    "Holder": "holder",
    "NIST_round_peg": "peg",
    "NIST_rect_peg": "peg",
    "NIST_round_hole": "peg_hole",
    "NIST_rect_hole": "peg_hole",
}


@dataclass
class Result:
    """What ``generate`` wrote: the pack folder, its OpenUSD files, and the pack read back."""

    generator: str
    preset: str
    folder: Path
    files: list[Path] = field(default_factory=list)
    manifest: dict = field(default_factory=dict)
    instances: list[dict] = field(default_factory=list)


def _generate_parser(generator: str) -> argparse.ArgumentParser:
    """The ``generate`` subcommand's parser of a generator."""
    parser = get_member(generator).cli_module().build_parser()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction) and "generate" in action.choices:
            return action.choices["generate"]
    raise LookupError(f"{generator} has no generate command")


def options(generator: str) -> dict[str, str]:
    """The options ``generate`` passes on to a generator: {python name: what it does}."""
    found = {}
    for action in _generate_parser(generator)._actions:
        longs = [s for s in action.option_strings if s.startswith("--") and not s.startswith("--no-")]
        if not longs or action.dest in OWN:
            continue
        found[longs[0][2:].replace("-", "_")] = options_help(action)
    return found


def _kind(action: argparse.Action) -> dict:
    """An option's value as a form would ask for it: type, default, choices."""
    if isinstance(action, argparse.BooleanOptionalAction) or action.nargs == 0:
        return {"type": "bool", "default": bool(action.default)}
    default = list(action.default) if isinstance(action.default, tuple) else action.default
    found = {"type": "str", "default": default}
    if action.type in (int, float):
        found["type"] = action.type.__name__
    if action.choices is not None:
        found["type"], found["choices"] = "choice", list(action.choices)
    return found


def _quincaillerie_catalogue() -> tuple[list[str], dict[str, list[float]]]:
    """Quincaillerie's catalogue names, and the standard lengths of each threaded kind and size."""
    from quincaillerie import catalog
    from quincaillerie.generator import catalog_parts

    names = [
        catalog.asset_name(p.kind, p.key, getattr(p, "length", None), getattr(p, "hole_class", None))
        if getattr(p, "hole_class", None)
        else catalog.asset_name(p.kind, p.key, getattr(p, "length", None))
        for p in catalog_parts()
    ]
    lengths = {}
    for size in catalog.SIZES:
        lengths[f"ISO4017_{size}"] = [float(x) for x in catalog.LENGTHS]
        lengths[f"ISO4014_{size}"] = [float(x) for x in catalog.BOLT[size]["lengths"]]
        lengths[f"ISO4762_{size}"] = [float(x) for x in catalog.CAP_SCREW[size]["lengths"]]
    for d, pin in getattr(catalog, "PINS", {}).items():  # dowel pins, from quincaillerie 0.8.0b1
        lo, hi = pin["lengths"]
        lengths[f"ISO8734_{d}"] = [float(x) for x in catalog.PIN_LENGTHS if lo <= x <= hi]
    return names, lengths


def describe(generator: str) -> dict:
    """What a generator offers, for a form or an agent: its presets, how many assets it draws, and
    each option with its type, default and choices.

    Returns ``{"generator", "version", "presets", "lengths", "count", "options"}``. ``presets``
    are the names ``generate`` takes; for Quincaillerie, its catalogue (``ISO4762_M8x30``...),
    where a threaded part also takes another length by name, from ``lengths``
    (``{"ISO4762_M8": [8.0, 10.0, ...]}``). ``count`` is ``{"option", "default", "min", "max"}``,
    ``max`` being ``LIMITS``, a bound for shared machines that ``generate`` does not enforce.
    ``options`` is ``{python name: {"help", "type", "default", "choices"?}}``, type one of bool,
    int, float, str, choice.
    """
    member = get_member(generator)
    parser = _generate_parser(generator)
    actions = {a.dest: a for a in parser._actions}
    if generator == "quincaillerie":
        presets, lengths = _quincaillerie_catalogue()
    else:
        presets, lengths = sorted(actions["preset"].choices), {}
    # by its option rather than its destination: Granulaire's --count was stored as "shapes" up
    # to 0.9.0b1, the release on PyPI until its next one, and as "count" since
    by_option = {s: a for a in parser._actions for s in a.option_strings}
    count = by_option[f"--{COUNT_OPTION[generator]}"]
    described = {}
    for action in parser._actions:
        longs = [s for s in action.option_strings if s.startswith("--") and not s.startswith("--no-")]
        if not longs or action.dest in OWN:
            continue
        name = longs[0][2:].replace("-", "_")
        described[name] = {"help": options_help(action), **_kind(action)}
    return {
        "generator": generator,
        "version": member.installed_version,
        "presets": presets,
        "lengths": lengths,
        "count": {
            "option": COUNT_OPTION[generator],
            "default": count.default,
            "min": 1,
            "max": LIMITS[generator],
        },
        "options": described,
    }


def options_help(action: argparse.Action) -> str:
    return (action.help or "").replace("%(default)s", str(action.default))


def quincaillerie_preset(name: str) -> tuple[str, str, float | None]:
    """Kind, size and length of a Quincaillerie asset name: ``ISO4762_M8x30`` is a cap screw M8 of
    30 mm, ``ISO4032_M8`` a nut, ``ISO8734_6x18`` a dowel pin of 6 by 18 mm, ``PinBlock_6F8`` the
    block of a 6 mm pin with its hole reamed F8 (size ``6F8``), ``NIST_rect_peg_8`` a rectangular peg
    of the NIST task board (size ``rect_8``), ``NIST_rect_hole_8`` its hole, ``Cell_AA`` a cell,
    ``Holder_AA`` its holder."""
    peg = re.fullmatch(r"NIST_(round|rect)_(peg|hole)_(\d+)", name)
    if peg:
        shape, part, size = peg.groups()
        return QUINCAILLERIE_KINDS[f"NIST_{shape}_{part}"], f"{shape}_{size}", None
    m = re.fullmatch(r"(ISO\d+|PinBlock|Cell|Holder)_([A-Za-z0-9]+?)(?:x(\d+(?:\.\d+)?))?", name)
    if not m or m.group(1) not in QUINCAILLERIE_KINDS:
        known = ", ".join(f"{k}_..." for k in QUINCAILLERIE_KINDS)
        raise ValueError(f"not a Quincaillerie asset name: {name!r} (names start with {known})")
    length = float(m.group(3)) if m.group(3) else None
    return QUINCAILLERIE_KINDS[m.group(1)], m.group(2), length


def _option_args(generator: str, given: dict) -> list[str]:
    parser = _generate_parser(generator)
    by_name = {}
    for action in parser._actions:
        for s in action.option_strings:
            if s.startswith("--") and not s.startswith("--no-"):
                by_name[s[2:].replace("-", "_")] = (s, action)
    args = []
    for name, value in given.items():
        if (
            name.startswith("no_")
            and name[3:] in by_name
            and isinstance(by_name[name[3:]][1], argparse.BooleanOptionalAction)
        ):
            name, value = name[3:], not value
        if name in OWN or name not in by_name:
            known = ", ".join(sorted(options(generator)))
            raise TypeError(f"{generator}: unknown option {name!r}; known: {known}")
        flag, action = by_name[name]
        if isinstance(action, argparse.BooleanOptionalAction):
            args.append(flag if value else f"--no-{flag[2:]}")
        elif action.nargs == 0:  # a flag: on or left out
            if value:
                args.append(flag)
        elif value is not None:
            text = ",".join(map(str, value)) if isinstance(value, (list, tuple, set)) else str(value)
            args += [flag, text]
    return args


def generate(
    generator: str,
    preset: str,
    seed: int = 0,
    out: str | Path = "out",
    count: int | None = None,
    **opts,
) -> Result:
    """Generate assets with one of the suite's generators and return what was written.

    Args:
        generator: "granulaire", "maillage", "filaire" or "quincaillerie".
        preset: the generator's preset ("rice", "napkin", "usb_c"); for Quincaillerie, the asset's
            name as the catalogue gives it ("ISO4762_M8x30", "ISO4032_M8", "Cell_AA").
        seed: the seed of every draw; the same seed, version and options give the same assets.
        out: the folder the pack is written in, as <out>/<preset>/.
        count: how many distinct assets to draw (Granulaire: grain shapes); the generator's
            default when None.
        **opts: the generator's other options, by their command-line name in Python form
            (engines="newton", usdz=True, no_physics=True); see ``primvaria.options(generator)``.

    Returns:
        Result: the pack folder, the OpenUSD files written, the manifest, and one row per asset
        with what was drawn and what was measured.
    """
    member = get_member(generator)
    if member.installed_version is None:
        raise ModuleNotFoundError(f"{generator} is not installed (pip install {generator})")
    argv = ["generate"]
    if generator == "quincaillerie":
        kind, size, length = quincaillerie_preset(preset)
        if kind == "pin_block":  # 6F8: a 6 mm pin's block, its hole reamed F8
            size, hole_class = size[:-2], size[-2:]
            argv += [kind, size, "--hole-class", hole_class]
        else:
            argv += [kind, size] + (["--length", f"{length:g}"] if length else [])
    else:
        argv += ["--preset", preset]
    argv += ["--seed", str(seed), "--out", str(out)]
    if count is not None:
        argv += [f"--{COUNT_OPTION[generator]}", str(count)]
    argv += _option_args(generator, opts)
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        try:
            code = member.cli_main()(argv)
        except SystemExit as e:  # argparse refused something
            code = e.code
    if code:
        said = (stderr.getvalue() or stdout.getvalue()).strip().splitlines()
        reason = next((line for line in reversed(said) if "error" in line.lower()), said[-1] if said else "")
        raise RuntimeError(f"{generator} {' '.join(argv)} failed: {reason}")
    folder = Path(out) / preset
    manifest = read_manifest(folder)
    return Result(
        generator=generator,
        preset=preset,
        folder=folder,
        files=[folder / f for f in manifest.get("files", [])],
        manifest=manifest,
        instances=read_table(folder),
    )
