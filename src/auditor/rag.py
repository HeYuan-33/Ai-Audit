"""RAG 检索模块（ChromaDB 向量库）。

把 SWC 知识库条目向量化存进 ChromaDB，给定一段代码/上下文时检索出最相关的
若干条已知漏洞模式。这些条目作为“事实上下文”喂给 LLM，是压制幻觉的核心手段：
让 LLM 基于检索到的真实漏洞知识来判断，而不是凭记忆瞎编。

嵌入用 ChromaDB 自带的 all-MiniLM-L6-v2（onnxruntime，轻量，无需 GPU/torch，
也无需额外 API），首次使用会自动下载模型（约 80MB）。
"""

from __future__ import annotations

from pathlib import Path

from .knowledge import SwcEntry, load_swc_entries

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CHROMA_DIR = PROJECT_ROOT / "data" / "chroma"
COLLECTION_NAME = "swc_knowledge"


class SwcRetriever:
    """SWC 知识库检索器。首次构建会建索引，之后持久化复用。"""

    def __init__(self, persist_dir: Path | None = None):
        import chromadb  # 延迟导入，未装时不影响静态分析流程

        self.persist_dir = persist_dir or CHROMA_DIR
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        self._collection = self._client.get_or_create_collection(name=COLLECTION_NAME)

    def build_index(self, entries: list[SwcEntry] | None = None, force: bool = False) -> int:
        """把 SWC 条目写入向量库。已建好则跳过（除非 force）。"""
        entries = entries or load_swc_entries()
        if self._collection.count() >= len(entries) and not force:
            return self._collection.count()  # 已建过，直接复用
        if force and self._collection.count() > 0:
            # 重建：删旧集合再建
            self._client.delete_collection(COLLECTION_NAME)
            self._collection = self._client.get_or_create_collection(name=COLLECTION_NAME)

        self._collection.add(
            ids=[e.swc_id for e in entries],
            documents=[e.embed_text for e in entries],
            metadatas=[
                {"swc_id": e.swc_id, "title": e.title, "remediation": e.remediation}
                for e in entries
            ],
        )
        return self._collection.count()

    def retrieve(self, query: str, k: int = 4) -> list[dict]:
        """检索与 query 最相关的 k 条 SWC 知识。返回 [{swc_id,title,text,remediation}]。"""
        if self._collection.count() == 0:
            self.build_index()
        res = self._collection.query(query_texts=[query], n_results=k)
        out: list[dict] = []
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        for doc, meta in zip(docs, metas):
            out.append(
                {
                    "swc_id": meta.get("swc_id", ""),
                    "title": meta.get("title", ""),
                    "remediation": meta.get("remediation", ""),
                    "text": doc,
                }
            )
        return out


if __name__ == "__main__":
    r = SwcRetriever()
    n = r.build_index()
    print(f"索引已就绪，共 {n} 条 SWC 知识。\n")
    demo = "external call before updating balance, recursive withdraw"
    print(f"检索示例 query: {demo}\n")
    for hit in r.retrieve(demo, k=3):
        print(f"  {hit['swc_id']}  {hit['title']}")
