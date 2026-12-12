"""Server MCP: una capa fina sobre el núcleo. No calcula nada; traduce y valida entradas."""

import functools
import re
from dataclasses import fields, is_dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from servicios import operaciones
from servicios.carga import cargar
from servicios.configuracion import nivel_subsidio, ruta_base
from servicios.fuentes.archivo import documentos_de
from servicios.lectores import LECTORES
from servicios.modelo import Categoria, EstadoHallazgo, GastoManual
from servicios.montos import parsear_monto
from servicios.repositorio import Repositorio

INSTRUCCIONES = (
    "Analiza las facturas y pagos de servicios del usuario (luz, agua, internet, celular, suscripciones). "
    "Todos los montos y porcentajes vienen calculados por el server: usalos tal cual, no los recalcules. "
    "Un hallazgo 'para_revisar' no es un error confirmado; presentalo como algo a revisar."
)


def a_json(valor):
    """Dataclasses, Decimal, fechas y enums a tipos JSON. Los montos salen como texto."""
    if isinstance(valor, Decimal):
        texto = format(valor.normalize(), "f")
        return "0" if texto == "-0" else texto
    if isinstance(valor, Enum):
        return valor.value
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, Path):
        return str(valor)
    if is_dataclass(valor):
        return {f.name: a_json(getattr(valor, f.name)) for f in fields(valor)}
    if isinstance(valor, dict):
        return {str(k): a_json(v) for k, v in valor.items()}
    if isinstance(valor, (list, tuple, set)):
        return [a_json(v) for v in valor]
    return valor


def _mes(texto: str) -> date:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", texto or ""):
        raise ValueError(f"Período mal escrito: {texto!r}. Usá el formato AAAA-MM, por ejemplo 2026-03.")
    return date(int(texto[:4]), int(texto[5:]), 1)


def _en_rango(d: date, desde: date | None, hasta: date | None) -> bool:
    mes = (d.year, d.month)
    return (desde is None or mes >= (desde.year, desde.month)) and \
           (hasta is None or mes <= (hasta.year, hasta.month))


def _seguro(funcion):
    """Errores de entrada vuelven como {"error": ...} en español, sin excepción."""
    @functools.wraps(funcion)
    def envoltura(*args, **kwargs):
        try:
            return funcion(*args, **kwargs)
        except KeyError as e:
            return {"error": f"No existe el elemento con id {e.args[0]}."}
        except FileNotFoundError as e:
            return {"error": str(e)}
        except ValueError as e:
            return {"error": str(e)}
    return envoltura


