"""配置：LLM 连接参数（从环境变量 / .env 读取）。

设计成 **OpenAI 兼容**：只要改 base_url + model + key，就能在
DeepSeek / OpenAI / 本地 Ollama 之间切换，代码零改动。

密钥绝不硬编码、绝不进 git —— 放在项目根的 .env（已被 .gitignore 排除）。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    """尽力加载 .env；没装 python-dotenv 时退化为手动解析。"""
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    try:
        from dotenv import load_dotenv

        load_dotenv(env_path)
    except ImportError:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


# 预设 provider 的 base_url（用户在 .env 里选 provider 即可）
PROVIDER_BASE_URLS = {
    "deepseek": "https://api.deepseek.com",
    "openai": "https://api.openai.com/v1",
    "ollama": "http://localhost:11434/v1",
}

PROVIDER_DEFAULT_MODEL = {
    "deepseek": "deepseek-chat",
    "openai": "gpt-4o-mini",
    "ollama": "qwen2.5:7b",
}


@dataclass
class LLMConfig:
    provider: str
    api_key: str
    base_url: str
    model: str
    temperature: float = 0.1  # 审计要稳定、可复现，用低温度

    @property
    def is_ready(self) -> bool:
        # 本地 ollama 不需要真 key；云端 provider 需要
        return bool(self.api_key) or self.provider == "ollama"


def load_llm_config() -> LLMConfig:
    _load_dotenv()
    provider = os.environ.get("LLM_PROVIDER", "deepseek").strip().lower()
    if provider not in PROVIDER_BASE_URLS and not os.environ.get("LLM_BASE_URL"):
        raise ValueError("自定义模型服务需要配置 LLM_BASE_URL")
    base_url = os.environ.get("LLM_BASE_URL") or PROVIDER_BASE_URLS.get(
        provider, PROVIDER_BASE_URLS["deepseek"]
    )
    model = os.environ.get("LLM_MODEL") or PROVIDER_DEFAULT_MODEL.get(provider, "deepseek-chat")
    api_key = (os.environ.get("LLM_API_KEY") or os.environ.get(f"{provider.upper()}_API_KEY") or "").strip()
    if api_key == "sk-在这里填入你的密钥":
        api_key = ""
    if provider == "ollama":
        api_key = api_key or "ollama"  # openai 客户端要求非空
    temperature = float(os.environ.get("LLM_TEMPERATURE", "0.1"))
    return LLMConfig(
        provider=provider,
        api_key=api_key,
        base_url=base_url,
        model=model,
        temperature=temperature,
    )
