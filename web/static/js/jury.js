import { html, t, useApp, useState, useTick, ago, money, num, Btn, Files, Empty, Tag, act } from './lib.js';
import { Results, Draw, VERDICT, Pic } from './order.js';

const last = j => j.deals[0].cases.at(-1);
export function Cases() {
  const { view } = useApp();
  if (!view) return null;
  const open = view.jobs.filter(j => !last(j).verdict), done = view.jobs.filter(j => last(j).verdict);
  const row = j => { const c = last(j); return html`<a class=${'order' + (c.verdict ? '' : ' mine')} href=${'#case-' + j.id}><${Pic} name=${j.image}/><div><h3>${t(j.title)}</h3><p>${t('{n} jurors', { n: c.panel.length || c.size })}, ${ago(c.at)}</p></div>
    <div class="next"><${Tag} tone=${c.verdict ? '' : 'copper'}>${c.verdict ? t(VERDICT[c.verdict]) : c.panel.length ? t('Needs your vote') : t('Drawing the jury')}</${Tag}></div></a>`; };
  return html`<main><section class="juryhead"><div class="wrap"><h1>${t('Jury cases')}</h1><p class="lead">${t('You see the evidence, not the names. Votes stay sealed until every juror has voted.')}</p></div></section>
    <div class="wrap page"><div class="orders">${open.map(row)}</div>${!open.length && html`<${Empty} title=${t('No open cases')}><p>${t('Open a delivered order as the customer and call a jury to see one.')}</p></${Empty}>`}
      ${done.length > 0 && html`<h2>${t('Decided')}</h2><div class="orders">${done.map(row)}</div>`}
      <div class="two notes"><p>${t('Jurors are drawn from experts with the right skill who never traded with either side. More than half must agree. If not, two more vote.')}</p><p>${t('Each juror earns {cents} per case, paid by the losing side. The other jurors here are simulated.', { cents: view.terms.juror_fee_cents })}</p></div></div></main>`;
}

export function CasePage({ id }) {
  const { view } = useApp(), [pick, setPick] = useState(''), [note, setNote] = useState('');
  useTick();
  if (!view) return null;
  const j = view.jobs.find(x => x.id === id);
  if (!j?.deals) return html`<main class="wrap page"><${Empty} title=${t('There is no case for this order')}><a class="btn line" href="#jury">${t('All cases')}</a></${Empty}></main>`;
  const d = j.deals[0], c = last(j), s = d.submissions.at(-1), n = v => c.panel.filter(p => p.vote === v).length;
  return html`<main class="wrap page case"><header class="ohead"><${Pic} name=${j.image}/><div><h1>${t(j.title)}</h1><p class="soft">${t('Case {id}, filed {when}', { id: j.id, when: ago(c.at) })}</p></div>
      ${c.verdict ? html`<${Tag} tone="mint">${t('Decided')}</${Tag}>` : c.seat && html`<${Tag} tone="copper">${t('You sit in for {x}', { x: t('Juror {n}', { n: c.seat.replace('Juror ', '') }) })}</${Tag}>`}</header>
    <div class="cols"><div class="mainc">
      <section class="sides"><blockquote><h2>${t('The customer says')}</h2><p>${t(c.reason)}</p><cite>${t('Asks for: {x}', { x: c.remedy === 'refund' ? t('a refund') : t('a free rework') })}</cite></blockquote>
        <blockquote><h2>${t('The engineer says')}</h2><p>${c.reply ? t(c.reply) : t('No answer yet.')}</p></blockquote></section>
      <section class="card"><h2>${t('Agreed checks and reported results')}</h2>${s && html`<${Results} checks=${j.checks} sub=${s} failed=${c.failed}/><${Files} list=${s.photos}/>${s.note && html`<p class="notes">${t(s.note)}</p>`}`}<${Files} list=${c.files}/></section>
      ${c.chat && html`<section class="card"><h2>${t('Chat, shared by the customer')}</h2><div class="transcript">${c.chat.map(m => html`<p><b>${m.from === 'customer' ? t('Customer') : t('Engineer')}</b>${t(m.text, m.args)}</p>`)}</div></section>`}
      <section class="card"><h2>${t('The device')}</h2><p>${t(j.brief)}</p></section>
    </div><aside class="rail"><section class="card stick">
      ${c.verdict ? html`<h2>${t(VERDICT[c.verdict])}</h2><p>${t('{a} of {b} jurors voted for this.', { a: n(c.verdict), b: c.panel.length })}</p><${Draw} c=${c}/><p class="small">${t('The money moved by this verdict alone. Nobody can override it.')}</p><a class="btn line" href="#jury">${t('All cases')}</a>`
        : c.panel.length ? html`<h2>${t('Your verdict')}</h2><div class="picks">${Object.entries(VERDICT).map(([k, v]) => html`<button type="button" aria-pressed=${pick === k} onClick=${() => setPick(k)}>${t(v)}</button>`)}</div>
          <textarea rows="3" aria-label=${t('Reason')} placeholder=${t('Your reason, shown to both sides')} value=${note} onInput=${e => setNote(e.target.value)}></textarea>
          <${Btn} kind="main big wide" disabled=${!pick} onClick=${() => act('vote', { job: j.id, verdict: pick, note }, 'juror', 'juror')}>${t('Seal my vote')}</${Btn}><${Draw} c=${c}/>`
          : html`<h2>${t('Drawing the jury')}</h2><${Draw} c=${c}/>`}</section></aside></div></main>`;
}
