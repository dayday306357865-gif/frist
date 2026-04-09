# Multi-Agent Console PRD (V2.1 Integrated Autonomous Baseline)

## 0. 基线说明
- 本 PRD 为当前唯一产品基线。
- 本版同时继承 V1 已确认产品特性，并升级到“自主可决策 Agent”标准。
- 与本 PRD 冲突的历史 demo/fallback 逻辑一律失效。

## 1. 核心要求（硬约束）
1. 必须是自主可决策 Agent，而不是固定模板问答系统。
2. 必须使用 LangGraph 作为主编排框架（路由/规划/工具/综合均在图中执行）。
3. 禁止业务结论硬编码（报价、策略、审计结论、通用回答均不能写死）。
4. 禁止静默降级为模板答案；依赖不可用时必须显式失败。
5. 必须支持多轮记忆（conversation/message 持久化 + 上下文注入）。
6. 必须可观测、可评测、可回归。

## 2. 产品目标
构建售前多 Agent 控制台，满足：
1. 统一聊天入口（用户只提供文件/目录 + 自然语言问题）。
2. 自动意图路由到三类域：`bidding` / `contract_audit` / `general_chat`。
3. Agent 自主决策是否使用 RAG/MCP/Skill。
4. 输出可追溯（evidence refs、tool traces、model metadata、可视化载荷）。

## 3. 范围
### 3.1 In Scope
1. 前端布局：
   - 顶部：实时流程图
   - 中部：聊天工作区
   - 左侧：功能侧边栏
2. 侧边栏模块（必须是可执行功能，不是占位）：
   - File Library（含图谱构建入口）
   - MCP Library
   - Skill Config Library
   - Model Platform & Routing
3. 三路意图自动路由（不允许用户强制覆盖）。
4. 招标 Agent：文档理解、规划、工具决策、建议输出、图表载荷。
5. 合同审计 Agent：结构化风险输出、整改建议、证据引用。
6. 通用问答 Agent：多轮上下文驱动的正常问答路径。
7. 文件库 -> Neo4j 图谱构建 -> 检索联动。
8. 检索策略：文本 embedding 优先，图像检索回退。
9. LangGraph 主编排 + SSE 事件流可视化。
10. 评测与验收脚本。

### 3.2 Out of Scope
1. 完整多租户隔离（仅保留字段）。
2. 企业 SSO/IAM。
3. 完整运营 BI 看板。

## 4. 用户体验要求
1. 用户上传文件/目录并提问。
2. 系统自动完成：
   - 意图识别
   - 路由选择
   - Agent 规划与执行
3. 顶部流程图实时展示节点状态。
4. 最终返回：
   - 答案
   - 证据引用
   - 工具轨迹
   - 可视化 payload
5. 同一会话支持连续多轮问答，后续轮次利用历史上下文。

## 5. 编排架构（LangGraph 强制）
1. Runtime：LangGraph StateGraph。
2. 标准节点：
   - InputAccepted
   - IntentRouter
   - RouteDecision
   - ContextLoader (memory + files)
   - DocumentUnderstanding (OCR/parse)
   - RetrievalExecutor (text embedding -> image)
   - MCPExecutor
   - SkillExecutor
   - Synthesizer
   - Critic/Verifier
   - VisualizationOutput
   - Finalizer
3. State 最小字段：
   - run_id
   - conversation_id
   - user_query
   - intent
   - plan
   - tool_calls
   - evidence_refs
   - final_answer
   - errors

## 6. 流程图节点与状态
### 6.1 Node 列表
1. Input Accepted
2. Intent Detection
3. Route Decision
4. OCR / Document Understanding
5. Graph Retrieval
6. Vector Retrieval (Text -> Image)
7. MCP / Skill Invocation
8. Synthesis & Recommendation
9. Visualization Output

### 6.2 Node 状态
- `pending`
- `running`
- `success`
- `fail`

