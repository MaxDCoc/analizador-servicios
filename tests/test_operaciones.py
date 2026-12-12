from datetime import date
from decimal import Decimal

import pytest

from fabricas import factura_luz, pago
from servicios.analisis.aumento import ExplicacionAumento, ExplicacionPago
from servicios.modelo import Categoria, EstadoHallazgo, GastoManual, MedioPago
from servicios.operaciones import (
    SinComparacion, buscar_problemas, explicar_aumento, historial, resumen_mensual,
)


def _sid(repo, proveedor):
    return next(s.id for s in repo.servicios() if s.proveedor == proveedor)


def test_una_sola_factura_no_compara(repo):
    repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100"))
    r = explicar_aumento(repo, _sid(repo, "SECHEEP"))
    assert isinstance(r, SinComparacion) and "SECHEEP" in r.motivo


def test_explica_la_ultima_factura_contra_la_anterior(repo):
    for mes, precio in [(1, "100"), (2, "110"), (3, "130")]:
        repo.guardar_factura(factura_luz(mes, kwh="200", precio_kwh=precio))
    e = explicar_aumento(repo, _sid(repo, "SECHEEP"))
    assert isinstance(e, ExplicacionAumento) and e.diferencia == Decimal("4000")
    e = explicar_aumento(repo, _sid(repo, "SECHEEP"), date(2026, 2, 1))
    assert e.diferencia == Decimal("2000")


def test_periodo_sin_factura_no_compara(repo):
    repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100"))
    assert isinstance(explicar_aumento(repo, _sid(repo, "SECHEEP"), date(2026, 8, 1)), SinComparacion)


def test_servicio_sin_facturas_compara_pagos(repo):
    repo.guardar_pago(pago("Movistar", date(2026, 2, 10), "15000"))
    repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "18000"))
    e = explicar_aumento(repo, _sid(repo, "Movistar"))
    assert isinstance(e, ExplicacionPago) and e.diferencia == Decimal("3000")


def test_servicio_inexistente_es_key_error(repo):
    with pytest.raises(KeyError):
        explicar_aumento(repo, 999)
    with pytest.raises(KeyError):
        historial(repo, 999)


def test_historial(repo):
    repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100"))
    h = historial(repo, _sid(repo, "SECHEEP"))
    assert h["servicio"].proveedor == "SECHEEP" and len(h["facturas"]) == 1 and h["pagos"] == []


def test_hallazgo_descartado_no_vuelve(repo):
    repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000"))
    repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000", medio=MedioPago.MANUAL))
    [h] = buscar_problemas(repo, hoy=date(2026, 6, 1))
    assert h.id is not None
    repo.marcar_hallazgo(h.id, EstadoHallazgo.DESCARTADO)
    assert buscar_problemas(repo, hoy=date(2026, 6, 1)) == []


def test_buscar_problemas_filtra_por_servicio(repo):
    repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000"))
    repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000", medio=MedioPago.MANUAL))
    repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100", nivel_subsidio="N1"))
    todos = buscar_problemas(repo, hoy=date(2026, 6, 1), nivel_subsidio_esperado="N2")
    assert {h.tipo for h in todos} == {"cobro_duplicado", "nivel_subsidio"}
    solo_luz = buscar_problemas(repo, _sid(repo, "SECHEEP"), hoy=date(2026, 6, 1), nivel_subsidio_esperado="N2")
    assert [h.tipo for h in solo_luz] == ["nivel_subsidio"]


def test_resumen_mensual_no_cuenta_dos_veces_pago_vinculado(repo):
    f = repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100", impuestos="500"))
    repo.guardar_pago(pago("SECHEEP", date(2026, 4, 10), "21500", categoria=Categoria.LUZ,
                           servicio=f.servicio))
    repo.guardar_gasto_manual(GastoManual("YouTube Premium", Decimal("5000"), "mensual"))
    assert resumen_mensual(repo, 2026, 3) == {"luz": Decimal("21500"), "otro": Decimal("5000"),
                                              "total": Decimal("26500")}
    assert resumen_mensual(repo, 2026, 4) == {"otro": Decimal("5000"), "total": Decimal("5000")}


def test_resumen_suma_pagos_sin_factura(repo):
    repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000", categoria=Categoria.CELULAR))
    assert resumen_mensual(repo, 2026, 3) == {"celular": Decimal("15000"), "total": Decimal("15000")}


def test_periodo_elige_el_pago_de_ese_mes(repo):
    for mes, monto in [(1, "10000"), (2, "12000"), (3, "20000")]:
        repo.guardar_pago(pago("Movistar", date(2026, mes, 10), monto))
    sid = _sid(repo, "Movistar")
    e = explicar_aumento(repo, sid, date(2026, 2, 1))
    assert (e.anterior, e.actual) == (Decimal("10000"), Decimal("12000"))
    assert isinstance(explicar_aumento(repo, sid, date(2026, 5, 1)), SinComparacion)
    assert isinstance(explicar_aumento(repo, sid, date(2026, 1, 1)), SinComparacion)


def test_resumen_no_suma_pagos_de_servicios_con_factura(repo):
    # pagada 15 días tarde: el pago no se une a la factura, pero tampoco se suma aparte
    f = repo.guardar_factura(factura_luz(2, kwh="200", precio_kwh="100"))
    repo.guardar_pago(pago("SECHEEP", f.vencimiento.replace(day=30), str(f.total), servicio=f.servicio))
    assert resumen_mensual(repo, 2026, 3) == {"total": Decimal("0")}


def test_lectura_estimada_descartada_no_vuelve_cuando_la_racha_crece(repo):
    from servicios.modelo import Lectura
    repo.guardar_factura(factura_luz(1, kwh="200", precio_kwh="100", lectura=Lectura.ESTIMADA))
    repo.guardar_factura(factura_luz(2, kwh="200", precio_kwh="100", lectura=Lectura.ESTIMADA))
    [h] = buscar_problemas(repo, hoy=date(2026, 6, 1))
    repo.marcar_hallazgo(h.id, EstadoHallazgo.DESCARTADO)
    repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100", lectura=Lectura.ESTIMADA))
    assert buscar_problemas(repo, hoy=date(2026, 6, 1)) == []


def test_gasto_anual_se_divide_por_12(repo):
    repo.guardar_gasto_manual(GastoManual("Dominio", Decimal("12000"), "anual"))
    assert resumen_mensual(repo, 2026, 3)["total"] == Decimal("1000")
