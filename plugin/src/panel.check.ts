import { defineCheck } from 'orca/testing'

// Every request is faked, so `orca plugin check` never touches a real session.
const base = { on: false, state: 'off', bot: '', chat: '', ends: 0, mic: false, tools: '', doing: '', asking: '', lines: [] }
const on = { ...base, on: true, state: 'working', bot: 'test-bot', chat: 'Home', ends: Date.now() + 600_000, mic: true, tools: 'hands', doing: 'hands_act',
  lines: [{ who: 'You', text: '파란 연 검색해줘' }] }
const always = (answer: unknown) => ({ 'voice.status': () => answer, 'voice.bots': () => ({ bots: ['test-bot'] }) })

export default defineCheck({
  closed: { requests: always({ closed: true }) },
  off: { requests: always(base) },
  working: { requests: always(on) },
  micOff: { requests: always({ ...on, state: 'listening', doing: '', mic: false }) },
  coding: { requests: always({ ...on, tools: 'all' }) },
  asking: { requests: always({ ...on, state: 'asking', asking: 'Click “button Send” in ai.freefall.fixture?' }) },
  broken: { requests: always({ error: 'Orca Skydive Voice did not answer.' }) }
})
