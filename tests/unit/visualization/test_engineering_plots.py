"""Image-smoke and data tests for the 2D engineering figures (plan §4)."""

import re
from collections.abc import Callable

import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.visualization.engineering_plots import (
    REGIME_BOUNDARIES,
    _visible_regime_boundaries,
    axial_temperature_figure,
    flow_summary_figure,
    heat_generation_figure,
    pressure_figure,
    radial_profile_figure,
    transient_history_figure,
)
from radtherm.visualization.style import TemperatureUnit
from radtherm.visualization.temperature_map import rz_temperature_map

C = TemperatureUnit.CELSIUS
K = TemperatureUnit.KELVIN
UNIT_IN_LABEL = re.compile(r"\(.+\)")


def _line(ax: Axes, label_start: str) -> Line2D:
    for line in ax.get_lines():
        if str(line.get_label()).startswith(label_start):
            return line
    raise AssertionError(
        f"no line labelled {label_start!r}: {[ln.get_label() for ln in ax.get_lines()]}"
    )


def _y(line: Line2D) -> np.ndarray:
    return np.asarray(line.get_ydata(), dtype=float)


# ---------------------------------------------------------------------------------- radial
def test_radial_profile_default_hottest_slice(steady: SteadyResult) -> None:
    fig = radial_profile_figure(steady)
    ax = fig.axes[0]
    k = int(np.argmax(steady.field.T_fuel_K[:, 0]))
    np.testing.assert_allclose(_y(_line(ax, "fuel")), steady.field.T_fuel_K[k] - 273.15, atol=1e-12)
    np.testing.assert_allclose(
        _y(_line(ax, "cladding")), steady.field.T_clad_K[k] - 273.15, atol=1e-12
    )
    np.testing.assert_allclose(
        np.asarray(_line(ax, "fuel").get_xdata()), steady.mesh.r_fuel_m * 1e3, rtol=1e-12
    )
    assert _y(_line(ax, "coolant"))[0] == pytest.approx(steady.field.T_bulk_K[k] - 273.15)
    assert f"z = {steady.mesh.z_m[k]:.3f} m" in ax.get_title()
    assert "t =" not in ax.get_title()
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("r (mm)", "T (°C)")
    assert any("gap ΔT" in t.get_text() for t in ax.texts)
    assert "gap" in ax.get_legend_handles_labels()[1]


def test_radial_profile_chosen_z_and_time(transient: TransientResult) -> None:
    fig = radial_profile_figure(transient, z_m=0.0, time_s=1.0, unit=K)
    ax = fig.axes[0]
    i = int(np.argmin(np.abs(transient.times_s - 1.0)))
    np.testing.assert_allclose(_y(_line(ax, "fuel")), transient.T_fuel_K[i, 0], atol=1e-12)
    assert f"t = {transient.times_s[i]:g} s" in ax.get_title()
    assert ax.get_ylabel() == "T (K)"


# ----------------------------------------------------------------------------------- axial
def test_axial_temperature_lines(steady: SteadyResult) -> None:
    ax = axial_temperature_figure(steady, unit=K).axes[0]
    f = steady.field
    for label, data in (
        ("fuel centreline", f.T_fuel_K[:, 0]),
        ("clad inner", f.T_clad_K[:, 0]),
        ("clad outer wall", f.T_wall_K),
        ("coolant bulk", f.T_bulk_K),
    ):
        np.testing.assert_allclose(_y(_line(ax, label)), data, atol=1e-12)
    assert _y(_line(ax, "T_sat"))[0] == pytest.approx(steady.case.saturation_temperature_K())
    peaks = [t.get_text() for t in ax.texts]
    assert f"{np.max(f.T_fuel_K[:, 0]):.1f} K" in peaks


def test_axial_unit_offset(steady: SteadyResult) -> None:
    yc = _y(_line(axial_temperature_figure(steady, unit=C).axes[0], "fuel centreline"))
    yk = _y(_line(axial_temperature_figure(steady, unit=K).axes[0], "fuel centreline"))
    np.testing.assert_allclose(yk - yc, 273.15, atol=1e-12)


def test_axial_transient_snapshot(transient: TransientResult) -> None:
    ax = axial_temperature_figure(transient, time_s=0.0, unit=K).axes[0]
    np.testing.assert_allclose(_y(_line(ax, "coolant bulk")), transient.T_bulk_K[0], atol=1e-12)
    assert "t = 0 s" in ax.get_title()


# ------------------------------------------------------------------------- heat, p, flow
def test_heat_generation_figure(steady: SteadyResult) -> None:
    fig = heat_generation_figure(steady)
    ax, twin = fig.axes
    step = ax.patches[0]  # the stairs artist
    assert step.get_label() == "q' per cell"
    assert np.asarray(step.get_data().values) == pytest.approx(steady.linear_heat_rate_W_m / 1e3)
    np.testing.assert_allclose(_y(_line(twin, "wall heat flux")), steady.heat_flux_W_m2 / 1e6)
    assert twin.get_ylabel() == "q'' (MW/m²)"
    assert f"Q = {steady.summary.power_W / 1e3:.2f} kW" in ax.get_title()
    # the continuous reference averages to q'_avg over the length
    ref = _line(ax, "q'_avg")
    assert np.trapezoid(_y(ref), np.asarray(ref.get_xdata())) / 3.66 == pytest.approx(
        17.8, rel=1e-3
    )


