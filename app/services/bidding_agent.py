from __future__ import annotations

import json
import re
from typing import Any, Callable

from app.services.bid_analyzer import analyze_bid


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


def _to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        s = value.strip().lower()
        if s in {"true", "1", "yes"}:
            return True
        if s in {"false", "0", "no"}:
            return False
    raise ValueError(f"invalid bool value: {value}")


def _to_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("expected list")
    out: list[str] = []
    for item in value:
        s = str(item).strip()
        if s:
            out.append(s)
    return out


def plan_bidding_agent(
    user_query: str,
    extracted_fields: dict[str, Any],
    available_plugins: list[dict[str, Any]],
    available_skills: list[str],
    llm_generate: Callable[[str, str], str] | None = None,
) -> dict[str, Any]:
    if llm_generate is None:
        raise ValueError("bidding planner requires llm_generate")

    plugin_by_id = {str(p.get("id", "")).strip(): p for p in available_plugins if str(p.get("id", "")).strip()}
    plugin_by_name = {str(p.get("name", "")).strip(): p for p in available_plugins if str(p.get("name", "")).strip()}
    available_skill_set = {s for s in available_skills if str(s).strip()}

    plugin_brief = [
        {
            "id": str(p.get("id", "")),
            "name": str(p.get("name", "")),
            "plugin_type": str(p.get("plugin_type", "")),
        }
        for p in available_plugins
    ]

    system_prompt = (
        "You are a bidding agent planner. Return JSON only. "
        "Schema: {"
        "\"need_nl2sql\": bool, "
        "\"need_rag\": bool, "
        "\"need_mcp\": bool, "
        "\"selected_plugin_ids\": string[], "
        "\"selected_plugin_names\": string[], "
        "\"selected_skills\": string[], "
        "\"analysis_focus\": string[], "
        "\"chart_focus\": string[], "
        "\"decision_reason\": string"
        "}."
    )
    user_prompt = (
        f"User query:\n{user_query}\n\n"
        f"Extracted fields:\n{json.dumps(extracted_fields, ensure_ascii=False)}\n\n"
        f"Available plugins:\n{json.dumps(plugin_brief, ensure_ascii=False)}\n\n"
        f"Available skills:\n{json.dumps(sorted(available_skill_set), ensure_ascii=False)}"
    )

    raw = llm_generate(system_prompt, user_prompt)
    parsed = _extract_json_object(raw)
    if not parsed:
        raise ValueError("invalid planner json")

    need_nl2sql = _to_bool(parsed.get("need_nl2sql"))
    need_rag = _to_bool(parsed.get("need_rag"))
    need_mcp = _to_bool(parsed.get("need_mcp"))

    selected_plugin_ids = [x for x in _to_str_list(parsed.get("selected_plugin_ids")) if x in plugin_by_id]
    selected_plugin_names = [x for x in _to_str_list(parsed.get("selected_plugin_names")) if x in plugin_by_name]

    # Normalize plugin choices so id/name are consistent.
    chosen_ids = set(selected_plugin_ids)
    chosen_names = set(selected_plugin_names)
    for pid in list(chosen_ids):
        name = str(plugin_by_id[pid].get("name", "")).strip()
        if name:
            chosen_names.add(name)
    for name in list(chosen_names):
        plugin = plugin_by_name.get(name)
        if plugin:
            pid = str(plugin.get("id", "")).strip()
            if pid:
                chosen_ids.add(pid)

    selected_skills = [x for x in _to_str_list(parsed.get("selected_skills")) if x in available_skill_set]
    analysis_focus = _to_str_list(parsed.get("analysis_focus"))
    chart_focus = _to_str_list(parsed.get("chart_focus"))

    decision_reason = str(parsed.get("decision_reason", "")).strip()
    if not decision_reason:
        raise ValueError("planner decision_reason is required")

    # If planner requests MCP but selects no tool, treat as invalid output.
    if need_mcp and not chosen_ids and not chosen_names:
        raise ValueError("planner set need_mcp=true without selected plugins")

    return {
        "decision_reason": decision_reason,
        "need_nl2sql": need_nl2sql,
        "need_rag": need_rag,
        "need_mcp": need_mcp,
        "selected_plugin_ids": sorted(chosen_ids),
        "selected_plugin_names": sorted(chosen_names),
        "selected_skills": selected_skills,
        "analysis_focus": analysis_focus,
        "chart_focus": chart_focus,
    }


def _visualization_data(pricing_plan: dict[str, Any], rag_count: int, mcp_count: int) -> dict[str, Any]:
    quote = int(pricing_plan.get("suggested_quote"))
    margin = float(pricing_plan.get("gross_margin"))
    return {
        "charts": [
            {
                "chart_id": "quote_value",
                "type": "metric",
                "title": "Suggested Quote",
                "value": quote,
                "unit": "CNY",
            },
            {
                "chart_id": "margin_ratio",
                "type": "gauge",
                "title": "Gross Margin",
                "value": margin,
                "min": 0,
                "max": 1,
                "unit": "ratio",
            },
            {
                "chart_id": "evidence_coverage",
                "type": "bar",
                "title": "Evidence Coverage",
                "x": ["RAG", "MCP"],
                "y": [rag_count, mcp_count],
                "unit": "count",
            },
        ]
    }


def run_bidding_agent_analysis(
    user_query: str,
    extracted_fields: dict[str, Any],
    nl2sql_result: dict[str, Any],
    rag_results: list[dict[str, Any]],
    tool_traces: list[dict[str, Any]],
    llm_generate: Callable[[str, str], str] | None = None,
    system_prompt: str | None = None,
    user_prompt_template: str | None = None,
) -> dict[str, Any]:
    base = analyze_bid(
        extracted_fields=extracted_fields,
        nl2sql_result=nl2sql_result,
        rag_results=rag_results,
        llm_generate=llm_generate,
        system_prompt=system_prompt,
        user_prompt_template=user_prompt_template,
    )
    visualization = _visualization_data(
        pricing_plan=base.get("pricing_plan", {}),
        rag_count=len(rag_results),
        mcp_count=len(tool_traces),
    )
    return {
        **base,
        "user_query": user_query,
        "tool_traces": tool_traces,
        "retrieved_chunks": rag_results[:8],
        "visualization": visualization,
    }

