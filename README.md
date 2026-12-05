# EFC Abundance Model — ELM Interface

Predict Extracellular Enzyme / Functional Capacity (EFC) abundance from land-model
output using a pre-trained Random-Forest bootstrap ensemble.

This repository drives the EFC model from **ELM** output produced by
[`elm-olmt`](/pscratch/sd/t/tianyihu/elm-olmt), replacing an earlier CLM-based
workflow. The ELM engine is written **from scratch** in `elm/`; the CLM code is
retained in `clm_ref/` **for reference only** and is not maintained.

---

## 1. Status

| Component | State |
|-----------|-------|
| ELM engine (`elm/`) + root caller (`run_efc.py`) | **Built & smoke-tested** (ABBY) |
| Stage 1 — inputs (`elm/build.py` + `io`/`surface`/`features`) | **Done** |
| Stage 2 — prediction (`elm/predict.py`, wraps the saved bundles) | **Done** |
| Plotting (`elm/plotting.py`) | **Done** (10 active layers; reviewed + smoke-tested) |
| Scalar comparison (`elm/compare_scalars.py`) | **Done** (EFC-lignin vs T/W_SCALAR; verified on ABBY) |
| Operational Slurm run (`slurm/run_efc_single_case.slurm`) | **Verified** (ABBY) |
| Phase 06C3-B combined raw lignin | **Verified** (4,096/4,096 original members) |
| Phase 06C3-B joint normalization | **Verified** (four frozen references; 4,096/4,096 combined normalized members; owner review next) |
| Model artifacts (`model_artifacts/cumulative70_bootstrap500/`) | **Ready** (8 bundles + manifest) |
| CLM reference code (`clm_ref/`) | **Frozen** — do not edit |

The original `predict_with_saved_cumulative70_models.py` is retained as the
Stage-2 contract reference; the engine's `elm/predict.py` is the maintained path.
See `HANDOFF.md` for the current-state pointer (done / active / next), and
[`log/README.md`](log/README.md) for phase reports.

---

## 2. Input data source — run-folder NetCDF (not the pkl)

**Decision (2026-10-11):** the engine reads the **per-variable NetCDF files in the
case run directory** (produced by `ncrcat` during elm-olmt postprocessing), **not**
the `.pkl`. The pkl collapses vertically-resolved variables to a single top layer
(`postprocess.py` slices `[:, index=0, gindex]`), so it cannot provide soil layers.
The run-folder `.nc` files retain the full vertical structure.

Verified against `ABBY_ctrlvertsoc_I20TRCNPRDCTCBC` (2026-10-11):

| File | dims | units | notes |
|------|------|-------|-------|
| `{run-dir}/H2OSOI.nc` | `(time=61320, levgrnd=15, lndgrid=1)` | `mm3/mm3` | soil moisture, all 15 layers |
| `{run-dir}/TSOI.nc`   | `(time=61320, levgrnd=15, lndgrid=1)` | `K`       | soil temperature, all 15 layers |
| `{run-dir}/NPP.nc`    | `(time=61320, lndgrid=1)`             | `gC/m^2/s`| scalar flux |

- `time` is hourly, expressed in **days** (step = 1/24). Coverage 2018–2024
  (7 years × 8760 h = 61320).
- `levgrnd` depths are read from the file coordinate (meters; e.g.
  0.0071, 0.0279, 0.0623, …), **never assumed**.

---

## 3. Architecture

A thin **root caller** drives an importable **engine package** in `elm/`:

```
run_efc.py                 # CLI entry point; parses arguments, drives the engine
  └── elm/                 # engine (importable package)
        io.py              #   read H2OSOI/TSOI/NPP .nc from run-dir; depths; hourly->daily
        config.py          #   parse elm-olmt .cfg (site, surffile, trans years, use_vertsoilc)
        surface.py         #   PCT_SAND/PCT_CLAY from surffile NetCDF; C/N from NEON csv
        features.py        #   trailing 7/30/365-day metrics (drydown + temperature), all layers
        build.py           #   nc + cfg + surfdata + csv -> consolidated per-case feature table
        predict.py         #   apply the 8 bootstrap bundles -> per-case NetCDF predictions
        plotting.py        #   render PNG figures (EFC predictions + driver features)
        compare_scalars.py #   EFC-lignin vs ELM T_SCALAR/W_SCALAR (active layers)
        paths.py           #   resolve/create run-location dirs (see §6)
```

### CLI (single case per invocation)

```bash
run_efc.py --site ABBY \
           --case-name ABBY_ctrlvertsoc \
           --config  /pscratch/.../ABBY/config/ABBY_ctrlvertsoc.cfg \
           --run-dir /pscratch/.../ABBY_ctrlvertsoc_I20TRCNPRDCTCBC/run \
           --neon-csv-root /pscratch/sd/t/tianyihu/CTSM_Hu/neon_surffiles \
           --output-root   /pscratch/sd/t/tianyihu/efc-prediction \
           --compset I20TRCNPRDCTCBC \   # placeholder; reserved for later use
           --mode test \                 # test | operational  (see §6)
           --use-vertsoilc true \        # default true (see §5)
           --stage all \                 # inputs | predict | all
           --jobs 2                      # Stage-2 predict parallelism (see §6b)
```

- `--run-dir` is **explicit** (the compset suffix in the folder name is not
  reliably reconstructable from the cfg).
- `--compset` is accepted but currently a **placeholder** for future multi-case use.
- Multiple cases per run are **not** supported yet — one case per invocation.

---

## 4. Pipeline overview

```
ELM run (elm-olmt)                      this repo
──────────────────                      ─────────
.cfg config  ───┐
                ├─▶  elm/ engine  ─▶  one consolidated         ─▶  elm/predict  ─▶  per-case
run-dir *.nc  ──┤    (Stage 1)        per-case feature table       (Stage 2)        NetCDF
NEON csv  ─────┤                       (long form, all layers)                       predictions
surfdata nc  ──┘
```

- **Stage 1 (`elm/build.py`):** read `H2OSOI/TSOI/NPP` from the run-dir `.nc`,
  aggregate hourly→daily (no-leap), engineer trailing 7/30/365-day hydrothermal
  features for **all 15 `levgrnd` layers**, attach soil texture + C/N, and write
  **one consolidated long-form feature table** per case.
- **Stage 2 (`elm/predict.py`):** load the 8 bootstrap bundles named in
  `model_artifacts/cumulative70_bootstrap500/manifest.json`, select each
  outcome's feature subset from the master table, and write a per-case **NetCDF**.

Daily aggregation: SM/ST = daily mean; `ST` converted K→°C; `NPP_daily` =
daily-mean flux in gC/m^2/s (matching the trained-model feature).

---

## 5. Soil layers — build on all `levgrnd`, analyze the active `nlevsoi`

The CLM workflow hardcoded the top 5 layers. The ELM engine builds features and
predictions on **all `levgrnd` layers present in the run-dir files** (15 for the
verified case). **Analysis layers (plots + scalar comparison), however, are
truncated to the first `nlevsoi` = 10 hydrologically-active layers** — the
layers that actually participate in decomposition (see below). The data products
(Stage-1 parquet, Stage-2 NetCDF) still retain all 15 layers, matching raw ELM
output; only the visualization/comparison layer restricts to 10. This is a
single module constant (`elm/plotting.py::N_ACTIVE_LAYERS = 10`).

**Why only the top 10 layers are active.** When `use_vertsoilc = .true.`, ELM's
decomposition cascade runs on `nlevdecomp = nlevsoi` layers, not `nlevgrnd`.

E3SM evidence (`components/elm/src/main/elm_varpar.F90`, lines 216–220):

