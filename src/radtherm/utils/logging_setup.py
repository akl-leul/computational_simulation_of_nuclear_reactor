"""Logging configuration for RADTHERM.

Logging is configured once per process from ``configs/logging.toml`` (stdlib
:func:`logging.config.dictConfig` schema). Every log record is stamped with a **run ID** so
that log lines from one simulation run can be grouped. If the TOML file is missing or invalid,
a built-in default with the same handlers is used and a WARNING is emitted.
"""

from __future__ import annotations

import copy
import logging
import logging.config
import logging.handlers
import secrets
import sys
import threading
import tomllib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from radtherm.utils import paths
from radtherm.utils.exceptions import ConfigError

__all__ = [
    "LOGGER_NAME",
    "RunIdFilter",
    "configure_logging",
    "current_run_id",
    "log_file_path",
    "new_run_id",
    "run_context",
]

LOGGER_NAME = "radtherm"
LOG_DIR_PLACEHOLDER = "{log_dir}"
LOG_FILE_NAME = "radtherm.log"
_RUN_ID_HEX_BYTES = 3
_NO_RUN_ID = "-"
_MAX_LOG_BYTES = 1_048_576
_LOG_BACKUP_COUNT = 5

_current_run_id: str = _NO_RUN_ID
_thread_state = threading.local()
"""Per-thread run ID set by :func:`run_context` (a simulation run on a worker thread)."""

_DEFAULT_CONFIG: dict[str, Any] = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"run_id": {"()": "radtherm.utils.logging_setup.RunIdFilter"}},
    "formatters": {
        "console": {"format": "%(levelname)-8s %(name)s: %(message)s"},
        "file": {"format": "%(asctime)s %(levelname)-8s [%(run_id)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "level": "INFO",
            "formatter": "console",
            "filters": ["run_id"],
            "stream": "ext://sys.stderr",
        },
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "level": "DEBUG",
            "formatter": "file",
            "filters": ["run_id"],
            "filename": f"{LOG_DIR_PLACEHOLDER}/{LOG_FILE_NAME}",
            "maxBytes": _MAX_LOG_BYTES,
            "backupCount": _LOG_BACKUP_COUNT,
            "encoding": "utf-8",
        },
    },
    "loggers": {
        LOGGER_NAME: {"level": "DEBUG", "handlers": ["console", "file"], "propagate": False},
    },
}


class RunIdFilter(logging.Filter):
    """Attach the current run ID to every record as ``record.run_id``."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Stamp the record; never drops it."""
        record.run_id = current_run_id()
        return True


def new_run_id() -> str:
    """Return a new, human-sortable run ID of the form ``YYYYmmdd-HHMMSS-abcdef``."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"{stamp}-{secrets.token_hex(_RUN_ID_HEX_BYTES)}"


def current_run_id() -> str:
    """The run ID of this thread's :func:`run_context`, else the process run ID.

    The process run ID is set by the last :func:`configure_logging` call (``"-"`` if none).
    """
    run_id: str | None = getattr(_thread_state, "run_id", None)
    return run_id if run_id is not None else _current_run_id


@contextmanager
def run_context(run_id: str) -> Iterator[str]:
    """Stamp every log record emitted on this thread with ``run_id`` (nestable)."""
    previous: str | None = getattr(_thread_state, "run_id", None)
    _thread_state.run_id = run_id
    try:
        yield run_id
    finally:
        _thread_state.run_id = previous


def log_file_path() -> Path:
    """The rotating log file in use (the default location if logging is not configured)."""
    for handler in logging.getLogger(LOGGER_NAME).handlers:
        if isinstance(handler, logging.handlers.RotatingFileHandler):
            return Path(handler.baseFilename)
    return paths.user_log_dir() / LOG_FILE_NAME


def _substitute_log_dir(node: Any, log_dir: Path) -> Any:
    """Recursively replace the ``{log_dir}`` placeholder in all string values."""
    if isinstance(node, dict):
        return {key: _substitute_log_dir(value, log_dir) for key, value in node.items()}
    if isinstance(node, list):
        return [_substitute_log_dir(value, log_dir) for value in node]
    if isinstance(node, str):
        return node.replace(LOG_DIR_PLACEHOLDER, log_dir.as_posix())
    return node


def _without_console(config: dict[str, Any]) -> dict[str, Any]:
    """Drop stream handlers writing to the console (a windowed frozen exe has no console)."""
    handlers: dict[str, Any] = config.get("handlers", {})
    console = {
        name
        for name, spec in handlers.items()
        if str(spec.get("stream", "")).startswith(("ext://sys.stderr", "ext://sys.stdout"))
    }
    for name in console:
        del handlers[name]
    loggers = list(config.get("loggers", {}).values())
    if "root" in config:
        loggers.append(config["root"])
    for spec in loggers:
        if "handlers" in spec:
            spec["handlers"] = [h for h in spec["handlers"] if h not in console]
    return config


def _load_config(config_path: Path) -> tuple[dict[str, Any], str | None]:
    """Load the TOML config; on failure return the default and the reason."""
    try:
        with config_path.open("rb") as fh:
            return tomllib.load(fh), None
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return copy.deepcopy(_DEFAULT_CONFIG), f"{type(exc).__name__}: {exc}"


def configure_logging(
    config_path: Path | None = None,
    *,
    level: str | None = None,
    log_dir: Path | None = None,
) -> str:
    """Configure the ``radtherm`` logger hierarchy and start a new run.

    Args:
        config_path: Logging TOML file. Defaults to ``configs/logging.toml``.
        level: Optional console level override (e.g. ``"DEBUG"``).
        log_dir: Directory for the rotating log file. Defaults to the platformdirs user log dir.

    Returns:
        The new run ID, also attached to every subsequent log record.
    """
    global _current_run_id  # process-wide logging state by design

    if config_path is not None:
        path = config_path
    else:
        try:
            path = paths.configs_dir() / "logging.toml"
        except ConfigError:
            path = paths.project_root() / "configs" / "logging.toml"  # missing → default config
    directory = log_dir if log_dir is not None else paths.user_log_dir()
    directory.mkdir(parents=True, exist_ok=True)

    raw_config, failure = _load_config(path)
    config: dict[str, Any] = _substitute_log_dir(raw_config, directory)
    if sys.stderr is None or sys.stdout is None:
        config = _without_console(config)
    if level is not None and "console" in config.get("handlers", {}):
        config["handlers"]["console"]["level"] = level.upper()

    _current_run_id = new_run_id()
    logging.config.dictConfig(config)

    logger = logging.getLogger(LOGGER_NAME)
    if failure is not None:
        logger.warning("Logging config %s not usable (%s); using built-in default.", path, failure)
    logger.debug("Logging configured; log directory: %s", directory)
    return _current_run_id
