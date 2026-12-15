# Status: what is proven, and what isn't

Release candidate 0.4.2-rc1, 2026-12-15. Tried on one Mac only: Apple silicon, macOS 27.2.1, Orca 1.4.310, Claude Code 2.1.347.

## What 0.4.2 fixes

In 0.4.1, with **Read replies aloud** on, the microphone could stop about a second after Start while the window still said "Listening". macOS's echo
cancelling changed the sound devices, macOS then stopped the recording, and the app didn't notice. 0.4.2 doesn't use echo cancelling: the microphone
pauses while a reply is read aloud. If the devices change for another reason, the app opens the microphone again, or says that it couldn't.

Tested with the real speech recognition, made-up speech and a virtual microphone, three times: it hears, hears nothing while paused, hears again
afterwards, and still hears after the device changes twice. The 0.4.1 code went deaf in the same test.
With a real microphone there was one short session: it heard the request, the bot answered, and the microphone stayed on until the end.
Only the Voice app's listening changed, so the results below that name 0.4.1 still apply to the rest.

## With a real bot

One real Orca bot (Claude Code, Full access), with made-up data.

**0.4.1, with speech and approvals put in as text instead of through the microphone and window. All 16 checks passed:**

- Apps only, on Freefall's FixtureApp: an out-of-date chat name starts nothing; a search, with its Return approved, shows its results in the app; the
  guard really refuses the bot's shell; the app's fake Send button asks, does nothing when refused and works when allowed; "stop" and ending work.
- With its other tools: the bot talks, writes a small program and runs it in its shell, counts Orca's bots with the `orca` command, and adds two
  numbers in Calculator.

**0.4.1, with the real microphone and its window:** in ordinary use on the same Mac, spoken Korean reached a bot with its other tools on, which
answered, used its shell and worked with an app. That bot had no `hands` tools, so this doesn't prove the app control or its approval questions.

**Earlier versions, with the real microphone:** spoken Korean requests reached the bot, which used FixtureApp (0.3.0) and read web pages in Chrome (0.4.0).
In 0.3.0 one message went to an older chat, because the chat list was out of date. 0.4.1 refuses to start in that case.

## With a real app, without a bot

| Test | Result | What it covers |
| --- | --- | --- |
| `tests/live_fixture.py` | Passed, 17 steps | Voice's app control on the real FixtureApp: typing, search, Return and Send refused then allowed, a spoken stop in the middle of typing, drag, scroll, after the session |

Speech and approvals were scripted.

## Offline tests

All of these use scripted speech, fake bots and fake apps. `./run-tests.sh` runs them.

| Tests | Result | What they cover |
| --- | --- | --- |
| `test_voice` | 35 of 35 passed | Sending, correcting, stopping, limits, approvals, out-of-date chat lists, every way a session ends, what the panel may do |
| `test_guard` | 13 of 13 passed | Tools refused in apps-only sessions, broken or missing guard, session ended if the guard never runs, wrong bot refused |
| `test_configure` | 10 of 10 passed | Unsafe names and paths refused, nothing overwritten, nothing activated, Freefall left out by default, names and steps as intended |
| `test_release` | 6 of 6 passed | Planted keys, private paths, extra files, links and binaries are caught; the archive is repeatable |
| `orca plugin test` | 13 of 13 passed; `orca plugin check` drew all 7 sample screens | Panel and commands, including against the real engine |
| `claude_offline` | 5 of 5 passed | The real Claude Code program, in a sandbox with a scripted model, obeys the guard |
| App build and `--selftest` | Passed | It compiles, splits speech into sentences, decides when to open a dead microphone again, and never swaps in another chat. It doesn't open the window. |

Four safety checks (Return, changed controls, out-of-date chats, refused apps) were also broken on purpose, one at a time. The tests failed each time,
as they should.

## Not tested

- 0.4.2 with a real microphone for longer, and hearing the next request after a reply was read aloud
- The `hands` app control and its approval questions with a real microphone since 0.4.1
- Approving or refusing by voice with a real microphone, how well replies are read aloud, English speech, and apps other than FixtureApp, Chrome and Calculator
- The steps in `COMMANDS.md` on any other Mac
- Intel Macs, macOS 26, other Orca versions, and bots that aren't Claude Code

## Known limits

- While a reply is read aloud, nothing you say is heard, "stop" included. Use the **Stop the bot** button.
- **The guard is not a security boundary.** It's a Claude Code hook in a folder the bot can write to. Outside a session, a bot with a shell
  can change it. Commands already running when a session starts keep going. **Full access is not sandboxed**: if the guard fails, nothing asks
  you before the bot uses its other tools. With Ask for approval, Orca would still ask.
- **The bot has its tools until the guard runs.** The guard locks a chat when your first message arrives. If it isn't installed, the bot can
  use its other tools for up to about 30 seconds before the session ends.
- Apps-only sessions need a Claude Code bot. Orca's own plugin hook for checking tools covers terminal agents, not bot chats.
- Orca has no documented command that force-stops a bot. Stop cuts off app control and *asks* the bot to stop.
- "Ask first" rules read the names of controls. A misleading name can slip through. For clicks by position, drags and shortcuts you approve the
  action, not what is under it at that moment.
- The list of apps that are always refused can't be complete. Code editors with a built-in terminal aren't on it.
- `hands` is added to a bot until you remove it. Orca has no temporary or per-chat version.
- **A chat that is already open can keep its old tools and permission**, even after you change or remove them. Use a fresh chat after each
  change. An old `hands` process was seen still running in an open chat after `hands` had been removed.
- A bot's own instructions can limit it further, for example to one test app. This package doesn't change them.
- The app is signed for the Mac it was built on only, so macOS may ask for the microphone again after each build.
- What the bot reads in an app could contain instructions meant to mislead it. Use apps you trust.

## Orca's Pet

**This package doesn't connect to the Pet.** Orca 1.4.310 already animates its Pet from the activity of all agents, bot chats included. No
supported way was found for a plugin to choose which bot the Pet follows, change its state or picture, or move it outside Orca's window.
A floating Pet for one chosen bot needs a change in Orca itself.
