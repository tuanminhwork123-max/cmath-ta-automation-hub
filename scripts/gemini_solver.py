#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bộ giải & xuất phiếu đáp án Toán THCS độc lập qua Gemini Interactions API (google-genai >= 3.5).
Tích hợp:
  1. Đọc đề đa phương thức (Ảnh chụp, PDF scan/text, Word .docx, Text).
  2. Nạp bài mẫu cùng khối lớp từ style_bank/ + Quy chuẩn Toán 6-9 + Khuôn XeLaTeX.
  3. Bật Code Execution của Gemini 4 để kiểm chứng tính toán bằng Python/SymPy.
  4. Tự động biên dịch XeLaTeX (tự sửa lỗi cú pháp .tex nếu có).
  5. Tự động soi lại ảnh PNG của trang PDF (Vision Self-Check) để chỉnh nhãn hình học bị đè.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import pymupdf as fitz
import requests
from google import genai

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from ingest_samples import extract_from_docx, load_matching_samples, slugify  # noqa: E402
from latex_compiler import compile_tex  # noqa: E402

ALLOWED_MODELS = [
    "gemini-4-neon",
    "gemini-4-hydrogen",
    "gemini-4-hydrogen-high",
    "gemini-4-argon",
    "gemini-4-carbon",
    "gemini-3.5-flash-lite",
]


def resolve_antigravity_model(model: str) -> tuple[str, str]:
    """Ánh xạ lựa chọn UI sang (tên model Antigravity ưu tiên, tier dự phòng nếu cần)."""
    low = (model or "").strip().lower()
    if low == "gemini-4-hydrogen-high":
        return ("Gemini Hydrogen (High)", "flash")
    if "hydrogen" in low or "flash" in low:
        return ("Gemini Hydrogen (Medium)", "flash")
    if "carbon" in low:
        return ("Gemini Carbon (Medium)", "pro")
    return ("Gemini Neon (Medium)", "pro")

BRIDGE_PATH = PROJECT_ROOT / "config" / "antigravity_bridge.json"
SOLVE_INPUTS_DIR = PROJECT_ROOT / "output" / "solve_inputs"


def sync_antigravity_bridge_from_env() -> dict[str, str] | None:
    """Lưu thông tin kết nối Antigravity nội bộ (nếu đang chạy trong phiên Antigravity) hoặc nạp từ cache cục bộ."""
    ls_addr = (os.environ.get("ANTIGRAVITY_LS_ADDRESS") or "").strip()
    csrf = (os.environ.get("ANTIGRAVITY_CSRF_TOKEN") or "").strip()
    proj_id = (os.environ.get("ANTIGRAVITY_PROJECT_ID") or "").strip()
    if ls_addr and csrf:
        data = {"ls_address": ls_addr, "csrf_token": csrf, "project_id": proj_id}
        try:
            BRIDGE_PATH.parent.mkdir(parents=True, exist_ok=True)
            BRIDGE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
        return data

    if BRIDGE_PATH.exists():
        try:
            raw = json.loads(BRIDGE_PATH.read_text(encoding="utf-8"))
            if raw.get("ls_address") and raw.get("csrf_token"):
                return {
                    "ls_address": str(raw["ls_address"]),
                    "csrf_token": str(raw["csrf_token"]),
                    "project_id": str(raw.get("project_id", "")),
                }
        except Exception:
            pass
    return None


def _ag_headers(csrf_token: str) -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "Connect-Protocol-Version": "1",
        "x-antigravity-csrf-token": csrf_token,
    }


def get_active_antigravity_bridge() -> dict[str, str] | None:
    """Kiểm tra Antigravity Language Server cục bộ đang sống và sẵn sàng nhận yêu cầu giải đề."""
    bridge = sync_antigravity_bridge_from_env()
    if not bridge:
        return None
    try:
        url = f"http://{bridge['ls_address']}/product.v1.ConversationService/ListConversations"
        r = requests.post(url, headers=_ag_headers(bridge["csrf_token"]), json={"pageSize": 1}, timeout=3)
        if r.status_code == 200:
            return bridge
    except Exception:
        pass
    return None


def is_antigravity_available() -> bool:
    return get_active_antigravity_bridge() is not None


