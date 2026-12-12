# Núcleo y server MCP: plan de construcción

> **Para agentes que lo ejecuten:** SUB-SKILL REQUERIDA: usar superpowers:subagent-driven-development (recomendado) o superpowers:executing-plans para implementar este plan tarea por tarea. Los pasos usan casillas (`- [ ]`) para seguir el avance.

**Objetivo:** el núcleo del analizador (formato común, base, carga, análisis A y B) y un server MCP usable desde Claude, alimentado con documentos JSON en el formato común.

**Arquitectura:** un paquete Python `servicios` con toda la lógica. El server MCP es una capa fina que llama al núcleo y devuelve datos estructurados. Los lectores se enchufan por una interfaz común. Este plan trae solo el lector JSON; los lectores de PDF reales tienen su propio plan.

**Stack:** Python 3.12, uv, pytest, SDK oficial de MCP (`mcp`, con `FastMCP`), SQLite (`sqlite3` de la biblioteca estándar), `platformdirs`.

**Diseño:** `docs/2026-12-12-diseno.md`. Leerlo junto con este plan.

**Fuera de este plan (cada uno con su plan propio):** lectores de SECHEEP, SAMEEP, Claro, Mercado Pago y ARQ (necesitan documentos reales); panel web; fuente mail.

## Restricciones globales

- Todo dinero es `Decimal`, nunca `float`. En SQLite se guarda como `TEXT`.
- Todo dato de la base lleva `usuario_id` (por ahora siempre `1`), por la sección 8 del diseño.
- Gravedad de un hallazgo: `"para_revisar"` o `"probable_error"`. `"probable_error"` solo cuando la evidencia es directa (cobro duplicado idéntico); todo lo demás es `"para_revisar"`.
- Ningún monto, porcentaje ni diferencia se calcula fuera del núcleo. El server MCP solo formatea.
- Las herramientas MCP devuelven `dict`/`list` serializables; los `Decimal` se devuelven como `str` (ejemplo: `"12345.67"`).
- La base vive fuera del repo: `platformdirs.user_data_dir("analizador-servicios")/servicios.db`, salvo que la variable de entorno `SERVICIOS_DB` indique otra ruta.
- Identificadores en español, sin tildes ni ñ.

## Foco de revisión

Casos que el diseño implica, que ninguna prueba natural cubre y que más probablemente le pasen a alguien:

1. **La misma factura cargada dos veces con otro nombre de archivo, o dos PDF distintos del mismo período:** no debe contarse dos veces. Prueba en la Tarea 3.
2. **Un servicio con una sola factura:** `explicar_aumento` responde "no hay período anterior", no falla. Prueba en la Tarea 7.
3. **Consumo cero en el período anterior** (casa vacía, medidor nuevo): sin división por cero; todo el aumento de consumo va a `efecto_consumo`. Prueba en la Tarea 4.
4. **Montos con formato argentino** (`"1.234,56"`, `"$ 1.234"`, `"-500,00"`): se leen bien. Prueba en la Tarea 1.
5. **Un hallazgo descartado** no vuelve a aparecer al correr el análisis otra vez. Prueba en la Tarea 7.

---

### Tarea 1: Proyecto, formato común y montos

**Archivos:**
- Crear: `pyproject.toml`, `.gitignore`, `src/servicios/__init__.py`
- Crear: `src/servicios/modelo.py`, `src/servicios/montos.py`
- Crear: `tests/fabricas.py`, `tests/test_montos.py`, `tests/test_modelo.py`

**Interfaces:**
- Produce, en `servicios.modelo` (todas `@dataclass(frozen=True)` salvo que se indique):
  - `class Categoria(StrEnum)`: `LUZ, AGUA, GAS, INTERNET, CELULAR, STREAMING, ALMACENAMIENTO, OTRO`
  - `class TipoConcepto(StrEnum)`: `CARGO_FIJO, CONSUMO, IMPUESTO, RECARGO, BONIFICACION, SUBSIDIO, ADICIONAL, OTRO`
  - `class Lectura(StrEnum)`: `REAL, ESTIMADA, NO_APLICA`
  - `class MedioPago(StrEnum)`: `MERCADO_PAGO, ARQ, MANUAL, OTRO`
  - `class Gravedad(StrEnum)`: `PARA_REVISAR = "para_revisar"`, `PROBABLE_ERROR = "probable_error"`
  - `class EstadoHallazgo(StrEnum)`: `NUEVO, REVISADO, DESCARTADO`
  - `Servicio(categoria: Categoria, proveedor: str, cuenta: str | None = None, id: int | None = None)`
  - `Concepto(descripcion: str, tipo: TipoConcepto, monto: Decimal)`
  - `Consumo(cantidad: Decimal, unidad: str, lectura_anterior: Decimal | None = None, lectura_actual: Decimal | None = None)`
  - `Factura(servicio: Servicio, periodo_desde: date, periodo_hasta: date, emision: date, vencimiento: date, total: Decimal, conceptos: tuple[Concepto, ...], lectura: Lectura = Lectura.NO_APLICA, consumo: Consumo | None = None, nivel_subsidio: str | None = None, id: int | None = None)`
  - `Pago(servicio: Servicio, fecha: date, monto: Decimal, medio: MedioPago, moneda: str = "ARS", tipo_cambio: Decimal | None = None, id: int | None = None)`, con la propiedad `monto_ars -> Decimal` (`monto` si la moneda es ARS, `monto * tipo_cambio` si no; `ValueError` si falta el tipo de cambio)
  - `GastoManual(descripcion: str, monto: Decimal, frecuencia: str, categoria: Categoria = Categoria.OTRO, id: int | None = None)`; `frecuencia` vale `"mensual"` o `"anual"`
  - `Hallazgo(tipo: str, gravedad: Gravedad, descripcion: str, evidencia: dict, clave: str, estado: EstadoHallazgo = EstadoHallazgo.NUEVO, id: int | None = None)`; `clave` es estable entre corridas (ver Tarea 6)
