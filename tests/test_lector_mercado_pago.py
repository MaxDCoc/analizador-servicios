from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from servicios.fuentes.archivo import Documento, documentos_de
from servicios.lectores import LECTORES
from servicios.lectores.mercado_pago import LectorMercadoPago, leer_texto, servicio_de
from servicios.modelo import Categoria, MedioPago

DATOS = Path(__file__).parent / "datos"
REALES = Path(__file__).parent.parent / "documentos" / "mercado-pago"


def _texto() -> str:
    return (DATOS / "mercado_pago_sintetico.txt").read_text(encoding="utf-8")


def test_toma_solo_los_pagos_de_servicios_con_su_numero_de_operacion():
    r = leer_texto(_texto())
    assert r.dudas == [] and r.facturas == []
    assert [(p.servicio.categoria, p.servicio.proveedor, p.fecha, p.monto, p.medio, p.referencia)
            for p in r.pagos] == [
        (Categoria.CELULAR, "Movistar", date(2026, 11, 15), Decimal("6000.00"), MedioPago.MERCADO_PAGO, "100000000003"),
        (Categoria.CELULAR, "Movistar", date(2026, 11, 15), Decimal("6000.00"), MedioPago.MERCADO_PAGO, "100000000004"),
        (Categoria.AGUA, "Aguas de Corrientes", date(2026, 11, 16), Decimal("14429.15"), MedioPago.MERCADO_PAGO,
         "100000000005"),
    ]


@pytest.mark.parametrize("descripcion,esperado", [
    ("Pago Netflix.com", (Categoria.STREAMING, "Netflix")),
    ("Pago DPEC DPEC", (Categoria.LUZ, "DPEC")),
    ("Pago de servicio Aguas de Corrientes", (Categoria.AGUA, "Aguas de Corrientes")),
    ("Pago de servicio SECHEEP", (Categoria.LUZ, "SECHEEP")),
    ("Pago Movistar", (Categoria.CELULAR, "Movistar")),
    ("Pago EBANX S.A.", None),
    ("Pago con QR CLARO KIOSCO", None),
    ("Transferencia enviada Movistar Juan", None),
    ("Acreditación Préstamo Personal", None),
])
def test_servicio_de_una_descripcion(descripcion, esperado):
    s = servicio_de(descripcion)
    assert (None if s is None else (s.categoria, s.proveedor)) == esperado


def test_saldo_que_no_cierra_deja_una_duda():
    # si se pierde un movimiento al leer, el saldo corrido deja de cerrar
    sin_un_movimiento = _texto().replace("16-11-2026 Pago EBANX S.A. 100000000006 $ -5.000,00 $ 9.570,85\n", "")
    r = leer_texto(sin_un_movimiento)
    assert [d.campo for d in r.dudas] == ["movimientos"]


def test_sin_saldo_inicial_es_un_error():
    with pytest.raises(ValueError):
        leer_texto(_texto().replace("Saldo inicial: $ 1.000,00 ", ""))


def test_reconoce_solo_resumenes_de_mercado_pago():
    doc = Documento(Path("resumen.pdf"), b"%PDF-falso")
    assert LectorMercadoPago(extraer=lambda d: _texto()).reconoce(doc)
    assert not LectorMercadoPago(extraer=lambda d: "SECHEEP").reconoce(doc)


def test_esta_registrado():
    assert any(isinstance(l, LectorMercadoPago) for l in LECTORES)


@pytest.mark.skipif(not REALES.is_dir(), reason="sin resúmenes reales en documentos/mercado-pago")
def test_resumenes_reales_se_leen_sin_dudas():
    lector = LectorMercadoPago()
    docs = documentos_de(REALES)
    assert docs
    for doc in docs:
        assert lector.reconoce(doc), doc.ruta.name
        r = lector.leer(doc)
        assert r.dudas == [], (doc.ruta.name, r.dudas)
        assert r.pagos, doc.ruta.name
