# HANDOFF — current state pointer

_Updated 2026-12-05: Phase 06C3-B four-site joint normalization has met
technical acceptance; owner review and the separate campaign 06C3-C work
package are next._ The accepted combined raw producer is
`e05aca349428582e3016a314726a9c0dc882a5a3` (see the preserved
[raw closeout](log/06C3B_RAW_CLOSEOUT.md)). The read-only producer-identity
correction is local commit `5f55cf627bed334e74550ee1e6664b59a2d3dac6`.
Four complete 1,024-member accepted-raw audits passed before reference
freezing. The ABBY full-reference/three-member normalization pilot passed;
the 30-test scheduler-free suite and all historical-only regressions passed.
Four shared-QOS CPU-only site jobs (ABBY `62674941`, JERC `62674942`, OSBS
`62674943`, SOAP `62674944`) each completed `0:0`. They froze one joint
site/layer reference from all raw `lignin_mean` values, produced one combined
normalized file for every original member, independently validated every
raw and normalized file and completion, and saved phase/boundary diagnostics.
**4,096/4,096** normalized members and four references passed with zero
unresolved failures; actual normalized NetCDF storage is 1,654,988,800 bytes.

The canonical products are under each site's
`/pscratch/sd/t/tianyihu/efc-prediction/<site>/06c3b_joint_normalization/operational/attempt1`:
`shared_reference.json`, `normalized/<member_id>/lignin.nc` with sibling
completion, `result_index.json`, `normalization_summary.json`, and
`diagnostics/`. The [joint-normalization closeout](log/06C3B_JOINT_NORMALIZATION_CLOSEOUT.md)
and [machine summary](log/06C3B_JOINT_NORMALIZATION_SUMMARY.json) give exact
reference/index SHA-256s, all 40 bounds, job evidence and validation findings.
Phase reports are indexed in [log/README.md](log/README.md). The 2013–2017
predictor labels remain synthetic spinup labels; 2018–2024 are actual
historical dates. The downstream campaign joins by `(site,member_id)`,
verifies the site reference and ordered index, then splits `[0:1825]` and
`[1825:4380]` under its own 06C3-C authorization. This upstream session
does not repeat 50 years or export ELM forcing. The owner handles GitHub push
after reviewing the two local commits. Do not begin 06C3-C, 06C4 or 06D here.

Earlier session notes are preserved in
[log/HANDOFF_HISTORY.md](log/HANDOFF_HISTORY.md).

## Future documentation cleanup (proposal, not yet implemented)

Keep the root [README.md](README.md) as a short landing page: what the engine
does, current supported modes and phase boundary, one quick-start command for
each mode, and links to the detailed guides below. GitHub displays the root
README on the repository front page ([GitHub README guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes)); the present README exceeds 1,000 lines and mixes durable usage with historical campaign detail.

Proposed layout and each file's job:

```text
README.md                  overview, current status, quick starts, navigation
HANDOFF.md                 current state, next action, deferred work
AGENTS.md                  durable agent and run-location rules
docs/
  single_case.md           ordinary ELM run-dir CLI, inputs, outputs, Slurm,
                           plotting and scalar comparison
  model_contract.md        depths, static inputs, feature definitions, model
                           artifacts and prediction statistics
  ensemble.md              historical-only campaign/inventory CLI, reference
                           workflow, reuse rules and limitations
  combined_raw.md          optional two-segment handoff, physical calendar,
                           raw-only commands, resume and validation
  joint_normalization.md   reviewed-raw verifier, joint reference, combined
                           normalization, validation and campaign handoff
log/                       completed phase reports and compact evidence
examples/                  existing campaign examples; keep paths stable
slurm/                     existing batch examples; keep paths stable
```

Move current README §§2, 4, 6, 6b, 7, 8 (the output overview before §8a),
8d, 8e and 10 into `docs/single_case.md`; §§5 and 8a–8c into
`docs/model_contract.md`; §§12–13 into
`docs/ensemble.md`; §14 into `docs/combined_raw.md`; and §§15–16 into
`docs/joint_normalization.md`. Retain a concise
version of §§1, 3, 9 and 11 at the root, with links to the guides. Keep
scientific equations, CLI flags, calendar semantics and the distinction
among historical-only normalization, combined raw production and combined
joint normalization unchanged. Link to the existing
[model-input contract](model_inputs/MULTISITE_CUMULATIVE70_README.md),
[frozen CLM reference](clm_ref/README.md), and
[phase evidence index](log/README.md) rather than duplicating them. Keep
runtime outputs and scheduler logs in scratch as required by
[AGENTS.md](AGENTS.md). Do not move current `examples/` or `slurm/` files in
this cleanup: completed attempts record their invocation paths. Verify all
local links and documented commands after the split.
