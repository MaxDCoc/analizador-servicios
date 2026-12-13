"""Lo que el server MCP y el panel hacen con las deudas. Los montos salen siempre de acá, nunca del modelo."""

from dataclasses import replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from servicios.deudas.modelo import Deuda, Metodo
from servicios.deudas.plan import AVISO, NoAlcanza, Plan, Resumen, _orden_inicial, calcular_plan, mes_numero
from servicios.deudas.presupuesto import GastoPresupuesto, Presupuesto, calcular_presupuesto
from servicios.modelo import Categoria, Gravedad, Hallazgo
from servicios.repositorio import Repositorio

_SIN = object()
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre")
SUSCRIPCIONES = {Categoria.STREAMING, Categoria.ALMACENAMIENTO}
CONSEJOS_NO_ALCANZA = (
    "Primero los servicios básicos (luz, agua, gas) y los gastos que marcaste como esenciales.",
    "Hablá con cada banco o tarjeta antes del vencimiento y pedí un plan de pagos: suele salir más barato "
    "que atrasarse.",
    "No tomes un préstamo nuevo para pagar otro: la deuda total crece.",
    "Si te cobran de más o no te dan respuesta, podés pedir ayuda gratis en Defensa del Consumidor "
    "(argentina.gob.ar/produccion/defensadelconsumidor).",
)


def pesos(monto: Decimal) -> str:
    """$ 8.000 o $ 8.000,50"""
    redondo = monto.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    entero, _, dec = f"{abs(redondo):,.2f}".partition(".")
    texto = entero.replace(",", ".") + ("" if dec == "00" else "," + dec)
    return ("-$ " if redondo < 0 else "$ ") + texto


def nombre_mes(d: date) -> str:
    return f"{MESES[d.month - 1]} de {d.year}"


