# RADTHERM v2.0 Power Plant add-on — progress

Plan: [PLAN.md](PLAN.md). Branch `feature/plant3d` (from `main` at `v1.0.0`). One phase, M1–M10
without approval stops (decisions log, 2026-12-07); merge to `main` only after `APPROVED`.

| Milestone | Status |
|---|---|
| M1 Scaffold + Panda3D spike | 🔄 |
| M2 Plant model core + hot-rod adapter | ⏳ |
| M3 RCS, SG, turbine, condenser | ⏳ |
| M4 Control, protection, scenarios, CLI | ⏳ |
| M5 Assets as code | ⏳ |
| M6 3D world and live mapping | ⏳ |
| M7 Navigation and hand-off | ⏳ |
| M8 Interaction | ⏳ |
| M9 Control room, console, tour | ⏳ |
| M10 Hardening, packaging, docs | ⏳ |

## Notes

- 2026-12-07 — Branch created. CLAUDE.md scope exception added; ADR-0002 (tabulated scenario),
  ADR-0003 (Power Plant tab) accepted; ADR-0004 (Panda3D embedding) proposed pending the M1 spike.
  The ADRs live in `docs/adr/` with the existing ADR-0001, not in `docs/plant/adr/` as the plan
  said, so there is a single ADR index.
