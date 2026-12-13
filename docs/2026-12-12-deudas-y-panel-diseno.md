# Plan para salir de deudas y panel nuevo: diseño

**Fecha:** 2026-12-12 · **Estado:** borrador para revisar · **Se apoya en:** `docs/2026-12-12-diseno.md`

## 1. Para qué existe

Mucha gente endeudada no sabe cuánto debe en total, cuánto le cobran de intereses ni cuándo podría terminar. Paga el mínimo, se atrasa un día y la deuda crece sin que lo note.

El analizador ya lee resúmenes de tarjetas y boletas. Esta funcionalidad usa esos datos para tres cosas:

- **Presupuesto.** Cuánto entra por mes, cuánto se va en gastos fijos y cuánto queda para las deudas.
- **Plan.** Qué deuda pagar primero, mes a mes, cuándo se termina y cuánto se paga de intereses.
- **Seguimiento.** Con cada resumen nuevo controla si la persona va según el plan y avisa, sin juzgar.

Es para **cualquier persona endeudada**, sepa o no de tecnología. Cada uno lo corre en su compu, con su base de datos, y lo usa desde su propio Claude (server MCP) o solo desde el panel web. Nadie se conecta a la compu de otro.

Además, **el panel web se rehace entero**: el actual se ve genérico. La dirección visual está aprobada con una maqueta (sección 9).

## 2. Objetivos, no objetivos y antiobjetivos

**Objetivos**
- Registrar las deudas: las que se leen de los resúmenes y las que la persona carga a mano (préstamos, tarjetas de otros bancos, deudas con familiares o comercios).
- Armar el presupuesto con lo que ya se conoce (servicios) y lo que la persona agrega (ingreso, alquiler, comida).
- Calcular el plan con dos métodos y compararlos entre sí y contra "pagar solo el mínimo".
- Resolver el caso en que la plata no alcanza ni para los mínimos.
- Seguir el plan con avisos (hallazgos) a partir de cada resumen nuevo.
- Ofrecer todo como herramientas MCP y en el panel.
- Rehacer el panel según la maqueta aprobada.

**No objetivos (por ahora)**
- Conectarse a cuentas bancarias, home banking o finanzas abiertas. El BCRA todavía no habilitó finanzas abiertas; se revisa cuando exista.
- Traer resúmenes del mail de forma automática. Es el proyecto siguiente.
- Instalación de un clic para gente que no programa. Es el proyecto después del mail.
- Recomendar préstamos, bancos, refinanciaciones o cualquier producto.
- Pagar deudas o negociar en nombre de la persona.

**Antiobjetivos (si pasa esto, falló aunque funcione)**
- Juzgar o retar: ningún texto del tipo "gastaste de más". Se habla de lo que viene.
- Que un monto lo calcule el modelo. Todos los números salen del server; Claude solo los explica.
- Sugerir tomar deuda nueva para pagar deuda.
- Presentar una estimación como si fuera un dato: toda tasa o monto estimado se marca como estimado.
- Esconder que no es asesoramiento profesional.
- Que un dato personal salga de la compu.

## 3. Restricciones

Valen todas las del diseño original. Además:
- Montos siempre `Decimal`. Redondeo a centavos al final de cada mes simulado.
- Las tablas nuevas llevan `usuario_id` y toda consulta filtra por él, como las existentes.
- Lenguaje simple, en voseo rioplatense. Ninguna sigla sin explicar: "TNA 83%" va acompañada de "unos $6,90 por mes por cada $100 que debés".
- Aviso visible en el plan: "No es asesoramiento financiero profesional."
- Nunca se suben documentos reales ni datos reales al repo.
- TDD como en el resto del proyecto: cada lector nuevo con fixture de texto sintético; el test contra documentos reales se saltea si falta `documentos/<x>`.

## 4. Enfoques considerados

