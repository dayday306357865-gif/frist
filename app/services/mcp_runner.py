from __future__ import annotations

import re
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.models import KnowledgeChunk, MCPPlugin


def _extract_title_desc(html: str) -> tuple[str, str]:
    title = re.search(r"<title>(.*?)</title>", html, re.I | re.S)
    desc = re.search(r'<meta name="description" content="(.*?)"', html, re.I | re.S)
    return (
        (title.group(1).strip() if title else ""),
        (desc.group(1).strip() if desc else ""),
    )


def run_plugin(db: Session, plugin: MCPPlugin, params: dict[str, Any]) -> dict[str, Any]:
    if plugin.plugin_type == "crawler":
        target_url = params.get("url") or plugin.config_json.get("default_url", "")
        if not target_url:
            raise ValueError("crawler plugin requires url")
        with httpx.Client(timeout=20, follow_redirects=True) as client:
            resp = client.get(target_url, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
            html = resp.text

        title, description = _extract_title_desc(html)
        chunk = KnowledgeChunk(
            source_type="tender",
            source_id=f"mcp:{plugin.name}",
            chunk_text=f"{title}\n{description}",
            metadata_json={"url": target_url, "plugin": plugin.name},
        )
        db.add(chunk)
        db.commit()
        db.refresh(chunk)
        return {
            "plugin": plugin.name,
            "url": target_url,
            "title": title,
            "description": description[:600],
            "chunk_id": chunk.id,
        }

    if plugin.plugin_type == "http_jsonrpc":
        endpoint = plugin.config_json.get("endpoint")
        if not endpoint:
            raise ValueError("http_jsonrpc plugin requires config.endpoint")
        method = params.get("method") or plugin.config_json.get("method")
        if not method:
            raise ValueError("http_jsonrpc call requires method")
        call_params = params.get("params", {})
        headers = plugin.config_json.get("headers", {})
        payload = {
            "jsonrpc": "2.0",
            "id": params.get("id", 1),
            "method": method,
            "params": call_params,
        }
        with httpx.Client(timeout=30) as client:
            resp = client.post(endpoint, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        return {"plugin": plugin.name, "transport": "http_jsonrpc", "response": data}

    if plugin.plugin_type == "http_rest":
        endpoint = plugin.config_json.get("endpoint")
        if not endpoint:
            raise ValueError("http_rest plugin requires config.endpoint")
        method = (params.get("http_method") or plugin.config_json.get("http_method") or "POST").upper()
        headers = plugin.config_json.get("headers", {})
        body = params.get("body", {})
        with httpx.Client(timeout=30) as client:
            resp = client.request(method, endpoint, headers=headers, json=body)
            resp.raise_for_status()
            data = resp.json() if "application/json" in resp.headers.get("content-type", "") else {"text": resp.text}
        return {"plugin": plugin.name, "transport": "http_rest", "response": data}

    raise ValueError(f"unsupported plugin_type: {plugin.plugin_type}")
