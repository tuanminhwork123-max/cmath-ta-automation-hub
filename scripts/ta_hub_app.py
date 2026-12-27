#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Desktop Web App — CMATH TA Automation Hub (Nguyễn Tuấn Minh).
Chạy cục bộ tại http://127.0.0.1:8568:
  - Tab 1: Auto Nhận Xét Google Sheets (100% thuần code, kiểm tra 4 cột BTVN, Preview trước khi ghi)
  - Tab 2: Giải Đáp Án PDF (pdfLaTeX + geometry_layout.py) & Nhân bản 1 .tex ra 3 PDF riêng cho 9HC3A/9HC2/9HC1A
  - Tab 3: Tạo Folder Buổi Mới & Push Drive chuẩn nội quy CMATH (raw binary upload cho PDF nặng từ Zalo)
  - Tab 4: Quản lý Bộ Mẫu Nhận Xét, Cấu hình 4 lớp & Kết nối Google OAuth2 1 lần
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from answer_cloner import clone_tex_for_classes  # noqa: E402
from cleanup_scheduler import (  # noqa: E402
    get_cleanup_status,
    install_windows_task,
    register_drive_published_files,
    run_scheduled_cleanup,
    uninstall_windows_task,
)
from cmath_naming import (  # noqa: E402
    build_answer_filename,
    build_notes_filename,
    build_session_folder_name,
    build_worksheet_filename,
    build_zalo_message,
    extract_drive_id,
    extract_worksheet_metadata,
    format_date_slash,
    merge_pdfs,
    sanitize_drive_name,
    sanitize_local_filename,
    shift_date_to_class_weekday,
    suggest_next_buoi,
)
from comment_engine import (  # noqa: E402
    analyze_btvn_columns,
    build_session_preview,
    discover_sessions,
    extract_core_topic,
    generate_btvn_comment,
    load_classes,
    load_templates,
    normalize_level,
    save_classes,
    save_templates,
)
from form_submitter import (  # noqa: E402
    CHROME_PROFILE_DIR,
    check_form_auth_status,
    compute_class_deadlines,
    extract_header_from_tex,
    inspect_all_thanh_xuan_forms,
    inspect_form_fields,
    load_form_links,
    load_form_schemas,
    load_form_submissions,
    map_submission_to_form_fields,
    normalize_short_class_code,
    open_login_browser,
    save_form_links,
    submit_btvn_form,
)
from gemini_solver import (  # noqa: E402
    is_antigravity_available,
    load_env_file,
    solve_to_pdf,
    sync_antigravity_bridge_from_env,
)
from google_client import GoogleWorkspaceClient  # noqa: E402
from latex_compiler import compile_tex  # noqa: E402

UI_HTML_PATH = PROJECT_ROOT / "scripts" / "ta_hub_ui.html"
OUTPUT_DIR = PROJECT_ROOT / "output"
STAGED_DIR = OUTPUT_DIR / "staged_uploads"
FORM_LINKS_PATH = PROJECT_ROOT / "config" / "form_links.json"


def load_form_links_config() -> dict[str, Any]:
    """Đọc cấu hình link Google Form BTVN Thanh Xuân theo khối (K6-K9 + THPT)."""
    if not FORM_LINKS_PATH.exists():
        return {"grades": {}}
    try:
        return json.loads(FORM_LINKS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"grades": {}}


def resolve_default_form_url(grade: str) -> str:
    """Trả về link Google Form Thanh Xuân mặc định cho khối (6, 7, 8, 9, THPT)."""
    g = str(grade or "").strip().upper()
    if g in {"10", "11", "12"}:
        g = "THPT"
    cfg = load_form_links_config()
    grades = cfg.get("grades", {}) if isinstance(cfg, dict) else {}
    entry = grades.get(g) or {}
    return str(entry.get("url") or entry.get("resolved_url") or "").strip()


