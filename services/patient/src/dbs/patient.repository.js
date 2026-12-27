const { patientDto } = require('../services/patient-dto');
function createPatientsRepository(Patient) {
  return {
    async listOwned(ownerUserId, { skip, limit }) {
      const filter = { ownerUserId, active: { $ne: false } };
      const [items, total] = await Promise.all([
        Patient.find(filter)
          .sort({ createdAt: -1, id: 1 })
          .skip(skip)
          .limit(limit)
          .lean(),
        Patient.countDocuments(filter),
      ]);
      return { items: items.map(patientDto), total };
    },
    async findById(patientId) {
      const patient = await Patient.findOne({
        id: patientId,
        active: { $ne: false },
      }).lean();
      if (!patient) return null;
      return patientDto(patient);
    },

    async findOwned(patientId, ownerUserId) {
      const patient = await Patient.findOne({
        id: patientId,
        ownerUserId,
        active: { $ne: false },
      }).lean();
      if (!patient) return null;
      return patientDto(patient);
    },

    async search({ q, name, phoneDigits }, { skip, limit }) {
      const literal = (query) =>
        new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'i');
      const filter = { active: { $ne: false } };
      // Stored numbers may include Vietnamese country codes and formatting.
      const phone =
        phoneDigits &&
        new RegExp(
          phoneDigits.split('').join('[\\s.()-]*').replace(/^0/, '(?:0|\\+84)'),
        );
      if (q) {
        const pattern = literal(q);
        filter.$or = [{ id: pattern }, { fullName: pattern }];
        if (phone) filter.$or.push({ contactPhone: phone });
      } else {
        if (name) filter.fullName = literal(name);
        if (phone) filter.contactPhone = phone;
      }
      const [items, total] = await Promise.all([
        Patient.find(filter)
          .sort({ fullName: 1, id: 1 })
          .skip(skip)
          .limit(limit)
          .lean(),
        Patient.countDocuments(filter),
      ]);
      return {
        items: items.map(patientDto),
        total,
      };
    },
  };
}
module.exports = { createPatientsRepository };
