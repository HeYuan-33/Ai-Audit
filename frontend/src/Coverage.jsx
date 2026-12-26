import { useMemo, useState } from "react";
import { coverage, failureCsv } from "./coverageData.js";
import { displayNote } from "./warnings.js";
import { Icon, Tool } from "./ui";
import "./Coverage.css";

function exportFailures(name, files) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([failureCsv(files)], { type: "text/csv;charset=utf-8" }));
  link.download = name + ".未完成文件.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export default function Coverage({ report, close }) {
  const { files, notes, contract } = report;
  const data = useMemo(() => coverage(files, notes), [files, notes]);
  const { completed, failed, percent, model, knowledge, versions, reasons } = data;
  const [status, setStatus] = useState(failed.length ? "failed" : "all");
  const [version, setVersion] = useState("");
  const [group, setGroup] = useState("");
  const [expanded, setExpanded] = useState(Boolean(failed.length));
  const visible = data.rows.filter(file =>
    (status === "all" || (status === "completed") === (file.status === "completed")) &&
    (!version || version === (file.solc || "未知")) && (!group || group === file.group));

  return <section className="card coverage" aria-label="文件覆盖情况">
    <header>
      <h2><Icon name="pulse"/>文件覆盖情况
        <span className={"tag " + (!completed ? "high" : failed.length ? "medium" : "done")}>
          {!completed ? "未生成报告" : failed.length ? "部分完成" : "全部完成"}
        </span>
      </h2>
      <div className="row">
        {!!failed.length && <button className="outline" onClick={() => exportFailures(contract, failed)}>
          <Icon name="download" size={15}/>导出全部未完成文件 · {failed.length}
        </button>}
        {close && <Tool label="关闭诊断" name="close" onClick={close}/>}
      </div>
    </header>
    <div className="coverage-stats">
      <div className="coverage-ring" style={{"--value": percent + "%"}}><strong>{percent}%</strong></div>
      <div><small>静态分析完成</small><b>{completed} / {files.length}</b></div>
      <div><small>未完成</small><b>{failed.length}</b></div>
      <div><small>模型参与</small><b>{model}</b></div>
      <div><small>知识库参与</small><b>{knowledge}</b></div>
    </div>
    {!!failed.length && <p className="warning" role="status">{completed
      ? "结果仅涵盖已完成的文件，无法据此判断整个项目。"
      : "所有文件均未完成分析，本次没有可用的审计结论。"}</p>}
    <div className="coverage-filters">
      <strong>目标编译器</strong>
      {versions.map(v => <button key={v.version} aria-pressed={version === v.version}
        onClick={() => {setVersion(version === v.version ? "" : v.version); setGroup(""); setStatus("all"); setExpanded(true);}}>
        solc {v.version} · 完成 {v.completed}/{v.total}
      </button>)}
    </div>
    {!!failed.length && <div className="coverage-filters">
      <strong>未完成原因</strong>
      {reasons.map(([reason, count]) => <button key={reason} aria-pressed={group === reason}
        onClick={() => {setGroup(group === reason ? "" : reason); setStatus("failed"); setVersion(""); setExpanded(true);}}>
        {reason.replace(/。$/, "")} · {count}
      </button>)}
    </div>}
    <div className="coverage-files">
      <header>
        <button className="link" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
          <Icon name={expanded ? "down" : "right"} size={15}/>文件明细 · {visible.length}
        </button>
        <div className="row">
          {(group || version || status !== "all") && <button className="link"
            onClick={() => { setGroup(""); setVersion(""); setStatus("all"); setExpanded(true); }}>查看全部</button>}
          <select aria-label="文件状态" value={status} onChange={e => { setStatus(e.target.value); setGroup(""); setExpanded(true); }}>
            <option value="all">全部状态</option><option value="failed">未完成</option><option value="completed">已完成</option>
          </select>
        </div>
      </header>
      {expanded && <div className="coverage-list">
        {visible.map(file => <div key={file.path}>
          <span>{file.path}</span><small>solc {file.solc || "未知"}</small>
          <span className={"tag " + (file.status === "completed" ? "done" : "medium")}>{file.status === "completed" ? "已完成" : "未完成"}</span>
          <span>{file.reason || (file.rag_used ? "静态 + 模型 + 知识库" : file.llm_used ? "静态 + 模型" : "静态分析")}</span>
        </div>)}
        {!visible.length && <p className="empty">没有符合筛选条件的文件</p>}
      </div>}
    </div>
    {!!data.notes.length && <details className="coverage-notes"><summary>其他分析说明 · {data.notes.length}</summary>
      {data.notes.map(note => <p key={note}>{displayNote(note)}</p>)}
    </details>}
  </section>;
}
