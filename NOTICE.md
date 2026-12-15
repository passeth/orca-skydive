# Notices

**Orca Skydive is unofficial.** It is not made, reviewed or endorsed by the Freefall project, Orca's makers, or the makers of any
product called Skydive. It was called "Freefall for Orca" before, and some file names and IDs still say so.

## Taken from Freefall

Freefall: https://github.com/walidboulanouar/freefall, MIT, Copyright (c) 2026 Freefall contributors. The full license is in
`LICENSE-Freefall`. The commit used was `dc2e9f454c8125ddbcc7c9828c68d53159d7dcc0`, file `src/freefall/safety/gate.py`.

| Here, in `voice/engine/orca_voice.py` | There | Change |
| --- | --- | --- |
| `DENY_TEXT`, text that is never typed | `DENY_TEXT` | None |
| `SAFE_KEYS`, shortcuts that don't ask first | `SAFE_KEYS` and `SAFE_COMBOS` | Adapted: fewer shortcuts; copying and app switching ask first |
| Dragging always asks first | `rule_check` | Same rule, written again |

No other Freefall source, artwork, model, prompt or binary is included.

## Written separately

The app control the bot uses here (`hands_*`) is **not Freefall's computer-use agent**. It passes single actions to Orca's
documented `orca computer` commands. Freefall's planner, vision, input code, MCP server and app are separate software. This
package can point to a copy you already have (`freefall_command`), but doesn't include or need one.

The Orca plugin, Orca Skydive Voice app, guard and tests were also written for this package. It uses Apple's frameworks, the Python
and shell that come with macOS, and Orca's plugin API. It bundles no third-party packages.