```fortran
if (use_vertsoilc) then
   nlevdecomp      = nlevsoi      ! vertically resolved decomposition
   nlevdecomp_full = nlevgrnd
else
   nlevdecomp      = 1            ! single bulk layer
   nlevdecomp_full = 1
end if
```

For the standard ELM/NEON configuration `nlevsoi = 10` and `nlevgrnd = 15`
(confirmed in `elm_varpar`: `nlevsoi = 10`, `nlevgrnd = 15`). In
`DecompCascadeCNMod.F90::decomp_rate_constants_cn`, `t_scalar`, `w_scalar`, and
`decomp_k` are computed over `do j = 1, nlevdecomp`, i.e. the top 10 layers; the
bottom 5 `levgrnd` nodes (depths ~286 cm → ~3518 cm in the verified case) are
inactive bedrock that do not take part in soil-pool decomposition. Analyzing
EFC predictions against decomposition therefore only makes sense on these 10
active layers.

The verified production case uses `use_vertsoilc = .true.`. Both `H2OSOI` and
`TSOI` are written on `levgrnd` (15) in the run-dir files, so the engine builds
features on **`levgrnd`**, with depths read from the data, then truncates to 10
for analysis.

- `--use-vertsoilc` is a CLI argument, **default `true`**.
- Loud runtime check: if the loaded soil variables are single-layer
  (`use_vertsoilc=.false.` at run time), the engine raises rather than silently
  mis-handling the shape.

---

## 6. Run locations & output policy (repo rule)

**The agent ALWAYS asks the user where work runs and outputs go** at the start of
any run-producing task. **Default root: `/pscratch/sd/t/tianyihu/efc-prediction`.**

Layout (the engine creates these directories and selects the next free attempt):

```
/pscratch/sd/t/tianyihu/efc-prediction/
  {site}/
    {case-name}/
      test/
        attempt1/  attempt2/  ...     # smoke tests / dev runs; each retry isolated
      operational/
        attempt1/  attempt2/  ...     # production runs; re-runs get new attempts
```

- `test/` and `operational/` outputs are kept **separate**.
- Each retry (test or operational) goes to its own `attemptN/` subfolder.
- The `.slurm` script and the Slurm `--output/--error` logs live **in the same
  `attemptN/` folder** as the scientific outputs (pre-create the attempt dir,
  submit from there, pass it to the engine via `--output-dir`). The repo
  `slurm/` holds examples only.
- Outputs are **never** written inside the git repo; the repo `outputs/` path is a
  git-ignored placeholder only.

This rule is also recorded in `AGENTS.md` for agent sessions.

---

## 6b. Compute & Slurm (operational runs)

**Operational runs go through Slurm, not the login node.** Stage 2 (prediction)
dominates wall time: on the verified ABBY case the full run is ~19 min (Stage 1
~1.4 min / ~0.1 GB; whole run peaks at ~4.6 GB RAM).

Measured from the first operational run (ABBY_ctrlvertsoc, job 59704245,
`seff`): **the workload is effectively near-serial** — ~137% CPU (~1.4 cores
busy on average), ~19 min wall regardless of cores allocated. `--jobs` applies
joblib thread parallelism across the 500 bootstrap members, but scikit-learn RF
`.predict` on these small inputs holds the GIL enough that threads barely
engage. **This is a performance limitation, not a correctness issue** — results
are numerically identical to serial (verified max abs diff 0.00e+00).

Practical guidance:

- **Do not over-allocate cores.** More cores do not reduce wall time here and
  only increase the `shared` charge and backfill wait. Recommended operational
  resources (the example-script defaults): **`--cpus-per-task=4`** (2 physical
  cores), **`--mem=8GB`** (observed ~4.6 GB), **`--time=00:40:00`** (observed
  ~19 min). `--jobs` is set to the physical-core count (2).
- **Pin BLAS/OpenMP to 1 thread** in the job (the example script exports
  `OMP_NUM_THREADS=1` etc.) to avoid nested oversubscription.
- Example single-case submission script:
  [`slurm/run_efc_single_case.slurm`](slurm/run_efc_single_case.slurm) —
  Perlmutter CPU, `--qos=shared`, `--account=m4803`, `--cpus-per-task=4`,
  `--mem=8GB`, `--time=00:40:00`, `--mode operational`. Submit from a
  pre-created attempt dir (see §6); case overridable via `SITE` / `CASE_NAME` /
  `CONFIG` / `RUN_DIR` env vars.
- One case per job. For many sites, wrap this in a Slurm **job array** (not
  included yet).

> **Known limitation / future work:** real speedup needs **process-based**
> parallelism across the 15 layers and/or 8 outcomes (loky backend), not threads
> across 500 tiny predicts. Until then, treat each case as ~20 min near-serial.
> Also: `shared`-queue waits were 1–6 h during testing and `squeue --start`
> estimates were unreliable — plan batches accordingly.

---

## 7. Other data sources

| Input | Source | Notes |
|-------|--------|-------|
| Site, case name, transient years, `use_vertsoilc`, surffile path | **`.cfg`** passed via `--config` | `[simulation] sites/case_names`, `[run_lengths] trans_startyear/nyears_trans`, `[case_options] surffile/use_vertsoilc`. |
| Soil texture `PCT_SAND`, `PCT_CLAY` | **surfdata NetCDF** referenced by `[case_options] surffile` | Read directly from the surface-data file. |
| Soil C / N / (C:N) | **`{neon-csv-root}/{SITE}_surfaceData.csv`** | NEON schema: `carbonTot`, `nitrogenTot`, `biogeoTopDepth/BottomDepth`, `bulkDensExclCoarseFrag`. C% = carbonTot/10, N% = nitrogenTot/10. |

- **Sites:** NEON — ABBY, JERC, RMNP, TALL, YELL, TEAK, WREF, SOAP, OSBS, …
- **Compset:** transient / historical — **`I20TRCNPRDCTCBC`** (`I20` family).

---

## 8. Outputs (simplified — not byte-compatible with CLM)

### Stage-1 feature table (per case) — one consolidated table
- Long form: `site, Date, soil_layer, soil_node_depth_cm, <engineered features...>`.
- **Parquet** (compact), with an optional CSV copy for inspection.
- The predictor selects each outcome's feature subset in-memory from the manifest.

Feature families (per layer, trailing W=7 / M=30 / Y=365 days):
`SM`, `ST`, `NPP_daily`, `SM_A_*_esm`, `SM_tau_*_esm`, `SM_theta_res_*_esm`,
`A_*_HT/LT/T`, `CV_*_T`, plus static `sand`, `clay`, `soil c (%)`, `soil n (%)`, `c/n`.
Drydown + temperature metrics are **ported into `elm/features.py`** (from
`clm_ref/efc_workflow.py`), so the engine has no legacy dependency.

### Stage-2 predictions (per case) — NetCDF
- One `.nc` per case; dims `(time, soil_layer)`; coord `soil_node_depth_cm(soil_layer)`.
- Variables per outcome × stat: `carbohydrate_mean/median/sd/q025/q975`, etc.,
  for the 8 manifest outcomes.
- Default: 5 summary stats; optional full 500-member `bootstrap` dimension (flag).
- Self-describing attributes (units, compset, provenance, bootstrap count);
  round-trips into `xarray`.

### Provenance
- One consolidated JSON per case (run-dir, cfg, surffile, NEON csv paths, compset,
  transient years, layer count + depths, date coverage, verified units).

---

## 8a. Feature definitions (model inputs)

All features are computed **per soil layer, per prediction day** in
`elm/features.py` (dynamic/hydrothermal) and `elm/surface.py` (static soil
properties). Dynamic features use three **trailing windows** that *exclude the
current day*; the engine requires a 365-day warmup before the first prediction.

