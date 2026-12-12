"""Interfaz común de los lectores: uno por proveedor o formato."""

import io
from dataclasses import dataclass, field
from typing import Protocol

from servicios.fuentes.archivo import Documento
from servicios.modelo import Factura, Pago


@dataclass(frozen=True)
class Duda:
    campo: str
    motivo: str


@dataclass
class ResultadoLectura:
    facturas: list[Factura] = field(default_factory=list)
    pagos: list[Pago] = field(default_factory=list)
    dudas: list[Duda] = field(default_factory=list)


class Lector(Protocol):
    nombre: str

    def reconoce(self, doc: Documento) -> bool: ...

    def leer(self, doc: Documento) -> ResultadoLectura: ...


def texto_pdf(doc: Documento) -> str:
    """El texto de todas las páginas de un PDF."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(doc.contenido)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)
