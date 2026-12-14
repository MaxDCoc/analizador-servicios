# Cuentas claras

[![pruebas](https://github.com/MaxDCoc/analizador-servicios/actions/workflows/pruebas.yml/badge.svg)](https://github.com/MaxDCoc/analizador-servicios/actions/workflows/pruebas.yml)

Lee tus boletas de servicios y tus resúmenes de tarjeta, te dice por qué subió lo que pagás y qué puede estar mal, y te arma un plan para salir de deudas. Todo corre en tu compu: nada se sube a ningún lado.

Se usa de dos formas: un **panel web** local y un **server MCP** para conversarlo con Claude.

![Inicio: gasto del mes, avisos para revisar, vencimientos y deudas](docs/capturas/inicio.png)

![Deudas: el plan mes a mes, con el orden en que se cierra cada una](docs/capturas/deudas.png)

<img src="docs/capturas/celular-oscuro.jpg" alt="El plan de deudas en el celular, con el tema oscuro" width="300">

*Las capturas son del modo demo: todos los datos son inventados.*

## Probalo en dos minutos

Necesitás [uv](https://docs.astral.sh/uv/) y, la primera vez, [Node.js](https://nodejs.org) para armar el panel.

```bash
git clone https://github.com/MaxDCoc/analizador-servicios.git
cd analizador-servicios
uv sync
uv run analizador-servicios-web --demo
```

Se abre el navegador con datos inventados. La demo usa una base aparte: no toca tus datos, y lo que cambies se borra al cerrarla. La primera vez tarda un par de minutos porque arma el panel.

## Qué hace

**Tus servicios**

- **Por qué subió una boleta.** Separa la diferencia en consumo, precio, cargos fijos, impuestos y conceptos nuevos o quitados. La suma siempre cierra con la diferencia total. En pagos en dólares, separa el aumento de precio del tipo de cambio.
- **Qué puede estar mal.** Cobros duplicados, recargos por mora injustos, lecturas estimadas seguidas, aumentos sin más consumo, cargos nuevos, períodos que se superponen, nivel de subsidio equivocado y suscripciones que aumentan. Sólo un cobro duplicado el mismo día con dos números de operación distintos se marca como "probable error"; lo demás queda "para revisar", porque no afirma un error que no puede probar.
- **El gasto del mes** por categoría, con los meses anteriores para comparar.

**Tus deudas**

- **Plan para salir.** Compara los dos métodos más conocidos: primero la que más interés cobra (avalancha) o primero la más chica (bola de nieve). Te muestra cuándo cerrás cada una, cuánto pagás de intereses y cuánto te costaría pagar sólo el mínimo.
- **Presupuesto.** Lo que te entra, los gastos fijos que salen de tus boletas, otros gastos y un colchón para imprevistos (por defecto, el 5% de lo que te entra). Si no alcanza para los mínimos, te dice cuánto falta y qué priorizar.
- **¿Y si…?** Cuánto antes terminás con un pago extra (el aguinaldo, una venta) o con más plata por mes.
- **Tus suscripciones, en meses de deuda.** Cuánto antes terminarías si esa plata fuera a las deudas.
- **Carta para negociar** un plan de pagos con el banco, lista para copiar.
- **Vencimientos** de los próximos días y **avisos** cuando ya podés cerrar una deuda o el plan se atrasó.

Las cuentas de deudas son una ayuda para decidir con números. **No es asesoramiento financiero profesional.**

## Usarlo con tus boletas

```bash
uv run analizador-servicios-web
```

Arrastrá los PDF a la página. Hoy lee:

| Proveedor | Qué toma |
|---|---|
| SECHEEP (luz) | Boletas PDF |
| Aguas de Corrientes (agua y cloacas) | Boletas PDF |
| Mercado Pago (resumen de cuenta) | Los pagos a servicios conocidos |
| Tarjeta de crédito Mercado Pago | Los pagos a servicios conocidos y el saldo de la tarjeta, como deuda |
| Tarjeta ARQ (resumen "Cycle End") | Los servicios con precio en pesos; uno cobrado en dólares queda como duda |
| Brubank (cuenta y tarjeta) | Los pagos a servicios conocidos; de la tarjeta, también el saldo, como deuda |

Lo que no tiene lector (otros bancos, préstamos, una deuda con un familiar) se anota a mano en el panel, o se carga en el **formato común** (ver más abajo). SAMEEP (agua) es el próximo lector; Claro está pendiente.

**Tus datos** quedan en una base en la carpeta de datos de tu usuario, fuera del repo. En la pestaña Documentos podés **descargar una copia** y **restaurarla**; antes de restaurar, lo que tenías queda guardado al lado.

| Opción | Para qué |
|---|---|
| `--demo` | Datos inventados, en una base aparte |
| `--puerto N` | Otro puerto (por defecto 8765, o el siguiente libre) |
| `--sin-navegador` | No abrir el navegador solo |

| Variable | Para qué |
|---|---|
| `SERVICIOS_DB` | Ruta de la base. Por defecto, la carpeta de datos de tu usuario |
| `SERVICIOS_NIVEL_SUBSIDIO` | Tu nivel de subsidio a la energía (`N1`, `N2` o `N3`), para avisarte si la boleta trae otro |

## Usarlo desde Claude

El server MCP le da a Claude las mismas cuentas que el panel, con la misma base. Claude conversa y redacta; las cuentas las hace el server, con código y pruebas.

```text
Vos:    ¿Por qué subió la luz y hay algo raro en lo que pago?

Claude: La luz subió $7.750 (+35%) aunque consumiste casi lo mismo (180 → 185 kWh):
        • $5.550 es aumento de tarifa y $500, el consumo extra
        • $900 de IVA y $300 de cargo fijo
        • $500 de una "Tasa de alumbrado público" que antes no estaba
        Además, Movistar te cobró dos veces $15.000 el 10/03/2026.
```

*(Sale de los datos inventados de `ejemplos/`.)*

**Claude Code:**

```bash
claude mcp add analizador-servicios -- uv --directory /ruta/a/analizador-servicios run analizador-servicios-mcp
```

**Claude Desktop**, en `claude_desktop_config.json`:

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

Para probarlo con datos inventados, pedile: *"Cargá la carpeta `ejemplos`, decime por qué subió la luz y si hay algo raro."*

### Herramientas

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

| Herramienta de deudas | Qué hace |
|---|---|
| `listar_deudas(incluir_pagadas)` | Tus deudas, con la tasa explicada en criollo |
| `agregar_deuda(nombre, tipo, saldo, …)` | Anota una deuda (tarjeta, préstamo u otra) |
| `editar_deuda(id, …)` | Cambia saldo, tasa, mínimo, cuota o vencimiento |
| `marcar_deuda_pagada(id, pagada)` | La cierra o la reabre |
| `ver_presupuesto()` | Lo que te entra, lo que sale y lo que queda para las deudas |
| `configurar_presupuesto(ingreso_mensual, colchon_mensual, …)` | Cambia el ingreso o el colchón |
| `agregar_gasto(descripcion, monto_mensual, esencial)` / `quitar_gasto(id)` | Otros gastos del presupuesto |
| `plan_de_deudas(monto_mensual, metodo_pago)` | El plan, sin guardar nada |
| `seguir_plan(monto_mensual, metodo_pago)` | Guarda el plan para avisarte si te atrasás |
| `que_pasa_si(monto_mensual, pago_unico, extra_mensual, …)` | Cuánto antes terminás con más plata |
| `suscripciones_vs_deudas(monto_mensual, metodo_pago)` | Cada suscripción en meses de deuda |
| `carta_para_negociar(deuda_id, cuota_posible)` | Carta para pedir un plan de pagos |
| `vencimientos(dias)` | Lo que vence en los próximos días |
| `avisos_de_deudas()` | Deudas que ya podés cerrar y planes atrasados |

## Formato común

Para cargar datos de un proveedor sin lector, o hacer pruebas, se usa un JSON `servicios/v1` (hay ejemplos en `ejemplos/`):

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

## Privacidad

Tus boletas y la base quedan en tu compu. El panel atiende sólo en `127.0.0.1`, así que no queda expuesto a la red, y los documentos que subís se leen en memoria. No subas boletas reales al repo: la carpeta `documentos/` y las bases (`*.db`) están en `.gitignore` para eso.

## Cómo está hecho

```text
Claude ──(MCP)──► server_mcp.py ─┐
                                  ├─► operaciones ──► análisis (aumentos, reglas, plan de deudas)
Panel (React) ──(HTTP)──► web.py ─┘          │
                     fuentes → lectores → repositorio (SQLite, en tu compu)
```

- **Núcleo en Python 3.12:** lectores de PDF por proveedor, análisis y plan de deudas. Los montos son `Decimal`, nunca `float`.
- **El server MCP y la API del panel no calculan nada:** traducen entradas y salidas, y toda la lógica vive en el núcleo.
- **Panel en React + Vite + TypeScript,** con CSS propio y gráficos en SVG hechos a mano.

### Desarrollo

```bash
uv run pytest
```

Para trabajar en el panel: `uv run analizador-servicios-web --sin-navegador` en una terminal y `npm run dev` en `web/` en otra (Vite reenvía `/api` al puerto 8765).

Los diseños están en [`docs/`](docs/) y los planes de implementación en [`docs/planes/`](docs/planes/).

## Licencia

[MIT](LICENSE).
