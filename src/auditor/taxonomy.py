"""漏洞类别归一化表 (taxonomy)。

不同工具对“同一类漏洞”叫法不同：
    Slither 叫 "reentrancy-eth"、"reentrancy-no-eth" ...
    Mythril 叫 "SWC-107" / "External Call To User-Supplied Address" ...
我们把它们统一映射到：
    - 一个标准 vulnerability_type（自己定义的类别名）
    - 对应的 SWC-Registry 编号（行业通用标准，漏洞模式检索也靠它）

映射不全时有兜底：未知规则 → vulnerability_type 用规则原名，swc_id 留空。
这样系统不会因为遇到没见过的规则而崩溃（鲁棒性）。
"""

from __future__ import annotations

# Slither 检查项 (check id) → (标准类别, SWC 编号)
# 只列常见的高价值项；完整列表可持续补充。
SLITHER_TAXONOMY: dict[str, tuple[str, str | None]] = {
    "reentrancy-eth": ("reentrancy", "SWC-107"),
    "reentrancy-no-eth": ("reentrancy", "SWC-107"),
    "reentrancy-benign": ("reentrancy", "SWC-107"),
    "reentrancy-events": ("reentrancy", "SWC-107"),
    "arbitrary-send-eth": ("unprotected-ether-withdrawal", "SWC-105"),
    "arbitrary-send-erc20": ("arbitrary-token-transfer", None),
    "suicidal": ("unprotected-selfdestruct", "SWC-106"),
    "tx-origin": ("tx-origin-auth", "SWC-115"),
    "unchecked-transfer": ("unchecked-return-value", "SWC-104"),
    "unchecked-lowlevel": ("unchecked-return-value", "SWC-104"),
    "unchecked-send": ("unchecked-return-value", "SWC-104"),
    "weak-prng": ("weak-randomness", "SWC-120"),
    "timestamp": ("block-timestamp-dependence", "SWC-116"),
    "integer-overflow": ("integer-overflow-underflow", "SWC-101"),
    "controlled-delegatecall": ("dangerous-delegatecall", "SWC-112"),
    "delegatecall-loop": ("dangerous-delegatecall", "SWC-112"),
    "unprotected-upgrade": ("unprotected-upgrade", None),
    "uninitialized-state": ("uninitialized-storage", "SWC-109"),
    "uninitialized-storage": ("uninitialized-storage", "SWC-109"),
    "incorrect-equality": ("dangerous-strict-equality", None),
    "locked-ether": ("locked-ether", None),
    "shadowing-state": ("state-variable-shadowing", "SWC-119"),
    "assembly": ("inline-assembly", "SWC-127"),
}

# Mythril 的 SWC 编号 → (标准类别, SWC 编号)。Mythril 本身就以 SWC 编号输出，较统一。
MYTHRIL_SWC_TAXONOMY: dict[str, tuple[str, str]] = {
    "107": ("reentrancy", "SWC-107"),
    "101": ("integer-overflow-underflow", "SWC-101"),
    "105": ("unprotected-ether-withdrawal", "SWC-105"),
    "106": ("unprotected-selfdestruct", "SWC-106"),
    "112": ("dangerous-delegatecall", "SWC-112"),
    "115": ("tx-origin-auth", "SWC-115"),
    "116": ("block-timestamp-dependence", "SWC-116"),
    "120": ("weak-randomness", "SWC-120"),
    "104": ("unchecked-return-value", "SWC-104"),
    "127": ("dangerous-delegatecall", "SWC-127"),
}


# 漏洞类别 → 专业展示名称（对齐审计/赏金平台的通用叫法，隐藏底层工具术语）。
# 前端、Markdown 报告、API 都用这一份，保证一致。
DISPLAY_NAMES: dict[str, str] = {
    "reentrancy": "重入攻击",
    "reentrancy-benign": "重入攻击（低风险）",
    "reentrancy-events": "重入（事件顺序）",
    "access-control": "访问控制缺陷",
    "unprotected-ether-withdrawal": "资金可被任意提取",
    "arbitrary-token-transfer": "代币可被任意转移",
    "unprotected-selfdestruct": "合约可被任意销毁",
    "unprotected-upgrade": "升级权限未受保护",
    "tx-origin-auth": "tx.origin 身份验证缺陷",
    "unchecked-return-value": "未检查外部调用返回值",
    "weak-randomness": "可预测的随机数",
    "block-timestamp-dependence": "区块时间戳依赖",
    "timestamp": "区块时间戳依赖",
    "integer-overflow-underflow": "整数溢出 / 下溢",
    "dangerous-delegatecall": "危险的 delegatecall",
    "controlled-delegatecall": "可控的 delegatecall",
    "uninitialized-storage": "未初始化的存储指针",
    "dangerous-strict-equality": "危险的严格相等判断",
    "incorrect-equality": "危险的严格相等判断",
    "locked-ether": "资金被永久锁定",
    "state-variable-shadowing": "状态变量遮蔽",
    "shadowing-state": "状态变量遮蔽",
    "shadowing-local": "局部变量遮蔽",
    "denial-of-service": "拒绝服务",
    "front-running": "抢跑 / 交易顺序依赖",
    "business-logic": "业务逻辑缺陷",
    "controlled-array-length": "可控数组长度（存储越界）",
    "tautology": "恒真 / 恒假条件",
    "calls-loop": "循环内的外部调用",
    "costly-loop": "循环内的高成本操作",
    "constable-states": "状态变量可设为常量（优化）",
    "external-function": "函数可声明为 external（优化）",
    "solc-version": "编译器版本问题",
    "low-level-calls": "使用了低级 call",
    "naming-convention": "命名规范",
    "dead-code": "存在无用代码",
    "assembly": "使用了内联汇编",
    "inline-assembly": "使用了内联汇编",
}


def display_name(category: str) -> str:
    """漏洞类别 → 专业展示名。未收录的做基本美化（连字符转空格、首字母大写）。"""
    if category in DISPLAY_NAMES:
        return DISPLAY_NAMES[category]
    return category.replace("-", " ").title()


def normalize_slither_check(check: str) -> tuple[str, str | None]:
    """Slither 规则名 → (标准类别, SWC 编号)。未知则用原名兜底。"""
    return SLITHER_TAXONOMY.get(check, (check, None))


def normalize_mythril_swc(swc_id: str) -> tuple[str, str | None]:
    """Mythril SWC 号（可能带或不带 'SWC-' 前缀）→ (标准类别, SWC 编号)。"""
    digits = swc_id.replace("SWC-", "").strip()
    if digits in MYTHRIL_SWC_TAXONOMY:
        return MYTHRIL_SWC_TAXONOMY[digits]
    return (f"swc-{digits}", f"SWC-{digits}" if digits else None)
