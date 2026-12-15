#!/bin/sh
# All offline tests. Needs `orca` for the plugin tests and `claude` for the last one; each is skipped, and said so, if missing.
set -eu
cd "$(dirname "$0")"
for t in test_voice test_guard test_configure test_release; do echo "== $t"; /usr/bin/python3 -B "tests/$t.py"; done
if command -v orca >/dev/null; then echo "== plugin"; orca plugin test plugin; orca plugin check plugin; else echo "SKIPPED plugin: no orca command"; fi
if command -v claude >/dev/null; then echo "== claude_offline"; /usr/bin/python3 -B tests/claude_offline.py; else echo "SKIPPED claude_offline: no claude command"; fi
