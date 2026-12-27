# Hệ Thống Giải & Xuất Phiếu Đáp Án Toán THCS Việt Nam (XeLaTeX + `tkz-euclide`)

Dự án được thiết kế theo **Kiến trúc Kép (2-trong-1)** dành riêng cho biên soạn phiếu đáp án Toán cấp 2 (Lớp 6, 7, 8, 9) chuẩn văn phong giáo viên Việt Nam, kiểm chứng đáp số bằng `SymPy`, tự động dựng hình học phẳng bằng `tkz-euclide` và xuất **PDF sắc nét qua XeLaTeX**.

---

## Bước 0: Nạp kho file đáp án mẫu của bạn (`file mẫu`)

1. **Từ máy tính:** Copy các file đáp án mẫu của bạn (`.docx`, `.pdf`, `.tex`) vào thư mục:
   `style_bank/raw_samples/`
   Sau đó chạy lệnh:
   ```powershell
   python scripts/ingest_samples.py
   ```
2. **Từ Google Drive (ngay trong Antigravity):** Bạn đã kết nối sẵn plugin Google Drive, nên chỉ cần nhắn trong ô chat Antigravity:
   > *"Tìm các file đáp án mẫu Toán trong thư mục `<Tên thư mục Drive>` của tôi, tải về `style_bank/raw_samples/` và chạy `ingest_samples.py`"*

Hệ thống sẽ tự động phân loại theo **Khối lớp (6, 7, 8, 9)** và **Chuyên đề** vào `style_bank/index.json` để làm mẫu văn phong mỗi khi giải đề mới.

---

## Cách 1 (Khuyên dùng chính): Dùng trực tiếp trong Antigravity Pro (0đ tiền API)

1. Mở thư mục dự án này làm **Active Workspace** trong Antigravity.
2. Khi cần làm phiếu đáp án (2 phiếu/tuần), bạn chỉ cần kéo-thả ảnh chụp đề, file PDF hoặc Word vào ô chat và nhắn:
   > *"Giải phiếu Toán lớp 9 này và xuất ra PDF"*
3. Antigravity sẽ tự động kích hoạt skill **`giai-toan-thcs`**:
   - Khóa rào chắn kiến thức đúng khối lớp (không dùng kiến thức vượt cấp).
   - Tham khảo các bài mẫu trong `style_bank/`.
   - Kiểm tra mọi kết quả rút gọn/phương trình bằng `SymPy`.
   - Viết mã XeLaTeX + dựng hình `tkz-euclide` chính xác, chạy `scripts/latex_compiler.py` xuất PDF.
   - Mở ảnh PNG từng trang PDF để **tự kiểm tra xem chữ tên đỉnh có đè lên đường thẳng/đường tròn không** rồi mới bàn giao file PDF tại thư mục `output/`.

---

## Cách 2 (Dự phòng độc lập): Chạy Giao diện Web hoặc CLI bằng Gemini API Key

Dùng khi tháng nào bạn tạm nghỉ gói Antigravity/Gemini Pro:

1. Lấy 1 mã `GEMINI_API_KEY` tại https://aistudio.google.com/apikey (với 2 phiếu/tuần, gói Free Tier hoặc trả theo lượt chỉ tốn vài nghìn đồng).
2. Nháy đúp chuột vào file **`Chay_Giao_Dien_Web.bat`** (hoặc chạy `python scripts/web_app.py`).
3. Trình duyệt sẽ mở giao diện tại `http://127.0.0.1:8568`:
   - Dán `GEMINI_API_KEY` bấm **Lưu Key** (chỉ cần làm lần đầu).
   - Tải file đề lên $\rightarrow$ chọn Khối lớp $\rightarrow$ bấm **Giải Đề & Xuất Phiếu PDF**.
   - Xem trực tiếp PDF bên phải, hoặc bấm qua tab **Sửa Mã XeLaTeX (.tex)** để sửa nhanh câu chữ và bấm **Biên Dịch Lại XeLaTeX**.

Hoặc chạy nhanh bằng dòng lệnh:
```powershell
python scripts/gemini_solver.py duong_dan_de_bai.pdf --grade 9 --out-name phieu_tuan_1
```
