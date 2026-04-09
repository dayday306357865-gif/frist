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


def _to_float(value: Any, field: str) -> float:
    try:
        return float(value)
    except Exception as exc:
        raise ValueError(f"invalid numeric field {field}: {value}") from exc


def _to_int(value: Any, field: str) -> int:
    try:
        return int(float(value))
    except Exception as exc:
        raise ValueError(f"invalid integer field {field}: {value}") from exc


def analyze_bid(
    extracted_fields: dict,
    nl2sql_result: dict,
    rag_results: list[dict],
    llm_generate: Callable[[str, str], str] | None = None,
    system_prompt: str | None = None,
    user_prompt_template: str | None = None,
) -> dict:
    if llm_generate is None:
        raise ValueError("bidding analysis requires llm_generate")

    rag_ref_ids = [f"{item.get('source_type', 'unknown')}:{item.get('source_id', 'unknown')}" for item in rag_results]

    default_system_prompt = (
        "You are a presales bidding analyst. Return JSON only with this schema: "
        "{"
        "\"pricing_plan\": {"
        "\"suggested_quote\": int, "
        "\"gross_margin\": float, "
        "\"rationale\": string"
        "}, "
        "\"bidding_strategy\": string[], "
        "\"evidence_refs\": string[]"
        "}. "
        "Do not fabricate facts."
    )

    default_user_prompt = (
        "User query:\n{{user_query}}\n\n"
        "Extracted fields:\n{{extracted_fields}}\n\n"
        "NL2SQL values:\n{{nl2sql_result}}\n\n"
        "RAG evidence:\n{{rag_results}}"
    )

    user_tpl = user_prompt_template or default_user_prompt
    user_prompt = (
        user_tpl.replace("{{user_query}}", str(extracted_fields.get("user_query", "")))
        .replace("{{extracted_fields}}", json.dumps(extracted_fields, ensure_ascii=False))
        .replace("{{nl2sql_result}}", json.dumps(nl2sql_result, ensure_ascii=False))
        .replace("{{rag_results}}", json.dumps(rag_results[:5], ensure_ascii=False))
    )

    raw = llm_generate(system_prompt or default_system_prompt, user_prompt)
    parsed = _extract_json_object(raw)
    if not parsed:
        raise ValueError("invalid analyzer json")

    pricing_plan_raw = parsed.get("pricing_plan")
    if not isinstance(pricing_plan_raw, dict):
        raise ValueError("pricing_plan must be object")

    suggested_quote = _to_int(pricing_plan_raw.get("suggested_quote"), "pricing_plan.suggested_quote")
    if suggested_quote <= 0:
        raise ValueError("suggested_quote must be > 0")

    gross_margin = _to_float(pricing_plan_raw.get("gross_margin"), "pricing_plan.gross_margin")
    if gross_margin < 0 or gross_margin > 1:
        raise ValueError("gross_margin must be in [0,1]")

    rationale = str(pricing_plan_raw.get("rationale", "")).strip()
    if not rationale:
        raise ValueError("pricing_plan.rationale is required")

    strategy_raw = parsed.get("bidding_strategy")
    if not isinstance(strategy_raw, list) or not strategy_raw:
        raise ValueError("bidding_strategy must be non-empty list")
    bidding_strategy = [str(x).strip() for x in strategy_raw if str(x).strip()]
    if not bidding_strategy:
        raise ValueError("bidding_strategy has no valid items")

    llm_refs_raw = parsed.get("evidence_refs", [])
    llm_refs = [str(x).strip() for x in llm_refs_raw] if isinstance(llm_refs_raw, list) else []
    llm_refs = [x for x in llm_refs if x]

    return {
        "pricing_plan": {
            "suggested_quote": suggested_quote,
            "gross_margin": gross_margin,
            "rationale": rationale,
            "nl2sql_values": nl2sql_result.get("values", {}),
        },
        "bidding_strategy": bidding_strategy[:8],
        "evidence_refs": ["bid_extraction", *rag_ref_ids, *llm_refs],
    }
