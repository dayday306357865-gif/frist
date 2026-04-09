from __future__ import annotations


def generate_contract_draft(bid_id: str, template_id: str, special_requirements: list[str]) -> str:
    requirements = "\n".join([f"- {item}" for item in special_requirements]) or "- 无"
    return (
        f"# 合同草案\n\n"
        f"- 招标任务: {bid_id}\n"
        f"- 模板: {template_id}\n\n"
        f"## 特殊要求\n{requirements}\n\n"
        f"## 条款占位\n"
        f"1. 项目范围：{{{{TO_CONFIRM}}}}\n"
        f"2. 付款节点：{{{{TO_CONFIRM}}}}\n"
        f"3. 交付验收：{{{{TO_CONFIRM}}}}\n"
    )
