const test = require('node:test');
const assert = require('node:assert/strict');
const { withRooms } = require('../src/services/appointment-rooms');
test('rooms follow the current slot after rescheduling and tolerate unassigned rooms', async () => {
  const model = (rows) => ({
    find: ({ id }) => ({
      select: () => ({
        lean: async () => rows.filter((row) => id.$in.includes(row.id)),
      }),
    }),
  });
  const connection = {
    models: {
      Slot: model([
        { id: 'a', scheduleId: 'first' },
        { id: 'b', scheduleId: 'second' },
      ]),
      Schedule: model([
        { id: 'first', room: 'P114' },
        { id: 'second', room: 'P210' },
      ]),
    },
  };
  const visit = { id: 'appointment', slotId: 'a' };
  const [initial] = await withRooms(connection, [visit]);
  assert.equal(initial.room, 'P114');
  const [changed, missing] = await withRooms(connection, [
    { ...initial, slotId: 'b' },
    { slotId: 'unknown' },
  ]);
  assert.equal(changed.room, 'P210');
  assert.equal(missing.room, null);
});
