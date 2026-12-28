"""Grade every stored run again from the files in runs.jsonl.

    python regrade_runs.py            # report rows whose grade changes
    python regrade_runs.py --write    # also update runs.jsonl (runner must be idle)
"""

from __future__ import annotations

import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from replicate import HERE, grade

RUNS = HERE / "runs.jsonl"


def regrade(row: dict) -> dict:
    with tempfile.TemporaryDirectory(prefix="zrbregrade-") as tmp:
        work = Path(tmp) / "work"
        work.mkdir()
        for name, text in row["files"].items():
            (work / name).parent.mkdir(parents=True, exist_ok=True)
            (work / name).write_text(text, encoding="utf-8", newline="\n")
        published, strict = grade(row["task"], work)
    new = dict(row)
    if row["exit_code"] == 0:
        new["published_grade"] = published
    new["artefact_pass"] = bool(strict["pass"])
    new["strict_pass"] = new["artefact_pass"] and row["exit_code"] == 0
    new["strict_failed"] = [k for k, v in strict.get("checks", {}).items() if not v]
    new["strict_error"] = strict.get("error")
    return new


def main() -> None:
    rows = [json.loads(x) for x in RUNS.read_text(encoding="utf-8").splitlines()]
    with ThreadPoolExecutor(6) as pool:
        new = list(pool.map(regrade, rows))
    changed = 0
    for a, b in zip(rows, new):
        for key in ("published_grade", "strict_pass", "artefact_pass"):
            if a[key] != b[key]:
                changed += 1
                print(a["model"], a["task"], a["trial"], key, a[key], "->", b[key], b["strict_error"] or "")
    print(f"{len(rows)} runs regraded, {changed} fields changed")
    if "--write" in sys.argv:
        RUNS.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in new), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
