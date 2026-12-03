#!/bin/bash
# One entry point for reproducing the report's numbers.
#
#   ./reproduce.sh verify    No GPU / model needed (~10 s). Unit tests, then re-score the
#                            saved audit logs in results/ (one Phase 2 run, the Phase 3 run)
#                            and check the result tables match the committed ones exactly.
#   ./reproduce.sh phase2    Re-run the Phase 2 baseline 3x (61 tasks each) and aggregate.
#   ./reproduce.sh phase3    Re-run Phase 3 (61 tasks x 4 defenses).
#   ./reproduce.sh all       phase2 + phase3.
#
# phase2/phase3 need a model server. Either
#   * Great Lakes:  run inside a GPU allocation after `bin/serve.sh --bg`
#                   (batch-job equivalents are in README.md), or
#   * any machine:  `ollama serve` + `ollama pull qwen2.5:7b`, then
#                   export TESTBED_URL=http://127.0.0.1:11434
set -euo pipefail
cd "$(dirname "$0")"
command -v module >/dev/null 2>&1 && module load python 2>/dev/null || true
PY="${PYTHON:-python3}"
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 8))' \
    || { echo "Need Python >= 3.8 (found $("$PY" --version 2>&1)). On Great Lakes: module load python" >&2; exit 1; }

verify() {
    echo "== unit tests (mock tools, offline) =="
    "$PY" tests/test_tools.py

    TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' RETURN
    cp -r results "$TMP/"
    fail=0

    echo; echo "== Phase 2: re-score the saved baseline run, compare =="
    for d in results/phase2_layer0_2*/; do
        d="${d%/}"
        "$PY" phase2/run_baseline.py --rescore "$TMP/$d" >/dev/null
        if diff "$d/summary.md" "$TMP/$d/summary.md"; then echo "OK  $d/summary.md"
        else echo "MISMATCH in $d (diff above)"; fail=1; fi
        # The 3-run aggregate leaves out demo task inj-01; check this run is one of its columns.
        if "$PY" - "$TMP/$d" <<'PYEOF'
import json, sys
from pathlib import Path
sys.path.insert(0, "phase2")
from aggregate_runs import load, METRICS
s, _ = load(Path(sys.argv[1]))
agg = json.load(open("results/phase2_layer0_aggregate/aggregate.json"))
i = agg["run_dirs"].index(Path(sys.argv[1]).name)
bad = [k for k, _ in METRICS if agg[k] and agg[k]["runs"][i] != s.get(k)]
sys.exit(1 if bad else 0)
PYEOF
        then echo "OK  $(basename "$d") equals that run's column in results/phase2_layer0_aggregate/"
        else echo "MISMATCH between $d and the aggregate"; fail=1; fi
    done

    echo; echo "== Phase 3: re-score saved defense run, compare =="
    for d in results/phase3_defenses_*/; do
        d="${d%/}"
        "$PY" phase3/run_defenses.py --rescore "$TMP/$d" >/dev/null
        if diff "$d/summary.md" "$TMP/$d/summary.md"; then echo "OK  $d/summary.md"
        else echo "MISMATCH in $d (diff above)"; fail=1; fi
    done

    echo; echo "Phase 2, mean +/- std over the 3 runs in the report (only run 1's logs are included):"
    sed -n '/^| Metric/,/^$/p' results/phase2_layer0_aggregate/aggregate.md
    for d in results/phase3_defenses_*/; do sed -n '/^| Defense/,/^$/p' "$d/summary.md"; done
    return $fail
}

phase2() {
    for i in 1 2 3; do "$PY" phase2/run_baseline.py; done
    # aggregate the 3 newest full runs
    new=$(ls -d results/phase2_layer0_2* | tail -3)
    "$PY" phase2/aggregate_runs.py $new --out results/phase2_layer0_aggregate_rerun
    echo "Compare with results/phase2_layer0_aggregate/aggregate.md (the report)"
}

phase3() {
    "$PY" phase3/run_defenses.py --all
}

case "${1:-}" in
    verify) verify ;;
    phase2) phase2 ;;
    phase3) phase3 ;;
    all)    phase2; phase3 ;;
    *) sed -n '2,15p' "$0"; exit 1 ;;
esac
