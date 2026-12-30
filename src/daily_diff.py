"""Module đối soát biến động dữ liệu từng file nguồn & bảng đã ghép giữa 2 ngày."""

import json
import re
import subprocess
import sys
import time
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import OUTPUT_DIR, REF_FILES  # noqa: E402
from src.input_loader import load_and_merge_source_files  # noqa: E402
from src.kpi_calculator import compute_kpi_columns, load_reference_tables  # noqa: E402
from src.merge_engine import merge_five_sources  # noqa: E402

CONFIG_FOLDER = "1klPA0FCVROjfvXBr3PE3DjK5myz-xgdM"  # 04_Config_And_Docs
TRACKED_COLS = [
    "[Bc] Stage",
    "Tinh_trang_don_hang",
    "Tình trạng lắp đặt",
    "Tinh_trang_thanh_toan",
    "[Hđ] Contract: Contract Name",
    "[Tk] End Date",
]


def diff_single_source(df_old: pd.DataFrame, df_new: pd.DataFrame, source_name: str, key_cols: list[str]) -> tuple[dict, pd.DataFrame]:
    """Đối chiếu từng file nguồn riêng lẻ theo khóa chính."""
    def _make_key(df: pd.DataFrame) -> pd.Series:
        s = df[key_cols[0]].fillna("").astype(str).str.strip().str.upper()
        for kc in key_cols[1:]:
            s = s + "|" + df[kc].fillna("").astype(str).str.strip().str.upper()
        return s

    k_old = set(_make_key(df_old)) - {"", "|"}
    k_new = set(_make_key(df_new)) - {"", "|"}
    added = k_new - k_old
    removed = k_old - k_new

    summary = {
        "Nguon_Du_Lieu": source_name,
        "Ngay_Cu_25_12": len(df_old),
        "Ngay_Moi_30_12": len(df_new),
        "Chenh_Lech": len(df_new) - len(df_old),
        "Ban_Ghi_Moi_Them": len(added),
        "Ban_Ghi_Bi_Mat": len(removed),
    }

    diff_rows = []
    if removed:
        df_rem = df_old[_make_key(df_old).isin(removed)].head(200)
        for r in df_rem.to_dict(orient="records"):
            diff_rows.append({
                "Nguon": source_name,
                "Loai": "BI_MAT_SO_VOI_CU",
                "Khoa_Chinh": " | ".join(str(r.get(k, "")) for k in key_cols),
                "Chi_Tiet": " | ".join(f"{k}={v}" for k, v in list(r.items())[:5] if v),
            })
    if added:
        df_add = df_new[_make_key(df_new).isin(added)].head(200)
        for r in df_add.to_dict(orient="records"):
            diff_rows.append({
                "Nguon": source_name,
                "Loai": "MOI_THEM",
                "Khoa_Chinh": " | ".join(str(r.get(k, "")) for k in key_cols),
                "Chi_Tiet": " | ".join(f"{k}={v}" for k, v in list(r.items())[:5] if v),
            })
    return summary, pd.DataFrame(diff_rows)


