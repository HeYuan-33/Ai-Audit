// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

// 业务逻辑漏洞示例 —— 用来演示 LLM 层能发现静态工具查不到的问题。
//
// 这里没有重入、没有溢出（0.8 自带检查）、没有明显的危险模式，
// Slither 这类静态分析器通常不会报高危。但它有一个严重的**业务逻辑缺陷**：
//
//   claimReward() 每次都按当前存款计算奖励并转账，却从不记录“已经领过”，
//   也不消耗存款、不设时间限制。攻击者存一次款后可以**无限次调用 claimReward**，
//   反复领取奖励，直到掏空合约资金。
//
// 这种漏洞需要“理解合约意图”才能发现，是 LLM 增强层的目标。

contract RewardVault {
    mapping(address => uint256) public deposits;
    uint256 public rewardRatePercent = 10; // 每次领取给存款的 10%

    function deposit() external payable {
        deposits[msg.sender] += msg.value;
    }

    function claimReward() external {
        uint256 reward = (deposits[msg.sender] * rewardRatePercent) / 100;
        require(reward > 0, "no reward");
        // ❌ 逻辑缺陷：没有任何“已领取”标记 / 冷却时间 / 存款消耗，
        //    同一笔存款可被反复领取奖励，资金会被抽干。
        payable(msg.sender).transfer(reward);
    }

    function withdraw() external {
        uint256 amount = deposits[msg.sender];
        deposits[msg.sender] = 0;
        payable(msg.sender).transfer(amount);
    }
}
