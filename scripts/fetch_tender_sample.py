from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

URL = "https://max.book118.com/html/2024/0323/7140200065006055.shtm"


def fetch_html(url: str) -> str:
    req = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(req, timeout=20) as resp:
        raw = resp.read()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("gb18030", errors="ignore")


def extract_meta(html: str) -> dict:
    title_match = re.search(r"<title>(.*?)</title>", html, re.I | re.S)
    desc_match = re.search(r'<meta name="description" content="(.*?)"', html, re.I | re.S)
    return {
        "source_url": URL,
        "title": (title_match.group(1) if title_match else "").strip(),
        "description": (desc_match.group(1) if desc_match else "").strip(),
    }


def main() -> None:
    html = fetch_html(URL)
    meta = extract_meta(html)
    out_dir = Path("data")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "book118_tender_sample.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("saved:", out_dir / "book118_tender_sample.json")


if __name__ == "__main__":
    main()
