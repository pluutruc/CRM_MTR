"""Các hàm tiện ích dùng chung cho toàn bộ pipeline CRM_MTR."""

import re
import unicodedata
import numpy as np
import pandas as pd


def normalize_text_clean(text) -> str:
    """Chuẩn hóa chuỗi không dấu, chữ hoa, chỉ giữ chữ/số (dùng cho so khớp tên cơ sở)."""
    if pd.isna(text):
        return ""
    s = str(text).strip()
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode("utf-8")
    s = s.replace("đ", "d").replace("Đ", "D")
    s = re.sub(r"[^a-zA-Z0-9]", " ", s).upper()
    return " ".join(s.split())


def normalize_text_lower(series: pd.Series) -> pd.Series:
    """Chuẩn hóa chuỗi chữ thường giữ dấu tiếng Việt (dùng cho tên Sale/CTV)."""
    return (
        series.fillna("")
        .astype(str)
        .str.lower()
        .str.strip()
        .str.replace(r"[^0-9a-zA-Zà-ỹÀ-Ỹ ]", " ", regex=True)
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )


def make_matching_key(series: pd.Series) -> pd.Series:
    """Tạo khóa so khớp chữ thường không khoảng trắng/ký tự đặc biệt (dùng cho Quy ước)."""
    return (
        series.fillna("")
        .astype(str)
        .apply(lambda x: unicodedata.normalize("NFC", x))
        .str.lower()
        .str.replace(r"[^a-z0-9à-ỹÀ-Ỹ]", "", regex=True)
    )


def clean_numeric_val(val):
    """Ép kiểu tiền tệ về float (bỏ VND, dấu chấm/phẩy phân cách)."""
    if pd.isna(val) or str(val).strip() in ("", "nan", "NaN", "None"):
        return np.nan
    s_val = str(val).replace("VND", "").replace(".", "").replace(",", "").strip()
    try:
        return float(s_val)
    except ValueError:
        return val


def has_value(val) -> bool:
    return not pd.isna(val) and str(val).strip() not in ("", "nan", "NaN", "None")


def col_index_to_letter(col_idx: int) -> str:
    """Chuyển chỉ số cột 1-based sang chữ cái Excel (1 -> A, 27 -> AA)."""
    res = []
    while col_idx > 0:
        col_idx, rem = divmod(col_idx - 1, 26)
        res.append(chr(65 + rem))
    return "".join(reversed(res))


def letter_to_col_index(letter: str) -> int:
    """Chuyển chữ cái cột Excel sang chỉ số 0-based (A -> 0)."""
    idx = 0
    for ch in letter.upper():
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1
