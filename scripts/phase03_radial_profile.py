"""Phase 03 artifacts: radial temperature profile figure and mesh-convergence table.

Usage:  python scripts/phase03_radial_profile.py [--out artifacts/phase-03]

The convective coefficient is an *illustrative* Dittus-Boelter estimate at reference
conditions (Phase 03 plan §4); the real correlation is implemented in Phase 04.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from radtherm.config import load_preset
from radtherm.solver.radial import solve_radial_steady
from radtherm.solver.spatial_grid import build_radial_grid, make_radial_grid
from radtherm.utils.units import kelvin_to_celsius
from radtherm.validation.analytical import analytical_slice

H_ILLUSTRATIVE = 34472.2
T_BULK = 565.15
Q_LIN = 17.8e3


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("artifacts/phase-03"))
    out: Path = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)

    case = load_preset("pwr_reference")
    g, m = case.geometry, case.materials
    q3 = Q_LIN / (math.pi * g.fuel_radius_m**2)
    grid = build_radial_grid(g, case.numerics)
    sol = solve_radial_steady(grid, m, q3, H_ILLUSTRATIVE, T_BULK)
    ana = analytical_slice(
        q3_W_m3=q3,
        h_W_m2K=H_ILLUSTRATIVE,
        T_bulk_K=T_BULK,
        fuel_radius_m=g.fuel_radius_m,
        clad_inner_radius_m=g.clad_inner_radius_m,
        clad_outer_radius_m=g.clad_outer_radius_m,
        k_fuel_W_mK=m.fuel.conductivity_W_mK,
        k_clad_W_mK=m.cladding.conductivity_W_mK,
        h_gap_W_m2K=m.gap.conductance_W_m2K,
    )

    # ---------------------------------------------------------------- figure
    mm = 1e3
    r_fuel = np.linspace(0, g.fuel_radius_m, 200)
    r_clad = np.linspace(g.clad_inner_radius_m, g.clad_outer_radius_m, 50)
    fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
    ax.axvspan(0, g.fuel_radius_m * mm, color="#d95f02", alpha=0.10, label="UO₂ fuel")
    ax.axvspan(
        g.fuel_radius_m * mm, g.clad_inner_radius_m * mm, color="#7570b3", alpha=0.15, label="gap"
    )
    ax.axvspan(
        g.clad_inner_radius_m * mm,
        g.clad_outer_radius_m * mm,
        color="#1b9e77",
        alpha=0.15,
        label="Zircaloy cladding",
    )
    ax.plot(
        r_fuel * mm,
        kelvin_to_celsius(ana.fuel_temperature_K(r_fuel)),
        "k-",
        lw=1.2,
        label="analytical",
    )
    ax.plot(r_clad * mm, kelvin_to_celsius(ana.clad_temperature_K(r_clad)), "k-", lw=1.2)
    ax.plot(
        [g.fuel_radius_m * mm, g.clad_inner_radius_m * mm],
        [kelvin_to_celsius(ana.T_fuel_surface_K), kelvin_to_celsius(ana.T_clad_inner_K)],
        "k:",
        lw=1.0,
    )
    ax.plot(
        grid.r_fuel_m * mm,
        kelvin_to_celsius(sol.T_fuel_K[0]),
        "o",
        ms=3.5,
        color="#d95f02",
        label="finite volume (N_f = 30)",
    )
    ax.plot(
        grid.r_clad_m * mm,
        kelvin_to_celsius(sol.T_clad_K[0]),
        "s",
        ms=3.5,
        color="#1b9e77",
        label="finite volume (N_c = 8)",
    )
    ax.axhline(
        kelvin_to_celsius(T_BULK),
        color="#1f78b4",
        ls="--",
        lw=1.0,
        label=f"coolant bulk T_b = {kelvin_to_celsius(T_BULK):.0f} °C",
    )
    film = float(sol.T_wall_K[0] - T_BULK)
    ax.annotate(
        f"film ΔT = {film:.1f} K",
        xy=(g.clad_outer_radius_m * mm, kelvin_to_celsius(float(sol.T_wall_K[0]))),
        xytext=(3.2, kelvin_to_celsius(T_BULK) + 120),
        arrowprops={"arrowstyle": "->", "lw": 0.8},
        fontsize=8,
    )
    ax.set_xlabel("radius r (mm)")
    ax.set_ylabel("temperature (°C)")
    ax.set_title(
        "Steady radial temperature, one slice at q' = 17.8 kW/m\n"
        f"illustrative h = {H_ILLUSTRATIVE / 1e3:.1f} kW/(m²·K) "
        "(Dittus–Boelter estimate; Phase 04 computes h)",
        fontsize=9,
    )
    ax.set_xlim(0, g.clad_outer_radius_m * mm * 1.02)
    ax.grid(alpha=0.3)
    ax.legend(fontsize=7, loc="upper right")
    fig.text(
        0.01,
        0.01,
        "RADTHERM — educational use only — numerical verification, not experimental validation",
        fontsize=6,
        color="gray",
    )
    fig.tight_layout()
    fig.savefig(out / "radial_profile.png")
    plt.close(fig)

    # ---------------------------------------------------------------- mesh convergence
    drop_exact = ana.T_clad_inner_K - ana.T_wall_K
    lines = [
        "# Phase 03 — radial mesh convergence",
        "",
        "Reference geometry, q' = 17.8 kW/m, illustrative h = 34.47 kW/(m²·K), T_b = 565.15 K.",
        "",
        "## Cladding temperature drop (log profile, eq. 5)",
        "",
        "| N_c (nodes) | Δr (µm) | ΔT_clad numerical (K) | relative error | observed order |",
        "|---|---|---|---|---|",
    ]
    prev = None
    for n_c in (4, 8, 16, 32, 64):
        gr = make_radial_grid(
            g.fuel_radius_m, g.clad_inner_radius_m, g.clad_outer_radius_m, 30, n_c
        )
        s = solve_radial_steady(gr, m, q3, H_ILLUSTRATIVE, T_BULK)
        drop = float(s.T_clad_inner_K[0] - s.T_wall_K[0])
        err = abs(drop - drop_exact) / drop_exact
        dr = (g.clad_outer_radius_m - g.clad_inner_radius_m) / (n_c - 1)
        order = "—" if prev is None else f"{math.log(prev[1] / err) / math.log(prev[0] / dr):.3f}"
        lines.append(f"| {n_c} | {dr * 1e6:.2f} | {drop:.9f} | {err:.3e} | {order} |")
        prev = (dr, err)
    lines += [
        f"\nExact ΔT_clad = {drop_exact:.9f} K.",
        "",
        "## Fuel profile (uniform q''', eq. 3)",
        "",
        "| N_f (nodes) | max abs(T − T_exact) / (T_c − T_s) |",
        "|---|---|",
    ]
    for n_f in (3, 10, 30, 60):
        gr = make_radial_grid(g.fuel_radius_m, g.clad_inner_radius_m, g.clad_outer_radius_m, n_f, 8)
        s = solve_radial_steady(gr, m, q3, H_ILLUSTRATIVE, T_BULK)
        t_s = float(s.T_fuel_surface_K[0])
        exact = t_s + q3 * g.fuel_radius_m**2 / (4 * m.fuel.conductivity_W_mK) * (
            1 - (gr.r_fuel_m / g.fuel_radius_m) ** 2
        )
        err = float(np.max(np.abs(s.T_fuel_K[0] - exact)) / (exact[0] - t_s))
        lines.append(f"| {n_f} | {err:.3e} |")
    lines += [
        "",
        "The fuel scheme is exact (to round-off) for uniform q''', so no spatial order is",
        "observable there. Order 2 is demonstrated on the cladding (see Phase 03 plan, Q2).",
        "",
        f"Default mesh: T_centre = {float(sol.T_centre_K[0]):.4f} K "
        f"(analytical {ana.T_centre_K:.4f} K), "
        f"T_wall = {float(sol.T_wall_K[0]):.4f} K (analytical {ana.T_wall_K:.4f} K).",
    ]
    (out / "mesh_convergence.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out / 'radial_profile.png'} and {out / 'mesh_convergence.md'}")


if __name__ == "__main__":
    main()
