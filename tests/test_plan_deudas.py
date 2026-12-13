from datetime import date
from decimal import Decimal as D

from servicios.deudas.modelo import Deuda, Metodo, TipoDeuda
from servicios.deudas.plan import AVISO, NoAlcanza, Plan, calcular_plan

HOY = date(2026, 12, 12)


def tarjeta(nombre, saldo, tna=None, minimo=None, **extra):
    return Deuda(nombre, TipoDeuda.TARJETA, D(saldo), tna=None if tna is None else D(tna),
                 pago_minimo=None if minimo is None else D(minimo), **extra)


def prestamo(nombre, saldo, tna, cuota):
    return Deuda(nombre, TipoDeuda.PRESTAMO, D(saldo), tna=D(tna), cuota=D(cuota))


MAQUETA = [
    tarjeta("Tarjeta Mercado Pago", "64870", "0.83", "19460", id=1),
    tarjeta("Tarjeta Brubank", "58210", "0.72", "11900", id=2),
    Deuda("Préstamo Mercado Pago", TipoDeuda.PRESTAMO, D("82000"), tna=D("0.95"), cuota=D("10950"), id=3),
]


def test_una_deuda_sin_interes_se_paga_en_meses_exactos():
    p = calcular_plan([tarjeta("Primo", "300")], D("100"), Metodo.AVALANCHA, HOY)
    assert isinstance(p, Plan)
    assert p.termina and p.meses == 3
    assert p.intereses == 0
    assert p.fecha_fin == date(2027, 2, 1)
    assert p.aviso == AVISO


def test_interes_corre_sobre_lo_que_queda_sin_pagar():
    # mes 1 paga 600 y quedan 400 + 1% = 404; mes 2 paga 404
    p = calcular_plan([tarjeta("T", "1000", "0.12")], D("600"), Metodo.AVALANCHA, HOY)
    assert p.meses == 2
    assert p.intereses == D("4")


def test_tarjeta_pagada_entera_no_cobra_interes():
    p = calcular_plan([tarjeta("T", "1000", "0.8")], D("1000"), Metodo.AVALANCHA, HOY)
    assert p.meses == 1 and p.intereses == 0


def test_avalancha_paga_primero_la_mas_cara():
    p = calcular_plan(MAQUETA, D("70000"), Metodo.AVALANCHA, HOY)
    assert [d.nombre for d in p.deudas] == ["Préstamo Mercado Pago", "Tarjeta Mercado Pago", "Tarjeta Brubank"]
    assert [d.orden for d in p.deudas] == [1, 2, 3]


def test_bola_de_nieve_paga_primero_la_mas_chica():
    p = calcular_plan(MAQUETA, D("70000"), Metodo.BOLA_DE_NIEVE, HOY)
    assert p.deudas[0].nombre == "Tarjeta Brubank"


def test_avalancha_paga_menos_intereses_que_bola_de_nieve():
    a = calcular_plan(MAQUETA, D("70000"), Metodo.AVALANCHA, HOY)
    b = calcular_plan(MAQUETA, D("70000"), Metodo.BOLA_DE_NIEVE, HOY)
    assert a.termina and b.termina
    assert a.intereses < b.intereses
    assert a.comparacion["bola_de_nieve"].intereses == b.intereses
    assert a.comparacion["avalancha"].intereses == a.intereses
    solo = a.comparacion["solo_minimos"]
    assert solo.intereses > a.intereses
    assert solo.meses is None or solo.meses > a.meses


def test_extra_que_cierra_una_deuda_pasa_a_la_siguiente():
    deudas = [tarjeta("Cara", "100", "0.5", "10"), tarjeta("Barata", "1000", "0.1", "10")]
    p = calcular_plan(deudas, D("300"), Metodo.AVALANCHA, HOY)
    # mes 1: Cara se cierra con 100; las 200 restantes (10 de mínimo + 190 de extra) van a Barata
    assert p.deudas[0].mes == 1
    assert p.serie[1][1] < D("810")


