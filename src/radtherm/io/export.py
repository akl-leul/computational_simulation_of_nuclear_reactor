"""CSV and JSON export of steady results.

Owner: Leul A. Kassahun.

Files are SI with unit-suffixed column names; temperatures stay in kelvin (conversion to °C
happens only on screen). Each file set is self-describing through ``steady_summary.json``.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from radtherm.config.loader import case_to_dict
from radtherm.domain.results import SteadyResult
from radtherm.utils.exceptions import ExportError
from radtherm.version import __version__

__all__ = [
    "DISCLAIMER",
    "STEADY_FILES",
    "steady_axial_table",
    "steady_summary_dict",
    "write_steady_csv",
    "write_steady_json",
    "write_steady_results",
]

DISCLAIMER = (
    "Educational tool: not for licensing, safety qualification or operational decisions. "
    "Results are numerically verified only, not experimentally validated."
)

#: File names written for a steady run.
STEADY_FILES = {
    "axial": "steady_axial.csv",
    "faces": "steady_faces.csv",
    "fuel": "steady_fuel.csv",
    "clad": "steady_clad.csv",
    "summary": "steady_summary.json",
}


def steady_axial_table(result: SteadyResult) -> pd.DataFrame:
    """Per-axial-cell table of a steady result."""
    f = result.field
    m = result.mesh
    return pd.DataFrame(
        {
            "z_m": m.z_m,
            "T_bulk_K": f.T_bulk_K,
            "T_wall_K": f.T_wall_K,
            "T_clad_inner_K": f.T_clad_K[:, 0],
            "T_fuel_surface_K": f.T_fuel_K[:, -1],
            "T_centre_K": f.T_fuel_K[:, 0],
            "htc_W_m2K": result.heat_transfer_coefficient_W_m2K,
            "heat_flux_W_m2": result.heat_flux_W_m2,
            "linear_heat_rate_W_m": result.linear_heat_rate_W_m,
            "velocity_m_s": result.velocity_m_s,
            "reynolds": result.reynolds,
            "prandtl": result.prandtl,
            "nusselt": result.nusselt,
            "friction_factor": result.friction_factor,
            "regime": list(result.regimes),
            "pressure_lower_face_Pa": result.pressure_Pa[:-1],
        }
    )


def _faces_table(result: SteadyResult) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "z_m": result.mesh.z_faces_m,
            "T_bulk_K": result.T_bulk_faces_K,
            "pressure_Pa": result.pressure_Pa,
        }
    )


def _radial_table(z: np.ndarray, r: np.ndarray, temps: np.ndarray) -> pd.DataFrame:
    zz, rr = np.meshgrid(z, r, indexing="ij")
    return pd.DataFrame({"z_m": zz.ravel(), "r_m": rr.ravel(), "T_K": temps.ravel()})


def _finite(value: float) -> float | None:
    return value if math.isfinite(value) else None


def steady_summary_dict(result: SteadyResult) -> dict[str, Any]:
    """JSON-serializable summary of a steady result."""
    summary = asdict(result.summary)
    summary["energy_balance_rel_error"] = _finite(result.summary.energy_balance_rel_error)
    return {
        "radtherm_version": __version__,
        "mode": "steady",
        "disclaimer": DISCLAIMER,
        "summary": summary,
        "pressure_drop_Pa": asdict(result.pressure_drop),
        "saturation_temperature_K": result.saturation_temperature_K,
        "property_provider": result.property_provider,
        "convergence": {
            "converged": result.convergence.converged,
            "iterations": result.convergence.iterations,
            "residuals_K": [float(x) for x in result.convergence.residuals_K],
        },
        "mesh": {
            "n_axial": result.mesh.n_axial,
            "n_radial_fuel": result.mesh.n_fuel,
            "n_radial_clad": result.mesh.n_clad,
        },
        "case": case_to_dict(result.case),
    }


def write_steady_csv(result: SteadyResult, out_dir: Path | str) -> list[Path]:
    """Write the axial, face, fuel and cladding CSV tables to ``out_dir``.

    Raises:
        ExportError: If the directory or a file cannot be written.
    """
    directory = Path(out_dir)
    m, f = result.mesh, result.field
    tables = {
        "axial": steady_axial_table(result),
        "faces": _faces_table(result),
        "fuel": _radial_table(m.z_m, m.r_fuel_m, f.T_fuel_K),
        "clad": _radial_table(m.z_m, m.r_clad_m, f.T_clad_K),
    }
    written: list[Path] = []
    try:
        directory.mkdir(parents=True, exist_ok=True)
        for key, table in tables.items():
            path = directory / STEADY_FILES[key]
            table.to_csv(path, index=False, float_format="%.10g")
            written.append(path)
    except OSError as exc:
        raise ExportError(f"cannot write steady CSV files to {directory}: {exc}") from exc
    return written


def write_steady_json(result: SteadyResult, path: Path | str) -> Path:
    """Write :func:`steady_summary_dict` to ``path`` as UTF-8 JSON.

    Raises:
        ExportError: If the file cannot be written.
    """
    file = Path(path)
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(
            json.dumps(steady_summary_dict(result), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    except OSError as exc:
        raise ExportError(f"cannot write {file}: {exc}") from exc
    return file


def write_steady_results(result: SteadyResult, out_dir: Path | str) -> list[Path]:
    """Write all steady output files (CSV tables and the JSON summary) to ``out_dir``."""
    files = write_steady_csv(result, out_dir)
    files.append(write_steady_json(result, Path(out_dir) / STEADY_FILES["summary"]))
    return files
