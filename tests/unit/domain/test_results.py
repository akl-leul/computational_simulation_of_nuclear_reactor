from typing import Any

import numpy as np
import pytest

from radtherm.config import load_preset
from radtherm.domain import (
    ConvergenceHistory,
    FieldState,
    Mesh,
    PressureDrop,
    ResultSummary,
    SteadyResult,
    TransientResult,
)

NF, NC, NZ = 4, 3, 5


def _mesh() -> Mesh:
    faces = np.linspace(0.0, 3.66, NZ + 1)
    return Mesh(
        r_fuel_m=np.linspace(0.0, 4.096e-3, NF),
        r_clad_m=np.linspace(4.18e-3, 4.75e-3, NC),
        z_m=0.5 * (faces[:-1] + faces[1:]),
        z_faces_m=faces,
    )


def _field(mesh: Mesh, t: float = 0.0) -> FieldState:
    return FieldState(
        mesh=mesh,
        time_s=t,
        T_fuel_K=np.full((NZ, NF), 900.0),
        T_clad_K=np.full((NZ, NC), 620.0),
        T_bulk_K=np.full(NZ, 580.0),
        T_wall_K=np.full(NZ, 600.0),
    )


def _summary() -> ResultSummary:
    return ResultSummary(
        run_id="r",
        max_fuel_temperature_K=900.0,
        avg_fuel_temperature_K=850.0,
        max_clad_temperature_K=620.0,
        inlet_temperature_K=565.15,
        outlet_temperature_K=604.6,
        power_W=65148.0,
        mass_flow_kg_s=0.3,
        reynolds_inlet=4.4e5,
        reynolds_outlet=4.5e5,
        reynolds_avg=4.47e5,
        pressure_drop_total_Pa=1.0,
        energy_balance_rel_error=0.0,
    )


def _steady(mesh: Mesh, **overrides: Any) -> SteadyResult:
    kwargs: dict[str, Any] = {
        "case": load_preset("pwr_reference"),
        "mesh": mesh,
        "field": _field(mesh),
        "heat_transfer_coefficient_W_m2K": np.full(NZ, 3.0e4),
        "heat_flux_W_m2": np.full(NZ, 6.0e5),
        "velocity_m_s": np.full(NZ, 4.7),
        "reynolds": np.full(NZ, 4.47e5),
        "pressure_Pa": np.linspace(15.5e6, 15.45e6, NZ + 1),
        "pressure_drop": PressureDrop(1.0, 2.0, 3.0, 6.0),
        "convergence": ConvergenceHistory(np.array([1.0, 1e-3, 1e-7]), converged=True),
        "summary": _summary(),
        "T_bulk_faces_K": np.linspace(565.15, 604.6, NZ + 1),
        "linear_heat_rate_W_m": np.full(NZ, 1.78e4),
        "nusselt": np.full(NZ, 725.0),
        "prandtl": np.full(NZ, 0.88),
        "friction_factor": np.full(NZ, 0.0149),
        "regimes": ("turbulent",) * NZ,
        "saturation_temperature_K": 617.94,
        "property_provider": "constant",
    }
    kwargs.update(overrides)
    return SteadyResult(**kwargs)


def test_mesh_counts() -> None:
    m = _mesh()
    assert (m.n_fuel, m.n_clad, m.n_axial) == (NF, NC, NZ)


@pytest.mark.parametrize(
    ("kwargs", "needle"),
    [
        ({"r_fuel_m": np.array([0.0, 2e-3, 1e-3])}, "strictly increasing"),
        ({"r_fuel_m": np.array([])}, "at least one node"),
        ({"z_faces_m": np.linspace(0.0, 3.66, NZ)}, "z_faces_m has shape"),
        ({"r_clad_m": np.linspace(4.0e-3, 4.75e-3, NC)}, "inside the cladding"),
        ({"z_m": np.linspace(5.0, 6.0, NZ)}, "between its two"),
        ({"r_fuel_m": np.array([0.0, np.nan, 1e-3])}, "non-finite"),
    ],
)
def test_mesh_validation(kwargs: dict[str, Any], needle: str) -> None:
    m = _mesh()
    base = {"r_fuel_m": m.r_fuel_m, "r_clad_m": m.r_clad_m, "z_m": m.z_m, "z_faces_m": m.z_faces_m}
    base.update(kwargs)
    with pytest.raises(ValueError, match=needle):
        Mesh(**base)


