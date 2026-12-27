#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bộ kiểm thử tự động toàn diện cho CMATH TA Automation Hub.
Tuyệt đối KHÔNG ghi đè hay chỉnh sửa dữ liệu thật trên Google Sheets / Google Drive.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
import json
import sys
import tempfile
import threading
from pathlib import Path

import pymupdf as fitz
import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from answer_cloner import replace_worksheet_header  # noqa: E402
from cleanup_scheduler import (  # noqa: E402
    get_cleanup_status,
    register_drive_published_files,
    run_scheduled_cleanup,
)
from cmath_naming import (  # noqa: E402
    build_answer_filename,
    build_notes_filename,
    build_session_folder_name,
    build_worksheet_filename,
    build_zalo_message,
    extract_drive_id,
    extract_worksheet_metadata,
    merge_pdfs,
    shift_date_to_class_weekday,
    suggest_next_buoi,
)
from comment_engine import (  # noqa: E402
    VALID_SKILL_LEVELS,
    analyze_btvn_columns,
    build_session_preview,
    classify_missing_level,
    classify_wrong_level,
    col_idx_to_a1,
    count_problem_items,
    discover_sessions,
    extract_core_topic,
    generate_btvn_comment,
    is_attended,
    is_geometry_topic,
    load_classes,
    load_templates,
    normalize_level,
    parse_missing_and_wrong,
)
from datetime import date
from form_submitter import (  # noqa: E402
    _collect_visible_form_alerts,
    _extract_auth_and_account,
    _is_form_submitted_page,
    compute_class_deadlines,
    extract_header_from_tex,
    load_form_links,
    load_form_schemas,
    map_submission_to_form_fields,
    normalize_date_iso,
    normalize_short_class_code,
    parse_form_dom_items,
    parse_schedule_weekday,
    record_form_submission,
    load_form_submissions,
)
from gemini_solver import resolve_antigravity_model  # noqa: E402
from google_client import DEFAULT_OAUTH_PROXY_URL, GoogleWorkspaceClient  # noqa: E402
from ta_hub_app import OUTPUT_DIR, build_server, normalize_class_entry, resolve_default_form_url  # noqa: E402


def test_col_idx_to_a1() -> None:
    assert col_idx_to_a1(0) == "A"
    assert col_idx_to_a1(1) == "B"
    assert col_idx_to_a1(12) == "M"
    assert col_idx_to_a1(16) == "Q"
    assert col_idx_to_a1(25) == "Z"
    assert col_idx_to_a1(26) == "AA"
    assert col_idx_to_a1(27) == "AB"
    assert col_idx_to_a1(51) == "AZ"
    assert col_idx_to_a1(52) == "BA"
    assert col_idx_to_a1(103) == "CZ"
    print("[PASS] test_col_idx_to_a1")


def test_extract_core_topic() -> None:
    cases = [
        ("Nội dung bài học buổi trước: Tứ giác nội tiếp 2", "tứ giác nội tiếp"),
        ("Nội dung bài học buổi trước: Luyện tập góc 3", "góc"),
        ("Nội dung bài học buổi trước: Đại cương góc và đường tròn", "góc và đường tròn"),
        ("Nội dung bài học buổi trước: Đường tròn nội tiếp, bàng tiếp 1", "đường tròn nội tiếp, bàng tiếp"),
        ("Nội dung bài học buổi trước: Số vô tỉ - Căn bậc hai - số thực 2", "số vô tỉ, căn bậc hai và số thực"),
        ("Nội dung bài học buổi trước: Các phép biến đổi biểu thức 2", "các phép biến đổi biểu thức"),
        ("Nội dung bài học buổi trước: Số hữu tỉ (2)", "số hữu tỉ"),
        ("Nội dung bài học buổi trước: Ôn tập HTL và TSLG của góc nhọn (Buổi 3)", "HTL và TSLG của góc nhọn"),
        ("Nội dung bài học buổi trước: không có", ""),
        ("", ""),
    ]
    for raw, expected in cases:
        got = extract_core_topic(raw)
        assert got == expected, f"extract_core_topic({raw!r}) = {got!r}, expected {expected!r}"
    assert is_geometry_topic("tứ giác nội tiếp") is True
    assert is_geometry_topic("hai tam giác bằng nhau") is True
    assert is_geometry_topic("các phép biến đổi biểu thức") is False
    assert is_geometry_topic("đồng dư thức") is False
    print("[PASS] test_extract_core_topic")


