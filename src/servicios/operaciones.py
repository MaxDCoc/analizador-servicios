"""Operaciones del núcleo: lo que usan el server MCP y el panel. Sin lógica de presentación."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from servicios.analisis.aumento import (
    ExplicacionAumento, ExplicacionPago, explicar_aumento_factura, explicar_aumento_pago,
)
from servicios.analisis.reglas import Contexto, Umbrales, correr_reglas
from servicios.modelo import EstadoHallazgo, Hallazgo
from servicios.repositorio import Repositorio


@dataclass(frozen=True)
class SinComparacion:
    motivo: str


def listar_servicios(repo: Repositorio) -> list[dict]:
    """Cada servicio con su último monto (factura o, si no tiene, pago) y cuántos documentos tiene."""
    salida = []
    for s in repo.servicios():
        facturas, pagos = repo.facturas(s.id), repo.pagos(s.id)
        if facturas:
            ultimo, fecha = facturas[-1].total, facturas[-1].periodo_hasta
        elif pagos:
            ultimo, fecha = pagos[-1].monto_ars, pagos[-1].fecha
        else:
            ultimo, fecha = None, None
        salida.append({**{f: getattr(s, f) for f in ("id", "categoria", "proveedor", "cuenta")},
                       "ultimo_monto": ultimo, "ultima_fecha": fecha,
                       "facturas": len(facturas), "pagos": len(pagos)})
    return salida


def meses_con_datos(repo: Repositorio) -> list[date]:
    """Del primer al último mes con una factura o un pago, sin saltear meses vacíos."""
    fechas = [f.periodo_hasta for f in repo.facturas()] + [p.fecha for p in repo.pagos()]
    if not fechas:
        return []
    mes, ultimo = min(fechas).replace(day=1), max(fechas).replace(day=1)
    meses = []
    while mes <= ultimo:
        meses.append(mes)
        mes = date(mes.year + mes.month // 12, mes.month % 12 + 1, 1)
    return meses


def historial(repo: Repositorio, servicio_id: int) -> dict:
    return {"servicio": repo.servicio(servicio_id),
            "facturas": repo.facturas(servicio_id),
            "pagos": repo.pagos(servicio_id)}


def explicar_aumento(repo: Repositorio, servicio_id: int, periodo_hasta: date | None = None
                     ) -> ExplicacionAumento | ExplicacionPago | SinComparacion:
    """Compara la factura del mes indicado (o la última) con la anterior. Sin facturas, compara pagos."""
    servicio = repo.servicio(servicio_id)
    facturas = repo.facturas(servicio_id)
    if facturas:
        if periodo_hasta is None:
            i = len(facturas) - 1
        else:
            i = next((i for i, f in enumerate(facturas)
                      if (f.periodo_hasta.year, f.periodo_hasta.month) == (periodo_hasta.year, periodo_hasta.month)),
                     None)
            if i is None:
                return SinComparacion(f"No hay factura de {servicio.proveedor} que termine en "
                                      f"{periodo_hasta:%m/%Y}.")
        if i == 0:
            return SinComparacion(f"Hay una sola factura de {servicio.proveedor} hasta ese período; "
                                  "hace falta la del período anterior.")
        return explicar_aumento_factura(facturas[i - 1], facturas[i])
    pagos = repo.pagos(servicio_id)
    if periodo_hasta is None:
        i = len(pagos) - 1
    else:
        del_mes = [i for i, p in enumerate(pagos)
                   if (p.fecha.year, p.fecha.month) == (periodo_hasta.year, periodo_hasta.month)]
        if not del_mes:
            return SinComparacion(f"No hay pagos de {servicio.proveedor} en {periodo_hasta:%m/%Y}.")
        i = del_mes[-1]
    if i < 1:
        return SinComparacion(f"No hay un pago de {servicio.proveedor} anterior con qué comparar.")
    return explicar_aumento_pago(pagos[i - 1], pagos[i])


def _ids_en_evidencia(evidencia: dict, claves: tuple[str, ...]) -> set[int]:
    ids: set[int] = set()
    for k in claves:
        v = evidencia.get(k)
        if isinstance(v, int):
            ids.add(v)
        elif isinstance(v, list):
            ids.update(x for x in v if isinstance(x, int))
    return ids


def _es_del_servicio(h: Hallazgo, servicio_id: int, facturas: set[int], pagos: set[int]) -> bool:
    ev = h.evidencia
    return (ev.get("servicio") == servicio_id
            or bool(_ids_en_evidencia(ev, ("factura", "factura_anterior", "facturas")) & facturas)
            or bool(_ids_en_evidencia(ev, ("pago", "pagos")) & pagos))


def buscar_problemas(repo: Repositorio, servicio_id: int | None = None, hoy: date | None = None,
                     umbrales: Umbrales = Umbrales(), nivel_subsidio_esperado: str | None = None
                     ) -> list[Hallazgo]:
    """Corre las reglas sobre todo (la historia completa importa), guarda y devuelve los no descartados."""
    if servicio_id is not None:
        repo.servicio(servicio_id)  # KeyError si no existe
    ctx = Contexto(repo.facturas(), repo.pagos(), hoy or date.today(), umbrales, nivel_subsidio_esperado)
    guardados = [repo.guardar_hallazgo(h) for h in correr_reglas(ctx)]
    vigentes = [h for h in guardados if h.estado != EstadoHallazgo.DESCARTADO]
    if servicio_id is None:
        return vigentes
    facturas = {f.id for f in ctx.facturas if f.servicio.id == servicio_id}
    pagos = {p.id for p in ctx.pagos if p.servicio.id == servicio_id}
    return [h for h in vigentes if _es_del_servicio(h, servicio_id, facturas, pagos)]


def resumen_mensual(repo: Repositorio, anio: int, mes: int) -> dict[str, Decimal]:
    """Gasto del mes por categoría.

    Un servicio con facturas se cuenta por sus facturas; sus pagos no se suman aparte, aunque no se
    hayan podido unir a una factura (pago tarde, parcial o duplicado). Los demás, por sus pagos.
    """
    totales: dict[str, Decimal] = defaultdict(Decimal)
    facturas, pagos = repo.facturas(), repo.pagos()
    con_factura = {f.servicio.id for f in facturas}
    for f in facturas:
        if (f.periodo_hasta.year, f.periodo_hasta.month) == (anio, mes):
            totales[f.servicio.categoria.value] += f.total
    for p in pagos:
        if p.servicio.id not in con_factura and (p.fecha.year, p.fecha.month) == (anio, mes):
            totales[p.servicio.categoria.value] += p.monto_ars
    for g in repo.gastos_manuales():
        monto = g.monto if g.frecuencia == "mensual" else (g.monto / 12).quantize(Decimal("0.01"))
        totales[g.categoria.value] += monto
    resultado = dict(totales)
    resultado["total"] = sum(totales.values(), Decimal(0))
    return resultado
