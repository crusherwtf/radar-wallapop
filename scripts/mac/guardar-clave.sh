#!/bin/sh
# Guarda la clave del bot y tu chat de Telegram en el llavero del Mac (no en el repo, que es público).
# Uso: sh scripts/mac/guardar-clave.sh
set -e
printf "Pega la clave del bot (@BotFather → /mybots → RadarChollosReventa_bot → API Token) y pulsa Intro: "
stty -echo; read TOKEN; stty echo; echo
[ -n "$TOKEN" ] || { echo "No has pegado nada."; exit 1; }
echo "Ahora manda cualquier mensaje al bot en Telegram (por ejemplo «hola»). Espero 60 segundos…"
CHAT=""
i=0
while [ $i -lt 12 ] && [ -z "$CHAT" ]; do
  sleep 5; i=$((i+1))
  CHAT=$(curl -s "https://api.telegram.org/bot$TOKEN/getUpdates" | /opt/homebrew/bin/python3 -c '
import json,sys
d=json.load(sys.stdin)
ids=[u["message"]["chat"]["id"] for u in d.get("result",[]) if "message" in u]
print(ids[-1] if ids else "")')
done
[ -n "$CHAT" ] || { echo "No ha llegado ningún mensaje al bot. Vuelve a probar."; exit 1; }
security add-generic-password -U -s radar-wallapop -a TELEGRAM_TOKEN -w "$TOKEN"
security add-generic-password -U -s radar-wallapop -a TELEGRAM_CHAT_ID -w "$CHAT"
echo "✅ Guardado en el llavero."
