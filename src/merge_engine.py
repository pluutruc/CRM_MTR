"""Module Bước 1 (Phần 1 Nâng cấp): Hợp nhất 5 bảng nguồn thành 68 cột chuẩn (A:BP).

Quy tắc chuẩn hóa:
- Contract: Ưu tiên Status (Completed > Processing > Verified > Cancelled > Rejected) -> Created Date + Time mới nhất.
  Khớp (Order, Facility Code) -> (Order, Fac_norm) -> Fuzzy >= 0.7 (bỏ Fallback gán bừa).
- Ticket: Ưu tiên End Date != "" -> Completed -> Created Date mới nhất.
  Khớp (Order, Fac_norm) + tie-breaker Ward/Province, chống gán lặp WorkOrder Portal ID.
- Report: Khớp (Order, Fac_norm) + tie-breaker Ward/Province, đánh dấu 1-1 cho 603 dòng trùng tên.
- Payment: Map 1-1 theo Order + chấm điểm chọn bản ghi đầy đủ nhất.
"""

import logging
import time
import numpy as np
import pandas as pd

from src.utils import clean_numeric_val, has_value, normalize_text_clean

logger = logging.getLogger("CRM_MTR.merge")

# Khai báo tên cột chuẩn của 5 nguồn
H_ORDER = "Order"
H_FAC_CODE = "Facility: Facility Code"
H_FAC_NAME = "Facility: Facility Name"
H_WARD = "Facility: Ward"
H_PROVINCE = "Facility: Province"
H_QUANTITY = "Quantity"
H_CREATED_BY = "Order Facility: Created By"
H_CREATED_DATE = "Order Facility: Created Date"
H_PHONE = "Facility: Phone"

H_CONTRACT_NAME = "Contract: Contract Name"
H_ORDER_NAME = "Order: Order Name"
H_ACCOUNT = "Account"
H_FACILITY = "Facility"
H_HAND_SIGN = "Hand Sign"
H_SO_HOP_DONG = "Số Hợp Đồng"
H_STATUS = "Status"
H_CONTRACT_CREATED_DATE = "Contract: Created Date"
H_CONTRACT_SIGNED_DATE = "Contract Signed Date"
H_TIME_CREATED = "Time (Created)"

H_WO_PORTAL_ID = "WorkOrder Portal ID"
H_TICKET_CREATED_DATE = "Created Date"
H_TICKET_FTEL_ID = "Ticket FTEL Id"
H_ACCOUNT_NAME = "Account: Account Name"
H_TICKET_FAC_NAME = "Facility: Facility Name"
H_FAC_FULL_ADDRESS = "Facility: Full Address"
H_TICKET_WARD = "Facility: Ward: Custom Metadata Name"
H_TICKET_PROVINCE = "Facility: Province: Custom Metadata Name"
H_TICKET_ORDER_NAME = "Order: Order Name"
H_DUE_DATE = "Due Date"
H_END_DATE = "End Date"
H_TICKET_STATUS = "Status"
H_CREATED_BY_FULL = "Created By: Full Name"

H_STAGE = "Stage"
H_BC_ACCOUNT_NAME = "Account: Account Name"
H_BC_FAC_NAME = "Facility: Facility Name"
H_BC_WARD = "Ward"
H_BC_PROVINCE = "Province"
H_BC_CREATED_DATE = "Created Date"
H_BC_QUANTITY = "Quantity"
H_BC_CREATED_BY = "Created By: Full Name"
H_BC_ORDER_NAME = "Order Name"
H_DESCRIPTION = "Description"
H_SALES_OWNER = "Sales Owner: Portal User Full Name"
H_REFERRAL_ACC = "Referral: Account Name"
H_MST = "MST"

