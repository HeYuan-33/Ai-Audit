import { projectName, ratio, percent, activeStates } from "./workspace.js";
import { reviewState } from "./warnings.js";

export function reportScope(records,{project="",days=0,latest=true},now=new Date()) {
  const from = days ? new Date(now.getFullYear(),now.getMonth(),now.getDate()-days+1).getTime() : -Infinity;
  const seen = new Set();
  return records.filter(r=>!r.demo && (!project || projectName(r)===project) && r.time>=from && r.time<=now.getTime())
    .sort((a,b)=>b.time-a.time)
    .filter(r=>{
      const key = JSON.stringify([projectName(r),r.contract]);
      if (latest && seen.has(key)) return false;
      seen.add(key);
      return true;
    });
}

export function progress(records) {
  const levels = {critical:0,high:0,medium:0,low:0};
  const states = {pending:0,confirmed:0,repairing:0,verifying:0,fixed:0,dismissed:0};
  let incomplete = 0;
  for (const r of records) {
    if (r.status==="partial") incomplete++;
    r.findings.forEach((f,i)=>{
      if (!Object.hasOwn(levels,f.severity)) return;
      const state = reviewState(r,i);
      states[state]++;
      if (state!=="fixed" && state!=="dismissed") levels[f.severity]++;
    });
  }
  const tracked = activeStates.reduce((n,k)=>n+states[k],0);
  const open = tracked-states.fixed+states.pending;
  return {levels,states,tracked,open,urgent:levels.high+levels.critical,incomplete,rate:ratio(states.fixed,tracked)};
}

export function projectRows(records) {
  const groups = new Map();
  for (const r of records) {
    const name = projectName(r);
    if (!groups.has(name)) groups.set(name,[]);
    groups.get(name).push(r);
  }
  return [...groups].map(([name,items])=>({name,items,...progress(items)}))
    .sort((a,b)=>b.urgent-a.urgent || b.open-a.open || a.name.localeCompare(b.name,"zh-CN"));
}

function csvCell(value) {
  const text = String(value);
  const safe = /^[\s]*[=+\-@]/.test(text) ? "'"+text : text;
  return '"'+safe.replaceAll('"','""')+'"';
}

export function projectCsv(rows, period, scope) {
  const lines = [["项目","报告日期范围","统计范围","报告数","未完整报告","待处理","严重","高危","中危","低危",
    "待复核","已确认","修复中","待验证","已修复","误报","修复率"]];
  for (const {name,items,incomplete,open,levels,states,rate} of rows) {
    lines.push([name,period,scope,items.length,incomplete,open,levels.critical,levels.high,levels.medium,levels.low,
      states.pending,states.confirmed,states.repairing,states.verifying,states.fixed,states.dismissed,percent(rate)]);
  }
  return "\uFEFF"+lines.map(row=>row.map(csvCell).join(",")).join("\r\n")+"\r\n";
}
