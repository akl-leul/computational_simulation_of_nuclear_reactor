"""Phase 05 artifacts: steady axial profiles, convergence history and a summary table.

Usage:  python scripts/phase05_steady_profiles.py [--out artifacts/phase-05]
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from radtherm.config import RadthermCase, load_preset
from radtherm.config.loader import parse_case
from radtherm.solver.steady import solve_steady
from radtherm.utils.units import ZERO_CELSIUS_K
from radtherm.validation.analytical import coolant_temperature_sine_K
from radtherm.validation.conservation import steady_energy_balance

ORDER_MESHES = (25, 50, 100, 200)


def _with_mesh(case: RadthermCase, n_axial: int) -> RadthermCase:
    data = case.model_dump(mode="json", round_trip=True, exclude_none=True)
    data["numerics"]["n_axial"] = n_axial
    return parse_case(data)


def _analytical(case: RadthermCase, z: np.ndarray) -> np.ndarray:
    op = case.operating
    return coolant_temperature_sine_K(
        z,
        op.inlet_temperature_K,
        op.linear_heat_rate_avg_W_m,
        case.geometry.heated_length_m,
        op.mass_flow_kg_s,
        case.materials.coolant.specific_heat_J_kgK,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("artifacts/phase-05"))
    out: Path = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)

    case = load_preset("pwr_reference")
    res = solve_steady(case, run_id="phase05-artifact")
    z, f = res.mesh.z_m, res.field
    c = ZERO_CELSIUS_K

    fig, ax = plt.subplots(figsize=(8, 5.5))
    for arr, label in (
        (f.T_fuel_K[:, 0], "fuel centreline"),
        (f.T_fuel_K[:, -1], "fuel surface"),
        (f.T_clad_K[:, 0], "cladding inner"),
        (f.T_wall_K, "cladding wall"),
        (f.T_bulk_K, "coolant bulk (cells)"),
    ):
        ax.plot(z, arr - c, label=label)
    zf = res.mesh.z_faces_m
    ax.plot(zf, _analytical(case, zf) - c, "k--", lw=1, label="coolant analytical (V3)")
    ax.axhline(res.saturation_temperature_K - c, color="grey", ls=":", label="T_sat (15.5 MPa)")
    ax.set_xlabel("z (m)")
    ax.set_ylabel("temperature (°C)")
    ax.set_title("RADTHERM steady state — pwr_reference (numerical verification only)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "steady_axial_profiles.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 4))
    it = np.arange(1, res.convergence.iterations + 1)
    ax.semilogy(it, res.convergence.residuals_K, "o-")
    ax.axhline(case.numerics.picard_tolerance_K, color="grey", ls=":", label="tolerance")
    ax.set_xlabel("Picard iteration")
    ax.set_ylabel("max |ΔT| (K)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out / "convergence_history.png", dpi=150)
    plt.close(fig)

    exact_faces = _analytical(case, zf)
    rise = exact_faces[-1] - exact_faces[0]
    v3_faces = float(np.max(np.abs(res.T_bulk_faces_K - exact_faces)) / rise)
    cell_err = np.abs(f.T_bulk_K - _analytical(case, z))
    errors = []
    for n in ORDER_MESHES:
        r = solve_steady(_with_mesh(case, n))
        errors.append(float(np.max(np.abs(r.field.T_bulk_K - _analytical(r.case, r.mesh.z_m)))))
    s = res.summary
    lines = [
        "# Phase 05 — steady state, pwr_reference (constant properties)",
        "",
        "| Quantity | Value |",
        "|---|---|",
        f"| Iterations / final residual | {res.convergence.iterations} / "
        f"{res.convergence.residuals_K[-1]:.2e} K |",
        f"| Q_gen | {s.power_W:.3f} W |",
        f"| T_in / T_out | {s.inlet_temperature_K:.4f} / {s.outlet_temperature_K:.4f} K |",
        f"| Max / avg fuel T | {s.max_fuel_temperature_K:.2f} / {s.avg_fuel_temperature_K:.2f} K |",
        f"| Max clad T / max wall T | {s.max_clad_temperature_K:.2f} / "
        f"{float(f.T_wall_K.max()):.2f} K |",
        f"| T_sat | {res.saturation_temperature_K:.2f} K |",
        f"| ΔP total | {s.pressure_drop_total_Pa:.2f} Pa |",
        f"| Energy-balance error (V4) | {steady_energy_balance(res).relative_error:.2e} |",
        f"| V3 faces, max error / rise | {v3_faces:.2e} |",
        f"| V3 cells, max rel. error in K | {float(np.max(cell_err / _analytical(case, z))):.2e} |",
        f"| V3 cells, max error / rise | {float(cell_err.max()) / rise:.2e} |",
        "",
        "Axial order of the donor-cell bulk temperature at the cell centres:",
        "",
        "| N_z | max abs error (K) | observed order |",
        "|---|---|---|",
    ]
    for i, (n, e) in enumerate(zip(ORDER_MESHES, errors, strict=True)):
        order = "—" if i == 0 else f"{math.log2(errors[i - 1] / e):.3f}"
        lines.append(f"| {n} | {e:.4e} | {order} |")
    lines += ["", f"Warnings: {'; '.join(s.warnings) or 'none'}", ""]
    (out / "steady_summary.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote artifacts to {out}")


if __name__ == "__main__":
    main()