def test_item_counting_and_thresholds() -> None:
    assert count_problem_items("") == 0
    assert count_problem_items("0") == 0
    assert count_problem_items("không") == 0
    assert count_problem_items("3b") == 1
    assert count_problem_items("Bài 5") == 1
    assert count_problem_items("2, 4") == 2
    assert count_problem_items("3(a,b)") == 2
    assert count_problem_items("2ab") == 2
    assert count_problem_items("2a-c") == 3
    assert count_problem_items("4-7") == 4
    assert count_problem_items("7 đến 10") == 4
    assert count_problem_items("1a, b, 2c, 3") == 4
    assert count_problem_items("Bài 1ab, 2cd") == 4

    # Ngưỡng thiếu nhiều: >10 ý lấy sàn 40% (floor), <=10 ý lấy trần 40% (ceil)
    assert classify_missing_level(0, 10) == "full"
    assert classify_missing_level(1, 10) == "missing_few"
    assert classify_missing_level(2, 10) == "missing_few"
    assert classify_missing_level(3, 10) == "missing_some"
    assert classify_missing_level(4, 10) == "missing_many"  # <=10: ceil(4.0) = 4

    # Phiếu <=10 ý lấy trần: 5 ý -> ceil(2.0)=2; 7 ý -> ceil(2.8)=3 (thiếu 2 ý vẫn là gần đủ!)
    assert classify_missing_level(3, 5) == "missing_many"
    assert classify_missing_level(4, 5) == "missing_many"
    assert classify_missing_level(2, 7) == "missing_few"
    assert classify_missing_level(3, 7) == "missing_many"   # <=10: ceil(2.8) = 3

    # Phiếu >10 ý lấy sàn: 17 ý -> floor(6.8)=6; 12 ý -> floor(4.8)=4
    assert classify_missing_level(2, 17) == "missing_few"
    assert classify_missing_level(3, 17) == "missing_some"
    assert classify_missing_level(4, 17) == "missing_several"
    assert classify_missing_level(5, 17) == "missing_several"
    assert classify_missing_level(6, 17) == "missing_many"

    assert classify_missing_level(2, 12) == "missing_few"
    assert classify_missing_level(3, 12) == "missing_some"
    assert classify_missing_level(4, 12) == "missing_many"  # >10: floor(4.8) = 4

    # Mức bài sai: 0=none, 1=one, 2..3=few, >=4=many
    assert classify_wrong_level(0) == "none"
    assert classify_wrong_level(1) == "one"
    assert classify_wrong_level(2) == "few"
    assert classify_wrong_level(3) == "few"
    assert classify_wrong_level(4) == "many"
    assert classify_wrong_level(6) == "many"

    # Bỏ cảnh báo 'Làm đúng < Đã làm' khi cột bài sai trống (chấm nửa ý)
    hm, hw, warns = parse_missing_and_wrong("8/10", "6,5/8", "", "9, 10")
    assert hm is True and hw is False and warns == [], f"Không được cảnh báo khi chấm nửa điểm: {warns}"
    hm2, hw2, warns2 = parse_missing_and_wrong("10/10", "8,5/10", "0", "0")
    assert hm2 is False and hw2 is False and warns2 == []

    # Tính số ý thiếu = tổng giao - đã làm; số ý sai = đã làm - làm đúng
    a1 = analyze_btvn_columns("12/16", "12/12", "", "4g,11,12")
    assert a1["missing_count"] == 4 and a1["wrong_count"] == 0 and a1["missing_level"] == "missing_several"

    a2 = analyze_btvn_columns("11/16", "9/11", "9bc", "10b,11,12,4g")
    assert a2["missing_count"] == 5 and a2["wrong_count"] == 2 and a2["wrong_level"] == "few"

    a3 = analyze_btvn_columns("10/10", "6/10", "3, 5", "0")
    assert a3["missing_count"] == 0 and a3["wrong_count"] == 4 and a3["wrong_level"] == "many"

    a4 = analyze_btvn_columns("5/7", "4/7", "10", "8 13")
    assert a4["missing_count"] == 2 and a4["wrong_count"] == 1 and a4["missing_level"] == "missing_few" and a4["wrong_level"] == "one"

    a5 = analyze_btvn_columns("8/10", "6,5/8", "", "9, 10")
    assert a5["missing_count"] == 2 and a5["wrong_count"] == 0 and a5["has_wrong"] is False and a5["warnings"] == []

    # Fallback về count_problem_items nếu không có phân số ở cột Đã làm / Làm đúng
    a6 = analyze_btvn_columns("", "", "2a, 3b", "9, 10")
    assert a6["missing_count"] == 2 and a6["wrong_count"] == 2
    print("[PASS] test_item_counting_and_thresholds")


def test_zero_contradiction_invariants() -> None:
    tpl = load_templates()
    forbidden_when_full = [
        "gần đủ",
        "chưa làm được",
        "thiếu nhiều",
        "làm được ít",
        "làm được rất ít",
        "chưa được nhiều",
        "còn bỏ",
    ]
    forbidden_when_missing = ["hoàn thành đầy đủ", "làm đủ", "nộp đủ", "hoàn thành đủ"]
    forbidden_when_no_wrong = ["sai sót", "làm sai", "bài sai", "sai vài ý", "sai nhiều ý", "chưa chính xác", "tính toán", "lỗi sai"]

    checked = 0
    for profile, subject_modes, topic in [
        ("grade9", ["geometry"], "tứ giác nội tiếp"),
        ("grade9", ["algebra"], "phương trình bậc hai"),
        ("grade9", ["auto"], "tứ giác nội tiếp"),
        ("grade9", ["auto"], "căn thức bậc hai"),
        ("grade7", ["algebra"], "các phép biến đổi biểu thức"),
        ("grade7", ["geometry"], "hai tam giác bằng nhau"),
        ("grade7", ["auto"], "đồng dư thức"),
        ("grade7", ["auto"], "tam giác cân"),
    ]:
        for sm in subject_modes:
            for kn in VALID_SKILL_LEVELS:
                for tb in ("tốt", "rất tốt", "khá tốt", "khá"):
                    for m_cnt, tot in ((0, 10), (1, 10), (3, 10), (5, 17), (4, 10)):  # full, missing_few, missing_some, missing_several, missing_many
                        for w_cnt in (0, 1, 2, 4):  # none, one, few, many
                            txt = generate_btvn_comment(
                                profile_key=profile,
                                ki_nang=kn,
                                trinh_bay=tb,
                                has_missing=(m_cnt > 0),
                                has_wrong=(w_cnt > 0),
                                core_topic=topic,
                                subject_mode=sm,
                                templates_cfg=tpl,
                                missing_count=m_cnt,
                                wrong_count=w_cnt,
                                total_items=tot,
                            )
                            low = txt.lower()
                            lines = txt.splitlines()
                            assert len(lines) == 2
                            assert lines[0].startswith("-BTVN:")
                            assert lines[1].startswith("-Trên lớp:")
                            assert topic in low

                            m_lvl = classify_missing_level(m_cnt, tot)
                            if m_lvl == "full":
                                assert ("đầy đủ" in low or "đủ" in low), f"Thiếu ý làm đủ: {txt}"
                                for bad in forbidden_when_full:
                                    assert bad not in low, f"Mâu thuẫn (m_cnt=0 chứa '{bad}'): {txt}"
                            else:
                                for bad in forbidden_when_missing:
                                    assert bad not in low, f"Mâu thuẫn (m_cnt={m_cnt} chứa '{bad}'): {txt}"
                                if m_lvl == "missing_few":
                                    assert "gần đủ" in low and "thiếu nhiều" not in low, f"Thiếu 1-2 ý phải 'gần đủ': {txt}"
                                elif m_lvl == "missing_some":
                                    assert "một số ý" in low and "thiếu nhiều" not in low, f"Thiếu 3 ý phải 'một số ý': {txt}"
                                elif m_lvl == "missing_several":
                                    assert "vài ý" in low and "thiếu nhiều" not in low, f"Thiếu >=4 ý (<40%) phải 'vài ý': {txt}"
                                elif m_lvl == "missing_many":
                                    assert "thiếu nhiều" in low and "gần đủ" not in low, f"Thiếu >=40% phải 'thiếu nhiều': {txt}"

                            if w_cnt == 0:
                                for bad in forbidden_when_no_wrong:
                                    assert bad not in low, f"Mâu thuẫn (w_cnt=0 chứa '{bad}'): {txt}"
                            else:
                                assert "chữa kĩ lại bài sai" in low, f"Có bài sai phải nhắc chữa kĩ lại bài sai: {txt}"
                                if m_cnt > 0:
                                    assert "bài chưa làm được" in low, f"Vừa thiếu vừa sai phải nhắc bài chưa làm được: {txt}"
                                if w_cnt == 1:
                                    assert "sai vài ý" not in low and "sai nhiều ý" not in low, f"Sai 1 ý không nhắc vài/nhiều ý: {txt}"
                                elif w_cnt in (2, 3):
                                    assert "sai vài ý" in low and "sai nhiều ý" not in low, f"Sai 2-3 ý phải 'sai vài ý': {txt}"
                                else:
                                    assert "sai nhiều ý" in low and "sai vài ý" not in low, f"Sai >=4 ý phải 'sai nhiều ý': {txt}"

                                is_alg = (sm == "algebra") or (sm == "auto" and not is_geometry_topic(topic))
                                if is_alg:
                                    assert "tính toán" in low, f"Đại số có bài sai phải nhắc 'tính toán': {txt}"
                                else:
                                    assert "tính toán" not in low and "lập luận" in low, f"Hình học không nhắc 'tính toán': {txt}"

                            if tb in {"tốt", "rất tốt"}:
                                assert "trình bày tốt" in low, f"Trình bày tốt phải có 'trình bày tốt': {txt}"
                            elif tb == "khá":
                                assert "trình bày chưa được sạch đẹp, cần chú ý cẩn thận hơn" in low, f"Trình bày khá thiếu ý nhắc sạch đẹp: {txt}"
                            else:
                                assert "cần trình bày cẩn thận hơn" in low, f"Trình bày khá tốt thiếu ý nhắc: {txt}"
                            checked += 1

    print(f"[PASS] test_zero_contradiction_invariants ({checked} tổ hợp đều sạch 100% mâu thuẫn)")


