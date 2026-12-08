"""A generated daytime sky: the visible background and the image-based lighting (IBL) of the plant.

The sky is an analytic radiance function of the view direction (a zenith-to-horizon gradient, a
soft glow around the sun and a dim ground below the horizon). From it this module builds, with
numpy only:

* the six faces of a cube map (OpenGL face order and orientation, which Panda3D passes through),
* the nine spherical-harmonics coefficients of its irradiance (diffuse IBL),
* a short chain of pre-filtered cube maps, blurrier with roughness (specular IBL).

:func:`make_environment` turns these into Panda3D textures and a simplepbr ``EnvMap``. simplepbr
can compute the last two itself, but in pure Python that takes seconds; here it takes
milliseconds. Values are linear radiance in the same arbitrary units as the scene lights; the
tone mapper's exposure maps them to the screen. Visual only: this is lighting, not physics.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from numpy.typing import NDArray

__all__ = [
    "CUBE_SIZE",
    "Environment",
    "SkyStyle",
    "cube_directions",
    "cube_solid_angles",
    "make_environment",
    "prefiltered_faces",
    "sh_irradiance",
    "sky_faces",
    "sky_radiance",
    "sun_direction",
]

FloatArray = NDArray[np.float64]

CUBE_SIZE = 32
"""Texels per cube-face edge of the sky (it is smooth; the sun itself is a direct light)."""
FILTER_SOURCE_SIZE = 16
"""Face size the rough mip levels are filtered from (enough for wide lobes)."""
FILTER_LEVELS = 4
"""Mip levels of the pre-filtered map: roughness 0, 1/3, 2/3, 1."""
PHONG_MAX_EXPONENT = 512.0
"""Lobe exponent of the sharpest filtered level; it falls as roughness grows (``_lobe``)."""
SH_BANDS = 9
_FACES = 6
_COSINE_LOBE = (np.pi, 2.0 * np.pi / 3.0, np.pi / 4.0)
"""Irradiance convolution factors per SH band (Ramamoorthi & Hanrahan, 2001)."""
_SH_NORM = (0.282095, 0.488603, 1.092548, 0.315392, 0.546274)


@dataclass(frozen=True)
class SkyStyle:
    """Colours of the sky model (linear RGB radiance)."""

    zenith: tuple[float, float, float] = (0.30, 0.52, 1.10)
    horizon: tuple[float, float, float] = (1.05, 1.15, 1.30)
    ground: tuple[float, float, float] = (0.34, 0.32, 0.28)
    sun_glow: tuple[float, float, float] = (2.6, 2.3, 1.8)
    sun_glow_width: float = 0.12
    """Angular width of the glow (rad, Gaussian sigma)."""
    halo: tuple[float, float, float] = (0.45, 0.40, 0.32)
    halo_width: float = 0.6
    horizon_sharpness: float = 6.0
    """How fast the horizon colour gives way to the zenith colour with elevation."""


def sun_direction(hpr_deg: tuple[float, float, float]) -> FloatArray:
    """Unit vector *towards* the sun for a directional light with Panda3D heading/pitch.

    A Panda3D directional light shines along its node's forward (+Y) axis; the sun is opposite.
    """
    h, p = np.radians(hpr_deg[0]), np.radians(hpr_deg[1])
    forward = np.array([-np.sin(h) * np.cos(p), np.cos(h) * np.cos(p), np.sin(p)])
    return np.asarray(-forward / np.linalg.norm(forward), dtype=np.float64)


def sky_radiance(
    dirs: FloatArray, sun_dir: FloatArray, style: SkyStyle | None = None
) -> FloatArray:
    """Linear RGB radiance of the sky for unit view directions ``(..., 3)`` (z up)."""
    s = style or SkyStyle()
    d = dirs / np.linalg.norm(dirs, axis=-1, keepdims=True)
    z = d[..., 2:3]
    up = np.clip(z, 0.0, 1.0)
    t = 1.0 - np.exp(-s.horizon_sharpness * up)
    sky = (1.0 - t) * np.asarray(s.horizon) + t * np.asarray(s.zenith)
    below = np.clip(-z, 0.0, 1.0)
    fade = np.exp(-s.horizon_sharpness * below)
    ground = fade * np.asarray(s.horizon) + (1.0 - fade) * np.asarray(s.ground)
    base = np.where(z >= 0.0, sky, ground)
    cos_a = np.clip(d @ np.asarray(sun_dir, dtype=np.float64), -1.0, 1.0)[..., None]
    angle = np.arccos(cos_a)
    glow = np.exp(-0.5 * (angle / s.sun_glow_width) ** 2) * np.asarray(s.sun_glow)
    halo = np.exp(-0.5 * (angle / s.halo_width) ** 2) * np.asarray(s.halo)
    above = (z > -0.02).astype(np.float64)
    return np.asarray(base + above * (glow + halo), dtype=np.float64)


def cube_directions(n: int) -> FloatArray:
    """Unit directions of the texel centres of a cube map, ``(6, n, n, 3)``.

    Faces in OpenGL order (+X, -X, +Y, -Y, +Z, -Z); axis 1 is the row in memory, axis 2 the
    column, as Panda3D uploads a RAM image (the same convention simplepbr samples with).
    """
    c = (np.arange(n) + 0.5) / n * 2.0 - 1.0
    tc, sc = np.meshgrid(c, c, indexing="ij")
    one = np.ones_like(sc)
    faces = [
        (one, -tc, -sc),
        (-one, -tc, sc),
        (sc, one, tc),
        (sc, -one, -tc),
        (sc, -tc, one),
        (-sc, -tc, -one),
    ]
    v = np.stack([np.stack(f, axis=-1) for f in faces])
    return np.asarray(v / np.linalg.norm(v, axis=-1, keepdims=True), dtype=np.float64)


def cube_solid_angles(n: int) -> FloatArray:
    """Solid angle of each texel of an ``n``-texel cube face, ``(n, n)``; all six sum to 4π."""
    edges = np.linspace(-1.0, 1.0, n + 1)

    def area(x: FloatArray, y: FloatArray) -> FloatArray:
        return np.asarray(np.arctan2(x * y, np.sqrt(x * x + y * y + 1.0)), dtype=np.float64)

    x0, y0 = np.meshgrid(edges[:-1], edges[:-1], indexing="ij")
    x1, y1 = np.meshgrid(edges[1:], edges[1:], indexing="ij")
    return area(x0, y0) - area(x0, y1) - area(x1, y0) + area(x1, y1)


def sky_faces(n: int, sun_dir: FloatArray, style: SkyStyle | None = None) -> FloatArray:
    """The sky as cube-map faces, ``(6, n, n, 3)`` linear RGB."""
    return sky_radiance(cube_directions(n), sun_dir, style)


def _sh_basis(d: FloatArray) -> FloatArray:
    """The 9 real SH basis functions in simplepbr's order, ``(..., 9)``."""
    x, y, z = d[..., 0], d[..., 1], d[..., 2]
    a, b, c, e, f = _SH_NORM
    return np.stack(
        [
            np.full_like(x, a),
            b * x,
            b * z,
            b * y,
            c * x * z,
            c * y * z,
            c * y * x,
            3.0 * e * z * z - e,
            f * (x * x - y * y),
        ],
        axis=-1,
    )


