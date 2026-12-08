"""Generate docs/plant/verification_report.md: plant-model numerical verification PV1–PV10.

Usage::

    python scripts/generate_plant_verification_report.py [--out PATH]

Each check repeats the computation of its test in ``tests/plant/verification/`` (same inputs,
same thresholds, PLAN §4.7) and reports the measured error instead of only pass / fail. Exit
code 0 if every check passes, 1 otherwise (the report is written in both cases, failed rows
marked ❌). This is numerical verification of the model against analytic solutions, its own
balances and the v1 solver. It is not experimental validation.
"""

from __future__ import annotations

import argparse
import itertools
import logging
import math
import platform
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

from radtherm.plant.commands import (
    ReactorTrip,
    SetExternalReactivity,
    SetPressurizerHeaters,
    StopRCP,
    TurbineTrip,
)
from radtherm.plant.config import PCM, load_plant_config
from radtherm.plant.decay_heat import decay_heat_step, fit_decay_groups, way_wigner
from radtherm.plant.hot_channel import BoundarySample, HotChannelAdapter
from radtherm.plant.kinetics import (
    equilibrium_precursors,
    inhour_omega_per_s,
    kinetics_step,
    one_group_solution,
    prompt_jump_ratio,
)
from radtherm.plant.model import PlantModel
from radtherm.plant.rcs import coastdown_flow
from radtherm.plant.scenarios import ScenarioResult, load_scenario, run_scenario
from radtherm.plant.water import t_sat_K
from radtherm.solver.steady import SteadySolver
from radtherm.version import __version__

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "docs" / "plant" / "verification_report.md"

CFG = load_plant_config()
K = CFG.kinetics
BETA, LAMBDA, LAM1 = K.beta, K.generation_time_s, K.one_group_lambda_per_s
DT = CFG.runtime.time_step_s
TOL_BALANCE = 0.005
TOL_1PCT = 0.01
TOL_PERIOD = 0.02
TOL_DRIFT = 1e-3
TOL_ROD_K = 0.1
ORDER_BAND = (1.8, 2.2)
POWER_AFTER_TRIP = 0.10
TRIP_WINDOW_S = 5.0


@dataclass(frozen=True)
class Row:
    """One line of the report."""

    pv: str
    check: str
    expected: str
    got: str
    passed: bool


def _model(**kwargs: bool) -> PlantModel:
    return PlantModel(CFG, **kwargs)


def pv1() -> list[Row]:
    model = _model()
    rows = []
    for f in (1.0, 0.75, 0.5):
        s = model.initial_state(f)
        for _ in range(round(60.0 / DT)):
            s = model.step(s, DT)
        sec = s.secondary
        core = s.thermal_power_W
        sg = sum(s.rcs.sg_heat_W)
        h = [
            model.secondary.steam_enthalpy_above_feed_J_kg(t_sat_K(p))
            for p in sec.steam_pressure_Pa
        ]
        dumped = sum(m * hk for m, hk in zip(sec.dump_flow_kg_s, h, strict=True))
        errs = [
            abs(core / (f * CFG.core.thermal_power_W) - 1.0),
            abs(sg / core - 1.0),
            abs((sec.turbine_input_W + dumped) / sg - 1.0),
            abs(sec.electric_W / (CFG.turbine.efficiency * sec.turbine_input_W) - 1.0),
            abs(sec.condenser_W / (core - sec.electric_W) - 1.0),
        ]
        worst = max(errs)
        rows.append(
            Row(
                "PV1",
                f"heat balance at {f:.0%} (core, Σ SG, turbine + dump, P_e = η P_in, condenser)",
                "< 0.5 %",
                f"max {worst:.2e} rel",
                worst < TOL_BALANCE,
            )
        )
    return rows


def pv2() -> list[Row]:
    rows = []
    for rho_dollars in (0.1, 0.3, 0.5):
        rho = rho_dollars * BETA
        n, c = 1.0, equilibrium_precursors(1.0, (BETA,), (LAM1,), LAMBDA)
        steps = 10
        for _ in range(steps):
            n, c = kinetics_step(n, c, rho, DT, (BETA,), (LAM1,), LAMBDA)
        t = steps * DT
        exact = float(one_group_solution(t, rho, BETA, LAM1, LAMBDA))
        omega = inhour_omega_per_s(rho, (BETA,), (LAM1,), LAMBDA)
        jump = prompt_jump_ratio(rho, BETA) * math.exp(omega * t)
        err = max(abs(n / exact - 1.0), abs(n / jump - 1.0))
        rows.append(
            Row(
                "PV2",
                f"prompt jump, one group, ρ = {rho_dollars} $ (vs exact and β/(β−ρ) e^ωt)",
                "< 1 %",
                f"{err:.2%}",
                err < TOL_1PCT,
            )
        )
    return rows


