# Phase 06C3-B four-site joint lignin normalization

**Status (2026-12-05): technical acceptance met, 4,096/4,096 validated;
ready for owner review and the separate campaign 06C3-C work package.**

## Authority and scope

The reviewed raw producer is `e05aca349428582e3016a314726a9c0dc882a5a3`.
This normalization work began from clean `main` at
`223d6f195a7036e4038d829c32858010a651ea6f`. The separate accepted-raw
producer identity correction is local commit
`5f55cf627bed334e74550ee1e6664b59a2d3dac6`; it leaves active raw
production checks strict. Runtime normalization will record its actual base
revision and executed implementation file SHA-256s. The final code commit
will be reported in the session closeout, not retroactively claimed as a
runtime HEAD.

The owner approved Perlmutter CPU execution, the
`/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python`
interpreter and `/pscratch/sd/t/tianyihu/efc-prediction` output root. The
campaign, native simulations, model bundle and accepted raw attempts are
read-only. This work package uses only the accepted raw `lignin_mean` for
one per-site/per-layer joint min–max across all 1,024 original members and
4,380 combined predictor days. No RF, ELM, 50-year repetition or forcing
export is run.

The accepted raw closeout summary SHA-256 is
`c4c6a12e25e8f1bed435489ea06ae27ea6b12ad28477202627bb285b3f70fdad`;
the 06C3-A handoff summary is
`6bc84263e539284af605f363ab1b184bae80acbbff5346113c1f296c5bb84c8f`;
the accepted 06C2 completion summary is
`b04e2dfb57cdeb2f5654aec39409a2d0f57647be59e7dedb9f4b6c79ca4e6a77`.
The frozen model manifest and lignin bundle SHA-256s are respectively
`9e44044603d7491f38d5aff2788d77c234f60af42d062f6228c392e492d4db5c`
and `e154c6e07fd9b4184269dfc61b590e22cf7f98a572af0710a9bd919721024df3`.
The [compact four-site machine summary](06C3B_JOINT_NORMALIZATION_SUMMARY.json)
has SHA-256 `943576ada874fa5b3434fa0ac6412ce803f18e8e6a1bc25bad86f7a126f85030`;
it carries all 40 exact bounds/extrema, site paths/checksums, resource and
diagnostic evidence. Complete per-member indexes remain in scratch.

## Accepted raw gate

Four separate shared-QOS, 2-CPU, 8-GB, 30-minute-limit read-only audit jobs
completed `0:0`: ABBY `62672704` in 1:09 (1,609,904 KB peak batch RSS),
JERC `62672705` in 1:26 (4,498,044 KB), OSBS `62672706` in 1:29
(3,616,868 KB), and SOAP `62672707` in 1:19 (4,337,540 KB). Each opened
and validated all **1,024/1,024** accepted raw NetCDFs and sibling completion
records, with zero failures. The ordered raw-index SHA-256s matched the
reviewed closeout: ABBY
`d8ddb57d04453df4502f05031007c40c8ff64f94b615f0409e1adafdffa7a39a`,
JERC `7f2be598ee5075153e112381cbd4e70a0861157065402b3de396f85b0e83b341`,
OSBS `c71d0862607c5d65adaece727ee16f2e5c2543ca717d8cc010b50205a290eb1b`,
SOAP `8ef8b187a25f6a1ea1b5eb54195a5ebbc37c204037ef362a857c72943e3452a1`.

The complete audit JSONs, SHA-256 digests and scheduler logs are in the
site-scoped `06c3b_joint_normalization/test/attemptN` scratch folders:
ABBY `attempt2` (audit SHA-256
`51da79de4ca48c9c32c24ad3cecd17daf1b546fdc4b642d31369316e863dfe85`),
JERC `attempt1` (`1289190c7cfbe3557f564c5150879dff040ba579e29f27fb31ca8712f62f7918`),
OSBS `attempt1` (`c091d4a115e3a04d01110b2adb90e980e7093bbef3bc677c71e896fa6f6139be`),
and SOAP `attempt1` (`3443760ba8c26d947ee6c007eb3e258a492f64f6be7255047f4fe02d76bfc4fc`).
The audit compares the raw summary to its committed `223d6f1` bytes, source
handoff/config/static/model identities and producer implementation hashes
to the reviewed `e05aca3` files. It does not replace any producer metadata.

