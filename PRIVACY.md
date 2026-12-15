# Where your data goes

This package has no account, server, analytics or update check, and contains no network code of its own. Orca, your bot's model provider
and Apple each have their own rules.

| Data | Where it goes |
| --- | --- |
| **Your voice** | Recognised on this Mac by Apple's on-device speech recognition. This package doesn't save or send the audio. The microphone opens only after you press Start or Unmute. |
| **What you said, as text** | Into the bot's chat in Orca, without a confirmation step. Orca keeps the chat, and the bot's model provider receives it. |
| **App contents** | When the bot looks at an app you allowed, the text of its controls goes to the bot and its model provider. That can include anything shown there. |
| **Screenshots** | Off unless you turn them on for a session. Then pictures of that app's window go the same way. Orca may keep the picture files; this package doesn't delete them. |
| **Replies read aloud** | Off by default. Spoken by this Mac. |
| **Speech model** | Downloaded from Apple only if you press Download |

## On this Mac

- `~/Library/Application Support/Freefall for Orca` is a folder only your user can open. During a session it holds the bot's name, allowed
  apps and limits. `guard.json` stays afterwards, with bot names and chat IDs. Nothing you said is written there.
- The last 20 lines of the conversation stay in the app's memory until it quits. **Any program running as you can read them**, and can stop
  the session, through the same private socket the Orca panel uses. It can't start, unmute or approve that way.
- Your words are passed to the `orca` command as an argument, so other programs on this Mac could see them for a moment.
- The plugin runs as an ordinary program with your full user access. Orca asks you to approve that.

Use it only with apps whose contents you're willing to share with your bot's model provider.
