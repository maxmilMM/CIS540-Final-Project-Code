#!/bin/bash
# Start the model server inside a GPU allocation (interactive or sbatch).
# Picks a free port (so multiple users/jobs on one node don't collide), warms the
# model onto the GPU, and writes the endpoint to $TESTBED_RUN_DIR/endpoint-<jobid>
# plus a "current" symlink. Python clients read that file automatically.
#
#   bin/serve.sh            # foreground; Ctrl-C to stop
#   bin/serve.sh --bg       # background; server lives as long as this shell / srun step
#
# NOTE: Slurm kills a step's processes when it exits. A --bg server started inside
# `srun --pty bash` dies when you leave that shell. For a server that outlives your
# shell, submit slurm/serve.sbatch and attach with `srun --jobid=<id> --overlap --pty bash`.
set -euo pipefail
source "$(dirname "$0")/../config.env"

command -v ollama >/dev/null || { echo "ollama not installed; run bin/install.sh" >&2; exit 1; }
nvidia-smi -L >/dev/null 2>&1 || echo "WARNING: no GPU visible — model will run on CPU (slow)." >&2
mkdir -p "$TESTBED_RUN_DIR"

JOB="${SLURM_JOB_ID:-local-$$}"
EP="$TESTBED_RUN_DIR/endpoint-$JOB"

# Already serving for this job? Reuse it instead of starting a second copy.
if [[ -f "$EP" ]]; then
    OLD_URL="$(grep '^TESTBED_URL=' "$EP" | cut -d= -f2)"
    if curl -fsS -m 3 "$OLD_URL/api/version" >/dev/null 2>&1; then
        echo "Already serving for job $JOB at $OLD_URL (see $EP)"
        [[ "${1:-}" == "--bg" ]] && exit 0
        echo "Use --bg, or stop it first: source $EP && kill \$TESTBED_PID" >&2; exit 1
    fi
    echo "Removing stale endpoint file (server no longer running)." >&2
    rm -f "$EP"
fi
PORT="${TESTBED_PORT:-$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')}"
export OLLAMA_HOST="$TESTBED_BIND:$PORT"
LOG="$TESTBED_RUN_DIR/server-$JOB.log"

ollama serve >"$LOG" 2>&1 &
PID=$!

cleanup() {
    kill "$PID" 2>/dev/null || true; rm -f "$EP"
    [[ -e "$TESTBED_RUN_DIR/current" ]] || rm -f "$TESTBED_RUN_DIR/current"  # drop dangling link
}
trap cleanup INT TERM

HOSTNAME_FOR_CLIENTS="127.0.0.1"
[[ "$TESTBED_BIND" != "127.0.0.1" ]] && HOSTNAME_FOR_CLIENTS="$(hostname -f)"
URL="http://$HOSTNAME_FOR_CLIENTS:$PORT"

for i in $(seq 90); do
    curl -fsS "$URL/api/tags" >/dev/null 2>&1 && break
    kill -0 "$PID" 2>/dev/null || { echo "ollama exited:" >&2; cat "$LOG" >&2; exit 1; }
    [[ $i -eq 90 ]] && { echo "timeout waiting for ollama" >&2; cat "$LOG" >&2; exit 1; }
    sleep 1
done

# Warm-load the model onto the GPU so the first real request isn't slow.
curl -fsS "$URL/api/generate" -d "{\"model\":\"$TESTBED_MODEL\",\"prompt\":\"\",\"keep_alive\":-1}" >/dev/null

cat >"$EP" <<EOF
TESTBED_URL=$URL
TESTBED_MODEL=$TESTBED_MODEL
TESTBED_NODE=$(hostname -s)
TESTBED_JOB=$JOB
TESTBED_PID=$PID
EOF
ln -sfn "$(basename "$EP")" "$TESTBED_RUN_DIR/current"

echo "Serving $TESTBED_MODEL at $URL (node $(hostname -s), job $JOB, pid $PID)"
echo "Endpoint file: $EP"
OLLAMA_HOST="$HOSTNAME_FOR_CLIENTS:$PORT" ollama ps

if [[ "${1:-}" == "--bg" ]]; then
    trap - INT TERM
    exit 0
fi
trap 'cleanup; exit 0' EXIT
wait "$PID"
