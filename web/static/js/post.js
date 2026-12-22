import { html, t, useApp, useState, useEffect, money, num, Btn, Field, Upload, act, app, go, say, SKILL } from './lib.js';

const blankCheck = () => ({ kind: 'range', name: '', low: '', high: '', unit: 'V' }), blankPart = () => ({ ref: '', part: '', qty: 1 });
const IDEAS = [
  { kind: 'range', name: '3.3 V rail with USB at 5 V', low: 3.2, high: 3.4, unit: 'V' }, { kind: 'range', name: 'Supply current at idle', low: 10, high: 60, unit: 'mA' },
  { kind: 'yes', name: 'Computer recognises the device over USB' }, { kind: 'yes', name: 'Runs for 12 hours without a restart' },
];
function cells(line) {
  const out = ['']; let quoted = false;
  for (const c of line) {
    if (c === '"') quoted = !quoted;
    else if (!quoted && /[,;\t]/.test(c)) out.push('');
    else out[out.length - 1] += c;
  }
  return out.map(x => x.trim());
}
let draft = null; // survives leaving the page

export function Post() {
  const { setup, view } = useApp();
  const [f, setF] = useState(draft || { title: '', brief: '', skills: [], city: 'London', budget: '', days: 4, checks: [blankCheck()], bom: [blankPart()], files: [], image: '', safe: false });
  const [fit, setFit] = useState(null), [split, setSplit] = useState(null), [paste, setPaste] = useState(null);
  const set = x => setF(old => (draft = { ...old, ...x }));
  const row = (key, i, x) => set({ [key]: f[key].map((r, n) => (n === i ? { ...r, ...x } : r)) });
  const drop = (key, i) => set({ [key]: f[key].filter((_, n) => n !== i) });
  const city = setup?.cities.find(c => c[0] === f.city), cents = Math.round(parseFloat(f.budget) * 100) || 0;
  useEffect(() => { if (city) app.api.call('find', { lat: city[1], lon: city[2], skills: f.skills }).then(r => setFit(r.found)); }, [f.city, f.skills.join(), !!setup]);
  useEffect(() => { if (cents >= 2000) app.api.call('split', { price: cents }).then(setSplit); else setSplit(null); }, [cents]);
  if (!setup) return null;
  const sample = () => { const s = setup.sample; set({ ...s, title: t(s.title), brief: t(s.brief), checks: s.checks.map(c => ({ ...c, name: t(c.name) })), budget: s.budget / 100, city: 'London', files: [] }); };
  const readParts = text => {
    // ref, part, quantity on each line; commas, tabs or semicolons, header optional
    const rows = text.split(/\r?\n/).map(cells).filter(r => r.some(Boolean));
    const out = rows.filter((r, i) => !(i === 0 && /ref|designator|part|qty|quantity/i.test(r.join(' ')) && !/\d{2}/.test(r.join('')))).map(r => {
      const q = r.findIndex((c, i) => i > 0 && /^\d+$/.test(c)), rest = r.filter((_, i) => i !== q && i !== 0).filter(Boolean);
      return { ref: r.length > 1 ? r[0] : '', part: r.length > 1 ? rest.join(' ') || r[0] : r[0], qty: q > 0 ? +r[q] : 1 };
    });
    if (!out.length) return say(t('No parts found. Use one line per part: reference, part, quantity.'), true);
    set({ bom: [...f.bom.filter(b => b.part), ...out] }); setPaste(null);
  };
  const send = async e => {
    e.preventDefault();
    const r = await act('post_job', { ...f, budget: cents, lat: city[1], lon: city[2], checks: f.checks.filter(c => c.name), bom: f.bom.filter(b => b.part), files: f.files.map(x => x.id) }, 'customer');
    if (r) { draft = null; go('#find-' + r.result); }
  };
  return html`<main class="wrap page"><header class="head"><div><h1>${t('Post a design')}</h1><p class="soft">${t('Only an engineer you choose can open the design. Others see the title, the skills and the checks.')}</p></div>
      <${Btn} kind="line" onClick=${sample}>${t('Fill in a sample')}</${Btn}></header>
    <form class="post" onSubmit=${send}><div class="sheet">
      <section><h2>${t('The device')}</h2>
        <${Field} label=${t('Title')}><input id="title" required maxlength="90" value=${f.title} onInput=${e => set({ title: e.target.value })} placeholder=${t('Desk weather display')}/></${Field}>
        <${Field} label=${t('What it is and what you need')}><textarea id="brief" required rows="4" maxlength="2000" value=${f.brief} onInput=${e => set({ brief: e.target.value })}></textarea></${Field}>
        <${Upload} files=${f.files} onChange=${files => set({ files })} label=${t('Add schematic, layout, firmware, 3D files')}/>
        <fieldset><legend>${t('Skills needed')}</legend><div class="chips">${view?.skills.map(s => html`<button type="button" aria-pressed=${f.skills.includes(s)} onClick=${() => set({ skills: f.skills.includes(s) ? f.skills.filter(x => x !== s) : [...f.skills, s] })}>${t(SKILL[s])}</button>`)}</div></fieldset>
      </section>
      <section><h2>${t('Checks it must pass')}</h2><p class="soft">${t('The engineer reports a result for each one, and a jury judges by this list. “Looks nice” cannot be measured, so it does not belong here.')}</p>
        ${f.checks.map((c, i) => html`<div class="checkrow" key=${i}><input aria-label=${t('Check')} value=${c.name} maxlength="120" placeholder=${t('3.3 V rail with USB at 5 V')} onInput=${e => row('checks', i, { name: e.target.value })}/>
          <select aria-label=${t('Type')} value=${c.kind} onChange=${e => row('checks', i, { kind: e.target.value })}><option value="range">${t('Measured')}</option><option value="yes">${t('Yes or no')}</option></select>
          ${c.kind === 'range' && html`<span class="range"><input aria-label=${t('Lowest')} type="number" step="any" value=${c.low} placeholder="3.2" onInput=${e => row('checks', i, { low: e.target.value })}/><em>${t('to')}</em><input aria-label=${t('Highest')} type="number" step="any" value=${c.high} placeholder="3.4" onInput=${e => row('checks', i, { high: e.target.value })}/><input aria-label=${t('Unit')} class="unit" value=${c.unit} maxlength="12" onInput=${e => row('checks', i, { unit: e.target.value })}/></span>`}
          <button type="button" class="x" aria-label=${t('Remove')} onClick=${() => drop('checks', i)}>×</button></div>`)}
        <div class="row"><${Btn} kind="line small" onClick=${() => set({ checks: [...f.checks, blankCheck()] })}>${t('Add a check')}</${Btn}>
          ${IDEAS.filter(x => !f.checks.some(c => c.name === t(x.name))).map(x => html`<${Btn} kind="ghost small" onClick=${() => set({ checks: [...f.checks.filter(c => c.name), { ...x, name: t(x.name) }] })}>+ ${t(x.name)}</${Btn}>`)}</div>
      </section>
      <section><h2>${t('Parts list')}</h2><p class="soft">${t('The engineer checks every line before you pay, so a wrong part does not cost another week.')}</p>
        <div class="bomhead"><span>${t('Reference')}</span><span>${t('Part')}</span><span>${t('Quantity')}</span></div>
        ${f.bom.map((b, i) => html`<div class="bomrow" key=${i}><input aria-label=${t('Reference')} value=${b.ref} placeholder="U1" onInput=${e => row('bom', i, { ref: e.target.value })}/><input aria-label=${t('Part')} value=${b.part} placeholder="ESP32-S3-WROOM-1-N8" onInput=${e => row('bom', i, { part: e.target.value })}/>
          <input aria-label=${t('Quantity')} type="number" min="1" value=${b.qty} onInput=${e => row('bom', i, { qty: e.target.value })}/><button type="button" class="x" aria-label=${t('Remove')} onClick=${() => drop('bom', i)}>×</button></div>`)}
        <div class="row"><${Btn} kind="line small" onClick=${() => set({ bom: [...f.bom, blankPart()] })}>${t('Add a part')}</${Btn}><${Btn} kind="line small" onClick=${() => setPaste(paste == null ? '' : null)}>${t('Paste or open a CSV')}</${Btn}></div>
        ${paste != null && html`<div class="paste"><textarea rows="4" value=${paste} aria-label=${t('Parts as text')} placeholder=${'U1, ESP32-S3-WROOM-1-N8, 1\nC1-C6, 100 nF 0402, 6'} onInput=${e => setPaste(e.target.value)}></textarea><div class="row"><${Btn} kind="main small" onClick=${() => readParts(paste)}>${t('Add these parts')}</${Btn}>
          <label class="btn line small"><input type="file" accept=".csv,.txt,.tsv" onChange=${async e => { const x = e.target.files[0]; if (x) readParts(await x.text()); }}/>${t('Open a CSV file')}</label></div></div>`}
      </section></div>
      <aside class="card stick"><h2>${t('Terms')}</h2>
        <div class="grid2"><${Field} label=${t('Budget in US dollars')}><input id="budget" type="number" min="20" max="10000" step="1" required value=${f.budget} placeholder="180" onInput=${e => set({ budget: e.target.value })}/></${Field}>
          <${Field} label=${t('Days to build')}><input id="days" type="number" min="1" max="60" required value=${f.days} onInput=${e => set({ days: e.target.value })}/></${Field}></div>
        <${Field} label=${t('Ship to')}><select id="city" value=${f.city} onChange=${e => set({ city: e.target.value })}>${setup.cities.map(c => html`<option value=${c[0]}>${t(c[0])}</option>`)}</select></${Field}>
        ${split && html`<dl class="sums"><div><dt>${t('Engineer receives')}</dt><dd>${money(split.engineer)}</dd></div><div><dt>${t('Platform fee, 5%')}</dt><dd>${money(split.platform + split.burn)}</dd></div>
          <div><dt>${t('Held back for 3 days')}</dt><dd>${money(split.holdback)}</dd></div><div><dt>${t('Jury, if you disagree')}</dt><dd>${t('{n} experts', { n: split.jurors })}</dd></div></dl><p class="small">${t('The fee is taken from the price. Card fees would come on top.')}</p>`}
        <p class="count"><b>${fit?.length ?? '–'}</b> ${t('engineers have these skills and free capacity')}</p>
        <label class="check"><input id="safe" type="checkbox" checked=${f.safe} onChange=${e => set({ safe: e.target.checked })}/><span>${t('It runs from USB or 5 V. No mains, large batteries, medical, car or drone parts.')}</span></label>
        <${Btn} type="submit" kind="main big wide">${t('Post and see engineers')}</${Btn}></aside></form></main>`;
}
