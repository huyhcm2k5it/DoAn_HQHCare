import test from 'node:test';
import assert from 'node:assert/strict';
import { cases, runCase, waitFor } from './scenarios.mjs';
import { day, freeWindow, prepare } from './prepare.mjs';
import { verify } from './verify.mjs';
import { guide } from './guide.mjs';

test('portable guide only includes completed cases and public identifiers', async () => {
  const r = { name: 'Test <demo>', secret: 'NEVER_RENDER_THIS' };
  await runCase('complete', fixture(), r, () => {});
  const html = guide(
    { id: 'run', webPort: 15173, records: { complete: r, profile: { done: false } } },
    {},
  );
  assert.ok(html.includes('Test &lt;demo&gt;'));
  assert.ok(html.includes('127.0.0.1:15173/doctor/treatment?visitId=v'));
  assert.equal(html.includes('NEVER_RENDER_THIS'), false);
  assert.equal(html.match(/<article /g).length, 1);
});

test('parallel preparation never allocates a slot past its capacity', async () => {
  const ctx = fixture();
  ctx.doctor.data = () => ({ id: 'd', departmentId: 'dep', status: 'ACTIVE' });
  ctx.patient.catalog = {
    services: () => [{ id: 'svc', status: 'ACTIVE', price: { itemType: 'EXAM', amountVnd: 1 } }],
  };
  ctx.patient.appointment.listAvailable = () =>
    ['a', 'b'].map((slotId) => ({
      slotId,
      startAt: new Date(Date.now() + 3600000).toISOString(),
      remainingCapacity: 1,
    }));
  await prepare(ctx, ['waiting', 'confirmed'], { records: {}, shifts: {} }, {}, () =>
    assert.fail(),
  );
  const slots = await Promise.all(['waiting', 'confirmed'].map((id) => ctx.choose(id)));
  assert.equal(new Set(slots.map((s) => s.slotId)).size, 2);
  await assert.rejects(ctx.choose('exam'), /Không còn/);
});

for (const same of [true, false])
  test('late settlement only retries unchanged booking, same=' + same, async () => {
    const c = fixture();
    const a = c.patient.appointment;
    const get = a.getAppointment;
    let attempts = 0;
    a.getAppointment = () => ({
      ...get(),
      appointment: {
        id: 'a',
        slotId: '1',
        chargeId: 'APPOINTMENT',
        patientId: same ? 'p' : 'other',
        chargeStatus: 'PAID',
        state: 'CONFIRMED',
        version: attempts ? 3 : 2,
      },
    });
    const check = a.checkIn;
    a.checkIn = (id, version, k) => {
      if (!attempts++) throw Object.assign(Error('conflict'), { code: 'VERSION_CONFLICT' });
      assert.equal(version, 3);
      return check(id, version, k);
    };
    const result = runCase('waiting', c, {}, () => {});
    if (same) await result;
    else await assert.rejects(result, /conflict/);
    assert.equal(attempts, same ? 2 : 1);
  });

test('do not book on a profile that already has an appointment', async () => {
  const c = fixture();
  c.patient.appointment.listAppointments = () => ({ total: 1 });
  await assert.rejects(
    runCase('complete', c, {}, () => {}),
    /đã có lịch/,
  );
  assert.deepEqual(c.writes, ['profile']);
});

test('patient read-back verifies all three receipts after dispensing', async () => {
  const c = fixture(),
    r = { name: 'DEMO' };
  await runCase('complete', c, r, () => {});
  c.doctor.clinical.detail = () => ({
    visit: { patientId: 'p', state: 'SIGNED' },
    prescriptions: [{ id: 'rx', state: 'FINAL' }],
  });
  c.staff.diagnostic.detail = () => ({ order: { state: 'PUBLISHED' } });
  c.staff.pharmacy.detail = () => ({ latestHoldState: 'DISPENSED' });
  c.patient.clinical = {
    medicalRecords: () => ({
      items: [{ visit: { id: 'v', state: 'SIGNED' }, prescriptions: [{ id: 'rx' }] }],
    }),
  };
  c.patient.diagnostic = { publishedResults: () => ({ items: [{ orderId: 'o' }] }) };
  const receipts = ['APPOINTMENT', 'LAB_ORDER', 'MED_HOLD'];
  c.patient.billing.getReceipt = () => ({ chargeId: receipts.shift() });
  await verify('complete', r, c);
  assert.equal(receipts.length, 0);
  await assert.rejects(verify('complete', r, c), /Biên nhận/);
});

