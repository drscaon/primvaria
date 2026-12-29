"""The shared ground: a box thick enough that nothing falls through it between two steps."""

import pytest
from pxr import Usd, UsdGeom, UsdPhysics

from primvaria_contract import ground


def _stage():
    stage = Usd.Stage.CreateInMemory()
    UsdGeom.SetStageMetersPerUnit(stage, 1.0)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.z)
    UsdPhysics.SetStageKilogramsPerUnit(stage, 1.0)
    ground.physics_scene(stage)
    return stage, ground.ground(stage, (-0.1, -0.1), (0.1, 0.1))


def test_the_ground_conforms_and_a_falling_body_does_not_jump_over_half_of_it():
    stage, _ = _stage()
    assert ground.conformance(stage) == [] and ground.read_ground(stage)["top"] == 0.0
    fall = (2 * ground.GRAVITY * 1.0) ** 0.5 / 60  # from 1 m, in one step of 1/60 s
    assert fall < ground.GROUND_THICKNESS / 2


@pytest.mark.parametrize(("thickness", "conforms"), [(0.02, True), (0.01, False)])
def test_the_thinner_ground_of_earlier_files_still_conforms(thickness, conforms):
    stage, box = _stage()
    translate, scale = box.GetOrderedXformOps()
    x, y, _ = scale.Get()
    scale.Set((x, y, thickness))
    translate.Set((0, 0, -thickness / 2))
    assert (ground.conformance(stage) == []) is conforms
