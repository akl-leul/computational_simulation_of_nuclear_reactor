import logging
import sys
import types
from typing import Any

import numpy as np
import pytest

from radtherm.config.loader import load_preset
from radtherm.config.materials import CoolantProperties
from radtherm.physics.properties import (
    COOLPROP_FLUID,
    ConstantProperties,
    CoolantState,
    CoolPropProperties,
    PropertyProvider,
    make_property_provider,
)
from radtherm.utils.exceptions import PhysicsRangeError

P_SYS = 15.5e6


@pytest.fixture
def coolant_cfg() -> CoolantProperties:
    return load_preset("pwr_reference").materials.coolant


@pytest.fixture
def fake_coolprop(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    """Inject a fake CoolProp package whose PropsSI records its calls."""
    calls: list[tuple[Any, ...]] = []
    values = {"D": 740.0, "C": 5400.0, "L": 0.57, "V": 9.2e-5}

    def props_si(out: str, k1: str, v1: float, k2: str, v2: float, fluid: str) -> float:
        calls.append((out, k1, v1, k2, v2, fluid))
        if v1 == 401.0:
            raise ValueError("bad state")
        if v1 == 402.0:
            return float("nan")
        return values[out]

    pkg = types.ModuleType("CoolProp")
    sub = types.ModuleType("CoolProp.CoolProp")
    sub.PropsSI = props_si  # type: ignore[attr-defined]
    pkg.CoolProp = sub  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "CoolProp", pkg)
    monkeypatch.setitem(sys.modules, "CoolProp.CoolProp", sub)
    return calls


@pytest.fixture
def no_coolprop(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "CoolProp", None)
    monkeypatch.setitem(sys.modules, "CoolProp.CoolProp", None)


def test_constant_provider(coolant_cfg: CoolantProperties) -> None:
    prov = ConstantProperties(coolant_cfg)
    assert isinstance(prov, PropertyProvider)
    assert prov.name == "constant"
    s = prov.coolant(np.linspace(565.0, 600.0, 7), P_SYS)
    assert s.size == 7
    assert np.all(s.density_kg_m3 == coolant_cfg.density_kg_m3)
    assert np.all(s.specific_heat_J_kgK == coolant_cfg.specific_heat_J_kgK)
    assert np.all(s.conductivity_W_mK == coolant_cfg.conductivity_W_mK)
    assert np.all(s.viscosity_Pa_s == coolant_cfg.viscosity_Pa_s)
    assert not s.density_kg_m3.flags.writeable
    assert prov.coolant(570.0, P_SYS).size == 1


@pytest.mark.parametrize(
    ("T", "p"),
    [
        (np.nan, P_SYS),
        (-1.0, P_SYS),
        (570.0, 0.0),
        (np.ones((2, 2)), P_SYS),
        (np.ones(3), np.ones(2)),
    ],
)
def test_constant_provider_rejects_bad_states(
    coolant_cfg: CoolantProperties, T: Any, p: Any
) -> None:
    with pytest.raises(PhysicsRangeError):
        ConstantProperties(coolant_cfg).coolant(T, p)


def test_coolant_state_validation() -> None:
    one = np.ones(3)
    with pytest.raises(PhysicsRangeError, match="1-D"):
        CoolantState(np.ones((2, 2)), one, one, one)
    with pytest.raises(PhysicsRangeError, match="shape"):
        CoolantState(one, np.ones(2), one, one)
    with pytest.raises(PhysicsRangeError, match="> 0"):
        CoolantState(one, one, -one, one)


def test_coolprop_fallback(
    coolant_cfg: CoolantProperties, no_coolprop: None, caplog: pytest.LogCaptureFixture
) -> None:
    cfg = coolant_cfg.replace(model="coolprop")
    with caplog.at_level(logging.WARNING):
        info = make_property_provider(cfg)
    assert info.fell_back
    assert info.requested == "coolprop"
    assert info.name == "constant"
    assert isinstance(info.provider, ConstantProperties)
    assert any("falling back" in r.message and r.levelno == logging.WARNING for r in caplog.records)


def test_constant_requested(coolant_cfg: CoolantProperties) -> None:
    info = make_property_provider(coolant_cfg)
    assert (info.name, info.requested, info.fell_back) == ("constant", "constant", False)


def test_coolprop_provider_with_fake_module(
    coolant_cfg: CoolantProperties, fake_coolprop: list[tuple[Any, ...]]
) -> None:
    info = make_property_provider(coolant_cfg.replace(model="coolprop"))
    assert not info.fell_back
    assert info.name == "coolprop"
    s = info.provider.coolant(np.array([565.0, 590.0]), P_SYS)
    assert np.all(s.density_kg_m3 == 740.0)
    assert np.all(s.viscosity_Pa_s == 9.2e-5)
    assert len(fake_coolprop) == 8
    assert {c[0] for c in fake_coolprop} == {"D", "C", "L", "V"}
    assert all(c[1] == "T" and c[3] == "P" and c[4] == P_SYS for c in fake_coolprop)
    assert all(c[5] == COOLPROP_FLUID for c in fake_coolprop)
    assert {c[2] for c in fake_coolprop} == {565.0, 590.0}


def test_coolprop_two_phase_rejected(fake_coolprop: list[tuple[Any, ...]]) -> None:
    prov = CoolPropProperties()
    with pytest.raises(PhysicsRangeError, match="not subcooled"):
        prov.coolant(620.0, P_SYS)  # T_sat(15.5 MPa) = 617.94 K


@pytest.mark.parametrize(("T", "match"), [(401.0, "failed"), (402.0, "returned")])
def test_coolprop_errors(fake_coolprop: list[tuple[Any, ...]], T: float, match: str) -> None:
    with pytest.raises(PhysicsRangeError, match=match):
        CoolPropProperties().coolant(T, P_SYS)


def test_coolprop_unavailable_raises(no_coolprop: None) -> None:
    with pytest.raises(ImportError):
        CoolPropProperties()


def test_coolprop_real() -> None:
    pytest.importorskip("CoolProp")
    s = CoolPropProperties().coolant(565.0, P_SYS)
    assert s.density_kg_m3[0] == pytest.approx(740.0, rel=0.05)
