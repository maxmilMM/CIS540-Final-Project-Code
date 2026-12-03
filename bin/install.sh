#!/bin/bash
# One-time setup: install Ollama (no sudo) and pull the model into TESTBED_ROOT.
# Safe to re-run. Pin a version with:  OLLAMA_VERSION=v0.x.y bin/install.sh
set -euo pipefail
source "$(dirname "$0")/../config.env"

mkdir -p "$OLLAMA_INSTALL_DIR" "$OLLAMA_MODELS" "$TESTBED_RUN_DIR" "$TESTBED_LOG_DIR"

if [[ ! -x "$OLLAMA_INSTALL_DIR/bin/ollama" ]]; then
    if [[ -n "${OLLAMA_VERSION:-}" ]]; then
        URL="https://github.com/ollama/ollama/releases/download/${OLLAMA_VERSION}/ollama-linux-amd64.tar.zst"
    else
        URL="https://ollama.com/download/ollama-linux-amd64.tar.zst"
    fi
    echo "Downloading $URL"
    TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
    curl --fail --location --progress-bar "$URL" -o "$TMP/ollama.tar.zst"
    tar --use-compress-program=zstd -xf "$TMP/ollama.tar.zst" -C "$OLLAMA_INSTALL_DIR"
fi
"$OLLAMA_INSTALL_DIR/bin/ollama" --version 2>/dev/null || true

# Pulling needs a running server; start a temporary one on a free port.
PORT="$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')"
export OLLAMA_HOST="127.0.0.1:$PORT"
ollama serve >"$TESTBED_RUN_DIR/install-serve.log" 2>&1 &
PID=$!; trap 'kill $PID 2>/dev/null || true; rm -rf "${TMP:-}"' EXIT
for _ in $(seq 60); do curl -fsS "http://$OLLAMA_HOST/api/tags" >/dev/null 2>&1 && break; sleep 1; done

echo "Pulling $TESTBED_MODEL into $OLLAMA_MODELS"
ollama pull "$TESTBED_MODEL"
ollama list

# Let group members (co-workers) read the install + models once on shared storage.
chmod -R g+rX "$OLLAMA_INSTALL_DIR" "$OLLAMA_MODELS" 2>/dev/null || true
echo "Install complete."
