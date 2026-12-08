"""Release files: version consistency, icon, PyInstaller spec, installer, workflow and docs."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from radtherm import __version__

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
DOCS = [
    ROOT / "README.md",
    ROOT / "docs" / "user_manual.md",
    ROOT / "docs" / "theory.md",
    ROOT / "docs" / "architecture.md",
    ROOT / "packaging" / "README.md",
]
LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)\)")
HEADING = re.compile(r"^#+\s+(.*)$", re.M)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _workflow() -> dict[Any, Any]:
    data: dict[Any, Any] = yaml.safe_load(_read(ROOT / ".github" / "workflows" / "release.yml"))
    return data


def _slug(heading: str) -> str:
    """GitHub-style anchor of a heading."""
    text = re.sub(r"[^\w\s-]", "", heading.strip().lower())
    return re.sub(r"\s", "-", text)


def test_version_is_2_0_0() -> None:
    assert __version__ == "2.0.0"


def test_version_consistency() -> None:
    changelog = _read(ROOT / "CHANGELOG.md")
    releases = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", changelog, re.M)
    assert releases[0] == __version__
    iss = _read(ROOT / "packaging" / "installer.iss")
    assert f'#define AppVersion "{__version__}"' in iss
    readme = _read(ROOT / "README.md")
    assert f"version **{__version__}**" in readme
    assert f"RADTHERM-Setup-{__version__}.exe" in readme
    assert f"Version {__version__}" in _read(ROOT / "docs" / "user_manual.md")


def test_icon_sizes() -> None:
    sys.path.insert(0, str(SCRIPTS))
    try:
        import make_icon
    finally:
        sys.path.remove(str(SCRIPTS))
    assert make_icon.read_ico_sizes(make_icon.DEFAULT_OUT) == list(make_icon.SIZES)
    assert list(make_icon.SIZES) == [16, 24, 32, 48, 64, 128, 256]


def test_spec_file() -> None:
    spec = _read(ROOT / "packaging" / "radtherm.spec")
    for needed in (
        '(str(ROOT / "configs"), "configs")',
        '"radtherm/interface/resources"',
        'executable(gui, "RADTHERM", console=False)',
        'executable(cli, "radtherm-cli", console=True)',
        "upx=False",
        "vtkmodules.vtkRenderingOpenGL2",
        "matplotlib.backends.backend_qtagg",
        'collect_data_files("imageio_ffmpeg"',
        "icon=ICON",
    ):
        assert needed in spec, needed
    assert (ROOT / "packaging" / "entry_gui.py").is_file()
    assert (ROOT / "packaging" / "entry_cli.py").is_file()


def test_installer_script() -> None:
    iss = _read(ROOT / "packaging" / "installer.iss")
    for needed in (
        "OutputBaseFilename=RADTHERM-Setup-{#AppVersion}",
        "SetupIconFile=assets\\radtherm.ico",
        "InfoBeforeFile=disclaimer.txt",
        "LicenseFile=..\\LICENSE",
        'Name: "{group}\\{#AppName}"; Filename: "{app}\\{#AppExe}"',
        'Name: "{group}\\Uninstall {#AppName}"; Filename: "{uninstallexe}"',
        "UninstallDisplayIcon={app}\\{#AppExe}",
        "PrivilegesRequiredOverridesAllowed=commandline dialog",
    ):
        assert needed in iss, needed
    assert "not for licensing" in _read(ROOT / "packaging" / "disclaimer.txt").replace("NOT", "not")


def test_release_workflow() -> None:
    wf = _workflow()
    on = wf[True]  # YAML 1.1 reads the key "on" as True
    assert on["push"] == {"tags": ["v*"]}
    assert on["workflow_dispatch"]["inputs"]["tag"]["required"] is True  # re-release a tag
    assert "inputs.tag" in wf["jobs"]["windows-installer"]["env"]["TAG"]
    assert wf["permissions"] == {"contents": "write"}
    job = wf["jobs"]["windows-installer"]
    assert job["runs-on"] == "windows-latest"
    runs = "\n".join(str(step.get("run", "")) for step in job["steps"])
    for needed in (
        '"v${version}"',
        "ruff check .",
        "mypy src",
        "pytest -q",
        "--fail-under=90",
        "choco install innosetup",
        "python scripts/build_release.py --ci",
        "gh release create",
        "gh release upload",
        "RADTHERM-Setup-${VERSION}.exe",
    ):
        assert needed in runs, needed


def test_release_notes_extraction(tmp_path: Path) -> None:
    """The workflow's awk extracts exactly the version's CHANGELOG section."""
    step = next(
        s for s in _workflow()["jobs"]["windows-installer"]["steps"] if "awk" in s.get("run", "")
    )
    awk = re.search(r"awk -v head=\"## \[\$\{VERSION\}\]\" '(.*?)'", step["run"], re.DOTALL)
    assert awk is not None
    changelog = "## [Unreleased]\n\n## [9.9.9] - x\n\nnotes line\n\n## [9.9.8] - y\nold\n"
    (tmp_path / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    try:
        out = subprocess.run(
            ["awk", "-v", "head=## [9.9.9]", awk.group(1), "CHANGELOG.md"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except FileNotFoundError:
        pytest.skip("awk not available")
    assert out.strip() == "notes line"


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_relative_links_resolve(doc: Path) -> None:
    text = _read(doc)
    for target in LINK.findall(text):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        path_part, _, anchor = target.partition("#")
        linked = (doc.parent / path_part).resolve() if path_part else doc
        assert linked.exists(), f"{doc.name}: broken link {target}"
        if anchor and linked.suffix == ".md":
            anchors = {_slug(h) for h in HEADING.findall(_read(linked))}
            assert anchor in anchors, f"{doc.name}: missing anchor {target}"


@pytest.mark.parametrize(
    "doc",
    [ROOT / "README.md", ROOT / "docs" / "user_manual.md", ROOT / "docs" / "theory.md"],
    ids=lambda p: p.name,
)
def test_disclaimer_present(doc: Path) -> None:
    text = _read(doc)
    assert "not** for licensing" in text or "not for licensing" in text
    assert "numerically verified" in text


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: p.name)
def test_no_experimental_validation_claim(doc: Path) -> None:
    """Hard rule 4: 'validated' only ever appears negated."""
    for line in _read(doc).splitlines():
        if re.search(r"experimentally validated|experimental validation", line, re.I):
            assert re.search(r"\bnot\b|\*\*not\*\*", line), line


def test_manual_tables_are_current() -> None:
    sys.path.insert(0, str(SCRIPTS))
    try:
        import docs_tables
    finally:
        sys.path.remove(str(SCRIPTS))
    assert docs_tables.main(["--check"]) == 0
