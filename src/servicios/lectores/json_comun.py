"""Lector del JSON en formato común ("servicios/v1"), para cargar datos sin un lector de PDF."""

import json
from datetime import date
from decimal import Decimal

from servicios.fuentes.archivo import Documento
from servicios.lectores.base import Duda, ResultadoLectura
from servicios.modelo import (
    Categoria, Concepto, Consumo, Factura, Lectura, MedioPago, Pago, Servicio, TipoConcepto,
)
from servicios.montos import parsear_monto

FORMATO = "servicios/v1"


def _servicio(d: dict) -> Servicio:
    return Servicio(Categoria(d["categoria"]), d["proveedor"], d.get("cuenta"))


def _monto_o_none(texto: str | None) -> Decimal | None:
    return None if texto is None else parsear_monto(texto)


class LectorJsonComun:
    nombre = "json_comun"

    def reconoce(self, doc: Documento) -> bool:
        if doc.ruta.suffix.lower() != ".json":
            return False
        try:
            return json.loads(doc.contenido).get("formato") == FORMATO
        except (ValueError, AttributeError):
            return False

    def leer(self, doc: Documento) -> ResultadoLectura:
        datos = json.loads(doc.contenido)
        r = ResultadoLectura()
        for d in datos.get("facturas", []):
            conceptos = tuple(Concepto(c["descripcion"], TipoConcepto(c["tipo"]), parsear_monto(c["monto"]))
                              for c in d["conceptos"])
            consumo = None
            if d.get("consumo"):
                c = d["consumo"]
                consumo = Consumo(parsear_monto(c["cantidad"]), c["unidad"],
                                  _monto_o_none(c.get("lectura_anterior")),
                                  _monto_o_none(c.get("lectura_actual")))
            f = Factura(
                servicio=_servicio(d["servicio"]),
                periodo_desde=date.fromisoformat(d["periodo_desde"]),
                periodo_hasta=date.fromisoformat(d["periodo_hasta"]),
                emision=date.fromisoformat(d["emision"]),
                vencimiento=date.fromisoformat(d["vencimiento"]),
                total=parsear_monto(d["total"]), conceptos=conceptos,
                lectura=Lectura(d.get("lectura", "no_aplica")), consumo=consumo,
                nivel_subsidio=d.get("nivel_subsidio"))
            suma = sum((c.monto for c in conceptos), Decimal(0))
            if suma != f.total:
                r.dudas.append(Duda("total", f"La factura {f.servicio.proveedor} {f.periodo_desde:%m/%Y} "
                                             f"dice total {f.total} pero sus conceptos suman {suma}."))
            r.facturas.append(f)
        for d in datos.get("pagos", []):
            r.pagos.append(Pago(
                servicio=_servicio(d["servicio"]), fecha=date.fromisoformat(d["fecha"]),
                monto=parsear_monto(d["monto"]), medio=MedioPago(d["medio"]),
                moneda=d.get("moneda", "ARS"), tipo_cambio=_monto_o_none(d.get("tipo_cambio")),
                referencia=d.get("referencia")))
        return r
