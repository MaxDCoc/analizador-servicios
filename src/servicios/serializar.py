"""Dataclasses del núcleo a JSON, igual para el server MCP y el panel web."""

from dataclasses import fields, is_dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from pathlib import Path


def a_json(valor):
    """Dataclasses, Decimal, fechas y enums a tipos JSON. Los montos salen como texto."""
    if isinstance(valor, Decimal):
        texto = format(valor.normalize(), "f")
        return "0" if texto == "-0" else texto
    if isinstance(valor, Enum):
        return valor.value
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, Path):
        return str(valor)
    if is_dataclass(valor):
        return {f.name: a_json(getattr(valor, f.name)) for f in fields(valor)}
    if isinstance(valor, dict):
        return {str(k): a_json(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple, set)):
        return [a_json(v) for v in valor]
    return valor
