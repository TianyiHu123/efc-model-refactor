# Phase 06C3-B raw combined lignin preparation

**Status (2026-12-05): technical acceptance met, 4,096/4,096 validated;
owner review pending.** No joint
reference, normalized scalar, forcing export, or ELM run belongs to this work
package.

## Input and producer identity

- Upstream starting revision: `9f3cf388905c12d136365d5afb032060e680cd4a`;
  starting worktree clean. Implementation commit:
  `e05aca349428582e3016a314726a9c0dc882a5a3` (local only, not pushed).
- Accepted 06C2 completion summary SHA-256:
  `b04e2dfb57cdeb2f5654aec39409a2d0f57647be59e7dedb9f4b6c79ca4e6a77`.
  Scratch and committed 06C3-A summaries are byte-identical; SHA-256
  `6bc84263e539284af605f363ab1b184bae80acbbff5346113c1f296c5bb84c8f`.
- Four versioned site contracts and ordered CSVs validate as 1,024 original
  `g00001`–`g01024` members each. The accepted native inventory hashes are
  ABBY `7ab55f88dc4ed9179254e1200f12293f24c70ea6e70445c698b33ac329af84b7`,
  JERC `f61ab8d5eb4c6af42e99e6c91d1cd977a1d8b4318d081edf2ce58fd210048fe6`,
  OSBS `4a9c6ac49e7ea29962573343fb278f9b9ac9c24785ab6fb6eb86224dfdb2056c`,
  SOAP `e7f21aad8d9be946c574de46e237a1e04492066a756fcf5a8cdbb5a114088a38`.
  The loader verifies site/static/config identities and all six driver paths
  against these committed native audits; all four representative physical-axis
  preflights passed. Each site used its contract's own static inputs, including
  SOAP's distinct native baseline identity.
- Frozen model manifest SHA-256:
  `9e44044603d7491f38d5aff2788d77c234f60af42d062f6228c392e492d4db5c`.
  Lignin 500-bootstrap bundle SHA-256:
  `e154c6e07fd9b4184269dfc61b590e22cf7f98a572af0710a9bd919721024df3`,
  matching its manifest. No model fitting was done.
- Interpreter: `/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python`.
  Actual pilot runtime: Python 3.11.16, NumPy 1.26.4, pandas 2.3.3,
  xarray 2026.7.0, scikit-learn 1.9.0, joblib 1.5.3; each completion record
  stores these versions and its producer Git HEAD.
  Input and output root: Perlmutter and
  `/pscratch/sd/t/tianyihu/efc-prediction`, confirmed by the owner.

## Implementation and technical checks

The opt-in campaign mode reads native float32 interval-end timestamps and
float64 physical bounds, checks the full hourly noleap grid, selects the
0205–0210 and 2018–2024 source windows, aggregates 24 hours per day in
float64, and joins daily arrays in execution order. It uses the existing
feature/static-property and lignin RF implementation. The 0205 year is one
365-day warmup; the raw output is 4,380 decoded CF noleap days on ten active
source layers with five unnormalized summary statistics. The combined mode
is raw-only, with strict completion identity and a whole-site raw index. The
historical-only mode remains available.

Scheduler-free suite: **14/14 passed** with the accepted interpreter. Tests
cover legacy CLI and stub campaign, early-year physical bounds, missing/bad
metadata and payloads, source identity/hash rejection, noleap dates and
antecedent windows, calendar-label independence of selected features, raw CF
round-trip, completion reuse/rejection, and raw-only index. Slurm scripts pass
`bash -n`; `git diff --check` passes. The fresh current-code bounded ABBY
historical rerun, job `62601004`, completed 0:0 in 3:39 with 2,756,568 KB
peak batch RSS. Its January 2020 five raw statistics and accepted-reference
normalized values match the read-only accepted fixture exactly (maximum
absolute difference zero for all).

## Pilot and regression state

An initial ABBY/JERC one-member pilot completed on shared QOS, 4 requested
CPUs, 12 GB, 2 bootstrap workers: jobs `62600250` and `62600477`, elapsed
5:25 and 5:30, batch peak RSS 2,647,992 KB and 2,680,616 KB. ABBY raw was
1,806,277 bytes, 4,380×10, and passed strict decoded-date/statistic validation.
Those pilots preceded correction of daily aggregation from native float32 to
the established float64 precision. Their products remain isolated in
`test/attempt1` and are not a production gate or reusable producer population.
The initially queued OSBS/SOAP jobs `62600481`/`62600480` were canceled before
running for the same reason; the superseded ABBY regression job `62600832`
was canceled before running.

Corrected final four-site pilots completed 0:0 in each site's
`06c3b_combined/test/attempt2`. They used shared QOS, 4 requested CPUs,
12 GB, two bootstrap workers, and 30 minutes. Each produced a 1,806,277-byte
raw NetCDF that independently passed the decoded-date, statistic, checksum,
source and completion-identity validator. Each completion record names the
producer commit above. No reference or normalized product was created.

