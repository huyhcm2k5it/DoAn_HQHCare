const {
  getSlotModel,
  getScheduleModel,
} = require('../models/appointment.model.js');

async function withRooms(connection, appointments) {
  if (!appointments.length) return [];
  const slots = await getSlotModel(connection)
    .find({ id: { $in: appointments.map((a) => a.slotId) } })
    .select('id scheduleId')
    .lean();
  const schedules = await getScheduleModel(connection)
    .find({ id: { $in: slots.map((s) => s.scheduleId) } })
    .select('id room')
    .lean();
  const rooms = new Map(schedules.map((s) => [s.id, s.room?.trim() || null]));
  const bySlot = new Map(slots.map((s) => [s.id, rooms.get(s.scheduleId)]));
  return appointments.map((a) => ({
    ...a,
    room: bySlot.get(a.slotId) ?? null,
  }));
}
module.exports = { withRooms };
