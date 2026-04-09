# 标约智枢（BiaoYue Multi-Agent）
面向售前合同场景的多智能体控制台，包含：
- 招标分析智能体：上传文档 -> 解析 -> NL2SQL 参数检索 -> RAG 召回 -> 竞价建议
- 合同生成智能体：按模板和特殊要求生成合同草案
- 合同审核智能体：输出风险等级、合规状态与发现项

## 快速启动
### 1) 后端
```bash
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 2) 前端
```bash
cd frontend
npm install
npm run dev
```

默认地址：
- 前端：`http://127.0.0.1:5173`
- 后端：`http://127.0.0.1:8000`
- API 文档：`http://127.0.0.1:8000/docs`

## 环境变量
参考 `.env.example`，重点包括：
- `SILICONFLOW_*`
- `DASHSCOPE_*`
- `DATABASE_URL`
- `STORAGE_DIR`

## 侧边栏能力映射（均为真实接口）
### 工作台
- 招标分析：`POST /api/v1/bids`、`/ocr`、`/parse`、`/analyze`
- 合同生成：`POST /api/v1/contracts/generate`
- 合同审核：`POST /api/v1/contracts/{contract_id}/audit`

### 基础设施
- MCP 插件中心：`GET/POST /api/v1/mcp/plugins`、`POST /api/v1/mcp/plugins/{plugin_id}/run`
  - 支持 `crawler`、`http_jsonrpc`、`http_rest`
- 结构化数据库：`GET/POST /api/v1/company-parameters`
- 非结构化知识库：`GET/POST /api/v1/knowledge/chunks`

### 系统设置
- 团队权限：`GET/POST /api/v1/team-members`
- 模型引擎：
  - Provider 列表：`GET /api/v1/model-engines/providers`
  - 路由设置：`PUT /api/v1/model-engines/routing`
  - Provider 运行时配置：`GET/POST /api/v1/model-engines/provider-configs`
  - 删除 Provider 覆盖：`DELETE /api/v1/model-engines/provider-configs/{provider_name}`
- Prompt 管理：
  - 新增版本：`POST /api/v1/prompts`
  - 列表：`GET /api/v1/prompts`
  - 激活版本：`POST /api/v1/prompts/{prompt_id}/activate`
  - 运行记录：`GET /api/v1/prompt-runs`
- Skill 配置：
  - 发现本机技能：`GET /api/v1/skills/discovered`
  - 启停配置：`POST /api/v1/skills/config`
  - 配置列表：`GET /api/v1/skills/config`

## 说明
- 文档解析当前支持 `txt/pdf/docx/pptx/xlsx` 的文本提取。
- 新增 OCR 步骤：`POST /api/v1/bids/{bid_id}/ocr`，可选择 Provider/Model，解析阶段优先使用 OCR 结果。
- OCR 历史可查看：`GET /api/v1/bids/{bid_id}/ocr-runs`。
- 若要对扫描 PDF 做视觉 OCR，建议安装 `pymupdf`（用于 PDF 转图像）。
- 模型引擎采用 OpenAI-Compatible 协议抽象，可扩展更多平台。
