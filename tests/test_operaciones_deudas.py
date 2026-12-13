from datetime import date
from decimal import Decimal as D

import pytest

from fabricas import pago
from servicios.deudas import operaciones as op
from servicios.deudas.modelo import Deuda, Metodo, TipoDeuda
from servicios.deudas.presupuesto import GastoPresupuesto
from servicios.modelo import Categoria, EstadoHallazgo

HOY = date(2026, 12, 12)


def con_deudas(repo):
    a = repo.guardar_deuda(Deuda("Tarjeta Mercado Pago", TipoDeuda.TARJETA, D("64870"), tna=D("0.83"),
                                 pago_minimo=D("19460"), dia_vencimiento=10))
    b = repo.guardar_deuda(Deuda("Tarjeta Brubank", TipoDeuda.TARJETA, D("58210"), tna=D("0.72"),
                                 pago_minimo=D("11900"), dia_vencimiento=9))
    return a, b


def test_presupuesto_se_guarda_y_se_lee(repo):
    op.configurar_presupuesto(repo, ingreso_mensual=D("500000"), colchon_mensual=D("10000"))
    g = op.agregar_gasto(repo, "Alquiler", D("200000"), esencial=True)
    p = op.ver_presupuesto(repo)
    assert p.ingreso == D("500000") and p.colchon == D("10000")
    assert p.agregados == (GastoPresupuesto("Alquiler", D("200000"), True, g.id),)
    assert p.disponible == D("290000")
    op.quitar_gasto(repo, g.id)
    assert op.ver_presupuesto(repo).agregados == ()
    op.configurar_presupuesto(repo, colchon_mensual=None)
    assert op.ver_presupuesto(repo).colchon == D("25000")  # vuelve al 5%


def test_plan_usa_el_disponible_del_presupuesto(repo):
    con_deudas(repo)
    op.configurar_presupuesto(repo, ingreso_mensual=D("80000"), colchon_mensual=D("0"))
    r = op.plan_de_deudas(repo, hoy=HOY)
    assert r["tipo"] == "plan" and r["monto_origen"] == "presupuesto"
    assert r["plan"].monto_mensual == D("80000")


def test_plan_sin_monto_ni_ingreso_pide_el_monto(repo):
    con_deudas(repo)
    with pytest.raises(ValueError, match="cuánto"):
        op.plan_de_deudas(repo, hoy=HOY)


def test_si_no_alcanza_prueba_sin_colchon(repo):
    con_deudas(repo)  # mínimos: 31360
    op.configurar_presupuesto(repo, ingreso_mensual=D("35000"), colchon_mensual=D("5000"))
    r = op.plan_de_deudas(repo, hoy=HOY)
    assert r["tipo"] == "plan" and r["sin_colchon"] and r["plan"].monto_mensual == D("35000")


def test_no_alcanza_aunque_sin_colchon(repo):
    con_deudas(repo)
    r = op.plan_de_deudas(repo, monto=D("20000"), hoy=HOY)
    assert r["tipo"] == "no_alcanza" and r["no_alcanza"].falta == D("11360")
    assert "Defensa del Consumidor" in " ".join(r["consejos"])


def test_mirar_el_plan_no_guarda_y_seguirlo_si(repo):
    con_deudas(repo)
    op.plan_de_deudas(repo, monto=D("70000"), hoy=HOY)
    assert repo.plan_guardado() is None
    op.seguir_plan(repo, D("70000"), Metodo.AVALANCHA, hoy=HOY)
    assert repo.plan_guardado()["monto"] == D("70000")


def test_que_pasa_si_pongo_un_extra(repo):
    con_deudas(repo)
    r = op.que_pasa_si(repo, D("50000"), Metodo.AVALANCHA, pago_unico=D("40000"), hoy=HOY)
    assert r["despues"].intereses < r["antes"].intereses
    assert r["intereses_menos"] == r["antes"].intereses - r["despues"].intereses
    assert r["meses_menos"] >= 1


def test_suscripciones_contra_deudas(repo):
    con_deudas(repo)
    repo.guardar_pago(pago("Netflix", date(2026, 11, 5), "9000", Categoria.STREAMING))
    repo.guardar_pago(pago("Luz", date(2026, 11, 5), "50000", Categoria.LUZ))
    [s] = op.suscripciones_vs_deudas(repo, D("40000"), Metodo.AVALANCHA, hoy=HOY)
    assert s["servicio"] == "Netflix" and s["por_mes"] == D("9000")
    assert s["intereses_menos"] > 0


def test_carta_para_negociar(repo):
    a, _ = con_deudas(repo)
    carta = op.carta_para_negociar(repo, a.id, D("8000"))
    assert "Tarjeta Mercado Pago" in carta and "$ 8.000" in carta and "plan de pagos" in carta


def test_carta_escribe_la_tasa_sin_notacion_cientifica(repo):
    d = repo.guardar_deuda(Deuda("Tarjeta Redonda", TipoDeuda.TARJETA, D("1000"), tna=D("0.90")))
    carta = op.carta_para_negociar(repo, d.id)
    assert "TNA 90%" in carta and "E+" not in carta


def test_tasa_en_criollo():
    d = Deuda("T", TipoDeuda.TARJETA, D("1"), tna=D("0.83"))
    assert op.tasa_en_criollo(d) == "Unos $ 6,92 por mes por cada $ 100 que debés."
    assert op.tasa_en_criollo(Deuda("Tío", TipoDeuda.OTRA, D("1"))) is None


def test_progreso(repo):
    a, _ = con_deudas(repo)
    repo.marcar_deuda_pagada(a.id, HOY)
    p = op.progreso(repo)
    assert p == {"cerradas": 1, "total": 2, "debes": D("58210")}


def test_vencimientos_de_deudas(repo):
    con_deudas(repo)
    v = op.vencimientos(repo, hoy=HOY, dias=40)
    assert [(x["fecha"], x["que"]) for x in v] == [
        (date(2027, 1, 9), "Tarjeta Brubank"), (date(2027, 1, 10), "Tarjeta Mercado Pago")]
    assert v[0]["monto"] == D("58210") and v[0]["detalle"] == "Mínimo $ 11.900"


def test_aviso_de_deuda_que_ya_se_puede_cerrar(repo):
    con_deudas(repo)
    op.configurar_presupuesto(repo, ingreso_mensual=D("200000"), colchon_mensual=D("0"))
    avisos = op.avisos_de_deudas(repo, hoy=HOY)
    assert [h.tipo for h in avisos].count("deuda_cerrable") == 2
    assert all(h.estado is EstadoHallazgo.NUEVO for h in avisos)
    assert len(repo.hallazgos()) == 2


def test_aviso_de_plan_corrido(repo):
    con_deudas(repo)
    repo.guardar_plan("avalancha", D("70000"), date(2027, 1, 1))
    [h] = op.avisos_de_deudas(repo, hoy=HOY, monto=D("32000"))
    assert h.tipo == "plan_corrido" and "enero de 2027" in h.descripcion
