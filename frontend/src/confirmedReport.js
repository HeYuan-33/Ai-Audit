import { dateLabel, LEVELS, mode, VERDICT } from "./records.js";
import { reviewState } from "./warnings.js";
import { categoryOf, findingDetails } from "./findingDetails.js";

const isConfirmed = (r, i) => reviewState(r, i) === "confirmed";
export const confirmedCount = r => r.findings.filter((_, i) => isConfirmed(r, i)).length;

// 从复核结果重新生成，不携带原报告全文、全量统计或工具原始输出。
function confirmedReport(r) {
  const findings = r.findings.filter((_, i) => isConfirmed(r, i))
    .map(({ findings: _details, raw: _raw, ...finding }) => {
      const { originalText: _original, ...details } = findingDetails(finding);
      return { ...finding, ...details, display_category: categoryOf(finding) };
    });
  if (!findings.length) return null;
  const severity_counts = {};
  for (const f of findings) {
    const key = Object.hasOwn(LEVELS, f.severity) ? f.severity : "unknown";
    severity_counts[key] = (severity_counts[key] || 0) + 1;
  }
  const files = (r.files || []).map(({path, status, solc, reason, llm_used, rag_used}) =>
    ({path, status, solc, reason, llm_used, rag_used}));
  return {
    contract: r.contract, project:r.project, version:r.version, time: r.time, demo: Boolean(r.demo), status: r.status,
    llm_used: r.llm_used, files, scope: "confirmed", confirmed_count: findings.length,
    severity_counts, findings,
    decisions: Object.fromEntries(findings.map((_, i) => [i, "confirmed"])),
  };
}

// 来自报告的标题和说明按普通文本输出，证据单独缩进为代码块。
const plain = value => String(value ?? "").replace(/\s+/g, " ").trim()
  .replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;")
  .replace(/([\\`*_[\]|~])/g, "\\$1");
const code = value => String(value).split(/\r\n?|\n/).map(line => "    " + line).join("\n");
const paragraphs = value => value.split(/\n+/).map(plain).join("\n\n");

function markdown(r) {
  const lines = [
    "# 已确认漏洞报告" + (r.demo ? "（教学示例）" : ""), "",
    "- **审计对象** " + plain(r.contract),
    ...(r.project ? ["- **项目名称** " + plain(r.project)] : []),
    ...(r.version ? ["- **版本标记** " + plain(r.version)] : []),
    "- **审计模式** " + mode(r),
    "- **审计时间** " + (r.time || r.demo ? dateLabel(r) : "未记录"),
    "- **人工已确认** " + r.confirmed_count + " 条", "",
    "本报告仅列出导出时人工复核状态为「已确认」的漏洞。", "",
  ];
  if (r.status === "partial" || r.files.some(file => file.status !== "completed")) {
    lines.push("> 部分文件未完成分析，报告仅覆盖已完成的文件。", "");
  }
  if (r.files.length) {
    const completed = r.files.filter(file => file.status === "completed").length;
    lines.push("## 文件覆盖情况 · " + completed + " / " + r.files.length, "",
      "| 文件 | 编译器 | 静态分析 | 模型 | 知识库 | 未完成原因 |", "|---|---|---|---|---|---|");
    for (const file of r.files) {
      lines.push("| " + [file.path, file.solc || "—", file.status === "completed" ? "完成" : "未完成",
        file.llm_used ? "是" : "否", file.rag_used ? "是" : "否", file.reason || "—"].map(plain).join(" | ") + " |");
    }
    lines.push("");
  }
  lines.push("## 严重度分布", "", "| 风险等级 | 已确认数量 |", "|---|---:|");
  for (const [level, label] of Object.entries({...LEVELS, unknown: "未分级"})) {
    if (r.severity_counts[level]) lines.push("| " + label + " | " + r.severity_counts[level] + " |");
  }
  lines.push("", "## 漏洞详情", "");
  r.findings.forEach((f, i) => {
    const confidence = f.confidence_label || f.confidence;
    lines.push("### " + (i + 1) + ". " + plain(f.title), "",
      "- **严重度** " + (LEVELS[f.severity] || "未分级"),
      "- **类别** " + plain(categoryOf(f)),
      "- **位置** " + plain(f.location_ref || "未记录"),
      "- **来源** " + plain(f.sources?.join(" / ") || "未知"),
      "- **置信度** " + ({ high: "高", medium: "中", low: "低" }[confidence] || "未知"));
    if (f.swc_id) lines.push("- **SWC** " + plain(f.swc_id));
    lines.push("", "**总结**", "", paragraphs(f.summary), "", "**详细描述**", "", paragraphs(f.description),
      "", "**影响**", "", paragraphs(f.impact), "");
    if (f.evidence) lines.push("**代码证据**", "", code(f.evidence), "");
    if (f.review) {
      lines.push("**模型复核 · " + (VERDICT[f.review.verdict] || "未知") + "** " + plain(f.review.reasoning), "");
      if (f.review.evidence) lines.push(code(f.review.evidence), "");
    }
    lines.push("**修复建议**", "", paragraphs(f.recommendation), "");
    for (const ref of f.references || []) {
      if (/^https?:\/\/[^\s<>]+$/i.test(ref)) lines.push("- 参考资料 <" + ref + ">");
    }
    lines.push("");
  });
  return lines.join("\n");
}

export function exportContent(r, json = false) {
  const confirmed = confirmedReport(r);
  if (!confirmed) return null;
  return json ? JSON.stringify(confirmed, null, 2) : markdown(confirmed);
}

export function download(r, json = false) {
  const content = exportContent(r, json);
  if (!content) return;
  const blob = new Blob([content], { type: json ? "application/json" : "text/markdown;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = r.contract + (r.demo ? ".example" : "") + ".confirmed" + (json ? ".json" : ".md");
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
