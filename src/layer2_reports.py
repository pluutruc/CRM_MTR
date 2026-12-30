"""Module Tầng 2: Tính sẵn các báo cáo tổng hợp từ DataStore và phân bổ theo cấu hình Admin."""

import json
import sys
import time
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import OUTPUT_DIR  # noqa: E402

DATASTORE_DIR = OUTPUT_DIR / "datastore_ver000"
REPORTS_LOCAL_DIR = OUTPUT_DIR / "layer2_reports_preview"

MTR_PROVINCES = {
    "Thành phố Đà Nẵng", "Tỉnh Quảng Ngãi", "Tỉnh Quảng Trị",
    "Tỉnh Khánh Hòa", "Tỉnh Lâm Đồng", "Tỉnh Gia Lai",
    "Thành phố Huế", "Tỉnh Đắk Lắk", "Tỉnh Quảng Nam",
    "Tỉnh Bình Định", "Tỉnh Phú Yên", "Tỉnh Kon Tum", "Tỉnh Ninh Thuận",
}


def load_datastore(ds_dir: Path = DATASTORE_DIR) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Đọc toàn bộ shard master và ticket base từ thư mục DataStore."""
    manifest = json.loads((ds_dir / "manifest.json").read_text(encoding="utf-8"))
    master_frames = [
        pd.read_csv(ds_dir / f["file"], dtype=str, keep_default_na=False, compression="gzip")
        for f in manifest["master_files"]
    ]
    df_master = pd.concat(master_frames, ignore_index=True) if len(master_frames) > 1 else master_frames[0]

    ticket_frames = [
        pd.read_csv(ds_dir / f["file"], dtype=str, keep_default_na=False, compression="gzip")
        for f in manifest["ticket_base_files"]
    ]
    df_ticket = pd.concat(ticket_frames, ignore_index=True) if len(ticket_frames) > 1 else ticket_frames[0]
    return df_master, df_ticket, manifest


def apply_filter_rule(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Áp dụng quy tắc lọc từ cột Dieu_Kien_Loc trong Admin_Config_PhanBo."""
    r = str(rule or "ALL").strip().upper()
    if r in ("", "ALL"):
        return df
    if r == "MIEN_TRUNG":
        in_prov = df["Facility: Province"].isin(MTR_PROVINCES)
        has_doi = df["Doi_khu_vuc"].fillna("").astype(str).str.strip() != ""
        has_leader = df["BZ"].fillna("").astype(str).str.strip() != ""
        return df[in_prov | has_doi | has_leader].copy()
    if r == "ACTIVE_ONLY":
        done = (
            (df["[Bc] Stage"] == "Completed")
            & (df["Tình trạng lắp đặt"] == "Đã lắp đặt")
            & (df["Tinh_trang_thanh_toan"] == "Đã thanh toán")
        )
        return df[~done].copy()
    raise ValueError(f"Không nhận diện được Dieu_Kien_Loc: {rule!r}")


def build_qtkd_summary_table(df_ticket: pd.DataFrame, df_master: pd.DataFrame) -> pd.DataFrame:
    """Bảng 1: Tổng hợp Tiến độ lắp đặt chuẩn QTKD (đếm từ All Ticket-Order) đối chiếu với Master."""
    t = df_ticket.copy()
    t["_prov"] = t["Facility: Province: Custom Metadata Name"].fillna("").astype(str).str.strip()
    t["_inst"] = t["End Date"].fillna("").astype(str).str.strip().ne("").astype(int)
    qtkd = (
        t.groupby("_prov", as_index=False)
        .agg(QTKD_Tong_Ticket=("_prov", "count"), QTKD_Da_Lap=("_inst", "sum"))
        .rename(columns={"_prov": "Tinh_TP"})
    )
    qtkd["QTKD_Cho_Lap"] = qtkd["QTKD_Tong_Ticket"] - qtkd["QTKD_Da_Lap"]
    qtkd["Ty_Le_Da_Lap_%"] = (qtkd["QTKD_Da_Lap"] / qtkd["QTKD_Tong_Ticket"].replace(0, 1) * 100).round(2)

    m = df_master.copy()
    m["_prov"] = m["[Tk] Facility: Province: Custom Metadata Name"].fillna("").astype(str).str.strip()
    m["_tk_inst"] = pd.to_numeric(m["SL_Ticket_Da_Lap"], errors="coerce").fillna(0).astype(int)
    m_grp = m[m["_prov"] != ""].groupby("_prov", as_index=False).agg(CRM_SL_Ticket_Da_Lap=("_tk_inst", "sum")).rename(columns={"_prov": "Tinh_TP"})

    out = qtkd.merge(m_grp, on="Tinh_TP", how="left").fillna(0)
    out["CRM_SL_Ticket_Da_Lap"] = out["CRM_SL_Ticket_Da_Lap"].astype(int)
    out["Chenh_Lech_Orphan"] = out["CRM_SL_Ticket_Da_Lap"] - out["QTKD_Da_Lap"]
    return out.sort_values("QTKD_Tong_Ticket", ascending=False).reset_index(drop=True)


