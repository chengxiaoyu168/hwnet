// The trial for outside engineers: three exam boards, one practice job, a few questions, and a text to send back.
import { html, t, useApp, useState, useEffect, app, act, setRole, refresh, go, say, keep, num, Btn, Field, Tag } from './lib.js';
import { Schematic, FAULT, reading } from './schematic.js';

const KEY = 'hwnet-trial', BOARDS = 3, BUDGET = 10;
const blank = () => ({ boards: [], walk: 0, answers: {} });
let trial; // survives leaving the page, and a reload
try { trial = JSON.parse(keep('localStorage', KEY)) || blank(); } catch { trial = blank(); }
const save = x => { trial = { ...trial, ...x }; keep('localStorage', KEY, JSON.stringify(trial)); };
const seed = () => [...crypto.getRandomValues(new Uint8Array(16))].map(b => b.toString(16).padStart(2, '0')).join('');
const time = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
const finished = () => trial.boards.filter(b => b.answer);

// -- 1. three boards ---------------------------------------------------------
function Exam({ redraw }) {
  const [now, setNow] = useState(Math.max(0, trial.boards.length - 1)), [task, setTask] = useState(null), [pick, setPick] = useState({});
  const b = trial.boards[now], done = finished().length;
  const load = async x => { const r = await app.api.call('exam', { seed: x.seed, measured: x.measured, answer: x.answer || null }); if (r.error) { say(r.error, true); return false; } setTask(r); return true; };
  useEffect(() => { setTask(null); setPick({}); if (b) load(b); }, [now, b?.seed]);
  const put = async x => { const next = { ...b, ...x }; if (await load(next)) { save({ boards: trial.boards.map((o, i) => (i === now ? next : o)) }); redraw(); } };
  const start = () => { save({ boards: [...trial.boards, { seed: seed(), measured: [], answer: null, from: Date.now(), seconds: 0 }] }); setNow(trial.boards.length - 1); redraw(); };
  const probe = key => { if (b.measured.includes(key)) return; if (b.measured.length >= BUDGET) return say(t('All ten readings are used. Give your answer.'), true); return put({ measured: [...b.measured, key] }); };
  const answer = () => put({ answer: [pick.part, pick.fault], seconds: Math.round((Date.now() - b.from) / 1000) });
  if (!b) {
    return html`<section class="card act exam"><h2>${t('Find the fault on three boards')}</h2>
      <p>${t('Each board has exactly one faulty part. The circuits, the readings and the grading are the same code that examines the miners on our testnet subnet. Usually an automatic program answers there, so we want to know how it feels to a person.')}</p>
      <ul class="rules"><li><b>${t('Tap a round pad')}</b><span>${t('reads its voltage to ground, with the board powered.')}</span></li><li><b>${t('Tap a resistor or the fuse')}</b><span>${t('reads its resistance in circuit, with the power off. Parts next to it count.')}</span></li><li><b>${t('Tap an LED')}</b><span>${t('runs a diode test: forward, then reverse.')}</span></li></ul>
      <p class="soft">${t('You have ten readings per board. Fewer readings score higher. The right part is worth half.')}</p>
      <div class="row"><${Btn} kind="main big" onClick=${start}>${t('Start with board 1')}</${Btn}></div></section>`;
  }
  const part = task?.parts.find(p => p.id === pick.part), r = task?.result, left = BUDGET - b.measured.length, last = task?.history.at(-1);
  const lit = task ? Object.entries(task.leds_lit) : [];
  return html`<section class="card act exam"><header class="examhead"><h2>${t('Board {n} of 3', { n: now + 1 })}</h2>
      <div class="dots" role="group" aria-label=${t('Boards')}>${[...Array(BOARDS).keys()].map(i => { const x = trial.boards[i]; return html`<button type="button" disabled=${!x} aria-pressed=${i === now} onClick=${() => setNow(i)} class=${x?.answer ? 'done' : ''}>${i + 1}</button>`; })}</div></header>
    ${task ? html`<p class="soft">${lit.map(([id, on]) => (on ? t('{part} is lit.', { part: id }) : t('{part} is dark.', { part: id }))).join(' ')} ${!r && t('Tap a pad or a part to measure it.')}</p>
    <${Schematic} task=${task} onProbe=${probe}/><p class="small swipe">${t('Swipe sideways to see the whole board.')}</p>
    <div class="benchrow"><div class="meterbox"><small>${last ? readingOf(last) : t('Meter')}</small><b class=${last ? '' : 'off'}>${last ? reading(last) : '– – –'}</b>
        <div class="ticks" role="img" aria-label=${t('{n} readings left', { n: left })}>${[...Array(BUDGET).keys()].map(i => html`<i class=${i < b.measured.length ? 'used' : ''}></i>`)}</div><small>${t('{n} readings left', { n: left })}</small></div>
      ${r ? html`<div class="verdictbox"><p class="scoreline"><b>${num(r.score * 100)}</b><span>${t('of 100 points')}</span></p>
          <h3>${r.score > 0.5 ? t('Right part and right fault.') : r.part_right ? t('Right part, but another fault.') : t('It was another part.')}</h3>
          <p>${t('{part}: {fault}', { part: r.part, fault: t(FAULT[r.fault]).toLowerCase() })}${r.fault === 'wrong_value' ? (r.factor > 1 ? t(' (ten times the marked value)') : t(' (a tenth of the marked value)')) : ''}</p>
          <p class="soft">${t('You took {n} readings in {time}.', { n: b.measured.length, time: time(b.seconds) })}</p>
          <div class="row">${done < BOARDS ? html`<${Btn} onClick=${() => (now < trial.boards.length - 1 ? setNow(trial.boards.length - 1) : start())}>${t('Next board')}</${Btn}>` : html`<a class="btn main" href="#trial" onClick=${e => { e.preventDefault(); document.getElementById('walk').scrollIntoView({ behavior: 'smooth' }); }}>${t('On to the practice job')}</a>`}</div></div>`
        : html`<div class="answer"><h3>${t('Your answer')}</h3><fieldset><legend>${t('Which part is faulty?')}</legend><div class="chips tight">${task.parts.map(p => html`<button type="button" aria-pressed=${pick.part === p.id} onClick=${() => setPick({ part: p.id, fault: task.fault_types[p.kind].length === 1 ? task.fault_types[p.kind][0] : '' })}>${p.id}</button>`)}</div></fieldset>
          ${part && html`<fieldset><legend>${t('What is wrong with {part}?', { part: part.id })}</legend><div class="chips tight">${task.fault_types[part.kind].map(f => html`<button type="button" aria-pressed=${pick.fault === f} onClick=${() => setPick({ ...pick, fault: f })}>${t(FAULT[f])}</button>`)}</div></fieldset>`}
          <div class="row"><${Btn} disabled=${!pick.part || !pick.fault} onClick=${answer}>${t('Submit answer')}</${Btn}></div></div>`}</div>`
    : html`<div class="boardbox wait" aria-busy="true"></div>`}</section>`;
}
const readingOf = h => (h.kind === 'voltage' ? t('Voltage at {node}', { node: h.target === 'V3V3' ? '3V3' : h.target }) : h.kind === 'diode' ? t('{part}, forward / reverse', { part: h.target }) : t('{part}, resistance', { part: h.target }));

