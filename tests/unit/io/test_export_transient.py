import json
from pathlib import Path

import pandas as pd
import pytest

from radtherm.io.export import TRANSIENT_FILES, write_transient_results
from radtherm.solver.transient import solve_transient
from radtherm.utils.exceptions import ExportError
from tests.steady_case import modified


def test_write_transient(tmp_path: Path) -> None:
    res = solve_transient(
        modified(
            scenario={"kind": "power_step", "time_s": 0.5, "power_factor": 1.1},
            **{"numerics.end_time_s": 2.0, "numerics.n_axial": 10},
        )
    )
    files = write_transient_results(res, tmp_path, snapshots=True)
    assert sorted(p.name for p in files) == sorted(TRANSIENT_FILES.values())
    hist = pd.read_csv(tmp_path / TRANSIENT_FILES["history"])
    assert len(hist) == res.n_times == 21
    assert hist["power_W"].iloc[-1] == pytest.approx(1.1 * 65148.0)
    axial = pd.read_csv(tmp_path / TRANSIENT_FILES["axial"])
    assert len(axial) == 21 * 10
    data = json.loads((tmp_path / TRANSIENT_FILES["summary"]).read_text(encoding="utf-8"))
    assert data["mode"] == "transient" and data["completed"] is True
    assert data["case"]["scenario"]["kind"] == "power_step"
    only = write_transient_results(res, tmp_path / "b")
    assert len(only) == 2
    blocker = tmp_path / "f"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(ExportError):
        write_transient_results(res, blocker / "x")
