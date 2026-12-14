"""Datos INVENTADOS para mostrar el panel sin documentos reales (modo demo).

Las fechas salen de `hoy`: las boletas y los pagos cubren los cinco meses anteriores y las deudas
vencen en los próximos días, así la demo nunca envejece.
"""

from datetime import date, timedelta
from decimal import Decimal as D

from servicios.deudas.modelo import Deuda, OrigenTasa, TipoDeuda
from servicios.deudas.operaciones import MESES
from servicios.deudas.presupuesto import ConfigPresupuesto, GastoPresupuesto
from servicios.modelo import (
    Categoria, Concepto, Consumo, Factura, Gravedad, Hallazgo, Lectura, MedioPago, Pago, Servicio, TipoConcepto,
)
from servicios.repositorio import Repositorio


def _mes(hoy: date, atras: int, dia: int = 1) -> date:
    """El día `dia` del mes que está `atras` meses antes del de `hoy` (todos los días usados son <= 28)."""
    total = hoy.year * 12 + hoy.month - 1 - atras
    return date(total // 12, total % 12 + 1, dia)


def _vence_en(hoy: date, dias: int) -> int:
    return min((hoy + timedelta(days=dias)).day, 28)


def sembrar_demo(repo: Repositorio, hoy: date) -> None:
    """Carga en `repo` (que tiene que estar vacío) los servicios, deudas y presupuesto de la demo."""
    luz = repo.obtener_o_crear_servicio(Servicio(Categoria.LUZ, "SECHEEP", "000-DEMO"))
    agua = repo.obtener_o_crear_servicio(Servicio(Categoria.AGUA, "Aguas de Corrientes", "DEMO-1"))
    cel = repo.obtener_o_crear_servicio(Servicio(Categoria.CELULAR, "Personal"))
    net = repo.obtener_o_crear_servicio(Servicio(Categoria.STREAMING, "Netflix"))
    nube = repo.obtener_o_crear_servicio(Servicio(Categoria.ALMACENAMIENTO, "Google One"))

    # luz: una boleta por mes, de hace cinco meses al mes pasado
    for atras, total, kwh in [(5, 31840, 410), (4, 35210, 440), (3, 29960, 380), (2, 33475, 400), (1, 41230, 405)]:
        fijo = D(4120)
        impuestos = (D(total) * D("0.21")).quantize(D(1))
        repo.guardar_factura(Factura(
            luz, _mes(hoy, atras), _mes(hoy, atras, 28), _mes(hoy, atras, 28), _mes(hoy, atras - 1, 12), D(total),
            (Concepto("Cargo fijo", TipoConcepto.CARGO_FIJO, fijo),
             Concepto("Energía", TipoConcepto.CONSUMO, D(total) - fijo - impuestos),
             Concepto("IVA", TipoConcepto.IMPUESTO, impuestos)),
            Lectura.REAL, Consumo(D(kwh), "kWh")))

    # agua: bimestral
    for desde, total in [(5, 12450), (3, 12450)]:
        hasta = desde - 1
        repo.guardar_factura(Factura(
            agua, _mes(hoy, desde), _mes(hoy, hasta, 28), _mes(hoy, hasta, 28), _mes(hoy, hasta - 1, 10), D(total),
            (Concepto("Servicio de agua", TipoConcepto.CARGO_FIJO, D(total)),)))

    for i, (atras, monto) in enumerate([(5, 18990), (4, 18990), (3, 18990), (2, 21490), (1, 21490)]):
        repo.guardar_pago(Pago(cel, _mes(hoy, atras, 5), D(monto), MedioPago.MERCADO_PAGO, referencia=f"DEMO-C{i}"))
    for i, (atras, monto) in enumerate([(5, 8499), (4, 8499), (3, 9999), (2, 9999), (1, 11999)]):
        repo.guardar_pago(Pago(net, _mes(hoy, atras, 14), D(monto), MedioPago.MERCADO_PAGO, referencia=f"DEMO-N{i}"))
    for i, atras in enumerate([3, 2, 1]):
        repo.guardar_pago(Pago(nube, _mes(hoy, atras, 3), D(2399), MedioPago.MERCADO_PAGO, referencia=f"DEMO-G{i}"))

    mes_pasado = MESES[_mes(hoy, 1).month - 1]
    repo.guardar_hallazgo(Hallazgo(
        "aumento_sin_consumo", Gravedad.PARA_REVISAR,
        f"La luz de {mes_pasado} subió $ 7.755 contra el mes anterior, pero consumiste casi lo mismo "
        "(405 kWh contra 400).",
        {}, "demo-luz"))
    repo.guardar_hallazgo(Hallazgo(
        "aumento_suscripcion", Gravedad.PARA_REVISAR, "Netflix pasó de $ 9.999 a $ 11.999 por mes (+20%).",
        {}, "demo-netflix"))
    repo.guardar_hallazgo(Hallazgo(
        "recargo_mora", Gravedad.PROBABLE_ERROR,
        "La boleta de agua trae un recargo por mora, pero el pago anterior figura a término.",
        {}, "demo-agua-mora"))

    repo.guardar_deuda(Deuda("Tarjeta Naranja X", TipoDeuda.TARJETA, D(412300), tna=D("0.96"),
                             tasa_origen=OrigenTasa.RESUMEN, pago_minimo=D(41800),
                             dia_vencimiento=_vence_en(hoy, 4)))
    repo.guardar_deuda(Deuda("Préstamo del banco", TipoDeuda.PRESTAMO, D(268000), tna=D("0.62"),
                             tasa_origen=OrigenTasa.PERSONA, cuota=D(32500), dia_vencimiento=_vence_en(hoy, 9)))
    repo.guardar_deuda(Deuda("Mercado Pago, línea de crédito", TipoDeuda.PRESTAMO, D(95400), tna=D("1.15"),
                             tasa_origen=OrigenTasa.ESTIMADA, cuota=D(18200), dia_vencimiento=_vence_en(hoy, 20)))
    repo.guardar_deuda(Deuda("Tío Rubén", TipoDeuda.OTRA, D(60000), pago_minimo=D(10000)))

    repo.guardar_config_presupuesto(ConfigPresupuesto(ingreso_mensual=D(980000)))
    for descripcion, monto in [("Alquiler", 310000), ("Comida", 260000), ("Colectivo", 38000)]:
        repo.guardar_gasto_presupuesto(GastoPresupuesto(descripcion, D(monto), True))
