# Analizador de servicios

Un server MCP que lee las facturas y pagos de tus servicios (luz, agua, internet, celular, suscripciones) y le responde a Claude dos preguntas: **¿por qué subió?** y **¿hay algo mal?**

Todo corre en tu máquina. Claude conversa y redacta reclamos; las cuentas las hace el server, con código y pruebas.

```text
Vos:    ¿Por qué subió la luz y hay algo raro en lo que pago?

Claude: La luz subió $7.750 (+35%) aunque consumiste casi lo mismo (180 → 185 kWh):
        • $5.550 es aumento de tarifa y $500, el consumo extra
        • $900 de IVA y $300 de cargo fijo
        • $500 de una "Tasa de alumbrado público" que antes no estaba
        Además, Movistar te cobró dos veces $15.000 el 10/03/2026.
```

*(Sale de los datos inventados de `ejemplos/`.)*

## Qué analiza

**Por qué subió una factura.** Separa la diferencia en consumo, precio, cargos fijos, impuestos y conceptos nuevos o quitados. La suma siempre cierra con la diferencia total. Para pagos en dólares, separa cuánto es aumento de precio y cuánto es tipo de cambio.

**Qué puede estar mal.**

| Regla | Qué detecta |
|---|---|
| `cobro_duplicado` | Dos pagos iguales al mismo servicio en 3 días o menos |
| `recargo_mora` | Recargo por mora cuando la factura anterior se pagó a tiempo |
| `lectura_estimada` | Dos o más facturas seguidas con lectura estimada |
| `aumento_sin_consumo` | El total sube más de 20% con un consumo casi igual |
| `concepto_nuevo` | Un cargo que el período anterior no estaba |
| `periodo_irregular` | Períodos que se superponen o dejan días sin facturar |
| `nivel_subsidio` | La factura figura con un nivel de subsidio distinto al tuyo |
| `suscripcion_nueva` | Un servicio que empezaste a pagar hace poco |
| `aumento_suscripcion` | Una suscripción que venía cobrando lo mismo y sube 10% o más (en su moneda, sin contar el tipo de cambio) |

Solo un cobro duplicado el mismo día, con dos números de operación distintos, se marca como `probable_error`. Todo lo demás es `para_revisar`: el server prefiere no afirmar un error que no puede probar.

## Instalación

