// Read back subjects by their saved IDs. Never advance a case from this command.
export async function verify(id, record, { patient, doctor, staff }) {
  if (!record?.done) throw Error('Chưa seed xong');
  const s = record.steps;
  function expect(field, value, ...allowed) {
    if (!allowed.includes(value))
      throw Error(field + ' • cần ' + allowed.join('/') + ', hiện ' + String(value));
  }
  const p = await patient.patient.getById(s.patientId);
  expect('Hồ sơ', p.fullName, record.name);
  if (id === 'profile') {
    expect('Số lịch', (await patient.appointment.listAppointments(p.id)).total, 0);
    return;
  }
  if (id === 'held') {
    if (!(Date.parse(s.hold.expiresAt) > Date.now())) throw Error('Đã quá hạn giữ chỗ');
    return 'Còn hạn theo giờ lưu, chưa kiểm tra đã dùng vé';
  }
  const appt = await patient.appointment.getAppointment(s.appointmentId);
  expect('Chủ lịch', appt.appointment.patientId, p.id);
  const state = {
    unpaid: 'PENDING_PAYMENT',
    confirmed: 'CONFIRMED',
    moved: 'CONFIRMED',
    absent: 'NO_SHOW',
    waiting: 'CHECKED_IN',
    cancelled: 'CANCELLED',
    refund: 'CANCELLED',
    refunded: 'CANCELLED',
  }[id];
  if (state) expect('Lịch', appt.state, state);
  if (id === 'moved') expect('Khung giờ', appt.appointment.slotId, s.secondSlot.slotId);
  if (s.refund)
    expect(
      'Hoàn tiền',
      (await staff.billing.getRefund(s.refund.id)).state,
      id === 'refunded' ? 'SUCCEEDED' : 'REQUESTED',
    );
  if (['unpaid', 'labFee', 'drugFee'].includes(id)) {
    const charge = s.MED_HOLD || s.LAB_ORDER || s.APPOINTMENT;
    expect('Khoản thu', (await staff.billing.getCharge(charge)).charge.state, 'OPEN');
  }
  if (id === 'waiting' || id === 'published') {
    const kind = id === 'waiting' ? 'FIRST' : 'RETURN';
    const work = await doctor.clinical.worklist({ page: 1, limit: 100 });
    expect(
      'Vé khám',
      work.waitingTickets?.find((x) => x.ticketId === s[kind].ticketId)?.state,
      'WAITING',
      'CALLED',
    );
  }
  if (s.FIRSTVisit) {
    const detail = await doctor.clinical.detail(s.FIRSTVisit);
    expect('Lượt khám', detail.visit.patientId, p.id);
    if (id === 'noRx') {
      expect('Kết luận', detail.visit.state, 'SIGNED');
      expect('Toa thuốc', detail.prescriptions?.length ?? 0, 0);
    }
    if (id === 'published') expect('Lượt', detail.visit.state, 'RETURN_READY', 'WAITING_RETURN');
    if (['note', 'exam', 'returned', 'draft'].includes(id))
      expect('Lượt', detail.visit.state, 'IN_PROGRESS');
    if (['note', 'exam'].includes(id))
      expect('Bệnh án', Boolean(detail.notes?.length), id === 'note');
    if (s.draft) {
      expect('Bệnh án', detail.visit.state, s.signed ? 'SIGNED' : 'IN_PROGRESS');
      expect(
        'Toa',
        detail.prescriptions?.find((x) => x.id === s.draft.id)?.state,
        s.rx ? 'FINAL' : 'DRAFT',
      );
    }
  }
  if (s.orderId) {
    const { order, results } = await staff.diagnostic.detail(s.orderId);
    const status = {
      labFee: 'PENDING_PAYMENT',
      labPaid: 'PAID',
      labCancelled: 'CANCELLED',
      specimen: 'SPECIMEN_COLLECTED',
      rejected: 'SPECIMEN_REJECTED',
      published: 'PUBLISHED',
      returned: 'PUBLISHED',
      complete: 'PUBLISHED',
    }[id];
    if (status) expect('Chỉ định', order.state, status);
    if (id === 'recollected') expect('Lấy mẫu lại', order.state, 'SPECIMEN_COLLECTED');
    if (['review', 'result', 'rework'].includes(id))
      expect(
        'Kết quả',
        results?.find((x) => x.id === s.result.id)?.state,
        id === 'result' ? 'DRAFT' : id.toUpperCase(),
      );
  }
  if (s.rx) {
    const drug = await staff.pharmacy.detail(s.rx.id, s.rx.revision);
    expect(
      'Dược',
      drug.latestHoldState,
      {
        prescription: 'NOT_HELD',
        released: 'RELEASED',
        paidDrug: 'COMMITTED',
        complete: 'DISPENSED',
        drugFee: 'HELD',
      }[id],
    );
  }
  if (id === 'complete') {
    const records = await patient.clinical.medicalRecords(p.id, 1, 20);
    const record = records.items.find((x) => x.visit.id === s.FIRSTVisit);
    expect('Hồ sơ phía bệnh nhân', record?.visit.state, 'SIGNED');
    expect(
      'Toa phía bệnh nhân',
      record.prescriptions.some((x) => x.id === s.rx.id),
      true,
    );
    const results = await patient.diagnostic.publishedResults(p.id, 1, 20);
    expect(
      'Kết quả phía bệnh nhân',
      results.items.some((x) => x.orderId === s.orderId),
      true,
    );
    for (const type of ['APPOINTMENT', 'LAB_ORDER', 'MED_HOLD']) {
      const receipt = await patient.billing.getReceipt(s[type + 'Receipt']);
      expect('Biên nhận ' + type, receipt.chargeId, s[type]);
    }
  }
}
