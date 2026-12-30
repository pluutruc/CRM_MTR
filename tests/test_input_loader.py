"""Kiểm thử input_loader.py: đa định dạng CSV/XLSX, giữ số 0 đầu, gộp nhiều file & khử trùng."""

import sys
import tempfile
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from config.settings import RAW_FILES  # noqa: E402
from src.input_loader import AdminInputError, load_and_merge_source_files  # noqa: E402


def test_real_csv_sources() -> None:
    """Đọc 5 file nguồn thật hiện tại bằng input_loader."""
    for key, info in RAW_FILES.items():
        df, meta = load_and_merge_source_files([info["local_file"]], key)
        assert len(df) > 0
        print(f"[REAL OK] {key}: {meta['final_rows']:,} dòng")


def test_multi_format_leading_zeros_and_dedup() -> None:
    """Giả lập Admin tải 1 file CSV + 1 file XLSX tách nhỏ, có số 0 đầu và dòng trùng."""
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        df1 = pd.DataFrame([
            {
                "Order": "ORD-0001", "Facility: Facility Code": "0012345678",
                "Facility: Facility Name": "Công ty TNHH Á Châu", "Facility: Ward": "Phường 1",
                "Facility: Province": "Thành phố Đà Nẵng", "Quantity": "1",
                "Order Facility: Created By": "IT", "Order Facility: Created Date": "01/12/2026",
                "Facility: Phone": "0905123456",
            },
            {
                "Order": "ORD-0002", "Facility: Facility Code": "0099887766",
                "Facility: Facility Name": "Cơ sở B", "Facility: Ward": "Phường 2",
                "Facility: Province": "Tỉnh Quảng Nam", "Quantity": "2",
                "Order Facility: Created By": "IT", "Order Facility: Created Date": "02/12/2026",
                "Facility: Phone": "0912000111",
            },
        ])
        df2 = pd.DataFrame([
            # Trùng ORD-0002 với file 1
            {
                "Order": "ORD-0002", "Facility: Facility Code": "0099887766",
                "Facility: Facility Name": "Cơ sở B", "Facility: Ward": "Phường 2",
                "Facility: Province": "Tỉnh Quảng Nam", "Quantity": "2",
                "Order Facility: Created By": "IT", "Order Facility: Created Date": "02/12/2026",
                "Facility: Phone": "0912000111",
            },
            {
                "Order": "ORD-0003", "Facility: Facility Code": "0000000999",
                "Facility: Facility Name": "Cơ sở C", "Facility: Ward": "Phường 3",
                "Facility: Province": "Tỉnh Khánh Hòa", "Quantity": "1",
                "Order Facility: Created By": "IT", "Order Facility: Created Date": "03/12/2026",
                "Facility: Phone": "0988777666",
            },
        ])
        p_csv = d / "Order Facilities with Facility_part1.csv"
        p_xlsx = d / "Order Facilities with Facility_part2.xlsx"
        df1.to_csv(p_csv, index=False, encoding="utf-8-sig")
        df2.to_excel(p_xlsx, index=False)

        merged, meta = load_and_merge_source_files([p_csv, p_xlsx], "order_facilities")
        assert meta["raw_total_rows"] == 4
        assert meta["dedup_removed"] == 1
        assert meta["final_rows"] == 3
        # Kiểm tra không mất số 0 đầu!
        codes = set(merged["Facility: Facility Code"])
        phones = set(merged["Facility: Phone"])
        assert "0012345678" in codes, f"Mất số 0 đầu: {codes}"
        assert "0000000999" in codes, f"Mất số 0 đầu: {codes}"
        assert "0905123456" in phones, f"Mất số 0 đầu SĐT: {phones}"
        print(f"[MULTI-FORMAT + DEDUP OK] Gộp CSV + XLSX -> {meta['final_rows']} dòng, khử {meta['dedup_removed']} trùng, giữ nguyên số 0 đầu!")


def test_friendly_error_message() -> None:
    """Kiểm tra thông báo lỗi tiếng Việt khi thiếu file."""
    try:
        load_and_merge_source_files([], "all_payment_status")
        raise AssertionError("Phải báo lỗi AdminInputError khi thiếu file!")
    except AdminInputError as e:
        assert "All payment status" in str(e)
        print("[ERROR MSG OK]", e)


if __name__ == "__main__":
    test_real_csv_sources()
    test_multi_format_leading_zeros_and_dedup()
    test_friendly_error_message()
    print("\n>>> TẤT CẢ KIỂM THỬ INPUT LOADER ĐỀU ĐẠT! <<<")
