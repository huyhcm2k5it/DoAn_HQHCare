import { parseArgs } from 'node:util';
import { AsyncLocalStorage } from 'node:async_hooks';
import {
  existsSync,
  readFileSync,
  mkdirSync,
  writeFileSync,
  renameSync,
  unlinkSync,
} from 'node:fs';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { cases, runCase, needsLab, needsRx } from './scenarios.mjs';
import { prepare, day } from './prepare.mjs';
import { accounts, connect } from './gateway.mjs';
import { verify } from './verify.mjs';
import { guide } from './guide.mjs';

const flag = { type: 'boolean' },
  str = { type: 'string' };
const { values: o } = parseArgs({
  options: {
    apply: flag,
    check: flag,
    verify: flag,
    report: flag,
    'demo-db': flag,
    'shared-demo': flag,
    jobs: { ...str, default: '1' },
    'create-shifts': flag,
    'receive-stock': flag,
    only: str,
    batch: str,
    port: { ...str, default: '8080' },
    medicine: { ...str, default: 'MED-114' },
    test: { ...str, default: 'LAB-01' },
    service: str,
  },
});
const ids = o.only ? o.only.split(',') : Object.keys(cases);
const batchId = o.batch ?? day();
const dir = fileURLToPath(new URL('../../.runtime/defense/', import.meta.url));
const path = dir + batchId;
const file = path + '.json';

