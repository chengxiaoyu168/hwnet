import { html, t, useApp, useState, useEffect, useRef, useTick, money, num, pct, ago, left, short, Btn, Chip, Stars, Skills, Tag, Field, Files, Upload, Empty, act, setRole, engineer, say, ROLE } from './lib.js';
import { Cart, Bought, Hint } from './parts.js';

export const TRACK = ['Matched', 'Paid in', 'Parts', 'Build', 'Hand-in', 'Shipping', 'Delivered', 'Done'];
const AT = { agreed: 1, funded: 2, building: 3, submitted: 4, approved: 5, shipped: 5, delivered: 6, accepted: 7, closed: 8 };
export const STATE = { agreed: 'Waiting for payment', funded: 'Parts on order', building: 'In build', submitted: 'Waiting for your review', approved: 'Ready to ship', shipped: 'On its way', delivered: 'Delivered', accepted: 'Accepted', disputed: 'With the jury', closed: 'Finished', cancelled: 'Ended early' };
export const VERDICT = { pass: 'Built as agreed', partial: 'Partly as agreed', fail: 'Not as agreed', shipping_damage: 'Damaged in transit' };
export const current = j => { const d = j.deals?.[j.deals.length - 1]; return d && d.state !== 'cancelled' ? d : null; };
export const stateName = (d, role) => t(role === 'engineer' && d.state === 'submitted' ? 'With the customer for review' : d.state === 'funded' && !d.parts_ordered ? 'Parts to order' : STATE[d.state]);

export function Orders() {
  const { view } = useApp();
  if (!view) return null;
  const mine = view.jobs.filter(j => j.own);
  const waits = j => j.turn?.who === 'customer', sorted = [...mine].sort((a, b) => waits(b) - waits(a) || b.at - a.at);
  return html`<main class="wrap page"><header class="head"><div><h1>${t('My orders')}</h1><p class="soft">${t('{name}, you have {cents} in the test wallet.', { name: view.name, cents: view.wallet })}</p></div><a class="btn main" href="#post">${t('Post a design')}</a></header>
    <div class="orders">${sorted.map(j => html`<${Row} key=${j.id} j=${j}/>`)}</div></main>`;
}
export function Row({ j }) {
  const { role } = useApp(), d = current(j), mine = j.turn?.who === role, at = d ? (d.state === 'disputed' ? AT[d.cases[d.cases.length - 1].stage] ?? 4 : AT[d.state]) : 0;
  const e = d && engineer(d.engineer);
  return html`<a class=${'order' + (mine ? ' mine' : '')} href=${'#order-' + j.id}><${Pic} name=${j.image}/>
    <div><h3>${t(j.title)}</h3><p>${d ? html`${role === 'customer' ? e.name : j.customer}, ${money(d.price + d.extras)}` : t('Budget {cents}', { cents: j.budget })}</p><${Mini} at=${at} bad=${d?.state === 'disputed'}/></div>
    <div class="next"><${Tag} tone=${mine ? 'copper' : d?.state === 'disputed' ? 'red' : ''}>${d ? stateName(d, role) : t('Open')}</${Tag}>${j.turn && j.turn.who !== 'nobody' && html`<span>${mine ? t('Your turn:') : ROLE[j.turn.who] ? t('{who}:', { who: t(ROLE[j.turn.who]) }) : ''} ${t(j.turn.text)}</span>`}</div></a>`;
}
const Mini = ({ at, bad }) => html`<span class=${'mini' + (bad ? ' bad' : '')} aria-hidden="true">${TRACK.map((_, i) => html`<i class=${i < at ? 'done' : i === at ? 'now' : ''}></i>`)}</span>`;
export const Pic = ({ name }) => html`<span class="pic">${name ? html`<img src=${`img/${name}.webp`} alt=""/>` : html`<svg viewBox="0 0 80 60"><path d="M10 14h20l8 8h32M10 30h14l10 10h36M10 46h46" fill="none" stroke="#2E7A5C" stroke-width="2"/><g fill="#E8935A"><circle cx="10" cy="14" r="3"/><circle cx="10" cy="30" r="3"/><circle cx="10" cy="46" r="3"/><circle cx="70" cy="22" r="3"/><circle cx="70" cy="40" r="3"/><circle cx="56" cy="46" r="3"/></g></svg>`}</span>`;

function Track({ at, bad }) {
  return html`<ol class=${'track' + (bad ? ' bad' : '')}>${TRACK.map((n, i) => html`<li class=${i < at ? 'done' : i === at ? 'now' : ''} aria-current=${i === at ? 'step' : null}><i></i><span>${t(n)}</span></li>`)}</ol>`;
}

