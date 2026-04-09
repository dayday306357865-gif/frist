from __future__ import annotations

import json
from pathlib import Path
from urllib.request import Request, urlopen

API_BASE = "http://127.0.0.1:8000"


def post_json(path: str, data: dict) -> dict:
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = Request(
        f"{API_BASE}{path}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    sample_path = Path("data/book118_tender_sample.json")
    if not sample_path.exists():
        raise FileNotFoundError("run scripts/fetch_tender_sample.py first")
    sample = json.loads(sample_path.read_text(encoding="utf-8"))

    post_json(
        "/api/v1/company-parameters",
        {
            "domain": "presales",
            "param_key": "discount_rate",
            "param_value": "0.064",
            "source": "seed_book118",
        },
    )
    post_json(
        "/api/v1/company-parameters",
        {
            "domain": "presales",
            "param_key": "gross_margin_floor",
            "param_value": "0.30",
            "source": "seed_book118",
        },
    )
    out = post_json(
        "/api/v1/knowledge/chunks",
        {
            "source_type": "tender",
            "source_id": "book118_7140200065006055",
            "chunk_text": f"{sample.get('title', '')}\n{sample.get('description', '')}",
            "metadata": {"url": sample.get("source_url", "")},
        },
    )
    print("seeded:", out)


if __name__ == "__main__":
    main()