H_PAYMENT_NUMBER = "Payment: Payment Number"
H_PAY_ORDER = "Order"
H_PAY_ACCOUNT = "Account"
H_TYPE = "Type"
H_PAYMENT_STATUS = "Payment Status"
H_SYNC_SAP = "Sync SAP"
H_INVOICE_DATETIME = "Invoice Datetime"
H_INVOICE_URL = "Invoice URL"
H_INVOICE_NUMBER = "Invoice Number F"
H_INVOICE_STATUS = "Invoice Status"
H_PAYMENT_DATE = "Payment Date"
H_PAYMENT_CREATED_BY = "Payment: Created By"
H_START_DATE = "Start Date"
H_EXPIRED_DATE = "Expired Date"
H_SUB_TOTAL = "Sub Total"
H_VAT_AMOUNT = "VAT Amount"
H_TOTAL_AMOUNT = "Total Amount"
H_TOTAL_CYCLE = "Total Cycle"
H_TOTAL_BONUS_CYCLE = "Total Bonus Cycle"
H_QR_CODE_URL = "QR Code URL"
H_INVOICE_ERROR = "Invoice Error"
H_PRODUCT_AMOUNT = "Product Amount"
H_PLAN_AMOUNT = "Plan Amount"

EXPECTED_HEADERS = {
    "base": [H_ORDER, H_FAC_CODE, H_FAC_NAME, H_WARD, H_PROVINCE, H_QUANTITY, H_CREATED_BY, H_CREATED_DATE, H_PHONE],
    "contract": [H_CONTRACT_NAME, H_ORDER_NAME, H_ACCOUNT, H_FACILITY, H_HAND_SIGN, H_SO_HOP_DONG, H_STATUS, H_CONTRACT_CREATED_DATE, H_CONTRACT_SIGNED_DATE, H_TIME_CREATED],
    "ticket": [H_WO_PORTAL_ID, H_TICKET_CREATED_DATE, H_TICKET_FTEL_ID, H_ACCOUNT_NAME, H_TICKET_FAC_NAME, H_FAC_FULL_ADDRESS, H_TICKET_WARD, H_TICKET_PROVINCE, H_TICKET_ORDER_NAME, H_DUE_DATE, H_END_DATE, H_TICKET_STATUS, H_CREATED_BY_FULL],
    "report": [H_STAGE, H_BC_ACCOUNT_NAME, H_BC_FAC_NAME, H_BC_WARD, H_BC_PROVINCE, H_BC_CREATED_DATE, H_BC_QUANTITY, H_BC_CREATED_BY, H_BC_ORDER_NAME, H_DESCRIPTION, H_SALES_OWNER, H_REFERRAL_ACC, H_MST],
    "payment": [H_PAYMENT_NUMBER, H_PAY_ORDER, H_PAY_ACCOUNT, H_TYPE, H_PAYMENT_STATUS, H_SYNC_SAP, H_INVOICE_DATETIME, H_INVOICE_URL, H_INVOICE_NUMBER, H_INVOICE_STATUS, H_PAYMENT_DATE, H_PAYMENT_CREATED_BY, H_START_DATE, H_EXPIRED_DATE, H_SUB_TOTAL, H_VAT_AMOUNT, H_TOTAL_AMOUNT, H_TOTAL_CYCLE, H_TOTAL_BONUS_CYCLE, H_QR_CODE_URL, H_INVOICE_ERROR, H_PRODUCT_AMOUNT, H_PLAN_AMOUNT],
}

CONTRACT_STATUS_RANK = {
    "COMPLETED": 5,
    "PROCESSING": 4,
    "VERIFIED": 3,
    "CANCELLED": 2,
    "REJECTED": 1,
}


def validate_headers(df: pd.DataFrame, expected: list[str], name: str) -> None:
    if df.empty:
        raise ValueError(f"Dữ liệu {name} trống.")
    cols = [str(c).strip() for c in df.columns]
    missing = [h for h in expected if h not in cols]
    if missing:
        raise KeyError(f"Thiếu cột tiêu đề tại {name}: {missing}")


