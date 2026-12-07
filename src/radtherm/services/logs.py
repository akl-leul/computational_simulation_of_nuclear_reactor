"""Reading the RADTHERM log files for the run-log viewer (Qt-free).

Records are written by ``configs/logging.toml`` as ``asctime level [run_id] logger: message``.
Continuation lines (tracebacks, multi-line messages) belong to the record above them. A line that
does not match the format and has no record above it is kept as a raw ``?`` record, so a
user-edited format still shows something.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import logging
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from radtherm.utils.logging_setup import LOGGER_NAME, log_file_path

__all__ = [
    "LEVELS",
    "LogRecordLine",
    "capture_warnings",
    "log_files",
    "parse_log",
    "read_log",
    "run_ids",
]

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
RAW_LEVEL = "?"
_LINE = re.compile(
    r"^(?P<time>\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3}) (?P<level>[A-Z]+)\s+"
    r"\[(?P<run>[^\]]*)\] (?P<name>[\w.]+): (?P<message>.*)$"
)


@dataclass
class LogRecordLine:
    """One log record (possibly with continuation lines)."""

    time: str
    level: str
    run_id: str
    logger: str
    message: str
    extra: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        """Message plus continuation lines."""
        return "\n".join([self.message, *self.extra])

    def at_least(self, level: str) -> bool:
        """True if this record's level is ``level`` or more severe (raw lines always pass)."""
        if self.level not in LEVELS:
            return True
        return LEVELS.index(self.level) >= LEVELS.index(level)


def parse_log(text: str) -> list[LogRecordLine]:
    """Parse log text into records."""
    records: list[LogRecordLine] = []
    for line in text.splitlines():
        match = _LINE.match(line)
        if match:
            records.append(
                LogRecordLine(
                    match["time"], match["level"], match["run"], match["name"], match["message"]
                )
            )
        elif records:
            records[-1].extra.append(line)
        elif line.strip():
            records.append(LogRecordLine("", RAW_LEVEL, "", "", line))
    return records


def log_files(path: Path | None = None) -> list[Path]:
    """The log file and its rotated backups, oldest first."""
    current = path if path is not None else log_file_path()
    backups = []
    index = 1
    while (backup := current.with_name(f"{current.name}.{index}")).is_file():
        backups.append(backup)
        index += 1
    files = list(reversed(backups))
    if current.is_file():
        files.append(current)
    return files


def read_log(
    path: Path | None = None, *, run_id: str | None = None, min_level: str = "DEBUG"
) -> list[LogRecordLine]:
    """Records from the log file and its backups (oldest first), optionally filtered."""
    records: list[LogRecordLine] = []
    for file in log_files(path):
        records += parse_log(file.read_text(encoding="utf-8", errors="replace"))
    return [r for r in records if (run_id is None or r.run_id == run_id) and r.at_least(min_level)]


def run_ids(records: list[LogRecordLine]) -> list[str]:
    """Distinct run IDs in order of first appearance."""
    return list(dict.fromkeys(r.run_id for r in records if r.run_id))


class _ThreadCapture(logging.Handler):
    def __init__(self, thread_id: int) -> None:
        super().__init__(logging.WARNING)
        self.thread_id = thread_id
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        if record.thread == self.thread_id:
            self.messages.append(record.getMessage())


@contextmanager
def capture_warnings() -> Iterator[list[str]]:
    """Collect WARNING+ messages from ``radtherm.*`` logged on *this* thread inside the block."""
    handler = _ThreadCapture(threading.get_ident())
    logger = logging.getLogger(LOGGER_NAME)
    logger.addHandler(handler)
    try:
        yield handler.messages
    finally:
        logger.removeHandler(handler)
