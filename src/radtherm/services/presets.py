"""Preset and case-file access for the GUI.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from pathlib import Path

from radtherm.config.case import RadthermCase
from radtherm.config.loader import list_presets, load_case, load_preset, save_case

__all__ = ["PresetService"]


class PresetService:
    """Stateless access to the bundled presets and to case TOML files.

    Args:
        directory: Preset folder (default: the bundled ``configs/presets``).
    """

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory

    def names(self) -> list[str]:
        """Preset names (file stems), sorted."""
        return list_presets(self.directory)

    def load(self, name: str) -> RadthermCase:
        """Load a preset by name.

        Raises:
            ConfigError: If it does not exist or is invalid.
        """
        return load_preset(name, self.directory)

    def load_file(self, path: Path | str) -> RadthermCase:
        """Load a case TOML file.

        Raises:
            ConfigError: If the file cannot be read or is invalid.
        """
        return load_case(path)

    def save_file(self, case: RadthermCase, path: Path | str) -> Path:
        """Save ``case`` as TOML.

        Raises:
            ExportError: If the file cannot be written.
        """
        return save_case(case, path)
