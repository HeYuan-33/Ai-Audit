import { LEVELS } from "./records.js";
import { categoryOf } from "./findingDetails.js";
import { reviewState, STATES } from "./warnings.js";

export const projectName = r => r.project || r.contract;
export const activeStates = ["confirmed", "repairing", "verifying", "fixed"];
export const percent = n => n == null ? "—" : (n * 100).toFixed(1).replace(/\.0$/, "") + "%";
export const ratio = (n, total) => total ? n / total : null;

export function byProject(records) {
  const groups = new Map();
  for (const r of records) {
    const key = projectName(r);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(r);
  }
  return [...groups].map(([name, reports]) => ({name, reports:reports.sort((a,b) => b.time - a.time)}));
}

export function activityFor(r, change) {
  const previous = reviewState(r, change.index);
  const note = change.note?.trim() || "";
  const activity = r.activity || [];
  if (change.state === previous && !note) return activity;
  return [...activity, {...change, note, previous, at:Date.now()}];
}

export function stats(records) {
  const levels = Object.fromEntries(Object.keys(LEVELS).map(k => [k,0]));
  const states = Object.fromEntries(Object.keys(STATES).map(k => [k,0]));
  const types = new Map();
  let total = 0;
  for (const r of records) {
    r.findings.forEach((f,i) => {
      states[reviewState(r,i)]++;
      if (Object.hasOwn(levels, f.severity)) levels[f.severity]++;
      const type = categoryOf(f);
      types.set(type, (types.get(type) || 0) + 1);
      total++;
    });
  }
  const tracked = activeStates.reduce((sum,key) => sum + states[key], 0);
  return { levels, states, total, tracked, repairRate:ratio(states.fixed, tracked),
    types:[...types].sort((a,b) => b[1] - a[1]) };
}

const dayKey = d => [d.getFullYear(), d.getMonth()+1, d.getDate()].join("-");
export function trend(records, days, now = new Date()) {
  const counts = new Map();
  for (const r of records) {
    const key = dayKey(new Date(r.time));
    counts.set(key, (counts.get(key) || 0) + 1);
  }
  return Array.from({length:days}, (_,i) => {
    const day = new Date(now.getFullYear(), now.getMonth(), now.getDate() - days + i + 1);
    return {label:(day.getMonth()+1) + "/" + day.getDate(), count:counts.get(dayKey(day)) || 0};
  });
}

export function metrics(rows) {
  if (!Array.isArray(rows) || !rows.length || rows.length > 30) throw new Error("格式错误");
  return rows.map(row => {
    const {name, tp, fp, fn, analyzed, failed, seconds} = row;
    if (typeof name !== "string" || !name.trim() || name.length > 100 ||
      ![tp, fp, fn, analyzed, failed].every(v => Number.isSafeInteger(v) && v >= 0) ||
      !Number.isFinite(seconds) || seconds < 0) throw new Error("指标无效");
    return {name, tp, fp, fn, analyzed, failed, precision:ratio(tp, tp+fp), recall:ratio(tp, tp+fn),
      f1:ratio(2*tp, 2*tp+fp+fn), fdr:ratio(fp, tp+fp), complete:ratio(analyzed, analyzed+failed),
      duration:ratio(seconds, analyzed)};
  });
}
