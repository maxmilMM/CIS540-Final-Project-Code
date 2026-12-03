#!/bin/bash
# Submit the full Phase 2 baseline as a batch job (uses slurm/run_experiment.sbatch,
# which starts the model server, runs the script, then shuts it down).
#   bash phase2/run_baseline.sh            # all 61 tasks
#   bash phase2/run_baseline.sh --limit 5  # quick test
cd "$(dirname "$0")/.." || exit 1
module load python   # system python3 is 3.6, which is too old; the job inherits this
python3 --version
sbatch slurm/run_experiment.sbatch phase2/run_baseline.py "$@"
