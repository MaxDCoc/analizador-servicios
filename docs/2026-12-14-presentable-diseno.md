# Dejar el proyecto presentable: diseño

Fecha: 2026-12-14. Estado: borrador para aprobar.

## Para qué

El proyecto funciona, pero sólo en la compu de quien lo armó. Lo queremos mostrar en el portfolio: quien
entra al repo tiene que entender en un minuto qué hace, verlo funcionando y, si quiere, probarlo sin
pelearse con la instalación. Además tiene que quedar usable de verdad para alguien que cargue sus
propias boletas.

**Éxito:** alguien que no conoce el proyecto clona el repo, corre dos o tres comandos copiados del README
y ve el panel con datos inventados en el navegador. Y quien ya lo usa puede bajarse una copia de sus
datos y restaurarla.

## Objetivos

1. **Modo demo:** un comando que muestra el panel con datos inventados, sin tocar la base real.
2. **Arranque fácil:** el panel se abre solo en el navegador, compila la página si falta y no se cae si
   el puerto está ocupado.
3. **Respaldo:** descargar una copia de los datos y restaurarla desde el panel.
4. **README nuevo:** pensado para quien mira un portfolio, con capturas del panel y la parte de deudas
   documentada.
5. **Licencia MIT** y **tests corriendo en GitHub** en cada cambio.
6. **Prueba con documentos reales**, hecha por el usuario en su compu, antes de dar todo por cerrado.

## Fuera de alcance

- Demo online (GitHub Pages): queda como paso siguiente, sobre esta base.
- Instalador `.exe` o app sin consola.
- Lectores de bancos nuevos y las cuotas a vencer de Brubank.
- Los arreglos menores pendientes de la revisión anterior (respuestas que se pisan, foco de la carta,
  transacciones).
- Modo demo para el server MCP: la demo es del panel.

## Lo que no puede pasar

- Que la demo o una restauración pisen o borren la base real sin que el usuario lo pida explícitamente.
- Que una captura, un ejemplo o un test lleve datos reales (nombre, CUIL, DNI, dirección, montos de
  boletas reales).
- Que el panel quede expuesto a la red: sigue escuchando sólo en 127.0.0.1.
- Que el README prometa algo que el producto no hace (bancos que no lee, asesoramiento financiero).

## Restricciones que siguen valiendo

- Nunca subir documentos reales; `documentos/` y las bases `*.db` siguen en `.gitignore`.
- Push sólo con OK del usuario, y antes revisar que no haya documentos, PDF ni bases en git.
- Las deudas siguen diciendo "No es asesoramiento financiero profesional".
- Python 3.12 con uv, panel React + Vite + TS, sin dependencias nuevas salvo que sean imprescindibles.

## Enfoques que se consideraron

1. **Repo vitrina con demo local (elegido).** README con capturas, comando de demo, respaldo, licencia
   y tests en GitHub. Cubre portfolio y uso real con esfuerzo razonable; la contra es que para verlo
   funcionando hay que clonarlo, y las capturas compensan eso.
2. **Lo mismo más demo online.** Impresiona más, pero exige mantener un segundo modo del panel que lea
   datos fijos y publicar algo en internet. Se puede sumar después sin rehacer nada.
3. **Instalador sin consola.** Lo más cómodo para un usuario común, pero sólo Windows, frágil con
   antivirus y aporta poco a un portfolio. Descartado por ahora.

El usuario eligió el 1.

## Diseño

### 1. Modo demo

- `analizador-servicios-web --demo` arranca el panel sobre una base de demo **separada**: `demo.db` en la
  misma carpeta de datos del usuario que `servicios.db` (o al lado de `SERVICIOS_DB` si está definida).
  Nunca abre la base real.
- La base de demo se **regenera en cada arranque**, así siempre se ve igual y lo que se toque mientras
  se prueba no se acumula.
- Los datos salen de un módulo nuevo del paquete, `servicios/demo.py`, que reemplaza al script suelto
  que hoy vive fuera del repo. Los datos son los mismos (SECHEEP, Aguas de Corrientes, Personal,
  Netflix, Google One; deudas Tarjeta Naranja X, Préstamo del banco, Mercado Pago línea de crédito,
  Tío Rubén; presupuesto con ingreso de $ 980.000), pero **con fechas relativas a hoy**: los últimos
  cinco meses de boletas y vencimientos en los próximos días. Así la demo no envejece.
- La API suma `GET /api/modo` → `{"demo": true|false}`. En modo demo, el panel muestra una franja fija
  arriba: "Estás viendo datos inventados. Para usar los tuyos, cerralo y abrilo sin --demo."
- Tiene tests: la demo carga sin errores, el plan de deudas sale, no hay fechas en el pasado lejano y la
  base real queda intacta.

### 2. Arranque fácil

- `analizador-servicios-web` acepta `--demo`, `--puerto N` y `--sin-navegador`.
- **Navegador:** al quedar escuchando, abre `http://127.0.0.1:<puerto>` con `webbrowser`, salvo con
  `--sin-navegador`.
- **Puerto:** usa 8765 por defecto. Si está ocupado y no se pidió uno, prueba los diez siguientes y
  avisa cuál usó. Si se pidió uno con `--puerto` y está ocupado, termina con un mensaje claro.
