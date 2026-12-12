from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from fabricas import factura_luz, pago, servicio_luz
from servicios.analisis.reglas import Contexto, Umbrales, correr_reglas
from servicios.modelo import Categoria, Concepto, Gravedad, Lectura, Servicio, TipoConcepto

LUZ = replace(servicio_luz(), id=1)
MOVISTAR = Servicio(Categoria.CELULAR, "Movistar", id=2)
HOY = date(2026, 6, 1)


def _f(id, mes, kwh="200", precio="100", **cambios):
    return replace(factura_luz(mes, kwh=kwh, precio_kwh=precio), servicio=LUZ, id=id, **cambios)


def _p(id, fecha, monto="15000", servicio=MOVISTAR, **cambios):
    return replace(pago(servicio.proveedor, fecha, monto), servicio=servicio, id=id, **cambios)


def _con_recargo(f, monto="800"):
    return replace(f, conceptos=f.conceptos + (Concepto("Recargo por mora", TipoConcepto.RECARGO, Decimal(monto)),),
                   total=f.total + Decimal(monto))


def _tipos(facturas=(), pagos=(), hoy=HOY, **kw):
    return [h.tipo for h in correr_reglas(Contexto(list(facturas), list(pagos), hoy, **kw))]


def _hallazgos(facturas=(), pagos=(), hoy=HOY, **kw):
    return correr_reglas(Contexto(list(facturas), list(pagos), hoy, **kw))


# --- cobro duplicado ---------------------------------------------------------

def test_cobro_duplicado_mismo_dia_es_probable_error():
    [h] = _hallazgos(pagos=[_p(1, date(2026, 3, 10), referencia="op-1"),
                            _p(2, date(2026, 3, 10), referencia="op-2")])
    assert (h.tipo, h.gravedad) == ("cobro_duplicado", Gravedad.PROBABLE_ERROR)


def test_cobro_duplicado_sin_referencias_es_para_revisar():
    # sin número de operación no se puede probar que sean dos cobros distintos
    [h] = _hallazgos(pagos=[_p(1, date(2026, 3, 10)), _p(2, date(2026, 3, 10), referencia="#2")])
    assert h.gravedad == Gravedad.PARA_REVISAR
    assert h.descripcion == "Dos pagos de $15.000 a Movistar el mismo día, el 10/03/2026."


def test_cobro_duplicado_a_3_dias_es_para_revisar():
    [h] = _hallazgos(pagos=[_p(1, date(2026, 3, 10)), _p(2, date(2026, 3, 13))])
    assert (h.tipo, h.gravedad) == ("cobro_duplicado", Gravedad.PARA_REVISAR)


def test_cobro_duplicado_a_4_dias_no_dispara():
    assert _tipos(pagos=[_p(1, date(2026, 3, 10)), _p(2, date(2026, 3, 14))]) == []


def test_mismo_monto_en_otro_servicio_no_es_duplicado():
    otro = Servicio(Categoria.ALMACENAMIENTO, "Google One", id=3)
    assert _tipos(pagos=[_p(1, date(2026, 3, 10)), _p(2, date(2026, 3, 10), servicio=otro)]) == []


# --- lectura estimada --------------------------------------------------------

def test_dos_estimadas_seguidas_dispara():
    fs = [_f(1, 1), _f(2, 2, lectura=Lectura.ESTIMADA), _f(3, 3, lectura=Lectura.ESTIMADA)]
    assert _tipos(fs) == ["lectura_estimada"]


def test_estimadas_no_consecutivas_no_dispara():
    fs = [_f(1, 1, lectura=Lectura.ESTIMADA), _f(2, 2), _f(3, 3, lectura=Lectura.ESTIMADA)]
    assert _tipos(fs) == []


# --- recargo por mora --------------------------------------------------------

def test_recargo_mora_con_pago_en_fecha_dispara():
    feb = _f(1, 2)
    mar = _con_recargo(_f(2, 3))
    pago_feb = _p(9, feb.vencimiento, monto=str(feb.total), servicio=LUZ)
    assert "recargo_mora" in _tipos([feb, mar], [pago_feb])


def test_recargo_mora_sin_pago_vinculado_no_dispara():
    assert "recargo_mora" not in _tipos([_f(1, 2), _con_recargo(_f(2, 3))])


def test_recargo_mora_con_pago_tarde_no_dispara():
    feb = _f(1, 2)
    pago_tarde = _p(9, feb.vencimiento + timedelta(days=3), monto=str(feb.total), servicio=LUZ)
    assert "recargo_mora" not in _tipos([feb, _con_recargo(_f(2, 3))], [pago_tarde])


