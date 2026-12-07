import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy.optimize import brentq

from radtherm.config.operating import LocalLosses
from radtherm.physics.pressure_drop import (
    colebrook,
    darcy_friction_factor,
    haaland,
    pressure_drop,
    spacer_grid_positions,
)
from radtherm.utils.exceptions import ConvergenceError, PhysicsRangeError

D_H = 1.177784317e-2
EPS_REL = 1.5e-6 / D_H
RE_REF = 4.467507174e5
RHO = 726.0
U = 4.702246374164947
L = 3.66
G = 9.80665
P_SYS = 15.5e6


def colebrook_brentq(re: float, rel: float) -> float:
    """Independent Colebrook root by bracketing on x = 1/√f."""

    def g(x: float) -> float:
        return x + 2.0 * math.log10(rel / 3.7 + 2.51 * x / re)

    x = brentq(g, 0.5, 100.0, xtol=1e-15, rtol=1e-15)
    return 1.0 / (x * x)


def test_reference_friction() -> None:
    f, report = darcy_friction_factor(RE_REF, EPS_REL)
    assert f[0] == pytest.approx(colebrook_brentq(RE_REF, EPS_REL), rel=1e-10)
    assert f[0] == pytest.approx(0.014911506, rel=1e-6)
    assert float(haaland(RE_REF, EPS_REL)) == pytest.approx(0.014740866, rel=1e-6)
    assert report.warnings == ()
    assert any("Colebrook" in c for c in report.correlations)


@settings(max_examples=200)
@given(re=st.floats(4.0e3, 1.0e8), rel=st.floats(0.0, 0.05))
def test_colebrook_vs_brentq(re: float, rel: float) -> None:
    assert float(colebrook(re, rel)) == pytest.approx(colebrook_brentq(re, rel), rel=1e-10)


@pytest.mark.parametrize("re", [4.0e3, 1.0e4, 1.0e5, 1.0e6, 1.0e7, 1.0e8])
@pytest.mark.parametrize("rel", [0.0, 1e-4, 1e-3, 1e-2])
def test_haaland_close_to_colebrook(re: float, rel: float) -> None:
    c = float(colebrook(re, rel))
    assert abs(float(haaland(re, rel)) - c) / c < 0.02


def test_colebrook_nonconvergence() -> None:
    with pytest.raises(ConvergenceError) as info:
        colebrook(RE_REF, EPS_REL, max_iter=1)
    assert info.value.iterations == 1
    assert info.value.residual > info.value.tolerance


def test_laminar_and_warnings() -> None:
    f, rep = darcy_friction_factor(1000.0, EPS_REL)
    assert f[0] == pytest.approx(0.064, rel=1e-14)
    assert any("64/Re" in c for c in rep.correlations)
    _, hi = darcy_friction_factor(2e8, EPS_REL)
    assert any("above the Colebrook range" in w for w in hi.warnings)
    with pytest.raises(PhysicsRangeError):
        darcy_friction_factor(1e5, -1e-3)


def _uniform(n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    z = np.linspace(0.0, L, n + 1)
    f = float(colebrook(RE_REF, EPS_REL))
    return z, np.full(n, RHO), np.full(n, U), np.full(n, f)


def test_reference_pressure_drop() -> None:
    z, rho, u, f = _uniform(50)
    drop, p = pressure_drop(z, rho, u, f, D_H, LocalLosses(), P_SYS)
    dyn = 0.5 * RHO * U * U
    assert dyn == pytest.approx(8026.336910, rel=1e-8)
    assert drop.friction_Pa == pytest.approx(f[0] * L / D_H * dyn, rel=1e-12)
    assert drop.friction_Pa == pytest.approx(37192.4000, rel=1e-6)
    assert drop.local_Pa == pytest.approx(1.5 * dyn, rel=1e-12)
    assert drop.local_Pa == pytest.approx(12039.5054, rel=1e-6)
    assert drop.elevation_Pa == pytest.approx(RHO * G * L, rel=1e-12)
    assert drop.elevation_Pa == pytest.approx(26057.8381, rel=1e-6)
    assert drop.total_Pa == pytest.approx(75289.7435, rel=1e-6)
    assert p.shape == (51,)
    assert p[0] == pytest.approx(P_SYS - 0.5 * dyn, rel=1e-15)
    assert np.all(np.diff(p) < 0.0)
    assert not p.flags.writeable


@pytest.mark.parametrize("n", [1, 7, 50, 333])
def test_uniform_vs_cellwise_dp(n: int) -> None:
    z, rho, u, f = _uniform(n)
    drop, _ = pressure_drop(z, rho, u, f, D_H, LocalLosses(), P_SYS)
    assert drop.friction_Pa == pytest.approx(f[0] * L / D_H * 0.5 * RHO * U * U, rel=1e-12)


def test_spacer_grids_even() -> None:
    z, rho, u, f = _uniform(40)
    base, p0 = pressure_drop(z, rho, u, f, D_H, LocalLosses(), P_SYS)
    losses = LocalLosses(spacer_grid_loss_coefficient=0.7, spacer_grid_count=6)
    drop, p = pressure_drop(z, rho, u, f, D_H, losses, P_SYS)
    dyn = 0.5 * RHO * U * U
    assert drop.local_Pa - base.local_Pa == pytest.approx(6 * 0.7 * dyn, rel=1e-12)
    pos = spacer_grid_positions(losses, L)
    assert pos == pytest.approx([(i + 0.5) * L / 6 for i in range(6)], rel=1e-15)
    # the first grid at L/12 = 0.305 m lies in cell 3 (faces every 0.0915 m)
    jump = (p0 - p)[1:] - (p0 - p)[:-1]
    assert np.count_nonzero(jump > 1.0) == 6
    assert jump[3] == pytest.approx(0.7 * dyn, rel=1e-9)


def test_spacer_grids_explicit_positions() -> None:
    z, rho, u, f = _uniform(10)
    dyn = 0.5 * RHO * U * U
    rho2 = rho.copy()
    rho2[9] = 2.0 * RHO
    losses = LocalLosses(
        spacer_grid_loss_coefficient=1.0,
        spacer_grid_count=2,
        spacer_grid_positions_m=(0.0, L),
    )
    drop, _ = pressure_drop(z, rho2, u, f, D_H, losses, P_SYS)
    base, _ = pressure_drop(z, rho2, u, f, D_H, LocalLosses(), P_SYS)
    # grid at z = 0 uses cell 0 (ρ), grid at z = L uses the last cell (2ρ)
    assert drop.local_Pa - base.local_Pa == pytest.approx(dyn + 2.0 * dyn, rel=1e-12)
    outside = LocalLosses(
        spacer_grid_loss_coefficient=1.0, spacer_grid_count=1, spacer_grid_positions_m=(5.0,)
    )
    with pytest.raises(PhysicsRangeError, match="outside"):
        pressure_drop(z, rho, u, f, D_H, outside, P_SYS)


def test_pressure_drop_invalid_inputs() -> None:
    z, rho, u, f = _uniform(5)
    with pytest.raises(PhysicsRangeError, match="ascending"):
        pressure_drop(z[::-1], rho, u, f, D_H, LocalLosses(), P_SYS)
    with pytest.raises(PhysicsRangeError, match="shape"):
        pressure_drop(z, rho[:-1], u, f, D_H, LocalLosses(), P_SYS)
    with pytest.raises(PhysicsRangeError):
        pressure_drop(z, rho, -u, f, D_H, LocalLosses(), P_SYS)
    with pytest.raises(PhysicsRangeError, match="exceeds"):
        pressure_drop(z, rho, u, f, D_H, LocalLosses(), 1.0e4)
