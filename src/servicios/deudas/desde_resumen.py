"""Cada resumen de tarjeta nuevo pone al día la deuda de esa tarjeta (diseño de deudas, 5.2)."""

from dataclasses import replace

from servicios.deudas.modelo import Deuda, OrigenDeuda, OrigenTasa, TipoDeuda
from servicios.lectores.base import Duda, ResumenTarjeta
from servicios.repositorio import Repositorio


def actualizar_deuda_desde_resumen(repo: Repositorio, r: ResumenTarjeta) -> list[Duda]:
    """Crea o actualiza la deuda del acreedor. Un resumen más viejo que el último no cambia nada.
    Total en cero: la deuda queda pagada. Total mayor a cero: si estaba pagada, se reabre."""
    avisos = []
    if r.total_usd:
        avisos.append(Duda("dolares", f"Tenés US$ {r.total_usd} en la {r.acreedor} que el plan no incluye: "
                                      "el plan trabaja sólo en pesos."))
    actual = repo.deuda_de_acreedor(r.acreedor)
    if actual is not None and actual.actualizada is not None and r.cierre <= actual.actualizada:
        return avisos
    base = actual or Deuda(r.acreedor, TipoDeuda.TARJETA, r.total, origen=OrigenDeuda.RESUMEN, acreedor=r.acreedor)
    nueva = replace(
        base, saldo=r.total, pago_minimo=r.minimo, dia_vencimiento=r.vencimiento.day, actualizada=r.cierre,
        cargos_futuros=r.cuotas_a_vencer, pagada=r.cierre if r.total <= 0 else None,
        **({"tna": r.tna, "tem": r.tem, "tasa_origen": OrigenTasa.RESUMEN} if r.tna is not None else {}),
        **({"tna_punitoria": r.tna_punitoria} if r.tna_punitoria is not None else {}))
    repo.guardar_deuda(nueva)
    return avisos
