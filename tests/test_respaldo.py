import sqlite3
from datetime import date

import pytest
from fastapi.testclient import TestClient

from fabricas import factura_luz, pago
from servicios.modelo import Categoria
from servicios.repositorio import Repositorio
from servicios.web import crear_app

NO_ES_COPIA = "Ese archivo no es una copia de Cuentas claras."


@pytest.fixture
def cliente(repo):
    return TestClient(crear_app(repo, hoy=date(2026, 12, 12)), base_url="http://127.0.0.1:8765")


def _sqlite(ruta, *tablas):
    con = sqlite3.connect(ruta)
    for t in tablas:
        con.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY)")
    con.commit()
    con.close()
    return ruta.read_bytes()


def _subir(cliente, contenido, **kw):
    return cliente.post("/api/respaldo", files={"archivo": ("copia.db", contenido, "application/octet-stream")}, **kw)


def _previas(repo):
    return sorted(repo.ruta.parent.glob("servicios.antes-de-restaurar*.db"))


def test_la_copia_descargada_tiene_los_mismos_datos(cliente, repo, tmp_path):
    repo.guardar_factura(factura_luz(9, "300", "100"))
    r = cliente.get("/api/respaldo")
    assert r.status_code == 200
    assert "cuentas-claras-2026-12-12.db" in r.headers["content-disposition"]
    copia = tmp_path / "bajada.db"
    copia.write_bytes(r.content)
    assert [s.proveedor for s in Repositorio(copia).servicios()] == ["SECHEEP"]


def test_restaurar_reemplaza_los_datos_y_guarda_los_anteriores(cliente, repo, tmp_path):
    otra = Repositorio(tmp_path / "otra" / "otra.db")
    otra.guardar_factura(factura_luz(9, "300", "100"))
    repo.guardar_pago(pago("Netflix", date(2026, 10, 2), "10000", Categoria.STREAMING))

    r = _subir(cliente, (tmp_path / "otra" / "otra.db").read_bytes())

    assert r.status_code == 200 and r.json() == {"restaurado": True}
    assert [s.proveedor for s in repo.servicios()] == ["SECHEEP"]
    assert [s.proveedor for s in Repositorio(_previas(repo)[0]).servicios()] == ["Netflix"]


@pytest.mark.parametrize("cual", ["vacio", "texto", "otro_programa", "mismos_nombres_otras_columnas"])
def test_restaurar_algo_que_no_es_una_copia_no_toca_nada(cliente, repo, tmp_path, cual):
    repo.guardar_pago(pago("Netflix", date(2026, 10, 2), "10000", Categoria.STREAMING))
    contenido = {"vacio": lambda: b"", "texto": lambda: b"hola, esto no es una base",
                 "otro_programa": lambda: _sqlite(tmp_path / "notas.db", "notas"),
                 "mismos_nombres_otras_columnas": lambda: _sqlite(tmp_path / "x.db", "servicios", "facturas", "pagos"),
                 }[cual]()

    r = _subir(cliente, contenido)

    assert r.status_code == 400 and r.json()["error"] == NO_ES_COPIA
    assert [s.proveedor for s in repo.servicios()] == ["Netflix"]
    assert _previas(repo) == []


def test_restaurar_una_copia_sin_tablas_de_deudas_deja_el_panel_andando(cliente, repo, tmp_path):
    ruta = tmp_path / "vieja" / "vieja.db"
    Repositorio(ruta).guardar_factura(factura_luz(9, "300", "100"))
    con = sqlite3.connect(ruta)
    for t in ("deudas", "presupuesto", "gastos_presupuesto", "plan_guardado"):
        con.execute(f"DROP TABLE {t}")
    con.commit()
    con.close()
    assert _subir(cliente, ruta.read_bytes()).status_code == 200
    assert [s.proveedor for s in repo.servicios()] == ["SECHEEP"]
    assert cliente.get("/api/deudas").status_code == 200
    assert cliente.get("/api/presupuesto").status_code == 200


def test_restaurar_un_archivo_demasiado_grande_se_rechaza(cliente, repo, monkeypatch):
    monkeypatch.setattr("servicios.web.LIMITE_RESPALDO", 10)
    r = _subir(cliente, b"x" * 11)
    assert r.status_code == 400 and "grande" in r.json()["error"]


def test_el_modo_dice_si_es_demo(repo):
    assert TestClient(crear_app(repo, demo=True), base_url="http://127.0.0.1").get("/api/modo").json() == {"demo": True}
    assert TestClient(crear_app(repo), base_url="http://127.0.0.1").get("/api/modo").json() == {"demo": False}


def test_restaurar_dos_veces_guarda_las_dos_copias_previas(cliente, repo, tmp_path):
    repo.guardar_pago(pago("Netflix", date(2026, 10, 2), "10000", Categoria.STREAMING))
    a = Repositorio(tmp_path / "a" / "a.db")
    a.guardar_factura(factura_luz(9, "300", "100"))
    b = Repositorio(tmp_path / "b" / "b.db")
    b.guardar_pago(pago("Spotify", date(2026, 10, 3), "5000", Categoria.STREAMING))

    assert _subir(cliente, (tmp_path / "a" / "a.db").read_bytes()).status_code == 200
    assert _subir(cliente, (tmp_path / "b" / "b.db").read_bytes()).status_code == 200

    guardadas = {s.proveedor for p in _previas(repo) for s in Repositorio(p).servicios()}
    assert guardadas == {"Netflix", "SECHEEP"}


def test_una_pagina_ajena_no_puede_restaurar(cliente, repo, tmp_path):
    repo.guardar_pago(pago("Netflix", date(2026, 10, 2), "10000", Categoria.STREAMING))
    otra = Repositorio(tmp_path / "otra" / "otra.db")
    otra.guardar_factura(factura_luz(9, "300", "100"))

    r = _subir(cliente, (tmp_path / "otra" / "otra.db").read_bytes(), headers={"Origin": "https://ajena.example"})

    assert r.status_code == 403
    assert [s.proveedor for s in repo.servicios()] == ["Netflix"]
    assert _previas(repo) == []


def test_el_panel_mismo_puede_restaurar(cliente, repo, tmp_path):
    Repositorio(tmp_path / "otra" / "otra.db").guardar_factura(factura_luz(9, "300", "100"))
    for origen in ("http://127.0.0.1:8765", "http://localhost:5173"):
        r = _subir(cliente, (tmp_path / "otra" / "otra.db").read_bytes(), headers={"Origin": origen})
        assert r.status_code == 200, origen


def test_un_nombre_de_sitio_ajeno_no_puede_descargar_la_copia(cliente):
    assert cliente.get("/api/respaldo", headers={"Host": "ajeno.example"}).status_code == 400
