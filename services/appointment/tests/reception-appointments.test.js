const test = require('node:test');
const assert = require('node:assert/strict');
const {
  listReceptionAppointments,
} = require('../src/services/appointments.service.js');

const doctorA = '00000000-0000-4000-8000-000000000101';
const doctorB = '00000000-0000-4000-8000-000000000102';

function fakeConnection({
  appointments = [],
  slots = [],
  schedules = [],
  inbox = [],
  outbox = [],
} = {}) {
  const byName = {
    appointments,
    slots,
    schedules,
    holds: [],
    catalog_projection: [],
    patient_access_projection: [],
    outbox,
    inbox,
    command_results: [],
    queue_tickets: [],
  };
  const matchesSimple = (row, filter = {}) =>
    Object.entries(filter).every(([key, value]) => {
      if (key === '$and')
        return value.every((part) => matchesSimple(row, part));
      if (key === '$or') return value.some((part) => matchesSimple(row, part));
      const actual = key
        .split('.')
        .reduce((acc, part) => (acc == null ? undefined : acc[part]), row);
      if (value && typeof value === 'object' && !Array.isArray(value)) {
        if ('$in' in value) return value.$in.includes(actual);
        if ('$gte' in value && !(actual >= value.$gte)) return false;
        if ('$lt' in value && !(actual < value.$lt)) return false;
        if ('$type' in value) return typeof actual === value.$type;
        return true;
      }
      return actual === value;
    });
  const makeCursor = (rows) => {
    let current = [...rows];
    return {
      sort() {
        return this;
      },
      select() {
        return this;
      },
      lean() {
        return Promise.resolve(current);
      },
      toArray() {
        return Promise.resolve(current);
      },
    };
  };
  const modelFor = (name) => ({
    find(filter = {}) {
      return makeCursor(
        (byName[name] || []).filter((r) => matchesSimple(r, filter)),
      );
    },
  });
  return {
    models: {
      Slot: modelFor('slots'),
      Schedule: modelFor('schedules'),
    },
    collection(name) {
      return {
        find(filter = {}) {
          return makeCursor(
            (byName[name] || []).filter((r) => matchesSimple(r, filter)),
          );
        },
      };
    },
  };
}

const receptionAuth = {
  userId: '00000000-0000-4000-8000-000000000999',
  actorType: 'STAFF',
  capabilities: ['RECEPTION'],
};

test('listReceptionAppointments rejects callers without RECEPTION capability', async () => {
  const connection = fakeConnection();
  for (const authContext of [
    { actorType: 'PATIENT', capabilities: [] },
    { actorType: 'DOCTOR', capabilities: [] },
    { actorType: 'STAFF', capabilities: ['CASHIER'] },
    { actorType: 'STAFF', capabilities: ['ADMIN'] },
  ]) {
    await assert.rejects(
      () => listReceptionAppointments({ connection, authContext }),
      (err) => err.status === 403 && err.code === 'FORBIDDEN',
    );
  }
});

test('listReceptionAppointments validates date, doctorId, state, and pagination', async () => {
  const connection = fakeConnection();
  await assert.rejects(
    () =>
      listReceptionAppointments({
        connection,
        authContext: receptionAuth,
        date: '2026-02-30',
      }),
    (err) => err.status === 400 && err.code === 'VALIDATION_ERROR',
  );
  await assert.rejects(
    () =>
      listReceptionAppointments({
        connection,
        authContext: receptionAuth,
        doctorId: 'not-a-uuid',
      }),
    (err) => err.status === 400 && err.code === 'VALIDATION_ERROR',
  );
  await assert.rejects(
    () =>
      listReceptionAppointments({
        connection,
        authContext: receptionAuth,
        state: 'INVALID_STATE',
      }),
    (err) => err.status === 400 && err.code === 'VALIDATION_ERROR',
  );
  await assert.rejects(
    () =>
      listReceptionAppointments({
        connection,
        authContext: receptionAuth,
        page: 0,
      }),
    (err) => err.status === 400 && err.code === 'VALIDATION_ERROR',
  );
});

