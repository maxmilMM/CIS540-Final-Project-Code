#!/bin/bash
# Launch the model server as a batch job:
#   sbatch slurm/serve.sbatch
# Then from a shell ON THE SAME NODE (e.g. `srun --jobid=<id> --overlap --pty bash`)
# run experiments; clients find the endpoint via run/current.
# For benchmark jobs, the better pattern is slurm/run_experiment.sbatch (server + client in one job).
#SBATCH --job-name=testbed-serve
#SBATCH --account=birhanu0
#SBATCH --partition=gpu
#SBATCH --gpus=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=04:00:00
#SBATCH --output=%x-%j.out

set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-$(dirname "$0")/..}"
exec bin/serve.sh
