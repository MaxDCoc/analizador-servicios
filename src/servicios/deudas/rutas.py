"""Rutas de deudas del panel web: lo mismo que las herramientas MCP, sobre `deudas.operaciones`."""

from datetime import date
from decimal import Decimal

from fastapi import FastAPI
from pydantic import BaseModel

from servicios.deudas import operaciones as op
from servicios.deudas.herramientas import cambios_de_deuda, metodo, monto, monto_obligatorio, nueva_deuda
from servicios.repositorio import Repositorio
from servicios.serializar import a_json


class NuevaDeuda(BaseModel):
    nombre: str
    tipo: str = "otra"
    saldo: str
    tna: str | None = None
    pago_minimo: str | None = None
    cuota: str | None = None
    cuotas_restantes: int | None = None
    dia_vencimiento: int | None = None


class CambioDeuda(BaseModel):
    nombre: str | None = None
    saldo: str | None = None
    tna: str | None = None
    pago_minimo: str | None = None
    cuota: str | None = None
    dia_vencimiento: int | None = None


class Pagada(BaseModel):
    pagada: bool = True


class CambioPresupuesto(BaseModel):
    ingreso_mensual: str | None = None
    colchon_mensual: str | None = None
    colchon_por_defecto: bool = False
    excluir_servicios: list[int] | None = None


class NuevoGasto(BaseModel):
    descripcion: str
    monto: str
    esencial: bool = False


class PlanElegido(BaseModel):
    monto: str
    metodo: str = "avalancha"


def registrar_rutas(app: FastAPI, repo: Repositorio, hoy: date | None = None) -> None:
    def _hoy() -> date:
        return hoy or date.today()

    def _deudas(incluir_pagadas: bool) -> dict:
        deudas = repo.deudas(incluir_pagadas=incluir_pagadas)
        return {"deudas": [{**a_json(d), "tasa_en_criollo": op.tasa_en_criollo(d)} for d in deudas],
                "progreso": a_json(op.progreso(repo))}

    @app.get("/api/deudas")
    def deudas(incluir_pagadas: bool = True):
        return _deudas(incluir_pagadas)

    @app.post("/api/deudas")
    def agregar(d: NuevaDeuda):
        return a_json(repo.guardar_deuda(nueva_deuda(d.nombre, d.tipo, d.saldo, d.tna, d.pago_minimo, d.cuota,
                                                     d.cuotas_restantes, d.dia_vencimiento)))

    @app.patch("/api/deudas/{deuda_id}")
    def editar(deuda_id: int, c: CambioDeuda):
        d = cambios_de_deuda(repo.deuda(deuda_id), c.nombre, c.saldo, c.tna, c.pago_minimo, c.cuota, c.dia_vencimiento)
        return a_json(repo.guardar_deuda(d))

    @app.delete("/api/deudas/{deuda_id}")
    def borrar(deuda_id: int):
        repo.borrar_deuda(deuda_id)
        return {"id": deuda_id, "borrada": True}

    @app.post("/api/deudas/{deuda_id}/pagada")
    def pagada(deuda_id: int, p: Pagada):
        repo.marcar_deuda_pagada(deuda_id, _hoy() if p.pagada else None)
        return _deudas(True)

    @app.get("/api/deudas/{deuda_id}/carta")
    def carta(deuda_id: int, cuota: str | None = None):
        return {"carta": op.carta_para_negociar(repo, deuda_id, monto(cuota))}

    @app.post("/api/deudas/avisos")
    def avisos():
        return {"avisos": a_json(op.avisos_de_deudas(repo, _hoy()))}

    @app.get("/api/presupuesto")
    def presupuesto():
        return a_json(op.ver_presupuesto(repo))

    @app.put("/api/presupuesto")
    def configurar(c: CambioPresupuesto):
        cambios: dict = {}
        if c.ingreso_mensual is not None:
            cambios["ingreso_mensual"] = monto(c.ingreso_mensual, "ingreso_mensual")
        if c.colchon_por_defecto:
            cambios["colchon_mensual"] = None
        elif c.colchon_mensual is not None:
            cambios["colchon_mensual"] = monto(c.colchon_mensual, "colchon_mensual")
        if c.excluir_servicios is not None:
            cambios["excluidos"] = c.excluir_servicios
        return a_json(op.configurar_presupuesto(repo, **cambios))

    @app.post("/api/presupuesto/gastos")
    def agregar_gasto(g: NuevoGasto):
        return a_json(op.agregar_gasto(repo, g.descripcion, monto(g.monto, "monto"), g.esencial))

    @app.delete("/api/presupuesto/gastos/{gasto_id}")
    def quitar_gasto(gasto_id: int):
        op.quitar_gasto(repo, gasto_id)
        return {"id": gasto_id, "quitado": True}

    @app.get("/api/plan")
    def plan(monto_mensual: str | None = None, metodo_pago: str = "avalancha"):
        return a_json(op.plan_de_deudas(repo, monto(monto_mensual), metodo(metodo_pago), _hoy()))

    @app.post("/api/plan")
    def seguir(p: PlanElegido):
        r = op.seguir_plan(repo, monto_obligatorio(p.monto), metodo(p.metodo), _hoy())
        return {"guardado": True, "fecha_fin": a_json(r.fecha_fin)}

    @app.get("/api/plan/que_pasa_si")
    def que_pasa_si(monto_mensual: str, pago_unico: str = "0", extra_mensual: str = "0",
                    metodo_pago: str = "avalancha"):
        return a_json(op.que_pasa_si(repo, monto_obligatorio(monto_mensual), metodo(metodo_pago),
                                     monto(pago_unico) or Decimal(0), monto(extra_mensual) or Decimal(0), _hoy()))

    @app.get("/api/plan/suscripciones")
    def suscripciones(monto_mensual: str, metodo_pago: str = "avalancha"):
        return {"suscripciones": a_json(op.suscripciones_vs_deudas(repo, monto_obligatorio(monto_mensual), metodo(metodo_pago),
                                                                    _hoy()))}

    @app.get("/api/vencimientos")
    def vencimientos(dias: int = 15):
        return {"vencimientos": a_json(op.vencimientos(repo, _hoy(), dias))}
