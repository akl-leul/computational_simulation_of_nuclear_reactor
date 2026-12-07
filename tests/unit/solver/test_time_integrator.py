import numpy as np
import pytest
from scipy import sparse

from radtherm.solver.time_integrator import MIN_STEP_S, BackwardEulerStepper, build_time_grid
from radtherm.utils.exceptions import PhysicsRangeError


def test_uniform_grid() -> None:
    g = build_time_grid(1.0, 0.1)
    assert g.n_steps == 10
    assert g.times_s[-1] == 1.0
    assert np.all(g.steps_s == 0.1)
    assert g.snapshot_indices == tuple(range(11))
    assert not g.times_s.flags.writeable


def test_events_and_end_are_boundaries() -> None:
    g = build_time_grid(1.05, 0.1, event_times_s=(0.25, 0.5, 2.0, 0.0), output_interval_s=0.5)
    t = g.times_s
    for p in (0.25, 0.5, 1.05):
        assert np.min(np.abs(t - p)) == 0.0
    assert np.all(np.diff(t) >= MIN_STEP_S)
    assert t[-1] == 1.05
    snaps = [float(t[i]) for i in g.snapshot_indices]
    assert snaps == pytest.approx([0.0, 0.5, 1.0, 1.05])


def test_no_tiny_steps() -> None:
    g = build_time_grid(1.0, 0.1, event_times_s=(0.3 + 1e-12,))
    assert np.min(np.diff(g.times_s)) > 0.09
    assert g.n_steps == 10


def test_step_longer_than_end() -> None:
    g = build_time_grid(0.05, 0.1)
    assert g.n_steps == 1
    assert g.times_s.tolist() == [0.0, 0.05]


@pytest.mark.parametrize(
    ("end", "dt", "out"), [(0.0, 0.1, None), (1.0, -0.1, None), (1.0, 0.1, 0.0)]
)
def test_invalid(end: float, dt: float, out: float | None) -> None:
    with pytest.raises(PhysicsRangeError):
        build_time_grid(end, dt, output_interval_s=out)


def test_stepper_reuses_factorization() -> None:
    a = sparse.csc_matrix(np.array([[4.0, 1.0], [1.0, 3.0]]))
    builds = []

    def build() -> sparse.csc_matrix:
        builds.append(1)
        return a

    st = BackwardEulerStepper()
    x = st.solve("k1", build, np.array([1.0, 2.0]))
    assert a @ x == pytest.approx([1.0, 2.0])
    st.solve("k1", build, np.array([3.0, 1.0]))
    assert st.factorizations == 1 and len(builds) == 1
    st.solve("k2", build, np.array([3.0, 1.0]))
    assert st.factorizations == 2