## Normalization contract and independent validation

For each site and ordered source layer, the frozen lower and upper bounds
are the extrema of accepted raw `lignin_mean` over every original member and
all 4,380 predictor days. The sole normalized variable is float64
`lignin_mean_minmax=(lignin_mean-lower)/(upper-lower)`, with no clipping or
phase/member-specific rescaling. The other four raw bootstrap statistics
remain in their immutable raw files. The reference records every member's
raw SHA-256, deterministic extrema member/date/source-model/met-year,
source handoff and model digests, and the distinct producer and consumer
identities. An existing differing reference is refused.

The 365-day 0205 spinup input is antecedent history only. The reference and
combined normalized products span decoded CF noleap predictor dates
2013-01-01–2024-12-31. `time[0:1825]` is synthetic-dated native spinup
0206–0210; `time[1825:4380]` is actual historical 2018–2024. The 0210
native final spinup year supplies the antecedent history to the first
historical prediction day. These are disjoint, exhaustive slices; no
0205 value enters extrema. One combined normalized file per original member
is the canonical downstream input.

The independent `index-combined` process reopens every accepted raw product
and normalized product, checks all five raw statistics and producer
completions, exact decoded noleap dates/layer geometry and normalized
metadata, compares all 43,800 scalar cells per member to fresh float64
arithmetic, verifies normalized completion SHA-256 and reference checksum,
rescans raw means to independently match every bound and extrema location,
and requires that every layer attain exact normalized 0 and 1 over the full
site population. A complete result index is published only after these
checks pass. The diagnostics then read only saved products and the validated
index, compute phase-specific and member-level distributions, and measure
the five-year wrap and spinup-to-historical day jumps without smoothing.

## Tests, pilot and production

The scheduler-free suite currently passes **30/30** tests with the approved
interpreter. It includes the historical-only campaign/normalization fixture,
accepted-raw producer identity and complete-population checks, known joint
bounds, exact float64 arithmetic, deterministic equal-extremum handling,
decoded CF noleap dates through synthetic leap years, phase/source metadata,
corrupt file/checksum rejection, safe missing-member recovery and saved-product
diagnostics. `bash -n` on the Slurm worker and `git diff --check` pass.
The separate read-only accepted ABBY historical-only `g00001` fixture check
also passed without RF work: 2,190 dates, ten layers, exact float64
normalization agreement (maximum absolute discrepancy **0**), raw SHA-256
`2865506d624bb4c87f5d810ab768cfafb113b4b6b1ec13db7f2fe211db4c69e0`,
reference SHA-256
`5826fff87e87956ee842a0bebbfbeb6e9344bfb7e4d47d9f919ef95e5524341e`,
and normalized SHA-256
`9a275cc9b8d3e26d03bc50207412b6642a60c517e1ed49a1f7a822a5d29872bc`.
Its accepted raw axis decodes to Gregorian `datetime64` and its accepted
normalized axis to `cftime` noleap; their daily labels match exactly. This
legacy convention was preserved, without applying its pandas reader to the
new combined files.

The normalization-only ABBY pilot was job `62674125`, dependent on the full
ABBY raw audit. It completed `0:0` in **2:08** on shared QOS with 2 CPUs,
8 GB requested and 3,595,124 KB peak batch RSS. Its `test/attempt3`
reference was built from **all 1,024** accepted ABBY raw members; the
reference SHA-256 is
`1eb0064b1b3ba873d4ff0d7371442d7a7b6f311efe2df3e44f6158119fd71e7c`.
It normalized and validated original nonconsecutive members `g00001`,
`g00513` and `g01024`, then invoked the same command again to validate
completion-record reuse. Each file is 404,050 bytes and has decoded noleap
dates, ten source layers, complete phase/source provenance, exact float64
arithmetic and a matching completion SHA. The pilot normalized file SHA-256s
are respectively
`594971b0bce406efafb0e16ed53822d5b686485870775c9da9c403aa4d8f246b`,
`15ec844f6e257f704167a7d05baf172081f69b7b782e76fc960b5108100dec7d`,
and `51372a4935b954310fa2d7bb64e4d8ca87a9561fc00fa9b65edc6e01d75559a0`.
An independent reopening of these three pilot NetCDFs confirmed float64
`(4380,10)` arrays, decoded `noleap` 2013-01-01 / phase boundary
2018-01-01 / 2024-12-31 dates, finite values within `[0,1]`, reference ID
`ABBY-lignin-joint-06c3-v1` and sample rows 1/513/1024.

