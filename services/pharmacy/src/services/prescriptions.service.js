const {
  loadMedicationHold,
  replaceMedicationHold,
  hydrateMedicationHold,
} = require('./medication-hold.repository');
const { uuid, integer, staffAccess, failure } = require('./common');
const { prescriptionLines } = require('./prescription-projection.service');

const QUEUE_SCOPES = new Set(['pending', 'dispensed']);
const QUEUE_HOLD_STATES = new Set([
  'NOT_HELD',
  'HELD',
  'SETTLEMENT_LOCKED',
  'COMMITTED',
  'RELEASED',
  'EXPIRED',
  'DISPENSED',
]);

async function listPrescriptions({
  connection,
  page = 1,
  limit = 20,
  scope = 'pending',
  holdState,
}) {
  integer(page, 'page');
  integer(limit, 'limit', 100);
  if (typeof scope !== 'string' || !QUEUE_SCOPES.has(scope))
    throw failure(
      400,
      'VALIDATION_ERROR',
      'scope must be pending or dispensed.',
    );
  if (
    holdState !== undefined &&
    holdState !== '' &&
    (typeof holdState !== 'string' || !QUEUE_HOLD_STATES.has(holdState))
  )
    throw failure(400, 'VALIDATION_ERROR', 'holdState is invalid.');
  const pipeline = [
    {
      $match: {
        $or: [
          { state: 'FINAL' },
          { state: { $exists: false }, sourceEventId: { $exists: true } },
        ],
      },
    },
    { $sort: { revision: -1 } },
    { $group: { _id: '$prescriptionId', prescription: { $first: '$$ROOT' } } },
    { $replaceRoot: { newRoot: '$prescription' } },
    {
      $lookup: {
        from: 'dispenses',
        localField: 'prescriptionId',
        foreignField: 'prescriptionId',
        as: 'dispenses',
      },
    },
    {
      $match:
        scope === 'dispensed'
          ? { 'dispenses.0': { $exists: true } }
          : { dispenses: { $size: 0 } },
    },
    {
      $lookup: {
        from: 'medication_holds',
        let: { pid: '$prescriptionId', rev: '$revision' },
        pipeline: [
          {
            $match: {
              $expr: {
                $and: [
                  { $eq: ['$prescriptionId', '$$pid'] },
                  { $eq: ['$revision', '$$rev'] },
                ],
              },
            },
          },
          { $sort: { attemptNo: -1, version: -1 } },
          { $limit: 1 },
          { $project: { _id: 0, status: 1, expiresAt: 1 } },
        ],
        as: 'latestHolds',
      },
    },
    {
      $set: {
        id: '$prescriptionId',
        itemsSnapshot: { $ifNull: ['$linesSnapshot', '$itemsSnapshot'] },
        latestHoldState: {
          $cond: [
            { $gt: [{ $size: '$dispenses' }, 0] },
            'DISPENSED',
            {
              $ifNull: [
                { $arrayElemAt: ['$latestHolds.status', 0] },
                'NOT_HELD',
              ],
            },
          ],
        },
        holdExpiresAt: {
          $cond: [
            {
              $and: [
                { $eq: [{ $size: '$dispenses' }, 0] },
                {
                  $eq: [{ $arrayElemAt: ['$latestHolds.status', 0] }, 'HELD'],
                },
              ],
            },
            {
              $ifNull: [{ $arrayElemAt: ['$latestHolds.expiresAt', 0] }, null],
            },
            null,
          ],
        },
        dispensedAt: {
          $ifNull: [{ $arrayElemAt: ['$dispenses.dispensedAt', 0] }, null],
        },
      },
    },
    {
      $project: {
        _id: 0,
        dispenses: 0,
        latestHolds: 0,
        payloadHash: 0,
      },
    },
    {
      $lookup: {
        from: 'inbox',
        localField: 'sourceEventId',
        foreignField: 'message_id',
        as: 'delivery',
      },
    },
    {
      $set: {
        finalizedAt: {
          $ifNull: [
            { $arrayElemAt: ['$delivery.result.finalizedAt', 0] },
            '$finalizedAt',
          ],
        },
        state: 'FINAL',
      },
    },
    { $project: { delivery: 0 } },
    ...(holdState ? [{ $match: { latestHoldState: holdState } }] : []),
    {
      $sort:
        scope === 'dispensed'
          ? { dispensedAt: -1, prescriptionId: 1 }
          : { finalizedAt: 1, prescriptionId: 1 },
    },
    {
      $facet: {
        items: [{ $skip: (page - 1) * limit }, { $limit: limit }],
        total: [{ $count: 'count' }],
      },
    },
  ];
  const [result] = await connection
    .collection('prescription_projection')
    .aggregate(pipeline)
    .toArray();
  return { items: result?.items || [], total: result?.total?.[0]?.count || 0 };
}
async function prescriptionDetail({
  connection,
  prescriptionId,
  revision,
  holdId,
  authContext,
}) {
  uuid(prescriptionId);
  if (revision != null) integer(revision, 'revision');
  if (holdId != null) uuid(holdId, 'holdId');
  const prescription = await connection
    .collection('prescription_projection')
    .find({
      prescriptionId,
      ...(revision ? { revision } : {}),
    })
    .sort({ revision: -1 })
    .limit(1)
    .next();
  if (!prescription)
    throw failure(
      503,
      'SERVICE_UNAVAILABLE',
      'Prescription projection is unavailable.',
    );
  if (authContext.actorType === 'PATIENT') {
    const access = await connection
      .collection('patient_access_projection')
      .findOne({
        patientId: prescription.patientId,
        ownerUserId: authContext.userId,
        active: true,
      });
    if (!access) throw failure(404, 'NOT_FOUND', 'Prescription not found.');
  } else {
    await staffAccess(
      connection,
      authContext.userId,
      undefined,
      authContext.tokenVersion,
    );
  }
  const query = {
    prescriptionId,
    revision: prescription.revision,
    ...(holdId ? { id: holdId } : {}),
  };
  const holdRows = await connection
    .collection('medication_holds')
    .find(query)
    .toArray();
  if (holdId && !holdRows.length)
    throw failure(
      404,
      'NOT_FOUND',
      'Hold not found for this prescription revision.',
    );
  const holds = await Promise.all(
    holdRows.map((row) => hydrateMedicationHold(connection, row)),
  );
  const hold = holds[0];
  const dispense = hold
    ? await connection
        .collection('dispenses')
        .findOne(
          { holdId: hold.id },
          { projection: { dispensedAt: 1, holdId: 1 } },
        )
    : null;
  const minimal = {
    prescriptionId,
    revision: prescription.revision,
    latestHoldState: dispense ? 'DISPENSED' : hold?.status || 'NOT_HELD',
    dispensedAt: dispense?.dispensedAt ?? hold?.dispensedAt ?? null,
  };
  if (authContext.actorType === 'PATIENT')
    return { ...minimal, view: 'PATIENT_STATUS' };
  const lines = prescriptionLines(prescription);
  const codes = lines.map((item) => item.medicineCode);
  const medicine = await connection
    .collection('catalog_projection')
    .find({
      entityType: 'MEDICINE',
      'fullSnapshot.code': { $in: codes },
    })
    .toArray();
  const stock = await connection
    .collection('inventory')
    .find(
      { medicineId: { $in: medicine.map((m) => m.entityId) } },
      { projection: { _id: 0 } },
    )
    .toArray();
  return {
    ...minimal,
    view: 'PHARMACY',
    prescription: {
      id: prescriptionId,
      prescriptionId,
      revision: prescription.revision,
      patientId: prescription.patientId,
      visitId: prescription.visitId,
      state: 'FINAL',
      itemsSnapshot: lines,
    },
    stock: stock.map((row) => {
      const snapshot = medicine.find(
        (item) => item.entityId === row.medicineId,
      )?.fullSnapshot;
      return {
        ...row,
        medicineCode: snapshot?.code,
        name: snapshot?.name,
        available: row.onHand - row.reserved,
      };
    }),
    holds: holds.map((h) => ({
      id: h.id,
      prescriptionId,
      revision: h.revision,
      attemptNo: h.attemptNo,
      status: dispense && dispense.holdId === h.id ? 'DISPENSED' : h.status,
      version: h.version,
      expiresAt: h.expiresAt,
      chargeId: h.chargeId,
      chargeSync: h.chargeSync,
      settlementState: h.settlementState,
      amountVnd: h.amountVnd,
    })),
  };
}
module.exports = { listPrescriptions, prescriptionDetail };
