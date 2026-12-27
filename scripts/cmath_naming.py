#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quy ước đặt tên chuẩn nội quy CMATH (theo file 'Các quy ước và mẫu thông báo.docx'),
tiện ích ghép PDF (Phiếu bài + Vở ghi) và sinh mẫu tin nhắn Zalo gửi phụ huynh.
"""

from __future__ import annotations

from datetime import date, timedelta
import re
from pathlib import Path
from typing import Any

import pymupdf as fitz


def parse_vn_date(date_str: str) -> tuple[str, str, str]:
    """
    Chấp nhận 'dd/mm/yyyy', 'd/m/yyyy', 'dd-mm-yyyy', 'dd_mm_yyyy', 'yyyy-mm-dd'
    và trả về (dd, mm, yyyy) đã pad 2 chữ số cho dd, mm.
    """
    s = str(date_str or "").strip()
    m_iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$", s)
    if m_iso:
        yyyy, mm, dd = m_iso.group(1), m_iso.group(2), m_iso.group(3)
        return dd.zfill(2), mm.zfill(2), yyyy

    m_vn = re.match(r"^(\d{1,2})[/\-._](\d{1,2})[/\-._](\d{2,4})$", s)
    if not m_vn:
        raise ValueError(f"Định dạng ngày không hợp lệ (cần dd/mm/yyyy): '{date_str}'")
    dd, mm, yyyy = m_vn.group(1), m_vn.group(2), m_vn.group(3)
    if len(yyyy) == 2:
        yyyy = "20" + yyyy
    return dd.zfill(2), mm.zfill(2), yyyy


def format_date_slash(date_str: str) -> str:
    dd, mm, yyyy = parse_vn_date(date_str)
    return f"{dd}/{mm}/{yyyy}"


def format_date_underscore(date_str: str) -> str:
    dd, mm, yyyy = parse_vn_date(date_str)
    return f"{dd}_{mm}_{yyyy}"


def sanitize_drive_name(name: str) -> str:
    """Loại bỏ ký tự cấm khi lưu file cục bộ nhưng giữ dấu hai chấm/gạch chéo cho tên folder Drive."""
    return re.sub(r"\s+", " ", str(name or "").strip())


def sanitize_local_filename(name: str) -> str:
    clean = re.sub(r'[<>:"/\\|?*]+', "_", str(name or "").strip())
    return re.sub(r"\s+", " ", clean)


def build_session_folder_name(buoi_num: int | str, session_date: str, topic_name: str) -> str:
    """
    Chuẩn nội quy CMATH mục I.1:
    Ví dụ: 'Buổi 26 (ngày 19/12/2026): Tứ giác nội tiếp 4'
    """
    d_slash = format_date_slash(session_date)
    topic = sanitize_drive_name(topic_name)
    num_str = str(buoi_num).strip()
    if topic:
        return f"Buổi {num_str} (ngày {d_slash}): {topic}"
    return f"Buổi {num_str} (ngày {d_slash})"


def build_notes_filename(class_prefix: str, session_date: str) -> str:
    """
    Chuẩn nội quy CMATH mục I.2:
    Ví dụ: '[TX_9HC3A] Vở ghi ngày 19_12_2026.pdf'
    """
    d_us = format_date_underscore(session_date)
    return f"[{class_prefix}] Vở ghi ngày {d_us}.pdf"


def build_answer_filename(class_prefix: str, homework_assigned_date: str) -> str:
    """
    Chuẩn nội quy CMATH mục I.3:
    Ví dụ: '[TX_9HC3A] Đáp án bài tập về nhà ngày 12_12_2026.pdf'
    """
    d_us = format_date_underscore(homework_assigned_date)
    return f"[{class_prefix}] Đáp án bài tập về nhà ngày {d_us}.pdf"


def build_worksheet_filename(class_prefix: str, session_date: str) -> str:
    """
    Chuẩn nội quy CMATH mục I.4:
    Ví dụ: '[TX_9HC3A] Bài tập về nhà ngày 19_12_2026.pdf'
    """
    d_us = format_date_underscore(session_date)
    return f"[{class_prefix}] Bài tập về nhà ngày {d_us}.pdf"


def extract_drive_id(url_or_id: str) -> str:
    """Trích xuất Google Drive folder/file ID từ URL hoặc chuỗi ID thuần."""
    s = str(url_or_id or "").strip()
    if not s:
        return ""
    for pattern in (
        r"/folders/([a-zA-Z0-9_-]{10,})",
        r"/d/([a-zA-Z0-9_-]{10,})",
        r"[?&]id=([a-zA-Z0-9_-]{10,})",
    ):
        m = re.search(pattern, s)
        if m:
            return m.group(1)
    return s


def suggest_next_buoi(existing_folder_names: list[str]) -> int:
    """Tìm số buổi lớn nhất trong các thư mục hiện có và gợi ý buổi tiếp theo."""
    max_num = 0
    for name in existing_folder_names:
        m = re.search(r"buổi\s*(\d+)", str(name or ""), flags=re.IGNORECASE)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def merge_pdfs(first_pdf: Path, second_pdf: Path, out_pdf: Path) -> Path:
    """Ghép file Phiếu bài (first_pdf) đặt lên đầu file Vở ghi (second_pdf) thành 1 file PDF."""
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    merged = fitz.open()
    try:
        with fitz.open(str(first_pdf)) as d1:
            merged.insert_pdf(d1)
        with fitz.open(str(second_pdf)) as d2:
            merged.insert_pdf(d2)
        merged.save(str(out_pdf))
    finally:
        merged.close()
    return out_pdf


def build_zalo_message(session_date: str, prev_homework_date: str = "", include_cutoff: bool = True) -> str:
    """Sinh mẫu tin nhắn Zalo gửi phụ huynh chuẩn mục II.4 trong 'Các quy ước và mẫu thông báo.docx'."""
    dd, mm, _ = parse_vn_date(session_date)
    cur_short = f"{dd}/{mm}"
    if prev_homework_date:
        pdd, pmm, _ = parse_vn_date(prev_homework_date)
        prev_short = f"{pdd}/{pmm}"
        msg = (
            f"Em xin gửi vở ghi của buổi học ngày {cur_short} và đáp án bài tập về nhà "
            f"của buổi học ngày {prev_short}, kính nhờ phụ huynh nhắc nhở các con tham khảo "
            f"và chữa lại bài cẩn thận ạ."
        )
    else:
        msg = (
            f"Em xin gửi vở ghi của buổi học ngày {cur_short}, kính nhờ phụ huynh nhắc nhở "
            f"các con ôn lại kiến thức và hoàn thành bài tập về nhà đầy đủ ạ."
        )
    if include_cutoff and prev_homework_date:
        msg += "\nDo đã gửi đáp án BTVN lên nhóm lớp nên em xin phép không nhận thêm bài nộp muộn nữa ạ."
    return msg


def _parse_iso_date_obj(date_str: str) -> date | None:
    try:
        dd, mm, yyyy = parse_vn_date(date_str)
        return date(int(yyyy), int(mm), int(dd))
    except Exception:
        return None


def shift_date_to_class_weekday(base_date_iso: str, schedule_str: str) -> str:
    """Điều chỉnh ngày giao trong cùng tuần dạy (±3 ngày) theo thứ của lớp (Thứ 7 <-> Chủ Nhật)."""
    base_dt = _parse_iso_date_obj(base_date_iso)
    if base_dt is None:
        return base_date_iso
    s = str(schedule_str or "").lower()
    target_wd: int | None = None
    if "chủ nhật" in s or "chu nhat" in s or re.search(r"\bcn\b", s):
        target_wd = 6
    else:
        m = re.search(r"(?:thứ|thu|t)\s*([2-7])\b", s)
        if m:
            target_wd = int(m.group(1)) - 2
    if target_wd is None:
        return base_dt.isoformat()
    delta = (target_wd - base_dt.weekday() + 3) % 7 - 3
    return (base_dt + timedelta(days=delta)).isoformat()


def _extract_first_page_text(file_path: Path | None) -> str:
    if file_path is None or not file_path.exists():
        return ""
    ext = file_path.suffix.lower()
    try:
        if ext == ".pdf":
            with fitz.open(str(file_path)) as doc:
                if len(doc) > 0:
                    return doc[0].get_text("text") or ""
        elif ext in {".docx"}:
            import docx  # type: ignore

            d = docx.Document(str(file_path))
            parts = [p.text.strip() for p in d.paragraphs[:20] if p.text.strip()]
            return "\n".join(parts)
        elif ext in {".tex", ".txt"}:
            return file_path.read_text(encoding="utf-8", errors="replace")[:3000]
    except Exception:
        pass
    return ""


def _find_date_in_text(text: str) -> str:
    for pat, is_iso in (
        (r"(?<!\d)(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?!\d)", True),
        (r"(?<!\d)(\d{1,2})[/\-._](\d{1,2})[/\-._](\d{2,4})(?!\d)", False),
    ):
        for m in re.finditer(pat, text):
            g1, g2, g3 = m.group(1), m.group(2), m.group(3)
            yyyy, mm, dd = (int(g1), int(g2), int(g3)) if is_iso else (int("20" + g3 if len(g3) == 2 else g3), int(g2), int(g1))
            if 2020 <= yyyy <= 2099 and 1 <= mm <= 12 and 1 <= dd <= 31:
                try:
                    return date(yyyy, mm, dd).isoformat()
                except ValueError:
                    continue
    return ""


def extract_worksheet_metadata(
    file_path: Path | None,
    original_filename: str = "",
    classes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Trích xuất tự động class_id, assigned_date (YYYY-MM-DD), review_date (+7 ngày),
    buoi_num và topic_title từ tên file gốc + trang đầu phiếu bài tập (PDF/DOCX/TEX).
    """
    fname = original_filename or (file_path.name if file_path else "")
    stem = Path(fname).stem
    first_page = _extract_first_page_text(file_path)
    combined = f"{stem}\n{first_page}"

    matched_cls: dict[str, Any] | None = None
    if classes:
        ordered = sorted(classes, key=lambda c: len(str(c.get("code") or "")), reverse=True)
        for source_text in (stem, first_page):
            for c in ordered:
                code = str(c.get("code") or "").strip()
                if code and re.search(rf"(?<![A-Za-z0-9]){re.escape(code)}(?![A-Za-z0-9])", source_text, re.I):
                    matched_cls = c
                    break
            if matched_cls:
                break

    assigned_iso = _find_date_in_text(stem) or _find_date_in_text(first_page)
    review_iso = ""
    if assigned_iso:
        dt = _parse_iso_date_obj(assigned_iso)
        if dt:
            review_iso = (dt + timedelta(days=7)).isoformat()

    m_buoi = re.search(r"buổi\s*(\d+)", combined, re.I)
    buoi_num = m_buoi.group(1) if m_buoi else ""

    # Rút trích tên chuyên đề từ tên file (ưu tiên cao nhất vì chuẩn CMATH thường ghi trong tên file)
    topic = re.sub(r"\[[^\]]*\]", " ", stem)
    if matched_cls and matched_cls.get("code"):
        topic = re.sub(rf"(?<![A-Za-z0-9]){re.escape(str(matched_cls['code']))}(?![A-Za-z0-9])", " ", topic, flags=re.I)
    topic = re.sub(r"\bbuổi\s*\d+\b", " ", topic, flags=re.I)
    topic = re.sub(r"\b(?:đáp án|dap an|bài tập về nhà|bai tap ve nha|btvn|vở ghi|vo ghi|phiếu|phieu)\b", " ", topic, flags=re.I)
    topic = re.sub(r"(?<!\d)(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[/\-._]\d{1,2}[/\-._]\d{2,4})(?!\d)", " ", topic)
    topic = re.sub(r"\bngày\b", " ", topic, flags=re.I)
    topic = re.sub(r"[|_]+", " ", topic)
    topic = re.sub(r"\s*-\s*", " - ", topic)
    topic = re.sub(r"^[\s\-.,:]+|[\s\-.,:]+$", "", topic)
    topic = re.sub(r"\s{2,}", " ", topic).strip()

    official_name = ""
    if matched_cls and assigned_iso:
        official_name = build_answer_filename(str(matched_cls.get("prefix") or matched_cls.get("code")), assigned_iso)

    return {
        "class_id": matched_cls["id"] if matched_cls else "",
        "class_code": matched_cls.get("code", "") if matched_cls else "",
        "assigned_date": assigned_iso,
        "review_date": review_iso,
        "buoi_num": buoi_num,
        "topic_title": topic,
        "official_pdf_name": official_name,
    }
