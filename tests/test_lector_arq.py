from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from servicios.fuentes.archivo import Documento, documentos_de
from servicios.lectores import LECTORES
from servicios.lectores.arq import LectorTarjetaArq, leer_texto
from servicios.lectores.tarjeta_mp import LectorTarjetaMercadoPago
from servicios.modelo import Categoria, MedioPago

DATOS = Path(__file__).parent / "datos"
REALES = Path(__file__).parent.parent / "documentos" / "arq"


def _texto() -> str:
    return (DATOS / "arq_tarjeta_sintetica.txt").read_text(encoding="utf-8")


def test_toma_los_servicios_en_la_moneda_en_que_se_cobraron():
    r = leer_texto(_texto())
    assert r.dudas == [] and r.facturas == []
    assert [(p.servicio.categoria, p.servicio.proveedor, p.fecha, p.monto, p.moneda, p.medio)
            for p in r.pagos] == [
        (Categoria.STREAMING, "Netflix", date(2026, 11, 8), Decimal("19999.00"), "ARS", MedioPago.ARQ),
        (Categoria.ALMACENAMIENTO, "Google One", date(2026, 11, 10), Decimal("7460.05"), "ARS", MedioPago.ARQ),
        # el comercio partido en dos líneas alrededor de la fecha se junta
        (Categoria.STREAMING, "YouTube Premium", date(2026, 11, 20), Decimal("2800.00"), "ARS", MedioPago.ARQ),
    ]


def test_movimientos_que_no_cierran_con_el_saldo_dejan_una_duda():
    r = leer_texto(_texto().replace("Closing balance $20.57", "Closing balance $25.00"))
    assert [d.campo for d in r.dudas] == ["movimientos"]


def test_servicio_cobrado_en_dolares_sin_tipo_de_cambio_deja_una_duda():
    # sin cotización en el resumen no hay cómo pasarlo a pesos: no se guarda, se avisa
    r = leer_texto(_texto().replace("Anthropic - Claude", "Spotify"))
    assert [d.campo for d in r.dudas] == ["tipo_cambio"]
    assert "Spotify" not in [p.servicio.proveedor for p in r.pagos]


def test_sin_saldo_de_cierre_es_un_error():
    with pytest.raises(ValueError):
        leer_texto(_texto().replace("Closing balance $20.57", ""))


def test_reconoce_solo_su_resumen():
    doc = Documento(Path("resumen.pdf"), b"%PDF-falso")
    assert LectorTarjetaArq(extraer=lambda d: _texto()).reconoce(doc)
    assert not LectorTarjetaMercadoPago(extraer=lambda d: _texto()).reconoce(doc)
    otra = (DATOS / "tarjeta_mp_sintetica.txt").read_text(encoding="utf-8")
    assert not LectorTarjetaArq(extraer=lambda d: otra).reconoce(doc)


def test_esta_registrado():
    assert any(isinstance(l, LectorTarjetaArq) for l in LECTORES)


@pytest.mark.skipif(not REALES.is_dir(), reason="sin resúmenes reales en documentos/arq")
def test_resumenes_reales_se_leen_sin_dudas():
    # en la carpeta también están los extractos de la cuenta en pesos, que no son de este lector
    lector = LectorTarjetaArq()
    docs = documentos_de(REALES)
    assert any("Cycle End" in d.ruta.name for d in docs)
    for doc in docs:
        es_tarjeta = "Cycle End" in doc.ruta.name
        assert lector.reconoce(doc) == es_tarjeta, doc.ruta.name
        if es_tarjeta:
            assert lector.leer(doc).dudas == [], doc.ruta.name