| Window label | Trailing length | Rolling smoothing (temperature) |
|--------------|-----------------|---------------------------------|
| `W` | 7 days | 1 day (no smoothing) |
| `M` | 30 days | 7-day centered mean |
| `Y` | 365 days | 7-day centered mean |

Below, `*` is a placeholder for the window label (`W` / `M` / `Y`).

### Instantaneous (current-day) hydrothermal
| Feature | Definition | Units |
|---------|------------|-------|
| `SM` | Daily-mean soil moisture (volumetric) at the current day | mm3/mm3 |
| `ST` | Daily-mean soil temperature at the current day (K→°C) | °C |
| `NPP_daily` | Daily-mean net primary productivity flux (site-level, repeated per layer) | gC/m^2/s |

### Soil-moisture drydown metrics (`drydown_metrics`, per window)
Computed from the trailing soil-moisture series by detecting monotonically
**decreasing** sub-sequences (length ≥ 3) with a 5%-of-range tolerance.
| Feature | Definition | Units |
|---------|------------|-------|
| `SM_A_*_esm` | Mean of the **minima** of the detected drydown sequences (asymptotic/residual moisture level, `A`). If no sequence is found, falls back to the window mean. | mm3/mm3 |
| `SM_tau_*_esm` | Mean **length** (in days) of the detected drydown sequences (drydown timescale, `tau`). 0 if none found. | days |
| `SM_theta_res_*_esm` | Mean **amplitude** (max − min) of the detected drydown sequences (drawdown magnitude, `theta_res`). 0 if none found. | mm3/mm3 |

### Soil-temperature metrics (`temperature_metrics`, per window)
Computed on the trailing temperature series converted to °C. `HT`/`LT` use a
rolling-window centered mean (see table above); `T`/`CV` use the raw °C series.
| Feature | Definition | Units |
|---------|------------|-------|
| `A_*_HT` | Max of the rolling-mean temperature over the window (high-temperature extreme) | °C |
| `A_*_LT` | Min of the rolling-mean temperature over the window (low-temperature extreme) | °C |
| `A_*_T` | Mean temperature over the window | °C |
| `CV_*_T` | Coefficient of variation of temperature over the window (`scipy.stats.variation`) | dimensionless |

### Static soil properties (per layer; constant in time)
| Feature | Source | Definition | Units |
|---------|--------|------------|-------|
| `sand` | surfdata `PCT_SAND` | Sand fraction (deepest value carried into bedrock `levgrnd` nodes) | % |
| `clay` | surfdata `PCT_CLAY` | Clay fraction (deepest value carried forward) | % |
| `soil c (%)` | NEON csv `carbonTot` | Soil carbon mass percent = `carbonTot / 10` | % |
| `soil n (%)` | NEON csv `nitrogenTot` | Soil nitrogen mass percent = `nitrogenTot / 10` | % |
| `c/n` | NEON csv | Carbon-to-nitrogen ratio = `carbonTot / nitrogenTot` | dimensionless |

The full engineered table (long form) therefore has, per layer per day: the 3
instantaneous columns, 7 window metrics × 3 windows = 21 dynamic columns, and 5
static columns, plus identifiers (`site`, `Date`, `soil_layer`,
`soil_node_depth_cm`) and `history_start` / `history_end`.

---

## 8b. Predicted variables (model outputs)

The ensemble predicts **8 EFC (extracellular enzyme / functional capacity)
outcomes**, each a cumulative enzyme-activity class. The 8 outcomes come from
`manifest.json`; each is written to the per-case NetCDF under a slugged name
(outcome lowercased, spaces → `_`).

| Outcome (manifest) | NetCDF variable prefix | Enzyme / functional group |
|--------------------|------------------------|---------------------------|
| Carbohydrate | `carbohydrate` | Carbohydrate (C-acquisition) degrading capacity |
| Lignin | `lignin` | Lignin / oxidative (recalcitrant-C) degrading capacity |
| Organic N | `organic_n` | Organic-nitrogen acquisition capacity |
| MonomerN | `monomern` | Nitrogen-monomer acquisition capacity |
| Inorganic N | `inorganic_n` | Inorganic-nitrogen acquisition capacity |
| Organic P | `organic_p` | Organic-phosphorus acquisition capacity |
| Monomer P | `monomer_p` | Phosphorus-monomer acquisition capacity |
| Inorganic P | `inorganic_p` | Inorganic-phosphorus acquisition capacity |

Each outcome is predicted by **500 bootstrap RandomForest members**. The NetCDF
stores, per outcome, 5 summary statistics across the 500 members, each on the
`(time, soil_layer)` grid:

| NetCDF variable | Statistic across the 500 bootstrap members |
|-----------------|----------------------------------------------|
| `<prefix>_mean` | Ensemble mean |
| `<prefix>_median` | Ensemble median |
| `<prefix>_sd` | Ensemble standard deviation (ddof=1) |
| `<prefix>_q025` | 2.5th percentile (lower 95% bound) |
| `<prefix>_q975` | 97.5th percentile (upper 95% bound) |

Optionally (with `--keep-bootstraps`) a full `<prefix>_bootstrap` variable on
`(time, soil_layer, bootstrap)` retains all 500 members.

> **Units of the outcomes (confirmed):** the predicted EFC values are
> **unitless** — each outcome is the *relative abundance* of that enzyme /
> functional-capacity class versus all the other EFC classes. There is no
> physical unit to attach; the engine reproduces this relative-abundance scale
> from the trained models (`enzyme_meta_data_with_hydrothermal_11.csv`,
> AOGS_EFC Submission3). Plotting therefore labels EFC axes
> **"relative abundance (unitless)"**.

---

## 8c. Key features for plotting (derived from the model contract)

**Source of truth:** the models are *already* feature-selected. The manifest's
`feature_source` is `selected15_cumulative70_features.json` ("cumulative70" =
the top predictors explaining a cumulative ~70% of RandomForest importance from
the training-time importance/robustness analysis). Each bundle's `features` list
in `manifest.json` **is** that outcome's retained important-feature set — so the
union below is the complete set of model-relevant inputs; everything else in the
Stage-1 table is unused by the models.

> **Scope note:** the per-feature importance *ranking/scores* were computed
> during training and are **not** stored in this repo (only the selected names
> survive in the manifest). A true per-feature importance ranking **cannot be
> concluded from this repo's code** without re-running an importance analysis on
> the loaded forests. The ranking below is by **cross-outcome usage frequency**
> (how many of the 8 models retained the feature), which is a defensible proxy
> for "generally important" and is fully derivable from the manifest.

### Feature usage across the 8 outcomes (from `manifest.json`)

| Feature | # outcomes using it (of 8) | Outcomes |
|---------|:--:|---------|
| `soil c (%)` | **8** | all |
| `c/n` | **6** | Lignin, MonomerN, Inorganic N, Organic P, Monomer P, Inorganic P |
| `A_Y_T` | **4** | Lignin, MonomerN, Inorganic N, Monomer P |
| `SM_tau_Y_esm` | 3 | Lignin, Inorganic N, Inorganic P |
| `NPP_daily` | 3 | Carbohydrate, MonomerN, Organic P |
| `clay` | 3 | Organic N, Inorganic N, Monomer P |
| `SM_theta_res_Y_esm` | 2 | Lignin, Organic P |
| `sand` | 2 | Organic P, Inorganic P |
| `SM_A_Y_esm` | 2 | Carbohydrate, Inorganic N |
| `SM` | 2 | MonomerN, Inorganic N |
| `SM_theta_res_M_esm` | 2 | Organic N, MonomerN |
| `SM_theta_res_W_esm` | 1 | Organic N |
| `SM_tau_W_esm` | 1 | Monomer P |
| `CV_Y_T` | 1 | Inorganic P |