def _cleanup_old_solve_inputs(max_age_sec: int = 86400) -> None:
    if not SOLVE_INPUTS_DIR.exists():
        return
    now = time.time()
    for p in SOLVE_INPUTS_DIR.iterdir():
        if p.is_dir() and (now - p.stat().st_mtime) > max_age_sec:
            shutil.rmtree(p, ignore_errors=True)


def _extract_latex_from_transcript(conv_id: str) -> str:
    """Khôi phục khối ```latex ... ``` từ transcript hội thoại nếu agent trả lời dạng text thay vì ghi file."""
    logs_dir = Path.home() / ".gemini" / "antigravity" / "brain" / conv_id / ".system_generated" / "logs"
    for fname in ("transcript_full.jsonl", "transcript.jsonl"):
        p = logs_dir / fname
        if not p.exists():
            continue
        raw = p.read_text(encoding="utf-8", errors="replace")
        found = extract_latex_block(raw)
        if found and "\\documentclass" in found and "\\end{document}" in found:
            return found
    return ""


def solve_via_antigravity(
    bridge: dict[str, str],
    *,
    problem_text: str,
    input_files: list[Path],
    grade: str,
    tex_path: Path,
    base_slug: str,
    model: str,
    vision_check: bool,
    on_status: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Giải đề trực tiếp bằng tài khoản Antigravity của người dùng thông qua ConversationService cục bộ (không cần GEMINI_API_KEY)."""
    def notify(msg: str) -> None:
        if on_status:
            on_status(msg)

    _cleanup_old_solve_inputs()
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    job_dir = SOLVE_INPUTS_DIR / f"job_{ts}_{base_slug[:24]}"
    job_dir.mkdir(parents=True, exist_ok=True)

    staged_files: list[Path] = []
    inline_doc_texts: list[str] = []
    for idx, fpath in enumerate(input_files):
        if not fpath.exists():
            continue
        ext = fpath.suffix.lower()
        dest = job_dir / f"{idx + 1}_{fpath.name}"
        if fpath.resolve() != dest.resolve():
            shutil.copy2(fpath, dest)
        staged_files.append(dest)
        if ext == ".docx":
            try:
                inline_doc_texts.append(f"Nội dung trích từ file Word ({fpath.name}):\n{extract_from_docx(dest)}")
            except Exception:
                pass

    preferred_model, fallback_tier = resolve_antigravity_model(model)
    agy_model = preferred_model
    today_vn = datetime.now().strftime("%d/%m/%Y")

    file_lines = "\n".join(f"- `{p.resolve()}`" for p in staged_files) if staged_files else "- (Không có file đính kèm, đề nằm ở phần văn bản bên dưới)"
    extra_text_block = ("\n\n" + "\n\n".join(inline_doc_texts)) if inline_doc_texts else ""
    grade_desc = f"KHỐI LỚP {grade}" if grade in {"6", "7", "8", "9"} else "tự xác định đúng khối lớp 6-9"
    vision_step = (
        "5. Sau khi biên dịch xong, BẮT BUỘC dùng `read_file` soi các ảnh PNG trong `output/previews/` để kiểm tra không có nhãn điểm/góc vuông nào bị đường thẳng hay đường tròn đè lên; nếu bị đè hãy chỉnh tọa độ/góc nhãn và chạy lại `latex_compiler.py`."
        if vision_check
        else "5. Không cần bước soi lại PNG nếu đã kiểm tra tọa độ sạch `crowding_warnings`."
    )

    prompt_text = f"""CHẾ ĐỘ TỰ ĐỘNG TỪ CMATH TA HUB (KHÔNG TƯƠNG TÁC):
- Tuyệt đối KHÔNG gọi `ask_question` và KHÔNG dừng lại hỏi người dùng xác nhận.
- Nếu phiên bắt đầu ở Plan Mode, hãy đọc nhanh các file đề bài rồi gọi `exit_plan_mode` NGAY LẬP TỨC để thực thi trọn vẹn từ đầu tới cuối cho tới khi xuất xong file PDF.

NHIỆM VỤ: Giải đề Toán THCS và biên dịch ra phiếu đáp án PDF chuẩn CMATH (Nguyễn Tuấn Minh).
1. Đọc kỹ quy trình trong `.agents/skills/giai-toan-thcs/SKILL.md` và tuân thủ tuyệt đối `GEMINI.md` (văn phong siêu cô đọng thuần ký hiệu toán học, bỏ hoàn toàn nhận xét vị trí điểm hiển nhiên khi nhìn hình, cấm tuyệt đối nét đứt `dashed`/`dotted`).
2. Khóa phạm vi kiến thức đúng **{grade_desc}** theo `.agents/skills/giai-toan-thcs/references/quy_chuan_lop_6_9.md`.
3. Đọc toàn bộ các file đề bài sau bằng `read_file` (hoặc `pymupdf` nếu là PDF nhiều trang):
{file_lines}

THÔNG TIN HEADER & GHI CHÚ ĐỀ BÀI (ngày mặc định nếu không ghi rõ: {today_vn}):
{problem_text.strip() or "(Xem toàn bộ nội dung trong file đề bài đính kèm ở trên)"}{extra_text_block}

4. Tính tọa độ hình học & tối ưu vị trí nhãn bằng `scripts/geometry_layout.py` (`optimize_figure_layout`, bề ngang hình 8.2–9.5 cm, sạch `crowding_warnings`). Ghi file `.tex` hoàn chỉnh vào ĐÚNG đường dẫn sau:
   `{tex_path.resolve()}`
   Rồi chạy lệnh biên dịch:
   `python -X utf8 scripts/latex_compiler.py "{tex_path.resolve()}"`
{vision_step}
6. Khi `{tex_path.with_suffix('.pdf').resolve()}` đã biên dịch thành công (exit code 0), kết thúc ngay và báo ngắn gọn tên file đã xuất."""

    payload: dict[str, Any] = {
        "title": f"[CMATH Hub] Giải Đáp Án — {base_slug}",
        "model": agy_model,
        "tags": ["cmath-hub-solver"],
        "prompt": [{"text": prompt_text}],
    }
    if bridge.get("project_id"):
        payload["projectId"] = bridge["project_id"]

    t_start = time.time()
    notify(f"Đang gửi đề sang Antigravity ({agy_model}) — không cần GEMINI_API_KEY...")
    create_url = f"http://{bridge['ls_address']}/product.v1.ConversationService/CreateConversation"
    resp = requests.post(create_url, headers=_ag_headers(bridge["csrf_token"]), json=payload, timeout=30)
    if resp.status_code != 200 and preferred_model != fallback_tier:
        agy_model = fallback_tier
        payload["model"] = fallback_tier
        notify(f"Đang thử lại Antigravity với tier {fallback_tier}...")
        resp = requests.post(create_url, headers=_ag_headers(bridge["csrf_token"]), json=payload, timeout=30)
    if resp.status_code != 200:
        return {
            "success": False,
            "error": f"Không khởi tạo được phiên giải đề trên Antigravity (HTTP {resp.status_code}): {resp.text[:300]}",
        }

    conv = resp.json().get("conversation") or {}
    conv_id = str(conv.get("id", "")).strip()
    if not conv_id:
        return {"success": False, "error": "Antigravity không trả về conversationId."}

    get_url = f"http://{bridge['ls_address']}/product.v1.ConversationService/GetConversation"
    time.sleep(4.0)
    deadline = t_start + 540.0  # tối đa 9 phút cho đề hình học nhiều bài + Vision Check

    while time.time() < deadline:
        try:
            gr = requests.post(get_url, headers=_ag_headers(bridge["csrf_token"]), json={"conversationId": conv_id}, timeout=15)
            if gr.status_code == 200:
                cstate = (gr.json().get("conversation") or gr.json()).get("state") or {}
                run_state = str(cstate.get("runState", ""))
                if run_state == "RUN_STATE_IDLE":
                    # Kiểm tra lại sau 2 giây để tránh nhầm khoảnh khắc chuyển pha Planner -> Executor
                    time.sleep(2.0)
                    gr2 = requests.post(get_url, headers=_ag_headers(bridge["csrf_token"]), json={"conversationId": conv_id}, timeout=15)
                    cstate2 = (gr2.json().get("conversation") or gr2.json()).get("state") or {} if gr2.status_code == 200 else {}
                    if str(cstate2.get("runState", "")) == "RUN_STATE_IDLE":
                        break
        except Exception:
            pass
        time.sleep(3.0)

    pdf_path = tex_path.with_suffix(".pdf")

    # 1. Nếu agent đã tạo đúng tex_path + pdf_path
    if tex_path.exists() and pdf_path.exists() and pdf_path.stat().st_mtime >= t_start - 2:
        page_count = 0
        try:
            with fitz.open(str(pdf_path)) as doc:
                page_count = len(doc)
        except Exception:
            pass
        return {
            "success": True,
            "engine": "antigravity",
            "model": f"antigravity-{agy_model}",
            "conversation_id": conv_id,
            "tex_path": str(tex_path.resolve()),
            "pdf_path": str(pdf_path.resolve()),
            "page_count": page_count,
            "preview_images": [],
        }

    # 2. Nếu agent đã ghi tex_path nhưng chưa biên dịch PDF -> tự biên dịch ngay
    if tex_path.exists() and tex_path.stat().st_mtime >= t_start - 2:
        compile_res = compile_tex(tex_path)
        if compile_res.get("success"):
            return {
                "success": True,
                "engine": "antigravity",
                "model": f"antigravity-{agy_model}",
                "conversation_id": conv_id,
                "tex_path": str(tex_path.resolve()),
                "pdf_path": compile_res.get("pdf_path"),
                "page_count": compile_res.get("page_count"),
                "preview_images": compile_res.get("preview_images", []),
            }

    # 3. Fallback: tìm file .tex mới nhất trong output/ vừa tạo sau t_start
    output_dir = PROJECT_ROOT / "output"
    newest_tex = sorted(
        [p for p in output_dir.glob("*.tex") if p.stat().st_mtime >= t_start - 2],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if newest_tex:
        cand_tex = newest_tex[0]
        cand_pdf = cand_tex.with_suffix(".pdf")
        if not cand_pdf.exists():
            comp = compile_tex(cand_tex)
            if comp.get("success"):
                return {
                    "success": True,
                    "engine": "antigravity",
                    "model": f"antigravity-{agy_model}",
                    "conversation_id": conv_id,
                    "tex_path": str(cand_tex.resolve()),
                    "pdf_path": comp.get("pdf_path"),
                    "page_count": comp.get("page_count"),
                    "preview_images": comp.get("preview_images", []),
                }
        else:
            page_count = 0
            try:
                with fitz.open(str(cand_pdf)) as doc:
                    page_count = len(doc)
            except Exception:
                pass
            return {
                "success": True,
                "engine": "antigravity",
                "model": f"antigravity-{agy_model}",
                "conversation_id": conv_id,
                "tex_path": str(cand_tex.resolve()),
                "pdf_path": str(cand_pdf.resolve()),
                "page_count": page_count,
                "preview_images": [],
            }

    # 4. Fallback cuối: bóc khối ```latex ... ``` từ transcript hội thoại và biên dịch
    extracted = _extract_latex_from_transcript(conv_id)
    if extracted:
        tex_path.write_text(extracted, encoding="utf-8")
        comp = compile_tex(tex_path)
        if comp.get("success"):
            return {
                "success": True,
                "engine": "antigravity",
                "model": f"antigravity-{agy_model}",
                "conversation_id": conv_id,
                "tex_path": str(tex_path.resolve()),
                "pdf_path": comp.get("pdf_path"),
                "page_count": comp.get("page_count"),
                "preview_images": comp.get("preview_images", []),
            }

    return {
        "success": False,
        "engine": "antigravity",
        "conversation_id": conv_id,
        "error": (
            f"Phiên Antigravity ({conv_id[:8]}) đã chạy xong nhưng chưa tạo ra file PDF hợp lệ tại {tex_path.name}. "
            "Bạn có thể mở hội thoại '[CMATH Hub] Giải Đáp Án' trong Antigravity để xem chi tiết."
        ),
    }


def load_env_file() -> None:
    """Đọc biến môi trường từ file .env tại thư mục gốc dự án nếu có."""
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        v = v.strip().strip('"').strip("'")
        if k and v and k not in os.environ:
            os.environ[k] = v


def build_system_instruction(grade: str) -> str:
    """Tổng hợp quy chuẩn từ GEMINI.md, quy_chuan_lop_6_9.md, cookbook tkz-euclide và header .tex."""
    gemini_rules = (PROJECT_ROOT / "GEMINI.md").read_text(encoding="utf-8")
    grade_rules = (
        PROJECT_ROOT / ".agents" / "skills" / "giai-toan-thcs" / "references" / "quy_chuan_lop_6_9.md"
    ).read_text(encoding="utf-8")
    tkz_guide = (
        PROJECT_ROOT / ".agents" / "skills" / "giai-toan-thcs" / "references" / "tkz_euclide_cookbook.md"
    ).read_text(encoding="utf-8")
    header_tex = (PROJECT_ROOT / "templates" / "phieu_dap_an_header.tex").read_text(encoding="utf-8")
    sample_tex = (PROJECT_ROOT / "templates" / "sample_worksheet.tex").read_text(encoding="utf-8")
    user_samples = load_matching_samples(grade=grade, max_samples=2)

    grade_note = (
        f"Đề bài thuộc KHỐI LỚP {grade}. TUYỆT ĐỐI chỉ dùng kiến thức trong phạm vi Lớp {grade} trở xuống."
        if grade in {"6", "7", "8", "9"}
        else "Hãy tự xác định chính xác Khối lớp (6, 7, 8 hoặc 9) của từng bài và chỉ dùng kiến thức đúng khối lớp đó."
    )

    extra_bank = f"\n\n# CÁC PHIẾU MẪU NGƯỜI DÙNG ĐÃ NẠP\n{user_samples}" if user_samples else ""

    return f"""{gemini_rules}

# YÊU CẦU KHỐI LỚP HIỆN TẠI
{grade_note}

# CHI TIẾT RANH GIỚI KIẾN THỨC LỚP 6-9
{grade_rules}

# CẨM NANG VẼ HÌNH TKZ-EUCLIDE
{tkz_guide}

# NỘI DUNG FILE HEADER ĐÃ CÓ SẴN (`../templates/phieu_dap_an_header.tex`)
File `.tex` bạn xuất ra nằm trong thư mục `output/` và biên dịch bằng `pdflatex` (`vntex`), vì vậy dòng đầu tiên BẮT BUỘC là:
\\documentclass{{article}}
\\input{{../templates/phieu_dap_an_header.tex}}
KHÔNG dùng `[12pt]`, KHÔNG khai báo lại các gói hoặc lệnh đã định nghĩa trong `phieu_dap_an_header.tex` dưới đây:
```latex
{header_tex}
```

# MẪU CODE `.tex` CHUẨN MỰC ĐỂ BẮT CHƯỚC CẤU TRÚC
```latex
{sample_tex}
```{extra_bank}

# QUY TẮC ĐẦU RA BẮT BUỘC
1. Sử dụng công cụ Python (`code_execution`) để kiểm tra mọi phép tính VÀ tính tọa độ các điểm hình học sao cho:
   - Hình vẽ to rõ (bề ngang sau khi nhân `scale` đạt `8.2cm - 9.5cm`).
   - Không có 2 điểm nào quá sát nhau (< 0.45cm) và chọn góc đặt nhãn `\\node[ptlabel] at ($(P)+(goc:10pt)$) {{$P$}};` hướng vào góc trống lớn nhất để không đè lên đoạn thẳng/đường tròn.
   - TUYỆT ĐỐI KHÔNG dùng nét đứt (`dashed`/`dotted`).
2. Lời giải SIÊU CÔ ĐỌNG thuần ký hiệu toán học: bỏ hoàn toàn các nhận xét vị trí điểm hiển nhiên khi nhìn hình (như nằm giữa, tia đối, nằm trong đường tròn...).
3. Cuối câu trả lời, BẮT BUỘC đặt TOÀN BỘ mã nguồn file `.tex` hoàn chỉnh (bắt đầu từ `\\documentclass{{article}}` đến `\\end{{document}}`) bên trong một khối ```latex ... ``` duy nhất.
"""


def extract_latex_block(text: str) -> str:
    """Trích xuất khối mã nguồn LaTeX hoàn chỉnh từ phản hồi của model."""
    if not text:
        return ""
    blocks = re.findall(r"```(?:latex|tex)\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
    for b in reversed(blocks):
        if "\\documentclass" in b and "\\end{document}" in b:
            return b.strip()
    if "\\documentclass" in text and "\\end{document}" in text:
        start = text.find("\\documentclass")
        end = text.rfind("\\end{document}") + len("\\end{document}")
        return text[start:end].strip()
    return blocks[-1].strip() if blocks else ""


def prepare_multimodal_inputs(
    client: genai.Client,
    problem_text: str,
    input_files: list[Path],
    temp_dir: Path,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Chuẩn bị mảng input blocks cho client.interactions.create và danh sách tên file đã upload."""
    blocks: list[dict[str, Any]] = []
    uploaded_names: list[str] = []
    extra_texts: list[str] = []

    image_exts = {".png", ".jpg", ".jpeg", ".webp"}

    for fpath in input_files:
        ext = fpath.suffix.lower()
        if ext in image_exts:
            up = client.files.upload(file=str(fpath))
            if up.name:
                uploaded_names.append(up.name)
            blocks.append(
                {
                    "type": "image",
                    "uri": up.uri,
                    "mime_type": up.mime_type or "image/png",
                }
            )
        elif ext == ".pdf":
            doc = fitz.open(str(fpath))
            try:
                pdf_txt_pages: list[str] = []
                for idx, page in enumerate(doc):
                    t = page.get_text("text").strip()
                    if t:
                        pdf_txt_pages.append(f"[Trang {idx + 1}]\n{t}")
                    # Xuất tối đa 6 trang đầu ra ảnh PNG để đọc công thức/hình vẽ trong đề PDF chính xác 100%
                    if idx < 6:
                        pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), alpha=False)
                        img_out = temp_dir / f"input_pdf_p{idx + 1}.png"
                        pix.save(str(img_out))
                        up = client.files.upload(file=str(img_out))
                        if up.name:
                            uploaded_names.append(up.name)
                        blocks.append(
                            {
                                "type": "image",
                                "uri": up.uri,
                                "mime_type": "image/png",
                            }
                        )
                if pdf_txt_pages:
                    extra_texts.append(f"Nội dung trích xuất từ PDF ({fpath.name}):\n" + "\n\n".join(pdf_txt_pages))
            finally:
                doc.close()
        elif ext == ".docx":
            extra_texts.append(f"Nội dung đề bài từ file Word ({fpath.name}):\n{extract_from_docx(fpath)}")
        else:
            extra_texts.append(
                f"Nội dung đề bài từ file ({fpath.name}):\n{fpath.read_text(encoding='utf-8', errors='replace')}"
            )

    today_vn = datetime.now().strftime("%d/%m/%Y")
    combined_prompt = (
        f"Hãy giải chi tiết toàn bộ đề toán dưới đây theo đúng chuẩn Giáo viên Toán THCS Việt Nam, "
        f"chủ động vẽ hình đẹp bằng `tkz-euclide` cho mọi câu hình học phẳng, kiểm chứng đáp số bằng Python, "
        f"và xuất ra mã nguồn XeLaTeX hoàn chỉnh (ngày trên tiêu đề phiếu: {today_vn}).\n\n"
    )
    if problem_text.strip():
        combined_prompt += f"=== ĐỀ BÀI ===\n{problem_text.strip()}\n\n"
    if extra_texts:
        combined_prompt += "\n\n".join(extra_texts)

    blocks.insert(0, {"type": "text", "text": combined_prompt})
    return blocks, uploaded_names


