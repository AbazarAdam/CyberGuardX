import { h, api, card, pageHead, badge, list, gauge, copy, form, submit } from '../ui.js';

const verdictTone = { dangerous: 'critical', suspicious: 'medium', 'low risk': 'ok' };

const signalList = (signals) => signals.length
  ? h('ul', { class: 'signals' }, signals.map((s) => h('li', {}, h('b', {}, `+${s.weight}`),
      h('div', {}, h('strong', {}, s.title), h('p', { class: 'muted' }, s.detail)))))
  : h('p', {}, 'No warning signs found.');

export function link(root) {
  const out = h('div', { 'aria-live': 'polite' });
  const input = h('input', { type: 'text', id: 'link', placeholder: 'http://paypa1-secure-login.example.top/verify', autocomplete: 'off', spellcheck: 'false' });
  const run = async () => {
    const r = await api('/url', { method: 'POST', body: { url: input.value } });
    out.replaceChildren(
      card(null, h('div', { class: 'score-head' }, gauge(r.score, String(r.score), 'risk score', false),
        h('div', {}, badge(r.verdict, verdictTone[r.verdict]), h('h2', { class: 'break' }, r.host),
          h('p', { class: 'muted' }, `Registered domain: ${r.domain}${r.official ? ' (known official domain)' : ''}`), list(r.advice)))),
      card('Why this score', signalList(r.signals)));
  };
  root.append(
    pageHead('Link analyzer', 'Check a suspicious link without opening it. The analysis runs entirely on your computer.'),
    card(null, form(run, out, h('label', { for: 'link' }, 'Link to check'), h('div', { class: 'row' }, input, submit('Analyze link')))),
    out);
}

export function email(root) {
  const out = h('div', { 'aria-live': 'polite' });
  const input = h('input', { type: 'email', id: 'email', placeholder: 'you@yourdomain.com', autocomplete: 'email' });
  const consent = h('input', { type: 'checkbox' });
  const run = async () => {
    const r = await api('/email', { method: 'POST', body: { email: input.value, consent: consent.checked } });
    out.replaceChildren(
      card(null, badge(r.breached ? `${r.count} breach${r.count === 1 ? '' : 'es'}` : 'none found', r.risk === 'high' ? 'critical' : r.risk === 'medium' ? 'medium' : 'ok'),
        h('h2', {}, r.breached ? 'This address appears in known breaches' : 'No known breaches for this address'),
        list(r.advice),
        r.exposed_data.length > 0 && h('div', { class: 'chips' }, r.exposed_data.map((d) => h('span', { class: 'chip' }, d))),
        h('p', { class: 'muted small' }, `Source: ${r.source}`)),
      ...r.breaches.map((b) => h('details', { class: 'finding medium' },
        h('summary', {}, h('span', {}, b.name), h('small', {}, [b.date, b.records && `${b.records.toLocaleString()} records`].filter(Boolean).join(' · '))),
        h('div', { class: 'finding-body' }, h('p', {}, b.description || 'No description available.'),
          h('p', {}, h('b', {}, 'Exposed: '), b.data.join(', ') || 'Not stated')))));
  };
  root.append(
    pageHead('Email breach check', 'Find out whether an address appears in publicly known data breaches.'),
    card(null, form(run, out,
      h('label', { for: 'email' }, 'Email address'),
      h('div', { class: 'row' }, input, submit('Check address')),
      h('label', { class: 'check' }, consent, 'Send this address to the breach service (XposedOrNot, or Have I Been Pwned if you set an API key).'),
      h('p', { class: 'muted small' }, 'History keeps only a masked form of the address.'))),
    out);
}

