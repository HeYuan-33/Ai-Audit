import { useState } from "react";
import { Icon, Modal } from "./ui";
import { LEVELS, dateLabel, mode, pending } from "./records";
import { STATES } from "./warnings";
import { byProject, percent, stats, trend } from "./workspace";
import { History } from "./Reports";

function Trend({ records }) {
  const [days, setDays] = useState(7);
  const points = trend(records, days);
  const max = Math.max(1, ...points.map(p => p.count));
  return <section className="card">
    <header><h2>审计趋势</h2><div className="segments">{[7,30].map(n =>
      <button key={n} aria-pressed={days === n} onClick={() => setDays(n)}>近 {n} 天</button>)}</div></header>
    <div className="trend" aria-label="每日审计报告数">
      {points.map(({label,count},i) => <div key={label} title={label + " · " + count + " 份报告"}>
        <div style={{height:(100*count/max) + "%"}}>{count > 0 && <small>{count}</small>}</div>
        {(days === 7 || i % 6 === 0 || i === days-1) && <small>{label}</small>}
      </div>)}
    </div>
  </section>;
}

function Risk({ data }) {
  let position = 0;
  const stops = Object.keys(LEVELS).map((k,i) => {
    const start = position;
    position += (data.levels[k] / (data.total || 1))*100;
    return ["#dd277c","#e64949","#ed9e2b","#477aff","#93a4bd","#20ac80"][i]+" "+start+"% "+position+"%";
  });
  const background = data.total ? "conic-gradient(" + stops.join(",") + ",var(--line) 0)" : "var(--line)";
  return <section className="card"><header><h2>风险等级分布</h2><small>全部警告</small></header>
    <div className="risk-chart">
      <div className="ring" style={{background}}><div><strong>{data.total}</strong><small>警告总数</small></div></div>
      <div>{Object.entries(LEVELS).map(([key,label]) => <div key={key} className="row">
        <i className={"dot "+key}/>{label}<b>{data.levels[key]}</b></div>)}</div>
    </div>
  </section>;
}

export function Overview({ records, go, historyProps }) {
  const data = stats(records);
  const cards = [
    ["history","累计审计",records.length,"history"],
    ["shield","已确认漏洞",data.states.confirmed,"issues"],
    ["review","待复核警告",data.states.pending,"review"],
    ["repairs","修复率",percent(data.repairRate),"repairs"],
  ];
  return <>
    <div className="kpis">{cards.map(([icon,label,value,page]) =>
      <button className="card" key={icon} onClick={() => go(page)}>
        <span className="tile"><Icon name={icon} size={22}/></span>
        <span>{label}<strong>{value}</strong></span><Icon name="right" size={15}/>
      </button>)}</div>
    <div className="overview-grid"><Trend records={records}/><Risk data={data}/>
      <section className="card"><header><h2>常见警告类型</h2><small>数量前 10</small></header>
        {!data.types.length && <div className="empty">尚无警告记录</div>}
        {data.types.slice(0,10).map(([type,count]) => <div className="meter-line" key={type}>
          <span className="ellipsis" title={type}>{type}</span>
          <div><i style={{width:100*count/data.types[0][1]+"%"}}/></div><b>{count}</b>
        </div>)}
      </section>
      <section className="card"><header><h2>复核状态</h2><button className="link" onClick={() => go("review")}>进入复核中心 <Icon name="right" size={14}/></button></header>
        {Object.entries(STATES).map(([key,label]) => <div className="meter-line" key={key} data-review={key}>
          <span>{label}</span><div><i style={{width:100*data.states[key]/(data.total||1)+"%"}}/></div><b>{data.states[key]}</b>
        </div>)}
        <p className="footnote">按报告条目统计。修复率为已修复数除以已确认、修复中、待验证和已修复的合计。</p>
      </section>
    </div>
    <History {...historyProps} records={records} compact/>
  </>;
}

function Assign({ r, groups, close, assign }) {
  const [project, setProject] = useState(r.project || "");
  const [version, setVersion] = useState(r.version || "");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    const ok = await assign(r, {project:project.trim(), version:version.trim()});
    setBusy(false);
    if (ok) close();
    else setFailed(true);
  }
  return <Modal title="设置项目与版本" close={close}>
    <form className="workspace-form" onSubmit={submit}>
      <p>{r.contract} · {dateLabel(r)}</p>
      <label>项目名称<input list="project-list" maxLength={200} value={project} placeholder={r.contract} onChange={e => setProject(e.target.value)}/></label>
      <datalist id="project-list">{groups.map(g => <option key={g.name} value={g.name}/>)}</datalist>
      <label>版本标记<input maxLength={64} value={version} placeholder="例如 v1.2.0" onChange={e => setVersion(e.target.value)}/></label>
      <p>输入新名称可创建分组，选择已有名称可合并项目。留空按文件名归组。</p>
      {failed && <div className="error" role="alert">未能保存，请检查登录状态和服务版本后重试。</div>}
      <div className="row end"><button type="button" className="outline" onClick={close}>取消</button>
        <button className="primary" disabled={busy}>{busy ? "正在保存" : "保存归属"}</button></div>
    </form>
  </Modal>;
}

export function Projects({records, open, compare, assign, go}) {
  const [query,setQuery] = useState("");
  const [editing, setEditing] = useState(null);
  const groups = byProject(records);
  const visible = groups.filter(g => [g.name,...g.reports.flatMap(r => [r.contract, r.version])].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  return <>
    <header><h2>{groups.length} 个项目 · {records.length} 份报告</h2>
      <label className="search"><Icon name="search" size={16}/><input type="search" placeholder="搜索项目、文件、版本" aria-label="搜索项目" value={query} onChange={e=>setQuery(e.target.value)}/></label>
    </header>
    {visible.map(({name,reports}) => <section className="card project-group" key={name}>
      <header><h2><Icon name="projects"/>{name}<small>{reports.length} 份报告</small></h2>
        {reports.length > 1 && <button className="outline" onClick={() => compare(reports[1], reports[0])}><Icon name="compare"/>对比最近两次</button>}
      </header>
      {reports.map((r,i) => <div className="project-item" key={r.id}>
        <button onClick={() => open(r.id)}><strong>{r.contract}</strong><small>{mode(r)} · {dateLabel(r)} · {pending(r)} 项待复核</small></button>
        <span className="tag low">{r.version || "未标版本"}</span>
        {i > 0 && <button className="link" onClick={() => compare(r, reports[0])}>与最新对比</button>}
        <button className="outline" onClick={() => setEditing(r)}>设置归属</button>
      </div>)}
    </section>)}
    {!visible.length && <div className="card empty">{records.length ? "没有匹配的项目" :
      <button className="link" onClick={() => go("scan")}>完成首次审计后自动创建项目，前往合约审计 →</button>}</div>}
    {editing && <Assign r={editing} groups={groups} close={() => setEditing(null)} assign={assign}/>}
  </>;
}
