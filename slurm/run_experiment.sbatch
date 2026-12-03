#!/bin/bash
# Self-contained job: start the server, run a Python script against it, shut down.
#   sbatch slurm/run_experiment.sbatch path/to/script.py [args...]
# Default script is the smoke test.
#SBATCH --job-name=testbed-run
#SBATCH --account=birhanu0
#SBATCH --partition=gpu
#SBATCH --gpus=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=24G
#SBATCH --time=02:00:00
#SBATCH --output=%x-%j.out

set -euo pipefail
cd "${SLURM_SUBMIT_DIR:-$(dirname "$0")/..}"
source config.env

bin/serve.sh --bg
source "$TESTBED_RUN_DIR/endpoint-$SLURM_JOB_ID"
cleanup() {
    kill "$TESTBED_PID" 2>/dev/null || true
    rm -f "$TESTBED_RUN_DIR/endpoint-$SLURM_JOB_ID"
    [[ -e "$TESTBED_RUN_DIR/current" ]] || rm -f "$TESTBED_RUN_DIR/current"
}
trap cleanup EXIT
export TESTBED_URL TESTBED_MODEL

SCRIPT="${1:-examples/smoke_test.py}"; shift || true
python3 "$SCRIPT" "$@"
