require('dotenv').config();
const fs = require('fs/promises');
const path = require('path');
const { db } = require('./lib');

async function main() {
  await db.query('CREATE TABLE IF NOT EXISTS schema_migrations (filename TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW())');
  const applied = new Set((await db.query('SELECT filename FROM schema_migrations')).rows.map((row) => row.filename));
  const directory = path.join(__dirname, '..', 'migrations');
  for (const filename of (await fs.readdir(directory)).filter((name) => name.endsWith('.sql')).sort()) {
    if (applied.has(filename)) continue;
    const sql = await fs.readFile(path.join(directory, filename), 'utf8');
    await db.query(sql);
    await db.query('INSERT INTO schema_migrations (filename) VALUES ($1)', [filename]);
    console.log(`Applied ${filename}`);
  }
}
main().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => db.close());
