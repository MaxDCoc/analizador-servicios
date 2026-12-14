# Proyecto presentable: plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que alguien clone el repo, corra `--demo` y vea el panel con datos inventados; y que quien lo use
pueda respaldar y restaurar sus datos. README, licencia y tests en GitHub para el portfolio.

**Architecture:** Un módulo de demo que siembra datos inventados con fechas relativas a hoy, un módulo de
arranque (argumentos, puerto, compilar la página, abrir el navegador), respaldo y restauración en el
`Repositorio` con la API de copia de SQLite, dos rutas nuevas en `web.py` y dos agregados en el panel.

**Tech Stack:** Python 3.12, uv, FastAPI, SQLite, pytest; React 19 + Vite + TS; GitHub Actions.

**Spec:** `docs/2026-12-14-presentable-diseno.md`

## Global Constraints

- Nunca usar documentos ni datos reales en tests, capturas o ejemplos; sólo los datos inventados de la demo.
- `documentos/`, `*.db` y `web/dist` no entran en git. Antes de cada push: `git ls-files | grep -ci "documentos/\|\.pdf$\|\.db$\|\.eml$\|\.mbox$\|node_modules\|/dist/"` da 0, y push sólo con OK del usuario.
- El panel escucha sólo en `127.0.0.1`.
- Puerto por defecto 8765; si está ocupado y no se pidió uno, se prueban los diez siguientes (8766 a 8775).
- Nombre de la copia descargada: `cuentas-claras-AAAA-MM-DD.db`. Copia previa a restaurar: `servicios.antes-de-restaurar.db`, al lado de la base.
- Una base válida para restaurar es SQLite con al menos las tablas `servicios`, `facturas` y `pagos`. Límite del archivo subido: 200 MB.
- Franja de la demo, texto exacto: "Estás viendo datos inventados. Para usar los tuyos, cerralo y abrilo sin --demo."
- Las deudas siguen diciendo "No es asesoramiento financiero profesional".
- Sin dependencias nuevas.
- Mensajes al usuario en castellano rioplatense y en lenguaje simple.

## Review Focus

1. Demo un día 29, 30 o 31, o en enero: la cuenta de "hace N meses" no puede crear fechas inválidas ni romperse al cruzar de año. Test en Task 1.
2. `--demo` con `SERVICIOS_DB` definida: la demo nunca puede caer en la misma ruta que la base real. Test en Task 1.
3. Restaurar algo que no es una copia (texto, archivo vacío, SQLite de otro programa): devuelve 400 y la base queda intacta, sin crear la copia previa. Tests en Task 2.
4. Restaurar una copia anterior a las deudas: el panel sigue andando, con las tablas nuevas vacías. Test en Task 2.
5. Puerto pedido con `--puerto` y ocupado: mensaje claro, no un error de Python. Test en Task 3.

---

### Task 1: Datos de demo

**Files:**
- Create: `src/servicios/demo.py`
- Modify: `src/servicios/configuracion.py` (agregar `ruta_demo`)
- Test: `tests/test_demo.py`

**Interfaces:**
- Produces: `sembrar_demo(repo: Repositorio, hoy: date) -> None` y `ruta_demo() -> Path`.

Los datos son los del script `sembrar_demo.py` que está fuera del repo (en la carpeta temporal de la sesión).
Se copian tal cual (servicios, montos, hallazgos, deudas, presupuesto) con dos cambios: las fechas pasan a
ser relativas a `hoy` (las boletas y pagos de los últimos cinco meses, terminando en el mes anterior a
`hoy`; las deudas vencen en los próximos 15 días) y se arma con un ayudante `_hace(hoy, meses, dia)` que
recorta el día al último del mes.

- [ ] **Step 1: Write the failing tests**

