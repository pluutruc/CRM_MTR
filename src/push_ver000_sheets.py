"""Đẩy 4 file CSV đích (105k dòng) lên Google Sheets _ver000 theo chunk 5.000 dòng qua gsheets CLI."""

import csv
import json
import re
import subprocess
import sys
import time
from pathlib import Path

MTR_FOLDER = "12R7_k_h9JGex1B17We7gtQ3pQhMwr2Nz"
DATA_DIR = Path("/home/phuonglt/Desktop/CRM_MTR/data/output")
CHUNK_SIZE = 5000

TARGETS = [
    (
        "KV MIỀN TRUNG_THEO DÕI TÌNH TRẠNG HĐ-LẮP ĐẶT-THANH TOÁN_ver000",
        DATA_DIR / "flow_2_canh_bao_qua_han.csv",
        "1sXXjUufRgT7nWjkyOey5fNK7EM_SB_3rBPEtnJLMQJo",
    ),
    (
        "DU LIEU NGUON-KV MIEN TRUNG_ver000",
        DATA_DIR / "flow_1_dln_mien_trung.csv",
        None,
    ),
    (
        "THEO DÕI HIỆU SUẤT LEADER-DLN-KV MIEN TRUNG_ver000",
        DATA_DIR / "flow_3_hieu_suat_leader.csv",
        None,
    ),
    (
        "BÁO CÁO PC07-TRAM-KV MIEN TRUNG_ver000",
        DATA_DIR / "flow_4_bao_cao_pc07.csv",
        None,
    ),
]


def run_cmd(cmd: list[str], retries: int = 5, delay: int = 10) -> str:
    for attempt in range(1, retries + 1):
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            return res.stdout.strip()
        err = res.stderr.strip()
        if any(k in err for k in ("429", "500", "502", "503", "RATE_LIMIT")) and attempt < retries:
            wait = min(60, delay * attempt)
            print(f"  [Retry {attempt}/{retries}] {err[:120]} -> chờ {wait}s...")
            time.sleep(wait)
            continue
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{err}")
    return ""


def ensure_spreadsheet(title: str, existing_id: str | None) -> str:
    if existing_id:
        print(f"[USE] {title} ({existing_id})")
        return existing_id
    out = run_cmd(["gsheets", "mutate", "create", "--title", title])
    m = re.search(r"\(ID:\s*([^)]+)\)", out)
    if not m:
        raise RuntimeError(f"Không lấy được ID từ: {out}")
    sid = m.group(1).strip()
    print(f"[CREATED] {title} ({sid})")
    run_cmd(["gsheets", "mutate", "rename-sheet", sid, "--sheet-id", "0", "--title", "DỮ LIỆU NGUỒN"])
    return sid


def resize_sheet(sid: str, row_count: int, col_count: int) -> None:
    req = {
        "requests": [
            {
                "updateSheetProperties": {
                    "properties": {
                        "sheetId": 0,
                        "gridProperties": {"rowCount": row_count, "columnCount": col_count},
                    },
                    "fields": "gridProperties(rowCount,columnCount)",
                }
            }
        ]
    }
    tmp_raw = Path("/tmp/gsheets_resize.json")
    tmp_raw.write_text(json.dumps(req), encoding="utf-8")
    run_cmd(["gsheets", "mutate", "raw-batch", sid, "-f", str(tmp_raw)])


def upload_csv_chunked(sid: str, csv_path: Path) -> None:
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))

    total = len(rows)
    ncols = len(rows[0]) if rows else 1
    resize_sheet(sid, total + 100, max(ncols, 26))
    print(f"  Đang ghi {total:,} dòng x {ncols} cột từ {csv_path.name} (chunk={CHUNK_SIZE})...")
    tmp_json = Path("/tmp/gsheets_chunk.json")

    for start in range(0, total, CHUNK_SIZE):
        chunk = rows[start : start + CHUNK_SIZE]
        row_num = start + 1
        ops = [{"op": "write", "range": f"'DỮ LIỆU NGUỒN'!A{row_num}", "data": chunk}]
        tmp_json.write_text(json.dumps(ops, ensure_ascii=False), encoding="utf-8")
        run_cmd(["gsheets", "mutate", "batch", sid, "-f", str(tmp_json)])
        print(f"    + Đã ghi dòng {row_num:,} - {row_num + len(chunk) - 1:,}")
        time.sleep(0.5)


def main() -> None:
    created_ids = []
    for title, csv_path, existing_id in TARGETS:
        t0 = time.perf_counter()
        sid = ensure_spreadsheet(title, existing_id)
        upload_csv_chunked(sid, csv_path)
        created_ids.append((sid, title))
        print(f"  ✓ Xong {title} trong {time.perf_counter() - t0:.1f}s")

    print("\nChờ 35s trước khi chuyển 4 file vào MTR_ver000...")
    time.sleep(35)
    for sid, title in created_ids:
        run_cmd(["gdrive", "mutate", "mv", sid, MTR_FOLDER], retries=5, delay=20)
        print(f"  Moved: {title} ({sid})")
        time.sleep(10)


if __name__ == "__main__":
    main()
