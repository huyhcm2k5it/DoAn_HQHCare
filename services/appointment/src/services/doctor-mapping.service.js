const { ApiError } = require('../core/errors');

// Only book combinations backed by a continuous CatalogChanged projection.
async function resolveScheduleMapping(
  connection,
  { doctorId, serviceId },
  session,
) {
  const checkpoint = await connection
    .collection('projection_checkpoints')
    .findOne({ projectionName: 'CatalogChanged' }, { session });
  if (checkpoint?.gap !== false)
    throw new ApiError(
      503,
      'SERVICE_UNAVAILABLE',
      'Catalog synchronization is incomplete.',
    );
  const row = await connection
    .collection('catalog_projection')
    .findOne(
      { entityType: 'DOCTOR', entityId: doctorId, active: true },
      { session },
    );
  const snapshot = row?.fullSnapshot;
  const uuid =
    /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
  if (
    snapshot?.id !== doctorId ||
    snapshot?.status !== 'ACTIVE' ||
    ![snapshot?.identityUserId, snapshot?.departmentId].every(
      (value) => typeof value === 'string' && uuid.test(value),
    )
  )
    throw new ApiError(
      409,
      'CLINICAL_MAPPING_UNAVAILABLE',
      'Trusted Catalog doctor mapping is unavailable.',
    );
  const departmentId = snapshot.departmentId;
  const rows = await connection
    .collection('catalog_projection')
    .find(
      {
        $or: [
          { entityType: 'SERVICE', entityId: serviceId },
          { entityType: 'DEPARTMENT', entityId: departmentId },
        ],
        active: true,
        'fullSnapshot.status': 'ACTIVE',
      },
      { session },
    )
    .toArray();
  const service = rows.find(
    (row) => row.entityType === 'SERVICE',
  )?.fullSnapshot;
  const department = rows.find(
    (row) => row.entityType === 'DEPARTMENT',
  )?.fullSnapshot;
  if (
    department?.id !== departmentId ||
    service?.id !== serviceId ||
    service.departmentId !== departmentId
  )
    throw new ApiError(
      409,
      'SCHEDULE_CATALOG_MISMATCH',
      'An active doctor and service in the same active department are required.',
    );
  return {
    doctorUserId: snapshot.identityUserId,
    departmentId: snapshot.departmentId,
  };
}

module.exports = { resolveScheduleMapping };
