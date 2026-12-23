import { html, render, t, useApp, useState, useEffect, app, refresh, act, setRole, setLang, changed, money, say, go, ROLE, Btn } from './lib.js';
import { Home } from './home.js';
import { Find, Board, Profile } from './engineers.js';
import { Post } from './post.js';
import { Orders, OrderPage } from './order.js';
import { Bench } from './bench.js';
import { Cases, CasePage } from './jury.js';
import { Network } from './network.js';
import { Trial, BackToTrial } from './trial.js';

const NAV = {
  customer: [['orders', 'My orders'], ['find', 'Engineers'], ['board', 'Leaderboard'], ['network', 'Network']],
  engineer: [['bench', 'Workbench'], ['trial', 'Trial'], ['board', 'Leaderboard'], ['network', 'Network']],
  juror: [['jury', 'Cases'], ['board', 'Leaderboard'], ['network', 'Network']],
};
const PAGES = { orders: Orders, order: OrderPage, find: Find, engineer: Profile, post: Post, bench: Bench, jury: Cases, case: CasePage, board: Board, network: Network, trial: Trial };
const OWNER = { orders: 'customer', post: 'customer', bench: 'engineer', trial: 'engineer', jury: 'juror', case: 'juror' };
const route = () => { const [, page, id] = location.hash.match(/^#([a-z]+)(?:-(.+))?$/) || []; return PAGES[page] ? { page, id: id && decodeURIComponent(id) } : { page: 'home' }; };

function App() {
  const a = useApp(), [r, setR] = useState(route());
  useEffect(() => { const f = () => { setR(route()); scrollTo(0, 0); }; addEventListener('hashchange', f); return () => removeEventListener('hashchange', f); }, []);
  // a page that belongs to one role brings that role with it, and waits for what that role may see
  const need = r.page === 'order' ? a.role : OWNER[r.page];
  useEffect(() => { if (need && a.role !== need) setRole(need); }, [r.page]);
  const Page = PAGES[r.page], wait = a.view && need && a.view.role !== need;
  const pick = role => { setRole(role); const c = r.page === 'case', o = r.page === 'order'; if (role === 'juror' ? !c : c || !(o || r.page === 'board' || r.page === 'network' || r.page === 'engineer')) go({ customer: c ? 'order-' + r.id : 'orders', engineer: c ? 'order-' + r.id : 'bench', juror: 'jury' }[role]); };
  return html`<header class=${'bar' + (r.page === 'home' ? ' over' : '')}><div class="wrap"><a class="logo" href="#home">hwnet</a>
      <nav>${NAV[a.role].map(([p, n]) => html`<a href=${'#' + p} aria-current=${r.page === p || (p === 'orders' && r.page === 'order') || (p === 'jury' && r.page === 'case') ? 'page' : null}>${t(n)}</a>`)}</nav>
      <div class="roles" role="group" aria-label=${t('View as')}>${Object.entries(ROLE).map(([k, n]) => html`<button type="button" aria-pressed=${a.role === k} onClick=${() => pick(k)}>${t(n)}</button>`)}</div>
      <button type="button" class="lang" onClick=${() => setLang(a.lang === 'zh' ? 'en' : 'zh')}>${a.lang === 'zh' ? 'English' : '中文'}</button></div></header>
    ${r.page === 'order' && html`<${BackToTrial} id=${r.id}/>`}
    ${r.page === 'home' ? html`<${Home}/>` : wait ? html`<main class="wrap page" aria-busy="true"></main>` : a.view ? html`<${Page} id=${r.id} jobId=${r.id} key=${r.page + (r.id || '')}/>` : html`<p class="boot">${a.offline ? (a.preview ? t('This browser could not start the page. Reload it, or open the link in Chrome, Edge or Safari.') : t('The server does not answer. Is it still running?')) : t('Opening the workshop') + (app.loaded ? ` ${Math.round(app.loaded * 100)}%` : '')}${a.preview && !a.offline && html`<small>${t('The first visit downloads about 6 MB, so it can take a minute.')}</small>`}</p>`}
    <footer class="demo"><div class="wrap"><p>${a.offline && a.view ? t('The server does not answer. Is it still running?') : t('Prototype. Money, couriers and people are simulated.')}</p>
      <div class="row"><span>${a.view?.skipped ? t('{n} days skipped', { n: a.view.skipped }) : t('Demo clock')}</span><${Btn} kind="ghost small" onClick=${() => act('skip_days', { days: 1 }, 'demo', '')}>${t('+1 day')}</${Btn}><${Btn} kind="ghost small" onClick=${() => act('skip_days', { days: 3 }, 'demo', '')}>${t('+3 days')}</${Btn}><${Reset}/></div></div></footer>
    ${a.toast && html`<div class=${'toast' + (a.toast.bad ? ' bad' : '')} role="status">${t(a.toast.text)}</div>`}`;
}
function Reset() {
  const [sure, set] = useState(false);
  useEffect(() => { if (sure) { const i = setTimeout(() => set(false), 4000); return () => clearTimeout(i); } }, [sure]);
  return html`<${Btn} kind="ghost small" onClick=${async () => { if (!sure) return set(true); await app.api.call('reset'); app.view = null; set(false); await refresh(true); say(t('The sandbox is back to its first state.')); }}>${sure ? t('Click again to erase your changes') : t('Reset')}</${Btn}>`;
}

const mount = document.getElementById('app');
if (document.querySelector('meta[name="hwnet-mode"]')?.content === 'preview') {
  app.preview = true;
  app.api = await import('./preview.js');
  app.api.ready(p => { app.loaded = p; changed(); }).catch(e => { console.error(e); app.offline = true; changed(); });
}
setLang(app.lang);
mount.textContent = '';
render(html`<${App}/>`, mount);
const network = async () => { try { app.network = await app.api.network(); changed(); } catch { /* keep the last reading */ } };
app.api.call('setup').then(s => { app.setup = s; changed(); }).catch(() => {});
refresh(true); network();
setInterval(() => { if (!document.hidden) refresh(); }, 3000);
setInterval(() => { if (!document.hidden) network(); }, 20000);
