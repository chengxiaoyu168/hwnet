import { html, t, orders, useApp, useState, useEffect, useRef, money, num, km, pct, Btn, Chip, Stars, Skills, Tag, Field, Empty, SKILL, act, go, app, engineer, say, keep } from './lib.js';

const SORTS = [['distance', 'Nearest'], ['rating', 'Best rated'], ['rank', 'Leaderboard'], ['price', 'Lowest rate'], ['speed', 'Fastest']];
const RINGS = [100, 1000, 5000, 15000];
const radius = d => 34 + 196 * Math.min(1, Math.log1p(d / 60) / Math.log1p(20000 / 60));

export function Find({ jobId }) {
  const { view, setup } = useApp();
  const jobs = (view?.jobs || []).filter(j => j.own && j.open);
  const job = jobs.find(j => j.id === jobId);
  const saved = JSON.parse(keep('sessionStorage', 'hwnet-find') || 'null');
  const [f, setF] = useState(saved || { sort_by: ['rank', 'distance'], skills: [], online: false, max_km: '', min_stars: '', city: 'London' });
  const [found, setFound] = useState(null), [hot, setHot] = useState(null), [wave, setWave] = useState(null);
  const change = x => { const next = { ...f, ...x }; setF(next); keep('sessionStorage', 'hwnet-find', JSON.stringify(next)); };
  const place = job || (c => c && { city: c[0], lat: c[1], lon: c[2] })(setup?.cities.find(c => c[0] === f.city));
  const skills = job ? job.skills : f.skills;
  const key = JSON.stringify([f, place?.lat, skills, view?.version]);
  const run = async () => {
    if (!place) return;
    const r = await app.api.call('find', { lat: place.lat, lon: place.lon, sort_by: f.sort_by, skills, online: f.online, max_km: f.max_km || null, min_stars: f.min_stars || null });
    if (r.found) setFound(r.found);
  };
  useEffect(() => { run(); }, [key]);
  if (!view || !setup) return null;
  const toggle = (list, x) => (list.includes(x) ? list.filter(y => y !== x) : [...list, x]);
  const assign = async () => {
    const r = await act('auto_assign', { job: job.id, sort_by: f.sort_by, max_km: f.max_km || null, min_stars: f.min_stars || null });
    if (!r) return;
    const { invited, accepted } = r.result;
    for (let i = 0; i <= invited.length; i++) { setWave({ invited, shown: i }); await new Promise(z => setTimeout(z, 380)); }
    setWave({ invited, shown: invited.length, accepted });
    await new Promise(z => setTimeout(z, 1300));
    go('#order-' + job.id);
  };
  return html`<main class="wrap page">
    <header class="head"><div><h1>${job ? t('Choose an engineer') : t('Find engineers')}</h1>
      ${job ? html`<p class="soft">${t('For {title}. Everyone below has the skills it needs and free capacity.', { title: t(job.title) })}</p>` : html`<p class="soft">${t('Tick what matters to you. Several ticks count equally.')}</p>`}</div>
      ${job && html`<${Btn} kind="main big" onClick=${assign}>${t('Assign one for me')}</${Btn}>`}
      ${!job && jobs.length > 0 && html`<div class="row">${jobs.map(j => html`<a class="btn line" href=${'#find-' + j.id}>${t('Match “{title}”', { title: t(j.title) })}</a>`)}</div>`}</header>
    <section class="finder">
      <div class="radar-box"><${Radar} found=${found || []} hot=${hot} setHot=${setHot} place=${place} wave=${wave}/>
        ${wave && html`<div class="wave"><b>${wave.accepted ? t('{name} accepted', { name: engineer(wave.accepted).name }) : t('Asking {n} engineers who are online', { n: wave.invited.length })}</b><small>${t('Answers are simulated')}</small></div>`}</div>
      <div class="filters">
        <fieldset><legend>${t('Sort by')}</legend><div class="chips">${SORTS.map(([k, name]) => html`<button type="button" aria-pressed=${f.sort_by.includes(k)} onClick=${() => change({ sort_by: toggle(f.sort_by, k) })}>${t(name)}</button>`)}</div></fieldset>
        ${!job && html`<fieldset><legend>${t('Skills needed')}</legend><div class="chips">${view.skills.map(s => html`<button type="button" aria-pressed=${f.skills.includes(s)} onClick=${() => change({ skills: toggle(f.skills, s) })}>${t(SKILL[s])}</button>`)}</div></fieldset>`}
        <div class="grid3">
          ${!job && html`<${Field} label=${t('Your city')}><select value=${f.city} onChange=${e => change({ city: e.target.value })}>${setup.cities.map(c => html`<option value=${c[0]}>${t(c[0])}</option>`)}</select></${Field}>`}
          <${Field} label=${t('Distance')}><select value=${f.max_km} onChange=${e => change({ max_km: e.target.value })}><option value="">${t('Any')}</option>${[500, 2000, 5000, 10000].map(x => html`<option value=${x}>${t('Within {n} km', { n: num(x) })}</option>`)}</select></${Field}>
          <${Field} label=${t('Rating')}><select value=${f.min_stars} onChange=${e => change({ min_stars: e.target.value })}><option value="">${t('Any')}</option>${[4, 4.5, 4.8].map(x => html`<option value=${x}>${t('{n} and up', { n: x })}</option>`)}</select></${Field}>
        </div>
        <label class="check"><input type="checkbox" checked=${f.online} onChange=${e => change({ online: e.target.checked })}/><span>${t('Only engineers who are online now')}</span></label>
        <p class="count"><b>${found ? found.length : '–'}</b> ${t('engineers fit')}</p>
      </div>
    </section>
    <section class="people">${(found || []).map((m, i) => html`<${Person} key=${m.id} m=${m} i=${i} job=${job} hot=${hot === m.id} setHot=${setHot}/>`)}
      ${found && !found.length && html`<${Empty} title=${t('Nobody fits all of these filters')}><p>${t('Allow more distance or a lower rating.')}</p></${Empty}>`}</section>
    <p class="small">${t('All engineers shown are sample profiles.')}</p>
  </main>`;
}

