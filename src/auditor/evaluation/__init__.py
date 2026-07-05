"""基准评测模块。

用标注数据集量化平台的检测能力：查全率(Recall) / 精确率(Precision) / 假阳性率，
并对比不同配置（纯静态分析 vs +深度分析 vs 有/无漏洞模式检索），画出对比曲线。

评测让检测效果可度量、可复现，也为持续优化提供依据。
"""
import os
import sys
from pathlib import Path

# 确保 venv 的 Scripts 目录在 PATH 里，slither / solc / solc-select 才能被子进程找到
_scripts = Path(sys.executable).parent
if str(_scripts) not in os.environ.get("PATH", ""):
    os.environ["PATH"] = str(_scripts) + os.pathsep + os.environ.get("PATH", "")
