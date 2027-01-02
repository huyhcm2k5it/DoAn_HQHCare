/** The callback may be retried. Use its session for every local operation. */
async function withMongoTransaction(connection, work) {
  return connection.transaction(work, {
    readConcern: { level: 'snapshot' },
    writeConcern: { w: 'majority' },
    readPreference: 'primary',
    maxCommitTimeMS: 5000,
    // Do not enable transaction-wide CSOT with the current driver: it adds
    // maxTimeMS to non-tailable getMore commands and breaks multi-batch reads.
    // Keep the commit limit; connection socket/server limits remain in effect.
  });
}

module.exports = { withMongoTransaction };
