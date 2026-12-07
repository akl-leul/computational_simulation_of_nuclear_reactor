# Contributing to RADTHERM

## Gated phase workflow

Work proceeds phase by phase (see [docs/PROGRESS.md](docs/PROGRESS.md)):

1. **PLAN** — write `docs/phases/phase-NN-<name>.md`; wait for `GO`.
2. **EXECUTE** — branch `phase/NN-<name>` from `main`; implement only the approved plan.
3. **TEST** — all quality gates below must pass.
4. **REPORT** — append the report to the phase file and `docs/PROGRESS.md`; wait for `APPROVED`.

Merges to `main` are `--no-ff` and tagged `phase-NN`. `main` is always green.

## Commits

[Conventional Commits](https://www.conventionalcommits.org/): `feat(physics): ...`,
`fix(solver): ...`, `test(verification): ...`, `docs: ...`, `chore(ci): ...`.

## Quality gates

```bash
ruff check . && ruff format --check .
mypy src
pytest -q --cov=radtherm --cov-report=term-missing
coverage report --include="src/radtherm/physics/*,src/radtherm/solver/*" --fail-under=90
```

GUI tests run with `QT_QPA_PLATFORM=offscreen`; 3D tests with PyVista off-screen rendering
(both are set automatically by `tests/conftest.py`).

## Coding standards

- Python ≥ 3.11, full type hints, `mypy --strict`.
- ruff lint + format, line length 100, Google-style docstrings.
- SI units internally (Kelvin); convert only at the UI/export boundary via `radtherm.utils.units`.
- The core (`config`, `domain`, `physics`, `solver`) never imports Qt, PyVista, VTK or matplotlib.
  This is enforced by `tests/unit/test_architecture.py`.
- No magic numbers in physics/solver code; values come from config or named constants.
- Raise subclasses of `radtherm.utils.exceptions.RadthermError`; no bare `except`.

## Ownership

See [.github/CODEOWNERS](.github/CODEOWNERS) for who reviews which folders.
