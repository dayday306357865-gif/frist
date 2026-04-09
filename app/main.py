from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path
import uuid
from typing import Any

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import Base, SessionLocal, engine, get_db
from app.graph_runtime import ChatGraphCallbacks, ChatGraphPayload, run_chat_graph
from app.models import (
    AuditReport,
    Bid,
    BidExtraction,
    BidOCRRun,
    CompanyParameter,
    Contract,
    KnowledgeChunk,
    MCPPlugin,
    PromptRun,
    PromptVersion,
    RuntimeSetting,
    SkillConfig,
    TaskRun,
    TeamMember,
)
from app.schemas import (
    BidBundleCreateResponse,
    BiddingAgentRunRequest,
    BiddingAgentRunResponse,
    BidAnalyzeResponse,
    BidCreateResponse,
    BidOCRRequest,
    BidOCRResponse,
    BidParseResponse,
    ChatRunRequest,
    ChatRunResponse,
    CompanyParameterUpsert,
    ContractAuditResponse,
    ContractGenerateRequest,
    ContractGenerateResponse,
    KnowledgeChunkCreate,
    MCPPluginUpsert,
    ModelRoutingUpdate,
    ProviderConfigUpsert,
    PromptVersionCreate,
    SkillConfigUpsert,
    TaskStatusResponse,
    TeamMemberUpsert,
)
from app.services.bidding_agent import plan_bidding_agent, run_bidding_agent_analysis
from app.services.bid_analyzer import analyze_bid
from app.services.bid_parser import parse_tender_text
from app.services.chat_runtime import add_event, create_run, get_run, set_status
from app.services.contract_auditor import audit_contract
from app.services.contract_generator import generate_contract_draft
from app.services.document_parser import extract_document_text
from app.services.mcp_runner import run_plugin
from app.services.model_engine_router import get_provider, list_all_providers
from app.services.nl2sql_service import query_company_parameters
from app.services.ocr_service import recognize_document
from app.services.rag_service import retrieve_knowledge

