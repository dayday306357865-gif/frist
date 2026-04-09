# Decisions (ADR Log)

## Usage Rule
- Update this file whenever a scope or architecture decision changes.
- Status values: `accepted`, `superseded`, `proposed`.

## ADR-001 Intent Classes
- Status: `accepted`
- Decision: Intent routing fixed to 3 classes:
  1. `bidding`
  2. `contract_audit`
  3. `general_chat`
- Reason: predictable routing and simpler validation.

## ADR-002 No Manual Agent Override
- Status: `accepted`
- Decision: users cannot force-select target agent in V1.
- Reason: requirement asks for true intent-driven routing.

## ADR-003 User Input Contract
- Status: `accepted`
- Decision: user only provides:
  1. files/folder
  2. natural language question
- Reason: keep UX minimal and agent-centric.

## ADR-004 Frontend Layout
- Status: `accepted`
- Decision:
  - top: real-time flow graph
  - center: chat window
  - left: sidebar modules
- Reason: matches requested operator workflow.

## ADR-005 Sidebar Scope
- Status: `accepted`
- Decision: required modules:
  1. File Library (graph build)
  2. MCP Library
  3. Skill Config Library
  4. Model Platform & Model Selection
- Reason: must be real controls, not static placeholders.

## ADR-006 Graph Storage
- Status: `accepted`
- Decision: knowledge graph persistence uses Neo4j.
- Reason: explicit requirement for graph capabilities.

## ADR-007 Retrieval Strategy
- Status: `accepted`
- Decision: multimodal retrieval policy:
  1. text retrieval first
  2. image retrieval second
- Reason: requested strategy and cost/latency balance.

## ADR-008 Contract Audit Method
- Status: `superseded`
- Decision: contract audit combines rule checks + knowledge support.
- Reason: superseded by strict LLM-first structured audit with evidence.

## ADR-009 Deferred Scope
- Status: `accepted`
- Decision: these are deferred in V1:
  1. multi-tenant isolation (reserve schema fields only)
  2. full chat history replay UI
- Reason: prioritize core agent workflow delivery.

## ADR-010 Execution Baseline
- Status: `accepted`
- Decision: single execution baseline is:
  - `docs/PRD.md`
  - `docs/IMPLEMENTATION_PLAN.md`
  - `docs/DECISIONS.md`
  - `docs/PROGRESS.md`
- Reason: avoid context drift and planning loss across long sessions.

## ADR-011 No Hardcoded Final Output
- Status: `accepted`
- Decision: business final answers cannot be generated from hardcoded templates.
- Reason: hardcoded output breaks trust and industrial quality.

## ADR-012 Fail-Fast over Silent Downgrade
- Status: `accepted`
- Decision: if required model/tool capability is unavailable, return explicit failure.
- Reason: silent fallback causes false confidence and non-deterministic quality.

## ADR-013 Intent Routing Must Be Model-Based
- Status: `accepted`
- Decision: intent routing must come from model output with schema:
  - `intent`
  - `confidence`
  - `reason`
- Reason: keyword-only routing is fragile and causes route errors.

## ADR-014 Conversation Memory Required for Industrial V1.2
- Status: `accepted`
- Decision: multi-turn support requires persistent `conversation` + `message` model.
- Reason: stateless turns cannot satisfy industrial assistant expectations.

## Open Questions (Proposed)
1. Vector backend choice:
   - sqlite prototype extension vs dedicated vector DB.
2. Neo4j deployment mode:
   - local single-node vs dockerized team profile.
3. Event transport roadmap:
   - SSE only vs SSE + WebSocket dual channel.
