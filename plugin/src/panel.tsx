import {
  atom, Badge, Button, Callout, Heading, Input, List, ListItem, plugin, read, RelativeTime, Row, Select, set, Slider, Stack, Switch, Text,
  type PanelContext
} from 'orca'
import { DEFAULT_APPS } from './config'
import type { Chat, Failed, Voice } from './protocol'

const now = atom<Voice | null>(null)
const problem = atom('')
const bots = atom<string[]>([])
const chats = atom<Chat[]>([])
const bot = atom('')
const chat = atom('')
const minutes = atom(10)
const anyApp = atom(DEFAULT_APPS === 'any')
const apps = atom(DEFAULT_APPS === 'any' ? '' : DEFAULT_APPS.join(', '))
const sent = atom(false)
const busy = atom(false)

const LABEL = { off: 'Off', listening: 'Listening', working: 'Working', asking: 'Needs your OK', stopping: 'Stopping…', interrupted: 'Stopped' }
const TOOLS = {
  '': '',
  all: 'The bot has its shell and other tools in this session.',
  hands: 'Apps only: the guard is refusing the bot’s other tools.',
  unproven: 'Guard not seen yet: the bot may still have its other tools.'
}
type Open = Exclude<Voice, { closed: true }>
const label = (v: Open) => (v.state === 'listening' && !v.mic ? 'On, mic off' : LABEL[v.state])

async function ask<T extends object>(request: () => Promise<T | Failed>): Promise<T | null> {
  try {
    const answer = await request()
    if (!('error' in answer)) return answer
    set(problem, answer.error)
  } catch {
    set(problem, 'The plugin is not answering, so the session state is unknown. Use the Orca Skydive Voice window to stop.')
  }
  set(now, null)
  return null
}

async function update(request: () => Promise<Voice | Failed>): Promise<void> {
  const answer = await ask(request)
  if (!answer) return
  set(problem, '')
  set(now, answer)
  if ('closed' in answer) set(bots, [])
  else if (answer.on) set(sent, false)
  else if (!read(bots).length) await loadBots()
}

async function loadBots(): Promise<void> {
  const answer = await ask(() => plugin.request('voice.bots'))
  if (answer && 'bots' in answer) set(bots, answer.bots)
}

async function pickBot(name: string): Promise<void> {
  set(bot, name)
  set(chats, [])
  set(chat, '')
  const answer = await ask(() => plugin.request('voice.chats', { bot: name }))
  if (!answer || !('chats' in answer) || read(bot) !== name) return
  set(chats, answer.chats)
  set(chat, answer.chats.find((c) => c.home)?.id ?? '')
}

const appList = () => read(apps).split(/[\s,]+/).filter(Boolean)

async function prepare(): Promise<void> {
  const title = read(chats).find((c) => c.id === read(chat))?.title ?? ''
  const form = { bot: read(bot), chat: read(chat), title, minutes: read(minutes), apps: read(anyApp) ? null : appList() }
  await update(() => plugin.request('voice.prepare', form))
  set(sent, !read(problem))
}

async function press(request: () => Promise<Voice | Failed>): Promise<void> {
  set(busy, true)
  await update(request)
  set(busy, false)
}

export function setup(ctx: PanelContext): () => void {
  const refresh = () => update(() => plugin.request('voice.status'))
  void refresh()
  const timer = setInterval(() => {
    if (read(ctx.visible) && !read(busy)) void refresh()
  }, 1500)
  return () => clearInterval(timer)
}

function Setup() {
  return (
    <Stack gap="sm">
      <Select label="Bot" placeholder="Choose a bot" value={read(bot)} options={read(bots).map((b) => ({ value: b, label: b }))} onChange={pickBot} />
      <Select label="Chat" placeholder="Choose a chat" value={read(chat)} disabled={!read(chats).length}
        options={read(chats).map((c) => ({ value: c.id, label: c.title }))} onChange={(v) => set(chat, v)} />
      <Slider label="Minutes" min={5} max={120} step={5} showValue value={read(minutes)} onChange={(v) => set(minutes, v)} />
      <Switch label="Any app except blocked ones" checked={read(anyApp)} onChange={(v) => set(anyApp, v)} />
      {read(anyApp) ? null : <Input label="Apps it may use" placeholder="com.apple.Notes" value={read(apps)} onChange={(v) => set(apps, v)} />}
      <Button variant="solid" disabled={!read(chat) || (!read(anyApp) && !appList().length)} onPress={prepare}>
        Continue in Orca Skydive Voice
      </Button>
      <Text muted size="sm">
        {read(sent) ? 'Orca Skydive Voice is filled in. Check the chat there, then press Start.' : 'You press Start in Orca Skydive Voice: Orca has no microphone for plugins.'}
      </Text>
    </Stack>
  )
}

export default function Panel() {
  const v = read(now)
  const error = read(problem)
  const on = v !== null && !('closed' in v) && v.on
  const mic = on && v.mic
  return (
    <Stack gap="md">
      <Row justify="between">
        <Heading>Orca Skydive</Heading>
        <Badge tone={mic ? 'danger' : on ? 'accent' : v === null ? 'warning' : 'neutral'}>{v === null ? 'Unknown' : 'closed' in v ? 'Not running' : label(v)}</Badge>
      </Row>
      {error ? <Callout tone="danger">{error}</Callout> : null}
      {v !== null && 'closed' in v ? (
        <Stack gap="sm">
          <Text>Orca Skydive Voice does the listening. It opens with its microphone off.</Text>
          <Button variant="solid" disabled={read(busy)} onPress={() => press(() => plugin.request('voice.open'))}>
            Open Orca Skydive Voice
          </Button>
        </Stack>
      ) : null}
      {v !== null && !('closed' in v) && !v.on ? <Setup /> : null}
      {v !== null && !('closed' in v) && v.on ? (
        <Stack gap="sm">
          <Text>
            {v.bot} · {v.chat} · microphone {v.mic ? 'on' : 'off'} · ends <RelativeTime at={v.ends} />
          </Text>
          {v.tools ? <Text muted={v.tools === 'hands'}>{TOOLS[v.tools]}</Text> : null}
          {v.mic ? null : <Text muted>Nothing is being heard. Type in Orca Skydive Voice, or press Unmute there to speak.</Text>}
          {v.asking ? (
            <Callout tone="warning" title="The bot needs your OK">
              {v.asking} {v.mic ? 'Answer in the Orca Skydive Voice window, or say “허용” or “거절”.' : 'Answer in the Orca Skydive Voice window.'}
            </Callout>
          ) : null}
          {v.doing ? <Text muted>{v.doing}</Text> : null}
        </Stack>
      ) : null}
      {on || v === null ? (
        <Row gap="sm" wrap>
          <Button tone="danger" variant="solid" icon="stop" onPress={() => press(() => plugin.request('voice.interrupt'))}>
            Stop the bot
          </Button>
          {mic || v === null ? (
            <Button variant="outline" onPress={() => press(() => plugin.request('voice.mute'))}>
              Mute
            </Button>
          ) : null}
          <Button variant="outline" onPress={() => press(() => plugin.request('voice.end'))}>
            End session
          </Button>
        </Row>
      ) : null}
      {v !== null && !('closed' in v) && v.lines.length ? (
        <List label="Conversation">
          {v.lines.slice().reverse().map((l) => (
            <ListItem title={l.who} description={l.text} />
          ))}
        </List>
      ) : null}
    </Stack>
  )
}
