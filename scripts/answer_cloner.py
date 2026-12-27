#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Nhân bản 1 file đáp án .tex gốc (pdfLaTeX chuẩn CMATH) thành nhiều file PDF riêng
cho từng lớp (ví dụ 9HC3A, 9HC2, 9HC1A) với đúng tên lớp, ngày giao bài trên Header
và tên file chuẩn nội quy CLB: [TX_<Lớp>] Đáp án bài tập về nhà ngày dd_mm_yyyy.pdf.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from cmath_naming import build_answer_filename, format_date_slash, sanitize_local_filename  # noqa: E402
from latex_compiler import compile_tex  # noqa: E402


def _read_balanced_group(text: str, start_idx: int) -> tuple[str, int]:
    """Đọc 1 cặp ngoặc nhọn {...} cân bằng bắt đầu từ vị trí dấu '{' tại start_idx."""
    n = len(text)
    i = start_idx
    while i < n and text[i] in " \t\r\n":
        i += 1
    if i >= n or text[i] != "{":
        raise ValueError(f"Kỳ vọng dấu '{{' tại vị trí {i}")
    depth = 0
    content_start = i + 1
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[content_start:i], i + 1
        i += 1
    raise ValueError("Không tìm thấy dấu '}' đóng cân bằng trong \\MakeWorksheetHeader")


def replace_worksheet_header(
    tex_source: str,
    *,
    new_subject: str | None = None,
    new_date: str | None = None,
    new_btvn_list: str | None = None,
    new_title: str | None = None,
) -> str:
    """
    Chỉ thay thế lời gọi \\MakeWorksheetHeader{arg1}{arg2}{arg3}{arg4} nằm SAU \\begin{document},
    tuyệt đối không chạm vào định nghĩa \\newcommand{\\MakeWorksheetHeader} ở phần preamble.
    """
    doc_marker = r"\begin{document}"
    doc_idx = tex_source.find(doc_marker)
    if doc_idx == -1:
        raise ValueError("File .tex không chứa \\begin{document}.")

    body_start = doc_idx + len(doc_marker)
    call_marker = r"\MakeWorksheetHeader"
    call_idx = tex_source.find(call_marker, body_start)
    if call_idx == -1:
        raise ValueError("Không tìm thấy lệnh \\MakeWorksheetHeader sau \\begin{document}.")

    cursor = call_idx + len(call_marker)
    args: list[str] = []
    for _ in range(4):
        arg_val, cursor = _read_balanced_group(tex_source, cursor)
        args.append(arg_val)

    arg1 = new_title if new_title is not None and new_title.strip() else args[0]
    arg2 = new_btvn_list if new_btvn_list is not None and new_btvn_list.strip() else args[1]
    arg3 = new_subject if new_subject is not None and new_subject.strip() else args[2]
    arg4 = format_date_slash(new_date) if new_date is not None and new_date.strip() else args[3]

    replacement = (
        "\\MakeWorksheetHeader\n"
        f"  {{{arg1}}}\n"
        f"  {{{arg2}}}\n"
        f"  {{{arg3}}}\n"
        f"  {{{arg4}}}"
    )
    return tex_source[:call_idx] + replacement + tex_source[cursor:]


def clone_tex_for_classes(
    source_tex_path: Path,
    targets: list[dict[str, Any]],
    out_dir: Path | None = None,
    compile_pdf: bool = True,
) -> list[dict[str, Any]]:
    """
    targets: danh sách các dict có các trường:
      - class_id: str (vd '26TX.9HC3A')
      - prefix: str (vd 'TX_9HC3A')
      - header_subject: str (vd 'Toán cận chuyên - 9HC3A')
      - assigned_date: str (vd '12/12/2026')
      - btvn_list: str (tùy chọn)
      - title: str (tùy chọn)
    """
    source_tex_path = source_tex_path.resolve()
    if not source_tex_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file .tex nguồn: {source_tex_path}")

    tex_source = source_tex_path.read_text(encoding="utf-8", errors="replace")
    dest_dir = (out_dir or (PROJECT_ROOT / "output")).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Đảm bảo cmath-logo.png tồn tại trong dest_dir nếu file .tex dùng trực tiếp ./cmath-logo.png
    logo_src = PROJECT_ROOT / "templates" / "assets" / "cmath-logo.png"
    logo_dst = dest_dir / "cmath-logo.png"
    if logo_src.exists() and not logo_dst.exists():
        try:
            shutil.copy2(logo_src, logo_dst)
        except OSError:
            pass

    results: list[dict[str, Any]] = []
    for t in targets:
        prefix = str(t["prefix"]).strip()
        assigned_date = str(t["assigned_date"]).strip()
        header_subject = str(t["header_subject"]).strip()
        btvn_list = t.get("btvn_list")
        title = t.get("title")

        official_pdf_name = build_answer_filename(prefix, assigned_date)
        # Tên file .tex dùng ASCII/slug an toàn để pdflatex không bao giờ vấp dấu tiếng Việt trong đường dẫn
        date_us = assigned_date.replace("/", "_").replace("-", "_")
        safe_stem = sanitize_local_filename(f"{prefix}_dap_an_{date_us}").replace(" ", "_")
        cloned_tex = dest_dir / f"{safe_stem}.tex"

        new_tex = replace_worksheet_header(
            tex_source,
            new_subject=header_subject,
            new_date=assigned_date,
            new_btvn_list=btvn_list,
            new_title=title,
        )
        cloned_tex.write_text(new_tex, encoding="utf-8")

        item: dict[str, Any] = {
            "class_id": t.get("class_id", prefix),
            "prefix": prefix,
            "assigned_date": format_date_slash(assigned_date),
            "official_pdf_name": official_pdf_name,
            "tex_path": str(cloned_tex),
            "success": True,
        }

        if compile_pdf:
            comp = compile_tex(cloned_tex, passes=2)
            item["compile"] = comp
            if comp.get("success") and comp.get("pdf_path"):
                raw_pdf = Path(comp["pdf_path"])
                final_pdf = dest_dir / official_pdf_name
                try:
                    if raw_pdf.resolve() != final_pdf.resolve():
                        shutil.copy2(raw_pdf, final_pdf)
                        raw_pdf.unlink(missing_ok=True)
                    item["pdf_path"] = str(final_pdf.resolve())
                except OSError:
                    item["pdf_path"] = str(raw_pdf)
                item["page_count"] = comp.get("page_count", 0)
            else:
                item["success"] = False
                item["error"] = comp.get("error") or "; ".join(comp.get("errors", []))
        results.append(item)

    return results
