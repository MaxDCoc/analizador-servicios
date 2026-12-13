from datetime import date
from decimal import Decimal as D

from servicios.deudas.desde_resumen import actualizar_deuda_desde_resumen
from servicios.deudas.modelo import OrigenDeuda, OrigenTasa, TipoDeuda
from servicios.lectores.base import ResumenTarjeta


def resumen(cierre, total, minimo="1000", **extra):
    return ResumenTarjeta("Tarjeta Brubank", cierre, date(cierre.year, cierre.month, 9),
                          D(total), D(minimo), tna=D("0.7"), **extra)


def test_primer_resumen_crea_la_deuda(repo):
    avisos = actualizar_deuda_desde_resumen(repo, resumen(date(2026, 11, 1), "30000",
                                                          cuotas_a_vencer=((date(2026, 12, 1), D("20000")),)))
    [d] = repo.deudas()
    assert d.nombre == "Tarjeta Brubank" and d.tipo is TipoDeuda.TARJETA and d.origen is OrigenDeuda.RESUMEN
    assert d.saldo == D("30000") and d.pago_minimo == D("1000") and d.tna == D("0.7")
    assert d.tasa_origen is OrigenTasa.RESUMEN and d.dia_vencimiento == 9
    assert d.actualizada == date(2026, 11, 1)
    assert d.cargos_futuros == ((date(2026, 12, 1), D("20000")),)
    assert avisos == []


def test_resumen_nuevo_actualiza_y_uno_viejo_no_pisa(repo):
    actualizar_deuda_desde_resumen(repo, resumen(date(2026, 11, 1), "30000"))
    actualizar_deuda_desde_resumen(repo, resumen(date(2026, 12, 1), "25000"))
    actualizar_deuda_desde_resumen(repo, resumen(date(2026, 10, 1), "99999"))
    [d] = repo.deudas()
    assert d.saldo == D("25000") and d.actualizada == date(2026, 12, 1)


def test_total_en_cero_la_marca_pagada_y_con_saldo_la_reabre(repo):
    actualizar_deuda_desde_resumen(repo, resumen(date(2026, 11, 1), "30000"))
    actualizar_deuda_desde_resumen(repo, resumen(date(2026, 12, 1), "0", minimo="0"))
    assert repo.deudas() == []
    actualizar_deuda_desde_resumen(repo, resumen(date(2027, 1, 1), "5000"))
    [d] = repo.deudas()
    assert d.saldo == D("5000") and d.pagada is None


def test_lo_que_esta_en_dolares_se_avisa(repo):
    avisos = actualizar_deuda_desde_resumen(repo, resumen(date(2026, 11, 1), "30000", total_usd=D("12.5")))
    assert len(avisos) == 1 and "US$" in avisos[0].motivo


def test_la_carga_de_un_resumen_crea_la_deuda(repo):
    from pathlib import Path

    from servicios.carga import cargar
    from servicios.fuentes.archivo import Documento
    from servicios.lectores.brubank import LectorTarjetaBrubank

    texto = (Path(__file__).parent / "datos" / "brubank_tarjeta_sintetica.txt").read_text(encoding="utf-8")
    r = cargar(Documento(Path("resumen.pdf"), b"%PDF-x"), repo, [LectorTarjetaBrubank(extraer=lambda d: texto)])
    assert r.estado == "cargado" and r.deudas == 1
    assert repo.deuda_de_acreedor("Tarjeta Brubank").saldo == D("30000.00")
