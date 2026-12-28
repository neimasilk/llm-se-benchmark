"""Repeated-trial replication on local open-weight models.

    python replicate.py --models qwen3-14b-32k gemma4-12b-32k --trials 10 --jobs 1

Protocol
* every run gets a fresh container that sees only its own workdir;
* containers sit on an internal Docker network whose only exit is a relay to
  Ollama, so agents cannot read other runs' logs, the repository or the web;
* a (model, task, trial) cell is executed once. Finished cells are skipped on
  restart whatever their outcome; failures are never retried;
* the framework is the revision used for the published 55 runs.

The research task is left out: it needs a commercial search API and its
verifier cannot assess factual accuracy.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHALLENGES = HERE.parents[1] / "challenges"
AUDIT = HERE.parent / "audit"
IMAGE = "zrb-replication:2.0.15"
NET, RELAY = "zrb-replication", "zrb-replication-relay"
HOST = "ollama.internal"  # Ollama rejects unknown Host headers; *.internal is allowed
OUT = HERE / "runs.jsonl"
LOGS = HERE / "logs"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
OWN_CALL = re.compile(r"^ {2}🧰 [^|]*\| (\w+)", re.M)
ATTEMPT = re.compile(r"chat-process .*?Attempt \d/3 failed")
USAGE = re.compile(
    r"^ {2}💸 \(Requests: (\d+) \| Tool Calls: (\d+) \| Total: \d+\) Input: (\d+) .*?Output: (\d+)", re.M
)
# task -> (published challenge supplying instruction + verifier, start files)
TASKS = {
    "bug-present": ("bug-fix", HERE / "tasks/bug-present"),
    "bug-absent": ("bug-fix", HERE / "tasks/bug-absent"),
    "feature": ("feature", CHALLENGES / "feature/workdir"),
    "refactor": ("refactor", CHALLENGES / "refactor/workdir"),
    "copywriting": ("copywriting", CHALLENGES / "copywriting/workdir"),
}
lock = threading.Lock()


def docker(*args: str, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def start_network(port: int) -> None:
    docker("network", "create", "--internal", NET)
    docker("rm", "-f", RELAY)
    r = docker("run", "-d", "--name", RELAY, "-e", "TARGET_HOST=host.docker.internal", "-e", f"TARGET_PORT={port}",
               "-v", f"{HERE / 'relay.py'}:/relay.py:ro", IMAGE, "python", "/relay.py")
    if r.returncode:
        sys.exit(r.stderr)
    docker("network", "connect", "--alias", HOST, NET, RELAY)


def warm_up(model: str, port: int) -> None:
    """Load the model first so that disk time does not count as run time."""
    body = json.dumps({"model": model, "keep_alive": "60m"}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/generate", body, {"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=600).read()


def grade(task: str, workdir: Path) -> tuple[str, dict]:
    code = (
        "import json,sys;sys.path.insert(0,'/audit');from pathlib import Path;import regrade as r;"
        f"w=Path('/work');print(json.dumps([r.published({TASKS[task][0]!r},w),r.strict({task!r},w)]))"
    )
    r = docker("run", "--rm", "--network", "none", "-v", f"{AUDIT}:/audit:ro", "-v", f"{CHALLENGES}:/challenges:ro",
               "-v", f"{workdir}:/work:ro", "-e", "PYTHONDONTWRITEBYTECODE=1", IMAGE, "python", "-c", code)
    return tuple(json.loads(r.stdout.strip().splitlines()[-1])) if r.returncode == 0 else ("ERROR", {"pass": False, "error": r.stderr[-300:]})


def run(model: str, task: str, trial: int, timeout: int) -> None:
    challenge, start = TASKS[task]
    tmp = Path(tempfile.mkdtemp(prefix="zrbrep-"))
    work = tmp / "work"
    shutil.copytree(start, work, ignore=shutil.ignore_patterns(".gitkeep"))
    for p in work.rglob("*"):  # Windows checkouts may carry CRLF; the original runs had LF
        if p.is_file():
            p.write_bytes(p.read_bytes().replace(b"\r\n", b"\n"))
    prompt = (CHALLENGES / challenge / "instruction.md").read_text(encoding="utf-8").strip()
    name = re.sub(r"[^a-z0-9-]", "-", f"rep-{model}-{task}-{trial}".lower())
    env = {
        "OLLAMA_BASE_URL": f"http://{HOST}:11434/v1", "OLLAMA_API_KEY": "local",
        "ZRB_LLM_SHOW_TOOL_CALL_RESULT": "true", "ZRB_LLM_SHOW_TOOL_CALL_DETAIL": "true",
        "ZRB_LLM_MAX_REQUEST_PER_MINUTE": "100000", "ZRB_LLM_MAX_TOKENS_PER_MINUTE": "100000000",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    cmd = ["run", "--rm", "--name", name, "--network", NET, "--memory", "2g", "--pids-limit", "256",
           "-v", f"{work}:/work", "-w", "/work", *(x for k, v in env.items() for x in ("-e", f"{k}={v}")),
           IMAGE, "zrb", "chat", "--model", f"ollama:{model}", "--interactive", "false", "--yolo", "true",
           "--message", prompt]
    t0 = time.time()
    try:
        r = docker(*cmd, timeout=timeout)
        out, code = r.stdout + r.stderr, r.returncode
        final = ANSI.sub("", r.stdout).strip()
    except subprocess.TimeoutExpired as e:
        docker("kill", name)
        text = [x.decode("utf-8", "replace") if isinstance(x, bytes) else x or "" for x in (e.stdout, e.stderr)]
        out, code, final = "".join(text), 124, ""
    duration = time.time() - t0
    log = ANSI.sub("", out)
    calls = OWN_CALL.findall(log)
    usage = [tuple(map(int, m)) for m in USAGE.findall(log)]
    published, strict = grade(task, work)
    if code:  # same rule as the released runner: non-zero exit is never a success
        published = "TIMEOUT" if code == 124 else "EXECUTION_FAILED"
    files = {p.relative_to(work).as_posix(): p.read_text(encoding="utf-8", errors="replace")
             for p in work.rglob("*") if p.is_file() and p.stat().st_size < 60000}
    LOGS.mkdir(exist_ok=True)
    (LOGS / f"{name}.log").write_text(log, encoding="utf-8")
    row = {
        "model": model, "task": task, "trial": trial, "exit_code": code, "duration": round(duration, 1),
        "published_grade": published, "strict_pass": bool(strict["pass"]) and code == 0,
        "artefact_pass": bool(strict["pass"]),
        "strict_failed": [k for k, v in strict.get("checks", {}).items() if not v], "strict_error": strict.get("error"),
        "tool_calls": len(calls), "requests": sum(u[0] for u in usage) if usage else None,
        "input_tokens": sum(u[2] for u in usage) if usage else None,
        "output_tokens": sum(u[3] for u in usage) if usage else None,
        # The framework retries up to three times inside one run; its usage line covers the last attempt only.
        "failed_attempts": len(ATTEMPT.findall(log)),
        "tools": calls, "final_message": final[-3000:], "files": files,
    }
    with lock:
        with OUT.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{model:18}{task:12}#{trial:<3}{published:17}strict={row['strict_pass']!s:6}{duration:6.0f}s "
              f"tools={len(calls)} {row['strict_failed'] or ''} {row['strict_error'] or ''}", flush=True)
    shutil.rmtree(tmp, ignore_errors=True)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument("--tasks", nargs="+", default=list(TASKS))
    p.add_argument("--trials", type=int, default=10)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--timeout", type=int, default=600)
    p.add_argument("--port", type=int, default=11434)
    p.add_argument("--out", type=Path, default=HERE / "runs.jsonl")
    a = p.parse_args()
    global OUT, LOGS
    OUT, LOGS = a.out.resolve(), a.out.resolve().parent / "logs"
    done = set()
    if OUT.exists():
        done = {(r["model"], r["task"], r["trial"]) for r in map(json.loads, OUT.read_text(encoding="utf-8").splitlines())}
    start_network(a.port)
    try:
        for model in a.models:  # one model in VRAM at a time; tasks interleaved by trial
            cells = [(model, t, i) for i in range(1, a.trials + 1) for t in a.tasks if (model, t, i) not in done]
            if not cells:
                continue
            warm_up(model, a.port)
            with ThreadPoolExecutor(a.jobs) as pool:
                list(pool.map(lambda c: run(*c, a.timeout), cells))
    finally:
        docker("rm", "-f", RELAY)
    print("REPLICATION COMPLETE", flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
