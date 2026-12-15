#!/bin/sh
# build.sh CONFIG.json OUTPUT_FOLDER   Builds "Orca Skydive Voice.app" there. No downloads; installs and starts nothing.
set -eu
[ $# -eq 2 ] || { echo "usage: build.sh CONFIG.json OUTPUT_FOLDER" >&2; exit 1; }
here=$(cd "$(dirname "$0")" && pwd)
app="$2/Orca Skydive Voice.app"
[ ! -e "$app" ] || { echo "$app is already there; nothing was changed." >&2; exit 1; }
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
xcrun swiftc -swift-version 5 -O -parse-as-library -target "$(uname -m)-apple-macos26.0" "$here"/app/*.swift -o "$app/Contents/MacOS/FreefallVoice"
cp "$here/engine/orca_voice.py" "$here/../LICENSE-Freefall" "$here/../NOTICE.md" "$app/Contents/Resources/"
cp "$1" "$app/Contents/Resources/config.json"
cat > "$app/Contents/Info.plist" <<'P'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>FreefallVoice</string>
<key>CFBundleIdentifier</key><string>local.freefall-orca.voice</string>
<key>CFBundleName</key><string>Orca Skydive Voice</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>0.4.2</string>
<key>CFBundleVersion</key><string>1</string>
<key>LSMinimumSystemVersion</key><string>26.0</string>
<key>NSMicrophoneUsageDescription</key><string>To hear what you say to your Orca bot while a session you started is on.</string>
<key>NSSpeechRecognitionUsageDescription</key><string>To turn your speech into text on this Mac.</string>
</dict></plist>
P
codesign --force --sign - "$app"