def solve_to_pdf(
    problem_text: str = "",
    input_files: list[Path] | None = None,
    grade: str = "all",
    title_slug: str = "",
    model: str = "gemini-4-neon",
    api_key: str | None = None,
    vision_check: bool = True,
    max_compile_retries: int = 2,
    on_status: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Chạy trọn quy trình từ đề bài -> giải + kiểm toán -> biên dịch pdfLaTeX -> soi hình PNG -> PDF."""
    load_env_file()
    input_files = input_files or []
    if not problem_text.strip() and not input_files:
        return {"success": False, "error": "Vui lòng nhập đề bài hoặc tải lên ít nhất 1 file đề."}

    output_dir = PROJECT_ROOT / "output"
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_slug = slugify(title_slug) if title_slug else f"phieu_dap_an_{timestamp}"
    tex_path = output_dir / f"{base_slug}.tex"

    # Ưu tiên 1: Chạy trực tiếp qua Antigravity đang mở (dùng gói Antigravity của người dùng, KHÔNG cần GEMINI_API_KEY)
    if not api_key:
        bridge = get_active_antigravity_bridge()
        if bridge is not None:
            return solve_via_antigravity(
                bridge,
                problem_text=problem_text,
                input_files=input_files,
                grade=grade,
                tex_path=tex_path,
                base_slug=base_slug,
                model=model,
                vision_check=vision_check,
                on_status=on_status,
            )

    # Ưu tiên 2 (dự phòng khi không mở Antigravity): Dùng GEMINI_API_KEY trực tiếp qua google-genai
    resolved_key = (api_key or os.environ.get("GEMINI_API_KEY") or "").strip()
    if not resolved_key:
        return {
            "success": False,
            "error": (
                "Không kết nối được Antigravity đang mở và cũng chưa có GEMINI_API_KEY. "
                "Hãy giữ ứng dụng Antigravity mở (để giải trực tiếp không cần API Key) "
                "hoặc nhập GEMINI_API_KEY ở mục Cài Đặt Nâng Cao (Tab 4)."
            ),
        }

    if model not in ALLOWED_MODELS:
        model = "gemini-4-neon"
    if model == "gemini-4-hydrogen-high":
        model = "gemini-4-hydrogen"

    def notify(msg: str) -> None:
        if on_status:
            on_status(msg)

    client = genai.Client(api_key=resolved_key)
    sys_instruction = build_system_instruction(grade=grade)

    uploaded_to_cleanup: list[str] = []

    try:
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp_dir = Path(tmp_str)
            notify("Đang đọc đề bài và tải dữ liệu đa phương thức lên Gemini...")
            input_blocks, up_names = prepare_multimodal_inputs(client, problem_text, input_files, tmp_dir)
            uploaded_to_cleanup.extend(up_names)

            notify(f"Đang giải toán, kiểm tra đáp số bằng Python và dựng hình tkz-euclide ({model})...")
            interaction = client.interactions.create(
                model=model,
                system_instruction=sys_instruction,
                tools=[{"type": "code_execution"}],
                input=input_blocks,
            )

            latex_code = extract_latex_block(interaction.output_text or "")
            if not latex_code:
                return {
                    "success": False,
                    "error": "Model không trả về khối mã LaTeX hợp lệ.",
                    "raw_output": interaction.output_text,
                }

            tex_path.write_text(latex_code, encoding="utf-8")
            prev_id = interaction.id

            # Biên dịch XeLaTeX + tự động sửa lỗi nếu vướng cú pháp
            compile_res: dict[str, Any] = {}
            for attempt in range(max_compile_retries + 1):
                notify(f"Đang biên dịch XeLaTeX ra PDF (lần {attempt + 1})...")
                compile_res = compile_tex(tex_path)
                if compile_res.get("success"):
                    break
                if attempt >= max_compile_retries:
                    return {
                        "success": False,
                        "error": "Biên dịch XeLaTeX thất bại sau khi tự động thử sửa lỗi.",
                        "tex_path": str(tex_path),
                        "compile_details": compile_res,
                    }

                err_text = "\n\n".join(compile_res.get("errors", []))
                notify("Phát hiện lỗi cú pháp LaTeX, đang tự động chỉnh sửa mã .tex...")
                fix_turn = client.interactions.create(
                    model=model,
                    system_instruction=sys_instruction,
                    previous_interaction_id=prev_id,
                    input=(
                        "Khi biên dịch file `.tex` bằng XeLaTeX đã gặp lỗi sau:\n"
                        f"```\n{err_text}\n```\n"
                        "Hãy sửa triệt để lỗi trên và xuất lại TOÀN BỘ file `.tex` hoàn chỉnh trong khối ```latex ... ```."
                    ),
                )
                prev_id = fix_turn.id
                fixed_code = extract_latex_block(fix_turn.output_text or "")
                if fixed_code:
                    latex_code = fixed_code
                    tex_path.write_text(latex_code, encoding="utf-8")

            # Bước Vision Self-Check: soi ảnh PNG các trang PDF để sửa nhãn điểm đè nét vẽ (nếu có)
            if vision_check and compile_res.get("preview_images"):
                notify("Đang tự động kiểm tra trực quan hình vẽ hình học và bố cục trang in...")
                vision_blocks: list[dict[str, Any]] = [
                    {
                        "type": "text",
                        "text": (
                            "Dưới đây là ảnh chụp các trang PDF vừa xuất ra từ mã XeLaTeX của bạn. "
                            "Hãy quan sát thật kỹ từng hình vẽ hình học (nếu có) và lề trang:\n"
                            "1. Có chữ tên đỉnh nào (A, B, C, O, H, K, E, M...) bị đường thẳng hoặc đường tròn cắt đè lên không?\n"
                            "2. Có bất kỳ nét đứt (dashed/dotted) nào trong hình vẽ phẳng không? (TUYỆT ĐỐI CẤM NÉT ĐỨT; phải đổi thành nét liền màu AuxBlue/AuxGreen).\n"
                            "3. Có công thức nào bị tràn ra khỏi lề phải không?\n"
                            "Nếu MỌI THỨ ĐÃ ĐẸP RÕ RÀNG, chỉ cần trả lời đúng một từ: `OK_PERFECT`.\n"
                            "Nếu CÓ điểm cần chỉnh đẹp hơn, hãy trả về TOÀN BỘ file `.tex` đã tinh chỉnh lại góc nhãn/bố cục trong khối ```latex ... ```."
                        ),
                    }
                ]
                for png_str in compile_res["preview_images"][:5]:
                    up_png = client.files.upload(file=png_str)
                    if up_png.name:
                        uploaded_to_cleanup.append(up_png.name)
                    vision_blocks.append(
                        {
                            "type": "image",
                            "uri": up_png.uri,
                            "mime_type": "image/png",
                        }
                    )

                review_turn = client.interactions.create(
                    model=model,
                    system_instruction=sys_instruction,
                    previous_interaction_id=prev_id,
                    input=vision_blocks,
                )
                review_out = (review_turn.output_text or "").strip()
                if "OK_PERFECT" not in review_out:
                    refined_tex = extract_latex_block(review_out)
                    if refined_tex and refined_tex != latex_code:
                        notify("Đang cập nhật tinh chỉnh nhãn hình vẽ và biên dịch lại bản đẹp...")
                        backup_tex = latex_code
                        tex_path.write_text(refined_tex, encoding="utf-8")
                        re_compile = compile_tex(tex_path)
                        if re_compile.get("success"):
                            compile_res = re_compile
                        else:
                            # Khôi phục bản biên dịch thành công trước đó nếu bản tinh chỉnh vướng lỗi
                            tex_path.write_text(backup_tex, encoding="utf-8")
                            compile_res = compile_tex(tex_path)

            notify("Hoàn tất xuất phiếu đáp án PDF!")
            return {
                "success": True,
                "model": model,
                "tex_path": str(tex_path),
                "pdf_path": compile_res.get("pdf_path"),
                "page_count": compile_res.get("page_count"),
                "preview_images": compile_res.get("preview_images", []),
                "overfull_warnings": compile_res.get("overfull_warnings", []),
            }
    finally:
        for fname in uploaded_to_cleanup:
            try:
                client.files.delete(name=fname)
            except Exception:
                pass


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Giải đề Toán THCS và xuất PDF qua XeLaTeX bằng Gemini API.")
    parser.add_argument("files", nargs="*", help="Đường dẫn tới ảnh chụp đề, PDF hoặc Word (.docx)")
    parser.add_argument("--text", default="", help="Nội dung đề bài dạng chữ (nếu không truyền file)")
    parser.add_argument("--grade", default="all", choices=["all", "6", "7", "8", "9"], help="Khối lớp (6, 7, 8, 9)")
    parser.add_argument("--model", default="gemini-4-neon", choices=ALLOWED_MODELS, help="Model Gemini sử dụng")
    parser.add_argument("--out-name", default="", help="Tên file xuất (không kèm đuôi .pdf)")
    parser.add_argument("--no-vision-check", action="store_true", help="Tắt bước soi lại ảnh PNG")
    args = parser.parse_args()

    file_paths = [Path(f) for f in args.files]
    res = solve_to_pdf(
        problem_text=args.text,
        input_files=file_paths,
        grade=args.grade,
        title_slug=args.out_name,
        model=args.model,
        vision_check=not args.no_vision_check,
        on_status=lambda m: print(f"[*] {m}", file=sys.stderr),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res.get("success") else 1)


if __name__ == "__main__":
    main()
