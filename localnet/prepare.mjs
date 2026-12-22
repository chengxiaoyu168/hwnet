// LOCAL ONLY: register development hotkeys and shorten the epoch, in one go.
//   node prepare.mjs <netuid> <tempo, or 0 to keep it> <coldURI>=<hotURI> [<coldURI>=<hotURI> ...]
// SDK 11 only sends registrations through MEV Shield, which the in-memory chain
// does not run, so this step uses polkadot.js. Testnet uses the normal SDK path.
// The epoch change needs the development sudo key and is impossible on testnet.
import { ApiPromise, WsProvider } from '@polkadot/api'
import { Keyring } from '@polkadot/keyring'

const [netuid, tempo, ...pairs] = process.argv.slice(2)
const port = process.env.LOCALNET_PORT ?? 9944
const api = await ApiPromise.create({ provider: new WsProvider(`ws://127.0.0.1:${port}`), noInitWarn: true })
const ring = new Keyring({ type: 'sr25519' })

const send = (tx, signer) => new Promise((resolve, reject) => {
  tx.signAndSend(signer, { nonce: -1 }, ({ status, events, dispatchError }) => {
    if (dispatchError) {
      return reject(Error(dispatchError.isModule ? api.registry.findMetaError(dispatchError.asModule).name : dispatchError.toString()))
    }
    if (!status.isInBlock) return
    const sudid = events.find(({ event }) => event.method === 'Sudid')
    if (sudid?.event.data[0].isErr) return reject(Error(sudid.event.data[0].asErr.toString()))
    resolve()
  }).catch(reject)
})

for (const pair of pairs) {
  const [cold, hot] = pair.split('=')
  await send(api.tx.subtensorModule.burnedRegister(netuid, ring.addFromUri(hot).address), ring.addFromUri(cold))
}
if (Number(tempo) > 0) {
  const sudo = ring.addFromUri('//Alice')
  await send(api.tx.sudo.sudo(api.tx.adminUtils.sudoSetTempo(netuid, tempo)), sudo)
  await send(api.tx.sudo.sudo(api.tx.adminUtils.sudoSetWeightsSetRateLimit(netuid, 0)), sudo)
}
process.exit(0)
