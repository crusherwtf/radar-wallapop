"""Reglas de descarte: lo que nunca debe llegar como alerta."""
from __future__ import annotations

import re

from .modelos import normalizar

# Palabras que indican averías, bloqueos, piezas, estafas o que no es el producto.
# Ojo: deben ser frases concretas. "funda", "piezas originales", "sin iCloud" o
# "nunca fue a reparar" aparecen en anuncios BUENOS (lo detectó la evaluación del 9-dic-2026).
PALABRAS_PROHIBIDAS = [
    r"(?<!sin )(?<!no esta )bloquead", r"bloqueo de activacion", r"icloud (?:activ|vinculad|puesto)",
    r"(?<!sin )con (?:la )?cuenta (?:de )?(?:icloud|apple)", r"cuenta vinculada",
    r"blacklist", r"lista negra",
    r"(?:para|por|a|como|de) piezas", r"despiece",
    r"\broto\b", r"\brota\b", r"rotura", r"(?<!se )no (?:se )?enciende", r"no funciona", r"averiad",
    r"no carga\b", r"para reparar", r"necesita (?:reparacion|reparar|cambio)", r"hay que (?:reparar|cambiar)",
    r"tiene que cambiar", r"cambiar la pantalla para",
    r"sin face ?id", r"face ?id no", r"no tiene face ?id",
    r"replica", r"\bclon\b", r"imitacion", r"\bfake\b",
    r"solo caja", r"caja vacia",
    r"\bcompro\b", r"\bbusco\b", r"\bcambio por\b", r"\bse cambia\b", r"\balquil",
    r"\bmdm\b", r"perfil de empresa",
    r"pantalla (?:rota|rajada|con rayas|con manchas|con lineas)", r"\bmanchas en (?:la )?pantalla",
    r"solo (?:el )?mando", r"solo (?:la |las )?baterias?\b", r"sin mando",
    r"pantalla no original", r"bateria no original", r"pieza desconocida",
]
_PROHIBIDAS = re.compile("|".join(PALABRAS_PROHIBIDAS))

# Anuncios de accesorios: el título EMPIEZA por el accesorio.
_ACCESORIO_TITULO = re.compile(
    r"^\W*(?:solo |pack (?:de )?)?(?:funda|carcasa|protector|cargador|caja|mando|baterias?|helices|"
    r"soporte|correa|cable|teclado|raton|lapiz|pencil|filtros?|bolsa|maleta|hub|accesorios?)\b"
)

# Señales de tienda/profesional aunque no tenga perfil "top".
SENALES_TIENDA = re.compile(
    r"\btienda\b|\bgarantia de (?:12|6|18|24) meses\b|\b(?:1|2) anos? de garantia\b|\bfactura con iva\b|"
    r"\breacondicionad|\bseminuevo profesional\b|\bwhatsapp\b|\bvisita nuestr"
)


def en_mallorca(item: dict) -> bool:
    """Códigos postales 07000–07699 = Mallorca (07700+ son Menorca, Ibiza y Formentera)."""
    cp = str((item.get("location") or {}).get("postal_code") or "")
    return len(cp) == 5 and cp.isdigit() and 7000 <= int(cp) <= 7699


def motivo_entrega(item: dict) -> str | None:
    """El usuario está en Mallorca: vale cualquier anuncio con envío, o en mano dentro de la isla."""
    if (item.get("shipping") or {}).get("user_allows_shipping"):
        return None
    return None if en_mallorca(item) else "en_mano_fuera_de_mallorca"


def motivo_descarte(item: dict, *, max_precio: float) -> str | None:
    """Devuelve el motivo por el que el anuncio NO interesa, o None si pasa."""
    precio = item["price"]["amount"]
    if precio > max_precio:
        return "caro"
    if item.get("reserved", {}).get("flag"):
        return "reservado"
    if item.get("is_top_profile", {}).get("flag"):
        return "profesional"
    if item.get("is_refurbished", {}).get("flag") or item.get("has_warranty", {}).get("flag"):
        return "profesional"
    if _ACCESORIO_TITULO.search(normalizar(item.get("title", ""))):
        return "accesorio"
    texto = normalizar(f"{item.get('title', '')} . {item.get('description', '')}")
    if _PROHIBIDAS.search(texto):
        return "palabra_prohibida"
    if SENALES_TIENDA.search(texto):
        return "profesional"
    return None
