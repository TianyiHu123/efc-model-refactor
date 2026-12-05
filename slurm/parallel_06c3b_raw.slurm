#!/bin/bash
# Raw-only GNU Parallel worker for a verified, immutable ordinal task file.
# Supply Slurm resources, output/error paths, and EFC_* variables at submission.
set -euo pipefail
: "${EFC_REPO:?}"
: "${EFC_PYTHON:?}"
: "${EFC_CAMPAIGN:?}"
: "${EFC_ATTEMPT:?}"
: "${EFC_TASK_FILE:?}"
: "${EFC_JOBLOG:?}"
: "${EFC_PARALLEL_JOBS:?}"
[[ "${EFC_COMMAND:-}" == raw ]] || { echo 'EFC_COMMAND must be raw' >&2; exit 2; }
[[ "${EFC_TASK_FILE}" = /* && "${EFC_ATTEMPT}" = /* && "${EFC_CAMPAIGN}" = /* && "${EFC_JOBLOG}" = /* ]] || exit 2
[[ -s "${EFC_TASK_FILE}" ]] || { echo 'empty task file' >&2; exit 2; }
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
export EFC_REPO EFC_PYTHON EFC_CAMPAIGN EFC_ATTEMPT EFC_COMMAND
export EFC_JOBS="${EFC_JOBS:-2}"
export EFC_MODE=operational
echo "job=${SLURM_JOB_ID:-unknown} tasks=$(wc -l < "${EFC_TASK_FILE}") parallel_jobs=${EFC_PARALLEL_JOBS} task_sha256=$(sha256sum "${EFC_TASK_FILE}" | cut -d' ' -f1)"
srun --ntasks=1 parallel --jobs "${EFC_PARALLEL_JOBS}" \
  --halt soon,fail=1 --resume-failed --joblog "${EFC_JOBLOG}" \
  "${EFC_ATTEMPT}/parallel_06c3b_worker.sh" {} :::: "${EFC_TASK_FILE}"
