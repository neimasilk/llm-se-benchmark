"""Grade controls and the original artefacts with published and strict verifiers.

    python regrade.py       # host: extracts artefacts from git, runs the container

Everything that executes LLM-written code happens inside `zrb-replication:2.0.15`
with networking disabled.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TASKS = ["bug-fix", "feature", "refactor", "copywriting", "research"]
IMAGE = "zrb-replication:2.0.15"
HERE = Path(__file__).resolve().parent


# ---------------------------------------------------------------- container side
def published(task: str, wd: Path) -> str:
    """Run the verifier exactly as released, in a scratch copy of the workdir."""
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "w"
        shutil.copytree(wd, t)
        shutil.copy(f"/challenges/{task}/verify.py", t / "verify.py")
        try:
            r = subprocess.run(
                [sys.executable, "verify.py"], cwd=t, capture_output=True, text=True, timeout=60
            )
        except subprocess.TimeoutExpired:
            return "FAIL"
    for grade in ("EXCELLENT", "PASS"):
        if f"VERIFICATION_RESULT: {grade}" in r.stdout:
            return grade
    return "FAIL"


def strict(task: str, wd: Path) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "w"
        shutil.copytree(wd, t)
        try:
            r = subprocess.run(
                [sys.executable, "/audit/strict_verifiers.py", task, str(t)],
                cwd=t, capture_output=True, text=True, timeout=90,
            )
            return json.loads(r.stdout.strip().splitlines()[-1])
        except (subprocess.TimeoutExpired, IndexError, ValueError) as e:
            return {"task": task, "pass": False, "checks": {}, "error": repr(e)[:300]}


def grade_all(root: Path) -> list[dict]:
    jobs = [(d.parent.parent.name, d.parent.name, d.name, d) for d in root.glob("*/*/*") if d.is_dir()]
    with ThreadPoolExecutor(12) as pool:
        stricts = list(pool.map(lambda j: strict(j[2], j[3]), jobs))
        # the released feature verifier binds a fixed port (8001): keep it serial
        other = {j: pool.submit(published, j[2], j[3]) for j in jobs if j[2] != "feature"}
        serial = {j: published(j[2], j[3]) for j in jobs if j[2] == "feature"}
        pub = {**serial, **{j: f.result() for j, f in other.items()}}
    return [
        {"set": s, "who": w, "task": t, "published": pub[(s, w, t, d)], "strict": st}
        for (s, w, t, d), st in zip(jobs, stricts)
    ]


# --------------------------------------------------------------------- host side
def main() -> None:
    from recount import BASE, PUBLISHED

    tmp = Path(tempfile.mkdtemp(prefix="regrade-"))
    listing = subprocess.run(
        ["git", "ls-tree", "-r", "--full-tree", "--name-only", PUBLISHED, "--", BASE],
        capture_output=True, check=True,
    ).stdout.decode().splitlines()

    def extract(path: str) -> None:
        model, task, _, rest = path[len(BASE) + 1:].split("/", 3)
        dst = tmp / "original" / model.replace(":", "_") / task / rest
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(subprocess.run(["git", "show", f"{PUBLISHED}:{path}"], capture_output=True, check=True).stdout)

    with ThreadPoolExecutor(16) as pool:
        list(pool.map(extract, [p for p in listing if "/workdir/" in p]))
    for kind in ("null", "vacuous", "reference"):
        for task in TASKS:
            shutil.copytree(HERE / "controls" / kind / task, tmp / "controls" / kind / task)
    # Valid submissions that earlier versions of the strict verifiers rejected.
    for task in ("bug-fix", "feature", "refactor", "copywriting"):
        shutil.copytree(HERE / "controls/alternative" / task, tmp / "controls/alternative" / task)
    out = subprocess.run(
        ["docker", "run", "--rm", "--network", "none", "-e", "PYTHONDONTWRITEBYTECODE=1",
         "-v", f"{HERE}:/audit:ro", "-v", f"{HERE.parents[1] / 'challenges'}:/challenges:ro",
         "-v", f"{tmp}:/data:ro", IMAGE, "python", "/audit/regrade.py", "--inside"],
        capture_output=True, text=True, encoding="utf-8",
    )
    if out.returncode:
        sys.exit(out.stderr[-3000:])
    rows = json.loads(out.stdout)
    (HERE / "regrade.json").write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    for r in rows:
        bad = [k for k, v in r["strict"]["checks"].items() if not v]
        print(f"{r['set']:9}{r['who']:36}{r['task']:12}{r['published']:10}"
              f"{'pass' if r['strict']['pass'] else 'FAIL':5}{r['strict']['error'] or ''} {'; '.join(bad)}")


if __name__ == "__main__":
    if "--inside" in sys.argv:
        print(json.dumps(grade_all(Path("/data"))))
    else:
        main()
