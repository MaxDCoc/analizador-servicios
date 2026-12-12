"""Lector de las boletas PDF de SECHEEP (luz, Chaco).

La boleta trae los montos con coma de miles y punto decimal ("33,594.38") y los conceptos con un
código de cuatro dígitos, a veces seguidos de la fórmula de prorrateo de la tarifa. Si falta un dato
obligatorio, falla: una boleta mal leída nunca se carga en silencio.
"""

import io
import re
from datetime import date, timedelta
from decimal import Decimal
from typing import Callable

from servicios.fuentes.archivo import Documento
from servicios.lectores.base import Duda, ResultadoLectura
from servicios.modelo import Categoria, Concepto, Consumo, Factura, Lectura, Servicio, TipoConcepto

PROVEEDOR = "SECHEEP"
_FIRMA = "Servicios Energéticos del Chaco"

_MONTO = r"-?(?:\d{1,3}(?:,\d{3})+|\d+)\.\d\d"
_FECHA = r"\d\d/\d\d/\d\d"
_CONCEPTO = re.compile(rf"(?:^|\s)(\d{{4}}) (.+?) ({_MONTO})$")
_FORMULA = re.compile(r"\s+\S*\*\S*$")  # "4059.7400*0.566667+3631.7200*0.433333+"
_LECTURA = re.compile(rf"^\S+ \d+ (\S+) ({_FECHA}) (\d+\.\d\d)", re.MULTILINE)


def _monto(texto: str) -> Decimal:
    if not re.fullmatch(_MONTO, texto):
        raise ValueError(f"Monto de SECHEEP con formato inesperado: {texto!r}")
    return Decimal(texto.replace(",", ""))


def _fecha(texto: str) -> date:
    d, m, a = (int(x) for x in texto.split("/"))
    return date(2000 + a, m, d)


def _buscar(patron: str, texto: str, que: str, flags: int = 0) -> str:
    m = re.search(patron, texto, flags)
    if m is None:
        raise ValueError(f"La boleta de SECHEEP no tiene {que}.")
    return m.group(1)


def _tipo(descripcion: str) -> TipoConcepto:
    d = descripcion.upper()
    if "CARGO FIJO" in d:
        return TipoConcepto.CARGO_FIJO
    if d.startswith("CONSUMO"):
        return TipoConcepto.CONSUMO
    if "INTERES" in d or "RECARGO" in d or "MORA" in d:
        return TipoConcepto.RECARGO
    if "IVA" in d or "I.V.A" in d or "IMPUESTO" in d or "TASA" in d:
        return TipoConcepto.IMPUESTO
    if d.startswith("SUB"):
        return TipoConcepto.SUBSIDIO
    if d.startswith("DEV") or "BONIF" in d:
        return TipoConcepto.BONIFICACION
    if d.startswith("CARGO"):
        return TipoConcepto.ADICIONAL
    return TipoConcepto.OTRO


def _conceptos(texto: str) -> tuple[Concepto, ...]:
    inicio = texto.find("CONCEPTOS")
    fin = texto.find("CONSUMO SIN SUBSIDIO")
    if inicio < 0 or fin < inicio:
        raise ValueError("La boleta de SECHEEP no tiene la sección de conceptos.")
    conceptos = []
    for linea in texto[inicio:fin].splitlines():
        m = _CONCEPTO.search(linea.strip())
        if m is None or "Subtotal" in linea:
            continue
        descripcion = _FORMULA.sub("", m.group(2)).rstrip(". ")
        conceptos.append(Concepto(descripcion, _tipo(descripcion), _monto(m.group(3))))
    if not conceptos:
        raise ValueError("La boleta de SECHEEP no tiene conceptos.")
    return tuple(conceptos)


def leer_texto(texto: str) -> ResultadoLectura:
    """Convierte el texto de una boleta en una Factura, con dudas si algo no cierra."""
    r = ResultadoLectura()
    cuenta = _buscar(r"Cuenta N° Cliente/Sum:\s*(\d+ \d+)", texto, "número de cuenta")
    emision = _fecha(_buscar(rf"Fecha Emisión:\s*({_FECHA})", texto, "fecha de emisión"))
    vencimiento = _fecha(_buscar(rf"^Vencimiento:\s*({_FECHA})", texto, "vencimiento", re.MULTILINE))
    total = _monto(_buscar(rf"1° Vto \$\s*({_MONTO})", texto, "total al primer vencimiento"))
    lecturas = _LECTURA.findall(texto)
    if len(lecturas) != 2:
        raise ValueError(f"La boleta de SECHEEP tiene {len(lecturas)} lecturas del medidor; se esperaban 2.")
    (cod_ant, f_ant, v_ant), (cod_act, f_act, v_act) = lecturas
    anterior, actual = Decimal(v_ant), Decimal(v_act)
    periodo = f"{_fecha(f_act):%m/%Y}"

    lectura = Lectura.REAL
    raros = {c for c in (cod_ant, cod_act) if c != "Lectura"}
    if raros:
        lectura = Lectura.ESTIMADA
        r.dudas.append(Duda("lectura", f"SECHEEP {periodo}: código de lectura {', '.join(sorted(raros))!r} "
                                       "desconocido; se tomó como estimada."))
    consumo = actual - anterior
    informado = re.search(r"\d+\.\d\d Kwh (\d+\.\d\d)", texto)
    if informado is not None and Decimal(informado.group(1)) != consumo:
        r.dudas.append(Duda("consumo", f"SECHEEP {periodo}: la boleta dice {informado.group(1)} kWh pero las "
                                       f"lecturas ({v_ant} → {v_act}) dan {consumo}."))

    conceptos = _conceptos(texto)
    suma = sum((c.monto for c in conceptos), Decimal(0))
    if suma != total:
        r.dudas.append(Duda("total", f"SECHEEP {periodo}: el total es {total} pero los conceptos suman {suma}."))

    r.facturas.append(Factura(
        servicio=Servicio(Categoria.LUZ, PROVEEDOR, cuenta),
        periodo_desde=_fecha(f_ant) + timedelta(days=1), periodo_hasta=_fecha(f_act),
        emision=emision, vencimiento=vencimiento, total=total, conceptos=conceptos,
        lectura=lectura, consumo=Consumo(consumo, "kWh", anterior, actual), nivel_subsidio=None))
    return r


def texto_pdf(doc: Documento) -> str:
    import pdfplumber

    with pdfplumber.open(io.BytesIO(doc.contenido)) as pdf:
        return "\n".join((p.extract_text() or "") for p in pdf.pages)


class LectorSecheep:
    nombre = "secheep_pdf"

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
