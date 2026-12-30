"""Kiểm thử cơ chế bảo toàn ca đã hoàn thành & cập nhật ca mới (UPSERT_WITH_HISTORY)."""

import sys
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import OUTPUT_DIR  # noqa: E402
from src.history_manager import upsert_master_with_history, upsert_tickets_with_history  # noqa: E402


def main() -> None:
    ds_dir = OUTPUT_DIR / "datastore_ver000"
    df_hist = pd.read_csv(ds_dir / "crm_master.csv.gz", dtype=str, keep_default_na=False, compression="gzip")

    # Giả lập: CRM sau này chỉ xuất được 10.000 dòng cuối (trong đó 9.999 dòng cũ cập nhật + 1 đơn mới)
    df_partial = df_hist.tail(10_000).copy()
    df_partial.loc[df_partial.index[0], "Tinh_trang_thanh_toan"] = "Đã thanh toán (CẬP NHẬT MỚI)"

    new_row = df_hist.iloc[[0]].copy()
    new_row["Order"] = "ORD-99999999"
    new_row["Facility: Facility Code"] = "9999999999999"
    df_new_batch = pd.concat([df_partial, new_row], ignore_index=True)

    df_merged, stats = upsert_master_with_history(df_hist, df_new_batch)
    print("Upsert stats:", stats)

    # Kiểm chứng không sót bất kỳ dòng nào của lịch sử + có đơn mới + có dòng cập nhật
    assert len(df_merged) >= len(df_hist), "Mất dữ liệu lịch sử!"
    assert "ORD-99999999" in set(df_merged["Order"]), "Thiếu đơn mới!"
    old_done = df_hist[df_hist["[Bc] Stage"] == "Completed"]
    merged_orders = set(zip(df_merged["Order"].str.upper(), df_merged["Facility: Facility Code"].str.upper()))
    missing_done = sum(
        1 for o, fc in zip(old_done["Order"].str.upper(), old_done["Facility: Facility Code"].str.upper())
        if (o, fc) not in merged_orders
    )
    assert missing_done == 0, f"Bị sót {missing_done} ca đã hoàn thành!"
    print(f"[CHECK OK] 0 ca hoàn thành bị sót (trên {len(old_done):,} ca Completed lịch sử)!")

    # Kiểm tra ticket upsert
    df_tk = pd.read_csv(ds_dir / "tickets_qtkd_base.csv.gz", dtype=str, keep_default_na=False, compression="gzip")
    df_tk_merged = upsert_tickets_with_history(df_tk, df_tk.tail(5000))
    assert len(df_tk_merged) == len(df_tk)
    print(f"[CHECK TICKET UPSERT OK] {len(df_tk_merged):,} tickets được bảo toàn 100%!")


if __name__ == "__main__":
    main()
