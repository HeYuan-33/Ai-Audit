import { useState } from "react";
import { knowledge } from "./findingText";
import { Icon } from "./ui";
import { metrics, percent, stats, byProject } from "./workspace";
import historical from "./historicalMetrics.json";
import { API_URL } from "./records";

export function Library() {
  const [query,setQuery] = useState("");
  const rows = knowledge.filter(k => Object.values(k).join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  return <>
    <header><h2>规则说明 · {rows.length}</h2>
      <label className="search"><Icon name="search"/><input aria-label="搜索知识库" type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="搜索名称、规则、关键词"/></label>
    </header>
    <div className="library">{rows.map(k => <details key={k.name} className="card">
      <summary><strong>{k.name}</strong><Icon name="down" size={16}/></summary>
      <p>{k.summary}</p>
      <h3>原理说明</h3><p>{k.description}</p><h3>可能影响</h3><p>{k.impact}</p>
      <h3>防护建议</h3><p>{k.recommendation}</p><small>相关规则 · {k.keys.split(" ").join("、")}</small>
    </details>)}</div>
    {!rows.length && <p className="empty">没有匹配的规则，试试其他关键词。</p>}
  </>;
}

const modes = {"slither":"静态全量", "slither(subset)":"静态子集", "slither+llm":"静态 + 模型", "slither+llm+rag":"静态 + 模型 + 知识库"};
const measures = {precision:"精确率", recall:"召回率", f1:"F1", fdr:"误报占比", complete:"完成率"};
const historicalRows = metrics(historical).reverse();
export function Evaluation() {
  const [source, setSource] = useState(null);
  const [error, setError] = useState("");
  const [metric, setMetric] = useState("f1");
  const rows = source?.rows || historicalRows;
  async function load(e) {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    try {
      if (file.size > 1000000) throw new Error();
      const rows = metrics(JSON.parse(await file.text()));
      setSource({name:file.name, rows});
      setError("");
    } catch { setError("未能读取文件。请使用项目输出的 metrics.json，最多 30 组、1 MB。"); }
  }
  return <>
    <section className="card">
      <header><h2><Icon name="evaluation"/>{source ? source.name : "历史实验 · metrics.json"}</h2>
        <div className="row">{source && <button className="link" onClick={()=>{setSource(null);setError("");}}>恢复历史数据</button>}
          <label className="outline import-metrics"><Icon name="upload"/>导入实验汇总<input type="file" accept=".json" onChange={load}/></label>
        </div>
      </header>
      <p className="footnote">{source ? "仅在本页读取导入数据，不上传或写入账户。" : "来源为仓库 eval_results/metrics.json 的历史快照，非本次运行结果。未记录完整配对清单，各组样本范围可能不同。"}</p>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="segments">{Object.entries(measures).map(([id,label]) => <button key={id} aria-pressed={metric===id} onClick={()=>setMetric(id)}>{label}</button>)}</div>
      {rows.map((r,i) => <div className="meter-line experiment" key={i}>
        <span>{Object.hasOwn(modes,r.name) ? modes[r.name] : r.name}</span><div><i style={{width:100*(r[metric]||0)+"%"}}/></div><b>{percent(r[metric])}</b>
      </div>)}
    </section>
    <section className="card"><h2>分组明细</h2>
      <div className="result-table"><table><thead><tr>{["分组","完成 / 总数","TP","FP","FN",...Object.values(measures),"平均耗时"].map(label=><th key={label}>{label}</th>)}</tr></thead>
        <tbody>{rows.map((r,i) => <tr key={i}><td>{r.name}</td><td>{r.analyzed} / {r.analyzed+r.failed}</td><td>{r.tp}</td><td>{r.fp}</td><td>{r.fn}</td>
          {Object.keys(measures).map(key => <td key={key}>{key==="f1" ? r.f1?.toFixed(4) ?? "—" : percent(r[key])}</td>)}
          <td>{r.duration == null ? "—" : r.duration.toFixed(2)+" 秒"}</td></tr>)}</tbody>
      </table></div>
      <p className="footnote">精确率 = TP / (TP + FP)，召回率 = TP / (TP + FN)，误报占比 = FP / (TP + FP)。平均耗时按汇总秒数除以完成样本数计算。分母为零时显示「—」。</p>
    </section>
  </>;
}

export function Profile({auth, records, connect, connecting, logout, go}) {
  const data = stats(records);
  return <section className="card profile">
    <header><h2><Icon name="wallet"/>钱包账户</h2>
      {auth?.token ? <button className="outline" onClick={logout}>退出登录</button>
        : <button className="primary" disabled={connecting} onClick={connect}>{connecting ? "正在登录" : "连接钱包"}</button>}
    </header>
    <p>{auth?.address || "连接钱包后，可查看该账户的历史记录与复核进度。"}</p>
    {auth?.expires && <p className="footnote">当前会话到期时间 {new Date(auth.expires).toLocaleString("zh-CN")}</p>}
    <div className="profile-stats">
      <button onClick={()=>go("projects")}>项目数<b>{byProject(records).length}</b></button>
      <button onClick={()=>go("history")}>已保存报告<b>{records.filter(r => r.synced).length}</b></button>
      <button onClick={()=>go("review")}>已复核警告<b>{data.total-data.states.pending} / {data.total}</b></button>
      <button onClick={()=>go("repairs")}>已修复<b>{data.states.fixed}</b></button>
    </div>
    <p>账户数据按钱包地址隔离。退出后仍可用同一钱包恢复已保存报告。仅本次会话的记录请先在审计历史中保存。</p>
  </section>;
}

export function Settings({dark, setDark, preferences, update, environment}) {
  return <section className="card settings">
    <header><h2>工作台偏好</h2><small>保存在当前浏览器</small></header>
    {[["深色主题",dark,setDark],["默认自动保存到账户",preferences.keep,value=>update("keep",value)],
      ["默认使用 AI 深度审计",preferences.deep,value=>update("deep",value)]].map(([label,value,change]) =>
      <label key={label} className="save-pref">{label}<input type="checkbox" role="switch" checked={value} onChange={e=>change(e.target.checked)}/></label>)}
    <p className="footnote">修改默认值会同步更新当前审计配置。合约审计页的单次设置不改变这里的偏好。深度审计会向配置的模型服务发送源码。</p>
    <label className="save-pref">启动页面<select value={preferences.home} onChange={e=>update("home",e.target.value)}>
      <option value="overview">数据概览</option><option value="scan">合约审计</option><option value="history">审计历史</option>
    </select></label>
    <div className="save-pref">服务环境<div className="row">{environment}<a href={API_URL+"/docs"} target="_blank" rel="noreferrer">API 文档 ↗</a></div></div>
  </section>;
}
