"""Module Tầng 1: Đóng gói dữ liệu chuẩn 107 cột vào 1 Folder DataStore (hỗ trợ tự động chia shard)."""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import OUTPUT_DIR, RAW_FILES, REF_FILES  # noqa: E402
from src.input_loader import load_and_merge_source_files  # noqa: E402
from src.kpi_calculator import compute_kpi_columns, load_reference_tables  # noqa: E402
from src.merge_engine import build_orphan_audit, merge_five_sources  # noqa: E402
from src.quality_gate import run_quality_gates  # noqa: E402
from src.utils import normalize_text_clean  # noqa: E402

DATASTORE_DIR = OUTPUT_DIR / "datastore_ver000"
MAX_ROWS_PER_SHARD = 250_000  # Tự động chia nhiều file trong cùng folder nếu dữ liệu lớn hơn ngưỡng


def _attach_ticket_counts(df_107: pd.DataFrame, df_ticket: pd.DataFrame) -> pd.DataFrame:
    """Phân bổ chính xác SL_Ticket_Tong & SL_Ticket_Da_Lap để SUM khớp 100% bảng Ticket (không nhân đôi khi trùng tên cơ sở)."""
    t = df_ticket.copy()
    t["_ord"] = t["Order: Order Name"].fillna("").astype(str).str.strip().str.upper()
    t["_fac"] = t["Facility: Facility Name"].map(normalize_text_clean)
    t["_wo"] = t["WorkOrder Portal ID"].fillna("").astype(str).str.strip()
    t["_inst"] = t["End Date"].fillna("").astype(str).str.strip().ne("").astype(int)

    out = df_107.copy()
    out["_ord"] = out["Order"].fillna("").astype(str).str.strip().str.upper()
    out["_fac"] = out["Facility: Facility Name"].map(normalize_text_clean)
    matched_wos = set(out["[Tk] WorkOrder Portal ID"].fillna("").astype(str).str.strip()) - {""}

    # 1. Mỗi dòng đã ghép được Ticket 1-1 nhận 1 (và 1 nếu đã lắp)
    has_tk = out["[Tk] WorkOrder Portal ID"].fillna("").astype(str).str.strip().ne("").astype(int)
    has_inst = out["[Tk] End Date"].fillna("").astype(str).str.strip().ne("").astype(int)

    # 2. Phần Ticket chưa được ghép (do 1 cơ sở có >=2 Ticket hoặc lệch tên cùng Order) cộng vào dòng đại diện đầu tiên
    unmatched_t = t[~t["_wo"].isin(matched_wos)]
    extra_by_pair = (
        unmatched_t.groupby(["_ord", "_fac"], as_index=False)
        .agg(_extra_tong=("_ord", "count"), _extra_inst=("_inst", "sum"))
    )

    out["_is_first_pair"] = (~out.duplicated(subset=["_ord", "_fac"], keep="first")).astype(int)
    out = out.merge(extra_by_pair, on=["_ord", "_fac"], how="left")
    out["SL_Ticket_Tong"] = has_tk + out["_extra_tong"].fillna(0).astype(int) * out["_is_first_pair"]
    out["SL_Ticket_Da_Lap"] = has_inst + out["_extra_inst"].fillna(0).astype(int) * out["_is_first_pair"]

    # Trường hợp Ticket có Order trong OF nhưng khác tên cơ sở (UNMATCHED_NAME): cộng vào dòng đầu của Order
    assigned_extra_ords_t = set(zip(unmatched_t["_ord"], unmatched_t["_fac"]))
    of_pairs = set(zip(out["_ord"], out["_fac"]))
    orphan_name_mask = unmatched_t.apply(lambda r: (r["_ord"], r["_fac"]) not in of_pairs, axis=1)
    if orphan_name_mask.any():
        extra_by_ord = (
            unmatched_t[orphan_name_mask]
            .groupby("_ord", as_index=False)
            .agg(_ord_tong=("_ord", "count"), _ord_inst=("_inst", "sum"))
        )
        out["_is_first_ord"] = (~out.duplicated(subset=["_ord"], keep="first")).astype(int)
        out = out.merge(extra_by_ord, on="_ord", how="left")
        out["SL_Ticket_Tong"] += out["_ord_tong"].fillna(0).astype(int) * out["_is_first_ord"]
        out["SL_Ticket_Da_Lap"] += out["_ord_inst"].fillna(0).astype(int) * out["_is_first_ord"]
        out.drop(columns=["_is_first_ord", "_ord_tong", "_ord_inst"], inplace=True)

    return out.drop(columns=["_ord", "_fac", "_is_first_pair", "_extra_tong", "_extra_inst"])


