"""Quality levels: detection, the choice rule and the fallback."""

import logging
from typing import Any

import pytest

from radtherm.visualization.scene.quality import (
    DEFAULT_QUALITY,
    SETTINGS,
    GLCapabilities,
    PelletDetail,
    QualityLevel,
    apply_quality,
    choose_quality,
    step_down,
)

INTEL = GLCapabilities("Intel", "Intel(R) Iris(R) Xe Graphics", (4, 5))

REPORT = """OpenGL vendor string:  Intel
OpenGL renderer string:  Intel(R) Iris(R) Xe Graphics
OpenGL version string:  4.5.0 - Build 31.0.101.4502
"""


def test_settings_table() -> None:
    assert DEFAULT_QUALITY is QualityLevel.MEDIUM
    assert [SETTINGS[q].angular_resolution for q in QualityLevel] == [96, 64, 32]
    assert SETTINGS[QualityLevel.HIGH].pellets is PelletDetail.CHAMFERED
    assert SETTINGS[QualityLevel.MEDIUM].pellets is PelletDetail.SEGMENTED
    assert SETTINGS[QualityLevel.LOW].pellets is PelletDetail.SINGLE
    assert not SETTINGS[QualityLevel.LOW].pbr and not SETTINGS[QualityLevel.LOW].ssao
    # No level uses the shadow pass (it breaks unlit/line actors in VTK 9.7; see quality.py).
    assert not any(s.shadows for s in SETTINGS.values())
    assert all(s.angular_resolution % 8 == 0 for s in SETTINGS.values())


def test_step_down() -> None:
    assert step_down(QualityLevel.HIGH) is QualityLevel.MEDIUM
    assert step_down(QualityLevel.MEDIUM) is QualityLevel.LOW
    assert step_down(QualityLevel.LOW) is None


def test_capabilities_from_report() -> None:
    caps = GLCapabilities.from_report(REPORT)
    assert caps == INTEL
    assert not caps.is_software
    empty = GLCapabilities.from_report("")
    assert empty.version == (0, 0) and empty.renderer == ""


@pytest.mark.parametrize(
    ("caps", "requested", "expected"),
    [
        (GLCapabilities("Mesa", "llvmpipe (LLVM 15.0.7, 256 bits)", (4, 5)), "high", "low"),
        (GLCapabilities("Microsoft", "GDI Generic", (1, 1)), "medium", "low"),
        (GLCapabilities("Vendor", "Old GPU", (3, 1)), "high", "low"),
        (INTEL, "high", "high"),
        (INTEL, "medium", "medium"),
        (INTEL, "low", "low"),
    ],
)
def test_quality_choice(caps: GLCapabilities, requested: str, expected: str) -> None:
    assert choose_quality(QualityLevel(requested), caps) is QualityLevel(expected)


def test_software_choice_logs_warning(caplog: pytest.LogCaptureFixture) -> None:
    caps = GLCapabilities("Mesa", "llvmpipe", (4, 5))
    with caplog.at_level(logging.WARNING):
        choose_quality(QualityLevel.HIGH, caps)
    assert "using LOW" in caplog.text


class StubPlotter:
    """Records the feature calls; ``fail`` names a method that raises."""

    def __init__(self, fail: str | None = None, render_error: bool = False) -> None:
        self.fail = fail
        self.calls: list[str] = []
        self.ren_win: Any = self if render_error else None  # None: no window, no probe

    def Render(self) -> None:
        self.calls.append("Render")
        raise RuntimeError("shader failed to compile")

    def __getattr__(self, name: str) -> Any:
        def method(*args: Any, **kwargs: Any) -> None:
            self.calls.append(name)
            if name == self.fail:
                raise RuntimeError(f"{name} unsupported")

        return method


def test_apply_quality_success() -> None:
    plotter = StubPlotter()
    level = apply_quality(plotter, QualityLevel.MEDIUM, environment=lambda: "env")
    assert level is QualityLevel.MEDIUM
    assert plotter.calls == ["set_environment_texture", "enable_ssao", "enable_anti_aliasing"]


def test_quality_fallback(caplog: pytest.LogCaptureFixture) -> None:
    plotter = StubPlotter(fail="enable_ssao")
    with caplog.at_level(logging.WARNING):
        level = apply_quality(plotter, QualityLevel.HIGH, environment=lambda: "env")
    assert level is QualityLevel.LOW  # HIGH and MEDIUM both use SSAO
    assert caplog.text.count("falling back") == 2
    assert "disable_ssao" in plotter.calls and "remove_environment_texture" in plotter.calls


def test_quality_probe_render_fallback(caplog: pytest.LogCaptureFixture) -> None:
    """A VTK error during the probe render (e.g. a shader compile error) steps down too."""
    plotter = StubPlotter(render_error=True)
    with caplog.at_level(logging.WARNING):
        level = apply_quality(plotter, QualityLevel.MEDIUM, environment=lambda: "env")
    assert level is QualityLevel.LOW  # every level failed: LOW without effects
    assert caplog.text.count("falling back") == 2
    assert "no effects" in caplog.text
    assert plotter.calls.count("Render") == 2
    no_probe = StubPlotter(render_error=True)
    assert apply_quality(no_probe, QualityLevel.MEDIUM, probe=False) is QualityLevel.MEDIUM
