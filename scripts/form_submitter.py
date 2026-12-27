#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Tự động hóa Google Form Nộp Đáp Án BTVN CMATH (Thanh Xuân — K6, K7+THPT, K8, K9).

Tính năng:
  - Quản lý cấu hình link Form các khối (config/form_links.json)
  - Quản lý Chrome persistent profile (config/chrome_form_profile/) đăng nhập Google 1 lần
  - Quét cấu trúc câu hỏi thực tế của Google Form (inspect_form_fields / inspect_all_thanh_xuan_forms)
  - Ánh xạ chính xác 100% các trường (Họ tên TG, Email, Khối, Lớp ngắn, Nội dung bài học,
    Ngày chữa bài, Ngày ra đề, File PDF đáp án) và đọc ngược DOM xác thực trước khi bấm Gửi
  - Hỗ trợ chế độ mặc định auto_submit (gửi luôn ngay khi render xong PDF) + review_before_submit
    + dry_run_browser (kiểm thử trình duyệt thật không bấm Gửi)
  - Lưu lịch sử nộp (config/form_submissions.json) & tính nhắc hạn trước buổi học >= 1 ngày
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from answer_cloner import _read_balanced_group  # noqa: E402

FORM_LINKS_PATH = ROOT_DIR / "config" / "form_links.json"
FORM_SCHEMAS_PATH = ROOT_DIR / "config" / "form_schemas.json"
FORM_SUBMISSIONS_PATH = ROOT_DIR / "config" / "form_submissions.json"
CHROME_PROFILE_DIR = ROOT_DIR / "config" / "chrome_form_profile"


def _strip_accents_lower(text: str) -> str:
    """Chuẩn hóa chữ thường không dấu (để so khớp tên câu hỏi & lựa chọn linh hoạt)."""
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.replace("đ", "d").replace("Đ", "D")
    return re.sub(r"\s+", " ", s.lower()).strip()


def normalize_short_class_code(code_or_id: str) -> str:
    """
    Rút gọn mã lớp về dạng ngắn CMATH dùng trên Google Form (không có tiền tố 26TX. / TX_).
    VD: '26TX.9HC3A' -> '9HC3A', 'TX_7C1' -> '7C1', '9HC2' -> '9HC2'.
    """
    raw = str(code_or_id or "").strip()
    if not raw:
        return ""
    raw = re.sub(r"^\[TEST\]\s*", "", raw, flags=re.IGNORECASE).strip()
    short = re.sub(r"^(?:\d{2})?(?:TX|CG|OL)[._\-\s]+", "", raw, flags=re.IGNORECASE).strip()
    return short or raw


def normalize_date_iso(date_str: str) -> str:
    """
    Chuẩn hóa chuỗi ngày (YYYY-MM-DD hoặc dd/mm/yyyy hoặc dd-mm-yyyy hoặc dd_mm_yyyy)
    sang định dạng ISO nghiêm ngặt YYYY-MM-DD cho <input type="date">.
    """
    raw = str(date_str or "").strip()
    if not raw:
        raise ValueError("Ngày không được để trống.")
    m_iso = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$", raw)
    if m_iso:
        yyyy, mm, dd = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        dt = date(yyyy, mm, dd)
        return dt.isoformat()
    m_vn = re.match(r"^(\d{1,2})[/\-._](\d{1,2})[/\-._](\d{2,4})$", raw)
    if m_vn:
        dd, mm, yy = int(m_vn.group(1)), int(m_vn.group(2)), int(m_vn.group(3))
        if yy < 100:
            yy += 2000
        dt = date(yy, mm, dd)
        return dt.isoformat()
    raise ValueError(f"Định dạng ngày không hợp lệ: '{raw}' (cần YYYY-MM-DD hoặc dd/mm/yyyy).")


def shift_iso_days(iso_date: str, days: int) -> str:
    """Cộng/trừ số ngày trên chuỗi ngày chuẩn (trả về YYYY-MM-DD)."""
    base = date.fromisoformat(normalize_date_iso(iso_date))
    return (base + timedelta(days=int(days))).isoformat()


def clean_latex_title_for_form(raw_tex_title: str) -> str:
    """Làm sạch tiêu đề bài học lấy từ \\MakeWorksheetHeader{#1} thành chữ tiếng Việt gọn cho Form."""
    s = str(raw_tex_title or "").strip()
    if not s:
        return ""
    s = s.replace(r"\Delta", "Δ").replace(r"\triangle", "Δ").replace(r"\angle", "∠")
    s = re.sub(r"\\(?:textbf|textit|textrm|emph|mathrm|widehat|overline|vec)\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\(?:quad|qquad|,|;|!|~)", " ", s)
    s = s.replace("$", "").replace("{", "").replace("}", "")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def extract_header_from_tex(tex_source: str) -> dict[str, str]:
    """
    Trích xuất metadata từ \\MakeWorksheetHeader{title}{btvn_list}{subject}{assigned_date}
    nằm sau \\begin{document} để tự điền Nội dung bài học & Ngày ra đề cho Form.
    """
    doc_marker = r"\begin{document}"
    doc_idx = tex_source.find(doc_marker)
    if doc_idx == -1:
        return {}
    call_marker = r"\MakeWorksheetHeader"
    call_idx = tex_source.find(call_marker, doc_idx + len(doc_marker))
    if call_idx == -1:
        return {}
    cursor = call_idx + len(call_marker)
    args: list[str] = []
    try:
        for _ in range(4):
            val, cursor = _read_balanced_group(tex_source, cursor)
            args.append(val.strip())
    except Exception:
        return {}
    assigned_iso = ""
    try:
        assigned_iso = normalize_date_iso(args[3])
    except Exception:
        assigned_iso = ""
    return {
        "raw_title": args[0],
        "topic_title": clean_latex_title_for_form(args[0]),
        "btvn_list": args[1],
        "subject": args[2],
        "assigned_date_slash": args[3],
        "assigned_date_iso": assigned_iso,
    }


