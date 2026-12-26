"""统一漏洞发现 (Finding) 数据模型 —— 整个平台的“通用语言”。

设计目标：
    Slither、Mythril、以及深度智能分析，各自的输出格式都不一样。
    我们不让上层代码去迁就每个工具的原始格式，而是定义 *一个* 统一 schema，
    把所有工具的输出都归一化 (normalize) 成它。这样：
      - 去重、合并、排序、评估、渲染报告，全都只面对 Finding 这一种结构；
      - 以后新增工具，只需要写一个“翻译器”，上层完全不用改。
    这是一层“系统集成”，而不是简单调用单个工具。
"""

from __future__ import annotations

import hashlib
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Severity(str, Enum):
    """严重度。数值顺序用于排序（越严重排越前）。"""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFORMATIONAL = "informational"
    OPTIMIZATION = "optimization"

    @property
    def rank(self) -> int:
        order = {
            Severity.CRITICAL: 0,
            Severity.HIGH: 1,
            Severity.MEDIUM: 2,
            Severity.LOW: 3,
            Severity.INFORMATIONAL: 4,
            Severity.OPTIMIZATION: 5,
        }
        return order[self]


class Confidence(str, Enum):
    """置信度。确定性工具（Slither/Mythril）通常给 HIGH；LLM 补充的偏 LOW/MEDIUM。"""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class SourceLocation(BaseModel):
    """代码位置。定位到文件 + 行号 + （尽量）合约/函数名。"""

    file: str
    start_line: int | None = None
    end_line: int | None = None
    contract: str | None = None
    function: str | None = None
    code_snippet: str | None = None

    def as_ref(self) -> str:
        """人类可读的位置引用，例如 'Token.sol:42-45'。"""
        if self.start_line is None:
            return self.file
        if self.end_line and self.end_line != self.start_line:
            return f"{self.file}:{self.start_line}-{self.end_line}"
        return f"{self.file}:{self.start_line}"


class Finding(BaseModel):
    """一条漏洞发现。所有工具的输出最终都变成 Finding 列表。"""

    title: str
    vulnerability_type: str  # 归一化后的漏洞类别，如 "reentrancy"
    severity: Severity
    confidence: Confidence
    description: str
    location: SourceLocation
    source_tool: str  # "slither" | "mythril" | "llm"

    # 可选的富信息
    summary: str | None = None
    impact: str | None = None
    swc_id: str | None = None  # 对应 SWC Registry 条目，如 "SWC-107"
    check_id: str | None = None  # 工具自己的规则 id，如 slither 的 "reentrancy-eth"
    recommendation: str | None = None
    references: list[str] = Field(default_factory=list)

    # 保留原始输出，便于溯源和调试（评估阶段排查假阳性时很有用）
    raw: dict[str, Any] = Field(default_factory=dict, repr=False)

    @property
    def fingerprint(self) -> str:
        """用于去重的指纹：同一个漏洞被多个工具报出来时，指纹应当一致。

        指纹只取“语义身份”字段（类别 + 文件 + 起始行），*不* 含 source_tool，
        这样 Slither 和 Mythril 报的同一个重入漏洞会被认成同一条 → 可合并。
        """
        key = f"{self.vulnerability_type}|{self.location.file}|{self.location.start_line}"
        return hashlib.sha1(key.encode()).hexdigest()[:12]

    def __str__(self) -> str:
        return f"[{self.severity.value.upper()}] {self.title} @ {self.location.as_ref()} ({self.source_tool})"
