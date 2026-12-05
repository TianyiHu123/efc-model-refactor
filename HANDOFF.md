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
[`log/06C3B_RAW_CLOSEOUT.md`](log/06C3B_RAW_CLOSEOUT.md) and
[`log/06C3B_RAW_SUMMARY.json`](log/06C3B_RAW_SUMMARY.json) for paths, hashes,
scheduler evidence and phase ranges. Next: owner review of the raw products;
joint-reference freezing/normalization requires a separately authorized work
package. Phase reports are indexed in [`log/README.md`](log/README.md);
`README.md`, `HANDOFF.md`, and `AGENTS.md` remain at the repository root.
The owner handles GitHub push after reviewing the local commits. Do not begin
06C3-C, 06C4, or 06D here.

Earlier session notes are preserved in
[log/HANDOFF_HISTORY.md](log/HANDOFF_HISTORY.md).

## Future documentation cleanup (proposal, not yet implemented)

Keep the root [README.md](README.md) as a short landing page: what the engine
does, current supported modes and phase boundary, one quick-start command for
each mode, and links to the detailed guides below. GitHub displays the root
README on the repository front page ([GitHub README guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-readmes)); the present README is about 940 lines and mixes durable usage with historical campaign detail.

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
log/                       completed phase reports and compact evidence
examples/                  existing campaign examples; keep paths stable
slurm/                     existing batch examples; keep paths stable
```

Move current README §§2, 4, 6, 6b, 7, 8 (the output overview before §8a),
8d, 8e and 10 into `docs/single_case.md`; §§5 and 8a–8c into
`docs/model_contract.md`; §§12–13 into
`docs/ensemble.md`; and §14 into `docs/combined_raw.md`. Retain a concise
version of §§1, 3, 9 and 11 at the root, with links to the guides. Keep
scientific equations, CLI flags, calendar semantics and the distinction
between historical-only normalization and combined raw-only production
unchanged. Link to the existing
[model-input contract](model_inputs/MULTISITE_CUMULATIVE70_README.md),
[frozen CLM reference](clm_ref/README.md), and
[phase evidence index](log/README.md) rather than duplicating them. Keep
runtime outputs and scheduler logs in scratch as required by
[AGENTS.md](AGENTS.md). Do not move current `examples/` or `slurm/` files in
this cleanup: completed attempts record their invocation paths. Verify all
local links and documented commands after the split.
