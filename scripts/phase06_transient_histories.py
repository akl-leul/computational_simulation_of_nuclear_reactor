"""Phase 06 artifacts: time histories for every scenario, the V7 table and a run summary.

Usage:  python scripts/phase06_transient_histories.py [--out artifacts/phase-06]
"""

from __future__ import annotations

import argparse
import math
import time
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from radtherm.config import RadthermCase, load_preset
from radtherm.config.loader import parse_case
from radtherm.solver.steady import solve_steady
from radtherm.solver.transient import solve_transient
from radtherm.utils.units import ZERO_CELSIUS_K
from radtherm.validation.conservation import transient_energy_balance

SCENARIOS: dict[str, dict[str, Any]] = {
    "power_step": {"kind": "power_step", "time_s": 10.0, "power_factor": 1.1},
    "power_ramp": {
        "kind": "power_ramp",
        "start_time_s": 10.0,
        "end_time_s": 40.0,
        "final_power_factor": 0.7,
    },
    "mass_flow_step": {"kind": "mass_flow_step", "time_s": 10.0, "flow_factor": 0.85},
    "inlet_temperature_step": {
        "kind": "inlet_temperature_step",
        "time_s": 10.0,
        "new_inlet_temperature_K": 570.15,
    },
}
V7_DTS = (0.4, 0.2, 0.1, 0.05, 0.025)


def _variant(case: RadthermCase, **changes: Any) -> RadthermCase:
    data = case.model_dump(mode="json", round_trip=True, exclude_none=True)
    for dotted, value in changes.items():
        *parents, leaf = dotted.split(".")
        node = data
        for key in parents:
            node = node.setdefault(key, {})
        node[leaf] = value
    return parse_case(data)


def _final_steady(case: RadthermCase, kind: str) -> RadthermCase:
    sc = SCENARIOS[kind]
    changes: dict[str, Any] = {"scenario": {"kind": "none"}}
    if kind == "power_step":
        changes["operating.linear_heat_rate_avg_W_m"] = 17.8e3 * sc["power_factor"]
    elif kind == "power_ramp":
        changes["operating.linear_heat_rate_avg_W_m"] = 17.8e3 * sc["final_power_factor"]
    elif kind == "mass_flow_step":
        changes["operating.mass_flow_kg_s"] = 0.30 * sc["flow_factor"]
    else:
        changes["operating.inlet_temperature_K"] = sc["new_inlet_temperature_K"]
    return _variant(case, **changes)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("artifacts/phase-06"))
    out: Path = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    base = load_preset("pwr_reference")
    c0 = ZERO_CELSIUS_K
    lines = [
        "# Phase 06 — transient runs (pwr_reference, Δt = 0.1 s, 100 s, default mesh)",
        "",
        "| Scenario | Runtime (s) | Steps | LU factorizations | Max energy error (solver) "
        "| Max energy error (independent) | Final vs new steady state, max abs(ΔT_fuel) (K) |",
        "|---|---|---|---|---|---|---|",
    ]
    for kind, sc in SCENARIOS.items():
        case = _variant(base, scenario=sc)
        t0 = time.perf_counter()
        res = solve_transient(case, run_id=f"phase06-{kind}")
        runtime = time.perf_counter() - t0
        indep = float(np.max(transient_energy_balance(res)))
        target = solve_steady(_final_steady(base, kind)).field.T_fuel_K
        final_diff = float(np.max(np.abs(res.T_fuel_K[-1] - target)))
        lines.append(
            f"| {kind} | {runtime:.2f} | {res.n_steps} | {res.n_factorizations} | "
            f"{res.summary.energy_balance_rel_error:.2e} | {indep:.2e} | {final_diff:.2e} |"
        )
        fig, axes = plt.subplots(2, 1, figsize=(8, 7), sharex=True)
        t = res.times_s
        axes[0].plot(t, res.T_fuel_K[:, :, 0].max(axis=1) - c0, label="max fuel centreline")
        axes[0].set_ylabel("°C")
        axes[0].legend()
        axes[0].grid(alpha=0.3)
        axes[1].plot(t, res.T_clad_K.max(axis=(1, 2)) - c0, label="max cladding")
        axes[1].plot(t, res.T_bulk_K[:, -1] - c0, label="coolant outlet T_out")
        axes[1].plot(t, res.T_wall_K.max(axis=1) - c0, label="max wall")
        axes[1].axhline(
            res.case.saturation_temperature_K() - c0, color="grey", ls=":", label="T_sat"
        )
        axes[1].set_xlabel("time (s)")
        axes[1].set_ylabel("°C")
        axes[1].legend(fontsize=8)
        axes[1].grid(alpha=0.3)
        fig.suptitle(f"RADTHERM transient — {kind} (numerical verification only)")
        fig.tight_layout()
        fig.savefig(out / f"history_{kind}.png", dpi=150)
        plt.close(fig)
    lines += ["", "Runtime target: < 30 s per 100 s transient at Δt = 0.1 s.", ""]
    (out / "transient_summary.md").write_text("\n".join(lines), encoding="utf-8")

    order_lines = [
        "# Phase 06 — V7 time-step refinement (backward Euler)",
        "",
        "Step at t = 0, values at t = 5 s; order = log2 of successive-difference ratios.",
        "",
    ]
    for kind, sc in (
        ("power_step", {"kind": "power_step", "time_s": 0.0, "power_factor": 1.2}),
        ("mass_flow_step", {"kind": "mass_flow_step", "time_s": 0.0, "flow_factor": 0.8}),
    ):
        vals = []
        for dt in V7_DTS:
            r = solve_transient(
                _variant(
                    base, scenario=sc, **{"numerics.time_step_s": dt, "numerics.end_time_s": 5.0}
                )
            )
            vals.append((float(np.max(r.T_fuel_K[-1, :, 0])), float(r.T_bulk_K[-1, -1])))
        v = np.array(vals)
        d = np.diff(v, axis=0)
        order_lines += [
            f"## {kind}",
            "",
            "| Δt (s) | max T_centre (K) | T_out (K) | order (T_centre) | order (T_out) |",
            "|---|---|---|---|---|",
        ]
        for i, dt in enumerate(V7_DTS):
            o1 = o2 = "—"
            if 1 <= i <= len(V7_DTS) - 2:
                o1 = f"{math.log2(d[i - 1, 0] / d[i, 0]):.3f}"
                o2 = f"{math.log2(d[i - 1, 1] / d[i, 1]):.3f}"
            order_lines.append(f"| {dt} | {v[i, 0]:.6f} | {v[i, 1]:.6f} | {o1} | {o2} |")
        order_lines.append("")
    (out / "time_order.md").write_text("\n".join(order_lines), encoding="utf-8")
    print(f"wrote artifacts to {out}")


if __name__ == "__main__":
    main()
