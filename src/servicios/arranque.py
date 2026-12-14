"""Cómo se abre el panel: argumentos, puerto libre, página armada y navegador.

Todo lo que se le muestra a la persona está en castellano y sin trazas de Python.
"""

import argparse
import shutil
import socket
import subprocess
import threading
import time
import webbrowser
from datetime import date
from pathlib import Path

PUERTO = 8765


def _libre(puerto: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", puerto))
            return True
        except OSError:
            return False


def elegir_puerto(pedido: int | None, base: int = PUERTO, intentos: int = 10) -> int:
    """El puerto pedido, o el primero libre entre `base` y `base + intentos`."""
    if pedido is not None:
        if _libre(pedido):
            return pedido
        raise SystemExit(f"El puerto {pedido} está ocupado. Cerrá lo que lo usa o elegí otro con --puerto.")
    for puerto in range(base, base + intentos + 1):
        if _libre(puerto):
            return puerto
    raise SystemExit(f"Los puertos del {base} al {base + intentos} están ocupados. "
                     "¿Ya tenés el panel abierto? Si no, elegí otro con --puerto.")


def asegurar_pagina(pagina: Path, web: Path) -> None:
    """Si el panel no está armado, lo arma con npm; si no hay npm, explica qué hacer."""
    if (pagina / "index.html").exists():
        return
    npm = shutil.which("npm")
    if npm is None:
        raise SystemExit("Falta armar el panel. Instalá Node.js (https://nodejs.org) y volvé a abrirlo, "
                         "o corré: cd web && npm ci && npm run build")
    print("Armando el panel por primera vez, tarda un par de minutos…", flush=True)
    try:
        subprocess.run([npm, "ci"], cwd=web, check=True)
        subprocess.run([npm, "run", "build"], cwd=web, check=True)
    except (subprocess.CalledProcessError, OSError):
        raise SystemExit("No pude armar el panel. Probá a mano con: cd web && npm ci && npm run build") from None


def _abrir_cuando_este(servidor, direccion: str) -> None:
    for _ in range(100):  # hasta 10 segundos
        if servidor.started:
            webbrowser.open(direccion)
            return
        time.sleep(0.1)


def main(argv: list[str] | None = None) -> None:
    import uvicorn

    from servicios.configuracion import nivel_subsidio, ruta_base, ruta_demo
    from servicios.demo import sembrar_demo
    from servicios.repositorio import Repositorio
    from servicios.web import PAGINA, crear_app

    p = argparse.ArgumentParser(prog="analizador-servicios-web",
                                description="Abre el panel de Cuentas claras en tu navegador.")
    p.add_argument("--demo", action="store_true", help="mostrar el panel con datos inventados, sin tocar los tuyos")
    p.add_argument("--puerto", type=int, help=f"puerto donde abrirlo (si no, {PUERTO} o el siguiente libre)")
    p.add_argument("--sin-navegador", action="store_true", help="no abrir el navegador solo")
    args = p.parse_args(argv)

    asegurar_pagina(PAGINA, PAGINA.parent)
    puerto = elegir_puerto(args.puerto)

    if args.demo:
        ruta = ruta_demo()
        try:
            ruta.unlink(missing_ok=True)
        except PermissionError:
            raise SystemExit("Ya hay una demo abierta. Cerrala antes de abrir otra.") from None
        repo = Repositorio(ruta)
        sembrar_demo(repo, date.today())
    else:
        repo = Repositorio(ruta_base())

    direccion = f"http://127.0.0.1:{puerto}"
    print(f"Cuentas claras está abierto en {direccion}")
    if args.demo:
        print("Estás viendo datos inventados: lo que cambies se borra al cerrarlo.")
    print("Para cerrarlo, apretá Ctrl+C.", flush=True)

    # sólo en esta compu: el panel no queda expuesto a la red
    servidor = uvicorn.Server(uvicorn.Config(crear_app(repo, nivel_subsidio(), demo=args.demo),
                                             host="127.0.0.1", port=puerto, log_level="warning"))
    if not args.sin_navegador:
        threading.Thread(target=_abrir_cuando_este, args=(servidor, direccion), daemon=True).start()
    servidor.run()
