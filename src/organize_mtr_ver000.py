"""Sắp xếp lại cấu trúc 5 thư mục quản lý bên trong MTR_ver000 trên Google Drive."""

import re
import subprocess
import time

MTR_FOLDER = "12R7_k_h9JGex1B17We7gtQ3pQhMwr2Nz"
DATASTORE_FOLDER_ID = "1rq46rT5LWWPKKOJ-fi2zvgK4PPQWpTzd"


def run_gdrive(args: list[str], retries: int = 6) -> str:
    cmd = ["gdrive"] + args
    for attempt in range(1, retries + 1):
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode == 0:
            return res.stdout.strip()
        err = res.stderr.strip()
        if ("RATE_LIMIT" in err or "403" in err or "429" in err) and attempt < retries:
            wait = 35
            print(f"  [Rate limit] chờ {wait}s rồi thử lại ({attempt}/{retries})...")
            time.sleep(wait)
            continue
        raise RuntimeError(f"Command failed: {' '.join(cmd)}\n{err}")
    return ""


def main() -> None:
    # 1. Đổi tên DataStore_ver000 -> 03_DataStore
    print("Đang đổi tên DataStore_ver000 -> 03_DataStore...")
    run_gdrive(["mutate", "rename", DATASTORE_FOLDER_ID, "03_DataStore"])

    # 2. Tạo 4 thư mục mới trong MTR_ver000
    folders = {"03_DataStore": DATASTORE_FOLDER_ID}
    for name in ("01_Input_Test", "02_Code_Colab", "04_Config_And_Docs", "05_Reports_Output"):
        out = run_gdrive(["mutate", "mkdir", name, "--parent", MTR_FOLDER])
        fid = re.search(r"\(ID:\s*([^)]+)\)", out).group(1).strip()
        folders[name] = fid
        print(f"  Created {name} ({fid})")
        time.sleep(2)

    # 3. Di chuyển các file vào đúng thư mục
    moves = [
        ("1Eo2hIePRgR6JBoCYheGi-xHcCdr807B9", "02_Code_Colab", "CRM_MTR_All_In_One_Test.ipynb"),
        ("1_ygqJAUjWwQ3GJ3dcSJh9vHPRbUvumlF", "03_DataStore", "master_107_cols.csv"),
        ("1NVnkYVXXnI9Nv9NOZXAw8LAWdRogi1_6sHt7M7MFiFc", "04_Config_And_Docs", "Admin_Config_PhanBo_ver000"),
        ("1l9aTn3PaFHQIEg9iME0bprGkzIIT3omylDS-wspBst4", "04_Config_And_Docs", "CRM_MTR - So do Luong He thong (Mindmap)"),
        ("1evNVGg6zZGfbb1zoeTnukMr1GTfxCkPq8xoXQRzfVT0", "04_Config_And_Docs", "QTKD_Doi_Soat_ver000"),
        ("1RcFRgCXGJPsimKYCJ6YZQiky416mdaCE8btc5ug4F8s", "05_Reports_Output", "TEST_PhanBo_DLN_MTR_ver000"),
        ("1jPu0dH9mm7Xrd_3f6_zslQNgvPHNyuxgTv8nwarZ580", "05_Reports_Output", "DU LIEU NGUON-KV MIEN TRUNG_ver000"),
        ("1sXXjUufRgT7nWjkyOey5fNK7EM_SB_3rBPEtnJLMQJo", "05_Reports_Output", "KV MIỀN TRUNG_THEO DÕI TÌNH TRẠNG..._ver000"),
        ("1o2uowxu01hyWz4h94PldEhscWJX4aPhSJrHcTuP9HNI", "05_Reports_Output", "THEO DÕI HIỆU SUẤT LEADER..._ver000"),
        ("1f7SkQtA-tMJPMg9fsH2vTUyD7rXIYUe9PkuM8JNnez4", "05_Reports_Output", "BÁO CÁO PC07-TRAM..._ver000"),
    ]
    for file_id, target_folder, label in moves:
        run_gdrive(["mutate", "mv", file_id, folders[target_folder]])
        print(f"  Moved {label} -> {target_folder}/")
        time.sleep(2)

    print("\n=== HOÀN TẤT SẮP XẾP MTR_ver000 ===")
    for k, v in folders.items():
        print(f"  {k}: https://drive.google.com/drive/folders/{v}")


if __name__ == "__main__":
    main()
