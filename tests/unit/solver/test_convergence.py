import logging

import numpy as np
import pytest

from radtherm.solver.convergence import ConvergenceMonitor, max_abs_change, relax
from radtherm.utils.exceptions import ConvergenceError


def test_relax() -> None:
    assert relax([0.0, 2.0], [1.0, 4.0], 0.5) == pytest.approx([0.5, 3.0])
    assert relax(1.0, 3.0, 1.0) == pytest.approx(3.0)
    for bad in (0.0, 1.5, -0.1):
        with pytest.raises(ValueError, match="relaxation"):
            relax(0.0, 1.0, bad)


def test_max_abs_change() -> None:
    pairs = [(np.zeros(3), np.array([0.1, -0.5, 0.2])), (np.ones((2, 2)), np.ones((2, 2)) * 1.3)]
    assert max_abs_change(pairs) == pytest.approx(0.5)


def test_monitor_converges(caplog: pytest.LogCaptureFixture) -> None:
    mon = ConvergenceMonitor(1e-6, 10)
    with caplog.at_level(logging.DEBUG, logger="radtherm.solver.convergence"):
        assert not mon.update(1.0)
        assert not mon.update(1e-3)
        assert mon.update(1e-8)
    assert mon.iterations == 3
    assert mon.residuals == (1.0, 1e-3, 1e-8)
    hist = mon.history(converged=True)
    assert hist.iterations == 3 and hist.converged
    assert sum("iteration" in r.message for r in caplog.records) == 3


def test_monitor_limit_raises() -> None:
    mon = ConvergenceMonitor(1e-6, 3, label="Test")
    mon.update(1.0)
    mon.update(0.5)
    with pytest.raises(ConvergenceError, match="did not converge") as info:
        mon.update(0.25)
    assert info.value.iterations == 3
    assert info.value.residual == 0.25
    assert info.value.tolerance == 1e-6
    assert "5.000e-01" in str(info.value)


def test_monitor_nonfinite_raises() -> None:
    with pytest.raises(ConvergenceError, match="diverged"):
        ConvergenceMonitor(1e-6, 10).update(float("nan"))


@pytest.mark.parametrize(("tol", "n"), [(0.0, 10), (float("inf"), 10), (1e-6, 0)])
def test_monitor_invalid_settings(tol: float, n: int) -> None:
    with pytest.raises(ValueError):
        ConvergenceMonitor(tol, n)
