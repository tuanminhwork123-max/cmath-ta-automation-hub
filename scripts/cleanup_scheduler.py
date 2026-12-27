#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bộ lập lịch tự động dọn dẹp file cục bộ SAU KHI ĐÃ NỘP LÊN GOOGLE DRIVE.
Nguyên tắc an toàn:
  - CHỈ xóa các file thuộc đúng lớp & buổi học đã tạo folder và push lên Google Drive.
  - Tuyệt đối KHÔNG chạm vào file của các lớp chưa nộp lên Google Drive.
  - File PDF đáp án / file staged / ảnh preview xóa sau 4 ngày kể từ lúc push Drive.
  - File mã nguồn .tex giữ lại 7 ngày rồi mới xóa.
  - Chỉ xóa file nằm chặt trong thư mục output/ (trừ .gitkeep).
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "output"
DEFAULT_LEDGER_PATH = PROJECT_ROOT / "config" / "drive_publish_ledger.json"
DEFAULT_PDF_RETENTION_DAYS = 4
DEFAULT_TEX_RETENTION_DAYS = 7
WINDOWS_TASK_NAME = "CMATH_TA_Hub_Cleanup"


def _is_safe_output_path(p: Path, output_dir: Path) -> bool:
    try:
        resolved = p.resolve()
        out_resolved = output_dir.resolve()
    except OSError:
        return False
    if resolved == out_resolved or out_resolved not in resolved.parents:
        return False
    if resolved.name == ".gitkeep":
        return False
    return True


def load_cleanup_ledger(ledger_path: Path | None = None) -> dict[str, Any]:
    lp = ledger_path or DEFAULT_LEDGER_PATH
    if not lp.exists():
        return {"entries": []}
    try:
        raw = json.loads(lp.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("entries"), list):
            return raw
    except Exception:
        pass
    return {"entries": []}


def save_cleanup_ledger(data: dict[str, Any], ledger_path: Path | None = None) -> Path:
    lp = ledger_path or DEFAULT_LEDGER_PATH
    lp.parent.mkdir(parents=True, exist_ok=True)
    lp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return lp


def _find_matching_tex_for_class_session(
    output_dir: Path,
    class_prefix: str,
    class_code: str,
    assigned_date: str,
    pdf_paths: list[Path],
) -> list[Path]:
    """
    Chỉ tìm các file .tex thực sự thuộc đúng lớp & buổi học vừa push Drive:
      1) Cùng stem với PDF được upload (nếu có <stem>.tex).
      2) Tên file kiểu {prefix}_dap_an_{dd_mm_yyyy}.tex.
      3) Hoặc trong nội dung \\MakeWorksheetHeader khớp cả class_code và ngày dd/mm/yyyy.
    """
    matches: dict[str, Path] = {}
    if not output_dir.exists():
        return []

    date_us = ""
    date_slash = ""
    m_iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", str(assigned_date or "").strip())
    if m_iso:
        yyyy, mm, dd = m_iso.group(1), m_iso.group(2), m_iso.group(3)
        date_us = f"{dd}_{mm}_{yyyy}"
        date_slash = f"{dd}/{mm}/{yyyy}"
    else:
        m_vn = re.match(r"^(\d{1,2})[/\-._](\d{1,2})[/\-._](\d{2,4})$", str(assigned_date or "").strip())
        if m_vn:
            dd, mm, yyyy = m_vn.group(1).zfill(2), m_vn.group(2).zfill(2), m_vn.group(3)
            if len(yyyy) == 2:
                yyyy = "20" + yyyy
            date_us = f"{dd}_{mm}_{yyyy}"
            date_slash = f"{dd}/{mm}/{yyyy}"

    for pdf_p in pdf_paths:
        cand = output_dir / f"{pdf_p.stem}.tex"
        if cand.exists() and cand.is_file():
            matches[str(cand.resolve()).lower()] = cand

    if class_prefix and date_us:
        expected_clone_tex = output_dir / f"{class_prefix}_dap_an_{date_us}.tex"
        if expected_clone_tex.exists() and expected_clone_tex.is_file():
            matches[str(expected_clone_tex.resolve()).lower()] = expected_clone_tex

    if class_code and date_slash:
        code_pat = re.compile(rf"(?<![A-Za-z0-9]){re.escape(class_code)}(?![A-Za-z0-9])", re.I)
        for tex_p in output_dir.glob("*.tex"):
            try:
                head = tex_p.read_text(encoding="utf-8", errors="replace")[:2500]
            except OSError:
                continue
            if date_slash in head and code_pat.search(head):
                matches[str(tex_p.resolve()).lower()] = tex_p

    return list(matches.values())


