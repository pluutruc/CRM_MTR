# Phân tích Kiến trúc & Logic 4 Báo cáo Phòng QTKD

Tài liệu này tổng hợp nguồn dữ liệu đầu vào và logic tính toán thực tế từ 4 Google Sheets báo cáo của phòng QTKD (lưu riêng để đối chiếu và tham khảo nâng cấp cho `CRM_MTR`).

---

## 1. `GEIC - BÁO CÁO ĐƠN HÀNG, THANH TOÁN, LẮP ĐẶT`
- **ID**: `1RE1K1dTDXmHfQOndYgeJa6LNQXEKL87SFtej71fgw30` (12 tab)
- **Nguồn dữ liệu đầu vào (Salesforce Reports)**:
  1. **`Chi tiết cơ sở`** (`105.761` dòng): Báo cáo đơn hàng theo cơ sở (có thêm `Device: Product Name`: G4/G6). Dùng `VLOOKUP`/`XLOOKUP`/`FILTER` ghép sang `Tiến độ ký ngày N`, `Nhân sự`, `Uỷ quyền` để lấy thông tin HĐ, Sale/Đại lý, Khu vực, Trưởng phòng, Leader, Team.
  2. **`Tiến độ ký ngày N`** (`105.308` dòng): Link Salesforce `00OVs00000CnFi9MAF` (`New Contracts with Order Report`). Tính `Trạng thái` (`Đã ký`, `HĐ chờ ký điện tử`, `HĐ chờ ký tay`, `Hủy/Từ chối`), `Tỉnh` (`XLOOKUP` từ `Chi tiết cơ sở`), `Ngày quá hạn kí`.
  3. **`Tiến độ lắp ngày N`** (`100.500` dòng): Link Salesforce `00OVs00000GhVoLMAV` (`All Ticket-Order Report`). Xác định đã lắp khi `End Date <> ""`.
  4. **`Thanh toán ngày N`** (`85.323` dòng): Link Salesforce `00OVs00000BdAKiMAN` (`All payment status`). Trích `Ngày xuất hoá đơn = RIGHT(Invoice Datetime, 10)`, tính `Tình trạng chốt thanh toán`, `Tính ngày quá hạn` (`TODAY() - Ngày xuất hoá đơn`), phân nhóm `15 / 30 / 60 ngày`.
- **Tầng báo cáo tổng hợp**: `BÁO CÁO TỔNG HỢP`, `BC Tiến độ Đơn hàng`, `BC Hợp đồng chờ ký`, `BC lắp đặt`, `BC Thanh toán`, `BC chi tiết ngày` dùng `SUMIFS`, `COUNTIFS`, `COUNTUNIQUEIFS` nhóm theo Khu vực & Trưởng phòng (`HNI`, `MBA`, `MTR`, `MNA`).

---

## 2. `GEIC_Chi tiết Báo cáo Tiến độ lắp đặt`
- **ID**: `1jN1tjqLSgH94SaeFOG_bfYtZuRa2xHM_PSyV1mJqYTY` (20 tab)
- **Nguồn dữ liệu đầu vào**:
  - **`Báo cáo Ticket lắp đặt_Tồn lắp`** (`96.697` dòng): Chứa `WorkOrder Portal ID`, `Sloc Code`, `Ticket FTEL Id`, `Created Date`, `End Date`, `Order: Order Name`.
  - **`TicketData`** (`123.252` dòng): Dữ liệu Portal (`EntityId`, `Product Name`, `StatusCode` như `INS000`/`INS101`, `InstallationAgent`, `Owner`, `Ticket FTEL ID`).
  - **`Báo cáo Đơn hàng_Brief(Tiên)`** (`100.001` dòng): Lấy `Sales Owner`, `Referral`, `Device: Product Name` theo `Order Name`.
  - **`Báo cáo Power BI`** (`19.399` dòng): Chi tiết đơn có thiết bị báo cháy không dây.
  - Danh mục phụ trợ: `DSNS` (`11.852` dòng), `DS ĐẠI LÝ` (`1.003` dòng).
