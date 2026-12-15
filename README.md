# Orca Skydive (unofficial, 0.4.2 release candidate)

**English** · [한국어 설명서](README.ko.md)

Talk to one of your Orca bots on a Mac. It answers, runs commands, writes code and uses Mac apps, while you watch and can stop it at any
time. Prefer typing? Keep the microphone off.

    your voice -> Apple speech recognition on this Mac -> Orca Skydive Voice -> the bot's own chat in Orca
    the bot -> hands_* tools -> Orca's `orca computer` commands -> the app

Your Orca bot does the thinking. There is no second planner, and this is **not** Freefall's computer-use agent: the app control here was
written separately, and only a few safety rules come from Freefall. See [NOTICE.md](NOTICE.md).

> **Before you rely on it:** this is a release candidate, tried on one Mac, and it is **not a sandbox**. It runs with your full user access, and a
> bot with its other tools can do anything that bot can do in Orca. [STATUS.md](STATUS.md) lists what was tested and the known limits.
> [PRIVACY.md](PRIVACY.md) says where your words and app contents go.

**Contents:** [What you need](#what-you-need) · [Choose a setup](#choose-a-setup) · [Set it up](#set-it-up) · [Settings](#settings) ·
[Use it](#use-it) · [What to say](#what-to-say) · [When it asks first](#when-it-asks-first) · [Problems](#problems) · [Update or remove](#update-or-remove)

## What you need

- An Apple silicon or Intel Mac with macOS 26 or newer, and Xcode or its command line tools (they provide Swift and Python 3).
  Only Apple silicon with macOS 27.2.1 has been tried.
- Orca 1.4.310, the only version tried, with its computer-use permissions already granted
- A bot you already have in Orca, with no spaces in its name. Apps-only sessions need a **Claude Code** bot and Claude Code 2.1.295 or newer.
- Apple's speech model for your language. If it's missing, Orca Skydive Voice offers to download it from Apple.

There are no packages to install.

## Choose a setup

| You want | `other_tools` | Steps in `COMMANDS.md` |
| --- | --- | --- |
| **A normal Orca bot, by voice**: talk, shell, code and apps | `true` | 2 to 5. Step 1, the guard, matters only for apps-only sessions. |
| **Apps only**: the bot's shell, files and web are refused during the session | `false` | 1 to 5 |
| **Just voice** for a bot that has the tools it needs | `true` | 3 and 5 |

You can switch between the first two for each session, if you did all five steps.

**App control belongs to one bot, the one in `config.json`.** You can pick any of your bots for a session with its other tools. But a bot without
the `hands` tools uses apps in its own way, and then this package's app list, blocked apps and approval questions don't apply to it.

## Set it up

**1. Get the files**

    git clone https://github.com/passeth/orca-skydive.git
    cd orca-skydive
    cp config.example.json config.json

**2. Fill in `config.json`.** These commands help:

    orca bot list                        # your bots' exact names
    command -v orca                      # where the orca command is
    osascript -e 'id of app "Notes"'     # an app's bundle ID

An example for a bot named `helper` that works like a normal Orca bot and may use any app that isn't blocked:

    {
      "orca_cli": "/Applications/Orca.app/Contents/Resources/bin/orca",
      "output_dir": "~/orca-skydive-local",
      "bot": "helper",
      "apps": "any",
      "other_tools": true,
      "language": "en-US",
      "freefall_command": null,
      "offer_freefall_to_every_agent": false
    }

For a careful start, use `"apps": ["com.apple.Notes"]` and `"other_tools": false`.

**3. Check, then build**

    /usr/bin/python3 -I configure.py config.json --check
    /usr/bin/python3 -I configure.py config.json --build

This makes a copy in `output_dir`, with the app in it. It turns nothing on.

**4. Turn it on.** Open `COMMANDS.md` in the new folder. It has the exact commands, with your paths and bot name filled in:

1. Install the guard in the bot's folder.
2. Give the bot its app tools (`hands`).
3. Load the plugin in Orca. Orca shows what it may do, and you approve it.
4. Open a **new** chat with the bot. A chat that was already open can keep its old tools.
5. Open Orca Skydive Voice. macOS asks for the microphone and speech recognition the first time.

**5. Tell the bot how to work (optional).** This package doesn't change your bot's own instructions. If they limit it to certain apps, it may refuse
the others even when you allow them here. Something like this in `~/.orca/bots/NAME/SOUL.md` works well:

    You can talk, run commands, write code and use Mac apps.
    Use hands_* tools for Mac apps. For Orca itself, use the `orca` command: its window is blocked for app control.
    Ask first before you send, post, buy, delete, push, publish, or change accounts or permissions.

**What you are allowing**

| Where | What you approve | How to take it back |
| --- | --- | --- |
| Orca | The plugin runs its own code **with your full user access**. After that, Orca runs later edits in that folder without asking again. | `orca plugin dev unload` |
| The bot's folder | The guard: a Claude Code hook in that bot's `.claude/settings.json` | Delete the file, as in `COMMANDS.md` |
| The bot | Its `hands` tools. They stay until removed, and refuse everything outside a session. | `orca bot tools rm` |
| macOS | Microphone and speech recognition, for Orca Skydive Voice | System Settings > Privacy & Security |

## Settings

**In `config.json`.** These are built into your copy. To change them, build again into a new `output_dir`.

| Setting | Meaning |
| --- | --- |
| `orca_cli` | Full path of the `orca` command |
| `output_dir` | A new folder for your copy, outside this one. Plain letters, digits and `. _ + -` only. Existing folders are never overwritten. |
| `bot` | The exact name of the one bot that gets app control. It is also the bot chosen when the Voice window opens. |
| `apps` | Bundle IDs filled in for you, such as `["com.apple.Notes"]`. `[]` means you choose each time. `"any"` starts with the any-app switch on. |
| `other_tools` | `true` starts sessions with the bot's other tools on, such as its shell. `false` starts them as apps only. |
| `language` | `ko-KR` or `en-US` |
| `freefall_command` | Optional full path of a `freefall` command you already have. `null` leaves Freefall's own tools out. |
| `offer_freefall_to_every_agent` | Keep `false`. If `true`, the plugin offers Freefall's tools to **every** agent Orca launches. |

**In the Orca Skydive Voice window, for each session**

| Setting | Meaning |
| --- | --- |
| Bot, Chat | Who you talk to, and in which chat. "empty" marks a chat where nothing was ever asked; the code in brackets is the start of its ID. |
| Language | The language you speak: 한국어 or English |
| Use the microphone | Off means you type in the window instead |
| Read replies aloud | Your Mac reads the first 400 characters of each reply. The microphone pauses meanwhile, so the bot doesn't hear itself. Press **Stop the bot** to cut the reading off. |
| Let the bot use any app except blocked ones | Off shows a field for the apps it may use |
| Let the bot see app screenshots | Off by default: the bot reads an app's text and controls. Turn it on for apps that are mostly pictures. |
| Leave the bot its shell and other tools | On is a session with its other tools; off is apps only |
| Minutes | 5 to 120 |

The Orca panel can fill in the bot, chat, minutes and apps. The rest is set only in the Voice window.

## Use it

1. Click **Orca Skydive** in Orca, then **Open Orca Skydive Voice**.
2. Choose the bot and the chat, and press **Continue in Orca Skydive Voice**.
3. Check the form in the Voice window and press **Start**. Only that window can start a session, unmute or approve.
4. Talk. The window shows what it hears, what the bot is doing, and its replies. The panel in Orca shows the same conversation.
5. Say "end session" or "세션 종료", or press **End session**.

You can skip the panel and do everything in the Voice window. The menu bar icon stays visible when that window is closed, and can stop the bot or end
the session.

**Which chat?** Use a new one for a new subject, and go back to an old one to continue it. Your words go into the chat itself, so you can read
everything in Orca later. The conversation in the panel and the Voice window is only a short view of the latest lines. It isn't kept per session, and it's
gone when the Voice app quits.

## What to say

**Commands.** Each one counts only when it's the whole sentence.

| Say | What happens |
| --- | --- |
| "stop", "cancel", "hold on" · "멈춰", "그만", "중지", "잠깐만" | App control is cut off at once, and the bot is asked to stop. Then say what to do next. |
| "allow", "approve" · "허용", "승인" | Yes to the question on screen |
| "deny" · "거절", "안돼", "하지마" | No to it |
| "end session", "stop listening" · "세션 종료", "음성 종료" | The session ends |

**Everything else goes to the bot, without a confirmation step.** Mute when you talk to someone else.

**Examples**

| Kind | Example |
| --- | --- |
| Talk | "Explain this error in one sentence." |
| Terminal | "Show today's date in the shell." "Which folder here is the largest?" |
| Code | "Write a small script that adds two numbers, run it and tell me the result." |
| Orca itself | "How many bots do I have in Orca?" The bot uses the `orca` command for this. |
| An app | "Add 12 and 30 in Calculator." "Search for 'budget' in Notes." |
| A web page | "Read the page open in Chrome and sum it up." |
| Change of plan | Just speak while it works: "No, the second one." It reaches the bot as a correction. |

**Tips**

- Name the app, and say what the result should look like: "in Notes, make a new note titled Monday".
- Give one request at a time. Each thing you say allows up to 40 app actions; then the bot has to check with you.
- Spell out or type names, addresses and numbers that matter. Speech recognition gets them wrong most often.
- Enter passwords yourself. The app tools refuse password fields.
- If the window says "Waiting for you", the bot asked something in its chat. Answer it there, in Orca.

## When it asks first

For apps controlled through `hands`, the Voice window asks you before:

- **Return**, always, in search fields too
- Controls that look like sending, buying, deleting, sharing, signing in, installing or confirming, and controls without a name
- Text with line breaks, clicks by position, dragging, most shortcuts, and bringing an app to the front

Press **Allow once** or **Don't allow**, or say it. No answer in 60 seconds means no, and so does saying something else. If the control changes while you
decide, nothing is done.

**Always refused:** Orca, System Settings, and the terminals, script runners and password managers it knows. The list can't be complete, and code
editors with a built-in terminal aren't on it.

**This doesn't cover the bot's other tools.** Commands in its shell follow the bot's permission in Orca. In **Full access** nothing asks before they
run; choose **Ask for approval** in Orca if you want a question each time.

**How a session ends:** when you say so, after the minutes you set, after 10 quiet minutes, or when the app quits or crashes. In an apps-only session
it also ends if the guard isn't seen within about 30 seconds of your first message. The bot's other tools come back with the first message after the session.

## Problems

| What you see | What to do |
| --- | --- |
| The panel says **Not running** | Press **Open Orca Skydive Voice** |
| Your new chat isn't in the list | Click the Voice window, or choose the bot again: that reloads the list |
| "That chat has changed since the list was loaded" | Choose the chat again. It was renamed or used meanwhile, so nothing was started. |
| It doesn't hear you | While a reply is read aloud the microphone is paused. Otherwise check for **Unmute**, then System Settings > Privacy & Security > Microphone and Speech Recognition. macOS may ask again after each build. You can type meanwhile. |
| "The microphone stopped and could not be opened again" | The sound devices changed and the microphone didn't come back. Check it, then press **Unmute**. |
| The bot has no `hands` tools | Run `orca bot tools --bot NAME`, then open a **new** chat |
| The bot refuses an app you allowed | Its own instructions may limit it. See step 5 of the setup. |
| "The guard is not running" | Check step 1 in `COMMANDS.md` and open a new chat, or start with its other tools |
| "No voice session is on" | App control works only during a session. Press Start. |
| "The app did not seem to react" | Ask the bot to look again. Some apps show few controls; screenshots can help. |
| "Orca did not confirm that message" | Check the chat before you repeat it. It was not sent twice. |

Report other problems under this repository's **Issues**. Report security problems privately, with **Security > Report a vulnerability**.
Don't include real conversations, screenshots or names.

## Update or remove

**Update:** get the new files, choose a new `output_dir` and build again. Then follow "Before you start" and "Turn it on" in the new `COMMANDS.md`.

**Remove:** follow "Turn it off" in `COMMANDS.md`, in that order. Delete the output folder **last**: if the guard is still set up when its file is gone,
Claude Code refuses all of the bot's tools.

## What's in it

| Part | What it does |
| --- | --- |
| `plugin/` | The Orca plugin: one panel, three commands and a status bar item. It can fill in the form, stop, mute and end. It can't start a session, unmute or approve. |
| `voice/app/` | Orca Skydive Voice, the Mac app that listens |
| `voice/engine/orca_voice.py` | Passes your words to the chat, gives the bot its app tools (`hands`), and runs the guard |
| `bot/` | Templates for the guard's settings and the on/off steps |
| `configure.py` | Makes a copy for your Mac and bot. Activates nothing. |
| `release.py` | Audits these files and packs them |

The package was called "Freefall for Orca" before. Its archive, plugin ID (`freefall-orca`), app ID and data folder keep that older name.

**Tests:** `./run-tests.sh` runs everything offline with fakes. It never uses the microphone, a bot, your clipboard or a real app.
`tests/live_fixture.py` is separate, because it controls a real test app, Freefall's FixtureApp.

## License

MIT, see [LICENSE](LICENSE). The parts taken from Freefall are also MIT, see [LICENSE-Freefall](LICENSE-Freefall) and [NOTICE.md](NOTICE.md).
