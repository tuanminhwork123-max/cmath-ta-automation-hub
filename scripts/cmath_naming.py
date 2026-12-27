#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Quy ước đặt tên chuẩn nội quy CMATH (theo file 'Các quy ước và mẫu thông báo.docx'),
tiện ích ghép PDF (Phiếu bài + Vở ghi) và sinh mẫu tin nhắn Zalo gửi phụ huynh.
"""

from __future__ import annotations

import re
from pathlib import Path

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
