import test from "node:test";
import assert from "node:assert/strict";
import { categoryOf, findingDetails } from "../src/findingDetails.js";
import { exportContent } from "../src/confirmedReport.js";
import { filterWarnings } from "../src/warnings.js";

const title = "Reentrancy in Example.update() (示例/Example.sol#2-12):";
const entry = {
  vulnerability_type: "reentrancy", display_category: "重入攻击", severity: "medium",
  title, location_ref: "示例/Example.sol:2-12", sources: ["slither"],
  description: [title, "  External calls:", "    - call (示例/Example.sol#6)",
    "  State variables written after the call(s):", "    - write (示例/Example.sol#8)"].join("\n"),
};
const report = {contract: "Example.sol", findings:[entry], decisions:{0:"confirmed"}};

test("旧英文记录展示四项中文内容，位置来自原文而非行号推算", () => {
  const details = findingDetails(entry);
  assert.equal(details.title, "Example.update 的重入风险");
  assert.match(details.summary, /外部调用/);
  assert.match(details.description, /外部调用涉及 Example.sol 第 6 行/);
  assert.match(details.description, /状态写入涉及 Example.sol 第 8 行/);
  assert.match(details.impact, /若.+。.+。/);
  assert.equal(details.originalText, entry.description);
  assert.equal(filterWarnings([report], {query: "重入风险"}).matched, 1);
  assert.equal(filterWarnings([report], {query: "External calls"}).matched, 1);
});

test("已确认导出与详情使用相同中文内容，工具原文仅在界面保留", () => {
  const before = structuredClone(report);
  const details = findingDetails(entry);
  const md = exportContent(report);
  const json = JSON.parse(exportContent(report, true));
  for (const key of ["title", "summary", "description", "impact", "recommendation"]) {
    assert.equal(json.findings[0][key], details[key]);
    assert.ok(md.includes(details[key]));
  }
  assert.match(md, /\*\*详细描述\*\*\n\n/);
  assert.doesNotMatch(md + JSON.stringify(json), /External calls|Reentrancy in|originalText/);
  assert.deepEqual(report, before);
});

test("已写明的结论保留原意，中文短说明另补规则解释", () => {
  const detail = findingDetails({ title:"版本约束", vulnerability_type:"solc-version",
    description:"构建版本需要核对。", summary:"版本范围较宽。", impact:"该提示不代表存在运行错误。" });
  assert.match(detail.description, /^构建版本需要核对。[\s\S]+编译器/);
  assert.equal(detail.impact, "该提示不代表存在运行错误。");
});

test("多类规则提供多句说明，未知类别明确标注信息不足", () => {
  for (const key of ["reentrancy-balance", "uninitialized-storage", "low-level-calls", "solc-version", "naming-convention"]) {
    const f = {vulnerability_type:key, title:"Diagnostic", description:"Tool output", location_ref:"Sample.sol:10"};
    const details = findingDetails(f);
    assert.match(categoryOf(f), /[\u3400-\u9fff]/);
    assert.match(details.description, /。[\s\S]+。/);
    assert.match(details.impact, /。.+。/);
    assert.doesNotMatch(details.description, /Tool output/);
  }
  const unknown = findingDetails({vulnerability_type:"custom-rule",title:"Other",description:"Not enough data"});
  assert.match(unknown.impact, /现有记录没有说明/);
  assert.match(unknown.originalText, /Not enough data/);
});
