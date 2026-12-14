import shutil
import socket
import subprocess
from contextlib import contextmanager

import pytest

from servicios.arranque import asegurar_pagina, elegir_puerto


def _libres_seguidos(cuantos: int = 3) -> int:
    """Un puerto con los `cuantos - 1` siguientes también libres."""
    for _ in range(50):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            p = s.getsockname()[1]
        if p + cuantos < 65535 and all(_libre(p + i) for i in range(cuantos)):
            return p
    pytest.skip("no encontré puertos libres seguidos")


def _libre(p: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", p))
            return True
        except OSError:
            return False


@contextmanager
def _ocupado(p: int):
    s = socket.socket()
    s.bind(("127.0.0.1", p))
    s.listen()
    try:
        yield
    finally:
        s.close()


def test_usa_el_puerto_base_si_esta_libre():
    p = _libres_seguidos()
    assert elegir_puerto(None, base=p) == p


def test_si_el_puerto_base_esta_ocupado_usa_el_siguiente():
    p = _libres_seguidos()
    with _ocupado(p):
        assert elegir_puerto(None, base=p) == p + 1


def test_si_estan_todos_ocupados_lo_dice_claro():
    p = _libres_seguidos(2)
    with _ocupado(p), _ocupado(p + 1), pytest.raises(SystemExit, match="--puerto"):
        elegir_puerto(None, base=p, intentos=1)


def test_si_el_puerto_pedido_esta_ocupado_lo_dice_claro():
    p = _libres_seguidos()
    with _ocupado(p), pytest.raises(SystemExit, match=f"El puerto {p} está ocupado"):
        elegir_puerto(p)


def test_el_puerto_pedido_libre_se_usa():
    p = _libres_seguidos()
    assert elegir_puerto(p) == p


def test_con_la_pagina_armada_no_hace_nada(tmp_path, monkeypatch):
    (tmp_path / "dist").mkdir()
    (tmp_path / "dist" / "index.html").write_text("ok")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("no tenía que compilar"))
    asegurar_pagina(tmp_path / "dist", tmp_path)


def test_sin_pagina_y_con_npm_la_compila(tmp_path, monkeypatch):
    llamadas = []
    monkeypatch.setattr(shutil, "which", lambda _: "C:/node/npm.cmd")
    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: llamadas.append((cmd, k.get("cwd"))))
    asegurar_pagina(tmp_path / "dist", tmp_path)
    assert [c for c, _ in llamadas] == [["C:/node/npm.cmd", "ci"], ["C:/node/npm.cmd", "run", "build"]]
    assert all(cwd == tmp_path for _, cwd in llamadas)


def test_sin_pagina_y_sin_npm_explica_que_hacer(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(SystemExit, match="Instalá Node.js"):
        asegurar_pagina(tmp_path / "dist", tmp_path)


def test_si_falla_la_compilacion_lo_dice_claro(tmp_path, monkeypatch):
    def falla(cmd, **k):
        raise subprocess.CalledProcessError(1, cmd)
    monkeypatch.setattr(shutil, "which", lambda _: "npm")
    monkeypatch.setattr(subprocess, "run", falla)
    with pytest.raises(SystemExit, match="No pude armar el panel"):
        asegurar_pagina(tmp_path / "dist", tmp_path)