function fixture() {
  const paid = new Set(),
    writes = [];
  const mut =
    (name, value) =>
    (...args) => {
      writes.push(name);
      return value;
    };
  const ticket = {
    ticketId: 'first',
    patientId: 'p',
    doctorId: 'doc',
    appointmentId: 'a',
    version: 1,
    ticketType: 'FIRST',
    state: 'WAITING',
  };
  const charge = (sourceType, sourceId) => ({
    id: sourceType,
    sourceType,
    sourceId,
    patientId: 'p',
    state: 'OPEN',
  });
  const appointment = {
    listAppointments: () => ({ total: 0 }),
    createHold: mut('hold', { holdId: 'hold' }),
    createAppointment: mut('book', { appointmentId: 'a' }),
    getAppointment: () => ({
      chargeStatus: 'OPEN',
      chargeSync: { chargeId: 'APPOINTMENT' },
      state: paid.has('APPOINTMENT') ? 'CONFIRMED' : 'PENDING_PAYMENT',
      appointment: { version: 2, patientId: 'p' },
    }),
    cancel: mut('cancel', {}),
    reschedule: mut('move', {}),
    checkIn: mut('checkIn', ticket),
    noShow: mut('absent', {}),
  };
  const billing = {
    getPatientCharges: () => ({
      items: [
        charge('APPOINTMENT', 'other'),
        charge('APPOINTMENT', 'a'),
        charge('LAB_ORDER', 'o'),
        charge('MED_HOLD', 'h'),
      ],
    }),
    counterPayment: ({ chargeId }) => {
      assert(!paid.has(chargeId));
      paid.add(chargeId);
      return { state: 'PENDING' };
    },
    getCharge: (id) => ({
      charge: { state: paid.has(id) ? 'PAID' : 'OPEN' },
      receiptId: 'receipt',
    }),
    listRefunds: () => ({ items: [{ id: 'r', chargeId: 'APPOINTMENT' }] }),
    getRefund: () => ({ id: 'r', version: 1 }),
    executeRefund: mut('refund', { state: 'SUCCEEDED' }),
  };
  const clinical = {
    worklist: () => ({
      waitingTickets: [ticket, { ...ticket, ticketId: 'return', ticketType: 'RETURN' }],
      startRequest: { visitId: 'v', state: 'ACCEPTED' },
    }),
    start: ({ ticketId }) => {
      writes.push(ticketId);
      return { operationId: ticketId };
    },
    detail: () => ({ visit: { version: 2 }, labRequests: [{ requestId: 'req', orderId: 'o' }] }),
    saveDraft: mut('note', {}),
    treatment: {
      requestLab: mut('request', { requestId: 'req' }),
      createPrescription: mut('draft', { prescription: { id: 'rx', version: 1 } }),
      complete: mut('sign', {}),
      finalizePrescription: mut('final', { prescription: { id: 'rx', revision: 1 } }),
    },
  };
  const diagnostic = {
    detail: () => ({
      order: {
        chargeId: 'LAB_ORDER',
        chargeState: paid.has('LAB_ORDER') ? 'PAID' : 'CREATED',
        version: 1,
      },
    }),
    collect: mut('collect', { specimen: { id: 's', version: 1 } }),
    reject: mut('reject', {}),
    recollect: mut('again', { specimen: { id: 's2' } }),
    createResult: mut('result', { result: { id: 'res', version: 1 } }),
    transitionResult: (r, action) => {
      assert.equal(action, 'submit-review');
      writes.push(action);
      return { result: { id: r, version: 2 } };
    },
  };
  const pharmacy = {
    detail: () => ({
      prescriptionId: 'rx',
      holds: [
        {
          id: 'h',
          chargeId: 'MED_HOLD',
          version: 1,
          status: paid.has('MED_HOLD') ? 'COMMITTED' : 'HELD',
          settlementState: paid.has('MED_HOLD') ? 'SUCCEEDED' : 'NONE',
        },
      ],
    }),
    hold: mut('reserve', { holdId: 'h' }),
    release: mut('release', {}),
    dispense: mut('dispense', {}),
  };
  return {
    writes,
    paid,
    patient: {
      patient: {
        create: mut('profile', { id: 'p' }),
        getById: () => ({ id: 'p', fullName: 'DEMO' }),
      },
      appointment,
      billing,
    },
    staff: { appointment, billing, diagnostic, pharmacy },
    doctor: {
      clinical,
      diagnostic: {
        detail: () => ({ order: { id: 'o', visitId: 'v', patientId: 'p' } }),
        cancel: mut('cancelLab', {}),
      },
    },
    reviewer: {
      diagnostic: {
        transitionResult: (r, action, x) => {
          assert.equal(x.expectedVersion, 2);
          writes.push(action);
          return {};
        },
      },
    },
    key: (x) => x,
    slot: (exclude) => ({ slotId: exclude ? '2' : '1' }),
    medicine: 'MED',
    test: { code: 'LAB', id: 'test', revision: 1 },
  };
}
const ends = {
  recollected: 'again',
  noRx: 'sign',
  profile: 'profile',
  held: 'hold',
  unpaid: 'book',
  confirmed: 'book',
  moved: 'move',
  cancelled: 'cancel',
  refund: 'cancel',
  refunded: 'refund',
  waiting: 'checkIn',
  absent: 'absent',
  exam: 'first',
  note: 'note',
  labFee: 'request',
  labPaid: 'request',
  labCancelled: 'cancelLab',
  specimen: 'collect',
  rejected: 'reject',
  result: 'result',
  review: 'submit-review',
  rework: 'return-rework',
  published: 'publish',
  returned: 'return',
  draft: 'draft',
  signed: 'sign',
  prescription: 'final',
  drugFee: 'reserve',
  released: 'release',
  paidDrug: 'reserve',
  complete: 'dispense',
};
for (const id of Object.keys(cases))
  test(id, async () => {
    const c = fixture(),
      r = { name: 'DEMO' };
    await runCase(id, c, r, () => {});
    assert.equal(r.done, true);
    assert.equal(c.writes.at(-1), ends[id]);
    assert.equal(
      c.paid.has('APPOINTMENT'),
      !['profile', 'held', 'unpaid', 'cancelled'].includes(id),
    );
    assert.equal(
      c.paid.has('LAB_ORDER'),
      [
        'recollected',
        'labPaid',
        'labCancelled',
        'specimen',
        'rejected',
        'result',
        'review',
        'rework',
        'published',
        'returned',
        'complete',
      ].includes(id),
    );
    assert.equal(c.paid.has('MED_HOLD'), ['complete', 'paidDrug'].includes(id));
    if (id === 'complete')
      assert.deepEqual(c.writes.slice(-7), [
        'publish',
        'return',
        'draft',
        'sign',
        'final',
        'reserve',
        'dispense',
      ]);
    const before = c.writes.slice();
    await runCase(id, {}, r, () => {});
    assert.deepEqual(c.writes, before);
  });