// -- 2. one practice job -----------------------------------------------------
const STAGES = ['Check the parts list and quote', 'Receive the parts', 'Hand in the result', 'Get paid'];
const REACHED = { building: 2, submitted: 3, approved: 3, shipped: 3, delivered: 3, disputed: 3, accepted: 4, closed: 4 };
const myJob = () => app.view?.jobs.find(j => j.id === trial.job && j.inside);
function track() {
  const j = myJob();
  if (!j) return;
  const d = j.deals?.at(-1), at = d ? REACHED[d.state] ?? 1 : j.talks[trial.eng]?.quote ? 1 : 0;
  if (at > trial.walk) save({ walk: at });
}
async function begin() {
  const s = app.setup.sample, c = app.setup.cities.find(x => x[0] === 'London'), here = app.setup.cities.find(x => x[0] === 'Shenzhen');
  const e = await act('join', { name: t('Trial engineer'), city: here[0], lat: here[1], lon: here[2], skills: app.view.skills, rate: 2500, turnaround: 4 }, 'demo', '');
  const j = e && await act('post_job', { ...s, city: c[0], lat: c[1], lon: c[2] }, 'customer', '');
  if (!j || !await act('open_design', { job: j.result, engineer: e.result, text: t('Hello! Please check the parts list first and tell me what you would change.') }, 'customer', '')) return;
  save({ eng: e.result, job: j.result });
  setRole('engineer', e.result);
  go('order-' + j.result);
}
function Walk() {
  const { setup } = useApp(), mine = trial.job && app.view?.engineers.some(e => e.id === trial.eng);
  useEffect(() => { if (mine && app.who !== trial.eng) setRole('engineer', trial.eng); }, []);
  track();
  const over = trial.walk >= STAGES.length;
  return html`<section class="card act" id="walk"><h2>${t('Walk one practice job')}</h2>
    <p>${t('A customer sends you a finished design for a small weather display. Check the parts list, quote, then follow the job to the payout. The customer, the money and the courier are played by the page.')}</p>
    <ol class="stages">${STAGES.map((s, i) => html`<li class=${i < trial.walk ? 'done' : ''}><i>${i < trial.walk ? '✓' : i + 1}</i><span>${t(s)}</span></li>`)}</ol>
    <p class="soft">${t('When it is the customer\'s turn, press "Play this step for me". To hand in, press "Hand in sample proof". Nothing is bought or built.')}</p>
    <div class="row">${mine ? html`<a class=${'btn ' + (over ? 'line' : 'main')} href=${'#order-' + trial.job}>${over ? t('Look at the job again') : t('Continue the job')}</a>` : html`<${Btn} kind=${over ? 'line' : 'main'} disabled=${!setup} onClick=${begin}>${trial.walk ? t('Start the job again') : t('Start the job')}</${Btn}>`}
      ${over && html`<${Tag} tone="mint">${t('Walked to the payout')}</${Tag}>`}</div></section>`;
}
export function BackToTrial({ id }) {
  useApp();
  if (app.role !== 'engineer' || id !== trial.job || app.who !== trial.eng) return null;
  track();
  return html`<div class="trialbar"><div class="wrap"><span>${trial.walk >= STAGES.length ? t('That was the whole job. Thank you.') : t('Practice job, next: {step}', { step: t(STAGES[trial.walk]) })}</span><a class="btn line small" href="#trial">${t('Back to the trial')}</a></div></div>`;
}

