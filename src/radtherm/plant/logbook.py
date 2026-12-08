"""Live session log export (M9): trend samples and the event log as CSV (UTF-8, SI, K).

The operator console's "Save log" writes the running plant's ring-buffered trends and events in
the same layout as the scenario CSV files, so both can be read by the same tools.
"""

from __future__ import annotations

import csv
from dataclasses import fields
from pathlib import Path

from radtherm.plant.runtime import TrendSample
from radtherm.utils.exceptions import ExportError

SESSION_LABEL = "Live plant session. Simplified educational model, not for operator training."
"""Header comment of the trend file."""

TREND_FIELDS = tuple(f.name for f in fields(TrendSample))
"""Trend columns in file order (``time_s`` first)."""


def write_session_log(
    trends: list[TrendSample], events: list[tuple[float, str]], out_dir: Path
) -> list[Path]:
    """Write ``session_trends.csv`` and ``session_events.csv`` into ``out_dir``.

    Raises:
        ExportError: If the folder or a file cannot be written.
    """
    trend_path = out_dir / "session_trends.csv"
    event_path = out_dir / "session_events.csv"
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        with trend_path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow([f"# {SESSION_LABEL}"])
            w.writerow(TREND_FIELDS)
            for s in trends:
                w.writerow([f"{getattr(s, name):.9g}" for name in TREND_FIELDS])
        with event_path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["time_s", "event"])
            for t, text in events:
                w.writerow([f"{t:.3f}", text])
    except OSError as exc:
        raise ExportError(f"Cannot write the session log to {out_dir}: {exc}") from exc
    return [trend_path, event_path]
