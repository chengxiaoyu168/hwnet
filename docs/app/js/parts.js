// The parts agent's cart: what needs a decision, what is settled, and the order.
import { html, t, useApp, useState, money, num, ago, Btn, Tag, Field, act, app, engineer } from './lib.js';

const day = iso => new Date(iso + 'T00:00Z').toLocaleDateString(app.lang === 'zh' ? 'zh-CN' : 'en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
const exact = cents => '$' + num(cents / 100, 2);
const same = (a, b) => a.text === b.text;
const Lines = ({ list, kind }) => list.map(n => html`<small class=${kind}>${t(n.text, n.args)}</small>`);
const Pieces = ({ n }) => (n === 1 ? t('1 piece') : t('{n} pieces', { n: num(n) }));
const Name = ({ p }) => html`<b>${p.url ? html`<a href=${p.url} target="_blank" rel="noopener">${p.mpn}</a>` : p.mpn}</b><span>${p.maker && !p.mpn.startsWith(p.maker) ? p.maker + ', ' : ''}${t(p.about)}</span>`;

export function Cart({ j, d }) {
  const { role } = useApp(), cart = d.cart, job = { job: j.id }, [edit, setEdit] = useState(null);
  const open = cart.lines.filter(x => x.state === 'check' || x.state === 'missing'), rest = cart.lines.filter(x => !open.includes(x));
  const easy = open.filter(x => x.part), C = role === 'customer';
  const all = async () => { for (const x of easy) if (!await act('choose_part', { ...job, line: x.i, sku: x.part.sku })) return; };
  return html`<h2>${open.length === 1 ? t('One part needs a decision') : open.length ? t('{n} parts need a decision', { n: open.length }) : t('The cart is ready')}</h2>
    <p>${t('The parts agent matched {a} of {n} lines to parts at Digi-Key.', { a: cart.lines.filter(x => x.options.length).length, n: cart.lines.length })} ${!open.length ? '' : C ? t('Check what it is unsure about, or ask {name}, who can settle these lines too.', { name: engineer(d.engineer).name }) : t('You know the board, so settle what you can. The customer pays once every line is settled.')}</p>
    ${open.length > 0 && html`<div class="picksheet">${open.map(x => html`<${Decide} key=${x.i + ':' + (x.part?.sku || '')} x=${x} j=${j}/>`)}</div>`}
    ${easy.length > 1 && html`<div class="row"><${Btn} kind="ghost small" onClick=${all}>${t('Take every suggestion')}</${Btn}></div>`}
    ${rest.length > 0 && html`<div class="cart">${rest.map(x => (edit === x.i ? html`<${Decide} key=${'e' + x.i} x=${x} j=${j} close=${() => setEdit(null)}/>` : html`<${Settled} key=${x.i} x=${x} by=${d.settled[x.i]} change=${() => setEdit(x.i)}/>`))}</div>`}
    <label class="check"><input type="checkbox" checked=${cart.spares} disabled=${!C} onChange=${e => act('set_spares', { ...job, on: e.target.checked })}/><span>${t('Add 5 spares of each tiny resistor and capacitor. They are easy to lose.')}</span></label>
    <div class="till"><div><span>${t('Parts in the cart')}<small>${t('Before shipping, tax and tariffs')}</small></span><b>${exact(cart.cents)}</b></div>
      ${C && html`<div class="row"><${Btn} kind="main big" disabled=${open.length > 0 || !cart.cents} onClick=${() => act('order_parts', { ...job, cents: cart.cents })}>${t('Order the parts to {name}', { name: engineer(d.engineer).name })}</${Btn}>${!open.length && html`<${Links} cart=${cart}/>`}</div>
        <p class="simulated">${t('The order is simulated and nothing is bought. The Digi-Key link fills a real cart there. If you check out yourself, ask the engineer where to send it.')}</p>`}</div>
    <${Source} cart=${cart}/>`;
}

export function Bought({ d }) {
  const { role } = useApp(), cart = d.cart;
  return html`<div class="cart done">${cart.lines.map(x => html`<${Settled} key=${x.i} x=${x} by=${d.settled[x.i]}/>`)}</div>
    ${role === 'customer' && html`<div class="till"><div><span>${t('Paid for parts, {when}', { when: ago(d.parts_ordered) })}</span><b>${money(cart.cents)}</b></div><div class="row"><${Links} cart=${cart}/></div><p class="simulated">${t('Simulated. Nothing was bought.')}</p></div>`}`;
}

const Links = ({ cart }) => cart.links.map((url, i) => html`<a class="btn line" href=${url} target="_blank" rel="noopener">${cart.links.length > 1 ? t('Digi-Key cart, part {n}', { n: i + 1 }) : t('Fill a cart at Digi-Key')}</a>`);
const Source = ({ cart }) => cart.read && html`<p class="small">${t('Prices and stock were read from Digi-Key’s pages, the oldest on {day}. The shop shows today’s, so its total can differ.', { day: day(cart.read) })}</p>`;

function Settled({ x, by, change }) {
  const p = x.part;
  return html`<div class="item"><em>${x.ref}</em><div class="what">${p ? html`<${Name} p=${p}/>` : html`<b>${x.asked}</b><span>${t('Not in the cart. You have it already.')}</span>`}
      <${Lines} list=${[...x.notes, ...(p?.notes || [])]} kind="why"/>${by && html`<small class="why by">${t('Settled by {name}', { name: by })}</small>`}</div>
    <div class="qty">${p && html`<${Pieces} n=${p.pieces}/>${p.pieces !== x.need && html`<small>${t('{n} needed', { n: x.need })}</small>`}`}</div><div class="r">${p ? exact(p.cents) : ''}</div>
    ${change && html`<button type="button" class="moreb" aria-label=${t('Change {ref}', { ref: x.ref || x.asked })} onClick=${change}>${t('Edit')}</button>`}</div>`;
}

function Decide({ x, j, close }) {
  const typed = x.part && !x.options.some(o => o.sku === x.part.sku) ? x.part : null;
  const [pick, setPick] = useState(x.state === 'own' ? 'own' : typed ? 'typed' : x.part?.sku || ''), [need, setNeed] = useState(x.need);
  const [number, setNumber] = useState(typed?.sku || ''), [usd, setUsd] = useState(typed ? typed.cents / typed.units / 100 : '');
  const asks = x.asks.filter(a => !x.part?.asks.some(b => same(a, b))), cents = Math.round(usd * 100);
  const ready = pick === 'own' || (pick === 'typed' ? number.trim() && cents > 0 : pick);
  const save = async () => {
    const args = { job: j.id, line: x.i, need: +need };
    if (await act('choose_part', pick === 'own' ? { ...args, own: true } : pick === 'typed' ? { ...args, sku: number, cents } : { ...args, sku: pick })) close?.();
  };
  const choice = (id, children) => html`<label class=${'choice' + (pick === id ? ' on' : '')}><input type="radio" name=${`line-${j.id}-${x.i}`} checked=${pick === id} onChange=${() => setPick(id)}/>${children}</label>`;
  return html`<div class="decide"><header><em>${x.ref}</em><h3>${x.asked}</h3>${x.state === 'missing' && html`<${Tag} tone="red">${t('No match in stock')}</${Tag}>`}</header>
    ${x.change && html`<p class="flag">${t('The engineer asked: {x}', { x: t(x.change) })}</p>`}${asks.map(a => html`<p class="flag">${t(a.text, a.args)}</p>`)}<${Lines} list=${x.notes} kind="why"/>
    <div class="choices" role="radiogroup" aria-label=${x.asked}>
      ${x.options.map(o => choice(o.sku, html`<div class="what"><${Name} p=${o}/><${Lines} list=${o.asks} kind="flag"/><${Lines} list=${o.notes} kind="why"/></div><div class="r"><b>${exact(o.cents)}</b><small><${Pieces} n=${o.pieces}/></small><small>${t('{n} in stock', { n: num(o.stock) })}</small></div>`))}
      <div class="grid2">${choice('typed', html`<div class="what"><b>${t('Another part from Digi-Key')}</b>${pick === 'typed' ? html`<div class="grid2"><${Field} label=${t('Digi-Key part number')}><input value=${number} maxlength="60" onInput=${e => setNumber(e.target.value)}/></${Field}><${Field} label=${t('Price per piece in US dollars')}><input type="number" min="0.01" step="0.01" value=${usd} onInput=${e => setUsd(e.target.value)}/></${Field}></div>
          <a class="link small" href=${'https://www.digikey.com/en/products/result?keywords=' + encodeURIComponent(x.asked)} target="_blank" rel="noopener">${t('Search Digi-Key for it')}</a>` : html`<span>${t('Enter its number and price')}</span>`}</div>`)}
      ${choice('own', html`<div class="what"><b>${t('Leave it out of the cart')}</b><span>${t('It is already here, or comes from elsewhere')}</span></div>`)}</div>
    </div>
    <div class="row"><label class="needed"><span>${t('Pieces needed')}</span><input type="number" min="1" value=${need} onInput=${e => setNeed(e.target.value)}/></label><${Btn} kind="main small" disabled=${!ready} onClick=${save}>${pick === 'own' ? t('Leave it out') : t('Use this part')}</${Btn}>${close && html`<${Btn} kind="ghost small" onClick=${close}>${t('Cancel')}</${Btn}>`}</div></div>`;
}

// One line of the agent's opinion next to a part the engineer is checking.
export function Hint({ x }) {
  if (!x) return null;
  return x.part ? html`<small class="hint">${t('Agent: {mpn}, {n} in stock', { mpn: x.part.mpn, n: num(x.part.stock) })}</small>${x.asks.map(q => html`<small class="hint flag">${t(q.text, q.args)}</small>`)}` : html`<small class="hint flag">${t('Agent: no match in stock at Digi-Key')}</small>`;
}