// -- 3. questions ------------------------------------------------------------
const QUESTIONS = [
  { id: 'work', ask: 'What hardware do you work on?', hint: 'For example: power boards at a company, or repairs in my own shop.' },
  { id: 'years', ask: 'How long have you been doing hands-on hardware work?', one: ['Under 2 years', '2 to 5 years', '5 to 10 years', 'Over 10 years'] },
  { id: 'real', ask: 'How close was the exam to finding real faults?', one: ['Not at all', 'Somewhat', 'Fairly close', 'Very close'] },
  { id: 'exam', ask: 'What was wrong or missing in the exam?', long: true },
  { id: 'needs', ask: 'What did you miss before you could quote for real?', many: ['Schematic', 'PCB files', 'Assembly drawing', 'Firmware', 'Test instructions', 'Parts I can source nearby', 'Nothing'] },
  { id: 'terms', ask: 'Payment waits in escrow, the platform keeps 5%, and the last 10% is paid three days after the customer confirms delivery. Acceptable?', one: ['Fine by me', 'Only for small jobs', 'Not acceptable'] },
  { id: 'take', ask: 'Would you take a real job on these terms?', one: ['Likely', 'Maybe', 'Unlikely'] },
  { id: 'change', ask: 'What worries you most, or what should change first?', long: true },
  { id: 'next', ask: 'What may we ask you next?', many: ['Build the standard test board', 'Run a miner on testnet', 'A 15-minute call', 'Nothing more'] },
];
const QUOTE = ['Do not mention me', 'As "a hardware engineer", no name', 'With the name below'];
const word = v => (Array.isArray(v) ? v.map(x => t(x)).join(app.lang === 'zh' ? '、' : ', ') : t(v));
function Ask({ redraw }) {
  const a = trial.answers, set = (id, v) => { save({ answers: { ...trial.answers, [id]: v } }); redraw(); };
  const flip = (id, v) => { const old = a[id] || []; set(id, old.includes(v) ? old.filter(x => x !== v) : [...old, v]); };
  const Picks = ({ list, on, click }) => html`<div class="chips">${list.map(v => html`<button type="button" aria-pressed=${on(v)} onClick=${() => click(v)}>${t(v)}</button>`)}</div>`;
  return html`<section class="card act" id="ask"><h2>${t('Tell us what you think')}</h2><p>${t('Blunt answers help most. Skip anything you like.')}</p><div class="asks">
    ${QUESTIONS.map(q => (q.one || q.many ? html`<fieldset key=${q.id}><legend>${t(q.ask)}</legend>${Picks({ list: q.one || q.many, on: v => (q.one ? a[q.id] === v : (a[q.id] || []).includes(v)), click: v => (q.one ? set(q.id, a[q.id] === v ? '' : v) : flip(q.id, v)) })}</fieldset>`
      : html`<${Field} key=${q.id} label=${t(q.ask)}>${q.long ? html`<textarea rows="3" maxlength="600" value=${a[q.id] || ''} onInput=${e => set(q.id, e.target.value)}></textarea>` : html`<input maxlength="120" value=${a[q.id] || ''} placeholder=${t(q.hint)} onInput=${e => set(q.id, e.target.value)}/>`}</${Field}>`))}
    <fieldset><legend>${t('May we mention your trial in our hackathon entry, which is public?')}</legend>${Picks({ list: QUOTE, on: v => (a.public || QUOTE[0]) === v, click: v => set('public', v) })}</fieldset>
    ${a.public === QUOTE[2] && html`<${Field} label=${t('Name to show')}><input maxlength="60" value=${a.name || ''} onInput=${e => set('name', e.target.value)}/></${Field}>`}</div></section>`;
}