def build_sale_performance_table(df_master: pd.DataFrame) -> pd.DataFrame:
    """Bảng 2: Hiệu suất tổng hợp theo từng Nhân viên Sale (kết hợp CRM + thủ công)."""
    m = df_master.copy()
    m["_sale"] = m["Nhân viên sale (Kết hợp CRM và thủ công)"].fillna("").astype(str).str.strip()
    m = m[m["_sale"] != ""]
    m["_qty"] = pd.to_numeric(m["[Bc] Quantity"], errors="coerce").fillna(0).astype(int)
    m["_signed"] = (m["Tinh_trang_don_hang"] == "Đã ký HĐ").astype(int)
    m["_installed"] = (m["Tình trạng lắp đặt"] == "Đã lắp đặt").astype(int)
    m["_paid"] = (m["Tinh_trang_thanh_toan"] == "Đã thanh toán").astype(int)
    m["_amount"] = pd.to_numeric(m["Gia_tri_Hop_dong"], errors="coerce").fillna(0.0)
    m["_leader"] = m["BZ"].fillna("").astype(str).str.strip()

    agg = (
        m.groupby("_sale", as_index=False)
        .agg(
            Leader=("_leader", lambda s: s[s != ""].iloc[0] if (s != "").any() else ""),
            Tong_Don=("Order", "count"),
            Tong_Thiet_Bi=("_qty", "sum"),
            Da_Ky_HD=("_signed", "sum"),
            Da_Lap_Dat=("_installed", "sum"),
            Da_Thanh_Toan=("_paid", "sum"),
            Tong_Gia_Tri_HD=("_amount", "sum"),
        )
        .rename(columns={"_sale": "Nhan_Vien_Sale"})
    )
    return agg.sort_values("Tong_Don", ascending=False).reset_index(drop=True)


def build_overdue_warning_table(df_master: pd.DataFrame) -> pd.DataFrame:
    """Bảng 3: Cảnh báo quá hạn tạo HĐ, ký HĐ, thanh toán theo từng Sale."""
    m = df_master.copy()
    m["_sale"] = m["Nhân viên sale (Kết hợp CRM và thủ công)"].fillna("").astype(str).str.strip()
    m = m[m["_sale"] != ""]
    w_hd = m["Cảnh báo tạo đơn nhưng chưa tạo HĐ"].fillna("")
    w_ky = m["Cảnh báo quá hạn ký HĐ"].fillna("")
    w_tt = m["Cảnh báo quá hạn thanh toán"].fillna("")

    m["Chua_QH_TaoHD_15d"] = (w_hd == "Chưa quá hạn <15 ngày").astype(int)
    m["QH_TaoHD_Tren15d"] = w_hd.str.startswith("Quá hạn").astype(int)
    m["QH_KyHD_Duoi10d"] = (w_ky == "Quá hạn <10 ngày").astype(int)
    m["QH_KyHD_10_30d"] = (w_ky == "Quá hạn 10-30 ngày").astype(int)
    m["QH_KyHD_30_60d"] = (w_ky == "Quá hạn 30-60 ngày").astype(int)
    m["QH_KyHD_Tren60d"] = (w_ky == "Quá hạn >60 ngày").astype(int)
    m["QH_TT_Duoi15d"] = (w_tt == "Quá hạn <15 ngày").astype(int)
    m["QH_TT_15_30d"] = (w_tt == "Quá hạn 15-30 ngày").astype(int)
    m["QH_TT_30_60d"] = (w_tt == "Quá hạn 30-60 ngày").astype(int)
    m["QH_TT_Tren60d"] = (w_tt == "Quá hạn >60 ngày").astype(int)

    cols = [
        "Chua_QH_TaoHD_15d", "QH_TaoHD_Tren15d",
        "QH_KyHD_Duoi10d", "QH_KyHD_10_30d", "QH_KyHD_30_60d", "QH_KyHD_Tren60d",
        "QH_TT_Duoi15d", "QH_TT_15_30d", "QH_TT_30_60d", "QH_TT_Tren60d",
    ]
    agg = m.groupby("_sale", as_index=False)[cols].sum().rename(columns={"_sale": "Nhan_Vien_Sale"})
    agg["Tong_Canh_Bao"] = agg[[c for c in cols if c != "Chua_QH_TaoHD_15d"]].sum(axis=1)
    return agg[agg["Tong_Canh_Bao"] > 0].sort_values("Tong_Canh_Bao", ascending=False).reset_index(drop=True)