export function OrderPage({ id }) {
  const { view, role, who } = useApp();
  useTick();
  if (!view) return null;
  const j = view.jobs.find(x => x.id === id);
  if (role === 'juror') return html`<main class="wrap page"><${Empty} title=${t('Jurors cannot open orders')}><p>${t('They see only the evidence of cases they were drawn for.')}</p><a class="btn main" href=${'#case-' + id}>${t('Open the case')}</a></${Empty}></main>`;
  if (!j || !j.inside) {
    return html`<main class="wrap page"><${Empty} title=${t('This order is private')}><p>${t('Only the customer and the engineer they chose can open it.')}</p>
      <div class="row"><${Btn} onClick=${() => setRole('customer')}>${t('View as the customer')}</${Btn}>${role === 'engineer' && html`<a class="btn line" href="#bench">${t('Back to the workbench')}</a>`}</div></${Empty}></main>`;
  }
  const d = current(j), past = (j.deals || []).filter(x => x !== d), c = d?.cases[d.cases.length - 1];
  const at = !d ? 0 : d.state === 'disputed' ? ({ rework: 4 }[c?.stage] ?? AT[c.stage] ?? 4) : AT[d.state];
  const other = d ? (role === 'customer' ? engineer(d.engineer)?.name : j.customer) : null;
  const talks = Object.entries(j.talks).filter(([, x]) => x.chat.length);
  return html`<main class="wrap page orderpage">
    <header class="ohead"><${Pic} name=${j.image}/><div><h1>${t(j.title)}</h1><p class="soft">${j.id}${d ? html`, ${money(d.price + d.extras)}, ${role === 'customer' ? t('built by {name}', { name: other }) : t('for {name}', { name: other })}` : html`, ${t('Budget {cents}', { cents: j.budget })}`}</p></div>
      ${d && html`<${Tag} tone=${d.state === 'disputed' ? 'red' : d.state === 'closed' ? 'mint' : 'copper'}>${stateName(d, role)}</${Tag}>`}</header>
    <${Track} at=${at} bad=${d?.state === 'disputed'}/>
    <div class="cols"><div class="mainc">
      <${Turn} j=${j}/>
      ${d ? html`<${Work} j=${j} d=${d} key=${d.id + d.state + d.reworks + role}/>` : role === 'customer' ? html`<${Offers} j=${j}/>` : html`<${QuoteForm} j=${j} key=${j.id}/>`}
      ${d?.submissions.length > 0 && html`<${HandIn} j=${j} d=${d}/>`}
      ${d?.cases.length > 0 && html`<${Verdicts} j=${j} d=${d}/>`}
      <${Spec} j=${j}/>
      ${past.map(x => html`<section class="card"><h2>${t('Earlier engineer: {name}', { name: engineer(x.engineer)?.name })}</h2><p class="soft">${t('Ended early. {a} went to the engineer, the rest came back.', { a: money(x.released - x.fee_paid) })}</p><${Books} d=${x}/></section>`)}
    </div><aside class="rail">
      ${d && html`<${Money} d=${d}/>`}
      ${talks.map(([eng, x]) => html`<${Chat} key=${eng} j=${j} eng=${eng} talk=${x} many=${talks.length > 1}/>`)}
      ${j.events.length > 0 && html`<section class="card"><h2>${t('History')}</h2><ol class="events">${[...j.events].reverse().slice(0, 14).map(e => html`<li><span>${t(e.text, e.args)}</span><small>${ago(e.at)}</small></li>`)}</ol></section>`}
    </aside></div></main>`;
}

function Turn({ j }) {
  const { role, preview } = useApp(), u = j.turn, mine = u.who === role;
  if (u.who === 'nobody' || mine) return null;
  const label = { customer: 'Waiting for the customer', engineer: 'Waiting for the engineer', juror: 'Waiting for the jury', courier: 'With the courier', time: 'Waiting' }[u.who];
  const drawing = u.who === 'juror' && !current(j)?.cases.at(-1).panel.length;
  return html`<section class="turn"><div><b>${t(label)}</b><span>${t(u.text)}</span></div><div class="row">
    ${u.who === 'time' && html`<${Btn} kind="line small" onClick=${() => act('skip_days', { days: 3 }, 'demo', '')}>${t('Skip 3 days')}</${Btn}>`}
    ${u.who === 'courier' && html`<${Btn} kind="line small" onClick=${() => act('deliver', { job: j.id }, 'demo', '')}>${t('Deliver now')}</${Btn}>`}
    ${['customer', 'engineer'].includes(u.who) && html`<${Btn} kind="line small" onClick=${() => setRole(u.who, u.who === 'engineer' ? u.engineer : undefined)}>${u.who === 'engineer' ? t('Continue as {name}', { name: engineer(u.engineer).name }) : t('Continue as the customer')}</${Btn}><${Btn} kind="ghost small" onClick=${() => act('play_next', { job: j.id }, 'demo', '')}>${t('Play this step for me')}</${Btn}>`}
    ${u.who === 'juror' && !drawing && html`<a class="btn line small" href=${'#case-' + j.id} onClick=${() => setRole('juror')}>${t('Continue as a juror')}</a>`}
    ${drawing && html`<span class="spin" aria-hidden="true"></span>`}</div></section>`;
}