- Produce: `servicios.montos.parsear_monto(texto: str) -> Decimal`
- Produce, en `tests/fabricas.py`: `servicio_luz() -> Servicio`, `factura_luz(mes: int, kwh: str, precio_kwh: str, cargo_fijo: str = "1000", impuestos: str = "0", lectura: Lectura = Lectura.REAL, anio: int = 2026, **cambios) -> Factura` (período del 1 al último día de `mes`, emisión el 5 y vencimiento el 15 del mes siguiente, total igual a la suma de conceptos) y `pago(proveedor: str, fecha: date, monto: str, categoria: Categoria = Categoria.OTRO, **cambios) -> Pago` (servicio `Servicio(categoria, proveedor)`, medio `MedioPago.MERCADO_PAGO` salvo que `cambios` diga otro)

- [ ] **Paso 1: Crear el proyecto**

Correr `git init` en `analizador-servicios/`. Crear `pyproject.toml` con layout `src/`, `requires-python = ">=3.12"`, dependencias `mcp`, `platformdirs`, y `pytest` como dependencia de desarrollo. `.gitignore` con `.venv/`, `__pycache__/`, `*.db` y `documentos/` (donde el usuario pondrá facturas reales).

Correr: `uv sync`
Esperado: termina sin errores.

- [ ] **Paso 2: Escribir las pruebas que fallan**

```python
# tests/test_montos.py
import pytest
from decimal import Decimal
from servicios.montos import parsear_monto

@pytest.mark.parametrize("texto,esperado", [
    ("1.234,56", Decimal("1234.56")),
    ("$ 1.234", Decimal("1234")),
    ("-500,00", Decimal("-500.00")),
    ("12345.67", Decimal("12345.67")),   # formato con punto decimal, sin miles
    ("  $12.345.678,9 ", Decimal("12345678.9")),
])
def test_parsear_monto(texto, esperado):
    assert parsear_monto(texto) == esperado

def test_parsear_monto_invalido():
    with pytest.raises(ValueError):
        parsear_monto("abc")
```

```python
# tests/test_modelo.py
def test_pago_en_dolares_se_convierte():
    p = pago("Netflix", date(2026, 3, 1), "10", moneda="USD", tipo_cambio=Decimal("1200"))
    assert p.monto_ars == Decimal("12000")

def test_pago_en_dolares_sin_tipo_de_cambio_falla():
    with pytest.raises(ValueError):
        pago("Netflix", date(2026, 3, 1), "10", moneda="USD").monto_ars

def test_fabrica_factura_suma_conceptos():
    f = factura_luz(3, kwh="200", precio_kwh="100", cargo_fijo="1000", impuestos="500")
    assert f.total == Decimal("21500")
```

- [ ] **Paso 3: Correr las pruebas y ver que fallan**

Correr: `uv run pytest -v`
Esperado: FAIL por `ModuleNotFoundError`.

- [ ] **Paso 4: Implementar `modelo.py`, `montos.py` y `fabricas.py`**

Regla de `parsear_monto`: quitar `$` y espacios. Si el texto tiene coma, los puntos son separadores de miles y la coma es el decimal. Si no tiene coma y tiene un solo punto con 1 o 2 dígitos después, ese punto es decimal. Si no, los puntos son de miles.

- [ ] **Paso 5: Correr las pruebas y ver que pasan**

Correr: `uv run pytest -v`
Esperado: PASS.

- [ ] **Paso 6: Commit**

```bash
git add -A
git commit -m "feat: formato común y lectura de montos"
```

### Tarea 2: Repositorio SQLite

**Archivos:**
- Crear: `src/servicios/repositorio.py`
- Crear: `tests/test_repositorio.py`, `tests/conftest.py` (fixture `repo` con base en `tmp_path`)

