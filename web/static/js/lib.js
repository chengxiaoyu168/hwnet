// Shared state, calls, translation and small parts used on every page.
import { html, render, useState, useEffect, useRef } from '../vendor/htm-preact.js';
import { zh } from './zh.js';
import * as server from './server.js';

export { html, render, useState, useEffect, useRef };

// -- stored preferences ------------------------------------------------------
const box = kind => { try { return window[kind]; } catch { return null; } };
export const keep = (kind, key, value) => {
  try { if (value === undefined) return box(kind)?.getItem(key); box(kind)?.setItem(key, value); } catch { /* private mode */ }
};

// -- store -------------------------------------------------------------------
export const app = {
  role: keep('sessionStorage', 'hwnet-role') || 'customer',
  who: keep('sessionStorage', 'hwnet-who') || 'mei',
  lang: keep('localStorage', 'hwnet-lang') || (navigator.language?.startsWith('zh') ? 'zh' : 'en'),
  view: null, network: null, setup: null, toast: null, got: 0, api: server, preview: false,
};
const listeners = new Set();
export const changed = () => listeners.forEach(f => f());
export function useApp() {
  const [, set] = useState(0);
  useEffect(() => { const f = () => set(n => n + 1); listeners.add(f); return () => listeners.delete(f); }, []);
  return app;
}

// -- language ----------------------------------------------------------------
export const zhMap = zh;
export function t(text, args = {}) {
  const s = (app.lang === 'zh' && zh[text]) || text || '';
  return s.replace(/\{(\w+)\}/g, (m, k) => (k in args ? (k === 'cents' ? money(args[k]) : String(args[k])) : m));
}
export function setLang(lang) {
  app.lang = lang;
  keep('localStorage', 'hwnet-lang', lang);
  document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
  changed();
}

// -- formatting --------------------------------------------------------------
export const money = cents => (cents < 0 ? '-' : '') + '$' + (Math.abs(cents) / 100).toLocaleString('en-US', { minimumFractionDigits: cents % 100 ? 2 : 0, maximumFractionDigits: 2 });
export const orders = n => (n === 1 ? t('1 order') : t('{n} orders', { n }));
export const pct = x => Math.round(x * 100) + '%';
export const num = (x, d = 0) => Number(x).toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
export const km = x => (x < 30 ? t('in your city') : num(x < 1000 ? Math.round(x / 10) * 10 : Math.round(x / 100) * 100) + ' km');
export const short = s => (s ? s.slice(0, 6) + '…' + s.slice(-6) : '');
export const clock = () => (app.view ? app.view.now + (Date.now() - app.got) / 1000 : Date.now() / 1000);
export function ago(at) {
  const s = Math.max(0, clock() - at);
  if (s < 60) return t('just now');
  if (s < 3600) return t('{n} min ago', { n: Math.floor(s / 60) });
  if (s < 86400) return t('{n} h ago', { n: Math.floor(s / 3600) });
  return t('{n} d ago', { n: Math.floor(s / 86400) });
}
export function left(at) {
  const s = at - clock();
  if (s <= 0) return t('overdue');
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d ? t('{d} d {h} h left', { d, h }) : t('{h} h {m} min left', { h, m });
}
export const SKILL = { smd: 'Surface-mount soldering', tht: 'Through-hole soldering', wiring: 'Wiring', firmware: 'Firmware flashing', debug: 'Fault finding', enclosure: 'Enclosures' };
export const ROLE = { customer: 'Customer', engineer: 'Engineer', juror: 'Juror' };

// -- calls -------------------------------------------------------------------
export async function refresh(force) {
  const role = app.role, who = role === 'engineer' ? app.who : '';
  const same = !force && app.view && app.view.role === role && (role !== 'engineer' || app.view.who === who);
  try {
    const v = await app.api.call('state', { role, who, version: same ? app.view.version : -1 });
    if (role !== app.role) return;
    if (v.error) { if (role === 'engineer') { setRole('engineer', 'mei'); } return; }
    app.offline = false;
    if (v.same) return;
    app.view = v; app.got = Date.now();
  } catch { app.offline = true; }
  changed();
}
export async function act(action, args = {}, role = app.role, who = app.who) {
  let r;
  try { r = await app.api.call('act', { role, who, action, args }); } catch (e) { r = { error: e.message || 'The server did not answer. Try again.' }; }
  if (r.error) { say(r.error, true); return null; }
  await refresh(true);
  return r;
}
let toastTimer;
export function say(text, bad) {
  app.toast = { text, bad };
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { app.toast = null; changed(); }, bad ? 6000 : 3200);
  changed();
}
export function setRole(role, who) {
  app.role = role;
  if (who) app.who = who;
  keep('sessionStorage', 'hwnet-role', role); keep('sessionStorage', 'hwnet-who', app.who);
  refresh(true);
}
export const go = hash => { location.hash = hash; };
export const engineer = id => app.view?.engineers.find(e => e.id === id);

