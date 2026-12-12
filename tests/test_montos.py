from decimal import Decimal

import pytest

from servicios.montos import parsear_monto


@pytest.mark.parametrize("texto,esperado", [
    ("1.234,56", Decimal("1234.56")),
    ("$ 1.234", Decimal("1234")),
    ("-500,00", Decimal("-500.00")),
    ("12345.67", Decimal("12345.67")),
    ("  $12.345.678,9 ", Decimal("12345678.9")),
])
def test_parsear_monto(texto, esperado):
    assert parsear_monto(texto) == esperado


def test_parsear_monto_invalido():
    with pytest.raises(ValueError):
        parsear_monto("abc")
