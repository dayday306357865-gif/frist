# Implementation Plan (V2.1 Integrated Autonomous)

## 0. Execution Baseline
- Primary execution baseline: this file.
- Product constraints baseline: `docs/PRD.md` V2.1.
- Change rule: update this file first, then implement.

## 1. Current Snapshot (2026-04-08)
1. Existing completed foundation:
   - Frontend workspace layout (top flow / center chat / left sidebar)
   - Unified chat entry + SSE run events
   - Three route branches are present in current backend
   - MCP/Skill/Model config center basic capabilities are present
2. Existing critical gaps against V2.1:
   - No LangGraph runtime as primary orchestrator yet
   - No persistent multi-turn memory (conversation/messages)
   - Retrieval not fully embedding-first + image-fallback industrial pipeline
   - Evaluation/acceptance harness incomplete
   - Legacy template/fallback risk paths must be fully eliminated

## 2. Milestones (V2.1)
1. `P0` Redline Freeze and Baseline Sync (0.5 day)
2. `P1` LangGraph Core Runtime Migration (2 days)
3. `P2` Conversation Memory and Multi-Turn (1 day)
4. `P3` Tool Decision Governance (1.5 days)
5. `P4` Retrieval and Graph Industrialization (1.5 days)
6. `P5` Evaluation and Acceptance (1 day)

## 3. Work Breakdown

### P0: Redline Freeze and Baseline Sync
1. Remove/ban hardcoded business-answer paths.
2. Remove/ban silent fallback template-answer paths.
3. Align docs baseline:
   - `PRD.md`
   - `IMPLEMENTATION_PLAN.md`
   - `PROGRESS.md`
   - `DECISIONS.md`

Definition of Done:
- Redline constraints documented and enforceable in code review.
- No new fallback/template path can be merged.

### P1: LangGraph Core Runtime Migration
1. Create `app/graph_runtime/` module.
2. Define graph state schema (minimum fields):
   - `run_id`
   - `conversation_id`
   - `user_query`
   - `intent`
   - `plan`
   - `tool_calls`
   - `evidence_refs`
   - `final_answer`
   - `errors`
3. Implement core nodes:
   - InputAccepted
   - IntentRouter
   - RouteDecision
   - ContextLoader
   - DocumentUnderstanding
   - RetrievalExecutor
   - MCPExecutor
   - SkillExecutor
   - Synthesizer
   - CriticVerifier
   - VisualizationOutput
   - Finalizer
4. Route strategy:
   - subgraph for `bidding`
   - subgraph for `contract_audit`
   - subgraph for `general_chat`
5. Integrate into `POST /api/v1/chat/run`.
6. Keep SSE events aligned to node transitions.

Definition of Done:
- `chat/run` executes via LangGraph, not hand-written branch chain.
- Node transitions visible in event stream.

### P2: Conversation Memory and Multi-Turn
1. Add data models and migration:
   - `conversations`
   - `conversation_messages`
2. Update chat contracts:
   - `POST /api/v1/chat/run` accepts `conversation_id`
   - auto-create conversation when absent
3. Persist message turns:
   - user message
   - assistant message
   - metadata (route/model/evidence refs)
4. Inject history window into Router/Planner/Synthesizer prompts.
5. Frontend changes:
   - hold active `conversation_id`
   - continue-turn UX in same session

Definition of Done:
- 5-turn continuity in one conversation is stable and auditable.

### P3: Tool Decision Governance
1. Planner output schema must include:
   - `need_rag`
   - `need_mcp`
   - `need_skill`
   - `reasons`
2. Tool execution contract unify:
   - success payload
   - error payload
   - timeout classification
3. Add deterministic fail-fast policy:
   - unavailable dependency => explicit run failure
   - no fake success answer
4. CriticVerifier enforces grounding checks before final output.

Definition of Done:
- Tool decisions are traceable from plan to execution to final answer.
- Failure behavior is explicit and deterministic.

### P4: Retrieval and Graph Industrialization
1. Replace lexical retrieval with embedding retrieval.
2. Implement two-stage retrieval:
   - stage 1: text embedding ranking
   - stage 2: image retrieval fallback
3. Build File Library -> Neo4j pipeline:
   - chunk parse
   - entity/relation extraction
   - graph write and query
4. Emit retrieval diagnostics in run events.

Definition of Done:
- Retrieval endpoint returns embedding-ranked evidence.
- One file-set graph build and query path passes end-to-end.

### P5: Evaluation and Acceptance
1. Build eval dataset:
   - intent routing
   - bidding grounding
   - contract audit quality
   - general chat multi-turn coherence
2. Automate E2E scenarios:
   - 3 routes
   - 5-turn memory
   - tool-failure explicit error
3. Produce acceptance report with required metrics:
   - intent accuracy
   - grounding pass rate
   - hallucination/fabrication violations
   - latency SLO

Definition of Done:
- All PRD V2.1 acceptance criteria are met and reproducible.

## 4. API Plan (V2.1)
1. Existing core:
   - `POST /api/v1/chat/run`
   - `GET /api/v1/chat/runs/{run_id}/events`
   - `POST /api/v1/agents/bidding/run`
   - `POST /api/v1/contracts/{contract_id}/audit`
2. New/updated:
   - `POST /api/v1/chat/run` (+ `conversation_id`)
   - `GET /api/v1/conversations/{conversation_id}`
   - `GET /api/v1/conversations/{conversation_id}/messages`
   - `POST /api/v1/retrieval/hybrid`
   - `POST /api/v1/graph/build/{file_set_id}`
   - `POST /api/v1/evals/run`
   - `GET /api/v1/evals/{eval_id}`

## 5. Risks and Mitigations
1. Model JSON instability:
   - strict schema validation + bounded retry + explicit fail.
2. Cost/latency increase:
   - model tier routing + context window control + caching.
3. Tool reliability variance:
   - timeout/retry/circuit-breaker and isolation.
4. Scope creep:
   - lock delivery to P0-P5 until acceptance pass.

## 6. Delivery Artifacts
1. LangGraph runtime modules and route subgraphs.
2. Conversation memory schema + APIs + frontend integration.
3. Embedding+image retrieval and Neo4j pipeline.
4. Tool governance and critic verification layer.
5. E2E/eval scripts and acceptance report.