// -- before there is an order ------------------------------------------------
function Offers({ j }) {
  const list = Object.entries(j.talks).filter(([, x]) => x.state !== 'closed');
  const quoted = list.filter(([, x]) => x.quote), lost = j.estimate.lines.filter(x => !x.part).length;
  return html`<section class="card act"><h2>${quoted.length ? t('Accept a quote') : list.length ? t('Talk it through') : t('Choose an engineer')}</h2>
    ${!list.length && html`<p>${t('Pick someone yourself, or let the system assign an engineer who is online.')}</p>`}
    ${list.map(([id, x]) => { const e = engineer(id), q = x.quote; return html`<div class="offer"><${Chip} name=${e.name} size=${52} online=${e.online}/><div><h3>${e.name}</h3><p class="soft">${t(e.city)}, ${t('rank {n}', { n: e.place })}</p></div>
      ${q ? html`<div class="price"><b>${money(q.price)}</b><small>${t('{n} days after the parts arrive', { n: q.days })}</small></div>
        <div class="full">${q.bom.some(b => !b.ok) && html`<p class="flag">${t('Changes to the parts list:')}</p><ul class="flags">${q.bom.map((b, i) => !b.ok && html`<li><b>${j.bom[i].ref}</b> ${t(b.note)}</li>`)}</ul>`}
          <${Split} s=${q.split}/><div class="row"><${Btn} kind="main" onClick=${() => act('accept_quote', { job: j.id, engineer: id })}>${t('Accept and lock the design')}</${Btn}></div></div>`
        : x.state === 'asked' ? html`<${Btn} kind="main" onClick=${() => act('open_design', { job: j.id, engineer: id })}>${t('Open my design to them')}</${Btn}>` : html`<p class="soft">${t('Reading your design')}</p>`}</div>`; })}
    <p class="soft">${t('Parts come on top, about {cents}. The parts agent orders them once your payment is held.', { cents: j.estimate.cents })}${lost ? ' ' + t('It has no match yet for {n} lines.', { n: lost }) : ''}</p>
    <div class="row"><a class=${'btn ' + (list.length ? 'line' : 'main')} href=${'#find-' + j.id}>${list.length ? t('Look for someone else') : t('Find engineers')}</a></div></section>`;
}
function Split({ s }) {
  const w = x => (x / s.price * 100) + '%';
  return html`<div class="split"><div class="bar" aria-hidden="true"><i style=${{ width: w(s.engineer) }}></i><i style=${{ width: w(s.platform) }}></i><i style=${{ width: w(s.burn) }}></i></div>
    <p><b>${money(s.engineer)}</b> ${t('to the engineer')}<b>${money(s.platform)}</b> ${t('to the platform')}<b>${money(s.burn)}</b> ${t('to buy and burn alpha')}</p></div>`;
}
function QuoteForm({ j }) {
  const { who } = useApp(), mine = j.talks[who], q = mine?.quote;
  const [bom, setBom] = useState(q ? q.bom : j.bom.map(() => ({ ok: null, note: '' })));
  const [price, setPrice] = useState((q?.price ?? j.budget) / 100), [days, setDays] = useState(q?.days ?? j.days), [text, setText] = useState('');
  const put = (i, x) => setBom(bom.map((b, n) => (n === i ? { ...b, ...x } : b))), done = bom.filter(b => b.ok !== null).length;
  if (mine?.state === 'closed') return html`<section class="card"><h2>${t('This conversation is closed')}</h2></section>`;
  return html`<section class="card act"><h2>${q ? t('Quote sent. You can still change it.') : t('Check the parts list, then quote')}</h2>
    <p class="soft">${t('Look at type, package, quantity and stock. A wrong part found now saves a week later.')}</p>
    <div class="review">${j.bom.map((b, i) => html`<div class=${bom[i].ok === false ? 'no' : bom[i].ok ? 'yes' : ''}><b>${b.ref}</b><span>${b.part}<small>× ${b.qty}</small><${Hint} x=${j.estimate?.lines[i]}/></span>
      <span class="yn"><button type="button" aria-pressed=${bom[i].ok === true} onClick=${() => put(i, { ok: true, note: '' })}>${t('Fine')}</button><button type="button" aria-pressed=${bom[i].ok === false} onClick=${() => put(i, { ok: false })}>${t('Change')}</button></span>
      ${bom[i].ok === false && html`<input value=${bom[i].note} aria-label=${t('What should change')} placeholder=${t('What should change')} onInput=${e => put(i, { note: e.target.value })}/>`}</div>`)}</div>
    <div class="row"><${Btn} kind="ghost small" onClick=${() => setBom(bom.map(b => (b.ok === null ? { ok: true, note: '' } : b)))}>${t('Mark the rest as fine')}</${Btn}><span class="soft">${t('{a} of {b} checked', { a: done, b: bom.length })}</span></div>
    <div class="grid2"><${Field} label=${t('Price in US dollars')} hint=${t('Budget {cents}', { cents: j.budget })}><input type="number" min="20" value=${price} onInput=${e => setPrice(e.target.value)}/></${Field}>
      <${Field} label=${t('Days after the parts arrive')}><input type="number" min="1" max="60" value=${days} onInput=${e => setDays(e.target.value)}/></${Field}></div>
    <${Field} label=${t('Message (optional)')}><textarea rows="2" value=${text} onInput=${e => setText(e.target.value)}></textarea></${Field}>
    <div class="row"><${Btn} disabled=${done < bom.length} onClick=${() => act('quote', { job: j.id, price: Math.round(price * 100), days, bom, text })}>${q ? t('Send the new quote') : t('Send quote')}</${Btn}><${Btn} kind="ghost" onClick=${() => act('decline', { job: j.id })}>${t('Pass on this job')}</${Btn}></div></section>`;
}

