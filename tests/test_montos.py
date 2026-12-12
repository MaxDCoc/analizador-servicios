from decimal import Decimal

import pytest

from servicios.montos import parsear_cantidad, parsear_monto


@pytest.mark.parametrize("texto,esperado", [
    ("1.234,56", Decimal("1234.56")),
    ("$ 1.234", Decimal("1234")),
    ("-500,00", Decimal("-500.00")),
    ("12345.67", Decimal("12345.67")),
    ("  $12.345.678,9 ", Decimal("12345678.9")),
    ("1050.2345", Decimal("1050.2345")),
    ("12.5", Decimal("12.5")),
    ("15000", Decimal("15000")),
])
def test_parsear_monto(texto, esperado):
    assert parsear_monto(texto) == esperado


@pytest.mark.parametrize("texto", ["abc", "1,234.56", "1.234.5", "1.23.456", "NaN", "Infinity", "1e5",
                                   "1,2,3", "", "-"])
def test_parsear_monto_invalido(texto):
    with pytest.raises(ValueError):
        parsear_monto(texto)


def test_cantidad_ambigua_no_se_adivina():
    # "12.345" en una cantidad puede ser 12345 o 12,345 m³: mejor fallar que adivinar
    with pytest.raises(ValueError):
        parsear_cantidad("12.345")
    assert parsear_cantidad("12,345") == Decimal("12.345")
    assert parsear_cantidad("185") == Decimal("185")
