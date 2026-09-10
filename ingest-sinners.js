const { categoryMembers, slugify, upsert, pageUrl, db } = require('./lib');

async function main() {
  const pages = await categoryMembers('Sinners');
  for (const page of pages) {
    if (/^Category:|Template:/.test(page.title)) continue;
    await upsert('sinners', { slug: slugify(page.title), name: page.title, wiki_url: pageUrl(page.title) });
  }
  console.log(`Upserted ${pages.length} entries from Category:Sinners.`);
}
main().catch((error) => { console.error(error); process.exitCode = 1; }).finally(() => db.close());
