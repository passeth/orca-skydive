import type { OrcaWorkerApi } from 'orca/worker'
import { connectVoice, openApp, talker, VOICE_SOCKET } from './voice'

let stop = () => {}

export default function activate(orca: OrcaWorkerApi): void {
  stop = connectVoice(orca, talker(VOICE_SOCKET), openApp)
}

export function deactivate(): void {
  stop()
}
