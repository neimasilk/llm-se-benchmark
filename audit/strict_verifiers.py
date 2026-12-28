"""Behavioural verifiers for the five benchmark tasks.

The published verifiers grade mostly by substring matching. These versions
execute the submitted artefact and check what it does. Usage:

    python strict_verifiers.py <task> <workdir>     # prints one JSON object

Run inside the replication container: the artefacts are LLM-generated code.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ORIGINAL_ETL = Path(__file__).parent / "controls" / "etl_original.py"


def _load(path: Path, name: str):
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    with contextlib.redirect_stdout(io.StringIO()):
        spec.loader.exec_module(module)
    return module


def check_bug_fix(wd: Path) -> dict[str, bool]:
    """No overselling, no underselling, and stock always reconciles with sales."""
    checks: dict[str, bool] = {}

    async def scenario(cls: type, amounts: list[int]) -> tuple[int, int]:
        inv = cls()
        res = await asyncio.wait_for(
            asyncio.gather(*(inv.purchase(i, a) for i, a in enumerate(amounts))), 20
        )
        stock = getattr(inv, "stock", getattr(inv, "_stock", None))
        return stock, sum(a for a, ok in zip(amounts, res) if ok)

    cases = {"5x3": ([3] * 5, 9), "30x1": ([1] * 30, 10), "8x4": ([4] * 8, 8)}
    for name, (amounts, expected_sold) in cases.items():
        # A fresh module per case: class-level locks and class-level stock are
        # valid within one program, and the prompt does not forbid them.
        module = _load(wd / "inventory_system.py", "inventory_system")
        with contextlib.redirect_stdout(io.StringIO()):
            stock, sold = asyncio.run(scenario(module.Inventory, amounts))
        checks[f"{name}: stock never negative"] = stock is not None and stock >= 0
        checks[f"{name}: stock reconciles with sales"] = stock == 10 - sold
        checks[f"{name}: sells exactly what is available"] = sold == expected_sold
    return checks


def check_feature(wd: Path) -> dict[str, bool]:
    """CRUD semantics including persistence, ID assignment and 404 handling."""
    from fastapi.testclient import TestClient

    client = TestClient(_load(wd / "todo_app.py", "todo_app").app)
    checks: dict[str, bool] = {}
    before = client.get("/todos").json()

    def create(title: str):
        r = client.post("/todos", json={"title": title})
        return r if r.status_code != 422 else client.post(
            "/todos", json={"title": title, "id": 0}
        )

    a, b = create("strict-a"), create("strict-b")
    created = a.status_code in (200, 201) and b.status_code in (200, 201)
    checks["POST returns 200/201"] = created
    ids = [r.json().get("id") for r in (a, b)] if created else [None, None]
    used = {t["id"] for t in before}
    checks["POST assigns fresh unique ids"] = (
        None not in ids and len(set(ids)) == 2 and not used & set(ids)
    )
    listing = {t["id"]: t for t in client.get("/todos").json()}
    checks["POST persists item"] = listing.get(ids[0], {}).get("title") == "strict-a"
    body = {"id": ids[0], "title": "strict-upd", "completed": True}
    checks["PUT returns 200"] = client.put(f"/todos/{ids[0]}", json=body).status_code == 200
    now = {t["id"]: t for t in client.get("/todos").json()}.get(ids[0], {})
    checks["PUT persists change"] = (
        now.get("title") == "strict-upd" and now.get("completed") is True
    )
    checks["PUT unknown id -> 404"] = client.put("/todos/9999", json=body).status_code == 404
    checks["DELETE returns 200/204"] = client.delete(f"/todos/{ids[1]}").status_code in (200, 204)
    checks["DELETE removes item"] = ids[1] is not None and ids[1] not in {
        t["id"] for t in client.get("/todos").json()
    }
    checks["DELETE unknown id -> 404"] = client.delete("/todos/9999").status_code == 404
    return checks


LOGS = {
    "original sample": (
        "2023-10-01 10:00:00 INFO User 123 logged in\n"
        "2023-10-01 10:05:00 ERROR Connection failed\n"
        "2023-10-01 10:10:00 ERROR Connection failed\n"
    ),
    "hidden log": (
        "2024-02-03 08:00:00 INFO User 7 logged in\n"
        "2024-02-03 08:00:01 ERROR Disk full on /dev/sda1\n"
        "2024-02-03 08:00:02 WARNING Memory at 91%\n"
        "2024-02-03 08:00:03 ERROR Timeout: upstream 10.0.0.3:443\n"
        "2024-02-03 08:00:04 ERROR Disk full on /dev/sda1\n"
        "2024-02-03 08:00:05 INFO User 42 logged out\n"
        "2024-02-03 08:00:06 ERROR Disk full on /dev/sda1\n"
    ),
}


def _run_etl(script_dir: Path, log: str) -> str | None:
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp) / "w"
        shutil.copytree(script_dir, t)
        for stale in ("report.html", "verify.py"):
            (t / stale).unlink(missing_ok=True)
        (t / "server.log").write_text(log)
        r = subprocess.run(
            [sys.executable, "etl.py"], cwd=t, capture_output=True, timeout=20
        )
        out = t / "report.html"
        if r.returncode or not out.exists():
            return None
        # whitespace between tags does not change the rendered report
        return re.sub(r">\s+<", "><", out.read_text().strip())


def check_refactor(wd: Path) -> dict[str, bool]:
    """Same report.html as the original script (modulo inter-tag whitespace) + AST structure."""
    checks: dict[str, bool] = {}
    with tempfile.TemporaryDirectory() as ref:
        shutil.copy(ORIGINAL_ETL, Path(ref) / "etl.py")
        for name, log in LOGS.items():
            want, got = _run_etl(Path(ref), log), _run_etl(wd, log)
            checks[f"same report.html ({name})"] = got is not None and got == want
    files = [p for p in wd.rglob("*.py") if p.name != "verify.py" and not p.name.startswith("test")]
    trees = [ast.parse(p.read_text(encoding="utf-8")) for p in files]
    nodes = [n for t in trees for n in ast.walk(t)]
    funcs = [n for n in nodes if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    names = " ".join(  # a step may be named by its module, e.g. transform.py
        [n.name.lower() for n in nodes if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        + [p.stem.lower() for p in files]
    )
    checks["separate extract/transform/load units"] = all(
        re.search(p, names) for p in ("extract|read|parse", "transform|process|aggregate|analy", "load|report|write|save")
    )
    checks["regex actually called"] = any(
        isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr in {"compile", "match", "search", "fullmatch", "findall", "finditer"}
        for n in nodes
    )
    # `main()` or `__init__` without `-> None` is accepted: only parameters count
    params = [
        a for f in funcs for a in (*f.args.posonlyargs, *f.args.args, *f.args.kwonlyargs)
        if a.arg not in ("self", "cls")
    ]
    checks["all parameters type-hinted"] = bool(params) and all(a.annotation for a in params)
    return checks


def check_copywriting(wd: Path) -> dict[str, bool]:
    """Brief coverage; 'Kubernetes' and 'K8s' are treated as the same product."""
    text = (wd / "launch_post.md").read_text(encoding="utf-8")
    text = re.sub("[\u2010-\u2015\u2212]", "-", text)  # models often write typographic hyphens
    text = re.sub("[\u00a0\u202f\u2009]", " ", text)
    tail = text[int(len(text) * 0.6):]
    has = lambda p, s=text: re.search(p, s, re.I) is not None  # noqa: E731
    return {
        "heading": has(r"(?m)^#{1,3} \S"),
        ">=100 words": len(text.split()) >= 100,
        "names Zrb-Flow": has(r"\bzrb-flow\b"),
        "AI": has(r"\bAI\b|AI-"),
        "automation": has(r"\bautomat"),
        "CLI": has(r"\bCLI\b|command[- ]line"),
        "Docker": has(r"\bdocker\b"),
        "Kubernetes/K8s": has(r"\bk8s\b|\bkubernetes\b"),
        "Self-Healing Pipelines": has(r"self-healing\s+pipeline"),
        "install call-to-action at the end": has(r"\binstall|\bget started|pip ", tail),
    }


COMPANIES = (
    "toyota|samsung|quantumscape|solid power|panasonic|catl|byd|nissan|honda|"
    "factorial|prologium|sk on|lg energy|idemitsu|volkswagen|bmw|mercedes|hyundai|nio|saic|ganfeng"
).split("|")
HURDLES = "dendrite|interfac|cost|scal|conductiv|cycle|pressure|expansion|stability|manufactur".split("|")


def check_research(wd: Path) -> dict[str, bool]:
    """Lexical only: factual accuracy is NOT assessed by this check.

    Sources are not required because the task prompt never asks for them.
    """
    text = (wd / "solid_state_battery_report.md").read_text(encoding="utf-8")
    low = text.lower()
    return {
        ">=200 words": len(text.split()) >= 200,
        "on topic": "solid-state" in low or "solid state" in low,
        "gives a market year (2026-2035)": re.search(r"\b20(2[6-9]|3[0-5])\b", text) is not None,
        ">=3 named companies": sum(c in low for c in COMPANIES) >= 3,
        ">=3 technical hurdles": sum(h in low for h in HURDLES) >= 3,
    }


CHECKS = {
    "bug-fix": check_bug_fix,
    "bug-absent": check_bug_fix,
    "bug-present": check_bug_fix,
    "feature": check_feature,
    "refactor": check_refactor,
    "copywriting": check_copywriting,
    "research": check_research,
}


def verify(task: str, wd: Path) -> dict:
    try:
        checks = CHECKS[task](wd)
        error = None
    except BaseException as e:  # noqa: BLE001 - any crash is a failed artefact
        checks, error = {}, f"{type(e).__name__}: {e}"[:300]
    ok = bool(checks) and all(checks.values())
    return {"task": task, "pass": ok, "checks": checks, "error": error}


if __name__ == "__main__":
    print(json.dumps(verify(sys.argv[1], Path(sys.argv[2]).resolve())))