| Enfoque | Qué gana | Qué pierde |
|---|---|---|
| **A. El cálculo vive en el server; MCP y panel lo muestran** (elegido) | Los mismos números en Claude y en el panel; se testea; respeta "los montos los calcula el server" | Más código en Python |
| B. Que Claude haga las cuentas con los datos crudos | Menos código | Números distintos cada vez, imposibles de testear; rompe la regla del proyecto |
| C. Servicio en internet con cuentas de usuario | Instalación más fácil | Guardar datos financieros de terceros, seguridad, costo; contradice "los datos no salen" |

**Métodos de pago.** Se ofrecen dos, la persona elige y siempre ve la diferencia:
- **"La que más interés cobra"** (avalancha): el extra va a la deuda de tasa más alta. Es la que menos intereses paga. **Es el valor por defecto.**
- **"La más chica"** (bola de nieve): el extra va a la deuda de saldo más chico. Paga algo más de intereses, pero cierra deudas antes; un estudio de Kellogg con 6.000 personas mostró que eso aumenta la chance de terminar.

Se descartó un método híbrido: agrega una decisión más sin cambiar mucho los números.

## 5. Datos

### 5.1 Lo que se lee de los resúmenes

`ResultadoLectura` suma una lista `resumenes: list[ResumenTarjeta]`. Los lectores de tarjeta, además de los pagos a servicios que ya sacan, devuelven un `ResumenTarjeta` por documento:

| Campo | Tipo | Nota |
|---|---|---|
| `acreedor` | str | "Tarjeta Mercado Pago", "Tarjeta Brubank", "Tarjeta ARQ" |
| `cierre`, `vencimiento` | date | |
| `total` | Decimal | total a pagar en pesos |
| `minimo` | Decimal \| None | pago mínimo |
| `tna` | Decimal \| None | tasa de financiación (0.8305 = 83,05%) |
| `tem` | Decimal \| None | tasa efectiva mensual, si el resumen la informa |
| `tna_punitoria` | Decimal \| None | si el resumen la informa |
| `saldo_anterior` | Decimal \| None | total a pagar del período anterior |
| `pagos_del_periodo` | tuple[(date, Decimal), ...] | "Pago del resumen" y similares |
| `cuotas_a_vencer` | tuple[(date, Decimal), ...] | mes y monto de cuotas futuras |
| `limite` | Decimal \| None | |
| `total_usd` | Decimal \| None | lo que se debe en dólares, aparte |

Qué informa cada lector hoy (verificado en los documentos reales):
- **Tarjeta Mercado Pago:** total, mínimo, cierre, vencimiento, TNA, punitoria, saldo anterior y pagos del resumen con fecha.
- **Tarjeta Brubank:** total, mínimo, cierre, vencimiento, TNA/TEA/TEM/CFTEA, cuotas a vencer, límites.
- **Tarjeta ARQ:** saldo de apertura y de cierre, y la tasa (CAT 41,2%, TNA 35%). Quien construye confirma en los documentos si informa mínimo y vencimiento; si no, quedan en `None` y la persona los completa.
- **Préstamo de Mercado Pago:** en la cuenta solo se ve la acreditación ("Acreditación Préstamo Personal"). Saldo, cuota y tasa se cargan a mano.

**Dólares.** El plan trabaja en pesos. Lo que una tarjeta debe en dólares (ARQ factura en dólares; Brubank informa gastos en dólares aparte) no entra al plan en esta versión: el resumen lo guarda en `total_usd` y la carga avisa "Tenés US$ X en esta tarjeta que el plan no incluye". Convertirlo necesita un tipo de cambio confiable; queda para después. *Decisión de quien escribe.*

Si una suma no cierra (por ejemplo, saldo anterior − pagos + consumos ≠ total), el lector agrega una `Duda`, como hace hoy.

~~Se guarda en una tabla `resumenes_tarjeta`, única por `(usuario_id, acreedor, cierre)`.~~

