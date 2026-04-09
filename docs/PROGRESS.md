# Progress Board (V1.2)

## Rule
- Track every milestone here.
- Update checkbox state immediately after completing a task.
- Status must reflect running code behavior, not intended design.

## Milestones
- [x] M0: Docs and baseline lock
- [x] M1: Frontend workspace shell
- [x] M2: Orchestration and SSE pipeline
- [~] M3: Hardcoding-free core agents (backend core done, cleanup pending)
- [ ] M4: Conversation memory and multi-turn context
- [ ] M5: Retrieval and graph industrialization
- [ ] M6: Reliability and policy controls
- [ ] M7: Evaluation, E2E, and acceptance

## M3 Checklist
- [x] Intent router switched to model JSON output with confidence/reason
- [x] Removed `bid_id`-based forced bidding override
- [x] Bidding planner switched to model-only planning
- [x] Bidding analyzer switched to model-only structured output
- [x] General chat switched to model-only answer path
- [x] Contract audit switched to model-only structured output
- [x] Model unavailable now returns explicit failure in core branches
- [ ] Remove remaining non-industrial placeholders in UI text and demos

## M4 Checklist
- [ ] Add `conversations` table
- [ ] Add `conversation_messages` table
- [ ] Extend `chat/run` with `conversation_id`
- [ ] Inject prior turns into model context window
- [ ] Frontend continue-turn session handling

## M5 Checklist
- [ ] Replace lexical retrieval with embedding retrieval
- [ ] Implement image retrieval fallback stage
- [ ] Implement Neo4j graph build write pipeline
- [ ] Add retrieval quality traces and diagnostics

## M6 Checklist
- [ ] Standard timeout/retry/circuit-breaker policies
- [ ] Unified error taxonomy for agent/tool/model failures
- [ ] Run-level observability metrics
- [ ] Policy tests for fail-fast behavior

## M7 Checklist
- [ ] Build route accuracy eval set
- [ ] Build grounding/hallucination eval set
- [ ] Add automated E2E scripts for 3 routes
- [ ] Produce acceptance report and signoff

## Change Log
- 2026-04-08:
  - Upgraded baseline to hardcoding-free V1.2.
  - Replaced keyword intent routing with model-based routing (`intent/confidence/reason`).
  - Removed `bid_id` forced route override.
  - Replaced bidding planner/analyzer heuristic output with model-only structured output.
  - Replaced contract audit rule-only output with model-only structured output.
  - Switched general chat to model-only response path.
  - Enforced explicit failure on unavailable reasoning model in core branches.
  - Updated implementation plan to include M4 memory, M5 retrieval industrialization, M6 reliability, M7 evaluation.