def build_pc07_doi_kv_table(df_master: pd.DataFrame) -> pd.DataFrame:
    """Bảng 4: Tổng hợp tiến độ PC07 theo Tỉnh/TP và Đội/Khu vực."""
    m = df_master.copy()
    m["_prov"] = m["Facility: Province"].fillna("").astype(str).str.strip()
    m["_doi"] = m["Doi_khu_vuc"].fillna("").astype(str).str.strip()
    m = m[(m["_doi"] != "") | m["_prov"].isin(MTR_PROVINCES)]
    m["_signed"] = (m["Tinh_trang_don_hang"] == "Đã ký HĐ").astype(int)
    m["_wait_sign"] = (m["Tinh_trang_don_hang"] == "Chờ ký HĐ").astype(int)
    m["_inst"] = (m["Tình trạng lắp đặt"] == "Đã lắp đặt").astype(int)
    m["_not_inst"] = (m["Tình trạng lắp đặt"] == "Chưa lắp đặt").astype(int)
    m["_paid"] = (m["Tinh_trang_thanh_toan"] == "Đã thanh toán").astype(int)
    m["_wait_pay"] = (m["Tinh_trang_thanh_toan"] == "Chờ thanh toán").astype(int)

    agg = (
        m.groupby(["_prov", "_doi"], as_index=False)
        .agg(
            Tong_Co_So=("Order", "count"),
            Da_Ky_HD=("_signed", "sum"),
            Cho_Ky_HD=("_wait_sign", "sum"),
            Da_Lap_Dat=("_inst", "sum"),
            Chua_Lap_Dat=("_not_inst", "sum"),
            Da_Thanh_Toan=("_paid", "sum"),
            Cho_Thanh_Toan=("_wait_pay", "sum"),
        )
        .rename(columns={"_prov": "Tinh_TP", "_doi": "Doi_Khu_Vuc"})
    )
    return agg.sort_values(["Tinh_TP", "Tong_Co_So"], ascending=[True, False]).reset_index(drop=True)


def main() -> None:
    t0 = time.perf_counter()
    REPORTS_LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    df_master, df_ticket, _ = load_datastore()

    t_qtkd = build_qtkd_summary_table(df_ticket, df_master)
    t_sale = build_sale_performance_table(df_master)
    t_warn = build_overdue_warning_table(df_master)
    t_pc07 = build_pc07_doi_kv_table(df_master)

    t_qtkd.to_csv(REPORTS_LOCAL_DIR / "1_Tong_Hop_QTKD_Da_Lap.csv", index=False, encoding="utf-8-sig")
    t_sale.to_csv(REPORTS_LOCAL_DIR / "2_Hieu_Suat_Sale.csv", index=False, encoding="utf-8-sig")
    t_warn.to_csv(REPORTS_LOCAL_DIR / "3_Canh_Bao_Qua_Han.csv", index=False, encoding="utf-8-sig")
    t_pc07.to_csv(REPORTS_LOCAL_DIR / "4_Bao_Cao_PC07_Doi_KV.csv", index=False, encoding="utf-8-sig")

    print(f"[Tầng 2] Tính xong 4 bảng báo cáo trong {time.perf_counter() - t0:.2f}s:")
    print(f"  1. Tong_Hop_QTKD_Da_Lap: {len(t_qtkd)} dòng | Tổng QTKD đã lắp={t_qtkd['QTKD_Da_Lap'].sum():,}")
    print(f"  2. Hieu_Suat_Sale:       {len(t_sale)} dòng | Tổng đơn={t_sale['Tong_Don'].sum():,}")
    print(f"  3. Canh_Bao_Qua_Han:     {len(t_warn)} dòng | Tổng cảnh báo={t_warn['Tong_Canh_Bao'].sum():,}")
    print(f"  4. Bao_Cao_PC07_Doi_KV:  {len(t_pc07)} dòng | Tổng cơ sở MTR={t_pc07['Tong_Co_So'].sum():,}")


if __name__ == "__main__":
    main()