def test_arrays_read_only() -> None:
    m = _mesh()
    field = _field(m)
    with pytest.raises(ValueError, match="read-only"):
        field.T_fuel_K[0, 0] = 1.0
    with pytest.raises(ValueError, match="read-only"):
        m.z_m[0] = 1.0


def test_input_array_is_copied() -> None:
    m = _mesh()
    source = np.full(NZ, 580.0)
    field = FieldState(m, 0.0, np.full((NZ, NF), 900.0), np.full((NZ, NC), 620.0), source, source)
    source[0] = 0.0
    assert field.T_bulk_K[0] == 580.0


def test_field_shape_checked() -> None:
    m = _mesh()
    with pytest.raises(ValueError, match="T_fuel_K has shape"):
        FieldState(m, 0.0, np.zeros((NZ, NF + 1)), np.zeros((NZ, NC)), np.zeros(NZ), np.zeros(NZ))
    with pytest.raises(ValueError, match="time_s"):
        FieldState(
            m, float("nan"), np.zeros((NZ, NF)), np.zeros((NZ, NC)), np.zeros(NZ), np.zeros(NZ)
        )


def test_frozen_dataclass() -> None:
    from dataclasses import FrozenInstanceError

    with pytest.raises(FrozenInstanceError):
        _mesh().z_m = np.zeros(NZ)  # type: ignore[misc]


def test_pressure_drop_sum() -> None:
    assert PressureDrop(1.0, 2.0, 3.0, 6.0).total_Pa == 6.0
    with pytest.raises(ValueError, match="must equal"):
        PressureDrop(1.0, 2.0, 3.0, 7.0)


def test_convergence_history() -> None:
    hist = ConvergenceHistory(np.array([1.0, 0.1]), converged=False)
    assert hist.iterations == 2


def test_steady_result_ok() -> None:
    res = _steady(_mesh())
    assert res.pressure_Pa.shape == (NZ + 1,)
    assert not res.reynolds.flags.writeable


def test_steady_result_shape_errors() -> None:
    m = _mesh()
    with pytest.raises(ValueError, match="velocity_m_s"):
        _steady(m, velocity_m_s=np.ones(NZ + 1))
    with pytest.raises(ValueError, match="pressure_Pa"):
        _steady(m, pressure_Pa=np.ones(NZ))
    with pytest.raises(ValueError, match="field.mesh"):
        _steady(m, field=_field(_mesh()))
    with pytest.raises(ValueError, match="regimes"):
        _steady(m, regimes=("turbulent",))
    with pytest.raises(ValueError, match="T_bulk_faces_K"):
        _steady(m, T_bulk_faces_K=np.ones(NZ))


def _transient(mesh: Mesh, times: np.ndarray) -> TransientResult:
    nt = times.size
    return TransientResult(
        case=load_preset("pwr_reference"),
        mesh=mesh,
        times_s=times,
        T_fuel_K=np.full((nt, NZ, NF), 900.0),
        T_clad_K=np.full((nt, NZ, NC), 620.0),
        T_bulk_K=np.full((nt, NZ), 580.0),
        T_wall_K=np.full((nt, NZ), 600.0),
        mass_flow_kg_s=np.full(nt, 0.3),
        power_W=np.full(nt, 65148.0),
        energy_balance_rel_error=np.zeros(nt),
        summary=_summary(),
        inlet_temperature_K=np.full(nt, 565.15),
        heat_transfer_coefficient_W_m2K=np.full((nt, NZ), 3.0e4),
        convected_power_W=np.full(nt, 65148.0),
        stored_power_W=np.zeros(nt),
    )


def test_transient_result() -> None:
    res = _transient(_mesh(), np.array([0.0, 0.1, 0.2]))
    assert res.n_times == 3
    snap = res.state_at(1)
    assert snap.time_s == pytest.approx(0.1)
    assert snap.T_fuel_K.shape == (NZ, NF)
    assert res.completed
    assert res.max_energy_balance_rel_error == 0.0


def test_transient_times_increasing() -> None:
    with pytest.raises(ValueError, match="strictly increasing"):
        _transient(_mesh(), np.array([0.0, 0.2, 0.1]))
