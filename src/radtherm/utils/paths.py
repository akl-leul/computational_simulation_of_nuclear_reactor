"""Filesystem locations used by RADTHERM.

Project-relative paths (``configs/``) are resolved from the source tree. Per-user locations
(logs, data) come from :mod:`platformdirs`, so they follow each OS's conventions.
"""

from __future__ import annotations

from pathlib import Path

import platformdirs

__all__ = [
    "APP_AUTHOR",
    "APP_NAME",
    "configs_dir",
    "project_root",
    "user_config_dir",
    "user_data_dir",
    "user_log_dir",
]

APP_NAME = "radtherm"
APP_AUTHOR = "RADTHERM"

# src/radtherm/utils/paths.py -> parents[3] is the repository root in a source checkout.
_REPO_ROOT_DEPTH = 3


def project_root() -> Path:
    """Return the repository root (the directory containing ``configs/``)."""
    return Path(__file__).resolve().parents[_REPO_ROOT_DEPTH]


def configs_dir() -> Path:
    """Return the directory holding ``logging.toml`` and ``presets/``."""
    return project_root() / "configs"


def user_log_dir() -> Path:
    """Return the per-user log directory (not created by this function)."""
    return Path(platformdirs.user_log_dir(APP_NAME, APP_AUTHOR))


def user_data_dir() -> Path:
    """Return the per-user data directory (not created by this function)."""
    return Path(platformdirs.user_data_dir(APP_NAME, APP_AUTHOR))


def user_config_dir() -> Path:
    """Return the per-user config directory, for GUI settings (not created by this function)."""
    return Path(platformdirs.user_config_dir(APP_NAME, APP_AUTHOR))
