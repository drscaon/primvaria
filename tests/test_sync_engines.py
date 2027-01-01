"""The engine matrix has one source, docs/engines.json; the README and the site follow it."""

import html
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("sync_engines", ROOT / "scripts" / "sync_engines.py")
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)
DATA = json.loads(sync.SOURCE.read_text(encoding="utf-8"))
NAMES = {"mujoco": "MuJoCo", "isaaclab": "Isaac Lab", "physx": "PhysX", "blender": "Blender"}


def engines_of(cells: dict) -> list[str]:
    return [name for key, name in NAMES.items() if cells[key]["status"] == "tested"]


def test_readme_and_site_are_up_to_date(capsys):
    assert sync.main(["--check"]) == 0, capsys.readouterr().out


def test_the_home_page_names_every_engine_the_cables_are_tested_in():
    """Isaac Lab and PhysX joined the matrix, and the page went on naming MuJoCo and Blender alone."""
    cells = DATA["generators"]["filaire"]
    checked = re.search(r"<li><b>Checked in .*?</li>", sync.HOME.read_text(encoding="utf-8"), re.S).group(0)
    assert [name for name in engines_of(cells) if name not in checked] == []


def test_the_site_s_descriptions_name_every_engine():
    """What search engines and link previews show of the home page and of the matrix."""
    names = {name for cells in DATA["generators"].values() for name in engines_of(cells)}
    assert names == set(NAMES.values())
    build = (ROOT / "site" / "build.py").read_text(encoding="utf-8")
    home, matrix = (
        re.search(rf'site\["{path}"\] = wrap\((.*?)\n    \)', build, re.S).group(1)
        for path in ("/", "/engines/")
    )
    data = (ROOT / "site" / "jsonld.json").read_text(encoding="utf-8")
    for text in (home, matrix, data):
        assert [name for name in names if name not in text] == []


def test_every_generator_has_every_engine():
    keys = [e["key"] for e in DATA["engines"]]
    assert list(DATA["generators"]) == ["granulaire", "maillage", "filaire", "quincaillerie"]
    for cells in DATA["generators"].values():
        assert all(cells[k]["status"] in sync.CSS and cells[k]["readme"] for k in keys)


def test_counts_come_from_the_installed_generators():
    numbers = sync.counts()
    page = sync.render(DATA, numbers)[sync.HOME]
    for name, cells in DATA["generators"].items():
        assert all(n > 0 for n in numbers[name].values())
        assert cells["facts"].format(**numbers[name]) in page


def test_a_stale_table_is_rewritten():
    stale = sync.README.read_text(encoding="utf-8").replace("tested: pile", "tested: heap")
    assert (
        sync.between(stale, sync.readme_table(DATA), "README.md")
        == sync.render(DATA, sync.counts())[sync.README]
    )


def test_the_site_table_has_a_title_for_every_column():
    """The header comes from docs/engines.json like the rows: a new engine gets its title."""
    page = sync.PAGE.read_text(encoding="utf-8")
    header = re.search(r"<thead><tr>(.*?)</tr></thead>", page).group(1)
    titles = re.findall(r"<th>(.*?)</th>", header)
    assert titles == ["Generator"] + [html.escape(e["title"]) for e in DATA["engines"]]
    for row in re.findall(r'<tr><th scope="row">.*?</tr>', page, re.S):
        assert row.count("<td") == len(titles) - 1
