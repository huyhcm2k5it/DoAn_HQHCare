import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { localize } from './localize.mjs';

const contracts = new URL('../../contracts/', import.meta.url);
const methods = new Set(['get', 'post', 'put', 'patch', 'delete', 'options', 'head', 'trace']);
const services = [
  ['identity', 'Identity · Đăng nhập & phân quyền', 'Hưng'],
  ['patient', 'Patient · Hồ sơ bệnh nhân', 'Quân'],
  ['appointment', 'Appointment · Lịch hẹn & tiếp nhận', 'Quân'],
  ['catalog', 'Catalog · Danh mục & giá', 'Huy'],
  ['clinical', 'Clinical · Khám & kê đơn', 'Huy'],
  ['diagnostic', 'Diagnostic · Xét nghiệm', 'Huy'],
  ['pharmacy', 'Pharmacy · Nhà thuốc', 'Quân'],
  ['billing', 'Billing · Thu phí & hoàn tiền', 'Hưng'],
  ['notification', 'Notification · Thông báo', 'Hưng'],
  ['ai', 'AI · Hội thoại & tìm lịch', 'Cả nhóm'],
];
const internalOperations = new Set(['IA_014', 'BI_001', 'DI_001', 'healthAI', 'getModels']);

export function readContract(relative) {
  return JSON.parse(readFileSync(new URL(relative, contracts), 'utf8').replace(/^\uFEFF/, ''));
}

export function operationCount(spec) {
  return Object.values(spec.paths).reduce(
    (total, path) => total + Object.keys(path).filter((method) => methods.has(method)).length,
    0,
  );
}

function entry(id, label, owner, relative, readonly = false, select = () => true) {
  const original = readContract(relative);
  const spec = structuredClone(original);
  spec.paths = Object.fromEntries(
    Object.entries(spec.paths).flatMap(([path, item]) => {
      const filtered = Object.fromEntries(
        Object.entries(item).filter(
          ([method, operation]) => !methods.has(method) || select(operation, path, method),
        ),
      );
      return Object.keys(filtered).some((method) => methods.has(method)) ? [[path, filtered]] : [];
    }),
  );
  if (!readonly) {
    spec.servers = [
      {
        url: id === 'ai' ? '/api/v1' : '/',
        description: 'Cổng API tại máy cục bộ, gọi qua Swagger',
      },
    ];
    for (const path of Object.values(spec.paths)) {
      delete path.servers;
      for (const [method, operation] of Object.entries(path)) {
        if (!methods.has(method)) continue;
        delete operation.servers;
      }
    }
  }
  spec.info['x-source-contract'] = 'contracts/' + relative;
  localize(spec, id);
  return {
    id,
    label,
    owner,
    readonly,
    count: operationCount(spec),
    source: 'contracts/' + relative,
    sourcePath: fileURLToPath(new URL(relative, contracts)),
    spec,
  };
}

export function loadCatalog() {
  return [
    ...services.map(([id, label, owner]) =>
      entry(
        id,
        label,
        owner,
        `http/${id}.openapi.json`,
        false,
        (operation) => !internalOperations.has(operation.operationId),
      ),
    ),
    entry(
      'ai-internal',
      'AI · Health & quản lý mô hình (nội bộ)',
      'Cả nhóm',
      'http/ai.openapi.json',
      true,
      (operation) => internalOperations.has(operation.operationId),
    ),
    entry(
      'identity-internal',
      'Identity · Adapter phục hồi tài khoản (nội bộ)',
      'Hưng',
      'http/identity.openapi.json',
      true,
      (operation) => internalOperations.has(operation.operationId),
    ),
    ...[
      ['billing', 'Thu phí', 'Hưng'],
      ['diagnostic', 'Xét nghiệm', 'Huy'],
    ].map(([id, label, owner]) =>
      entry(
        `${id}-internal`,
        `${label} · Adapter phục hồi (nội bộ)`,
        owner,
        `http/${id}.openapi.json`,
        true,
        (operation) => internalOperations.has(operation.operationId),
      ),
    ),
    entry(
      'patient-internal',
      'Patient · Quyền truy cập chăm sóc (nội bộ)',
      'Quân',
      'internal/patient-care-access.openapi.json',
      true,
    ),
  ];
}

export function publicCatalog(catalog) {
  return catalog.map(({ spec, sourcePath, ...metadata }) => metadata);
}