def pv3() -> list[Row]:
    beta_i, lambda_i = K.active()
    rows = []
    for pcm in (100.0, 200.0):
        rho = pcm * PCM
        n, c = 1.0, equilibrium_precursors(1.0, beta_i, lambda_i, LAMBDA)
        t1, t2 = 120.0, 240.0
        values: dict[float, float] = {}
        for i in range(1, round(t2 / DT) + 1):
            n, c = kinetics_step(n, c, rho, DT, beta_i, lambda_i, LAMBDA)
            for t in (t1, t2):
                if i == round(t / DT):
                    values[t] = n
        period = (t2 - t1) / math.log(values[t2] / values[t1])
        expected = 1.0 / inhour_omega_per_s(rho, beta_i, lambda_i, LAMBDA)
        err = abs(period / expected - 1.0)
        rows.append(
            Row(
                "PV3",
                f"stable period, six groups, +{pcm:.0f} pcm: {period:.2f} s vs inhour "
                f"{expected:.2f} s",
                "< 2 %",
                f"{err:.2%}",
                err < TOL_PERIOD,
            )
        )
    return rows


def pv4() -> list[Row]:
    model = _model()
    s0 = model.initial_state()
    s = s0
    for _ in range(round(3600.0 / DT)):
        s = model.step(s, DT)
    dp = abs(s.power_fraction - 1.0)
    dtf = abs(s.fuel_K - s0.fuel_K) / s0.fuel_K
    worst = max(dp, dtf)
    return [
        Row(
            "PV4",
            "ρ = 0 for 1 h of plant time (power and fuel temperature drift)",
            "< 0.1 %",
            f"power {dp:.1e}, T_f {dtf:.1e} rel",
            worst < TOL_DRIFT,
        )
    ]


def pv5() -> list[Row]:
    dh = CFG.decay_heat
    groups = fit_decay_groups(dh)
    d = groups.amplitudes.copy()
    checks = np.geomspace(10.0, 3600.0, 12)
    worst, t, i = 0.0, 0.0, 0
    while i < len(checks):
        d = decay_heat_step(d, 0.0, groups, DT)
        t += DT
        if t >= checks[i] - 1e-9:
            ref = float(way_wigner(t, dh.coefficient, dh.exponent))
            worst = max(worst, abs(float(d.sum()) / ref - 1.0))
            i += 1
    return [
        Row(
            "PV5",
            f"decay-heat groups ({len(groups.amplitudes)}) vs Way–Wigner, 10 s – 1 h",
            "< 1 %",
            f"max {worst:.2%}",
            worst < TOL_1PCT,
        )
    ]


def pv6() -> list[Row]:
    model = _model()
    s = model.apply(model.initial_state(), StopRCP(1))
    times, flows = [], []
    for i in range(1, round(60.0 / DT) + 1):
        s = model.step(s, DT)
        if i % 50 == 0:
            times.append(s.time_s)
            flows.append(s.rcs.loop_flow_kg_s[0])
    ref = coastdown_flow(np.asarray(times), CFG.loop_flow_kg_s, CFG.pumps.coastdown_time_constant_s)
    err = float(np.max(np.abs(np.asarray(flows) / ref - 1.0)))
    return [
        Row(
            "PV6",
            "pump coastdown vs W₀/(1 + t/τ), 0–60 s",
            "< 1 %",
            f"max {err:.2%}",
            err < TOL_1PCT,
        )
    ]


def pv7() -> list[Row]:
    model = _model(protection=False)
    out = []
    steps = (0.04, 0.02, 0.01, 0.005)
    for dt in steps:
        s = model.apply(model.initial_state(), SetExternalReactivity(100.0))
        for _ in range(round(10.0 / dt)):
            s = model.step(s, dt)
        out.append((s.power_fraction, s.fuel_K))
    rows = []
    for j, name in ((0, "power"), (1, "fuel temperature")):
        diffs = [abs(out[i][j] - out[i + 1][j]) for i in range(3)]
        ratios = [a / b for a, b in itertools.pairwise(diffs)]
        ok = all(ORDER_BAND[0] < r < ORDER_BAND[1] for r in ratios)
        rows.append(
            Row(
                "PV7",
                f"Δt = 40/20/10/5 ms, +100 pcm for 10 s: {name} difference ratios",
                "≈ 2 (first order; 1.8–2.2)",
                ", ".join(f"{r:.3f}" for r in ratios),
                ok,
            )
        )
    return rows


