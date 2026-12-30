"""Tải dữ liệu từ Google Sheets về cục bộ (chỉ đọc) bằng gsheets CLI theo chunk."""

import csv
import json
import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import BASELINE_DIR, DRIVE_IDS, RAW_FILES, REF_DIR  # noqa: E402


def run_gsheets_read(spreadsheet_id: str, cell_range: str, retries: int = 4) -> list[list[str]]:
    cmd = ["gsheets", "readonly", "read", spreadsheet_id, cell_range, "--json"]
    for attempt in range(1, retries + 1):
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            data = json.loads(res.stdout)
            return data.get("values", data) if isinstance(data, dict) else data
        err = res.stderr.strip()
        if ("429" in err or "RATE_LIMIT" in err) and attempt < retries:
            wait = 10 * attempt
            print(f"  [Rate limit] chờ {wait}s rồi thử lại...")
            time.sleep(wait)
            continue
        raise RuntimeError(f"Lỗi đọc {spreadsheet_id} ({cell_range}): {err}")
    return []


def dump_sheet_to_csv(
    spreadsheet_id: str,
    tab_prefix: str,
    out_path: Path,
    col_end: str = "AZ",
    chunk_rows: int = 30000,
) -> int:
    if out_path.exists() and out_path.stat().st_size > 0:
        print(f"[SKIP] Đã có sẵn {out_path.name}")
        return -1

    out_path.parent.mkdir(parents=True, exist_ok=True)
    total_rows = 0
    start = 1
    mode = "w"

    print(f"[FETCH] {out_path.name} ({spreadsheet_id})...")
    while True:
        end = start + chunk_rows - 1
        rng = f"{tab_prefix}A{start}:{col_end}{end}"
        rows = run_gsheets_read(spreadsheet_id, rng)
        if not rows:
            break
        with open(out_path, mode, newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerows(rows)
        total_rows += len(rows)
        mode = "a"
        print(f"  + Đã đọc {total_rows} dòng ({rng})")
        if len(rows) < chunk_rows:
            break
        start = end + 1
        time.sleep(0.5)
    return total_rows


def export_xlsx_via_gsheets(spreadsheet_id: str, out_path: Path) -> None:
    if out_path.exists() and out_path.stat().st_size > 0:
        print(f"[SKIP] Đã có sẵn {out_path.name}")
        return
    out_path.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, 5):
        res = subprocess.run(
            ["gsheets", "readonly", "export", spreadsheet_id, str(out_path), "--format", "xlsx"],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            print(f"[OK] Exported {out_path.name}")
            return
        if "RATE_LIMIT" in res.stderr or "429" in res.stderr:
            wait = 15 * attempt
            print(f"  [Drive Rate Limit] chờ {wait}s cho {out_path.name}...")
            time.sleep(wait)
            continue
        raise RuntimeError(f"Lỗi export {out_path.name}: {res.stderr}")


def main() -> None:
    # 1. Tải 5 file tham chiếu + Colab_thamchieu (XLSX vì có nhiều sheet hoặc header đặc thù)
    ref_ids = {
        "NHAP TEN SALE.xlsx": "1hHUMIb40AFDjDKZJVnIYHMUOPg3mWvKqIRTYGnM1Hpk",
        "PC07.xlsx": "16CvQIRSygtcbH6hKOly2uCa9I-KhGyZRMCkJC2C6VQ4",
        "Phan bo sale-KV Da Nang.xlsx": "1PTuVbdl_t16lKJ-5FRgbHtc-q-WVy18T5Lk_TMBRU9E",
        "Quy ước.xlsx": "1iDcnGPecXFL7VK7oW18QcRo6Kee9uGSn0JGkwEZbbWU",
        "Ftel+ Đại lý.xlsx": "13Grw4dVsItk9BA5yLW5yVcaraplOcwfGZZrxhpzVjkg",
        "Colab_thamchieu.xlsx": DRIVE_IDS["colab_thamchieu"],
    }
    for fname, sid in ref_ids.items():
        export_xlsx_via_gsheets(sid, REF_DIR / fname)
        time.sleep(2)

    # 2. Tải 5 file nguồn thô (CSV qua Sheets API theo chunk để tránh giới hạn 10MB export)
    for key, info in RAW_FILES.items():
        dump_sheet_to_csv(info["sheet_id"], "", info["local_file"], col_end="AZ", chunk_rows=35000)

    # 3. Tải baseline new_source (107 cột A:DC) để đối soát
    dump_sheet_to_csv(
        DRIVE_IDS["new_source"],
        "'source_v1'!",
        BASELINE_DIR / "new_source_baseline.csv",
        col_end="DC",
        chunk_rows=25000,
    )


if __name__ == "__main__":
    main()