test('listReceptionAppointments returns daily rows, rooms, filters, pagination, and state summary', async () => {
  const slots = [
    {
      id: 'slot-1',
      scheduleId: 'sch-1',
      startAt: new Date('2027-01-02T01:00:00Z'), // 08:00 VN
      endAt: new Date('2027-01-02T01:10:00Z'),
    },
    {
      id: 'slot-2',
      scheduleId: 'sch-2',
      startAt: new Date('2027-01-02T01:20:00Z'), // 08:20 VN
      endAt: new Date('2027-01-02T01:30:00Z'),
    },
    {
      id: 'slot-3',
      scheduleId: 'sch-1',
      startAt: new Date('2027-01-02T01:30:00Z'), // 08:30 VN
      endAt: new Date('2027-01-02T01:40:00Z'),
    },
    {
      id: 'slot-4',
      scheduleId: 'sch-1',
      startAt: new Date('2027-01-02T02:00:00Z'), // 09:00 VN
      endAt: new Date('2027-01-02T02:10:00Z'),
    },
    {
      id: 'slot-tomorrow',
      scheduleId: 'sch-1',
      startAt: new Date('2027-01-03T01:00:00Z'), // next day
      endAt: new Date('2027-01-03T01:10:00Z'),
    },
  ];
  const schedules = [
    { id: 'sch-1', room: 'P101' },
    { id: 'sch-2', room: 'P102' },
  ];
  const appointments = [
    {
      id: 'apt-3',
      holdId: 'h3',
      patientId: 'p3',
      slotId: 'slot-3',
      doctorId: doctorA,
      serviceId: 'svc-1',
      state: 'CHECKED_IN',
      version: 2,
    },
    {
      id: 'apt-1',
      holdId: 'h1',
      patientId: 'p1',
      slotId: 'slot-1',
      doctorId: doctorA,
      serviceId: 'svc-1',
      state: 'CONFIRMED',
      chargeId: 'ch-1',
      version: 2,
    },
    {
      id: 'apt-2',
      holdId: 'h2',
      patientId: 'p2',
      slotId: 'slot-2',
      doctorId: doctorB,
      serviceId: 'svc-1',
      state: 'PENDING_PAYMENT',
      version: 1,
    },
    {
      id: 'apt-4',
      holdId: 'h4',
      patientId: 'p4',
      slotId: 'slot-4',
      doctorId: doctorA,
      serviceId: 'svc-1',
      state: 'NO_SHOW',
      version: 3,
    },
    {
      id: 'apt-next',
      holdId: 'h5',
      patientId: 'p5',
      slotId: 'slot-tomorrow',
      doctorId: doctorA,
      serviceId: 'svc-1',
      state: 'CONFIRMED',
      version: 1,
    },
  ];
  const inbox = [
    {
      consumer_name: 'appointment-billing',
      message_type: 'ChargePaid',
      payload: { sourceId: 'apt-1', chargeId: 'ch-1' },
    },
  ];
  const connection = fakeConnection({ appointments, slots, schedules, inbox });

  const allToday = await listReceptionAppointments({
    connection,
    authContext: receptionAuth,
    now: new Date('2027-01-02T00:30:00Z'), // 07:30 VN -> 2027-01-02
    page: 1,
    limit: 2,
  });
  assert.equal(allToday.date, '2027-01-02');
  assert.equal(allToday.total, 4);
  assert.equal(allToday.items.length, 2);
  assert.deepEqual(
    allToday.items.map((x) => [x.id, x.room, x.chargeStatus]),
    [
      ['apt-1', 'P101', 'PAID'],
      ['apt-2', 'P102', 'PENDING'],
    ],
  );
  assert.deepEqual(allToday.summary, {
    total: 4,
    waitingArrival: 2,
    checkedIn: 1,
    noShow: 1,
    byState: {
      CONFIRMED: 1,
      PENDING_PAYMENT: 1,
      CHECKED_IN: 1,
      NO_SHOW: 1,
    },
  });

  // State filter narrows items/total while keeping summary for the whole day (+ doctor filter)
  const confirmedOnly = await listReceptionAppointments({
    connection,
    authContext: receptionAuth,
    date: '2027-01-02',
    doctorId: doctorA,
    state: 'CONFIRMED',
  });
  assert.equal(confirmedOnly.total, 1);
  assert.equal(confirmedOnly.items[0].id, 'apt-1');
  assert.deepEqual(confirmedOnly.summary, {
    total: 3,
    waitingArrival: 1,
    checkedIn: 1,
    noShow: 1,
    byState: {
      CONFIRMED: 1,
      CHECKED_IN: 1,
      NO_SHOW: 1,
    },
  });
});
