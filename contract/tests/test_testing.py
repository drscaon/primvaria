"""The shared tests are importable, and find the generator whose tests import them."""

import importlib
import json

import pytest

from primvaria_contract.testing import find_generator


@pytest.mark.parametrize("module", ["contract", "pack", "golden"])
def test_each_module_imports_and_has_tests(module):
    found = importlib.import_module(f"primvaria_contract.testing.{module}")
    assert any(name.startswith("test_") for name in vars(found))


def test_the_generator_is_the_package_with_a_contract(tmp_path):
    (tmp_path / "src" / "notes").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    with pytest.raises(LookupError, match="no single generator"):
        find_generator(tmp_path / "tests" / "test_contract.py")


def test_the_references_of_every_asset_are_written_and_read_back(tmp_path):
    from primvaria_contract.testing import golden

    (tmp_path / "golden").mkdir()
    cases = {
        "package": "x",
        "cases": [],
        "every": {
            "args": ["generate", "{name}", "--seed", "7"],
            "names": {"M8x30": ["screw", "M8"], "rice": []},
        },
    }
    (tmp_path / "golden" / "cases.json").write_text(json.dumps(cases))
    assert golden.every_asset(tmp_path / "test_golden.py") == {
        "M8x30": ["generate", "screw", "M8", "--seed", "7"],
        "rice": ["generate", "--seed", "7"],
    }
    cases["every"]["names"] = ["rice"]
    (tmp_path / "golden" / "cases.json").write_text(json.dumps(cases))
    assert golden.every_asset(tmp_path / "test_golden.py") == {"rice": ["generate", "rice", "--seed", "7"]}

    rows = [{"name": "a", "mass": "1.5"}, {"name": "b", "mass": "2"}]
    values = {"rice": {"rice/instances.csv": rows}}
    path = tmp_path / "golden" / "every.json"
    assert golden.read_every(path) == {}
    golden.write_every(path, values)
    assert golden.read_every(path) == values
    changed = {"rice/instances.csv": [rows[0], {**rows[1], "mass": "2.1"}]}
    assert golden.differences(golden.read_every(path)["rice"], changed) == [
        "rice/instances.csv row 1 (b): mass '2' became '2.1'"
    ]
