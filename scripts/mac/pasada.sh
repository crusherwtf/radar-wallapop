#!/bin/sh
# Una pasada del radar desde el Mac (la lanza launchd cada 15 minutos).
cd "$(dirname "$0")/../.." || exit 1
TELEGRAM_TOKEN=$(security find-generic-password -s radar-wallapop -a TELEGRAM_TOKEN -w 2>/dev/null)
TELEGRAM_CHAT_ID=$(security find-generic-password -s radar-wallapop -a TELEGRAM_CHAT_ID -w 2>/dev/null)
export TELEGRAM_TOKEN TELEGRAM_CHAT_ID
echo "── $(date '+%F %T')"
exec /opt/homebrew/bin/python3 -m radar.main "$@"