def tasa_en_criollo(d: Deuda) -> str | None:
    """La tasa en plata: cuánto cuesta por mes cada $ 100 que se deben."""
    mensual = d.tasa_mensual()
    if not mensual:
        return None
    por_cien = (mensual * 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"Unos $ {str(por_cien).replace('.', ',')} por mes por cada $ 100 que debés."


# --- presupuesto -------------------------------------------------------------

def ver_presupuesto(repo: Repositorio) -> Presupuesto:
    return calcular_presupuesto(repo.config_presupuesto(), repo.servicios(), repo.pagos(), repo.facturas(),
                                repo.gastos_manuales(), repo.gastos_presupuesto())


def configurar_presupuesto(repo: Repositorio, ingreso_mensual=_SIN, colchon_mensual=_SIN, excluidos=_SIN) -> Presupuesto:
    """Cambia sólo lo que se pasa. colchon_mensual=None vuelve al 5% del ingreso."""
    c = repo.config_presupuesto()
    cambios = {k: v for k, v in (("ingreso_mensual", ingreso_mensual), ("colchon_mensual", colchon_mensual),
                                 ("excluidos", excluidos)) if v is not _SIN}
    if "excluidos" in cambios:
        cambios["excluidos"] = tuple(cambios["excluidos"])
    for k in ("ingreso_mensual", "colchon_mensual"):
        if cambios.get(k) is not None and cambios[k] < 0:
            raise ValueError("Los montos del presupuesto no pueden ser negativos.")
    repo.guardar_config_presupuesto(replace(c, **cambios))
    return ver_presupuesto(repo)


def agregar_gasto(repo: Repositorio, descripcion: str, monto: Decimal, esencial: bool = False) -> GastoPresupuesto:
    if monto <= 0:
        raise ValueError("El gasto tiene que ser mayor a cero.")
    return repo.guardar_gasto_presupuesto(GastoPresupuesto(descripcion.strip(), monto, esencial))


def quitar_gasto(repo: Repositorio, id: int) -> None:
    repo.borrar_gasto_presupuesto(id)


# --- plan --------------------------------------------------------------------

def _monto_y_origen(repo: Repositorio, monto: Decimal | None) -> tuple[Decimal, str, Presupuesto]:
    p = ver_presupuesto(repo)
    if monto is not None:
        return monto, "persona", p
    if p.disponible is None:
        raise ValueError("Para armar el plan necesito saber cuánto podés poner por mes para las deudas, "
                         "o cuánto te entra por mes para calcularlo.")
    return max(p.disponible, Decimal(0)), "presupuesto", p


def plan_de_deudas(repo: Repositorio, monto: Decimal | None = None, metodo: Metodo = Metodo.AVALANCHA,
                   hoy: date | None = None) -> dict:
    """El plan o, si no alcanza para los mínimos, qué hacer. Mirarlo no guarda nada."""
    hoy = hoy or date.today()
    monto, origen, presupuesto = _monto_y_origen(repo, monto)
    deudas = repo.deudas()
    r = calcular_plan(deudas, monto, metodo, hoy)
    sin_colchon = False
    if isinstance(r, NoAlcanza) and origen == "presupuesto" and presupuesto.colchon > 0:
        otra = calcular_plan(deudas, monto + presupuesto.colchon, metodo, hoy)
        if isinstance(otra, Plan):
            r, sin_colchon = otra, True
    salida = {"monto_origen": origen, "sin_colchon": sin_colchon, "aviso": AVISO,
              "deudas": [{"deuda": d, "tasa_en_criollo": tasa_en_criollo(d)} for d in deudas],
              "seguido": repo.plan_guardado()}
    if isinstance(r, NoAlcanza):
        return {"tipo": "no_alcanza", "no_alcanza": r, "consejos": list(CONSEJOS_NO_ALCANZA), **salida}
    return {"tipo": "plan", "plan": r, **salida}


def seguir_plan(repo: Repositorio, monto: Decimal, metodo: Metodo, hoy: date | None = None) -> Plan:
    r = calcular_plan(repo.deudas(), monto, metodo, hoy or date.today())
    if isinstance(r, NoAlcanza):
        raise ValueError(f"Con {pesos(monto)} no se cubren los mínimos: faltan {pesos(r.falta)} por mes.")
    repo.guardar_plan(metodo.value, monto, r.fecha_fin)
    return r


def _resumen(deudas: list[Deuda], monto: Decimal, metodo: Metodo, hoy: date) -> Resumen:
    r = calcular_plan(deudas, monto, metodo, hoy)
    if isinstance(r, NoAlcanza):
        raise ValueError(f"Con {pesos(monto)} no se cubren los mínimos: faltan {pesos(r.falta)} por mes.")
    return r.comparacion[metodo.value]


def _diferencia(antes: Resumen, despues: Resumen) -> dict:
    meses = antes.meses - despues.meses if antes.termina and despues.termina else None
    return {"antes": antes, "despues": despues, "meses_menos": meses,
            "intereses_menos": antes.intereses - despues.intereses}


def que_pasa_si(repo: Repositorio, monto: Decimal, metodo: Metodo, pago_unico: Decimal = Decimal(0),
                extra_mensual: Decimal = Decimal(0), hoy: date | None = None) -> dict:
    """Cuánto antes se termina con un pago extra hoy (aguinaldo, una venta) o más plata por mes."""
    if pago_unico < 0 or extra_mensual < 0:
        raise ValueError("El extra no puede ser negativo.")
    hoy = hoy or date.today()
    deudas = repo.deudas()
    antes = _resumen(deudas, monto, metodo, hoy)
    resto, ajustadas = pago_unico, {}
    for d in _orden_inicial([d for d in deudas if d.saldo > 0], metodo):
        aplicado = min(resto, d.saldo)
        ajustadas[d.id] = replace(d, saldo=d.saldo - aplicado)
        resto -= aplicado
    con_extra = [ajustadas.get(d.id, d) for d in deudas]
    despues = _resumen(con_extra, monto + extra_mensual, metodo, hoy)
    return _diferencia(antes, despues)


def suscripciones_vs_deudas(repo: Repositorio, monto: Decimal, metodo: Metodo, hoy: date | None = None) -> list[dict]:
    """Para cada suscripción: cuánto antes se terminaría de pagar si esa plata fuera a las deudas."""
    hoy = hoy or date.today()
    deudas = repo.deudas()
    antes = _resumen(deudas, monto, metodo, hoy)
    salida = []
    categorias = {s.id: s.categoria for s in repo.servicios()}
    for f in ver_presupuesto(repo).fijos:
        if f.servicio_id is None or categorias.get(f.servicio_id) not in SUSCRIPCIONES:
            continue
        despues = _resumen(deudas, monto + f.monto, metodo, hoy)
        salida.append({"servicio": f.descripcion, "servicio_id": f.servicio_id, "por_mes": f.monto,
                       **_diferencia(antes, despues)})
    return sorted(salida, key=lambda s: -s["intereses_menos"])


def carta_para_negociar(repo: Repositorio, deuda_id: int, cuota_posible: Decimal | None = None) -> str:
    """Un texto para pedirle al acreedor un plan de pagos. La persona lo revisa y lo manda."""
    d = repo.deuda(deuda_id)
    propuesta = (f"Hoy puedo pagar {pesos(cuota_posible)} por mes de forma sostenida. "
                 if cuota_posible else "Les pido que me indiquen qué opciones de cuotas tienen disponibles. ")
    tasa = f" (TNA {format((d.tna * 100).normalize(), 'f').replace('.', ',')}%)" if d.tna else ""
    return (
        f"Asunto: Pedido de plan de pagos - {d.nombre}\n\n"
        f"Hola. Soy titular de la {d.nombre}, con un saldo de {pesos(d.saldo)}{tasa}.\n\n"
        "Estoy ordenando mis finanzas y quiero cancelar esta deuda sin atrasarme. "
        f"{propuesta}Quisiera saber si pueden ofrecerme un plan de pagos en cuotas fijas, con una tasa "
        "menor o sin intereses punitorios mientras lo cumpla.\n\n"
        "Les pido que me respondan por escrito con el detalle del plan: cantidad de cuotas, monto de cada una, "
        "tasa y costo financiero total.\n\n"
        "Muchas gracias.\n")


def progreso(repo: Repositorio) -> dict:
    todas = repo.deudas(incluir_pagadas=True)
    abiertas = [d for d in todas if d.pagada is None]
    return {"cerradas": len(todas) - len(abiertas), "total": len(todas),
            "debes": sum((d.saldo for d in abiertas), Decimal(0))}


def _proximo_dia(hoy: date, dia: int) -> date:
    """La próxima fecha con ese día del mes que no quede antes de hoy (31 en un mes corto: el último día)."""
    for n in (1, 2):
        inicio = mes_numero(hoy, n)
        ultimo = date.fromordinal(mes_numero(hoy, n + 1).toordinal() - 1).day
        f = inicio.replace(day=min(dia, ultimo))
        if f >= hoy:
            return f
    return f


def vencimientos(repo: Repositorio, hoy: date | None = None, dias: int = 15) -> list[dict]:
    """Lo que vence en los próximos días: deudas abiertas y la próxima boleta estimada de cada servicio."""
    hoy = hoy or date.today()
    salida = []
    for d in repo.deudas():
        if d.dia_vencimiento:
            minimo = d.minimo()
            salida.append({"fecha": _proximo_dia(hoy, d.dia_vencimiento), "que": d.nombre, "tipo": "deuda",
                           "deuda_id": d.id, "monto": d.saldo, "estimado": False,
                           "detalle": f"Mínimo {pesos(minimo)}" if minimo else "Saldo total"})
    ultimas = {}
    for f in repo.facturas():
        ultimas[f.servicio.id] = f
    for f in ultimas.values():
        salida.append({"fecha": _proximo_dia(hoy, f.vencimiento.day), "que": f.servicio.proveedor,
                       "tipo": "servicio", "servicio_id": f.servicio.id, "monto": f.total, "estimado": True,
                       "detalle": "Estimado por la última boleta"})
    tope = date.fromordinal(hoy.toordinal() + dias)
    return sorted((x for x in salida if x["fecha"] <= tope), key=lambda x: (x["fecha"], x["que"]))


def avisos_de_deudas(repo: Repositorio, hoy: date | None = None, monto: Decimal | None = None) -> list[Hallazgo]:
    """Seguimiento (diseño de deudas, 7): deudas que ya se pueden cerrar y plan que se corrió.
    Se guardan como hallazgos para que aparezcan en "Para revisar"."""
    hoy = hoy or date.today()
    avisos = []
    disponible = ver_presupuesto(repo).disponible
    for d in repo.deudas():
        if disponible is not None and 0 < d.saldo <= disponible:
            avisos.append(Hallazgo(
                "deuda_cerrable", Gravedad.PARA_REVISAR,
                f"La {d.nombre} ({pesos(d.saldo)}) ya se puede cerrar este mes con lo que tenés disponible.",
                {"deuda": d.id, "saldo": str(d.saldo)}, f"deuda_cerrable:{d.id}:{hoy:%Y-%m}"))
    guardado = repo.plan_guardado()
    if guardado and guardado["fecha_fin"]:
        r = calcular_plan(repo.deudas(), monto if monto is not None else guardado["monto"],
                          Metodo(guardado["metodo"]), hoy)
        if isinstance(r, Plan) and r.fecha_fin:
            nuevo, viejo = r.fecha_fin, guardado["fecha_fin"]
            if (nuevo.year * 12 + nuevo.month) - (viejo.year * 12 + viejo.month) > 1:
                avisos.append(Hallazgo(
                    "plan_corrido", Gravedad.PARA_REVISAR,
                    f"Al ritmo de este mes, terminás en {nombre_mes(nuevo)} en vez de {nombre_mes(viejo)}.",
                    {"antes": viejo.isoformat(), "ahora": nuevo.isoformat()}, f"plan_corrido:{nuevo:%Y-%m}"))
    return [repo.guardar_hallazgo(h) for h in avisos]
