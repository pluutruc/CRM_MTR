"""Kiểm thử đối soát kết quả Pipeline mới (107 cột) với new_source_baseline.csv trên Drive."""

import sys
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import BASELINE_DIR, OUTPUT_DIR  # noqa: E402


def norm_cell(s: pd.Series) -> pd.Series:
    return (
        s.fillna("")
        .astype(str)
        .str.strip()
        .str.replace(r"\.0$", "", regex=True)
    )


def main() -> None:
    new_df = pd.read_csv(OUTPUT_DIR / "master_107_cols.csv", dtype=str, keep_default_na=False)
    base_df = pd.read_csv(BASELINE_DIR / "new_source_baseline.csv", dtype=str, keep_default_na=False)

    print(f"New shape: {new_df.shape} | Baseline shape: {base_df.shape}")
    assert len(new_df) == len(base_df), f"Lệch số dòng: {len(new_df)} vs {len(base_df)}"
    assert new_df.shape == base_df.shape, f"Lệch kích thước: {new_df.shape} vs {base_df.shape}"

    diff_summary = []
    for idx in range(new_df.shape[1]):
        col_n = new_df.columns[idx]
        col_b = base_df.columns[idx]
        s_new = norm_cell(new_df.iloc[:, idx])
        s_base = norm_cell(base_df.iloc[:, idx])
        eq = (s_new == s_base)
        n_diff = int((~eq).sum())
        if n_diff > 0:
            diff_summary.append((idx, col_n, col_b, n_diff, round(n_diff / len(new_df) * 100, 3)))

    print(f"\nTổng số cột khớp 100%: {new_df.shape[1] - len(diff_summary)}/{new_df.shape[1]}")
    if diff_summary:
        print("Các cột có khác biệt:")
        for idx, col_n, col_b, n, pct in diff_summary:
            label = col_n if col_n == col_b else f"{col_n} (base: {col_b})"
            print(f"  - Col {idx} [{label}]: khác {n:,} dòng ({pct}%)")


if __name__ == "__main__":
    main()