def test_session_discovery_and_preview() -> None:
    # Xây lưới chuẩn 15 cột mô phỏng 2 block ngang (col 1..12 và col 16..27)
    grid = [["" for _ in range(30)] for _ in range(20)]
    for r in range(20):
        grid[r][0] = "Tháng 12"

    # Block 2 bắt đầu từ cột Q (index 16)
    c0 = 16
    grid[1][c0] = "LỚP TX_9HC3A: Ngày 19/12/2026"
    grid[2][c0] = "Nội dung bài học: Tứ giác nội tiếp 4"
    grid[3][c0] = "Nội dung bài học buổi trước: Tứ giác nội tiếp 3"
    headers = [
        "STT",
        "MHV",
        "Họ và tên",
        "Email",
        "Tham gia",
        "Tổng số BTVN đã làm",
        "Tổng số BTVN làm đúng",
        "Tên bài sai",
        "Tên bài thiếu",
        "Trình bày",
        "Kĩ năng",
        "Nhận xét HS",
    ]
    for i, h in enumerate(headers):
        grid[4][c0 + i] = h

    students = [
        # 1. Đã có nhận xét -> LOCKED_EXISTING
        ["1", "101", "Nguyễn An", "a@m", "1", "10/10", "10/10", "0", "0", "Tốt", "Rất tốt", "-BTVN: Ghi tay sẵn."],
        # 2. Nghỉ học -> SKIP_ABSENT
        ["2", "102", "Trần Bình", "b@m", "PHXN", "", "", "", "", "", "", ""],
        # 3. Trình bày = Khá -> nay tự nhận xét 'chưa được sạch đẹp, cần chú ý cẩn thận hơn'
        ["3", "103", "Lê Chi", "c@m", "1", "8/10", "8/8", "0", "9,10", "Khá", "Khá", ""],
        # 4. Đi học, quên nộp bài -> FILL_CLASS_ONLY (Lượt 2)
        ["4", "104", "Phạm Dũng", "d@m", "1OL", "0 - Quên nộp bài", "", "", "", "", "", ""],
        # 5. Làm đủ, không sai, lỗi gõ tắt 'tôt' / 'rât tốt' -> FILL_BTVN_AND_CLASS
        ["5", "105", "Hoàng Em", "e@m", "1", "10/10", "10/10", "", "0", "tôt", "rât tốt", ""],
        # 6. Làm thiếu, không sai, lỗi gõ 'trunh bình' -> FILL_BTVN_AND_CLASS
        ["6", "106", "Vũ Giang", "g@m", "1", "5/10", "5/5", "0", "6,7,8,9,10", "Khá tốt", "trunh bình", ""],
        # 7. Cảnh báo lệch cột: đã làm 8/10 nhưng cột bài thiếu để trống
        ["7", "107", "Đỗ Hải", "h@m", "1", "8/10", "6/8", "2,4", "", "Tốt", "Khá", ""],
        # 8. Trình bày = Trung bình -> MANUAL_PRESENTATION_NOTE (để trống cho trợ giảng tự note)
        ["8", "108", "Lê Đức", "cd@m", "1", "8/10", "8/8", "0", "9,10", "Trung bình", "Khá", ""],
    ]
    for idx, st in enumerate(students):
        for j, val in enumerate(st):
            grid[5 + idx][c0 + j] = val
    grid[5 + len(students)][c0] = "Sĩ số"

    sessions = discover_sessions(grid)
    assert len(sessions) == 1
    assert sessions[0]["core_topic"] == "tứ giác nội tiếp"

    classes = load_classes()
    cls9 = next(c for c in classes if c["id"] == "26TX.9HC3A")
    pv = build_session_preview(grid, sessions[0]["header_row"], sessions[0]["tb_col"], cls9)
    assert pv["nx_col_a1"] == "AB"
    by_name = {r["name"]: r for r in pv["rows"]}

    assert by_name["Nguyễn An"]["status"] == "LOCKED_EXISTING"
    assert by_name["Nguyễn An"]["generated_comment"] == ""
    assert by_name["Trần Bình"]["status"] == "SKIP_ABSENT"
    assert by_name["Trần Bình"]["generated_comment"] == ""
    assert by_name["Lê Chi"]["status"] == "FILL_BTVN_AND_CLASS"
    assert "trình bày chưa được sạch đẹp, cần chú ý cẩn thận hơn" in by_name["Lê Chi"]["generated_comment"].lower()
    assert by_name["Lê Đức"]["status"] == "MANUAL_PRESENTATION_NOTE"
    assert by_name["Lê Đức"]["generated_comment"] == ""
    assert by_name["Phạm Dũng"]["status"] == "FILL_CLASS_ONLY"
    assert by_name["Phạm Dũng"]["generated_comment"].startswith("-Trên lớp:")
    assert by_name["Hoàng Em"]["status"] == "FILL_BTVN_AND_CLASS"
    assert by_name["Hoàng Em"]["cell_a1"] == "'Trang tính1'!AB10"
    assert "đầy đủ" in by_name["Hoàng Em"]["generated_comment"].lower()
    assert "sai" not in by_name["Hoàng Em"]["generated_comment"].lower()
    assert by_name["Vũ Giang"]["status"] == "FILL_BTVN_AND_CLASS"
    assert "cần trình bày cẩn thận hơn" in by_name["Vũ Giang"]["generated_comment"].lower()
    assert "sai" not in by_name["Vũ Giang"]["generated_comment"].lower()
    assert by_name["Đỗ Hải"]["warnings"], "Phải có cảnh báo khi Đã làm 8/10 nhưng cột bài thiếu trống"
    print("[PASS] test_session_discovery_and_preview")


