import logging
import logging.handlers
import re
import sys
from pathlib import Path

import pytest

from radtherm.utils import logging_setup
from radtherm.utils.exceptions import ConfigError
from radtherm.utils.paths import configs_dir

RUN_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")


def _log_file(log_dir: Path) -> Path:
    return log_dir / logging_setup.LOG_FILE_NAME


def _flush() -> None:
    for handler in logging.getLogger("radtherm").handlers:
        handler.flush()


def test_run_id_format() -> None:
    assert RUN_ID.match(logging_setup.new_run_id())


def test_creates_rotating_file(tmp_log_dir: Path) -> None:
    logging_setup.configure_logging(configs_dir() / "logging.toml", log_dir=tmp_log_dir)
    logging.getLogger("radtherm.test").info("hello file")
    _flush()
    log_file = _log_file(tmp_log_dir)
    assert log_file.exists()
    assert "hello file" in log_file.read_text(encoding="utf-8")


def test_run_id_in_records(tmp_log_dir: Path) -> None:
    run_id = logging_setup.configure_logging(log_dir=tmp_log_dir, level="debug")
    assert RUN_ID.match(run_id)
    assert logging_setup.current_run_id() == run_id
    logging.getLogger("radtherm.solver").debug("iteration 1")
    _flush()
    assert f"[{run_id}]" in _log_file(tmp_log_dir).read_text(encoding="utf-8")


def test_fallback_without_config(tmp_log_dir: Path, tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.toml"
    logging_setup.configure_logging(missing, log_dir=tmp_log_dir)
    logging.getLogger("radtherm.test").info("still works")
    _flush()
    text = _log_file(tmp_log_dir).read_text(encoding="utf-8")
    assert "WARNING" in text
    assert "built-in default" in text
    assert "still works" in text


def test_invalid_toml_falls_back(tmp_log_dir: Path, tmp_path: Path) -> None:
    bad = tmp_path / "bad.toml"
    bad.write_text("this is = = not toml", encoding="utf-8")
    logging_setup.configure_logging(bad, log_dir=tmp_log_dir)
    _flush()
    assert "TOMLDecodeError" in _log_file(tmp_log_dir).read_text(encoding="utf-8")


def test_run_context_tags_records(tmp_log_dir: Path) -> None:
    import threading

    process_id = logging_setup.configure_logging(log_dir=tmp_log_dir)
    log = logging.getLogger("radtherm.test")
    other: list[str] = []
    with logging_setup.run_context("run-A"):
        assert logging_setup.current_run_id() == "run-A"
        log.info("inside A")
        with logging_setup.run_context("run-B"):
            log.info("inside B")
        assert logging_setup.current_run_id() == "run-A"
        worker = threading.Thread(target=lambda: other.append(logging_setup.current_run_id()))
        worker.start()
        worker.join()
    log.info("outside")
    _flush()
    text = _log_file(tmp_log_dir).read_text(encoding="utf-8")
    assert "[run-A] radtherm.test: inside A" in text
    assert "[run-B] radtherm.test: inside B" in text
    assert f"[{process_id}] radtherm.test: outside" in text
    assert other == [process_id], "another thread keeps the process run ID"
    assert logging_setup.log_file_path() == _log_file(tmp_log_dir)


def test_log_file_path_default_without_handler() -> None:
    logger = logging.getLogger("radtherm")
    saved = list(logger.handlers)
    for handler in saved:
        logger.removeHandler(handler)
    try:
        path = logging_setup.log_file_path()
    finally:
        for handler in saved:
            logger.addHandler(handler)
    assert path.name == logging_setup.LOG_FILE_NAME


def test_without_console_when_stderr_is_none(
    tmp_log_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "stderr", None)
    logging_setup.configure_logging(configs_dir() / "logging.toml", log_dir=tmp_log_dir)
    handlers = logging.getLogger("radtherm").handlers
    assert handlers
    assert all(isinstance(h, logging.handlers.RotatingFileHandler) for h in handlers)
    logging.getLogger("radtherm.test").warning("no console here")
    _flush()
    assert "no console here" in _log_file(tmp_log_dir).read_text(encoding="utf-8")


def test_missing_configs_folder_uses_default(
    tmp_log_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing() -> Path:
        raise ConfigError("not found")

    monkeypatch.setattr(logging_setup.paths, "configs_dir", missing)
    monkeypatch.setattr(logging_setup.paths, "project_root", lambda: tmp_log_dir / "nowhere")
    run_id = logging_setup.configure_logging(log_dir=tmp_log_dir)
    assert RUN_ID.match(run_id)
    _flush()
    assert "using built-in default" in _log_file(tmp_log_dir).read_text(encoding="utf-8")
