#!/bin/bash
# Submitted with --dependency=afterok:<normalization-array-job>.
#SBATCH --account=m4803
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=4GB
#SBATCH --time=00:30:00
#SBATCH --job-name=efc_abby_close
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
PYTHON=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
REPO=/pscratch/sd/t/tianyihu/efc-model-refactor
"${PYTHON}" "${REPO}/ensemble_efc.py" index --attempt "${ATTEMPT}"
"${PYTHON}" "${REPO}/ensemble_efc.py" diagnostics --attempt "${ATTEMPT}"
mkdir -p "${ATTEMPT}/validation"
EXPORTER=/pscratch/sd/t/tianyihu/efc-prediction/ABBY/ABBY_ppe2_lignin_ensemble/test/attempt1/export_efc_lignin_forcing.py
"${PYTHON}" "${EXPORTER}" \
    --source "${ATTEMPT}/normalized/g00001/lignin.nc" \
    --dest "${ATTEMPT}/validation/exporter_g00001.nc" \
    > "${ATTEMPT}/validation/exporter.log"
"${PYTHON}" - "${ATTEMPT}" <<'PY'
import sys
from pathlib import Path
import numpy as np
import xarray as xr
a=Path(sys.argv[1]); s=a/'normalized/g00001/lignin.nc'; d=a/'validation/exporter_g00001.nc'
with xr.open_dataset(s) as x, xr.open_dataset(d) as y:
    assert np.array_equal(x.lignin_mean_minmax.values,y.efc_lignin_scalar.values)
    assert np.array_equal(x.soil_node_depth_cm.values,y.soil_node_depth_cm.values)
    assert [str(t)[:10] for t in x.time.values]==[str(t)[:10] for t in y.time.values]
(a/'validation/exact_preservation.txt').write_text('values, depths, dates: exact\n')
PY