def test_cmath_naming_and_merge() -> None:
    assert build_session_folder_name(26, "19/12/2026", "Tứ giác nội tiếp 4") == "Buổi 26 (ngày 19/12/2026): Tứ giác nội tiếp 4"
    assert build_session_folder_name(26, "2026-12-19", "Tứ giác nội tiếp 4") == "Buổi 26 (ngày 19/12/2026): Tứ giác nội tiếp 4"
    assert build_notes_filename("TX_9HC3A", "19/12/2026") == "[TX_9HC3A] Vở ghi ngày 19_12_2026.pdf"
    assert build_notes_filename("TX_9HC3A", "2026-12-19") == "[TX_9HC3A] Vở ghi ngày 19_12_2026.pdf"
    assert build_worksheet_filename("TX_9HC3A", "19/12/2026") == "[TX_9HC3A] Bài tập về nhà ngày 19_12_2026.pdf"
    assert build_worksheet_filename("TX_9HC3A", "2026-12-19") == "[TX_9HC3A] Bài tập về nhà ngày 19_12_2026.pdf"
    assert build_answer_filename("TX_9HC3A", "12/12/2026") == "[TX_9HC3A] Đáp án bài tập về nhà ngày 12_12_2026.pdf"
    assert build_answer_filename("TX_9HC3A", "2026-12-12") == "[TX_9HC3A] Đáp án bài tập về nhà ngày 12_12_2026.pdf"
    assert extract_drive_id("https://drive.google.com/drive/folders/1SampleDriveFolderId1234567890ABCD?usp=sharing") == "1SampleDriveFolderId1234567890ABCD"
    assert suggest_next_buoi(["Buổi 24 (ngày 5/12/2026)", "Buổi 25 (ngày 12/12/2026): TGNT 3"]) == 26
    zmsg = build_zalo_message("19/12/2026", "12/12/2026")
    assert "19/12" in zmsg and "12/12" in zmsg and "không nhận thêm bài nộp muộn" in zmsg
    zmsg_iso = build_zalo_message("2026-12-19", "2026-12-12")
    assert zmsg_iso == zmsg

    with tempfile.TemporaryDirectory() as td:
        p1, p2, pout = Path(td) / "a.pdf", Path(td) / "b.pdf", Path(td) / "merged.pdf"
        for p, label in [(p1, "Page 1"), (p2, "Page 2")]:
            d = fitz.open()
            pg = d.new_page()
            pg.insert_text((72, 72), label)
            d.save(str(p))
            d.close()
        merge_pdfs(p1, p2, pout)
        with fitz.open(str(pout)) as dm:
            assert len(dm) == 2
    print("[PASS] test_cmath_naming_and_merge")


def test_answer_cloner_balanced_braces() -> None:
    sample_tex = r"""\documentclass{article}
\newcommand{\MakeWorksheetHeader}[4]{%
  \textbf{#1} #2 #3 #4
}
\begin{document}
\MakeWorksheetHeader
  {TỨ GIÁC NỘI TIẾP ($\Delta ABC$)}
  {Bài 6 đến Bài 12 (phần BTVN).}
  {Toán cận chuyên - 9HC3A}
  {12/12/2026}
Nội dung lời giải...
\end{document}
"""
    cloned = replace_worksheet_header(
        sample_tex,
        new_subject="Toán cận chuyên - 9HC2",
        new_date="13/12/2026",
    )
    assert r"\newcommand{\MakeWorksheetHeader}[4]" in cloned
    assert r"{TỨ GIÁC NỘI TIẾP ($\Delta ABC$)}" in cloned
    assert r"{Toán cận chuyên - 9HC2}" in cloned
    assert r"{13/12/2026}" in cloned
    assert r"{Toán cận chuyên - 9HC3A}" not in cloned

    cloned_iso = replace_worksheet_header(
        sample_tex,
        new_subject="Toán cận chuyên - 9HC1A",
        new_date="2026-12-14",
    )
    assert r"{Toán cận chuyên - 9HC1A}" in cloned_iso
    assert r"{14/12/2026}" in cloned_iso
    print("[PASS] test_answer_cloner_balanced_braces")