def sh_irradiance(faces: FloatArray) -> FloatArray:
    """Irradiance SH coefficients ``(9, 3)`` of a cube map (cosine lobe already applied)."""
    n = faces.shape[1]
    basis = _sh_basis(cube_directions(n))  # (6, n, n, 9)
    weight = cube_solid_angles(n)[None, :, :, None]
    coeffs = np.einsum("fijk,fijc->kc", basis * weight, faces)
    band = np.array([0, 1, 1, 1, 2, 2, 2, 2, 2])
    return np.asarray(coeffs * np.asarray(_COSINE_LOBE)[band][:, None], dtype=np.float64)


def _lobe(roughness: float) -> float:
    """Phong exponent standing in for a GGX lobe of this perceptual roughness."""
    alpha = max(roughness * roughness, 1e-3)
    return float(min(PHONG_MAX_EXPONENT, 2.0 / (alpha * alpha) - 2.0))


def prefiltered_faces(
    sun_dir: FloatArray,
    size: int = CUBE_SIZE,
    levels: int = FILTER_LEVELS,
    style: SkyStyle | None = None,
) -> list[FloatArray]:
    """Mip chain of the specular IBL map: level ``i`` is ``(6, size/2**i, size/2**i, 3)``.

    Level 0 is the sky itself (a mirror); level ``i`` is the sky convolved with a cosine-power
    lobe for roughness ``i / (levels - 1)``.
    """
    src_n = min(FILTER_SOURCE_SIZE, size)
    src_dirs = cube_directions(src_n).reshape(-1, 3)
    src_rad = sky_faces(src_n, sun_dir, style).reshape(-1, 3)
    src_w = np.tile(cube_solid_angles(src_n).reshape(-1), _FACES)
    out = [sky_faces(size, sun_dir, style)]
    for i in range(1, levels):
        m = max(1, size >> i)
        dirs = cube_directions(m).reshape(-1, 3)
        cos = np.clip(dirs @ src_dirs.T, 0.0, 1.0)
        w = cos ** _lobe(i / (levels - 1)) * src_w
        rad = (w @ src_rad) / np.maximum(w.sum(axis=1, keepdims=True), 1e-12)
        out.append(rad.reshape(_FACES, m, m, 3))
    return out


