"""Lector de los resúmenes de cuenta PDF de Mercado Pago.

El resumen trae todos los movimientos de la cuenta; de ahí se toman sólo los pagos a servicios
conocidos, con su número de operación como referencia. Para confirmar que no se perdió ningún
movimiento al leer, se recorre el saldo: cada movimiento tiene que llevar del saldo anterior al
siguiente.
"""

import re
from datetime import datetime
from decimal import Decimal
from typing import Callable

from servicios.fuentes.archivo import Documento
from servicios.lectores.base import Duda, ResultadoLectura, texto_pdf
from servicios.modelo import Categoria, MedioPago, Pago, Servicio
from servicios.montos import parsear_monto

_FIRMAS = ("RESUMEN DE CUENTA", "Mercado Libre S.R.L.")
_MONTO = r"-?\d{1,3}(?:\.\d{3})*,\d\d"
_MOVIMIENTO = re.compile(rf"^(\d\d-\d\d-\d{{4}}) ?(.*?) ?(\d{{9,}}) \$ ({_MONTO}) \$ ({_MONTO})$")

# Pagos que no son a un servicio, aunque empiecen con "Pago".
_NO_SERVICIOS = ("Pago con QR", "Pago en tienda", "Pago de resumen", "Pago de transporte")

# Comercio en la descripción → servicio. Se suma uno nuevo agregando una línea.
_PROVEEDORES = [
    (r"\bMovistar\b", Categoria.CELULAR, "Movistar"),
    (r"\bClaro\b", Categoria.INTERNET, "Claro"),
    (r"\bSECHEEP\b", Categoria.LUZ, "SECHEEP"),
    (r"\bDPEC\b", Categoria.LUZ, "DPEC"),
    (r"\bSAMEEP\b", Categoria.AGUA, "SAMEEP"),
    (r"Aguas de Corrientes", Categoria.AGUA, "Aguas de Corrientes"),
    (r"\bNetflix", Categoria.STREAMING, "Netflix"),
    (r"\bSpotify", Categoria.STREAMING, "Spotify"),
    (r"\bDisney", Categoria.STREAMING, "Disney+"),
    (r"\bYouTube", Categoria.STREAMING, "YouTube Premium"),
    (r"\bGoogle", Categoria.ALMACENAMIENTO, "Google One"),
]


def servicio_de(descripcion: str) -> Servicio | None:
    """El servicio al que va un pago, o None si el movimiento no es un pago a un servicio conocido."""
    d = " ".join(descripcion.split())
    if not d.startswith("Pago ") or d.startswith(_NO_SERVICIOS):
        return None
    for patron, categoria, proveedor in _PROVEEDORES:
        if re.search(patron, d, re.IGNORECASE):
            return Servicio(categoria, proveedor)
    return None


def _descripcion(lineas: list[str], i: int, en_linea: str) -> str:
    """Una descripción larga se parte: empieza en la línea anterior y termina en la siguiente."""
    if en_linea:
        return en_linea
    antes = lineas[i - 1] if i > 0 and not _MOVIMIENTO.match(lineas[i - 1]) else ""
    despues = lineas[i + 1] if i + 1 < len(lineas) and not _MOVIMIENTO.match(lineas[i + 1]) else ""
    return f"{antes} {despues}".strip()


def leer_texto(texto: str) -> ResultadoLectura:
    r = ResultadoLectura()
    m = re.search(rf"Saldo inicial: \$ ({_MONTO})", texto)
    if m is None:
        raise ValueError("El resumen de Mercado Pago no tiene saldo inicial.")
    saldo = parsear_monto(m.group(1))
    lineas = texto.splitlines()
    descuadres = []
    for i, linea in enumerate(lineas):
        mov = _MOVIMIENTO.match(linea.strip())
        if mov is None:
            continue
        fecha, en_linea, operacion, valor, saldo_nuevo = mov.groups()
        valor, saldo_nuevo = parsear_monto(valor), parsear_monto(saldo_nuevo)
        if saldo + valor != saldo_nuevo:
            descuadres.append(f"{fecha} operación {operacion}")
        saldo = saldo_nuevo
        servicio = servicio_de(_descripcion(lineas, i, en_linea))
        if servicio is not None and valor < 0:
            r.pagos.append(Pago(servicio, datetime.strptime(fecha, "%d-%m-%Y").date(), -valor,
                                MedioPago.MERCADO_PAGO, referencia=operacion))
    if descuadres:
        r.dudas.append(Duda("movimientos", "El saldo no cierra en " + ", ".join(descuadres[:5])
                            + ": puede faltar algún movimiento leído."))
    return r


class LectorMercadoPago:
    nombre = "mercado_pago_pdf"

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
