#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Công cụ quét và nạp kho file đáp án mẫu (.docx, .pdf, .tex, .txt, .md) vào style_bank/.
Tự động nhận diện Khối lớp (6, 7, 8, 9) và Chuyên đề Toán để làm mẫu văn phong (Few-shot RAG)
cho cả Antigravity Pro lẫn Tool Gemini API độc lập.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

import docx
import pymupdf as fitz

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STYLE_BANK_DIR = PROJECT_ROOT / "style_bank"
RAW_SAMPLES_DIR = STYLE_BANK_DIR / "raw_samples"
EXTRACTED_MD_DIR = STYLE_BANK_DIR / "extracted_md"
INDEX_PATH = STYLE_BANK_DIR / "index.json"


def slugify(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    norm = unicodedata.normalize("NFKD", text)
    ascii_str = "".join(c for c in norm if not unicodedata.combining(c))
    ascii_str = re.sub(r"[^a-zA-Z0-9_-]+", "_", ascii_str).strip("_").lower()
    return ascii_str or "mau_toan"


def extract_from_docx(path: Path) -> str:
    """Đọc văn bản và bảng biểu từ file Word .docx (kể cả text trong bảng đáp án)."""
    doc = docx.Document(str(path))
    parts: list[str] = []
    for para in doc.paragraphs:
        txt = para.text.strip()
        if txt:
            parts.append(txt)
    for table in doc.tables:
        rows_md: list[str] = []
        for r_idx, row in enumerate(table.rows):
            cells = [re.sub(r"\s+", " ", c.text.strip()) for c in row.cells]
            if any(cells):
                rows_md.append("| " + " | ".join(cells) + " |")
                if r_idx == 0:
                    rows_md.append("| " + " | ".join(["---"] * len(cells)) + " |")
        if rows_md:
            parts.append("\n".join(rows_md))
    return "\n\n".join(parts)


def extract_from_pdf(path: Path) -> str:
    """Đọc văn bản từ file PDF bằng PyMuPDF."""
    doc = fitz.open(str(path))
    pages: list[str] = []
    try:
        for idx, page in enumerate(doc):
            txt = page.get_text("text").strip()
            if txt:
                pages.append(f"<!-- Trang {idx + 1} -->\n{txt}")
    finally:
        doc.close()
    return "\n\n".join(pages)


def extract_text_any(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".docx":
        return extract_from_docx(path)
    if ext == ".pdf":
        return extract_from_pdf(path)
    if ext in {".tex", ".txt", ".md"}:
        return path.read_text(encoding="utf-8", errors="replace")
    raise ValueError(f"Chưa hỗ trợ định dạng mẫu: {ext}")


def detect_grade(filename: str, content: str) -> str:
    """Dự đoán khối lớp 6, 7, 8, 9 từ tên file (kể cả mã lớp kiểu 9HC3A, L8A1...) và nội dung toán học."""
    combined_head = (filename + "\n" + content[:2500]).lower()
    for g in ("9", "8", "7", "6"):
        if re.search(rf"\b(toán|toan|lớp|lop|khối|khoi)\s*{g}\b", combined_head):
            return g
        if re.search(rf"(?:^|[_\-\s\[])l?{g}(?:hc|[a-d]\d|\d)", combined_head):
            return g
    if re.search(r"vào\s*10|vao\s*10|tuyển\s*sinh\s*10|tứ\s*giác\s*nội\s*tiếp|định\s*lý\s*vi-?ét|viete|căn\s*thức|tiếp\s*tuyến|đường\s*tròn", content.lower()):
        return "9"
    if re.search(r"đồng\s*dạng|thales|ta-lét|hằng\s*đẳng\s*thức|phân\s*thức\s*đại\s*số", content.lower()):
        return "8"
    if re.search(r"tỉ\s*lệ\s*thức|dãy\s*tỉ\s*số\s*bằng\s*nhau|hai\s*tam\s*giác\s*bằng\s*nhau", content.lower()):
        return "7"
    if re.search(r"ước\s*chung|bội\s*chung|ưcln|bcnn|số\s*nguyên\s*âm", content.lower()):
        return "6"
    return "all"


def detect_topics(content: str) -> list[str]:
    """Nhận diện các chuyên đề xuất hiện trong file mẫu."""
    low = content.lower()
    topics: list[str] = []
    mapping = {
        "rut_gon_can_thuc": ["rút gọn", "căn thức", "đkxđ", "nguyên để"],
        "phuong_trinh_he_pt": ["giải phương trình", "hệ phương trình", "vi-ét", "viete"],
        "giai_toan_lap_pt": ["gọi số", "năng suất", "vận tốc", "lập phương trình", "theo dự định"],
        "ham_so_do_thi": ["hàm số", "parabol", "đường thẳng (d)", "đồ thị"],
        "hinh_hoc_duong_tron": ["đường tròn", "tiếp tuyến", "nội tiếp", "dây cung", "bán kính"],
        "hinh_hoc_tam_giac_tu_giac": ["tam giác", "đường cao", "phân giác", "trung điểm", "hình bình hành", "đồng dạng"],
        "so_hoc_phan_so": ["phân số", "chia hết", "ưcln", "bcnn", "tỉ lệ thức"],
        "bat_dang_thuc_cuc_tri": ["giá trị nhỏ nhất", "giá trị lớn nhất", "gtnn", "gtln", "bất đẳng thức"],
    }
    for key, keywords in mapping.items():
        if any(kw in low for kw in keywords):
            topics.append(key)
    return topics or ["tong_hop"]


def ingest_directory(source_dir: Path) -> dict[str, Any]:
    RAW_SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    EXTRACTED_MD_DIR.mkdir(parents=True, exist_ok=True)

    existing_items: dict[str, dict[str, Any]] = {}
    if INDEX_PATH.exists():
        try:
            old_data = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
            for item in old_data.get("samples", []):
                existing_items[item["id"]] = item
        except Exception:
            pass

    supported = {".docx", ".pdf", ".tex", ".txt", ".md"}
    files = [p for p in source_dir.rglob("*") if p.is_file() and p.suffix.lower() in supported]

    added = 0
    skipped_empty = 0
    for file_path in sorted(files):
        text = extract_text_any(file_path).strip()
        if len(text) < 40:
            skipped_empty += 1
            continue

        sample_id = slugify(file_path.stem)
        grade = detect_grade(file_path.name, text)
        topics = detect_topics(text)
        md_out = EXTRACTED_MD_DIR / f"{sample_id}.md"
        header = (
            f"---\n"
            f"source_file: {file_path.name}\n"
            f"grade: {grade}\n"
            f"topics: {', '.join(topics)}\n"
            f"---\n\n"
        )
        md_out.write_text(header + text, encoding="utf-8")

        existing_items[sample_id] = {
            "id": sample_id,
            "source_file": str(file_path),
            "extracted_md": str(md_out.relative_to(PROJECT_ROOT)).replace("\\", "/"),
            "grade": grade,
            "topics": topics,
            "char_length": len(text),
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        added += 1

    index_payload = {
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "total_samples": len(existing_items),
        "samples": list(existing_items.values()),
    }
    INDEX_PATH.write_text(json.dumps(index_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "processed_files": added,
        "skipped_scan_or_empty": skipped_empty,
        "total_indexed_samples": len(existing_items),
        "index_path": str(INDEX_PATH),
    }


def load_matching_samples(grade: str = "all", max_samples: int = 2, max_chars_each: int = 3500) -> str:
    """Lấy tối đa `max_samples` bài mẫu phù hợp nhất từ style_bank để đưa vào prompt."""
    if not INDEX_PATH.exists():
        return ""
    try:
        data = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
        samples = data.get("samples", [])
    except Exception:
        return ""

    if not samples:
        return ""

    matched = [s for s in samples if str(s.get("grade")) == str(grade)]
    if len(matched) < max_samples:
        others = [s for s in samples if s not in matched]
        matched.extend(others)

    snippets: list[str] = []
    for item in matched[:max_samples]:
        md_path = PROJECT_ROOT / item["extracted_md"]
        if md_path.exists():
            txt = md_path.read_text(encoding="utf-8", errors="replace")[:max_chars_each]
            snippets.append(f"=== BÀI MẪU THAM KHẢO ({item['id']} - Khối {item['grade']}) ===\n{txt}")
    return "\n\n".join(snippets)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Quét và nạp file đáp án mẫu Toán THCS vào style_bank.")
    parser.add_argument(
        "path",
        nargs="?",
        default=str(RAW_SAMPLES_DIR),
        help="Thư mục chứa file mẫu hoặc 1 file cụ thể (mặc định: style_bank/raw_samples)",
    )
    parser.add_argument("--extract-only", action="store_true", help="Chỉ in văn bản trích xuất của 1 file ra màn hình")
    args = parser.parse_args()

    target = Path(args.path)
    if args.extract_only:
        if not target.is_file():
            print(f"Không tìm thấy file: {target}", file=sys.stderr)
            sys.exit(1)
        print(extract_text_any(target))
        return

    if target.is_file():
        RAW_SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
        summary = ingest_directory(target.parent)
    else:
        target.mkdir(parents=True, exist_ok=True)
        summary = ingest_directory(target)

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
