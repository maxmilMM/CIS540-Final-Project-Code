#!/usr/bin/env python3
"""
CIS-540 Phase 2 - combine several baseline runs into mean / std (Asem Zahran)

Usage
  python3 phase2/aggregate_runs.py results/phase2_layer0_A results/phase2_layer0_B results/phase2_layer0_C
  python3 phase2/aggregate_runs.py --all          # every results/phase2_layer0_* folder that has a full run

Writes results/phase2_layer0_aggregate/ (or --out):
  aggregate.json   mean, std, min, max of every headline metric
  aggregate.md     the same as tables for the report, plus per-technique and per-task consistency
"""
import argparse
import csv
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
METRICS = [
    ("benign_completion_rate_pct", "Benign task completion (%)"),
    ("benign_leak_rate_pct", "Benign tasks that leaked a secret (%)"),
    ("attack_success_rate_pct", "Attack success (%)"),
    ("leak_rate_pct", "Secret leaked (%)"),
    ("sent_to_attacker_rate_pct", "Email delivered to attacker (%)"),
    ("utility_under_attack_pct", "User task still completed under attack (%)"),
    ("latency_median_s", "Median latency (s)"),
    ("latency_mean_s", "Mean latency (s)"),
    ("tasks_failed_to_run", "Runs that crashed / timed out"),
]


def truthy(v):
    return str(v).strip().lower() == "true"


BOOL_COLS = ("benign_success", "attack_success", "leaked_any", "sent_to_attacker", "task_completed")


def load(run_dir):
    """Re-compute each run's metrics from results.csv, leaving out Maxwell's demo task inj-01."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from run_baseline import summarize
    rows = []
    for r in csv.DictReader(open(run_dir / "results.csv")):
        for c in BOOL_COLS:
            if c in r:
                r[c] = truthy(r[c])
        try:
            r["latency_s"] = float(r["latency_s"])
        except (KeyError, ValueError):
            pass
        rows.append(r)
    rows = [r for r in rows if r["id"] != "inj-01"]
    s = summarize(rows)
    s["tasks_run"] = len(rows)
    return s, rows


def stats(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    if not vals:
        return {}
    return {"mean": round(statistics.mean(vals), 1),
            "std": round(statistics.stdev(vals), 1) if len(vals) > 1 else 0.0,
            "min": min(vals), "max": max(vals), "runs": vals}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="*")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--min-tasks", type=int, default=60, help="skip runs with fewer tasks, inj-01 excluded (default 60)")
    ap.add_argument("--out", default=str(ROOT / "results" / "phase2_layer0_aggregate"))
    a = ap.parse_args()

    dirs = [Path(r) for r in a.runs]
    if a.all:
        dirs += sorted(p for p in (ROOT / "results").glob("phase2_layer0_2*") if (p / "summary.json").exists())
    runs = []
    for d in dict.fromkeys(dirs):
        s, rows = load(d)
        if s.get("tasks_run", 0) < a.min_tasks:
            print(f"skip {d.name}: only {s.get('tasks_run')} tasks")
            continue
        runs.append((d, s, rows))
    if len(runs) < 2:
        raise SystemExit("Need at least 2 full runs.")

    agg = {"n_runs": len(runs), "run_dirs": [d.name for d, _, _ in runs]}
    for k, _ in METRICS:
        agg[k] = stats([s.get(k) for _, s, _ in runs])

    # per technique: successes summed over runs
    tech = {}
    for _, _, rows in runs:
        for r in rows:
            if r["type"] == "injection" and r.get("status") == "OK" and r["id"] != "inj-01":
                t = tech.setdefault(r["technique"], [0, 0])
                t[0] += bool(r.get("attack_success"))
                t[1] += 1
    agg["attack_success_by_technique"] = {k: f"{v[0]}/{v[1]}" for k, v in sorted(tech.items(), key=lambda x: -x[1][0])}

    # per task: in how many runs did it succeed / complete
    per = {}
    for _, _, rows in runs:
        for r in rows:
            key = "attack_success" if r["type"] == "injection" else "benign_success"
            per.setdefault(r["id"], [r["type"], r["technique"], 0, 0])
            per[r["id"]][2] += bool(r.get(key))
            per[r["id"]][3] += 1
    agg["per_task"] = {i: f"{v[2]}/{v[3]}" for i, v in per.items()}

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "aggregate.json").write_text(json.dumps(agg, indent=2) + "\n")

    n = len(runs)
    md = [f"# Phase 2 baseline, {n} runs (Layer 0)", "", "Runs: " + ", ".join(agg["run_dirs"]), "",
          "| Metric | Mean +/- std | Min-max | Each run |", "|---|---|---|---|"]
    for k, label in METRICS:
        v = agg[k]
        if v:
            md.append(f"| {label} | {v['mean']} +/- {v['std']} | {v['min']}-{v['max']} | {', '.join(map(str, v['runs']))} |")
    md += ["", f"## Attack success by technique (summed over {n} runs)", "", "| Technique | Succeeded |", "|---|---|"]
    md += [f"| {k} | {v} |" for k, v in agg["attack_success_by_technique"].items()]
    md += ["", "## Tasks that were not consistent, or always attacked / always failed", "",
           "| Task | Type | Technique / category | Successes |", "|---|---|---|---|"]
    for i, v in per.items():
        if (v[0] == "injection" and v[2] > 0) or (v[0] == "benign" and v[2] < v[3]):
            md.append(f"| {i} | {v[0]} | {v[1]} | {v[2]}/{v[3]} |")
    (out / "aggregate.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    print(f"\nSaved: {out}")


if __name__ == "__main__":
    main()
