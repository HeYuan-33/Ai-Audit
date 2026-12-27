import { useState } from "react";
import { LEVELS, dateLabel } from "./records";
import { Icon } from "./ui";
import { STATES } from "./warnings";
import { percent, projectName } from "./workspace";
import { progress, projectCsv, projectRows, reportScope } from "./auditStats";

const periods = [[0,"全部时间"],[7,"近 7 天"],[30,"近 30 天"],[90,"近 90 天"]];
const scopeNames = ["全部报告","按合约取最新"];
const localDate = date => [date.getFullYear(),String(date.getMonth()+1).padStart(2,"0"),String(date.getDate()).padStart(2,"0")].join("-");

function download(rows,days,latest,now) {
  const start = new Date(now.getFullYear(),now.getMonth(),now.getDate()-days+1);
  const period = days ? localDate(start)+" 至 "+localDate(now) : "截至 "+localDate(now);
  const csv = projectCsv(rows,period,scopeNames[Number(latest)]);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
  a.download = "审计统计-"+localDate(now)+".csv";
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}

function Breakdown({title,values,labels,denominator}) {
  return <section className="card">
    <header><h2>{title}</h2><small>共 {denominator} 条</small></header>
    {Object.entries(values).map(([key,n])=><div className="meter-line stats-line" key={key} data-review={key}>
      <span>{labels[key]}</span><div><i className={key} style={{width:100*n/(denominator||1)+"%"}}/></div><b>{n}</b>
    </div>)}
  </section>;
}

export function AuditStats({records,open,go}) {
  const [project,setProject] = useState("");
  const [days,setDays] = useState(0);
  const [latest,setLatest] = useState(true);
  const [expanded,setExpanded] = useState("");
  const projects = [...new Set(records.filter(r=>!r.demo).map(projectName))].sort((a,b)=>a.localeCompare(b,"zh-CN"));
  const now = new Date();
  const selected = projects.includes(project) ? project : "";
  const filtered = reportScope(records,{project:selected,days,latest},now);
  const rows = projectRows(filtered);
  const summary = progress(filtered);
  const {levels,states,tracked,rate,incomplete} = summary;
  const cards = [["纳入报告",filtered.length,"共 "+rows.length+" 个项目"],["待处理风险",summary.open,"待复核 "+states.pending+" 条"],
    ["严重与高危待处理",summary.urgent,"涉及 "+rows.filter(r=>r.urgent).length+" 个项目"],
    ["修复率",percent(rate),"已修复 "+states.fixed+" / "+tracked+" 条"]];
  return <>
    <section className="card stats-panel">
      <header>
        <div className="row">
          <select aria-label="选择项目" value={selected} onChange={e=>setProject(e.target.value)}>
            <option value="">全部项目</option>{projects.map(name=><option key={name}>{name}</option>)}
          </select>
          <select aria-label="报告日期范围" value={days} onChange={e=>setDays(Number(e.target.value))}>
            {periods.map(([n,label])=><option key={n} value={n}>{label}</option>)}
          </select>
          <div className="segments">{scopeNames.map((label,i)=>
            <button key={label} aria-pressed={latest===Boolean(i)} onClick={()=>setLatest(Boolean(i))}>{label}</button>)}</div>
        </div>
        <button className="primary" disabled={!rows.length} onClick={()=>download(rows,days,latest,now)}>
          <Icon name="download"/>导出项目统计</button>
      </header>
      <p className="footnote">{latest ? "每个项目下，同名合约只统计所选时间内最新的一份报告。" : "逐份统计报告，同一问题在不同报告中可能重复计入。"}复核和修复进度以当前状态为准，不含教学示例、提示和优化。</p>
    </section>
    {!rows.length ? <section className="card empty">
      {projects.length ? <>所选范围内没有报告。<button className="link" onClick={()=>{setProject("");setDays(0);}}>清除筛选</button></> :
        <>暂无可统计的审计记录。<button className="link" onClick={()=>go("history")}>查看审计历史</button></>}
    </section> : <>
      {incomplete>0 && <p className="warning">有 {incomplete} 份报告只完成了部分文件，统计仅包含已返回的记录。</p>}
      <div className="kpis stats-cards">{cards.map(([title,value,description])=><div key={title} className="card">
        {title}<strong>{value}</strong><small>{description}</small>
      </div>)}</div>
      <div className="overview-grid">
        <Breakdown title="待处理风险等级" values={levels} labels={LEVELS} denominator={summary.open}/>
        <Breakdown title="复核与修复状态" values={states} labels={STATES} denominator={tracked+states.pending+states.dismissed}/>
      </div>
      <section className="card">
        <header><h2>项目处理进度</h2><small>按未处理的严重与高危数量优先排列，点击项目查看报告</small></header>
        <div className="result-table"><table><thead><tr>
          {["项目","报告","待处理","严重与高危","待复核","已确认","修复中","待验证","已修复","修复率"].map(h=><th key={h}>{h}</th>)}
        </tr></thead>
        {rows.map(r=><tbody key={r.name}>
          <tr><td><button className="link" aria-expanded={expanded===r.name} onClick={()=>setExpanded(expanded===r.name ? "" : r.name)}>
            <Icon name="down" size={14}/>{r.name}</button></td><td>{r.items.length}</td><td>{r.open}</td>
            <td className={r.urgent ? "stats-urgent" : ""}>{r.urgent}</td>
            {["pending","confirmed","repairing","verifying","fixed"].map(k=><td key={k}>{r.states[k]}</td>)}
            <td>{percent(r.rate)}</td></tr>
          {expanded===r.name && r.items.map(item=><tr key={item.id} className="stats-detail">
            <td colSpan={10}><button className="link" onClick={()=>open(item.id)}>{item.contract} {item.version} ↗</button>
              <small>　{dateLabel(item)} · {item.status==="partial" ? "部分完成" : "已完成"} · 待处理 {progress([item]).open} 条</small></td>
          </tr>)}
        </tbody>)}
        </table></div>
        <p className="footnote">待处理包含待复核、已确认、修复中和待验证。修复率按已修复数除以已确认、修复中、待验证和已修复的合计计算。没有进入修复流程的记录时显示「—」。</p>
      </section>
    </>}
  </>;
}
