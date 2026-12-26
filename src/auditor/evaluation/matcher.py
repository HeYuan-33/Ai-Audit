"""把工具输出的 findings 与 ground truth 逐条比对，判定 TP / FP / FN。

判定规则（category-scoped，line-tolerant）：
    - 只在“数据集标注过的漏洞类别”范围内评估，避免拿 Slither 的无关提示
      （solc 版本、可 constant 等）去当误报，那样不公平。
    - 一条标准答案 GT(类别 C, 行 L) 算“被检出(TP)”，当且仅当存在一条候选 finding：
        类别与 C 等价，且行号范围与 L 在容差内相交。
    - 未被任何候选命中的 GT → 漏报 FN。
    - 命中不了任何 GT 的候选 finding → 误报 FP。
    - 查全率 Recall = TP/(TP+FN)，精确率 Precision = TP/(TP+FP)。

一条候选最多对应一处标注。未标注类别不计入统计，结果不能代表全部类别。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..dataset import LabeledContract
from ..finding import Severity
from ..merge import MergedFinding

# 把工具的一些类别名归并到数据集类别（等价关系），提升对齐公平性
CATEGORY_ALIASES: dict[str, str] = {
    "unprotected-ether-withdrawal": "access-control",
    "unprotected-selfdestruct": "access-control",
    "unprotected-upgrade": "access-control",
    "tx-origin-auth": "access-control",  # tx.origin 鉴权本质是访问控制问题
    "dangerous-delegatecall": "access-control",
    "arbitrary-token-transfer": "access-control",
}

# 不参与“误报”计算的噪声类别（提示/优化/非漏洞）
NON_VULN_TYPES = {
    "solc-version",
    "low-level-calls",
    "constable-states",
    "naming-convention",
    "pragma",
    "assembly",
    "inline-assembly",
    "external-function",
    "dead-code",
}

# 行号容差：finding 行范围与 GT 行相差在此范围内即算命中
LINE_TOLERANCE = 3


def canon(category: str) -> str:
    return CATEGORY_ALIASES.get(category, category)


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def __add__(self, other: "Counts") -> "Counts":
        return Counts(self.tp + other.tp, self.fp + other.fp, self.fn + other.fn)

    @property
    def recall(self) -> float:
        d = self.tp + self.fn
        return self.tp / d if d else 0.0

    @property
    def precision(self) -> float:
        d = self.tp + self.fp
        return self.tp / d if d else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0


def _lines_of(f: MergedFinding) -> tuple[int, int] | None:
    ref = f.location_ref  # 形如 "path:12-18" 或 "path:12"
    if ":" not in ref:
        return None
    tail = ref.rsplit(":", 1)[1]
    try:
        if "-" in tail:
            a, b = tail.split("-", 1)
            return int(a), int(b)
        return int(tail), int(tail)
    except ValueError:
        return None


def _overlaps(a: tuple[int, int], gt_lines: list[int], tol: int) -> bool:
    lo, hi = a[0] - tol, a[1] + tol
    return any(lo <= ln <= hi for ln in gt_lines)


def evaluate_contract(
    findings: list[MergedFinding],
    contract: LabeledContract,
    relevant_categories: set[str] | None = None,
) -> Counts:
    """只评估本合约有行号标注的类别，避免将未标注类别直接视为误报。"""
    gts = [(canon(v.category), v.lines) for v in contract.vulns if v.lines]
    contract_cats = {category for category, _ in gts}
    # 候选 findings：属于“该合约标注的漏洞类别” + 非噪声 + 非纯提示/优化
    candidates: list[tuple[str, tuple[int, int] | None]] = []
    for f in findings:
        cat = canon(f.vulnerability_type)
        if f.vulnerability_type in NON_VULN_TYPES:
            continue
        if f.severity in (Severity.INFORMATIONAL, Severity.OPTIMIZATION):
            continue
        if cat not in contract_cats:
            continue
        candidates.append((cat, _lines_of(f)))

    # 二分图最大匹配，避免重叠警告因遍历顺序不同而得到不同分数。
    edges = [
        [i for i, (cat, span) in enumerate(candidates)
         if cat == category and span and 1 <= span[0] <= span[1]
         and _overlaps(span, lines, LINE_TOLERANCE)]
        for category, lines in gts
    ]
    owners: dict[int, int] = {}

    def assign(gt: int, seen: set[int]) -> bool:
        for i in edges[gt]:
            if i in seen:
                continue
            seen.add(i)
            if i not in owners or assign(owners[i], seen):
                owners[i] = gt
                return True
        return False

    for gt in range(len(gts)):
        assign(gt, set())
    tp = len(owners)
    return Counts(tp=tp, fp=len(candidates) - tp, fn=len(gts) - tp)


def dataset_categories(contracts: list[LabeledContract]) -> set[str]:
    return {canon(v.category) for c in contracts for v in c.vulns}
