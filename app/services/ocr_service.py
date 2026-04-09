from __future__ import annotations

from pathlib import Path
from typing import Any

from app.services.document_parser import extract_document_text
from app.services.model_engine_router import get_provider


def _image_candidates(path: Path, max_pages: int = 3) -> tuple[list[tuple[bytes, str]], list[str]]:
    warnings: list[str] = []
    suffix = path.suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        mime = "image/png" if suffix == ".png" else "image/jpeg"
        return [(path.read_bytes(), mime)], warnings

    if suffix == ".pdf":
        try:
            import fitz  # type: ignore
        except Exception:
            warnings.append("PyMuPDF 未安装，无法把 PDF 页面转图像。可安装 pymupdf 后启用视觉 OCR。")
            return [], warnings
        try:
            images: list[tuple[bytes, str]] = []
            doc = fitz.open(str(path))
            for i, page in enumerate(doc):
                if i >= max_pages:
                    break
                pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), alpha=False)
                images.append((pix.tobytes("png"), "image/png"))
            return images, warnings
        except Exception as e:
            warnings.append(f"PDF 转图像失败: {e}")
            return [], warnings

    warnings.append("当前文件类型未转图像处理，将回退到本地文本提取。")
    return [], warnings


def recognize_document(
    file_path: str,
    provider_name: str,
    model_name: str,
    provider_overrides: dict[str, dict[str, Any]] | None = None,
    force_model: bool = False,
    max_pages: int = 3,
) -> dict[str, Any]:
    path = Path(file_path)
    local_text = extract_document_text(file_path)
    metadata: dict[str, Any] = {"file": str(path), "warnings": []}

    # If local parser already has reliable text, use it unless user forces model OCR.
    if local_text.strip() and not force_model:
        metadata["mode"] = "local-parser"
        return {
            "provider": "local",
            "model": "local-parser",
            "engine_type": "local_parser",
            "recognized_text": local_text,
            "metadata": metadata,
        }

    provider = get_provider(provider_name, provider_overrides)
    if provider is None or not provider.enabled:
        metadata["warnings"].append("视觉模型 provider 不可用，已回退到本地文本提取。")
        return {
            "provider": "local",
            "model": "local-parser",
            "engine_type": "local_parser",
            "recognized_text": local_text,
            "metadata": metadata,
        }

    final_model = model_name or provider.cfg.vision_default
    images, warns = _image_candidates(path, max_pages=max_pages)
    metadata["warnings"].extend(warns)
    if not images:
        return {
            "provider": "local",
            "model": "local-parser",
            "engine_type": "local_parser",
            "recognized_text": local_text,
            "metadata": metadata,
        }

    pages_text: list[str] = []
    for image_bytes, mime in images:
        try:
            content = provider.ocr_image(
                model=final_model,
                image_bytes=image_bytes,
                mime_type=mime,
                prompt="请提取图片中的全部文字，并保留原有段落结构。",
            )
            pages_text.append(content.strip())
        except Exception as e:
            metadata["warnings"].append(f"视觉 OCR 调用失败: {e}")

    recognized = "\n\n".join([x for x in pages_text if x]).strip()
    if not recognized:
        recognized = local_text
        metadata["warnings"].append("视觉 OCR 结果为空，已回退到本地文本提取。")

    metadata["mode"] = "vision-ocr"
    metadata["pages"] = len(images)
    return {
        "provider": provider_name,
        "model": final_model,
        "engine_type": "vision_ocr",
        "recognized_text": recognized,
        "metadata": metadata,
    }
