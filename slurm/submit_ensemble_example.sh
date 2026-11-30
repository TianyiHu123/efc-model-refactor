#!/bin/bash
# One coordinator submits a complete campaign from a fresh, explicit attempt.
set -euo pipefail
: "${EFC_PYTHON:?set EFC_PYTHON}"
: "${EFC_REPO:?set EFC_REPO}"
: "${EFC_CAMPAIGN:?set EFC_CAMPAIGN}"
: "${EFC_ATTEMPT:?set EFC_ATTEMPT to a fresh attemptN folder}"
: "${EFC_ACCOUNT:?set EFC_ACCOUNT}"
: "${EFC_QOS:?set EFC_QOS}"
: "${EFC_CONSTRAINT:?set EFC_CONSTRAINT}"
EFC_JOBS="${EFC_JOBS:-2}"
EFC_CPUS_PER_TASK="${EFC_CPUS_PER_TASK:-4}"
EFC_ARRAY_CONCURRENCY="${EFC_ARRAY_CONCURRENCY:-8}"
EFC_MEM="${EFC_MEM:-4GB}"
EFC_TIME="${EFC_TIME:-00:30:00}"
EFC_MODE="${EFC_MODE:-test}"
(( EFC_JOBS >= 1 && EFC_JOBS <= EFC_CPUS_PER_TASK )) || { echo 'invalid EFC_JOBS/CPUS' >&2; exit 2; }
[[ "${EFC_MODE}" == test || "${EFC_MODE}" == operational ]] || { echo 'invalid EFC_MODE' >&2; exit 2; }
EFC_ATTEMPT="$(realpath -m "${EFC_ATTEMPT}")"
mkdir "${EFC_ATTEMPT}"
cp "${EFC_REPO}/slurm/ensemble_efc.slurm" "${EFC_ATTEMPT}/"
cp "${EFC_REPO}/slurm/ensemble_postprocess.slurm" "${EFC_ATTEMPT}/"
export EFC_PYTHON EFC_REPO EFC_CAMPAIGN EFC_ATTEMPT EFC_JOBS EFC_MODE
export EFC_EXPORTER EFC_EXPORT_MEMBER
count="$(PYTHONPATH="${EFC_REPO}" "${EFC_PYTHON}" -c 'import sys; from elm.campaign import load_campaign; print(len(load_campaign(sys.argv[1]).ids))' "${EFC_CAMPAIGN}")"
(( count >= 1 )) || { echo 'empty member inventory' >&2; exit 2; }
last=$((count - 1))
common=(--parsable --account="${EFC_ACCOUNT}" --qos="${EFC_QOS}" --constraint="${EFC_CONSTRAINT}"
        --nodes=1 --ntasks=1 --cpus-per-task="${EFC_CPUS_PER_TASK}" --mem="${EFC_MEM}"
        --time="${EFC_TIME}")
raw_job="$(sbatch "${common[@]}" --array="0-${last}%${EFC_ARRAY_CONCURRENCY}" \
    --job-name=efc_raw --output="${EFC_ATTEMPT}/raw_%A_%a.out" \
    --error="${EFC_ATTEMPT}/raw_%A_%a.err" --export=ALL,EFC_COMMAND=raw \
    "${EFC_ATTEMPT}/ensemble_efc.slurm")"
reference_job="$(sbatch "${common[@]}" --dependency="afterok:${raw_job}" \
    --job-name=efc_reference --output="${EFC_ATTEMPT}/reference_%j.out" \
    --error="${EFC_ATTEMPT}/reference_%j.err" --export=ALL,EFC_COMMAND=freeze \
    "${EFC_ATTEMPT}/ensemble_efc.slurm")"
normalized_job="$(sbatch "${common[@]}" --dependency="afterok:${reference_job}" \
    --array="0-${last}%${EFC_ARRAY_CONCURRENCY}" --job-name=efc_normalize \
    --output="${EFC_ATTEMPT}/normalize_%A_%a.out" \
    --error="${EFC_ATTEMPT}/normalize_%A_%a.err" --export=ALL,EFC_COMMAND=normalize \
    "${EFC_ATTEMPT}/ensemble_efc.slurm")"
post_job="$(sbatch "${common[@]}" --dependency="afterok:${normalized_job}" \
    --job-name=efc_diagnostics --output="${EFC_ATTEMPT}/post_%j.out" \
    --error="${EFC_ATTEMPT}/post_%j.err" --export=ALL \
    "${EFC_ATTEMPT}/ensemble_postprocess.slurm")"
printf 'members=%s raw=%s reference=%s normalized=%s diagnostics=%s\n' \
       "${count}" "${raw_job}" "${reference_job}" "${normalized_job}" "${post_job}"
