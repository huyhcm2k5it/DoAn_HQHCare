const test = require('node:test');
const assert = require('node:assert/strict');
const {
  listReceptionAppointments,
} = require('../src/services/appointments.service.js');

const receptionAuth = {
  userId: '00000000-0000-4000-8000-000000000999',
  actorType: 'STAFF',
  capabilities: ['RECEPTION'],
};

test('listReceptionAppointments rejects callers without RECEPTION capability', async () => {
  const connection = {};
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
  const connection = {};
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
