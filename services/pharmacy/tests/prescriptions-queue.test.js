const test = require('node:test');
const assert = require('node:assert/strict');
const { listPrescriptions } = require('../src/services/prescriptions.service');

function stubConnection(capture) {
  return {
    collection(name) {
      assert.equal(name, 'prescription_projection');
      return {
        aggregate(pipeline) {
          capture.pipeline = pipeline;
          return {
            async toArray() {
              return [{ items: [], total: [] }];
            },
          };
        },
      };
    },
  };
}

test('listPrescriptions validates scope and holdState query options', async () => {
  const capture = {};
  const connection = stubConnection(capture);
  await assert.rejects(
    () => listPrescriptions({ connection, scope: 'invalid' }),
    (err) => err.status === 400 && err.code === 'VALIDATION_ERROR',
  );
  await assert.rejects(
    () => listPrescriptions({ connection, holdState: 'UNKNOWN_STATE' }),
    (err) => err.status === 400 && err.code === 'VALIDATION_ERROR',
  );
});

test('listPrescriptions builds pending pipeline with medication_holds lookup and optional holdState filter', async () => {
  const capture = {};
  const connection = stubConnection(capture);
  const res = await listPrescriptions({
    connection,
    page: 2,
    limit: 10,
    holdState: 'COMMITTED',
  });
  assert.deepEqual(res, { items: [], total: 0 });
  const stages = capture.pipeline;
  assert.ok(
    stages.some(
      (s) => s.$match && s.$match.dispenses && s.$match.dispenses.$size === 0,
    ),
  );
  assert.ok(
    stages.some((s) => s.$lookup && s.$lookup.from === 'medication_holds'),
  );
  assert.ok(
    stages.some((s) => s.$match && s.$match.latestHoldState === 'COMMITTED'),
  );
  assert.ok(stages.some((s) => s.$sort && s.$sort.finalizedAt === 1));
});

test('listPrescriptions builds dispensed pipeline sorted by dispensedAt descending', async () => {
  const capture = {};
  const connection = stubConnection(capture);
  await listPrescriptions({ connection, scope: 'dispensed' });
  const stages = capture.pipeline;
  assert.ok(
    stages.some(
      (s) =>
        s.$match && s.$match['dispenses.0'] && s.$match['dispenses.0'].$exists,
    ),
  );
  assert.ok(stages.some((s) => s.$sort && s.$sort.dispensedAt === -1));
});
