import test from "node:test";
import assert from "node:assert/strict";
import { coverage, failureCsv } from "../src/coverageData.js";

test("旧报告按文件统计 9/24 并保留两个不同的失败原因", () => {
  const files = Array.from({length:24}, (_, i) => ({
    path: "src/File" + i + ".sol", solc: i < 9 ? "0.8.19" : "0.8.38",
    status: i < 9 ? "completed" : "failed",
  }));
  const notes = ["静态分析完成 9/24 个文件，模型参与 0 个，知识库参与 0 个。",
    files[9].path + " 未完成，无法准备 solc 0.8.38。",
    ...files.slice(10).map(f => f.path + " · solc 0.8.38 · slither 未完成 · 编译失败，无法进一步确定原因。"),
    "其他说明"];
  const data = coverage(files, notes);
  assert.equal(data.percent, 37.5);
  assert.deepEqual(data.versions.map(v => [v.completed, v.total]), [[9,9],[0,15]]);
  assert.deepEqual(data.reasons, [["编译失败，无法进一步确定原因。",14],["编译器准备失败。",1]]);
  assert.deepEqual(data.notes, ["其他说明"]);
  assert.equal(failureCsv(data.failed).split("\r\n").length, 16);
});

test("未完成、同名路径、CSV 转义和未知原因", () => {
  const data = coverage([{path:"a/X.sol"}, {path:"b/X.sol"}, {path:"=1+2.sol"}],
    ["b/X.sol · slither 未完成 · 原因 B"]);
  assert.equal(data.percent, 0);
  assert.equal(data.failed[0].reason, "报告未提供具体原因。");
  assert.equal(data.failed[1].reason, "原因 B");
  assert.ok(failureCsv(data.failed).includes("'=1+2.sol"));
});

test("有模型和知识库的完整报告", () => {
  const data = coverage([{path:"X.sol", status:"completed", llm_used:true, rag_used:true}]);
  assert.equal(data.percent, 100);
  assert.equal(data.model, 1);
  assert.equal(data.knowledge, 1);
  assert.equal(data.failed.length, 0);
});
