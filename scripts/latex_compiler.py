#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Trình biên dịch LaTeX tự động (ưu tiên pdfLaTeX cho setup vntex chuẩn Overleaf,
tự chuyển sang XeLaTeX nếu dùng fontspec) & Xuất ảnh kiểm tra bố cục (PNG 200 DPI).
Kiểm tra tự động lỗi nét đứt (dashed/dotted) trong hình vẽ phẳng.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pymupdf as fitz


def find_tex_engine(engine_name: str = "pdflatex") -> Path | None:
    """Tìm file thực thi pdflatex hoặc xelatex trên hệ thống Windows."""
    in_path = shutil.which(engine_name)
    if in_path:
        return Path(in_path)

    exe = f"{engine_name}.exe"
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "MiKTeX" / "miktex" / "bin" / "x64" / exe,
        Path("C:/Program Files/MiKTeX/miktex/bin/x64") / exe,
        Path(os.environ.get("APPDATA", "")) / "MiKTeX" / "miktex" / "bin" / "x64" / exe,
    ]
    texlive_root = Path("C:/texlive")
    if texlive_root.exists():
        for found_exe in sorted(texlive_root.glob(f"*/bin/windows/{exe}"), reverse=True):
            candidates.append(found_exe)

    for candidate in candidates:
        if candidate.exists():
            return candidate
    return None


def inline_header_for_overleaf(tex_path: Path) -> bool:
    """
    Thay thế lệnh \\input{...phieu_dap_an_header.tex} (hoặc khối header cũ đã nhúng)
    bằng toàn bộ nội dung header thực tế để file .tex trong output/ luôn độc lập 100% trên Overleaf.
    """
    project_root = Path(__file__).resolve().parent.parent
    header_path = project_root / "templates" / "phieu_dap_an_header.tex"
    if not header_path.exists():
        return False

    header_content = header_path.read_text(encoding="utf-8", errors="replace").strip()
    txt = tex_path.read_text(encoding="utf-8", errors="replace")

    input_pattern = re.compile(
        r"^[ \t]*\\input\{(?:\.\./)?templates/phieu_dap_an_header(?:\.tex)?\}[ \t]*$",
        flags=re.MULTILINE,
    )
    if input_pattern.search(txt):
        new_txt = input_pattern.sub(lambda _: header_content, txt)
        tex_path.write_text(new_txt, encoding="utf-8")
        return True

    # Nếu file đã nhúng header từ trước, đồng bộ lại phần giữa \documentclass{...} và \begin{document}
    doc_pattern = re.compile(
        r"(\\documentclass(?:\[[^\]]*\])?\{article\}\s*\n)(.*?)(\n\s*\\begin\{document\})",
        flags=re.DOTALL,
    )
    if "KHUÔN MẪU PHIẾU ĐÁP ÁN CHUẨN CMATH" in txt and doc_pattern.search(txt):
        new_txt = doc_pattern.sub(lambda m: f"{m.group(1)}{header_content}\n{m.group(3)}", txt, count=1)
        if new_txt != txt:
            tex_path.write_text(new_txt, encoding="utf-8")
            return True

    return False


def detect_preferred_engine(tex_path: Path) -> str:
    """Chọn pdflatex (mặc định cho vntex) hoặc xelatex (nếu file nạp fontspec)."""
    txt = tex_path.read_text(encoding="utf-8", errors="replace")
    # Kiểm tra cả header được \input nếu có
    if "fontspec" in txt:
        return "xelatex"
    header_path = tex_path.parent.parent / "templates" / "phieu_dap_an_header.tex"
    if header_path.exists():
        htxt = header_path.read_text(encoding="utf-8", errors="replace")
        if "\\usepackage{fontspec}" in htxt:
            return "xelatex"
    return "pdflatex"


