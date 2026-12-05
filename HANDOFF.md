# HANDOFF — current state pointer

_Updated 2026-12-05: Phase 06C3-B raw-only combined predictor mode complete
for technical review._ The local implementation commit
`e05aca349428582e3016a314726a9c0dc882a5a3` adds the accepted 06C3-A
two-segment handoff adapter, physical-bounds reader, CF noleap raw product,
strict validator, and raw-only index while preserving historical-only mode.
Four corrected one-member pilots, the bounded legacy ABBY regression, the
independent ABBY spinup/historical comparison, and 14 scheduler-free tests
passed. After a validated 16-member GNU Parallel pilot, pending shared-array
tasks were migrated to four full-node, site-scoped raw-only jobs (ABBY
62605319, JERC 62605321, OSBS 62605326, SOAP 62605328). All jobs and their
dependent raw-index jobs completed 0:0. The four indices independently
validated **4,096/4,096** raw files and completion identities with zero
failures, exact noleap dates, ten active layers, and the full five-statistic
schema. No normalized product or frozen joint reference was created. See
`06C3B_RAW_CLOSEOUT.md` and `06C3B_RAW_SUMMARY.json` for paths, hashes,
scheduler evidence and phase ranges. Next: owner review of the raw products;
joint-reference freezing/normalization requires a separately authorized work
package. Do not begin 06C3-C, 06C4, or 06D here.

_Updated 2026-11-30: configuration-driven ensemble correction._ The active
ensemble CLI now requires `--campaign` JSON with one ordered member inventory,
configured dates/layers/identities, and an explicit `--attempt`. Generic
Slurm workers map zero-based array ordinals through that inventory; the new
README §12 and `examples/` give a complete ABBY example and submission guide.
The synthetic non-ABBY fixture and existing focused tests pass (six tests).
One isolated ABBY January 2020 check completed in `test/attempt3` with exact
raw-summary and accepted-reference normalized agreement; see
`ENSEMBLE_CONFIG_CLOSEOUT.md` for evidence and the setting audit. The accepted
ABBY `operational/attempt1` raw, normalized, and frozen reference products
remain unchanged. Tianyi deferred fuller normalized-product reuse metadata/
checksum validation and broader raw/static-input/implementation identity
fingerprinting; README §13 states current limitations. Next after GitHub
review: separate Phase 06A/06B follow-up, then joined Phase 06C work.

_Updated 2026-11-29: ABBY PPE2 upstream campaign complete._ The member-specific
lignin engine, immutable shared-reference normalization, focused tests, and
two-member smoke are complete. All 1,024 transient members passed inventory,
raw prediction, reference, and normalization checks under the dedicated
`operational/attempt1` output. Slurm jobs 62220005, 62220012, 62220015,
and 62220107 finished successfully. The reference SHA-256 is
`5826fff87e87956ee842a0bebbfbeb6e9344bfb7e4d47d9f919ef95e5524341e`.
Every raw and normalized file passed an independent hash and exact-arithmetic
audit; the unchanged exporter preserved a representative production scalar.
See `ABBY_PPE2_IMPLEMENTATION.md` and the attempt-local result index,
reference, diagnostics, and exporter validation for evidence. Next: joined
Phase 06C production member forcing exports, OLMT restart/EFC manifest,
ensemble restart overrides, and paired pilot. The older single-case state
below is retained as historical context.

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
