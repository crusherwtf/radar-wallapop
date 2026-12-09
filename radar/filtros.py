"""Reglas de descarte: lo que nunca debe llegar como alerta."""
from __future__ import annotations

import re

from .modelos import normalizar

# Palabras que indican averías, bloqueos, piezas, estafas o que no es el producto.
PALABRAS_PROHIBIDAS = [
    r"icloud", r"bloquead", r"blacklist", r"lista negra", r"\bpiezas?\b", r"despiece",
    r"\broto\b", r"\brota\b", r"rotura", r"no enciende", r"no funciona", r"averiad",
    r"para reparar", r"reparar", r"sin face ?id", r"face ?id no", r"no tiene face ?id",
    r"replica", r"\bclon\b", r"imitacion", r"\bfake\b", r"\bcopia\b",
    r"solo caja", r"caja vacia", r"\bfunda\b", r"\bcarcasa\b", r"protector", r"cargador$",
    r"\bcompro\b", r"\bbusco\b", r"\bcambio por\b", r"\bse cambia\b", r"\balquil",
    r"cuenta (?:de )?apple", r"cuenta vinculada", r"\bmdm\b", r"perfil de empresa",
    r"pantalla (?:rota|rajada|con rayas|con manchas|con lineas)", r"\bmanchas en pantalla",
    r"solo (?:el )?mando", r"solo (?:la )?bateria", r"solo dron", r"sin mando", r"\bhelices\b$",
    r"pantalla no original", r"bateria no original", r"pieza desconocida",
]
_PROHIBIDAS = re.compile("|".join(PALABRAS_PROHIBIDAS))

# Señales de tienda/profesional aunque no tenga perfil "top".
SENALES_TIENDA = re.compile(
    r"\btienda\b|\bgarantia de (?:12|6|18|24) meses\b|\b(?:1|2) anos? de garantia\b|\bfactura con iva\b|"
    r"\breacondicionad|\bseminuevo profesional\b|\bwhatsapp\b|\bvisita nuestr"
)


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
    texto = normalizar(f"{item.get('title', '')} . {item.get('description', '')}")
    if _PROHIBIDAS.search(texto):
        return "palabra_prohibida"
    if SENALES_TIENDA.search(texto):
        return "profesional"
    return None
