"""Module Bước 2: Tính toán 39 cột nghiệp vụ & KPI (BQ:DC, tổng 107 cột)."""

import re
import time
import numpy as np
import pandas as pd

from config.settings import TARGET_COLS_39
from src.utils import make_matching_key, normalize_text_lower


def load_reference_tables(ref_paths: dict) -> dict[str, pd.DataFrame]:
    """Đọc 5 file tham chiếu từ đường dẫn cục bộ."""
    return {
        "nhap_ten_sale": pd.read_excel(ref_paths["nhap_ten_sale"], sheet_name="NHAP TEN SALE"),
        "pc07": pd.read_excel(ref_paths["pc07"], sheet_name="PC07"),
        "danang": pd.read_excel(ref_paths["danang"], sheet_name="Phan bo sale-KV Da Nang"),
        "quyuoc": pd.read_excel(ref_paths["quyuoc"], sheet_name="Quy ước"),
        "ftel": pd.read_excel(ref_paths["ftel"], sheet_name="Ftel+ Đại lý", header=1),
    }


def compute_kpi_columns(df_src: pd.DataFrame, refs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Tính 39 cột BQ:DC trực tiếp trên DataFrame 68 cột A:BP."""
    t0 = time.perf_counter()

    df_source_cols = df_src.copy()
    while df_source_cols.shape[1] < 68:
        df_source_cols[f"__empty_source_{df_source_cols.shape[1]}"] = ""

    df = df_source_cols.iloc[:, 0:68].copy()
    df["_original_order"] = range(len(df))
    for col in TARGET_COLS_39:
        df[col] = pd.Series("", index=df.index, dtype=object)

    nhap_ten_sale = refs["nhap_ten_sale"].copy()
    pc07 = refs["pc07"].copy()
    danang_df = refs["danang"].copy()
    quyuoc = refs["quyuoc"].copy()
    ftel = refs["ftel"].copy()

    # 1. Chuẩn hóa tên sale & đại lý
    df["Chuẩn hóa tên sale"] = normalize_text_lower(df["[Bc] Sales Owner: Portal User Full Name"])
    df["Chuẩn hóa tên đại lý + CTV"] = normalize_text_lower(df["[Bc] Referral: Account Name"])

    nhap_ten_sale["Order Name_clean"] = nhap_ten_sale["Order Name"].fillna("").astype(str).str.strip()
    df["Order_clean"] = df["Order"].fillna("").astype(str).str.strip()
    nhap_uniq = nhap_ten_sale.drop_duplicates(subset=["Order Name_clean"])
    df = df.merge(
        nhap_uniq[["Order Name_clean", "Tên sale chuẩn hóa"]],
        left_on="Order_clean",
        right_on="Order Name_clean",
        how="left",
    )
    df["Nhân viên sale điền thủ công"] = df["Tên sale chuẩn hóa"].fillna("")
    df.drop(columns=["Order Name_clean", "Tên sale chuẩn hóa", "Order_clean"], inplace=True, errors="ignore")

    df["Nhân viên sale (Kết hợp CRM và thủ công)"] = df["Chuẩn hóa tên sale"].where(
        df["Chuẩn hóa tên sale"] != "", df["Nhân viên sale điền thủ công"]
    )
    has_order_mask = df["Order"].notna() & (df["Order"].astype(str).str.strip() != "")
    df.loc[~has_order_mask, "Nhân viên sale (Kết hợp CRM và thủ công)"] = ""

    # 2. Trạng thái đơn hàng & Tình trạng lắp đặt
    df["Trạng thái đơn hàng"] = df["[Bc] Stage"].fillna("")
    df.loc[df["[Hđ] Status"].isin(["Cancelled", "Rejected"]), "Trạng thái đơn hàng"] = "Cancelled+Rejected"
    df.loc[~has_order_mask, "Trạng thái đơn hàng"] = ""

    tk_end_str = df["[Tk] End Date"].fillna("").astype(str).str.strip()
    df.loc[tk_end_str != "", "Tình trạng lắp đặt"] = "Đã lắp đặt"
    mask_bv = (tk_end_str == "") & (df["[Bc] Stage"] == "Payment - Installation")
    df.loc[mask_bv, "Tình trạng lắp đặt"] = "Chưa lắp đặt"
    df.loc[~has_order_mask, "Tình trạng lắp đặt"] = ""

    df["Ngày xuất hóa đơn"] = pd.to_datetime(
        df["[Tt] Invoice Datetime"].astype(str).str.extract(r"(\d{2}/\d{2}/\d{4})")[0],
        format="%d/%m/%Y",
        errors="coerce",
    )

    # 3. Địa chỉ PC07 & Địa chỉ
    pc07["Cột 1_str"] = pc07["Cột 1"].astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
    df["Facility Code_str"] = df["Facility: Facility Code"].astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
    pc07_uniq = pc07.drop_duplicates(subset=["Cột 1_str"])
    df = df.merge(pc07_uniq[["Cột 1_str", "Cột 13"]], left_on="Facility Code_str", right_on="Cột 1_str", how="left")
    df["Địa chỉ PC07"] = df["Cột 13"].fillna("")
    df.loc[df["Facility: Facility Code"].isna() | (df["Facility: Facility Code"].astype(str).str.strip() == ""), "Địa chỉ PC07"] = ""
    df.drop(columns=["Cột 1_str", "Facility Code_str", "Cột 13"], inplace=True, errors="ignore")

    df["Địa chỉ"] = df["[Tk] Facility: Full Address"].fillna("")
    mask_by = df["Địa chỉ"].astype(str).str.strip() == ""
    df.loc[mask_by, "Địa chỉ"] = df.loc[mask_by, "Địa chỉ PC07"]
    df.loc[~has_order_mask, "Địa chỉ"] = ""

    # 4. BZ & Đội/Khu vực
    quyuoc_bz = quyuoc.iloc[:, [18, 19]].dropna(subset=[quyuoc.columns[18]]).copy()
    quyuoc_bz.columns = ["S_val", "T_val"]
    quyuoc_bz = quyuoc_bz.drop_duplicates(subset=["S_val"])
    quyuoc_bz["S_val_clean"] = make_matching_key(quyuoc_bz["S_val"])
    df["BT_val_clean"] = make_matching_key(df["Nhân viên sale (Kết hợp CRM và thủ công)"])
    df = df.merge(quyuoc_bz[["S_val_clean", "T_val"]], left_on="BT_val_clean", right_on="S_val_clean", how="left")
    df["BZ"] = df["T_val"].fillna("")
    df.loc[df["Nhân viên sale (Kết hợp CRM và thủ công)"].astype(str).str.strip() == "", "BZ"] = ""
    df.drop(columns=["S_val_clean", "BT_val_clean", "T_val"], inplace=True, errors="ignore")

    danang_df["Phường_clean"] = danang_df["Phường, xã sau sắp xếp"].astype(str).str.replace(r"[^a-zA-Z0-9à-ỹÀ-Ỹ]", "", regex=True).str.lower().str.strip()
    danang_df["Tỉnh_clean"] = danang_df["Tỉnh/TP"].astype(str).str.replace(r"[^a-zA-Z0-9à-ỹÀ-Ỹ]", "", regex=True).str.lower().str.strip()
    df["Ward_clean"] = df["Facility: Ward"].astype(str).str.replace(r"[^a-zA-Z0-9à-ỹÀ-Ỹ]", "", regex=True).str.lower().str.strip()
    df["Province_clean"] = df["Facility: Province"].astype(str).str.replace(r"[^a-zA-Z0-9à-ỹÀ-Ỹ]", "", regex=True).str.lower().str.strip()
    danang_uniq = danang_df.drop_duplicates(subset=["Phường_clean", "Tỉnh_clean"])
    df = df.merge(
        danang_uniq[["Phường_clean", "Tỉnh_clean", "Đội/Khu vực"]],
        left_on=["Ward_clean", "Province_clean"],
        right_on=["Phường_clean", "Tỉnh_clean"],
        how="left",
    )
    df["Facility Code_str"] = df["Facility: Facility Code"].astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
    pc07_doi = pc07[["Cột 1_str", "Đội quản lý"]].copy()
    pc07_doi["Đội quản lý"] = pc07_doi["Đội quản lý"].fillna("").astype(str).str.strip()
    pc07_doi["_co_doi"] = pc07_doi["Đội quản lý"] != ""
    pc07_doi = pc07_doi.sort_values(by="_co_doi", ascending=True, kind="stable")
    pc07_uniq2 = pc07_doi.drop_duplicates(subset=["Cột 1_str"], keep="last").drop(columns=["_co_doi"])
    df = df.merge(pc07_uniq2[["Cột 1_str", "Đội quản lý"]], left_on="Facility Code_str", right_on="Cột 1_str", how="left")
    doi_pc07 = df["Đội quản lý"].fillna("").astype(str).str.strip()
    doi_danang = df["Đội/Khu vực"].fillna("").astype(str).str.strip()
    df["Doi_khu_vuc"] = doi_pc07.where(doi_pc07 != "", doi_danang)
    df.drop(
        columns=["Phường_clean", "Tỉnh_clean", "Đội/Khu vực", "Cột 1_str", "Facility Code_str", "Đội quản lý", "Ward_clean", "Province_clean"],
        inplace=True,
        errors="ignore",
    )

    # 5. Quy ước trạng thái đơn, loại HĐ, lắp đặt, thanh toán
    quyuoc_cb = quyuoc.iloc[:, [1, 2]].dropna().copy()
    quyuoc_cb.columns = ["BU_val", "CB_val"]
    quyuoc_cb = quyuoc_cb.drop_duplicates(subset=["BU_val"])
    df = df.merge(quyuoc_cb, left_on="Trạng thái đơn hàng", right_on="BU_val", how="left")
    df["Tinh_trang_don_hang"] = df["CB_val"].fillna("")
    df.drop(columns=["BU_val", "CB_val"], inplace=True, errors="ignore")

    handsign = df["[Hđ] Hand Sign"].fillna("").astype(str).str.strip().str.upper()
    df.loc[handsign.isin(["TRUE", "1", "1.0"]), "Loai_Hop_dong"] = "HĐ giấy"
    df.loc[handsign.isin(["FALSE", "0", "0.0"]), "Loai_Hop_dong"] = "HĐ điện tử"

    quyuoc_cd = quyuoc.iloc[:, [12, 13]].dropna().copy()
    quyuoc_cd.columns = ["AE_val", "CD_val"]
    quyuoc_cd = quyuoc_cd.drop_duplicates(subset=["AE_val"])
    df = df.merge(quyuoc_cd, left_on="[Tk] Status", right_on="AE_val", how="left")
    df["Tinh_trang_lap_dat"] = df["CD_val"].fillna("")
    df.drop(columns=["AE_val", "CD_val"], inplace=True, errors="ignore")

    # Thanh toán
    pay_num = df["[Tt] Payment: Payment Number"].fillna("").astype(str).str.strip()
    inv_url = df["[Tt] Invoice URL"].fillna("").astype(str).str.strip()
    qr_url = df["[Tt] QR Code URL"].fillna("").astype(str).str.strip()
    has_pay_info = (pay_num != "") | (inv_url != "") | (qr_url != "")

    aw_clean = df["[Tt] Payment Status"].fillna("").astype(str).str.strip()
    is_bw_before = (df["Ngày xuất hóa đơn"].notna() & (df["Ngày xuất hóa đơn"] <= pd.to_datetime("2025-09-12"))).fillna(False)

    def _parse_vnd_amount(val) -> float | None:
        if val is None or (isinstance(val, float) and np.isnan(val)):
            return None
        if isinstance(val, (int, float, np.integer, np.floating)):
            return float(val)
        s = re.sub(r"(?i)vnd", "", str(val)).strip()
        if not s or s.lower() in ("nan", "none"):
            return None
        # Chuẩn VN: 584.800.000 hoặc 584.800.000,0 hoặc 584800000,0
        if re.match(r"^-?\d{1,3}(\.\d{3})+(,\d+)?$", s) or re.match(r"^-?\d+,\d+$", s):
            s = s.replace(".", "").replace(",", ".")
        # Chuẩn Quốc tế: 584,800,000 hoặc 584,800,000.0
        elif re.match(r"^-?\d{1,3}(,\d{3})+(\.\d+)?$", s):
            s = s.replace(",", "")
        # Float string: 584800000.0 / 584800000.00
        elif re.match(r"^-?\d+\.\d+$", s):
            pass
        else:
            s = s.replace(".", "").replace(",", "")
        try:
            return float(s)
        except ValueError:
            return None

    parsed_bg = df["[Tt] Sub Total"].apply(_parse_vnd_amount)
    is_bg_zero = parsed_bg.eq(0).fillna(False)
    ay_empty = df["[Tt] Invoice Datetime"].fillna("").astype(str).str.strip() == ""
    waiting_no_inv = aw_clean.eq("Chờ thanh toán") & ay_empty & (inv_url == "")

    df["Tinh_trang_thanh_toan"] = np.select(
        [~has_order_mask, ~has_pay_info, waiting_no_inv, aw_clean != "", is_bw_before | is_bg_zero, ay_empty],
        ["", "", "Chưa xuất hóa đơn", df["[Tt] Payment Status"].fillna(""), "Đã thanh toán", "Chưa xuất hóa đơn"],
        default="",
    )

    df["Gia_tri_Hop_dong"] = pd.to_numeric(parsed_bg, errors="coerce")

    # 6. Mốc Tháng & Năm
    df["[Bc] Created Date_dt"] = pd.to_datetime(df["[Bc] Created Date"], dayfirst=True, errors="coerce")
    m_cg = df["[Bc] Created Date_dt"].notna()
    df.loc[m_cg, "Tháng &năm lên đơn"] = df.loc[m_cg, "[Bc] Created Date_dt"].dt.month.astype(str) + "/" + df.loc[m_cg, "[Bc] Created Date_dt"].dt.year.astype(str)

    df["[Hđ] Contract Signed Date_dt"] = pd.to_datetime(df["[Hđ] Contract Signed Date"], dayfirst=True, errors="coerce")
    m_ch = df["[Hđ] Contract Signed Date_dt"].notna()
    df.loc[m_ch, "Tháng & năm ký HĐ"] = df.loc[m_ch, "[Hđ] Contract Signed Date_dt"].dt.month.astype(str) + "/" + df.loc[m_ch, "[Hđ] Contract Signed Date_dt"].dt.year.astype(str)

    df["Ngày lắp đặt"] = pd.to_datetime(
        df["[Tk] End Date"].astype(str).str.extract(r"(\d{1,2}/\d{1,2}/\d{4})")[0],
        format="%d/%m/%Y",
        errors="coerce",
    )
    m_cj = df["Ngày lắp đặt"].notna()
    df.loc[m_cj, "Tháng & năm lắp đặt"] = df.loc[m_cj, "Ngày lắp đặt"].dt.month.astype(str) + "/" + df.loc[m_cj, "Ngày lắp đặt"].dt.year.astype(str)

    df["[Tt] Payment Date_dt"] = pd.to_datetime(df["[Tt] Payment Date"], dayfirst=True, errors="coerce")
    m_ck = df["[Tt] Payment Date_dt"].notna()
    df.loc[m_ck, "Tháng & năm tính KPI (thanh toán)"] = df.loc[m_ck, "[Tt] Payment Date_dt"].dt.month.astype(str) + "/" + df.loc[m_ck, "[Tt] Payment Date_dt"].dt.year.astype(str)

    # 7. Cảnh báo quá hạn
    today = pd.Timestamp.now(tz="Asia/Ho_Chi_Minh").normalize().tz_localize(None)
    al_ok = df["[Bc] Created Date"].fillna("").astype(str).str.strip() != ""
    q_ok = df["[Hđ] Contract: Contract Name"].fillna("").astype(str).str.strip() != ""
    days_created = (today - df["[Bc] Created Date_dt"]).dt.days

    df.loc[al_ok & q_ok, "Số ngày quá hạn tạo đơn mà chưa tạo HĐ"] = "Đã lên HĐ"
    m_cl_over = al_ok & (~q_ok) & (days_created > 15)
    df.loc[m_cl_over, "Số ngày quá hạn tạo đơn mà chưa tạo HĐ"] = (days_created.loc[m_cl_over] - 15).astype(int)
    df.loc[al_ok & (~q_ok) & (days_created <= 15), "Số ngày quá hạn tạo đơn mà chưa tạo HĐ"] = 0

    df.loc[al_ok & (~q_ok) & (days_created < 15), "Cảnh báo tạo đơn nhưng chưa tạo HĐ"] = "Chưa quá hạn <15 ngày"
    m_cm_over = al_ok & (~q_ok) & (days_created >= 15)
    df.loc[m_cm_over, "Cảnh báo tạo đơn nhưng chưa tạo HĐ"] = "Quá hạn " + (days_created.loc[m_cm_over] - 15).astype(int).astype(str) + " ngày"

    df["[Hđ] Contract: Created Date_dt"] = pd.to_datetime(df["[Hđ] Contract: Created Date"], dayfirst=True, errors="coerce")
    m_cn = q_ok & (df["Tinh_trang_don_hang"] == "Chờ ký HĐ")
    df.loc[m_cn, "Số ngày quá hạn kể từ ngày tạo HĐ"] = (today - df["[Hđ] Contract: Created Date_dt"]).dt.days.loc[m_cn]

    cn_vals = pd.to_numeric(df["Số ngày quá hạn kể từ ngày tạo HĐ"], errors="coerce")
    df.loc[cn_vals.notna() & (cn_vals < 10), "Cảnh báo quá hạn ký HĐ"] = "Quá hạn <10 ngày"
    df.loc[cn_vals.notna() & (cn_vals >= 10) & (cn_vals <= 30), "Cảnh báo quá hạn ký HĐ"] = "Quá hạn 10-30 ngày"
    df.loc[cn_vals.notna() & (cn_vals > 30) & (cn_vals <= 60), "Cảnh báo quá hạn ký HĐ"] = "Quá hạn 30-60 ngày"
    df.loc[cn_vals.notna() & (cn_vals > 60), "Cảnh báo quá hạn ký HĐ"] = "Quá hạn >60 ngày"

    m_cp_nonempty = df["Tinh_trang_thanh_toan"].notna() & (df["Tinh_trang_thanh_toan"] != "")
    m_cp_zero = m_cp_nonempty & df["Tinh_trang_thanh_toan"].isin(["Đã thanh toán", "Chưa xuất hóa đơn"])
    df.loc[m_cp_zero, "Số ngày quá hạn thanh toán"] = 0
    m_cp_over = m_cp_nonempty & (~df["Tinh_trang_thanh_toan"].isin(["Đã thanh toán", "Chưa xuất hóa đơn"]))
    df.loc[m_cp_over, "Số ngày quá hạn thanh toán"] = (today - df["Ngày xuất hóa đơn"]).dt.days.loc[m_cp_over].fillna(0)

    cp_vals = pd.to_numeric(df["Số ngày quá hạn thanh toán"], errors="coerce")
    df.loc[cp_vals.notna() & (cp_vals == 0), "Cảnh báo quá hạn thanh toán"] = "Trong hạn"
    df.loc[cp_vals.notna() & (cp_vals > 0) & (cp_vals <= 15), "Cảnh báo quá hạn thanh toán"] = "Quá hạn <15 ngày"
    df.loc[cp_vals.notna() & (cp_vals > 15) & (cp_vals <= 30), "Cảnh báo quá hạn thanh toán"] = "Quá hạn 15-30 ngày"
    df.loc[cp_vals.notna() & (cp_vals > 30) & (cp_vals <= 60), "Cảnh báo quá hạn thanh toán"] = "Quá hạn 30-60 ngày"
    df.loc[cp_vals.notna() & (cp_vals > 60), "Cảnh báo quá hạn thanh toán"] = "Quá hạn >60 ngày"

    # 8. Ghép Ftel + Đại lý
    ftel["WorkOrder Portal ID_clean"] = ftel["WorkOrder Portal ID"].fillna("").astype(str).str.strip()
    df["Tk_WorkOrder_Portal_ID_str"] = df["[Tk] WorkOrder Portal ID"].fillna("").astype(str).str.strip()
    ftel_uniq = ftel.drop_duplicates(subset=["WorkOrder Portal ID_clean"])
    ftel_cols = [
        "Tên Đại lý", "Đơn vị lắp đặt", "Số ngày kể từ ngày giao / thay đổi trạng thái",
        "Nguyên nhân", "Nguyên nhân chi tiết", "Ftel phản hồi",
        "Sale / Đại lý xác nhận Hủy / giữ Ticket", "Lý do Hủy / giữ Ticket",
    ]
    ftel_map = {c: f"{c}_f" for c in ftel_cols}
    df = df.merge(
        ftel_uniq[["WorkOrder Portal ID_clean"] + ftel_cols].rename(columns=ftel_map),
        left_on="Tk_WorkOrder_Portal_ID_str",
        right_on="WorkOrder Portal ID_clean",
        how="left",
    )
    mask_ftel_empty = df["Tk_WorkOrder_Portal_ID_str"] == ""
    for c in ftel_cols:
        df[c] = df[f"{c}_f"].fillna("")
        df.loc[mask_ftel_empty, c] = ""
    df.drop(columns=["WorkOrder Portal ID_clean", "Tk_WorkOrder_Portal_ID_str"] + list(ftel_map.values()), inplace=True, errors="ignore")

    # 9. Flag lắp đặt & Tồn lắp đặt
    df["[Tk] Due Date_dt"] = pd.to_datetime(df["[Tk] Due Date"], dayfirst=True, errors="coerce")
    m_cz = df["Ngày lắp đặt"].notna() & df["[Tk] Due Date_dt"].notna()
    df.loc[m_cz, "Số ngày từ ticket đến lắp đặt"] = (df.loc[m_cz, "Ngày lắp đặt"] - df.loc[m_cz, "[Tk] Due Date_dt"]).dt.days

    m_da_active = df["[Hđ] Order: Order Name"].notna() & (df["[Hđ] Order: Order Name"].astype(str).str.strip() != "")
    df.loc[m_da_active, "Flag lắp đặt"] = 0
    df.loc[m_da_active & ((df["Tình trạng lắp đặt"] == "Đã lắp đặt") | df["Ngày lắp đặt"].notna()), "Flag lắp đặt"] = 1

    df["[Tk] Created Date_dt"] = pd.to_datetime(df["[Tk] Created Date"], dayfirst=True, errors="coerce")
    m_db = df["[Tk] Created Date_dt"].notna() & (df["Flag lắp đặt"] == 0)
    df.loc[m_db, "Số ngày tồn lắp đặt"] = (today - df.loc[m_db, "[Tk] Created Date_dt"]).dt.days

    db_vals = pd.to_numeric(df["Số ngày tồn lắp đặt"], errors="coerce")
    df.loc[db_vals.notna() & (db_vals <= 3), "Nhóm tồn lắp đặt"] = "≤3 ngày"
    df.loc[db_vals.notna() & (db_vals > 3) & (db_vals <= 5), "Nhóm tồn lắp đặt"] = "3 - 5 ngày"
    df.loc[db_vals.notna() & (db_vals > 5) & (db_vals <= 10), "Nhóm tồn lắp đặt"] = "5 - 10 ngày"
    df.loc[db_vals.notna() & (db_vals > 10), "Nhóm tồn lắp đặt"] = ">10 ngày"

    temp_cols = ["[Bc] Created Date_dt", "[Hđ] Contract Signed Date_dt", "[Tt] Payment Date_dt", "[Hđ] Contract: Created Date_dt", "[Tk] Due Date_dt", "[Tk] Created Date_dt"]
    df.drop(columns=temp_cols, inplace=True, errors="ignore")

    df = df.sort_values("_original_order").reset_index(drop=True).drop(columns=["_original_order"], errors="ignore")
    print(f"[KPI] Tính xong 39 cột BQ:DC ({len(df):,} dòng) trong {time.perf_counter() - t0:.2f}s")
    return df
