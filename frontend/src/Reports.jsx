import { useState } from "react";
import { Icon, Modal, Tool } from "./ui";
import { compareFindings } from "./comparison";
import { categoryOf, findingDetails } from "./findingDetails";
import Coverage from "./Coverage.jsx";
import { dateLabel, LEVELS, mode, pending, VERDICT } from "./records";
import { confirmedCount } from "./confirmedReport";
import { displayNote, filterWarnings, reviewState, STATES } from "./warnings.js";
import { activeStates, byProject, projectName } from "./workspace";

function Tag({ level }) {
  return <span className={"tag " + level}>{LEVELS[level] || level}</span>;
}

function Search({ value, change, placeholder }) {
  return <label className="search"><Icon name="search" size={16}/><input type="search" aria-label={placeholder} value={value} onChange={e => change(e.target.value)} placeholder={placeholder}/></label>;
}

const matches = (item, query) => item.toLowerCase().includes(query.toLowerCase().trim());


export function History({ records, open, go, save, remove, syncStatus, refresh, exportReport, compact = false }) {
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState("");
  const stored = records.filter(r => r.synced).length;
  const visible = compact ? records.slice(0,3) : records.filter(r => matches([r.contract,r.project,r.version].join(" "), query) && (!scope || mode(r) === scope));
  return <section className="card history">
    <header><h2><Icon name="history" size={20}/>{compact ? "最近审计" : "审计记录"}</h2>
      {compact ? <button className="link" onClick={() => go("history")}>查看全部 <Icon name="right" size={15}/></button> :
        <div className="row"><Search value={query} change={setQuery} placeholder="搜索合约、项目、版本"/>
        <select aria-label="审计模式" value={scope} onChange={e => setScope(e.target.value)}><option value="">全部模式</option>
          {["标准审计","AI 深度审计","混合审计"].map(m => <option key={m}>{m}</option>)}</select></div>}
    </header>
    {!compact && refresh && <div className="history-account">
      <span className="row"><Icon name="database" size={16}/>{syncStatus === "loading" ? "正在同步账户历史" :
        syncStatus === "failed" ? "账户历史暂未同步" : "账户已保存 " + stored + " 份报告"}</span>
      <button className="link" onClick={refresh} disabled={syncStatus === "loading"}>刷新记录</button>
    </div>}
    {visible.map(r => <div className="record" key={r.id}>
      <button className="record-main" onClick={() => open(r.id)}>
        <span className="tile"><Icon name="file" size={20}/></span>
        <span className="record-name"><strong className="ellipsis">{r.contract}</strong><small>{[r.project,r.version,dateLabel(r),r.status === "partial" && "部分完成"].filter(Boolean).join(" · ")}</small></span>
        <span className="record-mode">{mode(r)}</span>
        <span className="record-count">{r.findings.length} 条警告</span>
        <span className={"tag " + (r.demo ? "demo" : r.synced ? "done" : "medium")}>
          {r.demo ? "示例" : r.synced ? "已存到账户" : r.saved ? "仅此浏览器" : "本次会话"}</span>
        <Icon name="right" size={16}/>
      </button>
      {!compact && <div className="row">
        {!r.demo && !r.synced && <button className="link" disabled={!refresh || syncStatus === "loading"}
          onClick={() => save(r)}>保存到账户</button>}
        <HistoryDownload r={r} exportReport={exportReport}/>
        {!r.demo && <Tool name="clear" label="删除报告" onClick={() => remove(r)} />}
      </div>}
    </div>)}
    {!visible.length && <div className="empty">{records.length ? "没有符合条件的记录" :
      syncStatus === "loading" ? "正在读取已保存的报告…" : syncStatus === "failed" ? "请重试加载账户历史。" : "暂无报告，完成审计后会显示在这里。"}</div>}
  </section>;
}

function HistoryDownload({ r, exportReport }) {
  const count = confirmedCount(r);
  return <Tool name="download" disabled={!count} onClick={() => exportReport(r)}
    label={count ? "导出已确认漏洞（" + count + " 条）· Markdown" : "请先在报告中将漏洞标为已确认"}/>;
}

function Decision({ r, idx, decide, title }) {
  const state = reviewState(r, idx);
  return <select className="review-decision" data-review={state} aria-label={"人工复核 " + title} value={state}
    onChange={e => decide(r, idx, e.target.value)}>
    {Object.entries(STATES).map(([id, label]) => <option key={id} data-review={id} value={id}>{label}</option>)}
  </select>;
}

function ReviewBadge({ r, idx }) {
  const state = reviewState(r, idx);
  return <span className="tag" data-review={state} title="人工复核状态">{STATES[state]}</span>;
}

