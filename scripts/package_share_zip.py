#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Đóng gói CMATH TA Automation Hub thành file .zip sạch để gửi cho bạn bè/đồng nghiệp dùng ngay:
  - Giữ nguyên: toàn bộ scripts/, style_bank/ (21 mẫu đáp án), templates/, config/comment_templates.json,
    và config/client_secret.json (OAuth App dùng chung để bạn bè chỉ cần bấm Đăng nhập Google).
  - Kèm sẵn config/form_links.json đã làm sạch tên/email cá nhân (giữ link Form các khối nếu có).
  - Tuyệt đối loại bỏ: google_token.json, .env, antigravity_bridge.json, chrome_form_profile/,
    classes.json, form_schemas.json, form_submissions.json, output/*.pdf, .git/, tasks/, dist/.
"""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT_DIR / "dist"
ZIP_PATH = DIST_DIR / "CMATH_TA_Hub_Share.zip"
ZIP_TOP = "CMATH_TA_Automation_Hub"

ROOT_FILES = [
    "Chay_App_Tro_Giang.bat",
    "Chay_Giao_Dien_Web.bat",
    "Tao_Shortcut_Desktop.bat",
    "README.md",
    "GEMINI.md",
    "requirements.txt",
    ".env.example",
    ".gitignore",
]

INCLUDE_DIRS = [
    "scripts",
    "templates",
    "style_bank",
    ".agents",
]

FORBIDDEN_ARCHIVE_FRAGMENTS = (
    "google_token.json",
    "antigravity_bridge.json",
    "chrome_form_profile",
    "config/classes.json",
    "config/form_schemas.json",
    "config/form_submissions.json",
    "/.env",
)


def _should_skip(rel_posix: str) -> bool:
    parts = rel_posix.split("/")
    if any(p in {"__pycache__", ".git", "node_modules"} for p in parts):
        return True
    if rel_posix.endswith((".pyc", ".pyo", ".log")):
        return True
    return False


def _collect_local_sensitive_strings() -> list[str]:
    """Đọc các giá trị cá nhân từ file gitignored trên máy (nếu có) để kiểm tra không lọt vào ZIP."""
    vals: list[str] = []
    token_p = ROOT_DIR / "config" / "google_token.json"
    if token_p.exists():
        try:
            tk = json.loads(token_p.read_text(encoding="utf-8"))
            for k in ("email", "refresh_token", "access_token"):
                v = str(tk.get(k) or "").strip()
                if len(v) >= 6:
                    vals.append(v)
        except Exception:
            pass
    fl_p = ROOT_DIR / "config" / "form_links.json"
    if fl_p.exists():
        try:
            fl = json.loads(fl_p.read_text(encoding="utf-8"))
            v = str(fl.get("ta_email") or "").strip()
            if len(v) >= 5:
                vals.append(v)
        except Exception:
            pass
    cls_p = ROOT_DIR / "config" / "classes.json"
    if cls_p.exists():
        try:
            cl = json.loads(cls_p.read_text(encoding="utf-8"))
            for c in cl.get("classes", []):
                for k in ("sheet_id", "drive_folder_id"):
                    v = str(c.get(k) or "").strip()
                    if len(v) >= 12:
                        vals.append(v)
        except Exception:
            pass
    return list(dict.fromkeys(vals))


def _build_sanitized_form_links() -> str:
    src = ROOT_DIR / "config" / "form_links.json"
    if not src.exists():
        src = ROOT_DIR / "config" / "form_links.example.json"
    if not src.exists():
        return json.dumps({"campus": "Thanh Xuân", "ta_name": "", "ta_email": "", "default_mode": "auto_submit", "grades": {}}, ensure_ascii=False, indent=2) + "\n"
    data = json.loads(src.read_text(encoding="utf-8"))
    data["ta_name"] = ""
    data["ta_email"] = ""
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def package_share_zip(out_zip: Path = ZIP_PATH) -> Path:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    sensitive_strings = _collect_local_sensitive_strings()
    file_count = 0

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rf in ROOT_FILES:
            p = ROOT_DIR / rf
            if p.is_file():
                zf.write(p, f"{ZIP_TOP}/{rf}")
                file_count += 1

        for dname in INCLUDE_DIRS:
            dpath = ROOT_DIR / dname
            if not dpath.is_dir():
                continue
            for fp in sorted(dpath.rglob("*")):
                if not fp.is_file():
                    continue
                rel = fp.relative_to(ROOT_DIR).as_posix()
                if _should_skip(rel):
                    continue
                zf.write(fp, f"{ZIP_TOP}/{rel}")
                file_count += 1

        # Thư mục output/ rỗng sẵn .gitkeep
        gitkeep = ROOT_DIR / "output" / ".gitkeep"
        if gitkeep.exists():
            zf.write(gitkeep, f"{ZIP_TOP}/output/.gitkeep")
        else:
            zf.writestr(f"{ZIP_TOP}/output/.gitkeep", "")
        file_count += 1

        # Các file cấu hình chia sẻ sạch trong config/
        for cfg_name in ("comment_templates.json", "classes.example.json", "form_links.example.json", "client_secret.json"):
            cp = ROOT_DIR / "config" / cfg_name
            if cp.is_file():
                zf.write(cp, f"{ZIP_TOP}/config/{cfg_name}")
                file_count += 1
            elif cfg_name == "client_secret.json":
                print("[CANH BAO] Khong tim thay config/client_secret.json — nguoi nhan se can nap file OAuth rieng.")

        # Tạo config/form_links.json sạch tên & email cá nhân
        zf.writestr(f"{ZIP_TOP}/config/form_links.json", _build_sanitized_form_links().encode("utf-8"))
        file_count += 1

    # Kiểm tra bảo mật sau khi đóng gói
    with zipfile.ZipFile(out_zip, "r") as zf:
        names = zf.namelist()
        for name in names:
            for bad in FORBIDDEN_ARCHIVE_FRAGMENTS:
                if name.endswith(bad) or (bad != "/.env" and bad in name):
                    raise RuntimeError(f"PHAT HIEN FILE NHAY CAM TRONG ZIP: {name}")
            if sensitive_strings and Path(name).suffix.lower() in {".py", ".html", ".json", ".md", ".bat", ".tex", ".txt", ""}:
                if Path(name).name == "client_secret.json":
                    continue
                content = zf.read(name).decode("utf-8", errors="ignore")
                for secret_val in sensitive_strings:
                    if secret_val in content:
                        raise RuntimeError(f"PHAT HIEN THONG TIN CA NHAN '{secret_val}' TRONG ZIP TAI: {name}")

    size_mb = out_zip.stat().st_size / (1024 * 1024)
    print(f"[OK] Da dong goi thanh cong {file_count} file -> {out_zip} ({size_mb:.2f} MB)")
    print("[OK] Kiem tra bao mat: 0 token ca nhan, 0 email ca nhan, 0 Google Sheet ID rieng.")
    return out_zip


if __name__ == "__main__":
    package_share_zip()