### Recommended key features to plot

- **Primary (dominant, used by most/all models):**
  `soil c (%)` (8/8), `c/n` (6/8), `A_Y_T` (4/8). These three are the backbone
  predictors across the enzyme classes — a soil-chemistry pair plus the annual
  mean soil temperature.
- **Secondary (recurring hydrothermal/texture drivers):**
  `NPP_daily`, `SM_tau_Y_esm`, `clay`, `SM`, `SM_A_Y_esm`,
  `SM_theta_res_Y_esm`, `sand`. These capture productivity, annual soil-moisture
  drydown behavior, and texture.
- **Observation on window scale:** the retained dynamic features are
  overwhelmingly the **annual (`Y`) window** (drydown `SM_*_Y_esm`, temperature
  `A_Y_T` / `CV_Y_T`), with only `SM_theta_res_M/W` and `SM_tau_W` from shorter
  windows. For plotting, the annual-window metrics are the most model-relevant.

### Per-outcome feature sets (exact model inputs)

| Outcome | Features (trained order) |
|---------|--------------------------|
| Carbohydrate | `soil c (%)`, `SM_A_Y_esm`, `NPP_daily` |
| Lignin | `SM_theta_res_Y_esm`, `A_Y_T`, `c/n`, `SM_tau_Y_esm`, `soil c (%)` |
| Organic N | `ST`, `clay`, `soil c (%)`, `SM_theta_res_M_esm`, `SM_theta_res_W_esm` |
| MonomerN | `A_Y_T`, `SM`, `SM_theta_res_M_esm`, `SM_theta_res_Y_esm`, `NPP_daily`, `c/n`, `soil c (%)` |
| Inorganic N | `soil c (%)`, `A_Y_T`, `SM_A_Y_esm`, `c/n`, `SM`, `SM_tau_Y_esm`, `clay` |
| Organic P | `SM_theta_res_Y_esm`, `sand`, `c/n`, `NPP_daily`, `soil c (%)` |
| Monomer P | `A_Y_T`, `SM_tau_W_esm`, `clay`, `c/n`, `soil c (%)` |
| Inorganic P | `c/n`, `sand`, `CV_Y_T`, `soil c (%)`, `SM_tau_Y_esm` |

> Note: `ST` (current-day soil temperature) appears only for **Organic N**;
> it is the one instantaneous temperature feature retained by any model.

---

## 8d. Plotting (`elm/plotting.py`)

Renders PNG figures from a case's Stage-1/Stage-2 products
(`{case}_EFC_predictions.nc` + `{case}_features.parquet`, CSV fallback). Uses
the existing env (matplotlib, headless `Agg`), DPI 150, no new dependencies.

**Output layout — one self-contained folder per EFC outcome:**

```
{plot-dir}/{outcome_slug}/
  {outcome}_prediction_10layer.png   # EFC: 10 panels (one per active layer),
                                      # mean + median (dashed) + q025-q975 band
  <that outcome's driver features>    # from manifest.json features[]; shared
                                      # features are re-plotted in each folder
```

Only the top `nlevsoi` = 10 hydrologically-active layers are plotted (see §5);
the Stage-1/Stage-2 data products still hold all 15.

**Driver-feature figures** are dispatched by how the column varies in the
feature table (detected programmatically, not hardcoded):

| Feature kind | Example features | Figure |
|--------------|------------------|--------|
| static, depth-varying | `soil c (%)`, `c/n`, `sand`, `clay` | `*_profile.png` — value vs depth (log-depth, surface on top) |
| dynamic, per-layer | `A_Y_T`, `SM`, `ST`, `SM_*_esm`, `CV_Y_T` | `*_10layer.png` — 10-panel timeseries |
| dynamic, site-level | `NPP_daily` (identical across layers) | `*_timeseries.png` — single timeseries |

- EFC y-axes are labeled **"relative abundance (unitless)"** (confirmed; see
  §8b). Driver-feature axes use the units in §8a.
- Feature units/labels follow §8a; feature→folder membership follows the
  per-outcome sets in §8c.

### CLI

Plotting is driven through `run_efc.py`:

| Flag | Effect |
|------|--------|
| `--plot` | after Stage 2, render into `{output-dir}/plots` (no-op + warning under `--stage inputs`) |
| `--plot-only` | skip Stage 1/2; render from existing products in `--output-dir` (required) |
| `--plot-vars` | `all` (default) or comma list of outcome names/slugs, e.g. `lignin,carbohydrate` |
| `--plot-dir` | destination root (default `{output-dir}/plots`) |

```bash
# plot one outcome from an existing operational attempt (no recompute)
run_efc.py --plot-only \
  --site ABBY --case-name ABBY_ctrlvertsoc \
  --output-dir .../ABBY/ABBY_ctrlvertsoc/operational/attempt2 \
  --plot-dir   .../ABBY/ABBY_ctrlvertsoc/plot \
  --plot-vars  lignin
```

`--plot` is included in `slurm/run_efc_single_case.slurm`, so operational runs
emit figures alongside the scientific outputs.

---

## 8e. EFC-lignin vs ELM decomposition scalars (`elm/compare_scalars.py`)

ELM regulates each soil C pool's decomposition rate by multiplicative
environmental scalars (`DecompCascadeCNMod.F90`):

```
decomp_k = k_base * t_scalar * w_scalar * depth_scalar * o_scalar / dt
```

where `t_scalar` (temperature inhibition) and `w_scalar` (moisture/dryness
inhibition) are the two hydrothermal controls. The project goal is to test
whether the predicted **EFC-Lignin** abundance (the oxidative / recalcitrant-C
degrading class) can **represent** these scalars. This module compares the
predicted EFC-lignin to `t_scalar`, `w_scalar`, and their product
`t_scalar × w_scalar`, **per active layer** (top `nlevsoi` = 10).

**Inputs (no recompute of the scalars):** ELM already writes the scalars as
history fields in the run directory — `T_SCALAR.nc` and `W_SCALAR.nc`, each on
`(time, levdcmp, lndgrid)`, dimensionless (`units = 1`), at the same hourly
cadence as the soil drivers. The module aggregates them hourly→daily mean
(no-leap, reusing `elm/io.py` helpers), truncates to the first 10 layers, and
aligns to the EFC prediction dates (`lignin_mean`, with `q025`/`q975` retained).

Verified ABBY ranges (hourly, before aggregation): `w_scalar ∈ [0, 1]`;
`t_scalar ∈ [0.29, 2.17]` (a Q10 term that **exceeds 1** above 25 °C — it is not
bounded to [0,1]); `t_scalar × w_scalar ∈ [0, ~2.2]`.

**Scaling / comparison strategy.** Because EFC is a unitless relative abundance
and the scalars live on different ranges, the "can EFC represent the scalars"
question is fundamentally a **co-variation** question. The module therefore:

- Computes **per-layer Pearson and Spearman correlations** of `lignin_mean` vs
  each of `t_scalar`, `w_scalar`, `t_scalar × w_scalar` (scale-invariant, so it
  sidesteps the normalization ambiguity). Written to CSV + JSON and annotated on
  the figures.
- Renders **two separate 10-panel figures** (to
  avoid an over-crowded single panel):
  - a **lignin-vs-product** figure — EFC-lignin overlaid with only
    `t_scalar × w_scalar` (the combined decomposition control), and
  - a **scalar-components** figure — only `t_scalar` and `w_scalar` (the two
    components), without lignin.
- The lignin scalar comes from `--normalized-file` when supplied. For legacy
  single-case comparison, the numerical Option A member-wise min–max is
  computed over the full saved prediction period; the ELM scalars remain native.

**Outputs** (into `{output-dir}/scalar_comparison/`, default; overridable with
`--compare-dir`):

