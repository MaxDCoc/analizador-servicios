"""Fuente de mails guardados: un .eml, un export .mbox (Gmail con Google Takeout, Thunderbird)
o una carpeta con varios. Devuelve los adjuntos que algún lector puede leer (PDF, JSON, CSV, Excel).

No se conecta a ninguna casilla ni pide contraseñas: lee archivos que el usuario ya bajó.
"""

import mailbox
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from pathlib import Path

from servicios.fuentes.archivo import EXTENSIONES, Documento

_CORREOS = {".eml", ".mbox"}


def _adjuntos(mensaje: EmailMessage, origen: str) -> list[Documento]:
    docs = []
    for parte in mensaje.iter_attachments():
        nombre = parte.get_filename()
        if not nombre or Path(nombre).suffix.lower() not in EXTENSIONES:
            continue
        contenido = parte.get_payload(decode=True)
        if contenido:
            # la ruta sólo sirve para mostrar de dónde salió: el mail y el nombre del adjunto
            docs.append(Documento(Path(origen) / Path(nombre).name, contenido))
    return docs


def _de_archivo(ruta: Path) -> list[Documento]:
    if ruta.suffix.lower() == ".eml":
        mensaje = BytesParser(policy=policy.default).parsebytes(ruta.read_bytes())
        return _adjuntos(mensaje, ruta.name)
    caja = mailbox.mbox(ruta, factory=lambda f: BytesParser(policy=policy.default).parse(f), create=False)
    try:
        return [d for i, m in enumerate(caja) for d in _adjuntos(m, f"{ruta.name}#{i + 1}")]
    finally:
        caja.close()


def documentos_de_correo(ruta: Path) -> list[Documento]:
    """Los adjuntos de un .eml, de un .mbox o de los .eml/.mbox de una carpeta (sin subcarpetas)."""
    ruta = Path(ruta)
    if ruta.is_dir():
        archivos = sorted((p for p in ruta.iterdir() if p.is_file() and p.suffix.lower() in _CORREOS),
                          key=lambda p: p.name)
    elif ruta.is_file():
        archivos = [ruta]
    else:
        raise FileNotFoundError(f"No existe: {ruta}")
    return [d for a in archivos for d in _de_archivo(a)]
