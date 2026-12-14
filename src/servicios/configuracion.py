"""Configuración por variables de entorno."""

import os
from pathlib import Path

from platformdirs import user_data_dir


def ruta_base() -> Path:
    """SERVICIOS_DB, o la carpeta de datos del usuario (fuera del repo)."""
    if ruta := os.environ.get("SERVICIOS_DB"):
        return Path(ruta)
    return Path(user_data_dir("analizador-servicios", appauthor=False)) / "servicios.db"


def ruta_demo() -> Path:
    """La base del modo demo: al lado de la real, con otro nombre, para no pisarla nunca."""
    base = ruta_base()
    return base.with_name("demo.db" if base.name.casefold() != "demo.db" else "demo-inventada.db")


def nivel_subsidio() -> str | None:
    """Nivel de subsidio a la energía que el usuario sabe que le corresponde (N1, N2 o N3)."""
    return os.environ.get("SERVICIOS_NIVEL_SUBSIDIO") or None
