"""Module Bước 3: Phân bổ dữ liệu từ Master 107 cột sang 4 luồng báo cáo theo Colab_thamchieu."""

from pathlib import Path
import time
import pandas as pd

from src.utils import col_index_to_letter, letter_to_col_index

FLOW_CONFIGS = [
    {
        "name": "flow_1_dln_mien_trung",
        "title": "DU LIEU NGUON-KV MIEN TRUNG",
        "dest_file_id": "1zIsYLNmazEavNj4Y2yxd0cl-obWifevHD1ZPTaXdza0",
        "row_dest_idx": 6,
        "row_src_idx": 7,
        "col_range": "A:DD",
    },
    {
        "name": "flow_2_canh_bao_qua_han",
        "title": "KV MIỀN TRUNG_THEO DÕI TÌNH TRẠNG HĐ-LẮP ĐẶT-THANH TOÁN",
        "dest_file_id": "1EvzNC1CHR7vioLasklXmisKPi1mspt8wWQU2fPEPAeY",
        "row_dest_idx": 11,
        "row_src_idx": 12,
        "col_range": "B:DD",
    },
    {
        "name": "flow_3_hieu_suat_leader",
        "title": "THEO DÕI HIỆU SUẤT LEADER-DLN-KV MIEN TRUNG",
        "dest_file_id": "1AKzZWdyV6fS5flOaO21b-62EcfkHkH-V-oTe2zD_VSs",
        "row_dest_idx": 17,
        "row_src_idx": 18,
        "col_range": "B:BI",
    },
    {
        "name": "flow_4_bao_cao_pc07",
        "title": "BÁO CÁO PC07-TRAM-KV MIEN TRUNG",
        "dest_file_id": "1hanBXitu5wfRui4CJbCty5UqMVM-tiuggs7f_oRdlfI",
        "row_dest_idx": 22,
        "row_src_idx": 23,
        "col_range": "B:CH",
    },
]


def load_mapping_from_excel(ref_xlsx_path: Path) -> list[list[str]]:
    df_ref = pd.read_excel(ref_xlsx_path, sheet_name=0, header=None, nrows=30).fillna("")
    rows = df_ref.astype(str).values.tolist()
    while len(rows) < 30:
        rows.append([])
    return [r + [""] * (110 - len(r)) if len(r) < 110 else r for r in rows]


def build_flow_mapping(ref_data: list[list[str]], flow: dict) -> tuple[list[str], dict[str, str]]:
    start_bound, end_bound = flow["col_range"].split(":")
    s_idx = letter_to_col_index(start_bound)
    e_idx = letter_to_col_index(end_bound)

    dest_headers = ref_data[flow["row_dest_idx"]][s_idx : e_idx + 1]
    src_cols = ref_data[flow["row_src_idx"]][s_idx : e_idx + 1]

    mapping: dict[str, str] = {}
    for d_col, s_col in zip(dest_headers, src_cols):
        d_clean = str(d_col).strip().lower()
        s_clean = str(s_col).strip().upper()
        if d_clean and s_clean and s_clean not in ("TRỐNG", "NAN"):
            mapping[d_clean] = s_clean
    return dest_headers, mapping


def transform_for_flow(df_master: pd.DataFrame, mapping: dict[str, str]) -> pd.DataFrame:
    """Trích xuất đúng các cột được map từ Master 107 cột sang vị trí cột chữ cái của file đích."""
    src_letters = {col_index_to_letter(i + 1): col_name for i, col_name in enumerate(df_master.columns)}
    out_cols = {}
    for dest_letter_lower, src_letter in mapping.items():
        col_name = src_letters.get(src_letter)
        out_cols[dest_letter_lower.upper()] = df_master[col_name] if col_name is not None else ""
    return pd.DataFrame(out_cols)
