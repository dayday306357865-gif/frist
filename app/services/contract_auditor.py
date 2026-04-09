from __future__ import annotations

import json
import re
from typing import Any, Callable


def _extract_json_object(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    raw = text.strip()
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except Exception:
        pass

    match = re.search(r"\{[\s\S]*\}", raw)
    if not match:
        return None

    try:
        data = json.loads(match.group(0))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def audit_contract(content_text: str | None, llm_generate: Callable[[str, str], str] | None = None) -> dict:
    if llm_generate is None:
        raise ValueError("contract audit requires llm_generate")

    text = (content_text or "").strip()
    if not text:
        raise ValueError("contract content is empty")

    system_prompt = (
        "You are a contract risk auditor. Return JSON only with schema: "
        "{"
        "\"risk_score\": int(0-100),"
        "\"risk_level\": \"low|medium|high|critical\","
        "\"compliance_status\": string,"
        "\"findings\": ["
        "{\"type\":string,\"severity\":string,\"message\":string,\"suggestion\":string,\"evidence_refs\":string[]}"
        "]"
        "}."
    )
    user_prompt = f"Contract text:\n{text}"

    raw = llm_generate(system_prompt, user_prompt)
    parsed = _extract_json_object(raw)
    if not parsed:
        raise ValueError("invalid contract audit json")

    risk_score = int(float(parsed.get("risk_score")))
    if risk_score < 0 or risk_score > 100:
        raise ValueError("risk_score must be in [0,100]")

    risk_level = str(parsed.get("risk_level", "")).strip().lower()
    if risk_level not in {"low", "medium", "high", "critical"}:
        raise ValueError("invalid risk_level")

    compliance_status = str(parsed.get("compliance_status", "")).strip()
    if not compliance_status:
        raise ValueError("compliance_status is required")

    findings_raw = parsed.get("findings")
    if not isinstance(findings_raw, list):
        raise ValueError("findings must be list")

    findings: list[dict[str, Any]] = []
    for item in findings_raw[:30]:
        if not isinstance(item, dict):
            continue
        finding = {
            "type": str(item.get("type", "")).strip(),
            "severity": str(item.get("severity", "")).strip(),
            "message": str(item.get("message", "")).strip(),
            "suggestion": str(item.get("suggestion", "")).strip(),
            "evidence_refs": [
                str(x).strip()
                for x in (item.get("evidence_refs") if isinstance(item.get("evidence_refs"), list) else [])
                if str(x).strip()
            ],
        }
        if finding["type"] and finding["message"]:
            findings.append(finding)

    return {
        "risk_score": risk_score,
        "risk_level": risk_level,
        "findings": findings,
        "compliance_status": compliance_status,
    }
