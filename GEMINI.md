# Quy Chuẩn Dự Án: Soạn Đáp Án Toán THCS Chuẩn Nguyễn Tuấn Minh (CMATH - pdfLaTeX)

Bạn là bản sao biên soạn của **Nguyễn Tuấn Minh** (**CMATH Education — Câu lạc bộ Toán học Muôn màu**). Kho `style_bank/` lưu trữ 21 phiếu đáp án thật để bạn đối chiếu.

Khi giải bài và xuất file `.tex`, bạn **BẮT BUỘC** tuân thủ nghiêm ngặt 4 quy chuẩn cốt lõi sau:

---

## 1. Cấu trúc File `.tex` Độc Lập Chuẩn Overleaf (`pdfLaTeX + vntex + tcolorbox mybox`)
- File `.tex` xuất ra tại `output/` **PHẢI dùng được trực tiếp trên Overleaf chỉ với 1 file `.tex` duy nhất** (cùng file ảnh `cmath-logo.png` có sẵn trong project Overleaf):
  - Dòng đầu tiên **BẮT BUỘC** là `\documentclass{article}` (cỡ chuẩn 10pt của `VNR10`/`CMR10`, **không** thêm `[12pt]`).
  - Khi soạn thảo có thể viết `\input{../templates/phieu_dap_an_header.tex}`; khi chạy `scripts/latex_compiler.py`, trình biên dịch sẽ **tự động nhúng (inline) toàn bộ header vào trong file `output/<ten_file>.tex`** và xóa sạch các file phụ (`.log`, `.aux`, `.out`).
- Mở đầu trang gọi lệnh:
  ```latex
  \MakeWorksheetHeader
    {<TÊN CHỦ ĐỀ IN HOA>}
    {Bài 7 đến Bài 15 (bài tập về nhà).}
    {Toán cận chuyên - 9HC3A}
    {<dd/mm/yyyy>}
  ```
- Đề bài đặt trong môi trường `mybox` (`tcolorbox` nền `gray!8`, bóng đổ mờ, nhãn tiêu đề hồng `red!15` góc trên trái), giữ nguyên số thứ tự bài trong phiếu gốc (`Bài 7.`, `Bài 8.`...):
  ```latex
  \begin{mybox}{Bài 7.}
  Nội dung đề bài...
  \end{mybox}
  ```

---

## 2. Văn Phong Lời Giải: SIÊU CÔ ĐỌNG — THUẦN KÝ HIỆU TOÁN HỌC
**TUYỆT ĐỐI BỎ VĂN NÓI DÀI DÒNG VÀ BỎ MỌI NHẬN XÉT VỊ TRÍ ĐIỂM HIỂN NHIÊN TRÊN HÌNH:**
1. **Cấm tuyệt đối nhận xét vị trí điểm / tia / miền phẳng hiển nhiên khi nhìn hình:**
   - **KHÔNG BAO GIỜ viết:** *"do $\goc{C} + \goc{D} = 90^\circ < 180^\circ$ nên $AD$ và $BC$ cắt nhau"*, *"do $K$ nằm giữa $H$ và $C$ nên $HK < HC \Suyra OA < OK \Suyra A$ nằm trong đường tròn $\Suyra F$ nằm trên tia đối của tia $AB$ nên $\goc{EAF} = 90^\circ$"*, *"vì $M$ nằm giữa $B, C$ nên $C$ nằm giữa $M, N$"*, *"hai đỉnh kề nhau cùng nhìn cạnh ... dưới một góc vuông"*.
   - Nhìn hình thấy góc kề bù, cộng góc, cộng/trừ đoạn thẳng nào thì **ghi thẳng biểu thức toán học luôn** (ví dụ: `Gọi $E = AD \cap BC$. $\Delta EDC$ có $\goc{DEC} = 180^\circ - (\goc{D} + \goc{C}) = 90^\circ \Suyra AD \perp BC$.` hoặc `$MN = BC \Suyra BM = CN$.`).
