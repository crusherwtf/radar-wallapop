"""Cliente mínimo y educado de la búsqueda de Wallapop.

Reglas de cortesía (para no cargar su servicio):
- Pocas peticiones por ejecución y una pausa entre cada una.
- Si Wallapop responde 403/429 o algo raro, se para la ejecución entera
  (no se insiste ni se intenta esquivar el bloqueo).
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

URL = "https://api.wallapop.com/api/v3/search"
CABECERAS = {
    "Accept": "application/json",
    "Accept-Language": "es-ES,es;q=0.9",
    "X-DeviceOS": "0",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
}


class Bloqueado(Exception):
    """Wallapop ha dicho que paremos (403/429) o ha cambiado su API."""


class Cliente:
    def __init__(self, pausa: float = 2.5, timeout: float = 20):
        self.pausa = pausa
        self.timeout = timeout
        self.peticiones = 0
        self._ultima = 0.0

    def _get(self, params: dict) -> dict:
        espera = self.pausa - (time.monotonic() - self._ultima)
        if espera > 0:
            time.sleep(espera)
        url = URL + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers=CABECERAS)
        self._ultima = time.monotonic()
        self.peticiones += 1
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                raise Bloqueado(f"HTTP {e.code}") from e
            raise

    def detalle(self, item_id: str) -> dict | None:
        """Ficha del anuncio justo antes de avisar. None si ya no existe (vendido o borrado)."""
        espera = self.pausa - (time.monotonic() - self._ultima)
        if espera > 0:
            time.sleep(espera)
        req = urllib.request.Request(f"https://api.wallapop.com/api/v3/items/{item_id}", headers=CABECERAS)
        self._ultima = time.monotonic()
        self.peticiones += 1
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return None
            if e.code in (401, 403, 429):
                raise Bloqueado(f"HTTP {e.code}") from e
            raise

    def buscar(self, keywords: str, *, categoria: int = 24200, min_precio: int = 0,
               max_precio: int = 100000, paginas: int = 1, hasta_ts: float | None = None):
        """Anuncios más nuevos primero. Se detiene al llegar a anuncios anteriores a ``hasta_ts``."""
        params = {
            "keywords": keywords,
            "category_ids": categoria,
            "order_by": "newest",
            "source": "search_box",
            "latitude": 40.4168,
            "longitude": -3.7038,
            "min_sale_price": min_precio,
            "max_sale_price": max_precio,
        }
        for _ in range(paginas):
            datos = self._get(params)
            try:
                items = datos["data"]["section"]["payload"]["items"]
            except (KeyError, TypeError) as e:
                raise Bloqueado("formato de respuesta inesperado") from e
            yield from items
            siguiente = (datos.get("meta") or {}).get("next_page")
            if not items or not siguiente:
                return
            if hasta_ts and min(i.get("created_at", 0) for i in items) / 1000 < hasta_ts:
                return
            params = {"next_page": siguiente}