function Timeline({ r, idx, decide }) {
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);
  const events = (r.activity || []).filter(event => event.index === idx).reverse();
  async function save(e) {
    e.preventDefault();
    if (!note.trim() || saving) return;
    setSaving(true);
    if (await decide(r, idx, reviewState(r,idx), note.trim())) setNote("");
    setSaving(false);
  }
  return <div className="timeline">
    <h3>处理记录 · {events.length}</h3>
    <form className="row" onSubmit={save}>
      <input aria-label="处理备注" placeholder="记录复核依据、修复说明或验证结果" maxLength={500} disabled={saving} value={note} onChange={e=>setNote(e.target.value)}/>
      <button className="outline" disabled={saving || !note.trim()}>添加备注</button>
    </form>
    {events.map((event, i) => <div key={i} className="timeline-entry">
      <small>{new Date(event.at).toLocaleString("zh-CN")} · {event.previous === event.state ? "备注" : STATES[event.previous]+" → "+STATES[event.state]}</small>
      {event.note && <p>{event.note}</p>}
    </div>)}
  </div>;
}

function Finding({ r, idx, decide, show = false }) {
  const f = r.findings[idx];
  const details = findingDetails(f);
  const [expanded, setExpanded] = useState(show);
  return <article className="finding">
    <div className="finding-head">
      <button aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
        <Icon name={expanded ? "down" : "right"} size={16}/><Tag level={f.severity}/>
        <span><strong className="finding-title"><span>标题</span>{details.title}</strong><small>{f.location_ref} · {categoryOf(f)}{f.review && " · " + VERDICT[f.review.verdict]}</small></span>
      </button>
      <Decision r={r} idx={idx} decide={decide} title={details.title}/>
    </div>
    {expanded && <><FindingContent f={f} details={details}/><Timeline r={r} idx={idx} decide={decide}/></>}
  </article>;
}

function FindingContent({ f, details }) {
  const confidence = f.confidence_label || f.confidence;
  return <div className="finding-content">
      <div className="row"><span>来源 {f.sources?.join(" / ") || "未知"}</span><span>置信度 {({high:"高", medium:"中", low:"低"})[confidence] || "未知"}</span>
        {f.swc_id && <span>{f.swc_id}</span>}{f.cross_confirmed && <span>多工具确认</span>}</div>
      <dl className="finding-details">
        <div><dt>总结</dt><dd>{details.summary}</dd></div>
        <div><dt>详细描述</dt><dd>{details.description}</dd></div>
        <div><dt>影响</dt><dd>{details.impact}</dd></div>
      </dl>
      {f.evidence && <><h3>代码证据</h3><pre>{f.evidence}</pre></>}
      {f.review && <><h3>模型复核 · {VERDICT[f.review.verdict]}</h3><p>{f.review.reasoning}</p><pre>{f.review.evidence}</pre></>}
      <div className="advice"><h3>修复建议</h3><p>{details.recommendation}</p></div>
      {details.originalText && <details className="original-finding"><summary>查看工具原文</summary><pre>{details.originalText}</pre></details>}
      {f.references?.filter(u => /^https?:\/\//i.test(u)).map((u, i) =>
        <a href={u} key={u} target="_blank" rel="noreferrer">参考资料 {i + 1} ↗</a>)}
    </div>;
}

export function Report({ r, decide, save, go, back, exportReport }) {
  const [scope, setScope] = useState("");
  const confirmed = confirmedCount(r);
  const counts = Object.keys(LEVELS).map(level => [level, r.findings.filter(f => f.severity === level).length]);
  return <>
    <header className="report-title">
      <div><button className="link" onClick={back}><Icon name="back" size={15}/>返回</button>
        <h1>{r.contract}</h1><p>{[r.project,r.version,dateLabel(r),mode(r)].filter(Boolean).join(" · ")} · {pending(r)} 项待复核
          {!r.demo && (r.synced ? " · 已存到账户" : r.saved ? " · 仅此浏览器" : " · 本次会话")}</p></div>
      <div className="report-actions">
        <div className="row">
          {!r.demo && !r.synced && <button className="outline" onClick={() => save(r)}><Icon name="save"/>保存到账户</button>}
          <button className="outline" onClick={() => go("compare", r.id)}><Icon name="compare"/>对比</button>
          <button className="outline" disabled={!confirmed} onClick={() => exportReport(r,true)}>导出 JSON</button>
          <button className="primary" disabled={!confirmed} onClick={() => exportReport(r)}><Icon name="download"/>导出 Markdown</button>
        </div>
        <small role="status">{confirmed ? "仅导出人工已确认的 " + confirmed + " 条漏洞" : "请先将漏洞标为「已确认」再导出"}</small>
      </div>
    </header>
    {r.files?.length > 0 ? <Coverage report={r}/> :
      r.status === "partial" && <div className="warning">部分文件分析失败，报告仅覆盖已完成的文件。</div>}
    <section className="card summary">
      <div className="levels">
        <button aria-pressed={!scope} onClick={() => setScope("")}>全部 <b>{r.findings.length}</b></button>
        {counts.map(([level, count]) => <button key={level} aria-pressed={level === scope} disabled={!count} onClick={() => setScope(scope === level ? "" : level)}>
          <i className={"dot " + level}/>{LEVELS[level]} <b>{count}</b>
        </button>)}
      </div>
      {r.findings.length > 0 && <div className="bar">{counts.map(([level, count]) => count > 0 && <span className={level} style={{flex: count}} key={level}/>)}</div>}
      {!r.files?.length && r.notes.map((note,i) => <p key={i}>{displayNote(note)}</p>)}
    </section>
    <WarningList records={[r]} scope={scope} decide={decide}/>
  </>;
}

