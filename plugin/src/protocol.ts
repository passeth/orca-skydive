export type Voice =
  | { closed: true }
  | {
      on: boolean
      /** `listening` only means on with nothing running. Whether anything is heard is `mic`. */
      state: 'off' | 'listening' | 'working' | 'asking' | 'stopping' | 'interrupted'
      bot: string
      chat: string
      ends: number
      mic: boolean
      /** What the bot has besides app control: its usual tools, nothing (the guard refuses them), or not known yet. */
      tools: '' | 'all' | 'hands' | 'unproven'
      doing: string
      asking: string
      lines: { who: string; text: string }[]
    }
export type Failed = { error: string }
export type Chat = { id: string; title: string; home: boolean }
export type Form = { bot: string; chat: string; title: string; minutes: number; apps: string[] | null }

declare module 'orca' {
  interface PluginRequests {
    'voice.status': { output: Voice | Failed }
    /** Opens the Orca Skydive Voice app. It starts with its session and microphone off. */
    'voice.open': { output: Voice | Failed }
    'voice.bots': { output: { bots: string[] } | { closed: true } | Failed }
    'voice.chats': { input: { bot: string }; output: { chats: Chat[] } | { closed: true } | Failed }
    /** Fills in the form in Orca Skydive Voice. Only a press on Start there starts a session. */
    'voice.prepare': { input: Form; output: Voice | Failed }
    'voice.interrupt': { output: Voice | Failed }
    'voice.mute': { output: Voice | Failed }
    'voice.end': { output: Voice | Failed }
  }
}
