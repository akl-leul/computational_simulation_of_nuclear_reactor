import math

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from radtherm.physics.fluid_dynamics import (
    FlowRegime,
    classify_regime,
    mass_flow_kg_s,
    prandtl,
    reynolds,
    velocity_m_s,
)
from radtherm.utils.exceptions import PhysicsRangeError

A = 8.787781575e-5
D_H = 1.177784317e-2


def test_reference_flow_numbers() -> None:
    u = velocity_m_s(0.30, 726.0, A)
    assert float(u) == pytest.approx(0.30 / (726.0 * A), rel=1e-14)
    assert float(u) == pytest.approx(4.702246374, rel=1e-9)
    re = reynolds(0.30, D_H, A, 9e-5)
    assert float(re) == pytest.approx(726.0 * float(u) * D_H / 9e-5, rel=1e-12)
    assert float(re) == pytest.approx(4.467507174e5, rel=1e-9)
    assert float(prandtl(5500.0, 9e-5, 0.56)) == pytest.approx(0.883928571, rel=1e-9)


@given(
    m=st.floats(1e-3, 10.0),
    rho=st.floats(1.0, 2000.0),
    area=st.floats(1e-6, 1e-2),
)
def test_mass_flow_consistency(m: float, rho: float, area: float) -> None:
    """V10a: ṁ = ρ A u round-trip."""
    u = velocity_m_s(m, rho, area)
    assert float(mass_flow_kg_s(u, rho, area)) == pytest.approx(m, rel=1e-14)


def test_vectorized() -> None:
    rho = np.array([700.0, 726.0, 750.0])
    u = velocity_m_s(0.3, rho, A)
    assert u.shape == (3,)
    assert u[0] > u[1] > u[2]


def test_regime_classification() -> None:
    re = np.array([100.0, 2299.9, 2300.0, 9999.0, 1e4, 1e6])
    got = list(classify_regime(re))
    assert got == [
        FlowRegime.LAMINAR,
        FlowRegime.LAMINAR,
        FlowRegime.TRANSITIONAL,
        FlowRegime.TRANSITIONAL,
        FlowRegime.TURBULENT,
        FlowRegime.TURBULENT,
    ]
    assert list(classify_regime(5000.0)) == [FlowRegime.TRANSITIONAL]
    assert FlowRegime.TURBULENT == "turbulent"


@pytest.mark.parametrize("bad", [0.0, -1.0, math.nan, math.inf])
def test_invalid_inputs(bad: float) -> None:
    with pytest.raises(PhysicsRangeError):
        velocity_m_s(bad, 726.0, A)
    with pytest.raises(PhysicsRangeError):
        velocity_m_s(0.3, bad, A)
    with pytest.raises(PhysicsRangeError):
        reynolds(0.3, D_H, A, bad)
    with pytest.raises(PhysicsRangeError):
        prandtl(5500.0, 9e-5, bad)
    with pytest.raises(PhysicsRangeError):
        classify_regime(bad)
    with pytest.raises(PhysicsRangeError):
        mass_flow_kg_s(bad, 726.0, A)
