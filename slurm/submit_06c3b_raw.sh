#!/bin/bash
# Raw-only two-segment array. Set EFC_ARRAY to 0 for a pilot, or 0-1023%N.
set -euo pipefail
: "${EFC_REPO:?}"
: "${EFC_PYTHON:?}"
: "${EFC_CAMPAIGN:?}"
: "${EFC_ATTEMPT:?}"
: "${EFC_ARRAY:?set zero-based array range, e.g. 0 or 0-1023%16}"
: "${EFC_ACCOUNT:?}"
: "${EFC_QOS:?}"
: "${EFC_CONSTRAINT:?}"
EFC_CPUS_PER_TASK="${EFC_CPUS_PER_TASK:-4}"
EFC_JOBS="${EFC_JOBS:-2}"
EFC_MEM="${EFC_MEM:-12GB}"
EFC_TIME="${EFC_TIME:-00:30:00}"
EFC_MODE="${EFC_MODE:-operational}"
[[ "${EFC_ATTEMPT}" = /* && "${EFC_CAMPAIGN}" = /* && "${EFC_REPO}" = /* ]] || {
  echo 'repo, campaign, and attempt must be absolute paths' >&2; exit 2;
}
[[ "${EFC_MODE}" = test || "${EFC_MODE}" = operational ]] || exit 2
(( EFC_JOBS >= 1 && EFC_JOBS <= EFC_CPUS_PER_TASK )) || exit 2
mkdir -p "${EFC_ATTEMPT}"
cp "${EFC_REPO}/slurm/ensemble_efc.slurm" "${EFC_ATTEMPT}/ensemble_efc.slurm"
export EFC_REPO EFC_PYTHON EFC_CAMPAIGN EFC_ATTEMPT EFC_JOBS EFC_MODE
job="$(sbatch --parsable --account="${EFC_ACCOUNT}" --qos="${EFC_QOS}" \
  --constraint="${EFC_CONSTRAINT}" --nodes=1 --ntasks=1 \
  --cpus-per-task="${EFC_CPUS_PER_TASK}" --mem="${EFC_MEM}" \
  --time="${EFC_TIME}" --array="${EFC_ARRAY}" --job-name=efc06c3b_raw \
  --output="${EFC_ATTEMPT}/raw_%A_%a.out" \
  --error="${EFC_ATTEMPT}/raw_%A_%a.err" \
  --export=ALL,EFC_COMMAND=raw "${EFC_ATTEMPT}/ensemble_efc.slurm")"
printf 'raw-only job=%s campaign=%s attempt=%s array=%s\n' \
       "${job}" "${EFC_CAMPAIGN}" "${EFC_ATTEMPT}" "${EFC_ARRAY}"
