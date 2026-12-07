"""Ride HUD: every value equals the solver's at the same z (master prompt §4B.2)."""

import numpy as np
import pytest

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.physics.hydraulics import channel_hydraulics
from radtherm.physics.properties import make_property_provider
from radtherm.visualization.flow.field import FlowField
from radtherm.visualization.hud import hud_lines, hud_state
from radtherm.visualization.style import TemperatureUnit


def test_hud_equals_solver_steady(steady: SteadyResult) -> None:
    flow = FlowField(steady)
    snap = flow.snapshots[0]
    zc = flow.z_cells_m
    for k in (0, zc.size // 2, zc.size - 1):
        z = float(zc[k])  # at a cell centre the interpolated value is the solver value
        s = hud_state(flow, snap, z, 0.1)
        assert s.T_fuel_centre_K == pytest.approx(steady.field.T_fuel_K[k, 0], rel=1e-9)
        assert s.T_clad_max_K == pytest.approx(steady.field.T_clad_K[k].max(), rel=1e-9)
        assert s.T_wall_K == pytest.approx(steady.field.T_wall_K[k], rel=1e-9)
        assert s.heat_flux_W_m2 == pytest.approx(steady.heat_flux_W_m2[k], rel=1e-9)
        assert s.htc_W_m2K == pytest.approx(steady.heat_transfer_coefficient_W_m2K[k], rel=1e-9)
        assert s.reynolds == pytest.approx(steady.reynolds[k], rel=1e-9)
        assert s.velocity_m_s == pytest.approx(steady.velocity_m_s[k], rel=1e-9)
        assert s.regime == steady.regimes[k]
        expected_tb = np.interp(z, flow.z_faces_m, steady.T_bulk_faces_K)
        assert s.T_bulk_K == pytest.approx(expected_tb, rel=1e-9)
        expected_p = np.interp(z, flow.z_faces_m, steady.pressure_Pa)
        assert s.pressure_Pa == pytest.approx(expected_p, rel=1e-9)
        assert s.z_fraction == pytest.approx(z / flow.length_m)


def test_hud_equals_solver_transient(flow_step: TransientResult) -> None:
    flow = FlowField(flow_step)
    i = flow_step.times_s.size - 1
    snap = flow.snapshots[i]
    provider = make_property_provider(flow_step.case.materials.coolant).provider
    hyd = channel_hydraulics(
        flow_step.case,
        flow_step.T_bulk_K[i],
        flow.z_faces_m,
        provider,
        mass_flow_kg_s=float(flow_step.mass_flow_kg_s[i]),
    )
    k = flow.z_cells_m.size // 2
    z = float(flow.z_cells_m[k])
    s = hud_state(flow, snap, z, 0.0)
    assert s.time_s == pytest.approx(flow_step.times_s[i])
    assert s.T_bulk_K == pytest.approx(flow_step.T_bulk_K[i][k], rel=1e-9)
    assert s.T_fuel_centre_K == pytest.approx(flow_step.T_fuel_K[i][k, 0], rel=1e-9)
    assert s.reynolds == pytest.approx(hyd.reynolds[k], rel=1e-9)
    assert s.velocity_m_s == pytest.approx(hyd.velocity_m_s[k], rel=1e-9)
    assert s.pressure_Pa == pytest.approx(
        np.interp(z, flow.z_faces_m, hyd.pressure_faces_Pa), rel=1e-9
    )


def test_hud_accumulated_dp(steady: SteadyResult) -> None:
    flow = FlowField(steady)
    snap = flow.snapshots[0]
    p = steady.pressure_Pa
    assert hud_state(flow, snap, 0.0, 0.0).accumulated_dp_Pa == 0.0
    end = hud_state(flow, snap, flow.length_m, 0.0).accumulated_dp_Pa
    assert end == pytest.approx(p[0] - p[-1], rel=1e-9)
    dps = [hud_state(flow, snap, z, 0.0).accumulated_dp_Pa for z in flow.z_faces_m]
    assert np.all(np.diff(dps) > 0.0)


def test_hud_rejects_z_outside(steady: SteadyResult) -> None:
    flow = FlowField(steady)
    with pytest.raises(ValueError):
        hud_state(flow, flow.snapshots[0], -0.01, 0.0)


def test_hud_lines_units(steady: SteadyResult) -> None:
    flow = FlowField(steady)
    s = hud_state(flow, flow.snapshots[0], 1.0, 0.25)
    celsius = hud_lines(s)
    kelvin = hud_lines(s, TemperatureUnit.KELVIN)
    assert len(celsius) == 7
    assert "°C" in celsius[2] and " K" in kelvin[2]
    assert f"{s.T_bulk_K - 273.15:.1f}" in celsius[2]
    assert f"{s.reynolds:,.0f}" in celsius[5]
