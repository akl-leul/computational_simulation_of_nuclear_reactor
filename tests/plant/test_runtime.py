"""Plant runtime: state bus, synchronous runs, threads and time control."""

from __future__ import annotations

import threading
import time

import pytest

from radtherm.plant.commands import (
    MoveRodBank,
    Pause,
    ReactorTrip,
    Resume,
    SetExternalReactivity,
    SetTimeScale,
    Step,
)
from radtherm.plant.config import load_plant_config
from radtherm.plant.hot_channel import FROZEN_ALARM
from radtherm.plant.model import PlantModel
from radtherm.plant.runtime import PlantRuntime, StateBus, TrendSample

CFG = load_plant_config()
DT = CFG.runtime.time_step_s


def _wait(cond: object, timeout: float = 10.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():  # type: ignore[operator]
            return True
        time.sleep(0.01)
    return False


def test_bus_trends_and_events() -> None:
    model = PlantModel(CFG)
    s = model.initial_state()
    bus = StateBus(s, trend_interval_s=1.0, trend_points=3)
    assert bus.latest() is s and bus.version == 0
    for _ in range(round(5.0 / DT)):
        s = model.step(s, DT)
        bus.publish(s)
    assert bus.version == round(5.0 / DT)
    trends = bus.trends()
    assert len(trends) == 3  # ring buffer
    assert [round(t.time_s) for t in trends] == [3, 4, 5]
    bus.publish(model.apply(s, ReactorTrip("bus")))
    assert bus.events()[-1][1] == "REACTOR TRIP: bus"
    assert TrendSample.of(s).power_fraction == s.power_fraction


def test_bus_is_safe_under_concurrent_readers() -> None:
    model = PlantModel(CFG)
    s = model.initial_state()
    bus = StateBus(s, 0.1, 100)
    stop = threading.Event()
    errors: list[BaseException] = []

    def read() -> None:
        try:
            while not stop.is_set():
                bus.latest()
                bus.trends()
                bus.events()
        except BaseException as exc:  # pragma: no cover - would fail the test
            errors.append(exc)

    readers = [threading.Thread(target=read) for _ in range(4)]
    for r in readers:
        r.start()
    for _ in range(500):
        s = model.step(s, DT)
        bus.publish(s)
    stop.set()
    for r in readers:
        r.join()
    assert not errors and bus.version == 500


def test_run_for_applies_commands_and_runs_the_hot_rod() -> None:
    rt = PlantRuntime(CFG)
    peak0 = rt.state.hot_rod.peak_fuel_K
    rt.submit(ReactorTrip("test"))
    s = rt.run_for(3.0)
    assert s.time_s == pytest.approx(3.0)
    assert s.tripped
    assert s.hot_rod.time_s == pytest.approx(2.0)  # the 3rd chunk shows up one step later
    s = rt.run_for(DT)
    assert s.hot_rod.time_s == pytest.approx(3.0)
    assert s.hot_rod.peak_fuel_K < peak0
    assert rt.bus.latest() is s
    assert any("REACTOR TRIP" in e for _, e in rt.bus.events())


def test_frozen_rod_raises_the_alarm_once() -> None:
    rt = PlantRuntime(CFG)
    rt.submit(SetExternalReactivity(500.0))  # power runs away, held by feedback only
    rt.submit(MoveRodBank("CD", 0.0))
    assert rt.adapter is not None
    rt.adapter.frozen = True
    rt.adapter.message = f"{FROZEN_ALARM}: test"
    rt.run_for(2.0)
    alarms = [e for _, e in rt.bus.events() if e.startswith(FROZEN_ALARM)]
    assert alarms == [f"{FROZEN_ALARM}: test"]
    assert rt.state.hot_rod.frozen


def test_thread_runs_pauses_steps_and_stops() -> None:
    rt = PlantRuntime(CFG, hot_rod=False)
    rt.start()
    rt.start()  # second start is a no-op
    try:
        assert rt.running
        rt.submit(SetTimeScale(10.0))
        assert _wait(lambda: rt.bus.latest().time_s > 1.0)
        with pytest.raises(RuntimeError):
            rt.run_for(1.0)
        rt.submit(Pause())
        assert _wait(lambda: rt.paused)
        time.sleep(0.05)
        t_paused = rt.bus.latest().time_s
        time.sleep(0.1)
        assert rt.bus.latest().time_s == t_paused
        rt.submit(Step(5))
        assert _wait(lambda: rt.bus.latest().time_s >= t_paused + 5 * DT - 1e-9)
        assert rt.bus.latest().time_s == pytest.approx(t_paused + 5 * DT)
        rt.submit(Resume())
        assert _wait(lambda: rt.bus.latest().time_s > t_paused + 0.5)
    finally:
        rt.stop()
    assert not rt.running


def test_hot_rod_worker_thread_updates_status() -> None:
    rt = PlantRuntime(CFG)
    rt.start()
    try:
        rt.submit(SetTimeScale(10.0))
        assert _wait(lambda: rt.bus.latest().hot_rod.time_s >= CFG.hot_channel.chunk_s, 30.0)
    finally:
        rt.stop()


def test_slow_thread_slips_instead_of_jumping() -> None:
    now = [0.0]
    rt = PlantRuntime(CFG, hot_rod=False, clock=lambda: now[0])
    rt.start()
    try:
        now[0] = 1000.0  # a long stall
        assert _wait(lambda: rt.bus.latest().time_s > 0.0)
        time.sleep(0.05)
        assert rt.bus.latest().time_s <= 600 * DT + 1e-9
    finally:
        rt.stop()


def test_model_error_stops_the_thread_and_is_published() -> None:
    rt = PlantRuntime(CFG, hot_rod=False)
    rt.start()
    try:
        rt.submit(SetExternalReactivity(2.0 * CFG.kinetics.beta / 1e-5))  # prompt critical
        assert _wait(lambda: not rt.running)
    finally:
        rt.stop()
    assert "prompt critical" in rt.error
    assert rt.bus.events()[-1][1].startswith("PLANT MODEL STOPPED")


def test_hot_rod_result_matches_its_status() -> None:
    """The hand-off shows exactly the hot channel the plant reports (M7)."""
    import numpy as np

    from radtherm.domain.results import SteadyResult, TransientResult

    rt = PlantRuntime(CFG, hot_rod=True)
    result, status = rt.hot_rod_result()  # type: ignore[misc]
    assert isinstance(result, SteadyResult) and status.time_s == 0.0
    assert status.peak_fuel_K == float(np.max(result.field.T_fuel_K))
    rt.run_for(2.0 * CFG.hot_channel.chunk_s)
    result, status = rt.hot_rod_result()  # type: ignore[misc]
    assert isinstance(result, TransientResult)
    last = result.state_at(result.n_times - 1)
    assert status.peak_fuel_K == float(np.max(last.T_fuel_K))
    assert status.peak_clad_K == float(np.max(last.T_clad_K))
    assert status.outlet_K == float(last.T_bulk_K[-1])
    assert status.time_s == pytest.approx(2.0 * CFG.hot_channel.chunk_s)
    assert PlantRuntime(CFG, hot_rod=False).hot_rod_result() is None
