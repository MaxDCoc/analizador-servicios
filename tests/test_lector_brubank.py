from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from servicios.fuentes.archivo import Documento, documentos_de
from servicios.lectores import LECTORES
from servicios.lectores.brubank import LectorCuentaBrubank, LectorTarjetaBrubank, leer_cuenta, leer_tarjeta
from servicios.lectores.tarjeta_mp import LectorTarjetaMercadoPago
from servicios.modelo import Categoria, MedioPago

DATOS = Path(__file__).parent / "datos"
DOCUMENTOS = Path(__file__).parent.parent / "documentos"


def _cuenta() -> str:
    return (DATOS / "brubank_cuenta_sintetica.txt").read_text(encoding="utf-8")


def _tarjeta() -> str:
    return (DATOS / "brubank_tarjeta_sintetica.txt").read_text(encoding="utf-8")


def _resumen(pagos):
    return [(p.servicio.categoria, p.servicio.proveedor, p.fecha, p.monto, p.medio, p.referencia) for p in pagos]


def test_cuenta_toma_los_pagos_a_servicios_con_su_referencia():
    r = leer_cuenta(_cuenta())
    assert r.dudas == [] and r.facturas == []
    assert _resumen(r.pagos) == [
        (Categoria.LUZ, "SECHEEP", date(2026, 10, 7), Decimal("34900.00"), MedioPago.BRUBANK, "1000000004"),
    ]


def test_cuenta_con_un_saldo_que_no_sigue_deja_una_duda():
    r = leer_cuenta(_cuenta().replace("SECHEEP $ 34.900,00", "SECHEEP $ 34.000,00"))
    assert [d.campo for d in r.dudas] == ["saldo"]


def test_cuenta_sin_saldo_inicial_es_un_error():
    with pytest.raises(ValueError):
        leer_cuenta(_cuenta().replace("Saldo Inicial $ 100,00", ""))


def test_tarjeta_toma_los_pagos_a_servicios_con_su_referencia():
    r = leer_tarjeta(_tarjeta())
    assert r.dudas == [] and r.facturas == []
    assert _resumen(r.pagos) == [
        (Categoria.STREAMING, "Spotify", date(2026, 10, 20), Decimal("4000.00"), MedioPago.TARJETA, "5000000002"),
    ]


def test_tarjeta_con_gastos_que_no_suman_el_total_deja_una_duda():
    r = leer_tarjeta(_tarjeta().replace("Pedidosya*Comida $ 6.000,00", "Pedidosya*Comida $ 6.500,00"))
    assert [d.campo for d in r.dudas] == ["gastos"]


def test_tarjeta_sin_total_de_gastos_es_un_error():
    with pytest.raises(ValueError):
        leer_tarjeta(_tarjeta().replace("Gastos en pesos", "Otra cosa"))


def test_cada_lector_reconoce_solo_su_resumen():
    doc = Documento(Path("resumen.pdf"), b"%PDF-falso")
    otra = (DATOS / "tarjeta_mp_sintetica.txt").read_text(encoding="utf-8")
    for lector, propio in [(LectorCuentaBrubank, _cuenta()), (LectorTarjetaBrubank, _tarjeta())]:
        for texto in (_cuenta(), _tarjeta(), otra):
            assert lector(extraer=lambda d, t=texto: t).reconoce(doc) == (texto == propio)
    assert not LectorTarjetaMercadoPago(extraer=lambda d: _tarjeta()).reconoce(doc)


def test_estan_registrados():
    assert any(isinstance(l, LectorCuentaBrubank) for l in LECTORES)
    assert any(isinstance(l, LectorTarjetaBrubank) for l in LECTORES)


@pytest.mark.parametrize("carpeta,lector", [("brubank", LectorCuentaBrubank), ("brubank_tarjeta", LectorTarjetaBrubank)])
def test_resumenes_reales_se_leen_sin_dudas(carpeta, lector):
    if not (DOCUMENTOS / carpeta).is_dir():
        pytest.skip(f"sin resúmenes reales en documentos/{carpeta}")
    docs = documentos_de(DOCUMENTOS / carpeta)
    assert docs
    for doc in docs:
        assert lector().reconoce(doc), doc.ruta.name
        assert lector().leer(doc).dudas == [], doc.ruta.name


def test_tarjeta_trae_lo_que_se_debe():
    from servicios.lectores.brubank import leer_tarjeta
    [r] = leer_tarjeta((DATOS / "brubank_tarjeta_sintetica.txt").read_text(encoding="utf-8")).resumenes
    assert r.acreedor == "Tarjeta Brubank"
    assert r.cierre == date(2026, 11, 1) and r.vencimiento == date(2026, 11, 11)
    assert r.total == Decimal("30000.00") and r.minimo == Decimal("3000.00")
    assert r.tna == Decimal("0.7") and r.tem == Decimal("0.057") and r.tna_punitoria == Decimal("0.35")
    assert r.cuotas_a_vencer == ((date(2026, 12, 1), Decimal("20000.00")),)
