#!/bin/bash
# Called only by parallel_06c3b_raw.slurm on an allocated CPU node.
set -euo pipefail
ordinal="${1:?zero-based ordinal}"
[[ "${ordinal}" =~ ^[0-9]+$ ]] && (( ordinal < 1024 )) || { echo "bad ordinal: ${ordinal}" >&2; exit 2; }
log_dir="${EFC_ATTEMPT}/parallel_logs"
mkdir -p "${log_dir}"
exec /usr/bin/time -v "${EFC_PYTHON}" "${EFC_REPO}/ensemble_efc.py" raw \
  --campaign "${EFC_CAMPAIGN}" --attempt "${EFC_ATTEMPT}" \
  --member-index "${ordinal}" --jobs "${EFC_JOBS}" --mode "${EFC_MODE}" \
  >"${log_dir}/${ordinal}.out" 2>"${log_dir}/${ordinal}.err"
