"""services.export_service.ExportService."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from matplotlib.figure import Figure

from radtherm.services.export_service import ExportService, folder_name
from radtherm.services.figures import available_plots
from radtherm.services.types import ExportError, SteadyResult, TransientResult


def _names(paths: list[Path], root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in paths}


def test_export_service_steady(tmp_path: Path, steady_result: SteadyResult) -> None:
    svc = ExportService()
    csvs = svc.csv(steady_result, tmp_path / "csv")
    assert csvs and all(p.suffix == ".csv" and p.is_file() for p in csvs)
    assert svc.json(steady_result, tmp_path / "s.json").is_file()
    xlsx = svc.excel(steady_result, tmp_path / "s.xlsx")
    assert set(pd.ExcelFile(xlsx).sheet_names) == {"summary", "axial"}
    axial = pd.read_excel(xlsx, sheet_name="axial")
    assert len(axial) == steady_result.case.numerics.n_axial

    fig = Figure()
    fig.add_subplot().plot([0, 1], [0, 1])
    png1 = svc.figure_png(fig, tmp_path / "f1.png")
    png2 = svc.figure_png(fig, tmp_path / "f2.png", scale=2)
    assert png2.stat().st_size > png1.stat().st_size

    pdfs = svc.blueprints(steady_result.case, tmp_path / "bp", result=steady_result, overlay=True)
    assert [p.name for p in pdfs] == ["PWR_reference_blueprints.pdf"]

    root = tmp_path / "out"
    written = svc.results_folder(steady_result, root)
    folder = root / folder_name(steady_result)
    assert folder.name.endswith("_test-steady")
    plots = {f"plots/{k.key}.png" for k in available_plots(steady_result)}
    expected = (
        {"case.toml", "summary.json", "results.xlsx", "blueprints/PWR_reference_blueprints.pdf"}
        | plots
        | {p.name for p in csvs}
    )
    assert _names(written, folder) == expected
    assert all(p.is_file() for p in written)


def test_export_service_transient(tmp_path: Path, transient_result: TransientResult) -> None:
    svc = ExportService()
    tables = svc.tables(transient_result, time_s=1.0)
    assert set(tables) == {"history", "axial"}
    assert len(tables["history"]) == transient_result.times_s.size
    assert set(tables["axial"]["time_s"]) == {1.0}
    xlsx = svc.excel(transient_result, tmp_path / "t.xlsx")
    assert set(pd.ExcelFile(xlsx).sheet_names) == {"summary", "history", "axial"}
    assert svc.json(transient_result, tmp_path / "t.json").is_file()
    assert all(p.suffix == ".csv" for p in svc.csv(transient_result, tmp_path / "csv"))
    written = svc.results_folder(transient_result, tmp_path / "out")
    assert any(p.name == "transient_history.png" for p in written)


def test_export_errors_are_export_errors(tmp_path: Path, steady_result: SteadyResult) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(ExportError):
        ExportService().json(steady_result, blocker / "s.json")
    with pytest.raises(ExportError):
        ExportService().excel(steady_result, blocker / "s.xlsx")
