from __future__ import annotations

import re


def parse_tender_text(raw_text: str) -> dict:
    budget_match = re.search(r"(\d{4,})", raw_text or "")
    budget = budget_match.group(1) if budget_match else "5000000"
    period_match = re.search(r"(\d+)\s*(month|months|个月|月)", raw_text or "", re.IGNORECASE)
    if period_match:
        delivery_period = f"{period_match.group(1)} months"
    else:
        delivery_period = "6 months"

    return {
        "budget": budget,
        "delivery_period": delivery_period,
        "required_qualifications": ["ISO27001"],
        "notes": "Document text extracted and parsed. Plug OCR/layout extraction for scanned files.",
    }
