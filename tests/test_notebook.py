"""The notebooks' panel: its menus follow one another, its options are those of the chosen asset, and
what it generates is what the code it shows generates. Without a browser: widgets are Python objects."""

import json
import re
import shlex
import zipfile
from pathlib import Path

import pytest

import primvaria

pytest.importorskip("ipywidgets")
for name in ("granulaire", "maillage", "filaire", "quincaillerie"):
    pytest.importorskip(name)

from primvaria.cli import main  # noqa: E402
from primvaria.notebook import FITS, GROUPS, Panel  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def choose(panel, group, family=None, asset=None):
    panel.group.value = group
    if family:
        panel.family.value = family
    if asset:
        panel.asset.value = asset
    return panel


@pytest.fixture
def panel(tmp_path):
    return Panel(out=tmp_path)


def test_every_asset_is_in_its_group_and_family_only(panel):
    for group in GROUPS:
        choose(panel, group)
        offered = []
        for family in panel.family.options:
            panel.family.value = family
            offered += [name for _, name in panel.asset.options]
            assert panel.asset.value == panel.asset.options[0][1]
        assert sorted(offered) == sorted(primvaria.describe(group)["presets"])


@pytest.mark.parametrize(
    ("group", "family", "asset", "options"),
    [
        ("filaire", "Data", "usb_c", {"length", "layout"}),
        ("quincaillerie", "Hex nuts (ISO 4032)", "ISO4032_M8", {"finish", "defect_rate", "with"}),
        ("quincaillerie", "Battery cells", "Cell_AA", {"defect_rate", "with"}),
        ("quincaillerie", "Battery holders", "Holder_AA", {"with"}),
        ("quincaillerie", "Dowel pins (ISO 8734)", "ISO8734_6x18", {"part_length", "finish", "with"}),
        ("granulaire", "Sand", "beach_sand", {"copies", "moisture"}),
        ("granulaire", "Space", "lunar_regolith", {"copies"}),
        ("maillage", "Table", "napkin", {"fabric"}),
    ],
)
def test_the_options_are_those_of_the_asset(panel, group, family, asset, options):
    choose(panel, group, family, asset)
    assert set(panel.shown) == options
    assert list(panel.options.children) == [*panel.shown.values(), panel.note]


def layouts(panel):
    return [value for _, value in panel.shown["layout"].options]


def test_a_wide_flat_cable_is_not_offered_coiled(panel):
    choose(panel, "filaire", "Data", "usb_c")
    assert "coil" in layouts(panel) and not panel.note.value
    panel.shown["layout"].value = "coil"
    panel.asset.value = "sata_data"
    assert "coil" not in layouts(panel) and panel.shown["layout"].value == ""
    assert not panel.note.value  # no length would do


def test_a_cable_too_short_is_not_offered_coiled(panel):
    """A battery lead is sold up to 30 cm: it is offered these lengths, and coiled from a longer one."""
    choose(panel, "filaire", "Robotics", "battery_lead")
    assert {0.1, 0.15, 0.3, 1.0, "preset"} <= {value for _, value in panel.shown["length"].options}
    panel.shown["layout"].value = "coil"
    for length in (0.3, "preset"):
        panel.shown["length"].value = length
        assert "coil" not in layouts(panel) and panel.shown["layout"].value == ""
        assert "coiled from" in panel.note.value
    panel.shown["length"].value = 1.0
    assert "coil" in layouts(panel) and not panel.note.value


@pytest.mark.parametrize(
    ("group", "family", "asset"),
    [
        ("filaire", "Data", "usb_c"),
        ("quincaillerie", "Socket head cap screws (ISO 4762)", "ISO4762_M8x30"),
        ("maillage", "Table", "napkin"),
    ],
)
def test_a_menu_put_back_to_its_first_choice_shows_it(panel, group, family, asset):
    """None would leave the menu empty on the page: ipywidgets reads it as nothing chosen."""
    choose(panel, group, family, asset)
    asked = panel.request()
    menus = [field for field in panel.shown.values() if hasattr(field, "options")]
    assert menus
    for menu in menus:
        chosen = menu.index
        menu.index = len(menu.options) - 1  # as the page does
        menu.index = chosen
        assert menu.index == chosen
    assert panel.request() == asked


def test_a_length_that_the_next_cable_does_not_offer_is_left(panel):
    choose(panel, "filaire", "Robotics", "battery_lead")
    panel.shown["length"].value = 0.15
    choose(panel, "filaire", "Data", "usb_c")
    assert panel.shown["length"].value == 1.0


def test_a_setting_stays_when_the_asset_changes(panel):
    choose(panel, "quincaillerie", "Hex nuts (ISO 4032)")
    panel.shown["finish"].value = "brass"
    choose(panel, "filaire")
    choose(panel, "quincaillerie", "Washers (ISO 7089)", "ISO7089_M6")
    assert panel.request()[2]["finish"] == "brass"


def test_a_cloth_has_no_simready_export(panel):
    choose(panel, "filaire")
    panel.simready.value = True
    assert panel.author in panel.formats.children
    choose(panel, "maillage")
    assert panel.simready not in panel.formats.children and "simready" not in panel.request()[2]


