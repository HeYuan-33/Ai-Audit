"""把评估指标画成对比图（matplotlib）。

读取 eval_results/metrics.json，生成两张对比图放进 eval_results/：
    comparison.png  —— 各配置的 Recall / Precision / F1 分组柱状图
    fp_rate.png     —— 各配置的“每合约平均误报数”
这张图直观展示不同配置的检测效果差异，可放进 README 作为基准结果。

用英文标签，避免 matplotlib 缺中文字体导致的方块乱码。
"""

from __future__ import annotations

import json
from pathlib import Path

RESULTS_DIR = Path(__file__).resolve().parents[3] / "eval_results"


def _load() -> list[dict]:
    f = RESULTS_DIR / "metrics.json"
    if not f.exists():
        raise FileNotFoundError(f"找不到 {f}，请先运行 python -m auditor.evaluation.runner")
    return json.loads(f.read_text(encoding="utf-8"))


def plot(results: list[dict] | None = None) -> list[Path]:
    import matplotlib

    matplotlib.use("Agg")  # 无界面后端，直接存文件
    import matplotlib.pyplot as plt

    results = results or _load()
    if any(r["name"] == "slither(subset)" for r in results):
        results = [r for r in results if r["name"] != "slither"]
    names = [r["name"] for r in results]
    x = range(len(names))
    outputs: list[Path] = []

    # 图 1：Recall / Precision / F1 分组柱状图
    fig, ax = plt.subplots(figsize=(max(7, len(names) * 1.6), 5))
    width = 0.26
    metrics = [("recall", "Recall"), ("precision", "Precision"), ("f1", "F1")]
    for i, (key, label) in enumerate(metrics):
        vals = [r[key] for r in results]
        bars = ax.bar([xi + (i - 1) * width for xi in x], vals, width, label=label)
        for b, v in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, v + 0.01, f"{v:.2f}",
                    ha="center", va="bottom", fontsize=8)
    ax.set_xticks(list(x))
    ax.set_xticklabels(names, rotation=15, ha="right", fontsize=9)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Score")
    ax.set_title("Detection Quality by Configuration")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    p1 = RESULTS_DIR / "comparison.png"
    fig.savefig(p1, dpi=140)
    outputs.append(p1)

    # 图 2：每合约平均误报
    fig2, ax2 = plt.subplots(figsize=(max(6, len(names) * 1.4), 4.5))
    vals = [r["fp_per_contract"] for r in results]
    bars = ax2.bar(names, vals, color="#d9534f", alpha=0.85)
    for b, v in zip(bars, vals):
        ax2.text(b.get_x() + b.get_width() / 2, v, f"{v:.2f}",
                 ha="center", va="bottom", fontsize=9)
    ax2.set_xticks(list(x), names, rotation=15, ha="right", fontsize=9)
    ax2.set_ylabel("False Positives / Contract")
    ax2.set_title("False Positives per Contract (lower = better)")
    ax2.grid(axis="y", alpha=0.3)
    fig2.tight_layout()
    p2 = RESULTS_DIR / "fp_rate.png"
    fig2.savefig(p2, dpi=140)
    outputs.append(p2)

    return outputs


if __name__ == "__main__":
    for p in plot():
        print("已生成:", p)
