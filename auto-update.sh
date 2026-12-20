#!/bin/sh
# Turn nightly updates on or off on this Mac:  ./auto-update.sh on | off
# caffeinate -s keeps the Mac awake during the run, only while it is plugged in.
label=com.sneaker-search-index.update
plist="$HOME/Library/LaunchAgents/$label.plist"
here="$(cd "$(dirname "$0")" && pwd)"
case "$1" in
on)
  mkdir -p "$HOME/Library/LaunchAgents"
  cat > "$plist" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$label</string>
<key>ProgramArguments</key><array><string>/usr/bin/caffeinate</string><string>-s</string><string>/bin/bash</string><string>$here/nightly.sh</string></array>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>20</integer><key>Minute</key><integer>0</integer></dict>
<key>StandardOutPath</key><string>$here/update.log</string>
<key>StandardErrorPath</key><string>$here/update.log</string>
</dict></plist>
P
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null
  launchctl bootstrap "gui/$(id -u)" "$plist" && echo "On: collects from 8 PM and publishes by 8 AM. Leave this Mac plugged in with the lid open overnight." ;;
off)
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null; rm -f "$plist"; echo "Off." ;;
*) echo "Usage: ./auto-update.sh on | off" ;;
esac
