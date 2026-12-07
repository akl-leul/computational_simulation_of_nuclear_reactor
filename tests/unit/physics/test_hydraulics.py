import numpy as np
import pytest

from radtherm.config.case import RadthermCase
from radtherm.config.loader import load_preset
from radtherm.physics.fluid_dynamics import FlowRegime
from radtherm.physics.hydraulics import channel_hydraulics
from radtherm.physics.properties import ConstantProperties, CoolantState
from radtherm.utils.exceptions import PhysicsRangeError

N = 50


@pytest.fixture(scope="module")
def case() -> RadthermCase:
    return load_preset("pwr_reference")


def _z(case: RadthermCase, n: int = N) -> np.ndarray:
    return np.linspace(0.0, case.geometry.heated_length_m, n + 1)


def test_channel_hydraulics_reference(case: RadthermCase) -> None:
    prov = ConstantProperties(case.materials.coolant)
    s = channel_hydraulics(case, np.linspace(565.15, 600.0, N), _z(case), prov)
    ref = {
        "velocity_m_s": 4.702246374,
        "reynolds": 4.467507174e5,
        "prandtl": 0.883928571,
        "nusselt": 725.014866,
        "htc_W_m2K": 34472.213559,
        "friction_factor": 0.014911506,
    }
    for name, value in ref.items():
        arr = getattr(s, name)
        assert arr.shape == (N,)
        assert np.ptp(arr) <= 1e-12 * value
        assert arr[0] == pytest.approx(value, rel=1e-6), name
        assert not arr.flags.writeable
    assert s.n_cells == N
    assert s.regimes == (FlowRegime.TURBULENT,) * N
    assert s.pressure_drop.total_Pa == pytest.approx(75289.7435, rel=1e-6)
    assert s.pressure_faces_Pa.shape == (N + 1,)
    assert s.provider_name == "constant"
    assert s.mass_flow_kg_s == case.operating.mass_flow_kg_s
    assert s.report.warnings == ()
    assert len(s.report.correlations) == 2


def test_mass_flow_override(case: RadthermCase) -> None:
    prov = ConstantProperties(case.materials.coolant)
    base = channel_hydraulics(case, np.full(N, 580.0), _z(case), prov)
    half = channel_hydraulics(case, np.full(N, 580.0), _z(case), prov, mass_flow_kg_s=0.15)
    assert half.velocity_m_s[0] == pytest.approx(0.5 * base.velocity_m_s[0], rel=1e-14)
    assert half.reynolds[0] == pytest.approx(0.5 * base.reynolds[0], rel=1e-14)


def test_low_flow_reaches_transition(case: RadthermCase) -> None:
    prov = ConstantProperties(case.materials.coolant)
    s = channel_hydraulics(case, np.full(N, 580.0), _z(case), prov, mass_flow_kg_s=0.003)
    assert s.regimes[0] is FlowRegime.TRANSITIONAL
    assert any("transitional" in w for w in s.report.warnings)


class _WrongSize:
    name = "wrong"

    def coolant(self, temperature_K: object, pressure_Pa: object) -> CoolantState:
        one = np.ones(3)
        return CoolantState(one, one, one, one)


def test_invalid_inputs(case: RadthermCase) -> None:
    prov = ConstantProperties(case.materials.coolant)
    with pytest.raises(PhysicsRangeError, match="shape"):
        channel_hydraulics(case, np.full(N, 580.0), _z(case, N + 1), prov)
    with pytest.raises(PhysicsRangeError):
        channel_hydraulics(case, np.full(N, -1.0), _z(case), prov)
    with pytest.raises(PhysicsRangeError):
        channel_hydraulics(case, np.full(N, 580.0), _z(case), prov, mass_flow_kg_s=0.0)
    with pytest.raises(PhysicsRangeError, match="returned 3 states"):
        channel_hydraulics(case, np.full(N, 580.0), _z(case), _WrongSize())
