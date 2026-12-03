from __future__ import annotations

import base64
import html
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

try:
    import weasyprint

    HAS_WEASYPRINT = True
except Exception:
    HAS_WEASYPRINT = False

from app.core.database import db
from app.services.language_detector import get_language_meta

SERIF_FONT_STACK = (
    '"Noto Serif Khmer", "Noto Serif CJK SC", "Noto Serif", "Source Han Serif SC", '
    '"Songti SC", "STSong", "SimSun", Georgia, "Times New Roman", serif'
)

LABEL_ZH_MAP = {
    "doc_title": "主标题",
    "section_title": "章节标题",
    "text": "正文",
    "table": "表格",
    "formula": "公式",
    "figure": "图像",
    "chart": "图表",
    "seal": "印章",
    "header": "页眉",
    "footer": "页脚",
    "footnote": "脚注",
    "caption": "图题",
}


def _block_text(block: dict[str, Any]) -> str:
    edited = block.get("edited_content")
    return (edited if edited is not None else block.get("content", "")).strip()


def _format_lang_summary(doc: dict[str, Any]) -> str:
    langs = doc.get("languages") or []
    if not langs:
        return "未检出语种"
    parts = []
    for l in langs:
        pct = round(float(l.get("ratio", 0)) * 100, 1)
        native = l.get("native", "")
        name = l.get("name", l.get("code", ""))
        label = f"{name} ({native})" if native and native != name else name
        parts.append(f"{label} {pct}%")
    return " · ".join(parts)


def _strip_html_table_to_rows(raw_html: str) -> list[list[str]]:
    rows: list[list[str]] = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", raw_html, flags=re.IGNORECASE | re.DOTALL):
        cells = re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, flags=re.IGNORECASE | re.DOTALL)
        cleaned = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in cells]
        if cleaned:
            rows.append(cleaned)
    return rows


def _parse_markdown_table_to_rows(md: str) -> list[list[str]]:
    lines = [ln.strip() for ln in md.splitlines() if ln.strip()]
    rows: list[list[str]] = []
    for ln in lines:
        if "|" not in ln:
            continue
        if re.match(r"^\|?[\s\-:|]+\|?$", ln):
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if cells:
            rows.append(cells)
    return rows


def _set_docx_run_serif(run: Any, size_pt: int = 14, bold: bool = False, color: RGBColor | None = None) -> None:
    run.font.name = "Noto Serif"
    run.font.size = Pt(max(14, size_pt))
    run.bold = bold
    if color is not None:
        run.font.color.rgb = color
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), "Noto Serif")
    rfonts.set(qn("w:hAnsi"), "Noto Serif")
    rfonts.set(qn("w:eastAsia"), "Noto Serif CJK SC")
    rfonts.set(qn("w:cs"), "Noto Serif Khmer")


def _add_docx_table_from_rows(docx: DocxDocument, rows: list[list[str]]) -> None:
    if not rows:
        return
    col_count = max(len(r) for r in rows)
    table = docx.add_table(rows=len(rows), cols=col_count)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r_idx, row in enumerate(rows):
        for c_idx in range(col_count):
            val = row[c_idx] if c_idx < len(row) else ""
            cell = table.cell(r_idx, c_idx)
            p = cell.paragraphs[0]
            run = p.add_run(val)
            _set_docx_run_serif(run, size_pt=14, bold=(r_idx == 0))


def _block_zh(block: dict[str, Any]) -> str:
    return (block.get("translated_content") or "").strip()


def _normalize_sections(sections: list[str] | None) -> set[str]:
    if not sections:
        return {"ocr", "translation", "summary", "chat"}
    valid = {"ocr", "translation", "summary", "chat"}
    out = {s for s in sections if s in valid}
    return out or {"ocr"}


