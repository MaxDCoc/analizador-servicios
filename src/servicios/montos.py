"""Lectura de montos escritos como en las facturas argentinas."""

import re
from decimal import Decimal, InvalidOperation


def parsear_monto(texto: str) -> Decimal:
    """Convierte "1.234,56", "$ 1.234" o "12345.67" en Decimal.

    Con coma: los puntos son de miles y la coma es el decimal.
    Sin coma: un único punto seguido de 1 o 2 dígitos es decimal; si no, los puntos son de miles.
    """
    limpio = texto.replace("$", "").replace(" ", "").strip()
    if "," in limpio:
        limpio = limpio.replace(".", "").replace(",", ".")
    elif limpio.count(".") == 1 and re.fullmatch(r"-?\d+\.\d{1,2}", limpio):
        pass
    else:
        limpio = limpio.replace(".", "")
    try:
        return Decimal(limpio)
    except InvalidOperation:
        raise ValueError(f"No es un monto: {texto!r}") from None
