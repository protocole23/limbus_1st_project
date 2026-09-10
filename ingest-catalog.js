const { categoryMembers, pageWikitext, slugify, upsert, pageUrl, db } = require('./lib');

const targets = {
  identities: { category: 'Identities', table: 'identities' },
  egos: { category: 'E.G.O', table: 'egos' },
  gifts: { category: 'E.G.O Gifts', table: 'ego_gifts' }
};

function templateValue(wikitext, name) {
  const match = wikitext.match(new RegExp(`\\|\\s*${name}\\s*=\\s*([^|}\\n]+)`, 'i'));
  return match?.[1].trim();
}

function parseTier(wikitext) {
  const value = templateValue(wikitext, 'tier') || templateValue(wikitext, 'rarity');
  const number = Number(String(value || '').replace(/[^0-9]/g, '').slice(-1));
  return Number.isInteger(number) && number >= 1 && number <= 4 ? number : null;
}

async function loadSinners() {
  return (await require('../server/config/db').query('SELECT id, name FROM sinners')).rows;
}

function matchingSinner(title, sinners) {
  return sinners.find((sinner) => new RegExp(`\\b${sinner.name.replace(/[.*+?^${}()|[\\]\\\\]/g, '\\$&')}\\b`, 'i').test(title));
}

async function ingest(kind) {
  const target = targets[kind];
  if (!target) throw new Error('Usage: node scripts/ingest-catalog.js <identities|egos|gifts>');
  const pages = await categoryMembers(target.category);
  const sinners = kind === 'gifts' ? [] : await loadSinners();
  let imported = 0;
  let skipped = 0;
  for (const page of pages) {
    if (/^(Category|Template|File):/.test(page.title)) continue;
    const wikitext = await pageWikitext(page.title);
    const common = { slug: slugify(page.title), name: page.title, wiki_url: pageUrl(page.title) };
    if (kind === 'gifts') {
      await upsert('ego_gifts', { ...common, tier: parseTier(wikitext), keyword_tags: [], description: templateValue(wikitext, 'description') || '' });
    } else {
      const sinner = matchingSinner(page.title, sinners);
      // Skip instead of assigning a wrong owner when the current wiki template/title is ambiguous.
      if (!sinner) { skipped += 1; continue; }
      if (kind === 'identities') await upsert('identities', { ...common, sinner_id: sinner.id, rarity: Math.min(parseTier(wikitext) || 1, 3), keyword_tags: [] });
      else await upsert('egos', { ...common, sinner_id: sinner.id, rarity: templateValue(wikitext, 'rarity') || null, keyword_tags: [] });
    }
    imported += 1;
  }
  console.log(`Imported ${imported} ${kind} records; skipped ${skipped} ambiguous records.`);
}

if (require.main === module) ingest(process.argv[2]).catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => db.close());
module.exports = { ingest };