function Person({ m, i, job, hot, setHot }) {
  const e = engineer(m.id);
  if (!e) return null;
  const talk = job?.talks?.[e.id];
  const open = async () => { if (await act('open_design', { job: job.id, engineer: e.id })) go('#order-' + job.id); };
  return html`<article class=${'person' + (hot ? ' hot' : '')} onMouseEnter=${() => setHot(e.id)} onMouseLeave=${() => setHot(null)}>
    <span class="nth">${i + 1}</span><${Chip} name=${e.name} size=${56} online=${e.online}/>
    <div class="who"><h3><a href=${'#engineer-' + e.id}>${e.name}</a>${e.standing.orders < 3 && html`<${Tag} tone="mint">${t('New')}</${Tag}>`}</h3>
      <p>${t(e.city)}, ${km(m.km)}</p><${Skills} list=${e.skills}/></div>
    <dl><div><dt>${t('Rating')}</dt><dd>${e.standing.stars ? num(e.standing.stars, 1) : '–'}<small>${orders(e.standing.orders)}</small></dd></div>
      <div><dt>${t('Rank')}</dt><dd>${e.place}<small>${t('of {n}', { n: app.view.engineers.length })}</small></dd></div>
      <div><dt>${t('Rate')}</dt><dd>${money(e.rate)}<small>${t('per hour')}</small></dd></div>
      <div><dt>${t('Usual time')}</dt><dd>${e.turnaround}<small>${t('days')}</small></dd></div></dl>
    <div class="fit" title=${t('How well this engineer matches what you ticked')}><b>${pct(m.fit)}</b><small>${t('fit')}</small></div>
    ${job ? html`<${Btn} kind=${i ? 'line' : 'main'} onClick=${open}>${talk?.state === 'asked' ? t('Accept their request') : t('Open my design')}</${Btn}>` : html`<a class="btn line" href=${'#engineer-' + e.id}>${t('Profile')}</a>`}
  </article>`;
}

