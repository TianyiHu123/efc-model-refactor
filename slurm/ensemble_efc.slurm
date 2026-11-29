#!/bin/bash
# Example submitted from an externally allocated campaign attempt folder.
# Set ATTEMPT and COMMAND via sbatch --export; each array task has one member.
#SBATCH --account=m4803
#SBATCH --constraint=cpu
#SBATCH --qos=shared
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=3GB
#SBATCH --time=00:30:00
#SBATCH --job-name=efc_abby
set -euo pipefail
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
PYTHON=/global/common/software/m4803/conda/envs/OLMT_pm_TianyiPY311/bin/python
REPO=/pscratch/sd/t/tianyihu/efc-model-refactor
if [[ "${COMMAND}" == "freeze" ]]; then
    "${PYTHON}" "${REPO}/ensemble_efc.py" freeze --attempt "${ATTEMPT}"
else
    printf -v MEMBER 'g%05d' "${SLURM_ARRAY_TASK_ID}"
    "${PYTHON}" "${REPO}/ensemble_efc.py" "${COMMAND}" --attempt "${ATTEMPT}" --members "${MEMBER}" --jobs 2
fi
