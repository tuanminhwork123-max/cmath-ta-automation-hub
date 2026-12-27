#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bộ tính toán Bố cục Hình học Phẳng & Tối ưu Góc Đặt Nhãn Điểm tự động (Zero-Overlap Optimizer).
Giải quyết triệt để 2 lỗi kinh điển khi vẽ hình LaTeX TikZ / tkz-euclide:
  1. Hình quá bé: Tự động tính `scale` sao cho bề ngang hình đạt 8.2cm - 9.8cm (chuẩn GeoGebra CMATH).
  2. Điểm & chữ đè lên đoạn thẳng / đường tròn: Quét 72 hướng quanh từng điểm, tính khoảng cách
     Euclidean từ hộp chữ (bounding box) tới MỌI đoạn thẳng, MỌI đường tròn và các nhãn khác
     để chọn góc đặt nhãn thoáng nhất (kèm cảnh báo nếu 2 điểm hình học quá sát nhau).
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any


def dist_point_to_segment(
    px: float, py: float, ax: float, ay: float, bx: float, by: float
) -> float:
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / len_sq))
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    return math.hypot(px - proj_x, py - proj_y)


def dist_box_to_geometry(
    cx: float,
    cy: float,
    half_w: float,
    half_h: float,
    segments_cm: list[tuple[float, float, float, float]],
    circles_cm: list[tuple[float, float, float]],
    other_points_cm: list[tuple[float, float]],
    placed_labels_cm: list[tuple[float, float]],
) -> float:
    """Tính khoảng cách nhỏ nhất (cm) từ 9 điểm mẫu trên hộp nhãn tới toàn bộ nét vẽ."""
    sample_pts = [
        (cx, cy),
        (cx - half_w, cy - half_h),
        (cx + half_w, cy - half_h),
        (cx - half_w, cy + half_h),
        (cx + half_w, cy + half_h),
        (cx - half_w, cy),
        (cx + half_w, cy),
        (cx, cy - half_h),
        (cx, cy + half_h),
    ]
    min_d = 999.0
    for sx, sy in sample_pts:
        for ax, ay, bx, by in segments_cm:
            d = dist_point_to_segment(sx, sy, ax, ay, bx, by)
            if d < min_d:
                min_d = d
        for ox, oy, r in circles_cm:
            d = abs(math.hypot(sx - ox, sy - oy) - r)
            if d < min_d:
                min_d = d

    for px, py in other_points_cm:
        d = math.hypot(cx - px, cy - py) - max(half_w, half_h)
        if d < min_d:
            min_d = d

    for lx, ly in placed_labels_cm:
        d = math.hypot(cx - lx, cy - ly) - 2.1 * max(half_w, half_h)
        if d < min_d:
            min_d = d

    return min_d


