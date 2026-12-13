"""Panel web: una API fina sobre el núcleo (lo mismo que el server MCP) y la página armada en web/dist.

Corre sólo en la compu del usuario (127.0.0.1): los documentos subidos se leen en memoria y se
guardan en la misma base local; el archivo en sí no se copia a ningún lado.
"""

from datetime import date
from pathlib import Path

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from servicios import operaciones
from servicios.analisis.aumento import ExplicacionAumento, ExplicacionPago
from servicios.carga import cargar
from servicios.configuracion import nivel_subsidio, ruta_base
from servicios.deudas.rutas import registrar_rutas
from servicios.fuentes.archivo import Documento
from servicios.lectores import LECTORES
from servicios.modelo import EstadoHallazgo
from servicios.repositorio import Repositorio
from servicios.serializar import a_json

PAGINA = Path(__file__).resolve().parents[2] / "web" / "dist"


class CambioEstado(BaseModel):
    estado: str


def crear_app(repo: Repositorio, nivel: str | None = None, hoy: date | None = None,
              pagina: Path | None = None) -> FastAPI:
    app = FastAPI(title="Analizador de servicios", docs_url=None, redoc_url=None)

    @app.exception_handler(KeyError)
    async def _no_existe(_: Request, e: KeyError):
        return JSONResponse({"error": f"No existe el elemento con id {e.args[0]}."}, status_code=404)

    @app.exception_handler(ValueError)
    async def _mal_pedido(_: Request, e: ValueError):
        return JSONResponse({"error": str(e)}, status_code=400)

    @app.get("/api/servicios")
    def servicios():
        return {"servicios": a_json(operaciones.listar_servicios(repo))}

    @app.get("/api/servicios/{servicio_id}")
    def historial(servicio_id: int):
        return a_json(operaciones.historial(repo, servicio_id))

    @app.get("/api/servicios/{servicio_id}/aumento")
    def aumento(servicio_id: int):
        e = operaciones.explicar_aumento(repo, servicio_id)
        tipo = {ExplicacionAumento: "factura", ExplicacionPago: "pago"}.get(type(e), "sin_comparacion")
        return {"tipo": tipo, **a_json(e)}

    @app.get("/api/meses")
    def meses():
        salida = []
        for m in operaciones.meses_con_datos(repo):
            r = operaciones.resumen_mensual(repo, m.year, m.month)
            total = r.pop("total")
            salida.append({"mes": f"{m:%Y-%m}", "por_categoria": a_json(r), "total": a_json(total)})
        return {"meses": salida}

    @app.get("/api/hallazgos")
    def hallazgos():
        return {"hallazgos": a_json(operaciones.buscar_problemas(repo, hoy=hoy, nivel_subsidio_esperado=nivel))}

    @app.post("/api/hallazgos/{hallazgo_id}")
    def marcar(hallazgo_id: int, cambio: CambioEstado):
        try:
            estado = EstadoHallazgo(cambio.estado)
        except ValueError:
            raise ValueError("El estado tiene que ser 'nuevo', 'revisado' o 'descartado'.") from None
        repo.marcar_hallazgo(hallazgo_id, estado)
        return {"id": hallazgo_id, "estado": estado.value}

    @app.post("/api/documentos")
    async def subir(archivos: list[UploadFile] = File(...)):
        resultados = []
        for a in archivos:
            doc = Documento(Path(a.filename or "documento"), await a.read())
            resultados.append(a_json(cargar(doc, repo, LECTORES)))
        return {"resultados": resultados}

    registrar_rutas(app, repo, hoy)

    pagina = pagina or PAGINA
    if pagina.is_dir():
        app.mount("/", StaticFiles(directory=pagina, html=True), name="pagina")
    return app


def main() -> None:
    import uvicorn

    # sólo en esta compu: el panel no queda expuesto a la red
    uvicorn.run(crear_app(Repositorio(ruta_base()), nivel_subsidio()), host="127.0.0.1", port=8765)


if __name__ == "__main__":
    main()
