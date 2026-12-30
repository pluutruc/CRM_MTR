"""Chạy trọn bộ pipeline ETL CRM_MTR trên máy cục bộ (không ghi lên Drive)."""

import logging
import sys
import time
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import OUTPUT_DIR, RAW_FILES, REF_FILES  # noqa: E402
from src.distributor import FLOW_CONFIGS, build_flow_mapping, load_mapping_from_excel, transform_for_flow  # noqa: E402
from src.kpi_calculator import compute_kpi_columns, load_reference_tables  # noqa: E402
from src.merge_engine import merge_five_sources  # noqa: E402
from src.qtkd_reconcile import reconcile_installation_with_qtkd  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def main() -> None:
    t_total = time.perf_counter()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Đọc 5 file nguồn thô cục bộ
    t0 = time.perf_counter()
    df_base = pd.read_csv(RAW_FILES["order_facilities"]["local_file"], dtype=str, keep_default_na=False)
    df_contract = pd.read_csv(RAW_FILES["new_contracts"]["local_file"], dtype=str, keep_default_na=False)
    df_ticket = pd.read_csv(RAW_FILES["all_tickets"]["local_file"], dtype=str, keep_default_na=False)
    df_report = pd.read_csv(RAW_FILES["bao_cao_don_hang"]["local_file"], dtype=str, keep_default_na=False)
    df_payment = pd.read_csv(RAW_FILES["all_payment_status"]["local_file"], dtype=str, keep_default_na=False)
    print(f"[LOAD] Đọc 5 file raw cục bộ trong {time.perf_counter() - t0:.2f}s")

    # 2. Bước 1: Merge 68 cột
    df_68, stats = merge_five_sources(df_base, df_contract, df_ticket, df_report, df_payment)
    print("[MERGE STATS]", stats)

    # 3. Bước 2: Tính 39 cột KPI (tổng 107 cột)
    refs = load_reference_tables(REF_FILES)
    df_107 = compute_kpi_columns(df_68, refs)

    # Chuẩn hóa định dạng ngày tháng & số trước khi lưu (nhất quán với Google Sheets)
    df_export = df_107.copy()
    for dcol in ["Ngày xuất hóa đơn", "Ngày lắp đặt"]:
        if dcol in df_export.columns:
            df_export[dcol] = pd.to_datetime(df_export[dcol], errors="coerce").dt.strftime("%d/%m/%Y").fillna("")

    # Xuất Master 107 cột cục bộ
    master_out = OUTPUT_DIR / "master_107_cols.csv"
    df_export.to_csv(master_out, index=False, encoding="utf-8-sig")
    print(f"[SAVE] Đã lưu Master 107 cột: {master_out} ({len(df_export):,} dòng x {df_export.shape[1]} cột)")

    # 4. Đối soát Đã Lắp Đặt chuẩn QTKD
    summary_df, diff_df = reconcile_installation_with_qtkd(df_ticket, df_107)
    summary_df.to_csv(OUTPUT_DIR / "qtkd_reconcile_summary.csv", index=False, encoding="utf-8-sig")
    diff_df.to_csv(OUTPUT_DIR / "qtkd_reconcile_diff.csv", index=False, encoding="utf-8-sig")
    print("\n=== BẢNG ĐỐI SOÁT ĐÃ LẮP ĐẶT (TOP 10 TỈNH/TP) ===")
    print(summary_df.head(10).to_string(index=False))
    print(f"Tổng QTKD Đã lắp: {summary_df['QTKD_Da_Lap'].sum():,} | CRM Tình trạng: {summary_df['CRM_Da_Lap_TinhTrang'].sum():,} | CRM Flag=1: {summary_df['CRM_Da_Lap_Flag1'].sum():,}")
    if not diff_df.empty:
        print("\nPhân bổ nguyên nhân chênh lệch:")
        print(diff_df["Nguyen_nhan"].value_counts().to_string())

    # 5. Bước 3: Chuẩn bị dữ liệu cho 4 luồng theo Colab_thamchieu
    ref_matrix = load_mapping_from_excel(REF_FILES["colab_thamchieu"])
    for flow in FLOW_CONFIGS:
        _, mapping = build_flow_mapping(ref_matrix, flow)
        df_flow = transform_for_flow(df_107, mapping)
        flow_out = OUTPUT_DIR / f"{flow['name']}.csv"
        df_flow.to_csv(flow_out, index=False, encoding="utf-8-sig")
        print(f"[FLOW] {flow['title']}: {len(df_flow):,} dòng x {len(mapping)} cột map -> {flow_out.name}")

    print(f"\n>>> HOÀN TẤT TOÀN BỘ PIPELINE CỤC BỘ TRONG {time.perf_counter() - t_total:.2f} GIÂY <<<")


if __name__ == "__main__":
    main()
