"""Fuente de archivos locales."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

EXTENSIONES = {".pdf", ".json", ".csv", ".xlsx"}


@dataclass(frozen=True)
class Documento:
    ruta: Path
    contenido: bytes

    @property
    def hash(self) -> str:
        return hashlib.sha256(self.contenido).hexdigest()


def documentos_de(ruta: Path) -> list[Documento]:
    """Un archivo, o los documentos soportados de una carpeta (sin subcarpetas), por nombre."""
    ruta = Path(ruta)
    if ruta.is_dir():
        archivos = sorted((p for p in ruta.iterdir()
                           if p.is_file() and p.suffix.lower() in EXTENSIONES),
                          key=lambda p: p.name)
    elif ruta.is_file():
        archivos = [ruta]
    else:
        raise FileNotFoundError(f"No existe: {ruta}")
    return [Documento(p, p.read_bytes()) for p in archivos]
