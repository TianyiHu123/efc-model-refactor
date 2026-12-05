# Ensemble configuration correction — closeout

This correction starts from reviewed main `ef045ab82a3f028467358ddcafac5a751c751ba8`.
The implementation/documentation commit is
`f27d16af81e700465d154287ff9af11bd5340321`.
The campaign execution interface is `ensemble_efc.py <command> --campaign JSON
--attempt DIR`; the ordered inventory is a CSV (`member_id,run_dir`) or a JSON
list of those objects. Relative campaign paths resolve beside its JSON file;
relative run directories resolve beside the inventory. `--member-index` is
zero-based into that inventory. `--members` is a comma-separated selection in
execution order. The two are mutually exclusive.

## Hardcoded-setting inventory

| Setting | Old execution location | Replacement / retained constraint |
|---|---|---|
| ABBY source root, ELM `.cfg`, NEON root, site/case | `ensemble_efc.py` globals, `raw_one`, `inventory` | Campaign JSON plus explicit ordered member `run_dir` rows; ELM `.cfg` site/case agreement checked. |
| Absolute child Python | Coordinator global | `sys.executable`; Slurm receives `EFC_PYTHON`. |
| g00001–g01024, 1,024 members | Coordinator `IDS`, reference, index, diagnostics | Ordered inventory; no generic name construction or fixed count. ABBY IDs remain example data. |
| 2019–2024 and ten layers | Coordinator globals, reference, raw validation | `prediction_start/end` and `active_layers`; first-N source-layer selection remains the supported rule. |
| 2018 origin, 61,320 samples, 2554.9583 endpoint | Source inventory | ELM `.cfg` epoch year and verified 24-hour noleap source axis; coverage derived from metadata. |
| `g00001/g00512/g01024`, layer 1/10, 3×2 plots, 2019 label | Ensemble diagnostics | Optional campaign selections or bounded first/middle/last defaults; dynamic panel grid and actual date axis. |
| `g%05d` from array task | Slurm worker | Zero-based `--member-index` into the same ordered campaign inventory. |
| Account, QoS, repo/interpreter, workers | Slurm worker | Explicit submission environment/settings in `submit_ensemble_example.sh`; four-job dependency chain. |
| Smoke-local exporter and fixed g00001 | Slurm postprocessing | No exporter required; optional explicit `EFC_EXPORTER` and `EFC_EXPORT_MEMBER`. |
| Fixed model, Lignin, 365-day features, hourly/no-leap single-grid inputs | Existing engine/scientific contract | Intentionally retained. The trained-model path remains repository-relative. |
| Ten-layer optional single-case plotting/comparison | `elm/plotting.py`, `elm/compare_scalars.py` | Retained legacy single-case default, outside generic ensemble diagnostics. |

The predictor still reads antecedent source history and builds unchanged
features before selecting configured prediction dates. `freeze` requires the
entire declared population; a separate small declared campaign is used for a
complete smoke reference. The saved reference and per-layer min–max formula
remain unchanged. No accepted ABBY operational product is rewritten.

## Files and verification

Changed execution: `elm/campaign.py`, `ensemble_efc.py`, `run_efc.py`.
Examples: `examples/abby_ppe2_campaign.json`, complete
`examples/abby_ppe2_members.csv`, and three `slurm/` ensemble scripts.
Tests: `tests/test_campaign.py` and bounded `tests/check_abby_portability.py`.
README §12 is the workflow guide; §13 lists deferred reuse limitations.

The temporary non-ABBY fixture uses arbitrary IDs, a three-day 2022 interval,
two layers, and a stub predictor. It exercises inventory, raw routing,
incomplete/full-population freeze, normalization, index, diagnostics, and a
fake `sbatch` four-job dependency submission. The existing normalization and
outcome-selection tests also pass: six focused tests total. All three
ensemble shell examples pass `bash -n`; implemented `--help` was checked
against README options. Importing production code still does not require
Matplotlib or an exporter; plotting is loaded only by diagnostics.

The real ABBY comparison ran as Slurm job `62280864` (COMPLETED, exit 0,
2m45s, peak RSS 2.17 GB) in the fresh dedicated `test/attempt3`. Its source
campaign declares only g00001 and January 2020. The test's `comparison.json`
reports exact equality for `lignin_mean`, median, SD, q025, and q975 over all
31 dates and ten layers against the accepted member. Applying the accepted
reference bounds to those new raw means reproduces the accepted normalized
scalar exactly (maximum absolute difference 0). Provenance shows source
history from 2018-01-01 and features from 2019-01-01, demonstrating that the
date selection did not discard antecedent history.

The accepted `operational/attempt1` was read-only throughout. Its frozen
reference SHA-256 remains
`5826fff87e87956ee842a0bebbfbeb6e9344bfb7e4d47d9f919ef95e5524341e`;
representative accepted raw and normalized file hashes still match their
existing production records. No new production reference was made.

Tianyi explicitly deferred full normalized-reuse metadata/checksum validation
and deeper raw/static-input/implementation producer fingerprinting. README
§13 states their present scope and safe reuse guidance. They are not new
acceptance gates for this correction.
