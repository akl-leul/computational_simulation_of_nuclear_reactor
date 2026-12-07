from radtherm.utils import paths


def test_configs_dir_contains_logging_toml() -> None:
    assert (paths.configs_dir() / "logging.toml").is_file()


def test_user_dirs_are_app_specific() -> None:
    assert "radtherm" in str(paths.user_log_dir()).lower()
    assert "radtherm" in str(paths.user_data_dir()).lower()
