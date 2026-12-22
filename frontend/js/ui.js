// DOM helpers. All dynamic content is inserted as text nodes, never as HTML.
export function h(tag, props = {}, ...children) {
  const svg = ['svg', 'circle', 'path'].includes(tag);
  const el = svg ? document.createElementNS('http://www.w3.org/2000/svg', tag) : document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (key === 'class') el.setAttribute('class', value);
    else el.setAttribute(key, value === true ? '' : value);
  }
  for (const child of children.flat(Infinity)) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : String(child));
  }
  return el;
}

export async function api(path, { method = 'GET', body } = {}) {
  let res;
  try {
    res = await fetch('/api' + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error('Cannot reach the CyberGuardX server. Is it still running?');
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(data?.detail || `Request failed (${res.status}).`);
  return data;
}

let toastTimer;
export function toast(message) {
  const el = document.getElementById('toast');
  el.textContent = message;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 3500);
}

export async function copy(text) {
  try { await navigator.clipboard.writeText(text); toast('Copied'); }
  catch { toast('Copy failed. Select the text and copy it manually.'); }
}

export const card = (title, ...children) => h('section', { class: 'card' }, title && h('h2', {}, title), ...children);
export const pageHead = (title, text) => h('header', { class: 'page-head' }, h('h1', {}, title), h('p', { class: 'muted' }, text));
export const badge = (text, tone) => h('span', { class: `badge ${tone || text}` }, text);
export const list = (items) => h('ul', { class: 'plain' }, items.map((i) => h('li', {}, i)));
export const errorBox = (message) => h('div', { class: 'alert', role: 'alert' }, message);
export const when = (iso) => new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
export const tone = (score) => (score >= 80 ? 'good' : score >= 55 ? 'warn' : 'bad');

export function gauge(score, label, sub, goodIsHigh = true) {
  const r = 52, c = 2 * Math.PI * r;
  const t = tone(goodIsHigh ? score : 100 - score * 1.5);
  return h('div', { class: `gauge ${t}`, role: 'img', 'aria-label': `${sub}: ${label}` },
    h('svg', { viewBox: '0 0 120 120' },
      h('circle', { cx: 60, cy: 60, r, class: 'track' }),
      h('circle', { cx: 60, cy: 60, r, class: 'value', 'stroke-dasharray': `${(c * score) / 100} ${c}`, transform: 'rotate(-90 60 60)' })),
    h('div', { class: 'gauge-text' }, h('strong', {}, label), h('span', {}, sub)));
}

export function bar(value, t) {
  const fill = h('i', { class: t || tone(value) });
  fill.style.setProperty('width', `${value}%`);
  return h('div', { class: 'bar' }, fill);
}

// A form whose submit button is disabled while the request runs.
export function form(onSubmit, output, ...children) {
  return h('form', {
    novalidate: true,
    onsubmit: async (event) => {
      event.preventDefault();
      const button = event.target.querySelector('[type=submit]');
      button.disabled = true;
      button.classList.add('busy');
      output.replaceChildren();
      try { await onSubmit(); }
      catch (err) { output.replaceChildren(errorBox(err.message)); }
      finally { button.disabled = false; button.classList.remove('busy'); }
    },
  }, ...children);
}

export const submit = (text) => h('button', { class: 'btn', type: 'submit' }, text);