def _cube_texture(name: str, levels: list[FloatArray]) -> Any:
    """A float RGB Panda3D cube map with these mip levels (level 0 first)."""
    from panda3d.core import PTA_uchar, SamplerState, Texture

    n = levels[0].shape[1]
    tex = Texture(name)
    tex.setupCubeMap(n, Texture.T_float, Texture.F_rgb32)
    for i, faces in enumerate(levels):
        raw = np.ascontiguousarray(faces[..., ::-1], dtype=np.float32).tobytes()
        data = PTA_uchar.emptyArray(len(raw))
        memoryview(data)[:] = raw
        tex.setRamMipmapImage(i, data)
    tex.setWrapU(SamplerState.WM_clamp)
    tex.setWrapV(SamplerState.WM_clamp)
    tex.setWrapW(SamplerState.WM_clamp)
    tex.setMagfilter(SamplerState.FT_linear)
    tex.setMinfilter(
        SamplerState.FT_linear_mipmap_linear if len(levels) > 1 else SamplerState.FT_linear
    )
    return tex


@dataclass(frozen=True)
class Environment:
    """The Panda3D side of the sky: the simplepbr env map, the skybox node and the haze colour."""

    env_map: Any
    skybox: Any
    haze_rgb: tuple[float, float, float]


def make_environment(
    sun_hpr: tuple[float, float, float], style: SkyStyle | None = None
) -> Environment:
    """Build the env map (for ``Pipeline.env_map``) and an unattached skybox node."""
    from panda3d.core import LVector3, PTA_LVecBase3f
    from simplepbr import EnvMap
    from simplepbr.utils import make_skybox

    sun = sun_direction(sun_hpr)
    levels = prefiltered_faces(sun, style=style)
    cubemap = _cube_texture("radtherm_sky", levels[:1])
    env = EnvMap(cubemap, skip_prepare=True)
    env.filtered_env_map = _cube_texture("radtherm_sky_filtered", levels)
    coeffs = sh_irradiance(levels[0])
    pta = PTA_LVecBase3f.emptyArray(SH_BANDS)
    for i in range(SH_BANDS):
        pta[i] = LVector3(*(float(c) for c in coeffs[i]))
    env.sh_coefficients = pta
    env.is_prepared.setResult(env)
    horizon = sky_radiance(np.array([[1.0, 0.0, 0.0]]), sun, style)[0]
    haze = (float(horizon[0]), float(horizon[1]), float(horizon[2]))
    return Environment(env_map=env, skybox=make_skybox(cubemap), haze_rgb=haze)