function Radar({ found, hot, setHot, place, wave }) {
  const at = m => { const a = (m.bearing - 90) * Math.PI / 180, r = radius(m.km); return [250 + r * Math.cos(a), 250 + r * Math.sin(a)]; };
  const named = new Set(found.slice(0, 5).map(m => m.id));
  return html`<svg class="radar" viewBox="0 0 500 500" role="img" aria-label=${t('Engineers by distance and direction from {city}', { city: t(place?.city) })}>
    <defs><radialGradient id="rg"><stop offset="0" stop-color="#1B5E45" stop-opacity=".55"/><stop offset="1" stop-color="#0F2A20" stop-opacity=".25"/></radialGradient></defs>
    <circle cx="250" cy="250" r="232" fill="url(#rg)"/>
    ${RINGS.map(d => html`<g><circle cx="250" cy="250" r=${radius(d)} class="ring"/><text x=${250 - radius(d) * 0.5} y=${250 - radius(d) * 0.866 + 15} class="ringt">${num(d)} km</text></g>`)}
    ${[0, 45, 90, 135].map(a => html`<line x1=${250 - 232 * Math.cos(a * Math.PI / 180)} y1=${250 - 232 * Math.sin(a * Math.PI / 180)} x2=${250 + 232 * Math.cos(a * Math.PI / 180)} y2=${250 + 232 * Math.sin(a * Math.PI / 180)} class="ray"/>`)}
    <text x="250" y="13" class="north">${t('N')}</text>
    ${[...found].reverse().map(m => {
      const e = engineer(m.id); if (!e) return null;
      const [x, y] = at(m), big = named.has(m.id), k = wave ? wave.invited.indexOf(m.id) : -1;
      const lit = hot === m.id || (wave && (wave.accepted ? wave.accepted === m.id : k >= 0 && k < wave.shown));
      const right = x < 330;
      return html`<g class=${'dot' + (big ? ' big' : '') + (lit ? ' lit' : '')} onMouseEnter=${() => setHot(m.id)} onMouseLeave=${() => setHot(null)} onClick=${() => go('#engineer-' + m.id)}>
        ${lit && html`<line x1="250" y1="250" x2=${x} y2=${y} class="beam"/>`}
        <circle cx=${x} cy=${y} r="16" fill="transparent"/><circle cx=${x} cy=${y} r=${lit ? 10 : big ? 7.5 : 5} class=${e.online ? 'on' : 'off'}/>
        ${(big || lit) && html`<text x=${x + (right ? 13 : -13)} y=${y + 5} text-anchor=${right ? 'start' : 'end'}>${e.name.split(' ')[0]}</text>`}</g>`;
    })}
    <circle cx="250" cy="250" r="7" fill="#F2EFE6"/><text x="250" y="274" class="you">${t(place?.city)}</text></svg>`;
}

const PARTS = [['work', 'Checks passed'], ['on_time', 'On time'], ['rating', 'Customer rating'], ['disputes', 'No lost disputes'], ['exam', 'Fault-finding exam']];

export function Board() {
  const { view } = useApp();
  if (!view) return null;
  const { shares, confidence, window_days } = view.terms;
  return html`<main class="wrap page"><header class="head"><div><h1>${t('Leaderboard')}</h1>
      <p class="soft">${t('Counts the last {n} days. Auto-assigned jobs go to the top first, so good work brings more work.', { n: window_days })}</p></div></header>
    <div class="scroll"><table class="board"><thead><tr><th></th><th>${t('Engineer')}</th><th>${t('Score')}</th>${PARTS.map(([k, n]) => html`<th class="r">${t(n)}<small>${pct(shares[k])}</small></th>`)}<th class="r">${t('Orders')}</th></tr></thead>
      <tbody>${view.engineers.map(e => html`<tr key=${e.id} class=${e.place <= 3 ? 'top' : ''} onClick=${() => go('#engineer-' + e.id)}>
        <td class="place">${e.place}</td><td><a class="name" href=${'#engineer-' + e.id}><${Chip} name=${e.name} size=${38} online=${e.online}/><span><b>${e.name}</b><small>${t(e.city)}</small></span></a></td>
        <td class="score"><b>${num(e.standing.score * 100, 1)}</b><i style=${{ '--w': pct(e.standing.score) }}></i></td>
        ${PARTS.map(([k]) => html`<td class="r">${k === 'exam' ? (e.exam == null ? '–' : pct(e.exam)) : !e.standing.orders ? '–' : k === 'rating' ? (e.standing.stars ? num(e.standing.stars, 1) : '–') : pct(e.standing.parts[k])}</td>`)}
        <td class="r">${e.standing.orders}</td></tr>`)}</tbody></table></div>
    <div class="two notes"><p>${t('Volume adds no points. It decides how far a score is trusted: score × orders ÷ (orders + {n}). One five-star order cannot pass fifty good ones.', { n: confidence })}</p>
      <p>${t('This list decides who is offered work. The weights that validators set on chain are separate: see the Network page. All profiles and their history are samples.')}</p></div></main>`;
}

