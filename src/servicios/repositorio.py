"""Guardado en SQLite. Toda consulta filtra por usuario_id (diseño, sección 8)."""

import functools
import json
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from servicios.deudas.modelo import Deuda, OrigenDeuda, OrigenTasa, TipoDeuda
from servicios.deudas.presupuesto import ConfigPresupuesto, GastoPresupuesto
from servicios.modelo import (
    es_referencia_real,
    Categoria, Concepto, Consumo, EstadoHallazgo, Factura, GastoManual, Gravedad, Hallazgo,
    Lectura, MedioPago, Pago, Servicio, TipoConcepto,
)

ESQUEMA = """
CREATE TABLE IF NOT EXISTS servicios (
    id INTEGER PRIMARY KEY, usuario_id INTEGER NOT NULL,
    categoria TEXT NOT NULL, proveedor TEXT NOT NULL, cuenta TEXT NOT NULL DEFAULT '',
    UNIQUE (usuario_id, categoria, proveedor, cuenta));
CREATE TABLE IF NOT EXISTS documentos (
    usuario_id INTEGER NOT NULL, hash TEXT NOT NULL, ruta TEXT NOT NULL, cargado TEXT NOT NULL,
    PRIMARY KEY (usuario_id, hash));
CREATE TABLE IF NOT EXISTS facturas (
    id INTEGER PRIMARY KEY, usuario_id INTEGER NOT NULL, servicio_id INTEGER NOT NULL,
    periodo_desde TEXT NOT NULL, periodo_hasta TEXT NOT NULL, emision TEXT NOT NULL,
    vencimiento TEXT NOT NULL, total TEXT NOT NULL, lectura TEXT NOT NULL,
    consumo TEXT, nivel_subsidio TEXT, conceptos TEXT NOT NULL,
    UNIQUE (usuario_id, servicio_id, periodo_desde, periodo_hasta));
CREATE TABLE IF NOT EXISTS pagos (
    id INTEGER PRIMARY KEY, usuario_id INTEGER NOT NULL, servicio_id INTEGER NOT NULL,
    fecha TEXT NOT NULL, monto TEXT NOT NULL, medio TEXT NOT NULL,
    moneda TEXT NOT NULL, tipo_cambio TEXT, referencia TEXT NOT NULL DEFAULT '',
    UNIQUE (usuario_id, servicio_id, fecha, monto, medio, referencia));
CREATE TABLE IF NOT EXISTS gastos_manuales (
    id INTEGER PRIMARY KEY, usuario_id INTEGER NOT NULL, descripcion TEXT NOT NULL,
    monto TEXT NOT NULL, frecuencia TEXT NOT NULL, categoria TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS hallazgos (
    id INTEGER PRIMARY KEY, usuario_id INTEGER NOT NULL, tipo TEXT NOT NULL,
    gravedad TEXT NOT NULL, descripcion TEXT NOT NULL, evidencia TEXT NOT NULL,
    clave TEXT NOT NULL, estado TEXT NOT NULL,
    UNIQUE (usuario_id, clave));
CREATE TABLE IF NOT EXISTS deudas (
    id INTEGER PRIMARY KEY, usuario_id INTEGER NOT NULL, nombre TEXT NOT NULL, tipo TEXT NOT NULL,
    saldo TEXT NOT NULL, tna TEXT, tem TEXT, tasa_origen TEXT, pago_minimo TEXT, cuota TEXT,
    cuotas_restantes INTEGER, dia_vencimiento INTEGER, tna_punitoria TEXT, origen TEXT NOT NULL,
    acreedor TEXT, actualizada TEXT, pagada TEXT, cargos_futuros TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS presupuesto (
    usuario_id INTEGER PRIMARY KEY, ingreso TEXT, colchon TEXT, excluidos TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS gastos_presupuesto (
    id INTEGER PRIMARY KEY, usuario_id INTEGER NOT NULL, descripcion TEXT NOT NULL, monto TEXT NOT NULL,
    esencial INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS plan_guardado (
    usuario_id INTEGER PRIMARY KEY, metodo TEXT NOT NULL, monto TEXT NOT NULL, fecha_fin TEXT);
"""


