"""Tạo Google Sheet biểu diễn Mindmap & phân tích luồng hệ thống CRM Miền Trung."""

import json
import re
import subprocess
import time
from pathlib import Path

MTR_FOLDER = "12R7_k_h9JGex1B17We7gtQ3pQhMwr2Nz"
TITLE = "CRM_MTR - So do Luong He thong (Mindmap)"


def run_cmd(cmd: list[str], retries: int = 4, delay: int = 15) -> str:
    for attempt in range(1, retries + 1):
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            return res.stdout.strip()
        err = res.stderr.strip()
        if any(k in err for k in ("429", "500", "503", "RATE_LIMIT")) and attempt < retries:
            time.sleep(delay * attempt)
            continue
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{err}")
    return ""


def hex_to_rgb(hex_color: str) -> dict:
    h = hex_color.lstrip("#")
    return {
        "red": int(h[0:2], 16) / 255.0,
        "green": int(h[2:4], 16) / 255.0,
        "blue": int(h[4:6], 16) / 255.0,
    }


def fmt_req(sheet_id: int, r1: int, r2: int, c1: int, c2: int, bg: str, fg: str = "#1F2937", bold: bool = False, align: str = "LEFT", font_size: int = 10) -> dict:
    return {
        "repeatCell": {
            "range": {"sheetId": sheet_id, "startRowIndex": r1, "endRowIndex": r2, "startColumnIndex": c1, "endColumnIndex": c2},
            "cell": {
                "userEnteredFormat": {
                    "backgroundColor": hex_to_rgb(bg),
                    "horizontalAlignment": align,
                    "verticalAlignment": "MIDDLE",
                    "wrapStrategy": "WRAP",
                    "textFormat": {
                        "foregroundColor": hex_to_rgb(fg),
                        "bold": bold,
                        "fontSize": font_size,
                    },
                }
            },
            "fields": "userEnteredFormat(backgroundColor,horizontalAlignment,verticalAlignment,wrapStrategy,textFormat)",
        }
    }


def merge_req(sheet_id: int, r1: int, r2: int, c1: int, c2: int) -> dict:
    return {
        "mergeCells": {
            "range": {"sheetId": sheet_id, "startRowIndex": r1, "endRowIndex": r2, "startColumnIndex": c1, "endColumnIndex": c2},
            "mergeType": "MERGE_ALL",
        }
    }


def border_req(sheet_id: int, r1: int, r2: int, c1: int, c2: int, color: str = "#CBD5E1") -> dict:
    b = {"style": "SOLID", "width": 1, "color": hex_to_rgb(color)}
    return {
        "updateBorders": {
            "range": {"sheetId": sheet_id, "startRowIndex": r1, "endRowIndex": r2, "startColumnIndex": c1, "endColumnIndex": c2},
            "top": b, "bottom": b, "left": b, "right": b, "innerHorizontal": b, "innerVertical": b,
        }
    }


def col_width_req(sheet_id: int, col_idx: int, px: int) -> dict:
    return {
        "updateDimensionProperties": {
            "range": {"sheetId": sheet_id, "dimension": "COLUMNS", "startIndex": col_idx, "endIndex": col_idx + 1},
            "properties": {"pixelSize": px},
            "fields": "pixelSize",
        }
    }