// -- small parts -------------------------------------------------------------
export function Btn({ onClick, kind = 'main', disabled, children, title, type = 'button' }) {
  const [busy, set] = useState(false);
  const run = async e => { if (!onClick || busy) return; set(true); try { await onClick(e); } finally { set(false); } };
  return html`<button type=${type} class=${'btn ' + kind} disabled=${disabled || busy} aria-busy=${busy} onClick=${run} title=${title}>${children}</button>`;
}
const TINT = ['#1F5E47', '#8A4B27', '#3B4A56', '#6B5A2A', '#2C5C63', '#5D3A4B'];
export function Chip({ name, size = 44, online }) {
  // an engineer's mark: a chip package with their initials
  const letters = (name || '?').split(/\s+/).map(w => w[0]).slice(0, 2).join('');
  const tint = TINT[[...(name || '')].reduce((a, c) => a + c.charCodeAt(0), 0) % TINT.length];
  const pins = [15, 24, 33].flatMap(p => [`M${p} 2v6`, `M${p} 40v6`, `M2 ${p}h6`, `M40 ${p}h6`]).join('');
  return html`<svg class="chip" width=${size} height=${size} viewBox="0 0 48 48" aria-hidden="true">
    <path d=${pins} stroke="#B9A88F" stroke-width="2.6" stroke-linecap="round"/><rect x="8" y="8" width="32" height="32" rx="6" fill=${tint}/>
    <rect x="8.5" y="8.5" width="31" height="31" rx="5.5" fill="none" stroke="#fff" stroke-opacity=".16"/>
    <text x="24" y="29" text-anchor="middle">${letters}</text>
    ${online !== undefined && html`<circle cx="40" cy="40" r="5.5" fill=${online ? '#8FDCC0' : '#55635C'} stroke="#0A100E" stroke-width="2.5"/>`}</svg>`;
}
export function Stars({ n, onPick }) {
  return html`<span class=${'stars' + (onPick ? ' pick' : '')} role=${onPick ? 'radiogroup' : 'img'} aria-label=${t('{n} of 5', { n: n ? num(n, 1) : '–' })}>
    ${[1, 2, 3, 4, 5].map(i => onPick
      ? html`<button type="button" role="radio" aria-checked=${n === i} aria-label=${String(i)} class=${i <= n ? 'on' : ''} onClick=${() => onPick(i)}>★</button>`
      : html`<i style=${{ '--f': Math.max(0, Math.min(1, (n || 0) - i + 1)) }}>★</i>`)}</span>`;
}
export const Tag = ({ tone = '', children }) => html`<span class=${'tag ' + tone}>${children}</span>`;
export const Skills = ({ list }) => html`<span class="skills">${list.map(s => html`<span>${t(SKILL[s])}</span>`)}</span>`;
export function Field({ label, hint, children }) {
  return html`<label class="field"><span>${label}</span>${children}${hint && html`<small>${hint}</small>`}</label>`;
}
export function Files({ list }) {
  if (!list?.length) return null;
  return html`<div class="files">${list.map(f => {
    const url = f.url || app.api.fileUrl(f.id);
    if (f.type.startsWith('image/')) return html`<a class="shot" href=${url} target="_blank" rel="noopener"><img src=${url} alt=${f.name} loading="lazy"/>${f.url && html`<em>${t('Sample: a render, not a photo')}</em>`}</a>`;
    if (f.type.startsWith('video/')) return html`<video class="shot" src=${url} controls preload="metadata"></video>`;
    return html`<a class="doc" href=${url} target="_blank" rel="noopener"><b>${f.name}</b><small>${f.url ? t('Sample file') : num(f.size / 1024) + ' KB'}</small></a>`;
  })}</div>`;
}
export function Upload({ files, onChange, accept, label }) {
  const [busy, set] = useState(false);
  const add = async list => {
    set(true);
    let next = files;
    for (const f of list) {
      if (f.size > 15e6) { say(t('Files can be up to 15 MB.'), true); continue; }
      try { const id = await app.api.upload(f); next = [...next, { id, name: f.name }]; onChange(next); } catch (e) { say(e.message, true); }
    }
    set(false);
  };
  return html`<div class="upload" onDragOver=${e => e.preventDefault()} onDrop=${e => { e.preventDefault(); add([...e.dataTransfer.files]); }}>
    <label class="btn line"><input type="file" multiple accept=${accept} onChange=${e => { add([...e.target.files]); e.target.value = ''; }}/>${busy ? t('Adding…') : label}</label>
    ${files.map(f => html`<span class="picked">${f.name}<button type="button" aria-label=${t('Remove {name}', { name: f.name })} onClick=${() => onChange(files.filter(x => x !== f))}>×</button></span>`)}</div>`;
}
export const Empty = ({ title, children }) => html`<div class="empty"><h3>${title}</h3>${children}</div>`;
export function Copy({ text, children }) {
  return html`<${Btn} kind="line small" onClick=${async () => { try { await navigator.clipboard.writeText(text); say(t('Copied')); } catch { say(t('Copying was blocked by the browser.'), true); } }}>${children}</${Btn}>`;
}
export function useTick(ms = 30000) {
  const [, set] = useState(0);
  useEffect(() => { const i = setInterval(() => set(n => n + 1), ms); return () => clearInterval(i); }, []);
}
