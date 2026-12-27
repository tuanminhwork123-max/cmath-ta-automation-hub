# CMATH TA Automation Hub

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![pdfLaTeX + vntex](https://img.shields.io/badge/LaTeX-pdfLaTeX%20%2B%20TikZ-008080?logo=latex&logoColor=white)](https://miktex.org/)
[![Playwright](https://img.shields.io/badge/Automation-Playwright-2EAD33?logo=playwright&logoColor=white)](https://playwright.dev/)
[![Google Workspace API](https://img.shields.io/badge/Google-Sheets%20%7C%20Drive%20%7C%20Forms-4285F4?logo=google&logoColor=white)](https://developers.google.com/)

**Ứng dụng Desktop Web App** (`http://127.0.0.1:8568`) tự động hóa toàn bộ quy trình trợ giảng môn Toán THCS/THPT (CMATH): **chấm & điền nhận xét Google Sheets**, **giải toán & dựng hình chuẩn pdfLaTeX**, **tạo thư mục & đẩy tài liệu lên Google Drive**, **sinh tin nhắn Zalo phụ huynh**, và **tự động điền + nộp Google Form Đáp án BTVN**.

> **Sẵn sàng dùng ngay sau khi tải về:** Kho **21 phiếu đáp án mẫu** (`style_bank/`), **mẫu đề & tiêu đề pdfLaTeX** (`templates/`), cùng **bộ mẫu nhận xét chuẩn** (`config/comment_templates.json`) đã được đóng gói sẵn trong repo. Bạn hoặc đồng nghiệp tải về chỉ cần **cài thư viện + kết nối Google (Drive, Sheets, Gmail)** là chạy ngay, không cần dựng mẫu lại từ đầu.

---

## Mục Lục
- [Tính năng nổi bật](#tính-năng-nổi-bật)
  - [1. Auto Nhận Xét Google Sheets (Thuần Code 100%)](#1-auto-nhận-xét-google-sheets-thuần-code-100)
  - [2. Giải & Nhân Bản Đáp Án PDF + Tự Động Nộp Google Form](#2-giải--nhân-bản-đáp-án-pdf--tự-động-nộp-google-form)
  - [3. Tạo Folder Buổi Mới, Push Drive & Tin Nhắn Zalo](#3-tạo-folder-buổi-mới-push-drive--tin-nhắn-zalo)
  - [4. Quản Lý Lớp Học Động, Link Form Đủ Khối & Test Quy Tắc](#4-quản-lý-lớp-học-động-link-form-đủ-khối--test-quy-tắc)
- [Cài đặt & Sử dụng nhanh (Cho người mới)](#cài-đặt--sử-dụng-nhanh-cho-người-mới)
- [Cấu trúc thư mục](#cấu-trúc-thư-mục)
- [Bảo mật thông tin cá nhân](#bảo-mật-thông-tin-cá-nhân)
- [Kiểm thử tự động](#kiểm-thử-tự-động)

---

## Tính năng nổi bật

### 1. Auto Nhận Xét Google Sheets (Thuần Code 100%)
Tự động đọc bảng điểm danh & 4 cột BTVN trên `Trang tính1`, ghép câu nhận xét chuẩn xác theo từng học sinh mà **không tốn token AI**:

- **Đếm ý thiếu / sai chuẩn xác bằng phép trừ:**
  - `Số ý thiếu = Tổng số ý giao - Số ý đã làm` (khi cột *Tên bài thiếu* khác `0`/trống).
  - `Số ý sai = Số ý đã làm - Số ý làm đúng` (khi cột *Tên bài sai* khác `0`/trống).
  - Hỗ trợ phân tích cả tên bài có ngoặc hoặc điểm nửa ý (`8(tl)`, `1, 2a`, không báo lệch giả khi làm nửa ý).
- **Ngưỡng đánh giá thông minh & không mâu thuẫn:**
  - Tự động rút gọn tên chuyên đề buổi trước (cắt số `1, 2, 3...`, VD: `Tứ giác nội tiếp 3` $\rightarrow$ `tứ giác nội tiếp`).
  - Phân biệt **Toán Đại / Số học** (nhắc tính toán cẩn thận khi có bài sai) và **Toán Hình học** (nhắc lập luận chặt chẽ), tự động áp dụng đúng cho mọi khối lớp `6, 7, 8, 9`.
  - Xếp mức độ thiếu theo ngưỡng hybrid **40%** (phiếu $> 10$ ý lấy `floor`, phiếu $\le 10$ ý lấy `ceil`; mức `thiếu nhiều` ưu tiên cao nhất) và phân loại sai (`1 ý`: chỉ nhắc chữa lại; `2–3 ý`: *sai vài ý*; $\ge 4$ ý: *sai nhiều ý*).
  - **Trình bày = Khá** tự động chèn nhận xét nhắc trình bày sạch đẹp; **Trung bình / Yếu** tự động để trống để trợ giảng tự ghi chú riêng; **Ô đã có nhận xét** hoặc **học sinh nghỉ học** được khóa an toàn 100% (kiểm tra lần cuối trước khi ghi đè).

![Tab 1 - Auto Nhận Xét Google Sheets](docs/screenshots/01-sheets-auto-comment.png)

---

### 2. Giải & Nhân Bản Đáp Án PDF + Tự Động Nộp Google Form
Biên soạn phiếu đáp án chuẩn văn phong giảng dạy CMATH và tự động hoàn tất khâu nộp đáp án trước buổi học $\ge 1$ ngày:

- **Giải đề & dựng hình không đè chữ:**
  - Hỗ trợ dùng trực tiếp **Antigravity (0đ API)** với các tùy chọn model **`Neon`**, **`Hydrogen (Medium / High)`**, **`Carbon`** hoặc **`GEMINI_API_KEY`**.
  - Tự động tính tọa độ hình học phẳng bằng [geometry_layout.py](scripts/geometry_layout.py) (nét liền, tránh cắt chữ/chồng nhãn) và soi lại ảnh PNG từng trang trước khi xuất PDF.
  - Có sẵn trình xem trước PDF và trình sửa nhanh mã LaTeX + biên dịch lại `pdfLaTeX` ngay bên phải màn hình.
- **Nhân bản 1 file `.tex` cho nhiều lớp:** Tích chọn từng lớp (VD: `9HC3A`, `9HC2`, `9HC1A`), chọn ngày giao riêng trên lịch cho mỗi lớp để tự đổi tiêu đề `\MakeWorksheetHeader` và xuất file PDF đúng tên quy chuẩn CLB.
- **Tự động nộp Google Form Đáp án BTVN ngay khi xuất PDF xong:**
  - Tự lấy đúng Form theo khối lớp (`Khối 6`, `Khối 7 + THPT`, `Khối 8`, `Khối 9`), tự động rút gọn mã lớp (`26TX.9HC3A` $\rightarrow$ `9HC3A`), điền `Họ tên TG`, `Email`, `Nội dung bài học`, `Ngày ra đề`, `Ngày chữa bài` và tải PDF lên qua **Google Picker**.
  - **Kiểm tra ngược DOM 100% trước khi bấm Gửi** (đảm bảo tất cả trường bắt buộc khớp chính xác và file PDF đã upload xong). Có thể chọn chế độ *Tự động Gửi luôn* hoặc *Mở Chrome điền sẵn — chờ bấm Gửi*, kèm đồng hồ **nhắc hạn nộp trước buổi học $\ge 1$ ngày** ngay ở thanh bên trái.

![Tab 2 - Giải & Nhân Bản Đáp Án PDF + Tự Động Nộp Form](docs/screenshots/02-solve-pdf-and-form.png)

---

### 3. Tạo Folder Buổi Mới, Push Drive & Tin Nhắn Zalo
Thay thế hoàn toàn thao tác tạo thư mục thủ công và đổi tên từng file sau mỗi buổi học:

- **Tự gợi ý số buổi tiếp theo** bằng cách đọc danh sách thư mục hiện có trên Google Drive của lớp.
- **1 ô kéo-thả duy nhất cho tất cả file PDF** (Vở ghi, Phiếu bài, Đáp án BTVN — hỗ trợ file nặng hàng chục MB), tự động **giữ nguyên tên gốc** khi đẩy lên Drive, tùy chọn **ghép Phiếu bài đặt lên trang đầu Vở ghi**.
- Khung **Google Drive Tree Preview** trực quan theo đúng quy chuẩn `Buổi X (ngày dd/mm/yyyy): Tên bài học` và tự động sinh **mẫu tin nhắn Zalo gửi phụ huynh** để copy 1 click.
- Hỗ trợ nút **Nộp Form Đáp Án Tự Động** ngay tại Tab 3 sau khi chọn xong file.

![Tab 3 - Tạo Folder Buổi Mới & Push Google Drive](docs/screenshots/03-drive-publish.png)

---

### 4. Quản Lý Lớp Học Động, Link Form Đủ Khối & Test Quy Tắc
Thiết kế linh hoạt cho năm học mới hoặc khi chia sẻ cho đồng nghiệp cùng sử dụng:

- **Thêm / Sửa / Xóa lớp bất kỳ (`Khối 6, 7, 8, 9, THPT`):** Chỉ cần nhập mã lớp và dán nguyên link Google Sheet + Google Drive Folder, hệ thống tự tách ID và tự ánh xạ link Form theo khối.
- **Bảng Link Google Form theo Khối:** Lưu tập trung link các khối để không phải nhớ từng đường dẫn, có nút **Quét Lại Cấu Trúc 4 Form** để tự cập nhật nếu trung tâm đổi câu hỏi biểu mẫu.
- **Test Nhanh Quy Tắc Nhận Xét & Editor JSON:** Thử trực tiếp bất kỳ tổ hợp cột `Đã làm / Làm đúng / Thiếu / Sai / Trình bày / Kĩ năng` ngay trên giao diện trước khi áp dụng hàng loạt.

![Tab 4 - Quản Lý Lớp Học, Link Form & Mẫu Nhận Xét](docs/screenshots/04-settings-classes-forms.png)

---

## Cài đặt & Sử dụng nhanh (Cho người mới)

### Yêu cầu môi trường
- **Python 3.10 trở lên** (khuyên dùng Python 3.11 / 3.12).
- **Google Chrome** (đã cài trên máy — dùng cho tính năng đăng nhập & nộp Google Form).
- *(Tùy chọn, chỉ cần nếu dùng Tab 2 xuất PDF mới)*: **MiKTeX** hoặc **TeX Live** có `pdflatex` (kèm gói `vntex`, `tcolorbox`, `tikz`, `mdframed`) và bật tự cài gói thiếu trên MiKTeX.

### Bước 1 — Tải dự án & cài thư viện (1 lần duy nhất)
```powershell
git clone https://github.com/tuanminhwork123-max/cmath-ta-automation-hub.git
cd cmath-ta-automation-hub
pip install -r requirements.txt
```

### Bước 2 — Mở ứng dụng
- **Cách nhanh nhất (Windows):** Nháy đúp chuột vào file **`Chay_App_Tro_Giang.bat`**.
- **Tạo biểu tượng trên Desktop:** Chạy **`Tao_Shortcut_Desktop.bat`** để tạo shortcut **CMATH TA Hub** ngoài màn hình Desktop.
- Trình duyệt sẽ tự mở giao diện tại địa chỉ `http://127.0.0.1:8568`.

*(Kho 21 mẫu đáp án trong `style_bank/`, mẫu LaTeX trong `templates/` và bộ câu nhận xét chuẩn trong `config/comment_templates.json` đã có sẵn — bạn không cần thao tác nạp mẫu lại.)*

### Bước 3 — Kết nối tài khoản Google & nhập thông tin lớp của bạn
1. **Kết nối Google Drive & Google Sheets (OAuth 2.0 — 1 lần):**
   - **Cách A — Bạn được gửi sẵn tệp `client_secret.json` (nhanh nhất, < 10 giây):**
     1. Copy tệp `client_secret.json` được chia sẻ vào thư mục `config/` (hoặc kéo-thả trực tiếp vào `Tab 4` $\rightarrow$ **Cài Đặt Nâng Cao**).
     2. Bấm nút tài khoản ở **góc dưới bên trái** $\rightarrow$ **Đăng nhập với Google** (chấp nhận quyền Sheets & Drive). Nếu hiện cảnh báo *"Ứng dụng chưa được Google xác minh"*, chọn **Nâng cao (Advanced) $\rightarrow$ Đi tới CMATH TA Automation Hub (không an toàn)**.
   - **Cách B — Tự tạo Google Cloud OAuth App riêng từ đầu (dành cho chủ sở hữu/deploy):**
     1. Tạo Project trên Google Cloud Console, bật *Google Sheets API* & *Google Drive API*, tạo OAuth Client loại Web/Desktop với Redirect URI `http://127.0.0.1:8568/oauth2callback` và tải `client_secret.json` nạp vào `config/`.
     2. *Mẹo tránh token hết hạn sau 7 ngày:* Bật **GitHub Pages** cho thư mục `/docs` (đã có sẵn [docs/index.html](docs/index.html) & [docs/privacy.html](docs/privacy.html)). Trong Google Auth Platform $\rightarrow$ **Branding**, điền trang chủ + privacy policy URL từ `https://<username>.github.io/<repo>/`, thêm **Authorized domain** `<username>.github.io` $\rightarrow$ **Save**, rồi vào **Audience** bấm **Publish app** (`In production`). Không cần gửi Verification nếu chỉ dùng nội bộ nhóm trợ giảng.
2. **Kết nối Chrome nộp Google Form (1 lần):**
   - Vào `Tab 2` $\rightarrow$ khung **Nộp Google Form Đáp Án BTVN** $\rightarrow$ bấm **Đăng nhập Google Form**, đăng nhập Gmail trợ giảng của bạn trong cửa sổ Chrome hiện ra (phiên được lưu riêng tại `config/chrome_form_profile/`).
   - Bấm **Quét lại 4 Form** để app đọc sẵn cấu trúc câu hỏi biểu mẫu.
3. **Khai báo lớp học & link Form của bạn:**
   - Vào `Tab 4`, nhập cấu hình các lớp (dán thẳng link Google Sheet điểm danh & link Folder Google Drive) và điền link Google Form nộp đáp án theo từng khối (app tự tạo sẵn `config/classes.json` và `config/form_links.json` cục bộ từ các file `.example.json`).

---

## Cấu trúc thư mục

```text
cmath-ta-automation-hub/
├── Chay_App_Tro_Giang.bat         # Khởi động Desktop Web App (cổng 8568)
├── Tao_Shortcut_Desktop.bat       # Tạo icon shortcut CMATH TA Hub ra Desktop
├── requirements.txt               # Thư viện Python cần thiết
├── GEMINI.md                      # Bộ quy chuẩn giải Toán & trình bày CMATH
├── config/
│   ├── comment_templates.json     # Bộ mẫu câu nhận xét chuẩn (dùng ngay)
│   ├── classes.example.json       # Mẫu cấu hình danh sách lớp học
│   └── form_links.example.json    # Mẫu cấu hình link Google Form theo khối
├── docs/
│   ├── index.html                 # Trang giới thiệu tĩnh cho GitHub Pages / OAuth Branding
│   ├── privacy.html               # Chính sách quyền riêng tư cho OAuth Branding
│   └── screenshots/               # Ảnh minh họa giao diện cho tài liệu
├── scripts/
│   ├── ta_hub_app.py              # HTTP Server, REST API & chuẩn hóa lớp học
│   ├── ta_hub_ui.html             # Giao diện Web (4 Tab + Sidebar)
│   ├── comment_engine.py          # Engine nhận xét thuần code & kiểm tra BTVN
│   ├── form_submitter.py          # Playwright tự điền, upload PDF & nộp Google Form
│   ├── google_client.py           # Kết nối Google Sheets & Drive API (raw upload)
│   ├── gemini_solver.py           # Giải đề qua Antigravity / Gemini + Vision Check
│   ├── geometry_layout.py         # Thuật toán tối ưu vị trí nhãn hình học TikZ
│   ├── latex_compiler.py          # Biên dịch pdfLaTeX 2 lượt & kiểm tra lỗi nét đứt
│   ├── answer_cloner.py           # Nhân bản 1 file .tex ra PDF chuẩn tên nhiều lớp
│   ├── cmath_naming.py            # Chuẩn hóa tên folder, tên file & tin nhắn Zalo
│   └── test_ta_pipeline.py        # Bộ 12 nhóm kiểm thử tự động toàn dự án
├── style_bank/                    # 21 phiếu đáp án mẫu chuẩn văn phong CMATH
└── templates/                     # Header pdfLaTeX & logo CMATH
```

---

## Bảo mật thông tin cá nhân
File [`.gitignore`](.gitignore) mặc định chặn không đưa lên Git bất kỳ thông tin riêng tư nào của từng trợ giảng:
- Token & khóa bí mật: `.env`, `config/google_token.json`, `config/client_secret.json`, `config/antigravity_bridge.json`
- Phiên trình duyệt & dữ liệu lớp riêng: `config/chrome_form_profile/`, `config/classes.json`, `config/form_links.json`, `config/form_schemas.json`, `config/form_submissions.json`
- File tạm & PDF xuất cục bộ: `output/*` (trừ `.gitkeep`), `graphify-out/`

---

## Kiểm thử tự động
Chạy toàn bộ **12 nhóm kiểm thử** (không làm thay đổi Google Sheets / Drive / Form thật):
```powershell
python -X utf8 scripts\test_ta_pipeline.py
```