| Site | Job | Slurm elapsed | Peak batch RSS | Input s | Static+feature s | RF s | Raw SHA-256 |
|---|---:|---:|---:|---:|---:|---:|---|
| ABBY | 62601086 | 5:40 | 2,803,140 KB | 5.96 | 140.43 | 98.19 | `c35dc4686bdf9e0b37ceb198574bbb90022b2572597c828c0c8ff3a95b97f372` |
| JERC | 62601085 | 5:23 | 2,687,684 KB | 6.92 | 141.11 | 99.45 | `9e110a8dea0a40d02f24c871bedfa4c364b57342cf228f0d4ab9b1b9824c10bd` |
| OSBS | 62601083 | 6:03 | 2,719,088 KB | 4.73 | 148.78 | 105.08 | `81defbd4c1b9400b2c10f3c04a553888e130fda6355f9d9f2eb06b710277f0a4` |
| SOAP | 62601084 | 5:28 | 2,942,416 KB | 5.81 | 137.74 | 101.70 | `91188d8ed7b150febb4dd36d4fbd68442cdc11e35e8bb4b0894cb845d0a3de81` |

These engine phase times are measured inside `run_efc.py`; Slurm elapsed
includes worker setup, model/static identity checks and raw validation. The
ABBY independent six-year spinup and seven-year historical RF comparison,
job `62601090`, completed 0:0 in 8:56 with 2,707,172 KB peak batch RSS.
The declared comparison tolerance was `1e-12` absolute; actual maximum
absolute and relative differences were **zero** for all five trained
features and all five raw summary statistics in both overlapping slices.
The independent spinup inference covered 1,825 predictions; independent
historical inference covered 2,190 predictions for 2019–2024. The combined
product covered all 4,380 days, including 2018. Its first two historical
antecedent windows were 2017-01-01..2017-12-31 and
2017-01-02..2018-01-01; 2019-01-01 used 2018-01-01..2018-12-31.
`test/attempt2/regression.json` has the exact per-feature/statistic metrics.
The first historical `lignin_mean` differs from the last spinup day in all
ten layers (maximum absolute adjacent-day difference
`0.0009121632984147678`), consistent with its independent 2018 inference
using the spinup antecedent window.
The scripts and logs live in their attempt folders.

## Production and acceptance

Four ordered 1,024-member raw-only arrays
were submitted after all technical gates passed. Each uses a fresh
`{site}/06c3b_combined/operational/attempt1` under the agreed output root,
`shared` QOS, account `m4803`, CPU constraint, 4 requested CPUs,
8 GB, 25-minute walltime, two across-bootstrap workers, and zero-based
`0-1023%16` array throttling. Job IDs: ABBY `62602710`, JERC `62602708`,
OSBS `62602706`, SOAP `62602707`. Only `EFC_COMMAND=raw` was submitted; no
reference/normalization dependency jobs exist. At most 64 member tasks run
concurrently across four arrays. The estimated raw payload from pilot size
is 7.40 GB decimal across 4,096 members, well inside measured scratch quota.