def write_sharded_csv_gz(df: pd.DataFrame, out_dir: Path, prefix: str, max_rows: int) -> list[dict]:
    """Ghi DataFrame thành 1 file (hoặc nhiều shard nếu vượt ngưỡng) dạng .csv.gz."""
    files_meta = []
    if len(df) <= max_rows:
        fname = f"{prefix}.csv.gz"
        fpath = out_dir / fname
        df.to_csv(fpath, index=False, encoding="utf-8-sig", compression="gzip")
        files_meta.append({"file": fname, "rows": len(df), "size_bytes": fpath.stat().st_size})
    else:
        for part_idx, start in enumerate(range(0, len(df), max_rows), start=1):
            chunk = df.iloc[start : start + max_rows]
            fname = f"{prefix}_part{part_idx:02d}.csv.gz"
            fpath = out_dir / fname
            chunk.to_csv(fpath, index=False, encoding="utf-8-sig", compression="gzip")
            files_meta.append({"file": fname, "rows": len(chunk), "size_bytes": fpath.stat().st_size})
    return files_meta


def build_local_datastore() -> dict:
    t0 = time.perf_counter()
    DATASTORE_DIR.mkdir(parents=True, exist_ok=True)
    prev_manifest_path = DATASTORE_DIR / "manifest.json"
    prev_raw_counts = None
    if prev_manifest_path.exists():
        prev_raw_counts = json.loads(prev_manifest_path.read_text(encoding="utf-8")).get("raw_counts")

    df_base, _ = load_and_merge_source_files([RAW_FILES["order_facilities"]["local_file"]], "order_facilities")
    df_contract, _ = load_and_merge_source_files([RAW_FILES["new_contracts"]["local_file"]], "new_contracts")
    df_ticket, _ = load_and_merge_source_files([RAW_FILES["all_tickets"]["local_file"]], "all_tickets")
    df_report, _ = load_and_merge_source_files([RAW_FILES["bao_cao_don_hang"]["local_file"]], "bao_cao_don_hang")
    df_payment, _ = load_and_merge_source_files([RAW_FILES["all_payment_status"]["local_file"]], "all_payment_status")

    df_68, stats = merge_five_sources(df_base, df_contract, df_ticket, df_report, df_payment)
    refs = load_reference_tables(REF_FILES)
    df_107 = compute_kpi_columns(df_68, refs)
    df_master = _attach_ticket_counts(df_107, df_ticket)

    raw_counts = {
        "order_facilities": len(df_base),
        "new_contracts": len(df_contract),
        "all_tickets": len(df_ticket),
        "bao_cao_don_hang": len(df_report),
        "all_payment_status": len(df_payment),
    }
    gate_report = run_quality_gates(raw_counts, prev_raw_counts, df_master, df_ticket, stats)
    print(gate_report.summary_text())

    for old_f in DATASTORE_DIR.glob("*"):
        if old_f.is_file():
            old_f.unlink()

    for dcol in ["Ngày xuất hóa đơn", "Ngày lắp đặt"]:
        if dcol in df_master.columns:
            df_master[dcol] = pd.to_datetime(df_master[dcol], errors="coerce").dt.strftime("%d/%m/%Y").fillna("")

    master_shards = write_sharded_csv_gz(df_master, DATASTORE_DIR, "crm_master", MAX_ROWS_PER_SHARD)
    ticket_shards = write_sharded_csv_gz(df_ticket, DATASTORE_DIR, "tickets_qtkd_base", MAX_ROWS_PER_SHARD)

    orphan_df = build_orphan_audit(df_base, df_contract, df_ticket, df_payment)
    orphan_path = DATASTORE_DIR / "orphan_audit.csv"
    orphan_df.to_csv(orphan_path, index=False, encoding="utf-8-sig")

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_duration_sec": round(time.perf_counter() - t0, 2),
        "raw_counts": {
            "order_facilities": len(df_base),
            "new_contracts": len(df_contract),
            "all_tickets": len(df_ticket),
            "bao_cao_don_hang": len(df_report),
            "all_payment_status": len(df_payment),
        },
        "master_rows": len(df_master),
        "master_cols": df_master.shape[1],
        "max_rows_per_shard": MAX_ROWS_PER_SHARD,
        "master_files": master_shards,
        "ticket_base_files": ticket_shards,
        "orphan_rows": len(orphan_df),
        "merge_stats": stats,
    }
    manifest_path = DATASTORE_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


if __name__ == "__main__":
    build_local_datastore()
