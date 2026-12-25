# 🛡️ AuditAI · 智能合约安全审计平台

> 上传合约，秒级检出安全漏洞，生成专业审计报告。

AuditAI 是一个面向 Solidity 智能合约的自动化安全审计平台。它把**静态分析**与**深度智能分析**结合起来：既能稳定、可复现地检出常见漏洞，又能识别需要理解业务意图的深层逻辑缺陷，并输出分级、可导出的专业审计报告。

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white">
  <img alt="React" src="https://img.shields.io/badge/Web-React%20%2B%20Vite-61DAFB?logo=react&logoColor=black">
  <img alt="Docker" src="https://img.shields.io/badge/Deploy-Docker-2496ED?logo=docker&logoColor=white">
</p>

## 界面预览

![AuditAI 界面](docs/screenshot.png)

> 深度分析检出业务逻辑漏洞，并给出中文分析与修复建议：

![审计结果](docs/screenshot-report.png)

## 功能特性

- **⚡ 秒级审计**：粘贴源码或上传文件，几秒内返回结构化漏洞清单。
- **🧠 双引擎检测**：静态分析引擎负责稳定、可复现的规则检测；深度智能分析补充业务逻辑、资金安全等需要“理解意图”的漏洞。
- **🎯 精准可信**：深度分析强制引用具体代码行并给出推理理由，结合已知漏洞模式检索，抑制“凭空编造”。
- **📦 批量审计**：支持上传 `.zip`，一次审计整个项目下的所有合约。
- **📄 专业报告**：按严重度分级的漏洞列表、修复建议、参考资料，可一键导出 Markdown。
- **🔌 开放 API**：提供 REST `/audit` 接口，方便接入 CI / 自有系统。
- **🌐 开箱即部署**：内置 Dockerfile 与 compose，可一键部署到 Railway / Fly.io 等平台。

## 覆盖的漏洞类别

对齐行业通用的智能合约弱点分类（SWC / 审计与赏金平台常见分类），内置 40+ 细分类别，覆盖六大主流方向：

| 类别 | 示例 |
|---|---|
| 重入攻击 | Reentrancy（SWC-107） |
| 访问控制 | 权限缺失、tx.origin 鉴权、合约可被任意销毁 |
| 资金安全 | 资金可被任意提取、资金被永久锁定 |
| 算术问题 | 整数溢出 / 下溢 |
| 随机数与时间 | 可预测的随机数、区块时间戳依赖 |
| 业务逻辑 | 会计错误、可被反复领取的奖励、经济模型缺陷等 |

## 工作原理

```
              合约源码 (.sol / .zip)
                       │
        ┌──────────────┴───────────────┐
        │  ① 静态分析引擎               │  规则检测，结果确定、可复现
        │     → 归一化为统一漏洞格式     │
        └──────────────┬───────────────┘
                       │  已发现的漏洞作为“锚点”
        ┌──────────────┴───────────────┐
        │  ② 深度智能分析               │  补业务逻辑漏洞
        │     · 检索已知漏洞模式作参考   │  强制引用代码行 + 推理理由
        │     · 校验行号，过滤无效结果   │  抑制误报 / 幻觉
        └──────────────┬───────────────┘
                       │  去重 · 合并 · 分级
                       ▼
             专业审计报告 · REST API · Web 前端
```

深度智能分析默认作为**补充层**：它能显著提升漏洞覆盖，但结论以低置信度标注、建议人工复核，而非直接采信——把稳定的部分交给规则引擎，把“理解意图”的部分交给智能分析。

## 检测效果（基准测试）

