"""AI 智能合约审计平台 —— 核心包。

分层架构：
    静态分析核心：Slither → 统一 Finding → 去重合并 → CLI
    深度智能分析：RAG 检索漏洞模式 + 代码行约束，抑制误报
    基准评测：查全率 / 精确率 / F1
    服务化：FastAPI + Web 前端 + Docker 部署
"""

__version__ = "0.1.0"