# --- concepto nuevo ----------------------------------------------------------

def test_concepto_nuevo_dispara_y_excluye_recargo():
    mar = _f(2, 3)
    tasa = Concepto("Tasa alumbrado", TipoConcepto.IMPUESTO, Decimal("300"))
    mar = replace(mar, conceptos=mar.conceptos + (tasa,), total=mar.total + Decimal("300"))
    [h] = _hallazgos([_f(1, 2), mar])
    assert h.tipo == "concepto_nuevo" and "Tasa alumbrado" in h.descripcion
    assert _tipos([_f(1, 2), _con_recargo(_f(2, 3))]) == []


def test_credito_a_favor_no_es_concepto_nuevo():
    # una devolución o un subsidio nuevo baja la factura: no hay nada que reclamar
    devolucion = Concepto("DEV. VAD DEC.N°2380/2026", TipoConcepto.BONIFICACION, Decimal("-795.93"))
    actual = _f(2, 2)
    actual = replace(actual, conceptos=actual.conceptos + (devolucion,), total=actual.total + devolucion.monto)
    assert _tipos([_f(1, 1), actual]) == []


def test_hallazgo_nombra_la_factura_por_el_mes_en_que_cierra():
    # SECHEEP llama "09/2026" a la boleta que va del 19/08 al 17/09
    tasa = Concepto("Tasa alumbrado", TipoConcepto.IMPUESTO, Decimal("300"))
    anterior = replace(_f(1, 1), periodo_desde=date(2026, 7, 19), periodo_hasta=date(2026, 8, 18))
    actual = replace(_f(2, 2), periodo_desde=date(2026, 8, 19), periodo_hasta=date(2026, 9, 17))
    actual = replace(actual, conceptos=actual.conceptos + (tasa,), total=actual.total + tasa.monto)
    [h] = _hallazgos([anterior, actual])
    assert "de 09/2026" in h.descripcion


def test_clave_de_concepto_nuevo_no_depende_de_las_facturas():
    # si después se carga un mes intermedio, el mismo concepto conserva su clave
    tasa = Concepto("Tasa alumbrado", TipoConcepto.IMPUESTO, Decimal("300"))
    con_tasa = lambda f: replace(f, conceptos=f.conceptos + (tasa,), total=f.total + Decimal("300"))
    [antes] = _hallazgos([_f(1, 1), con_tasa(_f(3, 3, periodo_desde=date(2026, 2, 1)))])
    [despues] = _hallazgos([_f(1, 1), con_tasa(_f(2, 2)), con_tasa(_f(3, 3))])
    assert antes.clave == despues.clave


def test_clave_de_lectura_estimada_no_cambia_si_la_racha_crece():
    dos = [_f(1, 1), _f(2, 2, lectura=Lectura.ESTIMADA), _f(3, 3, lectura=Lectura.ESTIMADA)]
    tres = dos + [_f(4, 4, lectura=Lectura.ESTIMADA)]
    assert _hallazgos(dos)[0].clave == _hallazgos(tres)[0].clave


# --- aumento sin consumo -----------------------------------------------------

def test_aumento_sin_consumo_dispara_al_25_por_ciento():
    # mismo consumo, energía 20.000 → 25.250: total 21.000 → 26.250 (+25 %)
    assert _tipos([_f(1, 2), _f(2, 3, precio="126.25")]) == ["aumento_sin_consumo"]


def test_aumento_con_mas_consumo_no_dispara():
    assert _tipos([_f(1, 2), _f(2, 3, kwh="260")]) == []


def test_aumento_chico_no_dispara():
    assert _tipos([_f(1, 2), _f(2, 3, precio="110")]) == []


# --- período irregular -------------------------------------------------------

def test_periodo_superpuesto_y_hueco():
    superpuesto = _f(2, 3, periodo_desde=date(2026, 2, 25))
    assert _tipos([_f(1, 2), superpuesto]) == ["periodo_irregular"]
    hueco = _f(2, 4)
    assert _tipos([_f(1, 2), hueco]) == ["periodo_irregular"]


# --- nivel de subsidio -------------------------------------------------------

def test_nivel_subsidio_distinto_dispara_e_igual_no():
    assert _tipos([_f(1, 3, nivel_subsidio="N1")], nivel_subsidio_esperado="N2") == ["nivel_subsidio"]
    assert _tipos([_f(1, 3, nivel_subsidio="N2")], nivel_subsidio_esperado="N2") == []
    assert _tipos([_f(1, 3, nivel_subsidio="N1")]) == []


# --- suscripción nueva -------------------------------------------------------

def _historia_vieja():
    otro = Servicio(Categoria.ALMACENAMIENTO, "Google One", id=3)
    return [_p(50, date(2026, 1, 1), "3000", servicio=otro)]


