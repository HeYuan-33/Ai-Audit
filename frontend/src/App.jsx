import { useState } from "react";
import "./App.css";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

const SAMPLE = `// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract RewardVault {
    mapping(address => uint256) public deposits;
    uint256 public rewardRatePercent = 10;

    function deposit() external payable {
        deposits[msg.sender] += msg.value;
    }

    function claimReward() external {
        uint256 reward = (deposits[msg.sender] * rewardRatePercent) / 100;
        require(reward > 0, "no reward");
        // 逻辑缺陷：没有“已领取”标记，可被反复领取掏空合约
        payable(msg.sender).transfer(reward);
    }
}`;

const SEVERITY = {
  critical: { label: "严重", cls: "sev-critical", color: "#f0396a" },
  high: { label: "高危", cls: "sev-high", color: "#ff5c5c" },
  medium: { label: "中危", cls: "sev-medium", color: "#f5a623" },
  low: { label: "低危", cls: "sev-low", color: "#3d9bfd" },
  informational: { label: "提示", cls: "sev-info", color: "#7c8798" },
  optimization: { label: "优化", cls: "sev-opt", color: "#2fbf71" },
};
const SEV_ORDER = ["critical", "high", "medium", "low", "informational", "optimization"];

// 漏洞类别 → 专业名称（对齐审计 / 赏金平台的通用叫法，隐藏底层工具术语）
const CATEGORY_NAMES = {
  reentrancy: "重入攻击",
  "reentrancy-benign": "重入攻击（低风险）",
  "reentrancy-events": "重入（事件顺序）",
  "access-control": "访问控制缺陷",
  "unprotected-ether-withdrawal": "资金可被任意提取",
  "arbitrary-token-transfer": "代币可被任意转移",
  "unprotected-selfdestruct": "合约可被任意销毁",
  "unprotected-upgrade": "升级权限未受保护",
  "tx-origin-auth": "tx.origin 身份验证缺陷",
  "unchecked-return-value": "未检查外部调用返回值",
  "weak-randomness": "可预测的随机数",
  "block-timestamp-dependence": "区块时间戳依赖",
  timestamp: "区块时间戳依赖",
  "integer-overflow-underflow": "整数溢出 / 下溢",
  "dangerous-delegatecall": "危险的 delegatecall",
  "controlled-delegatecall": "可控的 delegatecall",
  "uninitialized-storage": "未初始化的存储指针",
  "dangerous-strict-equality": "危险的严格相等判断",
  "incorrect-equality": "危险的严格相等判断",
  "locked-ether": "资金被永久锁定",
  "state-variable-shadowing": "状态变量遮蔽",
  "shadowing-state": "状态变量遮蔽",
  "shadowing-local": "局部变量遮蔽",
  "denial-of-service": "拒绝服务",
  "front-running": "抢跑 / 交易顺序依赖",
  "business-logic": "业务逻辑缺陷",
  "controlled-array-length": "可控数组长度（存储越界）",
  tautology: "恒真 / 恒假条件",
  "calls-loop": "循环内的外部调用",
  "costly-loop": "循环内的高成本操作",
  "constable-states": "状态变量可设为常量（优化）",
  "external-function": "函数可声明为 external（优化）",
  "solc-version": "编译器版本问题",
  "low-level-calls": "使用了低级 call",
  "naming-convention": "命名规范",
  "dead-code": "存在无用代码",
  assembly: "使用了内联汇编",
  "inline-assembly": "使用了内联汇编",
};
function catName(c) {
  if (CATEGORY_NAMES[c]) return CATEGORY_NAMES[c];
  return String(c || "").replace(/-/g, " ").replace(/\b\w/g, (m) => m.toUpperCase());
}

// 覆盖的主流漏洞类别（展示在首页）
const COVERAGE = ["重入攻击", "访问控制", "资金安全", "整数溢出", "随机数漏洞", "业务逻辑缺陷"];

