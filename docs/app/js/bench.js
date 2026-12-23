import { html, t, useApp, useState, money, num, ago, Btn, Chip, Skills, Tag, Field, Empty, act, app, setRole, go, engineer, SKILL } from './lib.js';
import { Row, Pic, current } from './order.js';

export function Bench() {
  const { view, who } = useApp(), [asked, setAsked] = useState({}), [fit, setFit] = useState(false), [join, setJoin] = useState(false);
  const me = engineer(who);
  const [addr, setAddr] = useState(null);
  if (!view || view.role !== 'engineer' || !me) return null;
  const mine = view.jobs.filter(j => j.inside && (!j.open || j.talk !== 'closed')), jobs = view.jobs.filter(j => j.open && !j.inside && j.talk !== 'closed');
  const can = j => j.skills.every(s => me.skills.includes(s)), shown = jobs.filter(j => !fit || can(j));
  const done = mine.filter(j => current(j)?.state === 'closed'), active = mine.filter(j => !done.includes(j)).sort((a, b) => (b.turn?.who === 'engineer') - (a.turn?.who === 'engineer'));
  return html`<main class="wrap page bench"><header class="head"><${Chip} name=${me.name} size=${84} online=${me.online}/><div><h1>${me.name}</h1><p class="soft">${t(me.city)}, ${t('rank {n}', { n: me.place })}, ${t('{cents} in the test wallet', { cents: view.wallet })}</p></div>
      <div class="row"><${Btn} kind=${me.online ? 'line' : 'main'} onClick=${() => act('set_online', { online: !me.online })}>${me.online ? t('Go offline') : t('Go online')}</${Btn}>
        <label class="pickme"><span>${t('Working as')}</span><select value=${who} onChange=${e => (e.target.value === '+' ? setJoin(true) : setRole('engineer', e.target.value))}>${[...view.engineers].sort((a, b) => a.name.localeCompare(b.name)).map(e => html`<option value=${e.id}>${e.name}</option>`)}<option value="+">${t('Join as a new engineer')}</option></select></label></div></header>
    ${join && html`<${Join} done=${() => setJoin(false)}/>`}
    <h2>${t('On your bench')}</h2>${active.length ? html`<div class="orders">${active.map(j => html`<${Row} key=${j.id} j=${j}/>`)}</div>` : html`<${Empty} title=${t('Your bench is clear')}><p>${t('Ask for a job below, or stay online and wait to be matched.')}</p></${Empty}>`}
    <div class="head sub"><h2>${t('Jobs looking for an engineer')}</h2><label class="check"><input type="checkbox" checked=${fit} onChange=${e => setFit(e.target.checked)}/><span>${t('Only what my skills cover')}</span></label></div>
    <div class="jobs">${shown.map(j => html`<article class="job" key=${j.id}><${Pic} name=${j.image}/><div class="in"><h3>${t(j.title)}</h3><p class="soft">${t(j.city)}, ${ago(j.at)}</p><${Skills} list=${j.skills}/>
        <ul>${j.checks.slice(0, 3).map(c => html`<li>${t(c.name)}${c.kind === 'range' ? `: ${c.low} – ${c.high} ${c.unit}` : ''}</li>`)}</ul>
        <div class="foot"><p><b>${money(j.budget)}</b><small>${t('{n} days, {p} kinds of parts', { n: j.days, p: j.parts })}</small></p>
          ${j.talk === 'asked' ? html`<${Tag} tone="mint">${t('Asked. Waiting for the customer.')}</${Tag}>` : html`<${Btn} disabled=${!can(j)} onClick=${() => act('ask', { job: j.id })}>${can(j) ? t('Ask for this job') : t('Skill missing')}</${Btn}>`}</div></div></article>`)}
      ${!shown.length && html`<${Empty} title=${t('No open jobs match your skills')}><p>${t('Untick the filter to see all jobs.')}</p></${Empty}>`}</div>
    <p class="small">${t('The design opens only after the customer agrees. You see the checks first, so you know what will be measured.')}</p>
    ${done.length > 0 && html`<h2>${t('Finished')}</h2><div class="orders">${done.map(j => html`<${Row} key=${j.id} j=${j}/>`)}</div>`}
    <section class="card addr"><div><h2>${t('Where parts are sent')}</h2><p class="soft">${t('Only shops and couriers get this address. Customers never see it.')}</p></div>
      <form onSubmit=${async e => { e.preventDefault(); if (await act('set_address', { text: addr ?? view.ship_to })) setAddr(null); }}><input aria-label=${t('Delivery address')} value=${addr ?? view.ship_to} onInput=${e => setAddr(e.target.value)}/><${Btn} type="submit" kind="line" disabled=${addr == null}>${t('Save')}</${Btn}></form></section></main>`;
}
function Join({ done }) {
  const { setup, view } = useApp(), [f, set] = useState({ name: '', city: 'Shenzhen', skills: [], rate: 25, turnaround: 4, ship_to: '' });
  const up = x => set({ ...f, ...x });
  const send = async e => {
    e.preventDefault();
    const c = setup.cities.find(x => x[0] === f.city), r = await act('join', { ...f, rate: Math.round(f.rate * 100), lat: c[1], lon: c[2] }, 'demo', '');
    if (r) { done(); setRole('engineer', r.result); }
  };
  return html`<form class="card join" onSubmit=${send}><h2>${t('Join as an engineer')}</h2><div class="grid3"><${Field} label=${t('Name')}><input required maxlength="40" value=${f.name} onInput=${e => up({ name: e.target.value })}/></${Field}>
      <${Field} label=${t('City')}><select value=${f.city} onChange=${e => up({ city: e.target.value })}>${setup.cities.map(c => html`<option value=${c[0]}>${t(c[0])}</option>`)}</select></${Field}><${Field} label=${t('US dollars per hour')}><input type="number" min="5" max="500" value=${f.rate} onInput=${e => up({ rate: e.target.value })}/></${Field}></div>
    <div class="chips">${view.skills.map(s => html`<button type="button" aria-pressed=${f.skills.includes(s)} onClick=${() => up({ skills: f.skills.includes(s) ? f.skills.filter(x => x !== s) : [...f.skills, s] })}>${t(SKILL[s])}</button>`)}</div>
    <${Field} label=${t('Delivery address')}><input value=${f.ship_to} onInput=${e => up({ ship_to: e.target.value })}/></${Field}>
    <div class="row"><${Btn} type="submit">${t('Join')}</${Btn}><${Btn} kind="ghost" onClick=${done}>${t('Cancel')}</${Btn}><span class="simulated">${t('This adds a profile to your sandbox. It does not register a miner on chain.')}</span></div></form>`;
}