def preprocess_contracts(df_contract: pd.DataFrame) -> pd.DataFrame:
    """Ưu tiên Status (Completed > Processing > Verified > Cancelled > Rejected) -> mới nhất."""
    if df_contract.empty:
        return df_contract
    t_df = df_contract.copy()
    t_df["_status_rank"] = (
        t_df[H_STATUS].fillna("").astype(str).str.strip().str.upper().map(lambda s: CONTRACT_STATUS_RANK.get(s, 0))
    )
    if H_CONTRACT_CREATED_DATE in t_df.columns and H_TIME_CREATED in t_df.columns:
        combined = t_df[H_CONTRACT_CREATED_DATE].astype(str).str.strip() + " " + t_df[H_TIME_CREATED].astype(str).str.strip()
        parsed = pd.to_datetime(combined, format="%d/%m/%Y %H:%M:%S.%f", errors="coerce")
        f_mask = parsed.isna() & (combined.str.strip() != "")
        if f_mask.any():
            parsed.update(pd.to_datetime(combined[f_mask], format="%d/%m/%Y %H:%M:%S", errors="coerce"))
        t_df["_dt"] = parsed.fillna(pd.Timestamp("1970-01-01"))
    else:
        t_df["_dt"] = pd.Timestamp("1970-01-01")
    t_df = t_df.sort_values(by=[H_ORDER_NAME, "_status_rank", "_dt"], ascending=[True, False, False])
    return t_df.drop(columns=["_status_rank", "_dt"])


def preprocess_tickets(df_ticket: pd.DataFrame) -> pd.DataFrame:
    """Ưu tiên Ticket đã có End Date -> Status Completed -> mới nhất theo Created Date."""
    if df_ticket.empty:
        return df_ticket
    t_df = df_ticket.copy()
    t_df["_has_end"] = t_df[H_END_DATE].fillna("").astype(str).str.strip().ne("").astype(int)
    t_df["_is_completed"] = t_df[H_TICKET_STATUS].fillna("").astype(str).str.strip().eq("Completed").astype(int)
    t_df["_created_dt"] = pd.to_datetime(t_df[H_TICKET_CREATED_DATE], dayfirst=True, errors="coerce").fillna(pd.Timestamp("1970-01-01"))
    t_df = t_df.sort_values(
        by=[H_TICKET_ORDER_NAME, "_has_end", "_is_completed", "_created_dt"],
        ascending=[True, False, False, False],
    )
    return t_df.drop(columns=["_has_end", "_is_completed", "_created_dt"])


def _payment_signal_count(payment_row: dict) -> int:
    info_cols = [
        H_PAYMENT_NUMBER, H_TYPE, H_PAYMENT_STATUS, H_SYNC_SAP,
        H_INVOICE_DATETIME, H_INVOICE_URL, H_INVOICE_NUMBER, H_INVOICE_STATUS,
        H_PAYMENT_DATE, H_PAYMENT_CREATED_BY, H_START_DATE, H_EXPIRED_DATE,
        H_SUB_TOTAL, H_VAT_AMOUNT, H_TOTAL_AMOUNT, H_TOTAL_CYCLE,
        H_TOTAL_BONUS_CYCLE, H_QR_CODE_URL, H_INVOICE_ERROR,
        H_PRODUCT_AMOUNT, H_PLAN_AMOUNT,
    ]
    return sum(has_value(payment_row.get(col, "")) for col in info_cols)


def build_lookup_table(
    df: pd.DataFrame,
    key_col: str,
    name_col: str | None = None,
    ward_col: str | None = None,
    prov_col: str | None = None,
) -> dict[str, list]:
    lookup: dict[str, list] = {}
    if df.empty:
        return lookup
    is_pay = key_col == H_PAY_ORDER
    for idx, r_dict in enumerate(df.to_dict(orient="records")):
        o_val = str(r_dict.get(key_col, "")).strip().upper()
        if not o_val:
            continue
        raw_fac = str(r_dict.get(name_col, "")).strip() if name_col else ""
        lookup.setdefault(o_val, []).append({
            "row_idx": idx,
            "data": r_dict,
            "fac_raw_upper": raw_fac.upper(),
            "fac_norm": normalize_text_clean(raw_fac) if name_col else "",
            "ward_norm": normalize_text_clean(r_dict.get(ward_col, "")) if ward_col else "",
            "prov_norm": normalize_text_clean(r_dict.get(prov_col, "")) if prov_col else "",
            "payment_signal_count": _payment_signal_count(r_dict) if is_pay else None,
        })
    return lookup


