#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Engine nhận xét học sinh 100% thuần code Python cho quy trình trợ giảng CMATH.
- Đọc chính xác cấu trúc block 15 cột trên Trang tính1 của các lớp CMATH.
- Tự động rút gọn tên bài buổi trước ({ten_bai}).
- Kiểm tra chặt chẽ 4 cột BTVN (đã làm, làm đúng, tên bài sai, tên bài thiếu),
  Tham gia, Trình bày, Kĩ năng và ô Nhận xét HS hiện tại.
- Bảo vệ 100% các ô đã có nhận xét trên lớp & các ca Trình bày = Khá/Trung bình/Yếu.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_PATH = PROJECT_ROOT / "config" / "comment_templates.json"
CLASSES_PATH = PROJECT_ROOT / "config" / "classes.json"

EMPTY_ZERO_MARKERS = {
    "",
    "0",
    "0.0",
    "không",
    "khong",
    "ko",
    "k",
    "-",
    "—",
    "none",
    "đủ",
    "du",
    "hết",
    "het",
}

VALID_SKILL_LEVELS = ("rất tốt", "tốt", "khá tốt", "khá", "trung bình", "yếu")
AUTO_PRESENTATION_LEVELS = {"tốt", "rất tốt", "khá tốt", "khá"}

ACRONYMS_KEEP_UPPER = {"HTL", "TSLG", "BĐT", "ĐKXĐ", "ƯCLN", "BCNN", "GTLN", "GTNN", "TĐ", "TGNT"}

GEOMETRY_KEYWORDS = (
    "tam giác",
    "đường tròn",
    "tứ giác",
    "tiếp tuyến",
    "góc",
    "song song",
    "phân giác",
    "trung trực",
    "đối xứng",
    "hình",
    "cạnh",
    "đường thẳng",
    "htl",
    "hệ thức lượng",
    "lượng giác",
    "tslg",
    "nội tiếp",
    "bàng tiếp",
    "pytago",
    "pythagore",
    "talét",
    "thales",
    "đồng dạng",
)


