#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Đồng bộ toàn bộ các phiếu đáp án từ thư mục Google Drive 'Tài liệu TG 9HC3A'
về style_bank/raw_samples/ và tự động chạy bộ nạp kho mẫu (ingest_samples.py).
"""

from __future__ import annotations

import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from ingest_samples import RAW_SAMPLES_DIR, ingest_directory  # noqa: E402

DEFAULT_FOLDER_ID = os.environ.get("CMATH_DRIVE_FOLDER_ID", "")  # Đặt qua biến môi trường hoặc --folder-id


def nfc(text: str) -> str:
    return unicodedata.normalize("NFC", text)


def find_gdrive_bin() -> str:
    found = shutil.which("gdrive")
    if found:
        return found
    return "gdrive"


def run_gdrive_json(gdrive_bin: str, args: list[str]) -> Any:
    cmd = [gdrive_bin] + args + ["--json"]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=90,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Lỗi gdrive ({' '.join(args)}): {proc.stderr or proc.stdout}")
    out = proc.stdout.strip()
    if not out:
        return []
    start_arr = out.find("[")
    start_obj = out.find("{")
    if start_arr != -1 and (start_obj == -1 or start_arr < start_obj):
        return json.loads(out[start_arr:])
    if start_obj != -1:
        return json.loads(out[start_obj:])
    return json.loads(out)


def parse_buoi_num(folder_name: str) -> int:
    m = re.search(r"buổi\s*(\d+)", nfc(folder_name).lower())
    return int(m.group(1)) if m else 999


def is_answer_file(filename: str) -> bool:
    norm = nfc(filename).lower()
    return ("đáp án" in norm) or ("đáp_án" in norm) or ("dap an" in norm) or ("dap_an" in norm)


def sanitize_filename(name: str) -> str:
    clean = nfc(name)
    clean = re.sub(r'[<>:"/\\|?*]+', "_", clean).strip()
    return clean


def process_subfolder(gdrive_bin: str, folder: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    fid = folder["id"]
    fname = nfc(folder["name"])
    buoi_num = parse_buoi_num(fname)
    prefix = f"Buoi_{buoi_num:02d}" if buoi_num < 999 else "Khac"

    children = run_gdrive_json(gdrive_bin, ["readonly", "ls", fid, "--max", "50"])
    downloaded: list[str] = []
    all_files_meta: list[dict[str, str]] = []

    for child in children:
        cid = child["id"]
        cname = nfc(child["name"])
        cmime = child.get("mimeType", "")
        all_files_meta.append({"id": cid, "name": cname, "mimeType": cmime})

        if is_answer_file(cname):
            safe_name = sanitize_filename(cname)
            if cmime == "application/vnd.google-apps.document":
                dest = out_dir / f"{prefix}__{safe_name}.docx"
                cmd = [gdrive_bin, "readonly", "export", cid, str(dest), "--format", "docx"]
            else:
                dest = out_dir / f"{prefix}__{safe_name}"
                cmd = [gdrive_bin, "readonly", "download", cid, "--out", str(dest)]

            if not dest.exists() or dest.stat().st_size == 0:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=120,
                    check=False,
                )
                if proc.returncode != 0:
                    raise RuntimeError(f"Không tải được {cname}: {proc.stderr or proc.stdout}")
            downloaded.append(str(dest.name))

    return {
        "buoi": buoi_num,
        "folder_id": fid,
        "folder_name": fname,
        "files": all_files_meta,
        "downloaded_answers": downloaded,
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    folder_id = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_FOLDER_ID
    gdrive_bin = find_gdrive_bin()
    RAW_SAMPLES_DIR.mkdir(parents=True, exist_ok=True)

    subfolders_raw = run_gdrive_json(gdrive_bin, ["readonly", "ls", folder_id, "--max", "100"])
    subfolders = [
        f for f in subfolders_raw if f.get("mimeType") == "application/vnd.google-apps.folder"
    ]
    subfolders.sort(key=lambda x: parse_buoi_num(x.get("name", "")))

    manifest_entries: list[dict[str, Any]] = []
    total_downloaded = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        futures = [
            pool.submit(process_subfolder, gdrive_bin, sf, RAW_SAMPLES_DIR) for sf in subfolders
        ]
        for fut in concurrent.futures.as_completed(futures):
            entry = fut.result()
            manifest_entries.append(entry)
            total_downloaded += len(entry["downloaded_answers"])

    manifest_entries.sort(key=lambda x: x["buoi"])
    manifest_path = PROJECT_ROOT / "style_bank" / "drive_9hc3a_manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "root_folder_id": folder_id,
                "subfolders_count": len(manifest_entries),
                "total_answer_files": total_downloaded,
                "lessons": manifest_entries,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    ingest_summary = ingest_directory(RAW_SAMPLES_DIR)
    print(
        json.dumps(
            {
                "subfolders_scanned": len(manifest_entries),
                "answer_files_downloaded": total_downloaded,
                "manifest_path": str(manifest_path),
                "ingest_summary": ingest_summary,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