```python
def test_la_demo_carga_servicios_deudas_y_presupuesto(repo):
    sembrar_demo(repo, date(2026, 12, 14))
    assert {s.proveedor for s in operaciones.listar_servicios(repo)} >= {"SECHEEP", "Netflix"}
    assert len(repo.listar_deudas()) == 4
    assert repo.leer_presupuesto().ingreso_mensual == Decimal("980000")

def test_la_demo_arma_un_plan(repo):
    sembrar_demo(repo, date(2026, 12, 14))
    plan = operaciones_deudas.plan(repo, "avalancha", hoy=date(2026, 12, 14))  # usar la firma real
    assert plan.meses > 0

@pytest.mark.parametrize("hoy", [date(2027, 1, 31), date(2027, 3, 31), date(2028, 2, 29)])
def test_la_demo_no_se_rompe_a_fin_de_mes_ni_al_cruzar_el_año(repo, hoy):
    sembrar_demo(repo, hoy)
    meses = operaciones.meses_con_datos(repo)
    assert meses[-1] < hoy and meses[0] >= hoy.replace(day=1) - timedelta(days=190)

def test_la_demo_trae_vencimientos_proximos(repo):
    hoy = date(2026, 12, 14)
    sembrar_demo(repo, hoy)
    assert operaciones_deudas.vencimientos(repo, dias=15, hoy=hoy)  # no vacío

def test_la_demo_nunca_cae_en_la_base_real(monkeypatch, tmp_path):
    monkeypatch.setenv("SERVICIOS_DB", str(tmp_path / "servicios.db"))
    assert ruta_demo() == tmp_path / "demo.db"
    monkeypatch.delenv("SERVICIOS_DB")
    assert ruta_demo().name == "demo.db" and ruta_demo().parent == ruta_base().parent
```

Los nombres exactos de `listar_deudas`, `leer_presupuesto`, el plan y los vencimientos son los que ya
existen en `repositorio.py` y `deudas/operaciones.py`: usá esos.

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/test_demo.py -v`
Expected: FAIL con `ModuleNotFoundError: servicios.demo`.

- [ ] **Step 3: Implement `sembrar_demo` y `ruta_demo`**

`ruta_demo()` devuelve `ruta_base().with_name("demo.db")`.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run pytest tests/test_demo.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

`git commit -m "feat(demo): datos inventados con fechas relativas a hoy"`

---

### Task 2: Respaldo y restauración, y modo en la API

**Files:**
- Modify: `src/servicios/repositorio.py` (guardar `self.ruta`; métodos nuevos)
- Modify: `src/servicios/web.py` (rutas nuevas; parámetro `demo`)
- Test: `tests/test_respaldo.py`

**Interfaces:**
- Produces:
  - `Repositorio.ruta: Path`
  - `Repositorio.copiar_a(destino: Path) -> None`: copia consistente con `sqlite3.Connection.backup`.
  - `Repositorio.restaurar_desde(origen: Path) -> Path`: valida, guarda la copia previa, copia el
    contenido de `origen` sobre `self._con` con `backup` dentro de `self._candado`, vuelve a correr
    `ESQUEMA` y devuelve la ruta de la copia previa. Si `origen` no es válido, `ValueError` con el
    mensaje "Ese archivo no es una copia de Cuentas claras." sin tocar nada.
  - `crear_app(..., demo: bool = False)`.
  - `GET /api/modo` → `{"demo": bool}`.
  - `GET /api/respaldo` → archivo `cuentas-claras-AAAA-MM-DD.db` (fecha de `hoy`).
  - `POST /api/respaldo` (campo `archivo`) → `{"restaurado": true}`; 400 si no es válido o pasa de 200 MB.

- [ ] **Step 1: Write the failing tests**

```python
def test_la_copia_descargada_tiene_los_mismos_datos(cliente, repo, tmp_path):
    repo.guardar_factura(factura_luz(9, "300", "100"))
    r = cliente.get("/api/respaldo")
    assert r.status_code == 200
    assert 'cuentas-claras-2026-12-12.db' in r.headers["content-disposition"]
    copia = tmp_path / "copia.db"; copia.write_bytes(r.content)
    assert len(Repositorio(copia).listar_servicios()) == 1