export function Profile({ id }) {
  const { view, role, who } = useApp();
  const e = engineer(id);
  if (!view) return null;
  if (!e) return html`<main class="wrap page"><${Empty} title=${t('This engineer does not exist')}><a class="btn line" href="#find">${t('Find engineers')}</a></${Empty}></main>`;
  const jobs = view.jobs.filter(j => role === 'customer' && j.own && j.open && j.skills.every(s => e.skills.includes(s)));
  return html`<main class="wrap page profile"><header class="head"><${Chip} name=${e.name} size=${112} online=${e.online}/>
      <div><h1>${e.name}</h1><p class="soft">${t(e.city)}. ${e.languages.map(l => t(l)).join(', ')}. ${e.online ? t('Online now') : t('Offline')}</p>${e.bio && html`<p class="lead">${t(e.bio)}</p>`}<${Skills} list=${e.skills}/></div></header>
    <section class="figures"><div><b>${e.place}</b><span>${t('on the leaderboard')}</span></div><div><b>${e.standing.stars ? num(e.standing.stars, 1) : '–'}</b><span>${t('average of {n} orders', { n: e.standing.orders })}</span></div>
      <div><b>${money(e.rate)}</b><span>${t('per hour')}</span></div><div><b>${e.free}</b><span>${t('orders they can take now')}</span></div></section>
    <section class="two"><div class="card"><h2>${t('Proof of skill')}</h2>
        <${Meter} name=${t('Fault-finding exam')} v=${e.exam} none=${t('Not examined yet')}/><${Meter} name=${t('Standard build')} v=${e.build} none=${t('Not built yet')}/>
        ${PARTS.slice(0, 4).map(([k, n]) => html`<${Meter} name=${t(n)} v=${e.standing.orders ? e.standing.parts[k] : null} none=${t('No orders yet')}/>`)}
        <p class="small">${t('Sample scores. On the subnet, validators examine every registered miner each round.')}</p></div>
      <div class="card"><h2>${t('Last {n} days', { n: view.terms.window_days })}</h2>${e.history.length ? html`<div class="beads" role="img" aria-label=${orders(e.standing.orders)}>${e.history.map(h => html`<i class=${h.lost ? 'bad' : h.stars >= 5 ? 's5' : h.stars === 4 ? 's4' : 's3'} title=${(h.lost ? t('Lost a dispute') : t('{n} of 5', { n: h.stars ?? '–' })) + (h.on_time ? '' : ', ' + t('late'))}></i>`)}</div>
          <p class="key"><span><i class="s5"></i>${t('5 stars')}</span><span><i class="s4"></i>${t('4 stars')}</span><span><i class="s3"></i>${t('3 or fewer')}</span><span><i class="bad"></i>${t('Lost a dispute')}</span></p>` : html`<p class="soft">${t('No finished orders yet. Small jobs keep a share for newcomers.')}</p>`}
        ${jobs.map(j => html`<${Btn} kind="main" onClick=${async () => { if (await act('open_design', { job: j.id, engineer: e.id })) go('#order-' + j.id); }}>${t('Open “{title}” to {name}', { title: t(j.title), name: e.name })}</${Btn}>`)}</div></section></main>`;
}
export const Meter = ({ name, v, none }) => html`<div class="meter"><span>${name}</span><b>${v == null ? none : pct(v)}</b><i style=${{ '--w': pct(v || 0) }}></i></div>`;