**Cambio al implementar:** no se creó la tabla `resumenes_tarjeta`. Cada resumen actualiza la deuda de su acreedor (`Deuda.acreedor`), que guarda los datos del último resumen: saldo, mínimo, tasas, vencimiento y cuotas a vencer. Que el documento ya se cargó lo sigue diciendo la tabla de documentos (por hash). Lo que se pierde es el historial de resúmenes por tarjeta; si hace falta (por ejemplo, para graficar cómo bajó una tarjeta), se agrega la tabla sin tocar el resto. *Decisión de quien escribe.*

### 5.2 Deudas

Una deuda es lo que el plan paga. Tabla `deudas`:

| Campo | Tipo | Nota |
|---|---|---|
| `id` | int | |
| `nombre` | str | lo que ve la persona |
| `tipo` | `tarjeta` \| `prestamo` \| `otra` | `otra`: familiar, comercio, lo que sea |
| `saldo` | Decimal | lo que se debe hoy |
| `tna` | Decimal \| None | `None` = sin interés (típico de una deuda con un familiar) |
| `tasa_origen` | `resumen` \| `persona` \| `estimada` | |
| `pago_minimo` | Decimal \| None | tarjetas |
| `cuota` | Decimal \| None | préstamos: cuota fija |
| `cuotas_restantes` | int \| None | préstamos |
| `dia_vencimiento` | int \| None | 1 a 31 |
| `origen` | `resumen` \| `manual` | |
| `actualizada` | date | fecha del dato (cierre del resumen o día de carga) |
| `pagada` | date \| None | la persona la marcó como cerrada |

- Una deuda `tipo=tarjeta, origen=resumen` se crea o actualiza sola con cada resumen nuevo de ese acreedor: `saldo = total`, `pago_minimo = minimo`, `tna` del resumen. Si la persona editó a mano un campo que el resumen sí informa, gana el resumen más nuevo, y se avisa en el resultado de la carga. Un resumen más viejo que el último guardado no pisa nada.
- Si la persona marcó pagada una deuda de tarjeta y llega un resumen nuevo con saldo mayor a cero, la deuda se reabre.
- Las cuotas a vencer **no** se suman al saldo de hoy: entran al plan como cargos futuros de esa tarjeta en su mes (sección 6.1).
- Una deuda manual nunca la toca un resumen.

### 5.3 Presupuesto

Tabla `presupuesto` (una fila por usuario) y `gastos_presupuesto` (renglones que agrega la persona).

- **Ingreso mensual:** lo pone la persona. El sistema no lee sueldos.
- **Gastos fijos conocidos:** para cada servicio, el promedio de lo pagado en los últimos 3 meses con datos, más los gastos manuales que ya existen (mensuales tal cual, anuales divididos por 12). Se muestran desglosados y se pueden excluir uno por uno.
- **Gastos que agrega la persona:** alquiler, comida, transporte. Descripción, monto y si es esencial.
- **Colchón:** un monto por mes para imprevistos, hasta juntar una meta. Por defecto: 5% del ingreso hasta juntar un mes de servicios básicos (luz, agua, gas). La persona puede ponerlo en cero. *Valor por defecto elegido por quien escribe; la persona lo cambia.*
- **Disponible para deudas** = ingreso − gastos fijos − gastos agregados − colchón. Es el monto que el plan usa por defecto; la persona puede pisarlo. Sin ingreso cargado, no hay disponible y el plan pide el monto.

## 6. El cálculo

### 6.1 Simulación mes a mes

Función pura en `servicios/deudas/plan.py` (sin base de datos):

`simular(deudas, monto_mensual, metodo, desde: date) -> Plan`

Cada mes, en este orden:
1. **Cargos nuevos.** Las cuotas a vencer de ese mes se suman a la tarjeta correspondiente.
2. **Mínimos.** Se paga el mínimo de cada deuda, o el saldo si es menor:
   - tarjeta: el `pago_minimo` del último resumen, fijo durante todo el plan (simplificación conservadora: el mínimo real suele bajar con el saldo); sin mínimo conocido, cero;
   - préstamo: la `cuota` mientras queden `cuotas_restantes`;
   - otra: su `pago_minimo` si tiene; si no, cero.