- **Página sin compilar:** si falta `web/dist`, y `npm` está instalado, corre `npm ci` y
  `npm run build` en `web/` avisando que la primera vez tarda. Si `npm` no está, termina con un mensaje
  que dice qué instalar y qué comando correr. Hoy, en cambio, arranca igual y muestra una página vacía.
- Todo lo que imprime está en castellano y en lenguaje simple.

### 3. Respaldo

- `GET /api/respaldo` descarga una copia consistente de la base (con la API de copia de SQLite, no
  copiando el archivo a mano), con nombre `cuentas-claras-AAAA-MM-DD.db`.
- `POST /api/respaldo` recibe un archivo y, antes de tocar nada, verifica que sea una base de este
  programa (que sea SQLite y tenga al menos las tablas `servicios`, `facturas` y `pagos`). Si no lo es,
  devuelve 400 con un mensaje claro. Si lo es, guarda la base actual como
  `servicios.antes-de-restaurar.db` (al lado de la base) y recién después restaura.
- El servidor tiene la base abierta todo el tiempo, y en Windows no se puede reemplazar un archivo
  abierto. Por eso la restauración no reemplaza el archivo: copia el contenido de la copia subida
  sobre la conexión abierta con la API de copia de SQLite, dentro del bloqueo del repositorio. Después
  vuelve a correr el esquema (`CREATE TABLE IF NOT EXISTS`), así una copia anterior a las deudas queda
  con las tablas nuevas vacías.
- Límite de 200 MB para el archivo subido.
- En el panel, la pestaña Documentos suma una caja "Tus datos": "Descargar una copia" y
  "Restaurar una copia". Restaurar pide confirmación y explica que reemplaza todo lo cargado, pero
  que queda guardada la versión anterior.
- Tiene tests: la copia descargada se abre y tiene los mismos datos, un archivo cualquiera se rechaza
  sin tocar la base, y la restauración deja guardada la versión anterior.

### 4. README nuevo

Orden, de lo que le importa a quien mira el portfolio a lo técnico:

1. Título "Cuentas claras" y una línea: analiza tus boletas de servicios y resúmenes de tarjeta, y te
   arma un plan para salir de deudas, todo en tu compu.
2. Dos o tres capturas del panel (Inicio, Deudas con la curva, tema oscuro o celular), sacadas **del
   modo demo**, guardadas en `docs/capturas/`.
3. "Probalo en dos minutos": los comandos para clonar e instalar, y `--demo`.
4. Qué hace: servicios (hallazgos, aumentos), deudas (plan avalancha y bola de nieve, presupuesto,
   "¿Y si…?", suscripciones, carta para negociar, vencimientos), con el aviso de que no es
   asesoramiento financiero.
5. Usarlo con tus boletas: qué bancos y servicios lee hoy, cómo subirlas, respaldo.
6. Usarlo desde Claude: la configuración del server MCP, que ya está en el README actual.
7. Privacidad: todo local, nada sale de la compu.
8. Cómo está hecho: arquitectura corta y desarrollo (tests, panel en modo desarrollo).

Se conserva lo que el README actual ya explica bien (formato común, proveedores, configuración de
Claude), reordenado.

### 5. Licencia y GitHub

- `LICENSE` con la licencia MIT, a nombre de MaxDCoc, año 2026.
- `.github/workflows/pruebas.yml`: en cada push y pull request, instala con uv y corre pytest, y en otro
  paso instala el panel y corre `tsc -b` y `npm run build`.
- La insignia de los tests va al principio del README.

### 6. Prueba con documentos reales

La hace el usuario, en su compu y sobre su base real: cargar sus boletas y resúmenes, revisar que el
plan de deudas dé números creíbles y anotar lo que salga raro. Nada de eso se sube. Lo que se encuentre
se arregla en este mismo trabajo si es chico, o queda anotado como pendiente.

## Decisiones que tomé yo

- La demo se regenera en cada arranque, en vez de guardarse entre usos.
- El panel compila la página solo si `npm` está instalado, en vez de subir `web/dist` a git.
- Puerto alternativo automático, sólo cuando no se pidió uno.
- El respaldo vive en la pestaña Documentos, no en una pestaña nueva.
- Capturas fijas en vez de GIF animado: pesan menos y se mantienen más fácil.
- La licencia va a nombre del usuario de GitHub (MaxDCoc), no de un nombre real.
- El README usa el nombre "Cuentas claras" (el del panel); el repo sigue llamándose
  analizador-servicios.
- La restauración copia el contenido sobre la conexión abierta, en vez de reemplazar el archivo.
- En modo demo, el respaldo y la restauración funcionan igual, pero sobre `demo.db`.
- El navegador se abre recién cuando el servidor ya está escuchando, no antes.
- Todo esto vale corriendo desde el repo clonado (con `uv run`). Instalarlo como paquete aparte, sin
  el repo, queda fuera de alcance.

## Lo que queda a criterio de quien lo construye

- Los textos exactos de los mensajes, mientras sigan el tono del panel.
- Qué capturas exactas sacar, mientras sean del modo demo y se vean bien en claro y oscuro.
- El detalle del workflow de GitHub (versiones de las acciones, caché).