def crear_server(repo: Repositorio, nivel_subsidio: str | None = None) -> MCPServer:
    server = MCPServer("analizador-servicios", instructions=INSTRUCCIONES)

    def _resultado_carga(r) -> dict:
        return a_json(r)

    @server.tool()
    @_seguro
    def cargar_documento(ruta: str) -> dict:
        """Carga una factura o un export de pagos (PDF, JSON, CSV o Excel) desde una ruta del disco.
        Devuelve qué entendió y qué datos quedaron en duda."""
        [doc] = documentos_de(Path(ruta))
        return _resultado_carga(cargar(doc, repo, LECTORES))

    @server.tool()
    @_seguro
    def cargar_carpeta(ruta: str) -> dict:
        """Carga todos los documentos de una carpeta (sin entrar en subcarpetas)."""
        if not Path(ruta).is_dir():
            raise FileNotFoundError(f"No existe la carpeta: {ruta}")
        resultados = [cargar(doc, repo, LECTORES) for doc in documentos_de(Path(ruta))]
        resumen = {"cargados": 0, "ya_cargados": 0, "sin_lector": 0, "errores": 0}
        claves = {"cargado": "cargados", "ya_cargado": "ya_cargados", "sin_lector": "sin_lector", "error": "errores"}
        for r in resultados:
            resumen[claves[r.estado]] += 1
        return {"resumen": resumen, "resultados": [_resultado_carga(r) for r in resultados]}

    @server.tool()
    @_seguro
    def agregar_gasto_manual(descripcion: str, monto: str, frecuencia: str, categoria: str = "otro") -> dict:
        """Registra un gasto sin comprobante (por ejemplo, una suscripción que se le paga a un amigo).
        frecuencia: "mensual" o "anual". monto en pesos, por ejemplo "5.000"."""
        if frecuencia not in ("mensual", "anual"):
            raise ValueError("La frecuencia tiene que ser 'mensual' o 'anual'.")
        try:
            cat = Categoria(categoria)
        except ValueError:
            raise ValueError(f"Categoría desconocida. Opciones: {', '.join(c.value for c in Categoria)}.") from None
        return a_json(repo.guardar_gasto_manual(GastoManual(descripcion, parsear_monto(monto), frecuencia, cat)))

    @server.tool()
    @_seguro
    def listar_servicios() -> dict:
        """Lista los servicios conocidos con su id, el último monto y su fecha. Usá el id en las demás herramientas."""
        salida = []
        for s in repo.servicios():
            facturas, pagos = repo.facturas(s.id), repo.pagos(s.id)
            if facturas:
                ultimo, fecha = facturas[-1].total, facturas[-1].periodo_hasta
            elif pagos:
                ultimo, fecha = pagos[-1].monto_ars, pagos[-1].fecha
            else:
                ultimo, fecha = None, None
            salida.append({**a_json(s), "ultimo_monto": a_json(ultimo), "ultima_fecha": a_json(fecha),
                           "facturas": len(facturas), "pagos": len(pagos)})
        return {"servicios": salida}

    @server.tool()
    @_seguro
    def historial(servicio_id: int, desde: str | None = None, hasta: str | None = None) -> dict:
        """Facturas, pagos y consumos de un servicio. desde y hasta son opcionales, en formato AAAA-MM."""
        d = _mes(desde) if desde else None
        h = _mes(hasta) if hasta else None
        datos = operaciones.historial(repo, servicio_id)
        datos["facturas"] = [f for f in datos["facturas"] if _en_rango(f.periodo_hasta, d, h)]
        datos["pagos"] = [p for p in datos["pagos"] if _en_rango(p.fecha, d, h)]
        return a_json(datos)

    @server.tool()
    @_seguro
    def explicar_aumento(servicio_id: int, periodo: str | None = None) -> dict:
        """Explica por qué cambió una factura respecto de la anterior: consumo, precio, cargos fijos,
        impuestos y conceptos nuevos. periodo (AAAA-MM) elige la factura; si no, usa la última.
        Para servicios sin facturas compara los dos últimos pagos (precio vs. tipo de cambio)."""
        p = _mes(periodo) if periodo else None
        return a_json(operaciones.explicar_aumento(repo, servicio_id, p))

    @server.tool()
    @_seguro
    def buscar_problemas(servicio_id: int | None = None) -> dict:
        """Busca cobros raros: duplicados, lecturas estimadas, recargos indebidos, conceptos nuevos,
        aumentos sin más consumo, períodos irregulares, nivel de subsidio y suscripciones nuevas.
        'para_revisar' NO es un error confirmado; 'probable_error' tiene evidencia directa."""
        hallazgos = operaciones.buscar_problemas(repo, servicio_id, nivel_subsidio_esperado=nivel_subsidio)
        return {"hallazgos": a_json(hallazgos)}

    @server.tool()
    @_seguro
    def evidencia_hallazgo(id: int) -> dict:
        """Datos completos de un hallazgo y de las facturas y pagos involucrados, para redactar un reclamo."""
        h = repo.hallazgo(id)
        ids_f = operaciones._ids_en_evidencia(h.evidencia, ("factura", "factura_anterior", "facturas"))
        ids_p = operaciones._ids_en_evidencia(h.evidencia, ("pago", "pagos"))
        return {"hallazgo": a_json(h),
                "facturas": a_json([f for f in repo.facturas() if f.id in ids_f]),
                "pagos": a_json([p for p in repo.pagos() if p.id in ids_p])}

    @server.tool()
    @_seguro
    def marcar_hallazgo(id: int, estado: str) -> dict:
        """Marca un hallazgo como "revisado" o "descartado". Uno descartado no vuelve a aparecer."""
        try:
            nuevo = EstadoHallazgo(estado)
        except ValueError:
            raise ValueError("El estado tiene que ser 'nuevo', 'revisado' o 'descartado'.") from None
        repo.marcar_hallazgo(id, nuevo)
        return {"id": id, "estado": nuevo.value}

    @server.tool()
    @_seguro
    def resumen_mensual(mes: str | None = None) -> dict:
        """Total gastado en servicios en un mes (AAAA-MM; por defecto, el actual), por categoría."""
        m = _mes(mes) if mes else date.today().replace(day=1)
        r = operaciones.resumen_mensual(repo, m.year, m.month)
        total = r.pop("total")
        return {"mes": f"{m:%Y-%m}", "por_categoria": a_json(r), "total": a_json(total)}

    return server


def main() -> None:
    crear_server(Repositorio(ruta_base()), nivel_subsidio()).run()


if __name__ == "__main__":
    main()