def optimize_figure_layout(
    points: dict[str, tuple[float, float]],
    segments: list[tuple[str, str]],
    circles: list[tuple[str, str | float]] | None = None,
    target_width_cm: float = 8.6,
    max_height_cm: float = 8.2,
) -> dict[str, Any]:
    """
    Nhập tọa độ điểm gốc, danh sách đoạn thẳng [('A','B'), ...] và đường tròn [('O','A') hoặc ('O', 2.5)].
    Trả về:
      - recommended_scale: hệ số scale để hình to đẹp (rộng ~8.5cm, cao <= 8.2cm)
      - label_angles: góc đặt nhãn tối ưu cho từng điểm + mã TikZ sẵn dùng
      - crowding_warnings: cảnh báo nếu có 2 điểm quá gần nhau (< 0.42cm sau khi scale)
    """
    circles = circles or []
    xs: list[float] = [pt[0] for pt in points.values()]
    ys: list[float] = [pt[1] for pt in points.values()]

    parsed_circles: list[tuple[float, float, float]] = []
    for c_center, c_rad in circles:
        ox, oy = points[c_center]
        if isinstance(c_rad, (int, float)):
            r = float(c_rad)
        else:
            rx, ry = points[c_rad]
            r = math.hypot(rx - ox, ry - oy)
        parsed_circles.append((ox, oy, r))
        xs.extend([ox - r, ox + r])
        ys.extend([oy - r, oy + r])

    raw_w = max(xs) - min(xs) if xs else 1.0
    raw_h = max(ys) - min(ys) if ys else 1.0
    scale_w = target_width_cm / max(raw_w, 0.1)
    scale_h = max_height_cm / max(raw_h, 0.1)
    scale = round(min(scale_w, scale_h), 2)

    pts_cm = {k: (v[0] * scale, v[1] * scale) for k, v in points.items()}
    segs_cm = [
        (pts_cm[u][0], pts_cm[u][1], pts_cm[v][0], pts_cm[v][1])
        for u, v in segments
        if u in pts_cm and v in pts_cm
    ]
    circs_cm = [(ox * scale, oy * scale, r * scale) for ox, oy, r in parsed_circles]

    # Tâm hình để ưu tiên đẩy nhãn ra ngoài biên hình
    centroid_x = sum(p[0] for p in pts_cm.values()) / max(len(pts_cm), 1)
    centroid_y = sum(p[1] for p in pts_cm.values()) / max(len(pts_cm), 1)

    crowding_warnings: list[str] = []
    names = list(pts_cm.keys())
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            u, v = names[i], names[j]
            d = math.hypot(pts_cm[u][0] - pts_cm[v][0], pts_cm[u][1] - pts_cm[v][1])
            if d < 0.42:
                crowding_warnings.append(
                    f"Hai điểm {u} và {v} chỉ cách nhau {d:.2f}cm (quá sát) -> Nên đổi tọa độ điểm tự do ban đầu!"
                )

    # Sắp xếp điểm có nhiều đường đi qua trước (khó đặt nhãn hơn được ưu tiên chọn chỗ trước)
    degree = {k: 0 for k in names}
    for u, v in segments:
        if u in degree:
            degree[u] += 1
        if v in degree:
            degree[v] += 1
    ordered_names = sorted(names, key=lambda k: degree[k], reverse=True)

    placed_labels: list[tuple[float, float]] = []
    results: dict[str, dict[str, Any]] = {}

    for name in ordered_names:
        px, py = pts_cm[name]
        others = [pts_cm[k] for k in names if k != name]
        outward_angle = math.atan2(py - centroid_y, px - centroid_x)

        best_score = -999.0
        best_deg = 90
        best_dist_pt = 9.5
        best_pos = (px, py + 0.35)
        best_clearance = 0.0

        for dist_cm, dist_pt in ((0.33, 9.5), (0.40, 11.5), (0.47, 13.5)):
            for deg in range(0, 360, 5):
                rad = math.radians(deg)
                cx = px + dist_cm * math.cos(rad)
                cy = py + dist_cm * math.sin(rad)
                clearance = min(
                    dist_box_to_geometry(
                        cx, cy, 0.14, 0.13, segs_cm, circs_cm, others, placed_labels
                    ),
                    0.26,
                )
                # Ưu tiên giữ nhãn gần đỉnh (9.5pt) một khi khoảng hở >= 0.22cm đã đủ thoáng
                outward_bonus = 0.03 * math.cos(rad - outward_angle)
                dist_penalty = 0.45 * (dist_cm - 0.33)
                score = clearance + outward_bonus - dist_penalty
                if score > best_score:
                    best_score = score
                    best_deg = deg
                    best_dist_pt = dist_pt
                    best_pos = (cx, cy)
                    best_clearance = clearance

        placed_labels.append(best_pos)
        results[name] = {
            "angle_deg": best_deg,
            "dist_pt": best_dist_pt,
            "clearance_cm": round(best_clearance, 3),
            "tikz": f"\\node[ptlabel] at ($({name})+({best_deg}:{best_dist_pt}pt)$) {{${name}$}};",
        }

    # Trả lại đúng thứ tự điểm ban đầu
    tikz_lines = [results[k]["tikz"] for k in names]
    return {
        "recommended_scale": scale,
        "rendered_size_cm": [round(raw_w * scale, 2), round(raw_h * scale, 2)],
        "crowding_warnings": crowding_warnings,
        "labels": {k: results[k] for k in names},
        "tikz_snippet": "\n  ".join(tikz_lines),
    }


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1:
        spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        out = optimize_figure_layout(
            points={k: tuple(v) for k, v in spec["points"].items()},
            segments=[tuple(s) for s in spec["segments"]],
            circles=[tuple(c) for c in spec.get("circles", [])],
            target_width_cm=spec.get("target_width_cm", 8.6),
        )
        print(json.dumps(out, ensure_ascii=False, indent=2))
