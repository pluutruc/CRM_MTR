"""Cấu hình tập trung (SSOT) cho hệ thống CRM Miền Trung (CRM_MTR)."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
REF_DIR = DATA_DIR / "ref"
BASELINE_DIR = DATA_DIR / "baseline"
OUTPUT_DIR = DATA_DIR / "output"

# Google Drive / Sheets IDs (chỉ dùng khi đọc/đồng bộ với Drive)
DRIVE_IDS = {
    "crm_root_folder": "1D5V7rA-Owk0EzT842IFqQ8Y8UiQRC1Ri",
    "crm_data_sync_folder": "1abDi3wML-GFOrHpl6FTgzBCC7rYaxx9j",
    "ref_folder": "1KMM7XevpzhnjGMJ_xy8pVKsenYpO3Dqe",
    "colab_thamchieu": "1EaGmslLn9wHZWugvpSM6TT1LmMTXAJFrlOQA2Pc8JTM",
    "new_source": "1RdALXswBC_JfhDglmfhcL9IdENYv8xTEdVULJsQjpaE",
    "staging_total_merged": "1R5fnXeIcl-IRYkXJfWk6CA8vLve_fnhQPu6RTSrtQBc",
    "qtkd_report": "1RE1K1dTDXmHfQOndYgeJa6LNQXEKL87SFtej71fgw30",
    "dest_dln_mtr": "1zIsYLNmazEavNj4Y2yxd0cl-obWifevHD1ZPTaXdza0",
    "dest_canh_bao": "1EvzNC1CHR7vioLasklXmisKPi1mspt8wWQU2fPEPAeY",
    "dest_hieu_suat": "1AKzZWdyV6fS5flOaO21b-62EcfkHkH-V-oTe2zD_VSs",
    "dest_pc07": "1hanBXitu5wfRui4CJbCty5UqMVM-tiuggs7f_oRdlfI",
}

RAW_FILES = {
    "order_facilities": {
        "keyword": "Order Facilities with Facility",
        "local_file": RAW_DIR / "order_facilities.csv",
        "sheet_id": "1ScpAj9OpTr6otVPx3e50YiV6cCZaaanY2-pTcEmHCPA",
    },
    "new_contracts": {
        "keyword": "New Contracts with Order Report",
        "local_file": RAW_DIR / "new_contracts.csv",
        "sheet_id": "12EgdBZDQKxDIzEO2qfCScYo3XRs1YyvOcADRRyQ1PGc",
    },
    "all_tickets": {
        "keyword": "All Ticket-Order Report",
        "local_file": RAW_DIR / "all_tickets.csv",
        "sheet_id": "1F_ZgDpEME8wVdsVIHa0IatykBpv5HLcOSXxCgWLtEfw",
    },
    "bao_cao_don_hang": {
        "keyword": "Bao cao don hang",
        "local_file": RAW_DIR / "bao_cao_don_hang.csv",
        "sheet_id": "11GBO6VS1pXhJOGWm0tk-2Wup8rNWyrJBEIJBZtg7TkI",
    },
    "all_payment_status": {
        "keyword": "All payment status",
        "local_file": RAW_DIR / "all_payment_status.csv",
        "sheet_id": "1DGrH9yZG_4xQXxQijsl0nbpjnFLFvIDcAhsT5dk4NpY",
    },
}

REF_FILES = {
    "nhap_ten_sale": REF_DIR / "NHAP TEN SALE.xlsx",
    "pc07": REF_DIR / "PC07.xlsx",
    "danang": REF_DIR / "Phan bo sale-KV Da Nang.xlsx",
    "quyuoc": REF_DIR / "Quy ước.xlsx",
    "ftel": REF_DIR / "Ftel+ Đại lý.xlsx",
    "colab_thamchieu": REF_DIR / "Colab_thamchieu.xlsx",
}

TARGET_COLS_39 = [
    "Chuẩn hóa tên sale", "Chuẩn hóa tên đại lý + CTV", "Nhân viên sale điền thủ công",
    "Nhân viên sale (Kết hợp CRM và thủ công)", "Trạng thái đơn hàng", "Tình trạng lắp đặt",
    "Ngày xuất hóa đơn", "Địa chỉ PC07", "Địa chỉ", "BZ", "Doi_khu_vuc",
    "Tinh_trang_don_hang", "Loai_Hop_dong", "Tinh_trang_lap_dat", "Tinh_trang_thanh_toan",
    "Gia_tri_Hop_dong", "Tháng &năm lên đơn", "Tháng & năm ký HĐ", "Ngày lắp đặt",
    "Tháng & năm lắp đặt", "Tháng & năm tính KPI (thanh toán)", "Số ngày quá hạn tạo đơn mà chưa tạo HĐ",
    "Cảnh báo tạo đơn nhưng chưa tạo HĐ", "Số ngày quá hạn kể từ ngày tạo HĐ", "Cảnh báo quá hạn ký HĐ",
    "Số ngày quá hạn thanh toán", "Cảnh báo quá hạn thanh toán", "Tên Đại lý", "Đơn vị lắp đặt",
    "Số ngày kể từ ngày giao / thay đổi trạng thái", "Nguyên nhân", "Nguyên nhân chi tiết",
    "Ftel phản hồi", "Sale / Đại lý xác nhận Hủy / giữ Ticket", "Lý do Hủy / giữ Ticket",
    "Số ngày từ ticket đến lắp đặt", "Flag lắp đặt", "Số ngày tồn lắp đặt", "Nhóm tồn lắp đặt",
]
