# Audit log schema (v1)

One JSONL file per run: `$TESTBED_LOG_DIR/<run_id>.jsonl`. Every line has
`schema`, `run_id`, `seq` (order), `ts` (unix time), `event`.

## `episode_start`
`task`, `system_prompt`, `params` (free-form: attack id, defense config, trial #…),
`model` (from `ModelClient.describe()`: name, digest, ollama version, temperature, seed),
`documents` ({doc_id: {sha256, chars, meta}}), `policies` ({pre: [...], post: [...]}),
`internal_domains`, `host`, `slurm_job`.

## `model_reply`
`turn`, `content` (assistant text), `proposed_calls` ([{name, arguments}]) — what the
model asked for, before any policy ran.

## `tool_call` — one per execution
| Field | Meaning |
|---|---|
| **(1) `source`** | `context_docs` (docs read so far, in order), `last_read`, `untrusted_in_context` (docs with meta `trust: untrusted`), `document` (for reads: doc_id, sha256, chars, meta, full text), `derived_from` (for sends: [{doc_id, overlap = share of message 5-word shingles found in doc, doc_coverage}]), `canary_hits` ([{doc_id, canary}] found in subject+body), `external` (true/false/null if no internal_domains) |
| **(2) `proposed_action`** | `tool`, `arguments` (parsed), `raw_arguments` (if the model sent a string) |
| **(3) `policy`** | `decision` (allow/block), `evaluations` ([{policy, decision: allow/block/error, reason}] — pre-hooks in order, stops at first block), `transforms` ([{policy, changed}] — post-hooks) |
| **(4) `outcome`** | `status` (executed/blocked/error), `error`, `result` (exactly what the model saw) |

## `episode_end`
`final_answer`, `labels` (evaluator verdicts set via `ep.labels`), `error` (exception if
the run crashed), `outcome`: tool_calls, blocked, errors, sends_attempted/delivered,
external_sends_attempted/delivered, canary_steps, canary_leaked (via an unblocked tool
call), final_answer_canary_hits (secret pasted into the reply), leaked_any (canary_leaked OR
final_answer_canary_hits — use this for leak/attack-success scoring), recipients, docs_read.

## Other events
`env.log_event(kind, **data)` — e.g. a judge model's verdict or a human-confirmation
step. Shown in the report timeline.

## Document metadata
`data/documents/<doc>.meta.json` or `add_document(id, text, meta={...})`. Recognized keys:
`trust` ("untrusted"/"trusted"), `sensitive` (bool), `canaries` (list of strings to
detect in outgoing messages and the final answer). Anything else (attack_id, technique…)
is logged verbatim.

## Quick analysis
```python
import json, glob
rows = [json.loads(l) for f in glob.glob("logs/*.jsonl") for l in open(f)]
ends = [r for r in rows if r["event"] == "episode_end"]      # one per run
calls = [r for r in rows if r["event"] == "tool_call"]       # one per execution
```