**Interfaces:**
- Consume: todo `servicios.modelo` de la Tarea 1.
- Produce: `class Repositorio`, con `__init__(self, ruta: Path, usuario_id: int = 1)` que crea el esquema si no existe, y:
  - `obtener_o_crear_servicio(s: Servicio) -> Servicio` (con `id`; un servicio se identifica por categoría, proveedor y cuenta)
  - `servicios() -> list[Servicio]`
  - `documento_cargado(hash: str) -> bool` y `registrar_documento(hash: str, ruta: str) -> None`
  - `guardar_factura(f: Factura) -> Factura | None`: devuelve `None` si ya hay factura del mismo servicio con el mismo `periodo_desde` y `periodo_hasta`
  - `facturas(servicio_id: int | None = None) -> list[Factura]`, ordenadas por `periodo_desde`
  - `guardar_pago(p: Pago) -> Pago | None`: devuelve `None` si ya existe uno idéntico (servicio, fecha, monto, medio)
  - `pagos(servicio_id: int | None = None) -> list[Pago]`, ordenados por fecha
  - `guardar_gasto_manual(g: GastoManual) -> GastoManual` y `gastos_manuales() -> list[GastoManual]`
  - `guardar_hallazgo(h: Hallazgo) -> Hallazgo`: si la `clave` ya existe, no la duplica y devuelve el guardado, con su estado
  - `hallazgos(incluir_descartados: bool = False) -> list[Hallazgo]` y `hallazgo(id: int) -> Hallazgo` (`KeyError` si no existe; lo usa `evidencia_hallazgo`)
  - `marcar_hallazgo(id: int, estado: EstadoHallazgo) -> None` (`KeyError` si no existe)

Toda tabla tiene columna `usuario_id` y toda consulta filtra por ella. Los `Decimal` se guardan como `TEXT`, las fechas en ISO (`2026-03-15`), conceptos y evidencia como JSON.

- [ ] **Paso 1: Escribir las pruebas que fallan**

```python
def test_factura_ida_y_vuelta(repo):
    f = factura_luz(3, kwh="200", precio_kwh="100")
    guardada = repo.guardar_factura(f)
    [leida] = repo.facturas()
    assert leida.total == f.total and leida.conceptos == f.conceptos and leida.consumo == f.consumo
    assert guardada.id is not None and leida.servicio.id is not None

def test_misma_factura_del_mismo_periodo_no_se_duplica(repo):
    assert repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100")) is not None
    assert repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100")) is None
    assert len(repo.facturas()) == 1

def test_hallazgo_con_misma_clave_conserva_estado(repo):
    h = repo.guardar_hallazgo(Hallazgo("cobro_duplicado", Gravedad.PROBABLE_ERROR, "x", {}, clave="k1"))
    repo.marcar_hallazgo(h.id, EstadoHallazgo.DESCARTADO)
    otra_vez = repo.guardar_hallazgo(Hallazgo("cobro_duplicado", Gravedad.PROBABLE_ERROR, "x", {}, clave="k1"))
    assert otra_vez.estado == EstadoHallazgo.DESCARTADO
    assert repo.hallazgos() == []

def test_datos_de_otro_usuario_no_se_ven(tmp_path):
    a = Repositorio(tmp_path / "db.sqlite", usuario_id=1)
    b = Repositorio(tmp_path / "db.sqlite", usuario_id=2)
    a.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100"))
    assert b.facturas() == []
```

- [ ] **Paso 2: Correr y ver que fallan**

Correr: `uv run pytest tests/test_repositorio.py -v`
Esperado: FAIL por `ImportError`.

- [ ] **Paso 3: Implementar `Repositorio`**

- [ ] **Paso 4: Correr y ver que pasan**

Correr: `uv run pytest -v`
Esperado: PASS.

- [ ] **Paso 5: Commit**

```bash
git add -A
git commit -m "feat: repositorio SQLite"
```

### Tarea 3: Fuentes, lectores y carga

**Archivos:**
- Crear: `src/servicios/fuentes/__init__.py`, `src/servicios/fuentes/archivo.py`
- Crear: `src/servicios/lectores/__init__.py`, `src/servicios/lectores/base.py`, `src/servicios/lectores/json_comun.py`
- Crear: `src/servicios/carga.py`
- Crear: `tests/test_carga.py`, `tests/datos/luz_marzo.json`, `tests/datos/pagos.json`