export function ReviewQueue({ records, decide, open, view="review", initialStatus }) {
  const [project,setProject] = useState("");
  const [scope,setScope] = useState("");
  const groups = byProject(records);
  const selected = project ? records.filter(r => projectName(r) === project) : records;
  return <>
    <div className="row">
      <select aria-label="选择项目" value={project} onChange={e=>setProject(e.target.value)}>
        <option value="">全部项目</option>
        {groups.map(g => <option key={g.name} value={g.name}>{g.name}</option>)}
      </select>
      <select aria-label="风险等级" value={scope} onChange={e=>setScope(e.target.value)}>
        <option value="">全部风险等级</option>
        {Object.entries(LEVELS).map(([key,name]) => <option key={key} value={key}>{name}</option>)}
      </select>
    </div>
    <WarningList key={project} records={selected} decide={decide} open={open} queue={view} scope={scope} initialStatus={initialStatus}/>
  </>;
}

function WarningList({ records, scope, decide, open, queue = false, initialStatus }) {
  const [status, setStatus] = useState(initialStatus || (queue === "review" ? "pending" : ""));
  const [limit,setLimit] = useState(30);
  const allowed = queue === "repairs" ? activeStates : null;
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [disputed, setDisputed] = useState(false);
  const { entries, counts, matched, total, done, categories } = filterWarnings(records, {
    query, scope, category, disputed, status, searchContract: queue, allowed,
  });
  return <section className="card">
    <header>
      {queue === "review" ? <h2><Icon name="review"/>复核进度 · {done} / {total}</h2> :
        <h2>{queue === "repairs" ? "修复记录" : queue ? "漏洞列表" : "审计警告"} · {entries.length}</h2>}
      <div className="row warning-tools">
        <Search placeholder={queue ? "搜索合约或警告" : "搜索警告、文件、SWC"} value={query} change={setQuery}/>
        <select aria-label="警告类型" value={category} onChange={e => setCategory(e.target.value)}>
          <option value="">全部警告类型</option>
          {categories.map(([name, count]) => <option key={name} value={name}>{name} · {count}</option>)}
        </select>
        <label><input type="checkbox" checked={disputed} onChange={e => setDisputed(e.target.checked)}/>模型疑似误报</label>
      </div>
    </header>
    {queue === "review" && <progress aria-label="复核进度" max={total || 1} value={done}/>}
    <div className="review-filters" role="group" aria-label="按人工复核状态分类">
      <button aria-pressed={!status} onClick={() => setStatus("")}>全部状态 <b>{matched}</b></button>
      {Object.entries(STATES).filter(([key])=>!allowed || allowed.includes(key)).map(([key, label]) =>
        <button key={key} data-review={key} aria-pressed={key === status} onClick={() => setStatus(key)}>
          <i className="dot"/>{label} <b>{counts[key]}</b>
        </button>)}
    </div>
    {entries.slice(0,queue ? limit : entries.length).map(({r, i}) => queue ? <div className="queue" key={r.id + ":" + i}>
      <button className="link" onClick={() => open(r.id)}>{[r.project,r.contract,r.version,dateLabel(r),"#"+(i+1)].filter(Boolean).join(" · ")} <Icon name="external" size={14}/></button>
      <Finding r={r} idx={i} decide={decide}/>
    </div> : <Finding key={i} r={r} idx={i} decide={decide} show={i === 0}/>)}
    {queue && entries.length > limit && <div className="row end"><button className="outline" onClick={()=>setLimit(limit+30)}>加载更多 · 还有 {entries.length-limit} 条</button></div>}
    {!entries.length && <div className="empty">{total ? "没有符合条件的警告" : allowed ? "暂无修复记录。将漏洞标为「已确认」后可在此跟踪。" : "已完成的分析范围内没有警告"}</div>}
  </section>;
}

