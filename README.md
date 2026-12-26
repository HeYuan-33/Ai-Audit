# 🛡️ AuditAI · 智能合约安全审计平台

> 基于 LLM 增强静态检测的智能合约漏洞挖掘系统设计与实现。

AuditAI 面向 Solidity 合约的防御性代码审查。系统以 Slither 为基础，可选用模型和本地 SWC 知识库提供复核意见。页面展示工具执行状态、警告来源和证据，支持导出 Markdown 报告。

[任务书对应关系、验收用例与实验记录](docs/毕业设计验收与实验.md)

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

- **合约输入** 支持粘贴源码或上传 UTF-8 文件。
- **🧠 双引擎检测**：静态分析引擎负责稳定、可复现的规则检测；深度智能分析补充业务逻辑、资金安全等需要“理解意图”的漏洞。
- **🎯 精准可信**：深度分析强制引用具体代码行并给出推理理由，结合已知漏洞模式检索，抑制“凭空编造”。
- **📦 批量审计**：支持上传 `.zip`，一次审计整个项目下的所有合约。
- **📄 最终报告** 在工作台导出 Markdown 或 JSON，只收录人工标为「已确认」的漏洞。历史记录保留全部警告和复核状态。
- **🔌 开放 API**：提供 REST `/audit` 接口，方便接入 CI / 自有系统。
- **👛 钱包登录**：使用 EVM 钱包签名完成注册/登录，不收集或保存私钥；审计接口需要有效登录令牌。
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

模型需要逐条给出引用行号和原文。校验会忽略行首尾空白，保留行内差异。模型新增发现默认低置信度。复核意见包括支持原警告、疑似误报和证据不足。疑似误报可以单独筛选，报告始终保留原始警告。引用匹配只说明源码存在，结论仍需人工确认。

## 实验数据说明

仓库历史记录中有 54 份静态分析成功样本和 19 份增强分析成功样本。全量静态结果不适合直接对比增强组。下表摘录旧版 `eval_results/metrics.json` 的子集汇总，旧记录没有逐份样本清单，无法核实是否完全配对。数据仅作历史记录，不能作为本次改动后的实测结果。

| 历史分组 | 合约数 | TP | FP | FN | 检出率 | 精确率 | F1 | 误报占比 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 静态子集 | 19 | 14 | 1 | 8 | 63.64% | 93.33% | 0.7568 | 6.67% |
| 静态 + 模型 | 19 | 20 | 14 | 2 | 90.91% | 58.82% | 0.7143 | 41.18% |
| 静态 + 模型 + 知识库 | 19 | 21 | 16 | 1 | 95.45% | 56.76% | 0.7119 | 43.24% |

旧记录中，增强组检出率较高，同时误报占比上升。新版评测按共同成功的文件路径取交集，采用一对一匹配，记录降级与失败。合约级误报率需要已确认的负样本，详见[实验方法](docs/毕业设计验收与实验.md)。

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
Set-Location frontend
npm.cmd ci
npm.cmd run dev
```

### 命令行方式

```powershell
$env:PYTHONPATH = "src"
python -m auditor.cli scan examples\RewardVault.sol --llm --report report.md
```

## REST API

| 方法 | 路径 | 说明 |
|---|---|---|
| `GET` | `/health` | 返回服务版本、静态工具可用性和模型配置状态 |
| `POST` | `/auth/nonce` | 申请一次性签名消息 |
| `POST` | `/auth/verify` | 验签并注册或登录，返回令牌、首次注册标记和注册时间 |
| `GET` | `/auth/me` | 校验令牌并返回钱包地址 |
| `POST` | `/audit` | 审计合约，返回漏洞列表 + Markdown 报告 |
| `GET` | `/history` | 按登录账户分页读取报告，使用返回的 next 作为下一页的 before |
| `POST` | `/history` | 手动保存当前报告或迁移浏览器旧记录，相同 ID 重试不会覆盖复核状态 |
| `PATCH` | `/history/{id}` | 按警告序号 index 修改人工复核状态 state，可提交 note 记录处理备注 |
| `PATCH` | `/history/{id}/project` | 更新报告的项目名 project 和版本标记 version，空字符串恢复默认值 |
| `DELETE` | `/history/{id}` | 删除当前钱包的指定报告及复核记录 |

钱包登录流程为 `POST /auth/nonce` 获取一次性挑战、钱包签名后 `POST /auth/verify` 换取 Bearer 令牌；`GET /auth/me` 校验当前令牌。钱包地址即用户标识，首次登录自动注册。令牌有效期为 8 小时，挑战有效期为 5 分钟且只能使用一次。

`/audit` 接受 `.sol` 文件、`.zip` 压缩包或源码文本，要求在 `Authorization: Bearer <token>` 请求头传入登录令牌；表单字段 `use_llm=true` 开启深度分析：

```bash
curl -X POST http://localhost:8000/audit \
  -H "Authorization: Bearer <access_token>" \
  -F "file=@examples/RewardVault.sol" \
  -F "use_llm=true"
```

账户使用 SQLite 保存地址、注册时间与最近登录时间，存储目录为 `data/accounts/`，Compose 使用命名卷。签名、私钥和合约内容不进入账户表。未设置 `AUDITAI_AUTH_SECRET` 时，重启后需重新登录。

前端默认向 `/audit` 提交 `save_history=true`，直接调用接口省略该字段时不自动保存。账户历史位于 `data/accounts/wallets.sqlite3` 的 `audit_history` 表中，按登录令牌对应的钱包地址分开读取。完整和部分完成的报告都可保存。历史包含 Markdown、警告、证据片段、文件状态和人工复核标记，不另存上传的源码或 ZIP。数据库未加密，请限制文件访问权限。关闭页面、退出登录和重启服务不会清空该表。

单个源码限 1 MB，ZIP 上传限 21 MB，最多包含 25 个 .sol，解压后源码合计限 20 MB。提交 `file` 与 `source` 时二选一。响应的 `status` 为 `completed` 或 `partial`，`files` 给出逐文件状态，`llm_used` 和 `rag_used` 表示至少有一个文件实际使用了相应能力。无文件完成时返回错误。

部署多进程服务前，请设置随机的 `AUDITAI_AUTH_SECRET`，并将 nonce 存储迁移至共享 Redis；当前挑战存储为进程内存，适用于本地演示和单进程部署。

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
  api.py              # FastAPI 服务和钱包鉴权
  accounts.py         # SQLite 钱包注册记录
  uploads.py          # 文件筛选和受限解压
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
