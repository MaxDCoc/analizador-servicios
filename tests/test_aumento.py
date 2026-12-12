from dataclasses import replace
from datetime import date
from decimal import Decimal

from fabricas import factura_luz, pago
from servicios.analisis.aumento import explicar_aumento_factura, explicar_aumento_pago
from servicios.modelo import Categoria, Concepto, Servicio, TipoConcepto


def test_separa_consumo_y_precio():
    a = factura_luz(2, kwh="200", precio_kwh="100")
    b = factura_luz(3, kwh="250", precio_kwh="120")
    e = explicar_aumento_factura(a, b)
    assert e.diferencia == Decimal("10000")
    assert e.componentes["efecto_consumo"] == Decimal("5000")
    assert e.componentes["efecto_precio"] == Decimal("5000")
    assert sum(e.componentes.values()) == e.diferencia


def test_consumo_anterior_cero_no_divide_por_cero():
    e = explicar_aumento_factura(factura_luz(2, kwh="0", precio_kwh="100"),
                                 factura_luz(3, kwh="100", precio_kwh="100"))
    assert e.componentes["efecto_consumo"] == Decimal("10000")
    assert e.componentes["efecto_precio"] == Decimal("0")
    assert sum(e.componentes.values()) == e.diferencia


def test_cargos_fijos_e_impuestos():
    e = explicar_aumento_factura(factura_luz(2, kwh="200", precio_kwh="100", cargo_fijo="1000", impuestos="500"),
                                 factura_luz(3, kwh="200", precio_kwh="100", cargo_fijo="1500", impuestos="700"))
    assert e.componentes["cargos_fijos"] == Decimal("500")
    assert e.componentes["impuestos"] == Decimal("200")
    assert e.componentes["efecto_consumo"] == e.componentes["efecto_precio"] == Decimal("0")


def test_concepto_nuevo_se_separa():
    a = factura_luz(2, kwh="200", precio_kwh="100")
    b = factura_luz(3, kwh="200", precio_kwh="100")
    recargo = Concepto("Recargo por mora", TipoConcepto.RECARGO, Decimal("800"))
    b = replace(b, conceptos=b.conceptos + (recargo,), total=b.total + Decimal("800"))
    e = explicar_aumento_factura(a, b)
    assert e.conceptos_nuevos == [recargo]
    assert e.componentes["conceptos_nuevos"] == Decimal("800")
    assert sum(e.componentes.values()) == e.diferencia


def test_descripcion_con_tildes_y_espacios_es_el_mismo_concepto():
    a = factura_luz(2, kwh="200", precio_kwh="100")
    b = factura_luz(3, kwh="200", precio_kwh="100")
    b = replace(b, conceptos=tuple(replace(c, descripcion="  CARGO   fijo ") if c.tipo == TipoConcepto.CARGO_FIJO
                                   else c for c in b.conceptos))
    assert explicar_aumento_factura(a, b).conceptos_nuevos == []


def test_factura_sin_consumo_va_a_otros():
    internet = Servicio(Categoria.INTERNET, "Claro")

    def claro(mes, abono, prime):
        f = factura_luz(mes, kwh="0", precio_kwh="0", servicio=internet, consumo=None)
        conceptos = (Concepto("Abono internet", TipoConcepto.CONSUMO, Decimal(abono)),
                     Concepto("Prime Video", TipoConcepto.ADICIONAL, Decimal(prime)))
        return replace(f, conceptos=conceptos, total=Decimal(abono) + Decimal(prime))

    e = explicar_aumento_factura(claro(2, "20000", "3000"), claro(3, "24000", "3500"))
    assert e.componentes["efecto_consumo"] == e.componentes["efecto_precio"] == Decimal("0")
    assert e.componentes["otros"] == Decimal("4500")
    assert sum(e.componentes.values()) == e.diferencia


def test_pago_en_dolares_separa_precio_y_tipo_de_cambio():
    a = pago("Netflix", date(2026, 2, 1), "10", moneda="USD", tipo_cambio=Decimal("1000"))
    b = pago("Netflix", date(2026, 3, 1), "12", moneda="USD", tipo_cambio=Decimal("1100"))
    e = explicar_aumento_pago(a, b)
    assert (e.efecto_precio, e.efecto_tipo_cambio) == (Decimal("2000"), Decimal("1200"))
    assert e.efecto_precio + e.efecto_tipo_cambio == e.diferencia


def test_pago_en_pesos_no_tiene_efecto_tipo_de_cambio():
    e = explicar_aumento_pago(pago("Movistar", date(2026, 2, 10), "15000"),
                              pago("Movistar", date(2026, 3, 10), "18000"))
    assert (e.diferencia, e.efecto_precio, e.efecto_tipo_cambio) == (Decimal("3000"), Decimal("3000"), Decimal("0"))
