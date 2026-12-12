"""Une cada pago con su factura (diseño, 6.3). Ante la duda, no une."""

from collections import defaultdict
from datetime import timedelta

from servicios.modelo import Factura, Pago

MARGEN = timedelta(days=10)


def vincular(facturas: list[Factura], pagos: list[Pago]) -> dict[int, int]:
    """Devuelve {id de pago: id de factura}.

    Un pago se une a una factura del mismo servicio, por el mismo monto, pagado entre la emisión
    y el vencimiento más 10 días. Si un pago o una factura tiene más de un candidato, no se une.
    """
    candidatos: dict[int, list[int]] = defaultdict(list)
    por_factura: dict[int, list[int]] = defaultdict(list)
    for p in pagos:
        for f in facturas:
            if (p.servicio.id == f.servicio.id and p.monto_ars == f.total
                    and f.emision <= p.fecha <= f.vencimiento + MARGEN):
                candidatos[p.id].append(f.id)
                por_factura[f.id].append(p.id)
    return {pid: fids[0] for pid, fids in candidatos.items()
            if len(fids) == 1 and len(por_factura[fids[0]]) == 1}
