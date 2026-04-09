from __future__ import annotations

from dataclasses import dataclass
import base64
from typing import Any

import httpx

from app.config import settings


@dataclass
class ProviderConfig:
    name: str
    base_url: str
    api_key: str
    reasoning_default: str
    vision_default: str
    enabled: bool = True


class OpenAICompatibleProvider:
    def __init__(self, cfg: ProviderConfig) -> None:
        self.cfg = cfg

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.enabled and self.cfg.api_key and self.cfg.base_url)

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.cfg.api_key}",
            "Content-Type": "application/json",
        }

    def list_models(self) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        try:
            with httpx.Client(timeout=20) as client:
                resp = client.get(f"{self.cfg.base_url.rstrip('/')}/models", headers=self._headers())
                resp.raise_for_status()
                data = resp.json()
            return data.get("data", [])
        except Exception:
            # Some providers may not expose /models for all plans.
            return []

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
        with httpx.Client(timeout=90) as client:
            resp = client.post(
                f"{self.cfg.base_url.rstrip('/')}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        return (data.get("choices", [{}])[0].get("message", {}) or {}).get("content", "")

    def ocr_image(self, model: str, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        if not self.enabled:
            return ""
        base64_data = base64.b64encode(image_bytes).decode("utf-8")
        payload = {
            "model": model,
            "temperature": 0,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime_type};base64,{base64_data}"}},
                    ],
                }
            ],
        }
        with httpx.Client(timeout=90) as client:
            resp = client.post(
                f"{self.cfg.base_url.rstrip('/')}/chat/completions",
                headers=self._headers(),
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        return (data.get("choices", [{}])[0].get("message", {}) or {}).get("content", "")


DEFAULT_PROVIDER_CONFIGS: dict[str, ProviderConfig] = {
    "siliconflow": ProviderConfig(
        name="siliconflow",
        base_url=settings.siliconflow_api_base,
        api_key=settings.siliconflow_api_key,
        reasoning_default=settings.siliconflow_reasoning_model,
        vision_default=settings.siliconflow_vision_model,
        enabled=True,
    ),
    "dashscope": ProviderConfig(
        name="dashscope",
        base_url=settings.dashscope_api_base,
        api_key=settings.dashscope_api_key,
        reasoning_default=settings.dashscope_reasoning_model,
        vision_default=settings.dashscope_vision_model,
        enabled=True,
    ),
}


def build_provider_map(overrides: dict[str, dict[str, Any]] | None = None) -> dict[str, OpenAICompatibleProvider]:
    merged: dict[str, ProviderConfig] = {
        name: ProviderConfig(
            name=cfg.name,
            base_url=cfg.base_url,
            api_key=cfg.api_key,
            reasoning_default=cfg.reasoning_default,
            vision_default=cfg.vision_default,
            enabled=cfg.enabled,
        )
        for name, cfg in DEFAULT_PROVIDER_CONFIGS.items()
    }

    for provider_name, raw in (overrides or {}).items():
        if not isinstance(raw, dict):
            continue
        prev = merged.get(provider_name)
        merged[provider_name] = ProviderConfig(
            name=provider_name,
            base_url=str(raw.get("base_url") or (prev.base_url if prev else "")),
            api_key=str(
                raw.get("api_key")
                if raw.get("api_key") is not None
                else (prev.api_key if prev else "")
            ),
            reasoning_default=str(raw.get("reasoning_default") or (prev.reasoning_default if prev else "")),
            vision_default=str(raw.get("vision_default") or (prev.vision_default if prev else "")),
            enabled=bool(raw.get("enabled", prev.enabled if prev else True)),
        )

    return {name: OpenAICompatibleProvider(cfg) for name, cfg in merged.items()}


def list_all_providers(overrides: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    providers = build_provider_map(overrides)
    result: list[dict[str, Any]] = []
    for key, provider in providers.items():
        models = provider.list_models() if provider.enabled else []
        result.append(
            {
                "provider": key,
                "enabled": provider.enabled,
                "configured_enabled": provider.cfg.enabled,
                "base_url": provider.cfg.base_url,
                "has_api_key": bool(provider.cfg.api_key),
                "models": models,
                "defaults": {
                    "reasoning": provider.cfg.reasoning_default,
                    "vision": provider.cfg.vision_default,
                },
            }
        )
    return result


def get_provider(name: str, overrides: dict[str, dict[str, Any]] | None = None) -> OpenAICompatibleProvider | None:
    return build_provider_map(overrides).get(name)
