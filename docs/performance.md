# RADTHERM performance notes (Phase 13 profiling pass)

Measured with `python scripts/profile_hotspots.py` on the development machine (Windows 11,
Python 3.13, off-screen VTK), 2026-12-07, after the 30-minute stress run had finished. The
timings come from a single run under cProfile, which adds overhead. They are indicative only,
not benchmarks. The full top-25 tables (cumulative and total time) are in
`artifacts/phase-13/profile/*.txt`.

| Task | Wall time (s) | Main hotspot |
|---|---|---|
| Steady solve, `pwr_reference` (converges in 2 Picard iterations) | 0.009 | sparse radial solves (`spsolve`) and `channel_hydraulics` |
| Transient, 100 s power step (1 000 steps) | 1.35 | `channel_hydraulics` once per step (0.95 s), mostly input checks (`positive_array`, ~29 000 `np.all`/`np.any` calls) and the Colebrook iteration |
| Results-folder export of that transient | 16.7 | `results.xlsx`: 11.7 s (openpyxl writes ~311 000 cells); matplotlib text layout for the PNG figures and blueprint PDF |
| 3D scene build + first render | 1.84 | `ChannelScene.__init__` 1.07 s (pellet stack, quality probe render); ~0.45 s is the first import of VTK modules |
| Blueprint redraw (longitudinal section with overlay) | 0.41 | matplotlib patch transforms for the 23 hatched patches |
| Flow animation: scene build + 50 frames | 1.13 | scene build 0.75 s; 52 renders 0.40 s (≈ 7.7 ms each off-screen) |

## Speedups made

None. Every task the GUI runs per click takes under 2 s, the run itself runs on the worker thread,
and the plan only allows speedups that keep results identical. The candidates below are recorded
for later. Each would need a before/after comparison showing identical results.

## Candidates (not done)

1. **Excel export.** The xlsx writer dominates the results-folder export of long transients.
   Options: the `xlsxwriter` engine (a new dependency) or leaving the axial-snapshot sheet out of
   the workbook (the same data are already in the CSV files). Either changes the files written, so
   it needs a decision.
2. **Transient hydraulics.** `channel_hydraulics` re-validates its inputs on every step. Validating
   once per run would cut about a third of the transient's run time, without changing any numbers.
3. **Scene build.** The pellet stack translates 377 meshes one by one. Merging them before the
   translation would make it cheaper.
