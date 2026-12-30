"""Kiểm thử 4 Cổng Kiểm Duyệt Tự Động trên DataStore thật vừa tạo."""

import json
import sys
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import OUTPUT_DIR, RAW_FILES  # noqa: E402
from src.quality_gate import QualityGateError, run_quality_gates  # noqa: E402


def main() -> None:
    ds_dir = OUTPUT_DIR / "datastore_ver000"
    manifest = json.loads((ds_dir / "manifest.json").read_text(encoding="utf-8"))
    df_master = pd.read_csv(ds_dir / "crm_master.csv.gz", dtype=str, keep_default_na=False, compression="gzip")
    df_ticket = pd.read_csv(RAW_FILES["all_tickets"]["local_file"], dtype=str, keep_default_na=False)

    report = run_quality_gates(
        raw_counts=manifest["raw_counts"],
        prev_raw_counts=manifest["raw_counts"],
        df_master=df_master,
        df_ticket=df_ticket,
        merge_stats=manifest["merge_stats"],
    )
    print(report.summary_text())
    assert report.passed

    # Test kịch bản lỗi: số dòng sụt bất thường (còn 50%) -> phải chặn đứng!
    bad_counts = dict(manifest["raw_counts"])
    bad_counts["all_tickets"] = bad_counts["all_tickets"] // 2
    try:
        run_quality_gates(
            raw_counts=bad_counts,
            prev_raw_counts=manifest["raw_counts"],
            df_master=df_master,
            df_ticket=df_ticket,
            merge_stats=manifest["merge_stats"],
        )
        raise AssertionError("Phải chặn khi số dòng sụt 50%!")
    except QualityGateError as e:
        print("\n[CHẶN LỖI THÀNH CÔNG]", str(e).splitlines()[-1])

    print("\n>>> TẤT CẢ 4 CỔNG KIỂM DUYỆT HOẠT ĐỘNG CHÍNH XÁC! <<<")


if __name__ == "__main__":
    main()