export function password(root) {
  const out = h('div', { 'aria-live': 'polite' });
  const input = h('input', { type: 'password', id: 'pw', maxlength: 128, autocomplete: 'off', placeholder: 'Type a password to test' });
  const online = h('input', { type: 'checkbox', checked: true });
  const reveal = h('button', { class: 'btn ghost', type: 'button', 'aria-pressed': 'false', onclick: () => {
    const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    reveal.textContent = show ? 'Hide' : 'Show';
    reveal.setAttribute('aria-pressed', String(show));
  } }, 'Show');
  const run = async () => {
    if (!input.value) throw new Error('Type a password first.');
    const r = await api('/password', { method: 'POST', body: { password: input.value, check_breaches: online.checked } });
    const leaked = r.breach_count === null ? (online.checked ? 'Breach lists could not be reached.' : 'Breach check skipped.')
      : r.breach_count ? `Seen ${r.breach_count.toLocaleString()} times in leaks.` : 'Not found in known leaks.';
    out.replaceChildren(
      card(null, h('div', { class: 'score-head' }, gauge(r.score, String(r.score), r.label),
        h('div', {}, h('h2', {}, `Strength: ${r.label}`), h('p', {}, leaked),
          h('p', { class: 'muted' }, `${r.length} characters · about ${r.bits} bits`), r.issues.length > 0 && list(r.issues)))),
      h('div', { class: 'grid two' },
        card('Estimated time to crack', h('dl', { class: 'facts' }, r.crack_times.map((c) => [h('dt', {}, c.scenario), h('dd', {}, c.time)]))),
        card('What to do', list(r.tips))));
  };

  const mode = h('select', { id: 'mode' }, h('option', { value: 'random' }, 'Random characters'), h('option', { value: 'passphrase' }, 'Pronounceable passphrase'));
  const length = h('input', { type: 'number', id: 'len', min: 4, max: 128, value: 20 });
  const generated = h('div', {});
  const make = async () => {
    const r = await api('/password/generate', { method: 'POST', body: { mode: mode.value, length: Number(length.value) } });
    generated.replaceChildren(h('pre', { class: 'secret' }, r.password), h('div', { class: 'row between' },
      h('span', { class: 'muted' }, `${r.bits} bits of randomness`),
      h('button', { class: 'btn ghost', type: 'button', onclick: () => copy(r.password) }, 'Copy')));
  };
  mode.addEventListener('change', () => { length.value = mode.value === 'random' ? 20 : 5; });

  root.append(
    pageHead('Password lab', 'Test strength and leak exposure, or generate a new password. Passwords are never stored.'),
    card('Test a password', form(run, out, h('label', { for: 'pw' }, 'Password'), h('div', { class: 'row' }, input, reveal, submit('Test')),
      h('label', { class: 'check' }, online, 'Check leak lists (only the first 5 characters of a hash are sent).'))),
    out,
    card('Generate a password', form(make, generated, h('div', { class: 'row wrap end' },
      h('div', {}, h('label', { for: 'mode' }, 'Style'), mode),
      h('div', {}, h('label', { for: 'len' }, 'Length or word count'), length), submit('Generate'))), generated));
}

export function headers(root) {
  const out = h('div', { 'aria-live': 'polite' });
  const input = h('textarea', { id: 'raw', rows: 12, spellcheck: 'false', placeholder: 'From: ...\nReceived: ...\nAuthentication-Results: ...' });
  const run = async () => {
    const r = await api('/mail-headers', { method: 'POST', body: { headers: input.value } });
    out.replaceChildren(
      card(null, badge(r.verdict, verdictTone[r.verdict]), h('h2', { class: 'break' }, r.subject || '(no subject)'),
        h('dl', { class: 'facts' }, [['From', r.from], ['To', r.to], ['Date', r.date],
          ['SPF', r.auth.spf], ['DKIM', r.auth.dkim], ['DMARC', r.auth.dmarc]].map(([k, v]) => [h('dt', {}, k), h('dd', {}, v || '—')]))),
      card('Warning signs', signalList(r.signals)),
      r.hops.length > 0 && card('Delivery path (oldest first)', h('ol', { class: 'hops' }, r.hops.map((hop) => h('li', {}, h('span', { class: 'break' }, hop.route), h('small', { class: 'muted' }, hop.time))))));
  };
  root.append(
    pageHead('Email header analyzer', 'Paste the original headers of a suspicious email. In Gmail: ⋮ then “Show original”. In Outlook: File, Properties.'),
    card(null, form(run, out, h('label', { for: 'raw' }, 'Raw headers'), input, submit('Analyze headers'))),
    out);
}
