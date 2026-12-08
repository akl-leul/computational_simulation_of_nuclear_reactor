"""Pickable plant parts and their info cards (M8; pure: no Panda3D, no Qt).

Every pickable 3D part has a key (``vessel``, ``sg2``, ``bank:D``, ``assembly17`` …), a title, two
or three educational sentences and live values read directly from :class:`PlantState` (or, for
the illustrative radial assembly shape, from :class:`VisualState`). A value that the plant model
does not compute is flagged ``illustrative`` so the card can show a badge.

Values stay in SI (K, Pa, W, kg/s, fractions); the GUI converts at its boundary.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from radtherm.plant.config import PlantConfig
from radtherm.plant.state import PlantState
from radtherm.plant3d.layout import assembly_positions
from radtherm.plant3d.mapping import VisualState

PCM = 1e-5
"""Reactivity unit: 1 pcm = 10⁻⁵ Δk/k."""


@dataclass(frozen=True)
class CardValue:
    """One live line of a card.

    Attributes:
        key: Unique series id (``sg1.level``) for sparklines.
        label: Text shown.
        value: SI value (bools for on/off states).
        unit: SI unit symbol ("" for fractions and flags).
        illustrative: The model does not compute it (visual only).
    """

    key: str
    label: str
    value: float | bool
    unit: str = ""
    illustrative: bool = False


@dataclass(frozen=True)
class InfoCard:
    """The card of a pickable part."""

    key: str
    title: str
    text: str
    values: tuple[CardValue, ...]
    system: str
    """System it belongs to, for system highlight (``primary``, ``secondary``, ``core`` …)."""

    @property
    def illustrative(self) -> bool:
        """At least one value is illustrative."""
        return any(v.illustrative for v in self.values)


@dataclass(frozen=True)
class Pickable:
    """Static description of a pickable part."""

    key: str
    title: str
    text: str
    system: str


_STATIC: dict[str, tuple[str, str, str]] = {
    "containment": (
        "Containment building",
        "A thick reinforced-concrete shell around the whole reactor coolant system. It is the "
        "last physical barrier between the radioactive inventory and the environment. "
        "In this generic model it is a visual shell only.",
        "building",
    ),
    "auxiliary_building": (
        "Auxiliary building",
        "Houses support systems such as chemical and volume control, cooling-water and "
        "ventilation equipment. Its systems are not modelled here.",
        "building",
    ),
    "fuel_building": (
        "Fuel building",
        "Stores new and spent fuel assemblies under water, which cools them and shields their "
        "radiation. It is shown for context only.",
        "building",
    ),
    "turbine_hall": (
        "Turbine hall",
        "Holds the turbine-generator, the condensers and the feedwater pumps of the secondary "
        "side. Steam made in the steam generators is turned into electricity here.",
        "secondary",
    ),
    "control_room": (
        "Main control room",
        "Operators watch and run the plant from the horseshoe console. The wall display shows "
        "the headline values; the Qt console below the 3D view gives you the same controls.",
        "building",
    ),
    "vessel": (
        "Reactor pressure vessel",
        "A thick steel vessel that holds the core. Cold-leg water flows down the downcomer, up "
        "through the fuel and leaves hot through the outlet nozzles. Core power follows lumped "
        "point kinetics with decay heat.",
        "core",
    ),
    "pressurizer": (
        "Pressurizer",
        "A tall vessel half full of water and half steam that sets the primary pressure. "
        "Electric heaters raise the pressure; cold spray lowers it.",
        "primary",
    ),
    "turbine": (
        "Turbine-generator",
        "Steam expands through the turbine stages and spins the generator. The governor valve "
        "sets how much steam it takes, and so the electrical load.",
        "secondary",
    ),
    "transformer": (
        "Main transformer",
        "Steps the generator voltage up for the grid. The value shown is the gross electrical "
        "output of the generator.",
        "electrical",
    ),
}

_PER_LOOP: dict[str, tuple[str, str, str]] = {
    "sg": (
        "Steam generator {n}",
        "Hot primary water flows through thousands of U-tubes and boils the secondary water "
        "around them. The steam goes to the turbine; the level is kept by the feedwater control.",
        "secondary",
    ),
    "rcp": (
        "Reactor coolant pump {n}",
        "A large centrifugal pump that drives the coolant round loop {n}. After a pump trip its "
        "flywheel keeps the flow coasting down for a while.",
        "primary",
    ),
    "loop_piping": (
        "Primary loop {n}",
        "The hot leg carries water from the vessel to the steam generator; the cold leg returns "
        "it through the pump. Colour shows temperature, particle speed shows flow.",
        "primary",
    ),
}

_SHARED: dict[str, tuple[str, str, str]] = {
    "condenser": (
        "Condenser",
        "Turns the exhaust steam back into water under vacuum by rejecting heat to cooling "
        "water. The heat shown is for all condenser shells together.",
        "secondary",
    ),
    "fw_pump": (
        "Feedwater pump",
        "Pumps condensate back into the steam generators against their pressure. The flow shown "
        "is the total feedwater flow to all steam generators.",
        "secondary",
    ),
    "cooling_tower": (
        "Cooling tower",
        "Rejects the condenser heat to the air; the plume grows with the heat rejected. The heat "
        "shown is the total for the plant.",
        "secondary",
    ),
}

_ASSEMBLY = (
    "Fuel assembly {n}",
    "A square bundle of fuel rods held by grids. Assemblies near the centre run hotter than "
    "those at the edge. The relative power uses an illustrative radial shape; the plant model "
    "itself is lumped.",
    "core",
)

_BANK = (
    "Rod bank {name}",
    "Control rod clusters that absorb neutrons. Inserting the bank adds negative reactivity "
    "and lowers the power; all banks drop on a reactor trip.",
    "core",
)

_LOOP_KEY = re.compile(r"^(sg|rcp)(\d+)$|^loop(\d+)_piping$")
_SHARED_KEY = re.compile(r"^(condenser|fw_pump|cooling_tower)(\d+)$")
_ASSEMBLY_KEY = re.compile(r"^assembly(\d+)$")
_RCCA_NODE = re.compile(r"^rcca_(.+)_-?\d+_-?\d+$")
_SHARED_COUNTS = {"condenser": 2, "fw_pump": 2, "cooling_tower": 2}


def pickable_keys(cfg: PlantConfig) -> tuple[str, ...]:
    """Every pickable part of a plant."""
    keys = list(_STATIC)
    for k in range(1, cfg.loops + 1):
        keys += [f"sg{k}", f"rcp{k}", f"loop{k}_piping"]
    for name, count in _SHARED_COUNTS.items():
        keys += [f"{name}{i}" for i in range(1, count + 1)]
    keys += [f"bank:{b.name}" for b in cfg.rod_banks]
    keys += [f"assembly{i}" for i in range(len(assembly_positions()))]
    return tuple(keys)


def key_of_node(name: str) -> str | None:
    """Pickable key of a scene node name, or ``None`` if the node is not pickable."""
    if name in _STATIC or _LOOP_KEY.match(name) or _SHARED_KEY.match(name):
        return name
    if _ASSEMBLY_KEY.match(name):
        return name
    m = _RCCA_NODE.match(name)
    if m:
        return f"bank:{m.group(1)}"
    return None


def pickable(key: str, cfg: PlantConfig) -> Pickable:
    """Static title, text and system of a key.

    Raises:
        KeyError: If the key is not a pickable of this plant.
    """
    if key not in pickable_keys(cfg):
        raise KeyError(key)
    if key in _STATIC:
        return Pickable(key, *_STATIC[key])
    m = _LOOP_KEY.match(key)
    if m:
        kind, n = ("loop_piping", m.group(3)) if m.group(3) else (m.group(1), m.group(2))
        title, text, system = _PER_LOOP[kind]
        return Pickable(key, title.format(n=n), text.format(n=n), system)
    m = _SHARED_KEY.match(key)
    if m:
        title, text, system = _SHARED[m.group(1)]
        return Pickable(key, f"{title} {m.group(2)}", text, system)
    m = _ASSEMBLY_KEY.match(key)
    if m:
        title, text, system = _ASSEMBLY
        return Pickable(key, title.format(n=int(m.group(1)) + 1), text, system)
    name = key.split(":", 1)[1]
    title, text, system = _BANK
    return Pickable(key, title.format(name=name), text, system)


def _v(key: str, label: str, value: float | bool, unit: str = "") -> CardValue:
    return CardValue(key, label, value, unit)


def _vessel(s: PlantState) -> list[CardValue]:
    return [
        _v("core.power", "Thermal power", s.thermal_power_W, "W"),
        _v("core.n", "Fission power (relative)", s.n),
        _v("core.reactivity", "Reactivity", s.reactivity / PCM, "pcm"),
        _v("core.inlet", "Core inlet temperature", s.core_inlet_K, "K"),
        _v("core.outlet", "Upper plenum temperature", s.rcs.upper_plenum_K, "K"),
        _v("core.fuel", "Fuel temperature (lumped)", s.fuel_K, "K"),
        _v("core.flow", "Core flow", s.core_flow_kg_s, "kg/s"),
        _v("core.tripped", "Reactor tripped", s.tripped),
    ]


def _pressurizer(s: PlantState) -> list[CardValue]:
    p = s.pressurizer
    return [
        _v("pzr.pressure", "Pressure", p.pressure_Pa, "Pa"),
        _v("pzr.level", "Level", p.level_fraction),
        _v("pzr.heater", "Heater power", p.heater_W, "W"),
        _v("pzr.spray", "Spray flow", p.spray_kg_s, "kg/s"),
        _v("pzr.surge", "Surge flow", p.surge_kg_s, "kg/s"),
    ]


def _sg(s: PlantState, k: int) -> list[CardValue]:
    sec, rcs, n = s.secondary, s.rcs, k + 1
    return [
        _v(f"sg{n}.pressure", "Steam pressure", sec.steam_pressure_Pa[k], "Pa"),
        _v(f"sg{n}.level", "Level (narrow range)", sec.level_fraction[k]),
        _v(f"sg{n}.heat", "Heat transferred", rcs.sg_heat_W[k], "W"),
        _v(f"sg{n}.steam", "Steam flow to turbine", sec.turbine_flow_kg_s[k], "kg/s"),
        _v(f"sg{n}.feed", "Feedwater flow", sec.feed_flow_kg_s[k], "kg/s"),
        _v(f"sg{n}.t_in", "Primary inlet temperature", rcs.sg_inlet_K[k], "K"),
        _v(f"sg{n}.t_out", "Primary outlet temperature", rcs.sg_outlet_K[k], "K"),
    ]


def _rcp(s: PlantState, k: int) -> list[CardValue]:
    rcs, n = s.rcs, k + 1
    return [
        _v(f"rcp{n}.speed", "Speed (fraction)", rcs.pump_speed[k]),
        _v(f"rcp{n}.running", "Motor running", rcs.pump_running[k]),
        _v(f"rcp{n}.flow", "Loop flow", rcs.loop_flow_kg_s[k], "kg/s"),
    ]


def _loop(s: PlantState, k: int) -> list[CardValue]:
    rcs, n = s.rcs, k + 1
    return [
        _v(f"loop{n}.hot", "Hot-leg temperature", rcs.hot_leg_K[k], "K"),
        _v(f"loop{n}.cold", "Cold-leg temperature", rcs.cold_leg_K[k], "K"),
        _v(f"loop{n}.flow", "Loop flow", rcs.loop_flow_kg_s[k], "kg/s"),
    ]


def _turbine(s: PlantState) -> list[CardValue]:
    sec = s.secondary
    return [
        _v("tg.input", "Steam power in", sec.turbine_input_W, "W"),
        _v("tg.electric", "Electrical output", sec.electric_W, "W"),
        _v("tg.speed", "Speed (fraction)", sec.turbine_speed),
        _v("tg.valve", "Governor valve", sec.valve),
        _v("tg.tripped", "Turbine tripped", sec.turbine_tripped),
    ]


def _bank(s: PlantState, cfg: PlantConfig, name: str) -> list[CardValue]:
    i = [b.name for b in cfg.rod_banks].index(name)
    bank = cfg.rod_banks[i]
    return [
        _v(f"bank.{name}.insertion", "Insertion (0 out, 1 in)", s.rod_insertion[i]),
        _v(f"bank.{name}.target", "Target insertion", s.rod_target[i]),
        _v(f"bank.{name}.worth", "Integral worth", bank.worth_pcm, "pcm"),
        _v("core.rho_rods", "All-rod reactivity", s.rho_rods / PCM, "pcm"),
    ]


def card_values(
    key: str, state: PlantState, cfg: PlantConfig, vis: VisualState | None = None
) -> tuple[CardValue, ...]:
    """Live values of a pickable (empty for parts with nothing modelled)."""
    sec = state.secondary
    simple: dict[str, Callable[[], list[CardValue]]] = {
        "vessel": lambda: _vessel(state),
        "pressurizer": lambda: _pressurizer(state),
        "turbine": lambda: _turbine(state),
        "turbine_hall": lambda: [_v("tg.electric", "Electrical output", sec.electric_W, "W")],
        "transformer": lambda: [_v("tg.electric", "Electrical output", sec.electric_W, "W")],
        "control_room": lambda: [
            _v("core.power", "Thermal power", state.thermal_power_W, "W"),
            _v("tg.electric", "Electrical output", sec.electric_W, "W"),
            _v("core.tripped", "Reactor tripped", state.tripped),
        ],
    }
    if key in simple:
        return tuple(simple[key]())
    if key in _STATIC:
        return ()
    m = _LOOP_KEY.match(key)
    if m:
        if m.group(3):
            return tuple(_loop(state, int(m.group(3)) - 1))
        k = int(m.group(2)) - 1
        return tuple(_sg(state, k) if m.group(1) == "sg" else _rcp(state, k))
    m = _SHARED_KEY.match(key)
    if m:
        kind = m.group(1)
        if kind == "fw_pump":
            return (_v("feed.total", "Total feedwater flow", sum(sec.feed_flow_kg_s), "kg/s"),)
        return (_v("condenser.heat", "Heat rejected", sec.condenser_W, "W"),)
    m = _ASSEMBLY_KEY.match(key)
    if m:
        i = int(m.group(1))
        out = [_v("core.fuel", "Fuel temperature (core lumped)", state.fuel_K, "K")]
        if vis is not None:
            out.insert(
                0,
                CardValue(
                    f"assembly{i}.power",
                    "Relative power (radial shape × core power)",
                    vis.assembly_glow[i],
                    illustrative=True,
                ),
            )
        return tuple(out)
    return tuple(_bank(state, cfg, key.split(":", 1)[1]))


def info_card(
    key: str, state: PlantState, cfg: PlantConfig, vis: VisualState | None = None
) -> InfoCard:
    """The card of ``key`` for this snapshot.

    Raises:
        KeyError: If the key is not a pickable of this plant.
    """
    p = pickable(key, cfg)
    return InfoCard(key, p.title, p.text, card_values(key, state, cfg, vis), p.system)


def system_keys(system: str, cfg: PlantConfig) -> tuple[str, ...]:
    """Pickables that belong to a system (for system highlight)."""
    return tuple(k for k in pickable_keys(cfg) if pickable(k, cfg).system == system)


SYSTEMS = ("core", "primary", "secondary", "electrical", "building")
"""Systems a card can belong to."""


HISTORY_POINTS = 120
"""Samples kept per sparkline series."""


class ValueHistory:
    """Recent numeric values per series key, for card sparklines (flags are skipped)."""

    def __init__(self, points: int = HISTORY_POINTS) -> None:
        if points < 2:
            raise ValueError("a sparkline needs at least 2 points")
        self.points = points
        self._series: dict[str, list[float]] = {}
        self._last_time: float | None = None

    def add(self, time_s: float, values: tuple[CardValue, ...]) -> None:
        """Record one snapshot's values (a repeated time is ignored)."""
        if self._last_time is not None and time_s <= self._last_time:
            return
        self._last_time = time_s
        for v in values:
            if isinstance(v.value, bool):
                continue
            s = self._series.setdefault(v.key, [])
            s.append(float(v.value))
            del s[: -self.points]

    def series(self, key: str) -> tuple[float, ...]:
        """Values of a series, oldest first (empty if unknown)."""
        return tuple(self._series.get(key, ()))

    def clear(self) -> None:
        """Forget everything (e.g. after a scenario reset)."""
        self._series.clear()
        self._last_time = None


def zone_label_keys(zone: str, cfg: PlantConfig) -> tuple[str, ...]:
    """Parts that get a callout label in a zone (one label per major component)."""
    loops = range(1, cfg.loops + 1)
    banks = tuple(f"bank:{b.name}" for b in cfg.rod_banks)
    by_zone: dict[str, tuple[str, ...]] = {
        "site": (
            "containment",
            "auxiliary_building",
            "fuel_building",
            "turbine_hall",
            "cooling_tower1",
            "cooling_tower2",
            "transformer",
        ),
        "containment": (
            "vessel",
            "pressurizer",
            *(f"sg{k}" for k in loops),
            *(f"rcp{k}" for k in loops),
        ),
        "vessel": ("vessel", *banks),
        "assembly": banks,
        "turbine_hall": ("turbine", "condenser1", "condenser2", "fw_pump1", "fw_pump2"),
        "control_room": ("control_room",),
    }
    return by_zone.get(zone, ())
