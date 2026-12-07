"""Filesystem locations used by RADTHERM.

``configs/`` (logging config and presets) is found in a source checkout, an installed wheel
(package data ``radtherm/_configs``) or a PyInstaller bundle; see :func:`configs_dir`. Per-user
locations (logs, data, settings) come from :mod:`platformdirs`, so they follow each OS's
conventions.
"""

from __future__ import annotations

import os
import sys
from importlib import resources
from pathlib import Path

import platformdirs

from radtherm.utils.exceptions import ConfigError

__all__ = [
    "APP_AUTHOR",
    "APP_NAME",
    "CONFIGS_ENV",
    "config_dir_candidates",
    "configs_dir",
    "is_frozen",
    "project_root",
    "user_config_dir",
    "user_data_dir",
    "user_log_dir",
]

APP_NAME = "radtherm"
APP_AUTHOR = "RADTHERM"

CONFIGS_ENV = "RADTHERM_CONFIGS_DIR"
"""Environment variable overriding the ``configs/`` location."""
PACKAGE_CONFIGS = "_configs"
"""Name of the ``configs/`` copy inside the installed package (wheel ``force-include``)."""
BUNDLE_CONFIGS = "configs"
"""Name of the ``configs/`` copy inside a PyInstaller bundle."""

# src/radtherm/utils/paths.py -> parents[3] is the repository root in a source checkout.
_REPO_ROOT_DEPTH = 3


def project_root() -> Path:
    """Return the repository root (the directory containing ``configs/``)."""
    return Path(__file__).resolve().parents[_REPO_ROOT_DEPTH]


def is_frozen() -> bool:
    """True when running from a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False)) and hasattr(sys, "_MEIPASS")


def config_dir_candidates() -> list[Path]:
    """The places :func:`configs_dir` tries, in order.

    1. ``$RADTHERM_CONFIGS_DIR``; 2. the PyInstaller bundle; 3. the installed package data;
    4. the source checkout.
    """
    candidates: list[Path] = []
    override = os.environ.get(CONFIGS_ENV)
    if override:
        candidates.append(Path(override))
    if is_frozen():
        candidates.append(Path(getattr(sys, "_MEIPASS")) / BUNDLE_CONFIGS)  # noqa: B009
    candidates.append(Path(str(resources.files("radtherm"))) / PACKAGE_CONFIGS)
    candidates.append(project_root() / "configs")
    return candidates


def configs_dir() -> Path:
    """Return the directory holding ``logging.toml`` and ``presets/``.

    Raises:
        ConfigError: If none of :func:`config_dir_candidates` holds ``logging.toml``.
    """
    candidates = config_dir_candidates()
    for candidate in candidates:
        if (candidate / "logging.toml").is_file():
            return candidate
    tried = "; ".join(str(c) for c in candidates)
    raise ConfigError(f"RADTHERM configs folder (with logging.toml) not found; tried: {tried}")


def user_log_dir() -> Path:
    """Return the per-user log directory (not created by this function)."""
    return Path(platformdirs.user_log_dir(APP_NAME, APP_AUTHOR))


def user_data_dir() -> Path:
    """Return the per-user data directory (not created by this function)."""
    return Path(platformdirs.user_data_dir(APP_NAME, APP_AUTHOR))


def user_config_dir() -> Path:
    """Return the per-user config directory, for GUI settings (not created by this function)."""
    return Path(platformdirs.user_config_dir(APP_NAME, APP_AUTHOR))