The pilot `/usr/bin/time -v` log measured 1:41.87 for full-reference
construction (9,071,366 filesystem input blocks and 328 output blocks),
0:08.26 for the three first member products (2,400 output blocks), and
0:03.42 for their strict reuse validation (zero output blocks). The exact
submitted script and Slurm logs reside in ABBY `test/attempt3`; no pilot
output is a production reference.

Four independent `shared` QOS, account `m4803`, CPU-only operational jobs
were submitted with 2 CPUs, 8 GB and a 90-minute limit each. They run the
normalization-only `production` wrapper sequentially within each site:
full-population freeze, 1,024 member normalization, independent full index,
and saved-product diagnostics. Job IDs are ABBY `62674941`, JERC `62674942`,
OSBS `62674943` and SOAP `62674944`, each in its own
`06c3b_joint_normalization/operational/attempt1`. No RF, ELM or separate
dependency jobs were submitted. All four completed `0:0`, with no retries.

| Site | Job | Slurm elapsed | Peak batch RSS | Reference SHA-256 | Complete normalized index SHA-256 |
|---|---:|---:|---:|---|---|
| ABBY | 62674941 | 5:06 | 5,381,848 KB | `3916b45e0957d908a3549e5770f0c42c50bfeb4156a17924045409ff7c39292c` | `04bd241b10afdd18508435f1488695b3f26f591f961df304b2c2190db50e952f` |
| JERC | 62674942 | 4:33 | 5,375,868 KB | `82d4bcf92e4af2774e09b6701ea66aad05521e0b574808e482d9922307074b6d` | `ef415c42dc6f617b034d7ac733b23d0156b1fa3b9aafba616e08be3ee1b96233` |
| OSBS | 62674943 | 4:50 | 5,056,832 KB | `2d91304987be4b5b6d0a0c9620a939ac8d6c6986d3d7519c20f15bdb5b37447a` | `e492a53dbd71306294a478fa981420e4c7d40b8c874c42cabb900366c63208de` |
| SOAP | 62674944 | 5:53 | 6,292,380 KB | `8d37a19e7031bd702830d11cae9a0ca80c80f3cfc1c57bb3bc5c1da5a0ccf2cc` | `92b3173d942192a603a8db2dba43b9b720396471910a0768607f20b0a871fed3` |

`/usr/bin/time -v` in each attempt measured freeze / normalize / independent
index / diagnostics wall times of ABBY 0:47.93 / 1:38.82 / 2:02.50 / 0:28.77,
JERC 0:54.62 / 1:44.69 / 1:18.83 / 0:26.91, OSBS 0:45.17 / 2:13.26 /
1:19.24 / 0:24.31, and SOAP 0:57.02 / 2:43.96 / 1:36.63 / 0:26.00.
Every stage exited zero. The `time -v` logs also retain actual filesystem
input/output block counts and per-process RSS; Slurm peak batch RSS in the
table is the scheduler resource evidence used for the request check.

Each site has 1,024/1,024 completed original `g00001`–`g01024` products,
zero failures, and ten strictly positive joint ranges. Every index is in
the original member/sample-row order. The fresh index stage validated all
4,096 raw and normalized NetCDFs and sibling completions, independently
recomputed all 179,404,800 normalized layer-days and all 40 bound/extrema
locations, and found exact zero and one in every site's joint layer
population. The split is 74,752,000 spinup and 104,652,800 historical
layer-days. No normalized file has a phase-specific reference or an ELM
`efc_lignin_scalar` variable.

