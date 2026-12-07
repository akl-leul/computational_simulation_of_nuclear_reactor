"""Load and save cases as TOML; access the bundled presets.

Owner: Leul A. Kassahun.

TOML files store SI values with unit-suffixed keys (temperatures in K). Computed quantities
(A, P_w, D_h, ...) are never written: saving and loading a case gives back an equal case.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import tomli_w

from radtherm.config.case import RadthermCase
from radtherm.utils import paths
from radtherm.utils.exceptions import ConfigError, ExportError

__all__ = [
    "case_to_dict",
    "list_presets",
    "load_case",
    "load_preset",
    "parse_case",
    "presets_dir",
    "save_case",
]

PRESET_SUFFIX = ".toml"

_FILE_HEADER = (
    "# RADTHERM case file (SI units; temperatures in K).\n"
    "# EDUCATIONAL USE ONLY: not for licensing, safety qualification or operational decisions.\n"
    "\n"
)


def presets_dir() -> Path:
    """Directory holding the bundled preset files."""
    return paths.configs_dir() / "presets"


def parse_case(data: Mapping[str, Any], *, source: str | None = None) -> RadthermCase:
    """Validate an already-parsed mapping into a case.

    Raises:
        ConfigError: If the input is invalid (all problems listed).
    """
    return RadthermCase.from_mapping(data, source=source)


def load_case(path: Path | str) -> RadthermCase:
    """Read and validate a TOML case file.

    Raises:
        ConfigError: If the file cannot be read, is not valid TOML, or fails validation.
    """
    file = Path(path)
    try:
        with file.open("rb") as fh:
            data = tomllib.load(fh)
    except OSError as exc:
        raise ConfigError(f"Cannot read case file {file}: {exc}") from exc
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {file}: {exc}") from exc
    return parse_case(data, source=str(file))


def case_to_dict(case: RadthermCase) -> dict[str, Any]:
    """Input-only, TOML-serializable representation of a case (no computed fields, no None)."""
    return case.model_dump(mode="json", round_trip=True, exclude_none=True)


def save_case(case: RadthermCase, path: Path | str) -> Path:
    """Write a case to a TOML file (parent directories are created).

    Returns:
        The path written.

    Raises:
        ExportError: If the file cannot be written.
    """
    file = Path(path)
    text = _FILE_HEADER + tomli_w.dumps(case_to_dict(case))
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise ExportError(f"Cannot write case file {file}: {exc}") from exc
    return file


def list_presets(directory: Path | None = None) -> list[str]:
    """Names (file stems) of the available presets, sorted."""
    folder = directory if directory is not None else presets_dir()
    return sorted(p.stem for p in folder.glob(f"*{PRESET_SUFFIX}"))


def load_preset(name: str, directory: Path | None = None) -> RadthermCase:
    """Load a preset by name (e.g. ``"pwr_reference"``).

    Raises:
        ConfigError: If no preset of that name exists, or it is invalid.
    """
    folder = directory if directory is not None else presets_dir()
    available = list_presets(folder)
    if name not in available:
        raise ConfigError(
            f"Unknown preset '{name}'. Available: {', '.join(available) or '(none)'}"
        )
    return load_case(folder / f"{name}{PRESET_SUFFIX}")
