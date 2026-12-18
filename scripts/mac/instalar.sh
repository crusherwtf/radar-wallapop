#!/bin/sh
# Programa el radar en el Mac: una pasada cada 15 minutos mientras el Mac esté encendido.
# Quitarlo: launchctl bootout gui/$(id -u)/com.crusherwtf.radar-wallapop
set -e
RAIZ=$(cd "$(dirname "$0")/../.." && pwd)
PLIST="$HOME/Library/LaunchAgents/com.crusherwtf.radar-wallapop.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cat > "$PLIST" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.crusherwtf.radar-wallapop</string>
  <key>ProgramArguments</key><array><string>/bin/sh</string><string>$RAIZ/scripts/mac/pasada.sh</string></array>
  <key>StartInterval</key><integer>900</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/radar-wallapop.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/radar-wallapop.log</string>
</dict></plist>
P
launchctl bootout "gui/$(id -u)/com.crusherwtf.radar-wallapop" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "✅ Radar programado cada 15 minutos. Registro: ~/Library/Logs/radar-wallapop.log"