def _dec(d: Decimal) -> str:
    """Texto canónico: el mismo valor siempre se guarda igual ("15000.00" y "15000" coinciden)."""
    texto = format(d.normalize(), "f")
    return "0" if texto in ("-0", "") else texto


def _dec_o_none(d: Decimal | None) -> str | None:
    return None if d is None else _dec(d)


def _a_dec(texto: str | None) -> Decimal | None:
    return None if texto is None else Decimal(texto)


def _bloqueado(metodo):
    @functools.wraps(metodo)
    def envoltura(self, *args, **kwargs):
        with self._candado:
            return metodo(self, *args, **kwargs)
    return envoltura


class Repositorio:
    def __init__(self, ruta: Path, usuario_id: int = 1):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(ruta, check_same_thread=False)
        self._con.row_factory = sqlite3.Row
        self._con.executescript(ESQUEMA)
        self.usuario_id = usuario_id
        self._en_transaccion = False
        # El server MCP atiende herramientas en paralelo, en varios hilos, con esta única conexión.
        # Una transacción toma el candado hasta terminar; las demás operaciones esperan.
        self._candado = threading.RLock()

    # --- transacciones -------------------------------------------------------

    def _confirmar(self) -> None:
        if not self._en_transaccion:
            self._con.commit()

    @contextmanager
    def transaccion(self):
        """Agrupa varias escrituras: o se guardan todas o ninguna."""
        with self._candado:
            anterior = self._en_transaccion
            self._en_transaccion = True
            try:
                yield self
                if not anterior:
                    self._con.commit()
            except BaseException:
                if not anterior:
                    self._con.rollback()
                raise
            finally:
                self._en_transaccion = anterior

    # --- servicios -----------------------------------------------------------

    def obtener_o_crear_servicio(self, s: Servicio) -> Servicio:
        """Busca el servicio o lo crea.

        Las boletas traen número de cuenta y los movimientos de un medio de pago no. Si el proveedor
        tiene una sola cuenta, un dato sin cuenta va a esa cuenta, y una cuenta nueva completa el
        servicio que había creado un pago sin cuenta.
        """
        del_proveedor = self._con.execute(
            "SELECT id, cuenta FROM servicios WHERE usuario_id=? AND categoria=? AND proveedor=?",
            (self.usuario_id, s.categoria.value, s.proveedor)).fetchall()
        if len(del_proveedor) == 1:
            unico = del_proveedor[0]
            if not s.cuenta:
                return replace(s, id=unico["id"], cuenta=unico["cuenta"] or None)
            if not unico["cuenta"]:
                self._con.execute("UPDATE servicios SET cuenta=? WHERE id=?", (s.cuenta, unico["id"]))
                self._confirmar()
                return replace(s, id=unico["id"])
        clave = (self.usuario_id, s.categoria.value, s.proveedor, s.cuenta or "")
        self._con.execute(
            "INSERT OR IGNORE INTO servicios (usuario_id, categoria, proveedor, cuenta) VALUES (?,?,?,?)",
            clave)
        fila = self._con.execute(
            "SELECT id FROM servicios WHERE usuario_id=? AND categoria=? AND proveedor=? AND cuenta=?",
            clave).fetchone()
        self._confirmar()
        return replace(s, id=fila["id"])

    def servicios(self) -> list[Servicio]:
        filas = self._con.execute(
            "SELECT * FROM servicios WHERE usuario_id=? ORDER BY id", (self.usuario_id,))
        return [self._servicio(f) for f in filas]

    def servicio(self, servicio_id: int) -> Servicio:
        fila = self._con.execute(
            "SELECT * FROM servicios WHERE usuario_id=? AND id=?", (self.usuario_id, servicio_id)).fetchone()
        if fila is None:
            raise KeyError(servicio_id)
        return self._servicio(fila)

    @staticmethod
    def _servicio(f: sqlite3.Row) -> Servicio:
        return Servicio(Categoria(f["categoria"]), f["proveedor"], f["cuenta"] or None, f["id"])

    # --- documentos ----------------------------------------------------------

    def documento_cargado(self, hash: str) -> bool:
        return self._con.execute(
            "SELECT 1 FROM documentos WHERE usuario_id=? AND hash=?", (self.usuario_id, hash)
        ).fetchone() is not None

    def registrar_documento(self, hash: str, ruta: str) -> None:
        self._con.execute(
            "INSERT OR IGNORE INTO documentos VALUES (?,?,?,?)",
            (self.usuario_id, hash, ruta, datetime.now().isoformat(timespec="seconds")))
        self._confirmar()

    # --- facturas ------------------------------------------------------------

    def guardar_factura(self, f: Factura) -> Factura | None:
        servicio = self.obtener_o_crear_servicio(f.servicio)
        consumo = None if f.consumo is None else json.dumps({
            "cantidad": _dec(f.consumo.cantidad), "unidad": f.consumo.unidad,
            "lectura_anterior": _dec_o_none(f.consumo.lectura_anterior),
            "lectura_actual": _dec_o_none(f.consumo.lectura_actual)})
        conceptos = json.dumps([
            {"descripcion": c.descripcion, "tipo": c.tipo.value, "monto": _dec(c.monto)}
            for c in f.conceptos], ensure_ascii=False)
        cur = self._con.execute(
            "INSERT OR IGNORE INTO facturas (usuario_id, servicio_id, periodo_desde, periodo_hasta,"
            " emision, vencimiento, total, lectura, consumo, nivel_subsidio, conceptos)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (self.usuario_id, servicio.id, f.periodo_desde.isoformat(), f.periodo_hasta.isoformat(),
             f.emision.isoformat(), f.vencimiento.isoformat(), _dec(f.total), f.lectura.value,
             consumo, f.nivel_subsidio, conceptos))
        self._confirmar()
        if cur.rowcount == 0:
            return None
        return replace(f, servicio=servicio, id=cur.lastrowid)

    def factura_del_periodo(self, f: Factura) -> Factura | None:
        """La factura ya guardada del mismo servicio y período, si existe."""
        servicio = self.obtener_o_crear_servicio(f.servicio)
        fila = self._con.execute(
            "SELECT * FROM facturas WHERE usuario_id=? AND servicio_id=? AND periodo_desde=? AND periodo_hasta=?",
            (self.usuario_id, servicio.id, f.periodo_desde.isoformat(), f.periodo_hasta.isoformat())).fetchone()
        return None if fila is None else self._factura(fila)

    def facturas(self, servicio_id: int | None = None) -> list[Factura]:
        sql = "SELECT * FROM facturas WHERE usuario_id=?"
        args: list = [self.usuario_id]
        if servicio_id is not None:
            sql += " AND servicio_id=?"
            args.append(servicio_id)
        filas = self._con.execute(sql + " ORDER BY periodo_desde, id", args).fetchall()
        return [self._factura(f) for f in filas]

    def _factura(self, f: sqlite3.Row) -> Factura:
        consumo = None
        if f["consumo"]:
            c = json.loads(f["consumo"])
            consumo = Consumo(Decimal(c["cantidad"]), c["unidad"],
                              _a_dec(c["lectura_anterior"]), _a_dec(c["lectura_actual"]))
        conceptos = tuple(Concepto(c["descripcion"], TipoConcepto(c["tipo"]), Decimal(c["monto"]))
                          for c in json.loads(f["conceptos"]))
        return Factura(
            servicio=self.servicio(f["servicio_id"]),
            periodo_desde=date.fromisoformat(f["periodo_desde"]),
            periodo_hasta=date.fromisoformat(f["periodo_hasta"]),
            emision=date.fromisoformat(f["emision"]),
            vencimiento=date.fromisoformat(f["vencimiento"]),
            total=Decimal(f["total"]), conceptos=conceptos, lectura=Lectura(f["lectura"]),
            consumo=consumo, nivel_subsidio=f["nivel_subsidio"], id=f["id"])

    # --- pagos ---------------------------------------------------------------

    def guardar_pago(self, p: Pago) -> Pago | None:
        """Guarda un pago; devuelve None si ya estaba.

        Pagos con el mismo servicio, fecha, monto y medio son el mismo pago salvo que traigan
        números de operación distintos. Uno sin número coincide con uno que sí lo tiene (y le
        pasa el número). Sin número, "#n" marca el n-ésimo cobro igual dentro de un documento.
        """
        servicio = self.obtener_o_crear_servicio(p.servicio)
        clave = (self.usuario_id, servicio.id, p.fecha.isoformat(), _dec(p.monto), p.medio.value)
        iguales = [f["referencia"] for f in self._con.execute(
            "SELECT referencia FROM pagos WHERE usuario_id=? AND servicio_id=? AND fecha=? AND monto=? AND medio=?"
            " ORDER BY id", clave)]
        sin_numero = [r for r in iguales if not es_referencia_real(r)]
        if es_referencia_real(p.referencia):
            if p.referencia in iguales:
                return None
            if sin_numero:
                self._con.execute(
                    "UPDATE pagos SET referencia=? WHERE usuario_id=? AND servicio_id=? AND fecha=? AND monto=?"
                    " AND medio=? AND referencia=?", (p.referencia, *clave, sin_numero[0]))
                self._confirmar()
                return None
        else:
            orden = int(p.referencia[1:]) if p.referencia else 1
            if len(iguales) >= orden:
                return None
        cur = self._con.execute(
            "INSERT OR IGNORE INTO pagos (usuario_id, servicio_id, fecha, monto, medio, moneda, tipo_cambio,"
            " referencia) VALUES (?,?,?,?,?,?,?,?)",
            (self.usuario_id, servicio.id, p.fecha.isoformat(), _dec(p.monto), p.medio.value,
             p.moneda, _dec_o_none(p.tipo_cambio), p.referencia or ""))
        self._confirmar()
        if cur.rowcount == 0:
            return None
        return replace(p, servicio=servicio, id=cur.lastrowid)

    def pagos(self, servicio_id: int | None = None) -> list[Pago]:
        sql = "SELECT * FROM pagos WHERE usuario_id=?"
        args: list = [self.usuario_id]
        if servicio_id is not None:
            sql += " AND servicio_id=?"
            args.append(servicio_id)
        filas = self._con.execute(sql + " ORDER BY fecha, id", args).fetchall()
        return [Pago(self.servicio(f["servicio_id"]), date.fromisoformat(f["fecha"]),
                     Decimal(f["monto"]), MedioPago(f["medio"]), moneda=f["moneda"],
                     tipo_cambio=_a_dec(f["tipo_cambio"]), referencia=f["referencia"] or None, id=f["id"])
                for f in filas]

    # --- gastos manuales -----------------------------------------------------

    def guardar_gasto_manual(self, g: GastoManual) -> GastoManual:
        cur = self._con.execute(
            "INSERT INTO gastos_manuales (usuario_id, descripcion, monto, frecuencia, categoria)"
            " VALUES (?,?,?,?,?)",
            (self.usuario_id, g.descripcion, _dec(g.monto), g.frecuencia, g.categoria.value))
        self._confirmar()
        return replace(g, id=cur.lastrowid)

    def gastos_manuales(self) -> list[GastoManual]:
        filas = self._con.execute(
            "SELECT * FROM gastos_manuales WHERE usuario_id=? ORDER BY id", (self.usuario_id,))
        return [GastoManual(f["descripcion"], Decimal(f["monto"]), f["frecuencia"],
                            Categoria(f["categoria"]), f["id"]) for f in filas]

    # --- hallazgos -----------------------------------------------------------

    def guardar_hallazgo(self, h: Hallazgo) -> Hallazgo:
        self._con.execute(
            "INSERT INTO hallazgos (usuario_id, tipo, gravedad, descripcion, evidencia, clave, estado)"
            " VALUES (?,?,?,?,?,?,?) ON CONFLICT (usuario_id, clave) DO UPDATE SET"
            " gravedad=excluded.gravedad, descripcion=excluded.descripcion, evidencia=excluded.evidencia",
            (self.usuario_id, h.tipo, h.gravedad.value, h.descripcion,
             json.dumps(h.evidencia, ensure_ascii=False), h.clave, h.estado.value))
        self._confirmar()
        fila = self._con.execute(
            "SELECT * FROM hallazgos WHERE usuario_id=? AND clave=?", (self.usuario_id, h.clave)).fetchone()
        return self._hallazgo(fila)

    def hallazgos(self, incluir_descartados: bool = False) -> list[Hallazgo]:
        sql = "SELECT * FROM hallazgos WHERE usuario_id=?"
        args: list = [self.usuario_id]
        if not incluir_descartados:
            sql += " AND estado != ?"
            args.append(EstadoHallazgo.DESCARTADO.value)
        return [self._hallazgo(f) for f in self._con.execute(sql + " ORDER BY id", args)]

    def hallazgo(self, id: int) -> Hallazgo:
        fila = self._con.execute(
            "SELECT * FROM hallazgos WHERE usuario_id=? AND id=?", (self.usuario_id, id)).fetchone()
        if fila is None:
            raise KeyError(id)
        return self._hallazgo(fila)

    def marcar_hallazgo(self, id: int, estado: EstadoHallazgo) -> None:
        cur = self._con.execute(
            "UPDATE hallazgos SET estado=? WHERE usuario_id=? AND id=?", (estado.value, self.usuario_id, id))
        self._confirmar()
        if cur.rowcount == 0:
            raise KeyError(id)

    @staticmethod
    def _hallazgo(f: sqlite3.Row) -> Hallazgo:
        return Hallazgo(f["tipo"], Gravedad(f["gravedad"]), f["descripcion"], json.loads(f["evidencia"]),
                        f["clave"], EstadoHallazgo(f["estado"]), f["id"])


    # --- deudas --------------------------------------------------------------

    _CAMPOS_DEUDA = ("nombre", "tipo", "saldo", "tna", "tem", "tasa_origen", "pago_minimo", "cuota",
                     "cuotas_restantes", "dia_vencimiento", "tna_punitoria", "origen", "acreedor",
                     "actualizada", "pagada", "cargos_futuros")

    def _valores_deuda(self, d: Deuda) -> tuple:
        def texto(v):
            if v is None:
                return None
            if isinstance(v, Decimal):
                return _dec(v)
            if isinstance(v, date):
                return v.isoformat()
            return v.value if hasattr(v, "value") else v
        cargos = json.dumps([[f.isoformat(), _dec(m)] for f, m in d.cargos_futuros])
        return tuple(texto(getattr(d, c)) for c in self._CAMPOS_DEUDA[:-1]) + (cargos,)

    def guardar_deuda(self, d: Deuda) -> Deuda:
        """Inserta la deuda si no tiene id; si lo tiene, la reemplaza (KeyError si no existe)."""
        valores = self._valores_deuda(d)
        if d.id is None:
            cur = self._con.execute(
                f"INSERT INTO deudas (usuario_id, {', '.join(self._CAMPOS_DEUDA)})"
                f" VALUES (?{',?' * len(self._CAMPOS_DEUDA)})", (self.usuario_id, *valores))
            self._confirmar()
            return replace(d, id=cur.lastrowid)
        cur = self._con.execute(
            f"UPDATE deudas SET {', '.join(c + '=?' for c in self._CAMPOS_DEUDA)} WHERE usuario_id=? AND id=?",
            (*valores, self.usuario_id, d.id))
        self._confirmar()
        if cur.rowcount == 0:
            raise KeyError(d.id)
        return d

    def deudas(self, incluir_pagadas: bool = False) -> list[Deuda]:
        sql = "SELECT * FROM deudas WHERE usuario_id=?" + ("" if incluir_pagadas else " AND pagada IS NULL")
        return [self._deuda(f) for f in self._con.execute(sql + " ORDER BY id", (self.usuario_id,))]

    def deuda(self, id: int) -> Deuda:
        fila = self._con.execute("SELECT * FROM deudas WHERE usuario_id=? AND id=?", (self.usuario_id, id)).fetchone()
        if fila is None:
            raise KeyError(id)
        return self._deuda(fila)

    def deuda_de_acreedor(self, acreedor: str) -> Deuda | None:
        fila = self._con.execute("SELECT * FROM deudas WHERE usuario_id=? AND acreedor=? ORDER BY id LIMIT 1",
                                 (self.usuario_id, acreedor)).fetchone()
        return None if fila is None else self._deuda(fila)

    def marcar_deuda_pagada(self, id: int, fecha: date | None) -> None:
        """Con fecha la cierra; con None la vuelve a abrir."""
        cur = self._con.execute("UPDATE deudas SET pagada=? WHERE usuario_id=? AND id=?",
                                (None if fecha is None else fecha.isoformat(), self.usuario_id, id))
        self._confirmar()
        if cur.rowcount == 0:
            raise KeyError(id)

    def borrar_deuda(self, id: int) -> None:
        cur = self._con.execute("DELETE FROM deudas WHERE usuario_id=? AND id=?", (self.usuario_id, id))
        self._confirmar()
        if cur.rowcount == 0:
            raise KeyError(id)

    @staticmethod
    def _deuda(f: sqlite3.Row) -> Deuda:
        fecha = lambda v: None if v is None else date.fromisoformat(v)  # noqa: E731
        return Deuda(
            nombre=f["nombre"], tipo=TipoDeuda(f["tipo"]), saldo=Decimal(f["saldo"]), tna=_a_dec(f["tna"]),
            tem=_a_dec(f["tem"]), tasa_origen=None if f["tasa_origen"] is None else OrigenTasa(f["tasa_origen"]),
            pago_minimo=_a_dec(f["pago_minimo"]), cuota=_a_dec(f["cuota"]), cuotas_restantes=f["cuotas_restantes"],
            dia_vencimiento=f["dia_vencimiento"], tna_punitoria=_a_dec(f["tna_punitoria"]),
            origen=OrigenDeuda(f["origen"]), acreedor=f["acreedor"], actualizada=fecha(f["actualizada"]),
            pagada=fecha(f["pagada"]),
            cargos_futuros=tuple((date.fromisoformat(a), Decimal(m)) for a, m in json.loads(f["cargos_futuros"])),
            id=f["id"])

    # --- presupuesto ----------------------------------------------------------

    def config_presupuesto(self) -> ConfigPresupuesto:
        f = self._con.execute("SELECT * FROM presupuesto WHERE usuario_id=?", (self.usuario_id,)).fetchone()
        if f is None:
            return ConfigPresupuesto()
        return ConfigPresupuesto(_a_dec(f["ingreso"]), _a_dec(f["colchon"]), tuple(json.loads(f["excluidos"])))

    def guardar_config_presupuesto(self, c: ConfigPresupuesto) -> None:
        self._con.execute(
            "INSERT INTO presupuesto VALUES (?,?,?,?) ON CONFLICT (usuario_id) DO UPDATE SET"
            " ingreso=excluded.ingreso, colchon=excluded.colchon, excluidos=excluded.excluidos",
            (self.usuario_id, _dec_o_none(c.ingreso_mensual), _dec_o_none(c.colchon_mensual),
             json.dumps(list(c.excluidos))))
        self._confirmar()

    def gastos_presupuesto(self) -> list[GastoPresupuesto]:
        filas = self._con.execute("SELECT * FROM gastos_presupuesto WHERE usuario_id=? ORDER BY id", (self.usuario_id,))
        return [GastoPresupuesto(f["descripcion"], Decimal(f["monto"]), bool(f["esencial"]), f["id"]) for f in filas]

    def guardar_gasto_presupuesto(self, g: GastoPresupuesto) -> GastoPresupuesto:
        cur = self._con.execute(
            "INSERT INTO gastos_presupuesto (usuario_id, descripcion, monto, esencial) VALUES (?,?,?,?)",
            (self.usuario_id, g.descripcion, _dec(g.monto), int(g.esencial)))
        self._confirmar()
        return replace(g, id=cur.lastrowid)

    def borrar_gasto_presupuesto(self, id: int) -> None:
        cur = self._con.execute("DELETE FROM gastos_presupuesto WHERE usuario_id=? AND id=?", (self.usuario_id, id))
        self._confirmar()
        if cur.rowcount == 0:
            raise KeyError(id)

    # --- plan que la persona eligió seguir ------------------------------------

    def guardar_plan(self, metodo: str, monto: Decimal, fecha_fin: date | None) -> None:
        self._con.execute(
            "INSERT INTO plan_guardado VALUES (?,?,?,?) ON CONFLICT (usuario_id) DO UPDATE SET"
            " metodo=excluded.metodo, monto=excluded.monto, fecha_fin=excluded.fecha_fin",
            (self.usuario_id, metodo, _dec(monto), None if fecha_fin is None else fecha_fin.isoformat()))
        self._confirmar()

    def plan_guardado(self) -> dict | None:
        f = self._con.execute("SELECT * FROM plan_guardado WHERE usuario_id=?", (self.usuario_id,)).fetchone()
        if f is None:
            return None
        return {"metodo": f["metodo"], "monto": Decimal(f["monto"]),
                "fecha_fin": None if f["fecha_fin"] is None else date.fromisoformat(f["fecha_fin"])}


