"""Constructores de datos de prueba."""

import calendar
from dataclasses import replace
from datetime import date
from decimal import Decimal

from servicios.modelo import (
    Categoria, Concepto, Consumo, Factura, Lectura, MedioPago, Pago, Servicio, TipoConcepto,
)


def servicio_luz() -> Servicio:
    return Servicio(Categoria.LUZ, "SECHEEP", "123")


def factura_luz(mes: int, kwh: str, precio_kwh: str, cargo_fijo: str = "1000",
                impuestos: str = "0", lectura: Lectura = Lectura.REAL, anio: int = 2026,
                **cambios) -> Factura:
    consumo = Decimal(kwh) * Decimal(precio_kwh)
    conceptos = [Concepto("Energía", TipoConcepto.CONSUMO, consumo),
                 Concepto("Cargo fijo", TipoConcepto.CARGO_FIJO, Decimal(cargo_fijo))]
    if Decimal(impuestos):
        conceptos.append(Concepto("IVA", TipoConcepto.IMPUESTO, Decimal(impuestos)))
    sig_anio, sig_mes = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
    f = Factura(
        servicio=servicio_luz(),
        periodo_desde=date(anio, mes, 1),
        periodo_hasta=date(anio, mes, calendar.monthrange(anio, mes)[1]),
        emision=date(sig_anio, sig_mes, 5),
        vencimiento=date(sig_anio, sig_mes, 15),
        total=sum((c.monto for c in conceptos), Decimal(0)),
        conceptos=tuple(conceptos),
        lectura=lectura,
        consumo=Consumo(Decimal(kwh), "kWh"),
    )
    return replace(f, **cambios)


def pago(proveedor: str, fecha: date, monto: str, categoria: Categoria = Categoria.OTRO,
         **cambios) -> Pago:
    p = Pago(Servicio(categoria, proveedor), fecha, Decimal(monto), MedioPago.MERCADO_PAGO)
    return replace(p, **cambios)
