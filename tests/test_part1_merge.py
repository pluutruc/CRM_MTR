"""Kiểm thử nghiệm thu Phần 1 (merge_engine.py) trên bộ dữ liệu mới nhất."""

import sys
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import OUTPUT_DIR, RAW_FILES  # noqa: E402
from src.merge_engine import build_orphan_audit, merge_five_sources  # noqa: E402


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    df_base = pd.read_csv(RAW_FILES["order_facilities"]["local_file"], dtype=str, keep_default_na=False)
    df_contract = pd.read_csv(RAW_FILES["new_contracts"]["local_file"], dtype=str, keep_default_na=False)
    df_ticket = pd.read_csv(RAW_FILES["all_tickets"]["local_file"], dtype=str, keep_default_na=False)
    df_report = pd.read_csv(RAW_FILES["bao_cao_don_hang"]["local_file"], dtype=str, keep_default_na=False)
    df_payment = pd.read_csv(RAW_FILES["all_payment_status"]["local_file"], dtype=str, keep_default_na=False)

    print(
        f"Raw counts -> OF: {len(df_base):,} | CT: {len(df_contract):,} | "
        f"TK: {len(df_ticket):,} | BC: {len(df_report):,} | TT: {len(df_payment):,}"
    )

    df_68, stats = merge_five_sources(df_base, df_contract, df_ticket, df_report, df_payment)
    print("\n=== THỐNG KÊ MERGE PHẦN 1 (TRÊN DỮ LIỆU MỚI) ===")
    for k, v in stats.items():
        print(f"  {k}: {v}")

    # Kiểm tra các tiêu chí nghiệm thu bắt buộc
    assert len(df_68) == len(df_base), f"Lệch số dòng: {len(df_68)} vs {len(df_base)}"
    assert df_68.shape[1] == 68, f"Lệch số cột: {df_68.shape[1]} vs 68"

    wo_series = df_68["[Tk] WorkOrder Portal ID"].fillna("").astype(str).str.strip()
    wo_non_empty = wo_series[wo_series != ""]
    dup_wo = int(wo_non_empty.duplicated().sum())
    print(f"\n[CHECK] Duplicate WorkOrder Portal ID: {dup_wo}")
    assert dup_wo == 0, f"Vẫn còn {dup_wo} WorkOrder Portal ID bị gán trùng!"

    cn_series = df_68["[Hđ] Contract: Contract Name"].fillna("").astype(str).str.strip()
    cn_non_empty = cn_series[cn_series != ""]
    dup_cn = int(cn_non_empty.duplicated().sum())
    print(f"[CHECK] Duplicate Contract Name: {dup_cn}")
    assert dup_cn == 0, f"Vẫn còn {dup_cn} Contract Name bị gán trùng!"

    # Xuất báo cáo kiểm kê dữ liệu mồ côi
    orphan_df = build_orphan_audit(df_base, df_contract, df_ticket, df_payment)
    orphan_path = OUTPUT_DIR / "orphan_audit.csv"
    orphan_df.to_csv(orphan_path, index=False, encoding="utf-8-sig")
    print(f"[AUDIT] Đã xuất {len(orphan_df):,} dòng mồ côi -> {orphan_path}")
    if not orphan_df.empty:
        print(orphan_df["Source"].value_counts().to_string())

    df_68.to_csv(OUTPUT_DIR / "part1_merged_68.csv", index=False, encoding="utf-8-sig")
    print("\n>>> PHẦN 1 ĐẠT 100% TIÊU CHÍ NGHIỆM THU! <<<")


if __name__ == "__main__":
    main()
