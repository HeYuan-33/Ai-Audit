"""工具运行器基类。

定义所有确定性工具（Slither / Mythril / 未来任何工具）都要遵守的统一接口，
这样上层的“扫描协调器”只依赖这个抽象，不依赖任何具体工具（依赖倒置）。
"""

from __future__ import annotations

import abc

from ..finding import Finding


class ToolNotAvailable(RuntimeError):
    """工具未安装 / 不可用时抛出，让上层可以优雅降级（跳过该工具而不是崩溃）。"""


class ToolRunner(abc.ABC):
    """确定性分析工具的统一接口。"""

    #: 工具名，会写进每个 Finding 的 source_tool 字段
    name: str = "unknown"

    @abc.abstractmethod
    def is_available(self) -> bool:
        """检测该工具是否已安装、可调用。"""

    @abc.abstractmethod
    def run(self, contract_path: str) -> list[Finding]:
        """分析单个合约文件，返回归一化后的 Finding 列表。

        实现约定：
            - 工具自身报错（如编译失败）应抛异常或返回空列表，不要伪造 Finding；
            - 工具未安装应抛 ToolNotAvailable，由上层决定跳过。
        """