def _fuzzy_score(norm_a: str, norm_b: str) -> float:
    if not norm_a or not norm_b:
        return 0.0
    tokens = [t for t in norm_a.split() if t]
    target_str = f" {norm_b} "
    max_calc = sum(10 if len(t) > 3 else 1 for t in tokens)
    match_calc = sum((10 if len(t) > 3 else 1) for t in tokens if f" {t} " in target_str)
    return match_calc / max_calc if max_calc > 0 else 0.0


def match_candidate(
    candidates: list[dict],
    ref_fac_code: str,
    ref_fac_norm: str,
    ref_ward_norm: str,
    ref_prov_norm: str,
    target_type: str,
    used_indices: set[int] | None = None,
    used_wo_ids: set[str] | None = None,
) -> tuple[dict | None, str]:
    """Khớp ứng viên theo tầng ưu tiên; chống gán trùng 1-N ảo và bỏ Fallback gán bừa."""
    if not candidates:
        return None, "UNMATCHED"

    pool = candidates
    if used_indices is not None:
        pool = [c for c in pool if c["row_idx"] not in used_indices]
    if target_type == "TICKET" and used_wo_ids is not None:
        pool = [c for c in pool if str(c["data"].get(H_WO_PORTAL_ID, "")).strip() not in used_wo_ids]
    if not pool:
        return None, "EXHAUSTED"

    # 1. Khớp chính xác theo Facility Code (cho Contract)
    if target_type == "CONTRACT" and ref_fac_code:
        code_matches = [c for c in pool if c["fac_raw_upper"] == ref_fac_code]
        if code_matches:
            return code_matches[0], "EXACT_CODE"

    # 2. Khớp chính xác theo Tên cơ sở chuẩn hóa (kèm tie-breaker Ward/Province khi trùng tên)
    name_matches = [c for c in pool if ref_fac_norm and c["fac_norm"] == ref_fac_norm]
    if name_matches:
        if len(name_matches) > 1 and (ref_ward_norm or ref_prov_norm):
            wp_matches = [
                c for c in name_matches
                if (not ref_ward_norm or c["ward_norm"] == ref_ward_norm)
                and (not ref_prov_norm or c["prov_norm"] == ref_prov_norm)
            ]
            if wp_matches:
                return wp_matches[0], "EXACT_NAME_ADDR"
        return name_matches[0], "EXACT_NAME"

    # 3. Khớp mờ Fuzzy >= 0.7 (bỏ Fallback gán bừa dưới ngưỡng)
    best_cand, best_score = None, -1.0
    for c in pool:
        sc = _fuzzy_score(ref_fac_norm, c["fac_norm"])
        if sc > best_score:
            best_score = sc
            best_cand = c
    if best_cand and best_score >= 0.7:
        return best_cand, "FUZZY"

    return None, "UNMATCHED_NAME"


def _select_best_payment(rows: list[dict]) -> dict | None:
    if not rows:
        return None
    return max(
        rows,
        key=lambda row: (
            int(has_value(row.get(H_INVOICE_URL, ""))),
            int(has_value(row.get(H_QR_CODE_URL, ""))),
            str(row.get(H_PAYMENT_STATUS, "")).strip() == "Đã thanh toán",
            int(has_value(row.get(H_PAYMENT_NUMBER, ""))),
            str(row.get(H_PAYMENT_DATE, "") or ""),
            str(row.get(H_INVOICE_DATETIME, "") or ""),
        ),
    )


def execute_payment_mapping(candidates: list[dict]) -> dict | None:
    """Map 1-1 theo Order (99.98% Payment là duy nhất theo Order)."""
    if not candidates:
        return None
    valid = [c["data"] for c in candidates if (c["payment_signal_count"] or 0) > 0]
    return _select_best_payment(valid)