def test_http_server_endpoints() -> None:
    server = build_server("127.0.0.1", 0)
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{port}"
    try:
        r_root = requests.get(f"{base}/", timeout=10)
        assert r_root.status_code == 200 and "CMATH TA Automation Hub" in r_root.text
        html = r_root.text
        # UX 1: 1 khung kéo-thả nhiều file duy nhất ở Tab 3
        assert 'id="dzBundle"' in html and 'id="fileBundle"' in html and "multiple" in html
        assert 'id="dzNotes"' not in html and 'id="dzWorksheet"' not in html and 'id="dzAnswer"' not in html
        # UX 2: Tách chọn từng lớp 9 riêng biệt ở Tab 2 (không còn gộp nhóm 3 lớp)
        assert 'id="svClass"' in html and 'id="clClassList"' in html
        assert "Nhóm 3 lớp Hình 9" not in html
        # UX 3: Toàn bộ ô chọn ngày dùng lịch (<input type="date">)
        assert 'type="date" id="svAssignedDate"' in html
        assert 'type="date" id="drCurDate"' in html
        assert 'type="date" id="drPrevDate"' in html
        assert 'type="date" class="cl-class-date"' in html
        # Stitch Desktop Sidebar redesign & CMATH logo endpoint
        assert "<aside" in html and 'data-tab="sheets"' in html and 'data-tab="drive"' in html
        assert 'id="accountPopover"' in html and 'id="accountMenuBtn"' in html
        assert 'id="addClassDrawer"' in html and 'id="sidebarClassesCount"' in html
        assert 'id="advSettingsDetails"' in html
        assert 'id="svAutoSubmitForm"' in html and 'id="clAutoSubmitForm"' in html
        assert 'id="btnSubmitFormFromDrive"' not in html and 'id="sidebarDeadlinesWrap"' in html
        assert 'id="unifiedFormHistoryList"' in html and 'id="cleanupCard"' in html
        assert 'id="flUrl6"' in html and 'id="flUrl9"' in html
        assert 'value="gemini-4-hydrogen"' in html and 'value="gemini-4-hydrogen-high"' in html and "Hydrogen" in html
        assert resolve_antigravity_model("gemini-4-hydrogen") == ("Gemini Hydrogen (Medium)", "flash")
        assert resolve_antigravity_model("gemini-4-hydrogen-high") == ("Gemini Hydrogen (High)", "flash")
        assert resolve_antigravity_model("gemini-4-neon") == ("Gemini Neon (Medium)", "pro")

        # OAuth Proxy fallback test (when user has no local client_secret.json)
        gc_proxy = GoogleWorkspaceClient(port=8568)
        gc_proxy._load_client_config = lambda: None  # type: ignore[method-assign]
        proxy_auth_url = gc_proxy.build_oauth_authorize_url(select_account=True)
        assert proxy_auth_url.startswith(DEFAULT_OAUTH_PROXY_URL + "/login?")
        assert "127.0.0.1%3A8568%2Foauth2callback" in proxy_auth_url
        assert "select_account" in proxy_auth_url
        r_logo = requests.get(f"{base}/assets/cmath-logo.png", timeout=10)
        assert r_logo.status_code == 200 and "image/png" in r_logo.headers.get("Content-Type", "")

        # Dynamic class normalization test (adding a brand-new class from UI)
        norm = normalize_class_entry({
            "id": "27TX.8HC1",
            "grade": "8",
            "teacher": "Nguyễn Văn A",
            "schedule": "Tối Thứ 5",
            "sheet_id": "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjKlMnOpQrStUvWxYz123456/edit",
            "drive_folder_id": "https://drive.google.com/drive/folders/1ZyXwVuTsRqPoNmLkJiHgFeDcBa987654?usp=sharing",
        })
        assert norm["code"] == "8HC1"
        assert norm["prefix"] == "TX_8HC1"
        assert norm["profile"] == "grade9"
        assert norm["subject_type"] == "geometry"
        assert norm["header_subject"] == "Toán cận chuyên - 8HC1"
        assert norm["sheet_id"] == "1AbCdEfGhIjKlMnOpQrStUvWxYz123456"
        assert norm["drive_folder_id"] == "1ZyXwVuTsRqPoNmLkJiHgFeDcBa987654"

        r_boot = requests.get(f"{base}/api/bootstrap", timeout=10)
        assert r_boot.status_code == 200
        boot = r_boot.json()
        assert boot["success"] is True and len(boot["classes"]) >= 4
        assert "antigravity_available" in boot
        assert boot["form_submissions"] == []  # Lịch sử phiên mới phải trống khi khởi động lại app
        assert "cleanup_status" in boot

        r_tpl = requests.get(f"{base}/api/templates", timeout=10)
        assert r_tpl.status_code == 200 and "grade9" in r_tpl.json()["templates"]["profiles"]

        r_pv = requests.post(
            f"{base}/api/preview_sample",
            json={
                "profile": "grade7",
                "ki_nang": "khá",
                "trinh_bay": "khá tốt",
                "has_missing": False,
                "has_wrong": True,
                "raw_prev_topic": "Nội dung bài học buổi trước: Các phép biến đổi biểu thức 2",
            },
            timeout=10,
        )
        assert r_pv.status_code == 200
        pv_data = r_pv.json()
        assert pv_data["core_topic"] == "các phép biến đổi biểu thức"
        assert "đầy đủ" in pv_data["comment"].lower()
        assert "tính toán" in pv_data["comment"].lower()
        assert "gần đủ" not in pv_data["comment"].lower()

        r_up = requests.post(
            f"{base}/api/stage_upload",
            headers={"X-Filename": "test_vo_ghi.pdf", "X-Slot": "test"},
            data=b"%PDF-1.4 test content",
            timeout=10,
        )
        assert r_up.status_code == 200 and r_up.json()["success"] is True
        staged_p = Path(r_up.json()["path"])
        assert staged_p.exists()
        staged_p.unlink()

        # Form endpoints: /api/form/links, /api/form/history, /api/form/submit (dry_run_mapping_only)
        r_fl = requests.get(f"{base}/api/form/links", timeout=10)
        assert r_fl.status_code == 200 and r_fl.json()["success"] is True
        assert "9" in r_fl.json()["form_links"]["grades"]

        r_fh = requests.get(f"{base}/api/form/history", timeout=10)
        assert r_fh.status_code == 200 and r_fh.json()["success"] is True
        assert isinstance(r_fh.json()["deadlines"], list)

        # Chặn path traversal ngoài thư mục output/
        r_bad = requests.post(
            f"{base}/api/form/submit",
            json={
                "class_id": "26TX.9HC3A",
                "pdf_path": str((PROJECT_ROOT / "config" / "classes.json").resolve()),
                "topic_title": "Test",
                "assigned_date": "2026-12-19",
                "review_date": "2026-12-26",
                "dry_run_mapping_only": True,
            },
            timeout=10,
        )
        assert r_bad.status_code == 400 and r_bad.json()["success"] is False

        # Test dry_run_mapping_only với file PDF tạm nằm trong output/
        if load_form_schemas().get("forms", {}).get("9"):
            tmp_pdf = OUTPUT_DIR / "_test_form_mapping_tmp.pdf"
            tmp_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
            try:
                r_dry = requests.post(
                    f"{base}/api/form/submit",
                    json={
                        "class_id": "26TX.9HC3A",
                        "pdf_path": str(tmp_pdf.resolve()),
                        "topic_title": "Tứ giác nội tiếp (Buổi 3)",
                        "assigned_date": "2026-12-19",
                        "review_date": "2026-12-26",
                        "dry_run_mapping_only": True,
                    },
                    timeout=10,
                )
                assert r_dry.status_code == 200
                dry_data = r_dry.json()
                assert dry_data["success"] is True and dry_data["status"] == "dry_run_mapping"
                by_title = {a["title"]: a["value"] for a in dry_data["actions"]}
                assert by_title["Lớp"] == "9HC3A"
                assert by_title["Ngày ra đề"] == "2026-12-19"
                assert by_title["Ngày chữa bài"] == "2026-12-26"
            finally:
                if tmp_pdf.exists():
                    tmp_pdf.unlink()
    finally:
        server.shutdown()
        server.server_close()
    print("[PASS] test_http_server_endpoints")


