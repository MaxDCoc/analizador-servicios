import json
from decimal import Decimal
from pathlib import Path

import pytest
from mcp import Client

from servicios.server_mcp import crear_server

DATOS = Path(__file__).parent / "datos"

HERRAMIENTAS = {"cargar_documento", "cargar_carpeta", "cargar_correo", "agregar_gasto_manual", "listar_servicios",
                "historial", "explicar_aumento", "buscar_problemas", "evidencia_hallazgo",
                "marcar_hallazgo", "resumen_mensual",
                "listar_deudas", "agregar_deuda", "editar_deuda", "marcar_deuda_pagada", "ver_presupuesto",
                "configurar_presupuesto", "agregar_gasto", "quitar_gasto", "plan_de_deudas", "seguir_plan",
                "que_pasa_si", "suscripciones_vs_deudas", "carta_para_negociar", "vencimientos", "avisos_de_deudas"}


pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def cliente(repo):
    async with Client(crear_server(repo, nivel_subsidio="N2")) as c:
        yield c


async def llamar(cliente, herramienta, **args):
    r = await cliente.call_tool(herramienta, args)
    assert not r.is_error, r.content
    return json.loads(r.content[0].text)


def _luz(carpeta: Path, mes: int, energia: str, total: str):
    datos = json.loads((DATOS / "luz_marzo.json").read_text(encoding="utf-8"))
    f = datos["facturas"][0]
    f["periodo_desde"], f["periodo_hasta"] = f"2026-{mes:02d}-01", f"2026-{mes:02d}-28"
    f["emision"], f["vencimiento"] = f"2026-{mes + 1:02d}-05", f"2026-{mes + 1:02d}-15"
    f["conceptos"][0]["monto"], f["total"] = energia, total
    (carpeta / f"luz_{mes:02d}.json").write_text(json.dumps(datos), encoding="utf-8")


def _sin_floats(valor) -> bool:
    if isinstance(valor, float):
        return False
    if isinstance(valor, dict):
        return all(_sin_floats(v) for v in valor.values())
    if isinstance(valor, list):
        return all(_sin_floats(v) for v in valor)
    return True


async def test_lista_las_once_herramientas(cliente):
    nombres = {t.name for t in (await cliente.list_tools()).tools}
    assert nombres == HERRAMIENTAS


async def test_cada_herramienta_tiene_descripcion(cliente):
    assert all(t.description for t in (await cliente.list_tools()).tools)


async def test_cargar_y_explicar(cliente, tmp_path):
    _luz(tmp_path, 2, "20.000,00", "21.500,00")
    _luz(tmp_path, 3, "26.000,00", "27.500,00")
    carga = await llamar(cliente, "cargar_carpeta", ruta=str(tmp_path))
    assert carga["resumen"]["cargados"] == 2
    [servicio] = (await llamar(cliente, "listar_servicios"))["servicios"]
    assert servicio["proveedor"] == "SECHEEP" and servicio["ultimo_monto"] == "27500"
    e = await llamar(cliente, "explicar_aumento", servicio_id=servicio["id"])
    assert e["diferencia"] == "6000"
    assert sum(Decimal(v) for v in e["componentes"].values()) == Decimal(e["diferencia"])
    e2 = await llamar(cliente, "explicar_aumento", servicio_id=servicio["id"], periodo="2026-02")
    assert "motivo" in e2


async def test_servicio_inexistente_da_error(cliente):
    assert "error" in await llamar(cliente, "historial", servicio_id=999)
    assert "error" in await llamar(cliente, "explicar_aumento", servicio_id=999)


async def test_ruta_inexistente_da_error(cliente, tmp_path):
    assert "error" in await llamar(cliente, "cargar_documento", ruta=str(tmp_path / "no.json"))
    assert "error" in await llamar(cliente, "cargar_carpeta", ruta=str(tmp_path / "nada"))


async def test_periodo_mal_escrito_da_error(cliente, tmp_path):
    await llamar(cliente, "cargar_documento", ruta=str(DATOS / "luz_marzo.json"))
    assert "error" in await llamar(cliente, "explicar_aumento", servicio_id=1, periodo="marzo")
    assert "error" in await llamar(cliente, "resumen_mensual", mes="2026-13")


async def test_montos_salen_como_texto(cliente, tmp_path):
    _luz(tmp_path, 2, "20.000,00", "21.500,00")
    _luz(tmp_path, 3, "26.000,00", "27.500,00")
    await llamar(cliente, "cargar_carpeta", ruta=str(tmp_path))
    for herramienta, args in [("explicar_aumento", {"servicio_id": 1}), ("historial", {"servicio_id": 1}),
                              ("resumen_mensual", {"mes": "2026-03"}), ("listar_servicios", {})]:
        assert _sin_floats(await llamar(cliente, herramienta, **args)), herramienta