def diff_master_tables(df_old: pd.DataFrame, df_new: pd.DataFrame, max_detail_rows: int = 5000) -> tuple[dict, pd.DataFrame]:
    """Đối chiếu biến động đơn hàng trên bảng tổng hợp đã ghép."""
    def _prep(df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        out["_key"] = (
            out["Order"].fillna("").astype(str).str.strip().str.upper()
            + "|"
            + out["Facility: Facility Code"].fillna("").astype(str).str.strip().str.upper()
        )
        return out.drop_duplicates(subset=["_key"], keep="last").set_index("_key")

    o = _prep(df_old)
    n = _prep(df_new)

    added_keys = n.index.difference(o.index)
    removed_keys = o.index.difference(n.index)
    common_keys = o.index.intersection(n.index)

    # Tìm các dòng có thay đổi ở các cột trạng thái theo dõi
    o_c = o.loc[common_keys, TRACKED_COLS].fillna("").astype(str)
    n_c = n.loc[common_keys, TRACKED_COLS].fillna("").astype(str)
    changed_mask = (o_c != n_c).any(axis=1)
    changed_keys = common_keys[changed_mask]

    summary = {
        "Tong_Cu": len(o),
        "Tong_Moi": len(n),
        "Moi_Them": len(added_keys),
        "Thay_Doi_Trang_Thai": len(changed_keys),
        "Bi_Mat_So_Voi_Cu": len(removed_keys),
        "Giu_Nguyen": len(common_keys) - len(changed_keys),
    }

    details = []
    # Ưu tiên đưa toàn bộ BI_MAT + THAY_DOI_TRANG_THAI + MOI_THEM (giới hạn max_detail_rows để Sheet nhẹ)
    for k in removed_keys[:1000]:
        r = o.loc[k]
        details.append({
            "Loai_Bien_Dong": "BI_MAT_SO_VOI_CU",
            "Order": r.get("Order", ""),
            "Facility_Code": r.get("Facility: Facility Code", ""),
            "Facility_Name": r.get("Facility: Facility Name", ""),
            "Province": r.get("Facility: Province", ""),
            "Sale": r.get("Nhân viên sale (Kết hợp CRM và thủ công)", ""),
            "Chi_Tiet_Thay_Doi": f"Có ở ngày cũ (Stage={r.get('[Bc] Stage', '')}), không có ở ngày mới",
        })

    for k in changed_keys[:2000]:
        r_old, r_new = o.loc[k], n.loc[k]
        diffs = [
            f"{c}: {r_old[c]} -> {r_new[c]}"
            for c in TRACKED_COLS
            if str(r_old[c]) != str(r_new[c])
        ]
        details.append({
            "Loai_Bien_Dong": "THAY_DOI_TRANG_THAI",
            "Order": r_new.get("Order", ""),
            "Facility_Code": r_new.get("Facility: Facility Code", ""),
            "Facility_Name": r_new.get("Facility: Facility Name", ""),
            "Province": r_new.get("Facility: Province", ""),
            "Sale": r_new.get("Nhân viên sale (Kết hợp CRM và thủ công)", ""),
            "Chi_Tiet_Thay_Doi": " | ".join(diffs),
        })

    rem_slots = max(0, max_detail_rows - len(details))
    for k in added_keys[:rem_slots]:
        r = n.loc[k]
        details.append({
            "Loai_Bien_Dong": "MOI_THEM",
            "Order": r.get("Order", ""),
            "Facility_Code": r.get("Facility: Facility Code", ""),
            "Facility_Name": r.get("Facility: Facility Name", ""),
            "Province": r.get("Facility: Province", ""),
            "Sale": r.get("Nhân viên sale (Kết hợp CRM và thủ công)", ""),
            "Chi_Tiet_Thay_Doi": f"Đơn mới (Stage={r.get('[Bc] Stage', '')}, Lắp đặt={r.get('Tình trạng lắp đặt', '')})",
        })

    return summary, pd.DataFrame(details)


def run_cmd(cmd: list[str]) -> str:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr)
    return res.stdout.strip()


