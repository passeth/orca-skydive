import { afterEach, assert, hostError, mockHost, mount, test, type TestPanel } from 'orca/testing'
import * as panel from './panel'

let view: TestPanel | undefined
afterEach(() => view?.unmount())

const OFF = { on: false, state: 'off', bot: '', chat: '', ends: 0, mic: false, tools: '', doing: '', asking: '', lines: [] }
const ON = { ...OFF, on: true, state: 'working', bot: 'test-bot', chat: 'Home', ends: Date.now() + 600_000, mic: true, tools: 'hands', doing: 'hands_act',
  lines: [{ who: 'You', text: '파란 연 검색해줘' }, { who: 'Bot', text: '찾았어요' }] }
const CHATS = { chats: [{ id: 'c2', title: 'Other', home: false }, { id: 'c1', title: 'Home', home: true }] }
const button = (text: string) => ({ role: 'button', text }) as const

async function open(answers: Record<string, unknown> = {}) {
  const asked: [string, unknown][] = []
  const all: Record<string, unknown> = { 'voice.status': OFF, 'voice.open': OFF, 'voice.bots': { bots: ['test-bot', 'coder'] }, 'voice.chats': CHATS,
    'voice.prepare': OFF, 'voice.interrupt': { ...ON, state: 'stopping' }, 'voice.mute': ON, 'voice.end': OFF, ...answers }
  const requests = Object.fromEntries(Object.keys(all).map((name) => [name, (input: unknown) => {
    asked.push([name, input])
    if (all[name] instanceof Error) throw all[name]
    return all[name]
  }]))
  view = await mount(panel, { host: mockHost({ capabilities: [], requests: requests as never }) })
  return { view, all, inputs: (n: string) => asked.filter(([a]) => a === n).map(([, i]) => i), names: () => [...new Set(asked.map(([n]) => n))] }
}

test('opens off and only looks', async () => {
  const { view, names } = await open()
  assert.ok(view.find({ text: 'Off' }))
  await assert.rejects(view.press(button('Continue in Orca Skydive Voice')))
  assert.equal(view.find(button('Stop the bot')), null)
  assert.deepEqual(names().sort(), ['voice.bots', 'voice.status'])
  assert.deepEqual([view.errors, view.warnings, view.refusals], [[], [], []])
})

test('offers to open the app when it is not running', async () => {
  const { view, all, names } = await open({ 'voice.status': { closed: true } })
  assert.ok(view.find({ text: 'Not running' }))
  assert.ok(!names().includes('voice.bots'))
  all['voice.status'] = OFF
  await view.press(button('Open Orca Skydive Voice'))
  assert.ok(view.find({ label: 'Bot' }))
})

test('sends the chosen bot, its Home chat and limits to Orca Skydive Voice, and starts nothing itself', async () => {
  const { view, inputs } = await open()
  await view.select({ label: 'Bot' }, 'test-bot')
  assert.equal(view.valueOf({ label: 'Chat' }), 'c1')
  assert.equal(view.valueOf({ label: 'Minutes' }), 10)
  await assert.rejects(view.press(button('Continue in Orca Skydive Voice')))     // no app is chosen for you
  await view.type({ label: 'Apps it may use' }, 'com.example.One, com.example.Two')
  await view.slide({ label: 'Minutes' }, 15)
  await view.press(button('Continue in Orca Skydive Voice'))
  assert.deepEqual(inputs('voice.prepare'), [{ bot: 'test-bot', chat: 'c1', title: 'Home', minutes: 15, apps: ['com.example.One', 'com.example.Two'] }])
  assert.ok(view.find({ text: 'Off' }))
  assert.ok(view.find({ text: 'Orca Skydive Voice is filled in. Check the chat there, then press Start.' }))
  await view.toggle({ label: 'Any app except blocked ones' })
  await view.press(button('Continue in Orca Skydive Voice'))
  assert.equal((inputs('voice.prepare')[1] as { apps: unknown }).apps, null)
})

test('shows a running session and can stop, mute and end it', async () => {
  const { view, all, inputs } = await open({ 'voice.status': ON })
  for (const text of ['Working', 'hands_act']) assert.ok(view.find({ text }), text)
  assert.equal(view.find(button('Continue in Orca Skydive Voice')), null)
  await view.press(button('Mute'))
  await view.press(button('Stop the bot'))
  assert.ok(view.find({ text: 'Stopping…' }))
  all['voice.status'] = OFF
  await view.press(button('End session'))
  assert.ok(view.find({ text: 'Off' }))
  assert.deepEqual(['voice.mute', 'voice.interrupt', 'voice.end'].map((n) => inputs(n).length), [1, 1, 1])
})

test('with the microphone off, never says Listening and has nothing to mute', async () => {
  const { view, all } = await open({ 'voice.status': { ...ON, state: 'listening', doing: '', mic: false } })
  assert.ok(view.find({ text: 'On, mic off' }))
  assert.equal(view.find({ text: 'Listening' }), null)
  assert.equal(view.find(button('Mute')), null)
  assert.ok(view.find({ text: 'Nothing is being heard. Type in Orca Skydive Voice, or press Unmute there to speak.' }))
  for (const text of ['Stop the bot', 'End session']) assert.ok(view.find(button(text)), text)
  all['voice.interrupt'] = { ...ON, state: 'asking', asking: 'Click?', mic: false }
  await view.press(button('Stop the bot'))
  assert.ok(view.find({ text: 'Needs your OK' }))
  assert.doesNotMatch(JSON.stringify(view.tree()), /허용/)
  assert.deepEqual([view.errors, view.warnings], [[], []])
})

test('with the microphone on, says Listening and can mute', async () => {
  const { view, all } = await open({ 'voice.status': { ...ON, state: 'listening', doing: '' } })
  assert.ok(view.find({ text: 'Listening' }))
  all['voice.mute'] = { ...ON, state: 'listening', doing: '', mic: false }
  await view.press(button('Mute'))
  assert.ok(view.find({ text: 'On, mic off' }))
  assert.equal(view.find(button('Mute')), null)
})

test('shows an approval but has no button to give it', async () => {
  const { view } = await open({ 'voice.status': { ...ON, state: 'asking', asking: 'Click “button Send” in ai.freefall.fixture?' } })
  assert.ok(view.find({ text: 'Needs your OK' }))
  const names = view.findAll({ role: 'button' }).map((b) => JSON.stringify(b)).join()
  assert.doesNotMatch(names, /Allow|Approve|허용/)
})

test('says unknown, not off, when it cannot tell, and still offers stop', async () => {
  for (const status of [hostError('unavailable'), { error: 'Orca Skydive Voice did not answer.' }]) {
    const { view } = await open({ 'voice.status': status })
    assert.ok(view.find({ text: 'Unknown' }))
    assert.ok(view.find(button('Stop the bot')))
    await view.unmount()
  }
})

test('always says whether the bot still has its other tools', async () => {
  for (const [tools, words] of [['all', /has its shell/], ['unproven', /may still have/], ['hands', /refusing/]] as const) {
    const { view } = await open({ 'voice.status': { ...ON, tools } })
    assert.match(JSON.stringify(view.tree()), words)
    await view.unmount()
  }
})