def pv8() -> list[Row]:
    adapter = HotChannelAdapter(CFG)
    standalone = SteadySolver().solve(adapter.case)
    d_fuel = float(np.max(np.abs(adapter.field.T_fuel_K - standalone.field.T_fuel_K)))
    d_bulk = float(np.max(np.abs(adapter.field.T_bulk_K - standalone.field.T_bulk_K)))
    samples = [
        BoundarySample(t, 1.0, 1.0, CFG.cold_leg_temperature_K)
        for t in np.linspace(0.0, CFG.hot_channel.chunk_s, 51)
    ]
    status = adapter.advance(samples)
    d_peak = abs(status.peak_fuel_K - float(np.max(standalone.field.T_fuel_K)))
    d_out = abs(status.outlet_K - float(standalone.field.T_bulk_K[-1]))
    worst = max(d_fuel, d_bulk, d_peak, d_out)
    return [
        Row(
            "PV8",
            "hot rod through the adapter at 100 % vs a standalone v1 steady run "
            "(fields, then one chunk at constant power)",
            "< 0.1 K",
            f"max {worst:.2e} K",
            worst < TOL_ROD_K and not status.frozen,
        )
    ]


def _trip_time(result: ScenarioResult) -> float | None:
    for t, cause in zip(result.times_s, result.trip_causes, strict=True):
        if cause:
            return t
    return None


def _value_at(result: ScenarioResult, key: str, t: float) -> float:
    i = min(range(len(result.times_s)), key=lambda j: abs(result.times_s[j] - t))
    return result.trends[key][i]


def pv9() -> list[Row]:
    cache: dict[str, ScenarioResult] = {}

    def res(stem: str) -> ScenarioResult:
        if stem not in cache:
            cache[stem] = run_scenario(load_scenario(stem), CFG)
        return cache[stem]

    rows = []
    for stem in ("05_single_rcp_trip", "07_turbine_trip", "06_all_rcp_trip"):
        r = res(stem)
        t_trip = _trip_time(r)
        p = _value_at(r, "power_fraction", t_trip + TRIP_WINDOW_S) if t_trip is not None else 1.0
        rows.append(
            Row(
                "PV9",
                f"{stem}: power 5 s after the trip",
                "< 10 %",
                f"{p:.1%} (trip at {t_trip:.1f} s)" if t_trip is not None else "no trip",
                t_trip is not None and p < POWER_AFTER_TRIP,
            )
        )
    r = res("05_single_rcp_trip")
    t_trip = _trip_time(r)
    cause = r.trip_causes[r.times_s.index(t_trip)] if t_trip is not None else ""
    rows.append(
        Row(
            "PV9",
            "loss of flow (RCP 1 stops at 10 s): first-out cause and time",
            "low RCS flow, 10–15 s",
            f"{cause}, {t_trip:.1f} s" if t_trip is not None else "no trip",
            cause == "low RCS flow" and t_trip is not None and 10.0 < t_trip < 15.0,
        )
    )
    band = CFG.annunciator.average_temperature_deviation_K
    for stem in ("02_load_follow", "03_power_ramp"):
        err = max(abs(e) for e in res(stem).trends["tavg_error_K"])
        rows.append(
            Row(
                "PV9",
                f"{stem}: max abs(T_avg − program)",
                f"< {band:.1f} K (alarm band)",
                f"{err:.2f} K",
                err < band,
            )
        )
    return rows


