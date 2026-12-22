import { h, api, card, pageHead, badge, errorBox, bar, when, toast, tone } from '../ui.js';

const KINDS = { website: 'Website scan', url: 'Link check', email: 'Email check' };

function row(item, onDelete) {
  const target = item.kind === 'website'
    ? h('a', { href: `#/scan/${item.id}` }, item.target)
    : h('span', {}, item.target);
  const result = item.kind === 'website' ? badge(`${item.verdict} · ${item.score}`, tone(item.score))
    : item.kind === 'email' ? badge(item.score ? `${item.score} breaches` : 'clear', item.score ? 'medium' : 'ok')
      : badge(item.verdict, item.verdict === 'dangerous' ? 'critical' : item.verdict === 'suspicious' ? 'medium' : 'ok');
  return h('tr', {}, h('td', {}, KINDS[item.kind]), h('td', { class: 'break' }, target), h('td', {}, result),
    h('td', { class: 'muted' }, when(item.created_at)),
    onDelete && h('td', {}, h('button', { class: 'btn ghost small', type: 'button', 'aria-label': `Delete ${item.target}`, onclick: () => onDelete(item) }, 'Delete')));
}

const table = (items, onDelete) => h('div', { class: 'scroll' }, h('table', {},
  h('thead', {}, h('tr', {}, ['Type', 'Target', 'Result', 'When'].map((t) => h('th', {}, t)), onDelete && h('th', {}, ''))),
  h('tbody', {}, items.map((i) => row(i, onDelete)))));

const TOOLS = [
  ['scan', 'Website scanner', 'Grade a site’s HTTPS, headers, cookies and DNS, with copy-paste fixes.'],
  ['link', 'Link analyzer', 'See why a link looks like phishing, without opening it.'],
  ['email', 'Email breach check', 'Find public breaches that include your address.'],
  ['password', 'Password lab', 'Test strength and leaks, or generate a strong one.'],
  ['headers', 'Email header analyzer', 'Spot spoofed senders from raw email headers.'],
];

export function overview(root) {
  const body = h('div', {});
  root.append(pageHead('Security overview', 'Your checks at a glance. Everything is stored on this computer only.'), body);
  api('/stats').then(async (s) => {
    const recent = await api('/history');
    const stat = (label, value) => card(null, h('p', { class: 'muted' }, label), h('p', { class: 'stat' }, value));
    body.replaceChildren(
      h('div', { class: 'grid four' },
        stat('Total checks', s.total), stat('Website scans', s.counts.website || 0),
        stat('Average site score', s.average_website_score ?? '—'), stat('Links analyzed', s.counts.url || 0)),
      h('div', { class: 'grid three' }, TOOLS.map(([id, name, text]) =>
        h('a', { class: 'card tool', href: `#/${id}` }, h('h2', {}, name), h('p', { class: 'muted' }, text)))),
      s.recent_websites.length > 0 ? card('Recent website scores', s.recent_websites.slice(-8).map((w) =>
        h('div', { class: 'meter' }, h('div', { class: 'row between' }, h('a', { href: `#/scan/${w.id}`, class: 'break' }, w.target), h('b', {}, w.score)), bar(w.score)))) : '',
      card('Recent activity', recent.length ? table(recent.slice(0, 8)) : h('p', { class: 'muted' }, 'Nothing yet. Pick a tool above to run your first check.')));
  }).catch((e) => body.replaceChildren(errorBox(e.message)));
}

export function history(root) {
  const body = h('div', {});
  const search = h('input', { type: 'search', placeholder: 'Search targets', 'aria-label': 'Search targets' });
  const kind = h('select', { 'aria-label': 'Filter by type' }, h('option', { value: '' }, 'All types'),
    Object.entries(KINDS).map(([v, t]) => h('option', { value: v }, t)));
  let sequence = 0, delay;

  async function load() {
    const mine = ++sequence;
    try {
      const items = await api(`/history?${new URLSearchParams({ kind: kind.value, q: search.value })}`);
      if (mine !== sequence) return;
      body.replaceChildren(items.length ? table(items, async (item) => {
        await api(`/history/${item.id}`, { method: 'DELETE' }).catch((e) => toast(e.message));
        load();
      }) : h('p', { class: 'muted' }, 'No matching entries.'));
    } catch (e) { body.replaceChildren(errorBox(e.message)); }
  }

  const clear = h('button', { class: 'btn danger', type: 'button', onclick: async () => {
    if (!confirm('Delete all history? This cannot be undone.')) return;
    await api('/history', { method: 'DELETE' }).catch((e) => toast(e.message));
    load();
  } }, 'Clear all');
  search.addEventListener('input', () => { clearTimeout(delay); delay = setTimeout(load, 200); });
  kind.addEventListener('change', load);
  root.append(pageHead('History', 'Saved on this computer. Query strings are removed and email addresses are masked.'),
    card(null, h('div', { class: 'row wrap' }, search, kind, clear), body));
  load();
}
