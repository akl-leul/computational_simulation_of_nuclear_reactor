"""V4 — steady global energy balance (numerical verification)."""

import pytest
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from radtherm.config import load_preset
from radtherm.solver.steady import solve_steady
from radtherm.validation.conservation import SteadyEnergyBalance, steady_energy_balance
from tests.steady_case import modified


def test_v4_reference() -> None:
    res = solve_steady(load_preset("pwr_reference"))
    bal = steady_energy_balance(res)
    assert bal.generated_W == pytest.approx(65148.0, rel=1e-14)
    assert bal.relative_error < 1e-3
    assert bal.relative_error < 1e-12
    assert abs(bal.wall_W - bal.generated_W) / bal.generated_W < 1e-12
    assert res.summary.energy_balance_rel_error < 1e-12


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    mdot=st.floats(0.2, 0.5),
    q_lin=st.floats(1.0e3, 2.0e4),
    t_in=st.floats(540.0, 570.0),
    shape=st.sampled_from(["sine", "uniform", "chopped_cosine"]),
)
def test_v4_property(mdot: float, q_lin: float, t_in: float, shape: str) -> None:
    # The ranges include boiling cases, which config validation rejects by design: keep only
    # inputs whose energy-balance outlet estimate stays below T_sat (single-phase domain).
    ref = load_preset("pwr_reference")
    t_out_est = t_in + q_lin * ref.geometry.heated_length_m / (
        mdot * ref.materials.coolant.specific_heat_J_kgK
    )
    assume(t_out_est < ref.saturation_temperature_K())
    case = modified(
        **{
            "operating.mass_flow_kg_s": mdot,
            "operating.linear_heat_rate_avg_W_m": q_lin,
            "operating.inlet_temperature_K": t_in,
            "operating.axial_profile": {"shape": shape}
            | ({"extrapolation_length_m": 0.2} if shape == "chopped_cosine" else {}),
            "numerics.n_axial": 20,
            "numerics.n_radial_fuel": 8,
            "numerics.n_radial_clad": 3,
        }
    )
    assert steady_energy_balance(solve_steady(case)).relative_error < 1e-10


def test_balance_zero_power() -> None:
    assert SteadyEnergyBalance(0.0, 0.0, 0.0).relative_error == 0.0
    assert SteadyEnergyBalance(0.0, 1e-9, 0.0).relative_error == 0.0
    assert SteadyEnergyBalance(0.0, 1.0, 0.0).relative_error == float("inf")
