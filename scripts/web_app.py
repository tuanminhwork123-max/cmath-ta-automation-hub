#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Giao diện Web cục bộ (Dự phòng khi không dùng Antigravity) - chạy ngay trên Python chuẩn.
Cho phép:
  - Nhập/lưu GEMINI_API_KEY vào .env
  - Kéo thả đề bài (.png, .jpg, .pdf, .docx) hoặc gõ trực tiếp
  - Chọn Khối lớp (6, 7, 8, 9) & Model (gemini-4-neon / gemini-4-hydrogen...)
  - Xem trực tiếp file PDF xuất ra bên phải + chỉnh sửa mã nguồn XeLaTeX và biên dịch lại tức thì!
"""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from gemini_solver import load_env_file, solve_to_pdf  # noqa: E402
from ingest_samples import RAW_SAMPLES_DIR, ingest_directory  # noqa: E402
from latex_compiler import compile_tex  # noqa: E402

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Tool Giải & Xuất Phiếu Toán THCS (XeLaTeX PDF)</title>
  <style>
    :root {
      --primary: #1b4f72;
      --accent: #117864;
      --bg: #f4f7fa;
      --card: #ffffff;
      --border: #d5dce4;
      --text: #1f2937;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; font-family: "Segoe UI", system-ui, sans-serif;
      background: var(--bg); color: var(--text);
    }
    header {
      background: linear-gradient(135deg, #1b4f72, #117864);
      color: #fff; padding: 14px 24px;
      display: flex; justify-content: space-between; align-items: center;
    }
    header h1 { margin: 0; font-size: 19px; font-weight: 600; }
    header span { font-size: 13px; opacity: 0.9; }
    .layout {
      display: grid; grid-template-columns: 460px 1fr;
      gap: 16px; padding: 16px; height: calc(100vh - 58px);
    }
    .panel {
      background: var(--card); border: 1px solid var(--border);
      border-radius: 10px; padding: 16px; display: flex; flex-direction: column;
      overflow-y: auto; box-shadow: 0 2px 6px rgba(0,0,0,0.03);
    }
    label { font-weight: 600; font-size: 13px; margin-top: 10px; margin-bottom: 4px; display: block; }
    input[type="text"], input[type="password"], select, textarea {
      width: 100%; padding: 8px 10px; border: 1px solid var(--border);
      border-radius: 6px; font-size: 13.5px; font-family: inherit;
    }
    textarea { resize: vertical; min-height: 110px; }
    .code-area {
      font-family: Consolas, "Courier New", monospace; font-size: 12.5px;
      min-height: 180px; background: #fafbfc;
    }
    .row { display: flex; gap: 10px; }
    .row > div { flex: 1; }
    button {
      background: var(--primary); color: #fff; border: none;
      padding: 10px 14px; border-radius: 6px; font-weight: 600;
      cursor: pointer; font-size: 13.5px; transition: opacity 0.15s;
    }
    button:hover { opacity: 0.92; }
    button:disabled { opacity: 0.55; cursor: not-allowed; }
    button.secondary { background: var(--accent); }
    button.outline { background: #eef2f6; color: var(--primary); border: 1px solid var(--border); }
    .status {
      margin-top: 10px; padding: 10px; border-radius: 6px;
      background: #eef6fb; color: #1b4f72; font-size: 13px; display: none;
      white-space: pre-wrap;
    }
    .status.error { background: #fdecea; color: #b91c1c; }
    .tabs { display: flex; gap: 8px; margin-bottom: 10px; }
    .tabs button { padding: 7px 14px; font-size: 13px; }
    iframe { width: 100%; flex: 1; border: 1px solid var(--border); border-radius: 6px; background: #525659; }
    .file-box {
      border: 1.5px dashed #94a3b8; border-radius: 8px; padding: 12px;
      text-align: center; background: #f8fafc; font-size: 13px;
    }
  </style>
</head>
<body>
  <header>
    <h1>Phiếu Đáp Án Toán THCS Việt Nam — XeLaTeX & tkz-euclide</h1>
    <span id="bankInfo">Kho mẫu: đang tải...</span>
  </header>

  <div class="layout">
    <div class="panel">
      <label style="margin-top:0">Gemini API Key (Google AI Studio - Lưu cục bộ vào .env)</label>
      <div class="row">
        <input type="password" id="apiKey" placeholder="AIzaSy... (bỏ trống nếu đã lưu trong .env)" />
        <button class="outline" style="white-space:nowrap" onclick="saveKey()">Lưu Key</button>
      </div>

      <div class="row">
        <div>
          <label>Khối lớp</label>
          <select id="grade">
            <option value="all">Tự nhận diện (6 - 9)</option>
            <option value="6">Toán Lớp 6</option>
            <option value="7">Toán Lớp 7</option>
            <option value="8">Toán Lớp 8</option>
            <option value="9" selected>Toán Lớp 9 / Ôn vào 10</option>
          </select>
        </div>
        <div>
          <label>Model Gemini</label>
          <select id="model">
            <option value="gemini-4-neon" selected>Gemini 4 Neon (Chuẩn & Nhanh)</option>
            <option value="gemini-4-hydrogen">Gemini 4 Hydrogen (Tiết kiệm)</option>
            <option value="gemini-4-argon">Gemini 4 Argon</option>
            <option value="gemini-4-carbon">Gemini 4 Carbon (Sâu nhất)</option>
          </select>
        </div>
      </div>

      <label>Tên phiếu xuất (tùy chọn)</label>
      <input type="text" id="outName" placeholder="VD: phieu_hinh_9_tuan_12" />

      <label>Đính kèm file đề bài (Ảnh chụp, PDF, Word .docx)</label>
      <div class="file-box">
        <input type="file" id="files" multiple accept=".png,.jpg,.jpeg,.webp,.pdf,.docx,.txt,.tex" />
      </div>

      <label>Hoặc dán nội dung đề bài / ghi chú yêu cầu thêm</label>
      <textarea id="problemText" placeholder="Dán đề toán hoặc ghi chú (VD: Trình bày thêm bảng xét giá trị nguyên, chấm thang điểm 10...)"></textarea>

      <label style="display:flex;align-items:center;gap:8px;font-weight:500">
        <input type="checkbox" id="visionCheck" checked />
        Tự động soi ảnh PDF để chống đè chữ trên hình vẽ (Vision Check)
      </label>

      <div class="row" style="margin-top:12px">
        <button id="solveBtn" style="flex:2" onclick="runSolve()">Giải Đề & Xuất Phiếu PDF</button>
        <button class="outline" style="flex:1" onclick="reindexSamples()">Quét Kho Mẫu</button>
      </div>

      <div id="statusBox" class="status"></div>
    </div>

    <div class="panel">
      <div class="tabs">
        <button onclick="switchTab('pdf')" id="tabPdfBtn">Xem Trước PDF</button>
        <button class="outline" onclick="switchTab('tex')" id="tabTexBtn">Sửa Mã XeLaTeX (.tex)</button>
        <button class="secondary" id="recompileBtn" style="margin-left:auto;display:none" onclick="recompileTex()">Biên Dịch Lại XeLaTeX</button>
      </div>

      <iframe id="pdfFrame" src="/api/sample_pdf"></iframe>
      <div id="texEditorWrap" style="display:none;flex:1;flex-direction:column">
        <input type="hidden" id="currentTexPath" value="" />
        <textarea id="texEditor" class="code-area" style="flex:1"></textarea>
      </div>
    </div>
  </div>

  <script>
    function showStatus(msg, isErr=false) {
      const box = document.getElementById('statusBox');
      box.style.display = 'block';
      box.className = isErr ? 'status error' : 'status';
      box.textContent = msg;
    }

    function switchTab(tab) {
      const isPdf = (tab === 'pdf');
      document.getElementById('pdfFrame').style.display = isPdf ? 'block' : 'none';
      document.getElementById('texEditorWrap').style.display = isPdf ? 'none' : 'flex';
      document.getElementById('recompileBtn').style.display = isPdf ? 'none' : 'inline-block';
      document.getElementById('tabPdfBtn').className = isPdf ? '' : 'outline';
      document.getElementById('tabTexBtn').className = isPdf ? 'outline' : '';
    }

    async function refreshStatus() {
      const res = await fetch('/api/info');
      const data = await res.json();
      document.getElementById('bankInfo').textContent =
        `Kho mẫu đã nạp: ${data.total_samples} phiếu | API Key: ${data.has_key ? 'Đã lưu' : 'Chưa cấu hình'}`;
      if (data.latest_tex_path) {
        document.getElementById('currentTexPath').value = data.latest_tex_path;
        document.getElementById('texEditor').value = data.latest_tex_content || '';
      }
    }

    async function saveKey() {
      const key = document.getElementById('apiKey').value.trim();
      if (!key) return showStatus('Vui lòng nhập chuỗi GEMINI_API_KEY trước khi bấm Lưu.', true);
      const res = await fetch('/api/save_key', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({api_key: key})
      });
      const data = await res.json();
      showStatus(data.message, !data.success);
      document.getElementById('apiKey').value = '';
      refreshStatus();
    }

    async function reindexSamples() {
      showStatus('Đang quét thư mục style_bank/raw_samples...');
      const res = await fetch('/api/ingest', {method: 'POST'});
      const data = await res.json();
      showStatus(`Đã cập nhật kho mẫu! Tổng cộng: ${data.total_indexed_samples} bài mẫu.`);
      refreshStatus();
    }

    function fileToBase64(file) {
      return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve({name: file.name, b64: reader.result.split(',')[1]});
        reader.onerror = reject;
        reader.readAsDataURL(file);
      });
    }

    async function runSolve() {
      const btn = document.getElementById('solveBtn');
      btn.disabled = true;
      showStatus('Đang giải toán, kiểm chứng SymPy, vẽ hình tkz-euclide và biên dịch XeLaTeX (khoảng 30-90 giây)...');
      try {
        const fileInput = document.getElementById('files');
        const encodedFiles = [];
        for (const f of fileInput.files) {
          encodedFiles.push(await fileToBase64(f));
        }
        const payload = {
          api_key: document.getElementById('apiKey').value.trim(),
          grade: document.getElementById('grade').value,
          model: document.getElementById('model').value,
          out_name: document.getElementById('outName').value.trim(),
          problem_text: document.getElementById('problemText').value,
          vision_check: document.getElementById('visionCheck').checked,
          files: encodedFiles
        };
        const res = await fetch('/api/solve', {
          method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!data.success) {
          showStatus('Lỗi: ' + (data.error || JSON.stringify(data)), true);
        } else {
          showStatus(`Xuất PDF thành công (${data.page_count} trang)!\nLưu tại: ${data.pdf_path}`);
          document.getElementById('currentTexPath').value = data.tex_path;
          document.getElementById('texEditor').value = data.tex_content || '';
          document.getElementById('pdfFrame').src = '/api/pdf?path=' + encodeURIComponent(data.pdf_path) + '&t=' + Date.now();
          switchTab('pdf');
        }
      } catch (err) {
        showStatus('Lỗi kết nối: ' + err, true);
      } finally {
        btn.disabled = false;
      }
    }

    async function recompileTex() {
      const texPath = document.getElementById('currentTexPath').value;
      const texContent = document.getElementById('texEditor').value;
      if (!texPath) return showStatus('Chưa có file .tex nào đang mở.', true);
      showStatus('Đang biên dịch lại XeLaTeX...');
      const res = await fetch('/api/recompile', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({tex_path: texPath, tex_content: texContent})
      });
      const data = await res.json();
      if (!data.success) {
        showStatus('Lỗi XeLaTeX:\n' + (data.errors ? data.errors.join('\n\n') : data.error), true);
      } else {
        showStatus('Biên dịch lại thành công!');
        document.getElementById('pdfFrame').src = '/api/pdf?path=' + encodeURIComponent(data.pdf_path) + '&t=' + Date.now();
        switchTab('pdf');
      }
    }

    refreshStatus();
  </script>
</body>
</html>
"""


class MathAppHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        pass

    def _send_json(self, data: dict[str, object], status: int = 200) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            raw = HTML_PAGE.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if parsed.path == "/api/info":
            load_env_file()
            idx_path = PROJECT_ROOT / "style_bank" / "index.json"
            total = 0
            if idx_path.exists():
                try:
                    total = json.loads(idx_path.read_text(encoding="utf-8")).get("total_samples", 0)
                except Exception:
                    pass
            out_dir = PROJECT_ROOT / "output"
            tex_files = sorted(out_dir.glob("*.tex"), key=lambda p: p.stat().st_mtime, reverse=True) if out_dir.exists() else []
            latest_tex = str(tex_files[0]) if tex_files else ""
            latest_content = tex_files[0].read_text(encoding="utf-8", errors="replace") if tex_files else ""
            self._send_json(
                {
                    "total_samples": total,
                    "has_key": bool(os.environ.get("GEMINI_API_KEY")),
                    "latest_tex_path": latest_tex,
                    "latest_tex_content": latest_content,
                }
            )
            return

        if parsed.path in ("/api/pdf", "/api/sample_pdf"):
            qs = parse_qs(parsed.query)
            if parsed.path == "/api/sample_pdf":
                out_dir = PROJECT_ROOT / "output"
                pdfs = sorted(out_dir.glob("*.pdf"), key=lambda p: p.stat().st_mtime, reverse=True) if out_dir.exists() else []
                pdf_file = pdfs[0] if pdfs else None
            else:
                req_p = Path(qs.get("path", [""])[0]).resolve()
                allowed_root = (PROJECT_ROOT / "output").resolve()
                pdf_file = req_p if (req_p.exists() and allowed_root in req_p.parents) else None

            if not pdf_file or not pdf_file.exists():
                msg = "Chưa có phiếu PDF nào trong thư mục output/.".encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(msg)
                return

            data = pdf_file.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}

        if self.path == "/api/save_key":
            key = str(body.get("api_key", "")).strip()
            env_file = PROJECT_ROOT / ".env"
            env_file.write_text(f'GEMINI_API_KEY="{key}"\n', encoding="utf-8")
            os.environ["GEMINI_API_KEY"] = key
            self._send_json({"success": True, "message": "Đã lưu GEMINI_API_KEY vào file .env thành công!"})
            return

        if self.path == "/api/ingest":
            RAW_SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
            res = ingest_directory(RAW_SAMPLES_DIR)
            self._send_json({"success": True, **res})
            return

        if self.path == "/api/solve":
            with tempfile.TemporaryDirectory() as tmp_dir_str:
                tmp_dir = Path(tmp_dir_str)
                saved_files: list[Path] = []
                for fitem in body.get("files", []):
                    fname = Path(fitem.get("name", "upload.bin")).name
                    fpath = tmp_dir / fname
                    fpath.write_bytes(base64.b64decode(fitem["b64"]))
                    saved_files.append(fpath)

                res = solve_to_pdf(
                    problem_text=str(body.get("problem_text", "")),
                    input_files=saved_files,
                    grade=str(body.get("grade", "all")),
                    title_slug=str(body.get("out_name", "")),
                    model=str(body.get("model", "gemini-4-neon")),
                    api_key=str(body.get("api_key", "")) or None,
                    vision_check=bool(body.get("vision_check", True)),
                )
                if res.get("success") and res.get("tex_path"):
                    res["tex_content"] = Path(res["tex_path"]).read_text(encoding="utf-8", errors="replace")
                self._send_json(res)
            return

        if self.path == "/api/recompile":
            tex_p = Path(str(body.get("tex_path", ""))).resolve()
            allowed_root = (PROJECT_ROOT / "output").resolve()
            if allowed_root not in tex_p.parents:
                self._send_json({"success": False, "error": "Đường dẫn .tex không hợp lệ."}, status=400)
                return
            tex_p.write_text(str(body.get("tex_content", "")), encoding="utf-8")
            res = compile_tex(tex_p)
            self._send_json(res)
            return

        self.send_error(HTTPStatus.NOT_FOUND)


def main() -> None:
    port = int(os.environ.get("PORT", "8568"))
    server = ThreadingHTTPServer(("127.0.0.1", port), MathAppHandler)
    url = f"http://127.0.0.1:{port}"
    print(f"Giao diện Giải Toán THCS đang chạy tại: {url}")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng máy chủ.")


if __name__ == "__main__":
    main()