def test_form_links_and_normalize_class() -> None:
    cfg = load_form_links()
    grades = cfg.get("grades", {})
    for g in ("6", "7", "8", "9", "THPT"):
        assert g in grades and grades[g].get("url"), f"Thiếu form_links cho khối {g}"
    raw_dump = json.dumps(cfg, ensure_ascii=False)
    assert "PkJSxzsHEnRapqUQ7" not in raw_dump, "Không được chứa link Cầu Giấy!"
    assert cfg.get("default_mode") == "auto_submit"
    assert cfg.get("ta_email") and "@" in cfg.get("ta_email", "")

    assert resolve_default_form_url("6") == grades["6"]["url"]
    assert resolve_default_form_url("7") == grades["7"]["url"]
    assert resolve_default_form_url("8") == grades["8"]["url"]
    assert resolve_default_form_url("9") == grades["9"]["url"]
    assert resolve_default_form_url("10") == grades["THPT"]["url"]

    c6 = normalize_class_entry({"id": "27TX.6C1", "grade": "6"})
    assert c6["form_btvn_url"] == grades["6"]["url"]
    c8 = normalize_class_entry({"id": "27TX.8A1", "grade": "8"})
    assert c8["form_btvn_url"] == grades["8"]["url"]
    custom = normalize_class_entry({"id": "27TX.8A2", "grade": "8", "form_btvn_url": "https://example.org/custom-form"})
    assert custom["form_btvn_url"] == "https://example.org/custom-form"
    print("[PASS] test_form_links_and_normalize_class")


def test_form_dom_parser() -> None:
    sample_raw = [
        {"title": "Họ và tên trợ giảng *", "has_text_input": True},
        {"title": "Cơ sở", "required": True, "has_radiogroup": True, "options": ["Thanh Xuân", "Cầu Giấy"]},
        {"title": "Chọn lớp *", "has_listbox": True, "options": ["9HC3A", "9HC2", "9HC1A"]},
        {"title": "Ngày dạy", "required": False, "has_date": True},
        {"title": "File đáp án PDF", "required": True, "has_file_upload": True},
    ]
    parsed = parse_form_dom_items(sample_raw)
    assert len(parsed) == 5
    assert parsed[0]["title"] == "Họ và tên trợ giảng" and parsed[0]["required"] is True and parsed[0]["field_type"] == "short_text"
    assert parsed[1]["field_type"] == "radio" and parsed[1]["options"] == ["Thanh Xuân", "Cầu Giấy"]
    assert parsed[2]["field_type"] == "dropdown" and "9HC3A" in parsed[2]["options"]
    assert parsed[3]["field_type"] == "date" and parsed[3]["required"] is False
    assert parsed[4]["field_type"] == "file_upload" and parsed[4]["required"] is True
    print("[PASS] test_form_dom_parser")


def test_form_field_mapping_all_grades() -> None:
    assert normalize_short_class_code("26TX.9HC3A") == "9HC3A"
    assert normalize_short_class_code("TX_7C1") == "7C1"
    assert normalize_short_class_code("9HC2") == "9HC2"
    assert normalize_date_iso("19/12/2026") == "2026-12-19"
    assert normalize_date_iso("2026-12-26") == "2026-12-26"

    tex_sample = r"""\documentclass{article}
\begin{document}
\MakeWorksheetHeader
  {TỨ GIÁC NỘI TIẾP ($\Delta ABC$)}
  {Bài 6 đến Bài 12.}
  {Toán cận chuyên - 9HC3A}
  {19/12/2026}
\end{document}
"""
    hdr = extract_header_from_tex(tex_sample)
    assert hdr["topic_title"] == "TỨ GIÁC NỘI TIẾP (Δ ABC)"
    assert hdr["assigned_date_iso"] == "2026-12-19"

    schemas = load_form_schemas().get("forms", {})
    with tempfile.TemporaryDirectory() as td:
        fake_pdf = Path(td) / "[TX_9HC3A] Đáp án ngày 19_12_2026.pdf"
        fake_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")

        cases = [
            ("6", "26TX.6C1", "6C1"),
            ("7", "26TX.7C1", "7C1"),
            ("8", "26TX.8HC1", "8HC1"),
            ("9", "26TX.9HC3A", "9HC3A"),
        ]
        for grade, full_id, expected_short in cases:
            if grade not in schemas:
                continue
            fields = schemas[grade]["fields"]
            mapped = map_submission_to_form_fields(
                fields,
                {
                    "grade": grade,
                    "class_id": full_id,
                    "topic_title": "Chuyên đề Hình học",
                    "assigned_date": "19/12/2026",
                    "review_date": "26/12/2026",
                    "pdf_path": str(fake_pdf),
                },
            )
            assert mapped["ok"] is True, f"Mapping lỗi cho Khối {grade}: {mapped}"
            assert mapped["unmatched_required"] == []
            links_cfg = load_form_links()
            by_t = {a["title"]: a["value"] for a in mapped["actions"]}
            assert by_t["Họ và tên trợ giảng"] == links_cfg.get("ta_name")
            assert by_t["Email trợ giảng"] == links_cfg.get("ta_email")
            assert by_t["Lớp"] == expected_short
            assert by_t["Nội dung bài học"] == "Chuyên đề Hình học"
            assert by_t["Ngày ra đề"] == "2026-12-19"
            assert by_t["Ngày chữa bài"] == "2026-12-26"
            assert by_t["Đáp án BTVN"].endswith(".pdf")
            if grade == "6":
                assert by_t["Khối"] == "Khối 6"

        # Kiểm tra từ chối khi Ngày chữa bài < Ngày ra đề
        try:
            map_submission_to_form_fields(
                schemas.get("9", {}).get("fields", []),
                {
                    "grade": "9",
                    "class_code": "9HC3A",
                    "topic_title": "Test",
                    "assigned_date": "2026-12-26",
                    "review_date": "2026-12-19",
                    "pdf_path": str(fake_pdf),
                },
            )
            raise AssertionError("Phải báo lỗi khi review_date < assigned_date")
        except ValueError:
            pass
    print("[PASS] test_form_field_mapping_all_grades")


