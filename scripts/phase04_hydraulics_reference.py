"""Phase 04 artifact: hydraulic reference table for the reference preset.

Usage:  python scripts/phase04_hydraulics_reference.py [--out artifacts/phase-04]

Evaluates `channel_hydraulics` with constant properties and writes the per-channel values and
the pressure-drop split to a Markdown table, beside independent hand formulas.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from radtherm.config import load_preset
from radtherm.config.constants import GRAVITY_M_S2
from radtherm.physics.hydraulics import channel_hydraulics
from radtherm.physics.pressure_drop import haaland
from radtherm.physics.properties import ConstantProperties

N_CELLS = 50


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("artifacts/phase-04"))
    out: Path = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)

    case = load_preset("pwr_reference")
    g, c, op = case.geometry, case.materials.coolant, case.operating
    z = np.linspace(0.0, g.heated_length_m, N_CELLS + 1)
    s = channel_hydraulics(case, np.full(N_CELLS, op.inlet_temperature_K), z, ConstantProperties(c))

    a, d_h = g.flow_area_m2, g.hydraulic_diameter_m
    u = op.mass_flow_kg_s / (c.density_kg_m3 * a)
    re = c.density_kg_m3 * u * d_h / c.viscosity_Pa_s
    pr = c.specific_heat_J_kgK * c.viscosity_Pa_s / c.conductivity_W_mK
    nu = 0.023 * re**0.8 * pr**0.4
    dyn = 0.5 * c.density_kg_m3 * u * u
    f = float(s.friction_factor[0])
    hand = {
        "u (m/s)": (u, s.velocity_m_s[0]),
        "Re (-)": (re, s.reynolds[0]),
        "Pr (-)": (pr, s.prandtl[0]),
        "Nu (-)": (nu, s.nusselt[0]),
        "h (W/(m²·K))": (nu * c.conductivity_W_mK / d_h, s.htc_W_m2K[0]),
        "ΔP friction (Pa)": (f * g.heated_length_m / d_h * dyn, s.pressure_drop.friction_Pa),
        "ΔP local (Pa)": (op.local_losses.total_loss_coefficient * dyn, s.pressure_drop.local_Pa),
        "ΔP elevation (Pa)": (
            c.density_kg_m3 * GRAVITY_M_S2 * g.heated_length_m,
            s.pressure_drop.elevation_Pa,
        ),
    }
    lines = [
        "# Phase 04 — hydraulic reference values (pwr_reference, constant properties)",
        "",
        f"Cells: {N_CELLS}. Correlations: {'; '.join(s.report.correlations)}.",
        f"Warnings: {'; '.join(s.report.warnings) or 'none'}.",
        "",
        "| Quantity | Hand formula | RADTHERM | Rel. difference |",
        "|---|---|---|---|",
    ]
    for name, (ref, got) in hand.items():
        rel = abs(float(got) - ref) / abs(ref)
        lines.append(f"| {name} | {ref:.9g} | {float(got):.9g} | {rel:.2e} |")
    hl = float(haaland(re, g.relative_roughness))
    lines += [
        f"| f Colebrook (-) | (Haaland start {hl:.9g}) | {f:.9g} | — |",
        f"| ΔP total (Pa) | — | {s.pressure_drop.total_Pa:.9g} | — |",
        "",
        f"Inlet-plenum pressure {op.pressure_Pa:.6g} Pa; "
        f"first face {s.pressure_faces_Pa[0]:.9g} Pa; last face {s.pressure_faces_Pa[-1]:.9g} Pa.",
        f"Max rel. difference: "
        f"{max(abs(float(v[1]) - v[0]) / abs(v[0]) for v in hand.values()):.2e}",
        "",
        "Numerical verification against hand formulas only (not experimental validation).",
        "",
    ]
    path = out / "hydraulics_reference.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
