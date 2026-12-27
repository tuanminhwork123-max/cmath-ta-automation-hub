---
name: giai-toan-thcs
description: Giải đề toán cấp 2 (Lớp 6, 7, 8, 9 & Cận chuyên CMATH) theo văn phong cô đọng thuần ký hiệu toán học của Nguyễn Tuấn Minh, tính tọa độ & nhãn hình học to rõ không đè nét bằng geometry_layout.py, biên dịch pdfLaTeX (vntex + mdframed + background) ra PDF và tự kiểm tra ảnh trang in.
---

# Quy Trình Soạn Phiếu Đáp Án Toán THCS Chuẩn CMATH (`pdfLaTeX`)

Thực hiện nghiêm ngặt 5 bước sau mỗi khi tạo hoặc chỉnh sửa phiếu đáp án:

## Bước 1: Đọc đề, khóa Khối lớp & Phong cách cô đọng
1. Đọc kỹ đề bài, giữ nguyên số thứ tự bài gốc (`Bài 7`, `Bài 8`...).
2. Khóa phạm vi kiến thức theo `.agents/skills/giai-toan-thcs/references/quy_chuan_lop_6_9.md`.
3. **Tuân thủ tuyệt đối văn phong siêu cô đọng:**
   - **BỎ HẾT** các nhận xét vị trí điểm hiển nhiên trên hình (*nằm giữa, nằm trên tia đối, nằm trong đường tròn, tổng hai góc nhỏ hơn $180^\circ$ nên cắt nhau, hai đỉnh kề nhau cùng nhìn...*).
   - Viết chuỗi suy luận ngắn gọn bằng ký hiệu toán học và mũi tên `\Suyra` ($\Longrightarrow$).

## Bước 2: Kiểm chứng Toán học & Tối ưu Hình vẽ bằng Python (`geometry_layout.py`)
Chạy một script nháp Python để:
1. Kiểm chứng kết quả đại số / phương trình / hệ thức bằng `sympy`.
2. Với mỗi bài Hình học, tính tọa độ chính xác của tất cả các điểm rồi truyền vào `optimize_figure_layout` trong `scripts/geometry_layout.py`:
   ```python
   import sys
   sys.path.insert(0, "scripts")
   from geometry_layout import optimize_figure_layout
   layout = optimize_figure_layout(points=..., segments=..., circles=..., target_width_cm=8.6)
   print(layout["recommended_scale"], layout["crowding_warnings"])
   print(layout["tikz_snippet"])
   ```
3. **Nếu `crowding_warnings` báo có 2 điểm quá gần nhau (`< 0.45cm`):** chỉnh lại ngay tọa độ điểm tự do ban đầu (ví dụ vị trí $A, K, M$) cho tách thoáng ra rồi tính lại!
4. Chỉ vẽ các đường phụ thực sự cần thiết; **TUYỆT ĐỐI CẤM NÉT ĐỨT (`dashed`, `dotted`)** — đường phụ dùng nét liền màu `AuxBlue` hoặc `AuxGreen`.

## Bước 3: Soạn file `.tex` độc lập chuẩn Overleaf (`pdfLaTeX + vntex + tcolorbox mybox`)
- Dòng đầu tiên luôn là:
  ```latex
  \documentclass{article}
  \input{../templates/phieu_dap_an_header.tex}
  ```
  *(Lưu ý: `scripts/latex_compiler.py` sẽ tự động nhúng toàn bộ nội dung `templates/phieu_dap_an_header.tex` vào thẳng file `output/<ten_phieu>.tex` và xóa sạch `.log`/`.aux` để người dùng có ngay **1 file `.tex` độc lập duy nhất** dùng trực tiếp trên Overleaf).*
- Mỗi đề bài đặt trong `\begin{mybox}{Bài X.} ... \end{mybox}` (hộp `tcolorbox` bo góc đổ bóng với nhãn hồng `red!15` chuẩn mẫu CMATH).
- Đặt `scale=<recommended_scale>` trong `\begin{tikzpicture}[scale=..., line join=round, line cap=round]` để mọi hình có bề ngang **8.0 – 9.5 cm** to, rõ, cân đối.
- Đặt nhãn điểm bằng các dòng `\node[ptlabel] at ($(A)+(deg:dist)$) {$A$};` do `geometry_layout.py` sinh ra.

## Bước 4: Biên dịch `pdfLaTeX` (2 lượt) & Xuất ảnh PNG
Chạy lệnh:
```powershell
python scripts/latex_compiler.py output/<ten_phieu>.tex
```
*(Trình biên dịch tự chạy `pdflatex` 2 lượt để hiện đầy đủ watermark chéo "Câu lạc bộ Toán học Muôn màu", kiểm tra tự động cấm nét đứt, và xuất ảnh PNG từng trang vào `output/previews/`).*

## Bước 5: Tự soi toàn bộ ảnh PNG (Vision Self-Check)
Dùng `read_file` xem **TẤT CẢ** ảnh PNG các trang vừa xuất:
- Hình vẽ đã to rõ (chiếm khoảng nửa bề ngang trang) chưa?
- Có chữ tên điểm hay ký hiệu góc vuông nào đè lên đoạn thẳng/đường tròn không?
- Lời giải đã gọn gàng, sạch bóng nhận xét thừa chưa?
Nếu còn bất kỳ điểm nào chưa ưng mắt, tinh chỉnh tọa độ/nhãn và biên dịch lại ngay trước khi trả kết quả.