Necesitás [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/MaxDCoc/analizador-servicios.git
cd analizador-servicios
uv sync
```

### Claude Code

```bash
claude mcp add analizador-servicios -- uv --directory /ruta/a/analizador-servicios run analizador-servicios-mcp
```

### Claude Desktop

En `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "analizador-servicios": {
      "command": "uv",
      "args": ["--directory", "/ruta/a/analizador-servicios", "run", "analizador-servicios-mcp"],
      "env": {
        "SERVICIOS_NIVEL_SUBSIDIO": "N2"
      }
    }
  }
}
```

| Variable | Para qué |
|---|---|
| `SERVICIOS_DB` | Ruta de la base. Por defecto, la carpeta de datos de tu usuario, fuera del repo |
| `SERVICIOS_NIVEL_SUBSIDIO` | Tu nivel de subsidio a la energía (`N1`, `N2` o `N3`), para la regla `nivel_subsidio` |

## Probarlo

La carpeta `ejemplos/` tiene datos inventados. Con el server conectado, pedile a Claude:

> Cargá la carpeta `ejemplos`, decime por qué subió la luz y si hay algo raro.

## Panel web

Un tablero local con el gasto por mes y por categoría, qué puede estar mal (con "Ya lo revisé" y
"Descartar"), cada servicio con su evolución y por qué cambió su último monto. Para cargar
boletas y resúmenes, arrastralos a la página.

```bash
cd web && npm install && npm run build && cd ..
uv run analizador-servicios-web
```

Abrí http://127.0.0.1:8765. Usa la misma base que el server MCP (`SERVICIOS_DB`) y atiende sólo en
esta compu; los documentos que subís se leen en memoria y no se copian a ningún lado.

Para trabajar en el panel: `uv run analizador-servicios-web` en una terminal y `npm run dev` en
`web/` en otra (Vite reenvía `/api` al puerto 8765).

## Herramientas

| Herramienta | Qué hace |
|---|---|
| `cargar_documento(ruta)` | Lee un documento y lo guarda. Devuelve qué entendió y qué datos quedaron en duda |
| `cargar_carpeta(ruta)` | Lo mismo para una carpeta |
| `cargar_correo(ruta)` | Las facturas adjuntas a mails guardados: un `.eml`, un export `.mbox` (Google Takeout, Thunderbird) o una carpeta con varios. No se conecta a tu casilla ni pide contraseñas |
| `agregar_gasto_manual(descripcion, monto, frecuencia, categoria)` | Gastos sin comprobante |
| `listar_servicios()` | Servicios con su id y último monto |
| `historial(servicio_id, desde, hasta)` | Facturas y pagos de un servicio |
| `explicar_aumento(servicio_id, periodo)` | Por qué subió |
| `buscar_problemas(servicio_id)` | Qué puede estar mal |
| `evidencia_hallazgo(id)` | Los datos de un hallazgo, para armar un reclamo |
| `marcar_hallazgo(id, estado)` | `revisado` o `descartado` |
| `resumen_mensual(mes)` | Gasto del mes por categoría |

## Proveedores

El server lee las boletas PDF de los proveedores que ya tienen lector, y cualquier dato en el **formato común** (JSON `servicios/v1`, ver `ejemplos/`). Los lectores se suman uno por proveedor, sin tocar el análisis:

| Proveedor | Estado |
|---|---|
| SECHEEP (luz) | Listo (boletas PDF) |
| SAMEEP (agua) | Próximo |
| Aguas de Corrientes (agua y cloacas) | Listo (boletas PDF) |
| Claro (internet + Prime Video) | Pendiente |
| Mercado Pago (resumen de cuenta PDF) | Listo: toma los pagos a servicios conocidos |
| Tarjeta de crédito Mercado Pago (resumen PDF) | Listo: toma los pagos a servicios conocidos |
| Tarjeta ARQ (resumen "Cycle End" PDF) | Listo: toma los servicios con precio en pesos; uno cobrado en dólares queda como duda |
| ARQ (cuenta en pesos) | Sin lector: sólo tiene conversiones a dólares |
| Brubank (estado de cuenta PDF) | Listo: toma los pagos a servicios conocidos |
| Tarjeta de crédito Brubank (resumen PDF) | Listo: toma los pagos a servicios conocidos |

### Formato común

```json
{
  "formato": "servicios/v1",
  "facturas": [{
    "servicio": {"categoria": "luz", "proveedor": "SECHEEP", "cuenta": "000000"},
    "periodo_desde": "2026-03-01", "periodo_hasta": "2026-03-31",
    "emision": "2026-04-06", "vencimiento": "2026-04-15",
    "total": "29.950,00", "lectura": "real", "nivel_subsidio": "N2",
    "consumo": {"cantidad": "185", "unidad": "kWh"},
    "conceptos": [{"descripcion": "Energía", "tipo": "consumo", "monto": "24.050,00"}]
  }],
  "pagos": [{
    "servicio": {"categoria": "celular", "proveedor": "Movistar"},
    "fecha": "2026-03-10", "monto": "15.000", "medio": "mercado_pago", "referencia": "op-1001"
  }]
}
```

Los montos se escriben como en las facturas argentinas (`"1.234,56"`). `referencia` es el número de operación: distingue dos cobros iguales del mismo día.

## Arquitectura

```text
Claude ──(MCP)──► server_mcp.py ──► operaciones.py ──► análisis (aumento, reglas, vínculo)
                                        │
                     fuentes → lectores → repositorio (SQLite, en tu máquina)
```

El server no calcula nada: traduce entradas y salidas. Toda la lógica vive en el núcleo, que también va a usar el panel web.

## Desarrollo

```bash
uv run pytest
```

El diseño está en [`docs/2026-12-12-diseno.md`](docs/2026-12-12-diseno.md).

## Privacidad

Tus facturas y la base quedan en tu máquina. No subas facturas reales al repo: la carpeta `documentos/` está en `.gitignore` para eso.
