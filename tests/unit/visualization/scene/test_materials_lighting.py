"""Material looks, the light rig and the procedural environment map."""

import numpy as np
import pytest

from radtherm.visualization.scene.lighting import (
    LIGHT_DISTANCE_DIAGONALS,
    LIGHT_RIG,
    environment_cubemap,
    three_point_lights,
)
from radtherm.visualization.scene.materials import LOOKS, UO2, WATER, MaterialLook, mesh_kwargs


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"metallic": 1.5}, "metallic"),
        ({"roughness": -0.1}, "roughness"),
        ({"specular": 2.0}, "specular"),
        ({"opacity": 0.0}, "opacity"),
    ],
)
def test_material_validation(kwargs: dict[str, float], message: str) -> None:
    base = {"metallic": 0.5, "roughness": 0.5}
    with pytest.raises(ValueError, match=message):
        MaterialLook("x", "#FFFFFF", **(base | kwargs))


def test_mesh_kwargs_pbr_and_phong() -> None:
    pbr = mesh_kwargs(UO2, pbr=True)
    assert pbr["pbr"] is True and pbr["metallic"] == UO2.metallic
    assert pbr["roughness"] == UO2.roughness and "specular" not in pbr
    phong = mesh_kwargs(WATER, pbr=False)
    assert "pbr" not in phong and phong["specular"] == WATER.specular
    assert phong["opacity"] == WATER.opacity and phong["smooth_shading"] is True
    assert set(LOOKS) == {"zircaloy", "uo2", "water", "helium_gap", "steel"}


def test_environment_cubemap() -> None:
    texture = environment_cubemap(size_px=8)
    assert texture.cube_map
    images = [texture.GetInputDataObject(face, 0) for face in range(6)]
    assert all(img.GetDimensions() == (8, 8, 1) for img in images)

    def mean_rgb(face: int) -> float:
        rgb = np.asarray(images[face].GetPointData().GetArray("rgb"))
        return float(rgb.mean())

    sky, ground = mean_rgb(4), mean_rgb(5)  # +z and −z faces
    assert sky > ground  # +z is up: bright sky above a dark ground


def test_three_point_lights() -> None:
    bounds = (-1.0, 1.0, -1.0, 1.0, 0.0, 2.0)
    lights = three_point_lights(bounds)
    assert len(lights) == len(LIGHT_RIG) == 3
    diagonal = float(np.linalg.norm([2.0, 2.0, 2.0]))
    for light, (_, intensity) in zip(lights, LIGHT_RIG.values(), strict=True):
        distance = np.linalg.norm(np.subtract(light.position, (0.0, 0.0, 1.0)))
        assert distance == pytest.approx(LIGHT_DISTANCE_DIAGONALS * diagonal)
        assert light.intensity == pytest.approx(intensity)
        assert not light.positional
