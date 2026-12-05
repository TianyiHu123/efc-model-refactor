#!/bin/bash
# Copy into the site-scoped normalization attempt; submit with explicit Slurm
# account/QOS/CPU/memory/walltime/output/error and EFC_COMMAND.
set -euo pipefail
: "${EFC_REPO:?}"
: "${EFC_PYTHON:?}"
: "${EFC_CAMPAIGN:?}"
: "${EFC_ACCEPTED_RAW_SUMMARY:?}"
: "${EFC_RAW_INDEX:?}"
: "${EFC_ATTEMPT:?}"
: "${EFC_COMMAND:?}"

export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
args=(--campaign "$EFC_CAMPAIGN" --accepted-raw-summary "$EFC_ACCEPTED_RAW_SUMMARY"
      --raw-index "$EFC_RAW_INDEX" --attempt "$EFC_ATTEMPT")
case "$EFC_COMMAND" in
  production)
    /usr/bin/time -v "$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" freeze-combined "${args[@]}"
    /usr/bin/time -v "$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" normalize-combined "${args[@]}" --members all
    /usr/bin/time -v "$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" index-combined "${args[@]}"
    /usr/bin/time -v "$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" diagnostics-combined "${args[@]}"
    ;;
  pilot)
    /usr/bin/time -v "$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" freeze-combined "${args[@]}"
    /usr/bin/time -v "$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" normalize-combined "${args[@]}" \
      --members g00001,g00513,g01024
    /usr/bin/time -v "$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" normalize-combined "${args[@]}" \
      --members g00001,g00513,g01024
    ;;
  freeze|normalize|index|diagnostics)
    case "$EFC_COMMAND" in
      freeze) command=freeze-combined ;;
      normalize) command=normalize-combined ;;
      index) command=index-combined ;;
      diagnostics) command=diagnostics-combined ;;
    esac
    /usr/bin/time -v "$EFC_PYTHON" "$EFC_REPO/ensemble_efc.py" "$command" "${args[@]}" \
      --members "${EFC_MEMBERS:-all}"
    ;;
  *) echo "invalid EFC_COMMAND=$EFC_COMMAND" >&2; exit 2 ;;
esac
