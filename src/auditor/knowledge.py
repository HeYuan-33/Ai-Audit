"""SWC 知识库解析器（RAG 的知识来源）。

把 data/swc-registry/entries/docs/SWC-*.md 解析成结构化条目：
    SWC 编号 + 标题 + 描述 + 修复建议
这些就是 RAG 检索的“已知漏洞模式”。检索到的条目会作为事实上下文喂给 LLM，
让它的判断有据可依，而不是凭空编造 —— 这是压制幻觉的关键一环。
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SWC_DOCS = PROJECT_ROOT / "data" / "swc-registry" / "entries" / "docs"


class SwcEntry(BaseModel):
    swc_id: str  # 如 "SWC-107"
    title: str
    description: str
    remediation: str

    @property
    def embed_text(self) -> str:
        """用于向量化 / 检索的文本（标题 + 描述 + 修复）。"""
        return f"{self.swc_id} {self.title}\n{self.description}\n修复：{self.remediation}"


def _section(md: str, header: str) -> str:
    """抽取某个 '## header' 到下一个 '## ' 之间的正文。"""
    pattern = rf"^##\s+{re.escape(header)}\s*\n(.*?)(?=^##\s|\Z)"
    m = re.search(pattern, md, flags=re.MULTILINE | re.DOTALL)
    return m.group(1).strip() if m else ""


def _title(md: str) -> str:
    """抽取 '# Title' 段落下的第一行非空文本。"""
    m = re.search(r"^#\s+Title\s*\n(.*?)(?=^#\s|\Z)", md, flags=re.MULTILINE | re.DOTALL)
    if not m:
        return ""
    for line in m.group(1).splitlines():
        if line.strip():
            return line.strip()
    return ""


def parse_swc_file(path: Path) -> SwcEntry | None:
    md = path.read_text(encoding="utf-8")
    swc_id = path.stem  # SWC-107
    title = _title(md)
    description = _section(md, "Description")
    remediation = _section(md, "Remediation")
    if not (title or description):
        return None
    return SwcEntry(
        swc_id=swc_id,
        title=title or swc_id,
        description=description,
        remediation=remediation,
    )


def load_swc_entries(docs_dir: Path | None = None) -> list[SwcEntry]:
    docs_dir = docs_dir or SWC_DOCS
    if not docs_dir.exists():
        raise FileNotFoundError(
            f"找不到 {docs_dir}。请先克隆 SWC-registry：\n"
            "  git clone --depth 1 "
            "https://github.com/SmartContractSecurity/SWC-registry.git data/swc-registry"
        )
    entries: list[SwcEntry] = []
    for f in sorted(docs_dir.glob("SWC-*.md")):
        entry = parse_swc_file(f)
        if entry:
            entries.append(entry)
    return entries


if __name__ == "__main__":
    for e in load_swc_entries():
        desc = e.description.replace("\n", " ")
        print(f"{e.swc_id}  {e.title}")
        print(f"    {desc[:90]}...")
