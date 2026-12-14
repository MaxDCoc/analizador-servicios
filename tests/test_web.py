from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fabricas import factura_luz, pago
from servicios.modelo import Categoria
from servicios.web import crear_app

DATOS = Path(__file__).parent / "datos"


@pytest.fixture
def cliente(repo):
    return TestClient(crear_app(repo, hoy=date(2026, 12, 12)), base_url="http://127.0.0.1")


def _con_datos(repo):
    repo.guardar_factura(factura_luz(9, "300", "100"))
    repo.guardar_factura(factura_luz(11, "300", "150"))
    repo.guardar_pago(pago("Netflix", date(2026, 10, 2), "10000", Categoria.STREAMING))
    repo.guardar_pago(pago("Netflix", date(2026, 11, 2), "12000", Categoria.STREAMING))


def test_servicios_con_su_ultimo_monto(cliente, repo):
    _con_datos(repo)
    servicios = {s["proveedor"]: s for s in cliente.get("/api/servicios").json()["servicios"]}
    assert servicios["SECHEEP"]["ultimo_monto"] == "46000"
    assert servicios["Netflix"]["ultimo_monto"] == "12000"
    assert servicios["Netflix"]["pagos"] == 2


def test_meses_cubre_del_primero_al_ultimo_aunque_alguno_no_tenga_datos(cliente, repo):
    _con_datos(repo)
    meses = cliente.get("/api/meses").json()["meses"]
    assert [m["mes"] for m in meses] == ["2026-09", "2026-10", "2026-11"]
    assert meses[0]["por_categoria"] == {"luz": "31000"} and meses[0]["total"] == "31000"
    assert meses[1]["por_categoria"] == {"streaming": "10000"}
    assert meses[2]["total"] == "58000"


def test_meses_sin_datos_es_una_lista_vacia(cliente):
    assert cliente.get("/api/meses").json() == {"meses": []}


def test_historial_y_aumento_de_un_servicio(cliente, repo):
    _con_datos(repo)
    netflix = next(s for s in cliente.get("/api/servicios").json()["servicios"] if s["proveedor"] == "Netflix")
    h = cliente.get(f"/api/servicios/{netflix['id']}").json()
    assert [p["monto"] for p in h["pagos"]] == ["10000", "12000"]
    a = cliente.get(f"/api/servicios/{netflix['id']}/aumento").json()
    assert a["tipo"] == "pago" and a["diferencia"] == "2000"


def test_servicio_inexistente_es_404(cliente):
    r = cliente.get("/api/servicios/99")
    assert r.status_code == 404 and "99" in r.json()["error"]


def test_hallazgos_se_listan_y_se_descartan(cliente, repo):
    _con_datos(repo)
    for ref in ("op1", "op2"):  # dos cobros iguales el mismo día, cada uno con su número de operación
        repo.guardar_pago(pago("Movistar", date(2026, 11, 15), "6000", Categoria.CELULAR, referencia=ref))
    hallazgos = cliente.get("/api/hallazgos").json()["hallazgos"]
    duplicado = next(h for h in hallazgos if h["tipo"] == "cobro_duplicado")
    r = cliente.post(f"/api/hallazgos/{duplicado['id']}", json={"estado": "descartado"})
    assert r.json() == {"id": duplicado["id"], "estado": "descartado"}
    assert duplicado["id"] not in [h["id"] for h in cliente.get("/api/hallazgos").json()["hallazgos"]]


def test_estado_invalido_es_400(cliente):
    assert cliente.post("/api/hallazgos/1", json={"estado": "borrado"}).status_code == 400


def test_subir_documentos_los_carga_sin_guardarlos_en_disco(cliente, repo):
    contenido = (DATOS / "luz_marzo.json").read_bytes()
    r = cliente.post("/api/documentos", files=[("archivos", ("luz_marzo.json", contenido, "application/json")),
                                              ("archivos", ("nota.txt", b"hola", "text/plain"))])
    assert [x["estado"] for x in r.json()["resultados"]] == ["cargado", "sin_lector"]
    assert repo.facturas()
    # el mismo archivo otra vez no se duplica
    r = cliente.post("/api/documentos", files=[("archivos", ("luz_marzo.json", contenido, "application/json"))])
    assert r.json()["resultados"][0]["estado"] == "ya_cargado"


def test_deudas_presupuesto_y_plan(cliente):
    d = cliente.post("/api/deudas", json={"nombre": "Tarjeta X", "tipo": "tarjeta", "saldo": "100.000",
                                          "tna": "83", "pago_minimo": "20.000", "dia_vencimiento": 10}).json()
    assert d["tna"] == "0.83"
    assert cliente.put("/api/presupuesto", json={"ingreso_mensual": "60000", "colchon_mensual": "0"}).json()["disponible"] == "60000"
    plan = cliente.get("/api/plan").json()
    assert plan["tipo"] == "plan" and plan["plan"]["meses"] == 2
    assert cliente.get("/api/plan", params={"monto_mensual": "5000"}).json()["tipo"] == "no_alcanza"
    si = cliente.get("/api/plan/que_pasa_si", params={"monto_mensual": "30000", "pago_unico": "20000"}).json()
    assert float(si["intereses_menos"]) > 0
    assert cliente.post("/api/plan", json={"monto": "60000"}).json()["guardado"]
    v = cliente.get("/api/vencimientos", params={"dias": 30}).json()["vencimientos"]
    assert (v[0]["que"], v[0]["fecha"]) == ("Tarjeta X", "2027-01-10")
    assert "$ 9.000" in cliente.get(f"/api/deudas/{d['id']}/carta", params={"cuota": "9000"}).json()["carta"]
    r = cliente.post(f"/api/deudas/{d['id']}/pagada", json={"pagada": True}).json()
    assert r["progreso"]["cerradas"] == 1


def test_deudas_con_errores(cliente):
    assert cliente.post("/api/deudas", json={"nombre": "X", "tipo": "hipoteca", "saldo": "1"}).status_code == 400
    assert cliente.patch("/api/deudas/99", json={"saldo": "1"}).status_code == 404
    assert cliente.get("/api/plan").status_code == 400
    assert cliente.delete("/api/presupuesto/gastos/5").status_code == 404
