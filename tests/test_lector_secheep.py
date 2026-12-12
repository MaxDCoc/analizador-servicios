from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from servicios.fuentes.archivo import Documento, documentos_de
from servicios.lectores import LECTORES
from servicios.lectores.secheep import LectorSecheep, leer_texto
from servicios.modelo import Categoria, Lectura, TipoConcepto

DATOS = Path(__file__).parent / "datos"
REALES = Path(__file__).parent.parent / "documentos" / "secheep"


def _texto() -> str:
    return (DATOS / "secheep_sintetica.txt").read_text(encoding="utf-8")


def test_lee_la_cabecera_de_la_boleta():
    r = leer_texto(_texto())
    [f] = r.facturas
    assert r.dudas == []
    assert (f.servicio.categoria, f.servicio.proveedor, f.servicio.cuenta) == (Categoria.LUZ, "SECHEEP", "999999 000001")
    # el período va del día siguiente a la lectura anterior hasta la lectura actual
    assert (f.periodo_desde, f.periodo_hasta) == (date(2026, 8, 19), date(2026, 9, 17))
    assert (f.emision, f.vencimiento) == (date(2026, 9, 20), date(2026, 10, 5))
    assert f.total == Decimal("34312.00")
    assert f.lectura == Lectura.REAL
    assert (f.consumo.cantidad, f.consumo.unidad) == (Decimal("180"), "kWh")
    assert (f.consumo.lectura_anterior, f.consumo.lectura_actual) == (Decimal("10000"), Decimal("10180"))


def test_lee_los_conceptos_con_su_tipo():
    [f] = leer_texto(_texto()).facturas
    assert [(c.descripcion, c.tipo, c.monto) for c in f.conceptos] == [
        ("CARGO FIJO", TipoConcepto.CARGO_FIJO, Decimal("3800.00")),
        ("CONSUMO PRIMER RANGO", TipoConcepto.CONSUMO, Decimal("4750.00")),
        ("CONSUMO SEGUNDO RANGO", TipoConcepto.CONSUMO, Decimal("11500.00")),
        ("CONSUMO TERCER RANGO", TipoConcepto.CONSUMO, Decimal("5100.00")),
        ("CARGO OBRAS MAT - DTO 2634Y366", TipoConcepto.ADICIONAL, Decimal("1700.00")),
        ("CARGO ENER MANT EXP A°P L.3052", TipoConcepto.ADICIONAL, Decimal("2200.00")),
        ("IVA S/ ENE MANT EXP A°P L.3052", TipoConcepto.IMPUESTO, Decimal("462.00")),
        ("INTERESES", TipoConcepto.RECARGO, Decimal("500.00")),
        ("DEV. VAD DEC.N°2380/2026", TipoConcepto.BONIFICACION, Decimal("-800.00")),
        ("SUB. PROV. MEM DEC.N°2380/2026", TipoConcepto.SUBSIDIO, Decimal("-500.00")),
        ("I.V.A. - 21 %", TipoConcepto.IMPUESTO, Decimal("5600.00")),
    ]


def test_cargo_sin_formula_de_prorrateo():
    texto = _texto().replace("0001 CARGO FIJO 4000.0000*0.500000+3600.0000*0.500000+ 3800.00",
                             "0001 CARGO FIJO 3800.00")
    [f] = leer_texto(texto).facturas
    assert (f.conceptos[0].descripcion, f.conceptos[0].monto) == ("CARGO FIJO", Decimal("3800.00"))


def test_conceptos_que_no_suman_el_total_dejan_una_duda():
    r = leer_texto(_texto().replace("$ 34,312.00", "$ 34,999.00"))
    assert [d.campo for d in r.dudas] == ["total"]


def test_consumo_informado_distinto_de_las_lecturas_deja_una_duda():
    r = leer_texto(_texto().replace("Kwh 180.00 200.00", "Kwh 181.00 200.00"))
    assert [d.campo for d in r.dudas] == ["consumo"]


def test_codigo_de_lectura_desconocido_se_toma_como_estimada_con_duda():
    texto = _texto().replace("1 Lectura 17/09/26", "1 Estimado 17/09/26")
    r = leer_texto(texto)
    assert r.facturas[0].lectura == Lectura.ESTIMADA
    assert [d.campo for d in r.dudas] == ["lectura"]


@pytest.mark.parametrize("quitar", ["Vencimiento: 05/10/26", "Fecha Emisión: 20/09/26",
                                    "1° Vto $ 34,312.00", "1234567 1 Lectura 18/08/26 10000.00"])
def test_falta_un_dato_obligatorio_es_un_error(quitar):
    with pytest.raises(ValueError):
        leer_texto(_texto().replace(quitar, ""))


def _doc(nombre: str) -> Documento:
    return Documento(Path(nombre), b"%PDF-falso")


def test_reconoce_solo_pdf_de_secheep():
    lector = LectorSecheep(extraer=lambda doc: _texto())
    assert lector.reconoce(_doc("boleta.pdf"))
    assert not lector.reconoce(_doc("boleta.json"))
    assert not LectorSecheep(extraer=lambda doc: "Claro Argentina").reconoce(_doc("otra.pdf"))


def test_esta_registrado():
    assert any(isinstance(l, LectorSecheep) for l in LECTORES)


@pytest.mark.skipif(not REALES.is_dir(), reason="sin boletas reales en documentos/secheep (no se suben al repo)")
def test_boletas_reales_se_leen_sin_dudas():
    docs = documentos_de(REALES)
    assert docs
    lector = LectorSecheep()
    facturas = []
    for doc in docs:
        assert lector.reconoce(doc), doc.ruta.name
        r = lector.leer(doc)
        assert r.dudas == [], (doc.ruta.name, r.dudas)
        facturas += r.facturas
    facturas.sort(key=lambda f: f.periodo_desde)
    for anterior, actual in zip(facturas, facturas[1:]):
        assert (actual.periodo_desde - anterior.periodo_hasta).days == 1
