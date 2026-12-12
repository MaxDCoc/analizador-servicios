"""Lectura de montos escritos como en las facturas argentinas. Ante un formato dudoso, falla."""

import re
from decimal import Decimal

_MILES = re.compile(r"\d{1,3}(\.\d{3})+")


def _limpiar(texto: str) -> str:
    if not isinstance(texto, str):
        raise ValueError(f"El monto tiene que ser texto, no {type(texto).__name__}: {texto!r}")
    limpio = texto.replace("$", "").replace(" ", "").strip()
    if not re.fullmatch(r"-?[\d.,]*\d[\d.,]*", limpio):
        raise ValueError(f"No es un monto: {texto!r}")
    return limpio


def _a_decimal(signo: str, entero: str, decimales: str, texto: str) -> Decimal:
    if "." in entero:
        if not _MILES.fullmatch(entero):
            raise ValueError(f"Separadores de miles mal puestos: {texto!r}")
        entero = entero.replace(".", "")
    return Decimal(f"{signo}{entero}.{decimales}" if decimales else f"{signo}{entero}")


def parsear_monto(texto: str) -> Decimal:
    """Convierte "1.234,56", "$ 1.234" o "12345.67" en Decimal.

    Con coma: la coma es el decimal y los puntos, si hay, separan miles de a tres.
    Sin coma: "1.234" o "1.234.567" son miles; un solo punto en otra posición es decimal.
    Cualquier otra combinación ("1,234.56", "1.234.5", "1e5") es un error.
    """
    limpio = _limpiar(texto)
    signo, cuerpo = ("-", limpio[1:]) if limpio.startswith("-") else ("", limpio)
    if "," in cuerpo:
        entero, _, decimales = cuerpo.partition(",")
        if not entero or not decimales.isdigit():
            raise ValueError(f"No es un monto: {texto!r}")
        return _a_decimal(signo, entero, decimales, texto)
    if "." not in cuerpo or _MILES.fullmatch(cuerpo):
        return _a_decimal(signo, cuerpo, "", texto)
    entero, _, decimales = cuerpo.partition(".")
    if not entero.isdigit() or not decimales.isdigit():
        raise ValueError(f"No es un monto: {texto!r}")
    return Decimal(f"{signo}{entero}.{decimales}")


def parsear_cantidad(texto: str) -> Decimal:
    """Como parsear_monto, pero "12.345" es ambiguo en una cantidad (¿12345 o 12,345 m³?) y falla."""
    limpio = _limpiar(texto)
    if "," not in limpio and re.fullmatch(r"-?\d{1,3}\.\d{3}", limpio):
        raise ValueError(f"Cantidad ambigua: {texto!r}. Escribila sin separador de miles o con coma decimal.")
    return parsear_monto(texto)