// -- the running order -------------------------------------------------------
function Work({ j, d }) {
  const { role, view } = useApp(), [open, setOpen] = useState(null);
  const more = (key, label) => html`<button type="button" class="moreb" aria-expanded=${open === key} onClick=${() => setOpen(open === key ? null : key)}>${label}</button>`;
  const job = { job: j.id }, C = role === 'customer', s = d.state;
  const Forms = { rework: Rework, jury: CallJury, switch: Switch, extra: Extra, pause: Pause, mile: Milestone }, F = Forms[open];
  let title, body, extra = null;
  if (s === 'agreed') {
    title = C ? t('Pay {cents} into escrow', { cents: d.price }) : t('The customer accepted your quote');
    body = html`<p>${C ? t('The money is held, not paid out. The engineer also puts down a bond of {cents}, which pays you back if you win a dispute.', { cents: d.split.bond }) : t('Work starts once the payment is held. Your bond of {cents} is taken at the same moment and returned at the end.', { cents: d.split.bond })}</p><${Split} s=${d.split}/>
      ${C && html`<div class="row"><${Btn} kind="main big" onClick=${() => act('fund', job)}>${t('Pay {cents} into escrow', { cents: d.price })}</${Btn}><span class="simulated">${t('Simulated. Nobody is charged.')}</span></div>`}`;
  } else if (s === 'funded') {
    const name = engineer(d.engineer).name, arrived = html`<${Btn} kind="main big" onClick=${() => act('parts_received', job)}>${t('All parts arrived')}</${Btn}>`;
    if (!d.parts_ordered) {
      body = html`<${Cart} j=${j} d=${d}/>`;
      extra = C ? html`<button type="button" class="moreb" onClick=${() => act('parts_ordered', job)}>${t('I ordered the parts myself')}</button>${more('switch', t('Switch engineer'))}` : html`<button type="button" class="moreb" onClick=${() => act('parts_received', job)}>${t('Everything is already on my bench')}</button>`;
    } else {
      title = C ? t('Parts are on their way to {name}', { name }) : t('Waiting for {n} kinds of parts', { n: j.bom.length });
      body = html`<p>${C ? t('They ship straight to the engineer. The address goes to the shop and the courier only.') : t('Confirm only when everything is on your bench. The build clock of {n} days starts then, so late parts are never your delay.', { n: d.days })}</p>
        ${!C && html`<div class="row">${arrived}</div>`}${d.cart && html`<${Bought} d=${d}/>`}`;
      if (C) extra = more('switch', t('Switch engineer'));
    }
  } else if (s === 'building') {
    title = C ? t('{name} is building', { name: engineer(d.engineer).name }) : t('Build it and hand in the proof');
    body = html`<div class=${'clock' + (d.days_late ? ' late' : '')}><b>${d.paused ? t('Clock paused') : d.days_late ? t('{n} days late', { n: d.days_late }) : left(d.deadline)}</b><span>${d.paused ? d.pause_note : d.days_late ? t('5% of the price goes back to the customer per day, up to 20%') : t('of {n} days', { n: d.days })}</span></div>
      ${d.milestone > 0 && html`<p class="soft">${t('Both sides signed {pct}% done.', { pct: d.milestone / 100 })}</p>`}
      ${d.milestone_ask && (C ? html`<div class="ask"><p>${t('{name} reports {pct}% done. Signing it sets what the engineer keeps if you switch now.', { name: engineer(d.engineer).name, pct: d.milestone_ask / 100 })}</p><${Btn} kind="main small" onClick=${() => act('sign_milestone', job)}>${t('Sign {pct}% done', { pct: d.milestone_ask / 100 })}</${Btn}></div>` : html`<p class="soft">${t('Waiting for the customer to sign {pct}% done.', { pct: d.milestone_ask / 100 })}</p>`)}
      ${d.can_cancel_late && C && html`<div class="ask"><p>${t('More than four days late: you can cancel and get everything back.')}</p><${Btn} kind="danger small" onClick=${() => act('cancel_late', job)}>${t('Cancel with a full refund')}</${Btn}></div>`}
      ${!C && html`<${Submit} j=${j} d=${d}/>`}`;
    extra = C ? html`${more('extra', t('Pay for extra work'))}${more('switch', t('Switch engineer'))}` : html`${more('mile', t('Report progress'))}${d.paused ? html`<button type="button" class="moreb" onClick=${() => act('resume', job)}>${t('The part arrived, restart the clock')}</button>` : more('pause', t('A part is missing or wrong'))}`;
  } else if (s === 'submitted') {
    title = C ? t('Is it what you agreed on?') : d.rework_offer ? t('The customer asks for a rework') : t('Handed in. The customer has three days.');
    const [rd, rc] = d.rework_offer || [];
    const offer = d.rework_offer && html`<blockquote>${d.rework_note}<cite>${rc ? t('Paid: {cents} extra, {n} days', { cents: rc, n: rd }) : t('Free of charge, {n} days', { n: rd })}</cite></blockquote>`;
    body = C ? html`<p>${t('Compare the photos and results below with your checks. {left}, then it counts as accepted.', { left: left(d.deadline) })}</p>${offer && html`${offer}<p class="soft">${t('Waiting for the engineer to agree. If they refuse, the jury decides.')}</p>`}
        <div class="row"><${Btn} kind="main big" onClick=${() => act('approve', job)}>${t('Accept and book the courier')}</${Btn}></div>`
      : offer ? html`${offer}<div class="row"><${Btn} onClick=${() => act('accept_rework', job)}>${t('Agree to the rework')}</${Btn}></div><p class="soft">${t('If you think the work is as agreed, do nothing here and say so in the chat. The customer can then call a jury.')}</p>`
        : html`<p class="soft">${left(d.deadline)}</p>`;
    if (C) extra = html`${more('rework', t('Ask for a rework'))}${more('jury', t('Call a jury'))}`;
  } else if (s === 'approved') {
    title = C ? t('Accepted. Waiting for the courier.') : t('Hand the parcel to the courier');
    body = C ? html`<p class="soft">${t('A courier was booked for you.')} <span class="simulated">${t('Simulated')}</span></p>` : html`<p>${t('A courier is booked. Pack the device so that it survives a fall from a table.')}</p><div class="row"><${Btn} kind="main big" onClick=${() => act('ship', job)}>${t('The courier has it')}</${Btn}><span class="simulated">${t('Simulated courier')}</span></div>`;
  } else if (s === 'shipped') {
    title = t('The parcel is on its way'); body = html`<p class="soft">${t('Couriers are simulated, so you decide when it arrives.')}</p>`;
  } else if (s === 'delivered') {
    title = C ? t('Test it, then confirm') : t('Delivered. The customer is testing it.');
    body = C ? html`<p>${t('Run the same checks again. {left}, then delivery counts as confirmed.', { left: left(d.deadline) })}</p><div class="row"><${Btn} kind="main big" onClick=${() => act('confirm', job)}>${t('It works, release 90%')}</${Btn}></div>` : html`<p class="soft">${left(d.deadline)}</p>`;
    if (C) extra = more('jury', t('Something is wrong, call a jury'));
  } else if (s === 'accepted' || s === 'closed') {
    title = s === 'closed' ? t('Finished') : C ? t('How was the work?') : t('Accepted. 90% is in your account.');
    body = html`${s === 'accepted' && html`<p>${t('The last {cents} and the bond are released when the dispute window closes. {left}.', { cents: d.held, left: left(d.deadline) })}</p>`}
      ${C && d.rating == null ? html`<${Rate} j=${j}/>` : d.rating != null ? html`<div class="rated"><${Stars} n=${d.rating}/>${d.review && html`<p>“${t(d.review)}”</p>`}</div>` : html`<p class="soft">${t('Waiting for the customer to rate the work.')}</p>`}
      ${d.receipt && html`<${Receipt} r=${d.receipt} d=${d}/>`}${s === 'closed' && !d.receipt && html`<p class="soft">${t('The receipt is signed once the customer has rated the work.')}</p>`}`;
    if (C && s === 'accepted') extra = more('jury', t('A fault appeared, call a jury'));
  } else if (s === 'disputed') {
    const c = d.cases.at(-1);
    title = c.panel.length ? t('{n} experts are judging', { n: c.size }) : t('Drawing the jury');
    body = html`<blockquote>${t(c.reason)}<cite>${t('The customer asks for: {x}', { x: c.remedy === 'refund' ? t('a refund') : t('a free rework') })}</cite></blockquote>
      ${c.reply ? html`<blockquote class="reply">${t(c.reply)}<cite>${t('The engineer')}</cite></blockquote>` : !C && html`<${Reply} j=${j}/>`}<${Draw} c=${c}/>`;
  }
  return html`<section class="card act">${title && html`<h2>${title}</h2>`}${body}${extra && html`<div class="more">${extra}</div>`}${F && html`<${F} j=${j} d=${d} done=${() => setOpen(null)}/>`}</section>`;
}
export function Draw({ c }) {
  const where = c.block_hash && (c.source === 'testnet' ? t('Bittensor testnet block {n}', { n: num(c.draw_block) }) : t('local random number, testnet was not reachable'));
  return html`<div class="draw">${c.panel.length ? html`<p>${t('Drawn by')} <b>${where}</b> <code title=${c.block_hash}>${short(c.block_hash)}</code></p>
      <div class="seats">${c.panel.map(p => html`<span class=${p.vote ? 'v-' + p.vote : ''} title=${p.id}><b>${p.id.replace('Juror ', '')}</b><small>${p.vote ? t(VERDICT[p.vote]) : p.seal ? t('sealed') : t('waiting')}</small></span>`)}</div>`
    : html`<p><span class="spin"></span> ${c.draw_block < 1e8 ? t('Testnet block {n} will pick the jurors. Nobody can know them before it is final, usually within a minute.', { n: num(c.draw_block) }) : t('A random number will pick the jurors.')}</p>`}</div>`;
}
function Submit({ j, d }) {
  const [files, setFiles] = useState([]), [vals, setVals] = useState(j.checks.map(() => '')), [note, setNote] = useState('');
  const ready = files.length && vals.every(v => v !== '');
  const ok = (c, v) => (v === '' ? null : c.kind === 'yes' ? v === true : +v >= c.low && +v <= c.high);
  return html`<div class="submit"><div class="codebox"><small>${t('Show this code at the start of the video')}</small><b>${d.code}</b></div>
    <${Upload} files=${files} onChange=${setFiles} accept="image/*,video/*" label=${t('Add photos and video')}/>
    <div class="results">${j.checks.map((c, i) => html`<div class=${ok(c, vals[i]) === false ? 'no' : ok(c, vals[i]) ? 'yes' : ''}><span>${t(c.name)}<small>${c.kind === 'yes' ? t('Yes or no') : `${c.low} – ${c.high} ${c.unit}`}</small></span>
      ${c.kind === 'yes' ? html`<span class="yn"><button type="button" aria-pressed=${vals[i] === true} onClick=${() => setVals(vals.map((v, n) => (n === i ? true : v)))}>${t('Yes')}</button><button type="button" aria-pressed=${vals[i] === false} onClick=${() => setVals(vals.map((v, n) => (n === i ? false : v)))}>${t('No')}</button></span>`
        : html`<input type="number" step="any" aria-label=${t(c.name)} value=${vals[i]} onInput=${e => setVals(vals.map((v, n) => (n === i ? e.target.value : v)))}/>`}</div>`)}</div>
    <${Field} label=${t('Notes for the customer')}><textarea rows="2" value=${note} onInput=${e => setNote(e.target.value)}></textarea></${Field}>
    <div class="row"><${Btn} kind="main big" disabled=${!ready} onClick=${() => act('submit', { job: j.id, photos: files.map(f => f.id), readings: vals.map((v, i) => (j.checks[i].kind === 'yes' ? v : +v)), note })}>${t('Hand in')}</${Btn}><${Btn} kind="ghost small" onClick=${() => act('play_next', { job: j.id }, 'demo', '')}>${t('Hand in sample proof')}</${Btn}></div></div>`;
}
function Rework({ j, d, done }) {
  const [note, setNote] = useState(''), [days, setDays] = useState(2), [paid, setPaid] = useState(false), [usd, setUsd] = useState(20);
  return html`<div class="sub"><${Field} label=${t('What should be fixed')}><textarea rows="3" value=${note} onInput=${e => setNote(e.target.value)}></textarea></${Field}>
    <div class="chips"><button type="button" aria-pressed=${!paid} onClick=${() => setPaid(false)}>${t('A check was not met: free')}</button><button type="button" aria-pressed=${paid} onClick=${() => setPaid(true)}>${t('I want something new: paid')}</button></div>
    <div class="grid2"><${Field} label=${t('Days')}><input type="number" min="1" max="30" value=${days} onInput=${e => setDays(e.target.value)}/></${Field}>${paid && html`<${Field} label=${t('Extra payment in US dollars')}><input type="number" min="1" value=${usd} onInput=${e => setUsd(e.target.value)}/></${Field}>`}</div>
    <${Btn} disabled=${!note.trim()} onClick=${async () => (await act('request_rework', { job: j.id, days, cents: paid ? Math.round(usd * 100) : 0, note })) && done()}>${t('Send the request')}</${Btn}></div>`;
}
function CallJury({ j, d, done }) {
  const [reason, setReason] = useState(''), [failed, setFailed] = useState([]), [remedy, setRemedy] = useState('rework'), [chat, setChat] = useState(true), [files, setFiles] = useState([]);
  const { view } = useApp(), cost = d.panel_size * view.terms.juror_fee_cents;
  return html`<div class="sub"><p>${t('{n} independent experts vote. You advance {cents}, and the losing side pays it. The verdict binds both of you.', { n: d.panel_size, cents: cost })}</p>
    <fieldset><legend>${t('Which checks failed?')}</legend>${j.checks.map((c, i) => html`<label class="check"><input type="checkbox" checked=${failed.includes(i)} onChange=${() => setFailed(failed.includes(i) ? failed.filter(x => x !== i) : [...failed, i])}/><span>${t(c.name)}</span></label>`)}</fieldset>
    <${Field} label=${t('What is wrong')}><textarea rows="3" value=${reason} onInput=${e => setReason(e.target.value)}></textarea></${Field}>
    <${Upload} files=${files} onChange=${setFiles} accept="image/*,video/*" label=${t('Add photos or video')}/>
    <div class="chips"><button type="button" aria-pressed=${remedy === 'rework'} onClick=${() => setRemedy('rework')}>${t('I want it fixed')}</button><button type="button" aria-pressed=${remedy === 'refund'} onClick=${() => setRemedy('refund')}>${t('I want my money back')}</button></div>
    <label class="check"><input type="checkbox" checked=${chat} onChange=${e => setChat(e.target.checked)}/><span>${t('Let the jury read our chat')}</span></label>
    <${Btn} disabled=${!reason.trim()} onClick=${() => act('open_dispute', { job: j.id, reason, remedy, failed, files: files.map(f => f.id), share_chat: chat })}>${t('Call the jury for {cents}', { cents: cost })}</${Btn}></div>`;
}
function Switch({ j, d }) {
  const back = d.held - d.switch_pays;
  return html`<div class="sub"><p>${d.state === 'funded' ? t('Work has not started. {name} gets 10%, and {cents} comes back to you.', { name: engineer(d.engineer).name, cents: back }) : t('The engineer keeps {a} for the progress you both signed, and {b} comes back to you.', { a: money(d.switch_pays), b: money(back) })}</p>
    <p class="soft">${t('The parts are yours. The engineer sends them on within 2 days.')}</p><${Btn} kind="danger" onClick=${() => act('switch_engineer', { job: j.id })}>${t('End this order and choose again')}</${Btn}></div>`;
}
function Extra({ j, done }) {
  const [usd, setUsd] = useState(20), [note, setNote] = useState('');
  return html`<div class="sub"><p class="soft">${t('For work that was not on the agreed list. It is held like the rest.')}</p><div class="grid2"><${Field} label=${t('Extra payment in US dollars')}><input type="number" min="1" value=${usd} onInput=${e => setUsd(e.target.value)}/></${Field}><${Field} label=${t('For what')}><input value=${note} onInput=${e => setNote(e.target.value)}/></${Field}></div>
    <${Btn} disabled=${!note.trim()} onClick=${async () => (await act('add_extra', { job: j.id, cents: Math.round(usd * 100), note })) && done()}>${t('Pay into escrow')}</${Btn}></div>`;
}
function Pause({ j, done }) {
  const [note, setNote] = useState('');
  return html`<div class="sub"><p class="soft">${t('The clock stops until the right part is here.')}</p><${Field} label=${t('Which part, and what is wrong')}><input value=${note} onInput=${e => setNote(e.target.value)}/></${Field}><${Btn} disabled=${!note.trim()} onClick=${async () => (await act('pause', { job: j.id, note })) && done()}>${t('Pause the clock')}</${Btn}></div>`;
}
function Milestone({ j, d, done }) {
  const [p, setP] = useState(Math.max(50, d.milestone / 100));
  return html`<div class="sub"><${Field} label=${t('{n}% done', { n: p })}><input type="range" min=${Math.max(10, d.milestone / 100)} max="100" step="10" value=${p} onInput=${e => setP(+e.target.value)}/></${Field}><${Btn} onClick=${async () => (await act('propose_milestone', { job: j.id, bps: p * 100 })) && done()}>${t('Ask the customer to sign')}</${Btn}></div>`;
}
function Reply({ j }) {
  const [text, setText] = useState('');
  return html`<div class="sub"><${Field} label=${t('Your side of the story')}><textarea rows="3" value=${text} onInput=${e => setText(e.target.value)}></textarea></${Field}><${Btn} disabled=${!text.trim()} onClick=${() => act('reply_case', { job: j.id, text })}>${t('Add to the case')}</${Btn}></div>`;
}
function Rate({ j }) {
  const [n, setN] = useState(0), [text, setText] = useState('');
  return html`<div class="ratebox"><${Stars} n=${n} onPick=${setN}/><${Field} label=${t('A sentence for the next customer (optional)')}><input value=${text} onInput=${e => setText(e.target.value)}/></${Field}><${Btn} disabled=${!n} onClick=${() => act('rate', { job: j.id, stars: n, text })}>${t('Rate the work')}</${Btn}></div>`;
}