- **Logic xử lý**:
  - **`Dữ liệu cơ sở`** (`156.499` dòng): Kéo từ `Báo cáo Ticket lắp đặt_Tồn lắp`, dùng `ARRAYFORMULA` + `VLOOKUP` ghép `DSNS`, `TicketData`, phân loại `FTEL` vs `Đại lý` (theo `Mã kho` & `DS ĐẠI LÝ`), và dùng `QUERY` trên `Báo cáo Power BI` để cộng số lượng `Bộ báo cháy GS06 V2`, `Đầu báo nhiệt GS112A V2`, `Đầu báo khói GS212A V2`.
  - **`Dữ liệu tồn chưa lắp`**: Dùng `=FILTER('Dữ liệu cơ sở'!A2:AB, 'Dữ liệu cơ sở'!A2:A<>"", 'Dữ liệu cơ sở'!I2:I="")` (lọc các Ticket chưa có `End Date`).

---

## 3. `GEIC_Cảnh báo nợ quá hạn_Dữ liệu cập nhật liên tục`
- **ID**: `1au6WCPA6A9P_QJSDasM0JNiLW4Mqu94iTocj1jYlMwc` (13 tab)
- **Nguồn dữ liệu đầu vào**:
  - **`All payment status.v2`** (`90.760` dòng): Bảng Payment kèm `ARRAYFORMULA` tách `Ngày xuất hóa đơn` từ `Invoice Datetime`, `Năm thanh toán`, `Tháng thanh toán`.
  - **`Báo cáo đơn hàng`** (`97.710` dòng): Bảng đơn hàng kèm `Device: Product Name`, `Payment Completed`, `Command Center Type`, `Tên Sales`, `MNS`, `Facility Code`.
  - Dữ liệu bổ trợ: `Dữ liệu cơ sở_NEW` (`87.000` dòng), `DSNS`, `DL ĐẠI LÝ`.
- **Logic xử lý**:
  - **`GHÉP DỮ LIỆU`** và **`BC NỢ QUÁ HẠN`** (`50.546` dòng): Dùng `XLOOKUP` theo `Order` sang `All payment status.v2`, tính `Tính ngày quá hạn`, phân nhóm `Quá hạn trên 60 ngày`, `30-60 ngày`, `15-30 ngày`, theo dõi tiến độ thu hồi lũy kế từ mốc cut-off (`60D_BC Dữ liệu CUT-OFF`), và phân loại nguyên nhân/cách xử lý (`Vướng mắc về Kỹ thuật`, `Vướng mắc HS Kế toán`...).

---

## 4. `BÁO CÁO BỘ BÁO CHÁY KHÔNG DÂY`
- **ID**: `11UQdBYBMJnVcGXhpZUQievQ3UPHy1HrzWA3QJkDo-sI` (6 tab)
- **Nguồn dữ liệu đầu vào**:
  - **`DỮ LIỆU`** (`8.276` dòng): Link Salesforce `00OVs00000OLs9FMAT` (báo cáo Order Product cho `Bộ báo cháy không dây tiêu chuẩn GS06 V2`, có `Order Product: Name`, `Unit Price`, `Manual Process`, `Hand Sign`).
  - **`SỐ LƯỢNG - GIÁ SẢN PHẨM`** (`17.463` dòng): Dữ liệu Ticket/WorkOrder có cột `Sub Products` chứa danh sách thiết bị phụ trợ dạng HTML (`<br>`, `&amp;`).
  - **`BC đơn hàng`** (`104.802` dòng): Dữ liệu đơn hàng tổng hợp.
- **Logic xử lý**:
  - Dùng `=LET(...)` kết hợp `SPLIT`, `MAP`, `LAMBDA`, `REGEXEXTRACT` trên cột `Sub Products` để tách số lượng và nhân đơn giá chuẩn cho 5 nhóm thiết bị:
    - `Bộ báo cháy`: `3.000.000`
    - `Chuông đèn`: `1.400.000`
    - `Đầu báo khói`: `850.000`
    - `Đầu báo nhiệt`: `750.000`
    - `Nút bấm`: `580.000`
