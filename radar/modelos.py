"""Reconoce el modelo exacto de un anuncio a partir del título y la descripción.

Devuelve una "clave" de modelo (p. ej. ``iphone-15-pro|256``) que sirve para
agrupar anuncios comparables y calcular el precio de mercado. Si no se puede
identificar el modelo con seguridad, devuelve ``None`` y el anuncio se ignora:
mejor perder un chollo que mandar una alerta con un precio de mercado falso.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "")
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.lower().replace("”", '"').replace("″", '"').replace("''", '"')
    return re.sub(r"\s+", " ", texto)


@dataclass
class Modelo:
    categoria: str              # iphone | dron | ipad | mac
    base: str                   # clave sin capacidad/RAM, p. ej. "iphone-15-pro"
    nombre: str                 # nombre legible
    almacenamiento: int | None = None   # GB
    ram: int | None = None              # GB (solo Mac)
    extras: list[str] = field(default_factory=list)

    @property
    def clave(self) -> str:
        partes = [self.base]
        if self.ram:
            partes.append(f"ram{self.ram}")
        if self.almacenamiento:
            partes.append(str(self.almacenamiento))
        return "|".join(partes)

    def claves_respaldo(self) -> list[str]:
        """Claves de la más precisa a la más genérica, para buscar comparables."""
        claves = [self.clave]
        if self.ram and self.almacenamiento:
            claves.append(f"{self.base}|ram{self.ram}")
        if self.base not in claves:
            claves.append(self.base)
        return claves


# ---------------------------------------------------------------- capacidades
_ALMAC_VALIDOS = {64, 128, 256, 512, 1024, 2048}
_RAM_VALIDOS = {8, 16, 18, 24, 32, 36, 48, 64}


def _almacenamiento(t: str) -> int | None:
    m = re.search(r"\b([12])\s*tb\b", t)
    if m:
        return int(m.group(1)) * 1024
    for m in re.finditer(r"\b(\d{2,4})\s*(?:gb|g|gigas?)\b", t):
        v = int(m.group(1))
        if v in _ALMAC_VALIDOS:
            return v
    return None


def _ram(t: str) -> int | None:
    m = re.search(r"\b(\d{1,2})\s*gb?\s*(?:de\s*)?(?:ram|memoria unificada|unified)", t)
    if not m:
        m = re.search(r"\bram\s*(?:de\s*)?(\d{1,2})\s*gb?\b", t)
    if not m:
        # Formato típico "16GB/512GB" o "16/512"
        m = re.search(r"\b(\d{1,2})\s*(?:gb)?\s*/\s*(?:\d{3,4}\s*gb|[12]\s*tb)", t)
    if not m:
        # En un Mac, "16GB" a secas es RAM: el disco nunca baja de 256 GB.
        m = re.search(r"\b(\d{1,2})\s*gb\b", t)
    if m and int(m.group(1)) in _RAM_VALIDOS:
        return int(m.group(1))
    return None


def _almacenamiento_mac(t: str) -> int | None:
    m = re.search(r"\b([12])\s*tb\b", t)
    if m:
        return int(m.group(1)) * 1024
    for m in re.finditer(r"\b(\d{3,4})\s*(?:gb|g)?\s*(?:ssd|de disco|almacenamiento)?\b", t):
        v = int(m.group(1))
        if v in {256, 512, 1024, 2048}:
            return v
    return None


# ---------------------------------------------------------------- iPhone
_IPHONE = re.compile(
    r"iphone\s*(1[1-9])\s*(pro\s*max|pro|plus|mini|e)?\b|iphone\s*(air)\b|iphone\s*(16e|17e)\b"
)


def _iphone(t: str) -> Modelo | None:
    m = _IPHONE.search(t)
    if not m:
        return None
    if m.group(3):
        gen, var = "air", ""
    elif m.group(4):
        gen, var = m.group(4), ""
    else:
        gen = m.group(1)
        var = re.sub(r"\s+", "-", (m.group(2) or "").strip())
        if var == "e":
            gen, var = gen + "e", ""
    base = f"iphone-{gen}" + (f"-{var}" if var else "")
    nombre = "iPhone " + gen.upper().replace("AIR", "Air").replace("E", "e") + (
        " " + var.replace("-", " ").title() if var else ""
    )
    alm = _almacenamiento(t)
    return Modelo("iphone", base, nombre + (f" {alm}GB" if alm else ""), alm)


# ---------------------------------------------------------------- Drones DJI
_DRONES = [
    (r"mini\s*5\s*pro", "dji-mini-5-pro", "DJI Mini 5 Pro"),
    (r"mini\s*4\s*pro", "dji-mini-4-pro", "DJI Mini 4 Pro"),
    (r"mini\s*4\s*k\b", "dji-mini-4k", "DJI Mini 4K"),
    (r"mini\s*3\s*pro", "dji-mini-3-pro", "DJI Mini 3 Pro"),
    (r"mini\s*3\b", "dji-mini-3", "DJI Mini 3"),
    (r"mini\s*2\s*se", "dji-mini-2-se", "DJI Mini 2 SE"),
    (r"mini\s*2\b", "dji-mini-2", "DJI Mini 2"),
    (r"air\s*3\s*s", "dji-air-3s", "DJI Air 3S"),
    (r"air\s*3\b", "dji-air-3", "DJI Air 3"),
    (r"air\s*2\s*s", "dji-air-2s", "DJI Air 2S"),
    (r"mavic\s*3\s*pro", "dji-mavic-3-pro", "DJI Mavic 3 Pro"),
    (r"mavic\s*3\s*classic", "dji-mavic-3-classic", "DJI Mavic 3 Classic"),
    (r"avata\s*2", "dji-avata-2", "DJI Avata 2"),
    (r"\bavata\b", "dji-avata", "DJI Avata"),
    (r"\bflip\b", "dji-flip", "DJI Flip"),
    (r"\bfpv\b", "dji-fpv", "DJI FPV"),
    (r"\bneo\s*2\b", "dji-neo-2", "DJI Neo 2"),
    (r"\bneo\b", "dji-neo", "DJI Neo"),
]


def _dron(t: str) -> Modelo | None:
    if "dji" not in t and "mavic" not in t and "avata" not in t:
        return None
    for patron, base, nombre in _DRONES:
        if re.search(patron, t):
            extras = []
            if re.search(r"fly\s*more|combo", t):
                extras.append("combo")
            if re.search(r"\brc\s*2\b|\brc2\b|dji rc\b(?!\s*-?n)|rc pro|con pantalla", t):
                extras.append("rc")
            sufijo = "-combo" if "combo" in extras else ""
            return Modelo("dron", base + sufijo, nombre + (" Fly More" if sufijo else ""), None, None, extras)
    return None


# ---------------------------------------------------------------- iPad
def _ipad(t: str) -> Modelo | None:
    if "ipad" not in t:
        return None
    m = re.search(r"ipad\s*(pro|air|mini)?", t)
    linea = (m.group(1) if m else None) or "base"
    chip = re.search(r"\b(m[1-9]|a1[4-8](?:\s*pro)?)\b", t)
    gen = re.search(r"(\d{1,2})\s*\.?\s*(?:a|ª|º)?\s*(?:gen|generacion)", t)
    tam = re.search(r"\b(11|12[.,]9|13|10[.,]9|8[.,]3)\s*(?:\"|pulgadas|pulg|inch|\b)", t)
    if linea == "base" and chip and chip.group(1).startswith("a16"):
        ident = "a16"
    elif linea == "base":
        if not gen:
            g2 = re.search(r"ipad\s*(9|10|11)\b(?![.,]\d)", t)
            gen = g2
        if not gen:
            return None
        ident = f"gen{gen.group(1)}"
    elif chip:
        ident = re.sub(r"\s+", "", chip.group(1))
    else:
        if not gen:
            gen = re.search(r"ipad\s*(?:air|mini)\s*(\d)\b(?![.,]\d)", t)
        if not gen:
            return None
        ident = f"gen{gen.group(1)}"
        # Mismo aparato, distinto nombre: el iPad Air 5 es el Air M1.
        ident = {("air", "gen5"): "m1"}.get((linea, ident), ident)
    base = f"ipad-{linea}-{ident}"
    nombre = f"iPad {linea.title() if linea != 'base' else ''} {ident.upper()}".replace("  ", " ")
    if linea in ("pro", "air") and tam:
        tm = tam.group(1).replace(",", ".")
        base += f"-{tm}"
        nombre += f' {tm}"'
    alm = _almacenamiento(t)
    extras = []
    if re.search(r"cellular|5g|4g|lte|sim\b", t):
        extras.append("cellular")
    return Modelo("ipad", base, nombre + (f" {alm}GB" if alm else ""), alm, None, extras)


# ---------------------------------------------------------------- Mac
def _mac(t: str) -> Modelo | None:
    if "macbook" in t:
        linea = "macbook-pro" if re.search(r"macbook\s*pro", t) else "macbook-air"
    elif re.search(r"mac\s*mini", t):
        linea = "mac-mini"
    elif re.search(r"mac\s*studio", t):
        linea = "mac-studio"
    else:
        return None
    chip = re.search(r"\bm\s?([1-9])\s*(pro|max|ultra)?\b", t)
    if not chip:
        return None  # Intel o sin especificar: fuera
    ident = f"m{chip.group(1)}" + (f"-{chip.group(2)}" if chip.group(2) else "")
    base = f"{linea}-{ident}"
    nombre = linea.replace("-", " ").title().replace("Macbook", "MacBook") + " " + ident.upper().replace("-", " ")
    if linea.startswith("macbook"):
        tam = (re.search(r"\b(13|14|15|16)(?:[.,]\d)?\s*(?:\"|pulgadas|pulg|inch)", t)
               or re.search(r"\b(13|14|15|16)[.,]\d\b", t)
               or re.search(r"macbook\s*(?:air|pro)\s*(13|14|15|16)\b(?!\s*gb)", t))
        if tam:
            base += f"-{tam.group(1)}"
            nombre += f' {tam.group(1)}"'
    ram = _ram(t)
    alm = _almacenamiento_mac(t)
    detalles = " ".join(x for x in [f"{ram}GB RAM" if ram else "", f"{alm}GB" if alm else ""] if x)
    return Modelo("mac", base, (nombre + " " + detalles).strip(), alm, ram)


def identificar(titulo: str, descripcion: str = "", categoria: str | None = None) -> Modelo | None:
    """Identifica el modelo. El título manda; la descripción solo completa capacidades."""
    t = normalizar(titulo)
    completo = normalizar(f"{titulo} . {descripcion[:600]}")
    detectores = {"iphone": _iphone, "dron": _dron, "ipad": _ipad, "mac": _mac}
    orden = [categoria] if categoria else list(detectores)
    for cat in orden:
        mod = detectores[cat](t)
        mod2 = detectores[cat](completo)
        if mod is None:
            # iPad y Mac: a veces el chip o la generación solo vienen en la descripción.
            if cat in ("ipad", "mac") and mod2 is not None:
                return mod2
            continue
        if mod2 and mod2.base != mod.base and mod2.base.startswith(mod.base) and cat in ("ipad", "mac"):
            mod.base = mod2.base  # la descripción añade pulgadas
            mod.nombre = mod2.nombre
        # Completar capacidad/RAM con la descripción si el título no la trae.
        if mod2 and mod2.base.split("-combo")[0] == mod.base.split("-combo")[0]:
            if mod.almacenamiento is None and mod2.almacenamiento:
                mod.almacenamiento = mod2.almacenamiento
                mod.nombre += f" {mod2.almacenamiento}GB"
            if mod.ram is None and mod2.ram:
                mod.ram = mod2.ram
            for e in mod2.extras:
                if e not in mod.extras:
                    mod.extras.append(e)
            if "combo" in mod2.extras and not mod.base.endswith("-combo") and cat == "dron":
                mod.base += "-combo"
                mod.nombre += " Fly More"
        return mod
    return None


def bateria(titulo: str, descripcion: str) -> int | None:
    """Salud de batería en % si el anuncio la menciona."""
    t = normalizar(f"{titulo} {descripcion}")
    for patron in (
        r"bat(?:eria|tery)[^0-9%]{0,25}(\d{2,3})\s*%",
        r"(\d{2,3})\s*%\s*(?:de\s*)?(?:salud\s*(?:de\s*)?)?(?:la\s*)?bat",
        r"salud[^0-9%]{0,15}(\d{2,3})\s*%",
    ):
        m = re.search(patron, t)
        if m and 50 <= int(m.group(1)) <= 100:
            return int(m.group(1))
    return None
