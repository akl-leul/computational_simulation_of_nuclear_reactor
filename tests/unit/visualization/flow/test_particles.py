"""Travel-time particle system: transit time, domain, recycling, flow steps, colours."""

import dataclasses

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.visualization.flow.field import FlowField
from radtherm.visualization.flow.particles import (
    ETA_MIN,
    PARTICLE_RANGE,
    ParticleSettings,
    ParticleSystem,
)
from radtherm.visualization.flow.velocity_profile import profile_factor

from ..conftest import FLOW_STEP_FACTOR

N_STEPS = 200


def _march_one(system: ParticleSystem, index: int, dt: float) -> float:
    """Time for particle ``index`` (set at z = 0) to reach the outlet, by fixed steps."""
    system.jump_to(index, 0.0)
    start = int(system.laps[index])
    elapsed = 0.0
    while system.laps[index] == start:
        system.advance(dt)
        elapsed += dt
    # Back out the overshoot past the outlet exactly: τ advanced linearly in the last step.
    phi = float(system.phi()[index])
    return elapsed - float(system.tau_s[index]) / phi


@pytest.fixture
def flow(steady: SteadyResult) -> FlowField:
    return FlowField(steady)


def test_transit_time_steady(flow: FlowField) -> None:
    system = ParticleSystem(flow, ParticleSettings(count=200))
    expected = float(np.sum(np.diff(flow.z_faces_m) / flow.snapshots[0].velocity_m_s))
    k = 0
    system.eta[k] = (1.0 / system.constants.power_law) ** 7  # φ = 1: the mean particle
    assert system.phi()[k] == pytest.approx(1.0, rel=1e-12)
    measured = _march_one(system, k, expected / N_STEPS)
    assert measured == pytest.approx(expected, rel=1e-9)


def test_transit_time_profile(flow: FlowField) -> None:
    system = ParticleSystem(flow, ParticleSettings(count=200))
    transit = flow.snapshots[0].transit_time_s
    for k in (int(np.argmin(system.eta)), int(np.argmax(system.eta))):
        phi = float(system.phi()[k])
        measured = _march_one(system, k, transit / N_STEPS / 3)
        assert measured == pytest.approx(transit / phi, rel=1e-9)


def test_settings_validation() -> None:
    with pytest.raises(ValueError):
        ParticleSettings(count=PARTICLE_RANGE[0] - 1)
    with pytest.raises(ValueError):
        ParticleSettings(count=PARTICLE_RANGE[1] + 1)
    with pytest.raises(ValueError):
        ParticleSettings(jitter=-0.1)


@settings(max_examples=15, deadline=None)
@given(seed=st.integers(0, 2**31 - 1), dt=st.floats(1e-4, 0.5), jitter=st.floats(0.0, 0.5))
def test_particles_stay_in_domain(
    steady: SteadyResult, seed: int, dt: float, jitter: float
) -> None:
    flow = FlowField(steady)
    system = ParticleSystem(flow, ParticleSettings(count=200, seed=seed, jitter=jitter))
    half = system.pitch / 2
    for _ in range(20):
        system.advance(dt)
        pos = system.positions(1.0)
        assert np.all(np.hypot(pos[:, 0], pos[:, 1]) >= system.r_co - 1e-15)
        assert np.all(np.abs(pos[:, :2]) <= half + 1e-15)
        assert np.all((system.z_m >= 0.0) & (system.z_m <= flow.length_m))
        assert np.all((system.eta >= ETA_MIN) & (system.eta <= 1.0))


def test_recycling(flow: FlowField) -> None:
    system = ParticleSystem(flow, ParticleSettings(count=300))
    transit = flow.snapshots[0].transit_time_s
    system.advance(0.6 * transit)
    assert system.count == 300
    assert np.any(system.laps > 0)
    wrapped = system.laps > 0
    # A recycled particle re-entered at the inlet: its age is its time since z = 0.
    np.testing.assert_allclose(
        system.age_s[wrapped], system.tau_s[wrapped] / system.phi()[wrapped], rtol=1e-12
    )
    # and its trail restarted at its current position
    np.testing.assert_array_equal(system.trail[0, wrapped], system.positions(1.0)[wrapped])


def test_advance_validation(flow: FlowField) -> None:
    system = ParticleSystem(flow, ParticleSettings(count=200))
    z = system.z_m.copy()
    system.advance(0.0)
    np.testing.assert_array_equal(system.z_m, z)
    with pytest.raises(ValueError):
        system.advance(-1.0)
    with pytest.raises(ValueError):
        system.jump_to(0, flow.length_m * 1.01)


def test_profile_regime_no_jitter_in_laminar(flow: FlowField) -> None:
    snap = flow.snapshots[0]
    laminar = dataclasses.replace(snap, regimes=("laminar",) * len(snap.regimes))
    flow.snapshots = (laminar,)
    system = ParticleSystem(flow, ParticleSettings(count=200, jitter=0.5))
    eta, theta = system.eta.copy(), system.theta.copy()
    system.advance(0.01)
    np.testing.assert_array_equal(system.eta, eta)
    np.testing.assert_array_equal(system.theta, theta)
    expected = profile_factor(eta, np.zeros(eta.size, dtype=bool), system.constants)
    np.testing.assert_array_equal(system.phi(), expected)


def test_flow_step_slows_particles(flow_step: TransientResult) -> None:
    flow = FlowField(flow_step)
    system = ParticleSystem(flow, ParticleSettings(count=200), time_s=0.0)
    before = system.velocities()
    cells = system.cells()
    first, last = flow.snapshots[0], flow.snapshots[-1]
    system.set_time(flow.end_time_s)
    after = system.velocities()
    np.testing.assert_array_equal(system.cells(), cells)  # particles kept their z
    # u = ṁ / (ρ A): the speed ratio is the ṁ ratio over the ρ ratio, per cell.
    rho_ratio = (
        first.mass_flow_kg_s / first.velocity_m_s / (last.mass_flow_kg_s / last.velocity_m_s)
    )
    m_ratio = last.mass_flow_kg_s / first.mass_flow_kg_s
    assert m_ratio == pytest.approx(FLOW_STEP_FACTOR, rel=1e-12)
    np.testing.assert_allclose(after / before, (m_ratio * rho_ratio)[cells], rtol=1e-9)
    assert np.all(after < before)


def test_particle_colours(steady: SteadyResult, flow_step: TransientResult) -> None:
    for result in (steady, flow_step):
        flow = FlowField(result)
        system = ParticleSystem(flow, ParticleSettings(count=200))
        system.advance(0.05)
        snap = system.snapshot
        expected = np.interp(system.z_m, snap.bulk_z_m, snap.T_bulk_nodes_K)
        np.testing.assert_allclose(system.bulk_temperature_K(), expected, atol=1e-9)
        assert snap.T_bulk_nodes_K.min() <= system.bulk_temperature_K().min()


def test_seeding_is_deterministic(flow: FlowField) -> None:
    a = ParticleSystem(flow, ParticleSettings(count=200, seed=7))
    b = ParticleSystem(flow, ParticleSettings(count=200, seed=7))
    np.testing.assert_array_equal(a.positions(1.0), b.positions(1.0))
