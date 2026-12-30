"""Module Đối soát số liệu Đã Lắp Đặt chuẩn phòng QTKD."""

import pandas as pd


def reconcile_installation_with_qtkd(
    df_ticket: pd.DataFrame,
    df_merged_107: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    So sánh số lượng Đã Lắp Đặt giữa:
    1) Chuẩn QTKD: đếm trực tiếp trên All Ticket-Order Report (End Date != "")
    2) Bản tổng hợp 107 cột (new_source mới): đếm theo Tình trạng lắp đặt == 'Đã lắp đặt' và Flag lắp đặt == 1.

    Trả về:
    - summary_df: Bảng tổng hợp theo Tỉnh/TP
    - diff_df: Danh sách chi tiết các Ticket/Order gây chênh lệch và nguyên nhân
    """
    t = df_ticket.copy()
    t["_wo_id"] = t["WorkOrder Portal ID"].fillna("").astype(str).str.strip()
    t["_order"] = t["Order: Order Name"].fillna("").astype(str).str.strip().str.upper()
    t["_prov"] = t["Facility: Province: Custom Metadata Name"].fillna("").astype(str).str.strip()
    t["_end"] = t["End Date"].fillna("").astype(str).str.strip()
    t["_installed_qtkd"] = (t["_end"] != "").astype(int)

    qtkd_by_prov = (
        t.groupby("_prov", dropna=False)
        .agg(
            QTKD_Tong_Ticket=("_wo_id", "count"),
            QTKD_Da_Lap=("_installed_qtkd", "sum"),
        )
        .reset_index()
        .rename(columns={"_prov": "Tinh_TP"})
    )
    qtkd_by_prov["QTKD_Cho_Lap"] = qtkd_by_prov["QTKD_Tong_Ticket"] - qtkd_by_prov["QTKD_Da_Lap"]

    m = df_merged_107.copy()
    m["_wo_id"] = m["[Tk] WorkOrder Portal ID"].fillna("").astype(str).str.strip()
    m["_prov"] = m["[Tk] Facility: Province: Custom Metadata Name"].fillna("").astype(str).str.strip()
    m["_has_tk"] = (m["_wo_id"] != "").astype(int)
    m["_da_lap_tinhtrang"] = (m["Tình trạng lắp đặt"].fillna("").astype(str).str.strip() == "Đã lắp đặt").astype(int)
    m["_da_lap_flag1"] = (pd.to_numeric(m["Flag lắp đặt"], errors="coerce").fillna(0) == 1).astype(int)

    crm_by_prov = (
        m[m["_has_tk"] == 1]
        .groupby("_prov", dropna=False)
        .agg(
            CRM_Ticket_Ghep=("_wo_id", "count"),
            CRM_Da_Lap_TinhTrang=("_da_lap_tinhtrang", "sum"),
            CRM_Da_Lap_Flag1=("_da_lap_flag1", "sum"),
        )
        .reset_index()
        .rename(columns={"_prov": "Tinh_TP"})
    )

    summary_df = qtkd_by_prov.merge(crm_by_prov, on="Tinh_TP", how="outer").fillna(0)
    for c in summary_df.columns:
        if c != "Tinh_TP":
            summary_df[c] = summary_df[c].astype(int)
    summary_df["Chenh_TinhTrang_vs_QTKD"] = summary_df["CRM_Da_Lap_TinhTrang"] - summary_df["QTKD_Da_Lap"]
    summary_df["Chenh_Flag1_vs_QTKD"] = summary_df["CRM_Da_Lap_Flag1"] - summary_df["QTKD_Da_Lap"]
    summary_df = summary_df.sort_values("QTKD_Tong_Ticket", ascending=False).reset_index(drop=True)

    # Phân tích chi tiết từng Ticket đã lắp ở QTKD nhưng thiếu hoặc trùng trong CRM
    wo_counts_in_crm = m[m["_wo_id"] != ""].groupby("_wo_id").size().to_dict()
    wo_flag1_in_crm = m[m["_wo_id"] != ""].groupby("_wo_id")["_da_lap_flag1"].max().to_dict()

    diff_rows = []
    for row in t[t["_installed_qtkd"] == 1].to_dict(orient="records"):
        wo = row["_wo_id"]
        cnt = wo_counts_in_crm.get(wo, 0)
        if cnt == 0:
            reason = "Ticket đã lắp ở QTKD nhưng không được ghép vào Order Facilities (trùng nhiều ticket/cơ sở hoặc thiếu Order)"
        elif cnt > 1:
            reason = f"Ticket bị gán trùng {cnt} lần cho nhiều cơ sở (Fallback)"
        elif wo_flag1_in_crm.get(wo, 0) == 0:
            reason = "Đã ghép Ticket đã lắp nhưng Flag lắp đặt = 0 (thiếu Hợp đồng)"
        else:
            continue
        diff_rows.append({
            "WorkOrder Portal ID": wo,
            "Order": row["_order"],
            "Province": row["_prov"],
            "Facility": row.get("Facility: Facility Name", ""),
            "End Date": row["_end"],
            "Status": row.get("Status", ""),
            "So_lan_trong_CRM": cnt,
            "Nguyen_nhan": reason,
        })

    diff_df = pd.DataFrame(diff_rows)
    return summary_df, diff_df
