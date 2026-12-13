from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from servicios.fuentes.archivo import Documento, documentos_de
from servicios.lectores import LECTORES
from servicios.lectores.mercado_pago import LectorMercadoPago
from servicios.lectores.tarjeta_mp import LectorTarjetaMercadoPago, fecha_del_movimiento, leer_texto
from servicios.modelo import Categoria, MedioPago

DATOS = Path(__file__).parent / "datos"
REALES = Path(__file__).parent.parent / "documentos" / "tarjeta"
HOY = date(2026, 12, 12)


def _texto() -> str:
    return (DATOS / "tarjeta_mp_sintetica.txt").read_text(encoding="utf-8")


def test_toma_los_pagos_a_servicios_con_su_operacion():
    r = leer_texto(_texto(), hoy=HOY)
    assert r.dudas == [] and r.facturas == []
    assert [(p.servicio.categoria, p.servicio.proveedor, p.fecha, p.monto, p.medio, p.referencia)
            for p in r.pagos] == [
        (Categoria.CELULAR, "Movistar", date(2026, 9, 24), Decimal("42720.00"), MedioPago.TARJETA, "333333"),
        (Categoria.OTRO, "Mercado Libre (MELI)", date(2026, 10, 4), Decimal("3490.00"), MedioPago.TARJETA, "444444"),
    ]


@pytest.mark.parametrize("texto,cierre,esperada", [
    ("24/sep", date(2026, 10, 5), date(2026, 9, 24)),
    ("5/oct", date(2026, 10, 5), date(2026, 10, 5)),
    ("20/dic", date(2026, 10, 5), date(2025, 12, 20)),  # cuota de una compra del año anterior
    ("28/dic", date(2027, 1, 5), date(2026, 12, 28)),
])
def test_fecha_del_movimiento_toma_el_anio_del_cierre(texto, cierre, esperada):
    assert fecha_del_movimiento(texto, cierre) == esperada


def test_cierre_toma_el_ultimo_anio_que_no_pasa_de_hoy():
    # el resumen no dice el año: un cierre del 5 de octubre leído en enero es del año anterior
    [p, _] = leer_texto(_texto(), hoy=date(2027, 1, 20)).pagos
    assert p.fecha == date(2026, 9, 24)


def test_consumos_que_no_suman_el_consolidado_dejan_una_duda():
    r = leer_texto(_texto().replace("Consumos $ 60.710,00", "Consumos $ 61.000,00"), hoy=HOY)
    assert [d.campo for d in r.dudas] == ["consumos"]


def test_sin_fecha_de_cierre_es_un_error():
    with pytest.raises(ValueError):
        leer_texto(_texto().replace("Cierre actual 5 de octubre", ""), hoy=HOY)


def test_cada_lector_reconoce_solo_su_resumen():
    doc = Documento(Path("resumen.pdf"), b"%PDF-falso")
    assert LectorTarjetaMercadoPago(extraer=lambda d: _texto()).reconoce(doc)
    assert not LectorMercadoPago(extraer=lambda d: _texto()).reconoce(doc)
    cuenta = (DATOS / "mercado_pago_sintetico.txt").read_text(encoding="utf-8")
    assert not LectorTarjetaMercadoPago(extraer=lambda d: cuenta).reconoce(doc)


def test_esta_registrado():
    assert any(isinstance(l, LectorTarjetaMercadoPago) for l in LECTORES)


@pytest.mark.skipif(not REALES.is_dir(), reason="sin resúmenes reales en documentos/tarjeta")
def test_resumenes_reales_se_leen_sin_dudas():
    lector = LectorTarjetaMercadoPago()
    docs = documentos_de(REALES)
    assert docs
    for doc in docs:
        assert lector.reconoce(doc), doc.ruta.name
        assert lector.leer(doc).dudas == [], doc.ruta.name


def test_resumen_trae_lo_que_se_debe():
    [r] = leer_texto(_texto(), hoy=HOY).resumenes
    assert r.acreedor == "Tarjeta Mercado Pago"
    assert r.cierre == date(2026, 10, 5) and r.vencimiento == date(2026, 10, 13)
    assert r.total == Decimal("59710.00") and r.minimo == Decimal("10000.00")
    assert r.tna == Decimal("0.8") and r.tna_punitoria == Decimal("0.4")


def test_resumen_sin_tasas_las_deja_vacias():
    texto = _texto().split("Tasa de intereses punitorios")[0]
    [r] = leer_texto(texto, hoy=HOY).resumenes
    assert r.tna is None and r.tna_punitoria is None
