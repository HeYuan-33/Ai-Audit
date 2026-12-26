"""批量评估运行器。

流程：
    1. 加载标注数据集（可 --limit 取子集，控制耗时/成本）；
    2. 预装所需 solc 版本；
    3. 对每个“配置”跑一遍：对每个合约按 pragma 选 solc → 审计 → 与标准答案比对；
    4. 聚合出 查全率 / 精确率 / F1 / 每合约平均误报，输出表格 + JSON。

配置示例：
    - slither        ：纯确定性（全量便宜）
    - slither+llm+rag：加 LLM 加 RAG（子集，与静态结果配对比较）
    - slither+llm     ：加 LLM 但关 RAG（子集，对照 RAG 的作用）

用法：
    python -m auditor.evaluation.runner --limit 80 --llm-limit 20
"""

from __future__ import annotations

import argparse
import json
import time
import random
from dataclasses import asdict, dataclass
from pathlib import Path

from ..config import load_llm_config
from ..dataset import LabeledContract, load_all
from ..pipeline import audit
from .matcher import Counts, LINE_TOLERANCE, evaluate_contract
from .solc import prepare_versions, resolve_for_file

RESULTS_DIR = Path(__file__).resolve().parents[3] / "eval_results"


@dataclass
class ConfigResult:
    name: str
    analyzed: int
    failed: int
    tp: int
    fp: int
    fn: int
    recall: float
    precision: float
    f1: float
    fp_per_contract: float
    fdr: float | None
    seconds: float


def _summarize(name: str, rows: list[dict], paired: set[str]) -> ConfigResult:
    total = Counts()
    seconds = 0.0
    for row in rows:
        if row["path"] in paired:
            total += Counts(**row["counts"])
            seconds += row["seconds"]
    n = len(paired)
    return ConfigResult(
        name=name, analyzed=n, failed=sum("counts" not in row for row in rows),
        tp=total.tp, fp=total.fp, fn=total.fn, recall=round(total.recall, 4),
        precision=round(total.precision, 4), f1=round(total.f1, 4),
        fp_per_contract=round(total.fp / n, 4),
        fdr=round(total.fp / (total.tp + total.fp), 4) if total.tp + total.fp else None,
        seconds=round(seconds, 1),
    )


def _measure(contract: LabeledContract, llm: bool, rag: bool) -> dict:
    row = {"path": contract.path}
    start = time.monotonic()
    try:
        version = resolve_for_file(contract.abs_path)
        row["solc"] = version
        report = audit(str(contract.abs_path), solc_version=version, use_llm=llm,
                       use_rag=rag, slither_only=True)
        row.update(tools=report.tools_run, rag_used=report.rag_used)
        if "slither" not in report.tools_run:
            row["excluded"] = "static_failed"
        elif llm and not report.llm_used:
            row["excluded"] = "llm_unavailable"
        elif rag and not report.rag_used:
            row["excluded"] = "rag_unavailable"
        else:
            row["counts"] = asdict(evaluate_contract(report.findings, contract))
    except Exception as exc:
        row["excluded"] = type(exc).__name__
    row["seconds"] = round(time.monotonic() - start, 3)
    return row


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="批量基准评测")
    p.add_argument("--limit", type=int, default=80, help="确定性评估用的合约数上限")
    p.add_argument("--llm-limit", type=int, default=15, help="LLM 对比实验用的子集大小（控制成本）")
    p.add_argument("--no-llm", action="store_true", help="只跑纯 Slither，不做 LLM 对比")
    p.add_argument("--dataset", choices=["all", "smartbugs", "solidifi"], default="smartbugs",
                   help="用哪个数据集评估（默认 smartbugs：自然漏洞、指标更干净）")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args(argv)

    if args.limit <= 0 or (not args.no_llm and args.llm_limit <= 0):
        p.error("样本数必须大于零。")
    contracts = [c for c in load_all() if (args.dataset == "all" or c.dataset == args.dataset)
                 and any(v.lines for v in c.vulns)]
    if not contracts:
        p.error("没有找到带行号的标注样本，请检查所选数据集。")
    model = None
    if not args.no_llm:
        config = load_llm_config()
        if not config.is_ready:
            p.error("增强组需要配置模型服务。仅评估静态模式时使用 --no-llm。")
        model = {"provider": config.provider, "name": config.model, "temperature": config.temperature}
    sample = random.Random(args.seed).sample(contracts, min(len(contracts), args.limit))
    subset = sample[:args.llm_limit]
    prepare_versions([resolve_for_file(c.abs_path) for c in sample if c.abs_path.exists()])
    static = [_measure(c, False, False) for c in sample]
    groups = {"slither": static}
    if not args.no_llm:
        groups = {
            "slither(subset)": static[:len(subset)],
            "slither+llm+rag": [_measure(c, True, True) for c in subset],
            "slither+llm": [_measure(c, True, False) for c in subset],
        }
    successes = [{r["path"] for r in rows if "counts" in r} for rows in groups.values()]
    paired = set.intersection(*successes)
    RESULTS_DIR.mkdir(exist_ok=True)
    details = {"dataset": args.dataset, "seed": args.seed, "model": model,
               "line_tolerance": LINE_TOLERANCE, "paired": sorted(paired), "groups": groups,
               "extra_static": [] if args.no_llm else static[len(subset):]}
    if not paired:
        (RESULTS_DIR / "failed_run.json").write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
        p.error("没有共同成功的样本，原因见 failed_run.json，未覆盖上次指标。")
    (RESULTS_DIR / "samples.json").write_text(json.dumps(details, ensure_ascii=False, indent=2), encoding="utf-8")
    results = [_summarize(name, rows, paired) for name, rows in groups.items()]
    _report(results)
    return 0


def _report(results: list[ConfigResult]) -> None:
    print("\n" + "=" * 78)
    print("评估结果")
    print("=" * 78)
    header = f"{'配置':<20}{'合约':>6}{'查全率':>10}{'精确率':>10}{'F1':>8}{'FDR':>10}{'误报/合约':>12}{'耗时s':>8}"
    print(header)
    print("-" * 78)
    for r in results:
        print(
            f"{r.name:<20}{r.analyzed:>6}{r.recall:>10.3f}{r.precision:>10.3f}"
            f"{r.f1:>8.3f}{str(r.fdr):>10}{r.fp_per_contract:>12.3f}{r.seconds:>8.1f}"
        )

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / "metrics.json"
    out.write_text(
        json.dumps([asdict(r) for r in results], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n已保存指标：{out}")


if __name__ == "__main__":
    raise SystemExit(main())
