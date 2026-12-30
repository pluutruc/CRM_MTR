"""Module Tầng 2: Đọc DataStore_ver000, lọc & chọn cột theo cấu hình Admin rồi đẩy ra Google Sheets."""

import csv
import json
import re
import subprocess
import sys
import time
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import OUTPUT_DIR  # noqa: E402

DATASTORE_DIR = OUTPUT_DIR / "datastore_ver000"
MTR_FOLDER = "12R7_k_h9JGex1B17We7gtQ3pQhMwr2Nz"

# Đúng 51 cột của tab DỮ LIỆU NGUỒN trong DU LIEU NGUON-KV MIEN TRUNG (theo thứ tự A -> AY)
DLN_MTR_51_COLS = [
    "[Bc] Stage",
    "[Bc] Account: Account Name",
    "Facility: Facility Name",
    "Facility: Ward",
    "Facility: Province",
    "[Bc] Created Date",
    "[Bc] Quantity",
    "Order",
    "[Hđ] Contract: Contract Name",
    "[Hđ] Số Hợp Đồng",
    "[Hđ] Contract: Created Date",
    "[Hđ] Contract Signed Date",
    "Nhân viên sale (Kết hợp CRM và thủ công)",
    "[Bc] Referral: Account Name",
    "[Tk] WorkOrder Portal ID",
    "[Tk] Ticket FTEL Id",
    "Địa chỉ",
    "Ngày lắp đặt",
    "[Bc] MST",
    "[Tt] Payment: Payment Number",
    "[Tt] Invoice Datetime",
    "[Tt] Invoice URL",
    "[Tt] Invoice Number F",
    "[Tt] QR Code URL",
    "BZ",
    "Facility: Phone",
    "Order Facility: Created Date",
    "Facility: Facility Code",
    "Phân loại thiết bị theo Order",
    "Doi_khu_vuc",
    "Tinh_trang_don_hang",
    "Loai_Hop_dong",
    "Tinh_trang_lap_dat",
    "Tinh_trang_thanh_toan",
    "Gia_tri_Hop_dong",
    "[Tt] Payment Date",
    "Tháng & năm tính KPI (thanh toán)",
    "Số ngày quá hạn tạo đơn mà chưa tạo HĐ",
    "Cảnh báo tạo đơn nhưng chưa tạo HĐ",
    "Số ngày quá hạn kể từ ngày tạo HĐ",
    "Cảnh báo quá hạn ký HĐ",
    "Số ngày quá hạn thanh toán",
    "Cảnh báo quá hạn thanh toán",
    "Đơn vị lắp đặt",
    "Tên Đại lý",
    "Số ngày kể từ ngày giao / thay đổi trạng thái",
    "Nguyên nhân",
    "Nguyên nhân chi tiết",
    "Ftel phản hồi",
    "Sale / Đại lý xác nhận Hủy / giữ Ticket",
    "Lý do Hủy / giữ Ticket",
]


def load_datastore_master(datastore_dir: Path = DATASTORE_DIR) -> pd.DataFrame:
    """Đọc toàn bộ shard master từ DataStore."""
    manifest = json.loads((datastore_dir / "manifest.json").read_text(encoding="utf-8"))
    frames = [
        pd.read_csv(datastore_dir / f["file"], dtype=str, keep_default_na=False, compression="gzip")
        for f in manifest["master_files"]
    ]
    return pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]


def select_columns_by_name(df_master: pd.DataFrame, col_names: list[str], rename_map: dict[str, str] | None = None) -> pd.DataFrame:
    """Trích xuất đúng danh sách cột theo tên; cột chưa có trong master sẽ để trống."""
    out = pd.DataFrame(index=df_master.index)
    for col in col_names:
        out_name = rename_map.get(col, col) if rename_map else col
        out[out_name] = df_master[col] if col in df_master.columns else ""
    return out


def run_cmd(cmd: list[str], retries: int = 5, delay: int = 10) -> str:
    for attempt in range(1, retries + 1):
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            return res.stdout.strip()
        err = res.stderr.strip()
        if any(k in err for k in ("429", "500", "502", "503", "RATE_LIMIT")) and attempt < retries:
            time.sleep(min(60, delay * attempt))
            continue
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{err}")
    return ""


def create_sheet(title: str, first_tab: str) -> str:
    out = run_cmd(["gsheets", "mutate", "create", "--title", title])
    sid = re.search(r"\(ID:\s*([^)]+)\)", out).group(1).strip()
    run_cmd(["gsheets", "mutate", "rename-sheet", sid, "--sheet-id", "0", "--title", first_tab])
    return sid


