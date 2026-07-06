"""深度智能分析器。

职责：补确定性工具查不到的**业务逻辑漏洞**（如错误的权限假设、经济模型缺陷、
不变量被破坏等），并给出人类可读的推理。

驾驭“随机审计者”的四道防幻觉闸门：
    1. RAG 事实锚点：把检索到的 SWC 已知模式喂给它，让判断有据可依。
    2. 确定性结果当锚点：把静态分析的 findings 告诉它，让它聚焦“工具没覆盖的部分”。
    3. 代码行强约束：每条 finding 必须引用具体行号 + 推理理由，否则视为无效。
    4. 输出后校验：引用了源码中不存在的行号 → 直接丢弃（本文件末尾的过滤）。

LLM 调用走 OpenAI 兼容接口，provider 由 config 决定（默认 DeepSeek）。
"""

from __future__ import annotations

import json
import os

from .config import LLMConfig, load_llm_config
from .finding import Confidence, Finding, Severity, SourceLocation
from .merge import MergedFinding

_SYSTEM_PROMPT = """你是一名资深智能合约安全审计员。你的任务是找出**业务逻辑漏洞**——
那些静态分析工具难以发现、需要理解合约意图才能识别的问题（如权限假设错误、
经济/激励模型缺陷、状态不变量被破坏、可被操纵的价格预言机、错误的会计逻辑等）。

严格规则（违反则你的输出无效）：
1. 只报告你能在给定源码里**定位到具体行号**的问题；行号必须真实存在于代码中。
2. 每条问题必须给出：漏洞类型、严重度、准确行号、简明推理理由、修复建议。
3. 不要重复“已知工具发现”列表里已经报过的问题；聚焦它们没覆盖的逻辑层面。
4. 如果你不确定某处是否真有漏洞，**宁可不报**。不要为了凑数编造问题。
5. 参考提供的 SWC 已知漏洞模式，但只在确实吻合时才引用。
6. title、reasoning、recommendation 三个字段**必须全部用简体中文**填写，不要用英文。

只输出 JSON，格式：
{"findings": [
  {"title": "...", "vulnerability_type": "...", "severity": "high|medium|low",
   "lines": [12], "reasoning": "...", "recommendation": "...", "swc_id": "SWC-107 或 null"}
]}
若没有发现业务逻辑漏洞，返回 {"findings": []}。"""

# 「全面模式」系统提示：让 LLM 也去找标准漏洞（不止业务逻辑），
# 用于评估“LLM 能否补上工具漏掉的漏洞 + RAG 是否压低其误报”。
_SYSTEM_PROMPT_COMPREHENSIVE = """你是一名资深智能合约安全审计员。请**全面**找出合约中的所有安全漏洞。

需要覆盖的漏洞类型（vulnerability_type 字段必须用下列英文标签之一）：
- reentrancy（重入）
- integer-overflow-underflow（整数溢出/下溢）
- access-control（访问控制缺失/错误，含 tx.origin 鉴权、无保护的提款/自毁）
- unchecked-return-value（未检查低级调用返回值）
- block-timestamp-dependence（时间戳依赖）
- weak-randomness（弱随机数）
- front-running（交易顺序依赖/抢跑）
- denial-of-service（拒绝服务）
- business-logic（需理解意图的业务逻辑缺陷）

严格规则（违反则你的输出无效）：
1. 每条问题必须能在源码里**定位到真实存在的行号**。
2. 每条必须给出：vulnerability_type（用上面的英文标签）、severity、准确行号、推理理由、修复建议。
3. 工具已发现的问题会给你参考；你可以确认它们，也应补充工具**遗漏**的漏洞。
4. 不确定的宁可不报，不要编造。参考提供的 SWC 已知模式，吻合时才引用。

只输出 JSON：
{"findings": [
  {"title": "...", "vulnerability_type": "reentrancy", "severity": "high|medium|low",
   "lines": [12], "reasoning": "...", "recommendation": "...", "swc_id": "SWC-107 或 null"}
]}
没有发现则返回 {"findings": []}。"""


