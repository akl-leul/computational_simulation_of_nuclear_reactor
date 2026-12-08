"""The generated sky (image-based lighting) and the procedural material textures."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from radtherm.plant3d import sky, textures
from radtherm.plant3d.assetlib import MATERIALS
from radtherm.plant3d.meshgen import Material

SUN_HPR = (35.0, -55.0, 0.0)
SMALL = 32


# --------------------------------------------------------------------------- sky
def test_sun_direction_is_a_unit_vector_above_the_horizon() -> None:
    d = sky.sun_direction(SUN_HPR)
    assert np.linalg.norm(d) == pytest.approx(1.0)
    assert d[2] > 0.5
    straight_down = sky.sun_direction((0.0, -90.0, 0.0))
    assert straight_down == pytest.approx([0.0, 0.0, 1.0], abs=1e-12)


def test_cube_directions_cover_the_sphere() -> None:
    dirs = sky.cube_directions(8)
    assert dirs.shape == (6, 8, 8, 3)
    assert np.linalg.norm(dirs, axis=-1) == pytest.approx(1.0)
    # face k is centred on its axis: +X, -X, +Y, -Y, +Z, -Z
    axes = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]])
    for k in range(6):
        assert dirs[k].reshape(-1, 3).mean(axis=0) @ axes[k] > 0.75  # 0.79 for a full face
    total = 6.0 * sky.cube_solid_angles(SMALL).sum()
    assert total == pytest.approx(4.0 * np.pi, rel=1e-9)


def test_sky_is_brighter_and_bluer_above() -> None:
    sun = sky.sun_direction(SUN_HPR)
    zenith = sky.sky_radiance(np.array([[0.0, 0.0, 1.0]]), sun)[0]
    nadir = sky.sky_radiance(np.array([[0.0, 0.0, -1.0]]), sun)[0]
    towards_sun = sky.sky_radiance(sun[None, :], sun)[0]
    assert zenith.sum() > nadir.sum()
    assert zenith[2] > zenith[0], "blue sky"
    assert towards_sun.sum() > zenith.sum(), "glow around the sun"


def test_sh_irradiance_of_a_constant_sky_is_exact() -> None:
    faces = np.ones((6, SMALL, SMALL, 3))
    coeffs = sky.sh_irradiance(faces)
    # E = π L for a uniform sky of radiance L; simplepbr evaluates c0 · 0.282095
    assert coeffs[0] * 0.282095 == pytest.approx(np.pi * np.ones(3), rel=1e-4)
    assert np.abs(coeffs[1:]).max() < 1e-3


def test_sh_irradiance_is_larger_upwards() -> None:
    sun = sky.sun_direction(SUN_HPR)
    coeffs = sky.sh_irradiance(sky.sky_faces(SMALL, sun))
    assert coeffs.shape == (sky.SH_BANDS, 3)
    assert (coeffs[2] > 0.0).all(), "the z band: more light from above"


def test_prefiltered_levels_halve_and_blur() -> None:
    sun = sky.sun_direction(SUN_HPR)
    levels = sky.prefiltered_faces(sun, size=SMALL)
    assert [lv.shape[1] for lv in levels] == [SMALL >> i for i in range(sky.FILTER_LEVELS)]
    spread = [float(lv.std()) for lv in levels]
    assert spread[-1] < spread[0], "rougher levels are smoother"
    mean0 = float(levels[0].mean())
    for lv in levels[1:]:
        assert float(lv.mean()) == pytest.approx(mean0, rel=0.25), "filtering keeps the energy"


def test_make_environment_builds_textures() -> None:
    pytest.importorskip("panda3d")
    pytest.importorskip("simplepbr")
    env = sky.make_environment(SUN_HPR)
    assert bool(env.env_map)
    assert env.env_map.cubemap.getXSize() == sky.CUBE_SIZE
    assert env.env_map.filtered_env_map.getNumRamMipmapImages() == sky.FILTER_LEVELS
    assert env.skybox.getName() == "skybox"
    assert all(c > 0.0 for c in env.haze_rgb)


# --------------------------------------------------------------------------- textures
TEXTURED = [m for m in MATERIALS.values() if m.texture is not None]


@pytest.mark.parametrize("recipe", sorted(textures.RECIPES))
def test_every_recipe_makes_valid_maps(recipe: str) -> None:
    material = Material(f"test_{recipe}", (0.5, 0.5, 0.5, 1.0), 0.5, 0.5, texture=recipe)
    ts = textures.make_texture_set(material, size=64)
    for img in (ts.basecolor, ts.orm, ts.normal):
        assert img.shape == (64, 64, 3) and img.dtype == np.uint8
    normal = ts.normal.astype(np.float64) / 255.0 * 2.0 - 1.0
    assert (normal[..., 2] > 0.0).all(), "tangent-space normals point out of the surface"
    assert np.linalg.norm(normal, axis=-1) == pytest.approx(1.0, abs=0.02)


def test_textures_are_deterministic_and_differ_by_material() -> None:
    a = textures.make_texture_set(MATERIALS["concrete"], size=64)
    b = textures.make_texture_set(MATERIALS["concrete"], size=64)
    c = textures.make_texture_set(MATERIALS["concrete_dark"], size=64)
    assert np.array_equal(a.basecolor, b.basecolor) and np.array_equal(a.orm, b.orm)
    assert not np.array_equal(a.basecolor, c.basecolor)


def test_textures_tile_without_a_seam() -> None:
    ts = textures.make_texture_set(MATERIALS["steel"], size=128)
    img = ts.basecolor.astype(np.float64)
    inner = np.abs(np.diff(img, axis=0)).mean()
    wrap = np.abs(img[0] - img[-1]).mean()
    assert wrap < 3.0 * inner + 1.0


def test_orm_channels_follow_the_material_factors() -> None:
    for m in TEXTURED:
        ts = textures.make_texture_set(m, size=32)
        rough = ts.orm[..., 1].astype(np.float64) / 255.0
        metal = ts.orm[..., 2].astype(np.float64) / 255.0
        assert rough.min() - 0.01 <= m.roughness <= rough.max() + 0.01, m.name
        assert abs(float(np.median(rough)) - m.roughness) < 0.25, m.name
        assert metal.min() - 0.01 <= m.metallic <= metal.max() + 0.01, m.name


def test_write_texture_set(tmp_path: Path) -> None:
    paths = textures.write_texture_set(MATERIALS["ground"], tmp_path, size=32)
    assert [p.name for p in paths] == [
        f"ground_{kind}.png" for kind in ("basecolor", "orm", "normal")
    ]
    assert all(p.stat().st_size > 0 for p in paths)


def test_untextured_material_is_refused() -> None:
    with pytest.raises(KeyError, match="no texture"):
        textures.make_texture_set(MATERIALS["glass"], size=16)
