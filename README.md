# Orca Skydive (unofficial, 0.4.1 release candidate)

Talk to one Orca bot and let it use the Mac apps you choose, while you watch and can stop it at any time.
Prefer typing? Keep the microphone off and write in the chat.

**한국어 요약:** 맥에서 Orca 봇 하나와 말로 대화하면서, 허용한 앱만 조작하게 하는 비공식 Orca 플러그인입니다. 음성 인식은 맥 안에서
처리합니다. 전송·구매·삭제로 보이는 버튼과 Return 키는 항상 먼저 물어봅니다. 아직 시험판이고 보안 경계가 아니니, 쓰기 전에 `STATUS.md`의
한계를 읽어 주세요.

    your voice -> Apple speech recognition on this Mac -> Orca Skydive Voice -> the bot's own chat in Orca
    the bot -> hands_* tools -> Orca's `orca computer` commands -> the app

Your Orca bot does the thinking. There is no second planner. This is **not** Freefall's computer-use agent: the app control here was
written separately, and only a few safety rules come from Freefall. See `NOTICE.md`.

The package was called "Freefall for Orca" before. Its folder, plugin ID (`freefall-orca`), app ID and data folder keep that older name.

**Read `STATUS.md` before relying on it.** It is a release candidate, tried on one Mac. It is not a sandbox: it runs with your full
user access, and a bot with its other tools can do anything that bot can do in Orca.

## What's in it

| Part | What it does |
| --- | --- |
| `plugin/` | The Orca plugin: one panel, three commands and a status bar item. It can fill in the form, stop, mute and end. It can't start a session, unmute or approve. |
| `voice/app/` | Orca Skydive Voice, the Mac app that listens. Its window is the only place to start, unmute and approve. |
| `voice/engine/orca_voice.py` | Passes your words to the chat, gives the bot its app tools (`hands`), and runs the guard |
| `bot/` | Templates for the guard's settings and the on/off steps |
| `configure.py` | Makes a copy for your Mac and bot. Activates nothing. |
| `release.py` | Audits these files and packs them |

## You need

- An Apple silicon or Intel Mac with macOS 26 or newer, and Xcode or its command line tools (they provide Swift and Python 3).
  Only Apple silicon with macOS 27.2.1 has been tried.
- Orca 1.4.310, the only version tried, with its computer-use permissions already granted
- For apps-only sessions: a **Claude Code** bot, with Claude Code 2.1.295 or newer
- A bot name without spaces, and an output path made of plain letters, digits and `. _ + -`
- Apple's speech model for your language. If it's missing, Orca Skydive Voice offers to download it from Apple.

## Set it up

1. `cp config.example.json config.json`, then fill it in:

   | Setting | Meaning |
   | --- | --- |
   | `orca_cli` | Full path of the `orca` command |
   | `output_dir` | A new folder for your copy. Existing folders are never overwritten. |
   | `bot` | The exact name of the one bot that gets app control |
   | `apps` | Bundle IDs filled in for you, such as `["com.apple.Notes"]`. `[]` means you choose each time. `"any"` starts with the any-app switch on; the apps that are always refused stay refused. |
   | `other_tools` | `false` starts sessions as apps only. `true` starts them with the bot's other tools on, such as its shell. You can still switch per session. |
   | `language` | `ko-KR` or `en-US` |
   | `freefall_command` | Optional full path of a `freefall` command you already have. `null` leaves Freefall's own tools out. |
   | `offer_freefall_to_every_agent` | `false`. If `true`, the plugin offers Freefall's tools to **every** agent Orca launches. |

2. `/usr/bin/python3 -I configure.py config.json --check`
3. `/usr/bin/python3 -I configure.py config.json --build`
4. Follow `COMMANDS.md` in the new folder. It has the exact steps to turn everything on, test it, and turn it off again.

**What you are allowing**

| Where | What you approve | How to take it back |
| --- | --- | --- |
| Orca | The plugin runs its own code **with your full user access**. After that, Orca runs later edits in that folder without asking again. | `orca plugin dev unload` |
| The bot's folder | The guard: a Claude Code hook in that bot's `.claude/settings.json` | Delete the file, as in `COMMANDS.md` |
| The bot | Its `hands` tools. They stay until removed, and refuse everything outside a session. | `orca bot tools rm` |
| macOS | Microphone and speech recognition, for Orca Skydive Voice | System Settings > Privacy & Security |

There are no packages to install. It needs only Orca and what comes with macOS and Xcode's command line tools.

## Use it

1. In the Orca Skydive panel, open Orca Skydive Voice, then choose the bot and the chat.
2. Press **Continue in Orca Skydive Voice**, check the chat there, and press **Start**. Only that window can start a session.
3. Talk. Say "멈춰" or "stop" to stop the bot, and "세션 종료" or "end session" when you are done.

## How a session behaves

- Off until you press Start. Ends when you say so ("세션 종료", "end session"), after the time you set (10 minutes unless you change it),
  after 10 quiet minutes, or when the app quits or crashes.
- **What you say is sent without a confirmation step.** Mute when you talk to someone else.
- "멈춰" or "stop" on its own, or the Stop button, cuts off app control at once and asks the bot to stop.
- The bot can use only the apps you list. Orca, System Settings, and the terminals, script runners and password managers it knows are always
  refused. The list can't be complete, and code editors with a built-in terminal aren't on it.
- **Return always asks first**, in search fields too. So do controls that look like sending, buying, deleting or confirming, controls without a
  name, text with line breaks, dragging, and most shortcuts. If the control changes while you decide, nothing is done.
- It won't start in a chat that was renamed, used or closed since the list was loaded. Chats are shown with the start of their ID, and
  "empty" if nothing was ever asked in them.

**Two kinds of session**

- **Apps only (default).** A guard in the bot's folder refuses its shell, files, web and every other tool, until the first message after
  the session. If the guard isn't seen within about 30 seconds of your first message, the bot is asked to stop and the session ends.
- **With its other tools.** The bot works as it does in Orca: it can talk, run commands, write code and use apps. You turn it on in Orca Skydive
  Voice, or for every session with `other_tools`. The bot can then go around the app list, and in Full access nothing asks before it runs a command.

## Your bot's own instructions still apply

This package doesn't change what your bot was told. If its instructions (such as `SOUL.md`) limit it to certain apps, it may refuse the
others even when you allow them here.

## Tests

    ./run-tests.sh

Everything runs offline with fakes. It never uses the microphone, a bot, your clipboard or a real app. `STATUS.md` lists the results.
`tests/live_fixture.py` is different: it controls a real test app, Freefall's FixtureApp, so it isn't part of that script.

## Problems and security

Report ordinary problems under this repository's **Issues**. Report security problems privately, with **Security > Report a vulnerability**.
Don't include real conversations, screenshots or names.

## License

MIT, see `LICENSE`. The parts taken from Freefall are also MIT, see `LICENSE-Freefall` and `NOTICE.md`.
