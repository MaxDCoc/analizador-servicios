import mailbox
from email.message import EmailMessage
from pathlib import Path

import pytest

from servicios.carga import cargar
from servicios.fuentes.correo import documentos_de_correo
from servicios.lectores import LECTORES

DATOS = Path(__file__).parent / "datos"


def _mail(asunto: str, adjuntos: list[tuple[str, bytes]]) -> EmailMessage:
    m = EmailMessage()
    m["From"] = "facturas@proveedor.test"
    m["To"] = "usuario@ejemplo.test"
    m["Subject"] = asunto
    m.set_content("Adjuntamos tu factura.")
    for nombre, contenido in adjuntos:
        m.add_attachment(contenido, maintype="application", subtype="octet-stream", filename=nombre)
    return m


def test_saca_los_adjuntos_soportados_de_un_eml(tmp_path):
    eml = tmp_path / "factura.eml"
    eml.write_bytes(_mail("Tu factura", [("boleta.pdf", b"%PDF-1"), ("logo.png", b"png"),
                                         ("pagos.json", b"{}")]).as_bytes())
    docs = documentos_de_correo(eml)
    assert [(d.ruta.name, d.contenido) for d in docs] == [("boleta.pdf", b"%PDF-1"), ("pagos.json", b"{}")]


def test_lee_todos_los_mails_de_un_mbox(tmp_path):
    caja = mailbox.mbox(tmp_path / "Facturas.mbox")
    caja.add(_mail("Luz", [("luz.pdf", b"%PDF-luz")]))
    caja.add(_mail("Sin adjuntos", []))
    caja.add(_mail("Agua", [("agua.PDF", b"%PDF-agua")]))
    caja.flush()
    caja.close()
    assert [d.ruta.name for d in documentos_de_correo(tmp_path / "Facturas.mbox")] == ["luz.pdf", "agua.PDF"]


def test_una_carpeta_junta_los_eml_y_mbox_que_tenga(tmp_path):
    (tmp_path / "a.eml").write_bytes(_mail("A", [("a.pdf", b"%PDF-a")]).as_bytes())
    (tmp_path / "b.eml").write_bytes(_mail("B", [("b.pdf", b"%PDF-b")]).as_bytes())
    (tmp_path / "notas.txt").write_text("nada")
    assert [d.ruta.name for d in documentos_de_correo(tmp_path)] == ["a.pdf", "b.pdf"]


def test_ruta_inexistente_es_un_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        documentos_de_correo(tmp_path / "no-existe.eml")


def test_un_adjunto_se_carga_como_cualquier_documento(tmp_path, repo):
    eml = tmp_path / "factura.eml"
    eml.write_bytes(_mail("Tu factura", [("luz_marzo.json", (DATOS / "luz_marzo.json").read_bytes())]).as_bytes())
    [doc] = documentos_de_correo(eml)
    assert cargar(doc, repo, LECTORES).estado == "cargado"
    # el mismo adjunto en otro mail no se carga dos veces
    assert cargar(documentos_de_correo(eml)[0], repo, LECTORES).estado == "ya_cargado"