def _render_block_html(
    block: dict[str, Any], include_lang_tags: bool, layout: str, sec_set: set[str] | None = None
) -> str:
    secs = sec_set or {"ocr", "translation"}
    label = block.get("block_label", "text")
    orig = _block_text(block)
    zh = _block_zh(block)
    show_ocr = "ocr" in secs
    show_zh = "translation" in secs
    text = orig if show_ocr else (zh or orig)

    lang_badge = ""
    if include_lang_tags and block.get("language_name"):
        native = block.get("language_native") or ""
        lname = block["language_name"]
        tag = f"{lname} · {native}" if native and native != lname else lname
        lang_badge = f'<span class="lang-pill">{html.escape(tag)}</span>'

    zh_html = ""
    if show_ocr and show_zh and zh and zh != orig:
        zh_esc = html.escape(zh).replace("\n", "<br/>")
        zh_html = f'<div class="zh-sub"><strong>中文译文：</strong>{zh_esc}</div>'

    img_path_str = block.get("image_path") or ""
    if img_path_str and Path(img_path_str).exists():
        b64 = base64.b64encode(Path(img_path_str).read_bytes()).decode("ascii")
        cap_html = f'<figcaption class="block-meta">{html.escape(text)}</figcaption>' if text else ""
        return (
            f'<figure class="block block-figure">{lang_badge}'
            f'<img src="data:image/png;base64,{b64}" alt="{html.escape(LABEL_ZH_MAP.get(label, "图像"))}" '
            f'style="max-width:100%;height:auto;border-radius:8px;border:1px solid #e5e7eb;display:block;margin:8px 0;"/>'
            f'{cap_html}{zh_html}</figure>'
        )

    if label == "table" and ("<table" in text.lower() or "|" in text):
        if "<table" in text.lower():
            body = f'<div class="table-wrap">{text}</div>'
        else:
            rows = _parse_markdown_table_to_rows(text)
            if rows:
                trs = []
                for idx, r in enumerate(rows):
                    tag_c = "th" if idx == 0 else "td"
                    tds = "".join(f"<{tag_c}>{html.escape(c)}</{tag_c}>" for c in r)
                    trs.append(f"<tr>{tds}</tr>")
                body = f'<div class="table-wrap"><table>{"".join(trs)}</table></div>'
            else:
                body = f"<p>{html.escape(text)}</p>"
        return f'<div class="block block-table">{lang_badge}{body}{zh_html}</div>'

    escaped = html.escape(text).replace("\n", "<br/>")
    if label == "doc_title":
        return f'<h1 class="doc-h1">{escaped}{lang_badge}</h1>{zh_html}'
    if label == "section_title":
        return f'<h2 class="doc-h2">{escaped}{lang_badge}</h2>{zh_html}'
    if label == "formula":
        return f'<div class="block block-formula">{lang_badge}<div class="formula-box">{escaped}</div>{zh_html}</div>'
    if label == "seal":
        return f'<div class="block block-seal">{lang_badge}<span class="seal-stamp">{escaped}</span>{zh_html}</div>'
    if label in ("header", "footer", "footnote", "caption"):
        return f'<div class="block block-meta">{lang_badge}<span>{escaped}</span>{zh_html}</div>'

    cls = "block block-text-original" if layout == "original" else "block block-text-reading"
    return f'<div class="{cls}">{lang_badge}<p>{escaped}</p>{zh_html}</div>'


