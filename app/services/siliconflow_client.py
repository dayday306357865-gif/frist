from __future__ import annotations

from typing import Any

import httpx

from app.config import settings


class SiliconFlowClient:
    def __init__(self) -> None:
        self.base = settings.siliconflow_api_base.rstrip("/")
        self.key = settings.siliconflow_api_key

    @property
    def enabled(self) -> bool:
        return bool(self.key)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.key}",
            "Content-Type": "application/json",
        }

    def list_models(self) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        with httpx.Client(timeout=20) as client:
            resp = client.get(f"{self.base}/models", headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
        return data.get("data", [])

    def pick_model(self, scene: str, available_models: list[str]) -> str:
        if scene == "vision":
            preferred = [
                settings.siliconflow_vision_model,
                "Qwen/Qwen2.5-VL-72B-Instruct",
                "Qwen/Qwen2.5-VL-32B-Instruct",
            ]
        else:
            preferred = [
                settings.siliconflow_reasoning_model,
                "Pro/zai-org/GLM-5",
                "zai-org/GLM-5",
                "deepseek-ai/DeepSeek-V3",
                "Qwen/Qwen2.5-72B-Instruct",
            ]

        if not available_models:
            return preferred[0]

        for model in preferred:
            if model in available_models:
                return model
        return available_models[0]

    def chat(self, model: str, system_prompt: str, user_prompt: str, temperature: float = 0.2) -> str:
        if not self.enabled:
            return ""
        payload = {
            "model": model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=60) as client:
            resp = client.post(f"{self.base}/chat/completions", headers=self._headers(), json=payload)
            resp.raise_for_status()
            data = resp.json()
        return (data.get("choices", [{}])[0].get("message", {}) or {}).get("content", "")


client = SiliconFlowClient()
