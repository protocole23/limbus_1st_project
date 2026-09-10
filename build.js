const content = document.getElementById('content');
const shareId = new URLSearchParams(location.search).get('share');
async function init() {
  if (!/^[A-Za-z0-9_-]{8}$/.test(shareId || '')) throw new Error('유효한 공유 ID가 아닙니다.');
  const build = await api(`/builds/${shareId}`);
  const url = `${location.origin}/build.html?share=${build.share_id}`;
  content.innerHTML = `<div class="flex flex-wrap justify-between gap-3"><div><h1 class="font-serif text-3xl text-stone-100">${text(build.title)}</h1><p class="mt-2 whitespace-pre-wrap">${text(build.description)}</p></div><button id="copy" class="border gold-rule h-fit px-3 py-2 text-sm text-[#e6c37a]">공유 링크 복사</button></div>${build.formation_code ? `<div class="mt-6"><h2 class="text-sm text-[#e6c37a]">포메이션 코드</h2><pre class="mt-2 overflow-auto bg-black/25 p-3 text-xs">${text(build.formation_code)}</pre></div>` : ''}<h2 class="font-serif text-xl text-stone-100 mt-7">구성</h2><div class="mt-3 space-y-2">${build.slots.map((slot, i) => `<div class="border gold-rule px-3 py-2 text-sm">${i + 1}. ${text(slot.sinner_name || '')} ${text(slot.identity_name || '')}${slot.ego_name ? ` · EGO ${text(slot.ego_name)}` : ''}${slot.gift_name ? ` · Gift ${text(slot.gift_name)}` : ''}${slot.notes ? `<p class="text-stone-400 mt-1">${text(slot.notes)}</p>` : ''}</div>`).join('') || '<p>등록된 슬롯이 없습니다.</p>'}</div>`;
  document.getElementById('copy').addEventListener('click', async () => { await navigator.clipboard.writeText(url); document.getElementById('copy').textContent = '복사됨'; });
}
init().catch((error) => { content.textContent = error.message; });
