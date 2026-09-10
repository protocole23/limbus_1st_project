const db = require('../config/db');

async function getByShareId(shareId) {
  const buildResult = await db.query('SELECT * FROM builds WHERE share_id = $1', [shareId]);
  if (!buildResult.rowCount) return null;
  const build = buildResult.rows[0];
  const slots = await db.query(`
    SELECT bs.*, s.name AS sinner_name, i.name AS identity_name, e.name AS ego_name, g.name AS gift_name
    FROM build_slots bs
    LEFT JOIN sinners s ON s.id = bs.sinner_id
    LEFT JOIN identities i ON i.id = bs.identity_id
    LEFT JOIN egos e ON e.id = bs.ego_id
    LEFT JOIN ego_gifts g ON g.id = bs.gift_id
    WHERE bs.build_id = $1 ORDER BY bs.slot_order`, [build.id]);
  return { ...build, slots: slots.rows };
}

async function create({ shareId, title, description = '', formationCode = null, slots = [] }) {
  const client = await db.connect();
  try {
    await client.query('BEGIN');
    const result = await client.query(
      'INSERT INTO builds (share_id, title, description, formation_code) VALUES ($1, $2, $3, $4) RETURNING *',
      [shareId, title, description, formationCode]
    );
    await replaceSlots(client, result.rows[0].id, slots);
    await client.query('COMMIT');
    return getByShareId(shareId);
  } catch (error) {
    await client.query('ROLLBACK');
    throw error;
  } finally {
    client.release();
  }
}

async function update(shareId, { title, description, formationCode, slots }) {
  const client = await db.connect();
  try {
    await client.query('BEGIN');
    const result = await client.query(`UPDATE builds SET title = $2, description = $3, formation_code = $4,
      updated_at = NOW() WHERE share_id = $1 RETURNING id`, [shareId, title, description || '', formationCode || null]);
    if (!result.rowCount) return null;
    await replaceSlots(client, result.rows[0].id, slots || []);
    await client.query('COMMIT');
    return getByShareId(shareId);
  } catch (error) {
    await client.query('ROLLBACK');
    throw error;
  } finally {
    client.release();
  }
}

async function replaceSlots(client, buildId, slots) {
  await client.query('DELETE FROM build_slots WHERE build_id = $1', [buildId]);
  for (const [index, slot] of slots.entries()) {
    await client.query(`INSERT INTO build_slots (build_id, slot_order, sinner_id, identity_id, ego_id, gift_id, notes)
      VALUES ($1, $2, $3, $4, $5, $6, $7)`, [
      buildId, index + 1, slot.sinnerId || null, slot.identityId || null, slot.egoId || null, slot.giftId || null, slot.notes || ''
    ]);
  }
}

module.exports = { getByShareId, create, update };