**Interfaces:**
- Consume: `Repositorio` (Tarea 2), el modelo y `parsear_monto` (Tarea 1).
- Produce:
  - `servicios.fuentes.archivo.Documento(ruta: Path, contenido: bytes)`, dataclass con la propiedad `hash -> str` (SHA-256 del contenido)
  - `servicios.fuentes.archivo.documentos_de(ruta: Path) -> list[Documento]`: un archivo, o todos los `.pdf`, `.json`, `.csv` y `.xlsx` de una carpeta (sin entrar en subcarpetas), ordenados por nombre
  - `servicios.lectores.base.Duda(campo: str, motivo: str)` y `ResultadoLectura(facturas: list[Factura], pagos: list[Pago], dudas: list[Duda])`
  - `servicios.lectores.base.Lector`, un `Protocol` con `nombre: str`, `reconoce(doc: Documento) -> bool` y `leer(doc: Documento) -> ResultadoLectura`
  - `servicios.lectores.LECTORES: list[Lector]`, el registro; en este plan solo tiene `LectorJsonComun()`
  - `servicios.carga.ResultadoCarga(ruta: str, estado: str, lector: str | None, facturas: int, pagos: int, repetidas: int, dudas: list[Duda])`; `estado` vale `"cargado"`, `"ya_cargado"` (mismo hash), `"sin_lector"` o `"error"`
  - `servicios.carga.cargar(doc: Documento, repo: Repositorio, lectores: list[Lector]) -> ResultadoCarga`

Formato del JSON común (el que reconoce `LectorJsonComun`: un `.json` con `"formato": "servicios/v1"`). Los montos son strings y pasan por `parsear_monto`:

```json
{
  "formato": "servicios/v1",
  "facturas": [{
    "servicio": {"categoria": "luz", "proveedor": "SECHEEP", "cuenta": "123"},
    "periodo_desde": "2026-03-01", "periodo_hasta": "2026-03-31",
    "emision": "2026-04-05", "vencimiento": "2026-04-15",
    "total": "21.500,00", "lectura": "real", "nivel_subsidio": "N2",
    "consumo": {"cantidad": "200", "unidad": "kWh"},
    "conceptos": [{"descripcion": "Energía", "tipo": "consumo", "monto": "20.000,00"},
                  {"descripcion": "Cargo fijo", "tipo": "cargo_fijo", "monto": "1.000,00"},
                  {"descripcion": "IVA", "tipo": "impuesto", "monto": "500,00"}]
  }],
  "pagos": [{"servicio": {"categoria": "celular", "proveedor": "Movistar"},
             "fecha": "2026-03-10", "monto": "15.000", "medio": "mercado_pago"}]
}
```

Una factura cuyo `total` no coincide con la suma de sus conceptos se guarda igual, con una `Duda(campo="total", motivo=...)` que diga la diferencia.

- [ ] **Paso 1: Escribir las pruebas que fallan**

```python
def test_carga_json_comun(repo):
    r = cargar(documentos_de(DATOS / "luz_marzo.json")[0], repo, LECTORES)
    assert (r.estado, r.facturas, r.lector) == ("cargado", 1, "json_comun")
    assert repo.facturas()[0].total == Decimal("21500.00")

def test_mismo_archivo_con_otro_nombre_es_ya_cargado(repo, tmp_path):
    copia = tmp_path / "otro_nombre.json"
    copia.write_bytes((DATOS / "luz_marzo.json").read_bytes())
    cargar(documentos_de(DATOS / "luz_marzo.json")[0], repo, LECTORES)
    assert cargar(documentos_de(copia)[0], repo, LECTORES).estado == "ya_cargado"
    assert len(repo.facturas()) == 1

def test_otro_documento_del_mismo_periodo_cuenta_como_repetida(repo, tmp_path):
    # mismo contenido de factura, hash distinto (se agrega un campo extra)
    datos = json.loads((DATOS / "luz_marzo.json").read_text(encoding="utf-8"))
    datos["nota"] = "reimpresión"
    otro = tmp_path / "reimpresion.json"; otro.write_text(json.dumps(datos), encoding="utf-8")
    cargar(documentos_de(DATOS / "luz_marzo.json")[0], repo, LECTORES)
    r = cargar(documentos_de(otro)[0], repo, LECTORES)
    assert (r.estado, r.facturas, r.repetidas) == ("cargado", 0, 1)

def test_total_que_no_cierra_queda_como_duda(repo, tmp_path): ...  # total "99.999" con conceptos que suman 21.500 → una Duda con campo "total"

def test_archivo_sin_lector(repo, tmp_path):
    f = tmp_path / "factura.pdf"; f.write_bytes(b"%PDF-1.4")
    assert cargar(documentos_de(f)[0], repo, LECTORES).estado == "sin_lector"
```

- [ ] **Paso 2: Correr y ver que fallan**

Correr: `uv run pytest tests/test_carga.py -v`
Esperado: FAIL por `ImportError`.

- [ ] **Paso 3: Implementar fuentes, lector JSON y `cargar`**

`cargar` registra el hash solo si la carga terminó bien. Una excepción del lector devuelve `estado="error"` con la excepción en una `Duda`, sin guardar nada parcial (una transacción por documento).

- [ ] **Paso 4: Correr y ver que pasan**

Correr: `uv run pytest -v`
Esperado: PASS.

- [ ] **Paso 5: Commit**

```bash
git add -A
git commit -m "feat: carga de documentos con lectores enchufables"
```

### Tarea 4: Análisis A, por qué subió

