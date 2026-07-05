"""确定性分析工具的运行器 (runners)。

每个工具一个 runner，统一实现 ToolRunner 接口：
    run(contract_path) -> list[Finding]
上层只面对这个接口，不关心底层是 Slither 还是 Mythril。
"""
