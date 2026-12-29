"""Reproducibility (contract, section 6, rule 1): a fixed version, preset, seed and options give
the same assets on every platform and Python.

Collected in each generator by ``tests/test_golden.py``, which imports this module. Each case
of the generator's tests/golden/cases.json runs its command line into a temporary folder, reads
back every pack table it wrote (instances.csv, which holds what was drawn and what was
measured, read from the OpenUSD files) and compares it with the reference stored next to it,
tests/golden/<case>.json. Numbers agree to a relative 1e-7, the precision of the table; text
agrees exactly.

Besides these cases, every asset the generator can make is drawn twice and compared with
tests/golden/every.json, before a release (the tests marked slow): "every" in cases.json gives the
command line and the names. A value that changes for any preset is then seen before it goes out.

A failure means the values changed. If the change is wanted, regenerate the references with
PRIMVARIA_GOLDEN_UPDATE=1 pytest tests/test_golden.py, and list the change in the changelog
under "Changed values" (contract, section 12).
"""

import contextlib
import csv
import importlib
import io
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

# the generator's version changes at every release without changing a value
IGNORED = {"version"}
TOLERANCE = 1e-7
UPDATE = os.environ.get("PRIMVARIA_GOLDEN_UPDATE") == "1"


def tables(folder: Path) -> dict:
    """{path of each instances.csv under folder: its rows, ignored columns left out}."""
    found = {}
    for path in sorted(folder.rglob("instances.csv")):
        with path.open(newline="", encoding="utf-8") as f:
            rows = [{k: v for k, v in row.items() if k not in IGNORED} for row in csv.DictReader(f)]
        found[path.relative_to(folder).as_posix()] = rows
    return found


def same(expected: str, actual: str) -> bool:
    """Equal text, or equal numbers within TOLERANCE, token by token for space-separated lists."""
    if expected == actual:
        return True
    a, b = expected.split(), actual.split()
    if len(a) != len(b):
        return False
    for x, y in zip(a, b, strict=True):
        if x == y:
            continue
        try:
            fx, fy = float(x), float(y)
        except ValueError:
            return False
        if not math.isclose(fx, fy, rel_tol=TOLERANCE, abs_tol=1e-12):
            return False
    return True


def differences(expected: dict, actual: dict) -> list:
    """What differs between two results of tables(), in words."""
    found = []
    for table in sorted(set(expected) | set(actual)):
        old, new = expected.get(table), actual.get(table)
        if old is None or new is None:
            found.append(f"{table}: {'missing' if new is None else 'new'}")
            continue
        if len(old) != len(new):
            found.append(f"{table}: {len(new)} rows instead of {len(old)}")
            continue
        for i, (a, b) in enumerate(zip(old, new, strict=True)):
            for key in sorted(set(a) | set(b)):
                if key not in a or key not in b:
                    found.append(f"{table} row {i}: column {key} {'missing' if key not in b else 'new'}")
                elif not same(a[key], b[key]):
                    found.append(f"{table} row {i} ({a.get('name')}): {key} {a[key]!r} became {b[key]!r}")
    return found


def golden_folder(test_file) -> Path:
    """tests/golden beside the generator's test file."""
    return Path(test_file).resolve().parent / "golden"


def golden_setup(test_file) -> dict:
    """tests/golden/cases.json: the generator's package and its cases."""
    return json.loads((golden_folder(test_file) / "cases.json").read_text(encoding="utf-8"))


def every_asset(test_file) -> dict:
    """{name: its command line} of every asset the generator can make, from "every" in
    tests/golden/cases.json: "args", where "{name}" stands for the asset, and "names", a list, or
    {name: the arguments it stands for} when they are not its name. Empty without "every"."""
    every = golden_setup(test_file).get("every", {"args": [], "names": []})
    names = every["names"]
    if isinstance(names, list):
        names = {name: [name] for name in names}
    return {
        name: [a for arg in every["args"] for a in (stands_for if arg == "{name}" else [arg])]
        for name, stands_for in names.items()
    }


def read_every(path: Path) -> dict:
    """{name: tables()} from tests/golden/every.json, whose tables are lists of columns and rows."""
    if not path.exists():
        return {}
    return {
        name: {t: [dict(zip(v["columns"], row, strict=True)) for row in v["rows"]] for t, v in found.items()}
        for name, found in json.loads(path.read_text(encoding="utf-8")).items()
    }


def write_every(path: Path, values: dict) -> None:
    """tests/golden/every.json, one line per asset."""
    lines = []
    for name, found in sorted(values.items()):
        stored = {
            t: {"columns": list(rows[0]) if rows else [], "rows": [list(row.values()) for row in rows]}
            for t, rows in found.items()
        }
        lines.append(f"{json.dumps(name)}: {json.dumps(stored, separators=(',', ':'), ensure_ascii=False)}")
    path.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8")


def pytest_generate_tests(metafunc):
    """One test per case of the generator's tests/golden/cases.json, and one per asset it can make."""
    if "case" in metafunc.fixturenames:
        cases = golden_setup(metafunc.module.__file__)["cases"]
        metafunc.parametrize("case", cases, ids=[case["name"] for case in cases])
    if "asset" in metafunc.fixturenames:
        metafunc.parametrize("asset", list(every_asset(metafunc.module.__file__)))


def test_same_values_as_the_reference(request, case, tmp_path):
    here = golden_folder(request.module.__file__)
    setup = golden_setup(request.module.__file__)
    command = [sys.executable, "-m", setup["package"], *case["args"], "--out", str(tmp_path)]
    subprocess.run(command, check=True, capture_output=True)
    actual = tables(tmp_path)
    assert actual, f"{case['name']}: no instances.csv written"
    reference = here / f"{case['name']}.json"
    if UPDATE:
        reference.write_text(json.dumps(actual, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    expected = json.loads(reference.read_text(encoding="utf-8"))
    found = differences(expected, actual)
    assert not found, f"{case['name']}: values differ from the reference:\n" + "\n".join(found[:20])


@pytest.mark.slow
def test_every_asset_keeps_its_values(request, asset, tmp_path):
    """What 1.0 promises, asset by asset: a release below a new major version changes none of it."""
    test_file = request.module.__file__
    cli = importlib.import_module(golden_setup(test_file)["package"] + ".cli")
    with contextlib.redirect_stdout(io.StringIO()):
        code = cli.main([*every_asset(test_file)[asset], "--out", str(tmp_path)])
    assert not code, f"{asset}: the command failed"
    actual = tables(tmp_path)
    assert actual, f"{asset}: no instances.csv written"
    path = golden_folder(test_file) / "every.json"
    stored = read_every(path)
    if UPDATE:
        write_every(path, {**stored, asset: actual})
        return
    assert asset in stored, f"{asset} has no reference yet: PRIMVARIA_GOLDEN_UPDATE=1 writes it"
    found = differences(stored[asset], actual)
    assert not found, f"{asset}: values differ from the reference:\n" + "\n".join(found[:20])