Every normalized NetCDF is 404,050 bytes; actual four-site NetCDF storage
is **1,654,988,800 bytes** (413,747,200 bytes/site), including coordinate
and metadata overhead. Each file is float64 `(4380,10)`, with decoded CF
`noleap` dates 2013-01-01–2024-12-31, active layer IDs 1–10, and ordered
source depths 0.7100635208, 2.7924999595, 6.2258575112,
11.8865065277, 21.2193399668, 36.6065800190, 61.9758486748,
103.8027048111, 172.7635264397 and 286.4607095718 cm. Its scalar
is finite and within `[0,1]`, exactly equal to the raw float64 mean under
its frozen site/layer bounds. The full per-member paths/checksums are in
each operational `result_index.json`; the compact per-site
`normalization_summary.json` records coverage, counts, storage and failures.

## Saved-product diagnostic findings

Detailed `diagnostics/diagnostic_summary.json`,
`layer_phase_summary.csv`, `member_layer_phase.csv`,
`boundary_changes.csv`, `representative_series.csv`,
`representative_monthly.csv` and `representative_series.png` are in each
operational attempt. The curves label synthetic spinup predictor dates
separately from actual historical model dates. The JSON has per-layer
phase min/max and source extrema, normalized mean/SD/quantiles/fractions at
zero and one, within-member mean/range distributions, and signed/absolute
boundary distributions for every original member and layer.

Across ten layers, the minimum fraction of the frozen joint range occupied
by the spinup/historical phase is ABBY 0.995/0.831, JERC 0.748/0.997,
OSBS 0.986/0.998 and SOAP 0.894/0.998. The clearest phase compression is
JERC spinup layer 9 and ABBY historical layer 10. These fractions describe
the entire site population; no phase was independently rescaled. Bound
provenance varies: spinup supplies 5/8 ABBY lower/upper bounds, 3/3 JERC,
4/8 OSBS and 4/0 SOAP; the remaining extrema are historical.

The largest absolute five-year wrap `S[0]-S[1824]` is ABBY 0.700
(`g00421`, layer 3), JERC 0.573 (`g00459`, layer 9), OSBS 0.779
(`g00866`, layer 9), and SOAP 0.867 (`g00101`, layer 8). The largest
absolute historical transition `S[1825]-S[1824]` is respectively 0.700
(`g00421`, layer 3), 0.471 (`g00119`, layer 8), 0.338 (`g00971`, layer 8),
and 0.700 (`g00791`, layer 3). These maxima exceed the corresponding
ordinary within-phase adjacent-day 97.5th percentiles (for example OSBS
wrap 0.779 versus 0.00862, SOAP transition 0.700 versus 0.00993).
The complete signed and absolute distributions and exceedance fractions
are in the diagnostic files. The accepted raw/calendar/identity and exact
normalization checks found no data-contract failure. The prescribed
forcing stream has these jumps; this report makes no claim about observed
accuracy, kinetics or equilibrium and applies no smoothing.

## Source immutability and campaign handoff

The four accepted raw index and raw summary SHA-256s still match the
committed raw closeout after production. No `shared_reference.json` or
`normalized/` directory was created in an accepted raw attempt; no earlier
reference/product path was targeted by the submitted scripts. The campaign
repository remains clean. No separate before/after checksum baseline was
available for unrelated older upstream attempts.
No native-payload bulk checksum sweep was repeated; the accepted 06C2 audits,
versioned handoff, source file identities and per-member raw SHA checks are
the authority. All four operational references recorded runtime HEAD
`5f55cf627bed334e74550ee1e6664b59a2d3dac6` and the exact executed
implementation file hashes; these match the current checkout. The final
second commit will be checked against those hashes and reported separately.

For 06C3-C, verify each site's `result_index.json` SHA-256 against the
compact machine summary, then its `shared_reference.json` SHA-256. Join by
`(site,member_id)` and use the indexed single combined
`normalized/<member_id>/lignin.nc` and its completion record. Confirm
`reference_sha256` and `raw_sha256` against those files. Split only the
disjoint zero-based half-open slices `[0:1825]` and `[1825:4380]` using
the stored year map and physical source windows. The first slice has
synthetic predictor dates for model 0206–0210; the second has actual
2018–2024 historical dates. The separate campaign work package will
decide and execute the 50-year repetition and ELM forcing export. No such
transformation is present here.