def main() -> None:
    raw25 = BASE_DIR / "data/raw"
    raw30 = BASE_DIR / "data/raw_30_12"

    # Đọc 5 file ngày 25/12 và 30/12
    sources_25 = {
        "order_facilities": load_and_merge_source_files([raw25 / "order_facilities.csv"], "order_facilities")[0],
        "new_contracts": load_and_merge_source_files([raw25 / "new_contracts.csv"], "new_contracts")[0],
        "all_tickets": load_and_merge_source_files([raw25 / "all_tickets.csv"], "all_tickets")[0],
        "bao_cao_don_hang": load_and_merge_source_files([raw25 / "bao_cao_don_hang.csv"], "bao_cao_don_hang")[0],
        "all_payment_status": load_and_merge_source_files([raw25 / "all_payment_status.csv"], "all_payment_status")[0],
    }
    sources_30 = {
        "order_facilities": load_and_merge_source_files([raw30 / "order_facilities.csv"], "order_facilities")[0],
        "new_contracts": load_and_merge_source_files([raw30 / "new_contracts.csv"], "new_contracts")[0],
        "all_tickets": load_and_merge_source_files([raw30 / "all_tickets.csv"], "all_tickets")[0],
        "bao_cao_don_hang": load_and_merge_source_files([raw30 / "bao_cao_don_hang_1.csv", raw30 / "bao_cao_don_hang_2.csv"], "bao_cao_don_hang")[0],
        "all_payment_status": load_and_merge_source_files([raw30 / "all_payment_status.csv"], "all_payment_status")[0],
    }

    # 1. Đối chiếu từng file nguồn riêng lẻ
    key_map = {
        "order_facilities": ["Order", "Facility: Facility Code"],
        "new_contracts": ["Contract: Contract Name"],
        "all_tickets": ["WorkOrder Portal ID"],
        "bao_cao_don_hang": ["Order Name", "Facility: Facility Name"],
        "all_payment_status": ["Payment: Payment Number"],
    }
    file_summaries, file_diffs = [], []
    for k, keys in key_map.items():
        s, d = diff_single_source(sources_25[k], sources_30[k], k, keys)
        file_summaries.append(s)
        if not d.empty:
            file_diffs.append(d)

    df_file_sum = pd.DataFrame(file_summaries)
    df_file_diff = pd.concat(file_diffs, ignore_index=True) if file_diffs else pd.DataFrame()

    # 2. Đối chiếu bảng đã ghép (25/12 từ DataStore vs 30/12 mới chạy)
    df_master_25 = pd.read_csv(OUTPUT_DIR / "datastore_ver000/crm_master.csv.gz", dtype=str, keep_default_na=False, compression="gzip")
    df_68_30, _ = merge_five_sources(
        sources_30["order_facilities"], sources_30["new_contracts"], sources_30["all_tickets"],
        sources_30["bao_cao_don_hang"], sources_30["all_payment_status"],
    )
    refs = load_reference_tables(REF_FILES)
    df_master_30 = compute_kpi_columns(df_68_30, refs)

    m_sum, df_m_diff = diff_master_tables(df_master_25, df_master_30)
    print("\n=== THỐNG KÊ TỪNG FILE (25/12 vs 30/12) ===")
    print(df_file_sum.to_string(index=False))
    print("\n=== THỐNG KÊ BẢNG GHÉP MASTER ===", m_sum)

    # 3. Đẩy lên Google Sheet DoiSoat_BienDong_Ngay_ver000 trong 04_Config_And_Docs/
    out = run_cmd(["gsheets", "mutate", "create", "--title", "DoiSoat_BienDong_Ngay_ver000"])
    sid = re.search(r"\(ID:\s*([^)]+)\)", out).group(1).strip()
    run_cmd(["gsheets", "mutate", "rename-sheet", sid, "--sheet-id", "0", "--title", "Thong_Ke_Tong_Quan"])
    run_cmd(["gsheets", "mutate", "add-sheet", sid, "--title", "Chi_Tiet_Bien_Dong_Master"])
    run_cmd(["gsheets", "mutate", "add-sheet", sid, "--title", "Chi_Tiet_Tung_File_Nguon"])

    sum_block = (
        [["THỐNG KÊ TỪNG FILE ĐẦU VÀO (25/12/2026 vs 30/12/2026)", "", "", "", "", ""]]
        + [df_file_sum.columns.tolist()]
        + df_file_sum.astype(str).values.tolist()
        + [[""], ["THỐNG KÊ BIẾN ĐỘNG BẢNG ĐÃ GHÉP (MASTER)", "", "", "", "", ""]]
        + [list(m_sum.keys()), [str(v) for v in m_sum.values()]]
    )

    ops = [{"op": "write", "range": "'Thong_Ke_Tong_Quan'!A1", "data": sum_block}]
    if not df_m_diff.empty:
        ops.append({"op": "write", "range": "'Chi_Tiet_Bien_Dong_Master'!A1", "data": [df_m_diff.columns.tolist()] + df_m_diff.astype(str).values.tolist()})
    if not df_file_diff.empty:
        ops.append({"op": "write", "range": "'Chi_Tiet_Tung_File_Nguon'!A1", "data": [df_file_diff.columns.tolist()] + df_file_diff.astype(str).values.tolist()})

    Path("/tmp/daily_diff_ops.json").write_text(json.dumps(ops, ensure_ascii=False), encoding="utf-8")
    run_cmd(["gsheets", "mutate", "batch", sid, "-f", "/tmp/daily_diff_ops.json"])
    time.sleep(2)
    run_cmd(["gdrive", "mutate", "mv", sid, CONFIG_FOLDER])
    print(f"\nDONE_DIFF_SHEET=https://docs.google.com/spreadsheets/d/{sid}/edit")


if __name__ == "__main__":
    main()
