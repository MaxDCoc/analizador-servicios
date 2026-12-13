"""El plan para salir de deudas: una simulación mes a mes, sin base de datos (diseño de deudas, 6).

Cada mes: se suman las cuotas a vencer de ese mes, se paga el mínimo de cada deuda, lo que sobra
va entero a la primera según el método (y si la cierra, a la siguiente), y después corre el interés
sobre lo que quedó sin pagar. Así una tarjeta pagada entera al vencimiento no paga interés.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from servicios.deudas.modelo import Deuda, Metodo

AVISO = "No es asesoramiento financiero profesional."
MAX_MESES = 600
CENTAVO = Decimal("0.01")


@dataclass(frozen=True)
class CierreDeuda:
    id: int | None
    nombre: str
    orden: int
    mes: int | None  # en qué mes del plan queda en cero (1 = este mes); None = no se cierra
    fecha: date | None
    intereses: Decimal


@dataclass(frozen=True)
class Resumen:
    termina: bool
    meses: int | None
    fecha_fin: date | None
    intereses: Decimal


@dataclass(frozen=True)
class Plan:
    metodo: Metodo
    monto_mensual: Decimal
    termina: bool
    meses: int | None
    fecha_fin: date | None  # primer día del último mes de pago
    intereses: Decimal
    deudas: tuple[CierreDeuda, ...]  # en el orden en que el método las ataca
    meses_fechas: tuple[date, ...]
    serie: tuple[tuple[Decimal, ...], ...]  # fila 0 = hoy; una columna por deuda, en el orden de `deudas`
    comparacion: dict[str, Resumen] = field(hash=False)
    necesario_para_que_baje: Decimal | None = None
    aviso: str = AVISO


@dataclass(frozen=True)
class NoAlcanza:
    monto_mensual: Decimal
    minimos: Decimal
    falta: Decimal
    prioridad: tuple[str, ...]  # primero la que más cuesta atrasar
    aviso: str = AVISO


def mes_numero(desde: date, n: int) -> date:
    """El primer día del n-ésimo mes del plan (1 = el mes de `desde`)."""
    indice = desde.year * 12 + desde.month - 1 + n - 1
    return date(indice // 12, indice % 12 + 1, 1)


def _redondear(d: Decimal) -> Decimal:
    return d.quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _orden_inicial(deudas: list[Deuda], metodo: Metodo) -> list[Deuda]:
    if metodo is Metodo.AVALANCHA:
        return sorted(deudas, key=lambda d: (-d.tasa_mensual(), d.nombre))
    return sorted(deudas, key=lambda d: (d.saldo, d.nombre))


@dataclass
class _Corrida:
    termina: bool
    meses: int | None
    intereses: list[Decimal]
    cierres: list[int | None]
    serie: list[tuple[Decimal, ...]]
    interes_primer_mes: Decimal


def _correr(deudas: list[Deuda], monto: Decimal, metodo: Metodo, desde: date, extra: bool = True) -> _Corrida:
    """Sin `extra`, cada deuda recibe sólo su mínimo: lo que libera una deuda cerrada no pasa a otra."""
    saldos = [d.saldo for d in deudas]
    intereses = [Decimal(0)] * len(deudas)
    cierres: list[int | None] = [None] * len(deudas)
    serie = [tuple(saldos)]
    interes_primer_mes = Decimal(0)
    inicio = mes_numero(desde, 1)
    pendientes = [{mes_numero(f, 1): m for f, m in d.cargos_futuros if mes_numero(f, 1) >= inicio}
                  for d in deudas]
    for n in range(1, MAX_MESES + 1):
        este_mes = mes_numero(desde, n)
        antes = sum(saldos)
        hubo_cargos = False
        for i, cargos in enumerate(pendientes):
            if este_mes in cargos:
                saldos[i] += cargos.pop(este_mes)
                hubo_cargos = True
                cierres[i] = None
        disponible = monto
        for i, d in enumerate(deudas):
            pago = min(d.minimo(), saldos[i], disponible)
            saldos[i] -= pago
            disponible -= pago
        if not extra:
            prioridad = []
        elif metodo is Metodo.BOLA_DE_NIEVE:
            prioridad = sorted(range(len(deudas)), key=lambda i: (saldos[i], deudas[i].nombre))
        else:
            prioridad = range(len(deudas))
        for i in prioridad:
            if disponible <= 0:
                break
            pago = min(saldos[i], disponible)
            saldos[i] -= pago
            disponible -= pago
        interes_mes = Decimal(0)
        for i, d in enumerate(deudas):
            if saldos[i] > 0:
                interes = _redondear(saldos[i] * d.tasa_mensual())
                saldos[i] = _redondear(saldos[i] + interes)
                intereses[i] += interes
                interes_mes += interes
            elif cierres[i] is None:
                cierres[i] = n
        if n == 1:
            interes_primer_mes = interes_mes
        serie.append(tuple(saldos))
        if all(s <= 0 for s in saldos) and not any(pendientes):
            return _Corrida(True, n, intereses, cierres, serie, interes_primer_mes)
        # En cero esperando una cuota a vencer no es "no baja": hay que seguir hasta pagarla.
        esperando_cargo = sum(saldos) <= 0 and any(pendientes)
        if not hubo_cargos and not esperando_cargo and sum(saldos) >= antes:
            return _Corrida(False, None, intereses, cierres, serie, interes_primer_mes)
    return _Corrida(False, None, intereses, cierres, serie, interes_primer_mes)


def _resumen(c: _Corrida, desde: date) -> Resumen:
    fin = mes_numero(desde, c.meses) if c.termina and c.meses else None
    return Resumen(c.termina, c.meses, fin, sum(c.intereses, Decimal(0)))


def calcular_plan(deudas: list[Deuda], monto_mensual: Decimal, metodo: Metodo, desde: date) -> Plan | NoAlcanza:
    abiertas = [d for d in deudas if d.pagada is None and (d.saldo > 0 or d.cargos_futuros)]
    minimos = sum((min(d.minimo(), d.saldo) for d in abiertas), Decimal(0))
    if monto_mensual < minimos:
        def costo_de_atrasarse(d: Deuda) -> Decimal:
            return d.tna_punitoria if d.tna_punitoria is not None else d.tna or Decimal(0)
        prioridad = sorted(abiertas, key=lambda d: (-costo_de_atrasarse(d), d.nombre))
        return NoAlcanza(monto_mensual, minimos, minimos - monto_mensual, tuple(d.nombre for d in prioridad))

    if not abiertas:
        vacio = Resumen(True, 0, None, Decimal(0))
        return Plan(metodo, monto_mensual, True, 0, None, Decimal(0), (), (), ((),),
                    {"avalancha": vacio, "bola_de_nieve": vacio, "solo_minimos": vacio})

    corridas = {m.value: _correr(_orden_inicial(abiertas, m), monto_mensual, m, desde) for m in Metodo}
    solo = _correr(_orden_inicial(abiertas, Metodo.AVALANCHA), minimos, Metodo.AVALANCHA, desde, extra=False)
    comparacion = {k: _resumen(c, desde) for k, c in corridas.items()}
    comparacion["solo_minimos"] = _resumen(solo, desde)

    ordenadas = _orden_inicial(abiertas, metodo)
    c = corridas[metodo.value]
    cierres = tuple(
        CierreDeuda(d.id, d.nombre, i + 1, c.cierres[i],
                    mes_numero(desde, c.cierres[i]) if c.cierres[i] else None, c.intereses[i])
        for i, d in enumerate(ordenadas))
    propio = comparacion[metodo.value]
    return Plan(
        metodo=metodo, monto_mensual=monto_mensual, termina=c.termina, meses=c.meses if c.termina else None,
        fecha_fin=propio.fecha_fin, intereses=propio.intereses, deudas=cierres,
        meses_fechas=tuple(mes_numero(desde, n) for n in range(1, len(c.serie))),
        serie=tuple(c.serie), comparacion=comparacion,
        necesario_para_que_baje=None if c.termina else max(minimos, c.interes_primer_mes) + 1)
