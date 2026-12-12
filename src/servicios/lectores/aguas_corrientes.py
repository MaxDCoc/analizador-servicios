"""Lector de las boletas PDF de Aguas de Corrientes S.A. (agua y cloacas, Corrientes).

Se factura por mes calendario ("OCT-2026"), pero el medidor se lee cada dos meses: el mes que
repite una lectura anterior se toma como estimado. Si falta un dato obligatorio, falla.
"""

import calendar
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Callable

from servicios.fuentes.archivo import Documento
from servicios.lectores.base import Duda, ResultadoLectura, texto_pdf
from servicios.modelo import Categoria, Concepto, Consumo, Factura, Lectura, Servicio, TipoConcepto
from servicios.montos import parsear_monto

PROVEEDOR = "Aguas de Corrientes"
_FIRMA = "Aguas de Corrientes S.A."
_MESES = ("ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC")

_FECHA = r"\d\d/\d\d/\d{4}"
_MONTO = r"-?\d{1,3}(?:\.\d{3})*,\d\d"
_CONCEPTO = re.compile(rf"^(?!{_FECHA})(.+?) \$({_MONTO})$")


def _fecha(texto: str) -> date:
    return datetime.strptime(texto, "%d/%m/%Y").date()


def _buscar(patron: str, texto: str, que: str) -> re.Match:
    m = re.search(patron, texto, re.MULTILINE)
    if m is None:
        raise ValueError(f"La boleta de Aguas de Corrientes no tiene {que}.")
    return m


def _tipo(descripcion: str) -> TipoConcepto:
    d = descripcion.lower()
    if "cargo fijo" in d:
        return TipoConcepto.CARGO_FIJO
    if d.startswith("consumo") or "cloacal" in d:  # el servicio cloacal se cobra en proporción al consumo
        return TipoConcepto.CONSUMO
    if "recargo" in d or "interes" in d or "mora" in d:
        return TipoConcepto.RECARGO
    if d.startswith("ord") or "munic" in d or "iva" in d or "tasa" in d:
        return TipoConcepto.IMPUESTO
    if "bonif" in d or "descuento" in d:
        return TipoConcepto.BONIFICACION
    return TipoConcepto.OTRO


def _conceptos(texto: str) -> tuple[Concepto, ...]:
    inicio = texto.find("FECHA COMPROBANTE MONTO")
    fin = texto.find("TOTAL $", inicio)
    if inicio < 0 or fin < 0:
        raise ValueError("La boleta de Aguas de Corrientes no tiene la sección de conceptos.")
    conceptos = []
    for linea in texto[inicio:fin].splitlines():
        m = _CONCEPTO.match(linea.strip())
        if m is None:
            continue
        descripcion = re.sub(r"^[A-Z]\d+ - ", "", m.group(1))
        conceptos.append(Concepto(descripcion, _tipo(descripcion), parsear_monto(m.group(2))))
    if not conceptos:
        raise ValueError("La boleta de Aguas de Corrientes no tiene conceptos.")
    return tuple(conceptos)


def leer_texto(texto: str) -> ResultadoLectura:
    """Convierte el texto de una boleta en una Factura, con dudas si algo no cierra."""
    r = ResultadoLectura()
    cuenta = _buscar(r"ZNIF-\d+-(\d+)", texto, "número de cliente").group(1).lstrip("0")
    m = _buscar(rf"FC-\d+-\d+ ({_FECHA}) ([A-Z]{{3}})-(\d{{4}})", texto, "fecha de emisión y período")
    emision = _fecha(m.group(1))
    if m.group(2) not in _MESES:
        raise ValueError(f"Período de Aguas de Corrientes desconocido: {m.group(2)}-{m.group(3)}.")
    anio, mes = int(m.group(3)), _MESES.index(m.group(2)) + 1
    desde, hasta = date(anio, mes, 1), date(anio, mes, calendar.monthrange(anio, mes)[1])
    m = _buscar(rf"^({_FECHA}) ({_MONTO})$", texto, "vencimiento y total")
    vencimiento, total = _fecha(m.group(1)), parsear_monto(m.group(2))

    anterior = Decimal(_buscar(r"^Lectura anterior: (\d+)", texto, "lectura anterior").group(1))
    actual = Decimal(_buscar(r"^Ultima lectura: (\d+)", texto, "última lectura").group(1))
    f_actual = _fecha(_buscar(rf"^Fecha ultima lectura: ({_FECHA})", texto, "fecha de la última lectura").group(1))
    cantidad = Decimal(_buscar(r"Consumo mensual facturado \(m3\): (\d+(?:\.\d+)?)", texto,
                               "consumo facturado").group(1))
    lectura = Lectura.REAL if f_actual >= desde else Lectura.ESTIMADA

    conceptos = _conceptos(texto)
    suma = sum((c.monto for c in conceptos), Decimal(0))
    if suma != total:
        r.dudas.append(Duda("total", f"Aguas de Corrientes {mes:02d}/{anio}: el total es {total} pero los "
                                     f"conceptos suman {suma}."))
    r.facturas.append(Factura(
        servicio=Servicio(Categoria.AGUA, PROVEEDOR, cuenta), periodo_desde=desde, periodo_hasta=hasta,
        emision=emision, vencimiento=vencimiento, total=total, conceptos=conceptos, lectura=lectura,
        consumo=Consumo(cantidad, "m3", anterior, actual), nivel_subsidio=None))
    return r


class LectorAguasCorrientes:
    nombre = "aguas_corrientes_pdf"

    def __init__(self, extraer: Callable[[Documento], str] = texto_pdf):
        self._extraer = extraer

    def reconoce(self, doc: Documento) -> bool:
        if doc.ruta.suffix.lower() != ".pdf":
            return False
        try:
            return _FIRMA in self._extraer(doc)
        except Exception:  # PDF dañado o de otro tipo: no es de este lector
            return False

    def leer(self, doc: Documento) -> ResultadoLectura:
        return leer_texto(self._extraer(doc))
