"""Interfaz común de los lectores: uno por proveedor o formato."""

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
