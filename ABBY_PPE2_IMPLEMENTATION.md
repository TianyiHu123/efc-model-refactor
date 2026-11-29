# ABBY PPE2 upstream EFC preparation

## Source and decisions

The supplied ABBY transient configuration is
`/pscratch/sd/t/tianyihu/E3SM_out/SOIL_project/NEON_ppe2_vertc/ABBY/config/ABBY_ppe2_vertc.cfg`.
The declared population is g00001 through g01024 under its
`UQ/ABBY_ppe2_vertc_I20TRCNPRDCTCBC/` tree. The completed external C/N
preprocessing assigns g00001 to Sobol row 1; no parameter design was made
here. The dedicated output root is
`/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ppe2_lignin_ensemble/`.

The source inventory at `operational/attempt1/source_inventory.json` checked
all 1,024 sets of H2OSOI, TSOI, and NPP per-variable files. Every set was
present, with noleap time origin 2018-01-01, 61,320 hourly records ending
2024-12-31, expected units (mm3/mm3, K, gC/m^2/s), and matching ordered
15-node `levgrnd` coordinates in meters. The first ten nodes are selected
without interpolation (0.71006352 through 286.46070957 cm). The 2018 source
year supplies the 365-day feature window; raw output dates are 2019-01-01
through 2024-12-31, 2,190 noleap days.

The predictor still uses the fixed 500 saved bootstrap models for lignin. The
single-case CLI default remains all outcomes. This campaign selects Lignin
alone and ten active layers, retaining the original Stage-1 calculations.
Joblib threads run across bootstrap models, with each loaded RandomForest
estimator set to one thread. Production does not retain bootstrap arrays,
feature tables, CSV copies, or figures. The raw pass validates member, dates,
layers, depths, and finite output before atomic publication. Per-member JSON
records carry source/config/model identities and completion state.

The reference pass requires all 1,024 validated raw files. It stores per-layer
extrema of raw `lignin_mean`, their member/date locations, the full raw SHA-256
inventory, model manifest identity, dates, noleap calendar, and depths. It
refuses to overwrite an existing reference. Pass 2 reads only raw products
and the frozen reference; values outside the reference or invalid bounds fail.
Each normalized file stores the reference ID and SHA-256 and exports the saved
`lignin_mean_minmax(time, soil_layer)` scalar.

## Validation and production status

Two bounded member smokes completed in `test/attempt1`: g00001 took 2m56s,
peak RSS 2.13 GB; g00002 took 3m00s, peak RSS 2.11 GB (two Joblib workers).
Both raw products had 2,190 dates and ten layers; their member identities and
file hashes differed. A two-member smoke reference produced a noleap normalized
file whose values exactly matched direct arithmetic (maximum error 0).
The unchanged exporter at E3SM_Soil_EFC revision
`94418dec5fddb767749c3b352190fd0836629deb` accepted that smoke file;
its exported values and depths matched bit for bit, with identical 2,190
noleap dates. This was a compatibility check only, not a production export.
Three focused normalization/outcome-selection tests pass. Importing production modules
does not import Matplotlib. The two-member smoke reference is diagnostic only
and cannot be used as the declared production reference.

## Production closeout

Operational `attempt1` completed the full declared population. Slurm raw
array `62220005`, reference job `62220012`, normalized array `62220015`, and
postprocess job `62220107` all finished with exit code 0 (2,050 completed
task/job records). The result index records **1,024 completed raw and 1,024
completed normalized members**, with no failures. The reference was frozen
after the raw array succeeded, never from a subset. Its ID is
`ABBY-ppe2-1024-2019-2024-lignin-v1` and SHA-256 is
`5826fff87e87956ee842a0bebbfbeb6e9344bfb7e4d47d9f919ef95e5524341e`.

An independent audit reopened every product. All 1,024 raw SHA-256 hashes
equal the frozen reference inventory, all normalized hashes equal their result
records, identities and source paths match the original IDs, and every saved
scalar equals `(raw_lignin_mean - lower)/(upper - lower)` **exactly**. All
normalized values are finite and within [0,1], with no clipping. Recomputed
per-layer extrema over all raw members match the frozen bounds exactly. All
files have the 2,190-day noleap dates and ordered ten-layer depth metadata.

`diagnostics/layer_bounds.csv` records the extrema and member/date locations;
`member_layer_summary.csv` has 10,240 member-layer means, ranges, range ratios,
and scalar ranges. Median member-range/common-range ratio is 0.767; the 5th
and 95th percentiles are 0.266 and 0.921. Median normalized member-layer
mean is 0.284 (5th and 95th percentiles 0.107 and 0.398). Thus some series
are compressed, and deeper layers 8–10 have lower median normalized means
(0.143, 0.182, 0.109). Only 21 of 10,240 member-layer range ratios fall
below 0.1, so the evidence does not show compression of most member ranges
by a few extreme members. The reference was
not changed. `summary.png` and `representative_modes.png` provide compact
distribution and three-member shared-vs-member-wise comparisons.

An optional direct real-model all-outcome equivalence check was terminated
before writing data on the login node. A Slurm retry was canceled while still
pending for priority after the deterministic outcome-selection test passed;
the complete production raw products and reference audit are unaffected.

The unchanged exporter accepted production normalized g00001 and wrote its
validation-only forcing under `validation/`. Exported values, depths, and all
2,190 dates match the normalized source exactly. Production export for all
members and OLMT runs remain the responsibility of the joined Phase 06C.

The subsequent joined Phase 06C owns full exporter and OLMT ensemble runs.