def test_cuotas_futuras_se_suman_en_su_mes():
    t = tarjeta("T", "100", minimo="50", cargos_futuros=((date(2027, 1, 10), D("100")),))
    p = calcular_plan([t], D("100"), Metodo.AVALANCHA, HOY)
    # diciembre paga 100 y queda en cero; enero suma la cuota de 100 y la paga
    assert p.meses == 2
    assert p.serie[1] == (D("0"),)
    assert p.serie[2] == (D("0"),)


def test_cuota_futura_lejana_no_corta_el_plan():
    # el saldo de hoy se paga en diciembre; la cuota de marzo todavía viene: el plan sigue hasta pagarla
    t = tarjeta("T", "1000", minimo="100", cargos_futuros=((date(2027, 3, 10), D("500")),))
    p = calcular_plan([t], D("5000"), Metodo.AVALANCHA, HOY)
    assert isinstance(p, Plan) and p.termina
    assert p.meses == 4


def test_no_alcanza_para_los_minimos():
    deudas = [tarjeta("A", "5000", "0.7", "1000", tna_punitoria=D("1.2")),
              tarjeta("B", "5000", "0.9", "1000")]
    r = calcular_plan(deudas, D("1500"), Metodo.AVALANCHA, HOY)
    assert isinstance(r, NoAlcanza)
    assert r.minimos == D("2000") and r.falta == D("500")
    assert r.prioridad == ("A", "B")
    assert r.aviso == AVISO


def test_monto_que_no_cubre_intereses_no_termina():
    p = calcular_plan([tarjeta("T", "100000", "1.2", "1000")], D("1000"), Metodo.AVALANCHA, HOY)
    assert not p.termina and p.meses is None and p.fecha_fin is None
    assert p.necesario_para_que_baje is not None and p.necesario_para_que_baje > D("1000")


def test_solo_minimos_sin_minimo_no_termina():
    p = calcular_plan([Deuda("Tío", TipoDeuda.OTRA, D("1000"))], D("200"), Metodo.AVALANCHA, HOY)
    assert p.termina and p.meses == 5
    assert not p.comparacion["solo_minimos"].termina


def test_sin_deudas_devuelve_plan_vacio():
    p = calcular_plan([], D("1000"), Metodo.AVALANCHA, HOY)
    assert p.termina and p.meses == 0 and p.deudas == () and p.intereses == 0


def test_deudas_pagadas_no_entran():
    p = calcular_plan([tarjeta("Vieja", "500", pagada=date(2026, 11, 1)), tarjeta("Nueva", "100")],
                      D("100"), Metodo.AVALANCHA, HOY)
    assert [d.nombre for d in p.deudas] == ["Nueva"]


def test_serie_arranca_en_el_saldo_de_hoy_y_termina_en_cero():
    p = calcular_plan(MAQUETA, D("70000"), Metodo.AVALANCHA, HOY)
    por_id = {d.id: i for i, d in enumerate(p.deudas)}
    assert p.serie[0][por_id[1]] == D("64870")
    assert all(v == 0 for v in p.serie[-1])
    assert len(p.serie) == p.meses + 1
    assert p.meses_fechas[0] == date(2026, 12, 1)
    assert len(p.meses_fechas) == p.meses


def test_cada_deuda_dice_en_que_mes_se_cierra():
    p = calcular_plan(MAQUETA, D("70000"), Metodo.AVALANCHA, HOY)
    assert all(d.mes is not None and d.fecha is not None for d in p.deudas)
    assert max(d.mes for d in p.deudas) == p.meses
    assert sum(d.intereses for d in p.deudas) == p.intereses


def test_prestamo_paga_la_cuota_como_minimo():
    p = calcular_plan([prestamo("P", "1000", "0", "250")], D("250"), Metodo.AVALANCHA, HOY)
    assert p.meses == 4


def test_solo_minimos_no_reasigna_lo_que_libera_una_deuda_cerrada():
    a = calcular_plan(MAQUETA, D("70000"), Metodo.AVALANCHA, HOY)
    b = calcular_plan(MAQUETA, D("70000"), Metodo.BOLA_DE_NIEVE, HOY)
    assert a.comparacion["solo_minimos"] == b.comparacion["solo_minimos"]
