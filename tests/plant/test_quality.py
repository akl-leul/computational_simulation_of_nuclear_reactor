"""Render quality presets and the GPU probe (pure rules, no GPU)."""

from __future__ import annotations

import pytest

from radtherm.plant3d.quality import (
    DEFAULT_QUALITY,
    QUALITY_NAMES,
    QUALITY_PRESETS,
    recommend_quality,
    resolve_quality,
)


def test_presets_are_ordered_low_to_high() -> None:
    low, medium, high = (QUALITY_PRESETS[q] for q in QUALITY_NAMES)
    assert [p.name for p in (low, medium, high)] == list(QUALITY_NAMES)
    assert low.msaa < medium.msaa < high.msaa
    assert low.lod_scale < medium.lod_scale < high.lod_scale
    assert not low.shadows and medium.shadows and high.shadows
    assert low.frame_interval_ms > medium.frame_interval_ms == high.frame_interval_ms
    assert 0.0 < low.render_scale < medium.render_scale < high.render_scale == 1.0


@pytest.mark.parametrize(
    ("renderer", "version", "expected"),
    [
        ("llvmpipe (LLVM 15.0.7, 256 bits)", "4.5 (Core Profile) Mesa 23.0", "low"),
        ("GDI Generic", "1.1.0", "low"),
        ("Microsoft Basic Render Driver", "", "low"),
        ("Intel(R) Iris(R) Xe Graphics", "4.6.0 - Build 31.0.101.4502", "medium"),
        ("AMD Radeon(TM) Graphics", "4.6.0 Compatibility Profile", "medium"),
        ("NVIDIA GeForce RTX 3060/PCIe/SSE2", "4.6.0 NVIDIA 546.33", "high"),
        ("AMD Radeon RX 6700 XT", "4.6.0", "high"),
        ("Some Future GPU 9000", "4.6", "medium"),
        ("NVIDIA GeForce 8800 GT", "2.1.2 NVIDIA 340.52", "low"),  # below OpenGL 3.2
        ("", "", DEFAULT_QUALITY),
    ],
)
def test_gpu_probe(renderer: str, version: str, expected: str) -> None:
    assert recommend_quality(renderer, version) == expected


@pytest.mark.parametrize(
    ("choice", "detected", "expected"),
    [
        ("high", "low", "high"),  # an explicit choice wins
        ("auto", "low", "low"),  # auto uses the last probe
        ("auto", None, DEFAULT_QUALITY),  # before the first probe
        (None, None, DEFAULT_QUALITY),
        ("ultra", "nonsense", DEFAULT_QUALITY),  # an edited settings file
    ],
)
def test_resolve_quality(choice: str | None, detected: str | None, expected: str) -> None:
    assert resolve_quality(choice, detected) == expected