async def test_hallazgo_evidencia_y_descarte(cliente, tmp_path):
    pagos = {"formato": "servicios/v1", "pagos": [
        {"servicio": {"categoria": "celular", "proveedor": "Movistar"}, "fecha": f, "monto": "15.000",
         "medio": "mercado_pago", "referencia": r} for f, r in [("2026-03-10", "op-1"), ("2026-03-10", "op-2")]]}
    (tmp_path / "pagos.json").write_text(json.dumps(pagos), encoding="utf-8")
    await llamar(cliente, "cargar_documento", ruta=str(tmp_path / "pagos.json"))
    [h] = (await llamar(cliente, "buscar_problemas"))["hallazgos"]
    assert h["tipo"] == "cobro_duplicado" and h["gravedad"] == "probable_error"
    ev = await llamar(cliente, "evidencia_hallazgo", id=h["id"])
    assert len(ev["pagos"]) == 2 and ev["pagos"][0]["monto"] == "15000"
    await llamar(cliente, "marcar_hallazgo", id=h["id"], estado="descartado")
    assert (await llamar(cliente, "buscar_problemas"))["hallazgos"] == []
    assert "error" in await llamar(cliente, "marcar_hallazgo", id=h["id"], estado="borrado")


async def test_gasto_manual_en_resumen(cliente):
    r = await llamar(cliente, "agregar_gasto_manual", descripcion="YouTube Premium", monto="5.000",
                     frecuencia="mensual", categoria="streaming")
    assert r["monto"] == "5000"
    assert (await llamar(cliente, "resumen_mensual", mes="2026-03")) == \
        {"mes": "2026-03", "por_categoria": {"streaming": "5000"}, "total": "5000"}
    assert "error" in await llamar(cliente, "agregar_gasto_manual", descripcion="x", monto="1",
                                   frecuencia="semanal")


async def test_cargar_correo_carga_los_adjuntos(cliente, tmp_path):
    from email.message import EmailMessage
    m = EmailMessage()
    m["Subject"] = "Tu factura"
    m.set_content("Adjunta.")
    m.add_attachment((DATOS / "luz_marzo.json").read_bytes(), maintype="application", subtype="json",
                     filename="luz_marzo.json")
    (tmp_path / "factura.eml").write_bytes(m.as_bytes())
    r = await llamar(cliente, "cargar_correo", ruta=str(tmp_path / "factura.eml"))
    assert r["resumen"]["cargados"] == 1
    assert r["resultados"][0]["ruta"].endswith("luz_marzo.json")
    assert "error" in await llamar(cliente, "cargar_correo", ruta=str(tmp_path / "no-existe.mbox"))


async def test_deudas_de_punta_a_punta(cliente):
    d = await llamar(cliente, "agregar_deuda", nombre="Tarjeta X", tipo="tarjeta", saldo="100.000", tna="83",
                     pago_minimo="20.000", dia_vencimiento=10)
    assert d["tna"] == "0.83" and d["saldo"] == "100000"
    await llamar(cliente, "configurar_presupuesto", ingreso_mensual="60000", colchon_mensual="0")
    plan = await llamar(cliente, "plan_de_deudas")
    assert plan["tipo"] == "plan" and plan["plan"]["termina"] and plan["aviso"].startswith("No es asesoramiento")
    assert plan["deudas"][0]["tasa_en_criollo"].startswith("Unos $ 6,92")
    si = await llamar(cliente, "que_pasa_si", monto_mensual="30000", pago_unico="20000")
    assert Decimal(si["intereses_menos"]) > 0
    carta = await llamar(cliente, "carta_para_negociar", deuda_id=d["id"], cuota_posible="15000")
    assert "$ 15.000" in carta["carta"]
    listado = await llamar(cliente, "listar_deudas")
    assert listado["progreso"]["debes"] == "100000"


async def test_deudas_con_datos_mal_escritos_devuelven_error_en_espanol(cliente):
    r = await llamar(cliente, "agregar_deuda", nombre="X", tipo="hipoteca", saldo="1000")
    assert "tarjeta" in r["error"]
    r = await llamar(cliente, "agregar_deuda", nombre="X", tipo="otra", saldo="mucho")
    assert "monto" in r["error"]
    r = await llamar(cliente, "plan_de_deudas")
    assert "cuánto" in r["error"]
    r = await llamar(cliente, "marcar_deuda_pagada", id=99)
    assert "99" in r["error"]
