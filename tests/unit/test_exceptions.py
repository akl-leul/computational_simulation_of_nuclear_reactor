import pytest

from radtherm.utils.exceptions import (
    ConfigError,
    ConvergenceError,
    ExportError,
    PhysicsRangeError,
    RadthermError,
)


@pytest.mark.parametrize("cls", [ConfigError, PhysicsRangeError, ConvergenceError, ExportError])
def test_hierarchy(cls: type[Exception]) -> None:
    assert issubclass(cls, RadthermError)
    assert issubclass(RadthermError, Exception)


def test_convergence_diagnostics() -> None:
    err = ConvergenceError(
        "Picard did not converge", iterations=100, residual=2.5e-3, tolerance=1e-6
    )
    assert err.iterations == 100
    assert err.residual == 2.5e-3
    assert err.tolerance == 1e-6
    text = str(err)
    assert "Picard did not converge" in text
    assert "iterations=100" in text
    with pytest.raises(RadthermError):
        raise err
