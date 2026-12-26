import test from "node:test";
import assert from "node:assert/strict";
import { filterWarnings, displayNote } from "../src/warnings.js";

const report = {
  contract: "Example.sol",
  findings: [
    { display_category: "版本", severity: "low" },
    { display_category: "版本", severity: "low", review: { verdict: "false_positive" } },
    { vulnerability_type: "格式", severity: "low" },
    { display_category: "版本", severity: "high" },
  ],
  decisions: { 1: "confirmed", 2: "fixed", 3: "dismissed" },
};

test("按人工复核状态统计，状态变动后保留报告原序号", () => {
  const first = filterWarnings([report], { status: "confirmed" });
  assert.deepEqual(first.counts, { pending: 1, confirmed: 1, repairing: 0, verifying: 0, fixed: 1, dismissed: 1 });
  assert.equal(first.done, 3);
  assert.deepEqual(first.entries, [{ r: report, i: 1 }]);
  const updated = { ...report, decisions: { ...report.decisions, 1: "fixed" } };
  const second = filterWarnings([updated], { status: "fixed" });
  assert.equal(second.counts.confirmed, 0);
  assert.deepEqual(second.entries.map(row => row.i), [1, 2]);
});

test("类型、等级、合约搜索与模型意见可组合，模型疑似误报不改变人工分类", () => {
  const filters = { category: "版本", scope: "low", query: " EXAMPLE ", searchContract: true };
  const result = filterWarnings([report], filters);
  assert.deepEqual(result.categories, [["版本", 3], ["格式", 1]]);
  assert.equal(result.matched, 2);
  const disputed = filterWarnings([report], { ...filters, disputed: true });
  assert.equal(disputed.matched, 1);
  assert.equal(disputed.counts.confirmed, 1);
  assert.equal(disputed.counts.dismissed, 0);
});

test("跨报告筛选兼容旧记录和空列表", () => {
  const legacy = { findings: [{}] };
  const result = filterWarnings([report, legacy], { status: "pending" });
  assert.equal(result.total, 5);
  assert.deepEqual(result.entries, [{ r: report, i: 0 }, { r: legacy, i: 0 }]);
  assert.equal(filterWarnings([], {}).matched, 0);
  assert.equal(displayNote("已复核 1 条静态告警，保留原告警"), "已复核 1 条静态警告，保留原警告");
});
