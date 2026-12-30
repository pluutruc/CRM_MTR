/**
 * @file SearchTool.gs
 * @description Trình tìm kiếm đa tầng (Multi-level Search) chỉ đọc trên tab 'DỮ LIỆU NGUỒN'
 *              của file DU LIEU NGUON-KV MIEN TRUNG.
 *              Hỗ trợ mở trực tiếp trong Google Sheets (Dialog/Sidebar) hoặc Deploy thành Web App độc lập
 *              để nhiều người tra cứu cùng lúc mà không ảnh hưởng dữ liệu gốc.
 */

const SEARCH_CONFIG = {
  SPREADSHEET_ID: '1zIsYLNmazEavNj4Y2yxd0cl-obWifevHD1ZPTaXdza0',
  SHEET_NAME: 'DỮ LIỆU NGUỒN',
  // Các cột dùng để lọc đa tầng (Tầng 1) & hiển thị bảng kết quả (ánh xạ theo tên tiêu đề dòng 1)
  FILTER_FIELDS: {
    province: 'Facility: Province',
    team: 'Doi_khu_vuc',
    leader: 'Tên leader',
    sale: 'Nhân viên sale (Kết hợp CRM và thủ công)',
    orderStatus: 'Tinh_trang_don_hang',
    installStatus: 'Tinh_trang_lap_dat',
    paymentStatus: 'Tinh_trang_thanh_toan',
    deviceType: 'Phân loại thiết bị theo Order'
  },
  KEY_FIELDS: {
    stage: '[Bc] Stage',
    account: '[Bc] Account: Account Name',
    facility: 'Facility: Facility Name',
    ward: 'Facility: Ward',
    order: 'Order',
    contract: '[Hđ] Contract: Contract Name',
    contractNo: '[Hđ] Số Hợp Đồng',
    contractType: 'Loai_Hop_dong',
    contractValue: 'Gia_tri_Hop_dong',
    woId: '[Tk] WorkOrder Portal ID',
    ftelId: '[Tk] Ticket FTEL Id',
    address: 'Địa chỉ',
    installDate: 'Ngày lắp đặt',
    mst: 'MST',
    paymentNo: '[Tt] Payment: Payment Number',
    paymentDate: 'Ngày thanh toán',
    invoiceUrl: '[Tt] Invoice URL',
    invoiceNo: '[Tt] Invoice Number F',
    qrUrl: '[Tt] QR Code URL',
    phone: 'Facility: Phone',
    facilityCode: 'Facility: Facility Code',
    agent: 'Tên Đại lý',
    installUnit: 'Đơn vị lắp đặt',
    warnContract: 'Cảnh báo tạo đơn nhưng chưa tạo HĐ',
    warnSign: 'Cảnh báo quá hạn ký HĐ',
    warnPay: 'Cảnh báo quá hạn thanh toán',
    reason: 'Nguyên nhân',
    reasonDetail: 'Nguyên nhân chi tiết',
    ftelFeedback: 'Ftel phản hồi'
  }
};

/**
 * Tạo menu tùy chỉnh khi mở Google Sheet.
 */
function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu('🔍 Tra cứu CRM')
    .addItem('🚀 Mở trình tìm kiếm đa tầng (Toàn màn hình)', 'openSearchModal')
    .addItem('📑 Mở thanh tìm kiếm bên phải', 'openSearchSidebar')
    .addToUi();
}

/**
 * Mở giao diện tìm kiếm dạng hộp thoại lớn (dễ xem bảng & bộ lọc đa tầng).
 */
function openSearchModal() {
  const html = HtmlService.createHtmlOutputFromFile('SearchUI')
    .setWidth(1200)
    .setHeight(760);
  SpreadsheetApp.getUi().showModalDialog(html, '🔍 Trình Tìm Kiếm Đa Tầng — DỮ LIỆU NGUỒN (KV Miền Trung)');
}

/**
 * Mở giao diện tìm kiếm dạng Sidebar bên phải.
 */
function openSearchSidebar() {
  const html = HtmlService.createHtmlOutputFromFile('SearchUI')
    .setTitle('🔍 Tìm kiếm CRM');
  SpreadsheetApp.getUi().showSidebar(html);
}

/**
 * Hỗ trợ chạy như Web App độc lập (nhiều người tra cứu cùng lúc không cần mở file Sheet).
 */
function doGet() {
  return HtmlService.createHtmlOutputFromFile('SearchUI')
    .setTitle('Tra cứu CRM Miền Trung — Dữ Liệu Nguồn')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL);
}

/**
 * Đọc toàn bộ dữ liệu tab DỮ LIỆU NGUỒN trong 1 lần gọi (Batch Read) và trả về dạng gọn cho trình duyệt.
 * Chỉ đọc (Read-only), không thay đổi bất kỳ ô nào trên Sheet.
 */
function getSearchDataset() {
  const ss = SpreadsheetApp.getActiveSpreadsheet() || SpreadsheetApp.openById(SEARCH_CONFIG.SPREADSHEET_ID);
  const sheet = ss.getSheetByName(SEARCH_CONFIG.SHEET_NAME);
  if (!sheet) {
    throw new Error('Không tìm thấy tab "' + SEARCH_CONFIG.SHEET_NAME + '"');
  }

  const lastRow = sheet.getLastRow();
  const lastCol = sheet.getLastColumn();
  if (lastRow < 2) {
    return { headers: [], rows: [], total: 0, updatedAt: new Date().toLocaleString('vi-VN') };
  }

  // Đọc tiêu đề (dòng 1) và toàn bộ dữ liệu hiển thị (dạng chuỗi đã định dạng ngày/số chuẩn)
  const headers = sheet.getRange(1, 1, 1, lastCol).getDisplayValues()[0].map(h => String(h).trim());
  const rawValues = sheet.getRange(2, 1, lastRow - 1, lastCol).getDisplayValues();

  // Ánh xạ chỉ số cột theo tên Header (an toàn nếu thứ tự cột thay đổi nhẹ)
  const colIdx = {};
  const allWanted = Object.assign({}, SEARCH_CONFIG.FILTER_FIELDS, SEARCH_CONFIG.KEY_FIELDS);
  Object.keys(allWanted).forEach(alias => {
    colIdx[alias] = headers.indexOf(allWanted[alias]);
  });

  const keys = Object.keys(allWanted);
  const rows = [];
  for (let i = 0; i < rawValues.length; i++) {
    const r = rawValues[i];
    // Bỏ qua các dòng đệm trống ở cuối bảng
    const hasData = (colIdx.order >= 0 && r[colIdx.order]) || (colIdx.facility >= 0 && r[colIdx.facility]) || (colIdx.account >= 0 && r[colIdx.account]);
    if (!hasData) continue;

    const obj = { _row: i + 2 };
    for (let k = 0; k < keys.length; k++) {
      const alias = keys[k];
      const idx = colIdx[alias];
      obj[alias] = idx >= 0 ? String(r[idx] || '').trim() : '';
    }
    rows.push(obj);
  }

  return {
    total: rows.length,
    rows: rows,
    updatedAt: Utilities.formatDate(new Date(), 'Asia/Ho_Chi_Minh', 'dd/MM/yyyy HH:mm:ss')
  };
}
