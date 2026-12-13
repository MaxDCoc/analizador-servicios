"""Lo que escribe la persona: montos vacíos, negativos o raros vuelven como error claro, nunca como 500."""
from decimal import Decimal as D

import pytest

from servicios.deudas import herramientas as h
from servicios.deudas.modelo import Deuda, TipoDeuda


@pytest.mark.parametrize("texto", ["-5000", "-1"])
def test_monto_negativo_se_rechaza(texto):
    with pytest.raises(ValueError, match="negativo"):
        h.monto(texto, "pago_minimo")


@pytest.mark.parametrize("texto", ["NaN", "Infinity", "1e999999999"])
def test_tasa_rara_es_error_claro(texto):
    with pytest.raises(ValueError):
        h.tasa(texto)


def test_obligatorio_vacio_es_error_claro():
    with pytest.raises(ValueError, match="monto"):
        h.monto_obligatorio("", "monto")


def test_editar_con_saldo_vacio_es_error_claro():
    d = Deuda("X", TipoDeuda.OTRA, D("100"), id=1)
    with pytest.raises(ValueError, match="saldo"):
        h.cambios_de_deuda(d, saldo="")


def test_alta_con_minimo_negativo_se_rechaza():
    with pytest.raises(ValueError, match="negativo"):
        h.nueva_deuda("X", "tarjeta", "1000", pago_minimo="-5000")
