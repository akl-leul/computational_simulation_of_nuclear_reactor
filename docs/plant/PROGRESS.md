# RADTHERM v2.0 Power Plant add-on — progress

Plan: [PLAN.md](PLAN.md). Branch `feature/plant3d` (from `main` at `v1.0.0`). One phase, M1–M10
without approval stops (decisions log, 2026-12-07); merge to `main` only after `APPROVED`.

| Milestone | Status |
|---|---|
| M1 Scaffold + Panda3D spike | ✅ checkpoint passed |
| M2 Plant model core + hot-rod adapter | 🔄 |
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
- 2026-12-07 — **M1 done.** Packages `plant/`, `plant3d/`, `interface/plant/`,
  `services/plant_service.py`; `[plant]` extra; layering tests; the 7th tab with Ctrl+7 (the two
  ADR-0003 test updates). Spike (`scripts/plant_spike.py` → `artifacts/plant/m1_spike.md`):
  Panda3D embeds in the main window next to VTK on Iris Xe, with simplepbr, shadows, a generated
  `.glb` and 1 000 instances. Embedded frame time p50 13.0–17.9 ms over four runs. Found and fixed:
  - the MSVC runtime clash with Qt;
  - re-entrant frames;
  - simplepbr teardown on reopen.

  On-screen views are never read back (privacy, see ADR-0004), so there is **no image of the
  embedded view**: its look still needs a person to check it. **Open:** Panda3D logs 14–18
  "GL error 0x502" lines per spike run in the full window. Not reproduced standalone or with
  `gl-debug`; source unknown. Existing suite: 688 fast tests pass; the full suite runs at the next
  checkpoint.
