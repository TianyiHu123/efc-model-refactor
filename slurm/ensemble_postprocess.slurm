#!/bin/bash
# Generic postprocessing; exporter compatibility check is optional.
set -euo pipefail
: "${EFC_PYTHON:?set EFC_PYTHON}"
: "${EFC_REPO:?set EFC_REPO}"
: "${EFC_CAMPAIGN:?set EFC_CAMPAIGN}"
: "${EFC_ATTEMPT:?set EFC_ATTEMPT}"
"${EFC_PYTHON}" "${EFC_REPO}/ensemble_efc.py" index --campaign "${EFC_CAMPAIGN}" --attempt "${EFC_ATTEMPT}"
"${EFC_PYTHON}" "${EFC_REPO}/ensemble_efc.py" diagnostics --campaign "${EFC_CAMPAIGN}" --attempt "${EFC_ATTEMPT}"
if [[ -n "${EFC_EXPORTER:-}" ]]; then
  : "${EFC_EXPORT_MEMBER:?set EFC_EXPORT_MEMBER for optional exporter check}"
  PYTHONPATH="${EFC_REPO}" "${EFC_PYTHON}" -c 'import sys; from elm.campaign import load_campaign; load_campaign(sys.argv[1]).select(sys.argv[2])' "${EFC_CAMPAIGN}" "${EFC_EXPORT_MEMBER}"
  mkdir -p "${EFC_ATTEMPT}/validation"
  "${EFC_PYTHON}" "${EFC_EXPORTER}" \
    --source "${EFC_ATTEMPT}/normalized/${EFC_EXPORT_MEMBER}/lignin.nc" \
    --dest "${EFC_ATTEMPT}/validation/exporter_${EFC_EXPORT_MEMBER}.nc" \
    > "${EFC_ATTEMPT}/validation/exporter_${EFC_EXPORT_MEMBER}.log"
fi
