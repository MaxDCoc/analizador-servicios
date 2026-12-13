"""Herramientas MCP de deudas. Traducen y validan entradas; los cálculos son de `deudas.operaciones`."""

from dataclasses import replace
from datetime import date
from decimal import Decimal, InvalidOperation

from servicios.deudas import operaciones as op
from servicios.deudas.modelo import Deuda, Metodo, OrigenTasa, TipoDeuda
from servicios.montos import parsear_monto
from servicios.repositorio import Repositorio
from servicios.serializar import a_json

INSTRUCCIONES_DEUDAS = (
    " Deudas: el plan, el presupuesto y las comparaciones los calcula el server; no hagas cuentas propias. "
    "Hablá sin juzgar, en lenguaje simple, explicá la TNA con 'tasa_en_criollo' y aclará siempre que no es "
    "asesoramiento financiero profesional. Nunca recomiendes tomar un préstamo nuevo ni un producto financiero."
)


def monto(texto: str | None, campo: str = "monto") -> Decimal | None:
    if texto is None or str(texto).strip() == "":
        return None
    try:
        valor = parsear_monto(str(texto))
    except (ValueError, ArithmeticError):
        raise ValueError(f"{campo}: no entiendo el monto {texto!r}. Escribilo como 15000 o 15.000,50.") from None
    if not valor.is_finite():
        raise ValueError(f"{campo}: no entiendo el monto {texto!r}. Escribilo como 15000 o 15.000,50.")
    if valor < 0:
        raise ValueError(f"{campo}: el monto no puede ser negativo.")
    return valor


def monto_obligatorio(texto: str | None, campo: str = "monto") -> Decimal:
    valor = monto(texto, campo)
    if valor is None:
        raise ValueError(f"{campo}: falta el monto. Escribilo como 15000 o 15.000,50.")
    return valor


def tasa(texto: str | None) -> Decimal | None:
    """La tasa en porcentaje: "83", "83%" o "83,05" → 0.8305."""
    if texto is None or str(texto).strip() == "":
        return None
    limpio = str(texto).strip().removesuffix("%").strip().replace(",", ".")
    try:
        valor = Decimal(limpio)
    except InvalidOperation:
        raise ValueError(f"No entiendo la tasa {texto!r}. Escribila en porcentaje, por ejemplo 83 o 83,5.") from None
    if not valor.is_finite() or not 0 <= valor <= 1000:
        raise ValueError("La tasa tiene que estar entre 0 y 1000 (en porcentaje anual).")
    return valor / 100


def metodo(texto: str | None) -> Metodo:
    try:
        return Metodo(texto or "avalancha")
    except ValueError:
        raise ValueError("El método es 'avalancha' (la que más interés cobra primero) o 'bola_de_nieve' "
                         "(la más chica primero).") from None


def tipo(texto: str) -> TipoDeuda:
    try:
        return TipoDeuda(texto)
    except ValueError:
        raise ValueError("El tipo es 'tarjeta', 'prestamo' u 'otra'.") from None


def dia(valor: int | None) -> int | None:
    if valor is not None and not 1 <= valor <= 31:
        raise ValueError("El día de vencimiento va de 1 a 31.")
    return valor


def nueva_deuda(nombre: str, tipo_: str, saldo: str, tna: str | None = None, pago_minimo: str | None = None,
                cuota: str | None = None, cuotas_restantes: int | None = None,
                dia_vencimiento: int | None = None) -> Deuda:
    if not (nombre or "").strip():
        raise ValueError("La deuda necesita un nombre.")
    s = monto_obligatorio(saldo, "saldo")
    t = tasa(tna)
    return Deuda(nombre.strip(), tipo(tipo_), s, tna=t, tasa_origen=OrigenTasa.PERSONA if t is not None else None,
                 pago_minimo=monto(pago_minimo, "pago_minimo"), cuota=monto(cuota, "cuota"),
                 cuotas_restantes=cuotas_restantes, dia_vencimiento=dia(dia_vencimiento), actualizada=date.today())


