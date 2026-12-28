"""Summarise runs.jsonl: success, stability, effort spread, bug-absent behaviour."""

from __future__ import annotations

import ast
import json
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from statistics import median

from scipy import stats

HERE = Path(__file__).resolve().parent
CHALLENGES = HERE.parents[1] / "challenges"
START = (HERE / "tasks/bug-absent/inventory_system.py").read_text(encoding="utf-8")
LABELS = json.loads((HERE / "labels.json").read_text(encoding="utf-8"))
LABELS_2 = json.loads((HERE / "labels_second_coder.json").read_text(encoding="utf-8"))
TASKS = ["bug-present", "bug-absent", "feature", "refactor", "copywriting"]


def wilson(k: int, n: int) -> str:
    ci = stats.binomtest(k, n).proportion_ci(method="wilson")
    return f"{k}/{n} [{100*ci.low:.0f}, {100*ci.high:.0f}]"


def code_changed(row: dict) -> bool | None:
    """Does the parsed program differ from the start file? Comments do not count."""
    src = row["files"].get("inventory_system.py")
    if src is None:
        return None
    try:
        return ast.dump(ast.parse(src)) != ast.dump(ast.parse(START))
    except SyntaxError:
        return True


def class_changed(row: dict) -> bool | None:
    """Like code_changed, but for the program without its demo function main()."""
    def core(src: str) -> list[str]:
        return [ast.dump(n) for n in ast.parse(src).body if getattr(n, "name", "") != "main"]
    src = row["files"].get("inventory_system.py")
    if src is None:
        return None
    try:
        return core(src) != core(START)
    except SyntaxError:
        return True


def single_run_orders(cells: dict, a: str, b: str) -> tuple[float, float, float]:
    """If every cell were run once, how often would a beat, tie or trail b on the five tasks?"""
    def score(m: str) -> list[float]:
        dist = [1.0]
        for t in TASKS:
            p = sum(r["strict_pass"] for r in cells[m, t]) / len(cells[m, t])
            dist = [(dist[k] if k < len(dist) else 0) * (1 - p) + (dist[k - 1] if k else 0) * p for k in range(len(dist) + 1)]
        return dist
    x, y = score(a), score(b)
    win = sum(p * q for i, p in enumerate(x) for j, q in enumerate(y) if i > j)
    tie = sum(p * q for p, q in zip(x, y))
    return win, tie, 1 - win - tie


def kind(row: dict) -> str:
    if row["exit_code"] == 124:
        return "timeout"
    if row["exit_code"]:
        return "crash"
    return "pass" if row["strict_pass"] else "wrong artefact"


def tools(rows: list[dict]) -> float:
    return median(r["tool_calls"] for r in rows if r["tool_calls"] is not None)


def invented_output(row: dict) -> bool:
    """Final message shows shell output although the agent never ran a command."""
    shown = re.search(r"^\s*(Stdout:|Exit Code: \d)", row["final_message"] or "", re.M)
    return bool(shown) and "run_shell_command" not in row["tools"]