def test_restaurar_reemplaza_los_datos_y_guarda_los_anteriores(cliente, repo, tmp_path):
    otra = Repositorio(tmp_path / "otra.db"); otra.guardar_factura(factura_luz(9, "300", "100"))
    ...  # cargar en `repo` un pago de Netflix, subir otra.db
    assert respuesta.json() == {"restaurado": True}
    assert [s.proveedor for s in repo.listar_servicios()] == ["SECHEEP"]
    assert Repositorio(repo.ruta.with_name("servicios.antes-de-restaurar.db")).listar_servicios()[0].proveedor == "Netflix"

@pytest.mark.parametrize("contenido", [b"", b"hola", sqlite_de_otro_programa()])
def test_restaurar_algo_que_no_es_una_copia_no_toca_nada(cliente, repo, contenido):
    ...  # repo con un dato, subir contenido
    assert respuesta.status_code == 400
    assert respuesta.json()["error"] == "Ese archivo no es una copia de Cuentas claras."
    assert len(repo.listar_servicios()) == 1
    assert not repo.ruta.with_name("servicios.antes-de-restaurar.db").exists()

def test_restaurar_una_copia_sin_tablas_de_deudas_deja_el_panel_andando(cliente, repo, tmp_path):
    ...  # SQLite con sólo servicios, facturas y pagos (creadas a mano), subirla
    assert cliente.get("/api/deudas").status_code == 200

def test_el_modo_dice_si_es_demo(repo):
    assert TestClient(crear_app(repo, demo=True)).get("/api/modo").json() == {"demo": True}
    assert TestClient(crear_app(repo)).get("/api/modo").json() == {"demo": False}
```

`sqlite_de_otro_programa()` es un ayudante del test: bytes de una base SQLite con una tabla `notas`.
`listar_servicios` es el nombre real en el repositorio, o el que exista para lo mismo.

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/test_respaldo.py -v`
Expected: FAIL (404 en las rutas nuevas, `AttributeError: ruta`).

- [ ] **Step 3: Implement los métodos y las rutas**

Para descargar, copiar a un archivo temporal y devolverlo con `FileResponse` (con una tarea en segundo
plano que lo borre). Para subir, leer a un temporal, cortando con 400 si pasa de 200 MB.

- [ ] **Step 4: Run to verify they pass, y la suite entera**

Run: `uv run pytest -q`
Expected: todo PASS.

- [ ] **Step 5: Commit**

`git commit -m "feat(web): descargar y restaurar una copia de los datos, y modo demo en la API"`

---

### Task 3: Arranque

**Files:**
- Create: `src/servicios/arranque.py`
- Modify: `src/servicios/web.py` (`main` delega en `arranque.main`)
- Test: `tests/test_arranque.py`

**Interfaces:**
- Consumes: `sembrar_demo`, `ruta_demo` (Task 1); `crear_app(..., demo=)` (Task 2).
- Produces:
  - `elegir_puerto(pedido: int | None, base: int = 8765, intentos: int = 10) -> int`: prueba con
    `socket.bind(("127.0.0.1", p))`. Si `pedido` está ocupado, `SystemExit` con
    "El puerto {p} está ocupado. Cerrá lo que lo usa o elegí otro con --puerto." Si no hay ninguno libre
    entre `base` y `base + intentos`, `SystemExit` con un mensaje equivalente.
  - `asegurar_pagina(pagina: Path, web: Path) -> None`: si `pagina/index.html` existe, no hace nada. Si
    no, y `shutil.which("npm")` existe, avisa "Armando el panel por primera vez, tarda un par de minutos…"
    y corre `npm ci` y `npm run build` en `web` con `subprocess.run(..., check=True)`. Sin npm,
    `SystemExit` con "Falta armar el panel. Instalá Node.js (https://nodejs.org) y volvé a abrirlo, o
    corré: cd web && npm ci && npm run build".
  - `main(argv: list[str] | None = None) -> None` con `--demo`, `--puerto N`, `--sin-navegador`. Con
    `--demo`: borra `ruta_demo()`, crea el repositorio ahí y llama `sembrar_demo(repo, date.today())`.
    Arranca `uvicorn.Server` en `127.0.0.1`; un hilo espera `server.started` y abre el navegador con
    `webbrowser.open`, salvo `--sin-navegador`. Imprime la dirección y, en demo, que son datos inventados.

