#!/bin/bash
# Read-only accepted-raw audit; copy this script into a fresh test attempt.
set -euo pipefail
: "${EFC_REPO:?}"
: "${EFC_PYTHON:?}"
: "${EFC_CAMPAIGN:?}"
: "${EFC_ACCEPTED_RAW_SUMMARY:?}"
: "${EFC_RAW_INDEX:?}"
: "${EFC_ATTEMPT:?}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
exec "${EFC_PYTHON}" "${EFC_REPO}/audit_accepted_raw.py" \
  --campaign "${EFC_CAMPAIGN}" --accepted-raw-summary "${EFC_ACCEPTED_RAW_SUMMARY}" \
  --raw-index "${EFC_RAW_INDEX}" --attempt "${EFC_ATTEMPT}" \
  --members "${EFC_MEMBERS:-all}"
