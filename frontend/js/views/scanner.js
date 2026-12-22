import { h, api, card, pageHead, badge, errorBox, gauge, bar, copy, when, form, submit } from '../ui.js';

const SEVERITIES = ['critical', 'high', 'medium', 'low', 'info'];

export function scanner(root, scanId) {
  let timer = null, alive = true;
  const out = h('div', { 'aria-live': 'polite' });
  const url = h('input', { type: 'text', id: 'url', placeholder: 'example.com', autocomplete: 'off', spellcheck: 'false', required: true });
  const permission = h('input', { type: 'checkbox' });

  async function poll(jobId, bar_, step) {
    const job = await api(`/jobs/${jobId}`);
    if (!alive) return;
    bar_.style.setProperty('width', `${job.progress}%`);
    step.textContent = job.step;
    if (job.status === 'done') { location.hash = `#/scan/${job.scan_id}`; return; }
    if (job.status === 'error') { out.replaceChildren(errorBox(job.error)); return; }
    if (job.status === 'cancelled') { out.replaceChildren(); return; }
    timer = setTimeout(() => poll(jobId, bar_, step).catch((e) => out.replaceChildren(errorBox(e.message))), 600);
  }

  async function start() {
    clearTimeout(timer);
    const { job_id } = await api('/scans', { method: 'POST', body: { url: url.value, permission: permission.checked } });
    const fill = h('i', { class: 'accent' });
    const step = h('span', {}, 'Waiting');
    out.replaceChildren(card('Scanning', h('div', { class: 'bar' }, fill), h('p', { class: 'row between' }, step,
      h('button', { class: 'btn ghost', type: 'button', onclick: async () => {
        clearTimeout(timer);
        await api(`/jobs/${job_id}`, { method: 'DELETE' }).catch(() => {});
        out.replaceChildren();
      } }, 'Cancel'))));
    await poll(job_id, fill, step);
  }

  root.append(
    pageHead('Website scanner', 'A passive check of HTTPS, certificates, headers, cookies and email-security DNS records, with fixes for each issue.'),
    card(null, form(start, out,
      h('label', { for: 'url' }, 'Website address'),
      h('div', { class: 'row' }, url, submit('Run scan')),
      h('label', { class: 'check' }, permission, 'I own this website or have permission to scan it.'))),
    out);

  if (scanId) {
    api(`/scans/${encodeURIComponent(scanId)}`)
      .then((scan) => { url.value = scan.data.host; out.replaceChildren(...results(scan)); })
      .catch((e) => out.replaceChildren(errorBox(e.message)));
  }
  return () => { alive = false; clearTimeout(timer); };
}

function issueCount(findings, category) {
  const n = findings.filter((f) => f.category === category && f.severity !== 'info').length;
  return h('span', { class: 'muted small' }, n ? `${n} issue${n === 1 ? '' : 's'} · ` : 'no issues · ');
}

function findingItem(f) {
  return h('details', { class: `finding ${f.severity}`, 'data-severity': f.severity },
    h('summary', {}, badge(f.severity), h('span', {}, f.title), h('small', {}, f.category)),
    h('div', { class: 'finding-body' },
      h('p', {}, f.description),
      f.evidence && h('pre', {}, f.evidence),
      h('p', {}, h('b', {}, 'How to fix: '), f.remediation),
      Object.entries(f.fixes).map(([name, code]) => h('div', { class: 'snippet' },
        h('div', { class: 'row between' }, h('span', {}, name),
          h('button', { class: 'btn ghost small', type: 'button', onclick: () => copy(code) }, 'Copy')),
        h('pre', {}, code))),
      h('p', { class: 'muted small' }, [f.owasp, f.cwe].filter(Boolean).join(' · '))));
}

function results({ id, data: d, created_at, comparison }) {
  const items = d.findings.map(findingItem);
  const filters = h('div', { class: 'chips', role: 'group', 'aria-label': 'Filter by severity' },
    ['all', ...SEVERITIES].map((s) => {
      const n = s === 'all' ? d.findings.length : d.counts[s];
      return n ? h('button', { class: 'chip', type: 'button', 'aria-pressed': String(s === 'all'), onclick: (e) => {
        filters.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', 'false'));
        e.currentTarget.setAttribute('aria-pressed', 'true');
        items.forEach((i) => { i.hidden = s !== 'all' && i.dataset.severity !== s; });
      } }, `${s} ${n}`) : null;
    }));
  const report = (format) => `/api/scans/${id}/report?format=${format}`;
  const download = (format, label) => h('a', { class: 'btn ghost', href: report(format), download: true }, label);
  const fact = (name, value) => [h('dt', {}, name), h('dd', {}, value)];
  const records = (value, none) => (value === null ? 'Could not check' : value.length ? value.join(', ') : none);
  const tls = d.tls.available
    ? `${d.tls.version}, ${d.tls.trusted ? 'trusted' : 'NOT trusted'}, issued by ${d.tls.issuer || 'unknown'}, expires ${d.tls.expires} (${d.tls.days_left} days)`
    : d.tls.error || 'Not available';

  return [
    h('div', { class: 'grid two' },
      card(null, h('div', { class: 'score-head' }, gauge(d.score, d.grade, `${d.score}/100`),
        h('div', {}, h('h2', {}, d.host), h('p', { class: 'muted break' }, d.final_url),
          h('p', { class: 'muted small' }, `${when(created_at)} · ${(d.duration_ms / 1000).toFixed(1)}s`),
          h('div', { class: 'row wrap' }, h('a', { class: 'btn ghost', href: report('html'), target: '_blank', rel: 'noopener' }, 'Printable report'), download('json', 'JSON'), download('csv', 'CSV'))))),
      card('By area', Object.entries(d.categories).map(([name, value]) =>
        h('div', { class: 'meter' }, h('div', { class: 'row between' }, h('span', {}, name), h('span', {}, issueCount(d.findings, name), h('b', {}, value))), bar(value))))),
    comparison && card('Since your last scan',
      h('p', {}, comparison.change === 0 ? 'Score unchanged.' : `Score ${comparison.change > 0 ? 'up' : 'down'} ${Math.abs(comparison.change)} points from ${comparison.previous_score}.`),
      comparison.fixed.length > 0 && h('p', {}, h('b', {}, 'Fixed: '), comparison.fixed.join(', ')),
      comparison.new.length > 0 && h('p', {}, h('b', {}, 'New: '), comparison.new.join(', '))),
    card('Findings', d.findings.length ? [filters, items] : h('p', {}, 'No issues found by these checks.')),
    card('Technical details', h('dl', { class: 'facts' },
      fact('TLS', tls),
      fact('Technologies', d.technologies.join(', ') || 'None identified'),
      fact('Redirect chain', d.redirect_chain.join(' → ')),
      fact('SPF', records(d.dns.spf, 'None')),
      fact('DMARC', records(d.dns.dmarc, 'None')),
      fact('Mail servers', records(d.dns.mx, 'None')),
      fact('CAA', records(d.dns.caa, 'None')),
      fact('DNSSEC', d.dns.dnssec === null ? 'Could not check' : d.dns.dnssec.length ? 'Enabled' : 'Not enabled'))),
    h('p', { class: 'muted small' }, 'Passive checks only. A good grade does not prove a site is free of vulnerabilities.'),
  ].filter(Boolean);
}
