#!/bin/bash
# Run once per site attempt after all raw workers stop; report incomplete sites.
set -euo pipefail
: "${EFC_PYTHON:?}"
: "${EFC_REPO:?}"
: "${EFC_CAMPAIGN:?}"
: "${EFC_ATTEMPT:?}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
exec "${EFC_PYTHON}" "${EFC_REPO}/ensemble_efc.py" index-raw \
  --campaign "${EFC_CAMPAIGN}" --attempt "${EFC_ATTEMPT}"
