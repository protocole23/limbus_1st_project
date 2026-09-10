const db = require('../config/db');

const CATALOGS = {
  sinners: { table: 'sinners', columns: 'id, slug, name, wiki_url' },
  identities: {
    table: 'identities i JOIN sinners s ON s.id = i.sinner_id',
    columns: 'i.id, i.sinner_id, i.slug, i.name, i.rarity, i.keyword_tags, i.image_url, i.wiki_url, s.name AS sinner_name'
  },
  egos: {
    table: 'egos e JOIN sinners s ON s.id = e.sinner_id',
    columns: 'e.id, e.sinner_id, e.slug, e.name, e.rarity, e.keyword_tags, e.image_url, e.wiki_url, s.name AS sinner_name'
  },
  gifts: { table: 'ego_gifts', columns: 'id, slug, name, tier, keyword_tags, description, image_url, wiki_url' }
};

function list(kind, filters = {}) {
  const config = CATALOGS[kind];
  if (!config) throw new Error('Unknown catalog');
  const clauses = [];
  const params = [];
  const add = (clause, value) => { params.push(value); clauses.push(clause.replace('?', `$${params.length}`)); };
  const prefix = kind === 'identities' ? 'i' : kind === 'egos' ? 'e' : '';

  const sinnerId = filters.sinner_id || filters.sinnerId;
  if (sinnerId && ['identities', 'egos'].includes(kind)) add(`${prefix}.sinner_id = ?`, Number(sinnerId));
  if (filters.rarity && kind === 'identities') add('i.rarity = ?', Number(filters.rarity));
  if (filters.tier && kind === 'gifts') add('tier = ?', Number(filters.tier));
  if (filters.keyword && ['identities', 'egos', 'gifts'].includes(kind)) add(`${prefix ? `${prefix}.` : ''}keyword_tags @> ?::text[]`, [filters.keyword]);

  const where = clauses.length ? ` WHERE ${clauses.join(' AND ')}` : '';
  return db.query(`SELECT ${config.columns} FROM ${config.table}${where} ORDER BY name`, params);
}

module.exports = { list };