def build_html_export(
    doc: dict[str, Any],
    pages: list[dict[str, Any]],
    layout: str = "reading",
    include_language_tags: bool = True,
    include_original_images: bool = True,
    for_pdf: bool = False,
    sections_filter: list[str] | None = None,
    summaries: list[dict[str, Any]] | None = None,
    chats: list[dict[str, Any]] | None = None,
) -> str:
    sec_set = _normalize_sections(sections_filter)
    title = html.escape(doc["filename"])
    lang_summary = html.escape(_format_lang_summary(doc))
    layout_title = "对照原稿排版" if layout == "original" else "阅读习惯排版"

    css = f"""
    @page {{
      size: {"A4 landscape" if (layout == "original" and include_original_images) else "A4 portrait"};
      margin: 18mm 16mm;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: {SERIF_FONT_STACK};
      font-size: 14pt;
      line-height: {"1.6" if layout == "original" else "1.85"};
      color: #1c1917;
      background: {"#ffffff" if for_pdf else "#faf8f3"};
      margin: 0;
      padding: {"0" if for_pdf else "28px"};
    }}
    .container {{
      max-width: {"100%" if for_pdf else "1180px"};
      margin: 0 auto;
      background: #ffffff;
      padding: {"0" if for_pdf else "32px 36px"};
      border: {"none" if for_pdf else "1px solid #ddd6c8"};
    }}
    .doc-banner {{
      border-bottom: 2px solid #1e3a5f;
      padding-bottom: 14px;
      margin-bottom: 24px;
    }}
    .doc-banner h1 {{
      font-size: 22pt;
      margin: 0 0 10px 0;
      color: #1e3a5f;
    }}
    .doc-meta-row {{
      font-size: 14pt;
      color: #44403c;
      display: flex;
      flex-wrap: wrap;
      gap: 16px;
    }}
    .lang-summary-badge {{
      display: inline-block;
      background: #eff6ff;
      color: #1e3a5f;
      border: 1px solid #bfdbfe;
      padding: 4px 12px;
      font-size: 14pt;
    }}
    .doc-h1 {{ font-size: 20pt; color: #111827; margin: 18px 0 12px 0; font-weight: 700; }}
    .doc-h2 {{ font-size: 17pt; color: #1e3a5f; margin: 16px 0 10px 0; font-weight: 700; }}
    p {{ margin: 0 0 12px 0; text-align: {"left" if layout == "original" else "justify"}; }}
    .lang-pill {{
      display: inline-block;
      font-size: 14pt;
      background: #f5f0e6;
      color: #7c2d12;
      border: 1px solid #d6cbb8;
      padding: 2px 8px;
      margin-right: 8px;
      margin-bottom: 4px;
      vertical-align: middle;
    }}
    .page-sheet {{
      page-break-after: always;
      margin-bottom: 32px;
      border: 1px solid #ddd6c8;
      padding: 18px;
      background: #fff;
    }}
    .page-sheet:last-child {{ page-break-after: auto; }}
    .page-title {{
      font-size: 16pt;
      font-weight: 700;
      color: #1e3a5f;
      border-bottom: 1px solid #e7e1d5;
      padding-bottom: 8px;
      margin: 0 0 14px 0;
    }}
    .orig-grid {{
      display: flex;
      gap: 18px;
      align-items: flex-start;
    }}
    .orig-img-col {{
      flex: 0 0 44%;
      border: 1px solid #e5e0d5;
      padding: 8px;
      background: #faf8f3;
    }}
    .orig-img-col img {{
      width: 100%;
      height: auto;
      display: block;
    }}
    .orig-text-col {{
      flex: 1 1 56%;
    }}
    .spatial-block {{
      border-left: 3px solid #1e3a5f;
      padding: 8px 12px;
      margin-bottom: 12px;
      background: #fdfcf9;
    }}
    .block-table table {{
      width: 100%;
      border-collapse: collapse;
      margin: 12px 0;
      font-size: 14pt;
    }}
    .block-table th, .block-table td {{
      border: 1px solid #a8a29e;
      padding: 8px 10px;
      text-align: left;
    }}
    .block-table th {{ background: #f3efe6; font-weight: 700; }}
    .formula-box {{
      background: #f8f6f0;
      border: 1px solid #d6cbb8;
      padding: 10px 14px;
      margin: 10px 0;
    }}
    .seal-stamp {{
      display: inline-block;
      border: 2px solid #9a3412;
      color: #9a3412;
      padding: 4px 12px;
      font-weight: 700;
    }}
    .block-meta {{
      color: #57534e;
      border-top: 1px dashed #d6cbb8;
      padding-top: 6px;
      margin-top: 8px;
    }}
    .zh-sub {{
      margin-top: 6px;
      padding: 8px 12px;
      border-left: 3px solid #3151d8;
      background: #f6f8fc;
      color: #2c3545;
    }}
    .extra-section {{
      margin-top: 28px;
      padding-top: 20px;
      border-top: 2px solid #e5e7eb;
    }}
    .extra-card {{
      padding: 12px 16px;
      margin-bottom: 12px;
      background: #f9fafc;
      border: 1px solid #e4e8f0;
      border-radius: 8px;
    }}
    """

    sections: list[str] = []
    if "ocr" in sec_set or "translation" in sec_set:
        if layout == "original":
            for page in pages:
                page_num = page["page_index"] + 1
                blocks_html = []
                for blk in page.get("blocks", []):
                    lbl = LABEL_ZH_MAP.get(blk.get("block_label", "text"), blk.get("block_label", "正文"))
                    inner = _render_block_html(blk, include_language_tags, layout="original", sec_set=sec_set)
                    blocks_html.append(
                        f'<div class="spatial-block"><div style="color:#1e3a5f;font-weight:700;margin-bottom:4px;">'
                        f'[{blk["block_order"] + 1}] {html.escape(lbl)}</div>{inner}</div>'
                    )
                img_col = ""
                if include_original_images and Path(page["original_image_path"]).exists():
                    b64 = base64.b64encode(Path(page["original_image_path"]).read_bytes()).decode("ascii")
                    img_col = (
                        f'<div class="orig-img-col">'
                        f'<img src="data:image/png;base64,{b64}" alt="第 {page_num} 页原图"/>'
                        f"</div>"
                    )
                sections.append(
                    f'<section class="page-sheet">'
                    f'<h2 class="page-title">第 {page_num} 页 · 对照原稿</h2>'
                    f'<div class="orig-grid">{img_col}'
                    f'<div class="orig-text-col">{"".join(blocks_html)}</div>'
                    f"</div></section>"
                )
        else:
            body_parts: list[str] = []
            for page in pages:
                for blk in page.get("blocks", []):
                    if blk.get("block_label") in ("header", "footer"):
                        continue
                    body_parts.append(_render_block_html(blk, include_language_tags, layout="reading", sec_set=sec_set))
            sections.append(f'<article class="reading-article">{"".join(body_parts)}</article>')

    if "summary" in sec_set and summaries:
        sum_cards = "".join(
            f'<div class="extra-card"><h3>{html.escape(s["title"])}</h3>'
            f'<p>{html.escape(s["content"]).replace(chr(10), "<br/>")}</p></div>'
            for s in summaries
        )
        sections.append(f'<section class="extra-section"><h2 class="page-title">AI 总结摘要</h2>{sum_cards}</section>')

    if "chat" in sec_set and chats:
        chat_cards = []
        for m in chats:
            role_lbl = "提问" if m.get("role") == "user" else "智能回答"
            cites = m.get("citations") or []
            cite_str = (
                " · 引用：" + "，".join(f"第 {c.get('page_number', 1)} 页" for c in cites)
                if cites
                else ""
            )
            chat_cards.append(
                f'<div class="extra-card"><strong>{role_lbl}{html.escape(cite_str)}</strong>'
                f'<p>{html.escape(m.get("content", "")).replace(chr(10), "<br/>")}</p></div>'
            )
        sections.append(f'<section class="extra-section"><h2 class="page-title">智能问答记录</h2>{"".join(chat_cards)}</section>')

    lang_banner = (
        f'<div class="lang-summary-badge">识别语种：{lang_summary}</div>'
        if include_language_tags
        else ""
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"/>
  <title>{title} - {layout_title}</title>
  <style>{css}</style>
</head>
<body>
  <div class="container">
    <header class="doc-banner">
      <h1>{title}</h1>
      <div class="doc-meta-row">
        <span>排版模式：{layout_title}</span>
        <span>总页数：{len(pages)} 页</span>
        {lang_banner}
      </div>
    </header>
    {"".join(sections)}
  </div>
</body>
</html>"""


def build_docx_export(
    doc: dict[str, Any],
    pages: list[dict[str, Any]],
    layout: str = "reading",
    include_language_tags: bool = True,
    include_original_images: bool = True,
    sections_filter: list[str] | None = None,
    summaries: list[dict[str, Any]] | None = None,
    chats: list[dict[str, Any]] | None = None,
) -> bytes:
    sec_set = _normalize_sections(sections_filter)
    docx = DocxDocument()
    normal_style = docx.styles["Normal"]
    normal_style.font.name = "Noto Serif"
    normal_style.font.size = Pt(14)

    # Document Header Title
    h = docx.add_paragraph()
    h.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = h.add_run(doc["filename"])
    _set_docx_run_serif(r, size_pt=20, bold=True, color=RGBColor(0x1E, 0x3A, 0x5F))

    meta_p = docx.add_paragraph()
    layout_label = "对照原稿排版" if layout == "original" else "阅读习惯排版"
    meta_text = f"排版模式：{layout_label}    总页数：{len(pages)} 页"
    if include_language_tags:
        meta_text += f"\n识别语种：{_format_lang_summary(doc)}"
    r_meta = meta_p.add_run(meta_text)
    _set_docx_run_serif(r_meta, size_pt=14, color=RGBColor(0x44, 0x40, 0x3C))

    if "ocr" in sec_set or "translation" in sec_set:
        if layout == "original":
            for p_idx, page in enumerate(pages):
                if p_idx > 0:
                    docx.add_page_break()
                p_head = docx.add_paragraph()
                r_ph = p_head.add_run(f"第 {page['page_index'] + 1} 页 · 原稿对照")
                _set_docx_run_serif(r_ph, size_pt=16, bold=True, color=RGBColor(0x1E, 0x3A, 0x5F))

                if include_original_images and Path(page["original_image_path"]).exists():
                    tbl = docx.add_table(rows=1, cols=2)
                    tbl.style = "Table Grid"
                    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                    left_cell = tbl.cell(0, 0)
                    right_cell = tbl.cell(0, 1)
                    lp = left_cell.paragraphs[0]
                    lp.add_run().add_picture(page["original_image_path"], width=Inches(2.8))

                    first = True
                    for blk in page.get("blocks", []):
                        rp = right_cell.paragraphs[0] if first else right_cell.add_paragraph()
                        first = False
                        lbl = LABEL_ZH_MAP.get(blk.get("block_label", "text"), "正文")
                        prefix = f"[{blk['block_order'] + 1}·{lbl}]"
                        if include_language_tags and blk.get("language_name"):
                            prefix += f" ({blk['language_name']})"
                        r_lbl = rp.add_run(prefix + " ")
                        _set_docx_run_serif(r_lbl, size_pt=14, bold=True, color=RGBColor(0x9A, 0x34, 0x12))
                        img_p = blk.get("image_path") or ""
                        if img_p and Path(img_p).exists():
                            right_cell.add_paragraph().add_run().add_picture(img_p, width=Inches(2.4))
                        orig = _block_text(blk)
                        zh = _block_zh(blk)
                        main_txt = orig if "ocr" in sec_set else (zh or orig)
                        if main_txt:
                            r_txt = rp.add_run(main_txt)
                            _set_docx_run_serif(r_txt, size_pt=14)
                        if "ocr" in sec_set and "translation" in sec_set and zh and zh != orig:
                            zp = right_cell.add_paragraph()
                            rz = zp.add_run(f"【译】{zh}")
                            _set_docx_run_serif(rz, size_pt=14, color=RGBColor(0x31, 0x51, 0xD8))
                else:
                    for blk in page.get("blocks", []):
                        _append_docx_block(docx, blk, include_language_tags, reading_mode=False, sec_set=sec_set)
        else:
            for page in pages:
                for blk in page.get("blocks", []):
                    if blk.get("block_label") in ("header", "footer"):
                        continue
                    _append_docx_block(docx, blk, include_language_tags, reading_mode=True, sec_set=sec_set)

    if "summary" in sec_set and summaries:
        docx.add_page_break()
        sh = docx.add_paragraph()
        _set_docx_run_serif(sh.add_run("AI 总结摘要"), size_pt=18, bold=True, color=RGBColor(0x1E, 0x3A, 0x5F))
        for s in summaries:
            sp_t = docx.add_paragraph()
            _set_docx_run_serif(sp_t.add_run(s["title"]), size_pt=15, bold=True)
            sp_c = docx.add_paragraph()
            _set_docx_run_serif(sp_c.add_run(s["content"]), size_pt=14)

    if "chat" in sec_set and chats:
        docx.add_page_break()
        ch = docx.add_paragraph()
        _set_docx_run_serif(ch.add_run("智能问答记录"), size_pt=18, bold=True, color=RGBColor(0x1E, 0x3A, 0x5F))
        for m in chats:
            role_lbl = "【提问】" if m.get("role") == "user" else "【回答】"
            cites = m.get("citations") or []
            cite_str = "（依据：" + "、".join(f"第{c.get('page_number', 1)}页" for c in cites) + "）" if cites else ""
            cp = docx.add_paragraph()
            _set_docx_run_serif(cp.add_run(f"{role_lbl}{cite_str} "), size_pt=14, bold=True, color=RGBColor(0x31, 0x51, 0xD8))
            _set_docx_run_serif(cp.add_run(m.get("content", "")), size_pt=14)

    buf = io.BytesIO()
    docx.save(buf)
    return buf.getvalue()


def _append_docx_block(
    docx: DocxDocument,
    blk: dict[str, Any],
    include_language_tags: bool,
    reading_mode: bool,
    sec_set: set[str] | None = None,
) -> None:
    secs = sec_set or {"ocr", "translation"}
    label = blk.get("block_label", "text")
    orig = _block_text(blk)
    zh = _block_zh(blk)
    text = orig if "ocr" in secs else (zh or orig)
    img_path_str = blk.get("image_path") or ""
    has_img = bool(img_path_str and Path(img_path_str).exists())
    if not text and not has_img:
        return

    if has_img:
        img_p = docx.add_paragraph()
        img_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        img_p.add_run().add_picture(img_path_str, width=Inches(4.2))
        if not text:
            if "ocr" in secs and "translation" in secs and zh and zh != orig:
                zp = docx.add_paragraph()
                _set_docx_run_serif(zp.add_run(f"【中文译文】{zh}"), size_pt=14, color=RGBColor(0x31, 0x51, 0xD8))
            return

    if label == "table":
        rows = _strip_html_table_to_rows(text) if "<table" in text.lower() else _parse_markdown_table_to_rows(text)
        if rows:
            _add_docx_table_from_rows(docx, rows)
            if "ocr" in secs and "translation" in secs and zh and zh != orig:
                zp = docx.add_paragraph()
                _set_docx_run_serif(zp.add_run(f"【中文译文】{zh}"), size_pt=14, color=RGBColor(0x31, 0x51, 0xD8))
            return

    p = docx.add_paragraph()
    p.paragraph_format.line_spacing = 1.65 if reading_mode else 1.4
    p.paragraph_format.space_after = Pt(8 if reading_mode else 4)

    if include_language_tags and blk.get("language_name"):
        tag_run = p.add_run(f"[{blk['language_name']}] ")
        _set_docx_run_serif(tag_run, size_pt=14, bold=True, color=RGBColor(0x9A, 0x34, 0x12))

    if label == "doc_title":
        run = p.add_run(text)
        _set_docx_run_serif(run, size_pt=20, bold=True, color=RGBColor(0x11, 0x18, 0x27))
    elif label == "section_title":
        run = p.add_run(text)
        _set_docx_run_serif(run, size_pt=17, bold=True, color=RGBColor(0x1E, 0x3A, 0x5F))
    elif label == "seal":
        run = p.add_run(f"【印章】{text}")
        _set_docx_run_serif(run, size_pt=14, bold=True, color=RGBColor(0x9A, 0x34, 0x12))
    else:
        run = p.add_run(text)
        _set_docx_run_serif(run, size_pt=14)

    if "ocr" in secs and "translation" in secs and zh and zh != orig:
        zp = docx.add_paragraph()
        zp.paragraph_format.space_after = Pt(6)
        _set_docx_run_serif(zp.add_run(f"中文译文：{zh}"), size_pt=14, color=RGBColor(0x31, 0x51, 0xD8))


def build_pdf_export(
    doc: dict[str, Any],
    pages: list[dict[str, Any]],
    layout: str = "reading",
    include_language_tags: bool = True,
    include_original_images: bool = True,
    sections_filter: list[str] | None = None,
    summaries: list[dict[str, Any]] | None = None,
    chats: list[dict[str, Any]] | None = None,
) -> bytes:
    if not HAS_WEASYPRINT:
        raise RuntimeError("服务器未安装 WeasyPrint，暂无法导出 PDF")
    html_str = build_html_export(
        doc=doc,
        pages=pages,
        layout=layout,
        include_language_tags=include_language_tags,
        include_original_images=include_original_images,
        for_pdf=True,
        sections_filter=sections_filter,
        summaries=summaries,
        chats=chats,
    )
    return weasyprint.HTML(string=html_str).write_pdf()


def build_markdown_export(
    doc: dict[str, Any],
    pages: list[dict[str, Any]],
    layout: str = "reading",
    include_language_tags: bool = True,
    sections_filter: list[str] | None = None,
    summaries: list[dict[str, Any]] | None = None,
    chats: list[dict[str, Any]] | None = None,
) -> bytes:
    sec_set = _normalize_sections(sections_filter)
    lines: list[str] = [f"# {doc['filename']}", ""]
    lines.append(f"- 排版模式：{'对照原稿排版' if layout == 'original' else '阅读习惯排版'}")
    lines.append(f"- 总页数：{len(pages)}")
    if include_language_tags:
        lines.append(f"- 识别语种：{_format_lang_summary(doc)}")
    lines.append("")

    if "ocr" in sec_set or "translation" in sec_set:
        if layout == "original":
            for page in pages:
                lines.append("---")
                lines.append(f"## 第 {page['page_index'] + 1} 页")
                lines.append("")
                for blk in page.get("blocks", []):
                    lbl = LABEL_ZH_MAP.get(blk.get("block_label", "text"), "正文")
                    lang_str = f" · {blk['language_name']}" if (include_language_tags and blk.get("language_name")) else ""
                    lines.append(f"**[{blk['block_order'] + 1}] {lbl}{lang_str}** `bbox={blk['bbox']}`")
                    lines.append("")
                    orig = _block_text(blk)
                    zh = _block_zh(blk)
                    txt = orig if "ocr" in sec_set else (zh or orig)
                    lines.append(txt)
                    if "ocr" in sec_set and "translation" in sec_set and zh and zh != orig:
                        lines.append(f"> **中文译文**：{zh}")
                    lines.append("")
        else:
            for page in pages:
                for blk in page.get("blocks", []):
                    label = blk.get("block_label", "text")
                    if label in ("header", "footer"):
                        continue
                    orig = _block_text(blk)
                    zh = _block_zh(blk)
                    txt = orig if "ocr" in sec_set else (zh or orig)
                    if not txt:
                        continue
                    lang_prefix = f"[{blk['language_name']}] " if (include_language_tags and blk.get("language_name")) else ""
                    if label == "doc_title":
                        lines.append(f"# {lang_prefix}{txt}")
                    elif label == "section_title":
                        lines.append(f"## {lang_prefix}{txt}")
                    elif label == "formula":
                        lines.append(f"$$\n{txt}\n$$")
                    else:
                        lines.append(f"{lang_prefix}{txt}")
                    if "ocr" in sec_set and "translation" in sec_set and zh and zh != orig:
                        lines.append(f"> **中文译文**：{zh}")
                    lines.append("")

    if "summary" in sec_set and summaries:
        lines.extend(["---", "## AI 总结摘要", ""])
        for s in summaries:
            lines.extend([f"### {s['title']}", "", s["content"], ""])

    if "chat" in sec_set and chats:
        lines.extend(["---", "## 智能问答记录", ""])
        for m in chats:
            role_lbl = "提问" if m.get("role") == "user" else "智能回答"
            cites = m.get("citations") or []
            cite_str = "（" + "、".join(f"第{c.get('page_number', 1)}页" for c in cites) + "）" if cites else ""
            lines.extend([f"**{role_lbl}{cite_str}**：{m.get('content', '')}", ""])

    return "\n".join(lines).encode("utf-8")


def build_txt_export(
    doc: dict[str, Any],
    pages: list[dict[str, Any]],
    layout: str = "reading",
    include_language_tags: bool = True,
    sections_filter: list[str] | None = None,
    summaries: list[dict[str, Any]] | None = None,
    chats: list[dict[str, Any]] | None = None,
) -> bytes:
    sec_set = _normalize_sections(sections_filter)
    lines: list[str] = [doc["filename"]]
    if include_language_tags:
        lines.append(f"识别语种：{_format_lang_summary(doc)}")
    lines.append("=" * 60)
    lines.append("")

    if "ocr" in sec_set or "translation" in sec_set:
        for page in pages:
            if layout == "original":
                lines.append(f"【第 {page['page_index'] + 1} 页】")
            for blk in page.get("blocks", []):
                if layout == "reading" and blk.get("block_label") in ("header", "footer"):
                    continue
                orig = re.sub(r"<[^>]+>", " ", _block_text(blk)).strip()
                zh = re.sub(r"<[^>]+>", " ", _block_zh(blk)).strip()
                txt = orig if "ocr" in sec_set else (zh or orig)
                if not txt:
                    continue
                if include_language_tags and blk.get("language_name"):
                    lines.append(f"[{blk['language_name']}] {txt}")
                else:
                    lines.append(txt)
                if "ocr" in sec_set and "translation" in sec_set and zh and zh != orig:
                    lines.append(f"中文译文：{zh}")
                lines.append("")

    if "summary" in sec_set and summaries:
        lines.extend(["=" * 60, "AI 总结摘要", ""])
        for s in summaries:
            lines.extend([f"【{s['title']}】", s["content"], ""])

    if "chat" in sec_set and chats:
        lines.extend(["=" * 60, "智能问答记录", ""])
        for m in chats:
            role_lbl = "问" if m.get("role") == "user" else "答"
            lines.extend([f"{role_lbl}：{m.get('content', '')}", ""])

    return "\n".join(lines).encode("utf-8")


def build_json_export(
    doc: dict[str, Any],
    pages: list[dict[str, Any]],
    layout: str = "original",
    sections_filter: list[str] | None = None,
    summaries: list[dict[str, Any]] | None = None,
    chats: list[dict[str, Any]] | None = None,
) -> bytes:
    sec_set = _normalize_sections(sections_filter)
    payload: dict[str, Any] = {
        "document": {
            "id": doc["id"],
            "filename": doc["filename"],
            "layout_mode": layout,
            "detected_quality": doc["detected_quality"],
            "primary_language": doc["primary_language"],
            "country": doc.get("country", ""),
            "languages": doc["languages"],
            "page_count": doc["page_count"],
            "metrics": doc["metrics"],
        },
        "sections": sorted(sec_set),
    }
    if "ocr" in sec_set or "translation" in sec_set:
        payload["pages"] = [
            {
                "page_index": p["page_index"],
                "width": p["width"],
                "height": p["height"],
                "detected_quality": p["detected_quality"],
                "preprocess_ops": p["preprocess_ops"],
                "primary_language": p["primary_language"],
                "languages": p["languages"],
                "blocks": [
                    {
                        "block_order": b["block_order"],
                        "block_label": b["block_label"],
                        "bbox": b["bbox"],
                        "polygon": b["polygon"],
                        **({"content": _block_text(b)} if "ocr" in sec_set else {}),
                        **({"translated_content": _block_zh(b)} if "translation" in sec_set else {}),
                        "language_code": b["language_code"],
                        "language_name": b["language_name"],
                        "language_native": b["language_native"],
                        "confidence": b["confidence"],
                    }
                    for b in p.get("blocks", [])
                ],
            }
            for p in pages
        ]
    if "summary" in sec_set:
        payload["summaries"] = summaries or []
    if "chat" in sec_set:
        payload["chat_history"] = chats or []
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


MIME_MAP = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "html": "text/html; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
    "json": "application/json; charset=utf-8",
}


def export_document(
    doc_id: str,
    fmt: str = "docx",
    layout: str = "reading",
    sections: list[str] | None = None,
    include_language_tags: bool = True,
    include_original_images: bool = True,
) -> tuple[bytes, str, str]:
    doc = db.get_document(doc_id)
    if not doc:
        raise ValueError("文档不存在")
    sec_set = _normalize_sections(sections)
    pages = db.get_document_pages_with_blocks(doc_id)
    summaries = db.list_summaries(doc_id) if "summary" in sec_set else []
    chats = db.list_chat_messages(doc_id) if "chat" in sec_set else []

    stem = Path(doc["filename"]).stem
    layout_suffix = "对照原稿" if layout == "original" else "阅读排版"
    out_filename = f"{stem}_{layout_suffix}.{fmt}"

    if fmt == "docx":
        data = build_docx_export(
            doc, pages, layout, include_language_tags, include_original_images,
            sections_filter=list(sec_set), summaries=summaries, chats=chats,
        )
    elif fmt == "pdf":
        data = build_pdf_export(
            doc, pages, layout, include_language_tags, include_original_images,
            sections_filter=list(sec_set), summaries=summaries, chats=chats,
        )
    elif fmt == "html":
        data = build_html_export(
            doc, pages, layout, include_language_tags, include_original_images,
            for_pdf=False, sections_filter=list(sec_set), summaries=summaries, chats=chats,
        ).encode("utf-8")
    elif fmt == "md":
        data = build_markdown_export(
            doc, pages, layout, include_language_tags,
            sections_filter=list(sec_set), summaries=summaries, chats=chats,
        )
    elif fmt == "txt":
        data = build_txt_export(
            doc, pages, layout, include_language_tags,
            sections_filter=list(sec_set), summaries=summaries, chats=chats,
        )
    elif fmt == "json":
        data = build_json_export(
            doc, pages, layout,
            sections_filter=list(sec_set), summaries=summaries, chats=chats,
        )
    else:
        raise ValueError(f"不支持的导出格式: {fmt}")

    return data, out_filename, MIME_MAP[fmt]


def export_batch_zip(
    document_ids: list[str],
    fmt: str = "docx",
    layout: str = "reading",
    sections: list[str] | None = None,
    include_language_tags: bool = True,
    include_original_images: bool = True,
) -> tuple[bytes, str]:
    buf = io.BytesIO()
    used_names: set[str] = set()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for doc_id in document_ids:
            try:
                data, filename, _ = export_document(
                    doc_id=doc_id,
                    fmt=fmt,
                    layout=layout,
                    sections=sections,
                    include_language_tags=include_language_tags,
                    include_original_images=include_original_images,
                )
            except Exception:
                continue
            final_name = filename
            idx = 1
            while final_name in used_names:
                p = Path(filename)
                final_name = f"{p.stem}_{idx}{p.suffix}"
                idx += 1
            used_names.add(final_name)
            zf.writestr(final_name, data)
    layout_suffix = "对照原稿" if layout == "original" else "阅读排版"
    return buf.getvalue(), f"批量导出_{layout_suffix}_{fmt}.zip"
