import sys
from pathlib import Path

import pytest

from radtherm.utils import paths
from radtherm.utils.exceptions import ConfigError


def test_configs_dir_contains_logging_toml() -> None:
    assert (paths.configs_dir() / "logging.toml").is_file()


def test_user_dirs_are_app_specific() -> None:
    assert "radtherm" in str(paths.user_log_dir()).lower()
    assert "radtherm" in str(paths.user_data_dir()).lower()


def _configs_tree(root: Path) -> Path:
    root.mkdir(parents=True)
    (root / "logging.toml").write_text("version = 1\n", encoding="utf-8")
    return root


def test_env_override_wins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    override = _configs_tree(tmp_path / "override")
    monkeypatch.setenv(paths.CONFIGS_ENV, str(override))
    assert paths.configs_dir() == override


def test_frozen_bundle_before_package_and_checkout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(paths.CONFIGS_ENV, raising=False)
    bundle = tmp_path / "bundle"
    _configs_tree(bundle / paths.BUNDLE_CONFIGS)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    assert paths.is_frozen()
    assert paths.configs_dir() == bundle / paths.BUNDLE_CONFIGS


def test_candidates_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(paths.CONFIGS_ENV, str(tmp_path / "env"))
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "bundle"), raising=False)
    names = [c.name for c in paths.config_dir_candidates()]
    assert names == ["env", paths.BUNDLE_CONFIGS, paths.PACKAGE_CONFIGS, "configs"]


def test_not_frozen_by_default() -> None:
    assert not paths.is_frozen()


def test_missing_everywhere_raises(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(paths.CONFIGS_ENV, raising=False)
    monkeypatch.setattr(paths, "project_root", lambda: tmp_path / "nowhere")
    monkeypatch.setattr(paths, "config_dir_candidates", lambda: [tmp_path / "a", tmp_path / "b"])
    with pytest.raises(ConfigError, match="not found; tried"):
        paths.configs_dir()
