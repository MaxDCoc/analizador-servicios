"""Análisis B: reglas que detectan cobros raros.

Cada regla recibe el contexto y devuelve hallazgos con evidencia. Solo un cobro duplicado
el mismo día es "probable error"; todo lo demás queda "para revisar" (diseño, antiobjetivos).
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Callable

from servicios.analisis.aumento import normalizar_concepto
from servicios.analisis.vinculo import vincular
from servicios.modelo import Factura, Gravedad, Hallazgo, Lectura, Pago, TipoConcepto, es_referencia_real


@dataclass(frozen=True)
class Umbrales:
    aumento_pct: Decimal = Decimal("20")
    variacion_consumo_pct: Decimal = Decimal("5")
    dias_duplicado: int = 3
    estimadas_seguidas: int = 2
    dias_suscripcion_nueva: int = 60
    aumento_suscripcion_pct: Decimal = Decimal("10")


@dataclass
class Contexto:
    facturas: list[Factura]
    pagos: list[Pago]
    hoy: date
    umbrales: Umbrales = field(default_factory=Umbrales)
    nivel_subsidio_esperado: str | None = None


def pesos(monto: Decimal) -> str:
    """$15.000 o $15.000,50"""
    redondo = monto.quantize(Decimal("0.01"))
    entero, _, dec = f"{abs(redondo):,.2f}".partition(".")
    texto = entero.replace(",", ".") + ("" if dec == "00" else "," + dec)
    return ("-$" if redondo < 0 else "$") + texto


def _fecha(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def _periodo(f: Factura) -> str:
    """El mes en que cierra el período: el mismo que usan el proveedor y las herramientas."""
    return f.periodo_hasta.strftime("%m/%Y")


def _clave(tipo: str, *ids: int) -> str:
    return f"{tipo}:{','.join(str(i) for i in sorted(ids))}"


def _por_servicio(facturas: list[Factura]) -> dict[int, list[Factura]]:
    grupos: dict[int, list[Factura]] = defaultdict(list)
    for f in sorted(facturas, key=lambda f: (f.periodo_desde, f.id)):
        grupos[f.servicio.id].append(f)
    return grupos


def _consecutivas(facturas: list[Factura]):
    for grupo in _por_servicio(facturas).values():
        yield from zip(grupo, grupo[1:])


# --- reglas ------------------------------------------------------------------

def lectura_estimada(ctx: Contexto) -> list[Hallazgo]:
    hallazgos = []
    for grupo in _por_servicio(ctx.facturas).values():
        racha: list[Factura] = []
        for f in grupo + [None]:
            if f is not None and f.lectura == Lectura.ESTIMADA:
                racha.append(f)
                continue
            if len(racha) >= ctx.umbrales.estimadas_seguidas:
                prov = racha[0].servicio.proveedor
                hallazgos.append(Hallazgo(
                    "lectura_estimada", Gravedad.PARA_REVISAR,
                    f"{prov} facturó con lectura estimada {len(racha)} períodos seguidos "
                    f"({_periodo(racha[0])} a {_periodo(racha[-1])}). Conviene pedir una lectura real.",
                    {"facturas": [r.id for r in racha]}, _clave("lectura_estimada", racha[0].id)))
            racha = []
    return hallazgos


def recargo_mora(ctx: Contexto) -> list[Hallazgo]:
    vinculos = vincular(ctx.facturas, ctx.pagos)
    pago_de = {fid: pid for pid, fid in vinculos.items()}
    pagos = {p.id: p for p in ctx.pagos}
    hallazgos = []
    for anterior, actual in _consecutivas(ctx.facturas):
        recargos = [c for c in actual.conceptos if c.tipo == TipoConcepto.RECARGO]
        pid = pago_de.get(anterior.id)
        if not recargos or pid is None or pagos[pid].fecha > anterior.vencimiento:
            continue
        p = pagos[pid]
        monto = sum((c.monto for c in recargos), Decimal(0))
        hallazgos.append(Hallazgo(
            "recargo_mora", Gravedad.PARA_REVISAR,
            f"{actual.servicio.proveedor} cobró {pesos(monto)} de recargo en {_periodo(actual)}, pero la "
            f"factura anterior vencía el {_fecha(anterior.vencimiento)} y se pagó el {_fecha(p.fecha)}.",
            {"factura": actual.id, "factura_anterior": anterior.id, "pago": p.id,
             "recargo": str(monto), "vencimiento": anterior.vencimiento.isoformat(),
             "fecha_pago": p.fecha.isoformat()},
            _clave("recargo_mora", actual.id, anterior.id, p.id)))
    return hallazgos


def concepto_nuevo(ctx: Contexto) -> list[Hallazgo]:
    hallazgos = []
    for anterior, actual in _consecutivas(ctx.facturas):
        antes = {normalizar_concepto(c) for c in anterior.conceptos}
        nuevos = [c for c in actual.conceptos
                  if c.tipo != TipoConcepto.RECARGO and c.monto > 0 and normalizar_concepto(c) not in antes]
        if not nuevos:
            continue
        lista = ", ".join(f"{c.descripcion} ({pesos(c.monto)})" for c in nuevos)
        hallazgos.append(Hallazgo(
            "concepto_nuevo", Gravedad.PARA_REVISAR,
            f"La factura de {actual.servicio.proveedor} de {_periodo(actual)} trae conceptos que no estaban "
            f"el período anterior: {lista}.",
            {"factura": actual.id, "factura_anterior": anterior.id,
             "conceptos": [{"descripcion": c.descripcion, "monto": str(c.monto)} for c in nuevos]},
            f"concepto_nuevo:{actual.servicio.id}:"
            + "|".join(sorted(f"{t}/{d}" for t, d in map(normalizar_concepto, nuevos)))))
    return hallazgos


def cobro_duplicado(ctx: Contexto) -> list[Hallazgo]:
    grupos: dict[int, list[Pago]] = defaultdict(list)
    for p in sorted(ctx.pagos, key=lambda p: (p.fecha, p.id)):
        grupos[p.servicio.id].append(p)
    hallazgos = []
    for pagos in grupos.values():
        for i, a in enumerate(pagos):
            for b in pagos[i + 1:]:
                dias = (b.fecha - a.fecha).days
                if dias > ctx.umbrales.dias_duplicado:
                    break
                if a.monto_ars != b.monto_ars:
                    continue
                # sólo con dos números de operación distintos hay prueba de que son dos cobros
                probados = (es_referencia_real(a.referencia) and es_referencia_real(b.referencia)
                            and a.referencia != b.referencia)
                gravedad = Gravedad.PROBABLE_ERROR if dias == 0 and probados else Gravedad.PARA_REVISAR
                cuando = (f"el mismo día, el {_fecha(a.fecha)}" if dias == 0
                          else f"el {_fecha(a.fecha)} y el {_fecha(b.fecha)}")
                hallazgos.append(Hallazgo(
                    "cobro_duplicado", gravedad,
                    f"Dos pagos de {pesos(a.monto_ars)} a {a.servicio.proveedor} {cuando}.",
                    {"pagos": sorted([a.id, b.id]), "monto": str(a.monto_ars),
                     "fechas": [a.fecha.isoformat(), b.fecha.isoformat()]},
                    _clave("cobro_duplicado", a.id, b.id)))
    return hallazgos


def aumento_sin_consumo(ctx: Contexto) -> list[Hallazgo]:
    hallazgos = []
    u = ctx.umbrales
    for anterior, actual in _consecutivas(ctx.facturas):
        if anterior.consumo is None or actual.consumo is None:
            continue
        q0, q1 = anterior.consumo.cantidad, actual.consumo.cantidad
        if anterior.total <= 0 or q0 == 0:
            continue
        aumento = (actual.total - anterior.total) / anterior.total * 100
        variacion = abs(q1 - q0) / q0 * 100
        if aumento > u.aumento_pct and variacion < u.variacion_consumo_pct:
            hallazgos.append(Hallazgo(
                "aumento_sin_consumo", Gravedad.PARA_REVISAR,
                f"{actual.servicio.proveedor} subió {aumento:.0f}% en {_periodo(actual)} "
                f"({pesos(anterior.total)} → {pesos(actual.total)}) con un consumo casi igual "
                f"({q0} → {q1} {actual.consumo.unidad}).",
                {"factura": actual.id, "factura_anterior": anterior.id,
                 "aumento_pct": str(aumento.quantize(Decimal('0.1'))),
                 "variacion_consumo_pct": str(variacion.quantize(Decimal('0.1')))},
                _clave("aumento_sin_consumo", anterior.id, actual.id)))
    return hallazgos


def periodo_irregular(ctx: Contexto) -> list[Hallazgo]:
    hallazgos = []
    for anterior, actual in _consecutivas(ctx.facturas):
        esperado = anterior.periodo_hasta + timedelta(days=1)
        if actual.periodo_desde == esperado:
            continue
        if actual.periodo_desde < esperado:
            detalle = (f"se superpone con el anterior: empieza el {_fecha(actual.periodo_desde)} y el "
                       f"anterior terminaba el {_fecha(anterior.periodo_hasta)}")
        else:
            detalle = (f"deja días sin facturar: el anterior terminaba el {_fecha(anterior.periodo_hasta)} "
                       f"y este empieza el {_fecha(actual.periodo_desde)}")
        hallazgos.append(Hallazgo(
            "periodo_irregular", Gravedad.PARA_REVISAR,
            f"El período de {actual.servicio.proveedor} {detalle}. Puede faltar una factura o haber días "
            "cobrados dos veces.",
            {"factura": actual.id, "factura_anterior": anterior.id},
            _clave("periodo_irregular", anterior.id, actual.id)))
    return hallazgos


def nivel_subsidio(ctx: Contexto) -> list[Hallazgo]:
    esperado = ctx.nivel_subsidio_esperado
    if esperado is None:
        return []
    return [Hallazgo(
        "nivel_subsidio", Gravedad.PARA_REVISAR,
        f"La factura de {f.servicio.proveedor} de {_periodo(f)} figura con nivel {f.nivel_subsidio}, "
        f"pero indicaste {esperado}. Revisá tu inscripción en el registro de subsidios.",
        {"factura": f.id, "nivel_factura": f.nivel_subsidio, "nivel_esperado": esperado},
        _clave("nivel_subsidio", f.id))
        for f in ctx.facturas if f.nivel_subsidio is not None and f.nivel_subsidio != esperado]


def suscripcion_nueva(ctx: Contexto) -> list[Hallazgo]:
    if not ctx.pagos:
        return []
    con_factura = {f.servicio.id for f in ctx.facturas}
    inicio_historia = min(p.fecha for p in ctx.pagos)
    ventana = timedelta(days=ctx.umbrales.dias_suscripcion_nueva)
    primeros: dict[int, Pago] = {}
    for p in sorted(ctx.pagos, key=lambda p: (p.fecha, p.id)):
        primeros.setdefault(p.servicio.id, p)
    hallazgos = []
    for sid, p in primeros.items():
        # Solo si hay historia anterior suficiente: si no, todo parecería nuevo.
        if sid in con_factura or p.fecha < ctx.hoy - ventana or p.fecha - inicio_historia < ventana:
            continue
        hallazgos.append(Hallazgo(
            "suscripcion_nueva", Gravedad.PARA_REVISAR,
            f"Empezaste a pagar {p.servicio.proveedor} el {_fecha(p.fecha)} ({pesos(p.monto_ars)}). "
            "Si no lo reconocés, revisalo.",
            {"servicio": sid, "pago": p.id, "monto": str(p.monto_ars)},
            _clave("suscripcion_nueva", p.id)))
    return hallazgos


def _precio(monto: Decimal, moneda: str) -> str:
    return pesos(monto) if moneda == "ARS" else f"{moneda} {format(monto.normalize(), 'f')}"


def aumento_suscripcion(ctx: Contexto) -> list[Hallazgo]:
    """Un servicio sin facturas que venía cobrando lo mismo y sube.

    Se compara en la moneda del cobro, para que un cambio de cotización no parezca un aumento, y
    hace falta un precio estable (dos pagos iguales seguidos) para no confundir recargas con facturas.
    """
    con_factura = {f.servicio.id for f in ctx.facturas}
    grupos: dict[int, list[Pago]] = defaultdict(list)
    for p in sorted(ctx.pagos, key=lambda p: (p.fecha, p.id)):
        if p.servicio.id not in con_factura:
            grupos[p.servicio.id].append(p)
    hallazgos = []
    for pagos in grupos.values():
        for a, b, actual in zip(pagos, pagos[1:], pagos[2:]):
            if not (a.moneda == b.moneda == actual.moneda and a.monto == b.monto < actual.monto):
                continue
            pct = (actual.monto - b.monto) * 100 / b.monto
            if pct < ctx.umbrales.aumento_suscripcion_pct:
                continue
            hallazgos.append(Hallazgo(
                "aumento_suscripcion", Gravedad.PARA_REVISAR,
                f"{actual.servicio.proveedor} pasó de {_precio(b.monto, b.moneda)} a "
                f"{_precio(actual.monto, actual.moneda)} (+{pct:.0f}%) el {_fecha(actual.fecha)}. "
                "Si no cambiaste de plan, es un aumento de precio.",
                {"servicio": actual.servicio.id, "pagos": [a.id, b.id, actual.id], "moneda": actual.moneda,
                 "anterior": format(b.monto.normalize(), "f"), "actual": format(actual.monto.normalize(), "f")},
                _clave("aumento_suscripcion", actual.id)))
    return hallazgos


REGLAS: list[Callable[[Contexto], list[Hallazgo]]] = [
    cobro_duplicado, recargo_mora, lectura_estimada, aumento_sin_consumo,
    concepto_nuevo, periodo_irregular, nivel_subsidio, suscripcion_nueva, aumento_suscripcion,
]


def correr_reglas(ctx: Contexto) -> list[Hallazgo]:
    return [h for regla in REGLAS for h in regla(ctx)]