// -- 4. sending it back ------------------------------------------------------
function report(scores) {
  const a = trial.answers, out = [t('hwnet trial result'), ''], b = finished();
  if (b.length) out.push(t('Exam: {n} boards, average {score} of 100', { n: b.length, score: num(scores.reduce((x, s) => x + s, 0) / b.length * 100) }), ...b.map((x, i) => `  ${i + 1}. ${num(scores[i] * 100)} / 100, ${t('{n} readings', { n: x.measured.length })}, ${time(x.seconds)}`));
  out.push(t('Practice job: step {n} of 4', { n: trial.walk }));
  for (const q of QUESTIONS) if (a[q.id]?.length) out.push('', t(q.ask), '  ' + word(a[q.id]));
  out.push('', t('May we mention your trial in our hackathon entry, which is public?'), '  ' + word(a.public || QUOTE[0]) + (a.public === QUOTE[2] && a.name ? ': ' + a.name : ''));
  const record = { boards: b.map(({ seed: s, measured, answer, seconds }) => ({ seed: s, measured, answer, seconds })), walk: trial.walk, answers: { ...a, public: a.public || QUOTE[0] } };
  if (record.answers.public !== QUOTE[2]) delete record.answers.name;
  const code = btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(record)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  return out.concat('', t('Please keep this line. It lets us work the scores out again:'), 'hwnet-trial-1:' + code).join('\n');
}
function Send({ redraw }) {
  const [scores, setScores] = useState([]), [sure, setSure] = useState(false), b = finished();
  useEffect(() => { let on = true; Promise.all(b.map(x => app.api.call('exam', { seed: x.seed, measured: x.measured, answer: x.answer }))).then(r => on && setScores(r.map(x => x.result?.score ?? 0))); return () => { on = false; }; }, [b.length]);
  const ready = scores.length === b.length, text = ready ? report(scores) : '', any = b.length || trial.walk || Object.values(trial.answers).some(v => v?.length);
  const missing = [b.length < BOARDS && t('{n} boards', { n: BOARDS - b.length }), trial.walk < STAGES.length && t('the practice job'), !trial.answers.change && t('what should change first')].filter(Boolean);
  const file = () => { const url = URL.createObjectURL(new Blob([text], { type: 'text/plain' })), l = document.createElement('a'); l.href = url; l.download = 'hwnet-trial.txt'; l.click(); setTimeout(() => URL.revokeObjectURL(url), 1000); };
  return html`<section class="card moneyc" id="send"><h2>${t('Send it to the person who invited you')}</h2>
    <p>${t('This page has sent nothing. Copy the text below and paste it into your chat or email with them. You can read all of it first.')}</p>
    ${any ? html`${missing.length > 0 && html`<p class="flag">${t('Still open: {list}. You can send it anyway.', { list: missing.join(app.lang === 'zh' ? '、' : ', ') })}</p>`}
      <textarea class="reply" readonly rows="12" aria-label=${t('Text to send back')} value=${text}></textarea>
      <div class="row"><${Btn} disabled=${!ready} onClick=${async () => { try { await navigator.clipboard.writeText(text); say(t('Copied. Now paste it into your chat.')); } catch { const x = document.querySelector('.reply'); x.focus(); x.select(); say(t('Copying was blocked. The text is selected: copy it by hand.'), true); } }}>${t('Copy the text')}</${Btn}><${Btn} kind="line" disabled=${!ready} onClick=${file}>${t('Save as a file')}</${Btn}>
        <${Btn} kind="ghost" onClick=${() => { if (!sure) { setSure(true); return setTimeout(() => setSure(false), 4000); } save({ ...blank(), eng: null, job: null }); setSure(false); redraw(true); }}>${sure ? t('Click again to erase your trial') : t('Start over')}</${Btn}></div>` : html`<p class="soft">${t('Your result appears here once you have started.')}</p>`}</section>`;
}

