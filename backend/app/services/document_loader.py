from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image, ImageOps, ImageSequence

from app.core.config import settings

SUPPORTED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
SUPPORTED_PDF_EXTS = {".pdf"}
SUPPORTED_WORD_EXTS = {".docx", ".doc"}
SUPPORTED_EXTS = SUPPORTED_IMAGE_EXTS | SUPPORTED_PDF_EXTS | SUPPORTED_WORD_EXTS


@dataclass
class ExtractedPage:
    page_index: int
    original_image_path: str
    width: int
    height: int
    hint_quality: str  # "electronic" | "unknown"


def _convert_word_to_pdf(word_path: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise RuntimeError("未检测到 LibreOffice，无法转换 Word 文档")
    cmd = [
        soffice,
        "--headless",
        "--nologo",
        "--nofirststartwizard",
        "--convert-to",
        "pdf",
        "--outdir",
        str(out_dir),
        str(word_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0:
        raise RuntimeError(f"Word 转换 PDF 失败: {proc.stderr.strip() or proc.stdout.strip()}")
    pdf_path = out_dir / f"{word_path.stem}.pdf"
    if not pdf_path.exists():
        pdfs = list(out_dir.glob("*.pdf"))
        if not pdfs:
            raise RuntimeError("Word 转换未生成 PDF 文件")
        pdf_path = pdfs[0]
    return pdf_path


def _extract_pdf_pages(pdf_path: Path, pages_dir: Path, dpi: int, max_pages: int) -> list[ExtractedPage]:
    pages_dir.mkdir(parents=True, exist_ok=True)
    extracted: list[ExtractedPage] = []
    scale = dpi / 72.0
    matrix = fitz.Matrix(scale, scale)

    with fitz.open(str(pdf_path)) as doc:
        page_total = min(len(doc), max_pages)
        for idx in range(page_total):
            page = doc.load_page(idx)
            # Electronic PDFs contain native text spans and vector instructions
            text_len = len(page.get_text("text").strip())
            img_list = page.get_images(full=False)
            hint_quality = "electronic" if (text_len >= 40 and len(img_list) <= 3) else "unknown"

            pix = page.get_pixmap(matrix=matrix, alpha=False)
            out_path = pages_dir / f"page_{idx:04d}_orig.png"
            pix.save(str(out_path))
            extracted.append(
                ExtractedPage(
                    page_index=idx,
                    original_image_path=str(out_path),
                    width=pix.width,
                    height=pix.height,
                    hint_quality=hint_quality,
                )
            )
    return extracted


def _extract_image_pages(image_path: Path, pages_dir: Path, max_pages: int) -> list[ExtractedPage]:
    pages_dir.mkdir(parents=True, exist_ok=True)
    extracted: list[ExtractedPage] = []
    with Image.open(image_path) as im:
        for idx, frame in enumerate(ImageSequence.Iterator(im)):
            if idx >= max_pages:
                break
            rgb = ImageOps.exif_transpose(frame).convert("RGB")
            # Upscale tiny images gently for readability, cap ultra-huge photos
            w, h = rgb.size
            max_side = max(w, h)
            if max_side > 3600:
                ratio = 3600.0 / max_side
                rgb = rgb.resize((int(w * ratio), int(h * ratio)), Image.Resampling.LANCZOS)
            out_path = pages_dir / f"page_{idx:04d}_orig.png"
            rgb.save(str(out_path), format="PNG")
            extracted.append(
                ExtractedPage(
                    page_index=idx,
                    original_image_path=str(out_path),
                    width=rgb.width,
                    height=rgb.height,
                    hint_quality="unknown",
                )
            )
    return extracted


def extract_document_pages(source_path: str, work_dir: str, dpi: int | None = None) -> list[ExtractedPage]:
    """Convert any supported document (PDF, Image, Word) into ordered PNG page files."""
    src = Path(source_path)
    ext = src.suffix.lower()
    out_base = Path(work_dir)
    pages_dir = out_base / "pages"
    pages_dir.mkdir(parents=True, exist_ok=True)
    render_dpi = dpi or settings.pdf_render_dpi
    max_pages = settings.max_pages_per_doc

    if ext in SUPPORTED_PDF_EXTS:
        return _extract_pdf_pages(src, pages_dir, render_dpi, max_pages)
    if ext in SUPPORTED_IMAGE_EXTS:
        return _extract_image_pages(src, pages_dir, max_pages)
    if ext in SUPPORTED_WORD_EXTS:
        converted_pdf = _convert_word_to_pdf(src, out_base / "converted")
        pages = _extract_pdf_pages(converted_pdf, pages_dir, render_dpi, max_pages)
        for p in pages:
            p.hint_quality = "electronic"
        return pages
    raise ValueError(f"不支持的文件格式: {ext}")
