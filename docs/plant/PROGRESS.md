# RADTHERM v2.0 Power Plant add-on — progress

Plan: [PLAN.md](PLAN.md). Branch `feature/plant3d` (from `main` at `v1.0.0`). One phase, M1–M10
without approval stops (decisions log, 2026-12-07); merge to `main` only after `APPROVED`.

| Milestone | Status |
|---|---|
| M1 Scaffold + Panda3D spike | ✅ checkpoint passed |
| M2 Plant model core + hot-rod adapter | ✅ checkpoint passed |
| M3 RCS, SG, turbine, condenser | 🔄 |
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
- 2026-12-07 — **M2 done.** Files: `configs/plant/generic_4loop_pwr.toml` and, in `plant/`,
  config, kinetics, reactivity, decay_heat, core_thermal, state, commands, model, hot_channel and
  runtime. All PV numbers are numerical verification against analytic results or v1:

  | Check | Result |
  |---|---|
  | PV2 prompt jump, one group | < 0.1 % |
  | PV3 period vs the inhour root, 100 and 200 pcm | 0.38 % and 0.07 % |
  | PV4 drift after 1 h at ρ = 0 | ~1e-14 |
  | PV5 decay groups vs Way–Wigner, 10 s–1 h | < 1 % |
  | PV7 Δt 40/20/10/5 ms | differences fall by 1.99–2.00 per halving (first order) |
  | PV8 hot rod vs a standalone v1 run | < 0.1 K |

  **Deviation:** the decay heat uses Way–Wigner (0.0622 t^-0.2) fitted to 15 groups (fit error
  0.36 %), not ANS-5.1-1979 (Q9), because no fully readable source for the ANS coefficients was
  found. The plant also uses constant coolant properties.

  **Limit (documented and tested):** the backward-Euler kinetics step needs ω·Δt < 1 for rising
  power. At 20 ms this holds up to 0.95 $; a longer step raises a range error and never returns a
  negative power.

  **Fixed:** events from operator commands (trips, for example) were being dropped before they
  were published.

  **Checks:** 871 passed and 1 skipped (CoolProp is not installed); coverage 96 % overall, core
  99 %, `plant/` 99 %.
