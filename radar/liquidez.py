"""Velocidad de venta por modelo: cuánto tardan los anuncios en desaparecer.

Se sigue una muestra de anuncios de particulares de cada modelo (también los
antiguos, para tener datos pronto). Cada pasada revisa unos pocos: si la ficha
da 404, el anuncio ha desaparecido (casi siempre vendido; a veces lo borra el
dueño). Con eso se calcula qué % de anuncios desaparece en <=14 días y la
mediana de días hasta desaparecer.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass

DIA = 86400
MAX_POR_MODELO = 30
MAX_TOTAL = 2000
MAX_DIAS = 30          # pasado esto, se da por "no vendido" y se deja de seguir
PLAZO = 14             # días que el usuario está dispuesto a esperar


@dataclass
class Velocidad:
    muestras: int        # anuncios con resultado conocido a 14 días
    pct_14: float        # fracción que desaparece en <=14 días
    mediana_dias: float | None


class Liquidez:
    def __init__(self, datos: dict | None = None):
        datos = datos if datos is not None else {}
        self.datos = datos
        self.seg: dict[str, list] = datos.setdefault("seguimiento", {})   # id -> [clave, creado, visto, prox]
        self.cerrados: dict[str, list] = datos.setdefault("cerrados", {})  # clave -> [[dias, desaparecio]]

    @staticmethod
    def _intervalo(edad_dias: float) -> float:
        return DIA if edad_dias < PLAZO else 3 * DIA

    def seguir(self, item_id: str, clave: str, creado: float, ahora: float) -> None:
        edad = (ahora - creado) / DIA
        if item_id in self.seg:
            s = self.seg[item_id]
            s[2] = ahora                                   # visto vivo en la búsqueda
            s[3] = max(s[3], ahora + self._intervalo(edad))
            return
        if edad > MAX_DIAS or len(self.seg) >= MAX_TOTAL:
            return
        if sum(1 for s in self.seg.values() if s[0] == clave) >= MAX_POR_MODELO:
            return
        self.seg[item_id] = [clave, creado, ahora, ahora + self._intervalo(edad)]

    def pendientes(self, ahora: float, n: int) -> list[str]:
        vencidos = [(s[3], i) for i, s in self.seg.items() if s[3] <= ahora]
        return [i for _, i in sorted(vencidos)[:n]]

    def _cerrar(self, item_id: str, dias: float, desaparecio: bool) -> None:
        clave = self.seg.pop(item_id)[0]
        lista = self.cerrados.setdefault(clave, [])
        lista.append([round(dias, 1), desaparecio])
        del lista[:-80]

    def resultado(self, item_id: str, vivo: bool, ahora: float) -> None:
        if item_id not in self.seg:
            return
        clave, creado, _, _ = self.seg[item_id]
        edad = (ahora - creado) / DIA
        if not vivo:
            self._cerrar(item_id, edad, True)
        elif edad >= MAX_DIAS:
            self._cerrar(item_id, edad, False)
        else:
            self.seg[item_id][2] = ahora
            self.seg[item_id][3] = ahora + self._intervalo(edad)

    def velocidad(self, clave: str, ahora: float) -> Velocidad:
        rapidos = lentos = 0
        dias_vendidos = []
        for dias, desaparecio in self.cerrados.get(clave, []):
            if desaparecio:
                dias_vendidos.append(dias)
            if desaparecio and dias <= PLAZO:
                rapidos += 1
            elif dias > PLAZO:
                lentos += 1
        # Siguen vivos con más de 14 días: no se vendieron a tiempo.
        lentos += sum(1 for s in self.seg.values() if s[0] == clave and (ahora - s[1]) / DIA > PLAZO)
        n = rapidos + lentos
        return Velocidad(n, rapidos / n if n else 0.0,
                         statistics.median(dias_vendidos) if dias_vendidos else None)