function DifferenceDetails({ first, second, group, start, close }) {
  const [label, items] = group;
  const [index, setIndex] = useState(start);
  const [baseline, setBaseline] = useState(items[start].after === null);
  const { before, after } = items[index];
  const paired = before !== null && after !== null;
  const report = baseline ? first : second;
  const position = baseline ? before : after;
  const finding = report.findings[position];
  const details = findingDetails(finding);
  return <Modal className="difference-modal" title={"漏洞详情 · " + label} close={close}>
    {paired && <div className="difference-switch" role="group" aria-label="查看对应报告">
      <button aria-pressed={baseline} onClick={() => setBaseline(true)}>
        基准报告 <Tag level={first.findings[before].severity}/>
      </button>
      <button aria-pressed={!baseline} onClick={() => setBaseline(false)}>
        对比报告 <Tag level={second.findings[after].severity}/>
      </button>
    </div>}
    <div className="difference-body" key={report.id + ":" + position} tabIndex={0} aria-label="漏洞内容" role="region">
      <div className="difference-heading">
        <small>{baseline ? "基准报告" : "对比报告"} · {report.contract} · {mode(report)} · {dateLabel(report)}</small>
        <h3><Tag level={finding.severity}/>{details.title}</h3>
        <div className="row">
          <span>{finding.location_ref} · {categoryOf(finding)}</span>
          <span>人工复核 <ReviewBadge r={report} idx={position}/></span>
        </div>
      </div>
      <FindingContent f={finding} details={details}/>
    </div>
    {items.length > 1 && <div className="difference-pager">
      <button className="outline" disabled={index === 0} onClick={() => setIndex(index - 1)}>
        <Icon name="back" size={15}/>上一条
      </button>
      <small aria-live="polite">{index + 1} / {items.length}</small>
      <button className="outline" disabled={index === items.length - 1} onClick={() => setIndex(index + 1)}>
        下一条<Icon name="arrow" size={15}/>
      </button>
    </div>}
  </Modal>;
}

function DifferenceGrid({ first, second }) {
  const [selection, setSelection] = useState(null);
  const groups = compareFindings(first.findings, second.findings);
  return <div className="diff-grid">{groups.map(([label, items], group) =>
    <section key={label} className="card">
      <header><h2>{label}</h2><strong>{items.length}</strong></header>
      {!items.length && <div className="empty">暂无条目</div>}
      {items.map(({before, after}, index) => {
        const original = before === null ? null : first.findings[before];
        const f = after === null ? original : second.findings[after];
        return <button className="difference" key={index} aria-haspopup="dialog"
          onClick={() => setSelection({group, index})}>
          <span className="row">
            {original && original.severity !== f.severity &&
              <><Tag level={original.severity}/><Icon name="arrow" size={14}/></>}
            <Tag level={f.severity}/>
            <ReviewBadge r={after === null ? first : second} idx={after ?? before}/>
            <span className="difference-link">查看详情 <Icon name="right" size={14}/></span>
          </span>
          <strong>{findingDetails(f).title}</strong>
          <small>{f.location_ref}</small>
        </button>;
      })}
    </section>
  )}
  {selection && <DifferenceDetails first={first} second={second} group={groups[selection.group]}
    start={selection.index} close={() => setSelection(null)}/>}
  </div>;
}

export function Compare({ records, target, baseline }) {
  const [a, setA] = useState(baseline || records.find(r => r.id !== target)?.id);
  const [b, setB] = useState(target);
  const second = records.find(r => r.id === b) || records[0];
  const first = records.find(r => r.id === a && a !== second.id) || records.find(r => r !== second);
  function pick(label, selected, other, setter) {
    return <label>{label}
      <select value={selected.id} onChange={e => setter(e.target.value)}>
        {records.map(r => <option key={r.id} value={r.id} disabled={r.id === other.id}>
          {[r.project,r.contract,r.version,mode(r),dateLabel(r)].filter(Boolean).join(" · ")}
        </option>)}
      </select>
    </label>;
  }
  return <>
    <div className="card choices">
      {pick("基准报告", first, second, setA)}
      <Tool name="compare" label="交换报告" onClick={() => {setA(second.id);setB(first.id);}}/>
      {pick("对比报告", second, first, setB)}
    </div>
    {first.demo && second.demo && <p className="notice">示例对比取自同一份历史报告，左、右可分别查看静态条目与完整条目，不计入真实审计。</p>}
    {Boolean(first.demo) !== Boolean(second.demo) && <p className="warning">当前有一份报告是教学示例。请选取同一合约的两份实际报告来核对变更。</p>}
    {(first.contract !== second.contract || [first,second].some(r => r.status === "partial")) &&
      <div className="warning">合约名称不同或文件覆盖不完整，请先核对比较范围。</div>}
    <DifferenceGrid key={first.id + ":" + second.id} first={first} second={second}/>
  </>;
}