def normalize_class_entry(raw: dict[str, Any]) -> dict[str, Any]:
    """Chuẩn hóa thông tin 1 lớp học (tự điền code/prefix/profile/header_subject/form_btvn_url khi thêm lớp mới)."""
    cid = str(raw.get("id", "")).strip()
    if not cid:
        raise ValueError("Mã lớp (id) không được để trống.")

    code = str(raw.get("code", "")).strip()
    if not code:
        code = re.sub(r"^(?:\d{2})?TX[._\-\s]*", "", cid, flags=re.IGNORECASE).strip() or cid

    prefix = str(raw.get("prefix", "")).strip()
    if not prefix:
        safe_code = re.sub(r"[^A-Za-z0-9_]+", "_", code).strip("_") or "LOP"
        prefix = f"TX_{safe_code}"

    grade_raw = str(raw.get("grade", "")).strip().upper()
    if grade_raw in {"10", "11", "12"}:
        grade = "THPT"
    elif grade_raw in {"6", "7", "8", "9", "THPT"}:
        grade = grade_raw
    else:
        grade = "9"

    profile = str(raw.get("profile", "")).strip()
    if profile not in {"grade9", "grade7"}:
        profile = "grade9" if grade in {"8", "9", "THPT"} else "grade7"

    subject_type = str(raw.get("subject_type", "")).strip()
    if subject_type not in {"geometry", "algebra", "mixed"}:
        subject_type = "geometry" if "HC" in code.upper() else "mixed"

    header_subject = str(raw.get("header_subject", "")).strip()
    if not header_subject:
        track = "Toán cận chuyên" if "HC" in code.upper() else "Toán chất lượng cao"
        header_subject = f"{track} - {code}"

    drive_folder_name = str(raw.get("drive_folder_name", "")).strip() or f"Tài liệu TG {code}"
    form_btvn_url = str(raw.get("form_btvn_url", "")).strip()
    if not form_btvn_url:
        form_btvn_url = resolve_default_form_url(grade)

    item = dict(raw)
    item.update(
        {
            "id": cid,
            "code": code,
            "prefix": prefix,
            "grade": grade,
            "profile": profile,
            "subject_type": subject_type,
            "group": str(raw.get("group", "")).strip() or (f"{grade}HC_KHOI" if "HC" in code.upper() else code),
            "teacher": str(raw.get("teacher", "")).strip(),
            "schedule": str(raw.get("schedule", "")).strip(),
            "sheet_id": extract_drive_id(str(raw.get("sheet_id", ""))),
            "sheet_tab": str(raw.get("sheet_tab", "")).strip() or "Trang tính1",
            "drive_folder_id": extract_drive_id(str(raw.get("drive_folder_id", ""))),
            "drive_folder_name": drive_folder_name,
            "header_subject": header_subject,
            "form_btvn_url": form_btvn_url,
        }
    )
    return item


class TAHubState:
    def __init__(self, port: int = 8568, start_cleanup_daemon: bool = True) -> None:
        self.google = GoogleWorkspaceClient(port=port)
        self.grid_cache: dict[str, list[list[str]]] = {}
        self.browser_lock = threading.Lock()
        self.session_form_submissions: list[dict[str, Any]] = []
        sync_antigravity_bridge_from_env()
        try:
            run_scheduled_cleanup()
        except Exception:
            pass
        if start_cleanup_daemon:
            def _periodic_cleanup() -> None:
                while True:
                    time.sleep(6 * 3600)
                    try:
                        run_scheduled_cleanup()
                    except Exception:
                        pass

            threading.Thread(target=_periodic_cleanup, daemon=True).start()

    def record_session_submission(self, entry: dict[str, Any]) -> dict[str, Any]:
        rec = dict(entry)
        rec.setdefault("submitted_at", datetime.now().isoformat(timespec="seconds"))
        self.session_form_submissions.insert(0, rec)
        self.session_form_submissions = self.session_form_submissions[:100]
        return rec

    def get_class(self, class_id: str) -> dict[str, Any]:
        for c in load_classes():
            if c["id"] == class_id:
                return c
        raise ValueError(f"Không tìm thấy lớp: {class_id}")


