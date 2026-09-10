async function mountNav() {
  const root = document.querySelector('[data-nav]');
  if (!root) return;
  root.innerHTML = await (await fetch('/nav.html')).text();
  const page = location.pathname;
  root.querySelectorAll('a.nav-link').forEach((link) => link.classList.toggle('active', link.pathname === page));
}
mountNav().catch(() => {});
