"""Presupuesto: cuánto entra, cuánto se va en fijos y cuánto queda para las deudas (diseño de deudas, 5.3)."""

from collections import defaultdict
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from servicios.modelo import Categoria, Factura, GastoManual, Pago, Servicio

ESENCIALES = {Categoria.LUZ, Categoria.AGUA, Categoria.GAS}
COLCHON_POR_DEFECTO = Decimal("0.05")  # del ingreso; la persona lo cambia


@dataclass(frozen=True)
class ConfigPresupuesto:
    ingreso_mensual: Decimal | None = None
    colchon_mensual: Decimal | None = None  # None = 5% del ingreso
    excluidos: tuple[int, ...] = ()  # servicios que la persona sacó de los fijos


@dataclass(frozen=True)
class GastoPresupuesto:
    descripcion: str
    monto: Decimal
    esencial: bool = False
    id: int | None = None


@dataclass(frozen=True)
class GastoFijo:
    descripcion: str
    monto: Decimal
    origen: str  # "servicio" o "manual"
    esencial: bool
    excluido: bool = False
    servicio_id: int | None = None


@dataclass(frozen=True)
class Presupuesto:
    ingreso: Decimal | None
    fijos: tuple[GastoFijo, ...]
    total_fijos: Decimal
    agregados: tuple[GastoPresupuesto, ...]
    total_agregados: Decimal
    colchon: Decimal
    meta_colchon: Decimal  # un mes de luz, agua y gas
    disponible: Decimal | None


def _centavos(d: Decimal) -> Decimal:
    return d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _promedio_ultimos_meses(montos_por_mes: dict, meses: int = 3) -> Decimal:
    ultimos = sorted(montos_por_mes)[-meses:]
    return _centavos(sum((montos_por_mes[m] for m in ultimos), Decimal(0)) / len(ultimos))


def calcular_presupuesto(config: ConfigPresupuesto, servicios: list[Servicio], pagos: list[Pago],
                         facturas: list[Factura], gastos_manuales: list[GastoManual],
                         gastos: list[GastoPresupuesto]) -> Presupuesto:
    pagos_por_mes: dict[int, dict] = defaultdict(lambda: defaultdict(Decimal))
    for p in pagos:
        pagos_por_mes[p.servicio.id][(p.fecha.year, p.fecha.month)] += p.monto_ars
    facturas_por_mes: dict[int, dict] = defaultdict(lambda: defaultdict(Decimal))
    for f in facturas:
        facturas_por_mes[f.servicio.id][(f.periodo_hasta.year, f.periodo_hasta.month)] += f.total

    fijos = []
    for s in servicios:
        meses = pagos_por_mes.get(s.id) or facturas_por_mes.get(s.id)
        if not meses:
            continue
        fijos.append(GastoFijo(s.proveedor, _promedio_ultimos_meses(meses), "servicio",
                               s.categoria in ESENCIALES, s.id in config.excluidos, s.id))
    for g in gastos_manuales:
        monto = g.monto if g.frecuencia == "mensual" else _centavos(g.monto / 12)
        fijos.append(GastoFijo(g.descripcion, monto, "manual", g.categoria in ESENCIALES))

    total_fijos = sum((f.monto for f in fijos if not f.excluido), Decimal(0))
    total_agregados = sum((g.monto for g in gastos), Decimal(0))
    ingreso = config.ingreso_mensual
    if config.colchon_mensual is not None:
        colchon = config.colchon_mensual
    else:
        colchon = _centavos(ingreso * COLCHON_POR_DEFECTO) if ingreso else Decimal(0)
    meta = sum((f.monto for f in fijos if f.esencial and not f.excluido and f.origen == "servicio"), Decimal(0))
    disponible = None if ingreso is None else ingreso - total_fijos - total_agregados - colchon
    return Presupuesto(ingreso, tuple(fijos), total_fijos, tuple(gastos), total_agregados, colchon, meta, disponible)
