# Plan para salir de deudas y panel nuevo: plan de construcción

> Se ejecuta en la rama `deudas-y-panel`, tarea por tarea, con TDD. Commits locales; ningún push sin OK.

**Objetivo:** deudas, presupuesto y plan de pago en el núcleo, expuestos por MCP y API, y el panel rehecho según la maqueta.

**Arquitectura:** el cálculo es una función pura (`servicios/deudas/plan.py`) sin base de datos. El repositorio guarda deudas, resúmenes de tarjeta y presupuesto. `operaciones.py` arma todo; el server MCP y `web.py` sólo lo exponen. El panel no calcula montos.

**Tecnología:** Python 3.12, SQLite, FastAPI, pytest; React 19 + Vite + TypeScript.

**Diseño:** `docs/2026-12-12-deudas-y-panel-diseno.md` (manda sobre este plan).

## Reglas para todas las tareas

- Montos y tasas en `Decimal`; en JSON salen como texto (ya lo hace `serializar.a_json`). Redondeo a centavos (`Decimal("0.01")`, `ROUND_HALF_UP`) al cierre de cada mes simulado.
- Todas las tablas nuevas con `usuario_id`; toda consulta filtra por él; todo método público del repositorio pasa por `_bloqueado`.
- Textos en voseo, sin juzgar. El plan siempre lleva `AVISO = "No es asesoramiento financiero profesional."`.
- Ningún dato real en tests ni fixtures: textos sintéticos.
- Correr `uv run pytest -q` completo antes de cada commit.

## Qué puede salir mal y no lo cubre ningún paso suelto

1. Deuda sin tasa y sin mínimo (préstamo de un familiar): el plan tiene que terminar igual si hay extra, y "solo mínimos" no termina nunca. → test en Tarea 1.
2. Monto que cubre los mínimos pero no los intereses: no simular 600 meses; avisar que no baja. → Tarea 1.
3. Resumen más viejo cargado después de uno nuevo: no pisa la deuda. → Tarea 3.
4. Deuda de tarjeta marcada pagada y llega un resumen con saldo: se reabre. → Tarea 3.
5. Base de datos creada por la versión anterior: las tablas nuevas se crean solas (`CREATE TABLE IF NOT EXISTS`). → Tarea 2.

---

### Tarea 1: el cálculo del plan

**Archivos:** crear `src/servicios/deudas/__init__.py`, `src/servicios/deudas/modelo.py`, `src/servicios/deudas/plan.py`; test `tests/test_plan_deudas.py`.

**Produce:**
- `TipoDeuda` (`tarjeta`, `prestamo`, `otra`), `OrigenTasa` (`resumen`, `persona`, `estimada`), `OrigenDeuda` (`resumen`, `manual`), `Metodo` (`avalancha`, `bola_de_nieve`).
- `Deuda` (frozen): `nombre, tipo, saldo, tna=None, tem=None, tasa_origen=None, pago_minimo=None, cuota=None, cuotas_restantes=None, dia_vencimiento=None, tna_punitoria=None, origen=MANUAL, acreedor=None, actualizada=None, pagada=None, cargos_futuros: tuple[tuple[date, Decimal], ...]=(), id=None`; `tasa_mensual() -> Decimal` (TEM, si no TNA/12, si no 0); `minimo() -> Decimal` (tarjeta y otra: `pago_minimo or 0`; préstamo: `cuota or pago_minimo or 0`).
- `calcular_plan(deudas, monto_mensual, metodo, desde: date) -> Plan | NoAlcanza`.
- `Plan`: `metodo, monto_mensual, termina: bool, meses: int | None, fecha_fin: date | None` (primer día del último mes de pago), `intereses: Decimal, deudas: tuple[CierreDeuda, ...]` en orden de pago, `meses_fechas: tuple[date, ...]`, `serie: tuple[tuple[Decimal, ...], ...]` (fila 0 = hoy; una columna por deuda en el orden de `deudas`), `comparacion: dict[str, Resumen]` con claves `avalancha`, `bola_de_nieve`, `solo_minimos`, `necesario_para_que_baje: Decimal | None`, `aviso: str`.
- `CierreDeuda`: `id, nombre, orden, mes: int | None, fecha: date | None, intereses: Decimal`.
- `Resumen`: `termina, meses, fecha_fin, intereses`.
- `NoAlcanza`: `monto_mensual, minimos, falta, prioridad: tuple[str, ...]` (nombres; primero la que más cuesta atrasar: punitoria, si no TNA), `aviso`.

