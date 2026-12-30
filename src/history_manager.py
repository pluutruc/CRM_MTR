"""Module quản lý sao lưu lịch sử (History Snapshot) & gộp nối dữ liệu (Upsert)."""

from datetime import datetime, timezone
from pathlib import Path
import shutil
import pandas as pd


def archive_local_snapshot(ds_dir: Path, keep_last: int = 30) -> Path | None:
    """Sao lưu bản DataStore hiện có vào ds_dir/History/YYYY-MM-DD_HHMMSS trước khi ghi đè."""
    manifest = ds_dir / "manifest.json"
    if not manifest.exists():
        return None
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S")
    hist_root = ds_dir / "History"
    snap_dir = hist_root / stamp
    snap_dir.mkdir(parents=True, exist_ok=True)
    for f in ds_dir.iterdir():
        if f.is_file():
            shutil.copy2(f, snap_dir / f.name)

    # Dọn bớt bản cũ nếu vượt keep_last
    snaps = sorted([d for d in hist_root.iterdir() if d.is_dir()])
    for old_d in snaps[:-keep_last]:
        shutil.rmtree(old_d, ignore_errors=True)
    return snap_dir


def upsert_master_with_history(df_prev: pd.DataFrame, df_new: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """
    Gộp bản mới (df_new) vào bản lịch sử đã xử lý (df_prev) theo khóa (Order, Facility Code):
    - Đơn có trong df_new -> cập nhật bằng bản mới nhất.
    - Đơn cũ (đã hoàn thành) không còn trong df_new -> giữ nguyên vẹn từ df_prev.
    """
    if df_prev.empty:
        return df_new.copy(), {"kept_from_history": 0, "updated": 0, "inserted": len(df_new), "total": len(df_new)}

    def _add_key(df: pd.DataFrame) -> pd.DataFrame:
        out = df.copy()
        out["_k_ord"] = out["Order"].fillna("").astype(str).str.strip().str.upper()
        out["_k_fc"] = out["Facility: Facility Code"].fillna("").astype(str).str.strip().str.upper()
        return out

    p = _add_key(df_prev)
    n = _add_key(df_new)

    new_keys = set(zip(n["_k_ord"], n["_k_fc"]))
    prev_keys = set(zip(p["_k_ord"], p["_k_fc"]))

    in_new_mask = p.apply(lambda r: (r["_k_ord"], r["_k_fc"]) in new_keys, axis=1)
    kept_prev = p[~in_new_mask]

    updated_cnt = len(new_keys & prev_keys)
    inserted_cnt = len(new_keys - prev_keys)
    kept_cnt = len(kept_prev)

    merged = pd.concat([kept_prev, n], ignore_index=True).drop(columns=["_k_ord", "_k_fc"])
    stats = {
        "kept_from_history": kept_cnt,
        "updated": updated_cnt,
        "inserted": inserted_cnt,
        "total": len(merged),
    }
    return merged, stats


def upsert_tickets_with_history(df_tk_prev: pd.DataFrame, df_tk_new: pd.DataFrame) -> pd.DataFrame:
    """Gộp lịch sử bảng All Ticket-Order theo WorkOrder Portal ID."""
    if df_tk_prev.empty:
        return df_tk_new.copy()
    new_wos = set(df_tk_new["WorkOrder Portal ID"].fillna("").astype(str).str.strip()) - {""}
    keep_mask = ~df_tk_prev["WorkOrder Portal ID"].fillna("").astype(str).str.strip().isin(new_wos)
    return pd.concat([df_tk_prev[keep_mask], df_tk_new], ignore_index=True)
