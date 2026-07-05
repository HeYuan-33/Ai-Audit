# AI 智能合约审计平台 —— 后端 API 镜像
# Linux 环境下 slither/solc/mythril 都“开箱即用”，正好是生产部署的目标环境。
FROM python:3.12-slim

WORKDIR /app

# 系统依赖：git（crytic-compile 有时需要）、curl、构建工具
RUN apt-get update && apt-get install -y --no-install-recommends \
        git curl build-essential \
    && rm -rf /var/lib/apt/lists/*

# 先装 Python 依赖（利用 Docker 层缓存）
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 预装数据集里常见的 solc 版本，运行时按 pragma 自动切换
RUN solc-select install 0.4.26 \
    && solc-select install 0.5.17 \
    && solc-select install 0.8.19 \
    && solc-select use 0.8.19

# 拷贝源码 + RAG 知识库（SWC 条目）+ 前端
COPY src ./src
COPY data/swc-registry ./data/swc-registry
COPY app_streamlit.py .

ENV PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1

EXPOSE 8000
# 默认启动 API；前端由 docker-compose 用另一条命令启动
CMD ["uvicorn", "auditor.api:app", "--host", "0.0.0.0", "--port", "8000"]