// -- evidence ----------------------------------------------------------------
export function Results({ checks, sub, failed = [] }) {
  return html`<ul class="checks">${checks.map((c, i) => { const v = sub?.readings[i], ok = sub?.ok[i], no = failed.includes(i); return html`<li class=${no ? 'contested' : ok === false ? 'no' : ok ? 'yes' : ''}><i></i><span>${t(c.name)}<small>${c.kind === 'yes' ? t('Yes or no') : `${c.low} – ${c.high} ${c.unit}`}</small></span>
    ${sub && html`<b>${v === true ? t('Yes') : v === false ? t('No') : `${v} ${c.unit}`}</b>`}${no && html`<em>${t('Customer says it fails')}</em>`}</li>`; })}</ul>`;
}
function HandIn({ j, d }) {
  const s = d.submissions.at(-1), c = d.cases.at(-1);
  return html`<section class="card"><h2>${t('Proof handed in')}</h2><${Files} list=${s.photos}/><${Results} checks=${j.checks} sub=${s} failed=${d.state === 'disputed' ? c.failed : []}/>
    ${s.note && html`<p class="notes">${t(s.note)}</p>`}<p class="small">${t('Code for the video: {code}. Handed in {when}.', { code: s.code, when: ago(s.at) })}${d.submissions.length > 1 ? ' ' + t('Hand-in {n}, after a rework.', { n: d.submissions.length }) : ''}</p></section>`;
}
function Verdicts({ j, d }) {
  const done = d.cases.filter(c => c.verdict);
  return done.map(c => html`<section class="card"><h2>${t('Jury verdict: {x}', { x: t(VERDICT[c.verdict]) })}</h2><blockquote>${t(c.reason)}</blockquote><${Draw} c=${c}/>${c.note && html`<p class="notes">${t(c.note)}</p>`}</section>`);
}
function Spec({ j }) {
  const d = current(j), q = d && j.talks[d.engineer]?.quote;
  return html`<section class="card"><h2>${t('What was agreed')}</h2><p>${t(j.brief)}</p><${Skills} list=${j.skills}/><${Files} list=${j.files}/>
    ${!d?.submissions.length && html`<h3>${t('Checks it must pass')}</h3><${Results} checks=${j.checks}/>`}
    <h3>${t('Parts list')}</h3><div class="scroll"><table class="bom"><tbody>${j.bom.map((b, i) => html`<tr><th>${b.ref}</th><td>${b.part}${q?.bom[i] && !q.bom[i].ok && html`<small class="flag">${t(q.bom[i].note)}</small>`}${d?.parts_ordered && d.cart?.lines[i].part && d.cart.lines[i].part.mpn !== b.part && html`<small class="soft">${t('Bought: {x}', { x: d.cart.lines[i].part.mpn })}</small>`}</td><td class="r">× ${b.qty}</td></tr>`)}</tbody></table></div>
    ${d && html`<p class="small">${t('Locked by both sides.')} <code title=${d.spec_hash}>${short(d.spec_hash)}</code></p>`}</section>`;
}

