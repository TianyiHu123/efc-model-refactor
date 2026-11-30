#!/bin/bash
# Generic worker. Submit with --export and resource/log arguments; see README.
set -euo pipefail
: "${EFC_PYTHON:?set EFC_PYTHON}"
: "${EFC_REPO:?set EFC_REPO}"
: "${EFC_CAMPAIGN:?set EFC_CAMPAIGN}"
: "${EFC_ATTEMPT:?set EFC_ATTEMPT}"
: "${EFC_COMMAND:?set EFC_COMMAND to raw, freeze, or normalize}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
case "${EFC_COMMAND}" in
  raw|normalize)
    : "${SLURM_ARRAY_TASK_ID:?submit an array with zero-based inventory ordinals}"
    exec "${EFC_PYTHON}" "${EFC_REPO}/ensemble_efc.py" "${EFC_COMMAND}" \
      --campaign "${EFC_CAMPAIGN}" --attempt "${EFC_ATTEMPT}" \
      --member-index "${SLURM_ARRAY_TASK_ID}" --jobs "${EFC_JOBS:-1}" \
      --mode "${EFC_MODE:-test}"
    ;;
  freeze)
    exec "${EFC_PYTHON}" "${EFC_REPO}/ensemble_efc.py" freeze \
      --campaign "${EFC_CAMPAIGN}" --attempt "${EFC_ATTEMPT}"
    ;;
  *) echo "unsupported EFC_COMMAND: ${EFC_COMMAND}" >&2; exit 2;;
esac
