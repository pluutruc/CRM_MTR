const SEARCH_CONFIG = {
  SPREADSHEET_ID: '1zIsYLNmazEavNj4Y2yxd0cl-obWifevHD1ZPTaXdza0',
  SHEET_NAME: 'DỮ LIỆU NGUỒN',
  COMPACT_HEADERS: [
    'Order',
    '[Hđ] Contract: Contract Name',
    '[Hđ] Số Hợp Đồng',
    '[Bc] Account: Account Name',
    'Facility: Facility Name',
    'Facility: Province',
    'Doi_khu_vuc',
    'Tên leader',
    'Nhân viên sale (Kết hợp CRM và thủ công)',
    'Tinh_trang_don_hang',
    'Tinh_trang_lap_dat',
    'Ngày lắp đặt',
    'Tinh_trang_thanh_toan',
    'Gia_tri_Hop_dong',
    'MST',
    'Facility: Phone',
    '[Tk] WorkOrder Portal ID',
    '[Tk] Ticket FTEL Id',
    'Cảnh báo quá hạn ký HĐ',
    'Cảnh báo quá hạn thanh toán'
  ]
};

function onOpen() {
  SpreadsheetApp.getUi()
    .createMenu('🔍 Tra cứu CRM')
    .addItem('🚀 Mở trình tìm kiếm đa tầng', 'openSearchModal')
    .addItem('📑 Mở thanh tìm kiếm bên phải', 'openSearchSidebar')
    .addToUi();
}

function openSearchModal() {
  const html = HtmlService.createHtmlOutputFromFile('SearchUI')
    .setWidth(1450)
    .setHeight(850);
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

function formatCellFast_(val, tz) {
  if (val === null || val === undefined || val === '') return '';
  if (val instanceof Date) {
    return Utilities.formatDate(val, tz, 'dd/MM/yyyy');
  }
  return String(val).trim();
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
    return { rows: [], total: 0, updatedAt: '' };
  }

  const tz = ss.getSpreadsheetTimeZone() || 'Asia/Ho_Chi_Minh';
  const headers = sheet.getRange(1, 1, 1, lastCol).getValues()[0].map(h => String(h).trim());
  const rawValues = sheet.getRange(2, 1, lastRow - 1, lastCol).getValues();

  const idxs = SEARCH_CONFIG.COMPACT_HEADERS.map(name => headers.indexOf(name));
  const ordIdx = idxs[0];
  const accIdx = idxs[3];
  const facIdx = idxs[4];
  const dateIdx = 11;

  const rows = [];
  for (let i = 0; i < rawValues.length; i++) {
    const r = rawValues[i];
    const hasData = (ordIdx >= 0 && r[ordIdx]) || (facIdx >= 0 && r[facIdx]) || (accIdx >= 0 && r[accIdx]);
    if (!hasData) continue;

    const item = [i + 2];
    for (let j = 0; j < idxs.length; j++) {
      const c = idxs[j];
      if (c < 0) {
        item.push('');
      } else if (j === dateIdx) {
        item.push(formatCellFast_(r[c], tz));
      } else {
        const v = r[c];
        item.push(v === null || v === undefined ? '' : (v instanceof Date ? formatCellFast_(v, tz) : String(v).trim()));
      }
    }
    rows.push(item);
  }

  return {
    total: rows.length,
    rows: rows,
    updatedAt: Utilities.formatDate(new Date(), 'Asia/Ho_Chi_Minh', 'dd/MM/yyyy HH:mm:ss')
  };
}

function getRowDetail(rowNumber) {
  const ss = SpreadsheetApp.getActiveSpreadsheet() || SpreadsheetApp.openById(SEARCH_CONFIG.SPREADSHEET_ID);
  const sheet = ss.getSheetByName(SEARCH_CONFIG.SHEET_NAME);
  const lastCol = sheet.getLastColumn();
  const headers = sheet.getRange(1, 1, 1, lastCol).getDisplayValues()[0];
  const values = sheet.getRange(Number(rowNumber), 1, 1, lastCol).getDisplayValues()[0];
  const pairs = [];
  for (let i = 0; i < headers.length; i++) {
    const k = String(headers[i] || '').trim();
    if (!k) continue;
    pairs.push([k, String(values[i] || '').trim()]);
  }
  return pairs;
}
