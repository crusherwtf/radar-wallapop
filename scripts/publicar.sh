#!/bin/sh
# Publicar = comprobar antes, subir y comprobar que el Mac sigue lanzando el radar.
# Desde el 18-dic-2026 el radar corre en el Mac (Wallapop rechaza a los servidores de GitHub).
set -e
cd "$(git rev-parse --show-toplevel)"
echo "1/3 Pruebas locales"
/opt/homebrew/bin/python3 -m unittest discover -s tests -t . -q
echo "2/3 Subiendo a GitHub"
git push -q origin HEAD
echo "3/3 Comprobando el radar del Mac"
launchctl print "gui/$(id -u)/com.crusherwtf.radar-wallapop" >/dev/null 2>&1 \
  || { echo "❌ El radar no está programado en el Mac: sh scripts/mac/instalar.sh"; exit 1; }
tail -n 3 "$HOME/Library/Logs/radar-wallapop.log" 2>/dev/null || true
echo "✅ Publicado y comprobado"
