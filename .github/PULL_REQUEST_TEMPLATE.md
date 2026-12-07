## Phase

Phase NN — <name> (`phase/NN-<name>`)

## Summary

<!-- What this PR delivers; link the phase plan in docs/phases/. -->

## Checklist

- [ ] Implements only the approved phase plan (deviations listed below)
- [ ] `ruff check .` and `ruff format --check .` pass
- [ ] `mypy src` (strict) passes
- [ ] `pytest -q --cov=radtherm` passes; coverage ≥ 80 % overall (≥ 90 % physics/solver from Phase 02)
- [ ] Artifacts saved in `artifacts/phase-NN/` (if the phase produces visuals)
- [ ] `docs/PROGRESS.md` and `CHANGELOG.md` updated
- [ ] Wording says *numerical verification*, never *experimental validation*

## Deviations from plan

none

## Reviewers (section 8 ownership)

<!-- e.g. physics/fuel_conduction.py → Geleta; solver/ → Mulisa -->
