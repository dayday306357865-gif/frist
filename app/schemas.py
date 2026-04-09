from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class BidCreateResponse(BaseModel):
    bid_id: str
    status: str
    task_id: str


class BidBundleCreateResponse(BaseModel):
    bid_id: str
    status: str
    file_count: int
    task_id: str


class BidParseResponse(BaseModel):
    bid_id: str
    status: str
    extracted_fields: dict[str, Any]
    task_id: str


class BidOCRRequest(BaseModel):
    provider: str | None = None
    model: str | None = None
    force_model: bool = False
    max_pages: int = 3


class BidOCRResponse(BaseModel):
    bid_id: str
    provider: str
    model: str
    engine_type: str
    recognized_text: str
    metadata: dict[str, Any]
    task_id: str


class BidAnalyzeResponse(BaseModel):
    bid_id: str
    pricing_plan: dict[str, Any]
    bidding_strategy: list[str]
    evidence_refs: list[str]
    task_id: str


class BiddingAgentRunRequest(BaseModel):
    bid_id: str
    user_query: str
    prompt_version_id: str | None = None
    auto_ocr: bool = True
    ocr_provider: str | None = None
    ocr_model: str | None = None
    force_model_ocr: bool = False
    max_pages: int = 3
    rag_top_k: int = 5


class BiddingAgentRunResponse(BaseModel):
    bid_id: str
    agent_plan: dict[str, Any]
    pricing_plan: dict[str, Any]
    bidding_strategy: list[str]
    evidence_refs: list[str]
    tool_traces: list[dict[str, Any]]
    retrieved_chunks: list[dict[str, Any]]
    visualization: dict[str, Any]
    selected_skills: list[str]
    task_id: str


class ChatRunRequest(BaseModel):
    user_query: str
    bid_id: str | None = None
    contract_id: str | None = None
    auto_ocr: bool = True
    rag_top_k: int = 5


class ChatRunResponse(BaseModel):
    run_id: str
    status: str


class ContractGenerateRequest(BaseModel):
    bid_id: str
    template_id: str
    special_requirements: list[str] = []


class ContractGenerateResponse(BaseModel):
    contract_id: str
    version: int
    status: str
    task_id: str


class ContractAuditResponse(BaseModel):
    contract_id: str
    risk_score: int
    risk_level: str
    findings: list[dict[str, Any]]
    compliance_status: str
    task_id: str


class TaskStatusResponse(BaseModel):
    task_id: str
    biz_type: str
    biz_id: str
    status: str
    detail: dict[str, Any]


class CompanyParameterUpsert(BaseModel):
    domain: str
    param_key: str
    param_value: str
    source: str | None = None


class KnowledgeChunkCreate(BaseModel):
    source_type: str
    source_id: str
    chunk_text: str
    metadata: dict[str, Any] = {}


class MCPPluginUpsert(BaseModel):
    name: str
    description: str
    plugin_type: str
    config: dict[str, Any] = {}
    enabled: bool = True


class TeamMemberUpsert(BaseModel):
    name: str
    role: str
    permissions: list[str] = []


class ModelRoutingUpdate(BaseModel):
    reasoning_provider: str = "siliconflow"
    reasoning_model: str
    vision_provider: str = "siliconflow"
    vision_model: str


class ProviderConfigUpsert(BaseModel):
    provider: str
    base_url: str | None = None
    api_key: str | None = None
    reasoning_default: str | None = None
    vision_default: str | None = None
    enabled: bool = True


class PromptVersionCreate(BaseModel):
    prompt_key: str
    scene: str
    system_prompt: str
    user_prompt_template: str
    is_active: bool = True


class SkillConfigUpsert(BaseModel):
    skill_name: str
    enabled: bool = True
    tags: list[str] = []
    notes: str | None = None