def load_templates(path: Path = TEMPLATES_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def save_templates(data: dict[str, Any], path: Path = TEMPLATES_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_classes(path: Path = CLASSES_PATH) -> list[dict[str, Any]]:
    target = path
    if not target.exists():
        example_p = path.with_name("classes.example.json")
        if example_p.exists():
            target = example_p
        else:
            return []
    data = json.loads(target.read_text(encoding="utf-8"))
    return data.get("classes", [])


def save_classes(classes: list[dict[str, Any]], path: Path = CLASSES_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"classes": classes}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def col_idx_to_a1(col_idx_0: int) -> str:
    """Chuyển chỉ số cột 0-based (0 -> A, 25 -> Z, 26 -> AA, 52 -> BA, ...)."""
    if col_idx_0 < 0:
        raise ValueError(f"col_idx_0 phải >= 0, nhận: {col_idx_0}")
    n = col_idx_0 + 1
    chars: list[str] = []
    while n > 0:
        n, rem = divmod(n - 1, 26)
        chars.append(chr(65 + rem))
    return "".join(reversed(chars))


def normalize_level(raw: str) -> str:
    """Chuẩn hóa mức đánh giá Trình bày / Kĩ năng (tự sửa lỗi gõ vội trên lớp)."""
    s = re.sub(r"\s+", " ", str(raw or "").strip().lower())
    if not s:
        return ""
    mapping = {
        "rất tốt": "rất tốt",
        "rat tot": "rất tốt",
        "rât tốt": "rất tốt",
        "rất tôt": "rất tốt",
        "tốt": "tốt",
        "tôt": "tốt",
        "tot": "tốt",
        "tốtt": "tốt",
        "khá tốt": "khá tốt",
        "kha tot": "khá tốt",
        "khá tôt": "khá tốt",
        "kha tốt": "khá tốt",
        "khá": "khá",
        "kha": "khá",
        "trung bình": "trung bình",
        "trunh bình": "trung bình",
        "tung bình": "trung bình",
        "trung binh": "trung bình",
        "trung bỉnh": "trung bình",
        "tb": "trung bình",
        "yếu": "yếu",
        "yeu": "yếu",
        "yêu": "yếu",
        "chưa đạt": "yếu",
        "chua dat": "yếu",
        "chưa tốt": "yếu",
        "kém": "yếu",
        "kem": "yếu",
    }
    return mapping.get(s, s)


def is_attended(raw_tham_gia: str) -> bool:
    """Xác định học sinh có tham gia buổi học hay không (chỉ điền nhận xét cho HS đi học)."""
    s = re.sub(r"\s+", " ", str(raw_tham_gia or "").strip().lower())
    if not s:
        return False
    if s in {"1", "1.0", "1ol", "1 ol", "onl", "online", "có", "co", "đi học", "di hoc"}:
        return True
    if re.match(r"^1(\s*ol|\s*\(|\s*-|\s+muộn|\s+muon)?$", s):
        return True
    return False


def _lower_first_smart(phrase: str) -> str:
    if not phrase:
        return ""
    first_word = phrase.split()[0].strip(",.:;()-")
    if first_word.upper() in ACRONYMS_KEEP_UPPER and first_word.isupper():
        return phrase
    return phrase[0].lower() + phrase[1:]


def extract_core_topic(raw_prev_topic: str) -> str:
    """
    Rút gọn tên chuyên đề bài buổi trước để ghép tự nhiên vào câu nhận xét.
    Ví dụ:
      'Nội dung bài học buổi trước: Tứ giác nội tiếp 2' -> 'tứ giác nội tiếp'
      'Nội dung bài học buổi trước: Luyện tập góc 3' -> 'góc'
      'Nội dung bài học buổi trước: Đại cương góc và đường tròn' -> 'góc và đường tròn'
      'Nội dung bài học buổi trước: Số vô tỉ - Căn bậc hai - số thực 2' -> 'số vô tỉ, căn bậc hai và số thực'
      'Nội dung bài học buổi trước: Số hữu tỉ (2)' -> 'số hữu tỉ'
      'Nội dung bài học buổi trước: không có' -> ''
    """
    s = str(raw_prev_topic or "").strip()
    if not s:
        return ""

    # Bỏ nhãn tiêu đề cột
    s = re.sub(
        r"^(?:nội\s*dung\s*bài\s*học\s*buổi\s*trước|nội\s*dung\s*buổi\s*trước|bài\s*học\s*buổi\s*trước|bài\s*trước)\s*[:\-]?\s*",
        "",
        s,
        flags=re.IGNORECASE,
    ).strip()

    if not s:
        return ""
    low_check = s.lower().strip(" .:-")
    if low_check in {"không có", "khong co", "không", "chưa có", "buổi 1 chưa có", "none", "-"}:
        return ""

    # Bỏ dấu câu thừa ở đầu/cuối và số thứ tự buổi ở cuối (lặp lại để bắt dạng '(Buổi 3)' hoặc '2')
    prev = None
    while prev != s:
        prev = s
        s = s.strip(" .:;,-")
        # Bỏ hậu tố: (Buổi 3), (2), - Buổi 2, Buổi 2, P2, phần 2, hoặc số cuối (1, 2, 3...)
        s = re.sub(
            r"\s*(?:\(\s*(?:buổi|bài|phần|tiết)?\s*\d+\s*\)|[-–]\s*(?:buổi|phần|tiết)\s*\d+|(?:buổi|phần|tiết)\s*\d+|\b\d+\s*)$",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()

    # Bỏ tiền tố chung ở đầu: Ôn tập, Luyện tập, Đại cương, Chuyên đề, Bài tập (về)
    prev = None
    while prev != s:
        prev = s
        s = re.sub(
            r"^(?:ôn\s*tập|luyện\s*tập|đại\s*cương|chuyên\s*đề|bài\s*tập)\s+(?:về\s+)?",
            "",
            s,
            flags=re.IGNORECASE,
        ).strip()

    # Chuẩn hóa khoảng trắng quanh dấu phẩy
    s = re.sub(r"\s*,\s*", ", ", s)

    # Chuẩn hóa dấu gạch nối liệt kê 'A - B - C' -> 'A, B và C'
    if re.search(r"\s+[-–]\s+", s):
        parts = [_lower_first_smart(p.strip()) for p in re.split(r"\s+[-–]\s+", s) if p.strip()]
        if len(parts) == 2:
            s = f"{parts[0]} và {parts[1]}"
        elif len(parts) >= 3:
            s = ", ".join(parts[:-1]) + f" và {parts[-1]}"

    s = re.sub(r"\s+", " ", s).strip(" .:;,-")
    return _lower_first_smart(s)


def is_geometry_topic(topic: str) -> bool:
    """Nhận diện chủ đề Hình học (dùng phân biệt Đại số vs Hình học cho lớp 7C1)."""
    low = str(topic or "").lower()
    return any(kw in low for kw in GEOMETRY_KEYWORDS)


def _parse_fraction(val: str) -> tuple[float, float] | None:
    """Phân tích chuỗi dạng '14/16' hoặc '5,5/7' thành (tử, mẫu)."""
    s = str(val or "").strip().replace(",", ".")
    m = re.match(r"^(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)$", s)
    if not m:
        return None
    num, den = float(m.group(1)), float(m.group(2))
    if den <= 0:
        return None
    return num, den


def count_problem_items(raw: str) -> int:
    """
    Đếm số ý (bài) trong cột 'Tên bài sai' hoặc 'Tên bài thiếu'.
    Hỗ trợ đầy đủ cách ghi tắt trên Sheet:
      - '' / '0' / 'không' -> 0
      - '3b', 'Bài 5' -> 1
      - '2, 4', '4b, 5', '3a,b', '3ab', '3(a,b)' -> 2
      - '1a, b, 2c', '2a-c', '4abc' -> 3
      - '6-10', '7 đến 10', '1ab, 2cd', 'Bài 1a, b; Bài 2c, d' -> 4..5
    """
    s = str(raw or "").strip()
    low = s.lower()
    if low in EMPTY_ZERO_MARKERS:
        return 0

    # Chuẩn hóa ngoặc liệt kê ý con: 3(a,b) hoặc 2 (a, b, c) -> 3a, 3b
    def _expand_parens(m: re.Match[str]) -> str:
        num = m.group(1)
        inner = m.group(2)
        sub_parts = [p.strip() for p in re.split(r"[,;+&/\s]+", inner) if p.strip()]
        expanded: list[str] = []
        for p in sub_parts:
            if re.fullmatch(r"[a-f]{2,6}", p, flags=re.IGNORECASE):
                expanded.extend(f"{num}{ch}" for ch in p.lower())
            else:
                expanded.append(f"{num}{p.lower()}")
        return ", ".join(expanded)

    norm = re.sub(r"(\d+)\s*\(([^)]+)\)", _expand_parens, low)

    # Mở rộng khoảng ý chữ gắn vào số bài: 2a-c -> 2a, 2b, 2c
    def _expand_letter_range(m: re.Match[str]) -> str:
        num, c1, c2 = m.group(1), m.group(2).lower(), m.group(3).lower()
        if ord(c1) < ord(c2) and (ord(c2) - ord(c1)) <= 8:
            return ", ".join(f"{num}{chr(c)}" for c in range(ord(c1), ord(c2) + 1))
        return m.group(0)

    norm = re.sub(r"\b(\d+)([a-f])\s*[-–]\s*([a-f])\b", _expand_letter_range, norm)

    # Mở rộng khoảng số bài: 6-10 hoặc 7 đến 10 -> 6, 7, 8, 9, 10
    def _expand_num_range(m: re.Match[str]) -> str:
        n1, n2 = int(m.group(1)), int(m.group(2))
        if n1 < n2 and (n2 - n1) <= 25:
            return ", ".join(str(x) for x in range(n1, n2 + 1))
        return m.group(0)

    norm = re.sub(r"\b(\d+)\s*(?:[-–]|->|đến|den|tới|toi)\s*(\d+)\b", _expand_num_range, norm)

    # Bỏ từ nhãn thừa: bài, câu, ý, phần, bt, btvn
    norm = re.sub(r"\b(?:bài|bai|câu|cau|ý|phần|phan|btvn|bt)\b\.?", " ", norm)
    norm = re.sub(r"\bvà\b", ",", norm)

    tokens = [t.strip(" .:;()-") for t in re.split(r"[,;+&\n\r\s]+", norm) if t.strip(" .:;()-")]
    if not tokens:
        return 1

    total = 0
    for tok in tokens:
        m_multi = re.fullmatch(r"\d+([a-f]{2,6})", tok)
        if m_multi:
            total += len(m_multi.group(1))
        elif re.fullmatch(r"[a-f]{2,5}", tok):
            total += len(tok)
        else:
            total += 1
    return max(1, total)


def classify_missing_level(missing_count: int, total_items: float | None = None) -> str:
    """
    Phân loại mức độ thiếu bài tập về nhà (ưu tiên ngưỡng thiếu nhiều lên trên cùng):
    - 0 ý -> 'full' (hoàn thành đầy đủ)
    - Ngưỡng thiếu nhiều ('missing_many'):
      + Nếu tổng số ý > 10: lấy sàn 40% -> max(1, floor(0.4 * total_items)) (vd 17 ý -> 6, 12 ý -> 4)
      + Nếu tổng số ý <= 10: lấy trần 40% -> ceil(0.4 * total_items) (vd 10 ý -> 4, 7 ý -> 3, 5 ý -> 2)
    - Dưới ngưỡng thiếu nhiều:
      + >= 4 ý -> 'missing_several' (thiếu vài ý)
      + == 3 ý -> 'missing_some' (thiếu một số ý)
      + 1..2 ý -> 'missing_few' (làm gần đủ BTVN)
    """
    if missing_count <= 0:
        return "full"
    if total_items is not None and total_items > 0:
        if total_items > 10:
            many_threshold = max(1, math.floor(0.4 * total_items))
        else:
            many_threshold = math.ceil(0.4 * total_items)
        if missing_count >= many_threshold:
            return "missing_many"
        if missing_count >= 4:
            return "missing_several"
        if missing_count == 3:
            return "missing_some"
        return "missing_few"
    if missing_count >= 4:
        return "missing_many"
    if missing_count == 3:
        return "missing_some"
    return "missing_few"


def classify_wrong_level(wrong_count: int) -> str:
    """
    Phân loại mức độ bài sai:
    - 0 -> 'none' (không nhắc bài sai)
    - 1 -> 'one' (bỏ qua không nhắc 'sai vài/nhiều ý', chỉ nhắc chữa kĩ bài sai)
    - 2..3 -> 'few' ('con còn sai vài ý')
    - >= 4 -> 'many' ('con còn sai nhiều ý')
    """
    if wrong_count <= 0:
        return "none"
    if wrong_count == 1:
        return "one"
    if wrong_count >= 4:
        return "many"
    return "few"


def _parse_numerator_or_number(val: str) -> float | None:
    """Lấy tử số nếu là phân số ('9/11', '6,5/8'), hoặc lấy số trực tiếp ('9', '6,5')."""
    frac = _parse_fraction(val)
    if frac is not None:
        return frac[0]
    s = str(val or "").strip().replace(",", ".")
    m = re.fullmatch(r"\d+(?:\.\d+)?", s)
    if m:
        return float(s)
    return None


def analyze_btvn_columns(
    done_str: str,
    right_str: str,
    wrong_str: str,
    missing_str: str,
) -> dict[str, Any]:
    """
    Phân tích 4 cột BTVN theo quy tắc cập nhật của Nguyễn Tuấn Minh:
    - Cột 'Tên bài thiếu' & 'Tên bài sai' quyết định có thiếu / có sai hay không (has_missing / has_wrong).
    - Khi có thiếu: missing_count = tổng số ý giao - số ý làm được (từ phân số cột Đã làm, vd 12/16 -> 16 - 12 = 4).
      Nếu không đọc được phân số (hoặc hiệu <= 0) thì fallback sang count_problem_items(missing_str).
    - Khi có sai: wrong_count = số ý làm được - số ý làm đúng (vd Đã làm 11/16, Đúng 9/11 -> 11 - 9 = 2).
      Nếu không đọc được số (hoặc hiệu <= 0) thì fallback sang count_problem_items(wrong_str).
    - Tính ngưỡng thiếu nhiều: >10 ý lấy floor(40%), <=10 ý lấy ceil(40%) từ mẫu số cột 'Tổng số BTVN đã làm'.
    - BỎ cảnh báo 'Làm đúng < Đã làm' khi cột bài sai trống (vì có thể chấm nửa ý = nửa điểm).
    - Chỉ giữ cảnh báo đối chiếu cột 'Đã làm' vs 'Tên bài thiếu'.
    """
    has_missing = str(missing_str or "").strip().lower() not in EMPTY_ZERO_MARKERS
    has_wrong = str(wrong_str or "").strip().lower() not in EMPTY_ZERO_MARKERS

    warnings: list[str] = []
    done_frac = _parse_fraction(done_str)
    done_num: float | None = done_frac[0] if done_frac is not None else None
    total_items: float | None = done_frac[1] if done_frac is not None else None
    right_num: float | None = _parse_numerator_or_number(right_str)

    if not has_missing:
        missing_count = 0
    elif done_num is not None and total_items is not None:
        diff_missing = round(total_items - done_num, 6)
        if diff_missing > 0:
            missing_count = max(1, math.ceil(diff_missing))
        else:
            missing_count = count_problem_items(missing_str)
    else:
        missing_count = count_problem_items(missing_str)

    if not has_wrong:
        wrong_count = 0
    elif done_num is not None and right_num is not None:
        diff_wrong = round(done_num - right_num, 6)
        if diff_wrong > 0:
            wrong_count = max(1, math.ceil(diff_wrong))
        else:
            wrong_count = count_problem_items(wrong_str)
    else:
        wrong_count = count_problem_items(wrong_str)

    if done_frac is not None:
        d_num, d_den = done_frac
        if not has_missing and d_num < d_den:
            warnings.append(
                f"Cột 'Tên bài thiếu' đang trống/0 nhưng 'Tổng số BTVN đã làm' là {done_str.strip()} (< 100%)."
            )
        elif has_missing and d_num >= d_den:
            warnings.append(
                f"Cột 'Tên bài thiếu' ghi '{missing_str.strip()}' nhưng 'Tổng số BTVN đã làm' là {done_str.strip()}."
            )

    missing_level = classify_missing_level(missing_count, total_items)
    wrong_level = classify_wrong_level(wrong_count)

    return {
        "has_missing": has_missing,
        "has_wrong": has_wrong,
        "missing_count": missing_count,
        "wrong_count": wrong_count,
        "total_items": total_items,
        "missing_level": missing_level,
        "wrong_level": wrong_level,
        "warnings": warnings,
    }


def parse_missing_and_wrong(
    done_str: str,
    right_str: str,
    wrong_str: str,
    missing_str: str,
) -> tuple[bool, bool, list[str]]:
    """Wrapper tương thích ngược trả về (has_missing, has_wrong, warnings)."""
    info = analyze_btvn_columns(done_str, right_str, wrong_str, missing_str)
    return bool(info["has_missing"]), bool(info["has_wrong"]), list(info["warnings"])


def resolve_subject_kind(
    *,
    subject_mode: str = "auto",
    class_subject_type: str = "mixed",
    core_topic: str = "",
) -> str:
    """Xác định phân môn ('algebra' | 'geometry') cho mọi khối 6, 7, 8, 9."""
    if subject_mode in {"algebra", "geometry"}:
        return subject_mode
    if class_subject_type in {"algebra", "geometry"}:
        return class_subject_type
    return "geometry" if is_geometry_topic(core_topic) else "algebra"


def generate_btvn_comment(
    *,
    profile_key: str,
    ki_nang: str,
    trinh_bay: str,
    has_missing: bool,
    has_wrong: bool,
    core_topic: str,
    subject_mode: str = "auto",
    templates_cfg: dict[str, Any] | None = None,
    missing_count: int | None = None,
    wrong_count: int | None = None,
    total_items: float | None = None,
    class_subject_type: str = "mixed",
) -> str:
    """
    Ghép câu nhận xét 2 dòng (-BTVN + -Trên lớp) từ 4 thành phần modular.
    Hỗ trợ đầy đủ cả Đại số & Hình học cho mọi khối 6, 7, 8, 9.
    """
    cfg = templates_cfg or load_templates()
    profile = cfg["profiles"][profile_key]

    eff_missing_count = missing_count if missing_count is not None else (1 if has_missing else 0)
    eff_wrong_count = wrong_count if wrong_count is not None else (2 if has_wrong else 0)
    missing_level = classify_missing_level(eff_missing_count, total_items)
    wrong_level = classify_wrong_level(eff_wrong_count)

    if trinh_bay in {"tốt", "rất tốt"}:
        tb_key = "tb_tot"
    elif trinh_bay == "khá":
        tb_key = "tb_kha"
    else:
        tb_key = "tb_kha_tot"
    comp_map = profile["completion_and_presentation"]
    comp_bucket = missing_level
    if comp_bucket not in comp_map:
        if comp_bucket == "missing_several" and "missing_some" in comp_map:
            comp_bucket = "missing_some"
        else:
            comp_bucket = "missing" if missing_level != "full" else "full"
    slot_entry = comp_map[comp_bucket][ki_nang]
    slot1 = slot_entry.get(tb_key) or slot_entry["tb_kha_tot"]

    clean_topic = str(core_topic or "").strip()
    if clean_topic:
        topic_phrase = f"kiến thức về {clean_topic}"
    else:
        topic_phrase = cfg.get("fallback_topic_phrase", "kiến thức bài cũ")
    slot2 = profile["topic_mastery"][ki_nang].format(topic_phrase=topic_phrase)

    resolved_subject = resolve_subject_kind(
        subject_mode=subject_mode,
        class_subject_type=class_subject_type,
        core_topic=clean_topic,
    )

    advice_cfg = profile["advice"]
    if missing_level == "full" and wrong_level == "none":
        tier = "high" if ki_nang in {"rất tốt", "tốt"} else "other"
        slot3 = advice_cfg["full_correct"][tier]
    elif missing_level != "full" and wrong_level == "none":
        if ki_nang in {"rất tốt", "tốt"}:
            tier = "high"
        elif ki_nang in {"khá tốt", "khá"}:
            tier = "mid"
        else:
            tier = "low"
        slot3 = advice_cfg["missing_only"][tier]
    elif missing_level == "full" and wrong_level != "none":
        sub_map = advice_cfg["wrong_only"]
        lvl_map = sub_map.get(wrong_level) if isinstance(sub_map.get(wrong_level), dict) else sub_map
        slot3 = lvl_map.get(resolved_subject) or lvl_map.get("geometry") or next(iter(lvl_map.values()))
    else:
        sub_map = advice_cfg["missing_and_wrong"]
        lvl_map = sub_map.get(wrong_level) if isinstance(sub_map.get(wrong_level), dict) else sub_map
        slot3 = lvl_map.get(resolved_subject) or lvl_map.get("geometry") or next(iter(lvl_map.values()))

    btvn_line = f"-BTVN: {slot1.strip()} {slot2.strip()} {slot3.strip()}"
    class_line = cfg["class_line"].strip()
    return f"{btvn_line}\n{class_line}"


def _cell(grid: list[list[str]], r: int, c: int) -> str:
    if 0 <= r < len(grid) and 0 <= c < len(grid[r]):
        return str(grid[r][c] or "").strip()
    return ""


def _find_block_columns(grid: list[list[str]], header_row: int, tb_col: int) -> dict[str, int]:
    """
    Xác định động chỉ số các cột trong một block buổi học xung quanh cột 'Trình bày'.
    """
    # Tìm cột bắt đầu block (STT) lùi tối đa 12 cột về bên trái
    start_col = max(0, tb_col - 11)
    stt_col = tb_col - 9
    for c in range(tb_col, start_col - 1, -1):
        if _cell(grid, header_row, c).lower() == "stt":
            stt_col = c
            break

    col_map: dict[str, int] = {
        "stt": stt_col,
        "trinh_bay": tb_col,
        "ki_nang": tb_col + 1,
        "nhan_xet": tb_col + 2,
    }

    for c in range(stt_col, tb_col + 3):
        h = _cell(grid, header_row, c).lower()
        if "họ và tên" in h or h == "họ tên":
            col_map["name"] = c
        elif "tham gia" in h:
            col_map["tham_gia"] = c
        elif "đã làm" in h:
            col_map["done"] = c
        elif "làm đúng" in h:
            col_map["right"] = c
        elif "bài sai" in h:
            col_map["wrong"] = c
        elif "bài thiếu" in h:
            col_map["missing"] = c
        elif "nhận xét" in h:
            col_map["nhan_xet"] = c

    # Fallback offset chuẩn 15 cột nếu tiêu đề bị thiếu chữ
    col_map.setdefault("name", stt_col + 2)
    col_map.setdefault("tham_gia", stt_col + 4)
    col_map.setdefault("done", stt_col + 5)
    col_map.setdefault("right", stt_col + 6)
    col_map.setdefault("wrong", stt_col + 7)
    col_map.setdefault("missing", stt_col + 8)
    return col_map


def discover_sessions(grid: list[list[str]]) -> list[dict[str, Any]]:
    """
    Quét toàn bộ Trang tính1, tìm tất cả các block buổi học (mỗi tháng có 4-5 block ngang).
    """
    sessions: list[dict[str, Any]] = []
    for r in range(len(grid)):
        row = grid[r]
        for c in range(len(row)):
            if (
                _cell(grid, r, c).lower() == "trình bày"
                and _cell(grid, r, c + 1).lower() in {"kĩ năng", "kỹ năng"}
                and _cell(grid, r, c + 2).lower().startswith("nhận xét")
            ):
                col_map = _find_block_columns(grid, r, c)
                c0 = col_map["stt"]
                month = _cell(grid, r, 0)
                title = _cell(grid, r - 3, c0)
                cur_topic = _cell(grid, r - 2, c0)
                prev_topic = _cell(grid, r - 1, c0)

                # Quét thêm BTVN tuần sau ở hàng r-1 trong phạm vi block
                btvn_next = ""
                for cc in range(c0, col_map["nhan_xet"] + 1):
                    v = _cell(grid, r - 1, cc)
                    if "btvn tuần sau" in v.lower():
                        btvn_next = v
                        break

                # Đếm số học sinh có điểm danh / chấm bài để xác định buổi đã học hay buổi trống
                student_count = 0
                graded_count = 0
                empty_comment_attended = 0
                for dr in range(1, 50):
                    rr = r + dr
                    if rr >= len(grid):
                        break
                    stt_val = _cell(grid, rr, c0).lower()
                    if "sĩ số" in stt_val or "tên giáo viên" in stt_val:
                        break
                    name = _cell(grid, rr, col_map["name"])
                    if not name:
                        continue
                    student_count += 1
                    tg = _cell(grid, rr, col_map["tham_gia"])
                    tb = _cell(grid, rr, col_map["trinh_bay"])
                    kn = _cell(grid, rr, col_map["ki_nang"])
                    nx = _cell(grid, rr, col_map["nhan_xet"])
                    if tb or kn:
                        graded_count += 1
                    if is_attended(tg) and not nx:
                        empty_comment_attended += 1

                # Trích ngày dd/mm/yyyy để hiển thị & sắp xếp
                date_match = re.search(r"(\d{1,2}/\d{1,2}/\d{4})", title)
                date_str = date_match.group(1) if date_match else ""
                core_topic = extract_core_topic(prev_topic)

                sessions.append(
                    {
                        "session_key": f"r{r}_c{c0}",
                        "header_row": r,
                        "col0": c0,
                        "tb_col": c,
                        "month": month,
                        "title": title or f"{month} (Cột {col_idx_to_a1(c0)})",
                        "date": date_str,
                        "cur_topic": cur_topic,
                        "prev_topic": prev_topic,
                        "core_topic": core_topic,
                        "btvn_next": btvn_next,
                        "student_count": student_count,
                        "graded_count": graded_count,
                        "empty_comment_attended": empty_comment_attended,
                        "has_data": student_count > 0 and (graded_count > 0 or empty_comment_attended > 0 or bool(cur_topic.replace("Nội dung bài học:", "").strip())),
                    }
                )
    return sessions


def build_session_preview(
    grid: list[list[str]],
    header_row: int,
    tb_col: int,
    class_cfg: dict[str, Any],
    templates_cfg: dict[str, Any] | None = None,
    topic_override: str | None = None,
    subject_mode: str = "auto",
) -> dict[str, Any]:
    """
    Sinh bảng Preview nhận xét chi tiết cho 1 buổi học cụ thể, trả về tọa độ A1 chính xác.
    """
    cfg = templates_cfg or load_templates()
    col_map = _find_block_columns(grid, header_row, tb_col)
    c0 = col_map["stt"]
    tab_name = class_cfg.get("sheet_tab", "Trang tính1")
    profile_key = class_cfg.get("profile", "grade9")

    title = _cell(grid, header_row - 3, c0)
    cur_topic = _cell(grid, header_row - 2, c0)
    prev_topic = _cell(grid, header_row - 1, c0)
    auto_core_topic = extract_core_topic(prev_topic)
    core_topic = auto_core_topic if topic_override is None else topic_override.strip()

    nx_col_a1 = col_idx_to_a1(col_map["nhan_xet"])
    class_line = cfg["class_line"].strip()

    rows_preview: list[dict[str, Any]] = []
    counts = {
        "total_students": 0,
        "FILL_BTVN_AND_CLASS": 0,
        "FILL_CLASS_ONLY": 0,
        "MANUAL_PRESENTATION_NOTE": 0,
        "LOCKED_EXISTING": 0,
        "SKIP_ABSENT": 0,
        "warnings_count": 0,
    }

    for dr in range(1, 55):
        rr = header_row + dr
        if rr >= len(grid):
            break
        stt_val = _cell(grid, rr, c0)
        if "sĩ số" in stt_val.lower() or "tên giáo viên" in stt_val.lower():
            break

        name = _cell(grid, rr, col_map["name"])
        if not name:
            continue

        counts["total_students"] += 1
        row_1based = rr + 1
        cell_a1 = f"'{tab_name}'!{nx_col_a1}{row_1based}"

        raw_tg = _cell(grid, rr, col_map["tham_gia"])
        raw_done = _cell(grid, rr, col_map["done"])
        raw_right = _cell(grid, rr, col_map["right"])
        raw_wrong = _cell(grid, rr, col_map["wrong"])
        raw_missing = _cell(grid, rr, col_map["missing"])
        raw_tb = _cell(grid, rr, col_map["trinh_bay"])
        raw_kn = _cell(grid, rr, col_map["ki_nang"])
        raw_nx = _cell(grid, rr, col_map["nhan_xet"])

        norm_tb = normalize_level(raw_tb)
        norm_kn = normalize_level(raw_kn)
        attended = is_attended(raw_tg)
        btvn_info = analyze_btvn_columns(raw_done, raw_right, raw_wrong, raw_missing)
        has_missing = btvn_info["has_missing"]
        has_wrong = btvn_info["has_wrong"]
        missing_count = btvn_info["missing_count"]
        wrong_count = btvn_info["wrong_count"]
        total_items = btvn_info["total_items"]
        missing_level = btvn_info["missing_level"]
        wrong_level = btvn_info["wrong_level"]
        warnings = btvn_info["warnings"]

        status = ""
        reason = ""
        generated_comment = ""
        selected_default = False

        if raw_nx:
            status = "LOCKED_EXISTING"
            reason = "Đã có nhận xét trên lớp — giữ nguyên 100%"
            warnings = []
        elif not attended:
            status = "SKIP_ABSENT"
            reason = f"Không đi học (Tham gia: '{raw_tg or 'trống'}') — để trống"
            warnings = []
        elif not norm_tb and not norm_kn:
            status = "FILL_CLASS_ONLY"
            reason = "Đi học nhưng chưa chấm BTVN (Lượt 2: điền 1 dòng trên lớp)"
            generated_comment = class_line
            selected_default = True
            warnings = []
        elif norm_tb not in AUTO_PRESENTATION_LEVELS:
            status = "MANUAL_PRESENTATION_NOTE"
            reason = f"Trình bày '{raw_tb or 'trống'}' — để trống cho anh Minh tự note riêng"
        elif norm_kn not in VALID_SKILL_LEVELS:
            status = "MANUAL_PRESENTATION_NOTE"
            reason = f"Kĩ năng '{raw_kn or 'trống'}' chưa hợp lệ — để trống cho anh Minh tự kiểm tra"
        else:
            status = "FILL_BTVN_AND_CLASS"
            miss_label_map = {
                "full": "Làm đủ",
                "missing_few": f"Thiếu {missing_count} ý (gần đủ)",
                "missing_some": f"Thiếu một số ý ({missing_count} ý)",
                "missing_several": f"Thiếu vài ý ({missing_count} ý)",
                "missing_many": f"Thiếu nhiều ({missing_count} ý)",
            }
            wrong_label_map = {
                "none": "Không sai",
                "one": "Sai 1 ý (chỉ nhắc chữa)",
                "few": f"Sai vài ý ({wrong_count} ý)",
                "many": f"Sai nhiều ý ({wrong_count} ý)",
            }
            reason = f"Auto Lượt 1 ({norm_tb} / {norm_kn} | {miss_label_map[missing_level]}, {wrong_label_map[wrong_level]})"
            generated_comment = generate_btvn_comment(
                profile_key=profile_key,
                ki_nang=norm_kn,
                trinh_bay=norm_tb,
                has_missing=has_missing,
                has_wrong=has_wrong,
                core_topic=core_topic,
                subject_mode=subject_mode,
                templates_cfg=cfg,
                missing_count=missing_count,
                wrong_count=wrong_count,
                total_items=total_items,
                class_subject_type=str(class_cfg.get("subject_type", "mixed")),
            )
            selected_default = True

        counts[status] += 1
        if warnings:
            counts["warnings_count"] += 1

        rows_preview.append(
            {
                "stt": stt_val,
                "row_1based": row_1based,
                "cell_a1": cell_a1,
                "name": name,
                "tham_gia": raw_tg,
                "done": raw_done,
                "right": raw_right,
                "wrong": raw_wrong,
                "missing": raw_missing,
                "trinh_bay": raw_tb,
                "trinh_bay_norm": norm_tb,
                "ki_nang": raw_kn,
                "ki_nang_norm": norm_kn,
                "existing_comment": raw_nx,
                "has_missing": has_missing,
                "has_wrong": has_wrong,
                "missing_count": missing_count,
                "wrong_count": wrong_count,
                "total_items": total_items,
                "missing_level": missing_level,
                "wrong_level": wrong_level,
                "status": status,
                "reason": reason,
                "generated_comment": generated_comment,
                "selected": selected_default,
                "warnings": warnings,
            }
        )

    resolved_subject = resolve_subject_kind(
        subject_mode=subject_mode,
        class_subject_type=str(class_cfg.get("subject_type", "mixed")),
        core_topic=core_topic,
    )

    return {
        "class_id": class_cfg["id"],
        "sheet_id": class_cfg["sheet_id"],
        "sheet_tab": tab_name,
        "profile": profile_key,
        "title": title,
        "cur_topic": cur_topic,
        "prev_topic": prev_topic,
        "auto_core_topic": auto_core_topic,
        "core_topic": core_topic,
        "resolved_subject": resolved_subject,
        "nx_col_a1": nx_col_a1,
        "counts": counts,
        "rows": rows_preview,
    }
