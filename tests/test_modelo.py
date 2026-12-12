from datetime import date
from decimal import Decimal

import pytest

from fabricas import factura_luz, pago


def test_pago_en_dolares_se_convierte():
    p = pago("Netflix", date(2026, 3, 1), "10", moneda="USD", tipo_cambio=Decimal("1200"))
    assert p.monto_ars == Decimal("12000")


def test_pago_en_dolares_sin_tipo_de_cambio_falla():
    with pytest.raises(ValueError):
        pago("Netflix", date(2026, 3, 1), "10", moneda="USD").monto_ars


def test_fabrica_factura_suma_conceptos():
    f = factura_luz(3, kwh="200", precio_kwh="100", cargo_fijo="1000", impuestos="500")
    assert f.total == Decimal("21500")
