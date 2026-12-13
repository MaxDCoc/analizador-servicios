"""Lector de los resúmenes PDF de la tarjeta de ARQ ("Cycle End", emitidos por PIER 5).

La tarjeta cobra en dólares, pero un servicio con precio en pesos (Netflix, Google One) trae el
monto en pesos: se guarda ése, que es el precio del servicio y no depende de la cotización. Un
servicio cobrado en dólares no trae cotización: queda como duda en vez de inventar el tipo de cambio.

Para confirmar que no se perdió ningún movimiento: saldo inicial + cargos − pagos = saldo de cierre.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Callable

from servicios.fuentes.archivo import Documento
from servicios.lectores.base import Duda, ResultadoLectura, servicio_por_comercio, texto_pdf
from servicios.modelo import MedioPago, Pago

_FIRMAS = ("PIER 5 S.A. DE C.V.", "Credit Statement")
_MESES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_USD = r"\d[\d,]*\.\d\d"
_MOVIMIENTO = re.compile(rf"^([A-Z][a-z]{{2}}) (\d{{1,2}}), (\d{{4}}) (Card Payment|Repayment) (?:(.*?) )?"
                         rf"({_USD}) (USD|ARS) ({_USD}) \$ ({_USD})$")


def _monto(texto: str) -> Decimal:
    return Decimal(texto.replace(",", ""))


def _saldo(nombre: str, texto: str) -> Decimal:
    m = re.search(rf"^{nombre} \$({_USD})$", texto, re.MULTILINE)
    if m is None:
        raise ValueError(f"El resumen de ARQ no tiene '{nombre}'.")
    return _monto(m.group(1))


def leer_texto(texto: str) -> ResultadoLectura:
    r = ResultadoLectura()
    apertura, cierre = _saldo("Opening balance", texto), _saldo("Closing balance", texto)
    cargos = pagos = Decimal(0)
    lineas = [l.strip() for l in texto.splitlines()]
    for i, linea in enumerate(lineas):
        m = _MOVIMIENTO.match(linea)
        if m is None:
            continue
        mes, dia, anio, tipo, comercio, local, moneda, _, usd = m.groups()
        if tipo == "Repayment":
            pagos += _monto(usd)
            continue
        cargos += _monto(usd)
        if comercio is None:  # el comercio no entró en la línea: quedó partido arriba y abajo de la fecha
            comercio = f"{lineas[i - 1]} {lineas[i + 1] if i + 1 < len(lineas) else ''}".strip()
        servicio = servicio_por_comercio(comercio)
        if servicio is None:
            continue
        fecha = date(int(anio), _MESES.index(mes) + 1, int(dia))
        if moneda != "ARS":
            r.dudas.append(Duda("tipo_cambio", f"{servicio.proveedor} cobró {local} {moneda} el {fecha:%d/%m/%Y} "
                                               f"y el resumen no trae la cotización: no se guardó."))
            continue
        r.pagos.append(Pago(servicio, fecha, _monto(local), MedioPago.ARQ))
    if apertura + cargos - pagos != cierre:
        r.dudas.append(Duda("movimientos", f"Resumen de ARQ: saldo inicial {apertura} + cargos {cargos} − pagos "
                                           f"{pagos} no da el saldo de cierre {cierre}."))
    return r


class LectorTarjetaArq:
    nombre = "tarjeta_arq_pdf"

    def __init__(self, extraer: Callable[[Documento], str] = texto_pdf):
        self._extraer = extraer

    def reconoce(self, doc: Documento) -> bool:
        if doc.ruta.suffix.lower() != ".pdf":
            return False
        try:
            texto = self._extraer(doc)
        except Exception:  # PDF dañado o de otro tipo: no es de este lector
            return False
        return all(f in texto for f in _FIRMAS)

    def leer(self, doc: Documento) -> ResultadoLectura:
        return leer_texto(self._extraer(doc))