def register_drive_published_files(
    *,
    class_id: str,
    class_prefix: str,
    folder_name: str,
    folder_url: str,
    local_paths: list[Path],
    assigned_date: str = "",
    output_dir: Path | None = None,
    ledger_path: Path | None = None,
    pdf_days: int = DEFAULT_PDF_RETENTION_DAYS,
    tex_days: int = DEFAULT_TEX_RETENTION_DAYS,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Ghi nhận các file thuộc lớp & buổi vừa push Drive vào lịch dọn (PDF/preview 4 ngày, .tex 7 ngày)."""
    out_dir = (output_dir or DEFAULT_OUTPUT_DIR).resolve()
    lp = ledger_path or DEFAULT_LEDGER_PATH
    cur_now = now or datetime.now()
    class_code = class_prefix.split("_")[-1] if "_" in class_prefix else class_prefix

    tracked: dict[str, tuple[Path, str, int]] = {}
    pdf_candidates: list[Path] = []
    for raw_p in local_paths:
        p = Path(raw_p)
        if not p.exists() or not p.is_file() or not _is_safe_output_path(p, out_dir):
            continue
        ext = p.suffix.lower()
        key = str(p.resolve()).lower()
        if ext == ".tex":
            tracked[key] = (p.resolve(), "tex", tex_days)
        else:
            kind = "staged" if "staged_uploads" in p.parts else "pdf"
            tracked[key] = (p.resolve(), kind, pdf_days)
            if ext == ".pdf":
                pdf_candidates.append(p.resolve())

    # Tìm thêm file .tex cùng lớp & buổi và ảnh preview tương ứng trong output/
    matched_tex = _find_matching_tex_for_class_session(out_dir, class_prefix, class_code, assigned_date, pdf_candidates)
    previews_dir = out_dir / "previews"
    stems_for_preview: set[str] = {p.stem for p in pdf_candidates} | {p.stem for p in matched_tex}

    for tp in matched_tex:
        if _is_safe_output_path(tp, out_dir):
            tracked.setdefault(str(tp.resolve()).lower(), (tp.resolve(), "tex", tex_days))

    if previews_dir.exists() and stems_for_preview:
        for img in previews_dir.iterdir():
            if not img.is_file() or not _is_safe_output_path(img, out_dir):
                continue
            if any(img.name.startswith(st) for st in stems_for_preview):
                tracked[str(img.resolve()).lower()] = (img.resolve(), "preview", pdf_days)

    ledger = load_cleanup_ledger(lp)
    entries = ledger.get("entries", [])
    by_path: dict[str, dict[str, Any]] = {}
    for item in entries:
        k = str(item.get("path", "")).lower()
        if k and not item.get("cleaned_at"):
            by_path[k] = item

    kept_old = [item for item in entries if item.get("cleaned_at")]
    pub_iso = cur_now.isoformat(timespec="seconds")
    registered_items: list[dict[str, Any]] = []

    for key, (resolved_p, kind, days) in tracked.items():
        del_dt = cur_now + timedelta(days=days)
        rec = {
            "path": str(resolved_p),
            "name": resolved_p.name,
            "kind": kind,
            "retention_days": days,
            "class_id": class_id,
            "class_code": class_code,
            "folder_name": folder_name,
            "folder_url": folder_url,
            "published_at": pub_iso,
            "delete_after": del_dt.isoformat(timespec="seconds"),
            "cleaned_at": "",
        }
        by_path[key] = rec
        registered_items.append(rec)

    all_entries = list(by_path.values()) + kept_old[-200:]
    save_cleanup_ledger({"entries": all_entries}, lp)
    return {
        "registered_count": len(registered_items),
        "pdf_days": pdf_days,
        "tex_days": tex_days,
        "items": registered_items,
    }


def run_scheduled_cleanup(
    *,
    output_dir: Path | None = None,
    ledger_path: Path | None = None,
    dry_run: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Xóa đúng các file đã đăng ký trong ledger khi đến hạn delete_after (mặc định 4 ngày PDF, 7 ngày .tex)."""
    out_dir = (output_dir or DEFAULT_OUTPUT_DIR).resolve()
    lp = ledger_path or DEFAULT_LEDGER_PATH
    cur_now = now or datetime.now()
    ledger = load_cleanup_ledger(lp)
    entries = ledger.get("entries", [])

    deleted: list[dict[str, Any]] = []
    skipped_unexpired = 0
    errors: list[str] = []

    for item in entries:
        if item.get("cleaned_at"):
            continue
        p = Path(str(item.get("path", "")))
        if not _is_safe_output_path(p, out_dir):
            errors.append(f"Bỏ qua đường dẫn không hợp lệ ngoài output/: {p}")
            continue
        try:
            del_after = datetime.fromisoformat(str(item.get("delete_after", "")))
        except Exception:
            continue

        if cur_now < del_after:
            skipped_unexpired += 1
            continue

        if not p.exists():
            if not dry_run:
                item["cleaned_at"] = cur_now.isoformat(timespec="seconds")
                item["note"] = "already_missing"
            continue

        if dry_run:
            deleted.append({"path": str(p), "name": p.name, "kind": item.get("kind"), "class_code": item.get("class_code")})
        else:
            try:
                p.unlink()
                item["cleaned_at"] = cur_now.isoformat(timespec="seconds")
                deleted.append({"path": str(p), "name": p.name, "kind": item.get("kind"), "class_code": item.get("class_code")})
            except OSError as exc:
                errors.append(f"Không xóa được {p.name}: {exc}")

    if not dry_run and lp.exists():
        save_cleanup_ledger({"entries": entries}, lp)

    return {
        "success": len(errors) == 0,
        "dry_run": dry_run,
        "checked_at": cur_now.isoformat(timespec="seconds"),
        "deleted_count": len(deleted),
        "deleted": deleted,
        "pending_count": skipped_unexpired,
        "errors": errors,
    }


def query_windows_task_status() -> dict[str, Any]:
    """Kiểm tra task tự chạy hằng ngày trên Windows Task Scheduler."""
    if sys.platform != "win32":
        return {"supported": False, "installed": False, "task_name": WINDOWS_TASK_NAME}
    try:
        proc = subprocess.run(
            ["schtasks", "/Query", "/TN", WINDOWS_TASK_NAME],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
        return {
            "supported": True,
            "installed": proc.returncode == 0,
            "task_name": WINDOWS_TASK_NAME,
            "schedule": "09:00 hằng ngày",
        }
    except Exception as exc:
        return {"supported": True, "installed": False, "task_name": WINDOWS_TASK_NAME, "error": str(exc)}


def install_windows_task(time_hhmm: str = "09:00") -> dict[str, Any]:
    if sys.platform != "win32":
        return {"success": False, "error": "Chỉ hỗ trợ Windows Task Scheduler."}
    script_path = Path(__file__).resolve()
    cmd_str = f'"{sys.executable}" -X utf8 "{script_path}" --run'
    proc = subprocess.run(
        ["schtasks", "/Create", "/SC", "DAILY", "/ST", time_hhmm, "/TN", WINDOWS_TASK_NAME, "/TR", cmd_str, "/F"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    return {
        "success": proc.returncode == 0,
        "installed": proc.returncode == 0,
        "task_name": WINDOWS_TASK_NAME,
        "schedule": f"{time_hhmm} hằng ngày",
        "message": (proc.stdout or proc.stderr or "").strip(),
    }


def uninstall_windows_task() -> dict[str, Any]:
    if sys.platform != "win32":
        return {"success": False, "error": "Chỉ hỗ trợ Windows Task Scheduler."}
    proc = subprocess.run(
        ["schtasks", "/Delete", "/TN", WINDOWS_TASK_NAME, "/F"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=15,
    )
    return {
        "success": proc.returncode == 0 or "cannot find" in (proc.stderr or "").lower(),
        "installed": False,
        "task_name": WINDOWS_TASK_NAME,
        "message": (proc.stdout or proc.stderr or "").strip(),
    }


def get_cleanup_status(
    *,
    output_dir: Path | None = None,
    ledger_path: Path | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    out_dir = (output_dir or DEFAULT_OUTPUT_DIR).resolve()
    cur_now = now or datetime.now()
    ledger = load_cleanup_ledger(ledger_path)
    entries = ledger.get("entries", [])

    pending: list[dict[str, Any]] = []
    cleaned_count = 0
    for item in entries:
        if item.get("cleaned_at"):
            cleaned_count += 1
            continue
        p = Path(str(item.get("path", "")))
        if not p.exists() or not _is_safe_output_path(p, out_dir):
            continue
        try:
            del_dt = datetime.fromisoformat(str(item.get("delete_after", "")))
            rem_sec = (del_dt - cur_now).total_seconds()
            days_left = max(0, int((rem_sec + 86399) // 86400)) if rem_sec > 0 else 0
        except Exception:
            days_left = 0
        pending.append(
            {
                "name": item.get("name") or p.name,
                "path": str(p),
                "kind": item.get("kind", "pdf"),
                "retention_days": item.get("retention_days", DEFAULT_PDF_RETENTION_DAYS),
                "class_id": item.get("class_id", ""),
                "class_code": item.get("class_code", ""),
                "folder_name": item.get("folder_name", ""),
                "published_at": item.get("published_at", ""),
                "delete_after": item.get("delete_after", ""),
                "days_left": days_left,
            }
        )

    pending.sort(key=lambda x: (x.get("days_left", 99), x.get("name", "")))
    return {
        "success": True,
        "pdf_retention_days": DEFAULT_PDF_RETENTION_DAYS,
        "tex_retention_days": DEFAULT_TEX_RETENTION_DAYS,
        "pending_count": len(pending),
        "pending": pending[:40],
        "cleaned_count": cleaned_count,
        "windows_task": query_windows_task_status(),
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="CMATH Auto-Cleanup Scheduler (PDF 4 ngày / TeX 7 ngày sau khi push Drive)")
    parser.add_argument("--dry-run", action="store_true", help="Xem thử các file sẽ xóa mà không xóa thật")
    parser.add_argument("--run", action="store_true", help="Thực thi xóa các file đã quá hạn")
    parser.add_argument("--status", action="store_true", help="Xem danh sách file đang chờ xóa")
    parser.add_argument("--install-task", action="store_true", help="Đăng ký lịch tự dọn hằng ngày 09:00 trên Windows")
    parser.add_argument("--uninstall-task", action="store_true", help="Gỡ lịch tự dọn trên Windows")
    args = parser.parse_args()

    if args.install_task:
        print(json.dumps(install_windows_task(), ensure_ascii=False, indent=2))
        return
    if args.uninstall_task:
        print(json.dumps(uninstall_windows_task(), ensure_ascii=False, indent=2))
        return
    if args.status:
        print(json.dumps(get_cleanup_status(), ensure_ascii=False, indent=2))
        return
    res = run_scheduled_cleanup(dry_run=args.dry_run or not args.run)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