class LLMAnalyzer:
    def __init__(self, config: LLMConfig | None = None, retriever=None, comprehensive: bool = False):
        self.config = config or load_llm_config()
        self.retriever = retriever  # SwcRetriever，可为 None（则跳过 RAG）
        self.comprehensive = comprehensive  # True=全面模式（找所有漏洞），False=只补业务逻辑

    def is_ready(self) -> bool:
        return self.config.is_ready

    def analyze(
        self,
        contract_path: str,
        source: str,
        anchor_findings: list[MergedFinding] | None = None,
    ) -> list[Finding]:
        anchor_findings = anchor_findings or []
        numbered = _number_lines(source)
        rag_context = self._build_rag_context(source, anchor_findings)
        anchor_text = self._format_anchors(anchor_findings)

        if self.comprehensive:
            anchor_header = "## 已知工具发现（供参考，可确认并补充工具遗漏的漏洞）"
            tail = "请按系统提示的 JSON 格式，全面输出你发现的所有安全漏洞。"
        else:
            anchor_header = "## 已知工具发现（不要重复，聚焦它们之外的逻辑漏洞）"
            tail = "请按系统提示的 JSON 格式输出你发现的业务逻辑漏洞。"

        user_prompt = (
            f"## 合约源码（带行号）\n```solidity\n{numbered}\n```\n\n"
            f"{anchor_header}\n{anchor_text}\n\n"
            f"## 相关 SWC 已知漏洞模式（供参考）\n{rag_context}\n\n"
            f"{tail}"
        )

        raw = self._call_llm(user_prompt)
        findings = self._parse(raw, contract_path)
        # 第 4 道闸门：过滤引用了不存在行号的“幻觉”
        max_line = source.count("\n") + 1
        return [f for f in findings if _line_in_range(f, max_line)]

    # ---- 内部 ----

    def _build_rag_context(self, source: str, anchors: list[MergedFinding]) -> str:
        if not self.retriever:
            return "（未启用 RAG）"
        # 用锚点漏洞类型 + 源码片段构造检索 query
        query = " ".join(a.vulnerability_type for a in anchors) + "\n" + source[:1500]
        hits = self.retriever.retrieve(query, k=4)
        if not hits:
            return "（无相关条目）"
        return "\n".join(
            f"- {h['swc_id']} {h['title']}：{h['text'][:200]}" for h in hits
        )

    @staticmethod
    def _format_anchors(anchors: list[MergedFinding]) -> str:
        if not anchors:
            return "（工具未发现问题）"
        return "\n".join(
            f"- [{a.severity.value}] {a.vulnerability_type} @ {a.location_ref}" for a in anchors
        )

    def _call_llm(self, user_prompt: str) -> str:
        from openai import OpenAI

        client = OpenAI(api_key=self.config.api_key, base_url=self.config.base_url)
        system_prompt = _SYSTEM_PROMPT_COMPREHENSIVE if self.comprehensive else _SYSTEM_PROMPT
        resp = client.chat.completions.create(
            model=self.config.model,
            temperature=self.config.temperature,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
        )
        return resp.choices[0].message.content or "{}"

    def _parse(self, raw: str, contract_path: str) -> list[Finding]:
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            # 兜底：截取花括号范围
            s, e = raw.find("{"), raw.rfind("}")
            if s == -1 or e == -1:
                return []
            try:
                data = json.loads(raw[s : e + 1])
            except json.JSONDecodeError:
                return []

        findings: list[Finding] = []
        for item in data.get("findings", []):
            lines = item.get("lines") or []
            lines = [int(x) for x in lines if isinstance(x, (int, str)) and str(x).isdigit()]
            start = min(lines) if lines else None
            end = max(lines) if lines else None
            reasoning = (item.get("reasoning") or "").strip()
            rec = item.get("recommendation")
            # description 只放分析推理；修复建议是独立字段，前端/报告单独展示，避免重复
            desc = reasoning

            findings.append(
                Finding(
                    title=(item.get("title") or "LLM 发现的逻辑问题")[:120],
                    vulnerability_type=item.get("vulnerability_type") or "business-logic",
                    severity=_parse_severity(item.get("severity")),
                    confidence=Confidence.LOW,  # LLM 结果默认低置信度，需人工复核
                    description=desc,
                    location=SourceLocation(
                        file=os.path.basename(contract_path), start_line=start, end_line=end
                    ),
                    source_tool="llm",
                    swc_id=_clean_swc(item.get("swc_id")),
                    recommendation=rec,
                    raw=item,
                )
            )
        return findings


def _number_lines(source: str) -> str:
    return "\n".join(f"{i:>4}| {ln}" for i, ln in enumerate(source.splitlines(), 1))


def _parse_severity(val) -> Severity:
    mapping = {
        "critical": Severity.CRITICAL,
        "high": Severity.HIGH,
        "medium": Severity.MEDIUM,
        "low": Severity.LOW,
    }
    return mapping.get(str(val).lower().strip(), Severity.MEDIUM)


def _clean_swc(val) -> str | None:
    if not val or str(val).lower() in ("null", "none", ""):
        return None
    s = str(val).strip()
    return s if s.upper().startswith("SWC-") else None


def _line_in_range(f: Finding, max_line: int) -> bool:
    ln = f.location.start_line
    if ln is None:
        return False  # LLM 没给行号 → 视为无效（违反代码行约束）
    return 1 <= ln <= max_line