export function Trial() {
  const [n, set] = useState([0, 0]), redraw = fresh => set(([a, b]) => [a + 1, fresh ? b + 1 : b]);
  useEffect(() => { refresh(true); }, []);
  const steps = [['exam', 'Find three faults', 'about 10 min', finished().length >= BOARDS], ['walk', 'Walk one job', 'about 5 min', trial.walk >= STAGES.length], ['ask', 'Say what is wrong', 'about 5 min', !!trial.answers.change], ['send', 'Send it back', 'copy and paste', false]];
  return html`<main class="wrap page trial" key=${n[1]}><header class="trialhead"><h1>${t('Hardware engineers: try this and pick it apart')}</h1>
      <p class="lead">${t('hwnet wants to connect finished hardware designs with people who can build them. Before we go on, we need the opinion of someone who does this work.')}</p>
      <ol class="agenda">${steps.map(([id, a, b, ok], i) => html`<li class=${ok ? 'done' : ''}><a href="#trial" onClick=${e => { e.preventDefault(); document.getElementById(id).scrollIntoView({ behavior: 'smooth' }); }}><i>${ok ? '✓' : i + 1}</i><b>${t(a)}</b><small>${t(b)}</small></a></li>`)}</ol></header>
    <div class="plain"><p><b>${t('Good to know')}</b> ${t('This is an unpaid trial of a prototype. You need no account, wallet or real address. The job, money, parts and shipping are simulated, and all miners on our testnet subnet are still run by us. Your entries stay in this browser until you send them.')}</p></div>
    <div id="exam"><${Exam} redraw=${redraw}/></div><${Walk}/><${Ask} redraw=${redraw}/><${Send} redraw=${redraw}/></main>`;
}
