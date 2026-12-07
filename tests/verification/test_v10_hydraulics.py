"""V10 — hydraulics consistency (numerical verification)."""

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from radtherm.config.loader import load_preset
from radtherm.config.operating import LocalLosses
from radtherm.physics.fluid_dynamics import mass_flow_kg_s, velocity_m_s
from radtherm.physics.hydraulics import channel_hydraulics
from radtherm.physics.pressure_drop import darcy_friction_factor, pressure_drop
from radtherm.physics.properties import ConstantProperties

EPS_REL = 1.273578e-4


@given(m=st.floats(0.01, 2.0), rho=st.floats(500.0, 1000.0))
def test_v10a_mass_flow_consistency(m: float, rho: float) -> None:
    a = 8.787781575e-5
    assert float(mass_flow_kg_s(velocity_m_s(m, rho, a), rho, a)) == pytest.approx(m, rel=1e-14)


@pytest.mark.parametrize("re_b", [2300.0, 4000.0])
def test_v10b_friction_continuous(re_b: float) -> None:
    f, _ = darcy_friction_factor(np.array([re_b * (1.0 - 1e-12), re_b]), EPS_REL)
    assert abs(f[1] - f[0]) / f[1] < 1e-9


def test_v10c_transition_warning() -> None:
    _, rep = darcy_friction_factor(3000.0, EPS_REL)
    assert any("transitional" in w for w in rep.warnings)
    case = load_preset("pwr_reference")
    z = np.linspace(0.0, case.geometry.heated_length_m, 51)
    s = channel_hydraulics(case, np.full(50, 580.0), z, ConstantProperties(case.materials.coolant))
    assert s.report.warnings == ()


@pytest.mark.parametrize("grids", [0, 3])
def test_v10d_dp_terms_sum(grids: int) -> None:
    rng = np.random.default_rng(4)
    n = 30
    z = np.linspace(0.0, 3.66, n + 1)
    rho = rng.uniform(650.0, 760.0, n)
    u = 0.3 / (rho * 8.787781575e-5)
    f = rng.uniform(0.014, 0.016, n)
    losses = LocalLosses(spacer_grid_loss_coefficient=0.9, spacer_grid_count=grids)
    drop, p = pressure_drop(z, rho, u, f, 1.177784317e-2, losses, 15.5e6)
    parts = drop.friction_Pa + drop.local_Pa + drop.elevation_Pa
    assert abs(drop.total_Pa - parts) / drop.total_Pa < 1e-12
    inlet = 0.5 * 0.5 * rho[0] * u[0] ** 2
    outlet = 1.0 * 0.5 * rho[-1] * u[-1] ** 2
    assert abs((15.5e6 - p[0]) - inlet) / inlet < 1e-8
    profile = (p[0] - p[-1]) + outlet + inlet
    assert abs(profile - drop.total_Pa) / drop.total_Pa < 1e-12
