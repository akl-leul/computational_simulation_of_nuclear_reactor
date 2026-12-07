"""Shared pytest configuration.

Headless defaults are set before any Qt / PyVista import so GUI and 3D tests run off-screen on
CI and on developer machines alike.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")


@pytest.fixture
def tmp_log_dir(tmp_path: Path) -> Iterator[Path]:
    """A temporary log directory; closes radtherm log handlers afterwards (Windows file locks)."""
    log_dir = tmp_path / "logs"
    yield log_dir
    logger = logging.getLogger("radtherm")
    for handler in list(logger.handlers):
        handler.close()
        logger.removeHandler(handler)
