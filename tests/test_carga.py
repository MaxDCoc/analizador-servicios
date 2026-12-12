import json
from decimal import Decimal
from pathlib import Path

from servicios.carga import cargar
from servicios.fuentes.archivo import documentos_de
from servicios.lectores import LECTORES

DATOS = Path(__file__).parent / "datos"


def _cargar(ruta, repo):
    return cargar(documentos_de(ruta)[0], repo, LECTORES)


def test_carga_json_comun(repo):
    r = _cargar(DATOS / "luz_marzo.json", repo)
    assert (r.estado, r.facturas, r.lector) == ("cargado", 1, "json_comun")
    [f] = repo.facturas()
    assert f.total == Decimal("21500.00") and f.consumo.cantidad == Decimal("200")
    assert r.dudas == []


def test_carga_pagos_en_pesos_y_dolares(repo):
    r = _cargar(DATOS / "pagos.json", repo)
    assert (r.estado, r.pagos) == ("cargado", 2)
    netflix = [p for p in repo.pagos() if p.servicio.proveedor == "Netflix"][0]
    assert netflix.monto_ars == Decimal("12000")


def test_mismo_archivo_con_otro_nombre_es_ya_cargado(repo, tmp_path):
    copia = tmp_path / "otro_nombre.json"
    copia.write_bytes((DATOS / "luz_marzo.json").read_bytes())
    _cargar(DATOS / "luz_marzo.json", repo)
    assert _cargar(copia, repo).estado == "ya_cargado"
    assert len(repo.facturas()) == 1


def test_otro_documento_del_mismo_periodo_cuenta_como_repetida(repo, tmp_path):
    datos = json.loads((DATOS / "luz_marzo.json").read_text(encoding="utf-8"))
    datos["nota"] = "reimpresión"
    otro = tmp_path / "reimpresion.json"
    otro.write_text(json.dumps(datos), encoding="utf-8")
    _cargar(DATOS / "luz_marzo.json", repo)
    r = _cargar(otro, repo)
    assert (r.estado, r.facturas, r.repetidas) == ("cargado", 0, 1)


def test_total_que_no_cierra_queda_como_duda(repo, tmp_path):
    datos = json.loads((DATOS / "luz_marzo.json").read_text(encoding="utf-8"))
    datos["facturas"][0]["total"] = "99.999,00"
    f = tmp_path / "mal.json"
    f.write_text(json.dumps(datos), encoding="utf-8")
    r = _cargar(f, repo)
    assert r.estado == "cargado" and r.facturas == 1
    assert [d.campo for d in r.dudas] == ["total"]


def test_archivo_sin_lector(repo, tmp_path):
    f = tmp_path / "factura.pdf"
    f.write_bytes(b"%PDF-1.4")
    assert _cargar(f, repo).estado == "sin_lector"


def test_json_roto_es_error_y_no_guarda_nada(repo, tmp_path):
    datos = json.loads((DATOS / "pagos.json").read_text(encoding="utf-8"))
    datos["pagos"][1]["monto"] = "no es un monto"
    f = tmp_path / "roto.json"
    f.write_text(json.dumps(datos), encoding="utf-8")
    r = _cargar(f, repo)
    assert r.estado == "error" and r.dudas
    assert repo.pagos() == []
    assert not repo.documento_cargado(documentos_de(f)[0].hash)


def test_carpeta_trae_solo_documentos_soportados(tmp_path):
    (tmp_path / "a.json").write_text("{}")
    (tmp_path / "b.pdf").write_bytes(b"%PDF")
    (tmp_path / "notas.txt").write_text("x")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "c.json").write_text("{}")
    assert [d.ruta.name for d in documentos_de(tmp_path)] == ["a.json", "b.pdf"]
