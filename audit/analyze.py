"""Recompute every number used in the paper from the audited data files."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
load = lambda n: json.loads((HERE / n).read_text(encoding="utf-8"))  # noqa: E731
runs, earlier = load("corrected_runs.json"), load("earlier_runs.json")
SCORE = {"EXCELLENT": 2, "PASS": 1}
ok = lambda r: r["status"] in SCORE  # noqa: E731


def wilson(k: int, n: int) -> tuple[float, float]:
    ci = stats.binomtest(k, n).proportion_ci(method="wilson")
    return round(100 * ci.low, 1), round(100 * ci.high, 1)


by = defaultdict(dict)
for r in runs:
    by[r["model"]][r["task"]] = r
print("== published grades, recounted telemetry (all 5 tasks | without bug-fix)")
table = []
for m, t in by.items():
    four = [r for k, r in t.items() if k != "bug-fix"]
    table.append((m, sum(SCORE.get(r["status"], 0) for r in t.values()), sum(SCORE.get(r["status"], 0) for r in four),
                  mean(r["duration"] for r in t.values()), mean(r["duration"] for r in four),
                  mean(r["tool_calls"] for r in t.values()), mean(r["tool_calls"] for r in four),
                  mean((r["input_tokens"] or 0) + (r["output_tokens"] or 0) for r in t.values())))
for row in sorted(table, key=lambda r: (-r[1], r[3])):
    print("%-36s score %2d/10 | %d/8  time %5.0f | %5.0f s  tools %5.1f | %4.1f  tokens/task %7.0f" % row)
for label, idx in (("time", 3), ("tools", 5), ("tokens", 7)):
    perfect = {r[0]: r[idx] for r in table if r[1] == 10}
    lo, hi = min(perfect, key=perfect.get), max(perfect, key=perfect.get)
    print(f"spread among 10/10 models, {label}: {perfect[hi]/perfect[lo]:.1f}x ({lo} -> {hi})")

print("\n== tool calls vs score")
for label, rows, key in (
    ("published counts", [r for r in runs if ok(r)], "tool_calls_published"),
    ("corrected, all 55", runs, "tool_calls"),
    ("corrected, without bug-fix (44)", [r for r in runs if r["task"] != "bug-fix"], "tool_calls"),
):
    x, y = [r[key] for r in rows], [SCORE.get(r["status"], 0) for r in rows]
    p, s = stats.pearsonr(x, y), stats.spearmanr(x, y)
    ci = p.confidence_interval()
    print(f"{label:34} n={len(rows)} r={p[0]:.3f} [{ci.low:.2f},{ci.high:.2f}] p={p[1]:.3f}; rho={s[0]:.3f} p={s[1]:.4f}")

print("\n== tokens per tool call (the published cost model assumed 500)")
full = [r for r in runs if not r["usage_partial"] and r["tool_calls"]]
tpc = [(r["input_tokens"] + r["output_tokens"]) / r["tool_calls"] for r in full]
print(f"n={len(full)} median {np.median(tpc):.0f}, IQR {np.percentile(tpc,25):.0f}-{np.percentile(tpc,75):.0f}, min {min(tpc):.0f}, max {max(tpc):.0f}")

print("\n== test-retest: same cells, same code, two snapshots on 1 Feb 2026")
e = {(r["model"], r["task"]): r for r in earlier}
common = [(e[k], r) for r in runs if (k := (r["model"], r["task"])) in e]
a, b = sum(ok(x) for x, _ in common), sum(ok(y) for _, y in common)
changed = [(y["model"], y["task"], x["status"], y["status"]) for x, y in common if x["status"] != y["status"]]
n = len(common)
print(f"{n} common cells, {len({y['model'] for _, y in common})} models: success {a}/{n} {wilson(a,n)} -> {b}/{n} {wilson(b,n)}; grade changed in {len(changed)}")
nk = [(x, y) for x, y in common if "kimi" not in y["model"]]
print(f"   without Kimi (API-level errors): {sum(ok(x) for x,_ in nk)}/{len(nk)} -> {sum(ok(y) for _,y in nk)}/{len(nk)}")
for c in changed:
    print("  ", *c)
ratio = [max(x["duration"], y["duration"]) / min(x["duration"], y["duration"]) for x, y in common if ok(x) and ok(y)]
print(f"   duration ratio between snapshots (both successful, n={len(ratio)}): median {np.median(ratio):.2f}x, max {max(ratio):.1f}x")
