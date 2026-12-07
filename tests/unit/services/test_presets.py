"""services.presets.PresetService."""

from __future__ import annotations

from pathlib import Path

import pytest

from radtherm.services.presets import PresetService
from radtherm.services.types import ConfigError, RadthermCase


def test_presets_service(tmp_path: Path, reference_case: RadthermCase) -> None:
    service = PresetService()
    assert service.names() == ["high_power", "low_flow", "pwr_reference"]
    saved = service.save_file(reference_case, tmp_path / "case.toml")
    assert saved.is_file()
    assert service.load_file(saved) == reference_case


def test_presets_service_unknown_name() -> None:
    with pytest.raises(ConfigError):
        PresetService().load("no_such_preset")
