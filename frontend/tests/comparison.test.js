import test from "node:test";
import assert from "node:assert/strict";
import { compareFindings } from "../src/comparison.js";

const entry = (title, line, severity = "low") => ({
  title, severity, location_ref: "Example.sol:" + line, vulnerability_type: "sample",
});

test("新增和未出现的条目保留所在报告的下标，包括第一条", () => {
  const before = [entry("仅基准", 1), entry("相同", 2)];
  const after = [entry("仅对比", 3), entry("相同", 2, "medium")];
  assert.deepEqual(compareFindings(before, after), [
    ["新增", [{before:null, after:0}]],
    ["本次未出现", [{before:0, after:null}]],
    ["两次均有", [{before:1, after:1}]],
  ]);
});

test("相同位置有多条警告时优先保留同标题配对，详情指向两侧原条目", () => {
  const before = [entry("保留", 5), entry("旧标题", 5)];
  const after = [entry("新标题", 5), entry("保留", 5, "high"), entry("重复", 5)];
  const [added, missing, shared] = compareFindings(before, after);
  assert.deepEqual(shared[1], [{before:1, after:0}, {before:0, after:1}]);
  assert.deepEqual(added[1], [{before:null, after:2}]);
  assert.equal(missing[1].length, 0);
});

test("交换报告后按新顺序显示，空报告不会生成可点的空条目", () => {
  const first = [entry("A", 1), entry("B", 2)];
  const second = [entry("B", 2)];
  assert.deepEqual(compareFindings(second, first)[2][1], [{before:0, after:1}]);
  assert.deepEqual(compareFindings(first, [])[1][1], [{before:0, after:null}, {before:1, after:null}]);
  assert.ok(compareFindings([], []).every(([, items]) => items.length === 0));
});