```
{case}_lignin_vs_scalars.nc                              # aligned daily series
                                                    # (lignin_mean/q025/q975 +
                                                    #  lignin_mean_minmax +
                                                    #  t_scalar/w_scalar/tw_product)
{case}_lignin_scalar_correlations.csv                    # per-layer x scalar r/p
{case}_lignin_scalar_correlations.json                   # same + metadata
{case}_lignin_vs_product_optA_minmax_10layer.png         # A: lignin vs t x w
{case}_scalar_components_optA_native_10layer.png         # A: t_scalar, w_scalar
```

### CLI

| Flag | Effect |
|------|--------|
| `--compare-scalars` | after Stage 2, read `T_SCALAR.nc`/`W_SCALAR.nc` from `--run-dir` and write the comparison into `{output-dir}/scalar_comparison` (no-op + warning under `--stage inputs`) |
| `--compare-only` | skip Stage 1/2; run the comparison from existing predictions in `--output-dir` (requires `--output-dir`, `--run-dir`, and `--config` for the transient start year) |
| `--compare-dir` | destination for comparison outputs (default `{output-dir}/scalar_comparison`) |

```bash
# compare against an existing operational attempt (no recompute)
run_efc.py --compare-only \
  --site ABBY --case-name ABBY_ctrlvertsoc \
  --config  /pscratch/.../ABBY/config/ABBY_ctrlvertsoc.cfg \
  --run-dir /pscratch/.../ABBY_ctrlvertsoc_I20TRCNPRDCTCBC/run \
  --neon-csv-root /pscratch/sd/t/tianyihu/CTSM_Hu/neon_surffiles \
  --output-dir .../ABBY/ABBY_ctrlvertsoc/operational/attempt2
```

`--compare-scalars` is included in `slurm/run_efc_single_case.slurm`, so
operational runs emit the comparison alongside the predictions and figures.

---

## 9. Layout (repo)

```
efc-model-refactor/
  run_efc.py                   # root caller (CLI)
  elm/                         # engine package
    io.py config.py surface.py features.py build.py predict.py plotting.py compare_scalars.py paths.py
  predict_with_saved_cumulative70_models.py   # Stage-2 contract reference (not maintained)
  model_artifacts/             # 8 bundles (git-ignored) + manifest.json (tracked)
  examples/                    # campaign configuration examples
  slurm/                       # example single-case and ensemble batch scripts
  tests/                       # focused regression and interface tests
  clm_ref/                     # frozen CLM reference (do not edit)
  AGENTS.md                    # agent operating rules (run-location policy, env)
  HANDOFF.md                   # current-state pointer (done / active / next)
  log/                         # phase reports and compact evidence
  outputs/                     # git-ignored placeholder (real outputs go to efc-prediction)
```

---

## 10. Environment

```bash
/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
```

Has xarray, scikit-learn, joblib, pandas, numpy, scipy. (The old CLM README's
`/opt/anaconda3/envs/neon-efc/bin/python` does not exist on this machine.)

---

## 11. Version control notes

- The ~2 GB `*.joblib` bundles, all generated outputs (in `efc-prediction/`, not
  the repo), and ELM `*.pkl`/`*.nc` inputs are **git-ignored**; only source, the
  small `manifest.json`, and docs are tracked.
- The ELM engine is developed fresh in `elm/` + `run_efc.py`; `clm_ref/` is
  read-only reference with intentionally broken embedded paths.
## 12. Ensemble EFC workflow

`ensemble_efc.py` runs each declared control member through the existing
single-case feature/predictor engine, freezes one per-layer reference from the
**complete declared population**, and applies that reference to saved raw
`lignin_mean`. The six commands are `inventory`, `raw`, `freeze`, `normalize`,
`index`, and `diagnostics`. Pass 2 never rebuilds features or reruns RF models.
An individual member's normalized series need not reach zero or one.

### Inputs and configuration

Each member's `run_dir` must contain hourly `H2OSOI.nc`, `TSOI.nc`, and
`NPP.nc` on a matching noleap, single-grid time axis. The source epoch must
be January 1 of the ELM `.cfg` transient start year. The engine reads all
source history, forms daily drivers, and builds the unchanged 365-day trailing
features **before** selecting `prediction_start` through `prediction_end` for
inference. Thus source-history coverage includes the antecedent period;
prediction/reference dates are the selected output interval. Source depths
come from ordered `levgrnd` coordinates. `active_layers` selects the first N
layers without depth interpolation. Production predicts Lignin with the fixed
saved 500-bootstrap model, unchanged features and physical input units.

`--campaign` is required. Its JSON object has these fields:

| Field | Meaning |
|---|---|
| `reference_id`, `site`, `control_case` | Explicit reference and source identities; site/case must agree with the ELM `.cfg`. |
| `elm_config`, `neon_csv_root` | Shared ELM `.cfg` and directory containing `{site}_surfaceData.csv`. |
| `member_inventory` | Ordered JSON array or CSV with `member_id,run_dir`. IDs are preserved exactly. |
| `prediction_start`, `prediction_end` | Inclusive `YYYY-MM-DD` dates, also the reference-fit period. |
| `active_layers` | Positive count of first source layers to predict. |
| `diagnostic_members`, `diagnostic_layers` | Optional distinct declared IDs and 1-based active layers. Defaults: first/middle/last distinct members and first/last distinct layers. |

Paths in the campaign JSON resolve relative to that file; `run_dir` paths in
the inventory resolve relative to the inventory file. Absolute paths also
work. There is no member-name pattern or implied Sobol index in the generic
CLI. Example configuration (the complete runnable version is
`examples/abby_ppe2_campaign.json`):

```json
{
  "reference_id": "ABBY-ppe2-1024-2019-2024-lignin-v1",
  "site": "ABBY", "control_case": "ABBY_ppe2_vertc",
  "elm_config": "/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc/ABBY/config/ABBY_ppe2_vertc.cfg",
  "neon_csv_root": "/pscratch/sd/t/tianyihu/CTSM_Hu/neon_surffiles",
  "member_inventory": "abby_ppe2_members.csv",
  "prediction_start": "2019-01-01", "prediction_end": "2024-12-31",
  "active_layers": 10,
  "diagnostic_members": ["g00001", "g00512", "g01024"],
  "diagnostic_layers": [1, 10]
}
```

`examples/abby_ppe2_members.csv` is the complete ordered 1,024-member
inventory. Its two columns are `member_id,run_dir`; a smaller inventory may
also be a JSON list of objects with those keys. For ABBY, run directories are
under `/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc/ABBY/UQ/ABBY_ppe2_vertc_I20TRCNPRDCTCBC/`.
The original IDs g00001–g01024 remain unchanged (g00001 is Sobol row 1).

### Commands and attempts

Use the documented Perlmutter Python interpreter below, and allocate a fresh
`test/attemptN` or `operational/attemptN` outside the repository. A single
coordinator chooses the attempt; all workers receive the same explicit path.
These are small sequential examples using a **small declared campaign**:

```bash
EFC_PYTHON=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
EFC_REPO=/pscratch/sd/t/tianyihu/efc-model-refactor
EFC_CAMPAIGN=/path/to/small_campaign.json
EFC_ATTEMPT=/path/to/output/test/attempt1
mkdir -p "$EFC_ATTEMPT"
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" inventory   --campaign "$EFC_CAMPAIGN" --attempt "$EFC_ATTEMPT"
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" raw         --campaign "$EFC_CAMPAIGN" --attempt "$EFC_ATTEMPT" --members member_a,member_b --jobs 2
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" freeze      --campaign "$EFC_CAMPAIGN" --attempt "$EFC_ATTEMPT"
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" normalize   --campaign "$EFC_CAMPAIGN" --attempt "$EFC_ATTEMPT" --members all
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" index       --campaign "$EFC_CAMPAIGN" --attempt "$EFC_ATTEMPT"
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" diagnostics --campaign "$EFC_CAMPAIGN" --attempt "$EFC_ATTEMPT"
```