## 7. Agent 约束
### 7.1 Intent Router Agent
1. 输出字段必须包含：`intent`、`confidence`、`reason`。
2. 仅允许三类 intent：`bidding`/`contract_audit`/`general_chat`。
3. 当请求包含上传文件上下文（`bid_id`）时，路由强制为 `bidding`，优先执行文档分析。

### 7.2 Bidding Agent
1. 先规划再执行，规划结果为结构化 JSON。
2. 必须显式决策是否调用 RAG/MCP/Skill 及原因。
3. 输出必须包含：
   - pricing suggestion
   - strategy list
   - evidence refs
   - tool traces
   - visualization payload
4. 禁止固定报价/固定策略模板。

### 7.3 Contract Audit Agent
1. 输出 risk score、risk level、findings、compliance status。
2. findings 必须可关联证据来源。
3. 禁止 rule-only 固定文案作为最终答案。

### 7.4 General Chat Agent
1. 使用配置模型回答，支持会话历史。
2. 禁止“路由提示 + 固定回显”模板答案。

## 8. 数据与存储
1. Neo4j：文件库实体关系图谱存储。
2. 向量检索：文本 embedding 主检索，图像 embedding 次检索。
3. 应用数据库：
   - run/event/traces/settings/prompts/skills
   - conversations/messages（多轮记忆）
4. 预留字段：`tenant_id`、`user_id`。

## 9. 非功能要求
1. 可观测性：每个节点输出开始/结束/状态/耗时事件。
2. 可靠性：统一超时/重试/熔断策略。
3. 安全性：前端不暴露密钥，MCP 配置有审计日志。
4. 性能目标：
   - P95 首 token < 4s（general_chat 无工具）
   - P95 端到端 < 30s（bidding 常规场景）

## 10. 整改计划（综合版）
### P0：红线冻结（0.5 天）
1. 禁用硬编码业务结论路径。
2. 禁用静默 fallback 模板答案路径。
3. 同步 PRD/ADR/Plan 基线。

### P1：LangGraph 主链路（2 天）
1. 构建 graph runtime 与 StateGraph。
2. 落地 Router/Planner/Synthesizer/Critic 节点。
3. `chat/run` 迁移为图执行。

### P2：多轮记忆（1 天）
1. conversation/message 表与 API。
2. 前端 conversation_id 绑定。
3. 历史窗口注入路由与综合节点。

### P3：工具治理（1.5 天）
1. Planner 决策驱动 RAG/MCP/Skill。
2. 工具执行统一结果结构与错误分类。
3. 工具失败不伪造成功结论。

### P4：检索与图谱工业化（1.5 天）
1. embedding 检索替换词匹配检索。
2. 文本->图像双阶段检索。
3. Neo4j 图构建链路联调。

### P5：评测与验收（1 天）
1. 路由准确率/事实一致性/幻觉率评测集。
2. 三路由 + 多轮记忆 E2E 自动化。
3. 验收报告输出并冻结版本。

## 11. 验收标准（必须全部满足）
1. 输入“你好”且无文件上下文时，默认走 general_chat，不出现固定模板复读。
2. 请求包含 id_id（已上传文件）时，必须走 idding 路由并执行文档分析链路。
3. 三条路由的决策过程可追溯（intent/route/reason）。
4. 输出必须附带 evidence refs/tool traces/model metadata。
5. 依赖不可用时显式失败，不返回伪正确模板答案。
6. 同一 conversation_id 连续 5 轮问答保持上下文一致性。
7. 文件库可触发图谱构建并可查询。
8. 检索为 embedding 排序且支持图像回退。
9. 可证明由 LangGraph 执行（节点状态转移可见）。

## 12. 风险与应对
1. 模型 JSON 不稳定：schema 校验 + 重试 + 明确失败。
2. 成本和时延上升：模型路由、上下文窗口控制、缓存策略。
3. 工具波动：超时/重试/熔断 + 错误隔离。
4. 范围蔓延：严格按 P0-P5 推进，未验收不扩展。