def create_handler_class(state: TAHubState) -> type[BaseHTTPRequestHandler]:
    class TAHubHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: object) -> None:
            pass

        def _send_json(self, data: dict[str, Any], status: int = 200) -> None:
            raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_html(self, html_text: str, status: int = 200) -> None:
            raw = html_text.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            return json.loads(self.rfile.read(length).decode("utf-8"))

        def _is_under_output(self, p: Path) -> bool:
            resolved = p.resolve()
            root = OUTPUT_DIR.resolve()
            return resolved == root or root in resolved.parents

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)

            if parsed.path == "/":
                self._send_html(UI_HTML_PATH.read_text(encoding="utf-8"))
                return

            if parsed.path == "/oauth2callback":
                err = qs.get("error", [""])[0]
                if err:
                    self._send_html(f"<h3>Đăng nhập Google bị hủy hoặc lỗi: {err}</h3>", status=400)
                    return
                code = qs.get("code", [""])[0]
                st = qs.get("state", [""])[0]
                try:
                    info = state.google.exchange_oauth_code(code, st)
                    email = info.get("email", "")
                    self._send_html(
                        f"<!DOCTYPE html><html lang='vi'><head><meta charset='UTF-8'/>"
                        f"<meta http-equiv='refresh' content='1;url=/?oauth=ok'/></head>"
                        f"<body style='font-family:Segoe UI;padding:30px'>"
                        f"<h2 style='color:#006a63'>Đăng nhập Google thành công ({email})!</h2>"
                        f"<p>Đang chuyển về CMATH TA Automation Hub... <a href='/?oauth=ok'>Bấm vào đây nếu không tự chuyển</a>.</p>"
                        f"</body></html>"
                    )
                except Exception as exc:
                    self._send_html(f"<h3>Lỗi xác thực Google OAuth: {exc}</h3>", status=500)
                return

            if parsed.path == "/api/bootstrap":
                load_env_file()
                sync_antigravity_bridge_from_env()
                OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
                tex_files = sorted(OUTPUT_DIR.glob("*.tex"), key=lambda p: p.stat().st_mtime, reverse=True)
                pdf_files = sorted(OUTPUT_DIR.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True)
                classes_list = load_classes()
                persisted_subs = load_form_submissions()
                self._send_json(
                    {
                        "success": True,
                        "classes": classes_list,
                        "templates": load_templates(),
                        "auth_status": state.google.get_auth_status(),
                        "has_gemini_key": bool(os.environ.get("GEMINI_API_KEY")),
                        "antigravity_available": is_antigravity_available(),
                        "form_links": load_form_links(),
                        "form_submissions": state.session_form_submissions[:50],
                        "form_deadlines": compute_class_deadlines(classes_list, persisted_subs),
                        "form_profile_ready": CHROME_PROFILE_DIR.exists(),
                        "form_schemas_ready": bool(load_form_schemas().get("forms")),
                        "cleanup_status": get_cleanup_status(),
                        "output_files": {
                            "tex": [{"name": p.name, "path": str(p.resolve())} for p in tex_files[:40]],
                            "pdf": [{"name": p.name, "path": str(p.resolve())} for p in pdf_files[:40]],
                        },
                    }
                )
                return

            if parsed.path == "/api/cleanup/status":
                self._send_json(get_cleanup_status())
                return

            if parsed.path == "/api/form/links":
                self._send_json(
                    {
                        "success": True,
                        "form_links": load_form_links(),
                        "schemas": load_form_schemas(),
                    }
                )
                return

            if parsed.path == "/api/form/history":
                classes_list = load_classes()
                persisted_subs = load_form_submissions()
                self._send_json(
                    {
                        "success": True,
                        "submissions": state.session_form_submissions[:50],
                        "deadlines": compute_class_deadlines(classes_list, persisted_subs),
                    }
                )
                return

            if parsed.path == "/assets/cmath-logo.png":
                logo_p = PROJECT_ROOT / "templates" / "assets" / "cmath-logo.png"
                if not logo_p.exists():
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                data = logo_p.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/png")
                self.send_header("Cache-Control", "public, max-age=86400")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            if parsed.path == "/api/templates":
                self._send_json({"success": True, "templates": load_templates()})
                return

            if parsed.path == "/api/pdf":
                req_p = Path(qs.get("path", [""])[0])
                if not req_p.exists() or not self._is_under_output(req_p):
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                data = req_p.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/pdf")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            if parsed.path == "/api/tex":
                req_p = Path(qs.get("path", [""])[0])
                if not req_p.exists() or not self._is_under_output(req_p):
                    self._send_json({"success": False, "error": "File .tex không hợp lệ."}, status=400)
                    return
                tex_content = req_p.read_text(encoding="utf-8", errors="replace")
                parsed_hdr = extract_header_from_tex(tex_content)
                pdf_guess = req_p.with_suffix(".pdf")
                if not pdf_guess.exists() and parsed_hdr.get("assigned_date_iso"):
                    for c in load_classes():
                        code = str(c.get("code") or "")
                        if code and code.lower() in str(parsed_hdr.get("subject_line", "")).lower():
                            cand = OUTPUT_DIR / build_answer_filename(c["prefix"], parsed_hdr["assigned_date_iso"])
                            if cand.exists():
                                pdf_guess = cand
                                break
                suggested_dates: dict[str, str] = {}
                if parsed_hdr.get("assigned_date_iso"):
                    for c in load_classes():
                        suggested_dates[c["id"]] = shift_date_to_class_weekday(
                            parsed_hdr["assigned_date_iso"], str(c.get("schedule") or "")
                        )
                self._send_json(
                    {
                        "success": True,
                        "path": str(req_p.resolve()),
                        "content": tex_content,
                        "parsed_header": parsed_hdr,
                        "suggested_dates": suggested_dates,
                        "pdf_path": str(pdf_guess.resolve()) if pdf_guess.exists() else "",
                    }
                )
                return

            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            # Raw binary upload cho PDF lớn từ Zalo (20-30MB, không tốn base64)
            if path == "/api/stage_upload":
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    raw_name = urllib.parse.unquote(self.headers.get("X-Filename", "upload.pdf"))
                    slot = sanitize_local_filename(self.headers.get("X-Slot", "file"))
                    safe_name = sanitize_local_filename(Path(raw_name).name)
                    STAGED_DIR.mkdir(parents=True, exist_ok=True)
                    dest = STAGED_DIR / f"{slot}__{safe_name}"
                    remaining = length
                    with open(dest, "wb") as f:
                        while remaining > 0:
                            chunk = self.rfile.read(min(remaining, 1024 * 1024))
                            if not chunk:
                                break
                            f.write(chunk)
                            remaining -= len(chunk)
                    self._send_json({"success": True, "path": str(dest.resolve()), "name": safe_name})
                except Exception as exc:
                    self._send_json({"success": False, "error": str(exc)}, status=500)
                return

            try:
                body = self._read_json_body()
            except Exception as exc:
                self._send_json({"success": False, "error": f"JSON body lỗi: {exc}"}, status=400)
                return

            try:
                if path == "/api/oauth/save_secret":
                    info = state.google.save_client_secret(str(body.get("raw_json", "")))
                    self._send_json({"success": True, **info})
                    return

                if path == "/api/oauth/start":
                    url = state.google.build_oauth_authorize_url(select_account=bool(body.get("select_account", False)))
                    opened = False
                    if bool(body.get("open_browser", False)):
                        try:
                            opened = bool(webbrowser.open(url))
                        except Exception:
                            opened = False
                    self._send_json({"success": True, "auth_url": url, "opened_system_browser": opened})
                    return

                if path == "/api/oauth/logout":
                    state.google.logout_oauth()
                    self._send_json({"success": True})
                    return

                if path == "/api/save_key":
                    key = str(body.get("api_key", "")).strip()
                    (PROJECT_ROOT / ".env").write_text(f'GEMINI_API_KEY="{key}"\n', encoding="utf-8")
                    os.environ["GEMINI_API_KEY"] = key
                    self._send_json({"success": True, "message": "Đã lưu GEMINI_API_KEY vào .env thành công!"})
                    return

                if path == "/api/classes/save":
                    raw_classes = body.get("classes", [])
                    cleaned = [normalize_class_entry(c) for c in raw_classes if isinstance(c, dict)]
                    if not cleaned:
                        self._send_json({"success": False, "error": "Phải giữ lại ít nhất 1 lớp học."}, status=400)
                        return
                    save_classes(cleaned)
                    self._send_json({"success": True, "classes": cleaned})
                    return

                if path == "/api/templates/save":
                    tpl = body.get("templates")
                    if not isinstance(tpl, dict) or "profiles" not in tpl:
                        self._send_json({"success": False, "error": "Cấu trúc templates không hợp lệ."}, status=400)
                        return
                    save_templates(tpl)
                    self._send_json({"success": True})
                    return

                if path == "/api/preview_sample":
                    profile = str(body.get("profile", "grade9"))
                    kn = normalize_level(str(body.get("ki_nang", "tốt")))
                    tb = normalize_level(str(body.get("trinh_bay", "tốt")))
                    raw_topic = str(body.get("raw_prev_topic", ""))
                    subject_mode = str(body.get("subject_mode", "auto"))
                    core_topic = extract_core_topic(raw_topic)

                    if "missing_str" in body or "wrong_str" in body or "done_str" in body or "right_str" in body:
                        info = analyze_btvn_columns(
                            str(body.get("done_str", "")),
                            str(body.get("right_str", "")),
                            str(body.get("wrong_str", "")),
                            str(body.get("missing_str", "")),
                        )
                        has_missing = info["has_missing"]
                        has_wrong = info["has_wrong"]
                        missing_count = info["missing_count"]
                        wrong_count = info["wrong_count"]
                        total_items = info["total_items"]
                        missing_level = info["missing_level"]
                        wrong_level = info["wrong_level"]
                    else:
                        has_missing = bool(body.get("has_missing", False))
                        has_wrong = bool(body.get("has_wrong", False))
                        missing_count = body.get("missing_count")
                        wrong_count = body.get("wrong_count")
                        total_items = body.get("total_items")
                        missing_level = None
                        wrong_level = None

                    comment = generate_btvn_comment(
                        profile_key=profile,
                        ki_nang=kn,
                        trinh_bay=tb,
                        has_missing=has_missing,
                        has_wrong=has_wrong,
                        core_topic=core_topic,
                        subject_mode=subject_mode,
                        missing_count=missing_count,
                        wrong_count=wrong_count,
                        total_items=total_items,
                    )
                    self._send_json(
                        {
                            "success": True,
                            "core_topic": core_topic,
                            "missing_count": missing_count,
                            "wrong_count": wrong_count,
                            "total_items": total_items,
                            "missing_level": missing_level,
                            "wrong_level": wrong_level,
                            "comment": comment,
                        }
                    )
                    return

                if path == "/api/sheets/sessions":
                    cls = state.get_class(str(body.get("class_id", "")))
                    force = bool(body.get("force_refresh", True))
                    if force or cls["id"] not in state.grid_cache:
                        grid = state.google.read_sheet_grid(cls["sheet_id"], cls.get("sheet_tab", "Trang tính1"))
                        state.grid_cache[cls["id"]] = grid
                    else:
                        grid = state.grid_cache[cls["id"]]
                    sessions = discover_sessions(grid)
                    self._send_json({"success": True, "sessions": sessions})
                    return

                if path == "/api/sheets/preview":
                    cls = state.get_class(str(body.get("class_id", "")))
                    grid = state.grid_cache.get(cls["id"])
                    if grid is None:
                        grid = state.google.read_sheet_grid(cls["sheet_id"], cls.get("sheet_tab", "Trang tính1"))
                        state.grid_cache[cls["id"]] = grid
                    preview = build_session_preview(
                        grid=grid,
                        header_row=int(body["header_row"]),
                        tb_col=int(body["tb_col"]),
                        class_cfg=cls,
                        topic_override=body.get("topic_override"),
                        subject_mode=str(body.get("subject_mode", "auto")),
                    )
                    self._send_json({"success": True, "preview": preview})
                    return

                if path == "/api/sheets/apply":
                    cls = state.get_class(str(body.get("class_id", "")))
                    updates = body.get("updates", [])
                    result = state.google.batch_write_empty_cells(
                        cls["sheet_id"],
                        updates,
                        verify_still_empty=True,
                    )
                    state.grid_cache.pop(cls["id"], None)
                    self._send_json({"success": True, "result": result})
                    return

                if path == "/api/solve/parse_file":
                    fname = sanitize_local_filename(Path(str(body.get("name", "upload.bin"))).name)
                    b64 = str(body.get("b64", "")).strip()
                    if not b64:
                        self._send_json({"success": False, "error": "Thiếu dữ liệu file."}, status=400)
                        return
                    with tempfile.TemporaryDirectory() as td:
                        tmp_fp = Path(td) / fname
                        tmp_fp.write_bytes(base64.b64decode(b64))
                        meta = extract_worksheet_metadata(tmp_fp, fname, load_classes())
                    self._send_json({"success": True, **meta})
                    return

                if path == "/api/solve":
                    upload_dir = OUTPUT_DIR / "solve_inputs" / f"upload_{int(time.time() * 1000)}"
                    upload_dir.mkdir(parents=True, exist_ok=True)
                    saved_files: list[Path] = []
                    for fitem in body.get("files", []):
                        fname = sanitize_local_filename(Path(fitem.get("name", "upload.bin")).name)
                        fp = upload_dir / fname
                        fp.write_bytes(base64.b64decode(fitem["b64"]))
                        saved_files.append(fp)

                    classes_all = load_classes()
                    file_meta = (
                        extract_worksheet_metadata(saved_files[0], saved_files[0].name, classes_all)
                        if saved_files
                        else {}
                    )
                    class_id = str(body.get("class_id", "")).strip() or str(file_meta.get("class_id", ""))
                    cls = state.get_class(class_id) if class_id else None
                    grade = str(cls["grade"]) if cls else str(body.get("grade", "9"))
                    assigned_date_raw = str(body.get("assigned_date", "")).strip() or str(file_meta.get("assigned_date", ""))
                    topic_title = str(body.get("topic_title", "")).strip() or str(file_meta.get("topic_title", ""))
                    btvn_list = str(body.get("btvn_list", "")).strip()
                    problem_text = str(body.get("problem_text", "")).strip()

                    header_hints: list[str] = []
                    if cls:
                        header_hints.append(f"Lớp (tham số #3 của \\MakeWorksheetHeader): {cls['header_subject']}")
                    if topic_title:
                        header_hints.append(f"Chủ đề (tham số #1 của \\MakeWorksheetHeader): {topic_title}")
                    if btvn_list:
                        header_hints.append(f"Danh sách BTVN (tham số #2 của \\MakeWorksheetHeader): {btvn_list}")
                    if assigned_date_raw:
                        header_hints.append(
                            f"Ngày giao (tham số #4 của \\MakeWorksheetHeader): {format_date_slash(assigned_date_raw)}"
                        )
                    full_problem_text = (
                        ("THÔNG TIN HEADER BẮT BUỘC:\n- " + "\n- ".join(header_hints) + "\n\n" + problem_text)
                        if header_hints
                        else problem_text
                    )

                    res = solve_to_pdf(
                        problem_text=full_problem_text,
                        input_files=saved_files,
                        grade=grade,
                        title_slug=str(body.get("out_name", "")),
                        model=str(body.get("model", "gemini-4-neon")),
                        vision_check=bool(body.get("vision_check", True)),
                    )
                    if res.get("success") and res.get("tex_path"):
                        tex_content = Path(res["tex_path"]).read_text(encoding="utf-8", errors="replace")
                        res["tex_content"] = tex_content
                        tex_hdr = extract_header_from_tex(tex_content)
                        resolved_assigned = assigned_date_raw or str(tex_hdr.get("assigned_date_iso") or "")
                        resolved_topic = topic_title or str(tex_hdr.get("topic_title") or "")
                        resolved_review = ""
                        if resolved_assigned:
                            try:
                                resolved_review = (datetime.fromisoformat(normalize_short_date := resolved_assigned if "-" in resolved_assigned else "-".join(reversed(resolved_assigned.split("/")))) + timedelta(days=7)).date().isoformat()
                            except Exception:
                                resolved_review = ""
                        res["resolved_assigned_date"] = resolved_assigned
                        res["resolved_review_date"] = resolved_review
                        res["resolved_topic_title"] = resolved_topic

                        if cls and resolved_assigned and res.get("pdf_path"):
                            official_name = build_answer_filename(cls["prefix"], resolved_assigned)
                            official_pdf = OUTPUT_DIR / official_name
                            raw_pdf = Path(res["pdf_path"])
                            try:
                                if raw_pdf.resolve() != official_pdf.resolve():
                                    shutil.copy2(raw_pdf, official_pdf)
                                    raw_pdf.unlink(missing_ok=True)
                                res["official_pdf_name"] = official_name
                                res["pdf_path"] = str(official_pdf.resolve())
                            except OSError:
                                pass
                    self._send_json(res)
                    return

                if path == "/api/recompile":
                    tex_p = Path(str(body.get("tex_path", "")))
                    if not self._is_under_output(tex_p):
                        self._send_json({"success": False, "error": "Đường dẫn .tex không hợp lệ."}, status=400)
                        return
                    tex_content = str(body.get("tex_content", ""))
                    tex_p.write_text(tex_content, encoding="utf-8")
                    comp = compile_tex(tex_p)
                    if comp.get("success") and comp.get("pdf_path"):
                        hdr = extract_header_from_tex(tex_content)
                        if hdr.get("assigned_date_iso"):
                            for c in load_classes():
                                if c.get("code") and c["code"].lower() in str(hdr.get("subject_line", "")).lower():
                                    official_name = build_answer_filename(c["prefix"], hdr["assigned_date_iso"])
                                    official_pdf = OUTPUT_DIR / official_name
                                    raw_pdf = Path(comp["pdf_path"])
                                    if raw_pdf.resolve() != official_pdf.resolve():
                                        shutil.copy2(raw_pdf, official_pdf)
                                        raw_pdf.unlink(missing_ok=True)
                                    comp["pdf_path"] = str(official_pdf.resolve())
                                    comp["official_pdf_name"] = official_name
                                    break
                    self._send_json(comp)
                    return

                if path == "/api/clone_answers":
                    src_p = Path(str(body.get("source_tex_path", "")))
                    if not src_p.exists() or not self._is_under_output(src_p):
                        self._send_json({"success": False, "error": "File .tex nguồn không hợp lệ."}, status=400)
                        return
                    targets = body.get("targets", [])
                    results = clone_tex_for_classes(src_p, targets, out_dir=OUTPUT_DIR, compile_pdf=True)
                    self._send_json({"success": True, "results": results})
                    return

                if path == "/api/drive/search_folders":
                    q = str(body.get("query", "")).strip()
                    folders = state.google.search_drive_folders(q)
                    self._send_json({"success": True, "folders": folders})
                    return

                if path == "/api/drive/suggest_next":
                    cls = state.get_class(str(body.get("class_id", "")))
                    fid = cls.get("drive_folder_id", "").strip()
                    if not fid:
                        self._send_json(
                            {
                                "success": False,
                                "error": f"Lớp {cls['id']} chưa cấu hình Google Drive Folder ID (vào Tab 4 để dán link hoặc tự tìm).",
                            },
                            status=400,
                        )
                        return
                    subfolders = state.google.list_drive_subfolders(fid)
                    next_buoi = suggest_next_buoi([f.get("name", "") for f in subfolders])
                    subfolders_sorted = sorted(subfolders, key=lambda x: x.get("modifiedTime", ""), reverse=True)
                    self._send_json(
                        {
                            "success": True,
                            "next_buoi": next_buoi,
                            "total_folders": len(subfolders),
                            "recent_folders": subfolders_sorted[:6],
                        }
                    )
                    return

                if path == "/api/drive/publish":
                    cls = state.get_class(str(body.get("class_id", "")))
                    parent_id = cls.get("drive_folder_id", "").strip()
                    if not parent_id:
                        self._send_json(
                            {
                                "success": False,
                                "error": f"Lớp {cls['id']} chưa có Google Drive Folder ID. Vào Tab 4 dán link folder của lớp rồi thử lại.",
                            },
                            status=400,
                        )
                        return

                    buoi_num = body.get("buoi_num")
                    session_date = str(body.get("session_date", "")).strip()
                    prev_hw_date = str(body.get("prev_homework_date", "")).strip()
                    topic_name = str(body.get("topic_name", "")).strip()
                    merge_ws = bool(body.get("merge_worksheet_into_notes", False))

                    folder_name = build_session_folder_name(buoi_num, session_date, topic_name)
                    folder_info = state.google.create_or_get_drive_folder(folder_name, parent_id)
                    target_folder_id = folder_info["id"]

                    uploaded: list[dict[str, Any]] = []
                    local_paths_published: list[Path] = []
                    raw_files = body.get("files")
                    if isinstance(raw_files, list) and raw_files:
                        # Luôn giữ nguyên tên gốc của từng file khi upload lên Drive
                        def _is_notes_name(name: str) -> bool:
                            low = name.lower()
                            return any(k in low for k in ("vở ghi", "vo ghi", "vở_ghi", "voghi"))

                        def _is_answer_name(name: str) -> bool:
                            low = name.lower()
                            return any(k in low for k in ("đáp án", "dap an", "đáp_án", "dap_an"))

                        ws_first: Path | None = None
                        if merge_ws:
                            for fitem in raw_files:
                                p_cand = Path(fitem.get("path", ""))
                                oname = str(fitem.get("orig_name") or p_cand.name)
                                if p_cand.exists() and not _is_notes_name(oname) and not _is_answer_name(oname):
                                    ws_first = p_cand
                                    break

                        used_names: dict[str, int] = {}
                        for fitem in raw_files:
                            p_src = Path(fitem.get("path", ""))
                            if not p_src.exists():
                                continue
                            orig_name = str(fitem.get("orig_name") or p_src.name)
                            target_name = sanitize_drive_name(orig_name)

                            if target_name in used_names:
                                used_names[target_name] += 1
                                stem, dot, ext = target_name.rpartition(".")
                                target_name = f"{stem} ({used_names[target_name]}).{ext}" if dot else f"{target_name} ({used_names[target_name]})"
                            else:
                                used_names[target_name] = 1

                            to_upload = p_src
                            local_paths_published.append(p_src)
                            if merge_ws and ws_first is not None and _is_notes_name(orig_name) and p_src != ws_first:
                                merged_path = STAGED_DIR / f"merged__{sanitize_local_filename(target_name)}"
                                merge_pdfs(ws_first, p_src, merged_path)
                                to_upload = merged_path
                                local_paths_published.append(merged_path)

                            uploaded.append(state.google.upload_file_to_folder(to_upload, target_name, target_folder_id))
                    else:
                        # Tương thích ngược kiểu 3 trường notes_path / worksheet_path / answer_path
                        notes_p = Path(body["notes_path"]) if body.get("notes_path") else None
                        ws_p = Path(body["worksheet_path"]) if body.get("worksheet_path") else None
                        ans_p = Path(body["answer_path"]) if body.get("answer_path") else None

                        if notes_p and notes_p.exists():
                            notes_name = build_notes_filename(cls["prefix"], session_date)
                            to_upload = notes_p
                            local_paths_published.append(notes_p)
                            if merge_ws and ws_p and ws_p.exists():
                                merged_path = STAGED_DIR / f"merged__{sanitize_local_filename(notes_name)}"
                                merge_pdfs(ws_p, notes_p, merged_path)
                                to_upload = merged_path
                                local_paths_published.append(merged_path)
                            uploaded.append(state.google.upload_file_to_folder(to_upload, notes_name, target_folder_id))

                        if ws_p and ws_p.exists():
                            ws_name = build_worksheet_filename(cls["prefix"], session_date)
                            local_paths_published.append(ws_p)
                            uploaded.append(state.google.upload_file_to_folder(ws_p, ws_name, target_folder_id))

                        if ans_p and ans_p.exists():
                            ans_name = build_answer_filename(cls["prefix"], prev_hw_date or session_date)
                            local_paths_published.append(ans_p)
                            uploaded.append(state.google.upload_file_to_folder(ans_p, ans_name, target_folder_id))

                    cleanup_reg = register_drive_published_files(
                        class_id=cls["id"],
                        class_prefix=cls["prefix"],
                        folder_name=folder_name,
                        folder_url=str(folder_info.get("webViewLink") or ""),
                        local_paths=local_paths_published,
                        assigned_date=prev_hw_date or session_date,
                    )
                    zalo_msg = build_zalo_message(session_date, prev_hw_date)
                    self._send_json(
                        {
                            "success": True,
                            "folder": folder_info,
                            "uploaded": uploaded,
                            "zalo_message": zalo_msg,
                            "cleanup_registered": cleanup_reg,
                            "cleanup_status": get_cleanup_status(),
                        }
                    )
                    return

                if path == "/api/cleanup/run":
                    res_cln = run_scheduled_cleanup(dry_run=bool(body.get("dry_run", False)))
                    res_cln["cleanup_status"] = get_cleanup_status()
                    self._send_json(res_cln)
                    return

                if path == "/api/cleanup/schedule":
                    enable = bool(body.get("enable", True))
                    res_sch = install_windows_task() if enable else uninstall_windows_task()
                    res_sch["cleanup_status"] = get_cleanup_status()
                    self._send_json(res_sch)
                    return

                if path == "/api/form/links/save":
                    cfg = load_form_links()
                    if "ta_name" in body:
                        cfg["ta_name"] = str(body["ta_name"]).strip() or "Nguyễn Tuấn Minh"
                    if "ta_email" in body:
                        cfg["ta_email"] = str(body["ta_email"]).strip() or str(cfg.get("ta_email") or "")
                    if "default_mode" in body and body["default_mode"] in {"auto_submit", "review_before_submit"}:
                        cfg["default_mode"] = body["default_mode"]
                    if "auto_submit_after_render" in body:
                        cfg["auto_submit_after_render"] = bool(body["auto_submit_after_render"])
                    if isinstance(body.get("grades"), dict):
                        grades_cur = cfg.setdefault("grades", {})
                        for g_key, g_val in body["grades"].items():
                            if isinstance(g_val, dict):
                                url_val = str(g_val.get("url", "")).strip()
                                if url_val:
                                    entry = dict(grades_cur.get(g_key, {}))
                                    entry["label"] = str(g_val.get("label") or entry.get("label") or f"Thanh Xuân — Khối {g_key}").strip()
                                    if entry.get("url") != url_val:
                                        entry.pop("resolved_url", None)
                                    entry["url"] = url_val
                                    grades_cur[g_key] = entry
                    save_form_links(cfg)
                    self._send_json({"success": True, "form_links": cfg})
                    return

                if path == "/api/form/status":
                    with state.browser_lock:
                        res = check_form_auth_status(form_url=str(body.get("form_url", "")).strip())
                    self._send_json({"success": bool(res.get("ok")), **res})
                    return

                if path == "/api/form/login":
                    with state.browser_lock:
                        res = open_login_browser(
                            form_url=str(body.get("form_url", "")).strip(),
                            timeout_seconds=int(body.get("timeout", 240)),
                        )
                    self._send_json({"success": bool(res.get("ok")), **res})
                    return

                if path == "/api/form/inspect":
                    single_url = str(body.get("form_url", "")).strip()
                    with state.browser_lock:
                        res = inspect_form_fields(single_url) if single_url else inspect_all_thanh_xuan_forms()
                    self._send_json({"success": bool(res.get("ok")), **res})
                    return

                if path == "/api/form/submit":
                    cls = state.get_class(str(body.get("class_id", "")))
                    pdf_raw = str(body.get("pdf_path", "")).strip()
                    pdf_p = Path(pdf_raw)
                    if not pdf_raw or not pdf_p.exists() or not self._is_under_output(pdf_p):
                        self._send_json(
                            {"success": False, "error": "File PDF đáp án không hợp lệ hoặc không nằm trong thư mục output/."},
                            status=400,
                        )
                        return

                    topic_title = str(body.get("topic_title", "")).strip()
                    assigned_date = str(body.get("assigned_date", "")).strip()
                    review_date = str(body.get("review_date", "")).strip()
                    mode = str(body.get("mode") or load_form_links().get("default_mode") or "auto_submit").strip()
                    if mode not in {"auto_submit", "review_before_submit"}:
                        mode = "auto_submit"

                    if bool(body.get("dry_run_mapping_only", False)):
                        schemas = load_form_schemas().get("forms", {})
                        grade_key = str(cls.get("grade") or "9").upper()
                        schema_entry = schemas.get(grade_key) or {}
                        fields = schema_entry.get("fields", [])
                        if not fields:
                            self._send_json(
                                {"success": False, "error": f"Chưa có schema cho Khối {grade_key}. Hãy bấm Quét cấu trúc Form trước."},
                                status=400,
                            )
                            return
                        mapped = map_submission_to_form_fields(
                            fields,
                            {
                                "grade": grade_key,
                                "class_code": normalize_short_class_code(cls.get("code") or cls.get("id")),
                                "topic_title": topic_title,
                                "assigned_date": assigned_date,
                                "review_date": review_date,
                                "pdf_path": str(pdf_p.resolve()),
                            },
                        )
                        self._send_json({"success": bool(mapped.get("ok")), "status": "dry_run_mapping", **mapped})
                        return

                    source = str(body.get("source") or "manual").strip()
                    with state.browser_lock:
                        try:
                            res = submit_btvn_form(
                                class_cfg=cls,
                                pdf_path=pdf_p,
                                topic_title=topic_title,
                                assigned_date=assigned_date,
                                review_date=review_date,
                                mode=mode,
                                dry_run_browser=bool(body.get("dry_run_browser", False)),
                            )
                        except Exception as exc:
                            res = {
                                "success": False,
                                "status": "error",
                                "class_id": cls["id"],
                                "class_code": normalize_short_class_code(cls.get("code") or cls.get("id")),
                                "topic_title": topic_title,
                                "assigned_date": assigned_date,
                                "review_date": review_date,
                                "pdf_name": pdf_p.name,
                                "error": str(exc),
                            }

                    if not bool(body.get("dry_run_browser", False)):
                        state.record_session_submission(
                            {
                                "success": bool(res.get("success")),
                                "status": str(res.get("status") or ("submitted" if res.get("success") else "error")),
                                "source": source,
                                "class_id": cls["id"],
                                "class_code": str(res.get("class_code") or normalize_short_class_code(cls.get("code") or cls.get("id"))),
                                "topic_title": topic_title,
                                "assigned_date": str(res.get("assigned_date") or assigned_date),
                                "review_date": str(res.get("review_date") or review_date),
                                "pdf_name": pdf_p.name,
                                "error": str(res.get("error") or ""),
                            }
                        )
                    classes_list = load_classes()
                    persisted_subs = load_form_submissions()
                    res["deadlines"] = compute_class_deadlines(classes_list, persisted_subs)
                    res["submissions"] = state.session_form_submissions[:50]
                    self._send_json(res, status=200 if res.get("success") else 400)
                    return

                self.send_error(HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._send_json({"success": False, "error": str(exc)}, status=500)

    return TAHubHandler


def build_server(host: str = "127.0.0.1", port: int = 8568) -> ThreadingHTTPServer:
    state = TAHubState(port=port)
    handler_cls = create_handler_class(state)
    return ThreadingHTTPServer((host, port), handler_cls)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    port = int(os.environ.get("PORT", "8568"))
    url = f"http://127.0.0.1:{port}"
    try:
        server = build_server("127.0.0.1", port)
    except OSError:
        print(f"CMATH TA Automation Hub dang chay san tai: {url} — dang mo trinh duyet...")
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        return
    print(f"CMATH TA Automation Hub dang chay tai: {url}")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nDa dung CMATH TA Automation Hub.")


if __name__ == "__main__":
    main()
