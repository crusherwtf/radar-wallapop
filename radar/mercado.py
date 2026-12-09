"""Precio de mercado, margen y oferta recomendada.

El precio de mercado NO se inventa: es la mediana (recortando extremos) de los
precios pedidos por particulares para ese mismo modelo, observados en Wallapop.
Como lo que se pide suele ser algo más de lo que se cobra, el valor de reventa
se calcula aplicando un descuento (``factor_reventa``) a esa mediana.
"""
from __future__ import annotations

import statistics
import time
from dataclasses import dataclass

from .modelos import Modelo


def redondear5(x: float) -> int:
    return int(5 * round(x / 5))


@dataclass
class Valoracion:
    clave_usada: str
    mediana: float
    muestras: int
    reventa: float
    costes: float
    precio_objetivo: float      # máximo a pagar para ganar el margen mínimo
    margen: float               # margen si se compra al precio pedido
    tipo: str                   # chollo | negociar | nada
    oferta_inicial: int
    oferta_maxima: int


class Mercado:
    """Guarda observaciones de precios por clave de modelo."""

    def __init__(self, datos: dict | None = None, max_obs: int = 200, dias: int = 45):
        self.datos: dict[str, dict[str, list]] = datos or {}
        self.max_obs = max_obs
        self.dias = dias

    def observar(self, modelo: Modelo, item_id: str, precio: float, ts: float | None = None) -> None:
        ts = ts or time.time()
        for clave in modelo.claves_respaldo():
            obs = self.datos.setdefault(clave, {})
            obs[item_id] = [precio, ts]
            if len(obs) > self.max_obs:
                for k, _ in sorted(obs.items(), key=lambda kv: kv[1][1])[: len(obs) - self.max_obs]:
                    del obs[k]

    def purgar(self, ahora: float | None = None) -> None:
        limite = (ahora or time.time()) - self.dias * 86400
        for clave in list(self.datos):
            self.datos[clave] = {k: v for k, v in self.datos[clave].items() if v[1] >= limite}
            if not self.datos[clave]:
                del self.datos[clave]

    def mediana(self, modelo: Modelo, minimo: int, excluir: str | None = None) -> tuple[str, float, int] | None:
        for clave in modelo.claves_respaldo():
            precios = sorted(p for k, (p, _) in self.datos.get(clave, {}).items() if k != excluir)
            if len(precios) < minimo:
                continue
            corte = int(len(precios) * 0.15)
            recortados = precios[corte: len(precios) - corte] or precios
            return clave, statistics.median(recortados), len(precios)
        return None


def valorar(precio: float, mediana: float, muestras: int, clave: str, cfg: dict,
            ajuste_valor: float = 0.0) -> Valoracion:
    reventa = mediana * cfg["factor_reventa"] + ajuste_valor
    costes = cfg["coste_fijo"] + precio * cfg["coste_pct"]
    objetivo = reventa - cfg["margen_minimo"] - cfg["coste_fijo"]
    objetivo = objetivo / (1 + cfg["coste_pct"])
    margen = reventa - precio - costes
    if precio <= objetivo:
        tipo = "chollo"
        oferta_ini = redondear5(precio * 0.93)
        oferta_max = redondear5(precio)
    elif precio <= objetivo * (1 + cfg["margen_negociacion"]):
        tipo = "negociar"
        oferta_ini = redondear5(objetivo * 0.92)
        oferta_max = redondear5(objetivo)
    else:
        tipo = "nada"
        oferta_ini = oferta_max = redondear5(objetivo)
    return Valoracion(clave, mediana, muestras, reventa, costes, objetivo, margen, tipo, oferta_ini, oferta_max)
