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
Focused normalization arithmetic tests pass. Importing production modules
does not import Matplotlib. The two-member smoke reference is diagnostic only
and cannot be used as the declared production reference.

Operational attempt1 has a coordinator-owned source inventory and initial
result index. Slurm raw array `62220005` is limited to 16 concurrent member
tasks; reference job `62220012` depends on all raw tasks succeeding; normalized
array `62220015` depends on reference success. Each task has two Joblib
workers, 3 GB memory, and a 30-minute limit. A postprocess dependency will
update the index, diagnostics, and one exporter check after normalization.
The postprocess job is `62220107`. At the 2026-11-29 11:01 UTC checkpoint,
raw tasks 1 and 2 had completed successfully; the other 1,022 remained
queued by Slurm. The reference and normalization products are therefore
still pending. No subset reference has been frozen.

The subsequent joined Phase 06C owns full exporter and OLMT ensemble runs.
