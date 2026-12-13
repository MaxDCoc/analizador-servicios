from datetime import date
from decimal import Decimal as D

from fabricas import factura_luz, pago
from servicios.deudas.presupuesto import ConfigPresupuesto, GastoPresupuesto, calcular_presupuesto
from servicios.modelo import Categoria, GastoManual


def _calcular(repo, config=ConfigPresupuesto(), gastos=()):
    return calcular_presupuesto(config, repo.servicios(), repo.pagos(), repo.facturas(),
                                repo.gastos_manuales(), list(gastos))


def test_gasto_fijo_es_el_promedio_de_los_ultimos_tres_meses_con_pagos(repo):
    for mes, monto in [(8, "1000"), (9, "2000"), (10, "3000"), (11, "4000")]:
        repo.guardar_pago(pago("Netflix", date(2026, mes, 5), monto, Categoria.STREAMING))
    p = _calcular(repo)
    [f] = p.fijos
    assert f.descripcion == "Netflix" and f.monto == D("3000") and not f.esencial


def test_sin_pagos_usa_las_facturas_y_luz_es_esencial(repo):
    repo.guardar_factura(factura_luz(10, "300", "100"))
    [f] = _calcular(repo).fijos
    assert f.esencial and f.monto > 0


def test_servicio_excluido_no_suma(repo):
    repo.guardar_pago(pago("Netflix", date(2026, 11, 5), "1000", Categoria.STREAMING))
    sid = repo.servicios()[0].id
    p = _calcular(repo, ConfigPresupuesto(ingreso_mensual=D("10000"), excluidos=(sid,)))
    assert p.fijos[0].excluido and p.total_fijos == 0


def test_gasto_manual_anual_se_divide_por_doce(repo):
    repo.guardar_gasto_manual(GastoManual("Dominio", D("12000"), "anual"))
    [f] = _calcular(repo).fijos
    assert f.monto == D("1000")


def test_sin_ingreso_no_hay_disponible(repo):
    assert _calcular(repo).disponible is None


def test_disponible_resta_fijos_gastos_y_colchon(repo):
    repo.guardar_pago(pago("Netflix", date(2026, 11, 5), "1000", Categoria.STREAMING))
    p = _calcular(repo, ConfigPresupuesto(ingreso_mensual=D("100000")),
                  [GastoPresupuesto("Alquiler", D("40000"), True)])
    assert p.colchon == D("5000")  # 5% del ingreso por defecto
    assert p.disponible == D("100000") - D("1000") - D("40000") - D("5000")


def test_colchon_en_cero_se_respeta(repo):
    p = _calcular(repo, ConfigPresupuesto(ingreso_mensual=D("100000"), colchon_mensual=D("0")))
    assert p.colchon == 0 and p.disponible == D("100000")