def test_suscripcion_nueva_a_30_dias_si_y_a_90_no():
    nueva = _p(1, HOY - timedelta(days=30))
    assert "suscripcion_nueva" in _tipos(pagos=_historia_vieja() + [nueva])
    vieja = _p(1, HOY - timedelta(days=90))
    assert "suscripcion_nueva" not in _tipos(pagos=_historia_vieja() + [vieja])


def test_suscripcion_nueva_no_dispara_sin_historia_previa():
    # si recién se cargaron los pagos del último mes, todo parecería nuevo
    assert _tipos(pagos=[_p(1, HOY - timedelta(days=30))]) == []


# --- generales ---------------------------------------------------------------

def test_clave_estable_entre_corridas():
    pagos = [_p(2, date(2026, 3, 10)), _p(1, date(2026, 3, 10))]
    assert [h.clave for h in _hallazgos(pagos=pagos)] == [h.clave for h in _hallazgos(pagos=list(reversed(pagos)))]


def test_ninguna_regla_salvo_duplicado_da_probable_error():
    feb = _f(1, 2)
    mar = _con_recargo(_f(2, 3, precio="140", lectura=Lectura.ESTIMADA, nivel_subsidio="N1",
                          periodo_desde=date(2026, 2, 27)))
    abr = _f(3, 4, lectura=Lectura.ESTIMADA)
    pagos = _historia_vieja() + [_p(9, feb.vencimiento, monto=str(feb.total), servicio=LUZ),
                                 _p(10, date(2026, 5, 20)), _p(11, date(2026, 5, 21))]
    hs = _hallazgos([feb, mar, abr], pagos, nivel_subsidio_esperado="N2")
    assert {h.tipo for h in hs} >= {"lectura_estimada", "recargo_mora", "aumento_sin_consumo",
                                     "periodo_irregular", "nivel_subsidio", "cobro_duplicado",
                                     "suscripcion_nueva"}
    assert all(h.gravedad == Gravedad.PARA_REVISAR for h in hs)


def test_umbrales_configurables():
    assert _tipos([_f(1, 2), _f(2, 3, precio="110")], umbrales=Umbrales(aumento_pct=Decimal("5"))) == \
        ["aumento_sin_consumo"]


# --- aumento de suscripción ---------------------------------------------------

MELI = Servicio(Categoria.OTRO, "Mercado Libre (MELI)", id=3)


def _meli(*montos, moneda="ARS", cambios=None):
    return [_p(10 + i, date(2026, 1 + i, 4), m, servicio=MELI, moneda=moneda,
               tipo_cambio=None if cambios is None else Decimal(cambios[i]))
            for i, m in enumerate(montos)]


def _de_suscripcion(**kw):
    return [h for h in _hallazgos(**kw) if h.tipo == "aumento_suscripcion"]


def test_suscripcion_que_sube_despues_de_un_precio_estable():
    [h] = _de_suscripcion(pagos=_meli("3490", "3490", "5490"))
    assert h.gravedad == Gravedad.PARA_REVISAR
    assert h.descripcion == ("Mercado Libre (MELI) pasó de $3.490 a $5.490 (+57%) el 04/03/2026. "
                             "Si no cambiaste de plan, es un aumento de precio.")
    assert h.evidencia["pagos"] == [10, 11, 12]


def test_sin_precio_estable_no_avisa():
    # recargas y facturas mezcladas, como Movistar: no hay un precio de referencia
    assert _de_suscripcion(pagos=_meli("42720", "6000", "43542", "6000", "6000")) == []
    assert _de_suscripcion(pagos=_meli("3490", "5490")) == []


def test_aumento_chico_no_avisa():
    assert _de_suscripcion(pagos=_meli("3490", "3490", "3600")) == []


def test_baja_de_precio_no_avisa():
    assert _de_suscripcion(pagos=_meli("5490", "5490", "3490")) == []


def test_en_dolares_se_compara_el_precio_y_no_el_tipo_de_cambio():
    assert _de_suscripcion(pagos=_meli("10", "10", "10", moneda="USD", cambios=["1000", "1100", "1400"])) == []
    assert len(_de_suscripcion(pagos=_meli("10", "10", "12", moneda="USD", cambios=["1000", "1000", "1000"]))) == 1


def test_servicio_con_facturas_no_es_suscripcion():
    luz = [_p(20 + i, date(2026, 1 + i, 10), m, servicio=LUZ) for i, m in enumerate(["100", "100", "200"])]
    assert _de_suscripcion(facturas=[_f(1, 1)], pagos=luz) == []