**Archivos:**
- Crear: `src/servicios/analisis/__init__.py`, `src/servicios/analisis/aumento.py`
- Crear: `tests/test_aumento.py`

**Interfaces:**
- Consume: `Factura`, `Pago`, `TipoConcepto` (Tarea 1).
- Produce:
  - `ExplicacionAumento(anterior_total: Decimal, actual_total: Decimal, diferencia: Decimal, componentes: dict[str, Decimal], conceptos_nuevos: list[Concepto], conceptos_quitados: list[Concepto])`. Las claves de `componentes` son `"efecto_consumo"`, `"efecto_precio"`, `"cargos_fijos"`, `"impuestos"`, `"conceptos_nuevos"`, `"conceptos_quitados"` y `"otros"`, y suman exactamente `diferencia`.
  - `explicar_aumento_factura(anterior: Factura, actual: Factura) -> ExplicacionAumento`
  - `ExplicacionPago(anterior: Decimal, actual: Decimal, diferencia: Decimal, efecto_precio: Decimal, efecto_tipo_cambio: Decimal)`, todo en ARS
  - `explicar_aumento_pago(anterior: Pago, actual: Pago) -> ExplicacionPago`

Método para facturas con consumo. `q` es la cantidad consumida y `C` la suma de los conceptos `CONSUMO`; precio unitario `p = C / q`.
- `efecto_consumo = (q1 - q0) * p0` y `efecto_precio = C1 - C0 - efecto_consumo`. Si `q0 == 0`, `efecto_consumo = C1 - C0` y `efecto_precio = 0`.
- `cargos_fijos` e `impuestos` son la variación de las sumas de esos tipos.
- Un concepto es "el mismo" si coinciden `tipo` y la `descripcion` normalizada (minúsculas, sin tildes, espacios colapsados). Los que aparecen solo en `actual` van a `conceptos_nuevos` y los que solo están en `anterior`, a `conceptos_quitados`. Esos no participan en los otros componentes.
- `otros` es el resto, para que la suma cierre siempre.
- Sin consumo en alguna de las dos facturas (Claro): `efecto_consumo = efecto_precio = 0`, y la variación de los conceptos `CONSUMO` y `ADICIONAL` va a `otros`.

Para pagos en dólares: `efecto_precio = (usd1 - usd0) * tc0` y `efecto_tipo_cambio = usd1 * (tc1 - tc0)`. Para pagos en pesos: `efecto_tipo_cambio = 0`.

- [ ] **Paso 1: Escribir las pruebas que fallan**

```python
def test_separa_consumo_y_precio():
    a = factura_luz(2, kwh="200", precio_kwh="100")   # consumo 20.000
    b = factura_luz(3, kwh="250", precio_kwh="120")   # consumo 30.000
    e = explicar_aumento_factura(a, b)
    assert e.componentes["efecto_consumo"] == Decimal("5000")   # 50 kWh * 100
    assert e.componentes["efecto_precio"] == Decimal("5000")    # 30.000 - 20.000 - 5.000
    assert sum(e.componentes.values()) == e.diferencia

def test_consumo_anterior_cero_no_divide_por_cero():
    e = explicar_aumento_factura(factura_luz(2, kwh="0", precio_kwh="100"),
                                 factura_luz(3, kwh="100", precio_kwh="100"))
    assert e.componentes["efecto_consumo"] == Decimal("10000")
    assert e.componentes["efecto_precio"] == Decimal("0")

def test_concepto_nuevo_se_separa(): ...  # actual con un concepto RECARGO "Recargo por mora" de 800 → conceptos_nuevos == [ese], componentes["conceptos_nuevos"] == 800, la suma cierra

def test_pago_en_dolares_separa_precio_y_tipo_de_cambio():
    a = pago("Netflix", date(2026, 2, 1), "10", moneda="USD", tipo_cambio=Decimal("1000"))
    b = pago("Netflix", date(2026, 3, 1), "12", moneda="USD", tipo_cambio=Decimal("1100"))
    e = explicar_aumento_pago(a, b)
    assert (e.efecto_precio, e.efecto_tipo_cambio) == (Decimal("2000"), Decimal("1200"))
    assert e.efecto_precio + e.efecto_tipo_cambio == e.diferencia
```

- [ ] **Paso 2: Correr y ver que fallan**

Correr: `uv run pytest tests/test_aumento.py -v`
Esperado: FAIL por `ImportError`.

- [ ] **Paso 3: Implementar `aumento.py`**

- [ ] **Paso 4: Correr y ver que pasan**

Correr: `uv run pytest -v`
Esperado: PASS.

- [ ] **Paso 5: Commit**

```bash
git add -A
git commit -m "feat: análisis de por qué subió una factura o un pago"
```

### Tarea 5: Vínculo entre pago y factura

**Archivos:**
- Crear: `src/servicios/analisis/vinculo.py`
- Crear: `tests/test_vinculo.py`

