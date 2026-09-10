const db = require('../config/db');

function listFloorPacks() {
  return db.query('SELECT * FROM floor_packs ORDER BY floor_number, pack_name');
}

function listPriorities({ keyword } = {}) {
  const values = [];
  const clauses = [];
  if (keyword) { values.push(keyword); clauses.push(`kgp.keyword = $${values.length}`); }
  const where = clauses.length ? `WHERE ${clauses.join(' AND ')}` : '';
  return db.query(`SELECT kgp.*, g.name AS gift_name, g.tier AS gift_tier, g.description AS gift_description
    FROM keyword_gift_priority kgp JOIN ego_gifts g ON g.id = kgp.gift_id ${where}
    ORDER BY kgp.keyword, kgp.priority_rank`, values);
}

module.exports = { listFloorPacks, listPriorities };