// -- money and chat ----------------------------------------------------------
const nameOf = (acc, d) => {
  const kind = acc.split(':')[0];
  return { escrow: t('Escrow'), bond: t('Bond'), jury: t('Jury fund'), customer: t('Customer'), platform: t('Platform'), burn: t('Burn fund'), parts: t('Parts shop'), juror: t('Juror'), world: t('Outside') }[kind] || engineer(acc)?.name || acc;
};
function Books({ d }) {
  // one line per memo: nine jurors paid at once is one event
  const rows = [];
  for (const e of d.entries) {
    const last = rows.at(-1), to = nameOf(e.to, d);
    if (last && last.memo === e.memo && last.toName === to && last.at === e.at) { last.cents += e.cents; last.n++; } else rows.push({ ...e, toName: to, n: 1 });
  }
  return html`<table class="books"><tbody>${rows.map(r => html`<tr><td>${t(r.memo)}<small>${nameOf(r.from, d)} → ${r.toName}${r.n > 1 ? ' × ' + r.n : ''}</small></td><td class="r">${money(r.cents)}</td></tr>`)}</tbody></table>`;
}
function Money({ d }) {
  const { role } = useApp();
  return html`<section class="card moneyc"><h2>${t('Money')}</h2>
    <dl class="sums"><div class="big"><dt>${t('Held in escrow')}</dt><dd>${money(d.held)}</dd></div><div><dt>${t('Engineer’s bond')}</dt><dd>${money(d.bond)}</dd></div>
      ${d.parts_ordered && d.cart && html`<div><dt>${t('Parts, paid to the shop')}</dt><dd>${money(d.cart.cents)}</dd></div>`}
      ${d.released > 0 && html`<div><dt>${t('Paid to the engineer')}</dt><dd>${money(d.released - d.fee_paid)}</dd></div>`}${d.late_fee > 0 && html`<div><dt>${t('Returned for lateness')}</dt><dd>${money(d.late_fee)}</dd></div>`}</dl>
    ${d.entries.length > 0 && html`<details><summary>${t('Every movement')}</summary><${Books} d=${d}/></details>`}<p class="simulated">${t('Test money in a real double-entry ledger')}</p></section>`;
}
function Chat({ j, eng, talk, many }) {
  const { role } = useApp(), [text, setText] = useState(''), [files, setFiles] = useState([]), box = useRef();
  useEffect(() => { if (box.current) box.current.scrollTop = 1e6; }, [talk.chat.length]);
  const closed = talk.state === 'closed', name = role === 'customer' ? engineer(eng).name : j.customer;
  const send = async e => { e.preventDefault(); if (!text.trim() && !files.length) return; if (await act('say', { job: j.id, engineer: role === 'customer' ? eng : undefined, text, files: files.map(f => f.id) })) { setText(''); setFiles([]); } };
  return html`<section class="card chat"><h2>${name}${closed && html` <${Tag}>${t('Closed')}</${Tag}>`}</h2><p class="small">${t('Private to the two of you')}</p>
    <div class="msgs" ref=${box}>${talk.chat.map(m => html`<div class=${m.from === 'platform' ? 'sys' : m.from === role ? 'me' : 'them'}>${m.text && html`<p>${t(m.text, m.args)}</p>`}<${Files} list=${m.files}/><small>${ago(m.at)}</small></div>`)}</div>
    ${!closed && html`<form onSubmit=${send}><textarea rows="1" aria-label=${t('Message')} placeholder=${t('Write a message')} value=${text} onInput=${e => setText(e.target.value)} onKeyDown=${e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) send(e); }}></textarea><${Btn} type="submit" kind="main small">${t('Send')}</${Btn}></form><${Upload} files=${files} onChange=${setFiles} label=${t('Add a file')}/>`}</section>`;
}

