# Repeated-trial replication on local models

One run = one fresh container that sees only its own work directory. The
container network is internal; its single exit is `relay.py`, which forwards to
the Ollama server on the host. Agents have no web access and cannot see other
runs. Each (model, task, trial) cell runs once and failures are kept.

## Files

| Path | Content |
|---|---|
| `Dockerfile` | Image `zrb-replication:2.0.15` with the framework revision of the original study |
| `replicate.py` | Runner; appends one JSON object per run to `runs.jsonl` |
| `regrade_runs.py` | Grades the stored files of every run again |
| `analyze_replication.py`, `figure.py` | Statistics and figure for the paper |
| `relay.py` | TCP relay between the internal network and Ollama |
| `tasks/bug-absent` | Start file of the original study (the lock is already there) |
| `tasks/bug-present` | The same file with the lock removed |
| `labels.json` | First labels of final messages (one pass by an AI coding agent); used in the paper |
| `labels_second_coder.json` | The same messages labelled by a human (second author), blind to model and first label |
| `runs.jsonl` | Results: grades, telemetry, final message, and final files of every run |
| `logs/` | Full terminal logs |

## Notes on the data

- `tool_calls` counts the agent's own markers in the log. The framework's usage
  line covers only the last of up to three internal attempts, so token fields
  are partial when `failed_attempts > 0`.
- The runner was stopped once, after 14 runs, because it lost the log of runs
  that hit the time limit. The outcome of the one affected run
  (qwen2.5-7b-32k, feature, trial 1) is kept, with `tool_calls: null`. Two runs
  in progress at that moment had no recorded outcome and were started again.
- `regrade_runs.py` grades every stored run again. We used it after correcting
  five rules in the behavioural verifiers that rejected valid submissions
  (class-level lock, class-level stock, typographic hyphens, ETL steps named by
  module, status 201 for creation).
- The runner was interrupted four more times, always for technical reasons: after
  50 runs, because gpt-oss did not load with two parallel slots; after 105 and
  112 runs, because of host memory (the model server's prompt cache, then a
  memory guard that was set too strictly); and after 152 runs, because the
  server keeps up to 32 context checkpoints of 320 MB each for Gemma 4 in host
  memory. We turned the prompt cache off (`LLAMA_ARG_CACHE_RAM=0`) and limited
  the checkpoints (`LLAMA_ARG_CTX_CHECKPOINTS=3`). Both only avoid repeated
  prompt processing. Runs without a recorded outcome were started again; no
  recorded run was repeated.
- qwen2.5-7b-32k ran with two parallel jobs. The larger models ran with one
  (`--jobs 1`, `OLLAMA_NUM_PARALLEL=1`), because two contexts of gpt-oss do not
  fit in 16 GB. Do not compare durations between models.
- `exit_code` 124 means the 10-minute limit was reached.

## Reproduce

```bash
# from the zrb repository root
mkdir ctx && git archive HEAD src pyproject.toml README.md | tar -x --one-top-level=ctx/zrb
cp llm-challenges/experiment/replication/Dockerfile ctx/
docker build -t zrb-replication:2.0.15 ctx

# 32k-context variants (the framework prompt alone exceeds Ollama's 4k default)
printf 'FROM qwen3:14b\nPARAMETER num_ctx 32768\nPARAMETER num_predict 8192\n' > Modelfile
ollama create qwen3-14b-32k -f Modelfile        # likewise for the other models

python replicate.py --trials 10 --jobs 2 --models qwen2.5-7b-32k
python replicate.py --trials 10 --jobs 1 --models gpt-oss-20b-32k qwen3-14b-32k gemma4-12b-32k
python regrade_runs.py
python analyze_replication.py
python figure.py
```

Base models: `qwen2.5:7b-instruct` (845dbda0ea48), `qwen3:14b` (bdbd181c33f2),
`gpt-oss:20b` (17052f91a42e), `gemma4:12b` (6114515d63c1); Ollama 0.40.25;
NVIDIA RTX 4080 16 GB.