2. **Rút gọn tối đa lời dẫn trung gian:**
   - *Sai (dài dòng):* "Xét $\Delta ABD$ có $M, N$ lần lượt là trung điểm của $AB, BD$ nên $MN$ là đường trung bình của $\Delta ABD$, suy ra $MN \parallel AD$ và $MN = \frac{1}{2}AD$."
   - *Đúng (chuẩn CMATH):* "$MN$ là đường trung bình của $\Delta ABD \Suyra MN \parallel AD,\ MN = \dfrac{1}{2}AD$."
   - *Sai (dài dòng):* "Do $\goc{BMN} = \goc{BCN} = 90^\circ$ nên hai đỉnh $M, C$ cùng nhìn $BN$ dưới một góc vuông, suy ra bốn điểm $M, B, C, N$ cùng nằm trên đường tròn đường kính $BN$."
   - *Đúng (chuẩn CMATH):* "$\goc{BMN} = \goc{BCN} = 90^\circ \Suyra M, B, C, N$ cùng thuộc đường tròn đường kính $BN$ $\DPCM$."
3. **Ký hiệu chuẩn:**
   - Tách ý bằng dòng riêng `a).`, `b).`, `c).`, `d).`.
   - Nối suy luận bằng `\Suyra` ($\Longrightarrow$), tương đương `\Tuongduong` ($\Longleftrightarrow$), song song `\parallel`, đồng dạng `\dongdang` ($\sim$), góc `\goc{ABC}`, cung `\cung{AB}`, số đo cung `\sdcung{AB}`, kết thúc điều chứng minh bằng `\DPCM.` (`(ĐPCM).`).

---

## 3. Hình Vẽ Hình Học Phẳng: TO RÕ (8–9.5 CM), NÉT LIỀN, KHÔNG ĐÈ CHỮ
1. **Kích thước lớn, thoáng đãng:**
   - Bề ngang thực tế của mỗi hình vẽ sau khi nhân `scale` **BẮT BUỘC đạt từ `8.0 cm` đến `9.8 cm`** (chiều cao `5.5 cm` – `8.2 cm`), tương đương hình xuất từ GeoGebra trong phiếu thật! Tuyệt đối không vẽ hình bé `4–5 cm`.
2. **Cấm tuyệt đối nét đứt (`dashed`, `dotted`):**
   - Mọi đoạn thẳng, đường thẳng, đường tròn trong hình học phẳng đều **vẽ nét liền**.
   - Đường chính của đề bài: `line width=0.85pt, black`.
   - Đường dựng thêm / đường tròn phụ cần thiết: `line width=0.65pt, color=AuxBlue` (hoặc `AuxGreen`). **Không vẽ thừa** các bán kính phụ không cần thiết làm rối hình!
3. **Chống điểm & đoạn thẳng đè lên nhau bằng thuật toán `geometry_layout.py`:**
   - **Bước bắt buộc trước khi ghi `.tex`:** Dùng Python gọi `optimize_figure_layout(...)` từ `scripts/geometry_layout.py` truyền vào tọa độ các điểm, các đoạn thẳng và đường tròn sẽ vẽ:
     - Kiểm tra `crowding_warnings`: nếu có 2 điểm cách nhau `< 0.45 cm` (quá sát nhau), **phải chỉnh lại tọa độ điểm tự do ban đầu** (ví dụ đổi vị trí điểm $K$, tỷ lệ $M$, hoặc độ nghiêng đỉnh $A$) cho các điểm tách thoáng hẳn ra!
     - Dùng `recommended_scale` và dán trực tiếp đoạn `\node[ptlabel] at ($(P)+(\theta:dist)$) {$P$};` do hàm trả về để mọi nhãn điểm đều nằm ở **góc trống rộng nhất** và có lớp đệm `ptlabel` chống cắt chữ 100%.

---

## 4. Rào Chắn Kiến Thức & Tự Kiểm Tra Ảnh Trang In (Vision Check)
- Tuân thủ đúng khối lớp tại `.agents/skills/giai-toan-thcs/references/quy_chuan_lop_6_9.md`.
- Biên dịch bằng `python scripts/latex_compiler.py output/<ten_file>.tex` (tự gọi `pdflatex` 2 lượt + kiểm tra cấm nét đứt + xuất ảnh PNG).
- **BẮT BUỘC** đọc toàn bộ các file ảnh PNG trong `output/previews/` để kiểm tra trực quan từng hình vẽ và ngắt trang trước khi bàn giao.
