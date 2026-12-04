#!/bin/bash
set -euo pipefail
: "${EFC_REPO:?}"
: "${EFC_PYTHON:?}"
: "${EFC_CAMPAIGN:?}"
: "${EFC_ATTEMPT:?}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
export PYTHONPATH="${EFC_REPO}${PYTHONPATH:+:$PYTHONPATH}"
exec "${EFC_PYTHON}" "${EFC_REPO}/tests/check_06c3b_abby_regression.py" \
  --campaign "${EFC_CAMPAIGN}" --attempt "${EFC_ATTEMPT}" --member-id g00001 \
  --jobs "${EFC_JOBS:-2}"
