import { reviewState } from "./warnings.js";

export const SAMPLE = `// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract RewardVault {
    mapping(address => uint256) public deposits;
    uint256 public rewardRatePercent = 10;

    function deposit() external payable {
        deposits[msg.sender] += msg.value;
    }

    function claimReward() external {
        uint256 reward = (deposits[msg.sender] * rewardRatePercent) / 100;
        require(reward > 0, "no reward");
        // 示例：核对奖励结算状态
        payable(msg.sender).transfer(reward);
    }
}`;

export const API_URL = import.meta.env?.VITE_API_URL || "http://localhost:8000";
export const LEVELS = { critical: "严重", high: "高危", medium: "中危", low: "低危", informational: "提示", optimization: "优化" };
export const VERDICT = { valid: "支持原警告", false_positive: "疑似误报", uncertain: "证据不足" };

// 来自 examples/RewardVault.json 的节选，行号对应编辑器内的精简版本。
const samples = [
  {
    "title": "奖励领取状态未记录",
    "vulnerability_type": "业务逻辑缺陷",
    "severity": "high",
    "confidence": "low",
    "location_ref": "RewardVault.sol:12-17",
    "summary": "同一笔存款在奖励发放后仍会计入奖励计算。",
    "description": "claimReward 按存款余额和固定比例计算奖励。付款后，合约没有更新已结算金额或记录本次领取状态。",
    "impact": "若业务规则只允许每笔存款计奖一次，重复计奖可能减少其他用户可领取的资金。奖励记录也将难以反映每笔存款实际结算了多少次，增加对账难度。",
    "recommendation": "记录每个账户的奖励结算状态，并在支付前更新记录。",
    "sources": [
      "llm"
    ],
    "display_category": "业务逻辑缺陷"
  },
  {
    "title": "请核对 Solidity 编译器版本",
    "vulnerability_type": "solc-version",
    "severity": "informational",
    "confidence": "high",
    "location_ref": "RewardVault.sol:2",
    "summary": "合约允许使用多个兼容版本编译。",
    "description": "源码声明 ^0.8.0，实际使用的编译器版本由构建环境决定。开发、测试和部署环境可能在满足同一版本约束的情况下选用不同的编译器。",
    "impact": "不同环境的构建结果可能不一致，增加复现测试和验证部署字节码的难度。是否受特定编译器问题影响仍需核对实际版本。",
    "recommendation": "核对所选版本的兼容性，在构建配置中固定版本。",
    "sources": [
      "slither"
    ],
    "display_category": "编译器版本"
  },
  {
    "title": "固定的奖励比例可声明为常量",
    "vulnerability_type": "constable-states",
    "severity": "optimization",
    "confidence": "high",
    "location_ref": "RewardVault.sol:6",
    "summary": "奖励比例固定，无需使用可变的存储槽。",
    "description": "rewardRatePercent 初始化为 10，示例中没有后续写入。",
    "impact": "使用普通状态变量可能增加部署和读取成本，实际差异取决于编译配置。此项关注执行成本，不涉及奖励比例本身是否正确。",
    "recommendation": "若该比例始终不变，可将其声明为 constant。",
    "sources": [
      "slither"
    ],
    "display_category": "常量优化"
  }
];
export function example(staticOnly = false) {
  const findings = staticOnly ? samples.filter(f => f.sources.includes("slither")) : samples;
  const name = staticOnly ? "仅静态条目" : "完整示例";
  return {
    id: staticOnly ? "sample-static" : "sample-full", demo: true, contract: "RewardVault.sol",
    findings, llm_used: !staticOnly, decisions: {}, notes: ["教学示例取自项目已有报告，按内置示例源码重新标注行号。"],
    report_markdown: "# RewardVault.sol · " + name + "\n\n" + findings.map(f =>
      "## " + LEVELS[f.severity] + " · " + f.title + "\n\n" + f.location_ref + " · " + f.sources.join(", ") +
      "\n\n**总结** " + f.summary + "\n\n**描述** " + f.description + "\n\n**影响** " + f.impact + "\n\n**修复建议** " + f.recommendation
    ).join("\n\n"),
  };
}

export function mode(r) {
  if (!r.llm_used) return "标准审计";
  return r.files?.some(f => f.status === "completed" && !f.llm_used) ? "混合审计" : "AI 深度审计";
}

export const dateLabel = r => r.demo ? "示例报告" : new Date(r.time).toLocaleString("zh-CN", { hour12: false });
export const pending = r => r.findings.filter((_, i) => reviewState(r, i) === "pending").length;
export const archiveKey = address => "auditai-reports-v1:" + address;

export function createRecord(data) {
  const { contract, findings, notes, files, llm_used, status, report_markdown } = data;
  return {
    id: data.history_id || crypto.randomUUID(), time: data.history_time || Date.now(),
    synced: Boolean(data.history_id), contract, notes, files, llm_used, status, report_markdown,
    decisions: {}, findings: findings.map(({ findings: _details, ...display }) => display),
  };
}

