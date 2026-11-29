# HANDOFF — current state pointer

_Updated 2026-11-29: ABBY PPE2 upstream campaign._ The member-specific lignin
driver, immutable shared-reference normalization, focused arithmetic tests,
and two-member smoke are implemented. The declared transient input inventory
is complete (1,024/1,024). See `ABBY_PPE2_IMPLEMENTATION.md` for source and
smoke evidence. Operational Slurm jobs 62220005 (raw), 62220012 (reference),
62220015 (normalization), and 62220107 (postprocess) are submitted with
afterok dependencies. At 11:01 UTC, raw 2/1,024 completed; the remainder
were pending in Slurm. The reference is not frozen yet. Next: monitor the raw
array, rerun only failed member tasks, freeze after all 1,024 pass,
apply normalization, and hand products to
the separate Phase 06C session. The older single-case state below is retained
as historical context.

_Last updated: 2026-10-25_

Durable reference lives in **README.md** (pipeline, features §8a, outputs §8b,
key features §8c, plotting §8d, scalar comparison §8e) and **AGENTS.md**
(operating rules). This file is only a pointer to current state: what is done,
what is active, what is next.

## State: operational on ABBY; scalar comparison added

The ELM EFC engine (Stage 1 inputs + Stage 2 predict), the plotting package, and
the EFC-lignin vs ELM decomposition-scalar comparison are implemented, reviewed,
and verified on `ABBY_ctrlvertsoc` (operational attempt3).

## Done

- Engine `elm/` + `run_efc.py`: cfg → run-dir `.nc` → features → Stage-1 table →
  Stage-2 NetCDF. Verified on ABBY (2190×15, finite).
- Operational Slurm runs succeeded (latest: job 60254282, attempt3; 21 min,
  ~5 GB). Resource guidance in README §6b; example `slurm/run_efc_single_case.slurm`
  (now includes `--plot --compare-scalars`).
- Plotting `elm/plotting.py` + CLI `--plot` / `--plot-only` / `--plot-vars` /
  `--plot-dir`. **Truncated to the top `nlevsoi` = 10 active layers** across all
  EFC plots (`N_ACTIVE_LAYERS = 10`); data products keep all 15. Filenames use
  `10layer`.
- **Scalar comparison `elm/compare_scalars.py`** + CLI `--compare-scalars` /
  `--compare-only` / `--compare-dir` (README §8e): reads run-dir
  `T_SCALAR.nc`/`W_SCALAR.nc`, daily-means, truncates to 10 layers, aligns to
  `lignin_mean`, writes a comparison NetCDF, per-layer Pearson/Spearman
  correlations (CSV+JSON), and **four** 10-panel figures — a lignin-vs-product
  figure and a t/w-components figure, each for Option A (min–max) and Option B
  (mean-norm).
- **EFC units confirmed unitless** (relative abundance); plot label is now
  `"relative abundance (unitless)"` (README §8b).

## Active

- None.

## Next / open

- Run additional NEON sites/cases (watch the loud `io.py` validations).
- Optional: Slurm job array for many sites; small unit-test suite to lock the
  feature contract.
- Known perf limit: Stage 2 is ~near-serial (~20 min/case); real speedup needs
  process-based parallelism across layers/outcomes (README §6b).

## Conventions

- Interpreter: `/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python`.
- Output policy (ask user; default `/pscratch/sd/t/tianyihu/efc-prediction`;
  `{site}/{case}/{test|operational}/attempt{N}`; never write in repo): README §6,
  AGENTS.md §1.
- One case per invocation; `--compset` is a placeholder for future multi-case.
