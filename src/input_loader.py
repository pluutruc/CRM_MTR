"""Module đọc đầu vào đa định dạng (CSV, XLSX, Google Sheets), tự gộp nhiều file & khử trùng.

Thiết kế hướng tới sự ổn định tuyệt đối cho Admin vận hành:
- Không mất số 0 đầu (Facility Code, MST, SĐT) nhờ đọc dạng chuỗi (dtype=str).
- Tự dò encoding cho CSV (utf-8-sig, utf-8, cp1258, latin1).
- Tự động gộp nhiều file tách nhỏ cùng nguồn và khử trùng theo khóa chính.
- Báo lỗi tiếng Việt rõ ràng, chỉ đích danh file/cột thiếu để Admin tự xử lý.
"""

from pathlib import Path
import pandas as pd

from src.merge_engine import EXPECTED_HEADERS

SOURCE_SPECS = {
    "order_facilities": {
        "keyword": "Order Facilities with Facility",
        "expected": EXPECTED_HEADERS["base"],
        "dedup_keys": ["Order", "Facility: Facility Code"],
    },
    "new_contracts": {
        "keyword": "New Contracts with Order Report",
        "expected": EXPECTED_HEADERS["contract"],
        "dedup_keys": ["Contract: Contract Name"],
    },
    "all_tickets": {
        "keyword": "All Ticket-Order Report",
        "expected": EXPECTED_HEADERS["ticket"],
        "dedup_keys": ["WorkOrder Portal ID"],
    },
    "bao_cao_don_hang": {
        "keyword": "Bao cao don hang",
        "expected": EXPECTED_HEADERS["report"],
        "dedup_keys": None,  # Không có ID riêng; giữ nguyên dòng gốc
    },
    "all_payment_status": {
        "keyword": "All payment status",
        "expected": EXPECTED_HEADERS["payment"],
        "dedup_keys": ["Payment: Payment Number"],
    },
}


class AdminInputError(RuntimeError):
    """Lỗi đầu vào kèm hướng dẫn sửa bằng tiếng Việt rõ ràng cho Admin."""


def read_csv_safely(path: Path) -> pd.DataFrame:
    """Đọc CSV tự dò bảng mã tiếng Việt, giữ nguyên mọi số 0 đầu."""
    encodings = ("utf-8-sig", "utf-8", "cp1258", "cp1252", "latin1")
    last_err = None
    for enc in encodings:
        try:
            df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding=enc)
            df.columns = [str(c).strip() for c in df.columns]
            return df
        except UnicodeDecodeError as e:
            last_err = e
    raise AdminInputError(
        f"[LỖI ĐỌC FILE CSV] Không đọc được bảng mã của file '{path.name}' ({last_err}). "
        "Hãy thử xuất lại file từ CRM dưới dạng CSV UTF-8 hoặc XLSX."
    )


def read_xlsx_safely(path: Path, expected_headers: list[str]) -> pd.DataFrame:
    """Đọc XLSX, tự tìm sheet chứa đúng bộ cột chuẩn và giữ nguyên chuỗi số 0 đầu."""
    xl = pd.ExcelFile(path)
    for sheet_name in xl.sheet_names:
        df = pd.read_excel(xl, sheet_name=sheet_name, dtype=str, keep_default_na=False)
        df.columns = [str(c).strip() for c in df.columns]
        if all(h in df.columns for h in expected_headers):
            return df
    # Fallback: đọc sheet đầu để báo chính xác cột nào bị thiếu
    df0 = pd.read_excel(xl, sheet_name=0, dtype=str, keep_default_na=False)
    df0.columns = [str(c).strip() for c in df0.columns]
    return df0


def read_single_file(path: Path, expected_headers: list[str]) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return read_csv_safely(path)
    if suffix in (".xlsx", ".xls"):
        return read_xlsx_safely(path, expected_headers)
    raise AdminInputError(
        f"[SAI ĐỊNH DẠNG] File '{path.name}' có đuôi '{suffix}' không được hỗ trợ. "
        "Hệ thống chỉ nhận file .csv, .xlsx hoặc Google Sheets."
    )


def load_and_merge_source_files(file_paths: list[Path], source_key: str) -> tuple[pd.DataFrame, dict]:
    """Đọc 1 hoặc nhiều file cùng nguồn, kiểm tra cột bắt buộc, gộp nối và khử trùng."""
    spec = SOURCE_SPECS[source_key]
    expected = spec["expected"]
    dedup_keys = spec["dedup_keys"]
    keyword = spec["keyword"]

    if not file_paths:
        raise AdminInputError(
            f"[THIẾU FILE NGUỒN] Không tìm thấy file nào chứa từ khóa '{keyword}' trong thư mục nguồn. "
            "Vui lòng tải file từ CRM và đưa vào thư mục CRM_Data_Sync rồi chạy lại."
        )

    frames = []
    per_file_counts = []
    for p in sorted(file_paths, key=lambda x: x.name):
        df = read_single_file(p, expected)
        if df.empty:
            raise AdminInputError(
                f"[FILE RỖNG] File '{p.name}' không có dữ liệu. Vui lòng kiểm tra lại trước khi chạy."
            )
        missing = [h for h in expected if h not in df.columns]
        if missing:
            raise AdminInputError(
                f"[THIẾU CỘT BẮT BUỘC] File '{p.name}' (nguồn '{keyword}') bị thiếu cột: {missing}. "
                "Vui lòng kiểm tra mẫu report xuất từ CRM."
            )
        frames.append(df)
        per_file_counts.append({"file": p.name, "rows": len(df)})

    combined = pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]
    raw_total = len(combined)
    dedup_removed = 0

    if dedup_keys and len(frames) > 1:
        # Chỉ khử trùng khi gộp từ nhiều file tách nhỏ; giữ dòng cuối/mới nhất
        non_empty_mask = combined[dedup_keys[0]].astype(str).str.strip() != ""
        part_valid = combined[non_empty_mask].drop_duplicates(subset=dedup_keys, keep="last")
        part_empty = combined[~non_empty_mask]
        combined = pd.concat([part_valid, part_empty], ignore_index=True)
        dedup_removed = raw_total - len(combined)

    meta = {
        "source": source_key,
        "files_count": len(file_paths),
        "files": per_file_counts,
        "raw_total_rows": raw_total,
        "dedup_removed": dedup_removed,
        "final_rows": len(combined),
    }
    return combined, meta
