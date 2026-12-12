from datetime import date
from decimal import Decimal

import pytest

from fabricas import factura_luz, pago
from servicios.modelo import Categoria, EstadoHallazgo, GastoManual, Gravedad, Hallazgo, MedioPago, Servicio
from servicios.repositorio import Repositorio


def test_factura_ida_y_vuelta(repo):
    f = factura_luz(3, kwh="200", precio_kwh="100", nivel_subsidio="N2")
    guardada = repo.guardar_factura(f)
    [leida] = repo.facturas()
    assert leida.total == f.total and leida.conceptos == f.conceptos and leida.consumo == f.consumo
    assert leida.periodo_hasta == f.periodo_hasta and leida.nivel_subsidio == "N2"
    assert guardada.id is not None and leida.servicio.id is not None


def test_misma_factura_del_mismo_periodo_no_se_duplica(repo):
    assert repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100")) is not None
    assert repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100")) is None
    assert len(repo.facturas()) == 1


def test_facturas_se_ordenan_por_periodo_y_filtran_por_servicio(repo):
    repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100"))
    repo.guardar_factura(factura_luz(2, kwh="200", precio_kwh="100"))
    repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000"))
    sid = repo.facturas()[0].servicio.id
    assert [f.periodo_desde.month for f in repo.facturas(sid)] == [2, 3]
    assert len(repo.servicios()) == 2


def test_pago_identico_no_se_duplica(repo):
    assert repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000")) is not None
    assert repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000")) is None
    assert repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000", medio=MedioPago.MANUAL)) is not None
    assert len(repo.pagos()) == 2


def test_pagos_identicos_con_distinta_referencia_son_dos_cobros(repo):
    # dos cobros iguales el mismo día por Mercado Pago: cada uno trae su número de operación
    assert repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000", referencia="op-1")) is not None
    assert repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000", referencia="op-2")) is not None
    assert repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000", referencia="op-2")) is None
    assert [p.referencia for p in repo.pagos()] == ["op-1", "op-2"]


def test_mismo_pago_con_y_sin_referencia_es_uno_solo(repo):
    # un export trae el número de operación y otro no: es el mismo pago
    assert repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000")) is not None
    assert repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000", referencia="op-1")) is None
    assert [p.referencia for p in repo.pagos()] == ["op-1"]
    assert repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000")) is None
    assert len(repo.pagos()) == 1


def test_escritura_de_otro_hilo_espera_a_que_termine_la_transaccion(repo):
    import threading
    import time
    h = repo.guardar_hallazgo(Hallazgo("x", Gravedad.PARA_REVISAR, "x", {}, clave="k1"))
    with pytest.raises(RuntimeError):
        with repo.transaccion():
            repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100"))
            hilo = threading.Thread(target=repo.marcar_hallazgo, args=(h.id, EstadoHallazgo.DESCARTADO))
            hilo.start()
            time.sleep(0.2)
            assert hilo.is_alive()  # bloqueado hasta que termine la transacción
            raise RuntimeError("la carga falla")
    hilo.join(5)
    assert repo.facturas() == []
    assert repo.hallazgo(h.id).estado == EstadoHallazgo.DESCARTADO


def test_pago_en_dolares_ida_y_vuelta(repo):
    repo.guardar_pago(pago("Netflix", date(2026, 3, 1), "10", moneda="USD", tipo_cambio=Decimal("1200")))
    [p] = repo.pagos()
    assert p.monto_ars == Decimal("12000")


def test_gasto_manual(repo):
    repo.guardar_gasto_manual(GastoManual("YouTube Premium", Decimal("5000"), "mensual"))
    assert repo.gastos_manuales()[0].monto == Decimal("5000")


def test_hallazgo_con_misma_clave_conserva_estado(repo):
    h = repo.guardar_hallazgo(Hallazgo("cobro_duplicado", Gravedad.PROBABLE_ERROR, "x", {}, clave="k1"))
    repo.marcar_hallazgo(h.id, EstadoHallazgo.DESCARTADO)
    otra_vez = repo.guardar_hallazgo(Hallazgo("cobro_duplicado", Gravedad.PROBABLE_ERROR, "x", {}, clave="k1"))
    assert otra_vez.estado == EstadoHallazgo.DESCARTADO
    assert repo.hallazgos() == []
    assert repo.hallazgo(h.id).estado == EstadoHallazgo.DESCARTADO


def test_marcar_hallazgo_inexistente_falla(repo):
    with pytest.raises(KeyError):
        repo.marcar_hallazgo(999, EstadoHallazgo.REVISADO)


def test_documento_cargado(repo):
    assert not repo.documento_cargado("abc")
    repo.registrar_documento("abc", "factura.pdf")
    assert repo.documento_cargado("abc")


def test_datos_de_otro_usuario_no_se_ven(tmp_path):
    a = Repositorio(tmp_path / "db.sqlite", usuario_id=1)
    b = Repositorio(tmp_path / "db.sqlite", usuario_id=2)
    a.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100"))
    assert b.facturas() == [] and b.servicios() == []


def test_pago_sin_cuenta_usa_el_servicio_del_mismo_proveedor(repo):
    # las boletas traen número de cuenta; los movimientos de Mercado Pago no
    con_cuenta = repo.obtener_o_crear_servicio(Servicio(Categoria.AGUA, "Aguas de Corrientes", "123"))
    sin_cuenta = repo.obtener_o_crear_servicio(Servicio(Categoria.AGUA, "Aguas de Corrientes"))
    assert (sin_cuenta.id, sin_cuenta.cuenta) == (con_cuenta.id, "123")
    assert len(repo.servicios()) == 1


def test_factura_con_cuenta_completa_el_servicio_creado_por_un_pago(repo):
    sin_cuenta = repo.obtener_o_crear_servicio(Servicio(Categoria.AGUA, "Aguas de Corrientes"))
    con_cuenta = repo.obtener_o_crear_servicio(Servicio(Categoria.AGUA, "Aguas de Corrientes", "123"))
    assert (con_cuenta.id, con_cuenta.cuenta) == (sin_cuenta.id, "123")
    assert len(repo.servicios()) == 1


def test_dos_cuentas_del_mismo_proveedor_no_se_mezclan(repo):
    a = repo.obtener_o_crear_servicio(Servicio(Categoria.LUZ, "SECHEEP", "1"))
    b = repo.obtener_o_crear_servicio(Servicio(Categoria.LUZ, "SECHEEP", "2"))
    assert a.id != b.id
    # con dos cuentas, un pago sin cuenta no se puede asignar a ninguna
    c = repo.obtener_o_crear_servicio(Servicio(Categoria.LUZ, "SECHEEP"))
    assert c.id not in (a.id, b.id)
