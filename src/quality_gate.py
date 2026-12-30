"""Module 4 Cổng Kiểm Duyệt Tự Động (Data Quality Gate) trước khi xuất DataStore/Báo cáo."""

from dataclasses import dataclass
import pandas as pd


class QualityGateError(RuntimeError):
    """Lỗi khi dữ liệu không đạt chuẩn kiểm duyệt (ngăn ghi đè dữ liệu tốt)."""


@dataclass
class GateReport:
    passed: bool
    checks: list[dict]

    def summary_text(self) -> str:
        lines = ["=== KẾT QUẢ 4 CỔNG KIỂM DUYỆT CHẤT LƯỢNG ==="]
        for c in self.checks:
            icon = "PASS" if c["ok"] else "FAIL"
            lines.append(f"  [{icon}] {c['gate']}: {c['detail']}")
        return "\n".join(lines)


def run_quality_gates(
    raw_counts: dict[str, int],
    prev_raw_counts: dict[str, int] | None,
    df_master: pd.DataFrame,
    df_ticket: pd.DataFrame,
    merge_stats: dict,
    min_retention_ratio: float = 0.85,
) -> GateReport:
    """Chạy đủ 4 cổng kiểm duyệt; ném QualityGateError nếu có bất kỳ cổng nào FAIL."""
    checks: list[dict] = []

    # Cổng 1: Input Guard (chống upload thiếu / sụt giảm bất thường so với phiên trước)
    input_ok = all(v > 0 for v in raw_counts.values())
    drop_msgs = []
    if prev_raw_counts:
        for k, cur_n in raw_counts.items():
            prev_n = prev_raw_counts.get(k, 0)
            if prev_n > 0 and cur_n < prev_n * min_retention_ratio:
                input_ok = False
                drop_msgs.append(f"{k}: {cur_n:,} < {int(prev_n * min_retention_ratio):,} (cũ {prev_n:,})")
    checks.append({
        "gate": "1. Input Guard",
        "ok": input_ok,
        "detail": "Đủ 5 nguồn, số dòng ổn định" if input_ok else f"CẢNH BÁO sụt dòng bất thường: {', '.join(drop_msgs)}",
    })

    # Cổng 2: Join Integrity Guard (0 trùng lặp khóa)
    wo = df_master["[Tk] WorkOrder Portal ID"].fillna("").astype(str).str.strip()
    dup_wo = int(wo[wo != ""].duplicated().sum())
    cn = df_master["[Hđ] Contract: Contract Name"].fillna("").astype(str).str.strip()
    dup_cn = int(cn[cn != ""].duplicated().sum())
    bc_matched = merge_stats.get("Reports matched", 0)
    bc_total = raw_counts.get("bao_cao_don_hang", 1)
    bc_ratio = bc_matched / bc_total if bc_total > 0 else 0.0
    join_ok = (dup_wo == 0) and (dup_cn == 0) and (bc_ratio >= 0.99)
    checks.append({
        "gate": "2. Join Integrity Guard",
        "ok": join_ok,
        "detail": f"Dup WO={dup_wo}, Dup Contract={dup_cn}, Khớp Báo cáo={bc_ratio*100:.2f}%",
    })

    # Cổng 3: QTKD Reconciliation Guard (đối chiếu tổng Ticket đã lắp)
    t_ord = df_ticket["Order: Order Name"].fillna("").astype(str).str.strip().str.upper()
    t_end = df_ticket["End Date"].fillna("").astype(str).str.strip()
    of_ords = set(df_master["Order"].fillna("").astype(str).str.strip().str.upper()) - {""}
    tk_installed_in_of = int(((t_end != "") & t_ord.isin(of_ords)).sum())
    master_tk_installed = int(pd.to_numeric(df_master["SL_Ticket_Da_Lap"], errors="coerce").fillna(0).sum())
    qtkd_diff = abs(tk_installed_in_of - master_tk_installed)
    qtkd_ok = qtkd_diff == 0
    checks.append({
        "gate": "3. QTKD Guard",
        "ok": qtkd_ok,
        "detail": f"Ticket đã lắp (có trong OF)={tk_installed_in_of:,} | Tổng SL_Ticket_Da_Lap={master_tk_installed:,} | Lệch={qtkd_diff}",
    })

    # Cổng 4: Output Completeness Guard (không mất/nhân bản dòng bảng gốc)
    of_rows = raw_counts.get("order_facilities", 0)
    out_ok = len(df_master) == of_rows and df_master.shape[1] >= 107
    checks.append({
        "gate": "4. Output Guard",
        "ok": out_ok,
        "detail": f"Số dòng đầu ra={len(df_master):,} (bảng gốc={of_rows:,}), số cột={df_master.shape[1]}",
    })

    report = GateReport(passed=all(c["ok"] for c in checks), checks=checks)
    if not report.passed:
        raise QualityGateError(
            report.summary_text() + "\n[DỪNG AN TOÀN] Dữ liệu không đạt chuẩn, hệ thống KHÔNG ghi đè bản cũ!"
        )
    return report
