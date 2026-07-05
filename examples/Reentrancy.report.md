# 智能合约审计报告

- **合约**：`examples\Reentrancy.sol`
- **时间**：2026-07-04 23:57
- **分析引擎**：slither
- **发现总数**：3

## 概览

| 严重度 | 数量 |
|--------|------|
| 🟠 高危 (High) | 1 |
| ⚪ 提示 (Informational) | 2 |

## 详细发现

### 🟠 高危 (High)

#### 1. Reentrancy in VulnerableBank.withdraw() (examples/Reentrancy.sol#17-26):

- **类别**：reentrancy
- **位置**：`examples/Reentrancy.sol:17-26`
- **SWC**：SWC-107
- **来源**：slither

Reentrancy in VulnerableBank.withdraw() (examples/Reentrancy.sol#17-26):
	External calls:
	- (ok,None) = msg.sender.call{value: amount}() (examples/Reentrancy.sol#22)
	State variables written after the call(s):
	- balances[msg.sender] = 0 (examples/Reentrancy.sol#25)
	VulnerableBank.balances (examples/Reentrancy.sol#11) can be used in cross function reentrancies:
	- VulnerableBank.balanceOf(address) (examples/Reentrancy.sol#28-30)
	- VulnerableBank.balances (examples/Reentrancy.sol#11)
	- VulnerableBank.deposit() (examples/Reentrancy.sol#13-15)
	- VulnerableBank.withdraw() (examples/Reentrancy.sol#17-26)

### ⚪ 提示 (Informational)

#### 2. Low level call in VulnerableBank.withdraw() (examples/Reentrancy.sol#17-26):

- **类别**：low-level-calls
- **位置**：`examples/Reentrancy.sol:17-26`
- **来源**：slither

Low level call in VulnerableBank.withdraw() (examples/Reentrancy.sol#17-26):
	- (ok,None) = msg.sender.call{value: amount}() (examples/Reentrancy.sol#22)

#### 3. Version constraint ^0.8.0 contains known severe issues (https://solidity.readthedocs.io/en/latest/bugs.html)

- **类别**：solc-version
- **位置**：`examples/Reentrancy.sol:2`
- **来源**：slither

Version constraint ^0.8.0 contains known severe issues (https://solidity.readthedocs.io/en/latest/bugs.html)
	- FullInlinerNonExpressionSplitArgumentEvaluationOrder
	- MissingSideEffectsOnSelectorAccess
	- AbiReencodingHeadOverflowWithStaticArrayCleanup
	- DirtyBytesArrayToStorage
	- DataLocationChangeInInternalOverride
	- NestedCalldataArrayAbiReencodingSizeValidation
	- SignedImmutables
	- ABIDecodeTwoDimensionalArrayMemory
	- KeccakCaching.
It is used by:
	- ^0.8.0 (examples/Reentrancy.sol#2)
