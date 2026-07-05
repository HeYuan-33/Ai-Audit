"""批量评估运行器。

流程：
    1. 加载标注数据集（可 --limit 取子集，控制耗时/成本）；
    2. 预装所需 solc 版本；
    3. 对每个“配置”跑一遍：对每个合约按 pragma 选 solc → 审计 → 与标准答案比对；
    4. 聚合出 查全率 / 精确率 / F1 / 每合约平均误报，输出表格 + JSON。

配置示例：
    - slither        ：纯确定性（全量便宜）
    - slither+llm+rag：加 LLM 加 RAG（子集，演示多检出 + 低误报）
    - slither+llm     ：加 LLM 但关 RAG（子集，对照 RAG 的作用）

用法：
    python -m auditor.evaluation.runner --limit 80 --llm-limit 20
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from ..dataset import LabeledContract, load_all
from ..pipeline import audit
from .matcher import Counts, dataset_categories, evaluate_contract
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
    seconds: float


def _run_config(
    name: str,
    contracts: list[LabeledContract],
    relevant: set[str],
    use_llm: bool,
    use_rag: bool,
    comprehensive: bool = True,
    verbose: bool = True,
) -> ConfigResult:
    total = Counts()
    analyzed = 0
    failed = 0
    t0 = time.time()

    for i, c in enumerate(contracts, 1):
        path = c.abs_path
        if not path.exists():
            failed += 1
            continue
        solc_v = resolve_for_file(path)
        try:
            report = audit(
                str(path), solc_version=solc_v, use_llm=use_llm,
                use_rag=use_rag, llm_comprehensive=comprehensive,
            )
        except Exception:
            failed += 1
            continue
        # Slither 没跑成（编译失败等）→ 该合约不计入指标，避免污染
        if "slither" not in report.tools_run:
            failed += 1
            continue

        counts = evaluate_contract(report.findings, c, relevant)
        total += counts
        analyzed += 1
        if verbose and i % 10 == 0:
            print(f"    [{name}] {i}/{len(contracts)}  累计 TP={total.tp} FP={total.fp} FN={total.fn}")

    secs = time.time() - t0
    return ConfigResult(
        name=name,
        analyzed=analyzed,
        failed=failed,
        tp=total.tp,
        fp=total.fp,
        fn=total.fn,
        recall=round(total.recall, 4),
        precision=round(total.precision, 4),
        f1=round(total.f1, 4),
        fp_per_contract=round(total.fp / analyzed, 4) if analyzed else 0.0,
        seconds=round(secs, 1),
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="批量基准评测")
    p.add_argument("--limit", type=int, default=80, help="确定性评估用的合约数上限")
    p.add_argument("--llm-limit", type=int, default=15, help="LLM 对比实验用的子集大小（控制成本）")
    p.add_argument("--no-llm", action="store_true", help="只跑纯 Slither，不做 LLM 对比")
    p.add_argument("--dataset", choices=["all", "smartbugs", "solidifi"], default="smartbugs",
                   help="用哪个数据集评估（默认 smartbugs：自然漏洞、指标更干净）")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args(argv)

    all_contracts = load_all()
    if args.dataset != "all":
        all_contracts = [c for c in all_contracts if c.dataset == args.dataset]
    relevant = dataset_categories(all_contracts)
    print(f"数据集共 {len(all_contracts)} 合约，覆盖类别：{sorted(relevant)}\n")

    # 取子集（确定性用 limit，LLM 用更小的 llm-limit）
    import random

    random.seed(args.seed)
    det_subset = random.sample(all_contracts, min(args.limit, len(all_contracts)))
    llm_subset = det_subset[: args.llm_limit]

    print("预装所需 solc 版本 …")
    need = prepare_versions([resolve_for_file(c.abs_path) for c in det_subset if c.abs_path.exists()])
    print(f"  需要：{need}\n")

    results: list[ConfigResult] = []

    print(f"配置 A：纯 Slither（{len(det_subset)} 合约）")
    results.append(_run_config("slither", det_subset, relevant, use_llm=False, use_rag=False))

    if not args.no_llm:
        print(f"\n配置 B：Slither + LLM + RAG（{len(llm_subset)} 合约子集）")
        results.append(_run_config("slither+llm+rag", llm_subset, relevant, use_llm=True, use_rag=True))

        print(f"\n配置 C：Slither + LLM（关 RAG，同 {len(llm_subset)} 合约）")
        results.append(_run_config("slither+llm", llm_subset, relevant, use_llm=True, use_rag=False))

        # A 在同一 LLM 子集上的对照（公平对比 A/B/C 必须同一批合约）
        print(f"\n配置 A'：纯 Slither（同 {len(llm_subset)} 合约子集，用于与 B/C 对比）")
        results.append(_run_config("slither(subset)", llm_subset, relevant, use_llm=False, use_rag=False))

    _report(results)
    return 0


def _report(results: list[ConfigResult]) -> None:
    print("\n" + "=" * 78)
    print("评估结果")
    print("=" * 78)
    header = f"{'配置':<20}{'合约':>6}{'查全率':>10}{'精确率':>10}{'F1':>8}{'误报/合约':>12}{'耗时s':>8}"
    print(header)
    print("-" * 78)
    for r in results:
        print(
            f"{r.name:<20}{r.analyzed:>6}{r.recall:>10.3f}{r.precision:>10.3f}"
            f"{r.f1:>8.3f}{r.fp_per_contract:>12.3f}{r.seconds:>8.1f}"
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
