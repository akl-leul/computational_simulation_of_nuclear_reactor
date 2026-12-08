"""Procedural, tileable PBR textures for the plant assets ("assets as code").

Each textured :class:`~radtherm.plant3d.meshgen.Material` names a recipe (``concrete``,
``cladding``, ``brushed`` …). A recipe turns the material's own colour, metallic and roughness
into three maps: base colour (sRGB), ORM (R occlusion, G roughness, B metallic, glTF layout) and
a tangent-space normal map from a height field. Noise is white noise filtered in the frequency
domain, so every map tiles seamlessly. NumPy only; deterministic (seeded by the material name).

The images are illustrative surface detail (formwork joints, corrugations, brushing, grime),
not photographs of any real plant.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import zlib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from radtherm.plant3d.meshgen import TEXTURE_KINDS, Material
from radtherm.utils.exceptions import ExportError

__all__ = ["RECIPES", "TextureSet", "make_texture_set", "write_texture_set"]

FloatImage = NDArray[np.float64]
DEFAULT_SIZE = 512
_SRGB_GAMMA = 2.4
_SRGB_LINEAR_LIMIT = 0.0031308


@dataclass(frozen=True)
class TextureSet:
    """The three maps of one material as uint8 images (H x W x 3)."""

    name: str
    basecolor: NDArray[np.uint8]
    orm: NDArray[np.uint8]
    normal: NDArray[np.uint8]


@dataclass(frozen=True)
class _Maps:
    """Recipe output in floats: colour multiplier (≈1), roughness offset, AO, height."""

    tint: FloatImage  # (n, n, 3) multiplies the material's base colour (linear)
    rough: FloatImage  # (n, n) added to the material's roughness
    metal: FloatImage  # (n, n) multiplies the material's metallic factor
    ao: FloatImage  # (n, n) ambient occlusion 0…1
    height: FloatImage  # (n, n) in metres-ish units for the normal map
    bump: float = 1.0


# --------------------------------------------------------------------------- noise
def _noise(
    rng: np.random.Generator,
    n: int,
    beta: float,
    stretch: tuple[float, float] = (1, 1),
    low_cut: int = 1,
) -> FloatImage:
    """Tileable 1/f^beta noise, normalised to zero mean and unit spread (std).

    ``stretch`` weights the (x, y) frequencies: a large y weight damps variation down the image,
    giving streaks that run along v (columns).
    """
    white = rng.standard_normal((n, n))
    fy = np.fft.fftfreq(n)[:, None] * n * stretch[1]
    fx = np.fft.fftfreq(n)[None, :] * n * stretch[0]
    f = np.hypot(fx, fy)
    f[0, 0] = np.inf
    spec = np.fft.fft2(white) / np.maximum(f, low_cut) ** (beta / 2.0)
    spec[0, 0] = 0.0
    out = np.real(np.fft.ifft2(spec))
    return np.asarray((out - out.mean()) / (out.std() + 1e-12), dtype=np.float64)


def _grid(n: int) -> tuple[FloatImage, FloatImage]:
    """Tile coordinates u (columns) and v (rows), each in [0, 1)."""
    t = np.arange(n) / n
    return np.meshgrid(t, t)


def _lines(t: FloatImage, count: int, width: float) -> FloatImage:
    """1 on ``count`` evenly spaced thin lines across [0, 1) (soft edges), else 0."""
    d = np.abs(((t * count) + 0.5) % 1.0 - 0.5) / count
    return np.clip(1.0 - d / width, 0.0, 1.0)


def _ones(n: int) -> FloatImage:
    return np.ones((n, n))


def _tint(gray: FloatImage, colour: tuple[float, float, float] = (1.0, 1.0, 1.0)) -> FloatImage:
    return np.asarray(gray[:, :, None] * np.asarray(colour)[None, None, :], dtype=np.float64)


# --------------------------------------------------------------------------- recipes
def _concrete(rng: np.random.Generator, n: int) -> _Maps:
    u, v = _grid(n)
    blotch = _noise(rng, n, 3.0)
    grain = _noise(rng, n, 0.6)
    joints = np.maximum(_lines(v, 4, 0.002), _lines(u, 6, 0.0015))  # formwork: 1.33 x 2 m panels
    streak = np.clip(_noise(rng, n, 2.0, stretch=(1.0, 12.0)), 0.0, None)  # rain streaks
    gray = 1.0 + 0.03 * blotch + 0.035 * grain - 0.2 * joints - 0.04 * streak
    ties = (_lines(u, 12, 0.0013) * _lines(v, 8, 0.0013) > 0.2).astype(float)  # tie holes
    gray -= 0.25 * ties
    height = 0.4 * grain - 0.6 * joints - 0.4 * ties
    return _Maps(
        _tint(gray), 0.05 * grain + 0.1 * joints, _ones(n), 1.0 - 0.35 * joints, height, 0.5
    )


def _cladding(rng: np.random.Generator, n: int) -> _Maps:
    u, v = _grid(n)
    ribs = 0.5 + 0.5 * np.cos(2 * np.pi * u * 10.0)  # trapezoid-ish corrugation, 0.2 m pitch
    ribs = np.clip(1.6 * ribs - 0.3, 0.0, 1.0)
    seam = _lines(v, 1, 0.004)
    dirt = _noise(rng, n, 2.5, stretch=(1.0, 3.0))
    gray = 1.0 + 0.06 * ribs + 0.03 * dirt - 0.15 * seam
    return _Maps(_tint(gray), 0.08 * dirt, _ones(n), 0.85 + 0.15 * ribs, 3.0 * ribs - seam, 2.5)


def _roof(rng: np.random.Generator, n: int) -> _Maps:
    u, _ = _grid(n)
    seam = _lines(u, 4, 0.01)
    dirt = _noise(rng, n, 2.5)
    return _Maps(
        _tint(1.0 + 0.05 * dirt - 0.1 * seam),
        0.1 * dirt,
        _ones(n),
        1.0 - 0.2 * seam,
        2.0 * seam,
        2.0,
    )


def _brushed(rng: np.random.Generator, n: int) -> _Maps:
    lines = _noise(rng, n, 1.0, stretch=(1.0, 50.0))  # long streaks along v (pipe / rod axis)
    smudge = _noise(rng, n, 3.0)
    gray = 1.0 + 0.05 * lines + 0.04 * smudge
    return _Maps(_tint(gray), 0.06 * lines + 0.05 * smudge, _ones(n), _ones(n), 0.3 * lines, 0.4)


def _painted(rng: np.random.Generator, n: int) -> _Maps:
    peel = _noise(rng, n, 1.2)  # orange peel
    grime = np.clip(_noise(rng, n, 3.0), 0.0, None)
    chips = (_noise(rng, n, 1.5) > 2.6).astype(float)  # a few chipped spots
    gray = 1.0 + 0.02 * peel - 0.05 * grime - 0.35 * chips
    return _Maps(
        _tint(gray),
        0.02 * peel + 0.05 * grime + 0.3 * chips,
        1.0 + 3.0 * chips,
        _ones(n),  # AO is cavities only: grime here reads as blotches under sky light
        0.15 * peel - 0.5 * chips,
        0.5,
    )


def _mottled(rng: np.random.Generator, n: int) -> _Maps:
    blotch = _noise(rng, n, 2.6)
    grain = _noise(rng, n, 0.8)
    gray = 1.0 + 0.05 * blotch + 0.03 * grain
    return _Maps(_tint(gray), 0.025 * blotch, _ones(n), _ones(n), 0.1 * grain, 0.3)


def _insulation(rng: np.random.Generator, n: int) -> _Maps:
    _, v = _grid(n)
    seam = _lines(v, 1, 0.012)  # jacket overlap every tile (1 m)
    dents = _noise(rng, n, 2.2)
    gray = 1.0 + 0.04 * dents - 0.12 * seam
    return _Maps(
        _tint(gray), 0.025 * dents, _ones(n), 1.0 - 0.25 * seam, 0.15 * dents + 2.0 * seam, 1.0
    )


def _grass(rng: np.random.Generator, n: int) -> _Maps:
    patches = _noise(rng, n, 3.2)
    blades = _noise(rng, n, 0.3)
    dry = np.clip(0.5 + 0.5 * patches, 0.0, 1.0)
    col = (1.0 - dry)[:, :, None] * np.array([0.85, 1.05, 0.75]) + dry[:, :, None] * np.array(
        [1.35, 1.15, 0.85]
    )
    col *= (1.0 + 0.12 * blades)[:, :, None]
    return _Maps(col, 0.05 * blades, _ones(n), 0.9 + 0.1 * blades, blades, 0.6)


def _asphalt(rng: np.random.Generator, n: int) -> _Maps:
    grain = _noise(rng, n, 0.2)
    wear = _noise(rng, n, 3.0)
    stones = (grain > 1.8).astype(float)
    gray = 1.0 + 0.08 * grain + 0.04 * wear + 0.5 * stones
    return _Maps(_tint(gray), -0.1 * stones + 0.05 * wear, _ones(n), _ones(n), grain, 0.5)


def _grating(rng: np.random.Generator, n: int) -> _Maps:
    u, v = _grid(n)
    bars = np.maximum(_lines(u, 8, 0.012), _lines(v, 3, 0.01))
    holes = 1.0 - bars
    dirt = _noise(rng, n, 2.0)
    gray = 0.25 + 0.75 * bars + 0.04 * dirt
    return _Maps(_tint(gray), 0.2 * holes, bars, 0.4 + 0.6 * bars, 3.0 * bars, 2.0)


RECIPES: dict[str, Callable[[np.random.Generator, int], _Maps]] = {
    "concrete": _concrete,
    "cladding": _cladding,
    "roof": _roof,
    "brushed": _brushed,
    "painted": _painted,
    "mottled": _mottled,
    "insulation": _insulation,
    "grass": _grass,
    "asphalt": _asphalt,
    "grating": _grating,
}
"""Texture recipe name → generator."""


# --------------------------------------------------------------------------- assembly
def _to_srgb(linear: FloatImage) -> FloatImage:
    x = np.clip(linear, 0.0, 1.0)
    return np.where(
        x <= _SRGB_LINEAR_LIMIT, 12.92 * x, 1.055 * np.power(x, 1.0 / _SRGB_GAMMA) - 0.055
    )


def _u8(x: FloatImage) -> NDArray[np.uint8]:
    return np.asarray(np.clip(np.rint(x * 255.0), 0, 255), dtype=np.uint8)


def _normal_map(height: FloatImage, strength: float) -> FloatImage:
    """Tangent-space normals (OpenGL convention, +Y up the image) from a tileable height field."""
    n = height.shape[0]
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5
    k = strength * n / 256.0 * 0.15
    nrm = np.stack([-dx * k, dy * k, np.ones_like(height)], axis=-1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    return np.asarray(nrm * 0.5 + 0.5, dtype=np.float64)


def make_texture_set(material: Material, size: int = DEFAULT_SIZE) -> TextureSet:
    """The three maps of a textured material.

    Raises:
        KeyError: If the material names no texture or an unknown recipe.
    """
    if material.texture is None:
        raise KeyError(f"material {material.name!r} has no texture")
    recipe = RECIPES[material.texture]
    seed = zlib.crc32(material.name.encode("utf-8"))
    m = recipe(np.random.default_rng(seed), size)
    base_lin = np.asarray(material.base_color[:3])[None, None, :] * m.tint
    rough = np.clip(material.roughness + m.rough, 0.04, 1.0)
    metal = np.clip(material.metallic * m.metal, 0.0, 1.0)
    orm = np.stack([np.clip(m.ao, 0.0, 1.0), rough, metal], axis=-1)
    return TextureSet(
        name=material.name,
        basecolor=_u8(_to_srgb(base_lin)),
        orm=_u8(orm),
        normal=_u8(_normal_map(m.height, m.bump)),
    )


def write_texture_set(material: Material, folder: Path, size: int = DEFAULT_SIZE) -> list[Path]:
    """Write ``<name>_basecolor.png``, ``_orm.png`` and ``_normal.png`` into ``folder``.

    Raises:
        ExportError: If a file cannot be written.
    """
    import imageio.v3 as iio

    ts = make_texture_set(material, size)
    out = []
    try:
        folder.mkdir(parents=True, exist_ok=True)
        for kind in TEXTURE_KINDS:
            path = folder / f"{material.name}_{kind}.png"
            iio.imwrite(path, getattr(ts, kind))
            out.append(path)
    except (OSError, ValueError) as exc:
        raise ExportError(f"could not write the textures of {material.name}: {exc}") from exc
    return out
