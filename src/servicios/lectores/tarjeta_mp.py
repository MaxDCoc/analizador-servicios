"""Lector de los resúmenes PDF de la tarjeta de crédito de Mercado Pago.

Toma de los consumos sólo los pagos a servicios conocidos. Para confirmar que no se perdió ningún
consumo al leer, la suma de los consumos tiene que dar el total que el resumen informa.

El resumen no dice el año: el cierre se toma como el más reciente que no pase de hoy, y cada
movimiento posterior al cierre en el calendario se toma como del año anterior (cuotas viejas).
"""

import re
from datetime import date
from decimal import Decimal
from typing import Callable

from servicios.fuentes.archivo import Documento
from servicios.lectores.base import Duda, ResultadoLectura, servicio_por_comercio, texto_pdf
from servicios.modelo import MedioPago, Pago
from servicios.montos import parsear_monto

_FIRMAS = ("Este es tu resumen de", "Tarjeta de crédito", "MercadoLibre S.R.L.")
_MESES_CORTOS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre")
_MONTO = r"\d{1,3}(?:\.\d{3})*,\d\d"
_CONSUMO = re.compile(rf"^(\d{{1,2}}/[a-z]{{3}}) (.+?) (?:\d+ de \d+ )?(\d{{6}}) (-?)\$ ({_MONTO})$")


def fecha_del_movimiento(texto: str, cierre: date) -> date:
    dia, mes = texto.split("/")
    d, m = int(dia), _MESES_CORTOS.index(mes) + 1
    anio = cierre.year if (m, d) <= (cierre.month, cierre.day) else cierre.year - 1
    return date(anio, m, d)


def _cierre(texto: str, hoy: date) -> date:
    m = re.search(r"Cierre actual (\d{1,2}) de ([a-z]+)", texto)
    if m is None or m.group(2) not in _MESES:
        raise ValueError("El resumen de la tarjeta no tiene fecha de cierre.")
    d, mes = int(m.group(1)), _MESES.index(m.group(2)) + 1
    cierre = date(hoy.year, mes, d)
    return cierre if cierre <= hoy else date(hoy.year - 1, mes, d)


def leer_texto(texto: str, hoy: date | None = None) -> ResultadoLectura:
    r = ResultadoLectura()
    cierre = _cierre(texto, hoy or date.today())
    m = re.search(rf"^Consumos \$ ({_MONTO})", texto, re.MULTILINE)
    if m is None:
        raise ValueError("El resumen de la tarjeta no tiene el total de consumos.")
    informado = parsear_monto(m.group(1))
    suma = Decimal(0)
    for linea in texto.splitlines():
        c = _CONSUMO.match(linea.strip())
        if c is None or c.group(4) == "-":  # los reembolsos van aparte
            continue
        fecha, descripcion, operacion, _, monto = c.groups()
        monto = parsear_monto(monto)
        suma += monto
        servicio = None if descripcion.startswith("Transferencia") else servicio_por_comercio(descripcion)
        if servicio is not None:
            r.pagos.append(Pago(servicio, fecha_del_movimiento(fecha, cierre), monto, MedioPago.TARJETA,
                                referencia=operacion))
    if suma != informado:
        r.dudas.append(Duda("consumos", f"Resumen de la tarjeta con cierre {cierre:%d/%m/%Y}: los consumos leídos "
                                        f"suman {suma} pero el resumen informa {informado}."))
    return r


class LectorTarjetaMercadoPago:
    nombre = "tarjeta_mercado_pago_pdf"

    def __init__(self, extraer: Callable[[Documento], str] = texto_pdf, hoy: date | None = None):
        self._extraer = extraer
        self._hoy = hoy

    def reconoce(self, doc: Documento) -> bool:
        if doc.ruta.suffix.lower() != ".pdf":
            return False
        try:
            texto = self._extraer(doc)
        except Exception:  # PDF dañado o de otro tipo: no es de este lector
            return False
        return all(f in texto for f in _FIRMAS)

    def leer(self, doc: Documento) -> ResultadoLectura:
        return leer_texto(self._extraer(doc), self._hoy)
