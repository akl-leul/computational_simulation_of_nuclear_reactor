"""services.logs: parsing the rotating log files and capturing validation warnings."""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from radtherm.services.logs import (
    RAW_LEVEL,
    capture_warnings,
    log_files,
    parse_log,
    read_log,
    run_ids,
)

LINES = [
    "2026-12-07 20:00:00,001 INFO     [run-1] radtherm.solver.steady: start",
    "2026-12-07 20:00:00,002 WARNING  [run-1] radtherm.solver.steady: result warning: boiling",
    "2026-12-07 20:00:01,000 ERROR    [run-2] radtherm.interface.workers: run run-2 failed",
    "Traceback (most recent call last):",
    '  File "x.py", line 1, in <module>',
    "ValueError: boom",
    "2026-12-07 20:00:02,000 DEBUG    [-] radtherm: Logging configured",
]


def test_parse_log_records_and_continuations() -> None:
    records = parse_log("\n".join(LINES))
    assert [r.level for r in records] == ["INFO", "WARNING", "ERROR", "DEBUG"]
    error = records[2]
    assert error.run_id == "run-2" and error.logger == "radtherm.interface.workers"
    assert error.extra[-1] == "ValueError: boom"
    assert error.text.startswith("run run-2 failed\nTraceback")
    assert run_ids(records) == ["run-1", "run-2", "-"]


def test_unmatched_leading_line_is_raw() -> None:
    records = parse_log("garbage line\n" + LINES[0])
    assert records[0].level == RAW_LEVEL and records[0].message == "garbage line"
    assert records[0].at_least("ERROR")


def test_read_log_backups_in_order_and_filters(tmp_path: Path) -> None:
    current = tmp_path / "radtherm.log"
    (tmp_path / "radtherm.log.2").write_text(LINES[0] + "\n", encoding="utf-8")
    (tmp_path / "radtherm.log.1").write_text(LINES[1] + "\n", encoding="utf-8")
    current.write_text("\n".join(LINES[2:]) + "\n", encoding="utf-8")
    assert [p.name for p in log_files(current)] == [
        "radtherm.log.2",
        "radtherm.log.1",
        "radtherm.log",
    ]
    everything = read_log(current)
    assert [r.message for r in everything][:2] == ["start", "result warning: boiling"]
    assert [r.level for r in read_log(current, run_id="run-1")] == ["INFO", "WARNING"]
    assert [r.level for r in read_log(current, min_level="WARNING")] == ["WARNING", "ERROR"]
    assert read_log(tmp_path / "missing.log") == []


def test_capture_warnings_this_thread_only() -> None:
    log = logging.getLogger("radtherm.config.case")
    with capture_warnings() as messages:
        log.warning("close to saturation %s", 1)
        log.info("not a warning")
        thread = threading.Thread(target=lambda: log.warning("from another thread"))
        thread.start()
        thread.join()
    log.warning("after the block")
    assert messages == ["close to saturation 1"]
