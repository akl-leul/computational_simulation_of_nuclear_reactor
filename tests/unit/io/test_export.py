import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from radtherm.config import load_preset
from radtherm.domain.results import SteadyResult
from radtherm.io.export import (
    STEADY_FILES,
    steady_summary_dict,
    write_steady_csv,
    write_steady_json,
    write_steady_results,
)
from radtherm.solver.steady import solve_steady
from radtherm.utils.exceptions import ExportError


@pytest.fixture(scope="module")
def result() -> SteadyResult:
    return solve_steady(load_preset("pwr_reference"), run_id="export-test")


def test_write_all(result: SteadyResult, tmp_path: Path) -> None:
    files = write_steady_results(result, tmp_path / "out")
    assert sorted(p.name for p in files) == sorted(STEADY_FILES.values())
    axial = pd.read_csv(tmp_path / "out" / STEADY_FILES["axial"])
    assert len(axial) == 50
    assert {"z_m", "T_bulk_K", "T_wall_K", "T_centre_K", "htc_W_m2K", "regime"} <= set(axial)
    assert axial["T_bulk_K"].to_numpy() == pytest.approx(result.field.T_bulk_K, rel=1e-9)
    faces = pd.read_csv(tmp_path / "out" / STEADY_FILES["faces"])
    assert len(faces) == 51
    assert faces["T_bulk_K"].iloc[-1] == pytest.approx(result.summary.outlet_temperature_K)
    fuel = pd.read_csv(tmp_path / "out" / STEADY_FILES["fuel"])
    assert len(fuel) == 50 * 30
    assert fuel["T_K"].max() == pytest.approx(result.summary.max_fuel_temperature_K, rel=1e-9)
    clad = pd.read_csv(tmp_path / "out" / STEADY_FILES["clad"])
    assert len(clad) == 50 * 8
    data = json.loads((tmp_path / "out" / STEADY_FILES["summary"]).read_text(encoding="utf-8"))
    assert data["summary"]["run_id"] == "export-test"
    assert data["mode"] == "steady"
    assert data["pressure_drop_Pa"]["total_Pa"] == pytest.approx(75289.7435, rel=1e-8)
    assert data["convergence"]["converged"] is True
    assert data["case"]["operating"]["mass_flow_kg_s"] == 0.3
    assert "not experimentally validated" in data["disclaimer"]


def test_summary_nonfinite_error_is_null(result: SteadyResult) -> None:
    from dataclasses import replace

    bad = replace(result, summary=replace(result.summary, energy_balance_rel_error=np.inf))
    assert steady_summary_dict(bad)["summary"]["energy_balance_rel_error"] is None


def test_export_errors(result: SteadyResult, tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(ExportError):
        write_steady_csv(result, blocker / "sub")
    with pytest.raises(ExportError):
        write_steady_json(result, blocker / "sub" / "s.json")
