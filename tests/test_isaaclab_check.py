"""The Isaac Lab check runs whole before a major version only: its batches and its verdicts, on every commit.
The simulations themselves run in CI."""

import importlib.util
from pathlib import Path

import pytest

for name in ("granulaire", "filaire", "quincaillerie"):
    pytest.importorskip(name)

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("isaaclab_check", ROOT / "scripts" / "isaaclab_check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def test_every_cable_and_every_grain_has_its_batch():
    import filaire
    import granulaire.presets

    batches = check.batches()
    names = {g: [b["preset"] for b in batches if b["generator"] == g] for g in ("filaire", "granulaire")}
    assert names["granulaire"] == sorted(granulaire.presets.PRESETS)
    assert [n for n in names["filaire"] if n.endswith("straight")] == [
        f"{preset} straight" for preset in sorted(filaire.PRESETS)
    ]
    coiled = {n.removesuffix(" coil") for n in names["filaire"] if n.endswith("coil")}
    assert set(filaire.PRESETS) - coiled == {"ribbon_idc", "sata_data", "balance_lead"}  # too flat


@pytest.mark.parametrize("preset, count", [("usb_c straight", 2), ("crushed_gravel", 8), ("nut M4", 8)])
def test_a_batch_has_one_file_per_asset_all_alike(preset, count, tmp_path):
    """Isaac Lab takes different assets in one batch only if they have as many bodies and colliders."""
    from pxr import Usd, UsdPhysics

    batch = next(b for b in check.batches() if b["preset"] == preset)
    files = check.write(batch, tmp_path)["files"]
    assert len(files) == count
    stages = [Usd.Stage.Open(str(tmp_path / f)) for f in files]
    bodies, colliders = (
        {sum(p.HasAPI(api) for p in stage.Traverse()) for stage in stages}
        for api in (UsdPhysics.RigidBodyAPI, UsdPhysics.CollisionAPI)
    )
    assert len(bodies) == len(colliders) == 1 and min(bodies | colliders) > 0


def printed(*rows):
    return "\n".join(
        f"{i:>3}  {m:>9.3f}  {z:>16.2f}  {v:>11.4f}  a_{i:03d}_newton" for i, (m, z, v) in enumerate(rows)
    )


def verdict(text, count, preset="nut M8"):
    return check.verdict({"preset": preset, "files": ["a"] * count}, text)


def test_the_table_of_the_page_is_read():
    page = (ROOT / "docs" / "isaaclab.md").read_text(encoding="utf-8")
    r = verdict(page, 3)
    assert r["failed"] == [] and r["environments"] == 3
    assert r["mass_g"] == [5.113, 5.219] and r["lowest_mm"] == 3.24


def test_what_moves_sinks_or_is_missing_fails():
    rest = (5.2, 3.3, 0.0)
    assert verdict(printed(rest, rest), 2)["failed"] == []
    assert "not at rest" in verdict(printed(rest, (5.2, 3.3, 0.2)), 2)["failed"][0]
    assert len(verdict(printed(rest, (5.2, float("nan"), float("nan"))), 2)["failed"]) == 2
    assert "centre of mass" in verdict(printed(rest, (5.2, -0.05, 0.0)), 2)["failed"][0]
    assert "1 of 2 assets" in verdict(printed(rest), 2)["failed"][0]
    assert "RuntimeError" in verdict("Traceback\nRuntimeError: no contacts left", 2)["failed"][0]


def test_only_the_finest_grains_may_lie_under_the_surface():
    sunk = printed((0.001, -0.05, 0.0))
    assert verdict(sunk, 1, "martian_regolith")["failed"] == []
    assert verdict(sunk, 1, "beach_sand")["failed"] != []
    assert verdict(printed((0.001, -0.2, 0.0)), 1, "martian_regolith")["failed"] != []