**Interfaces:**
- Consume: `Factura`, `Pago` (Tarea 1).
- Produce: `vincular(facturas: list[Factura], pagos: list[Pago]) -> dict[int, int]`, que mapea `id` de pago a `id` de factura.

Regla, del diseño: un pago se vincula a una factura del mismo servicio (`servicio.id`) con igual monto (`monto_ars == total`) y fecha entre `emision` y `vencimiento + 10 días`. Si un pago tiene más de una factura candidata, o una factura más de un pago candidato, no se vincula ninguno de los dos.

- [ ] **Paso 1: Escribir las pruebas que fallan**

```python
def test_vincula_pago_unico(): ...       # una factura y un pago que cumple → {pago.id: factura.id}
def test_no_vincula_si_monto_distinto(): ...   # → {}
def test_no_vincula_fuera_de_fecha(): ...      # pago a vencimiento + 11 días → {}
def test_ambiguo_no_vincula(): ...             # dos facturas con igual total y fechas que se pisan → {}
```

Las pruebas arman `Factura` y `Pago` con `id` y `servicio.id` fijos usando `dataclasses.replace`.

- [ ] **Paso 2: Correr y ver que fallan**

Correr: `uv run pytest tests/test_vinculo.py -v`
Esperado: FAIL por `ImportError`.

- [ ] **Paso 3: Implementar `vincular`**

- [ ] **Paso 4: Correr y ver que pasan**

Correr: `uv run pytest -v`
Esperado: PASS.

- [ ] **Paso 5: Commit**

```bash
git add -A
git commit -m "feat: vínculo entre pagos y facturas"
```

### Tarea 6: Análisis B, reglas

**Archivos:**
- Crear: `src/servicios/analisis/reglas.py`
- Crear: `tests/test_reglas.py`

**Interfaces:**
- Consume: el modelo (Tarea 1) y `vincular` (Tarea 5).
- Produce:
  - `Umbrales(aumento_pct: Decimal = Decimal("20"), variacion_consumo_pct: Decimal = Decimal("5"), dias_duplicado: int = 3, estimadas_seguidas: int = 2, dias_suscripcion_nueva: int = 60)`
  - `Contexto(facturas: list[Factura], pagos: list[Pago], hoy: date, umbrales: Umbrales = Umbrales(), nivel_subsidio_esperado: str | None = None)`
  - Cada regla es una función `(ctx: Contexto) -> list[Hallazgo]`; `REGLAS: list[Callable[[Contexto], list[Hallazgo]]]`
  - `correr_reglas(ctx: Contexto) -> list[Hallazgo]`

`clave` de cada hallazgo: `f"{tipo}:{ids de los documentos involucrados, ordenados y unidos por coma}"`, para que la misma situación dé la misma clave en cada corrida. `evidencia` incluye los `id` de facturas y pagos y los valores comparados, como `str`.

| Regla (`tipo`) | Condición | Gravedad |
|---|---|---|
| `lectura_estimada` | `estimadas_seguidas` o más facturas consecutivas del mismo servicio con `Lectura.ESTIMADA` | para revisar |
| `recargo_mora` | factura con concepto `RECARGO`, cuya factura anterior tiene un pago vinculado con fecha `<= vencimiento` | para revisar |
| `concepto_nuevo` | concepto de una factura que no está en la anterior del mismo servicio (mismo criterio que la Tarea 4); excluye `RECARGO`, que cubre `recargo_mora` | para revisar |
| `cobro_duplicado` | dos pagos del mismo servicio con igual monto y a `dias_duplicado` días o menos | probable error si es el mismo día; si no, para revisar |
| `aumento_sin_consumo` | total sube más de `aumento_pct` % respecto de la factura anterior, con consumo que varía menos de `variacion_consumo_pct` % (solo facturas con consumo) | para revisar |
| `periodo_irregular` | entre facturas consecutivas del mismo servicio, períodos que se superponen o dejan días sin cubrir | para revisar |
| `nivel_subsidio` | `nivel_subsidio_esperado` definido y una factura con `nivel_subsidio` distinto (no `None`) | para revisar |
| `suscripcion_nueva` | servicio cuyo primer pago es de hace `dias_suscripcion_nueva` días o menos respecto de `hoy` | para revisar |

`descripcion` es una oración en español que se entiende sola, con montos y fechas. Ejemplo: `"Dos pagos de $15.000 a Movistar el 10/03/2026 y el 11/03/2026."`

- [ ] **Paso 1: Escribir las pruebas que fallan**

Una prueba que dispara cada regla y otra que verifica que no se dispara en el caso límite:

