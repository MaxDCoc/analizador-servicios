import sqlite3
from datetime import date
from decimal import Decimal as D

import pytest

from servicios.deudas.modelo import Deuda, OrigenDeuda, OrigenTasa, TipoDeuda
from servicios.repositorio import Repositorio


def completa() -> Deuda:
    return Deuda("Tarjeta Brubank", TipoDeuda.TARJETA, D("58210.5"), tna=D("0.72"), tem=D("0.057"),
                 tasa_origen=OrigenTasa.RESUMEN, pago_minimo=D("11900"), dia_vencimiento=9,
                 tna_punitoria=D("0.35"), origen=OrigenDeuda.RESUMEN, acreedor="Tarjeta Brubank",
                 actualizada=date(2026, 11, 1), cargos_futuros=((date(2026, 12, 1), D("20000")),))


def test_deuda_ida_y_vuelta(repo):
    guardada = repo.guardar_deuda(completa())
    assert guardada.id is not None
    assert repo.deuda(guardada.id) == guardada
    assert repo.deudas() == [guardada]


def test_editar_una_deuda(repo):
    d = repo.guardar_deuda(Deuda("Tío", TipoDeuda.OTRA, D("1000")))
    repo.guardar_deuda(Deuda("Tío Carlos", TipoDeuda.OTRA, D("800"), id=d.id))
    assert repo.deuda(d.id).nombre == "Tío Carlos" and repo.deuda(d.id).saldo == D("800")


def test_editar_una_que_no_existe_es_error(repo):
    with pytest.raises(KeyError):
        repo.guardar_deuda(Deuda("X", TipoDeuda.OTRA, D("1"), id=99))
    with pytest.raises(KeyError):
        repo.deuda(99)


def test_pagadas_quedan_fuera_salvo_que_se_pidan(repo):
    d = repo.guardar_deuda(Deuda("Tío", TipoDeuda.OTRA, D("1000")))
    repo.marcar_deuda_pagada(d.id, date(2026, 12, 12))
    assert repo.deudas() == []
    assert repo.deudas(incluir_pagadas=True)[0].pagada == date(2026, 12, 12)


def test_otro_usuario_no_las_ve(tmp_path):
    a = Repositorio(tmp_path / "x.db", usuario_id=1)
    b = Repositorio(tmp_path / "x.db", usuario_id=2)
    d = a.guardar_deuda(Deuda("Tío", TipoDeuda.OTRA, D("1000")))
    assert b.deudas() == []
    with pytest.raises(KeyError):
        b.deuda(d.id)


def test_deuda_de_acreedor(repo):
    repo.guardar_deuda(completa())
    assert repo.deuda_de_acreedor("Tarjeta Brubank").saldo == D("58210.5")
    assert repo.deuda_de_acreedor("Otra") is None


def test_base_vieja_sin_tabla_la_crea(tmp_path):
    ruta = tmp_path / "vieja.db"
    sqlite3.connect(ruta).execute("CREATE TABLE servicios (id INTEGER PRIMARY KEY)").connection.commit()
    assert Repositorio(ruta).deudas() == []


def test_plan_guardado(repo):
    assert repo.plan_guardado() is None
    repo.guardar_plan("avalancha", D("70000"), date(2027, 3, 1))
    repo.guardar_plan("bola_de_nieve", D("80000"), date(2027, 2, 1))
    assert repo.plan_guardado() == {"metodo": "bola_de_nieve", "monto": D("80000"), "fecha_fin": date(2027, 2, 1)}