app = FastAPI(title="BiaoYue Multi-Agent API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    Path(settings.storage_dir).mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)


def _create_task(db: Session, biz_type: str, biz_id: str, status: str, detail: dict) -> TaskRun:
    task = TaskRun(biz_type=biz_type, biz_id=biz_id, status=status, detail_json=detail)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def _get_runtime_setting(db: Session, key: str) -> str | None:
    row = db.query(RuntimeSetting).filter(RuntimeSetting.setting_key == key).first()
    return row.setting_value if row else None


def _set_runtime_setting(db: Session, key: str, value: str) -> None:
    row = db.query(RuntimeSetting).filter(RuntimeSetting.setting_key == key).first()
    if row is None:
        row = RuntimeSetting(setting_key=key, setting_value=value)
    else:
        row.setting_value = value
    db.add(row)


def _get_provider_overrides(db: Session) -> dict[str, dict[str, Any]]:
    raw = _get_runtime_setting(db, "provider_overrides_json")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _set_provider_overrides(db: Session, overrides: dict[str, dict[str, Any]]) -> None:
    _set_runtime_setting(db, "provider_overrides_json", json.dumps(overrides, ensure_ascii=False))


def _routing(db: Session) -> dict[str, str]:
    return {
        "reasoning_provider": _get_runtime_setting(db, "route_reasoning_provider") or "siliconflow",
        "reasoning_model": _get_runtime_setting(db, "route_reasoning_model") or "",
        "vision_provider": _get_runtime_setting(db, "route_vision_provider") or "siliconflow",
        "vision_model": _get_runtime_setting(db, "route_vision_model") or "",
    }


def _discover_skills_local() -> list[dict[str, Any]]:
    base = Path.home() / ".agents" / "skills"
    if not base.exists():
        return []
    result: list[dict[str, Any]] = []
    for p in sorted(base.iterdir()):
        if not p.is_dir():
            continue
        result.append(
            {
                "skill_name": p.name,
                "path": str(p),
                "has_skill_md": (p / "SKILL.md").exists(),
                "has_readme": (p / "README.md").exists(),
            }
        )
    return result


def _safe_rel_path(raw: str, fallback_name: str) -> str:
    rel = (raw or "").strip().replace("\\", "/")
    if not rel:
        return fallback_name
    rel = rel.lstrip("/")
    norm = os.path.normpath(rel).replace("\\", "/")
    if norm.startswith("..") or norm.startswith("/"):
        return fallback_name
    return norm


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


def _quick_intent(user_query: str) -> tuple[str, float, str] | None:
    q_raw = (user_query or "").strip()
    if not q_raw:
        return "general_chat", 0.9, "empty_query_default"

    q = q_raw.lower()
    q_norm = re.sub(r"\s+", "", q)
    q_norm = re.sub(r"[!！?？,，.。~～]+$", "", q_norm)

    greetings = {
        "hi",
        "hello",
        "hey",
        "yo",
        "你好",
        "您好",
        "嗨",
        "在吗",
        "在么",
        "早上好",
        "下午好",
        "晚上好",
    }
    if q_norm in greetings:
        return "general_chat", 0.99, "quick_rule:greeting"

    bidding_kw = ["招标", "投标", "标书", "招采", "报价", "rfp", "tender", "bid", "pricing"]
    if any(k in q for k in bidding_kw):
        return "bidding", 0.92, "quick_rule:bidding_keywords"

    contract_kw = ["合同", "条款", "法务", "审查", "审阅", "违约", "风险", "contract", "clause", "legal"]
    if any(k in q for k in contract_kw):
        return "contract_audit", 0.92, "quick_rule:contract_keywords"

    return None


def _detect_intent(db: Session, user_query: str) -> tuple[str, float, str]:
    quick = _quick_intent(user_query)
    if quick is not None:
        return quick

    route = _routing(db)
    provider_overrides = _get_provider_overrides(db)
    provider_name = route["reasoning_provider"]
    provider = get_provider(provider_name, provider_overrides)
    if provider is None or not provider.enabled:
        raise ValueError("intent routing requires an enabled reasoning model")

    model_name = route["reasoning_model"] or provider.cfg.reasoning_default
    if not model_name:
        raise ValueError("intent routing model is not configured")

    system_prompt = (
        "Classify user intent and return JSON only: "
        "{\"intent\":\"bidding|contract_audit|general_chat\",\"confidence\":0-1,\"reason\":\"...\"}."
    )
    raw = provider.chat(
        model=model_name,
        system_prompt=system_prompt,
        user_prompt=user_query,
        temperature=0,
    )
    parsed = _extract_json_object(raw)
    if not parsed:
        raise ValueError("intent router returned invalid json")

    intent = str(parsed.get("intent", "")).strip()
    if intent not in {"bidding", "contract_audit", "general_chat"}:
        raise ValueError(f"invalid intent: {intent}")

    try:
        confidence = float(parsed.get("confidence"))
    except Exception as exc:
        raise ValueError("intent router confidence is invalid") from exc
    confidence = max(0.0, min(1.0, confidence))

    reason = str(parsed.get("reason", "")).strip()
    return intent, confidence, reason

def _emit_node(run_id: str, node: str, status: str, meta: dict[str, Any] | None = None) -> None:
    add_event(
        run_id,
        {
            "type": "node",
            "node": node,
            "status": status,
            "meta": (meta or {}),
        },
    )


def _emit_text_stream(run_id: str, text: str, chunk_size: int = 12) -> None:
    for i in range(0, len(text), chunk_size):
        add_event(run_id, {"type": "message_chunk", "chunk": text[i : i + chunk_size]})


@app.post("/api/v1/bids", response_model=BidCreateResponse)
async def create_bid(
    project_name: str = Form(...),
    customer_name: str = Form(...),
    tender_file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> BidCreateResponse:
    bid = Bid(project_name=project_name, customer_name=customer_name, tender_file_url="")
    db.add(bid)
    db.commit()
    db.refresh(bid)

    target_dir = Path(settings.storage_dir) / "bids" / bid.id
    target_dir.mkdir(parents=True, exist_ok=True)
    target_file = target_dir / tender_file.filename
    content = await tender_file.read()
    target_file.write_bytes(content)

    bid.tender_file_url = str(target_file)
    bid.status = "uploaded"
    db.add(bid)
    db.commit()

    task = _create_task(db, "bid", bid.id, "uploaded", {"filename": tender_file.filename})
    return BidCreateResponse(bid_id=bid.id, status=bid.status, task_id=task.id)


@app.get("/api/v1/bids")
def list_bids(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(Bid).order_by(Bid.created_at.desc()).limit(200).all()
    return [
        {
            "id": r.id,
            "project_name": r.project_name,
            "customer_name": r.customer_name,
            "status": r.status,
            "tender_file_url": r.tender_file_url,
            "created_at": r.created_at.isoformat(),
            "updated_at": r.updated_at.isoformat() if r.updated_at else r.created_at.isoformat(),
        }
        for r in rows
    ]


@app.post("/api/v1/bids/bundle", response_model=BidBundleCreateResponse)
async def create_bid_bundle(
    project_name: str = Form(...),
    customer_name: str = Form(...),
    tender_files: list[UploadFile] = File(...),
    relative_paths: list[str] = Form(default=[]),
    db: Session = Depends(get_db),
) -> BidBundleCreateResponse:
    if not tender_files:
        raise HTTPException(status_code=400, detail="No files uploaded")

    bid = Bid(project_name=project_name, customer_name=customer_name, tender_file_url="")
    db.add(bid)
    db.commit()
    db.refresh(bid)

    bundle_dir = Path(settings.storage_dir) / "bids" / bid.id / "bundle"
    bundle_dir.mkdir(parents=True, exist_ok=True)

    saved = 0
    manifest: list[dict[str, Any]] = []
    for idx, up in enumerate(tender_files):
        fallback = up.filename or f"file_{idx}"
        rel_raw = relative_paths[idx] if idx < len(relative_paths) else fallback
        rel = _safe_rel_path(rel_raw, fallback)
        target = bundle_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        content = await up.read()
        target.write_bytes(content)
        saved += 1
        manifest.append({"name": up.filename, "relative_path": rel, "size": len(content)})

    bid.tender_file_url = str(bundle_dir)
    bid.status = "uploaded"
    db.add(bid)
    db.commit()

    task = _create_task(db, "bid", bid.id, "uploaded_bundle", {"file_count": saved, "manifest": manifest[:30]})
    return BidBundleCreateResponse(bid_id=bid.id, status=bid.status, file_count=saved, task_id=task.id)


@app.post("/api/v1/bids/{bid_id}/ocr", response_model=BidOCRResponse)
def ocr_bid_document(
    bid_id: str,
    payload: BidOCRRequest,
    db: Session = Depends(get_db),
) -> BidOCRResponse:
    bid = db.get(Bid, bid_id)
    if not bid:
        raise HTTPException(status_code=404, detail="Bid not found")

    route = _routing(db)
    provider_name = payload.provider or route["vision_provider"]
    model_name = payload.model or route["vision_model"]
    provider_overrides = _get_provider_overrides(db)

    out = recognize_document(
        file_path=bid.tender_file_url,
        provider_name=provider_name,
        model_name=model_name,
        provider_overrides=provider_overrides,
        force_model=payload.force_model,
        max_pages=max(1, min(payload.max_pages, 10)),
    )

    ocr_run = BidOCRRun(
        bid_id=bid.id,
        provider=out["provider"],
        model=out["model"],
        engine_type=out["engine_type"],
        recognized_text=out["recognized_text"],
        metadata_json=out["metadata"],
    )
    bid.status = "ocr_done"
    db.add_all([ocr_run, bid])
    db.commit()
    db.refresh(ocr_run)

    task = _create_task(
        db,
        "bid",
        bid.id,
        "ocr_done",
        {"provider": out["provider"], "model": out["model"], "engine_type": out["engine_type"]},
    )
    return BidOCRResponse(
        bid_id=bid.id,
        provider=ocr_run.provider,
        model=ocr_run.model,
        engine_type=ocr_run.engine_type,
        recognized_text=ocr_run.recognized_text,
        metadata=ocr_run.metadata_json or {},
        task_id=task.id,
    )


@app.get("/api/v1/bids/{bid_id}/ocr-runs")
def list_bid_ocr_runs(bid_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = (
        db.query(BidOCRRun)
        .filter(BidOCRRun.bid_id == bid_id)
        .order_by(BidOCRRun.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "provider": r.provider,
            "model": r.model,
            "engine_type": r.engine_type,
            "recognized_text": r.recognized_text[:2000],
            "metadata": r.metadata_json or {},
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@app.post("/api/v1/bids/{bid_id}/parse", response_model=BidParseResponse)
def parse_bid(bid_id: str, db: Session = Depends(get_db)) -> BidParseResponse:
    bid = db.get(Bid, bid_id)
    if not bid:
        raise HTTPException(status_code=404, detail="Bid not found")

    latest_ocr = (
        db.query(BidOCRRun)
        .filter(BidOCRRun.bid_id == bid.id)
        .order_by(BidOCRRun.created_at.desc())
        .first()
    )
    raw_text = (latest_ocr.recognized_text if latest_ocr else "") or extract_document_text(bid.tender_file_url)
    extracted = parse_tender_text(raw_text)
    extraction = BidExtraction(bid_id=bid.id, extracted_json=extracted)
    bid.status = "parsed"
    db.add_all([extraction, bid])
    db.commit()

    task = _create_task(db, "bid", bid.id, "parsed", {"extracted_fields": extracted})
    return BidParseResponse(bid_id=bid.id, status=bid.status, extracted_fields=extracted, task_id=task.id)


@app.post("/api/v1/bids/{bid_id}/analyze", response_model=BidAnalyzeResponse)
def analyze_bid_endpoint(
    bid_id: str,
    prompt_version_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> BidAnalyzeResponse:
    bid = db.get(Bid, bid_id)
    if not bid:
        raise HTTPException(status_code=404, detail="Bid not found")

    extraction = (
        db.query(BidExtraction).filter(BidExtraction.bid_id == bid.id).order_by(BidExtraction.created_at.desc()).first()
    )
    if not extraction:
        raise HTTPException(status_code=400, detail="Bid must be parsed before analyze")

    query_text = (
        f"{extraction.extracted_json.get('delivery_period', '')} "
        f"{' '.join(extraction.extracted_json.get('required_qualifications', []))}"
    )
    nl2sql_result = query_company_parameters(db, query_text=query_text, domain="presales")
    rag_results = retrieve_knowledge(db, query_text=query_text, source_types=["history_contract", "tender", "law_rule"])

    route = _routing(db)
    provider_name = route["reasoning_provider"]
    model_name = route["reasoning_model"]
    provider_overrides = _get_provider_overrides(db)
    provider = get_provider(provider_name, provider_overrides)

    prompt_ver: PromptVersion | None = None
    if prompt_version_id:
        prompt_ver = db.get(PromptVersion, prompt_version_id)
    else:
        prompt_ver = (
            db.query(PromptVersion)
            .filter(PromptVersion.scene == "bidding", PromptVersion.is_active == True)  # noqa: E712
            .order_by(PromptVersion.version.desc())
            .first()
        )

    if provider is None or not provider.enabled:
        raise HTTPException(status_code=503, detail="Reasoning model is unavailable")
    if not (model_name or provider.cfg.reasoning_default):
        raise HTTPException(status_code=503, detail="Reasoning model is not configured")

    def llm_generate(system_prompt: str, user_prompt: str) -> str:
        model = model_name or provider.cfg.reasoning_default
        return provider.chat(model=model, system_prompt=system_prompt, user_prompt=user_prompt, temperature=0.2)

    analysis = analyze_bid(
        extraction.extracted_json,
        nl2sql_result,
        rag_results,
        llm_generate=llm_generate,
        system_prompt=(prompt_ver.system_prompt if prompt_ver else None),
        user_prompt_template=(prompt_ver.user_prompt_template if prompt_ver else None),
    )
    final_model = model_name or provider.cfg.reasoning_default
    analysis["evidence_refs"].append(f"llm:{provider_name}:{final_model}")
    if prompt_ver:
        analysis["evidence_refs"].append(f"prompt:{prompt_ver.id}")

    bid.status = "analyzing"
    db.add(bid)
    db.commit()

    if prompt_ver:
        run = PromptRun(
            scene="bidding",
            prompt_version_id=prompt_ver.id,
            input_json={
                "extracted_fields": extraction.extracted_json,
                "nl2sql_result": nl2sql_result,
                "rag_results": rag_results[:3],
            },
            output_json=analysis,
        )
        db.add(run)
        db.commit()

    task = _create_task(db, "bid", bid.id, "analyzing", analysis)
    return BidAnalyzeResponse(
        bid_id=bid.id,
        pricing_plan=analysis["pricing_plan"],
        bidding_strategy=analysis["bidding_strategy"],
        evidence_refs=analysis["evidence_refs"],
        task_id=task.id,
    )


@app.post("/api/v1/agents/bidding/run", response_model=BiddingAgentRunResponse)
def run_bidding_agent(
    payload: BiddingAgentRunRequest,
    db: Session = Depends(get_db),
) -> BiddingAgentRunResponse:
    bid = db.get(Bid, payload.bid_id)
    if not bid:
        raise HTTPException(status_code=404, detail="Bid not found")

    route = _routing(db)
    provider_overrides = _get_provider_overrides(db)
    provider_name = route["reasoning_provider"]
    model_name = route["reasoning_model"]
    provider = get_provider(provider_name, provider_overrides)

    if provider is None or not provider.enabled:
        raise HTTPException(status_code=503, detail="Reasoning model is unavailable")
    if not (model_name or provider.cfg.reasoning_default):
        raise HTTPException(status_code=503, detail="Reasoning model is not configured")

    def llm_generate(system_prompt: str, user_prompt: str) -> str:
        model = model_name or provider.cfg.reasoning_default
        return provider.chat(model=model, system_prompt=system_prompt, user_prompt=user_prompt, temperature=0.2)

    if payload.auto_ocr:
        ocr_out = recognize_document(
            file_path=bid.tender_file_url,
            provider_name=(payload.ocr_provider or route["vision_provider"]),
            model_name=(payload.ocr_model or route["vision_model"]),
            provider_overrides=provider_overrides,
            force_model=payload.force_model_ocr,
            max_pages=max(1, min(payload.max_pages, 10)),
        )
        ocr_run = BidOCRRun(
            bid_id=bid.id,
            provider=ocr_out["provider"],
            model=ocr_out["model"],
            engine_type=ocr_out["engine_type"],
            recognized_text=ocr_out["recognized_text"],
            metadata_json=ocr_out["metadata"],
        )
        bid.status = "ocr_done"
        db.add_all([ocr_run, bid])
        db.commit()

    extraction = (
        db.query(BidExtraction).filter(BidExtraction.bid_id == bid.id).order_by(BidExtraction.created_at.desc()).first()
    )
    if extraction is None:
        latest_ocr = (
            db.query(BidOCRRun).filter(BidOCRRun.bid_id == bid.id).order_by(BidOCRRun.created_at.desc()).first()
        )
        raw_text = (latest_ocr.recognized_text if latest_ocr else "") or extract_document_text(bid.tender_file_url)
        extracted = parse_tender_text(raw_text)
        extraction = BidExtraction(bid_id=bid.id, extracted_json=extracted)
        bid.status = "parsed"
        db.add_all([extraction, bid])
        db.commit()

    enabled_plugins = (
        db.query(MCPPlugin).filter(MCPPlugin.enabled == True).order_by(MCPPlugin.created_at.desc()).all()  # noqa: E712
    )
    plugin_brief = [
        {"id": p.id, "name": p.name, "plugin_type": p.plugin_type, "config": p.config_json or {}}
        for p in enabled_plugins
    ]
    discovered = _discover_skills_local()
    skill_cfg_map = {r.skill_name: r.enabled for r in db.query(SkillConfig).all()}
    enabled_skills = [
        s["skill_name"] for s in discovered if skill_cfg_map.get(s["skill_name"], True)
    ]

    plan = plan_bidding_agent(
        user_query=payload.user_query,
        extracted_fields=extraction.extracted_json,
        available_plugins=plugin_brief,
        available_skills=enabled_skills,
        llm_generate=llm_generate,
    )

    query_text = (
        f'{payload.user_query} {extraction.extracted_json.get("delivery_period", "")} '
        f'{" ".join(extraction.extracted_json.get("required_qualifications", []))}'
    ).strip()
    nl2sql_result = (
        query_company_parameters(db, query_text=query_text, domain="presales")
        if plan.get("need_nl2sql", True)
        else {"domain": "presales", "query_text": query_text, "selected_keys": [], "values": {}}
    )
    rag_results = (
        retrieve_knowledge(
            db,
            query_text=query_text,
            source_types=["history_contract", "tender", "law_rule"],
        )[: max(1, min(payload.rag_top_k, 15))]
        if plan.get("need_rag", False)
        else []
    )

    selected_ids = set(plan.get("selected_plugin_ids", []))
    selected_names = set(plan.get("selected_plugin_names", []))
    tool_traces: list[dict[str, Any]] = []
    if plan.get("need_mcp", False):
        for plugin in enabled_plugins:
            if selected_ids and plugin.id not in selected_ids:
                if plugin.name not in selected_names:
                    continue
            elif (not selected_ids) and selected_names and plugin.name not in selected_names:
                continue
            params: dict[str, Any] = {}
            if plugin.plugin_type == "crawler":
                params = {"url": (plugin.config_json or {}).get("default_url", "")}
            elif plugin.plugin_type == "http_jsonrpc":
                params = {"method": (plugin.config_json or {}).get("method") or "tools/list", "params": {}}
            elif plugin.plugin_type == "http_rest":
                params = {"http_method": (plugin.config_json or {}).get("http_method") or "GET", "body": {}}
            try:
                out = run_plugin(db, plugin, params)
                tool_traces.append({"plugin_id": plugin.id, "plugin_name": plugin.name, "ok": True, "output": out})
            except Exception as e:
                tool_traces.append({"plugin_id": plugin.id, "plugin_name": plugin.name, "ok": False, "error": str(e)})
            if len(tool_traces) >= 3:
                break

    prompt_ver: PromptVersion | None = None
    if payload.prompt_version_id:
        prompt_ver = db.get(PromptVersion, payload.prompt_version_id)
    else:
        prompt_ver = (
            db.query(PromptVersion)
            .filter(PromptVersion.scene == "bidding", PromptVersion.is_active == True)  # noqa: E712
            .order_by(PromptVersion.version.desc())
            .first()
        )

    analysis = run_bidding_agent_analysis(
        user_query=payload.user_query,
        extracted_fields=extraction.extracted_json,
        nl2sql_result=nl2sql_result,
        rag_results=rag_results,
        tool_traces=tool_traces,
        llm_generate=llm_generate,
        system_prompt=(prompt_ver.system_prompt if prompt_ver else None),
        user_prompt_template=(prompt_ver.user_prompt_template if prompt_ver else None),
    )

    final_model = model_name or provider.cfg.reasoning_default
    analysis["evidence_refs"].append(f"llm:{provider_name}:{final_model}")
    if prompt_ver:
        analysis["evidence_refs"].append(f"prompt:{prompt_ver.id}")

    run = PromptRun(
        scene="bidding",
        prompt_version_id=(prompt_ver.id if prompt_ver else None),
        input_json={
            "user_query": payload.user_query,
            "plan": plan,
            "extracted_fields": extraction.extracted_json,
            "nl2sql_result": nl2sql_result,
            "rag_count": len(rag_results),
            "tool_traces": tool_traces,
        },
        output_json=analysis,
    )
    db.add(run)
    bid.status = "agent_done"
    db.add(bid)
    db.commit()

    task = _create_task(
        db,
        "bid",
        bid.id,
        "agent_done",
        {"plan": plan, "evidence_refs": analysis.get("evidence_refs", [])[:12]},
    )
    return BiddingAgentRunResponse(
        bid_id=bid.id,
        agent_plan=plan,
        pricing_plan=analysis["pricing_plan"],
        bidding_strategy=analysis["bidding_strategy"],
        evidence_refs=analysis["evidence_refs"],
        tool_traces=analysis["tool_traces"],
        retrieved_chunks=analysis["retrieved_chunks"],
        visualization=analysis["visualization"],
        selected_skills=plan.get("selected_skills", []),
        task_id=task.id,
    )


def _execute_chat_run(run_id: str, payload_data: dict[str, Any]) -> None:
    set_status(run_id, "running")
    add_event(run_id, {"type": "run_started"})
    db = SessionLocal()
    try:
        payload = ChatRunRequest(**payload_data)

        def add_ev(event: dict[str, Any]) -> None:
            add_event(run_id, event)

        def emit_node(node: str, status: str, meta: dict[str, Any] | None = None) -> None:
            _emit_node(run_id, node, status, meta)

        def emit_text(text: str) -> None:
            _emit_text_stream(run_id, text)

        def detect_intent(query: str) -> tuple[str, float, str]:
            return _detect_intent(db, query)

        def run_bidding(bid_id: str | None, user_query: str, auto_ocr: bool, rag_top_k: int) -> dict[str, Any]:
            if not bid_id:
                raise ValueError("bidding route requires bid_id")
            out = run_bidding_agent(
                BiddingAgentRunRequest(
                    bid_id=bid_id,
                    user_query=user_query,
                    auto_ocr=auto_ocr,
                    max_pages=3,
                    rag_top_k=rag_top_k,
                ),
                db,
            )
            return out.model_dump()

        def run_contract_audit(contract_id: str | None) -> dict[str, Any]:
            if not contract_id:
                raise ValueError("contract_audit route requires contract_id")
            out = audit_contract_endpoint(contract_id, db)
            return out.model_dump()

        def run_general_chat(user_query: str) -> dict[str, Any]:
            route = _routing(db)
            provider_overrides = _get_provider_overrides(db)
            provider = get_provider(route["reasoning_provider"], provider_overrides)
            if provider is None or not provider.enabled:
                raise ValueError("general_chat requires an enabled reasoning model")
            model_name = route["reasoning_model"] or provider.cfg.reasoning_default
            if not model_name:
                raise ValueError("general_chat reasoning model is not configured")
            answer = provider.chat(
                model=model_name,
                system_prompt="You are an enterprise presales assistant. Answer directly, accurately, and briefly.",
                user_prompt=user_query,
                temperature=0.2,
            )
            return {
                "answer": answer,
                "provider": route["reasoning_provider"],
                "model": model_name,
                "payload": {},
            }

        callbacks = ChatGraphCallbacks(
            emit_node=emit_node,
            add_event=add_ev,
            emit_text_stream=emit_text,
            detect_intent=detect_intent,
            run_bidding=run_bidding,
            run_contract_audit=run_contract_audit,
            run_general_chat=run_general_chat,
        )
        run_chat_graph(
            ChatGraphPayload(
                user_query=payload.user_query,
                bid_id=payload.bid_id,
                contract_id=payload.contract_id,
                auto_ocr=payload.auto_ocr,
                rag_top_k=payload.rag_top_k,
            ),
            callbacks,
            run_id,
        )

        set_status(run_id, "done")
        add_event(run_id, {"type": "done"})
    except Exception as e:
        add_event(run_id, {"type": "error", "message": str(e)})
        set_status(run_id, "error")
        add_event(run_id, {"type": "done"})
    finally:
        db.close()


@app.post("/api/v1/chat/run", response_model=ChatRunResponse)
def chat_run(payload: ChatRunRequest, background_tasks: BackgroundTasks) -> ChatRunResponse:
    run_id = str(uuid.uuid4())
    create_run(run_id, payload.model_dump())
    background_tasks.add_task(_execute_chat_run, run_id, payload.model_dump())
    return ChatRunResponse(run_id=run_id, status="queued")


@app.get("/api/v1/chat/runs/{run_id}")
def get_chat_run(run_id: str) -> dict[str, Any]:
    data = get_run(run_id)
    if not data:
        raise HTTPException(status_code=404, detail="Run not found")
    return {
        "run_id": data["run_id"],
        "status": data["status"],
        "created_at": data["created_at"],
        "updated_at": data["updated_at"],
    }


@app.get("/api/v1/chat/runs/{run_id}/events")
async def chat_run_events(run_id: str) -> StreamingResponse:
    data = get_run(run_id)
    if not data:
        raise HTTPException(status_code=404, detail="Run not found")

    async def event_generator():
        cursor = 0
        while True:
            snap = get_run(run_id)
            if not snap:
                break
            events = snap["events"]
            while cursor < len(events):
                ev = events[cursor]
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                cursor += 1
            if snap["status"] in {"done", "error"} and cursor >= len(events):
                break
            await asyncio.sleep(0.2)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@app.post("/api/v1/contracts/generate", response_model=ContractGenerateResponse)
def generate_contract(payload: ContractGenerateRequest, db: Session = Depends(get_db)) -> ContractGenerateResponse:
    bid = db.get(Bid, payload.bid_id)
    if not bid:
        raise HTTPException(status_code=404, detail="Bid not found")

    content = generate_contract_draft(payload.bid_id, payload.template_id, payload.special_requirements)
    contract = Contract(
        bid_id=payload.bid_id,
        template_code=payload.template_id,
        version=1,
        content_text=content,
        status="draft_ready",
    )
    db.add(contract)
    db.commit()
    db.refresh(contract)

    task = _create_task(db, "contract", contract.id, "draft_ready", {"template_id": payload.template_id})
    return ContractGenerateResponse(contract_id=contract.id, version=contract.version, status=contract.status, task_id=task.id)


@app.post("/api/v1/contracts/{contract_id}/audit", response_model=ContractAuditResponse)
def audit_contract_endpoint(contract_id: str, db: Session = Depends(get_db)) -> ContractAuditResponse:
    contract = db.get(Contract, contract_id)
    if not contract:
        raise HTTPException(status_code=404, detail="Contract not found")

    route = _routing(db)
    provider_overrides = _get_provider_overrides(db)
    provider_name = route["reasoning_provider"]
    model_name = route["reasoning_model"]
    provider = get_provider(provider_name, provider_overrides)
    if provider is None or not provider.enabled:
        raise HTTPException(status_code=503, detail="Reasoning model is unavailable")
    if not (model_name or provider.cfg.reasoning_default):
        raise HTTPException(status_code=503, detail="Reasoning model is not configured")

    def llm_generate(system_prompt: str, user_prompt: str) -> str:
        model = model_name or provider.cfg.reasoning_default
        return provider.chat(model=model, system_prompt=system_prompt, user_prompt=user_prompt, temperature=0.1)

    result = audit_contract(contract.content_text, llm_generate=llm_generate)
    result.setdefault("evidence_refs", []).append(f"llm:{provider_name}:{model_name or provider.cfg.reasoning_default}")
    report = AuditReport(
        contract_id=contract.id,
        risk_score=result["risk_score"],
        risk_level=result["risk_level"],
        findings_json=result["findings"],
        compliance_status=result["compliance_status"],
    )
    contract.status = "auditing"
    db.add_all([report, contract])
    db.commit()

    task = _create_task(db, "contract", contract.id, "auditing", result)
    return ContractAuditResponse(
        contract_id=contract.id,
        risk_score=result["risk_score"],
        risk_level=result["risk_level"],
        findings=result["findings"],
        compliance_status=result["compliance_status"],
        task_id=task.id,
    )


@app.get("/api/v1/tasks/{task_id}", response_model=TaskStatusResponse)
def get_task_status(task_id: str, db: Session = Depends(get_db)) -> TaskStatusResponse:
    task = db.get(TaskRun, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return TaskStatusResponse(
        task_id=task.id,
        biz_type=task.biz_type,
        biz_id=task.biz_id,
        status=task.status,
        detail=task.detail_json or {},
    )


@app.post("/api/v1/company-parameters")
def upsert_company_parameter(payload: CompanyParameterUpsert, db: Session = Depends(get_db)) -> dict:
    row = (
        db.query(CompanyParameter)
        .filter(CompanyParameter.domain == payload.domain, CompanyParameter.param_key == payload.param_key)
        .first()
    )
    if row is None:
        row = CompanyParameter(
            domain=payload.domain,
            param_key=payload.param_key,
            param_value=payload.param_value,
            source=payload.source,
        )
    else:
        row.param_value = payload.param_value
        row.source = payload.source
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "domain": row.domain, "param_key": row.param_key}


@app.get("/api/v1/company-parameters")
def list_company_parameters(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(CompanyParameter).order_by(CompanyParameter.updated_at.desc()).all()
    return [
        {
            "id": row.id,
            "domain": row.domain,
            "param_key": row.param_key,
            "param_value": row.param_value,
            "source": row.source,
        }
        for row in rows
    ]


@app.post("/api/v1/knowledge/chunks")
def create_knowledge_chunk(payload: KnowledgeChunkCreate, db: Session = Depends(get_db)) -> dict:
    chunk = KnowledgeChunk(
        source_type=payload.source_type,
        source_id=payload.source_id,
        chunk_text=payload.chunk_text,
        metadata_json=payload.metadata,
    )
    db.add(chunk)
    db.commit()
    db.refresh(chunk)
    return {"chunk_id": chunk.id, "source_type": chunk.source_type, "source_id": chunk.source_id}


@app.get("/api/v1/knowledge/chunks")
def list_knowledge_chunks(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(KnowledgeChunk).order_by(KnowledgeChunk.created_at.desc()).limit(200).all()
    return [
        {
            "id": row.id,
            "source_type": row.source_type,
            "source_id": row.source_id,
            "chunk_text": row.chunk_text[:500],
            "metadata": row.metadata_json or {},
        }
        for row in rows
    ]


@app.post("/api/v1/mcp/plugins")
def upsert_mcp_plugin(payload: MCPPluginUpsert, db: Session = Depends(get_db)) -> dict:
    row = db.query(MCPPlugin).filter(MCPPlugin.name == payload.name).first()
    if row is None:
        row = MCPPlugin(
            name=payload.name,
            description=payload.description,
            plugin_type=payload.plugin_type,
            config_json=payload.config,
            enabled=payload.enabled,
        )
    else:
        row.description = payload.description
        row.plugin_type = payload.plugin_type
        row.config_json = payload.config
        row.enabled = payload.enabled
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name, "plugin_type": row.plugin_type, "enabled": row.enabled}


@app.get("/api/v1/mcp/plugins")
def list_mcp_plugins(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(MCPPlugin).order_by(MCPPlugin.created_at.desc()).all()
    return [
        {
            "id": row.id,
            "name": row.name,
            "description": row.description,
            "plugin_type": row.plugin_type,
            "enabled": row.enabled,
            "config": row.config_json or {},
        }
        for row in rows
    ]


@app.post("/api/v1/mcp/plugins/{plugin_id}/run")
def run_mcp_plugin(plugin_id: str, params: dict[str, Any], db: Session = Depends(get_db)) -> dict:
    plugin = db.get(MCPPlugin, plugin_id)
    if not plugin:
        raise HTTPException(status_code=404, detail="Plugin not found")
    if not plugin.enabled:
        raise HTTPException(status_code=400, detail="Plugin is disabled")
    try:
        return run_plugin(db, plugin, params)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/v1/team-members")
def upsert_team_member(payload: TeamMemberUpsert, db: Session = Depends(get_db)) -> dict:
    row = db.query(TeamMember).filter(TeamMember.name == payload.name).first()
    if row is None:
        row = TeamMember(name=payload.name, role=payload.role, permissions_json=payload.permissions)
    else:
        row.role = payload.role
        row.permissions_json = payload.permissions
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "name": row.name, "role": row.role}


@app.get("/api/v1/team-members")
def list_team_members(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(TeamMember).order_by(TeamMember.created_at.desc()).all()
    return [{"id": row.id, "name": row.name, "role": row.role, "permissions": row.permissions_json or []} for row in rows]


@app.get("/api/v1/model-engines/providers")
def get_model_providers(db: Session = Depends(get_db)) -> dict:
    overrides = _get_provider_overrides(db)
    return {
        "providers": list_all_providers(overrides),
        "routing": _routing(db),
    }


@app.get("/api/v1/model-engines/siliconflow")
def get_siliconflow_models(db: Session = Depends(get_db)) -> dict:
    providers = list_all_providers(_get_provider_overrides(db))
    sf = next((p for p in providers if p["provider"] == "siliconflow"), None)
    route = _routing(db)
    if sf is None:
        return {"enabled": False, "models": [], "routing": {"reasoning": "", "vision": ""}}
    return {
        "enabled": sf["enabled"],
        "models": sf["models"],
        "routing": {
            "reasoning": route["reasoning_model"] or sf["defaults"]["reasoning"],
            "vision": route["vision_model"] or sf["defaults"]["vision"],
        },
    }


@app.put("/api/v1/model-engines/routing")
def update_model_routing(payload: ModelRoutingUpdate, db: Session = Depends(get_db)) -> dict:
    _set_runtime_setting(db, "route_reasoning_provider", payload.reasoning_provider)
    _set_runtime_setting(db, "route_reasoning_model", payload.reasoning_model)
    _set_runtime_setting(db, "route_vision_provider", payload.vision_provider)
    _set_runtime_setting(db, "route_vision_model", payload.vision_model)
    db.commit()
    return {"ok": True, **_routing(db)}


@app.get("/api/v1/model-engines/provider-configs")
def list_provider_configs(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    providers = list_all_providers(_get_provider_overrides(db))
    return [
        {
            "provider": p["provider"],
            "enabled": p["configured_enabled"],
            "base_url": p["base_url"],
            "reasoning_default": p["defaults"]["reasoning"],
            "vision_default": p["defaults"]["vision"],
            "has_api_key": p["has_api_key"],
        }
        for p in providers
    ]


@app.post("/api/v1/model-engines/provider-configs")
def upsert_provider_config(payload: ProviderConfigUpsert, db: Session = Depends(get_db)) -> dict:
    provider = payload.provider.strip()
    if not provider:
        raise HTTPException(status_code=400, detail="provider is required")

    overrides = _get_provider_overrides(db)
    prev = overrides.get(provider, {})
    merged = {
        "enabled": payload.enabled,
        "base_url": payload.base_url if payload.base_url is not None else prev.get("base_url", ""),
        "api_key": payload.api_key if payload.api_key is not None else prev.get("api_key"),
        "reasoning_default": (
            payload.reasoning_default
            if payload.reasoning_default is not None
            else prev.get("reasoning_default", "")
        ),
        "vision_default": (
            payload.vision_default if payload.vision_default is not None else prev.get("vision_default", "")
        ),
    }
    overrides[provider] = merged
    _set_provider_overrides(db, overrides)
    db.commit()

    providers = list_provider_configs(db)
    row = next((x for x in providers if x["provider"] == provider), None)
    return row or {"provider": provider, "enabled": payload.enabled}


@app.delete("/api/v1/model-engines/provider-configs/{provider_name}")
def delete_provider_override(provider_name: str, db: Session = Depends(get_db)) -> dict:
    overrides = _get_provider_overrides(db)
    if provider_name in overrides:
        overrides.pop(provider_name)
        _set_provider_overrides(db, overrides)
        db.commit()
    return {"ok": True, "provider": provider_name}


@app.post("/api/v1/prompts")
def create_prompt_version(payload: PromptVersionCreate, db: Session = Depends(get_db)) -> dict:
    latest = (
        db.query(PromptVersion)
        .filter(PromptVersion.prompt_key == payload.prompt_key, PromptVersion.scene == payload.scene)
        .order_by(PromptVersion.version.desc())
        .first()
    )
    next_version = (latest.version + 1) if latest else 1

    if payload.is_active:
        active_rows = db.query(PromptVersion).filter(
            PromptVersion.prompt_key == payload.prompt_key,
            PromptVersion.scene == payload.scene,
            PromptVersion.is_active == True,  # noqa: E712
        )
        for row in active_rows:
            row.is_active = False
            db.add(row)

    row = PromptVersion(
        prompt_key=payload.prompt_key,
        scene=payload.scene,
        version=next_version,
        system_prompt=payload.system_prompt,
        user_prompt_template=payload.user_prompt_template,
        is_active=payload.is_active,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "prompt_key": row.prompt_key,
        "scene": row.scene,
        "version": row.version,
        "is_active": row.is_active,
    }


@app.get("/api/v1/prompts")
def list_prompt_versions(scene: str | None = Query(default=None), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    q = db.query(PromptVersion)
    if scene:
        q = q.filter(PromptVersion.scene == scene)
    rows = q.order_by(PromptVersion.created_at.desc()).limit(200).all()
    return [
        {
            "id": r.id,
            "prompt_key": r.prompt_key,
            "scene": r.scene,
            "version": r.version,
            "is_active": r.is_active,
            "system_prompt": r.system_prompt,
            "user_prompt_template": r.user_prompt_template,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@app.post("/api/v1/prompts/{prompt_id}/activate")
def activate_prompt(prompt_id: str, db: Session = Depends(get_db)) -> dict:
    row = db.get(PromptVersion, prompt_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Prompt version not found")
    active_rows = db.query(PromptVersion).filter(
        PromptVersion.prompt_key == row.prompt_key,
        PromptVersion.scene == row.scene,
        PromptVersion.is_active == True,  # noqa: E712
    )
    for item in active_rows:
        item.is_active = False
        db.add(item)
    row.is_active = True
    db.add(row)
    db.commit()
    return {
        "id": row.id,
        "prompt_key": row.prompt_key,
        "scene": row.scene,
        "version": row.version,
        "is_active": row.is_active,
    }


@app.get("/api/v1/prompt-runs")
def list_prompt_runs(scene: str | None = Query(default=None), db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    q = db.query(PromptRun)
    if scene:
        q = q.filter(PromptRun.scene == scene)
    rows = q.order_by(PromptRun.created_at.desc()).limit(200).all()
    return [
        {
            "id": r.id,
            "scene": r.scene,
            "prompt_version_id": r.prompt_version_id,
            "input_json": r.input_json,
            "output_json": r.output_json,
            "score": r.score,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@app.get("/api/v1/skills/discovered")
def discover_skills() -> list[dict[str, Any]]:
    return _discover_skills_local()


@app.post("/api/v1/skills/config")
def upsert_skill_config(payload: SkillConfigUpsert, db: Session = Depends(get_db)) -> dict:
    row = db.query(SkillConfig).filter(SkillConfig.skill_name == payload.skill_name).first()
    if row is None:
        row = SkillConfig(
            skill_name=payload.skill_name,
            enabled=payload.enabled,
            tags_json=payload.tags,
            notes=payload.notes,
        )
    else:
        row.enabled = payload.enabled
        row.tags_json = payload.tags
        row.notes = payload.notes
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "skill_name": row.skill_name, "enabled": row.enabled}


@app.get("/api/v1/skills/config")
def list_skill_config(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(SkillConfig).order_by(SkillConfig.updated_at.desc()).all()
    return [
        {
            "id": r.id,
            "skill_name": r.skill_name,
            "enabled": r.enabled,
            "tags": r.tags_json or [],
            "notes": r.notes or "",
        }
        for r in rows
    ]






