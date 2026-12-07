"""The wheel ships ``configs/`` as package data, and an installed copy finds its presets."""

from __future__ import annotations

import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PRESETS = ("pwr_reference", "low_flow", "high_power")

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    pytest.importorskip("hatchling", reason="hatchling (build backend) not installed")
    out = tmp_path_factory.mktemp("wheel")
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            "--no-build-isolation",
            "-q",
            "-w",
            str(out),
            str(ROOT),
        ],
        check=True,
    )
    wheels = list(out.glob("radtherm-*.whl"))
    assert len(wheels) == 1
    return wheels[0]


def test_wheel_contains_configs(wheel: Path) -> None:
    names = set(zipfile.ZipFile(wheel).namelist())
    assert "radtherm/_configs/logging.toml" in names
    for preset in PRESETS:
        assert f"radtherm/_configs/presets/{preset}.toml" in names
    assert "radtherm/interface/resources/radtherm.svg" in names


def test_installed_copy_loads_presets(wheel: Path, tmp_path: Path) -> None:
    """Unpack the wheel into a folder (as pip would) and load a preset from that copy only."""
    target = tmp_path / "site"
    zipfile.ZipFile(wheel).extractall(target)
    code = (
        "import radtherm, radtherm.utils.paths as p; "
        "from radtherm.config import load_preset; "
        f"assert str(radtherm.__file__).startswith(r'{target}'), radtherm.__file__; "
        "print(p.configs_dir()); print(load_preset('pwr_reference').metadata.name)"
    )
    env = {**os.environ, "PYTHONPATH": str(target)}
    env.pop("RADTHERM_CONFIGS_DIR", None)
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert Path(out[0]) == target / "radtherm" / "_configs"
    assert out[1] == "PWR reference"
