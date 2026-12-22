import { h, api } from './ui.js';
import { overview, history } from './views/dashboard.js';
import { scanner } from './views/scanner.js';
import { link, email, password, headers } from './views/tools.js';

const ROUTES = [
  ['overview', 'Overview', overview],
  ['scan', 'Website scanner', scanner],
  ['link', 'Link analyzer', link],
  ['email', 'Email breach check', email],
  ['password', 'Password lab', password],
  ['headers', 'Email header analyzer', headers],
  ['history', 'History', history],
];

const nav = document.getElementById('nav');
const main = document.getElementById('main');
let leave = null;

nav.append(...ROUTES.map(([id, label]) => h('a', { href: `#/${id}`, 'data-id': id }, label)));

async function route() {
  const [id, arg] = location.hash.replace(/^#\//, '').split('/');
  const [current, label, view] = ROUTES.find((r) => r[0] === id) || ROUTES[0];
  leave?.();
  leave = null;
  nav.querySelectorAll('a').forEach((a) => {
    if (a.dataset.id === current) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
  document.title = `${label} · CyberGuardX`;
  const root = h('div', { class: 'view' });
  main.replaceChildren(root);
  leave = view(root, arg);
  window.scrollTo(0, 0);
}

document.getElementById('theme').addEventListener('click', () => {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  root.dataset.theme = dark ? 'light' : 'dark';
  try { localStorage.setItem('cgx-theme', root.dataset.theme); } catch { /* ignore */ }
});

api('/health').then((d) => { document.getElementById('version').textContent = `Version ${d.version}`; }).catch(() => {});
window.addEventListener('hashchange', route);
route();
