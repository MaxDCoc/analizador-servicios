"""Una deuda: lo que el plan paga (diseño de deudas, 5.2)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum


class TipoDeuda(StrEnum):
    TARJETA = "tarjeta"
    PRESTAMO = "prestamo"
    OTRA = "otra"  # un familiar, un comercio, lo que sea


class OrigenTasa(StrEnum):
    RESUMEN = "resumen"
    PERSONA = "persona"
    ESTIMADA = "estimada"


class OrigenDeuda(StrEnum):
    RESUMEN = "resumen"
    MANUAL = "manual"


class Metodo(StrEnum):
    AVALANCHA = "avalancha"  # primero la que más interés cobra
    BOLA_DE_NIEVE = "bola_de_nieve"  # primero la más chica


@dataclass(frozen=True)
class Deuda:
    nombre: str
    tipo: TipoDeuda
    saldo: Decimal
    tna: Decimal | None = None  # 0.83 = 83% anual; None = sin interés
    tem: Decimal | None = None  # tasa efectiva mensual, si el resumen la informa
    tasa_origen: OrigenTasa | None = None
    pago_minimo: Decimal | None = None
    cuota: Decimal | None = None
    cuotas_restantes: int | None = None
    dia_vencimiento: int | None = None
    tna_punitoria: Decimal | None = None
    origen: OrigenDeuda = OrigenDeuda.MANUAL
    acreedor: str | None = None  # para atar una deuda de tarjeta a sus resúmenes
    actualizada: date | None = None
    pagada: date | None = None
    cargos_futuros: tuple[tuple[date, Decimal], ...] = ()  # cuotas a vencer: (mes, monto)
    id: int | None = None

    def tasa_mensual(self) -> Decimal:
        if self.tem is not None:
            return self.tem
        if self.tna is not None:
            return self.tna / 12
        return Decimal(0)

    def minimo(self) -> Decimal:
        if self.tipo is TipoDeuda.PRESTAMO:
            return self.cuota or self.pago_minimo or Decimal(0)
        return self.pago_minimo or Decimal(0)