def test_pressure_figure(steady: SteadyResult) -> None:
    left, right = pressure_figure(steady).axes
    np.testing.assert_allclose(_y(_line(left, "channel pressure")), steady.pressure_Pa / 1e6)
    inlet = _y(_line(left, "inlet loss"))
    assert inlet[0] == pytest.approx(15.5)
    dp = steady.pressure_drop
    heights = [p.get_height() for p in right.patches]
    expected = np.array([dp.friction_Pa, dp.local_Pa, dp.elevation_Pa, dp.total_Pa]) / 1e3
    assert heights == pytest.approx(expected)
    assert right.get_ylabel() == "ΔP (kPa)"


def test_flow_summary_figure(steady: SteadyResult) -> None:
    left, right = flow_summary_figure(steady).axes
    np.testing.assert_allclose(_y(_line(left, "velocity")), steady.velocity_m_s)
    np.testing.assert_allclose(_y(_line(right, "Re")), steady.reynolds)
    text = right.texts[0].get_text()
    assert "ṁ = 0.300 kg/s" in text and "turbulent" in text
    # the reference Re ≈ 4.5e5 is far above every boundary: none drawn
    assert not [ln for ln in right.get_lines() if str(ln.get_label()).startswith("Re = ")]


def test_regime_boundaries_visibility() -> None:
    assert [v for v, _ in REGIME_BOUNDARIES] == [2300.0, 4000.0, 10000.0]
    assert [v for v, _ in _visible_regime_boundaries(np.array([3000.0, 5000.0]))] == [
        2300.0,
        4000.0,
        10000.0,
    ]
    assert _visible_regime_boundaries(np.array([4.0e5, 5.0e5])) == []


# ------------------------------------------------------------------------------- transient
def test_transient_history_figure(transient: TransientResult) -> None:
    fig = transient_history_figure(transient, unit=K)
    top, mid, bottom, twin = fig.axes
    peak = np.max(transient.T_fuel_K[:, :, 0], axis=1)
    np.testing.assert_allclose(_y(_line(top, "peak fuel centreline")), peak - peak[0], atol=1e-12)
    assert f"t = 0: {peak[0]:.1f} K" in str(_line(top, "peak fuel centreline").get_label())
    np.testing.assert_allclose(_y(_line(mid, "P / P₀")), transient.power_W / transient.power_W[0])
    assert _y(_line(mid, "P / P₀"))[-1] == pytest.approx(1.2)
    np.testing.assert_allclose(_y(_line(twin, "T_in")), transient.inlet_temperature_K)
    assert "power_step" in top.get_title()
    assert bottom.get_yscale() == "log"
    assert bottom.get_xlabel() == "t (s)"
    assert top.get_shared_x_axes().joined(top, bottom)


def test_transient_history_cancelled_title(transient: TransientResult) -> None:
    import dataclasses

    partial = dataclasses.replace(transient, completed=False)
    assert "cancelled" in transient_history_figure(partial).axes[0].get_title()


@pytest.mark.parametrize("factory", [heat_generation_figure, pressure_figure, flow_summary_figure])
def test_steady_only_figures_reject_transient(
    factory: Callable[..., Figure], transient: TransientResult
) -> None:
    with pytest.raises(TypeError, match="needs a SteadyResult"):
        factory(transient)


def test_history_rejects_steady(steady: SteadyResult) -> None:
    with pytest.raises(TypeError, match="needs a TransientResult"):
        transient_history_figure(steady)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------------- generic
def _all_figures(steady: SteadyResult, transient: TransientResult) -> list[Figure]:
    return [
        radial_profile_figure(steady),
        axial_temperature_figure(steady),
        heat_generation_figure(steady),
        pressure_figure(steady),
        flow_summary_figure(steady),
        rz_temperature_map(steady),
        transient_history_figure(transient),
        radial_profile_figure(transient),
        axial_temperature_figure(transient),
        rz_temperature_map(transient),
    ]


def test_figures_have_titles_and_labels(steady: SteadyResult, transient: TransientResult) -> None:
    for fig in _all_figures(steady, transient):
        assert isinstance(fig, Figure)
        main = fig.axes[0]
        assert main.get_title() or fig.get_suptitle()
        for ax in fig.axes:
            ylabel = ax.get_ylabel()
            assert ylabel and UNIT_IN_LABEL.search(ylabel), (main.get_title(), ylabel)
            xlabel = ax.get_xlabel()
            if xlabel:  # shared x axes label only the bottom panel
                assert UNIT_IN_LABEL.search(xlabel), xlabel


def test_no_pyplot_state(steady: SteadyResult, transient: TransientResult) -> None:
    before = plt.get_fignums()
    _all_figures(steady, transient)
    assert plt.get_fignums() == before


def test_size_override(steady: SteadyResult) -> None:
    fig = axial_temperature_figure(steady, size_in=(4.0, 3.0))
    assert tuple(fig.get_size_inches()) == pytest.approx((4.0, 3.0))
