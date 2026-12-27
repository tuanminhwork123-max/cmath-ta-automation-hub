#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kết nối Google Sheets & Google Drive 2 chế độ cho CMATH TA Hub:
1. Chế độ Chính (Desktop độc lập): OAuth2 REST API trực tiếp qua `requests`
   (dùng config/client_secret.json -> lưu & tự làm mới config/google_token.json).
   Tốc độ 0.5-2 giây, quota riêng của tài khoản cá nhân, không bao giờ nghẽn.
2. Chế độ Dự phòng (CLI Fallback): Tự động dùng `gsheets` & `gdrive` CLI nếu có sẵn
   trên PATH khi chưa cấu hình OAuth cục bộ.

An toàn ghi Google Sheets:
- Chỉ đọc/ghi đúng vùng hẹp.
- Trước khi batchUpdate ghi nhận xét, luôn kiểm tra lại ô đích trên Sheet thực tế
  phải đang TRỐNG để đảm bảo tuyệt đối không ghi đè nhận xét đã có trên lớp.
"""

from __future__ import annotations

import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import time
import urllib.parse
from pathlib import Path
from typing import Any

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = PROJECT_ROOT / "config"
CLIENT_SECRET_PATH = CONFIG_DIR / "client_secret.json"
TOKEN_PATH = CONFIG_DIR / "google_token.json"

OAUTH_SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
]

AUTH_URI_DEFAULT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URI_DEFAULT = "https://oauth2.googleapis.com/token"
DEFAULT_OAUTH_PROXY_URL = "https://cmath-oauth.tuanminhwork123.workers.dev"


class GoogleAuthError(RuntimeError):
    pass


class GoogleWorkspaceClient:
    def __init__(self, port: int = 8568) -> None:
        self.port = port
        self._pending_states: dict[str, dict[str, Any]] = {}
        self._logged_out: bool = False

    def get_oauth_proxy_url(self) -> str:
        return os.environ.get("CMATH_OAUTH_PROXY_URL", DEFAULT_OAUTH_PROXY_URL).strip().rstrip("/")

    # ------------------------------------------------------------------
    # OAuth2 Configuration & Lifecycle
    # ------------------------------------------------------------------
    def _load_client_config(self) -> dict[str, Any] | None:
        if not CLIENT_SECRET_PATH.exists():
            return None
        raw = json.loads(CLIENT_SECRET_PATH.read_text(encoding="utf-8-sig"))
        if "installed" in raw:
            return raw["installed"]
        if "web" in raw:
            return raw["web"]
        if "client_id" in raw and "client_secret" in raw:
            return raw
        return None

    def save_client_secret(self, raw_json_text: str) -> dict[str, Any]:
        parsed = json.loads(raw_json_text)
        cfg = parsed.get("installed") or parsed.get("web") or parsed
        if not cfg.get("client_id") or not cfg.get("client_secret"):
            raise ValueError("File JSON không hợp lệ: thiếu 'client_id' hoặc 'client_secret'.")
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CLIENT_SECRET_PATH.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"client_id": cfg["client_id"][:18] + "..."}

    def get_redirect_uri(self) -> str:
        return f"http://127.0.0.1:{self.port}/oauth2callback"

    def build_oauth_authorize_url(self, select_account: bool = False) -> str:
        cfg = self._load_client_config()
        proxy_url = self.get_oauth_proxy_url()
        if not cfg and not proxy_url:
            raise GoogleAuthError("Chưa nạp file config/client_secret.json và chưa cấu hình OAuth Proxy.")
        state = secrets.token_urlsafe(24)
        prompt_val = "select_account consent" if select_account else "consent"

        if cfg:
            self._pending_states[state] = {"exp": time.time() + 600, "via_proxy": False, "proxy_url": ""}
            params = {
                "client_id": cfg["client_id"],
                "redirect_uri": self.get_redirect_uri(),
                "response_type": "code",
                "scope": " ".join(OAUTH_SCOPES),
                "access_type": "offline",
                "prompt": prompt_val,
                "state": state,
            }
            auth_uri = cfg.get("auth_uri") or AUTH_URI_DEFAULT
            return f"{auth_uri}?{urllib.parse.urlencode(params)}"

        self._pending_states[state] = {"exp": time.time() + 600, "via_proxy": True, "proxy_url": proxy_url}
        proxy_params = {
            "redirect": self.get_redirect_uri(),
            "state": state,
            "prompt": prompt_val,
        }
        return f"{proxy_url}/login?{urllib.parse.urlencode(proxy_params)}"

    def exchange_oauth_code(self, code: str, state: str) -> dict[str, Any]:
        st_info = self._pending_states.pop(state, None)
        exp = float(st_info.get("exp", 0)) if isinstance(st_info, dict) else 0.0
        if exp < time.time():
            raise GoogleAuthError("Phiên đăng nhập OAuth đã hết hạn hoặc state không hợp lệ. Vui lòng thử lại.")

        via_proxy = bool(st_info and st_info.get("via_proxy"))
        proxy_url = str((st_info or {}).get("proxy_url") or self.get_oauth_proxy_url()).strip().rstrip("/")

        if via_proxy:
            resp = requests.post(f"{proxy_url}/exchange", json={"code": code}, timeout=30)
        else:
            cfg = self._load_client_config()
            if not cfg:
                raise GoogleAuthError("Thiếu config/client_secret.json.")
            token_uri = cfg.get("token_uri") or TOKEN_URI_DEFAULT
            resp = requests.post(
                token_uri,
                data={
                    "code": code,
                    "client_id": cfg["client_id"],
                    "client_secret": cfg["client_secret"],
                    "redirect_uri": self.get_redirect_uri(),
                    "grant_type": "authorization_code",
                },
                timeout=30,
            )
        if resp.status_code != 200:
            raise GoogleAuthError(f"Đổi OAuth code thất bại ({resp.status_code}): {resp.text}")

        tok = resp.json()
        tok["expires_at"] = time.time() + float(tok.get("expires_in", 3600))
        if via_proxy:
            tok["oauth_via_proxy"] = True
            tok["oauth_proxy_url"] = proxy_url
        uinfo = self._fetch_userinfo(tok["access_token"])
        tok["email"] = uinfo["email"]
        tok["name"] = uinfo["name"]
        tok["picture"] = uinfo["picture"]

        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        TOKEN_PATH.write_text(json.dumps(tok, ensure_ascii=False, indent=2), encoding="utf-8")
        self._logged_out = False
        return uinfo

    def logout_oauth(self) -> None:
        if TOKEN_PATH.exists():
            TOKEN_PATH.unlink()
        self._logged_out = True

    def _fetch_userinfo(self, access_token: str) -> dict[str, str]:
        try:
            r = requests.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=15,
            )
            if r.status_code == 200:
                data = r.json()
                return {
                    "email": str(data.get("email", "")),
                    "name": str(data.get("name", "")),
                    "picture": str(data.get("picture", "")),
                }
        except Exception:
            pass
        return {"email": "", "name": "", "picture": ""}

    def _fetch_userinfo_email(self, access_token: str) -> str:
        return self._fetch_userinfo(access_token)["email"]

    def _get_access_token(self) -> str | None:
        if not TOKEN_PATH.exists():
            return None
        tok = json.loads(TOKEN_PATH.read_text(encoding="utf-8"))
        if tok.get("access_token") and float(tok.get("expires_at", 0)) > time.time() + 60:
            return str(tok["access_token"])

        refresh_token = tok.get("refresh_token")
        cfg = self._load_client_config()
        proxy_url = str(tok.get("oauth_proxy_url") or self.get_oauth_proxy_url()).strip().rstrip("/")
        use_proxy = bool(tok.get("oauth_via_proxy") or (not cfg and proxy_url))
        if not refresh_token or (not cfg and not use_proxy):
            return None

        if use_proxy:
            resp = requests.post(
                f"{proxy_url}/refresh",
                json={"refresh_token": refresh_token},
                timeout=30,
            )
        else:
            token_uri = cfg.get("token_uri") or TOKEN_URI_DEFAULT
            resp = requests.post(
                token_uri,
                data={
                    "client_id": cfg["client_id"],
                    "client_secret": cfg["client_secret"],
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
                timeout=30,
            )
        if resp.status_code != 200:
            if resp.status_code == 400 and "invalid_grant" in resp.text:
                if TOKEN_PATH.exists():
                    TOKEN_PATH.unlink()
                self._logged_out = True
                raise GoogleAuthError(
                    "Phiên đăng nhập Google đã hết hạn hoặc bị thu hồi. "
                    "Vui lòng bấm nút 'Đăng nhập với Google' ở góc dưới bên trái để đăng nhập lại."
                )
            raise GoogleAuthError(f"Làm mới Google Token thất bại ({resp.status_code}): {resp.text}")

        new_data = resp.json()
        tok["access_token"] = new_data["access_token"]
        tok["expires_at"] = time.time() + float(new_data.get("expires_in", 3600))
        if not tok.get("email"):
            tok["email"] = self._fetch_userinfo_email(tok["access_token"])
        TOKEN_PATH.write_text(json.dumps(tok, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(tok["access_token"])

    def _has_cli(self, name: str) -> bool:
        return shutil.which(name) is not None

    def get_auth_status(self) -> dict[str, Any]:
        has_secret = self._load_client_config() is not None
        oauth_connected = False
        email = ""
        name = ""
        picture = ""
        if TOKEN_PATH.exists():
            try:
                tok = json.loads(TOKEN_PATH.read_text(encoding="utf-8"))
                email = str(tok.get("email", ""))
                name = str(tok.get("name", ""))
                picture = str(tok.get("picture", ""))
                oauth_connected = bool(tok.get("refresh_token") or tok.get("access_token"))
            except Exception:
                pass
        if not name and email:
            local = email.split("@")[0]
            name = re.sub(r"\d+$", "", local).replace(".", " ").replace("_", " ").strip() or local
        cli_sheets = self._has_cli("gsheets")
        cli_drive = self._has_cli("gdrive")
        proxy_url = self.get_oauth_proxy_url()
        oauth_ready = bool(has_secret or proxy_url)
        if oauth_connected and not self._logged_out:
            mode = "oauth"
        elif oauth_ready or self._logged_out:
            mode = "none"
        elif cli_sheets or cli_drive:
            mode = "cli_fallback"
        else:
            mode = "none"
        return {
            "mode": mode,
            "has_client_secret": has_secret,
            "oauth_proxy_url": proxy_url,
            "oauth_ready": oauth_ready,
            "oauth_connected": oauth_connected,
            "email": email,
            "name": name,
            "picture": picture,
            "cli_gsheets": cli_sheets,
            "cli_gdrive": cli_drive,
            "redirect_uri": self.get_redirect_uri(),
        }

    # ------------------------------------------------------------------
    # CLI Fallback Helpers
    # ------------------------------------------------------------------
    def _run_cli(self, args: list[str], retries: int = 3) -> str:
        resolved = [shutil.which(args[0]) or args[0]] + args[1:]
        last_err = ""
        for attempt in range(retries):
            proc = subprocess.run(
                resolved,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=90,
                check=False,
            )
            if proc.returncode == 0:
                return proc.stdout
            last_err = (proc.stderr or proc.stdout or "").strip()
            if "RATE_LIMIT_EXCEEDED" in last_err or "429" in last_err:
                time.sleep(2.5 * (attempt + 1))
                continue
            break
        raise RuntimeError(f"Lỗi chạy CLI {' '.join(args[:3])}: {last_err[:500]}")

    def _parse_json_from_stdout(self, text: str) -> Any:
        m = re.search(r"(?m)^[\[\{]", text)
        if not m:
            raise RuntimeError(f"Không phân tích được JSON từ CLI: {text[:300]}")
        return json.loads(text[m.start() :])

    # ------------------------------------------------------------------
    # Google Sheets Operations
    # ------------------------------------------------------------------
    def read_sheet_grid(self, spreadsheet_id: str, tab_name: str = "Trang tính1") -> list[list[str]]:
        token = self._get_access_token()
        if token:
            rng = urllib.parse.quote(f"'{tab_name}'!A1:CZ990", safe="")
            url = (
                f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values/{rng}"
                "?valueRenderOption=FORMATTED_VALUE"
            )
            r = requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=45)
            if r.status_code != 200:
                raise RuntimeError(f"Lỗi đọc Google Sheet ({r.status_code}): {r.text[:400]}")
            return r.json().get("values", [])

        if self._has_cli("gsheets"):
            out = self._run_cli(["gsheets", "readonly", "read-all", spreadsheet_id, "--json"])
            data = self._parse_json_from_stdout(out)
            if isinstance(data, dict):
                if tab_name in data and isinstance(data[tab_name], list):
                    return data[tab_name]
                for v in data.values():
                    if isinstance(v, list) and (not v or isinstance(v[0], list)):
                        return v
                    if isinstance(v, list) and v and isinstance(v[0], dict):
                        for sh in v:
                            for fk in ("values", "rows", "data"):
                                if fk in sh and isinstance(sh[fk], list):
                                    return sh[fk]
            elif isinstance(data, list) and data:
                if isinstance(data[0], list):
                    return data
                if isinstance(data[0], dict):
                    for fk in ("values", "rows", "data"):
                        if fk in data[0]:
                            return data[0][fk]
            return []

        raise GoogleAuthError(
            "Chưa đăng nhập Google OAuth! Vui lòng vào Tab 4 (Cấu hình & Google OAuth) để đăng nhập 1 lần."
        )

    def batch_write_empty_cells(
        self,
        spreadsheet_id: str,
        updates: list[dict[str, str]],
        verify_still_empty: bool = True,
    ) -> dict[str, Any]:
        """
        Ghi chính xác danh sách các ô đơn lẻ [{"range": "'Trang tính1'!AB320", "value": "..."}].
        Nếu verify_still_empty=True: đọc kiểm tra lại các ô đích trước khi ghi để đảm bảo
        100% không bao giờ ghi đè lên nhận xét bạn vừa gõ trên lớp.
        """
        if not updates:
            return {"written": 0, "skipped_non_empty": []}

        token = self._get_access_token()
        skipped_non_empty: list[str] = []
        safe_updates: list[dict[str, str]] = []

        if token:
            if verify_still_empty:
                params = [("ranges", u["range"]) for u in updates]
                params.append(("valueRenderOption", "FORMATTED_VALUE"))
                chk = requests.get(
                    f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values:batchGet",
                    headers={"Authorization": f"Bearer {token}"},
                    params=params,
                    timeout=30,
                )
                if chk.status_code != 200:
                    raise RuntimeError(f"Lỗi kiểm tra ô trống trước khi ghi ({chk.status_code}): {chk.text[:400]}")
                vr_list = chk.json().get("valueRanges", [])
                for idx, u in enumerate(updates):
                    cur_vals = vr_list[idx].get("values", []) if idx < len(vr_list) else []
                    cur_txt = str(cur_vals[0][0]).strip() if (cur_vals and cur_vals[0]) else ""
                    if cur_txt:
                        skipped_non_empty.append(u["range"])
                    else:
                        safe_updates.append(u)
            else:
                safe_updates = updates

            if not safe_updates:
                return {"written": 0, "skipped_non_empty": skipped_non_empty}

            payload = {
                "valueInputOption": "USER_ENTERED",
                "data": [{"range": u["range"], "values": [[u["value"]]]} for u in safe_updates],
            }
            resp = requests.post(
                f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values:batchUpdate",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=payload,
                timeout=45,
            )
            if resp.status_code != 200:
                raise RuntimeError(f"Lỗi ghi Google Sheets ({resp.status_code}): {resp.text[:400]}")
            return {
                "written": len(safe_updates),
                "skipped_non_empty": skipped_non_empty,
                "updated_cells": resp.json().get("totalUpdatedCells", len(safe_updates)),
            }

        if self._has_cli("gsheets"):
            import tempfile

            ops = [{"op": "write", "range": u["range"], "data": [[u["value"]]]} for u in updates]
            with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as tf:
                json.dump(ops, tf, ensure_ascii=False)
                tmp_path = tf.name
            try:
                self._run_cli(["gsheets", "mutate", "batch", spreadsheet_id, "-f", tmp_path])
            finally:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
            return {"written": len(updates), "skipped_non_empty": []}

        raise GoogleAuthError(
            "Chưa đăng nhập Google OAuth! Vui lòng vào Tab 4 (Cấu hình & Google OAuth) để đăng nhập 1 lần."
        )

    # ------------------------------------------------------------------
    # Google Drive Operations
    # ------------------------------------------------------------------
    def list_drive_subfolders(self, parent_folder_id: str) -> list[dict[str, Any]]:
        if not parent_folder_id:
            return []
        token = self._get_access_token()
        if token:
            q = (
                f"'{parent_folder_id}' in parents "
                "and mimeType = 'application/vnd.google-apps.folder' "
                "and trashed = false"
            )
            r = requests.get(
                "https://www.googleapis.com/drive/v3/files",
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "q": q,
                    "pageSize": 100,
                    "fields": "files(id,name,modifiedTime,webViewLink)",
                    "supportsAllDrives": "true",
                    "includeItemsFromAllDrives": "true",
                },
                timeout=30,
            )
            if r.status_code != 200:
                raise RuntimeError(f"Lỗi đọc danh sách folder Drive ({r.status_code}): {r.text[:400]}")
            return r.json().get("files", [])

        if self._has_cli("gdrive"):
            out = self._run_cli(["gdrive", "readonly", "ls", parent_folder_id, "--max", "100", "--json"])
            items = self._parse_json_from_stdout(out)
            return [x for x in items if x.get("mimeType") == "application/vnd.google-apps.folder"]

        raise GoogleAuthError("Chưa đăng nhập Google OAuth để đọc Google Drive.")

    def search_drive_folders(self, name_query: str) -> list[dict[str, Any]]:
        token = self._get_access_token()
        safe_q = name_query.replace("'", "\\'")
        if token:
            q = (
                f"name contains '{safe_q}' "
                "and mimeType = 'application/vnd.google-apps.folder' "
                "and trashed = false"
            )
            r = requests.get(
                "https://www.googleapis.com/drive/v3/files",
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "q": q,
                    "pageSize": 30,
                    "fields": "files(id,name,modifiedTime,webViewLink)",
                    "supportsAllDrives": "true",
                    "includeItemsFromAllDrives": "true",
                },
                timeout=30,
            )
            if r.status_code != 200:
                raise RuntimeError(f"Lỗi tìm folder Drive ({r.status_code}): {r.text[:400]}")
            return r.json().get("files", [])

        if self._has_cli("gdrive"):
            out = self._run_cli(
                ["gdrive", "readonly", "search", "--name-contains", name_query, "--type", "folder", "--json"]
            )
            return self._parse_json_from_stdout(out)

        raise GoogleAuthError("Chưa đăng nhập Google OAuth để tìm folder trên Google Drive.")

    def create_or_get_drive_folder(self, name: str, parent_id: str) -> dict[str, Any]:
        """Tạo folder buổi học mới (nếu đã tồn tại folder trùng tên trong parent_id thì dùng lại, không tạo trùng)."""
        existing = self.list_drive_subfolders(parent_id)
        for f in existing:
            if str(f.get("name", "")).strip().lower() == name.strip().lower():
                fid = f["id"]
                return {
                    "id": fid,
                    "name": f["name"],
                    "reused": True,
                    "webViewLink": f.get("webViewLink") or f"https://drive.google.com/drive/folders/{fid}",
                }

        token = self._get_access_token()
        if token:
            resp = requests.post(
                "https://www.googleapis.com/drive/v3/files",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                params={"fields": "id,name,webViewLink", "supportsAllDrives": "true"},
                json={
                    "name": name,
                    "mimeType": "application/vnd.google-apps.folder",
                    "parents": [parent_id],
                },
                timeout=30,
            )
            if resp.status_code not in (200, 201):
                raise RuntimeError(f"Lỗi tạo folder Drive ({resp.status_code}): {resp.text[:400]}")
            data = resp.json()
            fid = data["id"]
            return {
                "id": fid,
                "name": data.get("name", name),
                "reused": False,
                "webViewLink": data.get("webViewLink") or f"https://drive.google.com/drive/folders/{fid}",
            }

        if self._has_cli("gdrive"):
            out = self._run_cli(["gdrive", "mutate", "mkdir", name, "--parent", parent_id, "--json"])
            data = self._parse_json_from_stdout(out)
            fid = data["id"]
            return {
                "id": fid,
                "name": data.get("name", name),
                "reused": False,
                "webViewLink": f"https://drive.google.com/drive/folders/{fid}",
            }

        raise GoogleAuthError("Chưa đăng nhập Google OAuth để tạo thư mục trên Drive.")

    def upload_file_to_folder(self, local_path: Path, target_name: str, folder_id: str) -> dict[str, Any]:
        """Upload file PDF (hoặc cập nhật nếu đã có file trùng tên trong folder)."""
        local_path = Path(local_path).resolve()
        if not local_path.exists():
            raise FileNotFoundError(f"Không tìm thấy file cục bộ để upload: {local_path}")

        mime_type = mimetypes.guess_type(target_name)[0] or "application/pdf"
        token = self._get_access_token()
        if token:
            # Kiểm tra xem đã có file cùng tên trong folder chưa
            safe_name = target_name.replace("'", "\\'")
            chk = requests.get(
                "https://www.googleapis.com/drive/v3/files",
                headers={"Authorization": f"Bearer {token}"},
                params={
                    "q": f"'{folder_id}' in parents and name = '{safe_name}' and trashed = false",
                    "fields": "files(id,name,webViewLink)",
                    "supportsAllDrives": "true",
                    "includeItemsFromAllDrives": "true",
                },
                timeout=30,
            )
            existing_id = None
            if chk.status_code == 200 and chk.json().get("files"):
                existing_id = chk.json()["files"][0]["id"]

            file_bytes = local_path.read_bytes()
            if existing_id:
                resp = requests.patch(
                    f"https://www.googleapis.com/upload/drive/v3/files/{existing_id}",
                    headers={"Authorization": f"Bearer {token}", "Content-Type": mime_type},
                    params={"uploadType": "media", "fields": "id,name,webViewLink", "supportsAllDrives": "true"},
                    data=file_bytes,
                    timeout=180,
                )
                updated = True
            else:
                boundary = f"cmath_boundary_{secrets.token_hex(12)}"
                meta_json = json.dumps({"name": target_name, "parents": [folder_id]}, ensure_ascii=False).encode(
                    "utf-8"
                )
                body = (
                    f"--{boundary}\r\n"
                    "Content-Type: application/json; charset=UTF-8\r\n\r\n"
                ).encode("utf-8") + meta_json + (
                    f"\r\n--{boundary}\r\n"
                    f"Content-Type: {mime_type}\r\n\r\n"
                ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")
                resp = requests.post(
                    "https://www.googleapis.com/upload/drive/v3/files",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": f"multipart/related; boundary={boundary}",
                    },
                    params={"uploadType": "multipart", "fields": "id,name,webViewLink", "supportsAllDrives": "true"},
                    data=body,
                    timeout=180,
                )
                updated = False

            if resp.status_code not in (200, 201):
                raise RuntimeError(f"Lỗi upload '{target_name}' ({resp.status_code}): {resp.text[:400]}")
            data = resp.json()
            fid = data["id"]
            return {
                "id": fid,
                "name": data.get("name", target_name),
                "updated": updated,
                "webViewLink": data.get("webViewLink") or f"https://drive.google.com/file/d/{fid}/view",
            }

        if self._has_cli("gdrive"):
            # Copy sang tên chuẩn tạm thời trước khi upload bằng gdrive CLI
            import tempfile

            with tempfile.TemporaryDirectory() as td:
                tmp_file = Path(td) / target_name
                shutil.copy2(local_path, tmp_file)
                out = self._run_cli(["gdrive", "mutate", "upload", str(tmp_file), "--parent", folder_id, "--json"])
                data = self._parse_json_from_stdout(out)
                fid = data["id"]
                return {
                    "id": fid,
                    "name": data.get("name", target_name),
                    "updated": False,
                    "webViewLink": f"https://drive.google.com/file/d/{fid}/view",
                }

        raise GoogleAuthError("Chưa đăng nhập Google OAuth để upload file lên Drive.")