def main() -> None:
    sid = "1l9aTn3PaFHQIEg9iME0bprGkzIIT3omylDS-wspBst4"

    # Lấy sheetId thực tế của từng tab
    info = run_cmd(["gsheets", "readonly", "list-sheets", sid, "--json"])
    sheet_ids = {s["title"]: s["id"] for s in json.loads(info)}
    id_mm = sheet_ids.get("Mindmap_He_Thong", 0)
    id_dt = sheet_ids["Chi_tiet_4_Luong_QTKD"]
    id_lt = sheet_ids["Lo_trinh_Nang_Cap"]

    # --- DỮ LIỆU TAB 1: MINDMAP ---
    mindmap_rows = [
        ["SƠ ĐỒ MINDMAP — LUỒNG XỬ LÝ HỆ THỐNG CRM MIỀN TRUNG (HIỆN TẠI)", "", "", "", "", ""],
        ["TẦNG GỐC (HỆ THỐNG)", "NHÁNH CHÍNH (4 KHỐI)", "THÀNH PHẦN / BƯỚC XỬ LÝ", "CHI TIẾT DỮ LIỆU & LOGIC", "ĐIỂM NGHẼN / RỦI RO", "HƯỚNG TỐI ƯU (MTR_ver000)"],
        # Khối 1: Đầu vào (rows 2..8, 0-based)
        ["HỆ THỐNG CRM\nMIỀN TRUNG\n(105.626 dòng)", "1. ĐẦU VÀO THÔ\n(CRM_Data_Sync)", "1.1 Order Facilities with Facility", "105.627 dòng × 9 cột (Bảng gốc - mỗi dòng 1 cơ sở)", "Dữ liệu toàn quốc (chưa lọc khu vực)", "Đọc 1 lần vào RAM (Python)"],
        ["", "", "1.2 New Contracts with Order", "100.931 dòng × 10 cột ([Hđ] - sort mới nhất theo ngày/giờ)", "Nhiều HĐ trên 1 Order", "Giữ sort mới nhất"],
        ["", "", "1.3 All Ticket-Order Report", "92.022 dòng × 13 cột ([Tk] - WorkOrder, End Date)", "1 cơ sở có thể có >=2 Ticket", "Ưu tiên End Date + chống trùng"],
        ["", "", "1.4 Bao cao don hang", "96.686 dòng × 13 cột ([Bc] - Stage, Sales Owner, MST)", "Tách [Bc] MST ra cuối bảng", "Giữ nguyên cấu trúc"],
        ["", "", "1.5 All payment status", "79.915 dòng × 23 cột ([Tt] - Invoice, Sub Total, QR)", "Nhiều dòng payment / Order", "Chấm điểm chọn bản đủ nhất"],
        ["", "", "1.6 5 File Tham chiếu (DuLieuNguon_v01)", "NHAP TEN SALE, PC07, KV Da Nang, Quy ước, Ftel+ Đại lý", "Hardcode folder ID trong Colab", "Gom cấu hình SSOT"],
        # Khối 2: Xử lý ETL (rows 8..11)
        ["", "2. XỬ LÝ ETL\n(3 Colab Rời Rạc)", "Bước 1: Tool_Dong_Bo_CRM.ipynb", "Ghép 5 nguồn theo Order + Tên cơ sở -> 68 cột (A:BP)", "Ghi ra tận 3 file trung gian", "Gộp chung 1 Colab All-in-One"],
        ["", "", "Bước 2: dulieunguon_new_test_01.ipynb", "Đọc lại new_source A:BP -> tính 39 cột KPI (BQ:DC = 107 cột)", "Tốn I/O đọc/ghi lặp 105k dòng", "Tính ngay trong RAM (<25s)"],
        ["", "", "Bước 3: NewSource_phanbodulieu_v01.ipynb", "Đọc Colab_thamchieu (A1:DD30) -> đẩy về 4 file đích", "Đọc full 4 file đích (FORMULA)", "Kho gốc lưu Master CSV (148MB)"],
        # Khối 3: Đầu ra 4 File (rows 11..15)
        ["", "3. ĐẦU RA BÁO CÁO\n(4 File Google Sheets)", "Luồng 1: DU LIEU NGUON-KV MIEN TRUNG", "50 cột map (A:DD), chừa cột AC (=IMPORTRANGE từ File 3)", "Đã ~5,38M ô (riêng tab DLN)", "Cảnh báo ngưỡng >8M ô"],
        ["", "", "Luồng 2: CANH BAO QUA HAN (HĐ-LĐ-TT)", "31 cột map (B:DD), giữ cột A; theo dõi quá hạn 15/30/60d", "Apps Script Dashboard", "Tách Archive nếu vượt ngưỡng"],
        ["", "", "Luồng 3: HIEU SUAT LEADER-DLN", "54 cột map (B:BI), có ARRAYFORMULA G4/G6 (BI:BK)", "14 tab công thức, dễ chậm", "Pre-aggregate bảng tổng hợp"],
        ["", "", "Luồng 4: BAO CAO PC07-TRAM", "46 cột map (B:CH), chừa 39 cột; Looker Studio", "39 tab tỉnh -> rất gần trần 10M ô", "Ưu tiên tách Archive / tính sẵn"],
        # Khối 4: Đối soát QTKD (rows 15..18)
        ["", "4. ĐỐI SOÁT QTKD\n(Lệch Đã Lắp Đặt)", "Chênh lệch tổng: 88.918 (QTKD) vs 85.349 (CRM)", "QTKD đếm thẳng All Ticket (End Date <> ''); CRM đếm Order Facility", "Lệch -3.569 lượt", "Xuất bảng QTKD_Doi_Soat riêng"],
        ["", "", "Nguyên nhân 1 (3.698 ticket thiếu)", "1 cơ sở có >=2 Ticket đã lắp (VD: ORD-00000028 có 2 ticket)", "Bảng Order Facility chỉ giữ 1", "Đếm KPI lắp từ bảng Ticket"],
        ["", "", "Nguyên nhân 2 (+132 lượt trùng) & 3 (3 thiếu)", "Fallback gán lặp 86 Ticket cho 218 dòng; 3 Ticket thiếu Order", "Gây đếm ảo ở Order nhiều CS", "Chặn gán lặp Fallback"],
    ]

    # --- DỮ LIỆU TAB 2: CHI TIẾT 4 LUỒNG & QTKD ---
    detail_rows = [
        ["BẢNG ĐỐI CHIẾU 4 LUỒNG PHÂN BỔ (Colab_thamchieu) & ĐỐI SOÁT QTKD", "", "", "", "", ""],
        ["Luồng", "Tên File Đích", "Dải cột & Số cột map", "Cột công thức / đặc biệt giữ lại", "Ước tính số ô tab DLN (105.627 dòng)", "Lưu ý vận hành"],
        ["Luồng 1", "DU LIEU NGUON-KV MIEN TRUNG", "A:DD (50 cột map / 51)", "Cột AC: =IMPORTRANGE sang File 3 cột BK (Phân loại G4/G6)", "~5,38 triệu ô (+6 tab khác)", "Sale tra cứu + Apps Script"],
        ["Luồng 2", "KV MIỀN TRUNG_THEO DÕI TÌNH TRẠNG HĐ-LĐ-TT", "B:DD (31 cột map)", "Giữ nguyên cột A; theo dõi quá hạn 15/30/60 ngày", "~3,27 triệu ô (+9 tab khác)", "Apps Script Dashboard"],
        ["Luồng 3", "THEO DÕI HIỆU SUẤT LEADER-DLN", "B:BI (54 cột map / 60)", "Giữ cột A, 6 cột trống & BI:BK (=ARRAYFORMULA G4/G6)", "~5,70 triệu ô (+13 tab khác)", "Nguồn chính cấp cột BK cho Luồng 1"],
        ["Luồng 4", "BÁO CÁO PC07-TRAM-KV MIEN TRUNG", "B:CH (46 cột map / 85)", "Giữ cột A, 39 cột trống, cột CI công thức lắp đặt", "~4,85 - 9,08 triệu ô (+38 tab tỉnh)", "Nguồn Looker Studio — rủi ro chạm trần cao nhất"],
        ["", "", "", "", "", ""],
        ["SO SÁNH CÁCH TÍNH ĐÃ LẮP ĐẶT: PHÒNG QTKD vs BỘ CODE CŨ", "", "", "", "", ""],
        ["Hạng mục", "Phòng QTKD (Báo cáo Tổng hợp cột V)", "Hệ thống CRM cũ (new_source)", "Chênh lệch thực tế (21/12/2026)", "Nguyên nhân gốc rễ", "Giải pháp trong bản nâng cấp"],
        ["Đơn vị đếm", "1 dòng = 1 Ticket (WorkOrder Portal ID)", "1 dòng = 1 Order Facility (Cơ sở)", "88.918 (QTKD) vs 85.349 (CRM)", "3.698 Ticket bị rớt do 1 cơ sở có >=2 Ticket", "Bổ sung tab/nguồn đếm chuẩn từ df_ticket"],
        ["Điều kiện Đã lắp", "End Date <> '' (trên All Ticket-Order)", "[Tk] End Date <> '' (hoặc Flag=1 cần thêm HĐ)", "+132 lượt trùng ảo từ 86 Ticket", "Nhánh Fallback gán trùng 1 Ticket cho nhiều cơ sở", "Chặn gán lặp WorkOrder ID ở Fallback"],
    ]

    # --- DỮ LIỆU TAB 3: LỘ TRÌNH NÂNG CẤP ---
    roadmap_rows = [
        ["SO SÁNH HIỆN TẠI vs PHƯƠNG ÁN NÂNG CẤP ALL-IN-ONE (0 ĐỒNG)", "", "", ""],
        ["Tiêu chí", "Hiện tại (3 Colab rời)", "Nâng cấp (CRM_MTR All-in-One)", "Lợi ích đạt được"],
        ["Thao tác nhân viên", "Mở 3 link Colab, bấm chạy lần lượt", "Mở 1 link Colab duy nhất, bấm 1 nút Play", "Giảm thao tác, tránh chạy nhầm thứ tự"],
        ["Tốc độ xử lý", "Ghi/đọc lặp lại qua Total_Merged & new_source", "Xử lý 107 cột 1 lượt trong RAM (~25-30s tính toán)", "Giảm 70-80% lưu lượng Sheets API"],
        ["Kho dữ liệu gốc", "new_source (11,3 triệu ô - vượt trần 10M ô)", "master_107_cols.csv trên Drive (148MB, không giới hạn)", "Không bao giờ lỗi giới hạn 10M ô"],
        ["Đối soát QTKD", "Không có -> tự đếm bị lệch không rõ lý do", "Tự động xuất QTKD_Doi_Soat (tổng hợp + chi tiết dòng lệch)", "Minh bạch 100% chênh lệch với QTKD"],
        ["Phòng vệ quá tải Sheets", "Chưa có", "Cảnh báo ngưỡng >8M ô + Tách Archive năm cũ + Pre-aggregate", "Đảm bảo 4 file báo cáo chạy ổn định lâu dài"],
    ]

    # Ghi dữ liệu 3 tab
    batch_ops = [
        {"op": "write", "range": "'Mindmap_He_Thong'!A1", "data": mindmap_rows},
        {"op": "write", "range": "'Chi_tiet_4_Luong_QTKD'!A1", "data": detail_rows},
        {"op": "write", "range": "'Lo_trinh_Nang_Cap'!A1", "data": roadmap_rows},
    ]
    tmp_b = Path("/tmp/mindmap_data.json")
    tmp_b.write_text(json.dumps(batch_ops, ensure_ascii=False), encoding="utf-8")
    run_cmd(["gsheets", "mutate", "batch", sid, "-f", str(tmp_b)])

    # Định dạng đẹp (Mindmap colors, merge cells, borders, column widths)
    reqs = [
        # Tab 1: Mindmap_He_Thong
        merge_req(id_mm, 0, 1, 0, 6),
        fmt_req(id_mm, 0, 1, 0, 6, "#1E293B", "#FFFFFF", bold=True, align="CENTER", font_size=13),
        fmt_req(id_mm, 1, 2, 0, 6, "#334155", "#FFFFFF", bold=True, align="CENTER", font_size=10),
        # Tầng gốc merge dọc toàn bộ 16 dòng nhánh (row 2..18)
        merge_req(id_mm, 2, 18, 0, 1),
        fmt_req(id_mm, 2, 18, 0, 1, "#0F172A", "#FFFFFF", bold=True, align="CENTER", font_size=11),
        # Nhánh 1: Đầu vào (2..8) - Xanh dương
        merge_req(id_mm, 2, 8, 1, 2),
        fmt_req(id_mm, 2, 8, 1, 2, "#1D4ED8", "#FFFFFF", bold=True, align="CENTER", font_size=10),
        fmt_req(id_mm, 2, 8, 2, 6, "#EFF6FF", "#1E3A8A", bold=False),
        # Nhánh 2: ETL (8..11) - Tím
        merge_req(id_mm, 8, 11, 1, 2),
        fmt_req(id_mm, 8, 11, 1, 2, "#6D28D9", "#FFFFFF", bold=True, align="CENTER", font_size=10),
        fmt_req(id_mm, 8, 11, 2, 6, "#F5F3FF", "#4C1D95", bold=False),
        # Nhánh 3: Đầu ra 4 File (11..15) - Xanh lá
        merge_req(id_mm, 11, 15, 1, 2),
        fmt_req(id_mm, 11, 15, 1, 2, "#047857", "#FFFFFF", bold=True, align="CENTER", font_size=10),
        fmt_req(id_mm, 11, 15, 2, 6, "#ECFDF5", "#064E3B", bold=False),
        # Nhánh 4: Đối soát QTKD (15..18) - Cam/Đỏ
        merge_req(id_mm, 15, 18, 1, 2),
        fmt_req(id_mm, 15, 18, 1, 2, "#C2410C", "#FFFFFF", bold=True, align="CENTER", font_size=10),
        fmt_req(id_mm, 15, 18, 2, 6, "#FFF7ED", "#7C2D12", bold=False),
        # In đậm cột Thành phần (col 2) và cột Tối ưu (col 5)
        fmt_req(id_mm, 2, 8, 2, 3, "#DBEAFE", "#1E3A8A", bold=True),
        fmt_req(id_mm, 8, 11, 2, 3, "#EDE9FE", "#4C1D95", bold=True),
        fmt_req(id_mm, 11, 15, 2, 3, "#D1FAE5", "#064E3B", bold=True),
        fmt_req(id_mm, 15, 18, 2, 3, "#FFEDD5", "#7C2D12", bold=True),
        border_req(id_mm, 0, 18, 0, 6, "#94A3B8"),
        col_width_req(id_mm, 0, 160), col_width_req(id_mm, 1, 180), col_width_req(id_mm, 2, 240),
        col_width_req(id_mm, 3, 320), col_width_req(id_mm, 4, 240), col_width_req(id_mm, 5, 240),

        # Tab 2: Chi_tiet_4_Luong_QTKD
        merge_req(id_dt, 0, 1, 0, 6),
        fmt_req(id_dt, 0, 1, 0, 6, "#1E293B", "#FFFFFF", bold=True, align="CENTER", font_size=12),
        fmt_req(id_dt, 1, 2, 0, 6, "#047857", "#FFFFFF", bold=True, align="CENTER"),
        fmt_req(id_dt, 2, 6, 0, 6, "#F8FAFC", "#0F172A"),
        merge_req(id_dt, 7, 8, 0, 6),
        fmt_req(id_dt, 7, 8, 0, 6, "#C2410C", "#FFFFFF", bold=True, align="CENTER", font_size=11),
        fmt_req(id_dt, 8, 9, 0, 6, "#EA580C", "#FFFFFF", bold=True, align="CENTER"),
        fmt_req(id_dt, 9, 11, 0, 6, "#FFF7ED", "#7C2D12"),
        border_req(id_dt, 0, 6, 0, 6),
        border_req(id_dt, 7, 11, 0, 6),
        col_width_req(id_dt, 0, 120), col_width_req(id_dt, 1, 260), col_width_req(id_dt, 2, 200),
        col_width_req(id_dt, 3, 280), col_width_req(id_dt, 4, 240), col_width_req(id_dt, 5, 240),

        # Tab 3: Lo_trinh_Nang_Cap
        merge_req(id_lt, 0, 1, 0, 4),
        fmt_req(id_lt, 0, 1, 0, 4, "#1E293B", "#FFFFFF", bold=True, align="CENTER", font_size=12),
        fmt_req(id_lt, 1, 2, 0, 4, "#1D4ED8", "#FFFFFF", bold=True, align="CENTER"),
        fmt_req(id_lt, 2, 7, 0, 4, "#F8FAFC", "#0F172A"),
        fmt_req(id_lt, 2, 7, 0, 1, "#EFF6FF", "#1E3A8A", bold=True),
        border_req(id_lt, 0, 7, 0, 4),
        col_width_req(id_lt, 0, 180), col_width_req(id_lt, 1, 280), col_width_req(id_lt, 2, 320), col_width_req(id_lt, 3, 280),
    ]
    tmp_r = Path("/tmp/mindmap_fmt.json")
    tmp_r.write_text(json.dumps({"requests": reqs}), encoding="utf-8")
    run_cmd(["gsheets", "mutate", "raw-batch", sid, "-f", str(tmp_r)])

    time.sleep(2)
    run_cmd(["gdrive", "mutate", "mv", sid, MTR_FOLDER], retries=4, delay=20)
    print(f"DONE_URL=https://docs.google.com/spreadsheets/d/{sid}/edit")


if __name__ == "__main__":
    main()
