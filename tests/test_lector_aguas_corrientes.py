from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from servicios.fuentes.archivo import Documento, documentos_de
from servicios.lectores import LECTORES
from servicios.lectores.aguas_corrientes import LectorAguasCorrientes, leer_texto
from servicios.modelo import Categoria, Lectura, TipoConcepto

DATOS = Path(__file__).parent / "datos"
REALES = Path(__file__).parent.parent / "documentos" / "aguas-de-corrientes"


def _texto() -> str:
    return (DATOS / "aguas_corrientes_sintetica.txt").read_text(encoding="utf-8")


def test_lee_la_cabecera_de_la_boleta():
    r = leer_texto(_texto())
    [f] = r.facturas
    assert r.dudas == []
    assert (f.servicio.categoria, f.servicio.proveedor, f.servicio.cuenta) == (
        Categoria.AGUA, "Aguas de Corrientes", "99999999")
    # se factura por mes calendario, aunque el medidor se lee cada dos meses
    assert (f.periodo_desde, f.periodo_hasta) == (date(2026, 10, 1), date(2026, 10, 31))
    assert (f.emision, f.vencimiento) == (date(2026, 10, 16), date(2026, 11, 3))
    assert f.total == Decimal("24880.78")
    assert f.lectura == Lectura.REAL
    assert (f.consumo.cantidad, f.consumo.unidad) == (Decimal("8.0"), "m3")
    assert (f.consumo.lectura_anterior, f.consumo.lectura_actual) == (Decimal("1474"), Decimal("1490"))


def test_lee_los_conceptos_con_su_tipo():
    [f] = leer_texto(_texto()).facturas
    assert [(c.descripcion, c.tipo, c.monto) for c in f.conceptos] == [
        ("Cargo Fijo", TipoConcepto.CARGO_FIJO, Decimal("3790.62")),
        ("Consumo", TipoConcepto.CONSUMO, Decimal("10108.84")),
        ("Servicio Cloacal", TipoConcepto.CONSUMO, Decimal("10108.85")),
        ("Ord.Munic.N.2226/24", TipoConcepto.IMPUESTO, Decimal("416.67")),
        ("Ord.Munc.2289/25", TipoConcepto.IMPUESTO, Decimal("455.80")),
    ]


def test_mes_sin_lectura_nueva_se_toma_como_estimado():
    # la boleta de noviembre repite la lectura de octubre
    r = leer_texto(_texto().replace("16/10/2026 OCT-2026", "11/11/2026 NOV-2026"))
    assert r.facturas[0].lectura == Lectura.ESTIMADA
    assert (r.facturas[0].periodo_desde, r.facturas[0].periodo_hasta) == (date(2026, 11, 1), date(2026, 11, 30))
    assert r.dudas == []


def test_deuda_vencida_no_se_suma_como_concepto():
    texto = _texto().replace("FECHA COMPROBANTE MONTO", "FECHA COMPROBANTE MONTO\n03/09/2026 FC-0005-00000000 $24.880,78")
    [f] = leer_texto(texto).facturas
    assert len(f.conceptos) == 5


def test_conceptos_que_no_suman_el_total_dejan_una_duda():
    r = leer_texto(_texto().replace("03/11/2026 24.880,78", "03/11/2026 25.000,00"))
    assert [d.campo for d in r.dudas] == ["total"]


@pytest.mark.parametrize("quitar", ["03/11/2026 24.880,78", "16/10/2026 OCT-2026", "Ultima lectura: 1490",
                                    "ZNIF-110000010-0099999999"])
def test_falta_un_dato_obligatorio_es_un_error(quitar):
    with pytest.raises(ValueError):
        leer_texto(_texto().replace(quitar, ""))


def test_reconoce_solo_pdf_de_aguas_de_corrientes():
    doc = Documento(Path("boleta.pdf"), b"%PDF-falso")
    assert LectorAguasCorrientes(extraer=lambda d: _texto()).reconoce(doc)
    assert not LectorAguasCorrientes(extraer=lambda d: "SECHEEP").reconoce(doc)
    assert not LectorAguasCorrientes(extraer=lambda d: _texto()).reconoce(Documento(Path("x.json"), b"{}"))


def test_esta_registrado():
    assert any(isinstance(l, LectorAguasCorrientes) for l in LECTORES)


@pytest.mark.skipif(not REALES.is_dir(), reason="sin boletas reales en documentos/aguas-de-corrientes")
def test_boletas_reales_se_leen_sin_dudas():
    lector = LectorAguasCorrientes()
    facturas = []
    for doc in documentos_de(REALES):
        assert lector.reconoce(doc), doc.ruta.name
        r = lector.leer(doc)
        assert r.dudas == [], (doc.ruta.name, r.dudas)
        facturas += r.facturas
    assert facturas
    facturas.sort(key=lambda f: f.periodo_desde)
    for anterior, actual in zip(facturas, facturas[1:]):
        assert (actual.periodo_desde - anterior.periodo_hasta).days == 1