function key(scope) {
  const bytes = createHash('sha256')
    .update('hqh-defense-v1/' + batchId + '/' + scope)
    .digest();
  bytes[6] = (bytes[6] & 15) | 80;
  bytes[8] = (bytes[8] & 63) | 128;
  return bytes
    .toString('hex', 0, 16)
    .replace(/^(........)(....)(....)(....)(.*)$/, '$1-$2-$3-$4-$5');
}
function atomic(name, text) {
  writeFileSync(name + '.tmp', text, { mode: 0o600 });
  for (let attempt = 0; ; attempt++) {
    try {
      return renameSync(name + '.tmp', name);
    } catch (error) {
      // Windows indexers can hold a newly replaced file open briefly.
      if (!['EPERM', 'EBUSY', 'EACCES'].includes(error.code) || attempt >= 6) throw error;
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 50 * (attempt + 1));
    }
  }
}
function links(batch, s) {
  const items = [];
  const link = (label, path) =>
    items.push('[' + label + '](http://127.0.0.1:' + (batch.webPort ?? 5173) + '/' + path + ')');
  if (s.appointmentId) link('BN · lịch', 'patient/appointments/' + s.appointmentId);
  else if (s.patientId && !s.hold)
    link(
      'BN · đặt lịch',
      'patient/appointments/new?' +
        new URLSearchParams({
          patientId: s.patientId,
          ...(batch.serviceId
            ? {
                departmentId: batch.departmentId,
                doctorId: batch.doctorId,
                serviceId: batch.serviceId,
                step: '2',
              }
            : {}),
        }),
    );
  if (s.FIRSTVisit) link('BS · bệnh án', 'doctor/clinical?visitId=' + s.FIRSTVisit);
  else if (s.ticket) link('BS · bàn khám', 'doctor/clinical');
  if (s.orderId) link('NV · xét nghiệm', 'staff/diagnostic');
  if (s.rx) link('NV · toa', 'staff/pharmacy/prescriptions/' + s.rx.id);
  const charge = s.MED_HOLD || s.LAB_ORDER || s.APPOINTMENT;
  if (charge) {
    link('BN · viện phí', 'patient/billing?patientId=' + s.patientId + '&chargeId=' + charge);
    link('NV · thu ngân', 'staff/cashier?chargeId=' + charge);
  }
  if (s.refund) link('NV · hoàn', 'staff/cashier?tab=refunds&refundId=' + s.refund.id);
  return items.join(' · ');
}
function report(batch) {
  const lines = [
    '# HQH Care • ' + batch.id,
    '',
    Object.entries(accounts)
      .map(([role, phone]) => role + ' ' + phone)
      .join(' · '),
    '',
    'Trạng thái khi seed. Kiểm tra lại trên màn hình nếu đã thao tác hoặc quá hạn giữ chỗ.',
    '',
    '| Ca | Màn hình và điểm dừng | Hồ sơ | Mã tra cứu |',
    '|---|---|---|---|',
  ];
  for (const [id, r] of Object.entries(batch.records)) {
    const s = r.steps ?? {};
    const fields = {
      BN: s.patientId,
      Lịch: s.appointmentId,
      Giờ: s.secondSlot?.startAt ?? s.slot?.startAt,
      Vé: s.ticket?.ticketId,
      Lượt: s.FIRSTVisit,
      XN: s.orderId,
      Mẫu: s.secondSample?.barcode ?? s.specimen?.barcode,
      Toa: s.draft?.id,
      Giữ: s.drugHold?.holdId,
      Khám: s.APPOINTMENT,
      Lab: s.LAB_ORDER,
      Thuốc: s.MED_HOLD,
      Hoàn: s.refund?.id,
      'Hạn giữ': r.expiresAt ?? (s.hold && !s.appointmentId ? s.hold.expiresAt : null),
    };
    const refs = Object.entries(fields)
      .filter(([, v]) => v)
      .map(
        ([label, v]) =>
          label +
          ' ' +
          (['Giờ', 'Hạn giữ'].includes(label)
            ? new Date(v).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })
            : v),
      );
    lines.push(
      '| ' +
        id +
        ' | ' +
        (r.done ? cases[id] : 'DỪNG tại ' + r.at) +
        ' | ' +
        r.name +
        '<br>' +
        links(batch, s) +
        ' | ' +
        refs.join('<br>') +
        ' |',
    );
  }
  return lines.join('\n') + '\n';
}
async function main() {
  if (!/^[1-4]$/.test(o.jobs)) throw Error('Chọn --jobs từ 1 đến 4');
  if (
    !/^[a-z0-9][a-z0-9-]{0,29}$/.test(batchId) ||
    ids.some((id) => !Object.hasOwn(cases, id)) ||
    new Set(ids).size !== ids.length
  )
    throw Error('Kiểm tra --batch hoặc --only');
  if ([o.apply, o.check, o.report, o.verify].filter(Boolean).length > 1)
    throw Error('Chọn một chế độ');
  if (o.apply && Boolean(o['demo-db']) === Boolean(o['shared-demo']))
    throw Error(
      'Xác nhận đúng một môi trường bằng --demo-db hoặc --shared-demo nếu đã được phép ghi lên hệ thống chung.',
    );
  if (!o.apply && !o.check && !o.report && !o.verify) {
    console.table(ids.map((id) => ({ id, screen: cases[id] })));
    console.log(
      'Kế hoạch ngoại tuyến •',
      batchId,
      '• --check để kiểm tra, --apply --demo-db để ghi',
    );
    return;
  }
  if (o.apply) {
    mkdirSync(dir, { recursive: true });
    writeFileSync(path + '.lock', String(process.pid), { flag: 'wx' });
  }
  try {
    const batch = existsSync(file)
      ? JSON.parse(readFileSync(file, 'utf8'))
      : { id: batchId, date: day(), records: {}, shifts: {} };
    if (o.report) {
      if (!existsSync(file)) throw Error('Không có batch');
      if (!existsSync(path + '.lock')) atomic(path + '.md', report(batch));
      atomic(path + '.html', guide(batch, accounts));
      console.log(report(batch));
      return;
    }
    if (o['shared-demo']) batch.webPort = 15173;
    if (o.verify) {
      if (!existsSync(file)) throw Error('Không có batch');
      const readers = await connect(o.port, () => {
        throw Error('Chỉ đọc');
      });
      const tasks = o.only ? [...ids] : Object.keys(batch.records);
      async function checkNext() {
        while (tasks.length) {
          const id = tasks.shift();
          try {
            console.log(id, (await verify(id, batch.records[id], readers)) ?? 'OK');
          } catch (e) {
            process.exitCode = 1;
            console.error(id, e.message);
          }
        }
      }
      await Promise.all(Array.from({ length: Number(o.jobs) }, checkNext));
      return;
    }
    if (batch.date !== day()) throw Error('Batch khác ngày Việt Nam, dùng --batch mới');
    const pending = ids.filter((id) => !batch.records[id]?.done);
    if (!pending.length) {
      console.log('Đã chạy xong trước đó', path + '.md');
      return;
    }
    let lastRendered = -1;
    const save = () => {
      if (!o.apply) return;
      atomic(file, JSON.stringify(batch, null, 2));
      // The JSON journal is the source of truth. Render once per finished case.
      const completed = Object.values(batch.records).filter((r) => r.done).length;
      if (completed !== lastRendered) {
        atomic(path + '.md', report(batch));
        lastRendered = completed;
      }
    };
    const active = new AsyncLocalStorage();
    const ctx = await connect(o.port, () => key(active.getStore() + '/patientId'));
    const required = new Set();
    if (o['create-shifts']) required.add('ADMIN');
    if (pending.some((id) => !['held', 'unpaid', 'profile', 'cancelled'].includes(id)))
      required.add('CASHIER');
    if (
      pending.some(
        (id) =>
          ![
            'held',
            'unpaid',
            'profile',
            'cancelled',
            'confirmed',
            'moved',
            'refund',
            'refunded',
          ].includes(id),
      )
    )
      required.add('RECEPTION');
    if (pending.some(needsLab)) required.add('LAB_TECH');
    if (pending.some(needsRx)) required.add('PHARMACY');
    for (const cap of required)
      if (!ctx.staff.caps.has(cap)) throw Error('Staff thiếu quyền ' + cap);
    if (
      pending.some((id) =>
        ['published', 'returned', 'complete', 'rework', 'review'].includes(id),
      ) &&
      !ctx.reviewer.caps.has('LAB_REVIEW')
    )
      throw Error('Thiếu người duyệt độc lập');
    ctx.key = (name) => key((active.getStore() ?? 'setup') + '/' + name);
    await prepare(ctx, pending, batch, o, save);
    if (!o.apply) {
      console.log('Đã kiểm tra điều kiện đầu vào, chưa tạo hồ sơ hoặc giao dịch');
      return;
    }
    async function run(id) {
      if (day() !== batch.date) throw Error('Đã qua ngày mới, dừng seed');
      const r = (batch.records[id] ??= { name: 'DEMO ' + batchId + ' ' + id });
      const local = { ...ctx, slot: (exclude) => ctx.choose(id, exclude) };
      console.log(r.name, cases[id]);
      try {
        await active.run(id, () => runCase(id, local, r, save));
        if (id === 'complete') await verify(id, r, ctx);
      } catch (e) {
        console.error('Dừng', id, r.at, path + '.md');
        throw e;
      }
    }
    if (pending.includes('complete')) await run('complete');
    const queue = pending.filter((id) => id !== 'complete');
    const failures = [];
    async function worker() {
      while (queue.length && !failures.length) {
        try {
          await run(queue.shift());
        } catch (e) {
          failures.push(e);
        }
      }
    }
    await Promise.all(Array.from({ length: Number(o.jobs) }, worker));
    if (failures.length)
      throw new AggregateError(
        failures,
        failures
          .map((e) => [e.code, e.status, e.message, e.correlationId].filter(Boolean).join(' '))
          .join('\n'),
      );
    atomic(path + '.html', guide(batch, accounts));
    console.log('Bảng tra cứu', path + '.md', path + '.html');
  } finally {
    if (o.apply) unlinkSync(path + '.lock');
  }
}
main().catch((e) => {
  console.error(
    [e.code, e.status, e.message, e.cause?.code, e.correlationId].filter(Boolean).join(' '),
  );
  process.exitCode = 1;
});
