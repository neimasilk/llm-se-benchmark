"""Rebuild per-run telemetry from the framework's own usage line.

`results.json` counts every tool emoji in the captured log, including emoji
inside *tool output* (e.g. a `git diff` that prints other models' logs). Here a
tool call is counted only when its marker opens a line of the agent's own stream
(exactly two spaces of indentation; echoed logs are indented further or carry a
diff prefix). Token usage comes from the line the framework prints per agent run:

    (Requests: N | Tool Calls: N | Total: N) Input: N ... Output: N ... Cache Read: N

When that line reports fewer calls than the agent made (`usage_partial`), the
framework reset its counter mid-run and the token figures are lower bounds.

This script reads the original logs straight from git history and writes
`corrected_runs.json`. Needs the zrb repository history (commits below).

    python recount.py            # run from anywhere inside the repository
"""

from __future__ import annotations

import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PUBLISHED = "5ad00821"  # snapshot behind the published 55 runs (2026-02-01 20:41)
EARLIER = "54d81df7"  # same tasks, verifiers and framework source (2026-02-01 09:27)
BASE = "llm-challenges/experiment"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
OWN_CALL = re.compile(r"^ {2}🧰 ", re.M)
USAGE = re.compile(
    r"^ {2}💸 \(Requests: (\d+) \| Tool Calls: (\d+) \| Total: \d+\) "
    r"Input: (\d+) .*?Output: (\d+) .*?Cache Read: (\d+)",
    re.M,
)


def show(rev: str, path: str) -> str:
    out = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True, check=True)
    return out.stdout.decode("utf-8", "replace")


def recount(rev: str, run: dict) -> dict:
    log = ANSI.sub("", show(rev, f"{BASE}/{run['model']}/{run['challenge_name']}/combined.log"))
    usage = [tuple(map(int, m)) for m in USAGE.findall(log)]
    total = [sum(col) for col in zip(*usage)] if usage else [None] * 5
    keys = ("requests", "usage_tool_calls", "input_tokens", "output_tokens", "cached_tokens")
    calls = len(OWN_CALL.findall(log))
    return {
        "model": run["model"],
        "task": run["challenge_name"],
        "status": run["status"],
        "duration": round(run["duration"], 1),
        "tool_calls_published": run["tool_call_count"],
        "tool_calls": calls,
        **dict(zip(keys, total)),
        # off-by-one = the final call of a run that was summarised; ignore it
        "usage_partial": total[1] is None or calls - total[1] > 1,
    }


def main() -> None:
    here = Path(__file__).parent
    for rev, name in ((PUBLISHED, "corrected_runs.json"), (EARLIER, "earlier_runs.json")):
        runs = json.loads(show(rev, f"{BASE}/results.json"))
        with ThreadPoolExecutor(16) as pool:
            rows = list(pool.map(lambda r, rev=rev: recount(rev, r), runs))
        (here / name).write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
        off = [r for r in rows if r["tool_calls"] != r["tool_calls_published"]]
        print(f"{name}: {len(rows)} runs, {len(off)} with a wrong published tool count")
        print("   partial usage:", [f"{r['model']}/{r['task']}" for r in rows if r["usage_partial"]])
        for r in off:
            print(f"   {r['model']:36}{r['task']:12} {r['tool_calls_published']:>4} -> {r['tool_calls']}")


if __name__ == "__main__":
    main()
