# API 契约（MVP v1）

## 1. 招标与文档

### POST `/api/v1/bids`
- 说明：创建招标任务并上传文件
- 入参：`multipart/form-data`
  - `project_name` string
  - `tender_file` file
  - `customer_name` string
- 出参：
```json
{
  "bid_id": "bid_001",
  "status": "uploaded"
}
```

### POST `/api/v1/bids/{bid_id}/parse`
- 说明：触发文档解析
- 出参：
```json
{
  "bid_id": "bid_001",
  "status": "parsed",
  "extracted_fields": {
    "budget": "5000000",
    "delivery_period": "6 months",
    "required_qualifications": ["ISO27001"]
  }
}
```

## 2. 招标 Agent

### POST `/api/v1/bids/{bid_id}/analyze`
- 说明：执行 NL2SQL + RAG + 报价建议
- 出参：
```json
{
  "bid_id": "bid_001",
  "pricing_plan": {
    "suggested_quote": 4680000,
    "gross_margin": 0.31
  },
  "bidding_strategy": [
    "首轮保守报价，二轮让利 2%-3%",
    "突出交付保障与本地案例"
  ],
  "evidence_refs": ["doc_chunk_19", "contract_2024_07"]
}
```

## 3. 合同生成 Agent

### POST `/api/v1/contracts/generate`
- 说明：根据招标信息和模板生成合同草案
- 入参：
```json
{
  "bid_id": "bid_001",
  "template_id": "tpl_sales_v3",
  "special_requirements": ["验收需第三方测评报告"]
}
```
- 出参：
```json
{
  "contract_id": "ct_001",
  "version": 1,
  "status": "draft_ready"
}
```

## 4. 合同审核 Agent

### POST `/api/v1/contracts/{contract_id}/audit`
- 说明：执行合规审查与风险评分
- 出参：
```json
{
  "contract_id": "ct_001",
  "risk_score": 72,
  "risk_level": "medium",
  "findings": [
    {
      "type": "payment_term",
      "severity": "high",
      "message": "付款节点缺少验收前预付款定义"
    }
  ],
  "compliance_status": "needs_revision"
}
```

## 5. 任务状态

### GET `/api/v1/tasks/{task_id}`
- 说明：查询任务状态机
- 状态：`uploaded | parsed | analyzing | draft_ready | auditing | approved | rejected`
