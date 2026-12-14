from datetime import date
from decimal import Decimal

import pytest

from servicios import operaciones
from servicios.configuracion import ruta_base, ruta_demo
from servicios.deudas import operaciones as operaciones_deudas
from servicios.demo import sembrar_demo

HOY = date(2026, 12, 14)


def test_la_demo_carga_servicios_deudas_y_presupuesto(repo):
    sembrar_demo(repo, HOY)
    assert {s["proveedor"] for s in operaciones.listar_servicios(repo)} >= {"SECHEEP", "Netflix", "Personal"}
    assert len(repo.deudas()) == 4
    assert repo.config_presupuesto().ingreso_mensual == Decimal("980000")
    assert operaciones.buscar_problemas(repo, hoy=HOY)


@pytest.mark.parametrize("hoy", [HOY, date(2027, 3, 31)])
def test_la_demo_no_inventa_periodos_raros_ni_avisos_repetidos(repo, hoy):
    sembrar_demo(repo, hoy)
    hallazgos = operaciones.buscar_problemas(repo, hoy=hoy)
    assert "periodo_irregular" not in [h.tipo for h in hallazgos]
    descripciones = [h.descripcion for h in hallazgos]
    assert len(descripciones) == len(set(descripciones)), descripciones
    assert [h.tipo for h in hallazgos if h.gravedad.value == "probable_error"] == ["cobro_duplicado"]


def test_la_demo_arma_un_plan(repo):
    sembrar_demo(repo, HOY)
    r = operaciones_deudas.plan_de_deudas(repo, hoy=HOY)
    assert r["tipo"] == "plan" and r["plan"].termina


@pytest.mark.parametrize("hoy", [date(2027, 1, 31), date(2027, 3, 31), date(2028, 2, 29), date(2026, 12, 14)])
def test_la_demo_termina_el_mes_anterior_aunque_sea_fin_de_mes_o_cambie_el_año(repo, hoy):
    sembrar_demo(repo, hoy)
    meses = operaciones.meses_con_datos(repo)
    mes_anterior = date(hoy.year - (hoy.month == 1), (hoy.month - 2) % 12 + 1, 1)
    assert meses[-1] == mes_anterior
    assert len(meses) == 5


def test_la_demo_trae_vencimientos_proximos(repo):
    sembrar_demo(repo, HOY)
    assert operaciones_deudas.vencimientos(repo, hoy=HOY, dias=15)


def test_la_demo_nunca_cae_en_la_base_real(monkeypatch, tmp_path):
    monkeypatch.setenv("SERVICIOS_DB", str(tmp_path / "servicios.db"))
    assert ruta_demo() == tmp_path / "demo.db"
    monkeypatch.delenv("SERVICIOS_DB")
    assert ruta_demo() != ruta_base()
    assert ruta_demo().parent == ruta_base().parent and ruta_demo().name == "demo.db"


@pytest.mark.parametrize("nombre", ["demo.db", "Demo.db", "DEMO.DB"])
def test_la_demo_no_pisa_una_base_real_llamada_demo_en_otra_mayuscula(monkeypatch, tmp_path, nombre):
    monkeypatch.setenv("SERVICIOS_DB", str(tmp_path / nombre))
    assert ruta_demo().name.casefold() != nombre.casefold()