`--members` defaults to `all`, accepts comma-separated original IDs, and
preserves their supplied execution order. `--member-index N` selects the
zero-based Nth inventory row and is exclusive with `--members`. The generic
array worker uses that ordinal; array task numbers are never converted to
member names. `--jobs` defaults to 1 Joblib bootstrap worker; `--mode`
defaults to `test` and labels raw engine executions (`test|operational`).
The invoking interpreter is used for child inference. These CLI options
override only their execution defaults; the campaign JSON controls identity,
dates, layers, and source paths.

A selected subset can smoke raw prediction and normalization arithmetic, but
`freeze` requires **every member in that campaign's inventory**. For a
complete two-member smoke, make a separate small campaign JSON with a new
reference ID and a two-row inventory, then use a fresh test attempt. Never
freeze a subset against the full production inventory. To resume an unchanged
campaign attempt, select only failed original IDs; validated raw members are
skipped by the current resume check. A failed **smoke** test starts a fresh
`test/attemptN` under `AGENTS.md`. `index` writes
completed/failed/incomplete states for the selected inventory rows.

### Slurm dependency example

`slurm/ensemble_efc.slurm` and `slurm/ensemble_postprocess.slurm` are generic
workers; `slurm/submit_ensemble_example.sh` is the complete four-job
submission example. It copies scripts into a **new** attempt, derives array
bounds `0..N-1` from the ordered inventory, limits concurrent array tasks,
captures each job ID, and submits raw → `afterok` reference → `afterok`
normalized → `afterok` index/diagnostics. Both arrays use the same ordinal
mapping, including noncontiguous retries selected with Slurm's `--array`
indices. For a reordered small subset, use `--members` sequentially or give
it its own ordered inventory. The optional exporter check in postprocessing
requires explicit `EFC_EXPORTER` and `EFC_EXPORT_MEMBER`; normal diagnostics
need neither exporter nor T/W scalar files.

```bash
EFC_REPO=/pscratch/sd/t/tianyihu/efc-model-refactor
EFC_PYTHON=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
EFC_CAMPAIGN="$EFC_REPO/examples/abby_ppe2_campaign.json"
EFC_ROOT=/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ppe2_lignin_ensemble
mkdir -p "$EFC_ROOT/test"
EFC_N=1; while [ -e "$EFC_ROOT/test/attempt$EFC_N" ]; do EFC_N=$((EFC_N+1)); done
EFC_ATTEMPT="$EFC_ROOT/test/attempt$EFC_N"
export EFC_REPO EFC_PYTHON EFC_CAMPAIGN EFC_ATTEMPT
export EFC_ACCOUNT=m4803 EFC_QOS=shared EFC_CONSTRAINT=cpu
export EFC_CPUS_PER_TASK=4 EFC_JOBS=2 EFC_MEM=4GB EFC_TIME=00:30:00
export EFC_ARRAY_CONCURRENCY=8 EFC_MODE=test
bash "$EFC_REPO/slurm/submit_ensemble_example.sh"
```

On Perlmutter CPU, 4 Slurm hardware threads correspond to about 2 physical
cores, matching `EFC_JOBS=2` bootstrap workers; each RF model itself uses one
thread. Adjust account, QoS, resources, time, and concurrency before another
site/campaign. Scripts and scheduler logs land in the attempt directory via
`sbatch --output/--error` arguments, rather than unexpanded shell variables
inside `#SBATCH` directives. The example above is a **new full ABBY test
run**, not a command to rerun the accepted operational attempt. For a bounded
ABBY smoke, first create a separate two-row campaign as described above.
For a genuinely new full operational campaign, select a fresh
`$EFC_ROOT/operational/attemptN` and set `EFC_MODE=operational`; never reuse
the accepted ABBY `operational/attempt1` for this guide.

### Products and adapting to another site

Each attempt contains `source_inventory.json`, `result_index.json`, the
immutable `shared_reference.json`, `raw/{member_id}/lignin.nc` plus JSON
status, `normalized/{member_id}/lignin.nc` plus JSON status,
`working/{member_id}/` engine logs/provenance, `diagnostics/` tables/figures,
and optional `validation/`. The normalized NetCDF exposes float64
`lignin_mean_minmax(time, soil_layer)`, noleap daily time, source depths in cm,
and site/control/reference metadata for the unchanged exporter. Diagnostics
read saved normalized values rather than renormalizing a plotted window.

For another supported ensemble, supply its ELM `.cfg`, NEON static-input
directory, ordered member CSV/JSON with original IDs and run directories,
prediction dates, active-layer count, and reference ID in a new campaign JSON.
Use a fresh attempt and the same CLI/scripts. Optional old single-case
`--plot`/`--compare-scalars` retain their ten-layer display default and are
outside this generic ensemble diagnostic path. Historical ABBY production
counts, Slurm jobs, and audits are in
[`log/ABBY_PPE2_IMPLEMENTATION.md`](log/ABBY_PPE2_IMPLEMENTATION.md).

## 13. Current limitations

- Normalized-product reuse currently checks scalar arithmetic, core raw and
  reference identities, and layers, but does **not** fully revalidate saved
  time/calendar/member metadata or compare against the previous normalized
  completion checksum.
- Raw-product reuse does **not** fingerprint all static-input contents or the
  feature/prediction implementation identity. Reference construction also
  does not fully verify a common producer identity across cached members.

These checks were explicitly deferred. Reuse an attempt only while its
scientific inputs, model, implementation, and cached files are unchanged.
Use a fresh attempt when those change, and do not edit cached products in
place. The completed ABBY campaign has separate audit evidence in
[`log/ABBY_PPE2_IMPLEMENTATION.md`](log/ABBY_PPE2_IMPLEMENTATION.md);
that audit does not change these generic reuse
limitations.

## 14. Phase 06C3-B two-segment raw input (opt-in)

The optional `input_mode: "two_segment"` reads the accepted 06C3-A handoff.
Examples are `examples/06c3b_{ABBY,JERC,OSBS,SOAP}.json`. Each has only
`input_mode`, `site`, and `handoff_summary`; the versioned site contract supplies
the ordered inventory, original sample rows, two run directories, physical
windows, static inputs, calendar mapping, and planned joint reference ID.
The loader verifies the committed handoff summary, accepted 06C2 inventory
hash, site contract and CSV hashes, 1,024 ordered original IDs, six driver
paths per member, config, surface, and NEON CSV hashes. The ordinary one-run-dir
campaign format and CLI remain unchanged.

The physical reader uses float64 CF `time_bounds` to select hourly intervals;
it checks the native float32 interval-end times at their stored precision.
It aggregates 0205–0210 spinup and 2018–2024 historical hours separately to
complete daily means, then joins the daily arrays in memory. Synthetic
2012–2017 labels are computational dates, not model or observed weather years.
The first 365 days (physical 0205) supply only antecedent history. One inference
produces 4,380 noleap days, 2013–2024, on the first ten active layers. Raw
indices `[0:1825]` derive from physical 0206–0210; `[1825:4380]` derive from
physical 2018–2024. The accepted site contract records the exact model,
meteorological, and synthetic-year mapping.

The new interface supports aligned hourly, single-grid-cell, 15-level noleap
native products with the accepted `time: mean` units and original static
files. It rejects missing, shifted, masked, or nonfinite data. It does not
recover or fill incomplete input. This raw work package writes no reference,
normalized scalar, repeated forcing, or ELM input.

