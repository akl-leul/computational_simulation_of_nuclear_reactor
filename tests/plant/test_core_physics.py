"""Kinetics, reactivity, decay heat and core thermal components (hand calculations)."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from radtherm.plant.config import PCM, load_plant_config
from radtherm.plant.core_thermal import CoreThermal, core_outlet_K
from radtherm.plant.decay_heat import decay_heat_step, fit_decay_groups, way_wigner
from radtherm.plant.kinetics import (
    equilibrium_precursors,
    inhour_omega_per_s,
    kinetics_step,
    one_group_solution,
    prompt_jump_ratio,
)
from radtherm.plant.reactivity import bank_worth_fraction, reactivity, rod_reactivity
from radtherm.utils.exceptions import PlantRangeError

CFG = load_plant_config()
BETA_I, LAM_I = CFG.kinetics.active()
LAMBDA = CFG.kinetics.generation_time_s
BETA = CFG.kinetics.beta


# ---------------------------------------------------------------- kinetics
def test_equilibrium_is_a_fixed_point_of_the_step() -> None:
    c0 = equilibrium_precursors(1.0, BETA_I, LAM_I, LAMBDA)
    n, c = kinetics_step(1.0, c0, 0.0, 0.02, BETA_I, LAM_I, LAMBDA)
    assert n == pytest.approx(1.0, abs=1e-14)
    np.testing.assert_allclose(c, c0, rtol=1e-14)


def test_step_solves_the_implicit_equations() -> None:
    c0 = equilibrium_precursors(1.0, BETA_I, LAM_I, LAMBDA)
    rho, dt = 80 * PCM, 0.02
    n1, c1 = kinetics_step(1.0, c0, rho, dt, BETA_I, LAM_I, LAMBDA)
    b, lam = np.asarray(BETA_I), np.asarray(LAM_I)
    # residuals of the backward-Euler equations
    r_n = (n1 - 1.0) / dt - ((rho - BETA) / LAMBDA * n1 + float(np.sum(lam * c1)))
    r_c = (c1 - c0) / dt - (b / LAMBDA * n1 - lam * c1)
    assert abs(r_n) < 1e-9 * n1 / LAMBDA
    np.testing.assert_allclose(r_c, 0.0, atol=1e-9 * float(np.max(np.abs(c1))))


@settings(max_examples=60, deadline=None)
@given(rho_dollars=st.floats(-10.0, 0.0), dt=st.floats(1e-4, 10.0))
def test_step_keeps_power_positive_for_any_step_when_subcritical(
    rho_dollars: float, dt: float
) -> None:
    c0 = equilibrium_precursors(1.0, BETA_I, LAM_I, LAMBDA)
    n1, c1 = kinetics_step(1.0, c0, rho_dollars * BETA, dt, BETA_I, LAM_I, LAMBDA)
    assert n1 > 0.0 and np.all(c1 > 0.0)


@settings(max_examples=60, deadline=None)
@given(rho_dollars=st.floats(0.0, 0.95), steps=st.integers(1, 50))
def test_step_keeps_power_positive_at_the_runtime_step(rho_dollars: float, steps: int) -> None:
    """Growing modes need ω Δt < 1 (backward Euler); at Δt = 20 ms this holds up to 0.95 $."""
    dt = CFG.runtime.time_step_s
    w = inhour_omega_per_s(max(rho_dollars, 1e-6) * BETA, BETA_I, LAM_I, LAMBDA)
    assert w * dt < 1.0
    n, c = 1.0, equilibrium_precursors(1.0, BETA_I, LAM_I, LAMBDA)
    for _ in range(steps):
        n, c = kinetics_step(n, c, rho_dollars * BETA, dt, BETA_I, LAM_I, LAMBDA)
    assert n > 0.0 and np.all(c > 0.0)


def test_too_long_a_step_for_a_fast_transient_is_rejected_not_wrong() -> None:
    c0 = equilibrium_precursors(1.0, BETA_I, LAM_I, LAMBDA)
    with pytest.raises(PlantRangeError, match="negative"):
        kinetics_step(1.0, c0, 0.875 * BETA, 1.0, BETA_I, LAM_I, LAMBDA)


def test_prompt_critical_is_rejected() -> None:
    c0 = equilibrium_precursors(1.0, BETA_I, LAM_I, LAMBDA)
    with pytest.raises(PlantRangeError, match="prompt critical"):
        kinetics_step(1.0, c0, BETA, 0.02, BETA_I, LAM_I, LAMBDA)


def test_negative_power_is_rejected() -> None:
    with pytest.raises(PlantRangeError, match="negative"):
        kinetics_step(1.0, -1e9 * np.ones(6), 0.0, 0.02, BETA_I, LAM_I, LAMBDA)


def test_one_group_solution_limits() -> None:
    lam = CFG.kinetics.one_group_lambda_per_s
    rho = 100 * PCM
    assert one_group_solution(0.0, rho, BETA, lam, LAMBDA) == pytest.approx(1.0)
    t = np.array([0.0, 1.0])
    out = one_group_solution(t, rho, BETA, lam, LAMBDA)
    assert isinstance(out, np.ndarray) and out[1] > prompt_jump_ratio(rho, BETA)


def test_inhour_roots() -> None:
    w = inhour_omega_per_s(100 * PCM, BETA_I, LAM_I, LAMBDA)
    assert w > 0.0
    lhs = w * LAMBDA + sum(b * w / (w + lam) for b, lam in zip(BETA_I, LAM_I, strict=True))
    assert lhs == pytest.approx(100 * PCM, rel=1e-10)
    w_neg = inhour_omega_per_s(-500 * PCM, BETA_I, LAM_I, LAMBDA)
    assert -min(LAM_I) < w_neg < 0.0
    with pytest.raises(PlantRangeError):
        inhour_omega_per_s(0.0, BETA_I, LAM_I, LAMBDA)
    with pytest.raises(PlantRangeError):
        inhour_omega_per_s(BETA, BETA_I, LAM_I, LAMBDA)
    big = inhour_omega_per_s(0.9 * BETA, BETA_I, LAM_I, LAMBDA)  # bracket must grow
    assert big > 1.0


# ---------------------------------------------------------------- reactivity
def test_s_curve() -> None:
    assert bank_worth_fraction(0.0) == 0.0
    assert bank_worth_fraction(1.0) == pytest.approx(1.0)
    assert bank_worth_fraction(0.5) == pytest.approx(0.5)
    assert bank_worth_fraction(-1.0) == 0.0 and bank_worth_fraction(2.0) == pytest.approx(1.0)
    xs = np.linspace(0.0, 1.0, 101)
    vals = [bank_worth_fraction(float(x)) for x in xs]
    assert all(b >= a for a, b in itertools.pairwise(vals))  # monotonic
    for x in (0.1, 0.25, 0.4):  # point symmetry about (0.5, 0.5)
        assert bank_worth_fraction(x) + bank_worth_fraction(1.0 - x) == pytest.approx(1.0)


def test_rod_reactivity_from_reference() -> None:
    banks = CFG.rod_banks
    ref = [b.initial_insertion for b in banks]
    assert rod_reactivity(banks, ref) == 0.0
    full = rod_reactivity(banks, [1.0] * len(banks))
    expected = -sum(b.worth_pcm * (1.0 - bank_worth_fraction(b.initial_insertion)) for b in banks)
    assert full == pytest.approx(expected * PCM)
    r = reactivity(banks, ref, CFG.feedback, 910.0, 900.0, 580.0, 581.0, external=5 * PCM)
    assert r.doppler == pytest.approx(-2.5 * 10 * PCM)
    assert r.moderator == pytest.approx(-20.0 * -1.0 * PCM)
    assert r.total == pytest.approx(r.rods + r.doppler + r.moderator + 5 * PCM)


# ---------------------------------------------------------------- decay heat
def test_way_wigner_forms() -> None:
    assert way_wigner(1.0, 0.0622, 0.2) == pytest.approx(0.0622)
    assert way_wigner(100.0, 0.0622, 0.2, operating_s=1e9) == pytest.approx(
        0.0622 * (100.0**-0.2 - (100.0 + 1e9) ** -0.2)
    )
    out = way_wigner(np.array([1.0, 32.0]), 0.0622, 0.2)
    assert isinstance(out, np.ndarray)
    assert out[1] == pytest.approx(0.0622 / 2.0)


def test_decay_fit_quality_and_cache() -> None:
    groups = fit_decay_groups(CFG.decay_heat)
    assert groups is fit_decay_groups(CFG.decay_heat)
    assert groups.max_relative_fit_error < 0.01
    assert np.all(groups.amplitudes >= 0.0)
    assert 0.05 < groups.total < 0.1  # equilibrium decay-heat share of full power
    assert groups.after_shutdown(0.0) == pytest.approx(groups.total)


def test_decay_step_equilibrium_and_shutdown() -> None:
    groups = fit_decay_groups(CFG.decay_heat)
    d = groups.amplitudes.copy()
    np.testing.assert_allclose(decay_heat_step(d, 1.0, groups, 0.02), d, rtol=1e-14)
    d1 = decay_heat_step(d, 0.0, groups, 0.5)
    np.testing.assert_allclose(d1, d / (1.0 + 0.5 * groups.lambdas_per_s))


# ---------------------------------------------------------------- core thermal
def test_core_thermal_equilibrium_and_2x2_solution() -> None:
    th = CoreThermal.from_config(CFG)
    t_in, w, p = CFG.cold_leg_temperature_K, CFG.core_flow_kg_s, CFG.core.thermal_power_W
    t_m0 = 0.5 * (t_in + CFG.core_outlet_temperature_K())
    t_f0 = CFG.core_thermal.average_fuel_temperature_full_power_K
    tf, tm = th.step(t_f0, t_m0, p, w, t_in, 0.02)
    assert tf == pytest.approx(t_f0, abs=1e-9) and tm == pytest.approx(t_m0, abs=1e-9)
    assert core_outlet_K(t_m0, t_in) == pytest.approx(CFG.core_outlet_temperature_K())
    # against numpy for an arbitrary state
    dt, tf0, tm0, p2 = 0.5, 950.0, 590.0, 2.0e9
    g, h = 1.0 / th.resistance_K_W, 2.0 * w * th.specific_heat_J_kgK
    a = np.array(
        [[th.fuel_capacity_J_K / dt + g, -g], [-g, th.moderator_capacity_J_K / dt + g + h]]
    )
    b = np.array(
        [th.fuel_capacity_J_K / dt * tf0 + p2, th.moderator_capacity_J_K / dt * tm0 + h * t_in]
    )
    np.testing.assert_allclose(
        th.step(tf0, tm0, p2, w, t_in, dt), np.linalg.solve(a, b), rtol=1e-13
    )
    with pytest.raises(PlantRangeError, match="flow"):
        th.step(tf0, tm0, p2, 0.0, t_in, dt)


def test_fuel_time_constant_is_physical() -> None:
    tau = CFG.fuel_heat_capacity_J_K * CFG.fuel_to_moderator_resistance_K_W
    assert 1.0 < tau < 10.0, f"τ_f = {tau:.2f} s"
    assert math.isfinite(CFG.moderator_heat_capacity_J_K)
