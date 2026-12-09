#!/bin/sh
# Publicar = comprobar antes, subir, lanzar una pasada real en GitHub y comprobar después.
set -e
cd "$(git rev-parse --show-toplevel)"
echo "1/4 Pruebas locales"
python3 -m unittest discover -s tests -t . -q
echo "2/4 Subiendo a GitHub"
git push -q origin HEAD
echo "3/4 Lanzando una pasada del radar en GitHub Actions"
gh workflow run radar.yml
sleep 8
RUN=$(gh run list --workflow radar.yml --limit 1 --json databaseId --jq '.[0].databaseId')
echo "4/4 Esperando el resultado (run $RUN)"
gh run watch "$RUN" --exit-status >/dev/null
gh run view "$RUN" --log | grep -E "Pasada en|Precios iniciales|Wallapop ha frenado" || true
echo "✅ Publicado y comprobado en remoto"
