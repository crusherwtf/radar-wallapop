"""Una pasada del radar: busca, filtra, valora y avisa por Telegram.

Uso:
  python -m radar.main              # pasada normal (lo que ejecuta GitHub Actions)
  python -m radar.main --arranque   # solo aprende precios de mercado, sin alertas
  python -m radar.main --simular    # imprime las alertas en vez de mandarlas
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from .alertas import foto, texto_alerta, texto_resumen, url_anuncio
from .filtros import motivo_descarte, motivo_entrega
from .liquidez import Liquidez
from . import tiendas
from .mercado import Mercado, valorar
from .modelos import bateria, identificar
from .telegram import Telegram
from .wallapop import Bloqueado, Cliente

RAIZ = Path(__file__).resolve().parent.parent
MADRID = ZoneInfo("Europe/Madrid")
BLOQUEOS_PARA_AVISAR = 3
HORAS_ENTRE_INTENTOS = 12


def cargar_estado(ruta: Path) -> dict:
    if ruta.exists():
        return json.loads(ruta.read_text())
    return {}


def guardar_estado(ruta: Path, estado: dict) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado, separators=(",", ":")))
    tmp.replace(ruta)


def ajuste_bateria(categoria: str, bat: int | None) -> float:
    """Valor que se resta si habrá que cambiar la batería para revender."""
    if bat is None or categoria not in ("iphone", "ipad", "mac"):
        return 0.0
    if bat < 80:
        return -90.0
    if bat < 85:
        return -40.0
    return 0.0


class Avisador:
    """Envía por Telegram o, sin credenciales / en simulación, imprime."""

    def __init__(self, tg: Telegram | None):
        self.tg = tg
        self.enviados: list[str] = []

    def alerta(self, texto: str, foto_url: str | None, url: str) -> None:
        self.enviados.append(texto)
        if self.tg:
            self.tg.alerta(texto, foto_url, url)
        else:
            print("\n" + "=" * 60 + "\n" + texto + "\n" + url)

    def mensaje(self, texto: str) -> None:
        self.enviados.append(texto)
        if self.tg:
            self.tg.mensaje(texto)
        else:
            print("\n[MENSAJE] " + texto)


def ejecutar(cfg: dict, estado: dict, cliente, avisador: Avisador, *, ahora: float | None = None,
             arranque: bool = False, descargar_rss=tiendas.descargar) -> dict:
    ahora = ahora or time.time()
    mercado = Mercado(estado.setdefault("precios", {}))
    liquidez = Liquidez(estado.setdefault("liquidez", {}))
    vistos: dict[str, float] = estado.setdefault("vistos", {})
    hoy = dt.datetime.fromtimestamp(ahora, MADRID).date().isoformat()
    dia = estado.get("dia") or {}
    if dia.get("fecha") != hoy:
        dia = {"fecha": hoy, "revisados": 0, "alertas": 0, "descartes": {}, "cerca": [],
               "resumen_enviado": False}
    estado["dia"] = dia
    limite_nuevo = ahora - cfg["max_horas_anuncio"] * 3600

    def descarte(motivo: str) -> None:
        dia["descartes"][motivo] = dia["descartes"].get(motivo, 0) + 1

    if arranque or toca_wallapop(estado, ahora):
        try:
            _revisar_wallapop(cfg, estado, cliente, avisador, mercado, liquidez, vistos, dia, ahora,
                              arranque, limite_nuevo, descarte)
            estado.pop("bloqueo", None)
        except Bloqueado as e:
            # Wallapop no quiere atendernos: no se insiste, pero las tiendas se revisan igual.
            b = estado.get("bloqueo") or {"desde": ahora, "seguidos": 0, "avisado": False}
            estado["bloqueo"] = b | {"seguidos": b["seguidos"] + 1, "ultimo": ahora, "motivo": str(e)}
            print(f"Wallapop ha frenado las peticiones: {e}", file=sys.stderr)

    if not arranque and cfg.get("tiendas", {}).get("activo"):
        _revisar_tiendas(cfg, mercado, liquidez, vistos, avisador, ahora, descarte, descargar_rss, dia)

    mercado.purgar(ahora)
    estado["precios"] = mercado.datos
    corte = ahora - 4 * 86400
    estado["vistos"] = {k: v for k, v in vistos.items() if v >= corte}

    bloqueo = estado.get("bloqueo")
    if bloqueo and bloqueo["seguidos"] >= BLOQUEOS_PARA_AVISAR and not bloqueo["avisado"]:
        avisador.mensaje(
            "⚠️ Wallapop no deja entrar al radar desde los servidores de GitHub. Lo intento solo dos veces al día y no te "
            "vuelvo a avisar por esto. Las ofertas de tiendas siguen funcionando.")
        bloqueo["avisado"] = True

    hora = dt.datetime.fromtimestamp(ahora, MADRID).hour
    if not arranque and not bloqueo and hora >= cfg["hora_resumen"] and not dia.get("resumen_enviado"):
        avisador.mensaje(texto_resumen(dia, sorted(dia["cerca"], key=lambda c: -c["margen"])))
        dia["resumen_enviado"] = True
    return estado


def toca_wallapop(estado: dict, ahora: float) -> bool:
    """Tras varios rechazos seguidos se pregunta a Wallapop como mucho cada doce horas."""
    b = estado.get("bloqueo")
    return not b or b["seguidos"] < BLOQUEOS_PARA_AVISAR or ahora - b["ultimo"] >= HORAS_ENTRE_INTENTOS * 3600


def _revisar_wallapop(cfg, estado, cliente, avisador, mercado, liquidez, vistos, dia, ahora,
                      arranque, limite_nuevo, descarte) -> None:
    """Anuncios nuevos de Wallapop. Lanza Bloqueado en cuanto Wallapop rechaza una petición."""
    en_esta_pasada: set[str] = set()
    tareas = []
    for b in cfg["busquedas"]:
        if arranque:
            subcat = [x for bb in cfg["busquedas"] if bb["categoria"] == b["categoria"] for x in bb["subcategorias"]]
            if b is next(bb for bb in cfg["busquedas"] if bb["categoria"] == b["categoria"]):
                tareas += [(b | {"keywords": kw, "subcategorias": subcat}, 3)
                           for kw in cfg.get("arranque", {}).get(b["categoria"], [])]
        else:
            tareas.append((b, b["paginas"]))

    for b, paginas in tareas:
        items = cliente.buscar(
            b["keywords"], min_precio=b["min"], max_precio=2500, paginas=paginas,
            hasta_ts=None if arranque else limite_nuevo,
        )
        for item in items:
            iid = item["id"]
            if iid in en_esta_pasada:
                continue
            en_esta_pasada.add(iid)
            hoja = (item.get("taxonomy") or [{}])[-1].get("id")
            if hoja not in b["subcategorias"]:
                continue
            modelo = identificar(item.get("title", ""), item.get("description", ""), b["categoria"])
            es_nuevo = (not arranque and iid not in vistos
                        and item.get("created_at", 0) / 1000 >= limite_nuevo)
            vistos[iid] = ahora
            if es_nuevo and not arranque:
                dia["revisados"] += 1
            if modelo is None:
                if es_nuevo:
                    descarte("modelo_desconocido")
                continue
            motivo = motivo_descarte(item, max_precio=10**6)
            if motivo:
                if es_nuevo:
                    descarte(motivo)
                continue
            precio = float(item["price"]["amount"])

            if es_nuevo and not arranque:
                if precio > cfg["max_precio_compra"]:
                    descarte("caro")
                elif (m := motivo_entrega(item)):
                    descarte(m)  # sigue contando para el precio de mercado
                else:
                    _evaluar(item, modelo, precio, cfg, mercado, dia, avisador, ahora, descarte, cliente,
                             liquidez)
            mercado.observar(modelo, iid, precio, ahora)
            liquidez.seguir(iid, modelo.base, item.get("created_at", ahora * 1000) / 1000, ahora)

    if not arranque and hasattr(cliente, "detalle"):
        # Revisar unos pocos anuncios seguidos: ¿siguen a la venta?
        for iid in liquidez.pendientes(ahora, cfg.get("revisiones_por_pasada", 8)):
            try:
                ficha = cliente.detalle(iid)
            except Bloqueado:
                raise
            except Exception:
                continue
            liquidez.resultado(iid, ficha is not None, ahora)


def _revisar_tiendas(cfg, mercado, liquidez, vistos, avisador, ahora, descarte, descargar_rss,
                     dia) -> None:
    """Ofertas nuevas de Chollómetro que dejan margen revendiendo en Wallapop."""
    ct = cfg["tiendas"]
    lista, leidas = [], 0
    for url in tiendas.LISTADOS:
        try:
            xml = descargar_rss(url)
            lista += tiendas.ofertas(xml)
            leidas += xml.count(b"<item>")
        except Exception as e:  # un fallo de Chollómetro no debe tumbar el radar de Wallapop
            print(f"Chollómetro no disponible: {e}", file=sys.stderr)
    print(f"Tiendas: {leidas} ofertas leídas, {len(lista)} de nuestros productos")
    for o in lista:
        if o["id"] in vistos:
            continue
        vistos[o["id"]] = ahora
        if o["ts"] and ahora - o["ts"] > cfg["max_horas_anuncio"] * 3600:
            continue
        if o["precio"] > ct["max_precio"]:
            descarte("tienda_caro")
            continue
        med = mercado.mediana(o["modelo"], cfg["muestras_minimas"])
        if med is None:
            descarte("tienda_sin_datos_mercado")
            continue
        _, mediana, muestras = med
        reventa = mediana * cfg["factor_reventa"]
        margen = reventa - o["precio"] - ct["coste_fijo"]
        if margen < ct["margen_minimo"]:
            descarte("tienda_sin_margen")
            continue
        vel = liquidez.velocidad(o["modelo"].base, ahora)
        mmin = cfg.get("liquidez_muestras_min", 8)
        if vel.muestras >= mmin and vel.pct_14 < cfg.get("liquidez_min_14d", 0.5):
            descarte("tienda_se_vende_lento")
            continue
        avisador.alerta(tiendas.texto_oferta(o, mediana, muestras, reventa, margen, vel, mmin),
                        o["foto"], o["url"])
        dia["alertas"] += 1


def _evaluar(item, modelo, precio, cfg, mercado, dia, avisador, ahora, descarte, cliente=None,
             liquidez=None) -> None:
    med = mercado.mediana(modelo, cfg["muestras_minimas"], excluir=item["id"])
    if med is None:
        descarte("sin_datos_mercado")
        return
    clave, mediana, muestras = med
    if precio < mediana * cfg["precio_sospechoso"]:
        descarte("precio_sospechoso")
        return
    bat = bateria(item.get("title", ""), item.get("description", ""))
    cfg_cat = cfg | {"margen_minimo": cfg["margen_minimo"][modelo.categoria]}
    v = valorar(precio, mediana, muestras, clave, cfg_cat, ajuste_bateria(modelo.categoria, bat))
    if v.tipo == "nada":
        descarte("sin_margen")
        if v.margen > 0:
            dia["cerca"].append({"nombre": modelo.nombre, "precio": precio, "margen": round(v.margen),
                                 "url": url_anuncio(item)})
            dia["cerca"] = sorted(dia["cerca"], key=lambda c: -c["margen"])[:5]
        return
    vel = liquidez.velocidad(modelo.base, ahora) if liquidez else None
    if vel and vel.muestras >= cfg.get("liquidez_muestras_min", 8) and vel.pct_14 < cfg.get("liquidez_min_14d", 0.5):
        descarte("se_vende_lento")
        return
    ficha = None
    if cliente is not None and hasattr(cliente, "detalle"):
        ficha = cliente.detalle(item["id"])
        if ficha is None:
            descarte("ya_no_existe")  # vendido o borrado antes de avisar
            return
    avisador.alerta(texto_alerta(item, modelo, v, bat, ahora, ficha, vel, cfg.get("liquidez_muestras_min", 8)), foto(item), url_anuncio(item))
    dia["alertas"] += 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--arranque", action="store_true")
    ap.add_argument("--simular", action="store_true")
    ap.add_argument("--estado", default=str(RAIZ / "estado" / "estado.json"))
    args = ap.parse_args(argv)

    cfg = json.loads((RAIZ / "config.json").read_text())
    ruta = Path(args.estado)
    estado = cargar_estado(ruta)
    semilla = RAIZ / "semilla" / "precios.json"
    if not estado.get("precios") and semilla.exists():
        # Primera ejecución en remoto: parte de los precios aprendidos en local.
        estado["precios"] = json.loads(semilla.read_text())
        print(f"Precios iniciales cargados de la semilla: {len(estado['precios'])} modelos")
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    tg = Telegram(token, chat) if token and chat and not args.simular else None
    avisador = Avisador(tg)
    cliente = Cliente(pausa=cfg["pausa_segundos"])
    inicio = time.time()
    try:
        ejecutar(cfg, estado, cliente, avisador, arranque=args.arranque)
    finally:
        guardar_estado(ruta, estado)
    dia = estado.get("dia", {})
    print(f"Pasada en {time.time() - inicio:.0f}s · {cliente.peticiones} peticiones · "
          f"hoy: {dia.get('revisados', 0)} revisados, {dia.get('alertas', 0)} alertas · "
          f"modelos con precio: {len(estado.get('precios', {}))} · "
          f"anuncios en seguimiento: {len(estado.get('liquidez', {}).get('seguimiento', {}))} · "
          f"modelos con velocidad: {len(estado.get('liquidez', {}).get('cerrados', {}))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