def build_orphan_audit(
    df_base: pd.DataFrame,
    df_contract: pd.DataFrame,
    df_ticket: pd.DataFrame,
    df_payment: pd.DataFrame,
) -> pd.DataFrame:
    """Liệt kê các Order có ở Contract, Ticket, Payment nhưng chưa có trong Order Facilities."""
    of_ords = set(df_base[H_ORDER].fillna("").astype(str).str.strip().str.upper()) - {""}
    rows = []

    def _collect(df: pd.DataFrame, ord_col: str, id_col: str, source_name: str, extra_cols: list[str]):
        sub = df.copy()
        sub["_ord"] = sub[ord_col].fillna("").astype(str).str.strip().str.upper()
        orphans = sub[(sub["_ord"] != "") & (~sub["_ord"].isin(of_ords))]
        for r in orphans.to_dict(orient="records"):
            info = " | ".join(f"{c}: {r.get(c, '')}" for c in extra_cols if r.get(c, ""))
            rows.append({"Source": source_name, "Order": r["_ord"], "Record_ID": r.get(id_col, ""), "Details": info})

    _collect(df_contract, H_ORDER_NAME, H_CONTRACT_NAME, "New Contracts", [H_FACILITY, H_STATUS])
    _collect(df_ticket, H_TICKET_ORDER_NAME, H_WO_PORTAL_ID, "All Ticket-Order", [H_TICKET_FAC_NAME, H_TICKET_STATUS, H_END_DATE])
    _collect(df_payment, H_PAY_ORDER, H_PAYMENT_NUMBER, "All payment status", [H_PAY_ACCOUNT, H_PAYMENT_STATUS])
    return pd.DataFrame(rows)