def test_form_deadlines_and_history() -> None:
    assert parse_schedule_weekday("Tối Thứ 7") == 5
    assert parse_schedule_weekday("Sáng Chủ Nhật") == 6
    assert parse_schedule_weekday("Tối Thứ 2") == 0

    with tempfile.TemporaryDirectory() as td:
        hist_p = Path(td) / "subs.json"
        record_form_submission(
            {"class_id": "26TX.9HC3A", "class_code": "9HC3A", "review_date": "2026-12-26", "status": "submitted"},
            path=hist_p,
        )
        subs = load_form_submissions(path=hist_p)
        assert len(subs) == 1 and subs[0]["class_code"] == "9HC3A"

        # Giả sử hôm nay là Thứ 6 (2026-12-25):
        # - 9HC3A (Tối Thứ 7, 26/12): đã nộp -> submitted
        # - 9HC2 (Sáng Chủ Nhật, 27/12): còn 2 ngày -> due_soon
        # - 9HC1A (Tối Thứ 7, 26/12): chưa nộp, còn 1 ngày -> urgent
        sample_classes = [
            {"id": "26TX.9HC3A", "code": "9HC3A", "grade": "9", "schedule": "Tối Thứ 7"},
            {"id": "26TX.9HC2", "code": "9HC2", "grade": "9", "schedule": "Sáng Chủ Nhật"},
            {"id": "26TX.9HC1A", "code": "9HC1A", "grade": "9", "schedule": "Tối Thứ 7"},
        ]
        dls = compute_class_deadlines(sample_classes, submissions=subs, ref_date=date(2026, 12, 25))
        by_id = {d["class_id"]: d for d in dls}
        assert by_id["26TX.9HC3A"]["deadline_status"] == "submitted"
        assert by_id["26TX.9HC2"]["deadline_status"] == "due_soon"
        assert by_id["26TX.9HC1A"]["deadline_status"] == "urgent"
    print("[PASS] test_form_deadlines_and_history")


def test_worksheet_metadata_and_naming() -> None:
    classes = [
        {"id": "26TX.9HC3A", "code": "9HC3A", "prefix": "TX_9HC3A", "schedule": "Tối Thứ 7"},
        {"id": "26TX.9HC2", "code": "9HC2", "prefix": "TX_9HC2", "schedule": "Sáng Chủ Nhật"},
        {"id": "26TX.7C1", "code": "7C1", "prefix": "TX_7C1", "schedule": "Chủ Nhật"},
    ]
    with tempfile.TemporaryDirectory() as td:
        pdf_p = Path(td) / "9HC3A - Buổi 26 - Tứ giác nội tiếp 4 (19.12.2026).pdf"
        doc = fitz.open()
        doc.new_page()
        doc.save(str(pdf_p))
        doc.close()

        m1 = extract_worksheet_metadata(pdf_p, pdf_p.name, classes)
        assert m1["class_id"] == "26TX.9HC3A"
        assert m1["assigned_date"] == "2026-12-19"
        assert m1["review_date"] == "2026-12-26"
        assert "Tứ giác nội tiếp" in m1["topic_title"]
        assert m1["official_pdf_name"] == "[TX_9HC3A] Đáp án bài tập về nhà ngày 19_12_2026.pdf"

        # Phiếu PDF không có ngày ở tên file, chỉ có ở trang đầu PDF
        pdf_p2 = Path(td) / "Phieu_bai_tap.pdf"
        d2 = fitz.open()
        pg = d2.new_page()
        pg.insert_text((72, 72), "Lop 7C1 - Ngay giao: 20/12/2026")
        d2.save(str(pdf_p2))
        d2.close()

        m2 = extract_worksheet_metadata(pdf_p2, pdf_p2.name, classes)
        assert m2["class_id"] == "26TX.7C1"
        assert m2["assigned_date"] == "2026-12-20"
        assert m2["official_pdf_name"] == "[TX_7C1] Đáp án bài tập về nhà ngày 20_12_2026.pdf"

    # Kiểm tra dịch ngày Thứ 7 (19/12) -> Chủ Nhật (20/12)
    assert shift_date_to_class_weekday("2026-12-19", "Sáng Chủ Nhật") == "2026-12-20"
    assert shift_date_to_class_weekday("2026-12-20", "Tối Thứ 7") == "2026-12-19"
    print("[PASS] test_worksheet_metadata_and_naming")


def test_session_only_form_history() -> None:
    from ta_hub_app import TAHubState

    s1 = TAHubState(port=0, start_cleanup_daemon=False)
    assert s1.session_form_submissions == []
    s1.record_session_submission({"class_code": "9HC3A", "status": "submitted", "success": True, "source": "auto_solve"})
    s1.record_session_submission({"class_code": "9HC2", "status": "error", "success": False, "error": "Thiếu file", "source": "auto_clone"})
    assert len(s1.session_form_submissions) == 2
    assert s1.session_form_submissions[0]["class_code"] == "9HC2"

    # Mở phiên mới -> tự reset rỗng
    s2 = TAHubState(port=0, start_cleanup_daemon=False)
    assert s2.session_form_submissions == []
    print("[PASS] test_session_only_form_history")


