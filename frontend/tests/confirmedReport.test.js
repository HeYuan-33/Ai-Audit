import test from "node:test";
import assert from "node:assert/strict";
import { confirmedCount, exportContent } from "../src/confirmedReport.js";
import { example } from "../src/records.js";

const report = {
  contract: "Sample.sol", time: 1750000000000, status: "partial",
  files: [{path: "Sample.sol", status: "completed"}, {path: "Other.sol", status: "failed"}],
  notes: ["全量统计"], report_markdown: "全量明细",
  findings: [
    {title: "未处理项", severity: "critical", cross_confirmed: true, review: {verdict: "valid"}},
    {title: "第一项", severity: "medium", summary: "摘要", description: "说明", impact: "影响说明",
      recommendation: "建议", evidence: "line 1\nline 2", findings: [{raw: "原始数据"}]},
    {title: "已处理项", severity: "high"},
    {title: "排除项", severity: "medium"},
    {title: "第二项", severity: "low", review: {verdict: "false_positive", reasoning: "模型意见"}},
  ],
  decisions: {1: "confirmed", 2: "fixed", 3: "dismissed", 4: "confirmed"},
};

test("Markdown 和 JSON 仅包含已确认项，排除原始报告、全量统计和嵌套原始数据", () => {
  const original = structuredClone(report);
  const md = exportContent(report);
  const json = exportContent(report, true);
  for (const output of [md, json]) {
    assert.doesNotMatch(output, /未处理项|已处理项|排除项|全量统计|全量明细|原始数据/);
    for (const text of ["第一项", "第二项", "摘要", "说明", "影响说明", "建议", "模型意见"]) {
      assert.ok(output.includes(text));
    }
  }
  assert.match(md, /### 1\. 第一项/);
  assert.match(md, /### 2\. 第二项/);
  assert.match(md, /    line 1\n    line 2/);
  assert.match(md, /部分文件未完成分析/);
  assert.match(md, /\| 中危 \| 1 \|/);
  assert.doesNotMatch(md, /\| 高危 |\| 严重 /);
  const data = JSON.parse(json);
  assert.equal(data.confirmed_count, 2);
  assert.equal(data.findings.length, 2);
  assert.deepEqual(data.decisions, {0:"confirmed", 1:"confirmed"});
  assert.deepEqual(data.severity_counts, {medium:1, low:1});
  assert.equal(data.status, "partial");
  assert.deepEqual(report, original);
});

test("复核结果变更后导出范围即时更新，模型或多工具确认不能代替人工确认", () => {
  const updated = {...report, decisions: {...report.decisions, 1:"fixed", 4:"pending"}};
  for (const r of [updated, example(), {...report, decisions: undefined}, {findings: []}]) {
    assert.equal(confirmedCount(r), 0);
    assert.equal(exportContent(r), null);
    assert.equal(exportContent(r, true), null);
  }
  updated.decisions[0] = "confirmed";
  assert.equal(confirmedCount(updated), 1);
  assert.match(exportContent(updated), /### 1\. 未处理项/);
});

test("示例标注、文本转义和代码证据不会混入其他条目", () => {
  const demo = example();
  demo.decisions[0] = "confirmed";
  demo.findings = [{...demo.findings[0], title:"标题\n### 额外标题 <html>", evidence:"### 代码"}];
  const md = exportContent(demo);
  assert.match(md, /教学示例/);
  assert.match(md, /&lt;html&gt;/);
  assert.equal(md.match(/^### /gm).length, 1);
  assert.match(md, /    ### 代码/);
});