3. **Extra.** Lo que sobra del monto mensual va entero a la primera deuda con saldo según el método; si la cierra, el resto pasa a la siguiente. En un préstamo, el extra es precancelación parcial: baja el saldo y recalcula cuántas cuotas faltan. Se asume sin comisión: si pasó más de un cuarto del plazo o más de 180 días, la Comunicación "A" 5460 del BCRA no permite cobrarla. El plan lo aclara.
4. **Interés sobre lo que quedó.** Cada deuda con saldo después de pagar suma `saldo × tasa mensual`. Tasa mensual = TEM si se conoce, si no `TNA / 12`. Deuda sin tasa: no suma. Así una tarjeta pagada entera al vencimiento no paga interés, como pasa en la realidad. *Decisión de quien escribe, a partir de la revisión.*
5. Redondeo a centavos y registro del mes.

El saldo de una tarjeta es el del último cierre; si la persona pagó después, lo corrige a mano o espera el resumen siguiente.

Orden por método, con desempate estable por nombre: avalancha = tasa mensual descendente (sin tasa va al final); bola de nieve = saldo ascendente.

Termina cuando todas las deudas llegan a cero, o a los 600 meses.

`Plan` devuelve:
- `meses`, `fecha_fin`, `intereses_totales`;
- por deuda: orden, mes de cierre e intereses pagados;
- la serie mensual de saldos por deuda (para el gráfico);
- `comparacion`: lo mismo con el otro método y con "solo mínimos" (meses e intereses).

Casos que el plan tiene que resolver:
- **No termina nunca:** si en algún mes el saldo total sube en vez de bajar sin cargos nuevos de por medio, no se simula hasta 600; se informa "con este monto la deuda no baja" y cuánto haría falta por mes para que baje (los intereses de ese mes más los mínimos).
- **Solo mínimos:** si el resultado supera 600 meses, se informa como "más de 50 años".
- **Sin deudas:** respuesta vacía, sin error.

### 6.2 Cuando no alcanza para los mínimos

Si `monto_mensual < suma de mínimos`, no hay plan de pago. `monto_mensual` es lo que queda para deudas (5.3), así que los gastos fijos y los esenciales ya están descontados: el orden de prioridad de abajo es para explicar, no se vuelve a repartir el ingreso. Si había colchón, antes de decir que no alcanza se recalcula con colchón cero y se avisa. Si la persona escribió un monto a mano y no cargó ingreso, "falta" se calcula contra ese monto. *Decisión de quien escribe.* La respuesta trae:
1. **Cuánto falta por mes.**
2. **Orden de prioridad** para lo que sí hay:
   1. servicios básicos (luz, agua, gas) y gastos que la persona marcó como esenciales;
   2. los mínimos, empezando por la deuda que más cuesta atrasar: tasa punitoria si se conoce, si no la TNA;
   3. el resto.
3. **Qué hacer:**
   - hablar con cada acreedor antes del vencimiento y pedir un plan de pagos;
   - no tomar un préstamo nuevo para pagar otro;
   - pedir ayuda gratis en Defensa del Consumidor.
   Los textos y los datos de contacto viven en un archivo de textos (no en el código). Quien construye verifica el contacto vigente en argentina.gob.ar al momento de escribirlo.

### 6.3 Tasa desconocida

Si una deuda no tiene tasa, el plan la trata como sin interés y lo marca. La persona puede:
- escribir la tasa que figura en su contrato, o
- pedir explícitamente que se estime: el server consulta la API pública del Régimen de Transparencia del BCRA (lanzada en marzo de 2026), con **solo el nombre de la entidad y el tipo de producto**, nunca un dato personal. Guarda la tasa con `tasa_origen = estimada`, la fuente y la fecha. Sin conexión, la consulta falla con un mensaje claro y la deuda sigue sin tasa.

