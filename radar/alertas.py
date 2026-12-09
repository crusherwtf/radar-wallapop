"""Texto de las alertas de Telegram: qué es, cuánto ganar y cómo negociar."""
from __future__ import annotations

import html
import time

from .filtros import en_mallorca
from .mercado import Valoracion
from .modelos import Modelo

COMPROBAR = {
    "iphone": "Pide captura de Ajustes › General › Información (IMEI y «Piezas y servicio») y de "
              "Ajustes › Batería. Al recibirlo: Buscar mi iPhone desactivado y Face ID probado.",
    "dron": "Pide número de serie, horas de vuelo y que lo desvincule de su cuenta DJI. "
            "Pregunta por golpes y si tiene DJI Care Refresh.",
    "ipad": "Pide captura de Ajustes › General › Información y de la batería. "
            "Buscar mi iPad desactivado al recibirlo.",
    "mac": "Pide captura de «Acerca de este Mac» (chip, RAM, disco) y de los ciclos de batería. "
           "Buscar mi Mac desactivado y SIN perfil MDM de empresa.",
}
NOMBRE_CORTO = {"iphone": "el iPhone", "dron": "el dron", "ipad": "el iPad", "mac": "el Mac"}


def url_anuncio(item: dict) -> str:
    return f"https://es.wallapop.com/item/{item['web_slug']}"


def foto(item: dict) -> str | None:
    imgs = item.get("images") or []
    return imgs[0]["urls"].get("medium") if imgs else None


ESTADOS = {"new": "nuevo", "as_good_as_new": "como nuevo", "good": "buen estado",
           "fair": "aceptable", "has_given_it_all": "muy usado"}


def texto_alerta(item: dict, modelo: Modelo, v: Valoracion, bateria: int | None,
                 ahora: float | None = None, ficha: dict | None = None, vel=None,
                 muestras_min: int = 8) -> str:
    e = html.escape
    ahora = ahora or time.time()
    precio = item["price"]["amount"]
    minutos = max(0, int((ahora - item["created_at"] / 1000) / 60))
    hace = f"hace {minutos} min" if minutos < 120 else f"hace {minutos // 60} h"
    loc = item.get("location") or {}
    envio = "🚚 envío" if (item.get("shipping") or {}).get("user_allows_shipping") else "🤝 solo en mano"
    if en_mallorca(item):
        envio = "🏝️ en Mallorca · " + envio
    cabecera = "🔥 <b>CHOLLO</b>" if v.tipo == "chollo" else "🤝 <b>A NEGOCIAR</b>"
    aviso_clave = ""
    if v.clave_usada != modelo.clave:
        aviso_clave = " ⚠️ <i>(comparado sin capacidad exacta)</i>"

    lineas = [
        f"{cabecera} · {e(modelo.nombre)}",
        f"<i>{e(item.get('title', '')[:80])}</i>",
        "",
        f"💶 Pide <b>{precio:.0f} €</b> · Mercado ~{v.mediana:.0f} € ({v.muestras} anuncios){aviso_clave}",
        f"📈 Margen si pagas lo que pide: <b>{v.margen:.0f} €</b>",
        f"🎯 Ofrece <b>{v.oferta_inicial} €</b> · No pases de <b>{v.oferta_maxima} €</b>",
    ]
    if bateria is not None:
        icono = "🔋" if bateria >= 85 else "🪫"
        lineas.append(f"{icono} Batería {bateria}%")
    elif modelo.categoria in ("iphone", "ipad", "mac"):
        lineas.append("🔋 Batería: no la dice, pregúntala")
    if modelo.extras:
        lineas.append("➕ " + ", ".join(modelo.extras))
    lineas.append(f"📍 {e(loc.get('city', '?'))} · {envio} · ⏱️ {hace}")
    if ficha:
        estado = ((ficha.get("type_attributes") or {}).get("condition") or {}).get("value")
        cont = ficha.get("counters") or {}
        partes = []
        if estado:
            partes.append(f"Estado: {ESTADOS.get(estado, estado)}")
        partes.append(f"👀 {cont.get('views', 0)} visitas · 💬 {cont.get('conversations', 0)} ya le han escrito")
        lineas.append(" · ".join(partes))
    if vel is not None and vel.muestras >= muestras_min:
        med = f" · suele irse en ~{vel.mediana_dias:.0f} días" if vel.mediana_dias is not None else ""
        lineas.append(f"⏱️ Se vende en ≤14 días el {vel.pct_14 * 100:.0f} % ({vel.muestras} anuncios){med}")
    else:
        lineas.append("⏱️ Velocidad de venta: aún sin datos de este modelo")
    if precio < v.mediana * 0.65:
        lineas.append("⚠️ <b>Demasiado barato: posible estafa.</b> Nada de pagar fuera de Wallapop, "
                      "ni señal, ni Bizum. Si es en mano, prueba el aparato antes de pagar.")
    oferta = v.oferta_inicial
    con_envio = (item.get("shipping") or {}).get("user_allows_shipping")
    forma = "con envío por Wallapop" if con_envio else "y paso a recogerlo"
    lineas += [
        "",
        f"✉️ <code>¡Hola! Me interesa {NOMBRE_CORTO[modelo.categoria]}. ¿Me lo dejarías en {oferta} € "
        f"{forma}? Si te encaja lo compro ahora mismo.</code>",
        "",
        f"✅ {e(COMPROBAR[modelo.categoria])} Paga siempre dentro de Wallapop.",
    ]
    return "\n".join(lineas)


def texto_resumen(stats: dict, cerca: list[dict]) -> str:
    lineas = [
        "📊 <b>Resumen del día</b>",
        f"Anuncios revisados: {stats.get('revisados', 0)}",
        f"Alertas enviadas: {stats.get('alertas', 0)}",
        "Descartados: " + ", ".join(f"{k} {v}" for k, v in sorted(stats.get('descartes', {}).items())) if stats.get("descartes") else "Descartados: 0",
    ]
    if cerca:
        lineas += ["", "Los que más se acercaron (sin llegar al margen):"]
        for c in cerca[:3]:
            lineas.append(f"• {html.escape(c['nombre'])} a {c['precio']:.0f} € → margen {c['margen']:.0f} € "
                          f"<a href=\"{c['url']}\">ver</a>")
    return "\n".join(lineas)