def merge_five_sources(
    df_base: pd.DataFrame,
    df_contract: pd.DataFrame,
    df_ticket: pd.DataFrame,
    df_report: pd.DataFrame,
    df_payment: pd.DataFrame,
) -> tuple[pd.DataFrame, dict]:
    """Hợp nhất 5 DataFrame nguồn thành DataFrame 68 cột (A:BP)."""
    t0 = time.perf_counter()
    validate_headers(df_base, EXPECTED_HEADERS["base"], "Order Facilities")
    validate_headers(df_contract, EXPECTED_HEADERS["contract"], "New Contracts")
    validate_headers(df_ticket, EXPECTED_HEADERS["ticket"], "All Ticket-Order")
    validate_headers(df_report, EXPECTED_HEADERS["report"], "Bao cao don hang")
    validate_headers(df_payment, EXPECTED_HEADERS["payment"], "All payment status")

    df_contract_s = preprocess_contracts(df_contract)
    df_ticket_s = preprocess_tickets(df_ticket)

    has_mst = H_MST in df_report.columns
    std_report_cols = [c for c in df_report.columns if c != H_MST] if has_mst else list(df_report.columns)

    all_headers = (
        list(df_base.columns)
        + [f"[Hđ] {c}" for c in df_contract_s.columns]
        + [f"[Tk] {c}" for c in df_ticket_s.columns]
        + [f"[Bc] {c}" for c in std_report_cols]
        + [f"[Tt] {c}" for c in df_payment.columns]
    )
    if has_mst:
        all_headers.append("[Bc] MST")

    lk_contract = build_lookup_table(df_contract_s, H_ORDER_NAME, H_FACILITY)
    lk_ticket = build_lookup_table(df_ticket_s, H_TICKET_ORDER_NAME, H_TICKET_FAC_NAME, H_TICKET_WARD, H_TICKET_PROVINCE)
    lk_report = build_lookup_table(df_report, H_BC_ORDER_NAME, H_BC_FAC_NAME, H_BC_WARD, H_BC_PROVINCE)
    lk_payment = build_lookup_table(df_payment, H_PAY_ORDER)

    empty_c = [np.nan] * len(df_contract_s.columns)
    empty_t = [np.nan] * len(df_ticket_s.columns)
    empty_r = [np.nan] * len(std_report_cols)
    empty_p = [np.nan] * len(df_payment.columns)

    stats = {
        "Facilities": len(df_base),
        "Contracts matched": 0,
        "Tickets matched": 0,
        "Reports matched": 0,
        "Payments matched": 0,
        "Unmatched": 0,
        "Match modes": {"CONTRACT": {}, "TICKET": {}, "REPORT": {}},
    }

    used_c_idx: set[int] = set()
    used_t_idx: set[int] = set()
    used_r_idx: set[int] = set()
    used_wo_ids: set[str] = set()

    base_cols = list(df_base.columns)
    contract_cols = list(df_contract_s.columns)
    ticket_cols = list(df_ticket_s.columns)
    payment_cols = list(df_payment.columns)
    pay_numeric_set = {H_SUB_TOTAL, H_VAT_AMOUNT, H_TOTAL_AMOUNT, H_PRODUCT_AMOUNT, H_PLAN_AMOUNT}

    rows_out = []
    for row in df_base.to_dict(orient="records"):
        o_val = str(row.get(H_ORDER, "")).strip().upper()
        f_code = str(row.get(H_FAC_CODE, "")).strip().upper()
        f_norm = normalize_text_clean(row.get(H_FAC_NAME, ""))
        w_norm = normalize_text_clean(row.get(H_WARD, ""))
        p_norm = normalize_text_clean(row.get(H_PROVINCE, ""))

        c_cand, c_mode = match_candidate(lk_contract.get(o_val, []), f_code, f_norm, w_norm, p_norm, "CONTRACT", used_c_idx)
        stats["Match modes"]["CONTRACT"][c_mode] = stats["Match modes"]["CONTRACT"].get(c_mode, 0) + 1
        if c_cand:
            used_c_idx.add(c_cand["row_idx"])
            c_data = c_cand["data"]
            r_c = [c_data.get(c, np.nan) for c in contract_cols]
            stats["Contracts matched"] += 1
        else:
            c_data, r_c = None, empty_c

        t_cand, t_mode = match_candidate(lk_ticket.get(o_val, []), f_code, f_norm, w_norm, p_norm, "TICKET", used_t_idx, used_wo_ids)
        stats["Match modes"]["TICKET"][t_mode] = stats["Match modes"]["TICKET"].get(t_mode, 0) + 1
        if t_cand:
            used_t_idx.add(t_cand["row_idx"])
            t_data = t_cand["data"]
            wo_id = str(t_data.get(H_WO_PORTAL_ID, "")).strip()
            if wo_id:
                used_wo_ids.add(wo_id)
            r_t = [t_data.get(c, np.nan) for c in ticket_cols]
            stats["Tickets matched"] += 1
        else:
            t_data, r_t = None, empty_t

        r_cand, r_mode = match_candidate(lk_report.get(o_val, []), f_code, f_norm, w_norm, p_norm, "REPORT", used_r_idx)
        stats["Match modes"]["REPORT"][r_mode] = stats["Match modes"]["REPORT"].get(r_mode, 0) + 1
        if r_cand:
            used_r_idx.add(r_cand["row_idx"])
            r_data = r_cand["data"]
            r_r = [r_data.get(c, np.nan) for c in std_report_cols]
            val_mst = r_data.get(H_MST, np.nan) if has_mst else np.nan
            stats["Reports matched"] += 1
        else:
            r_data, r_r, val_mst = None, empty_r, np.nan

        p_data = execute_payment_mapping(lk_payment.get(o_val, []))
        if p_data:
            r_p = [clean_numeric_val(p_data.get(c, np.nan)) if c in pay_numeric_set else p_data.get(c, np.nan) for c in payment_cols]
            stats["Payments matched"] += 1
        else:
            r_p = empty_p

        if not c_data and not t_data and not r_data and not p_data:
            stats["Unmatched"] += 1

        full_row = [row.get(c, np.nan) for c in base_cols] + r_c + r_t + r_r + r_p
        if has_mst:
            full_row.append(val_mst)
        rows_out.append(full_row)

    df_merged = pd.DataFrame(rows_out, columns=all_headers)
    logger.info(f"Hoàn tất Merge 68 cột ({len(df_merged):,} dòng) trong {time.perf_counter() - t0:.2f}s")
    return df_merged, stats
