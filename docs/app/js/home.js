import { html, t, useApp, num, setRole, pct } from './lib.js';

const STEPS = [
  ['Post', 'Add the design, the parts list and checks that can be measured.'],
  ['Match', 'Filter engineers by skill, distance, rating and rank, or let the system assign one.'],
  ['Hold', 'The engineer reviews the parts list. Then your payment is held, not paid.'],
  ['Parts', 'Parts go straight to the engineer. The build clock starts when all have arrived.'],
  ['Build', 'You get photos, a video with a fresh code, and a result for every check.'],
  ['Deliver', 'You test it and confirm. 90% is released, and 10% follows three days later.'],
];

export function Home() {
  const { view, network: n } = useApp();
  const top = view?.engineers.slice(0, 3) || [];
  return html`<main class="home">
    <section class="hero"><div class="wrap">
      <h1>${t('Bring the design.')}<br/>${t('An engineer who keeps passing tests builds it.')}</h1>
      <p class="lead">${t('hwnet is a marketplace for finished hardware designs that still need a pair of skilled hands. Money stays in escrow until the device works.')}</p>
      <div class="row"><a class="btn main big" href="#post" onClick=${() => setRole('customer')}>${t('Post a design')}</a>
        <a class="btn line big" href="#order-HW-1045" onClick=${() => setRole('customer')}>${t('Open a running order')}</a></div>
      <${Live} n=${n}/>
    </div></section>

    <section class="wrap band"><h2>${t('The money stays held until the hardware is accepted')}</h2>
      <div class="steps">${STEPS.map(([a, b], i) => html`<figure><img src=${`img/step${i + 1}.webp`} alt="" width="380" height="560"/><figcaption><b>${t(a)}</b><p>${t(b)}</p></figcaption></figure>`)}</div>
    </section>

    <section class="split-band jury-band"><div class="wrap"><div class="half">
      <h2>${t('If you disagree, a jury decides')}</h2>
      <p>${t('Five hardware experts judge orders under $200, nine judge larger ones. A block made after the complaint draws them, their votes open together, and nobody at the platform can change the verdict.')}</p>
      <a class="btn line" href="#case-HW-1043" onClick=${() => setRole('juror')}>${t('Sit in on a case')}</a>
    </div></div></section>

    <section class="wrap band two">
      <div><h2>${t('Good work gets offered work first')}</h2>
        <p class="soft">${t('Rank comes from checked results, punctuality, ratings, disputes and the fault-finding exam. The number of orders decides how far the score is trusted.')}</p>
        <a class="link" href="#board">${t('See the leaderboard')}</a></div>
      <ol class="podium">${top.map(e => html`<li><a href=${'#engineer-' + e.id}><b>${e.name}</b><span>${t(e.city)}</span><i style=${{ '--w': pct(e.standing.score) }}></i><strong>${num(e.standing.score * 100)}</strong></a></li>`)}</ol>
    </section>

    <section class="paper"><div class="wrap band"><h2>${t('What is real here, and what is simulated')}</h2>
      <div class="three">
        <div><h3>${t('Real')}</h3><ul>${['Order states, deadlines, late fees and refunds', 'Double-entry books that balance to the cent', 'Shop part numbers, prices and a Digi-Key cart link', 'Jury draw from testnet blocks, and sealed votes', 'Receipt signatures, checked by the validator code', 'Subnet data on the Network page, read from testnet'].map(x => html`<li>${t(x)}</li>`)}</ul></div>
        <div><h3>${t('Simulated')}</h3><ul>${['Money: nobody is charged or paid', 'Couriers, parts orders and parts deliveries', 'All engineers, customers and jurors', 'Exam and rating history of the sample engineers', 'Product and board pictures, which are renders'].map(x => html`<li>${t(x)}</li>`)}</ul></div>
        <div><h3>${t('Not built yet')}</h3><ul>${['Live shop prices, and paying the shop for real', 'Burning alpha on chain when an order closes', 'Device-signed self-tests', 'Appeals against a jury verdict', 'Identity checks and encrypted storage'].map(x => html`<li>${t(x)}</li>`)}</ul></div>
      </div></div></section>

    <section class="last"><div class="wrap"><h2>${t('Have a design waiting?')}</h2>
      <div class="row"><a class="btn main big" href="#post" onClick=${() => setRole('customer')}>${t('Post a design')}</a><a class="btn line big" href="#bench" onClick=${() => setRole('engineer')}>${t('I build hardware')}</a></div>
      <p class="small">${t('Entry for the 2026 Bittensor Global Hackathon.')} <a href="https://github.com/chengxiaoyu168/hwnet" target="_blank" rel="noopener">${t('Source code')}</a></p></div></section>
  </main>`;
}

function Live({ n }) {
  if (!n?.block) return html`<a class="live" href="#network"><i></i><span>${t('Bittensor testnet')}<b>NetUID 757</b></span></a>`;
  const miners = n.neurons.filter(x => x.role === 'miner').length;
  return html`<a class="live" href="#network"><i class=${n.live ? 'on' : ''}></i>
    <span>${t('Bittensor testnet')}<b>NetUID ${n.netuid}</b></span><span>${n.live ? t('Block') : t('Last reading, block')}<b>${num(n.block)}</b></span><span>${t('Miners registered')}<b>${miners}</b></span></a>`;
}
