/**
 * Google Apps Script Watcher cho thư mục 01_Input_Test.
 * Cài đặt lịch quét 3 tiếng/lần trong khung giờ 07:00 - 20:00 (giờ VN)
 * để tự động kích hoạt GitHub Actions khi Admin tải đủ 5 file nguồn mới lên Drive.
 *
 * Bảo mật: Lưu GITHUB_PAT trong Project Settings -> Script Properties (không ghi trực tiếp vào code).
 */

const INPUT_FOLDER_ID = '1lj4PpaO0ARiGiWJM60f1ce9dMEMaN1QY'; // 01_Input_Test
const GITHUB_OWNER = 'YOUR_GITHUB_USERNAME';
const GITHUB_REPO = 'CRM_MTR';
const START_HOUR = 7;  // 7h sáng
const END_HOUR = 20;   // 8h tối

const REQUIRED_KEYWORDS = [
  'order facilities with facility',
  'new contracts with order report',
  'all ticket-order report',
  'bao cao don hang',
  'all payment status',
];

/**
 * Chạy hàm này 1 lần duy nhất để tự động cài đặt lịch quét 3 tiếng/lần.
 */
function setupThreeHourTrigger() {
  const triggers = ScriptApp.getProjectTriggers();
  for (const t of triggers) {
    if (t.getHandlerFunction() === 'checkAndTriggerPipeline') {
      ScriptApp.deleteTrigger(t);
    }
  }
  ScriptApp.newTrigger('checkAndTriggerPipeline')
    .timeBased()
    .everyHours(3)
    .create();
  Logger.log('Đã cài lịch quét tự động 3 tiếng/lần (hoạt động từ 07:00 đến 20:00).');
}

function checkAndTriggerPipeline() {
  const hour = Number(Utilities.formatDate(new Date(), 'Asia/Ho_Chi_Minh', 'H'));
  if (hour < START_HOUR || hour > END_HOUR) {
    Logger.log('Ngoài khung giờ quét (07:00 - 20:00). Hiện tại: ' + hour + 'h -> Bỏ qua.');
    return;
  }

  const folder = DriveApp.getFolderById(INPUT_FOLDER_ID);
  const files = folder.getFiles();

  const foundItems = [];
  const matchedKeywords = {};

  while (files.hasNext()) {
    const f = files.next();
    if (f.isTrashed()) continue;
    const nameLower = f.getName().toLowerCase();

    for (const kw of REQUIRED_KEYWORDS) {
      if (nameLower.indexOf(kw) !== -1) {
        matchedKeywords[kw] = true;
        foundItems.push(f.getId() + ':' + f.getLastUpdated().getTime());
        break;
      }
    }
  }

  // Chưa đủ 5 loại file thì chưa kích hoạt (tránh chạy khi Admin đang up dở)
  if (Object.keys(matchedKeywords).length < REQUIRED_KEYWORDS.length) {
    Logger.log('Chưa đủ 5 file nguồn trong 01_Input_Test. Bỏ qua.');
    return;
  }

  foundItems.sort();
  const signature = foundItems.join('|');
  const props = PropertiesService.getScriptProperties();
  const lastSignature = props.getProperty('LAST_TRIGGERED_SIGNATURE');

  if (signature === lastSignature) {
    Logger.log('Không có file mới so với lần kích hoạt gần nhất.');
    return;
  }

  const githubPat = props.getProperty('GITHUB_PAT');
  if (!githubPat) {
    throw new Error('Thiếu Script Property GITHUB_PAT. Vui lòng cấu hình trong Project Settings.');
  }

  const url = 'https://api.github.com/repos/' + GITHUB_OWNER + '/' + GITHUB_REPO + '/dispatches';
  const resp = UrlFetchApp.fetch(url, {
    method: 'post',
    contentType: 'application/json',
    headers: {
      Authorization: 'Bearer ' + githubPat,
      Accept: 'application/vnd.github+json',
    },
    payload: JSON.stringify({ event_type: 'new-crm-files' }),
    muteHttpExceptions: true,
  });

  const code = resp.getResponseCode();
  if (code === 204 || code === 200) {
    props.setProperty('LAST_TRIGGERED_SIGNATURE', signature);
    Logger.log('Đã kích hoạt GitHub Actions thành công! Signature: ' + signature);
  } else {
    throw new Error('Lỗi kích hoạt GitHub Actions (' + code + '): ' + resp.getContentText());
  }
}