TABLAS_MINIMAS = {"servicios", "facturas", "pagos"}
NO_ES_COPIA = "Ese archivo no es una copia de Cuentas claras."


def _copiar_a(self, destino: Path) -> None:
    """Copia consistente de toda la base, aunque haya otra operación en curso."""
    con = sqlite3.connect(destino)
    try:
        self._con.backup(con)
    finally:
        con.close()


def _ruta_libre_para_lo_anterior(ruta: Path) -> Path:
    """Un nombre nuevo para cada restauración, con fecha y hora: nunca pisa una copia previa."""
    base = f"{ruta.stem}.antes-de-restaurar-{datetime.now():%Y-%m-%d-%H%M%S}"
    candidata, n = ruta.with_name(f"{base}.db"), 2
    while candidata.exists():
        candidata, n = ruta.with_name(f"{base}-{n}.db"), n + 1
    return candidata


def _restaurar_desde(self, origen: Path) -> Path:
    """Reemplaza todo el contenido por el de `origen`. Antes guarda lo actual al lado y devuelve esa ruta.

    No reemplaza el archivo (está abierto, y en Windows no se puede): copia el contenido sobre la conexión.
    """
    try:
        copia = sqlite3.connect(f"{Path(origen).resolve().as_uri()}?mode=ro", uri=True)
    except sqlite3.Error:
        raise ValueError(NO_ES_COPIA) from None
    try:
        try:
            valida = all("usuario_id" in {c[1] for c in copia.execute(f"PRAGMA table_info({t})")}
                         for t in TABLAS_MINIMAS)
        except sqlite3.DatabaseError:
            valida = False
        if not valida:
            raise ValueError(NO_ES_COPIA)
        antes = _ruta_libre_para_lo_anterior(self.ruta)
        _copiar_a(self, antes)
        copia.backup(self._con)
        self._con.executescript(ESQUEMA)
        return antes
    finally:
        copia.close()


Repositorio.copiar_a = _copiar_a
Repositorio.restaurar_desde = _restaurar_desde

for _nombre in ("copiar_a", "restaurar_desde", "obtener_o_crear_servicio", "servicios", "servicio", "documento_cargado", "registrar_documento",
                "guardar_factura", "factura_del_periodo", "facturas", "guardar_pago", "pagos",
                "guardar_gasto_manual", "gastos_manuales", "guardar_hallazgo", "hallazgos", "hallazgo",
                "marcar_hallazgo", "guardar_deuda", "deudas", "deuda", "deuda_de_acreedor",
                "marcar_deuda_pagada", "borrar_deuda", "guardar_plan", "plan_guardado", "config_presupuesto",
                "guardar_config_presupuesto", "gastos_presupuesto", "guardar_gasto_presupuesto",
                "borrar_gasto_presupuesto"):
    setattr(Repositorio, _nombre, _bloqueado(getattr(Repositorio, _nombre)))
