// Serve the local genesis over ws://127.0.0.1:9944 so the official Bittensor
// SDK talks to it exactly as it talks to testnet.
import { allHandlers } from '@acala-network/chopsticks-core'

// SDK 11 asks for the newer name of this RPC; Chopsticks only has the old one.
allHandlers.account_nextIndex = allHandlers.system_accountNextIndex

// The SDK sends state_call parameters without a 0x prefix, which real nodes accept.
const stateCall = allHandlers.state_call
allHandlers.state_call = (ctx, [method, data, at], subs) =>
  stateCall(ctx, [method, data?.startsWith('0x') ? data : '0x' + (data ?? ''), at], subs)

const { setupWithServer } = await import('@acala-network/chopsticks')
await setupWithServer({
  genesis: 'genesis.json',
  port: Number(process.env.LOCALNET_PORT ?? 9944),
  host: '127.0.0.1',
  'build-block-mode': 'Instant',
  'allow-unresolved-imports': true,
  'mock-signature-host': false,
  'runtime-log-level': 0,
})
