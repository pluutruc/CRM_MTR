"""Entrypoint chạy tự động trên Cloud (GitHub Actions) bằng Google Service Account."""

import io
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

import gspread
import pandas as pd
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from src.daily_diff import diff_master_tables  # noqa: E402
from src.history_manager import upsert_master_with_history, upsert_tickets_with_history  # noqa: E402
from src.input_loader import AdminInputError, SOURCE_SPECS, load_and_merge_source_files  # noqa: E402
from src.kpi_calculator import compute_kpi_columns, load_reference_tables  # noqa: E402
from src.layer2_distributor import DLN_MTR_51_COLS, select_columns_by_name  # noqa: E402
from src.merge_engine import build_orphan_audit, merge_five_sources  # noqa: E402
from src.quality_gate import run_quality_gates  # noqa: E402
from src.utils import normalize_text_clean, normalize_text_lower  # noqa: E402

# Cấu hình ID (Môi trường TEST MTR_ver000)
INPUT_FOLDER_ID = os.getenv("INPUT_FOLDER_ID", "1lj4PpaO0ARiGiWJM60f1ce9dMEMaN1QY")
REF_FOLDER_ID = os.getenv("REF_FOLDER_ID", "1KMM7XevpzhnjGMJ_xy8pVKsenYpO3Dqe")
DATASTORE_FOLDER_ID = os.getenv("DATASTORE_FOLDER_ID", "1rq46rT5LWWPKKOJ-fi2zvgK4PPQWpTzd")
SCOPE_CONFIG_SHEET_ID = os.getenv("SCOPE_CONFIG_SHEET_ID", "1KZPIetFWrKPiQTEprH6yq_QMJK3HArPbFRim44__a04")
DEST_SHEET_ID = os.getenv("DEST_SHEET_ID", "1jPu0dH9mm7Xrd_3f6_zslQNgvPHNyuxgTv8nwarZ580")
DIFF_SHEET_ID = os.getenv("DIFF_SHEET_ID", "13HoSlOvSwm3YN5ZJsP4GJ7kYrKhNXGUJg2bEB-myOo0")
UPDATE_MODE = os.getenv("UPDATE_MODE", "FULL_REPLACE")

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/spreadsheets",
]


def get_google_clients():
    sa_raw = os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
    if not sa_raw:
        raise RuntimeError("Thiếu biến môi trường GOOGLE_SERVICE_ACCOUNT_JSON.")
    sa_info = json.loads(sa_raw)
    creds = service_account.Credentials.from_service_account_info(sa_info, scopes=SCOPES)
    gc = gspread.authorize(creds)
    drive_srv = build("drive", "v3", credentials=creds)
    return gc, drive_srv


def list_folder_files(drive_srv, folder_id: str) -> list[dict]:
    items, token = [], None
    while True:
        resp = drive_srv.files().list(
            q=f"'{folder_id}' in parents and trashed = false",
            fields="nextPageToken, files(id, name, mimeType, modifiedTime)",
            pageSize=1000,
            pageToken=token,
        ).execute()
        items.extend(resp.get("files", []))
        token = resp.get("nextPageToken")
        if not token:
            break
    return items