**Algoritmo** (diseño 6.1, con el orden corregido): mes 1 es el mes de `desde`. Cada mes: cargos futuros de ese mes → mínimos (o el saldo si es menor) → extra a la primera con saldo según el método, el sobrante a la siguiente → interés sobre lo que quedó → redondeo. Avalancha: `tasa_mensual` descendente; bola de nieve: saldo actual ascendente (se reordena cada mes); empate por nombre. Si al terminar un mes sin cargos nuevos el saldo total no bajó respecto del mes anterior: `termina=False`, se corta, y `necesario_para_que_baje = max(suma de mínimos, intereses del primer mes) + 1`. Tope 600 meses (`termina=False`, `meses=None`).

**Tests:**
- `test_una_deuda_sin_interes_se_paga_en_meses_exactos`: saldo 300, monto 100 → 3 meses, intereses 0, `fecha_fin` = mes de `desde` + 2.
- `test_interes_corre_sobre_lo_que_queda_sin_pagar`: saldo 1000, TNA 0.12, monto 500 → mes 1 queda 500 + 5; mes 2 paga 505 → 2 meses, intereses 5.
- `test_tarjeta_pagada_entera_no_cobra_interes`: saldo 1000, TNA 0.8, monto 1000 → 1 mes, intereses 0.
- `test_avalancha_paga_primero_la_mas_cara` y `test_bola_de_nieve_paga_primero_la_mas_chica`.
- `test_avalancha_paga_menos_intereses_que_bola_de_nieve` con las deudas de la maqueta (64870/0.83/19460 tarjeta, 58210/0.72/11900 tarjeta, 82000/0.95/cuota 10950 préstamo) y 70000.
- `test_extra_que_cierra_una_deuda_pasa_a_la_siguiente`.
- `test_cuotas_futuras_se_suman_en_su_mes`.
- `test_no_alcanza_para_los_minimos` → `NoAlcanza` con `falta` y prioridad por punitoria.
- `test_monto_que_no_cubre_intereses_no_termina` → `termina=False`, `necesario_para_que_baje`.
- `test_solo_minimos_sin_minimo_no_termina` (deuda `otra` sin mínimo).
- `test_sin_deudas_devuelve_plan_vacio`; `test_deudas_pagadas_no_entran`.
- `test_serie_arranca_en_el_saldo_de_hoy_y_termina_en_cero`.

### Tarea 2: deudas en la base

**Archivos:** `src/servicios/repositorio.py`; test `tests/test_repositorio_deudas.py`.

**Produce:** tabla `deudas` (campos de `Deuda`; `cargos_futuros` como JSON), métodos `guardar_deuda(d) -> Deuda` (inserta si `id` es None, si no actualiza; `KeyError` si no existe), `deudas(incluir_pagadas=False) -> list[Deuda]`, `deuda(id) -> Deuda`, `marcar_deuda_pagada(id, fecha)`, `deuda_de_acreedor(acreedor) -> Deuda | None`, `plan_guardado() -> dict | None`, `guardar_plan(metodo, monto, fecha_fin)`.

**Tests:** ida y vuelta con todos los campos; pagadas fuera por defecto; otro `usuario_id` no las ve; `KeyError` al editar una que no existe; una base creada sin la tabla la crea al abrir.

### Tarea 3: resúmenes de tarjeta → deudas