The initial shared-QOS array throughput was low. NERSC's [GNU Parallel
guidance](https://docs.nersc.gov/jobs/workflow/gnuparallel/) recommends packing
independent tasks into a CPU-node allocation and notes that only a small
number of user jobs accrue priority at once. A separate 16-member ABBY
technical pilot used GNU Parallel on one full CPU node (`debug` QOS, job
`62604961`, 256 allocated Slurm CPUs, 16 simultaneous raw workers, two RF
bootstrap workers each). It completed 0:0 in 4:30; all 16 task exits were
zero (individual runtimes 242.5–256.0 s), group step peak RSS was 38,050,800
KB, and total CPU time was 1:09:41. All 16 raw products independently passed
completion-identity, SHA-256, decoded CF noleap, layer and five-statistic
validation. The pilot wrote into the unchanged ABBY operational attempt with
the same committed Python producer. The first `regular_0` trial submission
was rejected by site policy; the public `regular` QOS name is accepted.

After that gate, pending array tasks were canceled with the Slurm `PENDING`
state filter, leaving existing products intact. All four arrays were observed
drained before creating the GNU worklists. The 30 existing raw files
(ABBY 18, JERC/OSBS/SOAP 4 each) were independently validated against
completion identity, checksum and raw schema. Immutable site lists contain
only the remaining ordinals: ABBY 1,006; each other site 1,020. Their SHA-256
digests are ABBY
`cde26bc908b34322f88d403264ced0e20a8da80e59239cb542dbed097cd888f9`
and JERC/OSBS/SOAP
`b99966de29a7678c06d7154ea4a24552080e0882436688d06fb8f1dd237dc9ee`.
Four raw-only `regular` full CPU-node jobs, each with 64 simultaneous GNU
workers, two RF bootstrap workers per member, 256 allocated Slurm CPUs,
full-node memory, and four-hour walltime, were submitted: ABBY `62605319`,
JERC `62605321`, OSBS `62605326`, SOAP `62605328`. All were pending at the
first check. Their per-site scripts, worklists, joblogs, worker logs and
scheduler logs are in the same operational attempts as the raw files.
At the 2026-12-04 13:44 UTC check, all four full-node jobs remained pending
for scheduler priority; no new raw products existed. A Slurm `--test-only`
probe for a two-hour full-node `regular` or `preempt` job estimated a
2026-12-06 start, while a 32-CPU `shared` request estimated much later.
These estimates are scheduler projections, not reservations or failures;
the existing four-hour regular jobs remain queued unchanged.
Four shared-QOS raw-only index jobs have `afterany` dependencies on those
production jobs (ABBY `62605380`, JERC `62605382`, OSBS `62605383`, SOAP
`62605384`). Each checks every member's completion identity, checksum and
actual NetCDF schema, writes an index and summary even when incomplete, and
exits nonzero if any member fails. They do not freeze or normalize.

All four GNU Parallel jobs and all four raw-only index jobs completed with
Slurm exit `0:0`. The GNU joblogs contain exactly their immutable remaining
ordinal sets, without duplicates, and every task has exit value and signal
zero. The raw-only index command independently opened **every** product,
validated its decoded CF noleap calendar, ordered ten source depths and five
finite summary statistics, and recomputed its SHA-256 and completion identity.
All four indexes contain the original `g00001`–`g01024` order with sample
rows 1–1,024; each reports 1,024 completed and zero failed. A separate
metadata audit verified the index digests, original row order, product paths,
all 4,096 completion-record producer revisions, joblog task sets, and
absence of normalized/reference outputs. Direct NetCDF checks of first and
last members in each site confirmed five float64 arrays `(4380,10)`, daily
2013-01-01 through 2024-12-31 noleap dates, layer IDs 1–10, and identical
source-consistent depth geometry within each site. The full validator checked
those same schema and geometry conditions for every member. The ten active
depths are 0.7100635208, 2.7924999595, 6.2258575112, 11.8865065277,
21.2193399668, 36.6065800190, 61.9758486748, 103.8027048111,
172.7635264397, and 286.4607095718 cm.

| Site | GNU job / elapsed / step peak RSS | Index job | Raw files | Raw bytes | Raw index SHA-256 |
|---|---|---:|---:|---:|---|
| ABBY | `62605319` / 1:08:16 / 165,120,420 KB | `62605380` | 1,024 | 1,849,627,648 | `d8ddb57d04453df4502f05031007c40c8ff64f94b615f0409e1adafdffa7a39a` |
| JERC | `62605321` / 1:08:13 / 165,042,652 KB | `62605382` | 1,024 | 1,849,627,648 | `7f2be598ee5075153e112381cbd4e70a0861157065402b3de396f85b0e83b341` |
| OSBS | `62605326` / 1:07:17 / 177,296,208 KB | `62605383` | 1,024 | 1,849,627,648 | `c71d0862607c5d65adaece727ee16f2e5c2543ca717d8cc010b50205a290eb1b` |
| SOAP | `62605328` / 1:07:30 / 176,987,972 KB | `62605384` | 1,024 | 1,849,627,648 | `8ef8b187a25f6a1ea1b5eb54195a5ebbc37c204037ef362a857c72943e3452a1` |

Each site index and summary live in its
`/pscratch/sd/t/tianyihu/efc-prediction/{site}/06c3b_combined/operational/attempt1`.
The four raw NetCDF populations occupy **7,398,510,592 bytes** in total.
They cover **179,404,800 layer-days**: 74,752,000 spinup and 104,652,800
historical. Their phase slices are exactly `[0:1825]` and `[1825:4380]`.
The following are observed `lignin_mean` ranges for review, not normalization
extrema or a frozen reference:

| Site | Spinup min–max | Historical min–max |
|---|---:|---:|
| ABBY | 0.000664504871–0.003420411221 | 0.000664648042–0.003420411221 |
| JERC | 0.000675979406–0.003352361909 | 0.000671514445–0.003352361909 |
| OSBS | 0.000694334951–0.003577115285 | 0.000694246934–0.003577115285 |
| SOAP | 0.000658688209–0.003397021563 | 0.000658882199–0.003397557475 |

The exact extrema members, dates, layers and all 4,096 product checksums are
in the attempt-local summaries and raw result indexes. No raw value was
clipped or transformed. No normalized directory or frozen joint reference
exists in these attempts. The accepted campaign handoff and Git worktree
remain unchanged at commit `65e0321b1db4b12f56a8d74813bb72207ad6aaae`;
the scratch and committed handoff summaries still have the same SHA-256.
The only operational deviation was migrating pending shared-array tasks to
full-node GNU Parallel after a validated technical pilot. There are **zero
unresolved member failures**. The raw populations are ready for owner review;
joint-reference freezing and normalization require separate authorization.
