"""Panel web: una API fina sobre el núcleo (lo mismo que el server MCP) y la página armada en web/dist.

Corre sólo en la compu del usuario (127.0.0.1): los documentos subidos se leen en memoria y se
guardan en la misma base local; el archivo en sí no se copia a ningún lado.
"""

from datetime import date
from pathlib import Path

import os
import tempfile
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

from servicios import operaciones
from servicios.analisis.aumento import ExplicacionAumento, ExplicacionPago
from servicios.carga import cargar
from servicios.deudas.rutas import registrar_rutas
from servicios.fuentes.archivo import Documento
from servicios.lectores import LECTORES
from servicios.modelo import EstadoHallazgo
from servicios.repositorio import Repositorio
from servicios.serializar import a_json

# El panel sólo atiende en esta compu. Con estos nombres se cierra la puerta a otro sitio que apunte su dominio
# a 127.0.0.1 para leer tus datos, y a una página ajena que intente cambiarlos mientras el panel está abierto.
NOMBRES_LOCALES = ["127.0.0.1", "localhost"]
METODOS_QUE_LEEN = {"GET", "HEAD", "OPTIONS"}

PAGINA = Path(__file__).resolve().parents[2] / "web" / "dist"
LIMITE_RESPALDO = 200 * 1024 * 1024  # bytes


def _temporal() -> Path:
    fd, nombre = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    return Path(nombre)


class CambioEstado(BaseModel):
    estado: str


def crear_app(repo: Repositorio, nivel: str | None = None, hoy: date | None = None,
              pagina: Path | None = None, demo: bool = False) -> FastAPI:
    app = FastAPI(title="Analizador de servicios", docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=NOMBRES_LOCALES)

    @app.middleware("http")
    async def _solo_desde_el_panel(request: Request, siguiente):
        origen = request.headers.get("origin")
        if request.method not in METODOS_QUE_LEEN and origen is not None \
                and urlsplit(origen).hostname not in NOMBRES_LOCALES:
            return JSONResponse({"error": "Ese pedido no viene del panel."}, status_code=403)
        return await siguiente(request)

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

    @app.get("/api/modo")
    def modo():
        return {"demo": demo}

    @app.get("/api/respaldo")
    def descargar_respaldo():
        copia = _temporal()
        repo.copiar_a(copia)
        nombre = f"cuentas-claras-{(hoy or date.today()):%Y-%m-%d}.db"
        return FileResponse(copia, filename=nombre, media_type="application/octet-stream",
                            background=BackgroundTask(copia.unlink, missing_ok=True))

    @app.post("/api/respaldo")
    async def restaurar_respaldo(archivo: UploadFile = File(...)):
        contenido = await archivo.read(LIMITE_RESPALDO + 1)
        if len(contenido) > LIMITE_RESPALDO:
            raise ValueError("El archivo es demasiado grande para ser una copia (el máximo es 200 MB).")
        subida = _temporal()
        try:
            subida.write_bytes(contenido)
            repo.restaurar_desde(subida)
        finally:
            subida.unlink(missing_ok=True)
        return {"restaurado": True}

    registrar_rutas(app, repo, hoy)

    pagina = pagina or PAGINA
    if pagina.is_dir():
        app.mount("/", StaticFiles(directory=pagina, html=True), name="pagina")
    return app


def main() -> None:
    from servicios.arranque import main as arrancar

    arrancar()


if __name__ == "__main__":
    main()
