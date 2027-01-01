import { setTimeout as sleep } from 'node:timers/promises';

// Each branch has its own profile. A completed case never feeds another case.
export const cases = {
  profile: 'Bệnh nhân • Hồ sơ mới, chưa đặt lịch',
  confirmed: 'Tiếp nhận • Đã trả phí, chờ check-in',
  moved: 'Bệnh nhân • Lịch đã đổi giờ',
  waiting: 'Bác sĩ • Chờ nhận lần đầu',
  absent: 'Tiếp nhận • Vắng mặt',
  exam: 'Bác sĩ • Đang khám, chưa ghi bệnh án',
  note: 'Bác sĩ • Đã lưu chẩn đoán, chờ chỉ định',
  noRx: 'Bệnh nhân • Đã ký kết luận, không kê thuốc',
  labFee: 'Thu ngân • Chờ thu xét nghiệm',
  labPaid: 'Xét nghiệm • Đã thu, chờ lấy mẫu',
  labCancelled: 'Xét nghiệm • Đã hủy chỉ định trước lấy mẫu',
  specimen: 'Xét nghiệm • Đã lấy mẫu, chờ nhập',
  rejected: 'Xét nghiệm • Mẫu bị từ chối, chờ lấy lại',
  recollected: 'Xét nghiệm • Đã lấy lại mẫu',
  result: 'Xét nghiệm • Kết quả nháp',
  review: 'Người duyệt • Chờ duyệt độc lập',
  rework: 'Xét nghiệm • Yêu cầu làm lại',
  published: 'Bác sĩ • Đã công bố, chờ nhận vé quay lại',
  returned: 'Bác sĩ • Đã nhận lại sau xét nghiệm',
  draft: 'Bác sĩ • Toa nháp, chờ ký kết luận',
  signed: 'Bác sĩ • Đã ký kết luận, chờ ký toa',
  prescription: 'Dược • Toa đã ký, chờ giữ thuốc',
  paidDrug: 'Dược • Đã trả tiền thuốc, chờ cấp',
  complete: 'Bệnh nhân • Đủ xét nghiệm, hồ sơ, biên nhận và thuốc đã cấp',
  cancelled: 'Bệnh nhân • Hủy lịch chưa thu',
  refund: 'Thu ngân • Hủy lịch đã thu, chờ hoàn',
  refunded: 'Thu ngân • Đã hoàn phí',
  released: 'Dược • Đã giải phóng thuốc',
  drugFee: 'Thu ngân • Đang giữ thuốc, chờ thu',
  unpaid: 'Bệnh nhân • Lịch chờ thanh toán',
  held: 'Bệnh nhân • Giữ chỗ tạm thời',
};
const lab = new Set([
  'labFee',
  'labPaid',
  'specimen',
  'rejected',
  'result',
  'review',
  'rework',
  'published',
  'returned',
  'complete',
]);
const rx = new Set([
  'draft',
  'signed',
  'prescription',
  'drugFee',
  'paidDrug',
  'released',
  'complete',
]);
export const needsLab = (id) => lab.has(id) || ['labCancelled', 'recollected'].includes(id);
export const future = (id) => ['moved', 'cancelled', 'refund', 'refunded'].includes(id);
export const needsRx = (id) => rx.has(id);

export async function waitFor(label, read, ms = 300000) {
  const end = Date.now() + ms;
  let delay = 1200;
  do {
    try {
      const value = await read();
      if (value) return value;
    } catch (e) {
      if (![404, 502, 503, 504].includes(e.status) && e.name !== 'TimeoutError') throw e;
    }
    if (Date.now() >= end) break;
    await sleep(delay);
    delay = Math.min(6000, delay * 1.3);
  } while (true);
  throw Error('Hết thời gian chờ ' + label + ' • kiểm tra worker và RabbitMQ, chạy lại cùng batch');
}

