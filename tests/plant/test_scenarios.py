"""Plant scenarios: parsing, validation errors, CSV output and every bundled scenario headless."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import pytest

from radtherm.plant.scenarios import (
    QUANTITIES,
    list_scenarios,
    load_scenario,
    parse_scenario,
    run_scenario,
    write_scenario_result,
)
from radtherm.utils.exceptions import PlantConfigError
from tests.plant.scenario_cache import CFG, scenario_result

STEMS = [stem for stem, _ in list_scenarios()]


def _base(**over: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "name": "t",
        "description": "test",
        "duration_s": 2.0,
        "initial": {"power_fraction": 1.0},
        "events": [],
        "checks": [],
    }
    data.update(over)
    return data


def test_nine_bundled_scenarios() -> None:
    assert len(STEMS) == 9
    assert STEMS[0] == "01_steady_100"


def test_load_by_path(tmp_path: Path) -> None:
    src = load_scenario("01_steady_100")
    assert src.duration_s > 0
    path = tmp_path / "x.toml"
    path.write_text('name="x"\ndescription="d"\nduration_s=1.0\n[initial]\npower_fraction=1.0\n')
    assert load_scenario(path).name == "x"


def test_unknown_scenario_lists_bundled() -> None:
    with pytest.raises(PlantConfigError) as info:
        load_scenario("no_such_scenario")
    assert "01_steady_100" in info.value.problems[0]


def test_bad_toml(tmp_path: Path) -> None:
    path = tmp_path / "bad.toml"
    path.write_text("name = \n")
    with pytest.raises(PlantConfigError, match="Invalid TOML"):
        load_scenario(path)


@pytest.mark.parametrize(
    ("data", "fragment"),
    [
        (_base(events=[{"time_s": 1.0, "command": "Explode"}]), "unknown command"),
        (
            _base(events=[{"time_s": 1.0, "command": "StopRCP", "args": {"pump": 1}}]),
            "StopRCP",
        ),
        (_base(events=[{"time_s": 5.0, "command": "ReactorTrip"}]), "after the end"),
        (
            _base(checks=[{"quantity": "nope", "op": "<", "value": 1.0, "at_s": 1.0}]),
            "unknown quantity",
        ),
        (
            _base(checks=[{"quantity": "power_fraction", "op": "<", "value": 1.0}]),
            "either at_s or stat",
        ),
        (
            _base(checks=[{"quantity": "trip_cause", "op": "contains", "value": 1.0, "at_s": 1.0}]),
            "'contains' compares text",
        ),
        (
            _base(checks=[{"quantity": "power_fraction", "op": "<", "value": 1.0, "at_s": 9.0}]),
            "outside",
        ),
        (_base(initial={"power_fraction": 0.0}), "initial.power_fraction"),
        (_base(extra=1), "extra"),
    ],
)
def test_validation_errors(data: dict[str, Any], fragment: str) -> None:
    with pytest.raises(PlantConfigError) as info:
        parse_scenario(data, source="t.toml")
    assert "t.toml" in str(info.value)
    assert any(fragment in p for p in info.value.problems), info.value.problems


def test_short_run_and_csv(tmp_path: Path) -> None:
    sc = parse_scenario(
        _base(
            duration_s=3.0,
            record_interval_s=0.5,
            events=[{"time_s": 1.0, "command": "ReactorTrip", "args": {"reason": "manual"}}],
            checks=[
                {"quantity": "trip_cause", "op": "contains", "value": "manual", "at_s": 2.0},
                {"quantity": "power_fraction", "op": "<", "value": 0.5, "at_s": 3.0},
                {
                    "quantity": "power_fraction",
                    "op": "near",
                    "value": 1.0,
                    "tolerance": 1e-3,
                    "stat": "max",
                    "to_s": 0.5,
                },
            ],
        )
    )
    result = run_scenario(sc, CFG)
    assert result.passed, [(c.check, c.observed) for c in result.checks]
    assert result.times_s[0] == 0.0
    assert result.times_s[-1] == pytest.approx(3.0)
    assert len(result.times_s) == 7
    files = write_scenario_result(result, tmp_path / "out")
    assert {f.name for f in files} == {"trends.csv", "events.csv", "checks.csv"}
    rows = list(csv.reader((tmp_path / "out" / "trends.csv").open(encoding="utf-8")))
    assert "educational" in rows[0][0].lower()
    assert rows[1][0] == "time_s" and rows[1][-1] == "trip_cause"
    assert len(rows) == 2 + 7
    events = (tmp_path / "out" / "events.csv").read_text(encoding="utf-8")
    assert "manual" in events


def test_failing_check_is_reported() -> None:
    sc = parse_scenario(
        _base(checks=[{"quantity": "tripped", "op": ">", "value": 0.5, "at_s": 2.0}])
    )
    result = run_scenario(sc, CFG)
    assert not result.passed
    assert result.checks[0].observed == 0.0


def test_quantities_cover_trend_columns() -> None:
    s = scenario_result("01_steady_100")
    assert set(s.trends) | {"trip_cause"} == set(QUANTITIES)


@pytest.mark.slow
@pytest.mark.parametrize("stem", STEMS)
def test_bundled_scenario_passes_headless(stem: str) -> None:
    result = scenario_result(stem)
    failed = [(c.check.description, c.observed) for c in result.checks if not c.passed]
    assert not failed
    assert result.checks, "every bundled scenario carries checks"