def pv10() -> list[Row]:
    model = _model()
    s = model.apply(model.initial_state(), ReactorTrip("PV10"))
    s = model.apply(s, TurbineTrip("PV10"))
    m0 = model.coolant_inventory_kg(s)
    e0 = model.coolant_energy_J(s)
    surge = net = 0.0
    for _ in range(round(120.0 / DT)):
        s1 = model.step(s, DT)
        net += (s1.thermal_power_W - sum(s1.rcs.sg_heat_W)) * DT
        surge += abs(s1.pressurizer.surge_kg_s) * DT
        s = s1
    mass_err = abs(model.coolant_inventory_kg(s) - m0) / surge
    d_e = model.coolant_energy_J(s) - e0
    energy_err = abs(d_e - net) / abs(d_e)
    pz = CFG.pressurizer
    s = model.apply(model.initial_state(), SetPressurizerHeaters(pz.max_heater_W))
    stored = 0.0
    for _ in range(round(60.0 / DT)):
        s1 = model.step(s, DT)
        d_t = t_sat_K(s1.pressurizer.pressure_Pa) - t_sat_K(s.pressurizer.pressure_Pa)
        stored += d_t * s.pressurizer.liquid_mass_kg * pz.liquid_specific_heat_J_kgK
        s = s1
    supplied = (pz.max_heater_W - pz.heat_loss_W) * 60.0
    pz_err = abs(stored / supplied - 1.0)
    return [
        Row(
            "PV10",
            f"trip transient 120 s: coolant mass change / total surge ({surge:.0f} kg)",
            "< 0.5 %",
            f"{mass_err:.2e}",
            surge > 1000.0 and mass_err < TOL_BALANCE,
        ),
        Row(
            "PV10",
            "trip transient 120 s: ΔE vs ∫(P − ΣQ_SG) dt",
            "< 0.5 %",
            f"{energy_err:.2e} rel",
            energy_err < TOL_BALANCE,
        ),
        Row(
            "PV10",
            "pressurizer heaters 60 s: stored vs supplied heat",
            "< 0.5 %",
            f"{pz_err:.2e} rel",
            pz_err < TOL_BALANCE,
        ),
    ]


CHECKS: tuple[tuple[str, Callable[[], list[Row]]], ...] = (
    ("PV1", pv1),
    ("PV2", pv2),
    ("PV3", pv3),
    ("PV4", pv4),
    ("PV5", pv5),
    ("PV6", pv6),
    ("PV7", pv7),
    ("PV8", pv8),
    ("PV9", pv9),
    ("PV10", pv10),
)


def render(rows: Sequence[Row], seconds: dict[str, float]) -> str:
    """The Markdown report."""
    passed = sum(r.passed for r in rows)
    lines = [
        "# RADTHERM v2.0 — Plant model: numerical verification report (PV1–PV10)",
        "",
        "> Generated by `scripts/generate_plant_verification_report.py`; do not edit by hand.",
        "> **Numerical verification** of the simplified, generic educational plant model",
        "> against analytic solutions, its own balances and the v1 fuel-channel solver. This is",
        "> **not experimental validation**, and the model represents no real plant.",
        "",
        f"- RADTHERM {__version__}, Python {platform.python_version()}, {platform.system()}",
        f"- Generated {date.today().isoformat()}; plant config `{CFG.name}`;"
        f" Δt = {DT * 1000:.0f} ms",
        f"- Result: **{passed} / {len(rows)} checks passed**",
        "",
        "Thresholds are those of PLAN §4.7. The same computations run as tests in",
        "`tests/plant/verification/`. Equations: [plant_model.md](plant_model.md).",
        "",
        "| ID | Check | Expected | Got | Pass |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {r.pv} | {r.check} | {r.expected} | {r.got} | {'✅' if r.passed else '❌'} |"
        for r in rows
    ]
    lines += [
        "",
        "Run time per check (s): " + ", ".join(f"{k} {v:.1f}" for k, v in seconds.items()),
    ]
    lines += [
        "",
        "## Notes",
        "",
        "- PV2 and PV3 use the kinetics step alone; PV4–PV10 run the full plant model.",
        "- PV7 runs with protection off, so that a trip instant that depends on Δt does not hide",
        "  the integrator's order. The trips are checked in PV9.",
        "- PV9 runs bundled scenarios (`configs/plant/scenarios/`); its 5 s window starts at the",
        "  first recorded sample with a trip cause (1 s recording interval).",
        "- Reference values marked *illustrative* or *VERIFY* in",
        "  `configs/plant/generic_4loop_pwr.toml` still need the team's check (PLAN §4.1). The",
        "  checks above verify the numerics with those values, not the values themselves.",
        "",
    ]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="report path")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.ERROR)
    rows: list[Row] = []
    seconds: dict[str, float] = {}
    for name, check in CHECKS:
        t0 = time.perf_counter()
        rows += check()
        seconds[name] = time.perf_counter() - t0
        print(f"{name}: {seconds[name]:.1f} s", flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(rows, seconds), encoding="utf-8")
    failed = [r for r in rows if not r.passed]
    print(f"{len(rows) - len(failed)}/{len(rows)} passed -> {args.out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
