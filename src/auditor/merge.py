"""多工具结果的去重与合并。

场景：同一个重入漏洞，Slither 和 Mythril 可能都报了。直接堆在一起会：
    - 报告冗长、重复；
    - 评估时把“1 个漏洞”算成“2 个命中”，指标失真。

策略：
    1. 用 Finding.fingerprint（类别 + 文件 + 起始行）判断是否为“同一个漏洞”；
    2. 同一指纹的多条 Finding 合并为一条 MergedFinding：
        - 记录所有报出它的工具（sources）；
        - 严重度取最高、置信度取最高；
        - 被多个独立工具共同确认的漏洞，可信度更高（cross_confirmed=True）。
    3. 结果按严重度排序，最严重的排最前。
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .finding import Confidence, Finding, Severity


class MergedFinding(BaseModel):
    """合并后的漏洞：一个语义漏洞 + 它被哪些工具确认。"""

    title: str
    vulnerability_type: str
    severity: Severity
    confidence: Confidence
    description: str
    location_ref: str
    swc_id: str | None = None
    recommendation: str | None = None  # 修复建议（详情展示用）
    references: list[str] = Field(default_factory=list)  # 参考链接
    confidence_label: str = "medium"  # 置信度（字符串，方便前端展示）
    sources: list[str] = Field(default_factory=list)  # 报出它的所有工具
    cross_confirmed: bool = False  # 是否被 >=2 个独立工具确认
    findings: list[Finding] = Field(default_factory=list, repr=False)  # 原始明细

    def __str__(self) -> str:
        tag = " [多工具确认]" if self.cross_confirmed else ""
        return f"[{self.severity.value.upper()}] {self.title} @ {self.location_ref}{tag}"


def _max_severity(a: Severity, b: Severity) -> Severity:
    return a if a.rank <= b.rank else b


def _max_confidence(a: Confidence, b: Confidence) -> Confidence:
    order = {Confidence.HIGH: 0, Confidence.MEDIUM: 1, Confidence.LOW: 2}
    return a if order[a] <= order[b] else b


def merge_findings(findings: list[Finding]) -> list[MergedFinding]:
    """把多个工具产生的 Finding 列表去重合并并排序。"""
    buckets: dict[str, list[Finding]] = {}
    for f in findings:
        buckets.setdefault(f.fingerprint, []).append(f)

    merged: list[MergedFinding] = []
    for group in buckets.values():
        head = group[0]
        severity = head.severity
        confidence = head.confidence
        sources: list[str] = []
        for f in group:
            severity = _max_severity(severity, f.severity)
            confidence = _max_confidence(confidence, f.confidence)
            if f.source_tool not in sources:
                sources.append(f.source_tool)

        # 修复建议/参考：取组内第一个非空的
        recommendation = next((f.recommendation for f in group if f.recommendation), None)
        references: list[str] = []
        for f in group:
            for r in f.references:
                if r not in references:
                    references.append(r)

        merged.append(
            MergedFinding(
                title=head.title,
                vulnerability_type=head.vulnerability_type,
                severity=severity,
                confidence=confidence,
                description=head.description,
                location_ref=head.location.as_ref(),
                swc_id=head.swc_id,
                recommendation=recommendation,
                references=references,
                confidence_label=confidence.value,
                sources=sources,
                cross_confirmed=len(sources) >= 2,
                findings=group,
            )
        )

    # 排序：先按严重度，再把“多工具确认”的往前提，最后按位置稳定排序
    merged.sort(key=lambda m: (m.severity.rank, not m.cross_confirmed, m.location_ref))
    return merged
