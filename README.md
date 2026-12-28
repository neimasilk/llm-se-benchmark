# LLM Software Engineering Benchmark: Data, Audit, and Replication

Replication package for **"Auditing a Multi-Task LLM Agent Benchmark for
Software Engineering: Measurement Errors, Controls, and a Repeated-Trial
Replication"** (Gunawan & Amien). It supersedes the package of the preprint
arXiv:2602.07079v1.

> **Correction notice.** Do not use `results.json` or `efficiency_data.json`
> as published with v1 without reading this section.
>
> - The bug-fix task contained **no bug** in all 11 runs.
> - `tool_calls = 917` (Gemini 3 Flash, bug-fix) is a log-parsing error. The
>   correct value is **65**.
> - The 22x / 49x / 53x spreads compared models with different scores and used a
>   token estimate that was too low by a factor of about 26 at the median.
> - The published verifiers accept vacuous submissions on all five tasks.
> - Failed cells could be re-run, so "one attempt per cell" was wrong.

## Contents

| Path | Description |
|---|---|
| `audit/recount.py` | Rebuilds telemetry from the original logs (needs a clone of the Zrb repository, commit `5ad00821`) |
| `audit/corrected_runs.json` | Corrected telemetry of the 55 published runs |
| `audit/earlier_runs.json` | The earlier snapshot of 45 runs, used for test-retest |
| `audit/analyze.py` | Recomputes every audited statistic from those two files |
| `audit/strict_verifiers.py` | Behavioural verifiers |
| `audit/controls/` | Null, vacuous, and reference submissions per task |
| `audit/regrade.py`, `audit/regrade.json` | Grades of controls and original artefacts |
| `replication/` | Isolated repeated-trial replication: runner, tasks, all runs, analysis |
| `v1/` | Files of the preprint, unchanged, kept for the record |

## Tasks and models

Original study: 11 hosted models x 5 tasks (`bug-fix`, `feature`, `refactor`,
`copywriting`, `research`). Replication: 4 local open-weight models x 5 tasks
(`bug-present`, `bug-absent`, `feature`, `refactor`, `copywriting`) x 10 trials
= 200 runs.

## License

Code (`*.py`): MIT, see `LICENSE`. Data (`*.json`, `*.jsonl`): CC BY 4.0.
