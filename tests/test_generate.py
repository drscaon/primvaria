"""primvaria.generate: one signature for the four generators, their files and values read back."""

import pytest

import primvaria
from primvaria.generate import quincaillerie_preset

CASES = [
    ("granulaire", "rice", {"count": 2, "copies": 1}),
    ("maillage", "napkin", {"count": 1}),
    ("filaire", "usb_c", {"count": 1, "engines": "newton"}),
    ("quincaillerie", "ISO4762_M8x30", {"count": 2}),
]


def _installed(name):
    return primvaria.get_member(name).installed_version is not None


@pytest.mark.parametrize(("generator", "preset", "opts"), CASES, ids=[c[0] for c in CASES])
def test_one_preset_per_generator(generator, preset, opts, tmp_path):
    if not _installed(generator):
        pytest.skip(f"{generator} not installed")
    result = primvaria.generate(generator, preset, seed=3, out=tmp_path, **opts)
    assert result.folder == tmp_path / preset
    assert result.files and all(f.exists() for f in result.files)
    assert len(result.instances) >= opts["count"]  # Filaire adds its sockets
    assert {row["generator"] for row in result.instances} == {generator}
    assert result.manifest["seed"] == 3
    again = primvaria.generate(generator, preset, seed=3, out=tmp_path / "again", **opts)
    assert again.instances == result.instances  # the same seed, the same values


def test_an_unknown_option_is_refused_with_the_known_ones(tmp_path):
    if not _installed("filaire"):
        pytest.skip("filaire not installed")
    with pytest.raises(TypeError, match="unknown option 'moisture'; known: .*engines"):
        primvaria.generate("filaire", "usb_c", out=tmp_path, moisture="wet")
    assert "usdz" in primvaria.options("filaire")


def test_every_option_of_the_commands_is_taken(tmp_path):
    """Those whose flag starts with --no- too, a cable's length, and --with, a word of Python."""
    if not all(map(_installed, ("filaire", "quincaillerie"))):
        pytest.skip("filaire or quincaillerie not installed")
    cable = {"count": 2, "length": 0.4, "no_vary": ["color", "ends"], "no_physics": True}
    result = primvaria.generate("filaire", "usb_c", out=tmp_path, **cable)
    cables = [row for row in result.instances if row["classes"].startswith("cable")]
    assert {float(row["variation:length_m"]) for row in cables} == {0.4}
    assert "color" not in cables[0]["aspects"].split() and "density" in cables[0]["aspects"].split()
    screw = primvaria.generate("quincaillerie", "ISO4017_M3x12", out=tmp_path, with_="nut", no_scene=True)
    assert {row["kind"] for row in screw.instances} == {"screw", "nut"}
    assert not list(screw.folder.glob("scene*"))
    with pytest.raises(TypeError, match="unknown option 'length'"):  # it is in the asset's name
        primvaria.generate("quincaillerie", "ISO4017_M3x12", out=tmp_path, length=20)


def test_a_refused_preset_says_why(tmp_path):
    if not _installed("granulaire"):
        pytest.skip("granulaire not installed")
    with pytest.raises(RuntimeError, match="invalid choice"):
        primvaria.generate("granulaire", "nope", out=tmp_path)


def test_quincaillerie_names():
    assert quincaillerie_preset("ISO4762_M8x30") == ("cap_screw", "M8", 30.0)
    assert quincaillerie_preset("ISO4014_M10x60") == ("bolt", "M10", 60.0)
    assert quincaillerie_preset("ISO4032_M8") == ("nut", "M8", None)
    assert quincaillerie_preset("Cell_AA") == ("cell", "AA", None)
    assert quincaillerie_preset("Holder_CR2032") == ("holder", "CR2032", None)
    assert quincaillerie_preset("ISO8734_6x18") == ("pin", "6", 18.0)
    assert quincaillerie_preset("PinBlock_6H7") == ("pin_block", "6H7", None)
    assert quincaillerie_preset("NIST_round_peg_8") == ("peg", "round_8", None)
    assert quincaillerie_preset("NIST_rect_hole_12") == ("peg_hole", "rect_12", None)
    with pytest.raises(ValueError, match="not a Quincaillerie asset name"):
        quincaillerie_preset("M8 screw")


@pytest.mark.parametrize("generator", ["granulaire", "maillage", "filaire", "quincaillerie"])
def test_describe_says_what_generate_takes(generator):
    if not _installed(generator):
        pytest.skip(f"{generator} not installed")
    d = primvaria.describe(generator)
    assert d["presets"] and d["version"]
    assert 1 <= d["count"]["max"] and d["count"]["option"] in ("count", "shapes")
    assert set(d["options"]) == set(primvaria.options(generator)) and "no_vary" in d["options"]
    by_family = [name for assets in d["families"].values() for name in assets]
    assert sorted(by_family) == sorted(d["presets"]) and all(d["families"].values())
    assert d["aspects"] and all(d["aspects"].values())
    for name, option in d["options"].items():
        assert option["type"] in {"bool", "int", "float", "str", "choice"}, name
        if option["type"] == "choice":
            assert option["choices"], name
    if generator == "quincaillerie":
        # every catalogue name is one generate() reads, and threaded parts list their lengths
        for name in d["presets"]:
            quincaillerie_preset(name)
        assert 30.0 in d["lengths"]["ISO4762_M8"]
        assert "ISO8734_6x18" in d["presets"] and "PinBlock_6F8" in d["presets"]
        assert d["lengths"]["ISO8734_6"][0] == 14.0


def test_a_pin_block_takes_its_hole_class(tmp_path):
    if not _installed("quincaillerie"):
        pytest.skip("quincaillerie not installed")
    result = primvaria.generate("quincaillerie", "PinBlock_6H7", out=tmp_path, count=1)
    assert result.folder.name == "PinBlock_6H7"
    assert result.instances[0]["variation:hole_class"] == "H7"


def test_a_nist_peg_is_generated_by_its_name(tmp_path):
    if not _installed("quincaillerie"):
        pytest.skip("quincaillerie not installed")
    from quincaillerie import catalog

    if not hasattr(catalog, "PEG_SIZES"):
        pytest.skip("this quincaillerie has no NIST pegs")
    result = primvaria.generate("quincaillerie", "NIST_rect_peg_8", out=tmp_path, count=1)
    assert result.folder.name == "NIST_rect_peg_8"
    assert result.instances[0]["variation:shape"] == "rect"


def test_previews(tmp_path):
    if not _installed("quincaillerie"):
        pytest.skip("quincaillerie not installed")
    from primvaria.preview import to_glb, to_png

    result = primvaria.generate("quincaillerie", "ISO4032_M6", out=tmp_path, count=1)
    row = result.instances[0]
    png = to_png(result.folder / row["file"], row["prim"], tmp_path / "a.png")
    assert png.read_bytes()[:4] == b"\x89PNG"
    glb = to_glb(result.files, tmp_path / "pack.glb")
    assert glb.read_bytes()[:4] == b"glTF"
