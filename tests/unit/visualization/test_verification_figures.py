"""Verification figure factories return Figures and save metadata-free PNGs."""

from pathlib import Path

import numpy as np
from matplotlib.figure import Figure

from radtherm.validation.sensitivity import (
    PointStatus,
    SensitivityParameter,
    SensitivityPoint,
    SensitivitySweep,
)
from radtherm.validation.suite import (
    ANALYTICAL,
    SUCCESSIVE,
    ProfileOverlay,
    RefinementStudy,
    TimeSeries,
)
from radtherm.visualization.verification_figures import (
    convergence_figure,
    friction_figure,
    overlay_figure,
    save_figure,
    sensitivity_figure,
    time_series_figure,
)

X = np.linspace(0.0, 1.0, 5)


def _saved(fig: Figure, tmp_path: Path, name: str) -> bytes:
    data = save_figure(fig, tmp_path / "nested" / f"{name}.png").read_bytes()
    assert data.startswith(b"\x89PNG")
    assert b"Software" not in data
    return data


def test_overlay_figure_variants(tmp_path: Path) -> None:
    dense = np.linspace(0.0, 1.0, 50)
    with_nodes = ProfileOverlay("a", X, X**2, dense**2, "x", "T", "t", dense, X**2)
    interp = ProfileOverlay("b", X, X**2, dense**2, "x", "T", "t", dense)
    same_x = ProfileOverlay("c", X, X**2, X**2, "x", "T", "t")
    no_ana = ProfileOverlay("d", X, X**2, None, "x", "T", "t")
    for ov in (with_nodes, interp, same_x, no_ana):
        fig = overlay_figure(ov)
        assert len(fig.axes) == 2
        _saved(fig, tmp_path, ov.name)


def test_convergence_figure(tmp_path: Path) -> None:
    h = np.array([0.4, 0.2, 0.1, 0.05])
    studies = [
        RefinementStudy("s", f"q{i}: x", "h", h, h, h**2, h, ANALYTICAL, expected_order=2.0)
        for i in range(4)
    ]
    studies.append(RefinementStudy("z", "zero", "h", h, h, np.zeros(4), h, ANALYTICAL))
    fig = convergence_figure(studies, "title")
    assert sum(ax.get_visible() for ax in fig.axes) == 4  # 2×2 grid, the zero study skipped
    _saved(fig, tmp_path, "conv")
    succ = RefinementStudy("t", "q", "h", h, h, np.abs(np.diff(h)), h[:-1], SUCCESSIVE)
    assert len(convergence_figure([succ], "one").axes) == 1


def test_time_series_and_friction(tmp_path: Path) -> None:
    ts = TimeSeries("v8", np.arange(4.0), np.array([1.0, 0.1, 0.0, 1e-3]), "dev", "t")
    _saved(time_series_figure(ts), tmp_path, "v8")
    re = np.geomspace(1e3, 1e5, 20)
    fr = ProfileOverlay("f", re, 64.0 / re, None, "Re", "f", "t")
    _saved(friction_figure(fr), tmp_path, "fr")


def test_sensitivity_figure(tmp_path: Path) -> None:
    def sweep(p: SensitivityParameter, rejected: bool) -> SensitivitySweep:
        pts = [SensitivityPoint(1.0, 10.0, 5.0, 2.0), SensitivityPoint(2.0, 12.0, 6.0, 3.0)]
        if rejected:
            pts.append(SensitivityPoint(3.0, np.nan, np.nan, np.nan, PointStatus.INVALID, "x"))
        return SensitivitySweep(p, 1.0, 0.0, tuple(pts))

    three = [sweep(p, i == 0) for i, p in enumerate(list(SensitivityParameter)[:3])]
    fig = sensitivity_figure(three)
    visible = [ax for ax in fig.axes if ax.get_visible()]
    assert len(visible) == 3
    assert "outside the model" in visible[0].get_title()
    _saved(fig, tmp_path, "sens")
    single = SensitivitySweep(SensitivityParameter.MASS_FLOW, 9.0, 0.0, three[1].points)
    assert len(sensitivity_figure([single]).axes) == 1  # nominal not in the points: no crash


def test_sensitivity_figure_empty() -> None:
    fig = sensitivity_figure([])
    assert not any(ax.get_visible() for ax in fig.axes)