def resize_grid(sid: str, sheet_id: int, rows: int, cols: int) -> None:
    req = {
        "requests": [
            {
                "updateSheetProperties": {
                    "properties": {"sheetId": sheet_id, "gridProperties": {"rowCount": rows, "columnCount": cols}},
                    "fields": "gridProperties(rowCount,columnCount)",
                }
            }
        ]
    }
    p = Path("/tmp/l2_resize.json")
    p.write_text(json.dumps(req), encoding="utf-8")
    run_cmd(["gsheets", "mutate", "raw-batch", sid, "-f", str(p)])


def write_df_chunked(sid: str, tab_name: str, df: pd.DataFrame, chunk_size: int = 5000) -> None:
    rows = [df.columns.tolist()] + df.values.tolist()
    info = json.loads(run_cmd(["gsheets", "readonly", "list-sheets", sid, "--json"]))
    tab_id = next(s["id"] for s in info if s["title"] == tab_name)
    resize_grid(sid, tab_id, len(rows) + 50, max(len(df.columns), 10))
    tmp = Path("/tmp/l2_chunk.json")
    for start in range(0, len(rows), chunk_size):
        chunk = rows[start : start + chunk_size]
        ops = [{"op": "write", "range": f"'{tab_name}'!A{start + 1}", "data": chunk}]
        tmp.write_text(json.dumps(ops, ensure_ascii=False), encoding="utf-8")
        run_cmd(["gsheets", "mutate", "batch", sid, "-f", str(tmp)])
        print(f"  + [{tab_name}] ghi dòng {start + 1:,} - {start + len(chunk):,}")
        time.sleep(0.4)


def main() -> None:
    t0 = time.perf_counter()
    df_master = load_datastore_master()
    print(f"[Tầng 2] Đọc DataStore master: {len(df_master):,} dòng x {df_master.shape[1]} cột ({time.perf_counter()-t0:.2f}s)")

    # Chuẩn bị bảng phân bổ 51 cột giống DU LIEU NGUON-KV MIEN TRUNG
    rename_map = {"[Bc] MST": "MST", "BZ": "Tên leader", "[Tt] Payment Date": "Ngày thanh toán"}
    df_dln = select_columns_by_name(df_master, DLN_MTR_51_COLS, rename_map=rename_map)

    # 1. Tạo file đích TEST_PhanBo_DLN_MTR_ver000 và đẩy đủ dữ liệu 51 cột
    dest_id = create_sheet("TEST_PhanBo_DLN_MTR_ver000", "DỮ LIỆU NGUỒN")
    print(f"[Tạo file đích] TEST_PhanBo_DLN_MTR_ver000 ({dest_id})")
    write_df_chunked(dest_id, "DỮ LIỆU NGUỒN", df_dln, chunk_size=5000)

    # 2. Tạo bảng cấu hình Admin_Config_PhanBo_ver000 để Admin tự thêm/chỉnh luồng sau này
    cfg_id = create_sheet("Admin_Config_PhanBo_ver000", "Cau_Hinh_Luong")
    run_cmd(["gsheets", "mutate", "add-sheet", cfg_id, "--title", "Danh_Sach_Cot_Nguon"])

    df_src_cols = pd.DataFrame(
        {
            "STT": list(range(1, len(df_master.columns) + 1)),
            "Ten_Cot_Trong_DataStore": df_master.columns.tolist(),
            "Vi_Du_Gia_Tri": [str(df_master.iloc[0][c])[:80] for c in df_master.columns],
        }
    )
    df_flows = pd.DataFrame(
        [
            {
                "Active": "TRUE",
                "Ten_Luong": "TEST_DLN_KV_Mien_Trung",
                "Spreadsheet_ID_Dich": dest_id,
                "Ten_Tab_Dich": "DỮ LIỆU NGUỒN",
                "Dieu_Kien_Loc": "ALL",
                "Danh_Sach_Cot_Lay": " | ".join(DLN_MTR_51_COLS),
                "Ghi_Chu": "Cấu hình mẫu 51 cột giống DU LIEU NGUON-KV MIEN TRUNG",
            }
        ]
    )
    write_df_chunked(cfg_id, "Cau_Hinh_Luong", df_flows)
    write_df_chunked(cfg_id, "Danh_Sach_Cot_Nguon", df_src_cols)

    # Chuyển cả 2 file vào MTR_ver000
    print("Chờ 45s trước khi chuyển 2 file vào MTR_ver000...")
    time.sleep(45)
    for fid, label in [(dest_id, "TEST_PhanBo_DLN_MTR_ver000"), (cfg_id, "Admin_Config_PhanBo_ver000")]:
        run_cmd(["gdrive", "mutate", "mv", fid, MTR_FOLDER], retries=5, delay=25)
        print(f"  Moved {label} -> https://docs.google.com/spreadsheets/d/{fid}/edit")
        time.sleep(15)


if __name__ == "__main__":
    main()