function Receipt({ r, d }) {
  const p = r.parts, line = (a, b) => html`<div><dt>${a}</dt><dd>${b}</dd></div>`;
  const signed = Object.keys(r.signatures).length === 2;
  return html`<section class="receipt"><h3>${t('Order receipt')}</h3><p class="q"><b>${num(r.quality, 2)}</b><span>${t('quality, the number validators use')}</span></p>
    <dl>${line(t('Checks passed, 50%'), pct(p.checks))}${line(t('On time, 20%'), p.on_time ? t('Yes') : t('No'))}${line(t('Rating, 20%'), `${p.rating} / 5`)}${line(t('No rework, 10%'), p.reworked ? t('No') : t('Yes'))}${p.lost && line(t('Lost dispute'), t('Quality is 0'))}
      ${line(t('Owed to the alpha burn'), money(d.burn_due))}${line(t('Most it can earn on chain'), money(r.most_reward))}${line(t('Design hash'), html`<code>${short(r.spec_hash)}</code>`)}
      ${line(t('Customer signature'), html`<code>${signed ? short(r.signatures.customer) : t('not available in this preview')}</code>`)}${line(t('Engineer signature'), html`<code>${signed ? short(r.signatures.miner) : t('not available in this preview')}</code>`)}</dl>
    <p class="verdict">${signed ? t('Checked with the validator code: {x}.', { x: t(r.rejected) }) : ''} ${t('This page does not burn alpha, so validators would not count the order yet.')}</p></section>`;
}
