"""Carga de un documento: elige el lector, guarda el resultado en una sola transacción."""

from collections import Counter
from dataclasses import dataclass, field, replace

from servicios.deudas.desde_resumen import actualizar_deuda_desde_resumen
from servicios.fuentes.archivo import Documento
from servicios.lectores.base import Duda, Lector
from servicios.modelo import Factura, Pago
from servicios.repositorio import Repositorio


@dataclass
class ResultadoCarga:
    ruta: str
    estado: str  # "cargado", "ya_cargado", "sin_lector" o "error"
    lector: str | None = None
    facturas: int = 0
    pagos: int = 0
    repetidas: int = 0
    deudas: int = 0  # deudas de tarjeta creadas o puestas al día
    dudas: list[Duda] = field(default_factory=list)


def cargar(doc: Documento, repo: Repositorio, lectores: list[Lector]) -> ResultadoCarga:
    ruta = str(doc.ruta)
    if repo.documento_cargado(doc.hash):
        return ResultadoCarga(ruta, "ya_cargado")
    lector = next((l for l in lectores if l.reconoce(doc)), None)
    if lector is None:
        return ResultadoCarga(ruta, "sin_lector")
    r = ResultadoCarga(ruta, "cargado", lector.nombre)
    avisos: list[Duda] = []
    try:
        lectura = lector.leer(doc)
        with repo.transaccion():
            for f in lectura.facturas:
                if repo.guardar_factura(f) is None:
                    r.repetidas += 1
                    if (aviso := _diferencia_con_la_guardada(repo, f)) is not None:
                        avisos.append(aviso)
                else:
                    r.facturas += 1
            for p in _numerar_repetidos(lectura.pagos):
                if repo.guardar_pago(p) is None:
                    r.repetidas += 1
                else:
                    r.pagos += 1
            for resumen in lectura.resumenes:
                avisos.extend(actualizar_deuda_desde_resumen(repo, resumen))
                r.deudas += 1
            repo.registrar_documento(doc.hash, ruta)
    except Exception as e:  # el lector o el guardado fallaron: no queda nada a medias
        return ResultadoCarga(ruta, "error", lector.nombre,
                              dudas=[Duda("documento", f"{type(e).__name__}: {e}")])
    r.dudas = avisos + lectura.dudas
    return r


def _numerar_repetidos(pagos: list[Pago]) -> list[Pago]:
    """Dentro de un mismo documento, dos cobros iguales sin número de operación son dos cobros:
    el segundo se marca "#2", el tercero "#3", para que no se descarten como repetidos."""
    vistos: Counter = Counter()
    salida = []
    for p in pagos:
        if p.referencia:
            salida.append(p)
            continue
        clave = (p.servicio.categoria, p.servicio.proveedor, p.servicio.cuenta, p.fecha, p.monto, p.medio)
        vistos[clave] += 1
        salida.append(p if vistos[clave] == 1 else replace(p, referencia=f"#{vistos[clave]}"))
    return salida


def _diferencia_con_la_guardada(repo: Repositorio, f: Factura) -> Duda | None:
    guardada = repo.factura_del_periodo(f)
    if guardada is None:
        return None
    if guardada.total == f.total and sorted(map(_concepto, guardada.conceptos)) == sorted(map(_concepto, f.conceptos)):
        return None
    return Duda("factura", f"Ya había una factura de {f.servicio.proveedor} {f.periodo_desde:%m/%Y} con total "
                           f"{_texto(guardada.total)}; esta dice {_texto(f.total)}. Se conservó la primera.")


def _concepto(c) -> tuple:
    return (c.descripcion, c.tipo.value, c.monto)


def _texto(d) -> str:
    return format(d.normalize(), "f")
