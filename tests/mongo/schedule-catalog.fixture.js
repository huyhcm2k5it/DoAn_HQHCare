async function seedScheduleCatalog(connection, { doctorId, doctorUserId, serviceId, departmentId }) {
  for (const [entityType, id, extra] of [
    ['DOCTOR', doctorId, { identityUserId: doctorUserId, departmentId }],
    ['SERVICE', serviceId, { departmentId }],
    ['DEPARTMENT', departmentId, {}],
  ]) {
    await connection.collection('catalog_projection').updateOne(
      { entityKey: entityType + ':' + id },
      {
        $setOnInsert: {
          entityType, entityId: id, active: true, entityVersion: 1,
          fullSnapshot: { id, ...extra, status: 'ACTIVE' },
        },
      },
      { upsert: true },
    );
  }
  await connection.collection('projection_checkpoints').updateOne(
    { projectionName: 'CatalogChanged' },
    { $setOnInsert: { gap: false, streamSequence: 3, lastCheckpointAt: new Date() } },
    { upsert: true },
  );
}

module.exports = { seedScheduleCatalog };
