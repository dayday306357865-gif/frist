from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile


def _read_txt(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def _read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    reader = PdfReader(str(path))
    texts: list[str] = []
    for page in reader.pages:
        texts.append(page.extract_text() or "")
    return "\n".join(texts)


def _read_docx(path: Path) -> str:
    try:
        from docx import Document
    except ImportError:
        return _read_office_xml(path, prefixes=("word/",))
    doc = Document(str(path))
    return "\n".join([p.text for p in doc.paragraphs])


def _read_office_xml(path: Path, prefixes: tuple[str, ...]) -> str:
    texts: list[str] = []
    try:
        with ZipFile(path) as zf:
            for name in zf.namelist():
                if not name.endswith(".xml"):
                    continue
                if not any(name.startswith(pfx) for pfx in prefixes):
                    continue
                raw = zf.read(name)
                try:
                    root = ElementTree.fromstring(raw)
                except Exception:
                    continue
                for node in root.iter():
                    if node.text and node.text.strip():
                        texts.append(node.text.strip())
    except Exception:
        return ""
    return "\n".join(texts)


def extract_document_text(file_path: str) -> str:
    path = Path(file_path)
    if not path.exists():
        return ""
    if path.is_dir():
        parts: list[str] = []
        for child in sorted(path.rglob("*")):
            if not child.is_file():
                continue
            if child.suffix.lower() not in {".txt", ".md", ".csv", ".json", ".pdf", ".docx", ".pptx", ".xlsx"}:
                continue
            text = extract_document_text(str(child))
            if text.strip():
                parts.append(f"# file: {child.name}\n{text}")
        return "\n\n".join(parts)

    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".csv", ".json"}:
        return _read_txt(path)
    if suffix == ".pdf":
        return _read_pdf(path)
    if suffix == ".docx":
        return _read_docx(path)
    if suffix == ".pptx":
        return _read_office_xml(path, prefixes=("ppt/slides/",))
    if suffix == ".xlsx":
        return _read_office_xml(path, prefixes=("xl/worksheets/", "xl/sharedStrings.xml"))
    return path.name
