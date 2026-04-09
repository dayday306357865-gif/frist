from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import CompanyParameter


def _parse_param_keys(query_text: str) -> list[str]:
    candidates = ["discount_rate", "delivery_capacity", "gross_margin_floor", "deployment_type", "sla_level"]
    lower_query = query_text.lower()
    keys = [key for key in candidates if key in lower_query]
    return keys or ["gross_margin_floor", "discount_rate", "delivery_capacity"]


def query_company_parameters(db: Session, query_text: str, domain: str = "presales") -> dict:
    keys = _parse_param_keys(query_text)
    rows = (
        db.query(CompanyParameter)
        .filter(CompanyParameter.domain == domain, CompanyParameter.param_key.in_(keys))
        .all()
    )
    result = {row.param_key: row.param_value for row in rows}
    return {
        "domain": domain,
        "query_text": query_text,
        "selected_keys": keys,
        "values": result,
    }
