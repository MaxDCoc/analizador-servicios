"""Lectores de los PDF de Brubank: el estado de cuenta de la caja de ahorro y el resumen de la tarjeta.

De los dos se toman sólo los pagos a servicios conocidos. Para confirmar que no se perdió ningún
movimiento: en la cuenta, cada saldo tiene que seguir del anterior; en la tarjeta, los gastos
leídos tienen que sumar los "Gastos en pesos" que informa el resumen.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Callable

from servicios.fuentes.archivo import Documento
from servicios.lectores.base import Duda, ResultadoLectura, servicio_por_comercio, texto_pdf
from servicios.modelo import MedioPago, Pago
from servicios.montos import parsear_monto

_MONTO = r"\d{1,3}(?:\.\d{3})*,\d\d"
_MOV_CUENTA = re.compile(rf"^(\d\d)-(\d\d)-(\d\d) (\d+) (.+?) (-|\$ {_MONTO}) (-|\$ {_MONTO}) (- )?\$ ({_MONTO})$")
_MOV_TARJETA = re.compile(rf"^(\d{{4}})-(\d\d)-(\d\d) (\d{{6,}}) (.+?) \$ ({_MONTO})$")


def _importe(texto: str) -> Decimal:
    return Decimal(0) if texto == "-" else parsear_monto(texto.removeprefix("$ "))


def _buscar(patron: str, texto: str, que: str) -> Decimal:
    m = re.search(patron, texto)
    if m is None:
        raise ValueError(f"El resumen de Brubank no tiene {que}.")
    return parsear_monto(m.group(1))


def leer_cuenta(texto: str) -> ResultadoLectura:
    r = ResultadoLectura()
    pesos = texto.split("Moneda Dólar")[0]  # la caja en dólares viene después y aparte
    saldo = _buscar(rf"Saldo Inicial \$ ({_MONTO})", pesos, "saldo inicial")
    final = _buscar(rf"Saldo Final \$ ({_MONTO})", pesos, "saldo final")
    for linea in pesos.splitlines():
        m = _MOV_CUENTA.match(linea.strip())
        if m is None:
            continue
        dd, mm, aa, ref, descripcion, debito, credito, negativo, informado = m.groups()
        debito, credito = _importe(debito), _importe(credito)
        informado = -parsear_monto(informado) if negativo else parsear_monto(informado)
        if saldo + credito - debito != informado and not r.dudas:
            r.dudas.append(Duda("saldo", f"Cuenta Brubank, movimiento {ref}: el saldo informado {informado} "
                                         f"no sigue del anterior {saldo}."))
        saldo = informado
        servicio = servicio_por_comercio(descripcion) if debito else None
        if servicio is not None:
            r.pagos.append(Pago(servicio, date(2000 + int(aa), int(mm), int(dd)), debito, MedioPago.BRUBANK,
                                referencia=ref))
    if saldo != final and not r.dudas:
        r.dudas.append(Duda("saldo", f"Cuenta Brubank: los movimientos terminan en {saldo} pero el saldo final "
                                     f"informado es {final}."))
    return r


def leer_tarjeta(texto: str) -> ResultadoLectura:
    r = ResultadoLectura()
    informado = _buscar(rf"Gastos en pesos Gastos en dólares Intereses Comisiones\s*\$ ({_MONTO})", texto,
                        "el total de gastos")
    suma = Decimal(0)
    for linea in texto.splitlines():
        m = _MOV_TARJETA.match(linea.strip())
        if m is None:
            continue
        aaaa, mm, dd, ref, descripcion, monto = m.groups()
        monto = parsear_monto(monto)
        suma += monto
        if (servicio := servicio_por_comercio(descripcion)) is not None:
            r.pagos.append(Pago(servicio, date(int(aaaa), int(mm), int(dd)), monto, MedioPago.TARJETA,
                                referencia=ref))
    if suma != informado:
        r.dudas.append(Duda("gastos", f"Tarjeta Brubank: los gastos leídos suman {suma} pero el resumen "
                                      f"informa {informado}."))
    return r


class _LectorPdf:
    nombre: str
    _firmas: tuple[str, ...]
    _leer: Callable[[str], ResultadoLectura]

    def __init__(self, extraer: Callable[[Documento], str] = texto_pdf):
        self._extraer = extraer

    def reconoce(self, doc: Documento) -> bool:
        if doc.ruta.suffix.lower() != ".pdf":
            return False
        try:
            texto = self._extraer(doc)
        except Exception:  # PDF dañado o de otro tipo: no es de este lector
            return False
        return all(f in texto for f in self._firmas)

    def leer(self, doc: Documento) -> ResultadoLectura:
        return type(self)._leer(self._extraer(doc))


class LectorCuentaBrubank(_LectorPdf):
    nombre = "cuenta_brubank_pdf"
    _firmas = ("Brubank S.A.U.", "Caja de ahorro", "Saldo Inicial")
    _leer = staticmethod(leer_cuenta)


class LectorTarjetaBrubank(_LectorPdf):
    nombre = "tarjeta_brubank_pdf"
    _firmas = ("Brubank S.A.U.", "Ciclo de facturación", "Pago mínimo")
    _leer = staticmethod(leer_tarjeta)
