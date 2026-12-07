"""Flow field: every value comes from the solver (steady arrays or channel_hydraulics)."""

import numpy as np
import pytest

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.physics.hydraulics import channel_hydraulics
from radtherm.physics.properties import make_property_provider
from radtherm.visualization.flow.field import FlowField


def test_steady_field_uses_stored_arrays(steady: SteadyResult) -> None:
    flow = FlowField(steady)
    assert not flow.is_transient
    assert len(flow.snapshots) == 1
    snap = flow.at(123.0)
    np.testing.assert_array_equal(snap.velocity_m_s, steady.velocity_m_s)
    np.testing.assert_array_equal(snap.pressure_faces_Pa, steady.pressure_Pa)
    np.testing.assert_array_equal(snap.T_bulk_nodes_K, steady.T_bulk_faces_K)
    assert snap.travel_time_faces_s[0] == 0.0
    dz = np.diff(flow.z_faces_m)
    assert snap.transit_time_s == pytest.approx(np.sum(dz / snap.velocity_m_s), rel=1e-12)


def test_steady_velocity_matches_channel_hydraulics(steady: SteadyResult) -> None:
    flow = FlowField(steady)
    provider = make_property_provider(steady.case.materials.coolant).provider
    t_b = 0.5 * (steady.T_bulk_faces_K[1:] + steady.T_bulk_faces_K[:-1])
    hyd = channel_hydraulics(steady.case, t_b, flow.z_faces_m, provider)
    np.testing.assert_allclose(flow.snapshots[0].velocity_m_s, hyd.velocity_m_s, rtol=1e-9)


def test_transient_snapshots_follow_the_solver(flow_step: TransientResult) -> None:
    flow = FlowField(flow_step)
    assert flow.is_transient
    assert len(flow.snapshots) == flow_step.times_s.size
    assert flow.end_time_s == pytest.approx(flow_step.times_s[-1])
    provider = make_property_provider(flow_step.case.materials.coolant).provider
    i = len(flow.snapshots) - 1
    snap = flow.snapshots[i]
    hyd = channel_hydraulics(
        flow_step.case,
        flow_step.T_bulk_K[i],
        flow.z_faces_m,
        provider,
        mass_flow_kg_s=float(flow_step.mass_flow_kg_s[i]),
    )
    np.testing.assert_allclose(snap.reynolds, hyd.reynolds, rtol=1e-9)
    np.testing.assert_allclose(snap.pressure_faces_Pa, hyd.pressure_faces_Pa, rtol=1e-9)
    expected_q = flow_step.heat_transfer_coefficient_W_m2K[i] * (
        flow_step.T_wall_K[i] - flow_step.T_bulk_K[i]
    )
    np.testing.assert_allclose(snap.heat_flux_W_m2, expected_q, rtol=1e-12)
    assert snap.T_bulk_nodes_K[0] == flow_step.inlet_temperature_K[i]
    assert flow.at(flow_step.times_s[3]) is flow.snapshots[3]


def test_cell_index(steady: SteadyResult) -> None:
    flow = FlowField(steady)
    z = np.array([0.0, flow.z_faces_m[1], flow.length_m])
    np.testing.assert_array_equal(flow.cell_index(z), [0, 1, flow.z_cells_m.size - 1])
