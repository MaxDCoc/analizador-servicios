"""Carga de un documento: elige el lector, guarda el resultado en una sola transacción."""

from dataclasses import dataclass, field

from servicios.fuentes.archivo import Documento
from servicios.lectores.base import Duda, Lector
from servicios.repositorio import Repositorio


@dataclass
class ResultadoCarga:
    ruta: str
    estado: str  # "cargado", "ya_cargado", "sin_lector" o "error"
    lector: str | None = None
    facturas: int = 0
    pagos: int = 0
    repetidas: int = 0
    dudas: list[Duda] = field(default_factory=list)


def cargar(doc: Documento, repo: Repositorio, lectores: list[Lector]) -> ResultadoCarga:
    ruta = str(doc.ruta)
    if repo.documento_cargado(doc.hash):
        return ResultadoCarga(ruta, "ya_cargado")
    lector = next((l for l in lectores if l.reconoce(doc)), None)
    if lector is None:
        return ResultadoCarga(ruta, "sin_lector")
    r = ResultadoCarga(ruta, "cargado", lector.nombre)
    try:
        lectura = lector.leer(doc)
        with repo.transaccion():
            for f in lectura.facturas:
                if repo.guardar_factura(f) is None:
                    r.repetidas += 1
                else:
                    r.facturas += 1
            for p in lectura.pagos:
                if repo.guardar_pago(p) is None:
                    r.repetidas += 1
                else:
                    r.pagos += 1
            repo.registrar_documento(doc.hash, ruta)
    except Exception as e:  # el lector o el guardado fallaron: no queda nada a medias
        return ResultadoCarga(ruta, "error", lector.nombre,
                              dudas=[Duda("documento", f"{type(e).__name__}: {e}")])
    r.dudas = lectura.dudas
    return r