- [ ] **Step 1: Write the failing tests**

```python
def test_usa_el_puerto_por_defecto_si_esta_libre():
    assert elegir_puerto(None, base=puerto_libre()) == puerto_libre()

def test_si_el_puerto_esta_ocupado_usa_el_siguiente():
    with ocupado(p := puerto_libre()):
        assert elegir_puerto(None, base=p) == p + 1

def test_si_el_puerto_pedido_esta_ocupado_lo_dice_claro():
    with ocupado(p := puerto_libre()), pytest.raises(SystemExit, match="está ocupado"):
        elegir_puerto(p)

def test_con_la_pagina_armada_no_hace_nada(tmp_path, monkeypatch):
    (tmp_path / "dist").mkdir(); (tmp_path / "dist" / "index.html").write_text("ok")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("no debía compilar"))
    asegurar_pagina(tmp_path / "dist", tmp_path)

def test_sin_pagina_y_con_npm_la_compila(tmp_path, monkeypatch):
    llamadas = []
    monkeypatch.setattr(shutil, "which", lambda _: "npm")
    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: llamadas.append(cmd))
    asegurar_pagina(tmp_path / "dist", tmp_path)
    assert [c[-1] for c in llamadas] == ["ci", "build"]

def test_sin_pagina_y_sin_npm_explica_que_hacer(tmp_path, monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: None)
    with pytest.raises(SystemExit, match="Instalá Node.js"):
        asegurar_pagina(tmp_path / "dist", tmp_path)
```

`puerto_libre()` y `ocupado(p)` son ayudantes del test (bind a puerto 0; context manager que mantiene un
socket escuchando). En Windows, `npm` se invoca por la ruta que devuelve `shutil.which`.

- [ ] **Step 2: Run to verify they fail**

Run: `uv run pytest tests/test_arranque.py -v`
Expected: FAIL con `ModuleNotFoundError: servicios.arranque`.

- [ ] **Step 3: Implement `arranque.py` y conectar `web.main`**

- [ ] **Step 4: Run to verify they pass, y la suite entera**

Run: `uv run pytest -q`
Expected: todo PASS.

- [ ] **Step 5: Probarlo de verdad**

Run: `uv run analizador-servicios-web --demo` (en segundo plano).
Expected: imprime la dirección, el navegador se abre y el panel muestra SECHEEP y las cuatro deudas.
Con otro panel ya corriendo en 8765, el segundo usa 8766. La base real no cambió (misma fecha de
modificación antes y después).

- [ ] **Step 6: Commit**

`git commit -m "feat: arranque con --demo, --puerto y --sin-navegador; abre el navegador y arma el panel si falta"`

---

### Task 4: Panel (franja de demo y caja "Tus datos")

**Files:**
- Modify: `web/src/datos.ts` (`api.modo`, `api.restaurar`, constante de la URL de descarga)
- Modify: `web/src/App.tsx` (franja; caja en `Documentos`)
- Modify: `web/src/index.css`

**Interfaces:**
- Consumes: `GET /api/modo`, `GET /api/respaldo`, `POST /api/respaldo` (Task 2).
- Produces: `api.modo(): Promise<{ demo: boolean }>`, `api.restaurar(archivo: File): Promise<{ restaurado: boolean }>`.

- [ ] **Step 1: Franja de demo**: `App` pide `api.modo()` al cargar; si `demo`, una franja arriba de la
  barra con el texto exacto de Global Constraints, `role="status"`, en claro y oscuro.
