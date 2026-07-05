// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

// 经典重入漏洞示例（对应 SWC-107）。
// 用于验证静态分析能否正确检出，也是基准评测的一条“标准答案”。
//
// 漏洞点：withdraw() 先转账、后清零余额，攻击者可在 fallback 里递归调用 withdraw
// 反复提取，掏空合约。修复方式是遵循“检查-生效-交互 (checks-effects-interactions)”。

contract VulnerableBank {
    mapping(address => uint256) public balances;

    function deposit() external payable {
        balances[msg.sender] += msg.value;
    }

    function withdraw() external {
        uint256 amount = balances[msg.sender];
        require(amount > 0, "no balance");

        // ❌ 危险：先发起外部调用，再更新状态 —— 可被重入
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "transfer failed");

        balances[msg.sender] = 0; // 状态更新在外部调用之后，为时已晚
    }

    function balanceOf(address who) external view returns (uint256) {
        return balances[who];
    }
}
