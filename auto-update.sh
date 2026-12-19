#!/bin/sh
# Turn automatic updates on or off on this Mac:  ./auto-update.sh on | off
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
<key>ProgramArguments</key><array><string>/bin/sh</string><string>$here/update.sh</string></array>
<key>StartInterval</key><integer>10800</integer>
<key>StandardOutPath</key><string>$here/update.log</string>
<key>StandardErrorPath</key><string>$here/update.log</string>
</dict></plist>
P
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null
  launchctl bootstrap "gui/$(id -u)" "$plist" && echo "On: checks every 3 hours while this Mac is awake." ;;
off)
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null; rm -f "$plist"; echo "Off." ;;
*) echo "Usage: ./auto-update.sh on | off" ;;
esac
