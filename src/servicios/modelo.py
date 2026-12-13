"""Formato común: todo lector convierte sus documentos a estas clases."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum


class Categoria(StrEnum):
    LUZ = "luz"
    AGUA = "agua"
    GAS = "gas"
    INTERNET = "internet"
    CELULAR = "celular"
    STREAMING = "streaming"
    ALMACENAMIENTO = "almacenamiento"
    OTRO = "otro"


class TipoConcepto(StrEnum):
    CARGO_FIJO = "cargo_fijo"
    CONSUMO = "consumo"
    IMPUESTO = "impuesto"
    RECARGO = "recargo"
    BONIFICACION = "bonificacion"
    SUBSIDIO = "subsidio"
    ADICIONAL = "adicional"
    OTRO = "otro"


class Lectura(StrEnum):
    REAL = "real"
    ESTIMADA = "estimada"
    NO_APLICA = "no_aplica"


class MedioPago(StrEnum):
    MERCADO_PAGO = "mercado_pago"
    ARQ = "arq"
    TARJETA = "tarjeta"
    BRUBANK = "brubank"
    MANUAL = "manual"
    OTRO = "otro"


class Gravedad(StrEnum):
    PARA_REVISAR = "para_revisar"
    PROBABLE_ERROR = "probable_error"


class EstadoHallazgo(StrEnum):
    NUEVO = "nuevo"
    REVISADO = "revisado"
    DESCARTADO = "descartado"


@dataclass(frozen=True)
class Servicio:
    categoria: Categoria
    proveedor: str
    cuenta: str | None = None
    id: int | None = None


@dataclass(frozen=True)
class Concepto:
    descripcion: str
    tipo: TipoConcepto
    monto: Decimal


@dataclass(frozen=True)
class Consumo:
    cantidad: Decimal
    unidad: str
    lectura_anterior: Decimal | None = None
    lectura_actual: Decimal | None = None


@dataclass(frozen=True)
class Factura:
    servicio: Servicio
    periodo_desde: date
    periodo_hasta: date
    emision: date
    vencimiento: date
    total: Decimal
    conceptos: tuple[Concepto, ...]
    lectura: Lectura = Lectura.NO_APLICA
    consumo: Consumo | None = None
    nivel_subsidio: str | None = None
    id: int | None = None


@dataclass(frozen=True)
class Pago:
    servicio: Servicio
    fecha: date
    monto: Decimal
    medio: MedioPago
    moneda: str = "ARS"
    tipo_cambio: Decimal | None = None
    referencia: str | None = None  # número de operación; distingue dos cobros iguales el mismo día
    id: int | None = None

    @property
    def monto_ars(self) -> Decimal:
        if self.moneda == "ARS":
            return self.monto
        if self.tipo_cambio is None:
            raise ValueError(f"Pago en {self.moneda} sin tipo de cambio")
        return self.monto * self.tipo_cambio


@dataclass(frozen=True)
class GastoManual:
    descripcion: str
    monto: Decimal
    frecuencia: str  # "mensual" o "anual"
    categoria: Categoria = Categoria.OTRO
    id: int | None = None


@dataclass(frozen=True)
class Hallazgo:
    tipo: str
    gravedad: Gravedad
    descripcion: str
    evidencia: dict = field(hash=False)
    clave: str
    estado: EstadoHallazgo = EstadoHallazgo.NUEVO
    id: int | None = None


def es_referencia_real(referencia: str | None) -> bool:
    """Un número de operación del proveedor; "#n" lo pone la carga para cobros repetidos sin número."""
    return bool(referencia) and not referencia.startswith("#")
