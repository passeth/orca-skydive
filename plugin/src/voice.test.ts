import { spawn } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { assert, mountWorker, test } from 'orca/testing'
import { connectVoice, openApp, talker, type Talk } from './voice'

const ENGINE = process.env.FREEFALL_ENGINE ?? fileURLToPath(new URL('../../voice/engine/orca_voice.py', import.meta.url))

const OFF = { on: false, state: 'off', mic: false }
const opens = (ok: boolean) => async () => ok

async function worker(talk: Talk, open = opens(true)) {
  let stop = () => {}
  const w = await mountWorker({ default: (orca) => void (stop = connectVoice(orca, talk, open, 50)) })
  return { w, done: async () => (stop(), await w.deactivate()) }
}

test('passes on only what the panel may ask, word for word', async () => {
  const said: unknown[] = []
  const { w, done } = await worker(async (m) => (said.push(m), OFF))
  said.length = 0
  await w.request('voice.prepare', { bot: 'b', chat: 'c', title: 't', minutes: 5, apps: null, do: 'start' } as never)
  await w.request('voice.interrupt')
  await w.command('voice.end')
  assert.deepEqual(said.filter((m) => (m as { do: string }).do !== 'status'),
    [{ do: 'ask_start', bot: 'b', chat: 'c', title: 't', minutes: 5, apps: null }, { do: 'interrupt' }, { do: 'end' }])
  for (const name of ['voice.start', 'voice.answer', 'voice.heard', 'voice.unmute']) await assert.rejects(w.request(name as never))
  await done()
})

test('the status bar follows the session', async () => {
  let now: object = { closed: true }
  const { w, done } = await worker(async () => now)
  const shown = () => (w.host.callsOf('statusBar.update').at(-1) as { text: string } | undefined)
  const wait = () => new Promise((r) => setTimeout(r, 150))
  await wait()
  assert.equal(shown()?.text, 'Voice off')
  now = { on: true, state: 'listening', mic: false }
  await wait()
  assert.deepEqual(shown(), { id: 'voice', text: 'Voice on (mic off)', tone: 'accent' })
  assert.equal(await w.command('voice.open'), 'Voice on (mic off).')
  now = { on: true, state: 'listening', mic: true }
  await wait()
  assert.deepEqual(shown(), { id: 'voice', text: 'Listening', tone: 'danger' })
  now = { on: true, state: 'working', mic: false }
  await wait()
  assert.deepEqual(shown(), { id: 'voice', text: 'Bot working (mic off)', tone: 'accent' })
  now = { error: 'x' }
  await wait()
  assert.equal(shown()?.text, 'Voice: unknown')
  assert.deepEqual(w.refusals, [])
  await done()
})

test('says so when the app is missing', async () => {
  const { w, done } = await worker(async () => ({ closed: true }), opens(false))
  assert.match(((await w.request('voice.open')) as { error: string }).error, /could not be opened/)
  assert.equal(await openApp(), false)      // this source copy names no app until configure.py fills it in
  await done()
})

// The real engine in a throwaway home, with `false` in place of `orca`: no bot, app or microphone.
test('talks to the real engine, which refuses to start, approve, unmute or speak', async () => {
  const home = mkdtempSync('/tmp/ff-')
  const engine = spawn('/usr/bin/python3', ['-I', '-B', ENGINE, 'engine'],
    { env: { HOME: home, PATH: '/usr/bin:/bin', ORCA_VOICE_CLI: '/usr/bin/false' }, stdio: ['pipe', 'pipe', 'inherit'] })
  try {
    const talk = talker(join(home, 'Library/Application Support/Freefall for Orca/s'))
    assert.deepEqual(await talker(join(home, 'none'))({ do: 'status' }), { closed: true })
    let heard = ''
    engine.stdout.on('data', (d) => (heard += d))
    while (!heard.includes('"status"')) await new Promise((r) => setTimeout(r, 50))
    const { w, done } = await worker(talk)
    assert.equal(((await w.request('voice.status')) as { state: string }).state, 'off')
    assert.ok('error' in ((await w.request('voice.bots')) as object))
    for (const d of ['start', 'answer', 'mic', 'heard']) assert.ok('error' in ((await talk({ do: d, yes: true, on: true, text: 'x' })) as object), d)
    await w.request('voice.prepare', { bot: 'test-bot', chat: 'c', title: 't', minutes: 5, apps: ['a.b'] })
    assert.match(heard, /"ask_start", "bot": "test-bot"/)
    assert.equal(((await w.request('voice.status')) as { on: boolean }).on, false)
    await done()
  } finally {
    engine.kill()
    rmSync(home, { recursive: true, force: true })
  }
})
