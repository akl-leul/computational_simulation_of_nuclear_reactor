"""ExportService: every export the GUI offers (CSV, JSON, Excel, PNG, blueprints, results folder).

MP4 recording needs a live plotter and is driven by the GUI with
:class:`radtherm.visualization.recording.Recorder`. All errors are raised as
:class:`~radtherm.utils.exceptions.ExportError`.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from radtherm.config.case import RadthermCase
from radtherm.config.loader import save_case
from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.io.export import (
    steady_axial_table,
    steady_summary_dict,
    transient_axial_table,
    transient_history_table,
    transient_summary_dict,
    write_steady_csv,
    write_steady_json,
    write_transient_results,
)
from radtherm.services.figures import available_plots, make_figure
from radtherm.utils.exceptions import ExportError
from radtherm.visualization.blueprint import BLUEPRINT, BlueprintTheme, all_sheets
from radtherm.visualization.blueprint.sheets import export_sheets

__all__ = ["FIGURE_DPI", "ExportService", "folder_name"]

Result = SteadyResult | TransientResult
FIGURE_DPI = 150
"""PNG resolution of exported 2D figures (blueprint PNGs use their own 300 dpi)."""
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def folder_name(result: Result) -> str:
    """``<case name>_<run id>`` with unsafe characters replaced by ``_``."""
    name = _UNSAFE.sub("_", result.case.metadata.name).strip("_") or "case"
    return f"{name}_{result.summary.run_id}"


def _flatten(data: Mapping[str, Any], prefix: str = "") -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for key, value in data.items():
        name = f"{prefix}{key}"
        if isinstance(value, Mapping):
            rows += _flatten(value, name + ".")
        else:
            rows.append(
                (
                    name,
                    json.dumps(value, ensure_ascii=False)
                    if isinstance(value, list | tuple)
                    else str(value),
                )
            )
    return rows


class ExportService:
    """Stateless exports of a result (and its case)."""

    def tables(self, result: Result, time_s: float | None = None) -> dict[str, pd.DataFrame]:
        """Tables for the Data tab.

        Steady: ``{"axial": …}``. Transient: ``{"history": …, "axial": …}`` with the axial rows of
        the snapshot nearest ``time_s`` (default: the last).
        """
        if isinstance(result, SteadyResult):
            return {"axial": steady_axial_table(result)}
        axial = transient_axial_table(result)
        times = result.times_s
        target = float(times[-1]) if time_s is None else float(time_s)
        nearest = float(times[int(np.argmin(np.abs(times - target)))])
        rows = axial[axial["time_s"] == nearest].reset_index(drop=True)
        return {"history": transient_history_table(result), "axial": rows}

    def csv(self, result: Result, out_dir: Path | str) -> list[Path]:
        """CSV tables: steady axial / faces / radial; transient history and axial snapshots."""
        if isinstance(result, SteadyResult):
            return write_steady_csv(result, out_dir)
        written = write_transient_results(result, out_dir, snapshots=True)
        return [p for p in written if p.suffix == ".csv"]

    def json(self, result: Result, path: Path | str) -> Path:
        """The JSON summary (steady or transient)."""
        if isinstance(result, SteadyResult):
            return write_steady_json(result, path)
        target = Path(path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(
                json.dumps(transient_summary_dict(result), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            raise ExportError(f"cannot write {target}: {exc}") from exc
        return target

    def excel(self, result: Result, path: Path | str) -> Path:
        """One workbook: ``summary`` (key / value), ``axial``, and ``history`` (transient)."""
        target = Path(path)
        if isinstance(result, SteadyResult):
            summary = steady_summary_dict(result)
            sheets = {"axial": steady_axial_table(result)}
        else:
            summary = transient_summary_dict(result)
            sheets = {
                "history": transient_history_table(result),
                "axial": transient_axial_table(result),
            }
        frame = pd.DataFrame(_flatten(summary), columns=["key", "value"])
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with pd.ExcelWriter(target, engine="openpyxl") as writer:
                frame.to_excel(writer, sheet_name="summary", index=False)
                for name, table in sheets.items():
                    table.to_excel(writer, sheet_name=name, index=False)
        except (OSError, ValueError, ImportError) as exc:
            raise ExportError(f"cannot write {target}: {exc}") from exc
        return target

    def figure_png(self, figure: Figure, path: Path | str, *, scale: int = 1) -> Path:
        """Save a matplotlib figure as PNG at ``FIGURE_DPI`` × ``scale``."""
        target = Path(path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            FigureCanvasAgg(figure)
            figure.savefig(target, dpi=FIGURE_DPI * scale, metadata={"Software": None})
        except (OSError, ValueError) as exc:
            raise ExportError(f"cannot write {target}: {exc}") from exc
        return target

    def blueprints(
        self,
        case: RadthermCase,
        out_dir: Path | str,
        *,
        result: SteadyResult | None = None,
        theme: BlueprintTheme = BLUEPRINT,
        overlay: bool = False,
        formats: tuple[str, ...] = ("pdf",),
        issued: date | None = None,
    ) -> list[Path]:
        """Blueprint sheets: a multi-page PDF (and optionally SVG / 300-dpi PNG per sheet)."""
        figures = all_sheets(
            case, theme=theme, result=result, overlay=overlay and result is not None, issued=issued
        )
        stem = _UNSAFE.sub("_", case.metadata.name).strip("_") or "case"
        try:
            return export_sheets(figures, out_dir, stem=f"{stem}_blueprints", formats=formats)
        except (OSError, ValueError) as exc:
            raise ExportError(f"cannot write blueprints to {out_dir}: {exc}") from exc

    def results_folder(self, result: Result, out_root: Path | str) -> list[Path]:
        """Everything except MP4 into ``<out_root>/<case>_<run id>/``.

        Contents: ``case.toml``, the CSV tables, ``summary.json``, ``results.xlsx``, one PNG per
        available 2D figure (``plots/``) and the blueprint PDF (``blueprints/``).
        """
        folder = Path(out_root) / folder_name(result)
        written = [save_case(result.case, folder / "case.toml")]
        written += self.csv(result, folder)
        written.append(self.json(result, folder / "summary.json"))
        written.append(self.excel(result, folder / "results.xlsx"))
        for kind in available_plots(result):
            fig = make_figure(kind.key, result)
            written.append(self.figure_png(fig, folder / "plots" / f"{kind.key}.png"))
        steady = result if isinstance(result, SteadyResult) else None
        written += self.blueprints(
            result.case, folder / "blueprints", result=steady, overlay=steady is not None
        )
        return written