**Archivos:** `src/servicios/lectores/base.py` (agrega `ResumenTarjeta` y `ResultadoLectura.resumenes`), `tarjeta_mp.py`, `brubank.py` (parte tarjeta), `arq.py`, `src/servicios/carga.py`, `repositorio.py` (sin tabla `resumenes_tarjeta`: el último resumen vive en la deuda de su acreedor, ver diseño 5.1); tests en los `test_lector_*.py` existentes y `tests/test_carga_deudas.py`.

**Produce:** `ResumenTarjeta` con los campos del diseño 5.1 más `total_usd: Decimal | None`. `carga.cargar` guarda cada resumen y llama a `actualizar_deuda_desde_resumen(repo, r)` (en `servicios/deudas/desde_resumen.py`): crea o actualiza la deuda `tarjeta/resumen` del acreedor sólo si el cierre es más nuevo que `actualizada`; si estaba pagada y el total > 0, la reabre; si el total es 0, la marca pagada. Lo que esté en dólares no entra al plan y la carga lo avisa como `Duda`.

**Tests:** cada lector con su fixture sintética devuelve total, mínimo, vencimiento y tasa; la carga crea la deuda; un resumen viejo no la pisa; un resumen con saldo reabre una pagada.

### Tarea 4: presupuesto

**Archivos:** `src/servicios/deudas/presupuesto.py`, `repositorio.py` (tablas `presupuesto` y `gastos_presupuesto`); test `tests/test_presupuesto.py`.

**Produce:** `ConfigPresupuesto(ingreso_mensual=None, colchon_mensual=None, excluidos: tuple[int, ...]=())`, `GastoPresupuesto(descripcion, monto, esencial, id=None)`, `calcular_presupuesto(config, servicios, pagos, facturas, gastos_manuales, gastos) -> Presupuesto` con `ingreso, fijos: tuple[GastoFijo, ...], agregados, colchon, meta_colchon, disponible: Decimal | None`. Gasto fijo por servicio = promedio de lo pagado en sus últimos 3 meses con pagos (si no tiene pagos, de sus facturas). Colchón por defecto = 5% del ingreso; meta = un mes de luz, agua y gas.

**Tests:** promedio de 3 meses; servicio excluido no suma; gasto manual anual dividido 12; sin ingreso `disponible` es None; colchón en cero respetado.

### Tarea 5: operaciones, MCP y API

**Archivos:** `src/servicios/operaciones.py` (o `servicios/deudas/operaciones.py`), `server_mcp.py`, `web.py`; tests `tests/test_operaciones_deudas.py`, `test_server_mcp.py`, `test_web.py`.

**Produce:** las herramientas de la sección 8 del diseño (menos `estimar_tasa`), más `seguir_plan(monto_mensual, metodo)`, y sus rutas. `plan_de_deudas` usa el disponible del presupuesto si no se pasa monto; si no hay ninguno, `ValueError` con un texto que pide el monto. Mirar el plan no escribe nada. Si no alcanza y hay colchón, se recalcula sin colchón y se avisa. `vencimientos(dias)` junta el día de vencimiento de cada deuda abierta y la próxima boleta estimada de cada servicio (último vencimiento + 1 mes, monto = última factura).

**Tests:** una por herramienta y ruta, con el caso de error principal de cada una.

### Tarea 6: panel nuevo

**Archivos:** `web/src/*` (rehacer), `web/index.html`.

**Produce:** pestañas Inicio, Deudas, Documentos según `docs/maqueta/panel.html`, sobre la API. Se verifica con el panel corriendo sobre una base de prueba sintética, en claro, oscuro y 375px, sin errores de consola. `npm run build` sin errores de tipos.

### Tarea 7: seguimiento

**Archivos:** `src/servicios/deudas/seguimiento.py`; test `tests/test_seguimiento.py`.

**Produce:** reglas `deuda_cerrable` y `plan_corrido` del diseño 7 (las que necesitan pagos del período en los resúmenes quedan para cuando los lectores los den).

### Fuera de este plan

- Estimar la tasa con la API del BCRA (6.3): necesita confirmar la API en la documentación oficial.
- Deudas en dólares.