La consulta nunca corre sola: solo cuando la persona la pide (herramienta MCP o botón del panel). Quien construye confirma los endpoints y campos de la API en la documentación del BCRA antes de escribir el cliente, y lo testea con respuestas grabadas.

## 7. Seguimiento

Reglas nuevas en `analisis/reglas.py`, con el mismo mecanismo de hallazgos (clave estable, upsert que respeta el estado que puso la persona). Todas son `para_revisar`: el único `probable_error` sigue siendo el cobro duplicado.

| Regla | Se dispara cuando | Texto (tono) |
|---|---|---|
| `pago_minimo` | en el resumen nuevo, saldo anterior − pagos del período > 0 | "En el resumen de octubre de la Tarjeta MP quedaron $X sin pagar. Eso genera unos $Y de intereses este mes." |
| `pago_atrasado` | un pago del período es posterior al vencimiento anterior | "El pago de $X entró el 27/8, después del vencimiento del 10/8. Por eso aparecen $Y de intereses punitorios." (si el resumen los informa) |
| `deuda_nueva` | los consumos del período superan las cuotas que ya se conocían | "Este mes la Tarjeta Brubank sumó $X en compras nuevas. El plan termina ahora en mayo en vez de abril." |
| `deuda_cerrable` | el saldo de una deuda es menor o igual al disponible del mes | "La Tarjeta Brubank ($X) ya se puede cerrar este mes con lo que tenés disponible." |
| `plan_corrido` | la fecha de fin calculada se corrió más de un mes respecto de la última vez que se miró el plan | "Al ritmo de este mes, terminás en julio en vez de abril." |

`plan_corrido` y `deuda_nueva` comparan contra el plan que la persona eligió seguir: tabla `plan_guardado` con fecha de fin, método y monto. Se guarda sólo cuando la persona lo pide (botón "Seguir este plan" o herramienta `seguir_plan`); mirar o probar otros montos no lo cambia. *Decisión de quien escribe.*

## 8. Herramientas MCP y API

Herramientas nuevas (se suman a las 11 actuales):

| Herramienta | Qué hace |
|---|---|
| `listar_deudas()` | deudas abiertas y cerradas, con origen de cada dato |
| `agregar_deuda(nombre, tipo, saldo, tna?, pago_minimo?, cuota?, cuotas_restantes?, dia_vencimiento?)` | carga una deuda a mano |
| `editar_deuda(id, ...campos)` | corrige una deuda |
| `marcar_deuda_pagada(id)` | la cierra |
| `ver_presupuesto()` | ingreso, gastos fijos desglosados, gastos agregados, colchón, disponible |
| `configurar_presupuesto(ingreso_mensual?, colchon_mensual?, meta_colchon?, excluir_servicios?)` | cambia el presupuesto |
| `agregar_gasto(descripcion, monto, esencial)` / `quitar_gasto(id)` | renglones del presupuesto |
| `plan_de_deudas(monto_mensual?, metodo?)` | el plan (6.1) o la respuesta de "no alcanza" (6.2); no guarda nada |
| `seguir_plan(monto_mensual, metodo)` | guarda el plan que se va a seguir (sección 7) |
| `estimar_tasa(deuda_id)` | la consulta al BCRA de 6.3 |
| `vencimientos(dias=15)` | próximos vencimientos de tarjetas y cuotas, y la próxima boleta estimada de cada servicio |

Las tasas entran y salen como texto decimal ("0.83" = 83%), igual que los montos. Cada respuesta del plan incluye el aviso de que no es asesoramiento profesional.

La API web expone lo mismo, siguiendo el estilo de `web.py`:
- `GET/POST /api/deudas`, `PATCH /api/deudas/{id}`, `POST /api/deudas/{id}/pagada`
- `GET/PUT /api/presupuesto`, `POST /api/presupuesto/gastos`, `DELETE /api/presupuesto/gastos/{id}`
- `GET /api/plan?monto=&metodo=`, `POST /api/plan` (seguir este plan)
- `POST /api/deudas/{id}/estimar_tasa`
- `GET /api/vencimientos?dias=`

