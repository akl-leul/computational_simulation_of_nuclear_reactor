"""Snapshot and slice selection for figures."""

import numpy as np
import pytest

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.visualization.snapshots import axial_index, field_at, hottest_slice


def test_field_at_steady(steady: SteadyResult) -> None:
    assert field_at(steady) is steady.field
    assert field_at(steady, 123.0) is steady.field  # time ignored for steady results


def test_field_at_transient(transient: TransientResult) -> None:
    last = field_at(transient)
    assert last.time_s == transient.times_s[-1]
    np.testing.assert_array_equal(last.T_fuel_K, transient.T_fuel_K[-1])
    mid = field_at(transient, 0.52)
    i = int(np.argmin(np.abs(transient.times_s - 0.52)))
    assert mid.time_s == pytest.approx(transient.times_s[i])
    np.testing.assert_array_equal(mid.T_bulk_K, transient.T_bulk_K[i])
    np.testing.assert_array_equal(mid.T_wall_K, transient.T_wall_K[i])
    assert field_at(transient, 0.0).time_s == 0.0
    with pytest.raises(ValueError, match="outside the stored snapshots"):
        field_at(transient, 2.5)
    with pytest.raises(ValueError, match="outside the stored snapshots"):
        field_at(transient, -0.1)


def test_axial_index(steady: SteadyResult) -> None:
    m = steady.mesh
    assert axial_index(m, 0.0) == 0
    assert axial_index(m, float(m.z_faces_m[-1])) == m.n_axial - 1
    assert axial_index(m, float(m.z_m[3]) + 1e-6) == 3
    for bad in (-1e-3, float(m.z_faces_m[-1]) + 1e-3):
        with pytest.raises(ValueError, match="outside the heated length"):
            axial_index(m, bad)


def test_hottest_slice(steady: SteadyResult) -> None:
    k = hottest_slice(steady.field)
    assert steady.field.T_fuel_K[k, 0] == np.max(steady.field.T_fuel_K[:, 0])