def load_form_links() -> dict[str, Any]:
    """Đọc file config/form_links.json (fallback sang form_links.example.json nếu mới clone repo)."""
    target = FORM_LINKS_PATH
    if not target.exists():
        example_p = FORM_LINKS_PATH.with_name("form_links.example.json")
        if example_p.exists():
            target = example_p
        else:
            return {"grades": {}}
    return json.loads(target.read_text(encoding="utf-8"))


def save_form_links(data: dict[str, Any]) -> Path:
    """Ghi file config/form_links.json."""
    FORM_LINKS_PATH.parent.mkdir(parents=True, exist_ok=True)
    FORM_LINKS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return FORM_LINKS_PATH


def load_form_schemas() -> dict[str, Any]:
    """Đọc cache cấu trúc câu hỏi các Form từ config/form_schemas.json."""
    if not FORM_SCHEMAS_PATH.exists():
        return {"forms": {}}
    try:
        return json.loads(FORM_SCHEMAS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"forms": {}}


def save_form_schemas(data: dict[str, Any]) -> Path:
    """Lưu cấu trúc câu hỏi các Form vào config/form_schemas.json."""
    FORM_SCHEMAS_PATH.parent.mkdir(parents=True, exist_ok=True)
    FORM_SCHEMAS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return FORM_SCHEMAS_PATH


def load_form_submissions(path: Path | None = None) -> list[dict[str, Any]]:
    """Đọc danh sách lịch sử nộp Google Form từ config/form_submissions.json."""
    p = path or FORM_SUBMISSIONS_PATH
    if not p.exists():
        return []
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return raw
        if isinstance(raw, dict) and isinstance(raw.get("submissions"), list):
            return raw["submissions"]
        return []
    except Exception:
        return []


