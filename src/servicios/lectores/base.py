"""Interfaz común de los lectores: uno por proveedor o formato."""

import io
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Protocol

from servicios.fuentes.archivo import Documento
from servicios.modelo import Categoria, Factura, Pago, Servicio


@dataclass(frozen=True)
class Duda:
    campo: str
    motivo: str


@dataclass(frozen=True)
class ResumenTarjeta:
    """Lo que un resumen de tarjeta dice que se debe (diseño de deudas, 5.1). Tasas: 0.83 = 83%."""
    acreedor: str
    cierre: date
    vencimiento: date
    total: Decimal  # en pesos
    minimo: Decimal | None = None
    tna: Decimal | None = None
    tem: Decimal | None = None
    tna_punitoria: Decimal | None = None
    cuotas_a_vencer: tuple[tuple[date, Decimal], ...] = ()
    total_usd: Decimal | None = None


@dataclass
class ResultadoLectura:
    facturas: list[Factura] = field(default_factory=list)
    pagos: list[Pago] = field(default_factory=list)
    dudas: list[Duda] = field(default_factory=list)
    resumenes: list[ResumenTarjeta] = field(default_factory=list)


def porcentaje(texto: str) -> Decimal:
    """"83,05" u "83.05" → 0.8305"""
    return Decimal(texto.replace(",", ".")) / 100


class Lector(Protocol):
    nombre: str

    def reconoce(self, doc: Documento) -> bool: ...

    def leer(self, doc: Documento) -> ResultadoLectura: ...


def texto_pdf(doc: Documento) -> str:
    """El texto de todas las páginas de un PDF."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(doc.contenido)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


# Comercio en la descripción → servicio. Se suma uno nuevo agregando una línea.
_PROVEEDORES = [
    (r"\bMovistar\b|MOVISAPP", Categoria.CELULAR, "Movistar"),
    (r"\bClaro\b", Categoria.INTERNET, "Claro"),
    (r"\bSECHEEP\b", Categoria.LUZ, "SECHEEP"),
    (r"\bDPEC\b", Categoria.LUZ, "DPEC"),
    (r"\bSAMEEP\b", Categoria.AGUA, "SAMEEP"),
    (r"Aguas de Corrientes", Categoria.AGUA, "Aguas de Corrientes"),
    (r"\bNetflix", Categoria.STREAMING, "Netflix"),
    (r"\bSpotify", Categoria.STREAMING, "Spotify"),
    (r"\bDisney", Categoria.STREAMING, "Disney+"),
    (r"\bYouTube", Categoria.STREAMING, "YouTube Premium"),
    (r"\bGoogle One\b", Categoria.ALMACENAMIENTO, "Google One"),  # otro "GOOGLE *..." es Google Play
    (r"\*MELI\b", Categoria.OTRO, "Mercado Libre (MELI)"),
]


def servicio_por_comercio(descripcion: str) -> Servicio | None:
    """El servicio conocido que nombra la descripción de un movimiento, o None."""
    for patron, categoria, proveedor in _PROVEEDORES:
        if re.search(patron, descripcion, re.IGNORECASE):
            return Servicio(categoria, proveedor)
    return None