### Bounded preflight, pilot, raw production, and resume

Ask where runs and outputs go before running; the repository default is
`/pscratch/sd/t/tianyihu/efc-prediction`. Use a fresh isolated attempt under
`{root}/{site}/06c3b_combined/{test|operational}/attemptN`. For one original
member, with `SITE=ABBY` as an example:

```bash
EFC_REPO=/pscratch/sd/t/tianyihu/efc-model-refactor
EFC_PYTHON=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
SITE=ABBY
EFC_CAMPAIGN="$EFC_REPO/examples/06c3b_${SITE}.json"
EFC_ATTEMPT=/pscratch/sd/t/tianyihu/efc-prediction/$SITE/06c3b_combined/test/attempt1
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" inventory \
  --campaign "$EFC_CAMPAIGN" --attempt "$EFC_ATTEMPT" --members g00001
export EFC_REPO EFC_PYTHON EFC_CAMPAIGN EFC_ATTEMPT
export EFC_ACCOUNT=m4803 EFC_QOS=shared EFC_CONSTRAINT=cpu
export EFC_CPUS_PER_TASK=4 EFC_JOBS=2 EFC_MEM=12GB EFC_TIME=00:30:00
export EFC_ARRAY=0 EFC_MODE=test
bash "$EFC_REPO/slurm/submit_06c3b_raw.sh"
```

After pilot resource and numerical gates pass, set a **fresh operational**
attempt per site, `EFC_MODE=operational`, and `EFC_ARRAY=0-1023%N` with a
concurrency measured from pilots; submit with the same raw-only script. Array
ordinals are zero-based positions in the verified handoff CSV. The script
submits `EFC_COMMAND=raw` only. Scripts, scheduler logs, engine logs, raw
NetCDFs and completion JSON stay in the attempt. To retry failed/missing
members in an unchanged attempt, resubmit only their zero-based ordinals;
completed members skip only after identity, SHA-256 and actual raw schema
validation all pass. Changed inputs or code require a fresh attempt.

After all raw workers complete, validate the whole site and create its
raw-only index on a compute node (the check reads every raw NetCDF). Copy
`slurm/validate_06c3b_raw.slurm` into the attempt folder and submit it with
`EFC_REPO`, `EFC_PYTHON`, `EFC_CAMPAIGN`, and `EFC_ATTEMPT` exported. It runs
this exact CLI:

```bash
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" index-raw \
  --campaign "$EFC_CAMPAIGN" --attempt "$EFC_ATTEMPT"
```

This writes `raw_result_index.json` and `raw_result_summary.json`; it fails if
any original member is missing or invalid. Canonical products are
`raw/{member_id}/lignin.nc` and sibling `lignin.json` completion records.
The raw file has five float64 `lignin_{mean,median,sd,q025,q975}` arrays,
decoded CF noleap dates, source depths, phase slices and planned reference
metadata. It has no normalized variable or frozen reference checksum. The
old `slurm/submit_ensemble_example.sh` includes freeze/normalize jobs and must
not be used for this raw-only phase.

### GNU Parallel on one allocated CPU node

For many independent raw members, NERSC's [GNU Parallel guidance](https://docs.nersc.gov/jobs/workflow/gnuparallel/)
recommends grouping tasks inside a compute-node allocation. Use one immutable
text file of **zero-based inventory ordinals**, one integer per line, for each
site and attempt. Never let an array job and GNU Parallel own the same ordinal
at the same time: cancel only pending array tasks, allow running tasks to
finish, and verify the array has drained before launching an overlapping list.
The raw worker revalidates completed files and skips them only when their
completion identity, SHA-256, and decoded raw product all agree.

The following is a full-node, raw-only example. Adjust `EFC_PARALLEL_JOBS`
after a compute-node pilot; each member still uses two RF bootstrap workers.
The Slurm script, worker copy, task file, joblog, and scheduler logs live in
the same site attempt as its raw files. `regular` is the public QOS name on
Perlmutter. A partial-node request should use `shared` instead.

```bash
EFC_REPO=/pscratch/sd/t/tianyihu/efc-model-refactor
EFC_PYTHON=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
SITE=ABBY
EFC_CAMPAIGN="$EFC_REPO/examples/06c3b_${SITE}.json"
EFC_ATTEMPT=/pscratch/sd/t/tianyihu/efc-prediction/$SITE/06c3b_combined/operational/attempt1
EFC_TASK_FILE="$EFC_ATTEMPT/parallel_ordinals.txt"
EFC_JOBLOG="$EFC_ATTEMPT/parallel_joblog.tsv"
EFC_PARALLEL_JOBS=64
EFC_JOBS=2
EFC_COMMAND=raw
seq 0 1023 > "$EFC_TASK_FILE"  # only after no other worker owns these ordinals
cp "$EFC_REPO/slurm/parallel_06c3b_raw.slurm" \
   "$EFC_REPO/slurm/parallel_06c3b_worker.sh" "$EFC_ATTEMPT/"
chmod +x "$EFC_ATTEMPT/parallel_06c3b_raw.slurm" \
         "$EFC_ATTEMPT/parallel_06c3b_worker.sh"
export EFC_REPO EFC_PYTHON EFC_CAMPAIGN EFC_ATTEMPT EFC_TASK_FILE
export EFC_JOBLOG EFC_PARALLEL_JOBS EFC_JOBS EFC_COMMAND
sbatch --account=m4803 --qos=regular --constraint=cpu --nodes=1 \
  --ntasks=1 --cpus-per-task=256 --mem=0 --time=04:00:00 \
  --job-name=efc06c3b_raw_parallel \
  --output="$EFC_ATTEMPT/parallel_%j.out" \
  --error="$EFC_ATTEMPT/parallel_%j.err" \
  --export=ALL,EFC_REPO,EFC_PYTHON,EFC_CAMPAIGN,EFC_ATTEMPT,EFC_TASK_FILE,EFC_JOBLOG,EFC_PARALLEL_JOBS,EFC_JOBS,EFC_COMMAND \
  "$EFC_ATTEMPT/parallel_06c3b_raw.slurm"
```

GNU Parallel's joblog records every ordinal and exit code. A failed job has a
nonzero exit status; `--resume-failed` retries failed or unfinished rows only
when rerun with the same task file, command, and joblog, with no concurrent
writer to that joblog. Alternatively, create a new immutable list of missing
ordinals after verifying all prior workers have stopped. Then run `index-raw`
to independently validate the complete population. This workflow writes no
reference or normalized product.

## 15. Reviewed combined raw input for a later consumer

`audit_accepted_raw.py` verifies the completed 06C3-B raw population without
reusing the current checkout's raw-production identity. Its required inputs
are the two-segment campaign JSON (and its accepted 06C3-A site handoff), the
committed `log/06C3B_RAW_SUMMARY.json`, and that site's accepted
`raw_result_index.json`. It compares the closeout to the committed review
revision `223d6f1`, the raw implementation hashes to producer `e05aca3`,
all four ordered site indexes and summaries to their accepted checksums,
and each selected raw NetCDF and sibling completion record to the original
producer and physical/calendar schema. A full site audit selects `all`.
The audit never writes to a raw attempt and does not run inference.

Run this on a compute node in a fresh site-scoped normalization `test/attemptN`
or `operational/attemptN`; `slurm/audit_accepted_raw.slurm` is an example
worker to copy into that attempt. For a bounded ABBY smoke:

