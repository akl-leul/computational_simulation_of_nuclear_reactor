"""Blueprint export (PDF / SVG / 300-dpi PNG) and the Phase 09 gallery script."""

import importlib.util
import logging
import re
from datetime import date
from pathlib import Path

import pytest
from PIL import Image

from radtherm.config import load_preset
from radtherm.visualization.blueprint import PAPER, all_sheets, export_sheets

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "phase09_blueprints.py"
A3_PNG_PX = (4960, 3507)
"""A3 at 300 dpi: 420/25.4·300 = 4960.6 and 297/25.4·300 = 3507.9; matplotlib truncates."""


def test_export_formats(tmp_path: Path) -> None:
    sheets = all_sheets(load_preset("pwr_reference"), theme=PAPER, issued=date(2026, 12, 7))
    written = export_sheets(sheets, tmp_path, stem="rt")
    names = [p.name for p in written]
    assert names == [
        "rt.pdf",
        *(f"rt_{k}.svg" for k in range(1, 5)),
        *(f"rt_{k}.png" for k in range(1, 5)),
    ]
    pdf = (tmp_path / "rt.pdf").read_bytes()
    assert len(re.findall(rb"/Type\s*/Page\b", pdf)) == 4
    svg = (tmp_path / "rt_1.svg").read_text(encoding="utf-8")
    assert "Ø8.19" in svg and "12.60" in svg and "RADTHERM" in svg  # text kept as text
    assert "12.60" in (tmp_path / "rt_3.svg").read_text(encoding="utf-8")
    for k in range(1, 5):
        with Image.open(tmp_path / f"rt_{k}.png") as img:
            assert img.size == A3_PNG_PX
            assert img.info.get("dpi", (0, 0))[0] == pytest.approx(300, abs=0.5)
    again = export_sheets(sheets[:1], tmp_path / "again", stem="rt", formats=("svg", "png"))
    assert again[0].read_bytes() == (tmp_path / "rt_1.svg").read_bytes()
    assert again[1].read_bytes() == (tmp_path / "rt_1.png").read_bytes()


def test_export_errors(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no figures"):
        export_sheets([], tmp_path, stem="x")
    sheets = all_sheets(load_preset("pwr_reference"), theme=PAPER, issued=date(2026, 12, 7))
    with pytest.raises(ValueError, match="unknown export format"):
        export_sheets(sheets, tmp_path, stem="x", formats=("dxf",))


def test_blueprint_script(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("phase09_blueprints", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    level = logging.getLogger("radtherm").level
    assert module.main(["--out", str(tmp_path), "--formats", "pdf", "svg"]) == 0
    assert logging.getLogger("radtherm").level == level
    names = {p.name for p in tmp_path.iterdir()}
    for theme in ("blueprint", "paper", "dark"):
        assert f"sheets_{theme}.pdf" in names
        assert {f"sheets_{theme}_{k}.svg" for k in range(1, 5)} <= names
        assert {f"overlay_{theme}.pdf", f"overlay_{theme}_1.svg"} <= names
    assert len(names) == 3 * (1 + 4 + 1 + 1)