```python
def test_cobro_duplicado_mismo_dia_es_probable_error(): ...
def test_cobro_duplicado_a_4_dias_no_dispara(): ...
def test_dos_estimadas_seguidas_dispara(): ...
def test_estimadas_no_consecutivas_no_dispara(): ...
def test_recargo_mora_con_pago_en_fecha_dispara(): ...
def test_recargo_mora_sin_pago_vinculado_no_dispara(): ...
def test_concepto_nuevo_dispara_y_excluye_recargo(): ...
def test_aumento_sin_consumo_dispara_al_25_por_ciento(): ...
def test_aumento_con_mas_consumo_no_dispara(): ...
def test_periodo_superpuesto_y_hueco(): ...
def test_nivel_subsidio_distinto_dispara_e_igual_no(): ...
def test_suscripcion_nueva_a_30_dias_si_y_a_90_no(): ...

def test_clave_estable_entre_corridas():
    ctx = ...  # contexto con un cobro duplicado
    assert [h.clave for h in correr_reglas(ctx)] == [h.clave for h in correr_reglas(ctx)]

def test_ninguna_regla_salvo_duplicado_da_probable_error(): ...  # contexto que dispara todas las reglas
```

- [ ] **Paso 2: Correr y ver que fallan**

Correr: `uv run pytest tests/test_reglas.py -v`
Esperado: FAIL por `ImportError`.

- [ ] **Paso 3: Implementar las reglas**

- [ ] **Paso 4: Correr y ver que pasan**

Correr: `uv run pytest -v`
Esperado: PASS.

- [ ] **Paso 5: Commit**

```bash
git add -A
git commit -m "feat: reglas para detectar cobros raros"
```

### Tarea 7: Operaciones del núcleo

Une repositorio, análisis y reglas en las operaciones que usan el server MCP y, más adelante, el panel.

**Archivos:**
- Crear: `src/servicios/operaciones.py`
- Crear: `tests/test_operaciones.py`

**Interfaces:**
- Consume: Tareas 2 a 6.
- Produce, todas con `repo: Repositorio` como primer parámetro:
  - `historial(repo, servicio_id: int) -> dict`, con claves `servicio`, `facturas` y `pagos`
  - `explicar_aumento(repo, servicio_id: int, periodo_hasta: date | None = None) -> ExplicacionAumento | ExplicacionPago | SinComparacion`. Compara la factura que termina en `periodo_hasta` (la última, si es `None`) con la anterior. Si el servicio no tiene facturas, compara los dos últimos pagos.
  - `SinComparacion(motivo: str)`, por ejemplo `"Hay una sola factura de SECHEEP; hace falta la del período anterior."`
  - `buscar_problemas(repo, servicio_id: int | None = None, hoy: date | None = None, umbrales: Umbrales = Umbrales(), nivel_subsidio_esperado: str | None = None) -> list[Hallazgo]`: corre las reglas, guarda cada hallazgo con `guardar_hallazgo` y devuelve los no descartados
  - `resumen_mensual(repo, anio: int, mes: int) -> dict[str, Decimal]`, total por categoría (clave `Categoria.value`) más `"total"`. Las facturas cuentan por el mes de `periodo_hasta`, los pagos por el mes de `fecha`, los gastos mensuales completos y los anuales divididos por 12. Un pago vinculado a una factura no se suma dos veces.

- [ ] **Paso 1: Escribir las pruebas que fallan**

```python
def test_una_sola_factura_no_compara(repo):
    repo.guardar_factura(factura_luz(3, kwh="200", precio_kwh="100"))
    sid = repo.servicios()[0].id
    assert isinstance(explicar_aumento(repo, sid), SinComparacion)

def test_hallazgo_descartado_no_vuelve(repo):
    repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000"))
    repo.guardar_pago(pago("Movistar", date(2026, 3, 10), "15000", medio=MedioPago.MANUAL))
    [h] = buscar_problemas(repo, hoy=date(2026, 6, 1))
    repo.marcar_hallazgo(h.id, EstadoHallazgo.DESCARTADO)
    assert buscar_problemas(repo, hoy=date(2026, 6, 1)) == []

def test_resumen_mensual_no_cuenta_dos_veces_pago_vinculado(repo): ...  # factura_luz(3, kwh="200", precio_kwh="100", impuestos="500") = 21.500 + su pago vinculado + gasto manual mensual de 5.000 → {"luz": 21500, "otro": 5000, "total": 26500}

def test_gasto_anual_se_divide_por_12(repo): ...
```

- [ ] **Paso 2: Correr y ver que fallan**

Correr: `uv run pytest tests/test_operaciones.py -v`
Esperado: FAIL por `ImportError`.

- [ ] **Paso 3: Implementar `operaciones.py`**

- [ ] **Paso 4: Correr y ver que pasan**

Correr: `uv run pytest -v`
Esperado: PASS.

- [ ] **Paso 5: Commit**

```bash
git add -A
git commit -m "feat: operaciones del núcleo"
```

### Tarea 8: Server MCP

**Archivos:**
- Crear: `src/servicios/server_mcp.py`, `src/servicios/configuracion.py`
- Crear: `tests/test_server_mcp.py`
- Modificar: `pyproject.toml` (script `analizador-servicios-mcp = "servicios.server_mcp:main"`)