在公开标注数据集 [SmartBugs-curated](https://github.com/smartbugs/smartbugs-curated) 上评测：按每个合约的 pragma 自动切换编译器版本，运行审计后与标注答案逐条比对（类别匹配 + 行号容差 ±3），计算查全率 / 精确率 / F1。

| 模式 | 查全率 | 精确率 | F1 |
|------|:---:|:---:|:---:|
| 标准（静态分析） | 0.72 | **0.91** | 0.80 |
| 深度（静态 + 智能分析） | **0.96** | 0.57 | 0.71 |

- **标准模式精确率高**：报出来的基本是真漏洞，适合快速筛查。
- **深度模式覆盖更全**：查全率大幅提升，能抓到规则引擎漏掉的漏洞，代价是引入更多待复核项——因此深度分析结果按低置信度呈现、建议人工确认。

> 复现：`python -m auditor.evaluation.runner --dataset smartbugs --limit 60 --llm-limit 22`，再 `python -m auditor.evaluation.plot` 生成对比图（输出到 `eval_results/`）。

## 快速开始

### 1. 安装

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 安装一个编译器版本（会按合约 pragma 自动切换，可按需多装几个）
solc-select install 0.8.19
solc-select use 0.8.19
```

### 2. 配置密钥（深度分析需要）

复制 `.env.example` 为 `.env`，填入你的模型服务密钥（默认使用 DeepSeek，兼容任意 OpenAI 接口）。仅用标准模式（静态分析）可跳过此步。

### 3. 启动 Web 服务

```powershell
# 终端 1：后端 API
$env:PYTHONPATH = "src"
uvicorn auditor.api:app --port 8000

# 终端 2：前端（浏览器打开 http://localhost:5173）
cd frontend
npm install
npm run dev
```

### 命令行方式

```powershell
$env:PYTHONPATH = "src"
python -m auditor.cli scan examples\RewardVault.sol --llm --report report.md
```

## REST API

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/health` | 健康检查 |
| `POST` | `/audit` | 审计合约，返回漏洞列表 + Markdown 报告 |

`/audit` 接受 `.sol` 文件、`.zip` 压缩包或源码文本，表单字段 `use_llm=true` 开启深度分析：

```bash
curl -X POST http://localhost:8000/audit \
  -F "file=@examples/RewardVault.sol" \
  -F "use_llm=true"
```

内置生产级细节：请求限流、结构化日志、异常兜底（不泄漏堆栈）、上传大小上限、压缩包安全解压（防路径穿越与 zip 炸弹）。

## Docker 部署

```bash
# 项目根放好 .env（含模型服务密钥），然后：
docker compose up --build
# 前端 → http://localhost:5173    API → http://localhost:8000
```

部署到公网：Railway / Fly.io 等平台可直接使用本仓库的 Dockerfile，将密钥配置为平台的环境变量 / Secret（**切勿**提交进仓库）。

## 项目结构

```
src/auditor/
  finding.py          # 统一漏洞数据模型
  taxonomy.py         # 漏洞类别归一化 + 专业展示名称
  merge.py            # 多来源结果去重合并
  engine.py           # 静态分析协调器（优雅降级）
  pipeline.py         # 审计总流水线（静态 + 深度分析融合）
  rag.py / knowledge.py   # 漏洞模式知识库与检索
  llm_analyzer.py     # 深度智能分析（行号校验等防误报机制）
  report.py           # Markdown 报告生成
  api.py              # FastAPI 服务（/audit、/health）
  cli.py              # 命令行入口
  dataset.py          # 标注数据集加载
  tools/              # 分析工具运行器
  evaluation/         # 基准评测（版本管理 / 匹配 / 指标 / 绘图）
frontend/             # React + Vite 前端
Dockerfile · docker-compose.yml
examples/             # 示例合约
```

## 技术栈

后端 Python · FastAPI · Pydantic ｜ 分析 Slither · ChromaDB（漏洞模式检索）· OpenAI 兼容模型接口 ｜ 前端 React · Vite ｜ 部署 Docker

## 致谢与数据来源

- [SWC Registry](https://swcregistry.io/) — 智能合约弱点分类标准
- [SmartBugs-curated](https://github.com/smartbugs/smartbugs-curated) · [SolidiFI](https://github.com/DependableSystemsLab/SolidiFI-benchmark) — 标注漏洞数据集（用于基准评测）
- [Slither](https://github.com/crytic/slither) — 静态分析引擎