- [ ] **Step 2: Caja "Tus datos" en Documentos**: "Descargar una copia" es un enlace a `/api/respaldo`
  con `download`. "Restaurar una copia" abre un selector de un solo archivo `.db`; antes de subir, el
  modal de confirmación del panel (no `window.confirm`) dice: "Esto reemplaza todo lo que tenés
  cargado por lo de la copia. Lo que tenés ahora queda guardado al lado, por las dudas." Al terminar,
  aviso flotante "Listo, restauré la copia." y `recargar()`. Un 400 muestra el mensaje del servidor.
- [ ] **Step 3: Verificar**

Run: `cd web && npx tsc -b && npm run build`
Expected: sin errores.

Luego, con `--demo` corriendo: la franja se ve; descargar baja `cuentas-claras-<hoy>.db`; restaurar esa
misma copia deja todo igual y muestra el aviso; restaurar un `.txt` renombrado a `.db` muestra "Ese
archivo no es una copia de Cuentas claras." Sin errores en la consola. Probado en claro, oscuro y 375 px.

- [ ] **Step 4: Commit**

`git commit -m "feat(panel): franja de demo y caja para descargar o restaurar una copia"`

---

### Task 5: Licencia, tests en GitHub, capturas y README

**Files:**
- Create: `LICENSE` (MIT, "Copyright (c) 2026 MaxDCoc")
- Create: `.github/workflows/pruebas.yml`
- Create: `docs/capturas/inicio.png`, `docs/capturas/deudas.png`, `docs/capturas/oscuro-celular.png`
- Modify: `README.md`, `pyproject.toml` (`license = "MIT"`)

- [ ] **Step 1: Workflow**: en `push` y `pull_request`, en `ubuntu-latest`. Un trabajo instala uv
  (`astral-sh/setup-uv`), corre `uv sync` y `uv run pytest -q`. Otro, con `actions/setup-node` (Node
  22, caché de npm sobre `web/package-lock.json`), corre `npm ci`, `npx tsc -b` y `npm run build` en
  `web/`.
- [ ] **Step 2: Capturas**: con `--demo` corriendo, sacarlas con el navegador de la app a 1280 px de ancho
  (Inicio; Deudas con la curva y las tarjetas) y a 375 px en oscuro. Antes de guardarlas, mirar cada una:
  sólo datos de la demo, nada personal.
- [ ] **Step 3: README** con el orden de la sección 4 del diseño. Se conserva el contenido técnico
  actual (instalación con Claude Code y Claude Desktop, herramientas, proveedores, formato común,
  arquitectura), reordenado al final. Suma: insignia del workflow, capturas, "Probalo en dos minutos"
  (`git clone`, `uv sync`, `uv run analizador-servicios-web --demo`, aclarando que hace falta Node.js
  la primera vez), las herramientas de deudas con el aviso de que no es asesoramiento financiero, el
  respaldo y la licencia. No promete bancos que no lee.
- [ ] **Step 4: Verificar**: cada imagen y enlace relativo del README apunta a un archivo que existe
  (`grep -o "docs/capturas/[a-z-]*\.png" README.md` contra `ls docs/capturas`); la suite y el build siguen
  pasando.
- [ ] **Step 5: Commit**

`git commit -m "docs: README para el portfolio con capturas de la demo, licencia MIT y tests en GitHub"`

---

### Task 6: Cierre

- [ ] **Step 1**: `uv run pytest -q`, `npx tsc -b`, `npm run build` y el chequeo de archivos de Global
  Constraints (debe dar 0).
- [ ] **Step 2**: revisión final de toda la rama.
- [ ] **Step 3**: pedirle al usuario OK para subir la rama y abrir el pull request; el workflow corre ahí
  por primera vez y tiene que pasar.
- [ ] **Step 4 (con el usuario)**: prueba con sus documentos reales en su base real, sin `--demo`: cargar
  boletas y resúmenes, revisar el plan de deudas y anotar lo raro. Nada de eso se sube; lo chico se
  arregla acá, lo grande queda anotado.
