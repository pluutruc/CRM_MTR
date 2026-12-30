const SEARCH_CONFIG = {
  SPREADSHEET_ID: '1zIsYLNmazEavNj4Y2yxd0cl-obWifevHD1ZPTaXdza0',
  SHEET_NAME: 'DỮ LIỆU NGUỒN',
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
    createdDate: '[Bc] Created Date',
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

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu('🔍 Tra cứu CRM')
    .addItem('🚀 Mở trình tìm kiếm đa tầng (Toàn màn hình)', 'openSearchModal')
    .addItem('📑 Mở thanh tìm kiếm bên phải', 'openSearchSidebar')
    .addToUi();
}

function openSearchModal() {
  const html = HtmlService.createHtmlOutputFromFile('SearchUI')
    .setWidth(1200)
    .setHeight(760);
  SpreadsheetApp.getUi().showModalDialog(html, '🔍 Trình Tìm Kiếm Đa Tầng — DỮ LIỆU NGUỒN (KV Miền Trung)');
}

function openSearchSidebar() {
  const html = HtmlService.createHtmlOutputFromFile('SearchUI')
    .setTitle('🔍 Tìm kiếm CRM');
  SpreadsheetApp.getUi().showSidebar(html);
}

function doGet() {
  return HtmlService.createHtmlOutputFromFile('SearchUI')
    .setTitle('Tra cứu CRM Miền Trung — Dữ Liệu Nguồn')
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL);
}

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

  const headers = sheet.getRange(1, 1, 1, lastCol).getDisplayValues()[0].map(h => String(h).trim());
  const rawValues = sheet.getRange(2, 1, lastRow - 1, lastCol).getDisplayValues();

  const colIdx = {};
  const allWanted = Object.assign({}, SEARCH_CONFIG.FILTER_FIELDS, SEARCH_CONFIG.KEY_FIELDS);
  Object.keys(allWanted).forEach(alias => {
    colIdx[alias] = headers.indexOf(allWanted[alias]);
  });

  const keys = Object.keys(allWanted);
  const rows = [];
  for (let i = 0; i < rawValues.length; i++) {
    const r = rawValues[i];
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
