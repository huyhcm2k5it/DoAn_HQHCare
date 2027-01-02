const test = require('node:test');
const assert = require('node:assert/strict');
const { searchPatients } = require('../../services/patient/src/services/manage-patient.service');
const profile = {
  id: 'patient-1',
  fullName: 'Nguyễn An',
  birthDate: '1995-03-12',
  contactPhone: '0123456789',
  ownerUserId: 'private',
};
const input = (capabilities = ['CASHIER']) => ({
  authContext: { actorType: 'STAFF', tokenVersion: 1 },
  projection: { status: 'ACTIVE', tokenVersion: 1, capabilities },
  repository: {
    search: async (filters, page) => {
      assert.equal(filters.name, 'Nguyễn An');
      assert.equal(filters.phoneDigits, undefined);
      assert.equal(page.skip, 10);
      return { items: [profile], total: 11 };
    },
  },
  name: ' Nguyễn An ',
  scope: 'billing',
  page: 2,
  limit: 10,
});
test('cashier name search exposes only name and ID with pagination', async () => {
  assert.deepEqual(await searchPatients(input()), {
    items: [{ id: 'patient-1', fullName: 'Nguyễn An' }],
    total: 11,
  });
});
test('billing search denies patients, doctors, unrelated staff and revoked tokens', async () => {
  for (const args of [
    input([]),
    input(['RECEPTION']),
    { ...input(), authContext: { actorType: 'PATIENT', tokenVersion: 1 } },
    { ...input(), authContext: { actorType: 'DOCTOR', tokenVersion: 1 } },
    { ...input(), authContext: { actorType: 'STAFF', tokenVersion: 2 } },
  ])
    await assert.rejects(searchPatients(args), (e) => e.status === 403);
});
test('cashier cannot use reception search or phone filters', async () => {
  await assert.rejects(searchPatients({ ...input(), scope: undefined }), (e) => e.status === 403);
  for (const overrides of [
    { phone: '0123456789' },
    { query: 'Nguyễn An' },
    { name: 'a' },
    { scope: 'all' },
  ])
    await assert.rejects(searchPatients({ ...input(), ...overrides }), (e) => e.status === 400);
});
test('existing reception search keeps its response', async () => {
  assert.deepEqual(await searchPatients({ ...input(['RECEPTION']), scope: undefined }), {
    items: [profile],
    total: 11,
  });
});
