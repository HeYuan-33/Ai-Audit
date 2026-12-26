import { categoryOf, findingDetails } from "./findingDetails.js";

export const STATES = { pending: "待复核", confirmed: "已确认", repairing:"修复中", verifying:"待验证", fixed: "已修复", dismissed: "误报" };
export const reviewState = (report, index) => {
  const value = report.decisions?.[index];
  return Object.hasOwn(STATES, value) ? value : "pending";
};

// 旧版报告的分析说明仅在展示时更新措辞，保留原始报告及代码证据。
export const displayNote = note => note.replace(/(静态|原)告警/g, "$1警告");

export function filterWarnings(records, { query = "", scope, category, disputed, status, searchContract, allowed }) {
  const term = query.trim().toLowerCase();
  const categories = new Map();
  const counts = Object.fromEntries(Object.keys(STATES).map(state => [state, 0]));
  const entries = [];
  let total = 0, done = 0, matched = 0;
  for (const r of records) {
    r.findings.forEach((f, i) => {
      const state = reviewState(r, i);
      if (allowed && !allowed.includes(state)) return;
      const type = categoryOf(f);
      total++;
      if (state !== "pending") done++;
      categories.set(type, (categories.get(type) || 0) + 1);
      if (scope && f.severity !== scope) return;
      if (category && category !== type) return;
      if (disputed && f.review?.verdict !== "false_positive") return;
      if (term && ![searchContract ? r.contract : "", ...Object.values(findingDetails(f)),
        f.location_ref, type, f.vulnerability_type, f.swc_id].some(value => value?.toLowerCase().includes(term))) return;
      counts[state]++;
      matched++;
      if (!status || state === status) entries.push({ r, i });
    });
  }
  return { entries, counts, matched, total, done, categories: [...categories].sort((a, b) => b[1] - a[1]) };
}
