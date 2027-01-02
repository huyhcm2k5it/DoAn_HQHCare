const test = require('node:test');
const assert = require('node:assert/strict');
const { mongoHarness } = require('./test-harness');
const { listReceptionAppointments } = require('../../services/appointment/src/services/appointments.service');
const h = mongoHarness(null, 'reception_appointments');
const doctorA = '00000000-0000-4000-8000-000000000101';
const doctorB = '00000000-0000-4000-8000-000000000102';

const receptionAuth = {
  userId: '00000000-0000-4000-8000-000000000999',
  actorType: 'STAFF',
  capabilities: ['RECEPTION'],
};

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
  const { connection } = h;
  for (const [name, rows] of Object.entries({ appointments, slots, schedules, inbox })) {
    await connection.collection(name).insertMany(rows);
  }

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

  const query = { connection, authContext: receptionAuth, date: allToday.date, limit: 2 };
  const second = await listReceptionAppointments({ ...query, page: 2 });
  assert.deepEqual(second.items.map((item) => item.id), ['apt-3', 'apt-4']);
  assert.equal(second.items[0]._id, undefined);
  assert.deepEqual(second.summary, allToday.summary);
  const empty = await listReceptionAppointments({ ...query, state: 'COMPLETED' });
  assert.deepEqual(empty.items, []);
  assert.equal(empty.total, 0);
  assert.deepEqual(empty.summary, allToday.summary);
  const noDay = await listReceptionAppointments({ ...query, date: '2027-01-04' });
  assert.equal(noDay.summary.total, 0);
  assert.deepEqual(noDay.items, []);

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
