/* Shared wiki.gg ingestion helpers. Data is retained with attribution under CC BY-SA 4.0. */
const db = require('../server/config/db');

const WIKI_API = 'https://limbuscompany.wiki.gg/api.php';

async function wikiRequest(params) {
  const url = new URL(WIKI_API);
  url.search = new URLSearchParams({ format: 'json', origin: '*', ...params });
  const response = await fetch(url, { headers: { 'User-Agent': 'LimbusMirrorGuide/1.0 (fan project)' } });
  if (!response.ok) throw new Error(`wiki.gg request failed: ${response.status}`);
  return response.json();
}

async function categoryMembers(category, type = 'page') {
  const members = [];
  let cmcontinue;
  do {
    const data = await wikiRequest({ action: 'query', list: 'categorymembers', cmtitle: `Category:${category}`, cmtype: type, cmlimit: '500', cmcontinue });
    members.push(...(data.query?.categorymembers || []));
    cmcontinue = data.continue?.cmcontinue;
  } while (cmcontinue);
  return members;
}

async function pageWikitext(title) {
  const data = await wikiRequest({ action: 'parse', page: title, prop: 'wikitext' });
  return data.parse?.wikitext?.['*'] || '';
}

function slugify(value) {
  return value.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '');
}

async function upsert(table, data, conflict = 'slug') {
  const keys = Object.keys(data);
  const values = Object.values(data);
  const assignments = keys.filter((key) => key !== conflict).map((key) => `${key} = EXCLUDED.${key}`).join(', ');
  const query = `INSERT INTO ${table} (${keys.join(', ')}) VALUES (${keys.map((_, i) => `$${i + 1}`).join(', ')})
    ON CONFLICT (${conflict}) DO UPDATE SET ${assignments}, updated_at = NOW() RETURNING *`;
  return (await db.query(query, values)).rows[0];
}

function pageUrl(title) {
  return `https://limbuscompany.wiki.gg/wiki/${encodeURIComponent(title.replaceAll(' ', '_'))}`;
}

module.exports = { WIKI_API, wikiRequest, categoryMembers, pageWikitext, slugify, upsert, pageUrl, db };
