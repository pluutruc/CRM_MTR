# Hướng dẫn Thiết lập Tự động hóa trên Cloud (0 đồng)

Kiến trúc tự động hóa gồm **2 mảnh ghép miễn phí**:
1. **Google Apps Script (`apps_script/DriveWatcher.gs`)**: Canh thư mục `01_Input_Test` **3 tiếng/lần (từ 07:00 sáng đến 20:00 tối)**; khi phát hiện đủ 5 file mới sẽ tự gọi GitHub API.
2. **GitHub Actions (`.github/workflows/crm_mtr_auto.yml` + `src/run_cloud_pipeline.py`)**: Chạy Python xử lý toàn bộ 107k+ dòng trong ~1–2 phút và đẩy kết quả về Google Drive/Sheets.

---

## Bước 1: Tạo Google Service Account (cấp quyền cho GitHub đọc/ghi Drive)
1. Vào [Google Cloud Console](https://console.cloud.google.com/) → Tạo 1 Project mới (miễn phí, không cần thẻ thanh toán).
2. Bật 2 API: **Google Drive API** và **Google Sheets API**.
3. Vào **IAM & Admin → Service Accounts → Create Service Account** → Tạo khóa JSON (**Keys → Add Key → Create new key → JSON**) và tải file `.json` về máy.
4. Copy địa chỉ email của Service Account (dạng `...@...iam.gserviceaccount.com`), mở Google Drive và **Share quyền Editor** cho email đó vào thư mục `MTR_ver000` (và quyền **Viewer** vào `DuLieuNguon_v01`).

## Bước 2: Đưa dự án `CRM_MTR` lên GitHub (Repo Private)
1. Tạo 1 repository **Private** trên GitHub tên `CRM_MTR` và push thư mục `/home/phuonglt/Desktop/CRM_MTR` lên (`.gitignore` đã chặn không đẩy `data/`).
2. Vào **Settings → Secrets and variables → Actions → New repository secret**:
   - Name: `GOOGLE_SERVICE_ACCOUNT_JSON`
   - Value: Dán toàn bộ nội dung file `.json` tải ở Bước 1.

## Bước 3: Cài Google Apps Script Watcher
1. Tạo 1 file Google Apps Script mới tại [script.google.com](https://script.google.com/).
2. Dán nội dung từ `apps_script/DriveWatcher.gs`, sửa `GITHUB_OWNER` thành tên tài khoản GitHub của bạn.
3. Tạo một **GitHub Personal Access Token (Fine-grained)** có quyền `Actions: Read and write` + `Contents: Read and write` cho repo `CRM_MTR`.
4. Trong Apps Script: vào **Project Settings → Script Properties → Add script property**:
   - Property: `GITHUB_PAT` | Value: dán Token vừa tạo.
5. Chọn hàm **`setupThreeHourTrigger`** trên thanh công cụ và bấm **Run** đúng 1 lần để tự động cài lịch **3 tiếng quét 1 lần** (chỉ chạy trong khung giờ **07:00 – 20:00** giờ Việt Nam).

Từ lúc này, bạn Admin ở Đà Nẵng (dù dùng laptop hay PC) chỉ việc xóa 5 file cũ trong `01_Input_Test` và thả 5 file mới vào — hệ thống sẽ tự động quét và chạy theo lịch 3 tiếng/lần (07h – 20h)!