def test_scoped_drive_cleanup_4d_7d() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        out = root / "output"
        previews = out / "previews"
        staged = out / "staged_uploads"
        outside = root / "outside_keep.pdf"
        out.mkdir(parents=True)
        previews.mkdir(parents=True)
        staged.mkdir(parents=True)
        ledger = root / "drive_publish_ledger.json"

        # Lớp đã nộp Drive: 9HC3A
        pub_pdf = out / "[TX_9HC3A] Đáp án bài tập về nhà ngày 19_12_2026.pdf"
        pub_tex = out / "TX_9HC3A_dap_an_19_12_2026.tex"
        pub_prev = previews / "TX_9HC3A_dap_an_19_12_2026_p1.png"
        pub_staged = staged / "merged__[TX_9HC3A] Vở ghi.pdf"

        # Lớp CHƯA nộp Drive: 9HC2 (tuyệt đối KHÔNG bị xóa ở bất kỳ mốc nào)
        unpub_pdf = out / "[TX_9HC2] Đáp án bài tập về nhà ngày 20_12_2026.pdf"
        unpub_tex = out / "TX_9HC2_dap_an_20_12_2026.tex"

        for f in (pub_pdf, pub_tex, pub_prev, pub_staged, unpub_pdf, unpub_tex, outside):
            f.write_text("dummy", encoding="utf-8")

        t0 = datetime(2026, 12, 20, 10, 0, 0)
        reg = register_drive_published_files(
            class_id="26TX.9HC3A",
            class_prefix="TX_9HC3A",
            folder_name="Buổi 27 (ngày 26/12/2026): Tứ giác nội tiếp",
            folder_url="https://drive.google.com/drive/folders/test",
            local_paths=[pub_pdf, pub_staged, outside],
            assigned_date="2026-12-19",
            output_dir=out,
            ledger_path=ledger,
            now=t0,
        )
        assert reg["registered_count"] == 4  # pub_pdf, pub_staged, pub_tex, pub_prev (bỏ qua outside)

        # Ngày thứ 3: chưa file nào bị xóa
        r3 = run_scheduled_cleanup(output_dir=out, ledger_path=ledger, now=t0 + timedelta(days=3))
        assert r3["deleted_count"] == 0
        assert pub_pdf.exists() and pub_tex.exists() and pub_prev.exists() and pub_staged.exists()

        # Ngày thứ 5: PDF + preview + staged của 9HC3A bị xóa; .tex của 9HC3A VẪN CÒN; file của 9HC2 nguyên vẹn
        r5 = run_scheduled_cleanup(output_dir=out, ledger_path=ledger, now=t0 + timedelta(days=5))
        assert r5["deleted_count"] == 3
        assert not pub_pdf.exists() and not pub_prev.exists() and not pub_staged.exists()
        assert pub_tex.exists()  # giữ đủ 7 ngày
        assert unpub_pdf.exists() and unpub_tex.exists() and outside.exists()

        st_mid = get_cleanup_status(output_dir=out, ledger_path=ledger, now=t0 + timedelta(days=5))
        assert st_mid["pending_count"] == 1 and st_mid["pending"][0]["kind"] == "tex"

        # Ngày thứ 8: .tex của 9HC3A bị xóa; lớp chưa nộp 9HC2 vẫn an toàn 100%
        r8 = run_scheduled_cleanup(output_dir=out, ledger_path=ledger, now=t0 + timedelta(days=8))
        assert r8["deleted_count"] == 1
        assert not pub_tex.exists()
        assert unpub_pdf.exists() and unpub_tex.exists() and outside.exists()
    print("[PASS] test_scoped_drive_cleanup_4d_7d")


def test_form_navigation_resilience() -> None:
    class _FakeNavPage:
        def __init__(self, final_url: str, final_eval: object) -> None:
            self.url = "https://docs.google.com/forms/d/e/demo/viewform"
            self._final_url = final_url
            self._final_eval = final_eval
            self.calls = 0

        def evaluate(self, _script: str):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("Page.evaluate: Execution context was destroyed, most likely because of a navigation")
            return self._final_eval

        def wait_for_load_state(self, *_args, **_kwargs) -> None:
            self.url = self._final_url

        def wait_for_timeout(self, _ms: int) -> None:
            pass

    # 1) Đang chuyển hướng sang formResponse sau khi bấm Gửi -> tự hồi phục và xác nhận đã nộp
    p_sub = _FakeNavPage(
        "https://docs.google.com/forms/d/e/demo/formResponse",
        "Câu trả lời của bạn đã được ghi lại.",
    )
    assert _is_form_submitted_page(p_sub) is True

    # 2) Đang chuyển hướng khi đọc alert -> trả [] an toàn thay vì văng lỗi
    p_al = _FakeNavPage("https://docs.google.com/forms/d/e/demo/viewform", [])
    assert _collect_visible_form_alerts(p_al) == []

    # 3) Đang redirect khi kiểm tra đăng nhập -> tự thử lại và nhận diện logged_in
    p_auth = _FakeNavPage(
        "https://docs.google.com/forms/d/e/demo/viewform",
        {"signInNeeded": False, "itemCount": 7, "email": "ta@example.com"},
    )
    assert _extract_auth_and_account(p_auth) == (True, "ta@example.com")
    print("[PASS] test_form_navigation_resilience")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    test_col_idx_to_a1()
    test_extract_core_topic()
    test_item_counting_and_thresholds()
    test_zero_contradiction_invariants()
    test_session_discovery_and_preview()
    test_cmath_naming_and_merge()
    test_answer_cloner_balanced_braces()
    test_http_server_endpoints()
    test_form_links_and_normalize_class()
    test_form_dom_parser()
    test_form_field_mapping_all_grades()
    test_form_deadlines_and_history()
    test_worksheet_metadata_and_naming()
    test_session_only_form_history()
    test_scoped_drive_cleanup_4d_7d()
    test_form_navigation_resilience()
    print("\n=== TẤT CẢ 16 NHÓM KIỂM THỬ ĐỀU PASS 100% ===")


if __name__ == "__main__":
    main()
