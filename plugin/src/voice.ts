import { execFile } from 'node:child_process'
import { connect as dial } from 'node:net'
import { homedir } from 'node:os'
import { join } from 'node:path'
import type { OrcaWorkerApi } from 'orca/worker'
import { APP } from './config'
import type { Failed, Voice } from './protocol'

export const VOICE_SOCKET = join(homedir(), 'Library/Application Support/Freefall for Orca/s')

export type Talk = (message: Record<string, unknown>) => Promise<unknown>

/** One request to the running Orca Skydive Voice app. The app refuses anything that would start a session,
    open the microphone, approve an action or speak for the user. */
export const talker =
  (path: string): Talk =>
  (message) =>
    new Promise((resolve) => {
      let text = ''
      const line = dial(path, () => line.write(JSON.stringify(message) + '\n'))
      line.setEncoding('utf8')
      line.setTimeout(25_000, () => line.destroy(new Error('timeout')))
      line.on('data', (part) => (text += part))
      line.on('error', (e: NodeJS.ErrnoException) =>
        resolve(e.code === 'ENOENT' || e.code === 'ECONNREFUSED' ? { closed: true } : { error: 'Orca Skydive Voice did not answer. Use its own window to stop.' })
      )
      line.on('end', () => {
        try {
          resolve(JSON.parse(text))
        } catch {
          resolve({ error: 'Orca Skydive Voice gave an unreadable answer. Use its own window to stop.' })
        }
      })
    })

export const openApp = () => new Promise<boolean>((done) => (APP ? execFile('/usr/bin/open', [APP], (failed) => done(!failed)) : done(false)))

const LABEL = { off: 'Voice off', listening: 'Listening', working: 'Bot working', asking: 'Bot needs your OK', stopping: 'Stopping', interrupted: 'Bot stopped' }

export function connectVoice(orca: OrcaWorkerApi, talk: Talk, open: () => Promise<boolean>, every = 3000): () => void {
  const ask = (message: Record<string, unknown>) => talk(message) as Promise<never>
  const opened = async (): Promise<Voice | Failed> => {
    if (!(await open())) return { error: 'Orca Skydive Voice could not be opened. Build it with configure.py --build; see README.md.' }
    for (let i = 0; i < 20; i++) {
      const now = (await talk({ do: 'status' })) as Voice | Failed
      if (!('closed' in now)) return now
      await new Promise((r) => setTimeout(r, 250))
    }
    return { error: 'Orca Skydive Voice did not open in time.' }
  }
  orca.panels.handle('voice.status', () => ask({ do: 'status' }))
  orca.panels.handle('voice.open', opened)
  orca.panels.handle('voice.bots', () => ask({ do: 'bots' }))
  orca.panels.handle('voice.chats', ({ bot }) => ask({ do: 'chats', bot }))
  orca.panels.handle('voice.prepare', ({ bot, chat, title, minutes, apps }) => ask({ do: 'ask_start', bot, chat, title, minutes, apps }))
  for (const name of ['interrupt', 'mute', 'end'] as const) orca.panels.handle(`voice.${name}`, () => ask({ do: name }))

  const said = (answer: Voice | Failed) => {
    if ('error' in answer) return answer.error
    if ('closed' in answer) return 'Orca Skydive Voice is not running.'
    return `${answer.state === 'listening' && !answer.mic ? 'Voice on' : LABEL[answer.state]}${answer.on && !answer.mic ? ' (mic off)' : ''}.`
  }
  orca.commands.register('voice.stop', async () => said(await ask({ do: 'interrupt' })))
  orca.commands.register('voice.end', async () => said(await ask({ do: 'end' })))
  orca.commands.register('voice.open', async () => said(await opened()))

  let shown = ''
  const refresh = async () => {
    const now = (await talk({ do: 'status' })) as Voice | Failed
    const unknown = 'error' in now
    const state = unknown || 'closed' in now ? 'off' : now.state
    const mic = !unknown && !('closed' in now) && now.on && now.mic
    const name = state === 'listening' && !mic ? 'Voice on' : LABEL[state]
    const text = unknown ? 'Voice: unknown' : name + (state === 'off' || mic ? '' : ' (mic off)')
    if (text === shown) return
    shown = text
    const tone = unknown || state === 'asking' ? 'warning' : state === 'off' ? 'neutral' : mic ? 'danger' : 'accent'
    await orca.host.call('statusBar.update', { id: 'voice', text, tone }).catch(() => (shown = ''))
  }
  void refresh()
  const timer = setInterval(() => void refresh(), every)
  timer.unref()     // never the reason this process stays alive
  return () => clearInterval(timer)
}
