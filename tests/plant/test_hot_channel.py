"""Hot-rod adapter: case construction, chunking and the freeze at the model limit."""

from __future__ import annotations

import logging

import numpy as np
import pytest

from radtherm.plant.config import load_plant_config
from radtherm.plant.hot_channel import (
    FROZEN_ALARM,
    BoundarySample,
    HotChannelAdapter,
    _quiet_v1_logs,
    _QuietChunks,
    hot_rod_case,
)
from radtherm.plant.model import PlantModel

CFG = load_plant_config()
CHUNK = CFG.hot_channel.chunk_s


def _samples(t0: float, power: float, flow: float, inlet: float) -> list[BoundarySample]:
    return [BoundarySample(t0 + t, power, flow, inlet) for t in np.linspace(0.0, CHUNK, 11)]


@pytest.fixture(scope="module")
def adapter_status() -> HotChannelAdapter:
    return HotChannelAdapter(CFG)


def test_hot_rod_case_uses_plant_values() -> None:
    case = hot_rod_case(CFG)
    op = case.operating
    assert op.pressure_Pa == CFG.pressure_Pa
    assert op.mass_flow_kg_s == pytest.approx(CFG.flow_per_rod_kg_s)
    assert op.linear_heat_rate_avg_W_m == pytest.approx(
        CFG.core.average_linear_heat_rate_W_m * CFG.hot_channel.enthalpy_rise_factor
    )
    assert case.numerics.end_time_s == CHUNK
    assert case.scenario.kind == "none"


def test_chunk_case_interpolates_to_the_v1_grid(adapter_status: HotChannelAdapter) -> None:
    samples = [
        BoundarySample(0.0, 1.0, 1.0, 565.0),
        BoundarySample(CHUNK, 0.5, 0.9, 560.0),
    ]
    case = adapter_status.chunk_case(samples)
    sc = case.scenario
    assert sc.kind == "tabulated"
    n = round(CHUNK / CFG.hot_channel.time_step_s) + 1
    assert len(sc.times_s) == n
    assert sc.power_factor[0] == 1.0 and sc.power_factor[-1] == pytest.approx(0.5)
    assert sc.power_factor[n // 2] == pytest.approx(0.75)
    assert sc.inlet_temperature_K[-1] == pytest.approx(560.0)


def test_from_state_samples_relative_flow() -> None:
    s = PlantModel(CFG).initial_state()
    b = BoundarySample.from_state(s, CFG.core_flow_kg_s)
    assert b.power_fraction == pytest.approx(1.0)
    assert b.flow_fraction == pytest.approx(1.0)
    assert b.inlet_K == CFG.cold_leg_temperature_K


def test_power_drop_cools_the_rod() -> None:
    adapter = HotChannelAdapter(CFG)
    peak0 = adapter.status.peak_fuel_K
    status = adapter.advance(_samples(0.0, 0.3, 1.0, CFG.cold_leg_temperature_K))
    assert not status.frozen and status.time_s == CHUNK
    assert status.peak_fuel_K < peak0 - 100.0
    assert adapter.chunks == 1 and adapter.last_result is not None


def test_rod_freezes_outside_the_single_phase_model() -> None:
    adapter = HotChannelAdapter(CFG)
    before = adapter.status
    status = adapter.advance(_samples(0.0, 2.5, 0.2, CFG.cold_leg_temperature_K))
    assert status.frozen
    assert status.message.startswith(FROZEN_ALARM)
    assert status.peak_fuel_K == before.peak_fuel_K  # last valid state kept
    later = adapter.advance(_samples(CHUNK, 1.0, 1.0, CFG.cold_leg_temperature_K))
    assert later.frozen and later.time_s == pytest.approx(2 * CHUNK)


def test_quiet_filter_only_on_its_own_thread() -> None:
    f = _QuietChunks()
    rec = logging.LogRecord("radtherm.solver", logging.WARNING, "", 0, "x", None, None)
    err = logging.LogRecord("radtherm.solver", logging.ERROR, "", 0, "x", None, None)
    assert f.filter(rec)
    with _quiet_v1_logs(True):
        assert not f.filter(rec)
        assert f.filter(err)
    assert f.filter(rec)
