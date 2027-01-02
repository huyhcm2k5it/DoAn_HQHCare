import { readFileSync } from 'node:fs';

const read = (file) => JSON.parse(readFileSync(new URL(file, import.meta.url), 'utf8'));
const translations = read('./vi-text.json');
const operations = read('./vi-operations.json');
const methods = new Set(['get', 'post', 'put', 'patch', 'delete', 'options', 'head', 'trace']);
const titles = {
  identity: 'Tài khoản và phân quyền',
  patient: 'Hồ sơ bệnh nhân',
  appointment: 'Lịch hẹn và tiếp nhận',
  catalog: 'Danh mục và giá',
  clinical: 'Khám bệnh và kê đơn',
  diagnostic: 'Xét nghiệm',
  pharmacy: 'Nhà thuốc',
  billing: 'Thu phí và hoàn tiền',
  notification: 'Thông báo',
  ai: 'Hội thoại và tìm lịch khám',
  'identity-internal': 'Phục hồi tài khoản nội bộ',
  'billing-internal': 'Phục hồi khoản thu nội bộ',
  'diagnostic-internal': 'Phục hồi chỉ định xét nghiệm nội bộ',
  'patient-internal': 'Xác minh quyền chăm sóc nội bộ',
  'ai-internal': 'Kiểm tra dịch vụ và mô hình AI nội bộ',
};

function text(value) {
  if (translations[value]) return translations[value];
  const lease =
    /^Identity RS256 lease, action (PH\d+), bound subject\/tokenVersion, lifetime <=30s\.$/.exec(
      value,
    );
  if (lease)
    return `Quyền thao tác ${lease[1]} do Identity ký RS256, ràng buộc đúng người dùng và tokenVersion, có hạn tối đa 30 giây.`;
  const errors =
    /^([A-Z][A-Z0-9_]*(?:, [A-Z][A-Z0-9_]*)*)(?:: (See error\.code and meta\.correlationId|Operation rejected or unavailable))?$/.exec(
      value,
    );
  if (errors) {
    const first = errors[1].split(',')[0];
    const explanation =
      {
        VALIDATION_ERROR: 'Dữ liệu đầu vào không hợp lệ.',
        UNAUTHENTICATED: 'Chưa xác thực hoặc token/quyền thao tác đã hết hạn.',
        FORBIDDEN: 'Không đủ quyền thực hiện thao tác.',
        NOT_FOUND: 'Không tìm thấy dữ liệu trong phạm vi được phép truy cập.',
        RATE_LIMITED: 'Vượt giới hạn tần suất; cần chờ trước khi thử lại.',
        SERVICE_UNAVAILABLE: 'Dịch vụ hoặc thành phần phụ thuộc chưa sẵn sàng.',
        AUTH_PROJECTION_UNAVAILABLE: 'Chưa xác minh được bản sao quyền hiện hành.',
      }[first] ?? 'Thao tác bị từ chối do xung đột trạng thái, phiên bản hoặc điều kiện nghiệp vụ.';
    return `${explanation} Mã lỗi: ${errors[1]}.${errors[2] ? ' Xem error.code và meta.correlationId để xác định lỗi và truy vết.' : ''}`;
  }
  return value;
}

// Only descriptive metadata is translated. Payloads, examples, enum values,
// property names and all validation/security rules remain the source contract.
function metadata(value) {
  if (Array.isArray(value)) return value.forEach(metadata);
  if (!value || typeof value !== 'object') return;
  for (const [key, child] of Object.entries(value)) {
    if (['example', 'examples', 'default', 'enum', 'const'].includes(key) || key.startsWith('x-'))
      continue;
    if (['description', 'summary', 'title'].includes(key) && typeof child === 'string')
      value[key] = text(child);
    else metadata(child);
  }
}

export function localize(spec, id) {
  metadata(spec);
  spec.info.title = `HQH Care · ${titles[id]}`;
  for (const path of Object.values(spec.paths)) {
    for (const [method, operation] of Object.entries(path)) {
      if (!methods.has(method)) continue;
      const translation = operations[operation.operationId];
      if (!translation) throw Error(`Thiếu mô tả tiếng Việt: ${operation.operationId}`);
      const original = operation.description;
      const originalSummary = operation.summary;
      operation.summary = translation[0];
      operation.description = translation[1] + (original ? '\n\n' + original : '');
      if (
        originalSummary &&
        /[À-ỹ]/u.test(originalSummary) &&
        originalSummary.length > translation[0].length + 30 &&
        originalSummary !== original
      )
        operation.description += '\n\n' + originalSummary;
    }
  }
  return spec;
}
