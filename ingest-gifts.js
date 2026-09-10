const { ingest } = require('./ingest-catalog');
const { db } = require('./lib');
ingest('gifts').catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => db.close());