test('resume after payment without a second collection', async () => {
  const c = fixture(),
    r = { name: 'DEMO' };
  const original = c.staff.billing.getCharge;
  c.staff.billing.getCharge = () => {
    throw Error('offline');
  };
  await assert.rejects(
    runCase('complete', c, r, () => {}),
    /offline/,
  );
  c.staff.billing.getCharge = original;
  await runCase('complete', c, JSON.parse(JSON.stringify(r)), () => {});
  assert.equal(c.writes.filter((x) => x === 'book').length, 1);
  assert.equal(c.paid.size, 3);
});
test('never accept another profile ticket', async () => {
  const c = fixture();
  c.doctor.clinical.worklist = () => ({
    waitingTickets: [
      { ticketType: 'FIRST', patientId: 'other', appointmentId: 'a' },
      { ticketType: 'FIRST', patientId: 'p', appointmentId: 'a', ticketId: 'correct' },
    ],
  });
  const r = {};
  await runCase('waiting', c, r, () => {});
  assert.equal(r.steps.FIRST.ticketId, 'correct');
});
test('verify catches payment after seed and expired holds', async () => {
  const c = fixture(),
    r = { name: 'DEMO' };
  await runCase('unpaid', c, r, () => {});
  await verify('unpaid', r, c);
  c.paid.add('APPOINTMENT');
  await assert.rejects(verify('unpaid', r, c), /CONFIRMED/);
  await assert.rejects(verify('held', r, c), /quá hạn/);
});
test('Vietnam midnight and schedule conflict', () => {
  const now = Date.parse('2026-12-31T17:01:00Z');
  assert.equal(day(now), '2027-01-01');
  const first = freeWindow(day(now), [], 'd', 'r', now);
  const next = freeWindow(day(now), [{ ...first, doctorId: 'd' }], 'd', 'r', now);
  assert.equal(next.startAt, first.endAt);
  assert.throws(() => freeWindow(day(now), [], 'd', 'r', now + 23.5 * 3600000));
});
test('check mode plans shifts and stock without writes', async () => {
  const ctx = fixture();
  ctx.doctor.data = () => ({ id: 'doc', departmentId: 'dep', status: 'ACTIVE' });
  ctx.patient.catalog = {
    services: () => [{ id: 'svc', status: 'ACTIVE', price: { itemType: 'EXAM', amountVnd: 1 } }],
  };
  ctx.staff.pharmacy.stock = () => ({ items: [] });
  ctx.doctor.clinical.treatment.medicines = () => [
    { id: 'med', code: 'X', status: 'ACTIVE', price: { amountVnd: 1 } },
  ];
  ctx.patient.appointment.listAvailable = () => [];
  ctx.staff.appointment.listSchedules = () => ({ items: [], total: 0 });
  await prepare(
    ctx,
    ['moved', 'paidDrug'],
    { records: { paidDrug: { steps: { slot: {} } } }, shifts: {} },
    { medicine: 'X', 'receive-stock': true, 'create-shifts': true },
    () => assert.fail(),
  );
  assert.deepEqual(ctx.writes, []);
});
test('polling is bounded and surfaces permission errors', async () => {
  await assert.rejects(
    waitFor('missing', () => false, 0),
    /missing/,
  );
  await assert.rejects(
    waitFor('error', () => {
      throw Error('403');
    }),
    /403/,
  );
});
