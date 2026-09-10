require('dotenv').config();
const { upsert, db } = require('./lib');

async function main() {
  const sinners = await Promise.all([
    ['yi-sang', 'Yi Sang'], ['faust', 'Faust'], ['don-quixote', 'Don Quixote'], ['ryoshu', 'Ryōshū'],
    ['meursault', 'Meursault'], ['hong-lu', 'Hong Lu'], ['heathcliff', 'Heathcliff'], ['ishmael', 'Ishmael'],
    ['rodion', 'Rodion'], ['sinclair', 'Sinclair'], ['outis', 'Outis'], ['gregor', 'Gregor']
  ].map(([slug, name]) => upsert('sinners', { slug, name })));
  const [burnGift, bleedGift, ruptureGift] = await Promise.all([
    upsert('ego_gifts', { slug: 'sample-combustible', name: 'Combustible Bottle', tier: 1, keyword_tags: ['Burn'], description: 'Sample seed; replace through wiki ingestion.' }),
    upsert('ego_gifts', { slug: 'sample-bloodstained', name: 'Bloodstained Blade', tier: 1, keyword_tags: ['Bleed'], description: 'Sample seed; replace through wiki ingestion.' }),
    upsert('ego_gifts', { slug: 'sample-talisman', name: 'Talisman Bundle', tier: 1, keyword_tags: ['Rupture'], description: 'Sample seed; replace through wiki ingestion.' })
  ]);
  const client = await db.connect();
  try {
    await client.query('BEGIN');
    for (const [keyword, gift] of [['Burn', burnGift], ['Bleed', bleedGift], ['Rupture', ruptureGift]]) {
      await client.query(`INSERT INTO keyword_gift_priority (keyword, gift_id, priority_rank, rationale)
        VALUES ($1, $2, 1, 'Initial sample recommendation; verify against the current mirror dungeon.')
        ON CONFLICT (keyword, gift_id) DO UPDATE SET rationale = EXCLUDED.rationale`, [keyword, gift.id]);
    }
    await client.query(`INSERT INTO floor_packs (floor_number, pack_name, description)
      VALUES (1, 'Sample pack', 'Initial seed data. Replace with verified current-game pack data.')
      ON CONFLICT (floor_number, pack_name) DO NOTHING`);
    await client.query('COMMIT');
  } catch (error) { await client.query('ROLLBACK'); throw error; } finally { client.release(); }
  console.log(`Seeded ${sinners.length} sinners and sample guide records.`);
}
main().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => db.close());