Las respuestas mapean errores como hoy: `KeyError` → 404, `ValueError` → 400.

## 9. Panel nuevo

La dirección visual está aprobada en la maqueta `docs/maqueta/panel.html` (datos inventados; se abre sola en el navegador). Es la referencia de aspecto. Lo que importa de ella:

**Estructura: una app con pestañas**, no una página larga.
- **Inicio**
  - El mes: selector, total, chip de diferencia contra el mes anterior, mini historial de meses, barra repartida por categoría con su desglose.
  - "Para revisar": bandeja de hallazgos con logo del comercio, etiqueta y dos botones.
  - "Servicios": tabla real con logo, fecha, medio de pago, monto y diferencia.
  - "Se viene": vencimientos de los próximos 15 días.
  - "Deudas": total adeudado, fecha en que se queda libre y mini pila de tarjetas.
- **Deudas**
  - Arriba, el presupuesto en pocas líneas, editable: entra, se va en fijos, colchón, queda.
  - El plan: título con la fecha de fin, monto mensual editable, selector de método, comparación (intereses, meses, diferencia con el otro orden), gráfico de saldos apilados que bajan a cero con la marca del mes en que se cierra cada deuda y detalle al pasar el mouse.
  - A la derecha, cada deuda como una **tarjeta de color** en el orden de pago, con "Ya la pagué" y el sello PAGADA al cerrarla. Botón "Agregar una deuda" con formulario.
  - Si no hay deudas: un estado vacío que invita a subir un resumen o cargar una a mano.
  - Si no alcanza: la respuesta de 6.2 en lugar del plan.
- **Documentos:** zona para soltar archivos y la lista de lo ya leído.

**Sistema visual** (valores exactos en la maqueta):
- **Fondo y tinta:** fondo gris neutro `#eceee9`, superficies blancas, tinta `#15181a`.
- **Colores:** verde `#0b6e4f` para la marca y lo que va bien; amarillo resaltador `#ffe45c` para "para revisar"; rojo `#c0392b` solo para probable error. Modo oscuro con sus propios valores.
- **Series:** la paleta categórica validada que ya usa el panel. Cada deuda toma un color fijo de esa paleta, el mismo en su tarjeta y en el gráfico.
- **Logos:** iniciales sobre el color de la empresa. No se descargan logos oficiales: pedirlos a un servicio externo le diría qué cuentas tiene la persona.
- **Forma:** radios de 14px en cajas, 8px en botones y 4–6px en etiquetas.
- **Letra:** Archivo (ya es dependencia), con su ancho variable para los montos grandes.
- **Tema:** sigue al del sistema; sin botón.
- **Movimiento:** solo el que responde a una acción (descartar un hallazgo, el sello). Respeta "reducir movimiento".

El panel no calcula montos: los pide a la API. La única excepción es formatear.

## 10. Orden de construcción

Cada fase deja algo que funciona:
1. **Deudas y plan:** el cálculo (6.1, 6.2) y la tabla `deudas`, porque todo lo demás lo usa.
2. **Resúmenes:** `ResumenTarjeta` en los lectores de MP, Brubank y ARQ; tabla `deudas` (sin `resumenes_tarjeta`, ver 5.1); deudas manuales; `listar_deudas` y afines.
3. **Presupuesto, herramientas y API.**
4. **Panel nuevo** con las tres pestañas.
5. **Seguimiento:** las reglas de la sección 7.
6. **Tasa estimada:** cliente del BCRA (6.3).

## 11. Lo que queda a criterio de quien construye

- Nombres internos, organización de módulos y de componentes React.
- Cómo se ven los formularios de deuda y presupuesto, dentro del sistema visual de la maqueta.
- La lectura exacta de cada resumen (expresiones regulares, cómo detectar cada renglón).
- La redacción final de los textos, respetando el tono de la sección 7 y la sección 3.
- Los umbrales de redondeo y de "se corrió más de un mes", si hace falta afinarlos.
