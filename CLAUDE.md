# Radar Wallapop

Bot de Telegram (@RadarChollosReventa_bot) que busca en Wallapop España iPhone, drones DJI, iPad y Mac con chip M baratos para revender (margen mínimo 150 €), y ofertas de tiendas en Chollómetro para comprar nuevo con devolución y revender en Wallapop (margen mínimo 100 €). El usuario vive en Mallorca.

- Antes de tocar nada: `docs/mapa-funciones.json`. Si creas una función, añádela.
- Solo librería estándar de Python (arranque rápido en Actions = menos minutos).
- Pruebas: `python3 -m unittest discover -s tests -t .`. Hook: `git config core.hooksPath .githooks`.
- Corre en el Mac del usuario (desde el 18-dic-2026): `scripts/mac/instalar.sh` lo programa cada 15 min con launchd; la clave del bot va en el llavero (`scripts/mac/guardar-clave.sh`), nunca en archivos. Usar `/opt/homebrew/bin/python3` (el del sistema es 3.9 y no vale).
- Publicar SOLO con `scripts/publicar.sh` (pruebas → push → comprobar que el Mac lo sigue lanzando).
- Repo PÚBLICO por decisión del usuario (9-dic-2026) para que Actions sea gratis: nunca subir `.env`, tokens ni el estado.
- Cortesía con Wallapop: una pasada cada 15 min, pausa de 2,5 s entre peticiones, se para ante 403/429. Nada de proxies ni de esquivar bloqueos.
- El precio de mercado sale de anuncios reales observados (nunca inventado). Sin 8 muestras, no hay alerta.
