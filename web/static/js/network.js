import { html, t, useApp, num, short, Tag, Copy } from './lib.js';

const share = x => num(x * 100, 1) + '%';
const ROLES = { owner: 'Owner', validator: 'Validator', miner: 'Miner' };
export function Network() {
  const { network: n, view } = useApp();
  if (!n) return html`<main class="wrap page"><p class="soft">${t('Reading testnet')}</p></main>`;
  if (!n.block) return html`<main class="wrap page"><h1>NetUID 757</h1><p class="lead">${t('Testnet cannot be reached right now.')}</p></main>`;
  const when = new Date(n.read_at * 1000).toLocaleString(document.documentElement.lang);
  const sent = n.neurons.filter(x => x.role === 'validator' && x.last_update > x.registered);
  const miners = n.neurons.filter(x => x.role === 'miner'), outside = miners.filter(x => !x.name).length;
  return html`<main class="net"><section class="nethead"><div class="wrap"><h1>NetUID ${n.netuid}</h1><p class="lead">${t('hwnet on Bittensor testnet. Everything on this page is read from the chain.')}</p>
      <div class="figures"><div><b>${num(n.block)}</b><span>${n.live ? t('current block') : t('block at the last reading')}</span></div><div><b>${n.neurons.length}</b><span>${t('nodes registered')}</span></div>
        <div><b>${n.tempo}</b><span>${t('blocks per scoring round')}</span></div><div><b>${num(n.miner_alpha_per_tempo, 1)}</b><span>${t('alpha for miners per round')}</span></div></div>
      <p class="small"><i class=${'led' + (n.live ? ' on' : '')}></i>${n.live ? t('Live. Read {when}.', { when }) : t('Not connected. Last reading {when}.', { when })}</p></div></section>
    <div class="wrap page"><section class="two">
      <div><h2>${t('Who scores whom')}</h2><${Graph} n=${n}/></div>
      <div><h2>${n.weights.length ? t('Weights are on chain') : sent.length ? t('Weights submitted, still encrypted') : t('No weights yet')}</h2>
        ${n.weights.length ? html`<ul class="wts">${n.weights.map(w => html`<li><span>UID ${w.from} → UID ${w.to}</span><b>${share(w.weight)}</b><i style=${{ '--w': share(w.weight) }}></i></li>`)}</ul><p class="soft">${t('Weight on the owner is the part that no miner has earned yet. The chain burns it.')}</p>`
          : sent.length ? html`<p>${t('{name} submitted at block {n}. The chain opens weights after a delay, so that validators cannot copy each other.', { name: sent[0].name || short(sent[0].hotkey), n: num(sent[0].last_update) })}</p>` : html`<p>${t('The validator has not submitted a score.')}</p>`}
        ${n.miner_burned != null && html`<p>${t('In the last settled round the chain burned {a} of the miner share and paid out {b}. It burns the share of every miner on the subnet owner’s wallet, and pays miners on a wallet of their own.', { a: share(n.miner_burned), b: share(1 - n.miner_burned) })}</p>`}
        <p>${outside ? t('{n} miners from outside the project are registered.', { n: outside }) : t('All {n} miners are programs of different skill that take the fault-finding exam. The project runs them itself, the paid one too. No outside engineer has joined yet.', { n: miners.length })}</p></div></section>
      <h2>${t('Registered nodes')}</h2>
      <div class="scroll"><table class="board nodes"><thead><tr><th>UID</th><th>${t('Node')}</th><th>${t('Role')}</th><th class="r">${t('Stake, alpha')}</th><th class="r">${t('Incentive')}</th><th class="r">${t('Dividends')}</th><th class="r">${t('Registered at')}</th></tr></thead>
        <tbody>${n.neurons.map(x => html`<tr><td class="place">${x.uid}</td><td><b>${x.name || t('Unknown')}</b><small><code title=${x.hotkey}>${short(x.hotkey)}</code></small></td><td><${Tag} tone=${x.role === 'validator' ? 'mint' : x.role === 'miner' ? 'copper' : ''}>${t(ROLES[x.role])}</${Tag}></td>
          <td class="r">${num(x.stake, 1)}</td><td class="r">${num(x.incentive, 4)}${x.incentive > 0 && x.burned != null && html`<small>${x.burned ? t('burned by the chain') : t('paid to the miner')}</small>`}</td><td class="r">${num(x.dividends, 4)}</td><td class="r">${num(x.registered)}</td></tr>`)}</tbody></table></div>
      <section class="card pools"><h2>${t('How miners earn')}</h2><div class="pool"><div style=${{ flex: 15 }}><b>15%</b><span>${t('Fault-finding exam')}</span></div><div style=${{ flex: 25 }}><b>25%</b><span>${t('Standard build')}</span></div><div style=${{ flex: 60 }}><b>${t('up to {n}%', { n: 60 })}</b><span>${t('Real orders')}</span></div></div>
        <p class="soft">${t('An order can earn its engineer at most 0.8 times the alpha it burned, so ordering from yourself always loses money. What nobody earns is withheld.')}</p></section></div></main>`;
}
function Graph({ n }) {
  // the owner can vote too, so it may stand on both sides
  const vals = n.neurons.filter(x => x.role === 'validator' || n.weights.some(w => w.from === x.uid)), rest = n.neurons.filter(x => x.role !== 'validator');
  const vy = i => 170 + (i - (vals.length - 1) / 2) * 90, ry = i => 170 + (i - (rest.length - 1) / 2) * Math.min(78, 300 / rest.length);
  const w = (a, b) => n.weights.find(x => x.from === a && x.to === b)?.weight || 0;
  return html`<svg class="graph" viewBox="0 0 520 340" role="img" aria-label=${t('Who scores whom')}>
    ${vals.flatMap((v, i) => rest.map((m, k) => { const x = w(v.uid, m.uid); return html`<path d=${`M130 ${vy(i)}C240 ${vy(i)} 240 ${ry(k)} 330 ${ry(k)}`} class=${x ? 'w' : 'e'} stroke-width=${x ? 1.5 + x * 16 : 1.5}/>`; }))}
    ${vals.map((v, i) => html`<g><rect x="88" y=${vy(i) - 24} width="48" height="48" rx="10" class="val"/><text x="112" y=${vy(i) + 6} text-anchor="middle" class="in">${v.uid}</text><text x="112" y=${vy(i) + 46} text-anchor="middle">${v.name || short(v.hotkey)}</text></g>`)}
    ${rest.map((m, k) => html`<g><rect x="326" y=${ry(k) - 20} width="40" height="40" rx="9" class=${m.role}/><text x="346" y=${ry(k) + 6} text-anchor="middle" class="in">${m.uid}</text><text x="380" y=${ry(k) + 5}>${m.name || short(m.hotkey)}</text></g>`)}</svg>`;
}
