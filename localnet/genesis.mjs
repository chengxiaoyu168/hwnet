// Build a throwaway local genesis from the official Subtensor runtime WASM.
// Uses only the public development keys (//Alice ...). Never put real funds on them.
import { runTask, emptyTaskHandler } from '@acala-network/chopsticks-core'
import { Keyring } from '@polkadot/keyring'
import { cryptoWaitReady } from '@polkadot/util-crypto'
import { compactAddLength, u8aToHex } from '@polkadot/util'
import { createHash } from 'node:crypto'
import fs from 'node:fs'

const WASM_SHA256 = 'ba1a9fd86c8b373ea53cf09000c4d2fd33f0a062bdb7942900e0cca5a90e8ec1'
const bytes = fs.readFileSync('subtensor.wasm')
const digest = createHash('sha256').update(bytes).digest('hex')
if (digest !== WASM_SHA256) throw Error(`unexpected runtime digest ${digest}`)
const wasm = '0x' + bytes.toString('hex')

await cryptoWaitReady()
const ring = new Keyring({ type: 'sr25519' })
const names = ['Alice', 'Alice//hot', 'Validator', 'Validator//hot', 'Miners']
const [sudo, ...rest] = names.map((n) => ring.addFromUri('//' + n).address)

async function call(name, arg) {
  const r = await runTask(
    { wasm, calls: [['GenesisBuilder_' + name, [arg]]], mockSignatureHost: false, allowUnresolvedImports: true, runtimeLogLevel: 0 },
    { ...emptyTaskHandler, getStorage: async () => undefined, getNextKey: async () => undefined },
  )
  if (!r.Call) throw Error(r.Error)
  return r.Call
}

const preset = Buffer.from((await call('get_preset', '0x00')).result.slice(2), 'hex').toString()
const spec = JSON.parse(preset.slice(preset.indexOf('{')))
spec.sudo.key = sudo
spec.aura.authorities = [sudo]
spec.balances.balances = [sudo, ...rest].map((a) => [a, 1_000_000_000_000_000])
spec.subtensorModule.startCallDelay = 0
spec.subtensorModule.balancesIssuance = 5_000_000_000_000_000
const state = await call('build_state', u8aToHex(compactAddLength(Buffer.from(JSON.stringify(spec)))))
if (state.result !== '0x00') throw Error(Buffer.from(state.result.slice(2), 'hex').toString())
const top = { ...Object.fromEntries(state.storageDiff.filter((x) => x[1])), '0x3a636f6465': wasm }
fs.writeFileSync('genesis.json', JSON.stringify({
  id: 'hwnet-local', name: 'Local Subtensor (Chopsticks)', chainType: 'Local',
  properties: { ss58Format: 42, tokenDecimals: 9, tokenSymbol: 'TAO' },
  genesis: { raw: { top, childrenDefault: {} } },
}))
console.log('genesis.json written,', Object.keys(top).length, 'keys')
process.exit(0)
