"""Shape factors of the visual velocity profile (master prompt §4B.1)."""

import numpy as np
import pytest
from scipy.integrate import quad

from radtherm.config import load_preset
from radtherm.visualization.flow.velocity_profile import (
    box_radius,
    profile_constants,
    profile_factor,
    uses_power_law,
    wall_coordinate,
)

GEOM = load_preset("pwr_reference").geometry
R_CO = GEOM.clad_outer_radius_m
PITCH = GEOM.rod_pitch_m
GRID = 1601


def _area_mean(power_law: bool) -> float:
    """Mean of φ over the subchannel (square minus rod) on a fine midpoint grid."""
    half = PITCH / 2.0
    edges = np.linspace(-half, half, GRID + 1)
    c = 0.5 * (edges[1:] + edges[:-1])
    x, y = np.meshgrid(c, c)
    r = np.hypot(x, y)
    fluid = r > R_CO
    theta = np.mod(np.arctan2(y, x), 2 * np.pi)
    eta = wall_coordinate(r[fluid], theta[fluid], R_CO, PITCH)
    k = profile_constants(R_CO, PITCH)
    phi = profile_factor(eta, np.full(eta.size, power_law), k)
    return float(phi.mean())


def _area_mean_quad(power_law: bool) -> float:
    """Mean of φ over the subchannel by adaptive quadrature in (η, θ) over one octant."""
    k = profile_constants(R_CO, PITCH)

    def phi(eta: float) -> float:
        return float(profile_factor(np.array([eta]), np.array([power_law]), k)[0])

    def ring(theta: float) -> float:
        rb = float(box_radius(theta, PITCH))
        span = rb - R_CO

        # dA = r dr dθ with r = r_co + η (r_b − r_co), dr = (r_b − r_co) dη
        def integrand(eta: float) -> float:
            return phi(eta) * (R_CO + eta * span) * span

        return float(quad(integrand, 0.0, 1.0, epsabs=0, epsrel=1e-12)[0])

    octant = quad(ring, 0.0, np.pi / 4, epsabs=0, epsrel=1e-12)[0]
    area_octant = (PITCH**2 - np.pi * R_CO**2) / 8.0
    return octant / area_octant


@pytest.mark.parametrize("power_law", [True, False])
def test_profile_normalisation(power_law: bool) -> None:
    assert _area_mean_quad(power_law) == pytest.approx(1.0, abs=1e-6)
    # independent cross-check on a Cartesian grid (its own discretisation error ~1e-5)
    assert _area_mean(power_law) == pytest.approx(1.0, abs=1e-4)


def test_profile_wall_and_maximum() -> None:
    k = profile_constants(R_CO, PITCH)
    eta = np.linspace(0.0, 1.0, 101)
    for power_law in (True, False):
        phi = profile_factor(eta, np.full(eta.size, power_law), k)
        assert phi[0] == 0.0
        assert np.argmax(phi) == eta.size - 1
        assert np.all(np.diff(phi) >= 0.0)


def test_profile_constants_reference_values() -> None:
    k = profile_constants(R_CO, PITCH)
    assert k.power_law == pytest.approx(1.12692, rel=1e-5)
    assert k.parabola == pytest.approx(1.42446, rel=1e-5)


def test_profile_constants_reject_bad_geometry() -> None:
    with pytest.raises(ValueError):
        profile_constants(PITCH, PITCH)
    with pytest.raises(ValueError):
        profile_constants(0.0, PITCH)


def test_profile_regime() -> None:
    assert uses_power_law("turbulent")
    assert uses_power_law("transitional")
    assert not uses_power_law("laminar")
    k = profile_constants(R_CO, PITCH)
    eta = np.array([0.5, 0.5])
    phi = profile_factor(eta, np.array([True, False]), k)
    assert phi[0] == pytest.approx(k.power_law * 0.5 ** (1 / 7), rel=1e-12)
    assert phi[1] == pytest.approx(k.parabola * (2 * 0.5 - 0.25), rel=1e-12)


def test_box_radius_and_wall_coordinate() -> None:
    assert box_radius(0.0, PITCH) == pytest.approx(PITCH / 2)
    assert box_radius(np.pi / 4, PITCH) == pytest.approx(PITCH / np.sqrt(2))
    assert wall_coordinate(R_CO, 0.3, R_CO, PITCH) == 0.0
    assert wall_coordinate(PITCH / 2, 0.0, R_CO, PITCH) == pytest.approx(1.0)
    assert wall_coordinate(10 * PITCH, 0.0, R_CO, PITCH) == 1.0  # clipped
