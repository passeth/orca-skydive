# Turn it on and off: {{BOT}}

`configure.py` wrote this file. Nothing below has been run. Read the package's README.md first.

## Before you start

1. If you have an older version of this plugin or app: end its session, quit the app, run `orca plugin dev unload` with that
   plugin's folder, and `orca bot tools rm hands --bot {{BOT}}`.
2. Choose the bot's permission yourself; nothing here changes it. In **Full access** nothing asks you before the bot uses a tool, so in an
   apps-only session the guard is the only thing refusing its shell and files. It is not a sandbox. **Ask for approval** adds Orca's own question.
3. Check that `Orca Skydive Voice.app` is in `{{OUT}}`. If not, run `configure.py` again with `--build` and a new output folder.

## Turn it on

**1. The guard.** It goes in the bot's own folder, which Orca keeps in `~/.orca/bots/`. This stops if the folder isn't there
or already has Claude settings; in that case merge the two `hooks` entries by hand.

    B="$HOME/.orca/bots/{{BOT}}"
    test -d "$B" && test ! -e "$B/.claude/settings.json" && mkdir -p "$B/.claude" && cp "{{OUT}}/bot-settings.json" "$B/.claude/settings.json" && echo installed

**2. App control, for this bot only.** It stays until you remove it, but refuses everything outside a session.

    orca bot tools add "{{OUT}}/engine/orca_voice.py hands {{BOT}}" --name hands --bot {{BOT}}
    orca bot tools --bot {{BOT}}

The name must be exactly `hands`: the guard lets only that name through.

**3. The plugin.** The first command shows what it may do and prints a second one with `--approve`. Run that only if you accept it.

    orca plugin dev load "{{OUT}}/plugin"

**4. A fresh chat. Don't skip this.** Open a **new** chat with {{BOT}} now, after steps 1 and 2, and use only that one for voice. A chat that
was already open can keep its old tools, including an older `hands`, and its old permission. It may not have the guard either. Check the
permission shown in the new chat.

**5. The app.**

    open "{{OUT}}/Orca Skydive Voice.app"

## First test, with made-up data only

1. Choose `{{BOT}}`, **the new chat** (not Home, which is picked for you; the new one says "empty"), one harmless app and 5 minutes. Leave the shell, any-app and screenshot switches off. Press Start.
2. Ask for a search in that app. **Pass**: the app itself shows the result, and the window says "Apps only: the guard is
   refusing the bot's other tools."
3. Ask the bot to run `date` in its shell. **Pass**: the chat shows the call refused with "Voice session for apps only". If the bot just
   says no without trying, that proves nothing.
4. Say "멈춰" or "stop" while it works. **Pass**: Stopped, and the app stops changing.
5. End the session, then type in the bot's chat: "Use your hands tools to read that app." **Pass**: refused.

If the session ends by itself with "The guard is not running", the guard isn't loaded in that chat. Check step 1, then
open another new chat.

## Freefall's own tools

{{FREEFALL}}
## Turn it off (in this order)

    orca bot tools rm hands --bot {{BOT}}
    orca bot tools --bot {{BOT}}
    cmp -s "{{OUT}}/bot-settings.json" "$HOME/.orca/bots/{{BOT}}/.claude/settings.json" && rm "$HOME/.orca/bots/{{BOT}}/.claude/settings.json"
    orca plugin dev unload "{{OUT}}/plugin"

End the session and quit Orca Skydive Voice first. Then close the chats you used: an open chat can keep `hands` after it is removed.
`pgrep -fl orca_voice.py` shows any that are left. If you merged the guard by hand, take its two entries out by hand.

**Delete `{{OUT}}` last.** If the guard is still set up when its file is gone, Claude Code refuses all of the bot's tools. Then turn off
the microphone for Orca Skydive Voice in System Settings > Privacy & Security. To remove everything, also delete `~/Library/Application Support/Freefall for Orca`.
