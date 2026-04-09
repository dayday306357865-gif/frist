from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph


class ChatGraphState(TypedDict, total=False):
    run_id: str
    user_query: str
    bid_id: str | None
    contract_id: str | None
    auto_ocr: bool
    rag_top_k: int
    intent: str
    intent_confidence: float
    intent_reason: str
    route: str
    final_text: str
    final_payload: dict[str, Any]


@dataclass
class ChatGraphPayload:
    user_query: str
    bid_id: str | None = None
    contract_id: str | None = None
    auto_ocr: bool = True
    rag_top_k: int = 5


@dataclass
class ChatGraphCallbacks:
    emit_node: Callable[[str, str, dict[str, Any] | None], None]
    add_event: Callable[[dict[str, Any]], None]
    emit_text_stream: Callable[[str], None]
    detect_intent: Callable[[str], tuple[str, float, str]]
    run_bidding: Callable[[str | None, str, bool, int], dict[str, Any]]
    run_contract_audit: Callable[[str | None], dict[str, Any]]
    run_general_chat: Callable[[str], dict[str, Any]]


def _build_graph(cb: ChatGraphCallbacks):
    def input_accepted(_: ChatGraphState) -> dict[str, Any]:
        cb.emit_node("input", "running", None)
        cb.emit_node("input", "success", None)
        return {}

    def intent_detection(state: ChatGraphState) -> dict[str, Any]:
        cb.emit_node("intent", "running", None)
        if state.get("bid_id"):
            intent, confidence, reason = "bidding", 1.0, "file_context_short_circuit"
        else:
            intent, confidence, reason = cb.detect_intent(str(state["user_query"]))
        cb.add_event(
            {
                "type": "intent",
                "intent": intent,
                "confidence": confidence,
                "reason": reason,
            }
        )
        cb.emit_node("intent", "success", {"reason": reason})
        return {
            "intent": intent,
            "intent_confidence": confidence,
            "intent_reason": reason,
        }

    def route_decision(state: ChatGraphState) -> dict[str, Any]:
        intent = str(state["intent"])
        bid_id = state.get("bid_id")
        route = "bidding" if bid_id else intent
        reason = "file_context_present" if bid_id else str(state.get("intent_reason") or "intent_router")
        cb.emit_node("route", "running", {"reason": reason})
        cb.add_event({"type": "route", "route": route, "reason": reason})
        cb.emit_node("route", "success", {"reason": reason})
        return {"route": route}

    def bidding_branch(state: ChatGraphState) -> dict[str, Any]:
        bid_id = state.get("bid_id")
        if not bid_id:
            raise ValueError("bidding route requires bid_id")

        cb.emit_node("doc", "running", {"auto_ocr": bool(state.get("auto_ocr", True)), "bid_id": bid_id})
        cb.emit_node("doc", "success", {"bid_id": bid_id})

        rag_top_k = int(state.get("rag_top_k", 5))
        cb.emit_node("retrieve", "running", {"rag_top_k": rag_top_k})
        cb.emit_node("tools", "running", None)

        out = cb.run_bidding(
            bid_id,
            str(state["user_query"]),
            bool(state.get("auto_ocr", True)),
            rag_top_k,
        )

        source_counts: dict[str, int] = {}
        for chunk in out.get("retrieved_chunks", []):
            source = str(chunk.get("source_type", "unknown"))
            source_counts[source] = source_counts.get(source, 0) + 1

        retrieval_summary = {
            "total": len(out.get("retrieved_chunks", [])),
            "by_source": source_counts,
            "top_chunks": out.get("retrieved_chunks", [])[:5],
        }

        cb.emit_node("retrieve", "success", retrieval_summary)
        cb.add_event(
            {
                "type": "plan",
                "plan": out.get("agent_plan", {}),
                "selected_skills": out.get("selected_skills", []),
            }
        )
        cb.add_event({"type": "retrieval_summary", **retrieval_summary})
        cb.add_event({"type": "tool_trace", "traces": out.get("tool_traces", [])})
        cb.add_event(
            {
                "type": "visualization",
                "charts": (out.get("visualization", {}) or {}).get("charts", []),
                "raw": out.get("visualization", {}),
            }
        )
        cb.emit_node("tools", "success", None)

        cb.emit_node("synthesis", "running", None)
        strategy = "\n".join([f"{i + 1}. {x}" for i, x in enumerate(out.get("bidding_strategy", []))])
        if not strategy.strip():
            raise ValueError("bidding strategy is empty")

        evidence_refs = [str(x).strip() for x in out.get("evidence_refs", []) if str(x).strip()]
        if not evidence_refs:
            raise ValueError("bidding evidence_refs is empty")

        pricing_plan = out.get("pricing_plan", {})
        final_text = (
            "Route: bidding\n\n"
            f"Suggested quote: {pricing_plan.get('suggested_quote')}\n"
            f"Gross margin: {pricing_plan.get('gross_margin')}\n\n"
            f"Strategies:\n{strategy}\n\n"
            f"Evidence refs: {', '.join(evidence_refs)}"
        )

        cb.emit_text_stream(final_text)
        cb.add_event(
            {
                "type": "final",
                "route": "bidding",
                "message": final_text,
                "payload": out,
            }
        )
        cb.emit_node("synthesis", "success", None)
        return {
            "final_text": final_text,
            "final_payload": out,
        }

    def contract_branch(state: ChatGraphState) -> dict[str, Any]:
        contract_id = state.get("contract_id")
        if not contract_id:
            raise ValueError("contract_audit route requires contract_id")

        cb.emit_node("doc", "success", None)
        cb.emit_node("retrieve", "success", None)
        cb.emit_node("tools", "running", None)

        out = cb.run_contract_audit(contract_id)
        final_text = (
            "Route: contract_audit\n\n"
            f"Risk score: {out.get('risk_score')}\n"
            f"Risk level: {out.get('risk_level')}\n"
            f"Compliance status: {out.get('compliance_status')}"
        )

        cb.emit_node("tools", "success", None)
        cb.emit_node("synthesis", "running", None)
        cb.emit_text_stream(final_text)
        cb.add_event(
            {
                "type": "final",
                "route": "contract_audit",
                "message": final_text,
                "payload": out,
            }
        )
        cb.emit_node("synthesis", "success", None)
        return {
            "final_text": final_text,
            "final_payload": out,
        }

    def general_branch(state: ChatGraphState) -> dict[str, Any]:
        cb.emit_node("synthesis", "running", None)

        out = cb.run_general_chat(str(state["user_query"]))
        answer = str(out.get("answer", "")).strip()
        if not answer:
            raise ValueError("general_chat answer is empty")

        cb.add_event(
            {
                "type": "model_selected",
                "provider": out.get("provider", ""),
                "model": out.get("model", ""),
            }
        )
        cb.emit_text_stream(answer)
        cb.add_event(
            {
                "type": "final",
                "route": "general_chat",
                "message": answer,
                "payload": out.get("payload", {}),
            }
        )
        cb.emit_node("synthesis", "success", None)
        return {
            "final_text": answer,
            "final_payload": out.get("payload", {}),
        }

    def select_route(state: ChatGraphState) -> str:
        route = str(state.get("route", ""))
        if route not in {"bidding", "contract_audit", "general_chat"}:
            raise ValueError(f"unsupported route: {route}")
        return route

    graph = StateGraph(ChatGraphState)
    graph.add_node("input_accepted", input_accepted)
    graph.add_node("intent_detection", intent_detection)
    graph.add_node("route_decision", route_decision)
    graph.add_node("bidding_branch", bidding_branch)
    graph.add_node("contract_branch", contract_branch)
    graph.add_node("general_branch", general_branch)

    graph.add_edge(START, "input_accepted")
    graph.add_edge("input_accepted", "intent_detection")
    graph.add_edge("intent_detection", "route_decision")
    graph.add_conditional_edges(
        "route_decision",
        select_route,
        {
            "bidding": "bidding_branch",
            "contract_audit": "contract_branch",
            "general_chat": "general_branch",
        },
    )
    graph.add_edge("bidding_branch", END)
    graph.add_edge("contract_branch", END)
    graph.add_edge("general_branch", END)

    return graph.compile()


def run_chat_graph(payload: ChatGraphPayload, cb: ChatGraphCallbacks, run_id: str) -> ChatGraphState:
    graph = _build_graph(cb)
    state: ChatGraphState = {
        "run_id": run_id,
        "user_query": payload.user_query,
        "bid_id": payload.bid_id,
        "contract_id": payload.contract_id,
        "auto_ocr": payload.auto_ocr,
        "rag_top_k": payload.rag_top_k,
    }
    return graph.invoke(state)




