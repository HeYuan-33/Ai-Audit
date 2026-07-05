"""标注数据集加载器（多来源统一）。

「备好数据集」不只是把文件下下来，而是把它整理成我们系统能直接消费的结构：
    - 读入各数据集的标准答案（哪个合约、哪一行、什么漏洞）；
    - 把各自的类别名映射到我们自己的 taxonomy（与 Slither/Mythril 输出对齐，才能比对）；
    - 暴露成统一的 LabeledContract 列表，基准评测直接拿去和工具输出比对。

已集成来源：
    - SmartBugs-curated：143 个自然漏洞合约，逐行标注
      https://github.com/smartbugs/smartbugs-curated
    - SolidiFI-benchmark：350 个“注入 bug”合约，每个含大量逐行标注
      https://github.com/DependableSystemsLab/SolidiFI-benchmark

另有 SWC-registry（data/swc-registry）作为漏洞模式知识库，不作评估合约用。
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_ROOT = PROJECT_ROOT / "data"
SMARTBUGS_ROOT = DATA_ROOT / "smartbugs-curated"
SOLIDIFI_ROOT = DATA_ROOT / "solidifi"

# SmartBugs 类别 → (我们的标准 vulnerability_type, SWC 编号)
SMARTBUGS_CATEGORY_MAP: dict[str, tuple[str, str | None]] = {
    "reentrancy": ("reentrancy", "SWC-107"),
    "access_control": ("access-control", "SWC-105"),
    "arithmetic": ("integer-overflow-underflow", "SWC-101"),
    "bad_randomness": ("weak-randomness", "SWC-120"),
    "denial_of_service": ("denial-of-service", "SWC-113"),
    "front_running": ("front-running", "SWC-114"),
    "time_manipulation": ("block-timestamp-dependence", "SWC-116"),
    "unchecked_low_level_calls": ("unchecked-return-value", "SWC-104"),
    "short_addresses": ("short-address", None),
    "other": ("other", None),
}

# SolidiFI 目录名（类别）→ (我们的标准 vulnerability_type, SWC 编号)
SOLIDIFI_CATEGORY_MAP: dict[str, tuple[str, str | None]] = {
    "Overflow-Underflow": ("integer-overflow-underflow", "SWC-101"),
    "Re-entrancy": ("reentrancy", "SWC-107"),
    "Timestamp-Dependency": ("block-timestamp-dependence", "SWC-116"),
    "TOD": ("front-running", "SWC-114"),
    "tx.origin": ("tx-origin-auth", "SWC-115"),
    "Unchecked-Send": ("unchecked-return-value", "SWC-104"),
    "Unhandled-Exceptions": ("unchecked-return-value", "SWC-104"),
}


class GroundTruthVuln(BaseModel):
    """一处“标准答案”漏洞。"""

    category: str  # 归一化后的类别（我方 taxonomy）
    swc_id: str | None = None
    lines: list[int]  # 漏洞所在行


class LabeledContract(BaseModel):
    """一条带标注的合约样本。"""

    name: str
    path: str  # 相对项目根的 .sol 路径
    dataset: str  # 来源数据集："smartbugs" | "solidifi"
    pragma: str | None = None
    source: str | None = None
    vulns: list[GroundTruthVuln] = Field(default_factory=list)

    @property
    def abs_path(self) -> Path:
        return (PROJECT_ROOT / self.path).resolve()

    @property
    def categories(self) -> set[str]:
        return {v.category for v in self.vulns}


# ---------------- SmartBugs ----------------

def load_smartbugs(root: Path | None = None) -> list[LabeledContract]:
    root = root or SMARTBUGS_ROOT
    vuln_file = root / "vulnerabilities.json"
    if not vuln_file.exists():
        raise FileNotFoundError(
            f"找不到 {vuln_file}。请先克隆：\n"
            "  git clone --depth 1 https://github.com/smartbugs/smartbugs-curated.git "
            "data/smartbugs-curated"
        )

    entries = json.loads(vuln_file.read_text(encoding="utf-8"))
    contracts: list[LabeledContract] = []
    for e in entries:
        vulns = []
        for v in e.get("vulnerabilities", []):
            norm_cat, swc = SMARTBUGS_CATEGORY_MAP.get(
                v.get("category", "other"), (v.get("category", "other"), None)
            )
            vulns.append(GroundTruthVuln(category=norm_cat, swc_id=swc, lines=v.get("lines", [])))
        contracts.append(
            LabeledContract(
                name=e["name"],
                path=f"data/smartbugs-curated/{e['path']}",
                dataset="smartbugs",
                pragma=e.get("pragma"),
                source=e.get("source"),
                vulns=vulns,
            )
        )
    return contracts


# ---------------- SolidiFI ----------------

def load_solidifi(root: Path | None = None) -> list[LabeledContract]:
    """每个类别目录下 buggy_<n>.sol 配 BugLog_<n>.csv（loc=行号）。"""
    root = root or SOLIDIFI_ROOT
    buggy_root = root / "buggy_contracts"
    if not buggy_root.exists():
        raise FileNotFoundError(
            f"找不到 {buggy_root}。请先克隆：\n"
            "  git clone --depth 1 "
            "https://github.com/DependableSystemsLab/SolidiFI-benchmark.git data/solidifi"
        )

    contracts: list[LabeledContract] = []
    for cat_dir in sorted(buggy_root.iterdir()):
        if not cat_dir.is_dir():
            continue
        norm_cat, swc = SOLIDIFI_CATEGORY_MAP.get(cat_dir.name, (cat_dir.name, None))
        for sol in sorted(cat_dir.glob("buggy_*.sol")):
            idx = sol.stem.split("_", 1)[1]  # buggy_12 -> 12
            buglog = cat_dir / f"BugLog_{idx}.csv"
            lines = _read_buglog_lines(buglog)
            rel = sol.relative_to(PROJECT_ROOT).as_posix()
            contracts.append(
                LabeledContract(
                    name=f"{cat_dir.name}/{sol.name}",
                    path=rel,
                    dataset="solidifi",
                    vulns=[GroundTruthVuln(category=norm_cat, swc_id=swc, lines=lines)]
                    if lines
                    else [],
                )
            )
    return contracts


def _read_buglog_lines(buglog: Path) -> list[int]:
    if not buglog.exists():
        return []
    lines: list[int] = []
    with buglog.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            loc = (row.get("loc") or "").strip()
            if loc.isdigit():
                lines.append(int(loc))
    return sorted(set(lines))


# ---------------- 统一入口 ----------------

def load_all() -> list[LabeledContract]:
    """合并所有已集成数据集。缺失的来源自动跳过（优雅降级）。"""
    contracts: list[LabeledContract] = []
    for loader in (load_smartbugs, load_solidifi):
        try:
            contracts.extend(loader())
        except FileNotFoundError:
            pass
    return contracts


def summary(contracts: list[LabeledContract]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for c in contracts:
        for cat in c.categories:
            counts[cat] = counts.get(cat, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: -kv[1]))


if __name__ == "__main__":
    data = load_all()
    by_ds: dict[str, int] = {}
    for c in data:
        by_ds[c.dataset] = by_ds.get(c.dataset, 0) + 1

    print(f"共加载 {len(data)} 个标注合约")
    print("按来源：" + ", ".join(f"{k}={v}" for k, v in by_ds.items()))
    print("\n按类别分布（我方 taxonomy）：")
    for cat, n in summary(data).items():
        print(f"  {n:>4}  {cat}")
    total_vulns = sum(len(v.lines) for c in data for v in c.vulns)
    print(f"\n标注漏洞行总数：{total_vulns}")
