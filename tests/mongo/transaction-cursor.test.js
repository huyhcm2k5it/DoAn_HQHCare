const { test, before, after } = require('node:test');
const assert = require('node:assert/strict');
const mongoose = require('mongoose');
const { MongoMemoryReplSet } = require('mongodb-memory-server');
const { withMongoTransaction } = require('../../mongo/transaction');

let server, connection;
before(async () => {
  server = await MongoMemoryReplSet.create({ binary: { version: '8.0.16' }, replSet: { count: 1 } });
  connection = await mongoose.createConnection(server.getUri(), {
    dbName: 'transaction_cursor_regression', autoCreate: false, autoIndex: false,
    monitorCommands: true, runtimeAdapters: { os: require('node:os') },
  }).asPromise();
  await connection.db.createCollection('rows');
  await connection.collection('rows').insertMany(Array.from({ length: 7 }, (_, n) => ({ n })));
}, { timeout: 120000 });
after(async () => { await connection?.close(); await server?.stop(); });

test('transaction reads every cursor batch without maxTimeMS on ordinary getMore', async () => {
  const commands = [];
  const client = connection.getClient();
  const observe = ({ commandName, command }) => {
    if (commandName === 'getMore') commands.push(command);
  };
  client.on('commandStarted', observe);
  try {
    const result = await withMongoTransaction(connection, async (session) => {
      const rows = await connection.collection('rows').find({}, { session, batchSize: 2 }).toArray();
      await connection.collection('rows').updateOne({ n: 0 }, { $set: { committed: true } }, { session });
      return rows.map(r => r.n);
    });
    assert.deepEqual(result, [0, 1, 2, 3, 4, 5, 6]);
    assert.ok(commands.length >= 3, 'exercise getMore beyond the first batch');
    for (const command of commands) assert.equal(command.maxTimeMS, undefined);
    assert.equal((await connection.collection('rows').findOne({ n: 0 })).committed, true);
  } finally { client.removeListener('commandStarted', observe); }
});

test('failure after multi-batch reads still rolls back the transaction', async () => {
  await assert.rejects(withMongoTransaction(connection, async (session) => {
    await connection.collection('rows').find({}, { session, batchSize: 2 }).toArray();
    await connection.collection('rows').updateOne({ n: 1 }, { $set: { unexpected: true } }, { session });
    throw new Error('intentional rollback');
  }), /intentional rollback/);
  assert.equal((await connection.collection('rows').findOne({ n: 1 })).unexpected, undefined);
});
