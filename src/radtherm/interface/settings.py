"""Persistent GUI settings (an INI file in the per-user config folder, via ``QSettings``).

The file is ``<user config dir>/radtherm-gui.ini``; the environment variable
``RADTHERM_SETTINGS_FILE`` points it elsewhere (the test suite uses a temporary file so the user's
settings are never touched).

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings

from radtherm.utils.paths import user_config_dir

__all__ = ["SETTINGS_ENV", "AppSettings", "default_settings_path"]

SETTINGS_ENV = "RADTHERM_SETTINGS_FILE"
SETTINGS_FILE = "radtherm-gui.ini"
_LAST_PRESET = "session/last_preset"
_LAST_CASE = "session/last_case_file"
_GEOMETRY = "window/geometry"
_STATE = "window/state"
_THEME = "view/theme"
_UNIT = "view/unit"
_EXPORT_DIR = "export/last_dir"
_PLANT_QUALITY = "plant/quality"
_PLANT_DETECTED = "plant/detected_quality"


def default_settings_path() -> Path:
    """The settings file (``RADTHERM_SETTINGS_FILE`` overrides the per-user location)."""
    override = os.environ.get(SETTINGS_ENV)
    return Path(override) if override else user_config_dir() / SETTINGS_FILE


class AppSettings:
    """Typed access to the GUI settings."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path if path is not None else default_settings_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.qsettings = QSettings(str(self.path), QSettings.Format.IniFormat)

    def _str(self, key: str) -> str | None:
        value = self.qsettings.value(key)
        return str(value) if value not in (None, "") else None

    def _bytes(self, key: str) -> QByteArray | None:
        value = self.qsettings.value(key)
        return value if isinstance(value, QByteArray) and not value.isEmpty() else None

    # -- session ------------------------------------------------------------------------------
    @property
    def last_preset(self) -> str | None:
        """Last loaded preset name (None if the last case came from a file)."""
        return self._str(_LAST_PRESET)

    @property
    def last_case_file(self) -> Path | None:
        """Last opened case file (None if the last case was a preset)."""
        value = self._str(_LAST_CASE)
        return Path(value) if value else None

    def remember_preset(self, name: str) -> None:
        """The session now starts from preset ``name``."""
        self.qsettings.setValue(_LAST_PRESET, name)
        self.qsettings.remove(_LAST_CASE)

    def remember_case_file(self, path: Path) -> None:
        """The session now starts from case file ``path``."""
        self.qsettings.setValue(_LAST_CASE, str(path))
        self.qsettings.remove(_LAST_PRESET)

    # -- window -------------------------------------------------------------------------------
    @property
    def geometry(self) -> QByteArray | None:
        """Saved window geometry."""
        return self._bytes(_GEOMETRY)

    @property
    def state(self) -> QByteArray | None:
        """Saved dock / toolbar state."""
        return self._bytes(_STATE)

    def save_window(self, geometry: QByteArray, state: QByteArray) -> None:
        """Remember the window geometry and dock state."""
        self.qsettings.setValue(_GEOMETRY, geometry)
        self.qsettings.setValue(_STATE, state)

    # -- view and export ----------------------------------------------------------------------
    @property
    def theme(self) -> str | None:
        """Theme name ("light" / "dark")."""
        return self._str(_THEME)

    @theme.setter
    def theme(self, value: str) -> None:
        self.qsettings.setValue(_THEME, value)

    @property
    def unit(self) -> str | None:
        """Temperature display unit symbol."""
        return self._str(_UNIT)

    @unit.setter
    def unit(self, value: str) -> None:
        self.qsettings.setValue(_UNIT, value)

    @property
    def export_dir(self) -> str:
        """Folder the last export went to ("" if none)."""
        return self._str(_EXPORT_DIR) or ""

    @export_dir.setter
    def export_dir(self, value: str) -> None:
        self.qsettings.setValue(_EXPORT_DIR, value)

    # -- power plant --------------------------------------------------------------------------
    @property
    def plant_quality(self) -> str:
        """3D plant quality choice: "auto" (default), "low", "medium" or "high"."""
        return self._str(_PLANT_QUALITY) or "auto"

    @plant_quality.setter
    def plant_quality(self, value: str) -> None:
        self.qsettings.setValue(_PLANT_QUALITY, value)

    @property
    def plant_detected_quality(self) -> str | None:
        """The quality the GPU probe recommended last time (None before the first probe)."""
        return self._str(_PLANT_DETECTED)

    @plant_detected_quality.setter
    def plant_detected_quality(self, value: str) -> None:
        self.qsettings.setValue(_PLANT_DETECTED, value)

    def sync(self) -> None:
        """Write pending changes to disk."""
        self.qsettings.sync()
