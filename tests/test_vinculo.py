from dataclasses import replace
from datetime import date, timedelta

from fabricas import factura_luz, pago, servicio_luz
from servicios.analisis.vinculo import vincular
from servicios.modelo import Categoria

LUZ = replace(servicio_luz(), id=1)


def _factura(id, mes=3):
    return replace(factura_luz(mes, kwh="200", precio_kwh="100"), servicio=LUZ, id=id)


def _pago(id, fecha, monto="21000"):
    return replace(pago("SECHEEP", fecha, monto, categoria=Categoria.LUZ), servicio=LUZ, id=id)


def test_vincula_pago_unico():
    f = _factura(10)
    assert vincular([f], [_pago(7, date(2026, 4, 12))]) == {7: 10}


def test_no_vincula_si_monto_distinto():
    assert vincular([_factura(10)], [_pago(7, date(2026, 4, 12), "21001")]) == {}


def test_no_vincula_fuera_de_fecha():
    f = _factura(10)
    assert vincular([f], [_pago(7, f.vencimiento + timedelta(days=11))]) == {}
    assert vincular([f], [_pago(7, f.vencimiento + timedelta(days=10))]) == {7: 10}


def test_no_vincula_otro_servicio():
    otro = replace(_pago(7, date(2026, 4, 12)), servicio=replace(LUZ, id=2))
    assert vincular([_factura(10)], [otro]) == {}


def test_ambiguo_no_vincula():
    # dos facturas iguales cuyos rangos de fecha se pisan: el pago podría ser de cualquiera
    f1 = _factura(10, mes=3)
    f2 = replace(_factura(11, mes=3), emision=date(2026, 4, 10), vencimiento=date(2026, 4, 20))
    assert vincular([f1, f2], [_pago(7, date(2026, 4, 12))]) == {}


def test_dos_pagos_para_una_factura_no_vincula():
    assert vincular([_factura(10)], [_pago(7, date(2026, 4, 12)), _pago(8, date(2026, 4, 13))]) == {}
