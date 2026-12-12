"""Análisis A: separa por qué cambió una factura o un pago respecto del anterior."""

import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

from servicios.modelo import Concepto, Factura, Pago, TipoConcepto

CERO = Decimal(0)
CENTAVO = Decimal("0.01")


def normalizar_concepto(c: Concepto) -> tuple[TipoConcepto, str]:
    """Dos conceptos son el mismo si coinciden el tipo y la descripción sin tildes, mayúsculas ni espacios de más."""
    sin_tildes = "".join(ch for ch in unicodedata.normalize("NFKD", c.descripcion)
                         if not unicodedata.combining(ch))
    return c.tipo, " ".join(sin_tildes.lower().split())


@dataclass(frozen=True)
class ExplicacionAumento:
    anterior_total: Decimal
    actual_total: Decimal
    diferencia: Decimal
    componentes: dict[str, Decimal]
    conceptos_nuevos: list[Concepto]
    conceptos_quitados: list[Concepto]


@dataclass(frozen=True)
class ExplicacionPago:
    anterior: Decimal
    actual: Decimal
    diferencia: Decimal
    efecto_precio: Decimal
    efecto_tipo_cambio: Decimal


def _por_clave(f: Factura) -> dict[tuple, list[Concepto]]:
    grupos: dict[tuple, list[Concepto]] = defaultdict(list)
    for c in f.conceptos:
        grupos[normalizar_concepto(c)].append(c)
    return grupos


def _suma(conceptos) -> Decimal:
    return sum((c.monto for c in conceptos), CERO)


def explicar_aumento_factura(anterior: Factura, actual: Factura) -> ExplicacionAumento:
    g0, g1 = _por_clave(anterior), _por_clave(actual)
    comunes = g0.keys() & g1.keys()
    nuevos = [c for k in g1.keys() - g0.keys() for c in g1[k]]
    quitados = [c for k in g0.keys() - g1.keys() for c in g0[k]]

    def variacion(*tipos: TipoConcepto) -> Decimal:
        claves = [k for k in comunes if k[0] in tipos]
        return _suma(c for k in claves for c in g1[k]) - _suma(c for k in claves for c in g0[k])

    diferencia = actual.total - anterior.total
    efecto_consumo = efecto_precio = CERO
    if anterior.consumo is not None and actual.consumo is not None:
        claves = [k for k in comunes if k[0] == TipoConcepto.CONSUMO]
        c0 = _suma(c for k in claves for c in g0[k])
        c1 = _suma(c for k in claves for c in g1[k])
        q0, q1 = anterior.consumo.cantidad, actual.consumo.cantidad
        if q0 == 0:
            efecto_consumo = c1 - c0
        else:
            efecto_consumo = ((q1 - q0) * c0 / q0).quantize(CENTAVO, ROUND_HALF_EVEN)
            efecto_precio = c1 - c0 - efecto_consumo

    componentes = {
        "efecto_consumo": efecto_consumo,
        "efecto_precio": efecto_precio,
        "cargos_fijos": variacion(TipoConcepto.CARGO_FIJO),
        "impuestos": variacion(TipoConcepto.IMPUESTO),
        "conceptos_nuevos": _suma(nuevos),
        "conceptos_quitados": -_suma(quitados),
    }
    # Lo que no se explica arriba (otros tipos, consumo sin medidor, diferencias de redondeo):
    # se calcula como resto para que la suma cierre siempre.
    componentes["otros"] = diferencia - sum(componentes.values(), CERO)
    return ExplicacionAumento(anterior.total, actual.total, diferencia, componentes, nuevos, quitados)


def explicar_aumento_pago(anterior: Pago, actual: Pago) -> ExplicacionPago:
    diferencia = actual.monto_ars - anterior.monto_ars
    if anterior.moneda == actual.moneda != "ARS":
        efecto_precio = (actual.monto - anterior.monto) * anterior.tipo_cambio
        efecto_tc = actual.monto * (actual.tipo_cambio - anterior.tipo_cambio)
    else:
        efecto_precio, efecto_tc = diferencia, CERO
    return ExplicacionPago(anterior.monto_ars, actual.monto_ars, diferencia, efecto_precio, efecto_tc)
