import logging

import numpy as np
import pytest

from radtherm.physics.heat_transfer import (
    NU_LAMINAR,
    CorrelationReport,
    dittus_boelter,
    heat_transfer_coefficient,
    log_correlation_report,
    nusselt,
)
from radtherm.utils.exceptions import PhysicsRangeError

D_H = 1.177784317e-2
RE_REF = 4.467507174e5
PR_REF = 5500.0 * 9e-5 / 0.56


def test_reference_values() -> None:
    nu, report = nusselt(RE_REF, PR_REF)
    hand = 0.023 * RE_REF**0.8 * PR_REF**0.4
    assert nu[0] == pytest.approx(hand, rel=1e-12)
    assert nu[0] == pytest.approx(725.014866, rel=1e-6)
    h = heat_transfer_coefficient(nu, 0.56, D_H)
    assert h[0] == pytest.approx(hand * 0.56 / D_H, rel=1e-12)
    assert h[0] == pytest.approx(34472.213559, rel=1e-6)
    assert report.warnings == ()
    assert len(report.correlations) == 1
    assert "Dittus" in report.correlations[0]


@pytest.mark.parametrize("re_b", [2300.0, 1.0e4])
def test_nusselt_continuity(re_b: float) -> None:
    eps = 1e-7
    nu, _ = nusselt(np.array([re_b * (1 - eps), re_b]), PR_REF)
    assert abs(nu[1] - nu[0]) / nu[1] < 1e-6  # change over a 1e-7 step, slope-limited
    nu_lo, _ = nusselt(re_b - 1e-9, PR_REF)
    nu_hi, _ = nusselt(re_b, PR_REF)
    assert abs(nu_hi[0] - nu_lo[0]) / nu_hi[0] < 1e-9


def test_transition_values() -> None:
    nu, report = nusselt(np.array([2300.0, 6150.0, 1e4]), PR_REF)
    db = float(dittus_boelter(1e4, PR_REF))
    assert nu[0] == pytest.approx(NU_LAMINAR, rel=1e-14)
    assert nu[1] == pytest.approx(0.5 * (NU_LAMINAR + db), rel=1e-12)
    assert nu[2] == pytest.approx(db, rel=1e-14)
    assert any("transitional" in w for w in report.warnings)


def test_validity_warnings() -> None:
    _, low = nusselt(1e5, 0.5)
    _, high = nusselt(1e5, 200.0)
    assert any("Pr outside" in w for w in low.warnings)
    assert any("Pr outside" in w for w in high.warnings)
    nu, lam = nusselt(1000.0, PR_REF)
    assert nu[0] == NU_LAMINAR
    assert any("laminar" in w and "approximation" in w for w in lam.warnings)
    _, lam_pr = nusselt(1000.0, 0.5)  # Pr check does not apply to the laminar constant
    assert not any("Pr outside" in w for w in lam_pr.warnings)


def test_report_merge_and_logging(caplog: pytest.LogCaptureFixture) -> None:
    a = CorrelationReport(("x", "y"), ("w1",))
    b = CorrelationReport(("y", "z"), ("w1", "w2"))
    m = a.merge(b)
    assert m.correlations == ("x", "y", "z")
    assert m.warnings == ("w1", "w2")
    logger = logging.getLogger("radtherm.test.hydraulics")
    seen: set[str] = set()
    with caplog.at_level(logging.WARNING, logger=logger.name):
        for _ in range(5):
            log_correlation_report(m, logger, already_logged=seen)
        log_correlation_report(CorrelationReport((), ("w3",)), logger)
    assert len(caplog.records) == 6
    assert all(r.levelno == logging.WARNING for r in caplog.records)


def test_invalid_inputs() -> None:
    with pytest.raises(PhysicsRangeError):
        nusselt(-1.0, PR_REF)
    with pytest.raises(PhysicsRangeError):
        nusselt(1e5, np.nan)
    with pytest.raises(PhysicsRangeError):
        heat_transfer_coefficient(700.0, 0.56, 0.0)
