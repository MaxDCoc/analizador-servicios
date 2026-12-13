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
from servicios.lectores.base import Duda, ResultadoLectura, ResumenTarjeta, porcentaje, servicio_por_comercio, texto_pdf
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
    if (resumen := _resumen_tarjeta(texto)) is not None:
        r.resumenes.append(resumen)
    if suma != informado:
        r.dudas.append(Duda("gastos", f"Tarjeta Brubank: los gastos leídos suman {suma} pero el resumen "
                                      f"informa {informado}."))
    return r


_MESES_CORTOS = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def _resumen_tarjeta(texto: str) -> ResumenTarjeta | None:
    """Total, mínimo, fechas, tasas y cuotas a vencer. El ciclo trae día y mes; el año sale de los
    movimientos (la fecha más nueva con año completo)."""
    ciclo = re.search(r"Ciclo de facturación\s*\n((?:\d{1,2} [a-z]{3} ?){6})", texto)
    total = re.search(rf"Balance total pesos Balance total dólares\s*\$ ({_MONTO})(?: U\$S ({_MONTO}))?", texto)
    if ciclo is None or total is None:
        return None
    fechas = [date(int(a), int(m), int(d)) for a, m, d in re.findall(r"(\d{4})-(\d\d)-(\d\d)", texto)]
    partes = ciclo.group(1).split()

    def no_antes_de(i: int, tope: date) -> date:
        """La fecha i del ciclo (día y mes) en el primer año en que no queda antes de `tope`."""
        f = date(tope.year, _MESES_CORTOS.index(partes[2 * i + 1]) + 1, int(partes[2 * i]))
        return f if f >= tope else date(tope.year + 1, f.month, f.day)

    cierre = no_antes_de(2, max(fechas) if fechas else date.today())
    vencimiento = no_antes_de(3, cierre)
    minimo = re.search(rf"Pago mínimo de \$ ({_MONTO})", texto)
    fin = re.search(r"Intereses de financiación ([\d.]+)% [\d.]+% ([\d.]+)%", texto)
    pun = re.search(r"Intereses punitorios ([\d.]+)%", texto)
    cuotas = ()
    bloque = re.search(r"Cuotas a vencer\s*\nFecha Pesos\s*\n((?:\d{4}-\d\d \$ [\d.,]+\s*\n?)+)", texto)
    if bloque:
        cuotas = tuple((date(int(a), int(m), 1), parsear_monto(v))
                       for a, m, v in re.findall(rf"(\d{{4}})-(\d\d) \$ ({_MONTO})", bloque.group(1)))
    usd = parsear_monto(total.group(2)) if total.group(2) else None
    return ResumenTarjeta(
        acreedor="Tarjeta Brubank", cierre=cierre, vencimiento=vencimiento, total=parsear_monto(total.group(1)),
        minimo=None if minimo is None else parsear_monto(minimo.group(1)),
        tna=None if fin is None else porcentaje(fin.group(1)), tem=None if fin is None else porcentaje(fin.group(2)),
        tna_punitoria=None if pun is None else porcentaje(pun.group(1)), cuotas_a_vencer=cuotas,
        total_usd=usd or None)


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
