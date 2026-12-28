"""Figure: outcome of every replication run (filled = pass, open = fail, x = crash)."""

import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
TASKS = ["bug-present", "bug-absent", "feature", "refactor", "copywriting"]
NAMES = {"qwen2.5-7b-32k": "Qwen2.5 7B", "gpt-oss-20b-32k": "gpt-oss 20B",
         "qwen3-14b-32k": "Qwen3 14B", "gemma4-12b-32k": "Gemma 4 12B"}
BLUE, INK, MUTED = "#257de0", "#191919", "#666666"
plt.rcParams.update({"font.family": "sans-serif", "font.size": 8, "pdf.fonttype": 42})

cells = defaultdict(list)
for line in (HERE / "runs.jsonl").read_text(encoding="utf-8").splitlines():
    r = json.loads(line)
    cells[r["model"], r["task"]].append(r)
models = [m for m in NAMES if any(k[0] == m for k in cells)]
trials = max(len(c) for c in cells.values())

fig, axes = plt.subplots(1, len(models), figsize=(7.0, 1.75), sharey=True)
for ax, m in zip(axes, models):
    for y, t in enumerate(TASKS):
        c = sorted(cells[m, t], key=lambda r: r["trial"])
        for r in c:
            if r["exit_code"]:
                ax.scatter(r["trial"], y, marker="x", s=17, lw=1.1, color=INK)
            else:  # scatter, not plot: some PDF viewers split the small markers of plot
                ax.scatter(r["trial"], y, s=25, lw=1.1, edgecolors=BLUE,
                           facecolors=BLUE if r["strict_pass"] else "white")
        ax.text(trials + 0.9, y, f"{sum(r['strict_pass'] for r in c)}/{len(c)}", va="center", color=INK, fontsize=7.5)
    ax.set_title(NAMES[m], fontsize=8.5, color=INK, loc="left")
    ax.set_xlim(0.2, trials + 3.9)
    ax.set_ylim(len(TASKS) - 0.5, -0.5)
    ax.set_xticks([1, trials], ["trial 1", str(trials)])
    ax.tick_params(length=0, colors=MUTED, labelsize=7)
    for s in ax.spines.values():
        s.set_visible(False)
axes[0].set_yticks(range(len(TASKS)), TASKS, color=INK, fontsize=8)
handles = [
    plt.Line2D([], [], ls="", marker="o", color=BLUE, ms=5, label="pass"),
    plt.Line2D([], [], ls="", marker="o", color=BLUE, mfc="white", mew=1.1, ms=5, label="fail"),
    plt.Line2D([], [], ls="", marker="x", color=INK, mew=1.1, ms=4.2, label="crash or timeout"),
]
fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=7.5, bbox_to_anchor=(0.5, -0.03))
fig.subplots_adjust(left=0.115, right=0.998, top=0.87, bottom=0.24, wspace=0.06)
out = HERE.parent / "paper/figures/replication_outcomes"
fig.savefig(f"{out}.pdf")
fig.savefig(HERE / "replication_outcomes.png", dpi=200)
