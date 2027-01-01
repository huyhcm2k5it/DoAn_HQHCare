import { future, needsLab, needsRx } from './scenarios.mjs';
export const day = (now = Date.now()) => new Date(now + 7 * 3600000).toISOString().slice(0, 10);
const minute = 60000;

export function freeWindow(date, rows, doctorId, room, now = Date.now()) {
  const midnight = Date.parse(date + 'T00:00:00+07:00');
  const earliest = Math.max(7 * 60, Math.ceil((now + 30 * minute - midnight) / (15 * minute)) * 15);
  for (let i = earliest; i <= 1410; i += 15) {
    const start = midnight + i * minute,
      end = start + 30 * minute;
    if (
      rows.some(
        (x) =>
          (x.doctorId === doctorId || x.room === room) &&
          Date.parse(x.startAt) < end &&
          Date.parse(x.endAt) > start,
      )
    )
      continue;
    return { startAt: new Date(start).toISOString(), endAt: new Date(end).toISOString() };
  }
  throw Error('Không đủ thời gian tạo ca ngày ' + date);
}
export async function prepare(ctx, ids, batch, opts, save) {
  const { patient, doctor, staff } = ctx;
  if (ids.every((id) => id === 'profile')) return;
  const me = await doctor.data('catalog/me');
  if (!me.id || !me.departmentId || me.status !== 'ACTIVE')
    throw Error('Thiếu bác sĩ hoạt động trong Catalog');
  const services = (await patient.catalog.services(me.departmentId)).filter(
    (x) => x.status === 'ACTIVE' && x.price?.amountVnd > 0 && x.price.itemType === 'EXAM',
  );
  const service =
    services.find((x) => x.id === (batch.serviceId || opts.service)) ??
    (!batch.serviceId && !opts.service && services[0]);
  if (!service) throw Error('Không có dịch vụ khám đã định giá trong khoa');
  if (batch.doctorId && batch.doctorId !== me.id) throw Error('Bác sĩ của batch đã thay đổi');
  batch.doctorId = me.id;
  batch.departmentId = me.departmentId;
  batch.serviceId = service.id;
  console.log(me.displayName, service.name);
  if (ids.some(needsLab)) {
    const code = batch.testCode || opts.test;
    ctx.test = (await doctor.clinical.treatment.labTests()).find(
      (x) => x.status === 'ACTIVE' && x.code === code,
    );
    if (!ctx.test?.price?.amountVnd)
      throw Error('Không có xét nghiệm đã định giá ' + code + ' • chọn --test');
    batch.testCode = code;
  }
  if (ids.some(needsRx)) {
    const code = batch.medicine || opts.medicine;
    const med = (await doctor.clinical.treatment.medicines()).find(
      (x) => x.code === code && x.status === 'ACTIVE',
    );
    const stock = (await staff.pharmacy.stock({ code })).items.find((x) => x.medicineCode === code);
    const need = ids.filter(
      (id) =>
        ['paidDrug', 'complete', 'drugFee', 'released'].includes(id) &&
        !batch.records[id]?.steps?.drugHold,
    ).length;
    if (!med?.id || !med.price?.amountVnd)
      throw Error('Kiểm tra giá thuốc ' + code + ' hoặc chọn --medicine');
    batch.medicine = ctx.medicine = code;
    if ((stock?.available ?? 0) < need) {
      if (!opts['receive-stock'] || batch.received)
        throw Error('Thiếu tồn kho ' + code + ' (cần ' + need + '), kiểm tra --receive-stock');
      console.log('Nhập kho demo', code, need);
      if (opts.apply) {
        batch.stockInput ??= { medicineId: med.id, quantity: need, batchRef: 'DEMO-' + batch.id };
        save();
        await staff.pharmacy.receiveStock(batch.stockInput, ctx.key('stock'));
        batch.received = true;
        save();
      }
    }
  }
  const today = day(),
    tomorrow = day(Date.now() + 86400000);
  const dateFor = (id) => (future(id) ? tomorrow : today);
  async function available(date) {
    const rows = await patient.appointment.listAvailable({
      date,
      doctorId: me.id,
      serviceId: service.id,
    });
    return rows.filter(
      (x) => Date.parse(x.startAt) > Date.now() + 5 * minute && x.remainingCapacity > 0,
    );
  }
  for (const date of [today, tomorrow]) {
    const pending = ids.filter((id) => dateFor(id) === date && !batch.records[id]?.steps?.slot);
    if (!pending.length) continue;
    const rows = await available(date);
    const seats = rows.reduce((n, x) => n + x.remainingCapacity, 0);
    console.log(date, 'còn', seats, 'chỗ, cần', pending.length);
    if (seats >= pending.length && (!pending.includes('moved') || rows.length > 1)) continue;
    if (!opts['create-shifts'])
      throw Error('Thiếu chỗ • chọn --create-shifts hoặc tạo ca thủ công');
    const shifts = [];
    const to = day(Date.parse(date + 'T00:00:00+07:00') + 86400000);
    for (let page = 1; ; page++) {
      const result = await staff.appointment.listSchedules({ from: date, to, page, limit: 50 });
      shifts.push(...result.items);
      if (!result.items.length || shifts.length >= result.total) break;
    }
    const room = 'DEMO-' + batch.id;
    const saved = batch.shifts[date];
    const input = saved?.input ?? {
      ...freeWindow(
        date,
        shifts,
        me.id,
        room,
        opts['shared-demo'] && day(Date.now() + 4 * 3600000) === date
          ? Date.now() + 3 * 3600000
          : Date.now(),
      ),
      room,
      doctorId: me.id,
      serviceId: service.id,
      capacityPerSlot: Math.max(2, Math.ceil(pending.length / 3)),
      slotMinutes: 10,
    };
    delete input.status;
    console.log(
      'Ca bổ sung',
      room,
      new Date(input.startAt).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' }),
    );
    if (opts.apply) {
      if (saved?.created) throw Error('Ca bổ sung đã hết chỗ hoặc hết giờ • tạo thêm ca thủ công');
      batch.shifts[date] = { input };
      save();
      const result = await staff.appointment.createSchedule(input, ctx.key('shift-' + date));
      batch.shifts[date].created = result.schedule.id;
      save();
      if (!(await available(date)).length) throw Error('Chưa đọc được ca mới');
    }
  }
  const pools = new Map();
  ctx.choose = async (id, exclude) => {
    const date = dateFor(id);
    if (!pools.has(date)) pools.set(date, available(date));
    const rows = await pools.get(date);
    const pick = rows
      .filter(
        (x) =>
          x.slotId !== exclude &&
          x.remainingCapacity > 0 &&
          Date.parse(x.startAt) > Date.now() + minute,
      )
      .sort((a, b) => a.remainingCapacity - b.remainingCapacity)
      .at(-1);
    if (!pick) throw Error('Không còn khung giờ hợp lệ');
    pick.remainingCapacity--;
    return { slotId: pick.slotId, startAt: pick.startAt };
  };
}
