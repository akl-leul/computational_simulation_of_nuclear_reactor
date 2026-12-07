"""Editable case parameters for the GUI: field table, unit conversion and validation (Qt-free).

Every editable field of :class:`~radtherm.config.case.RadthermCase` has one :class:`FieldSpec`.
The GUI edits *display* values (mm, °C, MPa, kW/m, …); this module is the only place where they
are converted to and from SI (CLAUDE.md: convert at the UI boundary via ``radtherm.utils.units``).

Validation runs the real pydantic models through :func:`radtherm.config.loader.parse_case`, so
the GUI accepts exactly what the CLI accepts. Each problem line ("location: message") is mapped
to the fields it concerns: the field at that location, or the fields of that section whose names
appear in the message (cross-field rules such as r_ci > R_f name both fields).

Owner: Leul A. Kassahun · Geleta S. Jarso (geometry, materials, power ranges) · Imran N.
Abajebal (coolant and hydraulics ranges).
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from radtherm.config.case import RadthermCase
from radtherm.config.loader import case_to_dict, parse_case
from radtherm.services.logs import capture_warnings
from radtherm.utils.exceptions import ConfigError
from radtherm.utils.units import celsius_to_kelvin, kelvin_to_celsius

__all__ = [
    "GROUPS",
    "SCENARIO_KINDS",
    "SPECS",
    "FieldError",
    "FieldSpec",
    "ValidationOutcome",
    "build_case",
    "case_values",
    "spec",
    "validate",
]

Value = float | int | str | None

GROUPS = (
    "Geometry",
    "Materials",
    "Coolant",
    "Heat generation",
    "Numerics",
    "Transient scenario",
)
SCENARIO_KINDS = (
    "none",
    "power_step",
    "power_ramp",
    "mass_flow_step",
    "inlet_temperature_step",
)
_SCENARIO_LABELS = {
    "none": "none (steady only)",
    "power_step": "power step",
    "power_ramp": "power ramp",
    "mass_flow_step": "mass-flow step",
    "inlet_temperature_step": "inlet-temperature step",
}

MM = 1e3
"""Display mm per m."""
UM = 1e6
"""Display µm per m."""
MPA = 1e-6
"""Display MPa per Pa."""
KW = 1e-3
"""Display kW per W."""


@dataclass(frozen=True)
class FieldSpec:
    """One editable field.

    Attributes:
        path: Dotted path in the case mapping, e.g. ``"geometry.fuel_radius_m"``.
        label: Short label for the editor.
        group: One of :data:`GROUPS`.
        unit: Display unit ('' for dimensionless).
        kind: ``"float"``, ``"int"`` or ``"choice"``.
        factor: Display value = SI value × factor (ignored for Celsius fields).
        celsius: Display in °C, store in K.
        minimum, maximum: Editor range in display units (wide; physics limits come from pydantic).
        step: Editor step in display units.
        decimals: Editor decimals.
        choices: (value, label) pairs for ``"choice"`` fields.
        optional: The field may be unset (``None``).
        scenario: Scenario kind this field belongs to (``None``: always present).
        default: Display value used when the loaded case does not have this field.
    """

    path: str
    label: str
    group: str
    unit: str = ""
    kind: str = "float"
    factor: float = 1.0
    celsius: bool = False
    minimum: float = 0.0
    maximum: float = 1e9
    step: float = 1.0
    decimals: int = 3
    choices: tuple[tuple[str, str], ...] = ()
    optional: bool = False
    scenario: str | None = None
    default: Value = None

    @property
    def leaf(self) -> str:
        """Last path component (the pydantic field name)."""
        return self.path.rsplit(".", 1)[-1]

    def to_display(self, si: Value) -> Value:
        """SI → display value."""
        if si is None or self.kind == "choice":
            return si
        if self.kind == "int":
            return int(si)
        if self.celsius:
            return kelvin_to_celsius(float(si))
        return float(si) * self.factor

    def to_si(self, display: Value) -> Value:
        """Display → SI value."""
        if display is None or self.kind == "choice":
            return display
        if self.kind == "int":
            return int(display)
        if self.celsius:
            return celsius_to_kelvin(float(display))
        return float(display) / self.factor


def _f(path: str, label: str, group: str, unit: str = "", **kw: Any) -> FieldSpec:
    return FieldSpec(path, label, group, unit, **kw)


_G, _M, _C, _H, _N, _S = GROUPS
_MAT = {"fuel": "Fuel (UO₂)", "cladding": "Cladding"}

SPECS: tuple[FieldSpec, ...] = (
    # -- geometry
    _f("geometry.fuel_radius_m", "Fuel pellet radius R_f", _G, "mm", factor=MM, maximum=50,
       step=0.01, decimals=4),
    _f("geometry.clad_inner_radius_m", "Clad inner radius r_ci", _G, "mm", factor=MM, maximum=50,
       step=0.01, decimals=4),
    _f("geometry.clad_outer_radius_m", "Clad outer radius r_co", _G, "mm", factor=MM, maximum=50,
       step=0.01, decimals=4),
    _f("geometry.rod_pitch_m", "Rod pitch p", _G, "mm", factor=MM, maximum=100, step=0.1,
       decimals=3),
    _f("geometry.heated_length_m", "Heated length L", _G, "m", maximum=20, step=0.01,
       decimals=3),
    _f("geometry.wall_roughness_m", "Wall roughness ε", _G, "µm", factor=UM, maximum=1000,
       step=0.1, decimals=2),
    # -- materials
    *(
        _f(f"materials.{m}.{name}", f"{_MAT[m]}: {label}", _M, unit, maximum=maxi, step=step,
           decimals=dec)
        for m in ("fuel", "cladding")
        for name, label, unit, maxi, step, dec in (
            ("conductivity_W_mK", "conductivity k", "W/(m·K)", 500, 0.1, 3),
            ("density_kg_m3", "density ρ", "kg/m³", 30000, 10, 1),
            ("specific_heat_J_kgK", "specific heat c_p", "J/(kg·K)", 5000, 1, 1),
        )
    ),
    _f("materials.gap.conductance_W_m2K", "Gap conductance h_gap", _M, "W/(m²·K)",
       maximum=1e6, step=100, decimals=1),
    # -- coolant
    _f("operating.pressure_Pa", "System pressure P", _C, "MPa", factor=MPA, maximum=22.064,
       step=0.1, decimals=3),
    _f("operating.inlet_temperature_K", "Inlet temperature T_in", _C, "°C", celsius=True,
       minimum=0.01, maximum=400, step=1, decimals=2),
    _f("operating.mass_flow_kg_s", "Mass flow ṁ", _C, "kg/s", maximum=100, step=0.01,
       decimals=4),
    _f("materials.coolant.model", "Property model", _C, kind="choice",
       choices=(("constant", "constant properties"), ("coolprop", "CoolProp (if installed)"))),
    _f("materials.coolant.density_kg_m3", "Coolant density ρ", _C, "kg/m³", maximum=2000,
       step=1, decimals=2),
    _f("materials.coolant.specific_heat_J_kgK", "Coolant specific heat c_p", _C, "J/(kg·K)",
       maximum=50000, step=10, decimals=1),
    _f("materials.coolant.conductivity_W_mK", "Coolant conductivity k", _C, "W/(m·K)",
       maximum=10, step=0.01, decimals=4),
    _f("materials.coolant.viscosity_Pa_s", "Coolant viscosity μ", _C, "Pa·s", maximum=1,
       step=1e-6, decimals=8),
    _f("operating.local_losses.inlet_loss_coefficient", "Inlet loss K_in", _C, maximum=100,
       step=0.1, decimals=3),
    _f("operating.local_losses.outlet_loss_coefficient", "Outlet loss K_out", _C, maximum=100,
       step=0.1, decimals=3),
    _f("operating.local_losses.spacer_grid_loss_coefficient", "Spacer-grid loss K_grid", _C,
       maximum=100, step=0.1, decimals=3),
    _f("operating.local_losses.spacer_grid_count", "Spacer-grid count", _C, kind="int",
       maximum=50),
    # -- heat generation
    _f("operating.linear_heat_rate_avg_W_m", "Average linear heat rate q'", _H, "kW/m",
       factor=KW, maximum=200, step=0.1, decimals=3),
    _f("operating.axial_profile.shape", "Axial power shape", _H, kind="choice",
       choices=(("sine", "sine"), ("uniform", "uniform"), ("chopped_cosine", "chopped cosine"))),
    _f("operating.axial_profile.extrapolation_length_m", "Extrapolation length", _H, "m",
       maximum=10, step=0.01, decimals=3, optional=True),
    # -- numerics
    _f("numerics.n_radial_fuel", "Radial nodes, fuel", _N, kind="int", minimum=3, maximum=500),
    _f("numerics.n_radial_clad", "Radial nodes, cladding", _N, kind="int", minimum=2,
       maximum=200),
    _f("numerics.n_axial", "Axial cells", _N, kind="int", minimum=2, maximum=2000),
    _f("numerics.picard_tolerance_K", "Picard tolerance", _N, "K", maximum=100, step=1e-6,
       decimals=8),
    _f("numerics.picard_max_iterations", "Picard max iterations", _N, kind="int", minimum=1,
       maximum=10000),
    _f("numerics.under_relaxation", "Under-relaxation", _N, maximum=1, step=0.05, decimals=3),
    _f("numerics.time_step_s", "Time step Δt", _N, "s", maximum=1e4, step=0.01, decimals=4),
    _f("numerics.end_time_s", "End time", _N, "s", maximum=1e6, step=1, decimals=3),
    _f("numerics.output_interval_s", "Output interval", _N, "s", maximum=1e6, step=0.1,
       decimals=4, optional=True),
    # -- transient scenario
    _f("scenario.kind", "Scenario", _S, kind="choice",
       choices=tuple((k, _SCENARIO_LABELS[k]) for k in SCENARIO_KINDS)),
    _f("scenario.time_s", "Step time", _S, "s", maximum=1e6, step=1, decimals=3,
       scenario="power_step", default=10.0),
    _f("scenario.power_factor", "Power factor", _S, "×", maximum=10, step=0.05, decimals=3,
       scenario="power_step", default=1.1),
    _f("scenario.start_time_s", "Ramp start", _S, "s", maximum=1e6, step=1, decimals=3,
       scenario="power_ramp", default=10.0),
    _f("scenario.end_time_s", "Ramp end", _S, "s", maximum=1e6, step=1, decimals=3,
       scenario="power_ramp", default=40.0),
    _f("scenario.final_power_factor", "Final power factor", _S, "×", maximum=10, step=0.05,
       decimals=3, scenario="power_ramp", default=0.7),
    _f("scenario.time_s", "Step time", _S, "s", maximum=1e6, step=1, decimals=3,
       scenario="mass_flow_step", default=10.0),
    _f("scenario.flow_factor", "Flow factor", _S, "×", maximum=10, step=0.05, decimals=3,
       scenario="mass_flow_step", default=0.85),
    _f("scenario.time_s", "Step time", _S, "s", maximum=1e6, step=1, decimals=3,
       scenario="inlet_temperature_step", default=10.0),
    _f("scenario.new_inlet_temperature_K", "New inlet temperature", _S, "°C", celsius=True,
       minimum=0.01, maximum=400, step=1, decimals=2, scenario="inlet_temperature_step",
       default=297.0),
)  # fmt: skip
"""Every editable field, in panel order."""


def spec(path: str, scenario: str | None = None) -> FieldSpec:
    """The spec at ``path`` (for scenario fields, of that scenario kind).

    Raises:
        KeyError: If there is no such spec.
    """
    for s in SPECS:
        if s.path == path and s.scenario == scenario:
            return s
    raise KeyError(f"no field spec {path!r} (scenario {scenario!r})")


def _key(s: FieldSpec) -> str:
    return s.path if s.scenario is None else f"{s.scenario}:{s.path}"


def _get(data: Mapping[str, Any], path: str) -> Any:
    node: Any = data
    for part in path.split("."):
        if not isinstance(node, Mapping) or part not in node:
            return None
        node = node[part]
    return node


def _set(data: dict[str, Any], path: str, value: Any) -> None:
    *parents, leaf = path.split(".")
    node = data
    for part in parents:
        node = node.setdefault(part, {})
    if value is None:
        node.pop(leaf, None)
    else:
        node[leaf] = value


def case_values(case: RadthermCase) -> dict[str, Value]:
    """Display values of every spec for ``case``, keyed by :func:`spec_key`.

    Scenario fields of other kinds get their spec defaults, so switching the kind in the panel
    starts from sensible values.
    """
    data = case_to_dict(case)
    kind = str(_get(data, "scenario.kind"))
    out: dict[str, Value] = {}
    for s in SPECS:
        if s.scenario is not None and s.scenario != kind:
            out[_key(s)] = s.default
            continue
        raw = _get(data, s.path)
        out[_key(s)] = s.to_display(raw) if raw is not None else s.default
    return out


spec_key = _key


@dataclass(frozen=True)
class FieldError:
    """A validation problem for one field (``key`` from :func:`spec_key`, or a group name)."""

    key: str
    message: str


@dataclass(frozen=True)
class ValidationOutcome:
    """Result of :func:`validate`: the case, or the problems (never both).

    ``advisories`` are input-range warnings the models logged while validating (the case is still
    valid), e.g. an outlet temperature close to saturation.
    """

    case: RadthermCase | None
    errors: tuple[FieldError, ...] = ()
    summary: str = ""
    advisories: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        """True if the values form a valid case."""
        return self.case is not None


def build_case(values: Mapping[str, Value], base: RadthermCase) -> dict[str, Any]:
    """The case mapping (SI) from display ``values``; non-editable parts come from ``base``.

    Non-editable parts: metadata and spacer-grid positions.
    """
    data = copy.deepcopy(case_to_dict(base))
    kind = str(values.get("scenario.kind", _get(data, "scenario.kind")))
    data["scenario"] = {"kind": kind}
    for s in SPECS:
        if s.path == "scenario.kind" or (s.scenario is not None and s.scenario != kind):
            continue
        key = _key(s)
        if key not in values:
            continue
        _set(data, s.path, s.to_si(values[key]))
    return data


def _match(location: str, message: str, kind: str) -> list[str]:
    """Spec keys a problem line concerns."""
    active = [s for s in SPECS if s.scenario is None or s.scenario == kind]
    exact = [_key(s) for s in active if s.path == location]
    if exact:
        return exact
    by_path = [_key(s) for s in active if s.path in message]
    if by_path:
        return by_path
    named = [
        _key(s)
        for s in active
        if (s.path.startswith(location + ".") or location == "") and s.leaf in message
    ]
    if named:
        return named
    group = location.split(".", 1)[0]
    inside = [_key(s) for s in active if s.path.split(".", 1)[0] == group]
    return inside[:1] if location != group else []


def validate(values: Mapping[str, Value], base: RadthermCase) -> ValidationOutcome:
    """Validate display ``values`` with the real config models.

    Returns:
        The case if valid; otherwise one :class:`FieldError` per (problem, field) pair, and the
        whole message as ``summary``. A problem that names no field is reported under its
        section name (e.g. ``"geometry"``).
    """
    data = build_case(values, base)
    failure: ConfigError | None = None
    case: RadthermCase | None = None
    with capture_warnings() as warnings:
        try:
            case = parse_case(data, source="GUI")
        except ConfigError as exc:
            failure = exc
    advisories = tuple(dict.fromkeys(warnings))
    if failure is not None:
        kind = str(data["scenario"]["kind"])
        errors: list[FieldError] = []
        for line in failure.problems or (str(failure),):
            location, _, message = line.partition(": ")
            if not message:
                location, message = "", line
            keys = _match(location, message, kind) or [location.split(".", 1)[0] or "case"]
            errors.extend(FieldError(k, line) for k in keys)
        return ValidationOutcome(None, tuple(errors), str(failure), advisories)
    return ValidationOutcome(case, advisories=advisories)