def download_drive_file(drive_srv, item: dict, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    mime = item.get("mimeType", "")
    name = item["name"]
    if mime == "application/vnd.google-apps.spreadsheet":
        req = drive_srv.files().export_media(
            fileId=item["id"],
            mimeType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        if not name.lower().endswith(".xlsx"):
            name += ".xlsx"
    else:
        req = drive_srv.files().get_media(fileId=item["id"])
    fh = io.BytesIO()
    dl = MediaIoBaseDownload(fh, req)
    done = False
    while not done:
        _, done = dl.next_chunk()
    fpath = out_dir / name
    fpath.write_bytes(fh.getvalue())
    return fpath


def load_source(gc, drive_srv, items: list[dict], source_key: str) -> pd.DataFrame:
    spec = SOURCE_SPECS[source_key]
    kw = spec["keyword"].lower()
    matched = [f for f in items if kw in f["name"].lower()]
    if not matched:
        raise AdminInputError(f"[THIẾU FILE] Không tìm thấy file '{spec['keyword']}' trong thư mục đầu vào.")
    frames = []
    for item in sorted(matched, key=lambda x: x["name"]):
        if item.get("mimeType") == "application/vnd.google-apps.spreadsheet":
            vals = gc.open_by_key(item["id"]).sheet1.get_all_values()
            df = pd.DataFrame(vals[1:], columns=[str(c).strip() for c in vals[0]]) if vals else pd.DataFrame()
            missing = [h for h in spec["expected"] if h not in df.columns]
            if missing:
                raise AdminInputError(f"[THIẾU CỘT] File '{item['name']}' thiếu cột: {missing}")
            frames.append(df)
        else:
            p = download_drive_file(drive_srv, item, Path("/tmp/cloud_inputs"))
            df_one, _ = load_and_merge_source_files([p], source_key)
            frames.append(df_one)
    combined = pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]
    if spec["dedup_keys"] and len(frames) > 1:
        k0 = spec["dedup_keys"][0]
        m_ok = combined[k0].astype(str).str.strip() != ""
        combined = pd.concat([
            combined[m_ok].drop_duplicates(subset=spec["dedup_keys"], keep="last"),
            combined[~m_ok],
        ], ignore_index=True)
    return combined


def upload_or_update(drive_srv, folder_id: str, filename: str, local_path: Path, mimetype: str) -> None:
    media = MediaFileUpload(str(local_path), mimetype=mimetype, resumable=True)
    for f in list_folder_files(drive_srv, folder_id):
        if f["name"] == filename:
            drive_srv.files().update(fileId=f["id"], media_body=media).execute()
            return
    drive_srv.files().create(body={"name": filename, "parents": [folder_id]}, media_body=media, fields="id").execute()


def main() -> None:
    t0 = time.perf_counter()
    gc, drive_srv = get_google_clients()

    in_items = list_folder_files(drive_srv, INPUT_FOLDER_ID)
    df_base = load_source(gc, drive_srv, in_items, "order_facilities")
    df_ct = load_source(gc, drive_srv, in_items, "new_contracts")
    df_tk = load_source(gc, drive_srv, in_items, "all_tickets")
    df_bc = load_source(gc, drive_srv, in_items, "bao_cao_don_hang")
    df_tt = load_source(gc, drive_srv, in_items, "all_payment_status")

    # Tải 5 file tham chiếu
    ref_map = {"nhap_ten_sale": "NHAP TEN SALE", "pc07": "PC07", "danang": "Phan bo sale-KV Da Nang", "quyuoc": "Quy ước", "ftel": "Ftel+ Đại lý"}
    norm_fn = lambda s: re.sub(r"\.xlsx$", "", unicodedata.normalize("NFC", str(s)).strip(), flags=re.IGNORECASE).strip()
    wanted = {norm_fn(v): k for k, v in ref_map.items()}
    ref_paths = {}
    for item in list_folder_files(drive_srv, REF_FOLDER_ID):
        k = wanted.get(norm_fn(item["name"]))
        if k:
            ref_paths[k] = download_drive_file(drive_srv, item, Path("/tmp/cloud_refs"))

    df_68, stats = merge_five_sources(df_base, df_ct, df_tk, df_bc, df_tt)
    df_107 = compute_kpi_columns(df_68, load_reference_tables(ref_paths))

    # Gắn số đếm Ticket chuẩn QTKD
    from src.datastore_writer import _attach_ticket_counts
    df_master = _attach_ticket_counts(df_107, df_tk)

    raw_counts = {
        "order_facilities": len(df_base), "new_contracts": len(df_ct),
        "all_tickets": len(df_tk), "bao_cao_don_hang": len(df_bc), "all_payment_status": len(df_tt),
    }

    ds_items = list_folder_files(drive_srv, DATASTORE_FOLDER_ID)
    prev_dir = Path("/tmp/cloud_prev")
    prev_counts, df_prev_m = None, None
    for f in ds_items:
        if f["name"] == "manifest.json":
            prev_counts = json.loads(download_drive_file(drive_srv, f, prev_dir).read_text(encoding="utf-8")).get("raw_counts")
        elif f["name"] == "crm_master.csv.gz":
            df_prev_m = pd.read_csv(download_drive_file(drive_srv, f, prev_dir), dtype=str, keep_default_na=False, compression="gzip")

    if UPDATE_MODE == "UPSERT_WITH_HISTORY" and df_prev_m is not None:
        df_master, _ = upsert_master_with_history(df_prev_m, df_master)
        gate_report = run_quality_gates(raw_counts, None, df_master, df_tk, stats)
    else:
        gate_report = run_quality_gates(raw_counts, prev_counts, df_master, df_tk, stats)
    print(gate_report.summary_text())

    for dcol in ["Ngày xuất hóa đơn", "Ngày lắp đặt"]:
        if dcol in df_master.columns:
            df_master[dcol] = pd.to_datetime(df_master[dcol], errors="coerce").dt.strftime("%d/%m/%Y").fillna("")

    # Lưu DataStore mới
    out_dir = Path("/tmp/cloud_out")
    out_dir.mkdir(parents=True, exist_ok=True)
    m_fp = out_dir / "crm_master.csv.gz"
    t_fp = out_dir / "tickets_qtkd_base.csv.gz"
    o_fp = out_dir / "orphan_audit.csv"
    man_fp = out_dir / "manifest.json"

    df_master.to_csv(m_fp, index=False, encoding="utf-8-sig", compression="gzip")
    df_tk.to_csv(t_fp, index=False, encoding="utf-8-sig", compression="gzip")
    build_orphan_audit(df_base, df_ct, df_tk, df_tt).to_csv(o_fp, index=False, encoding="utf-8-sig")
    man_fp.write_text(json.dumps({"generated_at_utc": datetime.now(timezone.utc).isoformat(), "raw_counts": raw_counts, "master_rows": len(df_master), "merge_stats": stats}, ensure_ascii=False, indent=2), encoding="utf-8")

    for fp, mt in [(m_fp, "application/gzip"), (t_fp, "application/gzip"), (o_fp, "text/csv"), (man_fp, "application/json")]:
        upload_or_update(drive_srv, DATASTORE_FOLDER_ID, fp.name, fp, mt)

    # Lọc theo CauHinh_PhamVi & đẩy 1 file đích duy nhất
    sh_scope = gc.open_by_key(SCOPE_CONFIG_SHEET_ID)
    provs = [str(r.get("Tinh_TP", "")).strip().lower() for r in sh_scope.worksheet("Tinh_Quan_Ly").get_all_records() if str(r.get("Trang_Thai", "ACTIVE")).upper() == "ACTIVE"]
    sales_norm, mns_codes, agents_norm = set(), set(), set()
    for r in sh_scope.worksheet("Sale_Mien_Trung").get_all_records():
        if str(r.get("Trang_Thai", "ACTIVE")).upper() != "ACTIVE":
            continue
        name = str(r.get("Ten_Sale_Hoac_Dai_Ly", "")).strip()
        v_norm = normalize_text_lower(pd.Series([name])).iloc[0]
        if "dai ly" in str(r.get("Nhom", "")).lower():
            agents_norm.add(v_norm)
        else:
            sales_norm.add(v_norm)
            mns = str(r.get("Ma_MNS", "")).strip().lower()
            if mns:
                mns_codes.add(mns)

    in_prov = df_master["Facility: Province"].fillna("").str.lower().apply(lambda p: any(k in p for k in provs))
    sale_s = df_master["Nhân viên sale (Kết hợp CRM và thủ công)"].fillna("").str.lower().str.strip()
    in_sale = sale_s.isin(sales_norm) | sale_s.str.extract(r"(mns\d+)", expand=False).fillna("").isin(mns_codes)
    in_agent = df_master["Chuẩn hóa tên đại lý + CTV"].fillna("").str.lower().str.strip().isin(agents_norm)

    df_filtered = df_master[in_prov | in_sale | in_agent].copy()
    df_out = select_columns_by_name(df_filtered, DLN_MTR_51_COLS, rename_map={"[Bc] MST": "MST", "BZ": "Tên leader", "[Tt] Payment Date": "Ngày thanh toán"})
    df_out = df_out.fillna("").astype(str).replace(["nan", "NaN", "NaT", "nat"], "")

    ws = gc.open_by_key(DEST_SHEET_ID).worksheet("DỮ LIỆU NGUỒN")
    rows = [df_out.columns.tolist()] + df_out.values.tolist()
    ws.resize(rows=len(rows) + 50, cols=max(58, df_out.shape[1]))
    ws.batch_clear([f"A1:DD{ws.row_count}"])
    for start in range(0, len(rows), 5000):
        ws.update(values=rows[start : start + 5000], range_name=f"A{start+1}", value_input_option="USER_ENTERED")

    if df_prev_m is not None and DIFF_SHEET_ID:
        m_sum, df_m_diff = diff_master_tables(df_prev_m, df_master)
        sh_diff = gc.open_by_key(DIFF_SHEET_ID)
        ws_sum = sh_diff.worksheet("Thong_Ke_Tong_Quan")
        ws_sum.clear()
        ws_sum.update(values=[list(m_sum.keys()), [str(v) for v in m_sum.values()]], range_name="A1", value_input_option="USER_ENTERED")

    print(f">>> CLOUD PIPELINE HOÀN TẤT TRONG {time.perf_counter() - t0:.1f}s ({len(df_filtered):,} dòng MTR) <<<")


if __name__ == "__main__":
    main()
