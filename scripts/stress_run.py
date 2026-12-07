"""Phase 13 stress run: random parameters through the service layer for a fixed wall time.

    python scripts/stress_run.py --minutes 30 --seed 20261207

Each batch draws ``--batch`` Hypothesis examples (seed = base seed + batch index), validates
them like the GUI, runs the valid ones (steady, plus a short transient when a scenario was drawn)
and exports every fifth. Results go to ``artifacts/phase-13/stress.md``. Exit code 1 if any
unhandled exception or failed check was recorded.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # the harness lives with the tests

from tests.stress.harness import StressRunner, summary_lines  # noqa: E402

OUT = ROOT / "artifacts" / "phase-13" / "stress.md"
DEFAULT_SEED = 20261207


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--minutes", type=float, default=30.0)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--batch", type=int, default=50)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)

    # Keep WARNING records (they become input advisories) but do not print them.
    logger = logging.getLogger("radtherm")
    logger.addHandler(logging.NullHandler())
    logger.propagate = False
    logger.setLevel(logging.WARNING)

    runner = StressRunner()
    start = time.perf_counter()
    end = start + 60.0 * args.minutes
    batch = 0
    while time.perf_counter() < end:
        runner.run_batch(args.batch, args.seed + batch)
        batch += 1
        s = runner.stats
        print(
            f"[{(time.perf_counter() - start) / 60:5.1f} min] batch {batch}: draws {s.draws}, "
            f"valid {s.draws - s.invalid}, unhandled {len(s.unhandled)}, "
            f"check failures {len(s.check_failures)}",
            flush=True,
        )
    wall = time.perf_counter() - start
    lines = [
        "# Phase 13 stress run",
        "",
        f"Command: `python scripts/stress_run.py --minutes {args.minutes:g} --seed {args.seed} "
        f"--batch {args.batch}`",
        f"Batches: {batch} (seeds {args.seed} … {args.seed + batch - 1})",
        "",
        *summary_lines(runner.stats, seed=args.seed, wall_s=wall),
        "",
        f"Result: {'PASS' if runner.stats.ok else 'FAIL'}",
    ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {args.out}")
    return 0 if runner.stats.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