export default function App() {
  const [source, setSource] = useState(SAMPLE);
  const [zipFile, setZipFile] = useState(null);
  const [fileName, setFileName] = useState("");
  const [deep, setDeep] = useState(true);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState(() => new Set());

  function onFile(e) {
    const f = e.target.files?.[0];
    if (!f) return;
    setFileName(f.name);
    if (f.name.toLowerCase().endsWith(".zip")) {
      setZipFile(f);
      setSource("");
    } else {
      setZipFile(null);
      const reader = new FileReader();
      reader.onload = () => setSource(String(reader.result));
      reader.readAsText(f);
    }
  }

  function toggle(i) {
    setExpanded((prev) => {
      const n = new Set(prev);
      n.has(i) ? n.delete(i) : n.add(i);
      return n;
    });
  }

  async function runAudit() {
    if (!zipFile && !source.trim()) return setError("请粘贴源码，或上传 .sol / .zip 文件。");
    setError("");
    setLoading(true);
    setResult(null);
    setExpanded(new Set());
    try {
      const form = new FormData();
      if (zipFile) form.append("file", zipFile);
      else {
        form.append("source", source);
        form.append("filename", fileName || "Contract.sol");
      }
      form.append("use_llm", String(deep));
      const resp = await fetch(`${API_URL}/audit`, { method: "POST", body: form });
      if (!resp.ok) throw new Error(`服务返回 ${resp.status}：${(await resp.text()).slice(0, 200)}`);
      setResult(await resp.json());
    } catch (err) {
      setError(`审计失败：${err.message}。请确认审计服务正在运行。`);
    } finally {
      setLoading(false);
    }
  }

  function clearZip() {
    setZipFile(null);
    setFileName("");
    setSource(SAMPLE);
  }

  function downloadReport() {
    if (!result) return;
    const blob = new Blob([result.report_markdown], { type: "text/markdown" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "audit_report.md";
    a.click();
  }

  const findings = result?.findings ?? [];
  const counts = SEV_ORDER.reduce((a, s) => ((a[s] = findings.filter((f) => f.severity === s).length), a), {});
  const highCount = (counts.critical || 0) + (counts.high || 0);
  const midCount = counts.medium || 0;
  const sorted = [...findings].sort((a, b) => SEV_ORDER.indexOf(a.severity) - SEV_ORDER.indexOf(b.severity));

  return (
    <div className="app">
      <div className="aurora" aria-hidden="true" />
      <div className="grid-overlay" aria-hidden="true" />

      <nav className="nav">
        <div className="nav-inner">
          <div className="logo-row">
            <ShieldIcon />
            <span className="logo-word">AuditAI</span>
          </div>
          <div className="nav-right">
            <span className="nav-status"><i className="pulse" />服务在线</span>
          </div>
        </div>
      </nav>

      <header className="hero">
        <div className="hero-inner">
          <div className="hero-eyebrow">SMART CONTRACT SECURITY</div>
          <h1>智能合约<span className="grad">安全审计</span>平台</h1>
          <p className="tagline">上传合约，秒级检出安全漏洞，生成专业审计报告</p>
          <div className="metrics">
            <div className="metric"><b>6</b><span>大类漏洞覆盖</span></div>
            <div className="metric-div" />
            <div className="metric"><b>40+</b><span>细分漏洞类别</span></div>
            <div className="metric-div" />
            <div className="metric"><b>秒级</b><span>检测并出报告</span></div>
          </div>
          <div className="badges">
            {COVERAGE.map((b) => <span className="chip" key={b}>{b}</span>)}
          </div>
        </div>
      </header>

      <main className="container">
        <section className="panel glass">
          <div className="panel-head">
            <h2><span className="dot" />合约输入</h2>
            <div className="controls">
              <label className="file-btn">
                <UploadIcon /> 上传 .sol / .zip
                <input type="file" accept=".sol,.zip" onChange={onFile} hidden />
              </label>
              <button className="ghost" onClick={clearZip}>载入示例</button>
              <label className="toggle" title="启用后额外检测需要理解业务意图的深层漏洞">
                <input type="checkbox" checked={deep} onChange={(e) => setDeep(e.target.checked)} />
                <span className="switch" /> 深度分析
              </label>
            </div>
          </div>

          {zipFile ? (
            <div className="zip-drop">
              <ZipIcon />
              <div>
                <div className="zip-name">{zipFile.name}</div>
                <div className="zip-hint">压缩包已就绪，将审计其中所有 .sol 文件（最多 25 个）</div>
              </div>
              <button className="ghost" onClick={clearZip}>移除</button>
            </div>
          ) : (
            <div className="editor-wrap">
              <textarea
                className="editor" value={source} spellCheck={false}
                onChange={(e) => setSource(e.target.value)}
                placeholder="在此粘贴 Solidity 合约源码，或上传 .sol / .zip 文件…"
              />
            </div>
          )}

          <div className="actions">
            <button className="primary" onClick={runAudit} disabled={loading}>
              {loading ? <><span className="spinner" /> 审计中…</> : <>🔍 开始审计</>}
            </button>
            {fileName && !zipFile && <span className="filename">已选择 {fileName}</span>}
          </div>
          {error && <div className="error">{error}</div>}
        </section>

        {!result && !loading && (
          <section className="workflow">
            {[
              { n: "01", t: "上传合约", d: "支持单个 .sol 文件或整个项目的 .zip 压缩包" },
              { n: "02", t: "智能检测", d: "静态分析引擎 + 深度分析双重扫描，覆盖主流漏洞类别" },
              { n: "03", t: "专业报告", d: "分级漏洞列表、修复建议，一键导出 Markdown 报告" },
            ].map((s) => (
              <div className="wf-card" key={s.n}>
                <span className="wf-num">{s.n}</span>
                <div className="wf-title">{s.t}</div>
                <div className="wf-desc">{s.d}</div>
              </div>
            ))}
          </section>
        )}

        {loading && (
          <section className="panel glass loading-panel">
            <span className="spinner big" />
            <div>正在{deep ? "深度" : ""}分析合约安全性…</div>
          </section>
        )}

        {result && !loading && (
          <section className="panel glass results fade-up">
            <div className="stats">
              <Stat label="发现总数" value={findings.length} />
              <Stat label="高危 / 严重" value={highCount} accent={highCount > 0} />
              <Stat label="中危" value={midCount} />
              <Stat label="审计模式" value={result.llm_used ? "深度" : "标准"} small glow={result.llm_used} />
            </div>

            {findings.length > 0 && <SeverityBar counts={counts} total={findings.length} />}

            {result.notes?.length > 0 && (
              <div className="notes">{result.notes.map((n, i) => <div key={i} className="note">{n}</div>)}</div>
            )}

            <div className="results-head">
              <h2><span className="dot" />漏洞发现 <span className="count-pill">{findings.length}</span></h2>
              <button className="ghost" onClick={downloadReport}><DownloadIcon /> 报告 .md</button>
            </div>

            {findings.length === 0 ? (
              <div className="empty">✅ 未发现漏洞</div>
            ) : (
              <ul className="findings">
                {sorted.map((f, i) => {
                  const sev = SEVERITY[f.severity] || SEVERITY.informational;
                  const open = expanded.has(i);
                  const isDeep = (f.sources || []).includes("llm");
                  return (
                    <li key={i} className={`finding ${sev.cls} ${open ? "open" : ""} fade-up`}
                      style={{ animationDelay: `${Math.min(i, 12) * 0.04}s` }}>
                      <button className="finding-head" onClick={() => toggle(i)}>
                        <div className="finding-top">
                          <span className={`sev-badge ${sev.cls}`}>{sev.label}</span>
                          <span className="vtype">{f.display_category || catName(f.vulnerability_type)}</span>
                          {f.swc_id && <span className="swc">{f.swc_id}</span>}
                          {isDeep && <span className="ai-badge">AI 深度分析</span>}
                          <span className="loc">{f.location_ref}</span>
                        </div>
                        <div className="finding-title-row">
                          <span className="finding-title">{f.title}</span>
                          <ChevronIcon open={open} />
                        </div>
                      </button>

                      {open && (
                        <div className="finding-detail">
                          {f.description && (
                            <div className="detail-block">
                              <span className="detail-label">分析</span>
                              <p className="finding-desc">{f.description}</p>
                            </div>
                          )}
                          {f.recommendation && (
                            <div className="detail-block rec">
                              <span className="detail-label">修复建议</span>
                              <p className="finding-desc">{f.recommendation}</p>
                            </div>
                          )}
                          <div className="detail-meta">
                            {f.confidence_label && <span className="metatag">置信度：{confLabel(f.confidence_label)}</span>}
                            {f.cross_confirmed && <span className="metatag ok">多重确认 ✓</span>}
                            {(f.references || []).map((r) => (
                              <a key={r} className="metatag link" href={r} target="_blank" rel="noreferrer">参考资料 ↗</a>
                            ))}
                          </div>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        )}
      </main>

      <footer className="foot">智能合约安全审计平台 · 自动化漏洞检测与专业报告生成</footer>
    </div>
  );
}

function confLabel(c) {
  return { high: "高", medium: "中", low: "低" }[c] || c;
}

function SeverityBar({ counts, total }) {
  const segs = SEV_ORDER.filter((s) => counts[s] > 0);
  return (
    <div className="sevbar-wrap">
      <div className="sevbar">
        {segs.map((s) => (
          <div key={s} className="sevbar-seg" title={`${SEVERITY[s].label} ${counts[s]}`}
            style={{ width: `${(counts[s] / total) * 100}%`, background: SEVERITY[s].color }} />
        ))}
      </div>
      <div className="sevbar-legend">
        {segs.map((s) => (
          <span key={s} className="legend-item"><i style={{ background: SEVERITY[s].color }} />{SEVERITY[s].label} {counts[s]}</span>
        ))}
      </div>
    </div>
  );
}

function Stat({ label, value, accent, small, glow }) {
  return (
    <div className={`stat ${accent ? "stat-accent" : ""} ${glow ? "stat-glow" : ""}`}>
      <div className={`stat-value ${small ? "stat-small" : ""}`}>{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

function ShieldIcon() {
  return (
    <svg viewBox="0 0 24 24" className="logo-svg" aria-hidden="true">
      <defs>
        <linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#6ee7ff" /><stop offset="1" stopColor="#a78bfa" />
        </linearGradient>
      </defs>
      <path d="M12 2l7 3v6c0 4.4-3 8.3-7 9.9C8 19.3 5 15.4 5 11V5l7-3z" fill="none" stroke="url(#lg)" strokeWidth="1.6" strokeLinejoin="round" />
      <path d="M9 12l2 2 4-4.2" fill="none" stroke="url(#lg)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
function ChevronIcon({ open }) {
  return <svg viewBox="0 0 24 24" className={`chevron ${open ? "up" : ""}`}><path d="M6 9l6 6 6-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}
function UploadIcon() {
  return <svg viewBox="0 0 24 24" className="mini-icon"><path d="M12 15V4m0 0L8 8m4-4l4 4M5 17v2a2 2 0 002 2h10a2 2 0 002-2v-2" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}
function DownloadIcon() {
  return <svg viewBox="0 0 24 24" className="mini-icon"><path d="M12 4v11m0 0l-4-4m4 4l4-4M5 19h14" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}
function ZipIcon() {
  return <svg viewBox="0 0 24 24" className="zip-icon"><path d="M4 7a2 2 0 012-2h5l2 2h5a2 2 0 012 2v8a2 2 0 01-2 2H6a2 2 0 01-2-2V7z" fill="none" stroke="url(#lg)" strokeWidth="1.5" strokeLinejoin="round" /><path d="M11 5v4m0 0h1m-1 2h1" stroke="url(#lg)" strokeWidth="1.4" strokeLinecap="round" /></svg>;
}
