"""Envío de alertas por Telegram (Bot API, sin dependencias)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request


class Telegram:
    def __init__(self, token: str, chat_id: str):
        self.base = f"https://api.telegram.org/bot{token}/"
        self.chat_id = chat_id

    def _post(self, metodo: str, datos: dict) -> dict:
        req = urllib.request.Request(
            self.base + metodo,
            data=json.dumps(datos).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            return json.loads(e.read() or b"{}") | {"ok": False}

    def mensaje(self, texto: str, boton: tuple[str, str] | None = None) -> bool:
        datos = {"chat_id": self.chat_id, "text": texto, "parse_mode": "HTML",
                 "disable_web_page_preview": True}
        if boton:
            datos["reply_markup"] = {"inline_keyboard": [[{"text": boton[0], "url": boton[1]}]]}
        return bool(self._post("sendMessage", datos).get("ok"))

    def alerta(self, texto: str, foto: str | None, url: str) -> bool:
        rotulo = "Abrir en Wallapop" if "wallapop.com" in url else "Ver la oferta"
        boton = {"inline_keyboard": [[{"text": rotulo, "url": url}]]}
        if foto and len(texto) <= 1024:
            r = self._post("sendPhoto", {"chat_id": self.chat_id, "photo": foto, "caption": texto,
                                         "parse_mode": "HTML", "reply_markup": boton})
            if r.get("ok"):
                return True
        return self.mensaje(texto, (rotulo, url))
