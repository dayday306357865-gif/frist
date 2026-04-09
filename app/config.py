from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./biaoyue.db")
    storage_dir: str = os.getenv("STORAGE_DIR", "./storage")
    rag_top_k: int = int(os.getenv("RAG_TOP_K", "5"))
    siliconflow_api_base: str = os.getenv("SILICONFLOW_API_BASE", "https://api.siliconflow.cn/v1")
    siliconflow_api_key: str = os.getenv("SILICONFLOW_API_KEY", "")
    siliconflow_reasoning_model: str = os.getenv("SILICONFLOW_REASONING_MODEL", "Pro/zai-org/GLM-5")
    siliconflow_vision_model: str = os.getenv("SILICONFLOW_VISION_MODEL", "Qwen/Qwen2.5-VL-72B-Instruct")
    dashscope_api_base: str = os.getenv("DASHSCOPE_API_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1")
    dashscope_api_key: str = os.getenv("DASHSCOPE_API_KEY", "")
    dashscope_reasoning_model: str = os.getenv("DASHSCOPE_REASONING_MODEL", "qwen-max")
    dashscope_vision_model: str = os.getenv("DASHSCOPE_VISION_MODEL", "qwen-vl-max")


settings = Settings()
