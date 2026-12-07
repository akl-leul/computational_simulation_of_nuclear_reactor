import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from radtherm.physics.coolant_energy import coolant_march, enthalpy_rise_W
from radtherm.utils.exceptions import PhysicsRangeError


def test_uniform_heat_linear_rise() -> None:
    m = coolant_march(565.0, 0.3, 5500.0, np.full(10, 1650.0))
    assert m.T_faces_K == pytest.approx(565.0 + np.arange(11.0), rel=1e-15)
    assert m.T_cells_K == pytest.approx(m.T_faces_K[1:], rel=0)
    assert m.T_outlet_K == pytest.approx(575.0, rel=1e-15)
    assert not m.T_faces_K.flags.writeable
    assert not m.T_cells_K.flags.writeable


@given(
    q=st.lists(st.floats(0.0, 5e3), min_size=1, max_size=60),
    mdot=st.floats(0.01, 2.0),
    cp=st.floats(1e3, 1e4),
)
def test_march_conserves_energy(q: list[float], mdot: float, cp: float) -> None:
    m = coolant_march(560.0, mdot, cp, q)
    total = sum(q)
    assert enthalpy_rise_W(mdot, cp, m.T_faces_K) == pytest.approx(total, rel=1e-12, abs=1e-9)


def test_cellwise_cp() -> None:
    cp = np.array([5000.0, 6000.0])
    m = coolant_march(500.0, 1.0, cp, [5000.0, 6000.0])
    assert m.T_faces_K == pytest.approx([500.0, 501.0, 502.0], rel=1e-15)


def test_saturation_raises() -> None:
    with pytest.raises(PhysicsRangeError, match="saturation"):
        coolant_march(610.0, 0.3, 5500.0, np.full(10, 2000.0), saturation_temperature_K=617.94)
    coolant_march(565.0, 0.3, 5500.0, np.full(10, 100.0), saturation_temperature_K=617.94)


@pytest.mark.parametrize(
    ("args", "match"),
    [
        ((565.0, 0.3, 5500.0, []), "at least one"),
        ((565.0, 0.3, 5500.0, [np.nan]), "finite"),
        ((565.0, 0.3, [1.0, 2.0], [1.0, 2.0, 3.0]), "does not match"),
        ((565.0, 0.3, -1.0, [1.0]), "specific heat"),
        ((565.0, 0.0, 5500.0, [1.0]), "mass flow"),
        ((-1.0, 0.3, 5500.0, [1.0]), "inlet temperature"),
        ((1.0, 1.0, 1.0, [-10.0]), "≤ 0 K"),
    ],
)
def test_invalid_inputs(args: tuple[object, ...], match: str) -> None:
    with pytest.raises(PhysicsRangeError, match=match):
        coolant_march(*args)  # type: ignore[arg-type]