def cambios_de_deuda(d: Deuda, nombre=None, saldo=None, tna=None, pago_minimo=None, cuota=None,
                     dia_vencimiento=None) -> Deuda:
    cambios: dict = {}
    if nombre:
        cambios["nombre"] = nombre.strip()
    if saldo is not None:
        cambios["saldo"] = monto_obligatorio(saldo, "saldo")
    if tna is not None:
        cambios["tna"], cambios["tasa_origen"] = tasa(tna), OrigenTasa.PERSONA
    if pago_minimo is not None:
        cambios["pago_minimo"] = monto(pago_minimo, "pago_minimo")
    if cuota is not None:
        cambios["cuota"] = monto(cuota, "cuota")
    if dia_vencimiento is not None:
        cambios["dia_vencimiento"] = dia(dia_vencimiento)
    return replace(d, **cambios)


def registrar(server, repo: Repositorio, seguro) -> None:
    @server.tool()
    @seguro
    def listar_deudas(incluir_pagadas: bool = False) -> dict:
        """Las deudas con su id, saldo, tasa, mínimo y de dónde salió cada dato (resumen o cargada a mano),
        más cuántas se cerraron y cuánto se debe en total."""
        deudas = repo.deudas(incluir_pagadas=incluir_pagadas)
        return {"deudas": [{**a_json(d), "tasa_en_criollo": op.tasa_en_criollo(d)} for d in deudas],
                "progreso": a_json(op.progreso(repo))}

    @server.tool()
    @seguro
    def agregar_deuda(nombre: str, tipo: str, saldo: str, tna: str | None = None, pago_minimo: str | None = None,
                      cuota: str | None = None, cuotas_restantes: int | None = None,
                      dia_vencimiento: int | None = None) -> dict:
        """Carga una deuda a mano: un préstamo, una tarjeta que no se lee sola, o lo que se le debe a un familiar.
        tipo: 'tarjeta', 'prestamo' u 'otra'. tna en porcentaje anual ('95'); si no se sabe, dejala vacía y
        avisá que el plan la toma sin interés. Montos en pesos ('15.000')."""
        return a_json(repo.guardar_deuda(nueva_deuda(nombre, tipo, saldo, tna, pago_minimo, cuota, cuotas_restantes,
                                                     dia_vencimiento)))

    @server.tool()
    @seguro
    def editar_deuda(id: int, saldo: str | None = None, tna: str | None = None, pago_minimo: str | None = None,
                     cuota: str | None = None, dia_vencimiento: int | None = None, nombre: str | None = None) -> dict:
        """Corrige datos de una deuda. Sólo cambia lo que se pasa."""
        d = cambios_de_deuda(repo.deuda(id), nombre, saldo, tna, pago_minimo, cuota, dia_vencimiento)
        return a_json(repo.guardar_deuda(d))

    @server.tool()
    @seguro
    def marcar_deuda_pagada(id: int, pagada: bool = True) -> dict:
        """Marca una deuda como cerrada (o la vuelve a abrir con pagada=false)."""
        repo.marcar_deuda_pagada(id, date.today() if pagada else None)
        return {"id": id, "pagada": pagada, "progreso": a_json(op.progreso(repo))}

    @server.tool()
    @seguro
    def ver_presupuesto() -> dict:
        """Ingreso, gastos fijos (servicios y gastos manuales), gastos agregados, colchón y lo que queda para deudas."""
        return a_json(op.ver_presupuesto(repo))

    @server.tool()
    @seguro
    def configurar_presupuesto(ingreso_mensual: str | None = None, colchon_mensual: str | None = None,
                               excluir_servicios: list[int] | None = None) -> dict:
        """Cambia el ingreso mensual, el colchón para imprevistos (por defecto 5% del ingreso; '0' lo saca) o
        qué servicios no cuentan como gasto fijo. Sólo cambia lo que se pasa."""
        cambios: dict = {}
        if ingreso_mensual is not None:
            cambios["ingreso_mensual"] = monto(ingreso_mensual, "ingreso_mensual")
        if colchon_mensual is not None:
            cambios["colchon_mensual"] = monto(colchon_mensual, "colchon_mensual")
        if excluir_servicios is not None:
            cambios["excluidos"] = excluir_servicios
        return a_json(op.configurar_presupuesto(repo, **cambios))

    @server.tool()
    @seguro
    def agregar_gasto(descripcion: str, monto_mensual: str, esencial: bool = False) -> dict:
        """Agrega un gasto mensual al presupuesto (alquiler, comida, transporte). esencial=true si no se puede dejar."""
        return a_json(op.agregar_gasto(repo, descripcion, monto(monto_mensual, "monto_mensual"), esencial))

    @server.tool()
    @seguro
    def quitar_gasto(id: int) -> dict:
        """Saca un gasto del presupuesto."""
        op.quitar_gasto(repo, id)
        return {"id": id, "quitado": True}

    @server.tool()
    @seguro
    def plan_de_deudas(monto_mensual: str | None = None, metodo_pago: str = "avalancha") -> dict:
        """El plan para salir de deudas: en qué orden pagar, cuándo se termina, cuánto de intereses, y la
        comparación con el otro método y con pagar sólo el mínimo. Sin monto usa lo que queda del presupuesto.
        metodo_pago: 'avalancha' (primero la que más interés cobra, paga menos intereses) o 'bola_de_nieve'
        (primero la más chica, cierra deudas antes). Si no alcanza para los mínimos, devuelve qué hacer."""
        return a_json(op.plan_de_deudas(repo, monto(monto_mensual), metodo(metodo_pago)))

    @server.tool()
    @seguro
    def seguir_plan(monto_mensual: str, metodo_pago: str = "avalancha") -> dict:
        """Guarda el plan que la persona decidió seguir; los avisos de seguimiento comparan contra este."""
        p = op.seguir_plan(repo, monto_obligatorio(monto_mensual), metodo(metodo_pago))
        return {"guardado": True, "fecha_fin": a_json(p.fecha_fin), "aviso": p.aviso}

    @server.tool()
    @seguro
    def que_pasa_si(monto_mensual: str, pago_unico: str = "0", extra_mensual: str = "0",
                    metodo_pago: str = "avalancha") -> dict:
        """Cuánto antes se termina y cuántos intereses se ahorran con un pago extra hoy (aguinaldo, una venta)
        o con más plata por mes."""
        return a_json(op.que_pasa_si(repo, monto_obligatorio(monto_mensual), metodo(metodo_pago),
                                     monto(pago_unico) or Decimal(0), monto(extra_mensual) or Decimal(0)))

    @server.tool()
    @seguro
    def suscripciones_vs_deudas(monto_mensual: str, metodo_pago: str = "avalancha") -> dict:
        """Para cada suscripción (streaming, almacenamiento): cuánto antes se saldrían las deudas si esa plata
        fuera al plan. Es información para decidir, no una recomendación de dar de baja nada."""
        return {"suscripciones": a_json(op.suscripciones_vs_deudas(repo, monto_obligatorio(monto_mensual), metodo(metodo_pago)))}

    @server.tool()
    @seguro
    def carta_para_negociar(deuda_id: int, cuota_posible: str | None = None) -> dict:
        """Un texto para pedirle al banco o tarjeta un plan de pagos. La persona lo revisa y lo manda ella."""
        return {"carta": op.carta_para_negociar(repo, deuda_id, monto(cuota_posible))}

    @server.tool()
    @seguro
    def vencimientos(dias: int = 15) -> dict:
        """Lo que vence en los próximos días: tarjetas, préstamos y la próxima boleta estimada de cada servicio."""
        return {"vencimientos": a_json(op.vencimientos(repo, dias=dias))}

    @server.tool()
    @seguro
    def avisos_de_deudas() -> dict:
        """Revisa el seguimiento: deudas que ya se pueden cerrar y si el plan elegido se corrió."""
        return {"avisos": a_json(op.avisos_de_deudas(repo))}