def record_form_submission(entry: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    """Ghi thêm 1 bản ghi nộp Google Form vào đầu danh sách lịch sử (giữ tối đa 300 bản ghi)."""
    p = path or FORM_SUBMISSIONS_PATH
    items = load_form_submissions(p)
    rec = dict(entry)
    rec.setdefault("submitted_at", datetime.now().isoformat(timespec="seconds"))
    items.insert(0, rec)
    items = items[:300]
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"submissions": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rec


def parse_schedule_weekday(schedule_str: str) -> int | None:
    """
    Phân tích thứ trong tuần từ chuỗi lịch học CMATH:
      Thứ 2 -> 0, Thứ 3 -> 1, ..., Thứ 7 -> 5, Chủ Nhật / CN -> 6.
    """
    norm = _strip_accents_lower(schedule_str)
    if not norm:
        return None
    if "chu nhat" in norm or re.search(r"\bcn\b", norm):
        return 6
    m = re.search(r"(?:thu|t)\s*([2-7])\b", norm)
    if m:
        return int(m.group(1)) - 2
    return None


def compute_class_deadlines(
    classes: list[dict[str, Any]],
    submissions: list[dict[str, Any]] | None = None,
    ref_date: date | None = None,
) -> list[dict[str, Any]]:
    """
    Tính hạn nộp đáp án BTVN (chậm nhất trước buổi học 01 ngày) cho từng lớp dựa theo schedule.
    """
    today = ref_date or date.today()
    subs = submissions if submissions is not None else load_form_submissions()
    wd_names = ["Thứ 2", "Thứ 3", "Thứ 4", "Thứ 5", "Thứ 6", "Thứ 7", "Chủ Nhật"]
    out: list[dict[str, Any]] = []

    for cls in classes:
        cid = str(cls.get("id", ""))
        if cid.startswith("[TEST]") or cls.get("group") == "TEST":
            continue
        code = normalize_short_class_code(cls.get("code") or cid)
        schedule = str(cls.get("schedule") or "")
        wd = parse_schedule_weekday(schedule)
        if wd is None:
            out.append(
                {
                    "class_id": cid,
                    "class_code": code,
                    "grade": str(cls.get("grade", "")),
                    "schedule": schedule,
                    "deadline_status": "unknown",
                    "next_session_date": "",
                    "deadline_date": "",
                    "days_until_session": None,
                    "label": "Chưa rõ lịch học",
                }
            )
            continue

        delta_days = (wd - today.weekday()) % 7
        next_session = today + timedelta(days=delta_days)
        deadline_dt = next_session - timedelta(days=1)
        assigned_guess = next_session - timedelta(days=7)
        next_iso = next_session.isoformat()

        matched_sub = next(
            (
                s
                for s in subs
                if s.get("success", True) is True
                and s.get("status") == "submitted"
                and (
                    s.get("class_id") == cid
                    or normalize_short_class_code(str(s.get("class_code", ""))) == code
                )
                and str(s.get("review_date", "")) == next_iso
            ),
            None,
        )

        ddmm = next_session.strftime("%d/%m")
        dl_ddmm = deadline_dt.strftime("%d/%m")
        if matched_sub:
            st = "submitted"
            label = f"Đã nộp ĐA cho buổi {wd_names[wd]} ({ddmm})"
        elif delta_days <= 1:
            st = "urgent"
            label = f"Cần nộp ĐA ngay (hạn {dl_ddmm} — học {wd_names[wd]} {ddmm})"
        elif delta_days == 2:
            st = "due_soon"
            label = f"Sắp đến hạn nộp ĐA (hạn {dl_ddmm} — học {wd_names[wd]} {ddmm})"
        else:
            st = "upcoming"
            label = f"Hạn nộp {dl_ddmm} (học {wd_names[wd]} {ddmm})"

        out.append(
            {
                "class_id": cid,
                "class_code": code,
                "grade": str(cls.get("grade", "")),
                "schedule": schedule,
                "weekday_label": wd_names[wd],
                "next_session_date": next_iso,
                "deadline_date": deadline_dt.isoformat(),
                "assigned_date_guess": assigned_guess.isoformat(),
                "days_until_session": delta_days,
                "deadline_status": st,
                "submitted_record": matched_sub,
                "label": label,
            }
        )
    return out


def parse_form_dom_items(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Chuẩn hóa danh sách phần tử DOM thu được từ div[role="listitem"] của Google Form
    thành schema có cấu trúc sạch (tên câu hỏi, bắt buộc hay không, kiểu input, options).
    """
    parsed: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_items or []):
        title_raw = str(raw.get("title") or "").strip()
        required = bool(raw.get("required", False))
        if not required and title_raw.endswith("*"):
            required = True
        title = re.sub(r"\s*\*\s*$", "", title_raw).strip()

        raw_type = str(raw.get("raw_type") or "").strip().lower()
        options = [str(o).strip() for o in (raw.get("options") or []) if str(o).strip()]
        has_date = bool(raw.get("has_date"))
        has_textarea = bool(raw.get("has_textarea"))
        has_text_input = bool(raw.get("has_text_input"))
        has_radiogroup = bool(raw.get("has_radiogroup"))
        has_checkbox = bool(raw.get("has_checkbox"))
        has_listbox = bool(raw.get("has_listbox"))
        has_file_upload = bool(raw.get("has_file_upload"))

        if raw_type in {"short_text", "paragraph", "radio", "checkbox", "dropdown", "date", "file_upload"}:
            field_type = raw_type
        elif has_file_upload:
            field_type = "file_upload"
        elif has_date:
            field_type = "date"
        elif has_radiogroup:
            field_type = "radio"
        elif has_checkbox:
            field_type = "checkbox"
        elif has_listbox:
            field_type = "dropdown"
        elif has_textarea:
            field_type = "paragraph"
        elif has_text_input:
            field_type = "short_text"
        else:
            field_type = "unknown"

        parsed.append(
            {
                "index": idx,
                "title": title,
                "title_norm": _strip_accents_lower(title),
                "required": required,
                "field_type": field_type,
                "options": options,
                "description": str(raw.get("description") or "").strip(),
            }
        )
    return parsed


def _pick_matching_option(options: list[str], candidates: list[str]) -> str | None:
    """Tìm lựa chọn khớp chính xác nhất trong danh sách radio/dropdown options."""
    if not options:
        return candidates[0] if candidates else None
    norm_opts = [(_strip_accents_lower(o), o) for o in options]
    for cand in candidates:
        cn = _strip_accents_lower(cand)
        if not cn:
            continue
        for on, orig in norm_opts:
            if on == cn:
                return orig
    for cand in candidates:
        cn = _strip_accents_lower(cand)
        if not cn:
            continue
        for on, orig in norm_opts:
            if cn in on or on in cn:
                return orig
    return None


def map_submission_to_form_fields(
    fields: list[dict[str, Any]],
    payload: dict[str, Any],
) -> dict[str, Any]:
    """
    Ánh xạ dữ liệu nộp đáp án sang từng câu hỏi thực tế của Google Form với kiểm tra nghiêm ngặt.
    Raise ValueError nếu payload đầu vào thiếu hoặc sai logic ngày.
    """
    links_cfg = load_form_links()
    ta_name = str(payload.get("ta_name") or links_cfg.get("ta_name") or "").strip()
    ta_email = str(payload.get("ta_email") or links_cfg.get("ta_email") or "").strip()
    grade = str(payload.get("grade") or "").strip().upper()
    if grade in {"10", "11", "12"}:
        grade = "THPT"
    class_code = normalize_short_class_code(str(payload.get("class_code") or payload.get("class_id") or ""))
    topic_title = str(payload.get("topic_title") or "").strip()
    assigned_raw = str(payload.get("assigned_date") or "").strip()
    review_raw = str(payload.get("review_date") or "").strip()
    pdf_raw = str(payload.get("pdf_path") or "").strip()

    if not ta_name:
        raise ValueError("Thiếu Họ và tên trợ giảng.")
    if not ta_email or "@" not in ta_email:
        raise ValueError(f"Email trợ giảng không hợp lệ: '{ta_email}'.")
    if not class_code:
        raise ValueError("Thiếu mã lớp (VD: 9HC3A, 7C1).")
    if not topic_title:
        raise ValueError("Thiếu Nội dung bài học để điền vào Google Form.")
    assigned_iso = normalize_date_iso(assigned_raw)
    review_iso = normalize_date_iso(review_raw) if review_raw else shift_iso_days(assigned_iso, 7)
    if review_iso < assigned_iso:
        raise ValueError(f"Ngày chữa bài ({review_iso}) không được nhỏ hơn Ngày ra đề ({assigned_iso}).")

    pdf_p = Path(pdf_raw)
    if not pdf_raw or not pdf_p.exists() or not pdf_p.is_file():
        raise ValueError(f"Không tìm thấy file PDF đáp án: '{pdf_raw}'.")
    if pdf_p.suffix.lower() != ".pdf":
        raise ValueError(f"File nộp phải là PDF (.pdf), nhận được: '{pdf_p.name}'.")
    if pdf_p.stat().st_size <= 0:
        raise ValueError(f"File PDF bị rỗng (0 bytes): '{pdf_p.name}'.")

    normalized_payload = {
        "ta_name": ta_name,
        "ta_email": ta_email,
        "grade": grade,
        "class_code": class_code,
        "topic_title": topic_title,
        "assigned_date": assigned_iso,
        "review_date": review_iso,
        "pdf_path": str(pdf_p.resolve()),
        "pdf_name": pdf_p.name,
    }

    actions: list[dict[str, Any]] = []
    unmatched_required: list[dict[str, Any]] = []

    for f in fields:
        title = str(f.get("title") or "").strip()
        tn = str(f.get("title_norm") or _strip_accents_lower(title))
        ftype = str(f.get("field_type") or "unknown")
        req = bool(f.get("required", False))
        opts = list(f.get("options") or [])

        # Bỏ qua mục rỗng không bắt buộc (VD mục "Tùy chọn 1" thừa ở cuối Form CMATH)
        if not tn and not req:
            continue

        value: str | None = None
        if "ho va ten" in tn or "ten tro giang" in tn or tn == "ho ten":
            value = ta_name
        elif "email" in tn:
            value = ta_email
        elif tn == "khoi" or "chon khoi" in tn:
            is_ol = "OL" in class_code.upper()
            cands = [f"Khối OL_{grade}", f"Khối {grade}"] if is_ol else [f"Khối {grade}"]
            value = _pick_matching_option(opts, cands)
        elif tn == "lop" or "ten lop" in tn or "ma lop" in tn:
            if ftype in {"radio", "dropdown"} and opts:
                value = _pick_matching_option(opts, [class_code, f"TX_{class_code}", f"26TX.{class_code}"])
            else:
                value = class_code
        elif "noi dung" in tn or "ten bai" in tn or "chu de" in tn:
            value = topic_title
        elif "ngay chua" in tn:
            value = review_iso
        elif "ngay ra de" in tn or "ngay giao" in tn:
            value = assigned_iso
        elif ftype == "file_upload" or "dap an" in tn or "tep" in tn or "file" in tn:
            value = str(pdf_p.resolve())

        if value is not None and str(value).strip():
            actions.append(
                {
                    "index": int(f["index"]),
                    "title": title,
                    "field_type": ftype,
                    "required": req,
                    "value": str(value),
                }
            )
        elif req:
            unmatched_required.append({"index": int(f["index"]), "title": title, "field_type": ftype})

    return {
        "ok": len(unmatched_required) == 0 and len(actions) > 0,
        "actions": actions,
        "unmatched_required": unmatched_required,
        "normalized_payload": normalized_payload,
    }


def _launch_persistent_context(playwright_obj: Any, headless: bool = True) -> Any:
    """
    Khởi chạy trình duyệt Chrome persistent context lưu phiên tại config/chrome_form_profile/.
    Thử lần lượt Chrome hệ thống -> Edge -> Chromium mặc định.
    """
    CHROME_PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    common_kwargs = {
        "user_data_dir": str(CHROME_PROFILE_DIR),
        "headless": headless,
        "locale": "vi-VN",
        "ignore_default_args": ["--enable-automation"],
        "args": [
            "--disable-blink-features=AutomationControlled",
            "--no-first-run",
            "--no-default-browser-check",
        ],
    }
    last_err: Exception | None = None
    for channel in ("chrome", "msedge", None):
        try:
            kwargs = dict(common_kwargs)
            if channel:
                kwargs["channel"] = channel
            return playwright_obj.chromium.launch_persistent_context(**kwargs)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"Không thể khởi chạy trình duyệt Playwright: {last_err}")


def _safe_page_evaluate(page: Any, script: str, default: Any = None, retries: int = 3, delay_ms: int = 400) -> Any:
    """Chạy page.evaluate an toàn khi trình duyệt đang chuyển trang (Execution context was destroyed)."""
    for attempt in range(retries):
        try:
            return page.evaluate(script)
        except Exception as exc:
            msg = str(exc).lower()
            if "execution context was destroyed" in msg or "cannot find context" in msg:
                if attempt + 1 < retries:
                    try:
                        page.wait_for_load_state("domcontentloaded", timeout=5000)
                    except Exception:
                        pass
                    try:
                        page.wait_for_timeout(delay_ms)
                    except Exception:
                        pass
                    continue
                return default
            raise
    return default


def _extract_auth_and_account(page: Any) -> tuple[bool, str]:
    """Kiểm tra trang hiện tại đã đăng nhập vào Google Form hay đang yêu cầu Sign-in."""
    url = str(page.url or "")
    if "accounts.google.com" in url:
        return False, ""
    info = _safe_page_evaluate(
        page,
        """() => {
            const bodyText = (document.body && document.body.innerText) ? document.body.innerText : '';
            const signInNeeded =
                bodyText.includes('Đăng nhập để tiếp tục') ||
                bodyText.includes('Sign in to continue') ||
                !!document.querySelector('a[href*="accounts.google.com/ServiceLogin"]');
            const itemCount = document.querySelectorAll('div[role="listitem"]').length;
            let email = '';
            const m = bodyText.match(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}/);
            if (m) email = m[0];
            return { signInNeeded, itemCount, email };
        }""",
        default={"signInNeeded": False, "itemCount": 0, "email": ""},
    )
    url = str(page.url or "")
    if "docs.google.com/forms" in url and int(info.get("itemCount") or 0) > 0 and not bool(info.get("signInNeeded")):
        return True, str(info.get("email") or "")
    return False, ""


def check_form_auth_status(form_url: str = "", headless: bool = True) -> dict[str, Any]:
    """Kiểm tra trạng thái phiên đăng nhập Google Form hiện tại."""
    from playwright.sync_api import sync_playwright

    target = str(form_url or "").strip()
    if not target:
        links = load_form_links()
        grades = links.get("grades") or {}
        first_grade = next((v for v in grades.values() if isinstance(v, dict) and (v.get("resolved_url") or v.get("url"))), {})
        target = str(first_grade.get("resolved_url") or first_grade.get("url") or "").strip()
    if not target:
        return {"ok": False, "status": "error", "error": "Chưa cấu hình URL Google Form trong config/form_links.json."}

    try:
        with sync_playwright() as p:
            ctx = _launch_persistent_context(p, headless=headless)
            try:
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                page.goto(target, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(1500)
                logged_in, email = _extract_auth_and_account(page)
                return {
                    "ok": True,
                    "status": "logged_in" if logged_in else "login_required",
                    "final_url": str(page.url),
                    "title": str(page.title()),
                    "account_email": email,
                    "profile_dir": str(CHROME_PROFILE_DIR),
                }
            finally:
                ctx.close()
    except Exception as exc:
        return {
            "ok": False,
            "status": "error",
            "error": str(exc),
            "final_url": target,
            "profile_dir": str(CHROME_PROFILE_DIR),
        }


def open_login_browser(form_url: str = "", timeout_seconds: int = 240) -> dict[str, Any]:
    """
    Mở cửa sổ Chrome có giao diện (persistent profile) tới Google Form để trợ giảng đăng nhập Google 1 lần.
    Tự động phát hiện ngay khi đăng nhập xong và vào được biểu mẫu thật.
    """
    from playwright.sync_api import sync_playwright

    target = str(form_url or "").strip()
    if not target:
        links = load_form_links()
        grades = links.get("grades") or {}
        first_grade = next((v for v in grades.values() if isinstance(v, dict) and (v.get("resolved_url") or v.get("url"))), {})
        target = str(first_grade.get("resolved_url") or first_grade.get("url") or "").strip()
    if not target:
        return {"ok": False, "status": "error", "error": "Chưa cấu hình URL Google Form trong config/form_links.json."}

    with sync_playwright() as p:
        ctx = _launch_persistent_context(p, headless=False)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(target, wait_until="domcontentloaded", timeout=45000)
            deadline = time.time() + max(30, int(timeout_seconds))
            while time.time() < deadline:
                if not ctx.pages:
                    return {"ok": False, "status": "closed", "final_url": target}
                active_page = ctx.pages[0]
                try:
                    logged_in, email = _extract_auth_and_account(active_page)
                    if logged_in:
                        active_page.wait_for_timeout(1200)
                        return {
                            "ok": True,
                            "status": "logged_in",
                            "final_url": str(active_page.url),
                            "title": str(active_page.title()),
                            "account_email": email,
                        }
                except Exception:
                    pass
                time.sleep(1.5)
            return {"ok": False, "status": "timeout", "final_url": str(page.url)}
        finally:
            try:
                ctx.close()
            except Exception:
                pass


def _inspect_page_fields(page: Any) -> dict[str, Any]:
    """Trích xuất toàn bộ câu hỏi và options (kể cả dropdown cần bấm mở) trên trang Google Form đang mở."""
    raw_meta = page.evaluate(
        """() => {
            const titleEl = document.querySelector('div[role="heading"][aria-level="1"]') || document.querySelector('title');
            const formTitle = titleEl ? titleEl.innerText.trim() : document.title;
            const bodyText = document.body ? document.body.innerText : '';
            const emailMatch = bodyText.match(/[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}/);
            const items = Array.from(document.querySelectorAll('div[role="listitem"]'));
            return {
                form_title: formTitle,
                account_email: emailMatch ? emailMatch[0] : '',
                item_count: items.length
            };
        }"""
    )

    items = page.locator('div[role="listitem"]')
    count = items.count()
    raw_items: list[dict[str, Any]] = []

    for i in range(count):
        item = items.nth(i)
        info = item.evaluate(
            """(el) => {
                const heading = el.querySelector('div[role="heading"]');
                const title = heading ? heading.innerText.trim() : '';
                const reqSpan = el.querySelector('span[aria-label*="Required"], span[aria-label*="Bắt buộc"], span[aria-label*="câu hỏi bắt buộc"]');
                const required = !!reqSpan || title.endsWith('*');
                const radios = Array.from(el.querySelectorAll('div[role="radio"]'))
                    .map(r => (r.getAttribute('data-value') || r.getAttribute('aria-label') || r.innerText || '').trim())
                    .filter(Boolean);
                const checkboxes = Array.from(el.querySelectorAll('div[role="checkbox"]'))
                    .map(c => (c.getAttribute('data-answer-value') || c.getAttribute('aria-label') || c.innerText || '').trim())
                    .filter(Boolean);
                const hasListbox = !!el.querySelector('div[role="listbox"]');
                const hasDate = !!el.querySelector('input[type="date"]');
                const hasTextarea = !!el.querySelector('textarea');
                const hasTextInput = !!el.querySelector('input[type="text"], input:not([type])');
                const txt = (el.innerText || '').toLowerCase();
                const hasFileUpload = txt.includes('thêm tệp') || txt.includes('add file') || !!el.querySelector('div[role="button"][jsname="mWZCyf"], div[role="button"][aria-label*="tệp"], div[role="button"][aria-label*="file"]');
                return {
                    title,
                    required,
                    has_radiogroup: radios.length > 0 || !!el.querySelector('div[role="radiogroup"]'),
                    has_checkbox: checkboxes.length > 0,
                    has_listbox: hasListbox,
                    has_date: hasDate,
                    has_textarea: hasTextarea,
                    has_text_input: hasTextInput,
                    has_file_upload: hasFileUpload,
                    options: radios.length ? radios : checkboxes
                };
            }"""
        )

        if info.get("has_listbox") and not info.get("options"):
            try:
                lb = item.locator('div[role="listbox"]').first
                lb.scroll_into_view_if_needed()
                lb.click(timeout=3000)
                page.wait_for_timeout(350)
                opts = page.evaluate(
                    """() => {
                        const visible = Array.from(document.querySelectorAll('div[role="option"]'))
                            .filter(o => o.offsetParent !== null);
                        return visible
                            .map(o => (o.getAttribute('data-value') || o.innerText || '').trim())
                            .filter(v => v && v !== 'Chọn' && v !== 'Choose');
                    }"""
                )
                info["options"] = list(dict.fromkeys(opts))
                page.keyboard.press("Escape")
                page.wait_for_timeout(200)
            except Exception:
                pass

        raw_items.append(info)

    return {
        "form_title": raw_meta.get("form_title", ""),
        "account_email": raw_meta.get("account_email", ""),
        "fields": parse_form_dom_items(raw_items),
    }


def inspect_form_fields(form_url: str, headless: bool = True) -> dict[str, Any]:
    """Mở Google Form trong persistent context và trích xuất đầy đủ cấu trúc câu hỏi."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        ctx = _launch_persistent_context(p, headless=headless)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(form_url, wait_until="domcontentloaded", timeout=35000)
            page.wait_for_timeout(1800)
            logged_in, email = _extract_auth_and_account(page)
            if not logged_in:
                return {
                    "ok": False,
                    "status": "login_required",
                    "form_url": form_url,
                    "final_url": str(page.url),
                    "fields": [],
                }
            meta = _inspect_page_fields(page)
            return {
                "ok": True,
                "status": "ok",
                "form_url": form_url,
                "resolved_url": str(page.url),
                "form_title": meta["form_title"],
                "account_email": meta["account_email"] or email,
                "inspected_at": datetime.now().isoformat(timespec="seconds"),
                "fields": meta["fields"],
            }
        finally:
            ctx.close()


def inspect_all_thanh_xuan_forms(headless: bool = True) -> dict[str, Any]:
    """
    Quét toàn bộ 4 Form Thanh Xuân (Khối 6, Khối 7 + THPT, Khối 8, Khối 9) và lưu vào config/form_schemas.json.
    Tái sử dụng kết quả giữa Khối 7 và THPT vì dùng chung URL.
    """
    from playwright.sync_api import sync_playwright

    links_cfg = load_form_links()
    grades_cfg = links_cfg.get("grades", {})
    schemas = load_form_schemas()
    forms_map = schemas.setdefault("forms", {})

    url_to_grades: dict[str, list[str]] = {}
    for g, info in grades_cfg.items():
        u = str(info.get("resolved_url") or info.get("url") or "").strip()
        if u:
            url_to_grades.setdefault(u, []).append(g)

    results_by_grade: dict[str, Any] = {}
    with sync_playwright() as p:
        ctx = _launch_persistent_context(p, headless=headless)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            for url, grade_list in url_to_grades.items():
                page.goto(url, wait_until="domcontentloaded", timeout=35000)
                page.wait_for_timeout(1800)
                logged_in, email = _extract_auth_and_account(page)
                if not logged_in:
                    for g in grade_list:
                        results_by_grade[g] = {
                            "ok": False,
                            "status": "login_required",
                            "form_url": url,
                            "final_url": str(page.url),
                        }
                    continue
                meta = _inspect_page_fields(page)
                resolved = str(page.url)
                for g in grade_list:
                    if g in grades_cfg and "docs.google.com/forms/" in resolved:
                        grades_cfg[g]["resolved_url"] = resolved
                    entry = {
                        "ok": True,
                        "status": "ok",
                        "grade": g,
                        "form_url": grades_cfg.get(g, {}).get("url", url),
                        "resolved_url": resolved,
                        "form_title": meta["form_title"],
                        "account_email": meta["account_email"] or email,
                        "inspected_at": datetime.now().isoformat(timespec="seconds"),
                        "fields": meta["fields"],
                    }
                    forms_map[g] = entry
                    results_by_grade[g] = entry
        finally:
            ctx.close()

    save_form_links(links_cfg)
    schemas["updated_at"] = datetime.now().isoformat(timespec="seconds")
    save_form_schemas(schemas)
    return {
        "ok": all(v.get("ok") for v in results_by_grade.values()) if results_by_grade else False,
        "grades": results_by_grade,
        "schemas_path": str(FORM_SCHEMAS_PATH),
    }


def _resolve_target_form_url(class_cfg: dict[str, Any]) -> str:
    """Ưu tiên resolved_url (tránh redirect forms.gle) theo lớp hoặc theo khối trong form_links.json."""
    links_cfg = load_form_links()
    grades_cfg = links_cfg.get("grades") or {}
    grade = str(class_cfg.get("grade") or "").strip().upper()
    if grade in {"10", "11", "12"}:
        grade = "THPT"
    g_entry = grades_cfg.get(grade) or {}

    cls_url = str(class_cfg.get("form_btvn_url") or "").strip()
    if cls_url:
        # Nếu lớp dùng đúng short URL của khối và ta đã có resolved_url tương ứng thì ưu tiên resolved_url
        if cls_url == str(g_entry.get("url") or "").strip() and g_entry.get("resolved_url"):
            return str(g_entry["resolved_url"]).strip()
        return cls_url
    return str(g_entry.get("resolved_url") or g_entry.get("url") or "").strip()


def _fill_and_verify_action(page: Any, item: Any, action: dict[str, Any]) -> dict[str, Any]:
    """Điền 1 trường vào DOM Google Form và đọc ngược lại giá trị để xác nhận độ chính xác 100%."""
    ftype = action["field_type"]
    val = str(action["value"])
    title = action["title"]

    item.scroll_into_view_if_needed()

    if ftype == "short_text":
        inp = item.locator('input[type="text"], input:not([type="hidden"]):not([type="date"])').first
        inp.click(timeout=5000)
        inp.fill(val)
        page.wait_for_timeout(100)
        actual = inp.input_value().strip()
        ok = actual == val.strip()
        return {"title": title, "field_type": ftype, "expected": val, "actual": actual, "verified": ok}

    if ftype == "paragraph":
        ta = item.locator("textarea").first
        ta.click(timeout=5000)
        ta.fill(val)
        page.wait_for_timeout(100)
        actual = ta.input_value().strip()
        ok = actual == val.strip()
        return {"title": title, "field_type": ftype, "expected": val, "actual": actual, "verified": ok}

    if ftype == "date":
        dinp = item.locator('input[type="date"]').first
        dinp.fill(val)
        page.wait_for_timeout(120)
        actual = dinp.input_value().strip()
        ok = actual == val.strip()
        return {"title": title, "field_type": ftype, "expected": val, "actual": actual, "verified": ok}

    if ftype == "radio":
        radios = item.locator('div[role="radio"]')
        rcount = radios.count()
        val_norm = _strip_accents_lower(val)
        chosen = None
        for r_idx in range(rcount):
            r = radios.nth(r_idx)
            dv = str(r.get_attribute("data-value") or r.get_attribute("aria-label") or r.inner_text() or "").strip()
            if _strip_accents_lower(dv) == val_norm:
                chosen = (r, dv)
                break
        if chosen is None:
            for r_idx in range(rcount):
                r = radios.nth(r_idx)
                dv = str(r.get_attribute("data-value") or r.get_attribute("aria-label") or r.inner_text() or "").strip()
                if val_norm in _strip_accents_lower(dv):
                    chosen = (r, dv)
                    break
        if chosen is None:
            return {"title": title, "field_type": ftype, "expected": val, "actual": "", "verified": False}
        r_loc, r_label = chosen
        r_loc.click(timeout=5000)
        page.wait_for_timeout(150)
        checked = str(r_loc.get_attribute("aria-checked") or "").lower() == "true"
        return {"title": title, "field_type": ftype, "expected": val, "actual": r_label, "verified": checked}

    if ftype == "dropdown":
        lb = item.locator('div[role="listbox"]').first
        lb.click(timeout=5000)
        page.wait_for_timeout(350)
        val_norm = _strip_accents_lower(val)
        opts = page.locator('div[role="option"]')
        matched_text = ""
        for o_idx in range(opts.count()):
            opt = opts.nth(o_idx)
            if not opt.is_visible():
                continue
            ov = str(opt.get_attribute("data-value") or opt.inner_text() or "").strip()
            if _strip_accents_lower(ov) == val_norm or val_norm in _strip_accents_lower(ov):
                opt.click(timeout=5000)
                matched_text = ov
                break
        page.wait_for_timeout(250)
        ok = bool(matched_text) and _strip_accents_lower(matched_text) in _strip_accents_lower(item.inner_text())
        return {"title": title, "field_type": ftype, "expected": val, "actual": matched_text, "verified": ok}

    if ftype == "file_upload":
        pdf_name = Path(val).name
        pdf_stem_check = Path(val).stem[:22]
        add_btn = item.locator('div[role="button"][jsname="mWZCyf"], div[role="button"], span[role="button"]').first
        add_btn.click(timeout=6000)

        picker_fr = None
        for _ in range(25):
            page.wait_for_timeout(350)
            for fr in page.frames:
                if "docs.google.com/picker" in fr.url:
                    try:
                        if fr.locator('input[type="file"]').count() > 0:
                            picker_fr = fr
                            break
                    except Exception:
                        pass
            if picker_fr is not None:
                break
        if picker_fr is None:
            return {
                "title": title,
                "field_type": ftype,
                "expected": pdf_name,
                "actual": "Không mở được Google Picker iframe",
                "verified": False,
            }

        picker_fr.locator('input[type="file"]').first.set_input_files(val)

        # Chờ file xuất hiện trên thẻ câu hỏi VÀ hết trạng thái Loading... / Đang tải...
        attached_ok = False
        last_txt = ""
        for _ in range(75):  # tối đa ~30s cho file PDF nặng
            page.wait_for_timeout(400)
            last_txt = item.inner_text()
            has_name = (pdf_name in last_txt) or (pdf_stem_check in last_txt)
            still_loading = ("Loading" in last_txt) or ("Đang tải" in last_txt)
            if has_name and not still_loading:
                attached_ok = True
                break

        if attached_ok:
            page.wait_for_timeout(700)
            last_txt = item.inner_text()
            attached_ok = ((pdf_name in last_txt) or (pdf_stem_check in last_txt)) and (
                "Loading" not in last_txt and "Đang tải" not in last_txt
            )

        return {
            "title": title,
            "field_type": ftype,
            "expected": pdf_name,
            "actual": pdf_name if attached_ok else last_txt[:160],
            "verified": attached_ok,
        }

    return {"title": title, "field_type": ftype, "expected": val, "actual": "Unsupported field_type", "verified": False}


def _collect_visible_form_alerts(page: Any) -> list[str]:
    """Đọc các thông báo lỗi validation (div[role="alert"]) đang hiện trên Google Form."""
    res = _safe_page_evaluate(
        page,
        """() => Array.from(document.querySelectorAll('div[role="alert"]'))
            .filter(el => el.offsetParent !== null && (el.innerText || '').trim().length > 0)
            .map(el => el.innerText.trim())""",
        default=[],
    )
    return res if isinstance(res, list) else []


def _is_form_submitted_page(page: Any) -> bool:
    """Kiểm tra Google Form đã chuyển sang màn hình xác nhận gửi thành công chưa."""
    if "formResponse" in str(page.url or ""):
        return True
    txt = str(
        _safe_page_evaluate(
            page,
            "() => (document.body && document.body.innerText) ? document.body.innerText : ''",
            default="",
        )
        or ""
    )
    if "formResponse" in str(page.url or ""):
        return True
    markers = (
        "Your response has been recorded",
        "Câu trả lời của bạn đã được ghi lại",
        "Submit another response",
        "Gửi phản hồi khác",
    )
    return any(m in txt for m in markers)


def submit_btvn_form(
    *,
    class_cfg: dict[str, Any],
    pdf_path: str | Path,
    topic_title: str,
    assigned_date: str,
    review_date: str = "",
    mode: str = "auto_submit",
    dry_run_browser: bool = False,
    screenshot_path: str | Path | None = None,
) -> dict[str, Any]:
    """
    Tự động điền và nộp Google Form Đáp án BTVN cho 1 lớp học.
      - mode="auto_submit": chạy nền (headless), điền 100% trường + đọc ngược DOM kiểm tra chính xác,
        sau đó tự bấm Gửi và xác nhận trang formResponse + lưu lịch sử config/form_submissions.json.
      - mode="review_before_submit": mở cửa sổ Chrome điền sẵn tất cả + highlight nút Gửi chờ TA bấm.
      - dry_run_browser=True: điền + tải file + kiểm tra DOM thật (và chụp ảnh nếu có screenshot_path),
        TUYỆT ĐỐI KHÔNG bấm Gửi (dùng để kiểm chứng an toàn).
    """
    from playwright.sync_api import sync_playwright

    form_url = _resolve_target_form_url(class_cfg)
    if not form_url:
        return {
            "success": False,
            "status": "missing_form_url",
            "error": f"Lớp {class_cfg.get('id')} (Khối {class_cfg.get('grade')}) chưa có link Google Form.",
        }

    links_cfg = load_form_links()
    payload = {
        "ta_name": links_cfg.get("ta_name", ""),
        "ta_email": links_cfg.get("ta_email", ""),
        "grade": str(class_cfg.get("grade") or ""),
        "class_code": normalize_short_class_code(str(class_cfg.get("code") or class_cfg.get("id") or "")),
        "topic_title": topic_title,
        "assigned_date": assigned_date,
        "review_date": review_date,
        "pdf_path": str(pdf_path),
    }

    # Kiểm tra payload trước khi mở trình duyệt để fail-fast
    try:
        assigned_iso = normalize_date_iso(assigned_date)
        review_iso = normalize_date_iso(review_date) if str(review_date or "").strip() else shift_iso_days(assigned_iso, 7)
        payload["assigned_date"] = assigned_iso
        payload["review_date"] = review_iso
        # Gọi thử trên list rỗng chỉ để validate payload? Không, ta validate khi có live_fields.
        if review_iso < assigned_iso:
            raise ValueError(f"Ngày chữa bài ({review_iso}) không được nhỏ hơn Ngày ra đề ({assigned_iso}).")
        if not str(topic_title or "").strip():
            raise ValueError("Thiếu Nội dung bài học để điền vào Google Form.")
        pdf_p = Path(pdf_path)
        if not pdf_p.exists() or pdf_p.suffix.lower() != ".pdf" or pdf_p.stat().st_size <= 0:
            raise ValueError(f"File PDF đáp án không hợp lệ hoặc không tồn tại: {pdf_path}")
    except Exception as exc:
        return {"success": False, "status": "invalid_payload", "error": str(exc)}

    headless = bool(dry_run_browser or mode == "auto_submit")

    with sync_playwright() as p:
        ctx = _launch_persistent_context(p, headless=headless)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(form_url, wait_until="domcontentloaded", timeout=35000)
            page.wait_for_timeout(1800)

            logged_in, account_email = _extract_auth_and_account(page)
            if not logged_in:
                return {
                    "success": False,
                    "status": "login_required",
                    "form_url": form_url,
                    "error": "Phiên đăng nhập Google Form đã hết hạn. Hãy bấm 'Đăng nhập Google Form' 1 lần.",
                }

            meta = _inspect_page_fields(page)
            mapped = map_submission_to_form_fields(meta["fields"], payload)
            if not mapped["ok"]:
                return {
                    "success": False,
                    "status": "unmatched_fields",
                    "form_url": form_url,
                    "unmatched_required": mapped["unmatched_required"],
                    "error": f"Có trường bắt buộc chưa ánh xạ được: {[x['title'] for x in mapped['unmatched_required']]}",
                }

            items = page.locator('div[role="listitem"]')
            verifications: list[dict[str, Any]] = []
            for act in mapped["actions"]:
                v = _fill_and_verify_action(page, items.nth(act["index"]), act)
                verifications.append(v)

            failed_checks = [v for v in verifications if not v["verified"]]
            alerts = _collect_visible_form_alerts(page)

            if screenshot_path:
                sp = Path(screenshot_path)
                sp.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(sp), full_page=True)

            if failed_checks or alerts:
                return {
                    "success": False,
                    "status": "verification_failed",
                    "form_url": str(page.url),
                    "form_title": meta["form_title"],
                    "account_email": meta["account_email"] or account_email,
                    "verifications": verifications,
                    "failed_checks": failed_checks,
                    "alerts": alerts,
                    "error": "Dừng tự động nộp vì kiểm tra DOM phát hiện trường chưa khớp hoặc có cảnh báo validation.",
                }

            norm_p = mapped["normalized_payload"]
            base_result = {
                "success": True,
                "class_id": str(class_cfg.get("id") or ""),
                "class_code": norm_p["class_code"],
                "grade": str(class_cfg.get("grade") or ""),
                "form_url": str(page.url),
                "form_title": meta["form_title"],
                "account_email": meta["account_email"] or account_email,
                "topic_title": norm_p["topic_title"],
                "assigned_date": norm_p["assigned_date"],
                "review_date": norm_p["review_date"],
                "pdf_name": norm_p["pdf_name"],
                "pdf_path": norm_p["pdf_path"],
                "verifications": verifications,
                "verified_count": len(verifications),
            }

            if dry_run_browser:
                return {**base_result, "status": "dry_run_verified", "mode": "dry_run_browser"}

            submit_btn = page.locator('div[role="button"][jsname="M2UYVd"]').first
            if submit_btn.count() == 0:
                submit_btn = page.locator('div[role="button"]:has-text("Submit"), div[role="button"]:has-text("Gửi")').first

            if mode == "review_before_submit":
                try:
                    submit_btn.scroll_into_view_if_needed()
                    submit_btn.evaluate("el => { el.style.outline = '4px solid #10b981'; el.style.outlineOffset = '3px'; }")
                except Exception:
                    pass
                deadline = time.time() + 180
                submitted_by_user = False
                while time.time() < deadline:
                    if not ctx.pages:
                        break
                    try:
                        if _is_form_submitted_page(page):
                            submitted_by_user = True
                            break
                    except Exception:
                        break
                    time.sleep(1.0)
                if submitted_by_user:
                    rec = record_form_submission({**base_result, "status": "submitted", "mode": "review_before_submit"})
                    return {**base_result, "status": "submitted", "mode": "review_before_submit", "record": rec}
                return {**base_result, "status": "pending_review", "mode": "review_before_submit"}

            # mode == "auto_submit": tất cả trường bắt buộc + file PDF đã qua kiểm tra đọc ngược 100%
            submit_btn.scroll_into_view_if_needed()
            submit_btn.click(timeout=8000)

            submitted_ok = False
            for _ in range(40):
                page.wait_for_timeout(500)
                if _is_form_submitted_page(page):
                    submitted_ok = True
                    break
                post_alerts = _collect_visible_form_alerts(page)
                if post_alerts:
                    return {
                        **base_result,
                        "success": False,
                        "status": "validation_error",
                        "alerts": post_alerts,
                        "error": f"Google Form báo lỗi khi gửi: {'; '.join(post_alerts)}",
                    }

            if not submitted_ok:
                return {
                    **base_result,
                    "success": False,
                    "status": "submit_unconfirmed",
                    "error": "Đã bấm Gửi nhưng chưa thấy trang xác nhận formResponse sau 20 giây.",
                }

            rec = record_form_submission({**base_result, "status": "submitted", "mode": "auto_submit"})
            return {**base_result, "status": "submitted", "mode": "auto_submit", "record": rec}
        finally:
            try:
                ctx.close()
            except Exception:
                pass


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="CMATH Google Form Automation Helper")
    parser.add_argument("--status", action="store_true", help="Kiểm tra trạng thái đăng nhập Google Form")
    parser.add_argument("--login", action="store_true", help="Mở Chrome persistent để đăng nhập Google Form 1 lần")
    parser.add_argument("--inspect-all", action="store_true", help="Quét câu hỏi cả 4 Form Thanh Xuân")
    parser.add_argument("--headed", action="store_true", help="Hiển thị cửa sổ trình duyệt khi quét/kiểm tra")
    parser.add_argument("--timeout", type=int, default=240, help="Thời gian chờ đăng nhập (giây)")
    args = parser.parse_args()

    if args.login:
        res = open_login_browser(timeout_seconds=args.timeout)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    if args.inspect_all:
        res = inspect_all_thanh_xuan_forms(headless=not args.headed)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    res = check_form_auth_status(headless=not args.headed)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