@pytest.mark.parametrize("given", [(), ("author",), ("license",)])
def test_the_export_asks_for_an_author_and_a_licence(panel, given):
    """What is generated is the user's: neither is filled in for them."""
    choose(panel, "quincaillerie", "Hex nuts (ISO 4032)", "ISO4032_M4")
    panel.simready.value = True
    assert panel.author.value == panel.license.value == ""
    for name in given:
        getattr(panel, name).value = "mine"
    panel.generate()
    assert "an author and a licence" in panel.says.value and panel.result is None and panel.save.disabled


def test_defaults_are_left_out_and_the_command_says_the_same(panel):
    choose(panel, "filaire", "Data", "ethernet")
    assert panel.request() == ("filaire", "ethernet", {"seed": 0, "count": 3})
    panel.shown["length"].value = 2.0
    panel._fields["filaire"]["aspects"]["color"].value = False
    python, command = panel.code()
    asked = 'seed=0, count=3, length=2.0, no_vary="color"'
    assert python == f'primvaria.generate("filaire", "ethernet", {asked})'
    assert command == "filaire generate --preset ethernet --seed 0 --count 3 --length 2.0 --no-vary color"


ASKED = {
    "filaire": ("Data", "usb_c", {"length": 2.0, "layout": "coil"}),
    "quincaillerie": (
        "Socket head cap screws (ISO 4762)",
        "ISO4762_M4x16",
        {"part_length": 20.0, "with": True},
    ),
    "granulaire": ("Sand", "beach_sand", {"copies": 2, "moisture": True}),
    "maillage": ("Kitchen", "tea_towel", {"fabric": "linen"}),
}


@pytest.mark.parametrize("group", ASKED)
def test_the_code_shown_gives_what_the_panel_shows(panel, tmp_path, monkeypatch, group):
    mujoco = pytest.importorskip("mujoco")
    family, asset, settings = ASKED[group]
    choose(panel, group, family, asset)
    for name, value in settings.items():
        panel.shown[name].value = value
    panel.count.value = 2
    panel.mjcf.value = True
    panel.generate()
    assert panel.result is not None, panel.says.value
    assert "OpenUSD files" in panel.says.value and not panel.save.disabled
    assert ("scaled units" in panel.says.value) == (group == "granulaire")  # MuJoCo refuses fine sand
    models = list(panel.result.folder.rglob("*.xml"))
    assert models and all(mujoco.MjModel.from_xml_path(str(model)).ngeom for model in models)
    for piece in ("<iframe", "data:image/png;base64", "Drawn", "Measured", "primvaria.generate("):
        assert piece in panel.view.value
    python, command = panel.code()
    monkeypatch.chdir(tmp_path)
    ran = {}
    exec(f"import primvaria\nresult = {python}", ran)
    assert ran["result"].instances == panel.result.instances
    assert main(shlex.split(command)) == 0
    table = Path("output") / panel.result.preset / "instances.csv"
    assert table.read_bytes() == (panel.result.folder / "instances.csv").read_bytes()


def test_another_draw_is_the_next_seed(panel):
    choose(panel, "maillage", "Table", "napkin")
    panel.count.value = 1
    panel.generate()
    first = panel.result.instances
    panel.draw_again()
    assert panel.seed.value == 1 and panel.result.instances != first


def test_the_download_is_the_pack_alone(panel):
    choose(panel, "maillage", "Table", "napkin")
    panel.count.value = 1
    panel.generate()
    panel.download()
    (archive,) = panel.out.glob("*.zip")
    assert archive.name == "maillage_napkin_seed0.zip" and archive.name in panel.says.value
    names = zipfile.ZipFile(archive).namelist()
    assert "instances.csv" in names and not any("preview" in name for name in names)


def test_a_refusal_is_said_in_the_panel(panel, monkeypatch):
    def refuse(*args, **kwargs):
        raise RuntimeError("filaire generate failed: <why>")

    monkeypatch.setattr("primvaria.notebook.generate", refuse)
    panel.generate()
    assert "failed: &lt;why&gt;" in panel.says.value and not panel.run.disabled and panel.save.disabled


def test_what_fits_is_what_the_generator_takes():
    from quincaillerie.catalog import RELATED

    assert set(FITS) == set(RELATED)
    for kind, (asked, _) in FITS.items():
        assert set(asked.split(",")) <= set(RELATED[kind])


def test_each_notebook_opens_the_panel_on_its_group(monkeypatch):
    opened = []
    monkeypatch.setattr("primvaria.notebook.panel", lambda start="filaire": opened.append(start))
    for name, start in {"primvaria": "filaire", **{g: g for g in GROUPS}}.items():
        cells = json.loads((ROOT / "notebooks" / f"try_{name}.ipynb").read_text(encoding="utf-8"))["cells"]
        (code,) = ("".join(c["source"]) for c in cells if c["cell_type"] == "code")
        assert re.search(r'^!pip install -q "?primvaria', code, re.M)
        exec(re.sub(r"(?m)^!.*$", "", code), {})
        assert opened.pop() == start