export async function runCase(id, ctx, record, save) {
  if (!Object.hasOwn(cases, id)) throw Error('Kịch bản không hợp lệ');
  if (record.done) return;
  const { patient, staff, doctor, reviewer, slot, medicine, test } = ctx;
  const { clinical: c } = doctor,
    { diagnostic: d, pharmacy: ph, billing: b } = staff;
  const t = c.treatment,
    a = patient.appointment;
  const cache = (record.steps ??= {});
  // Persist the intent before I/O, including any versioned request data.
  async function step(name, action) {
    if (Object.hasOwn(cache, name)) return cache[name];
    record.at = name;
    save();
    const value = await action();
    if (value == null) throw Error('Thiếu dữ liệu tại ' + name);
    cache[name] = value;
    save();
    return value;
  }
  const write = (name, fn) =>
    step(name, async () => {
      const key = ctx.key(name);
      for (let attempt = 0; ; attempt++) {
        try {
          return await fn(key);
        } catch (e) {
          // A catalog or grant checkpoint can be stale. Reuse the exact intent.
          if (
            !['labRequest', 'cancelOrder', 'draft', 'rx', 'signed'].includes(name) ||
            e.status !== 503 ||
            e.code !== 'SERVICE_UNAVAILABLE' ||
            attempt >= 3
          )
            throw e;
          await sleep(10000 * (attempt + 1));
        }
      }
    });
  const finish = () => {
    record.done = true;
    record.at = id;
    save();
  };
  const pid = await write(
    'patientId',
    async () =>
      (
        await patient.patient.create({
          fullName: record.name,
          birthDate: '1995-03-12',
          sex: 'OTHER',
          relation: 'OTHER',
        })
      ).id,
  );
  // PT-003 commits before Appointment consumes the new owner projection.
  // Only poll a read on this freshly created profile, never retry a forbidden write.
  await step('profileSync', () =>
    waitFor('đồng bộ hồ sơ sang Appointment', async () => {
      try {
        const rows = await a.listAppointments(pid);
        if (rows.total !== 0) throw Error('Hồ sơ demo đã có lịch, cần đối chiếu');
        return true;
      } catch (e) {
        if (e.status === 403 || e.code === 'AUTH_PROJECTION_UNAVAILABLE') return false;
        throw e;
      }
    }),
  );
  if (id === 'profile') return finish();
  const reserve = await step('slot', slot);
  const held = await write('hold', (k) =>
    a.createHold({ patientId: pid, slotId: reserve.slotId }, k),
  );
  if (id === 'held') return finish();
  const aid = await write(
    'appointmentId',
    async (k) =>
      (await a.createAppointment({ patientId: pid, holdId: held.holdId }, k)).appointmentId,
  );
  const appointment = () => a.getAppointment(aid);
  async function charge(type, sourceId, pay = true, ready) {
    const cid = await step(type, () =>
      waitFor(type, async () => {
        // Billing consumes the ownership event independently of Appointment.
        let rows;
        try {
          rows = await patient.billing.getPatientCharges(pid, { page: 1, limit: 20 });
        } catch (e) {
          if (e.status === 403 && type === 'APPOINTMENT') return false;
          throw e;
        }
        return rows.items.find(
          (x) =>
            x.sourceType === type &&
            x.sourceId === sourceId &&
            x.patientId === pid &&
            x.state === 'OPEN',
        )?.id;
      }),
    );
    await step(type + 'Sync', () =>
      waitFor('đồng bộ ' + type, async () => {
        if (ready) return ready(cid);
        const x = await appointment();
        return x.chargeSync?.chargeId === cid && x.chargeStatus === 'OPEN';
      }),
    );
    if (pay) {
      await write(type + 'Payment', (k) =>
        b.counterPayment(
          { chargeId: cid, transactionId: ctx.key(type + 'Tx'), counterReference: record.name },
          k,
        ),
      );
      await step(type + 'Receipt', () =>
        waitFor('biên nhận ' + type, async () => {
          const x = await b.getCharge(cid);
          if (x.latestPayment?.state === 'FAILED') throw Error('Thu phí thất bại ' + cid);
          return x.charge.state === 'PAID' && (x.receiptId || x.latestPayment?.receiptId);
        }),
      );
    }
    return cid;
  }
  const fee = await charge('APPOINTMENT', aid, !['unpaid', 'cancelled'].includes(id));
  if (id === 'unpaid') {
    record.expiresAt = (await appointment()).appointment.expiresAt;
    return finish();
  }
  const version = await step('appointmentVersion', () =>
    waitFor('lịch khám', async () => {
      const x = await appointment();
      return (
        x.state === (id === 'cancelled' ? 'PENDING_PAYMENT' : 'CONFIRMED') && x.appointment.version
      );
    }),
  );
  if (id === 'confirmed') return finish();
  // A late settlement confirmation can bump the version without changing the booking.
  async function bookingWrite(name, action) {
    return step(name, async () => {
      let current = cache.retryVersion ?? version;
      for (let attempt = 0; ; attempt++) {
        try {
          return await action(current, ctx.key(current === version ? name : name + '/' + current));
        } catch (e) {
          if (e.code !== 'VERSION_CONFLICT' || attempt >= 2) throw e;
          const { appointment: row } = await appointment();
          if (
            row.id !== aid ||
            row.patientId !== pid ||
            row.slotId !== reserve.slotId ||
            row.chargeId !== fee ||
            row.state !== (id === 'cancelled' ? 'PENDING_PAYMENT' : 'CONFIRMED') ||
            row.chargeStatus !== (id === 'cancelled' ? 'OPEN' : 'PAID') ||
            !(row.version > current)
          )
            throw e;
          current = cache.retryVersion = row.version;
          save();
        }
      }
    });
  }
  if (id === 'moved') {
    const target = await step('secondSlot', () => slot(reserve.slotId));
    await bookingWrite('move', (version, k) =>
      a.reschedule(aid, { newSlotId: target.slotId, expectedVersion: version }, k),
    );
    return finish();
  }
  if (['cancelled', 'refund', 'refunded'].includes(id)) {
    await bookingWrite('cancel', (version, k) =>
      a.cancel(aid, { reasonCode: 'PATIENT_REQUEST', expectedVersion: version }, k),
    );
    if (id === 'cancelled') return finish();
    const refund = await step('refund', () =>
      waitFor('yêu cầu hoàn phí', async () => {
        for (let page = 1; ; page++) {
          const rows = await b.listRefunds({ page, limit: 20, state: 'REQUESTED' });
          const row = rows.items.find((x) => x.chargeId === fee);
          if (row) return b.getRefund(row.id);
          if (!rows.items.length || page * 20 >= rows.total) return;
        }
      }),
    );
    if (id === 'refunded') {
      const r = await write('refundPaid', (k) =>
        b.executeRefund(
          refund.id,
          {
            transactionId: ctx.key('refundTx'),
            scenario: 'SUCCESS',
            expectedVersion: refund.version,
          },
          k,
        ),
      );
      if (r.state !== 'SUCCEEDED') throw Error('Chưa hoàn phí');
    }
    return finish();
  }
  const ticket = await bookingWrite('ticket', (version, k) =>
    staff.appointment.checkIn(aid, version, k),
  );
  if (id === 'absent') {
    await write('absent', (k) =>
      staff.appointment.noShow(
        ticket.ticketId,
        { reasonCode: 'PATIENT_ABSENT', expectedVersion: ticket.version },
        k,
      ),
    );
    return finish();
  }
  async function waiting(kind) {
    return step(kind, () =>
      waitFor('vé ' + kind, async () => {
        const list = await c.worklist({ page: 1, limit: 100 });
        return list.waitingTickets?.find(
          (x) => x.appointmentId === aid && x.patientId === pid && x.ticketType === kind,
        );
      }),
    );
  }
  async function start(kind) {
    const { ticketId, doctorId, version } = await waiting(kind);
    const op = await write(kind + 'Start', (k) =>
      c.start({ ticketId, doctorId, expectedTicketVersion: version }, k),
    );
    return step(kind + 'Visit', () =>
      waitFor('nhận lượt ' + kind, async () => {
        const r = (await c.worklist({ operationId: op.operationId })).startRequest;
        if (r?.state === 'REJECTED') throw Error('Từ chối nhận lượt ' + r.reasonCode);
        return r?.state === 'ACCEPTED' && r.visitId;
      }),
    );
  }
  if (id === 'waiting') {
    await waiting('FIRST');
    return finish();
  }
  const vid = await start('FIRST');
  const visit = () => c.detail(vid);
  if (id === 'exam') return finish();
  const v = await step('visitVersion', async () => (await visit()).visit.version);
  await write('note', (k) =>
    c.saveDraft(
      vid,
      {
        symptoms: record.name,
        findings: 'Dữ liệu giả lập',
        assessment: 'Minh họa quy trình',
        diagnosis: 'Ca mô phỏng ' + id,
        expectedVersion: v,
      },
      k,
    ),
  );
  if (id === 'note') return finish();
  if (id === 'noRx') {
    await write('signed', (k) => t.complete(vid, { expectedVersion: cache.note.version }, k));
    return finish();
  }
  if (needsLab(id)) {
    const req = await write('labRequest', (k) =>
      t.requestLab(vid, { tests: [{ testId: test.id, revision: test.revision }] }, k),
    );
    const oid = await step('orderId', () =>
      waitFor('chỉ định', async () => {
        const row = (await visit()).labRequests.find((x) => x.requestId === req.requestId);
        if (row?.state === 'REJECTED') throw Error('Chỉ định thất bại ' + row.reasonCode);
        return row?.orderId;
      }),
    );
    await charge('LAB_ORDER', oid, id !== 'labFee', async (cid) => {
      const { order } = await d.detail(oid);
      return order.chargeId === cid && order.chargeState === 'CREATED';
    });
    if (id === 'labFee') return finish();
    await step('paidLab', () =>
      waitFor('phòng xét nghiệm', async () => (await d.detail(oid)).order.chargeState === 'PAID'),
    );
    if (id === 'labPaid') return finish();
    if (id === 'labCancelled') {
      const expectedVersion = await step(
        'orderVersion',
        async () => (await d.detail(oid)).order.version,
      );
      // Only the assigned physician can cancel. The grant stream may lag
      // behind the order, so wait on a read before requesting a fresh lease.
      if (!cache.cancelOrder)
        await waitFor('quyền hủy chỉ định của bác sĩ', async () => {
          const { order } = await doctor.diagnostic.detail(oid);
          if (order.id !== oid || order.visitId !== vid || order.patientId !== pid)
            throw Error('Sai chỉ định');
          return true;
        });
      await write('cancelOrder', (k) =>
        doctor.diagnostic.cancel(oid, { expectedVersion, reasonCode: 'PATIENT_REQUEST' }, k),
      );
      return finish();
    }
    const specimen = await write(
      'specimen',
      async (k) => (await d.collect(oid, { barcode: 'LAB-' + ctx.key('barcode') }, k)).specimen,
    );
    if (id === 'specimen') return finish();
    if (id === 'rejected' || id === 'recollected') {
      await write('reject', (k) =>
        d.reject(
          specimen.id,
          { reasonCode: 'SAMPLE_QUALITY', expectedVersion: specimen.version },
          k,
        ),
      );
      if (id === 'recollected')
        await write(
          'secondSample',
          async (k) =>
            (await d.recollect(oid, { barcode: 'LAB-' + ctx.key('barcode2') }, k)).specimen,
        );
      return finish();
    }
    const result = await write(
      'result',
      async (k) =>
        (await d.createResult(oid, { items: [{ testCode: test.code, valueText: 'DEMO' }] }, k))
          .result,
    );
    if (id === 'result') return finish();
    const submitted = await write(
      'review',
      async (k) =>
        (
          await d.transitionResult(
            result.id,
            'submit-review',
            { expectedVersion: result.version },
            k,
          )
        ).result,
    );
    if (id === 'review') return finish();
    const rework = id === 'rework';
    await write('decision', (k) =>
      reviewer.diagnostic.transitionResult(
        result.id,
        rework ? 'return-rework' : 'publish',
        {
          expectedVersion: submitted.version,
          ...(rework ? { reason: 'DEMO kiểm tra lại chỉ số' } : {}),
        },
        k,
      ),
    );
    if (rework) return finish();
    await waiting('RETURN');
    if (id === 'published') return finish();
    if ((await start('RETURN')) !== vid) throw Error('Sai lượt khám quay lại');
    if (id === 'returned') return finish();
  }
  if (!needsRx(id)) throw Error('Thiếu nhánh xử lý ' + id);
  const draft = await write(
    'draft',
    async (k) =>
      (
        await t.createPrescription(
          vid,
          {
            lines: [
              {
                medicineCode: medicine,
                quantity: 1,
                doseText: 'DEMO',
                instruction: 'Dữ liệu thử, không sử dụng',
              },
            ],
          },
          k,
        )
      ).prescription,
  );
  if (id === 'draft') return finish();
  const expectedVersion = await step('signVersion', async () => (await visit()).visit.version);
  await write('signed', (k) => t.complete(vid, { expectedVersion }, k));
  if (id === 'signed') return finish();
  const rx = await write(
    'rx',
    async (k) =>
      (await t.finalizePrescription(draft.id, { expectedVersion: draft.version }, k)).prescription,
  );
  const detail = () => ph.detail(rx.id, rx.revision);
  await step('inPharmacy', () =>
    waitFor('toa tại nhà thuốc', async () => (await detail()).prescriptionId === rx.id),
  );
  if (id === 'prescription') return finish();
  const { holdId } = await write('drugHold', (k) => ph.hold(rx.id, rx.revision, k));
  await charge('MED_HOLD', holdId, ['complete', 'paidDrug'].includes(id), async (cid) =>
    (await detail()).holds?.some((x) => x.id === holdId && x.chargeId === cid),
  );
  if (id === 'drugFee') {
    record.expiresAt = (await detail()).holds.find((x) => x.id === holdId)?.expiresAt;
    return finish();
  }
  const release = id === 'released';
  const hold = await step('stock', () =>
    waitFor('trạng thái giữ thuốc', async () =>
      (await detail()).holds?.find(
        (x) =>
          x.id === holdId &&
          (release
            ? x.status === 'HELD'
            : x.status === 'COMMITTED' && x.settlementState === 'SUCCEEDED'),
      ),
    ),
  );
  if (release) await write('release', (k) => ph.release(holdId, hold.version, k));
  if (id === 'complete') await write('dispense', (k) => ph.dispense(holdId, hold.version, k));
  return finish();
}