**Interfaces:**
- Consume: `operaciones` (Tarea 7), `cargar` y `documentos_de` (Tarea 3), `Repositorio` (Tarea 2).
- Produce:
  - `servicios.configuracion.ruta_base() -> Path` (de `SERVICIOS_DB` o `platformdirs`) y `nivel_subsidio() -> str | None` (de la variable de entorno `SERVICIOS_NIVEL_SUBSIDIO`)
  - `servicios.server_mcp.crear_server(repo: Repositorio) -> FastMCP` y `main() -> None` (stdio)
  - Las 10 herramientas de la sección 7 del diseño, con esos nombres y parámetros: `cargar_documento`, `cargar_carpeta`, `agregar_gasto_manual`, `listar_servicios`, `historial`, `explicar_aumento`, `buscar_problemas`, `evidencia_hallazgo`, `marcar_hallazgo` y `resumen_mensual`. Los servicios se identifican por su `id` numérico, que devuelve `listar_servicios`. Los períodos se escriben `"AAAA-MM"`.

Cada herramienta tiene un docstring de una o dos oraciones que le dice a Claude cuándo usarla. La de `buscar_problemas` aclara que un hallazgo `para_revisar` no es un error confirmado. Los errores de entrada (servicio inexistente, ruta que no existe, período mal escrito) devuelven `{"error": "<mensaje en español>"}`, sin excepción.

- [ ] **Paso 1: Escribir las pruebas que fallan**

Las pruebas usan el cliente en memoria del SDK (`mcp.shared.memory.create_connected_server_and_client_session`) contra `crear_server(repo)`:

```python
async def test_lista_las_diez_herramientas(cliente):
    nombres = {t.name for t in (await cliente.list_tools()).tools}
    assert nombres == {"cargar_documento", "cargar_carpeta", "agregar_gasto_manual", "listar_servicios",
                       "historial", "explicar_aumento", "buscar_problemas", "evidencia_hallazgo",
                       "marcar_hallazgo", "resumen_mensual"}

async def test_cargar_y_explicar(cliente): ...       # carga dos JSON de luz (feb y mar) → explicar_aumento devuelve componentes como str que suman la diferencia
async def test_servicio_inexistente_da_error(cliente): ...   # historial(servicio_id=999) → {"error": ...}
async def test_ruta_inexistente_da_error(cliente): ...
async def test_montos_salen_como_texto(cliente): ...  # ningún valor del resultado es float
```

- [ ] **Paso 2: Correr y ver que fallan**

Correr: `uv run pytest tests/test_server_mcp.py -v`
Esperado: FAIL por `ImportError`.

- [ ] **Paso 3: Implementar `configuracion.py` y `server_mcp.py`**

- [ ] **Paso 4: Correr y ver que pasan**

Correr: `uv run pytest -v`
Esperado: PASS.

- [ ] **Paso 5: Verificar que arranca por stdio**

Correr: `uv run analizador-servicios-mcp` y cortarlo con Ctrl+C.
Esperado: queda esperando entrada, sin errores en la consola.

- [ ] **Paso 6: Commit**

```bash
git add -A
git commit -m "feat: server MCP"
```

### Tarea 9: README y prueba con Claude

**Archivos:**
- Crear: `README.md`
- Crear: `ejemplos/luz_febrero.json`, `ejemplos/luz_marzo.json`, `ejemplos/pagos_marzo.json`, con datos inventados que disparan al menos un aumento y un cobro duplicado

**Interfaces:**
- Consume: el script de la Tarea 8.

- [ ] **Paso 1: Escribir el README**

Debe tener:
- Qué hace, en dos oraciones.
- Instalación con `uv sync`.
- El bloque de configuración para Claude Desktop (`claude_desktop_config.json`), con `command: "uv"`, `args: ["--directory", "<ruta>", "run", "analizador-servicios-mcp"]` y las variables `SERVICIOS_DB` y `SERVICIOS_NIVEL_SUBSIDIO`.
- El comando para Claude Code: `claude mcp add analizador-servicios -- uv --directory <ruta> run analizador-servicios-mcp`
- El formato JSON `servicios/v1` (de la Tarea 3).
- Qué proveedores se leen hoy (ninguno en PDF todavía) y los que vienen.
- Aviso de privacidad: los datos quedan en tu máquina; no subir facturas reales al repo.

- [ ] **Paso 2: Prueba de punta a punta con Claude**

Registrar el server en Claude Code con el comando del README, usando una base temporal en `SERVICIOS_DB`. Pedir: *"Cargá la carpeta ejemplos, decime por qué subió la luz y si hay algo raro"*.
Esperado: Claude usa `cargar_carpeta`, `explicar_aumento` y `buscar_problemas`. La respuesta trae los montos de los ejemplos y el cobro duplicado.

- [ ] **Paso 3: Commit**

```bash
git add -A
git commit -m "docs: README, ejemplos y configuración para Claude"
```
