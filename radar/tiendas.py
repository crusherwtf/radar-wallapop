"""Ofertas de tiendas (vía el RSS de Chollómetro) comparadas con la reventa en Wallapop.

Idea: comprar NUEVO en una tienda con derecho de devolución, anunciarlo
precintado en Wallapop y, si no se vende a tiempo, devolverlo.
El valor de reventa sale de la mediana de Wallapop (aparatos usados), así que
es conservador: uno precintado suele venderse algo por encima.
"""
from __future__ import annotations

import email.utils
import html
import re
import urllib.request
import xml.etree.ElementTree as ET

from .modelos import identificar, normalizar

# «nuevos» cubre una media hora; «populares», un par de horas con lo mejor votado.
LISTADOS = ("https://www.chollometro.com/rss/nuevos", "https://www.chollometro.com/rss/populares")
NS = {"pepper": "http://www.pepper.com/rss", "media": "http://search.yahoo.com/mrss/"}

# Días de devolución. Por defecto, el mínimo legal (14) para compras online a empresas.
DEVOLUCION = {"amazon": 30, "back market": 30}
EXCLUIR_TIENDAS = re.compile(r"aliexpress|temu|shein|wallapop|ebay|vinted|milanuncios|banggood|gearbest")
# En una oferta de tienda, el título manda: fuera fundas, cargadores, cables…
ACCESORIO = re.compile(r"\b(?:funda|carcasa|protector|cristal templado|cargador|cable|correa|soporte|"
                       r"adaptador|bateria externa|powerbank|teclado|raton|pencil|lapiz|helices|filtros|"
                       r"bolsa|maleta|mochila|repuesto|recambio)\b")
CATEGORIAS = ("iphone", "dron", "ipad", "mac")


def precio_eur(texto: str | None) -> float | None:
    if not texto:
        return None
    m = re.search(r"(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})?|\d+(?:,\d{1,2})?)\s*€", texto)
    if not m:
        return None
    return float(m.group(1).replace(".", "").replace(",", "."))


def dias_devolucion(tienda: str) -> int:
    t = normalizar(tienda)
    return next((d for k, d in DEVOLUCION.items() if k in t), 14)


def descargar(url: str = LISTADOS[0], timeout: float = 20) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Macintosh) Chrome/131",
                                               "Accept": "application/rss+xml, text/xml"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def ofertas(xml: bytes) -> list[dict]:
    """Ofertas del RSS que son un iPhone, dron DJI, iPad o Mac reconocible y nuevo."""
    canal = ET.fromstring(xml).find("channel")
    salida = []
    for it in canal.findall("item") if canal is not None else []:
        titulo = html.unescape(it.findtext("title") or "")
        merchant = it.find("pepper:merchant", NS)
        tienda = merchant.get("name", "") if merchant is not None else ""
        precio = precio_eur(merchant.get("price") if merchant is not None else None)
        t = normalizar(titulo)
        if not precio or EXCLUIR_TIENDAS.search(normalizar(tienda)) or ACCESORIO.search(t):
            continue
        if re.search(r"reacondicionad|segunda mano|usado|renewed|outlet", t):
            continue
        modelo = next((m for c in CATEGORIAS if (m := identificar(titulo, "", c))), None)
        if modelo is None:
            continue
        fecha = it.findtext("pubDate")
        ts = email.utils.parsedate_to_datetime(fecha).timestamp() if fecha else None
        img = it.find("media:content", NS)
        salida.append({
            "id": "cm-" + (it.findtext("guid") or it.findtext("link") or titulo),
            "titulo": titulo, "tienda": tienda, "precio": precio, "modelo": modelo,
            "url": it.findtext("link") or "", "ts": ts,
            "foto": img.get("url").replace("150x150", "300x300") if img is not None else None,
        })
    return salida


def texto_oferta(o: dict, mediana: float, muestras: int, reventa: float, margen: float,
                 vel=None, muestras_min: int = 8) -> str:
    e = html.escape
    dias = dias_devolucion(o["tienda"])
    lineas = [
        f"🛒 <b>OFERTA EN TIENDA</b> · {e(o['modelo'].nombre)}",
        f"<i>{e(o['titulo'][:90])}</i>",
        "",
        f"🏷️ <b>{o['precio']:.0f} €</b> en {e(o['tienda'])} (nuevo)",
        f"💶 Reventa en Wallapop ~{reventa:.0f} € (mediana de usados {mediana:.0f} €, {muestras} anuncios)",
        f"📈 Margen estimado: <b>{margen:.0f} €</b>",
        f"↩️ Devolución: {dias} días{'' if dias > 14 else ' (mínimo legal; mira si la tienda da más)'}",
    ]
    if vel is not None and vel.muestras >= muestras_min:
        med = f" · suele irse en ~{vel.mediana_dias:.0f} días" if vel.mediana_dias is not None else ""
        lineas.append(f"⏱️ En Wallapop se vende en ≤14 días el {vel.pct_14 * 100:.0f} %{med}")
    lineas += [
        "",
        f"✅ No lo abras: anúncialo precintado en Wallapop. Si a los {max(dias - 4, 7)} días no se ha vendido, "
        "devuélvelo a tiempo. Comprueba antes en la tienda el precio final y el plazo de devolución.",
    ]
    return "\n".join(lineas)
