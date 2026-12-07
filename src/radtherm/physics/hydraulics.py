"""Per-cell channel hydraulics: properties, flow, heat transfer and pressure drop.

Owner: Imran N. Abajebal.

Combines the property provider (spec §2.6), eqs. 8 and 10 (u, Re, Pr), eq. 6 (Nu, h) and
eqs. 9 and 11 (f, ΔP) for every axial cell of the coolant channel, given the cell bulk
temperatures. Properties are evaluated at the configured system pressure (inlet plenum). No
iteration happens here: the Phase 05 solver calls this inside its coupling loop.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from radtherm.config.case import RadthermCase
from radtherm.domain._arrays import FloatArray, freeze_array
from radtherm.domain.results import PressureDrop
from radtherm.physics.fluid_dynamics import (
    FlowRegime,
    classify_regime,
    positive_array,
    prandtl,
    reynolds,
    velocity_m_s,
)
from radtherm.physics.heat_transfer import CorrelationReport, heat_transfer_coefficient, nusselt
from radtherm.physics.pressure_drop import darcy_friction_factor, pressure_drop
from radtherm.physics.properties import PropertyProvider
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = ["HydraulicState", "channel_hydraulics"]


@dataclass(frozen=True, eq=False)
class HydraulicState:
    """Hydraulic and heat-transfer state of every axial cell (SI units, read-only arrays).

    Attributes:
        mass_flow_kg_s: Mass flow ṁ used (kg/s).
        density_kg_m3, specific_heat_J_kgK, conductivity_W_mK, viscosity_Pa_s: Properties (n,).
        velocity_m_s: u (n,).
        reynolds: Re (n,).
        prandtl: Pr (n,).
        regimes: Flow regime per cell.
        nusselt: Nu (n,).
        htc_W_m2K: h (n,).
        friction_factor: Darcy f (n,).
        pressure_faces_Pa: Pressure at each axial face (n + 1,).
        pressure_drop: ΔP split into friction, local and elevation terms.
        report: Correlations used and validity warnings.
        provider_name: Name of the property provider.
    """

    mass_flow_kg_s: float
    density_kg_m3: FloatArray
    specific_heat_J_kgK: FloatArray
    conductivity_W_mK: FloatArray
    viscosity_Pa_s: FloatArray
    velocity_m_s: FloatArray
    reynolds: FloatArray
    prandtl: FloatArray
    regimes: tuple[FlowRegime, ...]
    nusselt: FloatArray
    htc_W_m2K: FloatArray
    friction_factor: FloatArray
    pressure_faces_Pa: FloatArray
    pressure_drop: PressureDrop
    report: CorrelationReport
    provider_name: str

    def __post_init__(self) -> None:
        n = len(self.regimes)
        for name in (
            "density_kg_m3",
            "specific_heat_J_kgK",
            "conductivity_W_mK",
            "viscosity_Pa_s",
            "velocity_m_s",
            "reynolds",
            "prandtl",
            "nusselt",
            "htc_W_m2K",
            "friction_factor",
        ):
            object.__setattr__(self, name, freeze_array(name, getattr(self, name), (n,)))
        faces = freeze_array("pressure_faces_Pa", self.pressure_faces_Pa, (n + 1,))
        object.__setattr__(self, "pressure_faces_Pa", faces)

    @property
    def n_cells(self) -> int:
        """Number of axial cells."""
        return len(self.regimes)


def channel_hydraulics(
    case: RadthermCase,
    T_bulk_K: ArrayLike,
    z_faces_m: ArrayLike,
    provider: PropertyProvider,
    *,
    mass_flow_kg_s: float | None = None,
) -> HydraulicState:
    """Evaluate the hydraulics of every axial cell for given bulk temperatures.

    Args:
        case: Validated case (geometry, losses, operating point).
        T_bulk_K: Coolant bulk temperature of each cell (n,), K.
        z_faces_m: Axial faces (n + 1,), m.
        provider: Coolant property provider.
        mass_flow_kg_s: Mass flow override (e.g. a flow transient); defaults to the case value.

    Raises:
        PhysicsRangeError: On inconsistent shapes or non-physical states.
    """
    T = np.atleast_1d(positive_array("bulk temperature", T_bulk_K))
    z = np.asarray(z_faces_m, dtype=np.float64)
    if T.ndim != 1 or z.shape != (T.size + 1,):
        raise PhysicsRangeError(
            f"T_bulk_K has shape {T.shape} but z_faces_m has shape {z.shape}; expected (n,) and "
            "(n + 1,)"
        )
    geo = case.geometry
    op = case.operating
    m_dot = op.mass_flow_kg_s if mass_flow_kg_s is None else mass_flow_kg_s
    m_dot = float(positive_array("mass flow", m_dot))
    area = geo.flow_area_m2
    d_h = geo.hydraulic_diameter_m

    props = provider.coolant(T, op.pressure_Pa)
    if props.size != T.size:
        raise PhysicsRangeError(
            f"property provider returned {props.size} states for {T.size} cells"
        )
    u = velocity_m_s(m_dot, props.density_kg_m3, area)
    re = reynolds(m_dot, d_h, area, props.viscosity_Pa_s)
    pr = prandtl(props.specific_heat_J_kgK, props.viscosity_Pa_s, props.conductivity_W_mK)
    nu, nu_report = nusselt(re, pr)
    h = heat_transfer_coefficient(nu, props.conductivity_W_mK, d_h)
    f, f_report = darcy_friction_factor(re, geo.relative_roughness)
    drop, p_faces = pressure_drop(
        z, props.density_kg_m3, u, f, d_h, op.local_losses, op.pressure_Pa
    )
    return HydraulicState(
        mass_flow_kg_s=m_dot,
        density_kg_m3=props.density_kg_m3,
        specific_heat_J_kgK=props.specific_heat_J_kgK,
        conductivity_W_mK=props.conductivity_W_mK,
        viscosity_Pa_s=props.viscosity_Pa_s,
        velocity_m_s=u,
        reynolds=re,
        prandtl=pr,
        regimes=tuple(classify_regime(re)),
        nusselt=nu,
        htc_W_m2K=h,
        friction_factor=f,
        pressure_faces_Pa=p_faces,
        pressure_drop=drop,
        report=nu_report.merge(f_report),
        provider_name=provider.name,
    )