def check_forbidden_dashed_styles(tex_path: Path) -> list[str]:
    """Cảnh báo nếu phát hiện nét đứt (dashed/dotted) trong môi trường tikzpicture."""
    txt = tex_path.read_text(encoding="utf-8", errors="replace")
    violations: list[str] = []
    for idx, block in enumerate(re.findall(r"\\begin\{tikzpicture\}(.*?)\\end\{tikzpicture\}", txt, flags=re.DOTALL), 1):
        clean = "\n".join(line.split("%")[0] for line in block.splitlines())
        if re.search(r"\b(dashed|dotted|densely\s+dashed|loosely\s+dashed)\b", clean):
            violations.append(f"Hình vẽ số {idx} chứa thuộc tính nét đứt (dashed/dotted) bị cấm!")
    return violations


def configure_miktex_auto_install(engine_path: Path) -> None:
    """Hoàn tất khởi tạo MiKTeX mới cài (nếu cần) và bật tự tải gói thiếu (vntex, background, mdframed...)."""
    bin_dir = engine_path.parent
    miktex_cli = bin_dir / "miktex.exe"
    roaming_miktex = Path(os.environ.get("APPDATA", "")) / "MiKTeX"
    if miktex_cli.exists() and not roaming_miktex.exists():
        try:
            subprocess.run(
                [str(miktex_cli), "finish-setup"],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except Exception:
            pass

    initexmf = bin_dir / "initexmf.exe"
    if initexmf.exists():
        try:
            subprocess.run(
                [str(initexmf), "--set-config-value=[MPM]AutoInstall=1"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except Exception:
            pass


def extract_latex_errors(log_text: str, max_errors: int = 8) -> list[str]:
    lines = log_text.splitlines()
    errors: list[str] = []
    for idx, line in enumerate(lines):
        if line.startswith("! ") or "Fatal error" in line or "Emergency stop" in line:
            context = lines[max(0, idx - 1) : min(len(lines), idx + 6)]
            errors.append("\n".join(context))
            if len(errors) >= max_errors:
                break
    return errors


def extract_overfull_warnings(log_text: str) -> list[str]:
    warnings: list[str] = []
    pattern = re.compile(r"Overfull \\hbox \(([0-9.]+)pt too wide\) in paragraph at lines ([0-9\-]+)")
    for match in pattern.finditer(log_text):
        pts = float(match.group(1))
        if pts >= 10.0:
            warnings.append(f"Tràn lề ngang {pts:.1f}pt tại dòng {match.group(2)}")
    return warnings


def render_pdf_previews(pdf_path: Path, preview_dir: Path, dpi: int = 200) -> list[str]:
    preview_dir.mkdir(parents=True, exist_ok=True)
    stem = pdf_path.stem
    for old_png in preview_dir.glob(f"{stem}_page_*.png"):
        try:
            old_png.unlink()
        except OSError:
            pass

    rendered_paths: list[str] = []
    doc = fitz.open(str(pdf_path))
    try:
        zoom = dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)
        for page_idx in range(len(doc)):
            page = doc[page_idx]
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            out_png = preview_dir / f"{stem}_page_{page_idx + 1}.png"
            pix.save(str(out_png))
            rendered_paths.append(str(out_png.resolve()))
    finally:
        doc.close()
    return rendered_paths


def compile_tex(
    tex_path: Path,
    passes: int = 2,
    dpi: int = 200,
    timeout_sec: int = 300,
    engine: str | None = None,
) -> dict[str, Any]:
    tex_path = tex_path.resolve()
    if not tex_path.exists():
        return {"success": False, "error": f"Không tìm thấy file .tex: {tex_path}"}

    # Tự động nhúng header vào file .tex để dùng trực tiếp trên Overleaf không cần thư mục templates/
    inline_header_for_overleaf(tex_path)

    dashed_violations = check_forbidden_dashed_styles(tex_path)
    if dashed_violations:
        return {
            "success": False,
            "error": "Vi phạm quy tắc hình học phẳng: Không được dùng nét đứt!",
            "errors": dashed_violations,
        }

    chosen_engine = engine or detect_preferred_engine(tex_path)
    engine_bin = find_tex_engine(chosen_engine)
    if not engine_bin:
        return {
            "success": False,
            "error": f"Không tìm thấy trình biên dịch {chosen_engine}. Vui lòng kiểm tra cài đặt MiKTeX.",
        }

    is_miktex = "miktex" in str(engine_bin).lower()
    if is_miktex:
        configure_miktex_auto_install(engine_bin)

    work_dir = tex_path.parent
    env = os.environ.copy()
    env["PATH"] = f"{engine_bin.parent}{os.pathsep}{env.get('PATH', '')}"

    target_pdf = work_dir / f"{tex_path.stem}.pdf"
    pdf_locked = False
    if target_pdf.exists():
        try:
            with open(target_pdf, "ab"):
                pass
        except OSError:
            pdf_locked = True

    job_stem = f"{tex_path.stem}_moi" if pdf_locked else tex_path.stem

    cmd = [
        str(engine_bin),
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        f"-jobname={job_stem}",
    ]
    if is_miktex:
        cmd.append("--enable-installer")
    cmd.append(tex_path.name)

    last_stdout = ""
    # Chạy 2 lượt để gói `background` (watermark) và đánh số trang đồng bộ vị trí chuẩn
    for run_idx in range(1, passes + 1):
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(work_dir),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_sec,
                check=False,
            )
            last_stdout = (proc.stdout or "") + "\n" + (proc.stderr or "")
        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "error": f"Quá thời gian biên dịch ({timeout_sec}s) ở lượt {run_idx}.",
            }

        log_file = work_dir / f"{job_stem}.log"
        log_content = log_file.read_text(encoding="utf-8", errors="replace") if log_file.exists() else last_stdout

        if proc.returncode != 0:
            errors = extract_latex_errors(log_content)
            return {
                "success": False,
                "engine": chosen_engine,
                "return_code": proc.returncode,
                "pass": run_idx,
                "errors": errors or [last_stdout[-2000:]],
                "log_path": str(log_file),
            }

    pdf_path = work_dir / f"{job_stem}.pdf"
    if not pdf_path.exists():
        return {"success": False, "error": "Lệnh chạy xong nhưng không tạo ra file PDF."}

    log_file = work_dir / f"{job_stem}.log"
    log_content = log_file.read_text(encoding="utf-8", errors="replace") if log_file.exists() else last_stdout
    overfull = extract_overfull_warnings(log_content)

    preview_dir = work_dir / "previews"
    previews = render_pdf_previews(pdf_path, preview_dir, dpi=dpi)

    for stem_clean in {tex_path.stem, job_stem}:
        for ext in (".aux", ".out", ".toc", ".log"):
            aux_file = work_dir / f"{stem_clean}{ext}"
            if aux_file.exists():
                try:
                    aux_file.unlink()
                except OSError:
                    pass

    return {
        "success": True,
        "engine": str(engine_bin),
        "pdf_path": str(pdf_path.resolve()),
        "page_count": len(previews),
        "preview_images": previews,
        "overfull_warnings": overfull,
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Biên dịch LaTeX (pdfLaTeX/XeLaTeX) và xuất ảnh PNG kiểm tra.")
    parser.add_argument("tex_file", help="Đường dẫn tới file .tex cần biên dịch")
    parser.add_argument("--passes", type=int, default=2, help="Số lượt chạy (mặc định: 2)")
    parser.add_argument("--dpi", type=int, default=200, help="Độ phân giải ảnh PNG xuất ra (mặc định: 200)")
    parser.add_argument("--engine", choices=["pdflatex", "xelatex"], default=None, help="Ép chọn engine")
    args = parser.parse_args()

    result = compile_tex(Path(args.tex_file), passes=args.passes, dpi=args.dpi, engine=args.engine)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result.get("success") else 1)


if __name__ == "__main__":
    main()