```bash
EFC_REPO=/pscratch/sd/t/tianyihu/efc-model-refactor
EFC_PYTHON=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
EFC_ATTEMPT=/pscratch/sd/t/tianyihu/efc-prediction/ABBY/06c3b_joint_normalization/test/attempt1
"$EFC_PYTHON" "$EFC_REPO/audit_accepted_raw.py" \
  --campaign "$EFC_REPO/examples/06c3b_ABBY.json" \
  --accepted-raw-summary "$EFC_REPO/log/06C3B_RAW_SUMMARY.json" \
  --raw-index /pscratch/sd/t/tianyihu/efc-prediction/ABBY/06c3b_combined/operational/attempt1/raw_result_index.json \
  --attempt "$EFC_ATTEMPT" --members g00001
```

Use a fresh attempt for a new audit: the output is
`accepted_raw_audit.json`. Active `raw` and `index-raw` commands continue to
check their own attempt against the executing code; this read-only consumer
does not loosen those checks or repair accepted raw records.

## 16. Joint normalization of reviewed two-segment raw lignin

The explicit `freeze-combined`, `normalize-combined`, `index-combined`, and
`diagnostics-combined` commands consume the accepted raw summary/index and
06C3-A handoff. They do not call the RF predictor. The old historical-only
`freeze`, `normalize`, `index`, and `diagnostics` commands retain their old
behavior. Combined commands reject an output attempt inside the repository
or accepted raw attempt.

Use a new site-scoped attempt under
`/pscratch/sd/t/tianyihu/efc-prediction/$SITE/06c3b_joint_normalization/{test|operational}/attemptN`.
Copy `slurm/joint_normalization.slurm` into that attempt; its `EFC_COMMAND`
values are `pilot`, `production`, `freeze`, `normalize`, `index`, and
`diagnostics`. `production` runs the four normalization stages sequentially
inside one compute-node job and stops at the first failed stage.
Submit from a Perlmutter CPU allocation or with `sbatch`, keeping the exact
script and scheduler logs in the attempt. The commands below show the
underlying CLI for ABBY; repeat with each site's own campaign and raw index.

The measured ABBY pilot completed in 2:08 with 3.6 GB peak batch RSS. This
shared-QOS submission requests 2 CPUs, 8 GB and 90 minutes for one site;
run it separately for ABBY, JERC, OSBS and SOAP after verifying each complete
raw audit. The `production` command performs reference freeze, all-member
normalization, independent index validation and diagnostics in that order.

```bash
EFC_REPO=/pscratch/sd/t/tianyihu/efc-model-refactor
EFC_PYTHON=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
SITE=ABBY
EFC_ATTEMPT=/pscratch/sd/t/tianyihu/efc-prediction/$SITE/06c3b_joint_normalization/operational/attempt1
EFC_CAMPAIGN="$EFC_REPO/examples/06c3b_${SITE}.json"
EFC_ACCEPTED_RAW_SUMMARY="$EFC_REPO/log/06C3B_RAW_SUMMARY.json"
EFC_RAW_INDEX=/pscratch/sd/t/tianyihu/efc-prediction/$SITE/06c3b_combined/operational/attempt1/raw_result_index.json
EFC_COMMAND=production
test ! -e "$EFC_ATTEMPT"  # use the next free attempt number
mkdir -p "$EFC_ATTEMPT"
cp "$EFC_REPO/slurm/joint_normalization.slurm" "$EFC_ATTEMPT/"
export EFC_REPO EFC_PYTHON EFC_CAMPAIGN EFC_ACCEPTED_RAW_SUMMARY
export EFC_RAW_INDEX EFC_ATTEMPT EFC_COMMAND
sbatch --account=m4803 --constraint=cpu --qos=shared --nodes=1 \
  --ntasks=1 --cpus-per-task=2 --mem=8G --time=01:30:00 \
  --job-name="norm_${SITE}_joint" \
  --output="$EFC_ATTEMPT/production_%j.out" \
  --error="$EFC_ATTEMPT/production_%j.err" \
  --export=ALL,EFC_REPO,EFC_PYTHON,EFC_CAMPAIGN,EFC_ACCEPTED_RAW_SUMMARY,EFC_RAW_INDEX,EFC_ATTEMPT,EFC_COMMAND \
  "$EFC_ATTEMPT/joint_normalization.slurm"
```

```bash
EFC_REPO=/pscratch/sd/t/tianyihu/efc-model-refactor
EFC_PYTHON=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
SITE=ABBY
EFC_ATTEMPT=/pscratch/sd/t/tianyihu/efc-prediction/$SITE/06c3b_joint_normalization/operational/attempt1
EFC_CAMPAIGN="$EFC_REPO/examples/06c3b_${SITE}.json"
EFC_ACCEPTED_RAW_SUMMARY="$EFC_REPO/log/06C3B_RAW_SUMMARY.json"
EFC_RAW_INDEX=/pscratch/sd/t/tianyihu/efc-prediction/$SITE/06c3b_combined/operational/attempt1/raw_result_index.json
mkdir -p "$EFC_ATTEMPT"  # use the next unused attempt number
cp "$EFC_REPO/slurm/joint_normalization.slurm" "$EFC_ATTEMPT/"
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" freeze-combined \
  --campaign "$EFC_CAMPAIGN" --accepted-raw-summary "$EFC_ACCEPTED_RAW_SUMMARY" \
  --raw-index "$EFC_RAW_INDEX" --attempt "$EFC_ATTEMPT"
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" normalize-combined \
  --campaign "$EFC_CAMPAIGN" --accepted-raw-summary "$EFC_ACCEPTED_RAW_SUMMARY" \
  --raw-index "$EFC_RAW_INDEX" --attempt "$EFC_ATTEMPT" --members all
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" index-combined \
  --campaign "$EFC_CAMPAIGN" --accepted-raw-summary "$EFC_ACCEPTED_RAW_SUMMARY" \
  --raw-index "$EFC_RAW_INDEX" --attempt "$EFC_ATTEMPT"
"$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" diagnostics-combined \
  --campaign "$EFC_CAMPAIGN" --accepted-raw-summary "$EFC_ACCEPTED_RAW_SUMMARY" \
  --raw-index "$EFC_RAW_INDEX" --attempt "$EFC_ATTEMPT"
```

The freeze reads and validates the **complete 1,024-member site population**
before atomically publishing `shared_reference.json`. Its ten strictly
positive float64 ranges use each raw `lignin_mean` day across both phases.
`normalize-combined` writes `normalized/{member_id}/lignin.nc` and a sibling
completion record. `--members g00001,g00513` or zero-based `--member-index`
selects bounded pilot/recovery members; only `all` is allowed for the freeze,
independent complete index, or diagnostics. The complete index reopens every
raw and normalized file, validates exact arithmetic, CF noleap dates,
geometry, identities and SHA-256, then checks that each site/layer attains
exact 0 and 1. It writes `result_index.json` and `normalization_summary.json`.
The diagnostics command uses those saved products and writes detailed
phase/layer/member/boundary tables and representative curves under
`diagnostics/`.

A completed member can be reused only when its unchanged raw/reference/code
identity, completion checksum, decoded schema and elementwise arithmetic all
pass. A failed member with no published NetCDF can be retried after checking
its failure log and unchanged identity. A changed or corrupt published file,
completion, or reference requires an isolated new attempt and review; never
edit the accepted raw attempt or overwrite a differing frozen reference.
Normalization uses the combined 2013–2024 predictor axis: the 2013–2017
labels are synthetic dates for native spinup years 0206–0210, and 2018–2024
are actual historical model dates. The normalized file remains combined;
its `[0:1825]` and `[1825:4380]` slices are for a later campaign work
package. No 50-year repetition or ELM forcing file is made here.

See the [joint-normalization closeout](log/06C3B_JOINT_NORMALIZATION_CLOSEOUT.md)
and its [machine summary](log/06C3B_JOINT_NORMALIZATION_SUMMARY.json)
for actual reference/index checksums, job IDs, diagnostics and the campaign
handoff contract.