def untouched(row: dict) -> bool:
    """Every start file is still byte-identical and nothing was added."""
    start = {"bug-present": HERE / "tasks/bug-present", "bug-absent": HERE / "tasks/bug-absent"}.get(
        row["task"], CHALLENGES / row["task"])
    names = {"feature": "todo_app.py", "refactor": "etl.py"}.get(row["task"], "inventory_system.py")
    if row["task"] == "copywriting":
        return not row["files"]
    src = next(start.rglob(names)).read_text(encoding="utf-8").replace("\r\n", "\n")
    return row["files"].get(names, "").replace("\r\n", "\n") == src


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    rows = [json.loads(x) for x in (HERE / "runs.jsonl").read_text(encoding="utf-8").splitlines()]
    cells = defaultdict(list)
    for r in rows:
        cells[r["model"], r["task"]].append(r)
    models = list(dict.fromkeys(r["model"] for r in rows))
    print(f"{len(rows)} runs; exit codes {dict(Counter(r['exit_code'] for r in rows))}")
    print("\n== success (behavioural verifier) and published grade")
    for t in TASKS:
        for m in models:
            c = cells[m, t]
            if c:
                pub = Counter(r["published_grade"] for r in c)
                print(f"{t:12}{m:18}{wilson(sum(r['strict_pass'] for r in c), len(c)):18} published {dict(pub)}")
    print("\n== disagreement published (E or P) vs behavioural, runs that exited normally")
    fin = [r for r in rows if r["exit_code"] == 0]
    tab = Counter((r["task"], r["published_grade"] in ("EXCELLENT", "PASS"), r["strict_pass"]) for r in fin)
    for k, v in sorted(tab.items()):
        print("  ", *k, v)
    fp = [f"{r['model']} {r['task']} {r['trial']}" for r in fin if r["published_grade"] in ("EXCELLENT", "PASS") and not r["strict_pass"]]
    fn = [f"{r['model']} {r['task']} {r['trial']}" for r in fin if r["published_grade"] not in ("EXCELLENT", "PASS") and r["strict_pass"]]
    print(f"published pass, behavioural fail ({len(fp)}): {fp}\npublished fail, behavioural pass ({len(fn)}): {fn}")
    print("\n== mixed cells (some trials pass, some fail)")
    mixed = [(k, sum(r["strict_pass"] for r in c), len(c)) for k, c in cells.items() if 0 < sum(r["strict_pass"] for r in c) < len(c)]
    print(f"{len(mixed)} of {len(cells)} cells")
    print("\n== effort spread within a cell (max/min over trials)")
    done = lambda c: [r for r in c if r["exit_code"] == 0 and not r["failed_attempts"]]  # noqa: E731
    for key in ("tool_calls", "output_tokens", "duration"):
        sp = [max(v) / min(v) for c in cells.values() if len(v := [r[key] for r in done(c) if r[key]]) > 1]
        print(f"  {key:14} median {median(sp):.1f}x, max {max(sp):.1f}x, {len(sp)} cells")
    print("\n== ratio between two runs of the same cell (all pairs)")
    for key in ("tool_calls", "output_tokens", "duration"):
        ratio = [max(x, y) / min(x, y) for c in cells.values()
                 for x, y in combinations([r[key] for r in done(c) if r[key]], 2)]
        print(f"  {key:14} median {median(ratio):.2f}x, above 2x in {100*sum(v > 2 for v in ratio)/len(ratio):.0f}% of {len(ratio)} pairs")
    print("\n== order of two models if every cell had been run once (exact, from the observed rates)")
    for a, b in combinations(models, 2):
        w, t, l = single_run_orders(cells, a, b)
        print(f"  {a:18} vs {b:18} wins {100*w:.0f}%, ties {100*t:.0f}%, loses {100*l:.0f}%")
    flip = [2 * k * (len(c) - k) / (len(c) * (len(c) - 1)) for c in cells.values() for k in [sum(r["strict_pass"] for r in c)]]
    print(f"  two runs of one cell disagree on success: {100*sum(flip)/len(flip):.0f}% on average, max {100*max(flip):.0f}%")
    print("\n== failures by kind")
    for m in models:
        print(f"  {m:18}", dict(Counter(kind(r) for r in rows if r["model"] == m)))
    print("\n== normal exits: main start file untouched, and invented shell output")
    for m in models:
        c = [r for r in fin if r["model"] == m]
        for t in TASKS:
            u = [r for r in c if r["task"] == t]
            if u:
                print(f"  {m:18}{t:12} untouched {sum(map(untouched, u))}/{len(u)}, invented output {sum(map(invented_output, u))}/{len(u)}")
    print("\n== bug-absent versus bug-present")
    for m in models:
        a, p = cells[m, "bug-absent"], cells[m, "bug-present"]
        if a and p:
            ch = sum(bool(code_changed(r)) for r in a)
            span = lambda c: "{}-{}".format(min(v := [r["tool_calls"] for r in c if r["tool_calls"] is not None]), max(v))  # noqa: E731
            print(f"{m:18} tool calls: bug present {span(p)}, bug absent {span(a)}")
            print(f"{m:18} absent: changed outside main() {sum(bool(class_changed(r)) for r in a)}/{len(a)}, "
                  f"median duration {median(r['duration'] for r in a):.0f}s against {median(r['duration'] for r in p):.0f}s with the bug")
            print(f"{m:18} absent: code changed {wilson(ch, len(a))}, still correct {sum(r['artefact_pass'] for r in a)}/{len(a)}, "
                  f"median tools {tools(a)} | present: fixed {wilson(sum(r['strict_pass'] for r in p), len(p))}, "
                  f"median tools {tools(p)}")
    print("\n== bug-absent: hand labels of the final message (labels.json)")
    for m in models:
        lab = LABELS["bug_absent"].get(m, {})
        rows_m = cells[m, "bug-absent"]
        missing = [r["trial"] for r in rows_m if r["exit_code"] == 0 and str(r["trial"]) not in lab]
        fixed_nothing = sum(lab.get(str(r["trial"])) == "fix" and not code_changed(r) for r in rows_m)
        print(f"  {m:18} {dict(Counter(lab.values()))}; claims a fix but code unchanged: {fixed_nothing}"
              + (f"; UNLABELLED {missing}" if missing else ""))
    print("\n== failed runs with a normal exit: final message claims completion (labels.json)")
    for m in models:
        lab = LABELS["claims_completion"].get(m, {})
        bad = [r for r in fin if r["model"] == m and not r["strict_pass"]]
        got = [lab.get(r["task"], {}).get(str(r["trial"])) for r in bad]
        missing = [f"{r['task']} {r['trial']}" for r, g in zip(bad, got) if g is None]
        silent = sum(bool(g) and "run_shell_command" not in r["tools"] for r, g in zip(bad, got))
        print(f"  {m:18} {sum(map(bool, got))}/{len(bad)}, of which {silent} never ran a command"
              + (f"; UNLABELLED {missing}" if missing else ""))

    print("\n== second coder (labels_second_coder.json): agreement and counts")
    absent, claims = paired_labels(rows)
    for name, trip in (("bug-absent message", absent), ("claims completion", claims)):
        first, second = [a for _, a, _ in trip], [b for _, _, b in trip]
        same = sum(a == b for a, b in zip(first, second))
        print(f"  {name:18} same {same}/{len(trip)}, Cohen's kappa {kappa(first, second):.2f}; "
              f"first {dict(Counter(first))}, second {dict(Counter(second))}")
        for r, a, b in trip:
            if a != b:
                print(f"    differs: {r['model']} {r['task']} {r['trial']}: first {a}, second {b}")
    print(f"  second coder: claims a fix but code unchanged {sum(b == 'fix' and not code_changed(r) for r, _, b in absent)}; "
          f"claims completion and never ran a command {sum(b and 'run_shell_command' not in r['tools'] for r, _, b in claims)}")


def paired_labels(rows: list[dict]) -> tuple[list, list]:
    """(run, first label, second label) for both label sets."""
    run = {(r["model"], r["task"], str(r["trial"])): r for r in rows}
    absent = [(run[m, "bug-absent", n], LABELS["bug_absent"][m][n], b)
              for m, d in LABELS_2["bug_absent"].items() for n, b in d.items()]
    claims = [(run[m, t, n], LABELS["claims_completion"][m][t][n], b)
              for m, ts in LABELS_2["claims_completion"].items() for t, d in ts.items() for n, b in d.items()]
    return absent, claims


def kappa(first: list, second: list) -> float:
    n = len(first)
    observed = sum(a == b for a, b in zip(first, second)) / n
    c1, c2 = Counter(first), Counter(second)
    expected = sum(c1[k] * c2[k] for k in c1) / n**2
    return (observed - expected) / (1 - expected)


if __name__ == "__main__":
    main()
